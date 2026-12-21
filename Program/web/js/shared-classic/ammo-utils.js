/* ============================================================================
 * WT 改模工具 · 共享工具（弹药/机炮卡片：弹药页与飞机挂载页共用）（从 legacy/03-app-main.js 逐字符迁出）
 *
 * 形态：**经典脚本**（非 ES module）—— 见 ARCH-CONTRACT §8.1 / F1 接口合理化。
 * 加载位置：index.html 里紧跟 legacy/03 之后、所有 pages 之前（shared-classic 层）
 *   <script src="/js/shared-classic/ammo-utils.js?v=3.9.9"></script>
 * 归属：本文件里的符号都是显式登记在 web/js/global-api.json 的「全局 API 面」；
 *       新增/删除符号必须同步改清单，否则 tools/check_web_surface.py 会 FAIL。
 * 维护：只做逐字符搬运，**不要在这里顺手重构**；回滚 python B4-migrate.py restore shared-classic-ammo。
 * ========================================================================== */

/* 以下符号自 /js/pages/ammo.js 原样搬入（顺序与原文一致，便于 diff）。 */

function ammoPickCat(cat,it){
  const c=String(cat||'').toLowerCase();
  const stem=String((it&&it.stem)||'').toLowerCase();
  // 干扰弹 / 热焰弹 / 干扰箔：目录里 category 是 rocket，但不是火箭弹（_add_pod 结尾的是吊舱，不在这儿）
  if(/^(chaff|flare)[_\-]|^delta_ng_/.test(stem) && !/_add_pod$/.test(stem)) return 'cm';
  if(c==='mod') return 'mod';
  if(c==='countermeasure' || c==='countermeasure_pod') return 'cm';
  if(c==='targeting_pod') return 'targeting_pod';
  if(c==='gunpod') return 'gunpod';
  if(c==='drop_tank') return 'tank';
  if(c==='torpedo') return 'torpedo';
  if(c==='bomb' || c==='depth_charge') return 'bomb';
  if(c==='guided_bomb') return 'guided_bomb';
  if(c==='rocket') return 'rocket';
  // ② 导弹（炮射/反坦克/空对地/空对空）统一归「炮射导弹 / 导弹」一栏：
  //    炮弹（AP/APDS/HE/HEAT…）与导弹是两套东西，混在一栏玩家很难找。
  // ④ 玩家自制钢针（apds_fs 类 / *_user 钢针）单独归「玩家自制钢针」
  if(/apds_fs|apfsds/.test(stem) && (c==='mod' || /_user/.test(stem))) return 'mod_apfsds';
  if(c==='missile_aam' || c==='missile_agm' || c==='missile_atgm' || c==='missile') return 'missile';
  if(c.includes('missile') || c==='aam' || c==='atgm' || c==='agm') return 'missile';
  if(c.includes('rocket')) return 'rocket';
  if(c.includes('bomb') || c==='other' || c==='container') return 'bomb';   // 反潜深弹/未知仍归炸弹
  return 'bomb';
}

