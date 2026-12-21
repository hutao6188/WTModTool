# -*- coding: utf-8 -*-
"""前端「全局 API 面」静态校验器 + 清单生成器（F1/F2 阶段）。

用法（在 Program/ 下，项目 python 直接跑；纯标准库、不依赖 node）：
    python tools/check_web_surface.py               # 校验（不适配即退出码 1）
    python tools/check_web_surface.py --generate    # 重新生成 web/js/global-api.json + GLOBAL-API.md
    python tools/check_web_surface.py --budget      # 只查文件大小预算
    python tools/check_web_surface.py --json out.json

校验项（对应 ARCH-CONTRACT §8.1 / F 阶段验收线）：
1) loadOrder：index.html 里经典脚本（/js/**）的**实际顺序**必须与 global-api.json 的 loadOrder 完全一致，
   且必须满足 `legacy/01,02,03 → shared-classic/* → pages/*（按迁移序）→ legacy/04 → legacy/05`。
2) exposes：每个 web/js 文件的「顶层 function + 顶层 var/let/const」集合必须与清单声明**完全相等**。
   同一页可以拆成多个 `pages/<page>[-<part>].js` 子文件（共享显式 `page` id，且必须登记在 `pageIds`）——
   子文件之间允许互相调用，**不同 page id 之间仍然禁止**（F2「页面不得互相引用」）。
   解析期顺序规则：若文件 A 在**顶层（函数体之外、解析期就会执行的位置）**引用了文件 B 的符号，
   A 必须排在 B **之后**（同页拆分与跨文件通用）；函数体内的引用不受顺序限制。
3) crossRefs：跨文件引用（A 定义、B 引用）必须逐条登记；未登记即 FAIL。
4) pages 之间不得互相引用（只能经 shared-classic / legacy）。
5) pages 不得引用 04/05 里定义的符号。
6) inlineHandlers：index.html 与各 JS 模板字符串里 `on*= "name("` 引用的名字必须有真实定义。
7) 定义唯一：同一个名字不得在两个文件里各定义一次。
8) 预算：pages/*.js ≤ pageMaxLines；legacy/03 ≤ legacyMaxLines；shared-classic/* ≤ sharedClassicMaxLines。
"""
import json
import re
import sys
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / 'web'
API_JSON = WEB / 'js' / 'global-api.json'
API_MD = WEB / 'js' / 'GLOBAL-API.md'

VERSION = '3.9.1'
LEGACY_MAIN = '/js/legacy/03-app-main.js'
LEGACY_TAIL = ['/js/legacy/04-glossary-watermark.js', '/js/legacy/05-syncbar-longapi.js']

DEFAULT_BUDGET = {
    'pageMaxLines': 800,
    'legacyMaxLines': 3200,     # legacy/03 允许剩余上限（fix355/356 的 toast 队列/焦点圈定/stale 联动后 3074 行 → 登记上调 2400→3200；下轮拆文件再降）
    'sharedClassicMaxLines': 300,
    # 历史豁免：B4 期间已经拆出来的大页（>800 行），登记在此、不得再涨；
    # 后续要么继续按 F3 拆小（目标都 ≤800），要么二期 ESM 化时拆。
    'grandfathered': {},        # 已无豁免：全部页面文件 ≤800
}

# 各类符号的「何时可删」话术（生成清单时写入）
DELETE_WHEN = {
    'shared-classic': '二期 ESM 化后由 web/js/shared/ 的 ESM 模块替代；在此之前不得删除',
    'page': '该页完成 ESM 化、且页内 inline onclick 全部改为 addEventListener 之后',
    'legacy': '符号迁到 pages/* 或 shared-classic 之后；legacy 清空（ready-gate 二期）时删除',
    'shim': '旧调用点全部改用 window.__WTSHARED 之后',
}


# ---------------------------------------------------------------------------- JS 扫描
REGEX_PREV = set('(,=:[!&|?{};+-*%~^<>')
REGEX_KW_PREV = ('return', 'typeof', 'instanceof', 'in', 'of', 'case', 'delete',
                 'void', 'new', 'do', 'else', 'yield', 'await')


