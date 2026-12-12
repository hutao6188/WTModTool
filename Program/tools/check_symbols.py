# -*- coding: utf-8 -*-
"""AST 静态校验：每个模块里的「自由名字」都必须有来源。

为什么不 import 被测代码：server.py / app/** 一旦 import 就会去解析游戏目录、
建缓存、起日志，副作用太大。这里只用 `ast` 走一遍作用域，证明「在模块作用域里
被读到的名字，都确实在模块里绑定了（定义 / 赋值 / import）」，或者它是内建名。

用法（在 Program 目录下）：
    python tools/check_symbols.py                  # 默认检查 server.py + app/**/*.py
    python tools/check_symbols.py 文件或目录 ...    # 指定目标
    python tools/check_symbols.py --verbose        # 打印每个文件的名字统计
    python tools/check_symbols.py --namespace 原server.py [新server.py]
        # 命名空间兼容检查（重构后 server.py 必须仍绑定重构前绑定的全部名字）

退出码：0 = 全部通过；1 = 有未定义名字 / 导入错误 / 命名空间缺失。
只读工具：不写任何文件、不 import 被测模块、只用标准库。

判定口径
--------
* 「来源」= 模块级绑定：def / class / 赋值 / for / with / except / import / 仅由
  `global X` + 赋值产生的绑定（会单独标注，便于 review）。
* 自由名字按 Python 作用域规则解析：函数看不到 class 作用域；`global` / `nonlocal`
  声明生效；推导式与 lambda 是新作用域；海象运算符绑定到最近的非推导式作用域。
* 内建名（含 `__name__` 一类魔法名）不算未定义。
* 相对导入（`from ..core import X`）会解析到实际文件，校验 X 在目标模块里绑定过；
  解析不到的模块（标准库、第三方）只跳过、不报错。
"""

import ast
import builtins
import io
import os
import sys
from pathlib import Path

# ------------------------------------------------------------------ 常量

_BUILTIN_NAMES = frozenset(dir(builtins))
# 运行时由解释器注入、不需要在模块里绑定的名字
_IMPLICIT_NAMES = frozenset({
    "__name__", "__file__", "__doc__", "__package__", "__spec__", "__loader__",
    "__builtins__", "__debug__", "__annotations__", "__class__", "__path__",
    "__dict__", "__qualname__", "__module__", "__wrapped__", "__all__x__",
})
_KNOWN_FREE = _BUILTIN_NAMES | _IMPLICIT_NAMES

# 重构前就存在的历史 bug（不是本次搬家引入的），默认放行但打 [WARN]。
# 加 --strict 时同样判失败。新增条目必须写明原因，不许拿它掩盖搬家的漏导入。
_LEGACY_UNDEFINED = {
    "server.py": {
        "payload": "Handler.do_GET 的 /api/ammo-chain/repair 分支用了只在 do_POST 里"
                   "存在的 payload（历史 bug，GET 该路径必然 NameError→500；"
                   "修不修由 lead 决定，搬家不得顺手改行为）",
    },
    # 阶段 D 把这个分支原样搬进 webapi/handlers_get.py，历史 bug 跟着搬（行为不变）
    "handlers_get.py": {
        "payload": "同上：/api/ammo-chain/repair 分支的历史缺陷，原样保留（GET 必 500）",
    },
}


# ------------------------------------------------------------------ 作用域模型

class _Scope(object):
    """一个 Python 作用域（module / class / function / comprehension）。"""

    __slots__ = ("kind", "bound", "decl_global", "decl_nonlocal")

    def __init__(self, kind):
        self.kind = kind          # 'module' | 'class' | 'function' | 'comp'
        self.bound = set()        # 本作用域内绑定的名字
        self.decl_global = set()  # global 声明
        self.decl_nonlocal = set()  # nonlocal 声明


def _target_names(node, out):
    """收集赋值/for/with 目标里出现的名字（递归解构）。"""
    if isinstance(node, ast.Name):
        out.append(node.id)
    elif isinstance(node, (ast.Tuple, ast.List)):
        for e in node.elts:
            _target_names(e, out)
    elif isinstance(node, ast.Starred):
        _target_names(node.value, out)
    # Attribute / Subscript 目标不是本作用域的绑定


