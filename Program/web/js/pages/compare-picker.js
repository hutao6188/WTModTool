import { cmpNum, cmpN, cmpCountryOfBelt, ensureCmpPool, cmpCandList, renderCmpCands, renderCmpSel, ensureCmpSlope } from '/js/pages/compare-data.js';
import { cmpAngleBar, cmpDistBar, renderCmpBody } from '/js/pages/compare-charts.js';

export /* ============================================================================
 * WT 改模工具 · 弹道对比器 · 选车/选弹/载入（从 legacy/03-app-main.js 逐字符迁出）
 *
 * 形态：**经典脚本**（非 ES module）—— 见 ARCH-CONTRACT §8.1 / F1 接口合理化。
 * 加载位置：index.html 里 legacy/03 之后、已有 pages/* 之后
 *   <script src="/js/pages/compare-picker.js?v=3.9.9"></script>
 * 归属：本文件里的符号都是显式登记在 web/js/global-api.json 的「全局 API 面」；
 *       新增/删除符号必须同步改清单，否则 tools/check_web_surface.py 会 FAIL。
 * 维护：只做逐字符搬运，**不要在这里顺手重构**；回滚 python B4-migrate.py restore compare-picker。
 * ========================================================================== */

/* 以下符号自 legacy/03-app-main.js 原样搬入（顺序与原文一致，便于 diff）。 */

/* 按 country 统计 UNITS 里的载具数（与游戏科技树国家栏一致：这是 UNITS 原始条数） */
function cmpCountryCounts(){
  const m=new Map();
  for(const u of (UNITS||[])){
    if(!u) continue;
    const raw=u.country||'';
    const cn=COUNTRY_CN[raw]||raw;
    if(!cn) continue;
    m.set(cn,(m.get(cn)||0)+1);
  }
  return m;
}

export function cmpCountryUnits(cn){
  return (UNITS||[]).filter(u=>{
    const uc=COUNTRY_CN[u.country||'']||(u.country||'');
    return uc===cn;
  });
}

export function cmpPickVehicles(cn,n){
  n=n||CMP_PICK_N;
  const list=cmpCountryUnits(cn);
  const brOf=u=>cmpNum(u.battleRating)||0;
  const byBr=(a,b)=>brOf(b)-brOf(a);
  const picks=[], seen=new Set();
  const push=u=>{ if(u&&!seen.has(u.id)){ seen.add(u.id); picks.push(u); } };
  for(const k of ('tank air ship helicopter').split(' ')){
    const cand=list.filter(u=>u.kind===k).sort(byBr)[0];
    push(cand);
    if(picks.length>=n) break;
  }
  if(picks.length<n){
    for(const u of list.slice().sort(byBr)){ if(picks.length>=n) break; push(u); }
  }
  return picks.slice(0,n);
}

export /* ① 国卡（照搬预览页 .cc）：new_rank 横幅铺满 + 左下角小国旗 + 国名 / CODE · N 台 */
function cmpCountryCardHtml(c){
  const n=(cmpCountryCounts().get(c.cn))||0;
  const on=(c.code===CMP.ccode);
  const flagSrc='/api/flag/'+encodeURIComponent(c.code);
  return '<button type="button" class="cmp-cc'+(on?' on':'')+'" data-cmp-cc="'+esc(c.code)+'"'+
    ' aria-pressed="'+(on?'true':'false')+'" title="'+esc(c.cn+' · '+n+' 台')+'"'+
    ' aria-label="'+esc(c.cn+'，'+n+' 台载具'+(on?'，当前选中':''))+'"'+ '>'+
    '<img class="cmp-ccbg" src="'+flagSrc+'?kind=bg" alt="" loading="lazy"'+
      ' onerror="if(!this.dataset.f){this.dataset.f=1;this.src=\''+flagSrc+'\'}else{this.style.display=\'none\'}">'+
    '<span class="cmp-ccov">'+
      '<img class="cmp-ccflag" src="'+flagSrc+'" alt="'+esc(c.en)+'" loading="lazy"'+
        ' onerror="this.style.display=\'none\'">'+
      '<span class="cmp-cctxt"><span class="cmp-ccn">'+esc(c.cn)+'</span>'+
      '<span class="cmp-cce">'+esc(c.en)+' · '+n+' 台</span></span>'+
    '</span></button>';
}

