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
  var DATA = global.__I18N_DATA || { zh: {}, 'zh-TW': {}, ja: {}, en: {}, ru: {}, ko: {} };
  var SUPPORTED = ['zh', 'zh-TW', 'ja', 'en', 'ru', 'ko'];
  var ATTRS = ['title', 'placeholder', 'aria-label', 'alt', 'value',
               'data-tip', 'data-title', 'data-hint', 'data-label', 'data-tooltip', 'data-notice',
               'data-wl-tip'];
  var HAN = /[\u4e00-\u9fff]/;
  var SKIP_TAGS = { SCRIPT: 1, STYLE: 1, NOSCRIPT: 1, TEXTAREA: 0 };

  function detect() {
    try {
      var q = new URLSearchParams(global.location.search).get('lang');
      if (q && SUPPORTED.indexOf(q) >= 0) return q;
      var s = global.localStorage.getItem('wt_lang');
      if (s && SUPPORTED.indexOf(s) >= 0) return s;
      var nav = (global.navigator.language || '').toLowerCase();
      if (nav.indexOf('zh-tw') === 0 || nav.indexOf('zh-hant') === 0) return 'zh-TW';
      if (nav.indexOf('ja') === 0) return 'ja';
      if (nav.indexOf('en') === 0) return 'en';
      if (nav.indexOf('ru') === 0) return 'ru';
      if (nav.indexOf('ko') === 0) return 'ko';
    } catch (e) { }
    return 'zh';
  }

  var lang = detect();
  /* 日文字形：<html lang> + class="ja"。CSS 用 html.ja body 覆盖 font-family（日文字体前置）；
     中文模式保持原来 lang="zh-CN"、无 ja class → 字体与未接入前完全一致。 */
  try {
    var langAttr = { zh: 'zh-CN', 'zh-TW': 'zh-Hant-TW', ja: 'ja', en: 'en', ru: 'ru', ko: 'ko' };
    document.documentElement.lang = langAttr[lang] || 'zh-CN';
    ['ja', 'en', 'ru', 'ko', 'zh-TW'].forEach(function (l) {
      document.documentElement.classList.toggle(l === 'zh-TW' ? 'zh-tw' : l, lang === l);
    });
  } catch (e) { }
  /* 日语双表记：漢字表記 / カタカナ表記（设置里切，默认漢字表記） */
  var notation = 'kanji';
  if (lang === 'ja') {
    try { notation = global.localStorage.getItem('wt_ja_notation') || 'kanji'; } catch (e) { }
  }
  var zh = DATA.zh || {}, ja = DATA[lang] || {};
  if (lang === 'ja' && notation === 'katakana' && global.__I18N_JA_KATAKANA) {
    ja = Object.assign({}, ja, global.__I18N_JA_KATAKANA.data || {});
  }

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
  /* 幂等：译文本身也收进集合。DOM 反复翻译时，若当前文本已在译文集合里，直接跳过，
     避免「方向舵→ラダー」「…（ラダー）」这类「译文含原文」被反复追加。 */
  var doneMap = (typeof WeakMap === 'function') ? new WeakMap() : null;
  /* 简体字专用字符：译文里若还剩这些，说明只翻了一部分，不能打 done，下一轮继续翻。 */
  var SIMP = (function () {
    var m = Object.create(null), str = '军级动员务发现实际质击备战严节类别样显关闭开条款项选择简单复杂喷战车东苏鹰风龙马鸡鸟鱼舰导弹缴获';
    for (var i = 0; i < str.length; i++) m[str[i]] = 1;
    return function (s) { for (var j = 0; j < s.length; j++) if (m[s.charAt(j)]) return true; return false; };
  })();
  var jaSet = Object.create(null);
  (function () {
    for (var k in ja) { var v = ja[k]; if (v && String(v).trim()) jaSet[String(v)] = 1; }
  })();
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

  /* ---------------- 数据本地化（载具名 / 国家 / 军种 / 等级） ----------------
   * 载具名与国家名来自游戏数据（中文），不在静态 zh.json 里；用 official_ja.json 生成的
   * data-name.js（__I18N_NAMES / __I18N_WORDS）在运行时替换。查不到 → 回退中文。 */
  var NAMES = global.__I18N_NAMES || {};
  var WORDS = global.__I18N_WORDS || {};
  var OFFICIAL = (function () {
    var t = { ja: global.__I18N_OFFICIAL, en: global.__I18N_OFFICIAL_EN, ru: global.__I18N_OFFICIAL_RU, ko: global.__I18N_OFFICIAL_KO, 'zh-TW': global.__I18N_OFFICIAL_ZH_TW };
    return t[lang] || {};
  })();
  var WORDMAP = global.__I18N_WORDMAP || {};
  if (lang === 'en' && global.__I18N_WORDMAP_EN) WORDMAP = global.__I18N_WORDMAP_EN;
  else if (lang === 'ru' && global.__I18N_WORDMAP_RU) WORDMAP = global.__I18N_WORDMAP_RU;
  else if (lang === 'ko' && global.__I18N_WORDMAP_KO) WORDMAP = global.__I18N_WORDMAP_KO;
  else if (lang === 'ja' && notation === 'katakana' && global.__I18N_JA_KATAKANA) {
    WORDMAP = Object.assign({}, WORDMAP, global.__I18N_JA_KATAKANA.wordmap || {});
  }
  var wmKeys = Object.keys(WORDMAP).sort(function (a, b) { return b.length - a.length; });
  var wmRe = null;
  if (wmKeys.length) {
    try { wmRe = new RegExp('(' + wmKeys.map(escRe).join('|') + ')', 'g'); } catch (e) { wmRe = null; }
  }
  function normName(x) {
    return String(x || '').replace(/[\u200b\u200c\u200d\ufeff]/g, '')
      .replace(/["'“”‘’「」『』]/g, '')
      .replace(/\u00a0/g, ' ').replace(/\t/g, ' ').replace(/\\t/g, ' ')
      .replace(/\s+/g, ' ').trim();
  }
  /* 数据名 → 日文（official_ja.json；查不到回退原文）。载具/国家/军种/武器/弹药/改装件/传感器通用。 */
  function dname(cn) {
    var s = normName(cn);
    if (!s) return cn;
    var hit = OFFICIAL[s];
    if (hit) return hit;
    // 弹链编号前缀：「4. 30 毫米 阿登 Mk 4 机炮」→ 去掉「4. 」再查
    var t0 = s.replace(/^\d+\.\s*/, '');
    if (t0 !== s && OFFICIAL[t0]) return OFFICIAL[t0];
    /* 常见装饰：尾部「 新 / 高级 / 新 高级 / (US)」等，剥掉再查 */
    var t = s.replace(/\s*[(（][^()（）]*[)）]\s*$/, '');
    if (t !== s && OFFICIAL[t]) return OFFICIAL[t] + s.slice(t.length);
    t = s.replace(/\s+(新|高级|新 高级)\s*$/, '');
    if (t !== s && OFFICIAL[t]) return OFFICIAL[t] + s.slice(t.length);
    // 型号后缀：「斗士 Mk IIF」「P-51 D-30」这类，官方表只有基名（斗士→Gladiator），剥掉再查
    // 但基名本身是「I/XI/IX」这种多型号列表时，别再拼后缀（否则 →「Valentine I/XI/IX Mk I」）
    t = s.replace(/\s+Mk\.?\s*\S+$/i, '');
    if (t !== s && OFFICIAL[t]) {
      var bv = OFFICIAL[t];
      return (bv && bv.indexOf('/') >= 0) ? bv : bv + s.slice(t.length);
    }
    t = s.replace(/\s+[A-Za-z]?[\d]+\s*[A-Za-z]?$/i, '');
    if (t !== s && OFFICIAL[t]) return OFFICIAL[t] + s.slice(t.length);
    /* 旗帜/活动名：基名在官方表里时，后缀换成日文（如 海军旗→海軍旗） */
    var suf = ['海军旗', '空军旗', '国旗', '旗'];
    for (var i = 0; i < suf.length; i++) {
      if (s.length > suf[i].length && s.slice(-suf[i].length) === suf[i]) {
        var base = s.slice(0, -suf[i].length);
        if (OFFICIAL[base]) return OFFICIAL[base] + (suf[i].replace('海军旗', '海軍旗').replace('空军旗', '空軍旗'));
      }
    }
    return cn;
  }
  function escRe(x) { return x.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'); }
  var nameKeys = Object.keys(NAMES).filter(function (k) { return k && /[\u4e00-\u9fff]/.test(k); })
    .sort(function (a, b) { return b.length - a.length; });
  var nameRe = null;
  if (nameKeys.length) {
    try { nameRe = new RegExp('(?:' + nameKeys.map(escRe).join('|') + ')', 'g'); } catch (e) { nameRe = null; }
  }
  var wordKeys = Object.keys(WORDS).sort(function (a, b) { return b.length - a.length; });
  var wordRe = null;
  if (wordKeys.length) {
    try { wordRe = new RegExp('(' + wordKeys.map(escRe).join('|') + ')', 'g'); } catch (e) { wordRe = null; }
  }
  /* 长句替换（免费声明这类整句在 DOM 里会重复出现/拼接；逐句替换成日文，避免残留中文） */
  var phrases = [];
  (function () {
    for (var k in zh) {
      var z = zh[k], j = ja[k];
      if (!j || /\{t\d+\}/.test(z) || z.length < 15) continue;
      phrases.push({ zh: z, ja: j, c: z.charAt(0) });
    }
    phrases.sort(function (a, b) { return b.zh.length - a.zh.length; });
  })();
  var phraseByChar = Object.create(null);
  phrases.forEach(function (p) { (phraseByChar[p.c] = phraseByChar[p.c] || []).push(p); });

  function romanNum(x) {
    var m = { I: 1, V: 5, X: 10, L: 50 };
    if (/^\d+$/.test(x)) return x;
    var n = 0;
    for (var i = 0; i < x.length; i++) {
      var v = m[x[i]] || 0, nx = m[x[i + 1]] || 0;
      n += v < nx ? -v : v;
    }
    return String(n || x);
  }
  function transSeg(seg) {
    var t = seg.trim();
    if (!t) return seg;
    var j = dname(t);
    if (j === t && lang === 'ja') {
      /* 军种/机型/等级等短词走 WORDS / 正则（目前只做了日文） */
      if (WORDS[t]) j = WORDS[t];
      else {
        var r = t.replace(/^([IVX]+|\d+)\s*级$/, function (_, x) { return 'ランク ' + romanNum(x); });
        if (r !== t) j = r;
      }
    }
    if (j === t) {
      /* 整段再走一遍完整管线（含精确/模板），覆盖「backend 补丁：无」这类拼接段 */
      var full = tr(t);
      if (full != null && full !== t) j = full;
    }
    return j === t ? seg : seg.replace(t, j);
  }
  function localizeData(core) {
    var out = core;
    // 长句重复（含重复 N 次的水印声明）：所有语言通用（byZh 查不到整串，这里逐句替换）
    var chars = Object.create(null), i, len = out.length;
    for (i = 0; i < len; i++) chars[out.charAt(i)] = 1;
    for (var ch in chars) {
      var list = phraseByChar[ch];
      if (!list) continue;
      for (i = 0; i < list.length; i++) {
        if (out.indexOf(list[i].zh) >= 0) out = out.split(list[i].zh).join(list[i].ja);
      }
    }
    // 官方表 dname（载具名/国家/军种/等级）——所有语言（OFFICIAL 按语言切换）
    var whole = dname(out);
    if (whole !== out) return whole;
    /* 多行整段（折叠后的 tooltip）逐行翻译，避免整段精确匹配失败后只剩部分翻译 */
    if (out.indexOf('\n') >= 0) {
      out = out.split('\n').map(function (ln) {
        if (!ln.trim()) return ln;
        var r = tr(ln);
        return r != null ? r : ln;
      }).join('\n');
    }
    /* 「美国 · 陆军 · VIII 级」这类分段：逐段查官方/军种/等级 */
    if (/[·|｜]/.test(out)) {
      out = out.split(/(\s*[·|｜]\s*)/).map(function (p, i) { return i % 2 ? p : transSeg(p); }).join('');
    }
    // 术语级替换（改装件/传感器/设备/模块名里的中文词）——所有语言通用（en/ru/ko 各自有词表）
    if (wmRe) out = out.replace(wmRe, function (m) { return WORDMAP[m] || m; });
    if (lang !== 'ja') return out;          // 载具名/术语/等级 正则只做了日文
    // 载具名（最长优先；短名必须独立成词，避免「雷」→いかづち 破坏「雷达」）
    if (nameRe) out = out.replace(nameRe, function (m, off, full) {
      var before = off > 0 ? full.charAt(off - 1) : '';
      var after = off + m.length < full.length ? full.charAt(off + m.length) : '';
      var bound = function (ch) { return !ch || !/[\u4e00-\u9fffA-Za-z0-9]/.test(ch); };
      if (m.length < 4 && !(bound(before) && bound(after))) return m;
      return NAMES[m] || m;
    });
    // 国家 / 军种 / 机型
    if (wordRe) out = out.replace(wordRe, function (m) { return WORDS[m] || m; });
    // 组合 tooltip：组卡 / 载具发布日期
    out = out.replace(/（组：(\d+) 台，点击展开）/g, '（グループ：$1 台、クリックで展開）');
    out = out.replace(/ · 发布 (\d{4}-\d{2}-\d{2})/g, ' · リリース $1');
    // 等级：VIII 级 → ランク 8
    out = out.replace(/([IVX]+|\d+)\s*级/g, function (_, x) { return 'ランク ' + romanNum(x); });
    return out;
  }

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
    var real = l, notationChanged = false;
    if (l === 'ja-kanji' || l === 'ja-katakana') {
      real = 'ja';
      var want = l === 'ja-kanji' ? 'kanji' : 'katakana';
      try {
        notationChanged = global.localStorage.getItem('wt_ja_notation') !== want;
        global.localStorage.setItem('wt_ja_notation', want);
      } catch (e) { }
    }
    if (SUPPORTED.indexOf(real) < 0) return;
    try { global.localStorage.setItem('wt_lang', real); } catch (e) { }
    // 关键：同是日文界面、只是「传统/现代表记」变了，也必须刷新页面让片假名词表生效
    if (real === lang && !notationChanged) return;
    try { global.location.reload(); } catch (e) { }
  }

  /* ---------------- DOM 翻译 ---------------- */
  function tr(text) {
    if (lang === 'zh' || !text) return null;
    var s = String(text), lead = s.match(/^[\s\u2190-\u21ff\u25a0-\u25ff·※•]*/)[0], tail = s.match(/[\s\u2190-\u21ff\u25a0-\u25ff·※•]*$/)[0];
    var core = s.slice(lead.length, s.length - tail.length);
    if (!core || !HAN.test(core)) return null;
    if (jaSet[core]) return null;              /* 已经是日文译文 → 幂等跳过 */
    var hit = byZh[core];
    if (hit) return lead + hit + tail;
    // 动态拼接串：用带 {tN} 的模板反查（「已改 3 项」「当前筛选外还有 9 个」…）
    for (var i = 0; i < tpls.length; i++) {
      var t = tpls[i];
      if (t.prefix && core.indexOf(t.prefix) !== 0) continue;
      var m = t.re.exec(core);
      if (!m) continue;
      var out = t.ja;
      for (var j = 0; j < t.map.length; j++) {
        var cap = m[j + 1], capJa = tr(cap);
        out = out.split('{t' + t.map[j] + '}').join(capJa != null ? capJa : cap);
      }
      if (/\{t\d+\}/.test(out)) continue;
      return lead + out + tail;
    }
    // 数据本地化（载具名/国家/军种/等级/重复整句）
    var loc = localizeData(core);
    if (loc !== core) return lead + loc + tail;
    return null;
  }

  function walkText(root) {
    if (!root || root.nodeType !== 1) return;
    // 文本节点
    var it = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
      acceptNode: function (n) {
        var p = n.parentElement;
        if (!p || SKIP_TAGS[p.tagName]) return NodeFilter.FILTER_REJECT;
        if (!HAN.test(n.nodeValue || '')) return NodeFilter.FILTER_REJECT;
        /* data-i18n-skip：内容已经是成品译文（更新日志 data-changelog-*.js），别再二次翻 */
        if (p.closest && p.closest('[data-i18n-skip]')) return NodeFilter.FILTER_REJECT;
        return NodeFilter.FILTER_ACCEPT;
      }
    });
    var n, nodes = [];
    while ((n = it.nextNode())) nodes.push(n);
    for (var i = 0; i < nodes.length; i++) {
      var node = nodes[i];
      // 已翻过且没有残留简体字 → 跳过；有残留则继续翻（部分译文/数据名后缀）
      if (doneMap && doneMap.get(node) === node.nodeValue && !SIMP(node.nodeValue)) continue;
      var nt = tr(node.nodeValue);
      if (nt != null) {
        node.nodeValue = nt;
        if (doneMap) doneMap.set(node, nt);
        if (node.parentElement) {
          if (SIMP(nt)) node.parentElement.removeAttribute('data-i18n-done');
          else node.parentElement.setAttribute('data-i18n-done', '1');
        }
      } else if (doneMap) {
        doneMap.set(node, node.nodeValue);
      }
    }
    // 属性
    var els = root.querySelectorAll('*');
    for (var j = 0; j < els.length; j++) {
      var el = els[j];
      if (SKIP_TAGS[el.tagName]) continue;
      if (el.closest && el.closest('[data-i18n-skip]')) continue;   // 成品译文区，属性也不动
      for (var a = 0; a < ATTRS.length; a++) {
        var name = ATTRS[a];
        if (!el.hasAttribute(name)) continue;
        var old = el.getAttribute(name);
        var nv = tr(old);
        if (nv != null) { el.setAttribute(name, nv); el.setAttribute('data-i18n-done', '1'); }
      }
    }
    // root 本身（当 root 是带属性的元素时 querySelectorAll 不含自身）
    for (var b = 0; b < ATTRS.length; b++) {
      var nm = ATTRS[b];
      if (root.hasAttribute && root.hasAttribute(nm)) {
        var ov = root.getAttribute(nm), nvv = tr(ov);
        if (nvv != null) { root.setAttribute(nm, nvv); root.setAttribute('data-i18n-done', '1'); }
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
          var m = muts[i];
          if (m.addedNodes && m.addedNodes.length) { schedule(); return; }
          if (m.type === 'attributes') { schedule(); return; }
        }
      }).observe(document.body, {
        childList: true, subtree: true, attributes: true,
        attributeFilter: ['title', 'data-wl-tip', 'aria-label', 'placeholder', 'alt', 'value',
                          'data-tip', 'data-title', 'data-hint', 'data-label', 'data-tooltip', 'data-notice']
      });
    }
  }

  global.I18N = {
    lang: lang, t: t, apply: apply, setLang: setLang, dname: dname,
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
      var jaCur = lang === 'ja' ? (notation === 'katakana' ? 'ja-katakana' : 'ja-kanji') : '';
      [['zh', '中文'], ['zh-TW', '繁體中文（臺灣）'], ['ja-kanji', '日本語（伝統用語表記）'], ['ja-katakana', '日本語（現代用語表記）'], ['en', 'English'], ['ru', 'Русский'], ['ko', '한국어']].forEach(function (p) {
        var o = document.createElement('option');
        o.value = p[0]; o.textContent = p[1];
        if (p[0] === (jaCur || lang)) o.selected = true;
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
