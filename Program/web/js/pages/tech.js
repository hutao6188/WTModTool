export /* ============================================================================
 * WT 改模工具 · 科技树 / 载具列表 / 跨国管理（从 legacy/03-app-main.js 逐字符迁出）
 *
 * 形态：**经典脚本**（非 ES module）—— 见 ARCH-CONTRACT §8.1 / F1 接口合理化。
 * 加载位置：index.html 里 legacy/03 之后、已有 pages/* 之后
 *   <script src="/js/pages/tech.js?v=3.9.4"></script>
 * 归属：本文件里的符号都是显式登记在 web/js/global-api.json 的「全局 API 面」；
 *       新增/删除符号必须同步改清单，否则 tools/check_web_surface.py 会 FAIL。
 * 维护：只做逐字符搬运，**不要在这里顺手重构**；回滚 python B4-migrate.py restore tech。
 * ========================================================================== */

/* 以下符号自 legacy/03-app-main.js 原样搬入（顺序与原文一致，便于 diff）。 */

function buildFilters(){
  const kinds=[['tank','坦克'],['air','飞机'],['helicopter','直升机'],['ship','舰船'],['human','飞行员']];
  $('#kindChips').innerHTML=`<span class="lbl">载具</span>`+kinds.map(([k,n])=>
    `<button type="button" class="${FILTER.kind===k?'on':''}" data-kind="${k}" aria-pressed="${FILTER.kind===k}">${n}</button>`).join('');
  const cs=['全部',...new Set(UNITS.map(u=>u.country))];
  const _modN=UNITS.filter(u=>u.mod).length;
  const _cs=_modN&&!cs.includes('mod')?cs.concat(['mod']):cs;
  const _cname=c=>c==='mod'?(window.I18N?I18N.t('ui.text.11019'):'MOD 载具'):c;
  $('#countryChips').innerHTML=`<span class="lbl">国家</span>`+_cs.map(c=>
    `<button type="button" class="${FILTER.country===c?'on':''}" data-c="${c}" aria-pressed="${FILTER.country===c}">${_cname(c)}${c==='mod'&&_modN?` <span class="tag warn">${_modN}</span>`:''}</button>`).join('');
  // 海军二级筛选：水域（远洋 / 绿水）。只对舰船显示。
  $('#waterChips').innerHTML = FILTER.kind==='ship'
    ? `<span class="lbl">水域</span>`+['全部','远洋','绿水'].map(w=>
        `<button type="button" class="${FILTER.water===w?'on':''}" data-w="${w}" aria-pressed="${FILTER.water===w}">${w}</button>`).join('')
    : '';
  $$('#kindChips button').forEach(e=>e.onclick=()=>{FILTER.kind=e.dataset.kind;buildFilters();renderUnits();_saveState()});
  $$('#countryChips button').forEach(e=>e.onclick=()=>{FILTER.country=e.dataset.c;buildFilters();renderUnits();_saveState()});
  $$('#waterChips button').forEach(e=>e.onclick=()=>{FILTER.water=e.dataset.w;buildFilters();renderUnits();_saveState()});
  // 占位/测试条目开关（默认关；有占位车才出现这一行）
  const phN=placeholderCount(FILTER.kind), phAll=placeholderCount();
  $('#phChips').innerHTML = (phAll&&(phN>0||SHOW_PLACEHOLDER))
    ? `<span class="lbl">占位</span><button type="button" class="${SHOW_PLACEHOLDER?'on':''}" data-ph="1" aria-pressed="${SHOW_PLACEHOLDER}" title="nt_ / ucav_ 等占位、测试、活动副本默认隐藏，避免误点（尤其和正式车同名时）。点开=常显；搜索框按 ID/名字搜到时会自动显示，不必开这个开关">${SHOW_PLACEHOLDER?'隐藏':'显示'}占位/测试（本类 ${phN}${phN!==phAll?' · 共 '+phAll:''}）</button>`
    : '';
  $$('#phChips button').forEach(e=>e.onclick=()=>{
    SHOW_PLACEHOLDER=!SHOW_PLACEHOLDER;
    try{ localStorage.setItem('wt_show_ph',SHOW_PLACEHOLDER?'1':'0'); }catch(_){}
    buildFilters(); renderUnits();
  });
}

export function rankLabel(r){
  const n=parseInt(r);
  if(isNaN(n)||n<1) return '无等级';
  const t=ROMAN[n]||n;
  return t+' 级';
}

export async function loadLayouts(){
  if(LAYOUTS_LOADING) return LAYOUTS_LOADING;
  LAYOUTS_LOADING=(async()=>{
    try{
      const all=await api('/api/techtree');
      if(!all || all.error) throw new Error((all&&all.error)||'返回格式异常');
      for(const ck in all){ for(const tk in all[ck]){ LAYOUTS[ck+'/'+tk]=all[ck][tk]; } }
    }catch(e){
      LAYOUTS_LOADING=null;      // B7：允许下次重试，并且明确告诉用户（不再静默）
      toast('科技树布局读取失败：'+esc((e&&e.message)||e)+'（列表视图仍可用，稍后会自动重试）',9000,true);
    }
    return LAYOUTS;
  })();
  return LAYOUTS_LOADING;
}

export function layoutCountry(lay){
  // 用出现次数最多的国家判定该 layout 属于哪国（避免个别缴获车干扰）
  const cnt={};
  for(const c of (lay.cells||[]).slice(0,40)){
    let u=unitById(c.id);
    if(!u) for(const ch of c.children||[]){ u=unitById(ch.id); if(u) break; }
    if(u && u.country) cnt[u.country]=(cnt[u.country]||0)+1;
  }
  let best=null, n=-1;
  for(const k in cnt){ if(cnt[k]>n){ n=cnt[k]; best=k; } }
  return best;
}