function missileEditorHtml(w){
  const r=w.rocket||{};
  const fld=(k,label,unit)=> r[k]!==undefined && r[k]!==null
    ?`<div><label title="${esc(tipKey(k,label))}">${esc(cnLabel(label))}${unit?` <span class="hint">(${unit})</span>`:''}</label>
       <input data-rk="${k}" data-blk="${esc(w.path||'')}" value="${num(r[k])}" data-orig="${num(r[k])}" title="${esc(tipKey(k,label))}"></div>`:'';
  const gd=(r.guidance&&r.guidance.seekers&&r.guidance.seekers.length)?r.guidance.seekers.join(', '):'';
  const main=ROCKET_FLDS.filter(f=>!f[3]).map(f=>fld(f[0],f[1],f[2])).join('');
  const adv=ROCKET_FLDS.filter(f=>f[3]).map(f=>fld(f[0],f[1],f[2])).join('');
  // 档案里没有的字段不渲染输入框（写了也没意义），但要说明，别让玩家以为漏了
  const absent=ROCKET_FLDS.map(f=>f[0]).filter(k=>r[k]===undefined||r[k]===null);
  const absentHint=absent.length
    ? `<div class="hint" style="margin:var(--sp-1) 0 var(--sp-3)">该弹档案里没有这些字段，所以不显示输入框：
         ${absent.map(k=>'<code>'+esc(k)+'</code>').join(' ')}
         ${r.propulsion?'（动力段在下面的 propulsion 块里，格式见说明）':''}</div>`
    : '';
  // fix295：弹种域（对地/对空）—— 后端 guidanceDomain 优先（与后端 guidance_domain 同规则），
  // 旧接口/变体没带时按 role / category 兜底。红外供体按弹种域限制：对地弹不出现 AIM-9L。
  const gcDom = w.guidanceDomain
    || ((w.role==='air'||w.role==='ground') ? w.role
        : (/aam/.test(String(w.category||'')) ? 'air'
          : (/agm|atgm/.test(String(w.category||'')) ? 'ground'
            : (/^(rocket|missile)$/.test(String(w.category||'')) ? 'ground' : ''))));
  const gcLegacy = w.guidanceLegacy || '';
  const gcT=(k,fb,params)=>{ if(!k) return fb||''; try{ return (typeof I18N!=='undefined'&&I18N&&I18N.t)?I18N.t(k,params):(fb||k); }catch(e){ return fb||k; } };
  const gcTargets=(typeof GUIDANCE_TARGETS!=='undefined'?GUIDANCE_TARGETS:[]);
  const gcOpts=gcTargets.filter(g=>{
    const gd=g[3]||'';
    if(!gd) return true;
    if(!gcDom) return g[0]==='ir';      // 弹种域未知 → 只给「自动选供体」，不让手选错域
    return gd===gcDom;                  // 只给与本弹弹种域匹配的红外供体
  }).map(g=>`<option value="${g[0]}" title="${esc(g[5]?gcT(g[5],g[2]):(g[2]||''))}">${esc(g[4]?gcT(g[4],g[1]):(g[1]||g[0]))}</option>`).join('');
  const gcDomNote = gcDom==='ground'
    ? gcT('ui.text.11046','本弹判定为对地弹：红外供体只提供「对地红外（IR ground）」；对空红外（IR AAM / AIM-9L）不可选。')
    : (gcDom==='air'
      ? gcT('ui.text.11047','本弹判定为对空弹：红外供体只提供「对空红外（IR AAM）」；对地红外（IR ground / AGM-65D）不可选。')
      : '');
  const gcLegacyName={ir_aam:'AIM-9L', ir_ground:'AGM-65D', tv:'AGM-65B', laser:'AGM-114K',
                      radar_active:'AIM-120C', radar_semi:'AGM-122', saclos:'TOW', sns:'GROM-1'};
  const gcLegacyAlert = gcLegacy
    ? `<div class="alert warn" style="margin:var(--sp-2) 0" data-gc-legacy="1">⚠ ${esc(gcT('ui.text.11048',
        '旧版「只换块」转换留下的坏弹（导引头/弹道块与母体 {t1} 一致，但顶层仍是旧制导）：旧输出不会自动更新，请在下方重新转换一次',
        {t1:gcLegacyName[gcLegacy]||gcLegacy}))}</div>`
    : '';
  const seekerSel=`<div style="margin:var(--sp-4) 0 var(--sp-1);font-weight:600;color:var(--acc)">制导方式</div>
    <div class="alert warn" style="margin:var(--sp-2) 0">改制导方式 = <b>整体换结构</b>：把 <code>guidance</code> 整块（顶层 + seeker/autopilot/table）换成母体，只保留通用标量（breakLockMaxTime/warmUpTime/workTime/lockTimeOut/acquisitionTime/惯导）；旧制导专用字段一律丢弃——只换块或只改 <code>guidanceType</code> 字符串会导致锁不了/打不出去。<b>红外/电视/激光/雷达主动/半主动结构不同</b>，按目标类型 + 弹种/目标域选母体；跨域（对空↔对地）沿用母体标志可能锁不了，留意下方提示。</div>
    ${gcDomNote?`<div class="hint" style="margin:var(--sp-1) 0;color:var(--acc)" data-gc-domnote="1">${esc(gcDomNote)}</div>`:''}
    ${gcLegacyAlert}
    <div class="seg-fields">
      <div><label title="当前制导方式（由 guidanceType + seeker 块判定，只读）">当前制导</label>
        <input value="${esc(r.guidanceLabel||GUIDANCE_TYPE_CN[r.guidanceType]||r.guidanceType||'无制导')}" disabled></div>
      <div><label title="整体换结构：把整枚弹的 guidance 块换成对应母体的结构（含顶层标量）。红外已按弹种域区分对地（IR ground / AGM-65D）与对空（IR AAM / AIM-9L）">改成（整体换结构）</label>
        <select data-gc="${esc(w.path||'')}">
          <option value="">— 选择目标制导 —</option>
          ${gcOpts}
        </select></div>
    </div>
    <div style="margin:var(--sp-2) 0">
      <button class="sm primary" data-gc-apply="${esc(w.path||'')}">应用改制导方式</button>
      <button class="sm ghost" data-revert-weapon="${esc(w.path||'')}" title="丢弃该武器文件（含 _default 副本）本会话的全部 in-memory 编辑，回到归档原值">还原此武器原值</button>
    </div>
    <div class="seg-fields" style="margin-top:var(--sp-3)">
      <div><label title="锁定/跟踪告警音 guidanceSfx：alarm_con_scan=圆锥扫描告警、alarm_spin_scan=旋转扫描告警。只影响告警音效，不影响实际跟踪">跟踪告警音</label>
        ${optSelect(`data-rk="guidanceSfx" data-blk="${esc(w.path||'')}" data-orig="${esc(r.guidanceSfx||'')}" title="guidanceSfx：锁定/跟踪告警音"`, r.guidanceSfx, ['alarm_con_scan','alarm_spin_scan'])}</div>
    </div>`;
  return `<div class="belt">
    <div class="bh"><span class="id" title="${esc(w.path||'')}">${esc(wname(r.bulletName||w.path,w.categoryCn))}</span>
      <span class="tag mis">${esc(w.categoryCn)}</span>
      ${w.roleCn?`<span class="tag" title="武器用途：对空/对地/吊舱">${esc(w.roleCn)}</span>`:''}
      ${r.bulletType?`<span class="tag" title="${esc(ARMOR_TIPS.bulletType)}">bulletType ${esc(r.bulletType)}</span>`:''}
      ${r.guidanceType?`<span class="tag ok" title="当前制导方式（guidanceType + seeker 块）">${esc(r.guidanceLabel||GUIDANCE_TYPE_CN[r.guidanceType]||r.guidanceType)}</span>`:''}
      ${gd?`<span class="tag">导引头 ${esc(gd)}</span>`:''}
    </div>
    <div class="bb">
      <div style="margin:var(--sp-4) 0 var(--sp-2);display:flex;gap:var(--sp-4);align-items:center;flex-wrap:wrap"><b style="color:var(--acc)">${esc(gcT('ui.text.11206','基础参数（默认显示）'))}</b><span class="hint">装药 / 速度 / 过载 / 射程 / 制导方式</span><button type="button" class="sm ghost" data-glossary-open="firepower">${esc(gcT('ui.text.11177','参数词典'))}</button></div>
      <div class="hint" style="margin:var(--sp-1) 0 var(--sp-3)">
        <span title="导弹/火箭 = rocketGun + 顶层 rocket 块（不是炮的 bullet 列表）。改的是整份武器文件，同型号共享。可承受过载=loadFactorMax、动力段=timeFire、阻力=dragCx（+CxK 修正）">导弹/火箭参数（悬停看说明）</span>
        <b title="动力段射程 ≈ 初速(startSpeed) × 动力段时长(timeFire)；动力段后靠惯性滑行，受阻力(dragCx)衰减；上限看 maxDistance/rangeMax。推力 force 一般 1000~15000 N，改太低（如 &lt;1000）导弹飞不动">射程 ≈ startSpeed × timeFire · force 1000~15000 N</b>
        <span class="hint" title="fix299：导弹气动（dragCx/CxK/CyK/CyMaxAoA/wingAreaMult/fins*/distFromCmToStab/CyMachMult 曲线…）已移到下方「导弹气动（简易 ● 详细）」，带中文说明；两档都能改并保存">气动 → 下方「导弹气动（简易 ● 详细）」</span>
      </div>
    ${seekerSel}
    ${absentHint}
    <div class="kv">${main}</div>
    ${adv?`<details class="fold"><summary>${esc(gcT('ui.text.11207','高级参数（默认折叠）'))} · 推力 / 质量 / 射程 / 战斗部</summary><div class="hint" style="margin:var(--sp-2) 0;color:var(--warn)">⚠ ${esc(gcT('ui.text.11208','以下参数影响物理模拟/制导逻辑，改错可能导致不发射或抖动。'))}</div><div class="kv">${adv}</div></details>`:''}
    ${seekerDetailHtml(r.seekerDetail,w.path)}
    ${propulsionHtml(r)}
    </div></div>`;
}

