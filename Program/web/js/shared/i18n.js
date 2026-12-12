/* WT 改模工具 · shared/i18n.js（B3b 底座，仅供新代码使用）
 *
 * 六语字典由 /i18n/data-*.js + i18n.js 提供，页面全局是 window.I18N
 * （{ lang, t, apply, setLang, dname, mountSwitcher }）。
 * 这里只做**薄代理**：新代码统一 import { t, apply }，等旧代码退出后把实现搬进来。
 */

/** 当前语言代码（zh / zh-TW / en / ja / ru / ko） */
export function lang() {
  try { return (window.I18N && window.I18N.lang) || 'zh'; } catch (e) { return 'zh'; }
}

/**
 * 取译文。缺 I18N 或键不存在时原样返回 key（与旧 t 的降级行为一致）。
 * @param {string} key 形如 'ui.text.12345' 的键
 * @param {object} [params] {t1,t2,…} 占位符参数
 */
export function t(key, params) {
  try {
    if (window.I18N && typeof window.I18N.t === 'function') return window.I18N.t(key, params);
  } catch (e) { /* 字典未就绪时降级 */ }
  return key;
}

/** 重渲染后把译文应用回 DOM（ARCH §8：渲染出口统一调用） */
export function apply(root) {
  try {
    if (window.I18N && typeof window.I18N.apply === 'function') {
      return window.I18N.apply(root || document.body);
    }
  } catch (e) { /* ignore */ }
}

/** 切换语言（新代码用；旧代码有自己的语言切换控件） */
export function setLang(code) {
  try {
    if (window.I18N && typeof window.I18N.setLang === 'function') return window.I18N.setLang(code);
  } catch (e) { /* ignore */ }
}
