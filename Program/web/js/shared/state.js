/* WT 改模工具 · shared/state.js（B3b 底座，仅供新代码使用）
 *
 * 当前页面状态在 legacy/03-app-main.js 里是**顶层 let**（A / tab / curKind / UNITS …），
 * 顶层 let/const 不会挂到 window 上（这在浏览器里是共享的全局词法环境，但不是 window 属性）。
 * 新模块要读它们，只能用「间接 eval」在全局作用域里按名字取，并容错。
 *
 * 只读：本模块不修改任何旧状态；等 B4 逐页迁移时再改成显式的 state 容器。
 */

/**
 * 在全局作用域里按名字读一个变量（能读到经典脚本顶层 let/const，读不到则 undefined）。
 * 间接 eval 的作用域是全局，所以能命中全局词法环境；用 try 包住避免 TDZ 抛异常。
 */
export function readGlobal(name) {
  try {
    // eslint-disable-next-line no-eval
    return (0, eval)('(typeof ' + name + ' !== "undefined" ? ' + name + ' : undefined)');
  } catch (e) {
    return undefined;
  }
}

/** 同上，但要求调用方给了确定存在的名字（找不到时返回 fallback） */
export function valueOf(name, fallback = null) {
  const v = readGlobal(name);
  return v === undefined ? fallback : v;
}

/** 当前打开的载具对象（全局 A；未打开时为 null） */
export function unit() { return valueOf('A'); }

/** 当前载具 kind：tank / air / ship（全局 curKind） */
export function kind() { return valueOf('curKind'); }

/** 当前页签 id：armor / ammo / power / mesh …（全局 tab） */
export function tab() { return valueOf('tab', 'armor'); }

/** 载具索引（全局 UNITS，只读使用） */
export function units() { return valueOf('UNITS', []); }

/** FILTER / OPT 等界面偏好（只读快照） */
export function filter() { return valueOf('FILTER', {}); }
export function opt() { return valueOf('OPT', {}); }
