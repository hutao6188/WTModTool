export /* ============================================================================
 * WT 改模工具 · 弹药编辑器片段（从 pages/ammo.js 拆出）（从 legacy/03-app-main.js 逐字符迁出）
 *
 * 形态：**经典脚本**（非 ES module）—— 见 ARCH-CONTRACT §8.1 / F1 接口合理化。
 * 加载位置：index.html 里 legacy/03 之后、已有 pages/* 之后
 *   <script src="/js/pages/ammo-editors.js?v=3.9.9"></script>
 * 归属：本文件里的符号都是显式登记在 web/js/global-api.json 的「全局 API 面」；
 *       新增/删除符号必须同步改清单，否则 tools/check_web_surface.py 会 FAIL。
 * 维护：只做逐字符搬运，**不要在这里顺手重构**；回滚 python B4-migrate.py restore ammo-editors。
 * ========================================================================== */

/* 以下符号自 /js/pages/ammo.js 原样搬入（顺序与原文一致，便于 diff）。 */

function seekerDetailHtml(sd,path){
  if(!sd) return '';
  const groups=sd.groups||[];
  const all=groups.reduce((n,g)=>n+((g.fields||[]).length),0);
  const aero=sd.aero||{};
  const aSimple=aero.simple||[], aDetail=aero.detail||[];
  if(!all && !aDetail.length) return '';
  const arrTxt=v=>Array.isArray(v)?'['+v.map(x=>num(x)).join(', ')+']':String(v==null?'':v);
  const ctrl=(f)=>{
    const id=esc(f.id), blk=esc(path||'');
    const dt=f.desc?` title="${esc(f.desc)}"`:'';
    if(f.kind==='bool')
      return `<select data-sd="${id}" data-blk="${blk}" data-orig="${f.value?1:0}"${dt}><option value="1"${f.value?' selected':''}>开</option><option value="0"${!f.value?' selected':''}>关</option></select>`;
    if(f.kind==='enum'&&Array.isArray(f.options)&&f.options.length){
      const opts=f.options.map(o=>`<option value="${esc(o)}"${String(f.value)===String(o)?' selected':''}>${esc(o)}</option>`).join('');
      return `<select data-sd="${id}" data-blk="${blk}" data-orig="${esc(f.value)}"${dt}>${opts}</select>`;
    }
    if(f.kind==='array')
      return `<input data-sd="${id}" data-blk="${blk}" value="${esc(arrTxt(f.value))}" data-orig="${esc(arrTxt(f.value))}" title="${esc(f.desc||'数组：用逗号分隔（如 [20, 40]）')}">`;
    if(f.kind==='str')
      return `<input data-sd="${id}" data-blk="${blk}" value="${esc(f.value==null?'':f.value)}" data-orig="${esc(f.value==null?'':f.value)}"${dt}>`;
    return `<input data-sd="${id}" data-blk="${blk}" value="${num(f.value)}" data-orig="${num(f.value)}"${dt}>`;
  };
  // fix299：字段带 desc → 标签/输入框 title 里带中文说明 + 行内 ? 标记（悬停看）
  const fld=f=>{
    const d=f.desc||'';
    const tip=d?((f.label||f.key||'')+'：'+d):(f.label||'');
    return `<div class="sd-f" data-key="${esc((f.key||'')+' '+(f.label||'')+' '+(d||'')+' '+f.id)}"><label title="${esc(tip+'（'+f.id+'）')}">${esc(f.label||f.key)}${f.unit?` <span class="hint">(${esc(f.unit)})</span>`:''}${d?` <span class="hint sd-q" title="${esc(d)}">?</span>`:''}</label>${ctrl(f)}</div>`;
  };
  const grp=g=>`<details class="fold sd-grp" open><summary><b>${esc(g.cn||g.id)}</b> <span class="hint">${esc(g.id)}</span> <span class="cnt">(<span class="sd-cnt">${(g.fields||[]).length}</span> 项)</span></summary><div class="kv">${(g.fields||[]).map(fld).join('')}</div></details>`;
  // fix299：导弹气动（rocket 块）简易 ● 详细 两档（纯显示切换；字段走 data-sd="rocket.*"，同一保存通道）
  const aeroMissing=(aero.simpleMissing&&aero.simpleMissing.length)
    ? `<div class="hint" style="margin:var(--sp-1) 0">本弹 rocket 块未写这些简易档字段（不显示/不可改）：<span class="mono">${esc(aero.simpleMissing.join(' / '))}</span></div>`:'';
  const aeroHtml=aDetail.length?`<div data-aero-wrap data-aero-mode="simple" style="margin:var(--sp-3) 0">
    <div class="row" style="align-items:center;gap:var(--sp-3);flex-wrap:wrap"><b>导弹气动</b> <span class="hint">rocket 块（与上面的链路/导引头 guidance 分开）</span>
      <button type="button" class="sm primary" data-aero-tab="simple" aria-pressed="true" onclick="aeroModeSet(this.closest('[data-aero-wrap]'),'simple')" title="简易：常用气动字段（基础阻力/升力/舵面等）">简易</button>
      <button type="button" class="sm" data-aero-tab="detail" aria-pressed="false" onclick="aeroModeSet(this.closest('[data-aero-wrap]'),'detail')" title="详细：全部气动字段（含 CyMachMult 马赫-升力曲线点等）">详细</button>
      <span class="hint">默认「简易」只列常用项；切「详细」看全部气动字段；两档都能改并保存（共 ${aDetail.length} 项气动字段）</span></div>
    <div class="hint" style="margin:var(--sp-1) 0 var(--sp-3)">气动说明来自社区逆向（部分公式/数值有误差，以包内 blk 为准）：dragCx 基础阻力、CxK 阻力修正、CyK/CyMaxAoA 升力与可用迎角、wingAreaMult 翼面积倍率、finsAoa*/finsLatAccel 舵面、distFromCmToStab 力臂等；改的是整份武器文件（同型号/孪生共享），改完点「保存并安装」生效。</div>
    ${aeroMissing}
    <details class="fold sd-grp" open data-aero-simple><summary><b>气动 · 简易</b> <span class="hint">rocket</span> <span class="cnt">(<span class="sd-cnt">${aSimple.length}</span> 项)</span></summary><div class="kv">${aSimple.map(fld).join('')}</div></details>
    <details class="fold sd-grp" style="display:none" data-aero-detail><summary><b>气动 · 详细（全部）</b> <span class="hint">rocket</span> <span class="cnt">(<span class="sd-cnt">${aDetail.length}</span> 项)</span></summary><div class="kv">${aDetail.map(fld).join('')}</div></details>
  </div>`:'';
  // 折叠「字段说明」（只列本弹实际存在且有中文说明的字段）
  const legend=[]; const seen={};
  [].concat(...groups.map(g=>g.fields||[]), aDetail).forEach(f=>{
    if(!f.desc || seen[f.id]) return; seen[f.id]=1;
    legend.push(`<div class="sd-lg"><b>${esc(f.label||f.key)}</b> <span class="hint mono">${esc(f.id)}</span>：${esc(f.desc)}</div>`);
  });
  const legendHtml=legend.length?`<details class="fold" data-sd-legend><summary>字段说明（社区逆向参考 · 以包内 blk 为准）</summary>
    <div class="hint" style="margin:var(--sp-1) 0 var(--sp-3)">${esc(sd.descNote||'')}</div>${legend.join('')}</details>`:'';
  // fix354：调参向导（参考《战争雷霆导弹逻辑》docx）——按效果找字段 + 定位跳转
  const tune=(sd.tune&&Array.isArray(sd.tune.groups))?sd.tune.groups:[];
  const tuneHtml=tune.length?`<details class="fold sd-tune" data-sd-tune><summary><b>调参向导</b> <span class="hint">按效果找字段 · 参考《战争雷霆导弹逻辑》 · 点「定位」跳到字段（改完记得保存并安装）</span></summary>
    <div class="hint" style="margin:var(--sp-1) 0 var(--sp-3)">${esc((sd.tune&&sd.tune.note)||'')}</div>
    ${tune.map(g=>`<div style="margin:var(--sp-4) 0 var(--sp-1)"><b>${esc(g.cn||'')}</b> <span class="hint">${esc(g.desc||'')}</span></div>
      <table style="width:100%;font-size:12px;border-collapse:collapse"><thead><tr><th style="text-align:left">字段</th><th style="text-align:left">参考值（R-77-1 / AIM-120 / 红外）</th><th style="text-align:left">建议 / 备注</th><th></th></tr></thead><tbody>
      ${(g.items||[]).map(it=>`<tr><td style="padding:var(--sp-1) var(--sp-2)"><b>${esc(it[1]||it[0])}</b><br><code style="opacity:.8">${esc(it[0])}</code></td><td style="padding:var(--sp-1) var(--sp-2)">${esc(it[2]||'')}</td><td style="padding:var(--sp-1) var(--sp-2)">${esc(it[3]||'')}</td><td><button type="button" class="sm ghost" data-sd-jump="${esc(it[0])}">定位</button></td></tr>`).join('')}
      </tbody></table>`).join('')}
  </details>`:'';
  if(typeof document!=='undefined' && !document.__sdTuneJump){
    document.__sdTuneJump=true;
    document.addEventListener('click',ev=>{
      const b=(ev.target&&ev.target.closest)?ev.target.closest('[data-sd-jump]'):null;
      if(!b) return;
      const id=b.getAttribute('data-sd-jump')||'';
      const root=b.closest('[data-sd-root]')||document;
      let el=null;
      try{
        el=root.querySelector('[data-sd="'+id+'"]')||root.querySelector('[data-sd="rocket.'+id+'"]');
        if(!el){
          const all=root.querySelectorAll('[data-sd]');
          for(const x of all){ const v=x.getAttribute('data-sd')||''; if(v===id||v.endsWith('.'+id)){ el=x; break; } }
        }
      }catch(_e){}
      if(!el) return;
      const det=el.closest('details'); if(det) det.open=true;
      try{ el.scrollIntoView({block:'center'}); }catch(_e){}
      try{ el.focus(); }catch(_e){}
      try{ el.style.outline='2px solid var(--acc)'; setTimeout(()=>{ el.style.outline=''; },1600); }catch(_e){}
    });
  }
  return `<details class="fold" open data-sd-root><summary>导引头/制导/气动全量参数（guidance 共 ${all} 项${aDetail.length?(' + rocket 气动 '+aDetail.length+' 项（简易/详细）'):''}）</summary>
    <div class="hint" style="margin:var(--sp-1) 0 var(--sp-3)">${esc(sd.guidanceLabel||'')}；只显示这枚弹实际存在的字段（guidance：顶层 + 各 seeker + autopilot + table；气动：rocket 块，简易/详细两档）。布尔=开/关，枚举=下拉，数组用 [a, b]；改的是整份武器文件（同型号/孪生共享）。悬停字段名/输入框，或点 <span class="hint sd-q">?</span> 看中文说明。</div>
    ${sd.descNote?`<div class="hint" style="margin:var(--sp-1) 0 var(--sp-3)">${esc(sd.descNote)}</div>`:''}
    <div class="row"><label>搜索参数</label><input class="sd-search" placeholder="按字段名/中文名过滤：fov / targetSignatureType / rangeBand / CxK / finsLatAccel / pid" style="width:420px"></div>
    ${tuneHtml}
    ${groups.map(grp).join('')}
    ${aeroHtml}
    ${legendHtml}</details>`;
}