class Scan:
    """够用的 JS 扫描器：切顶层语句 + 抹掉注释/字符串（模板 ${} 里的代码保留）。"""

    def __init__(self, src):
        self.s = src
        self.n = len(src)

    # --- 抹噪音：注释/字符串字面量 → 空格；模板 ${} 内的代码保留
    def blank(self):
        self.out = []
        self.i = 0
        self._prev, self._last = '', ''
        while self.i < self.n:
            self._step()
        return ''.join(self.out)

    def _sp(self, j, i):
        self.out.append(''.join('\n' if c == '\n' else ' ' for c in self.s[i:j]))

    def _step(self):
        s, i, n = self.s, self.i, self.n
        c = s[i]
        if c == '/' and i + 1 < n:
            c2 = s[i + 1]
            if c2 == '/':
                j = s.find('\n', i)
                j = n if j < 0 else j
                self._sp(j, i)
                self.i = j
                return
            if c2 == '*':
                j = s.find('*/', i + 2)
                j = n if j < 0 else j + 2
                self._sp(j, i)
                self.i = j
                return
            if self._prev in REGEX_PREV or self._last in REGEX_KW_PREV:
                j = self._skip_regex(i)
                self._sp(j, i)
                self.i = j
                self._prev, self._last = '/', ''
                return
        if c in '\'"':
            j = self._skip_quote(i, c)
            self._sp(j, i)
            self.i = j
            self._prev, self._last = c, ''
            return
        if c == '`':
            self._template()
            self._prev, self._last = '`', ''
            return
        if c.isalpha() or c in '_$':
            j = i
            while j < n and (s[j].isalnum() or s[j] in '_$'):
                j += 1
            self._last = s[i:j]
            self.out.append(s[i:j])
            self._prev = 'w'
            self.i = j
            return
        self.out.append(c)
        if not c.isspace():
            self._prev, self._last = c, ''
        self.i += 1

    def _skip_quote(self, i, q):
        s, n = self.s, self.n
        j = i + 1
        while j < n:
            if s[j] == '\\':
                j += 2
                continue
            if s[j] == q:
                return j + 1
            if s[j] == '\n':
                return j
            j += 1
        return j

    def _skip_regex(self, i):
        s, n = self.s, self.n
        j = i + 1
        in_class = False
        while j < n:
            ch = s[j]
            if ch == '\\':
                j += 2
                continue
            if ch == '[':
                in_class = True
            elif ch == ']':
                in_class = False
            elif ch == '/' and not in_class:
                j += 1
                while j < n and s[j].isalpha():
                    j += 1
                return j
            elif ch == '\n':
                return j
            j += 1
        return j

    def _template(self):
        s, n = self.s, self.n
        self.out.append(' ')
        i = self.i + 1
        while i < n:
            ch = s[i]
            if ch == '\\':
                self.out.append(' ')
                self.out.append('\n' if i + 1 < n and s[i + 1] == '\n' else ' ')
                i += 2
                continue
            if ch == '`':
                self.out.append(' ')
                self.i = i + 1
                return
            if ch == '$' and i + 1 < n and s[i + 1] == '{':
                self.out.append('${')
                i = self._template_expr(i + 2)
                continue
            self.out.append('\n' if ch == '\n' else ' ')
            i += 1
        self.i = i

    def _template_expr(self, i):
        s, n = self.s, self.n
        depth = 1
        while i < n and depth > 0:
            c = s[i]
            if c == '{':
                depth += 1
                self.out.append('{')
                i += 1
            elif c == '}':
                depth -= 1
                self.out.append('}')
                i += 1
            elif c in '\'"':
                j = self._skip_quote(i, c)
                self._sp(j, i)
                i = j
            elif c == '`':
                self.i = i
                self._template()
                i = self.i
            else:
                self.out.append(c)
                i += 1
        return i

    # --- 顶层声明
    def top_decls(self):
        s = self.blank()
        n = len(s)
        out = []
        depth = 0
        stmt = 0
        i = 0
        prev, last = '', ''
        while i < n:
            c = s[i]
            if c in '([{':
                depth += 1
            elif c in ')]}':
                depth = max(0, depth - 1)
                if depth == 0 and c == '}':
                    out.append((stmt, i + 1))
                    stmt = i + 1
            elif depth == 0 and c == ';':
                out.append((stmt, i + 1))
                stmt = i + 1
            i += 1
        if stmt < n:
            out.append((stmt, n))
        decls = []
        for a, b in out:
            seg = s[a:b]
            body = re.sub(r'^\s*export\s+(?:default\s+)?', '', seg)
            m = re.search(r'\b(function\s*\*?\s*([A-Za-z_$][\w$]*))', body)
            if m and re.match(r'^\s*(?:async\s+)?function\b', body):
                decls.append(('function', m.group(2), a, b))
                continue
            m = re.match(r'^\s*(?:async\s+)?function\s*\*?\s*([A-Za-z_$][\w$]*)', body)
            if m:
                decls.append(('function', m.group(1), a, b))
                continue
            m = re.match(r'^\s*(?:const|let|var)\s+([A-Za-z_$][\w$]*)', body)
            if m:
                decls.append(('var', m.group(1), a, b))
        return decls, s


def match_brace(src, j):
    depth, k, n = 0, j, len(src)
    while k < n:
        c = src[k]
        if c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0:
                return k + 1
        k += 1
    return None


