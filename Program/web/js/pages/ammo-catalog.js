export /* ============================================================================
 * WT 改模工具 · 弹药库目录（从 pages/ammo.js 拆出）（从 legacy/03-app-main.js 逐字符迁出）
 *
 * 形态：**经典脚本**（非 ES module）—— 见 ARCH-CONTRACT §8.1 / F1 接口合理化。
 * 加载位置：index.html 里 legacy/03 之后、已有 pages/* 之后
 *   <script src="/js/pages/ammo-catalog.js?v=3.9.9"></script>
 * 归属：本文件里的符号都是显式登记在 web/js/global-api.json 的「全局 API 面」；
 *       新增/删除符号必须同步改清单，否则 tools/check_web_surface.py 会 FAIL。
 * 维护：只做逐字符搬运，**不要在这里顺手重构**；回滚 python B4-migrate.py restore ammo-catalog。
 * ========================================================================== */

/* 以下符号自 /js/pages/ammo.js 原样搬入（顺序与原文一致，便于 diff）。 */

/* ============================================================================
 * WT 改模工具 · 弹药页（B4 试点，从 legacy/03-app-main.js 逐字符迁出）
 *
 * 形态：**经典脚本**（非 ES module）—— 见 ARCH-CONTRACT §8.1：
 *   legacy/03 末尾的启动 IIFE 在解析结束后立刻（module 求值之前）就会调用
 *   renderAmmo() / renderAmmoCatalog()，所以页面函数必须保持经典脚本语义：
 *   顶层 function 声明天然进 window，全局符号集合与迁移前逐项相同，无需 window shim。
 * 加载：index.html 里紧跟 legacy/03 之后：
 *   <script src="/js/pages/ammo.js?v=3.9.9"></script>
 * 维护：本文件只做逐字符搬运，**不要在这里顺手重构**；改逻辑请另开提交。
 *      迁回/回滚：python B4-migrate.py restore（team/work/wtmodtool/refactor2）。
 * ========================================================================== */

/* 以下函数自 legacy/03-app-main.js 原样搬入（顺序与原文一致，便于 diff）。 */

function ammoGridHtml(items){
  const key='g'+(ammoGridHtml._n=(ammoGridHtml._n||0)+1);
  const first=items.slice(0,AMMO_PAGE);
  const rest=items.length-first.length;
  let more='';
  if(rest>0){
    _ammoMore.set(key,{items,shown:first.length});
    more=`<button type="button" class="ammo-more" data-ammo-more="${key}">显示更多（还有 ${rest} 种 · 共 ${items.length} 种）</button>`;
  }
  return `<div class="ammo-grid">${first.map(ammoItemHtml).join('')}${more}</div>`;
}

export function _ammoMoreClick(btn){
  const rec=_ammoMore.get(btn.dataset.ammoMore);
  const grid=btn.closest('.ammo-grid');
  if(!rec||!grid){ btn.remove(); return; }
  const batch=rec.items.slice(rec.shown);
  rec.shown=rec.items.length;
  btn.disabled=true;
  const CHUNK=120;
  let i=0;
  const step=()=>{
    btn.insertAdjacentHTML('beforebegin',batch.slice(i,i+CHUNK).map(ammoItemHtml).join(''));
    i+=CHUNK;
    if(i<batch.length) requestAnimationFrame(step); else btn.remove();
  };
  requestAnimationFrame(step);
}

export /* ── 全局弹药管理：分类归属纠正（只在浏览器端整理，不改服务端数据 / 不改写回逻辑）
   服务端按 weapon_category 分类，有几个实测盲区：
   · 干扰弹/热焰弹/干扰箔（chaff_* / flare_* / delta_ng_*，category=rocket）被并进「火箭」；
   · AGM-65A/B/D/H 小牛是空对地导弹，却被归到「反坦克导弹 ATGM」（同族 E/F/G/K 在「空地导弹」）；
   · RBU/RKU/375mm 反潜火箭深弹落在「其他」，而同类 3 项在「炸弹」里。
   这里只搬这几类**明显放错**的条目并同步重算计数；
   「铁炸弹 / 制导炸弹」的两分结构（bombClass=iron/guided）完全不动。 */