export /* ② 下半：照搬预览页 section.country（大旗 + 国名 + 原始路径 + N 台载具 + 一排 5 张载具卡） */
function cmpCountrySectionHtml(c){
  const n=(cmpCountryCounts().get(c.cn))||0;
  const picks=cmpPickVehicles(c.cn,CMP_PICK_N);
  const cards=picks.map(u=>{
    const brOf=cmpNum(u.battleRating)||0;
    const meta=[CMP_BRANCH_CN[u.kind]||'', CMP_KIND_CN[u.kind]||u.kind||'', u.cls||'',
      (cmpNum(u.rank)!=null?'R'+cmpN(u.rank,0):''),
      (brOf?'BR '+cmpN(brOf,1):'')].filter(Boolean).join(' · ');
    return '<figure class="cmp-vcard" data-cmp-vp="'+esc(u.id)+'" role="button" tabindex="0"'+
      ' title="'+esc((u.name||u.id)+'（点它进入第 3 步：看它的弹药）')+'">'+
      '<img src="/api/unitimg/'+encodeURIComponent(u.kind||'tank')+'/'+encodeURIComponent(u.id)+
        '" alt="'+esc(u.id)+'" width="256" height="128" loading="lazy"'+
        ' onerror="this.style.visibility=\'hidden\'">'+
      '<figcaption><b>'+esc(u.name||u.id)+'</b>'+
      '<span class="meta">'+esc(meta)+' </span>'+
      '<code>'+esc(u.id)+'</code></figcaption></figure>';
  }).join('');
  return '<section class="cmp-country" id="cmp-sec-'+esc(c.code)+'" data-cmp-sec="'+esc(c.code)+'">'+
    '<div class="cmp-chead">'+
      '<button type="button" class="cmp-cflag-btn" data-cmp-tree="'+esc(c.code)+'"'+
        ' title="'+esc(c.cn+'：打开科技树选车')+'">'+
        '<img class="cmp-cflag" src="/api/flag/'+encodeURIComponent(c.code)+'" alt="'+esc(c.en)+'" loading="lazy"'+
        ' onerror="this.style.visibility=\'hidden\'"></button>'+
      '<div class="cmp-cname"><h2>'+esc(c.cn)+' <small>'+esc(c.en)+'</small></h2>'+
        '<code>country_'+esc(c.code)+' · images/flags/unit_tooltip/country_'+esc(c.code)+'.avif</code></div>'+
      '<div class="cmp-cmeta">'+n+' 台载具'+
        '<button type="button" class="sm" data-cmp-all="'+esc(c.code)+'" title="打开该国的载具科技树">科技树 →</button>'+
      '</div>'+
    '</div>'+
    '<div class="cmp-cards">'+cards+'</div>'+
  '</section>';
}

export /* 点国卡 / 下半大国旗：切到「载具」模式 + 把国家设成该卡的国家 + 显示现有科技树。
 * 复用现成链路：FILTER.country / buildFilters() / loadLayouts() / renderUnits() / showTree()。
 * 这时 CMP_TREE_PICK=true，树里点任意车 → cmpTakeTreeUnit() 把 unit 带回对比器第 3 步。 */
function cmpPrepareTreePick(code){
  const hit=CMP_COUNTRIES.find(x=>x.code===code);
  if(!hit) return null;
  CMP.ccode=hit.code; CMP.ccn=hit.cn;
  CMP.step='country';
  CMP_TREE_PICK=true;                                    // 标记：点车要回对比器，不进载具详情
  FILTER.country=hit.cn; FILTER.kind='tank'; FILTER.water='全部'; FILTER.q='';
  return hit;
}

export /* 科技树页左上角「← 返回对比器」浮动条 */
function cmpTreeBar(show){
  const old=$('#cmp_tree_bar');
  if(!show){ try{ if(old&&old.remove) old.remove(); }catch(e){} return; }
  if(old) return;
  const bar=document.createElement('div');
  bar.id='cmp_tree_bar';
  bar.className='cmp-tree-bar';
  bar.innerHTML='<span>正在从科技树选车（点一辆车 → 弹药对比）</span>'+
    '<button type="button" class="sm" id="cmp_tree_back">← 返回对比器</button>';
  document.body.appendChild(bar);
  const back=bar.querySelector('#cmp_tree_back');
  if(back) back.onclick=()=>{
    CMP_TREE_PICK=false; bar.remove();
    mode='ammo'; MOD_ONLY=false; setView('ammo');
    ['modeVehicle','modeMod','modeAmmo'].forEach((id,i)=>{
      const e=document.getElementById(id); if(e) e.setAttribute('aria-selected', String(i===2));
    });
    if(typeof syncRail==='function') syncRail();
    renderAmmoCompare();
  };
}

export /* 在科技树里高亮 + 滚动到某台车；该车被折叠进编组时，退而高亮它所在的编组卡 */
function cmpFocusTreeUnit(uid){
  const box=$('#unitlist'); if(!box||!uid) return false;
  let el=box.querySelector('[data-u="'+cssq(uid)+'"]');
  if(!el){
    for(const card of box.querySelectorAll('[data-grp]')){
      if(cmpGroupHasUnit(card.dataset.grp, uid)){ el=card; break; }
    }
  }
  if(!el) return false;
  el.classList.add('cmp-focus');
  try{ el.scrollIntoView({block:'center',behavior:'auto'}); }catch(e){ try{el.scrollIntoView()}catch(_){} }
  setTimeout(()=>el.classList.remove('cmp-focus'),5000);
  return true;
}

export function cmpGroupHasUnit(gid, uid){
  for(const ck in LAYOUTS){
    for(const cell of (LAYOUTS[ck].cells||[])){
      if(cell.id!==gid) continue;
      return (cell.children||[]).some(k=>k.id===uid);
    }
  }
  return false;
}

