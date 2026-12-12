/* WT 改模工具 · shared/dom.js（B3b 底座，仅供新代码使用）
 *
 * 过渡期约定：旧代码仍用 index.html 外置的 legacy/*.js 里的全局 $ / $$ / esc / num / toast；
 * 这里只提供**同一套行为的模块化版本**给新页面/新模块用，不改任何旧调用点。
 * 页面里若已有同名全局（function 声明会挂到 window 上），这里优先转调，保证行为一致。
 */

/** 查询单个元素（与旧 $ 等价） */
export const $ = (sel) => document.querySelector(sel);

/** 查询全部元素，返回数组（与旧 $$ 等价） */
export const $$ = (sel) => [...document.querySelectorAll(sel)];

/** 异步回填用：节点不在时安全返回 false，不抛异常（旧 setHtml 的语义） */
export function setHtml(sel, html) {
  const el = typeof sel === 'string' ? $(sel) : sel;
  if (el) el.innerHTML = html;
  return !!el;
}

export function setText(sel, text) {
  const el = typeof sel === 'string' ? $(sel) : sel;
  if (el) el.textContent = text;
  return !!el;
}

/** HTML 转义（与旧 esc 逐字符一致） */
export function esc(s) {
  return String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
}

/** 数字展示：整数原样、浮点最多 4 位（与旧 num 一致） */
export function num(v) {
  if (v === null || v === undefined || v === '') return '';
  const n = Number(v);
  if (!isFinite(n)) return String(v);
  if (Number.isInteger(n)) return String(n);
  return String(parseFloat(n.toFixed(4)));
}

/** 提示条：优先转调页面里旧的全局 toast（签名 m, ms, isErr），没有时退化为 console */
export function toast(msg, ms = 3200, isErr = false) {
  if (typeof window.toast === 'function') {
    try { return window.toast(msg, ms, isErr); } catch (e) { /* 旧实现异常不阻塞新代码 */ }
  }
  if (isErr) console.error('[toast]', msg); else console.log('[toast]', msg);
}

/** 元素是否可见（新代码常用判断，旧代码没有独立函数） */
export function visible(el) {
  if (!el) return false;
  return !!(el.offsetWidth || el.offsetHeight || el.getClientRects().length);
}
