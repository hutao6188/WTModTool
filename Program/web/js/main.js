/* WT 改模工具 · 前端入口 main.js（B3b）
 *
 * 定位（过渡期）：
 *   - 页面逻辑仍然全部在经典脚本 legacy/01..05（顺序、全局作用域与重构前一致）；
 *   - 本文件是 **type="module"**（天然 defer），在 HTML 解析完、DOMContentLoaded 之前执行，
 *     只做「注册共享底座 + 标记版本」，**不接管、不改写**任何旧函数；
 *   - 共享底座挂在 window.__WTSHARED，新代码（B4 起的 pages/*、modules/*）从这里取，
 *     旧代码继续用全局函数，两边可以并存，直到逐页迁移完成。
 *
 * 版本串：与 wtlib.TOOL_VERSION 一致（3.9.1）。外置脚本引用统一带 ?v=，避免玩家拿到旧缓存。
 */
import { $, $$, setHtml, setText, esc, num, toast, visible } from '/js/shared/dom.js?v=3.9.1';
import { api, post, getText } from '/js/shared/api.js?v=3.9.1';
import { t, apply as applyI18n, lang, setLang } from '/js/shared/i18n.js?v=3.9.1';
import { readGlobal, valueOf, unit, kind, tab, units, filter, opt } from '/js/shared/state.js?v=3.9.1';
import { dirtyCount, hasDirty, installBlockedReason, refreshBadge } from '/js/shared/dirty.js?v=3.9.1';

const VERSION = '3.9.1';

/** 共享底座：新代码唯一入口（过渡期旧代码不读它） */
const shared = {
  version: VERSION,
  ready: false,
  dom: { $, $$, setHtml, setText, esc, num, toast, visible },
  api: { api, post, getText },
  i18n: { t, apply: applyI18n, lang, setLang },
  state: { readGlobal, valueOf, unit, kind, tab, units, filter, opt },
  dirty: { dirtyCount, hasDirty, installBlockedReason, refreshBadge },
};

try {
  window.__WTSHARED = shared;
} catch (e) { /* 极端情况下 window 不可写也不该拖垮页面 */ }

/** DOM 就绪后再标记 ready：此时 legacy 全部执行完，底座才对外承诺「可用」 */
function boot() {
  shared.ready = true;
  try {
    document.documentElement.dataset.wtshared = VERSION;
  } catch (e) { /* ignore */ }
  if (window.__WT_DEBUG_SHARED) console.log('[__WTSHARED] ready', VERSION);
}

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', boot, { once: true });
} else {
  boot();
}
