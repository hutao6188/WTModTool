/* WT 改模工具 · shared/damage-effects.js（fix334）
 *
 * DamageEffects「受击强制切断」可编辑组件 —— 装甲页（air.js）+ 3D 面板（mesh.js）共用。
 *
 * 只读来源（后端 /api/air、/api/mesh 的 armor.effects / forcedBy）→ 这里渲染成可编辑表格：
 *   本部件规则：阈值 damage / 切断 cut / 跨部件目标值 可改；可删除整条规则、删除某个目标键；
 *   其它部件强制切本部件（forcedBy）：来源规则的阈值 / 目标值 可改，可删除该目标键；
 *   快捷按钮（立即 POST /api/save，进「待改动」，仍需点右上角「保存并安装到游戏」）：
 *     · 关闭本部件强制切断：本部件 cut→0、本部件目标→0、其它部件指向本部件→0（不动 hp / 视觉 / 阈值）
 *     · 阈值×2 / ×3 / ×5：本部件规则 + 指向本部件的规则里 damage ×factor（无阈值规则不动）
 * 输入值的收集在 legacy/06-collect.js（data-de / data-de-f / data-de-t）；删除/快捷按钮在这里。
 * 数据属性：
 *   data-de="<part>|<mode>|<index>"   规则定位（index 与 /api/air 里 effects[mode] 下标一致）
 *   data-de-f="damage|cut"            改阈值 / 切断
 *   data-de-t="<目标键>"              改跨部件目标值（留空 = 删除该目标键）
 *   data-de-act="silence|raise" + data-de-part / data-de-factor   快捷（立即写）
 *   data-de-del="<part>|<mode>|<index>"                          删整条规则
 *   data-de-delt="<part>|<mode>|<index>|<目标键>"                删单个目标键
 */
import { esc, toast } from '/js/shared/dom.js';
import { post } from '/js/shared/api.js';
import { valueOf } from '/js/shared/state.js';

const T = (k, v) => (window.I18N && window.I18N.t ? window.I18N.t(k, v) : k);

export function deFmtNum(v){
  const n = Number(v);
  return isFinite(n) ? String(Math.round(n * 1000) / 1000) : String(v == null ? '' : v);
}

function deInput(base, field, value, orig, title, width){
  return `<input data-de="${esc(base)}" data-de-f="${field}" value="${esc(value)}" data-orig="${esc(orig)}"` +
    ` title="${esc(title)}" style="width:${width}px">`;
}

function deTargetInput(base, key, value, orig){
  return `<input data-de="${esc(base)}" data-de-t="${esc(key)}" value="${esc(value)}" data-orig="${esc(orig)}"` +
    ` title="${esc(T('ui.text.11139'))}" style="width:58px">`;
}

function deRuleRow(part, mode, idx, r){
  const base = `${part}|${mode}|${idx}`;
  const tg = Object.entries(r.targets || {});
  const tgtHtml = tg.length ? tg.map(([k, v]) => {
    const ov = deFmtNum(v);
    return `<span style="display:inline-flex;align-items:center;gap:3px;margin-right:var(--sp-3);flex-wrap:wrap">` +
      `${deTargetInput(base, k, ov, ov)}<span class="mono" style="white-space:nowrap;overflow-wrap:normal;word-break:normal;flex:0 0 auto">${esc(k)}</span>` +
      `<button type="button" class="sm ghost" data-de-delt="${esc(base)}|${esc(k)}" title="${esc(T('ui.text.11136'))}" style="padding:0 var(--sp-2)">×</button></span>`;
  }).join('') : '<span class="hint">—</span>';
  const oth = Object.entries(r.others || {}).map(([k, v]) => `${k}=${typeof v === 'number' ? deFmtNum(v) : String(v)}`).join(' ') || '—';
  const dmg = r.damage == null ? '' : deFmtNum(r.damage);
  const cut = r.cut == null ? '' : deFmtNum(r.cut);
  return `<tr>
    <td>${esc(mode)}</td>
    <td>${deInput(base, 'damage', dmg, dmg, T('ui.text.11138'), 74)}${r.damageType ? ` <span class="hint">${esc(String(r.damageType))}</span>` : ''}</td>
    <td>${deInput(base, 'cut', cut, cut, T('ui.text.11139'), 56)}</td>
    <td>${tgtHtml}</td>
    <td class="hint">${esc(oth)}</td>
    <td><button type="button" class="sm ghost" data-de-del="${esc(base)}" title="${esc(T('ui.text.11134'))}">✕</button></td>
  </tr>`;
}

