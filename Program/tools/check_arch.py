# -*- coding: utf-8 -*-
"""架构检查：分层 + 同层受控 DAG（ARCH-CONTRACT R2/R4）。

用法（Program 目录下）：
    python tools/check_arch.py --tree            # 依赖树 + 违规 + 指标（report-only）
    python tools/check_arch.py --tree --enforce  # 有硬违规时退出码 1（R4 起用于 selftests）
    python tools/check_arch.py --tree --json out.json
    python tools/check_arch.py --gen-edges       # 生成 ARCH-EDGES.md 的初始登记表（现状基线）
    python tools/check_arch.py --interfaces      # R1：kind 对 store 的裸访问面（后续接服务白名单）

分层（层号越小越底层）：
    0 叶子   app/core(/ **) app/runtime.py app/registry.py app/schema.py
    1 存储   app/store/**
    2 服务   app/services.py（R1 才出现）
    3 功能   app/kinds/**
    4 入口   app/webapi/**
    5 启动   server.py

硬规则（--enforce 时 FAIL）：
    1) 任何 import 环（含函数内惰性 import）
    2) 反向依赖：层号大的 import 层号小的（反向）；store 内子层反向同样算
    3) 功能层越权：app/kinds/** 直接 import app.store.** 具体模块（只准 core + services）
    4) 跨 kind 域：一个 kinds 域文件 import 另一个 kinds 域文件（并列功能必须零横向）
    5) 未登记横向边：同层 A→B 的 import 必须在 Program/ARCH-EDGES.md 里登记
    6) 文件超预算：> MAX_LINES（schema 数据表豁免）
指标（只报告）：同层横向边总数、按层的边数、依赖图。
"""
import argparse
import ast
import io
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROG = HERE.parent
MAX_LINES = 800
EXEMPT_LINE_BUDGET = {
    # 数据表：纯声明、无逻辑，不拆
    "app/schema.py": "字段声明数据表（无逻辑，R2a 起豁免）",
    # 功能层超预算：同域 kind 拆分包收益低于 store 层，登记到下一批
    "app/kinds/ammo.py": "26 个 kind 同域（1657 行）；已知超预算，下一批按 ammo/{bullets,belts,weapons,mods} 拆；复查日期 2026-12-19",
    "app/kinds/loadout.py": "12 个 kind 同域（1332 行）；已知超预算，下一批拆分；复查日期 2026-12-19",
    # store 二次拆分（R3b）：本批优先 catalog+misc，其余登记下一批
    "app/store/catalog.py": "R3b-1 目标：拆 catalog/{units,techtree,ammo_lib,media}；复查日期 2026-12-19",
    "app/store/misc.py": "R3b-1 目标：拆 readers/{tank,air} + workdir + 余部；复查日期 2026-12-19",
    "app/store/effects.py": "R3b-2 目标：拆 effects/{read,write,mods}；复查日期 2026-12-19",
    "app/store/install.py": "R3b-2 目标：拆 install/backend/acl/noloadoutbr；复查日期 2026-12-19",
    "app/store/links.py": "R3b-2 目标：拆 links/{weapon,mount,fields}；复查日期 2026-12-19",
}
KIND_DOMAINS = None                              # 从 app/kinds/*.py 自动推断

# store 内部子层（数字越小越底层）；同子层横向需要登记
STORE_SUBLAYER = {
    "paths": 0,
    "effects": 1, "links": 1,
    "catalog": 2, "save": 2, "install": 2, "pending": 2, "misc": 2,
}


def rel(p):
    try:
        return str(p.relative_to(PROG)).replace("\\", "/")
    except ValueError:
        return str(p)


def module_id(relpath):
    """Program 内文件 → 模块 id（app/core.py→app.core；app/core/__init__.py→app.core；server.py→server）"""
    p = relpath[:-3] if relpath.endswith(".py") else relpath
    if p.endswith("/__init__"):
        p = p[:-len("/__init__")]
    return p.replace("/", ".")


