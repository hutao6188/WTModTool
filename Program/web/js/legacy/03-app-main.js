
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
/* 顶栏下拉：🧰 工具箱（参数/复制/字体/权限/数据/历史年份）+ ⚙ 更多（更新日志/停止）；
   两个菜单互斥，点外部或 Esc 关闭。 */
(function(){
  const menus=[];
  for(const [w,b,m] of [['#toolboxWrap','#btnToolbox','#toolboxMenu'],
                        ['#moreWrap','#btnMore','#moreMenu']]){
    const wrap=$(w), btn=$(b), menu=$(m);
    if(wrap&&btn&&menu) menus.push({wrap,btn,menu});
  }
  if(!menus.length) return;
  const close=it=>{
    it.menu.hidden=true;
    it.menu.style.transform='';        // 清掉窄屏自动平移，避免下次以旧位置计算
    it.btn.setAttribute('aria-expanded','false');
  };
  const closeAll=()=>{ menus.forEach(close); };
  /* 顶栏换行/窄屏时，右对齐菜单可能跑到视口左侧外；按实际 rect 做一次水平平移。 */
  const position=it=>{
    it.menu.style.transform='';
    const r=it.menu.getBoundingClientRect(), pad=8;
    let dx=0;
    if(r.left<pad) dx=pad-r.left;
    else if(r.right>innerWidth-pad) dx=innerWidth-pad-r.right;
    if(dx) it.menu.style.transform='translateX('+Math.round(dx)+'px)';
  };
  menus.forEach(it=>{
    it.btn.onclick=e=>{
      e.stopPropagation();
      const willOpen=it.menu.hidden;
      closeAll();                    // 打开一个时收起另一个
      if(willOpen){ it.menu.hidden=false; it.btn.setAttribute('aria-expanded','true'); position(it); }
    };
    it.menu.addEventListener('click',e=>{ if(e.target.closest('button')) close(it); });  // 选中按钮后收起
  });
  document.addEventListener('click',e=>{ menus.forEach(it=>{ if(!it.wrap.contains(e.target)) close(it); }); });
  document.addEventListener('keydown',e=>{ if(e.key==='Escape') closeAll(); });
  addEventListener('resize',closeAll);
})();
/* fix355（P-04）：toast 队列 —— 以前单例节点，后一条直接覆盖前一条（长错误可能被冲掉）。
   现在：逐条排队显示；isErr 错误 toast 插队优先（role=alert / aria-live=assertive 保留）；
   连续相同的普通提示合并（不刷屏）；队内最多 20 条。 */