export function layoutFor(country, kind, water){
  const keys=KIND2TYPE[kind]||[];
  const cands=[];
  for(const ck in LAYOUTS){
    const tk=ck.split('/')[1];
    if(!keys.includes(tk)) continue;
    const lay=LAYOUTS[ck];
    if(layoutCountry(lay)!==country) continue;
    cands.push([tk,lay]);
  }
  if(!cands.length) return null;
  if(kind==='ship' && water && water!=='全部'){
    // 远洋→ships，绿水（近海）→boats（对应游戏 page 类型）；兼容旧的「近海/near」写法
    const want=(water==='绿水'||water==='近海'||water==='near')?'boats':'ships';
    const hit=cands.find(([tk])=>tk===want);
    if(hit) return hit[1];
  }
  return cands[0][1];
}

export async function loadCrossUnits(){
  try{
    const j=await api('/api/cross-mod');
    if(j&&Array.isArray(j.items)) CROSS_UNITS=j.items;
    else if(j&&j.error) toast('自定义/跨国载具读取失败：'+esc(j.error)+'（沿用上次的数据）',8000,true);   // B7
  }catch(e){
    toast('自定义/跨国载具读取失败：'+esc((e&&e.message)||e)+'（沿用上次的数据）',8000,true);   // B7
  }
  return CROSS_UNITS;
}

export function crossCountryName(it){
  return it.countryCn||COUNTRY_CN[it.country]||String(it.country||'').replace(/^country_/,'')||'—';
}

export function crossKindName(k){
  return ({tank:'陆军',air:'飞机',helicopter:'直升机',ship:'舰船'})[k]||'';
}

export /* 旧服务端（还没重启）的 /api/cross-mod 条目没有 kind 字段 → 从母体单位索引里推，
   这样筛选和卡片上的类型在「新前端 + 旧服务端」下也是对的。 */
function crossKindOf(it){
  return it.kind || ((it.unit && unitById(it.unit)) || {}).kind || '';
}

export function crossMetaLine(it){
  const parts=[crossCountryName(it), crossKindName(crossKindOf(it)),
               it.rank?rankLabel(it.rank):'',
               it.battleRating!=null?('BR '+num(it.battleRating)):''];
  return parts.filter(Boolean).join(' · ');
}

export function crossUnitMatches(it){
  if(FILTER.country!=='全部'&&crossCountryName(it)!==FILTER.country) return false;
  const k=crossKindOf(it);
  if(k&&FILTER.kind&&k!==FILTER.kind) return false;
  if(FILTER.kind==='ship'&&FILTER.water&&FILTER.water!=='全部'&&it.page){
    const want=(FILTER.water==='绿水'||FILTER.water==='近海'||FILTER.water==='near')?'boats':'ships';
    if(it.page!==want) return false;
  }
  const q=(FILTER.q||'').toLowerCase();
  if(q&&!((it.displayName||'')+' '+(it.id||'')+' '+(it.nameCn||'')+' '+(it.unit||'')).toLowerCase().includes(q)) return false;
  return true;
}

export function crossUnitImg(it){
  const fb=`/api/icon/${encodeURIComponent(it.icon||it.unit||it.id||'')}`;
  const kind=crossKindOf(it);
  // 新服务端直接给 img（母体侧视图，没有侧视图的用图标）；旧服务端没有 img → 自己拼 mother unitimg
  const primary = it.img || ((kind&&it.unit)?`/api/unitimg/${encodeURIComponent(kind)}/${encodeURIComponent(it.unit)}`:'');
  const src=primary||fb;
  return `<img class="tt-ico" src="${esc(src)}" loading="lazy" alt=""
    onerror="if(this.dataset.fb){this.style.visibility='hidden'}else{this.dataset.fb='1';this.src='${fb}'}">`;
}