def _pattern_names(node, out):
    """match 语句的模式绑定名。"""
    if isinstance(node, ast.MatchAs):
        if node.name:
            out.append(node.name)
        if node.pattern is not None:
            _pattern_names(node.pattern, out)
    elif isinstance(node, ast.MatchStar):
        if node.name:
            out.append(node.name)
    elif isinstance(node, ast.MatchMapping):
        for k in node.keys:
            pass
        for p in node.patterns:
            _pattern_names(p, out)
        if node.rest:
            out.append(node.rest)
    elif isinstance(node, ast.MatchSequence):
        for p in node.patterns:
            _pattern_names(p, out)
    elif isinstance(node, ast.MatchClass):
        for p in node.patterns:
            _pattern_names(p, out)
        for p in node.kwd_patterns:
            _pattern_names(p, out)
    elif isinstance(node, ast.MatchOr):
        for p in node.patterns:
            _pattern_names(p, out)


def _decl_prepass(stmts, scope):
    """先扫 global / nonlocal 声明（Python 允许声明出现在使用之后，所以先扫一遍）。"""
    for s in stmts:
        if isinstance(s, ast.Global):
            scope.decl_global.update(s.names)
        elif isinstance(s, ast.Nonlocal):
            scope.decl_nonlocal.update(s.names)
        elif isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue                                  # 嵌套作用域不看
        else:
            for field in ("body", "orelse", "finalbody", "cases"):
                sub = getattr(s, field, None)
                if isinstance(sub, list):
                    if field == "cases":
                        for c in sub:
                            _decl_prepass(c.body, scope)
                    else:
                        _decl_prepass(sub, scope)
            if isinstance(s, ast.Try):
                for h in s.handlers:
                    _decl_prepass(h.body, scope)


def _bind_statements(stmts, scope, globals_written):
    """收集本作用域的绑定 + 记录「只靠 global 赋值产生」的模块级名字。"""
    names = []

    def bind(name):
        if name in scope.decl_global:
            globals_written.add(name)
        elif name in scope.decl_nonlocal:
            pass
        else:
            scope.bound.add(name)

    for s in stmts:
        if isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            bind(s.name)
            continue
        if isinstance(s, ast.Assign):
            for t in s.targets:
                names = []
                _target_names(t, names)
                for n in names:
                    bind(n)
        elif isinstance(s, ast.AnnAssign):
            if s.value is not None:
                names = []
                _target_names(s.target, names)
                for n in names:
                    bind(n)
            elif isinstance(s.target, ast.Name):
                pass                     # 只有注解、没有值 → 不产生运行时绑定
        elif isinstance(s, ast.AugAssign):
            names = []
            _target_names(s.target, names)
            for n in names:
                bind(n)
        elif isinstance(s, ast.Import):
            for a in s.names:
                if a.asname:
                    bind(a.asname)
                else:
                    bind(a.name.split(".")[0])
        elif isinstance(s, ast.ImportFrom):
            for a in s.names:
                if a.name == "*":
                    scope.bound.add("*")            # 星号导入：本作用域「来路不明」，宽松放行
                else:
                    bind(a.asname or a.name)
        elif isinstance(s, (ast.For, ast.AsyncFor)):
            names = []
            _target_names(s.target, names)
            for n in names:
                bind(n)
            _bind_statements(s.body, scope, globals_written)
            _bind_statements(s.orelse, scope, globals_written)
        elif isinstance(s, (ast.With, ast.AsyncWith)):
            for it in s.items:
                if it.optional_vars is not None:
                    names = []
                    _target_names(it.optional_vars, names)
                    for n in names:
                        bind(n)
            _bind_statements(s.body, scope, globals_written)
        elif isinstance(s, ast.Try) or type(s).__name__ == "TryStar":
            _bind_statements(s.body, scope, globals_written)
            for h in s.handlers:
                if h.name:
                    bind(h.name)
                _bind_statements(h.body, scope, globals_written)
            _bind_statements(s.orelse, scope, globals_written)
            _bind_statements(s.finalbody, scope, globals_written)
        elif isinstance(s, ast.If):
            _bind_statements(s.body, scope, globals_written)
            _bind_statements(s.orelse, scope, globals_written)
        elif isinstance(s, ast.While):
            _bind_statements(s.body, scope, globals_written)
            _bind_statements(s.orelse, scope, globals_written)
        elif isinstance(s, ast.Match):
            for c in s.cases:
                names = []
                _pattern_names(c.pattern, names)
                for n in names:
                    bind(n)
                _bind_statements(c.body, scope, globals_written)


