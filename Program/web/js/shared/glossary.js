/* fix340（修复建议 1.1–1.3）：统一参数术语表 —— 参数词典弹窗 / 常用置顶卡 / 字段说明 enrichment。
 * 数据源：GET /api/glossary（Program/data/field-glossary.json，词条含 id/cn/unit/desc/example/tier/domain/range）。
 * 纯展示 + localStorage（收藏 wt_glossary_favs、最近修改 wt_glossary_recent）；不改任何保存/采集逻辑。
 * 页面上已登记字段按映射补 title；未登记字段不猜测、不伪造说明。 */
const DOMAIN_KEYS = {
  firepower: 'ui.text.11180', armor: 'ui.text.11181', power: 'ui.text.11182',
  avionics: 'ui.text.11183', loadout: 'ui.text.11184', economy: 'ui.text.11185'
};
const DOMAIN_NAME_CN = { firepower: '火力 / 弹药', armor: '装甲', power: '动力 / 传动', avionics: '航电 / 雷达', loadout: '挂载', economy: '经济' };
const TAB_DOMAIN = {
  ammo: 'firepower', air_ammo: 'firepower', ship_weapon: 'firepower',
  armor: 'armor', air_armor: 'armor', ship_armor: 'armor',
  power: 'power', air_power: 'power',
  electronics: 'avionics', air_payload: 'loadout', economy: 'economy'
};
/* glossary 字段 → 页面现有控件选择器（按当前 DOM 找；找不到就点开词典）。 */
const FIELD_SEL = {
  'firepower:explosiveMass': 'input[data-bf="explosiveMass"], input[data-rk="explosiveMass"]',
  'firepower:explosiveType': 'select[data-bf="explosiveType"]',
  'firepower:armorPower': 'input[data-hp="armorPower|0"]',
  'firepower:damage': 'input[data-hp="damage|0"]',
  'firepower:speed': 'input[data-bf="speed"]',
  'firepower:shotFreq': 'input[data-rl="shotFreq"]',
  'firepower:reloadTime': 'input[data-rl="reloadTime"]',
  'firepower:bullets': 'input[data-vb="bullets"], input[data-wm="bullets"]',
  'firepower:loadFactorMax': 'input[data-rk="loadFactorMax"]',
  'firepower:startSpeed': 'input[data-rk="startSpeed"]',
  'firepower:maxSpeed': 'input[data-rk="maxSpeed"]',
  'firepower:maxDistance': 'input[data-rk="maxDistance"]',
  'firepower:rangeMax': 'input[data-rk="rangeMax"]',
  'firepower:recoilMultiplier': 'input[data-bf="recoilMultiplier"]',
  'armor:armorThickness': 'input[data-f="thickness"]',
  'armor:armorQuality': 'input[data-f="quality"]',
  'armor:armorClass': 'select[data-f="class"]',
  'armor:hp': 'input[data-f="hp"]',
  'power:horsePowers': '#pw_hp',
  'power:maxFwdSpeed': 'input[data-trans="maxFwdSpeed"]',
  'power:maxRevSpeed': 'input[data-trans="maxRevSpeed"]',
  'power:maxRPM': '#pw_rpm, input[data-aeng*="|rpmMax|"]',
  'power:power': 'input[data-aeng*="|power|"]',
  'power:force': 'input[data-ae-thrustmax0], input[data-aeng*="|thrustMax0|"]',
  'power:thrustMax0': 'input[data-ae-thrustmax0], input[data-aeng*="|thrustMax0|"]',
  'power:mass': 'input[data-amass], input[data-ae-emptymass]',
  'power:EmptyMass': 'input[data-amass="EmptyMass"], input[data-ae-emptymass]',
  'loadout:bullets': 'input[data-vb="bullets"], input[data-wm="bullets"]'
};

let _data = null;
let _loadPromise = null;
let _listenersBound = false;
let _lastCardSig = '';
let _activeDomain = 'all';
let _query = '';
let _cardTimer = null;