function normalizeAmmoCatalog(lib){
  if(!lib || lib._lookuiFixed) return lib;
  lib._lookuiFixed=1;
  const grpById={};
  const walkGrp=g=>{ if(g&&g.id) grpById[g.id]=g; (g.subs||[]).forEach(walkGrp); };
  (lib.groups||[]).forEach(walkGrp);
  const take=(grp, pred)=>{
    const got=[], seen=new Set();
    for(const c of (grp.countries||[])){
      const keep=[];
      for(const it of (c.items||[])){
        if(pred(it)){ if(!seen.has(it)){ seen.add(it); got.push(it); } }
        else keep.push(it);
      }
      c.items=keep;
    }
    (grp.subs||[]).forEach(s=>got.push(...take(s,pred)));
    return got;
  };
  const put=(grp, subId, items)=>{
    if(!items.length) return;
    let target=grp;
    if(subId){
      target=(grp.subs||[]).find(s=>s.id===subId);
      if(!target){ target={id:subId, cn:subId, count:0, countries:[]}; (grp.subs||(grp.subs=[])).push(target); }
    }
    for(const it of items){
      const nm=it.country||'各国';
      let c=(target.countries||(target.countries=[])).find(x=>x.country===nm);
      if(!c){ c={country:nm, count:0, items:[]}; target.countries.push(c); }
      c.items.push(it);
    }
  };
  // 1) 干扰弹 / 热焰弹 / 干扰箔：从「火箭」里分出来，单独一个大类
  const rocketGrp=grpById['rocket'];
  if(rocketGrp){
    const cm=take(rocketGrp, it=>/^(chaff|flare)[_\-]|^delta_ng_/i.test(String(it.stem||'')));
    if(cm.length){
      const g={id:'cm',cn:'干扰弹 / 反制',count:0,
        countries:[{country:'各国',count:cm.length,items:cm}]};
      const at=(lib.groups||[]).findIndex(x=>x.id==='rocket');
      (lib.groups||[]).splice(at+1,0,g);
    }
  }
  // 2) AGM-65 小牛（空对地导弹）从「反坦克导弹」搬回「空地导弹/电视」
  const atgm=grpById['missile_atgm'], agm=grpById['missile_agm'];
  if(atgm&&agm){
    const maverick=take(atgm, it=>/^us_agm_65[a-z0-9]*$/i.test(String(it.stem||'')));
    put(agm,'电视',maverick);
  }
  // 3) 反潜火箭深弹：从「其他」并入「炸弹 → 深水炸弹」（并打上 depth 标记，炸弹细分里能筛出来）
  const otherGrp=grpById['other'], bombGrp=grpById['bomb_grp'];
  if(otherGrp&&bombGrp){
    const asw=take(otherGrp, it=>/^bomb_(ussr_(rku36u|rgb12|rgb25|rgb60)|de_375mm_erika)$/i.test(String(it.stem||'')));
    asw.forEach(it=>{ it.bombFlags=['depth']; it.bombClass=''; });
    put(bombGrp,'depth_grp',asw);
    const dsub=(bombGrp.subs||[]).find(s=>s.id==='depth_grp');
    if(dsub) dsub.cn='深水炸弹（反潜）';
  }
  // 4) 重算计数：和 server.py ammo_catalog() 同一套口径——
  //    非炸弹组按「国家条目数」累加（多国共用会重复计）；炸弹组按 blk 去重（与筛选胶囊并排显示要一致）。
  const uniqBlk=g=>{
    const s=new Set();
    (function walk(o){
      for(const c of (o.countries||[])) for(const it of (c.items||[])) s.add(String(it.blk||it.stem||'').toLowerCase());
      for(const x of (o.subs||[])) walk(x);
    })(g);
    return s.size;
  };
  const rawCount=g=>{
    let n=0;
    for(const c of (g.countries||[])){ c.count=(c.items||[]).length; n+=c.count; }
    for(const s of (g.subs||[])) n+=rawCount(s);
    g.count=n; return n;
  };
  const bg=grpById['bomb_grp'];
  if(bg){
    (bg.subs||[]).forEach(s=>{
      (s.subs||[]).forEach(s2=>{ s2.count=uniqBlk(s2); });
      s.count=uniqBlk(s);
    });
    bg.count=(bg.subs||[]).reduce((a,s)=>a+(s.count||0),0);
    for(const g of (lib.groups||[])) if(g!==bg) rawCount(g);
  }else{
    (lib.groups||[]).forEach(rawCount);
  }
  lib.groups=(lib.groups||[]).filter(g=>g.count>0);
  if(bg&&bg.bombFilters){
    const all=[], seen=new Set();
    (function collect(g){
      for(const c of (g.countries||[])) for(const it of (c.items||[])){
        const k=String(it.blk||it.stem||'').toLowerCase();
        if(!seen.has(k)){ seen.add(k); all.push(it); }
      }
      (g.subs||[]).forEach(collect);
    })(bg);
    bg.bombFilters.forEach(f=>{
      f.count = f.id==='all'? all.length
        : (f.id==='iron'||f.id==='guided')? all.filter(it=>it.bombClass===f.id).length
        : all.filter(it=>(it.bombFlags||[]).includes(f.id)).length;
    });
  }
  return lib;
}

