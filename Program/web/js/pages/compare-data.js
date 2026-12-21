import { renderCmpBody } from '/js/pages/compare-charts.js';

export /* ============================================================================
 * WT 改模工具 · 弹道对比器 · 数据与选择（从 legacy/03-app-main.js 逐字符迁出）
 *
 * 形态：**经典脚本**（非 ES module）—— 见 ARCH-CONTRACT §8.1 / F1 接口合理化。
 * 加载位置：index.html 里 legacy/03 之后、已有 pages/* 之后
 *   <script src="/js/pages/compare-data.js?v=3.9.12"></script>
 * 归属：本文件里的符号都是显式登记在 web/js/global-api.json 的「全局 API 面」；
 *       新增/删除符号必须同步改清单，否则 tools/check_web_surface.py 会 FAIL。
 * 维护：只做逐字符搬运，**不要在这里顺手重构**；回滚 python B4-migrate.py restore compare-data。
 * ========================================================================== */

/* 以下符号自 legacy/03-app-main.js 原样搬入（顺序与原文一致，便于 diff）。 */

function cmpSeriesColor(i){ return CMP_COLORS[i%CMP_COLORS.length]; }

export function cmpNum(v){ if(v===null||v===undefined||v==='') return null; const n=+v; return isFinite(n)?n:null; }

export function cmpFirstNum(list){ for(const v of (list||[])){ const n=cmpNum(v); if(n!=null) return n; } return null; }

export function cmpN(v,dp){
  const n=cmpNum(v);
  if(n==null) return '—';
  let s=n.toFixed(dp==null?2:dp);
  if(s.indexOf('.')>=0) s=s.replace(/0+$/,'').replace(/\.$/,'');
  return s;
}

export /* 弹链名里常带国别缩写（100mm_ussr_BR412D / 37mm_us_M4），据此给炮弹一个粗略国别 */
function cmpCountryOfBelt(belt){
  for(const t of String(belt||'').split('_')){
    const ab=COUNTRY_ABBR[t.toLowerCase()];
    if(ab) return CMP_COUNTRY_FULL[ab]||ab;
  }
  return '';
}

export /* 参考穿深：钢针有 lanzOdermatt* → 用工具里已有的 LO 公式（mm 估算）；
 * 普通 AP 有 demarre* → 用工具里已有的德马尔公式（相对指数）。
 * 都复用已有函数（dart.penetration 来自服务端 lo_penetration，ammoEffect 是页面原有算法）。 */
function cmpPen(rec){
  if(!rec) return null;
  const d=rec.dart||null;
  if(d&&cmpNum(d.penetration)!=null){
    return {v:cmpNum(d.penetration),src:'LO',
      tip:'钢针按 Lanz-Odermatt 估算：P = 0.99·L·1/tanh(0.283+0.0656·L/D)·√(ρ/7850)·exp(-2.47e10/(ρ·v²))（工具里已有公式，后端 server.py lo_penetration 同一份），单位 mm'};
  }
  const kin=rec.kinetic||null;
  if(kin&&kin.demarrePenetrationK!=null&&rec.mass!=null&&rec.speed!=null&&rec.caliber!=null){
    const e=ammoEffect({mass:rec.mass,speed:rec.speed,caliber:rec.caliber,kinetic:kin,explosiveMass:null});
    if(e&&cmpNum(e.pen)!=null){
      return {v:cmpNum(e.pen),src:'DEM',
        tip:'按德马尔系数估算：K × m^质量指数 × v^速度指数 ÷ d^口径指数（工具里已有的算法）。这是相对指数不是毫米，只用来比强弱'};
    }
  }
  return null;
}

export /* ---------------- 距离相关的真实数据：bullet/hitpower（命中威力按距离折减）
 * 实测 bullet 里是 [["HitPower0m",[系数,距离]], …]，例如 292 钢针 HitPower0m=[1.0,1000]、
 * HitPower10000m=[0.8,10000] → 0~1000m 系数 1.0，1000~10000m 线性降到 0.8。
 * 有些弹的同一距离出现两次（实测 100mm_br_412d: [1.0,0] 与 [0.9,0]），按距离去重取较大值。 */
function cmpHitpoints(rec){
  const byDist=new Map();
  for(const kv of ((rec&&rec.hitpower)||[])){
    const pair=(kv&&kv[1])||[];
    const c=cmpNum(pair[0]), d=cmpNum(pair[1]);
    if(c==null||d==null) continue;
    const k=String(d);
    const old=byDist.get(k);
    if(old==null||c>old) byDist.set(k,c);
  }
  return Array.from(byDist.entries()).map(e=>({d:+e[0],c:e[1]})).sort((a,b)=>a.d-b.d);
}

