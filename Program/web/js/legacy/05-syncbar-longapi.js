
/* ==================================================================== 同步进度 + 长接口守卫
 * 后端 GET /api/sync 返回 {running,label,done,total,pct,elapsed}。
 * 只有「真要解析归档」时才 running；命中磁盘缓存时秒回，本组件不显示任何东西。
 */
(function(){
  'use strict';
  const bar=$('#syncbar'), fill=bar?bar.querySelector('i'):null;
  const ov=$('#syncov'), pctEl=$('#syncpct'), subEl=$('#syncsub'), ovFill=$('#syncfill');
  let _shown=false, _last=-1, _hideT=null;
  let _lastPct=-1, _lastKey='';      // 进度只增不减；任务切换不倒退（fix273）

  function paint(st){
    const running=!!(st&&st.running);
    let pct=(st&&typeof st.pct==='number')?st.pct:-1;
    if(running){
      _shown=true; clearTimeout(_hideT);
      if(bar) bar.classList.add('on');
      if(ov) ov.classList.add('on');
      const key=String((st&&st.key)||'');
      const sameKey=(!_lastKey || key===_lastKey);
      if(pct>=0){
        pct=Math.max(_lastPct>=0?_lastPct:0, pct);   // 只增不减：多个构建/阶段切换/重试都不回跳
        _lastPct=pct;
      }else if(_lastPct>=0){
        pct=_lastPct;                                 // 不确定阶段沿用当前进度，不退回 35%
      }else{
        pct=35;
      }
      if(fill) fill.style.width=pct+'%';
      if(ovFill) ovFill.style.width=pct+'%';
      if(pctEl){
        if(sameKey && st && st.done && st.total) pctEl.textContent=pct+'%'+((st.done&&st.total)?(' （'+st.done+' / '+st.total+'）'):'');
        else if(st&&st.label) pctEl.textContent=pct+'% · '+st.label;
        else pctEl.textContent=pct+'%';
      }
      if(subEl&&st&&st.label) subEl.textContent=st.label;
      if(key) _lastKey=key;
    }else if(_shown){
      // 完成后自动消失（不残留）
      _shown=false;
      if(pct>=0){ if(fill) fill.style.width='100%'; if(ovFill) ovFill.style.width='100%'; }
      _hideT=setTimeout(()=>{
        if(bar) bar.classList.remove('on');
        if(ov) ov.classList.remove('on');
        if(fill) fill.style.width='0%';
        if(ovFill) ovFill.style.width='0%';
        if(pctEl) pctEl.textContent='—';
        _last=-1;
        _lastPct=-1; _lastKey='';
      }, 260);
    }
  }
  window.__wtSyncPaint=paint;
  window.__wtSyncShow=()=>{ if(!_shown) paint({running:true,pct:-1}); };
  window.__wtSyncHide=()=>paint({running:false,pct:-1});

  const getSync=async()=>{
    try{ const r=await fetch('/api/sync',{cache:'no-store'}); if(!r.ok) return null; return await r.json(); }
    catch(e){ return null; }
  };
  window.__wtSyncGet=getSync;
  // 页面加载后如果服务端正在重建缓存，立刻显示（不必等到某个长接口）
  (async()=>{ const j=await getSync(); if(j) paint(j); })();
})();

/* 长接口守卫：超过 400ms 才亮进度（命中缓存时不闪），结束后自动消失 */
window.SYNC_LONG_APIS=['/api/ammo-library','/api/ammo-catalog','/api/rack-library',
  '/api/fieldoptions','/api/units','/api/techtree','/api/weaponnames','/api/explosives',
  '/api/materials','/api/overheat'];
window.apiSync=async function(url,opt,fn){
  const t0=(window.performance?performance.now():Date.now());
  let timer=null, visible=false;
  const show=setTimeout(()=>{
    visible=true;
    if(window.__wtSyncShow) window.__wtSyncShow();
    timer=setInterval(async()=>{
      const j=window.__wtSyncGet?await window.__wtSyncGet():null;
      if(j&&window.__wtSyncPaint) window.__wtSyncPaint(j);
    },320);
  },400);
  try{
    return await fn();
  }finally{
    clearTimeout(show);
    if(timer) clearInterval(timer);
    if(visible){
      // 最后一次刷新，确认是否真的结束（服务端可能还在预热别的视图）
      const j=window.__wtSyncGet?await window.__wtSyncGet():null;
      if(window.__wtSyncPaint) window.__wtSyncPaint(j||{running:false});
      if(!(j&&j.running)&&window.__wtSyncHide) window.__wtSyncHide();
    }
  }
}