class _Walker(object):
    """按作用域走查 AST，收集「解析到模块作用域」的名字引用。"""

    def __init__(self, module_scope):
        self.stack = [module_scope]
        self.refs = []              # [(name, lineno)]
        self.globals_written = set()
        self.module_scope = module_scope

    # ---------------------------------------------------- 解析
    def _resolve(self, name):
        stack = self.stack
        last = len(stack) - 1
        for i in range(last, -1, -1):
            sc = stack[i]
            if name in sc.decl_global:
                return "global"
            if name in sc.decl_nonlocal:
                return "nonlocal"
            if name in sc.bound:
                return "local"
            if sc.kind == "class" and i != last:
                continue     # 嵌套函数看不到 class 作用域
        return "global"

    def _ref(self, name, lineno):
        if name in _KNOWN_FREE:
            return
        if self._resolve(name) in ("global", "nonlocal"):
            self.refs.append((name, lineno))

    # ---------------------------------------------------- 入口
    def walk_module(self, body):
        scope = self.module_scope
        _decl_prepass(body, scope)
        _bind_statements(body, scope, self.globals_written)
        self._statements(body)
        # 模块级 `global` 声明（语法上允许，但没意义）
        return self.refs

    # ---------------------------------------------------- 语句
    def _statements(self, stmts):
        for s in stmts:
            self._statement(s)

    def _statement(self, s):
        if isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef)):
            self._function_outer(s)
            scope = _Scope("function")
            for a in self._all_args(s.args):
                scope.bound.add(a.arg)
                if a.annotation is not None:
                    self._expr(a.annotation)     # 注解在定义处（外层作用域）求值
            self.stack.append(scope)
            _decl_prepass(s.body, scope)
            _bind_statements(s.body, scope, self.globals_written)
            self._statements(s.body)
            self.stack.pop()
        elif isinstance(s, ast.ClassDef):
            for d in s.decorator_list:
                self._expr(d)
            for b in s.bases:
                self._expr(b)
            for k in s.keywords:
                self._expr(k.value)
            scope = _Scope("class")
            self.stack.append(scope)
            _decl_prepass(s.body, scope)
            _bind_statements(s.body, scope, self.globals_written)
            self._statements(s.body)
            self.stack.pop()
        elif isinstance(s, ast.Assign):
            self._expr(s.value)
            for t in s.targets:
                self._expr_target(t)
        elif isinstance(s, ast.AnnAssign):
            if s.value is not None:
                self._expr(s.value)
            self._expr_target(s.target)
            if s.annotation is not None:
                self._expr(s.annotation)
        elif isinstance(s, ast.AugAssign):
            self._expr(s.value)
            self._expr_target(s.target)
        elif isinstance(s, ast.Expr):
            self._expr(s.value)
        elif isinstance(s, ast.Return):
            if s.value is not None:
                self._expr(s.value)
        elif isinstance(s, ast.Raise):
            if s.exc is not None:
                self._expr(s.exc)
            if s.cause is not None:
                self._expr(s.cause)
        elif isinstance(s, (ast.For, ast.AsyncFor)):
            self._expr(s.iter)
            self._expr_target(s.target)
            self._statements(s.body)
            self._statements(s.orelse)
        elif isinstance(s, (ast.While,)):
            self._expr(s.test)
            self._statements(s.body)
            self._statements(s.orelse)
        elif isinstance(s, ast.If):
            self._expr(s.test)
            self._statements(s.body)
            self._statements(s.orelse)
        elif isinstance(s, (ast.With, ast.AsyncWith)):
            for it in s.items:
                self._expr(it.context_expr)
                if it.optional_vars is not None:
                    self._expr_target(it.optional_vars)
            self._statements(s.body)
        elif isinstance(s, ast.Try) or type(s).__name__ == "TryStar":
            self._statements(s.body)
            for h in s.handlers:
                if h.type is not None:
                    self._expr(h.type)
                self._statements(h.body)
            self._statements(s.orelse)
            self._statements(s.finalbody)
        elif isinstance(s, ast.Match):
            self._expr(s.subject)
            for c in s.cases:
                self._statements(c.body)
        elif isinstance(s, ast.Assert):
            self._expr(s.test)
            if s.msg is not None:
                self._expr(s.msg)
        elif isinstance(s, ast.Delete):
            for t in s.targets:
                self._expr_target(t)
        # Global / Nonlocal / Pass / Break / Continue / Import：无表达式
        elif isinstance(s, (ast.Import, ast.ImportFrom)):
            pass
        elif isinstance(s, ast.Raise):     # 兜底（已在上面）
            pass

    def _function_outer(self, s):
        """装饰器、默认值、返回注解、参数注解都在「外层」求值。"""
        for d in s.decorator_list:
            self._expr(d)
        for d in s.args.defaults:
            self._expr(d)
        for d in s.args.kw_defaults:
            if d is not None:
                self._expr(d)
        for a in self._all_args(s.args):
            if a.annotation is not None:
                self._expr(a.annotation)
        if s.returns is not None:
            self._expr(s.returns)

    @staticmethod
    def _all_args(args):
        out = list(args.posonlyargs) + list(args.args) + list(args.kwonlyargs)
        if args.vararg is not None:
            out.append(args.vararg)
        if args.kwarg is not None:
            out.append(args.kwarg)
        return out

    # ---------------------------------------------------- 表达式
    def _expr_target(self, node):
        """赋值目标的「子表达式」仍会被读取（a[i] = v → 读 a、i）。"""
        if isinstance(node, ast.Name):
            return                                    # 纯名字：写，不读
        if isinstance(node, (ast.Tuple, ast.List)):
            for e in node.elts:
                self._expr_target(e)
        elif isinstance(node, ast.Starred):
            self._expr_target(node.value)
        elif isinstance(node, ast.Attribute):
            self._expr(node.value)
        elif isinstance(node, ast.Subscript):
            self._expr(node.value)
            self._expr(node.slice)
        else:
            self._expr(node)

    def _expr(self, node):
        if node is None:
            return
        if isinstance(node, ast.Name):
            if isinstance(node.ctx, ast.Load):
                self._ref(node.id, node.lineno)
            return
        if isinstance(node, ast.NamedExpr):
            self._expr(node.value)
            target = None
            for sc in reversed(self.stack):
                if sc.kind != "comp":
                    target = sc
                    break
            if target is not None and isinstance(node.target, ast.Name):
                target.bound.add(node.target.id)
            return
        if isinstance(node, (ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)):
            self._comprehension(node)
            return
        if isinstance(node, ast.Lambda):
            for d in node.args.defaults:
                self._expr(d)
            for d in node.args.kw_defaults:
                if d is not None:
                    self._expr(d)
            scope = _Scope("function")
            for a in self._all_args(node.args):
                scope.bound.add(a.arg)
            self.stack.append(scope)
            self._expr(node.body)
            self.stack.pop()
            return
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.expr):
                self._expr(child)
            elif isinstance(child, ast.keyword):
                self._expr(child.value)
            elif isinstance(child, (ast.comprehension, ast.arguments, ast.arg)):
                continue

    def _comprehension(self, node):
        scope = _Scope("comp")
        gens = node.generators
        # 第一个 for 的 iter 在外层求值；其余在外层依次求值后再进 comp 作用域
        self._expr(gens[0].iter)
        self.stack.append(scope)
        for i, g in enumerate(gens):
            if i > 0:
                self._expr(g.iter)
            names = []
            _target_names(g.target, names)
            scope.bound.update(names)
            for cond in g.ifs:
                self._expr(cond)
        if isinstance(node, ast.DictComp):
            self._expr(node.key)
            self._expr(node.value)
        else:
            self._expr(node.elt)
        self.stack.pop()