export /* 「← 返回弹药列表」：**留在对比器里**，切到「按弹药查」的全库列表（清掉该车过滤），
   之后照常勾 2~4 发 → 确定选择；不再跳到工具的全库弹药管理页。 */
function cmpOpenAmmoLibrary(){
  CMP.unit=null; CMP.unitFilter=null; CMP.unitAll=false; CMP.q='';
  CMP.step='ammo';
  enterCmpAmmoStep();
}

export /* 第 1 步整页：上半 10 张国卡（≈1/3）+ 1px 分割线 + 下半 10 国各一段（大旗+一排载具卡）竖排，整块可滚 */
function renderCmpCountries(box){
  const cur=CMP_COUNTRIES.find(c=>c.code===CMP.ccode)||CMP_COUNTRIES[0];
  CMP.ccode=cur.code; CMP.ccn=cur.cn;
  const cards=CMP_COUNTRIES.map(cmpCountryCardHtml).join('');
  const sections=CMP_COUNTRIES.map(cmpCountrySectionHtml).join('');
  box.innerHTML='<div class="card">'+
    '<h3>弹药 / 弹道对比器 <span class="sub">第 1 步：选国家 · 纯查询</span>'+
    '<span class="tag ok">只读</span><span class="sp"></span>'+
    '<button type="button" class="sm" id="cmp_back_pick">← 返回选弹页</button>'+
    '<button type="button" class="sm" id="cmp_back">← 返回弹药列表</button></h3>'+
    '<div class="cmp-ro">本页只读：只调用查询接口（GET），<b>不会修改任何游戏数据</b>（不写 aces、不调 /api/save）。</div>'+
    '<div class="cmp-steps"><span class="on">① 选国家</span><i>›</i><span>② 选载具</span><i>›</i><span>③ 选该车弹药</span></div>'+
    '<div class="cmp-split">'+
      '<div class="cmp-split-top"><div class="cmp-ccrow">'+cards+'</div></div>'+
      '<div class="cmp-split-div"></div>'+
      '<div class="cmp-split-bot">'+sections+'</div>'+
    '</div>'+
    '<div class="cmp-note" style="margin-top:var(--sp-5)">下半是 10 国各一段（大旗 + 一排 5 张载具卡），可滚动；'+
    '点上面的国卡会高亮并平滑滚到对应那一段；点载具卡进入第 3 步看它的弹药。'+
    '国卡上的数字按 UNITS 里该国的条目数统计。</div>'+
    '<div class="cmp-bar" style="margin-top:var(--sp-5)"><span class="sp"></span>'+
    '<button type="button" class="sm" id="cmp_oldpick" title="临时入口：③ 选弹药完全接好后移除">'+
    '暂时跳到「搜索选弹」（旧界面）</button></div></div>';
  bindAmmoCompareSteps();
}

export /* 第 2 步：选车 —— 可搜索 / 可筛选 / 可排序的载具列表（点一台进第 3 步） */
function cmpVehicleList(){
  const cn=CMP.ccn;
  const terms=String(CMP.vq||'').trim().toLowerCase().split(/\s+/).filter(Boolean);
  const list=cmpCountryUnits(cn).filter(u=>{
    if(CMP.vkind&&CMP.vkind!=='all'&&u.kind!==CMP.vkind) return false;
    if(terms.length){
      const hay=((u.name||'')+' '+(u.id||'')+' '+(u.cls||'')).toLowerCase();
      if(!terms.every(t=>hay.indexOf(t)>=0)) return false;
    }
    return true;
  });
  const sort=CMP.vsort||'rank';
  const byName=(a,b)=>String(a.name||a.id).localeCompare(String(b.name||b.id),'zh');
  if(sort==='br') list.sort((a,b)=>(cmpNum(b.battleRating)||0)-(cmpNum(a.battleRating)||0) ||
    (cmpNum(b.rank)||0)-(cmpNum(a.rank)||0) || byName(a,b));
  else if(sort==='name') list.sort(byName);
  else list.sort((a,b)=>(cmpNum(b.rank)||0)-(cmpNum(a.rank)||0) ||
    (cmpNum(b.battleRating)||0)-(cmpNum(a.battleRating)||0) || byName(a,b));
  return list;
}

