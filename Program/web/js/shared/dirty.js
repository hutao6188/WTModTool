/* WT 改模工具 · shared/dirty.js（B3b 底座，仅供新代码使用）
 *
 * 「已改 N 项」计数与保存按钮禁用原因都在 legacy/03-app-main.js：
 *   dirtyCount()            → 本次改动项数
 *   installDisabledReason() → 不能安装的原因（空串=可以装）
 *   updateDirtyBadge()      → 刷新顶栏徽标
 * 它们都是 function 声明 → 挂在 window 上，这里直接转调（旧代码不动）。
 */

/** 当前改动项数（旧全局 dirtyCount()；缺失时 0） */
export function dirtyCount() {
  try {
    if (typeof window.dirtyCount === 'function') return window.dirtyCount() | 0;
  } catch (e) { /* ignore */ }
  return 0;
}

/** 有改动吗 */
export function hasDirty() { return dirtyCount() > 0; }

/** 不能安装的原因（空串表示可以安装） */
export function installBlockedReason() {
  try {
    if (typeof window.installDisabledReason === 'function') return window.installDisabledReason() || '';
  } catch (e) { /* ignore */ }
  return '';
}

/** 刷新顶栏「已改 N 项」徽标（旧全局 updateDirtyBadge()） */
export function refreshBadge() {
  try {
    if (typeof window.updateDirtyBadge === 'function') return window.updateDirtyBadge();
  } catch (e) { /* ignore */ }
}