export /* 某距离的命中威力系数（线性插值；超出末端取末端值） */
function cmpCoefAt(rec,dist){
  const pts=cmpHitpoints(rec);
  if(!pts.length) return {coef:1,has:false};
  const d=Math.max(0,cmpNum(dist)||0);
  if(d<=pts[0].d) return {coef:pts[0].c,has:true};
  const last=pts[pts.length-1];
  if(d>=last.d) return {coef:last.c,has:true};
  for(let i=1;i<pts.length;i++){
    if(d<=pts[i].d){
      const a=pts[i-1], b=pts[i];
      const t=(d-a.d)/((b.d-a.d)||1);
      return {coef:a.c+(b.c-a.c)*t,has:true};
    }
  }
  return {coef:last.c,has:true};
}

export /* 单发弹的最大有效距离：bullet/maxDistance，没有就用 hitpower 最远档，兜底 2000m */
function cmpMaxDistOf(rec){
  const md=cmpNum(rec&&rec.maxDistance);
  const hp=cmpHitpoints(rec);
  const hd=hp.length?hp[hp.length-1].d:null;
  const v=Math.max(md==null?0:md, hd==null?0:hd, 0);
  return v>0?Math.min(v,CMP_DIST_CAP):0;
}

export /* 当前选中弹药的距离轴上限（取最远的那发，向上取整到 500m） */
function cmpDistMax(cols){
  let m=0;
  for(const r of (cols||[])) m=Math.max(m,cmpMaxDistOf(r));
  if(!(m>0)) m=2000;
  return Math.max(500,Math.min(CMP_DIST_CAP,Math.ceil(m/500)*500));
}

export /* 简化质点弹道（只用于「谁更平直」的示意，不是游戏内弹道）：
 *   阻力 a = 0.5·ρ·Cx·S·v²/m（S=πr²，钢针用 ballisticCaliber），重力 g=9.81，0° 仰角平射。
 * 返回沿距离的「相对炮线下坠（m）」。数据缺失返回 null。 */
function cmpTraj(rec,maxD){
  if(!rec) return null;
  const v0=cmpNum(rec.speed);
  const m=cmpNum(rec.mass);
  const cx=cmpNum(rec.cx);
  let cal=cmpNum(rec.caliber);
  if(rec.dart&&cmpNum(rec.dart.ballisticCaliber)!=null) cal=cmpNum(rec.dart.ballisticCaliber);
  if(!(v0>0&&m>0&&cx>0&&cal>0)) return null;
  const area=Math.PI*Math.pow(cal/2,2);
  const rho=1.225, g=9.81, dt=0.004;
  let x=0,y=0,vx=v0,vy=0,t=0;
  const pts=[{x:0,y:0}];
  const step=Math.max(10,maxD/160);
  let next=step;
  while(x<maxD&&t<45){
    const v=Math.hypot(vx,vy);
    if(!(v>1e-6)) break;
    const k=0.5*rho*cx*area*v*v/m;
    const ax=-k*(vx/v), ay=-g-k*(vy/v);
    vx+=ax*dt; vy+=ay*dt; x+=vx*dt; y+=vy*dt; t+=dt;
    if(x>=next){ pts.push({x:Math.min(x,maxD),y}); next+=step; }
  }
  if(pts.length<2) return null;   // 慢弹在 45s 内没飞到 maxD 就不再硬补点（画到实际到达处）
  return pts.map(p=>({x:p.x,y:-p.y}));   // 下坠取正数
}

