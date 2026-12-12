/* ============================================================================
 * WT 改模工具 · 弹药页（B4 试点，从 legacy/03-app-main.js 逐字符迁出）
 *
 * 形态：**经典脚本**（非 ES module）—— 见 ARCH-CONTRACT §8.1：
 *   legacy/03 末尾的启动 IIFE 在解析结束后立刻（module 求值之前）就会调用
 *   renderAmmo() / renderAmmoCatalog()，所以页面函数必须保持经典脚本语义：
 *   顶层 function 声明天然进 window，全局符号集合与迁移前逐项相同，无需 window shim。
 * 加载：index.html 里紧跟 legacy/03 之后：
 *   <script src="/js/pages/ammo.js?v=3.9.1"></script>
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

function _ammoMoreClick(btn){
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

/* ── 全局弹药管理：分类归属纠正（只在浏览器端整理，不改服务端数据 / 不改写回逻辑）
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

async function renderAmmoCatalog(){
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
          :'<div class="hint" style="padding:10px">这一类里没有匹配的炸弹</div>';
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
  box.innerHTML=(MOD_ONLY?'':`<div class="card" style="margin-top:14px"><h3>全局弹药管理 <span class="sub">按武器类型 · 当量排序 · 点卡片展开编辑</span>
      <span class="sp"></span><span class="tag">共 ${lib.total} 种</span>
      <button type="button" class="sm" id="btnCmpAmmo" title="只读：选 2~4 发弹药并排对比弹道 / 穿深 / 装药，可拖入射角；正好 2 发时出柱状对比。不会修改任何游戏数据">弹道对比器</button></h3>
    <div class="alert info">大类按 <code>weapon_category</code> 分类（炸弹 → 铁炸弹/制导炸弹 → 空空导弹 → 空地导弹 → 反坦克导弹 → 火箭 → 鱼雷 → 吊舱）；炸弹目录顶部可再按<b>铁炸弹 / 制导炸弹 / 集束弹 / 火箭助推 / 核弹 / 深水炸弹</b>筛选；<b>不分国别</b>，每类一张卡片。火箭/炸弹按<b>当量</b>排序。
      点卡片展开编辑（复用导弹/炸弹编辑器），每条可点<b>「＋子弹药」</b>复制生成变体。改完点右上角「保存并安装到游戏」。</div></div>`)+(MOD_ONLY?'':nav)+(html||(MOD_ONLY?'<div class="hint" style="padding:10px">还没有自制武器。点上面的「＋ 自制武器」创建一个。</div>':'<div class="hint" style="padding:10px">没有匹配的弹药</div>'));
  bindAmmoCatalog();
  // 导航跳转（平滑滚动到对应大类）
  $$('#tabbox .ammo-nav-btn').forEach(btn=>btn.onclick=()=>{
    const el=$('#ammo-cat-'+btn.dataset.nav);
    if(el) el.scrollIntoView({behavior:'smooth', block:'start'});
  });
}

function bombFlagTags(it){
  return (it.bombFlags||[]).map(f=>`<span class="tag" title="炸弹细分标记（按 blk 实测字段判定）">${esc(BOMB_FLAG_CN[f]||f)}</span>`).join('');
}

function ammoItemHtml(it){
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

/* 玩家自制武器：删除（清配方 + 容器文件；已挂载会提示先卸挂载） */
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

async function cwDel(blk){
  const it=findAmmoItem(blk)||{};
  const m=Number(it.mounted||0);
  const msg='删除这件自制武器？\n'+(it.name||blk)+'\n\n会清掉：配方 + 容器文件'
    +(m>0?('\n（它还挂在 '+m+' 个挂点上，删前建议先到「挂载」页卸掉）'):'')
    +'\n删了就找不回来，确定？';
  if(!confirm(msg)) return;
  const j=await post('/api/save',{changes:[{kind:'custom_weapon_remove',rel:blk}]});
  if(j.ok){
    const r=(j.results&&j.results[0])||{};
    toast('已删除 '+(it.name||blk)+(Number(r.mounts)>0?('（仍有 '+r.mounts+' 个挂载未卸，记得去卸）'):'')
      +(r.hadRecipe===false?'（注意：没找到它的配方记录，可能它不是本工具生成的）':''),6000);
    await reloadAmmoCatalog();          // ★ 删除后立即重拉，不再等切页/重启
  } else {
    toast('失败：'+esc((j.results&&j.results[0]&&j.results[0].error)||j.error));
  }
}