export function renderCmpVList(){
  const box=$('#cmp_vlist');
  if(!box) return;
  const list=cmpVehicleList();
  const total=list.length;
  const lim=Math.max(24,CMP.vlimit||48);
  const show=list.slice(0,lim);
  const one=u=>{
    const r=cmpNum(u.rank), br=cmpNum(u.battleRating);
    return '<button type="button" class="cmp-vit" data-cmp-vid="'+esc(u.id)+'" title="'+esc(u.id+'（点它进入第 3 步：看这辆车的弹药）')+'">'+
      '<span class="cmp-vit-img"><img src="/api/unitimg/'+encodeURIComponent(u.kind||'tank')+'/'+encodeURIComponent(u.id)+'"'+
      ' alt="" loading="lazy" onerror="this.style.visibility=\'hidden\'"></span>'+
      '<span class="cmp-vit-main"><span class="cmp-vit-n">'+esc(u.name||u.id)+'</span>'+
      '<span class="cmp-vit-m">'+esc(CMP_KIND_CN[u.kind]||u.kind||'')+(u.cls?' · '+esc(u.cls):'')+
      ' · R'+(r==null?'?':cmpN(r,0))+' · BR '+(br==null?'?':cmpN(br,1))+
      (u.premium?' <span class="tag mis">金币</span>':'')+'</span></span></button>';
  };
  // 科技树布局：按等级分行（R8 → R1），每行是一条科技树带
  let html='';
  if((CMP.vsort||'rank')==='rank'){
    let last=null;
    for(const u of show){
      const r=cmpNum(u.rank);
      if(r!==last){
        last=r;
        if(html) html+='</div>';
        html+='<div class="cmp-vrank"><span class="cmp-vrank-lbl">R'+(r==null?'?':cmpN(r,0))+'</span>'+
          '<span class="cmp-vrank-line"></span></div><div class="cmp-vrank-row">';
      }
      html+=one(u);
    }
    if(html) html+='</div>';
  }else{
    html='<div class="cmp-vrank-row">'+show.map(one).join('')+'</div>';
  }
  box.innerHTML=html||'<div class="cmp-note" style="padding:var(--sp-4) var(--sp-2)">没有匹配的载具（换个关键词或类型试试）</div>';
  const cnt=$('#cmp_vcnt');
  if(cnt) cnt.textContent='匹配 '+total+' 台 · 已显示 '+show.length;
  const wrap=$('#cmp_vmore_wrap');
  if(wrap){
    wrap.innerHTML=total>show.length
      ?'<button type="button" class="sm" id="cmp_vmore">显示更多（还有 '+(total-show.length)+' 台）</button>':'';
    const more=$('#cmp_vmore');
    if(more) more.onclick=()=>{ CMP.vlimit=(CMP.vlimit||48)+48; renderCmpVList(); };
  }
}

export function bindVehicleControls(){
  const q=$('#cmp_vq');
  if(q){
    q.value=CMP.vq||'';
    q.oninput=()=>{ CMP.vq=q.value; CMP.vlimit=48; renderCmpVList(); };
  }
  $$('#tabbox .cmp-vk').forEach(b=>{
    b.classList.toggle('on',(b.dataset.cmpVk||'all')===(CMP.vkind||'all'));
    b.onclick=()=>{
      CMP.vkind=b.dataset.cmpVk||'all';
      $$('#tabbox .cmp-vk').forEach(x=>x.classList.toggle('on',x===b));
      CMP.vlimit=48;
      renderCmpVList();
    };
  });
  const s=$('#cmp_vs');
  if(s){
    s.value=CMP.vsort||'rank';
    s.onchange=()=>{ CMP.vsort=s.value; CMP.vlimit=48; renderCmpVList(); };
  }
  const list=$('#cmp_vlist');
  if(list) list.onclick=e=>{
    const btn=e.target.closest('button[data-cmp-vid]');
    if(btn) pickCmpVehicle(btn.dataset.cmpVid);
  };
}

export function pickCmpVehicle(id){
  const u=(UNITS||[]).find(x=>x.id===id);
  if(!u) return;
  CMP.unit={id:u.id,name:u.name||u.id,kind:u.kind||''};
  CMP.unitFilter=null; CMP.unitAll=false;
  CMP.step='ammo';
  enterCmpAmmoStep();
}

export function renderCmpVehicles(box){
  const c=CMP_COUNTRIES.find(x=>x.code===CMP.ccode)||{code:'',cn:CMP.ccn||''};
  const counts=cmpCountryCounts();
  const n=counts.get(c.cn)||0;
  const kinds=[['all','全部'],['tank','坦克'],['air','飞机'],['helicopter','直升机'],['ship','舰船']];
  box.innerHTML='<div class="card">'+
    '<h3>弹药 / 弹道对比器 <span class="sub">科技树 · '+esc(c.cn)+' · '+n+' 台载具</span>'+
    '<span class="tag ok">只读</span><span class="sp"></span>'+
    '<button type="button" class="sm" id="cmp_back_cc">← 返回对比器</button>'+
    '<button type="button" class="sm" id="cmp_back">← 返回弹药列表</button></h3>'+
    '<div class="cmp-ro">本页只读：只调用查询接口（GET），<b>不会修改任何游戏数据</b>（不写 aces、不调 /api/save）。</div>'+
    '<div class="cmp-steps"><span>① 选国家</span><i>›</i><span class="on">② 科技树选车</span><i>›</i><span>③ 选该车弹药</span></div>'+
    '<div class="cmp-vctl">'+
      '<input type="text" id="cmp_vq" placeholder="搜索载具名 / ID（可空格多词）…">'+
      '<span class="cmp-vkinds">'+kinds.map(k=>
        '<button type="button" class="chip" data-cmp-vk="'+k[0]+'">'+k[1]+'</button>').join('')+'</span>'+
      '<select id="cmp_vs" title="排序方式">'+
        '<option value="rank">等级 高 → 低</option>'+
        '<option value="br">BR 高 → 低</option>'+
        '<option value="name">名称 A → Z</option></select>'+
      '<span id="cmp_vcnt" style="color:var(--dim);font-size:11.5px"></span>'+
    '</div>'+
    '<div class="cmp-vlist tree" id="cmp_vlist"></div>'+
    '<div class="cmp-bar"><span id="cmp_vmore_wrap"></span><span class="sp"></span>'+
    '<button type="button" class="sm" id="cmp_oldpick">暂时跳到「搜索选弹」（旧界面）</button></div></div>';
  bindAmmoCompareSteps();
  bindVehicleControls();
  renderCmpVList();
}