export async function ensureCmpPool(force){
  if(CMP_POOL.length && !force) return;
  const jobs=[];
  if(!CMP_LIB) jobs.push(
    api('/api/ammo-library').then(j=>{
      // 服务端现在会「降级」而不是 500：{ok:false,reason,message} 或 {stale:true,...} 的完整库
      if(j && j.ok !== false && !j.error && Array.isArray(j.groups)){
        CMP_LIB=j; CMP_LIB_ERR=''; CMP_LIB_REASON=''; CMP_LIB_STALE=!!j.stale;
      }else{
        CMP_LIB_ERR=String((j&&(j.message||j.error))||'返回空数据');
        CMP_LIB_REASON=String((j&&j.reason)||'');
      }
    }).catch(e=>{
      CMP_LIB_ERR='请求失败（'+((e&&e.message)||e)+'）';
      CMP_LIB_REASON='request_failed';
    })
  );
  if(!AMMO_CAT) jobs.push(api('/api/ammo-catalog').then(j=>{ if(j&&!j.error) AMMO_CAT=j; }).catch(()=>{}));
  if(jobs.length) await Promise.all(jobs);
  const pool=[], seen=new Set();
  for(const g of ((CMP_LIB&&CMP_LIB.groups)||[])){
    for(const s of (g.subs||[])){
      for(const sh of (s.shells||[])){
        if(!sh.belt) continue;          // belt 为空 = 炸弹/火箭/鱼雷占位，交给下面的目录，避免重复
        const key='sh:'+sh.blk+'|'+sh.belt+'|'+sh.index;
        if(seen.has(key)) continue;
        seen.add(key);
        pool.push({key,type:'shell',name:sh.name,label:wname(sh.name,sh.name),
          bulletType:sh.bulletType||'',subId:s.id||'',subCn:s.cn||s.id||'',groupCn:'',
          country:cmpCountryOfBelt(sh.belt),blk:sh.blk,belt:sh.belt,index:sh.index,
          mass:cmpNum(sh.mass),caliber:cmpNum(sh.caliber),speed:cmpNum(sh.speed),
          explosiveMass:cmpNum(sh.explosiveMass)});
      }
    }
  }
  const addCountries=(countries,groupCn)=>{
    for(const c of (countries||[])){
      for(const it of (c.items||[])){
        const key='cat:'+it.blk;
        if(seen.has(key)) continue;
        seen.add(key);
        pool.push({key,type:'catalog',item:it,name:it.stem||it.name||it.blk,
          label:it.name||it.stem||it.blk,bulletType:it.bulletType||'',subCn:'',groupCn:groupCn||'',
          country:c.country||it.country||'',blk:it.blk,
          mass:cmpNum(it.mass),caliber:cmpNum(it.caliber),speed:null,
          explosiveMass:cmpNum(it.yield)});
      }
    }
  };
  const walk=groups=>{
    for(const g of (groups||[])){
      addCountries(g.countries,g.cn||g.id);
      if(g.subs&&g.subs.length) walk(g.subs);
    }
  };
  walk(AMMO_CAT&&AMMO_CAT.groups);
  pool.sort((a,b)=>{
    if(a.type!==b.type) return a.type==='shell'?-1:1;
    const ga=a.subCn||a.groupCn||'', gb=b.subCn||b.groupCn||'';
    if(ga!==gb) return String(ga).localeCompare(String(gb),'zh');
    return String(a.label).localeCompare(String(b.label),'zh');
  });
  CMP_POOL=pool;
}

export function cmpCandList(){
  const terms=(CMP.q||'').trim().toLowerCase().split(/\s+/).filter(Boolean);
  // 第 3 步若已选定载具：默认只列该车弹药（/api/ammo/<unit> 反查；拿不到或不匹配就不过滤）
  const uf=(CMP.unitFilter&&!CMP.unitAll)?CMP.unitFilter:null;
  const out=[];
  const seenId=new Set();                 // 该车弹药视图去重：同一种弹在多条弹链/多个弹位里重复出现时只出一条
  const kk=e=>String(e.blk||'').toLowerCase()+'|'+String(e.belt==null?'<default>':e.belt)+'|'+String(e.index==null?0:e.index);
  // 该车自己的炮文件精确命中优先（同一种弹可能也在别的炮文件里按弹名+口径被认领；
  // 直接选到别的炮文件会让 /api/ammo-detail 读错 blk），第二轮才放「弹名+口径」认领项。
  const passes=(uf&&uf.hit&&uf.keys)?[true,false]:[false];
  const hitTerms=e=>{
    if(!terms.length) return true;
    const hay=(e.label+' '+e.name+' '+e.bulletType+' '+e.country+' '+(e.subCn||'')+' '+
      (e.groupCn||'')+' '+(e.belt||'')+' '+(e.blk||'')).toLowerCase();
    return terms.every(t=>hay.indexOf(t)>=0);
  };
  for(const exactPass of passes){
    for(const e of CMP_POOL){
      if(uf && uf.hit && !uf.hit.has(e.key)) continue;   // 该车实际能用的弹药（含「弹名+口径」认领）
      if(uf && uf.hit && uf.keys){
        const exact=(e.type!=='catalog') && uf.keys.has(kk(e));
        if(exact!==exactPass) continue;
      }
      if(uf && uf.hit){
        const id=(e.type==='catalog') ? ('c:'+e.key)
          : ('s:'+String(e.name||'')+'|'+String(e.caliber==null?'':e.caliber)+'|'+String(e.bulletType||''));
        if(seenId.has(id)) continue;
        seenId.add(id);
      }
      if(!hitTerms(e)) continue;
      out.push(e);
      if(out.length>=80) return out;   // 只渲染前 80 条，继续输入缩小范围
    }
  }
  return out;
}

export /* 弹药图标（游戏原版 UI 图集 gameuiskin）：bulletType 精确命中，否则按弹种子类型退化为 <sub>_tank */
function cmpIcon(e){
  const bt=String((e&&e.bulletType)||'').trim();
  if(!bt) return '<span class="cmp-ai"></span>';
  const sub=String((e&&e.subId)||'').trim();
  return '<img class="cmp-ai" alt="" loading="lazy" src="/api/ammoicon/'+encodeURIComponent(bt)+
    (sub?'?sub='+encodeURIComponent(sub):'')+'"'+
    ' onerror="this.style.visibility=\'hidden\'">';
}