export function crossUnitsStripHtml(){
  if(!CROSS_UNITS.length) return '';
  const shown=CROSS_UNITS.filter(crossUnitMatches);
  const cards=shown.map(it=>{
    const nm=it.displayName||it.id;
    const cn=(it.nameCn&&it.nameCn!==nm)?it.nameCn:'';
    // 打开「副本自己」而不是母体：原来 data-cross-open 用的是 it.unit（母体 id）→
    // 点跨国副本 = 打开原国籍那台车，改什么都写母体（用户反馈的"复制品仅继承原数据"）。
    // 服务端 unit_rel() 已支持按需把副本的独立 blk 载入 aces，所以直接用 it.id。
    const openId=String(it.id||'');
    const meta=crossMetaLine(it);
    return `<div class="ttv" data-cross-card="${esc(it.id)}" data-cross-open="${esc(openId)}"
      title="${esc(it.id)}｜母体：${esc(it.unit||'—')}${cn?'（'+esc(cn)+'）':''}｜${esc(meta)}">
      ${crossUnitImg(it)}
      <div class="tt-info">
        <div class="ttn">${esc(nm)} <span class="tag q" title="工具写的跨国/自定义副本，不在游戏原版科技树里">跨国/自定义</span></div>
        <div class="tti">${esc(meta||'—')}</div>
      </div>
      <button type="button" class="sm danger" data-cross-rm="${esc(it.id)}" data-cross-nm="${esc(nm)}"
        title="从工具里移除这个自定义载具（清 vehicles.json 条目 + 生成的 blk + 遗留 wpcost/shop 行）">×</button></div>`;
  }).join('');
  const hidden=CROSS_UNITS.length-shown.length;
  return `<div class="tt-custom-strip">
    <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
      <b>自定义 / 跨国载具</b><span class="tag q">${CROSS_UNITS.length} 个</span>
      <span class="hint">这些副本不在游戏原版科技树（shop.blk）里，所以在下面的树格里没有位置；属性、图、移除都在这里。</span>
      <span class="sp" style="flex:1"></span>
      ${hidden?`<span class="hint">当前筛选外还有 ${hidden} 个</span>`:''}
      <button type="button" class="sm ghost" data-cross-manage="1" title="列出自定义/跨国载具，逐个或一键移除">管理 / 全部移除</button>
    </div>
    ${shown.length?`<div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:8px">${cards}</div>`
      :`<div class="hint" style="margin-top:6px">当前筛选下没有自定义/跨国载具${hidden?'（换国家/类型筛选可看到）':''}</div>`}
  </div>`;
}

export function bindCrossStrip(){
  $$('#unitlist [data-cross-card]').forEach(el=>{
    el.onclick=async ev=>{
      if(ev.target.closest('[data-cross-rm]')) return;
      const uid=el.dataset.crossOpen;
      if(!uid){ toast('这个副本没有 id，无法打开修改页',6000); return; }
      toast(I18N.t('ui.toast.030')+' '+uid+I18N.t('ui.text.9300'),7000);
      if((await flushPendingEdits())===false) return; await openUnit(uid);
    };
  });
  $$('#unitlist [data-cross-rm]').forEach(b=>{
    b.onclick=ev=>{ ev.stopPropagation(); crossRemoveUnit(b.dataset.crossRm, b.dataset.crossNm||b.dataset.crossRm); };
  });
  $$('#unitlist [data-cross-manage]').forEach(b=>b.onclick=ev=>{ev.stopPropagation(); openCrossManage();});
}

export async function crossRemoveUnit(id, name){
  if(!confirm('确定移除「'+name+'」？\n\n会清理：\n· Mod/wt_cross_nation/vehicles.json 里的这一条\n· 该副本生成的 native/*.blk\n· 遗留的 wpcost / shop / catalog 同名行（如果有）\n\n不碰其它载具；游戏重启后生效。')) return;
  let j;
  try{ j=await post('/api/cross-mod',{action:'remove',id}); }
  catch(e){ toast('移除失败：'+esc(e.message||e),9000); return; }
  if(!j||!j.ok){ toast('移除失败：'+esc((j&&j.error)||''),9000); return; }
  const files=(j.files||[]).length;
  toast('已移除「'+name+'」：vehicles.json 已更新'+(files?('，删了 '+files+' 个 blk'):'')+
        (j.needsInstall?'；发现遗留 wpcost/shop 行，请再点「保存并安装」清理':'')+'（重启游戏后生效）',9000);
  await refreshModsPending();
  await loadCrossUnits();
  if(curUnit===id) curUnit=null;
  renderUnits();
}

export function openCrossManage(){
  const list=CROSS_UNITS.slice();
  const rows=list.map(it=>`<tr><td class="mono">${esc(it.id)}</td><td>${esc(it.displayName||'')}</td>
    <td>${esc(crossCountryName(it))}</td><td>${esc(crossKindName(crossKindOf(it)))}</td>
    <td>${esc(it.unit||'—')}</td><td>${esc(it.nativeFile||'—')}</td>
    <td><button type="button" class="sm danger" data-cross-mrm="${esc(it.id)}">移除</button></td></tr>`).join('');
  $('#dlg').innerHTML=`<h3>自定义 / 跨国载具管理 <span class="sub">Mod/wt_cross_nation</span></h3>
    <div class="alert info">这些载具由工具写进 <code>Mod/wt_cross_nation/vehicles.json</code>，游戏启动时由
      <code>backend/mod_loader.py</code> 建出来，所以不在原版 <code>shop.blk</code> 科技树里。
      「移除」会删该条目 + 它生成的 <code>native/*.blk</code>（只删没人引用的），并顺手清遗留的
      wpcost / shop / catalog 同名行；不碰其它载具。</div>
    <div style="max-height:46vh;overflow:auto"><table style="width:100%">
      <thead><tr><th>id</th><th>显示名</th><th>国家</th><th>类型</th><th>母体</th><th>nativeFile</th><th></th></tr></thead>
      <tbody>${rows||'<tr><td colspan="7" class="hint">没有自定义/跨国载具</td></tr>'}</tbody></table></div>
    <div class="foot"><button class="ghost" data-close>关闭</button>
      <button class="danger" id="cross_rm_all" ${list.length?'':'disabled'}>全部移除（${list.length}）</button></div>`;
  $('#dlg').classList.add('open'); $('#dlg').classList.add('wide'); $('#mask').classList.add('open');
  $$('#dlg button[data-close]').forEach(b=>b.onclick=()=>{closeDlg();renderUnits();});
  $$('#dlg [data-cross-mrm]').forEach(b=>b.onclick=async()=>{
    await crossRemoveUnit(b.dataset.crossMrm, (CROSS_UNITS.find(x=>x.id===b.dataset.crossMrm)||{}).displayName||b.dataset.crossMrm);
    if($('#dlg').classList.contains('open')) openCrossManage();
  });
  const all=$('#cross_rm_all');
  if(all) all.onclick=async()=>{
    if(!list.length) return;
    if(!confirm('确定把全部 '+list.length+' 个自定义/跨国载具都移除？\n（逐个清 vehicles.json + 生成的 blk，不可撤销；游戏重启后生效）')) return;
    let ok=0, bad=0, needs=false;
    for(const it of list){
      try{
        const j=await post('/api/cross-mod',{action:'remove',id:it.id});
        if(j&&j.ok){ ok++; needs=needs||!!j.needsInstall; } else bad++;
      }catch(e){ bad++; }
    }
    await loadCrossUnits(); renderUnits();
    await refreshModsPending();
    closeDlg();
    toast('已移除 '+ok+' 个'+(bad?('；失败 '+bad+' 个'):'')+(needs?'；有遗留 wpcost/shop 行，请再点「保存并安装」':'')+'（重启游戏后生效）',10000);
  };
}


export function renderUnits(){
  if(typeof FILTER!=='undefined' && FILTER.country==='mod'){
    // 恢复按顶部类型筛选：选飞机只看飞机 MOD、选坦克只看坦克 MOD
    const _list=UNITS.filter(u=>u.mod && (typeof FILTER==='undefined'||FILTER.kind===undefined||u.kind===FILTER.kind));
    const _kindN=_list.reduce((m,u)=>{m[u.kind]=(m[u.kind]||0)+1;return m;},{});
    const _kindLbl={tank:'坦克',air:'飞机',helicopter:'直升机',ship:'舰船',human:'飞行员'};
    const _allMod=UNITS.filter(u=>u.mod);
    $('#cnt').textContent=_list.length+' 台';
    const _lbl=k=>window.I18N?I18N.t('ui.text.'+k):'';
    const _summary=Object.entries(_kindN).map(([k,n])=>`${_kindLbl[k]||k} ${n}`).join(' · ');
    const _emptyHint=_allMod.length
      ? (window.I18N?I18N.t('ui.text.11027'):'当前类型没有 MOD 载具，试试切换到坦克/飞机')
      : (window.I18N?I18N.t('ui.text.11021'):'没有扫描到本地 MOD 载具：把载具放进 client/content/pkg_local 后重启工具');
    $('#unitlist').innerHTML=`<div class="card" id="modGrid"><h3>${_lbl(11019)||'MOD 载具'} <span class="sub">${_lbl(11020)||'本地导入'}</span> <span class="hint">${esc(_summary)}</span></h3>
      ${_list.length?'':`<div class="alert info">${esc(_emptyHint)}</div>`}
      <div class="mod-grid" style="display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:10px">${
        _list.map(u=>`<button class="card" data-unit="${esc(u.id)}" style="text-align:left;cursor:pointer;overflow:hidden;max-width:100%">
          <div class="ttn">${esc(u.name||u.id)} <span class="tag warn">MOD</span>${u.overrides?' <span class="tag">覆盖原版</span>':''}</div>
          <div class="hint">${esc(u.kind)}${u.modClass?(' · '+esc(u.modClass)):''}${u.battleRating!=null?(' · BR '+num(u.battleRating)):''}</div>
          <div class="hint" style="word-break:break-all;overflow-wrap:anywhere;white-space:normal;max-width:100%">${u.modPath?esc(u.modPath):''}</div>
          <div class="hint" style="word-break:break-all;overflow-wrap:anywhere;white-space:normal;max-width:100%">${(u.modWeapons||[]).slice(0,3).map(w=>esc((w.blk||'').split('/').pop())).join(' / ')}</div>
        </button>`).join('')}</div></div>`;
    return;
  }
  buildFilters();
  const q=FILTER.q.toLowerCase();
  const list=UNITS.filter(u=>u.kind===FILTER.kind
    && (FILTER.country==='全部'||u.country===FILTER.country)
    && (FILTER.kind!=='ship'||FILTER.water==='全部'||u.water===FILTER.water)
    && phVisible(u, FILTER.q)
    && (!q||u.name.toLowerCase().includes(q)||u.id.toLowerCase().includes(q)));
  $('#cnt').textContent=list.length+' 台';
  if(VIEW==='list'){ renderUnitList(list); applyTreeFlagBg(); return; }
  const lay=(FILTER.country==='全部')?null:layoutFor(FILTER.country, FILTER.kind, FILTER.water);
  const custom=crossUnitsStripHtml();          // 问题 1：自定义/跨国载具栏（科技树视图内）
  if(lay){
    $('#unitlist').innerHTML=`<div class="tt-custom-wrap">${custom}<div class="ttree" style="flex:1">${techTreeHtml(lay)}</div></div>`;
    bindTreeClicks(); bindCrossStrip();
  }else if(FILTER.country==='全部'){
    // 科技树是按国家分页的，不猜；国家选择统一走左侧筛选行，这里只给引导
    $('#unitlist').innerHTML=`<div class="tt-custom-wrap">${custom}<div class="ttree" style="flex:1">${techTreeCountryPicker()}</div></div>`;
    bindCrossStrip();
  }else{
    $('#unitlist').innerHTML=`<div class="tt-custom-wrap">${custom}<div class="ttree" style="flex:1"><div class="tt-pick"><div class="tt-pick-h">该国家/类型没有科技树数据（shop.blk 无对应 page）</div></div></div></div>`;
    bindCrossStrip();
  }
  applyTreeFlagBg();          // 国旗背景跟着「当前树的国家」走（全部 → 不显示）
}

export function techTreeCountryPicker(){
  /* 国家选择只保留筛选行一处入口，空态只给引导（不再重复渲染一排国家按钮） */
  return `<div class="tt-pick"><div class="tt-pick-h">科技树按国家分页（和游戏一致）</div>
    <div class="hint">请在上方「国家」筛选行选择国家</div></div>`;
}