export /* 第 3 步：把该车的弹药从全局弹药库里挑出来（只读 /api/ammo/<unit>）
 *
 * 三道保险（修复「所有陆战载具都不过滤、出现空对空导弹」）：
 *  1) 全局弹药库 /api/ammo-library 可能整个 500（游戏 WarThunderOffline 正在跑，
 *     独占 client/aces.vromfs.bin，服务端重建弹药库时 PermissionError）——
 *     这时 CMP_POOL 里只有挂载目录（/api/ammo-catalog 还活着），一辆坦克一发炮弹都匹配不上，
 *     旧代码 `if(!hit) return` 直接「不过滤」→ 列表退化成全库挂载（AAM/反辐射都有）。现在会：
 *       · 进这一步时如果没拿到弹药库，先强制重试一次；
 *       · 匹配为 0 或弹药库缺失时，**直接拿该车自己的炮文件造候选**（/api/ammo/<unit> 走内存里的
 *         归档包，游戏占用文件也不影响），口径/初速/质量/装药全来自该车，不会退化成全库。
 *  2) 命中判定：blk|belt|index 精确命中 **或**「弹名 + 口径」同型弹（库按弹种+弹名去重，只保留首个来源炮）。
 *  3) 不按「存档已解锁」硬筛（registered 只是本地存档解锁状态），只给未解锁弹打标提示。
 */
