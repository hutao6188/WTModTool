/*!
 * WT 改模工具 i18n 框架（阶段 1：运行时 DOM 翻译，不改 index.html 源码）
 * ---------------------------------------------------------------------
 * 设计目标：
 *   1. 中文模式与现在**逐字一致**（zh 模式不替换任何 DOM 文本，源码本来就是中文）；
 *   2. 日文缺失时回退中文（ja[key] 为空 → 用 zh[key]）；
 *   3. 静态文本/属性（标题、placeholder、aria-label、data-notice…）由 DOM 层自动翻译，
 *      不需要改动 index.html 的 12000 行；
 *   4. 动态渲染（renderXxx 里 innerHTML 生成的内容）由 MutationObserver 增量翻译；
 *   5. 动态拼接的消息（toast('已挂载 '+x+' → '+y)）阶段 2 再用 t('key',{..}) 改写；
 *      阶段 1 里这类整句在 DOM 中不存在静态映射，会保持中文（属已知边界）。
 *
 * 加载顺序（阶段 2 接线时）：
 *   <script src="/i18n/data-zh.js"></script>   ← window.__I18N_DATA.zh = {...}
 *   <script src="/i18n/data-ja.js"></script>   ← window.__I18N_DATA.ja = {...}
 *   <script src="/i18n/i18n.js"></script>      ← 本文件（同步，无网络依赖）
 *   ...原来的内联主脚本...
 * 语言检测优先级：?lang=ja → localStorage.wt_lang → navigator.language 以 ja 开头 → zh
 * 切换语言：I18N.setLang('ja') 会写 localStorage 并 location.reload()（本地刷新，保证 zh 能还原）。
 */
