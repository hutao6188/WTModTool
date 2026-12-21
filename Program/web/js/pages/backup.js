export /* ============================================================================
 * WT 改模工具 · 备份 / 回滚 + 跨国复制（从 legacy/03-app-main.js 逐字符迁出）
 *
 * 形态：**经典脚本**（非 ES module）—— 见 ARCH-CONTRACT §8.1 / F1 接口合理化。
 * 加载位置：index.html 里 legacy/03 之后、已有 pages/* 之后
 *   <script src="/js/pages/backup.js?v=3.9.9"></script>
 * 归属：本文件里的符号都是显式登记在 web/js/global-api.json 的「全局 API 面」；
 *       新增/删除符号必须同步改清单，否则 tools/check_web_surface.py 会 FAIL。
 * 维护：只做逐字符搬运，**不要在这里顺手重构**；回滚 python B4-migrate.py restore backup。
 * ========================================================================== */

/* 以下符号自 legacy/03-app-main.js 原样搬入（顺序与原文一致，便于 diff）。 */

/* 跨国复制（mod 系统版）：写 Mod/wt_cross_nation，游戏重启后进目标国高级载具栏 */
async function crossNationDialog(){
  const unit=curUnit||(M&&M.unit)||'';
  if(!unit){toast('先在「载具」页打开一个载具');return}
  let info;
  try{ info=await api('/api/cross-mod'); }catch(e){ toast('读取失败：'+e.message); return; }
  const CN=info.countryNames||{};
  const countries=info.countries||[];
  const mine=(info.items||[]).filter(x=>x.base===unit||x.unit===unit);
  const cnName=c=>CN[c]||String(c).replace(/^country_/,'');
  const listHtml = mine.length
    ? `<table><thead><tr><th>新 id</th><th>国家</th><th>金币价</th><th>显示名</th><th></th></tr></thead><tbody>${
        mine.map(x=>`<tr><td class="pname">${esc(x.id)}</td><td>${esc(cnName(x.country))}</td>
          <td>${x.gold==null?'—':esc(String(x.gold))}</td><td>${esc(x.displayName||'')}</td>
          <td><button class="sm" data-cn-rm="${esc(x.id)}">移除</button></td></tr>`).join('')}</tbody></table>`
    : '<div class="hint">这个载具还没有跨国副本。</div>';
  $('#dlg').innerHTML=`<h3>跨国复制 → 目标国科技树</h3>
    <div class="alert info">把 <b>${esc(unit)}</b> ${
      (info.modLoader&&info.modLoader.schema==='new')
        ? '克隆到目标国科技树（0.9.5+：base=目标国同型现役车，模型/武器/装甲仍是母体原车，走研发线）'
        : '复制到目标国的<b>高级载具栏</b>（金币购买、等级沿用母体）'}<br>
      写入 <b>Mod/wt_cross_nation</b>（检测到 mod_loader = <b>${esc((info.modLoader||{}).version||'未识别')}</b>），<b>重启游戏后生效</b>（游戏启动时自动重建资源）。</div>
    <div class="kv">
      <div><label>目标国家</label><select id="cn_country">${countries.map(c=>`<option value="${esc(c)}">${esc(cnName(c))}</option>`).join('')}</select></div>
      <div><label>金币价（仅 0.9.5 旧版生效）</label><input id="cn_gold" type="number" min="0" max="1000000" value="10000"></div>
    </div>
    <div class="kv">
      <div><label>显示名（留空 = 沿用母体名）</label><input id="cn_name" placeholder="例如：豹 2A8 (US)"></div>
    </div>
    <div style="margin-top:var(--sp-5)"><b>已有的跨国副本</b></div>
    <div id="cn_list">${listHtml}</div>
    <div class="foot"><button class="ghost" data-close>关闭</button><button class="primary" id="cn_go">复制一份</button></div>`;
  $('#dlg').classList.add('open');$('#mask').classList.add('open');
  const bindRm=()=>$$('#cn_list button[data-cn-rm]').forEach(b=>b.onclick=async()=>{
    const id=b.dataset.cnRm;
    const j=await post('/api/cross-mod',{action:'remove',id});
    if(j.ok){ toast('已移除 '+id+'（重启游戏后生效）'); refreshModsPending(); crossNationDialog(); }
    else toast('移除失败：'+esc(j.error||''));
  });
  bindRm();
  $('#cn_go').onclick=async()=>{
    try{
      const country=$('#cn_country').value;
      const gold=($('#cn_gold').value||'').trim();
      const displayName=($('#cn_name').value||'').trim();
      const j=await post('/api/cross-mod',{action:'add',base:unit,country,gold,displayName});
      if(j.ok){ toast('已复制 → '+esc(j.id)+'（重启游戏后生效）',7000); await refreshModsPending(); crossNationDialog(); }
      else toast('失败：'+esc(j.error||''));
    }catch(e){ toast('复制出错：'+esc(e.message||e)); }
  };
}

