export /* ============================================================================
 * WT 改模工具 · 弹药编辑器片段（从 pages/ammo.js 拆出）（从 legacy/03-app-main.js 逐字符迁出）
 *
 * 形态：**经典脚本**（非 ES module）—— 见 ARCH-CONTRACT §8.1 / F1 接口合理化。
 * 加载位置：index.html 里 legacy/03 之后、已有 pages/* 之后
 *   <script src="/js/pages/ammo-editors.js?v=3.9.6.3.dev"></script>
 * 归属：本文件里的符号都是显式登记在 web/js/global-api.json 的「全局 API 面」；
 *       新增/删除符号必须同步改清单，否则 tools/check_web_surface.py 会 FAIL。
 * 维护：只做逐字符搬运，**不要在这里顺手重构**；回滚 python B4-migrate.py restore ammo-editors。
 * ========================================================================== */

/* 以下符号自 /js/pages/ammo.js 原样搬入（顺序与原文一致，便于 diff）。 */

function seekerDetailHtml(sd,path){
  if(!sd) return '';
  const groups=sd.groups||[];
  const all=groups.reduce((n,g)=>n+((g.fields||[]).length),0);
  if(!all) return '';
  const arrTxt=v=>Array.isArray(v)?'['+v.map(x=>num(x)).join(', ')+']':String(v==null?'':v);
  const ctrl=(f)=>{
    const id=esc(f.id), blk=esc(path||'');
    if(f.kind==='bool')
      return `<select data-sd="${id}" data-blk="${blk}" data-orig="${f.value?1:0}"><option value="1"${f.value?' selected':''}>开</option><option value="0"${!f.value?' selected':''}>关</option></select>`;
    if(f.kind==='enum'&&Array.isArray(f.options)&&f.options.length){
      const opts=f.options.map(o=>`<option value="${esc(o)}"${String(f.value)===String(o)?' selected':''}>${esc(o)}</option>`).join('');
      return `<select data-sd="${id}" data-blk="${blk}" data-orig="${esc(f.value)}">${opts}</select>`;
    }
    if(f.kind==='array')
      return `<input data-sd="${id}" data-blk="${blk}" value="${esc(arrTxt(f.value))}" data-orig="${esc(arrTxt(f.value))}" title="数组：用逗号分隔（如 [20, 40]）">`;
    if(f.kind==='str')
      return `<input data-sd="${id}" data-blk="${blk}" value="${esc(f.value==null?'':f.value)}" data-orig="${esc(f.value==null?'':f.value)}">`;
    return `<input data-sd="${id}" data-blk="${blk}" value="${num(f.value)}" data-orig="${num(f.value)}">`;
  };
  const fld=f=>`<div class="sd-f" data-key="${esc((f.key||'')+' '+(f.label||'')+' '+f.id)}"><label title="${esc(f.label||'')}（${esc(f.id)}）">${esc(f.label||f.key)}${f.unit?` <span class="hint">(${esc(f.unit)})</span>`:''}</label>${ctrl(f)}</div>`;
  const grp=g=>`<details class="fold sd-grp" open><summary><b>${esc(g.cn||g.id)}</b> <span class="hint">${esc(g.id)}</span> <span class="cnt">(<span class="sd-cnt">${(g.fields||[]).length}</span> 项)</span></summary><div class="kv">${(g.fields||[]).map(fld).join('')}</div></details>`;
  return `<details class="fold" open data-sd-root><summary>导引头/制导全量参数（按 guidance 块 · 共 ${all} 项）</summary>
    <div class="hint" style="margin:2px 0 6px">${esc(sd.guidanceLabel||'')}；只显示这枚弹实际存在的字段（顶层 + 各 seeker + autopilot + table）。布尔=开/关，枚举=下拉，数组用 [a, b]；改的是整份武器文件（同型号/孪生共享）。</div>
    <div class="row"><label>搜索参数</label><input class="sd-search" placeholder="按字段名/中文名过滤：fov / targetSignatureType / rangeBand / pid / launchAngleMax" style="width:360px"></div>
    ${groups.map(grp).join('')}</details>`;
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