def layer_of(mod):
    if mod == "server":
        return 5, None
    if mod.startswith("app.kinds"):
        return 3, mod.split(".")[2] if mod.count(".") >= 2 else None
    if mod.startswith("app.store"):
        parts = mod.split(".")
        sub = parts[2] if len(parts) > 2 else "__init__"
        sub = sub if sub in STORE_SUBLAYER else (sub if sub != "__init__" else "paths")
        return 1, sub
    if mod.startswith("app.webapi"):
        return 4, None
    if mod in ("app.runtime", "app.registry", "app.schema") or mod == "app.core" \
            or mod.startswith("app.core."):
        return 0, None
    if mod == "app.services" or mod.startswith("app.services."):
        return 2, None
    if mod == "app":
        return -1, None          # 包本身（app/__init__.py）不参与依赖
    return 0, None


def iter_py():
    files = [PROG / "server.py"]
    for p in sorted((PROG / "app").rglob("*.py")):
        files.append(p)
    return [f for f in files if f.is_file()]


def resolve_target(mod_id, src_file):
    """把 import 目标模块 id 解析成仓库内文件（不存在返回 None）。"""
    parts = mod_id.split(".")
    base = PROG
    cand = base.joinpath(*parts)
    if cand.with_suffix(".py").is_file():
        return cand.with_suffix(".py")
    if (cand / "__init__.py").is_file():
        return cand / "__init__.py"
    # app.webapi.handlers_get 这类直接模块
    return None


def module_imports(path):
    """返回 [(目标模块 id, 是否函数内惰性 import, 行号)]。相对 import 转成绝对模块 id。"""
    text = io.open(str(path), encoding="utf-8").read()
    tree = ast.parse(text, filename=str(path))
    src_mod = module_id(rel(path))
    pkg = src_mod if path.name == "__init__.py" else src_mod.rsplit(".", 1)[0]
    out = []
    lazy_lines = set()

    def visit(node, lazy):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                visit(child, True)
                continue
            if isinstance(child, (ast.Import, ast.ImportFrom)):
                if isinstance(child, ast.Import):
                    for a in child.names:
                        out.append((a.name, lazy, child.lineno))
                else:
                    if child.level:
                        bits = pkg.split(".")
                        up = child.level - 1
                        base = bits[:len(bits) - up] if up else bits
                        mod = ".".join(base + ([child.module] if child.module else []))
                    else:
                        mod = child.module or ""
                    for a in child.names:
                        target = (mod + "." + a.name) if (mod and a.name != "*") else mod
                        # from x import y：y 可能是子模块也可能是名字；两个都记，解析时取存在的
                        out.append((target, lazy, child.lineno))
                        if mod:
                            out.append((mod, lazy, child.lineno))
                continue
            visit(child, lazy)

    visit(tree, False)
    return out, text


def collect():
    """返回 nodes: {mod: {path, lines, layer, sub}}, edges: {(src,dst): {...}}"""
    nodes = {}
    edges = {}
    for f in iter_py():
        r = rel(f)
        mod = module_id(r)
        lay0, sub0 = layer_of(mod)
        if lay0 < 0:
            continue                      # app/__init__.py 这类包聚合节点不参与依赖图
        lines = io.open(str(f), encoding="utf-8").read().count("\n")
        lay, sub = lay0, sub0
        nodes[mod] = {"path": r, "lines": lines, "layer": lay, "sub": sub}
    for f in iter_py():
        src = module_id(rel(f))
        if src not in nodes:
            continue
        imp, _ = module_imports(f)
        for target, lazy, lineno in imp:
            tgt_path = resolve_target(target, f)
            if tgt_path is None:
                continue
            dst = module_id(rel(tgt_path))
            if dst == src or dst not in nodes:
                continue                  # 仓库外依赖（wtlib/devices/标准库…）不算架构边
            e = edges.setdefault((src, dst), {"lazy": False, "lines": []})
            e["lazy"] = e["lazy"] or lazy
            e["lines"].append(lineno)
    return nodes, edges