export function bindTreeClicks(){
  $$('#unitlist [data-u]').forEach(e=>e.onclick=async ev=>{
    // 组（折叠载具）：点卡片任意位置 → 展开成员列表（不跳转）
    if(e.dataset.grp){ openGroupPopup(e, e.dataset.grp); return; }
    if(CMP_TREE_PICK){ cmpTakeTreeUnit(e.dataset.u); return; }   // 对比器选车：把车带回第 3 步
    if((await flushPendingEdits())===false) return; await openUnit(e.dataset.u);
  });
  $$('#unitlist .ttg').forEach(b=>b.onclick=async ev=>{
    ev.stopPropagation();
    const card=b.closest('[data-u]');
    openGroupPopup(card, b.dataset.grp||card?.dataset.grp);
  });
  // 折叠带里的小图标：点开的仍是对应载具
  $$('#unitlist .tt-cico').forEach(img=>img.onclick=async ev=>{
    ev.stopPropagation();
    if(CMP_TREE_PICK){ cmpTakeTreeUnit(img.dataset.u); return; }
    if((await flushPendingEdits())===false) return; await openUnit(img.dataset.u);
  });
  // 等级带折叠
  $$('#unitlist .tt-bandbtn').forEach(b=>b.onclick=ev=>{
    ev.stopPropagation();
    const rank=parseInt(b.dataset.band)||0; if(!rank) return;
    setTtCollapsed(rank, !isTtCollapsed(rank));
    renderUnits();
  });
  // 全部折叠 / 全部展开
  $$('#unitlist .tt-allcol').forEach(b=>b.onclick=ev=>{
    ev.stopPropagation();
    const lay=(FILTER.country==='全部')?null:layoutFor(FILTER.country, FILTER.kind, FILTER.water);
    if(!lay) return;
    const rh=lay.ranksHeight||[];
    const anyOpen=rh.some((v,i)=>i>0 && rh[i]>rh[i-1] && !isTtCollapsed(i));
    for(let i=1;i<rh.length;i++){
      if(rh[i]<=rh[i-1]) continue;
      setTtCollapsed(i, anyOpen);
    }
    b.textContent=anyOpen?'全部展开':'全部折叠';
    renderUnits();
  });
}