async function cmpLoadUnitAmmoFilter(){
  CMP.unitFilter=null; CMP.unitAll=false;
  const u=CMP.unit;
  if(!u||!u.id) return;
  let j=null;
  try{ j=await api('/api/ammo/'+encodeURIComponent(u.id)); }catch(e){ j=null; }
  if(!j||j.error) return;
  const keys=new Set(), blks=new Set(), shells=new Set(), stated=new Map();  // stated: 弹名|口径 → 'ok'/'locked'
  const beltLocked=new Map();                                                // blk|belt|index → 未解锁?
  const unitShells=[];                                                       // 该车自己的每一发弹（兜底造候选用）
  const shellKey=(nm,cal)=>{
    const n=String(nm||'').trim().toLowerCase();
    const c=cmpNum(cal);
    return n? n+'|'+(c==null?'':Math.round(c*1000)) : '';
  };
  /* 坦克只列「主炮」弹药（stats.cannon>0）：同轴/车体机枪（7.92mm AP ball 等）不是游戏里
     可选的弹种；而且它们很多没有 bulletName（只有 bulletType），按「弹名+口径」兜底会把
     全库所有同口径同类型弹（7.62/7.92mm 各家 AP）都算进来 —— 玩家看到的「三号 L 怎么这么
     多穿甲弹」就是这个原因。飞机/直升机保留机枪弹（对比机枪弹道有意义）。
     没有主炮的单位（纯机枪车、导弹车等）退回原来的全武器列表。 */
  const allW=(j.weapons||[]);
  const cannonW=allW.filter(w=>Number((w.stats||{}).cannon)>0);
  const isTank=String((CMP.unit&&CMP.unit.kind)||'').toLowerCase()==='tank';
  const useW=(isTank&&cannonW.length)?cannonW:allW;
  for(const w of useW){
    const blkRaw=String(w.path||w.blk||'');      // 用 path（小写、服务端已解析）→ /api/ammo-detail 能读
    const b=blkRaw.toLowerCase();
    if(b) blks.add(b);
    for(const belt of (w.belts||[])){
      const bid=(belt.id==null?'<default>':belt.id);
      const unlocked=(belt.registered===true || belt.id==null || String(belt.id)==='<default>');
      for(const bullet of (belt.bullets||[])){
        const k=b+'|'+bid+'|'+(bullet.i==null?0:bullet.i);
        keys.add(k);
        beltLocked.set(k, unlocked?'ok':'locked');
        // 只有「真实弹名」才参与「弹名+口径」兜底匹配；没有 bulletName 的（如机枪弹）
        // 只用精确 blk|belt|index 命中，避免按 bulletType 误拉全库同型弹。
        const sk=bullet.bulletName ? shellKey(bullet.bulletName, bullet.caliber) : '';
        if(sk){
          shells.add(sk);
          if(stated.get(sk)!=='ok') stated.set(sk, unlocked?'ok':'locked');
        }
        unitShells.push({
          blk:blkRaw, blkLow:b, belt:bid, index:(bullet.i==null?0:bullet.i),
          name:String(bullet.bulletName||bullet.bulletType||''), bulletType:String(bullet.bulletType||''),
          caliber:cmpNum(bullet.caliber), mass:cmpNum(bullet.mass), speed:cmpNum(bullet.speed),
          explosiveMass:cmpNum(bullet.explosiveMass), locked:!unlocked});
      }
    }
  }
  // 挂架/挂载里的武器 blk（递归找 blk / path）
  const walkB=o=>{
    if(!o||typeof o!=='object') return;
    if(Array.isArray(o)){ for(const x of o) walkB(x); return; }
    for(const k in o){
      const v=o[k];
      if((k==='blk'||k==='path') && typeof v==='string' && v.toLowerCase().endsWith('.blk')){
        blks.add(v.toLowerCase());
      }else if(v&&typeof v==='object'){
        walkB(v);
      }
    }
  };
  try{ walkB(j.hardpoints); }catch(e){}

  const hit=new Set(), lock=new Set();
  for(const e of CMP_POOL){
    let ok=false, byShell='', kk='';
    if(e.type==='shell'){
      kk=String(e.blk||'').toLowerCase()+'|'+e.belt+'|'+e.index;
      ok=keys.has(kk);
      if(!ok){
        byShell=shellKey(e.name,e.caliber);
        ok=!!byShell&&shells.has(byShell);
      }
      if(ok){
        const lk=(ok && keys.has(kk)) ? beltLocked.get(kk) : stated.get(byShell||'');
        if(lk==='locked') lock.add(e.key);
      }
    }else{
      ok=blks.has(String(e.blk||'').toLowerCase());
    }
    if(ok) hit.add(e.key);
  }

  /* ★ 本车弹药全量补进候选池（P1-5：不只「命中为空」时补）：
   *   弹药库按 (弹种,弹名,口径) 去重、只保留首个来源炮文件，本车这发弹可能挂在别的炮上
   *   → 池里没有 → 老逻辑直接漏掉。这里总是把「本车炮文件里的每一发弹」确保在池里。 */
  let synth=0;
  if(unitShells.length){
    const inPool=new Set();
    for(const e of CMP_POOL){ if(e.type==='shell') inPool.add(String(e.blk||'').toLowerCase()+'|'+e.belt+'|'+e.index); }
    const dedupe=new Set();
    for(const s of unitShells){
      const kk=s.blkLow+'|'+s.belt+'|'+s.index;
      const key='sh:'+s.blk+'|'+s.belt+'|'+s.index;
      if(inPool.has(kk)){ hit.add(key); if(s.locked) lock.add(key); continue; }
      const ck=s.caliber==null?'':Math.round(s.caliber*1000);
      const dk=String(s.name).toLowerCase()+'|'+ck+'|'+s.bulletType;
      if(dedupe.has(dk)) continue;     // 同一发弹（多弹链/多弹位）只出一条
      dedupe.add(dk);
      CMP_POOL.push({key, type:'shell', name:s.name, label:wname(s.name,s.name),
        bulletType:s.bulletType, subId:'', subCn:'', groupCn:'',
        country: cmpCountryOfBelt(s.belt)||(u.country||''), blk:s.blk, belt:s.belt, index:s.index,
        mass:s.mass, caliber:s.caliber, speed:s.speed, explosiveMass:s.explosiveMass});
      hit.add(key);
      if(s.locked) lock.add(key);
      synth++;
    }
  }
  if(!hit.size){
    /* P1-5：本车炮文件里连一发弹都读不到（纯导弹/挂架载具等）→ 过滤确实无法生效。
     * 不再「静默放行」：留一条可见说明，前端列表页会提示「本车无炮弹数据，已关闭过滤」。 */
    CMP.unitFilter={keys,shells,blks,hit:null,lock,count:0,synth:0,
                    libDown:!CMP_LIB, libErr:CMP_LIB_ERR, libReason:CMP_LIB_REASON,
                    note:'本车没有炮弹数据（只有挂架/导弹），已关闭弹药过滤'};
    return;
  }
  CMP.unitFilter={keys,shells,blks,hit,lock,count:hit.size,synth,
                  libDown:!CMP_LIB, libErr:CMP_LIB_ERR, libReason:CMP_LIB_REASON};
}

export async function enterCmpAmmoStep(){
  CMP.step='ammo';
  const box=$('#tabbox');
  const un=CMP.unit;
  box.innerHTML='<div class="card"><h3>弹药 / 弹道对比器 <span class="sub">第 3 步：选弹药'+
    (un?' · '+esc(un.name):'')+'</span></h3>'+
    '<div class="cmp-ro">本页只读：只调用查询接口（GET），<b>不会修改任何游戏数据</b>（不写 aces、不调 /api/save）。</div>'+
    '<div style="color:var(--dim);font-size:12.5px">正在同步数据中…（首次需解析游戏数据，之后秒开）</div></div>';
  await ensureCmpPool(!CMP_LIB);      // 上次没拿到弹药库（接口 500）→ 进这一步强制重试一次
  await cmpLoadUnitAmmoFilter();
  renderCmpAmmoPicker();
}