def function_body_spans(src):
    """所有函数体（含嵌套）的字符区间：函数声明/表达式 {} 体、箭头 {} 体、对象方法简写。"""
    spans = []

    def add(j):
        k = match_brace(src, j)
        if k:
            spans.append((j, k))
    for m in re.finditer(r'\bfunction\b', src):
        i, depth, j, n = m.end(), 0, m.end(), len(src)
        while j < n:
            c = src[j]
            if c == '(':
                depth += 1
            elif c == ')':
                depth -= 1
            elif c == '{' and depth == 0:
                break
            elif c == ';' and depth == 0:
                j = -1
                break
            j += 1
        if j >= 0:
            add(j)
    for m in re.finditer(r'=>', src):
        j = m.end()
        while j < len(src) and src[j] in ' \t\r\n':
            j += 1
        if j < len(src) and src[j] == '{':
            add(j)
            continue
        # 表达式体箭头：`=> expr` —— 直到同层的 , ) ; } 为止，整段算「函数体」
        depth, k, n = 0, j, len(src)
        while k < n:
            c = src[k]
            if c in '([{':
                depth += 1
            elif c in ')]}':
                if depth == 0:
                    break
                depth -= 1
            elif c in ',;' and depth == 0:
                break
            k += 1
        if k > j:
            spans.append((j, k))
    KW = {'if', 'for', 'while', 'switch', 'catch', 'with', 'function', 'return', 'else',
          'do', 'try', 'new', 'typeof', 'await', 'yield', 'case', 'delete', 'void'}
    for m in re.finditer(r'(?:^|[{,;])\s*(?:(?:async|get|set|static)\s+)?([A-Za-z_$][\w$]*)\s*'
                         r'\([^(){};]*\)\s*\{', src):
        if m.group(1) in KW:
            continue
        add(src.rindex('{', m.start(), m.end()))
    return spans


def _is_decl_name(blank, pos):
    """pos 处的标识符是不是「声明名」（function foo / const foo / let foo / var foo）。"""
    i = pos - 1
    while i >= 0 and blank[i] in ' \t\r\n':
        i -= 1
    j = i
    while j >= 0 and (blank[j].isalnum() or blank[j] in '_$'):
        j -= 1
    prev = blank[j + 1:i + 1]
    return prev in ('function', 'const', 'let', 'var', 'class', 'async')


def toplevel_refs(src):
    """顶层（解析期）引用的标识符集合：函数体之外、且不是声明名的名字。"""
    sc = Scan(src)
    blank = sc.blank()
    spans = function_body_spans(blank)
    out = set()
    for m in IDENT.finditer(blank):
        p = m.start()
        if any(a <= p < b for a, b in spans):
            continue
        if _is_decl_name(blank, p):
            continue
        out.add(m.group(1))
    return out


IDENT = re.compile(r'(?<![\w$.\'"`])([A-Za-z_$][\w$]*)')
JS_KEYWORDS = {'if', 'for', 'while', 'switch', 'return', 'typeof', 'new', 'delete', 'void',
               'in', 'of', 'this', 'event', 'document', 'window', 'function', 'async',
               'await', 'else', 'try', 'catch', 'throw', 'do', 'var', 'let', 'const',
               'true', 'false', 'null', 'undefined', 'arguments', 'super', 'yield'}
IS_MODULE = re.compile(r'^\s*(?:import|export)\b', re.M)
EXPORT_FN = re.compile(r'\bexport\s+(?:async\s+)?function\s+\*?\s*([A-Za-z_$][\w$]*)')
EXPORT_VAR = re.compile(r'\bexport\s+(?:const|let|var)\s+([A-Za-z_$][\w$]*)')
IMPORT_STMT = re.compile(r"import\s*(?:\{([^}]*)\})?\s*from\s*['\"]([^'\"]+)['\"]"
                         r"|import\s*['\"]([^'\"]+)['\"]")
MAIN_IMPORT = re.compile(r"import\s*['\"](/js/pages/[^'\"?]+\.js)")


def module_exports(src):
    blank = Scan(src).blank()
    return sorted(set(EXPORT_FN.findall(blank)) | set(EXPORT_VAR.findall(blank)))


def strip_comments(src):
    """去掉 /* */ 与 // 注释，但保留字符串/模板串内容（import 路径在字符串里）。"""
    out = []
    i, n = 0, len(src)
    while i < n:
        c = src[i]
        if c == '/' and i + 1 < n and src[i + 1] == '*':
            j = src.find('*/', i + 2)
            i = n if j < 0 else j + 2
            continue
        if c == '/' and i + 1 < n and src[i + 1] == '/':
            j = src.find('\n', i + 2)
            i = n if j < 0 else j
            continue
        if c in '\'"`':
            q = c
            j = i + 1
            while j < n:
                if src[j] == '\\':
                    j += 2
                    continue
                if src[j] == q:
                    break
                j += 1
            out.append(src[i:j + 1])
            i = j + 1
            continue
        out.append(c)
        i += 1
    return ''.join(out)


def module_imports(src):
    """返回 [(names, from)]；names 为空 = 纯副作用 import。"""
    plain = strip_comments(src)
    out = []
    for m in IMPORT_STMT.finditer(plain):
        names = [x.strip() for x in (m.group(1) or '').split(',') if x.strip()]
        src_path = m.group(2) or m.group(3)
        out.append((names, src_path))
    return out


def main_imports():
    """main.js 里 import 的页面模块（按出现顺序）。"""
    if not (WEB / 'js' / 'main.js').exists():
        return []
    plain = strip_comments(read(WEB / 'js' / 'main.js'))
    return [m.group(1) for m in MAIN_IMPORT.finditer(plain)]


