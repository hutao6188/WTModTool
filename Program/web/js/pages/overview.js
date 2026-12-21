export /* ============================================================================
 * WT 改模工具 · 总览页（从 legacy/03-app-main.js 逐字符迁出）
 *
 * 形态：**经典脚本**（非 ES module）—— 见 ARCH-CONTRACT §8.1 / F1 接口合理化。
 * 加载位置：index.html 里 legacy/03 之后、已有 pages/* 之后
 *   <script src="/js/pages/overview.js?v=3.9.9"></script>
 * 归属：本文件里的符号都是显式登记在 web/js/global-api.json 的「全局 API 面」；
 *       新增/删除符号必须同步改清单，否则 tools/check_web_surface.py 会 FAIL。
 * 维护：只做逐字符搬运，**不要在这里顺手重构**；回滚 python B4-migrate.py restore overview。
 * ========================================================================== */

/* 以下符号自 legacy/03-app-main.js 原样搬入（顺序与原文一致，便于 diff）。 */

/* ===== 数据总览：只读参考，把装甲/弹药/动力/传动/炮镜等列成一张详细总表 */
function renderOverview(){
  const d=A, tr=d.transmission||{}, en=d.engine||{}, tu=d.turret||{}, opt=d.optics||{};
  const parts=d.parts||[], br=d.br||{};
  const info=`<div class="kv">
    <div><label>名称</label><div class="mono">${esc(d.name)}</div></div>
    <div><label>ID / 类型</label><div class="mono">${esc(d.unit)} · ${esc(d.kind)}</div></div>
    <div><label>模型</label><div class="mono">${esc(d.model||'—')}</div></div>
    ${br&&br.found?`<div><label>权重 BR</label><div class="mono">${num(br.battleRating)}</div></div>`:''}
    <div><label>${(window.I18N?I18N.t('ui.text.11032'):'服役年份')}</label><div class="mono">${d.year!=null?(window.I18N?I18N.t('ui.text.11030',{t1:d.year}):('服役 '+d.year+' 年')):(window.I18N?I18N.t('ui.text.11031'):'无服役年份（历史权重不参与）')}</div></div>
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
  // 资源：三张 UI 图 + 资料卡文字（显示当前值；改图/改文字 → 右上「改图 / 改文字…」弹窗 fix299）
  (async()=>{
    try{
      const a=await api('/api/assets/'+encodeURIComponent(d.unit));
      if(!a) return;
      const L=(k,dd)=>window.I18N?I18N.t('ui.text.'+k):dd;
      const im=a.images||{}, tx=a.text||{};
      const av=im.avif||{}, ic=im.ico||{}, dx=im.ddsx||{};
      const srcTxt=x=>x&&x.found?((x.source||'')+' · '+(x.bytes||0)+'B'+(x.width?(' · '+x.width+'×'+x.height):'')):L(11034,'未找到');
      const card=document.createElement('div'); card.className='card';
      card.innerHTML=`<h3>${L(11033,'资源')} <span class="sub">${esc(d.unit)}</span>
          <button type="button" class="sm primary" style="float:right" data-ov-edit onclick="unitCardDialog('${esc(d.unit)}')" title="${esc(L(11089,'改资料卡图 / 载具小图标 / HUD 图标 / 资料卡文字（event / exclusiveText）'))}">${esc(L(11088,'改图 / 改文字…'))}</button></h3>
        <div class="hint">${esc(L(11056,'资料卡图（资料卡 / 科技树卡片大图）'))} <span class="mono">ui/${esc((a&&a.imageDir)||'tanks')}/${esc(d.unit)}.avif</span> · 512×256 AVIF <span class="tag ok">${esc(L(11094,'★ 改图主目标'))}</span></div>
        <div>${av.found?`<img data-ov-avif src="data:image/avif;base64,${av.b64}" style="max-width:100%;max-height:220px;border-radius:6px">`:`<span class="hint">${L(11034,'未找到')}</span>`}</div>
        <div class="hint">${esc(srcTxt(av))}</div>
        <div style="display:flex;gap:18px;flex-wrap:wrap;margin-top:var(--sp-4)">
          <div><div class="hint">${esc(L(11058,'载具小图标（资料卡/编组/列表小图标，不是资料卡大图）'))}</div><div class="hint" data-ov-ddsx>${esc(L(11035,'DDSx')+'：'+(dx.found?((dx.source||'')+' · '+(dx.bytes||0)+'B'+(dx.width?(' · '+dx.width+'×'+dx.height):'')):L(11034,'未找到')))}</div></div>
          <div><div class="hint">${esc(L(11060,'HUD / 击杀图标（40×40 SVG）'))}</div><div style="width:40px;height:40px" data-ov-ico>${ic.found?(ic.svg||''):`<span class="hint">${L(11034,'未找到')}</span>`}</div></div>
        </div>
        <div class="hint" style="margin-top:var(--sp-4)">event: <span data-ov-event>${esc(tx.event?(tx.event+(tx.eventName?('（'+tx.eventName+'）'):'')):L(11037,'未设置'))}</span> · exclusiveText: <span data-ov-ex>${esc(tx.exclusiveText||L(11037,'未设置'))}</span></div>`;
      const box=document.getElementById('tabbox'); if(box) box.appendChild(card);
    }catch(e){}
  })();
}


/* ===== fix299：资料卡图 / 文字弹窗 =====
 * 第一栏固定 = 资料卡图（资料卡 / 科技树卡片大图）ui/tanks/<unit>.avif 512×256 AVIF；
 * 另两栏明确区分：载具小图标 ui/units/<unit>.ddsx（不是大图）、HUD/击杀图标 ui/gameuiskin/<unit>_ico.svg。
 * 图片写 loose（unit_ui_image 立即生效，不用保存并安装）；活动载具 event 走 wpcost+lang（需保存并安装）；
 * 独占 exclusiveText 写 Mod/vehicles.json（重启游戏生效）。
 * 本文件只用 overview 既有全局（$ / esc / api / I18N / window）；POST 用 fetch，不新增跨文件符号。 */
export function unitCardDialog(initUnit){
  const dlg=$('#dlg'), mask=$('#mask');
  const T=(k,dd,pm)=>{
    if(window.I18N){ try{ return I18N.t('ui.text.'+k, pm||{}); }catch(e){} }
    return String(dd).replace(/\{t(\d+)\}/g,(m,n)=>(pm&&pm['t'+n]!=null)?String(pm['t'+n]):m);
  };
  const E=(k,dd,pm)=>esc(T(k,dd,pm));
  const st={a:null, msg:'', ok:true, cur:String(initUnit||''), busy:false, dir:'tanks'};
  const SLOTS=[
    {slot:'avif', key:'avif', t:()=>T(11056,'资料卡图（资料卡 / 科技树卡片大图）'), p:u=>'ui/'+(st.dir||'tanks')+'/'+u+'.avif',
     h:()=>T(11057,'512×256 AVIF（透明底，2:1）— 游戏里资料卡 / 科技树卡片上显示的那张大图；改图主目标'), ac:'.avif,image/avif', main:true},
    {slot:'ddsx', key:'ddsx', t:()=>T(11058,'载具小图标（资料卡/编组/列表小图标，不是资料卡大图）'), p:u=>'ui/units/'+u+'.ddsx',
     h:()=>T(11059,'WT DDSX（DXT5）：高 68，宽 64–128（常用 76×68，按原图宽高）— 不是资料卡大图'), ac:'.ddsx'},
    {slot:'svg', key:'ico', t:()=>T(11060,'HUD / 击杀图标（40×40 SVG）'), p:u=>'ui/gameuiskin/'+u+'_ico.svg',
     h:()=>T(11061,'40×40 纯矢量 SVG（viewBox≈40×40）— HUD / 击杀信息 / 计分板小图标'), ac:'.svg,image/svg+xml'},
  ];
  const img=(a,k)=>(a&&a.images&&a.images[k])||{};
  async function refresh(){
    st.a=await api('/api/assets/'+encodeURIComponent(st.cur));
    st.dir=(st.a&&st.a.imageDir)||'tanks';
  }
  async function saveChange(ch){
    const r=await fetch('/api/save',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({changes:[ch]})});
    let j={}; try{ j=await r.json(); }catch(e){}
    if(!r.ok) throw new Error((j&&j.error)||('HTTP '+r.status));
    const row=(j.results||[])[0]||{};
    if(j.ok===false||row.ok===false) throw new Error(row.error||(j.error||T(11070,'写入失败：{t1}',{t1:'?'})));
    return row;
  }
  function syncCard(a){
    try{
      const q=s=>document.querySelector(s);
      const av=(a&&a.images&&a.images.avif)||{};
      const im=q('#tabbox [data-ov-avif]');
      if(im&&av.found) im.src='data:image/avif;base64,'+av.b64;
      const ic=(a&&a.images&&a.images.ico)||{};
      const icBox=q('#tabbox [data-ov-ico]');
      if(icBox) icBox.innerHTML=(ic.found&&ic.svg)?ic.svg:('<span class="hint">'+esc(T(11034,'未找到'))+'</span>');
      const dx=q('#tabbox [data-ov-ddsx]');
      if(dx){ const d=(a&&a.images&&a.images.ddsx)||{};
        dx.textContent=T(11035,'DDSx')+'：'+(d.found?((d.source||'')+' · '+(d.bytes||0)+'B'+(d.width?(' · '+d.width+'×'+d.height):'')):T(11034,'未找到')); }
      const tx=(a&&a.text)||{};
      const et=q('#tabbox [data-ov-event]');
      if(et) et.textContent=tx.event?(tx.event+(tx.eventName?('（'+tx.eventName+'）'):'')):T(11037,'未设置');
      const ex=q('#tabbox [data-ov-ex]');
      if(ex) ex.textContent=tx.exclusiveText||T(11037,'未设置');
    }catch(e){}
  }
  function slotHtml(sd){
    const a=st.a||{}, im=img(a, sd.key), found=!!im.found;
    let prev='';
    if(sd.slot==='avif' && im.b64) prev=`<img src="data:image/avif;base64,${im.b64}" style="max-width:240px;max-height:120px;border-radius:6px;background:#111">`;
    else if(sd.slot==='svg' && im.svg) prev=`<div style="width:40px;height:40px">${im.svg}</div>`;
    else if(sd.slot==='ddsx') prev=`<div class="hint">${esc(im.note||T(11036,'暂不支持预览'))}${im.width?('（'+im.width+'×'+im.height+'）'):''}</div>`;
    const state=found?((im.source||'')+' · '+(im.bytes||0)+'B'+(im.width?(' · '+im.width+'×'+im.height):'')):T(11034,'未找到');
    return `<div class="card" style="margin:var(--sp-3) 0;padding:var(--sp-4) var(--sp-5)">
      <h3 style="font-size:13px;margin:0 0 var(--sp-2)">${esc(sd.t())}${sd.main?' <span class="tag ok" title="'+E(11094,'★ 改图主目标')+'">'+E(11094,'★ 改图主目标')+'</span>':''}</h3>
      <div class="hint"><span class="mono">${esc(sd.p(st.cur))}</span></div>
      <div class="hint" style="margin:var(--sp-1) 0">${esc(sd.h())}</div>
      <div style="display:flex;gap:var(--sp-6);align-items:center;flex-wrap:wrap;margin:var(--sp-2) 0">${prev}<div class="hint">${esc(state)}</div></div>
      <div style="display:flex;gap:var(--sp-3);flex-wrap:wrap;align-items:center;margin:var(--sp-2) 0">
        <input type="file" data-file="${sd.slot}" accept="${sd.ac}" style="max-width:200px">
        <button type="button" class="sm primary" data-upload="${sd.slot}">${E(11062,'上传并替换')}</button>
        <span class="hint">${E(11063,'从模板车复制')}</span><input data-from="${sd.slot}" placeholder="${E(11064,'模板 unit（如 cn_ztz_99a）')}" style="width:150px">
        <button type="button" class="sm" data-copy="${sd.slot}">${E(11065,'复制模板')}</button>
        <button type="button" class="sm ghost" data-remove="${sd.slot}" title="${E(11067,'删除 client/ui 下的 loose 覆盖，恢复容器默认图')}">${E(11066,'撤销 loose')}</button>
      </div></div>`;
  }
  function render(){
    const a=st.a||{}, tx=a.text||{}, mod=tx.modEntry||null;
    const evIn=tx.eventName||tx.event||'';
    const exIn=tx.exclusiveText||'';
    dlg.innerHTML=`<h3>${E(11088,'改图 / 改文字…')} <span class="sub">${esc(st.cur)}</span></h3>
      <div class="alert info" style="margin:var(--sp-2) 0">${E(11092,'三张图都写 client/ui/ 下的 loose 覆盖（文件名严格 = unit id，立即生效，不用「保存并安装」）；AVIF 只收现成文件：请先用 PS/Krita 导出 512×256 PNG → avifenc / Pillow / 在线工具转 AVIF 再上传（工具不内置编码）。')}</div>
      <div class="row" style="margin:var(--sp-2) 0"><label>${E(11090,'unit id（默认当前车；可手填 Mod/新载具 id）')}</label>
        <input id="uc_unit" value="${esc(st.cur)}" style="width:230px"><button type="button" class="sm" id="uc_load">${E(11091,'加载')}</button></div>
      ${SLOTS.map(slotHtml).join('')}
      <div class="card" style="margin:var(--sp-3) 0;padding:var(--sp-4) var(--sp-5)">
        <h3 style="font-size:13px;margin:0 0 var(--sp-2)">${E(11074,'资料卡文字')}</h3>
        <div class="hint">${E(11075,'独占优先于活动：有 exclusiveText 就显示独占；否则显示「活动载具：<事件名>」（wpcost event + lang event/<id>）')}</div>
        <div class="hint">${E(11076,'当前 event')}：<span class="mono">${esc(tx.event?(tx.event+(tx.eventName?('（'+tx.eventName+'）'):'')):T(11037,'未设置'))}</span></div>
        <div class="hint">${E(11077,'当前 exclusiveText')}：<span class="mono">${esc(tx.exclusiveText||T(11037,'未设置'))}</span>${mod?(' · '+esc(mod.file||'')):''}</div>
        <div style="display:flex;gap:var(--sp-3);flex-wrap:wrap;align-items:center;margin:var(--sp-2) 0"><label>${E(11078,'活动载具文字（显示为「活动载具：<文字>」；留空=清除 event）')}</label>
          <input id="uc_ev" value="${esc(evIn)}" placeholder="${E(11078,'活动载具文字（显示为「活动载具：<文字>」；留空=清除 event）')}" style="width:230px">
          <button type="button" class="sm primary" id="uc_ev_set">${E(11079,'写入 event')}</button><button type="button" class="sm" id="uc_ev_clr">${E(11080,'清除 event')}</button></div>
        <div style="display:flex;gap:var(--sp-3);flex-wrap:wrap;align-items:center;margin:var(--sp-2) 0"><label>${E(11081,'独占载具文字（Mod vehicles.json 的 exclusiveText；留空=清除）')}</label>
          <input id="uc_ex" value="${esc(exIn)}" placeholder="${E(11081,'独占载具文字（Mod vehicles.json 的 exclusiveText；留空=清除）')}" style="width:260px">
          <button type="button" class="sm primary" id="uc_ex_set">${E(11082,'写入 exclusiveText')}</button><button type="button" class="sm" id="uc_ex_clr">${E(11083,'清除 exclusiveText')}</button></div>
        <div class="hint">${esc((a.notes||[]).join('；'))}</div>
        <div class="hint">${E(11084,'已写入活动载具 event（需点右上角「保存并安装」才落盘）')}；${E(11086,'已写入独占载具 exclusiveText（重启游戏后生效）')}</div>
      </div>
      <div class="hint" id="uc_msg" style="margin:var(--sp-3) 0;color:${st.ok?'var(--acc)':'var(--err,#e55)'};min-height:1.2em">${esc(st.msg||'')}</div>
      <div class="foot"><button type="button" class="ghost" id="uc_close">${E(11093,'关闭')}</button></div>`;
    dlg.classList.add('open'); dlg.classList.add('wide'); mask.classList.add('open');
    const msg=(t,ok)=>{ st.msg=String(t||''); st.ok=ok!==false; const el=$('#uc_msg'); if(el){ el.textContent=st.msg; el.style.color=st.ok?'var(--acc)':'var(--err,#e55)'; } };
    const run=async(fn,okText)=>{
      if(st.busy) return;
      st.busy=true;
      try{ const r=await fn(); await refresh(); syncCard(st.a); render(); msg(typeof okText==='function'?okText(r):okText, true); }
      catch(e){ msg(T(11070,'写入失败：{t1}',{t1:(e&&e.message)||e}), false); }
      finally{ st.busy=false; }
    };
    const close=()=>{ dlg.classList.remove('open'); dlg.classList.remove('wide'); mask.classList.remove('open'); };
    $('#uc_close').onclick=close;
    $('#uc_load').onclick=async()=>{
      const v=($('#uc_unit').value||'').trim();
      if(!v) return;
      st.cur=v; st.msg='';
      try{ await refresh(); syncCard(st.a); render(); }catch(e){ msg(T(11070,'写入失败：{t1}',{t1:(e&&e.message)||e}), false); }
    };
    SLOTS.forEach(sd=>{
      const s=sd.slot;
      $(`#dlg [data-upload="${s}"]`).onclick=async()=>{
        const inp=$(`#dlg [data-file="${s}"]`);
        const f=inp&&inp.files&&inp.files[0];
        if(!f){ msg(T(11068,'请先选择文件'), false); return; }
        await run(async()=>{
          let b64;
          try{
            const buf=new Uint8Array(await f.arrayBuffer());
            let bin=''; for(let i=0;i<buf.length;i+=0x8000) bin+=String.fromCharCode.apply(null, buf.subarray(i,i+0x8000));
            b64=btoa(bin);
          }catch(e){ throw new Error(T(11069,'文件读取失败：{t1}',{t1:(e&&e.message)||e})); }
          return await saveChange({kind:'unit_ui_image', unit:st.cur, slot:s, dataB64:b64, filename:f.name||''});
        }, r=>T(11071,'已上传 {t1} 覆盖 {t2}',{t1:r.label||s, t2:r.path||''}));
      };
      $(`#dlg [data-copy="${s}"]`).onclick=async()=>{
        const tpl=($(`#dlg [data-from="${s}"]`).value||'').trim();
        if(!tpl){ msg(T(11064,'模板 unit（如 cn_ztz_99a）'), false); return; }
        await run(()=>saveChange({kind:'unit_ui_image', unit:st.cur, slot:s, from:tpl}),
                  r=>T(11072,'已从模板 {t1} 复制 {t2}',{t1:tpl, t2:r.path||''}));
      };
      $(`#dlg [data-remove="${s}"]`).onclick=async()=>{
        await run(()=>saveChange({kind:'unit_ui_image', unit:st.cur, slot:s, remove:true}),
                  r=>r&&r.removed?T(11073,'已撤销 {t1} 的 loose 覆盖',{t1:r.path||s}):T(11073,'已撤销 {t1} 的 loose 覆盖',{t1:r.path||s}));
      };
    });
    $('#uc_ev_set').onclick=async()=>{
      const v=($('#uc_ev').value||'').trim();
      await run(()=>saveChange(v?{kind:'unit_card_text', unit:st.cur, eventName:v}:{kind:'unit_card_text', unit:st.cur, clearEvent:true}),
                ()=>T(11084,'已写入活动载具 event（需点右上角「保存并安装」才落盘）'));
    };
    $('#uc_ev_clr').onclick=async()=>{
      await run(()=>saveChange({kind:'unit_card_text', unit:st.cur, clearEvent:true}),
                ()=>T(11085,'已清除活动载具 event（需点右上角「保存并安装」）'));
    };
    $('#uc_ex_set').onclick=async()=>{
      const v=($('#uc_ex').value||'').trim();
      await run(()=>saveChange(v?{kind:'unit_card_text', unit:st.cur, exclusiveText:v}:{kind:'unit_card_text', unit:st.cur, clearExclusive:true}),
                ()=>T(11086,'已写入独占载具 exclusiveText（重启游戏后生效）'));
    };
    $('#uc_ex_clr').onclick=async()=>{
      await run(()=>saveChange({kind:'unit_card_text', unit:st.cur, clearExclusive:true}),
                ()=>T(11087,'已清除独占载具 exclusiveText（重启游戏后生效）'));
    };
  }
  refresh().then(()=>render()).catch(e=>{
    dlg.innerHTML=`<h3>${E(11088,'改图 / 改文字…')}</h3><div class="hint">${esc(String((e&&e.message)||e))}</div><div class="foot"><button type="button" class="ghost" id="uc_close">${E(11093,'关闭')}</button></div>`;
    dlg.classList.add('open'); mask.classList.add('open');
    const b=$('#uc_close'); if(b) b.onclick=()=>{ dlg.classList.remove('open'); mask.classList.remove('open'); };
  });
}


/* ===== 过渡期：window 别名（inline onclick / legacy 经典脚本按全局名调用）===== */
window.renderOverview = renderOverview;
window.unitCardDialog = unitCardDialog;
window.unitCardDialog = unitCardDialog;
