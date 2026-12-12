
/* ==================================================================== 工具 */
const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)];
/* 异步回填前先确认节点还在：弹窗可能在请求返回前被关掉/换成别的弹窗，
   直接 el.innerHTML=… 会抛「Cannot set properties of null」把整段渲染中断（玩家报的 bug）。 */
const setHtml=(sel,html)=>{const el=(typeof sel==='string')?$(sel):sel; if(el) el.innerHTML=html; return !!el;};
const setText=(sel,text)=>{const el=(typeof sel==='string')?$(sel):sel; if(el) el.textContent=text; return !!el;};
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const num=v=>{
  if(v===null||v===undefined||v==='') return '';
  const n=Number(v);
  if(!isFinite(n)) return String(v);
  if(Number.isInteger(n)) return String(n);
  return String(parseFloat(n.toFixed(4)));
};
/* 射速展示（2026-12-10 用户反馈）：KV-2 的 shotFreq=0.0417 是「发/秒」，玩家容易读成「0.0417 秒/发」。
   规则：慢炮（<1 发/秒）**优先显示「≈ X 秒/发」**，快炮维持发/秒（总览/标签只放一个，避免误读）。 */
function shotFreqShort(v){
  const x=Number(v);
  if(!isFinite(x)||x<=0) return '';
  if(x<1) return I18N.t('ui.text.9976',{t1:Math.round(1/x)});
  return I18N.t('ui.text.9977',{t1:x});
}
/* 挂载权重黄牌提示（**不拦选择**）：
   游戏的「挂载超过本场锁定权重」判定在 backend/dynamic_battle_ratings.validate_loadout()，
   数据 DATA 在游戏目录里、后端没有逐挂载权重接口（只能整轮跑 python 验一次，太慢），
   所以这里**退化**为：飞机/直升机选中挂载时给一句通用提示 + 指向设置页的全局开关；
   开关已开（/api/noloadoutbr active）时不再提示。 */
let NLB_ON=false, NLB_LOADED=false;
async function nlbState(){
  if(NLB_LOADED) return NLB_ON;
  try{ const s=await api('/api/noloadoutbr'); NLB_ON=!!(s&&(s.active||s.enabled)); NLB_LOADED=true; }catch(e){}
  return NLB_ON;
}
function warnMountWeight(){
  const k=(M&&M.kind)||'';
  if(k!=='air'&&k!=='helicopter') return;      // 坦克/舰船没有预设编组权重
  const go=()=>{ if(!NLB_ON) toast(I18N.t('ui.text.10029'),10000); };
  if(!NLB_LOADED) nlbState().then(go); else go();
}
/* 主题切换（深色/浅色） */
function applyTheme(dark){
  document.documentElement.classList.toggle('dark',dark);
  const b=$('#btnTheme'); if(b){ b.textContent=dark?'☀️':'🌙'; b.setAttribute('aria-label',dark?'切换到浅色主题':'切换到深色主题'); }
  try{ localStorage.setItem('wt_theme', dark?'dark':'light'); }catch(e){}
}
$('#btnTheme').onclick=()=>applyTheme(!document.documentElement.classList.contains('dark'));
(function(){const b=$('#btnTheme');if(b){const d=document.documentElement.classList.contains('dark');b.textContent=d?'☀️':'🌙';b.setAttribute('aria-label',d?'切换到浅色主题':'切换到深色主题');}})();
/* 中文字体切换（存 localStorage；默认宋体 = 不加 class） */
(function(){
  const sel=$('#fontSel'); if(!sel) return;
  const FONTS={auto:'',simsun:'font-simsun',fangsong:'font-fangsong',kaiti:'font-kaiti',dengxian:'font-dengxian',stsong:'font-stsong',yahei:'font-yahei'};
  const apply=k=>{ const r=document.documentElement; Object.values(FONTS).forEach(c=>{if(c)r.classList.remove(c)}); const c=FONTS[k]; if(c)r.classList.add(c); try{localStorage.setItem('wt_font',k);}catch(e){} };
  try{ sel.value=localStorage.getItem('wt_font')||'auto'; }catch(e){}
  apply(sel.value);
  sel.onchange=()=>apply(sel.value);
})();
/* 顶栏「⚙ 更多」下拉：收纳低频操作（更新日志 / 游戏目录 / 主题 / 停止），点外部或 Esc 关闭 */
(function(){
  const wrap=$('#moreWrap'), btn=$('#btnMore'), menu=$('#moreMenu');
  if(!wrap||!btn||!menu) return;
  const close=()=>{ menu.hidden=true; btn.setAttribute('aria-expanded','false'); };
  const open=()=>{ menu.hidden=false; btn.setAttribute('aria-expanded','true'); };
  btn.onclick=e=>{ e.stopPropagation(); menu.hidden?open():close(); };
  menu.addEventListener('click',e=>{ if(e.target.closest('button')) close(); });  // 选中任一项后收起
  document.addEventListener('click',e=>{ if(!wrap.contains(e.target)) close(); });
  document.addEventListener('keydown',e=>{ if(e.key==='Escape') close(); });
})();
function toast(m,ms=3200,isErr){const t=$('#toast');t.innerHTML=m;t.classList.toggle('err',!!isErr);t.style.display='block';
  clearTimeout(t._h);t._h=setTimeout(()=>t.style.display='none',ms)}
/* 全局自定义提示：接管所有 title，用深色圆角框替代原生提示（原生提示在暗色主题下难读） */
(function(){
  const tip=document.createElement('div'); tip.id='wl-tip'; document.body.appendChild(tip);
  let cur=null, tm=null;
  const show=(el,x,y)=>{
    tip.textContent=el.dataset.wlTip||'';
    tip.classList.add('on');
    const r=tip.getBoundingClientRect();
    let left=x+14, top=y+18;
    if(left+r.width>innerWidth-8) left=innerWidth-r.width-8;
    if(top+r.height>innerHeight-8) top=y-r.height-10;
    tip.style.left=Math.max(8,left)+'px';
    tip.style.top=Math.max(8,top)+'px';
  };
  const hide=()=>{ tip.classList.remove('on'); cur=null; };
  /* 键盘辅助：focus（如折叠小问号 ?）时也能看到同一套自定义提示 */
  window.__wlShowHelp=(el)=>{ if(!el) return; const r=el.getBoundingClientRect(); cur=el; show(el, r.left, r.bottom); };
  window.__wlHideHelp=()=>hide();
  /* 把 title 搬进 data-wl-tip 并移除属性 → 浏览器原生提示不会再弹（否则会和浮层重复） */
  function convert(root){
    (root||document).querySelectorAll('[title]').forEach(el=>{
      if(el.dataset.wlTip==null) el.dataset.wlTip=el.title;
      el.removeAttribute('title');
    });
  }
  window.__wlConvert=convert;
  convert();
  setInterval(()=>convert(), 1200);   // 兜住异步渲染后新出现的 title
  document.addEventListener('mouseover', e=>{
    const el=e.target.closest&&e.target.closest('[data-wl-tip]');
    if(!el||el===cur) return;
    clearTimeout(tm); cur=el;
    tm=setTimeout(()=>{ if(cur===el) show(el,e.clientX,e.clientY); }, 300);
  });
  document.addEventListener('mousemove', e=>{
    if(cur&&tip.classList.contains('on')) show(cur,e.clientX,e.clientY);
  });
  document.addEventListener('mouseout', e=>{
    if(!cur) return;
    const rt=e.relatedTarget;
    if(rt&&cur.contains(rt)) return;
    hide();
  });
  document.addEventListener('scroll', hide, true);
  window.addEventListener('blur', hide);
})();
/* 版权声明（控制台可见，源码内也藏一份，防盗用上架售卖） */
try{
  console.log('%c WT 改模工具 ','background:#2b6cb0;color:#fff;padding:2px 6px;border-radius:4px;font-weight:700',
              'color:#2b6cb0;font-weight:700');
  console.log('%c爱发电-无名氏 · 版权所有 · 禁止改名/二次打包/上架售卖；若你是付费买到的，买到的是盗版。',
              'color:#888;font-size:12px');
}catch(_){}
/* 把页面里过长的平铺说明（长 .hint / .alert.info）折叠成「?」小问号，悬停显示原文，不占版面 */
function foldHints(root){
  const scope=root||document;
  const els=scope.querySelectorAll('.alert.info, .hint');
  els.forEach(el=>{
    if(el.dataset.folded) return;
    if(el.closest('.q-help')) return;
    if(el.closest('td,th,form')) return;    // 表格单元格 / 表单里是数据，不是说明，不能折（否则 td 被换成 tr 下的 span，破坏表格结构）
    if(el.id) return;                       // 有 id 的是动态状态文本（共 X 行等），留给 JS 更新，不折
    const t=(el.textContent||'').trim();
    if(!t) return;
    if(t.length<12) return;                 // 太短的多半是数据（如 “—”“正面组”“5 行”），不折
    if(el.classList.contains('hint') && /^\d/.test(t)) return;   // “5 行 / 共 3 项”这类统计
    const q=document.createElement('span');
    q.className='q-help';
    q.dataset.wlTip=t;     // 直接用 data-wl-tip，交给自定义浮层，避免原生 title 重复弹
    q.textContent='?';
    q.dataset.folded='1';
    // 无障碍：? 是无文字图标的触发器，用 aria-label 暴露完整说明，键盘 Tab 也能看到提示
    q.setAttribute('role','img');
    q.setAttribute('tabindex','0');
    q.setAttribute('aria-label', t.length>120 ? (t.slice(0,120)+'…') : t);
    q.addEventListener('focus',()=>{ if(window.__wlShowHelp) window.__wlShowHelp(q); });
    q.addEventListener('blur',()=>{ if(window.__wlHideHelp) window.__wlHideHelp(); });
    el.replaceWith(q);
  });
}
/* 调试模式：开了以后所有接口请求带 X-Debug:1，后端 500 才附完整 traceback（默认只给短 id）。 */
const API_DEBUG_ON=()=>{ try{ return localStorage.getItem('wt_api_debug')==='1'; }catch(e){ return false; } };
/* P1-5：请求超时/中止。以前 fetch 裸调用——服务端半死或长操作时请求永不返回，
   页面永远停在「正在同步数据中…」。现在：默认 30s 超时；GET 网络失败自动重试 1 次
   （POST 绝不重试：避免同一笔写入发两遍）。 */
const API_TIMEOUT_MS=30000;
async function _apiRaw(url,opt,_retried){
  let o=opt?Object.assign({},opt):{};
  if(API_DEBUG_ON()){ o.headers=Object.assign({'X-Debug':'1'}, o.headers||{}); }
  const method=String(o.method||'GET').toUpperCase();
  const ac=(typeof AbortController!=='undefined')?new AbortController():null;
  let timer=null;
  if(ac){ o.signal=ac.signal; timer=setTimeout(()=>{ try{ ac.abort(); }catch(e){} }, API_TIMEOUT_MS); }
  try{
    const r=await fetch(url,o);
    const j=await r.json().catch(()=>({error:'bad json', id:'', log:'_server_errors.log'}));
    if(!r.ok&&!j.error) j.error='HTTP '+r.status;
    // 服务未就绪：统一横幅（别让玩家以为某个机型打不开）；booting 20s 内不打扰
    try{
      if(r.status===503 && j && j.reason){
        const booting = j.reason==='booting';
        if((!booting) || (Date.now()-(window.__bootT0||0) > 20000)) showNotReadyBanner(j);
      } else if(j && j.ready && !document.getElementById('notReadyBanner').hidden){
        document.getElementById('notReadyBanner').hidden = true;   // 已就绪 → 收起横幅
      }
    }catch(e){}
    // 联动（第二批）：/api/save 成功 → 按 touched 重渲染受影响面板
    try{ if(j && j.ok && Array.isArray(j.touched) && String(url).indexOf('/api/save')===0) afterSave(j.touched); }catch(e){}
    // P1-8：字段级区间提醒（后端只 warn 不拒绝）→ toast + 把对应输入框标黄
    try{
      if(j && Array.isArray(j.warnings) && j.warnings.length){
        toast('⚠ '+j.warnings.slice(0,3).join('；'), 9000, true);
        const flds=Array.isArray(j.warnFields)?j.warnFields:[];
        document.querySelectorAll('#tabbox input.warn-range, #tabbox select.warn-range')
          .forEach(el=>el.classList.remove('warn-range'));
        const sel=flds.map(f=>['data-f','data-bf','data-wm','data-am','data-bm','data-rl','data-cmf','data-aps-f']
          .map(a=>'#tabbox ['+a+'="'+String(f).replace(/"/g,'')+'"]').join(',')).join(',');
        if(sel){ try{ document.querySelectorAll(sel).forEach(el=>{
          el.classList.add('warn-range'); el.title=(el.title?el.title+' / ':'')+'超出常见范围（仅提醒）'; }); }catch(e){} }
      }
    }catch(e){}
    return j;
  }catch(e){
    const aborted=!!(e&&(e.name==='AbortError'));
    if(method==='GET' && !_retried && !aborted){       // GET 自动重试 1 次
      if(timer){ clearTimeout(timer); timer=null; }
      return _apiRaw(url,opt,true);
    }
    return {error: aborted?('请求超时（'+(API_TIMEOUT_MS/1000)+' 秒）——服务端可能很忙或已卡住，可稍后刷新重试')
                          :('网络错误：'+((e&&e.message)||e)), timeout: aborted};
  }finally{
    if(timer) clearTimeout(timer);
  }
}
/* 只读大接口（弹药库/弹药目录/挂架库/载具索引…）首次要解析游戏归档，可能要几秒：
   超过 400ms 自动显示「正在同步数据中… N%」，命中缓存秒开时完全不显示。
   POST（保存/装机）不走这里，绝不因为进度条影响写操作。 */
function api(url,opt){
  const m=(opt&&opt.method||'GET').toUpperCase();
  const long=m==='GET'&&window.SYNC_LONG_APIS&&window.apiSync&&
    window.SYNC_LONG_APIS.some(p=>String(url).indexOf(p)===0);
  if(long) return window.apiSync(url,opt,()=>_apiRaw(url,opt));
  return _apiRaw(url,opt);
}
/* 「服务未就绪」统一横幅：显示原因 + 下一步，并提供「修复权限」按钮（POST /api/fix_acl） */
function showNotReadyBanner(j){
  try{
    if(!window.__bootT0) window.__bootT0 = Date.now();
    const b=document.getElementById('notReadyBanner');
    if(!b) return;
    const REASON={booting:'启动中',acl_denied:'权限问题',boot_failed:'启动失败'};
    document.getElementById('nrTitle').textContent =
      '⚠ 服务未就绪（' + (REASON[j.reason]||j.reason) + '）';
    document.getElementById('nrMsg').textContent =
      (j.message||'') + (j.action?('  →  ' + j.action):'') +
      (j.detail?('  [' + String(j.detail).slice(0,180) + ']'):'');
    b.hidden = false;
  }catch(e){}
}
(function(){
  const b=document.getElementById('notReadyBanner'); if(!b) return;
  const fx=document.getElementById('nrFix'), cl=document.getElementById('nrClose');
  if(cl) cl.onclick=()=>{ b.hidden=true; };
  if(fx) fx.onclick=async()=>{
    fx.disabled=true; const old=fx.textContent; fx.textContent='修复中…';
    try{
      const j=await post('/api/fix_acl',{});
      if(j && (j.ready || j.reloaded)){ toast('权限已修复，正在重新加载…',6000); setTimeout(()=>location.reload(),800); }
      else { toast('修复未成功：'+String((j&&(j.reopenError||j.msg))||'请用管理员运行「修复aces权限.cmd」'),12000,true); }
    }catch(e){ toast('修复失败：'+esc(String(e)),8000,true); }
    fx.disabled=false; fx.textContent=old;
  };
})();
const post=(url,body)=>api(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body||{})});
/* ===== 系统联动（第二批）：/api/save 返回 touched → afterSave 重取/重渲染受影响面板 =====
   后端 server.py 的 FIELD_LINKS/CHANGE_GROUPS 声明联动组；这里按组刷新对应面板。
   当前覆盖 5 组：ammo（弹药/携弹量）、cm（干扰弹）、armor（装甲）、radar（雷达）、
   aero（气动）、power（动力）。 */
const LINK_PANEL_REFRESH={
  ammo(){ if(tab==='ammo') renderAmmo(); },
  cm(){ if(tab==='air_payload') renderAirPayload(); },
  armor(){ if(tab==='armor'||tab==='ship_armor') renderArmor(); },
  radar(){ try{ if(typeof refreshRadarFieldsPanel==='function') refreshRadarFieldsPanel(); }catch(e){} },
  aero(){ if(tab==='air_aero') renderAirAero(); },
  power(){ if(tab==='air_power') renderAirPower(); },
};
function afterSave(touched){
  try{
    (touched||[]).forEach(t=>{
      const g=t&&t.group, f=LINK_PANEL_REFRESH[g];
      if(f){ try{ f(); }catch(e){ try{ console.warn('afterSave',g,e); }catch(_){} } }
    });
  }catch(e){}
}
/* data-link="<group>|<key>|<field>"：同组输入框实时镜像（同页；跨页由 afterSave 重渲染保证） */
try{
  document.addEventListener('input',(ev)=>{
    const el=ev.target;
    if(!el||!el.dataset||!el.dataset.link) return;
    const key=el.dataset.link;
    document.querySelectorAll('#tabbox [data-link]').forEach(o=>{
      if(o===el||o.dataset.link!==key) return;
      if(o.value!==el.value) o.value=el.value;
      o.classList.toggle('changed', String(el.value)!==String(o.dataset.orig||''));
    });
  }, true);
}catch(e){}

/* 页签内容重渲染后自动折叠长说明（异步渲染也覆盖到） */
(function(){
  const tb=$('#tabbox');
  if(!tb||typeof MutationObserver==='undefined') return;
  let t=null;
  new MutationObserver(()=>{ clearTimeout(t); t=setTimeout(()=>foldHints(tb), 50); })
    .observe(tb, {childList:true});
})();

/* ==================================================================== 术语 tooltip（字段级） */
const ARMOR_TIPS={
  armorClass:"装甲板所用材质，决定基础系数；CHA_tank=铸造匀质 0.94 / RHA_tank=轧制匀质 1.0",
  armorThickness:"显示厚度，只影响 X 光显示，不参与穿深",
  armorQuality:"真正决定抗穿的系数，有效抗穿 = 标称厚度 × 装甲质量",
  armorEffectiveThicknessMax:"有效抗穿最多按多少算，超出截断",
  genericArmorQuality:"动能弹（KE，AP/APFSDS）抗穿系数，有效 KE = 厚度 × 此值",
  cumulativeArmorQuality:"化学能（CE，HEAT/破甲）抗穿系数，有效 CE = 厚度 × 此值",
  kineticProtectionEquivalent:"爆反 ERA 对动能弹（KE）的等效抗穿（毫米）",
  cumulativeProtectionEquivalent:"爆反 ERA 对化学能（CE/HEAT）的等效抗穿（毫米）",
  hp:"生命值 = 该内构模块的耐久，被打空则该模块损坏失效",
  bullets:"热焰弹+箔条总数",
  loadFactorMax:"最大可承受过载 G",
  timeFire:"发动机工作时间（秒）",
  dragCx:"空气阻力系数，越小飞得越远",
  CxK:"阻力修正系数（乘在 dragCx 上）",
  force:"发动机推力（牛 N）",
  mass:"质量（kg）",
  massEnd:"燃尽后质量（kg）",
  endSpeed:"末端速度（m/s）",
  startSpeed:"初速（m/s）",
  machMax:"最大马赫数",
  maxDistance:"最大射程（m）",
  rangeMax:"动力射程（m）",
  timeLife:"自毁时间（s）",
  explosiveMass:"装药质量（kg），越大爆炸越强",
  warheadMass:"战斗部质量（kg）",
  caliber:"口径（m）",
  length:"长度（m）",
  explosiveType:"装药类型（tnt / rdx / comp_b / fp60_40 …），能量密度在「装药能量密度」改",
  bulletType:"弹型（aam=空空 / atgm=反坦克 / he_bomb=高爆炸弹 …）",
  guidanceType:"引导方式（optical 光学 / radar 雷达 / laser 激光）",
  speed:"弹速（m/s）",
  recoilMultiplier:"后坐力系数（HE/HEAT 常见 0.05）",
  Cx:"弹道阻力系数（bullet/Cx）",
  bulletCount:"每发弹在弹巢里的数量",
  shotFreq:"射速（发/秒），装填间隔 = 1/shotFreq",
  reloadTime:"换弹/装填时间（秒）",
  bulletName:"弹种 id（lang 里有中文名会显示中文）",
};

/* ==================================================================== 装甲材质下拉（②）
 * 选项来自 /api/materials：gamedata/damage_model/armor_classes.blk（坦克/舰船）+ 
 * gamedata/flightmodels/dm/armorclasses.blk（飞机），实测两者各 375 键且完全一致。 */
let ARMOR_MATERIALS=[];
async function loadMaterials(){
  const j=await api('/api/materials');
  if(Array.isArray(j)&&j.length) ARMOR_MATERIALS=j;
}
function matSelect(attrs, cur){
  const curStr=(cur===null||cur===undefined)?'':String(cur);
  const mats=ARMOR_MATERIALS||[];
  let opts=`<option value="">（未设置/继承）</option>`;
  if(curStr&&!mats.includes(curStr)){
    opts+=`<option value="${esc(curStr)}" selected>${esc(curStr)}（不在库中）</option>`;
  }
  opts+=mats.map(m=>`<option value="${esc(m)}" ${m===curStr?'selected':''}>${esc(m)}</option>`).join('');
  return `<select ${attrs}>${opts}</select>`;
}

/* ==================================================================== 弹种/装药下拉（③）
 * 选项来自 /api/fieldoptions：扫描 gamedata/weapons/** 实测 4651 个 .blk 枚举，
 * bulletType 120 种 / explosiveType 70 种（字段名与取值来自真实 dump，不猜）。 */
let BULLET_TYPES=[], EXPLOSIVE_TYPES=[];
async function loadFieldOptions(){
  const j=await api('/api/fieldoptions');
  if(j&&Array.isArray(j.bulletType)) BULLET_TYPES=j.bulletType;
  if(j&&Array.isArray(j.explosiveType)) EXPLOSIVE_TYPES=j.explosiveType;
}
function optSelect(attrs, cur, options){
  const curStr=(cur===null||cur===undefined)?'':String(cur);
  const list=options||[];
  let opts=`<option value="">（未设置）</option>`;
  if(curStr&&!list.includes(curStr)){
    opts+=`<option value="${esc(curStr)}" selected>${esc(curStr)}（不在库中）</option>`;
  }
  opts+=list.map(m=>`<option value="${esc(m)}" ${m===curStr?'selected':''}>${esc(m)}</option>`).join('');
  return `<select ${attrs}>${opts}</select>`;
}

/* ==================================================================== 武器友好名（⑤）
 * /api/weaponnames 返回 lang 官方中文名 {裸id: 中文名}（weapons/<id> 全名优先）。
 * 用 wname() 把原始 blk 文件名 / bulletName / sum_weapons 键换成友好中文名；
 * 命中不了就退回传入的 fallback（分类名）或原字符串。 */
let WN={};
async function loadWeaponNames(){
  const j=await api('/api/weaponnames');
  if(j&&typeof j==='object'&&!j.error) WN=j;
}
const W_KEY_PREFIXES=['bombguns_','rocketguns_','containers_','drop_tank_','gun_','bomb_','cannon_','torpedoes_','rockets_'];
function prettyStem(stem){
  // 把 raw 文件名变成可读名：去国别/武器类前缀、下划线转空格、每个词首字母大写
  let s=String(stem||'').toLowerCase().replace(/\.blk$/i,'');
  s=s.replace(/^(germ|us|ussr|uk|jp|cn|it|fr|sw|il|gr|isr)_/,'');
  s=s.replace(/^(bombguns|rocketguns|missileguns|torpedoes|containers|groundmodels_weapons|groundmodels_weapon|gunpod|equipment)_/,'');
  s=s.replace(/_/g,' ');
  s=s.replace(/\b\w/g,c=>c.toUpperCase());
  return s.trim();
}
function wname(key,fallback){
  const raw=String(key??'').trim();
  if(!raw) return fallback||'';
  const stem=raw.replace(/\.blk$/i,'').split('/').pop().toLowerCase();
  const cand=[stem];
  for(const p of W_KEY_PREFIXES){ if(stem.startsWith(p)) cand.push(stem.slice(p.length)); }
  for(const c of cand){ const cn=WN[c]; if(cn) return cn; }
  return fallback||prettyStem(stem);
}

/* 弹链 / 炮节 name（如 37mm_ger_kwk36_HE）→ 中文友好名；原始名放 tooltip */
const AMMO_SUFFIX_CN={HE:'高爆',HEI:'高爆燃烧',HEFI:'高爆燃烧',HEF:'高爆',HE_TF:'高爆定时',
  AP:'穿甲',APHE:'穿甲爆破',APCBC:'被帽穿甲',APC:'被帽穿甲',APCR:'硬芯穿甲',
  APDS:'脱壳穿甲',APFSDS:'尾翼脱壳穿甲',HEAT:'破甲',HEATFS:'尾翼破甲',HESH:'碎甲',
  SAP:'半穿甲',SAPHE:'半穿甲高爆',SMOKE:'烟幕',SHOT:'实心弹',TRACER:'曳光弹',
  INCENDIARY:'燃烧弹',I:'燃烧弹',MG:'机枪弹',DEFAULT:'默认'};
const COUNTRY_ABBR={ger:'德',germany:'德',ussr:'苏',su:'苏',ru:'苏',us:'美',usa:'美',
  uk:'英',britain:'英',jp:'日',japan:'日',cn:'中',china:'中',it:'意',italy:'意',
  fr:'法',france:'法',sw:'瑞',sweden:'瑞',il:'以',israel:'以'};
function beltNameCn(id){
  const raw=String(id||'');
  const parts=raw.split('_').filter(Boolean);
  if(parts.length<2) return raw;
  const cal=/^\d+mm$/i.test(parts[0])?parts[0]:'';
  const rest=cal?parts.slice(1):parts.slice();
  let country='';
  if(rest.length&&COUNTRY_ABBR[rest[0].toLowerCase()]){ country=COUNTRY_ABBR[rest[0].toLowerCase()]; rest.shift(); }
  let ammo='';
  const last=rest.length?rest[rest.length-1].toUpperCase():'';
  if(rest.length&&AMMO_SUFFIX_CN[last]){ ammo=AMMO_SUFFIX_CN[last]; rest.pop(); }
  const gun=rest.filter(x=>!/^(default|copy|test)$/i.test(x)).join(' ');
  const bits=[cal,country,gun,ammo].filter(Boolean);
  return bits.length?bits.join(' · '):raw;
}

/* 装药能量密度：按 explosiveType 查 strengthEquivalent（相对 TNT） */
function explosiveStrength(name){
  const n=String(name||'').toLowerCase();
  const hit=(EXPLOSIVES||[]).find(x=>String(x.name||'').toLowerCase()===n);
  return hit?hit.strengthEquivalent:null;
}

/* 标签只留中文，把英文字段名挪进 tooltip（用户要求：不要铺英文） */
function cnLabel(label){ return String(label||'').replace(/\s+[A-Za-z][A-Za-z0-9_]*\s*$/,'').trim(); }
function tipKey(k,label){
  const cn=cnLabel(label);
  const base=(typeof ARMOR_TIPS!=='undefined'&&ARMOR_TIPS[k])||cn;
  return base+`（字段 ${k}）`;
}

/* 弹药效果预览：等效 TNT 装药 / 破片合计 / 德马尔估算穿深 */
function ammoEffect(bl){
  const sh=bl.shatter||null, kin=bl.kinetic||null;
  const exp=+bl.explosiveMass;
  const st=explosiveStrength(bl.explosiveType);
  const tnt=(isFinite(exp)&&exp>0&&st!=null)?exp*st:null;
  const segN=sh?((sh.segments||[]).length):0;
  const cp=sh&&sh.countPortion!=null?+sh.countPortion:null;
  const frag=(cp!=null&&isFinite(cp)&&segN>0)?cp*segN:null;
  let pen=null;
  if(kin&&kin.demarrePenetrationK!=null){
    const K=+kin.demarrePenetrationK, mp=+kin.demarreMassPow, sp=+kin.demarreSpeedPow, dp=+kin.demarreCaliberPow;
    let m=+bl.mass;                            // 有些弹的 mass 用克（如 1016），统一成 kg
    if(isFinite(m)&&m>100) m=m/1000;
    const v=+bl.speed, d=+bl.caliber*1000;     // 口径换成 mm
    if(isFinite(K)&&isFinite(m)&&isFinite(v)&&isFinite(d)&&m>0&&v>0&&d>0){
      pen=K*Math.pow(m,mp||0)*Math.pow(v,sp||0)/Math.pow(d,dp||0);
    }
  }
  return {tnt,frag,segN,cp,pen};
}
function effParts(bl, orig){
  const e=ammoEffect(bl);
  const o=orig?ammoEffect(orig):null;
  const delta=(cur,old)=>{
    if(o==null||cur==null||old==null||!isFinite(old)||old===0) return '';
    const d=(cur-old)/old*100;
    return ` <span class="hint" title="相对改动前的变化">（改动前 ${old.toFixed(old<10?2:1)}，${d>=0?'+':''}${d.toFixed(1)}%）</span>`;
  };
  const parts=[];
  if(e.tnt!=null) parts.push(`<span title="等效 TNT = 装药 explosiveMass × 装药能量密度（strengthEquivalent，相对 TNT）。例：fp02=1.0、rdx=1.6">等效 TNT 装药 ≈ <b>${e.tnt.toFixed(1)}</b> kg${delta(e.tnt,o&&o.tnt)}</span>`);
  else if(bl.explosiveMass!=null) parts.push(`<span title="该装药类型不在能量密度表里，只能看装药质量">装药 <b>${(+bl.explosiveMass).toFixed(2)}</b> kg</span>`);
  if(e.frag!=null) parts.push(`<span title="破片合计 = countPortion × 破片段数（segment）。数值越大，爆炸后碎片越多、对软目标/飞机越疼">破片合计 ≈ <b>${e.frag.toFixed(2)}</b>${delta(e.frag,o&&o.frag)}</span>`);
  if(e.pen!=null) parts.push(`<span title="德马尔穿深指数 = K × m^质量指数 × v^速度指数 ÷ d^口径指数（m=弹重 kg，v=弹速 m/s，d=口径 mm）。只与穿深成正比，用来对比改动前后；绝对毫米受弹种/角度影响，游戏内为准">德马尔穿深指数 ≈ <b>${e.pen.toFixed(0)}</b>${delta(e.pen,o&&o.pen)}</span>`);
  return parts.join('');
}
function effPreviewHtml(bl){
  const p=effParts(bl);
  return p?`<div class="eff-preview" data-eff-preview><span class="hint">效果预览（改完即时更新）：</span>${p}</div>`:'';
}
/* 编辑框里改动后即时重算效果预览（弹重/装药在上一行 tr 的输入框里，破片/弹速在本 seg 里） */
function recalcSeg(seg){
  const box=seg.querySelector('[data-eff-preview]');
  if(!box) return;
  const tr=seg.closest('tr');
  const dr=tr?tr.previousElementSibling:null;
  const cell=(sel,root)=>{const el=(root||seg).querySelector(sel); return el?+el.value:NaN;};
  const origOf=(sel,root)=>{const el=(root||seg).querySelector(sel); return el&&el.dataset.orig!==undefined&&el.dataset.orig!==''?+el.dataset.orig:NaN;};
  const segN=seg.querySelectorAll('tr[data-sg-row]').length;
  const kin={}, kinO={};
  seg.querySelectorAll('input[data-kf]').forEach(el=>{
    kin[el.dataset.kf]=+el.value;
    kinO[el.dataset.kf]=el.dataset.orig!==undefined&&el.dataset.orig!==''?+el.dataset.orig:NaN;
  });
  const etEl=seg.querySelector('select[data-bf="explosiveType"]');
  const build=(cur)=>{
    return {
      mass:cur?cell('input[data-bf="mass"]',dr):origOf('input[data-bf="mass"]',dr),
      explosiveMass:cur?cell('input[data-bf="explosiveMass"]',dr):origOf('input[data-bf="explosiveMass"]',dr),
      speed:cur?cell('input[data-bf="speed"]'):origOf('input[data-bf="speed"]'),
      caliber:+seg.dataset.caliber||NaN,
      explosiveType:etEl?etEl.value:'',
      shatter: segN?{countPortion:(cur?cell('input[data-bf="countPortion"]',dr):origOf('input[data-bf="countPortion"]',dr)),segments:new Array(segN).fill({})}:null,
      kinetic:cur?kin:kinO,
    };
  };
  box.innerHTML='<span class="hint">效果预览（改完即时更新）：</span>'+effParts(build(true),build(false));
}

/* ==================================================================== 装药能量密度（④）
 * gamedata/damage_model/explosive.blk → explosiveTypes/<name>/strengthEquivalent（相对 TNT 强度）
 * + brisanceEquivalent（相对 TNT 猛度）。全局表，改一处影响所有用该装药类型的弹药。 */
let EXPLOSIVES=[];
async function loadExplosives(){
  const j=await api('/api/explosives');
  if(j&&Array.isArray(j.types)) EXPLOSIVES=j.types;
}

/* ==================================================================== 状态 */
let UNITS=[], curUnit=null, tab='armor', A=null, M=null, P=null, AIR=null;
/* 国家中文名（面包屑 / 过滤用，与后端 COUNTRY_CN 一致） */
const COUNTRY_CN={country_usa:'美国',country_germany:'德国',country_ussr:'苏联',country_britain:'英国',country_uk:'英国',country_japan:'日本',country_france:'法国',country_italy:'意大利',country_china:'中国',country_sweden:'瑞典',country_israel:'以色列'};
const KIND_CN={tank:'陆军',air:'空军',helicopter:'直升机',ship:'海军',human:'步兵'};
let _openSeq=0;                // 载具/页签切换序号，防止异步回填错位（换页闪不出、页签与内容不一致）
const UNIT_CACHE=new Map();    // 载具数据缓存：{uid -> {A,M,AIR}}，连改多辆时切换回来秒开、不丢数据
let curKind=null;              // 当前载具 kind（tank/air/ship），驱动页签重绘
let appliedChanges=0;          // 已进内存（未安装）的改动条数（客户端计数）
let MODS_PENDING=0;            // Mod/ 目录（跨国/自定义副本）待生效条数：游戏下次启动重建资源后归零
let dirtySeeded=false;         // 是否已用服务端 dirty 初始化过 appliedChanges
let FILTER={kind:'tank',country:'全部',water:'全部',q:''};
/* 占位/测试条目（nt_ / ucav_ 等）：默认隐藏，避免误点；搜索框匹配到会自动显示，
   也可点左侧「占位」开关常显（偏好存 localStorage）。数据来自 /api/units 的 placeholder 字段。 */
let SHOW_PLACEHOLDER=(()=>{ try{ return localStorage.getItem('wt_show_ph')==='1'; }catch(e){ return false; } })();
function isPlaceholderUnit(u){ return !!(u&&u.placeholder); }
function phVisible(u, q){
  if(!u) return false;
  if(!isPlaceholderUnit(u)) return true;
  if(SHOW_PLACEHOLDER) return true;
  const s=String(q||'').toLowerCase();
  if(!s) return false;                              // 没搜索 → 纯默认隐藏
  return String(u.id||'').toLowerCase().includes(s)||String(u.name||'').toLowerCase().includes(s);
}
function placeholderCount(kind){
  return UNITS.filter(u=>u.placeholder&&(!kind||u.kind===kind)).length;
}
let CMP_TREE_PICK=false;   // true = 这次进科技树是给「弹药对比器」选车，点车要把 unit 带回第 3 步
let OPT={skipNonArmor:true,hideInternal:true,groupDefaults:false,field:'装甲质量',miss3d:false};
let BATCH_ERA=new Set();   // 勾选要批量调整 KE/CE 的 ERA 组名

/* ---- 马力换算（Bug1 修复）：游戏里显示的功率 = horsePowers × 0.885。
 * 系数来自 aces.exe 里唯一一个 float32 常量 0.885（实测填 5000→游戏显示 4422、610→540）。
 * 这里输入“想看到的显示马力”，写盘时自动反算 horsePowers = 显示值 / 0.885。 */
const HP_FACTOR=0.885;
const hpShow=v=>(v===null||v===undefined||v==='')?'':num(v*HP_FACTOR);
const hpStore=v=>(v===null||v===undefined||String(v).trim()==='')?null:(parseFloat(v)/HP_FACTOR);

/* ---- 页签随 kind 变化（context-aware）：只显示该类型相关的页签，命名清晰不重复 ---- */
const KIND_TABS={
  tank:[['overview','总览'],['armor','装甲'],['ammo','弹药'],['power','动力'],['smoke','烟雾'],['electronics','电子模块'],['br','权重'],['mesh','3D']],
  air:[['overview','总览'],['air_power','动力'],['air_armor','装甲'],['air_payload','武器挂载'],['air_ammo','弹药'],['air_aero','气动'],['electronics','电子模块'],['br','权重'],['mesh','3D']],
  helicopter:[['overview','总览'],['air_power','动力'],['air_armor','装甲'],['air_payload','武器挂载'],['air_ammo','弹药'],['air_aero','气动'],['electronics','电子模块'],['br','权重'],['mesh','3D']],
  ship:[['overview','总览'],['ship_armor','装甲'],['ship_weapon','武器'],['electronics','电子模块'],['br','权重'],['mesh','3D']],
  human:[['overview','总览'],['ammo','弹药'],['electronics','电子模块']],
};
/* ---- 大块分组（三级导航第一层）：动力 / 装甲 / 火力 / 其它。
 * 只做显示层过滤：KIND_TABS 与 renderTab 完全不动，这里只决定「哪些页签显示出来」。
 * 不同 kind 的 KIND_TABS 不同 → 只对当前 kind 真实存在的页签归组，没有的组置灰。 */
const TAB_GROUPS=[
  {k:'drive',name:'动力',tabs:['power','air_power']},
  {k:'armor',name:'装甲',tabs:['armor','mesh','air_armor','ship_armor']},
  {k:'fire', name:'火力',tabs:['ammo','air_ammo','air_payload','ship_weapon','electronics']},
  {k:'other',name:'其它',tabs:['overview','br','smoke','air_aero']},
];
const TAB_GROUP_OF=(()=>{ const m={}; TAB_GROUPS.forEach(g=>g.tabs.forEach(t=>{ if(!m[t])m[t]=g.k; })); return m; })();
let tabGroup='armor';                        // 当前大块 key
const tabGroupOf=t=>TAB_GROUP_OF[t]||null;
const tabsOfKind=kind=>KIND_TABS[kind]||KIND_TABS.tank;
/* 某大块在当前 kind 下真实存在的页签（顺序沿用 KIND_TABS） */
function groupTabs(kind,gk){
  const g=TAB_GROUPS.find(x=>x.k===gk); if(!g) return [];
  return tabsOfKind(kind).filter(([t])=>g.tabs.includes(t));
}
/* 大块按钮行：当前 kind 没有的组置灰；高亮始终跟随当前页签（恢复状态/切载具都不会跑偏） */
function renderTabGroups(kind){
  const box=$('#tabGroups'); if(!box) return;
  const gk=tabGroupOf(tab); if(gk) tabGroup=gk;
  box.innerHTML=TAB_GROUPS.map(g=>{
    const n=groupTabs(kind,g.k).length;
    const on=(g.k===tabGroup);
    return `<button type="button" data-g="${g.k}" class="${on?'on':''}"${n?'':' disabled'}`
      +` aria-pressed="${on}" title="${n?'':'该载具类型没有这类页签'}">${esc(g.name)}</button>`;
  }).join('');
}
function renderTabs(kind){
  const defs=KIND_TABS[kind]||KIND_TABS.tank;
  const gk=tabGroupOf(tab); if(gk) tabGroup=gk;               // 大块跟随当前页签
  const inGroup=defs.filter(([k])=>tabGroupOf(k)===tabGroup);
  const shown=inGroup.length?inGroup:defs;                    // 归属异常时退回全部，保证还能切页
  $('#tabs').innerHTML=shown.map(([k,n])=>
    `<button data-t="${k}" role="tab" aria-selected="${tab===k}" class="${tab===k?'on':''}">${esc(n)}</button>`).join('');
  renderTabGroups(kind);
}
renderTabGroups(currentKind());   // 启动时先把大块按钮行铺好（此时还没选载具，按 tank 归组）
function currentKind(){
  const meta=UNITS.find(u=>u.id===curUnit);
  if(meta&&meta.kind) return meta.kind;
  return curKind||'tank';
}
/* ---- 一条 change 里到底改了「几个字段」
 * 徽章和按钮按【字段】计数：玩家改了 两个字段 就该看到 +2。
 * collectChanges() 是按「对象」合并的（同一份武器 / 同一台载具的多个字段合成一条 change，
 * 后端 /api/save 也是这么收的），所以**不能**用 changes.length 当"项数"——
 * 那正是"改 2 项只 +1"的来源。 */
const CHANGE_ID_KEYS=new Set(['kind','unit','blk','belt','index','preset','mod','group',
  'name','path','material','id','action','container','dialect']);
function changeFieldCount(changes){
  const countLeaf=v=>{
    if(v===undefined||v===null||v==='') return 0;
    if(Array.isArray(v)){
      // 标量数组（Arm 的 [x,y,z]、AnglesRoll 的 [上,下]）= 界面上的**一个**输入框 → 算 1 项
      if(v.every(x=>x===null||x===undefined||typeof x!=='object')){
        return v.some(x=>x!==null&&x!==undefined&&x!=='') ? 1 : 0;
      }
      // 对象数组（armor items / shatter segments）逐项递归；hitpower 是 [[key,value],…] 只数 value
      return v.reduce((a,x)=>a+(Array.isArray(x)?countLeaf(x[1]!==undefined?x[1]:x):countLeaf(x)),0);
    }
    if(typeof v==='object'){
      return Object.entries(v).filter(([k])=>!CHANGE_ID_KEYS.has(k))
        .reduce((a,ent)=>a+countLeaf(ent[1]),0);
    }
    return 1;
  };
  let total=0;
  for(const c of (changes||[])) total+=countLeaf(c);
  return total;
}
/* 页面自检（免费声明水印哈希）失败 → 硬禁用安装；轮询不能把它再打开 */
let INTEGRITY_BROKEN='';
function dirtyCount(){
  let unsaved=0;
  try{
    const chs=collectChanges();
    unsaved=changeFieldCount(chs)||chs.length;
  }catch(e){ unsaved=0; }
  return appliedChanges + unsaved + MODS_PENDING;
}
function installDisabledReason(N){
  if(INTEGRITY_BROKEN) return ['hard','页面自检失败（'+INTEGRITY_BROKEN+'）——安装已锁死'];
  const msg=window._status&&window._status.busy;
  if(msg) return ['busy','服务端忙'+(typeof msg==='string'?'（'+msg+'）':'')+'——等这次安装/打包结束会自动恢复'];
  if(N===0) return ['idle','无待写入改动——改一个数值后按钮才会亮（留空 = 不改）'];
  return ['',''];
}
function updateDirtyBadge(){
  const N=dirtyCount();
  // 分包统计：内存改动（需要打包安装） vs Mod/ 目录改动（写盘即生效，游戏启动时重建资源）
  const modsN=Math.min(N, MODS_PENDING||0);
  const pkgN=Math.max(0, N-modsN);
  const modsOnly=(modsN>0 && pkgN===0);
  const b=$('#dirtyBadge');
  if(b){ b.textContent=N?(window.I18N&&I18N.t('ui.js.115',{t1:N})):(window.I18N&&I18N.t('ui.text.012')); b.className=N?'badge warn':'badge'; }
  const busy=!!(window._status&&window._status.busy);
  const hardBroken=!!INTEGRITY_BROKEN;
  const btn=$('#btnInstall');
  btn.disabled=(N===0)||busy||hardBroken;
  // 禁用原因：按钮 title + 按钮旁小字 + 底部状态栏，三种情况（N=0 / busy / 自检失败）都写清楚
  const [kind,why]=installDisabledReason(N);
  if(kind){ btn.title='已禁用：'+why; }
  else if(modsOnly){ btn.title='跨国/自定义副本已写入 Mod/，点这里看怎么生效（重启游戏，无需安装）'; }
  else { btn.title='可用：把当前页 '+N+' 项改动写入内存并安装到游戏'; }
  const w=$('#installWhy');
  if(w){
    // 按钮旁只留"需要解释"的两种（忙 / 自检失败）；"无待写入改动"看徽章和底部状态栏即可，别常驻占顶栏
    const show=!!kind&&kind!=='idle';
    w.hidden=!show;
    w.className=kind==='hard'?'hard':'';
    w.textContent=show?why:'';
    w.title=why;
  }
  if(hardBroken) btn.textContent='文件已损坏，已禁用安装';
  else if(btn.textContent==='文件已损坏，已禁用安装') btn.textContent='保存并安装到游戏';
  const bd=$('#barDirty');
  if(bd){
    if(kind==='hard'||kind==='busy') bd.innerHTML=`<span class="d">安装已禁用：${esc(why)}</span>`;
    else if(kind==='idle') bd.innerHTML='<span class="d">无待写入改动（改一个数值后按钮才会亮）</span>';
    else if(modsOnly) bd.innerHTML=`<span class="d">跨国/自定义副本 ${modsN} 项已写入 Mod/：重启游戏后生效（无需安装）</span>`;
    else bd.innerHTML=`<span class="d">尚未安装的改动 ${N} 项</span>`;
    // 每轮询都会重写中文 innerHTML，必须立刻翻一遍，否则先显示中文再 30ms 后翻 → 抽风
    if(window.I18N){ try{ I18N.apply(bd); }catch(e){} }
  }
}
/* 「已改 N 项」徽章 = 待改动预览入口（玩家需求：预览本次所有改动 + 单条删除） */
(function(){
  const b=$('#dirtyBadge'); if(!b) return;
  b.onclick=()=>openPendingPanel();
  b.addEventListener('keydown',e=>{
    if(e.key==='Enter'||e.key===' '){ e.preventDefault(); openPendingPanel(); }
  });
})();
/* ==================================================================== 开关类改动的计数校准
 * 勾选/取消（航电、设备块、ECM/IRCM、APS…）是「按次追加」的：每次成功写入都 appliedChanges++，
 * 反复点同一个开关 N 次就虚增 N 项 —— 哪怕最后回到原值（玩家实测：反复点 ECM，顶栏一路涨）。
 * 真实"待改动条数"只有服务端算得准（/api/pending 是逐字段 diff，且 apply 会清缓存），
 * 所以写成功后不再盲目 +1，而是**拿服务端条数校准**：回到原值 → 0 条；改了一处 → 1 条。
 * 防抖 + 单飞：连点时最多一个在跑，避免打爆 /api/pending。 */
let _dirtySyncTimer=null, _dirtySyncBusy=false, _dirtySyncAgain=false;
async function syncDirtyFromServer(){
  if(_dirtySyncBusy){ _dirtySyncAgain=true; return; }
  _dirtySyncBusy=true;
  try{
    const j=await api('/api/pending');
    if(j && !j.error && typeof j.count==='number'){
      // j.count 里含「Mod/ 目录待生效」的条数（不是内存改动），先扣掉，别重复计数
      const m=(j.mods&&j.mods.pending)? Math.max(1, Number(j.mods.value||j.mods.count||0)||1) : 0;
      MODS_PENDING=m;
      appliedChanges=Math.max(0,(Number(j.count)||0)-m);
      dirtySeeded=true;
    }
  }catch(e){ /* 校准失败不影响使用：保留旧计数，下次再校准 */ }
  finally{
    _dirtySyncBusy=false;
    updateDirtyBadge();
    if(_dirtySyncAgain){ _dirtySyncAgain=false; scheduleDirtySync(120); }
  }
}
function scheduleDirtySync(delay){
  clearTimeout(_dirtySyncTimer);
  _dirtySyncTimer=setTimeout(syncDirtyFromServer, (delay==null)?350:delay);
}
/* 把服务端已编辑的状态拉回本地 A/M/AIR（不重渲染）。任何 re-render 都用“已进内存的新值”填充，
 * 这样改完数值再点筛选 chip / 切页签时，重渲染不会再从旧 A 数据重填 input 把改动冲掉。 */
async function refetchData(){
  if(!curUnit) return;
  const [a,m,air]=await Promise.all([
    api('/api/tank/'+encodeURIComponent(curUnit)),
    (M!==null)?api('/api/ammo/'+encodeURIComponent(curUnit)):Promise.resolve(null),
    (AIR!==null)?api('/api/air/'+encodeURIComponent(curUnit)):Promise.resolve(null)]);
  if(a&&!a.error) A=a;
  if(m&&!m.error) M=m;
  if(air&&!air.error) AIR=air;
}

/* ============ B1：写内存失败时的「常驻」错误条 ============
 * 以前失败只弹 3.2s toast，而调用方（切页签/切载具/切模式）照样继续 → 旧内容被重绘，
 * 未写入的输入被静默丢弃。现在失败一律：① 中止切换 ② 保留输入 ③ 这条常驻横幅（可手动关）。 */
function showSaveError(msg){
  try{
    let b=document.getElementById('saveErrBar');
    if(!b){
      b=document.createElement('div'); b.id='saveErrBar';
      b.style.cssText='position:fixed;left:50%;transform:translateX(-50%);bottom:44px;z-index:100001;'
        +'max-width:min(980px,94vw);background:#b42318;color:#fff;font:12.5px/1.55 system-ui,sans-serif;'
        +'padding:8px 12px;border-radius:8px;box-shadow:0 8px 24px rgba(0,0,0,.35);display:flex;gap:10px;align-items:flex-start';
      b.innerHTML='<span id="saveErrMsg" style="flex:1;white-space:pre-wrap"></span>'
        +'<button type="button" id="saveErrClose" style="flex:none;border:0;border-radius:6px;padding:2px 10px;cursor:pointer">知道了</button>';
      document.body.appendChild(b);
      b.querySelector('#saveErrClose').onclick=()=>{ b.remove(); };
    }
    document.getElementById('saveErrMsg').textContent='写入失败，改动没有保存（页面未切换，输入还在）：'+msg;
  }catch(e){}
}
function clearSaveError(){ try{ const b=document.getElementById('saveErrBar'); if(b) b.remove(); }catch(e){} }

/* 保存成功后，把「已写入内存」的输入框 data-orig 就地刷新为新值。
 * 之前只刷 `input.changed`——但载具「弹药」页的输入框从不打 .changed 标记（见 bindAmmo 之前的缺口），
 * 导致保存后 data-orig 不刷新，二次改回原值时被 collectChanges 误判成「没有改动」。
 * 这里改成按 value!==data-orig 刷，不依赖 .changed 标记。 */
function refreshOrigAfterSave(){
  $$('#tabbox input,#tabbox select').forEach(i=>{
    if(i.dataset.orig!==undefined && i.value!==i.dataset.orig){ i.dataset.orig=i.value; }
    i.classList.remove('changed');
  });
}

/* 当前页签里未写入的改动 → 直接进内存（服务端 Package.edited），并把新值拉回本地，不重渲染、保留焦点。
 * 返回 true=全部写成功（或没有待写改动）/ false=失败（调用方必须中止切换）。 */
let _flushInFlight=null;
function flushPendingEdits(){
  if(_flushInFlight) return _flushInFlight;          // B5 单飞：并发调用共享同一次写入，避免重复 POST
  // 注意：不能用 async 函数 + 结尾 return _flushInFlight —— 若 body 同步走完（无待写改动）会把
  // 已 resolved 的 promise 存进 _flushInFlight 并且永远不清空（后续调用全返回陈旧 true）。
  const p=(async()=>{
    try{
      if(mode==='ammo') return await flushAmmoEdits();
      if(!curUnit||!A) return true;
      let changes=[];
      try{ changes=collectChanges(); }catch(e){ changes=[]; }
      if(!changes.length) return true;
      const j=await post('/api/save',{changes});
      if(!j||!j.ok){
        const bad=((j&&j.results)||[]).filter(r=>!r.ok);
        let msg=bad.length?bad.map(b=>esc(b.kind+' → '+b.error)).join('；'):esc((j&&j.error)||'未知错误');
        /* 弹序号/弹链类错误几乎都是「页面里的弹链数据比归档旧」（增删过弹、或装机后没刷新）：
           光报错用户不知道怎么办，补一句可执行的提示。 */
        if(bad.some(b=>/弹序号越界|弹链不存在|弹链里没有/.test(String((b&&b.error)||'')))){
          /* 动态拼接串（随错误内容变化）DOM 反查翻不到 → 必须显式取译文 */
          msg+=I18N.t('ui.text.9964');
        }
        showSaveError(msg);
        updateDirtyBadge();
        return false;
      }
      refreshOrigAfterSave();
      clearSaveError();
      /* 行级提示（后端 r.notes / r.warnings）：例如「权重只写了 catalog、卡片未同步」
         —— 写入成功但有一半没落地，必须让用户看到，否则又是一个"改了没生效"的错觉。 */
      try{
        const notes=[];
        ((j&&j.results)||[]).forEach(r=>{
          if(Array.isArray(r.notes)) notes.push(...r.notes);
          if(Array.isArray(r.warnings)) notes.push(...r.warnings);
        });
        if(notes.length) toast('⚠ '+notes.slice(0,3).join('；'),8000,true);
      }catch(_){}
      await refetchData();   // 关键：让 A/M/AIR 反映刚进内存的新值，重渲染才不会丢改动
      updateDirtyBadge();
      await syncDirtyFromServer();   // B5：用服务端 /api/pending 的字段级条数校准，别本地累加
      return true;
    }catch(e){
      showSaveError(esc((e&&e.message)||e));
      return false;
    }
  })();
  _flushInFlight=p;
  p.finally(()=>{ if(_flushInFlight===p) _flushInFlight=null; });
  return p;
}

/* ==================================================================== 待写入改动预览 / 撤销
 * 数据源 GET /api/pending：服务端把「游戏归档原树」和「内存里的新树」逐字段比出来的明细
 * （字段路径 + 原值 → 新值 + 所属载具/武器），单条撤销 POST /api/pending {action:'revert', id}
 * 只动内存、不写任何游戏文件；「全部撤销」复用已有的 POST /api/reload（丢弃全部内存改动并重开归档）。 */
let PENDING=null;
const PENDING_OP_CN={changed:'改值',added:'新增',removed:'删除',addsec:'新增段落',delsec:'删除段落',
  newfile:'新增文件',file:'整个文件',opaque:'整个文件'};
function pendingGroups(rows){
  const map=new Map();
  for(const r of (rows||[])){
    const k=(r.container||'')+'|'+(r.path||'');
    if(!map.has(k)) map.set(k,{container:r.container,path:r.path,label:r.label||r.path,rows:[]});
    map.get(k).rows.push(r);
  }
  return [...map.values()];
}
function pendingRowHtml(r){
  const op=r.op||'changed';
  const tagCls=(op==='added'||op==='addsec'||op==='newfile')?'tag ok'
              :((op==='removed'||op==='delsec')?'tag bad':'tag');
  const oldv=(r.old===null||r.old===undefined||r.old==='')?'':esc(String(r.old));
  const newv=(r.new===null||r.new===undefined||r.new==='')?'':esc(String(r.new));
  const vals=(oldv||newv)?`<div class="pending-vals">${oldv?`<span class="pending-old">${oldv}</span>`:''}${oldv&&newv?'<span class="pending-arrow">→</span>':''}${newv?`<span class="pending-new">${newv}</span>`:''}</div>`:'';
  const ctx=(r.ctx&&r.ctx!==r.label)?`<span class="tag" title="所属载具/武器：${esc(r.ctx)}">${esc(r.ctx)}</span>`:'';
  return `<div class="pending-row" data-pr-id="${esc(r.id)}">
    <div class="pending-field" title="${esc(r.field||r.label||'')}">${esc(r.field||r.label||'(整个文件)')}</div>
    ${vals}${ctx}
    <button type="button" class="sm danger" data-pending-revert="${esc(r.id)}" title="撤销这一条：该字段回到原值，不再写入游戏">撤销</button>
  </div>`;
}
function renderPendingPanel(j){
  PENDING=j;
  const dlg=$('#dlg');
  const rows=(j&&j.rows)||[];
  const groups=pendingGroups(rows);
  const dirtyFiles=Object.values((j&&j.dirty)||{}).reduce((a,b)=>a+((b&&b.length)||0),0);
  // Mod/ 目录（跨国/自定义副本）的待生效条数单独算：j.count 里也含它，先扣掉再校准 appliedChanges，
  // 否则会把 Mod 改动重复计进「内存改动」。
  const modsInfo=(j&&j.mods)||{};
  const modsN=modsInfo.pending? Math.max(1, Number(modsInfo.value||modsInfo.count||0)||1) : 0;
  const modsBanner=modsInfo.pending
    ? `<div class="alert info">另有 <b>${modsN}</b> 项「跨国 / 自定义副本」已写入 <code>Mod/wt_cross_nation</code>
        （不进内存容器）：不需要安装，<b>完全退出游戏再启动</b>时游戏会自动 prepare_mods + 重建资源后生效。</div>`
    : '';
  // 徽章按「条数」计数，明细按「字段处数」计数：打开预览时用服务端的字段数校准，
  // 免得玩家看到「已改 2 项」点开却是 3 处。
  if(j&&typeof j.count==='number'){
    appliedChanges=Math.max(0, Number(j.count||0)-modsN, dirtyFiles);
    updateDirtyBadge();
  }
  const body=rows.length
    ? `<div class="pending-list">${groups.map(g=>`
        <details class="pending-file" open>
          <summary><span>${esc(g.label||g.path)}</span>
            <span class="cnt">${g.rows.length} 处</span>
            <span class="mono" title="${esc(g.container+'/'+g.path)}">${esc(g.container)}/${esc(g.path)}</span></summary>
          ${g.rows.map(pendingRowHtml).join('')}
        </details>`).join('')}</div>`
    : (dirtyFiles
        ? `<div class="pending-empty">已登记 ${dirtyFiles} 个待写文件，但没有比出字段级差异（可能是「同值重写/类型改写」）。可以点「全部撤销」清掉。</div>`
        : '<div class="pending-empty">没有待写入的改动（内存里是干净的原数据）</div>');
  const note=(j&&j.truncated)
    ? '<div class="pending-note">改动太多，每个文件只显示前 2000 条（其余仍在内存里，可用「全部撤销」丢弃）。</div>' : '';
  dlg.innerHTML=`<h3>待写入改动预览 <span class="badge ${rows.length?'warn':''}">${rows.length} 处</span>
      <span class="sub">${groups.length} 个文件 · 安装前会写进游戏的全部改动</span></h3>
    <div class="pending-summary">逐字段对比「游戏归档原值 → 内存新值」。每条都能单独撤销（只改内存，不碰游戏文件）；撤销后该字段回原值，对应文件也会从待安装列表里消失。</div>
    ${modsBanner}
    ${body}${note}
    <div class="foot">
      <button type="button" class="ghost hdr-danger" id="btnPendingRevertAll" title="丢弃全部内存改动，重新读取游戏归档（约 6 秒）">全部撤销</button>
      <button type="button" class="ghost" data-close>关闭</button>
    </div>`;
  dlg.classList.add('open'); dlg.classList.add('wide');
  $('#mask').classList.add('open');
  $$('#dlg button[data-close]').forEach(b=>b.onclick=closeDlg);
  $$('#dlg button[data-pending-revert]').forEach(b=>b.onclick=()=>revertPendingOne(b.dataset.pendingRevert,b));
  const ra=$('#btnPendingRevertAll'); if(ra) ra.onclick=revertPendingAll;
}
async function openPendingPanel(){
  const dlg=$('#dlg');
  dlg.innerHTML='<h3>待写入改动预览</h3><div class="pending-summary">正在读取本次内存改动…'
    +'（大型全局表如 <code>config/wpcost.blk</code> 首次逐字段比对照需要几秒）</div>';
  dlg.classList.add('open'); dlg.classList.remove('wide');
  $('#mask').classList.add('open');
  try{ if((await flushPendingEdits())===false) return; }catch(e){}
  const j=await api('/api/pending');
  if(j&&j.error){
    dlg.innerHTML='<h3>待写入改动预览</h3><div class="alert">'+esc(j.error)+'</div>'
      +'<div class="foot"><button type="button" class="ghost" data-close>关闭</button></div>';
    $$('#dlg button[data-close]').forEach(b=>b.onclick=closeDlg);
    return;
  }
  renderPendingPanel(j);
}
async function revertPendingOne(id,btn){
  if(btn){ btn.disabled=true; btn.textContent='撤销中…'; }
  const j=await post('/api/pending',{action:'revert',id});
  if(j&&j.error){
    toast('撤销失败：'+esc(j.error),6000,true);
    if(btn){ btn.disabled=false; btn.textContent='撤销'; }
    return;
  }
  appliedChanges=Math.max(0,Number(j.count)||0);   // 用服务端剩余条数校准徽章
  updateDirtyBadge();
  await refreshAfterPendingChange();
  const pj=await api('/api/pending');
  renderPendingPanel((pj&&!pj.error)?pj:{rows:[],files:0,truncated:false});
  toast('已撤销这一条改动',2600);
}
async function revertPendingAll(){
  if(!confirm('全部撤销本次所有内存改动？\n（不会改动游戏文件；会重新读取游戏归档，约 6 秒）')) return;
  const b=$('#btnPendingRevertAll'); if(b){ b.disabled=true; b.textContent='撤销中…'; }
  const j=await post('/api/reload',{});
  if(j&&j.error){
    toast('全部撤销失败：'+esc(j.error),7000,true);
    if(b){ b.disabled=false; b.textContent='全部撤销'; }
    return;
  }
  appliedChanges=0; dirtySeeded=true;
  updateDirtyBadge();
  await refreshAfterPendingChange();
  const pj=await api('/api/pending');
  if(pj&&!pj.error) renderPendingPanel(pj); else closeDlg();
  toast('已丢弃全部内存改动',4000);
}
/* 撤销后把页面上的旧值换回内存里的新值（保持当前载具 / 页签 / 弹药视图不变） */
async function refreshAfterPendingChange(){
  try{ UNIT_CACHE.clear(); }catch(e){}
  // B6：撤销后内存树整体回退了 → 对比器/挂架/3D 的缓存一起失效
  AMMO_CAT=null; RACK_LIB=null; CMP_LIB=null; CMP_POOL=[]; V3=null; V3SHOWN=null;
  if(mode==='ammo'){
    try{ await renderAmmoCatalog(); }catch(e){}
  }else if(curUnit){
    try{ await refetchData(); renderTab(); updateCrumbs(); }catch(e){}
  }
  updateDirtyBadge();
}


/* ==================================================================== 全局弹药管理视图（新增：搜索栏右侧「载具 / 弹药」滑块开关） */
let mode='vehicle';        // 'vehicle' | 'ammo' | 'mod'
let AMMO_CAT=null;         // /api/ammo-catalog 缓存
let RACK_LIB=null;         // /api/rack-library 缓存（蛋巢/挂架容器）
let MOD_ONLY=false;        // 只看「玩家自制武器」
let BOMB_FILTER='all';     // 炸弹目录细分筛选：all / iron / guided / cluster / rocket / nuke / depth
const BOMB_FLAG_CN={cluster:'集束弹',rocket:'火箭助推',nuke:'核弹',depth:'深水炸弹'};

async function setMode(m){
  if(m===mode) return;
  if((await flushPendingEdits())===false) return;   // B1：写失败 → 不切模式（输入保留 + 常驻错误条）
  {
    mode=m;
    const v=m==='vehicle';
    MOD_ONLY=(m==='mod');
    /* 顶栏的模式切换已移除，「切窗口」只走左侧 #rail；这里保留同步并做空值保护 */
    $('#modeVehicle')?.classList.toggle('on',v);
    $('#modeMod')?.classList.toggle('on',m==='mod');
    $('#modeAmmo')?.classList.toggle('on',m==='ammo');
    $('#modeVehicle')?.setAttribute('aria-selected',String(v));
    $('#modeMod')?.setAttribute('aria-selected',String(m==='mod'));
    $('#modeAmmo')?.setAttribute('aria-selected',String(m==='ammo'));
    $('#q').placeholder=v?'搜索载具名或 ID…':'搜索弹药名 / 国别 / 类型…';
    $('#q').value=''; FILTER.q='';
    /* 视图切换（科技树/列表）是载具视图的唯一入口：在弹药/自制模式下也常驻，
       点它即回到载具模式；左侧图标栏只保留「弹药 / 自制」等模式与动作入口 */
    const vs=$('#viewSwitch');
    if(vs) vs.style.display='';
    if(v){
      if(curUnit) openUnit(curUnit);
      else showTree();
    }else{
      setView('ammo');
      renderAmmoCatalog();
    }
    if(typeof syncRail==='function') syncRail();
    _saveState();
  }
}

/* 一级栏目图标栏：载具/弹药/自制切换模式，跨国/备份/设置复用已有弹窗 */
function syncRail(){
  let act='vehicle';
  if(typeof MOD_ONLY!=='undefined'&&MOD_ONLY) act='mod';
  else if(typeof mode!=='undefined'&&mode==='ammo') act='ammo';
  $$('#rail .rail-btn').forEach(b=>{
    const on=b.dataset.rail===act;
    b.classList.toggle('on',on);
    // 无障碍：当前一级栏目用 aria-current 标出（窄屏纯图标时尤其依赖它）
    if(on) b.setAttribute('aria-current','page'); else b.removeAttribute('aria-current');
  });
}
$$('#rail .rail-btn').forEach(b=>b.onclick=()=>{
  const r=b.dataset.rail;
  if(r==='vehicle'||r==='ammo'||r==='mod'){ setMode(r); }
  else if(r==='cross'){ const e=$('#btnCross'); if(e) e.click(); }
  else if(r==='backup'){ const e=$('#btnBackups'); if(e) e.click(); }
  else if(r==='setting'){ if(typeof openSettingsDialog==='function') openSettingsDialog(); }
  setTimeout(syncRail, 50);
});

/* 科技树全屏：点载具跳到详情，返回按钮回科技树 */
function setView(v){
  document.body.classList.remove('view-tree','view-detail','view-ammo');
  if(v) document.body.classList.add('view-'+v);
}
function showTree(){
  curUnit=null;
  setView(VIEW==='list'?null:'tree');       // 列表模式保持左右分栏，科技树模式全屏
  renderUnits();
  if(VIEW==='list'){ $('#crumbs').innerHTML='<b>未选载具</b>'; }
  _saveState();
}
function showDetail(){
  // 列表模式：左侧栏保持可见，详情显示在右侧修改区；只有科技树模式才整页切到详情
  if(VIEW==='tree') setView('detail');
}

/* ---------------- 弹药卡片分批渲染 ----------------
 * 2265 条弹药一次性 innerHTML + 逐卡绑 onclick 会让主线程卡住几百毫秒（用户实测「卡」）。
 * 现在每个大类/小类先画 AMMO_PAGE 张，其余挂「显示更多」，点了按 requestAnimationFrame
 * 分帧追加（每帧 120 张），首屏立刻可交互；追加出来的卡片由 #tabbox 上的事件委托接管。
 */
const AMMO_PAGE=36;
let _ammoMore=new Map();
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

/* ── 弹药/武器 → 卡片抽屉分类（挂载相关对话框共用）──────────────────────────
   以前是"不是火箭/导弹/副油箱的一律算炸弹"，结果吊舱、鱼雷、干扰弹全被塞进「炸弹」抽屉
   （玩家一眼就看出来放错大类）。现在按 weapon_category 精确映射，并把干扰弹单列。 */
const AMMO_PICK_CATS=[
  {id:'bomb',        cn:'炸弹',       icon:'💣'},
  {id:'guided_bomb', cn:'制导炸弹',   icon:'🎯'},
  {id:'rocket',      cn:'火箭弹',     icon:'🚀'},
  {id:'missile',     cn:'炮射导弹 / 导弹', icon:'🚀'},   // ② atgm/agm/aam/missile 统一一栏，不再混进炮弹
  {id:'mod_apfsds',  cn:'玩家自制钢针', icon:'🧪'},        // ④ 自制 apds_fs 钢针单独一栏
  {id:'targeting_pod',cn:'瞄准吊舱',  icon:'🔭'},
  {id:'gunpod',      cn:'机枪机炮吊舱', icon:'🔫'},
  {id:'torpedo',     cn:'鱼雷',       icon:'🐟'},
  {id:'tank',        cn:'副油箱',     icon:'⛽'},
  {id:'cm',          cn:'干扰弹 / 反制', icon:'🧨'},
  {id:'mod',         cn:'玩家自制武器', icon:'🧪'},
];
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

/* 点卡片 → 跳到该弹药的专属修改界面（在 #tabbox 里整页渲染，保存逻辑仍读 #tabbox） */
let _ammoScroll=0;   // 进入弹药编辑器前，记住弹药列表的滚动位置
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

/* ==================================================================== 弹药 / 弹道对比器（只读）
 * 用户需求：把 2~4 发弹药的弹道/穿深并排对比（不改任何数据），能拖入射角；正好 2 发时出柱状对比。
 * 数据来源全是 GET（只读）：
 *   /api/ammo-library       → 全局炮弹（炮文件按 bulletType 归类：口径/弹重/初速/装药）
 *   /api/ammo-catalog       → 导弹/炸弹/火箭/鱼雷/吊舱（国别、dragCx、装药）
 *   /api/ammo-detail?blk=…  → 单份武器 blk 的完整明细（Cx / 德马尔系数 / 钢针 LO 参数 / 角度预设 / 使用者）
 * 本区块绝不调 /api/save、不产生任何 change kind、不写 aces —— 纯查询。 */
let CMP_LIB=null;                 // /api/ammo-library 缓存（炮弹全集）
let CMP_POOL=[];                  // 可选弹药池（炮弹 + 目录弹药）
let CMP_CHARTS=[];                // 本次渲染的折线图数据（悬停读数用，renderCmpBody 每次重建）
let CMP_LINEDIFFS=[];             // 本次渲染的折线差值图数据
let CMP_SLOPE=null;             // /api/slope-effect 游戏斜穿表
let CMP_DIFF_ON={};               // 折线图「显示差值 A−B」勾选状态（按图标题持久）
let CMP_KLINE=null;               // 本次渲染的 K 线数据（A/B/距离/系数）
const CMP_MAX=4;
let CMP={sel:[],angle:0,q:'',dist:0,recs:new Map(),loading:new Set(),penMixed:false,surfMode:'3d',gridN:13,barW:4,yaw3d:null,targetArmor:100,kline:true,
  step:'country',ccode:'',ccn:'',vq:'',vkind:'all',vsort:'rank',vlimit:48,
  unit:null,unitFilter:null,unitAll:false};
const CMP_DIST_CAP=10000;         // 距离滑块上限（m）：再远 hitpower 也只有 10km 档
const CMP_COLORS=['#3b82f6','#f97316','#10b981','#a855f7'];
function cmpSeriesColor(i){ return CMP_COLORS[i%CMP_COLORS.length]; }
let cmpRAF=0;
/* 拖动距离滑块时用 rAF 合并重绘（每次都重建 4~5 张 SVG，合并后不卡） */
function scheduleCmpBody(){
  if(typeof requestAnimationFrame==='function'){
    if(cmpRAF) return;
    cmpRAF=requestAnimationFrame(()=>{ cmpRAF=0; renderCmpBody(); });
  }else{
    renderCmpBody();
  }
}
const CMP_COUNTRY_FULL={德:'德国',苏:'苏联',美:'美国',英:'英国',日:'日本',中:'中国',意:'意大利',
  法:'法国',瑞:'瑞典',以:'以色列'};
function cmpNum(v){ if(v===null||v===undefined||v==='') return null; const n=+v; return isFinite(n)?n:null; }
function cmpFirstNum(list){ for(const v of (list||[])){ const n=cmpNum(v); if(n!=null) return n; } return null; }
function cmpN(v,dp){
  const n=cmpNum(v);
  if(n==null) return '—';
  let s=n.toFixed(dp==null?2:dp);
  if(s.indexOf('.')>=0) s=s.replace(/0+$/,'').replace(/\.$/,'');
  return s;
}
/* 弹链名里常带国别缩写（100mm_ussr_BR412D / 37mm_us_M4），据此给炮弹一个粗略国别 */
function cmpCountryOfBelt(belt){
  for(const t of String(belt||'').split('_')){
    const ab=COUNTRY_ABBR[t.toLowerCase()];
    if(ab) return CMP_COUNTRY_FULL[ab]||ab;
  }
  return '';
}
/* 参考穿深：钢针有 lanzOdermatt* → 用工具里已有的 LO 公式（mm 估算）；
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
/* ---------------- 距离相关的真实数据：bullet/hitpower（命中威力按距离折减）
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
/* 某距离的命中威力系数（线性插值；超出末端取末端值） */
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
/* 单发弹的最大有效距离：bullet/maxDistance，没有就用 hitpower 最远档，兜底 2000m */
function cmpMaxDistOf(rec){
  const md=cmpNum(rec&&rec.maxDistance);
  const hp=cmpHitpoints(rec);
  const hd=hp.length?hp[hp.length-1].d:null;
  const v=Math.max(md==null?0:md, hd==null?0:hd, 0);
  return v>0?Math.min(v,CMP_DIST_CAP):0;
}
/* 当前选中弹药的距离轴上限（取最远的那发，向上取整到 500m） */
function cmpDistMax(cols){
  let m=0;
  for(const r of (cols||[])) m=Math.max(m,cmpMaxDistOf(r));
  if(!(m>0)) m=2000;
  return Math.max(500,Math.min(CMP_DIST_CAP,Math.ceil(m/500)*500));
}
/* 简化质点弹道（只用于「谁更平直」的示意，不是游戏内弹道）：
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
let CMP_LIB_ERR='';      // /api/ammo-library 不可用的原因（给界面看）
let CMP_LIB_REASON='';   // 服务端给的 reason：game_running / archive_unreadable / …
let CMP_LIB_STALE=false; // 用的是「上次成功缓存」（服务端降级时标记）
async function ensureCmpPool(force){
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
function cmpCandList(){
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
/* 弹药图标（游戏原版 UI 图集 gameuiskin）：bulletType 精确命中，否则按弹种子类型退化为 <sub>_tank */
function cmpIcon(e){
  const bt=String((e&&e.bulletType)||'').trim();
  if(!bt) return '<span class="cmp-ai"></span>';
  const sub=String((e&&e.subId)||'').trim();
  return '<img class="cmp-ai" alt="" loading="lazy" src="/api/ammoicon/'+encodeURIComponent(bt)+
    (sub?'?sub='+encodeURIComponent(sub):'')+'"'+
    ' onerror="this.style.visibility=\'hidden\'">';
}
function renderCmpCands(){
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
  }).join('')||'<div style="padding:8px 4px;color:var(--dim);font-size:12px">没有匹配的弹药</div>';
  const cnt=$('#cmp_cnt');
  if(cnt){
    const uf=(CMP.unitFilter&&!CMP.unitAll)?CMP.unitFilter:null;
    if(uf && uf.hit) cnt.textContent='该车弹药 '+list.length+' 发'+(list.length>=80?'（前 80）':'');
    else if(uf && !uf.hit) cnt.textContent='未过滤（本车无炮弹数据）· 列表 '+list.length+
      (list.length>=80?'+':'')+' 条 / 共 '+CMP_POOL.length+' 条';
    else cnt.textContent='匹配 '+list.length+(list.length>=80?'+':'')+' 条 / 共 '+CMP_POOL.length+' 条';
  }
}
function renderCmpSel(){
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
function cmpAngleBar(){
  return '<div class="cmp-bar cmp-ctl">'+
    '<b style="font-size:12.5px" title="着角从法线算；斜穿按游戏 slope_effect 表（有目标厚度）">入射角</b>'+
    '<input type="range" id="cmp_ang" min="0" max="90" step="0.5" value="'+CMP.angle+'" aria-label="入射角（度）">'+
    '<input type="number" id="cmp_angn" min="0" max="90" step="0.5" value="'+CMP.angle+'" aria-label="入射角（可直接输入，0~90 度）" title="可直接输入任意角度（0~90°，支持小数）">'+
    '<b id="cmp_angv" style="font-size:13px;color:var(--acc);min-width:36px;display:inline-block">'+CMP.angle+'°</b>'+
    '<span style="width:1px;height:18px;background:var(--line);margin:0 4px"></span>'+
    '<b style="font-size:12.5px" title="目标 RHA 厚度：决定口径/厚度比 x；斜穿/转正表按它取">目标装甲</b>'+
    '<input type="number" id="cmp_armor" min="10" max="500" step="5" value="'+(cmpNum(CMP.targetArmor)||100)+'" aria-label="目标装甲厚度（毫米）" title="目标装甲 RHA 厚度（10~500mm），自调；x=口径/厚度">'+
    '<span style="font-size:11.5px;color:var(--dim)">mm</span>'+
    '<span class="hint" style="font-size:11.5px">斜穿走游戏 <b>slope_effect</b> 表（没有该表的弹回退 cos）；目标厚度决定口径/厚度比</span>'+
    '</div>';
}
/* 距离滑块（0 ~ 该组弹药的最大有效距离）：驱动「当前距离」穿深、角度折线、K 线柱高。
 * 初始上限先给 10000，选中弹药后由 syncCmpDistUI() 改成这组弹药的实际最远距离；
 * 右边的数字框可直接输入任意距离（滑块按 25m 步进只是方便拖）。 */
function cmpDistBar(){
  return '<div class="cmp-bar cmp-ctl" style="margin-top:8px;border-top:1px solid var(--line);padding-top:8px">'+
    '<b style="font-size:12.5px" title="按每发弹的 hitpower 命中威力系数沿距离折减">距离</b>'+
    '<input type="range" id="cmp_dist" min="0" max="'+CMP_DIST_CAP+'" step="10" value="'+Math.round(CMP.dist||0)+'" aria-label="交战距离（米）">'+
    '<input type="number" id="cmp_distn" min="0" max="'+CMP_DIST_CAP+'" step="10" value="'+Math.round(CMP.dist||0)+'" aria-label="交战距离（可直接输入，米）" title="可直接输入任意距离（0~'+CMP_DIST_CAP+' m）">'+
    '<b id="cmp_distv" style="font-size:13px;color:var(--acc);min-width:56px;display:inline-block">'+Math.round(CMP.dist||0)+' m</b>'+
    '<span class="hint" style="font-size:11.5px">按每发弹的 hitpower 命中威力系数沿距离折减（0m = 标称穿深；没有 hitpower 的弹按不衰减处理并标注）</span>'+
    '</div>';
}
/* 把距离轴上限同步到滑块（选中的弹变了 → 上限跟着变） */
function syncCmpDistUI(dmax){
  const el=$('#cmp_dist');
  if(el){
    el.max=String(dmax);
    el.value=String(Math.round(CMP.dist));
  }
  const num=$('#cmp_distn');
  if(num){ num.max=String(dmax); num.value=String(Math.round(CMP.dist)); }
  const lbl=$('#cmp_distv');
  if(lbl) lbl.textContent=Math.round(CMP.dist)+' m';
}
/* 一条池条目 + 明细 → 单列数据（统一炮弹/目录两种来源的字段名） */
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
async function addCmpSel(key){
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
function delCmpSel(key){
  const i=CMP.sel.indexOf(key);
  if(i<0) return;
  CMP.sel.splice(i,1);
  renderCmpSel(); renderCmpCands(); renderCmpBody();
}
/* 角度滑块拖动：只改「等效穿深」这一行 + 高亮，不重画整页（保留搜索框焦点）。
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
function cmpBest(row){
  const vals=row.cells.map(c=>c.val).filter(v=>v!=null&&isFinite(v));
  if(!vals.length) return null;
  return row.better==='min'?Math.min.apply(null,vals):Math.max.apply(null,vals);
}
function cmpRowHtml(row){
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
function cmpNumRow(label,unit,vals,dp,better){
  return {label:unit?label+'（'+unit+'）':label,better:better||null,
    cells:(vals||[]).map(v=>{
      const n=cmpNum(v);
      return n==null?{html:'—',val:null}:{html:cmpN(n,dp),val:n};
    })};
}
function cmpTextRow(label,list){
  return {label,cells:(list||[]).map(h=>({html:h,val:null}))};
}
/* K 线图（纯 SVG，无第三方库）：横轴入射角 0~90°（每 10° 一组），纵轴参考穿深；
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
/* 柱状对比区块（常驻）：勾选框 + 条件提示 + 图 */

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
function cmpSlopePreset(rec){ return (rec&&rec.proj&&rec.proj.slopeEffectPreset)||''; }
function cmpSlopeGroups(preset){ return (CMP_SLOPE&&CMP_SLOPE.presets)?CMP_SLOPE.presets[preset]:null; }
function cmpSlopeM(rec,thetaDeg){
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
function cmpSlopeModel(rec,thetaDeg){
  const M=cmpSlopeM(rec,thetaDeg);
  if(!(M>0)) return null;
  const th=Math.max(0,Math.min(90,cmpNum(thetaDeg)||0));
  const eff=Math.acos(Math.min(1,1/M))*180/Math.PI;
  return {M,eff,delta:th-eff,k:(1/M)/Math.max(1e-9,Math.cos(th*Math.PI/180)),
          preset:cmpSlopePreset(rec)};
}
/* 某个记录在着角 θ 下的穿深（游戏表 M）；没有 slopeEffectPreset 时回退纯几何 cos */
function cmpPenAt(rec,basePen,thetaDeg){
  const m=cmpSlopeModel(rec,thetaDeg);
  if(m&&m.M>0) return basePen/m.M;
  return basePen*Math.cos((cmpNum(thetaDeg)||0)*Math.PI/180);
}

function cmpKlineSection(cols,dist){
  const two=(cols||[]).length===2;
  const on=!!CMP.kline;
  let body='';
  if(!two){
    body='<div class="cmp-note">只有两种炮弹对比时可用（当前 '+(cols||[]).length+' 发）。'+
      '再多选/少选都会切到对比表，那里照样能看穿深。'+
      (on?'':' 另外「显示柱状对比」现在是关闭状态。')+'</div>';
  }else if(!on){
    body='<div class="cmp-note">已关闭「显示柱状对比」——勾上右上角的复选框即可画图（其余图表不受影响）。</div>';
  }else{
    body=cmpKlineBody(cols[0],cols[1],dist);
  }
  return '<div class="cmp-sect"><h4>柱状对比 · 差值（入射角） <span class="sub">'+
    ((two&&on)?('当前距离 '+Math.round(dist)+' m · 每 10° 一组 · 下附 A − B 差值曲线'):'两种炮弹对比时可用')+
    '</span><span class="sp"></span>'+
    '<label class="cmp-kl" title="勾选后，正好选 2 发对比时才画柱状对比"><input type="checkbox" data-cmp-kl="1"'+
    (on?' checked':'')+'> 显示柱状对比</label></h4>'+body+'</div>';
}
function cmpKlineBody(a,b,dist){
  const pa0=cmpPen(a),pb0=cmpPen(b);
  const ca=cmpCoefAt(a,dist), cb=cmpCoefAt(b,dist);
  const pa=pa0?{v:pa0.v*ca.coef,src:pa0.src,tip:pa0.tip}:null;
  const pb=pb0?{v:pb0.v*cb.coef,src:pb0.src,tip:pb0.tip}:null;
  const legend='<div class="cmp-legend"><span><i style="background:#3b82f6"></i>A · '+esc(a.label)+'</span>'+
    '<span><i style="background:#f97316"></i>B · '+esc(b.label)+'</span>'+
    '<span style="color:var(--dim)">距离 '+Math.round(dist)+' m（hitpower ×'+cmpN(ca.coef,2)+' / ×'+cmpN(cb.coef,2)+'）</span></div>';
  if(!pa||!pb){
    const who=[!pa?esc(a.label):'',!pb?esc(b.label):''].filter(Boolean).join('、');
    return legend+
      '<div class="cmp-note">柱状对比跳过：'+who+
      ' 没有可算的参考穿深（钢针 LO 参数或德马尔系数），上面的对比表照常看。</div>';
  }
  const angles=[];
  for(let x=0;x<=90;x+=10) angles.push(x);
  const ymax=cmpNiceMax(Math.max(pa.v,pb.v));
  const ydp=ymax<10?2:(ymax<100?1:0);
  const W=720,H=242,ml=48,mr=12,mt=16,mb=40;
  const pw=W-ml-mr, ph=H-mt-mb, slot=pw/angles.length, bw=Math.max(7,slot*0.30);
  const Y=v=>mt+ph-(v/ymax)*ph;
  let g='';
  for(let k=0;k<=4;k++){
    const v=ymax*k/4;
    g+='<line x1="'+ml+'" y1="'+Y(v).toFixed(1)+'" x2="'+(W-mr)+'" y2="'+Y(v).toFixed(1)+
      '" stroke="currentColor" stroke-opacity=".13"/>'+
      '<text x="'+(ml-6)+'" y="'+(Y(v)+3).toFixed(1)+'" text-anchor="end" font-size="9" fill="currentColor" fill-opacity=".6">'+
      cmpN(v,ydp)+'</text>';
  }
  angles.forEach((x,i)=>{
    const cx=ml+slot*i+slot/2;
    const va=cmpPenAt(a,pa.v,x), vb=cmpPenAt(b,pb.v,x);
    const xa=cx-bw-1, xb=cx+1;
    // 90° 时几何近似正好 0；给 1.2px 底座，避免整组「消失」看不出有这个角度档
    const hA=Math.max(1.2,mt+ph-Y(va)), hB=Math.max(1.2,mt+ph-Y(vb));
    g+='<rect x="'+xa.toFixed(1)+'" y="'+(mt+ph-hA).toFixed(1)+'" width="'+bw.toFixed(1)+
      '" height="'+hA.toFixed(1)+'" rx="1" fill="#3b82f6"/>';
    g+='<rect x="'+xb.toFixed(1)+'" y="'+(mt+ph-hB).toFixed(1)+'" width="'+bw.toFixed(1)+
      '" height="'+hB.toFixed(1)+'" rx="1" fill="#f97316"/>';
    if(va>vb+1e-9){
      g+='<text x="'+(xa+bw/2).toFixed(1)+'" y="'+(Y(va)-3).toFixed(1)+
        '" text-anchor="middle" font-size="8" fill="#3b82f6">▲</text>';
    }else if(vb>va+1e-9){
      g+='<text x="'+(xb+bw/2).toFixed(1)+'" y="'+(Y(vb)-3).toFixed(1)+
        '" text-anchor="middle" font-size="8" fill="#f97316">▲</text>';
    }
    g+='<text x="'+cx.toFixed(1)+'" y="'+(mt+ph+13).toFixed(1)+
      '" text-anchor="middle" font-size="9" fill="currentColor" fill-opacity=".68">'+x+'°</text>';
  });
  g+='<line x1="'+ml+'" y1="'+(mt+ph)+'" x2="'+(W-mr)+'" y2="'+(mt+ph)+
    '" stroke="currentColor" stroke-opacity=".4"/>';
  // 当前入射角标记（拖角度滑块时这根线会跟着动）
  const cang=Math.max(0,Math.min(90,CMP.angle||0));
  const cangX=ml+(cang/90)*pw;
  g+='<line x1="'+cangX.toFixed(1)+'" y1="'+mt+'" x2="'+cangX.toFixed(1)+'" y2="'+(mt+ph)+
    '" stroke="#ef4444" stroke-opacity=".85" stroke-dasharray="4 3"/>'+
    '<text x="'+cangX.toFixed(1)+'" y="'+(mt-4)+'" text-anchor="middle" font-size="9" fill="#ef4444">'+
    '当前 '+cmpN(cang,1)+'°</text>';
  g+='<text x="'+(ml+pw/2).toFixed(1)+'" y="'+(H-5)+
    '" text-anchor="middle" font-size="10" fill="currentColor" fill-opacity=".7">入射角（每组两根：左=A 右=B，▲ = 该角度更强者）</text>';
  const cym=(mt+ph/2).toFixed(1);
  g+='<text x="12" y="'+cym+'" text-anchor="middle" font-size="10" fill="currentColor" fill-opacity=".7" transform="rotate(-90 12 '+cym+')">参考穿深</text>';
  const note=(pa.src===pb.src)
    ? ('斜穿按 '+(CMP_SLOPE?'游戏 <b>slope_effect</b> 表（目标装甲 '+cmpN(CMP.targetArmor,0)+'mm）':'几何 cos')+
       '：等效穿深 = 标称 × hitpower系数('+Math.round(dist)+'m) ÷ M(角度)。M 随角度/口径-厚度比变化，'+
       '所以两发弹的比值会随角度变，不是简单一起乘 cos。')
    : '⚠ 两发弹的穿深来源不同（一发是 LO 估算毫米、一发是德马尔相对指数），柱高不能直接当毫米互比，只看同一发随角度的下降趋势。';
  CMP_KLINE={pa,pb,dist,labelA:a.label,labelB:b.label,W,H,ml,mr,mt,mb,ymax,
    recA:a,recB:b,
    srcA:pa.src,srcB:pb.src,
    coefA:ca.coef,coefB:cb.coef};
  return legend+
    '<div class="cmp-chart cmp-kline" data-cmp-kline="1">'+
      '<svg viewBox="0 0 '+W+' '+H+'" role="img" aria-label="入射角与参考穿深柱状对比（A/B 两种颜色并排柱）">'+g+'</svg>'+
      '<div class="cmp-chart-tip"></div>'+
    '</div>'+
    cmpKlineDiffHtml(a,b,dist)+
    '<div class="cmp-note">'+esc(note)+'</div>';
}
/* K 线图下方附加：A − B 差值曲线（两条曲线接近时看差异用）。
 * 纵轴按最大差值自动放大，0 线以上 = A 更厚、0 线以下 = B 更厚；同源穿深才有单位意义。 */
function cmpKlineDiffHtml(a,b,dist){
  const pa0=cmpPen(a), pb0=cmpPen(b);
  if(!pa0||!pb0) return '';
  const ca=cmpCoefAt(a,dist).coef, cb=cmpCoefAt(b,dist).coef;
  const va0=pa0.v*ca, vb0=pb0.v*cb;
  const pts=[];
  let maxAbs=0;
  for(let ang=0;ang<=90;ang+=5){
    const va=cmpPenAt(a,va0,ang), vb=cmpPenAt(b,vb0,ang);
    const dv=va-vb;
    pts.push({x:ang,y:dv});
    maxAbs=Math.max(maxAbs,Math.abs(dv));
  }
  const ymax=cmpNiceMax(Math.max(maxAbs,1e-6));
  const W=720,H=168,ml=52,mr=14,mt=14,mb=32;
  const pw=W-ml-mr, ph=H-mt-mb;
  const X=v=>ml+(v/90)*pw;
  const Y=v=>mt+ph/2-(v/ymax)*(ph/2);
  let g='';
  [-ymax,0,ymax].forEach(v=>{
    g+='<line x1="'+ml+'" y1="'+Y(v).toFixed(1)+'" x2="'+(W-mr)+'" y2="'+Y(v).toFixed(1)+
      '" stroke="currentColor" stroke-opacity="'+(v===0?'.35':'.13')+'"/>'+
      '<text x="'+(ml-6)+'" y="'+(Y(v)+3).toFixed(1)+'" text-anchor="end" font-size="9" fill="currentColor" fill-opacity=".6">'+
      cmpN(v,Math.abs(v)<10?2:(Math.abs(v)<100?1:0))+'</text>';
  });
  [0,22.5,45,67.5,90].forEach(v=>{
    g+='<line x1="'+X(v).toFixed(1)+'" y1="'+mt+'" x2="'+X(v).toFixed(1)+'" y2="'+(mt+ph)+
      '" stroke="currentColor" stroke-opacity=".06"/>'+
      '<text x="'+X(v).toFixed(1)+'" y="'+(mt+ph+13)+'" text-anchor="middle" font-size="9" fill="currentColor" fill-opacity=".68">'+v+'°</text>';
  });
  const d='M'+pts.map(p=>X(p.x).toFixed(1)+' '+Y(p.y).toFixed(1)).join(' L');
  g+='<path d="'+d+'" fill="none" stroke="#a855f7" stroke-width="1.8" stroke-linejoin="round"/>';
  // 当前角度的差值点
  const cang=Math.max(0,Math.min(90,CMP.angle||0));
  const cva=cmpPenAt(a,va0,cang), cvb=cmpPenAt(b,vb0,cang);
  const cdv=cva-cvb;
  g+='<line x1="'+X(cang).toFixed(1)+'" y1="'+mt+'" x2="'+X(cang).toFixed(1)+'" y2="'+(mt+ph)+
    '" stroke="#ef4444" stroke-opacity=".8" stroke-dasharray="4 3"/>'+
    '<circle cx="'+X(cang).toFixed(1)+'" cy="'+Y(cdv).toFixed(1)+'" r="2.8" fill="#a855f7" stroke="#fff" stroke-width="1"/>'+
    '<text x="'+(X(cang)+5).toFixed(1)+'" y="'+(Y(cdv)-5).toFixed(1)+'" font-size="9" fill="#a855f7">当前 '+cmpN(cdv,1)+'</text>';
  const cym=(mt+ph/2).toFixed(1);
  g+='<text x="12" y="'+cym+'" text-anchor="middle" font-size="10" fill="currentColor" fill-opacity=".7" transform="rotate(-90 12 '+cym+')">A − B</text>';
  return '<div class="cmp-chart cmp-kdiff" data-cmp-kdiff="1" data-w="'+W+'" data-h="'+H+
    '" data-ml="'+ml+'" data-mr="'+mr+'" data-mt="'+mt+'" data-mb="'+mb+'" data-ymax="'+ymax+'">'+
    '<div class="cmp-legend" style="margin:6px 0 2px"><span><i style="background:#a855f7"></i>差值曲线 A − B（0 以上 = A 更厚，0 以下 = B 更厚）</span>'+
      '<span style="color:var(--dim)">纵轴按最大差值放大到 ±'+cmpN(ymax,1)+'</span></div>'+
    '<svg viewBox="0 0 '+W+' '+H+'" role="img" aria-label="A−B 穿深差值曲线（入射角）">'+g+'</svg>'+
    '<div class="cmp-chart-tip"></div></div>';
}
/* ---------------- 折线图 / 曲面（全部纯 SVG，无第三方库）---------------- */
/* 通用折线画法：series=[{label,color,pts:[{x,y}],dash}] */
function cmpLineSvg(series,opt){
  opt=opt||{};
  const W=opt.w||720,H=opt.h||220,ml=52,mr=14,mt=14,mb=38;
  const pw=W-ml-mr, ph=H-mt-mb;
  const xmax=opt.xmax>0?opt.xmax:1;
  let ymax=0;
  for(const s of series) for(const p of s.pts){ if(p.y>ymax) ymax=p.y; }
  ymax=cmpNiceMax(ymax);
  const ydp=ymax<10?2:(ymax<100?1:0);
  const xdp=xmax<10?2:(xmax<100?1:0);
  const X=v=>ml+(Math.max(0,Math.min(xmax,v))/xmax)*pw;
  const Y=v=>mt+ph-(Math.max(0,Math.min(ymax,v))/ymax)*ph;
  let g='';
  for(let k=0;k<=4;k++){
    const v=ymax*k/4;
    g+='<line x1="'+ml+'" y1="'+Y(v).toFixed(1)+'" x2="'+(W-mr)+'" y2="'+Y(v).toFixed(1)+
      '" stroke="currentColor" stroke-opacity=".13"/>'+
      '<text x="'+(ml-6)+'" y="'+(Y(v)+3).toFixed(1)+'" text-anchor="end" font-size="9" fill="currentColor" fill-opacity=".6">'+
      cmpN(v,ydp)+'</text>';
  }
  for(let k=0;k<=4;k++){
    const v=xmax*k/4;
    g+='<line x1="'+X(v).toFixed(1)+'" y1="'+mt+'" x2="'+X(v).toFixed(1)+'" y2="'+(mt+ph)+
      '" stroke="currentColor" stroke-opacity=".06"/>'+
      '<text x="'+X(v).toFixed(1)+'" y="'+(mt+ph+13)+'" text-anchor="middle" font-size="9" fill="currentColor" fill-opacity=".68">'+
      cmpN(v,xdp)+'</text>';
  }
  for(const s of series){
    if(!s.pts||!s.pts.length) continue;
    const d='M'+s.pts.map(p=>X(p.x).toFixed(1)+' '+Y(p.y).toFixed(1)).join(' L');
    g+='<path d="'+d+'" fill="none" stroke="'+s.color+'" stroke-width="1.7" stroke-linejoin="round"'+
      (s.dash?' stroke-dasharray="4 3"':'')+'/>';
    const last=s.pts[s.pts.length-1];
    g+='<circle cx="'+X(last.x).toFixed(1)+'" cy="'+Y(last.y).toFixed(1)+'" r="2.1" fill="'+s.color+'"/>';
  }
  // 当前值标记线（入射角 / 距离滑块变化时能看到图里对应位置真的动了）
  if(opt.markX!=null&&isFinite(opt.markX)){
    const mx=X(opt.markX);
    g+='<line x1="'+mx.toFixed(1)+'" y1="'+mt+'" x2="'+mx.toFixed(1)+'" y2="'+(mt+ph)+
      '" stroke="#ef4444" stroke-opacity=".8" stroke-dasharray="4 3"/>'+
      '<text x="'+mx.toFixed(1)+'" y="'+(mt-4)+'" text-anchor="middle" font-size="9" fill="#ef4444">'+
      esc(opt.markLabel||('当前 '+cmpN(opt.markX,1)))+'</text>';
  }
  g+='<line x1="'+ml+'" y1="'+(mt+ph)+'" x2="'+(W-mr)+'" y2="'+(mt+ph)+
    '" stroke="currentColor" stroke-opacity=".4"/>';
  const cym=(mt+ph/2).toFixed(1);
  g+='<text x="12" y="'+cym+'" text-anchor="middle" font-size="10" fill="currentColor" fill-opacity=".7" transform="rotate(-90 12 '+cym+')">'+
    esc(opt.ylabel||'')+'</text>';
  g+='<text x="'+(ml+pw/2).toFixed(1)+'" y="'+(H-5)+'" text-anchor="middle" font-size="10" fill="currentColor" fill-opacity=".7">'+
    esc(opt.xlabel||'')+'</text>';
  return {g,W,H};
}
function cmpLegendHtml(series,sub){
  return '<div class="cmp-legend">'+series.map(s=>'<span><i style="background:'+s.color+'"></i>'+esc(s.label)+'</span>').join('')+
    (sub?'<span style="color:var(--dim)">'+esc(sub)+'</span>':'')+'</div>';
}
function cmpChartCard(title,sub,series,opt,note){
  if(!series.length) return '';
  const sv=cmpLineSvg(series,opt);
  const idx=CMP_CHARTS.length;
  CMP_CHARTS.push({title,series,opt:opt||{},w:sv.W,h:sv.H});
  const key=title;
  const diffOn=!!CMP_DIFF_ON[key];
  const diffToggle=(series.length===2)
    ?'<span class="sp"></span><label class="cmp-kl" title="在这张图下方追加 A − B 差值曲线（纵轴按最大差值放大，两发接近时也能看出差异）">'+
      '<input type="checkbox" data-cmp-diff="1" data-cmp-diff-key="'+esc(key)+'"'+(diffOn?' checked':'')+'> 显示差值 A−B</label>'
    :'';
  return '<div class="cmp-sect"><h4>'+esc(title)+' <span class="sub">'+esc(sub)+'</span>'+diffToggle+'</h4>'+
    cmpLegendHtml(series)+
    '<div class="cmp-chart" data-cmp-chart-idx="'+idx+'">'+
      '<svg viewBox="0 0 '+sv.W+' '+sv.H+'" role="img" aria-label="'+esc(title)+'">'+sv.g+'</svg>'+
      '<div class="cmp-chart-tip"></div></div>'+
    (diffOn?cmpLineDiffHtml(series,opt||{},title):'')+
    (note?'<div class="cmp-note">'+note+'</div>':'')+'</div>';
}
/* 折线图的差值曲线（同一张图的两条线 A−B）：纵轴按最大差值对称放大，0 线以上 A 更大 */
function cmpLineDiffHtml(series,opt,title){
  if(!series||series.length!==2) return '';
  const interp=(pts,x)=>{
    const ps=(pts||[]).slice().sort((a,b)=>a.x-b.x);
    if(!ps.length) return null;
    if(x<=ps[0].x) return ps[0].y;
    if(x>=ps[ps.length-1].x) return ps[ps.length-1].y;
    for(let i=1;i<ps.length;i++){
      if(x<=ps[i].x){
        const a0=ps[i-1],a1=ps[i];
        const t=(x-a0.x)/((a1.x-a0.x)||1);
        return a0.y+(a1.y-a0.y)*t;
      }
    }
    return null;
  };
  const xmax=opt.xmax>0?opt.xmax:1;
  const N=60, pts=[];
  let maxAbs=0;
  for(let k=0;k<=N;k++){
    const x=xmax*k/N;
    const a=interp(series[0].pts,x), b=interp(series[1].pts,x);
    if(a==null||b==null) continue;
    const dv=a-b;
    pts.push({x,y:dv,a,b});
    maxAbs=Math.max(maxAbs,Math.abs(dv));
  }
  if(!pts.length) return '';
  const ymax=cmpNiceMax(Math.max(maxAbs,1e-6));
  const W=opt.w||720,H=150,ml=52,mr=14,mt=14,mb=32;
  const pw=W-ml-mr, ph=H-mt-mb;
  const X=v=>ml+(Math.max(0,Math.min(xmax,v))/xmax)*pw;
  const Y=v=>mt+ph/2-(v/ymax)*(ph/2);
  let g='';
  [-ymax,0,ymax].forEach(v=>{
    g+='<line x1="'+ml+'" y1="'+Y(v).toFixed(1)+'" x2="'+(W-mr)+'" y2="'+Y(v).toFixed(1)+
      '" stroke="currentColor" stroke-opacity="'+(v===0?'.35':'.13')+'"/>'+
      '<text x="'+(ml-6)+'" y="'+(Y(v)+3).toFixed(1)+'" text-anchor="end" font-size="9" fill="currentColor" fill-opacity=".6">'+
      cmpN(v,Math.abs(v)<10?2:(Math.abs(v)<100?1:0))+'</text>';
  });
  for(let k=0;k<=4;k++){
    const v=xmax*k/4;
    g+='<line x1="'+X(v).toFixed(1)+'" y1="'+mt+'" x2="'+X(v).toFixed(1)+'" y2="'+(mt+ph)+
      '" stroke="currentColor" stroke-opacity=".06"/>'+
      '<text x="'+X(v).toFixed(1)+'" y="'+(mt+ph+13)+'" text-anchor="middle" font-size="9" fill="currentColor" fill-opacity=".68">'+
      cmpN(v,xmax<10?2:(xmax<100?1:0))+'</text>';
  }
  const d='M'+pts.map(p=>X(p.x).toFixed(1)+' '+Y(p.y).toFixed(1)).join(' L');
  g+='<path d="'+d+'" fill="none" stroke="#a855f7" stroke-width="1.8" stroke-linejoin="round"/>';
  // 当前值标记（距离/入射角滑块位置）
  if(opt.markX!=null&&isFinite(opt.markX)){
    const cx=Math.max(0,Math.min(xmax,opt.markX));
    const ca=interp(series[0].pts,cx), cb=interp(series[1].pts,cx);
    if(ca!=null&&cb!=null){
      g+='<line x1="'+X(cx).toFixed(1)+'" y1="'+mt+'" x2="'+X(cx).toFixed(1)+'" y2="'+(mt+ph)+
        '" stroke="#ef4444" stroke-opacity=".75" stroke-dasharray="4 3"/>'+
        '<circle cx="'+X(cx).toFixed(1)+'" cy="'+Y(ca-cb).toFixed(1)+'" r="2.8" fill="#a855f7" stroke="#fff" stroke-width="1"/>'+
        '<text x="'+(X(cx)+5).toFixed(1)+'" y="'+(Y(ca-cb)-5).toFixed(1)+'" font-size="9" fill="#a855f7">当前 '+cmpN(ca-cb,1)+'</text>';
    }
  }
  const cym=(mt+ph/2).toFixed(1);
  g+='<text x="12" y="'+cym+'" text-anchor="middle" font-size="10" fill="currentColor" fill-opacity=".7" transform="rotate(-90 12 '+cym+')">A − B</text>';
  const idx=CMP_LINEDIFFS.length;
  CMP_LINEDIFFS.push({series,opt,title,xmax,ymax,W,H,ml,mr,mt,mb});
  return '<div class="cmp-chart cmp-kdiff" data-cmp-lindiff="'+idx+'" data-w="'+W+'" data-h="'+H+
    '" data-ml="'+ml+'" data-mr="'+mr+'" data-mt="'+mt+'" data-mb="'+mb+'" data-ymax="'+ymax+
    '"><div class="cmp-legend" style="margin:6px 0 2px"><span><i style="background:#a855f7"></i>'+
    esc(title)+' 差值 A − B（0 以上 = A 更大）</span><span style="color:var(--dim)">纵轴按最大差值放大到 ±'+cmpN(ymax,1)+'</span></div>'+
    '<svg viewBox="0 0 '+W+' '+H+'" role="img" aria-label="'+esc(title)+' A−B 差值曲线">'+g+'</svg>'+
    '<div class="cmp-chart-tip"></div></div>';
}
/* ① 穿深随距离（真实 hitpower 折减） */
function cmpDistChart(cols){
  const dmax=cmpDistMax(cols);
  const series=[], noHit=[];
  cols.forEach((r,i)=>{
    const p=cmpPen(r);
    if(!p) return;
    const hp=cmpHitpoints(r);
    if(!hp.length) noHit.push(r.label);
    const pts=[];
    const N=48;
    for(let k=0;k<=N;k++){
      const d=dmax*k/N;
      pts.push({x:d,y:cmpPenAt(r,p.v*cmpCoefAt(r,d).coef,CMP.angle)});
    }
    series.push({label:r.label,color:cmpSeriesColor(i),pts:pts,dash:!hp.length});
  });
  if(!series.length){
    return '<div class="cmp-sect"><h4>穿深随距离</h4><div class="cmp-note">选中的弹药都没有可算的参考穿深，跳过。</div></div>';
  }
  const note='按 <b>hitpower</b> 距离系数线性插值，再按当前入射角 '+cmpN(CMP.angle,1)+'° 算斜穿：'+
    (CMP_SLOPE?('游戏 <b>slope_effect</b> 表（目标装甲 '+cmpN(CMP.targetArmor,0)+'mm；等效厚度 ×M）'):'几何 cos 近似（游戏斜穿表未加载）')+
    (noHit.length?'；虚线 = 没有 hitpower 距离数据（'+esc(noHit.join('、'))+'），只能按 0m 值画平线':'')+'。';
  return cmpChartCard('穿深随距离','0~'+Math.round(dmax)+' m · 当前角度 '+cmpN(CMP.angle,1)+'°',series,
    {xmax:dmax,xlabel:'距离（m）',ylabel:'参考穿深',markX:Math.max(0,Math.min(dmax,CMP.dist||0)),
     markLabel:'当前 '+Math.round(CMP.dist||0)+' m'},note);
}
/* ② 当前距离下：穿深随入射角 */
function cmpAngChart(cols,dist){
  const series=[];
  cols.forEach((r,i)=>{
    const p=cmpPen(r);
    if(!p) return;
    const coef=cmpCoefAt(r,dist).coef;
    const pts=[];
    for(let a=0;a<=90;a+=5) pts.push({x:a,y:cmpPenAt(r,p.v*coef,a)});
    series.push({label:r.label,color:cmpSeriesColor(i),pts:pts});
  });
  if(!series.length) return '';
  return cmpChartCard('穿深随入射角','当前距离 '+Math.round(dist)+' m',series,
    {xmax:90,xlabel:'入射角（°）',ylabel:'参考穿深',markX:CMP.angle,markLabel:'当前 '+CMP.angle+'°'},
    (CMP_SLOPE
      ?('<b>按游戏 slope_effect 表</b>（目标装甲 '+cmpN(CMP.targetArmor,0)+'mm，x=口径/厚度），不是纯 cos；图中拐点就是转正/偏转变化。')
      :'几何近似：穿深(θ) = 当前距离穿深 × cos(θ)（游戏斜穿表未加载）。'));
}
/* 转正 / 斜穿表：游戏 slope_effect 表 → M / θ_eff / Δθ / k / 斜穿后穿深 */
function cmpNormSection(cols,dist){
  if(!CMP_SLOPE) return '';
  const armor=Math.max(1,cmpNum(CMP.targetArmor)||100);
  const rows=cols.map(r=>{
    const p=cmpPen(r);
    const base=p?p.v*cmpCoefAt(r,dist).coef:null;
    const m=cmpSlopeModel(r,CMP.angle);
    const preset=cmpSlopePreset(r);
    const cal=(cmpNum(r.caliber)||0)*1000;
    const x=cal>0?cal/armor:null;
    if(!m){
      return '<tr><td>'+esc(r.label)+'</td><td class="mono">'+(preset?esc(preset):'—')+
        '</td><td>'+(x!=null?cmpN(x,2):'—')+'</td><td colspan="4" style="color:var(--dim)">无 slopeEffect 数据（HE/HEAT/ATGM 等），用几何 cos</td></tr>';
    }
    return '<tr><td>'+esc(r.label)+'</td><td class="mono">'+esc(m.preset||'—')+
      '</td><td>'+(x!=null?cmpN(x,2):'—')+'</td><td>'+cmpN(m.M,2)+
      '</td><td>'+cmpN(m.eff,1)+'°</td><td style="color:'+(m.delta>=0?'var(--ok)':'var(--warn)')+'">'+
      (m.delta>=0?'+':'')+cmpN(m.delta,1)+'°'+
      '</td><td>'+cmpN(m.k,2)+
      '</td><td>'+(base!=null?cmpN(base/m.M,1):'—')+'</td></tr>';
  }).join('');
  return '<div class="cmp-sect"><h4>转正 / 斜穿（游戏 slope_effect 表） <span class="sub">目标装甲 '+
    cmpN(armor,0)+' mm · 当前 '+cmpN(CMP.angle,1)+'° · 距离 '+Math.round(dist)+' m</span></h4>'+
    '<div class="cmp-table-wrap"><table class="cmp-table"><thead><tr>'+
    '<th>弹</th><th>slopeEffectPreset</th><th>x=口径/厚度</th><th>M（厚度倍率）</th>'+
    '<th>θ_eff</th><th>Δθ（转正角）</th><th>转正系数 k</th><th>斜穿后穿深</th></tr></thead><tbody>'+
    rows+'</tbody></table></div>'+
    '<div class="cmp-note">M = 游戏装甲厚度倍率（表角 0°=掠射、90°=垂直；着角 θ=90°−表角）；'+
    'θ_eff = acos(1/M)；Δθ = θ−θ_eff（<b>正=转正、负=转正损失/偏转</b>）；'+
    'k = (1/M)/cosθ（&gt;1 转正占优，&lt;1 转正损失）；斜穿后穿深 = 距离穿深 ÷ M。'+
    'x≥7（过穿）按 M=1；目标厚度可在顶部「目标装甲」里自调。'+
    '不同弹种的实际斜率不同，所以这里按每发的 slopeEffectPreset 分别查表，不是统一公式。</div></div>';
}
/* ③ 弹道示意（简化质点模型 → 相对炮线下坠；只比平直度） */
function cmpTrajChart(cols){
  const dmax=Math.min(cmpDistMax(cols),3000);
  const series=[], skip=[];
  cols.forEach((r,i)=>{
    const t=cmpTraj(r,dmax);
    if(!t){ skip.push(r.label); return; }
    series.push({label:r.label,color:cmpSeriesColor(i),pts:t});
  });
  if(!series.length) return '';
  const note='简化质点模型（0.5·ρ·Cx·S·v² 阻力 + 重力，0° 平射，S=π(口径/2)²，钢针用 ballisticCaliber），'+
    '<b>只用来比较谁更平直</b>，不是游戏内弹道'+
    (skip.length?'；数据缺失跳过：'+esc(skip.join('、')):'')+'。';
  return cmpChartCard('弹道示意（相对炮线下坠）','0~'+Math.round(dmax)+' m · 下坠越小越平直',series,
    {xmax:dmax,xlabel:'距离（m）',ylabel:'下坠（m）',markX:Math.max(0,Math.min(dmax,CMP.dist||0)),
     markLabel:'当前 '+Math.round(Math.max(0,Math.min(dmax,CMP.dist||0)))+' m'},note);
}
/* ④ 穿深曲面：热力图（默认）/ 3D 线框（同一组数的等距投影） */
function cmpHeatColor(t){
  t=Math.max(0,Math.min(1,t));
  const stops=[[219,234,254],[250,204,21],[185,28,28]];
  let a,b,f;
  if(t<=0.5){ a=stops[0]; b=stops[1]; f=t/0.5; }
  else { a=stops[1]; b=stops[2]; f=(t-0.5)/0.5; }
  const c=a.map((v,i)=>Math.round(v+(b[i]-v)*f));
  return 'rgb('+c.join(',')+')';
}
function cmpHeatText(t){ return t>0.62?'#ffffff':'#1b1b1b'; }
function cmpHeatmap(rec,dmax,scaleMax,amax){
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
    '" fill="none" stroke="#ef4444" stroke-width="1.8" stroke-dasharray="3 2"/>';
  return '<svg viewBox="0 0 '+W+' '+H+'" role="img" aria-label="角度×距离穿深热力图">'+g+'</svg>';
}
/* ---------- 3D 曲面 / 柱状图 / 热力图：公共投影参数 ---------- */
const CMP_YAW0=Math.atan2(0.34,0.30);   // 默认方位角（等距投影）
function cmp3dGeom(opts){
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
function cmp3dAttrs(g,dmax,scaleMax,amax){
  return 'data-na="'+g.na+'" data-nd="'+g.nd+'" data-yaw="'+g.az+'" data-w="'+g.W+'" data-h="'+g.H+
    '" data-ml="'+g.ml+'" data-mr="'+g.mr+'" data-mt="'+g.mt+'" data-mb="'+g.mb+
    '" data-dmax="'+dmax+'" data-smax="'+scaleMax+'" data-amax="'+amax+'"';
}
function cmpSurface3d(rec,dmax,scaleMax,amax,opts){
  const p0=cmpPen(rec);
  if(!p0) return '<div class="cmp-hm-na">这发没有可算的穿深，跳过曲面</div>';
  amax=cmpNum(amax); if(!(amax>0)) amax=90;
  const g0=cmp3dGeom(opts);
  const {W,H,ml,mr,mt,mb,na,nd,dx,dcx,dcy,az}=g0;
  const pw=W-ml-mr, ph=H-mt-mb, baseY=mt+ph;
  const sz=ph*0.56/(scaleMax>0?scaleMax:1);
  const X=(i,j)=>ml+i*dx+j*dcx;
  const Y=(i,j,v)=>baseY-j*dcy-v*sz;
  const vals=[];
  for(let j=0;j<nd;j++){
    const d=dmax*j/(nd-1);
    const coef=cmpCoefAt(rec,d).coef;
    const row=[];
    for(let i=0;i<na;i++) row.push(cmpPenAt(rec,p0.v*coef,amax*i/(na-1)));
    vals.push(row);
  }
  let g='';
  for(let j=0;j<nd;j++)
    g+='<path d="M'+X(0,j).toFixed(1)+' '+Y(0,j,0).toFixed(1)+' L'+X(na-1,j).toFixed(1)+' '+Y(na-1,j,0).toFixed(1)+
      '" stroke="currentColor" stroke-opacity=".10" fill="none"/>';
  for(let i=0;i<na;i++)
    g+='<path d="M'+X(i,0).toFixed(1)+' '+Y(i,0,0).toFixed(1)+' L'+X(i,nd-1).toFixed(1)+' '+Y(i,nd-1,0).toFixed(1)+
      '" stroke="currentColor" stroke-opacity=".10" fill="none"/>';
  for(let j=0;j<nd;j++){
    let d='M';
    for(let i=0;i<na;i++) d+=(i?' L':'')+X(i,j).toFixed(1)+' '+Y(i,j,vals[j][i]).toFixed(1);
    g+='<path d="'+d+'" fill="none" stroke="#3b82f6" stroke-opacity=".9" stroke-width="1.2"/>';
  }
  for(let i=0;i<na;i++){
    let d='M';
    for(let j=0;j<nd;j++) d+=(j?' L':'')+X(i,j).toFixed(1)+' '+Y(i,j,vals[j][i]).toFixed(1);
    g+='<path d="'+d+'" fill="none" stroke="#f97316" stroke-opacity=".35" stroke-width=".9"/>';
  }
  g+='<text x="'+(X(0,0)+2).toFixed(1)+'" y="'+(Y(0,0,0)+15).toFixed(1)+'" text-anchor="start" font-size="9" fill="currentColor" fill-opacity=".75">0°</text>';
  g+='<text x="'+(X(na-1,0)+2).toFixed(1)+'" y="'+(Y(na-1,0,0)+15).toFixed(1)+'" text-anchor="start" font-size="9" fill="currentColor" fill-opacity=".75">'+
    (Math.round(amax*10)/10)+'°</text>';
  g+='<text x="'+(X(0,0)-7).toFixed(1)+'" y="'+(Y(0,0,0)+4).toFixed(1)+'" text-anchor="end" font-size="9" fill="currentColor" fill-opacity=".75">0m</text>';
  g+='<text x="'+(X(0,nd-1)-7).toFixed(1)+'" y="'+(Y(0,nd-1,0)-2).toFixed(1)+'" text-anchor="end" font-size="9" fill="currentColor" fill-opacity=".75">'+
    Math.round(dmax)+'m</text>';
  g+='<text x="'+(X(0,0)).toFixed(1)+'" y="'+(Y(0,0,scaleMax)-8).toFixed(1)+'" text-anchor="middle" font-size="9" fill="currentColor" fill-opacity=".75">穿深</text>';
  // 当前值红点
  const cj=Math.max(0,Math.min(1,(CMP.dist||0)/dmax));
  const ci=Math.max(0,Math.min(1,(CMP.angle||0)/amax));
  const dc=dmax*cj, cc=cmpCoefAt(rec,dc).coef;
  const vc=cmpPenAt(rec,p0.v*cc,CMP.angle);
  const px=ml+ci*(na-1)*dx+cj*(nd-1)*dcx;
  const py=baseY-cj*(nd-1)*dcy-vc*sz;
  g+='<circle cx="'+px.toFixed(1)+'" cy="'+py.toFixed(1)+'" r="3.2" fill="#ef4444" stroke="#ffffff" stroke-width="1"/>'+
    '<text x="'+(px+5).toFixed(1)+'" y="'+(py-5).toFixed(1)+'" font-size="8.5" fill="#ef4444">当前</text>';
  return '<div class="cmp-surf3d" data-cmp3d-key="'+esc(rec.key)+'" '+cmp3dAttrs(g0,dmax,scaleMax,amax)+'>'+
    '<svg viewBox="0 0 '+W+' '+H+'" role="img" aria-label="角度×距离穿深 3D 线框曲面（可旋转，鼠标悬停读数）">'+g+'</svg>'+
    '<div class="cmp-surf3d-tip"></div></div>';
}
function cmpSurface3dOverlay(cols,dmax,scaleMax,amax,opts){
  const list=(cols||[]).filter(r=>cmpPen(r));
  if(list.length<2) return '';
  opts=opts||{};
  const big=!!opts.big;
  const W=opts.w||(big?1100:520), H=opts.h||(big?680:300);
  const ml=big?64:46, mr=big?26:16, mt=big?26:22, mb=big?40:30;
  const n=Math.max(5,Math.min(30,parseInt(CMP.gridN||13,10)||13));
  const na=n, nd=Math.max(4,Math.round(n*0.75));
  const pw=W-ml-mr, ph=H-mt-mb;
  const dx=pw*0.58/(na-1);
  const djx0=pw*0.30/(nd-1), djy0=ph*0.34/(nd-1);
  const R=Math.hypot(djx0,djy0);
  const az=(CMP.yaw3d!=null)?CMP.yaw3d:Math.atan2(djy0,djx0);
  const dcx=R*Math.cos(az), dcy=R*Math.sin(az);
  const baseY=mt+ph;
  const sz=ph*0.56/(scaleMax>0?scaleMax:1);
  const X=(i,j)=>ml+i*dx+j*dcx;
  const Y=(i,j,v)=>baseY-j*dcy-v*sz;
  let g='', legend=[];
  for(let j=0;j<nd;j++)
    g+='<path d="M'+X(0,j).toFixed(1)+' '+Y(0,j,0).toFixed(1)+' L'+X(na-1,j).toFixed(1)+' '+Y(na-1,j,0).toFixed(1)+
      '" stroke="currentColor" stroke-opacity=".10" fill="none"/>';
  for(let i=0;i<na;i++)
    g+='<path d="M'+X(i,0).toFixed(1)+' '+Y(i,0,0).toFixed(1)+' L'+X(i,nd-1).toFixed(1)+' '+Y(i,nd-1,0).toFixed(1)+
      '" stroke="currentColor" stroke-opacity=".10" fill="none"/>';
  const curA=Math.max(0,Math.min(90,CMP.angle||0));
  const curD=Math.max(0,Math.min(dmax,CMP.dist||0));
  list.forEach((rec,idx)=>{
    const p0=cmpPen(rec), col=cmpSeriesColor(idx);
    legend.push('<span><i style="background:'+col+'"></i>'+esc(rec.label)+'</span>');
    const rows=[];
    for(let j=0;j<nd;j++){
      const d=dmax*j/(nd-1), coef=cmpCoefAt(rec,d).coef;
      const vals=[];
      for(let i=0;i<na;i++) vals.push(cmpPenAt(rec,p0.v*coef,amax*i/(na-1)));
      rows.push(vals);
      let path='M';
      for(let i=0;i<na;i++) path+=(i?' L':'')+X(i,j).toFixed(1)+' '+Y(i,j,vals[i]).toFixed(1);
      g+='<path d="'+path+'" fill="none" stroke="'+col+'" stroke-opacity=".9" stroke-width="1.15"/>';
    }
    for(let i=0;i<na;i+=2){
      let path='M';
      for(let j=0;j<nd;j++) path+=(j?' L':'')+X(i,j).toFixed(1)+' '+Y(i,j,rows[j][i]).toFixed(1);
      g+='<path d="'+path+'" fill="none" stroke="'+col+'" stroke-opacity=".22" stroke-width=".8"/>';
    }
    const cj=dmax>0?curD/dmax:0, ci=amax>0?curA/amax:0;
    const dc=dmax*cj, cc=cmpCoefAt(rec,dc).coef;
    const vc=cmpPenAt(rec,p0.v*cc,curA);
    const px=ml+ci*(na-1)*dx+cj*(nd-1)*dcx;
    const py=baseY-cj*(nd-1)*dcy-vc*sz;
    g+='<circle cx="'+px.toFixed(1)+'" cy="'+py.toFixed(1)+'" r="3" fill="'+col+'" stroke="#ffffff" stroke-width="1"/>';
  });
  g+='<text x="'+(X(0,0)+2).toFixed(1)+'" y="'+(Y(0,0,0)+15).toFixed(1)+'" text-anchor="start" font-size="9" fill="currentColor" fill-opacity=".75">0°</text>';
  g+='<text x="'+(X(na-1,0)+2).toFixed(1)+'" y="'+(Y(na-1,0,0)+15).toFixed(1)+'" text-anchor="start" font-size="9" fill="currentColor" fill-opacity=".75">'+
    (Math.round(amax*10)/10)+'°</text>';
  g+='<text x="'+(X(0,0)-7).toFixed(1)+'" y="'+(Y(0,0,0)+4).toFixed(1)+'" text-anchor="end" font-size="9" fill="currentColor" fill-opacity=".75">0m</text>';
  g+='<text x="'+(X(0,nd-1)-7).toFixed(1)+'" y="'+(Y(0,nd-1,0)-2).toFixed(1)+'" text-anchor="end" font-size="9" fill="currentColor" fill-opacity=".75">'+
    Math.round(dmax)+'m</text>';
  g+='<text x="'+(X(0,0)).toFixed(1)+'" y="'+(Y(0,0,scaleMax)-8).toFixed(1)+'" text-anchor="middle" font-size="9" fill="currentColor" fill-opacity=".75">穿深</text>';
  const curRows=list.map((rec,idx)=>{
    const p0=cmpPen(rec), col=cmpSeriesColor(idx);
    const coef=cmpCoefAt(rec,curD).coef;
    const v=cmpPenAt(rec,p0.v*coef,curA);
    return '<span style="color:'+col+'">●</span> '+esc(rec.label)+' <b>'+cmpN(v,1)+'</b>';
  }).join(' &nbsp;·&nbsp; ');
  return '<div class="cmp-surf3d" data-cmp3d-keys="'+esc(JSON.stringify(list.map(r=>r.key)))+'" '+
    cmp3dAttrs({W,H,ml,mr,mt,mb,na,nd,az},dmax,scaleMax,amax)+'>'+
    '<div class="cmp-legend" style="margin:2px 0 4px">'+legend.join('')+'</div>'+
    '<svg viewBox="0 0 '+W+' '+H+'" role="img" aria-label="多枚弹药穿深曲面叠加 3D 线框（可旋转，鼠标悬停读数）">'+g+'</svg>'+
    '<div class="cmp-note" style="margin:4px 0 0">当前 <b>距离 '+Math.round(curD)+' m · 入射角 '+cmpN(curA,1)+'°</b> 下：'+curRows+'</div>'+
    '<div class="cmp-surf3d-tip"></div></div>';
}
/* 柱状图模式：每个 (角度,距离) 采样点画一根竖柱，柱宽可调 */
function cmpSurfaceBars(rec,dmax,scaleMax,amax,opts){
  const p0=cmpPen(rec);
  if(!p0) return '<div class="cmp-hm-na">这发没有可算的穿深，跳过柱状图</div>';
  amax=cmpNum(amax); if(!(amax>0)) amax=90;
  const g0=cmp3dGeom(opts);
  const {W,H,ml,mr,mt,mb,na,nd,dx,dcx,dcy}=g0;
  const pw=W-ml-mr, ph=H-mt-mb, baseY=mt+ph;
  const sz=ph*0.56/(scaleMax>0?scaleMax:1);
  const bw=Math.max(1,Math.min(16,cmpNum(CMP.barW)||4))*(g0.big?2:1);
  const X=(i,j)=>ml+i*dx+j*dcx;
  const Y=(i,j,v)=>baseY-j*dcy-v*sz;
  let g='';
  for(let j=0;j<nd;j++)
    g+='<path d="M'+X(0,j).toFixed(1)+' '+Y(0,j,0).toFixed(1)+' L'+X(na-1,j).toFixed(1)+' '+Y(na-1,j,0).toFixed(1)+
      '" stroke="currentColor" stroke-opacity=".08" fill="none"/>';
  for(let j=0;j<nd;j++){
    const d=dmax*j/(nd-1), coef=cmpCoefAt(rec,d).coef;
    for(let i=0;i<na;i++){
      const a=amax*i/(na-1);
      const v=cmpPenAt(rec,p0.v*coef,a);
      const px=X(i,j), py0=Y(i,j,0), py1=Y(i,j,v);
      g+='<line x1="'+px.toFixed(1)+'" y1="'+py0.toFixed(1)+'" x2="'+px.toFixed(1)+'" y2="'+py1.toFixed(1)+
        '" stroke="#3b82f6" stroke-opacity=".75" stroke-width="'+bw.toFixed(1)+'" stroke-linecap="butt"/>';
    }
  }
  g+='<text x="'+(X(0,0)+2).toFixed(1)+'" y="'+(Y(0,0,0)+15).toFixed(1)+'" text-anchor="start" font-size="9" fill="currentColor" fill-opacity=".75">0°</text>';
  g+='<text x="'+(X(na-1,0)+2).toFixed(1)+'" y="'+(Y(na-1,0,0)+15).toFixed(1)+'" text-anchor="start" font-size="9" fill="currentColor" fill-opacity=".75">'+
    (Math.round(amax*10)/10)+'°</text>';
  g+='<text x="'+(X(0,0)-7).toFixed(1)+'" y="'+(Y(0,0,0)+4).toFixed(1)+'" text-anchor="end" font-size="9" fill="currentColor" fill-opacity=".75">0m</text>';
  g+='<text x="'+(X(0,nd-1)-7).toFixed(1)+'" y="'+(Y(0,nd-1,0)-2).toFixed(1)+'" text-anchor="end" font-size="9" fill="currentColor" fill-opacity=".75">'+
    Math.round(dmax)+'m</text>';
  g+='<text x="'+(X(0,0)).toFixed(1)+'" y="'+(Y(0,0,scaleMax)-8).toFixed(1)+'" text-anchor="middle" font-size="9" fill="currentColor" fill-opacity=".75">穿深</text>';
  return '<div class="cmp-surf3d" data-cmp3d-key="'+esc(rec.key)+'" data-barmode="1" '+cmp3dAttrs(g0,dmax,scaleMax,amax)+'>'+
    '<svg viewBox="0 0 '+W+' '+H+'" role="img" aria-label="角度×距离穿深 柱状图（柱宽可调）">'+g+'</svg>'+
    '<div class="cmp-surf3d-tip"></div></div>';
}
function cmpSurfSection(cols,dmax){
  const pens=cols.map(r=>cmpPen(r));
  let scaleMax=0;
  for(const p of pens) if(p) scaleMax=Math.max(scaleMax,p.v);
  if(!(scaleMax>0)) return '';
  const mode=String(CMP.surfMode||'3d');
  const dax0=cmpNum(CMP.surfD);
  const aax0=cmpNum(CMP.surfA);
  const dax=(dax0>0)?Math.min(CMP_DIST_CAP,Math.max(100,dax0)):dmax;
  const aax=(aax0>=10)?Math.min(90,aax0):90;
  const grid=Math.max(5,Math.min(30,parseInt(CMP.gridN||13,10)||13));
  const bw=Math.max(1,Math.min(16,cmpNum(CMP.barW)||4));
  const panels=cols.map((r,i)=>{
    let body;
    if(mode==='heat') body=cmpHeatmap(r,dax,scaleMax,aax);
    else if(mode==='bar') body=cmpSurfaceBars(r,dax,scaleMax,aax);
    else body=cmpSurface3d(r,dax,scaleMax,aax);
    const big=(mode!=='heat')
      ?'<button type="button" class="sm" data-cmp-big="'+esc(r.key)+'" title="在独立大窗口中查看这张图">放大</button>'
      :'';
    return '<div class="cmp-surf"><div class="cmp-surf-t">'+esc(r.label)+
      (pens[i]?' <span class="tag">'+esc(pens[i].src==='LO'?'LO mm':'德马尔指数')+'</span>':'')+
      '<span class="sp"></span>'+big+
      '</div>'+body+'</div>';
  }).join('');
  const overlay=(mode==='3d'&&cols.length>1)
    ? '<div class="cmp-surf cmp-surf-wide"><div class="cmp-surf-t">叠加对比（全部选中弹药 · 同一坐标系）'+
      '<span class="sp"></span><button type="button" class="sm" data-cmp-big="__overlay__" title="在独立大窗口中查看">放大</button></div>'+
      cmpSurface3dOverlay(cols,dax,scaleMax,aax)+'</div>'
    : '';
  const modeBtn=(m,label)=>'<button type="button" class="sm'+(mode===m?' on':'')+'" data-cmp-mode="'+m+'">'+label+'</button>';
  return '<div class="cmp-sect"><h4>穿深曲面 / 柱状图（角度 × 距离） <span class="sub">'+
    (mode==='heat'?'热力图':(mode==='bar'?'柱状图（柱宽可调）':'3D 线框'))+
    '</span><span class="sp"></span>'+
    modeBtn('3d','3D 线框')+modeBtn('bar','柱状图')+modeBtn('heat','热力图')+
    (mode!=='heat'?('<span class="cmp-axctl" title="采样格栅密度（角度×距离的采样点数）">格栅 '+
      '<input type="number" data-cmp-grid min="5" max="30" step="1" value="'+grid+'" aria-label="格栅密度"></span>'):'')+
    (mode==='bar'?('<span class="cmp-axctl" title="柱宽（SVG 像素）">柱宽 '+
      '<input type="number" data-cmp-barw min="1" max="16" step="1" value="'+bw+'" aria-label="柱宽"></span>'):'')+
    (mode!=='heat'?('<span class="cmp-axctl" title="绕竖直轴旋转视图（也可用按钮）">视角 '+
      '<button type="button" class="sm" data-cmp-rotate="ccw" aria-label="向左转">↺</button>'+
      '<button type="button" class="sm" data-cmp-rotate="cw" aria-label="向右转">↻</button>'+
      '<button type="button" class="sm" data-cmp-rotate="reset">重置</button></span>'):'')+
    '<span class="cmp-axctl" title="图轴范围可自由调整（只影响这张曲面图；距离 100~'+CMP_DIST_CAP+'m，角度 10~90°）">图轴：'+
      '距离 0~<input type="number" data-cmp-axd min="100" max="'+CMP_DIST_CAP+'" step="100" value="'+Math.round(dax)+'" aria-label="曲面图距离上限（米）">m · '+
      '角度 0~<input type="number" data-cmp-axa min="10" max="90" step="5" value="'+Math.round(aax*10)/10+'" aria-label="曲面图角度上限（度）">°'+
    '</span></h4>'+
    '<div class="cmp-surf-grid">'+panels+overlay+'</div>'+
    '<div class="cmp-note">z = 等效穿深，x = 入射角（0°~'+cmpN(aax,0)+'°），y = 距离（上限 '+Math.round(dax)+'m）。'+
    '穿深 = 标称 × hitpower系数(距离) ÷ M(角度；M 来自游戏 slope_effect 表，没有该表的弹回退 cos)。'+
    (mode==='heat'?'':'<b>鼠标悬停可读点值</b>（读数固定在右上角）；「放大」开大窗口，↺/↻ 旋转视角。')+
    '</div></div>';
}
function renderCmpBody(){
  CMP_CHARTS=[]; CMP_LINEDIFFS=[]; CMP_KLINE=null;
  const box=$('#cmp_body');
  if(!box) return;
  const cols=CMP.sel.map(k=>CMP.recs.get(k)).filter(Boolean);
  if(!cols.length){
    box.innerHTML='<div style="padding:10px 2px;color:var(--dim);font-size:12.5px">'+
      '在上面搜索并「＋ 加入」2~4 发弹药：会并排对比 <b>名称 / 国别 / 弹种 · 初速 · 弹重 · 口径 · 阻力 Cx · 参考穿深 · 装药</b>；'+
      '选完会出现「<b>穿深随距离</b>」「<b>穿深随入射角（当前距离）</b>」「<b>弹道示意</b>」「<b>角度×距离穿深曲面</b>」四张图，'+
      '「<b>柱状对比</b>」区块常驻，勾上「显示柱状对比」且正好选 2 发时才画。用上面的「距离 / 入射角」滑块调。</div>'+
      // 一发都没选时 K 线区块也不消失（用户要求：区块一直存在，只是给提示）
      '<div class="cmp-charts">'+cmpKlineSection(cols,CMP.dist)+'</div>';
    return;
  }
  const pens=cols.map(r=>cmpPen(r));
  // 穿深来源不一致（LO 毫米 vs 德马尔指数）时不能比大小 → 穿深行不做「最优」高亮
  const penSrcs=new Set(pens.filter(Boolean).map(p=>p.src));
  const penBetter=(penSrcs.size>1)?null:'max';
  CMP.penMixed=penSrcs.size>1;      // 滑块拖动时沿用同一判断（混用来源就不高亮）
  // 距离轴：取选中弹药里最远的那发；滑块位置越界就夹回来
  const dmax=cmpDistMax(cols);
  CMP.dist=Math.max(0,Math.min(dmax,cmpNum(CMP.dist)||0));
  const dist=CMP.dist;
  const coefs=cols.map(r=>cmpCoefAt(r,dist));
  syncCmpDistUI(dmax);
  const head='<tr><th style="width:132px">字段</th>'+cols.map(r=>'<th>'+esc(r.label)+
    '<div style="display:flex;gap:3px;flex-wrap:wrap;margin-top:2px">'+
    (r.bulletType?'<span class="tag">'+esc(r.bulletType)+'</span>':'')+
    (r.country?'<span class="tag ok">'+esc(r.country)+'</span>':'')+
    '<span class="tag">'+esc(r.where)+'</span>'+
    (r.detailError?'<span class="tag bad">明细读取失败</span>':'')+
    '</div></th>').join('')+'</tr>';
  const rows=[];
  rows.push(cmpTextRow('国别',cols.map(r=>esc(r.country||'—'))));
  rows.push(cmpTextRow('弹种 bulletType',cols.map(r=>r.bulletType?'<span class="tag">'+esc(r.bulletType)+'</span>':'—')));
  rows.push(cmpTextRow('类别',cols.map(r=>esc(r.catCn||'—'))));
  rows.push(cmpNumRow('初速','m/s',cols.map(r=>r.speed),0,'max'));
  rows.push(cmpNumRow('末端速度','m/s',cols.map(r=>r.endSpeed),0,'max'));
  rows.push(cmpNumRow('弹重','kg',cols.map(r=>r.mass),2,null));
  rows.push(cmpNumRow('口径','mm',cols.map(r=>(r.caliber==null?null:r.caliber*1000)),1,null));
  rows.push(cmpNumRow('阻力 Cx','',cols.map(r=>r.cx),3,'min'));
  rows.push(cmpNumRow('阻力修正 CxK','',cols.map(r=>r.cxK),3,'min'));
  rows.push(cmpTextRow('参考穿深 0m·0°',cols.map((r,i)=>{
    const p=pens[i];
    if(!p) return '—';
    return '<b>'+cmpN(p.v,1)+'</b> <span class="tag '+(p.src==='LO'?'ok':'')+'" title="'+esc(p.tip)+'">'+
      esc(p.src==='LO'?'LO 估算 mm':'德马尔指数（非 mm）')+'</span>';
  })));
  rows.push(cmpNumRow('距离折减系数（'+Math.round(dist)+'m）','',
    cols.map((r,i)=>(coefs[i].has?coefs[i].coef:null)),3,'max'));
  rows.push({label:'等效穿深（'+Math.round(dist)+'m · '+CMP.angle+'°）',labelId:'cmp_angrow',better:penBetter,
    cells:cols.map((r,i)=>{
      const p=pens[i];
      if(!p) return {html:'—',val:null};
      const c=coefs[i];
      const v=cmpPenAt(r,p.v*c.coef,CMP.angle);
      return {html:cmpN(v,1),val:v,
        attr:' data-cmp-key="'+esc(r.key)+'" data-cmp-base="'+p.v+'" data-cmp-coef="'+c.coef+'"'};
    })});
  if(cols.some(r=>r.hitpower&&r.hitpower.length)){
    rows.push(cmpTextRow('命中威力 hitpower（距离→系数）',cols.map(r=>{
      const hp=cmpHitpoints(r);
      if(!hp.length) return '—';
      return '<span class="mono" style="font-size:10.5px">'+hp.map(p=>
        cmpN(p.d,0)+'m → '+cmpN(p.c,2)).join(' · ')+'</span>';
    })));
  }
  rows.push(cmpTextRow('装药',cols.map(r=>{
    if(!r.explosiveType&&r.explosiveMass==null) return '—';
    const st=explosiveStrength(r.explosiveType);
    const tnt=(st!=null&&r.explosiveMass!=null)
      ?' <span class="hint" style="font-size:11px">≈'+cmpN(st*r.explosiveMass,1)+' kg TNT</span>':'';
    return (r.explosiveType?esc(r.explosiveType):'—')+
      (r.explosiveMass!=null?' · '+cmpN(r.explosiveMass,2)+' kg':'')+tnt;
  })));
  rows.push(cmpTextRow('角度修正预设',cols.map(r=>{
    const p=r.proj||{};
    const bits=[];
    if(p.normalizationPreset) bits.push('归一化 '+p.normalizationPreset);
    if(p.slopeEffectPreset) bits.push('斜穿 '+p.slopeEffectPreset);
    if(p.ricochetPreset) bits.push('跳弹 '+p.ricochetPreset);
    return bits.length?'<span class="mono" style="font-size:10.5px">'+esc(bits.join(' · '))+'</span>'
      :'<span style="color:var(--dim);font-size:11px">无预设 → 用几何近似</span>';
  })));
  if(cols.some(r=>r.dart&&r.dart.workingLength!=null)){
    rows.push(cmpTextRow('钢针参数',cols.map(r=>{
      const d=r.dart;
      if(!d||d.workingLength==null) return '—';
      return '杆长 '+cmpN(d.workingLength,0)+' mm · D '+cmpN(d.D,1)+' mm · L/D '+cmpN(d.ld,2)+
        ' · '+esc(d.materialCn||d.material||'');
    })));
  }
  rows.push(cmpTextRow('出处（武器文件）',cols.map(r=>{
    const f=(r.blk||'').split('/').pop()||'—';
    return '<span class="mono" style="font-size:10.5px" title="'+esc(r.blk||'')+'">'+esc(f)+'</span>'+
      (r.belt&&r.belt!=='<default>'
        ?'<div class="mono" style="font-size:10px;color:var(--dim)">弹链 '+esc(r.belt)+' #'+esc(r.index)+'</div>'
        :'');
  })));
  if(cols.some(r=>r.users&&r.users.length)){
    rows.push(cmpTextRow('使用载具（wpcost 反查）',cols.map(r=>{
      const us=(r.users||[]);
      if(!us.length) return '—';
      return esc(us.slice(0,3).join('、'))+(us.length>3?'…':'')+
        ' <span style="color:var(--dim);font-size:11px">（共 '+us.length+' 台）</span>';
    })));
  }
  const missing=CMP.sel.filter(k=>!CMP.recs.has(k));
  const extra=missing.length
    ?'<div style="margin-top:6px;color:var(--dim);font-size:11.5px">还在读取明细：'+missing.length+' 发…</div>':'';
  // 服务端还没重启 / 老版本没有 /api/ammo-detail 时：明确说明，别让人以为数据就是空的
  const noDetail=cols.some(r=>r.detailError)
    ?'<div style="margin-top:6px;color:var(--warn);font-size:11.5px">'+
     '服务端没有返回明细（<code>/api/ammo-detail</code> 不可用，重启服务后即可读 Cx / 德马尔系数 / 钢针穿深）；'+
     '当前只显示弹药库里的基础字段（口径 / 弹重 / 初速 / 装药）。</div>':'';
  // 柱状对比区块常驻（内部门槛：正好 2 发 + 勾选了「显示柱状对比」）
  const chart=cmpKlineSection(cols,dist);
  const charts='<div class="cmp-charts">'+chart+
    cmpDistChart(cols)+cmpAngChart(cols,dist)+cmpTrajChart(cols)+cmpSurfSection(cols,dmax)+cmpNormSection(cols,dist)+'</div>';
  box.innerHTML='<div class="cmp-table-wrap"><table class="cmp-table"><thead>'+head+'</thead><tbody>'+
    rows.map(cmpRowHtml).join('')+'</tbody></table></div>'+
    '<div style="margin-top:6px;color:var(--dim);font-size:11.5px">底色 = 该行更优（穿深 / 初速 / 距离系数取最大，阻力取最小）。'+
    '穿深是<b>工具内估算值</b>（钢针 LO / 普通 AP 德马尔，再乘 hitpower 距离系数，并按游戏 <b>slope_effect</b> 表算斜穿），不是游戏内实测。</div>'+
    noDetail+extra+charts;
  bindCmp3dHover();
  bindCmpChartHover();
  bindCmpLineDiffHover();
  bindCmpKlineHover();
  bindCmpKlineDiffHover();
}
/* 3D 曲面鼠标读数：把等距投影反解到最近的网格点，显示该点 距离 / 入射角 / 等效穿深。
 * 投影参数与 cmpSurface3d 保持一致（W/H/ml/mr/mt/mb/na/nd + dx/djx/djy/sz）。 */
function bindCmp3dHover(){
  const wraps=$$('.cmp-surf3d');
  for(const wrap of wraps){
    if(wrap.dataset.cmp3dBound) continue;
    wrap.dataset.cmp3dBound='1';
    const svg=wrap.querySelector('svg');
    const tip=wrap.querySelector('.cmp-surf3d-tip');
    // 单发：data-cmp3d-key；叠加：data-cmp3d-keys（JSON 数组）
    let keys=[];
    try{
      if(wrap.dataset.cmp3dKeys) keys=JSON.parse(wrap.dataset.cmp3dKeys)||[];
    }catch(e){ keys=[]; }
    if(!keys.length&&wrap.dataset.cmp3dKey) keys=[wrap.dataset.cmp3dKey];
    const items=keys.map((k,i)=>{
      const rec=CMP.recs.get(k), p0=rec?cmpPen(rec):null;
      return (rec&&p0)?{rec,p0,color:cmpSeriesColor(i)}:null;
    }).filter(Boolean);
    if(!svg||!tip||!items.length) continue;
    const dmax=cmpNum(wrap.dataset.dmax)||1;
    const smax=cmpNum(wrap.dataset.smax)||1;
    const amax=cmpNum(wrap.dataset.amax)||90;
    const W=cmpNum(wrap.dataset.w)||392, H=cmpNum(wrap.dataset.h)||262;
    const ml=cmpNum(wrap.dataset.ml)||46, mr=cmpNum(wrap.dataset.mr)||16;
    const mt=cmpNum(wrap.dataset.mt)||20, mb=cmpNum(wrap.dataset.mb)||28;
    const na=cmpNum(wrap.dataset.na)||17, nd=cmpNum(wrap.dataset.nd)||13;
    const yaw=cmpNum(wrap.dataset.yaw);
    const pw=W-ml-mr, ph=H-mt-mb;
    const dx=pw*0.58/(na-1), djx0=pw*0.30/(nd-1), djy0=ph*0.34/(nd-1);
    const R=Math.hypot(djx0,djy0);
    const az=isFinite(yaw)?yaw:Math.atan2(djy0,djx0);
    const djx=R*Math.cos(az), djy=R*Math.sin(az);
    const sz=ph*0.56/(smax>0?smax:1);
    const baseY=mt+ph;
    const pick=ev=>{
      const r=svg.getBoundingClientRect();
      if(!r.width||!r.height) return null;
      const vb=svg.viewBox.baseVal;
      const mx=vb.x+(ev.clientX-r.left)*vb.width/r.width;
      const my=vb.y+(ev.clientY-r.top)*vb.height/r.height;
      let best=null;
      for(const item of items){
        for(let j=0;j<nd;j++){
          const d=dmax*j/(nd-1);
          const coef=cmpCoefAt(item.rec,d).coef;
          for(let i=0;i<na;i++){
            const a=amax*i/(na-1);
            const v=cmpPenAt(item.rec,item.p0.v*coef,a);
            const px=ml+i*dx+j*djx, py=baseY-j*djy-v*sz;
            const dd=(px-mx)*(px-mx)+(py-my)*(py-my);
            if(!best||dd<best.dd) best={dd,a,d,coef,v,item};
          }
        }
      }
      if(!best||best.dd>24*24) return null;
      return best;
    };
    const move=ev=>{
      const best=pick(ev);
      if(!best){ tip.style.display='none'; return; }
      if(items.length>1){
        // 叠加图：同一个 (距离, 角度) 坐标下，把所有选中弹药的穿深一起列出来
        const rows=items.map(it=>{
          const cf=cmpCoefAt(it.rec,best.d).coef;
          return {it,cf,v:cmpPenAt(it.rec,it.p0.v*cf,best.a)};
        }).sort((a,b)=>b.v-a.v);
        tip.innerHTML='<b>叠加对比 · '+items.length+' 发</b><br>'+
          '距离 '+Math.round(best.d)+' m · 入射角 '+cmpN(best.a,1)+'°<br>'+
          rows.map(rw=>{
            const u=(rw.it.p0.src==='LO')?' mm':'（德马尔）';
            return '<span style="color:'+(rw.it.color||'#3b82f6')+'">●</span> '+esc(rw.it.rec.label)+
              '：<b>'+cmpN(rw.v,1)+u+'</b>';
          }).join('<br>')+
          '<br><span style="color:var(--dim)">点击可把「距离 / 入射角」设为该点</span>';
      }else{
        const it=best.item;
        const unit=(it.p0.src==='LO')?' mm':'（德马尔指数）';
        tip.innerHTML='<b>'+esc(it.rec.label)+'</b><br>'+
          '距离 '+Math.round(best.d)+' m · 入射角 '+cmpN(best.a,1)+'°<br>'+
          '等效穿深 <b>'+cmpN(best.v,1)+unit+'</b>'+
          '<br><span style="color:var(--dim)">＝ 标称 '+cmpN(it.p0.v,1)+' × 距离系数 '+cmpN(best.coef,2)+' ÷ M(角度)'+
          '<br>点击可把「距离 / 入射角」设为该点</span>';
      }
      // 读数框固定在图表右上角，不跟着鼠标走（否则会挡住正在看的曲面点）
      tip.style.left='auto';
      tip.style.right='6px';
      tip.style.top='6px';
      tip.style.display='block';
    };
    svg.addEventListener('mousemove',move);
    svg.addEventListener('mouseleave',()=>{ tip.style.display='none'; });
    // 点击曲面点 = 直接把当前距离 / 入射角设成该点（“用鼠标调坐标”）
    svg.addEventListener('click',ev=>{
      const best=pick(ev);
      if(!best) return;
      CMP.dist=Math.max(0,Math.min(dmax,Math.round(best.d)));
      CMP.angle=Math.max(0,Math.min(90,Math.round(best.a*10)/10));
      const dst=$('#cmp_dist'); if(dst) dst.value=String(Math.round(CMP.dist));
      const dn=$('#cmp_distn'); if(dn) dn.value=String(Math.round(CMP.dist));
      const an=$('#cmp_angn'); if(an) an.value=String(CMP.angle);
      const al=$('#cmp_ang'); if(al) al.value=String(CMP.angle);
      updateCmpAngle();
      scheduleCmpBody();
      tip.style.display='none';
    });
  }
}
function bindCmpChartHover(){
  $$('#cmp_body .cmp-chart[data-cmp-chart-idx]').forEach(el=>{
    if(el.dataset.cmpChartBound) return;
    el.dataset.cmpChartBound='1';
    const data=CMP_CHARTS[+el.dataset.cmpChartIdx];
    const svg=el.querySelector('svg'), tip=el.querySelector('.cmp-chart-tip');
    if(!data||!svg||!tip) return;
    const series=data.series||[];
    const opt=data.opt||{};
    const W=data.w||opt.w||720, H=data.h||opt.h||220;
    const ml=52, mr=14, mt=14, mb=38;                 // 与 cmpLineSvg 一致
    const pw=W-ml-mr, ph=H-mt-mb;
    const xmax=opt.xmax>0?opt.xmax:1;
    let ymax=0;
    for(const s of series) for(const p of s.pts||[]) if(p.y>ymax) ymax=p.y;
    ymax=cmpNiceMax(ymax);
    if(!(ymax>0)) return;
    const X=v=>ml+(Math.max(0,Math.min(xmax,v))/xmax)*pw;
    const Y=v=>mt+ph-(Math.max(0,Math.min(ymax,v))/ymax)*ph;
    const guide=document.createElementNS('http://www.w3.org/2000/svg','g');
    guide.setAttribute('pointer-events','none');
    svg.appendChild(guide);
    const interp=(pts,x)=>{
      const ps=(pts||[]).slice().sort((a,b)=>a.x-b.x);
      if(!ps.length) return null;
      if(x<=ps[0].x) return ps[0].y;
      if(x>=ps[ps.length-1].x) return ps[ps.length-1].y;
      for(let i=1;i<ps.length;i++){
        if(x<=ps[i].x){
          const a0=ps[i-1],a1=ps[i];
          const t=(x-a0.x)/((a1.x-a0.x)||1);
          return a0.y+(a1.y-a0.y)*t;
        }
      }
      return null;
    };
    const move=ev=>{
      const r=svg.getBoundingClientRect();
      if(!r.width||!r.height) return;
      const mx=(ev.clientX-r.left)*W/r.width;
      if(mx<ml-2||mx>W-mr+2){ tip.style.display='none'; guide.innerHTML=''; return; }
      const xv=Math.max(0,Math.min(xmax,(mx-ml)/pw*xmax));
      const gx=X(xv);
      const rows=series.map(s=>({label:s.label,color:s.color,y:interp(s.pts,xv)}));
      guide.innerHTML='<line x1="'+gx.toFixed(1)+'" y1="'+mt+'" x2="'+gx.toFixed(1)+'" y2="'+(mt+ph)+
        '" stroke="#ef4444" stroke-opacity=".75" stroke-dasharray="4 3"/>';
      rows.forEach(rw=>{
        if(rw.y==null) return;
        const c=document.createElementNS('http://www.w3.org/2000/svg','circle');
        c.setAttribute('cx',gx.toFixed(1)); c.setAttribute('cy',Y(rw.y).toFixed(1));
        c.setAttribute('r','2.8'); c.setAttribute('fill',rw.color||'#3b82f6');
        c.setAttribute('stroke','#ffffff'); c.setAttribute('stroke-width','1');
        guide.appendChild(c);
      });
      tip.innerHTML='<b>'+esc(data.title||'')+'</b><br>'+
        esc(opt.xlabel||'x')+' <b>'+cmpN(xv, xmax<10?2:(xmax<100?1:0))+'</b><br>'+
        rows.map(rw=>'<span style="color:'+(rw.color||'#3b82f6')+'">●</span> '+esc(rw.label)+
          '：<b>'+(rw.y==null?'—':cmpN(rw.y,2))+'</b>'+(opt.ylabel?(' '+esc(opt.ylabel)):'')).join('<br>');
      const wr=el.getBoundingClientRect();
      const tw=tip.offsetWidth||240;
      let lx=(ev.clientX-wr.left)+14;
      if(lx+tw>wr.width-4) lx=Math.max(4,(ev.clientX-wr.left)-tw-14);
      tip.style.left=lx+'px';
      tip.style.top=Math.max(4,(ev.clientY-wr.top)-8)+'px';
      tip.style.display='block';
    };
    svg.addEventListener('mousemove',move);
    svg.addEventListener('mouseleave',()=>{ tip.style.display='none'; guide.innerHTML=''; });
  });
}
function bindCmpLineDiffHover(){
  $$('#cmp_body .cmp-chart[data-cmp-lindiff]').forEach(el=>{
    if(el.dataset.cmpLineDiffBound) return;
    el.dataset.cmpLineDiffBound='1';
    const data=CMP_LINEDIFFS[+el.dataset.cmpLindiff];
    const svg=el.querySelector('svg'), tip=el.querySelector('.cmp-chart-tip');
    if(!data||!svg||!tip) return;
    const W=cmpNum(el.dataset.w)||720, H=cmpNum(el.dataset.h)||150;
    const ml=cmpNum(el.dataset.ml)||52, mr=cmpNum(el.dataset.mr)||14;
    const mt=cmpNum(el.dataset.mt)||14, mb=cmpNum(el.dataset.mb)||32;
    const ymax=cmpNum(el.dataset.ymax)||1;
    const xmax=data.xmax>0?data.xmax:1;
    const pw=W-ml-mr, ph=H-mt-mb;
    const X=v=>ml+(Math.max(0,Math.min(xmax,v))/xmax)*pw;
    const Y=v=>mt+ph/2-(v/ymax)*(ph/2);
    const interp=(pts,x)=>{
      const ps=(pts||[]).slice().sort((a,b)=>a.x-b.x);
      if(!ps.length) return null;
      if(x<=ps[0].x) return ps[0].y;
      if(x>=ps[ps.length-1].x) return ps[ps.length-1].y;
      for(let i=1;i<ps.length;i++){
        if(x<=ps[i].x){
          const a0=ps[i-1],a1=ps[i];
          const t=(x-a0.x)/((a1.x-a0.x)||1);
          return a0.y+(a1.y-a0.y)*t;
        }
      }
      return null;
    };
    const guide=document.createElementNS('http://www.w3.org/2000/svg','g');
    guide.setAttribute('pointer-events','none');
    svg.appendChild(guide);
    const move=ev=>{
      const r=svg.getBoundingClientRect();
      if(!r.width||!r.height) return;
      const mx=(ev.clientX-r.left)*W/r.width;
      if(mx<ml-2||mx>W-mr+2){ tip.style.display='none'; guide.innerHTML=''; return; }
      const xv=Math.max(0,Math.min(xmax,(mx-ml)/pw*xmax));
      const a=interp(data.series[0].pts,xv), b=interp(data.series[1].pts,xv);
      if(a==null||b==null){ tip.style.display='none'; return; }
      const dv=a-b;
      const gx=X(xv);
      guide.innerHTML='<line x1="'+gx.toFixed(1)+'" y1="'+mt+'" x2="'+gx.toFixed(1)+'" y2="'+(mt+ph)+
        '" stroke="#ef4444" stroke-opacity=".8" stroke-dasharray="4 3"/>'+
        '<circle cx="'+gx.toFixed(1)+'" cy="'+Y(dv).toFixed(1)+'" r="2.8" fill="#a855f7" stroke="#fff" stroke-width="1"/>';
      const pct=(b!==0)?(dv/Math.abs(b)*100):null;
      const xl=(data.opt&&data.opt.xlabel)||'x';
      const yl=(data.opt&&data.opt.ylabel)||'';
      tip.innerHTML='<b>'+esc(data.title)+' · A − B</b><br>'+esc(xl)+' '+cmpN(xv,xmax<10?2:(xmax<100?1:0))+'<br>'+
        '<span style="color:#3b82f6">●</span> A '+esc(data.series[0].label)+'：<b>'+cmpN(a,2)+'</b>'+(yl?(' '+esc(yl)):'')+'<br>'+
        '<span style="color:#f97316">●</span> B '+esc(data.series[1].label)+'：<b>'+cmpN(b,2)+'</b>'+(yl?(' '+esc(yl)):'')+'<br>'+
        '差值 <b>'+cmpN(dv,2)+'</b>'+(pct!=null?('（相对 B '+(pct>=0?'+':'')+cmpN(pct,1)+'%）'):'')+
        (dv>0?'<br>该点 <b>A 更大</b>':(dv<0?'<br>该点 <b>B 更大</b>':'<br>两者相同'));
      const wr=el.getBoundingClientRect();
      const tw=tip.offsetWidth||240;
      let lx=(ev.clientX-wr.left)+14;
      if(lx+tw>wr.width-4) lx=Math.max(4,(ev.clientX-wr.left)-tw-14);
      tip.style.left=lx+'px';
      tip.style.top=Math.max(4,(ev.clientY-wr.top)-8)+'px';
      tip.style.display='block';
    };
    svg.addEventListener('mousemove',move);
    svg.addEventListener('mouseleave',()=>{ tip.style.display='none'; guide.innerHTML=''; });
  });
}
function bindCmpKlineHover(){
  const el=document.querySelector('#cmp_body .cmp-chart[data-cmp-kline]');
  if(!el||el.dataset.cmpKlineBound) return;
  const k=CMP_KLINE;
  const svg=el.querySelector('svg'), tip=el.querySelector('.cmp-chart-tip');
  if(!k||!svg||!tip) return;
  el.dataset.cmpKlineBound='1';
  const W=k.W, H=k.H, ml=k.ml, mr=k.mr, mt=k.mt, mb=k.mb;
  const pw=W-ml-mr, ph=H-mt-mb;
  const slot=pw/10;                              // 0..90° 每 10° 一组
  const ymax=k.ymax||1;
  const phY=v=>mt+ph-(Math.max(0,Math.min(ymax,v))/ymax)*ph;
  const guide=document.createElementNS('http://www.w3.org/2000/svg','g');
  guide.setAttribute('pointer-events','none');
  svg.appendChild(guide);
  const move=ev=>{
    const r=svg.getBoundingClientRect();
    if(!r.width||!r.height) return;
    const mx=(ev.clientX-r.left)*W/r.width;
    if(mx<ml-2||mx>W-mr+2){ tip.style.display='none'; guide.innerHTML=''; return; }
    const a0=Math.max(0,Math.min(90,(mx-ml)/pw*90));
    const i=Math.max(0,Math.min(9,Math.round(a0/10)));
    const a=i*10;
    const gx=ml+slot*i+slot/2;
    const va=cmpPenAt(k.recA,k.pa.v,a);
    const vb=cmpPenAt(k.recB,k.pb.v,a);
    guide.innerHTML='<line x1="'+gx.toFixed(1)+'" y1="'+mt+'" x2="'+gx.toFixed(1)+'" y2="'+(mt+ph)+
      '" stroke="#ef4444" stroke-opacity=".8" stroke-dasharray="4 3"/>'+
      '<circle cx="'+(gx-slot*0.15).toFixed(1)+'" cy="'+phY(va).toFixed(1)+'" r="2.6" fill="#3b82f6" stroke="#fff" stroke-width="1"/>'+
      '<circle cx="'+(gx+slot*0.15).toFixed(1)+'" cy="'+phY(vb).toFixed(1)+'" r="2.6" fill="#f97316" stroke="#fff" stroke-width="1"/>';
    const unit=(k.srcA===k.srcB)?(k.srcA==='LO'?' mm':'（德马尔指数）'):'';
    tip.innerHTML='<b>柱状对比 · '+a+'°</b><br>'+
      '<span style="color:#3b82f6">●</span> A '+esc(k.labelA)+'：<b>'+cmpN(va,1)+'</b>'+unit+'<br>'+
      '<span style="color:#f97316">●</span> B '+esc(k.labelB)+'：<b>'+cmpN(vb,1)+'</b>'+unit+
      (k.srcA===k.srcB?('<br><span style="color:var(--dim)">较强：'+(va>vb?'A':'B')+'（差 '+cmpN(Math.abs(va-vb),1)+'）</span>'):'');
    const wr=el.getBoundingClientRect();
    const tw=tip.offsetWidth||240;
    let lx=(ev.clientX-wr.left)+14;
    if(lx+tw>wr.width-4) lx=Math.max(4,(ev.clientX-wr.left)-tw-14);
    tip.style.left=lx+'px';
    tip.style.top=Math.max(4,(ev.clientY-wr.top)-8)+'px';
    tip.style.display='block';
  };
  svg.addEventListener('mousemove',move);
  svg.addEventListener('mouseleave',()=>{ tip.style.display='none'; guide.innerHTML=''; });
}
function bindCmpKlineDiffHover(){
  const el=document.querySelector('#cmp_body .cmp-chart[data-cmp-kdiff]');
  if(!el||el.dataset.cmpKdiffBound) return;
  const k=CMP_KLINE;
  const svg=el.querySelector('svg'), tip=el.querySelector('.cmp-chart-tip');
  if(!k||!svg||!tip) return;
  el.dataset.cmpKdiffBound='1';
  const W=cmpNum(el.dataset.w)||720, H=cmpNum(el.dataset.h)||168;
  const ml=cmpNum(el.dataset.ml)||52, mr=cmpNum(el.dataset.mr)||14;
  const mt=cmpNum(el.dataset.mt)||14, mb=cmpNum(el.dataset.mb)||32;
  const ymax=cmpNum(el.dataset.ymax)||1;
  const pw=W-ml-mr, ph=H-mt-mb;
  const X=v=>ml+(v/90)*pw;
  const Y=v=>mt+ph/2-(v/ymax)*(ph/2);
  const guide=document.createElementNS('http://www.w3.org/2000/svg','g');
  guide.setAttribute('pointer-events','none');
  svg.appendChild(guide);
  const move=ev=>{
    const r=svg.getBoundingClientRect();
    if(!r.width||!r.height) return;
    const mx=(ev.clientX-r.left)*W/r.width;
    if(mx<ml-2||mx>W-mr+2){ tip.style.display='none'; guide.innerHTML=''; return; }
    const ang=Math.max(0,Math.min(90,(mx-ml)/pw*90));
    const va=cmpPenAt(k.recA,k.pa.v,ang);
    const vb=cmpPenAt(k.recB,k.pb.v,ang);
    const dv=va-vb;
    const gx=X(ang);
    guide.innerHTML='<line x1="'+gx.toFixed(1)+'" y1="'+mt+'" x2="'+gx.toFixed(1)+'" y2="'+(mt+ph)+
      '" stroke="#ef4444" stroke-opacity=".8" stroke-dasharray="4 3"/>'+
      '<circle cx="'+gx.toFixed(1)+'" cy="'+Y(dv).toFixed(1)+'" r="2.8" fill="#a855f7" stroke="#fff" stroke-width="1"/>';
    const same=k.srcA===k.srcB;
    const unit=same?(k.srcA==='LO'?' mm':'（德马尔指数）'):'（来源不同，仅参考）';
    const pct=(vb!==0)?(dv/Math.abs(vb)*100):null;
    tip.innerHTML='<b>A − B 差值</b><br>入射角 '+cmpN(ang,1)+'°<br>'+
      '<span style="color:#3b82f6">●</span> A '+esc(k.labelA)+'：<b>'+cmpN(va,1)+'</b>'+unit+'<br>'+
      '<span style="color:#f97316">●</span> B '+esc(k.labelB)+'：<b>'+cmpN(vb,1)+'</b>'+unit+'<br>'+
      '差值 <b>'+cmpN(dv,1)+'</b>'+unit+(pct!=null?('（相对 B '+ (pct>=0?'+':'') + cmpN(pct,1)+'%）'):'')+
      (dv>0?'<br>该角度 <b>A 更厚</b>':(dv<0?'<br>该角度 <b>B 更厚</b>':'<br>两者相同'));
    const wr=el.getBoundingClientRect();
    const tw=tip.offsetWidth||240;
    let lx=(ev.clientX-wr.left)+14;
    if(lx+tw>wr.width-4) lx=Math.max(4,(ev.clientX-wr.left)-tw-14);
    tip.style.left=lx+'px';
    tip.style.top=Math.max(4,(ev.clientY-wr.top)-8)+'px';
    tip.style.display='block';
  };
  svg.addEventListener('mousemove',move);
  svg.addEventListener('mouseleave',()=>{ tip.style.display='none'; guide.innerHTML=''; });
}
let CMP_BIG_KEY=null;
/* 3D 图「放大」独立大窗口（不是页面内缩放）：渲染一张大尺寸同类型 3D 图 */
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
function openCmpBig(key){
  const c=cmpSurfCtx();
  if(!c) return;
  const mode=String(CMP.surfMode||'3d');
  let html='', title='';
  if(key==='__overlay__'){
    if(c.cols.length<2) return;
    html=cmpSurface3dOverlay(c.cols,c.dax,c.scaleMax,c.aax,{big:true});
    title='叠加对比 · 全部选中弹药';
  }else{
    const rec=CMP.recs.get(key);
    if(!rec) return;
    title=rec.label;
    html=(mode==='bar')?cmpSurfaceBars(rec,c.dax,c.scaleMax,c.aax,{big:true})
                       :cmpSurface3d(rec,c.dax,c.scaleMax,c.aax,{big:true});
  }
  CMP_BIG_KEY=key;
  const mask=$('#cmpBigMask'), body=$('#cmpBigBody'), t=$('#cmpBigTitle');
  if(!mask||!body) return;
  if(t) t.textContent=title+'（放大）';
  body.innerHTML='<div class="cmp-surf">'+html+'</div>';
  mask.hidden=false;
  bindCmp3dHover();
}
function closeCmpBig(){ const m=$('#cmpBigMask'); if(m) m.hidden=true; CMP_BIG_KEY=null; }
function cmpBigRotate(dir){
  if(dir==='reset') CMP.yaw3d=null;
  else {
    const base=(CMP.yaw3d!=null)?CMP.yaw3d:CMP_YAW0;
    CMP.yaw3d=Math.max(0.15,Math.min(1.45,base+(dir==='cw'?0.22:-0.22)));
  }
  if(CMP_BIG_KEY) openCmpBig(CMP_BIG_KEY); else renderCmpBody();
}
function bindAmmoCompare(){
  const back=$('#cmp_back');
  if(back) back.onclick=()=>{ renderAmmoCatalog(); };
  const q=$('#cmp_q');
  if(q) q.oninput=()=>{ CMP.q=q.value; renderCmpCands(); };
  const cand=$('#cmp_cand');
  if(cand) cand.onclick=e=>{
    const btn=e.target.closest('button[data-cmp-add]');
    if(btn&&!btn.disabled) addCmpSel(btn.dataset.cmpAdd);
  };
  const sel=$('#cmp_sel');
  if(sel) sel.onclick=e=>{
    const btn=e.target.closest('button[data-cmp-del]');
    if(btn) delCmpSel(btn.dataset.cmpDel);
  };
  const ang=$('#cmp_ang');
  if(ang) ang.oninput=()=>{
    CMP.angle=Math.max(0,Math.min(90,parseFloat(ang.value)||0));
    updateCmpAngle();
    scheduleCmpBody();          // 图表里的「当前角度」标记 / 曲面红点也要跟着动
  };
  // 角度数字框：自由输入（0~90°，支持小数），滑块跟着走
  const angN=$('#cmp_angn');
  if(angN) angN.oninput=()=>{
    const v=parseFloat(angN.value);
    if(!isFinite(v)) return;
    CMP.angle=Math.max(0,Math.min(90,Math.round(v*10)/10));
    if(ang) ang.value=String(CMP.angle);
    updateCmpAngle();
    scheduleCmpBody();
  };
  // 目标装甲厚度：只影响转正/斜穿模型（口径/厚度比 x），不影响 0° 标称穿深
  const armorIn=$('#cmp_armor');
  if(armorIn) armorIn.onchange=()=>{
    const v=parseFloat(armorIn.value);
    if(!isFinite(v)) return;
    CMP.targetArmor=Math.max(10,Math.min(500,Math.round(v)));
    armorIn.value=String(CMP.targetArmor);
    updateCmpAngle();
    scheduleCmpBody();
  };
  const dst=$('#cmp_dist');
  if(dst) dst.oninput=()=>{
    const v=parseFloat(dst.value)||0;
    const cap=parseFloat(dst.max)||v;
    CMP.dist=Math.max(0,Math.min(cap,v));
    const lbl=$('#cmp_distv'); if(lbl) lbl.textContent=Math.round(CMP.dist)+' m';
    const dn=$('#cmp_distn'); if(dn) dn.value=String(Math.round(CMP.dist));
    scheduleCmpBody();          // 距离影响所有图表 → 合并重绘（rAF）
  };
  // 距离数字框：自由输入（0~上限），滑块跟着走；超出上限时自动放宽到输入值，避免"10000m 太大/太小"卡死
  const dstN=$('#cmp_distn');
  if(dstN) dstN.oninput=()=>{
    const v=parseFloat(dstN.value);
    if(!isFinite(v)) return;
    const cap=Math.max(parseFloat(dstN.max)||0,0)||CMP_DIST_CAP;
    CMP.dist=Math.max(0,Math.min(cap,v));
    if(dst){ dst.max=String(cap); dst.value=String(Math.round(CMP.dist)); }
    const lbl=$('#cmp_distv'); if(lbl) lbl.textContent=Math.round(CMP.dist)+' m';
    scheduleCmpBody();
  };
  // 曲面模式 / 旋转 / 放大：事件委派（body 会整体重绘，按钮不能逐次绑定）
  const body=$('#cmp_body');
  if(body) body.onclick=e=>{
    const mbtn=e.target.closest('button[data-cmp-mode]');
    if(mbtn){ CMP.surfMode=mbtn.dataset.cmpMode||'3d'; renderCmpBody(); return; }
    const rbtn=e.target.closest('button[data-cmp-rotate]');
    if(rbtn){
      const a=rbtn.dataset.cmpRotate;
      if(a==='reset') CMP.yaw3d=null;
      else {
        const base=(CMP.yaw3d!=null)?CMP.yaw3d:CMP_YAW0;
        CMP.yaw3d=Math.max(0.15,Math.min(1.45,base+(a==='cw'?0.22:-0.22)));
      }
      renderCmpBody();
      return;
    }
    const bbtn=e.target.closest('button[data-cmp-big]');
    if(bbtn){ openCmpBig(bbtn.dataset.cmpBig); return; }
  };
  // 「显示柱状对比」勾选框：常驻区块，勾掉只是不画图，其它图表不受影响
  if(body) body.onchange=e=>{
    const cb=e.target.closest('input[data-cmp-kl]');
    if(cb){ CMP.kline=!!cb.checked; renderCmpBody(); return; }
    // 折线图「显示差值 A−B」勾选框（每张图独立记忆）
    const dc=e.target.closest('input[data-cmp-diff]');
    if(dc){
      CMP_DIFF_ON[dc.dataset.cmpDiffKey]=!!dc.checked;
      renderCmpBody();
      return;
    }
    // 3D/柱状图的格栅密度、柱宽
    const gi=e.target.closest('input[data-cmp-grid]');
    if(gi){
      const v=parseInt(gi.value,10);
      if(isFinite(v)) CMP.gridN=Math.max(5,Math.min(30,v));
      renderCmpBody();
      return;
    }
    const bi=e.target.closest('input[data-cmp-barw]');
    if(bi){
      const v=parseFloat(bi.value);
      if(isFinite(v)) CMP.barW=Math.max(1,Math.min(16,v));
      renderCmpBody();
      return;
    }
    // 曲面图轴上限：change（失焦/回车）时重画，避免逐字重建让输入框丢焦点
    const axd=e.target.closest('input[data-cmp-axd]');
    const axa=e.target.closest('input[data-cmp-axa]');
    if(axd||axa){
      if(axd){ const v=parseFloat(axd.value); if(isFinite(v)) CMP.surfD=Math.min(CMP_DIST_CAP,Math.max(100,v)); }
      if(axa){ const v=parseFloat(axa.value); if(isFinite(v)) CMP.surfA=Math.min(90,Math.max(10,v)); }
      renderCmpBody();
    }
  };
}
/* ---------------- 选弹流程：① 选国家（整页上半） → ② 选中那国的载具（整页下半） → ③ 选该车弹药
 * 结构与样式照搬 _flags_preview.html（国家卡 .ccrow/.cc + 每国 section.country/.chead/.cards），
 * 颜色换成工具主题 token；图片走只读接口 /api/flag/<code> 与 /api/unitimg/<kind>/<id>。 */
const CMP_COUNTRIES=[
  {code:'usa',en:'USA'},{code:'germany',en:'Germany'},{code:'ussr',en:'USSR'},
  {code:'britain',en:'Britain'},{code:'japan',en:'Japan'},{code:'china',en:'China'},
  {code:'italy',en:'Italy'},{code:'france',en:'France'},{code:'sweden',en:'Sweden'},
  {code:'israel',en:'Israel'},
].map(c=>({code:c.code,en:c.en,cn:COUNTRY_CN['country_'+c.code]||c.code}));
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
const CMP_KIND_CN={tank:'坦克',air:'飞机',helicopter:'直升机',ship:'舰船',human:'飞行员'};
/* 预览页载具卡上的「军种」字样（空军/陆军/海军） */
const CMP_BRANCH_CN={tank:'陆军',air:'空军',helicopter:'陆军',ship:'海军',human:'飞行员'};
function cmpCountryUnits(cn){
  return (UNITS||[]).filter(u=>{
    const uc=COUNTRY_CN[u.country||'']||(u.country||'');
    return uc===cn;
  });
}
/* 该国 5 台代表性载具（坦克/飞机/舰船/直升机各一台 BR 最高的，再按 BR 补满 5 台） */
const CMP_PICK_N=5;
function cmpPickVehicles(cn,n){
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
/* ① 国卡（照搬预览页 .cc）：new_rank 横幅铺满 + 左下角小国旗 + 国名 / CODE · N 台 */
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
/* ② 下半：照搬预览页 section.country（大旗 + 国名 + 原始路径 + N 台载具 + 一排 5 张载具卡） */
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
/* 点国卡 / 下半大国旗：切到「载具」模式 + 把国家设成该卡的国家 + 显示现有科技树。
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
function cmpSelectCountry(code){
  const hit=cmpPrepareTreePick(code);
  if(!hit) return;
  buildFilters();                                        // 国家/类型筛选条同步到该国
  mode='vehicle'; MOD_ONLY=false;                        // 等价 setMode('vehicle') 的载具分支（避免异步竞态）
  $('#modeVehicle')?.classList.add('on');
  $('#modeMod')?.classList.remove('on');
  $('#modeAmmo')?.classList.remove('on');
  ['modeVehicle','modeMod','modeAmmo'].forEach((id,i)=>{
    const e=document.getElementById(id); if(e) e.setAttribute('aria-selected', String(i===0));
  });
  const vs=$('#viewSwitch'); if(vs) vs.style.display='';
  const qq=$('#q'); if(qq){ qq.placeholder='搜索载具名或 ID…'; qq.value=''; }
  showTree();                                            // 全屏科技树 + renderUnits()
  loadLayouts().then(()=>renderUnits()).catch(()=>{});    // 树布局就绪后重画（首次要拉 /api/techtree）
  if(typeof syncRail==='function') syncRail();
  cmpTreeBar(true);
}
/* 科技树里点车：把 unit 带回对比器，直接进第 3 步（按该车弹药过滤） */
function cmpTakeTreeUnit(uid){
  const u=(UNITS||[]).find(x=>x.id===uid);
  if(!u) return;
  CMP_TREE_PICK=false;
  cmpTreeBar(false);
  CMP.unit={id:u.id,name:u.name||u.id,kind:u.kind||''};
  CMP.unitFilter=null; CMP.unitAll=false; CMP.step='ammo';
  CMP.unitFilter=null; CMP.unitAll=false; CMP.step='ammo';
  mode='ammo'; MOD_ONLY=false;
  $('#modeVehicle')?.classList.remove('on');
  $('#modeMod')?.classList.remove('on');
  $('#modeAmmo')?.classList.add('on');
  ['modeVehicle','modeMod','modeAmmo'].forEach((id,i)=>{
    const e=document.getElementById(id); if(e) e.setAttribute('aria-selected', String(i===2));
  });
  setView('ammo');
  if(typeof syncRail==='function') syncRail();
  enterCmpAmmoStep();                                    // 读该车弹药 → 第 3 步列表（图标 + 过滤）
}
/* 科技树页左上角「← 返回对比器」浮动条 */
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
/* 「← 返回载具」：回到**真正的科技树**（不是对比器内部的第 2 步载具列表），
   并把刚选的那台车高亮 + 滚到视野中间。保留 CMP_TREE_PICK：在树里点另一台车可直接回
   对比器第 3 步；不想选了就点浮动条「← 返回对比器」。 */
async function cmpBackToVehicleTree(){
  const u=(CMP.unit&&(UNITS||[]).find(x=>x.id===CMP.unit.id))||null;
  if(!u){                                   // 没有载具上下文（纯按弹药查）→ 退回选国家
    CMP.step='country'; renderAmmoCompare(); return;
  }
  const c=CMP_COUNTRIES.find(x=>x.cn===u.country)||null;
  if(c){ CMP.ccode=c.code; CMP.ccn=c.cn; }
  CMP_TREE_PICK=true;
  VIEW='tree';                              // 强制科技树视图（不是老版列表）
  FILTER.country=u.country||'全部';
  FILTER.kind=u.kind||'tank';               // 用这台车真实的兵种（原来硬编码 tank）
  FILTER.water='全部';
  FILTER.q='';
  mode='vehicle'; MOD_ONLY=false;           // 等价 setMode('vehicle') 的载具分支，避免异步竞态
  $('#modeVehicle')?.classList.add('on');
  $('#modeMod')?.classList.remove('on');
  $('#modeAmmo')?.classList.remove('on');
  ['modeVehicle','modeMod','modeAmmo'].forEach((id,i)=>{
    const e=document.getElementById(id); if(e) e.setAttribute('aria-selected', String(i===0));
  });
  const vs=$('#viewSwitch'); if(vs) vs.style.display='';
  const qq=$('#q'); if(qq){ qq.placeholder='搜索载具名或 ID…'; qq.value=''; }
  if(typeof applyViewUI==='function') applyViewUI();
  setView('tree');
  buildFilters();
  try{ await loadLayouts(); }catch(e){}
  renderUnits();
  if(typeof syncRail==='function') syncRail();
  cmpTreeBar(true);
  _saveState();
  if(!cmpFocusTreeUnit(u.id)){
    toast('已回到科技树；这台车在折叠编组里 —— 点带「+」的格子展开即可看到它',6000);
  }
}
/* 在科技树里高亮 + 滚动到某台车；该车被折叠进编组时，退而高亮它所在的编组卡 */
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
function cmpGroupHasUnit(gid, uid){
  for(const ck in LAYOUTS){
    for(const cell of (LAYOUTS[ck].cells||[])){
      if(cell.id!==gid) continue;
      return (cell.children||[]).some(k=>k.id===uid);
    }
  }
  return false;
}
/* 「← 返回弹药列表」：**留在对比器里**，切到「按弹药查」的全库列表（清掉该车过滤），
   之后照常勾 2~4 发 → 确定选择；不再跳到工具的全库弹药管理页。 */
function cmpOpenAmmoLibrary(){
  CMP.unit=null; CMP.unitFilter=null; CMP.unitAll=false; CMP.q='';
  CMP.step='ammo';
  enterCmpAmmoStep();
}
/* 第 1 步整页：上半 10 张国卡（≈1/3）+ 1px 分割线 + 下半 10 国各一段（大旗+一排载具卡）竖排，整块可滚 */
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
    '<div class="cmp-note" style="margin-top:10px">下半是 10 国各一段（大旗 + 一排 5 张载具卡），可滚动；'+
    '点上面的国卡会高亮并平滑滚到对应那一段；点载具卡进入第 3 步看它的弹药。'+
    '国卡上的数字按 UNITS 里该国的条目数统计。</div>'+
    '<div class="cmp-bar" style="margin-top:10px"><span class="sp"></span>'+
    '<button type="button" class="sm" id="cmp_oldpick" title="临时入口：③ 选弹药完全接好后移除">'+
    '暂时跳到「搜索选弹」（旧界面）</button></div></div>';
  bindAmmoCompareSteps();
}
/* 第 2 步：选车 —— 可搜索 / 可筛选 / 可排序的载具列表（点一台进第 3 步） */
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
function renderCmpVList(){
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
  box.innerHTML=html||'<div class="cmp-note" style="padding:8px 4px">没有匹配的载具（换个关键词或类型试试）</div>';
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
function bindVehicleControls(){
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
function pickCmpVehicle(id){
  const u=(UNITS||[]).find(x=>x.id===id);
  if(!u) return;
  CMP.unit={id:u.id,name:u.name||u.id,kind:u.kind||''};
  CMP.unitFilter=null; CMP.unitAll=false;
  CMP.step='ammo';
  enterCmpAmmoStep();
}
function renderCmpVehicles(box){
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
function bindAmmoCompareSteps(){
  const back=$('#cmp_back');
  if(back) back.onclick=()=>{ renderAmmoCatalog(); };
  const backCc=$('#cmp_back_cc');
  if(backCc) backCc.onclick=()=>{ CMP.step='country'; renderAmmoCompare(); };
  const old=$('#cmp_oldpick');
  if(old) old.onclick=()=>{ enterCmpAmmoStep(); };
  const bp=$('#cmp_back_pick');
  if(bp) bp.onclick=()=>{ CMP.step='pick'; renderAmmoCompare(); };
  // 点国卡 = 高亮它 + 把下半平滑滚到对应的那段（不重绘替换）
  $$('#tabbox .cmp-cc').forEach(box=>{
    const go=()=>cmpSelectCountry(box.dataset.cmpCc||'');
    box.onclick=go;
    box.onkeydown=e=>{
      if(e.key==='Enter'||e.key===' '){ e.preventDefault(); go(); }
    };
  });
  // 点下半的载具卡 = 进第 3 步（看该车弹药）
  $$('#tabbox .cmp-vcard').forEach(el=>{
    const go=()=>pickCmpVehicle(el.dataset.cmpVp||'');
    el.onclick=go;
    el.onkeydown=e=>{
      if(e.key==='Enter'||e.key===' '){ e.preventDefault(); go(); }
    };
  });
  // 下半每国的大国旗 = 超链接 → 独立科技树页
  $$('#tabbox [data-cmp-tree]').forEach(btn=>{
    btn.onclick=()=>cmpSelectCountry(btn.dataset.cmpTree||'');
  });
  // 每段右上「科技树 →」→ 同样切到现有科技树（不再进自制的搜索列表页）
  $$('#tabbox [data-cmp-all]').forEach(btn=>{
    btn.onclick=()=>cmpSelectCountry(btn.dataset.cmpAll||'');
  });
}
/* 第 3 步：把该车的弹药从全局弹药库里挑出来（只读 /api/ammo/<unit>）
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
async function enterCmpAmmoStep(){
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
function renderAmmoCompare(){
  const box=$('#tabbox');
  if(CMP.step==='pick') return renderCmpPickPage(box);
  if(CMP.step==='vehicle') return renderCmpVehicles(box);
  if(CMP.step==='ammo') return renderCmpAmmoPicker();
  renderCmpCountries(box);
}
/* 主界面「选弹页」：已选弹药列表（图标 + 名称 + 弹种，可删）+ 现有全部对比内容；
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
    '<div class="cmp-note" style="margin:0 0 8px">点「<b>＋ 选国家 / 添加弹药</b>」→ 国家卡 → 科技树选车 → 在该车弹药列表里勾选 2~4 发 →「<b>确定选择</b>」回到这里；'+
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
function renderCmpAmmoPicker(){
  const box=$('#tabbox');
  const un=CMP.unit;
  const empty=CMP_POOL.length?''
    :'<div style="margin:0 0 10px;color:var(--bad);font-size:12px">全局弹药库没读到（<code>/api/ammo-library</code> 失败或为空），候选列表会是空的；稍后重试，或先看右上角服务状态。</div>';
  // 弹药库整条接口不可用（典型原因：游戏客户端正在跑，独占 client/aces.vromfs.bin）
  // 服务端已降级为「200 + 说明」；这里明确告知已切到「只读该车炮文件」
  const libDown=!!(CMP.unitFilter&&CMP.unitFilter.libDown);
  const libMsg=String((CMP.unitFilter&&CMP.unitFilter.libErr)||CMP_LIB_ERR||'');
  const isGameRunning=(CMP.unitFilter&&CMP.unitFilter.libReason==='game_running')||
                      CMP_LIB_REASON==='game_running'||/游戏运行中/.test(libMsg);
  const libWarn=!libDown?''
    :'<div style="margin:0 0 10px;color:var(--bad);font-size:12px">⚠ '+
      (isGameRunning?'<b>游戏运行中，弹药库暂不可用</b>（关闭游戏后刷新即恢复）'
                   :'全局弹药库 <code>/api/ammo-library</code> 暂不可用')+
      (!isGameRunning&&libMsg?('：'+esc(libMsg).slice(0,120)):'')+
      '。已改为<b>直接读该车的炮文件</b>：下面只列这台车档案里的真实弹药'+
      '（口径 / 初速 / 质量 / 装药都来自该车），不会被全库的其他弹药污染。</div>';
  const staleWarn=(CMP_LIB_STALE&&!libDown)
    ?'<div style="margin:0 0 10px;color:var(--warn,#b45309);font-size:12px">⚠ 弹药库接口刚才不可用，当前用的是<b>上次成功读取的缓存</b>（可能与当前版本略有差异）；关掉游戏后刷新即可重建。</div>'
    :'';
  // P1-5：本车没有炮弹数据时过滤无法生效 → 明确告知，不再静默放行（用户不会以为自己选错了车）
  const noShellWarn=(CMP.unitFilter&&CMP.unitFilter.hit==null)
    ?'<div style="margin:0 0 10px;color:var(--warn,#b45309);font-size:12px">⚠ '+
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
function openAmmoCompare(){
  CMP={sel:[],angle:0,q:'',dist:0,recs:new Map(),loading:new Set(),penMixed:false,surfMode:'3d',gridN:13,barW:4,yaw3d:null,targetArmor:100,kline:true,
    step:'pick',ccode:(CMP_COUNTRIES[0]||{}).code||'',ccn:(CMP_COUNTRIES[0]||{}).cn||'',
    vq:'',vkind:'all',vsort:'rank',vlimit:48,
    unit:null,unitFilter:null,unitAll:false};
  renderAmmoCompare();
  ensureCmpSlope().then(()=>renderCmpBody()).catch(()=>{});
}

/* ==================================================================== 状态轮询 */
let pollTimer=null;
const WARM_LABELS={ammo_lib:'弹药库',fieldopts:'弹种选项',rack_lib:'挂架库',ammo_cat:'弹药管理',elec:'电子设备',avionics:'航电目录'};
/* 状态轮询必须**只有一条链**。
   原来 poll() 结尾自己 setTimeout(poll,...) 排下一轮，同时又有个 setInterval(poll,3000)：
   每次 interval 打出来的 poll 结束后又各自排一条新链 → 链数越滚越多（页面挂几小时就
   上万条 /api/status 堆在浏览器连接池里，最后 net::ERR_INSUFFICIENT_RESOURCES、
   整个页面卡死「点了完全没反应」）。
   现在：加防重入 + 只由 poll() 自己排下一轮，interval 那一份去掉。 */
let _pollBusy=false;
async function poll(){
  if(_pollBusy) return;
  _pollBusy=true;
  try{ await pollBody(); }
  finally{
    _pollBusy=false;
    setTimeout(poll,(window._status&&window._status.busy)?1200:4000);
  }
}
async function pollBody(){
  const j=await api('/api/status').catch(()=>({}));
  // 网络错误对象只有 {error,timeout}，没有 port；真实 /api/status 响应必带 port。
  // 用 'port' in j 区分「服务端 boot 失败」与「请求超时/断连」，避免把网络抖动误报成启动失败。
  if(j.ready){$('#st').textContent=I18N.t('ui.js.290');$('#st').className='badge ok'}
  else if(j.error && ('port' in j)){$('#st').textContent=I18N.t('ui.js.011');$('#st').className='badge bad'}
  else {$('#st').textContent=I18N.t('ui.js.291');$('#st').className='badge warn'}
  // 服务就绪后必须收起「服务未就绪」横幅：以前只在「某次响应恰好带 ready 字段」时才收，
  // 而 poll() 只跑一次，启动慢/中途重启后横幅会一直挂着（状态徽标已是「就绪」）。
  // 显示横幅仍由 _apiRaw 的 503 分支负责（含 booting 20s 内不打扰的抑制）。
  try{
    const bnr=document.getElementById('notReadyBanner');
    if(bnr && j.ready) bnr.hidden=true;
  }catch(e){}
  // 页面是旧版本时明确提示刷新：改了前端但用户一直看旧页面，会以为「修了个寂寞」
  try{
    const sv=String(j.toolVersion||'').replace(/^v/i,'').trim();
    const pv=String(window.__WTV||'').replace(/^v/i,'').trim();
    if(sv && pv && sv!==pv && !window.__verDriftShown){
      window.__verDriftShown=true;
      toast('检测到服务已更新到 v'+esc(sv)+'，当前页面还是 v'+esc(pv)+' —— 请按 Ctrl+F5 刷新页面（或关掉标签重开 8850）',20000,true);
    }
  }catch(e){}
  if(!dirtySeeded && (j.ready || j.dirty)){
    // B5：初始播种改用服务端字段级条数（/api/pending.count）——dirty 里的「文件数」会被
    // 同值重写 / 全局表放大，直接拿来当条数会虚高。syncDirtyFromServer 成功后自己置 dirtySeeded。
    syncDirtyFromServer();
  }
  // Mod/ 目录（跨国 / 自定义副本）还没被游戏重建消费 → 计入「已改 N 项」，让保存按钮亮起来
  const _mods=(j&&j.mods)||{};
  MODS_PENDING=(_mods.pending? Math.max(1, Number(_mods.value||_mods.count||0)||1) : 0);
  if(j.meta){$('#barProg').style.width=(j.meta.total? (100*j.meta.done/j.meta.total):0)+'%'}
  // 后台预热（目录/挂架库/弹药视图等）读取进程条：有在跑的预热就显示，别让用户干等
  const wu=j.warmup||{};
  const wuKeys=Object.keys(wu);
  const wuDone=wuKeys.filter(k=>wu[k]==='done').length;
  const wuRunning=wuKeys.filter(k=>wu[k]==='running');
  if(!j.busy && wuRunning.length){
    const names=wuRunning.map(k=>WARM_LABELS[k]||k).join('、');
    $('#barMsg').textContent=`预热中：${names}（${wuDone}/${wuKeys.length} 完成）`;
  }
  else if(!j.busy && wuKeys.length && wuDone<wuKeys.length){
    $('#barMsg').textContent=`预热 ${wuDone}/${wuKeys.length} 完成（失败的项会在用到时按需重建）`;
  }
  if(j.busy){
    const steps=j.progress||[];
    const cur=steps.slice(-1)[0]||'';
    $('#barMsg').textContent=`${j.busy}（${steps.length} 步）${cur?'：'+cur:''}`;
    // 进度条：装机约 7~8 个大步骤，按步数推进给个能动的反馈
    $('#barProg').style.width=Math.min(96, steps.length*13)+'%';
  }else{
    $('#barProg').style.width='0%';
    if(j.lastInstall){$('#barMsg').textContent='上次安装：'+(j.lastInstall.ok?'成功':'失败')+
      '　'+(j.lastInstall.when||'')+(j.lastInstall.error?('　'+j.lastInstall.error.slice(0,80)):'')}
  }
  if(j.log&&j.log.length&&dirtyCount()&&!j.busy){
    // 各语言界面优先用服务端已翻好的 logLangs（前端不再翻 → 无抽风、无词表漏翻）
    const _lang=(window.I18N&&I18N.lang)||'zh';
    const _lg=(j.logLangs&&j.logLangs[_lang]&&j.logLangs[_lang].length)?j.logLangs[_lang]:j.log;
    $('#barMsg').textContent=_lg.slice(-1)[0];
  }
  // 状态栏文字每轮询都会重写（写的是服务端中文），必须**立刻**翻一遍，
  // 否则会先显示中文、等 MutationObserver 30ms 防抖后再翻成日文 → 状态栏中日抽风。
  if(window.I18N){ try{ I18N.apply($('#barMsg')); }catch(e){} }
  if(UNITS.length&&j.units&&j.units>UNITS.length){/* 载具数量变化后请重新加载 */}
  if(j.meta&&!j.meta.running&&!window._metaDone){window._metaDone=1;loadUnits()}
  window._status=j;
  updateDirtyBadge();
}

/* ==================================================================== 载具列表 */
async function loadUnits(){
  const j=await api('/api/units');
  if(Array.isArray(j)){UNITS=j}
  else toast('载具列表读取失败：'+esc((j&&j.error)||'返回格式异常')+'（沿用上次的数据）',9000,true);   // B7
  await loadLayouts();      // 科技树布局（服务端按 shoptree.py 算好）
  await loadCrossUnits();   // 问题 1：自定义 / 跨国载具（不在 shop.blk 里，单独一栏）
  renderUnits();
}
function buildFilters(){
  const kinds=[['tank','坦克'],['air','飞机'],['helicopter','直升机'],['ship','舰船'],['human','飞行员']];
  $('#kindChips').innerHTML=`<span class="lbl">载具</span>`+kinds.map(([k,n])=>
    `<button type="button" class="${FILTER.kind===k?'on':''}" data-kind="${k}" aria-pressed="${FILTER.kind===k}">${n}</button>`).join('');
  const cs=['全部',...new Set(UNITS.map(u=>u.country))];
  $('#countryChips').innerHTML=`<span class="lbl">国家</span>`+cs.map(c=>
    `<button type="button" class="${FILTER.country===c?'on':''}" data-c="${c}" aria-pressed="${FILTER.country===c}">${c}</button>`).join('');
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
const ROMAN=['','I','II','III','IV','V','VI','VII','VIII','IX'];
function rankLabel(r){
  const n=parseInt(r);
  if(isNaN(n)||n<1) return '无等级';
  const t=ROMAN[n]||n;
  return t+' 级';
}
/* ===== 科技树数据：/api/techtree（服务端按 shoptree.py = 游戏 shoptree.nut 算好的布局） ===== */
const LAYOUTS={};   // "country_xxx/army" -> layout
let LAYOUTS_LOADING=null;
async function loadLayouts(){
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
const KIND2TYPE={tank:['army'], air:['aviation'], helicopter:['helicopters'], ship:['ships','boats']};
function layoutCountry(lay){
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
function layoutFor(country, kind, water){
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

/* ===== 自定义 / 跨国载具（问题 1）=====
 * 这些是工具写进 Mod/wt_cross_nation/vehicles.json 的副本（跨国复制 / 自定义换国家 /
 * 隐藏载具批量进高级栏），**不在游戏原版 shop.blk 里**，所以没法塞进科技树的格子
 * （树位是游戏 shop.blk 决定的行列，硬塞会重叠/串线）。改为在科技树视图顶部给一条
 * 「自定义 / 跨国载具」栏：明确标识 + 点卡片看母体 + × 一键干净移除。 */
let CROSS_UNITS=[];
async function loadCrossUnits(){
  try{
    const j=await api('/api/cross-mod');
    if(j&&Array.isArray(j.items)) CROSS_UNITS=j.items;
    else if(j&&j.error) toast('自定义/跨国载具读取失败：'+esc(j.error)+'（沿用上次的数据）',8000,true);   // B7
  }catch(e){
    toast('自定义/跨国载具读取失败：'+esc((e&&e.message)||e)+'（沿用上次的数据）',8000,true);   // B7
  }
  return CROSS_UNITS;
}
function crossCountryName(it){
  return it.countryCn||COUNTRY_CN[it.country]||String(it.country||'').replace(/^country_/,'')||'—';
}
function crossKindName(k){
  return ({tank:'陆军',air:'飞机',helicopter:'直升机',ship:'舰船'})[k]||'';
}
/* 旧服务端（还没重启）的 /api/cross-mod 条目没有 kind 字段 → 从母体单位索引里推，
   这样筛选和卡片上的类型在「新前端 + 旧服务端」下也是对的。 */
function crossKindOf(it){
  return it.kind || ((it.unit && unitById(it.unit)) || {}).kind || '';
}
function crossMetaLine(it){
  const parts=[crossCountryName(it), crossKindName(crossKindOf(it)),
               it.rank?rankLabel(it.rank):'',
               it.battleRating!=null?('BR '+num(it.battleRating)):''];
  return parts.filter(Boolean).join(' · ');
}
function crossUnitMatches(it){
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
function crossUnitImg(it){
  const fb=`/api/icon/${encodeURIComponent(it.icon||it.unit||it.id||'')}`;
  const kind=crossKindOf(it);
  // 新服务端直接给 img（母体侧视图，没有侧视图的用图标）；旧服务端没有 img → 自己拼 mother unitimg
  const primary = it.img || ((kind&&it.unit)?`/api/unitimg/${encodeURIComponent(kind)}/${encodeURIComponent(it.unit)}`:'');
  const src=primary||fb;
  return `<img class="tt-ico" src="${esc(src)}" loading="lazy" alt=""
    onerror="if(this.dataset.fb){this.style.visibility='hidden'}else{this.dataset.fb='1';this.src='${fb}'}">`;
}
function crossUnitsStripHtml(){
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
function bindCrossStrip(){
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
async function crossRemoveUnit(id, name){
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
function openCrossManage(){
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

function renderUnits(){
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
function techTreeCountryPicker(){
  /* 国家选择只保留筛选行一处入口，空态只给引导（不再重复渲染一排国家按钮） */
  return `<div class="tt-pick"><div class="tt-pick-h">科技树按国家分页（和游戏一致）</div>
    <div class="hint">请在上方「国家」筛选行选择国家</div></div>`;
}
function bindTreeClicks(){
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

/* 组（折叠载具）点开：在被点格子旁弹出竖排成员列表（对应游戏 shopGroup.blk） */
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
      <div class="tt-info"><div class="ttn">${esc(u.name)}${u.isNew?' <span class="tag ok">新</span>':''}</div><div class="tti">${rankLabel(u.rank)}${u.battleRating!=null?' · BR '+num(u.battleRating):''}</div></div></div>`).join('');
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

/* ===== 科技树渲染：按服务端 tree/sections/ranksHeight/lines 摆格子；
        支持「等级带折叠」（对应游戏 shopRankTable.isCollapsed + collapsed_icons） ===== */
let TREE_COL={};
try{ TREE_COL=JSON.parse(localStorage.getItem('wt_tree_col')||'{}')||{}; }catch(e){ TREE_COL={}; }
/* 载具查找（ID 大小写不一致：shop.blk 里写 ussr_t_26E，目录里可能是 ussr_t_26e） */
let _UMAP=null, _ULOW=null;
function unitIndex(){
  if(_UMAP && _UMAP.__n===UNITS.length) return;
  _UMAP={__n:UNITS.length}; _ULOW={};
  UNITS.forEach(u=>{ _UMAP[u.id]=u; _ULOW[String(u.id).toLowerCase()]=u; });
}
function unitById(id){
  unitIndex();
  return _UMAP[id]||_ULOW[String(id||'').toLowerCase()]||null;
}
/* 单位标签：显示名 (unit_id)。同名车/占位车很多，挂载类提示必须写清楚改的是哪台车。 */
function unitTag(uid){
  const id=String(uid||'');
  if(!id) return '';
  const u=unitById(id);
  const nm=(u&&u.name)||id;
  if(!nm||nm===id) return id;
  if(nm.includes('('+id+')')) return nm;          // 名字里已带 ID 后缀
  return nm+' ('+id+')';
}
/* 挂载/武器类改动统一提示：明确写出「只在单位 xxx 上生效」 */
function toastUnitChange(msg, uid){
  const t=unitTag(uid||curUnit);
  toast(msg+(t?`　·　此改动仅在单位 ${esc(t)} 上生效`:''), 9000);
}
function ttColKey(rank){ return FILTER.country+'/'+FILTER.kind+'#'+rank; }
function isTtCollapsed(rank){ return !!TREE_COL[ttColKey(rank)]; }
function setTtCollapsed(rank,v){
  const k=ttColKey(rank);
  if(v) TREE_COL[k]=1; else delete TREE_COL[k];
  try{ localStorage.setItem('wt_tree_col', JSON.stringify(TREE_COL)); }catch(e){}
}
/* 尺寸自适应：列宽按容器可用宽度算（= 游戏 shop_width 规则，但下限放宽以便窄窗也放得下）；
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
      <div class="tt-info"><div class="ttn">${esc(grp&&c.name?c.name:u.name)}${u.isNew?'<span class="tag ok" style="margin-left:3px">新</span>':''}${grp?`<span class="ttg" data-grp="${esc(c.id)}" title="展开该组">+${c.children.length-1}</span>`:''}</div><div class="tti">${u.cls?esc(u.cls):''}${u.battleRating!=null?' · BR '+num(u.battleRating):''}</div></div></div>`;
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

function so(u){ const o=u.shopOrder; return (o!=null&&o>=0)?o:999999; }


/* ===== 载具视图：科技树 / 老版列表（两个并列视图） ===== */
let VIEW=(()=>{ try{ return localStorage.getItem('wt_view')||'tree'; }catch(e){ return 'tree'; } })();
function applyViewUI(){
  const t=$('#viewTree'), l=$('#viewList');
  if(t){ t.classList.toggle('on',VIEW==='tree'); t.setAttribute('aria-selected',VIEW==='tree'?'true':'false'); }
  if(l){ l.classList.toggle('on',VIEW==='list'); l.setAttribute('aria-selected',VIEW==='list'?'true':'false'); }
  const vs=$('#viewSwitch'); if(vs) vs.style.display='';
}
/* 注意：不要用 setView 这个名字 —— 原来已有一个 setView 负责切换 body 的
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
/* 老版列表 UI：按等级分组（可折叠），点行进详情 */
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
        <div class="n">${esc(u.name)}${u.isNew?' <span class="tag ok" title="发布日 '+(esc(u.releaseDate||'')||'未知')+'（60 天内/未来）">新</span>':''}${u.premium?' <span class="tag">高级</span>':''}</div>
        <div class="i">${esc(u.id)}${u.cls?' · '+esc(u.cls):''}${u.battleRating!=null?' · BR '+num(u.battleRating):''}</div></div>`).join('');
    html+='</details>';
  });
  return `<div class="tt-list">${html||'<div class="hint" style="padding:10px">没有匹配</div>'}</div>`;
}
function renderUnitList(list){
  // 问题 1：列表视图也带上自定义/跨国载具栏（同样可一键移除）
  $('#unitlist').innerHTML=`<div class="tt-custom-wrap">${crossUnitsStripHtml()}<div style="flex:1;min-height:0;display:flex;flex-direction:column">${unitListHtml(list)}</div></div>`;
  $$('#unitlist .u').forEach(e=>e.onclick=async()=>{if((await flushPendingEdits())===false) return;await openUnit(e.dataset.u)});
  bindCrossStrip();
}
$('#viewTree').onclick=()=>setUnitView('tree');
$('#viewList').onclick=()=>setUnitView('list');
applyViewUI();
$('#q').oninput=e=>{FILTER.q=e.target.value;if(mode==='ammo')renderAmmoCatalog();else renderUnits()};

/* ==================================================================== 打开载具 */
async function openUnit(uid){
  const mySeq=++_openSeq;      // 本次打开序号：后续异步完成时对不上就丢弃
  // B3：只缓存「确实属于当前车」的数据。以前这里无条件把全局 A/M/AIR 存到 curUnit 名下，
  // 连着点 A→B→C 时 B 还没加载完，就用 A 的数据覆盖了 B 的缓存（再点回 B 显示成 A）。
  if(curUnit && A && String(A.unit||'')===String(curUnit)){ UNIT_CACHE.set(curUnit,{A,M,AIR}); }
  curUnit=uid;
  showDetail();                     // 点载具 → 跳到详情界面（隐藏科技树）
  _saveState();                    // 先存「当前载具」，避免读取失败时丢状态
  const kind=currentKind();
  if(kind!==curKind){curKind=kind;tab=KIND_TABS[kind][0][0];}
  $$('#unitlist [data-u]').forEach(e=>e.classList.toggle('on',e.dataset.u===uid));
  renderTabs(kind);
  $('#crumbs').innerHTML='';
  // 缓存命中：立即渲染缓存数据（连改多辆时切换回来秒开、不丢），后台再静默刷新
  let hit=UNIT_CACHE.get(uid);
  if(hit && !(hit.A && String(hit.A.unit||'')===String(uid))){   // B3：缓存里的数据不是这台车的 → 丢弃
    UNIT_CACHE.delete(uid); hit=null;
  }
  if(hit){
    A=hit.A; M=hit.M; AIR=hit.AIR;
    renderTab(); updateCrumbs(); updateDirtyBadge();
  }else{
    $('#tabbox').innerHTML='<div class="hint">读取中…</div>';
  }
  const [a,m,air]=await Promise.all([
    api('/api/tank/'+encodeURIComponent(uid)),
    (tab==='ammo'||tab==='overview')?api('/api/ammo/'+encodeURIComponent(uid)):Promise.resolve(null),
    (kind==='air'||kind==='helicopter')?api('/api/air/'+encodeURIComponent(uid)):Promise.resolve(null)]);
  if(mySeq!==_openSeq)return;   // 期间又切换了载具/页签，丢弃这份过期结果
  if(a.error||!a){
    // B4：打开失败 → 旧车的 A/M/AIR 必须清掉，否则页面继续显示上一台车的数据（改错车）
    A=null; M=null; AIR=null; UNIT_CACHE.delete(uid);
    $('#tabbox').innerHTML='<div class="alert">载具读取失败：'+esc((a&&a.error)||'未知错误')+'（没有加载任何数据，请重试）</div>';
    updateCrumbs(); updateDirtyBadge(); return;
  }
  A=a; M=(m&&!m.error)?m:null; if(m&&m.error) toast('弹药读取失败：'+esc(m.error));
  AIR=(air&&!air.error)?air:null; if(air&&air.error) toast('飞机数据读取失败：'+esc(air.error));
  UNIT_CACHE.set(uid,{A,M,AIR});
  renderTab();
  updateCrumbs();
  updateDirtyBadge();
  _saveState();
}
function _saveState(){
  try{
    localStorage.setItem('wt_state', JSON.stringify({
      unit: curUnit, tab, mode, kind: curKind, filter: {...FILTER, q:''},
    }));
  }catch(e){}
}
function _loadState(){
  try{
    const raw=localStorage.getItem('wt_state');
    return raw ? JSON.parse(raw) : null;
  }catch(e){ return null; }
}
window.addEventListener('beforeunload', _saveState);
window.addEventListener('pagehide', _saveState);
// 未保存改动检测：还有没安装的改动时，关闭/刷新页面前弹浏览器确认，防止小白改完没保存就关掉
window.addEventListener('beforeunload', e=>{
  try{ if(dirtyCount()>0){ e.preventDefault(); e.returnValue='还有未安装的改动，直接离开会丢失，确定？'; return e.returnValue; } }catch(_){}
});
// 定时自动落内存：当前页签未提交的输入每 30s 自动写进服务器内存，防崩溃/断电丢失
setInterval(()=>{ try{ if(dirtyCount()>appliedChanges){ flushPendingEdits(); } }catch(_){} }, 30000);
function updateCrumbs(){
  const name=A?A.name:'未选载具';
  const label=((KIND_TABS[curKind]||[]).find(([k])=>k===tab)||[,''])[1]||'';
  // 面包屑：单位修改 › 陆军 › 德国 › 虎式 › 性能（层级路径，像 C盘›a›b›c）
  let country='';
  try{ const u=UNITS.find(x=>x.id===(A&&A.unit)); if(u&&u.country) country=COUNTRY_CN[u.country]||String(u.country).replace(/^country_/,''); }catch(_){}
  const parts=['单位修改'];
  if(KIND_CN[curKind]) parts.push(KIND_CN[curKind]);
  if(country) parts.push(country);
  parts.push(name);
  if(label) parts.push(label);
  const back='<button type="button" class="sm" id="btnBackTree" title="返回一览">← '+(VIEW==='list'?'列表':'科技树')+'</button>';
  const crumb=parts.map((p,i)=> i===parts.length-1 ? `<b>${esc(p)}</b>` : `<span class="cprev">${esc(p)}</span>`).join('<span class="sep">›</span>');
  // 一键还原：本车本体数据 → 底包（client-base）原版初始值；mod 新增载具无原版 → 置灰 + 提示
  let rest='';
  if(A && A.restorable===true){
    rest='<button type="button" class="sm" id="btnRestoreVehicle" style="margin-left:auto"'
      +' title="把该载具本体数据（单位 blk）还原为原版初始值——不含弹药/武器/wpcost 备弹。还原弹药请用弹药页的「还原此武器原值」或备弹旁的「还原备弹」（生成待改动，点「保存并安装到游戏」后落地）">↺ 还原</button>';
  }else if(A && A.restorable===false){
    rest='<button type="button" class="sm" id="btnRestoreVehicle" style="margin-left:auto" disabled'
      +' title="mod 新增载具，无原版可还原（底包里没有该载具的 blk）">↺ 还原</button>';
  }
  $('#crumbs').innerHTML=back+crumb+rest;
  const bb=$('#btnBackTree'); if(bb) bb.onclick=()=>showTree();
  const br=$('#btnRestoreVehicle'); if(br) br.onclick=restoreVehicle;
}
/* 原生 confirm()/alert() 的内容不在 DOM 里，i18n 的 MutationObserver 翻不到 → 显式按 key 取译文。
   中文（默认语言）时 I18N.t 返回的就是 zh 表原文（{tN} 已按 params 替换），输出与改前逐字一致；
   i18n 未加载 / 该 key 未收录时回退传入的中文原文（并自己替换 {tN}），不会出现空弹窗。 */
function trText(key, zhText, params){
  try{
    if(window.I18N && I18N.t){
      const v=I18N.t(key, params);
      if(v && v!==key) return v;
    }
  }catch(_){}
  let s=String(zhText==null?'':zhText);
  if(params) Object.keys(params).forEach(k=>{ s=s.split('{'+k+'}').join(String(params[k])); });
  return s;
}
/* 一键还原：把当前载具「本体数据」（单位 blk）还原成底包（client-base）原版初始值。
 * 走 /api/save 的 kind=restore_vehicle（服务端从底包读原版 blk 整棵写回内存 edited），
 * 逐字段 diff 由 /api/pending 的 _diff_section 自动生成，落地仍走「保存并安装到游戏」。 */
async function restoreVehicle(){
  if(!curUnit || !A) return;
  const unit=curUnit;
  if(A.restorable===false){ toast('mod 新增载具，无原版可还原'); return; }
  if(!confirm(trText('ui.text.9912','确定把「{t1}」的本体数据还原为原版初始值？\n还原会覆盖该载具本次会话里所有未安装的本体改动（含本页未提交的输入），生成「待改动」；点「保存并安装到游戏」后才真正落地。',{t1:esc(A.name||unit)}))) return;
  let j;
  try{ j=await post('/api/save',{changes:[{kind:'restore_vehicle', unit}]}); }
  catch(e){ toast('还原失败：'+esc((e&&e.message)||e),12000,true); return; }
  if(!j || !j.ok){
    const bad=(j&&j.results||[]).filter(r=>!r.ok);
    toast('还原失败：'+(bad.length?bad.map(b=>esc(b.kind+' → '+b.error)).join('；'):esc((j&&j.error)||'未知错误')),12000,true);
    return;
  }
  const r=(j.results||[]).find(x=>x.kind==='restore_vehicle');
  if(r && r.restored===false){
    toast('该载具本体已是原版，无需还原（「↺ 还原」只还原载具本体/单位 blk，不含弹药/武器/wpcost 备弹；要还原弹药改动请用弹药页「还原此武器原值」或备弹旁的「还原备弹」）',9000);
    return;
  }
  await refetchData();               // 让 A/M/AIR 反映原版值（重渲染不会再丢）
  renderTab(); updateCrumbs(); updateDirtyBadge();
  await syncDirtyFromServer();       // 用服务端 /api/pending 的字段级条数校准徽章
  /* 条数缺失时按 0 显示：旧版会留一个空位（「已生成还原待改动  项」），
     非中文界面下 i18n 的 {t1} 模板要求至少 1 个字符，会因此保持中文。 */
  toast('已生成还原待改动 '+(r&&r.count!=null?r.count:0)+' 项（本体数据 → 原版初始值），点「保存并安装到游戏」落地',9000);
}
/* 大块按钮：点一下 → #tabs 只显示该组页签，并自动切到该组第一个页签 */
$('#tabGroups').onclick=async e=>{
  const b=e.target.closest('button'); if(!b||b.disabled)return;
  const gk=b.dataset.g;
  const kind=curKind||currentKind();
  const list=groupTabs(kind,gk); if(!list.length)return;
  const first=list[0][0];
  if(first!==tab){
    // B1：先 flush 再改导航状态——失败就直接返回，tabGroup 也不能提前改（否则回退时状态已脏）
    if((await flushPendingEdits())===false) return;
    tab=first;
  }
  tabGroup=gk;
  renderTabs(kind);
  if(curUnit){ renderTab(); updateCrumbs(); }
  _saveState();
};
$('#tabs').onclick=async e=>{
  const b=e.target.closest('button'); if(!b)return;
  const newTab=b.dataset.t;
  if(newTab===tab)return;
  if((await flushPendingEdits())===false) return;   // B1：写失败 → 不切页签（输入保留）
  tab=newTab;
  renderTabs(curKind||currentKind());
  if(curUnit){
    // 轻量切换：A 已加载，直接重渲染（ammo/air 数据没拉过时各 render 会自己懒加载），
    // 不再整页 openUnit 重新拉三份数据——多次换页后界面就不会越切越慢。
    renderTab();
    updateCrumbs();
    _saveState();
  } else _saveState();
};
/* ===== 数值输入框增强：百分比微调按钮 + Delta 差值 =====
 * 需求（玩家 PRD）：气动这类「不敢调」的数值框，希望有 0.01% / 0.1% / 1% 的百分比步长微调；
 * 聚焦/悬停时显示「原值 → 新值 (变化%)」。百分比而不是绝对值 —— 气动字段量级差很大
 * （OswaldsEfficiencyNumber 0.8 ↔ Wingspan 11.2 ↔ FlowInertia 几万），百分比才通用。
 *
 * 实现要点：
 *  · 只增强 .kv > div > input（label+input 的字段格）；表格里的输入框不动，避免撑坏列宽。
 *  · 跳过 checkbox/radio/file、data-bool、向量（data-vec2/3）、非数字（原值和现值都解析不出）。
 *  · 整数（data-int，如某些计数/备弹）不给百分比按钮（0.1% 会被取整吞掉），但保留 Delta 显示。
 *  · 步进：v × (1 ± pct/100)，精度先按「当前输入的小数位」保留；若百分比太小被取整吞掉，
 *    再自动多留 1~3 位小数（保证点一下一定有变化）。
 *  · 改值后派发 input/change 事件，沿用现有的 changed 标记 / collectChanges / 脏计数逻辑。
 *  · 原值取 input.dataset.orig（该字段当前内存值，重渲染后由 A 刷新），不是默认值。
 */
function numDecimals(s){
  const m=String(s==null?'':s).trim().match(/\.(\d+)$/);
  return m?m[1].length:0;
}
function enhanceNumInputs(root){
  if(!root||!root.querySelectorAll) return;
  const inputs=[...root.querySelectorAll('.kv > div > input')];
  for(const inp of inputs){
    if(inp.dataset.numx) continue;
    if(inp.type==='checkbox'||inp.type==='radio'||inp.type==='file'||inp.type==='range') continue;
    if(inp.hasAttribute('data-bool')||inp.hasAttribute('data-vec2')||inp.hasAttribute('data-vec3')) continue;
    const s0=String(inp.value==null?'':inp.value).trim(), o0=String(inp.dataset.orig==null?'':inp.dataset.orig).trim();
    if(s0!=='' && !isFinite(parseFloat(s0))) continue;
    if(o0!=='' && !isFinite(parseFloat(o0))) continue;
    if(s0==='' && o0==='') continue;
    inp.dataset.numx='1';
    const isInt=inp.hasAttribute('data-int');
    const wrap=document.createElement('span');
    wrap.className='numx';
    wrap.innerHTML=(isInt?'':'<button type="button" data-numx="dn" title="按步长 −pct%（当前值 × (1−pct%)）">−</button>'
        +'<select class="numx-step" title="微调步长（百分比）：0.01% / 0.1% / 1%">'
        +'<option value="0.01">0.01%</option><option value="0.1" selected>0.1%</option><option value="1">1%</option></select>'
        +'<button type="button" data-numx="up" title="按步长 +pct%（当前值 × (1+pct%)）">+</button>')
      +'<span class="numx-delta" title="该字段：内存原值 → 现在输入框里的值（变化率）"></span>';
    inp.after(wrap);
    const dlt=wrap.querySelector('.numx-delta');
    const step=dir=>{
      const pct=parseFloat(wrap.querySelector('.numx-step').value)||0.1;
      const curS=String(inp.value||'').trim();
      const cur=parseFloat(curS);
      if(!isFinite(cur)) return;
      const target=cur*(1+dir*pct/100);
      let dec=Math.min(8,Math.max(numDecimals(curS),2));
      let nv=+target.toFixed(dec);
      if(nv===cur){                       // 值太小/步子太小被取整吞掉 → 多留几位小数，保证一定变化
        for(let d=dec+1;d<=8;d++){ const t=+target.toFixed(d); if(t!==cur){ dec=d; nv=t; break; } }
      }
      if(nv===cur) return;
      inp.value=String(nv);
      inp.dispatchEvent(new Event('input',{bubbles:true}));
      inp.dispatchEvent(new Event('change',{bubbles:true}));
      updateDelta();
    };
    const updateDelta=()=>{
      const s=String(inp.value==null?'':inp.value).trim();
      const o=String(inp.dataset.orig==null?'':inp.dataset.orig).trim();
      const a=parseFloat(o), b=parseFloat(s);
      if(o===''||s===''||!isFinite(a)||!isFinite(b)||Math.abs(b-a)<=1e-12){
        dlt.textContent=''; dlt.classList.remove('on','up','down'); return;
      }
      const pct=((b-a)/Math.abs(a||1))*100;
      dlt.textContent=o+' → '+s+' ('+(pct>0?'+':'')+pct.toFixed(1)+'%)';
      dlt.classList.add('on'); dlt.classList.toggle('up',b>a); dlt.classList.toggle('down',b<a);
    };
    if(!isInt){
      wrap.querySelector('[data-numx="dn"]').onclick=()=>step(-1);
      wrap.querySelector('[data-numx="up"]').onclick=()=>step(1);
    }
    inp.addEventListener('input',updateDelta);
    inp.addEventListener('change',updateDelta);
    inp.addEventListener('focus',updateDelta);
    inp.addEventListener('mouseenter',updateDelta);
    updateDelta();
  }
}
/* 异步渲染（懒加载/弹窗）也能增强：监听 #tabbox 结构变化，合并到一次微任务里跑 */
(function(){
  const box=document.getElementById('tabbox');
  if(!box||typeof MutationObserver!=='function') return;
  let queued=false;
  const run=()=>{ queued=false; try{ enhanceNumInputs(box); }catch(e){} };
  new MutationObserver(()=>{ if(queued) return; queued=true; setTimeout(run,0); })
    .observe(box,{childList:true,subtree:true});
})();

function renderTab(){ if(!A)return;
  if(tab==='armor')renderArmor(); else if(tab==='ammo')renderAmmo();
  else if(tab==='mesh')renderMesh();
  else if(tab==='air_armor')renderAirArmor(); else if(tab==='air_payload')renderAirPayload();
  else if(tab==='air_ammo')renderAmmo();
  else if(tab==='air_aero')renderAirAero();
  else if(tab==='air_power')renderAirPower();
  else if(tab==='electronics')renderElectronics();
  else if(tab==='ship_armor')renderShipArmor(); else if(tab==='ship_weapon')renderShipWeapons();
  else if(tab==='br')renderBR();
  else if(tab==='overview')renderOverview();
  else if(tab==='smoke')renderSmoke();
  else renderPower();
  try{ enhanceNumInputs($('#tabbox')); }catch(e){}   // 数值框微调 + Delta（渲染后统一增强）
}

/* ==================================================================== 装甲页 */
const ALERT_ARMOR = `<div class="alert"><b>实际抗穿由「装甲质量」决定；X 光里的「厚度」只影响显示的『该处装甲参数』</b>
 —— 那是几何采样值（含倾角后的等效厚度），与穿深判定无直接关系。
 实测：改 <code>标称厚度</code> 只改 X 光显示的“厚度”；真正乘到抗穿上的是
 <code>装甲质量</code>。
 <span title="有效抗穿 ≈ 标称厚度 × 装甲质量 × 角度修正；下表按正视（角度修正=1）实时预览">公式：<b>有效抗穿 ≈ 标称厚度 × 装甲质量 × 角度修正</b></span>
 （改了厚度/质量后，右侧「有效抗穿」列实时更新）</div>`;

function cnPart(n){
  const s=String(n||'').toLowerCase();
  const rules=[
    [/^body_front/, '车体首下'], [/^superstructure_front/, '车体首上'],
    [/^superstructure_side/, '车体上段侧面'], [/^superstructure_back/, '车体上段后面'],
    [/^body_side/, '车体侧面'], [/^body_back/, '车体后面'],
    [/^body_top/, '车体顶部'], [/^body_bottom/, '车体底部'],
    [/^body_shield/, '车体侧裙板'],
    [/^turret_0*1_front/, '炮塔正面 I'], [/^turret_0*2_front/, '炮塔正面 II'],
    [/^turret_0*1_back/, '炮塔后面 I'], [/^turret_0*2_back/, '炮塔后面 II'],
    [/^turret_0*2_side/, '炮塔侧面 II'], [/^turret_side/, '炮塔侧面'],
    [/^turret_back/, '炮塔后面'], [/^turret_top|^turret_03_top/, '炮塔顶部'],
    [/^turret_bottom/, '炮塔底部'], [/^turret_commander/, '车长指挥塔'],
    [/^gun_mask_0*2|^gun_mask/, '炮盾（脸）'], [/^gun_barrel_armor/, '炮管护套'],
    [/^gun_trunnion/, '炮耳轴'], [/^gun_barrel/, '炮管'],
    [/breech/, '炮闩'], [/^gun_/, '火炮部件'],
    [/^ex_armor/, '附加装甲'], [/^ex_decor/, '外部装饰件'],
    [/^track/, '履带'], [/^wheel/, '负重轮'],
    [/^suspension|^spring/, '悬挂'], [/^fuel_tank/, '油箱'],
    [/^ammo/, '弹药架'], [/^engine/, '发动机部件'], [/^transmission/, '传动装置'],
    [/^crew/, '乘员舱'], [/^armor/, '装甲'], [/^hull/, '车体主结构'],
    [/^decor/, '装饰件'], [/^antenna/, '天线'], [/machinegun|^mg_/, '机枪'],
  ];
  for(const r of rules){ if(r[0].test(s)) return r[1]; }
  return '';
}

/* 问题 8：部件在 3D 里看不看得见 —— 服务端比对过模型节点名后给的 in3d 标记。
 * true=有独立网格；false=伤害模型里有条目但 3D 没有几何（游戏数据本身，3D 预览里不显示）；
 * null/undefined=没检测出来（不瞎标）。坦克装甲页 / 飞机部件页共用这一个标签。 */
function part3dTag(p){
  if(p.in3d===true){
    const src=(p.in3dWhere||[]).join('/');
    return p.in3dMatch==='family'
      ? `<span class="tag ok" title="3D 模型里有这个部件，但两边名字不同，按「名称族 + 序号」匹配到了：${esc(src)}">3D 可见*</span>`
      : `<span class="tag ok" title="3D 模型里有这个部件的独立网格${src?'（'+esc(src)+'）':''}">3D 可见</span>`;
  }
  if(p.in3d===false)
    return `<span class="tag bad" title="伤害模型（DamageParts）里有这条记录，但 3D 模型里没有它的独立网格 → 3D 预览里看不到它。这是游戏数据本身如此，不是工具漏画。">无独立模型</span>`;
  return `<span class="tag" title="未能解出该机 3D 模型节点名，无法判断（不影响改数值）">未检测</span>`;
}

function armorPartRow(p){
  const inh=p.inherited||{};
  // 中文名优先用服务端给的（wtlib.part_cn，和 3D 面板同一张表），老数据退回本地 cnPart。
  // 容器里的部件 name 带前缀（submodule/ex_armor_01_dm）→ 用叶子名查中文名。
  const cn=p.cn||cnPart(p.leaf||p.name);
  // 值的来源：own 自带 / group 继承组 / top 继承 DamageParts 顶层（P1-1 三级继承）
  const from=(p.inheritedFrom||{});
  const fromTop=['thickness','quality','class','hp','ke','ce','keEra','ceEra','max']
      .some(k=>from[k]==='top');
  const fromGroup=['thickness','quality','class','hp','ke','ce','keEra','ceEra','max']
      .some(k=>from[k]==='group'||from[k]==='container');
  const eff=armorEff(p);
  const where=p.where||'';
  // 问题 8：这个部件在 3D 里到底看不看得见（服务端解模型节点名得出，不是瞎猜）
  const d3=part3dTag(p);
  // 旧服务端（还没重启）没有 in3d/where 字段 → 整列不显示，避免一列「未检测」误导
  const meta=HAS_PART3D?`<td class="hint" title="该部件在车上哪个位置（按部件名/分组推断）">${esc(where||'—')}</td><td>${d3}</td>`:'';
  return `<tr data-row="${esc(p.group)}|${esc(p.name)}" data-part="${esc(p.name)}">
    <td class="pname"><span class="g">${esc(p.group)}/</span>${esc(p.name)}
      ${cn?`<span class="cn">（${esc(cn)}）</span>`:''}
      ${fromGroup?'<span class="tag" title="这个部件的厚度/质量/材质没有自己写值，继承所在组">继承组值</span>':''}
      ${fromTop?'<span class="tag" title="这个部件继承的是 DamageParts 顶层的默认值（老车只写顶层 armorClass/hp）">继承顶层</span>':''}
      ${p.container?'<span class="tag" title="在容器组里（如 chassis/submodule），按完整路径写回">容器件</span>':''}
      ${p.nonArmor?'<span class="tag bad">非装甲</span>':''}
      ${p.internal?'<span class="tag bad">内部件</span>':''}</td>
    <td><input data-g="${esc(p.group)}" data-n="${esc(p.name)}" data-f="thickness" data-link="armor|${esc(p.group)}|${esc(p.name)}|thickness"
        value="${num(p.thickness)}" data-orig="${num(p.thickness)}" title="${esc(ARMOR_TIPS.armorThickness)}"></td>
    <td><input style="width:78px;border-color:var(--color-status-warning-bg)" data-g="${esc(p.group)}" data-n="${esc(p.name)}" data-f="quality" data-link="armor|${esc(p.group)}|${esc(p.name)}|quality"
        value="${num(p.quality)}" data-orig="${num(p.quality)}" title="${esc(ARMOR_TIPS.armorQuality)}"></td>
    <td>${matSelect(`data-g="${esc(p.group)}" data-n="${esc(p.name)}" data-f="class" data-orig="${esc(p.class==null?'':p.class)}" title="${esc(ARMOR_TIPS.armorClass)}"`, p.class)}</td>
    <td><input data-g="${esc(p.group)}" data-n="${esc(p.name)}" data-f="hp" data-link="armor|${esc(p.group)}|${esc(p.name)}|hp"
        value="${num(p.hp)}" data-orig="${num(p.hp)}" title="${esc(ARMOR_TIPS.hp)}"></td>
    <td class="hint" title="${esc(ARMOR_TIPS.armorEffectiveThicknessMax)}">${esc(num(p.max))}</td>
    <td class="hint">${esc(p.zoneLabel)}</td>
    ${meta}
    <td class="hint eff" data-eff="${esc(p.group)}|${esc(p.name)}" title="有效抗穿 ≈ 标称厚度 × 装甲质量（未含角度修正）">${eff}</td></tr>`;
}

/* ---- 部位（kind）：装甲页 chips 与「3D 装甲视图」共用同一份状态 V3OPT.kinds ---- */
const KIND_ORDER=['hull','turret','mask','shield','inner','other'];
const KIND_SHORT={hull:'车体',turret:'炮塔',mask:'炮盾',shield:'附加',inner:'内部',other:'其它'};
const KIND_NOTE={
  hull:'车体主装甲 · hull 组 / body_* / superstructure_* / gun_trunnion',
  turret:'炮塔主装甲 · turret 组',
  mask:'炮盾与火炮正面 · mask 组 / gun_mask*',
  shield:'附加・外部装甲 · body_shields 组 与 ex_armor_* / ex_* 前缀（单独成组）',
  inner:'内部模块 · 弹药架 / 乘员 / 油箱 / 发动机 / 复合装甲层 / submodule',
  other:'其它 · 履带 / 负重轮 / 传动 / 未归类'
};
/* 真要排除的「非装甲件」前缀（履带/负重轮/炮管/装饰）。
 * 注意：ex_armor_* 不在这里 —— 那是「附加装甲」，要单独成组显示和可编辑。 */
const NOISE_PREFIXES=['track_','wheel_','gun_barrel','decor_'];
function isNoisePart(name){
  const n=String(name||'').toLowerCase();
  return NOISE_PREFIXES.some(p=>n.startsWith(p));
}

/* 固定战斗室的车（斐迪南这类）没有 turret 组：名字里的 turret_* 其实是战斗室 → 归车体。
 * 和 meshsrv.classify_bucket 的规则一致，保证装甲页和 3D 视图分到同一处。 */
let HAS_TURRET_GROUP=true;
/* 后端是否提供「部件位置 / 3D 可见性」字段（问题 8）。旧服务端没有这两个字段，
 * 此时整列（位置 + 3D）不渲染，避免一列「未检测」误导用户；重启服务后自动出现。 */
let HAS_PART3D=false;
/* 装甲页：把一个 DamageParts 部件归到 6 个部位之一（规则与 meshsrv.classify_layer 对齐）。
 * 容器里的部件 name 带前缀（submodule/ex_armor_01_dm）→ 必须用叶子名归类，
 * 否则以 submodule 开头的附加装甲件会被误判成「内部件」而默认隐藏。 */
function kindOfArmorPart(p){
  const g=String(p.group||'').toLowerCase();
  const n=String(p.leaf||p.name||'').toLowerCase();
  if(g==='body_shields'||n.startsWith('ex_')) return 'shield';
  if(g==='inner_armor'||n.startsWith('inner_armor')||n.startsWith('composite_armor')
     ||n.startsWith('submodule')||p.internal) return 'inner';
  if(n.startsWith('gun_mask')||g==='mask'||g.startsWith('mask')) return 'mask';
  if(g.startsWith('turret')||n.includes('turret'))
    return (g.startsWith('turret')||HAS_TURRET_GROUP)?'turret':'hull';
  if(g.startsWith('hull')||n.startsWith('body_')||n.startsWith('superstructure_')
     ||n.startsWith('gun_trunnion')) return 'hull';
  return 'other';
}
/* 3D 视图：把一个子块归到同一个 6 部位（layer / bucket 都是服务端算好的） */
function kindOfSub(s){
  const L=s.layer||'other';
  if(L==='outer') return 'shield';
  if(L==='inner') return 'inner';
  if(L==='hull'){
    const b=s.bucket||'other';
    return (b==='hull'||b==='turret'||b==='mask')?b:'other';
  }
  return 'other';
}
/* 3D 的「层 / 部位」粗筛 → 反推 6 部位，保证两处状态同步 */
function kindsFromLayersBuckets(){
  const L=V3OPT.layers||{}, B=V3OPT.buckets||{}, K=V3OPT.kinds;
  K.hull=!!(L.hull&&B.hull); K.turret=!!(L.hull&&B.turret); K.mask=!!(L.hull&&B.mask);
  K.shield=!!L.outer; K.inner=!!L.inner; K.other=!!(L.other&&B.other);
  return K;
}
/* 把 6 部位状态推给 3D 视图（3D 还没加载好就静默跳过） */
function pushKinds(){
  const t=window.WT3D;
  if(t&&t.setFilter) t.setFilter({kinds:V3OPT.kinds});
}

/* 部件「权重」= 装甲质量(无则 1) × 厚度(无则 0)。列表按权重降序：主装甲带/正面板/炮盾排前，
 * 内部小件排后。坦克/舰船共用。 */
function partWeight(p){
  const th=p.thickness==null?0:p.thickness;
  const q=p.quality==null?1:p.quality;
  return q*th;
}
function sortParts(parts){
  return parts.slice().sort((a,b)=>partWeight(b)-partWeight(a));
}
/* 有效抗穿预览（④）：坦克 = 标称厚度 × 装甲质量（角度修正另算，这里按正视估算） */
function armorEff(p){
  const th=p.thickness, q=p.quality;
  if(th==null||q==null) return '—';
  const v=th*q;
  return (Math.round(v*10)/10)+' mm';
}
/* 一个 DamageParts 组 = 一个可折叠小节。
 * g.defaults = 组默认（组自身 > DamageParts 顶层，P1-1 三级继承）；
 * g.own      = 组节点**自己的**字段（编辑框只认它，避免把继承值写进组节点）；
 * g.topDefaults = DamageParts 顶层默认，用来标注「这个值是继承来的」。 */
function armorGroupRow(g, kind, parts){
  const gd=g.defaults||{};
  const go=(g.own&&typeof g.own==='object')?g.own:gd;      // 老服务端没有 own → 退回 defaults
  const topD=g.topDefaults||{};
  const gsum=[`厚度 ${gd.armorThickness!=null?num(gd.armorThickness)+' mm':'—'}`,
              `质量 ${gd.armorQuality!=null?num(gd.armorQuality):'—'}`,
              `生命值 ${gd.hp!=null?num(gd.hp):'—'}`,
              `材质 ${gd.armorClass!=null?gd.armorClass:'—'}`].join(' · ');
  // 哪些值其实是 DamageParts 顶层给的（组节点自己没写）
  const fromTop=[['armorThickness','厚度'],['armorQuality','质量'],['hp','生命值'],['armorClass','材质']]
      .filter(([k])=>!(k in go)&&(k in topD)).map(([k,cn])=>`${cn} ${topD[k]}`);
  const bad=[];
  if(g.internal||kind==='inner') bad.push('<span class="tag bad">内部件</span>');
  if(kind==='shield') bad.push('<span class="tag q">附加/外部装甲</span>');
  if(g.withArmor) bad.push(`<span class="tag ok">${g.withArmor} 件自带值</span>`);
  const gg=(f,v,ph,wide,tip)=>`<input ${wide?'class="wide"':''} ${tip?`title="${esc(tip)}"`:''} data-gg="${esc(g.group)}" data-f="${f}" value="${v==null?'':esc(num(v))}" data-orig="${v==null?'':esc(num(v))}" placeholder="${esc(ph)}">`;
  const gc=(f,v)=>matSelect(`data-gg="${esc(g.group)}" data-f="${f}" data-orig="${esc(v==null?'':v)}" title="${esc(ARMOR_TIPS.armorClass)}"`, v);
  const inh=parts.filter(p=>p.inherited&&(p.inherited.thickness||p.inherited.quality)).length;
  const isEra=/^era_/i.test(g.group||'');
  const eraCb=isEra?`<label class="era-cb" title="勾选加入批量 ERA KE/CE 调整"><input type="checkbox" data-era-g="${esc(g.group)}" ${BATCH_ERA.has(g.group)?'checked':''}>批量</label>`:'';
  return `<div class="agrp" data-group="${esc(g.group)}">
    <div class="agrp-head"><b class="mono">${esc(g.group)}</b>
      <span class="tag">${parts.length} 件</span>${bad.join('')}${eraCb}
      <span class="sp"></span>
      <span class="hint">组默认值（子件没写自己的值就继承它）</span></div>
    <div class="agrp-def">
      <label title="${esc(ARMOR_TIPS.armorThickness)}">标称厚度 ${gg('thickness',go.armorThickness,'继承',false,ARMOR_TIPS.armorThickness)}</label>
      <label title="${esc(ARMOR_TIPS.armorQuality)}">装甲质量 ★ ${gg('quality',go.armorQuality,'继承',false,ARMOR_TIPS.armorQuality)}</label>
      <label title="${esc(ARMOR_TIPS.armorClass)}">装甲材质 ${gc('class',go.armorClass)}</label>
      <label title="${esc(ARMOR_TIPS.hp)}">生命值 hp ${gg('hp',go.hp,'继承',false,ARMOR_TIPS.hp)}</label>
      <label title="${esc(ARMOR_TIPS.genericArmorQuality)}">KE 系数 ${gg('ke',go.genericArmorQuality,'继承',false,ARMOR_TIPS.genericArmorQuality)}</label>
      <label title="${esc(ARMOR_TIPS.cumulativeArmorQuality)}">CE 系数 ${gg('ce',go.cumulativeArmorQuality,'继承',false,ARMOR_TIPS.cumulativeArmorQuality)}</label>
      <label title="${esc(ARMOR_TIPS.kineticProtectionEquivalent)}">爆反 KE mm ${gg('keEra',go.kineticProtectionEquivalent,'继承',false,ARMOR_TIPS.kineticProtectionEquivalent)}</label>
      <label title="${esc(ARMOR_TIPS.cumulativeProtectionEquivalent)}">爆反 CE mm ${gg('ceEra',go.cumulativeProtectionEquivalent,'继承',false,ARMOR_TIPS.cumulativeProtectionEquivalent)}</label>
      <span class="hint">组默认值：${esc(gsum)}${fromTop.length?`　·　<b title="组节点没有这些字段，值来自 DamageParts 顶层的默认值（老车只写顶层 armorClass/hp）">继承顶层：${esc(fromTop.join('、'))}</b>`:''}${inh?`　·　${inh} 件正在继承`:''}　·　<span title="有效抗穿 ≈ 标称厚度 × 装甲质量（未含角度修正）">有效抗穿 ≈ ${armorEff({thickness:gd.armorThickness,quality:gd.armorQuality})}</span></span></div>
    <div class="agrp-body"><table>
      <thead><tr><th>部件名</th><th title="${esc(ARMOR_TIPS.armorThickness)}">标称厚度</th><th title="${esc(ARMOR_TIPS.armorQuality)}">装甲质量 ★</th><th title="${esc(ARMOR_TIPS.armorClass)}">装甲材质</th>
        <th title="${esc(ARMOR_TIPS.hp)}">生命值 hp</th>
        <th title="${esc(ARMOR_TIPS.armorEffectiveThicknessMax)}">有效上限</th><th>所属部位</th>
        ${HAS_PART3D?`<th title="该部件在车上哪个位置（按部件名/分组推断）">位置</th>
        <th title="3D 预览里能不能看到这个部件：3D 可见 = 有独立网格；无独立模型 = 伤害模型里有记录但 3D 没有几何（游戏数据如此）">3D</th>`:''}
        <th title="有效抗穿 ≈ 标称厚度 × 装甲质量（未含角度修正）">有效抗穿</th></tr></thead>
      <tbody>${sortParts(parts).map(armorPartRow).join('')}</tbody></table></div>
  </div>`;
}

/* 按部位的目录（给「部件树」跳转用） */
function treeHtml(sec, gorder, kindCount){
  const out=[];
  KIND_ORDER.forEach(k=>{
    const gs=sec[k]; if(!gs) return;
    out.push(`<div class="tb">${esc(KIND_SHORT[k])}　<span class="hint">${kindCount[k]} 件</span></div>`);
    gorder.filter(g=>gs[g]).forEach(g=>{
      out.push(`<div class="tg">${esc(g)} <span class="tag">${gs[g].length} 件</span></div>`);
      out.push(sortParts(gs[g]).map(p=>`<div class="ti" data-jump="${esc(p.group)}|${esc(p.name)}">${esc(p.name)}
        <span class="hint">${p.thickness??'—'}mm / Q${p.quality??'—'}</span></div>`).join(''));
    });
  });
  return out.join('')||'<div class="hint">没有部件</div>';
}

function renderArmor(){
  const d=A, K=V3OPT.kinds;
  HAS_TURRET_GROUP=(d.groups||[]).some(g=>String(g.group||'').toLowerCase().startsWith('turret'));
  // 问题 8：只有服务端给了 in3d 字段才显示「位置 / 3D」两列（旧服务端 = 整列不显示）
  HAS_PART3D=(d.parts||[]).some(p=>p && ('in3d' in p));
  const gsum={};
  (d.groups||[]).forEach(g=>{gsum[g.group]=g});
  // 逐部件分类 → 部位 → 组 → 部件
  const sec={}, shown=[];
  (d.parts||[]).forEach(p=>{
    if(OPT.hideInternal&&p.internal) return;
    if(OPT.skipNonArmor&&isNoisePart(p.leaf||p.name)) return;
    if(HAS_PART3D&&OPT.miss3d&&p.in3d!==false) return;   // 「只看 3D 看不到的部件」
    shown.push(p);
    const k=kindOfArmorPart(p);
    const s=sec[k]||(sec[k]={});
    (s[p.group]||(s[p.group]=[])).push(p);
  });
  const st3=d.stats||{};
  const n3d=(d.parts||[]).filter(p=>p.in3d===true).length;
  const nno3d=(d.parts||[]).filter(p=>p.in3d===false).length;
  const gorder=(d.groups||[]).map(g=>g.group);
  const kindCount={};
  KIND_ORDER.forEach(k=>{kindCount[k]=Object.values(sec[k]||{}).reduce((a,b)=>a+b.length,0)});
  const chips=KIND_ORDER.map(k=>`<span class="chip ${K[k]?'on':''}" data-kind="${k}"
      title="${esc(KIND_NOTE[k])}">${esc(KIND_SHORT[k])} ${kindCount[k]}</span>`).join('');
  const shownKinds=KIND_ORDER.filter(k=>K[k]&&kindCount[k]);
  const sections=shownKinds.map(k=>{
    const gs=sec[k]||{};
    const order=gorder.filter(g=>gs[g]);
    return `<details class="armor-sec" data-kind="${k}" open>
      <summary><b>${esc(KIND_SHORT[k])}</b>
        <span class="tag">${kindCount[k]} 件 / ${order.length} 组</span>
        <span class="hint">${esc(KIND_NOTE[k])}</span></summary>
      <div class="asec-body">${order.map(g=>armorGroupRow(
          gsum[g]||{group:g,defaults:{},internal:false,withArmor:0}, k, gs[g])).join('')}</div>
    </details>`;
  }).join('')||'<div class="hint">当前筛选下一个部件都没有 —— 上面 chips 放宽一点再看看</div>';

  $('#tabbox').innerHTML=`
  <div class="card">
    <h3>${esc(d.name)} <span class="sub">${esc(d.unit)} · ${esc(d.kind)} · ${esc(d.blk)}</span>
      <span class="tag">部件 ${d.stats.total}</span><span class="tag ok">核心装甲 ${d.stats.coreArmor}</span>
      ${HAS_PART3D?`<span class="tag" title="3D 预览里能看到独立网格的部件数">3D 可见 ${n3d}</span>
      ${nno3d?`<span class="tag bad" title="伤害模型里有记录、但 3D 模型里没有独立几何的部件数（3D 预览里看不到，属游戏数据本身）">无独立模型 ${nno3d}</span>`:''}`:''}
      <span class="tag">正面 ${d.stats.zones.front} / 侧面 ${d.stats.zones.side} / 顶部 ${d.stats.zones.top} / 底部 ${d.stats.zones.bottom}</span>
      ${d.wpcostKey?`<span class="tag">wpcost ${esc(d.wpcostKey)}</span>`:''}</h3>
    ${ALERT_ARMOR}
    ${HAS_PART3D?`<div class="alert info"><b>「位置 / 3D」两列</b>：位置按部件名与分组推断（如 <code>optic_turret_03_dm</code> → 炮塔 · 观瞄设备）。
      「3D」列由工具解出这台车的模型节点名后逐个比对：命中 → <b>3D 可见</b>；没命中 → <b>无独立模型</b>
      （伤害模型 DamageParts 里有这条记录，但 3D 模型里没有它的几何，本来就不参与 3D 渲染 —— 不是工具漏画）。
      勾「只看 3D 看不到的」可单独筛出这类部件。</div>`:''}
    <div class="toolbar">
      <button class="primary" id="btnBatch">按部位批量设置 ${OPT.field}</button>
      <select id="selField">
        <option value="装甲质量" ${OPT.field==='装甲质量'?'selected':''}>批量写入装甲质量（影响抗穿）</option>
        <option value="标称厚度" ${OPT.field==='标称厚度'?'selected':''}>批量写 标称厚度（只影响显示）</option>
      </select>
      <label><input type="checkbox" id="cbSkip" ${OPT.skipNonArmor?'checked':''}> 排除非装甲件</label>
      <label><input type="checkbox" id="cbInt" ${OPT.hideInternal?'checked':''}> 隐藏内部件</label>
      ${HAS_PART3D?`<label title="只显示「伤害模型里有、但 3D 模型里没有独立网格」的部件（问题 8：3D 里看不到的那些）"><input type="checkbox" id="cbMiss3d" ${OPT.miss3d?'checked':''}> 只看 3D 看不到的</label>`:''}
      <label><input type="checkbox" id="cbGd" ${OPT.groupDefaults?'checked':''}> 同时应用到该部位全部部件</label>
      <span class="sp"></span>
      <span class="hint">当前显示 ${shown.length} / 全部 ${d.stats.total} 件</span>
    </div>
    <div class="hint">排除的前缀：track_* · wheel_* · gun_barrel* · decor_*　｜
      <b>ex_armor_* 不排除</b>：它们属于「附加装甲」，在下面单独成组，可直接改。
      内部件分组：ammo · crew · fuel_tanks · equipment_body_turret …</div>
    <div class="kindbar">${chips}<span class="hint">← 和「3D 装甲视图」的部位筛选是同一份状态</span></div>
    <div class="toolbar" style="margin-top:8px">
      <span class="hint">批量 ERA（爆反）厚度/显示值：</span>
      <label title="${esc(I18N.t('ui.text.10690'))}">${esc(I18N.t('ui.text.10790'))} <input id="era_th" style="width:60px" placeholder="留空不改"></label>
      <label title="${esc(I18N.t('ui.text.10692'))}">${esc(I18N.t('ui.text.10693'))} <input id="era_hp" style="width:60px" placeholder="留空不改"></label>
      <label title="${esc(I18N.t('ui.text.10694'))}">${esc(I18N.t('ui.text.10695'))} <input id="era_sc" style="width:56px" placeholder="留空不改"></label>
      <label title="${esc(I18N.t('ui.text.10696'))}">${esc(I18N.t('ui.text.10697'))} <select id="era_sh" style="width:78px"><option value="">—</option><option value="1">${esc(I18N.t('ui.text.10698'))}</option><option value="0">${esc(I18N.t('ui.text.10699'))}</option></select></label>
      <button class="primary" id="btnEraBatch">应用到勾选的 ERA 组</button>
      <button class="ghost" id="btnEraAll">全选 ERA 组</button>
      <button class="ghost" id="btnEraNone">清空</button>
      <span class="sp"></span>
      <span class="hint" id="era_sel_cnt">已选 ${BATCH_ERA.size} 个 ERA 组</span>
    
        <div class="hint" style="margin-top:6px">${esc(I18N.t('ui.text.10791'))}</div></div>
  </div>
  <div class="card" id="compMatCard"><h3>${esc(I18N.t('ui.text.10702'))}</h3>
    <div class="alert info">${esc(I18N.t('ui.text.10703'))}</div>
    <div id="compMatList"><div class="hint">${esc(I18N.t('ui.text.10704'))}</div></div>
  </div>
  <div class="card"><h3>按部位分组 <span class="sub">每个组一个可折叠小节；组标题行就是该组默认值，可直接改</span>
      <span class="tag">${shownKinds.length} 个部位</span>
      <span class="tag">${shown.length} 件</span></h3>
    ${sections}
  </div>
  <div class="card"><h3>部件树 <span class="sub">点部件跳到上面的表格</span></h3>
    <details><summary>展开 / 收起（和上面同一套分部位目录）</summary>
      <div id="tree">${treeHtml(sec,gorder,kindCount)}</div></details>
  </div>`;

  // 复合材质成分比例（坦克/舰船 armor_classes.blk + 飞机 armorclasses.blk 的复合类）
  (async()=>{
    const box=$('#compMatList'); if(!box) return;
    try{
      const j=await api('/api/materials-detail');
      const items=(j&&j.items)||[];
      if(!items.length){ box.innerHTML='<div class="hint">'+esc(I18N.t('ui.text.10705'))+'</div>'; return; }
      box.innerHTML=items.map(c=>{
        const cells=Object.entries(c.mix||{}).map(([k,v])=>
          `<span class="matf"><label>${esc(k)}</label><input data-mix="${esc(c.name)}|${esc(k)}" value="${num(v)}" data-orig="${num(v)}" title="${esc(I18N.t('ui.text.10680',{t1:k}))}"></span>`).join('');
        return `<div class="agrp"><div class="agrp-head"><span class="tag bad">全局生效</span><span class="tag">${esc(c.name)}</span>${cells}</div></div>`;
      }).join('');
      bindAirInputs();
    }catch(e){ box.innerHTML='<div class="alert">'+esc(I18N.t('ui.text.10704'))+'</div>'; }
  })();
  $('#selField').onchange=async e=>{OPT.field=e.target.value;if((await flushPendingEdits())===false) return;renderArmor()};
  $('#cbSkip').onchange=async e=>{OPT.skipNonArmor=e.target.checked;if((await flushPendingEdits())===false) return;renderArmor()};
  $('#cbInt').onchange=async e=>{OPT.hideInternal=e.target.checked;if((await flushPendingEdits())===false) return;renderArmor()};
  const _cbMiss=$('#cbMiss3d'); if(_cbMiss) _cbMiss.onchange=async e=>{OPT.miss3d=e.target.checked;if((await flushPendingEdits())===false) return;renderArmor()};
  $('#cbGd').onchange=e=>{OPT.groupDefaults=e.target.checked};
  $('#btnBatch').onclick=batchDialog;
  // 批量 ERA 勾选 + 应用
  const eraSelCnt=()=>{const c=$('#era_sel_cnt');if(c)c.textContent='已选 '+BATCH_ERA.size+' 个 ERA 组'};
  $$('#tabbox input[data-era-g]').forEach(cb=>{
    cb.onchange=()=>{
      if(cb.checked) BATCH_ERA.add(cb.dataset.eraG); else BATCH_ERA.delete(cb.dataset.eraG);
      eraSelCnt();
    };
  });
  const allEraGroups=()=>$$('#tabbox input[data-era-g]').map(cb=>cb.dataset.eraG);
  const ba=$('#btnEraAll'); if(ba) ba.onclick=()=>{allEraGroups().forEach(g=>BATCH_ERA.add(g));$$('#tabbox input[data-era-g]').forEach(cb=>cb.checked=true);eraSelCnt()};
  const bn=$('#btnEraNone'); if(bn) bn.onclick=()=>{BATCH_ERA.clear();$$('#tabbox input[data-era-g]').forEach(cb=>cb.checked=false);eraSelCnt()};
  const bb=$('#btnEraBatch'); if(bb) bb.onclick=async()=>{
    if(!BATCH_ERA.size){toast('先勾选要调整的 ERA 组');return}
    // KE/CE（显示值）已移除：实际防护只由「厚度」决定
    const th=$('#era_th').value.trim(), hp=$('#era_hp').value.trim(), sc=$('#era_sc').value.trim();
    const shSel=$('#era_sh'); const sh=shSel?shSel.value:'';
    if(!th&&!hp&&!sc&&sh===''){toast(I18N.t('ui.text.10700'));return}
    for(const [v,nm] of [[th,I18N.t('ui.text.10691')],[hp,I18N.t('ui.text.10693')],[sc,I18N.t('ui.text.10695')]]){
      if(v!=='' && (isNaN(Number(v)) || Number(v)<0)){ toast(nm+' '+I18N.t('ui.text.10701')); return; }
    }
    const _ech={kind:'era_batch',unit:curUnit,groups:[...BATCH_ERA],
                thickness:th||null,hp:hp||null,stopChance:sc||null,
                shatters:(sh===''?null:(sh==='1'))};
    const r=await post('/api/save',{changes:[_ech]});
    if(r.ok){toast('已批量写入 '+r.results[0].wrote.length+' 处（内存）');appliedChanges++;await flushPendingEdits();await refetchData();renderArmor()}
    else toast('失败：'+esc(r.results?.[0]?.error||r.error));
  };
  // 部位 chips：改的就是 3D 视图用的那份 V3OPT.kinds，改完立刻推给 3D
  // 先 flush 未写入的表格改动，否则 renderArmor() 会用旧 A 重填 input、把改动冲掉
  $$('.kindbar .chip').forEach(e=>e.onclick=async ()=>{
    const k=e.dataset.kind;
    V3OPT.kinds[k]=!V3OPT.kinds[k];
    pushKinds();
    await flushPendingEdits();
    renderArmor();
  });
  $$('#tree .ti').forEach(e=>e.onclick=()=>{
    const [g,n]=e.dataset.jump.split('|');
    const tr=document.querySelector(`tr[data-row="${cssq(g+'|'+n)}"]`);
    $$('#tree .ti').forEach(x=>x.classList.remove('on')); e.classList.add('on');
    if(tr){tr.classList.add('hl');tr.scrollIntoView({block:'center'});
      setTimeout(()=>tr.classList.remove('hl'),1600)}
    else toast('该部件被过滤隐藏了（勾掉“排除非装甲件/隐藏内部件”再看）');
  });
  $$('#tabbox input,#tabbox select').forEach(inp=>{
    inp.addEventListener('input',()=>{
      inp.classList.toggle('changed',inp.value!==inp.dataset.orig);
      // 实时预览（④）：改了 thickness/quality → 重算该行的「有效抗穿」
      const f=inp.dataset.f;
      if((f==='thickness'||f==='quality')&&inp.dataset.g&&inp.dataset.n){
        const g=inp.dataset.g, n=inp.dataset.n;
        const cell=document.querySelector(`td[data-eff="${cssq(g+'|'+n)}"]`);
        if(cell){
          const t=document.querySelector(`input[data-g="${cssq(g)}"][data-n="${cssq(n)}"][data-f="thickness"]`);
          const q=document.querySelector(`input[data-g="${cssq(g)}"][data-n="${cssq(n)}"][data-f="quality"]`);
          const tv=t?parseFloat(t.value):NaN, qv=q?parseFloat(q.value):NaN;
          cell.textContent=(!isNaN(tv)&&!isNaN(qv))?((Math.round(tv*qv*10)/10)+' mm'):'—';
        }
      }
  // 表格 ↔ 3D 联动：点哪一行就记住哪个部件，切到「3D 装甲视图」会直接高亮它
    });
  });
  $$('#tabbox tbody tr[data-part]').forEach(tr=>{
    if(WANTPART&&tr.dataset.part===WANTPART) tr.classList.add('hl');
    tr.addEventListener('click',()=>{WANTPART=tr.dataset.part});
  });
}

/* ---- 批量对话框 */
function batchDialog(){
  const zones={front:'正面组',side:'侧面组',top:'顶部组',bottom:'底部组'};
  const isQ=OPT.field==='装甲质量';
  $('#dlg').innerHTML=`<h3>按部位批量设置 ${isQ?'装甲质量':'标称厚度'}</h3>
    <div class="alert info">按名字自动识别：front/mask/shield/trunnion → 正面；side/back → 侧面；top → 顶部；bottom → 底部。
    留空 = 该组不动。${OPT.skipNonArmor?'<b>当前：排除非装甲件</b>':''}${OPT.groupDefaults?'　<b>同时应用到该部位全部部件</b>':''}</div>
    <div class="kv">${Object.entries(zones).map(([z,n])=>
      `<div><label>${n}（${z}）</label><input id="bz_${z}" placeholder="留空不改" value="${isQ?'20':'150'}"></div>`).join('')}</div>
    <div class="foot"><button class="ghost" data-close>取消</button>
      <button class="primary" id="bgo">写入表格</button></div>`;
  $('#dlg').classList.add('open');$('#mask').classList.add('open');
  $('#bgo').onclick=()=>{
    const zones={};
    for(const z of ['front','side','top','bottom']){
      const v=$('#bz_'+z).value.trim(); if(v!=='') zones[z]=v;
    }
    if(!Object.keys(zones).length){toast('四个值都空着');return}
    const field=OPT.field==='装甲质量'?'quality':'thickness';
    let n=0;
    A.parts.forEach(p=>{
      if(OPT.hideInternal&&p.internal)return;
      if(OPT.skipNonArmor&&isNoisePart(p.leaf||p.name))return;
      if(zones[p.zone]===undefined)return;
      const inp=document.querySelector(`input[data-g="${cssq(p.group)}"][data-n="${cssq(p.name)}"][data-f="${field}"]`);
      if(!inp)return;
      inp.value=zones[p.zone]; inp.classList.add('changed'); n++;
    });
    closeDlg(); toast(`已填入 ${n} 个部件（点「保存并安装到游戏」落盘）`);
  };
}
const cssq=s=>String(s).replace(/["\\]/g,'\\$&');
function closeDlg(){$('#dlg').classList.remove('open');$('#dlg').classList.remove('wide');$('#mask').classList.remove('open');
  // 更新日志的「详情」是叠在上面的二级弹窗：关主弹窗时顺手把它也收掉，别留一层遮罩盖住页面
  if(typeof clDetailClose==='function') clDetailClose();}
$('#mask').onclick=closeDlg;
document.addEventListener('click',e=>{
  if(e.target&&e.target.dataset&&e.target.dataset.close!==undefined) closeDlg();
});
document.addEventListener('keydown',e=>{if(e.key==='Escape')closeDlg()});
/* 导弹制导：整体换结构 + 还原武器原值（全局事件委托，弹药页/弹药库/修改弹窗通用） */
document.addEventListener('click',async e=>{
  const refreshAmmo=async()=>{
    if(mode==='ammo'){ AMMO_CAT=null; await renderAmmoCatalog(); }
    else if(curUnit){ await reloadAmmo(); }
  };
  const gc=e.target.closest('[data-gc-apply]');
  if(gc){
    const blk=gc.dataset.gcApply;
    const belt=gc.closest('.belt');
    const sel=(belt?belt.querySelector('select[data-gc]'):null)
      || document.querySelector(`select[data-gc="${cssq(blk)}"]`);
    const to=(sel&&sel.value)||'';
    if(!to){ toast('先选择目标制导方式',4000,true); return; }
    const j=await post('/api/save',{changes:[{kind:'guidance_convert',blk,to}]});
    if(j.ok){
      const r=(j.results||[])[0]||{};
      appliedChanges++; updateDirtyBadge();
      toast('已整体转换制导结构 → '+esc(to)
        +(r.warning?`<br><span class="hint">${esc(r.warning)}</span>`:''));
      await refreshAmmo();
    }else{
      const bad=(j.results||[]).filter(r=>!r.ok);
      toast('改制导失败：'+bad.map(b=>esc(b.error)).join('；'),8000,true);
    }
    return;
  }
  const rv=e.target.closest('[data-revert-weapon]');
  if(rv){
    const blk=rv.dataset.revertWeapon;
    if(!confirm(trText('ui.text.9913','还原此武器文件到归档原值（丢弃该武器本会话的全部 in-memory 改动，含 _default 副本）？\n\n注意：这里只还原炮/武器文件（weapon.bullets、弹参数等）。wpcost 的「备弹 ammoCount / maxCount」不在武器文件里，不会被它还原——要还原备弹请点备弹旁的「还原备弹」按钮。'))) return;
    const j=await post('/api/save',{changes:[{kind:'revert_weapon',blk}]});
    if(j.ok){
      const r=(j.results||[])[0]||{};
      toast('已还原武器原值'+(r.reverted&&r.reverted.length?`（${r.reverted.length} 个文件）`:''));
      await refreshAmmo();
    }else{
      const bad=(j.results||[]).filter(r=>!r.ok);
      toast('还原失败：'+bad.map(b=>esc(b.error)).join('；'),8000,true);
    }
    return;
  }
  const ra=e.target.closest('[data-revert-ammo]');
  if(ra){
    const mod=ra.dataset.mod||'';
    if(!mod){ toast('缺少弹种定位（modKey）',5000,true); return; }
    if(!confirm(trText('ui.text.9914','把该弹种的备弹 ammoCount/maxCount 还原为原版（client 归档原值）？\n\n只动这两个数，不动别的弹种，也不动炮文件；生成待改动，点「保存并安装到游戏」才落地。'))) return;
    const j=await post('/api/save',{changes:[{kind:'revert_ammo_count',unit:curUnit,mod}]});
    if(j.ok){
      const r=(j.results||[])[0]||{};
      if(r && r.changed===false){ toast('该弹种备弹已是原版，无需还原'); }
      else toast('已生成还原备弹待改动（ammoCount='+num(r&&r.ammoCount)+' / maxCount='+num(r&&r.maxCount)+'），点「保存并安装到游戏」落地',7000);
      await refreshAmmo();
    }else{
      const bad=(j.results||[]).filter(r=>!r.ok);
      toast('还原备弹失败：'+bad.map(b=>esc(b.error)).join('；'),8000,true);
    }
    return;
  }
});

/* ==================================================================== 3D 装甲视图页 */
let V3=null;              // 当前车的 /api/mesh 结果（按需解码，只在内存）
let V3KEY=null;           // 这份结果对应哪个 key（unit 或 unit|xray）
let V3SEL=null;           // 选中的子块
let V3SHOWN=null;         // 3D 里当前画着哪份数据
let WANTPART=null;        // 表格/树 ↔ 3D 联动用的“当前关心的部件名”
const V3OPT={showBody:true,opacity:0.6,destroyed:false,onlyArmor:false,q:'',xray:false,
  layers:{outer:true,hull:true,inner:true,other:true},
  buckets:{hull:true,turret:true,mask:true,other:true},
  // 6 部位细筛：与「装甲」页签的 chips 是同一份状态（两处联动）
  kinds:{hull:true,turret:true,mask:true,shield:true,inner:true,other:true}};

const LAYER_CN={outer:'外部',hull:'车体',inner:'内部',other:'其它'};
const BUCKET_CN={hull:'车体',turret:'炮塔',mask:'炮盾',other:'其它'};
/* 图例：每层的"颜色/线型"说明（和 viewer3d.js 里的渲染规则一一对应） */
const LAYER_LEGEND=[
  ['outer','#93c5fd','rgba(37,99,235,.45)','外部/附加装甲 · 半透明可穿透（按装甲质量上色）'],
  ['hull','#4d7c0f','#4d7c0f','车体/炮塔主装甲 · 实体（按装甲质量上色）'],
  ['inner','#0f172a','#0f172a','内部装甲/内部模块 · 压暗深色（X 光模型）'],
  ['other','#94a3b8','#94a3b8','其它（履带/负重轮/炮管…）· 灰实心'],
];

function wait3D(timeout=9000){
  return new Promise((res,rej)=>{
    const t0=Date.now();
    (function loop(){
      if(window.WT3D&&window.WT3D_READY) return res(window.WT3D);
      if(Date.now()-t0>timeout) return rej(new Error('three.js 模块没加载起来（/vendor/viewer3d.js）'));
      setTimeout(loop,120);
    })();
  });
}

function qColor(q){
  const T=window.WT3D;
  const v=(q===null||q===undefined||q==='')?1:q;   // 没写 armorQuality 时按游戏缺省 1.0
  if(T&&T.qualityColor) return '#'+T.qualityColor(v).toString(16).padStart(6,'0');
  return '#d7dee8';
}

function layerTag(layer,text){
  const cls={outer:'lg-outer',hull:'lg-hull',inner:'lg-inner',other:'lg-other'}[layer]||'lg-other';
  return `<span class="lg-tag ${cls}">${esc(text||LAYER_CN[layer]||layer)}</span>`;
}

function v3Legend(){
  return `<div class="v3d-legend" id="v3-legend">
    ${LAYER_LEGEND.map(([k,solid,fill,txt])=>`<div class="row">
      <i style="background:${fill}"></i><b>${LAYER_CN[k]}</b><span>${esc(txt.split('·')[1]||txt)}</span></div>`).join('')}
    <div class="row sep"><i style="background:rgba(154,168,184,.35)"></i><b>底图</b>
      <span>外观模型粗块 26% 灰蓝（不可编辑）</span></div>
    <div class="row"><i style="background:#f97316"></i><b>发动机</b><span>橙色（来自 _xray 模型）</span></div>
  </div>`;
}

function v3Shell(){
  const d=A, s=(V3&&V3.stats)||{};
  const o=V3OPT;
  const chip=(kind,k,cn,tip)=>`<button class="chip ${o[kind][k]?'on':'off'}" data-${kind}="${k}"
      aria-pressed="${o[kind][k]?'true':'false'}" title="${esc(tip||'点一下切换显隐')}">${esc(cn)}</button>`;
  /* 3D 里唯一对玩家暴露的筛选维度：6 个「部位/类别」。
     每一项都能用一句大白话指认"这块零件在车上属于什么"，玩家不需要先理解"层"这个概念。 */
  const K6=[
    ['hull','车体','车体主装甲：正面/侧面/顶部/底部的钢板、固定战斗室'],
    ['turret','炮塔','炮塔本体（炮塔座圈以上的装甲）'],
    ['mask','炮盾','炮盾 / 火炮防盾 / 炮耳轴'],
    ['shield','附加装甲','外部附加装甲：裙板、附加模块、装饰板（半透明渲染，可穿透看内部）'],
    ['inner','内部件','发动机、弹药架、乘员、油箱、复合装甲夹层等内部模块（压暗渲染）'],
    ['other','其它','履带、负重轮、悬挂、炮管、未归类件'],
  ];
  const kchip=([k,cn,tip])=>`<button class="chip ${o.kinds[k]?'on':'off'}" data-kinds="${k}"
      aria-pressed="${o.kinds[k]?'true':'false'}" title="${esc(tip)}">${esc(cn)}<span class="cnt" data-kc="${k}">0</span></button>`;
  return `<div class="card">
    <h3>3D 装甲视图 <span class="sub">按需解码 · 只在内存 · 最多缓存 4 份 · 不导出任何模型</span>
      <span class="tag" id="v3stats">${V3?`${s.triangles??0} 三角形 · ${s.submeshes??0} 子块 · 命中 ${s.matched??0}`:'读取中…'}</span></h3>
    <div class="alert info">左键拖动旋转 · 滚轮缩放 · 右键平移 · <b>单击</b>=高亮一块 · <b>再点同一块 / 点空白</b>=取消高亮 · <b>双击</b>=高亮并缩放到它。
      半透明的块是<b>外部装甲</b>（可穿透看内部），实心的是车体/炮塔主装甲，深色的是内部模块。
      改完点右上角 <b>保存并安装到游戏</b> 一次性落盘。</div>
    <div class="v3d-filters">
      <div class="v3d-fhead">
        <b>筛选</b>
        <span class="hint">点亮=显示，点熄=隐藏</span>
        <span class="sp"></span>
        <button type="button" class="sm ghost" id="v3d-reset-filter"
          title="把所有部位 / 层 / 搜索 / 勾选项恢复默认（不会改变当前高亮）">重置筛选</button>
      </div>
      <div class="v3d-frow"><span class="lb">部位</span>
        ${K6.map(kchip).join('')}
        <span class="hint" id="v3-layer-count"></span></div>
      <div class="v3d-frow"><span class="lb">搜索</span>
        <input id="v3-q" placeholder="部件名 / 中文注释 / DamageParts 名" value="${esc(o.q)}" style="width:230px">
        <label class="v3d-cb" title="只留下能对上 DamageParts、有装甲值的部件"><input type="checkbox" id="v3-onlyarmor" ${o.onlyArmor?'checked':''}>只显示有装甲的</label>
        <label class="v3d-cb" title="残骸默认不画；勾上后才显示被打坏的网格"><input type="checkbox" id="v3-dstr" ${o.destroyed?'checked':''}>显示损毁部件</label>
        <label class="v3d-cb" title="再解一份 _xray 模型（内部模块 / 发动机），体积更大"><input type="checkbox" id="v3-xray" ${o.xray?'checked':''}>X 光内部模块</label>
      </div>
      <div class="v3d-frow"><span class="lb">透明度</span>
        <input type="range" id="v3-op" min="0.2" max="1" step="0.05" value="${o.opacity}">
        <span class="opv" id="v3-opv">${Math.round(o.opacity*100)}%</span>
        <span class="hint">只影响外部装甲；hover/选中时自动提到 90%</span></div>
      <details class="v3d-adv">
        <summary>高级：按渲染层 / 车体位置交叉隐藏（一般不用动）</summary>
        <div class="v3d-frow"><span class="lb">渲染层</span>
          ${['outer','hull','inner','other'].map(k=>chip('layers',k,LAYER_CN[k],'渲染层 '+LAYER_CN[k]+'：决定半透明/实心/压暗，不是位置')).join('')}
          <span class="hint">层 = 这块几何怎么画：外部附加装甲半透明、主装甲实心、内部件压暗</span></div>
        <div class="v3d-frow"><span class="lb">车体位置</span>
          ${['hull','turret','mask','other'].map(k=>chip('buckets',k,BUCKET_CN[k],'车体位置 '+BUCKET_CN[k]+'：和上面的部位是交叉条件')).join('')}
          <span class="hint">改这里会按「层 × 位置」重算上面的部位筛选</span></div>
      </details>
    </div>
    <div class="v3d-viewbar" role="toolbar" aria-label="3D 视图控制">
      <span class="lb">视图</span>
      <button type="button" class="sm ghost" id="v3-reset" title="把镜头恢复到默认的左前上方 3/4 视角">重置视角</button>
      <button type="button" class="sm ghost" data-v3-view="front" title="正前视图（机头朝你）">前</button>
      <button type="button" class="sm ghost" data-v3-view="back" title="正后视图">后</button>
      <button type="button" class="sm ghost" data-v3-view="top" title="顶视图">顶</button>
      <button type="button" class="sm ghost" data-v3-view="bottom" title="底视图">底</button>
      <button type="button" class="sm ghost" data-v3-view="left" title="左视图">左</button>
      <button type="button" class="sm ghost" data-v3-view="right" title="右视图">右</button>
      <button type="button" class="sm ghost" id="v3-body" title="车体底图只是外观粗块（26% 灰蓝、不可编辑），可以单独藏掉">隐藏车体底图</button>
      <button type="button" class="sm ghost" id="v3-fit" title="把镜头缩放到当前高亮的那一块（先在 3D 或列表里点一块）">缩放到选中</button>
      <span class="hint">鼠标：左键转 · 滚轮远近 · 右键平移</span>
    </div>
    <div class="card" style="margin-bottom:12px"><h3>批量 ERA（爆反）厚度/显示值 <span class="sub">勾选「装甲」页签里的 ERA 组，这里一键批量写</span></h3>
      <div class="toolbar">
        <label title="${esc(I18N.t('ui.text.10690'))}">${esc(I18N.t('ui.text.10790'))} <input id="v3_era_th" style="width:60px" placeholder="留空不改"></label>
        <label title="${esc(I18N.t('ui.text.10692'))}">${esc(I18N.t('ui.text.10693'))} <input id="v3_era_hp" style="width:60px" placeholder="留空不改"></label>
        <label title="${esc(I18N.t('ui.text.10694'))}">${esc(I18N.t('ui.text.10695'))} <input id="v3_era_sc" style="width:56px" placeholder="留空不改"></label>
        <label title="${esc(I18N.t('ui.text.10696'))}">${esc(I18N.t('ui.text.10697'))} <select id="v3_era_sh" style="width:78px"><option value="">—</option><option value="1">${esc(I18N.t('ui.text.10698'))}</option><option value="0">${esc(I18N.t('ui.text.10699'))}</option></select></label>
        <button class="primary" id="btnV3EraBatch">应用到勾选的 ERA 组</button>
        <button class="ghost" id="btnV3EraAll">全选 ERA 组</button>
        <button class="ghost" id="btnV3EraNone">清空</button>
        <span class="sp"></span>
        <span class="hint" id="v3_era_sel_cnt">已选 ${BATCH_ERA.size} 个 ERA 组</span>
      
        <div class="hint" style="margin-top:6px">${esc(I18N.t('ui.text.10791'))}</div></div>
    </div>
    <div id="v3d-wrap">
      <div>
        <div class="v3d-hl" id="v3d-hl"></div>
        <div class="card" id="v3d-panel"></div>
        <div class="card"><h3>部件（按部位分组） <span class="sub" id="v3d-count"></span>
            <span class="sp"></span><span class="hint">单击=高亮 · 双击=高亮+缩放</span></h3>
          <div id="v3d-list"><div class="empty" style="padding:8px">读取中…</div></div></div>
      </div>
      <div id="v3d">
        <div class="v3d-msg" id="v3d-msg">正在按需解码 ${esc(d.model||d.unit)} …</div>
        ${v3Legend()}
      </div>
    </div>
  </div>`;
}

/* 面板：选中部件的层 / 部位 / 状态 / 装甲；选到发动机时给马力输入框 */
function v3Panel(){
  const p=$('#v3d-panel'); if(!p) return;
  const s=V3SEL, d=A, st=(V3&&V3.stats)||{};
  const eng=st.engine||{};
  /* 「当前高亮」条：和筛选彻底分开——筛选只管显示哪些块，这里只管"我现在点着哪一块"，
     并且永远有「清除高亮」这个可逆出口（玩家反馈：点了不知道选中了啥、也退不回去）。 */
  const hl=$('#v3d-hl');
  if(hl){
    if(!s){
      hl.innerHTML='<span class="v3d-hl-t">当前高亮：<b>无</b> —— 单击 3D 里的一块，或点下面列表的一层；再点同一块 / 点空白处取消。</span>';
    }else{
      hl.innerHTML=`<span class="v3d-hl-t">当前高亮：<b>${esc(s.cn||s.name)}</b>
        <span class="v3d-hl-sub">${esc(s.name)} · ${esc(s.bucketLabel||'')}${s.engine?' · 发动机':''}</span></span>
        <span class="sp"></span>
        <button type="button" class="sm ghost" id="v3d-hl-fit" title="缩放到这一块">缩放到它</button>
        <button type="button" class="sm ghost" id="v3d-hl-clear" title="取消高亮（在 3D 里点空白处也一样）">清除高亮</button>`;
      const bf=$('#v3d-hl-fit');
      if(bf) bf.onclick=()=>{const t=window.WT3D; if(t&&t.selectedIndex>=0) t.zoomToSub(t.selectedIndex);};
      const bc=$('#v3d-hl-clear');
      if(bc) bc.onclick=()=>{const t=window.WT3D; if(t) t.selectSub(null);};
    }
  }
  if(!s){
    const lay=st.layers||{};
    p.innerHTML=`<h3>部件装甲 <span class="sub">未选中</span></h3>
      <div class="empty">在 3D 里点一块，或点下面「部件（按部位分组）」里的层（双击 = 高亮并缩放到该块）。<br>
      半透明 = <b>外部装甲</b>；实心 = <b>车体/炮塔主装甲</b>；深色 = <b>内部模块</b>；
      浅灰蓝 = <b>外观模型粗块</b>（只有车形，没有装甲值）。</div>
      <div class="row"><label>当前分层</label><div class="mono">${['outer','hull','inner','other']
        .map(k=>`${LAYER_CN[k]} ${lay[k]??0}`).join(' · ')}</div></div>
      <div class="row"><label>损毁部件</label><div class="mono">${st.destroyed??0} 个（默认藏 ${st.hiddenByDefault??0}）
        ${st.onlyDestroyed?`· 仅损毁可用 ${st.onlyDestroyed}`:''}</div></div>
      <div class="row"><label>发动机</label><div class="mono">${esc(eng.note||'—')}</div></div>`;
    return;
  }
  const a=s.armor;
  const stateTag = s.state==='destroyed'
    ? `<span class="tag bad">${s.onlyDestroyed?'仅损毁模型可用':'损毁残骸'}</span>`
    : (s.standInFor?(s.standInWhy==='prefer_body'
        ? '<span class="tag ok">外观模型（游戏里可见的完好网格）</span>'
        : '<span class="tag ok">完好外观（伤害模型只有残骸，这是外观模型替身）</span>')
                   :'<span class="tag ok">完好</span>');
  const srcTag = s.source==='xray' ? '<span class="tag q">X 光内部模块</span>'
    : (s.role==='body'&&!s.standInFor ? '<span class="tag">外观模型粗块</span>' : '');
  const head=`<h3>${esc(s.cn||s.name)} <span class="sub">${esc(s.name)}</span>
    ${layerTag(s.layer)}${srcTag}${stateTag}</h3>`;
  const layerRow=`<div class="row"><label>所属层</label>
    <div class="mono">${esc(s.layerLabel||LAYER_CN[s.layer]||s.layer)}
      <span class="hint">（${esc(s.layerWhy||'')}）</span></div></div>
    <div class="row"><label>所属部位</label><div class="mono">${esc(s.bucketLabel||'')
      }${s.zoneLabel?` · ${esc(s.zoneLabel)}`:''}${s.group?` · 组 ${esc(s.group)}`:''}</div></div>`;
  if(s.engine){
    const e=d.engine||{};
    const fromXray=s.source==='xray';
    p.innerHTML=head+layerRow+
      `<div class="alert info" style="margin:8px 0">发动机几何来自 <b>${fromXray?'_xray':'_dmg'}</b> 模型
       ${fromXray?'（该车 <code>_dmg</code> 里没有发动机网格）':'（该车 <code>_dmg</code> 里就有发动机网格）'}。
       马力写 <code>VehiclePhys/engine/horsePowers</code>（游戏显示 = horsePowers × ${HP_FACTOR}），改完点右上角「保存并安装到游戏」。</div>
      <div class="row"><label>马力（游戏显示值）★</label><input id="v3_eng_hp" data-eng="horsePowers"
        value="${hpShow(e.horsePowers)}" data-orig="${hpShow(e.horsePowers)}" placeholder="留空不改"
        title="填 5000 → 游戏里显示 5000（实际写 horsePowers=5000/${HP_FACTOR}）"></div>
      <div class="row"><label>maxRPM</label><input id="v3_eng_rpm" data-eng="maxRPM"
        value="${num(e.maxRPM)}" data-orig="${num(e.maxRPM)}" placeholder="留空不改"></div>
      <div class="hint" style="margin-top:6px">${esc(eng.note||'')}</div>`;
    bindV3PanelInputs();          // 必须等 innerHTML 落进 DOM 之后才能挂监听
    return;
  }
  if(!a){
    p.innerHTML=head+layerRow+
      `<div class="empty">这块是<b>${s.role==='body'?'外观模型粗块':'没有对应 DamageParts 的部件'}</b>，
      没有可以在这里改的装甲值。<br>
      要改车体首上/炮塔正面的装甲，请到「装甲」页签的表格里改（那才是真正生效的地方）。</div>`;
    return;
  }
  const g=s.group||'', n=s.part||s.name;
  const inp=(f,v,ph,tip)=>`<input data-g="${esc(g)}" data-n="${esc(n)}" data-f="${f}" data-link="armor|${esc(g)}|${esc(n)}|${f}"
      value="${num(v)}" data-orig="${num(v)}" placeholder="${ph}" ${tip?`title="${esc(tip)}"`:''}>`;
  const eff=armorEff({thickness:a.thickness,quality:a.quality});
  p.innerHTML=head+layerRow+
    `<div class="row"><label title="${esc(ARMOR_TIPS.armorThickness)}">标称厚度</label>${inp('thickness',a.thickness,'留空不改',ARMOR_TIPS.armorThickness)}</div>
    <div class="row"><label title="${esc(ARMOR_TIPS.armorQuality)}">装甲质量 ★</label>${inp('quality',a.quality,'留空不改',ARMOR_TIPS.armorQuality)}</div>
    <div class="row"><label title="${esc(ARMOR_TIPS.armorClass)}">装甲材质</label>${matSelect(`data-g="${esc(g)}" data-n="${esc(n)}" data-f="class" data-orig="${esc(a.class==null?'':a.class)}" title="${esc(ARMOR_TIPS.armorClass)}"`, a.class)}</div>
    <div class="row"><label title="${esc(ARMOR_TIPS.hp)}">生命值 hp</label>${inp('hp',a.hp,'留空不改',ARMOR_TIPS.hp)}</div>
    <div class="row"><label title="${esc(ARMOR_TIPS.armorEffectiveThicknessMax)}">有效上限</label>${inp('max',a.max,'留空不改',ARMOR_TIPS.armorEffectiveThicknessMax)}</div>
    <div class="row"><label>有效抗穿</label><div class="mono" id="v3-eff" title="有效抗穿 ≈ 标称厚度 × 装甲质量（未含角度修正）">${eff}</div></div>
    <div class="hint" style="margin-top:8px">★ = 真正乘到抗穿上的系数。厚度只影响 X 光显示。
      ${a.inherited&&a.inherited.quality?'<br>当前质量是<b>继承组值</b>，填数会写在这块板自己的节点上。':''}</div>`;
  bindV3PanelInputs();            // 同上：先落 DOM 再挂监听
}

function bindV3PanelInputs(){
  $$('#v3d-panel input,#v3d-panel select').forEach(el=>{
    el.addEventListener('input',()=>{
      el.classList.toggle('changed',el.value!==el.dataset.orig);
      // 改装甲质量时立刻给这块板上色，直观看出"哪块被加强了"
      if(el.dataset.f==='quality'&&window.WT3D){
        const n=el.dataset.n;
        window.WT3D.setArmorQuality(n,el.value.trim()===''?null:el.value.trim());
        const it=$(`#v3d-list .it.on .v3d-swatch`);
        if(it) it.style.background=qColor(el.value.trim()===''?null:el.value.trim());
      }
      // 有效抗穿实时预览（④）
      if(el.dataset.f==='thickness'||el.dataset.f==='quality'){
        const box=$('#v3-eff');
        if(box){
          const t=$('#v3d-panel input[data-f="thickness"]'), q=$('#v3d-panel input[data-f="quality"]');
          const tv=t?parseFloat(t.value):NaN, qv=q?parseFloat(q.value):NaN;
          box.textContent=(!isNaN(tv)&&!isNaN(qv))?((Math.round(tv*qv*10)/10)+' mm'):'—';
        }
      }
    });
  });
  return '';
}

/* 列表：按「部位」聚合，每个部位下面才是具体的层/板（复杂复合装甲一个部位可能有 5~10 层，
   默认折叠 >8 层的部位，避免一上来把几十层平铺给玩家）。行的单击/双击由 bindV3Shell 的事件委托接管。 */
function v3List(){
  const box=$('#v3d-list'); if(!box||!V3) return;
  const T=window.WT3D;
  /* 6 部位归类：外部层→附加装甲；内部层→内部件；主装甲层再按 bucket 分车体/炮塔/炮盾；
     其它层→其它。和装甲页 kindOfArmorPart / viewer3d.partKind 同一套规则。
     （内联而不是调用 kindOfSub：selftest 只把这几个函数抠出来单跑，不能依赖外部函数。） */
  const kindOf=s=>{
    const L=s.layer||'other';
    if(L==='outer') return 'shield';
    if(L==='inner') return 'inner';
    if(L==='hull'){
      const b=s.bucket||'other';
      return (b==='hull'||b==='turret'||b==='mask')?b:'other';
    }
    return 'other';
  };
  const rows=[];
  V3.submeshes.forEach((s,i)=>{
    if(!(s.role==='part'||s.part)) return;          // 只列可点选的（含完好替身）
    if(T&&!(i<0)&&!T.isVisible(i)) return;          // 被筛掉的隐藏
    rows.push([s,i]);
  });
  const parts=V3.submeshes.filter(s=>s.role==='part').length;
  const cnt=$('#v3d-count');
  if(cnt) cnt.textContent=`${rows.length} 行 / 共 ${V3.submeshes.length} 子块 · 可点选 ${parts}`;
  const lc=$('#v3-layer-count');
  if(lc){
    const vis=V3.submeshes.filter((s,i)=>T?T.isVisible(i):true);
    const by={outer:0,hull:0,inner:0,other:0};
    vis.forEach(s=>{by[s.layer||'other']=(by[s.layer||'other']||0)+1});
    const hidden=V3.submeshes.length-vis.length;
    lc.textContent=`显示 ${vis.length} / ${V3.submeshes.length} 个子块`
      +`${hidden?` · 已筛掉 ${hidden}`:''}`
      +`　外部 ${by.outer} · 车体 ${by.hull} · 内部 ${by.inner} · 其它 ${by.other}`;
  }
  // 部位 chip 上的「该部位共几层」角标（不管当前筛没筛，都显示总层数，玩家心里有数）
  const kindTotal={};
  V3.submeshes.forEach(s=>{const k=kindOf(s); kindTotal[k]=(kindTotal[k]||0)+1;});
  $$('#tabbox .chip[data-kinds]').forEach(ch=>{
    const n=kindTotal[ch.dataset.kinds]||0;
    const b=ch.querySelector('.cnt');
    if(b) b.textContent=String(n);
    ch.disabled=!n;                       // 这台车没有这一类（如没解 X 光时的「内部件」）→ 置灰，
    if(!n) ch.title='这台车的模型里没有这一类零件';   // 别让人点了没反应还以为坏了
  });
  const K6=[['hull','车体'],['turret','炮塔'],['mask','炮盾'],['shield','附加装甲'],['inner','内部件'],['other','其它']];
  const byKind={};
  rows.forEach(([s,i])=>{const k=kindOf(s); (byKind[k]||(byKind[k]=[])).push([s,i]);});
  box.innerHTML=K6.map(([k,cn])=>{
    const arr=byKind[k]; if(!arr||!arr.length) return '';
    const open=arr.length<=8;                 // 复杂装甲：>8 层默认折叠，点开才看层
    const rowHtml=arr.map(([s,i])=>{
      const a=s.armor||null;
      const meta=a?(a.thickness!=null?num(a.thickness)+' mm':'厚度 —')
          +(a.quality!=null?' · ×'+num(a.quality):'')
          +(a.class?' · '+esc(a.class):''):'无装甲值';
      const sw=`<span class="v3d-swatch" style="background:${qColor(a&&a.quality)}"></span>`;
      const badges=[
        layerTag(s.layer),
        s.state==='destroyed'?`<span class="tag bad">${s.onlyDestroyed?'仅损毁':'残骸'}</span>`:'',
        s.standInFor?'<span class="tag">替身</span>':'',
        s.engine?'<span class="tag q">发动机</span>':'',
        s.part?'':'<span class="tag bad">未对应</span>',
      ].join('');
      return `<div class="it ${V3SEL&&V3SEL===s?'on':''}" data-i="${i}"
        title="${esc(s.name)}${s.layerWhy?'\n'+esc(s.layerWhy):''}">${sw}<span class="lay-name">${esc(s.name)}</span>
        ${s.cn?`<span class="cn">${esc(s.cn)}</span>`:''}<span class="lay-meta">${meta}</span>${badges}</div>`;
    }).join('');
    return `<details class="v3d-lay-grp" data-kind="${k}" ${open?'open':''}>
      <summary><b>${cn}</b><span class="cnt">${arr.length===(kindTotal[k]||arr.length)?arr.length:arr.length+'/'+kindTotal[k]} 层</span>
        ${open?'':`<span class="v3d-note">该部位 ${arr.length} 层，点这里展开</span>`}
        <span class="sp"></span>
        <button type="button" class="sm ghost v3d-only" data-only="${k}"
          title="只在 3D 里显示「${cn}」，看这一块的整体装甲；用「重置筛选」恢复">只看</button></summary>
      <div class="v3d-lay-list">${rowHtml}</div></details>`;
  }).join('')||'<div class="empty" style="padding:8px">当前筛选下一个可点选部件都没有 —— 点「重置筛选」，或放宽部位 / 搜索 / 两个勾选项再看看</div>';
}

async function v3Select(idx){
  await flushPendingEdits();          // 先落盘 3D 面板里未写入的马力/装甲改动，避免 v3Panel 重渲染冲掉
  const T=window.WT3D, list=$('#v3d-list');
  V3SEL=(idx===null||idx===undefined||idx<0)?null:V3.submeshes[idx];
  // 骨架结构件（翼梁/钢索/发动机/油箱…）：点选后联动「内部件」列表
  if(V3SEL && V3SEL.structure){
    const g=V3SEL.part||'', nm=V3SEL.partName||V3SEL.name||'';
    const row=$$('#airInnerParts input[data-ap]').find(inp=>String(inp.dataset.ap||'')===g+'|'+nm);
    if(row){
      const tr=row.closest('tr');
      if(tr&&tr.scrollIntoView) tr.scrollIntoView({block:'center'});
      row.focus(); row.select&&row.select();
      toast((V3SEL.cn||nm)+'：已在「内部件」列表定位，可改 hp/强度/材质类');
    }else{
      toast((V3SEL.cn||nm||'该节点')+(V3SEL.inParts?'：请在「装甲」页的「内部件」卡片里改':'：这是视觉/挂点节点，不能改强度'));
    }
    if(list) $$('#v3d-list .it').forEach(el=>el.classList.remove('on'));
    v3Panel();
    return;
  }
  if(V3SEL&&V3SEL.part) WANTPART=V3SEL.part;
  if(list) $$('#v3d-list .it').forEach(el=>el.classList.toggle('on',+el.dataset.i===idx));
  v3Panel();
  const sel=$('#v3d-list .it.on'); if(sel&&sel.scrollIntoView) sel.scrollIntoView({block:'nearest'});
}

/* 把页面的筛选状态灌给 3D 视图 */
function v3PushFilters(T){
  if(!T) return;
  T.setFilter({layers:V3OPT.layers,buckets:V3OPT.buckets,kinds:V3OPT.kinds,
    q:V3OPT.q,onlyArmor:V3OPT.onlyArmor});
  T.setDestroyedVisible(V3OPT.destroyed);
  T.setBodyVisible(V3OPT.showBody);
  T.setOpacity(V3OPT.opacity);
}

/* 同步 6 部位 / 渲染层 / 车体位置 三排 chip 的选中外观（只改外观，不动数据） */
function syncV3Chips(){
  const set=(sel,obj)=>$$(sel).forEach(b=>{
    const k=b.dataset.kinds||b.dataset.layers||b.dataset.buckets;
    const on=!!obj[k];
    b.classList.toggle('on',on); b.classList.toggle('off',!on);
    b.setAttribute('aria-pressed',on?'true':'false');
  });
  set('#tabbox .chip[data-kinds]', V3OPT.kinds);
  set('#tabbox .chip[data-layers]', V3OPT.layers);
  set('#tabbox .chip[data-buckets]', V3OPT.buckets);
}

function bindV3Shell(){
  // 绑定时 viewer3d.js 可能还没加载完，所以不能把 window.WT3D 存成常量：每个回调现取一次。
  const T=()=>window.WT3D;
  /* ===== 视图控制（高亮/镜头）===== */
  $('#v3-reset').onclick=()=>{const t=T(); if(t) t.resetView();};
  $$('#tabbox [data-v3-view]').forEach(btn=>{
    btn.onclick=()=>{ const t=T(); if(t) t.setView(btn.dataset.v3View); };
  });
  $('#v3-body').onclick=()=>{
    V3OPT.showBody=!V3OPT.showBody;
    $('#v3-body').textContent=V3OPT.showBody?'隐藏车体底图':'显示车体底图';
    const t=T(); if(t) t.setBodyVisible(V3OPT.showBody); else v3List();
  };
  $('#v3-fit').onclick=()=>{
    const t=T();
    if(!t) return;
    const i=t.selectedIndex;
    if(i===undefined||i<0){ toast('先在 3D 里点一块，或在右边列表里点一行'); return; }
    if(!t.isVisible(i)){ toast('这块当前被筛掉了，先点「重置筛选」或放宽部位'); return; }
    t.zoomToSub(i);
  };
  /* ===== 筛选（只负责"显示哪些"）===== */
  $('#v3d-reset-filter').onclick=()=>{
    // 恢复默认：所有部位/层/位置都显示、搜索清空、两个勾选关掉（不动高亮、透明度、X 光数据源）
    ['outer','hull','inner','other'].forEach(k=>{V3OPT.layers[k]=true});
    ['hull','turret','mask','other'].forEach(k=>{V3OPT.buckets[k]=true});
    ['hull','turret','mask','shield','inner','other'].forEach(k=>{V3OPT.kinds[k]=true});
    V3OPT.q=''; V3OPT.onlyArmor=false; V3OPT.destroyed=false;
    const q=$('#v3-q'); if(q) q.value='';
    const oa=$('#v3-onlyarmor'); if(oa) oa.checked=false;
    const ds=$('#v3-dstr'); if(ds) ds.checked=false;
    syncV3Chips();
    const t=T();
    if(t){
      t.setFilter({layers:V3OPT.layers,buckets:V3OPT.buckets,kinds:V3OPT.kinds,q:'',onlyArmor:false});
      t.setDestroyedVisible(false);
    } else v3List();
    toast('筛选已重置：所有部位都显示',5000);
  };
  /* 6 部位 chips：3D 里唯一对玩家暴露的筛选维度 */
  $$('#tabbox .chip[data-kinds]').forEach(btn=>{
    btn.onclick=()=>{
      const k=btn.dataset.kinds;
      V3OPT.kinds[k]=!V3OPT.kinds[k];
      syncV3Chips();
      const t=T(); if(t) t.setFilter({kinds:V3OPT.kinds}); else v3List();
    };
  });
  /* 高级：渲染层 / 车体位置（交叉条件；改完按「层 × 位置」重算上面的 6 部位） */
  $$('#tabbox .chip[data-layers],#tabbox .chip[data-buckets]').forEach(btn=>{
    btn.onclick=()=>{
      const kind=btn.dataset.layers?'layers':'buckets';
      const k=btn.dataset[kind];
      V3OPT[kind][k]=!V3OPT[kind][k];
      kindsFromLayersBuckets();
      syncV3Chips();
      const t=T(); if(t) t.setFilter({[kind]:V3OPT[kind],kinds:V3OPT.kinds}); else v3List();
    };
  });
  $('#v3-dstr').onchange=e=>{V3OPT.destroyed=e.target.checked;
    const t=T(); if(t) t.setDestroyedVisible(V3OPT.destroyed); else v3List();};
  $('#v3-onlyarmor').onchange=e=>{V3OPT.onlyArmor=e.target.checked;
    const t=T(); if(t) t.setFilter({onlyArmor:V3OPT.onlyArmor}); else v3List();};
  $('#v3-op').oninput=e=>{
    V3OPT.opacity=+e.target.value;
    $('#v3-opv').textContent=Math.round(V3OPT.opacity*100)+'%';
    const t=T(); if(t) t.setOpacity(V3OPT.opacity);   // T 是"取 WT3D"的函数，不能写成 T.setOpacity
  };
  let qt=null;
  $('#v3-q').oninput=e=>{
    const v=e.target.value;
    clearTimeout(qt);
    qt=setTimeout(()=>{
      V3OPT.q=v;
      const t=T(); if(t) t.setFilter({q:v}); else v3List();
    },120);
  };
  $('#v3-xray').onchange=async e=>{
    V3OPT.xray=e.target.checked;
    await flushPendingEdits();              // 3D 面板里的马力/装甲改动先落内存，再换数据源重渲染
    V3=null; V3SEL=null; V3SHOWN=null;     // 换数据源：重新取
    renderMesh();
  };
  /* 部件列表（按部位分组）：单击=高亮，双击=高亮+缩放，「只看」=部位级隔离（只看这一块装甲）。
     用事件委托：v3List() 每次都重画 innerHTML，委托不用重新绑。 */
  const listBox=$('#v3d-list');
  if(listBox){
    listBox.addEventListener('click',ev=>{
      const only=ev.target.closest('.v3d-only');
      if(only){
        ev.preventDefault(); ev.stopPropagation();
        const k=only.dataset.only;
        ['hull','turret','mask','shield','inner','other'].forEach(x=>{V3OPT.kinds[x]=(x===k)});
        syncV3Chips();
        const t=T(); if(t) t.setFilter({kinds:V3OPT.kinds}); else v3List();
        toast('只看「'+(KIND_SHORT[k]||k)+'」：其它部位已隐藏，点「重置筛选」恢复',5000);
        return;
      }
      const row=ev.target.closest('.it');
      if(row){
        const i=+row.dataset.i; const t=T();
        if(!t) return;
        // 和 3D 画布同一套语义：点没高亮的块 → 高亮它；再点同一块 → 取消
        if(t.selectedIndex===i) t.selectSub(null); else t.selectSub(i);
      }
    });
    listBox.addEventListener('dblclick',ev=>{
      const row=ev.target.closest('.it');
      if(!row) return;
      const i=+row.dataset.i; const t=T();
      if(t){ t.selectSub(i); t.zoomToSub(i); }
    });
  }
  // 批量 ERA（3D 视图区上方，与「装甲」页签共用 BATCH_ERA）
  const eraGroups=()=>((A&&A.groups)||[]).map(g=>g.group).filter(g=>/^era_/i.test(g));
  const updEraCnt=()=>{const c=$('#v3_era_sel_cnt');if(c)c.textContent='已选 '+BATCH_ERA.size+' 个 ERA 组'};
  const bb=$('#btnV3EraBatch');
  if(bb) bb.onclick=async()=>{
    if(!BATCH_ERA.size){toast('先在「装甲」页签勾选 ERA 组（或点「全选 ERA 组」）');return}
    // KE/CE（显示值）已移除：实际防护只由「厚度」决定
    const th=$('#v3_era_th').value.trim(), hp=$('#v3_era_hp').value.trim(), sc=$('#v3_era_sc').value.trim();
    const shSel=$('#v3_era_sh'); const sh=shSel?shSel.value:'';
    if(!th&&!hp&&!sc&&sh===''){toast(I18N.t('ui.text.10700'));return}
    for(const [v,nm] of [[th,I18N.t('ui.text.10691')],[hp,I18N.t('ui.text.10693')],[sc,I18N.t('ui.text.10695')]]){
      if(v!=='' && (isNaN(Number(v)) || Number(v)<0)){ toast(nm+' '+I18N.t('ui.text.10701')); return; }
    }
    const r=await post('/api/save',{changes:[{kind:'era_batch',unit:curUnit,groups:[...BATCH_ERA],
      thickness:th||null,hp:hp||null,stopChance:sc||null,shatters:(sh===''?null:(sh==='1'))}]});
    if(r.ok){toast('已批量写入 '+r.results[0].wrote.length+' 处（内存）');appliedChanges++}
    else toast('失败：'+esc(r.results?.[0]?.error||r.error));
  };
  const ba=$('#btnV3EraAll'); if(ba) ba.onclick=()=>{eraGroups().forEach(g=>BATCH_ERA.add(g));updEraCnt()};
  const bn=$('#btnV3EraNone'); if(bn) bn.onclick=()=>{BATCH_ERA.clear();updEraCnt()};
}

async function renderMesh(){
  const d=A;
  const wantXray=!!V3OPT.xray;
  const key=d.unit+(wantXray?'|xray':'');
  const needFetch=!V3||V3KEY!==key;
  if(needFetch){V3=null;V3SEL=null;}
  $('#tabbox').innerHTML=v3Shell();
  bindV3Shell();
  if(needFetch){
    let j=null;
    try{ j=await api('/api/mesh/'+encodeURIComponent(d.unit)+(wantXray?'?xray=1':'')); }
    catch(e){ j={error:String(e&&e.message||e)}; }
    if(!j||j.error){
      const m=$('#v3d-msg');
      if(m){
        m.style.pointerEvents='auto';
        m.innerHTML=`<div class="alert">3D 网格解码失败：${esc((j&&j.error)||'未知错误')}<br>
          <span class="hint">模型包：${esc((j&&j.model)||d.model||'?')}</span></div>`;
      }
      const p=$('#v3d-panel'); if(p) p.innerHTML='<div class="empty">解码失败，见左侧提示。</div>';
      const l=$('#v3d-list'); if(l) l.innerHTML='';
      return;
    }
    V3=j; V3KEY=key;
  }
  const st=V3.stats||{};
  // 异步解码可能耗时（直升机包 184MB），期间用户切走页签/换车 → #v3stats 已被移除。回填前先确认。
  const _vs=$('#v3stats');
  if(!_vs || tab!=='mesh' || curUnit!==d.unit) return;
  _vs.textContent=`${st.triangles} 三角形 · ${st.submeshes} 子块 · 命中 ${st.matched}`
    +` · ${V3.cached?'内存缓存':(V3.elapsedMs+' ms 解码')}`+(V3.xray?' · 含 X 光':'');
  const _vb=$('#v3-body'); if(_vb) _vb.textContent=V3OPT.showBody?'隐藏车体底图':'显示车体底图';
  let T;
  try{ T=await wait3D(); }
  catch(e){ $('#v3d-msg').innerHTML='<div class="alert">'+esc(e.message)+'</div>'; return; }
  T.onPick=(s)=>v3Select(V3.submeshes.indexOf(s));
  T.onFilter=()=>{ v3List(); };
  try{
    T.mount($('#v3d'));
    /* 画布单击语义：点中新的一块 → 高亮切过去；点空白 / 再点同一块 → 取消高亮。
       viewer3d 自己只做"点中→选中"，没有取消出口；这里在它的 pointerup 之后补上，
       并沿用同样的 4px 拖动阈值，避免拖动视角时误取消。 */
    const cvs=$('#v3d .view3d-canvas');
    if(cvs && !cvs.__wtClickBound){
      cvs.__wtClickBound=1;
      let downAt=null, selBefore=-1;
      cvs.addEventListener('pointerdown',e=>{
        if(e.button!==0){ downAt=null; return; }
        downAt={x:e.clientX,y:e.clientY}; selBefore=T.selectedIndex;
      },true);
      cvs.addEventListener('pointerup',e=>{
        if(!downAt||e.button!==0) return;
        const moved=Math.abs(e.clientX-downAt.x)>4||Math.abs(e.clientY-downAt.y)>4;
        downAt=null;
        if(moved) return;
        // 点完 selection 没变 = 点空白 or 再点同一块 → 取消高亮（本来就没高亮就什么都不做）
        if(T.selectedIndex===selBefore && selBefore>=0) T.selectSub(null);
      },true);
    }
    if(V3SHOWN!==key){
      T.show(V3);
    try{
      const _k=String((A&&A.kind)||''); 
      if(_k==='air'||_k==='helicopter'){
        T.setFilter({layers:{outer:true,hull:true,inner:true,other:true},onlyArmor:false});
        T.setBodyVisible(true);
        if(window.__WT3D_STRUCT_ON!==false && T.setStructureMode) T.setStructureMode(window.__WT3D_STRUCT_MODE||'wire');
      }
    }catch(e){}
    try{
      const bar=document.querySelector('#v3 .v3d-viewbar')||document.querySelector('.v3d-viewbar');
      if(bar && !document.getElementById('v3StructChk')){
        const lab=document.createElement('label');
        lab.style.cssText='display:flex;gap:4px;align-items:center;font-size:12px;color:var(--color-text-secondary)';
        lab.innerHTML='<span style="margin-right:2px">'+esc(I18N.t('ui.text.10882'))+'</span>'+
          '<select id="v3StructMode" style="font-size:12px">'+
          '<option value="off">'+esc(I18N.t('ui.text.10883'))+'</option>'+
          '<option value="wire" selected>'+esc(I18N.t('ui.text.10884'))+'</option>'+
          '<option value="solid">'+esc(I18N.t('ui.text.10885'))+'</option></select>';
        bar.appendChild(lab);
        const selMode=lab.querySelector('select');
        const applyMode=()=>{ const v=selMode.value; window.__WT3D_STRUCT_MODE=v; window.__WT3D_STRUCT_ON=(v!=='off');
          try{ (T.setStructureMode||T.setAirStructureMode).call(T, T.setStructureMode? v : (v!=='off')); }catch(e){} };
        selMode.onchange=applyMode;
      }
    }catch(e){}
      V3SHOWN=key;
      v3PushFilters(T);
      if(WANTPART){
        const hit=T.selectByName(WANTPART);
        if(hit>=0) V3SEL=V3.submeshes[hit];
      }
    }else{
      v3PushFilters(T);
      if(V3SEL) T.selectSub(V3.submeshes.indexOf(V3SEL));
    }
  }catch(e){
    const m=$('#v3d-msg');
    if(m){m.style.display='';m.style.pointerEvents='auto';
      m.innerHTML='<div class="alert">3D 初始化失败：'+esc(e&&e.message||e)+
        '<br><span class="hint">多半是浏览器没开 WebGL（换 Chrome/Edge，或关掉显卡加速后重开）。'+
        '装甲/弹药页签不受影响。</span></div>';}
    return;
  }
  const m=$('#v3d-msg'); if(m) m.style.display='none';
  v3List();
  v3Panel();
  if(V3.warnings&&V3.warnings.length) toast('模型提示：'+V3.warnings.map(esc).join('；'),6000);
  if((st.engine||{}).inXray&&!V3.xray) toast(esc(st.engine.note),6000);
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

/* 本车游戏内到底有没有这条弹链：
   · 默认弹链（顶层 bullet / kind=default）永远有；
   · 其余看载具 blk 的 modifications —— API 已经给每条弹链带上 mod（改装条目）和 registered。
   共享炮文件（*_user_cannon.blk 等）里常带着同类炮的全部弹种，但车没有的弹种游戏里用不到。 */
let AMMO_SHOW_SHARED=false;      // 是否显示「炮文件里有、但本车没有」的弹种（默认收起）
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

/* 一门炮的整张卡片（坦克「弹药」与飞机「武器挂载」里的机炮共用） */
/* 导弹/火箭可编辑字段（= 后端 wtlib.ROCKET_EDIT_FIELDS 白名单，两边必须一致，
 * 否则要么输入框写不进去、要么白名单里的字段界面上根本没有输入框）。
 * 老格式：顶层 timeFire/force(+二级 timeFire1/force1)；新格式（62 份，如 PL-15）把动力段
 * 挪进 propulsion0/1/impulse0{time,force,massLost}，那种只读展示（见 propulsionHtml）。 */
const ROCKET_FLDS=[
  ['loadFactorMax','可承受过载 loadFactorMax','G',0],
  ['timeFire','动力段时长 timeFire','s',0],
  ['dragCx','阻力系数 dragCx','',0],
  ['CxK','阻力修正 CxK','',0],
  ['finsLatAccel','舵面横向过载 finsLatAccel','G',0],
  ['force','推力 force','N',1],
  ['timeFire1','二级动力段时长 timeFire1','s',1],
  ['force1','二级推力 force1','N',1],
  ['mass','质量 mass','kg',1],
  ['massEnd','燃尽质量 massEnd','kg',1],
  ['endSpeed','末端速度 endSpeed','m/s',1],
  ['startSpeed','初速 startSpeed','m/s',1],
  ['machMax','最大马赫 machMax','',1],
  ['maxSpeed','投弹最大速度 maxSpeed','m/s',1],
  ['maxDistance','最大射程 maxDistance','m',1],
  ['rangeMax','动力射程 rangeMax','m',1],
  ['timeLife','自毁时间 timeLife','s',1],
  ['explosiveMass','装药 explosiveMass','kg',1],
  ['warheadMass','战斗部 warheadMass','kg',1],
  ['maxDeltaAngle','最大偏转角 maxDeltaAngle','rad',1],
  ['caliber','口径 caliber','m',1],
  ['length','长度 length','m',1],
];
// 导引头（guidance 块）可编辑参数
const SEEKER_FLDS=[
  ['rangeMax','最大距离 rangeMax','m'],
  ['fov','视场 fov','°'],
  ['gateWidth','门宽 gateWidth',''],
  ['lockAngleMax','最大锁定角 lockAngleMax','°'],
  ['angleMax','最大角度 angleMax','°'],
  ['rateMax','最大跟踪速率 rateMax','°/s'],
  ['minAngleToSun','最小太阳角 minAngleToSun','°'],
  ['sideLobesAttenuation','旁瓣衰减 sideLobesAttenuation','dB'],
  ['angleGateRate','角门速率 angleGateRate',''],
  ['lockDistance','锁定距离 lockDistance','m'],
  ['prolongationTimeMax','最大延长锁定 prolongationTimeMax','s'],
  ['targetRadiusMin','最小目标半径 targetRadiusMin',''],
  ['breakLockMaxTime','脱锁最大时间 breakLockMaxTime','s'],
  ['warmUpTime','预热时间 warmUpTime','s'],
  ['workTime','工作时间 workTime','s'],
  ['lockTimeOut','锁定超时 lockTimeOut','s'],
];
/* 制导方式（整体换结构，不是只改字符串） */
const GUIDANCE_TYPE_CN={
  saclos:'半自动指令线导 SACLOS（线控）',
  laser:'激光半主动 laser（laserSeeker）',
  optical:'光学/红外/电视 optical（opticalSeeker）',
  radar:'雷达 radar（radarSeeker）',
  sns:'卫星/惯导 sns（GPS/INS）',
};
const GUIDANCE_CONVERT_TYPES=['saclos','laser','optical','radar'];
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
/* ==================================================================== 钢针修改器（APFSDS · Lanz-Odermatt）
 * 研究员结论（_research_apfsds.md）：钢针 apds_fs_* 的 damage/kinetic 里只有 lanzOdermatt*
 * 字段，普通 AP 只有 demarre*，两套互斥。LO 公式没有质量项 → mass / caliber 不影响钢针穿深。
 * 校准公式（5 发实弹反解 C=0.99 / K=2.47e10，误差 <0.5%）：
 *   P = C · L · 1/tanh(0.283+0.0656·L/D) · √(ρp/7850) · exp(-K/(ρp·v²))
 *   L = lanzOdermattWorkingLength (mm)，D = damageCaliber×1000 (mm)，
 *   ρp = lanzOdermattDensity (kg/m³)，v = bullet/speed (m/s)。
 * 与后端 server.py 的 lo_penetration() 完全同一公式（前端实时预览 / 后端读回校验）。 */
const DART_C=0.99, DART_K=2.47e10;
const DART_MATERIALS=[
  {v:'steel',          cn:'钢',   rho:7760},
  {v:'tungsten',       cn:'钨',   rho:17500},
  {v:'depletedUranium',cn:'贫铀', rho:18600},
];
/* 硬性安全范围（以后端 /api/ammo 的 dartLimits 为准，这里只是兜底；超界后端会直接拒绝）。
 * 库内实测：L 100~685mm、D 9~44mm、v 1385~1980m/s、L/D≈9~30；这里留少量余量。 */
const DART_LIMITS_DEF={
  workingLength:[20,1200], D:[5,60], ld:[5,45], speed:[100,2200],
  density:[7760,17500,18600],
  materialDensity:{steel:7760,tungsten:17500,depletedUranium:18600},
};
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

/* ==================================================================== 动力（坦克「动力」/ 飞机「气动」里都复用这一块） */
function powerFieldsHtml(d){
  const air=d.kind==='air';
  const tr=(d&&d.transmission)||{};
  return `<div class="card"><h3>${esc(d.name)} <span class="sub">${esc(d.unit)}</span></h3>
    ${air?`<div class="alert"><b>飞机引擎单位是牛顿</b>：5000 kgf = 49000 N；
      <code>ThrustMax</code> 是<b>按高度/速度的表</b>，不能换成标量；
      <code>Mode0..4/ThrustMult</code> 会乘到实际输出上，改了 <code>Thrust</code> 要把倍率设成 1.0。</div>`
     :`<div class="alert info">坦克马力写在 <code>VehiclePhys/engine/horsePowers</code>（实测生效）。
       游戏里显示的马力 = horsePowers × ${HP_FACTOR}；下面的输入框填<b>想看到的显示马力</b>，工具自动反算 horsePowers。
       炮塔转速填的是<b>白板转速</b>（= <code>commonWeapons/Weapon/speedYaw|speedPitch</code>，1:1 直接对应）。
       <b>王牌转速会自动变慢</b>：方向机 ≈ 白板 ×0.85(mulSpeedYaw) ×0.6(gunnerSpeedDeflection) ≈ ×0.51；高低机 ≈ 白板 ×0.8(mulSpeedPitch)，再乘乘员技能（≈×0.9）。要王牌更快，就<b>把白板值再填大</b>。</div>`}
    <div class="kv">
      <div><label>马力（游戏显示值）★</label><input id="pw_hp" value="${hpShow(d.engine.horsePowers)}" data-orig="${hpShow(d.engine.horsePowers)}"
        title="填 5000 → 游戏里就显示 5000（实际写入 horsePowers=5000/${HP_FACTOR}）"></div>
      <div><label title="最大转速 maxRPM：发动机红线转速。改大 = 允许更高转速，配合马力提升极速/加速">maxRPM</label><input id="pw_rpm" value="${num(d.engine.maxRPM)}" data-orig="${num(d.engine.maxRPM)}" title="最大转速 maxRPM：改大 = 更高转速上限"></div>
      <div><label title="白板转速（方向机 speedYaw，度/秒，1:1 对应数据卡白板值）。王牌 ≈ 白板 ×0.85(mulSpeedYaw) ×0.6(gunnerSpeedDeflection) ≈ ×0.51，再乘乘员技能">白板转速（方向机）°/s</label><input id="pw_yaw" value="${num(d.turret.speedYaw)}" data-orig="${num(d.turret.speedYaw)}"
        title="填白板转速。想王牌=X，白板填 X÷0.51 左右"></div>
      <div><label title="白板转速（高低机 speedPitch，度/秒）。王牌 ≈ 白板 ×0.8(mulSpeedPitch)，再乘乘员技能">白板转速（高低机）°/s</label><input id="pw_pitch" value="${num(d.turret.speedPitch)}" data-orig="${num(d.turret.speedPitch)}"
        title="填白板转速。想王牌=X，白板填 X÷0.8 左右"></div>
      <div><label title="总弹量 = 载具 blk 的 commonWeapons/Weapon/bullets（主炮游戏里能带多少发）。多门炮请到「弹药」页按门各改各的">总弹量（主炮）★</label><input id="pw_bul" value="${num(d.turret.bullets)}" data-orig="${num(d.turret.bullets)}" title="总弹量（commonWeapons/Weapon/bullets）：游戏里主炮能带多少发。改大 = 带弹更多；改小 = 更少"></div>
    </div>
    <div class="kv" style="margin-top:10px">
      <div style="grid-column:1/-1;font-weight:600;color:var(--acc)">火炮射界（俯仰角 + 水平射界）</div>
      <div><label title="俯角下限 = limits.pitch[0]，负值表示能压多低（如 -5 = 俯角 5°）">俯角下限 °</label><input id="pw_pmin" value="${num((d.turret.pitch||{}).pitch?.[0])}" data-orig="${num((d.turret.pitch||{}).pitch?.[0])}" placeholder="如 -5"></div>
      <div><label title="仰角上限 = limits.pitch[1]，正值表示能抬多高（如 15 = 仰角 15°）">仰角上限 °</label><input id="pw_pmax" value="${num((d.turret.pitch||{}).pitch?.[1])}" data-orig="${num((d.turret.pitch||{}).pitch?.[1])}" placeholder="如 15"></div>
      <div><label title="左射界 = limits.yaw[0]（负 = 向左，如 -180 = 全向）">左射界 °</label><input id="pw_ymin" value="${num((d.turret.pitch||{}).yaw?.[0])}" data-orig="${num((d.turret.pitch||{}).yaw?.[0])}" placeholder="如 -180"></div>
      <div><label title="右射界 = limits.yaw[1]（正 = 向右，如 180 = 全向）">右射界 °</label><input id="pw_ymax" value="${num((d.turret.pitch||{}).yaw?.[1])}" data-orig="${num((d.turret.pitch||{}).yaw?.[1])}" placeholder="如 180"></div>
      <div class="hint" style="align-self:end;padding-bottom:6px">改多极端都行，穿模纯视觉、不影响开火/伤害。留空 = 不修改。<br><b style="color:var(--warn)">俯角受首上装甲模型限制：炮管下压会撞到车体首上装甲，实际俯角可能压不到设定值。</b></div>
    </div>
    <div class="kv" style="margin-top:10px">
      <div style="grid-column:1/-1;font-weight:600;color:var(--acc)">炮镜 / 望远镜放大倍率（FOV 越小 = 倍率越高，倍率 ≈ 60 ÷ FOV）</div>
      ${zoOpt('gunner','zoomOutFov','炮手镜 低倍 FOV','cockpit 块，广角视野角（度）')}
      ${zoOpt('gunner','zoomInFov','炮手镜 高倍 FOV','cockpit 块，放大视野角（度）')}
      ${zoOpt('commander','zoomOutFov','车长镜 低倍 FOV','commanderView 块')}
      ${zoOpt('commander','zoomInFov','车长镜 高倍 FOV','commanderView 块')}
    </div>
    <div class="kv" style="margin-top:10px">
      <div style="grid-column:1/-1;font-weight:600;color:var(--acc)">传动系统（速度上限 · 车体转向 · 档位传动比）</div>
      <div><label title="maxFwdSpeed：物理「速度上限」（引擎每帧封顶），不是实际极速。真实极速由 转速×档位比×驱动轮半径 决定（详见下方说明）。">前进速度上限 km/h</label><input data-trans="maxFwdSpeed" value="${num((d.transmission||{}).maxFwdSpeed)}" data-orig="${num((d.transmission||{}).maxFwdSpeed)}" title="物理封顶值，不是实际极速"></div>
      <div><label title="maxRevSpeed：倒车物理速度上限（km/h），同样不是实际极速">倒车速度上限 km/h</label><input data-trans="maxRevSpeed" value="${num((d.transmission||{}).maxRevSpeed)}" data-orig="${num((d.transmission||{}).maxRevSpeed)}" title="物理封顶值，不是实际极速"></div>
      <div><label title="maxAngSpeed：车体转向角速度上限（度/秒）">车体转向 °/s</label><input data-trans="maxAngSpeed" value="${num((d.transmission||{}).maxAngSpeed)}" data-orig="${num((d.transmission||{}).maxAngSpeed)}" title="车体转向角速度上限"></div>
      <div style="grid-column:1/-1"><span class="hint">${esc(I18N.t('ui.text.10001'))}</span></div>
      ${((d.transmission||{}).gearRatios||[]).map((r,i)=>{
        const kn=r<0?I18N.t('ui.js.515'):r===0?I18N.t('ui.js.516'):I18N.t('ui.js.517');
        return `<div><label title="${esc(I18N.t('ui.text.10012',{t1:i,t2:kn}))}">${esc(I18N.t('ui.text.9996',{t1:kn,t2:i}))}</label><input data-trans-gear="${i}" value="${num(r)}" data-orig="${num(r)}" title="${esc(I18N.t('ui.attr.243'))}"></div>`;
      }).join('')}
      <div style="grid-column:1/-1;font-weight:600;color:var(--acc);margin-top:6px">传动机构（真正决定极速 · VehiclePhys/mechanics）</div>
      <div><label title="driveGearRadius：驱动轮半径（米）。极速 ∝ 半径，调大 = 更快（过大加速变肉）。BT-5 实测 0.25">驱动轮半径 m</label><input data-trans="driveGearRadius" value="${num(tr.driveGearRadius)}" data-orig="${num(tr.driveGearRadius)}" placeholder="0.25" inputmode="decimal"></div>
      <div><label title="mainGearRatio：主减速比（最终传动）。极速 ∝ 1/主减速比，调小 = 更快（扭矩变小）">主减速比</label><input data-trans="mainGearRatio" value="${num(tr.mainGearRatio)}" data-orig="${num(tr.mainGearRatio)}" placeholder="1.88" inputmode="decimal"></div>
      <div><label title="sideGearRatio：侧减速比（左右侧传动）。极速 ∝ 1/侧减速比">侧减速比</label><input data-trans="sideGearRatio" value="${num(tr.sideGearRatio)}" data-orig="${num(tr.sideGearRatio)}" placeholder="4.4" inputmode="decimal"></div>
      <div><label title="maxBrakeForce：最大制动力（牛顿）。越大刹车/原地转向越猛">最大制动力 N</label><input data-trans="maxBrakeForce" value="${num(tr.maxBrakeForce)}" data-orig="${num(tr.maxBrakeForce)}" placeholder="40000" inputmode="decimal"></div>
      <div><label title="steerType：转向类型（clutch_braking 离合制动 / differential 差速转向 …）。老车多为 clutch_braking">转向类型</label><input data-trans="steerType" value="${esc(tr.steerType||'')}" data-orig="${esc(tr.steerType||'')}" placeholder="clutch_braking"></div>
      <div style="grid-column:1/-1" class="hint">${esc(I18N.t('ui.text.10000',{t1:num((tr.theory||{}).fwdKmh),t2:num((tr.theory||{}).revKmh),t3:num((tr.theory||{}).rpm),t4:num((tr.theory||{}).driveGearRadius),t5:num((tr.theory||{}).topRatio),t6:num((tr.theory||{}).mainGearRatio),t7:num((tr.theory||{}).sideGearRatio)}))}</div>
      <div><label title="按目标极速反算：填想要的 km/h，工具把「最高前进档」的档位比改成刚好跑到这个速度（用当前 maxRPM / 半径 / 主 / 侧减速比）。留空 = 不改">目标前进极速 km/h</label><input data-trans="targetFwdSpeed" data-orig="" value="" placeholder="例如 105" inputmode="decimal"></div>
      <div><label title="按目标倒车极速反算：填想要的 km/h，工具改倒档的档位比。留空 = 不改">目标倒车极速 km/h</label><input data-trans="targetRevSpeed" data-orig="" value="" placeholder="例如 20" inputmode="decimal"></div>
      <div style="grid-column:1/-1"><span class="hint">${esc(I18N.t('ui.text.10002'))}</span></div>
    </div>
    <div class="hint">${air?'':`<button class="sm" id="btnOverheat" title="炮管过热参数（全局表）：连续射击多久过热 / 冷却多久 / 过热后残留温度。改一处影响所有载具">炮管过热（全局表）</button>　`}改完点右上角「保存并安装到游戏」一次性落盘。</div>
  </div>`;
}
function zoOpt(slot,key,label,tip){
  const o=(A&&A.optics&&A.optics[slot])||{};
  const v=o[key];
  return `<div><label title="${esc(tip)}">${esc(label)}</label>
    <input data-opt="${slot}|${key}" value="${num(v)}" data-orig="${num(v)}" placeholder="无" title="${esc(tip)}（倍率 ≈ ${v?Math.round(600/v)/10:'—'}x）"></div>`;
}
/* ===== 数据总览：只读参考，把装甲/弹药/动力/传动/炮镜等列成一张详细总表 */
function renderOverview(){
  const d=A, tr=d.transmission||{}, en=d.engine||{}, tu=d.turret||{}, opt=d.optics||{};
  const parts=d.parts||[], br=d.br||{};
  const info=`<div class="kv">
    <div><label>名称</label><div class="mono">${esc(d.name)}</div></div>
    <div><label>ID / 类型</label><div class="mono">${esc(d.unit)} · ${esc(d.kind)}</div></div>
    <div><label>模型</label><div class="mono">${esc(d.model||'—')}</div></div>
    ${br&&br.found?`<div><label>权重 BR</label><div class="mono">${num(br.battleRating)}</div></div>`:''}
    <div><label>部件 / 核心装甲</label><div class="mono">${d.stats.total} / ${d.stats.coreArmor}</div></div>
  </div>`;
  const gear=tr.gearRatios||[];
  const pow=`<div class="kv">
    <div><label>马力（原始 / 游戏显示）</label><div class="mono">${num(en.horsePowers)} / ${en.horsePowers!=null?num(en.horsePowers*0.885):'—'}</div></div>
    <div><label>最高转速 RPM</label><div class="mono">${num(en.maxRPM)}</div></div>
    <div><label title="maxFwdSpeed / maxRevSpeed 是物理速度上限（封顶），不是实际极速；绝大多数车都是 75/10">前进 / 倒车速度上限 km/h</label><div class="mono">${num(tr.maxFwdSpeed)} / ${num(tr.maxRevSpeed)}</div></div>
    <div><label>车体转向 °/s</label><div class="mono">${num(tr.maxAngSpeed)}</div></div>
    <div><label>方向机 / 高低机 °/s</label><div class="mono">${num(tu.speedYaw)} / ${num(tu.speedPitch)}</div></div>
    <div><label>携弹量</label><div class="mono">${num(tu.bullets)}</div></div>
    <div><label>炮手镜 FOV（低/高）</label><div class="mono">${opt.gunner?num(opt.gunner.zoomOutFov)+' / '+num(opt.gunner.zoomInFov):'—'}</div></div>
    <div><label>车长镜 FOV（低/高）</label><div class="mono">${opt.commander?num(opt.commander.zoomOutFov)+' / '+num(opt.commander.zoomInFov):'—'}</div></div>
    ${gear.length?`<div style="grid-column:1/-1"><label>档位传动比（R=倒车 / N=空 / F=前进）</label><div class="mono">${gear.map((g,i)=>`${g<0?'R':g===0?'N':'F'}${i}=${g}`).join('　')}</div></div>`:''}
  </div>`;
  const armorRows=parts.map(p=>`<tr>
    <td class="pname">${esc(p.group)}/<b>${esc(p.name)}</b></td>
    <td>${esc(p.zoneLabel||'')}</td>
    <td>${p.thickness!=null?num(p.thickness):'—'}</td>
    <td>${p.quality!=null?num(p.quality):'—'}</td>
    <td>${esc(p.class||'—')}</td>
    <td>${p.hp!=null?num(p.hp):'—'}</td>
    <td>${p.ke!=null?num(p.ke):'—'}</td>
    <td>${p.ce!=null?num(p.ce):'—'}</td>
    <td>${p.keEra!=null?num(p.keEra):'—'}</td>
    <td>${p.ceEra!=null?num(p.ceEra):'—'}</td>
  </tr>`).join('');
  const armor=`<div class="hint">装甲部件 ${parts.length} 件（含内部件/非装甲件）。厚度 mm；质量=抗穿系数；KE/CE=动能/化学能抗穿系数；爆反 KE/CE=等效毫米。</div>
    <div style="max-height:50vh;overflow:auto"><table>
    <thead><tr><th>组 / 部件</th><th>部位</th><th>厚度mm</th><th>质量</th><th>材质</th><th>HP</th><th>KE</th><th>CE</th><th>爆反KE</th><th>爆反CE</th></tr></thead>
    <tbody>${armorRows}</tbody></table></div>`;
  let ammoRows='';
  if(M&&M.weapons){ M.weapons.forEach((w,wi)=>{
    (w.belts||[]).forEach(b=>{
      (b.bullets||[]).forEach(bl=>{
        ammoRows+=`<tr>
          <td>${wi+1}. ${esc(wname(w.path||w.blk,w.categoryCn||'武器'))}</td>
          <td>${esc(beltNameCn(b.id))}</td>
          <td>${esc(wname(bl.bulletName,bl.bulletType))}</td>
          <td>${esc(bl.bulletType||'')}</td>
          <td>${bl.mass!=null?num(bl.mass):'—'}</td>
          <td>${bl.explosiveMass!=null?num(bl.explosiveMass):'—'}</td>
          <td>${bl.speed!=null?num(bl.speed):'—'}</td>
          <td>${bl.caliber!=null?(bl.caliber*1000).toFixed(1):'—'}</td>
        </tr>`;
      });
    });
  }); }
  const ammo=ammoRows?`<div class="hint">弹药（每发一行）。口径 mm、弹速 m/s、质量/装药 kg。</div>
    <div style="max-height:50vh;overflow:auto"><table>
    <thead><tr><th>武器</th><th>弹链</th><th>弹种</th><th>弹型</th><th>弹重kg</th><th>装药kg</th><th>弹速m/s</th><th>口径mm</th></tr></thead>
    <tbody>${ammoRows}</tbody></table></div>`:'<div class="hint">该载具没有弹药数据（未读取或纯导弹挂载）</div>';
  $('#tabbox').innerHTML=`
    <div class="card"><h3>${esc(d.name)} <span class="sub">数据总览 · 只读参考（原版/当前值）</span></h3>${info}</div>
    <div class="card"><h3>动力 · 传动 · 炮塔 · 观瞄</h3>${pow}</div>
    <div class="card"><h3>装甲数据</h3>${armor}</div>
    <div class="card"><h3>弹药数据</h3>${ammo}</div>`;
}

/* ==================================================================== 烟雾页 */
function renderSmoke(){
  const d=A, s=d.smoke||{};
  const numV=v=>(v==null||v==='')?'':num(v);
  const changed=inp=>inp.classList.toggle('changed',inp.value!==inp.dataset.orig);
  // 抛射烟雾弹
  const g=s.grenade||{};
  let gren=`<div class="card"><h3>抛射烟雾弹 <span class="sub">数量/齐射在载具 blk；范围/时长在发射器（改动会 clone 成 _user）</span></h3>`;
  if(!g.exists){
    gren+=`<div class="hint">该车没有抛射烟雾弹（无 tank_smoke_screen_system_mod）</div>`;
  }else{
    gren+=`<div class="kv">
      <div><label title="烟雾弹总数（Weapon.bullets）">数量</label><input data-sg-f="count" data-int="1" value="${numV(g.count)}" data-orig="${numV(g.count)}"></div>
      <div><label title="每次齐射数（Weapon.salvo）">齐射数</label><input data-sg-f="salvo" data-int="1" value="${numV(g.salvo)}" data-orig="${numV(g.salvo)}"></div>
      <div><label title="齐射间隔秒（Weapon.salvoDelay）">齐射间隔 s</label><input data-sg-f="salvoDelay" value="${numV(g.salvoDelay)}" data-orig="${numV(g.salvoDelay)}"></div>
      <div><label title="发烟范围米（rocket.smokeShellRad）">发烟范围 m</label><input data-sg-f="smokeShellRad" value="${numV(g.smokeShellRad)}" data-orig="${numV(g.smokeShellRad)}"></div>
      <div><label title="持续时间秒（rocket.smokeTime）">持续时间 s</label><input data-sg-f="smokeTime" value="${numV(g.smokeTime)}" data-orig="${numV(g.smokeTime)}"></div>
      <div><label title="激活延迟秒（rocket.smokeActivateTime）">激活延迟 s</label><input data-sg-f="smokeActivateTime" value="${numV(g.smokeActivateTime)}" data-orig="${numV(g.smokeActivateTime)}"></div>
    </div>`;
    if(g.launcherBlk) gren+=`<div class="hint" style="margin-top:4px">发射器：<code>${esc(g.launcherBlk)}</code></div>`;
    if(g.note) gren+=`<div class="hint" style="margin-top:2px">${esc(g.note)}</div>`;
  }
  gren+=`</div>`;
  // 炮射烟雾弹
  let cannon=`<div class="card"><h3>炮射烟雾弹 <span class="sub">特殊弹种 · 主炮 blk 里 bulletType 含 smoke 的弹</span></h3>`;
  if(!(s.cannon||[]).length){
    cannon+=`<div class="hint">该车主炮没有炮射烟雾弹（如 105mm_us_M416_Smoke / 100mm_ussr_Smoke）</div>`;
  }else{
    cannon+=(s.cannon||[]).map(c=>`<details class="fold" open><summary class="mono">${esc(c.modName)}${c.bulletName?' · '+esc(c.bulletName):''}</summary>
      <div class="kv">
        <div><label title="发烟范围米（bullet.smokeShellRad）">发烟范围 m</label><input data-sc-mod="${esc(c.modName)}" data-sc-f="smokeShellRad" value="${numV(c.smokeShellRad)}" data-orig="${numV(c.smokeShellRad)}"></div>
        <div><label title="发烟时长秒（bullet.smokeTime）">发烟时长 s</label><input data-sc-mod="${esc(c.modName)}" data-sc-f="smokeTime" value="${numV(c.smokeTime)}" data-orig="${numV(c.smokeTime)}"></div>
        <div><label title="激活延迟秒（bullet.smokeActivateTime）">激活延迟 s</label><input data-sc-mod="${esc(c.modName)}" data-sc-f="smokeActivateTime" value="${numV(c.smokeActivateTime)}" data-orig="${numV(c.smokeActivateTime)}"></div>
        <div><label title="携弹数（bullet.bulletCount）">数量</label><input data-sc-mod="${esc(c.modName)}" data-sc-f="bulletCount" data-int="1" value="${numV(c.bulletCount)}" data-orig="${numV(c.bulletCount)}"></div>
      </div></details>`).join('');
  }
  cannon+=`</div>`;
  // 引擎烟 ESS
  const e=s.engine||{};
  const eng=`<div class="card"><h3>引擎烟 ESS <span class="sub">排气烟幕 · 载具 blk 顶层 smokeScreen*</span></h3>
    <div class="kv">
      <div><label title="该车是否有引擎烟（modifications/tank_engine_smoke_screen_system）">引擎烟</label>
        <select data-se-enable data-orig="${e.available?'1':'0'}">
          <option value="1" ${e.available?'selected':''}>有 / 启用</option>
          <option value="0" ${!e.available?'selected':''}>无 / 停用</option>
        </select></div>
      <div><label title="发烟范围米（smokeScreenRad）">发烟范围 m</label><input data-se-f="rad" value="${numV(e.rad)}" data-orig="${numV(e.rad)}"></div>
      <div><label title="发烟时长秒（smokeScreenEffectTime）">发烟时长 s</label><input data-se-f="effectTime" value="${numV(e.effectTime)}" data-orig="${numV(e.effectTime)}"></div>
      <div><label title="激活时间秒（smokeScreenActivateTime）">激活时间 s</label><input data-se-f="activateTime" value="${numV(e.activateTime)}" data-orig="${numV(e.activateTime)}"></div>
    </div>${e.fx?`<div class="hint" style="margin-top:4px">特效：${esc(e.fx)}</div>`:''}</div>`;
  $('#tabbox').innerHTML=`<div class="alert info">烟雾系统三块：<b>抛射烟雾弹</b>（发射器）、<b>炮射烟雾弹</b>（特殊弹种）、<b>引擎烟 ESS</b>。范围/时长若在共享发射器或主炮里，改动会自动 clone 成 <code>_user</code> 副本，只影响这一台车。</div>${gren}${cannon}${eng}`;
  $$('#tabbox input, #tabbox select').forEach(inp=>inp.addEventListener('input',()=>changed(inp)));
  $$('#tabbox select[data-se-enable]').forEach(sel=>sel.addEventListener('change',()=>changed(sel)));
}

function renderPower(){
  const d=A;
  $('#tabbox').innerHTML=powerFieldsHtml(d);
  $$('#tabbox input').forEach(inp=>inp.addEventListener('input',()=>
    inp.classList.toggle('changed',inp.value!==inp.dataset.orig)));
  const ob=$('#btnOverheat'); if(ob) ob.onclick=overheatDialog;
}

/* 炮管过热（全局表，像装药能量密度）：arcade/realistic/hardcore 三模式 */
async function overheatDialog(){
  const j=await api('/api/overheat');
  if(!j||j.error){ toast('读取过热表失败：'+esc(j&&j.error)); return; }
  const modes=j.modes||{};
  const MODE_CN={arcade:'街机',realistic:'历史',hardcore:'全真'};
  const rows=Object.keys(MODE_CN).map(mn=>{
    const m=modes[mn]||{};
    const f=(key,label,tip)=>`<div><label title="${esc(tip)}">${esc(label)}</label>
      <input data-oh="${mn}|${key}" value="${num(m[key])}" data-orig="${num(m[key])}" title="${esc(tip)}"></div>`;
    return `<div class="hint" style="margin-top:10px;font-weight:600;color:var(--acc)">${esc(MODE_CN[mn])}（${esc(mn)}）</div>
      <div class="kv">
        ${f('gunOverheatTime','炮管过热时间（秒）','连续射击多久后炮管过热')}
        ${f('gunOverheatCooldownTime','过热后冷却时间（秒）','过热后要等多久才能继续射击')}
        ${f('gunCooldownTime','普通冷却时间（秒）','单发后炮管冷却')}
        ${f('gunTempAfterOverheat','过热后残留温度','过热后温度降到多少（0~1）')}
      </div>`;
  }).join('');
  $('#dlg').innerHTML=`<h3>炮管过热参数（全局表）</h3>
    <div class="alert info">改的是 <code>gamedata/flightmodels/dm/overheat.blk</code>，<b>全局生效</b>（所有坦克/飞机共用）。
      过热时间越短 = 越容易过热；冷却时间越短 = 散热越快。</div>
    ${rows}
    <div class="foot"><button class="ghost" data-close>取消</button>
      <button class="primary" id="oh_go">应用</button></div>`;
  $('#dlg').classList.add('open');$('#mask').classList.add('open');
  $('#oh_go').onclick=async()=>{
    const modes_payload={};
    $$('#dlg input[data-oh]').forEach(inp=>{
      if(inp.value===inp.dataset.orig||inp.value.trim()==='') return;
      const [mn,key]=inp.dataset.oh.split('|');
      modes_payload[mn]=modes_payload[mn]||{};
      modes_payload[mn][key]=inp.value;
    });
    if(!Object.keys(modes_payload).length){ toast('没有改动'); return; }
    const r=await post('/api/save',{changes:[{kind:'overheat',modes:modes_payload}]});
    closeDlg();
    if(r.ok){toast('已写入内存（全局过热表）');appliedChanges++}
    else toast('失败：'+esc(r.results?.[0]?.error||r.error));
  };
}

/* ==================================================================== 权重页（分房 BR） */
/* battleRatingsByMode 是「该载具参加别的模式时」的 BR：飞机打陆战 = army（陆历/陆战全真），
   打海战 = fleet（海战街机/历史）。它和顶层 battleRatings 是**互相独立**的两套字段：
   旧版工具只改 battleRatings，还把它强制同步进 battleRatingsByMode，等于陆历权重改不独立。
   现在 catalog 里真实存在的每个「模式.子模式」都单独出一个输入框（data-br-bym="army.realistic"），
   留空 = 这一项不修改。 */
const BR_BYM_LABEL={
  'army.realistic':'陆历权重 army.realistic',
  'army.simulator':'陆战全真权重 army.simulator',
  'fleet.arcade':'海战街机权重 fleet.arcade',
  'fleet.realistic':'海战历史权重 fleet.realistic',
};
/* 顶层 battleRatings 在这个载具上的含义（飞机=空战，舰船=海战，坦克=地面） */
function brBaseTitle(kind){
  if(kind==='air'||kind==='helicopter') return '空战权重（battleRatings）';
  if(kind==='ship') return '海战权重（battleRatings）';
  if(kind==='tank') return '地面权重（battleRatings）';
  return '分模式权重（battleRatings）';
}
function brHtml(d){
  const br=(d&&d.br)||{};
  if(!br.found){
    return `<div class="card"><h3>权重（分房 BR） <span class="sub">${esc(d.unit)}</span></h3>
      <div class="alert">该载具不在 <code>data/unit-catalog.json</code> 里，无法修改分房权重。</div></div>`;
  }
  const b=br.battleRatings||{};
  const brm=br.battleRatingsByMode||{};
  const inp=(id,f,val,ph)=>`<input id="${id}" data-br="${f}" value="${num(val)}" data-orig="${num(val)}" placeholder="${esc(ph)}">`;
  /* battleRatingsByMode：只渲染 catalog 里真实存在的键，每个子字段独立可改 */
  const bymRows=[];
  Object.keys(brm).forEach(mode=>{
    const m=brm[mode];
    if(!m||typeof m!=='object'||Array.isArray(m)) return;
    Object.keys(m).forEach(sub=>{
      const f=mode+'.'+sub, v=num(m[sub]);
      bymRows.push(`<div><label>${esc(BR_BYM_LABEL[f]||f)}</label>
        <input data-br-bym="${esc(f)}" value="${v}" data-orig="${v}"
          placeholder="${esc('留空 = 不修改')}" title="${esc('独立字段：只写你填的值，留空表示这一项不动；不会再被 battleRatings 覆盖。')}"></div>`);
    });
  });
  return `<div class="card"><h3>权重（分房 BR） <span class="sub">${esc(d.unit)}</span></h3>
    <div class="alert info">权重会同时写两份数据：data/unit-catalog.json（分房匹配 / 收益 / 研发）和 char.vromfs.bin 的 config/wpcost.blk → economicRank*（载具卡片 / 科技树显示），按 round(economicRank / 3 + 1, 1) 互相换算，只写其中一份会出现「右上角是新值、卡片还是旧值」。battleRating 与街机 arcade 是同一个 BR，改一个会自动同步另一个。catalog 改前自动备份到 work/_before-br-*；char 随右上角「保存并安装到游戏」装机生效。</div>
    <div style="margin-top:10px;font-weight:600;color:var(--acc)">${esc(brBaseTitle(d&&d.kind))}</div>
    <div class="kv">
      <div><label>等级 rank（整数）</label>${inp('br_rank','rank',br.rank,'如 4')}</div>
      <div><label>分房权重 battleRating</label>${inp('br_br','battleRating',br.battleRating,'如 7.0')}</div>
      <div><label>街机 arcade</label>${inp('br_arcade','arcade',b.arcade,'如 7.0')}</div>
      <div><label>历史 realistic</label>${inp('br_realistic','realistic',b.realistic,'如 6.7')}</div>
      <div><label>全真 simulator</label>${inp('br_simulator','simulator',b.simulator,'如 6.7')}</div>
    </div>
    ${bymRows.length?`<div style="margin-top:10px;font-weight:600;color:var(--acc)">陆地 / 舰队权重（battleRatingsByMode）</div>
    <div class="kv">${bymRows.join('')}</div>`:''}
    <div class="hint">陆历 / 陆战全真 / 海战权重和上面的 battleRatings 互相独立：只写填了的字段，留空表示这一项不改，不会再随 battleRatings 自动同步。</div>
  </div>`;
}
function renderBR(){
  const d=A;
  $('#tabbox').innerHTML=brHtml(d);
  const markChanged=inp=>inp.classList.toggle('changed',inp.value!==inp.dataset.orig);
  $$('#tabbox input').forEach(inp=>inp.addEventListener('input',()=>markChanged(inp)));
  /* battleRating 与 arcade 在游戏里是同一个 BR（全库 3490 台 0 例外相等），
     分别被「分房」和「卡片显示」读取 → 界面里改一个就同步另一个，别让用户填出自相矛盾的值
     （后端 _write_catalog_br 也会强制统一，这里只是让界面先一致）。 */
  const brEl=$('#br_br'), acEl=$('#br_arcade');
  if(brEl&&acEl){
    brEl.addEventListener('input',()=>{ acEl.value=brEl.value; markChanged(acEl); });
    acEl.addEventListener('input',()=>{ brEl.value=acEl.value; markChanged(brEl); });
  }
}

/* ==================================================================== 电子模块页（勾选子模块 + 设备块注入） */
function electronicsHtml(d){
  if(!d || d.error) return `<div class="alert">${esc((d&&d.error)||'读取失败')}</div>`;
  const groups=(d.groups||[]).map(g=>{
    const rows=g.items.map(it=>`
      <label class="ee-item" title="${esc(it.tooltip)}">
        <input type="checkbox" data-ee="${esc(it.key)}" ${it.equipped?'checked':''}>
        <span class="ee-label">${esc(it.label)}</span>
        <span class="ee-key">${esc(it.key)}</span>
      </label>`).join('');
    return `<div class="card"><h3>${esc(g.category)} <span class="sub">${g.items.length} 项</span></h3>
      <div class="ee-grid">${rows}</div></div>`;
  }).join('');
  return `<div class="card"><h3>${esc(d.name)} <span class="sub">${esc(d.unit)}</span></h3>
    <div class="alert info">来源 <code>char/config/wpcost.blk → units/${esc(d.unit)}/modifications</code>。
      勾选 = 给该载具加该改装件条目（深拷贝真实条目、经济字段清零成免费开关，立即进内存）；取消 = 删除该键。
      效果定义在 <code>config/modifications.blk</code>（全局、已存在）。改完点右上角「保存并安装到游戏」一次性落盘。</div>
    <div class="alert warn">${esc(d.note||'')}</div>
    ${groups||'<div class="hint">该类型载具没有可勾选的电子设备。</div>'}
  </div>`;
}
async function restoreSensors(){
  if(!curUnit){ toast('先选载具',8000); return; }
  if(!confirm(I18N.t('ui.text.10955')+'?\n'+curUnit)) return;
  const r=await api('/api/save',{method:'POST',body:{changes:[{kind:'sensors_restore',unit:curUnit}]}});
  const it=(r&&r.results&&r.results[0])||{};
  if(it.ok){ toast(I18N.t('ui.text.10956',{t1:(it.changed||[]).join('，')}),9000); renderElectronics(); }
  else toast(I18N.t('ui.text.10957',{t1:esc(it.error||'未知错误')}),10000,true);
}
function devicesHtml(d){
  if(!d || d.error) return `<div class="alert">${esc((d&&d.error)||'读取失败')}</div>`;
  const groups=(d.groups||[]).map(g=>{
    const rows=g.items.map(it=>{
      const genSel = it.gens ? `
        <select class="ee-gen" data-dvgen="${esc(it.key)}" title="热成像分代（分辨率/噪声）">
          ${it.gens.map(gn=>{
            const v=`${gn.w}x${gn.h}`;
            const sel=(it.cur && it.cur.w===gn.w && it.cur.h===gn.h)?' selected':'';
            return `<option value="${v}" data-noise="${gn.noise}"${sel}>${esc(gn.label)}</option>`;
          }).join('')}
        </select>` : '';
      // 雷达：参数不在载具 blk，而在引用的 gamedata/sensors/<雷达>.blk（全局共享）
      const radarPar = (it.fields && it.fields.length) ? `
        <div class="ee-radar-fields">
          <div class="hint" style="margin:2px 0 6px">雷达参数来自 <code>${esc(it.fields[0].sensor||'')}.blk</code>（<b>全局共享</b>：所有用这台雷达的载具一起变）。改完点下面「写入雷达参数」。</div>
          <div class="kv">
            ${it.fields.map(f=>`<div><label>${esc(f.label)}</label>
              <input data-rf="${esc(f.id)}" data-kind="${esc(f.kind)}" data-link="radar|${esc(f.id)}" value="${num(f.value)}" data-orig="${num(f.value)}" placeholder="${esc(f.id)}"></div>`).join('')}
          </div>
          <div style="margin:6px 0 2px"><button type="button" class="sm primary" data-rf-apply="1">写入雷达参数</button>
            <span class="hint" style="margin-left:6px">写的是传感器文件本身（不进 aces 载具 blk）；保存并安装后生效。</span></div>
        </div>` : '';
      // P1-4：区分「本工具注入」和「原厂」；原厂设备取消勾选不会删原厂数据，可恢复原厂
      const srcTag = it.source==='native'
        ? '<span class="sub" title="原厂配置：取消勾选不会删除原厂数据；本工具改动过的才有台账">原厂</span>' : '';
      const restoreBtn = it.canRestore
        ? `<button type="button" class="sm ghost" data-dvrestore="${esc(it.key)}" title="用注入前的快照把这块数据整块写回（恢复原厂）">恢复原厂</button>` : '';
      return `<label class="ee-item" title="${esc(it.tooltip)}">
        <input type="checkbox" data-dv="${esc(it.key)}" ${it.equipped?'checked':''}>
        <span class="ee-label">${esc(it.label)}</span>${srcTag}
        <span class="ee-detail">${esc(it.detail||'')}</span>
        ${genSel}${restoreBtn}
      </label>${radarPar}`;
    }).join('');
    return `<div class="card"><h3>${esc(g.category)}</h3><div class="ee-grid">${rows}</div></div>`;
  }).join('');
  return `<div class="card"><h3>设备块注入 <span class="sub">直接改 ${esc(d.unit)} 的 blk，绕过改装件解锁</span>
    <span class="sp"></span><button type="button" class="sm ghost" onclick="restoreSensors()" title="${esc(I18N.t('ui.text.10955'))}">${esc(I18N.t('ui.text.10955'))}</button></h3>
    <div class="alert warn">${esc(d.note||'')}</div>
    ${groups||'<div class="hint">该类型载具没有可注入的设备块。</div>'}
  </div>`;
}
/* ==================================================================== 雷达参数面板（航电页专用）
   改的是 gamedata/sensors/<雷达>.blk 本身（全局共享，所有用这台雷达的载具一起变）。
   字段可达 300+ 项 → 折叠 + 关键字过滤（纯前端按字段 id 匹配），逐项输入框 + 一键批量写入。
   写入走 kind='radar_field'（后端 DEV.set_radar_field 按叶子原类型写）。 */
let RADAR_MODE = localStorage.getItem('wt_radar_mode') || 'detail';
const RADAR_SIMPLE_PRESETS = {
  safe:   {searchRange:0.85, scanPeriod:1.15, sector:0.9, displayRange:0.85, targets:''},
  normal: {searchRange:1.0,  scanPeriod:1.0,  sector:1.0, displayRange:1.0,  targets:''},
 激进:   {searchRange:1.6,  scanPeriod:0.7,  sector:1.3, displayRange:1.6,  targets:''}
};
function radarSimpleHtml(radar){
  const rel=String(radar.blk||'').replace(/^gamedata\//,'');
  const sim=RADAR_MODE==='simple';
  return `<div data-rs-wrap style="grid-column:1/-1">
    <div style="display:flex;gap:8px;align-items:center;margin:4px 0 8px">
      <b>${esc(I18N.t('ui.text.10900'))}</b>
      <button type="button" class="sm ${sim?'':'primary'}" data-rs-mode="detail">${esc(I18N.t('ui.text.10901'))}</button>
      <button type="button" class="sm ${sim?'primary':''}" data-rs-mode="simple">${esc(I18N.t('ui.text.10902'))}</button>
      <span class="hint">${esc(I18N.t('ui.text.10914'))} <code>${esc(rel)}</code></span>
    </div>
    <div data-rs-simple style="display:${sim?'':'none'}">
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:8px;margin:4px 0 8px">
        <div><label>${esc(I18N.t('ui.text.10903'))}</label><input type="number" step="0.05" min="0.2" max="5" value="1" data-rs="searchRange" style="width:100%"></div>
        <div><label>${esc(I18N.t('ui.text.10904'))}</label><input type="number" step="0.05" min="0.2" max="5" value="1" data-rs="scanPeriod" style="width:100%"></div>
        <div><label>${esc(I18N.t('ui.text.10905'))}</label><input type="number" step="0.05" min="0.3" max="3" value="1" data-rs="sector" style="width:100%"></div>
        <div><label>${esc(I18N.t('ui.text.10906'))}</label><input type="number" step="0.05" min="0.2" max="5" value="1" data-rs="displayRange" style="width:100%"></div>
        <div><label>${esc(I18N.t('ui.text.10907'))}</label><input type="number" step="1" min="1" max="64" value="" placeholder="原值" data-rs="targets" style="width:100%"></div>
      </div>
      <div style="display:flex;gap:6px;flex-wrap:wrap;margin:4px 0">
        <button type="button" class="sm" data-rs-preset="safe">${esc(I18N.t('ui.text.10911'))}</button>
        <button type="button" class="sm" data-rs-preset="normal">${esc(I18N.t('ui.text.10912'))}</button>
        <button type="button" class="sm" data-rs-preset="激进">${esc(I18N.t('ui.text.10913'))}</button>
        <button type="button" class="sm primary" data-rs-apply="1">${esc(I18N.t('ui.text.10909'))}</button>
        <button type="button" class="sm ghost" data-rs-reset="1">${esc(I18N.t('ui.text.10910'))}</button>
      </div>
      <div class="hint" data-rs-preview>${esc(I18N.t('ui.text.10908'))}</div>
      <table><thead><tr><th>${esc(I18N.t('ui.text.10908'))}</th><th>old</th><th>new</th><th>clamp</th></tr></thead>
        <tbody data-rs-rows></tbody></table>
    </div>`;
}
function bindRadarSimple(box){
  const wrap=box&&box.querySelector('[data-rs-wrap]');
  if(!wrap || wrap.dataset.rsBound) return;
  wrap.dataset.rsBound='1';
  const $r=sel=>wrap.querySelector(sel);
  const modeBtns=[...wrap.querySelectorAll('[data-rs-mode]')];
  const simBox=$r('[data-rs-simple]');
  const applyMode=()=>{
    const sim=RADAR_MODE==='simple';
    modeBtns.forEach(b=>b.classList.toggle('primary', (b.dataset.rsMode==='simple')===sim));
    if(simBox) simBox.style.display=sim?'':'none';
    const det=box.querySelector('details[data-avrf]');
    if(det) det.style.display=sim?'none':'';
  };
  modeBtns.forEach(b=>b.onclick=()=>{ RADAR_MODE=b.dataset.rsMode; localStorage.setItem('wt_radar_mode',RADAR_MODE); applyMode(); if(RADAR_MODE==='simple') preview(); });
  const read=()=>{
    const o={};
    wrap.querySelectorAll('input[data-rs]').forEach(inp=>{ o[inp.dataset.rs]=String(inp.value||'').trim(); });
    return o;
  };
  let tmr=null;
  const preview=async()=>{
    const p=read(); const q=new URLSearchParams();
    Object.entries(p).forEach(([k,v])=>{ if(v!=='') q.set(k,v); });
    try{
      const j=await api('/api/radar-simple/'+encodeURIComponent(curUnit)+'?'+q.toString());
      const rows=(j.wrote||[]).slice(0,80).map(x=>`<tr><td class="mono">${esc(x.field)}</td><td>${esc(String(x.old))}</td><td>${esc(String(x.new))}</td><td>${x.clamped?'✔':''}</td></tr>`).join('');
      const rb=wrap.querySelector('[data-rs-rows]'); if(rb) rb.innerHTML=rows;
      const pv=wrap.querySelector('[data-rs-preview]');
      if(pv) pv.textContent=I18N.t('ui.text.10908')+' · '+(j.counts?j.counts.wrote:0)+' · '+(j.sensor||'');
    }catch(e){
      const pv=wrap.querySelector('[data-rs-preview]'); if(pv) pv.textContent=String(e.message||e);
    }
  };
  wrap.addEventListener('input',ev=>{
    if(ev.target&&ev.target.matches&&ev.target.matches('input[data-rs]')){ clearTimeout(tmr); tmr=setTimeout(preview,260); }
  });
  wrap.addEventListener('click',async ev=>{
    const t=ev.target; if(!t||!t.closest) return;
    const pb=t.closest('[data-rs-preset]');
    if(pb){ const p=RADAR_SIMPLE_PRESETS[pb.dataset.rsPreset]; if(p){
      wrap.querySelectorAll('input[data-rs]').forEach(inp=>{ const v=p[inp.dataset.rs]; if(v!==undefined) inp.value=v; });
      preview(); } return; }
    if(t.closest('[data-rs-reset]')){
      wrap.querySelectorAll('input[data-rs]').forEach(inp=>{ inp.value=''; }); preview(); return; }
    const ab=t.closest('[data-rs-apply]');
    if(!ab) return;
    ab.disabled=true;
    try{
      const p=read(); const params={};
      Object.entries(p).forEach(([k,v])=>{ if(v!=='') params[k]=v; });
      const j=await api('/api/save',{method:'POST',body:{changes:[{kind:'radar_simple',unit:curUnit,params}]}});
      if(j&&j.ok){ const n=((j.results&&j.results[0]&&j.results[0].counts&&j.results[0].counts.wrote)||0);
        toast(I18N.t('ui.text.10909')+' ✓ '+n); appliedChanges++; updateDirtyBadge(); await flushPendingEdits(); }
      else toast((j&&j.error)||'失败');
    }catch(e){ toast(String(e.message||e)); }
    ab.disabled=false;
  });
  applyMode();
  if(RADAR_MODE==='simple') preview();
}

function radarFieldsPanelHtml(radar){
  if(!radar || !radar.fields || !radar.fields.length) return '';
  const fs=radar.fields;
  const relBlk=String(radar.blk||('gamedata/sensors/'+(radar.stem||'')+'.blk')).replace(/^gamedata\//,'');
  const L=(window.I18N&&I18N.lang)||'zh';
  /* 字段名 → 友好标签：后端 devices.py 的 RADAR_FIELD_L10N 给五语，缺的回退原始 key。
     显示「中文标签（主）+ 原始路径（副）」，两个都能被搜索命中。 */
  const l10n=f=>(f.labels&&f.labels[L])||f.label||f.id;
  const grpLabel=f=>((f.groupLabels&&f.groupLabels[L])||f.groupLabel||f.group||'top');
  const ORDER=['top','transivers','signals','scanPatterns','fsms'];
  const groups=new Map();
  fs.forEach(f=>{ const g=f.group||'top'; if(!groups.has(g)) groups.set(g,[]); groups.get(g).push(f); });
  const gkeys=[...groups.keys()].sort((a,b)=>{
    const ia=ORDER.indexOf(a), ib=ORDER.indexOf(b);
    return (ia<0?99+''.length+ORDER.length:ia)-(ib<0?99:ib) || String(a).localeCompare(String(b));
  });
  const known=fs.filter(f=>f.labelKnown).length;
  const dl=fs.filter(f=>f.curated).length;
  const item=f=>`<div data-avrf-item data-id="${esc(f.id)}" data-label="${esc(l10n(f))}" data-group="${esc(f.group||'top')}"${f.curated?' data-curated="'+esc(f.curated)+'"':''}>
        <label title="${esc(f.id)}"><span class="rf-lbl">${esc(l10n(f))}</span>${f.curated?' <span class="tag ok">'+esc(I18N.t('ui.text.9970'))+'</span>':''}
          <code class="rf-raw">${esc(f.id)}</code></label>
        <input data-rf="${esc(f.id)}" data-kind="${esc(f.kind)}" value="${num(f.value)}" data-orig="${num(f.value)}" placeholder="${esc(f.id)}" inputmode="decimal"></div>`;
  return `<div data-rs-host style="grid-column:1/-1">${radarSimpleHtml(radar||{})}</div>` +
  `<details class="fold" style="grid-column:1/-1" data-avrf>
    <summary>${esc(I18N.t('ui.text.9966'))}（${fs.length}）</summary>
    <div class="alert warn" style="margin:6px 0 8px">${esc(I18N.t('ui.text.9967',{t1:relBlk}))}</div>
    <div class="alert info" style="margin:0 0 8px">${esc(I18N.t('ui.text.9968',{t1:(radar.categoryCn||radar.category||'—'),t2:groups.size,t3:known,t4:dl}))}</div>
    <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin:2px 0 8px">
      <input type="search" data-avrf-search placeholder="${esc(I18N.t('ui.text.9969'))}" autocomplete="off" style="max-width:340px;flex:1 1 220px">
      <label class="hint" style="display:flex;gap:4px;align-items:center"><input type="checkbox" data-avrf-onlydl> ${esc(I18N.t('ui.text.9971'))}（${dl}）</label>
      <span class="hint" data-avrf-count>${fs.length} / ${fs.length}</span>
    </div>
    <div class="kv" data-avrf-list>
      ${gkeys.map(g=>`<div class="rf-grp" data-avrf-grp="${esc(g)}" style="grid-column:1/-1;margin:8px 0 2px;font-weight:600;color:var(--acc);border-bottom:1px solid var(--line,#2a3550)">${esc(grpLabel(groups.get(g)[0]))} <span class="hint">${groups.get(g).length}</span></div>
        ${groups.get(g).map(item).join('')}`).join('')}
      <div class="hint" data-avrf-empty style="display:none;grid-column:1/-1">${esc(I18N.t('ui.text.9972'))}</div>
    </div>
    <div style="margin:8px 0 2px"><button type="button" class="sm primary" data-avrf-apply="1">${esc(I18N.t('ui.text.9973'))}</button>
      <span class="hint" style="margin-left:6px">${esc(I18N.t('ui.text.9974'))}</span></div>
  </details>`;
}
/* 委托绑定：搜索框 input / 只看数据链 / 写入按钮 各绑 1 次（容器随 innerHTML 重建，天然不重复） */
function bindRadarFieldsPanel(box){
  if(!box || box.dataset.avrfBound) return;
  box.dataset.avrfBound='1';
  bindRadarSimple(box);
  const countEl=box.querySelector('[data-avrf-count]');
  const emptyEl=box.querySelector('[data-avrf-empty]');
  const items=[...box.querySelectorAll('[data-avrf-item]')];
  const total=items.length;
  const applyFilter=()=>{
    const kw=String((box.querySelector('[data-avrf-search]')||{}).value||'').trim().toLowerCase();
    const onlyDl=!!(box.querySelector('[data-avrf-onlydl]')||{}).checked;
    const shownGrp=new Set();
    let shown=0;
    items.forEach(el=>{
      const hay=(String(el.dataset.id||'')+' '+String(el.dataset.label||'')).toLowerCase();
      const hit=(!kw||hay.includes(kw)) && (!onlyDl || el.dataset.curated==='datalink');
      el.style.display=hit?'':'none';
      if(hit){ shown++; shownGrp.add(el.dataset.group||'top'); }
    });
    // 分组标题：该组一项可见都没有就藏起来，避免一堆空标题
    box.querySelectorAll('[data-avrf-grp]').forEach(h=>{ h.style.display=shownGrp.has(h.dataset.avrfGrp)?'':'none'; });
    if(countEl) countEl.textContent=shown+' / '+total;
    if(emptyEl) emptyEl.style.display=shown?'none':'';
  };
  box.addEventListener('input',ev=>{
    const t=ev.target;
    if(t&&t.matches&&(t.matches('[data-avrf-search]')||t.matches('[data-avrf-onlydl]'))) applyFilter();
  });
  box.addEventListener('change',ev=>{
    const t=ev.target;
    if(t&&t.matches&&t.matches('[data-avrf-onlydl]')) applyFilter();
  });
  box.addEventListener('click',async ev=>{
    const btn=(ev.target&&ev.target.closest)?ev.target.closest('[data-avrf-apply]'):null;
    if(!btn) return;
    const changes=[], targets=[], badIds=[];
    box.querySelectorAll('input[data-rf]').forEach(inp=>{
      const raw=String(inp.value==null?'':inp.value).trim();
      if(raw==='') return;                                       // 空值跳过
      if(raw===String(inp.dataset.orig)) return;                 // 未改动跳过
      const n=Number(raw);
      if(!isFinite(n)){ badIds.push(inp.dataset.rf); return; }    // 非数字跳过
      changes.push({kind:'radar_field',unit:curUnit,field:inp.dataset.rf,value:n});
      targets.push(inp);
    });
    if(badIds.length) toast('这些项不是有效数字，已跳过：'+esc(badIds.slice(0,5).join('、'))+(badIds.length>5?(' 等 '+badIds.length+' 项'):''),7000,true);
    if(!changes.length){ toast('雷达参数没有改动'); return; }
    const label=btn.textContent;
    btn.disabled=true; btn.textContent='写入中…';
    let j=null;
    try{ j=await post('/api/save',{changes}); }
    catch(e){ j={ok:false,error:String((e&&e.message)||e)}; }
    btn.disabled=false; btn.textContent=label;
    if(j&&j.ok){
      const okN=((j.results||[]).filter(r=>r.ok)).length||changes.length;
      targets.forEach(inp=>{ inp.dataset.orig=inp.value.trim(); });  // 写成功后同步基准值，避免重复提交同一项
      appliedChanges+=okN; updateDirtyBadge();
      toast('已写入 '+okN+' 项雷达参数（记得点保存并安装到游戏）',5000);
    }else{
      const errs=(((j&&j.results)||[]).filter(r=>!r.ok)).map(r=>r.error).filter(Boolean);
      const msg=errs.length?errs.join('；'):String((j&&j.error)||'未知错误');
      toast('写入失败：'+esc(msg),8000,true);
    }
  });
}
/* 切换雷达型号后，重取数据只替换这一块面板（不整页重建，避免勾选/滚动丢失） */
async function refreshRadarFieldsPanel(){
  try{
    const d2=await api('/api/avionics/'+encodeURIComponent(curUnit));
    if(!d2||d2.error) return false;
    const want=radarFieldsPanelHtml(d2.radar);
    const old=document.querySelector('#tabbox details[data-avrf]');
    if(old) old.remove();
    if(want){
      const cb=document.querySelector('#tabbox input[data-av="radar"]');
      const lab=cb?cb.closest('label'):null;
      if(!lab) return false;
      lab.insertAdjacentHTML('afterend',want);
    }
    const box=document.querySelector('#tabbox details[data-avrf]');
    if(box) bindRadarFieldsPanel(box);
    return true;
  }catch(e){ return false; }
}
function avionicsHtml(d){
  if(!d || d.error) return `<div class="alert">${esc((d&&d.error)||'读取失败')}</div>`;
  const fc=d.fireControl||{};
  const radar=d.radar;
  const rwr=d.rwr||{};
  // 有雷达 → 只留同类（同类替换）；无雷达 → 全部可注入
  const radarSel=(d.radarCatalog||[]).map(g=>{
    const items=(g.items||[]).filter(it=>!radar||g.id===radar.category);
    if(!items.length) return '';
    const opts=items.map(it=>`<option value="${esc(it.stem)}"${radar&&radar.stem===it.stem?' selected':''}>${esc(it.name)}</option>`).join('');
    return `<optgroup label="${esc(g.cn)}">${opts}</optgroup>`;
  }).join('');
  const rwrSel=(d.rwrCatalog||[]).map(it=>`<option value="${esc(it.stem)}"${rwr.current&&rwr.current.stem===it.stem?' selected':''}>${esc(it.name)}</option>`).join('');
  const FC_CN={haveCCIPForGun:'CCIP 对地命中点',haveCCIPForRocket:'CCIP 火箭',
    haveCCIPForBombs:'CCIP 炸弹',haveCCRPForGun:'EEGS 对空自动提前量',
    haveCCRPForBombs:'CCRP 投放点',gyroSight:'陀螺瞄准具',laserDesignator:'激光指示'};
  const fcOn=Object.keys(fc.flags||{}).filter(k=>fc.flags[k]);
  const fcDetail=fc.equipped?('已开 '+fc.count+' 项：'+fcOn.map(k=>FC_CN[k]||k).join('、')):'未装';
  const radarDetail=radar?esc(radar.name+' · '+radar.categoryCn):'未装';
  const cmSel=(key)=>{const kits=(d.cmCatalog&&d.cmCatalog[key])||[];
    const cur=(d[key]&&d[key].kits&&d[key].kits[0])||'';
    return kits.map(k=>`<option value="${esc(k.stem)}"${cur===k.stem?' selected':''}>${esc(k.name||k.stem)}</option>`).join('');};
  const cmKitFieldHtml=(key)=>{
    const kits=(d.cmCatalog&&d.cmCatalog[key])||[];
    const stem=((d[key]&&d[key].kits&&d[key].kits[0])||(kits[0]&&kits[0].stem)||'');
    const kit=kits.find(k=>k.stem===stem)||kits[0];
    if(!kit) return '';
    const fields=kit.fields||[];
    if(!fields.length) return `<div class="hint" style="margin:4px 0">该 kit（<code>${esc(kit.stem)}</code>）没有本工具可编辑的标量参数。</div>`;
    const groups={};
    fields.forEach(f=>{(groups[f.group]=groups[f.group]||[]).push(f)});
    const rows=Object.keys(groups).map(g=>{
      const items=groups[g].map(f=>{
        const ctrl=f.kind==='bool'
          ? `<select data-cmf="${key}" data-cmk="${esc(kit.stem)}" data-cmid="${esc(f.id)}" data-orig="${f.value?1:0}">
               <option value="1" ${f.value?'selected':''}>开（true）</option>
               <option value="0" ${!f.value?'selected':''}>关（false）</option>
             </select>`
          : `<input data-cmf="${key}" data-cmk="${esc(kit.stem)}" data-cmid="${esc(f.id)}" value="${num(f.value)}" data-orig="${num(f.value)}">`;
        return `<div><label title="${esc(f.label)}（字段 ${esc(f.id)}）">${esc(f.label)}${f.unit?` <span class="hint">(${esc(f.unit)})</span>`:''}</label>${ctrl}</div>`;
      }).join('');
      return `<div class="cm-grp"><b>${esc(g)}</b><div class="kv">${items}</div></div>`;
    }).join('');
    return `<div class="hint" style="margin:4px 0">改的是<b>全局 kit 文件</b> <code>${esc(kit.stem)}.blk</code>（影响所有用该 kit 的载具）。逐项可改，缺字段的 kit 不显示对应输入框。</div>
      ${rows}
      <div style="margin:4px 0"><button class="sm primary" data-cmapply="${key}" data-cmk="${esc(kit.stem)}">写入 ${esc(key==='ecm'?'ECM':'IRCM')} kit 参数</button></div>`;
  };
  const cmSourceSuffix=(obj)=>{
    const detail=obj&&obj.detail;
    if(!detail||!detail.length) return '';
    const srcs=[...new Set(detail.map(it=>it.mod?(`${esc(it.mod)} 提供`):'基础块'))];
    return '（'+srcs.join('、')+'）';
  };
  const ecmDetail=(d.ecm&&d.ecm.equipped)
    ?('已装 '+esc((d.ecm.kits||[]).join('、'))+cmSourceSuffix(d.ecm)):'未装';
  const ircmDetail=(d.ircm&&d.ircm.equipped)
    ?('已装 '+esc((d.ircm.kits||[]).join('、'))+cmSourceSuffix(d.ircm)):'未装';
  const eot=d.eoTracker;
  const eotRow=eot?`<label class="ee-item" title="光电/自动跟踪器（ir_tracker/tv_tracker/auto_target_tracker 等，游戏里 type=radar，实为光电跟踪，不是雷达；单列显示，不进雷达下拉）">
      <span class="ee-label">光电 / 自动跟踪</span>
      <span class="ee-detail">${esc(eot.name||eot.stem)}</span>
    </label>`:'';
  const cmItems=d.kind==='human'?'':`
      <label class="ee-item" title="ECM 雷达电子干扰（顶层 counterMeasures + gamedata/counterMeasures/<kit>.blk，kit 顶层 type=ecm）。对雷达照射/锁定施加角度/距离/多普勒噪声干扰。">
        <input type="checkbox" data-av="ecm" ${d.ecm&&d.ecm.equipped?'checked':''}>
        <span class="ee-label">ECM 雷达电子干扰</span>
        <select data-avsel="ecm">${cmSel('ecm')}</select>
        <span class="ee-detail">${ecmDetail}</span>
      </label>
      <details class="fold" style="grid-column:1/-1" ${d.ecm&&d.ecm.equipped?'open':''}>
        <summary>ECM kit 参数（干扰程序 angle/distance/dopplerSpeed 噪声）</summary>
        ${cmKitFieldHtml('ecm')}
      </details>
      <label class="ee-item" title="IRCM 红外对抗（顶层 counterMeasures + gamedata/counterMeasures/<kit>.blk，kit 顶层 type=ircm）。发射红外干扰破坏红外制导导弹锁定。">
        <input type="checkbox" data-av="ircm" ${d.ircm&&d.ircm.equipped?'checked':''}>
        <span class="ee-label">IRCM 红外对抗</span>
        <select data-avsel="ircm">${cmSel('ircm')}</select>
        <span class="ee-detail">${ircmDetail}</span>
      </label>
      <details class="fold" style="grid-column:1/-1" ${d.ircm&&d.ircm.equipped?'open':''}>
        <summary>IRCM kit 参数（frequency/azimuth/覆盖扇区/欺骗频段）</summary>
        ${cmKitFieldHtml('ircm')}
      </details>`;
  // 雷达参数（316 项太长）：折叠 + 关键字过滤 + 逐项输入 + 一键写入（渲染/绑定见 radarFieldsPanelHtml）
  const radarFieldsHtml=radarFieldsPanelHtml(radar);
  return `<div class="card"><h3>航电注入 <span class="sub">直接改 ${esc(d.unit)} 的 blk（火控/RWR/雷达）</span></h3>
    <div class="alert warn">${esc(d.note||'')}</div>
    <div class="ee-grid">
      <label class="ee-item" title="顶层布尔：CCIP（对地连续计算命中点）、CCRP（连续计算投放点）、EEGS（传感器锁定后自动计算机炮提前量）、陀螺瞄准具、激光指示。需有可锁定的传感器，且游戏里要按「弹道计算机开关键」启用，否则设了也不显示。关掉=删除这些顶层布尔；再打开=把它们全部置 true。">
        <input type="checkbox" data-av="fire_control" ${fc.equipped?'checked':''}>
        <span class="ee-label">火控计算机（CCIP / CCRP / EEGS 机炮前置量）</span>
        <span class="ee-detail">${fcDetail}</span>
      </label>
      <label class="ee-item" title="雷达告警接收机（顶层 rwrIndicator + rwr sensor 条目）">
        <input type="checkbox" data-av="rwr" ${rwr.equipped?'checked':''}>
        <span class="ee-label">RWR 雷达告警</span>
        <select data-avsel="rwr">${rwrSel}</select>
        <span class="ee-detail">${rwr.current?esc(rwr.current.name):'未装'}</span>
      </label>
      <details class="fold" style="grid-column:1/-1" ${rwr.equipped?'open':''}>
        <summary>RWR 参数（雷达告警能力，改的是复制出来的 _user 传感器文件）</summary>
        <div class="hint" style="margin:6px 0 8px">RWR＝雷达告警接收机：被敌方雷达照射时提示你。下面四项决定「听多远、同时报几个、能听哪些频段、能不能判断已被锁定」。</div>
        <div class="kv">
          <div><label>接受距离（米）</label>
            <input data-rwrp="range" value="${rwr.current&&rwr.current.range!=null?num(rwr.current.range):70000}">
            <span class="hint">能听到雷达信号的最远距离。70000 = 70 km，越大越早收到告警。</span></div>
          <div><label>同时跟踪威胁数</label>
            <input data-rwrp="trackedTargetsMax" value="${rwr.current&&rwr.current.trackedTargetsMax!=null?num(rwr.current.trackedTargetsMax):12}">
            <span class="hint">屏幕上最多同时显示几个威胁目标。12 是常见值。</span></div>
          <div style="grid-column:1/-1"><label>可侦测频段</label>
            <span class="rwr-bands">${[2,3,4,5,6,7,8,9].map(i=>`<label class="rwr-band"><input type="checkbox" data-rwr-band="${i}" ${i>=4?'checked':''}> band${i}</label>`).join('')}</span>
            <span class="hint">频段＝雷达的工作波段。常用 C~J 段对应 band4~band9；只有老式低频雷达才需要 band2/3。</span></div>
          <div><label class="rwr-switch"><input type="checkbox" data-rwrp-bool="detectTracking" checked> 判定「已被锁定」</label>
            <span class="hint">能分辨对方只是搜索，还是已经锁定你。</span></div>
          <div><label class="rwr-switch"><input type="checkbox" data-rwrp-bool="friendFoeId" checked> 敌我识别</label>
            <span class="hint">区分告警来源是敌机还是友军。</span></div>
        </div>
      </details>
      <label class="ee-item" title="雷达（sensors 块 radar sensor + DamageParts radar_dm 部件）">
        <input type="checkbox" data-av="radar" ${radar?'checked':''}>
        <span class="ee-label">雷达${radar?'（同类替换）':''}</span>
        <select data-avsel="radar">${radarSel}</select>
        <span class="ee-detail">${radarDetail}</span>
      </label>
      <div class="hint" style="grid-column:1/-1;margin:-2px 0 4px 30px">${esc(I18N.t('ui.text.10918'))}</div>
      ${radarFieldsHtml}
      ${eotRow}
      ${cmItems}
    </div>
  </div>`;
}
/* ---- 最大挂载重量（机体 blk WeaponSlots/maxloadMass；游戏内「超重」校验用的就是它） ---- */
function loadoutLimitHtml(d){
  const L=(d&&d.loadoutLimits)||{};
  if(!L || !Object.keys(L).length) return '';
  const fld=(k,label)=> L[k]!=null
    ? `<div><label title="${esc(I18N.t('ui.text.10927'))}">${esc(label)} <span class="hint">(kg)</span></label>
        <input data-ll="${k}" value="${num(L[k])}" data-orig="${num(L[k])}"></div>` : '';
  return `<div class="card"><h3>${esc(I18N.t('ui.text.10926'))} <span class="sub">${esc('WeaponSlots/maxloadMass（机体 blk）')}</span>
    <span class="sp"></span><button class="sm primary" data-ll-apply>${esc(I18N.t('ui.text.10933'))}</button></h3>
    <div class="alert info">${esc(I18N.t('ui.text.10927'))}</div>
    <div class="kv">
      ${fld('maxloadMass', I18N.t('ui.text.10930'))}
      ${fld('maxloadMassLeftConsoles', I18N.t('ui.text.10931'))}
      ${fld('maxloadMassRightConsoles', I18N.t('ui.text.10932'))}
    </div>
    <div class="hint">当前上限：总 ${L.maxloadMass!=null?num(L.maxloadMass):'—'} kg
      ${L.maxloadMassLeftConsoles!=null?' · 左侧 '+num(L.maxloadMassLeftConsoles)+' kg':''}
      ${L.maxloadMassRightConsoles!=null?' · 右侧 '+num(L.maxloadMassRightConsoles)+' kg':''}</div></div>`;
}
function bindLoadoutLimit(){
  const btn=document.querySelector('#tabbox [data-ll-apply]');
  if(!btn) return;
  btn.onclick=async()=>{
    const ch={kind:'loadout_limit', unit:curUnit};
    let any=false;
    document.querySelectorAll('#tabbox input[data-ll]').forEach(inp=>{
      if(inp.value.trim()==='' || inp.value===inp.dataset.orig) return;
      ch[inp.dataset.ll]=inp.value; any=true;
    });
    if(!any){ toast(I18N.t('ui.text.10935')); return; }
    btn.disabled=true;
    try{
      const j=await post('/api/save',{changes:[ch]});
      if(j && j.ok){
        bumpDirtyNow();
        toast(I18N.t('ui.text.10934',{t1:(j.results&&j.results[0]&&j.results[0].wrote||[]).join(' · ')}));
        document.querySelectorAll('#tabbox input[data-ll]').forEach(inp=>{
          if(inp.value.trim()!=='') inp.dataset.orig=inp.value;
        });
      }else{
        const bad=((j&&j.results)||[]).filter(r=>!r.ok).map(r=>r.error).join('；');
        toast('写入失败：'+esc((j&&j.error)||bad||'未知错误'),8000);
      }
    }finally{ btn.disabled=false; }
  };
}
/* ==================================================================== APS 主动防御系统（坦克） */
function apsHtml(d){
  if(!d || d.error) return '';
  const a=d.aps||{};
  const donors=(d.donors||[]).map(dn=>`<option value="${esc(dn.id)}" title="母体 ${esc(dn.donor)}">${esc(dn.cn)}</option>`).join('');
  const topFld=(k,label,unit)=> a[k]!==undefined&&a[k]!==null
    ?`<div><label>${esc(label)}${unit?` <span class="hint">(${unit})</span>`:''}</label>
       <input data-aps-f="${k}" value="${num(a[k])}" data-orig="${num(a[k])}"></div>`:'';
  /* 向量字段（Float2）：拦截弹速上下限 / 垂直视场 / 水平视场。
     blk 里是 [min, max]，W.set_aps 已支持按 [min,max] 写回。 */
  const vecFld=(k,label,unit)=> Array.isArray(a[k])&&a[k].length>=2
    ?`<div><label>${esc(label)}${unit?` <span class="hint">(${unit})</span>`:''}</label>
       <span class="aps-vec"><input type="number" step="1" data-aps-vec="${k}" data-aps-idx="0"
          value="${num(a[k][0])}" data-orig="${num(a[k][0])}" title="${esc(label)} 下限">~
        <input type="number" step="1" data-aps-vec="${k}" data-aps-idx="1"
          value="${num(a[k][1])}" data-orig="${num(a[k][1])}" title="${esc(label)} 上限"></span></div>`:'';
  const mods=(a.modules||[]).map(m=>`
    <div class="belt aps-mod" data-aps-mod="${esc(m.name)}">
      <div class="bh"><span class="id">${esc(m.name)}</span>
        ${m.dmPart?`<span class="tag" title="DamageParts 传感器部件">${esc(m.dmPart)}</span>`:''}
        ${m.launcherDmPart?`<span class="tag" title="DamageParts 发射器部件">${esc(m.launcherDmPart)}</span>`:''}</div>
      <div class="kv">
        <div><label>拦截弹数 shotCount</label><input data-aps-mf="shotCount" value="${num(m.shotCount)}" data-orig="${num(m.shotCount)}"></div>
        <div><label>拦截距离 distance (m)</label><input data-aps-mf="distance" value="${num(m.distance)}" data-orig="${num(m.distance)}"></div>
        <div><label>探测距离 sensorDistance (m)</label><input data-aps-mf="sensorDistance" value="${num(m.sensorDistance)}" data-orig="${num(m.sensorDistance)}"></div>
        <div><label>起爆距离 blastDistance (m)</label><input data-aps-mf="blastDistance" value="${num(m.blastDistance)}" data-orig="${num(m.blastDistance)}"></div>
        <div><label>反应时间 reactionTime (s)</label><input data-aps-mf="reactionTime" value="${num(m.reactionTime)}" data-orig="${num(m.reactionTime)}"></div>
        <div><label>再装填 reloadTime (s)</label><input data-aps-mf="reloadTime" value="${num(m.reloadTime)}" data-orig="${num(m.reloadTime)}"></div>
        ${m.explosiveMass!=null?`<div><label>拦截弹装药 explosiveMass (kg)</label><input value="${num(m.explosiveMass)}" disabled title="只读：拦截弹装药在 module/ammo/explosiveMass（本入口暂不改，避免破坏整套 ammo 块）"></div>`:''}
      </div>
    </div>`).join('');
  return `<div class="card"><h3>主动防御系统 APS <span class="sub">坦克 blk 顶层 ActiveProtectionSystem</span>
    <span class="sp"></span>${a.present?`<span class="tag ok">${esc(a.model||'已装')}</span>`:'<span class="tag">未装</span>'}</h3>
    <div class="alert warn">${esc(d.note||'')}</div>
    <div class="ee-grid">
      <label class="ee-item" title="勾选 = 从母体深拷贝整套 ActiveProtectionSystem + DamageParts 的 aps_shields/sensors/launchers；取消 = 删除整套">
        <input type="checkbox" data-aps ${a.present?'checked':''}>
        <span class="ee-label">启用 APS（从母体复制）</span>
        <select data-aps-donor>${donors}</select>
      </label>
    </div>
    ${a.present?`<div class="kv" style="margin:6px 0">
      ${topFld('reactionTime','反应时间 reactionTime','s')}
      ${topFld('reloadTime','再装填 reloadTime','s')}
      ${topFld('rearmTime','整备 rearmTime','s')}
      ${topFld('shotCount','总拦截弹 shotCount')}
      ${vecFld('targetSpeed', I18N.t('ui.text.10915'), 'm/s')}
      ${vecFld('verAngles',    I18N.t('ui.text.10916'), '°')}
      ${vecFld('horAngles',    I18N.t('ui.text.10917'), '°')}
    </div>
    <div style="margin:6px 0"><button class="sm primary" data-aps-apply>写入以上 APS 参数</button>
      <span class="hint" style="margin-left:6px">改的是顶层标量 / 向量（拦截弹速范围、视场角）与各 module 的标量叶子（拦截弹数/距离/时间），不新增块。
      提示：拦截弹速范围是「能拦截的目标速度」，不是拦截弹自身速度。</span></div>
    ${mods}`:''}
  </div>`;
}
/* 只刷新单个开关行（复选框 + 详情文字），**绝不重建整个列表**。
   重建会：① 滚动条跳回顶部 ② 用服务端回读重填复选框（回读不全 → 勾消失 → 再点又注入一次）。
   返回 false 表示拿不到该行数据（调用方可保留现状）。 */
async function refreshElectronicsRow(scope, key){
  try{
    let it=null;
    if(scope==='dv'){
      const d2=await api('/api/devices/'+encodeURIComponent(curUnit));
      const groups=(d2&&d2.groups)||[];
      for(const g of groups){ const hit=(g.items||[]).find(x=>x.key===key); if(hit){ it=hit; break; } }
    }else if(scope==='ee'){
      const d2=await api('/api/electronics/'+encodeURIComponent(curUnit));
      const groups=(d2&&d2.groups)||[];
      for(const g of groups){ const hit=(g.items||[]).find(x=>x.key===key); if(hit){ it=hit; break; } }
    }else if(scope==='av'){
      const d2=await api('/api/avionics/'+encodeURIComponent(curUnit));
      if(!d2||d2.error) return false;
      if(key==='fire_control'){
        const fc=d2.fireControl||{};
        it={equipped:!!fc.equipped, detail: fc.equipped?('已开 '+(fc.count||0)+' 项'):'未装'};
      }else if(key==='radar'){
        it={equipped:!!d2.radar, detail: d2.radar?('已装 '+esc(d2.radar.name||d2.radar.stem||'')):'未装'};
      }else if(key==='rwr'){
        const r=d2.rwr||{};
        it={equipped:!!r.equipped, detail: (r.current&&r.current.name)?('已装 '+esc(r.current.name)):'未装'};
      }else{
        const x=d2[key]||{};
        it={equipped:!!x.equipped};
      }
    }
    if(!it) return false;
    const attr=(scope==='dv')?'dv':'av';
    const sel=(scope==='ee')?'ee':attr;
    const cb=document.querySelector(`#tabbox input[data-${sel}="${cssq(key)}"]`);
    if(!cb) return false;
    cb.checked=!!it.equipped;
    const row=cb.closest('label')||cb.parentElement;
    const det=row?row.querySelector('.ee-detail'):null;
    if(det&&it.detail!=null) det.textContent=it.detail;
    return true;
  }catch(e){ return false; }   // 刷新失败不影响已写入的结果
}
/* 开关类改动成功后的统一收尾：按钮立即亮（乐观 +1）→ 350ms 后用服务端逐字段真值校准 */
function bumpDirtyNow(){
  appliedChanges++;
  updateDirtyBadge();
  scheduleDirtySync();
}
async function renderElectronics(){
  $('#tabbox').innerHTML='<div class="hint">读取电子设备中…</div>';
  const airKind=['air','helicopter'].includes(currentKind());
  const avKind=['air','helicopter','human'].includes(currentKind());
  const tankKind=['tank'].includes(currentKind());
  const [d, dv, av, ap] = await Promise.all([
    api('/api/electronics/'+encodeURIComponent(curUnit)),
    api('/api/devices/'+encodeURIComponent(curUnit)),
    avKind?api('/api/avionics/'+encodeURIComponent(curUnit)):Promise.resolve(null),
    tankKind?api('/api/aps/'+encodeURIComponent(curUnit)):Promise.resolve(null)
  ]);
  if((!d||d.error) && (!dv||dv.error) && (!av||av.error) && (!ap||ap.error)){
    $('#tabbox').innerHTML='<div class="alert">'+esc((d&&d.error)||(dv&&dv.error)||(av&&av.error)||(ap&&ap.error)||'读取失败')+'</div>'; return;
  }
  // 每个区块单独兜底：某一区块数据异常（例如关掉设备后引用为空）时只降级这一块，
  // 不能让整页渲染中断——否则玩家看到的就是"打不开"。
  const safe=(fn,arg,label)=>{ try{ return fn(arg); }catch(e){
    return `<div class="alert">${esc(label)}渲染失败：${esc(String((e&&e.message)||e))}（其它区块不受影响，可继续使用）</div>`; } };
  $('#tabbox').innerHTML=safe(electronicsHtml,d,'电子设备')+safe(devicesHtml,dv,'设备块')+
    (avKind?safe(avionicsHtml,av,'航电'):'')+(tankKind?safe(apsHtml,ap,'APS'):'');

  // —— wpcost 改装件开关（原有）——
  $$('#tabbox input[data-ee]').forEach(cb=>{
    cb.addEventListener('change',async()=>{
      const on=cb.checked, key=cb.dataset.ee;
      const j=await post('/api/save',{changes:[{kind:'electronics',unit:curUnit,key,on}]});
      if(j.ok){
        bumpDirtyNow();                       // 按钮立刻亮 + 稍后按服务端真值校准
        toast((on?'已加装 ':'已卸下 ')+key);
        await refreshElectronicsRow('ee', key);   // 只刷这一行，不整页重渲染
      }else{
        const bad=(j.results||[]).filter(r=>!r.ok);
        toast('写入失败：'+bad.map(b=>esc(b.error)).join('；'),7000);
        cb.checked=!on;
      }
      updateDirtyBadge();

  // —— 设备块注入（直接改 blk）——
    });
  });
  const dvParams=key=>{
    if(key!=='thermal') return null;
    const sel=document.querySelector(`select[data-dvgen="${cssq(key)}"]`);
    if(!sel) return null;
    const [w,h]=String(sel.value).split('x');
    return {gen:{w:parseInt(w,10),h:parseInt(h,10),noise:parseFloat(sel.selectedOptions[0].dataset.noise||'0.04')}};
  };
  // 「恢复原厂」：用台账快照整块写回（P1-4）
  $$('#tabbox [data-dvrestore]').forEach(btn=>{
    btn.addEventListener('click',async()=>{
      const key=btn.dataset.dvrestore;
      if(!confirm('用注入前的快照把「'+key+'」整块恢复成原厂数据？\n（本工具对这块的其它改动会一并还原）')) return;
      btn.disabled=true;
      const j=await post('/api/save',{changes:[{kind:'device_restore',unit:curUnit,key}]});
      btn.disabled=false;
      if(j.ok){ bumpDirtyNow(); toast('已恢复原厂：'+key); await refreshElectronicsRow('dv', key); }
      else { toast('恢复失败：'+esc(((j.results||[])[0]||{}).error||''),8000,true); }
    });
  });
  $$('#tabbox input[data-dv]').forEach(cb=>{
    cb.addEventListener('change',async()=>{
      const on=cb.checked, key=cb.dataset.dv;
      const j=await post('/api/save',{changes:[{kind:'devices',unit:curUnit,key,on,params:on?dvParams(key):null}]});
      if(j.ok){
        bumpDirtyNow();
        toast((on?'已注入 ':'已删除 ')+key+' 块');
        // 只刷这一行：整页重建会跳回顶部、还会把勾选冲掉（玩家实测：「勾一下自动拉上去，勾也没了」）
        await refreshElectronicsRow('dv', key);
      }else{
        const bad=(j.results||[]).filter(r=>!r.ok);
        toast('写入失败：'+bad.map(b=>esc(b.error)).join('；'),7000);
        cb.checked=!on;
      }
      updateDirtyBadge();
    });
  });
  $$('#tabbox select[data-dvgen]').forEach(sel=>{
    sel.addEventListener('change',async()=>{
      const key=sel.dataset.dvgen;
      const cb=document.querySelector(`input[data-dv="${cssq(key)}"]`);
      if(!cb || !cb.checked){ toast('已选热成像分代，勾选后生效'); return; }
      const j=await post('/api/save',{changes:[{kind:'devices',unit:curUnit,key,on:true,params:dvParams(key)}]});
      if(j.ok){ bumpDirtyNow(); toast('热成像分代已更新'); await refreshElectronicsRow('dv', key); }
      else{ const bad=(j.results||[]).filter(r=>!r.ok); toast('更新失败：'+bad.map(b=>esc(b.error)).join('；'),6000); }
      updateDirtyBadge();

  // —— 航电注入（火控计算机 / RWR / 雷达）——
    });
  });
  /* 需要先在下拉里选"型号"的航电（火控计算机是纯开关，没有型号下拉，不要放进这里） */
  const AV_NEED_MODEL={radar:'雷达型号', rwr:'RWR 型号', ecm:'ECM kit', ircm:'IRCM kit'};
  const avParams=key=>{
    // 火控计算机 = 一组顶层 CCIP/CCRP/EEGS 布尔，没有"型号"下拉：开关即用，params 传空对象。
    // 旧代码对没有下拉的 key 一律返回 null → 勾选火控时被「未选型号」挡住；更糟的是关掉之后
    // 复选框回弹、"关了再也开不回来"（玩家实测：su-30SM2 关火控 → 显示未选型号）。
    if(key==='fire_control') return {};
    const sel=document.querySelector(`select[data-avsel="${cssq(key)}"]`);
    if(!sel || !sel.value) return null;
    if(key==='ecm'||key==='ircm') return {kit:sel.value};
    const p={stem:sel.value};
    if(key==='rwr'){
      const range=document.querySelector('input[data-rwrp="range"]');
      const max=document.querySelector('input[data-rwrp="trackedTargetsMax"]');
      if(range && range.value.trim()!=='') p.range=parseFloat(range.value);
      if(max && max.value.trim()!=='') p.trackedTargetsMax=parseInt(max.value,10);
      const bands=[...document.querySelectorAll('input[data-rwr-band]:checked')]
        .map(b=>parseInt(b.dataset.rwrBand,10));
      if(bands.length) p.band=bands;
      document.querySelectorAll('input[data-rwrp-bool]').forEach(b=>{
        p[b.dataset.rwrpBool]=b.checked;
      });
    }
    return p;
  };
  $$('#tabbox input[data-av]').forEach(cb=>{
    cb.addEventListener('change',async()=>{
      const on=cb.checked, key=cb.dataset.av;
      const params=on?avParams(key):null;
      // 只有"需要选型号"的设备才拦；火控计算机没有型号下拉，params={} 直接放行
      if(on && params===null){
        toast('未选型号：'+(AV_NEED_MODEL[key]||key)+'（先在下拉里选型号，再勾选）');
        cb.checked=false; return;
      }
      const j=await post('/api/save',{changes:[{kind:'avionics',unit:curUnit,key,on,params}]});
      if(j.ok){
        bumpDirtyNow();
        toast((on?'已注入 ':'已删除 ')+key);
        // 只刷这一行（「已开 N 项 / 未装」立即准确），不整页重建（否则勾选/滚动都会丢）
        await refreshElectronicsRow('av', key);
      }else{
        const bad=(j.results||[]).filter(r=>!r.ok);
        toast('写入失败：'+bad.map(b=>esc(b.error)).join('；'),7000);
        cb.checked=!on;
      }
      updateDirtyBadge();
    });
  });
  $$('#tabbox select[data-avsel]').forEach(sel=>{
    sel.addEventListener('change',async()=>{
      const key=sel.dataset.avsel;
      const cb=document.querySelector(`input[data-av="${cssq(key)}"]`);
      const isCm=(key==='ecm'||key==='ircm');
      if(!cb || !cb.checked){
        toast('已选型号，勾选后生效');
        if(isCm) await renderElectronics();   // 刷新 kit 参数面板（未勾选也显示所选 kit 字段）
        return;
      }
      const params=isCm?{kit:sel.value}:{stem:sel.value};
      const j=await post('/api/save',{changes:[{kind:'avionics',unit:curUnit,key,on:true,params}]});
      if(j.ok){ bumpDirtyNow();
        toast(key==='radar'?I18N.t('ui.text.10919'):'型号已更新');
        await refreshElectronicsRow('av', key);
        if(key==='radar') await refreshRadarFieldsPanel(); }   // 换雷达后字段面板要跟着换（否则改到别的雷达上）
      else{ const bad=(j.results||[]).filter(r=>!r.ok); toast('更新失败：'+bad.map(b=>esc(b.error)).join('；'),6000); }
      updateDirtyBadge();
    });
  });

  // —— 雷达参数写入（改的是 gamedata/sensors/<雷达>.blk，全局共享）——
  $$('#tabbox [data-rf-apply]').forEach(btn=>{
    btn.onclick=async()=>{
      const fields=[...document.querySelectorAll('#tabbox input[data-rf]')]
        .filter(inp=>String(inp.value)!==String(inp.dataset.orig))
        .map(inp=>({field:inp.dataset.rf, value:inp.value}));
      if(!fields.length){ toast('雷达参数没有改动'); return; }
      btn.disabled=true; btn.textContent='写入中…';
      for(const f of fields){
        const j=await post('/api/save',{changes:[{kind:'radar_field',unit:curUnit,field:f.field,value:f.value}]});
        if(!j.ok){
          const bad=(j.results||[]).filter(r=>!r.ok);
          toast('写入失败：'+bad.map(b=>esc(b.error)).join('；'),7000);
          btn.disabled=false; btn.textContent='写入雷达参数'; return;
        }
      }
      bumpDirtyNow();
      toast('雷达参数已写入（'+fields.length+' 项，全局共享：所有用这台雷达的载具一起变）');
      await refreshElectronicsRow('dv','radar');
    };
  });

  // —— 航电页「雷达参数」面板：搜索过滤 + 批量写入（委托到 details 容器，不逐元素绑 300+ 个）——
  bindRadarFieldsPanel(document.querySelector('#tabbox details[data-avrf]'));

  // —— ECM/IRCM kit 内部参数写入（全局 kit 文件，只改叶子）——
  $$('#tabbox [data-cmapply]').forEach(btn=>{
    btn.onclick=async()=>{
      const key=btn.dataset.cmapply;
      const kit=btn.dataset.cmk||'';
      if(!kit){ toast('未选 kit'); return; }
      const fields={};
      document.querySelectorAll(`[data-cmf="${cssq(key)}"][data-cmk="${cssq(kit)}"]`).forEach(inp=>{
        if(inp.value.trim()!=='' && String(inp.value)!==String(inp.dataset.orig)) fields[inp.dataset.cmid]=parseFloat(inp.value);
      });
      if(!Object.keys(fields).length){ toast('没有改动'); return; }
      const j=await post('/api/save',{changes:[{kind:'cm_kit',kit,fields}]});
      if(j.ok){
        bumpDirtyNow();
        toast('已写入 kit 参数（全局，影响所有用 '+esc(kit)+' 的载具）');
      }else{
        const bad=(j.results||[]).filter(r=>!r.ok);
        toast('写入失败：'+bad.map(b=>esc(b.error)).join('；'),8000);
      }
      updateDirtyBadge();
    };
  });

  // —— APS 主动防御系统（坦克）——
  const apsCb=document.querySelector('input[data-aps]');
  if(apsCb) apsCb.addEventListener('change',async()=>{
    const on=apsCb.checked;
    const donor=(document.querySelector('select[data-aps-donor]')||{}).value;
    const j=await post('/api/save',{changes:[{kind:'aps',unit:curUnit,on,donor}]});
    if(j.ok){
      bumpDirtyNow();
      toast(on?('已复制 APS 到 '+esc(curUnit)+'（含 DamageParts 配套）'):'已删除 APS');
      // APS 行状态由 apsHtml 的 data-aps 复选框自己保持；不整页重建（会跳顶）
    }else{
      const bad=(j.results||[]).filter(r=>!r.ok);
      toast('写入失败：'+bad.map(b=>esc(b.error)).join('；'),8000);
      apsCb.checked=!on;
    }
    updateDirtyBadge();
  });
  const apsApply=document.querySelector('[data-aps-apply]');
  if(apsApply) apsApply.onclick=async()=>{
    const f={}, mods={};
    document.querySelectorAll('input[data-aps-f]').forEach(inp=>{
      if(inp.value.trim()!=='' && inp.value!==inp.dataset.orig) f[inp.dataset.apsF]=parseFloat(inp.value);
    });
    document.querySelectorAll('.aps-mod').forEach(row=>{
      const m={};
      row.querySelectorAll('input[data-aps-mf]').forEach(inp=>{
        if(inp.value.trim()!=='' && inp.value!==inp.dataset.orig) m[inp.dataset.apsMf]=parseFloat(inp.value);
      });
      if(Object.keys(m).length) mods[row.dataset.apsMod]=m;
    });
    // 向量字段：拦截弹速范围 targetSpeed / 垂直视场 verAngles / 水平视场 horAngles（[min,max]）
    $$('#tabbox input[data-aps-vec]').forEach(inp=>{
      if(inp.value.trim()===''||inp.value===inp.dataset.orig) return;
      const k=inp.dataset.apsVec, i=+inp.dataset.apsIdx;
      (f[k]=f[k]||[null,null])[i]=parseFloat(inp.value);
    });
    for(const k in f){
      if(!Array.isArray(f[k])) continue;
      if(f[k][0]==null||f[k][1]==null){ toast('APS '+k+'：下限/上限都要填'); return; }
      if(f[k][0]>f[k][1]){ toast('APS '+k+'：下限不能大于上限'); return; }
    }
    const fields=Object.assign({},f,{modules:mods});
    const j=await post('/api/save',{changes:[{kind:'aps',unit:curUnit,on:true,fields}]});
    if(j.ok){
      bumpDirtyNow();
      toast('APS 参数已写入内存');
      // 写后刷新整个「电子设备/APS」页：把 data-orig 更新成服务端真值，避免重复提交同一项
      try{ await renderElectronics(); }catch(e){}
    }else{
      const bad=(j.results||[]).filter(r=>!r.ok);
      toast('写入失败：'+bad.map(b=>esc(b.error)).join('；'),8000);
    }
    updateDirtyBadge();
  };
}

/* ==================================================================== 舰船页 */
/* 舰船 DamageParts 与坦克同构（组 → 部件），但字段不同（实测 bismarck/yamato 各 40 组）：
   - 只有 armorThickness（真实毫米，舰船装甲真正生效的就是它）+ armorClass
     （ship_RHA 轧制 / ship_RGA / ship_structural_steel / tank_barrel / ships_oil_fuel_tank …）
   - 没有 armorQuality / armorEffectiveThicknessMax（实测 0 处）→ 所以只改厚度 + 材质。 */
function shipCn(n){
  const s=String(n||'').toLowerCase();
  const rules=[
    [/^armor_belt/, '主装甲带'], [/^armor_cit/, '核心区装甲'],
    [/^turret_0*1_front/, '炮塔正面 I'], [/^turret_0*2_front/, '炮塔正面 II'],
    [/^turret_0*3_front/, '炮塔正面 III'], [/^turret_0*4_front/, '炮塔正面 IV'],
    [/^turret_0*1_side/, '炮塔侧面 I'], [/^turret_0*2_side/, '炮塔侧面 II'],
    [/^turret_0*3_side/, '炮塔侧面 III'], [/^turret_0*4_side/, '炮塔侧面 IV'],
    [/^turret_0*1_back/, '炮塔后面 I'], [/^turret_0*2_back/, '炮塔后面 II'],
    [/^turret_0*1_top/, '炮塔顶部 I'], [/^turret_0*2_top/, '炮塔顶部 II'],
    [/^turret_0*1_bottom/, '炮塔底部 I'], [/^turret_0*2_bottom/, '炮塔底部 II'],
    [/^turret_side/, '炮塔侧面'], [/^turret_back/, '炮塔后面'], [/^turret_top/, '炮塔顶部'],
    [/^turret_bottom/, '炮塔底部'], [/^gun_mask/, '炮盾'],
    [/^superstructure_side/, '上层建筑侧面'], [/^superstructure_front/, '上层建筑正面'],
    [/^superstructure_back/, '上层建筑后面'], [/^superstructure/, '上层建筑'],
    [/^bulkhead/, '横向舱壁'], [/^cover/, '装甲甲板/盖板'], [/^mid_bottom/, '船底'],
    [/^bulge/, '防雷凸出部'], [/^shaft/, '推进轴'], [/^armor/, '装甲'],
  ];
  for(const r of rules){ if(r[0].test(s)) return r[1]; }
  return '';
}
function shipPartRow(p){
  const cn=shipCn(p.name);
  return `<tr data-row="${esc(p.group)}|${esc(p.name)}" data-part="${esc(p.name)}">
    <td class="pname"><span class="g">${esc(p.group)}/</span>${esc(p.name)}
      ${cn?`<span class="cn">（${cn}）</span>`:''}
      ${p.internal?'<span class="tag bad">内部结构</span>':''}
      ${p.nonArmor?'<span class="tag bad">非装甲</span>':''}</td>
    <td><input data-g="${esc(p.group)}" data-n="${esc(p.name)}" data-f="thickness"
        value="${num(p.thickness)}" data-orig="${num(p.thickness)}"></td>
    <td><input data-g="${esc(p.group)}" data-n="${esc(p.name)}" data-f="hp"
        value="${num(p.hp)}" data-orig="${num(p.hp)}" title="${esc(ARMOR_TIPS.hp)}"></td>
    <td class="hint">${esc(num(p.class))}</td>
    <td class="hint">${esc(p.zoneLabel)}</td></tr>`;
}
function shipGroupRow(g, parts){
  const gd=g.defaults||{};
  const gsum=[`厚度 ${gd.armorThickness!=null?num(gd.armorThickness)+' mm':'—'}`,
              `生命值 ${gd.hp!=null?num(gd.hp):'—'}`,
              `材质 ${gd.armorClass!=null?gd.armorClass:'—'}`].join(' · ');
  const bad=[];
  if(g.internal) bad.push('<span class="tag bad">内部结构</span>');
  if(g.withArmor) bad.push(`<span class="tag ok">${g.withArmor} 件自带值</span>`);
  const gg=(f,v,ph,wide)=>`<input ${wide?'class="wide"':''} data-gg="${esc(g.group)}" data-f="${f}" value="${v==null?'':esc(num(v))}" data-orig="${v==null?'':esc(num(v))}" placeholder="${esc(ph)}">`;
  return `<div class="agrp" data-group="${esc(g.group)}">
    <div class="agrp-head"><b class="mono" title="${esc(g.group)}">${esc(g.groupCn||g.group)}</b>
      <span class="tag">${parts.length} 件</span>${bad.join('')}
      <span class="sp"></span>
      <span class="hint">组默认值（子件没写自己的值就继承它）</span></div>
    <div class="agrp-def">
      <label>装甲厚度 ${gg('thickness',gd.armorThickness,'继承')}</label>
      <label title="${esc(ARMOR_TIPS.hp)}">生命值 hp ${gg('hp',gd.hp,'继承')}</label>
      <label>装甲材质 ${gg('class',gd.armorClass,'如 ship_RHA',true)}</label>
      <span class="hint">组节点现在：${esc(gsum)}</span></div>
    <div class="agrp-body"><table>
      <thead><tr><th>部件名</th><th>装甲厚度</th><th>生命值 hp</th><th>装甲材质</th><th>所属部位</th></tr></thead>
      <tbody>${sortParts(parts).map(shipPartRow).join('')}</tbody></table></div>
  </div>`;
}
function shipShellRowHtml(g,s){
  const reg=s.registered;
  const ammo=reg?`<input data-am="ammoCount" data-mod="${esc(s.id)}" data-belt="${esc(s.id)}" data-link="supply|${esc(s.id)}|ammoCount" value="${num(s.mod.ammoCount)}"
      data-orig="${num(s.mod.ammoCount)}" placeholder="wpcost ammoCount" title="备弹 ammoCount">
    <input data-am="maxCount" data-mod="${esc(s.id)}" data-belt="${esc(s.id)}" value="${num(s.mod.maxCount)}"
      data-orig="${num(s.mod.maxCount)}" placeholder="wpcost maxCount" title="备弹 maxCount">
    <button type="button" class="sm" data-revert-ammo="1" data-mod="${esc(s.id)}" title="把该弹种的备弹 ammoCount/maxCount 还原为原版（client 归档原值），只动这两个数，不动别的弹种">还原备弹</button>`
    :'<span class="hint">wpcost 无此弹种（无备弹条目）</span>';
  const rows=s.bullets.map(bl=>{
    const kin=bl.kinetic||{};
    return `<tr>
      <td class="pname" title="${esc(bl.bulletName||'')}">${esc(wname(bl.bulletName,bl.bulletType))}<span class="tag">${esc(bl.bulletType||'')}</span></td>
      <td><input data-bf="mass" data-blk="${esc(g.path)}" data-belt="${esc(s.id)}" data-ci="${bl.i}"
        value="${num(bl.mass)}" data-orig="${num(bl.mass)}"></td>
      <td><input data-bf="explosiveMass" data-blk="${esc(g.path)}" data-belt="${esc(s.id)}" data-ci="${bl.i}"
        value="${num(bl.explosiveMass)}" data-orig="${num(bl.explosiveMass)}"></td>
      <td><input data-bf="speed" data-blk="${esc(g.path)}" data-belt="${esc(s.id)}" data-ci="${bl.i}"
        value="${num(bl.speed)}" data-orig="${num(bl.speed)}"></td>
      <td><input data-kf="demarrePenetrationK" data-blk="${esc(g.path)}" data-belt="${esc(s.id)}" data-ci="${bl.i}"
        value="${num(kin.demarrePenetrationK)}" data-orig="${num(kin.demarrePenetrationK)}"></td>
      <td><input data-bf="bulletCount" data-int="1" data-blk="${esc(g.path)}" data-belt="${esc(s.id)}" data-ci="${bl.i}"
        value="${num(bl.bulletCount)}" data-orig="${num(bl.bulletCount)}"></td>
    </tr>`;
  }).join('');
  return `<div class="belt">
    <div class="bh"><span class="id">${esc(s.id)}</span>
      <span class="tag">${s.kind==='default'?'默认弹':'弹种'}</span>
      ${reg?'<span class="tag ok">已注册 wpcost</span>':'<span class="tag">未注册</span>'}
      <span class="sp"></span><span class="hint">备弹</span>${ammo}</div>
    <div class="bb"><div style="max-height:420px;overflow:auto"><table>
      <thead><tr><th>弹名 bulletName</th><th>弹重 mass</th><th>装药 explosiveMass</th><th>初速 speed</th><th>穿深系数 K</th><th>bulletCount</th></tr></thead>
      <tbody>${rows}</tbody></table></div></div></div>`;
}
function shipWeaponsHtml(d){
  const sw=d.shipWeapons;
  if(!sw||!sw.weapons||!sw.weapons.length) return '<div class="hint">该舰没有 commonWeapons（旧格式，见下）。</div>';
  const byGroup={};
  sw.weapons.forEach(g=>{(byGroup[g.groupCn]=byGroup[g.groupCn]||[]).push(g)});
  const order=['主炮','副炮','防空','鱼雷','水雷','火箭','火箭(副)','火箭(三)','深弹','迫击炮','烟幕','特殊'];
  const keys=[...new Set([...order.filter(k=>byGroup[k]),...Object.keys(byGroup)])];
  return keys.map(gn=>{
    const gs=byGroup[gn];
    const guns=gs.map(g=>`<div class="belt">
      <div class="bh"><span class="id mono">${esc(g.blk)}</span>
        <span class="tag">挂点×${g.mounts}</span>
        ${g.categoryCn?`<span class="tag">${esc(g.categoryCn)}</span>`:''}
        ${g.bullets!=null?`<span class="tag">weapon.bullets ${g.bullets}</span>`:''}
        ${g.torpedo&&g.torpedo.explosiveMass!=null?`<span class="tag mis" title="鱼雷当量 explosiveMass">当量 ${num(g.torpedo.explosiveMass)}</span>`:''}
        ${g.bomb&&g.bomb.explosiveMass!=null?`<span class="tag mis" title="装药 explosiveMass">当量 ${num(g.bomb.explosiveMass)}</span>`:''}
        ${(g.presets||[]).length>1?`<span class="tag" title="${esc(g.presets.join(' / '))}">出现于 ${g.presets.length} 个预设</span>`:''}
        ${g.stats.shotFreq?`<span class="tag">${shotFreqShort(g.stats.shotFreq)}</span>`:''}
        ${g.stats.dropSpeed!=null?`<span class="tag" title="投放初速 dropSpeed（weaponPresets 里逐具写的数值）">投深 ${g.stats.dropSpeedMin!=null&&g.stats.dropSpeedMin!==g.stats.dropSpeed?`${num(g.stats.dropSpeedMin)}~`:''}${num(g.stats.dropSpeed)} m/s</span>`:''}
        ${g.error?`<span class="tag bad">${esc(g.error)}</span>`:''}</div>
      <div class="bb">${g.shells.map(s=>shipShellRowHtml(g,s)).join('')||`<div class="hint">${g.category==='torpedo'?'鱼雷没有弹链，当量/口径见上方标签':'无可编辑弹种'}</div>`}</div></div>`).join('');
    return `<div class="agrp"><div class="agrp-head"><b>${esc(gn)}</b><span class="tag">${gs.reduce((a,g)=>a+g.mounts,0)} 门 / ${gs.reduce((a,g)=>a+g.shells.length,0)} 弹种</span></div>${guns}</div>`;
  }).join('');
}
function oldShipArmorHtml(d){
  const matCards=(d.oldMaterials||[]).map(m=>{
    const mat=m.material;
    let body='';
    if(mat&&mat.kind==='armor'){
      const mi=(k,l)=>mat[k]!==undefined
        ?`<span class="matf"><label>${l}</label><input data-mat="${esc(mat.name)}" data-mf="${k}" value="${num(mat[k])}" data-orig="${num(mat[k])}"></span>`:'';
      body=`<span class="tag">${esc(mat.name)}</span>${mi('armorThickness','物理厚度')}${mi('armorThrough','等效抗穿')}`;
    }else{
      body=`<span class="tag">${esc(m.group)}</span><span class="hint">材质库中无此键</span>`;
    }
    const parts=m.parts.map(p=>`${esc(p.name)}<span class="cn"> hp ${num(p.hp)}</span>`).join('、');
    return `<div class="agrp"><div class="agrp-head"><span class="tag bad">全局生效</span>${body}<span class="sp"></span></div>
      <div class="hint">${m.parts.length} 件：${parts}</div></div>`;
  }).join('');
  return `<div class="card"><h3>旧格式舰船 · 装甲（材质类） <span class="sub">${esc(d.unit)}</span></h3>
    <div class="alert"><b>这台是旧格式舰船</b>：装甲在 <code>DamageParts</code> 的<b>材质类分组</b>
      （<code>steel</code>/<code>armor40</code>，同飞机结构），厚度/等效在<b>全局材质库</b>
      <code>armorclasses.blk</code>（改一处全局生效）。没有 <code>wpcost</code> 条目，故无备弹可改。</div>
    <div class="agrp-head"><b>装甲材质（可改，全局生效）</b></div>${matCards||'<div class="hint">无</div>'}
  </div>`;
}
function oldShipWeaponsHtml(d){
  const wrows=(d.oldWeapons||[]).map((w,i)=>
    `<tr><td>${i}</td><td class="pname">${esc(w.blk)}</td><td>${num(w.speedYaw)}</td><td>${num(w.speedPitch)}</td></tr>`).join('');
  return `<div class="card"><h3>旧格式舰船 · 武器（只读） <span class="sub">${esc(d.unit)}</span></h3>
    <div class="alert info"><b>旧格式</b>：武器在顶层 <code>weapon×N</code>（非 <code>commonWeapons/Weapon</code>），无 <code>triggerGroup</code>，
      炮文件指向 <code>groundModels_weapons/*.blk</code>（扁平文件，顶层 <code>bullet</code> 弹链）。
      弹种参数请在「弹药」页签编辑（已支持顶层 weapon）。</div>
    <table><thead><tr><th>#</th><th>blk</th><th>speedYaw</th><th>speedPitch</th></tr></thead><tbody>${wrows}</tbody></table>
  </div>`;
}
function shipGuard(){
  const d=A;
  if(d.kind!=='ship'){
    $('#tabbox').innerHTML=`<div class="alert">当前载具是 <b>${esc(d.kind)}</b>（${esc(d.unit)}），
      舰船页签只在选「海军」载具时可用。左侧把类型切到<b>海军</b>再选一艘。</div>`;
    return null;
  }
  return d;
}
function bindShipInputs(){
  $$('#tabbox input').forEach(inp=>inp.addEventListener('input',()=>{
    inp.classList.toggle('changed',inp.value!==inp.dataset.orig);
  }));
}
function renderShipArmor(){
  const d=shipGuard(); if(!d) return;
  if(d.oldFormat){ $('#tabbox').innerHTML=oldShipArmorHtml(d); bindShipInputs(); return; }
  const gmap={}; (d.groups||[]).forEach(g=>{gmap[g.group]=g});
  const order=(d.groups||[]).map(g=>g.group);
  const visible=(d.parts||[]).filter(p=>!(OPT.hideInternal&&p.internal));
  const gsec={};
  visible.forEach(p=>{(gsec[p.group]||(gsec[p.group]=[])).push(p)});
  const nInternal=(d.parts||[]).filter(p=>p.internal).length;
  const nArmor=visible.length;
  const sections=order.filter(g=>gsec[g]).map(g=>
    shipGroupRow(gmap[g]||{group:g,defaults:{},internal:false,withArmor:0},gsec[g])).join('');

  $('#tabbox').innerHTML=`
  <div class="card"><h3>${esc(d.name)} <span class="sub">${esc(d.unit)} · ${esc(d.kind)} · ${esc(d.blk)}</span>
    <span class="tag">部件 ${d.stats.total}</span><span class="tag ok">装甲 ${d.stats.coreArmor}</span>
    <span class="tag">${nInternal} 件内部结构</span>
    ${d.wpcostKey?`<span class="tag">wpcost ${esc(d.wpcostKey)}</span>`:''}</h3>
    <div class="alert info"><b>舰船装甲 = <code>armorThickness</code>（真实毫米，舰船真正生效的抗穿就是它）+ <code>armorClass</code></b>
      （ship_RHA 轧制 / ship_RGA / ship_structural_steel 结构钢）。
      实测 bismarck / yamato 的 DamageParts 里<b>没有 armorQuality / armorEffectiveThicknessMax</b>，
      所以这里只改厚度与材质。主装甲带 <code>belt_armor_plates</code>、核心区 <code>citadel_armor*</code>、
      炮塔 <code>turret_armor</code>、炮盾 <code>gun_masks</code> 是真正要改的装甲；舱室/炮座/设备是内部结构（默认隐藏）。</div>
    <div class="toolbar">
      <label><input type="checkbox" id="cbShipInt" ${OPT.hideInternal?'checked':''}> 隐藏内部结构（舱室/炮座/设备）</label>
      <span class="sp"></span>
      <span class="hint">当前显示 ${nArmor} / 全部 ${d.stats.total} 件</span>
    </div>
  </div>
  <div class="card"><h3>舰船装甲 · 分组 <span class="sub">组标题行 = 组默认值；子件写了自己的值就显示自己那份</span></h3>
    ${sections||'<div class="hint">当前筛选下没有装甲件（把「隐藏内部结构」勾掉再看看）</div>'}
  </div>`;

  $('#cbShipInt').onchange=async e=>{OPT.hideInternal=e.target.checked;if((await flushPendingEdits())===false) return;renderShipArmor()};
  bindShipInputs();
}
function renderShipWeapons(){
  const d=shipGuard(); if(!d) return;
  if(d.oldFormat){ $('#tabbox').innerHTML=oldShipWeaponsHtml(d); bindShipInputs(); return; }
  $('#tabbox').innerHTML=`
  <div class="card"><h3>舰船武器 · 弹种与弹量 <span class="sub">${esc(d.name)} · ${esc(d.unit)}</span></h3>
    <div class="alert info"><b>弹种参数（装药/mass/初速/穿深系数 K）在炮文件 <code>navalModels_weapons/*.blk</code></b>；
      <b>备弹在 <code>wpcost → units/${esc(d.unit)}/modifications/&lt;弹种id&gt;/ammoCount + maxCount</code></b>。
      主炮/副炮每节=1 发弹（bulletCount=1 节 25~40 发），防空炮每节=一条弹链（含多弹）。
      <code>demarrePenetrationK</code> 是德马尔穿深公式系数（真正决定穿深）。</div>
    ${shipWeaponsHtml(d)}
  </div>`;
  bindShipInputs();
}

/* ==================================================================== 飞机页 */
function airCn(n){
  const s=String(n||'').toLowerCase();
  if(s.includes('fuse')||s.includes('fuselage')) return '机身';
  if(s.includes('wing')) return '机翼';
  if(s.includes('aileron')) return '副翼';
  if(s.includes('elevator')) return '升降舵';
  if(s.includes('rudder')) return '方向舵';
  if(s.includes('stab')) return '水平安定面';
  if(s.includes('fin')) return '垂尾';
  if(s.includes('flap')) return '襟翼';
  if(s.includes('spar')) return '翼梁';
  if(s.includes('tail')) return '尾段';
  if(s.includes('cannon')||s.includes('mgun')) return '机炮';
  if(s.includes('engine')) return '发动机';
  if(s.includes('pilot')) return '飞行员';
  if(s.includes('tank')) return '油箱';
  if(s.includes('gear')) return '起落架';
  if(s.includes('oil')) return '滑油';
  if(s.includes('water')) return '冷却液';
  if(s.includes('cover')) return '盖板';
  if(s.includes('control')) return '操纵索';
  if(s.includes('armor')) return '装甲板';
  return '其他';
}
const AIR_LABEL={
  AileronEffectiveSpeed:'副翼效率速度(km/h)',RudderEffectiveSpeed:'方向舵效率速度',ElevatorsEffectiveSpeed:'升降舵效率速度',
  AileronPowerLoss:'副翼舵效损失',RudderPowerLoss:'方向舵舵效损失',ElevatorPowerLoss:'升降舵舵效损失',
  AileronSens:'副翼灵敏度',RudderSens:'方向舵灵敏度',ElevatorSens:'升降舵灵敏度',
  AileronAngles:'副翼偏转[上,下]',ElevatorAngles:'升降舵偏转[上,下]',RudderAngles:'方向舵偏转[左,右]',
  Wingspan:'翼展(m)',Length:'机长(m)',StabWidth:'水平安定面翼展(m)',FinHeight:'垂尾高度(m)',
  SweptWingAngle:'后掠角(°)',WingTaperRatio:'梯形比',WingAngle:'机翼安装角(°)',StabAngle:'安定面安装角(°)',KeelAngle:'垂尾安装角(°)',
  Aileron:'副翼面积(m²)',Stabilizer:'水平安定面面积(m²)',Elevator:'升降舵面积(m²)',Keel:'垂尾面积(m²)',Rudder:'方向舵面积(m²)',Fuselage:'机身面积(m²)',
  FocusOffset:'焦点偏移',WingV:'机翼焦点纵向',
  OswaldsEfficiencyNumber:'奥斯瓦尔德效率因子',lineClCoeff:'升力线斜率',StabFlowInertia:'安定面流动惯性',VertStabFlowInertia:'垂尾流动惯性',
  DownwashType:'下洗类型',DownwashCoeff:'下洗系数',ClToCmCoeff:'升力→力矩系数',
  Cl0:'零迎角升力',alphaCritHigh:'临界迎角(上)',alphaCritLow:'临界迎角(下)',ClCritHigh:'临界升力(上)',ClCritLow:'临界升力(下)',
  CdMin:'最小阻力系数',AfterCritParabAngle:'失速抛物线角',AfterCritDeclineCoeff:'失速衰减系数',
  /* ---- 新格式气动（Aerodynamics/WingPlane 方言） */
  Span:'展长(m)',SweptAngle:'后掠角(°)',TaperRatio:'梢根比',Angle:'安装角(°)',VAngle:'上反角(°)',
  SpinCdloss:'尾旋阻力增量',SpinClloss:'尾旋升力损失',DownwashType:'下洗类型(整数)',
  Arm:'焦点坐标[x,y,z](m)',SineAosMultiplier:'侧滑修正',VFocusMultiplier:'垂向焦点修正',AoaShift:'迎角偏移(°)',
  FlowInertia:'流动惯性',ClockWiseAOA:'迎角方向取反(布尔)',SlipStreamDistance:'滑流距离(m)',
  LeftIn:'左翼内段(m²)',LeftMid:'左翼中段(m²)',LeftOut:'左翼外段(m²)',
  RightIn:'右翼内段(m²)',RightMid:'右翼中段(m²)',RightOut:'右翼外段(m²)',
  Main:'主面面积(m²)',
  Sensitivity:'操纵灵敏度',ArcadeSensitivityMultiplier:'街机灵敏度倍率',SensitivityWingAoa:'机翼迎角灵敏度',
  AnglesRoll:'横滚偏转[上,下]',AnglesPitch:'俯仰偏转[上,下]',AnglesYaw:'偏航偏转[左,右]',
};
function airAeroRow(bucket,key){
  const a=AIR.aero[bucket]||{};
  if(a[key]===undefined) return '';
  const arr=Array.isArray(a[key]);
  const val=arr?a[key].join(', '):num(a[key]);
  const tip=AIR.docs?.[key]||'';
  const label=esc(AIR_LABEL[key]||key);
  if(arr){
    // 向量拆成 x/y/z（或 2 个）独立输入框，避免「2.2, 0.1, 0」一格里手填
    const n=a[key].length===3?3:2;
    const axes=['x','y','z'];
    const ins=a[key].slice(0,n).map((p,i)=>{
      const v=num(p);
      return `<input data-aa="${bucket}|${esc(key)}" data-vec${n}="1" data-vidx="${i}" value="${esc(v)}" data-orig="${esc(v)}" aria-label="${label} ${axes[i]||i}">`;
    }).join('');
    return `<div><label title="${esc(tip)}">${label}<span class="hint"> 原 ${esc(val)}</span></label>
      <span class="vec${n}">${ins}</span></div>`;
  }
  return `<div><label title="${esc(tip)}">${label}<span class="hint"> 原 ${esc(val)}</span></label>
    <input data-aa="${bucket}|${esc(key)}" value="${esc(val)}" data-orig="${esc(val)}"></div>`;
}
/* 气动的两套方言（后端 air_aero_info 自动识别）：
 *   旧：顶层 Areas/Focus + Aerodynamics/Stab|Fin|Fuselage（Me-262 那类，518 架）
 *   新：Aerodynamics/WingPlane 系（A-10 全系 / I-16 / Bf-110 / 多数喷气与直升机，1144 架）
 * 两套不通用，这里按实际读到的字段渲染，读不到的组自动不出现。 */
function airAeroHtml(){
  const groups=[
    // ---- 旧方言
    ['舵面效率 · 操纵灵敏度（顶层）','top',['AileronEffectiveSpeed','RudderEffectiveSpeed','ElevatorsEffectiveSpeed','AileronPowerLoss','RudderPowerLoss','ElevatorPowerLoss','AileronSens','RudderSens','ElevatorSens']],
    ['舵面偏转限位（顶层）','top',['AileronAngles','ElevatorAngles','RudderAngles']],
    ['安定面 / 垂尾几何（顶层）','top',['Wingspan','Length','StabWidth','FinHeight','SweptWingAngle','WingTaperRatio','WingAngle','StabAngle','KeelAngle']],
    ['面积 Areas（旧）','areas',['Aileron','Stabilizer','Elevator','Keel','Rudder','Fuselage']],
    ['焦点 Focus（旧）','focus',['Stabilizer','Keel','Rudder','FocusOffset','WingV']],
    ['气动 Aerodynamics（旧标量）','aerodynamics',['OswaldsEfficiencyNumber','lineClCoeff','StabFlowInertia','VertStabFlowInertia','DownwashType','DownwashCoeff','ClToCmCoeff']],
    ['水平安定面 Stab 系数（旧）','stab',['OswaldsEfficiencyNumber','lineClCoeff','Cl0','alphaCritHigh','alphaCritLow','ClCritHigh','ClCritLow','CdMin','AfterCritParabAngle','AfterCritDeclineCoeff']],
    ['垂尾 Fin 系数（旧）','fin',['OswaldsEfficiencyNumber','lineClCoeff','Cl0','alphaCritHigh','alphaCritLow','ClCritHigh','ClCritLow','CdMin','AfterCritParabAngle','AfterCritDeclineCoeff']],
    ['机身 Fuselage 系数（旧）','fuselage',['OswaldsEfficiencyNumber','lineClCoeff','Cl0','alphaCritHigh','alphaCritLow','ClCritHigh','ClCritLow','CdMin','AfterCritParabAngle','AfterCritDeclineCoeff']],
    // ---- 新方言（Aerodynamics/WingPlane 系）
    ['机翼 WingPlane','wing',['Span','SweptAngle','TaperRatio','Angle','VAngle','SpinCdloss','SpinClloss','DownwashType','DownwashCoeff']],
    ['机翼面积 WingPlane/Areas','wingAreas',['LeftIn','LeftMid','LeftOut','RightIn','RightMid','RightOut','Aileron']],
    ['机翼焦点 WingPlane/Arm','wingArm',['Arm','ClToCmCoeff','SineAosMultiplier','VFocusMultiplier','AoaShift']],
    ['机身 FuselagePlane','fusplane',['Span','Angle','Arm']],
    ['机身面积 FuselagePlane/Areas','fusplaneAreas',['Main']],
    ['水平安定面 HorStabPlane','horstab',['Span','Angle','Arm','FlowInertia','ClockWiseAOA']],
    ['平尾面积 HorStabPlane/Areas','horstabAreas',['Main','Elevator']],
    ['垂直安定面 VerStabPlane','verstab',['Span','Angle','Arm','FlowInertia','SlipStreamDistance']],
    ['垂尾面积 VerStabPlane/Areas','verstabAreas',['Main','Rudder']],
    ['副翼 Ailerons','ailerons',['AnglesRoll','AnglesPitch','AnglesYaw','Sensitivity','ArcadeSensitivityMultiplier','SensitivityWingAoa']],
    ['升降舵 Elevator','elevator',['AnglesRoll','AnglesPitch','AnglesYaw','Sensitivity','ArcadeSensitivityMultiplier','SensitivityWingAoa']],
    ['方向舵 Rudder','rudder',['AnglesRoll','AnglesPitch','AnglesYaw','Sensitivity','ArcadeSensitivityMultiplier','SensitivityWingAoa']],
  ];
  return groups.map(([title,bucket,keys])=>{
    const cells=keys.map(k=>airAeroRow(bucket,k)).filter(Boolean).join('');
    return cells?`<div class="agrp"><div class="agrp-head"><b>${esc(title)}</b></div>
      <div class="kv">${cells}</div></div>`:'';
  }).join('');
}
/* 当前气动格式标签（让玩家知道自己在改哪套方言） */
function airAeroDialectHtml(a){
  a=a||{};
  if(a.hasWingPlane&&a.hasClassic){
    return `<span class="tag ok" title="该机同时有旧格式（顶层 Areas/Focus）和新格式（Aerodynamics/WingPlane）两套数据，页面里两组都会显示；新格式通常是实际生效的那套">气动格式：新旧混合</span>`;
  }
  if(a.hasWingPlane){
    return `<span class="tag ok" title="气动面在 Aerodynamics/WingPlane（WingPlane/FuselagePlane/HorStabPlane/VerStabPlane/Ailerons/Elevator/Rudder）里，不是顶层 Areas——这是本构建的主流格式（1144 架）">新格式气动（Aerodynamics/WingPlane）</span>`;
  }
  if(a.hasClassic){
    return `<span class="tag" title="气动面在顶层 Areas/Focus + Aerodynamics/Stab|Fin|Fuselage 里（Me-262 那类旧格式，518 架）">旧格式气动（顶层 Areas/Focus）</span>`;
  }
  return `<span class="tag bad" title="该机的气动文件里没有可识别的气动块（实测仅 3 架：dji_mavic_2 / h_81a_2 / i_180_event03）">该机无可识别的气动块</span>`;
}
function airFuelHtml(d){
  const f=d.fuel||{};
  if(f.maxFuelMass0==null&&!(f.tanks&&f.tanks.length)) return '';
  const tanks=(f.tanks||[]).map(t=>`
    <div><label title="油箱容量（kg，各箱之和应等于 MaxFuelMass0）">${esc(t.name)} 容量<span class="hint"> 原 ${num(t.capacity)}</span></label>
      <input data-fu-tank="${esc(t.name)}" value="${num(t.capacity)}" data-orig="${num(t.capacity)}">
      <span class="hint">${t.external?'外挂副油箱':'内置'}${t.priority!=null?' · 供油优先级 '+num(t.priority):''}</span></div>`).join('');
  return `<div class="card"><h3>出击油量 · 油箱容量 <span class="sub">来源 <code>${esc(d.fmBlk)}</code> 的 Mass 块</span></h3>
    <div class="alert info">出击界面选的「最低 / 20分钟 / 30分钟 / 满油」是<b>占总油量的比例</b>；
      真正决定油量的是 <code>Mass/MaxFuelMass0</code>（满油总量，kg）和 <code>Mass/Parts/tankN_capacity</code>（各油箱，kg）。
      wpcost 里<b>没有</b>按挂载预设的油量数值（已 dump 确认：只有燃油牌号改装件与副油箱挂载）。</div>
    <div class="kv">
      <div><label title="满油总量（kg），即出击界面「满油」档的油量">MaxFuelMass0 满油总量（kg）<span class="hint"> 原 ${num(f.maxFuelMass0)}</span></label>
        <input data-fu="maxFuelMass0" value="${num(f.maxFuelMass0)}" data-orig="${num(f.maxFuelMass0)}"></div>
      ${tanks}
    </div>
    <div class="hint">空重 EmptyMass=${num(f.emptyMass)} kg · 起飞重量 Takeoff=${num(f.takeoff)} kg
      ${f.maxFlightTimeMinutes!=null?' · 满油续航 maxFlightTimeMinutes='+num(f.maxFlightTimeMinutes)+' min':''}
      · 分箱供油 SeparateFuelTanks=${f.separateFuelTanks?'是':'否'}</div>
  </div>`;
}
function airGroupsHtml(groups){
  return groups.map(g=>{
    const mat=g.material;
    let mh='';
    if(mat&&mat.kind==='armor'){
      const mi=(k,l)=>mat[k]!==undefined
        ?`<span class="matf"><label>${l}</label><input data-mat="${esc(mat.name)}" data-mf="${k}" value="${num(mat[k])}" data-orig="${num(mat[k])}"></span>`:'';
      mh=`<span class="tag">${esc(mat.name)}</span>${mi('armorThickness','物理厚度')}${mi('armorThrough','等效抗穿')}${mi('armorQuality','质量')}${mi('genericArmorQuality','通用质量')}`;
    }else if(mat&&mat.kind==='composite'){
      mh=`<span class="tag">${esc(mat.name)}</span><span class="hint">复合：${esc(Object.entries(mat.mix).map(([k,v])=>k+' '+v).join(' + '))}</span>`;
    }else{
      mh=`<span class="tag bad">${esc(g.group)}</span><span class="hint">材质库中无此键</span>`;
    }
    const rows=g.parts.map(p=>`
      <tr><td class="pname">${esc(p.name)}</td><td>${esc(p.cn||airCn(p.name))}</td>
        ${HAS_PART3D?`<td class="hint">${esc(p.where||'—')}</td><td>${part3dTag(p)}</td>`:''}
        <td><input data-ap="${esc(g.group)}|${esc(p.name)}" data-af="hp" value="${num(p.hp)}" data-orig="${num(p.hp)}"></td>
        <td><input data-ap="${esc(g.group)}|${esc(p.name)}" data-af="genericDamageMult" value="${num(p.genericDamageMult)}" data-orig="${num(p.genericDamageMult)}"></td>
        <td><input data-ap="${esc(g.group)}|${esc(p.name)}" data-af="fireProtectionHp" value="${num(p.fireProtectionHp)}" data-orig="${num(p.fireProtectionHp)}"></td>
        <td><input data-ap="${esc(g.group)}|${esc(p.name)}" data-af="armorThickness" value="${num(p.armorThickness)}" data-orig="${num(p.armorThickness)}" title="该部件自身的物理厚度（强度）；空=不改"></td>
        <td><input data-ap="${esc(g.group)}|${esc(p.name)}" data-af="armorClass" value="${esc(p.armorClass||'')}" data-orig="${esc(p.armorClass||'')}" title="该部件覆盖的装甲类（材质类名）；空=不改"></td>
      </tr>`).join('');
    return `<div class="agrp"><div class="agrp-head">${mh}<span class="sp"></span><span class="hint">${g.parts.length} 部件</span></div>
      <table><thead><tr><th>部件</th><th>部位</th>${HAS_PART3D?`<th title="该部件在飞机上的位置（按部件名推断）">位置</th><th title="3D 里有没有这个部件的独立网格">3D</th>`:''}<th>hp</th><th>伤害倍率</th><th>防火HP</th><th>强度</th><th>材质类</th><th title="${esc(I18N.t('ui.text.10639'))}">等效（材质级·全局）</th></tr></thead>
      <tbody>${rows}</tbody></table></div>`;
  }).join('');
}
/* ---- 挂载预设（wpcost/weapons）：功能字段 + 折叠经济字段 + tooltip */
const PAY_TIP={
  weaponmask:'挂点分组掩码：决定这个预设能出现在哪些挂点上。改错会导致预设挂不上或消失。',
  sum_weapons:'每一类炸弹/火箭/机炮的挂载数量，决定挂载清单里显示的弹数（改这里 = 改载弹量）。',
  totalBombCount:'该预设的总炸弹枚数（与 sum_weapons 配套显示用）。',
  totalBombRocketMass:'整套挂载的总质量（kg）：越重起飞/加速越差。',
  totalNapalmBombMass:'凝固汽油弹的总质量（kg）。',
  value:'购买这个预设所需的银狮。设 0 = 免费。',
  maxCount:'出击可携带的备弹组数（弹药打完能补给几次）。',
  reqModification:'使用该预设前必须先研发的改装件 id。留空 = 无需前置。',
  mass_per_sec:'弹药每秒消耗质量（影响持续开火时的重量下降）。',
};
function payRow(p){
  const hasSw=Object.keys(p.sum_weapons||{}).length>0;
  let role=hasSw?'挂载预设':'挂点定义';
  if(!p.isWeaponForCustomSlot&&!hasSw) role='默认预设';
  const roleTip=role==='挂载预设'?'含 sum_weapons 弹药计数的可挂载预设':role==='挂点定义'?'自定义挂点（isWeaponForCustomSlot）':'系统默认预设（无 sum_weapons、无自定义挂点）';
  const tags=`<span class="tag" title="${esc(roleTip)}">${esc(role)}</span>
    ${p.weaponmask!=null?`<span class="tag">mask ${num(p.weaponmask)}</span>`:''}
    ${p.reqModification?`<span class="tag ok">需改装 ${esc(p.reqModification)}</span>`:''}`;
  const scalar=(key,label,int)=>
    `<div><label title="${esc(PAY_TIP[key]||label)}">${esc(label)}</label>
      <input data-pay="${esc(p.name)}|${esc(key)}" ${int?'data-int="1"':''}
        value="${num(p[key])}" data-orig="${num(p[key])}" title="${esc(PAY_TIP[key]||label)}"></div>`;
  // 弹药计数（sum_weapons）：载弹量的权威字段，折叠展示避免页面过杂
  const swKeys=Object.keys(p.sum_weapons||{});
  const swCells=swKeys.map(k=>{
    const v=p.sum_weapons[k];
    return `<div><label class="mono" title="${esc(k)}（sum_weapons 键）">${esc(wname(k,k))}</label>
      <input data-pay="${esc(p.name)}|sum_weapons|${esc(k)}" data-int="1"
        value="${num(v)}" data-orig="${num(v)}" title="改这个数 = 该类弹药的载弹量（挂载清单里的弹数）"></div>`;
  }).join('');
  const swGroup=swCells
    ?`<details class="fold" ${swKeys.length<=4?'open':''}><summary>弹药计数 sum_weapons（载弹量）· ${swKeys.length} 类</summary>
      <div class="kv">${swCells}</div></details>`:'';
  const econFields=[
    p.value!=null?scalar('value','value（银狮）',true):'',
    p.maxCount!=null?scalar('maxCount','maxCount（备弹组数）',true):'',
    p.reqModification!=null?scalar('reqModification','reqModification（需改装）',false):'',
  ].join('');
  const econGroup=econFields
    ?`<details class="fold"><summary>经济 / 备弹组数</summary><div class="kv">${econFields}</div></details>`:'';
  return `<div class="agrp"><div class="agrp-head"><b class="mono" title="${esc(p.name)}">${esc(wname(p.name,p.name))}</b>${tags}
    <span class="sp"></span>
    ${p.totalBombCount!=null?`<span class="tag" title="${esc(PAY_TIP.totalBombCount)}">${num(p.totalBombCount)} 弹</span>`:''}
    ${p.totalBombRocketMass!=null?`<span class="hint" title="${esc(PAY_TIP.totalBombRocketMass)}">${num(p.totalBombRocketMass)} kg</span>`:''}</div>
    <div class="kv">
      ${scalar('weaponmask','weaponmask（分组）',true)}
      ${p.totalBombCount!=null?scalar('totalBombCount','totalBombCount（总弹数）',true):''}
      ${p.totalBombRocketMass!=null?scalar('totalBombRocketMass','totalBombRocketMass（挂载质量 kg）',true):''}
      ${p.totalNapalmBombMass!=null?scalar('totalNapalmBombMass','totalNapalmBombMass（凝固汽油 kg）',true):''}
    </div>
    ${swGroup}
    ${econGroup}
  </div>`;
}
function payloadHtml(presets){
  if(!presets||!presets.length) return '<div class="hint">wpcost 里没有挂载预设（该机无外部挂载）。</div>';
  const order=presets.slice().sort((a,b)=>{
    const r=x=>x.isWeaponForCustomSlot?2:(Object.keys(x.sum_weapons||{}).length?1:0);
    return r(a)-r(b)||a.name.localeCompare(b.name);
  });
  return order.map(payRow).join('');
}
function skinMatHtml(d){
  const sm=d.skinMaterials||{materials:[],composites:[]};
  const bases=sm.materials.map(m=>{
    const mat=m.material;
    if(!mat||mat.kind!=='armor') return '';
    const mi=(k,l)=>mat[k]!==undefined
      ?`<span class="matf"><label>${l}</label><input data-mat="${esc(mat.name)}" data-mf="${k}" value="${num(mat[k])}" data-orig="${num(mat[k])}"></span>`:'';
    return `<div class="agrp"><div class="agrp-head"><span class="tag bad">全局生效</span><span class="tag">${esc(mat.name)}</span>${mi('armorThickness','物理厚度')}${mi('armorThrough','等效抗穿')}</div></div>`;
  }).join('');
  const comps=sm.composites.map(c=>{
    const mi=(c.material&&c.material.mix)||{};
    const cells=Object.entries(mi).map(([k,v])=>
      `<span class="matf"><label>${esc(k)}</label><input data-mix="${esc(c.name)}|${esc(k)}" value="${num(v)}" data-orig="${num(v)}" title="${esc(I18N.t('ui.text.10680',{t1:k}))}"></span>`).join('');
    return `<div class="agrp"><div class="agrp-head"><span class="tag bad">全局生效</span><span class="tag">${esc(c.name)}</span>${cells}
      <span class="sp"></span><span class="hint">${esc(I18N.t('ui.text.10681'))}</span></div></div>`;
  }).join('');
  return (bases||comps)?`${bases}${comps}`:'<div class="hint">该机无蒙皮材质</div>';
}
function matEqText(mat){
  // 等效/防护只在**材质级**存在（armorclasses.blk，全局）；部件节点本身没有等效字段。
  if(!mat) return '';
  if(mat.kind==='composite') return Object.entries(mat.mix||{}).map(([k,v])=>k+' '+v).join(' + ');
  const bits=[];
  if(mat.armorThickness!=null) bits.push(I18N.t('ui.text.10636',{t1:num(mat.armorThickness)}));
  if(mat.armorThrough!=null) bits.push(I18N.t('ui.text.10637',{t1:num(mat.armorThrough)}));
  if(mat.armorQuality!=null) bits.push(I18N.t('ui.text.10638',{t1:num(mat.armorQuality)}));
  return bits.join(' · ');
}
function airSkinPartsHtml(groups){
  return groups.map(g=>{
    const eq=matEqText(g.material);
    const rows=g.parts.map(p=>`
      <tr><td class="pname">${esc(p.name)}</td><td>${esc(p.cn||airCn(p.name))}</td>
        ${HAS_PART3D?`<td class="hint">${esc(p.where||'—')}</td><td>${part3dTag(p)}</td>`:''}
        <td><input data-ap="${esc(g.group)}|${esc(p.name)}" data-af="hp" value="${num(p.hp)}" data-orig="${num(p.hp)}"></td>
        <td><input data-ap="${esc(g.group)}|${esc(p.name)}" data-af="genericDamageMult" value="${num(p.genericDamageMult)}" data-orig="${num(p.genericDamageMult)}"></td>
        <td><input data-ap="${esc(g.group)}|${esc(p.name)}" data-af="fireProtectionHp" value="${num(p.fireProtectionHp)}" data-orig="${num(p.fireProtectionHp)}"></td>
        <td><input data-ap="${esc(g.group)}|${esc(p.name)}" data-af="armorThickness" value="${num(p.armorThickness)}" data-orig="${num(p.armorThickness)}" title="该部件自身的物理厚度（强度）；空=不改"></td>
        <td><input data-ap="${esc(g.group)}|${esc(p.name)}" data-af="armorClass" value="${esc(p.armorClass||'')}" data-orig="${esc(p.armorClass||'')}" title="该部件覆盖的装甲类（材质类名）；空=不改"></td>
        <td class="hint" title="${esc(I18N.t('ui.text.10639'))}">${esc(eq||'—')}</td>
      </tr>`).join('');
    return `<div class="agrp"><div class="agrp-head"><span class="tag">${esc(g.group)}</span><span class="sp"></span><span class="hint">${g.parts.length} 部件</span></div>
      <table><thead><tr><th>部件</th><th>部位</th>${HAS_PART3D?`<th title="该部件在飞机上的位置（按部件名推断）">位置</th><th title="3D 里有没有这个部件的独立网格">3D</th>`:''}<th>hp</th><th>伤害倍率</th><th>防火HP</th><th>强度</th><th>材质类</th></tr></thead><tbody>${rows}</tbody></table></div>`;
  }).join('');
}
function airHeadHtml(d){
  // 只出「飞机名 + unit」标题。原来这里硬编码了「装甲是材质类」的说明，
  // 而本函数被挂载页 / 弹药页 / 动力页共用 → 那几页顶部都挂着一块装甲说明（用户反馈「多余的说明框」）。
  // 装甲说明现在只放在 renderAirArmor 的装甲卡片里。
  return `<div class="card"><h3>${esc(d.name)} <span class="sub">${esc(d.unit)}</span></h3></div>`;
}
const AIR_ARMOR_NOTE=`<div class="alert info">飞机与坦克不同：<b>装甲是「材质类」</b>（<code>DamageParts</code> 分组名 = 材质，
      部件只带 <code>hp</code>/伤害倍率）；厚度、等效抗穿、质量在<b>全局材质库</b>
      <code>gamedata/flightmodels/dm/armorclasses.blk</code> 里。<b class="tag bad">改材质 = 全局生效</b>，
      会影响所有用该材质的飞机。</div>`;
function bindAirInputs(){
  $$('#tabbox input').forEach(inp=>inp.addEventListener('input',()=>
    inp.classList.toggle('changed',inp.value!==inp.dataset.orig)));
}
/* 飞机三个页签共用的懒加载：AIR 没读到就先取一次再重画 */
function loadAirThen(render){
  if(!AIR){
    const _uid=curUnit, _seq=_openSeq;
    $('#tabbox').innerHTML='<div class="hint">读取飞机数据中…</div>';
    api('/api/air/'+encodeURIComponent(_uid)).then(a=>{
      if(_seq!==_openSeq || curUnit!==_uid) return;      // 期间已切走 → 丢弃
      if(!a || a.error){$('#tabbox').innerHTML='<div class="alert">'+esc((a&&a.error)||'读取失败')+'</div>';return}
      if(a.unit && String(a.unit)!==String(curUnit)) return;
      AIR=a;render();
    }).catch(e=>{ if(_seq!==_openSeq||curUnit!==_uid) return; toast('飞机数据读取失败：'+esc((e&&e.message)||e),8000,true); });
    return false;
  }
  return true;
}
function renderAirArmor(){
  if(!loadAirThen(renderAirArmor)) return;
  const d=AIR;
  const armG=d.armor.groups.filter(g=>g.section==='armor');
  const skinG=d.armor.groups.filter(g=>g.section!=='armor');
  // 问题 8：服务端给了部件的 in3d/where 才显示「位置 / 3D」两列
  HAS_PART3D=(d.armor.groups||[]).some(g=>(g.parts||[]).some(p=>p && ('in3d' in p)));
  $('#tabbox').innerHTML=airHeadHtml(d)+AIR_ARMOR_NOTE+`
  <div class="card" id="airInnerCard"><h3>${esc(I18N.t('ui.text.10878'))}</h3>
    <div class="alert info">${esc(I18N.t('ui.text.10879'))}</div>
    <div id="airEnginesBrief"></div>
    <label style="display:flex;gap:6px;align-items:center;margin:8px 0">
      <input type="checkbox" id="airStructOnly"> <span>${esc(I18N.t('ui.text.10876'))}</span>
      <span class="hint">${esc(I18N.t('ui.text.10877'))}</span>
    </label>
    <div id="airInnerParts">${airSkinPartsHtml(d.armor.groups||[])}</div>
  </div>
  <div class="card"><h3>${esc(I18N.t('ui.text.10630'))}</h3>
    <div class="alert info">${esc(I18N.t('ui.text.10631'))}</div>
    <input id="airPartQ" placeholder="${esc(I18N.t('ui.text.10632'))}" style="width:100%;margin:0 0 8px">
    <div id="airPartAll">${airSkinPartsHtml(d.armor.groups||[])}</div>
  </div>
  <div class="card"><h3>装甲区 · DamageParts（防护材质）</h3>
    ${armG.length?airGroupsHtml(armG):'<div class="hint">该机 DamageParts 没有 armor/steel/glass 防护材质组（纯蒙皮机）。</div>'}
  </div>
  <div class="card"><h3>损伤区 · 蒙皮等效厚度 + 部件 HP</h3>
    <div class="alert info"><b class="tag bad">改蒙皮材质 = 全局生效</b>（材质库
      <code>gamedata/flightmodels/dm/armorclasses.blk</code>，改一处影响所有用该材质的飞机）。
      物理厚度 / 等效抗穿在下方每个材质里直接改；复合材质（c_dural3/c_dural7）由基础材质按比例合成。</div>
    ${skinMatHtml(d)}
    <details class="fold"><summary>部件 hp / 伤害倍率 / 防火HP（本机 blk，非全局）</summary>
    ${skinG.length?airSkinPartsHtml(skinG):'<div class="hint">无蒙皮/结构组</div>'}
    </details>
  </div>`;
  bindAirInputs();
  // 发动机简报（fm 数据；改数值去「动力」页）
  (function(){
    const box=$('#airEnginesBrief'); if(!box) return;
    const e=d.engines||{};
    const arr=Array.isArray(e)?e:(Array.isArray(e.list)?e.list:(Array.isArray(e.engines)?e.engines:null));
    let html='';
    if(arr&&arr.length){
      html=arr.map(it=>{
        const nm=it.name||it.key||it.engine||'';
        const pw=(it.power!=null?it.power:(it.Power!=null?it.Power:null));
        return `<div class="hint">发动机 ${esc(nm)}${pw!=null?` · ${esc(String(pw))} hp`:''}</div>`;
      }).join('');
    }else{
      const keys=Object.keys(e||{}).slice(0,6);
      html=keys.length?`<div class="hint">发动机参数：${keys.map(k=>esc(k)).join(' / ')}（详见「动力」页）</div>`:'<div class="hint">未读到发动机数据</div>';
    }
    box.innerHTML=html;
  })();
  const so=$('#airStructOnly');
  const _structRe=/(spar|cable|control|longeron|stringer|wire|rod)/i;
  const applyStruct=()=>{
    const on=!!(so&&so.checked);
    $$('#airInnerParts tr').forEach(tr=>{
      tr.style.display = (!on || _structRe.test(tr.textContent||'')) ? '' : 'none';
    });
  };
  if(so) so.onchange=applyStruct;
  applyStruct();
  const pq=$('#airPartQ');
  if(pq){
    pq.oninput=()=>{
      const q=String(pq.value||'').trim().toLowerCase();
      $$('#airPartAll tr').forEach(tr=>{
        if(!q){ tr.style.display=''; return; }
        tr.style.display = tr.textContent.toLowerCase().includes(q) ? '' : 'none';
      });
      $$('#airPartAll .agrp').forEach(box=>{
        const any=[...box.querySelectorAll('tr')].some(tr=>tr.style.display!=='none');
        box.style.display=any?'':'none';
      });
    };
  }
}
function _hpDelBtn(it, h){
  const slot = h.kind==='slot' ? h.index : (h.name||'');
  return `<button class="hp-del" data-hp-del="${esc(it.blk||'')}" data-hp-slot="${esc(slot)}" data-hp-kind="${esc(h.kind)}" title="删除这个挂载">×</button>`;
}
function _hpChip(it){
  const cat=it.category||'other';
  const lenTag=it.length!=null?` <span class="hint">L${num(it.length)}m</span>`:'';
  const disp = it.cnName || wname(it.name, it.categoryCn);
  const ico = it.icon ? `<img class="hp-ico" src="/api/icon/${encodeURIComponent(it.icon)}" loading="lazy" alt="" onerror="this.style.visibility='hidden'">` : '';
  return `<span class="hp-chip ${esc(cat)}" title="${esc(it.blk||'')}${it.categoryCn?(' · '+esc(it.categoryCn)):''}${it.length!=null?(' · 长 '+num(it.length)+'m'):''}">${ico}${esc(disp)}${it.bullets!=null?(' ×'+num(it.bullets)):''}${lenTag}</span>`;
}
function rackDragEditorHtml(it){
  const ownVal=(it.ownDragCx!=null)?num(it.ownDragCx):'';
  const ref=it.ref;
  const refVal=(ref&&ref.dragCx!=null)?num(ref.dragCx):'';
  const own=`<div class="mag" style="margin:4px 0"><span class="hint">挂架阻力 dragCx（container 顶层，空 = 未单独设置，实际阻力由引用弹药决定）</span>
    <input data-rack-cx="${esc(it.path||it.blk||'')}" value="${ownVal}" data-orig="${ownVal}" placeholder="${refVal?('同引用弹药 '+refVal):'无'}">
  </div>`;
  const refHtml=ref&&ref.blk?`<div class="mag" style="margin:4px 0"><span class="hint">引用武器阻力 dragCx（<span class="mono">${esc(ref.blk)}</span>）</span>
    <input data-ref-cx="${esc(ref.blk)}" value="${refVal}" data-orig="${refVal}" placeholder="无">
  </div>`:'';
  return own+refHtml;
}
/* ===== 综合图（15 列挂点矩阵，tier 换算偏移）+ 展开视图 + 悬停卡 ===== */
let HP_META=null;            // 当前单元 tier 元数据：{byCol, byIndex, slots, midline}
let HP_INFO={};              // blk → _hardpoint_item（图标/中文名/参数）

function hpTierMeta(hs){
  const slots=(hs||[]).filter(h=>h.kind==='slot');
  const tiers=slots.map(s=>s.tier).filter(t=>t!=null&&t!==undefined&&!isNaN(+t));
  if(!tiers.length) return {byCol:{},byIndex:{},slots:[],midline:0};
  const min=Math.min(...tiers), max=Math.max(...tiers), midline=(min+max)/2;
  const byCol={}, byIndex={};
  for(const s of slots){
    if(s.index!=null) byIndex[s.index]=s;
    if(s.tier==null) continue;
    const col=7-Math.round(s.tier-midline);   // 偏移 +7→col0 … -7→col14
    if(col>=0&&col<15&&!byCol[col]) byCol[col]=s;
  }
  return {byCol,byIndex,slots,midline,min,max};
}

function hpBuildInfo(hs){
  const m={};
  const add=it=>{ if(it&&it.blk&&!m[it.blk]) m[it.blk]=it; };
  for(const h of (hs||[])){
    if(h.kind!=='slot') continue;
    (h.items||[]).forEach(add);
    (h.presets||[]).forEach(p=>(p.items||[]).forEach(add));
  }
  return m;
}

function hpItemName(it, blk){
  return (it&&(it.cnName||it.name))||wname(blk,blk)||(blk?blk.split('/').pop().replace(/\.blk$/,''):'');
}

function hpItemIcon(it, blk){
  return (it&&it.icon)||(blk?blk.split('/').pop().replace(/\.blk$/,''):'');
}

// 悬停卡：按类别（导弹/火箭 / 炸弹 / 吊舱）显示字段
function hpItemCardHtml(it, blk, n){
  if(!it) return '';
  const name=hpItemName(it,blk);
  const cat=it.categoryCn||'';
  const r=it.rocket, b=it.bomb;
  const row=(k,v)=>(v!=null&&v!=='')?`<div class="hp-card-row"><span>${k}</span><b>${v}</b></div>`:'';
  const kg=v=>v!=null?num(v)+' kg':'';
  const mm=v=>v!=null?num(Math.round(v*1000))+' mm':'';
  const mtr=v=>v!=null?num(v)+' m':'';
  const km=v=>v!=null?(v>=1000?num(Math.round(v/100)/10)+' km':num(Math.round(v))+' m'):'';
  const mach=v=>v!=null?num(Math.round(v*100)/100)+' 马赫':'';
  const rows=[];
  if(n>1) rows.push(row('数量','×'+n));
  if(r){
    if(r.mass!=null) rows.push(row('质量',kg(r.mass)+(r.massEnd!=null?'（燃尽 '+num(r.massEnd)+' kg）':'')));
    if(r.length!=null||r.caliber!=null) rows.push(row('长度/口径',(r.length!=null?mtr(r.length):'—')+' / '+(r.caliber!=null?mm(r.caliber):'—')));
    const sp=r.maxSpeed!=null?r.maxSpeed:r.machMax;
    if(sp!=null) rows.push(row('最大速度',mach(sp)));
    const rg=r.rangeMax!=null?r.rangeMax:r.maxDistance;
    if(rg!=null) rows.push(row('射程',km(rg)));
    if(r.loadFactorMax!=null) rows.push(row('最大过载',num(r.loadFactorMax)+' G'));
    if(r.explosiveMass!=null||r.warheadMass!=null) rows.push(row('装药',(r.explosiveMass!=null?kg(r.explosiveMass):'—')+(r.warheadMass!=null?'（战斗部 '+kg(r.warheadMass)+'）':'')));
    if(r.force!=null||r.timeFire!=null) rows.push(row('发动机',(r.force!=null?num(Math.round(r.force))+' N':'—')+' / '+(r.timeFire!=null?num(r.timeFire)+' s':'—')));
  }else if(b){
    if(b.mass!=null) rows.push(row('质量',kg(b.mass)));
    if(b.length!=null||b.caliber!=null) rows.push(row('长度/口径',(b.length!=null?mtr(b.length):'—')+' / '+(b.caliber!=null?mm(b.caliber):'—')));
    if(b.explosiveMass!=null) rows.push(row('装药',kg(b.explosiveMass)));
    if(b.warheadMass!=null) rows.push(row('战斗部',kg(b.warheadMass)));
  }
  if(it.container){
    if(it.ownDragCx!=null) rows.push(row('挂架 dragCx',num(it.ownDragCx)));
    if(it.ref&&it.ref.blk) rows.push(row('引用弹药',wname(it.ref.blk,it.ref.blk)));
  }
  return `<div class="hp-card-cat">${esc(cat)}</div>
    <div class="hp-card-title">${esc(name)}</div>
    ${rows.join('')}
    <div class="hp-card-blk">${esc(blk)}</div>`;
}

// 展开视图：某个预设编组在所有挂点上的明细（按 slot.order 排，空挂点也列出来）
function hpMatrixExpHtml(preset, meta){
  const slots=(meta.slots||[]).slice().sort((a,b)=>{
    const oa=(a.order==null?1e9:a.order), ob=(b.order==null?1e9:b.order);
    if(oa!==ob) return oa-ob;
    return (a.index==null?1e9:a.index)-(b.index==null?1e9:b.index);
  });
  const assn={};
  (preset.assignments||[]).forEach(a=>{ if(a&&a.slot!=null) assn[a.slot]=a; });
  const rows=slots.map(s=>{
    const a=assn[s.index];
    const blk=(a&&a.blks&&a.blks[0])||'';
    const it=blk?HP_INFO[blk]:null;
    const n=(a&&a.blks&&a.blks.length>1)?a.blks.length:1;
    if(a&&blk){
      const icon=hpItemIcon(it,blk);
      // 挂架（容器）：容器项的 cnName 描述的是「里面装的弹」，挂架本身只有 blk 文件名，
      // 所以展开明细里单独补一个挂架标签，否则只能看到弹名、找不到自己选的挂架
      const rackTag=(it&&it.container)
        ? ` <span class="tag" title="挂架（容器）文件：${esc(blk)}">挂架 ${esc(blk.split('/').pop().replace(/\.blk$/i,''))}</span>`
        : '';
      // 换挂架弹：和「按挂点编辑（高级）」里挂架子行的「替换」是同一个动作
      const rackBtn=(it&&it.container)
        ? `<button class="sm ghost" data-rack-set="${esc(it.path||blk)}" title="改这个挂架引用的弹药（改挂架文件的 blk 字段，同型挂架全局生效）">换挂架弹</button>`
        : '';
      // 加挂架：从挂架库选一个复合挂架 → 复制成 _user → 挂到这个挂点（后端按 slotIndex 挂）
      const addRackBtn=`<button class="sm ghost" data-hp-rack="${s.index}" data-hp-rack-group="${esc(preset.name||'')}" title="从挂架库选一个复合挂架，复制成 _user 挂到这个挂点，并加进当前编组">加挂架</button>`;
      return `<div class="hp-exp-row">
        <span class="hp-exp-slot">挂点 #${s.index}</span>
        <span class="hp-exp-item"><img class="hp-ico" src="/api/icon/${encodeURIComponent(icon)}" loading="lazy" alt="" onerror="this.style.visibility='hidden'">${esc(hpItemName(it,blk))}${n>1?' ×'+n:''}${rackTag}</span>
        <span class="hp-ops">
          ${rackBtn}${addRackBtn}
          <button class="sm" data-hp-repl="${esc(blk)}" data-slot="${esc(preset.name||'')}" data-kind="preset">替换</button>
          <button class="sm danger" data-hp-set-ammo="${esc(preset.name||'')}" data-ammo="${esc(blk)}" data-delta="-1" data-slot="${s.index}" data-preset="${esc(a.preset||'')}">删除</button>
        </span></div>`;
    }
    return `<div class="hp-exp-row">
      <span class="hp-exp-slot">挂点 #${s.index}</span>
      <span class="hp-exp-item hint">（空）</span>
      <span class="hp-ops">
        <button class="sm" data-hp-add-preset="${esc(preset.name||'')}" data-slot="${s.index}">添加</button>
        <button class="sm ghost" data-hp-rack="${s.index}" data-hp-rack-group="${esc(preset.name||'')}" title="从挂架库选一个复合挂架，复制成 _user 挂到这个挂点，并加进当前编组">加挂架</button>
      </span></div>`;
  }).join('');
  return `<div class="hp-exp"><div class="hint">展开视图：该预设编组在所有挂点上的挂载（按挂点顺序）</div>${rows}</div>`;
}

// 综合图矩阵：15 列（+7..-7），行 = 预设编组
function hpMatrixHtml(m){
  const hs=m.hardpoints||[];
  HP_META=hpTierMeta(hs);
  HP_INFO=hpBuildInfo(hs);
  const meta=HP_META;
  const presets=hs.filter(h=>h.kind==='preset').slice().sort((a,b)=>String(a.name||'').localeCompare(String(b.name||'')));
  if(!meta.slots.length || !presets.length) return '';
  // 表头
  const head=['<th class="hp-mx-corner">预设挂载</th>'];
  for(let c=0;c<15;c++){
    const s=meta.byCol[c];
    head.push(s?`<th class="hp-mx-slot" title="挂点 ${s.index} · tier ${s.tier} · order ${s.order}">#${s.index}</th>`
               :'<th class="hp-mx-gray" title="（空）"></th>');
  }
  const headRow=`<tr>${head.join('')}</tr>`;
  // 数据行
  const body=presets.map(p=>{
    const assn={};
    (p.assignments||[]).forEach(a=>{ if(a&&a.slot!=null) assn[a.slot]=a; });
    const cells=[];
    for(let c=0;c<15;c++){
      const s=meta.byCol[c];
      if(!s){ cells.push('<td class="hp-mx-gray"></td>'); continue; }
      const a=assn[s.index];
      const blk=(a&&a.blks&&a.blks[0])||'';
      const it=blk?HP_INFO[blk]:null;
      const n=(a&&a.blks&&a.blks.length>1)?a.blks.length:1;
      if(a&&blk){
        const icon=hpItemIcon(it,blk);
        cells.push(`<td class="hp-mx-cell hp-mx-hit" data-hp-blk="${esc(blk)}" data-hp-n="${n}" data-hp-preset="${esc(p.name||'')}">
          <div class="hp-mx-body"><img src="/api/icon/${encodeURIComponent(icon)}" loading="lazy" alt="" onerror="this.style.visibility='hidden'">
            <div class="hp-mx-ops"><button class="sm ghost" data-hp-add-more="${esc(p.name||'')}" data-ammo="${esc(blk)}" data-slot="${s.index ?? ''}" data-preset="${esc(a.preset||'')}" title="${esc(I18N.t('ui.text.10640',{t1:hpItemName(it,blk),t2:(s.index??'')}))}">＋1</button><button class="sm danger" data-hp-set-ammo="${esc(p.name||'')}" data-ammo="${esc(blk)}" data-delta="-1" data-slot="${s.index ?? ''}" data-preset="${esc(a.preset||'')}" title="${esc(I18N.t('ui.text.10641',{t1:hpItemName(it,blk),t2:(s.index??'')}))}">－1</button></div>
            <div class="hp-mx-cap" style="font-size:10px;line-height:1.15;max-width:72px;margin:2px auto 0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;opacity:.85" title="${esc(hpItemName(it,blk))}">${esc(hpItemName(it,blk))}${n>1?(' ×'+n):''}</div></div></td>`);
      }else{
        cells.push(`<td class="hp-mx-cell hp-mx-empty" data-hp-add-preset="${esc(p.name||'')}" data-slot="${s.index}" title="挂点 ${s.index}（空，点此添加）">
          <div class="hp-mx-body"><span class="hp-mx-plus">＋</span><span class="hp-mx-emptytxt">（空）</span></div></td>`);
      }
    }
    const exp=hpMatrixExpHtml(p,meta);
    return `<tr class="hp-mx-row"><th class="hp-mx-name" data-hp-expand="${esc(p.name||'')}" title="${esc(p.name||'')}">${esc(p.name||'')}</th>${cells.join('')}</tr>
      <tr class="hp-mx-exp" hidden><td colspan="16">${exp}</td></tr>`;
  }).join('');
  return `<div class="hp-mx-wrap"><table class="hp-mx"><thead>${headRow}</thead><tbody>${body}</tbody></table></div>
    <div id="hp-card" class="hp-card"></div>`;
}

function hardpointRow(h){
  const items = h.items || [];
  const direct = items.filter(it=>!it.container);
  const racks  = items.filter(it=>it.container);
  const slotKey = h.kind==='slot' ? h.index : (h.name||'');
  const label = h.kind==='slot' ? `#${h.index}` : `预设 ${esc(h.name||'')}`;
  const labelTip = h.kind==='slot'
    ? `挂点 ${h.index} · tier ${h.tier!=null?h.tier:'—'} · 顺序 ${h.order!=null?h.order:'—'}`
    : `预设编组 ${esc(h.name||'')}`;
  // 弹药行：替换 / 修改 / 删除
  const ammoRows = direct.map(it=>`
    <div class="hp-line">
      ${_hpChip(it)}
      <span class="hp-ops">
        <button class="sm" data-repl="${esc(it.blk||'')}" data-slot="${esc(slotKey)}" data-kind="${esc(h.kind)}">替换</button>
        <button class="sm" data-mod="${esc(it.blk||'')}">修改</button>
        <button class="sm danger" data-hp-del="${esc(it.blk||'')}" data-hp-slot="${esc(slotKey)}" data-hp-kind="${esc(h.kind)}">删除</button>
      </span>
    </div>`).join('');
  // 挂架块：替换 / 删除；子弹药：替换 / 修改 / 删除
  const rackRows = racks.map(it=>{
    const ref = it.ref;
    const sub = (ref && ref.blk)
      ? `<div class="hp-sub">
          <span class="hp-chip missile_aam"><img class="hp-ico" src="/api/icon/${encodeURIComponent(ref.icon||ref.iconType||ref.blk.split('/').pop().replace(/\.blk$/,''))}" loading="lazy" alt="" onerror="this.style.visibility='hidden'">${esc(wname(ref.blk))}</span>
          <span class="hp-ops">
            <button class="sm" data-rack-set="${esc(it.path||it.blk||'')}">替换</button>
            <button class="sm" data-mod="${esc(ref.blk)}">修改</button>
            <button class="sm danger" data-hp-del="${esc(ref.blk)}" data-hp-slot="${esc(slotKey)}" data-hp-kind="${esc(h.kind)}">删除</button>
          </span>
        </div>`
      : `<div class="hp-sub hint">└ （未引用弹药） <button class="sm" data-rack-set="${esc(it.path||it.blk||'')}">设弹药</button></div>`;
    return `<div class="hp-rack-block">
      <div class="hp-line">
        ${_hpChip(it)}
        <span class="hp-ops">
          <button class="sm" data-repl="${esc(it.blk||'')}" data-slot="${esc(slotKey)}" data-kind="${esc(h.kind)}">替换</button>
          <button class="sm danger" data-hp-del="${esc(it.blk||'')}" data-hp-slot="${esc(slotKey)}" data-hp-kind="${esc(h.kind)}">删除</button>
        </span>
      </div>
      ${sub}
      ${rackDragEditorHtml(it)}
    </div>`;
  }).join('');
  const ck=(h.customKeys&&Object.keys(h.customKeys).length)
    ?`<div class="hint" style="margin:2px 0">wpcost 可挂清单：${Object.entries(h.customKeys).filter(([k])=>/^[a-z0-9_]/.test(k)).map(([k,v])=>esc(k)+' ×'+num(v)).join(' · ')}</div>`:'';
  // 旧格式预设（weaponPresets/<名>.blk）里是「第 N 个挂点选它的哪个 WeaponPreset」，这里还原出来给人看
  const assigns=(h.assignments&&h.assignments.length)
    ?`<div class="hint" style="margin:2px 0 4px">${h.assignments.map(a=>`挂点 #${a.slot} ← ${esc(wname(a.preset,a.preset))}${a.blks.length>1?' ×'+a.blks.length:''}`).join(' · ')}</div>`:'';
  // 紧凑图标行：每个挂载一个小图标（+数量），点图标 = 替换这个指定位置的挂载（对应游戏挂载界面）
  const iconStrip = items.length
    ? `<span class="hp-icons">${items.map(it=>{
        const ic = it.icon || (it.blk ? it.blk.split('/').pop().replace(/\.blk$/,'') : '');
        const n = it.bullets!=null ? `<b>×${num(it.bullets)}</b>` : '';
        const tip = (it.cnName || it.name || '') + (it.categoryCn ? (' · '+it.categoryCn) : '') + '（点击替换）';
        return `<button class="hp-mini" data-hp-repl-icon="${esc(it.blk||'')}" data-slot="${esc(slotKey)}" data-kind="${esc(h.kind)}" title="${esc(tip)}"><img src="/api/icon/${encodeURIComponent(ic)}" loading="lazy" alt="" onerror="this.style.visibility='hidden'">${n}</button>`;
      }).join('')}</span>`
    : `<button class="hp-mini empty" ${h.kind==='slot'?`data-hp-add="${h.index}"`:`data-hp-add-p="${esc(h.name||'')}"`} title="点击给这个空挂点挂载弹药">＋</button>`;
  // 吊舱联动：这些预设需要同时挂某个吊舱（DependentWeaponPreset）
  const depList=(h.presets||[]).filter(p=>p.depends&&p.depends.length);
  const depHint=depList.length
    ? `<div class="hint" style="margin:2px 0">${depList.slice(0,8).map(p=>
        `${esc(p.name)} → 需吊舱 ${esc(p.depends[0].preset||'')}（槽 ${esc(String(p.depends[0].slot))}）`).join(' · ')}</div>`
    : '';
  // 「+ 弹药 / + 挂架 / 删除」放进格子展开后的正文，summary 只留「挂点号 + 图标行」
  const ops = h.kind==='slot'
    ? `<button class="sm" data-hp-add="${h.index}" title="从弹药库选一个弹药，复制武器文件（改名 _user）挂到这个挂点。挂第一个弹药时会自动新建预设编组">+ 弹药</button><button class="sm ghost" data-hp-rack="${h.index}" title="从挂架库选一个复合挂架（container）挂到这个挂点">+ 挂架</button>`
    : `<button class="sm" data-hp-add-p="${esc(h.name||'')}" title="从弹药库选一个弹药挂到这个预设编组">+ 弹药</button><button class="sm ghost" data-hp-rack-p="${esc(h.name||'')}" title="从挂架库选一个复合挂架挂到这个预设编组">+ 挂架</button>`;
  return `<details class="hp-group" data-hp-idx="${esc(h.index==null?h.name:h.index)}">
    <summary class="hp-group-head" title="${esc(labelTip)}">
      <span class="hp-idx">${label}</span>
      ${iconStrip}
    </summary>
    <div class="hp-group-body">
      <div class="hp-slot-label">挂点 ${h.kind==='slot'?('#'+h.index):esc(h.name||'')}</div>
      ${h.reqModification?`<div class="hint" style="margin:2px 0">需改装 ${esc(h.reqModification)}</div>`:''}
      ${(ammoRows||rackRows)?'':'<div class="hint">（无挂载）</div>'}
      ${ammoRows}
      ${rackRows}
      ${assigns}
      ${depHint}
      ${ck}
      <div class="hp-cell-ops">${ops}<button class="sm danger" data-hp-clear="${esc(slotKey)}" data-hp-kind="${esc(h.kind)}" title="删除整个预设编组（含空挂点）。删除后刷新即恢复原状，需点右上角安装才落盘">删除</button></div>
    </div>
  </details>`;
}
function hardpointsHtml(m,d){
  const hs=m.hardpoints||[];
  const cwCard=`<div class="card"><h3>自制武器 <span class="sub">选母体 → 常规/原子弹 → 改装药与弹道参数</span>
    <button class="sm" onclick="customWeaponDialog()" title="以现有炸弹/火箭为母体复制一件新武器：常规模式可改装药类型/质量/阻力/质量/长度；原子弹模式只改装药并整套换上核爆参数与核弹图标">新建自制武器</button>
    <button class="sm" onclick="eraArmorDecorDialog()" title="${esc(I18N.t('ui.text.10745'))}">${esc(I18N.t('ui.text.10740'))}</button></h3>
    <div class="hint">原子弹参数取自游戏内的真实核弹（B-28）：核弹图标 <code>bombs_heavy_nuke</code>、压力伤害、当量级威力。阻力系数等弹道参数两种模式共用，都可以改。</div></div>`;
  if(!hs.length) return cwCard;
  // 一排横向：按挂点 order（左翼尖 → 右翼尖）排序；order 缺失（旧格式预设）排最后。
  const rows=hs.slice().sort((a,b)=>{
    const oa=(a.order==null?1e9:a.order), ob=(b.order==null?1e9:b.order);
    if(oa!==ob) return oa-ob;
    const ia=(a.index==null?1e9:a.index), ib=(b.index==null?1e9:b.index);
    return ia-ib;
  }).map(hardpointRow).join('');
  return cwCard+`<div class="card"><h3>挂载 · 预设编组 <span class="sub">来源 gamedata/flightmodels/${esc(d.unit)}.blk</span>
      <span class="sp"></span><button class="sm ghost" onclick="rackEditDialog()" title="选一个复合挂架，换它引用的弹药（不校验兼容性）">改挂架</button><button class="sm" data-nest-rack title="${esc(I18N.t('ui.text.10723'))}">${esc(I18N.t('ui.text.10731'))}</button><button class="sm" data-hp-newgroup title="新增一个预设编组（空挂点）">+ 预设编组</button></h3>
    <div class="alert info"><b>综合图</b>：列 = 挂点位置（按 tier 偏移 +7~−7，左翼尖→中线→右翼尖，固定 15 列），行 = 预设编组。
      灰格 = 该机型没有这个位置；绿格 = 空挂点（点它添加）；亮格 = 已挂载（点图标替换，悬停看详情，行首展开看明细）。
      「+ 预设编组」= 新建一整行空编组。</div>
    ${hpMatrixHtml(m)}
    <details class="fold"><summary>俯视 / 正面示意图（可折叠）</summary>
      <div id="hp-map" class="hp-map"></div>
    </details>
    <details class="fold"><summary>按挂点编辑（高级）</summary>
      <div id="hp-list" class="hp-strip">${rows}</div>
    </details>
  </div>`;
}
/* ===== 挂点投影（侧视 / 俯视）：矢量绘制 + 轮廓平滑 + 缩放/平移 =====
 * 轮廓来自 /api/airhardpoints：服务端把三角面栅格化到 160×160 再追踪边界，
 * 原始边界是逐像素台阶链（F-4E 185 个点，每级约 0.14 m）——直接铺到放大后的
 * 面板上就是"碎边/破碎感"。这里先 Chaikin 平滑（保留机翼根/尾撑凹陷），再画到
 * 600×400 的矢量画布上：缩放 8 倍仍是矢量，不会糊。
 * 交互：滚轮以光标为中心缩放、拖动平移、双击放大（≥6x 时双击复位）、右上 −/＋/重置。
 */
const HP_VIEWS={};                       // kind -> {k,tx,ty,pins,W,H}

function hpSmooth(pts, passes){
  if(!Array.isArray(pts)||pts.length<5) return (pts||[]).map(p=>[+p[0],+p[1]]);
  let arr=pts.map(p=>[+p[0],+p[1]]);
  const n=Math.max(1,Math.min(3,passes||2));
  for(let pass=0;pass<n;pass++){
    const out=[];
    for(let i=0;i<arr.length;i++){
      const a=arr[i], b=arr[(i+1)%arr.length];
      out.push([a[0]*0.75+b[0]*0.25, a[1]*0.75+b[1]*0.25]);
      out.push([a[0]*0.25+b[0]*0.75, a[1]*0.25+b[1]*0.75]);
    }
    arr=out;
  }
  const dedup=[];
  for(const p of arr){
    const q=dedup[dedup.length-1];
    if(!q||Math.hypot(p[0]-q[0],p[1]-q[1])>0.02) dedup.push(p);
  }
  if(dedup.length>3 && Math.hypot(dedup[0][0]-dedup[dedup.length-1][0],
                                dedup[0][1]-dedup[dedup.length-1][1])<=0.02) dedup.pop();
  return dedup.length>=3?dedup:arr;
}

/* 按当前 k/tx/ty 更新图形变换与钉层（钉/字保持固定像素大小，放大不糊不膨胀） */
function hpApplyView(kind){
  const s=HP_VIEWS[kind];
  const svg=document.querySelector('.hp-svg[data-proj="'+kind+'"]');
  if(!s||!svg) return;
  const shape=svg.querySelector('.hp-shape');
  if(shape) shape.setAttribute('transform',
    'translate('+s.tx.toFixed(2)+','+s.ty.toFixed(2)+') scale('+s.k.toFixed(4)+')');
  const pins=svg.querySelector('.hp-pins');
  if(pins){
    pins.innerHTML=(s.pins||[]).map(p=>{
      const x=s.tx+p.x*s.k, y=s.ty+p.y*s.k;
      const lab=p.label===''?'':`<text x="${x.toFixed(1)}" y="${(y-7).toFixed(1)}" text-anchor="middle" font-size="9.5" fill="${p.bad?'#b42318':'#334155'}">${esc(p.label)}</text>`;
      return `<g class="hp-pin" data-mk="${esc(p.key)}" data-i="${p.i}">
        <circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${p.bad?5.2:4.6}" fill="${p.color}" stroke="#fff" stroke-width="1.2"/>${lab}</g>`;
    }).join('');
  }
  const pj=svg.closest('.hp-proj');
  const zv=pj&&pj.querySelector('.hp-zoomv');
  if(zv) zv.textContent=Math.round(s.k*100)+'%';
}

function hpBindView(kind, svg){
  const st=()=>HP_VIEWS[kind];
  const point=ev=>{
    try{
      const pt=svg.createSVGPoint(); pt.x=ev.clientX; pt.y=ev.clientY;
      const m=svg.getScreenCTM();
      if(!m) return {x:st().W/2, y:st().H/2};
      const q=pt.matrixTransform(m.inverse());
      return {x:q.x, y:q.y};
    }catch(e){ return {x:st().W/2, y:st().H/2}; }
  };
  const zoomAt=(px,py,k2)=>{
    const s=st(); if(!s) return;
    k2=Math.max(0.5,Math.min(8,k2));
    if(Math.abs(k2-s.k)<1e-4) return;
    s.tx=px-(px-s.tx)*(k2/s.k);
    s.ty=py-(py-s.ty)*(k2/s.k);
    s.k=k2; hpApplyView(kind);
  };
  svg.addEventListener('wheel',e=>{
    e.preventDefault();
    const p=point(e);
    zoomAt(p.x,p.y, st().k*Math.exp(-e.deltaY*0.0015));   // 以光标为中心
  },{passive:false});
  let drag=null, moved=0;
  svg.addEventListener('pointerdown',e=>{
    if(e.button!==0) return;
    drag={x:e.clientX,y:e.clientY}; moved=0;
    try{ svg.setPointerCapture(e.pointerId); }catch(_){}
    svg.classList.add('dragging');
  });
  svg.addEventListener('pointermove',e=>{
    if(!drag) return;
    const a=point({clientX:drag.x,clientY:drag.y}), b=point(e);
    const s=st(); if(!s) return;
    s.tx+=b.x-a.x; s.ty+=b.y-a.y;
    moved+=Math.abs(b.x-a.x)*1.0+Math.abs(b.y-a.y)*1.0;
    drag.x=e.clientX; drag.y=e.clientY;
    hpApplyView(kind);
  });
  const end=e=>{
    if(!drag) return;
    drag=null; svg.classList.remove('dragging');
    try{ svg.releasePointerCapture(e.pointerId); }catch(_){}
  };
  svg.addEventListener('pointerup',end);
  svg.addEventListener('pointercancel',end);
  svg.addEventListener('dblclick',e=>{
    e.preventDefault();
    const s=st(), p=point(e);
    if(s.k>=6){ s.k=1; s.tx=0; s.ty=0; hpApplyView(kind); }
    else zoomAt(p.x,p.y, s.k*1.8);
  });
  // 点钉 → 跳到对应预设编组（刚拖动过就不触发）
  svg.addEventListener('click',e=>{
    if(moved>8){ moved=0; return; }
    const pin=e.target.closest?e.target.closest('.hp-pin'):null;
    if(!pin) return;
    const row=document.querySelector(`.hp-group[data-hp-idx="${cssq(pin.dataset.mk)}"]`);
    if(row){
      row.scrollIntoView({block:'center',behavior:'smooth'});
      row.style.outline='2px solid var(--acc)';
      setTimeout(()=>row.style.outline='',1800);
    }
  });
}

async function renderHardpointMap(unit,hs){
  const box=$('#hp-map');
  if(!box) return;
  box.innerHTML='<div class="hint" style="padding:10px">读取 3D 正投影…</div>';
  let g;
  try{ g=await api('/api/airhardpoints/'+encodeURIComponent(unit)); }
  catch(e){ box.innerHTML='<div class="hint" style="padding:10px">投影加载失败</div>'; return; }
  if(g.error || !g.outline || g.outline.length<3){
    box.innerHTML='<div class="hint" style="padding:10px">该机无轮廓/挂点坐标，退回分组列表。</div>'; return;
  }
  const ms = g.markers || [];
  const color=m=>{const c=(m.items&&m.items[0]&&m.items[0].category)||'';return c.startsWith('missile')?'#f59e0b':(c==='bomb'?'#dc2626':(c==='rocket'?'#0ea5e9':(c==='drop_tank'?'#64748b':'#16a34a')))};
  const maxLen = arr => (arr||[]).reduce((m,it)=>Math.max(m, (it.length||0)), 0);
  const sameSlot = (a,b) => (a.kind==='slot' && b.kind==='slot' && a.index===b.index);
  const conflict = new Set();
  for (let i=0;i<ms.length;i++) for (let j=i+1;j<ms.length;j++) {
    const a=ms[i], b=ms[j];
    const dist = Math.hypot(a.x-b.x, a.z-b.z);
    if (dist < 0.15) continue;
    if (sameSlot(a,b)) continue;
    const la = maxLen(a.items), lb = maxLen(b.items);
    if (la>0 && lb>0 && dist < (la+lb)/2) { conflict.add(i); conflict.add(j); }
  }
  const W=600, H=400, pad=22;
  const bbOf=pts=>{if(!pts||!pts.length)return null;let a=[1e9,1e9,-1e9,-1e9];
    pts.forEach(([x,y])=>{a[0]=Math.min(a[0],x);a[1]=Math.min(a[1],y);a[2]=Math.max(a[2],x);a[3]=Math.max(a[3],y)});
    return [a[2]-a[0],a[3]-a[1]];};
  const tb=bbOf(g.outline), fb=bbOf(g.front);
  // 俯视 outline 是 [[z,x]]（横向 z=翼展、纵向 x=机长），正面 front 是 [[z,y]]（横向 z、纵向 y=高度）。
  // 栅格采样偶尔丢面 → 判为数据不足时直接隐藏并给说明。
  const frontOK = (g.front||[]).length>=12 && !!fb && fb[0] > 0.5 && fb[1] > 0.3;
  const topOK = (g.outline||[]).length>=12 && !!tb && tb[0] > 0.5 && tb[1] > 0.5;
  // 单个投影（ax/ay = 坐标字段名）：返回面板 HTML，并把 {k,tx,ty,pins} 存进 HP_VIEWS
  const build=(kind, outline, ax, ay, title, noOutline)=>{
    const ol = noOutline ? [] : hpSmooth(outline,2);
    if(!noOutline && (!ol || ol.length<3)) return '';
    const all = ol.length ? ol.concat(ms.map(m=>[m[ax], m[ay]])) : ms.map(m=>[m[ax], m[ay]]);
    if(all.length < 2) return '';
    let minX=1e9,maxX=-1e9,minY=1e9,maxY=-1e9;
    all.forEach(([a,b])=>{minX=Math.min(minX,a);maxX=Math.max(maxX,a);minY=Math.min(minY,b);maxY=Math.max(maxY,b);});
    const s=Math.min((W-2*pad)/((maxX-minX)||1),(H-2*pad)/((maxY-minY)||1));
    const cx=(minX+maxX)/2, cy=(minY+maxY)/2;
    // 屏幕 y 向下、世界 y 向上；两个视图的纵轴都取反（俯视让机头朝上、正视让 +y 朝上）
    const toX=v=>pad+(v-cx)*s+(W-2*pad)/2, toY=v=>pad+(cy-v)*s+(H-2*pad)/2;
    const pts=ol.map(([a,b])=>[toX(a),toY(b)]);
    const pins=ms.map((m,i)=>({
      x:toX(m[ax]), y:toY(m[ay]), i,
      key:(m.index==null?m.name:m.index),
      bad:conflict.has(i),
      color:conflict.has(i)?'#dc2626':color(m),
      label:(m.index!=null?String(m.index):(conflict.has(i)?'⚠':'')),
    }));
    HP_VIEWS[kind]={k:1,tx:0,ty:0,pins,W,H};
    const poly=pts.map(p=>p[0].toFixed(1)+','+p[1].toFixed(1)).join(' ');
    return `<div class="hp-proj" data-proj="${kind}">
      <div class="hp-proj-head"><span class="hp-proj-title">${title}${noOutline?'（仅挂点）':''}</span>
        <button type="button" class="sm ghost" data-hpz="out" title="缩小">−</button>
        <button type="button" class="sm ghost" data-hpz="in" title="放大">＋</button>
        <button type="button" class="sm ghost" data-hpz="reset" title="恢复 100%（整机适配）">重置</button>
        <span class="hp-zoomv" title="当前缩放比例">100%</span></div>
      <svg class="hp-svg" data-proj="${kind}" viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMid meet">
        <g class="hp-shape">${pts.length?`<polygon points="${poly}" fill="#e2e8f0" stroke="#94a3b8" stroke-width="1.3"
            stroke-linejoin="round" vector-effect="non-scaling-stroke"/>`:''}
          <line x1="${W/2}" y1="0" x2="${W/2}" y2="${H}" stroke="#cbd5e1" stroke-width="1"
            stroke-dasharray="4 4" vector-effect="non-scaling-stroke"/></g>
        <g class="hp-pins"></g>
      </svg></div>`;
  };
  const notes=[];
  const front = frontOK ? build('front', g.front, 'z','y','正面（机鼻向后看）') : '';
  if(!front) notes.push('该机正面 3D 轮廓数据不足（服务端栅格采样丢失），已隐藏正面');
  const top = topOK ? build('top', g.outline, 'z','x','俯视')
                    : (ms.length ? build('top', [], 'z','x','俯视', true) : '');
  if(!topOK && ms.length) notes.push('该机俯视轮廓数据不足，只显示挂点位置');
  box.innerHTML=`<div class="hp-map-tools"><b>挂点投影</b>
      <span class="hint">滚轮缩放（以光标为中心）· 拖动平移 · 双击放大 · 点圆点跳到对应预设编组</span>
      <span class="sp"></span><span class="hint">轮廓已平滑（服务端 320×320 栅格正投影）</span>
      ${notes.length?`<span class="hint" style="color:var(--color-status-warning)">⚠ ${esc(notes.join('；'))}</span>`:''}</div>
    <div class="hp-views${((front?1:0)+(top?1:0))===1?' single':''}">${front}${top}</div>`+(conflict.size
    ? `<div class="alert" style="margin-top:8px">⚠ <b>挂点冲突</b>：${[...conflict].map(i=>esc(ms[i].index!=null?('挂点 '+ms[i].index):ms[i].name)).join('、')}
       的弹药过长，会压到相邻挂点（红区）——挂载预设里这些挂点应互斥，只挂其中一个。</div>`
    : `<div class="hint" style="margin-top:6px">无挂点冲突（长弹药未压到相邻挂点）</div>`);
  ['front','top'].forEach(kind=>{
    const svg=box.querySelector('.hp-svg[data-proj="'+kind+'"]');
    if(!svg) return;
    hpBindView(kind,svg);
    hpApplyView(kind);
  });
  $$('#hp-map [data-hpz]').forEach(btn=>{
    btn.onclick=e=>{
      e.stopPropagation();
      const pj=btn.closest('.hp-proj');
      const kind=pj&&pj.dataset.proj;
      const s=HP_VIEWS[kind];
      if(!s) return;
      if(btn.dataset.hpz==='reset'){ s.k=1; s.tx=0; s.ty=0; }
      else{
        const k2=Math.max(0.5,Math.min(8, s.k*(btn.dataset.hpz==='in'?1.35:1/1.35)));
        const cx=s.W/2, cy=s.H/2;
        s.tx=cx-(cx-s.tx)*(k2/s.k);
        s.ty=cy-(cy-s.ty)*(k2/s.k);
        s.k=k2;
      }
      hpApplyView(kind);
    };
  });
}
function newHardpointAmmoDialog(slotIndex, groupName){
  const d=M;
  const slotLabel = slotIndex==null ? '（预设挂点）' : slotIndex;
  $('#dlg').innerHTML=`<h3>给挂点 ${esc(String(slotLabel))} 自由挂载弹药</h3>
    <div class="alert info">从<b>全局弹药库</b>选任意导弹/火箭/炸弹 → 复制该武器文件（改名加 <code>_user</code>）→ 挂到挂点。
      ① aces 新增武器文件；② aces 机体 WeaponSlots/weapon_presets 追加预设；③ char wpcost 追加 custom 条目。全部只进内存，装机才落盘。</div>
    <div class="toolbar"><input id="ha_q" placeholder="搜索弹药名" style="width:260px">
      <span class="hint" id="ha_cnt">读取全局弹药库…</span></div>
    <div id="ha_list" style="max-height:280px;overflow:auto"><div class="hint">读取中…</div></div>
    <div class="kv" style="margin-top:8px">
      <div><label>新 id（留空=源名_user）</label><input id="ha_id" style="width:100%"></div>
    </div>
    <div class="foot"><label class="hint" style="margin-right:auto;display:flex;gap:4px;align-items:center"
        title="${esc(I18N.t('ui.text.10929'))}"><input type="checkbox" id="ha_force"> ${esc(I18N.t('ui.text.10928'))}</label>
      <button class="ghost" data-close>取消</button><button class="primary" id="ha_go" disabled>复制并挂载</button></div>`;
  $('#dlg').classList.add('open');$('#dlg').classList.add('wide');$('#mask').classList.add('open');
  let sel=null, allItems=[];
  const CATS=AMMO_PICK_CATS;          // 吊舱/鱼雷/干扰弹各有自己的抽屉，不再全塞进「炸弹」
  const catOf=(cat,it)=>ammoPickCat(cat,it);
  /* 该挂点尺寸上限（原有弹药的最大长度）：超出→标红 + 弹确认，但**不再禁选**
     （2026-12-10 用户要求：允许选超限挂载 + 提示，穿模自负）。 */
  const _mhSlot=(slotIndex!=null)?((M.hardpoints||[]).find(h=>h.kind==='slot'&&h.index===slotIndex)||null):null;
  const slotMaxLen=_mhSlot?_mhSlot.maxLen:null;
  const forceOn=()=>{ const c=document.getElementById('ha_force'); return !!(c&&c.checked); };
  const overLen=it=>!forceOn() && slotMaxLen!=null && it && it.length!=null && it.length > slotMaxLen*1.02;
  const renderList=()=>{
    const q=($('#ha_q').value||'').trim().toLowerCase();
    const shown=allItems.filter(it=>!q || (it.name||'').toLowerCase().includes(q) || (it.stem||'').toLowerCase().includes(q));
    const boxes=CATS.map(c=>{
      const items=shown.filter(it=>it.cat===c.id);
      // 「玩家自制武器」分类常显，空的时候给一个入口
      if(!items.length){
        if(c.id==='mod') return `<details class="ammo-drawer" open><summary>${c.icon} ${c.cn} <span class="cnt">0 个</span></summary>
          <div class="hint" style="padding:6px 8px">还没有自制武器。<button class="sm" onclick="customWeaponDialog()">＋ 自制一件</button></div></details>`;
        return '';
      }
      const rows=items.map(it=>{
        // 尺寸上限：该挂点原有弹药的最大长度 → 超了标红 + 选中时确认（允许，不 disabled）
        const over = overLen(it);
        const st = (it.cat==='mod' && it.mountState)
          ? ` · <b style="color:${Number(it.mounted)>0?'var(--ok)':'var(--bad)'}">${esc(it.mountState)}</b>` : '';
        return `<div class="hp-pick${over?' over':''}"><button class="sm ${sel&&sel.blk===it.blk?'on':''}" data-pick="${esc(it.blk)}"${over?` title="${esc(I18N.t('ui.text.10031'))}"`:''}>${esc(it.name||it.stem)}</button>
          <span class="hint">${esc(it.categoryCn||'')} · ${esc(it.stem||'')}${it.length!=null?(' · 长 '+num(it.length)+'m'):''}${st}${over?` · <b style="color:var(--bad)">${esc(I18N.t('ui.text.10030',{t1:num(slotMaxLen)}))}</b>`:''}</span></div>`;
      }).join('');
      return `<details class="ammo-drawer" ${q?'open':''}>
        <summary>${c.icon} ${c.cn} <span class="cnt">${items.length} 个</span></summary>
        <div class="ammo-shells">${rows}</div></details>`;
    }).join('');
    setHtml('#ha_list', boxes||'<div class="hint">没有匹配的弹药</div>');
    $$('#ha_list details.ammo-drawer').forEach(dt=>{
      dt.querySelector('summary').addEventListener('click',e=>{e.stopPropagation();},true);
    });
    setText('#ha_cnt', `共 ${shown.length} 条`);
    $$('#ha_list button[data-pick]').forEach(b=>b.onclick=()=>{
      const it=allItems.find(x=>x.blk===b.dataset.pick);
      if(overLen(it) && !forceOn()){
        /* 允许但提示：超限挂载可能穿模，确认后才选中（原生 confirm 不是 DOM → 必须走 I18N.t）；
           勾选「强制挂载」时跳过该提示，直接放行。 */
        if(!confirm(I18N.t('ui.text.10028',{t1:num(slotMaxLen),t2:num(it.length)}))) return;
      }
      sel=it;
      $$('#ha_list button[data-pick]').forEach(x=>x.classList.toggle('on',x===b));
      $('#ha_go').disabled=!sel;
      warnMountWeight();
    });
  };
  api('/api/ammo-catalog').then(cat=>{
  // 目录结构里既有 {countries:[...]} 也有 {subs:[...]}（炸弹/吊舱是折叠组）。
  // 逐个分组取 countries 会整类漏掉（导弹/炸弹/吊舱全空，AIM-120 就是这样丢的）。
  // 改成通用遍历：凡带 blk 的对象都算一条弹药，结构怎么嵌套都能收全。
  allItems=[]; const seen=new Set();
  const walk=(o,cn)=>{
    if(!o||typeof o!=='object') return;
    if(Array.isArray(o)){ o.forEach(x=>walk(x,cn)); return; }
    if(o.blk){
      const key=String(o.blk).toLowerCase();
      if(key&&!seen.has(key)){
        seen.add(key);
        allItems.push({name:o.name||o.stem||'', stem:o.stem||'', blk:o.blk,
                       categoryCn:o.categoryCn||cn||'',
                       cat:o.mod?'mod':catOf(o.category||o.bulletType,o),
                       length:(o.rocket||{}).length||(o.bomb||{}).length||null,
                       mass:(o.rocket||{}).mass||(o.bomb||{}).mass||null,
                       mounted:o.mounted, mountState:o.mountState});
      }
      return;
    }
    const country=o.country||cn;
    for(const k in o) walk(o[k], country);
  };
  walk(cat.groups||[], '');
  renderList();
}).catch(e=>{setHtml('#ha_list','<div class="alert">弹药库读取失败：'+esc(e.message||e)+'</div>')});
  $('#ha_q').oninput=()=>renderList();
  $('#ha_go').onclick=async()=>{
    if(!sel){toast('先选一个弹药');return}
    const base=(sel.stem||'').replace(/\.blk$/i,'');
    const newId=$('#ha_id').value.trim()||(base+'_user');
    const j=await post('/api/save',{changes:[{kind:'hardpoint_add_ammo',unit:curUnit,blk:sel.blk,newId,slotIndex,force:forceOn()}]});
    const r0=(j.results||[])[0]||{};
    if(!j.ok||!r0.ok){ closeDlg(); toast('失败：'+esc(r0.error||j.error)); return; }
    // 从「预设编组」展开明细的「添加 → 自由挂载」进来时会带编组名：挂完必须把它写进该编组，
    // 否则综合图那个格子还是空的、游戏里也选不到（编组定义里没有这条 Weapon{slot,preset}）。
    if(groupName && slotIndex!=null && r0.presetName){
      try{
        await post('/api/save',{changes:[{kind:'preset_group_set_ammo',unit:curUnit,name:groupName,
          ammo:r0.newBlk||sel.blk, slot:slotIndex, preset:r0.presetName, delta:1}]});
      }catch(e){ toast('写进编组异常：'+esc((e&&e.message)||e),12000,true); }
    }
    closeDlg();
    appliedChanges++;updateDirtyBadge();
    toastUnitChange('已挂载 '+esc(newId)+(groupName?('　并加入编组 '+esc(groupName)):''));
    reloadAirPayload();
  };
}
function presetAddAmmoDialog(presetName, slotIndex){
  // 预设编组的挂载是三件套：slot(挂点 index) + preset(WeaponPreset 名) + ammo(wpcost 弹药 key)。
  // 扁平化的 customKeys 丢了 preset→ammo 的对应关系，所以用后端新增的 customPresets。
  // slotIndex 有值时只列「这个挂点」能挂的弹药（从综合图某个空格子点进来时），
  // 为空时才列全部挂点（从展开视图/编辑区进来）。
  const want = (slotIndex == null || slotIndex === '') ? null : String(slotIndex);
  const rows=[];
  (M.hardpoints||[]).filter(h=>h.kind==='slot' && (want===null || String(h.index)===want)).forEach(h=>{
    // 后端给了富信息（icon/cnName/blk），直接拿来画卡片；没有富信息时退回 customPresets 的裸 key。
    const opts = h.customAmmoOptions || [];
    if (opts.length) {
      opts.forEach(o=>{
        rows.push({slot:h.index, order:h.order, preset:o.preset, ammo:o.ammo, count:o.count,
                   icon:o.icon, cnName:o.cnName, categoryCn:o.categoryCn, blk:o.blk});
      });
    } else {
      const cp=h.customPresets||{};
      Object.keys(cp).forEach(pn=>{
        const ammo=cp[pn]||{};
        Object.keys(ammo).forEach(ak=>{
          rows.push({slot:h.index, order:h.order, preset:pn, ammo:ak, count:ammo[ak], icon:'', cnName:'', categoryCn:'', blk:''});
        });
      });
    }
  });
  if(!rows.length){ toast('该机的挂点没有可用的弹药清单（custom_presets 为空）'); return; }
  rows.sort((a,b)=>(a.order==null?1e9:a.order)-(b.order==null?1e9:b.order)||String(a.preset).localeCompare(String(b.preset)));
  // 标题是拼接句，i18n 的 DOM 扫描会按片段乱翻（日文实测出现「追加追加武装」且「给」没翻），
  // 所以整句走 I18N.t()，并给 h3 加 data-i18n-skip 防止二次翻译。
  const _title = (window.I18N && I18N.t)
      ? ((want !== null)
          ? I18N.t('ui.text.9960', {t1: presetName, t2: String(want)})
          : I18N.t('ui.text.9947', {t1: presetName}))
      : '';
  const _titleFallback = (want !== null)
      ? `给「${presetName}」在挂点 #${want} 添加挂载`
      : `给「${presetName}」添加挂载`;
  $('#dlg').innerHTML=`<h3 data-i18n-skip="1">${esc(_title || _titleFallback)}</h3>
    <div class="alert info">${want!==null?('只列出<b>挂点 #'+esc(want)+'</b> 能挂的弹药。'):''}每一行 = 挂点 + 弹药预设 + wpcost 弹药 key 三件套。挂点按物理顺序（左翼尖 → 右翼尖）排列。</div>
    <div class="toolbar"><input id="pa_q" placeholder="搜索挂点 / 弹药名" style="width:280px"><span class="hint" id="pa_cnt"></span></div>
    <div id="pa_list" style="max-height:340px;overflow:auto"></div>
    <div class="foot">${want!==null?`<button class="ghost" id="pa_free" title="从全局弹药库选任意弹药：复制武器文件（_user）并自动给该挂点补 WeaponPreset">从全局弹药库自由挂载…</button><span class="sp"></span>`:''}<button class="ghost" data-close>取消</button><button class="primary" id="pa_go" disabled>添加</button></div>`;
  $('#dlg').classList.add('open');$('#dlg').classList.add('wide');$('#mask').classList.add('open');
  let sel=null;
  const render=()=>{
    const q=($('#pa_q').value||'').trim().toLowerCase();
    const shown=[];
    rows.forEach((r,i)=>{
      const hay=(String(r.cnName||'')+' '+String(r.preset)+' '+String(r.ammo)+' #'+r.slot).toLowerCase();
      if(!q||hay.includes(q)) shown.push([i,r]);
    });
    const html=shown.map(([i,r])=>{
      const ico = r.icon ? `<img class="hp-pick-ico" src="/api/icon/${encodeURIComponent(r.icon)}" loading="lazy" alt="" onerror="this.style.visibility='hidden'">` : '';
      const sub = [('挂点 #'+r.slot), r.preset, r.ammo].filter(Boolean).join(' · ');
      return `<div class="hp-pick"><button class="sm ${sel===i?'on':''}" data-pa-pick="${i}" title="${esc(r.blk||r.ammo)}">
        ${ico}<span class="hp-pick-main">${esc(r.cnName||r.preset)}</span>${r.count>1?`<span class="hp-pick-cnt">×${r.count}</span>`:''}
      </button><span class="hint">${esc(sub)}</span></div>`;
    }).join('');
    setHtml('#pa_list', html||'<div class="hint">没有匹配项</div>');
    setText('#pa_cnt', `共 ${shown.length} / ${rows.length} 条`);
    $$('#pa_list button[data-pa-pick]').forEach(b=>b.onclick=()=>{
      sel=+b.dataset.paPick;
      $$('#pa_list button[data-pa-pick]').forEach(x=>x.classList.toggle('on',x===b));
      $('#pa_go').disabled=false;
    });
  };
  render();
  $('#pa_q').oninput=render;
  // 本挂点允许的清单里没有想要的弹药时，走旧版的「自由挂载」：
  // 从全局弹药库选任意弹药 → 复制武器文件（_user）→ 自动给该挂点补 WeaponPreset + wpcost custom 条目。
  const _freeBtn = $('#pa_free');
  if (_freeBtn) _freeBtn.onclick = () => {
    const si = (want!=null ? Number(want) : null);
    closeDlg();
    newHardpointAmmoDialog(si, presetName);
  };
  $('#pa_go').onclick=async()=>{
    if(sel==null){ toast('先选一行'); return; }
    const r=rows[sel];
    const j=await post('/api/save',{changes:[{kind:'preset_group_set_ammo',unit:curUnit,name:presetName,
      slot:r.slot, preset:r.preset, ammo:r.ammo, delta:1}]});
    closeDlg();
    if(j.ok){ appliedChanges++; updateDirtyBadge(); toast('已添加 挂点 #'+r.slot+' · '+esc(r.preset)); reloadAirPayload(); }
    else toast('失败：'+esc(j.results?.[0]?.error||j.error));
  };
}
function bindHardpoints(){
  // 加弹药 / 加挂架 / 换挂架弹 / 编组级按钮：统一改成**事件委托**（绑在 #tabbox 上，只绑一次）。
  // 逐元素 onclick 在矩阵重渲染（新增编组、加挂架、加弹）之后就失效了 → 表现为「点了没反应」。
  const _btb=$('#tabbox');
  if(_btb && !_btb.__hpBtnBound){
    _btb.__hpBtnBound=true;
    _btb.addEventListener('click', async ev=>{
      const el=(ev.target&&ev.target.closest)?ev.target.closest('#tabbox button'):null;
      if(!el||!_btb.contains(el)) return;
      // 本次渲染时已经逐元素绑过的按钮，交给它自己处理，避免同一次点击跑两遍
      if(el.onclick) return;
      const d=el.dataset||{};
      try{
        if(d.hpAdd!=null && d.hpAdd!==''){ newHardpointAmmoDialog(+d.hpAdd); return; }
        if(d.hpRack!=null && d.hpRack!==''){ newRackDialog(+d.hpRack, d.hpRackGroup||''); return; }
        if(d.rackSet){ rackSetAmmoDialog(d.rackSet); return; }
        if(d.hpReplIcon){ replaceAmmoDialog(d.hpReplIcon, d.slot, d.kind); return; }
        if(d.hpRepl){ replaceAmmoDialog(d.hpRepl, d.slot, d.kind||'preset'); return; }
        if(d.repl){ replaceAmmoDialog(d.repl, d.slot, d.kind); return; }
        if(d.hpAddPreset!=null && d.hpAddPreset!==''){ presetAddAmmoDialog(d.hpAddPreset, d.slot); return; }
        if(d.hpSetAmmo){
          const j=await post('/api/save',{changes:[{kind:'preset_group_set_ammo',unit:curUnit,name:d.hpSetAmmo,ammo:d.ammo,delta:Number(d.delta)||0,slot:d.slot,preset:d.preset}]});
          if(j.ok){appliedChanges++;updateDirtyBadge();toast((Number(d.delta)>0?'已增加':'已移除')+'弹药',4000);reloadAirPayload();}
          else toast('失败：'+esc(j.results?.[0]?.error||j.error));
          return;
        }
        if(d.hpAddMore){
          const j=await post('/api/save',{changes:[{kind:'preset_group_set_ammo',unit:curUnit,name:d.hpAddMore,ammo:d.ammo,delta:1,slot:d.slot,preset:d.preset}]});
          if(j.ok){appliedChanges++;updateDirtyBadge();toast('已增加弹药',4000);reloadAirPayload();}
          else toast('失败：'+esc(j.results?.[0]?.error||j.error));
          return;
        }
        // 编组级的「+ 弹药 / + 挂架」：后端 hardpoint_add_ammo 只按具体挂点(slotIndex)挂载，
        // 编组级传 null 会「文件复制了但没挂上」，所以这里明确引导到展开明细里按挂点操作。
        if(('hpAddP' in d) || ('hpRackP' in d)){
          toast('先点这个编组行首展开明细，再在具体挂点那一行点「添加 / 加挂架」',7000,true);
          return;
        }
      }catch(e){ toast('操作失败：'+esc((e&&e.message)||e),9000,true); }
    });
  }
  $$('#tabbox button[data-nest-rack]').forEach(btn=>btn.onclick=()=>nestRackDialog());
  $$('#tabbox button[data-hp-newgroup]').forEach(btn=>btn.onclick=async()=>{
    const n=((M.hardpoints||[]).filter(h=>h.kind==='preset').length)+1;
    const name=prompt('新预设编组名称：', 'preset_'+n);
    if(!name || !name.trim()) return;
    const j=await post('/api/save',{changes:[{kind:'preset_group_new',unit:curUnit,name:name.trim()}]});
    if(j.ok){appliedChanges++;updateDirtyBadge();toast('已新建预设编组 '+esc(name.trim()));reloadAirPayload();}
    else toast('失败：'+esc(j.results?.[0]?.error||j.error));
  });
  // 综合图：点预设名展开/折叠该行的明细。
  // 必须用**事件委托**绑在 #tabbox 上（只绑一次）：矩阵在「新增编组 / 加挂架 / 加弹」后
  // 会整体重渲染，逐元素 onclick 只能绑到当时存在的那些行 —— 重画之后（尤其是用户新建的
  // 编组）就「点了展不开」。委托绑在容器上，重渲染多少次都有效。
  const _tb=$('#tabbox');
  if(_tb && !_tb.__hpExpBound){
    _tb.__hpExpBound=true;
    _tb.addEventListener('click', ev=>{
      const el=(ev.target && ev.target.closest) ? ev.target.closest('[data-hp-expand]') : null;
      if(!el || !_tb.contains(el)) return;
      const tr=el.closest('tr.hp-mx-row');
      if(!tr) return;
      const exp=tr.nextElementSibling;
      if(exp && exp.classList.contains('hp-mx-exp')){
        exp.hidden=!exp.hidden;
        if(!exp.hidden){
          // 矩阵在 max-height:62vh 的滚动框里（.hp-mx-wrap）：展开**最后一行**时明细被挤在
          // 可视区外，看起来就像「点了没反应」。展开后把它滚进视野（block:nearest 不会乱跳）。
          try{ exp.scrollIntoView({block:'nearest'}); }catch(_){/* 老浏览器忽略 */}
        }
      }
    });
  }
  // 综合图：挂载格子悬停卡 + 点击换弹
  const _hpc=$('#hp-card');
  if(_hpc){
    $$('#tabbox .hp-mx-hit').forEach(td=>{
      td.addEventListener('mouseenter',()=>{
        const blk=td.dataset.hpBlk, n=Number(td.dataset.hpN)||1;
        _hpc.innerHTML=hpItemCardHtml(HP_INFO[blk],blk,n);
        _hpc.classList.add('show');
        const r=td.getBoundingClientRect();
        _hpc.style.left=Math.max(4,Math.min(r.right, window.innerWidth-_hpc.offsetWidth-10))+'px';
        _hpc.style.top=(r.bottom+6)+'px';
      });
      td.addEventListener('mouseleave',()=>_hpc.classList.remove('show'));
      td.addEventListener('click',()=>{ const blk=td.dataset.hpBlk; if(blk) replaceAmmoDialog(blk, td.dataset.hpPreset||'', 'preset'); });
    });
  }
  // 综合图：删一枚 / 加一枚（preset_group_set_ammo delta ±1）
  $$('#tabbox button[data-hp-set-ammo]').forEach(btn=>btn.onclick=async e=>{
    e.preventDefault(); e.stopPropagation();
    const j=await post('/api/save',{changes:[{kind:'preset_group_set_ammo',unit:curUnit,name:btn.dataset.hpSetAmmo,ammo:btn.dataset.ammo,delta:Number(btn.dataset.delta)||0,slot:btn.dataset.slot,preset:btn.dataset.preset}]});
    if(j.ok){appliedChanges++;updateDirtyBadge();toast((Number(btn.dataset.delta)>0?'已增加':'已移除')+'弹药',4000);reloadAirPayload();}
    else toast('失败：'+esc(j.results?.[0]?.error||j.error));
  });
  $$('#tabbox button[data-hp-add-more]').forEach(btn=>btn.onclick=async e=>{
    e.preventDefault(); e.stopPropagation();
    const j=await post('/api/save',{changes:[{kind:'preset_group_set_ammo',unit:curUnit,name:btn.dataset.hpAddMore,ammo:btn.dataset.ammo,delta:1,slot:btn.dataset.slot,preset:btn.dataset.preset}]});
    if(j.ok){appliedChanges++;updateDirtyBadge();toast('已增加弹药',4000);reloadAirPayload();}
    else toast('失败：'+esc(j.results?.[0]?.error||j.error));
  });
  // 综合图：空挂点添加（弹弹药库选一个，引用不复制）
  $$('#tabbox [data-hp-add-preset]').forEach(el=>el.onclick=e=>{
    e.stopPropagation();
    presetAddAmmoDialog(el.dataset.hpAddPreset, el.dataset.slot);
  });
  $$('#tabbox button[data-hp-clear]').forEach(btn=>btn.onclick=async()=>{
    const kind=btn.dataset.hpKind;
    const raw=btn.dataset.hpClear;
    const slotIndex=(kind==='slot') ? Number(raw) : null;
    const presetName=(kind==='preset') ? raw : null;
    const hp=(M.hardpoints||[]).find(x=>x.kind===kind && String(x.kind==='slot'?x.index:x.name)===String(raw));
    if(!hp){ toast('找不到这个挂点'); return; }
    const n=(hp.items||[]).length;
    if(!confirm(n?('删除整个预设编组（含 '+n+' 个挂载）？'):'删除这个空的预设编组？')) return;
    const changes=(hp.items||[]).map(it=>({kind:'hardpoint_remove_ammo',unit:curUnit,blk:it.blk,slotIndex,presetName}));
    if(!changes.length) changes.push({kind:'hardpoint_remove_ammo',unit:curUnit,blk:'',slotIndex,presetName});
    const j=await post('/api/save',{changes});
    if(j.ok){appliedChanges+=changeFieldCount(changes);updateDirtyBadge();toast('已删除预设编组',5000);reloadAirPayload();}
    else toast('失败：'+esc(j.results?.[0]?.error||j.error));
  });
  $$('#tabbox button[data-hp-del]').forEach(btn=>btn.onclick=async e=>{
    e.preventDefault(); e.stopPropagation();
    const blk=btn.dataset.hpDel;
    if(!blk){ toast('没有可删的挂载'); return; }
    const kind=btn.dataset.hpKind;
    const slotRaw=btn.dataset.hpSlot;
    const slotIndex=(kind==='slot') ? Number(slotRaw) : null;
    const presetName=(kind==='preset') ? slotRaw : null;
    if(!confirm('删除这个挂载？\n'+blk)) return;
    const j=await post('/api/save',{changes:[{kind:'hardpoint_remove_ammo',unit:curUnit,blk,slotIndex,presetName}]});
    if(j.ok){appliedChanges++;updateDirtyBadge();toast('已删除 '+esc(blk),5000);reloadAirPayload();}
    else toast('失败：'+esc(j.results?.[0]?.error||j.error));
  });
  $$('#tabbox button[data-repl]').forEach(btn=>btn.onclick=()=>{
    replaceAmmoDialog(btn.dataset.repl, btn.dataset.slot, btn.dataset.kind);
  });
  // 点「挂点格子」里的炸弹/导弹/挂架小图标 = 替换这个指定位置的挂载（summary 内，防 toggle）
  $$('#tabbox button[data-hp-repl-icon]').forEach(btn=>btn.onclick=e=>{
    e.preventDefault(); e.stopPropagation();
    replaceAmmoDialog(btn.dataset.hpReplIcon, btn.dataset.slot, btn.dataset.kind);
  });
  $$('#tabbox button[data-mod]').forEach(btn=>btn.onclick=()=>{
    modAmmoDialog(btn.dataset.mod);
  });
}
function replaceAmmoDialog(oldBlk, slot, kind){
  if(!oldBlk){ toast('缺 oldBlk'); return; }
  $('#dlg').innerHTML=`<h3>替换挂载</h3>
    <div class="alert info">把当前挂载 <code>${esc(oldBlk)}</code> 换成另一个弹药 / 挂架（改 Weapon.blk，不新建预设）。全部只进内存，装机才落盘。</div>
    <div class="toolbar"><input id="rp_q" placeholder="搜索弹药名" style="width:260px"><span class="hint" id="rp_cnt">读取全局弹药库…</span></div>
    <div id="rp_list" style="max-height:300px;overflow:auto"><div class="hint">读取中…</div></div>
    <div class="foot"><button class="ghost" data-close>取消</button><button class="primary" id="rp_go" disabled>替换</button></div>`;
  $('#dlg').classList.add('open');$('#dlg').classList.add('wide');$('#mask').classList.add('open');
  let sel=null, allItems=[];
  const CATS=AMMO_PICK_CATS;
  const catOf=(cat,it)=>ammoPickCat(cat,it);
  const renderList=()=>{
    const q=($('#rp_q').value||'').trim().toLowerCase();
    const shown=allItems.filter(it=>!q||(it.name||'').toLowerCase().includes(q)||(it.stem||'').toLowerCase().includes(q));
    const boxes=CATS.map(c=>{
      const items=shown.filter(it=>it.cat===c.id);
      // 「玩家自制武器」分类常显，空的时候给一个入口
      if(!items.length){
        if(c.id==='mod') return `<details class="ammo-drawer" open><summary>${c.icon} ${c.cn} <span class="cnt">0 个</span></summary>
          <div class="hint" style="padding:6px 8px">还没有自制武器。<button class="sm" onclick="customWeaponDialog()">＋ 自制一件</button></div></details>`;
        return '';
      }
      const rows=items.map(it=>{
        const st2 = (it.cat==='mod' && it.mountState)
          ? ` · <b style="color:${Number(it.mounted)>0?'var(--ok)':'var(--bad)'}">${esc(it.mountState)}</b>` : '';
        return `<div class="hp-pick"><button class="sm ${sel&&sel.blk===it.blk?'on':''}" data-pick="${esc(it.blk)}">${esc(it.name||it.stem)}</button>
          <span class="hint">${esc(it.categoryCn||'')} · ${esc(it.stem||'')}${it.length!=null?(' · 长 '+num(it.length)+'m'):''}${st2}</span></div>`;
      }).join('');
      return `<details class="ammo-drawer" ${q?'open':''}><summary>${c.icon} ${c.cn} <span class="cnt">${items.length} 个</span></summary><div class="ammo-shells">${rows}</div></details>`;
    }).join('');
    setHtml('#rp_list', boxes||'<div class="hint">没有匹配的弹药</div>');
    setText('#rp_cnt', `共 ${shown.length} 条`);
    $$('#rp_list button[data-pick]').forEach(b=>b.onclick=()=>{warnMountWeight();sel=allItems.find(x=>x.blk===b.dataset.pick);$$('#rp_list button[data-pick]').forEach(x=>x.classList.toggle('on',x===b));$('#rp_go').disabled=!sel;});
  };
  api('/api/ammo-catalog').then(cat=>{
    allItems=[];const seen=new Set();
    const _push=it=>{
      const key=(it.blk||it.stem||'').toLowerCase(); if(!key||seen.has(key))return; seen.add(key);
      allItems.push({name:it.name,stem:it.stem,blk:it.blk,categoryCn:it.categoryCn||'',
                     cat:(it.category==='mod')?'mod':catOf(it.category||it.bulletType,it),
                     length:(it.rocket||{}).length||(it.bomb||{}).length||null,
                     mounted:it.mounted, mountState:it.mountState});
    };
    const _walk=o=>{
      if(!o||typeof o!=='object') return;
      if(Array.isArray(o)){ o.forEach(_walk); return; }
      if(o.blk){ _push(o); return; }
      for(const k in o) _walk(o[k]);
    };
    _walk(cat.groups||[]);
    renderList();
  }).catch(e=>{setHtml('#rp_list','<div class="alert">弹药库读取失败：'+esc(e.message||e)+'</div>')});
  $('#rp_q').oninput=()=>renderList();
  $('#rp_go').onclick=async()=>{
    if(!sel){toast('先选一个弹药');return}
    const slotIndex=(kind==='slot') ? Number(slot) : null;
    const presetName=(kind==='preset') ? slot : null;
    const j=await post('/api/save',{changes:[{kind:'hardpoint_replace',unit:curUnit,oldBlk,newBlk:sel.blk,slotIndex,presetName}]});
    closeDlg();
    if(j.ok){appliedChanges++;updateDirtyBadge();toastUnitChange('已替换 → '+esc(sel.name||sel.stem));reloadAirPayload();}
    else toast('失败：'+esc(j.results?.[0]?.error||j.error));
  };
}
function rackSetAmmoDialog(rackBlk){
  if(!rackBlk){ toast('挂架 blk 为空'); return; }
  $('#dlg').innerHTML=`<h3>修改复合挂架引用的弹药</h3>
    <div class="alert info">改的是挂架文件 <code>${esc(rackBlk)}</code> 的 <code>blk</code> 字段——即挂架引用的弹药（挂架的子集）。
      不是新建预设，是<b>修改</b>。全部只进内存，装机才落盘。</div>
    <div class="toolbar"><input id="rs_q" placeholder="搜索弹药名" style="width:260px">
      <span class="hint" id="rs_cnt">读取全局弹药库…</span></div>
    <div id="rs_list" style="max-height:300px;overflow:auto"><div class="hint">读取中…</div></div>
    <div class="foot"><button class="ghost" data-close>取消</button><button class="primary" id="rs_go" disabled>修改引用</button></div>`;
  $('#dlg').classList.add('open');$('#dlg').classList.add('wide');$('#mask').classList.add('open');
  let sel=null, allItems=[];
  const CATS=AMMO_PICK_CATS;
  const catOf=(cat,it)=>ammoPickCat(cat,it);
  const renderList=()=>{
    const q=($('#rs_q').value||'').trim().toLowerCase();
    const shown=allItems.filter(it=>!q||(it.name||'').toLowerCase().includes(q)||(it.stem||'').toLowerCase().includes(q));
    const boxes=CATS.map(c=>{
      const items=shown.filter(it=>it.cat===c.id);
      // 「玩家自制武器」分类常显，空的时候给一个入口
      if(!items.length){
        if(c.id==='mod') return `<details class="ammo-drawer" open><summary>${c.icon} ${c.cn} <span class="cnt">0 个</span></summary>
          <div class="hint" style="padding:6px 8px">还没有自制武器。<button class="sm" onclick="customWeaponDialog()">＋ 自制一件</button></div></details>`;
        return '';
      }
      const rows=items.map(it=>{
        const st2 = (it.cat==='mod' && it.mountState)
          ? ` · <b style="color:${Number(it.mounted)>0?'var(--ok)':'var(--bad)'}">${esc(it.mountState)}</b>` : '';
        return `<div class="hp-pick"><button class="sm ${sel&&sel.blk===it.blk?'on':''}" data-pick="${esc(it.blk)}">${esc(it.name||it.stem)}</button>
          <span class="hint">${esc(it.categoryCn||'')} · ${esc(it.stem||'')}${it.length!=null?(' · 长 '+num(it.length)+'m'):''}${st2}</span></div>`;
      }).join('');
      return `<details class="ammo-drawer" ${q?'open':''}><summary>${c.icon} ${c.cn} <span class="cnt">${items.length} 个</span></summary><div class="ammo-shells">${rows}</div></details>`;
    }).join('');
    setHtml('#rs_list', boxes||'<div class="hint">没有匹配的弹药</div>');
    setText('#rs_cnt', `共 ${shown.length} 条`);
    $$('#rs_list button[data-pick]').forEach(b=>b.onclick=()=>{warnMountWeight();sel=allItems.find(x=>x.blk===b.dataset.pick);$$('#rs_list button[data-pick]').forEach(x=>x.classList.toggle('on',x===b));$('#rs_go').disabled=!sel;});
  };
  api('/api/ammo-catalog').then(cat=>{
    allItems=[];const seen=new Set();
    const _push=it=>{
      const key=(it.blk||it.stem||'').toLowerCase(); if(!key||seen.has(key))return; seen.add(key);
      allItems.push({name:it.name,stem:it.stem,blk:it.blk,categoryCn:it.categoryCn||'',
                     cat:(it.category==='mod')?'mod':catOf(it.category||it.bulletType,it),
                     length:(it.rocket||{}).length||(it.bomb||{}).length||null,
                     mounted:it.mounted, mountState:it.mountState});
    };
    const _walk=o=>{
      if(!o||typeof o!=='object') return;
      if(Array.isArray(o)){ o.forEach(_walk); return; }
      if(o.blk){ _push(o); return; }
      for(const k in o) _walk(o[k]);
    };
    _walk(cat.groups||[]);
    renderList();
  }).catch(e=>{setHtml('#rs_list','<div class="alert">弹药库读取失败：'+esc(e.message||e)+'</div>')});
  $('#rs_q').oninput=()=>renderList();
  $('#rs_go').onclick=async()=>{
    if(!sel){toast('先选一个弹药');return}
    const j=await post('/api/save',{changes:[{kind:'rack_set_ammo',unit:curUnit,rackBlk:rackBlk,ammoBlk:sel.blk}]});
    closeDlg();
    if(j.ok){appliedChanges++;updateDirtyBadge();toastUnitChange('已改挂架引用 → '+esc(sel.name||sel.stem));reloadAirPayload();}
    else toast('失败：'+esc(j.results?.[0]?.error||j.error));
  };
}
/* 单独入口「改挂架」：先选一个复合挂架，下一步换它引用的弹药。
   后端 rack_set_ammo 不做兼容性校验；改的是挂架文件本身，同型号挂架全局生效。 */
/* 一键套娃：①选挂架 ②选套娃次数 ③选目标导弹 → 后端 nest_rack 一次做完
   （逐层套容器 + 每挂点独立副本 + 新建编组 + wpcost 登记；不动原厂 default 编组）。 */
async function nestRackDialog(){
  const d=M||{};
  const slots=((d.hardpoints||[]).filter(h=>h.kind==='slot')||[]).map(h=>h.index).filter(x=>x!=null);
  if(!slots.length){ toast(I18N.t('ui.text.10720')); return; }
  let racks=[];
  try{
    const lib=await api('/api/rack-library');
    (lib.groups||[]).forEach(g=>(g.subs||[]).forEach(su=>(su.racks||[]).forEach(r=>racks.push(r))));
  }catch(e){}
  if(!racks.length){ toast(I18N.t('ui.text.10721')); return; }
  if(!AMMO_CAT){ try{ AMMO_CAT=await api('/api/ammo-catalog'); }catch(e){ AMMO_CAT=null; } }
  const ammos=[], seen={};
  const walk=o=>{
    if(!o||typeof o!=='object') return;
    if(Array.isArray(o)){ o.forEach(walk); return; }
    if(o.blk){
      const c=String(o.category||'');
      if((c==='rocket'||c.startsWith('missile')||c==='guided_bomb') && !seen[o.blk]){
        seen[o.blk]=1; ammos.push(o);
      }
    }
    (o.groups||[]).forEach(walk); (o.countries||[]).forEach(walk); (o.subs||[]).forEach(walk); (o.items||[]).forEach(walk);
  };
  walk(AMMO_CAT||{});
  if(!ammos.length){ toast(I18N.t('ui.text.10733')); return; }
  const rackOpts=racks.slice(0,600).map(r=>{const rn=wname(r.blk, r.categoryCn||r.name||r.blk.split('/').pop()); const mn=r.ref&&r.ref.blk?wname(r.ref.blk, r.ref.name||''):''; return `<option value="${esc(r.blk)}">${esc(rn)}${mn?' · '+esc(mn):''}（×${num(r.bullets||1)}）</option>`}).join('');
  const ammoOpts=ammos.slice(0,600).map(a=>`<option value="${esc(a.blk)}">${esc(wname(a.blk,a.name||a.stem||''))}</option>`).join('');
  $('#dlg').innerHTML=`<h3>${esc(I18N.t('ui.text.10723'))}</h3>
    <div class="alert info">${esc(I18N.t('ui.text.10730'))}</div>
    <div class="kv">
      <div style="grid-column:1/-1"><label>${esc(I18N.t('ui.text.10724'))}</label>
        <select id="nr_rack" style="width:100%">${rackOpts}</select></div>
      <div><label>${esc(I18N.t('ui.text.10725'))}</label>
        <input id="nr_layers" type="number" min="0" max="5" step="1" value="1"></div>
      <div style="grid-column:1/-1"><label>${esc(I18N.t('ui.text.10726'))}</label>
        <select id="nr_ammo" style="width:100%">${ammoOpts}</select></div>
      <div style="grid-column:1/-1"><label>${esc(I18N.t('ui.text.10727'))}</label>
        <input id="nr_group" style="width:100%" placeholder="zz_taowa_1"></div>
      <div style="grid-column:1/-1"><label class="rwr-switch"><input type="checkbox" id="nr_all" checked> ${esc(I18N.t('ui.text.10729'))}</label>
        <label style="margin-top:6px;display:block">${esc(I18N.t('ui.text.10728'))}</label>
        <input id="nr_slots" style="width:100%;margin-top:4px" placeholder="${esc(slots.join(','))}"></div>
    </div>
    <div class="foot"><button class="ghost" data-close>取消</button>
      <button class="primary" id="nr_go">${esc(I18N.t('ui.text.10731'))}</button></div>`;
  $('#dlg').classList.add('open'); $('#mask').classList.add('open');
  $$('#dlg button[data-close]').forEach(b=>b.onclick=closeDlg);
  const all=$('#nr_all'), slotInp=$('#nr_slots');
  const syncAll=()=>{ slotInp.disabled=!!all.checked; if(all.checked) slotInp.value=slots.join(','); };
  all.onchange=syncAll; syncAll();
  $('#nr_layers').oninput=()=>{ const g=$('#nr_group'); if(g && !g.value.trim()) g.placeholder='zz_taowa_'+($('#nr_layers').value||0); };
  $('#nr_go').onclick=async()=>{
    const rackBlk=$('#nr_rack').value, ammoBlk=$('#nr_ammo').value;
    const layers=parseInt($('#nr_layers').value||'0',10)||0;
    if(layers<0||layers>5){ toast(I18N.t('ui.text.10734')); return; }
    let picked=slots;
    if(!all.checked){
      picked=String(slotInp.value||'').split(/[,\s]+/).map(x=>parseInt(x,10)).filter(x=>!isNaN(x)&&slots.includes(x));
      if(!picked.length){ toast(I18N.t('ui.text.10735')); return; }
    }
    const groupName=($('#nr_group').value||'').trim()||('zz_taowa_'+layers);
    const btn=$('#nr_go'); btn.disabled=true;
    try{
      const j=await post('/api/save',{changes:[{kind:'nest_rack',unit:curUnit,rackBlk,ammoBlk,layers,slots:picked,groupName}]});
      const r=(j.results||[])[0]||{};
      if(!j.ok||r.ok===false){ toast(I18N.t('ui.text.10736')+esc(r.error||j.error||''),12000,true); btn.disabled=false; return; }
      appliedChanges++;
      closeDlg();
      toast(I18N.t('ui.text.10722',{t1:r.group||groupName,t2:r.perSlotTotal||0,t3:picked.length,t4:r.total||0}),14000);
      await reloadAirPayload();
    }catch(e){ toast(I18N.t('ui.text.10736')+esc((e&&e.message)||e),12000,true); btn.disabled=false; }
  };
}

/* 爆反装饰装甲：把装饰品（attachable）的 DamageParts 换成真 ERA 防护字段，
   并注册进 attachable.blk + lang（后端 kind era_armor_decor）。
   「一次贴 N 块」用于绕开客户端 8 槽上限（native get_max_num_attachables_slots，脚本改不动）。 */
async function eraArmorDecorDialog(){
  let items = [];
  try{
    const j = await api('/api/attachables');
    items = (j && j.items) || [];
  }catch(e){}
  if(!items.length){ toast(I18N.t('ui.text.10749')); return; }
  // 优先列「其它/装饰类」的、以及名字里带 era/armor 的
  const pref = items.filter(x => /era|armor|reactive/i.test(x.id) || x.category === 'other');
  const list = (pref.length ? pref : items).slice(0, 400);
  const opts = list.map(x => `<option value="${esc(x.id)}"${x.id === 'decor_era_kontakt_1' ? ' selected' : ''}>${esc(x.id)}（limit ${x.limit ?? '—'}${x.hideUntilUnlocked ? ' · 未解锁' : ''}）</option>`).join('');
  $('#dlg').innerHTML = `<h3>${esc(I18N.t('ui.text.10740'))}</h3>
    <div class="alert info">${esc(I18N.t('ui.text.10745'))}</div>
    <div class="kv">
      <div style="grid-column:1/-1"><label>${esc(I18N.t('ui.text.10741'))}</label>
        <select id="ed_src" style="width:100%">${opts}</select></div>
      <div><label>${esc(I18N.t('ui.text.10742'))}</label>
        <input id="ed_multi" type="number" min="1" max="64" step="1" value="3"></div>
      <div><label>${esc(I18N.t('ui.text.10744'))}</label>
        <input id="ed_limit" type="number" min="1" step="1" value="30"></div>
      <div style="grid-column:1/-1"><label>${esc(I18N.t('ui.text.10743'))}</label>
        <input id="ed_label" style="width:100%" value="ERA Kontakt-1 (armored)"></div>
      <div><label>KE mm</label><input id="ed_ke" value="120"></div>
      <div><label>CE mm</label><input id="ed_ce" value="450"></div>
      <div><label>hp</label><input id="ed_hp" value="250"></div>
      <div><label>mass kg</label><input id="ed_mass" value="45"></div>
    </div>
    <div class="foot"><button class="ghost" data-close>取消</button>
      <button class="primary" id="ed_go">${esc(I18N.t('ui.text.10746'))}</button></div>`;
  $('#dlg').classList.add('open'); $('#mask').classList.add('open');
  $$('#dlg button[data-close]').forEach(b => b.onclick = closeDlg);
  $('#ed_go').onclick = async () => {
    const src = $('#ed_src').value;
    const multi = parseInt($('#ed_multi').value || '1', 10) || 1;
    const limit = parseInt($('#ed_limit').value || '30', 10) || 30;
    const label = ($('#ed_label').value || '').trim() || 'ERA Kontakt-1 (armored)';
    const numOr = (id, dft) => { const v = parseFloat($('#' + id).value); return isNaN(v) ? dft : v; };
    const btn = $('#ed_go'); btn.disabled = true;
    try{
      const j = await post('/api/save', {changes: [{
        kind: 'era_armor_decor', unit: curUnit, srcId: src, multi, limit, label,
        ke: numOr('ed_ke', 120), ce: numOr('ed_ce', 450),
        hp: numOr('ed_hp', 250), mass: numOr('ed_mass', 45)
      }]});
      const r = (j.results || [])[0] || {};
      if(!j.ok || r.ok === false){
        toast(I18N.t('ui.text.10748') + esc(r.error || j.error || ''), 12000, true);
        btn.disabled = false; return;
      }
      appliedChanges++;
      closeDlg();
      toast(I18N.t('ui.text.10747', {t1: r.newId || src + '_armor', t2: r.multi || multi, t3: label}), 16000);
      try{ await reloadAmmo(); }catch(e){}
    }catch(e){
      toast(I18N.t('ui.text.10748') + esc((e && e.message) || e), 12000, true);
      btn.disabled = false;
    }
  };
}

async function rackEditDialog(){
  $('#dlg').innerHTML=`<h3>改挂架 · 换挂架上的弹药</h3>
    <div class="alert info">选一个复合挂架（<code>gamedata/weapons/containers/*.blk</code>）→ 下一步选它要挂的弹药。
      <b>不做兼容性校验</b>（想挂什么都行）；改的是<b>挂架文件本身</b>，同型号挂架全局生效。只进内存，装机才落盘。</div>
    <div class="toolbar"><input id="cwr_q" placeholder="搜索挂架名 / 当前引用武器" style="width:280px">
      <span class="hint" id="cwr_cnt"></span></div>
    <div id="cwr_list" style="max-height:340px;overflow:auto"><div class="hint">读取挂架库…</div></div>
    <div class="foot"><button class="ghost" data-close>取消</button>
      <button class="primary" id="cwr_go" disabled>下一步：换弹药</button></div>`;
  $('#dlg').classList.add('open');$('#dlg').classList.add('wide');$('#mask').classList.add('open');
  let racks=[], sel=null;
  const render=()=>{
    const q=($('#cwr_q').value||'').trim().toLowerCase();
    const shown=racks.filter(r=>!q
      || String(r.blk||'').toLowerCase().includes(q)
      || String(r.name||'').toLowerCase().includes(q)
      || String((r.ref&&r.ref.blk)||'').toLowerCase().includes(q));
    const html=shown.map(r=>{
      const cur=(r.ref&&r.ref.blk)?(wname(r.ref.blk,r.ref.blk)||String(r.ref.blk).split('/').pop()):'（未引用）';
      return `<div class="hp-pick"><button class="sm ${sel===r?'on':''}" data-cwr-pick="${racks.indexOf(r)}" title="${esc(r.blk||'')}">${esc(wname(r.name,r.name))}</button>
        <span class="hint">×${num(r.bullets)} · 现引用 ${esc(cur)}</span></div>`;
    }).join('');
    setHtml('#cwr_list', html||'<div class="hint">没有匹配的挂架</div>');
    setText('#cwr_cnt', `共 ${shown.length} / ${racks.length} 个挂架`);
    $$('#cwr_list button[data-cwr-pick]').forEach(b=>b.onclick=()=>{
      sel=racks[+b.dataset.cwrPick];
      $$('#cwr_list button[data-cwr-pick]').forEach(x=>x.classList.toggle('on',x===b));
      $('#cwr_go').disabled=false;
    });
  };
  try{
    const lib=await api('/api/rack-library');
    racks=[];
    (lib.groups||[]).forEach(g=>(g.subs||[]).forEach(s=>(s.racks||[]).forEach(r=>racks.push(r))));
  }catch(e){
    setHtml('#cwr_list','<div class="alert">挂架库读取失败：'+esc(e.message||e)+'</div>');
    return;
  }
  render();
  $('#cwr_q').oninput=render;
  $('#cwr_go').onclick=()=>{
    if(!sel){ toast('先选一个挂架'); return; }
    const _blk=sel.blk;
    closeDlg();
    // 第二步复用「修改复合挂架引用的弹药」那个弹窗（它本来就不做兼容性校验）
    rackSetAmmoDialog(_blk);
  };
}
/* 「修改」：原地弹窗显示该弹药的编辑器（导弹 / 炸弹），应用时只收集本弹窗里的输入 */
async function modAmmoDialog(blk){
  if(!blk){ toast('缺 blk'); return; }
  let w=null;
  const stem=(blk.split('/').pop()||'').replace(/\.blk$/i,'').toLowerCase();
  try{
    const m=await api('/api/ammo/'+encodeURIComponent(curUnit));
    const ws=(m&&!m.error)?(m.weapons||[]):[];
    w=ws.find(x=>(x.path||'').toLowerCase()===blk.toLowerCase())
      ||ws.find(x=>((x.path||'').split('/').pop()||'').replace(/\.blk$/i,'').toLowerCase()===stem)
      ||null;
  }catch(e){}
  if(!w){
    $('#dlg').innerHTML=`<h3>修改弹药参数</h3>
      <div class="alert">找不到 <code>${esc(blk)}</code> 的完整参数（可能是刚挂的新文件，或属于其它载具）。
        可到「弹药」页找到它再改。</div>
      <div class="foot"><button class="ghost" data-close>关闭</button></div>`;
    $('#dlg').classList.add('open');$('#mask').classList.add('open');
    $$('#dlg button[data-close]').forEach(b=>b.onclick=closeDlg);
    return;
  }
  const isBomb=!!w.bomb&&!w.rocket;
  $('#dlg').innerHTML=`<h3>修改弹药参数 · <span class="mono">${esc(blk)}</span></h3>
    <div class="alert info">改的是武器文件本身（同型号共享）。点「应用修改」只写进内存，装机才落盘。</div>
    <div id="mod_body">${isBomb?bombEditorHtml(w):missileEditorHtml(w)}</div>
    <div class="foot"><button class="ghost" data-close>关闭</button><button class="primary" id="mod_go">应用修改</button></div>`;
  $('#dlg').classList.add('open');$('#dlg').classList.add('wide');$('#mask').classList.add('open');
  $('#mod_go').onclick=async()=>{
    const ch=[];
    const rk={};
    $$('#mod_body input[data-rk], #mod_body select[data-rk]').forEach(inp=>{
      if(inp.value===inp.dataset.orig||inp.value.trim()==='') return;
      rk[inp.dataset.blk]=rk[inp.dataset.blk]||{kind:'rocket',blk:inp.dataset.blk,fields:{}};
      rk[inp.dataset.blk].fields[inp.dataset.rk]=inp.value;
    });
    Object.values(rk).forEach(x=>ch.push({...x,unit:curUnit}));
    const bk={};
    $$('#mod_body input[data-bk], #mod_body select[data-bk]').forEach(inp=>{
      if(inp.value===inp.dataset.orig||inp.value.trim()==='') return;
      bk[inp.dataset.blk]=bk[inp.dataset.blk]||{kind:'bomb',blk:inp.dataset.blk,fields:{}};
      bk[inp.dataset.blk].fields[inp.dataset.bk]=inp.value;
    });
    Object.values(bk).forEach(x=>ch.push({...x,unit:curUnit}));
    if(!ch.length){ toast('没有改动'); return; }
    const j=await post('/api/save',{changes:ch});
    closeDlg();
    if(j.ok){appliedChanges+=changeFieldCount(ch);updateDirtyBadge();toast('已应用 '+changeFieldCount(ch)+' 项修改',5000);reloadAirPayload();}
    else toast('失败：'+esc(j.results?.[0]?.error||j.error));
  };
}
function newRackDialog(slotIndex, groupName){
  const slotLabel = slotIndex==null ? '（预设挂点）' : slotIndex;
  $('#dlg').innerHTML=`<h3>给挂点 ${esc(String(slotLabel))} 新增复合挂架</h3>
    <div class="alert info">从挂架库（<code>gamedata/weapons/containers/*.blk</code>）选一个容器 →
      复制容器文件（改名 <code>_user</code>）→ 挂到挂点 ${esc(String(slotLabel))}。
      被引用的原版炸弹/导弹<b>不复制</b>（保持引用）；挂架阻力 dragCx 在挂点视图里另行编辑。
      全部只进内存，装机才落盘。</div>
    <div class="toolbar"><input id="rk_q" placeholder="搜索挂架名 / 引用武器" style="width:280px">
      <span class="hint" id="rk_total"></span></div>
    <div id="rk_groups"><div class="hint">正在同步数据中…（首次需解析游戏数据，之后秒开）</div></div>
    <div class="foot"><button class="ghost" data-close>取消</button>
      <button class="primary" id="rk_go" disabled>创建并挂载</button></div>`;
  $('#dlg').classList.add('open');$('#dlg').classList.add('wide');$('#mask').classList.add('open');
  const state={lib:null, sel:null};
  const renderSel=()=>{
    const r=state.sel;
    $('#rk_go').disabled=!r;
  };
  const loadRacks=async(retry)=>{
    $('#rk_groups').innerHTML='<div class="hint">正在同步数据中…（首次需解析游戏数据，之后秒开）</div>';
    let lib;
    try{ lib=await api('/api/rack-library'); }
    catch(e){
      $('#rk_groups').innerHTML='<div class="alert">挂架库读取失败：'+esc(e.message||e)+
        ' <button class="sm" id="rk_retry">重试</button></div>';
      const rb=$('#rk_retry'); if(rb) rb.onclick=()=>loadRacks();
      return;
    }
    state.lib=lib;
    if(lib.error){
      $('#rk_groups').innerHTML='<div class="alert">'+esc(lib.error)+
        ' <button class="sm" id="rk_retry">重试</button></div>';
      const rb=$('#rk_retry'); if(rb) rb.onclick=()=>loadRacks();
      return;
    }
    if($('#rk_total')) $('#rk_total').textContent='共 '+(lib.total??0)+' 个挂架';
    const rackChip=r=>{
      const refCn = r.ref && r.ref.blk ? (wname(r.ref.blk, '') || r.ref.name || '') : '';
      const cnLabel = refCn ? `${refCn}${r.bullets?(' ×'+num(r.bullets)):''}` : '';
      const showName = cnLabel || wname(r.name, r.name);
      // 挂架/吊舱图标：服务端按「引用弹药 iconType → 挂架类型通用图标」补好了，取不到就是占位图
      const rico = r.icon || (r.ref&&r.ref.icon) || 'weap_pod';
      return `<button class="chip amchip rkchip" data-rack="${esc(JSON.stringify(r))}"
      title="${esc(r.mesh||'')} · ×${num(r.bullets)} · 挂架dragCx ${r.dragCx!=null?num(r.dragCx):'—'} · 引用 ${esc(r.ref&&r.ref.blk||'')}（dragCx ${(r.ref&&r.ref.dragCx!=null)?num(r.ref.dragCx):'—'}）">
      <img class="hp-ico" src="/api/icon/${encodeURIComponent(rico)}" loading="lazy" alt=""
        onerror="this.style.visibility='hidden'">${esc(showName)}</button>`;
    };
    const groups=(lib.groups||[]).map(g=>{
      const subs=(g.subs||[]).map(s=>{
        const racks=(s.racks||[]).map(rackChip).join('');
        return `<details class="ammo-drawer rk-sub ${esc(s.id)}" open>
          <summary>${esc(s.cn)} <span class="cnt">${s.count} 个</span></summary>
          <div class="ammo-shells">${racks||'<span class="hint">（无）</span>'}</div></details>`;
      }).join('');
      return `<details class="ammo-drawer rk-purpose ${esc(g.id)}" ${g.id!=='other'?'open':''}>
        <summary>${esc(g.cn)} <span class="cnt">${g.count} 个</span></summary>
        <div class="ammo-shells">${subs||'<span class="hint">（无）</span>'}</div></details>`;
    }).join('');
    $('#rk_groups').innerHTML=groups||'<div class="hint">挂架库为空</div>';
    $$('#rk_groups .rkchip').forEach(b=>b.onclick=()=>{
      state.sel=JSON.parse(b.dataset.rack);
      $$('#rk_groups .rkchip').forEach(x=>x.classList.toggle('on',x===b));
      renderSel();
    });
  };
  loadRacks();
  $('#rk_q').oninput=()=>{
    const q=$('#rk_q').value.trim().toLowerCase();
    $$('#rk_groups .rkchip').forEach(b=>{b.style.display=(!q||b.dataset.rack.toLowerCase().includes(q))?'':'none'});
    // 搜索后隐藏空的小类/大类
    $$('#rk_groups .rk-sub, #rk_groups .rk-purpose').forEach(d=>{
      const vis=[...d.querySelectorAll('.rkchip')].some(b=>b.style.display!=='none');
      d.style.display=vis?'':'none';
    });
  };
  $('#rk_go').onclick=async()=>{
    const r=state.sel; if(!r){toast('先选一个挂架');return}
    const newId=r.name+'_user';
    const j=await post('/api/save',{changes:[{kind:'hardpoint_add_ammo',unit:curUnit,blk:r.blk,newId,slotIndex}]});
    const res=(j.results||[])[0]||{};
    if(!j.ok||!res.ok){ closeDlg(); toast('失败：'+esc(res.error||j.error)); return; }
    // 关键：hardpoint_add_ammo 只往挂点塞 slot 级 WeaponPreset，不写进任何「预设编组」——
    // 那样综合图那个格子还是空的、游戏里也选不到这一发。从编组展开明细点进来的（带 groupName）
    // 就顺手把它加进该编组，这样工具里立刻能看到预览。
    if(groupName && slotIndex!=null){
      const _nid=String(res.presetName||res.newId||newId);
      const newBlk=String(r.blk).replace(/\/[^/]+$/, '/'+_nid+'.blk');
      try{
        const j2=await post('/api/save',{changes:[
          {kind:'preset_group_set_ammo',unit:curUnit,name:groupName,ammo:newBlk,delta:1,slot:slotIndex,preset:_nid},
          {kind:'preset_group_link',unit:curUnit,group:groupName,slot:slotIndex,preset:_nid}
        ]});
        const _bad=(j2.results||[]).find(x=>x && x.ok===false);
        if(!j2.ok||_bad) toast('已挂到挂点，但写进编组失败：'+esc((_bad&&_bad.error)||j2.error||'未知原因'),14000,true);
      }catch(e){ toast('写进编组异常：'+esc((e&&e.message)||e),14000,true); }
    }
    closeDlg();
    appliedChanges++;updateDirtyBadge();
    toastUnitChange('已挂载 '+esc(newId)+(groupName?('　并加入编组 '+esc(groupName)):''));
    reloadAirPayload();
  };
}
async function reloadAirPayload(){
  AMMO_CAT=null;           // 挂载/删除会改 wpcost 挂载账本 → 弹药目录里的「已挂载」状态要重拉
  RACK_LIB=null;           // 新建/改挂架会改容器清单 → 「加挂架」列表必须重拉，否则看不到新挂架
  const m=await api('/api/ammo/'+encodeURIComponent(curUnit));
  if(!m.error){M=m;renderTab()}
}
/* ---- 干扰物发射器（countermeasure_*.blk 标量，同型号共享；口径/长度在 bullet/rocket 子块） */
const CM_TIPS={
  bullets:'发射器本身的干扰物总数（热焰弹+箔条，Int）。各挂点配额另看下方 mounts',
  bulletsCluster:'每簇发射数量（Int）。chaff_only=0 / split_launcher=1',
  shotFreq:'发射频率（Float，发/秒）。实测 countermeasure_* = 100',
  dragCx:'空气阻力系数（Float）。越小飞得越远',
  mass:'发射器质量（Float，kg）',
  reloadTime:'装填时间（Float，秒）。实测 48.0',
  caliber:'口径（bullet[0]/rocket/caliber，单位 m）。普通 0.026m(26mm) ↔ 大口径 0.05m(50mm)',
  length:'长度（bullet[0]/rocket/length，单位 m）。普通 0.08 ↔ 大口径 0.2',
};
/* 口径单位换算：存储用 m（bullet[0]/rocket/caliber），界面按 mm 显示（×1000）。 */
const CM_CAL_FACTOR=1000;
const cmCalShow=v=>(v===null||v===undefined||v==='')?'':Math.round(v*CM_CAL_FACTOR*1000)/1000;
const cmCalStore=v=>(v===null||v===undefined||String(v).trim()==='')?null:(parseFloat(v)/CM_CAL_FACTOR);
function cmKindOf(name){
  return String(name||'').toLowerCase().includes('large')?'大口径干扰弹':'干扰弹';
}
function countermeasureHtml(c){
  const s=c.summary||{};
  const kind=cmKindOf(c.name);
  const fld=(key,label,int,unit)=>{
    const v=num(s[key]);
    return `<div><label title="${esc(CM_TIPS[key]||label)}">${esc(label)}${unit?` <span class="hint">(${unit})</span>`:''}</label>
      <input data-cm="${key}" data-cm-blk="${esc(c.blk)}" data-link="cm|${esc(c.blk)}|${key}" ${int?'data-int="1"':''} value="${v}" data-orig="${v}" placeholder="无"></div>`;
  };
  const mounts=(c.mounts||[]).map(mt=>
    `<span class="tag">挂点 ${mt.slotIndex!=null?mt.slotIndex:'—'}${mt.tier!=null?` tier ${mt.tier}`:''}${mt.preset?` · ${esc(mt.preset)}`:''}${mt.external?' · 外挂':''} 配额 ${num(mt.bullets)}</span>`).join('');
  const calMm=cmCalShow(s.caliber);
  const lenM=num(s.length);
  return `<div class="agrp">
    <div class="agrp-head"><b class="mono">${esc(wname(c.name,kind))}</b>
      ${kind==='大口径干扰弹'?'<span class="tag q">大口径干扰弹</span>':'<span class="tag">干扰弹</span>'}
      ${c.exists?'<span class="tag ok">已找到</span>':'<span class="tag bad">文件缺失</span>'}
      <span class="tag bad">全局生效</span>
      <span class="sp"></span>
      <span class="hint mono">${esc(c.path||c.blk)}</span></div>
    ${c.error?`<div class="hint" style="margin:4px 0">解析失败：${esc(c.error)}</div>`:''}
    <div class="kv">
      ${fld('bullets','数量 bullets（热焰弹+箔条）',true)}
      ${fld('bulletsCluster','每簇 bulletsCluster',true)}
      ${fld('shotFreq','发射频率 shotFreq',false,'发/秒')}
      ${fld('dragCx','阻力系数 dragCx',false)}
      ${fld('mass','质量 mass',false,'kg')}
      ${fld('reloadTime','装填时间 reloadTime',false,'s')}
      <div><label title="${esc(CM_TIPS.caliber)}">口径 caliber <span class="hint">(mm)</span></label>
        <input data-cm="caliber" data-cm-blk="${esc(c.blk)}" data-cm-mm="1" value="${calMm}" data-orig="${calMm}" placeholder="无"></div>
      <div><label title="${esc(CM_TIPS.length)}">长度 length <span class="hint">(m)</span></label>
        <input data-cm="length" data-cm-blk="${esc(c.blk)}" value="${lenM}" data-orig="${lenM}" placeholder="无"></div>
    </div>
    <div class="hint" style="margin-top:6px">该机挂载配额（只读）：${mounts||'（无挂载引用）'}</div>
  </div>`;
}
function countermeasuresHtml(m){
  const cms=(m&&m.countermeasures)||[];
  if(!cms.length) return '<div class="hint">该机没有干扰物发射器（countermeasure_*.blk）。</div>';
  const order=cms.slice().sort((a,b)=>{
    const ka=cmKindOf(a.name)==='大口径干扰弹'?1:0;
    const kb=cmKindOf(b.name)==='大口径干扰弹'?1:0;
    return ka-kb||a.name.localeCompare(b.name);
  });
  return order.map(countermeasureHtml).join('');
}
function renderAirPayload(){
  if(!loadAirThen(renderAirPayload)) return;
  const d=AIR;
  const renderBody=()=>{
    $('#tabbox').innerHTML=airHeadHtml(d)+
      hardpointsHtml(M,d)+
      loadoutLimitHtml(d)+
      `<div class="card"><h3>干扰物发射器 · 热焰弹/箔条 <span class="sub">countermeasure_*.blk（发射器文件，同型号共享）</span></h3>
      <div class="alert info"><b class="tag bad">改发射器文件 = 全局生效</b>（同型号共享）。
        各字段含义<b>悬停在输入框上</b>看 tooltip；<b>普通</b> ↔ <b>大口径</b>（发射器名含 <code>large</code>）已自动标注排序。</div>
      <div class="alert warn">${esc(I18N.t('ui.text.10921'))}</div>
      ${countermeasuresHtml(M)}</div>`+
      `<div class="card"><h3>挂载预设 · 挂点分组 / 质量 <span class="sub">来源 char/config/wpcost.blk → units/${esc(d.unit)}/weapons</span></h3>
      <div class="alert info">只列<b>实际生效</b>字段：<code>weaponmask</code>（挂点分组，决定预设能挂哪些挂点）、挂载质量（影响飞行性能）。
      经济/备弹组数已折叠，点开可改。</div>
      ${payloadHtml(d.payload)}</div>`;
    bindAmmo();
    bindHardpoints();
    bindLoadoutLimit();
    renderHardpointMap(curUnit,M.hardpoints||[]);
  };
  if(!M){
    const _uid=curUnit, _seq=_openSeq;
    $('#tabbox').innerHTML='<div class="hint">读取机炮/挂点数据中…</div>';
    api('/api/ammo/'+encodeURIComponent(_uid)).then(m=>{
      if(_seq!==_openSeq || curUnit!==_uid) return;      // B2 同源：切走了就别回填
      if(m && m.error){
        toast('机炮读取失败：'+esc(m.error));
        if(!AIR) return;
        M={name:AIR.name,unit:AIR.unit,kind:'air',weapons:[],cannons:[],hardpoints:[],wpcostKey:null};
      }else if(m && m.unit && String(m.unit)!==String(curUnit)) return;
      else M=m;
      renderBody();
    }).catch(e=>{ if(_seq!==_openSeq||curUnit!==_uid) return; toast('机炮读取失败：'+esc((e&&e.message)||e),8000,true); });
    return;
  }
  renderBody();
}
/* 飞机发动机与质量（FM blk 的 EngineN/Main + Mass）——坦克的 VehiclePhys/engine 飞机没有 */
function airEngineHtml(d){
  const box=d.engines||{}, e=box.engines||[], ms=box.mass||{};
  if(!e.length && !Object.keys(ms).length) return '';
  const F=[['power','功率 Power',null],['rpmNom','额定转速 RPMNom',null],
           ['rpmMax','最大转速 RPMMax',null],['rpmMaxAllowed','允许超转 RPMMaxAllowed',null],
           ['thrustMax0','静态推力 N（ThrustMax0）',null],['fuelFull','满油门油耗',null]];
  // P1-2：srcName 才是 FM 里真正存参数的键（类型式 = EngineType0，Engine0 只是空实例）。
  // 第三段带 srcName，collectChanges 才能把它传回后端，否则永远写 Engine0/Main（改了不生效）。
  const engRows=e.map(x=>{
    const src=x.srcName||x.name;
    const tag=(src!==x.name)?` <span class="sub">写 ${esc(src)}</span>`:'';
    return `<details class="fold" open><summary>${esc(x.name)}${tag}</summary><div class="kv">`+
      F.map(([k,cn,ti])=>`<div><label title="${esc(ti||cn)}">${esc(cn)}</label><input data-aeng="${esc(x.name)}|${k}|${esc(src)}" value="${num(x[k])}" data-orig="${num(x[k])}"></div>`).join('')+
      `</div></details>`;
  }).join('');
  const MC={EmptyMass:'空重 kg',Takeoff:'起飞重量 kg',MaxFuelMass0:'满油质量 kg',OilMass:'滑油质量 kg'};
  const massRows=Object.keys(MC).filter(f=>ms[f]!=null).map(f=>
    `<div><label>${MC[f]}</label><input data-amass="${f}" value="${num(ms[f])}" data-orig="${num(ms[f])}"></div>`).join('');
  return `<div class="card"><h3>发动机与质量 <span class="sub">来源 ${esc(d.fmBlk||('flightmodels/fm/'+(d.unit||'')+'.blk'))}</span>
    <button class="sm" onclick="airAutoTw()" title="输入目标推重比 T/W，根据选定的模式自动缩放发动机推力/功率或质量（联动结果逐项列出）">按推重比自动匹配联动</button>
    <button class="sm ghost" onclick="airAutoTune()" title="输入目标功率（和可选推力），自动按比例缩放功率曲线/推力，并把转限、过热时间、散热、起落架限速等保护量拉到上限，逐项标注">按功率自动匹配联动</button></h3>
    <div id="at_out"></div>
    <div class="hint">飞机没有被坦克那种 <code>VehiclePhys/engine</code>：发动机参数在 FM 的
      <code>Engine0 / Engine1</code>（功率 Power、转速 RPM、静态推力 ThrustMax0），质量在 <code>Mass</code>。
      改「空重 / 满油 / 起飞重量」会直接影响能否起飞与机动；推重比 / 功重比见上方联动参考。</div>
    ${engRows}
    ${massRows?`<details class="fold" open><summary>质量 Mass</summary><div class="kv">${massRows}</div></details>`:''}
    ${airEngineAdvHtml(d)}</div>`;
}

/* ==================================================================== 飞机「发动机 / 质量」高级参数
 * 需求：在「动力」页现有发动机/质量输入旁，再加一组「绝对值 + 倍率」输入框：
 *   推力基准 ThrustMax0（N）/ 推力网格缩放 tableThrustMult（倍率）
 *   油量倍率 fuelMult / 油耗绝对值 fuelBurn / 油耗倍率 fuelBurnMult / 空重 EmptyMass（kg）
 * 统一「留空 = 不改」：输入框默认空、placeholder 显示当前值；提交成功后把 data-orig 刷成
 * 刚提交的值，collectChanges() 因此不会重复提交同一项。
 *
 * 后端契约（server.py 的 _kind_air_engine，已实测）：
 *   engines[]: {name, srcName, thrustMax0, tableThrustMult, ...}
 *   change **顶层**: fuelMult / fuelBurn / fuelBurnMult —— 油耗是顶层字段（后端读 ch.get('fuelBurn')），
 *                    按 srcName 去重后写该机所有 EngineTypeN/Main 的 4 个 FuelConsumptionOn*；
 *                    塞进 engines[] 里的 fuelBurn 后端不读，所以本页发顶层。
 *   mass: {EmptyMass, ...}
 */
const AE_TIP={
  thrustmax0:'推力基准绝对值 ThrustMax0（N）：写入 EngineTypeN/Main/ThrustMax/ThrustMax0，是推重比 T/W 的参考基准。必须 > 0；留空 = 不改。与上方「静态推力 N（ThrustMax0）」是同一个字段，两边都填以本组为准。喷气机真正生效的推力上限在 EngineN/Nozzle0/ThrustMax（可用「按功率自动匹配联动」一起调）。',
  tablemult:'推力网格整体缩放 tableThrustMult（倍率，默认 1）：把 ThrustMax 那张「高度 × 速度」网格里除 Altitude_* / Velocity_* 轴以外的所有数值叶子乘这个系数。1 = 不动；> 1 全高度全速度推力变大；留空 = 不改。',
  fuelmult:'油量倍率 fuelMult（默认 1）：同时放大 Mass/MaxFuelMass0、FuelAccumulatorCapacity0 和 Mass/Parts 里各油箱容量，保证「各油箱合计 = MaxFuelMass0」。留空 = 不改。',
  fuelburn:'油耗绝对值 fuelBurn（0~1 之间的小数）：把 FuelConsumptionOnIdle / HalfThr / FullThr / WEP 四项直接设成这个数。与「油耗倍率」二选一；两项都填时绝对值覆盖倍率；留空 = 不改。',
  fuelburnmult:'油耗倍率 fuelBurnMult（默认 1）：在当前油耗上乘这个系数（0.5 = 省一半油）。与「油耗绝对值」二选一；两项都填时绝对值覆盖倍率；留空 = 不改。',
  emptymass:'空重 EmptyMass（kg）：与上方「质量 Mass」里的空重是同一个字段（两边都填以本组为准）。必须 > 0；留空 = 不改。',
  gearspeed:'起落架限速 GearDestructionIndSpeed（km/h）：接地/滑跑速度超过它就判定「起落架折断」——断腿看的是这个限速，不是部件 hp。改大 = 允许更快接地不断腿；hp 在「装甲」页部件表里单独调。留空 = 不改；机型没有该字段时会自动跳过。',
  vne:'超速解体限速 Vne（km/h）：机体结构允许的最大空速，超过即「机体解体」（不是拉杆的 G 过载）。多数螺旋桨/早期喷气有 Vne；部分喷气机只有 VneControl。改大 = 更快才解体。留空 = 不改；没有该字段自动跳过。',
  vnemach:'马赫解体限速 VneMach（Mach）：高速机的马赫上限，超过同样会解体（与 Vne 取先到者）。改大 = 更快才解体。留空 = 不改；没有该字段自动跳过。',
  vnectl:'受控速度上限 VneControl（km/h）：部分喷气机（如 MiG-15）用它代替 Vne 作为结构限速。改大 = 更快才解体。留空 = 不改；没有该字段自动跳过。',
};
const AE_RULES={
  thrustmax0:{label:'推力基准 ThrustMax0', chk:v=>(v>0?'':'必须 > 0')},
  tablemult:{label:'推力网格缩放 tableThrustMult', chk:v=>(v>0?'':'必须 > 0')},
  fuelmult:{label:'油量倍率 fuelMult', chk:v=>(v>0?'':'必须 > 0')},
  fuelburn:{label:'油耗绝对值 fuelBurn', chk:v=>((v>0&&v<10)?'':'必须 0 < x < 10')},
  fuelburnmult:{label:'油耗倍率 fuelBurnMult', chk:v=>(v>0?'':'必须 > 0')},
  emptymass:{label:'空重 EmptyMass', chk:v=>(v>0?'':'必须 > 0')},
  gearspeed:{label:'起落架限速 GearDestructionIndSpeed', chk:v=>(v>0?'':'必须 > 0')},
  vne:{label:'超速解体限速 Vne', chk:v=>(v>0?'':'必须 > 0')},
  vnemach:{label:'马赫解体限速 VneMach', chk:v=>(v>0?'':'必须 > 0')},
  vnectl:{label:'受控速度上限 VneControl', chk:v=>(v>0?'':'必须 > 0')},
};
/* 按后端返回的引擎槽渲染（Engine0/Engine1…；只有 EngineType0 的机型就一条）+ 油量/油耗/空重一组 */
function airEngineAdvHtml(d){
  const box=(d&&d.engines)||{}, es=box.engines||[], ms=box.mass||{};
  const cur=v=>(v==null||v==='')?'—':num(v);
  // 同一个 EngineTypeN 被多个挂载槽引用时提醒：推力基准写的是同一个字段
  const seen={}, dups=[];
  es.forEach(e=>{ const s=String(e.srcName||e.name||''); if(!s) return;
    if(seen[s]){ if(dups.indexOf(s)<0) dups.push(s); } else seen[s]=1; });
  const slotHtml=es.map((e,i)=>{
    const nm=String(e.name||('Engine'+i)), src=String(e.srcName||e.name||nm);
    return `<div class="agrp"><div class="agrp-head"><b>${esc(nm)}</b>
      <span class="hint">写 ${esc(src)}</span><span class="sp"></span>
      <span class="hint ae-cur" data-ae-cur="slot:${i}">当前 ThrustMax0 ${cur(e.thrustMax0)} N · 功率 ${cur(e.power)} 马力</span></div>
      <div class="kv">
        <div><label title="${esc(AE_TIP.thrustmax0)}">推力基准 ThrustMax0 <span class="hint">N · 留空不改</span></label>
          <input data-ae-thrustmax0="${esc(nm+'|'+src)}" data-orig="" title="${esc(AE_TIP.thrustmax0)}"
            placeholder="留空 = 不改（当前 ${cur(e.thrustMax0)}）"></div>
        <div><label title="${esc(AE_TIP.tablemult)}">推力网格缩放 tableThrustMult <span class="hint">倍率 · 默认 1</span></label>
          <input data-ae-tablemult="${esc(nm+'|'+src)}" data-orig="" title="${esc(AE_TIP.tablemult)}"
            placeholder="留空 = 不改（例：1.05）"></div>
      </div></div>`;
  }).join('');
  const dupHtml=dups.length
    ? `<div class="hint">注意：<b>${dups.map(s=>esc(s)).join('、')}</b> 被多个引擎槽共用 —— 推力基准写的是同一个
       <code>ThrustMax0</code>，填一处会同时影响这些槽（都填以最后一个为准）。</div>`:'';
  return `<details class="fold" open><summary>发动机 / 质量 · 高级参数（推力网格 · 油量 · 油耗 · 空重）</summary>
    <div class="alert info">这一组是<b>绝对值 + 倍率</b>，全部 <b>留空 = 不改</b>；非法数字会标红并拒绝提交。
      填完点「应用本组到内存」（只写服务端内存、不装机），之后统一用顶栏 <b>「保存并安装到游戏」</b>落盘。</div>
    ${dupHtml}
    ${slotHtml}
    <div class="agrp"><div class="agrp-head"><b>油量 / 油耗 / 空重</b><span class="sp"></span>
      <span class="hint ae-cur" data-ae-cur="mass">当前 EmptyMass ${cur(ms.EmptyMass)} kg · MaxFuelMass0 ${cur(ms.MaxFuelMass0)} kg</span></div>
      <div class="kv">
        <div><label title="${esc(AE_TIP.fuelmult)}">油量倍率 fuelMult <span class="hint">倍率 · 默认 1</span></label>
          <input data-ae-fuelmult data-orig="" title="${esc(AE_TIP.fuelmult)}" placeholder="留空 = 不改（例：1.5）"></div>
        <div><label title="${esc(AE_TIP.fuelburn)}">油耗绝对值 fuelBurn <span class="hint">0~1 · 留空不改</span></label>
          <input data-ae-fuelburn data-orig="" title="${esc(AE_TIP.fuelburn)}" placeholder="留空 = 不改（例：0.001）"></div>
        <div><label title="${esc(AE_TIP.fuelburnmult)}">油耗倍率 fuelBurnMult <span class="hint">倍率 · 默认 1</span></label>
          <input data-ae-fuelburnmult data-orig="" title="${esc(AE_TIP.fuelburnmult)}" placeholder="留空 = 不改（例：0.5）"></div>
        <div><label title="${esc(AE_TIP.emptymass)}">空重 EmptyMass <span class="hint">kg · 留空不改</span></label>
          <input data-ae-emptymass data-orig="" title="${esc(AE_TIP.emptymass)}" placeholder="留空 = 不改（当前 ${cur(ms.EmptyMass)}）"></div>
        <div><label title="${esc(AE_TIP.gearspeed)}">${esc(I18N.t('ui.text.10602'))}</label>
          <input data-ae-gear data-orig="" title="${esc(AE_TIP.gearspeed)}" placeholder="${esc(I18N.t('ui.text.10603',{t1:cur(ms.GearDestructionIndSpeed)}))}"></div>
        <div><label title="${esc(AE_TIP.vne)}">${esc(I18N.t('ui.text.10660'))}</label>
          <input data-ae-vne data-orig="" title="${esc(AE_TIP.vne)}" placeholder="${esc(I18N.t('ui.text.10663'))}"></div>
        <div><label title="${esc(AE_TIP.vnemach)}">${esc(I18N.t('ui.text.10661'))}</label>
          <input data-ae-vnemach data-orig="" title="${esc(AE_TIP.vnemach)}" placeholder="${esc(I18N.t('ui.text.10663'))}"></div>
        <div><label title="${esc(AE_TIP.vnectl)}">${esc(I18N.t('ui.text.10662'))}</label>
          <input data-ae-vnectl data-orig="" title="${esc(AE_TIP.vnectl)}" placeholder="${esc(I18N.t('ui.text.10663'))}"></div>
      </div></div>
    <div class="hint">油耗两项二选一：<b>绝对值</b> fuelBurn 把 4 个 FuelConsumptionOn* 直接设成该数；
      <b>倍率</b> fuelBurnMult 在当前值上乘系数。两项都填 → 绝对值覆盖倍率结果。
      油量倍率会同步放大所有油箱容量（保证合计 = MaxFuelMass0）；只改 MaxFuelMass0 一个数，游戏会按小的那个卡油量。</div>
    <div style="margin-top:8px"><button class="sm primary" id="ae_apply" onclick="applyAirEngineAdv()"
      title="把本组「非空且已改动」的参数写入服务端内存（不装机、不写盘）；生成一条 air_engine 改动，之后点顶栏「保存并安装到游戏」才落地">
      应用本组到内存</button> <span class="hint" id="ae_state"></span></div>
  </details>`;
}
/* 读一个 data-ae-* 输入框：
 *   null     = 留空（不改）或与上次已提交值相同 → 不提交
 *   number   = 有效数字
 *   {bad:…}  = 非法 → 标红 + 记录原因（调用方决定是否整体拒交）
 */
function _aeRead(inp, rule){
  if(!inp) return null;
  const raw=String(inp.value==null?'':inp.value).trim();
  const orig=String(inp.dataset.orig==null?'':inp.dataset.orig).trim();
  if(raw==='' || raw===orig){ inp.classList.remove('ae-bad'); return null; }
  const n=Number(raw);
  let why='';
  if(!isFinite(n)) why='不是有效数字';
  else if(rule && rule.chk) why=rule.chk(n)||'';
  inp.classList.toggle('ae-bad',!!why);
  return why ? {bad:(rule?rule.label:'参数')+'「'+raw+'」'+why} : n;
}
/* 收集本组改动（只返回非空且已改动的项）。bad 列表给「应用本组到内存」按钮用：
 * 有非法项时整体拒交（toast + 标红）；collectChanges 自动落内存时静默跳过非法项。 */
function airEngineAdvCollect(){
  const out={engines:[], mass:{}, fuelMult:null, fuelBurn:null, fuelBurnMult:null, bad:[], n:0};
  const es=((AIR&&AIR.engines)||{}).engines||[];
  const pick=(attr,dsKey,key)=>($$('#tabbox input[data-ae-'+attr+']')
    .find(i=>String(i.dataset[dsKey]||'')===key)||null);
  const take=(inp,rule,onOk)=>{
    const r=_aeRead(inp,rule);
    if(r==null) return;
    if(typeof r==='object'){ out.bad.push(r.bad); return; }
    onOk(r); out.n++;
  };
  es.forEach(e=>{
    const nm=String(e.name||''), src=String(e.srcName||e.name||nm), key=nm+'|'+src;
    const rec={name:nm, srcName:src};
    let any=false;
    take(pick('thrustmax0','aeThrustmax0',key), AE_RULES.thrustmax0, v=>{ rec.thrustMax0=v; any=true; });
    take(pick('tablemult','aeTablemult',key), AE_RULES.tablemult, v=>{ rec.tableThrustMult=v; any=true; });
    if(any) out.engines.push(rec);
  });
  take($('#tabbox input[data-ae-fuelmult]'), AE_RULES.fuelmult, v=>{ out.fuelMult=v; });
  take($('#tabbox input[data-ae-fuelburn]'), AE_RULES.fuelburn, v=>{ out.fuelBurn=v; });
  take($('#tabbox input[data-ae-fuelburnmult]'), AE_RULES.fuelburnmult, v=>{ out.fuelBurnMult=v; });
  take($('#tabbox input[data-ae-emptymass]'), AE_RULES.emptymass, v=>{ out.mass.EmptyMass=v; });
  take($('#tabbox input[data-ae-gear]'), AE_RULES.gearspeed, v=>{ out.gear=v; });
  take($('#tabbox input[data-ae-vne]'), AE_RULES.vne, v=>{ out.vne=v; });
  take($('#tabbox input[data-ae-vnemach]'), AE_RULES.vnemach, v=>{ out.vneMach=v; });
  take($('#tabbox input[data-ae-vnectl]'), AE_RULES.vnectl, v=>{ out.vneControl=v; });
  return out;
}
/* 提交本组到服务端内存（POST /api/save，无 install）→ 一条 air_engine change */
async function applyAirEngineAdv(){
  if(!curUnit || !AIR){ toast('先打开一台飞机的「动力」页再填这组参数'); return; }
  const r=airEngineAdvCollect();
  if(r.bad.length){ toast('有非法值，未提交（已标红）：'+esc(r.bad.slice(0,3).join('；')),10000,true); return; }
  if(!r.n){ toast('这组参数没有改动（留空 = 不改）'); return; }
  const payload={kind:'air_engine', unit:curUnit, engines:r.engines};
  if(Object.keys(r.mass).length) payload.mass=r.mass;
  if(r.fuelMult!=null) payload.fuelMult=r.fuelMult;
  if(r.fuelBurn!=null) payload.fuelBurn=r.fuelBurn;
  if(r.fuelBurnMult!=null) payload.fuelBurnMult=r.fuelBurnMult;
  if(r.gear!=null) payload.gearSpeed=r.gear;   // 起落架限速 Mass/GearDestructionIndSpeed（km/h）
  if(r.vne!=null) payload.vne=r.vne;               // 超速解体限速 Vne（km/h）
  if(r.vneMach!=null) payload.vneMach=r.vneMach;   // 马赫解体限速 VneMach
  if(r.vneControl!=null) payload.vneControl=r.vneControl; // 受控速度上限 VneControl
  const btn=$('#ae_apply'), oldTxt=btn?btn.textContent:'';
  if(btn){ btn.disabled=true; btn.textContent='写入中…'; }
  let j=null;
  try{ j=await post('/api/save',{changes:[payload]}); }
  finally{ if(btn){ btn.disabled=false; btn.textContent=oldTxt||'应用本组到内存'; } }
  const res=((j&&j.results)||[])[0]||{};
  if(!j || !j.ok || !res.ok){
    toast('写入失败：'+esc(res.error||(j&&j.error)||'未知错误'),10000,true);
    return;
  }
  // 已进内存：把本组输入框的 data-orig 刷成刚提交的值，避免 collectChanges 再次提交同一项
  $$('#tabbox input[data-ae-thrustmax0], #tabbox input[data-ae-tablemult], #tabbox input[data-ae-fuelmult], #tabbox input[data-ae-fuelburn], #tabbox input[data-ae-fuelburnmult], #tabbox input[data-ae-emptymass]').forEach(inp=>{
    const raw=String(inp.value==null?'':inp.value).trim();
    if(raw!=='') inp.dataset.orig=raw;
    inp.classList.remove('ae-bad','changed');
  });
  appliedChanges++; updateDirtyBadge();
  try{ await refetchData(); }catch(_){}
  try{ airEngineAdvHints(); }catch(_){}
  const wrote=(Array.isArray(res.wrote)&&res.wrote.length)
    ? ('（写了 '+res.wrote.length+' 处：'+res.wrote.slice(0,3).join('、')+'）') : '';
  toast('已加入待写入（记得点保存并安装到游戏）'+esc(wrote),9000);
}
/* 刷新「当前 …」提示 + placeholder（提交成功后用，不重渲染、不冲掉别处未提交的输入） */
function airEngineAdvHints(){
  const box=(AIR&&AIR.engines)||{}, es=box.engines||[], ms=box.mass||{};
  const cur=v=>(v==null||v==='')?'—':num(v);
  $$('#tabbox .ae-cur').forEach(el=>{
    const k=String(el.dataset.aeCur||'');
    if(k==='mass') el.textContent='当前 EmptyMass '+cur(ms.EmptyMass)+' kg · MaxFuelMass0 '+cur(ms.MaxFuelMass0)+' kg';
    else if(k.indexOf('slot:')===0){
      const e=es[+k.slice(5)]||{};
      el.textContent='当前 ThrustMax0 '+cur(e.thrustMax0)+' N · 功率 '+cur(e.power)+' 马力';
    }
  });
  $$('#tabbox input[data-ae-thrustmax0]').forEach((inp,i)=>{
    const e=es[i]; if(e) inp.placeholder='留空 = 不改（当前 '+cur(e.thrustMax0)+'）';
  });
  const em=$('#tabbox input[data-ae-emptymass]');
  if(em) em.placeholder='留空 = 不改（当前 '+cur(ms.EmptyMass)+'）';
}
/* 边输入边校验（非法标红 + 状态行提示）；合法值由 bindAirPerf 的 recalc 同步到推重比参考 */
function bindAirEngineAdv(){
  const attrOf=inp=>{
    for(const k of Object.keys(inp.dataset)){
      if(k.slice(0,2)!=='ae') continue;
      const low=k.slice(2).toLowerCase();
      if(AE_RULES[low]) return low;
    }
    return '';
  };
  $$('#tabbox input[data-ae-thrustmax0], #tabbox input[data-ae-tablemult], #tabbox input[data-ae-fuelmult], #tabbox input[data-ae-fuelburn], #tabbox input[data-ae-fuelburnmult], #tabbox input[data-ae-emptymass]')
    .forEach(inp=>{
      inp.addEventListener('input',()=>{
        const raw=String(inp.value==null?'':inp.value).trim();
        const st=$('#ae_state');
        if(raw===''){ inp.classList.remove('ae-bad'); if(st) st.textContent=''; return; }
        const n=Number(raw), rule=AE_RULES[attrOf(inp)];
        const why=(!isFinite(n))?'不是有效数字':((rule&&rule.chk)?rule.chk(n):'');
        inp.classList.toggle('ae-bad',!!why);
        if(st) st.textContent = why ? ('⚠ '+(rule?rule.label:'参数')+'：'+why) : '';
      });
    });
}

/* 建议 1：按推重比自动匹配联动（与 air_tw change 对应）
 * 三种模式：engine=只调发动机（推力/功率同比例）/ mass=只调质量 / both=各走一半。 */
function airAutoTw(){
  const d=AIR||{}, g=d.engines||{}, perf=d.perf||{};
  if(!(g.engines||[]).length){ toast('这台载具没有可调的飞机发动机'); return; }
  const curTw=perf.tw, curMass=perf.massTakeoff, curThr=perf.thrustTotal;
  if(curTw==null){ toast('这台飞机没有静态推力字段（ThrustMax0），无法按推重比联动；请用「按功率自动匹配联动」',9000); return; }
  if(perf.twTrustworthy===false){ toast('该机静态推力只是个象征值（算出来 T/W='+num(curTw)+'），不能当推重比用；请用「按功率自动匹配联动」',10000); return; }
  $('#dlg').innerHTML=`<h3>按推重比自动匹配联动</h3>
    <div class="hint">目标推重比 T/W = 静态推力合计（kgf）÷ 起飞质量（kg）。
      三种模式的差别：<b>只调发动机</b> = 推力/功率按比例放大、质量不动；
      <b>只调质量</b> = 发动机不动、把空重/满油/起飞重量按比例缩放；
      <b>两边各走一半</b> = 推力 ×√k、质量 ÷√k（推重比同样达标，机动/起降手感折中）。</div>
    <div class="kv">
      <div><label>当前推重比</label><div class="mono">${num(curTw)}</div></div>
      <div><label>当前起飞质量</label><div class="mono">${curMass==null?'—':num(curMass)+' kg'}</div></div>
      <div><label>当前静态推力</label><div class="mono">${curThr==null?'—':num(curThr)+' kgf'}</div></div>
      <div><label>目标推重比</label><input id="atw_ratio" value="${num(curTw)}"></div>
      <div><label>模式</label><select id="atw_mode">
        <option value="both" selected>两边各走一半（推荐）</option>
        <option value="engine">只调发动机（推力/功率）</option>
        <option value="mass">只调质量</option>
      </select></div>
    </div>
    <div style="margin-top:10px"><h4 style="margin:0 0 6px">联动预览</h4><div id="atw_prev" class="hint">填目标推重比后点「预览」看逐项改动</div></div>
    <div class="foot"><button class="ghost" data-close>取消</button>
      <button class="ghost" id="atw_prevbtn">预览</button>
      <button class="primary" id="atw_go">执行并标注</button></div>`;
  $('#dlg').classList.add('open'); $('#dlg').classList.remove('wide');
  $('#mask').classList.add('open');
  $$('#dlg button[data-close]').forEach(b=>b.onclick=closeDlg);
  // 预览 = 与服务端同一套公式（不写盘），让用户先看清会改成什么
  const preview=(target)=>{
    const k0=target/curTw;
    const mode=$('#atw_mode').value;
    let kt=1, km=1;
    if(mode==='engine') kt=k0;
    else if(mode==='mass') km=1/k0;
    else { const r=Math.sqrt(k0); kt=r; km=1/r; }
    const tw=curTw*kt/km, m=(curMass==null?null:curMass*km), t=(curThr==null?null:curThr*kt);
    return {kt,km,tw,m,t};
  };
  const showPrev=()=>{
    const target=parseFloat($('#atw_ratio').value);
    if(!(target>0)){ toast('目标推重比必须大于 0'); return; }
    const r=preview(target);
    const okR=(r.kt>=0.05&&r.kt<=20&&r.km>=0.05&&r.km<=20);
    $('#atw_prev').innerHTML=`<table style="width:100%"><tbody>
      <tr><td>推力系数 / 质量系数</td><td><b>×${r.kt.toFixed(4)}</b> / <b>×${r.km.toFixed(4)}</b></td></tr>
      <tr><td>推重比</td><td>${num(curTw)} → <b>${num(r.tw)}</b></td></tr>
      <tr><td>起飞质量</td><td>${curMass==null?'—':num(curMass)} → <b>${r.m==null?'—':num(r.m)} kg</b></td></tr>
      <tr><td>静态推力合计</td><td>${curThr==null?'—':num(curThr)} → <b>${r.t==null?'—':num(r.t)+' kgf'}</b></td></tr>
      ${okR?'':'<tr><td colspan="2" class="tag bad">比例超出安全范围（0.05~20），服务端会拒绝</td></tr>'}
      </tbody></table>`;
  };
  $('#atw_prevbtn').onclick=showPrev;
  $('#atw_go').onclick=async()=>{
    const target=parseFloat($('#atw_ratio').value);
    if(!(target>0)){ toast('目标推重比必须大于 0'); return; }
    await flushPendingEdits();        // 先把本页输入框里的改动写进内存，避免被联动覆盖
    const mode=$('#atw_mode').value;
    const j=await post('/api/save',{changes:[{kind:'air_tw',unit:curUnit,ratio:target,mode}]});
    const r=(j.results||[])[0]||{};
    if(!j.ok||!r.ok){ toast('失败：'+esc(r.error||j.error||''),9000); return; }
    appliedChanges++;
    const rows=r.rows||[];
    $('#atw_prev').innerHTML=(r.summary?`<div class="alert ok">推重比 ${r.summary.twBefore} → <b>${r.summary.twAfter}</b>
      · 起飞质量 ${r.summary.massBefore} → <b>${r.summary.massAfter}</b> kg
      · 静态推力 ${r.summary.thrustBefore} → <b>${r.summary.thrustAfter}</b> kgf</div>`:'')+
      '<table style="width:100%"><thead><tr><th>字段</th><th>原值</th><th>新值</th><th>说明</th></tr></thead><tbody>'+
      rows.map(x=>`<tr><td class="mono">${esc(x.field)}</td><td>${x.before==null?'—':num(x.before)}</td><td><b>${x.after==null?'—':num(x.after)}</b></td><td class="hint">${esc(x.note||'')}</td></tr>`).join('')+
      '</tbody></table>';
    toast(`已按推重比联动 ${rows.length} 项，记得「保存并安装」`,8000);
    AIR=null; renderAirPower();       // 重新拉一次（服务端内存里已是新值）
  };
}

/* 按目标功率自动匹配联动数据（功率曲线/推力按比例缩放；保护类上限拉满），结果逐项标注 */
function airAutoTune(){
  const g=(AIR&&AIR.engines)||{}, e=g.engines||[], ms=g.mass||{};
  if(!e.length){ toast('这台载具没有可调的飞机发动机'); return; }
  const basePower=e[0].power||0, baseThrust=e[0].thrustMax0||0;
  $('#dlg').innerHTML=`<h3>按功率自动匹配联动数据</h3>
    <div class="hint">自变量是<b>功率</b>（可选填推力）。工具会按比例缩放 Compressor 功率曲线与推力，并把转限/过热时间/散热/起落架限速等<b>上限类</b>拉到允许上限，改完逐项列出。</div>
    <div class="kv">
      <div><label>目标最大功率（马力）</label><input id="at_p" value="${basePower||1600}"><span class="hint">当前 ${basePower||'—'}</span></div>
      <div><label>目标静态推力（N，可留空）</label><input id="at_t" placeholder="留空 = 按功率比例同步"><span class="hint">当前 ${baseThrust||'—'}</span></div>
    </div>
    <div id="at_res" style="max-height:34vh;overflow:auto;margin-top:8px"></div>
    <div class="foot"><button class="ghost" data-close>取消</button><button class="primary" id="at_go">执行并标注</button></div>`;
  $('#dlg').classList.add('open'); $('#dlg').classList.remove('wide'); $('#mask').classList.add('open');
  $$('#dlg button[data-close]').forEach(b=>b.onclick=closeDlg);
  $('#at_go').onclick=async()=>{
    const p=parseFloat($('#at_p').value), t=parseFloat($('#at_t').value);
    if(!(p>0)){ toast('功率必须大于 0'); return; }
    const j=await post('/api/save',{changes:[{kind:'air_autotune',unit:curUnit,
      power:p,thrust:(t>0?t:null)}]});
    const r=(j.results||[])[0]||{};
    if(!j.ok||!r.ok){ toast('失败：'+esc(r.error||''),8000); return; }
    appliedChanges++;
    const rows=r.rows||[];
    $('#at_res').innerHTML='<table style="width:100%"><thead><tr><th>字段</th><th>原值</th><th>新值</th><th>说明</th></tr></thead><tbody>'+
      rows.map(x=>`<tr><td class="mono">${esc(x.field)}</td><td>${x.before==null?'—':num(x.before)}</td><td><b>${x.after==null?'—':num(x.after)}</b></td><td class="hint">${esc(x.note||'')}</td></tr>`).join('')+
      '</tbody></table>';
    toast(`已联动调整 ${rows.length} 项，记得「应用改动 → 保存并安装」`,7000);
  };
}

let AIR_AERO_MODE = localStorage.getItem('wt_air_aero_mode') || 'detail';
const AIR_SIMPLE_PRESETS = {
  safe:   {maneuver:85,  stability:110, speed:0.95, strength:1.2},
  normal: {maneuver:100, stability:100, speed:1.0,  strength:1.0},
 激进:   {maneuver:160, stability:130, speed:1.2,  strength:3.0}
};
function airSimpleHtml(){
  const s=AIR_SIMPLE_PRESETS.normal;
  return `<div class="card" id="airSimpleCard"><h3>${esc(I18N.t('ui.text.10888'))}</h3>
    <div class="alert info">${esc(I18N.t('ui.text.10889'))}</div>
    <div id="as_preview" class="hint">${esc(I18N.t('ui.text.10896'))}</div>
    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:10px;margin:8px 0">
      <div><label>${esc(I18N.t('ui.text.10890'))} <b id="as_v_m">100</b>%</label>
        <input type="range" id="as_maneuver" min="0" max="200" step="5" value="100" style="width:100%"></div>
      <div><label>${esc(I18N.t('ui.text.10891'))} <b id="as_v_s">100</b>%</label>
        <input type="range" id="as_stability" min="0" max="200" step="5" value="100" style="width:100%"></div>
      <div><label>${esc(I18N.t('ui.text.10892'))} <b id="as_v_sp">1.00</b>×</label>
        <input type="range" id="as_speed" min="0.3" max="3" step="0.05" value="1" style="width:100%"></div>
      <div><label>${esc(I18N.t('ui.text.10893'))} <b id="as_v_st">1.00</b>×</label>
        <input type="range" id="as_strength" min="0.1" max="10" step="0.1" value="1" style="width:100%"></div>
    </div>
    <div style="display:flex;gap:6px;flex-wrap:wrap;margin:6px 0">
      <button class="sm" data-as-preset="safe">${esc(I18N.t('ui.text.10897'))}</button>
      <button class="sm" data-as-preset="normal">${esc(I18N.t('ui.text.10898'))}</button>
      <button class="sm" data-as-preset="激进">${esc(I18N.t('ui.text.10899'))}</button>
      <button class="sm primary" id="as_apply">${esc(I18N.t('ui.text.10894'))}</button>
    </div>
    <table><thead><tr><th>${esc(I18N.t('ui.text.10895'))}</th><th>old</th><th>new</th><th>clamp</th></tr></thead>
      <tbody id="as_rows"></tbody></table>
  </div>`;
}
function bindAirSimple(){
  const g=id=>document.getElementById(id);
  if(!g('as_maneuver')) return;
  const read=()=>({maneuver:+g('as_maneuver').value, stability:+g('as_stability').value,
                   speed:+g('as_speed').value, strength:+g('as_strength').value});
  let t=null;
  const render=async()=>{
    const p=read();
    g('as_v_m').textContent=p.maneuver; g('as_v_s').textContent=p.stability;
    g('as_v_sp').textContent=p.speed.toFixed(2); g('as_v_st').textContent=p.strength.toFixed(2);
    try{
      const q=new URLSearchParams({maneuver:p.maneuver,stability:p.stability,speed:p.speed,strength:p.strength});
      const j=await api('/api/air-simple/'+encodeURIComponent(curUnit)+'?'+q.toString());
      const rows=(j.wrote||[]).slice(0,80).map(x=>
        `<tr><td class="mono">${esc(x.field)}</td><td>${esc(String(x.old))}</td><td>${esc(String(x.new))}</td><td>${x.clamped?'✔':''}</td></tr>`).join('');
      g('as_rows').innerHTML=rows;
      g('as_preview').textContent=I18N.t('ui.text.10896')+' · '+(j.counts?j.counts.wrote:0);
    }catch(e){ g('as_preview').textContent=String(e.message||e); }
  };
  ['as_maneuver','as_stability','as_speed','as_strength'].forEach(id=>{
    const el=g(id); if(el) el.oninput=()=>{ clearTimeout(t); t=setTimeout(render,220); };
  });
  $$('#airSimpleCard [data-as-preset]').forEach(b=>{
    b.onclick=()=>{ const p=AIR_SIMPLE_PRESETS[b.dataset.asPreset]; if(!p) return;
      g('as_maneuver').value=p.maneuver; g('as_stability').value=p.stability;
      g('as_speed').value=p.speed; g('as_strength').value=p.strength; render(); };
  });
  const ap=g('as_apply');
  if(ap) ap.onclick=async()=>{
    ap.disabled=true;
    try{
      const p=read();
      const r=await api('/api/save',{method:'POST',body:{changes:[{kind:'air_simple',unit:curUnit,params:p}]}});
      if(r&&r.ok){ toast((I18N.t('ui.text.10894'))+' ✓ '+((r.results&&r.results[0]&&r.results[0].counts&&r.results[0].counts.wrote)||0)); appliedChanges++; await flushPendingEdits(); await refetchData(); }
      else toast((r&&r.error)||'失败');
    }catch(e){ toast(String(e.message||e)); }
    ap.disabled=false;
  };
  render();
}
function renderAirAero(){
  if(!loadAirThen(renderAirAero)) return;
  const d=AIR;
  const aero=d.aero||{};
  const body=airAeroHtml();
  const _simple=(AIR_AERO_MODE==='simple');
  const modeBar=`<div class="card"><h3>${esc(I18N.t('ui.text.10886'))}</h3>
    <div style="display:flex;gap:8px;margin:6px 0">
      <button class="sm ${_simple?'primary':''}" id="aeroModeSimple">${esc(I18N.t('ui.text.10887'))}</button>
      <button class="sm ${_simple?'':'primary'}" id="aeroModeDetail">${esc(I18N.t('ui.text.10888'))}</button>
    </div></div>`;
  $('#tabbox').innerHTML=airHeadHtml(d)+modeBar+(_simple?airSimpleHtml():`<div class="card"><h3>气动区 · 安定面/舵面系数 ${airAeroDialectHtml(aero)}</h3>
    <div class="alert info">本页<b>只放气动数据</b>。发动机（功率/推力/转速/油耗）与质量（空重/满油/起飞重量）
      已统一归到 <b>「动力」页签</b>（问题 9：以前直升机在「气动」里调引擎，归组不合理）。</div>
    <div class="hint">来源 <code>${esc(d.fmBlk)}</code>；每项带原值，改了会标黄。气动面坐标（Arm）是三个数的向量，按
      <code>x, y, z</code> 用逗号分隔填。<br>
      <b>微调</b>：数值框下方 <b>− / +</b> 按钮按 <b>0.01% / 0.1% / 1%</b> 百分比步长增减（当前值 ×(1±步长)），
      旁边会显示 <b>原值 → 新值 (变化%)</b>，不用再手算该改多少。</div>
    ${body?`<details class="fold" open><summary>展开气动系数（舵面 · 安定面 · 面积 · 焦点 · 机身）</summary>
    ${body}
    </details>`
    :`<div class="alert">该机的气动文件里没有可识别的气动字段（既没有顶层 Areas/Focus，也没有
        Aerodynamics/WingPlane）。<br>气动文件：<code>${esc(d.fmBlk||'—')}</code>
        ${aero.dialect?` · 识别结果：<code>${esc(String(aero.dialect))}</code>`:''}</div>`}
  </div>`);
  bindAirInputs();
  const ms=document.getElementById('aeroModeSimple'), md=document.getElementById('aeroModeDetail');
  if(ms) ms.onclick=()=>{ AIR_AERO_MODE='simple'; localStorage.setItem('wt_air_aero_mode','simple'); renderAirAero(); };
  if(md) md.onclick=()=>{ AIR_AERO_MODE='detail'; localStorage.setItem('wt_air_aero_mode','detail'); renderAirAero(); };
  bindAirSimple();
}

/* ===== 动力页（问题 9 + 建议 1）：发动机 / 质量 / 推重比联动 =====
 * 飞机与直升机的引擎参数都在 FM blk 的 EngineN/Main（功率、转速、静态推力 ThrustMax0）
 * 和 Mass（空重/满油/起飞重量）。以前放在「气动」页，和「动力」这个大块对不上；
 * 现在统一放这里，气动页只留气动系数。 */
function airPerfHtml(d){
  const p=d.perf||{};
  const f=v=>(v==null||v==='')?'—':num(v);
  return `<div class="card"><h3>发动机与质量 · 联动参考 <span class="sub">数据源 ${esc(d.fmBlk||'')}</span></h3>
    <div class="alert info">推重比 T/W = 各发动机<b>静态推力合计</b>（<code>Main/ThrustMax/ThrustMax0</code>，单位 <b>kgf</b>）
      ÷（起飞质量 kg）；功重比 = 功率合计（马力）÷ 起飞质量（吨）。
      <b>改下面任何一项，这里的数会实时重算</b>；点「按推重比自动匹配联动」可按目标推重比一次性调好。</div>
    <div class="kv">
      <div><label>发动机台数</label><div class="mono" id="pf_cnt">${esc(p.engineCount||0)}</div></div>
      <div><label>功率合计</label><div class="mono" id="pf_pw">${f(p.powerTotal)} 马力</div></div>
      <div><label>静态推力合计</label><div class="mono" id="pf_thr">${f(p.thrustTotal)} kgf</div></div>
      <div><label>起飞质量</label><div class="mono" id="pf_m">${f(p.massTakeoff)} kg</div></div>
      <div><label>推重比 T/W</label><div class="mono" id="pf_tw">${p.tw==null?'—':(p.twTrustworthy===false?num(p.tw)+'（推力字段不可用，仅供参考）':num(p.tw))}</div></div>
      <div><label>功重比 hp/t</label><div class="mono" id="pf_pwt">${p.pw==null?'—':num(p.pw)}</div></div>
    </div>
    <div class="hint">${esc(p.note||'')}</div></div>`;
}
/* 按当前输入框里的值实时重算推重比 / 功重比（不写盘，只是预览） */
function bindAirPerf(){
  const box=AIR&&AIR.engines; if(!box) return;
  const recalc=()=>{
    let power=0, thrust=0;
    // 高级参数组的「推力基准 ThrustMax0」按槽覆盖同槽 data-aeng 的 thrustMax0（以它为准）
    const aeThr={};
    $$('#tabbox input[data-ae-thrustmax0]').forEach(inp=>{
      const nm=String(inp.dataset.aeThrustmax0||'').split('|')[0];
      const x=parseFloat(inp.value);
      if(nm && isFinite(x) && x>0) aeThr[nm]=x;
    });
    $$('#tabbox input[data-aeng]').forEach(inp=>{
      const parts=String(inp.dataset.aeng).split('|');
      const nm=parts[0], f=parts[1];
      const x=parseFloat(inp.value);
      if(!isFinite(x)) return;
      if(f==='power') power+=x;
      if(f==='thrustMax0') thrust+=(aeThr[nm]!=null?aeThr[nm]:x);
    });
    let mass=0;
    const take=$('#tabbox input[data-amass="Takeoff"]');
    const empty=$('#tabbox input[data-amass="EmptyMass"]');
    const fuel=$('#tabbox input[data-amass="MaxFuelMass0"]');
    const aeEmptyInp=$('#tabbox input[data-ae-emptymass]');
    const aeEmpty=aeEmptyInp?parseFloat(aeEmptyInp.value):NaN;
    const nv=e=>e&&isFinite(parseFloat(e.value))?parseFloat(e.value):0;
    const emptyV=(isFinite(aeEmpty)&&aeEmpty>0)?aeEmpty:nv(empty);   // 高级参数组的空重优先
    mass=nv(take)||(emptyV+nv(fuel));
    const set=(id,txt)=>{const e=$('#'+id); if(e) e.textContent=txt;};
    set('pf_pw',(power?num(power):'—')+' 马力');
    set('pf_thr',(thrust?num(thrust):'—')+' kgf');
    set('pf_m',(mass?num(mass):'—')+' kg');
    set('pf_tw',(mass>0&&thrust>0)?(num(thrust/mass)+((AIR&&AIR.perf&&AIR.perf.twTrustworthy===false)?'（推力字段不可用，仅供参考）':'')):'—');   // ThrustMax0 单位 kgf → T/W = kgf/kg
    set('pf_pwt',(mass>0&&power>0)?num(power/(mass/1000)):'—');
  };
  $$('#tabbox input[data-aeng], #tabbox input[data-amass], #tabbox input[data-ae-thrustmax0], #tabbox input[data-ae-emptymass], #tabbox input[data-ae-gear], #tabbox input[data-ae-vne], #tabbox input[data-ae-vnemach], #tabbox input[data-ae-vnectl]').forEach(inp=>inp.addEventListener('input',recalc));
  recalc();
}
function renderAirPower(){
  if(!loadAirThen(renderAirPower)) return;
  const d=AIR;
  $('#tabbox').innerHTML=airHeadHtml(d)+airPerfHtml(d)+airEngineHtml(d)+airFuelHtml(d);
  bindAirInputs();
  bindAirPerf();
  bindAirEngineAdv();      // 高级参数组（推力基准/网格缩放/油量/油耗/空重）：留空不改 + 非法标红
}


/* ==================================================================== 收集 + 应用 */
function collectChanges(){
  const ch=[];
  if(!curUnit && mode!=='ammo') return ch;

  // ---- 装甲：部件级（坦克「装甲」/「3D」面板 / 舰船「装甲」共用同一套 input 属性）
  if((tab==='armor'||tab==='mesh'||tab==='ship_armor')&&A){
    const items=[], groups={};
    const keyOf=f=>({quality:'quality',class:'class',max:'max',hp:'hp'})[f]||'thickness';
    $$('#tabbox input[data-g], #tabbox select[data-g]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      if(inp.value.trim()==='') return;              // 留空 = 不改
      const key=inp.dataset.g+'|'+inp.dataset.n;
      let it=items.find(x=>x.group+'|'+x.name===key);
      if(!it){it={group:inp.dataset.g,name:inp.dataset.n};items.push(it)}
      it[keyOf(inp.dataset.f)]=inp.value;
    });
    if(items.length) ch.push({kind:'armor',unit:curUnit,items});
    $$('#tabbox input[data-gg], #tabbox select[data-gg]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      const g=inp.dataset.gg, f=inp.dataset.f;
      groups[g]=groups[g]||{kind:'armor_group',unit:curUnit,group:g};
      if(f==='class'){ if(inp.value.trim()!=='') groups[g].class=inp.value.trim(); return; }
      if(f==='max'){ if(inp.value.trim()!=='') groups[g].max=inp.value; return; }
      if(f==='hp'){ if(inp.value.trim()!=='') groups[g].hp=inp.value; return; }
      groups[g][f==='quality'?'quality':'thickness']=inp.value;
    });
    Object.values(groups).forEach(g=>ch.push(g));
  }

  // ---- 飞机部件级（结构件：翼梁 spar / 钢索 control 等；airGroupsHtml/airSkinPartsHtml 的 data-ap 输入）
  {
    const per={};
    $$('#tabbox input[data-ap]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      if(inp.value.trim()==='') return;              // 留空 = 不改
      const gk=String(inp.dataset.ap||''); if(!gk) return;
      const p=gk.split('|'); if(p.length<2) return;
      const f=String(inp.dataset.af||''); if(!f) return;
      const it=per[gk]||(per[gk]={kind:'air_part',unit:curUnit,group:p[0],name:p[1]});
      it[f]=inp.value;
    });
    Object.values(per).forEach(x=>ch.push(x));
  }

  // ---- 复合材质成分比例（armorclasses.blk，全局）
  {
    const mix={};
    $$('#tabbox input[data-mix]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      if(inp.value.trim()==='') return;
      const [name,comp]=String(inp.dataset.mix||'').split('|');
      if(!name||!comp) return;
      mix[name]=mix[name]||{kind:'armorclass_mix',name,mix:{}};
      mix[name].mix[comp]=inp.value;
    });
    Object.values(mix).forEach(x=>ch.push(x));
  }

  // ---- 枪炮散布（射击精度）：炮 blk 顶层 maxDeltaAngle / maxDeltaAngleVertical（rad）
  if((tab==='ammo'&&M)||(tab==='air_ammo'&&M)||(tab==='ship_weapon'&&A)||(tab==='air_payload'&&M)){
    const gd={};
    $$('#tabbox input[data-gd]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      if(inp.value.trim()==='') return;
      const blk=inp.dataset.blk; if(!blk) return;
      gd[blk]=gd[blk]||{kind:'gun_dispersion',blk};
      gd[blk][inp.dataset.gd==='v'?'vertical':'horizontal']=inp.value;
    });
    Object.values(gd).forEach(x=>ch.push(x));
  }

  // ---- 发动机（只在 3D 页的「发动机」面板上：点 X 光里的 engine 网格）
  if(tab==='mesh'&&A){
    const hp=$('#v3_eng_hp'), rpm=$('#v3_eng_rpm');
    const pick=inp=>{
      if(!inp) return null;
      if(inp.value===inp.dataset.orig) return null;
      if(inp.value.trim()==='') return null;      // 留空 = 不改
      return inp.value;
    };
    const H=pick(hp), R=pick(rpm);
    if(H!==null||R!==null) ch.push({kind:'engine',unit:curUnit,
      horsePowers:H!==null?String(hpStore(H)):null,maxRPM:R});
  }

  // ---- 弹药（坦克「弹药」+ 舰船「武器」+ 飞机「武器挂载」机炮 共用同一套 data-bf/data-kf/data-am 属性）
  if((tab==='ammo'&&M)||(tab==='air_ammo'&&M)||(tab==='ship_weapon'&&A&&A.shipWeapons)||(tab==='air_payload'&&M)||mode==='ammo'){
    const per={};   // blk|belt|idx → {fields,shatter,hitpower,kinetic}
    const touch=(blk,belt,ci)=>per[`${blk}|${belt}|${ci}`]||(per[`${blk}|${belt}|${ci}`]={blk,belt,index:+ci});
    $$('#tabbox input[data-bf], #tabbox select[data-bf]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      const t=touch(inp.dataset.blk,inp.dataset.belt,inp.dataset.ci);
      const f=inp.dataset.bf;
      if(f==='countPortion'||f==='useRealShatters'){
        t.shatter=t.shatter||{};
        t.shatter[f]= inp.dataset.bool? (inp.value==='1'||inp.value==='true') : inp.value;
      }else{
        t.fields=t.fields||{};
        t.fields[f]= inp.dataset.int? parseInt(inp.value||0) : inp.value;
      }
    });
    $$('#tabbox input[data-sg]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      const t=touch(inp.dataset.blk,inp.dataset.belt,inp.dataset.ci);
      const [i,f]=inp.dataset.sg.split('|');
      t.shatter=t.shatter||{}; t.shatter.segments=t.shatter.segments||[];
      t.shatter.segments[+i]=t.shatter.segments[+i]||{};
      t.shatter.segments[+i][f]=inp.value;
    });
    $$('#tabbox input[data-hp]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      const t=touch(inp.dataset.blk,inp.dataset.belt,inp.dataset.ci);
      const [k,which]=inp.dataset.hp.split('|');
      t.hitpower=t.hitpower||{};
      const arr=t.hitpower[k]=t.hitpower[k]||[null,null];
      arr[+which]=inp.value;
    });
    $$('#tabbox input[data-kf]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      const t=touch(inp.dataset.blk,inp.dataset.belt,inp.dataset.ci);
      t.kinetic=t.kinetic||{}; t.kinetic[inp.dataset.kf]=inp.value;
    });
    /* 弹链当前弹数（用于丢弃「过期」的 bullet 改动）：
       DOM 是渲染时的快照；如果期间加了/删了弹（或换了单位），旧行上的 data-ci
       就会大于当前弹数 → 后端 _kind_bullet 直接报「弹序号越界」，
       而这个报错往往混在「改发动机/改别的」的批次里，用户看起来莫名其妙。 */
    const _beltLenOf=(blk,belt)=>{
      try{
        const ws=((M&&M.weapons)||[]);
        const key=String(blk||'').toLowerCase();
        const w=ws.find(x=>{
          const p=String(x.path||x.blk||'').toLowerCase();
          return p===key || p.endsWith('/'+key.replace(/^.*\//,'')) || key.endsWith('/'+p.replace(/^.*\//,''));
        });
        if(!w) return null;
        const b=(w.belts||[]).find(x=>String(x.id)===String(belt));
        return b?((b.bullets||[]).length):null;
      }catch(e){ return null; }
    };
    let _staleBullets=0;
    Object.values(per).forEach(t=>{
      const _n=_beltLenOf(t.blk,t.belt);
      if(_n!=null && (t.index<0 || t.index>=_n)){ _staleBullets++; return; }   // 过期项：丢弃
      const hp=t.hitpower?Object.entries(t.hitpower).map(([k,v])=>[k,v]):null;
      ch.push({kind:'bullet',blk:t.blk,belt:t.belt,index:t.index,fields:t.fields,
               shatter:t.shatter,kinetic:t.kinetic,hitpower:hp});
    // 弹夹
    });
    if(_staleBullets>0) toast(I18N.t('ui.text.10048',{t1:_staleBullets}),9000,true);
    const bm={};
    $$('#tabbox input[data-bm]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      const k=inp.dataset.blk+'|'+inp.dataset.belt;
      bm[k]=bm[k]||{kind:'belt_mag',blk:inp.dataset.blk,belt:inp.dataset.belt};
      bm[k][inp.dataset.bm]=inp.value;
    });
    Object.values(bm).forEach(x=>{ if(x.blk){ x.unit=curUnit; x.syncWpcost=true; } ch.push(x); });
    // wpcost 备弹
    const am={};
    $$('#tabbox input[data-am]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      const mod=inp.dataset.mod||inp.dataset.belt;   // mod = 真实 wpcost 改装键（b.modKey）；belt 仅兜底
      am[mod]=am[mod]||{kind:'ammo_count',unit:curUnit,mod};
      am[mod][inp.dataset.am]=inp.value;
    });
    Object.values(am).forEach(x=>ch.push(x));
    if(Object.keys(am).length) toast(I18N.t('ui.text.10938'), 9000);
    // 载具携弹量
    const wm={};
    $$('#tabbox input[data-wm]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      const k=inp.dataset.blk;
      wm[k]=wm[k]||{kind:'weapon_mag',blk:inp.dataset.blk,unit:curUnit};
      wm[k][inp.dataset.wm]=inp.value;
    });
    Object.values(wm).forEach(x=>ch.push(x));
    // 坦克/舰船「总弹量」（载具 blk 的 commonWeapons/Weapon/bullets，按炮 blk 定位）
    const vb={};
    $$('#tabbox input[data-vb]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      if(String(inp.value).trim()==='') return;      // 留空 = 不改
      const k=inp.dataset.blk||'';
      vb[k]=vb[k]||{kind:'vehicle_bullets',unit:curUnit,blk:k};
      vb[k][inp.dataset.vb]=inp.value;
    });
    Object.values(vb).forEach(x=>{
      const cb=document.querySelector(`#tabbox input[data-vb-drop="${cssq(x.blk||'')}"]`);
      if(cb && cb.checked) x.dropOverrides=true;
    });
    Object.values(vb).forEach(x=>ch.push(x));
    // 待发弹药 / 弹匣容量（ammoStowages 各格 count 之和）
    $$('#tabbox input[data-stow]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      if(String(inp.value).trim()==='') return;
      const parts=String(inp.dataset.stow).split('|');
      if(parts.length<2) return;
      ch.push({kind:'stowage_ammo',unit:curUnit,stow:parts[0],group:parts[1],total:inp.value});
    });
    // 射速 / 装填时间（炮的 shotFreq 发/秒 + 机枪的 reloadTime 秒）
    const rl={};
    $$('#tabbox input[data-rl]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      if(inp.value.trim()==='') return;
      const k=inp.dataset.blk;
      rl[k]=rl[k]||{kind:'weapon_reload',blk:inp.dataset.blk,unit:curUnit};
      rl[k][inp.dataset.rl]=inp.value;
    });
    Object.values(rl).forEach(x=>ch.push(x));
    // 导弹/火箭专属参数（rocket 块：loadFactorMax/timeFire/dragCx/CxK/force/…）
    const rk={};
    $$('#tabbox input[data-rk], #tabbox select[data-rk]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      if(inp.value.trim()==='') return;
      const k=inp.dataset.blk;
      rk[k]=rk[k]||{kind:'rocket',blk:inp.dataset.blk,fields:{}};
      rk[k].fields[inp.dataset.rk]=inp.value;
    });
    Object.values(rk).forEach(x=>ch.push(x));
    // 炸弹专属参数（bomb 块：explosiveType/explosiveMass/mass/caliber/dragCx/…）
    const bk={};
    $$('#tabbox input[data-bk], #tabbox select[data-bk]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      if(inp.value.trim()==='') return;
      const k=inp.dataset.blk;
      bk[k]=bk[k]||{kind:'bomb',blk:inp.dataset.blk,fields:{}};
      bk[k].fields[inp.dataset.bk]=inp.value;
    });
    Object.values(bk).forEach(x=>ch.push(x));
    // 导引头参数（guidance 块：radarSeeker/opticalSeeker/laserSeeker 标量）
    const sk={};
    $$('#tabbox input[data-sk]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      if(inp.value.trim()==='') return;
      const k=inp.dataset.blk;
      sk[k]=sk[k]||{kind:'seeker',blk:inp.dataset.blk,fields:{}};
      sk[k].fields[inp.dataset.sk]=inp.value;
    });
    Object.values(sk).forEach(x=>ch.push(x));
    // 导引头细化（seeker_detail：按 seeker 类型分组编辑，点分路径字段）
    const sd={};
    $$('#tabbox input[data-sd], #tabbox select[data-sd]').forEach(inp=>{
      if(String(inp.value)===String(inp.dataset.orig)) return;
      if(inp.value.trim()==='') return;
      const k=inp.dataset.blk;
      sd[k]=sd[k]||{kind:'seeker_detail',blk:inp.dataset.blk,fields:{}};
      sd[k].fields[inp.dataset.sd]=inp.value;
    });
    Object.values(sd).forEach(x=>ch.push(x));
    // 挂架阻力：container 顶层 dragCx（data-rack-cx）+ 引用武器 dragCx（data-ref-cx）
    $$('#tabbox input[data-rack-cx]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      if(inp.value.trim()==='') return;
      ch.push({kind:'container_dragcx',blk:inp.dataset.rackCx,value:inp.value});
    });
    $$('#tabbox input[data-ref-cx]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      if(inp.value.trim()==='') return;
      ch.push({kind:'ref_weapon_dragcx',blk:inp.dataset.refCx,value:inp.value});
    // 干扰物发射器（countermeasure_*.blk 标量，同型号共享 → global）
    });
    const cm={};
    $$('#tabbox input[data-cm]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      if(inp.value.trim()==='') return;
      const blk=inp.dataset.cmBlk;
      cm[blk]=cm[blk]||{kind:'countermeasure',blk,fields:{}};
      const raw=inp.dataset.int? parseInt(inp.value||0) : inp.value;
      // 口径界面按 mm 显示，存储用 m → 反算（cmCalStore）
      cm[blk].fields[inp.dataset.cm]= inp.dataset.cmMm? String(cmCalStore(inp.value)) : raw;
    });
    Object.values(cm).forEach(x=>ch.push(x));
  }

  // ---- 旧格式舰船：装甲材质（全局 armorclasses.blk，复用 air_material 写路径）
  if(tab==='ship_armor'&&A&&A.oldFormat){
    const mats={};
    $$('#tabbox input[data-mat]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      if(inp.value.trim()==='') return;
      const m=inp.dataset.mat;
      mats[m]=mats[m]||{kind:'air_material',material:m};
      mats[m][inp.dataset.mf]=inp.value;
    });
    Object.values(mats).forEach(x=>ch.push(x));
  }

  // ---- 飞机（装甲材质 / 部件 hp / 气动 / 挂载：三个页签共用同一套 data-* 属性）
  if((tab==='air_armor'||tab==='air_aero'||tab==='air_payload')&&AIR){
    const parts={};
    $$('#tabbox input[data-ap]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      if(inp.value.trim()==='') return;
      const [g,n]=inp.dataset.ap.split('|');
      const k=g+'|'+n;
      parts[k]=parts[k]||{kind:'air_part',unit:curUnit,group:g,name:n};
      parts[k][inp.dataset.af]=inp.value;
    });
    Object.values(parts).forEach(x=>ch.push(x));
    const mats={};
    $$('#tabbox input[data-mat]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      if(inp.value.trim()==='') return;
      const m=inp.dataset.mat;
      mats[m]=mats[m]||{kind:'air_material',material:m};
      mats[m][inp.dataset.mf]=inp.value;
    });
    Object.values(mats).forEach(x=>ch.push(x));
    // 气动（两套方言共用 data-aa 通道；bucket 名必须与后端 wtlib._AERO_BUCKETS 一致）
    const aa={top:{},areas:{},focus:{},aerodynamics:{},stab:{},fin:{},fuselage:{},
              wing:{},wingAreas:{},wingArm:{},fusplane:{},fusplaneAreas:{},
              horstab:{},horstabAreas:{},verstab:{},verstabAreas:{},
              ailerons:{},elevator:{},rudder:{}};
    const vecGroups={};
    $$('#tabbox input[data-aa]').forEach(inp=>{
      const [b,f]=inp.dataset.aa.split('|');
      if(!aa[b]) aa[b]={};                       // 后端以后加 bucket 也不至于整条丢失
      if(inp.dataset.vec2||inp.dataset.vec3){
        (vecGroups[inp.dataset.aa]||(vecGroups[inp.dataset.aa]=[])).push(inp);
        return;
      }
      if(inp.value===inp.dataset.orig) return;
      if(inp.value.trim()==='') return;
      aa[b][f]=inp.value;
    });
    Object.keys(vecGroups).forEach(k=>{
      const [b,f]=k.split('|');
      const g=vecGroups[k].slice().sort((x,y)=>(+x.dataset.vidx||0)-(+y.dataset.vidx||0));
      const arr=g.map(x=>x.value.trim());
      const changed=g.some(x=>x.value!==x.dataset.orig);
      // 向量：2 个（p2）或 3 个（p3, 如 Arm 坐标）都必须给全，缺一个就当没改
      if(changed && arr.length>=2 && arr.every(x=>x!=='')){ if(!aa[b]) aa[b]={}; aa[b][f]=arr; }
    });
    if(Object.values(aa).some(o=>Object.keys(o).length))
      ch.push({kind:'air_aero',unit:curUnit,dialect:(AIR&&AIR.aero&&AIR.aero.dialect)||null,...aa});
    // 出击油量（起飞油量）：MaxFuelMass0 + 各箱 tankN_capacity
    const fuel={kind:'air_fuel',unit:curUnit,fuel:{tanks:{}}};
    let hasFuel=false;
    $$('#tabbox input[data-fu]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      if(inp.value.trim()==='') return;
      fuel.fuel.maxFuelMass0=inp.value;
      hasFuel=true;
    });
    $$('#tabbox input[data-fu-tank]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      if(inp.value.trim()==='') return;
      fuel.fuel.tanks[inp.dataset.fuTank]=inp.value;
      hasFuel=true;
    });
    if(hasFuel) ch.push(fuel);
    // 挂载预设
    const pay={};
    $$('#tabbox input[data-pay]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      if(inp.value.trim()==='') return;
      const seg=inp.dataset.pay.split('|');
      const preset=seg[0];
      pay[preset]=pay[preset]||{kind:'payload',unit:curUnit,preset};
      if(seg[1]==='sum_weapons'){
        pay[preset].sum_weapons=pay[preset].sum_weapons||{};
        pay[preset].sum_weapons[seg[2]]=inp.value;
      }else{
        pay[preset][seg[1]]=inp.value;
      }
    });
    Object.values(pay).forEach(x=>ch.push(x));
  }

  // ---- 动力（坦克「动力」+ 飞机「动力」里共用的 pw_* 输入）
  if((tab==='power'||tab==='air_power')&&A){
    const g=id=>{const e=$('#'+id);return e&&e.value!==e.dataset.orig?e.value:null};
    const hp=g('pw_hp'),rpm=g('pw_rpm'),yaw=g('pw_yaw'),pitch=g('pw_pitch'),bul=g('pw_bul');
    const pmin=g('pw_pmin'),pmax=g('pw_pmax'),ymin=g('pw_ymin'),ymax=g('pw_ymax');
    if(hp!==null||rpm!==null) ch.push({kind:'engine',unit:curUnit,
      horsePowers:hp!==null?String(hpStore(hp)):null,maxRPM:rpm});
    if(yaw!==null||pitch!==null||bul!==null) ch.push({kind:'turret',unit:curUnit,speedYaw:yaw,speedPitch:pitch,bullets:bul});
    if(pmin!==null||pmax!==null||ymin!==null||ymax!==null)
      ch.push({kind:'weapon_pitch',unit:curUnit,pitch:[pmin,pmax],yaw:[ymin,ymax]});
    // 炮镜倍率（data-opt="slot|key"，slot=gunner/commander，key=zoomOutFov/zoomInFov）
    const opt={gunner:{},commander:{}};
    $$('#tabbox input[data-opt]').forEach(inp=>{
      if(inp.value===inp.dataset.orig||inp.value.trim()==='') return;
      const [slot,key]=inp.dataset.opt.split('|');
      opt[slot]=opt[slot]||{};
      opt[slot][key]=inp.value;
    });
    if(opt.gunner.zoomOutFov||opt.gunner.zoomInFov||opt.commander.zoomOutFov||opt.commander.zoomInFov)
      ch.push({kind:'optics',unit:curUnit,gunner:opt.gunner,commander:opt.commander});
    // 传动系统（data-trans 标量 + data-trans-gear 档位）
    const tr={};
    $$('#tabbox input[data-trans]').forEach(inp=>{
      if(inp.value!==inp.dataset.orig&&inp.value.trim()!=='') tr[inp.dataset.trans]=inp.value;
    });
    const gears={};
    $$('#tabbox input[data-trans-gear]').forEach(inp=>{
      if(inp.value!==inp.dataset.orig&&inp.value.trim()!=='') gears[inp.dataset.transGear]=inp.value;
    });
    const gearArr=Object.keys(gears).map(i=>+i);
    if(Object.keys(tr).length||gearArr.length){
      const payload={kind:'transmission',unit:curUnit,...tr};
      if(gearArr.length){
        const max=Math.max(...gearArr);
        payload.gearRatios=Array.from({length:max+1},(_,i)=>gears[i]??null);
      }
      ch.push(payload);
    }
  }

  // ---- 权重 BR（坦克/飞机/舰船通用，直接写 unit-catalog.json）
  if(tab==='br'&&A){
    const v=id=>{const e=$('#'+id);if(!e)return null;
      if(e.value===e.dataset.orig)return null;
      return e.value.trim()===''?null:e.value;};
    const rank=v('br_rank'), battleRating=v('br_br'),
          arcade=v('br_arcade'), realistic=v('br_realistic'), simulator=v('br_simulator');
    /* battleRatingsByMode（陆历 / 陆战全真 / 海战…）：独立字段，只提交改过的，
       形如 {army:{realistic:'11.7'}}；留空 = 不修改。后端不再拿 battleRatings 覆盖它们。 */
    const bym={};
    $$('#tabbox input[data-br-bym]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;          // 没动
      const val=inp.value.trim();
      if(val==='') return;                               // 留空 = 不修改
      const [mode,sub]=String(inp.dataset.brBym||'').split('.');
      if(!mode||!sub) return;
      (bym[mode]=bym[mode]||{})[sub]=val;
    });
    const bymAny=Object.keys(bym).length>0;
    if(rank!==null||battleRating!==null||arcade!==null||realistic!==null||simulator!==null||bymAny){
      const payload={kind:'br',unit:curUnit,rank,battleRating,arcade,realistic,simulator};
      if(bymAny) payload.bym=bym;
      ch.push(payload);
    }
  }
  // ---- 烟雾系统（抛射 / 炮射 / 引擎烟）
  if(tab==='smoke'&&A){
    const sg={kind:'smoke_grenade',unit:curUnit}; let sgAny=false;
    $$('#tabbox input[data-sg-f]').forEach(inp=>{
      if(inp.value===inp.dataset.orig||inp.value.trim()==='') return;
      sg[inp.dataset.sgF]=inp.dataset.int?parseInt(inp.value||0):inp.value; sgAny=true;
    });
    if(sgAny) ch.push(sg);
    const scBy={};
    $$('#tabbox input[data-sc-f]').forEach(inp=>{
      if(inp.value===inp.dataset.orig||inp.value.trim()==='') return;
      const m=inp.dataset.scMod;
      scBy[m]=scBy[m]||{kind:'smoke_cannon',unit:curUnit,modName:m};
      scBy[m][inp.dataset.scF]=inp.dataset.int?parseInt(inp.value||0):inp.value;
    });
    Object.values(scBy).forEach(x=>ch.push(x));
    const se={kind:'smoke_engine',unit:curUnit}; let seAny=false;
    const en=$('#tabbox select[data-se-enable]');
    if(en){ const want=en.value==='1'; const orig=en.dataset.orig==='1';
      if(want!==orig){ se.enable=want; seAny=true; } }
    $$('#tabbox input[data-se-f]').forEach(inp=>{
      if(inp.value===inp.dataset.orig||inp.value.trim()==='') return;
      se[inp.dataset.seF]=inp.value; seAny=true;
    });
    if(seAny) ch.push(se);
  }

  // ---- 飞机发动机 / 质量（问题 9：已从「气动」移到「动力」页；写 flightmodels/fm/<unit>.blk）
  if(tab==='air_power'&&AIR&&AIR.engines){
    const byName={}; let any=false;
    $$('#tabbox input[data-aeng]').forEach(inp=>{
      if(inp.value===inp.dataset.orig||inp.value.trim()==='') return;
      const parts=String(inp.dataset.aeng).split('|');
      const nm=parts[0], f=parts[1], src=parts[2]||nm;
      byName[nm]=byName[nm]||{name:nm, srcName:src};
      byName[nm][f]=inp.value; any=true;
    });
    const mass={};
    $$('#tabbox input[data-amass]').forEach(inp=>{
      if(inp.value===inp.dataset.orig||inp.value.trim()==='') return;
      mass[inp.dataset.amass]=inp.value; any=true;
    });
    /* 高级参数组（推力基准 / 推力网格缩放 / 油量倍率 / 油耗绝对值 / 油耗倍率 / 空重）：
       留空 = 不改；非法值静默跳过（点「应用本组到内存」时会 toast 并整体拒交）。
       合法项并入同一条 air_engine change，一次提交。 */
    const ae=airEngineAdvCollect();
    (ae.engines||[]).forEach(x=>{
      const rec=byName[x.name]||(byName[x.name]={name:x.name, srcName:x.srcName||x.name});
      if(x.thrustMax0!=null) rec.thrustMax0=x.thrustMax0;
      if(x.tableThrustMult!=null) rec.tableThrustMult=x.tableThrustMult;
      any=true;
    });
    Object.assign(mass, ae.mass||{});
    if(ae.n) any=true;
    if(any){
      const payload={kind:'air_engine', unit:curUnit, engines:Object.values(byName), mass};
      // 油耗/油量是 change 顶层字段（后端 ch.get('fuelBurn')/ch.get('fuelMult')），不是塞进 engines
      if(ae.fuelMult!=null) payload.fuelMult=ae.fuelMult;
      if(ae.fuelBurn!=null) payload.fuelBurn=ae.fuelBurn;
      if(ae.fuelBurnMult!=null) payload.fuelBurnMult=ae.fuelBurnMult;
      ch.push(payload);
    }
  }

  // ---- APS 主动防御（坦克）：顶层标量 + 向量(targetSpeed/verAngles/horAngles) + 各 module 标量 ----
  // 说明：APS 面板另有「写入以上 APS 参数」按钮；这里补一条，保证点全局「保存并安装」时
  // 也不会把面板里改过的 APS 数值丢掉（此前这些 input 根本不在 collectChanges 里）。
  {
    const f={}, mods={};
    $$('#tabbox input[data-aps-f]').forEach(inp=>{
      if(inp.value.trim()===''||inp.value===inp.dataset.orig) return;
      f[inp.dataset.apsF]=parseFloat(inp.value);
    });
    $$('#tabbox .aps-mod').forEach(row=>{
      const m={};
      row.querySelectorAll('input[data-aps-mf]').forEach(inp=>{
        if(inp.value.trim()===''||inp.value===inp.dataset.orig) return;
        m[inp.dataset.apsMf]=parseFloat(inp.value);
      });
      if(Object.keys(m).length) mods[row.dataset.apsMod]=m;
    });
    const vec={};
    $$('#tabbox input[data-aps-vec]').forEach(inp=>{
      const k=inp.dataset.apsVec, i=+inp.dataset.apsIdx;
      if(inp.value.trim()===''||inp.value===inp.dataset.orig) return;
      (vec[k]=vec[k]||[null,null])[i]=parseFloat(inp.value);
    });
    for(const k in vec){
      if(vec[k][0]==null||vec[k][1]==null){ toast('APS '+k+'：下限/上限都要填'); continue; }
      if(vec[k][0]>vec[k][1]){ toast('APS '+k+'：下限不能大于上限'); continue; }
      f[k]=vec[k];
    }
    if(Object.keys(f).length||Object.keys(mods).length)
      ch.push({kind:'aps',unit:curUnit,on:true,fields:Object.assign({},f,{modules:mods})});
  }

  // ---- 最大挂载重量（WeaponSlots/maxloadMass，飞机） ----
  {
    const ll={kind:'loadout_limit',unit:curUnit}; let any=false;
    $$('#tabbox input[data-ll]').forEach(inp=>{
      if(inp.value.trim()===''||inp.value===inp.dataset.orig) return;
      ll[inp.dataset.ll]=inp.value; any=true;
    });
    if(any) ch.push(ll);
  }

  return ch;
}

/* 一键保存：收集当前页改动 → 应用 + 安装 合一（/api/save 带 install:true） */
/* 批量修改（全员）：目前支持「发动机马力」——坦克 VehiclePhys/engine/horsePowers、
   飞机 EngineN/Main/Power；绝对值或倍数；分批（每批 300 台）循环直到改完。
   改动只进内存，最后仍需点「保存并安装到游戏」落盘。 */
async function bulkEditDialog(){
  $('#dlg').innerHTML=`<h3>${esc(I18N.t('ui.text.10761'))}</h3>
    <div class="alert info">${esc(I18N.t('ui.text.10762'))}</div>
    <div class="kv">
      <div style="grid-column:1/-1"><label>${esc(I18N.t('ui.text.10763'))}</label>
        <select id="bk_field" style="width:100%">
          <option value="power">${esc(I18N.t('ui.text.10764'))}</option>
        </select></div>
      <div style="grid-column:1/-1"><label>${esc(I18N.t('ui.text.10765'))}</label>
        <select id="bk_mode" style="width:100%">
          <option value="mul">${esc(I18N.t('ui.text.10766'))}</option>
          <option value="abs">${esc(I18N.t('ui.text.10767'))}</option>
        </select></div>
      <div><label>${esc(I18N.t('ui.text.10768'))}</label>
        <input id="bk_value" value="2" style="width:100%"></div>
      <div><label>${esc(I18N.t('ui.text.10769'))}</label>
        <select id="bk_scope" style="width:100%">
          <option value="all">${esc(I18N.t('ui.text.10770'))}</option>
          <option value="tank">${esc(I18N.t('ui.text.10771'))}</option>
          <option value="air">${esc(I18N.t('ui.text.10772'))}</option>
        </select></div>
    </div>
    <div class="foot"><button class="ghost" data-close>取消</button>
      <button class="primary" id="bk_go">${esc(I18N.t('ui.text.10773'))}</button></div>`;
  $('#dlg').classList.add('open'); $('#mask').classList.add('open');
  $$('#dlg button[data-close]').forEach(b=>b.onclick=closeDlg);
  $('#bk_go').onclick=async()=>{
    const mode=$('#bk_mode').value, scope=$('#bk_scope').value;
    const raw=($('#bk_value').value||'').trim();
    const val=Number(raw);
    if(!raw||isNaN(val)||val<=0){ toast(I18N.t('ui.text.10774')); return; }
    if(mode==='mul'&&(val<0.05||val>100)){ toast(I18N.t('ui.text.10775')); return; }
    if(mode==='abs'&&(val<1||val>100000)){ toast(I18N.t('ui.text.10776')); return; }
    if(!confirm(I18N.t('ui.text.10777',{t1:mode==='abs'?val:String(val),t2:scope}))) return;
    const btn=$('#bk_go'); btn.disabled=true;
    let offset=0, changed=0, skipped=0, total=null, rounds=0;
    try{
      while(true){
        const j=await post('/api/save',{changes:[{kind:'bulk_power',mode,value:val,scope,offset,limit:300}]});
        const r=(j.results||[])[0]||{};
        if(!j.ok||r.ok===false){ toast(I18N.t('ui.toast.10779')+esc(r.error||j.error||''),15000,true); btn.disabled=false; return; }
        total=r.total; changed+=(r.changed||0); skipped+=(r.skipped||0);
        rounds++; offset=r.done||0;
        toast(I18N.t('ui.toast.10780',{t1:offset,t2:total,t3:changed}),3000);
        if(!r.remaining||r.remaining<=0) break;
      }
      appliedChanges+=changed;
      updateDirtyBadge();
      closeDlg();
      toast(I18N.t('ui.toast.10778',{t1:changed,t2:skipped}),16000);
      if(curUnit) await openUnit(curUnit);
    }catch(e){
      toast(I18N.t('ui.toast.10779')+esc((e&&e.message)||e),15000,true); btn.disabled=false;
    }
  };
}
$('#btnBulk').onclick=()=>bulkEditDialog();

$('#btnInstall').onclick=async()=>{
  const changes=collectChanges();
  // 只有 Mod/ 目录（跨国/自定义副本）的改动：这些文件写盘即生效，游戏启动时自己重建资源，
  // 没有可「打包安装」的东西 —— 给出明确说明，不报错、也不让按钮看起来坏了。
  if(!changes.length && !appliedChanges && MODS_PENDING>0){
    toast('跨国 / 自定义副本已经写进 Mod/wt_cross_nation（'+MODS_PENDING+' 项）：不需要「安装」。'
          +'完全退出游戏再启动，游戏会自动 prepare_mods + 重建资源后生效。',14000);
    return;
  }
  if(!changes.length&&!appliedChanges){ toast('没有检测到改动'); return; }
  if(!confirm('将解包→写改动→重打包→digest 校验→备份→同时写入两处→七项完整性。\n请先完全关闭游戏。继续？'))return;
  $('#btnInstall').disabled=true;$('#btnInstall').textContent='安装中…';
  toast('正在装机（重打包→digest→备份→双写→完整性），约 20~30 秒，别关窗口',60000);
  const j=await post('/api/save',{changes,install:true,tag:'webtool'});
  $('#btnInstall').textContent='保存并安装到游戏';
  const rep=j&&j.install;
  if(j&&j.ok){
    appliedChanges+=changeFieldCount(changes);   // 这批改动已进内存（按字段计数）
    refreshOrigAfterSave();
    if(rep&&rep.ok){
      appliedChanges=0;                          // 安装成功 → 内存改动已落盘
      // B6：装机后磁盘已变 → 前端所有缓存都要失效，否则再点回载具/弹药库还是旧数据
      try{ UNIT_CACHE.clear(); }catch(e){}
      AMMO_CAT=null; CMP_LIB=null; CMP_POOL=[]; RACK_LIB=null; V3=null; V3SHOWN=null;
      // 安装结果分两类：写进容器 ≠ 游戏里能挂；自制武器要挂到挂点才可见
      const _ms=rep.mountSummary;
      const _extra=_ms?('　'+_ms.containerNote+(_ms.mountNote?('；'+_ms.mountNote):'')):'';
      // 离线端后端还读两个 JSON：不同步 → 机库能选、出生报「无效的载具挂载预设 / Unknown spawn weapon preset」
      const _ds=rep.dataSync;
      const _dsTxt=(_ds&&_ds.ok&&!_ds.skipped)
        ? ('　后端挂载校验：weapon-entitlements '+(_ds.entitlementUnits??0)+' 单位 / respawn-support-catalog '
           +(_ds.catalogUnits??0)+' 单位已同步（后端有缓存，需完全退出并重启离线端才生效）')
        : ((_ds&&_ds.error)?('　后端挂载校验同步失败：'+esc(_ds.error)):'');
      toast('安装成功　sha=('+Object.entries(rep.sha||{}).map(([k,v])=>k+':'+v.slice(0,8)).join(' ')+
        ')　完整性 [OK] '+(rep.integrity?.ok_lines??'?')+' 项'+_extra+_dsTxt,17000);
      V3=null; V3SHOWN=null;
      await loadUnits();                      // 刷新载具列表/科技树（装机可能改了 shop/wpcost，避免显示旧数据）
      if(mode==='ammo'){ AMMO_CAT=null; renderAmmoCatalog(); }
      else if(curUnit) await openUnit(curUnit);
    }else{
      // 第一次安装失败（常见：游戏进程刚退出还锁着容器 / ACL 短暂占用）：
      // 改动仍在内存里（服务端失败时不清 edited），这里**自动重试一次**，
      // 等价于用户手动点第二次（第二次之所以"秒成功"就是走这条路）。
      toast(I18N.t('ui.toast.10750')+'\n'+esc((rep&&rep.error)||''),12000,true);
      const j2=await post('/api/save',{changes:[],install:true,tag:'webtool'});
      const rep2=j2&&j2.install;
      if(j2&&j2.ok&&rep2&&rep2.ok){
        appliedChanges=0;
        try{ UNIT_CACHE.clear(); }catch(e){}
        AMMO_CAT=null; CMP_LIB=null; CMP_POOL=[]; RACK_LIB=null; V3=null; V3SHOWN=null;
        const _ms2=rep2.mountSummary;
        const _extra2=_ms2?('　'+_ms2.containerNote+(_ms2.mountNote?('；'+_ms2.mountNote):'')):'';
        toast(I18N.t('ui.toast.10752')+'　sha=('+Object.entries(rep2.sha||{}).map(([k,v])=>k+':'+v.slice(0,8)).join(' ')+
          ')　完整性 [OK] '+(rep2.integrity?.ok_lines??'?')+' 项'+_extra2,17000);
        await loadUnits();
        if(mode==='ammo'){ AMMO_CAT=null; renderAmmoCatalog(); }
        else if(curUnit) await openUnit(curUnit);
      }else{
        toast(I18N.t('ui.toast.10751')+esc((rep2&&rep2.error)||(j2&&j2.error)||'未知错误'),24000,true);
      }
    }
  }else{
    const bad=(j&&j.results||[]).filter(r=>!r.ok);
    toast('保存失败：'+(bad.length?bad.map(b=>esc(b.kind+' → '+b.error)).join('；'):esc((j&&j.error)||'未知错误')),12000);
  }
  updateDirtyBadge();
};

/* 编辑即脏：任何输入变化都刷新「已改 N 项」徽章与按钮态（防抖） */
let dirtyDebounce=null;
$('#tabbox').addEventListener('input',()=>{
  clearTimeout(dirtyDebounce);
  dirtyDebounce=setTimeout(updateDirtyBadge,150);

/* ==================================================================== 备份 / 回滚 */
});
$('#supportClose').onclick=()=>{const b=$('#supportBubble');if(b)b.style.display='none'};
$('#btnStop').onclick=async()=>{
  if(!confirm('确定停止 WT 改模工具吗？（会结束 8850 端口的服务进程）')) return;
  try{ await post('/api/shutdown',{}); }catch(e){}
  toast('已停止，可以关闭此页面了');
  setTimeout(()=>{document.body.innerHTML='<div class="hint" style="padding:40px;text-align:center">WT 改模工具已停止。</div>'},300);
};
/* 跨国 / 自定义副本写盘后立刻刷新「Mod 待生效」状态（顶栏徽章 + 保存按钮） */
async function refreshModsPending(){
  try{
    const st=await api('/api/status');
    if(st){ window._status=st; }
    const m=(st&&st.mods)||{};
    MODS_PENDING=m.pending?Math.max(1,Number(m.value||m.count||0)||1):0;
    updateDirtyBadge();
  }catch(e){ /* 刷不到就等下一次轮询 */ }
}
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
    <div style="margin-top:10px"><b>已有的跨国副本</b></div>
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
$('#btnCross').onclick=crossNationDialog;
/* 复制载具（本国）：把当前载具在本国高级载具栏复制 N 份（复用跨国复制的 mod 系统） */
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
    <div style="margin-top:10px"><b>已有的复制副本</b></div>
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
$('#btnDup').onclick=duplicateDialog;
$('#btnBackups').onclick=async()=>{
  const raw=await api('/api/backups');
  const list=Array.isArray(raw)?raw:((raw&&raw.items)||[]);
  const meta=Array.isArray(raw)?{}:(raw||{});
  if(!Array.isArray(list)&&!list.length&&!(raw&&(raw.ok||raw.items))){toast('读取备份失败');return}
  const totalMB=((meta.totalBytes||list.reduce((a,b)=>a+(b.size||b.aces||0),0))/1048576).toFixed(0);
  $('#dlg').innerHTML=`<h3>备份 / 回滚</h3>
    <div class="alert info">每次装机前都会把容器 + 清单整体备份到 <code>work/_before-&lt;tag&gt;-&lt;时间戳&gt;</code>，并附 <code>backup.json</code>（版本 + 各文件 sha256，回滚前会校验）。
    按要求只保留最近 <b>${meta.keep??8}</b> 份、总量上限 <b>${meta.maxMb??800} MB</b>；当前共 <b>${meta.count??list.length}</b> 份 / <b>${totalMB} MB</b>（下表最多列 40 条）。
    回滚前会先校验备份版本与摘要，不符直接拒绝（不会写坏客户端）；回滚会先把“当前”状态再备份一次，所以回滚本身也能回滚。</div>
    <table><thead><tr><th>时间</th><th>目录</th><th>内容</th><th></th></tr></thead><tbody>
    ${list.map(b=>`<tr><td>${esc(b.time)}</td><td class="pname">${esc(b.name)}</td>
      <td class="hint">${b.aces?(b.aces/1048576).toFixed(1)+'MB aces ':''}${b.has_char?'char ':''}${b.has_lang?'lang ':''}${b.has_meta?'校验✅ ':'无校验 '}${b.has_catalog?'catalog ':''}</td>
      <td><button class="sm" data-restore="${esc(b.dir)}">回滚到它</button></td></tr>`).join('')}
    </tbody></table>
    <div class="foot"><button class="ghost" data-cleanup title="按保留策略删掉旧备份（保留最近 ${meta.keep??8} 份、上限 ${meta.maxMb??800} MB）">清理旧备份</button>
      <button class="ghost" data-close>关闭</button></div>`;
  $('#dlg').classList.add('open');$('#mask').classList.add('open');
  $$('#dlg button[data-close]').forEach(b=>b.onclick=closeDlg);
  const cl=$('#dlg button[data-cleanup]');
  if(cl) cl.onclick=async()=>{
    cl.disabled=true; cl.textContent='清理中…';
    const j=await post('/api/backups/cleanup',{});
    if(j&&j.ok){
      toast(`已清理 ${(j.removed||[]).length} 份旧备份，释放 ${((j.freedBytes||0)/1048576).toFixed(1)} MB；剩余 ${j.kept} 份`,8000);
      closeDlg(); $('#btnBackups').click();
    }else{ toast('清理失败：'+esc((j&&j.error)||'未知错误'),7000); cl.disabled=false; cl.textContent='清理旧备份'; }
  };
  $$('#dlg button[data-restore]').forEach(btn=>btn.onclick=async()=>{
    if(!confirm('回滚到 '+btn.dataset.restore+' ？\n（会先校验备份版本与 sha256；当前状态会先自动备份）'))return;
    const j=await post('/api/restore',{dir:btn.dataset.restore});
    closeDlg();
    if(j.ok&&j.ok!==false) toast('回滚完成，完整性 [OK] '+(j.integrity?.ok_lines??'?')+' 项',9000);
    else toast('回滚失败：'+esc(j.error||('回滚后完整性异常 '+(j.integrity?.bad_lines??'?'))),12000);
    appliedChanges=0; curKind=null; M=null; AIR=null;
    await loadUnits(); if(curUnit) openUnit(curUnit);
  });
};

/* ==================================================================== 更新通知 */
/* 一次只显示一个版本（分页）：头部「第 N / M 页」+ 版本号旁「最新」标签；
   「详情」= 另开一个二级模态窗（盖在更新日志之上、内部滚动），关闭后仍停在本页；
   「上一页 / 下一页」按版本翻页，翻页自动收起详情并回到顶部。
   数据按 新 → 旧 排；正文沿用原来的 .changelog h4 / h5 / ul 结构，详情里的表格用 .cld-body table。 */
const CHANGELOG_PAGES=[
  {v:'v3.9.1', body:`
    <h4>v3.9.1 · 2026-12-12 <span class="tag ok">最新</span></h4>
    <p>本版重点：<b>改装件 effects 覆写层</b>（"改了没生效/只改表层"的总根因）修复 + 全代码体系审计。</p>
    <ul>
      <li><b>改装件 effects 覆写层</b>：游戏在载具 blk 顶层之上还有一层改装件 <code>effects</code> 快照（烟雾弹等 66/129 台坦克都有），工具以前只改顶层 → 被盖回。现在新增通用 <code>write_with_effects</code>，改字段时同步 effects，并显示「生效值 · 被 XX 覆盖」。</li>
      <li><b>装填时间修复</b>：原来只写炮文件 shotFreq，改为写载具 blk 的 <code>Weapon/shotFreq</code>（游戏真读）+ 炮文件 + effects 三写。</li>
      <li><b>雷达"被覆盖"修复</b>：激光测距仪 effects 会换 sensors，且曾残留猎豹雷达；新增「恢复原车 sensors」按钮 + 按 sensor 条目合并（不再吞另一部雷达）。</li>
      <li><b>炮塔转速/射界生效</b>：<code>speedYaw/speedPitch/limits/limitsTable</code> 同步 effects；空写/字段不匹配报错（不再静默成功）。</li>
      <li><b>联动补全</b>：<code>CHANGE_GROUPS</code> 补全炮塔/射界/装填/经济/航电等，改一处相关窗口同步刷新。</li>
      <li><b>完整代码体系审计</b>：20KB 审计报告 + 知识库新增「改装件 effects 覆写层」章节。</li>
    </ul>`},
  {v:'v3.9.0', body:`
    <h4>v3.9.0 · 2026-12-12</h4>
    <p>本版重点：<b>繁體中文（臺灣）语种</b>、乘员经验溢出修复。</p>
    <ul>
      <li><b>繁體中文（臺灣）</b>：新增第六语种 zh-TW，繁体字 + 台湾军事术语（飞弹/战车/潜舰/雷射/火砲/車組/掛載/彈鏈…），载具名一并繁体化，台湾常用字体（微軟正黑體/新細明體）。</li>
      <li><b>乘员经验溢出修复</b>：乘员研发经验累计超 1000 万导致结算报错，新增「修复乘员经验溢出」按钮 + 后端补丁根治。</li>
    </ul>`},
  {v:'v3.8.9', body:`
    <h4>v3.8.9 · 2026-12-12</h4>
    <p>本版重点：<b>系统联动</b>（改一处、相关面板同步刷新）、<b>APS 弹速可调</b>、<b>飞机雷达换型</b>。</p>
    <ul>
      <li><b>系统联动</b>：新增字段联动机制（后端 FIELD_LINKS + save 返回 touched + 前端 afterSave 重渲染 + data-link 镜像），改弹药/干扰弹/装甲/雷达/气动/动力后，其它页面/本页联动数据自动刷新。</li>
      <li><b>APS 可调拦截弹速</b>：主动防御系统加"拦截目标弹速范围 + 垂直/水平视场角"；并修了 APS 参数面板之前"改了不提交"的 bug。</li>
      <li><b>飞机雷达换型</b>：雷达页支持换不同型号雷达（本机 sensor 引用），带来源校验 + 全局共享提示。</li>
      <li><b>跨国复制无炮弹/动力装载修复</b>：改用 base=母体+country，改装件/弹药/动力从母体克隆，不再和宿主车错配。</li>
    </ul>`},
  {v:'v3.8.8', body:`
    <h4>v3.8.8 · 2026-12-12</h4>
    <p>本版重点：<b>飞机 3D 内部结构件</b>、<b>气动/雷达「简易模式」</b>、以及一批 P0/P1 修复。</p>
    <ul>
      <li><b>飞机 3D 内部结构件（游戏同款内构）</b>：翼梁/操纵钢索/发动机/装甲板/油箱的真实几何其实在 <code>&lt;model&gt;_collision</code>（<code>aircrafts/*_aircraft_logic.grp</code>），之前一直找错地方。现在 3D 显示真实内构 + 平滑视觉模型主体，hover/点选才实体高亮，可联动「内部件」列表改 hp/强度。</li>
      <li><b>气动「简易●详细」模式</b>：机动性 / 稳定性 / 极速 / 机体强度 4 个滑块，一键联动几十个底层气动字段（机体强度联动部件 HP），带实时预览 + 预设，不用懂专业术语。</li>
      <li><b>雷达「原版●倍率」模式</b>：搜索距离 / 扫描周期 / 扇区宽度 / 显示量程 / 可跟踪目标数 5 个倍率，一键缩放雷达参数。</li>
      <li><b>坦歼稳定器修复</b>：稳定器注入补 turret 驱动引用（verDriveDm/horDriveDm/shootingDmPart），坦克歼击车也能装双稳。</li>
      <li><b>俯仰角单边修改</b>：只改俯角下限或上限之一即可，留空那边自动用原值。</li>
      <li><b>纯删除不写盘修复</b>：删除自制武器/预设/子弹药变体后点「保存并安装」，现在会真把文件从容器剔除（之前"删了又回来"）。</li>
      <li><b>一键套娃</b>：修弹药库为空（遍历漏递归顶层 groups）；挂架下拉显示中文名。</li>
    </ul>`},
  {v:'v3.8.7', body:`
    <h4>v3.8.7 · 2026-12-11</h4>
    <p>本版为 <b>P0 稳定版</b>：重点修登录服务崩溃、改装件装不上/不生效、自制弹药误判原版等。</p>
    <ul>
      <li><b>登录服务崩溃修复</b>：导入新载具后 catalog 缺 <code>fullModsIncluded</code> 字段，导致后端登录时 KeyError、报「本地登录服务响应失败」。现在工具启动自检自动补齐 catalog 必需字段，并有 <code>catalog-repair</code> 一键修复接口。</li>
      <li><b>改装件装不上/不生效修复</b>：游戏存档权威是 <code>profile.sqlite3</code>（不是 <code>profile.json</code>），工具加改装件时现在会自动同步 sqlite3 的 owned/enabled/research + catalog；并修了「旧版抄母体车专用 id（如 T-90A 的激光测距 id 抄给虎王）导致装了没效果」的问题（别名迁移到真实 id）。新增「一键同步改装件账本」（顶栏按钮，全量修复）。</li>
      <li><b>自制弹药误判原版修复</b>：<code>_user67</code>/<code>_user2</code> 这类命名以前被错判成原版弹，现在正确识别为「自制」，且不再依赖旧工具目录的自制清单。</li>
      <li><b>强制删除</b>：自制弹药删不掉时可加 <code>force</code> 强制删除（后端已支持）。</li>
      <li><b>弹药链诊断</b>：新增 <code>/api/ammo-chain</code>，逐环诊断弹药为什么局内不显示。</li>
      <li><b>炮塔俯角不生效修复</b>：部分载具主炮不在第 0 门（如 cn_hq_17 主炮在第 1 门），旧代码只改第 0 门。</li>
      <li><b>一键套娃</b>：修复对话框「弹药库无弹药」（遍历没递归 items）。</li>
      <li><b>启动 ACL 兜底</b>：资源包被系统权限锁住时不再抛 Python 堆栈崩溃，改为自动 UAC 提权修复 + 友好提示。</li>
    </ul>`},
  {v:'v3.8.6', body:`
        <ul>
          <li>修复：装机误拒「序列化往返校验失败」（Float2 -0.0 数值等价误判）。</li>
          <li>载具一键还原改走干净基线（每车原始快照 + 原版备份跨版本合并），不再写回坏值。</li>
          <li>弹链：新增「删弹链」；只有默认弹链的炮前端提前禁用。</li>
          <li>机枪弹匣改不动（写错字段）：容量由 <code>bulletsCartridge</code> 决定。</li>
          <li>坦克极速/倒车真正可改：目标极速反算传动比 + 补齐传动机构字段。</li>
          <li>雷达：字段中文标签 + 分组 + 数据链接战数。</li>
          <li>螺旋桨机弹道计算机不再默认误勾选。</li>
          <li>报错可诊断 + 负索引修复 + BR 上限 20→100 + 慢炮射速显示「秒/发」+ i18n 五语补全。</li>
        </ul>
    <h4>v3.8.2 · 2026-12-09</h4>
        <ul>
          <li>挂载：点预设编组行首展开明细（最末一行展开会自动滚进视野），按钮改事件委托，重渲染后不再失效。</li>
          <li>挂载：<b>加挂架 / 添加</b> 成功后自动写进当前预设编组（<code>Weapon{slot,preset}</code>），综合图格子立刻出现预览，游戏里也能选到。</li>
          <li>挂载：新增「<b>改挂架</b>」独立入口（挂载页 + 玩家自制武器页）：选复合挂架 → 换它引用的弹药，不校验兼容性。</li>
          <li>挂载：换挂架弹时会按新弹药重算容器的 <code>blk</code> / <code>trigger</code> / <code>iconType</code>（外观 <code>mesh</code> 保留），支持同时设发数（<code>bullets</code>，如全部 ×8）。</li>
          <li>弹药目录：自制挂架（<code>weapons/containers/*_user.blk</code>）也收进「玩家自制武器」，不再找不到。</li>
          <li>3D 预览：六视图（前/后/顶/底/左/右）+ 物理原点（坦克方向机 / 飞机气动中心 / 舰船水线）。</li>
          <li>3D 预览：多层爆反（<code>ex_armor_*</code>）默认实体渲染 + 逐块描边。</li>
          <li>修复：状态轮询双链自我繁殖导致请求堆积（上万条 pending → <code>ERR_INSUFFICIENT_RESOURCES</code>、页面卡死点不动），改为单链 + 防重入。</li>
        </ul>
        <h4>v3.8.1 · 2026-12-09</h4>
    <div class="announce">
      <p class="announce-t">【更新通告】</p>
      <p>挂载页与自制武器补丁：修好矩阵 +/− 与展开视图「删除」缺参数（点了报「缺少 slot」）；自由挂载给空空导弹选 emitter 不再落到火箭巢/副油箱；修掉「玩家自定义挂载」免费行带 <code>validIfBought</code> 导致无法出击的根因；新增「删除自制武器」功能。</p>
    </div>
    <h5>修复</h5>
    <ul>
      <li><b>挂载矩阵「＋/－」报错</b>：点加减只传了预设名和弹药，没传 <code>slot</code>(挂点 index) 与 <code>preset</code>(WeaponPreset 名) → 后端报「缺少 slot」，加减不生效；已补齐 <code>data-slot</code>/<code>data-preset</code>。</li>
      <li><b>展开视图「删除」报错</b>：同一类漏参，展开明细里的「删除」也没带 <code>data-slot</code>/<code>data-preset</code>，已补齐。</li>
      <li><b>自由挂载 AAM 落到火箭巢/副油箱</b>：挂点里没有 trigger 匹配的预设时，兜底照抄「第一个预设」的 emitter（火箭巢或副油箱），导致弹药显示错、也打不了；现在按武器类别挑 emitter —— 导弹/炸弹走 pylon/rail/launcher/rack，火箭走 pod，副油箱走 drop_tank，并优先「trigger 一致且 emitter 合适」的模板。</li>
      <li><b>玩家自定义挂载无法出击</b>：新建预设编组从默认编组 deepcopy 时 <code>maxCount</code> 被剥掉、但 <code>validIfBought</code> 没剥，免费行带着它会按「0 发弹药」判并拒绝出击；已把 <code>validIfBought</code> 加进 <code>_PRESET_STRIP</code>。开机修复也会顺手清掉旧版本造出的这类坏行。</li>
    </ul>
    <h5>新增</h5>
    <ul>
      <li><b>删除自制武器</b>：「自制」页每张武器卡片新增「✕ 删除」按钮，后端配套新增 <code>custom_weapon_remove</code> 命令：清掉 <code>_custom_weapons.json</code> 配方 + aces 容器文件；若它仍挂在挂点上，会提示先到挂载页卸掉再安装。</li>
      <li><b><code>hardpoint_set_emitter</code> 命令</b>：可直接修改「某挂点 / 某预设」的 <code>Weapon.emitter</code>，用于修已经挂错节点的弹药。</li>
    </ul>`},
  {v:'v3.8.0', body:`
    <h4>v3.8.0 · 2026-12-09</h4>
    <div class="announce">
      <p class="announce-t">【更新通告】</p>
      <p>挂载页重做：<b>15 列挂点矩阵</b>（行=预设编组、列=挂点，按 tier 对称落位、灰/绿/亮三态）+ 悬停参数卡 + 逐挂点展开视图；<b>预设编组可新建/删除</b>，往里加弹药自动算 weaponmask。顺带修了弹药中文名、示意图方向、重复提示框。</p>
    </div>
    <h5>新增（2026-12-09）</h5>
    <ul>
      <li><b>挂载综合图</b>：固定 15 列网格，列 = 挂点位置（按 <code>tier</code> 偏移 +7~−7 换算，左翼尖→中线→右翼尖），行 = 预设编组。三种格子：亮色=已挂、绿色=空可挂（点「＋」加）、深灰=该机型没这个挂点。首列和表头冻结，纵向滚动。</li>
      <li><b>悬停参数卡</b>：鼠标放在图标上显示弹药详情（类别、质量、长度/口径、装药、速度、射程、过载、发动机、blk 路径），数值用官方中文名。</li>
      <li><b>展开视图</b>：点预设名展开，逐个挂点列出该编组的挂载（按物理顺序，<b>空挂点也列出来</b>），可直接「添加」。 </li>
      <li><b>预设编组可新建/删除</b>：「＋预设编组」真的新建一个全空编组（同时写 <code>unit blk</code> 的 <code>weapon_presets</code>、<code>weaponPresets/&lt;名&gt;.blk</code>、wpcost 的 <code>weapons/&lt;名&gt;</code>）；编组可删除（默认编组保护）；往格子加/减弹药会自动重算 <code>weaponmask</code>。</li>
      <li><b>示意图</b>：新增「正面（机鼻向后看）」视图，俯视图坐标轴修正（之前整机躺倒 90°），并剔除尾焰/燃烧特效节点（<code>jet_flame</code>、<code>fire1_*</code>）避免轮廓长出一截火焰。</li>
    </ul>
    <h5>修复（2026-12-09）</h5>
    <ul>
      <li><b>弹药中文名</b>：挂载条目的中文名以前只对「挂架（container）」生成，普通炸弹/导弹缺失（A-10A 121 个条目里 70 个显示内部 ID）；现在全部用官方武器名表查，452/452 命中。</li>
      <li><b>重复提示框</b>：挂载格子同时挂了原生 <code>title</code> 和自定义参数卡，鼠标移上去弹两个框；已去掉原生 title。</li>
      <li><b>装甲说明串页</b>：飞机各页共用的标题函数里硬编码了「装甲是材质类」的说明，导致挂载/弹药/动力页顶部都挂着一块装甲说明；现在只留在装甲页。</li>
      <li><b>格子尺寸</b>：挂载格子放大一档（109×64），图标 54×39，观看更清楚。</li>
    </ul>`},
  {v:'v3.7.1', body:`
    <h4>v3.7.1 · 2026-12-08</h4>
    <div class="announce">
      <p class="announce-t">【更新通告】</p>
      <p>修「改权重后游戏卡片显示不变」：权重保存现在同时写分房逻辑和卡片显示两份数据。</p>
    </div>
    <h5>修复（2026-12-08）</h5>
    <ul>
      <li><b>权重显示不同步</b>：分房权重在客户端有两份数据——<code>data/unit-catalog.json</code> 管分房逻辑、<code>char.vromfs.bin</code> 的 <code>economicRank*</code> 管载具卡片/科技树显示。以前只写了前者，导致「右上角分房已变、卡片仍是旧值」。现在保存时同步反算写入 <code>economicRank*</code>（含飞机陆历 <code>economicRankTankHistorical</code> / <code>economicRankTankSimulation</code>、海战 <code>economicRankShip*</code>）。</li>
      <li><b>battleRating 与 arcade 联动</b>：实测 3490 台载具这两个值恒等，以前分开写会写出自相矛盾的数据；现在写任一，两处同步（都填且冲突时以 battleRating 为准并提示）。</li>
      <li><b>大小写不敏感匹配</b>：<code>wpcost.blk</code> 的 unit 键大小写与目录不一致时（如 <code>Tiger</code> vs <code>tiger</code>）也能正确定位。</li>
      <li><b>同步失败可见</b>：找不到 wpcost 条目或该模式字段时不再静默——返回 note 并在保存时提示「只写了逻辑、卡片未同步」。</li>
    </ul>`},
  {v:'v3.7.0', body:`
    <h4>v3.7.0 · 2026-12-08</h4>
    <div class="announce">
      <p class="announce-t">【更新通告】</p>
      <p>飞机的「陆历权重」可独立修改；更新日志支持英/日/韩/俄四语言；40 台安装器补上模型描述符合并。</p>
    </div>
    <h5>新增 / 修复（2026-12-08）</h5>
    <ul>
      <li><b>陆历权重独立修改</b>：权重页新增「陆地 / 舰队权重（battleRatingsByMode）」独立输入（陆历 army.realistic / 陆战全真 army.simulator / 海战街机·历史 fleet.*），不再被空战权重强制同步。</li>
      <li><b>更新日志四语言</b>：更新日志全部 14 页翻译成英/日/韩/俄，切语言时跟着切，缺页自动回退中文。</li>
      <li><b>40 台安装器补全模型描述符</b>：install_worker 新增 dynModelDesc 合并（只补缺失不覆盖），修 vn_20 等模型加载崩溃。</li>
    </ul>`},
  {v:'v3.6.9', body:`
    <h4>v3.6.9 · 2026-12-08</h4>
    <div class="announce">
      <p class="announce-t">【更新通告】</p>
      <p>界面字体可切换（宋体/仿宋/楷体/等线…），修弹药编辑 3 个 BUG，新增「还原备弹」与设备改装件无前置修复。</p>
    </div>
    <h5>新增 / 修复（2026-12-08）</h5>
    <ul>
      <li><b>界面字体切换</b>：「⚙ 更多 → 字体」七选一（默认按语言 / 宋体 / 仿宋 / 楷体 / 等线 / 华文宋体 / 微软雅黑），选择持久保存。</li>
      <li><b>弹药编辑修复</b>：改备弹不再误删别的弹种（按 modKey 精确写入）；改回数字能正常保存（data-orig 刷新不再依赖 changed 类）；「还原」入口理顺（↺ 还原=载具本体，弹药用「还原此武器原值」）。</li>
      <li><b>新增「还原备弹」</b>：弹药页备弹旁一键把 ammoCount/maxCount 还原为原版，只动这两个数、不碰别的弹种。</li>
      <li><b>设备改装件无前置</b>：激光测距/夜视等设备改装件漏删 reqModification 导致锁灰装不上，已修。</li>
      <li><b>绿水（近海）科技树空树修复</b>：水域映射把「绿水」误判成「远洋」导致近海树空白，已修正为「绿水/近海→boats」。</li>
    </ul>`},
  {v:'v3.6.8', body:`
    <h4>v3.6.8 · 2026-12-08</h4>
    <div class="announce">
      <p class="announce-t">【更新通告】</p>
      <p>载具参数页新增<b>一键还原</b>，把载具本体改过的参数还原回原版。</p>
    </div>
    <h5>新增（2026-12-08）</h5>
    <ul>
      <li><b>载具一键还原</b>：改参数界面每个载具加「↺ 还原」按钮，一键把该载具本体（单位 blk）改过的字段还原回原版；mod 新增载具（底包里没有）按钮置灰并提示「无原版可还原」。</li>
      <li>还原走「待改动」同一条链路：点还原生成待改动，再点「保存并安装」落地；逐字段 diff 计数与「改几个字段算几项」口径一致。</li>
    </ul>`},
  {v:'v3.6.7', body:`
    <h4>v3.6.7 · 2026-12-07</h4>
    <div class="announce">
      <p class="announce-t">【更新通告】</p>
      <p>本次补齐<b>英/俄/韩/日四语本地化</b>，并修复一系列本地化与稳定性 BUG。</p>
    </div>
    <h5>新增 / 修复（2026-12-07）</h5>
    <ul>
      <li><b>服务端四语日志</b>：状态栏日志由服务端按语言直接发好（ja/en/ru/ko），前端不再翻译，消除「中日抽风」和词表漏翻。</li>
      <li><b>日语双表记修复</b>：「伝統用語表記 / 現代用語表記」切换不刷新的 BUG 已修，副翼/升降舵/方向舵/襟翼可正确切换 補助翼/昇降舵/方向舵/襟翼 与 エルロン/エレベーター/ラダー/フラップ。</li>
      <li><b>英/俄/韩三语词表</b>：新增 data-wordmap-en/ru/ko.js，表名（弹种/装药、科技树布局、载具分类…）四语全覆盖。</li>
      <li><b>官方表归一化</b>：去掉游戏 lang/units.csv 里的零宽空格、旗标符号、引号，载具名/武器名查表命中率大幅提升（如 豹式坦克D型→Panther D、虎式坦克E型→Tiger E、30 毫米 阿登 Mk 4 机炮→30 mm ADEN Mk.4 cannon）。</li>
      <li>修复状态栏/底栏「先中文再翻」的抽风问题（写完立即同步翻译）。</li>
      <li>修复「已改 N 项」徽标点击预览面板卡死（MutationObserver 重入死循环）。</li>
      <li>修复服务器连接被浏览器掐断时刷屏 traceback 的日志噪音。</li>
    </ul>`},
  {v:'v3.6.6', body:`
    <h4>v3.6.6 · 2026-12-07</h4>
    <div class="announce">
      <p class="announce-t">【更新通告】</p>
      <p>修复<b>40 台新载具安装包</b>两个致命问题，并支持游戏目录迁移。</p>
    </div>
    <h5>问题修复（2026-12-07）</h5>
    <ul>
      <li>修复新载具安装包 grpcache 截断：装 40 台包后启动游戏 FATAL「Corrupt file aces.grpcache.bin」，正确 cache 长度改为 dataStart + max(off2相对) + 8（非 u32@0x08）。</li>
      <li>修复新载具安装包 54 个依赖 blk 仍是 2.62 格式（未重编码）导致注入 2.61 乱码；已全部重编码为自包含 FAT（0x01）。</li>
      <li>游戏目录迁移：config.json 支持指向新解压位置（含多层嵌套），自动探测兜底。</li>
    </ul>`},
  {v:'v3.6.5', body:`
    <h4>v3.6.5 · 2026-12-06</h4>
    <div class="announce">
      <p class="announce-t">【更新通告】</p>
      <p>本次为<b>稳定性修复版本</b>：双发飞机引擎数量识别、部分载具飞行模型文件指向。</p>
    </div>
    <h5>问题修复（2026-12-06）</h5>
    <ul>
      <li>修复部分双发飞机引擎数量识别错误（F-15EX / J-15 / Su-35S 等双发机型此前被识别为单发，导致动力页数据不全）。</li>
      <li>修复 17 台载具飞行模型文件指向错误（含 F-35A 全系、J-35、J-15、Su-35S 等新载具，此前动力/气动页读不到数据）。</li>
      <li>上一版（v3.6.4）新增日文界面与真实军事/航空术语本地化，本次为稳定性修复。</li>
    </ul>`},
  {v:'v3.6.4', body:`
    <h4>v3.6.4 · 2026-12-06</h4>
    <div class="announce">
      <p class="announce-t">【更新通告】</p>
      <p>新增<b>日文界面</b>（完整本地化，术语对齐日本官方本地化与真实军事术语）。</p>
    </div>
    <h5>日文界面</h5>
    <ul>
      <li>右上角可切换 <b>中文 / 日本語</b>，或访问 <code>?lang=ja</code>。</li>
      <li>日文模式使用日文字体渲染，汉字字形符合日文规范。</li>
      <li>术语按日本官方 WT 本地化（35,637 条对照）与日本军事文献校准。</li>
      <li>中文界面完全不变。</li>
    </ul>`},
  {v:'v3.6.3', body:`
    <h4>v3.6.3 · 2026-12-06</h4>
    <div class="announce">
      <p class="announce-t">【更新通告】</p>
      <p>本次为<b>问题修复版本</b>：修正陆战载具、舰船、设备注入与界面状态相关问题；同时保留此前的界面与操作改版内容（见下）。</p>
    </div>
    <h5>问题修复（2026-12-06）</h5>
    <h5 class="cld-sub">1. 陆战载具</h5>
    <ul>
      <li>修复部分坦克装甲材质与结构强度显示为空的问题（涉及约 2.4 万处）。</li>
      <li>修复部分坦克烟雾弹被误判为「无抛射烟雾弹」的问题（21 台）。</li>
      <li>修复附加装甲部件未显示的问题（843 台，约 4500 处）。</li>
      <li>修正「极速」字段含义，避免误以为调高即可提速。</li>
    </ul>
    <h5 class="cld-sub">2. 舰船</h5>
    <ul>
      <li><b>补齐舰船鱼雷、水雷、深水炸弹、迫击炮与反潜火箭的显示</b>（此前整类缺失）：这些武器在 <code>units/ships/weaponPresets/*.blk</code> 的 Weapon 条目里，按 triggerGroup 归入「鱼雷 / 水雷 / 深弹 / 迫击炮 / 火箭」，多个预设变体自动去重。</li>
      <li>从载具列表中移除残骸与装饰物等非载具条目（此前点开报 404）。</li>
    </ul>
    <h5 class="cld-sub">3. 设备注入</h5>
    <ul>
      <li>修复设备取消勾选后残留、误删原厂设备的问题；原厂设备标记为「原厂」并可一键恢复。</li>
    </ul>
    <h5 class="cld-sub">4. 界面状态</h5>
    <ul>
      <li>修复保存失败时未保存的修改被丢弃的问题。</li>
      <li>修复快速切换载具时显示与修改目标不一致的问题。</li>
      <li>修复快速连点载具时缓存串数据的问题。</li>
      <li>修复修改计数重复累计、装机后界面缓存未刷新、部分读取失败无提示等问题。</li>
    </ul>
    <h5>体验优化（2026-12-06）</h5>
    <ul>
      <li><b>弹道对比器</b>：「距离 / 入射角」改为顶部常驻、两项同一行，并支持直接输入任意值（不必受滑块上限限制）；所有曲线 / 3D 曲面都支持鼠标悬停读出该点数值（距离 / 角度 / 穿深、A/B 对比）；「穿深随距离 / 入射角」不再用 cos 近似，改为按游戏 <b>slope_effect</b> 表算斜穿（目标装甲厚度可调）；图表与曲面标出当前距离 / 角度位置；选中 2 发及以上时额外提供「叠加对比」3D 图（两列宽，4 发对比排版整齐）；「柱状对比」下方新增 A − B 差值曲线，穿深随距离 / 入射角 / 弹道示意也可各自勾选差值曲线（纵轴按最大差值放大）；3D 图支持「放大」按钮开独立大窗口、↺/↻ 旋转视角、柱状图模式（柱宽可调）与格栅密度调整；读数固定在右上角不挡图；叠加图的当前值/悬停读数会同时列出所有选中弹药在该坐标下的穿深；新增「转正 / 斜穿」表：目标装甲厚度自调，按每发弹的 slopeEffectPreset 查表显示 x / M / θ_eff / Δθ / k / 斜穿后穿深，所有角度曲线、柱状对比与 3D/柱状图统一改用这张表。</li>
    </ul>
    <h5 class="notice-red">一、重要提示：后续更新以 0.9.5+ 为主</h5>
    <ul class="notice-red">
      <li>后续版本的适配与新功能以 <b>0.9.5+（WOP 0.9.5+ / 引擎 2.61.0.11）</b>为主要适配目标。</li>
      <li><b>对 0.9.5 的兼容性不再作保证</b>——不是不能用，而是新功能 / 修复可能依赖 0.9.5+ 的字段规范，个别功能在 0.9.5 上可能失效。</li>
      <li>0.9.5 用户：可继续使用 <b>v2.9.0</b>（功能完整）；升级后若发现某功能异常，回退 v2.9.0 即可。</li>
      <li>升级后首次启动会重建缓存，期间显示「正在同步数据中…」，完成后恢复正常。</li>
    </ul>
    <h5>二、界面：入口去重，层级重排</h5>
    <ul>
      <li><b>移除 4 处重复入口</b>：国家选择（筛选行与空选择状态各一套 → 只留筛选行）、视图切换（顶栏与图标栏各一套 → 只留顶栏）、设置（顶栏与图标栏各一套 → 归位图标栏底部）、右上提示行（纯文字 → 删除）。</li>
      <li><b>配色与层级</b>：深浅两套主题统一到语义色；标题 / 正文 / 次要文字三级区分；卡片改用圆角 + 轻阴影 + 细描边。</li>
      <li><b>主次操作</b>：「保存并安装到游戏」= 实心主按钮，「停止」= 危险色描边，一眼可辨。</li>
      <li><b>空态引导</b>：未选国家时给引导文字，不再是大片空白。</li>
    </ul>
    <h5>三、操作逻辑：3D 视图重做</h5>
    <ul>
      <li><b>筛选只保留一个维度</b>：「部位」6 项（车体 / 炮塔 / 炮盾 / 附加装甲 / 内部件 / 其它），每项显示层数。</li>
      <li><b>「层」退出筛选</b>，只作渲染图例；交叉筛选收进默认折叠的高级选项。</li>
      <li><b>筛选与高亮彻底分离</b>：单击高亮、再点同块或空白取消、双击高亮并缩放。</li>
      <li><b>实时计数 + 一键重置筛选</b>：随时看到「显示 N/M · 已筛掉 K」。</li>
      <li><b>复杂装甲下钻</b>：按部位聚合，超过 8 层默认折叠；展开后显示每层厚度、质量、材质。</li>
      <li>操作步数：只看某部位装甲 <b>4 步 → 1 步</b>；取消高亮从「无入口」→ <b>1 步</b>；全部筛选复位 <b>最多 11 步 → 1 步</b>。</li>
    </ul>
    <h5>四、操作逻辑：待改动可预览、可撤销</h5>
    <ul>
      <li>顶栏「已改 N 项」改为可点入口：逐条显示「字段路径 · 原值 → 新值 · 所属载具」。</li>
      <li>支持 <b>单条撤销</b> / <b>全部撤销</b>；只操作内存，不写游戏文件。</li>
    </ul>
    <h5>五、操作逻辑：部件说明与可见性</h5>
    <ul>
      <li>装甲页新增「位置」「3D」两列：<b>中文名称 + 车上位置</b>；标注 <code>3D 可见</code> / <code>3D 可见*</code>（名称族匹配）/ <b>无独立模型</b>（游戏数据本身没有几何）。</li>
      <li>支持「只看 3D 看不到的」筛选。实测 AH-64E 21/42 可见、21/42 无模型；M1A2 SEP 356 可见 / 254 无模型。</li>
    </ul>
    <h5>六、响应速度</h5>
    <ul>
      <li><b>优化了数据加载速度</b>：冷启动、装机后重建、二次启动均明显加快；数据解析改为并行，并新增本地缓存，归档更新后自动重建。</li>
      <li>具体耗时因机器配置与游戏数据规模而异，不在通告中标注固定数值（完整实测见「详情」）。</li>
      <li>新增「正在同步数据中… N%」进度提示，长任务不再无反馈。</li>
    </ul>
    <h5>七、其他改动（简）</h5>
    <ul>
      <li>新增待改动预览；弹药分类细分（铁炸弹 371 / 制导炸弹 93 / 干扰弹 20 等）。</li>
      <li>飞机新增「动力」页，含发动机、质量与 <b>推重比自动联动</b>。</li>
      <li>跨国 / 自定义载具可在科技树顶部统一管理与移除。</li>
      <li>挂架库 899/905、弹药 2265 条图标补齐。</li>
      <li>修复玩家反馈的 8 项问题（详见「详情」）。</li>
    </ul>
    <h5>八、获取</h5>
    <ul>
      <li>完全免费，任何收费售卖均为诈骗；提供一键安装程序，选择目录后自动部署并启动。</li>
      <li>作者：爱发电-无名氏　|　支持：<a href="https://ifdian.net/a/WarThunder_free_mod" target="_blank" rel="noopener">ifdian.net/a/WarThunder_free_mod</a></li>
      <li>仅限本地离线环境使用，请勿用于联机对战。</li>
    </ul>
    <p class="sign">发布：爱发电-无名氏 · 2026-12-06</p>
  `, detail:`
    <h5>v3.6.3 问题修复（2026-12-06）</h5>
    <h5 class="cld-sub">陆战载具</h5>
    <ul>
      <li>修复部分坦克装甲材质与结构强度显示为空（约 2.4 万处）。</li>
      <li>修复部分坦克烟雾弹被误判为「无抛射烟雾弹」（21 台）。</li>
      <li>修复附加装甲部件未显示（843 台，约 4500 处）。</li>
      <li>修正「极速」字段含义。</li>
    </ul>
    <h5 class="cld-sub">舰船</h5>
    <ul>
      <li>补齐鱼雷、水雷、深水炸弹、迫击炮与反潜火箭的显示：解析 <code>units/ships/weaponPresets/*.blk</code> 的 <code>Weapon</code> 条目，按 <code>triggerGroup</code> 归入「鱼雷 / 水雷 / 深弹 / 迫击炮 / 火箭」；同一物理发射器在多个预设变体里只计一次。</li>
      <li>从载具列表移除残骸与装饰物（debris / fishboat / buoy / giftbox）等非载具条目，修复点开报错。</li>
    </ul>
    <h5 class="cld-sub">新建弹药</h5>
    <ul>
      <li>修复安装修改 lang 后完整性误报 <code>client\lang.vromfs.bin</code> 不符：安装清单同步 <code>langSHA256</code> / <code>langSize</code>。</li>
      <li>修复「新建弹链」默认拿 <code>&lt;default&gt;</code> 当源导致失败：默认改用第一条具名 section，服务端也回退到 section。</li>
      <li>修复单发弹注册只有 <code>additiveBulletMod</code>、炮文件没有同名 section，游戏报 <code>not found bullets</code>：注册时自动创建同名 section（内容为刚复制的新弹）。</li>
      <li><code>bulletCount</code> 默认留空、沿用源弹；<code>isBulletBelt</code> 默认跟随原炮状态；修正「并入弹链」文案。</li>
    </ul>
    <h5 class="cld-sub">设备注入 / 界面状态</h5>
    <ul>
      <li>修复取消勾选设备后残留、误删原厂设备；原厂设备可一键恢复。</li>
      <li>修复保存失败时修改被丢弃、快速切车显示不一致、连点缓存串数据、修改计数重复累计、装机后缓存未刷新等状态问题。</li>
    </ul>
    <h5 class="cld-sub">弹道对比器（体验优化）</h5>
    <ul>
      <li>距离 / 入射角常驻顶部同一行，可直接输入任意值；3D 穿深曲面鼠标悬停读点值，曲面距离 / 角度轴范围可自由调整。</li>
    </ul>
    <h5>一、新增功能（此前版本）</h5>
    <h5 class="cld-sub">1. 待改动预览与逐条撤销</h5>
    <ul>
      <li>顶栏「已改 N 项」改为可点击入口，打开本次所有待写入改动的明细：逐条显示「字段路径 · 原值 → 新值 · 所属载具」。</li>
      <li>支持<b>单条撤销</b>（撤销后该字段回原值、从待写入列表消失）与<b>全部撤销</b>；只操作内存，不写游戏文件。</li>
    </ul>
    <h5 class="cld-sub">2. 弹药分类细分</h5>
    <p>全局弹药库与挂载对话框分类重排：</p>
    <table>
      <thead><tr><th>类别</th><th>数量</th></tr></thead>
      <tbody>
        <tr><td>铁炸弹（自由落体）</td><td>371</td></tr>
        <tr><td>制导炸弹</td><td>93</td></tr>
        <tr><td>集束弹</td><td>7</td></tr>
        <tr><td>火箭助推炸弹</td><td>16</td></tr>
        <tr><td>核弹</td><td>5</td></tr>
        <tr><td>深水炸弹（反潜）</td><td>41</td></tr>
        <tr><td>干扰弹 / 反制</td><td>20</td></tr>
      </tbody>
    </table>
    <p>制导炸弹可再按红外 / 电视 / 激光 / GPS 细分筛选。</p>
    <h5 class="cld-sub">3. 飞机动力与推重比联动</h5>
    <ul>
      <li>飞机与直升机新增「动力」页签：发动机功率与推力、空重 / 起飞重量 / 满油重量 / 滑油重量、出击油量。</li>
      <li><b>推重比（T/W）实时计算</b>，支持「仅调发动机 / 仅调质量 / 两者各半」三种自动匹配联动模式；原「气动」页只保留气动系数。</li>
    </ul>
    <h5 class="cld-sub">4. 跨国与自定义载具管理</h5>
    <ul>
      <li>这些副本由游戏 mod_loader 启动时临时生成，不在原版 shop.blk 内，硬塞进科技树会与其他载具重叠串线；因此改为在科技树顶部提供独立的「自定义 / 跨国载具」栏。</li>
      <li>每张卡带类别角标、国家、类型、等级、BR、母体侧视图；支持<b>单条移除</b>与<b>全部移除</b>（带二次确认）。</li>
      <li>移除时同步清理：载具列表条目（按 mod_loader 版本重写，含 0.9.5 回退副本）、不再被引用的原生 blk、以及残留的经济与商店行。</li>
    </ul>
    <h5 class="cld-sub">5. 装甲部件说明与 3D 可见性</h5>
    <ul>
      <li>装甲页新增「位置」与「3D」两列：每个部件显示<b>中文名称</b>与<b>车上位置</b>。</li>
      <li>标注三种状态：<code>3D 可见</code> / <code>3D 可见*</code>（名称族匹配）/ <b>无独立模型</b>（伤害模型有记录但 3D 无几何）；支持「只看 3D 看不到的」筛选。</li>
      <li>实测：AH-64E 21/42 可见、21/42 无模型；M1A2 SEP 356 可见 / 254 无模型。</li>
    </ul>
    <h5 class="cld-sub">6. 图标补全</h5>
    <ul>
      <li>挂架库 <b>899 / 905</b> 使用真实图标（含「挂架里装挂架」双层容器向下取真实弹药图标）。</li>
      <li>弹药目录 <b>2265 条</b>全部具备图标；缺失统一使用占位图，不再出现空白格。</li>
    </ul>
    <h5 class="cld-sub">7. 坦克主动防御系统（APS）</h5>
    <ul>
      <li>支持从 Arena / Trophy 母体<b>整套复制</b>主动防御系统，并逐项编辑反应时间、装填、重装、拦截弹数、各模块探测与引爆距离等参数。</li>
      <li>说明：拦截弹的发射位置/视觉受目标车 3D 骨架骨骼限制（工具只改数据、不动模型）。</li>
    </ul>
    <h5 class="cld-sub">8. 飞机电子对抗（ECM / IRCM）</h5>
    <ul>
      <li>为任意飞机/直升机注入 ECM（雷达电子干扰）或 IRCM（红外对抗），支持 kit 选择与<b>kit 内部参数逐项编辑</b>（干扰角度/距离/频段/覆盖扇区等）。</li>
      <li>说明：kit 为全局共享文件，改一处影响所有使用该 kit 的载具。</li>
    </ul>
    <h5 class="cld-sub">9. 投弹限速调整</h5>
    <ul>
      <li>制导/火箭助推炸弹的投弹马赫数、速度上限可调；常规铁炸弹本身不限速，无需调整。</li>
    </ul>
    <h5>二、优化与改进</h5>
    <h5 class="cld-sub">1. 加载性能</h5>
    <p>以下为本机实测数据，仅供参照；实际耗时因机器配置与游戏数据规模而异。</p>
    <table>
      <thead><tr><th>接口</th><th>优化前</th><th>优化后</th></tr></thead>
      <tbody>
        <tr><td>弹药库（冷启动）</td><td>30.2 s</td><td><b>8.2 s</b></td></tr>
        <tr><td>弹药库（装机后）</td><td>30.2 s</td><td><b>0.29 s</b></td></tr>
        <tr><td>弹药库（二次启动）</td><td>30.2 s</td><td><b>0.012 s</b></td></tr>
        <tr><td>字段选项</td><td>36.7 s</td><td>8.6 s</td></tr>
        <tr><td>挂架库</td><td>6.5 s</td><td>缓存命中 &lt; 0.02 s</td></tr>
        <tr><td>弹药目录</td><td>4.9 s</td><td>缓存命中 &lt; 0.03 s</td></tr>
        <tr><td>科技树 / 材质 / 武器名</td><td>—</td><td>全部 &lt; 1 s</td></tr>
      </tbody>
    </table>
    <p>实现要点：</p>
    <ul>
      <li>瓶颈定位为<b>纯 Python 的 blk 解析</b>（占 30.2 s 中 29.0 s），非 I/O。</li>
      <li>冷启动改用<b>多进程解析</b>（8 进程，解析 29.0 s → 7.4 s）；线程池实测反而更慢，已弃用。</li>
      <li>新增磁盘缓存层，按归档与代码指纹自动失效重建，无需手动清缓存。</li>
      <li>新增<b>成员级缓存</b>：装机重打包后容器变化但炮 blk 字节未变，不再整段重解析。</li>
      <li>后台分类线程在缓存重建时主动让路，避免抢锁；图标响应改为 ETag + 缓存，减少重复下载。</li>
      <li>长任务显示「正在同步数据中… N%」进度，&gt; 400 ms 才出现（命中缓存不闪）。</li>
    </ul>
    <h5 class="cld-sub">2. 3D 视图交互重设计</h5>
    <ul>
      <li>筛选从「层 + 部位」两排并列，简化为<b>单一「部位」维度</b>（车体 / 炮塔 / 炮盾 / 附加装甲 / 内部件 / 其它）。</li>
      <li>「层」退出筛选，仅作渲染图例（半透明 / 实心 / 压暗）；交叉筛选收进默认折叠的高级选项。</li>
      <li><b>筛选与高亮彻底分离</b>：单击高亮、再点同块或空白取消、双击高亮并缩放。</li>
      <li>新增实时计数「显示 N/M · 已筛掉 K」与<b>一键重置筛选</b>。</li>
      <li><b>复杂装甲按部位聚合下钻</b>：标题显示层数，超过 8 层默认折叠；展开后缩进显示每层厚度、质量、材质；简单车自动呈现为「部位 = 一层」。</li>
      <li>操作步数：只看某部位装甲 4 步 → <b>1 步</b>；取消高亮「无入口」→ <b>1 步</b>；全部筛选复位 最多 11 步 → <b>1 步</b>。</li>
    </ul>
    <h5 class="cld-sub">3. 界面整理</h5>
    <ul>
      <li>配色与层级统一到语义色，深浅两套主题同步调整；主操作（实心主按钮）与次操作（描边）视觉权重区分。</li>
      <li><b>移除 4 处重复入口</b>：国家选择、视图切换、设置、右上提示行；设置入口归位左侧图标栏底部（全站唯一入口）。</li>
      <li>科技树空态改为引导文字，不再留大片空白。</li>
    </ul>
    <h5>三、问题修复</h5>
    <h5 class="cld-sub">玩家反馈（5 项）</h5>
    <table>
      <thead><tr><th>问题</th><th>修复</th></tr></thead>
      <tbody>
        <tr><td>每次安装提示「完整性校验未全绿」</td><td>校验脚本缺席或执行异常时，自动改用内置 SHA-256 校验（8 项，含语言包）；失败提示附关键行</td></tr>
        <tr><td>517 架飞机无编辑界面</td><td>修复飞行模型路径解析（真实原因为单位 ID 与模型文件名不一致）；<b>1546 架全部可打开</b></td></tr>
        <tr><td>首次启动提示「找不到游戏目录」并卡住</td><td>配置路径无效时继续自动探测；无交互环境不再阻塞等待输入</td></tr>
        <tr><td>服务已启动但浏览器未打开页面</td><td>按 Chrome → Edge → Firefox 顺序直接调用，失败时打印地址并保留窗口</td></tr>
        <tr><td>列表中出现两个同名载具</td><td>同名条目附加单位 ID 区分</td></tr>
      </tbody>
    </table>
    <h5 class="cld-sub">其他修复</h5>
    <table>
      <thead><tr><th>问题</th><th>修复</th></tr></thead>
      <tbody>
        <tr><td>弹药编辑器改多个字段，「已改 N 项」只增加 1</td><td>计数改为按字段统计</td></tr>
        <tr><td>部分弹药字段界面不可编辑</td><td>补齐舵面过载、二级动力段等字段，界面与后端白名单一致（21 项）</td></tr>
        <tr><td>安装按钮灰色无原因</td><td>区分「无待写入改动 / 服务端忙 / 页面自检失败」三种状态</td></tr>
        <tr><td>页面自检失败后按钮仍可被点亮</td><td>改为硬性锁定</td></tr>
        <tr><td>挂载对话框把吊舱、鱼雷、干扰弹归入「炸弹」</td><td>分类逻辑重写，新增独立类别</td></tr>
        <tr><td>干扰弹、部分空地导弹、反潜深弹归类错误</td><td>逐类纠正</td></tr>
        <tr><td>3D 视图左上角按钮显示不完整</td><td>移出画布覆盖层，改为画布上方独立工具条</td></tr>
        <tr><td>直升机引擎参数位于「气动」页</td><td>归入「动力」页</td></tr>
      </tbody>
    </table>
    <h5>四、升级说明</h5>
    <ul>
      <li><b>0.9.5+ 用户</b>：直接覆盖安装包，首次启动后按提示重新执行一次「安装」即可。</li>
      <li><b>0.9.5 用户</b>：可继续使用 v2.9.0；升级后如遇功能异常，回退 v2.9.0。</li>
      <li>升级后首次启动会重建缓存，期间显示「正在同步数据中…」。</li>
    </ul>
    <p class="sign">作者：爱发电-无名氏 · 支持：ifdian.net/a/WarThunder_free_mod</p>
  `},
  {v:'v2.9.0', body:`
    <h4>v2.9.0</h4>
    <ul>
      <li>导航：左侧新增一级图标栏（载具/弹药/自制/跨国/备份/设置），顶部面包屑显示完整层级路径（单位修改 › 陆军 › 国家 › 载具 › 页签）。</li>
      <li>页签按「动力 / 装甲 / 火力 / 其它」大块归组，点大块只显示该组页签。</li>
      <li>说明折叠：超长说明统一收成蓝色小问号，悬停显示；原生浏览器提示不再重复弹。</li>
      <li>安全：全局数值校验（NaN / 超大值直接拒绝，防改崩游戏）；未保存改动关页提醒 + 30 秒自动落内存；多版本回退沿用备份系统。</li>
      <li>适配：侧栏/弹药网格随屏幕自适应，支持 1080P / 2K / 4K 与 16:9 / 16:10 / 4:3。</li>
      <li>修复：直升机 3D（模型在 heliaircrafts.grp）、3D 异步解码期间切页报错、水印与底部遮罩撞 id。</li>
      <li>移除独立的「改国籍」按钮（统一走跨国复制）。</li>
      <li>作者：爱发电-无名氏。</li>
    </ul>`},
  {v:'v2.8.0', body:`
    <h4>v2.8.0</h4>
    <ul>
      <li>新增：火炮俯角/水平射界编辑（坦克 + 防空等有炮塔车通用）。</li>
      <li>新增：跨国复制——载具复制到他国高级栏（改国籍/金币）。</li>
      <li>新增：载具数据缓存（连改多辆秒开不丢）、安装进度条+步骤反馈。</li>
      <li>修复：vromfs 大小写 bug（flightmodels 撞车导致崩溃，根治）；俯仰角序列化丢失。</li>
      <li>修复：292 钢针漏弹、me_264 引擎数量、换页竞态、安装 .dict 间歇失败、工具锁文件、乱码、aces 权限。</li>
      <li>说明：无炮塔固定炮车（犟埃米尔等）俯角受首上装甲模型限制，UI 已标注。</li>
    </ul>`},
  {v:'v2.5.2', body:`
    <h4>v2.5.2</h4>
    <ul>
      <li>新增：自制武器（母体四列抽屉分类+搜索、装药抽屉、常规/原子弹模式、自动折叠、id 提示）。</li>
      <li>新增：自制武器本地配方持久化，重启工具不丢；玩家自制武器分类在挂点「+弹药」常显。</li>
      <li>修复：弹药库/弹药目录缓存未随改动失效；_user 副本归类；母体按钮文字为空；四列归属判断。</li>
    </ul>`},
  {v:'v2.2.0', body:`
    <h4>v2.2.0</h4>
    <ul>
      <li>新增：新建弹链（按弹种+数量从现有弹链复制重建，可设为弹链供弹）。</li>
      <li>新增：弹夹长度（bulletsCluster）、飞机发动机与质量、按功率自动匹配联动。</li>
      <li>修复：挂载不生效根因——新成员路径大写导致引擎读不到，已强制小写入档。</li>
      <li>修复：wpcost 账本、替换/换挂架同步、删除清理、F-4 读取、弹药库整类缺失、载具弹容量统一。</li>
      <li>优化：取消开机预热 + 弹药库磁盘缓存，界面不再卡顿。</li>
    </ul>`},
  {v:'v2.0.4', body:`
    <h4>v2.0.4</h4>
    <ul>
      <li>修复：挂载改动不生效（新增弹药未打包、挂点账本键名错误、替换未同步、删除残留）。</li>
      <li>修复：F-4 系列挂载页打不开。</li>
      <li>新增：挂点尺寸上限提示、挂载预设图标行。</li>
      <li>优化：火控计算机区分 CCIP／CCRP／EEGS（对空机炮前置量）。</li>
      <li>新增：挂载预设的吊舱依赖（需同时挂某吊舱）在界面上标注，新增预设自动继承该依赖。</li>
      <li>新增：总备弹分配——按门设携弹量或填总数均分（不能整除自动上调并提示）。</li>
      <li>优化：携弹量/射速输入加上独立标签与说明，射速按发/分显示。</li>
    </ul>`},
  {v:'v2.0.1', body:`
    <h4>v2.0.1</h4>
    <ul>
      <li>新增：科技树界面。</li>
      <li>新增：科技树／列表视图切换。</li>
      <li>新增：烟雾系统面板（抛射烟雾弹、炮射烟雾弹、引擎烟）。</li>
      <li>新增：载具分组显示名本地化。</li>
      <li>优化：科技树自适应布局。</li>
      <li>优化：高级载具以金色底色标识。</li>
      <li>优化：等级带间增加分隔线。</li>
      <li>修复：挂载预设（旧格式）解析错误。</li>
    </ul>`},
  {v:'v1.1.2', body:`
    <h4>v1.1.2</h4>
    <ul>
      <li>新增：电子设备注入。</li>
      <li>新增：自由挂载。</li>
      <li>新增：挂点冲突检测。</li>
      <li>优化：挂架名称中文化。</li>
      <li>优化：挂载删除与清空。</li>
      <li>优化：刷新保留当前状态。</li>
      <li>优化：安装耗时。</li>
      <li>修复：挂载修改无法生效。</li>
      <li>修复：电子设备注入后不生效。</li>
      <li>修复：激光测距仪无法勾选。</li>
      <li>修复：挂载显示为空、复合挂架误显示为并列项。</li>
      <li>修复：激光测距后炮管不自动修正。</li>
    </ul>`},
];
let CL_PAGE=0;                     // 当前页（0 = 最新版本）

/* 更新日志多语言：正文/详情按当前界面语言取译文（i18n/data-changelog-<lang>.js，与 CHANGELOG_PAGES
   同序、同 14 页）。中文（默认）直接用原文；某语言缺页 / 文件没加载 → 回退中文原文，
   绝不空白，也不会因为 window.__I18N_CHANGELOG_* 不存在而抛错。
   语言在 i18n.js 里定下后切语言是整页 reload，所以此处不需要监听语言变化。 */
function clLang(){ return (window.I18N&&window.I18N.lang)||'zh'; }
function clI18nArr(kind){
  const map={ body:{en:window.__I18N_CHANGELOG_EN,ja:window.__I18N_CHANGELOG_JA,
                    ko:window.__I18N_CHANGELOG_KO,ru:window.__I18N_CHANGELOG_RU},
              detail:{en:window.__I18N_CHANGELOG_DETAIL_EN,ja:window.__I18N_CHANGELOG_DETAIL_JA,
                      ko:window.__I18N_CHANGELOG_DETAIL_KO,ru:window.__I18N_CHANGELOG_DETAIL_RU} }[kind]||{};
  const a=map[clLang()];
  return Array.isArray(a)?a:null;
}
function clI18nText(zh,kind,i){                 // zh=中文原文；kind=body/detail；i=页码
  if(clLang()==='zh') return zh||'';
  const a=clI18nArr(kind), v=a?a[i]:null;
  return (typeof v==='string'&&v.trim())?v:(zh||'');
}
function clPageBody(i){                         // i = 页码（0 起）；页面不存在返回空串
  const p=CHANGELOG_PAGES[i];
  return p?clI18nText(p.body,'body',i):'';
}
function clPageDetail(i){
  const p=CHANGELOG_PAGES[i];
  return (p&&p.detail)?clI18nText(p.detail,'detail',i):'';
}

/* 详情二级弹窗：盖在更新日志弹窗之上（#clDlg 层级 71 > #dlg 51），关闭后回到原版本页 */
let CL_DETAIL_RETURN=null;         // 关闭后把焦点还给「详情」按钮
function clDetailOpen(){
  const p=CHANGELOG_PAGES[CL_PAGE];
  if(!p||!p.detail) return;
  const dlg=$('#clDlg'), mask=$('#clDlgMask'), body=$('#clDlgBody');
  if(!dlg||!mask||!body) return;
  CL_DETAIL_RETURN=document.activeElement;
  $('#clDlgTitle').textContent=p.v+' 详情';
  body.innerHTML=clPageDetail(CL_PAGE);               // 按当前语言取详情译文，缺译回退中文
  body.scrollTop=0;                                  // 每次打开从详情顶部看起
  mask.classList.add('open'); dlg.classList.add('open');
  const btn=$('#clDlgClose'); if(btn) btn.focus();
}
function clDetailClose(){
  const dlg=$('#clDlg'), mask=$('#clDlgMask');
  if(dlg) dlg.classList.remove('open');
  if(mask) mask.classList.remove('open');
  if(CL_DETAIL_RETURN&&CL_DETAIL_RETURN.focus){ try{CL_DETAIL_RETURN.focus()}catch(_){} }
  CL_DETAIL_RETURN=null;
}
function clDetailOpen_(){
  const dlg=$('#clDlg'); return !!(dlg&&dlg.classList.contains('open'));
}
/* Esc / 点遮罩关详情：capture 阶段拦下来，避免同时把底下的更新日志弹窗也关掉 */
document.addEventListener('keydown',e=>{
  if(e.key==='Escape'&&clDetailOpen_()){ e.stopPropagation(); e.preventDefault(); clDetailClose(); }
},true);

function showChangelog(){ CL_PAGE=0; clDetailClose(); renderChangelog(); }
function renderChangelog(){
  const pages=CHANGELOG_PAGES, n=pages.length;
  const p=pages[CL_PAGE]||pages[0];
  const hasDetail=!!p.detail;
  $('#dlg').innerHTML=`<h3>WT 改模工具 · 更新日志
      <span class="badge" id="cl_page" title="按版本翻页：第 ${CL_PAGE+1} 页 / 共 ${n} 页">第 ${CL_PAGE+1} / ${n} 页</span></h3>
    <div class="changelog" id="cl_body" data-i18n-skip="1">${clPageBody(CL_PAGE)}</div>
    ${hasDetail?`<div class="cl-detailbar"><button type="button" class="ghost" id="cl_btn_detail"
      title="另开窗口看这一版的完整技术详情">详情</button></div>`:''}
    <div class="cl-pager">
      <button type="button" class="ghost" id="cl_prev" title="上一页（更新的版本）">← 上一页</button>
      <span class="sp"></span>
      <span class="cl-pos" id="cl_pos">${esc(p.v)} · 第 ${CL_PAGE+1} / ${n} 页</span>
      <span class="sp"></span>
      <button type="button" class="ghost" id="cl_next" title="下一页（更早的版本）">下一页 →</button>
    </div>
    <div class="foot"><button class="primary" data-close>关闭</button></div>`;
  $('#dlg').classList.add('open');$('#mask').classList.add('open');
  $('#dlg').scrollTop=0;                       // 打开 / 翻页都回到顶部
  $$('#dlg button[data-close]').forEach(b=>b.onclick=closeDlg);
  const prev=$('#cl_prev'), next=$('#cl_next');
  if(prev){ prev.disabled=CL_PAGE<=0; prev.onclick=()=>clGoPage(CL_PAGE-1); }        // 首页：上一页置灰
  if(next){ next.disabled=CL_PAGE>=n-1; next.onclick=()=>clGoPage(CL_PAGE+1); }      // 末页：下一页置灰
  const bd=$('#cl_btn_detail');
  if(bd) bd.onclick=clDetailOpen;
}
function clGoPage(i){
  if(i<0||i>=CHANGELOG_PAGES.length) return;    // 首页/末页再点也不越界
  CL_PAGE=i;
  clDetailClose();                              // 翻页顺带收起详情
  renderChangelog();                            // 重渲染 → 回到顶部
}
$('#btnChangelog').onclick=showChangelog;
$('#clDlgMask').onclick=clDetailClose;      // 点遮罩关
$('#clDlgClose').onclick=clDetailClose;     // 右上 ✕ 关



/* ==================================================================== 设置
 * 科技树背景旗（用户需求：科技树用对应国旗当背景；子国家多，要能自选 → 放设置里）
 *  · 默认「跟随当前国家」：当前科技树的国家（FILTER.country 中文国名）→ /api/flag/<code>
 *  · 「指定某面旗」：从归档的 86 面（10 主国家 + 76 子国家 / 历史国旗）里挑一面，
 *    所有国家通用；选择存 localStorage（wt_tree_flag），改完立即生效
 *  · 只走只读 GET（/api/flag/<code> + /api/flag/list），不写任何游戏数据
 * ==================================================================== */
const TREE_FLAG_KEY='wt_tree_flag';
let TREE_FLAG=(()=>{
  try{
    const s=JSON.parse(localStorage.getItem(TREE_FLAG_KEY)||'null');
    if(s&&(s.mode==='manual'||s.mode==='auto')) return {mode:s.mode,code:String(s.code||'')};
  }catch(_){}
  return {mode:'auto',code:''};
})();
let FLAG_LIST=null;                       // /api/flag/list 缓存：[{code,en,cn,main,group}]
const FLAG_MAIN_CODES=['usa','germany','ussr','britain','japan','china','italy','france','sweden','israel'];
function saveTreeFlag(){ try{ localStorage.setItem(TREE_FLAG_KEY,JSON.stringify({mode:TREE_FLAG.mode,code:TREE_FLAG.code})); }catch(_){} }
/* 中文国名 → 国旗 code（'德国' → 'germany'）。COUNTRY_CN 里 country_uk 是 britain 的别名，取第一个命中。 */
function flagCodeOfCountry(cn){
  if(!cn) return '';
  for(const k in COUNTRY_CN){ if(COUNTRY_CN[k]===cn) return k.replace(/^country_/,''); }
  return '';
}
/* 当前该显示哪面旗：指定旗优先；否则跟随当前树的国家（「全部」= 不显示）。 */
function treeFlagCode(){
  if(TREE_FLAG.mode==='manual'&&TREE_FLAG.code) return TREE_FLAG.code;
  return flagCodeOfCountry(FILTER.country);
}
/* 把旗铺到 #treeFlagBg（科技树显示区内整面旗、contain 不裁切，pointer-events:none 不挡点击）。 */
function applyTreeFlagBg(){
  const el=$('#treeFlagBg'); if(!el) return;
  const img=el.firstElementChild; if(!img) return;
  const code=(typeof mode!=='undefined'&&mode!=='vehicle')?'':treeFlagCode();
  if(code){
    if(img.dataset.code!==code){
      img.dataset.code=code;
      img.style.backgroundImage='url("/api/flag/'+encodeURIComponent(code)+'")';
    }
  }else if(img.dataset.code){
    img.dataset.code='';
    img.style.backgroundImage='';
  }
  el.classList.toggle('on',!!code);
}
/* 国旗清单：优先读只读接口 /api/flag/list；旧版服务 / 启动还没就绪时退回 10 主国旗
   （不缓存兜底结果，下次打开设置会再试一次接口，服务重启后自动变全）。 */
async function loadFlagList(){
  if(FLAG_LIST) return FLAG_LIST;
  try{
    const j=await api('/api/flag/list');
    if(Array.isArray(j)&&j.length) FLAG_LIST=j;
  }catch(e){}
  if(FLAG_LIST) return FLAG_LIST;
  return CMP_COUNTRIES.map(c=>({code:c.code,en:c.en,cn:c.cn,main:true,group:'主国家'}));
}
function flagGridHtml(flags){
  const btn=f=>'<button type="button" class="flag-opt" data-flag="'+esc(f.code)+'"'+
    ' title="'+esc(f.cn+' · '+f.en+'（country_'+f.code+'.avif）')+'">'+
    '<img src="/api/flag/'+encodeURIComponent(f.code)+'" alt="'+esc(f.cn)+'" loading="lazy" decoding="async">'+
    '<span class="nm">'+esc(f.cn)+'</span></button>';
  const main=flags.filter(f=>f.main), sub=flags.filter(f=>!f.main);
  return (main.length?'<div class="flag-sec-h">主国旗</div>'+main.map(btn).join(''):'')+
         (sub.length?'<div class="flag-sec-h">子国家 / 历史国旗</div>'+sub.map(btn).join(''):'');
}
/* ===== 设置弹窗：「⚙ 更多 → 设置」与左侧图标栏「设置」共用（科技树背景旗 + 游戏目录） =====
   关键：点下去**立刻同步**出弹窗骨架（标题 + 读取中 + 关闭），再去 await 只读接口，
   数据回来后才填内容。否则首次打开要等 /api/config + /api/flag/list（冷启动可能几秒），
   用户点了没反应就会以为「点不开」。失败也把原因写进弹窗，不留空白。 */
async function openSettingsDialog(){
  const dlg=$('#dlg');
  dlg.innerHTML=`<h3>设置</h3>
    <div id="st_body"><p class="hint">读取中…（科技树背景旗 / 游戏目录）</p></div>
    <div class="foot"><button class="ghost" data-close>关闭</button>
      <button class="primary" id="gd_save" disabled>保存游戏目录</button></div>`;
  dlg.classList.add('open'); $('#mask').classList.add('open');
  $$('#dlg button[data-close]').forEach(b=>b.onclick=closeDlg);

  let cur='', flags=null, errs=[];
  try{
    const c=await api('/api/config');
    if(c&&c.error) errs.push('游戏目录：'+c.error);
    else cur=c.gamePath||c.configured||'';
  }catch(e){ errs.push('游戏目录：'+e); }
  try{ flags=await loadFlagList(); }
  catch(e){ errs.push('国旗清单：'+e); }
  if(!Array.isArray(flags)||!flags.length){
    flags=CMP_COUNTRIES.map(c=>({code:c.code,en:c.en,cn:c.cn,main:true,group:'主国家'}));
  }
  const body=$('#st_body');
  if(!body) return;          // 等待期间已经切到别的弹窗（更新日志等），别把人家覆盖掉
  const fullList=flags.length>FLAG_MAIN_CODES.length;
  body.innerHTML=`${errs.length?'<div class="alert">读取失败：'+esc(errs.join('；'))+'（下面仍可用主国旗 / 手动填目录）</div>':''}
    <div class="settings-sec">
      <h4>科技树背景旗</h4>
      <div class="settings-row">
        <select id="st_flagmode" aria-label="科技树背景旗模式">
          <option value="auto">跟随当前国家（自动）</option>
          <option value="manual">指定某面旗（所有国家通用）</option>
        </select>
        <span class="hint">半透明水印铺在科技树后面，不挡点击；改完立即生效并记住（存本机浏览器）。</span>
      </div>
      <div id="st_flaggrid" class="flag-grid">${flagGridHtml(flags)}</div>
      ${fullList?'':'<p class="hint" style="margin:6px 0 0">当前服务暂不支持国旗清单（还没重启，或归档还在启动），先只列出 10 面主国旗；服务就绪 / 重启后可选全部 86 面（含子国家 / 历史国旗）。</p>'}
      <div id="st_flagprev" class="settings-preview"></div>
    </div>
    <div class="settings-sec" style="margin-top:14px">
      <h4>游戏目录</h4>
      <p class="hint" style="margin:0 0 10px">不同版本 / 安装位置请在此指定游戏根目录。判定标准：目录下存在 <code>client\\aces.vromfs.bin</code>。</p>
      <label for="gd_path" style="display:block;margin-bottom:6px;font-size:12.5px">游戏根目录</label>
      <input id="gd_path" style="width:100%;box-sizing:border-box" placeholder="例如 F:\\WarThunderOffline" value="${esc(cur)}">
      <p class="hint" style="margin:8px 0 0">保存后写入 <code>config.json</code>，需<b>重启服务</b>（关闭后重新用「网页版」启动）才会生效。</p>
    </div>
    <div class="settings-sec" style="margin-top:14px">
      <h4>便捷更新</h4>
      <p class="hint" style="margin:0 0 8px">当前版本 <b id="st_ver">…</b>。一键从 GitHub 检查并更新到最新版；只覆盖代码文件（.py/.html/.bat 等），
        <code>config.json</code> / <code>cache</code> / <code>work</code> 备份 / 日志一律保留，更新前自动备份、失败自动回滚。</p>
      <div class="settings-row">
        <button class="sm" id="st_checkupd">检查更新</button>
        <button class="sm" id="st_applyupd" hidden>更新到最新版</button>
        <span class="hint" id="st_upd_msg">尚未检查</span>
      </div>
    </div>
    <div class="settings-sec" style="margin-top:14px">
      <h4>挂载权重限制</h4>
      <div class="settings-row">
        <label class="rwr-switch"><input type="checkbox" id="st_noloadoutbr">
          允许挂载超过动态权重（解除「所选挂载超过该载具在本场对局锁定的权重」限制）</label>
      </div>
      <p class="hint" id="st_noloadoutbr_msg" style="margin:6px 0 0">读取中…（关闭 = 原版校验，默认关闭）</p>
    </div>
    <div class="settings-sec" style="margin-top:14px">
      <h4>${esc(I18N.t('ui.text.10032'))}</h4>
      <div class="settings-row">
        <button class="sm" id="st_bcsync">${esc(I18N.t('ui.text.10033'))}</button>
        <span class="hint" id="st_bcsync_msg">${esc(I18N.t('ui.text.10034'))}</span>
      </div>
      <p class="hint" style="margin:6px 0 0">${esc(I18N.t('ui.text.10035'))}</p>
    </div>
    <div class="settings-sec" style="margin-top:14px">
      <h4>日本語表記</h4>
      <div class="settings-row">
        <select id="st_ja_notation" aria-label="日本語表記">
          <option value="kanji">伝統用語表記（補助翼／昇降舵／方向舵／襟翼）</option>
          <option value="katakana">現代用語表記（エルロン／エレベーター／ラダー／フラップ）</option>
        </select>
        <span class="hint">航空术语的表记方式，切换后刷新页面生效（仅日语模式）。</span>
      </div>
    </div>
    <div class="settings-sec" style="margin-top:14px">
      <h4>aces 权限自动修复</h4>
      <p class="hint" style="margin:0 0 8px">游戏（尤其以管理员身份）重建资源包后，
        <code>client/aces.vromfs.bin</code> 可能变成只有管理员可读 → 工具打不开 / 装机写不进去。
        注入补丁后会写进游戏的 <code>tools/rebuild_mod_resources.py</code>，以后每次重建自动把权限修回普通用户可读。</p>
      <div class="settings-row">
        <span class="hint" id="st_aces_msg">读取中…</span>
        <button class="sm" id="st_aces_apply">注入补丁</button>
        <button class="sm" id="st_aces_repair">立即修复权限</button>
        <button class="sm ghost" id="st_aces_restore">还原补丁</button>
      </div>
    </div>
    <div class="settings-sec" style="margin-top:14px">
      <h4>排障</h4>
      <p class="hint" style="margin:0 0 8px">接口报「内部错误（id=…）」时，完整 traceback 只写在本机工具目录的
        <code>_server_errors.log</code>，不会返回给页面（避免泄露本地路径/源码）。点下面按钮就能看。</p>
      <div class="settings-row">
        <label class="rwr-switch"><input type="checkbox" id="st_apidebug" ${API_DEBUG_ON()?'checked':''}>
          调试模式（接口错误附带完整 traceback）</label>
        <button class="sm" id="st_viewlog">查看错误日志</button>
      </div>
    </div>`;
  const sel=$('#st_flagmode'), grid=$('#st_flaggrid'), prev=$('#st_flagprev');
  const syncUI=()=>{
    if(sel) sel.value=TREE_FLAG.mode;
    if(grid){
      grid.classList.toggle('auto',TREE_FLAG.mode!=='manual');
      $$('#st_flaggrid .flag-opt').forEach(b=>b.classList.toggle(
        'on',TREE_FLAG.mode==='manual'&&b.dataset.flag===TREE_FLAG.code));
    }
    if(!prev) return;
    const code=treeFlagCode();
    const meta=flags.find(f=>f.code===code)||null;
    if(!code){
      prev.innerHTML='<span class="hint">当前不显示背景：「跟随当前国家」且国家是「全部」。选一个国家，或改成「指定某面旗」。</span>';
      return;
    }
    const why=(TREE_FLAG.mode==='manual')?'指定旗（所有国家通用）'
      :('跟随当前国家：'+esc(FILTER.country)+(FILTER.country==='全部'?'（选国家后才显示）':''));
    prev.innerHTML='<img src="/api/flag/'+encodeURIComponent(code)+'" alt="'+esc(meta?meta.cn:code)+'">'+
      '<div><b>'+esc(meta?meta.cn:code)+'</b>'+
      '<div class="hint">'+why+' · country_'+esc(code)+'.avif</div></div>';
  };
  if(sel) sel.onchange=()=>{
    TREE_FLAG.mode=(sel.value==='manual')?'manual':'auto';
    if(TREE_FLAG.mode==='manual'&&!TREE_FLAG.code){
      TREE_FLAG.code=flagCodeOfCountry(FILTER.country)||(flags[0]&&flags[0].code)||'';
    }
    saveTreeFlag(); syncUI(); applyTreeFlagBg();
  };
  // 点任意一面旗 → 直接进「指定某面旗」模式（比先切模式再点少一步）
  $$('#st_flaggrid .flag-opt').forEach(b=>b.onclick=()=>{
    TREE_FLAG.mode='manual'; TREE_FLAG.code=b.dataset.flag;
    saveTreeFlag(); syncUI(); applyTreeFlagBg();
  });
  syncUI();
  // 日本語表記：伝統用語（漢字）／現代用語（カタカナ），存本机浏览器，切完刷新
  const jaNot=$('#st_ja_notation');
  if(jaNot){
    try{ jaNot.value=localStorage.getItem('wt_ja_notation')||'kanji'; }catch(e){}
    jaNot.onchange=()=>{
      try{ localStorage.setItem('wt_ja_notation', jaNot.value); }catch(e){}
      location.reload();
    };
  }
  // 排障：调试模式（接口错误附带完整 traceback）
  const dbg=$('#st_apidebug');
  if(dbg) dbg.onchange=()=>{
    try{ localStorage.setItem('wt_api_debug', dbg.checked?'1':'0'); }catch(e){}
    toast(dbg.checked?'已开调试模式：接口错误会附带完整 traceback':'已关调试模式',4000);
  };
  // 排障：查看错误日志（后端只把 traceback 写进 _server_errors.log，不返回给页面）
  const vlog=$('#st_viewlog');
  if(vlog) vlog.onclick=viewErrorLog;
  const save=$('#gd_save'), inp=$('#gd_path');
  if(save){
    save.disabled=false;
    save.onclick=async()=>{
      save.disabled=true; save.textContent='保存中…';
      try{
        const r=await post('/api/config',{gamePath:inp.value});
        if(r.ok){ toast('已保存游戏目录：'+r.message+'（重启服务后生效）',6000); closeDlg(); }
        else toast('保存失败：'+esc(r.message||'未知错误'),6000);
      }catch(e){ toast('保存失败：'+esc(e),6000); }
      save.disabled=false; save.textContent='保存游戏目录';
    };
  }

  /* ---- 修复后端挂载清单：自制武器很久以前做的，可能没进 weapon-entitlements /
     respawn-support-catalog → 陆战（地面战）选不到/出生被判「无效挂载预设」（空战不受影响）。
     这里显示诊断（还差几台车）+ 一键补登记（走装机同一条 _sync_backend_catalogs）。 ---- */
  const bcSyncBtn=$('#st_bcsync'), bcSyncMsg=$('#st_bcsync_msg');
  const refreshBc=async()=>{
    if(!bcSyncMsg) return null;
    try{
      const d=await api('/api/backend-catalogs');
      if(!d||d.ok===false){ bcSyncMsg.textContent=I18N.t('ui.text.10036')+((d&&d.error)?('：'+d.error):''); return d; }
      if(!d.exists){ bcSyncMsg.textContent=I18N.t('ui.text.10038'); return d; }
      bcSyncMsg.textContent=I18N.t('ui.text.10037',{t1:d.missing||0,t2:(d.units||[]).length});
      return d;
    }catch(e){ bcSyncMsg.textContent=I18N.t('ui.text.10036'); return null; }
  };
  if(bcSyncBtn) bcSyncBtn.onclick=async()=>{
    const old=bcSyncMsg?bcSyncMsg.textContent:'';
    bcSyncBtn.disabled=true;
    if(bcSyncMsg) bcSyncMsg.textContent=I18N.t('ui.text.10039');
    try{
      const r=await post('/api/backend-catalogs/repair',{});
      if(r&&r.ok){
        toast(I18N.t('ui.text.10040',{t1:r.entitlementUnits||0,t2:r.catalogUnits||0}),10000);
      }else{
        toast(I18N.t('ui.text.10041')+'：'+esc((r&&r.error)||(r&&r.note)||''),14000);
        if(bcSyncMsg) bcSyncMsg.textContent=old;
      }
      await refreshBc();
    }catch(e){
      toast(I18N.t('ui.text.10041')+'：'+esc((e&&e.message)||e),14000);
      if(bcSyncMsg) bcSyncMsg.textContent=old;
    }
    bcSyncBtn.disabled=false;
  };
  refreshBc();
  /* ---- 便捷开关：解除「挂载超过权重」限制（写游戏 backend 补丁 + Mod/noloadoutbr + config） ---- */
  const nlbBox=$('#st_noloadoutbr'), nlbMsg=$('#st_noloadoutbr_msg');
  const refreshNlb=async()=>{
    try{
      const s=await api('/api/noloadoutbr');
      if(nlbBox) nlbBox.checked=!!s.active;
      if(nlbMsg){
        const parts=[];
        parts.push(s.active?'已开启（重启游戏后生效）'
          :((s.backendModLoader||s.backendDynamicBR||s.modFiles)?'未完全生效（可重新开关一次修复）':'已关闭（原版校验）'));
        parts.push('backend 补丁：'+((s.backendModLoader&&s.backendDynamicBR)?'已打':((s.backendModLoader||s.backendDynamicBR)?'不完整':'无')));
        parts.push('模组文件：'+(s.modFiles?'有':'无'));
        parts.push('config 启用：'+(s.enabled?'是':'否'));
        if(s.externalPatch) parts.push('检测到非本工具打的补丁（关闭时不会乱删，请手动确认）');
        if(s.error) parts.push('错误：'+s.error);
        nlbMsg.textContent=parts.join(' · ');
      }
      return s;
    }catch(e){ if(nlbMsg) nlbMsg.textContent='读取失败：'+(e&&e.message||e); return null; }
  };
  if(nlbBox) nlbBox.onchange=async()=>{
    const on=!!nlbBox.checked;
    nlbBox.disabled=true;
    const old=nlbMsg?nlbMsg.textContent:'';
    if(nlbMsg) nlbMsg.textContent=on?'正在开启（写 backend 补丁 + Mod/noloadoutbr + 启用）…':'正在关闭并还原…';
    try{
      const r=await post('/api/noloadoutbr',{on});
      if(r&&r.ok) toast(esc(r.note||'已保存'),10000);
      else toast('操作失败：'+esc((r&&r.error)||'未知错误'),14000);
      await refreshNlb();
    }catch(e){ toast('操作失败：'+esc(e&&e.message||e),14000); if(nlbMsg) nlbMsg.textContent=old; await refreshNlb(); }
    nlbBox.disabled=false;
  };
  refreshNlb();

  /* ---- aces 权限自动修复（重建脚本补丁 + 立即修复） ---- */
  const acesMsg=$('#st_aces_msg');
  const refreshAces=async()=>{
    try{
      const s=await api('/api/aces-fix');
      const aces=s.aces||{};
      const readable=Object.values(aces).filter(v=>v==='readable').length;
      const total=Object.keys(aces).length;
      const parts=['重建脚本补丁：'+(s.patched?'已注入':'未注入')];
      if(total) parts.push('aces 可读：'+readable+'/'+total);
      if(s.lastRepair&&s.lastRepair.result){
        const fixed=Object.values(s.lastRepair.result).filter(v=>v==='readable'||v==='granted'||v==='reset').length;
        parts.push('上次修复：'+fixed+' 个');
      }
      if(s.error) parts.push('错误：'+s.error);
      if(acesMsg) acesMsg.textContent=parts.join(' · ');
      return s;
    }catch(e){ if(acesMsg) acesMsg.textContent='读取失败：'+(e&&e.message||e); return null; }
  };
  const acesAct=(btn,action,label)=>btn&&(btn.onclick=async()=>{
    btn.disabled=true;
    try{
      const r=await post('/api/aces-fix',{action});
      if(r&&r.ok) toast(label+'完成',9000);
      else toast(label+'失败：'+esc((r&&r.error)||'未知错误'),14000);
      await refreshAces();
    }catch(e){ toast(label+'失败：'+esc(e&&e.message||e),14000); }
    btn.disabled=false;
  });
  acesAct($('#st_aces_apply'),'apply','注入 aces 权限补丁');
  acesAct($('#st_aces_restore'),'restore','还原 aces 权限补丁');
  acesAct($('#st_aces_repair'),'repair','修复 aces 权限');
  refreshAces();

  /* ---- 便捷更新：检查更新 / 一键自更新（备份→替换→校验→失败回滚，只覆盖代码文件） ---- */
  const stVer=$('#st_ver'), chkBtn=$('#st_checkupd'), updBtn=$('#st_applyupd'), updMsg=$('#st_upd_msg');
  if(stVer){
    try{
      const s=await api('/api/status');
      if(stVer) stVer.textContent='v'+(s.toolVersion||'?');
    }catch(e){ if(stVer) stVer.textContent='v?'; }
  }
  if(chkBtn) chkBtn.onclick=async()=>{
    chkBtn.disabled=true;
    if(updMsg) updMsg.textContent='正在检查 GitHub（raw → api 双通道）…';
    try{
      const r=await api('/api/update/check');
      if(r.error){
        if(updMsg) updMsg.textContent='检查失败：'+r.error;
        if(updBtn) updBtn.hidden=true;
      }else if(r.hasUpdate){
        if(updMsg) updMsg.textContent='发现新版本 v'+r.latest+'（当前 v'+r.current+'）';
        if(updBtn){ updBtn.hidden=false; updBtn.textContent='更新到 v'+r.latest; }
      }else{
        if(updMsg) updMsg.textContent='已是最新 v'+(r.latest||r.current);
        if(updBtn) updBtn.hidden=true;
      }
    }catch(e){ if(updMsg) updMsg.textContent='检查失败：'+(e&&e.message||e); }
    chkBtn.disabled=false;
  };
  if(updBtn) updBtn.onclick=async()=>{
    if(!confirm('更新会先备份当前代码文件，再覆盖 .py/.html/.bat 等代码文件（不碰 config.json / cache / work 备份 / 日志），替换后自动校验，失败自动回滚。\n\n确定立即更新？更新完成后需重启服务生效。'))return;
    updBtn.disabled=true; updBtn.textContent='更新中…';
    if(updMsg) updMsg.textContent='正在下载并替换（成功后需重启服务）…';
    try{
      const r=await post('/api/update/apply',{});
      if(r.ok){
        const n=(r.replaced||[]).length, d=(r.deferred||[]).length;
        if(updMsg) updMsg.textContent='更新成功：v'+r.latest+'（替换 '+n+' 个文件'+(d?'，'+d+' 个待重启':'')+'）→ 请重启服务生效';
        toast('更新成功：'+esc(r.message||'')+'（替换 '+n+' 个文件，备份 '+esc(r.backupDir||'')+'）',14000);
        if(updBtn){ updBtn.textContent='已更新，请重启'; updBtn.disabled=true; }
      }else{
        if(updMsg) updMsg.textContent='更新失败：'+(r.error||r.message||'未知');
        toast('更新失败：'+esc(r.error||r.message||'未知'),16000);
      }
    }catch(e){ if(updMsg) updMsg.textContent='更新失败：'+(e&&e.message||e); toast('更新失败：'+esc(e&&e.message||e),16000); }
    updBtn.disabled=false;
  };
}
/* ===== 「启动游戏」一键入口（已在运行则切前台；aces 不可读会先尝试修权限）===== */
(function(){
  const b=$('#btnLaunchGame'); if(!b) return;
  b.onclick=async()=>{
    b.disabled=true; const old=b.textContent; b.textContent='启动中…';
    try{
      const j=await post('/api/launch_game',{});
      if(j && j.state==='already_running'){ toast('游戏已经在运行，已尝试切到前台',5000); }
      else if(j && j.state==='launched'){ toast('已启动游戏：'+esc(j.exe||''),7000); }
      else if(j && j.state==='acl_need_fix'){ toast('无法启动：aces 权限不可读——'+(j.hint||'请先修复权限'),12000,true); }
      else if(j && j.state==='no_exe'){ toast('无法启动：'+(j.error||'找不到游戏启动程序'),8000,true); }
      else { toast('启动失败：'+esc((j&&j.error)||'未知错误'),8000,true); }
    }catch(e){ toast('启动失败：'+esc(String(e)),8000,true); }
    b.disabled=false; b.textContent=old;
  };
})();
/* ===== 「修复权限 / 重开归档」===== */
(function(){
  const b=$('#btnFixAcl'); if(!b) return;
  b.onclick=async()=>{
    b.disabled=true; const old=b.textContent; b.textContent='修复中…';
    try{
      const j=await post('/api/fix_acl',{});
      if(j && j.ready){ toast('权限已修复，归档已重新打开',6000); location.reload(); }
      else if(j && j.reloaded===true){ toast('归档已重开',5000); location.reload(); }
      else { toast('仍未就绪：'+esc((j&&(j.reopenError||j.msg))||'未知错误')+'（可能需要管理员运行「修复aces权限.cmd」）',12000,true); }
    }catch(e){ toast('修复失败：'+esc(String(e)),8000,true); }
    b.disabled=false; b.textContent=old;
  };
})();
$('#btnSettings').onclick=openSettingsDialog;

/* ===== 「设置 → 查看错误日志」：只读展示工具目录里的 _server_errors.log 末尾若干行 =====
   后端 500 默认只回短错误码（不泄露本地路径/源码），完整 traceback 落在日志文件里；
   排障时点这里直接看，不用跑去翻文件。 */
async function viewErrorLog(){
  const dlg=$('#dlg');
  dlg.innerHTML='<h3>错误日志</h3><p class="hint">读取中…</p>'
    +'<div class="foot"><button class="ghost" data-close>关闭</button></div>';
  dlg.classList.add('open'); $('#mask').classList.add('open');
  $$('#dlg button[data-close]').forEach(b=>b.onclick=closeDlg);
  let j=null;
  try{ j=await api('/api/errors?limit=200'); }catch(e){ j={error:String(e)}; }
  const lines=(j&&j.lines)||[];
  const head=(j&&j.error)
    ? '<div class="alert">读取失败：'+esc(j.error)+'</div>'
    : (lines.length?'<p class="hint">文件：<code>'+esc(j.file||'_server_errors.log')+'</code>（工具目录下，最近 200 行）</p>'
                   :'<div class="alert">还没有内部错误记录（<code>'+esc((j&&j.file)||'_server_errors.log')+'</code> 不存在或为空）。</div>');
  dlg.innerHTML='<h3>错误日志</h3>'+head
    +(lines.length?`<pre class="mono" style="max-height:52vh;overflow:auto;white-space:pre-wrap;word-break:break-all;background:var(--bg2);border:1px solid var(--line);border-radius:6px;padding:10px;font-size:11.5px">${esc(lines.join('\n'))}</pre>`:'')
    +'<div class="foot"><button class="ghost" data-close>关闭</button></div>';
  $$('#dlg button[data-close]').forEach(b=>b.onclick=closeDlg);
}

/* ==================================================================== 启动 */
(async function(){
  poll(); loadMaterials(); loadFieldOptions(); loadExplosives(); loadWeaponNames(); await loadUnits();
  // 持续轮询服务状态：启动/重启期间横幅能自动收起，状态徽标也不会停在旧值
  // 轮询由 poll() 自己 setTimeout 串成单链（见 poll 上方注释），不要再叠加 setInterval
  window.addEventListener('beforeunload',()=>{ if(pollTimer){clearInterval(pollTimer); pollTimer=null;} });
  if(UNITS.length){
    const saved=_loadState();
    let t=null, ammo=false;
    if(saved){
      // 恢复上次的筛选/模式/载具/页签（刷新不回首页）
      if(saved.filter){
        FILTER.q = '';   // 搜索是临时的，不随刷新残留（否则科技树会被旧搜索词过滤得只剩几格）
        FILTER.kind = saved.filter.kind || 'tank';
        FILTER.country = saved.filter.country || '全部';
        FILTER.water = saved.filter.water || '全部';
      }
      if(saved.mode==='ammo'){ ammo=true; }
      if(saved.unit){ t=UNITS.find(u=>u.id===saved.unit) || null; }
    }
    if(saved && saved.tab && t){
      const k=t.kind||'tank';
      if((KIND_TABS[k]||[]).some(([x])=>x===saved.tab)) tab=saved.tab;
    }
    if(ammo){
      // 恢复弹药卡片视图
      mode='ammo';
      if(typeof syncRail==='function') syncRail();   // 顶栏模式按钮已移除：改让左侧图标栏反映恢复的模式
      $('#q').placeholder='搜索弹药名 / 国别 / 类型…';
      setView('ammo');
      renderAmmoCatalog();
    }else if(t){
      openUnit(t.id);
    }else{
      // 默认：直接显示科技树（不自动进某台载具）
      showTree();
    }
  }
})();