def load_registered_edges():
    """ARCH-EDGES.md 里登记的 A -> B 边。"""
    p = PROG / "ARCH-EDGES.md"
    reg = set()
    if p.is_file():
        for line in io.open(str(p), encoding="utf-8"):
            m = re.match(r"\s*[-*]?\s*`?([\w.]+)`?\s*->\s*`?([\w.]+)`?", line)
            if m:
                reg.add((m.group(1), m.group(2)))
    return reg


def find_cycles(edges):
    """返回环（模块 id 列表）；用 DFS 找。"""
    g = defaultdict(set)
    for a, b in edges:
        g[a].add(b)
    WHITE, GREY, BLACK = 0, 1, 2
    color = defaultdict(int)
    stack = []
    cycles = []

    def dfs(u):
        color[u] = GREY
        stack.append(u)
        for v in sorted(g.get(u, ())):
            if color[v] == GREY:
                i = stack.index(v)
                cycles.append(stack[i:] + [v])
            elif color[v] == WHITE:
                dfs(v)
        stack.pop()
        color[u] = BLACK

    for n in sorted(g):
        if color[n] == WHITE:
            dfs(n)
    # 去重
    uniq = []
    seen = set()
    for c in cycles:
        key = tuple(sorted(c))
        if key not in seen:
            seen.add(key)
            uniq.append(c)
    return uniq


def analyze():
    nodes, edges = collect()
    reg = load_registered_edges()
    violations = []

    # 1) 环
    for cyc in find_cycles(edges):
        violations.append(("环", " -> ".join(cyc)))

    # 2/3/4/5
    horizontal = defaultdict(int)
    for (a, b), info in sorted(edges.items()):
        la, sa = layer_of(a)
        lb, sb = layer_of(b)
        nl = "（惰性）" if info["lazy"] else ""
        # 包聚合边（包的 __init__ import 自己的子模块）不算横向：聚合 = 包的职责
        if b.startswith(a + "."):
            continue
        # 反向依赖：下层 import 上层 = 反向
        if la >= 0 and lb >= 0 and la < lb and la not in (-1,):
            violations.append(("反向依赖", "%s → %s（层 %d → 层 %d）%s" % (a, b, la, lb, nl)))
        # store 子层反向
        if la == 1 and lb == 1 and sa is not None and sb is not None \
                and STORE_SUBLAYER.get(sa, 9) > STORE_SUBLAYER.get(sb, 9):
            violations.append(("反向依赖(store 子层)",
                               "%s → %s（%s → %s）%s" % (a, b, sa, sb, nl)))
        # 3) kinds 越权 import store 具体模块
        if la == 3 and b.startswith("app.store"):
            violations.append(("功能层越权", "%s → %s%s" % (a, b, nl)))
        # 4) 跨 kind 域（同一 kinds 包内、兄弟域文件之间）
        if la == 3 and lb == 3 and a != b:
            da = a.split(".")[2] if a.count(".") >= 2 else a
            db = b.split(".")[2] if b.count(".") >= 2 else b
            if da != db:
                violations.append(("跨 kind 域", "%s → %s%s" % (a, b, nl)))
        # 5) 同层横向（不同文件）
        if la == lb and la >= 0 and a != b:
            horizontal[(la, a, b)] += 1
            if (a, b) not in reg:
                violations.append(("未登记横向边", "%s → %s（层 %d）%s" % (a, b, la, nl)))

    # 6) 文件预算
    for mod, info in sorted(nodes.items()):
        if info["path"] in EXEMPT_LINE_BUDGET:
            continue
        if info["lines"] > MAX_LINES:
            violations.append(("文件超预算", "%s（%d 行 > %d）" % (info["path"], info["lines"], MAX_LINES)))
    # 7) 路径深度：app/** 里除 app/core/paths.py 外不得直接用 __file__ 拼 Program 级路径
    #    （历史 P0：阶段 A / R3a 各踩过一次"拆包后 parents[N] 深度错位"，只在运行时暴露）
    for mod, info in sorted(nodes.items()):
        if mod == "app.core.paths" or not mod.startswith("app."):
            continue                      # 仅约束 app/**；server.py 在 Program 根，用它自己的 __file__ 是对的
        try:
            t = ast.parse(io.open(str(PROG / info["path"]), encoding="utf-8").read())
        except SyntaxError:
            continue
        for x in ast.walk(t):
            if isinstance(x, ast.Name) and x.id == "__file__":
                violations.append((
                    "路径深度",
                    "%s:%d 直接用 __file__ 拼路径；请改用 app/core/paths.py 的 PROGRAM_DIR"
                    "（app/** 内禁止自行推导 Program 级路径）" % (info["path"], x.lineno)))
    return nodes, edges, violations, horizontal, reg


