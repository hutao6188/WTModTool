/* WT 改模工具 · shared/api.js（B3b 底座，仅供新代码使用）
 *
 * 旧代码里有 window.api(url, opt)（含超时/中止/未就绪横幅/长接口进度守卫），
 * 这里**转调**它而不是重写，保证新模块与老页面行为一致；旧代码退出后再换成独立实现。
 * post(url, body) 的语义与旧全局 post 相同：JSON POST，返回解析后的 json。
 */

/** 读取页面上的旧全局 api（function 声明 → window.api） */
function legacyApi() {
  return typeof window.api === 'function' ? window.api : null;
}

/**
 * GET/POST 统一入口。
 * @param {string} url
 * @param {object} [opt] fetch 选项（与旧 api 相同）
 * @returns {Promise<any>} 解析后的 JSON
 */
export async function api(url, opt) {
  const fn = legacyApi();
  if (fn) return fn(url, opt);
  const r = await fetch(url, Object.assign({ cache: 'no-store' }, opt || {}));
  if (!r.ok) throw new Error('HTTP ' + r.status);
  return r.json();
}

/** JSON POST（与旧全局 post 等价） */
export function post(url, body) {
  return api(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body || {}),
  });
}

/** 下载一段文本/二进制（新代码用；旧代码没有统一封装） */
export async function getText(url) {
  const r = await fetch(url, { cache: 'no-store' });
  if (!r.ok) throw new Error('HTTP ' + r.status);
  return r.text();
}