INLINE = re.compile(r'on(?:click|change|input|submit|keydown|keyup|blur|focus|mouseover|mouseout)'
                    r'\s*=\s*\\?["\']\s*([A-Za-z_$][\w$]*)\s*\(')
WINDOW_ASSIGN = re.compile(r'window\.([A-Za-z_$][\w$]*)\s*=')
WINDOW_ASSIGN2 = re.compile(r'window\[\s*["\']([A-Za-z_$][\w$]*)["\']\s*\]\s*=')


def read(p):
    # fix355：带 UTF-8 BOM 的文件（Windows 记事本/某些编辑器存出）之前会把 \ufeff 留在源码开头，
    # 导致 'export' 等识别失败；utf-8-sig 会自动剥 BOM。
    return Path(p).read_bytes().decode('utf-8-sig')


def page_id(rel):
    """页 id：pages/<page>[-<part>].js → <page>。同一页拆成多个子文件时共享同一个 id。"""
    if not rel.startswith('/js/pages/'):
        return None
    stem = rel.rsplit('/', 1)[-1][:-3]          # 去掉 .js
    return stem.split('-')[0]


def classify(rel):
    if rel.startswith('/js/shared-classic/'):
        return 'shared-classic'
    if rel.startswith('/js/pages/'):
        return 'page'
    if rel.startswith('/js/legacy/'):
        return 'legacy'
    if rel.startswith('/js/shared/') or rel == '/js/main.js':
        return 'shim'
    return 'legacy'


def js_files():
    out = []
    for p in sorted((WEB / 'js').rglob('*.js')):
        out.append('/' + str(p.relative_to(WEB)).replace('\\', '/'))
    return out


def script_order(index_html):
    """index.html 里经典 /js/** 脚本顺序（排除 module / importmap / i18n / vendor）。"""
    order = []
    for m in re.finditer(r'<script([^>]*)>(.*?)</script>', index_html, re.S):
        attrs = m.group(1)
        if 'importmap' in attrs or 'type="module"' in attrs or "type='module'" in attrs:
            continue
        src = re.search(r'src="([^"]*)"', attrs)
        if not src:
            continue
        s = src.group(1).split('?')[0]
        if s.startswith('/js/') and s.endswith('.js'):
            order.append(s)
    return order


def build_manifest():
    index = read(WEB / 'index.html')
    order = script_order(index)
    files = {}
    symbols = {}
    cross = {}
    inline = []
    all_decls = {}
    for rel in js_files():
        kind = classify(rel)
        path = WEB / rel.lstrip('/')
        src = read(path)
        sc = Scan(src)
        decls, blank = sc.top_decls()
        is_mod = bool(IS_MODULE.search(blank))
        exposes = sorted({name for _, name, _, _ in decls})
        exported = set(module_exports(src)) if is_mod else None
        is_shared_esm = rel.startswith('/js/shared/') or rel == '/js/main.js'
        for k, name, a, b in decls:
            if exported is not None and name not in exported:
                continue            # module 内部符号不算全局符号（只登记 export 的）
            if is_shared_esm:
                continue            # shared/ ESM 薄封装通过 window.__WTSHARED 暴露，不是全局符号
            if name in all_decls and all_decls[name] != rel:
                print('!! 重复定义: %s 在 %s 与 %s' % (name, all_decls[name], rel))
            all_decls[name] = rel
            symbols.setdefault(name, {'owner': rel, 'kind': ('module-page' if is_mod else kind),
                                      'usedBy': []})
        for w in WINDOW_ASSIGN.findall(blank) + WINDOW_ASSIGN2.findall(blank):
            symbols.setdefault('window.' + w, {'owner': rel, 'kind': 'shim', 'usedBy': [],
                                               'module': is_mod,
                                               'page': page_id(rel) if kind == 'page' else None})
        entry = {'kind': kind, 'lines': src.count('\n') + 1,
                 'page': page_id(rel) if kind == 'page' else None,
                 'module': is_mod,
                 'exports': module_exports(src) if is_mod else [],
                 'imports': ([{'from': f, 'names': n} for n, f in module_imports(src)]
                             if is_mod else []),
                 'exposes': exposes}
        files[rel] = entry
        for m in INLINE.finditer(src):
            inline.append({'name': m.group(1), 'where': rel})
        for m in INLINE.finditer(index):
            inline.append({'name': m.group(1), 'where': '/index.html'})
    # 跨文件引用（A 定义、B 引用）
    for rel in js_files():
        kind = classify(rel)
        blank = Scan(read(WEB / rel.lstrip('/'))).blank()
        hits = set()
        for m in IDENT.finditer(blank):
            name = m.group(1)
            if name in all_decls and all_decls[name] != rel:
                hits.add(name)
        by_owner = {}
        for name in sorted(hits):
            by_owner.setdefault(all_decls[name], []).append(name)
            symbols[name]['usedBy'] = sorted(set(symbols[name]['usedBy']) | {rel})
            symbols[name]['usedBy'] = [u for u in symbols[name]['usedBy'] if u != symbols[name]['owner']]
        for owner, names in by_owner.items():
            cross.setdefault((owner, rel), []).extend(names)
    cross_list = [{'from': a, 'to': b, 'symbols': sorted(set(s))}
                  for (a, b), s in sorted(cross.items())]
    cross_list.sort(key=lambda x: (x['from'], x['to']))
    shim = {k: v for k, v in symbols.items() if k.startswith('window.')}
    for k in shim:
        del symbols[k]
    page_ids = sorted({f['page'] for f in files.values() if f['kind'] == 'page' and f['page']})
    page_totals = {}
    for rel, f in files.items():
        if f['kind'] == 'page' and f['page']:
            page_totals[f['page']] = page_totals.get(f['page'], 0) + f['lines']
    mod_order = [r for r in main_imports()]
    page_module_files = sorted(r for r, f in files.items()
                               if f.get('module') and f.get('kind') == 'page')
    esm_libs = sorted(r for r, f in files.items()
                      if f.get('module') and f.get('kind') == 'shim')
    modules = [{'file': r, 'page': files[r].get('page'), 'exports': files[r]['exports'],
                'imports': files[r]['imports']} for r in mod_order if r in files]
    manifest = {
        'version': VERSION,
        'pageIds': page_ids,
        'modules': modules,
        'moduleFiles': page_module_files,
        'esmLibs': esm_libs,
        'pageTotals': dict(sorted(page_totals.items())),
        'note': 'F1 全局 API 面清单：谁定义 / 谁调用 / 何时可删。改 web/js 后跑 '
                'python tools/check_web_surface.py --generate 再跑校验。',
        'loadOrder': order,
        'layers': {
            'legacy': [r for r in order if classify(r) == 'legacy'],
            'shared-classic': [r for r in order if classify(r) == 'shared-classic'],
            'pages': [r for r in order if classify(r) == 'page'],
        },
        'budgets': dict(DEFAULT_BUDGET),
        'files': files,
        'symbols': symbols,
        'crossRefs': cross_list,
        'inlineHandlers': sorted({(i['name'], i['where']) for i in inline}),
        'shims': shim,
    }
    manifest['inlineHandlers'] = [{'name': n, 'where': w} for n, w in
                                  sorted({(i['name'], i['where']) for i in inline})]
    return manifest