export /* 复制载具（本国）：把当前载具在本国高级载具栏复制 N 份（复用跨国复制的 mod 系统） */
async function duplicateDialog(){
  const unit=curUnit||(M&&M.unit)||'';
  if(!unit){toast('先在「载具」页打开一个载具');return}
  let info;
  try{ info=await api('/api/cross-mod?unit='+encodeURIComponent(unit)); }
  catch(e){ toast('读取失败：'+e.message); return; }
  const CN=info.countryNames||{};
  const u=UNITS.find(x=>x.id===unit)||{};
  const cnName=info.unitCountryName||CN[info.unitCountry]||String(info.unitCountry||'—').replace(/^country_/,'');
  const mine=(info.items||[]).filter(x=>x.base===unit||x.unit===unit);
  const listHtml = mine.length
    ? `<table><thead><tr><th>新 id</th><th>国家</th><th>金币价</th></tr></thead><tbody>${
        mine.map(x=>`<tr><td class="pname">${esc(x.id)}</td>
          <td>${esc(CN[x.country]||String(x.country||'').replace(/^country_/,''))}</td>
          <td>${x.gold==null?'—':esc(String(x.gold))}</td></tr>`).join('')}</tbody></table>`
    : '<div class="hint">这个载具还没有复制副本。</div>';
  $('#dlg').innerHTML=`<h3>复制载具 → 本国科技树</h3>
    <div class="alert info">把 <b>${esc(u.name||unit)}</b>（${esc(cnName)}）${
      (info.modLoader&&info.modLoader.schema==='new')
        ? '在本国科技树复制 N 份（0.9.5+：base=同型现役车，模型/武器仍是母体原车，走研发线）'
        : '在本国<b>高级载具栏</b>复制 N 份（金币购买、等级沿用母体）'}<br>
      写入 <b>Mod/wt_cross_nation</b>（检测到 mod_loader = <b>${esc((info.modLoader||{}).version||'未识别')}</b>），<b>重启游戏后生效</b>（游戏启动时自动重建资源）。</div>
    <div class="kv">
      <div><label>复制几辆（1-10）</label><input id="dup_count" type="number" min="1" max="10" value="1"></div>
      <div><label>金币价（仅 0.9.5 旧版生效）</label><input id="dup_gold" type="number" min="1" max="1000000" value="10000"></div>
    </div>
    <div style="margin-top:var(--sp-5)"><b>已有的复制副本</b></div>
    <div id="dup_list">${listHtml}</div>
    <div class="foot"><button class="ghost" data-close>关闭</button><button class="primary" id="dup_go">开始复制</button></div>`;
  $('#dlg').classList.add('open');$('#mask').classList.add('open');
  $('#dup_go').onclick=async()=>{
    try{
      const count=parseInt($('#dup_count').value,10);
      const gold=($('#dup_gold').value||'').trim();
      const j=await post('/api/cross-mod',{action:'duplicate',unit,count,gold});
      if(j.ok){
        toast('已复制 '+((j.created||[]).length)+' 份到本国高级栏（重启游戏后生效）',7000);
        await loadUnits();          // 刷新科技树/列表（复用现有刷新逻辑）
        await refreshModsPending(); // 顶栏计入 Mod 待生效条数
        duplicateDialog();          // 重新打开以显示新副本
      }
      else toast('复制失败：'+esc(j.error||''));
    }catch(e){ toast('复制出错：'+esc(e.message||e)); }
  };
}

/* ===== 自 legacy/03-app-main.js 迁入的「解析期绑定语句」
 * 行为等价：绑定从 03 解析期挪到本页脚本加载时，仍在用户可交互之前。
 * 二期 ESM 化时这些绑定改为 addEventListener 即可删除。 ===== */
$('#btnCross').onclick=crossNationDialog;
$('#btnDup').onclick=duplicateDialog;


/* ===== 过渡期：window 别名（inline onclick / legacy 经典脚本按全局名调用）===== */
window.crossNationDialog = crossNationDialog;
window.duplicateDialog = duplicateDialog;