export async function renderAmmoCatalog(){
  const box=$('#tabbox');
  if(!AMMO_CAT){
    box.innerHTML='<div class="hint">正在同步数据中…（首次需解析游戏数据，之后秒开）</div>';
    const j=await api('/api/ammo-catalog');
    if(j.error){ box.innerHTML='<div class="alert">'+esc(j.error)+'</div>'; return; }
    AMMO_CAT=j;
  }
  const lib=normalizeAmmoCatalog(AMMO_CAT);   // 分类归属纠正（幂等，只整理一次）
  _ammoMore=new Map();                 // 每次整页重渲染都重建「显示更多」登记表
  ammoGridHtml._n=0;
  const q=FILTER.q.toLowerCase();
  let html='';
  if(MOD_ONLY){
    html+=`<div class="card"><h3>玩家自制武器 <span class="sub">用母体复制的自制炸弹/火箭</span>
      <button class="sm" onclick="customWeaponDialog()">＋ 自制武器</button>
      <button class="sm ghost" onclick="cwRestoreLast()" title="${esc((window.I18N?I18N.t('ui.text.10983'):'撤销上次删除'))}">${esc((window.I18N?I18N.t('ui.text.10983'):'撤销上次删除'))}</button>
      <button class="sm ghost" onclick="rackEditDialog()" title="单独入口：选一个复合挂架，换它引用的弹药（不校验兼容性；改的是挂架文件，同型号全局生效）">改挂架</button></h3>
      <div class="hint">这里只显示自制武器。三步必需：① 生成 → ② 到「挂载」页用「＋ 弹药」把它挂到某个挂点 → ③ 保存并安装。只生成不挂载，游戏里不会出现（卡片上会标「未挂载（游戏内不可见）」）。</div></div>`;
  }
  // 合并所有国家的 items（按 blk 去重），不分国别，整齐卡片排列
  const renderItems=(countries,catCn,pred)=>{
    const map=new Map();
    for(const c of (countries||[])){
      for(const it of (c.items||[])){
        if(!map.has(it.blk)) map.set(it.blk, it);
      }
    }
    const items=[...map.values()].filter(it=>{
      if(MOD_ONLY && it.category!=='mod') return false;
      if(pred && !pred(it)) return false;
      const vhay=(it.variants||[]).map(v=>v.name+' '+v.stem).join(' ');
      return !q||(it.name+' '+it.stem+' '+catCn+' '+vhay).toLowerCase().includes(q);
    });
    if(!items.length) return '';
    return ammoGridHtml(items);
  };
  // 炸弹细分：递归收集一个分组下所有条目（炸弹组有 3 层：铁/制导 → 激光/电视/GPS…）
  const collectItems=(g)=>{
    const map=new Map();
    const walk=o=>{
      for(const c of (o.countries||[])) for(const it of (c.items||[])) if(!map.has(it.blk)) map.set(it.blk,it);
      for(const s of (o.subs||[])) walk(s);
    };
    walk(g);
    return [...map.values()];
  };
  const bombMatch=(it,f)=>{
    if(f==='all') return true;
    if(f==='iron'||f==='guided') return it.bombClass===f;
    return (it.bombFlags||[]).includes(f);
  };
  const bombFilterBar=(g)=>{
    const fs=g.bombFilters||[];
    if(!fs.length) return '';
    return `<div class="bomb-filters" role="group" aria-label="炸弹细分筛选">
      <span class="cap">炸弹细分</span>
      ${fs.map(f=>`<button type="button" class="bomb-chip ${BOMB_FILTER===f.id?'on':''}"
        data-bomb-filter="${esc(f.id)}" aria-pressed="${BOMB_FILTER===f.id}">${esc(f.cn)}<span class="cnt">${f.count}</span></button>`).join('')}
    </div>`;
  };
  // 顶部导航：点击跳转到对应大类
  const navItems=(lib.groups||[]).map(g=>
    `<button type="button" class="ammo-nav-btn" data-nav="${esc(g.id)}">${esc(g.cn)}<span class="cnt">${g.count}</span></button>`).join('');
  const nav=`<div class="ammo-nav">${navItems}</div>`;
  // 递归渲染分组（支持 3 层：铁炸弹/制导炸弹 → 激光/电视/GPS 等）
  const renderGroup=(g,depth)=>{
    const cls=depth===0?'ammo-cat':(depth===1?'ammo-sub':'ammo-sub2');
    const idAttr=depth===0?`id="ammo-cat-${esc(g.id)}"`:'';
    // 炸弹组：顶部放「铁炸弹 / 制导炸弹 / 集束弹 / 火箭助推 / 核弹 / 深水炸弹」胶囊；
    // 选中某一类 → 只显示这一类（不再被 700 多张铁炸弹卡片挡路）。
    if(g.id==='bomb_grp' && depth===0){
      const bar=bombFilterBar(g);
      if(BOMB_FILTER!=='all'){
        const items=collectItems(g).filter(it=>bombMatch(it,BOMB_FILTER))
          .filter(it=>!q||(it.name+' '+it.stem).toLowerCase().includes(q))
          .sort((a,b)=>(Number(b.yield)||0)-(Number(a.yield)||0));
        const fname=(g.bombFilters||[]).find(f=>f.id===BOMB_FILTER);
        const grid=items.length?ammoGridHtml(items)
          :'<div class="hint" style="padding:var(--sp-5)">这一类里没有匹配的炸弹</div>';
        return `<details class="${cls} ${esc(g.id)}" ${idAttr} open>
          <summary>${esc(g.cn)}<span class="cnt">${items.length} 种 · 已筛选「${esc(fname?fname.cn:BOMB_FILTER)}」</span></summary>
          <div class="ammo-cat-body">${bar}${grid}</div></details>`;
      }
      let subBlocks='';
      for(const s of g.subs||[]) subBlocks+=renderGroup(s,depth+1);
      if(!subBlocks) return '';
      return `<details class="${cls} ${esc(g.id)}" ${idAttr} open>
        <summary>${esc(g.cn)}<span class="cnt">${g.count} 种</span></summary>
        <div class="ammo-cat-body">${bar}${subBlocks}</div></details>`;
    }
    if(g.subs && g.subs.length){
      let subBlocks='';
      for(const s of g.subs) subBlocks+=renderGroup(s,depth+1);
      if(!subBlocks) return '';
      return `<details class="${cls} ${esc(g.id)}" ${idAttr} open>
        <summary>${esc(g.cn)}<span class="cnt">${g.count} 种</span></summary>
        <div class="ammo-cat-body">${subBlocks}</div></details>`;
    }
    const grid=renderItems(g.countries,g.cn);
    if(!grid) return '';
    return `<details class="${cls} ${esc(g.id)}" ${idAttr} open>
      <summary>${esc(g.cn)}<span class="cnt">${g.count} 种</span></summary>
      <div class="ammo-cat-body">${grid}</div></details>`;
  };
  for(const g of (lib.groups||[])) html+=renderGroup(g,0);
  box.innerHTML=(MOD_ONLY?'':`<div class="card" style="margin-top:var(--sp-7)"><h3>全局弹药管理 <span class="sub">按武器类型 · 当量排序 · 点卡片展开编辑</span>
      <span class="sp"></span><span class="tag">共 ${lib.total} 种</span>
      <button type="button" class="sm" id="btnCmpAmmo" title="只读：选 2~4 发弹药并排对比弹道 / 穿深 / 装药，可拖入射角；正好 2 发时出柱状对比。不会修改任何游戏数据">弹道对比器</button></h3>
    <div class="alert info">大类按 <code>weapon_category</code> 分类（炸弹 → 铁炸弹/制导炸弹 → 空空导弹 → 空地导弹 → 反坦克导弹 → 火箭 → 鱼雷 → 吊舱）；炸弹目录顶部可再按<b>铁炸弹 / 制导炸弹 / 集束弹 / 火箭助推 / 核弹 / 深水炸弹</b>筛选；<b>不分国别</b>，每类一张卡片。火箭/炸弹按<b>当量</b>排序。
      点卡片展开编辑（复用导弹/炸弹编辑器），每条可点<b>「＋子弹药」</b>复制生成变体。改完点右上角「保存并安装到游戏」。</div></div>`)+(MOD_ONLY?'':nav)+(html||(MOD_ONLY?'<div class="hint" style="padding:var(--sp-5)">还没有自制武器。点上面的「＋ 自制武器」创建一个。</div>':'<div class="hint" style="padding:var(--sp-5)">没有匹配的弹药</div>'));
  bindAmmoCatalog();
  // 导航跳转（平滑滚动到对应大类）
  $$('#tabbox .ammo-nav-btn').forEach(btn=>btn.onclick=()=>{
    const el=$('#ammo-cat-'+btn.dataset.nav);
    if(el) el.scrollIntoView({behavior:'smooth', block:'start'});
  });
}