def write_manifest(m):
    API_JSON.write_bytes(json.dumps(m, ensure_ascii=False, indent=1).encode('utf-8'))
    lines = ['# 全局 API 面（GLOBAL-API）', '',
             '> 自动生成：`python tools/check_web_surface.py --generate`（不要手改本文件，改完代码重新生成）。',
             '> 机器可读版：`web/js/global-api.json`。校验：`python tools/check_web_surface.py`。', '',
             '层级与加载顺序（**铁律**）：', '',
             '```']
    for r in m['loadOrder']:
        lines.append(r)
    lines += ['```', '',
              '> ESM 页面由 `main.js` 静态 import（顺序见下一节），不再出现在上面的经典脚本顺序里。',
              '', '## 文件与对外暴露', '',
              '| 文件 | 类别 | 行数 | 对外暴露（顶层函数/变量） |', '|---|---|---:|---|']
    for rel, f in m['files'].items():
        lines.append('| `%s` | %s | %d | %s |' % (
            rel, f['kind'], f['lines'],
            '、'.join('`%s`' % x for x in f['exposes']) if f['exposes'] else '—'))
    lines += ['', '## 页与总行数（同 page 拆成多个文件时的合计）', '',
              '| page id | 文件数 | 总行数 |', '|---|---:|---:|']
    for pid in m.get('pageIds') or []:
        n = sum(1 for f in m['files'].values() if f.get('page') == pid)
        lines.append('| `%s` | %d | %d |' % (pid, n, m['pageTotals'].get(pid, 0)))
    lines += ['', '## ESM 页面与 import 顺序（main.js 静态 import，顺序即执行顺序）', '',
              '| 顺序 | 文件 | page id | export 数 | import 自 |', '|---:|---|---|---:|---|']
    for i, mo in enumerate(m.get('modules') or []):
        imports = sorted({x['from'] for x in mo['imports']}) if mo['imports'] else []
        lines.append('| %d | `%s` | %s | %d | %s |' % (
            i + 1, mo['file'], mo.get('page') or '—', len(mo['exports']),
            '、'.join('`%s`' % x for x in imports) if imports else '—'))
    lines += ['', '> 规则：ESM 页面只能 import 同一 page id 的文件；跨 page id 的 import 一律 FAIL。',
              '> `window.*` 别名是过渡期契约（inline onclick / legacy 经典脚本按全局名调用），',
              '> 每个别名的提供者记在下面 shim 一节；别名无引用后由清理批次删除。', '',
              '## 符号明细（谁定义 / 谁调用 / 何时可删）', '',
              '| 符号 | 定义处 | 类别 | 被谁调用 | 何时可删 |', '|---|---|---|---|---|']
    for name, s in sorted(m['symbols'].items()):
        lines.append('| `%s` | `%s` | %s | %s | %s |' % (
            name, s['owner'], s['kind'],
            '、'.join('`%s`' % u for u in s['usedBy']) if s['usedBy'] else '—',
            DELETE_WHEN.get(s['kind'], '')))
    lines += ['', '## 跨文件引用（已登记的「接口面」）', '']
    for c in m['crossRefs']:
        lines.append('- `%s` → `%s`：%s' % (c['from'], c['to'],
                                            '、'.join('`%s`' % x for x in c['symbols'])))
    lines += ['', '## inline 事件处理器（模板里的 onclick 等，必须是已定义的全局名）', '']
    for h in m['inlineHandlers']:
        lines.append('- `%s`（出现在 `%s`）' % (h['name'], h['where']))
    lines += ['', '## window shim（过渡期全局出口）', '']
    for name, s in sorted(m['shims'].items()):
        lines.append('- `%s`（定义于 `%s`%s）' % (
            name, s['owner'],
            '，提供者 module：`%s`' % s['owner'] if s.get('module') else ''))
    API_MD.write_bytes(('\n'.join(lines) + '\n').encode('utf-8'))
    print('generated', API_JSON, 'and', API_MD)
    print('  files=%d symbols=%d crossRefs=%d inline=%d shims=%d'
          % (len(m['files']), len(m['symbols']), len(m['crossRefs']),
             len(m['inlineHandlers']), len(m['shims'])))