function bombEditorHtml(w){
  const b=w.bomb||{};
  const fld=(k,label,unit)=> b[k]!==undefined && b[k]!==null
    ?`<div><label title="${esc(tipKey(k,label))}">${esc(cnLabel(label))}${unit?` <span class="hint">(${unit})</span>`:''}</label>
       <input data-bk="${k}" data-blk="${esc(w.path||'')}" value="${num(b[k])}" data-orig="${num(b[k])}" title="${esc(tipKey(k,label))}"></div>`:'';
  const sel=(k,label,options)=> options&&options.length
    ?`<div><label title="${esc(tipKey(k,label))}">${esc(cnLabel(label))}</label>
       ${optSelect(`data-bk="${k}" data-blk="${esc(w.path||'')}" data-orig="${esc(b[k]||'')}" title="${esc(tipKey(k,label))}"`, b[k], options)}</div>`:'';
  return `<div class="belt">
    <div class="bh"><span class="id" title="${esc(w.path||'')}">${esc(wname(w.path,w.categoryCn))}</span>
      <span class="tag mis">${esc(w.categoryCn)}</span>
      ${b.bulletType?`<span class="tag">bulletType ${esc(b.bulletType)}</span>`:''}
    </div>
    <div class="bb"><div class="hint" style="margin:var(--sp-1) 0 var(--sp-3)">炸弹 = <code>bombGun</code> + 顶层 <code>bomb</code> 块（不是炮的 bullet 列表）。
      装药 <code>explosiveType</code>（下拉）+ <code>explosiveMass</code>。改的是整份炸弹文件，同型号共享。</div>
    <div class="kv">
      ${sel('explosiveType','装药类型 explosiveType',EXPLOSIVE_TYPES)}
      ${sel('bulletType','弹型 bulletType',BULLET_TYPES)}
      ${fld('explosiveMass','装药质量 explosiveMass','kg')}
      ${fld('mass','炸弹质量 mass','kg')}
      ${fld('caliber','口径 caliber','m')}
      ${fld('length','长度 length','m')}
      ${fld('dragCx','阻力系数 dragCx')}
      ${fld('warheadMass','战斗部质量 warheadMass','kg')}
    </div>
    ${seekerFieldsHtml(b.seeker,w.path)}
    </div></div>`;
}