export function renderCmpCands(){
  const box=$('#cmp_cand');  if(!box) return;
  const list=cmpCandList();
  const full=CMP.sel.length>=CMP_MAX;
  box.innerHTML=list.map(e=>{
    const on=CMP.sel.indexOf(e.key)>=0;
    const tags=[];
    if(e.bulletType) tags.push('<span class="tag">'+esc(e.bulletType)+'</span>');
    if(e.country) tags.push('<span class="tag ok">'+esc(e.country)+'</span>');
    if(e.type==='shell'&&e.subCn) tags.push('<span class="tag">'+esc(e.subCn)+'</span>');
    if(e.type==='catalog'&&e.groupCn) tags.push('<span class="tag mis">'+esc(e.groupCn)+'</span>');
    // 口径标签：弹名（如 3BM7）容易和别的口径串台，直接标出 mm，一眼能对
    const cal=cmpNum(e.caliber);
    if(cal!=null) tags.push('<span class="tag" title="口径">'+Math.round(cal*1000)+' mm</span>');
    if(CMP.unitFilter && CMP.unitFilter.lock && CMP.unitFilter.lock.has(e.key)){
      tags.push('<span class="tag mis" title="该弹链不在本地存档已解锁的弹药改装里（可能需要在游戏里研发）">未解锁</span>');
    }
    if(e.speed!=null) tags.push('<span class="tag">'+Math.round(e.speed)+' m/s</span>');
    else if(e.mass!=null) tags.push('<span class="tag">'+cmpN(e.mass,2)+' kg</span>');
    return '<div class="cmp-pick">'+cmpIcon(e)+
      '<span class="nm" title="'+esc(e.name+' · '+(e.belt||'')+' · '+(e.blk||''))+'">'+
      esc(e.label)+'</span>'+tags.join('')+'<span class="sp"></span>'+
      '<button type="button" class="sm" data-cmp-add="'+esc(e.key)+'"'+(on||full?' disabled':'')+'>'+
      (on?'已选':'＋ 加入')+'</button></div>';
  }).join('')||'<div style="padding:var(--sp-4) var(--sp-2);color:var(--dim);font-size:12px">没有匹配的弹药</div>';
  const cnt=$('#cmp_cnt');
  if(cnt){
    const uf=(CMP.unitFilter&&!CMP.unitAll)?CMP.unitFilter:null;
    if(uf && uf.hit) cnt.textContent='该车弹药 '+list.length+' 发'+(list.length>=80?'（前 80）':'');
    else if(uf && !uf.hit) cnt.textContent='未过滤（本车无炮弹数据）· 列表 '+list.length+
      (list.length>=80?'+':'')+' 条 / 共 '+CMP_POOL.length+' 条';
    else cnt.textContent='匹配 '+list.length+(list.length>=80?'+':'')+' 条 / 共 '+CMP_POOL.length+' 条';
  }
}

export function renderCmpSel(){
  const box=$('#cmp_sel');
  if(!box) return;
  const byKey=new Map(CMP_POOL.map(e=>[e.key,e]));
  box.innerHTML=CMP.sel.map(k=>{
    const e=byKey.get(k)||{label:k};
    return '<span class="cmp-chip" title="'+esc(e.name||k)+'">'+cmpIcon(e)+
      '<span class="cmp-chip-n">'+esc(e.label)+'</span>'+
      (e.subCn?'<span class="tag">'+esc(e.subCn)+'</span>':'')+
      '<button type="button" data-cmp-del="'+esc(k)+'" title="移出对比">×</button></span>';
  }).join('')||'<span style="color:var(--dim);font-size:12px">还没选弹药（选 2~4 发）</span>';
  const cnt=$('#cmp_selcnt');
  if(cnt) cnt.textContent='已选 '+CMP.sel.length+'/'+CMP_MAX;
}