# ------------------------------------------------------------------ 模块级绑定

def _unconditional_binding_names(node):
    """单条顶层语句「一定会绑定」的名字（用于命名空间兼容检查 / 安全 re-export）。

    与 _bind_statements 不同：这里要排除「只在 except/失败分支里绑定」的名字，
    否则生成 `from x import 名字` 会在正常路径上 ImportError。
    """
    out = set()
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        for a in node.names:
            if a.name == "*":
                continue
            out.add(a.asname or a.name.split(".")[0])
    elif isinstance(node, ast.Assign):
        names = []
        for t in node.targets:
            _target_names(t, names)
        out.update(names)
    elif isinstance(node, ast.AnnAssign):
        if node.value is not None:
            names = []
            _target_names(node.target, names)
            out.update(names)
    elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        out.add(node.name)
    return out


def _terminates(stmts):
    """这段语句是否必然非正常结束（raise / return / sys.exit / os._exit）。"""
    if not stmts:
        return False
    last = stmts[-1]
    if isinstance(last, (ast.Raise, ast.Return, ast.Continue, ast.Break)):
        return True
    if isinstance(last, ast.Expr) and isinstance(last.value, ast.Call):
        f = last.value.func
        if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name):
            if (f.value.id, f.attr) in {("sys", "exit"), ("os", "_exit"), ("os", "exit")}:
                return True
    return False