const _TOAST_Q=[]; let _TOAST_BUSY=false, _TOAST_LAST='';
function _toastNext(){
  if(_TOAST_BUSY) return;
  const t=$('#toast'); if(!t){ _TOAST_Q.length=0; return; }
  while(_TOAST_Q.length){
    const it=_TOAST_Q.shift();
    if(!it.isErr && it.m===_TOAST_LAST) continue;
    _TOAST_LAST=it.m; _TOAST_BUSY=true;
    t.innerHTML=it.m; t.classList.toggle('err',!!it.isErr); t.style.display='block';
    t.setAttribute('role',it.isErr?'alert':'status');
    t.setAttribute('aria-live',it.isErr?'assertive':'polite');
    clearTimeout(t._h);
    t._h=setTimeout(()=>{ t.style.display='none'; _TOAST_BUSY=false; _toastNext(); }, it.ms);
    return;
  }
}
function toast(m,ms=3200,isErr){
  const it={m:String(m==null?'':m),ms:Number(ms)||3200,isErr:!!isErr};
  if(it.isErr) _TOAST_Q.unshift(it); else _TOAST_Q.push(it);
  if(_TOAST_Q.length>20) _TOAST_Q.length=20;
  _toastNext();
}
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
    if(el.closest('details.fold')) return;   // fix345：details.fold 里是说明本身，不要再折成 ?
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
  // fix338（4.3）：所有 /api/save 自动带草稿版本（防另一个标签页静默覆盖）；响应由 onSaveDraftResponse 处理。
  if(String(url).indexOf('/api/save')===0 && method==='POST' && typeof o.body==='string' && window.__draftVersion!=null){
    try{ const _b=JSON.parse(o.body); if(_b && typeof _b==='object' && _b.baseVersion==null){ _b.baseVersion=window.__draftVersion; o.body=JSON.stringify(_b); } }catch(_e){}
  }
  const ac=o.__ac || ((typeof AbortController!=='undefined')?new AbortController():null);
  let timer=null;
  if(ac){ o.signal=ac.signal; timer=setTimeout(()=>{ try{ ac.abort(); }catch(e){} }, API_TIMEOUT_MS); }
  try{
    const r=await fetch(url,o);
    const j=await r.json().catch(()=>({error:'bad json', id:'', log:'_server_errors.log'}));
    if(!r.ok&&!j.error) j.error='HTTP '+r.status;
    if(String(url).indexOf('/api/save')===0 && j && typeof j==='object'){ try{ onSaveDraftResponse(j); }catch(_e){} }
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
/* ===== 全局慢操作反馈（>5s 才出现；秒数每秒+1；可取消） ===== */
const SLOW_NAMES=[['/api/tank','读取载具数据'],['/api/units','加载载具列表'],['/api/mesh','解码 3D 模型'],
  ['/api/assets','读取资源图片'],['/api/save','保存/应用改动'],['/api/install','安装到游戏'],
  ['/api/ammo','加载弹药库'],['/api/techtree','加载科技树'],['/api/economy','读取经济数据']];
function _slowName(url){ for(const [p,n] of SLOW_NAMES){ if(String(url).indexOf(p)===0) return n; } return '请求数据'; }
function _slowBox(){
  let b=document.getElementById('slowBox');
  if(b) return b;
  b=document.createElement('div'); b.id='slowBox';
  b.style.cssText='position:fixed;left:50%;top:50%;transform:translate(-50%,-50%);z-index:10000;width:min(420px,calc(100vw - 48px));padding:20px 22px;border-radius:16px;background:linear-gradient(140deg,#1d262e,#161b22 70%);border:1px solid #ffffff20;color:#edf3fa;box-shadow:0 24px 80px #0009;font:14px system-ui;color-scheme:dark;display:none';
  b.innerHTML='<div style="display:flex;align-items:center;gap:var(--sp-5);margin-bottom:var(--sp-6)"><span style="width:20px;height:20px;border-radius:50%;border:3px solid #51dec531;border-top-color:var(--viz-teal);display:inline-block;animation:slowturn .95s linear infinite"></span><b id="slowTitle" style="font-size:16px"></b></div>'
    +'<div id="slowSecs" class="hint" style="margin-bottom:var(--sp-4)"></div>'
    +'<div style="height:8px;border-radius:6px;background:#38424c;overflow:hidden"><i id="slowFill" style="display:block;height:100%;width:35%;background:var(--viz-teal);transition:width .3s"></i></div>'
    +'<div class="hint u-mt-4" id="slowHint"></div>'
    +'<div style="display:flex;justify-content:flex-end;margin-top:var(--sp-5)"><button class="ghost" id="slowCancel"></button></div>'
    +'<style>@keyframes slowturn{to{transform:rotate(1turn)}}</style>';
  document.body.appendChild(b);
  return b;
}
const _slowSt={jobs:[], t0:0, timer:null, iv:null, shown:false};
function _slowTick(){
  const box=document.getElementById('slowBox'); if(!box||!_slowSt.jobs.length) return;
  const L=(k,d)=>window.I18N?I18N.t('ui.text.'+k):d;
  const title=box.querySelector('#slowTitle'), secs=box.querySelector('#slowSecs');
  if(title){
    const u=_slowSt.jobs[0].url;
    title.textContent=L(11038,'正在处理')+'：'+_slowName(u)+(_slowSt.jobs.length>1?('（等 '+_slowSt.jobs.length+' 项）'):'');
  }
  if(secs) secs.textContent=L(11039,'已等待')+' '+Math.max(0,Math.floor((Date.now()-_slowSt.t0)/1000))+' 秒';
}
function _slowStop(){
  if(_slowSt.timer){clearTimeout(_slowSt.timer); _slowSt.timer=null;}
  if(_slowSt.iv){clearInterval(_slowSt.iv); _slowSt.iv=null;}
  const box=document.getElementById('slowBox'); if(box) box.style.display='none';
  _slowSt.t0=0; _slowSt.shown=false;
}
function _slowBegin(url, ac){
  const box=_slowBox();
  const L=(k,d)=>window.I18N?I18N.t('ui.text.'+k):d;
  const hint=box.querySelector('#slowHint'), cancel=box.querySelector('#slowCancel');
  if(hint) hint.textContent=L(11040,'程序仍在计算，请勿关闭窗口');
  if(cancel){
    cancel.textContent=L(11041,'取消');
    cancel.onclick=()=>{ _slowSt.jobs.forEach(j=>{ try{ j.ac&&j.ac.abort(); }catch(e){} }); _slowSt.jobs=[]; _slowStop(); };
  }
  const job={url:String(url||''), ac};
  _slowSt.jobs.push(job);
  // 计时以「最早那个还没结束的慢请求」为起点：多个请求并发时秒数只增不减、不会互相重置
  if(!_slowSt.t0) _slowSt.t0=Date.now();
  _slowTick();
  if(!_slowSt.timer && !_slowSt.shown){
    _slowSt.timer=setTimeout(()=>{ _slowSt.timer=null; _slowSt.shown=true; box.style.display='block'; _slowTick();
      if(!_slowSt.iv) _slowSt.iv=setInterval(_slowTick,1000); },5000);
  }
  return job;
}
function _slowEnd(tok){
  if(tok) _slowSt.jobs=_slowSt.jobs.filter(j=>j!==tok);
  if(!_slowSt.jobs.length) _slowStop(); else _slowTick();
}
/* 记录最近点击的按钮：写请求（POST）期间禁用，防重复提交 */
document.addEventListener('pointerdown', (e)=>{
  const b=e.target&&e.target.closest?e.target.closest('button,[data-busy],[role="button"]'):null;
  if(b && !b.disabled) window.__lastBtn=b;
}, true);
  /* fix356（P-09）：按钮 busy / 禁用统一 —— 写操作按钮统一入口：
     setBtnBusy(btn,true,'安装中…') → 记原文 + disabled + data-busy + aria-busy；setBtnBusy(btn,false) → 恢复原文可点。
     api() 的自动 busy（__lastBtn）也用 data-busy → 共用同一条 CSS 规则 button[data-busy]。 */
  function setBtnBusy(btn,on,text){
    if(!btn) return;
    try{
      if(on){
        if(btn.dataset.busyOld===undefined) btn.dataset.busyOld=btn.textContent;
        btn.disabled=true; btn.dataset.busy='1'; btn.setAttribute('aria-busy','true');
        if(text) btn.textContent=text;
      }else{
        const old=btn.dataset.busyOld;
        delete btn.dataset.busy; delete btn.dataset.busyOld; btn.removeAttribute('aria-busy');
        btn.disabled=false;
        if(old!==undefined) btn.textContent=old;
      }
    }catch(e){}
  }
async function api(url,opt){
  const ac=(typeof AbortController!=='undefined')?new AbortController():null;
  const tok=_slowBegin(url, ac);
  const o=Object.assign({},opt||{}); if(ac) o.__ac=ac;
  let busyBtn=null, busyOld='';
  try{
    const m=(o.method||'GET').toUpperCase();
    const writing = m!=='GET' || o.__busy===true;
    const btn = o.__btn || window.__lastBtn;
    if(writing && btn && !btn.disabled){
      busyBtn=btn; busyOld=btn.textContent; btn.disabled=true; btn.dataset.busy='1';
      if(window.__lastBtn===btn) window.__lastBtn=null;
    }
    const long=m==='GET'&&window.SYNC_LONG_APIS&&window.apiSync&&
      window.SYNC_LONG_APIS.some(p=>String(url).indexOf(p)===0);
    if(long) return await window.apiSync(url,o,()=>_apiRaw(url,o));
    return await _apiRaw(url,o);
  } finally {
    _slowEnd(tok);
    if(busyBtn){ try{ busyBtn.disabled=false; delete busyBtn.dataset.busy; if(busyOld) busyBtn.textContent=busyOld; }catch(e){} }
  }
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
      else if(j && j.needAdmin){
        toast('aces 无法读取：'+String(j.path||'aces.vromfs.bin')+'（当前用户 '+String(j.user||'?')+'）→ 需要管理员：右键「修复aces权限.cmd」→ 以管理员身份运行',16000,true);
      }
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
  cm(){ if(tab==='air_payload') renderAirPayload(); else if(tab==='air_cm') renderAirCm(); },
  armor(){ if(tab==='armor'||tab==='ship_armor') renderArmor(); },
  radar(){ try{ if(typeof refreshRadarFieldsPanel==='function') refreshRadarFieldsPanel(); }catch(e){} },
  aero(){ if(tab==='air_aero') renderAirAero(); },
  power(){ if(tab==='air_power') renderAirPower(); },
};
/* fix356（P-01）：跨页联动 —— 保存后受影响的组若不在当前页签，记进 _STALE_LINKS；
   切到对应页签时先 refetchData()（让 A/M/AIR 反映刚写入的新值）再 renderTab()。 */
const LINK_GROUP_TABS={ammo:['ammo','air_ammo'],cm:['air_payload','air_cm'],armor:['armor','ship_armor'],radar:null,aero:['air_aero'],power:['air_power']};
const _STALE_LINKS=new Set();
function _staleLinksForTab(t){
  for(const g of _STALE_LINKS){ const ts=LINK_GROUP_TABS[g]; if(ts===null||(ts&&ts.indexOf(t)>=0)) return true; }
  return false;
}
function _refreshStaleLinks(){   // 切页签后调用：有被影响且现在可见的组 → 重取数据再渲染
  try{
    if(!_STALE_LINKS.size||!_staleLinksForTab(tab)) return;
    _STALE_LINKS.clear();
    refetchData().then(()=>{ try{ renderTab(); updateCrumbs(); }catch(e){} }).catch(()=>{});
  }catch(e){}
}
function afterSave(touched){
  try{
    (touched||[]).forEach(t=>{
      const g=t&&t.group, f=LINK_PANEL_REFRESH[g];
      if(!f) return;
      const ts=LINK_GROUP_TABS[g];
      const onCur=(ts===null)||((ts||[]).indexOf(tab)>=0);
      if(onCur){ try{ f(); }catch(e){ try{ console.warn('afterSave',g,e); }catch(_){} } }
      else _STALE_LINKS.add(g);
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
  armorQuality:"装甲质量（fix368 起写到 genericArmorQuality + cumulativeArmorQuality；旧的 armorQuality 字段这版游戏坦克件不读）— 有效抗穿 = 标称厚度 × 此值",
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
/* fix359（P-03）：保存计数的**唯一写入入口** —— 直接改 appliedChanges / MODS_PENDING 一律走这里
   （selftest_fix359 会查「除声明/helper 外没有直接赋值」）：
   setApplied(n) / addApplied(n) / setModsPending(n)。它们只改状态；重绘仍由调用方 updateDirtyBadge() 负责。 */
function setApplied(n){ appliedChanges=Math.max(0,Number(n)||0); }
function addApplied(n){ setApplied((appliedChanges||0)+(Number(n)||0)); }
function setModsPending(n){ MODS_PENDING=Math.max(0,Number(n)||0); }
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
  tank:[['overview','总览'],['armor','装甲'],['ammo','弹药'],['power','动力'],['smoke','烟雾'],['electronics','电子模块'],['economy','经济'],['br','权重'],['mesh','3D']],
  air:[['overview','总览'],['air_power','动力'],['air_armor','装甲'],['air_payload','武器挂载'],['air_cm','干扰措施'],['air_ammo','弹药'],['air_aero','气动'],['electronics','电子模块'],['economy','经济'],['br','权重'],['mesh','3D']],
  helicopter:[['overview','总览'],['air_power','动力'],['air_armor','装甲'],['air_payload','武器挂载'],['air_cm','干扰措施'],['air_ammo','弹药'],['air_aero','气动'],['electronics','电子模块'],['economy','经济'],['br','权重'],['mesh','3D']],
  ship:[['overview','总览'],['ship_armor','装甲'],['ship_weapon','武器'],['electronics','电子模块'],['economy','经济'],['br','权重'],['mesh','3D']],
  human:[['overview','总览'],['ammo','弹药'],['electronics','电子模块']],
};
/* ---- 大块分组（三级导航第一层）：动力 / 装甲 / 火力 / 其它。
 * 只做显示层过滤：KIND_TABS 与 renderTab 完全不动，这里只决定「哪些页签显示出来」。
 * 不同 kind 的 KIND_TABS 不同 → 只对当前 kind 真实存在的页签归组，没有的组置灰。 */
const TAB_GROUPS=[
  {k:'drive',name:'动力',tabs:['power','air_power']},
  {k:'armor',name:'装甲',tabs:['armor','mesh','air_armor','ship_armor']},
  {k:'fire', name:'火力',tabs:['ammo','air_ammo','air_payload','air_cm','ship_weapon','electronics']},
  {k:'other',name:'其它',tabs:['overview','br','smoke','air_aero']},
  {k:'economy',name:'经济',tabs:['economy']},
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
/* fix357（P-03）：保存计数统一汇总入口 dirtyParts() —— 徽章/禁用原因/离开确认/空闲 flush 都只认这个 total，
   不再各自拼 appliedChanges + 未写入 + MODS_PENDING。
   applied = 已进内存待安装（服务端 /api/pending 校准后）；unsaved = 当前页还没进内存的输入框改动；
   mods = Mod/ 目录待生效（重启游戏后生效）。b.dataset.parts 给调试/自动化看。 */
function dirtyParts(){
  let unsaved=0;
  try{
    const chs=collectChanges();
    unsaved=changeFieldCount(chs)||chs.length;
  }catch(e){ unsaved=0; }
  const held=Math.max(0,appliedChanges||0), mods=Math.max(0,MODS_PENDING||0);
  return {applied:held, unsaved:unsaved, mods:mods, total:held+unsaved+mods};
}
function dirtyCount(){ return dirtyParts().total; }
function installDisabledReason(N){
  if(INTEGRITY_BROKEN) return ['hard','页面自检失败（'+INTEGRITY_BROKEN+'）——安装已锁死'];
  const msg=window._status&&window._status.busy;
  if(msg) return ['busy','服务端忙'+(typeof msg==='string'?'（'+msg+'）':'')+'——等这次安装/打包结束会自动恢复'];
  if(N===0) return ['idle','无待写入改动——改一个数值后按钮才会亮（留空 = 不改）'];
  return ['',''];
}
function updateDirtyBadge(){
  const _dp=dirtyParts(); const N=_dp.total;
  // 分包统计：内存改动（需要打包安装） vs Mod/ 目录改动（写盘即生效，游戏启动时重建资源）
  const modsN=Math.min(N, MODS_PENDING||0);
  const pkgN=Math.max(0, N-modsN);
  const modsOnly=(modsN>0 && pkgN===0);
  const b=$('#dirtyBadge');
  if(b){ b.textContent=N?(window.I18N&&I18N.t('ui.js.115',{t1:N})):(window.I18N&&I18N.t('ui.text.012')); b.className=N?'badge warn':'badge';
    try{ b.dataset.parts=_dp.applied+','+_dp.unsaved+','+_dp.mods; b.title='已进内存 '+_dp.applied+' 项 · 本页未写入 '+_dp.unsaved+' 项 · Mod 待生效 '+_dp.mods+' 项（合计 '+N+'）'; }catch(e){} }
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
 * 勾选/取消（航电、设备块、ECM/IRCM、APS…）是「按次追加」的：每次成功写入都 appliedChanges 加一，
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
      setModsPending(m);
      setApplied(Math.max(0,(Number(j.count)||0)-m));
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
      b.setAttribute('role','alert');
      b.innerHTML='<span id="saveErrMsg"></span>'
        +'<button type="button" id="saveErrClose">知道了</button>';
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
    setApplied(Math.max(0, Number(j.count||0)-modsN, dirtyFiles));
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
  setApplied(Math.max(0,Number(j.count)||0));   // 用服务端剩余条数校准徽章
  updateDirtyBadge();
  await refreshAfterPendingChange();
  const pj=await api('/api/pending');
  renderPendingPanel((pj&&!pj.error)?pj:{rows:[],files:0,truncated:false});
  toast('已撤销这一条改动',2600);
}
async function revertPendingAll(){
  if(!(await window.uiConfirm(I18N.t('ui.toast.007')))) return;
  const b=$('#btnPendingRevertAll'); if(b){ b.disabled=true; b.textContent='撤销中…'; }
  const j=await post('/api/reload',{});
  if(j&&j.error){
    toast('全部撤销失败：'+esc(j.error),7000,true);
    if(b){ b.disabled=false; b.textContent='全部撤销'; }
    return;
  }
  setApplied(0); dirtySeeded=true;
  updateDirtyBadge();
  await refreshAfterPendingChange();
  const pj=await api('/api/pending');
  if(pj&&!pj.error) renderPendingPanel(pj); else closeDlg();
  toast('已丢弃全部内存改动',4000);
}
/* 撤销后把页面上的旧值换回内存里的新值（保持当前载具 / 页签 / 弹药视图不变） */
async function refreshAfterPendingChange(){
  // B6：撤销后内存树整体回退了 → 对比器/挂架/3D 的缓存一起失效
  invalidateClientCaches('pending-change');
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
/* fix355（P-02）：缓存失效集中入口 —— 以前清单散落（V3/V3SHOWN/AMMO_CAT/RACK_LIB/CMP_LIB/CMP_POOL/UNIT_CACHE…），
   漏一个就出「改完/撤销后仍显示旧数据」。统一从这里清；why 仅用于调试/日志。 */
function invalidateClientCaches(why){
  try{ UNIT_CACHE.clear(); }catch(e){}
  try{ AMMO_CAT=null; }catch(e){}
  try{ RACK_LIB=null; }catch(e){}
  try{ CMP_LIB=null; CMP_POOL=[]; }catch(e){}
  try{ V3=null; V3SHOWN=null; V3KEY=null; V3SEL=null; }catch(e){}
  try{ window.__cacheEpoch=(Number(window.__cacheEpoch)||0)+1; window.__cacheEpochWhy=String(why||''); }catch(e){}
}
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
/* 点卡片 → 跳到该弹药的专属修改界面（在 #tabbox 里整页渲染，保存逻辑仍读 #tabbox） */
let _ammoScroll=0;   // 进入弹药编辑器前，记住弹药列表的滚动位置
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
const CMP_COLORS=['var(--viz-blue)','var(--viz-orange)','var(--viz-green)','var(--viz-purple)'];
let cmpRAF=0;
const CMP_COUNTRY_FULL={德:'德国',苏:'苏联',美:'美国',英:'英国',日:'日本',中:'中国',意:'意大利',
  法:'法国',瑞:'瑞典',以:'以色列'};
let CMP_LIB_ERR='';      // /api/ammo-library 不可用的原因（给界面看）
let CMP_LIB_REASON='';   // 服务端给的 reason：game_running / archive_unreadable / …
let CMP_LIB_STALE=false; // 用的是「上次成功缓存」（服务端降级时标记）
/* ---------- 3D 曲面 / 柱状图 / 热力图：公共投影参数 ---------- */
const CMP_YAW0=Math.atan2(0.34,0.30);   // 默认方位角（等距投影）
let CMP_BIG_KEY=null;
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
const CMP_KIND_CN={tank:'坦克',air:'飞机',helicopter:'直升机',ship:'舰船',human:'飞行员'};
/* 预览页载具卡上的「军种」字样（空军/陆军/海军） */
const CMP_BRANCH_CN={tank:'陆军',air:'空军',helicopter:'陆军',ship:'海军',human:'飞行员'};
/* 该国 5 台代表性载具（坦克/飞机/舰船/直升机各一台 BR 最高的，再按 BR 补满 5 台） */
const CMP_PICK_N=5;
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
let _barProgPct=-1, _barResetT=null;   // 底部进度条单调状态（fix273）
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
  setModsPending((_mods.pending? Math.max(1, Number(_mods.value||_mods.count||0)||1) : 0));
  // 底部进度条：只增不减（同一操作内绝不倒退）；meta 分类 / busy 步骤 取最大
  let _bp = -1;
  if(j.meta && j.meta.total) _bp = Math.max(_bp, 100*j.meta.done/j.meta.total);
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
  try{ if(window.__installProgress) window.__installProgress(j); }catch(_e){}
  if(j.busy){
    const steps=j.progress||[];
    const cur=steps.slice(-1)[0]||'';
    $('#barMsg').textContent=`${j.busy}（${steps.length} 步）${cur?'：'+cur:''}`;
    // 进度条：只增不减（重试/切阶段都不回跳）；到 96% 留一点点给收尾
    _bp = Math.max(_bp, Math.min(96, steps.length*13));
    _barProgPct = Math.max(_barProgPct, _bp);
    if(_barResetT){ clearTimeout(_barResetT); _barResetT=null; }
    $('#barProg').style.width=_barProgPct+'%';
  }else if(j.meta && j.meta.running){
    // 载具分类等后台 meta 进度：同样只增不减
    _barProgPct = Math.max(_barProgPct, _bp);
    if(_barResetT){ clearTimeout(_barResetT); _barResetT=null; }
    $('#barProg').style.width=(_barProgPct>0?_barProgPct:0)+'%';
  }else{
    // 空闲：若刚跑完，先补到 100% 停 0.9 秒再归零（不瞬间从 90%+ 跳回 0）
    if(_barProgPct>0){
      if(!_barResetT){
        $('#barProg').style.width='100%';
        _barResetT=setTimeout(()=>{ _barResetT=null; _barProgPct=-1; $('#barProg').style.width='0%'; }, 900);
      }
    }else{
      $('#barProg').style.width='0%';
    }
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
  try{ syncDraftFromStatus(j); }catch(e){}   // fix338：草稿恢复条 / 「草稿已保存」小状态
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
const ROMAN=['','I','II','III','IV','V','VI','VII','VIII','IX'];
/* ===== 科技树数据：/api/techtree（服务端按 shoptree.py = 游戏 shoptree.nut 算好的布局） ===== */
const LAYOUTS={};   // "country_xxx/army" -> layout
let LAYOUTS_LOADING=null;
const KIND2TYPE={tank:['army'], air:['aviation'], helicopter:['helicopters'], ship:['ships','boats']};
/* ===== 自定义 / 跨国载具（问题 1）=====
 * 这些是工具写进 Mod/wt_cross_nation/vehicles.json 的副本（跨国复制 / 自定义换国家 /
 * 隐藏载具批量进高级栏），**不在游戏原版 shop.blk 里**，所以没法塞进科技树的格子
 * （树位是游戏 shop.blk 决定的行列，硬塞会重叠/串线）。改为在科技树视图顶部给一条
 * 「自定义 / 跨国载具」栏：明确标识 + 点卡片看母体 + × 一键干净移除。 */
let CROSS_UNITS=[];
/* ===== 科技树渲染：按服务端 tree/sections/ranksHeight/lines 摆格子；
        支持「等级带折叠」（对应游戏 shopRankTable.isCollapsed + collapsed_icons） ===== */
let TREE_COL={};
try{ TREE_COL=JSON.parse(localStorage.getItem('wt_tree_col')||'{}')||{}; }catch(e){ TREE_COL={}; }
/* 载具查找（ID 大小写不一致：shop.blk 里写 ussr_t_26E，目录里可能是 ussr_t_26e） */
let _UMAP=null, _ULOW=null;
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
function so(u){ const o=u.shopOrder; return (o!=null&&o>=0)?o:999999; }


/* ===== 载具视图：科技树 / 老版列表（两个并列视图） ===== */
let VIEW=(()=>{ try{ return localStorage.getItem('wt_view')||'tree'; }catch(e){ return 'tree'; } })();
$('#viewTree').onclick=()=>setUnitView('tree');
$('#viewList').onclick=()=>setUnitView('list');
$('#q').oninput=e=>{FILTER.q=e.target.value;if(mode==='ammo')renderAmmoCatalog();else renderUnits()};

/* ==================================================================== 打开载具 */
async function openUnit(uid){
  try{ _STALE_LINKS.clear(); }catch(e){}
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
/* ==================================================================== fix338（4.3）：服务端草稿落盘/恢复 UI
 * /api/status 的 draft={exists,count,ts,version,orphan}；orphan=true 表示「上次未安装草稿」
 * 还没重放进当前内存 → 顶部显示「发现上次未安装的改动（N 项，时间）→ 恢复 / 丢弃」。
 * 正常保存成功后显示小状态「草稿已保存 hh:mm:ss · 待安装 N 项」。 */
function onSaveDraftResponse(j){
  try{
    if(j.draftVersion!=null) window.__draftVersion=Number(j.draftVersion)||0;
    if(j.draft){ window.__draftInfo=j.draft; }
    if(j.code==='draft_conflict'){
      window.__draftConflict=true;
      toast(trText('ui.text.11152','另一个页面已修改未安装改动（草稿版本已变为 v{t1}），本次改动未保存；请刷新页面后再改。',{t1:j.draftVersion!=null?j.draftVersion:'?'}),16000,true);
    }else if(j.ok){ window.__draftConflict=false; }
    updateDraftUi();
  }catch(e){}
}
function syncDraftFromStatus(j){
  try{
    const d=(j&&j.draft)||null;
    if(d){
      // 首次拿到版本才初始化；之后不随轮询自动更新 → 另一标签页改了以后本页保存会收到 409。
      if(window.__draftVersion==null && d.version!=null) window.__draftVersion=Number(d.version)||0;
      window.__draftInfo=d;
    }
    updateDraftUi();
  }catch(e){}
}
function updateDraftUi(){
  try{
    const d=window.__draftInfo||{};
    let bar=document.getElementById('draftRecoverBar');
    if(d.exists && d.orphan && d.count>0){
      if(!bar){
        bar=document.createElement('div'); bar.id='draftRecoverBar';
        bar.style.cssText='position:fixed;left:50%;top:54px;transform:translateX(-50%);z-index:100002;max-width:min(980px,94vw);background:#1f3a5f;color:var(--viz-white);font:13px/1.5 system-ui,sans-serif;padding:9px 14px;border-radius:8px;box-shadow:0 8px 24px rgba(0,0,0,.35);display:flex;gap:10px;align-items:center;flex-wrap:wrap';
        document.body.appendChild(bar);
      }
      bar.innerHTML='<span style="flex:1;min-width:240px">'+esc(trText('ui.text.11143','发现上次未安装的改动（{t1} 项，{t2}）',{t1:d.count,t2:d.ts||''}))+'</span>'
        +'<button type="button" class="primary sm" id="draftRestoreBtn" style="flex:none">'+esc(trText('ui.text.11144','恢复',{}))+'</button>'
        +'<button type="button" class="ghost sm" id="draftDiscardBtn" style="flex:none">'+esc(trText('ui.text.11145','丢弃',{}))+'</button>';
      bar.hidden=false;
      const rb=document.getElementById('draftRestoreBtn'); if(rb) rb.onclick=restoreDraft;
      const db=document.getElementById('draftDiscardBtn'); if(db) db.onclick=discardDraft;
    }else if(bar){ bar.remove(); }
    let sb=document.getElementById('draftSavedBadge');
    if(d.exists && !d.orphan && d.count>0 && d.ts){
      if(!sb){
        sb=document.createElement('div'); sb.id='draftSavedBadge';
        sb.style.cssText='position:fixed;right:12px;bottom:12px;z-index:10000;background:rgba(20,28,38,.86);color:#cfe3ff;font:11.5px/1.4 system-ui,sans-serif;padding:4px 9px;border-radius:6px;pointer-events:none';
        document.body.appendChild(sb);
      }
      const hhmmss=String(d.ts).split(' ').pop()||d.ts;
      sb.textContent=trText('ui.text.11146','草稿已保存 {t1} · 待安装 {t2} 项',{t1:hhmmss,t2:d.count});
      sb.hidden=false;
    }else if(sb){ sb.hidden=true; }
  }catch(e){}
}
async function restoreDraft(){
  const rb=document.getElementById('draftRestoreBtn'); if(rb) rb.disabled=true;
  try{
    toast(trText('ui.text.11147','草稿恢复中…',{}),5000);
    const j=await post('/api/draft',{action:'restore'});
    if(j && j.draftVersion!=null) window.__draftVersion=Number(j.draftVersion)||0;
    if(j && j.draft) window.__draftInfo=j.draft;
    if(j && j.ok){
      toast(trText('ui.text.11148','已恢复 {t1} 项未安装改动（草稿）。请点「保存并安装到游戏」让它生效。',{t1:j.restored||j.total||0}),12000);
      setTimeout(()=>{ try{ location.reload(); }catch(e){} }, 800);
      return;
    }
    const er=(j&&j.error)||'未知错误';
    showSaveError(trText('ui.text.11149','恢复草稿失败：{t1}',{t1:er}));
    toast(trText(j&&j.code==='draft_restore_partial'?'ui.text.11154':'ui.text.11149',
                 j&&j.code==='draft_restore_partial'?'草稿恢复未全部成功（原始草稿已保留）：{t1}':'恢复草稿失败：{t1}',{t1:er}),14000,true);
    updateDraftUi();
  }catch(e){ toast(trText('ui.text.11149','恢复草稿失败：{t1}',{t1:(e&&e.message)||e}),12000,true); }
  finally{ const rb2=document.getElementById('draftRestoreBtn'); if(rb2) rb2.disabled=false; }
}
async function discardDraft(){
  const d=window.__draftInfo||{};
  let ok=true;
  try{ ok=await window.uiConfirm(trText('ui.text.11150','丢弃这份未安装草稿？丢弃后上次未安装的改动无法恢复。',{})); }catch(e){ ok=true; }
  if(!ok) return;
  try{
    const j=await post('/api/draft',{action:'discard'});
    if(j && j.draftVersion!=null) window.__draftVersion=Number(j.draftVersion)||0;
    if(j && j.draft) window.__draftInfo=j.draft;
    if(j && j.ok){ toast(trText('ui.text.11151','草稿已丢弃（{t1} 项）',{t1:j.discarded!=null?j.discarded:(d.count||0)}),9000); updateDraftUi(); }
    else toast(trText('ui.text.11153','丢弃草稿失败：{t1}',{t1:(j&&j.error)||'未知错误'}),12000,true);
  }catch(e){ toast(trText('ui.text.11153','丢弃草稿失败：{t1}',{t1:(e&&e.message)||e}),12000,true); }
}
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
/* 确认框文案不走 DOM 自动翻译（历史上是原生 confirm，现在走 uiConfirm）→ 显式按 key 取译文。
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
  if(!(await window.uiConfirm(trText('ui.text.9912','确定把「{t1}」的本体数据还原为原版初始值？\n还原会覆盖该载具本次会话里所有未安装的本体改动（含本页未提交的输入），生成「待改动」；点「保存并安装到游戏」后才真正落地。',{t1:A.name||unit})))) return;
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
  _refreshStaleLinks();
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
  _refreshStaleLinks();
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
  try{
    const _b=document.getElementById('btnInstall');
    if(_b) _b.textContent = A.mod ? (window.I18N?I18N.t('ui.text.11029'):'保存 MOD 文件（重启游戏生效）') : (window.I18N?I18N.t('ui.text.013'):'保存并安装到游戏');
    if(A.mod && (tab==='br'||tab==='economy')){
      document.getElementById('tabbox').innerHTML='<div class="alert info">'+(window.I18N?I18N.t('ui.text.11028'):'MOD 载具无 wpcost/catalog，该页不可用')+'</div>';
      return;
    }
  }catch(_e){}
  if(tab==='armor')renderArmor(); else if(tab==='ammo')renderAmmo();
  else if(tab==='mesh')renderMesh();
  else if(tab==='air_armor')renderAirArmor(); else if(tab==='air_payload')renderAirPayload();
  else if(tab==='air_cm')renderAirCm();
  else if(tab==='air_ammo')renderAmmo();
  else if(tab==='air_aero')renderAirAero();
  else if(tab==='air_power')renderAirPower();
  else if(tab==='electronics')renderElectronics();
  else if(tab==='ship_armor')renderShipArmor(); else if(tab==='ship_weapon')renderShipWeapons();
  else if(tab==='economy'){ if(window.renderEconomy) window.renderEconomy(); }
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
/* 固定战斗室的车（斐迪南这类）没有 turret 组：名字里的 turret_* 其实是战斗室 → 归车体。
 * 和 meshsrv.classify_bucket 的规则一致，保证装甲页和 3D 视图分到同一处。 */
let HAS_TURRET_GROUP=true;
/* 后端是否提供「部件位置 / 3D 可见性」字段（问题 8）。旧服务端没有这两个字段，
 * 此时整列（位置 + 3D）不渲染，避免一列「未检测」误导用户；重启服务后自动出现。 */
let HAS_PART3D=false;
function closeDlg(){$('#dlg').classList.remove('open');$('#dlg').classList.remove('wide');$('#mask').classList.remove('open');
  // 更新日志的「详情」是叠在上面的二级弹窗：关主弹窗时顺手把它也收掉，别留一层遮罩盖住页面
  if(typeof clDetailClose==='function') clDetailClose();}
$('#mask').onclick=closeDlg;
document.addEventListener('click',e=>{
  if(e.target&&e.target.dataset&&e.target.dataset.close!==undefined) closeDlg();
});
document.addEventListener('keydown',e=>{if(e.key==='Escape')closeDlg()});
/* ===== 弹窗可访问性（fix305）：dialog 语义 / 焦点圈定 / 焦点归还 =====
 * 各页仍沿用旧的「dlg.innerHTML=…; dlg.classList.add('open')」写法（25 个文件、100+ 处）——
 * 这里不改调用方，用 MutationObserver 感知 #dlg 的 open 类，统一补 aria-labelledby、
 * 首焦点、Tab 圈定与关闭后的焦点归还；焦点圈定只对最上层弹窗生效（#clDlg 二级弹窗、
 * .cmp-big-dlg 放大层、#installPanel 安装弹窗打开时让给它们）。 */
(function(){
  const dlg=document.getElementById('dlg');
  if(!dlg||typeof MutationObserver!=='function') return;
  const FOCUSABLE='a[href],area[href],button:not([disabled]),input:not([disabled]):not([type="hidden"]),select:not([disabled]),textarea:not([disabled]),iframe,summary,[tabindex]:not([tabindex="-1"])';
  const visible=el=>!!(el&&el.getClientRects().length)&&!el.closest('[hidden]');
  const focusables=()=>Array.from(dlg.querySelectorAll(FOCUSABLE)).filter(visible);
  const higherLayerOpen=()=>{
    const cl=document.getElementById('clDlg');
    if(cl&&cl.classList.contains('open')) return true;
    const big=document.getElementById('cmpBigMask');
    if(big&&!big.hidden) return true;
    const ip=document.getElementById('installPanel');
    if(ip&&ip.open) return true;
    const uc=document.getElementById('uiConfirmMask');
    if(uc&&!uc.hidden) return true;
    return false;
  };
  /* 标题 id → aria-labelledby；没有标题且没给 aria-label 时不硬编一个中文名（六语界面会念中文） */
  const syncLabel=()=>{
    const h=dlg.querySelector('h3,h4');
    if(h){
      if(!h.id) h.id='dlgTitle';
      dlg.setAttribute('aria-labelledby',h.id);
    }else{
      dlg.removeAttribute('aria-labelledby');
    }
  };
  let wasOpen=dlg.classList.contains('open');
  let lastFocused=null;
  const onClassChange=()=>{
    const open=dlg.classList.contains('open');
    if(open&&!wasOpen){
      lastFocused=document.activeElement;
      syncLabel();
      /* 等本轮 innerHTML 渲染完再聚焦容器本身（tabindex=-1），读屏会先念标题；Tab 再进入第一个控件 */
      requestAnimationFrame(()=>{ if(dlg.classList.contains('open')){ try{dlg.focus({preventScroll:true});}catch(e){ try{dlg.focus();}catch(_){} } } });
    }else if(!open&&wasOpen){
      const t=lastFocused; lastFocused=null;
      if(t&&t.isConnected&&typeof t.focus==='function'&&!higherLayerOpen()){
        try{t.focus({preventScroll:true});}catch(e){}
      }
    }
    wasOpen=open;
  };
  new MutationObserver(onClassChange).observe(dlg,{attributes:true,attributeFilter:['class']});
  /* 弹窗开着时内容可能被重绘（如待写入面板刷新）→ 标题换了要同步 labelledby */
  new MutationObserver(()=>{ if(dlg.classList.contains('open')) syncLabel(); }).observe(dlg,{childList:true});
  /* Tab 圈定：在 topmost 的 #dlg 内循环；焦点跑到弹窗外时拉回 */
  document.addEventListener('keydown',e=>{
    if(e.key!=='Tab'||!dlg.classList.contains('open')||higherLayerOpen()) return;
    const list=focusables();
    if(!list.length){ e.preventDefault(); try{dlg.focus({preventScroll:true});}catch(_){} return; }
    const first=list[0], last=list[list.length-1], a=document.activeElement;
    if(!dlg.contains(a)){ e.preventDefault(); (e.shiftKey?last:first).focus(); return; }
    if(!e.shiftKey&&a===last){ e.preventDefault(); first.focus(); }
    else if(e.shiftKey&&a===first){ e.preventDefault(); last.focus(); }
  },true);
})();
/* ===== fix355（V-07）：#clDlg（更新日志详情）与 .cmp-big-dlg（3D 放大层）焦点圈定 / 归还 =====
 * #dlg 的焦点圈定（fix305）在二级层打开时会让位（higherLayerOpen）——这里给两个二级层补上：
 * 打开 → 记住原焦点、聚焦层内首个可聚焦控件；Tab 在层内循环；关闭 → 焦点归还。 */
(function(){
  const F='a[href],area[href],button:not([disabled]),input:not([disabled]):not([type="hidden"]),select:not([disabled]),textarea:not([disabled]),iframe,summary,[tabindex]:not([tabindex="-1"])';
  const vis=el=>!!(el&&el.getClientRects().length)&&!el.closest('[hidden]');
  const cl=document.getElementById('clDlg');
  const bigMask=document.getElementById('cmpBigMask');
  let clOpen=cl?cl.classList.contains('open'):false, bigOpen=bigMask?!bigMask.hidden:false;
  let clPrev=null, bigPrev=null;
  const focusIn=(root)=>{
    const list=Array.from(root.querySelectorAll(F)).filter(vis);
    try{ (list[0]||root).focus({preventScroll:true}); }catch(e){ try{ (list[0]||root).focus(); }catch(_){} }
    return list;
  };
  if(cl){
    try{ if(!cl.hasAttribute('tabindex')) cl.setAttribute('tabindex','-1'); }catch(_){}
    new MutationObserver(()=>{
      const o=cl.classList.contains('open');
      if(o&&!clOpen){ clPrev=document.activeElement; requestAnimationFrame(()=>{ if(cl.classList.contains('open')&&!cl.contains(document.activeElement)) focusIn(cl); }); }
      else if(!o&&clOpen){ const t=clPrev; clPrev=null; if(t&&t.isConnected&&t.focus){ try{t.focus({preventScroll:true});}catch(_){} } }
      clOpen=o;
    }).observe(cl,{attributes:true,attributeFilter:['class']});
  }
  if(bigMask){
    const root=bigMask.querySelector('.cmp-big-dlg')||bigMask;
    try{ if(!root.hasAttribute('tabindex')) root.setAttribute('tabindex','-1'); }catch(_){}
    new MutationObserver(()=>{
      const o=!bigMask.hidden;
      if(o&&!bigOpen){ bigPrev=document.activeElement; requestAnimationFrame(()=>{ if(!bigMask.hidden&&!root.contains(document.activeElement)) focusIn(root); }); }
      else if(!o&&bigOpen){ const t=bigPrev; bigPrev=null; if(t&&t.isConnected&&t.focus){ try{t.focus({preventScroll:true});}catch(_){} } }
      bigOpen=o;
    }).observe(bigMask,{attributes:true,attributeFilter:['hidden']});
  }
  document.addEventListener('keydown',e=>{
    if(e.key!=='Tab') return;
    let root=null;
    if(cl&&cl.classList.contains('open')) root=cl;
    else if(bigMask&&!bigMask.hidden) root=(bigMask.querySelector('.cmp-big-dlg')||bigMask);
    if(!root) return;
    const l=Array.from(root.querySelectorAll(F)).filter(vis);
    if(!l.length){ e.preventDefault(); try{root.focus({preventScroll:true});}catch(_){} return; }
    const first=l[0], last=l[l.length-1], a=document.activeElement;
    if(!root.contains(a)){ e.preventDefault(); (e.shiftKey?last:first).focus(); return; }
    if(!e.shiftKey&&a===last){ e.preventDefault(); first.focus(); }
    else if(e.shiftKey&&a===first){ e.preventDefault(); last.focus(); }
  },true);
})();
/* ===== 统一确认框（fix307）：替代原生 confirm，alertdialog + 焦点圈定/归还 + 六语按钮 =====
 * 调用：const ok = await uiConfirm(message, {okText?, cancelText?});
 * 默认焦点落在「取消」（危险操作回车不误确认）；Esc = 取消；独立叠层（z-index 80/81），
 * 不会覆盖/关闭已打开的 #dlg / #clDlg；关闭后焦点回到打开前元素。 */
(function(){
  const mask=document.getElementById('uiConfirmMask');
  const dlg=document.getElementById('uiConfirm');
  const msg=document.getElementById('uiConfirmMsg');
  const okBtn=document.getElementById('uiConfirmOk');
  const cancelBtn=document.getElementById('uiConfirmCancel');
  window.uiConfirm=function(message,opts){
    if(!(mask&&dlg&&msg&&okBtn&&cancelBtn)){
      return Promise.resolve(typeof window.confirm==='function'?!!window.confirm(String(message==null?'':message)):false);
    }
    if(!mask.hidden) return Promise.resolve(false);   // 同一时刻只允许一个确认框
    return new Promise(function(resolve){
      let prev=null;
      const close=function(ok){
        if(mask.hidden) return;
        mask.hidden=true; dlg.hidden=true; msg.textContent='';
        document.removeEventListener('keydown',onKey,true);
        const t=prev; prev=null;
        try{ resolve(!!ok); }catch(e){}
        if(t&&t.isConnected&&typeof t.focus==='function'){ try{t.focus({preventScroll:true});}catch(e){} }
      };
      function onKey(e){
        if(mask.hidden) return;
        if(e.key==='Escape'){ e.preventDefault(); e.stopImmediatePropagation(); close(false); return; }
        if(e.key==='Tab'){
          e.preventDefault(); e.stopImmediatePropagation();
          const list=[cancelBtn,okBtn];
          const i=list.indexOf(document.activeElement);
          const next=e.shiftKey?(i<=0?list.length-1:i-1):(i<0||i===list.length-1?0:i+1);
          list[next].focus();
        }
      }
      prev=document.activeElement;
      msg.textContent=String(message==null?'':message);
      okBtn.textContent=(opts&&opts.okText)||((window.I18N&&I18N.t)?I18N.t('ui.text.11111'):'OK');
      cancelBtn.textContent=(opts&&opts.cancelText)||((window.I18N&&I18N.t)?I18N.t('ui.text.118'):'Cancel');
      mask.hidden=false; dlg.hidden=false;
      okBtn.onclick=function(){ close(true); };
      cancelBtn.onclick=function(){ close(false); };
      document.addEventListener('keydown',onKey,true);
      try{cancelBtn.focus({preventScroll:true});}catch(e){ try{cancelBtn.focus();}catch(_){} }
    });
  };
})();
/* 导弹制导：整体换结构 + 还原武器原值（全局事件委托，弹药页/弹药库/修改弹窗通用） */
document.addEventListener('click',async e=>{
  const refreshAmmo=async(blk)=>{
    if(mode==='ammo'){
      const editing=!!document.querySelector('#btnBackAmmo');   // 弹药库编辑器是否开着
      AMMO_CAT=null; await renderAmmoCatalog();
      // 编辑器开着时重建后用同一 blk 重新打开：否则只回列表/卡片显示旧值（fix269）
      if(editing && blk && typeof window.openAmmoEditor==='function'){
        try{ window.openAmmoEditor(blk); }catch(err){}
      }
    }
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
      addApplied(1); updateDirtyBadge();
      const _sk=(r.twinsSkipped||[]).map(x=>esc(String(x.rel||'').split('/').pop()+'（'+(x.reason||'跳过')+'）')).join('、');
      toast('已整体转换制导结构 → '+esc(r.guidanceLabel||to)
        +(r.donor?`<br><span class="hint">母体：${esc(String(r.donor).split('/').pop())}</span>`:'')
        +(r.warning?`<br><span class="hint">${esc(r.warning)}</span>`:'')
        +(_sk?`<br><span class="hint">以下孪生副本未同步：${_sk}</span>`:''), r.warning||_sk?12000:6000);
      await refreshAmmo(blk);
    }else{
      const bad=(j.results||[]).filter(r=>!r.ok);
      toast('改制导失败：'+bad.map(b=>esc(b.error)).join('；'),8000,true);
    }
    return;
  }
  const rv=e.target.closest('[data-revert-weapon]');
  if(rv){
    const blk=rv.dataset.revertWeapon;
    if(!(await window.uiConfirm(trText('ui.text.9913','还原此武器文件到归档原值（丢弃该武器本会话的全部 in-memory 改动，含 _default 副本）？\n\n注意：这里只还原炮/武器文件（weapon.bullets、弹参数等）。wpcost 的「备弹 ammoCount / maxCount」不在武器文件里，不会被它还原——要还原备弹请点备弹旁的「还原备弹」按钮。')))) return;
    const j=await post('/api/save',{changes:[{kind:'revert_weapon',blk}]});
    if(j.ok){
      const r=(j.results||[])[0]||{};
      toast('已还原武器原值'+(r.reverted&&r.reverted.length?`（${r.reverted.length} 个文件）`:''));
      await refreshAmmo(blk);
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
    if(!(await window.uiConfirm(trText('ui.text.9914','把该弹种的备弹 ammoCount/maxCount 还原为原版（client 归档原值）？\n\n只动这两个数，不动别的弹种，也不动炮文件；生成待改动，点「保存并安装到游戏」才落地。')))) return;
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
  layers:{outer:true,hull:true,inner:true,struct:true,other:true},
  buckets:{hull:true,turret:true,mask:true,other:true},
  // 部位细筛：与「装甲」页签的 chips 是同一份状态（两处联动）
  kinds:{hull:true,turret:true,mask:true,shield:true,inner:true,struct:true,other:true}};

const LAYER_CN={outer:'外部',hull:'车体',inner:'内部',struct:'机体结构件',other:'其它'};
const BUCKET_CN={hull:'车体',turret:'炮塔',mask:'炮盾',other:'其它'};
/* 图例：每层的"颜色/线型"说明（和 viewer3d.js 里的渲染规则一一对应） */
const LAYER_LEGEND=[
  ['outer','#93c5fd','rgba(37,99,235,.45)','外部/附加装甲 · 半透明可穿透（按装甲质量上色）'],
  ['hull','var(--viz-olive)','var(--viz-olive)','车体/炮塔主装甲 · 实体（按装甲质量上色）'],
  ['inner','var(--viz-night)','var(--viz-night)','内部装甲/内部模块 · 压暗深色（X 光模型）'],
  ['struct','#a78bfa','#7c3aed','机体结构件（翼梁/操纵钢索/连杆）· 紫色，可与内部件分开看'],
  ['other','var(--viz-gray)','var(--viz-gray)','其它（履带/负重轮/炮管…）· 灰实心'],
];

/* 本车游戏内到底有没有这条弹链：
   · 默认弹链（顶层 bullet / kind=default）永远有；
   · 其余看载具 blk 的 modifications —— API 已经给每条弹链带上 mod（改装条目）和 registered。
   共享炮文件（*_user_cannon.blk 等）里常带着同类炮的全部弹种，但车没有的弹种游戏里用不到。 */
let AMMO_SHOW_SHARED=false;      // 是否显示「炮文件里有、但本车没有」的弹种（默认收起）
/* 一门炮的整张卡片（坦克「弹药」与飞机「武器挂载」里的机炮共用） */
/* 导弹/火箭可编辑字段（= 后端 wtlib.ROCKET_EDIT_FIELDS 白名单，两边必须一致，
 * 否则要么输入框写不进去、要么白名单里的字段界面上根本没有输入框）。
 * 老格式：顶层 timeFire/force(+二级 timeFire1/force1)；新格式（62 份，如 PL-15）把动力段
 * 挪进 propulsion0/1/impulse0{time,force,massLost}，那种只读展示（见 propulsionHtml）。 */
const ROCKET_FLDS=[
  ['loadFactorMax','可承受过载 loadFactorMax','G',0],
  ['timeFire','动力段时长 timeFire','s',1],
  ['force','推力 force','N',1],
  ['timeFire1','二级动力段时长 timeFire1','s',1],
  ['force1','二级推力 force1','N',1],
  ['mass','质量 mass','kg',1],
  ['massEnd','燃尽质量 massEnd','kg',1],
  ['endSpeed','末端速度 endSpeed','m/s',1],
  ['startSpeed','初速 startSpeed','m/s',0],
  ['machMax','最大马赫 machMax','',1],
  ['maxSpeed','投弹最大速度 maxSpeed','m/s',0],
  ['maxDistance','最大射程 maxDistance','m',0],
  ['rangeMax','动力射程 rangeMax','m',0],
  ['timeLife','自毁时间 timeLife','s',1],
  ['explosiveMass','装药 explosiveMass','kg',0],
  ['warheadMass','战斗部 warheadMass','kg',1],
  ['maxDeltaAngle','最大偏转角 maxDeltaAngle','rad',1],
  ['caliber','口径 caliber','m',1],
  ['length','长度 length','m',1],
];
// 导引头（guidance 块）可编辑参数
const SEEKER_FLDS=[
  ['rangeMax','最大距离 rangeMax','m','最大作用/搜索距离（m）'],
  ['fov','视场 fov','°','导引头视场角（搜索/跟踪的角度范围）'],
  ['gateWidth','门宽 gateWidth','','跟踪门宽度（目标偏离门中心太多会丢跟踪）'],
  ['lockAngleMax','最大锁定角 lockAngleMax','°','目标偏离天线轴多少度内可锁定（°）'],
  ['angleMax','最大角度 angleMax','°','跟踪时允许的最大偏角（°）'],
  ['rateMax','最大跟踪速率 rateMax','°/s','导引头跟踪角速率上限（°/s）'],
  ['minAngleToSun','最小太阳角 minAngleToSun','°','太阳太近会致盲/丢跟踪；目标与太阳夹角小于它时无法稳定跟踪'],
  ['sideLobesAttenuation','旁瓣衰减 sideLobesAttenuation','dB','旁瓣回波衰减（dB），抑制旁瓣干扰'],
  ['angleGateRate','角门速率 angleGateRate','°/s','角度门限变化速度（跟踪门随角速率移动）'],
  ['lockDistance','锁定距离 lockDistance','m','允许进入主动搜索/锁定的距离条件（不是最大探测距离）；R-77-1 16km、AIM-120 20km'],
  ['prolongationTimeMax','最大延长锁定 prolongationTimeMax','s','失锁后允许继续用预测(Held)制导的最长时间；常见 1s'],
  ['targetRadiusMin','最小目标半径 targetRadiusMin','','最小目标半径（过小目标/杂波门限）'],
  ['breakLockMaxTime','脱锁最大时间 breakLockMaxTime','s','脱锁允许的最长时间'],
  ['warmUpTime','预热时间 warmUpTime','s','导引头预热时间'],
  ['workTime','工作时间 workTime','s','导引头工作时间（超时停止工作）'],
  ['lockTimeOut','锁定超时 lockTimeOut','s','发射后经过该时间（严格大于）才进入主动搜索/开锁；R-77-1/AIM-120=0.75s'],
];
/* 制导方式（整体换结构，不是只改字符串） */
const GUIDANCE_TYPE_CN={
  saclos:'线控 SACLOS（lineOfSightAutopilot）',
  laser:'激光半主动（laserSeeker）',
  optical:'光学/红外/电视（opticalSeeker）',
  radar:'雷达（radarSeeker）',
  sns:'GPS/INS 惯导（sns）',
};
/* 改制导目标（value=后端母体键；fix295：红外拆成「对地红外 IR ground」/「对空红外 IR AAM」，
 * 按本弹弹种域（w.guidanceDomain=air/ground）只显示匹配的供体——对地弹不会出现 AIM-9L 这类
 * AAM 红外母体；后端也会拒绝不匹配的显式供体（ir_ground/ir_aam）。
 * 条目：[value, 中文兜底 label, 中文兜底 title, 弹种域(''=不限), i18n label key, i18n title key] */
const GUIDANCE_TARGETS=[
  ['ir_ground','对地红外（IR ground）','对地弹用红外供体 AGM-65D：targetSignatureType=infraRed + groundVehiclesAsTarget/surfaceAsTarget，对地弹道表；只能用于对地弹（对空弹会被拒绝）','ground','ui.text.11042','ui.text.11044'],
  ['ir_aam','对空红外（IR AAM）','对空弹（AAM）用红外供体 AIM-9L：aircraftAsTarget + 对空弹道表；只能用于对空弹（对地弹会被拒绝）','air','ui.text.11043','ui.text.11045'],
  ['ir','红外导引头（自动按弹种选供体）','弹种域判不出时用：对地弹→AGM-65D / 对空弹→AIM-9L；能判定时请直接选上面两个明确供体','','ui.text.11049',''],
  ['tv','电视导引头（TV）','AGM-65B 母体：designationSourceType=camera + targetSignatureType=optic'],
  ['laser','激光半主动 laser','地狱火 AGM-114K 母体（需载具激光照射器，否则锁不了）'],
  ['radar_active','雷达-主动（ARH）','AIM-120C 母体（主动雷达导引头 + 惯导）'],
  ['radar_semi','雷达-半主动（SARH）','半主动雷达母体（AGM-122/PL-10 同结构）'],
  ['saclos','线控 SACLOS','TOW 母体（lineOfSightAutopilot）'],
  ['sns','GPS/INS 惯导 sns','Grom-1 母体'],
];
const GUIDANCE_CONVERT_TYPES=GUIDANCE_TARGETS.map(t=>t[0]);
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
/* 开关类改动成功后的统一收尾：按钮立即亮（乐观 +1）→ 350ms 后用服务端逐字段真值校准 */
function bumpDirtyNow(){
  addApplied(1);
  updateDirtyBadge();
  scheduleDirtySync();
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
const AIR_ARMOR_NOTE=`<div class="alert info">飞机与坦克不同：<b>装甲是「材质类」</b>（<code>DamageParts</code> 分组名 = 材质，
      部件只带 <code>hp</code>/伤害倍率）；厚度、等效抗穿、质量在<b>全局材质库</b>
      <code>gamedata/flightmodels/dm/armorclasses.blk</code> 里。<b class="tag bad">改材质 = 全局生效</b>，
      会影响所有用该材质的飞机。</div>`;
/* ===== 综合图（15 列挂点矩阵，tier 换算偏移）+ 展开视图 + 悬停卡 ===== */
let HP_META=null;            // 当前单元 tier 元数据：{byCol, byIndex, slots, midline}
let HP_INFO={};              // blk → _hardpoint_item（图标/中文名/参数）

/* ===== 挂点投影（侧视 / 俯视）：矢量绘制 + 轮廓平滑 + 缩放/平移 =====
 * 轮廓来自 /api/airhardpoints：服务端把三角面栅格化到 160×160 再追踪边界，
 * 原始边界是逐像素台阶链（F-4E 185 个点，每级约 0.14 m）——直接铺到放大后的
 * 面板上就是"碎边/破碎感"。这里先 Chaikin 平滑（保留机翼根/尾撑凹陷），再画到
 * 600×400 的矢量画布上：缩放 8 倍仍是矢量，不会糊。
 * 交互：滚轮以光标为中心缩放、拖动平移、双击放大（≥6x 时双击复位）、右上 −/＋/重置。
 */
const HP_VIEWS={};                       // kind -> {k,tx,ty,pins,W,H}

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
let AIR_AERO_MODE = localStorage.getItem('wt_air_aero_mode') || 'detail';
const AIR_SIMPLE_PRESETS = {
  safe:   {maneuver:85,  stability:110, speed:0.95, strength:1.2},
  normal: {maneuver:100, stability:100, speed:1.0,  strength:1.0},
 激进:   {maneuver:160, stability:130, speed:1.2,  strength:3.0}
};
/* 一键保存：收集当前页改动 → 应用 + 安装 合一（/api/save 带 install:true） */
/* 批量修改（全员）：目前支持「发动机马力」——坦克 VehiclePhys/engine/horsePowers、
   飞机 EngineN/Main/Power；绝对值或倍数；分批（每批 300 台）循环直到改完。
   改动只进内存，最后仍需点「保存并安装到游戏」落盘。 */
async function bulkEditDialog(){
  $('#dlg').innerHTML=`<h3>${esc(I18N.t('ui.text.10761'))}</h3>
    <div class="alert info">${esc(I18N.t('ui.text.10762'))}</div>
    <div class="kv">
      <div class="u-gc-all"><label>${esc(I18N.t('ui.text.10763'))}</label>
        <select id="bk_field" class="u-w100">
          <option value="power">${esc(I18N.t('ui.text.10764'))}</option>
        </select></div>
      <div class="u-gc-all"><label>${esc(I18N.t('ui.text.10765'))}</label>
        <select id="bk_mode" class="u-w100">
          <option value="mul">${esc(I18N.t('ui.text.10766'))}</option>
          <option value="abs">${esc(I18N.t('ui.text.10767'))}</option>
        </select></div>
      <div><label>${esc(I18N.t('ui.text.10768'))}</label>
        <input id="bk_value" value="2" class="u-w100"></div>
      <div><label>${esc(I18N.t('ui.text.10769'))}</label>
        <select id="bk_scope" class="u-w100">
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
    if(!(await window.uiConfirm(I18N.t('ui.text.10777',{t1:mode==='abs'?val:String(val),t2:scope})))) return;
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
      addApplied(changed);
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
  if(!(await window.uiConfirm(I18N.t('ui.toast.156'))))return;
  const btn=$('#btnInstall'); setBtnBusy(btn,true,'安装中…');
  let job=null, rep=null;
  try{
    // 1) 先把当前页输入写入内存（/api/save，快；失败则保留输入、不启动安装）
    if(changes.length){
      const s=await post('/api/save',{changes});
      if(!s||!s.ok){
        const bad=(s&&s.results||[]).filter(r=>!r.ok);
        toast('保存失败：'+(bad.length?bad.map(b=>esc(b.kind+' → '+b.error)).join('；'):esc((s&&s.error)||'未知错误')),12000,true);
        return;
      }
      addApplied(changeFieldCount(changes));
      refreshOrigAfterSave();
    }
    // 2) fix339（2.1）：启动异步安装 job（立即 202 jobId）；进度/取消/关闭由 shared/install-progress.js 驱动
    const j=await post('/api/install',{tag:'webtool'});
    if(j&&j.ok&&j.jobId){
      if(typeof window.__installRunJob==='function'){
        job=await window.__installRunJob(j.jobId);      // 轮询到终态；期间可关弹窗继续浏览/取消
      }else{
        // 兜底：页面脚本尚未加载完成 → 手工轮询（无进度 UI；完成后照常走成功/失败处理）
        for(let _k=0;_k<1800;_k++){
          const q=await api('/api/jobs/'+encodeURIComponent(j.jobId));
          if(q&&['done','failed','cancelled'].includes(q.state)){ job=q; break; }
          await new Promise(r=>setTimeout(r,700));
        }
      }
      rep=job&&(job.result||null);
      try{ if(window.__installProgressClose) window.__installProgressClose(); }catch(e){}
      if(job&&job.state==='cancelled'){
        toast('已取消安装：'+esc(job.message||job.error||'')+'　改动仍在待安装（客户端已保持安装前状态）',15000,true);
        return;
      }
      if(!job || job.state==='failed' || !rep || !rep.ok){
        const _err=(job&&(job.error||job.message))||(rep&&rep.error)||'未知错误';
        if(typeof window.__installShowError==='function'){ window.__installShowError(job||{state:'failed',error:_err}); }
        else { toast('安装失败：'+esc(_err),20000,true); }
        return;
      }
    }else if(j&&j.ok&&(j.modsOnly||(j.install&&j.install.ok))){
      rep=j.install||j;        // modsOnly / direct 即时成功（无重打包）
    }else if(j&&j.error){
      toast('启动安装失败：'+esc(j.error),14000,true); return;
    }else{
      toast('安装失败：服务端未返回 jobId',12000,true); return;
    }
    if(rep&&rep.ok){
      setApplied(0);                          // 安装成功 → 内存改动已落盘
      // B6：装机后磁盘已变 → 前端所有缓存都要失效，否则再点回载具/弹药库还是旧数据
      invalidateClientCaches('installed');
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
      await loadUnits();                      // 刷新载具列表/科技树（装机可能改了 shop/wpcost，避免显示旧数据）
      if(mode==='ammo'){ renderAmmoCatalog(); }
      else if(curUnit) await openUnit(curUnit);
    }else{
      const _err=(rep&&rep.error)||'未知错误';
      if(typeof window.__installShowError==='function'){ window.__installShowError({state:'failed',error:_err}); }
      else { toast('安装失败：'+esc(_err),16000,true); }
    }
  }catch(e){
    toast('安装请求失败：'+esc((e&&e.message)||e),14000,true);
  }finally{
    setBtnBusy(btn,false);
    updateDirtyBadge();
  }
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
  if(!(await window.uiConfirm(I18N.t('ui.msg.013')))) return;
  try{ await post('/api/shutdown',{}); }catch(e){}
  toast('已停止，可以关闭此页面了');
  setTimeout(()=>{document.body.innerHTML='<div class="hint" style="padding:40px;text-align:center">WT 改模工具已停止。</div>'},300);
};
/* fix342（5.3.7）：一键回原厂基线（危险操作，需输入 RESET 确认；只恢复有原厂基线的容器） */
async function openFactoryResetDialog(){
  const T=(k,zh,p)=>{ try{ if(window.I18N&&I18N.t){const v=I18N.t(k,p); if(v&&v!==k)return v;} }catch(e){} let z=String(zh||''); if(p) Object.keys(p).forEach(kk=>{ z=z.split('{'+kk+'}').join(String(p[kk])); }); return z; };
  let plan=null;
  try{ plan=await api('/api/factory-reset/info'); }catch(e){ toast(T('ui.text.11263','回原厂失败：{t1}',{t1:(e&&e.message)||e}),8000,true); return; }
  if(!plan||plan.ok===false){ toast('读取回原厂预检失败：'+esc((plan&&plan.error)||'未知错误'),9000,true); return; }
  const cont=plan.containers||[];
  const rows=cont.map(c=>`<tr><td><b>${esc(c.name)}</b></td><td>${c.available?('✅ '+esc(c.baselineLabel||'基线')):'<span style="color:var(--bad)">— 缺基线（保持现状）</span>'}</td><td class="hint">${c.exists?(Math.round((c.currentSize||0)/104857.6)/10)+' MB':'不存在'}</td></tr>`).join('');
  const rb=plan.rebuild||{}; const md=plan.mod||{}; const st=plan.state||{};
  const stateTxt=['draftCurrent','fieldHistory','installHistory'].map(k=>`${k}:${(st[k]&&st[k].exists)?'有':'无'}`).join(' · ');
  const dlg=$('#dlg');
  dlg.innerHTML=`<h3>${esc(T('ui.text.11254','一键回原厂基线（危险操作）'))}</h3>
    <div class="alert warn">${esc(T('ui.text.11255','会改写游戏容器（只恢复有原厂基线的容器）；先自动备份当前状态到 work/_before-factoryreset-* 并固定（pinned）；失败会用该备份回滚。不会删除用户 Mod / 自制武器 / 配置。'))}</div>
    <table><thead><tr><th>容器</th><th>原厂基线</th><th>当前大小</th></tr></thead><tbody>${rows}</tbody></table>
    <div class="hint u-mt-3">${esc(T('ui.text.11256','将还原：tools/rebuild_mod_resources.py 补丁 ← .bak-wttool（当前补丁=${t1}，备份存在=${t2}）；移除 Mod/noloadoutbr（${t3}）+ config 键；清空草稿/字段历史/安装历史与内存 pending。',{t1:rb.patched?'是':'否',t2:rb.restorable?'是':'否',t3:md.noloadoutbr?'存在':'不存在'}))}</div>
    <div class="hint">${esc(T('ui.text.11257','保留（不删）：_custom_weapons.json / _change_country.json / _cross_nation.json / _ammo_unlocks.json / config.json / 其它 Mod 目录（wt_cross_nation、wt_newvehicles、historical_br 及用户 Mod）。'))}</div>
    <div class="hint">state: ${esc(stateTxt)} · pendingFiles=${esc(plan.pendingFiles??'—')}</div>
    ${(plan.missing||[]).length?`<div class="alert warn">${esc(T('ui.text.11258','缺少原厂基线的容器（将保持现状，不会假装已还原）：{t1}',{t1:(plan.missing||[]).join('、')}))}</div>`:''}
    ${(plan.warnings||[]).length?`<div class="hint u-color-warn">⚠ ${esc((plan.warnings||[]).join('；'))}</div>`:''}
    <div class="toolbar u-mt-4"><label>${esc(T('ui.text.11259','输入 RESET 确认执行'))}</label><input id="fr_confirm" placeholder="RESET" autocomplete="off" style="width:160px"><button type="button" class="primary" id="fr_go" disabled>${esc(T('ui.text.11260','执行一键回原厂'))}</button></div>
    <div class="foot"><button type="button" class="ghost" data-close>${esc(T('ui.text.11162','关闭'))}</button></div>`;
  dlg.classList.add('open'); $('#mask').classList.add('open');
  $$('#dlg button[data-close]').forEach(b=>b.onclick=closeDlg);
  const inp=$('#fr_confirm'), go=$('#fr_go');
  if(inp) inp.oninput=()=>{ if(go) go.disabled=(inp.value.trim()!=='RESET'); };
  if(go) go.onclick=async()=>{
    if(!inp||inp.value.trim()!=='RESET') return;
    go.disabled=true; go.textContent=T('ui.text.11261','正在回原厂…（请勿关闭页面）');
    try{
      const j=await post('/api/factory-reset',{confirm:'RESET'});
      closeDlg();
      if(j&&j.ok){
        toast(T('ui.text.11262','已回原厂：{t1}；安全备份 {t2}（pinned）',{t1:(j.applied||[]).join('、'),t2:j.safety_backup||''}),18000);
        setApplied(0); curKind=null; M=null; AIR=null; invalidateClientCaches('factory-reset');
        await loadUnits(); if(curUnit) openUnit(curUnit);
      }else{
        toast(T('ui.text.11263','回原厂失败：{t1}',{t1:(j&&j.error)||'未知错误'}),20000,true);
        if(j&&j.rolledBack){ try{ await loadUnits(); }catch(e){} }
      }
    }catch(e){ toast(T('ui.text.11263','回原厂失败：{t1}',{t1:(e&&e.message)||e}),16000,true); }
  };
}

/* fix342（5.3.2）：字段级改动历史面板 —— 列表 / 按载具筛选 / 单条撤销 / 撤销上一步 */
async function openHistoryDialog(){
  const T=(k,zh,p)=>{ try{ if(window.I18N&&I18N.t){const v=I18N.t(k,p); if(v&&v!==k)return v;} }catch(e){} let z=String(zh||''); if(p) Object.keys(p).forEach(kk=>{ z=z.split('{'+kk+'}').join(String(p[kk])); }); return z; };
  let lastQ='';
  const load=async(unit)=>{
    lastQ=unit||'';
    let raw=null;
    try{ raw=await api('/api/history?limit=300'+(unit?('&unit='+encodeURIComponent(unit)):'')); }
    catch(e){ toast(T('ui.text.11253','撤销失败：{t1}',{t1:(e&&e.message)||e}),8000,true); return; }
    if(!raw||raw.ok===false){ toast(T('ui.text.11253','撤销失败：{t1}',{t1:(raw&&raw.error)||'读取失败'}),10000,true); return; }
    const items=raw.items||[];
    const dlg=$('#dlg');
    dlg.innerHTML=`<h3>${esc(T('ui.text.11236','改动历史（字段级）'))} <span class="badge">${items.length}</span> <span class="sub">${esc(T('ui.text.11237','最近 {t1} 批 / {t2} 字段（环形）',{t1:raw.batches??'?',t2:raw.total??'?'}))}</span></h3>
      <div class="alert info">${esc(T('ui.text.11238','每次保存成功都会记录字段级 old→new；撤销只改内存待改动（还需要正常「保存并安装」才生效）；结构/新增/删除类记录请在「待改动预览」里整文件撤销。'))}</div>
      <div class="toolbar"><label>${esc(T('ui.text.11239','按载具/字段筛选'))}</label><input id="hist_q" value="${esc(unit||'')}" placeholder="${esc(T('ui.text.11240','载具 ID / 名称 / 字段 / 文件'))}" class="u-w280"><button type="button" class="sm" id="hist_search">${esc(T('ui.text.11241','筛选'))}</button><span class="sp"></span><button type="button" class="sm primary" id="hist_undo_last">${esc(T('ui.text.11242','撤销上一步'))}</button></div>
      <div style="max-height:52vh;overflow:auto"><table><thead><tr><th>${esc(T('ui.text.11243','时间 / 批次'))}</th><th>${esc(T('ui.text.11244','载具 / 文件'))}</th><th>${esc(T('ui.text.11245','字段'))}</th><th>${esc(T('ui.text.11246','旧值 → 新值'))}</th><th></th></tr></thead><tbody>
      ${items.length?items.map(e=>`<tr style="${e.undone?'opacity:.55':''}"><td style="white-space:nowrap">${esc(e.ts||'')}<div class="hint">${esc(e.batchId||'')} · ${esc(e.kind||'')}</div></td><td>${esc(e.unit||e.ctx||'—')}<div class="hint">${esc(e.label||'')} · ${esc(String(e.path||'').split('/').pop()||'')}</div></td><td><code>${esc(e.field||'')}</code><div class="hint">${esc(e.op||'')}</div></td><td>${esc(JSON.stringify(e.old))} → ${esc(JSON.stringify(e.new))}</td><td>${e.op==='changed'&&!e.undone?`<button type="button" class="sm" data-hist-undo="${esc(e.id)}">${esc(T('ui.text.11247','撤销此条'))}</button>`:(e.undone?`<span class="tag">${esc(T('ui.text.11248','已撤销'))}</span>`:`<span class="hint">${esc(T('ui.text.11249','结构类：用待改动预览'))}</span>`)}</td></tr>`).join(''):`<tr><td colspan="5" class="hint">${esc(T('ui.text.11250','没有历史记录（保存一次后才会出现）'))}</td></tr>`}
      </tbody></table></div>
      <div class="foot"><button type="button" class="ghost" data-close>${esc(T('ui.text.11162','关闭'))}</button></div>`;
    dlg.classList.add('open'); $('#mask').classList.add('open');
    $$('#dlg button[data-close]').forEach(b=>b.onclick=closeDlg);
    const q=$('#hist_q');
    const doSearch=()=>load((q&&q.value||'').trim());
    const sb=$('#hist_search'); if(sb) sb.onclick=doSearch;
    if(q) q.addEventListener('keydown',ev=>{ if(ev.key==='Enter'){ ev.preventDefault(); doSearch(); } });
    const afterUndo=async(j,what)=>{
      if(j&&j.ok){
        toast(T('ui.text.11251','已撤销 {t1} 项；改动已回到待安装（记得保存并安装）',{t1:(j.undone||[]).length}),11000);
        try{ if(typeof syncDirtyFromServer==='function') await syncDirtyFromServer(); }catch(e){}
        try{ updateDirtyBadge(); }catch(e){}
        await load(lastQ);
      }else{
        toast(T('ui.text.11253','撤销失败：{t1}',{t1:(j&&j.error)||'未知错误'}),12000,true);
      }
    };
    $$('#dlg button[data-hist-undo]').forEach(btn=>btn.onclick=async()=>{
      btn.disabled=true;
      try{ await afterUndo(await post('/api/history/undo',{id:btn.dataset.histUndo}),'one'); }
      catch(e){ toast(T('ui.text.11253','撤销失败：{t1}',{t1:(e&&e.message)||e}),10000,true); btn.disabled=false; }
    });
    const ul=$('#hist_undo_last');
    if(ul) ul.onclick=async()=>{
      ul.disabled=true;
      try{
        const pre=await api('/api/history?limit=1');
        const latest=((pre&&pre.items)||[])[0];
        if(!latest||latest.undone){ toast('没有可撤销的历史记录',6000); ul.disabled=false; return; }
        if(!(await window.uiConfirm(T('ui.text.11252','撤销最近一批改动（批次 {t1}）？只改内存待改动，仍需保存并安装。',{t1:latest.batchId||''})))){ ul.disabled=false; return; }
        await afterUndo(await post('/api/history/undo',{last:true}),'last');
      }catch(e){ toast(T('ui.text.11253','撤销失败：{t1}',{t1:(e&&e.message)||e}),10000,true); ul.disabled=false; }
    };
  };
  await load('');
}

$('#btnBackups').onclick=async()=>{
  const raw=await api('/api/backups');
  const list=Array.isArray(raw)?raw:((raw&&raw.items)||[]);
  const meta=Array.isArray(raw)?{}:(raw||{});
  if(!Array.isArray(list)&&!list.length&&!(raw&&(raw.ok||raw.items))){toast('读取备份失败');return}
  // fix341（5.3）：备份增强 UI —— pin / 大小 / 来源版本 / 包含文件 / changes 摘要 / 立即校验 / 安装历史
  const T=(k,zh,p)=>{ try{ if(window.I18N&&I18N.t){const v=I18N.t(k,p); if(v&&v!==k)return v;} }catch(e){} let z=String(zh||''); if(p) Object.keys(p).forEach(kk=>{ z=z.split('{'+kk+'}').join(String(p[kk])); }); return z; };
  const totalMB=((meta.totalBytes||list.reduce((a,b)=>a+(b.size||b.aces||0),0))/1048576).toFixed(0);
  const fsize=n=>{ n=Number(n||0); return n>=1048576 ? (n/1048576).toFixed(1)+' MB' : Math.max(1,Math.round(n/1024))+' KB'; };
  const changeHtml=b=>{
    if(!b.hasChanges || !(b.changes||[]).length) return `<span class="hint">${esc(T('ui.text.11224','未记录 changes'))}</span>`;
    const rows=(b.changes||[]).slice(0,20).map(c=>`<div class="u-my-1"><code>${esc(c.kind||'?')}</code> ${esc(JSON.stringify(c.target||{}))} <span class="hint">${esc(JSON.stringify(c.params||{}).slice(0,180))}</span></div>`).join('');
    return `<details><summary>${esc(T('ui.text.11216','改了什么（{t1} 项）',{t1:b.changesCount||b.changes.length}))}</summary><div style="max-height:180px;overflow:auto">${rows}</div></details>`;
  };
  const hist=(meta.history||[]).slice(0,20);
  const histHtml=hist.length?`<details class="u-mt-5"><summary>${esc(T('ui.text.11223','安装历史（最近 {t1} 次）',{t1:hist.length}))}</summary>
    <div style="max-height:220px;overflow:auto"><table><thead><tr><th>时间</th><th>结果</th><th>备份</th><th>改动</th></tr></thead><tbody>
    ${hist.map(h=>`<tr><td>${esc(h.ts||'')}</td><td>${h.ok?'✅':(h.cancelled?'⏹':'❌')} ${esc(h.error?String(h.error).slice(0,80):'')}</td><td class="hint">${esc(h.backupName||'—')}</td><td>${esc(T('ui.text.11216','改了什么（{t1} 项）',{t1:h.changesCount||0}))}${h.changes&&h.changes.length?`<div class="hint">${esc((h.changes||[]).slice(0,6).map(c=>c.kind+' '+JSON.stringify(c.target||{})).join('；'))}</div>`:''}</td></tr>`).join('')}
    </tbody></table></div></details>`:'';
  $('#dlg').innerHTML=`<h3>${esc(T('ui.text.11232','备份列表'))} / 回滚</h3>
    <div class="alert info">${esc(T('ui.text.11212','备份增强：固定（pinned）备份不会被自动清理；回滚前安全备份（_before-restore-*）单独只保留最近 {t1} 份。',{t1:meta.restoreKeep??3}))}
    每次装机前会把容器 + 清单整体备份到 <code>work/_before-&lt;tag&gt;-&lt;时间戳&gt;</code>，并附 <code>backup.json</code> 与 <code>changes.json</code>（本次安装改了什么）。
    当前共 <b>${meta.count??list.length}</b> 份（已固定 <b>${meta.pinnedCount??0}</b> / 回滚前安全备份 <b>${meta.restoreCount??0}</b>）/ <b>${totalMB} MB</b>；普通备份保留最近 <b>${meta.keep??8}</b> 份、上限 <b>${meta.maxMb??800} MB</b>。回滚前会校验版本与摘要；回滚会先备份“当前”状态；恢复前若发现『备份未包含的校验文件』与备份清单不一致，会列出差异由你确认（不静默采纳）。</div>
    <table><thead><tr><th>时间 / 版本</th><th>目录 / 状态</th><th>内容 / 改了什么</th><th>操作</th></tr></thead><tbody>
    ${list.map(b=>`<tr data-bdir="${esc(b.dir)}">
      <td style="white-space:nowrap">${esc(b.time)}<div class="hint">${esc(T('ui.text.11221','来源版本 {t1} · 工具 {t2}',{t1:b.sourceVersion||'—',t2:b.toolVersion||'—'}))}</div></td>
      <td class="pname" style="max-width:230px" title="${esc(b.dir)}">${esc(b.name)}
        <div>${b.pinned?'<span class="tag ok">📌 '+esc(T('ui.text.11215','固定'))+'</span> ':''}${b.isRestore?'<span class="tag warn">'+esc(T('ui.text.11222','回滚前安全备份（自动保留最近 {t1} 份）',{t1:meta.restoreKeep??3}))+'</span> ':''}${b.note?'<span class="hint">'+esc(b.note)+'</span>':''}</div></td>
      <td class="hint" style="max-width:330px">${esc(fsize(b.size))} · ${esc((b.files||[]).join(', '))}<div>${changeHtml(b)}</div></td>
      <td>
        <button type="button" class="sm ghost" data-pin="${b.pinned?0:1}" data-bdir="${esc(b.dir)}" title="${esc(b.pinned?T('ui.text.11214','取消固定'):T('ui.text.11213','已固定的备份不会被自动清理（pin）'))}">${b.pinned?'★ '+esc(T('ui.text.11214','取消固定')):'☆ '+esc(T('ui.text.11215','固定'))}</button>
        ${b.isRestore?'':`<button type="button" class="sm" data-verify="${esc(b.dir)}">${esc(T('ui.text.11217','立即校验'))}</button>
        <button type="button" class="sm" data-restore="${esc(b.dir)}">回滚到它</button>`}
        <button type="button" class="sm ghost" data-export="${esc(b.dir)}" title="把这份备份打包成 zip 下载">导出 zip</button>
        <div class="hint" data-vres="${esc(b.dir)}"></div>
      </td></tr>`).join('')}
    </tbody></table>
    ${histHtml}
    <div class="foot"><button type="button" class="ghost" data-history>${esc(T('ui.text.11235','改动历史'))}</button><button type="button" class="ghost" data-factory title="危险操作：恢复原厂基线（只恢复有基线的容器；先自动备份并 pin；保留用户 Mod/自制数据）">${esc(T('ui.text.11254','一键回原厂基线（危险操作）'))}</button><button class="ghost" data-cleanup title="按保留策略清理：pinned 不删；回滚前安全备份只留最近 ${meta.restoreKeep??3} 份">清理旧备份</button>
      <button class="ghost" data-import title="从 zip 导入备份为 work/_before-import-*（校验通过才保留）">导入备份 zip</button>
      <input type="file" id="bkImportFile" accept=".zip,application/zip" style="display:none">
      <button class="ghost" data-close>关闭</button></div>`;
  $('#dlg').classList.add('open');$('#mask').classList.add('open');
  $$('#dlg button[data-close]').forEach(b=>b.onclick=closeDlg);
  $$('#dlg button[data-history]').forEach(b=>b.onclick=()=>{ closeDlg(); openHistoryDialog(); });
  $$('#dlg button[data-factory]').forEach(b=>b.onclick=()=>{ closeDlg(); openFactoryResetDialog(); });
  const cl=$('#dlg button[data-cleanup]');
  if(cl) cl.onclick=async()=>{
    cl.disabled=true; cl.textContent='清理中…';
    const j=await post('/api/backups/cleanup',{});
    if(j&&j.ok){
      toast(`已清理 ${(j.removed||[]).length}${(j.removedRestore||[]).length?('+安全备份'+j.removedRestore.length):''} 份旧备份，释放 ${((j.freedBytes||0)/1048576).toFixed(1)} MB；剩余 ${j.kept} 份（pinned ${j.keptPinned??0}，安全备份 ${j.keptRestore??0}）`,9000);
      closeDlg(); $('#btnBackups').click();
    }else{ toast('清理失败：'+esc((j&&j.error)||'未知错误'),7000); cl.disabled=false; cl.textContent='清理旧备份'; }
  };
  $$('#dlg button[data-pin]').forEach(btn=>btn.onclick=async()=>{
    btn.disabled=true;
    try{
      const j=await post('/api/backups/pin',{dir:btn.dataset.bdir,pinned:btn.dataset.pin==='1'});
      if(j&&j.ok){ toast(T('ui.text.11231','备份已固定 / 已取消固定'),5000); closeDlg(); $('#btnBackups').click(); }
      else { toast('设置失败：'+esc((j&&j.error)||'未知错误'),7000); btn.disabled=false; }
    }catch(e){ toast('设置失败：'+esc((e&&e.message)||e),7000); btn.disabled=false; }
  });
  $$('#dlg button[data-verify]').forEach(btn=>btn.onclick=async()=>{
    const dir=btn.dataset.verify;
    btn.disabled=true; const old=btn.textContent; btn.textContent=T('ui.text.11218','校验中…');
    try{
      const j=await post('/api/backups/verify',{dir});
      const v=j&&j.verify||{};
      const msg=(j&&j.ok)? T('ui.text.11219','校验通过（{t1} 项）',{t1:(v.checked||[]).length}) : T('ui.text.11220','校验失败：{t1}',{t1:((v.errors||[]).join('；')||(j&&j.error)||'未知错误').slice(0,300)});
      const tgt=[...document.querySelectorAll('#dlg [data-vres]')].find(el=>el.getAttribute('data-vres')===dir)||null;
      if(tgt){ tgt.textContent=msg; tgt.style.color=(j&&j.ok)?'var(--ok,var(--viz-teal))':'var(--bad,var(--viz-red-soft))'; }
      toast(msg, j&&j.ok?5000:10000, !(j&&j.ok));
    }catch(e){ toast('校验失败：'+esc((e&&e.message)||e),8000,true); }
    btn.disabled=false; btn.textContent=old;
  });
  $$('#dlg button[data-restore]').forEach(btn=>btn.onclick=async()=>{
    const dir=btn.dataset.restore;
    if(!(await window.uiConfirm(I18N.t('ui.msg.020',{t1:dir}))))return;
    let j=await post('/api/restore',{dir});
    if(j&&j.code==='restore_adopt_required'){
      // fix341（5.3）：严格恢复 —— 默认不 adopt；列出差异让用户明确选择
      const diffs=j.diffs||[];
      const lines=diffs.slice(0,8).map(d=>`${d.key} (${d.file||''})\n  备份: ${String(d.expected||'').slice(0,12)}… / 当前: ${String(d.actual||'').slice(0,12)}…`).join('\n');
      const msg=T('ui.text.11226','以下『备份未包含的校验文件』当前磁盘与备份清单不一致（共 {t1} 项）：',{t1:diffs.length})+'\n'+lines+'\n\n'+T('ui.text.11227','保持现状并重算清单（允许采纳）？');
      if(!(await window.uiConfirm(msg))){ toast(T('ui.text.11229','中止'),5000); return; }
      j=await post('/api/restore',{dir,allowAdopt:true});
    }
    // fix348（5.3.9）：回滚默认异步 job —— 轮询 /api/jobs/<id> 到终态，取 job.result 当回滚结果
    if(j&&j.jobId){
      toast('正在回滚…（后台任务 '+esc(j.jobId)+'）',4000);
      let jb=null;
      for(let k=0;k<900;k++){
        await new Promise(r=>setTimeout(r,400));
        try{
          const q=await api('/api/jobs/'+encodeURIComponent(j.jobId));
          if(q&&q.state&&(q.state==='done'||q.state==='failed'||q.state==='cancelled')){ jb=q; break; }
        }catch(_e){}
      }
      if(jb){ j=(jb.result||{ok:false,error:jb.error||jb.message||'回滚失败'}); if(jb.state==='done'&&jb.result&&jb.result.ok) j.ok=true; }
      else { j={ok:false,error:'回滚任务超时/未结束（刷新查看 /api/jobs/'+j.jobId+'）'}; }
    }
    closeDlg();
    if(j&&j.ok&&j.ok!==false) toast(T('ui.text.11230','已采纳差异并恢复完成（完整性 [OK] {t1} 项）',{t1:j.integrity?.ok_lines??'?'})+(j.adopted&&j.adopted.length?(' · adopted '+j.adopted.length):''),10000);
    else toast('回滚失败：'+esc((j&&j.error)||('回滚后完整性异常 '+(j?.integrity?.bad_lines??'?'))),12000,true);
    setApplied(0); curKind=null; M=null; AIR=null;
    await loadUnits(); if(curUnit) openUnit(curUnit);
  });


    /* fix344（5.3.3）：导出 zip（GET /api/backups/export?dir=） + 导入 zip（文件 → base64 → POST /api/backups/import） */
    $$('#dlg button[data-export]').forEach(btn=>btn.onclick=()=>{
      const dir=btn.dataset.export;
      const a=document.createElement('a');
      a.href='/api/backups/export?dir='+encodeURIComponent(dir);
      a.download='';
      document.body.appendChild(a); a.click(); a.remove();
    });
    const impBtn=$('#dlg button[data-import]'), impFile=$('#bkImportFile');
    if(impBtn && impFile){
      impBtn.onclick=()=>impFile.click();
      impFile.onchange=async()=>{
        const f=impFile.files && impFile.files[0]; if(!f) return;
        if(f.size > 512*1024*1024){ toast('zip 过大（>512MB）',8000,true); return; }
        impBtn.disabled=true; const old=impBtn.textContent; impBtn.textContent='导入中…';
        try{
          const data=await new Promise((res,rej)=>{ const fr=new FileReader(); fr.onload=()=>res(String(fr.result||'')); fr.onerror=()=>rej(fr.error||new Error('读取文件失败')); fr.readAsDataURL(f); });
          const j=await post('/api/backups/import',{filename:f.name,data});
          if(j&&j.ok){ toast('已导入备份：'+esc(j.name||'')+'（校验通过）',8000); closeDlg(); $('#btnBackups').click(); }
          else { toast('导入失败：'+esc((j&&j.error)||'未知错误'),10000,true); impBtn.disabled=false; impBtn.textContent=old; }
        }catch(e){ toast('导入失败：'+esc((e&&e.message)||e),10000,true); impBtn.disabled=false; impBtn.textContent=old; }
      };
    }

};

/* Esc / 点遮罩关详情：capture 阶段拦下来，避免同时把底下的更新日志弹窗也关掉 */
document.addEventListener('keydown',e=>{
  if(e.key==='Escape'&&clDetailOpen_()){ e.stopPropagation(); e.preventDefault(); clDetailClose(); }
},true);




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

/* ==================================================================== 启动 */
(async function(){
  /* task-18 ESM ready-gate：pages/* 是 module（defer，在 DOMContentLoaded 前求值完）。本 IIFE 是解析期执行的，
     此刻 main.js 还没跑（window.__WTSHARED 不存在），所以先等 DOMContentLoaded，再等 whenReady；
     兜底：没有 __WTSHARED（旧部署/漏发 main.js）时按原逻辑直接跑。 */
  try{
    if(document.readyState==='loading') await new Promise(function(r){ document.addEventListener('DOMContentLoaded', r, {once:true}); });
    if(window.__WTSHARED && window.__WTSHARED.whenReady && typeof window.__WTSHARED.whenReady.then==='function') await window.__WTSHARED.whenReady;
  }catch(e){}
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
  /* fix308：侧栏新增「载具」栏目，启动时也要点亮当前模式（此前默认 vehicle 时没有任何按钮高亮） */
  if(typeof syncRail==='function') syncRail();
})();