export function bombFlagTags(it){
  return (it.bombFlags||[]).map(f=>`<span class="tag" title="炸弹细分标记（按 blk 实测字段判定）">${esc(BOMB_FLAG_CN[f]||f)}</span>`).join('');
}

export function ammoItemHtml(it){
  const yieldTag=it.yield!=null?`<span class="tag mis" title="当量（explosiveMass 装药量；鱼雷为 explodeHitPower）">当量 ${num(it.yield)}</span>`:'';
  const massTag=it.mass!=null?`<span class="tag">${num(it.mass)} kg</span>`:'';
  const calTag=it.caliber!=null?`<span class="tag">口径 ${(it.caliber*1000).toFixed(1)} mm</span>`:'';
  const btTag=it.bulletType?`<span class="tag">${esc(it.bulletType)}</span>`:'';
  const gtTag=it.guidanceType?`<span class="tag ok">引导 ${esc(it.guidanceType)}</span>`:'';
  const ext=it.explosiveType?`<span class="tag">装药 ${esc(it.explosiveType)}</span>`:'';
  // 玩家自制武器：一眼看出「游戏内是否可见」（只生成不挂载 = 游戏里看不到）
  const mountTag=(it.category==='mod' && it.mountState)
    ? (Number(it.mounted)>0
        ? `<span class="tag ok" title="已登记进 wpcost 挂载账本（${Number(it.mounted)} 个挂点）→ 游戏内可见">已挂载 ${Number(it.mounted)} 个挂点</span>`
        : `<span class="tag bad" title="只写进了游戏容器，还没挂到任何载具挂点 → 游戏内看不到。到「挂载」页用「＋ 弹药」挂上，再保存并安装">未挂载（游戏内不可见）</span>`)
    : '';
  const icon=`<span class="wicon-slot">${it.iconType?`<img class="wicon" src="/api/icon/${encodeURIComponent(it.iconType)}" alt="" loading="lazy" decoding="async" title="${esc(it.iconType)}">`:''}</span>`;
  // 有字节相同的 _default 副本：游戏按挂载各挑一个用，只改一个 =「改了没生效」。
  // 工具会把改动一起写进两个文件（见 apply 的 rocket/bomb），这里标出来免得玩家以为没生效。
  const twinTag=(it.twin&&it.twin.length)
    ?`<span class="tag ok" title="这份弹还有一份字节完全相同的副本：${esc(it.twin.join('、'))}。游戏按各自挂载随机用其中一个，本工具会把改动一起写进两个文件。">含默认副本 · 一起改</span>`
    :'';
  // 玩家自制武器：给一个「删除」入口（清配方 + 容器文件）
  const delBtn=(it.category==='mod')
    ? `<button type="button" class="sm danger" data-cw-del="${esc(it.blk)}" title="删除这件自制武器：清掉配方 + 容器文件（若仍挂在挂点上，需先到挂载页卸掉）">✕ 删除</button>`
    : '';
  return `<div class="ammo-card" data-ammo-blk="${esc(it.blk)}" title="点击打开编辑 · ${esc(it.stem)}">
    ${icon}<div class="id">${esc(it.name)}</div>
    <div class="tags">${yieldTag}${massTag}${calTag}${btTag}${gtTag}${ext}${twinTag}${mountTag}${bombFlagTags(it)}</div>
    <button type="button" class="sm" data-variant-add="${esc(it.blk)}" title="复制此弹药生成变体（子弹药），改不同过载/动力段/阻力等系数同时测">＋子弹药</button>
    ${delBtn}
  </div>`;
}

