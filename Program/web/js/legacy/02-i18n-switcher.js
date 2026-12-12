
addEventListener('DOMContentLoaded',function(){
  try{
    var b=document.getElementById('btnTheme');
    if(window.I18N && b && b.parentElement) I18N.mountSwitcher(b.parentElement);
  }catch(e){}
});