def print_tree(nodes, edges, horizontal):
    print("=== 依赖树（分层）===")
    by_layer = defaultdict(list)
    for mod, info in nodes.items():
        by_layer[info["layer"]].append(mod)
    names = {0: "叶子（core/runtime/registry/schema）", 1: "存储（store/**）",
             2: "服务（services）", 3: "功能（kinds/**）", 4: "入口（webapi/**）",
             5: "启动（server.py）"}
    for lay in sorted(by_layer):
        print("层 %s  %s" % (lay, names.get(lay, "")))
        for mod in sorted(by_layer[lay]):
            outs = sorted(b for (a, b) in edges if a == mod)
            ins = sorted(a for (a, b) in edges if b == mod)
            print("  %-34s %4d 行   out:%d in:%d"
                  % (nodes[mod]["path"], nodes[mod]["lines"], len(outs), len(ins)))
    print("\n=== 同层横向边（需在 ARCH-EDGES.md 登记）===")
    for (lay, a, b), n in sorted(horizontal.items()):
        print("  层%d  %s -> %s" % (lay, a, b))
    print("\n=== 依赖边总数 %d（惰性 %d）==="
          % (len(edges), sum(1 for v in edges.values() if v["lazy"])))


def gen_edges(nodes, edges):
    reg = load_registered_edges()
    rows = []
    for (a, b), info in sorted(edges.items()):
        la, _ = layer_of(a)
        lb, _ = layer_of(b)
        if la == lb and la >= 0 and a != b:
            rows.append((a, b, "同层横向（现状基线）"))
    print("# 建议追加到 ARCH-EDGES.md 的登记行（%d 条）：" % len(rows))
    for a, b, why in rows:
        mark = "" if (a, b) in reg else "   ← 尚未登记"
        print("- %s -> %s：%s%s" % (a, b, why, mark))


def main(argv):
    ap = argparse.ArgumentParser(description="架构检查：分层 + 同层受控 DAG")
    ap.add_argument("--tree", action="store_true", help="依赖树 + 违规 + 指标（默认）")
    ap.add_argument("--enforce", action="store_true", help="硬违规时退出码 1")
    ap.add_argument("--json", default="", help="把结果写 JSON")
    ap.add_argument("--gen-edges", action="store_true", help="生成 ARCH-EDGES.md 初始登记行")
    ap.add_argument("--interfaces", action="store_true", help="R1：kind 对 store 的裸访问面")
    args = ap.parse_args(argv[1:])

    nodes, edges, violations, horizontal, reg = analyze()
    if args.interfaces:
        return report_interfaces(args.enforce)
    if args.gen_edges:
        gen_edges(nodes, edges)
        return 0
    if args.tree or not (args.json):
        print_tree(nodes, edges, horizontal)
    print("\n=== 违规（%d）===" % len(violations))
    by_kind = defaultdict(list)
    for kind, detail in violations:
        by_kind[kind].append(detail)
    for kind in sorted(by_kind):
        print("  [%s] %d 条" % (kind, len(by_kind[kind])))
        for d in by_kind[kind]:
            print("     -", d)
    print("\n=== 指标 ===")
    print("  同层横向边：%d 条（已登记 %d）" % (len(horizontal), len(reg)))
    print("  文件预算：max %d 行（豁免：%s）" % (MAX_LINES, ", ".join(sorted(EXEMPT_LINE_BUDGET))))
    if args.json:
        Path(args.json).write_text(json.dumps({
            "nodes": nodes, "edges": {("%s -> %s" % k): v for k, v in edges.items()},
            "violations": [{"kind": k, "detail": d} for k, d in violations],
            "horizontal": ["%s -> %s" % (a, b) for (_, a, b) in horizontal],
            "registered": ["%s -> %s" % x for x in sorted(reg)],
        }, ensure_ascii=False, indent=1), encoding="utf-8")
        print("  JSON → %s" % args.json)
    if args.enforce and violations:
        print("\n[check_arch] FAIL：%d 条硬违规" % len(violations))
        return 1
    print("\n[check_arch] report-only：%d 条违规（--enforce 才算失败）" % len(violations))
    return 0