export /* 玩家自制武器：删除（清配方 + 容器文件；已挂载会提示先卸挂载） */
/* 重新拉取弹药目录并重渲染。
   ★ 以前这个函数**只有调用点没有定义**（`typeof reloadAmmoCatalog==='function'` 恒假），
     所以「新建自制武器 / 删除自制武器 / 删除子弹药变体」后列表都不刷新：
     删了还在显示、新建了不出现、重启后又冒出来 —— 用户反馈的 ①②③ 主因就是它。
   这里统一清掉前端缓存（弹药目录 + 挂架库）并按当前视图重渲染。 */
async function reloadAmmoCatalog(){
  AMMO_CAT=null; RACK_LIB=null;
  try{ if(curUnit) UNIT_CACHE.delete(curUnit); }catch(e){}
  try{ if(typeof mode!=='undefined' && mode==='ammo'){ await renderAmmoCatalog(); return true; } }catch(e){}
  try{ if(curUnit && typeof reloadAmmo==='function') await reloadAmmo(); }catch(e){}
  return true;
}


export async function cwRestoreLast(){
  try{
    const j=await post('/api/save',{changes:[{kind:'custom_weapon_restore'}]});
    const r=(j.results||[])[0]||{};
    if(r.ok){ toast((window.I18N?I18N.t('ui.text.10984',{t1:r.restored}):('已恢复 '+r.restored)),7000); await reloadAmmoCatalog(); }
    else toast((window.I18N?I18N.t('ui.text.10985'):'回收站为空'),7000,true);
  }catch(e){ toast('失败：'+esc(e.message||e),8000,true); }
}

export async function cwDel(blk){
  const it=findAmmoItem(blk)||{};
  const m=Number(it.mounted||0);
  /* fix306：confirm 不在 DOM 里 → 显式走词表（017 头 / 018 在挂提示 / 019 尾部） */
  const msg=I18N.t('ui.msg.017',{t1:it.name||blk})
    +(m>0?I18N.t('ui.msg.018',{t1:m}):'')
    +I18N.t('ui.msg.019');
  if(!(await window.uiConfirm(msg))) return;
  const j=await post('/api/save',{changes:[{kind:'custom_weapon_remove',rel:blk,unmountAll:true}]});
  if(j.ok){
    const r=(j.results&&j.results[0])||{};
    toast('已删除 '+(it.name||blk)+(Number(r.mounts)>0?('（仍有 '+r.mounts+' 个挂载未卸，记得去卸）'):'')
      +((r.unmounted||[]).length?('，已同时卸载 '+(r.unmounted||[]).length+' 个挂载'):'')
      +((r.trash)?('；已放入回收站：'+r.trash):'')
      +(r.hadRecipe===false?'（注意：没找到它的配方记录，可能它不是本工具生成的）':''),8000);
    await reloadAmmoCatalog();          // ★ 删除后立即重拉，不再等切页/重启
  } else {
    toast('失败：'+esc((j.results&&j.results[0]&&j.results[0].error)||j.error));
  }
}

export function openAmmoEditor(blk){
  const it=findAmmoItem(blk);
  if(!it) return;
  _ammoScroll=$('#tabbox').scrollTop;
  const vs=it.variants||[];
  const variantBlock=vs.length
    ?`<div class="ammo-variants"><div class="ammo-variants-head">子弹药（变体）${vs.length} 个 · 可单独改系数并挂载</div>${vs.map(ammoVariantHtml).join('')}</div>`
    :'';
  $('#tabbox').innerHTML=`<div class="card">
    <h3>${esc(it.name)} <span class="sub">${esc(it.categoryCn)} · ${esc(it.stem)}</span>
      <span class="sp"></span>
      <button type="button" class="sm" id="btnBackAmmo">← 返回弹药列表</button></h3>
    <div class="mono" style="font-size:11px;color:var(--dim)">${esc(it.blk)}</div>
  </div>
  <div class="card">${ammoItemBody(it)}${variantBlock}</div>`;
  const bb=$('#btnBackAmmo'); if(bb) bb.onclick=async()=>{
    await renderAmmoCatalog();
    $('#tabbox').scrollTop=_ammoScroll;   // 回到进入前的位置
  };
  bindAmmoCatalog();
}