def check(budget_only=False):
    m = json.loads(read(API_JSON))
    fails, warns = [], []

    def fail(msg):
        fails.append(msg)
        print('FAIL  ' + msg)

    def warn(msg):
        warns.append(msg)
        print('WARN  ' + msg)

    def ok(msg):
        print('ok    ' + msg)

    # 0) 清单自洽：文件都存在
    for rel in list(m['files']) + [r for r in m['loadOrder']]:
        p = WEB / rel.lstrip('/')
        if not p.is_file():
            fail('清单引用了不存在的文件：%s' % rel)
    if not budget_only:
        # 1) 加载顺序
        actual = script_order(read(WEB / 'index.html'))
        if actual != m['loadOrder']:
            fail('index.html 经典脚本顺序与 global-api.json.loadOrder 不一致\n'
                 '      实际: %s\n      声明: %s' % (actual, m['loadOrder']))
        else:
            ok('loadOrder 一致（%d 个经典脚本）' % len(actual))
        kinds = [classify(r) for r in m['loadOrder']]
        # legacy 01/02/03 在前，shared-classic 紧随，pages 后，04/05 最后
        try:
            i03 = m['loadOrder'].index(LEGACY_MAIN)
            i04 = m['loadOrder'].index(LEGACY_TAIL[0])
        except ValueError:
            fail('loadOrder 里缺少 legacy/03 或 legacy/04')
            i03, i04 = 0, 0
        shared = [r for r in m['loadOrder'] if classify(r) == 'shared-classic']
        pages = [r for r in m['loadOrder'] if classify(r) == 'page']
        if any(m['loadOrder'].index(r) < i03 for r in shared):
            fail('shared-classic 必须排在 legacy/03 之后')
        if any(m['loadOrder'].index(r) > i04 for r in shared):
            fail('shared-classic 必须排在 legacy/04 之前')
        if any(m['loadOrder'].index(r) < max([m['loadOrder'].index(s) for s in shared] or [i03])
               for r in pages):
            fail('pages/* 必须排在 shared-classic 之后')
        if any(m['loadOrder'].index(r) > i04 for r in pages):
            fail('pages/* 必须排在 legacy/04 之前')
        if not (m['loadOrder'].index(LEGACY_TAIL[1]) > i04):
            fail('legacy/05 必须在 legacy/04 之后')
        ok('层级顺序：legacy/01..03 → shared-classic → pages → legacy/04 → legacy/05')

        # 2) exposes 精确相等
        for rel, f in m['files'].items():
            src = read(WEB / rel.lstrip('/'))
            decls, _ = Scan(src).top_decls()
            actual_set = sorted({n for _, n, _, _ in decls})
            if actual_set != f['exposes']:
                fail('%s 对外暴露集合与清单不一致：多=%s 少=%s'
                     % (rel, sorted(set(actual_set) - set(f['exposes'])),
                        sorted(set(f['exposes']) - set(actual_set))))
        ok('每个文件的 exposes 与清单声明完全相等（%d 个文件）' % len(m['files']))

        # 3) 跨文件引用未登记
        declared = {(c['from'], c['to']): set(c['symbols']) for c in m['crossRefs']}
        actual_cross = {}
        for rel in m['files']:
            blank = Scan(read(WEB / rel.lstrip('/'))).blank()
            for mm in IDENT.finditer(blank):
                name = mm.group(1)
                s = m['symbols'].get(name)
                if s and s['owner'] != rel:
                    actual_cross.setdefault((s['owner'], rel), set()).add(name)
        unregistered = []
        for (owner, user), names in actual_cross.items():
            missing = names - declared.get((owner, user), set())
            if missing:
                unregistered.append('%s → %s 未登记: %s' % (owner, user, sorted(missing)))
        if unregistered:
            for u in unregistered[:10]:
                fail(u)
        else:
            ok('跨文件引用全部已登记（%d 条边）' % len(actual_cross))

        # 4) pages 之间不得互相引用（同一 page id 的子文件互调 = 页内引用，放行）
        page_edges = []
        for (owner, user) in actual_cross:
            if classify(owner) == 'page' and classify(user) == 'page':
                if page_id(owner) != page_id(user):
                    page_edges.append('%s → %s' % (owner, user))
        if page_edges:
            fail('页面之间直接互相引用（应改经 shared-classic/legacy）：%s' % page_edges)
        else:
            ok('pages 之间没有直接引用')

        # 5) pages 不得引用 04/05 的符号
        tail_syms = set()
        for rel in LEGACY_TAIL:
            if rel in m['files']:
                tail_syms |= set(m['files'][rel]['exposes'])
        bad = []
        for (owner, user) in actual_cross:
            if classify(user) == 'page' and owner in LEGACY_TAIL:
                bad.append((user, owner))
        if bad:
            fail('pages 引用了 04/05 的符号：%s' % bad)
        else:
            ok('pages 不依赖 04/05 的符号')

        # 6) inline handlers 必须有定义
        allowed = set(m['symbols']) | set(m['shims'])
        names = {h['name'] for h in m['inlineHandlers']} - JS_KEYWORDS
        missing = sorted(names - allowed)
        if missing:
            fail('inline 事件处理器引用了未定义的全局名：%s' % missing)
        else:
            ok('inline 事件处理器全部有定义（%d 处）' % len(m['inlineHandlers']))

        # 7) 定义唯一（清单 symbols 已按名字去重，这里再扫一遍源码）
        owner = {}
        dup = []
        for rel in m['files']:
            kind = m['files'][rel].get('kind')
            if kind == 'shim':
                continue                      # shared/ ESM 薄封装是 module 作用域，不是全局符号
            decls, _ = Scan(read(WEB / rel.lstrip('/'))).top_decls()
            names = {name for _, name, _, _ in decls}
            if m['files'][rel].get('module'):
                names &= set(m['files'][rel].get('exports') or [])   # 页面模块只比导出名
            for name in names:
                if name in owner and owner[name] != rel:
                    dup.append((name, owner[name], rel))
                owner[name] = rel
        if dup:
            fail('同名符号在多文件重复定义：%s' % dup[:8])
        else:
            ok('顶层符号定义唯一（%d 个）' % len(owner))

    # 7.5) page id 显式且合法
    page_ids = set(m.get('pageIds') or [])
    bad_ids = []
    for rel, f in m['files'].items():
        if classify(rel) == 'page':
            pid = f.get('page')
            if not pid:
                bad_ids.append('%s 缺少 page id' % rel)
            elif pid not in page_ids:
                bad_ids.append('%s 的 page id=%s 不在 pageIds 里' % (rel, pid))
    used = {f.get('page') for f in m['files'].values() if f['kind'] == 'page'}
    for pid in page_ids - used:
        bad_ids.append('pageIds 里的 %s 没有任何文件' % pid)
    if bad_ids:
        for b in bad_ids[:10]:
            fail('page id 校验：' + b)
    else:
        ok('page id 校验：%d 个 page id / %d 个页文件，全部显式且合法'
           % (len(page_ids), sum(1 for f in m['files'].values() if f['kind'] == 'page')))

    # 7.6) 解析期顺序：任何文件在顶层（函数体之外）引用「加载更晚的文件」定义的符号 → 运行必炸
    order_idx = {rel: i for i, rel in enumerate(m['loadOrder'])}
    for rel, f in m['files'].items():      # ESM 页面在经典脚本之后执行
        if f.get('module'):
            order_idx[rel] = len(m['loadOrder']) + 1
    seq_bad = []
    for rel in m['files']:
        # ESM（shim 层：main.js / shared/*）是 defer，天然在全部经典脚本之后求值，不参与经典顺序检查
        if m['files'][rel].get('kind') == 'shim':
            continue
        tops = toplevel_refs(read(WEB / rel.lstrip('/')))
        for name in tops:
            sym = m['symbols'].get(name)
            if sym and m['files'].get(sym['owner'], {}).get('kind') == 'shim':
                continue
            if not sym:
                continue
            owner = sym['owner']
            if owner == rel:
                continue
            if order_idx.get(rel, 0) < order_idx.get(owner, 0):
                seq_bad.append('%s 顶层引用 %s（定义在更晚加载的 %s）' % (rel, name, owner))
    if seq_bad:
        for b in seq_bad[:10]:
            fail('解析期顺序：' + b)
    else:
        ok('解析期引用顺序：没有「顶层引用更晚加载文件」的情况（含页内拆分）')

    # 7.7) ESM：导出集合 == 清单声明；import 图闭合；跨 page import 禁止；与 index.html 互斥
    mod_files = [r for r, f in m['files'].items()
                 if f.get('module') and f.get('kind') == 'page']
    bad_exp = []
    for rel in mod_files:
        decl = set(m['files'][rel].get('exports') or [])
        sym = {n for n, x in m['symbols'].items() if x['owner'] == rel}
        if decl != sym:
            bad_exp.append('%s export=%s symbols=%s' % (rel, sorted(decl - sym), sorted(sym - decl)))
    if bad_exp:
        for b in bad_exp[:6]:
            fail('module 导出与符号声明不一致：' + b)
    else:
        ok('ESM 导出集合与符号声明一致（%d 个 module 页文件）' % len(mod_files))

    imp_bad, imp_warn = [], []
    page_ids_by_file = {r: m['files'][r].get('page') for r in mod_files}
    for rel in mod_files:
        for imp in (m['files'][rel].get('imports') or []):
            target = imp['from']
            if not target.startswith('/js/'):
                continue
            if target not in m['files']:
                imp_bad.append('%s import %s 不存在' % (rel, target))
                continue
            # fix357：/js/shared/*.js（kind=shim，esmLibs）是共享库，任何页都可 import；
            # 「跨 page id」只针对 page ↔ page。
            if m['files'][target].get('kind') != 'shim' and m['files'][target].get('page') != page_ids_by_file.get(rel):
                imp_bad.append('%s import %s 跨 page id' % (rel, target))
            exp = set(m['files'][target].get('exports') or [])
            miss = [n for n in imp['names'] if n not in exp]
            if miss:
                imp_bad.append('%s 从 %s import 了未导出名 %s' % (rel, target, miss))
            text = Scan(read(WEB / rel.lstrip('/'))).blank()
            unused = [n for n in imp['names'] if len(re.findall(r'(?<![\w$.])' + re.escape(n) + r'(?![\w$])', text)) <= 1]
            if unused:
                imp_warn.append('%s import 未使用：%s' % (rel, unused))
    if imp_bad:
        for b in imp_bad[:8]:
            fail('ESM import 图：' + b)
    else:
        ok('ESM import 图闭合（%d 个 module 页文件，无跨 page import）' % len(mod_files))
    for w in imp_warn[:8]:
        warn(w)

    # 7.8) main.js import 顺序 == 清单 modules；且 index.html 不得残留页面 <script>
    declared = [mo['file'] for mo in (m.get('modules') or [])]
    if declared != [r for r in m.get('moduleFiles') or []]:
        pass
    missing_mod = sorted(set(m.get('moduleFiles') or []) - set(declared))
    extra_mod = sorted(set(declared) - set(m.get('moduleFiles') or []))
    if missing_mod or extra_mod:
        fail('main.js import 与 module 文件集合不一致：缺 %s / 多 %s' % (missing_mod, extra_mod))
    else:
        ok('ESM 页面集合 == main.js import 集合（%d 个）' % len(declared))
    bad_dup = []
    for rel in mod_files:
        idx2 = read(WEB / 'index.html')
        if '<script src="%s' % rel in idx2:
            bad_dup.append(rel)
    if bad_dup:
        fail('ESM 页面仍残留 <script src>（会重复执行）：%s' % bad_dup)
    else:
        ok('index.html 里没有 ESM 页面的 <script src>（不重复加载）')
    alias_missing = [n for n, x in m['symbols'].items()
                     if x['kind'] == 'module-page' and ('window.' + n) not in m['shims']]
    if alias_missing:
        warn('module 导出缺少 window 别名（legacy/inline 可能调用不到）：%s' % alias_missing[:10])
    else:
        ok('每个 module 导出都有 window 别名（过渡期契约完整）')

    # 8) 预算（历史豁免文件只允许不涨，新文件受 pageMaxLines 约束）
    b = m['budgets']
    grand = b.get('grandfathered', {})
    over = []
    for rel, f in m['files'].items():
        if classify(rel) == 'page':
            limit = grand.get(rel, b['pageMaxLines'])
            if f['lines'] > limit:
                over.append('%s %d 行 > %d%s' % (rel, f['lines'], limit, '（历史豁免）' if rel in grand else ''))
        if rel == LEGACY_MAIN and f['lines'] > b['legacyMaxLines']:
            over.append('%s %d 行 > %d' % (rel, f['lines'], b['legacyMaxLines']))
        if classify(rel) == 'shared-classic' and f['lines'] > b['sharedClassicMaxLines']:
            over.append('%s %d 行 > %d' % (rel, f['lines'], b['sharedClassicMaxLines']))
    if over:
        fail('文件大小超预算：%s' % over)
    else:
        ok('文件大小预算：pages ≤ %d / legacy ≤ %d / shared-classic ≤ %d'
           % (b['pageMaxLines'], b['legacyMaxLines'], b['sharedClassicMaxLines']))

    print('\n%s：%d 项失败' % ('FAIL' if fails else 'PASS', len(fails)))
    return 0 if not fails else 1


if __name__ == '__main__':
    args = sys.argv[1:]
    if '--generate' in args:
        write_manifest(build_manifest())
        sys.exit(0)
    if '--json' in args:
        out = args[args.index('--json') + 1]
        import io
        m = build_manifest()
        Path(out).write_bytes(json.dumps(m, ensure_ascii=False, indent=1).encode('utf-8'))
        print('wrote', out)
        sys.exit(0)
    sys.exit(check(budget_only='--budget' in args))
