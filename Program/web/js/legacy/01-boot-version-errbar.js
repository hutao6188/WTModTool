
window.__WTV='v3.9.10';
/* 把 JS 报错直接显示在页面上（排查用，不影响正常使用） */
(function(){
  function show(msg){
    try{
      var d=document.getElementById('wt_errbar');
      if(!d){ d=document.createElement('div'); d.id='wt_errbar';
        d.style.cssText='position:fixed;left:0;right:0;bottom:0;z-index:99999;background:#7a1d1d;color:var(--viz-white);font:12px/1.5 monospace;padding:6px 10px;max-height:30vh;overflow:auto;white-space:pre-wrap;opacity:.96';
        document.body.appendChild(d); }
      d.textContent=(d.textContent?d.textContent+'\n':'')+msg;
    }catch(_){}
  }
  window.addEventListener('error', function(e){
    show('JS错误: '+(e.message||'')+ (e.filename?('  @'+String(e.filename).split('/').pop()+':'+e.lineno):''));
  });
  window.addEventListener('unhandledrejection', function(e){
    show('未处理异常: '+(e.reason&&(e.reason.message||e.reason)||''));
  });
})();