(function (global) {
  'use strict';
  var DATA = global.__I18N_DATA || { zh: {}, ja: {} };
  var SUPPORTED = ['zh', 'ja'];
  var ATTRS = ['title', 'placeholder', 'aria-label', 'alt', 'value',
               'data-tip', 'data-title', 'data-hint', 'data-label', 'data-tooltip', 'data-notice'];
  var HAN = /[\u4e00-\u9fff]/;
  var SKIP_TAGS = { SCRIPT: 1, STYLE: 1, NOSCRIPT: 1, TEXTAREA: 0 };

  function detect() {
    try {
      var q = new URLSearchParams(global.location.search).get('lang');
      if (q && SUPPORTED.indexOf(q) >= 0) return q;
      var s = global.localStorage.getItem('wt_lang');
      if (s && SUPPORTED.indexOf(s) >= 0) return s;
      var nav = (global.navigator.language || '').toLowerCase();
      if (nav.indexOf('ja') === 0) return 'ja';
    } catch (e) { }
    return 'zh';
  }

  var lang = detect();
  /* 日文字形：<html lang> + class="ja"。CSS 用 html.ja body 覆盖 font-family（日文字体前置）；
     中文模式保持原来 lang="zh-CN"、无 ja class → 字体与未接入前完全一致。 */
  try {
    document.documentElement.lang = (lang === 'ja') ? 'ja' : 'zh-CN';
    document.documentElement.classList.toggle('ja', lang === 'ja');
  } catch (e) { }
  var zh = DATA.zh || {}, ja = DATA.ja || {};

  /* zh(原文) → ja(译文) 的反查表：DOM 层翻译用（源码里没有 key，只有中文原文） */
  var byZh = null;
  function buildByZh() {
    byZh = Object.create(null);
    if (lang === 'zh') return;
    for (var k in zh) {
      var v = ja[k];
      if (v && typeof v === 'string' && v.trim()) byZh[zh[k]] = v;
    }
  }
  buildByZh();
  var tpls = [];
  function escapeRe(x) { return x.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'); }
  function buildTpls() {
    tpls = [];
    if (lang === 'zh') return;
    for (var k in zh) {
      var cn = zh[k], jv = ja[k];
      if (!jv || !/\{t\d+\}/.test(cn)) continue;
      var src = '', map = [], last = 0, re = /\{t(\d+)\}/g, m;
      while ((m = re.exec(cn))) {
        src += escapeRe(cn.slice(last, m.index)) + '([\\s\\S]+?)';
        map.push(parseInt(m[1], 10));
        last = m.index + m[0].length;
      }
      src += escapeRe(cn.slice(last));
      if (!src) continue;
      tpls.push({ re: new RegExp('^' + src + '$'), ja: jv, map: map,
                  prefix: cn.slice(0, cn.indexOf('{t')) });
    }
    tpls.sort(function (a, b) { return b.re.source.length - a.re.source.length; });
  }
  buildTpls();

  /* ---------------- 公共 API ---------------- */
  function t(key, params) {
    var s = (lang !== 'zh' ? ja[key] : '') || zh[key] || '';
    if (!s) return key;                       // 未知 key：不吞字，返回 key 便于发现
    if (params) {
      for (var p in params) {
        s = s.split('{' + p + '}').join(String(params[p]));
        s = s.split('${' + p + '}').join(String(params[p]));
      }
    }
    return s;
  }

  function hasTranslation() {
    for (var k in ja) { if (ja[k] && String(ja[k]).trim()) return true; }
    return false;
  }

  function setLang(l) {
    if (SUPPORTED.indexOf(l) < 0) return;
    try { global.localStorage.setItem('wt_lang', l); } catch (e) { }
    if (l === lang) return;
    try { global.location.reload(); } catch (e) { }
  }

  /* ---------------- DOM 翻译 ---------------- */
  function tr(text) {
    if (lang === 'zh' || !text) return null;
    var s = String(text), lead = s.match(/^\s*/)[0], tail = s.match(/\s*$/)[0];
    var core = s.slice(lead.length, s.length - tail.length);
    if (!core || !HAN.test(core)) return null;
    var hit = byZh[core];
    if (hit) return lead + hit + tail;
    // 动态拼接串：用带 {tN} 的模板反查（「已改 3 项」「当前筛选外还有 9 个」…）
    for (var i = 0; i < tpls.length; i++) {
      var t = tpls[i];
      if (t.prefix && core.indexOf(t.prefix) !== 0) continue;
      var m = t.re.exec(core);
      if (!m) continue;
      var out = t.ja;
      for (var j = 0; j < t.map.length; j++) out = out.split('{t' + t.map[j] + '}').join(m[j + 1]);
      if (/\{t\d+\}/.test(out)) continue;
      return lead + out + tail;
    }
    return null;
  }

  function walkText(root) {
    if (!root || root.nodeType !== 1) return;
    // 文本节点
    var it = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
      acceptNode: function (n) {
        var p = n.parentElement;
        if (!p || SKIP_TAGS[p.tagName]) return NodeFilter.FILTER_REJECT;
        return HAN.test(n.nodeValue || '') ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT;
      }
    });
    var n, nodes = [];
    while ((n = it.nextNode())) nodes.push(n);
    for (var i = 0; i < nodes.length; i++) {
      var nt = tr(nodes[i].nodeValue);
      if (nt != null) nodes[i].nodeValue = nt;
    }
    // 属性
    var els = root.querySelectorAll('*');
    for (var j = 0; j < els.length; j++) {
      var el = els[j];
      if (SKIP_TAGS[el.tagName]) continue;
      for (var a = 0; a < ATTRS.length; a++) {
        var name = ATTRS[a];
        if (!el.hasAttribute(name)) continue;
        var old = el.getAttribute(name);
        var nv = tr(old);
        if (nv != null) el.setAttribute(name, nv);
      }
    }
    // root 本身（当 root 是带属性的元素时 querySelectorAll 不含自身）
    for (var b = 0; b < ATTRS.length; b++) {
      var nm = ATTRS[b];
      if (root.hasAttribute && root.hasAttribute(nm)) {
        var ov = root.getAttribute(nm), nvv = tr(ov);
        if (nvv != null) root.setAttribute(nm, nvv);
      }
    }
  }

  function apply(root) {
    if (lang === 'zh') return;                 // 中文模式：一个节点都不动
    if (!hasTranslation()) return;             // 日文表还是空的（未翻译）→ 保持中文
    walkText(root || document.body);
    // 浏览器标题栏（<title> 在 head 里，body 遍历覆盖不到）
    var tt = tr(document.title);
    if (tt != null) document.title = tt;
  }

  /* 动态渲染：合并到一帧里翻译，避免每个 innerHTML 都全树扫描 */
  var pending = null, timer = 0;
  function schedule() {
    if (lang === 'zh' || !hasTranslation()) return;
    if (timer) return;
    timer = setTimeout(function () {
      timer = 0;
      apply(document.body);
    }, 30);
  }
  function boot() {
    if (lang !== 'zh') {
      try { document.documentElement.lang = lang; } catch (e) { }
    }
    apply(document.body);
    if (typeof MutationObserver === 'function') {
      new MutationObserver(function (muts) {
        for (var i = 0; i < muts.length; i++) {
          if (muts[i].addedNodes && muts[i].addedNodes.length) { schedule(); return; }
        }
      }).observe(document.body, { childList: true, subtree: true });
    }
  }

  global.I18N = {
    lang: lang, t: t, apply: apply, setLang: setLang,
    hasTranslation: hasTranslation,
    data: DATA,
    /* 语言切换控件（阶段 2 接线时调用 I18N.mountSwitcher('#hdr-end') 即可） */
    mountSwitcher: function (sel) {
      var host = typeof sel === 'string' ? document.querySelector(sel) : sel;
      if (!host || host.querySelector('.i18n-sel')) return null;
      var wrap = document.createElement('label');
      wrap.className = 'i18n-sel';
      wrap.setAttribute('data-i18n-ui', '1');   // 给「中文模式零回归」校验留排除标记
      wrap.title = '语言 / 言語';
      wrap.style.cssText = 'display:inline-flex;align-items:center;gap:4px;font-size:12px;color:inherit';
      var sel2 = document.createElement('select');
      sel2.setAttribute('aria-label', '语言 / 言語');
      [['zh', '中文'], ['ja', '日本語']].forEach(function (p) {
        var o = document.createElement('option');
        o.value = p[0]; o.textContent = p[1];
        if (p[0] === lang) o.selected = true;
        sel2.appendChild(o);
      });
      sel2.onchange = function () { setLang(sel2.value); };
      wrap.appendChild(sel2);
      host.appendChild(wrap);
      return sel2;
    }
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }
})(window);