function deIncomingRow(name, fb){
  const base = `${fb.part}|${fb.mode}|${fb.index}`;
  const dm = fb.damage == null ? '' : deFmtNum(fb.damage);
  const ov = deFmtNum(fb.value);
  return `<tr>
    <td class="mono">${esc(fb.part)}</td>
    <td>${esc(fb.mode)}</td>
    <td>${deInput(base, 'damage', dm, dm, T('ui.text.11138'), 74)}${fb.damageType ? ` <span class="hint">${esc(String(fb.damageType))}</span>` : ''}</td>
    <td>${deTargetInput(base, name, ov, ov)} <span class="mono" style="white-space:nowrap;overflow-wrap:normal;word-break:normal;flex:0 0 auto">${esc(name)}</span>
      <button type="button" class="sm ghost" data-de-delt="${esc(base)}|${esc(name)}" title="${esc(T('ui.text.11136'))}" style="padding:0 var(--sp-2)">×</button></td>
  </tr>`;
}

function deOpsHtml(name){
  const btn = (act, factor, label, cls) => `<button type="button" class="sm ${cls}" data-de-act="${act}"` +
    (factor ? ` data-de-factor="${factor}"` : '') + ` data-de-part="${esc(name)}" title="${esc(T('ui.text.11142'))}">${esc(label)}</button>`;
  return `<div class="de-ops" style="display:flex;flex-wrap:wrap;gap:var(--sp-3);align-items:center;margin:5px 0 var(--sp-2)">
    <span class="hint">${esc(T('ui.text.11129'))}</span>
    ${btn('silence', 0, T('ui.text.11130'), '')}
    ${[2, 3, 5].map(f => btn('raise', f, T('ui.text.11132', { t1: f }), 'ghost')).join('')}
  </div>`;
}

/** 一个部件的「受击强制切断」可编辑块（name=部件名；fx=effects；forcedBy=反向来源）。 */
export function deFxEditorHtml(name, cn, fx, forcedBy){
  fx = fx || {}; forcedBy = forcedBy || [];
  const selfRows = [];
  ['onHit', 'onKill'].forEach(md => (fx[md] || []).forEach((r, i) => selfRows.push(deRuleRow(name, md, i, r))));
  const selfTbl = selfRows.length
    ? `<table><thead><tr><th>${esc(T('ui.text.11117'))}</th><th>${esc(T('ui.text.11118'))}</th><th>${esc(T('ui.text.11119'))}</th>` +
      `<th>${esc(T('ui.text.11120'))}</th><th>${esc(T('ui.text.11121'))}</th><th></th></tr></thead><tbody>${selfRows.join('')}</tbody></table>`
    : `<div class="hint">${esc(T('ui.text.11124'))}</div>`;
  const inRows = forcedBy.map(fb => deIncomingRow(name, fb)).join('');
  const inTbl = inRows
    ? `<div class="hint u-my-3-1">${esc(T('ui.text.11116'))}</div><table><thead><tr>` +
      `<th>${esc(T('ui.text.11127'))}</th><th>${esc(T('ui.text.11117'))}</th><th>${esc(T('ui.text.11118'))}</th>` +
      `<th>${esc(T('ui.text.11120'))}</th></tr></thead><tbody>${inRows}</tbody></table>`
    : '';
  return `<div class="de-fx" data-de-fx="${esc(name)}" style="margin:var(--sp-3) 0 var(--sp-5);padding:var(--sp-3) var(--sp-4);border:1px solid var(--line);border-radius:8px">
    <div><b>${esc(cn || name)}</b> <span class="mono">${esc(name)}</span></div>
    <div class="hint" style="margin-top:3px">${esc(T('ui.text.11128'))}</div>
    ${deOpsHtml(name)}
    <div style="margin-top:var(--sp-2)"><span class="tag">${esc(T('ui.text.11115'))}</span></div>
    ${selfTbl}${inTbl}</div>`;
}