export /* 组（折叠载具）点开：在被点格子旁弹出竖排成员列表（对应游戏 shopGroup.blk） */
function openGroupPopup(cellEl, groupId){
  if(!groupId || !cellEl) return;
  let kids=[], gname='';
  for(const ck in LAYOUTS){
    for(const c of LAYOUTS[ck].cells||[]){
      if(c.id===groupId){
        kids=(c.children||[]).map(k=>unitById(k.id)).filter(Boolean).filter(u=>phVisible(u, FILTER.q));
        gname=c.name||'';
        break;
      }
    }
    if(kids.length) break;
  }
  if(!kids.length) return;
  document.querySelectorAll('.tt-grp-pop').forEach(x=>x.remove());
  const r=cellEl.getBoundingClientRect();
  const pop=document.createElement('div');
  pop.className='tt-grp-pop';
  pop.innerHTML=`<div class="tt-grp-h">${esc(gname||'折叠载具')} · ${kids.length} 台</div>`
    +kids.map(u=>`<div class="ttv ${u.premium?'prem':''}" data-gu="${esc(u.id)}" title="${esc(u.id)}${u.releaseDate?' · 发布 '+esc(u.releaseDate.slice(0,10)):''}">
      <img class="tt-ico" src="/api/unitimg/${encodeURIComponent(u.kind)}/${encodeURIComponent(u.id)}" loading="lazy" onerror="this.style.visibility='hidden'">
      <div class="tt-info"><div class="ttn">${esc(u.name)}${u.isNew?' <span class="tag ok">新</span>':''}${u.mod?'<span class="tag warn" style="margin-left:3px">MOD</span>':''}</div><div class="tti">${rankLabel(u.rank)}${u.battleRating!=null?' · BR '+num(u.battleRating):''}</div></div></div>`).join('');
  document.body.appendChild(pop);
  /* 尺寸按内容自适应（用户反馈：展开后应刚好装下全部成员，不要内部滚动条）。
     之前用 kids.length*54+12 硬估高度 + 常驻 overflow-y:auto —— 实际每条成员约 54px 还要加
     标题/间距/padding，估算偏小 → 3 台就开始出滚动条。现在：先量真实内容高度，
     只有「成员 >20 且一屏放不下」才限高 + 滚动。 */
  const pw=280;
  pop.style.width=pw+'px';
  pop.style.maxHeight='none';
  const needH=pop.scrollHeight;                        // 内容真高（含标题、间距、padding）
  const softCap=20*54+80;                              // ≈20 个成员以内不滚动
  const hardCap=Math.max(200, window.innerHeight-40);  // 窗口本身太矮时的物理上限
  const cap=Math.min(softCap, hardCap);
  const scrollable=(needH>cap+2) && (kids.length>20 || needH>hardCap+2);
  pop.classList.toggle('scroll', scrollable);
  pop.style.maxHeight=scrollable?(cap+'px'):'none';
  const ph=Math.round(pop.getBoundingClientRect().height);
  let left=Math.max(8, Math.min(r.right+8, window.innerWidth-pw-10));
  let top=Math.min(Math.max(r.top, 10), Math.max(10, window.innerHeight-ph-10));
  pop.style.left=left+'px'; pop.style.top=top+'px';
  pop.querySelectorAll('[data-gu]').forEach(el=>el.onclick=async()=>{
    pop.remove();
    if(CMP_TREE_PICK){ cmpTakeTreeUnit(el.dataset.gu); return; }
    if((await flushPendingEdits())===false) return; await openUnit(el.dataset.gu);
  });
  setTimeout(()=>{
    const close=ev=>{ if(!pop.contains(ev.target)){ pop.remove(); document.removeEventListener('mousedown', close); } };
    document.addEventListener('mousedown', close);
  },0);
}

export function unitIndex(){
  /* 按**数组引用**判缓存：历史权重后 loadUnits() 会换新数组（长度常相同），
     旧判断只看 length → 复用旧对象 → 卡片 BR 一直是旧值。 */
  if(_UMAP && _UMAP.__arr===UNITS) return;
  _UMAP={__arr:UNITS}; _ULOW={};
  UNITS.forEach(u=>{ _UMAP[u.id]=u; _ULOW[String(u.id).toLowerCase()]=u; });
}

export function unitById(id){
  unitIndex();
  return _UMAP[id]||_ULOW[String(id||'').toLowerCase()]||null;
}

export function ttColKey(rank){ return FILTER.country+'/'+FILTER.kind+'#'+rank; }