export /* 一条池条目 + 明细 → 单列数据（统一炮弹/目录两种来源的字段名） */
function cmpNormalize(entry,detail,bullet){
  const proj=(detail&&detail.projectile)?detail.projectile:null;
  const users=(detail&&detail.users)?detail.users:[];
  if(entry.type==='catalog'){
    const it=entry.item||{};
    const r=(detail&&(detail.rocket||detail.bomb||detail.torpedo))||it.rocket||it.bomb||it.torpedo||{};
    const bt=r.bulletType||it.bulletType||'';
    return {key:entry.key,label:entry.label,name:entry.name,type:'catalog',where:'目录',
      catCn:it.categoryCn||entry.groupCn||'',country:entry.country||'',
      bulletType:bt,
      speed:cmpFirstNum([r.speed,r.startSpeed,it.speed]),
      endSpeed:cmpFirstNum([r.endSpeed]),
      mass:cmpFirstNum([r.mass,it.mass]),
      caliber:cmpFirstNum([r.caliber,it.caliber]),
      cx:cmpFirstNum([r.dragCx]),cxK:cmpFirstNum([r.CxK]),
      explosiveType:r.explosiveType||it.explosiveType||'',
      explosiveMass:cmpFirstNum([r.explosiveMass,it.yield]),
      kinetic:null,dart:null,maxDistance:null,
      hitpower:(bullet&&Array.isArray(bullet.hitpower))?bullet.hitpower:[],
      proj:(proj&&bt)?(proj[bt]||null):null,users,
      blk:it.blk||entry.blk,belt:null,index:null};
  }
  const bl=bullet;
  const base={key:entry.key,label:entry.label,name:entry.name,type:'shell',where:'炮弹',
    catCn:entry.subCn||'',country:entry.country||'',bulletType:entry.bulletType||'',
    speed:entry.speed,endSpeed:null,mass:entry.mass,caliber:entry.caliber,
    cx:null,cxK:null,explosiveType:'',explosiveMass:entry.explosiveMass,kinetic:null,dart:null,
    maxDistance:null,hitpower:[],proj:null,users:[],blk:entry.blk,belt:entry.belt,index:entry.index};
  if(!bl){ base.detailError=true; return base; }
  const bt=bl.bulletType||entry.bulletType||'';
  return {key:entry.key,label:entry.label,name:entry.name,type:'shell',where:'炮弹',
    catCn:entry.subCn||'',country:entry.country||'',bulletType:bt,
    speed:cmpNum(bl.speed),endSpeed:null,mass:cmpNum(bl.mass),caliber:cmpNum(bl.caliber),
    cx:cmpNum(bl.Cx),cxK:null,explosiveType:bl.explosiveType||'',
    explosiveMass:cmpNum(bl.explosiveMass),kinetic:bl.kinetic||null,dart:bl.dart||null,
    maxDistance:cmpNum(bl.maxDistance),
    hitpower:Array.isArray(bl.hitpower)?bl.hitpower:[],
    proj:(proj&&bt)?(proj[bt]||null):null,users,
    blk:entry.blk,belt:entry.belt,index:entry.index};
}

export async function addCmpSel(key){
  if(!key||CMP.sel.indexOf(key)>=0) return;
  if(CMP.sel.length>=CMP_MAX){ toast('最多同时对比 '+CMP_MAX+' 发弹药'); return; }
  const e=CMP_POOL.find(x=>x.key===key);
  if(!e) return;
  CMP.sel.push(key);
  renderCmpSel(); renderCmpCands(); renderCmpBody();
  if(CMP.recs.has(key)) return;
  CMP.loading.add(key);
  let rec=null;
  try{
    // 只读接口：单份武器 blk 的明细（Cx / 德马尔系数 / 钢针 LO / 角度预设 / 使用者）
    const j=await api('/api/ammo-detail?blk='+encodeURIComponent(e.blk));
    if(j&&!j.error){
      if(e.type==='shell'){
        const belts=j.belts||[];
        const belt=belts.find(b=>b.id===e.belt)||belts[0]||null;
        const bl=(belt&&belt.bullets)?belt.bullets[e.index]:null;
        rec=cmpNormalize(e,j,bl);
      }else{
        rec=cmpNormalize(e,j,null);
      }
    }
  }catch(err){}
  if(!rec) rec=cmpNormalize(e,null,null);
  CMP.recs.set(key,rec);
  CMP.loading.delete(key);
  renderCmpBody();
}

export function delCmpSel(key){
  const i=CMP.sel.indexOf(key);
  if(i<0) return;
  CMP.sel.splice(i,1);
  renderCmpSel(); renderCmpCands(); renderCmpBody();
}

export /* 角度滑块拖动：只改「等效穿深」这一行 + 高亮，不重画整页（保留搜索框焦点）。
 * 距离滑块会重画整块（图表都跟距离有关），所以这里只需读已经写进 td 的 base/coef。 */
function updateCmpAngle(){
  const cells=$$('#tabbox td[data-cmp-base]');
  let max=null;
  cells.forEach(td=>{
    const base=cmpNum(td.dataset.cmpBase);
    if(base==null) return;
    const coef=td.dataset.cmpCoef!=null?cmpNum(td.dataset.cmpCoef):1;
    const rec=CMP.recs.get(td.dataset.cmpKey);
    const v=cmpPenAt(rec,base*(coef==null?1:coef),CMP.angle);
    td.dataset.cmpVal=String(v);
    td.textContent=cmpN(v,1);
    if(max==null||v>max) max=v;
  });
  const mixed=!!CMP.penMixed;   // 两发穿深来源不同（LO mm vs 德马尔指数）时不可比，不高亮
  cells.forEach(td=>{
    const v=cmpNum(td.dataset.cmpVal);
    td.classList.toggle('cmp-max',!mixed&&max!=null&&v!=null&&Math.abs(v-max)<1e-9);
  });
  const lbl=$('#cmp_angv'); if(lbl) lbl.textContent=CMP.angle+'°';
  const num=$('#cmp_angn'); if(num) num.value=String(CMP.angle);
  const row=$('#cmp_angrow');
  if(row) row.textContent='等效穿深（'+Math.round(CMP.dist)+'m · '+CMP.angle+'°）';
}