def report_interfaces(enforce=False):
    """R1：kind 接口面检查（双向）。

    ① 运行期实际访问 ⊆ 已声明：kinds 里除 `_kind_*`（分发互调）外**不允许** `store.<attr>`；
       `svc.<service>.<method>` 用到的服务必须 ⊆ 该 kind 的 `needs`；
    ② 已声明但没用到 → WARN（死声明要清）。
    报告：人数、needs 覆盖、服务成员数。
    """
    SIG_SVC = re.compile(r"^svc\.([a-z]+)\.[a-z0-9_]+$")
    problems = []
    warns = []
    direct_attrs = defaultdict(int)
    svc_used = defaultdict(set)
    needs_of = {}
    n_kind = 0
    for p in sorted((PROG / "app" / "kinds").glob("*.py")):
        if p.name == "__init__.py":
            continue
        tree = ast.parse(io.open(str(p), encoding="utf-8").read())
        for node in tree.body:
            if not isinstance(node, ast.FunctionDef):
                continue
            kind = None
            need = set()
            for deco in node.decorator_list:
                if isinstance(deco, ast.Call) and isinstance(deco.func, ast.Name) \
                        and deco.func.id == "register_kind":
                    kind = ast.literal_eval(deco.args[0])
                    for kw in deco.keywords:
                        if kw.arg == "needs":
                            need = set(ast.literal_eval(kw.value))
            if kind is None:
                continue
            n_kind += 1
            needs_of[kind] = need
            used = set()
            for n in ast.walk(node):
                if isinstance(n, ast.Attribute):
                    # store.<attr>
                    if isinstance(n.value, ast.Name) and n.value.id == "store":
                        direct_attrs[n.attr] += 1
                        if not n.attr.startswith("_kind_"):
                            problems.append(
                                ("store 裸访问", "%s → store.%s（kind=%s）" % (p.name, n.attr, kind)))
                    # svc.<service>.<method>
                    if isinstance(n.value, ast.Attribute) and isinstance(n.value.value, ast.Name) \
                            and n.value.value.id == "svc":
                        used.add(n.value.attr)
            svc_used[kind] = used
            undeclared = used - need
            if undeclared:
                problems.append(("服务未声明",
                                 "kind %s 用了 %s，needs=%s" % (kind, sorted(undeclared), sorted(need))))
            dead = need - used
            if dead:
                warns.append("kind %s：needs 里声明但没用到 %s" % (kind, sorted(dead)))
    print("=== kinds 接口面（R1 收窄后）===")
    print("  kind 函数 %d 个；仍直接访问的 store 属性：%d 种 %d 处（应只剩 _kind_* 互调）"
          % (n_kind, len(direct_attrs), sum(direct_attrs.values())))
    for a, n in sorted(direct_attrs.items(), key=lambda kv: -kv[1]):
        print("    store.%-30s %3d  %s" % (a, n, "（分发互调，允许）" if a.startswith("_kind_") else "← 违规"))
    print("  needs 覆盖检查：%d 个 kind 有声明" % len(needs_of))
    if warns:
        print("  [WARN] 死声明 %d 条（清理）：" % len(warns))
        for w in warns[:20]:
            print("    -", w)
    if problems:
        print("\n[interfaces] 违规 %d 条：" % len(problems))
        for kind, detail in problems[:40]:
            print("  [%s] %s" % (kind, detail))
        if enforce:
            print("[interfaces] FAIL（--enforce）")
            return 1
        print("[interfaces] report-only（--enforce 才算失败）")
        return 0
    print("\n[interfaces] PASS：没有任何 kind 直接访问 store；needs 双向一致")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
