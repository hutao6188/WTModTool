import { radarSimpleHtml, bindRadarSimple } from '/js/pages/electronics.js';

export /* ============================================================================
 * WT 改模工具 · 电子模块页 · 雷达/航电面板（从 legacy/03-app-main.js 逐字符迁出）
 *
 * 形态：**经典脚本**（非 ES module）—— 见 ARCH-CONTRACT §8.1 / F1 接口合理化。
 * 加载位置：index.html 里 legacy/03 之后、已有 pages/* 之后
 *   <script src="/js/pages/electronics-radar.js?v=3.9.9"></script>
 * 归属：本文件里的符号都是显式登记在 web/js/global-api.json 的「全局 API 面」；
 *       新增/删除符号必须同步改清单，否则 tools/check_web_surface.py 会 FAIL。
 * 维护：只做逐字符搬运，**不要在这里顺手重构**；回滚 python B4-migrate.py restore electronics-radar。
 * ========================================================================== */

/* 以下符号自 /js/pages/electronics.js 原样搬入（顺序与原文一致，便于 diff）。 */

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
    if(!fields.length) return `<div class="hint" style="margin:var(--sp-2) 0">该 kit（<code>${esc(kit.stem)}</code>）没有本工具可编辑的标量参数。</div>`;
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
    return `<div class="hint" style="margin:var(--sp-2) 0">改的是<b>全局 kit 文件</b> <code>${esc(kit.stem)}.blk</code>（影响所有用该 kit 的载具）。逐项可改，缺字段的 kit 不显示对应输入框。</div>
      ${rows}
      <div style="margin:var(--sp-2) 0"><button class="sm primary" data-cmapply="${key}" data-cmk="${esc(kit.stem)}">写入 ${esc(key==='ecm'?'ECM':'IRCM')} kit 参数</button></div>`;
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
        <div class="hint" style="margin:var(--sp-3) 0 var(--sp-4)">RWR＝雷达告警接收机：被敌方雷达照射时提示你。下面四项决定「听多远、同时报几个、能听哪些频段、能不能判断已被锁定」。</div>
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
      <div class="hint" style="grid-column:1/-1;margin:-var(--sp-1) 0 var(--sp-2) 30px">${esc(I18N.t('ui.text.10918'))}</div>
      ${radarFieldsHtml}
      ${eotRow}
      ${cmItems}
    </div>
  </div>`;
}

export /* ===== 自 /js/pages/radar.js 迁入（F2：消除页面间直接引用）===== */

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
    <div class="alert warn" style="margin:var(--sp-3) 0 var(--sp-4)">${esc(I18N.t('ui.text.9967',{t1:relBlk}))}</div>
    <div class="alert info" style="margin:0 0 var(--sp-4)">${esc(I18N.t('ui.text.9968',{t1:(radar.categoryCn||radar.category||'—'),t2:groups.size,t3:known,t4:dl}))}</div>
    <div style="display:flex;gap:var(--sp-5);align-items:center;flex-wrap:wrap;margin:var(--sp-1) 0 var(--sp-4)">
      <input type="search" data-avrf-search placeholder="${esc(I18N.t('ui.text.9969'))}" autocomplete="off" style="max-width:340px;flex:1 1 220px">
      <label class="hint" style="display:flex;gap:var(--sp-2);align-items:center"><input type="checkbox" data-avrf-onlydl> ${esc(I18N.t('ui.text.9971'))}（${dl}）</label>
      <span class="hint" data-avrf-count>${fs.length} / ${fs.length}</span>
    </div>
    <div class="kv" data-avrf-list>
      ${gkeys.map(g=>`<div class="rf-grp" data-avrf-grp="${esc(g)}" style="grid-column:1/-1;margin:var(--sp-4) 0 var(--sp-1);font-weight:600;color:var(--acc);border-bottom:1px solid var(--line,#2a3550)">${esc(grpLabel(groups.get(g)[0]))} <span class="hint">${groups.get(g).length}</span></div>
        ${groups.get(g).map(item).join('')}`).join('')}
      <div class="hint" data-avrf-empty style="display:none;grid-column:1/-1">${esc(I18N.t('ui.text.9972'))}</div>
    </div>
    <div style="margin:var(--sp-4) 0 var(--sp-1)"><button type="button" class="sm primary" data-avrf-apply="1">${esc(I18N.t('ui.text.9973'))}</button>
      <span class="hint" style="margin-left:var(--sp-3)">${esc(I18N.t('ui.text.9974'))}</span></div>
  </details>`;
}

export /* ===== 自 /js/legacy/03-app-main.js 迁入（F2：消除页面间直接引用）===== */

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

export /* 切换雷达型号后，重取数据只替换这一块面板（不整页重建，避免勾选/滚动丢失） */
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


/* ===== 过渡期：window 别名（inline onclick / legacy 经典脚本按全局名调用）===== */
window.avionicsHtml = avionicsHtml;
window.radarFieldsPanelHtml = radarFieldsPanelHtml;
window.bindRadarFieldsPanel = bindRadarFieldsPanel;
window.refreshRadarFieldsPanel = refreshRadarFieldsPanel;