export function isTtCollapsed(rank){ return !!TREE_COL[ttColKey(rank)]; }

export function setTtCollapsed(rank,v){
  const k=ttColKey(rank);
  if(v) TREE_COL[k]=1; else delete TREE_COL[k];
  try{ localStorage.setItem('wt_tree_col', JSON.stringify(TREE_COL)); }catch(e){}
}

export /* 尺寸自适应：列宽按容器可用宽度算（= 游戏 shop_width 规则，但下限放宽以便窄窗也放得下）；
   右侧固定留 40px 空列，保证高级列不贴边 */
/* ===== 科技树渲染（纯相对布局）：列宽用 CSS 1fr 自适应，不依赖任何 JS 测量的绝对像素；
        连线用卡片伪元素（相对卡片）而不是 SVG 绝对坐标 ===== */
function techTreeHtml(lay){
  const uMap={}, uLow={};
  UNITS.forEach(u=>{ uMap[u.id]=u; uLow[String(u.id).toLowerCase()]=u; });
  // 组格子优先挑「非占位」成员当门面（组里第一台是占位车时，别把整组藏掉/别点错车）
  const nodeUnit=c=>{
    let ph=null;
    const ids=[c.id].concat((c.children||[]).map(ch=>ch.id));
    for(const id of ids){
      const u=uMap[id]||uLow[String(id||'').toLowerCase()];
      if(!u) continue;
      if(u.placeholder){ if(!ph) ph=u; continue; }
      return u;
    }
    return ph;
  };
  const q=FILTER.q.toLowerCase();
  const cells=(lay.cells||[]).filter(c=>{
    const u=nodeUnit(c); if(!u) return false;
    if(u.kind!==FILTER.kind) return false;
    if(FILTER.kind==='ship' && FILTER.water!=='全部' && u.water && u.water!==FILTER.water) return false;
    if(!phVisible(u, FILTER.q)) return false;            // 占位/测试条目默认不画
    if(q && !(u.name.toLowerCase().includes(q)||u.id.toLowerCase().includes(q))) return false;
    return true;
  });
  const visCell=new Set(cells.map(c=>c.row+':'+c.col));  // 被隐藏的格子不画连线（避免悬空竖线）

  const cols=lay.cols;
  const CH=66, GY=34, HD=32;              // 行高/行距固定（纵向滚动，与视口无关）
  const rh=lay.ranksHeight||[];
  const nb=Math.max(0, rh.length-1);

  // 原始行 → rank 带
  const bandOfRow=[];
  { let b=0; for(let r=0;r<lay.rows;r++){ while(b+1<nb && r>=rh[b+1]) b++; bandOfRow[r]=b; } }
  // 折叠状态
  const col={};
  for(let b=0;b<nb;b++){ if(rh[b+1]>rh[b] && isTtCollapsed(b+1)) col[b]=1; }
  // 原始行 → 显示行（折叠带内所有原行映射到该带首行）
  const dispOf=[]; let disp=0;
  for(let b=0;b<nb;b++){
    const s=rh[b], e=rh[b+1]; if(e<=s) continue;
    const fold=!!col[b];
    for(let r=s;r<e;r++) dispOf[r]=disp + (fold?0:(r-s));
    disp += fold?1:(e-s);
  }
  const totalRows=disp;

  // ---- 段落表头 ----
  const sp=lay.sectionsPos||[0,cols], sr=lay.sectionsResearchable||[];
  let secHtml='';
  for(let i=0;i<sp.length-1;i++){
    const c0=sp[i], c1=sp[i+1];
    if(c1<=c0) continue;
    const isRes=sr[i]!==false;
    const allBtn=(i===0)?`<button type="button" class="tt-allcol" title="折叠/展开所有等级">全部折叠</button>`:'';
    secHtml+=`<div class="tt-sec ${isRes?'':'prem'}" style="grid-column:${c0+2} / ${c1+2};grid-row:1">${allBtn}<span>${isRes?'可研发载具':'高级载具'}</span></div>`;
  }
  // ---- 等级标签（跨该带所有行） ----
  let rkHtml='';
  for(let b=0;b<nb;b++){
    const s=rh[b], e=rh[b+1]; if(e<=s) continue;
    const d0=dispOf[s], h=(col[b]?1:(e-s));
    rkHtml+=`<div class="ttrk tt-rk" style="grid-column:1;grid-row:${d0+2} / ${d0+2+h}">`
      +`<button type="button" class="tt-bandbtn" data-band="${b+1}" title="折叠/展开该等级">${col[b]?'▸':'▾'}</button>`
      +`<span>${rankLabel(b+1)}</span></div>`;
  }
  // ---- 等级之间淡虚线（相对行位置，不依赖像素测量） ----
  let rkSep='';
  for(let b=1;b<nb;b++){
    const s=rh[b], e=rh[b+1]; if(e<=s) continue;
    rkSep+=`<div class="tt-rksep" style="grid-column:2 / -1;grid-row:${dispOf[s]+2};margin-top:${-Math.round(GY/2)}px"></div>`;
  }
  // ---- 普通/高级分界虚线（跨全部行） ----
  let premLine='';
  if(sp.length>1) premLine=`<div class="tt-premline" style="grid-column:${sp[1]+2};grid-row:1 / -1"></div>`;

  // ---- 连线：算「目标卡上方需要多长的竖线」（行差 × 行距，纯相对；高级段不画） ----
  const premAt={};
  (lay.cells||[]).forEach(c=>{ if(c.premium) premAt[c.row+':'+c.col]=1; });
  const connLen={};                        // "显示行:列" → 竖线长度(px)
  (lay.lines||[]).forEach(ln=>{
    if(!visCell.has(ln.r0+':'+ln.c0) || !visCell.has(ln.r1+':'+ln.c1)) return;
    if(premAt[ln.r0+':'+ln.c0] || premAt[ln.r1+':'+ln.c1]) return;
    if(ln.c0!==ln.c1) return;              // 跨列支线暂不画
    const b0=bandOfRow[ln.r0], b1=bandOfRow[ln.r1];
    if(col[b0]||col[b1]) return;
    const d0=dispOf[ln.r0], d1=dispOf[ln.r1];
    if(d1<=d0) return;
    const dist=(d1-d0-1)*(CH+GY)+GY;       // 源卡底 → 目标卡顶
    const key=d1+':'+ln.c1;
    connLen[key]=Math.max(connLen[key]||0, dist-21);
  });

  // ---- 卡片 ----
  let cellHtml='';
  const byBand={};
  cells.forEach(c=>{ (byBand[bandOfRow[c.row]]=byBand[bandOfRow[c.row]]||[]).push(c); });
  cells.forEach(c=>{
    try{
    const b=bandOfRow[c.row];
    if(col[b]) return;
    const u=nodeUnit(c);
    if(!u) return;
    const grp=c.group && (c.children||[]).length>1;
    const dr=dispOf[c.row];
    const cl=connLen[dr+':'+c.col];
    const title=(grp?(c.name||u.name):u.name)+(grp?`（组：${c.children.length} 台，点击展开）`:'')
      +(u.releaseDate?` · 发布 ${u.releaseDate.slice(0,10)}`:'');
    cellHtml+=`<div class="ttv ${c.premium?'prem':''} ${u.id===curUnit?'on':''} ${grp?'isgrp':''} ${cl?`hasup`:''}" data-u="${esc(u.id)}" data-grp="${grp?esc(c.id):''}" style="grid-column:${c.col+2};grid-row:${dr+2}${cl?`;--conn:${cl}px`:''}" title="${esc(title)}">
      <img class="tt-ico" src="/api/unitimg/${encodeURIComponent(u.kind)}/${encodeURIComponent(u.id)}" loading="lazy" alt="" onerror="if(this.dataset.fb){this.style.visibility='hidden'}else{this.dataset.fb='1';this.src='/api/icon/${encodeURIComponent(u.id)}_ico'}">
      <div class="tt-info"><div class="ttn">${esc(grp&&c.name?c.name:u.name)}${u.isNew?'<span class="tag ok" style="margin-left:3px">新</span>':''}${u.mod?'<span class="tag warn" style="margin-left:3px">MOD</span>':''}${grp?`<span class="ttg" data-grp="${esc(c.id)}" title="展开该组">+${c.children.length-1}</span>`:''}</div><div class="tti">${u.cls?esc(u.cls):''}${u.battleRating!=null?' · BR '+num(u.battleRating):''}</div></div></div>`;
    }catch(_e){ /* 单个格子渲染失败不影响整棵树 */ }
  });
  // ---- 折叠带：一排小图标（对应游戏 collapsed_icons） ----
  for(let b=0;b<nb;b++){
    if(!col[b]) continue;
    const s=rh[b], e=rh[b+1]; if(e<=s) continue;
    const list=(byBand[b]||[]).slice().sort((a,c)=>a.col-c.col);
    const icons=list.map(c=>{
      const u=nodeUnit(c); if(!u) return '';
      return `<img class="tt-cico" data-u="${esc(u.id)}" src="/api/unitimg/${encodeURIComponent(u.kind)}/${encodeURIComponent(u.id)}" title="${esc(u.name)}" loading="lazy" onerror="this.style.visibility='hidden'">`;
    }).join('');
    cellHtml+=`<div class="tt-bandicons" style="grid-column:2 / -1;grid-row:${dispOf[s]+2}">${icons||'<span class="hint">（本等级已折叠）</span>'}</div>`;
  }

  // 列：52px 等级列 + cols 个 1fr 自适应列 + 右侧 24px 留白列（永不会贴边）
  return `<div class="tt-scroll"><div class="tt-grid" style="grid-template-columns:52px repeat(${cols},minmax(76px,1fr)) 24px;grid-template-rows:${HD}px repeat(${totalRows},${CH}px);gap:${GY}px 14px">${rkSep}${premLine}${secHtml}${rkHtml}${cellHtml}</div></div>`;
}

