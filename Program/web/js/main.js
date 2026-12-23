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
import '/js/pages/economy.js?v=3.9.14';
import { $, $$, setHtml, setText, esc, num, toast, visible } from '/js/shared/dom.js?v=3.9.14';
import { api, post, getText } from '/js/shared/api.js?v=3.9.14';
import { t, apply as applyI18n, lang, setLang } from '/js/shared/i18n.js?v=3.9.14';
import { readGlobal, valueOf, unit, kind, tab, units, filter, opt } from '/js/shared/state.js?v=3.9.14';
import { dirtyCount, hasDirty, installBlockedReason, refreshBadge } from '/js/shared/dirty.js?v=3.9.14';
import { deFxEditorHtml, bindDamageEffects } from '/js/shared/damage-effects.js?v=3.9.14';
import '/js/shared/install-progress.js?v=3.9.14';
import '/js/shared/glossary.js?v=3.9.14';

/* ==== ESM pages（由 B4-esm.py 生成；顺序 = 旧 <script> 顺序）==== */
import '/js/pages/ammo.js?v=3.9.14';
import '/js/pages/ammo-catalog.js?v=3.9.14';
import '/js/pages/ammo-editors.js?v=3.9.14';
import '/js/pages/ammo-dialogs.js?v=3.9.14';
import '/js/pages/ammo-create.js?v=3.9.14';
import '/js/pages/armor.js?v=3.9.14';
import '/js/pages/air.js?v=3.9.14';
import '/js/pages/air-hardpoints.js?v=3.9.14';
import '/js/pages/air-dialogs.js?v=3.9.14';
import '/js/pages/air-engine.js?v=3.9.14';
import '/js/pages/mesh.js?v=3.9.14';
import '/js/pages/ship.js?v=3.9.14';
import '/js/pages/power.js?v=3.9.14';
import '/js/pages/smoke.js?v=3.9.14';
import '/js/pages/electronics.js?v=3.9.14';
import '/js/pages/electronics-radar.js?v=3.9.14';
import '/js/pages/weight.js?v=3.9.14';
import '/js/pages/overview.js?v=3.9.14';
import '/js/pages/settings.js?v=3.9.14';
import '/js/pages/backup.js?v=3.9.14';
import '/js/pages/changelog.js?v=3.9.14';
import '/js/pages/tech.js?v=3.9.14';
import '/js/pages/compare-data.js?v=3.9.14';
import '/js/pages/compare-charts.js?v=3.9.14';
import '/js/pages/compare-3d.js?v=3.9.14';
import '/js/pages/compare-hover.js?v=3.9.14';
import '/js/pages/compare-picker.js?v=3.9.14';
/* ==== ESM pages end ==== */

const VERSION = '3.9.14';

/** 共享底座：新代码唯一入口（过渡期旧代码不读它） */
const shared = {
  version: VERSION,
  ready: false,
  dom: { $, $$, setHtml, setText, esc, num, toast, visible },
  api: { api, post, getText },
  i18n: { t, apply: applyI18n, lang, setLang },
  state: { readGlobal, valueOf, unit, kind, tab, units, filter, opt },
  dirty: { dirtyCount, hasDirty, installBlockedReason, refreshBadge },
  damageEffects: { deFxEditorHtml, bindDamageEffects },   // fix334：DamageEffects 受击强制切断可编辑组件
};

/* ready-gate（task-18 C1）：页面已改成 ES module（defer 求值），legacy/03 的启动 IIFE 必须等这里
 * 全部 import 完成后再跑，否则 renderAmmoCatalog()/openUnit() 等页面函数还不存在。
 * 经典脚本不能顶层 await，所以 03 里用的是 `await window.__WTSHARED.whenReady`（在 async IIFE 内）。 */
let readyResolve = null;
const readyPromise = new Promise(function (res) { readyResolve = res; });
shared.whenReady = readyPromise;

try {
  window.__WTSHARED = shared;
} catch (e) { /* 极端情况下 window 不可写也不该拖垮页面 */ }

/** DOM 就绪后再标记 ready：此时 legacy 全部执行完，底座才对外承诺「可用」 */
function boot() {
  shared.ready = true;
  try { if (readyResolve) readyResolve(VERSION); } catch (e) { /* ignore */ }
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