def _handler_binding_names(handler):
    out = set()
    if handler.name:
        out.add(handler.name)
    for s in handler.body:
        out |= _unconditional_binding_names(s)
    return out


def guaranteed_bindings(tree):
    """模块「正常执行路径」上一定会绑定的名字集合（静态、保守）。"""
    out = set()
    for node in tree.body:
        out |= _guaranteed_of(node)
    return out


def _guaranteed_of(node):
    base = _unconditional_binding_names(node)
    if isinstance(node, ast.Try) or type(node).__name__ == "TryStar":
        body_names = set()
        for s in node.body:
            body_names |= _guaranteed_of(s)
        if node.handlers:
            keep = set()
            for name in body_names:
                ok = True
                for h in node.handlers:
                    if _terminates(h.body):
                        continue
                    if name not in _handler_binding_names(h):
                        ok = False
                        break
                if ok:
                    keep.add(name)
            body_names = keep
        for s in node.finalbody:
            body_names |= _guaranteed_of(s)
        return body_names
    if isinstance(node, ast.If):
        a, b = set(), set()
        for s in node.body:
            a |= _guaranteed_of(s)
        for s in node.orelse:
            b |= _guaranteed_of(s)
        return a & b if node.orelse else set()
    if isinstance(node, (ast.For, ast.AsyncFor, ast.While)):
        return set()
    if isinstance(node, (ast.With, ast.AsyncWith)):
        return set()
    return base


# ------------------------------------------------------------------ 文件分析

def read_source(path):
    with io.open(str(path), "r", encoding="utf-8") as f:
        return f.read()


_MODNAME_CACHE = {}
_MODNAME_BUSY = set()


def _importable_module_file(parts, level, cur_path):
    """把 import 目标解析成仓库内实际文件；解析不到（标准库/第三方）返回 None。"""
    cur = Path(cur_path).resolve()
    if level > 0:
        base = cur.parent
        for _ in range(level - 1):
            base = base.parent
        cand = base.joinpath(*parts) if parts else base
        for c in (cand.with_suffix(".py"), cand / "__init__.py"):
            if c.is_file():
                return c
        return None
    # 绝对导入：只在本文件所在目录往上的有限层里找仓库内模块，找不到就当外部依赖
    base = cur.parent
    for _ in range(4):
        cand = base.joinpath(*parts)
        for c in (cand.with_suffix(".py"), cand / "__init__.py"):
            if c.is_file():
                return c
        if base.parent == base:
            break
        base = base.parent
    return None


def module_binding_names(path):
    """模块顶层可被 import 的名字（静态；含条件分支里绑定的名字）。"""
    key = str(Path(path).resolve())
    if key in _MODNAME_CACHE:
        return _MODNAME_CACHE[key]
    if key in _MODNAME_BUSY:
        return set()
    _MODNAME_BUSY.add(key)
    try:
        tree = ast.parse(read_source(path), filename=key)
    except SyntaxError:
        _MODNAME_BUSY.discard(key)
        return set()
    scope = _Scope("module")
    written = set()
    _decl_prepass(tree.body, scope)
    _bind_statements(tree.body, scope, written)
    names = set(scope.bound) | written
    _MODNAME_BUSY.discard(key)
    _MODNAME_CACHE[key] = names
    return names