export function applyViewUI(){
  const t=$('#viewTree'), l=$('#viewList');
  if(t){ t.classList.toggle('on',VIEW==='tree'); t.setAttribute('aria-selected',VIEW==='tree'?'true':'false'); }
  if(l){ l.classList.toggle('on',VIEW==='list'); l.setAttribute('aria-selected',VIEW==='list'?'true':'false'); }
  const vs=$('#viewSwitch'); if(vs) vs.style.display='';
}

export /* 注意：不要用 setView 这个名字 —— 原来已有一个 setView 负责切换 body 的
   view-tree / view-detail / view-ammo 布局类，重名会覆盖它，导致点载具进不了详情页。
   列表模式 = 老版布局：左侧 270px 栏（筛选 + 列表）+ 右侧修改区（#content）。 */
function setUnitView(v){
  VIEW=(v==='list')?'list':'tree';
  try{ localStorage.setItem('wt_view',VIEW); }catch(e){}
  /* 顶栏「科技树 / 列表」是载具视图唯一入口：在弹药/自制模式下点它 = 切回载具模式 */
  if(typeof mode!=='undefined' && mode!=='vehicle'){
    curUnit=null;
    setMode('vehicle');
    applyViewUI();
    return;
  }
  curUnit=null;
  setView(VIEW==='tree'?'tree':null);      // 列表模式不加任何布局类 = 左右分栏
  applyViewUI(); renderUnits();
  if(VIEW==='list'){
    $('#crumbs').innerHTML='<b>未选载具</b>';
    if(!A) $('#tabbox').innerHTML='<div class="hint">从左侧列表选择载具</div>';
  }
  _saveState();
}

