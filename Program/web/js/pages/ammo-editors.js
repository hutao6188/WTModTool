export /* ============================================================================
 * WT 改模工具 · 弹药编辑器片段（从 pages/ammo.js 拆出）（从 legacy/03-app-main.js 逐字符迁出）
 *
 * 形态：**经典脚本**（非 ES module）—— 见 ARCH-CONTRACT §8.1 / F1 接口合理化。
 * 加载位置：index.html 里 legacy/03 之后、已有 pages/* 之后
 *   <script src="/js/pages/ammo-editors.js?v=3.9.6.2.dev"></script>
 * 归属：本文件里的符号都是显式登记在 web/js/global-api.json 的「全局 API 面」；
 *       新增/删除符号必须同步改清单，否则 tools/check_web_surface.py 会 FAIL。
 * 维护：只做逐字符搬运，**不要在这里顺手重构**；回滚 python B4-migrate.py restore ammo-editors。
 * ========================================================================== */

/* 以下符号自 /js/pages/ammo.js 原样搬入（顺序与原文一致，便于 diff）。 */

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

export function seekerFieldsHtml(seeker,path){
  if(!seeker || !Object.keys(seeker).length) return '';
  const fld=(k,label,unit)=> seeker[k]!==undefined && seeker[k]!==null
    ?`<div><label title="${esc(tipKey(k,label))}">${esc(cnLabel(label))}${unit?` <span class="hint">(${unit})</span>`:''}</label>
       <input data-sk="${k}" data-blk="${esc(path||'')}" value="${num(seeker[k])}" data-orig="${num(seeker[k])}" title="${esc(tipKey(k,label))}"></div>`:'';
  const html=SEEKER_FLDS.map(f=>fld(f[0],f[1],f[2])).join('');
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
    <div class="hint" style="margin:2px 0 6px">这份导弹把动力段放在 <code>${esc(ps.map(p=>p.stage).join(' / '))}</code> 的
      <code>impulse0</code> 块里（<code>time</code> / <code>force</code> / <code>massLost</code>），顶层没有
      <code>timeFire</code>/<code>force</code>：<b>该格式目前不支持在界面写入动力段</b>（顶层改了对它无效）。
      需要改这种弹的动力段请把弹药 id 反馈给作者。</div>
    <div class="kv">${rows}</div></details>`;
}


/* ===== 过渡期：window 别名（inline onclick / legacy 经典脚本按全局名调用）===== */
window.seekerDetailHtml = seekerDetailHtml;
window.seekerFieldsHtml = seekerFieldsHtml;
window.propulsionHtml = propulsionHtml;