export function cmpBest(row){
  const vals=row.cells.map(c=>c.val).filter(v=>v!=null&&isFinite(v));
  if(!vals.length) return null;
  return row.better==='min'?Math.min.apply(null,vals):Math.max.apply(null,vals);
}

export function cmpRowHtml(row){
  const best=cmpBest(row);
  const lbl='<td class="fld"'+(row.labelId?' id="'+row.labelId+'"':'')+'>'+esc(row.label)+'</td>';
  const cells=row.cells.map(c=>{
    const v=c.val;
    const cls=(row.better&&v!=null&&isFinite(v)&&best!=null&&Math.abs(v-best)<1e-9)
      ?(row.better==='min'?'cmp-min':'cmp-max'):'';
    return '<td class="'+cls+'"'+(c.attr||'')+'>'+c.html+'</td>';
  }).join('');
  return '<tr>'+lbl+cells+'</tr>';
}

export function cmpNumRow(label,unit,vals,dp,better){
  return {label:unit?label+'（'+unit+'）':label,better:better||null,
    cells:(vals||[]).map(v=>{
      const n=cmpNum(v);
      return n==null?{html:'—',val:null}:{html:cmpN(n,dp),val:n};
    })};
}

export function cmpTextRow(label,list){
  return {label,cells:(list||[]).map(h=>({html:h,val:null}))};
}

export /* K 线图（纯 SVG，无第三方库）：横轴入射角 0~90°（每 10° 一组），纵轴参考穿深；
 * 每组两根柱（左=A 蓝 / 右=B 橙），更高的那根上方标 ▲。
 * 用户要求：区块**常驻**，区块里有「显示柱状对比」勾选框（默认勾上）；
 * 只有正好 2 发时才画图，其它情况在区块里给提示，不报错、不留空白。
 * 下面 cmpKlineBody() 只画图与说明，cmpKlineSection() 负责外框 + 勾选框 + 门槛提示。 */
/* 纵轴上限取「好看」的整刻度（4 等分），免得出现 0/237/475/712 这种怪刻度 */
function cmpNiceMax(v){
  const n=cmpNum(v);
  if(n==null||n<=0) return 1;
  const raw=n/4, mag=Math.pow(10,Math.floor(Math.log10(raw)));
  const mult=[1,1.5,2,2.5,3,4,5,7.5,10];
  let step=10*mag;
  for(const m of mult){
    if(raw<=m*mag){ step=m*mag; break; }
  }
  return step*4;
}

export /* 柱状对比区块（常驻）：勾选框 + 条件提示 + 图 */

/* ---------- 转正 / 斜穿：游戏 slope_effect 表 ----------
 * 表角是相对装甲表面的角度（0°=掠射、90°=垂直），着角 θ = 90° − 表角；
 * x = 弹体口径(mm) / 目标 RHA 厚度(mm)，clamp 0.5~2.5；x>=7 过穿 M=1。
 * M = 装甲厚度倍率；θ_eff = acos(1/M)；Δθ = θ−θ_eff；k = (1/M)/cosθ。 */
async function ensureCmpSlope(){
  if(CMP_SLOPE) return;
  try{
    const j=await api('/api/slope-effect');
    if(j && j.ok && j.presets) CMP_SLOPE=j;
  }catch(e){ /* 老服务没有这个接口 → 回退 cos */ }
}

export function cmpSlopePreset(rec){ return (rec&&rec.proj&&rec.proj.slopeEffectPreset)||''; }

export function cmpSlopeGroups(preset){ return (CMP_SLOPE&&CMP_SLOPE.presets)?CMP_SLOPE.presets[preset]:null; }

export function cmpSlopeM(rec,thetaDeg){
  const groups=cmpSlopeGroups(cmpSlopePreset(rec));
  if(!groups||!groups.length) return null;
  const th=Math.max(0,Math.min(90,cmpNum(thetaDeg)||0));
  const surf=90-th;
  const armor=Math.max(1,cmpNum(CMP.targetArmor)||100);
  const cal=(cmpNum(rec&&rec.caliber)||0)*1000;
  if(!(cal>0)) return null;
  let x=cal/armor;
  if(x>=7) return 1;                         // 过穿
  x=Math.max(0.5,Math.min(2.5,x));
  const at=pts=>{
    if(!pts||!pts.length) return null;
    if(surf<=pts[0][0]) return pts[0][1];
    if(surf>=pts[pts.length-1][0]) return pts[pts.length-1][1];
    for(let i=1;i<pts.length;i++){
      const a0=pts[i-1], a1=pts[i];
      if(surf<=a1[0]){
        const f=(surf-a0[0])/((a1[0]-a0[0])||1);
        return a0[1]+(a1[1]-a0[1])*f;
      }
    }
    return pts[pts.length-1][1];
  };
  if(x<=groups[0].x) return at(groups[0].points);
  if(x>=groups[groups.length-1].x) return at(groups[groups.length-1].points);
  for(let i=1;i<groups.length;i++){
    const g0=groups[i-1], g1=groups[i];
    if(x<=g1.x){
      const f=(x-g0.x)/((g1.x-g0.x)||1);
      const m0=at(g0.points), m1=at(g1.points);
      return m0+(m1-m0)*f;
    }
  }
  return at(groups[groups.length-1].points);
}