export function ammoVariantHtml(v){
  const yieldTag=v.yield!=null?`<span class="tag mis" title="当量">当量 ${num(v.yield)}</span>`:'';
  const massTag=v.mass!=null?`<span class="tag">${num(v.mass)} kg</span>`:'';
  const calTag=v.caliber!=null?`<span class="tag">口径 ${(v.caliber*1000).toFixed(1)} mm</span>`:'';
  const btTag=v.bulletType?`<span class="tag">${esc(v.bulletType)}</span>`:'';
  const gtTag=v.guidanceType?`<span class="tag ok">引导 ${esc(v.guidanceType)}</span>`:'';
  return `<details class="ammo-item variant">
    <summary><span class="id" title="${esc(v.blk)}">${esc(v.name)}</span>
      <span class="mono">${esc(v.stem)}</span>
      ${yieldTag}${massTag}${calTag}${btTag}${gtTag}${bombFlagTags(v)}
      <span class="sp"></span>
      <button type="button" class="sm" data-variant-mount="${esc(v.blk)}" title="复制此变体挂到某飞机挂点（复用 hardpoint_add_ammo）">挂载</button>
      <button type="button" class="sm danger" data-variant-del="${esc(v.blk)}" title="删除这个变体（撤销 ammo_variant_add）">删除</button>
      <span class="mono">${esc(v.blk)}</span></summary>
    <div class="ammo-item-body">${ammoItemBody(v)}</div></details>`;
}

export function ammoItemBody(it){
  if(it.rocket){
    // fix295：把后端算好的弹种域与「旧版只换块坏弹」标记带进制导转换 UI（红外供体限制 / 重新转换提示）
    const w={path:it.blk,category:it.category,categoryCn:it.categoryCn,rocket:it.rocket,bomb:null,
             guidanceDomain:it.guidanceDomain||'',guidanceLegacy:it.guidanceLegacy||''};
    return `<div class="hint" style="margin:var(--sp-1) 0 var(--sp-3)">导弹/火箭 = <code>rocketGun</code> + 顶层 <code>rocket</code> 块。改的是整份武器文件，同型号共享。</div>`+missileEditorHtml(w);
  }
  if(it.bomb){
    const w={path:it.blk,category:it.category,categoryCn:it.categoryCn,rocket:null,bomb:it.bomb};
    return bombEditorHtml(w);
  }
  if(it.torpedo) return torpedoReadonlyHtml(it);
  return '<div class="hint">该类型暂不支持在此编辑</div>';
}

export function torpedoReadonlyHtml(it){
  const t=it.torpedo||{};
  const row=(l,u,v)=> v!=null?`<div><label>${esc(l)}${u?` <span class="hint">(${u})</span>`:''}</label><input value="${num(v)}" disabled></div>`:'';
  return `<div class="hint" style="margin:var(--sp-1) 0 var(--sp-3)">鱼雷 = <code>torpedoGun</code> + 顶层 <code>torpedo</code> 块。当前为<b>只读展示</b>（鱼雷暂无专用编辑器；当量优先 <code>explosiveMass</code>，老数据用 <code>explodeHitPower</code> 兜底，改鱼雷请进入对应载具的武器页）。</div>
    <div class="kv">${row('质量 mass','kg',t.mass)}${row('口径 caliber','m',t.caliber)}${row('装药 explosiveMass','kg',t.explosiveMass)}${row('爆炸威力 explodeHitPower','',t.explodeHitPower)}${row('破甲威力 explodeArmorPower','',t.explodeArmorPower)}${row('水中最大速度 maxSpeedInWater','m/s',t.maxSpeedInWater)}</div>`;
}

export function findAmmoItem(blk){
  const lib=AMMO_CAT||{groups:[]};
  const scan=countries=>{
    for(const c of countries||[]) for(const it of c.items||[]){
      if(it.blk===blk) return it;
      for(const v of it.variants||[]) if(v.blk===blk) return v;
    }
    return null;
  };
  const walk=groups=>{
    for(const g of groups||[]){
      let r=scan(g.countries);
      if(r) return r;
      r=walk(g.subs);
      if(r) return r;
    }
    return null;
  };
  return walk(lib.groups);
}