def analyze_source(src, filename="<source>", check_imports=False):
    """内存里的一段源码的未定义名字分析（不给路径就不做 import 存在性校验）。"""
    tree = ast.parse(src, filename=filename)
    scope = _Scope("module")
    walker = _Walker(scope)
    walker.walk_module(tree.body)

    sources = set(scope.bound) | walker.globals_written
    star = "*" in sources
    undefined = []
    for name, lineno in walker.refs:
        if name in sources or star:
            continue
        undefined.append((name, lineno))
    dedup = {}
    for name, lineno in undefined:
        if name not in dedup or lineno < dedup[name]:
            dedup[name] = lineno
    undefined = sorted(dedup.items(), key=lambda kv: (kv[1], kv[0]))

    stats = {
        "lines": src.count("\n") + (0 if src.endswith("\n") else 1),
        "module_bindings": len(sources),
        "global_refs": len(walker.refs),
        "globals_written": sorted(walker.globals_written),
        "undefined": undefined,
    }
    return undefined, [], stats


def analyze_file(path, check_imports=True):
    """返回 (未定义名字 [(name, line)], 导入问题 [str], 统计 dict)。"""
    path = Path(path)
    src = read_source(path)
    undefined, _, stats = analyze_source(src, filename=str(path))
    import_problems = _check_imports(ast.parse(src, filename=str(path)), path) \
        if check_imports else []
    stats["undefined"] = undefined
    return undefined, import_problems, stats


def _check_imports(tree, path):
    problems = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.ImportFrom):
            continue
        if node.level == 0 and not node.module:
            continue
        parts = node.module.split(".") if node.module else []
        target = _importable_module_file(parts, node.level, path)
        if target is None:
            continue
        if not parts:
            continue          # from . import x（x 是子模块）不校验
        avail = module_binding_names(target)
        if "*" in avail:
            continue
        pkg_dir = target.parent if target.name == "__init__.py" else None
        for a in node.names:
            if a.name == "*":
                continue
            if a.name in avail:
                continue
            # from 包里 import 子模块（from app import runtime）也是合法的
            if pkg_dir is not None:
                sub = pkg_dir / (a.name + ".py")
                subpkg = pkg_dir / a.name / "__init__.py"
                if sub.is_file() or subpkg.is_file():
                    continue
            problems.append(
                "L%d: from %s import %s —— 目标模块 %s 里没有这个名字"
                % (node.lineno, node.module or ".", a.name,
                   Path(target).relative_to(Path(target).anchor)))
    return problems


def module_dependencies(source_text, mode="module", filename="<fragment>"):
    """片段级依赖分析（给 split_backend.py 用，决定要 from ...core import 哪些名字）。

    参数 mode：
      * "module"  —— 片段是模块级语句（0 缩进）
      * "method"  —— 片段是 class 体里的方法（4 缩进），内部自动包一层 class
    返回 {名字: 首次出现行号}，行号相对片段第 1 行；只列出「片段自己没定义、
    需要外部提供」的名字（内建名不算）。`global X` 声明的名字一律算依赖：
    片段搬走后它的读写必须落到目标模块，不能各自复制一份。
    """
    if mode == "method":
        text = "class _WTSplitProbe:\n" + source_text
        offset = 1
    else:
        text = source_text
        offset = 0
    tree = ast.parse(text, filename=filename)
    scope = _Scope("module")
    walker = _Walker(scope)
    walker.walk_module(tree.body)
    provided = set(scope.bound)          # 注意：不含 globals_written（global 写=外部共享状态）
    deps = {}
    for name, lineno in walker.refs:
        if name in provided:
            continue
        rel = lineno - offset
        if name not in deps or rel < deps[name]:
            deps[name] = rel
    return deps


def module_dependencies_of_file(path):
    """整文件版本的依赖（= 外部名：既不在本模块绑定、也不是内建）。"""
    path = Path(path)
    tree = ast.parse(read_source(path), filename=str(path))
    scope = _Scope("module")
    walker = _Walker(scope)
    walker.walk_module(tree.body)
    provided = set(scope.bound)
    deps = {}
    for name, lineno in walker.refs:
        if name in provided:
            continue
        if name not in deps or lineno < deps[name]:
            deps[name] = lineno
    return deps


# ------------------------------------------------------------------ CLI

def _default_targets(prog):
    out = []
    server = prog / "server.py"
    if server.is_file():
        out.append(server)
    app = prog / "app"
    if app.is_dir():
        out.extend(sorted(app.rglob("*.py")))
    return out


def _expand_targets(args, prog):
    paths = []
    for a in args:
        p = Path(a)
        if not p.is_absolute():
            p = (Path.cwd() / p)
        if p.is_dir():
            paths.extend(sorted(p.rglob("*.py")))
        elif p.is_file():
            paths.append(p)
        else:
            raise SystemExit("找不到目标：%s" % a)
    return paths