function tr(key, zh, params) {
  try {
    if (window.I18N && window.I18N.t) {
      const v = window.I18N.t(key, params);
      if (v && v !== key) return v;
    }
  } catch (_) {}
  let s = String(zh == null ? '' : zh);
  if (params) Object.keys(params).forEach(k => { s = s.split('{' + k + '}').join(String(params[k])); });
  return s;
}
function _esc(s) {
  return String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}
function _store(key, def) {
  try { const v = JSON.parse(localStorage.getItem(key) || 'null'); return Array.isArray(v) ? v : def; } catch (_) { return def; }
}
function _favs() { return _store('wt_glossary_favs', []); }
function _recents() { return _store('wt_glossary_recent', []); }
function _saveList(key, arr) {
  try { localStorage.setItem(key, JSON.stringify(arr.slice(0, 40))); } catch (_) {}
}

export async function loadGlossary() {
  if (_data) return _data;
  if (!_loadPromise) {
    _loadPromise = fetch('/api/glossary', { cache: 'no-store' })
      .then(r => r.json().catch(() => ({})))
      .then(j => {
        _data = (j && Array.isArray(j.entries)) ? j : { entries: [], domains: [], version: 0, error: '术语表不可用' };
        return _data;
      })
      .catch(e => {
        _data = { entries: [], domains: [], version: 0, error: String((e && e.message) || e) };
        return _data;
      });
  }
  return _loadPromise;
}
function _byKey(d) {
  const m = {};
  for (const e of (d.entries || [])) m[e.domain + ':' + e.id] = e;
  return m;
}
function _find(doc, q) {
  q = String(q || '').trim().toLowerCase();
  if (!q) return doc.entries || [];
  return (doc.entries || []).filter(e => {
    const hay = [e.id, e.cn, e.desc, e.example, e.aliases || []].join(' ').toLowerCase();
    return hay.indexOf(q) >= 0;
  });
}
function _currentTab() {
  const b = document.querySelector('#tabs button.on');
  return b && b.dataset && b.dataset.t ? b.dataset.t : '';
}
function _currentDomain() { return TAB_DOMAIN[_currentTab()] || ''; }
function _visibleControls(sel) {
  try {
    if (!sel) return [];
    return [...document.querySelectorAll('#tabbox ' + sel)].filter(el => el.offsetParent !== null || el.getClientRects().length);
  } catch (_) { return []; }
}
function _valueOf(key) {
  const list = _visibleControls(FIELD_SEL[key] || '');
  const el = list[0] || _visibleControls((FIELD_SEL[key] || '').split(',')[0] || '')[0];
  if (!el) return null;
  let v = String(el.value == null ? '' : el.value).trim();
  if (v === '' && el.getAttribute) v = String(el.getAttribute('placeholder') || '').trim();
  return v === '' ? '—' : v;
}
function _jumpTo(key, domain, entry) {
  const list = _visibleControls(FIELD_SEL[key] || '');
  const el = list[0];
  if (el) {
    try { el.scrollIntoView({ behavior: 'smooth', block: 'center' }); } catch (_) {}
    try { el.focus({ preventScroll: true }); } catch (_) {}
    try {
      const old = el.style.boxShadow;
      el.style.boxShadow = '0 0 0 3px var(--acc, var(--viz-teal))';
      setTimeout(() => { el.style.boxShadow = old || ''; }, 1600);
    } catch (_) {}
    return true;
  }
  return false;
}