export function aeroModeSet(w,mode){
  /* fix299：导弹气动「简易 ● 详细」两档切换（纯前端显示切换，不改任何值/不提交） */
  if(!w) return;
  const m=(mode==='detail')?'detail':'simple';
  w.dataset.aeroMode=m;
  const sp=w.querySelector('[data-aero-simple]'), dt=w.querySelector('[data-aero-detail]');
  if(sp) sp.style.display=(m==='simple')?'':'none';
  if(dt) dt.style.display=(m==='detail')?'':'none';
  w.querySelectorAll('[data-aero-tab]').forEach(b=>{
    const on=b.dataset.aeroTab===m;
    b.classList.toggle('primary',on);
    b.setAttribute('aria-pressed',on?'true':'false');
  });
}

export function seekerFieldsHtml(seeker,path){
  if(!seeker || !Object.keys(seeker).length) return '';
  const fld=(k,label,unit,desc)=> seeker[k]!==undefined && seeker[k]!==null
    ?`<div><label title="${esc(desc||tipKey(k,label))}">${esc(cnLabel(label))}${unit?` <span class="hint">(${unit})</span>`:''}</label>
       <input data-sk="${k}" data-blk="${esc(path||'')}" value="${num(seeker[k])}" data-orig="${num(seeker[k])}" title="${esc(desc||tipKey(k,label))}"></div>`:'';
  const html=SEEKER_FLDS.map(f=>fld(f[0],f[1],f[2],f[3])).join('');
  if(!html) return '';
  return `<details class="fold" open><summary>导引头参数（可调）</summary><div class="kv">${html}</div></details>`;
}

export /* 新格式导弹（62 份，如 PL-15/霹雳-15 全系）：动力段在 propulsion0/1 的 impulse0{time,force,massLost}，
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
    <div class="hint" style="margin:var(--sp-1) 0 var(--sp-3)">这份导弹把动力段放在 <code>${esc(ps.map(p=>p.stage).join(' / '))}</code> 的
      <code>impulse0</code> 块里（<code>time</code> / <code>force</code> / <code>massLost</code>），顶层没有
      <code>timeFire</code>/<code>force</code>：<b>该格式目前不支持在界面写入动力段</b>（顶层改了对它无效）。
      需要改这种弹的动力段请把弹药 id 反馈给作者。</div>
    <div class="kv">${rows}</div></details>`;
}


/* ===== 过渡期：window 别名（inline onclick / legacy 经典脚本按全局名调用）===== */
window.seekerDetailHtml = seekerDetailHtml;
window.aeroModeSet = aeroModeSet;
window.seekerFieldsHtml = seekerFieldsHtml;
window.propulsionHtml = propulsionHtml;