export function cmpSlopeModel(rec,thetaDeg){
  const M=cmpSlopeM(rec,thetaDeg);
  if(!(M>0)) return null;
  const th=Math.max(0,Math.min(90,cmpNum(thetaDeg)||0));
  const eff=Math.acos(Math.min(1,1/M))*180/Math.PI;
  return {M,eff,delta:th-eff,k:(1/M)/Math.max(1e-9,Math.cos(th*Math.PI/180)),
          preset:cmpSlopePreset(rec)};
}

export /* 某个记录在着角 θ 下的穿深（游戏表 M）；没有 slopeEffectPreset 时回退纯几何 cos */
function cmpPenAt(rec,basePen,thetaDeg){
  const m=cmpSlopeModel(rec,thetaDeg);
  if(m&&m.M>0) return basePen/m.M;
  return basePen*Math.cos((cmpNum(thetaDeg)||0)*Math.PI/180);
}

export /* ④ 穿深曲面：热力图（默认）/ 3D 线框（同一组数的等距投影） */
function cmpHeatColor(t){
  t=Math.max(0,Math.min(1,t));
  const stops=[[219,234,254],[250,204,21],[185,28,28]];
  let a,b,f;
  if(t<=0.5){ a=stops[0]; b=stops[1]; f=t/0.5; }
  else { a=stops[1]; b=stops[2]; f=(t-0.5)/0.5; }
  const c=a.map((v,i)=>Math.round(v+(b[i]-v)*f));
  return 'rgb('+c.join(',')+')';
}

export function cmpHeatText(t){ return t>0.62?'var(--viz-white)':'#1b1b1b'; }

export function cmpHeatmap(rec,dmax,scaleMax,amax){
  const p0=cmpPen(rec);
  if(!p0) return '<div class="cmp-hm-na">这发没有可算的穿深，跳过曲面</div>';
  amax=cmpNum(amax); if(!(amax>0)) amax=90;
  const angs=[];
  for(let a=0;a<amax-1e-9;a+=10) angs.push(Math.round(a));
  angs.push(Math.round(amax));
  const rows=6, cw=32, ch=22, ml=54, mt=18, mb=26, mr=8;
  const W=ml+angs.length*cw+mr, H=mt+rows*ch+mb;
  let g='';
  for(let j=0;j<rows;j++){
    const d=dmax*j/(rows-1);
    const coef=cmpCoefAt(rec,d).coef;
    const y=mt+j*ch;
    g+='<text x="'+(ml-6)+'" y="'+(y+ch/2+3)+'" text-anchor="end" font-size="8.5" fill="currentColor" fill-opacity=".7">'+
      Math.round(d)+'m</text>';
    angs.forEach((a,i)=>{
      const v=cmpPenAt(rec,p0.v*coef,a);
      const t=scaleMax>0?v/scaleMax:0;
      const x=ml+i*cw;
      g+='<rect x="'+x.toFixed(1)+'" y="'+y.toFixed(1)+'" width="'+cw+'" height="'+ch+
        '" fill="'+cmpHeatColor(t)+'" stroke="currentColor" stroke-opacity=".08"/>';
      g+='<text x="'+(x+cw/2).toFixed(1)+'" y="'+(y+ch/2+3)+'" text-anchor="middle" font-size="7.5" fill="'+
        cmpHeatText(t)+'">'+cmpN(v,0)+'</text>';
    });
  }
  angs.forEach((a,i)=>{
    g+='<text x="'+(ml+i*cw+cw/2).toFixed(1)+'" y="'+(mt+rows*ch+11)+
      '" text-anchor="middle" font-size="8.5" fill="currentColor" fill-opacity=".7">'+a+'°</text>';
  });
  const cym=(mt+rows*ch/2).toFixed(1);
  g+='<text x="12" y="'+cym+'" text-anchor="middle" font-size="9.5" fill="currentColor" fill-opacity=".75"'+
    ' transform="rotate(-90 12 '+cym+')">距离（上 0m → 下 '+Math.round(dmax)+'m）</text>';
  g+='<text x="'+(ml+angs.length*cw/2).toFixed(1)+'" y="'+(H-3)+
    '" text-anchor="middle" font-size="9.5" fill="currentColor" fill-opacity=".75">入射角 →</text>';
  // 当前「距离 / 角度」所在格子描红（拖滑块时能看到位置跟着变）
  const hj=Math.max(0,Math.min(rows-1,Math.round((CMP.dist||0)/dmax*(rows-1))));
  let hi=0;
  angs.forEach((a,i)=>{ if(Math.abs(a-(CMP.angle||0))<Math.abs(angs[hi]-(CMP.angle||0))) hi=i; });
  g+='<rect x="'+(ml+hi*cw).toFixed(1)+'" y="'+(mt+hj*ch).toFixed(1)+'" width="'+cw+'" height="'+ch+
    '" fill="none" stroke="var(--viz-red)" stroke-width="1.8" stroke-dasharray="3 2"/>';
  return '<svg viewBox="0 0 '+W+' '+H+'" role="img" aria-label="角度×距离穿深热力图">'+g+'</svg>';
}