/* ---------------- 参数词典弹窗 ---------------- */
function _domainLabel(d) {
  const key = DOMAIN_KEYS[d.id];
  return tr(key || '', d.cn || d.id, {}) || d.cn || d.id;
}
function _ensureModal() {
  let m = document.getElementById('glossaryModal');
  if (m) return m;
  m = document.createElement('div');
  m.id = 'glossaryModal';
  m.style.cssText = 'position:fixed;inset:0;z-index:100006;display:none;align-items:center;justify-content:center;background:rgba(0,0,0,.55);padding:16px;box-sizing:border-box';
  m.innerHTML = '<div id="glossaryPanel" role="dialog" aria-modal="true" style="width:min(1040px,96vw);max-height:88vh;display:flex;flex-direction:column;background:var(--color-bg-surface,#1a2230);color:var(--color-text-primary,#e8eef5);border:1px solid var(--line,var(--viz-slate));border-radius:14px;box-shadow:0 18px 50px rgba(0,0,0,.5);overflow:hidden">'
    + '<div style="display:flex;align-items:center;gap:var(--sp-5);padding:var(--sp-7) var(--sp-8);border-bottom:1px solid var(--line,var(--viz-slate));flex-wrap:wrap">'
    + '<b id="glossaryTitle" style="font-size:16px"></b><span id="glossaryCount" class="hint"></span><span class="sp" style="flex:1"></span>'
    + '<input id="glossarySearch" type="search" autocomplete="off" style="width:min(360px,60vw);padding:var(--sp-3) var(--sp-5);border-radius:8px;border:1px solid var(--line,var(--viz-slate));background:var(--color-bg-canvas,#101720);color:inherit">'
    + '<button type="button" id="glossaryClose" class="ghost sm"></button></div>'
    + '<div id="glossaryDomains" style="display:flex;gap:var(--sp-3);flex-wrap:wrap;padding:var(--sp-5) var(--sp-8);border-bottom:1px solid var(--line,var(--viz-slate))"></div>'
    + '<div id="glossaryList" style="overflow:auto;padding:var(--sp-6) var(--sp-8);display:flex;flex-direction:column;gap:var(--sp-4)"></div>'
    + '<div class="hint" style="padding:var(--sp-4) var(--sp-8);border-top:1px solid var(--line,var(--viz-slate))" id="glossaryFoot"></div></div>';
  document.body.appendChild(m);
  m.addEventListener('click', ev => {
    if (ev.target === m) { closeGlossary(); return; }
    const b = ev.target && ev.target.closest ? ev.target.closest('[data-gloss-copy]') : null;
    if (b) {
      const id = b.getAttribute('data-gloss-copy') || '';
      const done = () => { b.textContent = tr('ui.text.11194', '已复制'); setTimeout(() => { try { b.textContent = tr('ui.text.11193', '复制变量名'); } catch (_) {} }, 1800); };
      try {
        if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(id).then(done, () => {});
      } catch (_) {}
    }
  });
  m.querySelector('#glossaryClose').addEventListener('click', closeGlossary);
  m.querySelector('#glossarySearch').addEventListener('input', ev => { _query = ev.target.value || ''; _renderList(); });
  document.addEventListener('keydown', ev => { if (ev.key === 'Escape' && m.style.display !== 'none') closeGlossary(); });
  return m;
}
function _renderDomainChips(doc) {
  const box = document.querySelector('#glossaryDomains');
  if (!box) return;
  const all = [{ id: 'all', cn: tr('ui.text.11179', '全部') }].concat((doc.domains || []).map(d => ({ id: d.id, cn: _domainLabel(d) })));
  box.innerHTML = all.map(d => `<button type="button" class="sm ${_activeDomain === d.id ? 'primary' : 'ghost'}" data-gloss-domain="${_esc(d.id)}">${_esc(d.cn)}</button>`).join('')
    + `<span class="hint" style="margin-left:var(--sp-3)">${_esc(tr('ui.text.11204', '参数词典 · 按域检索'))}</span>`;
}
function _renderList() {
  const doc = _data || { entries: [], domains: [] };
  const box = document.querySelector('#glossaryList');
  if (!box) return;
  let rows = _find(doc, _query);
  if (_activeDomain !== 'all') rows = rows.filter(e => e.domain === _activeDomain);
  const cnt = document.querySelector('#glossaryCount');
  if (cnt) cnt.textContent = `${rows.length} ${tr('ui.text.11202', '词条')}`;
  if (!rows.length) {
    box.innerHTML = `<div class="hint" style="padding:18px">${_esc(doc.error || tr('ui.text.11195', '没有匹配的参数'))}</div>`;
    return;
  }
  const dm = {};
  (doc.domains || []).forEach(d => { dm[d.id] = d; });
  box.innerHTML = rows.map(e => {
    const tierKey = e.tier === 'advanced' ? 'ui.text.11187' : 'ui.text.11186';
    const tierZh = e.tier === 'advanced' ? '高级' : '基础';
    const rg = Array.isArray(e.range) && e.range.length === 2 ? `${e.range[0]} ~ ${e.range[1]}` : '—';
    const d = dm[e.domain] || { id: e.domain, cn: DOMAIN_NAME_CN[e.domain] || e.domain };
    const ex = String(e.example == null ? '' : e.example);
    return `<div class="gc-entry" data-gloss-entry="${_esc(e.domain + ':' + e.id)}" style="border:1px solid var(--line,var(--viz-slate));border-radius:10px;padding:9px var(--sp-6);background:var(--card2,rgba(255,255,255,.03))">`
      + `<div style="display:flex;gap:var(--sp-4);align-items:center;flex-wrap:wrap"><b style="font-size:14px">${_esc(e.cn || e.id)}</b>`
      + `<code style="font-size:12px;color:var(--acc,var(--viz-teal))">${_esc(e.id)}</code>`
      + `<span class="tag ${e.tier === 'basic' ? 'ok' : 'warn'}" title="${_esc(tr(tierKey, tierZh))}">${_esc(tr(tierKey, tierZh))}</span>`
      + `<span class="tag">${_esc(_domainLabel(d))}</span>`
      + (e.unit ? `<span class="hint">${_esc(tr('ui.text.11203', '单位'))}：${_esc(e.unit)}</span>` : '')
      + `<span class="sp" style="flex:1"></span><button type="button" class="sm ghost" data-gloss-copy="${_esc(e.id)}">${_esc(tr('ui.text.11193', '复制变量名'))}</button></div>`
      + `<div style="margin-top:var(--sp-2);line-height:1.55">${_esc(e.desc || tr('ui.text.11190', '暂无说明'))}</div>`
      + `<div class="hint" style="margin-top:3px">${_esc(tr('ui.text.11191', '示例'))}：<code>${_esc(ex)}</code>　·　${_esc(tr('ui.text.11192', '安全范围'))}：${_esc(rg)}${e.aliases && e.aliases.length ? '　·　别名：' + _esc(e.aliases.join(', ')) : ''}</div>`
      + `</div>`;
  }).join('');
}
export async function openGlossary(domain, query) {
  await loadGlossary();
  const m = _ensureModal();
  _activeDomain = (domain && domain !== 'all' && _data && _data.entries && _data.entries.some(e => e.domain === domain)) ? domain : 'all';
  _query = (typeof query === 'string') ? query : '';
  { const si0 = m.querySelector('#glossarySearch'); if (si0) si0.value = _query; }
  m.querySelector('#glossaryTitle').textContent = tr('ui.text.11177', '参数词典');
  const si = m.querySelector('#glossarySearch');
  if (si) si.placeholder = tr('ui.text.11178', '搜索变量名 / 中文名 / 说明…');
  m.querySelector('#glossaryClose').textContent = tr('ui.text.11162', '关闭');
  m.querySelector('#glossaryFoot').textContent = tr('ui.text.11205', '风险提示：高级参数影响物理模拟/制导/毁伤计算，改错可能导致不发射、抖动或伤害异常。');
  _renderDomainChips(_data);
  _renderList();
  m.style.display = 'flex';
  const box = m.querySelector('#glossaryDomains');
  if (box) box.onclick = ev => {
    const b = ev.target && ev.target.closest ? ev.target.closest('[data-gloss-domain]') : null;
    if (!b) return;
    _activeDomain = b.getAttribute('data-gloss-domain') || 'all';
    _renderDomainChips(_data); _renderList();
  };
}
export function closeGlossary() {
  const m = document.getElementById('glossaryModal');
  if (m) m.style.display = 'none';
}

