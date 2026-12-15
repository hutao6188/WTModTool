export /* ============================================================================
 * WT 改模工具 · 弹药新建弹窗（从 pages/ammo.js 拆出）（从 legacy/03-app-main.js 逐字符迁出）
 *
 * 形态：**经典脚本**（非 ES module）—— 见 ARCH-CONTRACT §8.1 / F1 接口合理化。
 * 加载位置：index.html 里 legacy/03 之后、已有 pages/* 之后
 *   <script src="/js/pages/ammo-dialogs.js?v=3.9.6.3.dev"></script>
 * 归属：本文件里的符号都是显式登记在 web/js/global-api.json 的「全局 API 面」；
 *       新增/删除符号必须同步改清单，否则 tools/check_web_surface.py 会 FAIL。
 * 维护：只做逐字符搬运，**不要在这里顺手重构**；回滚 python B4-migrate.py restore ammo-dialogs。
 * ========================================================================== */

/* 以下符号自 /js/pages/ammo.js 原样搬入（顺序与原文一致，便于 diff）。 */

/* 新建弹链：弹链=按顺序发射预定单发炮弹。复制源弹链 section，按选中的弹种与数量重建。 */
function newBeltDialog(blk, gunName){
  const m=(M&&M.weapons||[]).find(w=>w.path===blk||w.blk===blk);
  if(!m){ toast('找不到这门炮的数据'); return; }
  const belts=m.belts||[];
  if(!belts.length){ toast('这门炮没有可用的弹链'); return; }
  // 源弹链必须是具名 section：<default> 只是顶层 bullet 的虚拟 id，不能直接当 section 复制
  const srcBelt=belts.find(b=>b.kind==='section')||belts[0];
  // 前后端一致性护栏：只有 <default> 的炮（如 155mm_m777）后端**必然**拒绝（没有可复制的 section），
  // 以前对话框照开、点「创建」才报错 —— 这里提前把原因和替代路径说清楚，不让用户白填。
  const noSection=!belts.some(b=>b.kind==='section');
  const beltDefault=!!(m.stats&&(m.stats.isBulletBelt===true||m.stats.isBulletBelt===1));
  const bullets=[];
  const seen=new Set();
  belts.forEach(b=>(b.bullets||[]).forEach(x=>{
    const key=x.bulletName||x.bulletType||'';
    if(!key||seen.has(key)) return;
    seen.add(key);
    bullets.push({key, type:x.bulletType||'', cn:x.bulletType||key});
  }));
  const rows=bullets.map((b,i)=>`<tr><td class="mono">${esc(b.key)}</td><td>${esc(b.type)}</td>
    <td><input data-nb-cnt="${i}" type="number" min="0" step="1" value="0" placeholder="${esc(I18N.t('ui.text.10651'))}"></td></tr>`).join('');
  $('#dlg').innerHTML=`<h3>新建弹链 <span class="badge">${esc(gunName||m.name||'')}</span></h3>
    ${noSection?`<div class="alert bad">这门炮只有默认弹链（&lt;default&gt;，顶层 bullet 列表），没有具名 section 可以复制，所以建不了新弹链。替代做法：用「添加弹药」把弹种加进默认弹链，或直接改默认弹链里的弹；若确实需要具名弹链，请先在炮文件里让它有 section（本工具暂不支持凭空建 section）。</div>`:''}
    <div class="hint">${esc(I18N.t('ui.text.10650',{t1:srcBelt.id}))}</div>
    <div class="kv"><div><label>新弹链名</label><input id="nb_name" placeholder="例如 88mm_kwk43_chain_user"></div>
      <div><label>设为弹链供弹</label><label class="rwr-switch"><input type="checkbox" id="nb_belt"${beltDefault?' checked':''}> isBulletBelt</label></div></div>
    <div style="max-height:38vh;overflow:auto"><table style="width:100%"><thead><tr><th>弹种（bulletName）</th><th>类型</th><th>数量</th></tr></thead><tbody>${rows}</tbody></table></div>
    <div class="foot"><button class="ghost" data-close>取消</button><button class="primary" id="nb_go"${noSection?' disabled':''}>创建弹链</button></div>`;
  $('#dlg').classList.add('open'); $('#dlg').classList.remove('wide'); $('#mask').classList.add('open');
  $$('#dlg button[data-close]').forEach(b=>b.onclick=closeDlg);
  $('#nb_go').onclick=async()=>{
    if(noSection){ toast(I18N.t('ui.toast.196'),12000,true); return; }
    const nm=($('#nb_name').value||'').trim();
    if(!nm){ toast(I18N.t('ui.text.10657')); return; }
    const order=[];
    bullets.forEach((b,i)=>{
      const el=document.querySelector('[data-nb-cnt="'+i+'"]');
      const cnt=parseInt(el&&el.value||0)||0;
      if(cnt>0) order.push({bullet:b.key, count:cnt});
    });
    if(!order.length){ toast(I18N.t('ui.text.10658')); return; }
    const j=await post('/api/save',{changes:[{kind:'new_belt',blk,unit:curUnit,name:nm,
      source:srcBelt.id, order, isBulletBelt:$('#nb_belt').checked,
      register:true, label:nm}]});   // 默认登记进 wpcost（否则游戏里看不到新弹链）
    const r=(j.results||[])[0]||{};
    if(!j.ok||!r.ok){ toast('失败：'+esc(r.error||''),8000); return; }
    appliedChanges++; closeDlg();
    const _wr=r.wpcostRegister;
    const _parts=[I18N.t('ui.text.10652',{t1:r.name||nm,t2:(r.bullets||0)})];
    if(r.autoSuffix) _parts.push(I18N.t('ui.text.10653'));
    if(_wr){
      _parts.push(_wr.ok===false
        ? I18N.t('ui.text.10655',{t1:_wr.error||''})
        : I18N.t('ui.text.10654'));
    }
    _parts.push(I18N.t('ui.text.10656'));
    toast(_parts.join('　·　'),12000);
  };
}