export function bindAmmoCatalog(){
  // 「弹道对比器」入口（只读查询，不改任何数据；不在自制武器视图显示）
  const cmpBtn=$('#btnCmpAmmo');
  if(cmpBtn) cmpBtn.onclick=e=>{ e.preventDefault(); openAmmoCompare(); };
  // 炸弹细分胶囊：点一下只看这一类（铁炸弹 / 制导炸弹 / 集束弹 / 火箭助推 / 核弹 / 深水炸弹）
  $$('#tabbox .bomb-chip').forEach(chip=>chip.onclick=e=>{
    e.preventDefault(); e.stopPropagation();
    const f=chip.dataset.bombFilter||'all';
    if(f===BOMB_FILTER) return;
    BOMB_FILTER=f;
    const sc=($('#tabbox')||{}).scrollTop||0;
    renderAmmoCatalog().then(()=>{ try{ $('#tabbox').scrollTop=Math.min(sc, 240); }catch(err){} });
  });
  // 粘性大类/小类标题：点击折叠（sticky 时浏览器默认 toggle 可能失效，手动兜底）
  $$('#tabbox .ammo-cat>summary, #tabbox .ammo-sub>summary, #tabbox .ammo-sub2>summary').forEach(s=>{
    s.style.cursor='pointer';
    s.addEventListener('click',e=>{
      e.preventDefault();
      const d=s.parentElement;
      if(d && d.tagName==='DETAILS') d.open=!d.open;
    });
  });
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
  $$('#tabbox input,#tabbox select').forEach(inp=>inp.addEventListener('input',()=>{
    inp.classList.toggle('changed',inp.value!==inp.dataset.orig);
  }));
  /* 卡片点击 / 子弹药按钮 / 「显示更多」：统一事件委托到 #tabbox（只绑一次）。
     这样「分批渲染」后追加进来的卡片不需要再逐个绑 onclick，也不会重复触发。 */
  const box=$('#tabbox');
  if(box && box.dataset.ammoDeleg!=='1'){
    box.dataset.ammoDeleg='1';
    box.addEventListener('click',e=>{
      const more=e.target.closest('button[data-ammo-more]');
      if(more){ e.preventDefault(); e.stopPropagation(); _ammoMoreClick(more); return; }
      const va=e.target.closest('button[data-variant-add]');
      if(va){
        e.preventDefault(); e.stopPropagation();
        const it=findAmmoItem(va.dataset.variantAdd);
        if(it) addVariantDialog(it);
        return;
      }
      const cw=e.target.closest('button[data-cw-del]');
      if(cw){
        e.preventDefault(); e.stopPropagation();
        cwDel(cw.dataset.cwDel);
        return;
      }
      const card=e.target.closest('.ammo-card');
      if(card && !e.target.closest('button')) openAmmoEditor(card.dataset.ammoBlk);
    });
  }
  $$('#tabbox button[data-variant-mount]').forEach(btn=>btn.onclick=e=>{
    e.preventDefault(); e.stopPropagation();
    const v=findAmmoItem(btn.dataset.variantMount);
    if(v) mountVariantDialog(v);
  });
  $$('#tabbox button[data-variant-del]').forEach(btn=>btn.onclick=async e=>{
    e.preventDefault(); e.stopPropagation();
    const blk=btn.dataset.variantDel;
    if(!(await window.uiConfirm(I18N.t('ui.msg.001')+blk))) return;
    const j=await post('/api/save',{changes:[{kind:'ammo_variant_remove',blk}]});
    if(j.ok){toast('已删除 '+esc(blk),5000);await reloadAmmoCatalog();}
    else toast('失败：'+esc(j.results?.[0]?.error||j.error));
  });
}

export /* 添加子弹药：deepcopy 父弹药整棵 blk → 改 bulletName → 存成同目录新成员（ammo_variant_add） */
function addVariantDialog(parent){
  const base=(parent.stem||'').replace(/\.blk$/i,'');
  const existing=(parent.variants||[]).map(v=>v.stem);
  let n=1, sugg=base+'_v1';
  while(existing.includes(sugg)){ n++; sugg=base+'_v'+n; }
  $('#dlg').innerHTML=`<h3>添加子弹药（变体）</h3>
    <div class="alert info">复制 <code>${esc(parent.blk)}</code> 整份武器文件 → 改 <code>bulletName</code> → 存成同目录新成员。
      新变体会<b>折叠显示在父弹药下</b>，可单独改过载 / 动力段 / 阻力等系数，测不同参数。
      全部只进内存，装机才落盘。</div>
    <div class="kv">
      <div style="grid-column:1/-1"><label>父弹药</label><input value="${esc(parent.name)}（${esc(parent.stem)}）" disabled></div>
      <div><label>新 id（变体文件名）</label><input id="av_id" class="wide" style="width:100%" value="${esc(sugg)}"></div>
    </div>
    <div class="foot"><button class="ghost" data-close>取消</button><button class="primary" id="av_go">创建变体</button></div>`;
  $('#dlg').classList.add('open');$('#mask').classList.add('open');
  $('#av_go').onclick=async()=>{
    const newId=$('#av_id').value.trim();
    if(!newId){toast('填一个变体 id');return}
    const j=await post('/api/save',{changes:[{kind:'ammo_variant_add',blk:parent.blk,newId}]});
    if(j.ok){
      const r=j.results[0];
      if(r.ok){
        appliedChanges++;
    if(r.displayName) toast(I18N.t('ui.text.10047',{t1:esc(r.displayName)}),6000); updateDirtyBadge();
        closeDlg();
        toast('已创建子弹药 '+esc(r.newId||'')+'（'+esc(r.newRel||'')+'）',6000);
        AMMO_CAT=null; renderAmmoCatalog();
      }else{ toast('失败：'+esc(r.error)); }
    }else{ toast('失败：'+esc(j.results?.[0]?.error||j.error)); }
  };
}