export function renderAmmoCompare(){
  const box=$('#tabbox');
  if(CMP.step==='pick') return renderCmpPickPage(box);
  if(CMP.step==='vehicle') return renderCmpVehicles(box);
  if(CMP.step==='ammo') return renderCmpAmmoPicker();
  renderCmpCountries(box);
}

export /* 主界面「选弹页」：已选弹药列表（图标 + 名称 + 弹种，可删）+ 现有全部对比内容；
 * 「选国家 / 添加弹药」→ 国家卡 → 科技树选车 → 该车弹药列表（勾 2~4 发）→「确定选择」回这里。
 * CMP.sel 是全局状态，所以跨载具 / 跨系追加、删除都不丢，对比实时重画。 */
function renderCmpPickPage(box){
  box=box||$('#tabbox');
  box.innerHTML='<div class="card">'+
    '<h3>弹药 / 弹道对比器 <span class="sub">选弹药 · 已选 '+CMP.sel.length+'/'+CMP_MAX+'</span>'+
    '<span class="tag ok">只读</span><span class="sp"></span>'+
    '<button type="button" class="sm" id="cmp_gotree" title="国家卡 → 科技树选车 → 勾选弹药 → 确定选择">＋ 选国家 / 添加弹药</button>'+
    '<button type="button" class="sm" id="cmp_back">← 返回弹药列表</button></h3>'+
    '<div class="cmp-ro">本页只读：只调用查询接口（GET），<b>不会修改任何游戏数据</b>（不写 aces、不调 /api/save）。</div>'+
    '<div class="cmp-note" style="margin:0 0 var(--sp-4)">点「<b>＋ 选国家 / 添加弹药</b>」→ 国家卡 → 科技树选车 → 在该车弹药列表里勾选 2~4 发 →「<b>确定选择</b>」回到这里；'+
    '已选弹药会<b>追加保留</b>（跨载具 / 跨系都行），下面的对比随选随更新。'+
    (CMP.sel.length?'':' 现在还没选弹药。')+'</div>'+
    '<div class="cmp-sel" id="cmp_sel"></div>'+
    '<div class="cmp-sticky" id="cmp_sticky">'+cmpDistBar()+cmpAngleBar()+'</div>'+
    '<div id="cmp_body"></div></div>';
  bindAmmoCompare();
  const g=$('#cmp_gotree');
  if(g) g.onclick=()=>{ CMP.step='country'; renderAmmoCompare(); };
  renderCmpSel();
  renderCmpBody();
  ensureCmpPool().then(()=>{ renderCmpSel(); renderCmpBody(); }).catch(()=>{});
  ensureCmpSlope().then(()=>renderCmpBody()).catch(()=>{});
}