def main(argv):
    prog_root = Path(__file__).resolve().parent.parent
    verbose = "--verbose" in argv
    strict = "--strict" in argv
    if "--namespace" in argv:
        i = argv.index("--namespace")
        rest = [a for a in argv[i + 1:] if not a.startswith("--")]
        if not rest:
            old = prog_root / "server.py"
            new = old
        else:
            old = Path(rest[0])
            new = Path(rest[1]) if len(rest) > 1 else Path(rest[0])
        return _namespace_check(old, new)

    args = [a for a in argv[1:] if not a.startswith("--")]
    targets = _expand_targets(args, prog_root) if args else _default_targets(prog_root)
    if not targets:
        print("[check_symbols] 没有可检查的文件（Program/server.py 与 Program/app/ 都不存在）")
        return 0

    bad = 0
    legacy_seen = 0
    for path in targets:
        label = os.path.relpath(str(path), str(prog_root))
        try:
            undefined, import_problems, stats = analyze_file(path)
        except SyntaxError as e:
            print("[FAIL] %s 语法错误：%s" % (path, e))
            bad += 1
            continue
        if verbose:
            print("[ .. ] %-40s 行=%d 绑定=%d 外部名=%d" % (
                label, stats["lines"], stats["module_bindings"], stats["global_refs"]))
        allow = {} if strict else _LEGACY_UNDEFINED.get(Path(path).name, {})
        still = []
        for name, lineno in undefined:
            if name in allow:
                legacy_seen += 1
                print("[WARN] %s L%d 未定义 %s —— 历史遗留，已放行（%s）"
                      % (label, lineno, name, allow[name]))
            else:
                still.append((name, lineno))
        undefined = still
        if undefined or import_problems:
            bad += 1
            print("[FAIL] %s" % label)
            if undefined:
                print("       未定义自由名字（%d）：" % len(undefined))
                for name, lineno in undefined:
                    print("         - %-32s 首次出现 L%d" % (name, lineno))
            if import_problems:
                print("       import 问题（%d）：" % len(import_problems))
                for msg in import_problems:
                    print("         - %s" % msg)
        elif verbose:
            print("[ OK ] %s" % label)

    if bad:
        print("\n[check_symbols] 失败：%d 个文件有问题" % bad)
        return 1
    print("[check_symbols] 通过：%d 个文件，全部自由名字都有来源"
          "（历史遗留放行 %d 处）" % (len(targets), legacy_seen))
    if verbose:
        for path in targets:
            _, _, stats = analyze_file(path)
            if stats["globals_written"]:
                print("  %s：仅靠 global 赋值产生的模块级名字 %s"
                      % (os.path.relpath(str(path), str(prog_root)),
                         stats["globals_written"]))
    return 0


def _namespace_check(old_path, new_path):
    """重构后模块必须仍绑定重构前绑定的全部名字（只增不减）。"""
    old_path, new_path = Path(old_path), Path(new_path)
    try:
        old_tree = ast.parse(read_source(old_path), filename=str(old_path))
        new_tree = ast.parse(read_source(new_path), filename=str(new_path))
    except SyntaxError as e:
        print("[namespace] 语法错误：%s" % e)
        return 1
    old_names = guaranteed_bindings(old_tree)
    new_names = _namespace_bindings(new_tree)
    missing = sorted(old_names - new_names)
    print("[namespace] 旧模块保证绑定 %d 个名字；新模块 %d 个" % (len(old_names), len(new_names)))
    if missing:
        print("[namespace] FAIL：新模块缺少 %d 个名字（import server 后不再可用）：" % len(missing))
        for n in missing:
            print("  - %s" % n)
        return 1
    print("[namespace] 通过：旧名字全部保留（只增不减）")
    return 0


def _namespace_bindings(tree):
    """新模块的名字集合：保证绑定 + 本文件里 from/import 绑定的名字（含条件导入）。"""
    names = set()
    scope = _Scope("module")
    written = set()
    _decl_prepass(tree.body, scope)
    _bind_statements(tree.body, scope, written)
    names |= scope.bound | written
    names |= guaranteed_bindings(tree)
    return names


if __name__ == "__main__":
    sys.exit(main(sys.argv))