export /* 挂载子弹药：复用 hardpoint_add_ammo（复制源武器→改名→挂点→wpcost），只加一个“选飞机+选挂点”入口 */
async function mountVariantDialog(v){
  let airs=UNITS.filter(u=>u.kind==='air'||u.kind==='helicopter');
  if(!airs.length){
    const us=await api('/api/units');
    if(Array.isArray(us)){ UNITS=us; airs=UNITS.filter(u=>u.kind==='air'||u.kind==='helicopter'); }
  }
  if(!airs.length){ toast('没有可挂载的飞机'); return; }
  $('#dlg').innerHTML=`<h3>挂载子弹药到飞机挂点</h3>
    <div class="alert info">复制 <code>${esc(v.blk)}</code>（改名加 <code>_user</code>）→ 挂到所选飞机挂点。
      复用「+ 弹药」的 <code>hardpoint_add_ammo</code> 三步逻辑（复制武器文件 + WeaponSlots 预设 + wpcost）。
      全部只进内存，装机才落盘。</div>
    <div class="kv">
      <div style="grid-column:1/-1"><label>子弹药</label><input value="${esc(v.name)}（${esc(v.stem)}）" disabled></div>
      <div style="grid-column:1/-1"><label>目标飞机</label><select id="mv_unit" style="width:100%">${airs.map(u=>`<option value="${esc(u.id)}">${esc(u.name)}</option>`).join('')}</select></div>
      <div style="grid-column:1/-1"><label>目标挂点</label><select id="mv_slot" style="width:100%"><option value="">读取中…</option></select></div>
      <div><label>新武器 id（留空=源名_user）</label><input id="mv_id" style="width:100%" value="${esc(v.stem)}_user"></div>
    </div>
    <div class="foot"><button class="ghost" data-close>取消</button><button class="primary" id="mv_go" disabled>挂载</button></div>`;
  $('#dlg').classList.add('open');$('#mask').classList.add('open');
  let slots=[];
  const loadSlots=async(uid)=>{
    const sel=$('#mv_slot');
    sel.innerHTML='<option value="">读取中…</option>';
    $('#mv_go').disabled=true;
    const m=await api('/api/ammo/'+encodeURIComponent(uid));
    if(m.error){ sel.innerHTML='<option value="">读取失败</option>'; return; }
    slots=(m.hardpoints||[]).filter(h=>h.kind==='slot'&&h.index!=null);
    if(!slots.length){ sel.innerHTML='<option value="">该机没有可挂载挂点</option>'; return; }
    sel.innerHTML=slots.map(h=>`<option value="${h.index}">挂点 ${h.index}${h.tier!=null?`（tier ${h.tier}）`:''}</option>`).join('');
    $('#mv_go').disabled=false;
  };
  $('#mv_unit').onchange=e=>loadSlots(e.target.value);
  loadSlots(airs[0].id);
  $('#mv_go').onclick=async()=>{
    const unit=$('#mv_unit').value;
    const slotIndex=parseInt($('#mv_slot').value,10);
    if(isNaN(slotIndex)){ toast('先选一个挂点'); return; }
    const base=(v.stem||'').replace(/\.blk$/i,'');
    const newId=$('#mv_id').value.trim()||(base+'_user');
    const j=await post('/api/save',{changes:[{kind:'hardpoint_add_ammo',unit,blk:v.blk,newId,slotIndex}]});
    if(j.ok){
      const r=j.results[0];
      if(r.ok){
        appliedChanges++; updateDirtyBadge();
        closeDlg();
        toastUnitChange('已挂载 '+esc(newId)+' → '+esc(r.attached||''), unit);
      }else toast('失败：'+esc(r.error));
    }else toast('失败：'+esc(j.results?.[0]?.error||j.error));
  };
}

export /* ammo 模式下把火箭/炸弹改动写入内存（/api/save，不装机），写后重拉目录刷新当量 */
async function flushAmmoEdits(){
  const changes=collectChanges();
  if(!changes.length) return true;
  const j=await post('/api/save',{changes});
  if(!j||!j.ok){
    const bad=((j&&j.results)||[]).filter(r=>!r.ok);
    showSaveError(bad.length?bad.map(b=>esc(b.kind+' → '+b.error)).join('；'):esc((j&&j.error)||'未知错误'));
    updateDirtyBadge();
    return false;
  }
  refreshOrigAfterSave();
  AMMO_CAT=null;          // 服务端已在 apply() 里失效缓存；这里丢弃本地缓存，下次进入弹药视图重拉最新当量
  clearSaveError();
  updateDirtyBadge();
  await syncDirtyFromServer();   // B5
  return true;
}


/* ===== 过渡期：window 别名（inline onclick / legacy 经典脚本按全局名调用）===== */
window.ammoGridHtml = ammoGridHtml;
window._ammoMoreClick = _ammoMoreClick;
window.normalizeAmmoCatalog = normalizeAmmoCatalog;
window.renderAmmoCatalog = renderAmmoCatalog;
window.bombFlagTags = bombFlagTags;
window.ammoItemHtml = ammoItemHtml;
window.reloadAmmoCatalog = reloadAmmoCatalog;
window.cwDel = cwDel;
window.cwRestoreLast = cwRestoreLast;
window.openAmmoEditor = openAmmoEditor;
window.ammoVariantHtml = ammoVariantHtml;
window.ammoItemBody = ammoItemBody;
window.torpedoReadonlyHtml = torpedoReadonlyHtml;
window.findAmmoItem = findAmmoItem;
window.bindAmmoCatalog = bindAmmoCatalog;
window.addVariantDialog = addVariantDialog;
window.mountVariantDialog = mountVariantDialog;
window.flushAmmoEdits = flushAmmoEdits;