export /* 老版列表 UI：按等级分组（可折叠），点行进详情 */
function unitListHtml(list){
  const groups={};
  list.forEach(u=>{
    const n=parseInt(u.rank);
    const k=(!isNaN(n)&&n>=1)?n:0;
    (groups[k]=groups[k]||[]).push(u);
  });
  const order=Object.keys(groups).map(Number).sort((a,b)=>(a===0?9999:a)-(b===0?9999:b));
  let html='';
  order.forEach(r=>{
    const us=groups[r].slice().sort((a,b)=>a.name.localeCompare(b.name,'zh'));
    html+=`<details class="rk-group" open><summary class="rk-head">${esc(rankLabel(r))}<span class="tag">${us.length} 台</span></summary>`;
    html+=us.map(u=>`<div class="u ${u.id===curUnit?'on':''}" data-u="${esc(u.id)}">
        <div class="n">${esc(u.name)}${u.isNew?' <span class="tag ok" title="发布日 '+(esc(u.releaseDate||'')||'未知')+'（60 天内/未来）">新</span>':''}${u.mod?'<span class="tag warn" style="margin-left:3px">MOD</span>':''}${u.premium?' <span class="tag">高级</span>':''}</div>
        <div class="i">${esc(u.id)}${u.cls?' · '+esc(u.cls):''}${u.battleRating!=null?' · BR '+num(u.battleRating):''}</div></div>`).join('');
    html+='</details>';
  });
  return `<div class="tt-list">${html||'<div class="hint" style="padding:10px">没有匹配</div>'}</div>`;
}

export function renderUnitList(list){
  // 问题 1：列表视图也带上自定义/跨国载具栏（同样可一键移除）
  $('#unitlist').innerHTML=`<div class="tt-custom-wrap">${crossUnitsStripHtml()}<div style="flex:1;min-height:0;display:flex;flex-direction:column">${unitListHtml(list)}</div></div>`;
  $$('#unitlist .u').forEach(e=>e.onclick=async()=>{if((await flushPendingEdits())===false) return;await openUnit(e.dataset.u)});
  bindCrossStrip();
}

/* ===== 自 legacy/03-app-main.js 迁入的「解析期绑定语句」
 * 行为等价：绑定从 03 解析期挪到本页脚本加载时，仍在用户可交互之前。
 * 二期 ESM 化时这些绑定改为 addEventListener 即可删除。 ===== */
applyViewUI();


/* ===== 过渡期：window 别名（inline onclick / legacy 经典脚本按全局名调用）===== */
window.buildFilters = buildFilters;
window.rankLabel = rankLabel;
window.loadLayouts = loadLayouts;
window.layoutCountry = layoutCountry;
window.layoutFor = layoutFor;
window.loadCrossUnits = loadCrossUnits;
window.crossCountryName = crossCountryName;
window.crossKindName = crossKindName;
window.crossKindOf = crossKindOf;
window.crossMetaLine = crossMetaLine;
window.crossUnitMatches = crossUnitMatches;
window.crossUnitImg = crossUnitImg;
window.crossUnitsStripHtml = crossUnitsStripHtml;
window.bindCrossStrip = bindCrossStrip;
window.crossRemoveUnit = crossRemoveUnit;
window.openCrossManage = openCrossManage;
window.renderUnits = renderUnits;
window.techTreeCountryPicker = techTreeCountryPicker;
window.bindTreeClicks = bindTreeClicks;
window.openGroupPopup = openGroupPopup;
window.unitIndex = unitIndex;
window.unitById = unitById;
window.ttColKey = ttColKey;
window.isTtCollapsed = isTtCollapsed;
window.setTtCollapsed = setTtCollapsed;
window.techTreeHtml = techTreeHtml;
window.applyViewUI = applyViewUI;
window.setUnitView = setUnitView;
window.unitListHtml = unitListHtml;
window.renderUnitList = renderUnitList;


/* MOD 载具详情：无 catalog 的 id 不能走 /api/tank，直接弹出只读信息（P1） */
document.addEventListener('click', (e)=>{
  const c = e.target && e.target.closest ? e.target.closest('[data-unit]') : null;
  if(!c) return;
  const uid = c.dataset.unit;
  const u = (typeof UNITS!=='undefined'?UNITS:[]).find(x=>String(x.id)===String(uid));
  if(!u || !u.mod) return;
  e.preventDefault(); e.stopPropagation();
  const dlg=document.getElementById('dlg'), mask=document.getElementById('mask');
  if(!dlg) return;
  const L=(k,d)=>window.I18N?I18N.t('ui.text.'+k):d;
  dlg.innerHTML=`<h3>${esc(u.name||u.id)} <span class="tag warn">MOD</span></h3>
    <div class="hint">${esc(u.id)}</div>
    <table class="tbl"><tbody>
      <tr><th>${L(11022,'类型')}</th><td>${esc(u.kind)}${u.modClass?' · '+esc(u.modClass):''}</td></tr>
      <tr><th>BR</th><td>${u.battleRating!=null?esc(String(u.battleRating)):'—'}</td></tr>
      <tr><th>${L(11023,'文件')}</th><td>${esc(u.modPath||'')}</td></tr>
      <tr><th>${L(11024,'武器')}</th><td>${(u.modWeapons||[]).map(w=>esc((w.blk||'').split('/').pop())+(w.bullets!=null?(' ×'+esc(String(w.bullets))):'')).join('<br>')||'—'}</td></tr>
    </tbody></table>
    <div class="hint">${L(11025,'P1 只读：编辑入口将在 P2 提供')}</div>
    <button class="primary" data-close>${L(11026,'关闭')}</button>`;
  dlg.classList.add('open'); mask && mask.classList.add('open');
}, true);