export function cmp3dGeom(opts){
  opts=opts||{};
  const big=!!opts.big;
  const W=opts.w||(big?980:392), H=opts.h||(big?620:262);
  const ml=big?64:46, mr=big?26:16, mt=big?26:20, mb=big?40:28;
  const n=Math.max(5,Math.min(30,parseInt(CMP.gridN||13,10)||13));
  const na=n, nd=Math.max(4,Math.round(n*0.75));
  const pw=W-ml-mr, ph=H-mt-mb;
  const dx=pw*0.58/(na-1);
  const djx0=pw*0.30/(nd-1), djy0=ph*0.34/(nd-1);
  const R=Math.hypot(djx0,djy0);
  const az=(CMP.yaw3d!=null)?CMP.yaw3d:Math.atan2(djy0,djx0);
  const dcx=R*Math.cos(az), dcy=R*Math.sin(az);
  return {W,H,ml,mr,mt,mb,na,nd,pw,ph,dx,az,dcx,dcy,big};
}

export function cmp3dAttrs(g,dmax,scaleMax,amax){
  return 'data-na="'+g.na+'" data-nd="'+g.nd+'" data-yaw="'+g.az+'" data-w="'+g.W+'" data-h="'+g.H+
    '" data-ml="'+g.ml+'" data-mr="'+g.mr+'" data-mt="'+g.mt+'" data-mb="'+g.mb+
    '" data-dmax="'+dmax+'" data-smax="'+scaleMax+'" data-amax="'+amax+'"';
}

export /* 3D 图「放大」独立大窗口（不是页面内缩放）：渲染一张大尺寸同类型 3D 图 */
function cmpSurfCtx(){
  const cols=CMP.sel.map(k=>CMP.recs.get(k)).filter(Boolean);
  let scaleMax=0;
  for(const r of cols){ const p=cmpPen(r); if(p) scaleMax=Math.max(scaleMax,p.v); }
  if(!(scaleMax>0)) return null;
  const dmax=cmpDistMax(cols);
  const dax0=cmpNum(CMP.surfD), aax0=cmpNum(CMP.surfA);
  return {cols,dmax,
    dax:(dax0>0)?Math.min(CMP_DIST_CAP,Math.max(100,dax0)):dmax,
    aax:(aax0>=10)?Math.min(90,aax0):90,scaleMax};
}


/* ===== 过渡期：window 别名（inline onclick / legacy 经典脚本按全局名调用）===== */
window.cmpSeriesColor = cmpSeriesColor;
window.cmpNum = cmpNum;
window.cmpFirstNum = cmpFirstNum;
window.cmpN = cmpN;
window.cmpCountryOfBelt = cmpCountryOfBelt;
window.cmpPen = cmpPen;
window.cmpHitpoints = cmpHitpoints;
window.cmpCoefAt = cmpCoefAt;
window.cmpMaxDistOf = cmpMaxDistOf;
window.cmpDistMax = cmpDistMax;
window.cmpTraj = cmpTraj;
window.ensureCmpPool = ensureCmpPool;
window.cmpCandList = cmpCandList;
window.cmpIcon = cmpIcon;
window.renderCmpCands = renderCmpCands;
window.renderCmpSel = renderCmpSel;
window.cmpNormalize = cmpNormalize;
window.addCmpSel = addCmpSel;
window.delCmpSel = delCmpSel;
window.updateCmpAngle = updateCmpAngle;
window.cmpBest = cmpBest;
window.cmpRowHtml = cmpRowHtml;
window.cmpNumRow = cmpNumRow;
window.cmpTextRow = cmpTextRow;
window.cmpNiceMax = cmpNiceMax;
window.ensureCmpSlope = ensureCmpSlope;
window.cmpSlopePreset = cmpSlopePreset;
window.cmpSlopeGroups = cmpSlopeGroups;
window.cmpSlopeM = cmpSlopeM;
window.cmpSlopeModel = cmpSlopeModel;
window.cmpPenAt = cmpPenAt;
window.cmpHeatColor = cmpHeatColor;
window.cmpHeatText = cmpHeatText;
window.cmpHeatmap = cmpHeatmap;
window.cmp3dGeom = cmp3dGeom;
window.cmp3dAttrs = cmp3dAttrs;
window.cmpSurfCtx = cmpSurfCtx;