function bindAmmo(){
  /* 载具「弹药」页的输入框同样要打 .changed 标记（黄色边框），和弹药库/其它页签一致；
     否则保存后 data-orig 刷新依赖的 .changed 一直为空（历史缺口，见 refreshOrigAfterSave）。 */
  $$('#tabbox input,#tabbox select').forEach(inp=>inp.addEventListener('input',()=>{
    inp.classList.toggle('changed',inp.value!==inp.dataset.orig);
  }));
  $$('#tabbox button[data-exp]').forEach(btn=>btn.onclick=()=>{
    const row=document.querySelector(`tr[data-exp-row="${cssq(btn.dataset.exp)}"]`);
    if(row){row.classList.toggle('hide');btn.textContent=row.classList.contains('hide')?'展开':'收起'}
  });
  $$('#tabbox button[data-bullet-del]').forEach(btn=>btn.onclick=async()=>{
    const [blk,belt,bname]=btn.dataset.bulletDel.split('|');
    if(!blk||!bname){toast('缺 blk / bulletName');return}
    /* fix306/307：确认框文案显式走词表（ui.toast.094 末尾自带换行），交互走统一 uiConfirm */
    if(!(await window.uiConfirm(I18N.t('ui.toast.094')+bname))) return;
    const _row=btn.closest('tr'); const _force=!!(_row&&_row.querySelector('[data-bullet-force]')&&_row.querySelector('[data-bullet-force]').checked);
    const j=await post('/api/save',{changes:[{kind:'bullet_remove',unit:curUnit,blk,belt,bulletName:bname,force:_force}]});
    const r=(j.results||[])[0]||{};
    if(j.ok&&r.ok!==false){
      toast('已删除 '+esc(bname),5000);
      // ★ 必须重渲染：删完弹后弹链弹数变了，DOM 里还留着旧行/旧 data-ci，
      //   下一次保存（哪怕只是改发动机）就会把越界的 index 一起提交 → 后端报「弹序号越界」。
      try{ await reloadAmmo(); }catch(e){}
    }else toast('失败：'+esc(r.error||j.error),12000,true);
  });
  $$('#tabbox button[data-bullet-fix]').forEach(btn=>btn.onclick=async()=>{
    const [blk,belt,bname]=btn.dataset.bulletFix.split('|');
    if(!blk||!bname){toast('缺 blk / bulletName');return}
    btn.disabled=true;
    try{
      const j=await post('/api/ammo-chain/repair',{unit:curUnit,blk,bulletName:bname});
      if(j&&j.ok){
        toast(I18N.t('ui.toast.10787',{t1:esc(bname),t2:esc((j.fixed||[]).join('、')||'—')}),9000);
        try{ await reloadAmmo(); }catch(e){}
      } else toast(I18N.t('ui.toast.10788',{t1:esc(j&&(j.note||j.error)||'')}),12000,true);
    } finally { btn.disabled=false; }
  });
  /* 删弹链（belt_remove）：只对本工具建的 *_user section 显示按钮；原厂弹链由后端护栏拒绝 */
  $$('#tabbox button[data-belt-del]').forEach(btn=>btn.onclick=async()=>{
    const [blk,belt]=btn.dataset.beltDel.split('|');
    if(!blk||!belt){toast(I18N.t('ui.toast.198'));return}
    /* 确认框文案必须显式取译文（belt 是数据名，原样传入） */
    if(!(await window.uiConfirm(I18N.t('ui.text.9965',{t1:belt})))) return;
    const j=await post('/api/save',{changes:[{kind:'belt_remove',unit:curUnit,blk,belt}]});
    const r=(j.results||[])[0]||{};
    if(j.ok&&r.ok){ toast(I18N.t('ui.toast.197',{t1:esc(belt)})+(r.note?'（'+esc(r.note)+'）':''),9000); reloadAmmo(); }
    else toast(I18N.t('ui.toast.011')+esc(r.error||j.error||I18N.t('ui.js.122')),12000,true);
  });
  $$('#tabbox button[data-mult]').forEach(btn=>btn.onclick=()=>{
    const [blk,belt]=btn.dataset.mult.split('|');
    $('#dlg').innerHTML=`<h3>整条弹链（所有弹位） ×N：<span class="mono">${esc(beltNameCn(belt))}</span></h3>
      <div class="alert info">对这条弹链里的<b>每一发</b>同时乘倍数（空 = 不改）。装药 ×N 是“一发更疼”，
      破片系数 ×N 是“碎片更多”。</div>
      <div class="kv">
        <div><label title="装药质量 explosiveMass 的倍数：越大爆炸威力越高">装药 ×</label><input id="mx_exp" value="2"></div>
        <div><label title="弹丸质量 mass 的倍数：影响德马尔穿深（越重越穿）">弹重 ×</label><input id="mx_mass" value="1"></div>
        <div><label title="破片系数 countPortion 的倍数：越大碎片越多">破片系数 ×</label><input id="mx_cp" value="1"></div>
        <div><label title="命中威力 hitpower 的倍数：越大远距离穿深衰减越少">命中威力 ×</label><input id="mx_hp" value="1"></div>
      </div>
      <div class="foot"><button class="ghost" data-close>取消</button>
        <button class="primary" id="mx_go">应用</button></div>`;
    $('#dlg').classList.add('open');$('#mask').classList.add('open');
    $('#mx_go').onclick=async()=>{
      const body={changes:[{kind:'bullet_mult',blk,belt,
        explosiveMassFactor:$('#mx_exp').value||1,massFactor:$('#mx_mass').value||1,
        countPortionFactor:$('#mx_cp').value||1,hitpowerFactor:$('#mx_hp').value||1}]};
      const j=await post('/api/save',body); closeDlg();
      if(j.ok){toast('已写入内存：'+JSON.stringify(j.results[0].wrote??j.results[0].touched));reloadAmmo()}
      else toast('失败：'+esc(j.results?.[0]?.error||j.error));
    };
  });
  const nb=$('#btnNew'); if(nb) nb.onclick=newBulletDialog;
  const aa=$('#btnAddAmmo'); if(aa) aa.onclick=addAmmoDialog;
  const eb=$('#btnExplosives'); if(eb) eb.onclick=explosivesDialog;
  const bd=$('#btnAmmoDist'); if(bd) bd.onclick=openAmmoDistributeDialog;
  /* 「加入此炮弹 / 移除此炮弹」：只改本车 wpcost（+ 本车 blk 占位），不动共享炮文件 */
  $$('#tabbox button[data-ammo-unlock]').forEach(btn=>{
    btn.onclick=()=>ammoUnlockToggle(btn, btn.dataset.ammoUnlock, true);
  });
  $$('#tabbox button[data-ammo-lock]').forEach(btn=>{
    btn.onclick=()=>ammoUnlockToggle(btn, btn.dataset.ammoLock, false);
  });
  /* 显示/收起「本车没有的弹种」：只切 CSS 类 + 计数，不重渲染（免得把正在编辑的输入值冲掉） */
  const cbs=$('#cbShowShared');
  if(cbs) cbs.onchange=()=>{
    AMMO_SHOW_SHARED=cbs.checked;
    const tb=$('#tabbox'); if(tb) tb.classList.toggle('show-shared', AMMO_SHOW_SHARED);
    const st=ammoBeltStats(M);
    const cnt=$('#ammoBeltCnt');
    if(cnt) cnt.textContent='弹链 '+(AMMO_SHOW_SHARED?st.total:st.shown);
  };
  /* 导引头全量参数搜索框（fix270） */
  $$('.sd-search').forEach(inp=>{
    if(inp.__sdBound) return;
    inp.__sdBound=true;
    inp.addEventListener('input',()=>{
      const q=inp.value.trim().toLowerCase();
      const root=inp.closest('[data-sd-root]')||document;
      root.querySelectorAll('.sd-grp').forEach(g=>{
        let n=0;
        g.querySelectorAll('.sd-f').forEach(f=>{
          const hit=!q||(f.dataset.key||'').toLowerCase().includes(q);
          f.classList.toggle('hide',!hit);
          if(hit) n++;
        });
        g.classList.toggle('hide',!!q && n===0);
        const c=g.querySelector('.sd-cnt'); if(c) c.textContent=n;
      });
    });
  });
  $$('#tabbox input,#tabbox select').forEach(inp=>{
    const refresh=()=>{
      let seg=inp.closest('.seg');
      if(!seg && inp.dataset.ci!=null && inp.dataset.belt!=null && inp.dataset.blk!=null){
        const tr=document.querySelector(`tr[data-exp-row="${cssq(inp.dataset.blk+'|'+inp.dataset.belt+'|'+inp.dataset.ci)}"]`);
        if(tr) seg=tr.querySelector('.seg');
      }
      if(seg) recalcSeg(seg);
    };
    const onChange=()=>{
      inp.classList.toggle('changed',inp.value!==inp.dataset.orig);
      refresh();   // 效果预览即时更新
    };
    inp.addEventListener('input',onChange);
    inp.addEventListener('change',onChange);
  });
}

async function reloadAmmo(){
  const m=await api('/api/ammo/'+encodeURIComponent(curUnit));
  if(!m.error){M=m;renderTab()}
}
