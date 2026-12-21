import { renderAirPower } from '/js/pages/air.js';

export /* ============================================================================
 * WT 改模工具 · 飞机发动机/质量高级参数（从 pages/air.js 拆出）（从 legacy/03-app-main.js 逐字符迁出）
 *
 * 形态：**经典脚本**（非 ES module）—— 见 ARCH-CONTRACT §8.1 / F1 接口合理化。
 * 加载位置：index.html 里 legacy/03 之后、已有 pages/* 之后
 *   <script src="/js/pages/air-engine.js?v=3.9.9"></script>
 * 归属：本文件里的符号都是显式登记在 web/js/global-api.json 的「全局 API 面」；
 *       新增/删除符号必须同步改清单，否则 tools/check_web_surface.py 会 FAIL。
 * 维护：只做逐字符搬运，**不要在这里顺手重构**；回滚 python B4-migrate.py restore air-engine。
 * ========================================================================== */

/* 以下符号自 /js/pages/air.js 原样搬入（顺序与原文一致，便于 diff）。 */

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
    <button class="sm ghost" onclick="airAutoTune()" title="输入目标功率（和可选推力），自动按比例缩放功率曲线/推力，并把转限、过热时间、散热、起落架限速等保护量拉到上限，逐项标注">按功率自动匹配联动</button>
    <button type="button" class="sm ghost" data-glossary-open="power">${esc(I18N.t('ui.text.11177'))}</button></h3>
    <div id="at_out"></div>
    <div class="hint">飞机没有被坦克那种 <code>VehiclePhys/engine</code>：发动机参数在 FM 的
      <code>Engine0 / Engine1</code>（功率 Power、转速 RPM、静态推力 ThrustMax0），质量在 <code>Mass</code>。
      改「空重 / 满油 / 起飞重量」会直接影响能否起飞与机动；推重比 / 功重比见上方联动参考。</div>
    ${engRows}
    ${massRows?`<details class="fold" open><summary>质量 Mass</summary><div class="kv">${massRows}</div></details>`:''}
    ${airEngineAdvHtml(d)}</div>`;
}

export /* 按后端返回的引擎槽渲染（Engine0/Engine1…；只有 EngineType0 的机型就一条）+ 油量/油耗/空重一组 */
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
  return `<details class="fold"><summary>${esc(I18N.t('ui.text.11207'))} · 发动机 / 质量：推力网格 · 油量 · 油耗 · 空重</summary>
    <div class="hint" style="margin:var(--sp-2) 0;color:var(--warn)">⚠ ${esc(I18N.t('ui.text.11205'))}</div>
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
    <div style="margin-top:var(--sp-4)"><button class="sm primary" id="ae_apply" onclick="applyAirEngineAdv()"
      title="把本组「非空且已改动」的参数写入服务端内存（不装机、不写盘）；生成一条 air_engine 改动，之后点顶栏「保存并安装到游戏」才落地">
      应用本组到内存</button> <span class="hint" id="ae_state"></span></div>
  </details>`;
}

export /* 读一个 data-ae-* 输入框：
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

export /* 收集本组改动（只返回非空且已改动的项）。bad 列表给「应用本组到内存」按钮用：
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

export /* 提交本组到服务端内存（POST /api/save，无 install）→ 一条 air_engine change */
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

export /* 刷新「当前 …」提示 + placeholder（提交成功后用，不重渲染、不冲掉别处未提交的输入） */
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

export /* 边输入边校验（非法标红 + 状态行提示）；合法值由 bindAirPerf 的 recalc 同步到推重比参考 */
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

export /* 建议 1：按推重比自动匹配联动（与 air_tw change 对应）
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
    <div style="margin-top:var(--sp-5)"><h4 style="margin:0 0 var(--sp-3)">联动预览</h4><div id="atw_prev" class="hint">填目标推重比后点「预览」看逐项改动</div></div>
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

export /* 按目标功率自动匹配联动数据（功率曲线/推力按比例缩放；保护类上限拉满），结果逐项标注 */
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
    <div id="at_res" style="max-height:34vh;overflow:auto;margin-top:var(--sp-4)"></div>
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


/* ===== 过渡期：window 别名（inline onclick / legacy 经典脚本按全局名调用）===== */
window.airEngineHtml = airEngineHtml;
window.airEngineAdvHtml = airEngineAdvHtml;
window._aeRead = _aeRead;
window.airEngineAdvCollect = airEngineAdvCollect;
window.applyAirEngineAdv = applyAirEngineAdv;
window.airEngineAdvHints = airEngineAdvHints;
window.bindAirEngineAdv = bindAirEngineAdv;
window.airAutoTw = airAutoTw;
window.airAutoTune = airAutoTune;