/* ---------------- 常用置顶卡 + 字段 title enrichment ---------------- */
function _validateGlossEl(el) {
  try {
    const lo = el.dataset.glossMin, hi = el.dataset.glossMax;
    if (lo == null && hi == null) return;
    const raw = String(el.value == null ? '' : el.value).trim();
    let bad = false;
    if (raw !== '' && !isNaN(Number(raw))) {
      const n = Number(raw);
      if (lo != null && n < Number(lo)) bad = true;
      if (hi != null && n > Number(hi)) bad = true;
    }
    el.style.outline = bad ? '2px solid var(--viz-red-soft)' : '';
    el.style.outlineOffset = bad ? '1px' : '';
    const bt = el.dataset.glossBaseTitle || el.title || '';
    el.title = bad ? (bt + ' ⚠ 超出范围 ' + (lo == null ? '' : lo) + '~' + (hi == null ? '' : hi)) : bt;
  } catch (_) {}
}
function _decorateInputs(doc) {
  try {
    const root = document.getElementById('tabbox');
    if (!root) return;
    for (const e of (doc.entries || [])) {
      const sel = FIELD_SEL[e.domain + ':' + e.id];
      if (!sel) continue;
      let els = [];
      try { els = [...root.querySelectorAll(sel)]; } catch (_) { els = []; }
      for (const el of els) {
        if (!el.dataset.glossId) el.dataset.glossId = e.domain + ':' + e.id;
        const rng = (Array.isArray(e.range) && e.range.length === 2) ? e.range : null;
        if (!el.title) {
          el.title = `${e.cn}：${e.desc || ''}（${e.id}${e.unit ? ' · ' + e.unit : ''}${rng ? ' · ' + rng[0] + '~' + rng[1] : ''}${e.example != null ? ' · 例 ' + e.example : ''}）`;
          el.dataset.glossBaseTitle = el.title;
        }
        if (rng) { el.dataset.glossMin = String(rng[0]); el.dataset.glossMax = String(rng[1]); }
        if (!el.placeholder && e.example != null && (el.tagName === 'INPUT') && el.type !== 'checkbox' && el.type !== 'radio') el.placeholder = String(e.example);
        if (!el.dataset.glossDecorated) {
          el.dataset.glossDecorated = '1';
          // fix346（1.4）：数值输入右侧小字：单位 + 合法范围；越界即时标红（_validateGlossEl）
          try {
            const txt = [e.unit || '', rng ? (rng[0] + '~' + rng[1]) : ''].filter(Boolean).join(' ');
            if (txt) {
              const sp = document.createElement('span');
              sp.className = 'gloss-unit';
              sp.style.cssText = 'font-size:10px;opacity:.65;margin-left:4px;white-space:nowrap';
              sp.textContent = txt;
              sp.title = '单位 / 合法范围（越界会标红提示）';
              el.insertAdjacentElement('afterend', sp);
            }
          } catch (_) {}
          _validateGlossEl(el);
        }
      }
    }
  } catch (_) {}
}
function _cardHtml(doc, domain) {
  const entries = (doc.entries || []).filter(e => e.domain === domain);
  if (!entries.length) return '';
  const map = _byKey(doc);
  const favs = _favs();
  const common = entries.filter(e => e.common).map(e => e.domain + ':' + e.id);
  const favIn = favs.filter(k => map[k] && map[k].domain === domain);
  const keys = Array.from(new Set(common.concat(favIn)));
  const recents = _recents().filter(k => map[k] && map[k].domain === domain).slice(0, 10);
  const chip = (key) => {
    const e = map[key]; if (!e) return '';
    const val = _valueOf(key);
    const found = val != null;
    const isFav = favs.indexOf(key) >= 0;
    return `<span class="gc-chip" data-gc-key="${_esc(key)}" style="display:inline-flex;align-items:center;border:1px solid var(--line,var(--viz-slate));border-radius:8px;overflow:hidden;background:var(--card2,rgba(255,255,255,.03))">`
      + `<button type="button" data-gc-jump="${_esc(key)}" title="${_esc((e.cn || '') + '：' + (e.desc || '') + (found ? '' : '（' + tr('ui.text.11199', '点击参数名跳到本页输入框') + '）'))}" style="border:0;background:transparent;color:inherit;cursor:pointer;padding:var(--sp-2) var(--sp-4);font:inherit;text-align:left"><b>${_esc(e.cn || e.id)}</b> <span class="hint" style="color:var(--acc,var(--viz-teal))">${_esc(found ? String(val).slice(0, 28) : '—')}</span>${e.unit ? ` <span class="hint">${_esc(e.unit)}</span>` : ''}</button>`
      + `<button type="button" data-gc-fav="${_esc(key)}" title="${_esc(isFav ? tr('ui.text.11197', '取消收藏') : tr('ui.text.11196', '收藏'))}" style="border:0;border-left:1px solid var(--line,var(--viz-slate));background:transparent;color:${isFav ? 'var(--warn,#f6c343)' : 'var(--dim,#8b9bb0)'};cursor:pointer;padding:var(--sp-2) var(--sp-3);font:inherit">${isFav ? '★' : '☆'}</button></span>`;
  };
  let pending = 0;
  try { pending = (typeof window.dirtyCount === 'function') ? Number(window.dirtyCount() || 0) : 0; } catch (_) { pending = 0; }
  const dname = DOMAIN_NAME_CN[domain] || domain;
  return `<h3 style="display:flex;align-items:center;gap:var(--sp-4);flex-wrap:wrap;margin:0 0 var(--sp-3)"><span>${_esc(tr('ui.text.11188', '常用参数（置顶）'))}</span><span class="tag">${_esc(dname)}</span>`
    + `<span class="tag ${pending ? 'warn' : ''}" id="glossaryPendingTag">${_esc(tr('ui.text.11189', '待安装 {t1} 项', { t1: pending }))}</span><span class="sp" style="flex:1"></span>`
    + `<button type="button" class="sm ghost" data-glossary-open="${_esc(domain)}">${_esc(tr('ui.text.11177', '参数词典'))}</button></h3>`
    + `<div style="display:flex;flex-wrap:wrap;gap:var(--sp-3)">${keys.map(chip).join('') || '<span class="hint">—</span>'}</div>`
    + (recents.length ? `<div class="hint" style="margin-top:var(--sp-3);display:flex;flex-wrap:wrap;gap:var(--sp-3);align-items:center"><span>${_esc(tr('ui.text.11198', '最近修改'))}：</span>${recents.map(k => `<button type="button" class="sm ghost" data-gc-jump="${_esc(k)}" style="padding:1px 7px">${_esc(map[k].cn || map[k].id)}</button>`).join('')}</div>` : '')
    + `<div class="hint" style="margin-top:5px">${_esc(tr('ui.text.11199', '点击参数名跳到本页输入框'))}　·　☆ ${_esc(tr('ui.text.11196', '收藏'))} / ★ ${_esc(tr('ui.text.11197', '取消收藏'))}</div>`;
}
function _updateCard(force) {
  if (!_data || !Array.isArray(_data.entries) || !_data.entries.length) return;
  if (!document.body || !document.getElementById('tabbox')) return;
  try { _decorateInputs(_data); } catch (_) {}
  const domain = _currentDomain();
  let card = document.getElementById('glossaryCommonCard');
  const tabbox = document.getElementById('tabbox');
  if (!domain || !_data.entries.some(e => e.domain === domain)) { if (card) card.remove(); _lastCardSig = ''; return; }
  // 值/收藏/最近/待安装 都会变：签名（不含进行中的输入值以外的东西；值也进签名 → 输入时自动刷新）
  const sig = [domain, _favs().join(','), _recents().join(','), _cardHtml(_data, domain)].join('|');
  if (!force && sig === _lastCardSig && card && card.parentElement === tabbox && tabbox.firstElementChild === card) return;
  if (!card) {
    card = document.createElement('div');
    card.id = 'glossaryCommonCard';
    card.className = 'card';
    card.style.cssText = 'margin-bottom:10px;border-color:var(--line,var(--viz-slate))';
  }
  if (card.parentElement !== tabbox || tabbox.firstElementChild !== card) tabbox.insertBefore(card, tabbox.firstChild);
  card.innerHTML = _cardHtml(_data, domain);
  _lastCardSig = sig;
}
function _bumpRecent(key) {
  if (!key) return;
  const arr = _recents().filter(k => k !== key);
  arr.unshift(key);
  _saveList('wt_glossary_recent', arr.slice(0, 10));
}
function _bindOnce() {
  if (_listenersBound) return;
  _listenersBound = true;
  document.addEventListener('click', ev => {
    const t = ev.target && ev.target.closest ? ev.target : null;
    if (!t) return;
    const jump = t.closest('[data-gc-jump]');
    if (jump) {
      const key = jump.getAttribute('data-gc-jump') || '';
      const parts = key.split(':');
      if (!_jumpTo(key, parts[0], null)) {
        const e = (_byKey(_data || { entries: [] }))[key];
        try { if (window.toast) window.toast(tr('ui.text.11200', '本页没有这个字段（已打开词典）') + (e ? '：' + e.cn : ''), 7000); } catch (_) {}
        openGlossary(parts[0] || 'all', e ? e.cn : key);
      }
      return;
    }
    const fav = t.closest('[data-gc-fav]');
    if (fav) {
      const key = fav.getAttribute('data-gc-fav') || '';
      const arr = _favs(); const i = arr.indexOf(key);
      if (i >= 0) arr.splice(i, 1); else arr.unshift(key);
      _saveList('wt_glossary_favs', arr);
      _updateCard(true);
      return;
    }
    const op = t.closest('[data-glossary-open]');
    if (op) {
      openGlossary(op.getAttribute('data-glossary-open') || 'all');
      return;
    }
    const g = t.closest('#btnGlossary');
    if (g) { openGlossary(_currentDomain() || 'all'); return; }
  });
  // 最近修改：采集已登记字段（data-gloss-id）的输入
  const onEdit = ev => {
    const el = ev.target;
    if (!el || !el.dataset || !el.dataset.glossId) return;
    _validateGlossEl(el);   // fix346：越界即时标红
    _bumpRecent(el.dataset.glossId);
    if (_cardTimer) clearTimeout(_cardTimer);
    _cardTimer = setTimeout(() => { _cardTimer = null; _updateCard(false); }, 350);
  };
  document.addEventListener('input', onEdit, true);
  document.addEventListener('change', onEdit, true);
  try {
    const tb = document.getElementById('tabbox');
    if (tb) new MutationObserver(() => { setTimeout(() => _updateCard(false), 30); }).observe(tb, { childList: true });
    const tabs = document.getElementById('tabs');
    if (tabs) new MutationObserver(() => { setTimeout(() => _updateCard(true), 30); }).observe(tabs, { childList: true });
  } catch (_) {}
  setInterval(() => { try { _updateCard(false); } catch (_) {} }, 1400);
}
export async function initGlossary() {
  const doc = await loadGlossary();
  _bindOnce();
  try {
    const bg = document.getElementById('btnGlossary');
    if (bg) bg.textContent = tr('ui.text.11177', '参数词典');
  } catch (_) {}
  try { _decorateInputs(doc); _updateCard(true); } catch (_) {}
}
if (typeof window !== 'undefined') {
  window.__glossaryOpen = openGlossary;
  window.__glossaryInit = initGlossary;
  // 脚本加载即可初始化（main.js import 时 DOM 已就绪；若尚未就绪等 DOMContentLoaded）
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', () => { initGlossary(); });
  else { initGlossary(); }
}