export function renderCmpAmmoPicker(){
  const box=$('#tabbox');
  const un=CMP.unit;
  const empty=CMP_POOL.length?''
    :'<div style="margin:0 0 var(--sp-5);color:var(--bad);font-size:12px">全局弹药库没读到（<code>/api/ammo-library</code> 失败或为空），候选列表会是空的；稍后重试，或先看右上角服务状态。</div>';
  // 弹药库整条接口不可用（典型原因：游戏客户端正在跑，独占 client/aces.vromfs.bin）
  // 服务端已降级为「200 + 说明」；这里明确告知已切到「只读该车炮文件」
  const libDown=!!(CMP.unitFilter&&CMP.unitFilter.libDown);
  const libMsg=String((CMP.unitFilter&&CMP.unitFilter.libErr)||CMP_LIB_ERR||'');
  const isGameRunning=(CMP.unitFilter&&CMP.unitFilter.libReason==='game_running')||
                      CMP_LIB_REASON==='game_running'||/游戏运行中/.test(libMsg);
  const libWarn=!libDown?''
    :'<div style="margin:0 0 var(--sp-5);color:var(--bad);font-size:12px">⚠ '+
      (isGameRunning?'<b>游戏运行中，弹药库暂不可用</b>（关闭游戏后刷新即恢复）'
                   :'全局弹药库 <code>/api/ammo-library</code> 暂不可用')+
      (!isGameRunning&&libMsg?('：'+esc(libMsg).slice(0,120)):'')+
      '。已改为<b>直接读该车的炮文件</b>：下面只列这台车档案里的真实弹药'+
      '（口径 / 初速 / 质量 / 装药都来自该车），不会被全库的其他弹药污染。</div>';
  const staleWarn=(CMP_LIB_STALE&&!libDown)
    ?'<div style="margin:0 0 var(--sp-5);color:var(--warn,#b45309);font-size:12px">⚠ 弹药库接口刚才不可用，当前用的是<b>上次成功读取的缓存</b>（可能与当前版本略有差异）；关掉游戏后刷新即可重建。</div>'
    :'';
  // P1-5：本车没有炮弹数据时过滤无法生效 → 明确告知，不再静默放行（用户不会以为自己选错了车）
  const noShellWarn=(CMP.unitFilter&&CMP.unitFilter.hit==null)
    ?'<div style="margin:0 0 var(--sp-5);color:var(--warn,#b45309);font-size:12px">⚠ '+
      esc(CMP.unitFilter.note||'本车没有炮弹数据，已关闭过滤')+
      '：下面列的是全库弹药（含其他载具的炮弹/挂载），请按名称自行核对。</div>'
    :'';
  const unitTag=un?'<span class="tag ok" title="当前选中的载具">载具：'+esc(un.name)+'</span>':'';
  // 切换按钮上的「N 发」用当前实际列表（去重后），别用 hit 键数（会把同一发弹的多条弹链/弹位算多次）
  const unitAmmoCnt=(un&&CMP.unitFilter)?cmpCandList().length:0;
  const unitToggle=(un&&CMP.unitFilter)
    ?'<button type="button" class="sm" id="cmp_uvtoggle" title="切换：只看该车弹药 / 全部弹药">'+
      (CMP.unitAll?'只看该车弹药（'+unitAmmoCnt+' 发）':'显示全部弹药')+'</button>':'';
  box.innerHTML='<div class="card">'+
    '<h3>弹药 / 弹道对比器 <span class="sub">第 3 步：选弹药'+(un?'':' · 全库（按弹药查）')+'（勾选 2~4 发 → 确定选择）</span>'+unitTag+
    '<span class="tag ok">只读</span><span class="sp"></span>'+unitToggle+
    '<button type="button" class="sm" id="cmp_pickdone">确定选择（'+CMP.sel.length+' 发）→</button>'+
    '<button type="button" class="sm" id="cmp_back_cc" title="'+
      (un?'回到科技树，并高亮刚才那台车':'回到第 1 步选国家')+'">'+(un?'← 返回载具':'← 返回国家')+'</button>'+
    '<button type="button" class="sm" id="cmp_back" title="切到全库弹药列表（按弹药查），留在对比器里">← 返回弹药列表</button></h3>'+
    '<div class="cmp-ro">本页只读：只调用查询接口（GET），<b>不会修改任何游戏数据</b>（不写 aces、不调 /api/save）。</div>'+
    empty+libWarn+staleWarn+noShellWarn+
    '<div class="cmp-bar"><input type="text" id="cmp_q" placeholder="搜索：名称 / 弹种 / 国别 / 出处（炮文件名），空格可多词" value="'+esc(CMP.q)+'">'+
    '<span id="cmp_cnt" style="color:var(--dim);font-size:11.5px"></span><span class="sp"></span>'+
    '<span style="color:var(--dim);font-size:12px" id="cmp_selcnt">已选 '+CMP.sel.length+'/'+CMP_MAX+'</span></div>'+
    '<div class="cmp-cand" id="cmp_cand"></div>'+
    '<div class="cmp-sel" id="cmp_sel"></div></div>';
  bindAmmoCompare();
  const backCc=$('#cmp_back_cc');
  if(backCc) backCc.onclick=()=>{
    if(un&&un.id){ cmpBackToVehicleTree(); return; }   // 回真正的科技树 + 高亮这台车
    CMP.step='country'; renderAmmoCompare();            // 没载具上下文 → 回第 1 步
  };
  // 「← 返回弹药列表」在这里 = 对比器内的「按弹药查」全库列表（不离开对比器）
  const backList=$('#cmp_back');
  if(backList) backList.onclick=()=>cmpOpenAmmoLibrary();
  const uvt=$('#cmp_uvtoggle');
  if(uvt) uvt.onclick=()=>{ CMP.unitAll=!CMP.unitAll; renderCmpAmmoPicker(); };
  const done=$('#cmp_pickdone');
  if(done) done.onclick=()=>{
    if(CMP.sel.length<2){ toast('至少勾选 2 发弹药再确定'); return; }
    CMP.step='pick'; renderAmmoCompare();
  };
  renderCmpCands();
  renderCmpSel();
}


/* ===== 过渡期：window 别名（inline onclick / legacy 经典脚本按全局名调用）===== */
window.cmpCountryCounts = cmpCountryCounts;
window.cmpCountryUnits = cmpCountryUnits;
window.cmpPickVehicles = cmpPickVehicles;
window.cmpCountryCardHtml = cmpCountryCardHtml;
window.cmpCountrySectionHtml = cmpCountrySectionHtml;
window.cmpPrepareTreePick = cmpPrepareTreePick;
window.cmpTreeBar = cmpTreeBar;
window.cmpFocusTreeUnit = cmpFocusTreeUnit;
window.cmpGroupHasUnit = cmpGroupHasUnit;
window.cmpOpenAmmoLibrary = cmpOpenAmmoLibrary;
window.renderCmpCountries = renderCmpCountries;
window.cmpVehicleList = cmpVehicleList;
window.renderCmpVList = renderCmpVList;
window.bindVehicleControls = bindVehicleControls;
window.pickCmpVehicle = pickCmpVehicle;
window.renderCmpVehicles = renderCmpVehicles;
window.cmpLoadUnitAmmoFilter = cmpLoadUnitAmmoFilter;
window.enterCmpAmmoStep = enterCmpAmmoStep;
window.renderAmmoCompare = renderAmmoCompare;
window.renderCmpPickPage = renderCmpPickPage;
window.renderCmpAmmoPicker = renderCmpAmmoPicker;