async function askOk(msg){
  try{
    if (typeof window.uiConfirm === 'function') return !!(await window.uiConfirm(msg));
  }catch(e){ /* fallthrough */ }
  try{ return window.confirm(msg); }catch(e){ return false; }
}

let _onDone = null;
let _bound = false;

/** 页面渲染后调用一次：注册当前页的「改完重画」回调；全局点击委托只装一次。 */
export function bindDamageEffects(onDone){
  if (typeof onDone === 'function') _onDone = onDone;
  if (_bound) return;
  _bound = true;
  document.addEventListener('click', deClick);
}

async function deClick(ev){
  const tgt = ev.target;
  if (!tgt || !tgt.closest) return;
  const btn = tgt.closest('[data-de-act],[data-de-del],[data-de-delt]');
  if (!btn) return;
  ev.preventDefault();
  ev.stopPropagation();
  const unit = valueOf('curUnit', '');
  if (!unit) return;
  let ch = null;
  try{
    if (btn.dataset.deAct === 'silence'){
      ch = { kind: 'damage_effect', unit, part: btn.dataset.dePart, op: 'silence' };
    } else if (btn.dataset.deAct === 'raise'){
      ch = { kind: 'damage_effect', unit, part: btn.dataset.dePart, op: 'raise', factor: Number(btn.dataset.deFactor || 3) };
    } else if (btn.dataset.deDel){
      const p = String(btn.dataset.deDel).split('|');
      if (p.length < 3) return;
      const msg = T('ui.text.11135', { t1: p[0], t2: p[1], t3: Number(p[2]) + 1 });
      if (!(await askOk(msg))) return;
      ch = { kind: 'damage_effect', unit, part: p[0], mode: p[1], index: Number(p[2]), op: 'delete' };
    } else if (btn.dataset.deDelt){
      const p = String(btn.dataset.deDelt).split('|');
      if (p.length < 4) return;
      const msg = T('ui.text.11140', { t1: p[3] });
      if (!(await askOk(msg))) return;
      ch = { kind: 'damage_effect', unit, part: p[0], mode: p[1], index: Number(p[2]), op: 'delete_target', target: p[3] };
    }
  }catch(e){
    toast(T('ui.text.11137', { t1: String((e && e.message) || e) }), 9000, true);
    return;
  }
  if (!ch) return;
  const old = btn.disabled;
  btn.disabled = true;
  try{
    const r = await post('/api/save', { changes: [ch] });
    const rr = (r && r.results && r.results[0]) || {};
    if (!r || r.ok === false || rr.ok === false){
      toast(T('ui.text.11137', { t1: String(rr.error || (r && r.error) || '') }), 9000, true);
      btn.disabled = old;
      return;
    }
    if (ch.op === 'silence'){
      toast(T('ui.text.11131', { t1: ch.part, t2: rr.cutZeroed || 0, t3: rr.ownTargetsZeroed || 0, t4: rr.incomingZeroed || 0 }), 9000);
    } else if (ch.op === 'raise'){
      toast(T('ui.text.11133', { t1: ch.part, t2: rr.factor || ch.factor, t3: rr.raised || 0, t4: rr.unconditional || 0 }), 9000);
    } else {
      toast(T('ui.text.11141'), 6000);
    }
    try{
      // 与服务端 pending 计数保持一致：appliedChanges 是 legacy 顶层 let → 只能经全局词法环境加
      // eslint-disable-next-line no-eval
      (0, eval)('if (typeof addApplied === "function") addApplied(1);');
    }catch(e){ /* 忽略：仅影响角标数字 */ }
    try{ if (_onDone) await _onDone(); }catch(e){ /* 页面自己重画失败由页面处理 */ }
  }catch(e){
    toast(T('ui.text.11137', { t1: String((e && e.message) || e) }), 9000, true);
  }
  btn.disabled = old;
}