export /* ---- 装药能量密度（相对 TNT，全局表） */
function explosivesDialog(){
  const list=EXPLOSIVES||[];
  const row=(t)=>`<tr data-exp="${esc(t.name)}">
    <td class="pname mono">${esc(t.name)}</td>
    <td><input data-ef="strengthEquivalent" value="${num(t.strengthEquivalent)}" data-orig="${num(t.strengthEquivalent)}" title="相对 TNT 强度（能量密度），tnt=1.0 / rdx=1.6 / comp_b=1.31"></td>
    <td><input data-ef="brisanceEquivalent" value="${num(t.brisanceEquivalent)}" data-orig="${num(t.brisanceEquivalent)}" title="相对 TNT 猛度（爆速），tnt=1.0 / rdx=1.4"></td>
  </tr>`;
  $('#dlg').innerHTML=`<h3>装药能量密度（全局） <span class="sub mono">gamedata/damage_model/explosive.blk</span></h3>
    <div class="alert info">改 <code>strengthEquivalent</code>（相对 TNT 强度）影响<b>所有用该装药类型的弹药</b>的爆炸威力。
      例如把 <code>tnt</code> 的强度改成 2.0，所有 tnt 装药的炮弹威力翻倍。留空 = 不改。
      值来自真实 dump：tnt=1.0 / rdx=1.6 / comp_b=1.31 / torpex=1.6 / h10=1.7。</div>
    <div class="toolbar"><input id="exp_q" placeholder="搜索装药类型名" style="width:220px">
      <span class="hint">共 ${list.length} 种装药类型</span></div>
    <div style="max-height:52vh;overflow:auto"><table>
      <thead><tr><th>装药类型</th><th>strengthEquivalent 强度</th><th>brisanceEquivalent 猛度</th></tr></thead>
      <tbody id="exp_rows">${list.map(row).join('')}</tbody></table></div>
    <div class="foot"><button class="ghost" data-close>取消</button>
      <button class="primary" id="exp_go">写入内存</button></div>`;
  $('#dlg').classList.add('open');$('#mask').classList.add('open');
  $('#exp_q').oninput=e=>{
    const q=e.target.value.trim().toLowerCase();
    $$('#exp_rows tr').forEach(tr=>{
      tr.style.display=(!q||tr.dataset.exp.toLowerCase().includes(q))?'':'none';
    });
  };
  $$('#exp_rows input').forEach(inp=>inp.addEventListener('input',()=>{
    inp.classList.toggle('changed',inp.value!==inp.dataset.orig);
  }));
  $('#exp_go').onclick=async()=>{
    const changes=[];
    $$('#exp_rows tr').forEach(tr=>{
      const name=tr.dataset.exp;
      const fields={};
      tr.querySelectorAll('input[data-ef]').forEach(inp=>{
        if(inp.value!==inp.dataset.orig&&inp.value.trim()!=='') fields[inp.dataset.ef]=inp.value;
      });
      if(Object.keys(fields).length) changes.push({kind:'explosive_type',name,fields});
    });
    if(!changes.length){toast('没有改动');return}
    const j=await post('/api/save',{changes}); closeDlg();
    if(j.ok){toast('已写入内存：'+changes.length+' 种装药类型的能量密度');await loadExplosives();updateDirtyBadge()}
    else toast('失败：'+esc(j.results?.[0]?.error||j.error));
  };
}

