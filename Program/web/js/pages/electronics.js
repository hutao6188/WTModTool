/* ============================================================================
 * WT 改模工具 · 电子模块页（勾选子模块 + 设备块注入 + APS）（从 legacy/03-app-main.js 逐字符迁出）
 *
 * 形态：**经典脚本**（非 ES module）—— 见 ARCH-CONTRACT §8.1 / F1 接口合理化。
 * 加载位置：index.html 里 legacy/03 之后、已有 pages/* 之后
 *   <script src="/js/pages/electronics.js?v=3.9.1"></script>
 * 归属：本文件里的符号都是显式登记在 web/js/global-api.json 的「全局 API 面」；
 *       新增/删除符号必须同步改清单，否则 tools/check_web_surface.py 会 FAIL。
 * 维护：只做逐字符搬运，**不要在这里顺手重构**；回滚 python B4-migrate.py restore electronics。
 * ========================================================================== */

/* 以下符号自 legacy/03-app-main.js 原样搬入（顺序与原文一致，便于 diff）。 */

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

/* ===== 自 /js/pages/radar.js 迁入（F2：消除页面间直接引用）===== */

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

/* ===== 自 /js/pages/radar.js 迁入（F2：消除页面间直接引用）===== */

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

/* ===== 自 /js/pages/radar.js 迁入（F2：消除页面间直接引用）===== */

/* ============================================================================
 * WT 改模工具 · 雷达 / 航电参数面板（从 legacy/03-app-main.js 逐字符迁出）
 *
 * 形态：**经典脚本**（非 ES module）—— 见 ARCH-CONTRACT §8.1 / F1 接口合理化。
 * 加载位置：index.html 里 legacy/03 之后、已有 pages/* 之后
 *   <script src="/js/pages/radar.js?v=3.9.1"></script>
 * 归属：本文件里的符号都是显式登记在 web/js/global-api.json 的「全局 API 面」；
 *       新增/删除符号必须同步改清单，否则 tools/check_web_surface.py 会 FAIL。
 * 维护：只做逐字符搬运，**不要在这里顺手重构**；回滚 python B4-migrate.py restore radar。
 * ========================================================================== */

/* 以下符号自 legacy/03-app-main.js 原样搬入（顺序与原文一致，便于 diff）。 */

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