function openAmmoEditor(blk){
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

function ammoVariantHtml(v){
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

function ammoItemBody(it){
  if(it.rocket){
    const w={path:it.blk,category:it.category,categoryCn:it.categoryCn,rocket:it.rocket,bomb:null};
    return `<div class="hint" style="margin:2px 0 6px">导弹/火箭 = <code>rocketGun</code> + 顶层 <code>rocket</code> 块。改的是整份武器文件，同型号共享。</div>`+missileEditorHtml(w);
  }
  if(it.bomb){
    const w={path:it.blk,category:it.category,categoryCn:it.categoryCn,rocket:null,bomb:it.bomb};
    return bombEditorHtml(w);
  }
  if(it.torpedo) return torpedoReadonlyHtml(it);
  return '<div class="hint">该类型暂不支持在此编辑</div>';
}

function torpedoReadonlyHtml(it){
  const t=it.torpedo||{};
  const row=(l,u,v)=> v!=null?`<div><label>${esc(l)}${u?` <span class="hint">(${u})</span>`:''}</label><input value="${num(v)}" disabled></div>`:'';
  return `<div class="hint" style="margin:2px 0 6px">鱼雷 = <code>torpedoGun</code> + 顶层 <code>torpedo</code> 块。当前为<b>只读展示</b>（鱼雷暂无专用编辑器；当量优先 <code>explosiveMass</code>，老数据用 <code>explodeHitPower</code> 兜底，改鱼雷请进入对应载具的武器页）。</div>
    <div class="kv">${row('质量 mass','kg',t.mass)}${row('口径 caliber','m',t.caliber)}${row('装药 explosiveMass','kg',t.explosiveMass)}${row('爆炸威力 explodeHitPower','',t.explodeHitPower)}${row('破甲威力 explodeArmorPower','',t.explodeArmorPower)}${row('水中最大速度 maxSpeedInWater','m/s',t.maxSpeedInWater)}</div>`;
}

function findAmmoItem(blk){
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

function bindAmmoCatalog(){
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
    if(!confirm('删除这个子弹药变体？\n'+blk)) return;
    const j=await post('/api/save',{changes:[{kind:'ammo_variant_remove',blk}]});
    if(j.ok){toast('已删除 '+esc(blk),5000);await reloadAmmoCatalog();}
    else toast('失败：'+esc(j.results?.[0]?.error||j.error));
  });
}

/* 添加子弹药：deepcopy 父弹药整棵 blk → 改 bulletName → 存成同目录新成员（ammo_variant_add） */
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

/* 挂载子弹药：复用 hardpoint_add_ammo（复制源武器→改名→挂点→wpcost），只加一个“选飞机+选挂点”入口 */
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

/* ammo 模式下把火箭/炸弹改动写入内存（/api/save，不装机），写后重拉目录刷新当量 */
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

/* ==================================================================== 弹药页 */
/* 总备弹分配：按门设携弹量，或填该枪炮总备弹量后均分（不能整除自动上调并提示）。
   弹窗用 #dlg（屏幕正中）；结果写回 #tabbox 的 data-wm 输入，走正常「应用改动」流程。 */
function openAmmoDistributeDialog(){
  const d=M;
  if(!d||!d.weapons){ toast('先打开一架飞机/载具的弹药页'); return; }
  /* 地面车（坦克/舰船）：携弹量在载具 blk 的 commonWeapons/Weapon/bullets（data-vb 输入框）；
     飞机/直升机：weapon.bullets + 载具 blk 镜像（data-wm 输入框）。 */
  const ground=!!(d.kind!=='air'&&d.kind!=='helicopter');
  const guns=ground
    ?(d.weapons||[]).filter(w=>w.vehicleBullets!=null)
    :(d.weapons||[]).filter(w=>w.stats&&w.stats.bullets!=null);
  if(!guns.length){ toast('该载具没有可分配携弹量的枪炮'); return; }
  const inpOf=blk=>document.querySelector('#tabbox input[data-'+(ground?'vb':'wm')+'="bullets"][data-blk="'+cssq(blk||'')+'"]');
  const nm=w=>{ const b=(w.blk||'').split('/').pop().replace(/\.blk$/,''); return wname?wname(b,b):b; };
  const curVal=w=>ground?num(w.vehicleBullets):num(w.stats.bullets);
  const rows=guns.map((w,i)=>{
    const cur=inpOf(w.blk), n=Math.max(1,(w.mounts||[]).length);
    let m1=null;
    for(const b of (w.belts||[])){ for(const bl of (b.bullets||[])){ if(bl&&bl.mass!=null&&+bl.mass>0){ m1=+bl.mass; break; } } if(m1!=null) break; }
    return '<tr>'+
      '<td class="mono" title="'+esc(w.blk||'')+'">'+esc(nm(w))+'</td>'+
      '<td>×'+n+'</td>'+
      '<td class="hint">'+(m1!=null?esc(String(m1))+' kg/发':'—')+'</td>'+
      '<td><input data-ad-per="'+i+'" type="number" min="0" step="1" value="'+(cur?esc(cur.value):curVal(w))+'"></td>'+
      '<td><input data-ad-total="'+i+'" type="number" min="0" step="1" placeholder="总数"><button class="sm" data-ad-split="'+i+'">均分</button></td>'+
      '</tr>';
  }).join('');
  $('#dlg').innerHTML='<h3>'+(ground?'总弹量分配':'总备弹分配')+' <span class="badge">'+esc(d.unit||'')+'</span></h3>'+
    '<div class="hint" style="margin-bottom:8px">每行是一种枪炮（「×N」= 该枪炮的挂载数量）。可以直接改<b>单门携弹</b>；也可以填「总数」后点<b>均分</b>——按挂载数量平分，不能整除时自动上调到最近的整除值并提示。<br>'+
    (ground
      ?'<b style="color:var(--warn)">注意</b>：这里改的是<b>载具 blk 的 <code>commonWeapons/Weapon/bullets</code></b>（游戏里这门炮能带多少发），多门炮各改各的；弹链旁的「补给 ammoCount/maxCount」（wpcost）是改装/补给经济口径，<b>不影响携弹量</b>。'
      :'<b style="color:var(--warn)">注意</b>：这里改的是武器文件的 <code>weapon.bullets</code>（显示值）。飞机真正生效的每门备弹是载具 blk 的 <code>commonWeapons/Weapon/bullets</code>，本工具会同步写入两处。')+
    '</div>'+
    '<div style="max-height:46vh;overflow:auto"><table style="width:100%">'+
      '<thead><tr><th>枪炮</th><th>挂载</th><th title="取自武器 blk 的 bullet/mass（真实 30mm 约 0.33 kg；若显示很大说明该弹质量被改过）">单发质量</th><th>单门携弹</th><th>'+(ground?'该炮总弹量':'总备弹量')+' → 均分</th></tr></thead>'+
      '<tbody>'+rows+'</tbody></table></div>'+
    '<div class="alert info" style="margin-top:8px">合计：<b id="ad_sum">—</b><span id="ad_wt_box" style="margin-left:14px">估算携弹重量：<b id="ad_wt">—</b></span><div id="ad_warn" style="display:none;margin-top:4px;color:var(--warn)">⚠ 携弹过重：游戏会把弹药质量计入整机重量，过多会导致无法起飞或机动严重变差。</div></div>'+
    '<div class="foot"><button class="ghost" data-close>取消</button><button class="primary" id="ad_apply">填入并返回</button></div>';
  $('#dlg').classList.add('open'); $('#dlg').classList.remove('wide');
  $('#mask').classList.add('open');
  $$('#dlg button[data-close]').forEach(b=>b.onclick=closeDlg);
  const perEl=i=>document.querySelector('[data-ad-per="'+i+'"]');
  const nOf=i=>Math.max(1,((guns[i].mounts||[]).length));
  const sum=()=>guns.reduce((a,w,i)=>a+(parseInt(perEl(i).value||0)||0)*nOf(i),0);
  // 单发质量（每发子弹的 mass，kg）→ 估算整机携弹重量，提醒「弹药过重飞不起来」
  const massOf=w=>{
    for(const b of (w.belts||[])){
      for(const bl of (b.bullets||[])){
        if(bl&&bl.mass!=null&&+bl.mass>0) return +bl.mass;
      }
    }
    return null;
  };
  const weight=()=>guns.reduce((a,w,i)=>{
    const m=massOf(w); if(!m) return a;
    return a + m*(parseInt(perEl(i).value||0)||0)*nOf(i);
  },0);
  const refresh=()=>{
    const s=$('#ad_sum'), wt=$('#ad_wt'), wn=$('#ad_warn');
    const wsum=weight();
    if(s) s.textContent=sum()+' 发';
    if(wt) wt.textContent=wsum>0?('≈ '+Math.round(wsum)+' kg'):'—';
    if(wn) wn.style.display=(!ground&&wsum>2000)?'block':'none';
  };
  $$('#dlg input[data-ad-per]').forEach(inp=>inp.addEventListener('input',refresh));
  $$('#dlg button[data-ad-split]').forEach(btn=>btn.onclick=()=>{
    const i=+btn.dataset.adSplit, n=nOf(i);
    const tInp=document.querySelector('[data-ad-total="'+i+'"]');
    const total=parseInt(tInp.value||0);
    if(!(total>0)){ toast('请先填该枪炮的总'+(ground?'弹量':'备弹量')); return; }
    const per=Math.ceil(total/n), real=per*n;
    perEl(i).value=String(per); refresh();
    const msg=$('#ad_msg');
    if(real!==total){
      const text='该数据无法整除（'+total+' ÷ '+n+'），已自动调至 '+real+'（每门 '+per+'）。';
      toast(text,8000);
      if(msg) msg.innerHTML='<b style="color:var(--warn)">'+esc(text)+'</b> 合计：<b>'+sum()+' 发</b>';
    }else if(msg){
      msg.innerHTML='已均分：每门 '+per+' 发 × '+n+' = '+real+' 发。合计：<b>'+sum()+' 发</b>';
    }
  });
  const ap=$('#ad_apply');
  if(ap) ap.onclick=()=>{
    let n=0;
    guns.forEach((w,i)=>{
      const inp=inpOf(w.blk); if(!inp) return;
      const v=perEl(i).value;
      if(v==='') return;
      inp.value=v;
      inp.classList.toggle('changed', inp.value!==inp.dataset.orig);
      n++;
    });
    closeDlg();
    toast('已填入 '+n+' 门枪炮的携弹量，点「应用改动」保存',7000);
  };
  refresh();
}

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

/* 自制武器：选母体 → 常规/原子弹 → 改参数（装药/阻力/质量/长度），生成新武器并可直接挂到挂点 */
async function customWeaponDialog(){
  const d=M||{};
  const BAD=/flare|chaff|counter|cm_|ir_flare|smoke|grenade|dispenser|pod_cm/i;
  let cands=(d.weapons||[]).filter(w=>w.blk&&((w.bomb)||(w.rocket))
              &&!BAD.test(String(w.blk)+' '+String(w.name||'')));
  // 始终并入全局弹药库：外挂点可以挂任意弹药，不能只列本机原装的那些
  {
    if(!AMMO_CAT){ try{ AMMO_CAT=await api('/api/ammo-catalog'); }catch(e){ AMMO_CAT=null; } }
    if(AMMO_CAT){
      const map=new Map();
      const skipCat=new Set(['countermeasure','countermeasure_pod','container','drop_tank']);
      // 目录里「炸弹」「吊舱」是折叠组（subs），必须递归遍历，不能只看 countries
      const walk=o=>{
        if(!o||typeof o!=='object') return;
        if(Array.isArray(o)){ o.forEach(walk); return; }
        if(o.blk){
          const it=o;
          if(!map.has(it.blk) && !skipCat.has(it.category)
             && !BAD.test(String(it.stem||'')+' '+String(it.name||''))
             && (it.bomb||it.rocket)){
            map.set(it.blk,{blk:it.blk,name:it.name||it.stem||String(it.blk).split('/').pop(),category:it.category||'other'});
          }
          return;
        }
        for(const k in o) walk(o[k]);
      };
      walk(AMMO_CAT.groups||[]);
      // 合并：已有（本机）的按 blk 去重保留，其余追加
      const have=new Set(cands.map(w=>String(w.blk).toLowerCase()));
      for(const w of map.values()){
        if(!have.has(String(w.blk).toLowerCase())){ cands.push(w); have.add(String(w.blk).toLowerCase()); }
      }
      cands.sort((a,b)=>String(a.name).localeCompare(String(b.name)));
    }
    // 蛋巢（火箭巢/挂架容器）：挂架库里的一个容器产出**两种**母体候选，按 blk 去重后并存：
    //   ① 内层单发弹（老行为）：母体 = 容器引用的那枚弹 → 做「单体自制弹」（改装药/核弹化）
    //   ② 挂架本身（新）：母体 = 整个 container → 做「自制挂架」（深拷贝容器，只改
    //      引用弹 blk / 一次挂几发 bullets / 挂架阻力 dragCx，保留 mesh/emitter 等容器语义）
    // ②带 isContainer/refBlk/bullets：提交时后端 _kind_custom_weapon 的容器分支才会被走到
    //   （以前只推①、从没给候选赋 isContainer，容器分支等于死代码）。
    // 注意：挂架文件的「原地换弹」还是走单独入口 rackEditDialog（改原版挂架、同型号全局生效），
    // 和这里「复制出一个新挂架」是两回事。
    if(!RACK_LIB){ try{ RACK_LIB=await api('/api/rack-library'); }catch(e){ RACK_LIB=null; } }
    if(RACK_LIB){
      const have=new Set(cands.map(w=>String(w.blk).toLowerCase()));
      for(const g of (RACK_LIB.groups||[])){
        for(const s of (g.subs||[])){
          for(const r of (s.racks||[])){
            const inner=(r.ref&&r.ref.blk)||'';
            const base=(r.name||r.blk||'').split('/').pop().replace(/\.blk$/,'');
            // ① 内层单发弹（沿用原来的候选形状）
            if(inner && !have.has(String(inner).toLowerCase())){
              have.add(String(inner).toLowerCase());
              cands.push({blk:inner, name:base, category:'pod', podBlk:r.blk, bullets:r.bullets});
            }
            // ② 挂架本身 → 自制挂架（容器母体）
            const rb=String(r.blk||'');
            if(rb && !have.has(rb.toLowerCase())){
              have.add(rb.toLowerCase());
              cands.push({blk:rb, name:'挂架·'+base, category:'pod',
                          isContainer:true, refBlk:inner, bullets:r.bullets});
            }
          }
        }
      }
      cands.sort((a,b)=>String(a.name).localeCompare(String(b.name)));
    }
  }
  if(!cands.length){ toast('没有可选母体：弹药库还在加载，稍等再试'); return; }
  const COLS=[{id:'rocket',cn:'火箭弹',cats:['rocket']},
              {id:'bomb',cn:'炸弹',cats:['bomb','guided_bomb']},
              {id:'missile',cn:'导弹',cats:['missile_aam','missile_agm','missile_atgm','missile']},
              {id:'other',cn:'其他',cats:null}];
  const colOf=w=>{
    const c=String(w.category||'').toLowerCase();
    if(c.includes('missile')||c==='aam'||c==='atgm'||c==='agm') return 'missile';
    if(c.includes('rocket')) return 'rocket';
    if(c.includes('bomb')) return 'bomb';
    if(c.includes('pod')||c==='container') return 'other';   // 蛋巢/挂架容器 → 其他
    const s=String((w.blk||'')+' '+(w.name||'')).toLowerCase();
    if(/aim|aam|missile|sidewinder|sparrow|r-3|r_3|r-73|r_60|magic|meteor/.test(s)) return 'missile';
    if(/rocket|hvar|rp-3|rp3|r4m|rbs|snEB|tiny|wfr|ffar/.test(s)) return 'rocket';
    if(/bomb|sc250|sc500|mk_?8|fab|gbu|s-?8/.test(s)) return 'bomb';
    if(w.rocket) return 'rocket';
    if(w.bomb) return 'bomb';
    return 'other';
  };
  const inCol=(w,col)=>colOf(w)===col.id;
  let EX=[]; try{ EX=((await api('/api/explosives'))||{}).types||[]; }catch(e){ EX=[]; }
  EX.sort((a,b)=>String(a.name).localeCompare(String(b.name)));
  const slots=(d.hardpoints||[]).filter(h=>h.kind==='slot');
  // 默认「不挂载」：新建自制武器本身只该产出一个武器文件，
  // 挂到载具上是另一个动作（以前默认挂点 1 → 游戏里凭空多一个挂载/空挂载）。
  const slotOpts=(slots.length?`<option value="">不挂载（只生成武器文件）</option>`:'')
    +slots.map(h=>`<option value="${esc(String(h.index))}">挂点 ${esc(String(h.index))}</option>`).join('');
  $('#dlg').innerHTML=`<h3>自制武器</h3>
    <div class="hint">选母体 → 选模式 → 调参数。原子弹只改装药并整套换上核爆参数；阻力系数两种模式共用。<br>
      <b>注意：生成只是把武器文件写进游戏容器，游戏内还看不到；必须再把它挂到某个载具挂点，才会进游戏的挂载列表。</b></div>
    <div class="kv">
      <div style="grid-column:1/-1"><label>母体武器</label>
        <div style="display:flex;gap:8px;align-items:center">
          <button class="sm" type="button" id="cw_pick_p">选择母体…</button>
          <span class="hint" id="cw_psel">未选择</span></div>
        <div id="cw_pdrawer" style="display:none;margin-top:8px">
          <input id="cw_pq" placeholder="搜索母体（名称/文件名）" style="width:100%;margin-bottom:6px">
          <div style="display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;max-height:58vh;overflow:auto;width:100%">
            ${COLS.map(c=>`<div><div class="hint" style="margin-bottom:4px"><b>${c.cn}</b></div><div data-cw-col="${c.id}" style="display:flex;flex-direction:column;gap:4px"></div></div>`).join('')}
          </div>
        </div>
      </div>
      <div><label title="新武器 id 的三重作用：① 文件名 gamedata/weapons/bombguns/<id>.blk（自动转小写）；② wpcost 账本键 = <目录>_<id>，同目录内必须唯一，重名会报「已存在」；③ 游戏内显示名取自 lang/units_weaponry.csv 的 weapons/<id>，没登记就显示空名/原始键。命名建议：只用小写字母、数字、下划线，别用空格/中文/斜杠。">新武器 id（小写字母+数字+下划线，需唯一）</label>
        <input id="cw_id" placeholder="例如 de_sc250_nuke_user"
               title="会自动转小写；同目录不能重名。游戏内名字还需要 lang 键 weapons/<id>">
        <span class="hint">会成为文件名和 wpcost 键；起好名字后建议登记语言键，否则游戏里显示空名。</span></div>
      <div><label title="显示名只用于工具与游戏内显示（可中文、可空格），不会改文件名；留空 = 显示文件名。生成时会登记进语言表 lang/units_weaponry.csv 的 weapons/&lt;id&gt;。">显示名（游戏内显示，可留空）</label>
        <input id="cw_name" placeholder="例如 我的核弹" title="可中文；留空则显示文件名（内部 id 不变）">
        <span class="hint">只影响显示，文件名/内部 id 仍是上面那个。</span></div>
      <div><label>模式</label><span style="display:flex;gap:12px">
        <label class="rwr-switch"><input type="radio" name="cw_mode" value="conv" checked> 常规武器</label>
        <label class="rwr-switch"><input type="radio" name="cw_mode" value="nuke"> 原子弹</label></span></div>
      <div style="grid-column:1/-1"><label>装药</label>
        <div style="display:flex;gap:8px;align-items:center">
          <button class="sm" type="button" id="cw_pick_e">选择装药…</button>
          <span class="hint" id="cw_esel">未选择（留空=母体原装药）</span></div>
        <div id="cw_edrawer" style="display:none;margin-top:8px">
          <input id="cw_eq" placeholder="搜索装药名（如 rdx / tnt / okfol）" style="width:100%;margin-bottom:6px">
          <div id="cw_elist" style="display:flex;flex-wrap:wrap;gap:6px;max-height:26vh;overflow:auto"></div>
        </div>
      </div>
      <div><label>装药质量（kg）</label><input id="cw_exm" type="number" step="0.1"></div>
      <div><label>阻力系数 dragCx</label><input id="cw_drag" type="number" step="0.01"></div>
      <div><label>质量 mass（kg，留空=母体）</label><input id="cw_mass" type="number" step="1"></div>
      <div><label>长度 length（m，留空=母体）</label><input id="cw_len" type="number" step="0.01"></div>
      <div><label>图标 iconType（留空=默认）</label><input id="cw_icon" list="cw_icons" placeholder="bombs_heavy_nuke">
        <datalist id="cw_icons">${['bombs_heavy_nuke','bombs_heavy','bombs_large','bombs_middle','bombs_small','bombs_special','guided_bomb_large_laser','missile_air_to_uni_large','missile_air_to_uni_middle','missile_type_b_air_to_air_midrange','nar_ap_large','nar_ap_middle','rocket_tiny','rocket_small'].map(x=>`<option value="${x}">`).join('')}</datalist></div>
      ${slotOpts?`<div><label title="选「不挂载」= 只生成武器文件，不改载具的任何挂载结构；要挂上再选具体挂点">挂到（默认只生成）</label><select id="cw_slot">${slotOpts}</select></div>`
        :`<div style="grid-column:1/-1"><span class="hint">当前没有打开载具：只生成武器文件，生成后到「挂载」页用「＋ 弹药」挂上即可。</span></div>`}
    </div>
    <div class="foot"><button class="ghost" data-close>取消</button><button class="primary" id="cw_go">生成武器文件</button></div>`;
  $('#dlg').classList.add('open'); $('#dlg').classList.remove('wide'); $('#mask').classList.add('open');
  $$('#dlg button[data-close]').forEach(b=>b.onclick=closeDlg);
  // 按钮文字跟着「挂到」变：不挂载就只叫“生成”，别让人以为顺手挂了挂点
  const syncCwGo=()=>{
    const s=$('#cw_slot'), go=$('#cw_go');
    if(go) go.textContent=(s&&s.value!=='')?'生成并挂载':'生成武器文件';
  };
  if($('#cw_slot')) $('#cw_slot').addEventListener('change',syncCwGo);
  syncCwGo();
  let selParent=null, selExp=null;
  const drawParents=()=>{
    const q=($('#cw_pq').value||'').trim().toLowerCase();
    // 原子弹模式：母体只显示炸弹（核爆字段是炸弹专属）
    const nukeOnly=((document.querySelector('input[name="cw_mode"]:checked')||{}).value==='nuke');
    COLS.forEach(c=>{
      const box=document.querySelector('[data-cw-col="'+c.id+'"]');
      if(!box) return;
      if(nukeOnly && c.id!=='bomb'){ box.innerHTML='<span class="hint">—</span>'; return; }
      const items=cands.filter(w=>inCol(w,c)&&(!nukeOnly||colOf(w)==='bomb')
                       &&(!q||(String(w.name)+' '+String(w.blk)).toLowerCase().includes(q)))
                      .sort((a,b)=>String(a.name).localeCompare(String(b.name)));
      box.innerHTML=items.length?items.map(w=>{
        const stem=String(w.blk||'').split('/').pop().replace(/\.blk$/i,'');
        const label=w.name||w.cnName||stem;
        // 多个变体（us_hvar_raf / us_hvar_usaaf / …）的官方中文名都是「HVAR」，
        // 只显示中文名会变成一长串同名的「HVAR」没法选。带上文件名一起显示。
        const same=items.filter(x=>(x.name||x.cnName||'')===(w.name||w.cnName||'')).length;
        // 挂架容器候选额外标一个 ×N（一次挂几发），跟同名/同前缀的内层弹候选区分开
        const cnt=(w.isContainer&&w.bullets!=null)
          ?`<span class="hint" style="flex:none;font-size:10px;opacity:.75">×${esc(num(w.bullets))}</span>`:'';
        return `<button class="sm ${selParent&&selParent.blk===w.blk?'on':''}" data-pick-p="${esc(w.blk)}" title="${esc(w.blk)}${w.isContainer?' · 挂架容器（复制整个挂架做自制挂架）':''}" style="text-align:left;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;display:flex;align-items:center;gap:6px">
          <span style="overflow:hidden;text-overflow:ellipsis">${esc(label)}</span>
          ${cnt}
          ${same>1?`<span class="hint" style="flex:none;font-size:10px;opacity:.75">${esc(stem)}</span>`:''}
        </button>`;
      }).join('')
        :'<span class="hint">—</span>';
    });
    $$('#cw_pdrawer button[data-pick-p]').forEach(b=>b.onclick=()=>{
      selParent=cands.find(w=>w.blk===b.dataset.pickP)||null;
      // 选中挂架容器候选时给明确提示：它复制出来的是「挂架」，不是单发弹
      $('#cw_psel').textContent=selParent
        ?('已选：'+selParent.name+(selParent.isContainer
            ?('（挂架容器：一次挂 '+(selParent.bullets==null?'母体原发数'
                :(num(selParent.bullets)+' 发'))+'）')
            :''))
        :'未选择';
      // 火箭/蛋巢没有核爆字段（nearHitPower 等是炸弹专属）→ 禁用原子弹模式
      const _isRocket=!!(selParent && (selParent.category==='rocket' || selParent.category==='pod'));
      const _nuke=document.querySelector('input[name="cw_mode"][value="nuke"]');
      const _conv=document.querySelector('input[name="cw_mode"][value="conv"]');
      if(_nuke){
        _nuke.disabled=_isRocket;
        _nuke.title=_isRocket?'火箭弹没有核爆字段（nearHitPower/nearArmorPower 是炸弹专属），不能核弹化':'';
        if(_isRocket && _nuke.checked && _conv) _conv.checked=true;
      }
      // 自动给个合理的新武器 id（可再改）
      if(selParent){
        const idEl=$('#cw_id');
        if(idEl && !idEl.value.trim()){
          let stem=String(selParent.blk).split('/').pop().replace(/\.blk$/i,'').replace(/[^A-Za-z0-9_]/g,'_').toLowerCase();
          // 父本本身就是自制武器（*_user / *_user2…）时先剥掉尾部，避免越叠越长
          // （历史上堆出了 9m120_x4_left_ataka_user_user2_user_kh38 这种链式名）
          stem=stem.replace(/_user\d*$/,'').replace(/_kh38$/,'');
          const mode=(document.querySelector('input[name="cw_mode"]:checked')||{}).value;
          idEl.value=stem+(mode==='nuke'?'_nuke_user':'_user');
        }
        // 显示名：默认用母体的可读名（玩家可改/清空；清空 = 游戏里显示文件名）
        const nameEl=$('#cw_name');
        if(nameEl && !nameEl.value.trim()){
          const pn=wname(selParent.blk, prettyStem(String(selParent.blk).split('/').pop().replace(/\.blk$/i,'')));
          const md=(document.querySelector('input[name="cw_mode"]:checked')||{}).value;
          nameEl.value=pn+(md==='nuke'?'（自制核弹）':'（自制）');
        }
      }
      // 选好母体 → 自动折叠抽屉、窗口还原
      $('#cw_pdrawer').style.display='none';
      const dlg=$('#dlg');
      dlg.classList.remove('wide');
      dlg.style.width=''; dlg.style.maxWidth=''; dlg.style.maxHeight=''; dlg.style.overflow='';
      drawParents();
    });
  };
  const drawExps=()=>{
    const q=($('#cw_eq').value||'').trim().toLowerCase();
    const items=EX.filter(x=>!q||String(x.name).toLowerCase().includes(q));
    $('#cw_elist').innerHTML=items.map(x=>`<button class="sm ${selExp===x.name?'on':''}" data-pick-e="${esc(x.name)}" title="TNT 当量 ×${esc(String(x.strengthEquivalent))}">${esc(x.name)} <span class="hint">×${esc(String(x.strengthEquivalent))}</span></button>`).join('')||'<span class="hint">无匹配</span>';
    $$('#cw_elist button[data-pick-e]').forEach(b=>b.onclick=()=>{
      selExp=b.dataset.pickE;
      $('#cw_esel').textContent='已选：'+selExp;
      // 选好装药 → 自动折叠
      $('#cw_edrawer').style.display='none';
      drawExps();
    });
  };
  $('#cw_pick_p').onclick=()=>{
    const el=$('#cw_pdrawer');
    const open=el.style.display==='none';
    el.style.display=open?'':'none';
    // 选母体时把窗口放大到足够容纳四列
    const dlg=$('#dlg');
    dlg.classList.toggle('wide',open);
    dlg.style.width=open?'min(1180px,97vw)':'';
    dlg.style.maxWidth=open?'97vw':'';
    dlg.style.maxHeight=open?'92vh':'';
    dlg.style.overflow=open?'auto':'';
    if(open){
      drawParents();
      // 每列内部纵向排列、按钮撑满列宽，避免换行挤成多行
      $$('#cw_pdrawer [data-cw-col]').forEach(c=>{ c.style.minWidth='0'; });
      $$('#cw_pdrawer button[data-pick-p]').forEach(b=>{
        b.style.width='100%'; b.style.whiteSpace='nowrap'; b.style.overflow='hidden';
        b.style.textOverflow='ellipsis'; b.style.textAlign='left';
      });
    }
  };
  $('#cw_pick_e').onclick=()=>{ const el=$('#cw_edrawer'); el.style.display=el.style.display==='none'?'':'none'; drawExps(); };
  $('#cw_pq').oninput=drawParents;
  $('#cw_eq').oninput=drawExps;
  const syncMode=()=>{
    const nuke=document.querySelector('input[name="cw_mode"]:checked').value==='nuke';
    $('#cw_pick_e').disabled=nuke; $('#cw_edrawer').style.display='none';
    if(nuke) $('#cw_esel').textContent='原子弹模式：装药不可改';
    // 原子弹模式只允许炸弹母体：已选的不是炸弹就清掉，并刷新母体列表
    if(nuke && selParent && colOf(selParent)!=='bomb'){
      selParent=null;
      $('#cw_psel').textContent='未选择（原子弹只能选炸弹）';
    }
    drawParents();
  };
  $$('#dlg input[name="cw_mode"]').forEach(r=>r.onchange=syncMode);
  $('#cw_go').onclick=async()=>{
    if(!selParent){ toast('先选母体武器'); return; }
    const id=($('#cw_id').value||'').trim();
    if(!id){ toast('填新武器 id'); return; }
    // 挂架母体只做常规（容器没装药，核爆参数得套在弹上）
    const isC=!!selParent.isContainer;
    const mode=isC ? 'conv' : document.querySelector('input[name="cw_mode"]:checked').value;
    const fields={};
    if(selExp && mode!=='nuke') fields.explosiveType=selExp;
    ['cw_exm|explosiveMass','cw_drag|dragCx','cw_mass|mass','cw_len|length'].forEach(p=>{
      const [el,k]=p.split('|'); const v=$('#'+el).value;
      if(v!=='') fields[k]=v;
    });
    if(($('#cw_icon').value||'').trim()) fields.iconType=$('#cw_icon').value.trim();
    // 挂架母体：把「引用哪枚弹 / 一次挂几发」一起传下去（后端复制整个 container，保留 container 语义）
    const _dispName=($('#cw_name')&&$('#cw_name').value||'').trim();
    const _payload={kind:'custom_weapon',unit:curUnit,blk:selParent.blk,newId:id,mode,fields};
    if(_dispName) _payload.label=_dispName;      // 显示名（文件名/id 不变）
    if(isC){ _payload.refBlk=selParent.refBlk||''; _payload.bullets=selParent.bullets; }
    const j=await post('/api/save',{changes:[_payload]});
    const r=(j.results||[])[0]||{};
    if(!j.ok||!r.ok){ toast('生成失败：'+esc(r.error||''),9000); return; }
    appliedChanges++;
    const slotEl=$('#cw_slot');
    const slot=slotEl?slotEl.value:'';
    let mounted=false, mountedGroup='';
    if(slot!==''){
      const j2=await post('/api/save',{changes:[{kind:'hardpoint_add_ammo',unit:curUnit,blk:r.newRel,newId:id+'_mount',slotIndex:+slot}]});
      const r2=(j2.results||[])[0]||{};
      if(!j2.ok||!r2.ok){
        closeDlg();
        toast('武器已写入容器，但挂载失败：'+esc(r2.error||'')
          +'　→ 游戏内还看不到；请到「挂载」页用「＋ 弹药」重试',12000);
        return;
      }
      // v3.8.2：hardpoint_add_ammo 只往挂点塞 slot 级 WeaponPreset，不写任何「预设编组」——
      // 不补这一条的话综合图那个格子还是空的、游戏里也选不到这一发。
      // 目标编组取本车默认/第一个预设编组；M 不是本车数据时现拉一次 /api/ammo/<unit>。
      let _mM=M;
      if(!_mM || (_mM.unit && String(_mM.unit)!==String(curUnit))){
        try{ _mM=await api('/api/ammo/'+encodeURIComponent(curUnit)); }catch(e){ _mM=null; }
      }
      const _grp=(_mM&&_mM.hardpoints||[]).find(h=>h.kind==='preset');
      const groupName=_grp?_grp.name:'';
      let groupWritten='';
      if(groupName && r2.presetName){
        try{
          const j3=await post('/api/save',{changes:[{kind:'preset_group_set_ammo',unit:curUnit,name:groupName,
            ammo:r2.newBlk||r.newRel, slot:+slot, preset:r2.presetName, delta:1}]});
          const r3=(j3.results||[])[0]||{};
          if(j3.ok && r3.ok!==false) groupWritten=groupName;
          else toast('已挂到挂点，但写进编组失败：'+esc(r3.error||j3.error||'未知原因'),14000,true);
        }catch(e){ toast('写进编组异常：'+esc((e&&e.message)||e),12000,true); }
      }
      mounted=true;
      mountedGroup=groupWritten;
    }
    closeDlg();
    // 新武器/挂载都改了 wpcost 或容器 → 立刻清缓存并重拉（否则列表不出现新武器）
    await reloadAmmoCatalog();
    if(mounted){
      if(mountedGroup){
        toast(`已生成 ${esc(id)} 并挂到挂点 ${esc(String(slot))}，且已写入编组 <b>${esc(mountedGroup)}</b>（游戏内可见）`
          +`　·　此改动仅在单位 ${esc(unitTag(curUnit))} 上生效；记得点「保存并安装」`,12000);
      }else{
        toast(`已生成 ${esc(id)} 并挂到挂点 ${esc(String(slot))}，但<b>还没写进预设编组</b>：`
          +`还需到「挂载」页展开编组明细，点「添加」把它加进编组（否则综合图该格为空、游戏里也选不到）`
          +`　·　此改动仅在单位 ${esc(unitTag(curUnit))} 上生效；记得点「保存并安装」`,14000);
      }
    }else{
      toast(`已生成 ${esc(id)} —— 已写入游戏容器，但<b>还没挂到任何挂点，游戏内看不到</b>。`
        +`<b>目前它不属于任何载具</b>：请到「挂载」页用「＋ 弹药」把它加到具体某台车的挂点上，再点「保存并安装」`,14000);
    }
  };
}

function ammoBeltUsable(b){
  if(!b) return true;
  if(b.kind==='default') return true;
  if(!b.id || String(b.id)==='<default>') return true;
  return b.registered===true || !!b.mod;
}

/* 只有「有改装解锁树的炮」才做这个区分：机枪/机炮的弹种节本来就不在改装列表里，
   一律显示，避免把本来就在用的弹链藏起来。 */
function ammoGunHasModTree(w){
  return ((w&&w.belts)||[]).filter(b=>!!b.mod).length>=2;
}

function ammoBeltShared(w,b){
  return ammoGunHasModTree(w) && !ammoBeltUsable(b);
}

function ammoBeltStats(d){
  let shown=0, extra=0;
  for(const w of (d&&d.weapons)||[]){
    for(const b of (w.belts||[])){
      if(ammoBeltShared(w,b)) extra++; else shown++;
    }
  }
  return {shown, extra, total: shown+extra};
}

/* ---- 待发弹药（首发弹架）/ 弹匣容量（自动装弹机）：ammoStowages 各格 count 之和 ---- */
function stowageCardHtml(d){
  const rows=(d&&d.stowages)||[];
  const pick=rows.filter(s=>s.firstStage||s.autoLoad);
  if(!pick.length) return '';
  const fld=(s,label)=>`<div><label>${esc(label)} <span class="hint">(${s.slots} 格 · ${esc(s.stow)}/${esc(s.group)})</span></label>
      <input data-stow="${esc(s.stow)}|${esc(s.group)}" data-slots="${s.slots}" value="${num(s.total)}" data-orig="${num(s.total)}"></div>`;
  const ready=pick.filter(s=>s.firstStage).map(s=>fld(s,I18N.t('ui.text.10943'))).join('');
  const mag=pick.filter(s=>s.autoLoad).map(s=>fld(s,I18N.t('ui.text.10944'))).join('');
  return `<div class="card"><h3>${esc(I18N.t('ui.text.10947'))} <span class="sub">ammoStowages（首发弹架 firstStage / 自动装弹机 autoLoad）</span></h3>
    <div class="alert info">${esc(I18N.t('ui.text.10945'))}</div>
    <div class="kv">${ready}${mag}</div>
    <div class="hint">${esc(I18N.t('ui.text.10946'))}</div></div>`;
}

function renderAmmo(){
  if(!curUnit){ $('#tabbox').innerHTML='<div class="hint">未选载具</div>'; return; }
  // B2：M 缓存可能属于上一台车（切车时的慢响应回填）→ 先丢掉，别拿它渲染本车
  if(M && M.unit && String(M.unit)!==String(curUnit)) M=null;
  if(!M){
    const _uid=curUnit, _seq=_openSeq;
    $('#tabbox').innerHTML='<div class="hint">读取弹药中…</div>';
    api('/api/ammo/'+encodeURIComponent(_uid)).then(m=>{
      if(_seq!==_openSeq || curUnit!==_uid) return;      // 期间已切走 → 丢弃慢响应
      if(!m || m.error){$('#tabbox').innerHTML='<div class="alert">'+esc((m&&m.error)||'读取失败')+'</div>';return}
      if(m.unit && String(m.unit)!==String(curUnit)) return;
      M=m;renderAmmo();
    }).catch(e=>{ if(_seq!==_openSeq||curUnit!==_uid) return; toast('弹药读取失败：'+esc((e&&e.message)||e),8000,true); });
    return;
  }
  const d=M;
  const nMissile=d.weapons.filter(w=>w.rocket||w.bomb).length;
  /* 共享炮文件（如 122mm_D25T_user_cannon.blk）里带着同类炮的全部弹种，
     但一辆车游戏里能用哪些，由载具 blk 的 modifications 决定（API 已给每条弹链标 mod/registered）。
     默认只显示「本车有的」，其余收起来（可勾选查看），避免 IS-2 显示出 3BM7/3BK10 这种它没有的弹。 */
  const beltStats=ammoBeltStats(d);
  /* ① 制导方式 → 前置部件：驾束/激光半主动要激光照射器、雷达弹要雷达、红外弹要 IRST/热成像。
     这里先按每门炮的 guidance 列表**标注需求**（黄字），再异步查 /api/devices 把「本车未装」标红。 */
  const _gdNeeds=(g)=>{
    const m={激光:'laser_range_finder',半主动雷达:'radar',主动雷达:'radar',红外:'thermal'};
    const out=[];
    (g||[]).forEach(k=>{const v=m[k]; if(v&&!out.includes(v)) out.push(v);});
    return out;
  };
  const head=`<div class="card"><h3>${esc(d.name)} <span class="sub">${esc(d.unit)} · ${esc(d.kind)} · wpcost ${esc(d.wpcostKey||'—')}</span>
    <span class="tag">武器 ${d.weapons.length}</span>
    <button class="sm" id="btnDarts2" title="${esc(I18N.t('ui.text.10610'))}"
      onclick="(()=>{const c=document.getElementById('dartCard'); if(c){c.scrollIntoView({behavior:'smooth',block:'start'}); c.classList.add('pulse'); setTimeout(()=>c.classList.remove('pulse'),1200);} else toast(I18N.t('ui.text.10616'));})()">${esc(I18N.t('ui.text.10610'))}</button>
    ${nMissile?`<span class="tag mis">导弹/炸弹 ${nMissile}</span>`:''}
    <span class="tag" id="ammoBeltCnt" title="本车游戏里实际能用的弹链数（默认弹链 + 本车改装列表里有的弹种）；勾上「显示本车没有的弹种」后把额外那些也计进来">弹链 ${AMMO_SHOW_SHARED?beltStats.total:beltStats.shown}</span>
    ${beltStats.extra?`<span class="tag bad" id="ammoBeltMore" title="这些弹链只存在于共享的炮文件里，本车 blk 的 modifications 没有它们 —— 游戏内用不到。勾下面的勾可以显示/编辑">另有 ${beltStats.extra} 个本车没有</span>`:''}
    <span class="sp"></span>
    ${beltStats.extra?`<label class="ammo-shared-toggle" title="共享炮文件里带着同类炮的全部弹种；勾上可显示/编辑本车游戏内用不到的弹种（改动仍会写进共享炮文件，会影响所有用这门炮的车）"><input type="checkbox" id="cbShowShared" ${AMMO_SHOW_SHARED?'checked':''}> 显示本车没有的弹种</label>`:''}
    <button class="sm" id="btnAmmoDist" title="按门设定携弹量，或填该枪炮的总备弹量后均分（不能整除时自动上调到最近的整除值并提示）">总备弹分配</button>
    <button class="sm" onclick="customWeaponDialog()" title="玩家自制武器：选母体武器，常规/原子弹模式，改装药与弹道参数">自制武器</button>
    <button class="sm" id="btnExplosives" title="gamedata/damage_model/explosive.blk → explosiveTypes/<装药>/strengthEquivalent（相对 TNT 强度，全局表，改一处影响所有用该装药的弹药）">装药能量密度（全局）</button></h3>
    <div class="alert warn" style="font-weight:600">${esc(I18N.t('ui.text.10940'))}</div>
    ${(d.effectMods&&d.effectMods.length)?`<div class="alert warn">${esc(I18N.t('ui.text.10954',{t1:d.effectMods.length,t2:d.effectMods.join('、')}))}</div>`:''}
    <div class="alert info">弹链 = 炮文件里的一个顶层 section（地面/舰炮）或顶层 <code>bullet</code> 列表（飞机机炮）；
      导弹/炸弹走 <code>rocket</code>/<code>bomb</code> 块。<b>弹巢容量</b> = 各发 <code>bulletCount</code> 之和。
      <b>坦克/舰船「总弹量」（游戏里能带多少发）= 载具 blk 的 <code>commonWeapons/Weapon/bullets</code></b>，
      就在下面武器卡片的「总弹量（本车携弹）」里改；炮文件的 <code>weapon.bullets</code> 对地面炮是 -1 占位，不参与计数。
      弹链旁的「补给 ammoCount/maxCount」是 <code>char/wpcost</code> 的改装/补给经济口径（每次购买发数 / 补给库上限），
      <b>改它不会改携弹量</b>。炮文件是<b>多车共用</b>的：本车改装列表（<code>modifications</code>）里没有的弹种游戏内用不到，默认不显示。</div>
      <div class="am-tools" style="margin-top:8px;display:flex;gap:6px;flex-wrap:wrap;align-items:center">
        <button class="sm primary" id="amBtnAdd" title="${esc(I18N.t('ui.text.10617'))}">${esc(I18N.t('ui.text.10618'))}</button>
        <button class="sm" id="amBtnBeltDel" title="${esc(I18N.t('ui.text.10619'))}">${esc(I18N.t('ui.text.10620'))}</button>
        <button class="sm" id="amBtnMag" title="${esc(I18N.t('ui.text.10621'))}">${esc(I18N.t('ui.text.10622'))}</button>
        <button class="sm" id="amBtnDart" title="${esc(I18N.t('ui.text.10610'))}">${esc(I18N.t('ui.text.10610'))}</button>
        <span class="hint" id="amDirty"></span>
      </div></div>`;

  $('#tabbox').innerHTML=head+stowageCardHtml(d)+dartBlockHtml(d)+ammoWeaponCards(d)+
    `<div class="card"><h3>添加弹药</h3>
      <div class="alert info">按<b>弹种分类</b>（AP 穿甲 / HE 爆破）从全局弹药库选原版弹 → 复制改名挂到本车某门炮的弹链；
        或「自定义」自由编辑字段（弹速/装药/后坐力/破片…）。裸 <code>{}</code> 拼的节点会被序列化器静默丢弃，所以只能复制。</div>
      <button id="btnAddAmmo" class="primary">添加弹药（按弹种分类）</button>
      <button id="btnNew" class="ghost">从本车弹链复制（旧方式）</button></div>`;
  $('#tabbox').classList.toggle('show-shared', !!AMMO_SHOW_SHARED);
  bindAmmo();
  bindDarts();
  /* ⑤ 高频操作条绑定：加弹 / 删弹链 / 改弹匣 / 钢针 一步可达；右边实时显示「未装机」状态 */
  const _jump=(sel,emptyMsg)=>{
    const el=document.querySelector(sel);
    if(el){ el.scrollIntoView({behavior:'smooth',block:'center'}); if(el.focus) try{el.focus()}catch(e){} }
    else toast(emptyMsg,8000);
  };
  const bAdd=$('#amBtnAdd'); if(bAdd) bAdd.onclick=()=>{ const el=$('#btnAddAmmo'); if(el&&el.click) el.click(); else toast(I18N.t('ui.text.10623'),8000); };
  const bBD=$('#amBtnBeltDel'); if(bBD) bBD.onclick=()=>_jump('[data-belt-del]', I18N.t('ui.text.10614'));
  const bMag=$('#amBtnMag'); if(bMag) bMag.onclick=()=>_jump('[data-bm]', I18N.t('ui.text.10615'));
  const bDart=$('#amBtnDart'); if(bDart) bDart.onclick=()=>_jump('#dartCard', I18N.t('ui.text.10616'));
  const dirty=$('#amDirty');
  if(dirty){
    const n=(typeof appliedChanges==='number')?appliedChanges:0;
    dirty.textContent = n>0 ? I18N.t('ui.text.10624',{t1:n}) : I18N.t('ui.text.10625');
    dirty.superTitle='未装机';
  }
  /* ① 前置部件提示（不硬拦，只黄牌）：按本车已装设备，把缺的制导前置设备提示出来 */
  const _needsAll=[];
  (d.weapons||[]).forEach(w=>{ _gdNeeds(w.guidance||[]).forEach(k=>{ if(_needsAll.indexOf(k)<0) _needsAll.push(k); }); });
  if(_needsAll.length && curUnit){
    const cn={laser_range_finder:I18N.t('ui.text.10626'),radar:I18N.t('ui.text.10627'),thermal:I18N.t('ui.text.10628')};
    api('/api/devices/'+encodeURIComponent(curUnit)).then(r=>{
      const eq={}; ((r&&r.groups)||[]).forEach(g=>(g.items||[]).forEach(it=>{ if(it.equipped) eq[it.key]=true; }));
      const miss=_needsAll.filter(k=>!eq[k]).map(k=>cn[k]||k);
      if(miss.length) toast(I18N.t('ui.text.10613',{t1:miss.join(' / ')}),14000,true);
    }).catch(()=>{});
  }
}

function seekerDetailHtml(sd,path){
  if(!sd) return '';
  const ctrl=(f)=>{
    if(f.kind==='bool')
      return `<select data-sd="${esc(f.id)}" data-blk="${esc(path||'')}" data-orig="${f.value?1:0}">
        <option value="1" ${f.value?'selected':''}>开</option><option value="0" ${!f.value?'selected':''}>关</option></select>`;
    if(f.kind==='str')
      return `<input data-sd="${esc(f.id)}" data-blk="${esc(path||'')}" value="${esc(f.value)}" data-orig="${esc(f.value)}">`;
    return `<input data-sd="${esc(f.id)}" data-blk="${esc(path||'')}" value="${num(f.value)}" data-orig="${num(f.value)}">`;
  };
  const grp=(fields)=>{
    if(!fields||!fields.length) return '';
    const rows=fields.map(f=>`<div><label title="${esc(f.label)}（${esc(f.id)}）">${esc(f.label)}${f.unit?` <span class="hint">(${esc(f.unit)})</span>`:''}</label>${ctrl(f)}</div>`).join('');
    return `<div class="kv">${rows}</div>`;
  };
  let html='';
  if(sd.guidanceTop&&sd.guidanceTop.length) html+=`<div class="cm-grp"><b>制导顶层参数</b>${grp(sd.guidanceTop)}</div>`;
  (sd.seekers||[]).forEach(s=>{ html+=`<div class="cm-grp"><b>${esc(s.cn)}</b>${grp(s.fields)}</div>`; });
  if(!html) return '';
  return `<details class="fold" open><summary>导引头细化参数（按 seeker 类型分组）</summary>
    <div class="hint" style="margin:2px 0 6px">按导引头类型分组：雷达导引头含 transmitter/receiver/dopplerSpeed/distance 等子块；光学/红外/电视导引头含 rangeBand/fov/targetSignatureType；激光导引头含 filterAlpha/Beta。只改叶子，缺字段不显示。改的是整份武器文件，同型号共享（含 _default 副本）。</div>
    ${html}</details>`;
}

function seekerFieldsHtml(seeker,path){
  if(!seeker || !Object.keys(seeker).length) return '';
  const fld=(k,label,unit)=> seeker[k]!==undefined && seeker[k]!==null
    ?`<div><label title="${esc(tipKey(k,label))}">${esc(cnLabel(label))}${unit?` <span class="hint">(${unit})</span>`:''}</label>
       <input data-sk="${k}" data-blk="${esc(path||'')}" value="${num(seeker[k])}" data-orig="${num(seeker[k])}" title="${esc(tipKey(k,label))}"></div>`:'';
  const html=SEEKER_FLDS.map(f=>fld(f[0],f[1],f[2])).join('');
  if(!html) return '';
  return `<details class="fold" open><summary>导引头参数（可调）</summary><div class="kv">${html}</div></details>`;
}

/* 新格式导弹（62 份，如 PL-15/霹雳-15 全系）：动力段在 propulsion0/1 的 impulse0{time,force,massLost}，
 * 顶层没有 timeFire/force。这里只读展示 —— 写入需要新的 change kind（暂不支持），
 * 明确写出来，避免玩家改了顶层 timeFire 发现游戏里没反应还以为工具坏了。 */
function propulsionHtml(r){
  const ps=r&&r.propulsion;
  if(!ps||!ps.length) return '';
  const rows=ps.map(p=>{
    const t=(p.time!=null)?num(p.time):'—', f=(p.force!=null)?num(p.force):'—',
          m=(p.massLost!=null)?num(p.massLost):'—';
    return `<div><label>${esc(p.stage||'propulsion')}</label>
      <input value="${esc(t)} s ／ ${esc(f)} N ／ ${esc(m)} kg" disabled
        title="动力段时长 time ／ 推力 force ／ 抛掉的推进剂质量 massLost"></div>`;
  }).join('');
  return `<details class="fold" open><summary>动力段（propulsion 格式，只读）</summary>
    <div class="hint" style="margin:2px 0 6px">这份导弹把动力段放在 <code>${esc(ps.map(p=>p.stage).join(' / '))}</code> 的
      <code>impulse0</code> 块里（<code>time</code> / <code>force</code> / <code>massLost</code>），顶层没有
      <code>timeFire</code>/<code>force</code>：<b>该格式目前不支持在界面写入动力段</b>（顶层改了对它无效）。
      需要改这种弹的动力段请把弹药 id 反馈给作者。</div>
    <div class="kv">${rows}</div></details>`;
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
    ? `<div class="hint" style="margin:2px 0 6px">该弹档案里没有这些字段，所以不显示输入框：
         ${absent.map(k=>'<code>'+esc(k)+'</code>').join(' ')}
         ${r.propulsion?'（动力段在下面的 propulsion 块里，格式见说明）':''}</div>`
    : '';
  const seekerSel=`<div style="margin:8px 0 2px;font-weight:600;color:var(--acc)">制导方式</div>
    <div class="alert warn" style="margin:4px 0">改制导方式 = <b>整体换结构</b>（补/删 seeker + autopilot 子块），不是只改 <code>guidanceType</code> 字符串——只改字符串导弹会打不出去（TOW 实测）。</div>
    <div class="seg-fields">
      <div><label title="当前制导方式 guidanceType（只读）">当前制导</label>
        <input value="${esc(GUIDANCE_TYPE_CN[r.guidanceType]||r.guidanceType||'无制导')}" disabled></div>
      <div><label title="把整枚弹的制导结构整体换成目标类型（saclos/激光/光学/雷达）">改成（整体换结构）</label>
        <select data-gc="${esc(w.path||'')}">
          <option value="">— 选择目标制导 —</option>
          ${GUIDANCE_CONVERT_TYPES.map(g=>`<option value="${g}">${esc(GUIDANCE_TYPE_CN[g]||g)}</option>`).join('')}
        </select></div>
    </div>
    <div style="margin:4px 0">
      <button class="sm primary" data-gc-apply="${esc(w.path||'')}">应用改制导方式</button>
      <button class="sm ghost" data-revert-weapon="${esc(w.path||'')}" title="丢弃该武器文件（含 _default 副本）本会话的全部 in-memory 编辑，回到归档原值">还原此武器原值</button>
    </div>
    <div class="seg-fields" style="margin-top:6px">
      <div><label title="锁定/跟踪告警音 guidanceSfx：alarm_con_scan=圆锥扫描告警、alarm_spin_scan=旋转扫描告警。只影响告警音效，不影响实际跟踪">跟踪告警音</label>
        ${optSelect(`data-rk="guidanceSfx" data-blk="${esc(w.path||'')}" data-orig="${esc(r.guidanceSfx||'')}" title="guidanceSfx：锁定/跟踪告警音"`, r.guidanceSfx, ['alarm_con_scan','alarm_spin_scan'])}</div>
    </div>`;
  return `<div class="belt">
    <div class="bh"><span class="id" title="${esc(w.path||'')}">${esc(wname(r.bulletName||w.path,w.categoryCn))}</span>
      <span class="tag mis">${esc(w.categoryCn)}</span>
      ${w.roleCn?`<span class="tag" title="武器用途：对空/对地/吊舱">${esc(w.roleCn)}</span>`:''}
      ${r.bulletType?`<span class="tag" title="${esc(ARMOR_TIPS.bulletType)}">bulletType ${esc(r.bulletType)}</span>`:''}
      ${r.guidanceType?`<span class="tag ok" title="当前制导方式 guidanceType">${esc(GUIDANCE_TYPE_CN[r.guidanceType]||r.guidanceType)}</span>`:''}
      ${gd?`<span class="tag">导引头 ${esc(gd)}</span>`:''}
    </div>
    <div class="bb">
      <div class="hint" style="margin:2px 0 6px">
        <span title="导弹/火箭 = rocketGun + 顶层 rocket 块（不是炮的 bullet 列表）。改的是整份武器文件，同型号共享。可承受过载=loadFactorMax、动力段=timeFire、阻力=dragCx（+CxK 修正）">导弹/火箭参数（悬停看说明）</span>
        <b title="动力段射程 ≈ 初速(startSpeed) × 动力段时长(timeFire)；动力段后靠惯性滑行，受阻力(dragCx)衰减；上限看 maxDistance/rangeMax。推力 force 一般 1000~15000 N，改太低（如 &lt;1000）导弹飞不动">射程 ≈ startSpeed × timeFire · force 1000~15000 N</b>
      </div>
    ${seekerSel}
    ${absentHint}
    <div class="kv">${main}</div>
    ${adv?`<details class="fold"><summary>高级参数（推力 · 质量 · 射程 · 战斗部）</summary><div class="kv">${adv}</div></details>`:''}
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
    <div class="bb"><div class="hint" style="margin:2px 0 6px">炸弹 = <code>bombGun</code> + 顶层 <code>bomb</code> 块（不是炮的 bullet 列表）。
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

function dartLimits(d){
  const x=(d&&d.dartLimits)||{};
  return Object.assign({},DART_LIMITS_DEF,x,
    {materialDensity:Object.assign({},DART_LIMITS_DEF.materialDensity,x.materialDensity||{})});
}

function loPenetration(L,D,rho,v){
  L=Number(L);D=Number(D);rho=Number(rho);v=Number(v);
  if(!(L>0)||!(D>0)||!(rho>0)||!(v>0)) return null;
  const fc=1/Math.tanh(0.283+0.0656*(L/D));
  return DART_C*L*fc*Math.sqrt(rho/7850)*Math.exp(-DART_K/(rho*v*v));
}

function dartMaterialCn(m){const x=DART_MATERIALS.find(y=>y.v===m);return x?x.cn:(m||'—')}

/* 一辆车的钢针弹清单（来自 /api/ammo 的 darts 字段；没有钢针返回空数组 → 区块不显示）。
 * **游戏里真正在用的弹（active）排前面**：同一门炮常有多条同名钢针弹链，
 * 只有 wpcost 登记过的那条会进游戏弹药列表；排前面+标注能避免玩家改错（改了不生效）。 */
function collectDarts(d){
  const arr=(d&&Array.isArray(d.darts))?d.darts.slice():[];
  return arr.sort((a,b)=>(b.active?1:0)-(a.active?1:0));
}

function dartBlockHtml(d){
  const darts=collectDarts(d);
  if(!darts.length) return '';
  const lim=dartLimits(d);
  const dead=darts.filter(x=>!x.active).length;
  const nameCnt={};
  darts.forEach(x=>{const k=x.bulletName||'?';nameCnt[k]=(nameCnt[k]||0)+1});
  const rows=darts.map((x,di)=>{
    const nm=wname(x.bulletName,x.bulletType);
    const mat=x.material||'';
    const L=x.workingLength, rho=x.density, v=x.speed, D=x.D;
    const p=x.penetration;
    const isDead=!x.active;
    const dup=(nameCnt[x.bulletName||'?']||0)>1;
    const matOpts=DART_MATERIALS.map(m=>
      `<option value="${m.v}" ${m.v===mat?'selected':''}>${m.cn}（${m.rho} kg/m³）</option>`).join('');
    const missing=x.material&&!DART_MATERIALS.some(m=>m.v===mat)
      ?`<option value="${esc(mat)}" selected>${esc(mat)}（库外）</option>`:'';
    const altActive=darts.filter(y=>y!==x && y.active && (y.bulletName||'')===(x.bulletName||''))
      .map(y=>y.belt);
    const activeTag=isDead
      ?`<span class="tag bad" title="这条弹链没有登记进本车 wpcost 弹药表：游戏里根本不会出现这发弹，写回也不会生效">未登记 · 游戏内不生效</span>`
      :`<span class="tag ok" title="本车 wpcost 已登记（或默认弹链），游戏里真的会用这发弹">已登记 · 游戏内生效</span>`;
    const dupTag=dup
      ?`<span class="tag q" title="同一门炮里还有一条同名钢针（bulletName 相同），改之前先确认弹链名">同名×${nameCnt[x.bulletName||'?']}</span>`:'';
    const unsafe=(Array.isArray(x.unsafe)?x.unsafe:[]);
    const unsafeTag=unsafe.length
      ?`<span class="tag bad" title="当前已装进游戏的数值超出安全范围（${unsafe.join('、')}）：极端值可能导致开炮闪退，建议改回安全范围后写回">⚠ 当前值超界 ${unsafe.map(esc).join('、')}</span>`:'';
    const writeBtn=isDead
      ?`<button class="sm" disabled title="这条弹链没登记进本车弹药表，游戏里不会用这发弹；改了不生效。请改已登记的那条，或先到「弹药」页把它加入本车">写回游戏</button>`
      :`<button class="sm primary" data-dart-write title="把 L / 杆径 D / 密度 / 材质 / 初速 写进 bullet blk（先写内存，点右上「保存并安装到游戏」才真正进游戏）">写回游戏</button>`;
    return `<div class="belt dart" data-dk="${di}" data-blk="${esc(x.blk||'')}"
        data-belt="${esc(x.belt||'')}" data-ci="${esc(x.index)}" data-weight="${esc(x.weight||'bullet')}"
        data-active="${isDead?'0':'1'}" data-p0="${p==null?'':p}" data-orig-l="${num(L)}"
        data-orig-d="${num(D)}" data-orig-rho="${num(rho)}" data-orig-v="${num(v)}"
        data-orig-mat="${esc(mat)}">
      <div class="bh">
        <span class="id" title="${esc(x.bulletName||'')}">${esc(nm)}</span>
        <span class="tag" title="弹链名（炮文件里的 section 键）：同名钢针靠它区分">弹链 ${esc(x.belt||'—')}</span>
        <span class="tag" title="bulletType：钢针弹型">${esc(x.bulletType||'钢针')}</span>
        ${activeTag}${dupTag}${unsafeTag}
        <span class="sp"></span>
        <button class="sm" data-dart-reset title="把输入框恢复成游戏里当前的数值（不清除已写入内容）">恢复当前值</button>
        ${writeBtn}
      </div>
      <div class="bb">
        ${unsafe.length?`<div class="alert" id="dart_bad_${di}"><b>这发弹当前的 ${esc(unsafe.join('、'))} 超出安全范围</b>（可能是老版本工具写进去的）：
          极端数值会让游戏弹道/穿深计算异常、开炮闪退。建议把 L / D / 密度 / 初速都改回安全范围后写回。</div>`:''}
        ${isDead?`<div class="alert" id="dart_dead_${di}">这发弹的弹链 <code>${esc(x.belt)}</code> 没有登记进本车 wpcost 弹药表：
          <b>游戏里不会出现这发弹，写了也不生效</b>。
          ${altActive.length?`游戏里真正在用的同名钢针在弹链 <code>${altActive.map(esc).join('、')}</code>，请改那一发。`
            :`可以到「弹药」页把这发弹加入本车后再改。`}</div>`:''}
        <div class="seg-fields">
          <div><label title="工作杆长 lanzOdermattWorkingLength（mm）：LO 穿深的主旋钮，P 近似与 L 成正比。安全范围 ${lim.workingLength[0]}~${lim.workingLength[1]}">工作杆长 L（mm）<span class="hint">${lim.workingLength[0]}~${lim.workingLength[1]}</span></label>
            <input data-dart-l value="${num(L)}" data-orig="${num(L)}" placeholder="如 640"></div>
          <div><label title="杆径 damageCaliber（mm）：LO 公式里的 D，参与长径比 L/D（D 越小 L/D 越大）。写回时同步 ballisticCaliber。安全范围 ${lim.D[0]}~${lim.D[1]}">杆径 D（mm）<span class="hint">${lim.D[0]}~${lim.D[1]}</span></label>
            <input data-dart-d value="${num(D)}" data-orig="${num(D)}" placeholder="如 28"></div>
          <div><label title="材质 lanzOdermattMaterial：钨 tungsten / 贫铀 depletedUranium / 钢 steel。改材质会自动同步标准密度">材质</label>
            <select data-dart-mat data-orig="${esc(mat)}">${matOpts}${missing}</select></div>
          <div><label title="密度 lanzOdermattDensity（kg/m³）：P ∝ √ρp。只能取标准值 7760（钢）/17500（钨）/18600（贫铀）">密度 ρp（kg/m³）</label>
            <input data-dart-rho value="${num(rho)}" data-orig="${num(rho)}" placeholder="17500"></div>
          <div><label title="初速 bullet/speed（m/s）：影响 LO 速度项与弹道手感。安全范围 ${lim.speed[0]}~${lim.speed[1]}（太快会让弹道/物理算异常）">初速 v（m/s）<span class="hint">${lim.speed[0]}~${lim.speed[1]}</span></label>
            <input data-dart-v value="${num(v)}" data-orig="${num(v)}" placeholder="1980"></div>
        </div>
        <div class="eff-preview">
          <span title="游戏里当前数据按 LO 公式算出的穿深（0° 垂直 / RHA）">当前 P = <b>${p==null?'—':num(p)}</b> mm</span>
          <span title="按左边输入实时计算的预计穿深">预计 P = <b data-dart-p>${p==null?'—':num(p)}</b> mm</span>
          <span class="hint" id="dart_delta_${di}" data-dart-delta></span>
          <span class="hint" id="dart_ld_${di}" data-dart-ld>L/D = ${(D>0&&L>0)?num(L/D):'—'}</span>
        </div>
      </div></div>`;
  }).join('');
  return `<div class="card" id="dartCard">
    <h3>钢针修改器 <span class="sub">APFSDS · Lanz-Odermatt 穿深</span>
      <span class="tag ok">${darts.length} 发钢针</span>
      ${dead?`<span class="tag bad" title="这些弹链没有登记进本车弹药表，游戏里不会用；只在「已登记」的那发上写才生效">${dead} 发未登记</span>`:''}
      <span class="tag q" title="LO 公式没有质量项：mass / 火炮口径 caliber 不参与；杆径 D（damageCaliber）参与 L/D，会改变穿深">D 参与 L/D · mass/口径不参与</span>
      <span class="sp"></span>
      <span class="hint" id="dart_angle_note" title="穿深以 0° 垂直入射 / RHA 靶为准；游戏内 stat card 的 10m 穿深与模型误差 <1%">0° 垂直 · 10m</span>
    </h3>
    <div class="alert info">钢针用 <b>Lanz-Odermatt</b> 公式（<code>lanzOdermatt*</code> 字段），普通 AP 用德马尔（<code>demarre*</code>），
      两套系数<b>互斥</b>。校准公式：<code>P = 0.99·L·[1/tanh(0.283+0.0656·L/D)]·√(ρp/7850)·e^(−2.47e10/(ρp·v²))</code>，
      已用 292 / DM53 / 3BM60 / M774 / M829A2 实弹对照校准（误差 &lt;1%）。输入改一下，右边「预计 P」立刻更新。
      写回前请确认这发弹是「已登记 · 游戏内生效」的那条（同一门炮常有多条同名钢针，只有 wpcost 登记过的会进游戏）。
      安全范围：L ${lim.workingLength[0]}~${lim.workingLength[1]}mm · D ${lim.D[0]}~${lim.D[1]}mm · L/D ${lim.ld[0]}~${lim.ld[1]} · v ${lim.speed[0]}~${lim.speed[1]}m/s，超界直接拒绝（防开炮闪退）。</div>
    <div class="alert" title="LO 公式没有质量项：mass/Cx 只影响外弹道存速，caliber 是火炮口径，与穿深无关；但 damageCaliber（杆径 D）参与 L/D">
      <b>注意：改弹重 mass、火炮口径 caliber 不会改变钢针穿深</b>（LO 公式无质量项）；
      <b>杆径 D（damageCaliber）会</b> —— 它就是 L/D 里的 D，已加入上方输入框。
      本区块只写 <code>lanzOdermattWorkingLength / Density / Material</code> + <code>bullet/speed</code> +
      <code>bullet/damageCaliber &amp; ballisticCaliber</code>，不碰德马尔系数（两套系数互斥，混写会让引擎走错分支）。</div>
    ${rows}
  </div>`;
}

/* 绑定钢针区块的输入/按钮（在 bindAmmo() 里调用） */
function bindDarts(){
  const lim=dartLimits(M||{});
  $$('#tabbox .dart').forEach(row=>{
    const L=row.querySelector('[data-dart-l]'), DIn=row.querySelector('[data-dart-d]');
    const R=row.querySelector('[data-dart-rho]'), V=row.querySelector('[data-dart-v]');
    const S=row.querySelector('[data-dart-mat]');
    const out=row.querySelector('[data-dart-p]'), dlt=row.querySelector('[data-dart-delta]');
    const ldEl=row.querySelector('[data-dart-ld]');
    if(!L||!DIn||!R||!V||!S||!out||!ldEl) return;
    const p0=parseFloat(row.dataset.p0);
    const numOrNaN=v=>{const f=parseFloat(v);return isFinite(f)?f:NaN};
    const upd=()=>{
      const Lv=numOrNaN(L.value), Dv=numOrNaN(DIn.value), rv=numOrNaN(R.value), vv=numOrNaN(V.value);
      const p=loPenetration(Lv,Dv,rv,vv);
      ldEl.textContent='L/D = '+((Dv>0&&Lv>0)?num(Lv/Dv):'—');
      if(p==null){ out.textContent='—'; dlt.textContent='参数无效'; dlt.className='hint'; return }
      out.textContent=p.toFixed(1);
      if(isFinite(p0)&&p0>0){
        const dd=p-p0;
        if(Math.abs(dd)<0.05) dlt.textContent='（未改动）';
        else dlt.textContent=`${dd>=0?'+':''}${dd.toFixed(1)} mm（${dd>=0?'+':''}${(dd/p0*100).toFixed(1)}%）`;
      }else dlt.textContent='';
      dlt.className='hint';
    };
    const syncChanged=()=>[L,DIn,R,V].forEach(i=>i&&i.classList.toggle('changed',i.value!==i.dataset.orig));
    [L,DIn,R,V].forEach(inp=>{
      inp.addEventListener('input',()=>{syncChanged();upd()});
      inp.addEventListener('change',()=>{syncChanged();upd()});
    });
    S.addEventListener('change',()=>{
      const rho=lim.materialDensity[S.value];
      if(rho) R.value=num(rho);          // 材质切换 → 自动带标准密度（必须自洽）
      syncChanged(); upd();
    });
    const rb=row.querySelector('[data-dart-reset]');
    if(rb) rb.onclick=()=>{
      L.value=row.dataset.origL; DIn.value=row.dataset.origD;
      R.value=row.dataset.origRho; V.value=row.dataset.origV;
      if(row.dataset.origMat) S.value=row.dataset.origMat;
      syncChanged(); upd();
    };
    const wb=row.querySelector('[data-dart-write]');
    if(wb) wb.onclick=async()=>{
      const unit=(M&&M.unit)||curUnit;
      if(!unit){ toast('先打开一个载具'); return }
      if(row.dataset.active!=='1'){
        toast('这发弹的弹链没登记进本车弹药表，游戏里不会用这发弹（写了不生效）；请改「已登记 · 游戏内生效」的那条',9000,true);
        return;
      }
      const Lv=numOrNaN(L.value), Dv=numOrNaN(DIn.value), rv=numOrNaN(R.value), vv=numOrNaN(V.value);
      if(![Lv,Dv,rv,vv].every(x=>isFinite(x)&&x>0)){ toast('L / 杆径 D / 密度 / 初速 都要填正数',6000,true); return }
      if(Lv<lim.workingLength[0]||Lv>lim.workingLength[1]){
        toast(`工作杆长应在 ${lim.workingLength[0]}~${lim.workingLength[1]} mm（库内实测 100~685；改太大游戏会异常）`,9000,true); return }
      if(Dv<lim.D[0]||Dv>lim.D[1]){
        toast(`杆径应在 ${lim.D[0]}~${lim.D[1]} mm（库内实测 9~44）`,8000,true); return }
      if(vv<lim.speed[0]||vv>lim.speed[1]){
        toast(`初速应在 ${lim.speed[0]}~${lim.speed[1]} m/s（太快会让弹道/物理算异常甚至闪退）`,9000,true); return }
      const stdDens=lim.density||[];
      const origRho=parseFloat(row.dataset.origRho);
      const rhoOk=stdDens.some(x=>Math.abs(rv-x)<1e-6) || (isFinite(origRho)&&Math.abs(rv-origRho)<1e-6);
      if(!rhoOk){ toast('密度只能取标准值 7760（钢）/ 17500（钨）/ 18600（贫铀）',8000,true); return }
      const ld=Lv/Dv;
      if(ld<lim.ld[0]||ld>lim.ld[1]){
        toast(`长径比 L/D = ${ld.toFixed(1)} 超出 ${lim.ld[0]}~${lim.ld[1]}（库内实测约 9~30）`,9000,true); return }
      await flushAmmoEdits().catch(()=>0);   // 先把本页其它已改输入写进内存，避免重渲染丢失
      const ch={kind:'dart_pen',unit,blk:row.dataset.blk,belt:row.dataset.belt,
        index:+row.dataset.ci||0,weight:row.dataset.weight||'bullet',
        workingLength:Lv,damageCaliber:Dv,density:rv,material:S.value,speed:vv};
      const j=await post('/api/save',{changes:[ch]});
      const r=(j.results||[])[0]||{};
      if(j.ok&&r.ok){
        if(r.nochange){ toast('数值和当前完全一样，没有需要写回的变化',6000); return }
        const nd=r.dart||{};
        appliedChanges++; updateDirtyBadge();
        const nm=(row.querySelector('.id')||{}).textContent||'钢针';
        toast(`已写入内存：${esc(nm)} `+
          `L=${num(nd.workingLength)}mm · D=${num(nd.D)}mm · ${esc(dartMaterialCn(nd.material))} ${num(nd.density)}kg/m³ · `+
          `${num(nd.speed)}m/s → 预计穿深 <b>${nd.penetration==null?'—':num(nd.penetration)}</b> mm`+
          `<br><span class="hint">还没进游戏：点右上「保存并安装到游戏」才写盘</span>`,10000);
        await reloadAmmo();        // 重拉服务端最新值（读回确认）
      }else{
        toast('写回失败：'+esc(r.error||j.error||'未知错误'),10000,true);
      }
    };
    upd();
  });
}

function guidanceNeedTags(w){
  const needs=_gdNeeds(w.guidance||[]);
  if(!needs.length) return '';
  const cn={laser_range_finder:'激光照射器',radar:'雷达',thermal:'红外/热成像'};
  return needs.map(k=>`<span class="tag warn" data-needdev="${esc(k)}" title="${esc(I18N.t('ui.text.10611'))}">${esc(I18N.t('ui.text.10612',{t1:cn[k]||k}))}</span>`).join('');
}

function ammoWeaponCards(d){
  /* 地面载具（坦克/舰船/人）的「携弹量」在**载具 blk** 的 commonWeapons/Weapon/bullets 里；
     飞机/直升机的每门备弹由 weapon.bullets + 载具 blk 镜像双写（data-wm 通道，别动）。 */
  const ground=d.kind!=='air'&&d.kind!=='helicopter';
  return d.weapons.map((w,wi)=>{
    if(!w.exists&&!w.mounts.filter(m=>m.blk).length) return '';
    const isRocket=w.category==='rocket'||(w.category||'').startsWith('missile');
    const isBomb=w.category==='bomb';
    const isTorpedo=w.category==='torpedo';
    const hasOwnBody=(isRocket&&w.rocket)||(isBomb&&w.bomb);
    const body=(isTorpedo&&w.torpedo)
      ?torpedoReadonlyHtml(w)
      :hasOwnBody
        ?(isRocket?missileEditorHtml(w):bombEditorHtml(w))
        :(w.belts.map((b,bi)=>beltHtml(w,b)).join('')||'<div class="hint" style="padding:6px">这门炮没有可编辑的弹链</div>');
    const catTag=w.categoryCn?`<span class="tag${(w.category||'').startsWith('missile')?' mis':''}">${esc(w.categoryCn)}</span>`:'';
    const torpTag=(isTorpedo&&w.torpedo&&w.torpedo.explosiveMass!=null)
      ?`<span class="tag mis" title="鱼雷当量 explosiveMass">当量 ${num(w.torpedo.explosiveMass)}</span>`:'';
    const presetTag=((w.mounts||[]).some(m=>m.preset))
      ?`<span class="tag" title="${esc([...new Set((w.mounts||[]).map(m=>m.preset).filter(Boolean))].join(' / '))}">来自 weapon_presets 预设</span>`:'';
    const wcn=wname(w.path||w.blk,w.categoryCn||'武器');
    return `<div class="card"><h3>武器 ${wi+1} · ${esc(wcn)}
      <span class="sub" title="${esc(w.path||w.blk||'（空 blk）')}">（悬停看文件路径）</span>
      ${catTag}${torpTag}${presetTag}
      <span class="tag">挂点×${w.mounts.length}</span>
      ${(()=>{ const b=w.stats.bullets;
        if(b==null||b==='') return '';
        const neg = Number(b) < 0;   // 地面炮 -1 = 占位符，炮文件不计数
        return neg
          ? `<span class="tag warn" title="${esc(I18N.t('ui.text.10941'))}">携弹 ${num(b)} · ${esc(I18N.t('ui.text.10942'))}</span>`
          : `<span class="tag" title="weapon.bullets：这门炮的携弹量">携弹 ${num(b)}</span>`; })()}
      ${(()=>{ /* 生效携弹量：套用已启用改装件 effects 覆写后的真值（虎王 smoke 覆写=70） */
        const eff=w.effectiveBullets;
        if(eff==null) return '';
        const base=w.vehicleBullets;
        const over=(eff!==base)||!!w.effectiveOverriddenBy;
        return over
          ? `<span class="tag bad" title="${esc(I18N.t('ui.text.10950'))}">${esc(I18N.t('ui.text.10948'))} ${num(eff)} · ${esc(I18N.t('ui.text.10949',{t1:(w.effectiveOverriddenBy||'?')}))}</span>`
          : `<span class="tag" title="${esc(I18N.t('ui.text.10950'))}">${esc(I18N.t('ui.text.10948'))} ${num(eff)}</span>`; })()}
      ${(w.bulletOverrides&&w.bulletOverrides.length)? w.bulletOverrides.map(o=>
          `<span class="tag ${o.enabled?'warn':''}" title="${esc(I18N.t('ui.text.10950'))}">${esc(o.mod)}: ${num(o.bullets)}${o.enabled?'':'（未启用）'}</span>`).join('') : ''}
      ${w.stats.shotFreq?`<span class="tag" title="射速（shotFreq，发/秒）：装填间隔 = 1 / shotFreq">${shotFreqShort(w.stats.shotFreq)}</span>`:''}
      ${w.stats.isBulletBelt?'<span class="tag" title="isBulletBelt：这条弹链按弹链装填">弹链装填</span>':''}
      ${(w.stats.maxDeltaAngle!=null||w.stats.maxDeltaAngleVertical!=null)?`<span class="tag" title="${esc(I18N.t('ui.text.10670'))}">${esc(I18N.t('ui.text.10671',{t1:w.stats.maxDeltaAngle!=null?num(w.stats.maxDeltaAngle):'—'}))}</span>`:''}
      <button class="sm" onclick="newBeltDialog('${esc(w.path||'')}','${esc(w.name||'')}')" title="按选定弹种与数量新建一条弹链（会复制源弹链结构）">新建弹链</button>
      <button class="sm ghost" data-revert-weapon="${esc(w.path||'')}" title="丢弃该武器文件（含 _default 副本）本会话的全部 in-memory 编辑，回到归档原值。注意：只还原炮文件里的 weapon.bullets / 弹参数；wpcost 的「备弹 ammoCount」改动用每条弹链旁的「还原备弹」按钮">还原此武器原值</button>
      ${w.error?`<span class="tag bad">${esc(w.error)}</span>`:''}</h3>
      ${(w.stats.maxDeltaAngle!=null||w.stats.maxDeltaAngleVertical!=null)?`<div class="kv" style="margin:4px 0">
        <div><label title="${esc(I18N.t('ui.text.10670'))}">${esc(I18N.t('ui.text.10672'))}</label>
          <input data-gd="h" data-blk="${esc(w.path||w.blk||'')}" value="${num(w.stats.maxDeltaAngle)}" data-orig="${num(w.stats.maxDeltaAngle)}"
            title="${esc(I18N.t('ui.text.10673'))}"></div>
        ${w.stats.maxDeltaAngleVertical!=null?`<div><label title="${esc(I18N.t('ui.text.10674'))}">${esc(I18N.t('ui.text.10675'))}</label>
          <input data-gd="v" data-blk="${esc(w.path||w.blk||'')}" value="${num(w.stats.maxDeltaAngleVertical)}" data-orig="${num(w.stats.maxDeltaAngleVertical)}"
            title="${esc(I18N.t('ui.text.10674'))}"></div>`:''}
        <div style="grid-column:1/-1"><span class="hint">${esc(I18N.t('ui.text.10676'))}</span></div>
      </div>`:''}
      ${hasOwnBody?'':(ground?(w.vehicleBullets==null?'':`<div class="kv" style="margin:4px 0">
        <div><label title="总弹量 = 载具 blk 的 commonWeapons/Weapon/bullets：游戏里这门炮能带多少发（实测 cn_vt_5 主炮 = 38 发）">总弹量（本车携弹）★</label>
          <input data-vb="bullets" data-blk="${esc(w.blk||'')}" value="${num(w.vehicleBullets)}" data-orig="${num(w.vehicleBullets)}"
            placeholder="commonWeapons/Weapon/bullets"
            title="总弹量（commonWeapons/Weapon/bullets）：游戏里这门炮能带多少发。改大 = 带弹更多；改小 = 更少。留空 = 不改"></div>
        <div style="align-self:end"><button class="sm" type="button" onclick="openAmmoDistributeDialog()" title="按门设携弹量，或填该炮总弹量后均分">总备弹分配</button>
          <label class="hint" style="display:block;margin-top:4px" title="${esc(I18N.t('ui.text.10950'))}"><input type="checkbox" data-vb-drop="${esc(w.blk||'')}"> ${esc(I18N.t('ui.text.10951'))}</label></div>
        <div style="grid-column:1/-1"><span class="hint">这一项<b>就是游戏里能带多少发</b>：载具 blk 的 <code>commonWeapons/Weapon/bullets</code>（多门炮各改各的）。炮文件里的 <code>weapon.bullets</code> 对地面炮是 <code>-1</code> 占位、不参与计数；下面每条弹链的「备弹 ammoCount/maxCount」是<b>改装/补给经济口径</b>（每次购买发数 / 补给库上限），改它不会改游戏内携弹量。</span></div>
      </div>`):`<div class="kv" style="margin:4px 0">
        <div><label title="weapon.bullets：炮文件里的携弹量。飞机真正生效的每门备弹是载具 blk 的 commonWeapons/Weapon/bullets，本工具会同步写入两处">携弹量（每门）</label>
          <input data-wm="bullets" data-blk="${esc(w.path||'')}" value="${num(w.stats.bullets)}" data-orig="${num(w.stats.bullets)}" placeholder="weapon.bullets" title="weapon.bullets：整门炮的总携弹量。改大 = 带更多；改小 = 更少"></div>
        <div><label title="weapon.bulletsCartridge：一次压几个弹夹/弹巢容量">备弹夹数（弹巢容量，一般不改）</label>
          <input data-wm="bulletsCartridge" data-blk="${esc(w.path||'')}" value="${num(w.stats.bulletsCartridge)}" data-orig="${num(w.stats.bulletsCartridge)}" placeholder="weapon.bulletsCartridge" title="weapon.bulletsCartridge：整门炮一次能压几个弹夹（弹巢容量）。一般不用改"></div>
        <div style="align-self:end"><button class="sm" type="button" onclick="openAmmoDistributeDialog()" title="按门设携弹量，或填总备弹量后均分">总备弹分配</button></div>
        <div style="grid-column:1/-1"><span class="hint">这两项是<b>整门炮共用</b>的武器参数。飞机真正生效的每门备弹是载具 blk 的 <code>commonWeapons/Weapon/bullets</code>（本工具会同步写两处）；弹链旁的「备弹 ammoCount」是改装/补给口径。</span></div>
      </div>`)}
      ${hasOwnBody?'':`<div class="kv" style="margin:4px 0">
        <div><label title="射速（shotFreq，发/秒）：装填间隔 = 1 / shotFreq">${w.stats.shotFreq>0&&w.stats.shotFreq<1?I18N.t('ui.text.9980',{t1:Math.round(1/w.stats.shotFreq)}):I18N.t('ui.text.678')}</label>
          <input data-rl="shotFreq" data-blk="${esc(w.path||'')}" value="${num(w.stats.shotFreq)}" data-orig="${num(w.stats.shotFreq)}" placeholder="shotFreq" title="射速：每秒发射数。88mm KwK43 shotFreq=0.117 ≈ 8.5 秒/发；机枪 shotFreq=100 ≈ 100 发/秒">
          ${(()=>{ const eff=w.effectiveShotFreq, ov=w.shotFreqOverrides||[];
            if(eff==null) return '';
            if(!ov.length) return `<span class="tag" title="${esc(I18N.t('ui.text.10950'))}">${esc(I18N.t('ui.text.10952'))} ${num(eff)}</span>`;
            return `<span class="tag bad" title="${esc(I18N.t('ui.text.10950'))}">${esc(I18N.t('ui.text.10952'))} ${num(eff)} · ${esc(I18N.t('ui.text.10953',{t1:ov.map(o=>o.mod).join('/')}))}</span>`; })()}</div>
        ${w.stats.reloadTime!=null?`<div><label title="reloadTime：换弹/装填时间（秒）">换弹时间（秒）</label>
          <input data-rl="reloadTime" data-blk="${esc(w.path||'')}" value="${num(w.stats.reloadTime)}" data-orig="${num(w.stats.reloadTime)}" placeholder="reloadTime" title="换弹时间（机枪弹链换弹等），单位秒"></div>`:''}
        <div style="grid-column:1/-1"><span class="hint">${w.stats.shotFreq>0
          ? (w.stats.shotFreq>=1 ? I18N.t('ui.text.9982',{t1:Math.round(w.stats.shotFreq*60),t2:num(w.stats.shotFreq)}) : I18N.t('ui.text.9983',{t1:(1/w.stats.shotFreq).toFixed(1)}))
          : ''}${w.stats.shotFreq>0?' · ':''}整门炮共用</span></div>
      </div>`}
      ${w.category==='container'?`<div class="hint" style="margin:8px 0 0">这是<b>挂架 / 火箭巢容器</b>：这里改的是「每巢发数、吊舱阻力」这类<b>容器</b>属性。火箭弹本体（质量 / 推力 / 装药 / 阻力）在<b>「弹药」页</b>对应的火箭条目里改；改弹体时会连字节相同的 <code>_default</code> 副本一起写，游戏里才一定生效。</div>`:''}
      ${body}</div>`;
  }).join('');
}

function beltHtml(w,b){
  const shared=ammoBeltShared(w,b);
  const added=!!b.addedByTool;         // 由「加入此炮弹」登记进本车（可移除）
  /* 地面车（坦克/舰船）：wpcost 的 ammoCount/maxCount 只是**改装/补给经济口径**
     （游戏 backend/modifications.py：ammoCount=每次购买发数、maxCount=补给库存上限），
     改它并不改游戏里能带多少发 —— 携弹量在武器卡片的「总弹量」（commonWeapons/Weapon/bullets）。 */
  const ground=!!(M&&M.kind!=='air'&&M.kind!=='helicopter');
  const amTip=ground
    ?'wpcost 的 ammoCount/maxCount 是改装/补给经济口径（每次购买发数 / 补给库存上限），改它不会改游戏内携弹量；要改携弹请用上面武器卡片的「总弹量」'
    :'wpcost 里登记的 ammoCount（每次购买/补给发数）与 maxCount（补给库存上限）。飞机真正生效的每门备弹是载具 blk 的 commonWeapons/Weapon/bullets（本工具双写）';
  const reg=b.registered?`<span class="tag ok">已注册 wpcost</span>`:`<span class="tag">未注册</span>`;
  const mod=b.mod?`<span class="tag">ammoCount ${num(b.mod.ammoCount)} · maxCount ${num(b.mod.maxCount)}</span>`:'';
  const mag=`
    <div class="mag"><span title="单发装填数（bulletCount）：这条弹链里每一发位置装几发弹。改大 = 弹夹更长、带弹更多；改小 = 更少">弹巢容量</span>
      <input data-bm="bulletCount" data-unit="${esc(curUnit||'')}" data-blk="${esc(w.path||'')}" data-belt="${esc(b.id)}"
        value="${b.bullets.every(x=>x.bulletCount!==null)?num(b.bullets[0].bulletCount):''}"
        data-orig="${b.bullets.every(x=>x.bulletCount!==null)?num(b.bullets[0].bulletCount):''}"
        placeholder="单发数" title="单发装填数（bulletCount）：每个弹位装几发。改大 = 每发位置装更多弹药"> ×${b.bullets.length} 种 = <b>${b.bulletCountSum||'—'}</b> 发
      <span title="备弹夹数（bulletsCartridge）：这门炮一次能压几个弹夹。改大 = 备弹夹更多">备弹夹</span>
      <input data-bm="bulletsCartridge" data-blk="${esc(w.path||'')}" data-belt="${esc(b.id)}"
        value="${num(b.bulletsCartridge)}" data-orig="${num(b.bulletsCartridge)}" placeholder="备弹夹数" title="备弹夹数（bulletsCartridge）：改大 = 备弹夹更多">
      ${b.registered?`<span title="${esc(amTip)}">${esc(I18N.t(ground?'ui.text.10936':'ui.text.10937'))}</span>
      <input data-am="ammoCount" data-mod="${esc(b.modKey)}" data-belt="${esc(b.id)}" data-link="supply|${esc(b.modKey)}|ammoCount" value="${num(b.mod.ammoCount)}"
        data-orig="${num(b.mod.ammoCount)}" placeholder="${ground?'每次购买发数':'备弹总数'}" title="ammoCount（wpcost）：${esc(amTip)}">
      <input data-am="maxCount" data-mod="${esc(b.modKey)}" data-belt="${esc(b.id)}" value="${num(b.mod.maxCount)}"
        data-orig="${num(b.mod.maxCount)}" placeholder="${ground?'补给库存上限':'备弹上限'}" title="maxCount（wpcost）：${esc(amTip)}">
      <button type="button" class="sm" data-revert-ammo="1" data-mod="${esc(b.modKey)}" title="把该弹种的 ammoCount/maxCount 还原为原版（client 归档原值），只动这两个数，不动别的弹种">还原${ground?'补给':'备弹'}</button>`:''}
      <span class="hint" title="${esc(amTip)}">弹夹=单发数之和；${ground?'补给=wpcost 经济字段':'备弹=wpcost 登记数'}</span></div>`;

  const rows=b.bullets.map(bl=>{
    const sh=bl.shatter;
    const tag=bl.bulletType?`<span class="tag">${esc(bl.bulletType)}</span>`:'';
    return `<tr>
      <td>#${bl.i} ${tag}</td>
        <td class="pname" title="${esc(bl.bulletName||'')}">${esc(wname(bl.bulletName,bl.bulletType)||((bl.bulletType&&('('+bl.bulletType+')'))||('弹种 #'+bl.i)))}</td>
      <td><input data-bf="mass" data-blk="${esc(w.path||'')}" data-belt="${esc(b.id)}" data-ci="${bl.i}"
            value="${num(bl.mass)}" data-orig="${num(bl.mass)}"></td>
      <td><input data-bf="explosiveMass" data-blk="${esc(w.path||'')}" data-belt="${esc(b.id)}" data-ci="${bl.i}"
            value="${num(bl.explosiveMass)}" data-orig="${num(bl.explosiveMass)}"></td>
      <td>${sh?`<input style="width:70px;border-color:var(--color-status-warning-bg)" data-bf="countPortion" data-blk="${esc(w.path||'')}"
            data-belt="${esc(b.id)}" data-ci="${bl.i}" value="${num(sh.countPortion)}" data-orig="${num(sh.countPortion)}">`
          :'<span class="hint">无 shatter</span>'}</td>
      <td>${sh?`<input data-bf="useRealShatters" data-bool="1" data-blk="${esc(w.path||'')}"
            data-belt="${esc(b.id)}" data-ci="${bl.i}" value="${sh.useRealShatters?'1':'0'}" data-orig="${sh.useRealShatters?'1':'0'}">`:'—'}</td>
      <td>${sh?sh.segments.length+' 段':'—'}</td>
      <td>${bl.bulletCount!==null?`<input data-bf="bulletCount" data-int="1" data-blk="${esc(w.path||'')}"
            data-belt="${esc(b.id)}" data-ci="${bl.i}" value="${num(bl.bulletCount)}" data-orig="${num(bl.bulletCount)}">`:'—'}</td>
      <td><button class="sm" data-exp="${esc(w.path||'')}|${esc(b.id)}|${bl.i}">展开</button>
        <label class="mini" title="${esc(I18N.t('ui.text.10785'))}"><input type="checkbox" data-bullet-force> ${esc(I18N.t('ui.text.10785'))}</label>
        <button class="sm" data-bullet-fix="${esc(w.path||'')}|${esc(b.id)}|${esc(bl.bulletName||'')}" title="修复这发弹在游戏里的显示（补 wpcost/catalog/lang/孪生镜像）">${esc(I18N.t('ui.text.10786'))}</button>
        <button class="sm danger" data-bullet-del="${esc(w.path||'')}|${esc(b.id)}|${esc(bl.bulletName||'')}" title="从这条弹链删除这发子弹药（bullet_remove）">删</button></td></tr>
      <tr class="hide" data-exp-row="${esc(w.path||'')}|${esc(b.id)}|${bl.i}"><td colspan="9">${
        bulletEditorHtml(w,b,bl)}</td></tr>`;
  }).join('');

  return `<div class="belt"${shared?' data-shared="1"':''}>
    <div class="bh"><span class="id" title="原始弹链名：${esc(b.id)}">${esc(beltNameCn(b.id))}</span>
      <span class="tag" title="默认弹链 = 顶层 bullet 列表；section = 炮文件里的具名弹种节">${b.kind==='default'?'默认弹链':'弹种节'}</span>
      <span class="tag">${b.bullets.length} 种弹</span>${reg}${mod}
      ${shared?`<span class="tag bad" title="这条弹链只在共享炮文件里；本车 wpcost 的 modifications 没有它 → 游戏内用不到">本车没有</span>`:''}
      ${added?`<span class="tag ok" title="由「加入此炮弹」登记进本车（只改了本车 wpcost，没动共享炮文件）">工具加入</span>`:''}
      <span class="sp"></span>
      ${shared&&b.canAdd?`<button type="button" class="sm" data-ammo-unlock="${esc(w.path||'')}|${esc(b.id)}"
        title="把这发弹登记进本车（免费、无前置；只写本车 wpcost + 本车 blk 占位，不改共享炮文件）。保存并安装后，进游戏改装界面可能需要免费购买/装配一次">＋ 加入此炮弹</button>`:''}
      ${shared&&!b.canAdd?`<span class="tag bad" title="这个弹种只存在于炮文件、游戏的改装体系（config/modifications.blk）里没有定义，无法加入">无法加入</span>`:''}
      ${added?`<button type="button" class="sm danger" data-ammo-lock="${esc(w.path||'')}|${esc(b.id)}"
        title="从本车移除这条弹种（只删本工具加的 wpcost 条目与占位块，不动共享炮文件）">移除此炮弹</button>`:''}
      <button class="sm" data-mult="${esc(w.path||'')}|${esc(b.id)}">整条弹链（所有弹位） ×N</button>
      ${b.kind==='section'&&/(^|_)_user\d*$/i.test(b.id)?`<button class="sm danger" data-belt-del="${esc(w.path||'')}|${esc(b.id)}"
        title="删除这条弹链（belt_remove）：只删工具建的 *_user section。炮文件多车共用，删了同炮的车都会少这条">删弹链</button>`:''}
    </div>
    <div class="bb">${shared&&b.canAdd?`<div class="hint" style="margin:2px 0 5px">「加入此炮弹」只把这发弹登记进本车（免费、无前置；<b>不改共享炮文件</b>，不影响别的车）。保存并安装后，<b>进游戏「改装」界面可能需要免费购买 / 装配一次</b>，弹种才会出现在弹药列表。</div>`:''}${added?`<div class="hint" style="margin:2px 0 5px">这是本工具加进来的弹种（只写在本车 wpcost）。游戏里若没看到，去改装界面免费购买 / 装配一次；不想保留点右上「移除此炮弹」。</div>`:''}${mag}
      <div style="max-height:420px;overflow:auto"><table>
        <thead><tr><th title="这一发在弹链里的序号（从上到下依次装填）">序号</th>
        <th title="弹种名（bulletName）：游戏里显示的中文全名">弹种名</th>
        <th title="弹丸质量（kg），影响德马尔穿深与弹道">弹重 kg</th>
        <th title="装药质量（kg）：高爆/破甲弹的主要毁伤来源">装药 kg</th>
        <th title="破片系数（countPortion）：破片数量系数，越大碎片越多">破片系数</th>
        <th title="真实破片开关（useRealShatters）：1=按破片段真实生成碎片，0=简化计算">真实破片</th>
        <th title="破片段数：shatter/segment 的重名节点数（通常 5 段或 3 段）">破片段数</th>
        <th title="单发装填数（bulletCount）：这条弹链里该弹种装几发">单发数</th><th></th></tr></thead>
        <tbody>${rows}</tbody></table></div>
    </div></div>`;
}

function bulletEditorHtml(w,b,bl){
  const sh=bl.shatter, kin=bl.kinetic||{};
  const segs=sh?sh.segments.map((s,i)=>`<tr data-sg-row="${i}"><td>#${i}</td>
    <td><input data-sg="${i}|countPortion" data-blk="${esc(w.path||'')}" data-belt="${esc(b.id)}" data-ci="${bl.i}" value="${num(s.countPortion)}" data-orig="${num(s.countPortion)}" title="这一段占总破片数的比例（countPortion）"></td>
    <td><input data-sg="${i}|penetrationScale" data-blk="${esc(w.path||'')}" data-belt="${esc(b.id)}" data-ci="${bl.i}" value="${num(s.penetrationScale)}" data-orig="${num(s.penetrationScale)}" title="穿深系数（penetrationScale）：该段破片的穿甲能力比例"></td>
    <td><input data-sg="${i}|radiusScale" data-blk="${esc(w.path||'')}" data-belt="${esc(b.id)}" data-ci="${bl.i}" value="${num(s.radiusScale)}" data-orig="${num(s.radiusScale)}" title="半径系数（radiusScale）：该段破片的扩散半径比例"></td>
    <td><input data-sg="${i}|damageScale" data-blk="${esc(w.path||'')}" data-belt="${esc(b.id)}" data-ci="${bl.i}" value="${num(s.damageScale)}" data-orig="${num(s.damageScale)}" title="伤害系数（damageScale）：该段破片的伤害比例"></td>
    <td class="hint">${(s.angles||[]).join('° ~ ')}°</td></tr>`).join(''):'';
  const hp=(bl.hitpower||[]).map(([k,xy])=>`<tr><td class="pname">${esc(k)}</td>
    <td><input data-hp="${esc(k)}|0" data-blk="${esc(w.path||'')}" data-belt="${esc(b.id)}" data-ci="${bl.i}" value="${num(xy?xy[0]:'')}" data-orig="${num(xy?xy[0]:'')}" title="穿深系数（hitpower 的 x）"></td>
    <td><input data-hp="${esc(k)}|1" data-blk="${esc(w.path||'')}" data-belt="${esc(b.id)}" data-ci="${bl.i}" value="${num(xy?xy[1]:'')}" data-orig="${num(xy?xy[1]:'')}" title="距离（米，hitpower 的 y）"></td></tr>`).join('');
  const KIN_CN={demarrePenetrationK:'穿深系数 K',demarreSpeedPow:'速度指数',
    demarreMassPow:'质量指数',demarreCaliberPow:'口径指数'};
  const KIN_TIP={demarrePenetrationK:'德马尔公式的系数 K：整体缩放穿深',
    demarreSpeedPow:'弹速的指数（通常 ≈1.43）',demarreMassPow:'弹重的指数（通常 ≈0.5）',
    demarreCaliberPow:'口径的指数（通常 ≈0.5）'};
  const kinFields=['demarrePenetrationK','demarreSpeedPow','demarreMassPow','demarreCaliberPow']
    .map(f=>`<div><label title="${esc(KIN_TIP[f]||f)}">${esc(KIN_CN[f]||f)}</label><input data-kf="${f}" data-blk="${esc(w.path||'')}" data-belt="${esc(b.id)}" data-ci="${bl.i}" value="${num(kin[f])}" data-orig="${num(kin[f])}" title="${esc(KIN_TIP[f]||f)}"></div>`).join('');
  const typeSel=`<div style="margin:8px 0 2px;font-weight:600;color:var(--acc)">弹种 / 装药 / 弹道</div>
    <div class="seg-fields">
      <div><label title="弹药类型 bulletType：决定弹道与毁伤模型。ap=穿甲 aphe=穿甲爆破 heat_tank=破甲 he_frag=杀伤爆破 apds_fs_tank=尾翼脱壳 aam=空空导弹（悬停看全部取值）">弹药类型</label>
        ${optSelect(`data-bf="bulletType" data-blk="${esc(w.path||'')}" data-belt="${esc(b.id)}" data-ci="${bl.i}" data-orig="${esc(bl.bulletType||'')}" title="bulletType：弹药类型（有限取值，用下拉）"`, bl.bulletType, BULLET_TYPES)}</div>
      <div><label title="装药类型 explosiveType：决定炸药能量密度（tnt=1.0 / rdx=1.6 / comp_b=1.31 …）。能量密度可在「装药能量密度」按钮里改">装药类型</label>
        ${optSelect(`data-bf="explosiveType" data-blk="${esc(w.path||'')}" data-belt="${esc(b.id)}" data-ci="${bl.i}" data-orig="${esc(bl.explosiveType||'')}" title="explosiveType：装药类型，影响等效 TNT 与爆炸威力"`, bl.explosiveType, EXPLOSIVE_TYPES)}</div>
      <div><label title="炮口初速（米/秒），对应字段 bullet/speed。弹速越高，穿深（德马尔）与弹道越平直">弹速 m/s</label>
        <input data-bf="speed" data-blk="${esc(w.path||'')}" data-belt="${esc(b.id)}" data-ci="${bl.i}" value="${num(bl.speed)}" data-orig="${num(bl.speed)}" title="speed：炮口初速（m/s）"></div>
      <div><label title="后坐力系数 bullet/recoilMultiplier：HE/HEAT 常见 0.05，越小后坐越轻">后坐力系数</label>
        <input data-bf="recoilMultiplier" data-blk="${esc(w.path||'')}" data-belt="${esc(b.id)}" data-ci="${bl.i}" value="${num(bl.recoilMultiplier)}" data-orig="${num(bl.recoilMultiplier)}" title="recoilMultiplier：后坐力系数"></div>
    </div>`;
  return `<div class="seg" data-caliber="${num(bl.caliber)}">
    <div class="hint" title="伤害块路径：shatter/kinetic 在 blk 里的实际位置">伤害块位置：<code>${esc(sh?sh.path:kin.path||'—')}</code>
      ｜ 口径 ${num(bl.caliber)} m · 阻力 Cx ${num(bl.Cx)}</div>
    ${typeSel}
    ${effPreviewHtml(bl)}
    <details class="fold"><summary>高级参数（破片 · 命中威力 · 德马尔穿深）</summary>
    ${sh?`<div style="margin:6px 0 2px;font-weight:600;color:var(--acc)">破片段（segment 是重名节点，改一个只影响一段）</div>
    <table><thead><tr><th title="破片段的序号">段</th>
      <th title="该段占总破片数的比例（countPortion）">数量系数</th>
      <th title="该段破片的穿甲能力比例（penetrationScale）">穿深系数</th>
      <th title="该段破片的扩散半径比例（radiusScale）">半径系数</th>
      <th title="该段破片的伤害比例（damageScale）">伤害系数</th><th>角度</th></tr></thead>
    <tbody>${segs}</tbody></table>`:`<div class="hint">这一发没有 shatter 块（AP/APDS 常见）。要加就得复制一个带 shatter 的真实弹种。</div>`}
    <div style="margin:10px 0 2px;font-weight:600;color:var(--acc)" title="hitpower：按距离衰减的穿深系数（p2 = 系数, 距离 m）">命中威力（穿深系数 / 距离）</div>
    ${hp?`<table><tbody>${hp}</tbody></table>`:'<div class="hint">没有 hitpower 块</div>'}
    <div style="margin:10px 0 2px;font-weight:600;color:var(--acc)" title="德马尔公式：P = K × m^质量指数 × v^速度指数 ÷ d^口径指数">德马尔公式系数（决定穿深）</div>
    <div class="kv">${kinFields||'<span class="hint">没有 kinetic 块</span>'}</div>
    </details>
  </div>`;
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
    if(!confirm('从这条弹链删除这发弹药？\n'+bname)) return;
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
    /* confirm() 不是 DOM，i18n 的 DOM 层翻译碰不到 → 必须显式取译文（belt 是数据名，原样传入） */
    if(!confirm(I18N.t('ui.text.9965',{t1:belt}))) return;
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

/* 「加入此炮弹 / 移除此炮弹」：只改本车 wpcost（后端 ammo_unlock），不动共享炮文件。
   加/删后重拉弹药页：按钮状态、条数、「本车没有」分组都会跟着变。 */
async function ammoUnlockToggle(btn, spec, on){
  const belt=String(spec||'').split('|').pop();
  if(!belt){ toast('缺弹链名'); return; }
  btn.disabled=true;
  const j=await post('/api/save',{changes:[{kind:'ammo_unlock',unit:curUnit,belt,on:!!on}]});
  const r=(j.results||[])[0]||{};
  btn.disabled=false;
  if(j.ok&&r.ok){
    appliedChanges++; if(typeof updateDirtyBadge==='function') updateDirtyBadge();
    toast((on?'已加入「':'已移除「')+beltNameCn(belt)+'」'
      +(on?'：保存并安装后，进游戏改装界面可能需要免费购买 / 装配一次':''),10000);
    await reloadAmmo();
  }else{
    toast('失败：'+esc(r.error||j.error||'未知错误'),10000,true);
  }
}

async function reloadAmmo(){
  const m=await api('/api/ammo/'+encodeURIComponent(curUnit));
  if(!m.error){M=m;renderTab()}
}

/* ---- 装药能量密度（相对 TNT，全局表） */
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

/* ---- 新增弹种 */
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

/* ---- 添加弹药（AP/HE 分类抽屉，从全局弹药库按 bulletType 拉取） */
function addAmmoDialog(){
  const d=M;
  const targets=[];
  (d.weapons||[]).forEach((w,wi)=>{
    if(!w.exists) return;
    (w.belts||[]).forEach(b=>{
      targets.push({blk:w.path||w.blk, belt:b.id, label:`炮 ${wi+1} · ${b.id}（${b.bullets.length} 发）`});
    });
  });
  if(!targets.length){ toast('本车没有可用的炮/弹链'); return; }
  $('#dlg').innerHTML=`<h3>添加弹药 · 按弹种分类（AP / HE）</h3>
    <div class="alert info">从<b>全局弹药库</b>（aces 全部炮文件按 bulletType 分类）点选原版弹 → 复制改名挂到<b>本车某门炮的弹链</b>；
      也可点子类的「自定义」自由编辑字段（弹速/装药/后坐力/破片…）。全部只进内存，装机才落盘。</div>
    <div class="addammo-target">
      <div><label>挂到哪门炮的哪条弹链</label><select id="aa_target" style="width:100%">${targets.map((t,i)=>`<option value="${i}">${esc(t.label)}</option>`).join('')}</select></div>
      <div><label>搜索弹名 / 弹种</label><input id="aa_q" style="width:100%" placeholder="如 100mm_br_412d / apfsds"></div>
      <div style="grid-column:1/-1"><label class="rwr-switch"><input type="checkbox" id="aa_reg" checked>
        ${esc(I18N.t('ui.text.10600'))}</label>
        <span class="hint">${esc(I18N.t('ui.text.10601'))}</span></div>
    </div>
    <div id="aa_groups"><div class="hint">正在同步数据中…（首次需解析游戏数据，之后秒开）</div></div>
    <div id="aa_editor"></div>
    <div class="foot"><button class="ghost" data-close>取消</button>
      <button class="primary" id="aa_go" disabled>复制并挂载</button></div>`;
  $('#dlg').classList.add('open');$('#dlg').classList.add('wide');$('#mask').classList.add('open');

  const state={lib:null, sel:null};
  const goBtn=$('#aa_go');
  const rd=(id)=>{const e=$('#'+id);return e&&String(e.value).trim()!==''?e.value.trim():undefined};

  function renderEditor(){
    const s=state.sel;
    const lib=state.lib;
    const btOpts=(lib&&lib.bulletTypes)?Object.keys(lib.bulletTypes).sort()
      .map(v=>`<option value="${esc(v)}"${s&&s.bulletType===v?' selected':''}>${esc(v)}</option>`).join(''):'';
    $('#aa_editor').innerHTML = s ? `<div class="belt">
      <div class="bh"><span class="id">${esc(wname(s.name,'（自定义）'))}</span>
        <span class="tag">${esc(s.bulletType)}</span><span class="tag ok">${esc(s.sub)}</span>
        <span class="hint">${s.caliber!=null?('口径 '+num(s.caliber)+' · '):''}弹速 ${num(s.speed)} · 装药 ${num(s.explosiveMass)}</span></div>
      <div class="bb"><div class="kv">
        <div style="grid-column:1/-1"><label>新 id（留空=原名_user）</label><input id="aa_id" style="width:100%" value="${esc(s.name? s.name+'_user':'')}"></div>
        <div><label>显示名（中文）</label><input id="aa_label" style="width:100%"></div>
        <div><label>短名</label><input id="aa_short" style="width:100%"></div>
        <div><label>弹种 bulletType</label><select id="aa_bt" style="width:100%">${btOpts}</select></div>
        <div><label>弹速 speed</label><input id="aa_speed" value="${num(s.speed)}"></div>
        <div><label>装药 explosiveMass</label><input id="aa_expl" value="${num(s.explosiveMass)}"></div>
        <div><label>弹重 mass</label><input id="aa_mass" value="${num(s.mass)}"></div>
        <div><label>口径 caliber</label><input id="aa_cal" value="${num(s.caliber)}"></div>
        <div><label>后坐力倍率 recoilMultiplier</label><input id="aa_recoil" placeholder="留空不改"></div>
        <div><label>阻力 Cx</label><input id="aa_cx" placeholder="留空不改"></div>
        <div><label>最大射程 maxDistance</label><input id="aa_dist" placeholder="留空不改"></div>
        <div><label>爆炸半径 explosionPatchRadius</label><input id="aa_patch" placeholder="留空不改"></div>
        <div><label>毁伤半径 rendinstDamageRadius</label><input id="aa_rend" placeholder="留空不改"></div>
        <div><label>子弹数 bulletCount</label><input id="aa_cnt" placeholder="留空不改"></div>
        <div><label>破片 countPortion</label><input id="aa_cp" placeholder="留空不改"></div>
        <div><label>真实破片 useRealShatters</label><select id="aa_urs"><option value="">不改</option><option value="1">开</option><option value="0">关</option></select></div>
      </div>
      <div class="hint">「能量密度」不是弹的单字段——装药威力在「装药能量密度（全局）」里改 explosive.blk；
        这里改装药 explosiveMass 即等效提升单发威力。留空字段 = 沿用原版弹的值。</div></div></div>`
      : `<div class="hint">在上面抽屉里点选一个原版弹，或点某个子类的「自定义」。</div>`;
    goBtn.disabled=!s;
  }

  api('/api/ammo-library').then(lib=>{
    state.lib=lib;
    /* 知识库结论（docs/经验/弹药系统审计.md L529「添加弹药抽屉显示弹药库为空」）：
       降级返回是 `ok:false` + 仍带 groups（stale/内存包透传），以前只判 `lib.error` 就直接 return，
       结果抽屉显示"弹药库为空"。现在：有 groups 就照常渲染（顶部加降级提示），
       只有真的没有 data 时才显示错误。 */
    const _libDegraded = (lib.ok === false) || !!lib.stale;
    if(lib.error && !(lib.groups && lib.groups.length)){
      setHtml('#aa_groups','<div class="alert">'+esc(lib.error)+'</div>'); return;
    }
    if(lib.groups && lib.groups.length && _libDegraded){
      setHtml('#aa_groups','<div class="warnbar">全局弹药库降级读取（'+
        esc(lib.stale || lib.note || '数据可能不是最新')+'），仍可继续选弹。</div>');
    }
    /* 分批渲染：全局弹药库有 2700+ 发弹，一次性画全部 chip 会卡住主线程几百毫秒。
       每个子类先画前 40 个，其余点「显示更多」再按帧追加（追加的 chip 由 #aa_groups 上的
       事件委托处理，不用逐个绑 onclick）。 */
    const PAGE=40;
    const chip=(s)=>`<button class="chip amchip" data-shell="${esc(JSON.stringify(s))}">${
      s.bulletType?`<img class="hp-ico" src="/api/ammoicon/${encodeURIComponent(s.bulletType)}" loading="lazy" alt="" title="${esc(s.bulletType)}">`:''}${
      esc(wname(s.name,s.name))}</button>`;
    const groups=(lib.groups||[]).map(g=>{
      const subs=(g.subs||[]).map(sub=>{
        const all=sub.shells||[];
        const first=all.slice(0,PAGE);
        const rest=all.length-first.length;
        const more=rest?`<button class="sm ghost ammore" data-ammore="${esc(sub.id)}">显示更多（还有 ${rest} 种）</button>`:'';
        return `<details class="ammo-sub"><summary><span>${esc(sub.cn)}</span><span class="cnt">${sub.count} 种</span></summary>
          <div class="ammo-shells">${first.map(chip).join('')||'<span class="hint">（无）</span>'}${more}</div>
          <button class="sm ghost amcustom" data-sub="${esc(sub.id)}">＋ 自定义（以第一发为模板）</button>
        </details>`;
      }).join('');
      return `<details class="ammo-drawer ${esc(g.id)}" ${g.id!=='other'?'open':''}>
        <summary>${esc(g.cn)} <span class="cnt">${(g.subs||[]).reduce((a,s)=>a+s.count,0)} 种</span></summary>
        <div class="ammo-subs">${subs}</div></details>`;
    }).join('');
    const boxG=$('#aa_groups');
    boxG.innerHTML=groups||'<div class="hint">弹药库为空</div>';
    const subById=(id)=>{
      for(const g of (lib.groups||[])) for(const s of (g.subs||[])) if(s.id===id) return s;
      return null;
    };
    // 事件委托：点 chip 选中 / 点「显示更多」追加 / 点「自定义」
    boxG.onclick=async (e)=>{
      const more=e.target.closest('.ammore');
      if(more){
        e.preventDefault(); e.stopPropagation();
        const sub=subById(more.dataset.ammore);
        if(!sub){ more.remove(); return; }
        more.disabled=true;
        const wrap=more.parentElement;
        const all=sub.shells||[];
        const shown=wrap.querySelectorAll('.amchip').length;
        const rest=all.slice(shown);
        const CHUNK=160;
        let i=0;
        const step=()=>{
          const html=rest.slice(i,i+CHUNK).map(chip).join('');
          more.insertAdjacentHTML('beforebegin',html);
          i+=CHUNK;
          if(i<rest.length) requestAnimationFrame(step);
          else more.remove();
        };
        requestAnimationFrame(step);
        return;
      }
      const custom=e.target.closest('.amcustom');
      if(custom){
        e.preventDefault(); e.stopPropagation();
        const sub=subById(custom.dataset.sub);
        const tpl=sub&&sub.shells&&sub.shells[0];
        if(!tpl){toast('该子类没有可复制的模板');return}
        state.sel=JSON.parse(JSON.stringify(tpl)); state.sel.name='';
        $$('#aa_groups .amchip').forEach(x=>x.classList.remove('on'));
        renderEditor();
        return;
      }
      const b=e.target.closest('.amchip');
      if(b){
        state.sel=JSON.parse(b.dataset.shell);
        $$('#aa_groups .amchip').forEach(x=>x.classList.toggle('on',x===b));
        renderEditor();
      }
    };
  }).catch(e=>{setHtml('#aa_groups','<div class="alert">弹药库读取失败：'+esc(e.message||e)+'</div>')});

  $('#aa_q').oninput=()=>{
    const q=$('#aa_q').value.trim().toLowerCase();
    $$('#aa_groups .amchip').forEach(b=>{b.style.display=(!q||b.dataset.shell.toLowerCase().includes(q))?'':'none'});
  };

  goBtn.onclick=async()=>{
    const s=state.sel; if(!s){toast('先选一个弹种');return}
    const t=targets[+$('#aa_target').value]; if(!t){toast('先选目标弹链');return}
    const fields={};
    [['aa_speed','speed'],['aa_expl','explosiveMass'],['aa_mass','mass'],['aa_cal','caliber'],
     ['aa_recoil','recoilMultiplier'],['aa_cx','Cx'],['aa_dist','maxDistance'],
     ['aa_patch','explosionPatchRadius'],['aa_rend','rendinstDamageRadius']]
      .forEach(([id,k])=>{const v=rd(id); if(v!==undefined) fields[k]=v});
    const shatter={};
    const cp=rd('aa_cp'); if(cp!==undefined) shatter.countPortion=cp;
    const urs=rd('aa_urs'); if(urs==='1') shatter.useRealShatters=true; else if(urs==='0') shatter.useRealShatters=false;
    const _regBox=$('#aa_reg');
    const ch={kind:'bullet_add',unit:curUnit,blk:t.blk,belt:t.belt,
      sourceBlk:s.blk,sourceBelt:s.belt,sourceIndex:s.index,
      newId:rd('aa_id'),label:rd('aa_label'),short:rd('aa_short'),
      bulletType:rd('aa_bt'),fields,bulletCount:rd('aa_cnt'),shatter,
      // 默认勾选：同时把这条弹登记进**本车** wpcost（否则游戏里改装/弹药页选不到）
      registerWpcost: !!(_regBox && _regBox.checked)};
    const j=await post('/api/save',{changes:[ch]}); closeDlg();
    if(j.ok){
      const r=j.results[0];
      const _wr=r.wpcostRegister;
      let _msg='已挂载 '+esc(r.newId||'')+' → '+esc(r.blk||'')+'/'+esc(r.belt||'')+'　lang: '+esc((r.lang?.keys||[]).join(', '));
      if(_wr){
        if(_wr.ok!==false) _msg+='　·　'+I18N.t('ui.text.10604');
        else _msg+='　·　'+I18N.t('ui.text.10605',{t1:esc(_wr.error||'')});
      }
      toast(_msg,12000);
      await reloadAmmo();
    }
    else toast('失败：'+esc(j.results?.[0]?.error||j.error));
  };
}