export /* ---- 新增弹种 */
function newBulletDialog(){
  const d=M;
  const opts=[];
  d.weapons.forEach(w=>{
    if(!w.exists)return;
    w.belts.forEach(b=>{
      opts.push(`<optgroup label="${esc(w.path)}">`);
      if(b.kind==='section') opts.push(`<option value="${esc(w.path)}||${esc(b.id)}">section ${esc(wname(b.id,b.id))}（${b.bullets.length} 发）</option>`);
      b.bullets.forEach(bl=>opts.push(`<option value="${esc(w.path)}||${esc(b.id)}||${bl.i}">${esc(b.id)} #${bl.i} ${esc(wname(bl.bulletName,bl.bulletType))}</option>`));
      opts.push('</optgroup>');
    });
  });
  $('#dlg').innerHTML=`<h3>新增弹种（deepcopy 真实节点）</h3>
    <div class="hint">选一个炮文件里的弹种 → 复制 → 改名（自动加 _user）→ 补 lang → 可选并入弹链。</div>
    <div class="kv">
      <div style="grid-column:1/-1"><label>源弹种</label><select id="nb_src" style="width:100%">${opts.join('')}</select></div>
      <div><label>新 id（留空=源名_user）</label><input id="nb_id" class="wide" style="width:100%"></div>
      <div><label>显示名（中文）</label><input id="nb_label" class="wide" style="width:100%"></div>
      <div><label>短名</label><input id="nb_short" style="width:100%"></div>
      <div><label>放到哪条弹链（留空＝自动新建同名 section）</label><select id="nb_belt" style="width:100%"><option value="">不合并</option></select></div>
      <div><label>子弹数 bulletCount</label><input id="nb_cnt" style="width:100%" placeholder="留空＝沿用源弹"></div>
    </div>
    <div class="foot"><button class="ghost" data-close>取消</button>
      <button class="primary" id="nb_go">创建</button></div>`;
  $('#dlg').classList.add('open');$('#mask').classList.add('open');
  const srcSel=$('#nb_src');
  const fillBelts=()=>{
    const v=srcSel.value.split('||');
    const blk=v[0]; const bsel=$('#nb_belt'); bsel.innerHTML='<option value="">不合并</option>';
    (d.weapons.find(w=>w.path===blk)||{belts:[]}).belts.forEach(b=>{
      bsel.insertAdjacentHTML('beforeend',`<option value="${esc(b.id)}">${esc(b.id)}</option>`);
    });
  };
  srcSel.onchange=fillBelts; fillBelts();
  $('#nb_go').onclick=async()=>{
    const [blk,belt,idx]=srcSel.value.split('||');
    const ch={kind:'new_bullet',blk,unit:curUnit,
      source: idx===undefined ? belt : belt,       // 单发复制时 source 仍是这条弹链
      fromIndex: idx===undefined ? null : idx,     // 传了 fromIndex = 只复制一发
      newId:$('#nb_id').value.trim(),label:$('#nb_label').value.trim(),
      short:$('#nb_short').value.trim(),bulletCount:$('#nb_cnt').value.trim(),
      addToBelt:$('#nb_belt').value||null,
      register:true};   // 默认登记进 wpcost（否则游戏里看不到新弹种）
    const j=await post('/api/save',{changes:[ch]});
    closeDlg();
    if(j.ok){
      const r=j.results[0];
      toast('已创建 '+esc(r.newId||'')+'（'+esc(r.mode)+'）　lang: '+esc((r.lang?.keys||[]).join(', ')) +
            (r.lang?.fallback?'　（用模板条目补键）':''),8000);
      await reloadAmmo();
    }
    else toast('失败：'+esc(j.results?.[0]?.error||j.error));
  };
}


/* ===== 过渡期：window 别名（inline onclick / legacy 经典脚本按全局名调用）===== */
window.newBeltDialog = newBeltDialog;
window.explosivesDialog = explosivesDialog;
window.newBulletDialog = newBulletDialog;
