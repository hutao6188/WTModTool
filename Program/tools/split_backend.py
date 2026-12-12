# -*- coding: utf-8 -*-
"""后端抽取工具：把 server.py 的模块级内容 / kind 方法 / Store 方法机械搬到 Program/app/。

设计原则（ARCH-CONTRACT §4 §5）
------------------------------
* **只搬家**：按 ast 行区间原样切片（保留注释与空行）。kind 方法只做两处必要改写：
  `self` → `store`（按 AST 偏移改名，绝不碰字符串）与加 `@register_kind(...)` 装饰器。
* **先看后写**：`--check` / `--dry-run` 先跑完整校验（ast.parse + 符号完整 + 命名空间
  兼容 + 计数对账），失败不落盘；写盘前再 ast.parse 一遍所有新内容。
* **幂等**：搬运以「server.py 里现在还剩什么」为准。第二次执行就是 0 搬运、不写文件。
* 生成的每个文件头：`# -*- coding: utf-8 -*-` + 中文 docstring + 按自由名字生成的
  **显式** `from ..core import (...)`（不用 `import *`）。

用法
----
    python tools/split_backend.py --check                     # 只对账，不写盘
    python tools/split_backend.py --phase A --dry-run         # 打印阶段 A 计划
    python tools/split_backend.py --phase A                   # 执行阶段 A（写盘）
    python tools/split_backend.py --phase B --domain ammo     # 搬一个 kind 域
    python tools/split_backend.py --phase B --all             # 搬全部 kind 域
    python tools/split_backend.py --phase C --domain paths    # 搬一个 mixin 域
    python tools/split_backend.py --all --dry-run --root <临时目录>
        # 在临时目录里完整跑一遍 A+B+C（先复制 Program/server.py 与 app/），用于验证

安全：`--check` / `--dry-run` 命中 Program 目录时**绝不写盘**；写盘前逐文件 ast.parse，
任一失败则一个文件都不写。只用标准库、只读游戏目录、不做 git 操作。
"""

import argparse
import ast
import builtins
import io
import os
import re
import shutil
import sys
from collections import defaultdict
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))
import check_symbols as CS          # 同目录工具：自由名字/依赖分析

PROG = _HERE.parent                 # Program 目录
SERVER = PROG / "server.py"
APP = PROG / "app"
ENCODING_LINE = "# -*- coding: utf-8 -*-"
MARK = "# [split_backend]"
IMPORT_MARK = MARK + " 阶段 A：app.core 导入（自动生成，勿手改）"
COMPAT_MARK = MARK + " 兼容导出：保持 server.<名字> 可用（selftest 依赖，只增不减）"
SHIM_MARK = MARK + " 迁移期适配：已搬到 app/kinds/* 的 kind 挂回 Store"
INJECT_MARK = MARK + " 运行期单例注入"

# 必须留在 server.py 的模块级名字（引用 STORE/PORT/Handler 的入口 + Store/Handler 本体）
KEEP_MODULE_FUNCS = {"already_running", "main"}
KEEP_MODULE_CLASSES = {"Store", "Handler"}
# 模块级「绑定这些名字的语句」必须留在 server.py（STORE = Store() 依赖 class Store）
KEEP_MODULE_BINDINGS = {"STORE"}

# kind 域（顺序即注册顺序，固定；见 ARCH-CONTRACT §1）
DOMAINS = ["ammo", "weapon", "armor", "engine", "aero", "electronics",
           "smoke", "loadout", "economy", "crossnation", "custom", "misc"]

# 89 个 kind → 域（全量、显式；manifest 直接由它生成）
KIND_DOMAINS = {
    "ammo": (
        "ammo_count", "ammo_unlock", "ammo_variant_add", "ammo_variant_remove",
        "belt_mag", "belt_remove", "new_belt", "weapon_mag", "sum_weapons",
        "bullet", "bullet_add", "bullet_mult", "bullet_remove", "new_bullet",
        "vehicle_bullets", "revert_ammo_count", "stowage_ammo",
        "countermeasure", "cm_kit", "rocket", "bomb", "seeker", "seeker_detail",
        "dart_pen", "explosive_type", "guidance_convert",
    ),
    "weapon": (
        "turret", "weapon_pitch", "weapon_reload", "gun_dispersion",
        "ballistic_flag", "revert_weapon", "overheat", "ref_weapon_dragcx",
    ),
    "armor": (
        "armor", "armor_group", "armorclass_mix", "era_batch", "era_armor_decor",
        "air_part", "aps",
    ),
    "engine": ("engine", "air_engine", "air_tw", "air_fuel", "bulk_power", "transmission"),
    "aero": ("air_simple", "air_aero", "air_autotune", "air_material", "container_dragcx"),
    "electronics": (
        "radar_field", "radar_simple", "avionics", "electronics", "devices",
        "device_restore", "optics", "sensors_restore",
    ),
    "smoke": ("smoke_grenade", "smoke_cannon", "smoke_engine"),
    "loadout": (
        "hardpoint_add_ammo", "hardpoint_remove_ammo", "hardpoint_replace",
        "hardpoint_set_emitter", "loadout_limit", "nest_rack", "payload",
        "preset_group_new", "preset_group_remove", "preset_group_link",
        "preset_group_set_ammo", "rack_set_ammo",
    ),
    "economy": (
        "br", "vehicle_economy", "tech_tree_add", "tech_tree_remove",
        "change_country", "change_country_restore",
    ),
    "crossnation": ("cross_nation_copy", "cross_nation_fix_tree", "cross_nation_remove"),
    "custom": ("custom_weapon", "custom_weapon_remove", "restore_vehicle"),
    "misc": ("crew_repair", "unset_leaf"),
}

# mixin 域（阶段 C；顺序即 Store 的基类顺序）
MIXIN_DOMAINS = ["paths", "effects", "links", "save", "install", "catalog", "pending", "misc"]

# 阶段 C 分类：有序规则（先匹配者胜），未命中归 misc。这是**初稿**，改名/挪域改这张表即可。
MIXIN_RULES = [
    ("pending", re.compile(r"pending|_snapshot_units_before_edit|_diff_section|"
                           r"_tree_diff_count|_revert_row|_restore_source_defs")),
    ("install", re.compile(r"install|acl|noloadoutbr|backend|repair|sync|rebuild|boot|"
                           r"_reopen|_restore_pkgs|^_restore_aces|aces_fix|_warm$")),
    ("paths", re.compile(r"path|_rel$|_rel_|dir$|_dir|_files$|file$|pkg|packages|member|"
                         r"save_dir|_unit_tree|_load_|_read_")),
    ("effects", re.compile(r"effect|override|_mod_|mods?_|enabled_mods|_set_mod|"
                           r"weapon_effect")),
    ("links", re.compile(r"link|group|field|slot|mount|hardpoint|_belt|_gun|stowage|"
                         r"bullet|weapon|selector|_walk_targets|_set_field")),
    ("save", re.compile(r"apply|write|flush|_save|_cross_save|_store|commit")),
    ("catalog", re.compile(r"catalog|unit|techtree|shop|unittag|wpcost|country|flag|icon|"
                           r"image|ammo|armor_material|br")),
]
MIXIN_OVERRIDES = {
    # 名字里看不出域的方法，手工钉死（阶段 C 前可继续补）
    "_apply_one": "save",
    "apply": "save",
    "boot": "install",
    "status": "install",
    "touched_groups": "links",
    "write_with_effects": "effects",
    "overrides_of": "effects",
    "effective": "effects",
    "unit_rel": "paths",
    "unit_name": "catalog",
    "wpcost_key": "catalog",
}


class SplitError(Exception):
    """搬运前置条件不满足：一律不落盘。"""


# ==================================================================== 行/文本工具

def read_text(path):
    with io.open(str(path), "r", encoding="utf-8", newline="") as f:
        return f.read()


def normalize_newlines(text):
    return text.replace("\r\n", "\n").replace("\r", "\n")


def lines_of(text):
    return normalize_newlines(text).split("\n")


def text_of(lines):
    t = "\n".join(lines)
    if t and not t.endswith("\n"):
        t += "\n"
    return t


def protected_lines(tree):
    """多行字符串字面量「续行」覆盖的行（0 基）。

    只保护续行、不保护起始行：起始行的缩进是**代码缩进**（可以重排），而续行的
    缩进是**字符串内容**（重排就改了字面量，等于改行为）。这样既能把方法体缩进从
    8 重排到 4，又能保证两个三引号之间的每个字节不变。
    """
    out = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) \
                and n.end_lineno and n.end_lineno > n.lineno:
            for ln in range(n.lineno + 1, n.end_lineno + 1):
                out.add(ln - 1)
    return out


def node_span(node, lines, protected):
    """node 的行区间 [start0, end0)（0 基半开），并把属于它的注释一起带上。

    两类注释都带走：
    1. 紧贴 def/语句上方的注释块（中间没有空行）；
    2. 段落标题：上方先隔了空行、再往上是注释块，且注释块之前是空行或文件开头。
       不带走的话，搬完后 server.py 里会飘着一堆指向已搬走代码的孤立标题。
    """
    start = node.lineno - 1
    # 装饰器行的 lineno 比 def 早（@staticmethod 等），必须一起带走，否则会留下孤立装饰器
    for d in getattr(node, "decorator_list", []) or []:
        start = min(start, d.lineno - 1)
    end = node.end_lineno
    i = start
    while i > 0:
        idx = i - 1
        if idx in protected:
            break
        s = lines[idx].strip()
        if not s or not s.startswith("#"):
            break
        i -= 1
    if i == start:                       # 没有紧贴的注释 → 试试段落标题
        k = i
        while k > 0 and lines[k - 1].strip() == "":
            k -= 1
        if k < i:                        # 确实隔着至少一个空行
            m = k
            while m > 0 and lines[m - 1].strip().startswith("#") and (m - 1) not in protected:
                m -= 1
            if m < k and (m == 0 or lines[m - 1].strip() == ""):
                i = m
    return i, end


def top_binding_names(node):
    """一条模块级语句「静态绑定」的全部名字（递归进 Try/If/For/With，不进口函数/类体）。"""
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return {node.name}          # 类体/函数体里的名字不是模块级绑定
    names = set()
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        for a in node.names:
            if a.name == "*":
                continue
            names.add(a.asname or a.name.split(".")[0])
        return names
    names |= CS._unconditional_binding_names(node)
    for field in ("body", "orelse", "finalbody"):
        sub = getattr(node, field, None)
        if isinstance(sub, list):
            for s in sub:
                names |= top_binding_names(s)
    if isinstance(node, ast.Try):
        for h in node.handlers:
            if h.name:
                names.add(h.name)
            for s in h.body:
                names |= top_binding_names(s)
    if isinstance(node, ast.Match):
        for c in node.cases:
            for s in c.body:
                names |= top_binding_names(s)
    return names


def guaranteed_names(node):
    """一条模块级语句「正常路径上一定绑定」的名字（用于安全 re-export）。"""
    return set(CS._guaranteed_of(node))


def rebase(lines, edits, inserts):
    """按 edits（[start,end) 替换/删除）与 inserts（在某行前插入）重建行列表。"""
    starts = {}
    for s, e, new in edits:
        if s in starts:
            raise SplitError("行区间重叠：%d" % s)
        starts[s] = (e, new)
    out = []
    i = 0
    n = len(lines)
    while i < n:
        if i in inserts:
            out.extend(inserts[i])
        if i in starts:
            e, new = starts[i]
            out.extend(new)
            i = e
            continue
        out.append(lines[i])
        i += 1
    if n in inserts:
        out.extend(inserts[n])
    return out


def dedent_block(raw, protected_rel, n=4):
    """整体去掉 n 个空格缩进；多行字符串内部的行保持原样（否则会改字符串内容）。"""
    pad = " " * n
    out = []
    for k, ln in enumerate(raw):
        rel = k + 1
        if rel in protected_rel:
            out.append(ln)
        elif ln.startswith(pad):
            out.append(ln[n:])
        elif ln.strip() == "":
            out.append(ln)
        else:
            raise SplitError("无法重排缩进（行不以 %d 空格开头）：%r" % (n, ln))
    return out


def rename_names(text, mapping):
    """按 ast 的 UTF-8 字节偏移改标识符名（只改 Name 节点，绝不碰字符串/注释）。"""
    tree = ast.parse(text)
    per_line = defaultdict(list)
    for n in ast.walk(tree):
        if isinstance(n, ast.Name) and n.id in mapping:
            per_line[n.lineno].append((n.col_offset, n.end_col_offset, mapping[n.id]))
    lines = text.split("\n")
    for lineno, edits in per_line.items():
        raw = lines[lineno - 1].encode("utf-8")
        for start, end, new in sorted(edits, reverse=True):
            raw = raw[:start] + new.encode("utf-8") + raw[end:]
        lines[lineno - 1] = raw.decode("utf-8")
    return "\n".join(lines)


def tidy_blank_lines(lines, protected):
    """把 3 行以上连续空行压成 2 行（不动多行字符串内部）。"""
    out = []
    blank = 0
    for idx, ln in enumerate(lines):
        if idx in protected:
            out.append(ln)
            blank = 0
            continue
        if ln.strip() == "":
            blank += 1
            if blank > 2:
                continue
        else:
            blank = 0
        out.append(ln)
    return out


# ==================================================================== 工作区

class Workspace(object):
    """操作根目录：默认 Program（原地）；--root 时可指向临时目录（先复制 server.py + app/）。"""

    def __init__(self, root):
        self.root = Path(root).resolve()
        self.src_root = PROG.resolve()

    @property
    def server(self):
        return self.root / "server.py"

    @property
    def app(self):
        return self.root / "app"

    def prepare(self, seed=True):
        if self.root == self.src_root:
            if not SERVER.is_file():
                raise SplitError("找不到 %s" % SERVER)
            return
        if self.server.is_file():
            return            # 已经播种过（顺序执行 A→B→C）
        if not seed:
            raise SplitError("--root 目录里没有 server.py：%s" % self.root)
        self.root.mkdir(parents=True, exist_ok=True)
        shutil.copy2(str(SERVER), str(self.server))
        src_app = self.src_root / "app"
        if src_app.is_dir():
            shutil.copytree(str(src_app), str(self.app), dirs_exist_ok=True)
        print("[workspace] 已复制 Program/server.py%s 到 %s"
              % (" + app/（如存在）" if src_app.is_dir() else "", self.root))

    def read_server_lines(self):
        if not self.server.is_file():
            raise SplitError("找不到 %s" % self.server)
        return lines_of(read_text(self.server))

    def write_all(self, files, dry_run):
        """files: {Path: text}。写盘前先全部 ast.parse；dry-run/check 时只统计不写。"""
        for path, text in files.items():
            if path.suffix == ".py":
                try:
                    ast.parse(text, filename=str(path))
                except SyntaxError as e:
                    raise SplitError("生成内容语法错误，全部不落盘：%s —— %s" % (path, e))
        if dry_run:
            return
        for path, text in files.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(path.name + ".tmp")
            with io.open(str(tmp), "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
            os.replace(str(tmp), str(path))

    def write_or_check_files(self, files, mode, header="", scratch=False):
        """mode='write' 才写 Program；scratch=True（--root 指向临时目录）时也写，用于验证。"""
        if header:
            print("\n" + header)
        for path, text in sorted(files.items()):
            rel = os.path.relpath(str(path), str(self.root))
            print("  %-46s %5d 行" % (rel, text.count("\n")))
        dry = (mode != "write") and not scratch
        self.write_all(files, dry_run=dry)
        if scratch:
            print("  （已写入临时根目录 %s；Program 未被改动）" % self.root)
        return dry


# ==================================================================== 生成的固定文件

APP_INIT_TEXT = ENCODING_LINE + '''
"""WT 改模工具后端应用包。

**本文件必须保持「纯 docstring、不 import 任何东西」（lead 定的硬约定）**：
`import app.schema` 要能在没有游戏目录的环境里成功（schema 自检会检查 sys.modules 里
不许出现 server / wtlib）；这里一旦 import app.core，core 会连带 import wtlib → 解析游戏
目录 → 自检 FAIL。需要「一次 import 全部 kind」的聚合导入放 ``app/kinds/__init__.py``
（只有显式 import kinds 时才付出代价），**不要**放这里。

server.py 逐步拆到这里（见 ARCH-CONTRACT §1）：

* core.py      模块级导入 / 常量 / helper / 单例（阶段 A）
* runtime.py   运行期单例占位，避免循环 import
* registry.py  kind 注册表（阶段 B）
* kinds/       kind 域（阶段 B）
* store/       Store 方法 mixin（阶段 C）
"""
'''

REGISTRY_TEXT = ENCODING_LINE + '''
"""kind 注册表：新功能 = 一个文件 + 一行注册。

接口见 ARCH-CONTRACT §2；重复注册直接抛错，宁可启动失败也不要静默覆盖。
`GROUPS` 由 `register_kind(groups=...)` 自动汇总，取代 server.py 里手写的 CHANGE_GROUPS。
"""
KINDS: dict = {}          # kind 名 -> callable(store, ch)
GROUPS: dict = {}         # kind 名 -> (联动组, ...)
ALIAS: dict = {}          # 旧名 -> 新名


def register_kind(name, groups=(), alias=()):
    """把一个 kind 处理函数登记进注册表（装饰器）。"""
    def deco(fn):
        if name in KINDS:
            raise RuntimeError(f"kind 重复注册: {name}")
        KINDS[name] = fn
        GROUPS[name] = tuple(groups)
        for a in alias:
            ALIAS[a] = name
        return fn
    return deco


def resolve(name):
    """返回 (真实 kind 名, callable)；未知返回 (None, None)。"""
    n = ALIAS.get(name, name)
    return n, KINDS.get(n)
'''

RUNTIME_TEXT = ENCODING_LINE + '''
"""运行期单例占位：core / kinds / store 通过 ``runtime.STORE`` 访问全局 Store。

为什么不在 core 里直接写 STORE：`STORE = Store()` 必须留在 server.py（Store 与
Handler 也在那儿），core 反过来 import server 会循环。所以 server.py 装配好后注入：

    runtime.STORE = STORE

访问一律用 ``runtime.STORE``；**禁止** ``from ..runtime import STORE``（值会过期，
永远是 None）。
"""
STORE = None   # 由 server.py 在 STORE = Store() 之后注入
'''

CORE_PROLOGUE = '''
# ---------------------------------------------------------------- 路径与日志编码兜底
# **重要**：被搬进 app/** 的代码里，原 server.py 的 `__file__` 派生量全部改写成 PROGRAM_DIR
# （抽取工具自动改写，见 ARCH-CONTRACT §4.0）。因为一旦搬进 app/，`__file__` 就变成
# app/core.py 或 app/kinds/xxx.py，"工具根目录" 会算错一整层（曾导致 /i18n、/vendor 404、
# 首页 500、integrity 读不到页面）。
PROGRAM_DIR = Path(__file__).resolve().parents[1]     # = 仓库 Program 目录
_APP_DIR = str(Path(__file__).resolve().parent)        # = Program/app
if str(PROGRAM_DIR) not in sys.path:
    sys.path.insert(0, str(PROGRAM_DIR))
# core 也可能被单独 import（selftest / 工具脚本），所以它自己保证标准流是 UTF-8
#（与 server.py 顶部同逻辑；重复 reconfigure 无副作用）。
for _stream_name in ("stdout", "stderr"):
    _stream = getattr(sys, _stream_name, None)
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
'''

# 原 server.py 里的 `__file__` 派生写法 → PROGRAM_DIR 派生（顺序：先长后短，别被短模式先吃掉）
FILE_REF_REWRITES = [
    # os.path.dirname(os.path.abspath(__file__)) → str(PROGRAM_DIR)
    (re.compile(r"os\.path\.dirname\(\s*os\.path\.abspath\(\s*__file__\s*\)\s*\)"),
     "str(PROGRAM_DIR)"),
    # Path(__file__).resolve().parent → PROGRAM_DIR
    (re.compile(r"Path\(\s*__file__\s*\)\.resolve\(\)\.parent"), "PROGRAM_DIR"),
    # Path(__file__).parent → PROGRAM_DIR
    (re.compile(r"Path\(\s*__file__\s*\)\.parent"), "PROGRAM_DIR"),
    # Path(__file__).read_bytes() → (PROGRAM_DIR / "server.py").read_bytes()
    (re.compile(r"Path\(\s*__file__\s*\)\.read_bytes\(\)"),
     '(PROGRAM_DIR / "server.py").read_bytes()'),
    # 其它 Path(__file__) → Program/server.py
    (re.compile(r"Path\(\s*__file__\s*\)"), '(PROGRAM_DIR / "server.py")'),
    # os.path.abspath(__file__) / os.path.dirname(__file__)
    (re.compile(r"os\.path\.abspath\(\s*__file__\s*\)"),
     'str(PROGRAM_DIR / "server.py")'),
    (re.compile(r"os\.path\.dirname\(\s*__file__\s*\)"), "str(PROGRAM_DIR)"),
    # 兜底：裸 __file__
    (re.compile(r"__file__"), 'str(PROGRAM_DIR / "server.py")'),
]


def rewrite_file_refs(text, where, stats=None, wrap_class=False):
    """把「搬进 app/** 的代码」里的 `__file__` 派生量改写成 PROGRAM_DIR 派生。

    只改 AST 判定真的用了 `__file__` 的那几行（不会误伤字符串/注释）。改完再 AST 校验
    一次：不允许再有 `__file__` 残留；并统计改写处数（写进工具输出与报告）。

    wrap_class=True：片段是 class 体缩进（阶段 C 的 mixin 方法），解析时包一层 class。
    """
    if "__file__" not in text:
        return text
    prefix = "class _WTProbe:\n" if wrap_class else ""
    offset = 1 if wrap_class else 0
    tree = ast.parse(prefix + text, filename=where)
    file_lines = sorted({n.lineno - offset for n in ast.walk(tree)
                         if isinstance(n, ast.Name) and n.id == "__file__"})
    lines = text.split("\n")
    count = 0
    for lineno in file_lines:
        line = lines[lineno - 1]
        for pat, rep in FILE_REF_REWRITES:
            line, n = pat.subn(rep, line)
            count += n
        lines[lineno - 1] = line
    out = "\n".join(lines)
    tree2 = ast.parse(prefix + out, filename=where)
    left = [n for n in ast.walk(tree2) if isinstance(n, ast.Name) and n.id == "__file__"]
    if left:
        raise SplitError("%s：`__file__` 改写后仍有残留（无法安全改写，拒绝落盘）" % where)
    if stats is not None:
        stats["file_refs"] = stats.get("file_refs", 0) + count
    return out



# ==================================================================== 阶段 A

def plan_phase_a(ws):
    """规划模块级拆分。返回 dict（含新 server/core 文本与对账信息），不写盘。"""
    lines = ws.read_server_lines()
    tree = ast.parse(text_of(lines))
    body = tree.body
    protected = protected_lines(tree)

    # 顶部保留区：模块 docstring + 紧随其后的标准库 import 块
    idx = 0
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
            and isinstance(body[0].value.value, str):
        idx = 1
    while idx < len(body) and isinstance(body[idx], (ast.Import, ast.ImportFrom)):
        idx += 1
    prologue_end = idx

    moved, kept = [], []
    for i, node in enumerate(body):
        if i < prologue_end:
            kept.append(node)
            continue
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            if isinstance(node, ast.ImportFrom):
                # from app import runtime / from app.core import (...) —— module 才是来源
                is_app = (node.level or 0) > 0 or \
                    (node.module or "").split(".")[0] == "app"
            else:
                is_app = any(a.name.split(".")[0] == "app" for a in node.names)
            (kept if is_app else moved).append(node)
            continue
        if isinstance(node, ast.Try):
            moved.append(node)
            continue
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            binds = top_binding_names(node)
            if binds & KEEP_MODULE_BINDINGS:
                kept.append(node)              # STORE = Store()
            elif binds:
                moved.append(node)
            else:
                kept.append(node)              # runtime.STORE = STORE 这类只改属性的语句
            continue
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            (kept if node.name in KEEP_MODULE_FUNCS else moved).append(node)
            continue
        if isinstance(node, ast.ClassDef):
            (kept if node.name in KEEP_MODULE_CLASSES else moved).append(node)
            continue
        kept.append(node)                  # Expr / For / If(=__main__) / While / With ...

    if not moved:
        return {"noop": True, "lines": lines, "tree": tree, "moved": [], "kept": kept,
                "stdout": ["[A] 没有可搬的模块级节点（已经搬过了）"]}

    # ---- 依赖与绑定对账
    core_all = set()
    core_guaranteed = set()
    core_deps = {}
    for node in moved:
        core_all |= top_binding_names(node)
        core_guaranteed |= guaranteed_names(node)
        s, e = node_span(node, lines, protected)
        deps = CS.module_dependencies("\n".join(lines[s:e]), "module",
                                      filename="phaseA:L%d" % node.lineno)
        for name, rel in deps.items():
            core_deps.setdefault(name, node.lineno + rel - 1)

    server_all = set()
    server_guaranteed = set()
    needed = {}
    for node in kept:
        server_all |= top_binding_names(node)
        server_guaranteed |= guaranteed_names(node)
        s, e = node_span(node, lines, protected)
        deps = CS.module_dependencies("\n".join(lines[s:e]), "module",
                                      filename="keep:L%d" % node.lineno)
        for name, rel in deps.items():
            needed.setdefault(name, node.lineno + rel - 1)

    stdlib_names = set()
    for node in body[:prologue_end]:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            stdlib_names |= top_binding_names(node)

    needed_in_core = {n: ln for n, ln in needed.items()
                      if n not in server_all and n not in CS._KNOWN_FREE}
    legacy = set(CS._LEGACY_UNDEFINED.get("server.py", {}))
    if legacy & set(needed_in_core):
        # 重构前就存在的历史 bug（见 check_symbols._LEGACY_UNDEFINED）：不修、不 import，
        # 原样留在 server.py（能搬过去反而会改变行为，且日志会失真）。
        print("[A] 注意：历史遗留未定义名 %s 保持原样留在 server.py（不在本次搬家范围内）"
              % sorted(legacy & set(needed_in_core)))
        needed_in_core = {n: ln for n, ln in needed_in_core.items() if n not in legacy}
    unresolved = {n: ln for n, ln in needed_in_core.items() if n not in core_all}
    unsafe = {n: ln for n, ln in needed_in_core.items()
              if n in core_all and n not in core_guaranteed}
    core_external = {n: ln for n, ln in core_deps.items()
                     if n not in core_all and n not in CS._KNOWN_FREE}
    core_missing = {n: ln for n, ln in core_external.items() if n not in stdlib_names}

    if unresolved:
        raise SplitError(
            "剩余代码引用了既不在 server.py 也不在 app/core.py 的名字：\n" +
            "\n".join("    %-30s L%s" % (n, ln) for n, ln in sorted(unresolved.items())))
    if unsafe:
        raise SplitError(
            "这些名字在 core.py 里只在失败分支绑定，不能无条件 import：\n" +
            "\n".join("    %-30s L%s" % (n, ln) for n, ln in sorted(unsafe.items())))
    if core_missing:
        raise SplitError(
            "core.py 里的代码引用了标准库之外、又没搬过去的名字（应来自顶层 import 块）：\n" +
            "\n".join("    %-30s L%s" % (n, ln) for n, ln in sorted(core_missing.items())))

    import_needed = sorted(n for n in needed_in_core if n in core_all)
    compat = sorted(core_guaranteed - server_all - set(import_needed))

    # ---- 组装 app/core.py
    # 顶层标准库 import 块原文（原样复制到 core.py 头，core 不依赖 server 提供这些名字）
    first_import = body[1] if (prologue_end > 1 and isinstance(body[0], ast.Expr)) else body[0]
    block_start = first_import.lineno - 1
    block_end = body[prologue_end - 1].end_lineno
    stdlib_lines = lines[block_start:block_end]

    core_parts = [
        ENCODING_LINE,
        '"""阶段 A：从 server.py 抽出的模块级内容（导入块 / 常量 / helper 函数 / 单例）。\n\n'
        '由 tools/split_backend.py 生成，勿手改。重新生成：\n'
        '    python tools/split_backend.py --phase A\n"""',
        "\n".join(stdlib_lines).strip("\n"),
        CORE_PROLOGUE.strip("\n"),
    ]
    file_ref_stats = {}
    for node in moved:
        s, e = node_span(node, lines, protected)
        chunk = "\n".join(lines[s:e]).strip("\n")
        if chunk:
            chunk = rewrite_file_refs(chunk, "core.py:L%d" % node.lineno, file_ref_stats)
            core_parts.append(chunk)
    core_text = "\n\n\n".join(p for p in core_parts if p) + "\n"
    n_file_refs = file_ref_stats.get("file_refs", 0)

    # ---- 重建 server.py
    edits = []
    for node in moved:
        s, e = node_span(node, lines, protected)
        edits.append((s, e, []))
    anchor = min(s for s, _ in ((x[0], x[1]) for x in edits))

    def _block(names, comment):
        if not names:
            return []
        out = [comment, "from app.core import ("]
        row = "   "
        for n in names:
            piece = " " + n + ","
            if len(row) + len(piece) > 96:
                out.append(row)
                row = "   "
            row += piece
        out.append(row)
        out.append(")")
        return out

    inserts = defaultdict(list)
    inserts[anchor].extend(_block(import_needed, IMPORT_MARK))
    inserts[anchor].extend(_block(compat, COMPAT_MARK))
    inserts[anchor].append("from app import runtime  " + MARK + " 运行期单例占位")

    # 只在「成功分支」才绑定的名字（try 里 import 成功才有、except 里才有）：
    # 不能直接 from ... import（失败时会 ImportError），但为了 server.<名字> 只增不减，
    # 用 getattr 兜底导出——原来有就还给你，原来没有就跳过。
    conditional = set()
    for node in moved:
        conditional |= (top_binding_names(node) - guaranteed_names(node))
    conditional -= server_all
    if conditional:
        inserts[anchor].append("import app.core as _app_core  " + MARK + " 条件导出的兜底来源")
        inserts[anchor].append(COMPAT_MARK + "：只在成功分支绑定的名字，有则导出")
        inserts[anchor].append("for _compat_name in (%s):" % ", ".join(
            repr(n) for n in sorted(conditional)))
        inserts[anchor].append("    try:")
        inserts[anchor].append("        globals()[_compat_name] = getattr(_app_core, _compat_name)")
        inserts[anchor].append("    except AttributeError:        # 失败分支才有的名字，原本就没有")
        inserts[anchor].append("        pass")
        inserts[anchor].append("del _compat_name")

    # STORE = Store() 之后注入 runtime.STORE
    for node in kept:
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "STORE" for t in node.targets):
            inserts[node.end_lineno].append(
                "runtime.STORE = STORE  " + INJECT_MARK + " 之后 core/kinds/store 用 runtime.STORE 访问")
            break

    server_lines = rebase(lines, edits, inserts)
    server_lines = tidy_blank_lines(server_lines, protected_lines(ast.parse(text_of(server_lines))))
    server_text = text_of(server_lines)

    # ---- 校验
    _validate_generated(
        {"core.py": core_text, "server.py": server_text},
        old_tree=tree, server_text=server_text, allow_extra_legacy=True)

    stats = {
        "noop": False,
        "moved": moved,
        "kept": kept,
        "core_text": core_text,
        "server_text": server_text,
        "files": {
            ws.app / "__init__.py": APP_INIT_TEXT,
            ws.app / "registry.py": REGISTRY_TEXT,
            ws.app / "runtime.py": RUNTIME_TEXT,
            ws.app / "core.py": core_text,
            ws.server: server_text,
        },
        "server_text": server_text,
        "moved_nodes": len(moved),
        "moved_lines": sum(e - s for s, e, _ in edits),
        "core_lines": core_text.count("\n"),
        "server_lines": server_text.count("\n"),
        "import_needed": import_needed,
        "compat": compat,
        "stdout": [
            "[A] 搬出模块级节点 %d 个 / %d 行 → app/core.py（%d 行）"
            % (len(moved), sum(e - s for s, e, _ in edits), core_text.count("\n")),
            "[A] server.py 剩余 %d 行；显式导入 %d 个名字（兼容导出 %d 个）"
            % (server_text.count("\n"), len(import_needed), len(compat)),
            "[A] __file__ 路径改写：%d 处 → PROGRAM_DIR 派生（原语义 = 工具根目录 Program/）"
            % n_file_refs,
        ],
    }
    return stats


def _validate_generated(file_texts, old_tree, server_text, allow_extra_legacy):
    """ast.parse + 符号完整 + 命名空间兼容（只增不减）。"""
    for name, text in file_texts.items():
        try:
            ast.parse(text, filename=name)
        except SyntaxError as e:
            raise SplitError("%s 生成内容语法错误：%s" % (name, e))

    # 1) server.py 自由名字必须有来源
    undefined, _, _ = CS.analyze_source(server_text, filename="<new server.py>",
                                        check_imports=False)
    allowed = set(CS._LEGACY_UNDEFINED.get("server.py", {})) if allow_extra_legacy else set()
    bad = [(n, ln) for n, ln in undefined if n not in allowed]
    if bad:
        raise SplitError("新 server.py 有未定义自由名字：%s"
                         % ["%s@L%d" % (n, ln) for n, ln in bad])

    # 2) 命名空间兼容：重构前保证绑定的名字，重构后必须仍然绑定
    new_tree = ast.parse(server_text, filename="<new server.py>")
    old_names = CS.guaranteed_bindings(old_tree)
    new_names = CS.guaranteed_bindings(new_tree) | CS._namespace_bindings(new_tree)
    missing = sorted(old_names - new_names)
    if missing:
        raise SplitError("命名空间不兼容：新 server.py 少绑定了 %d 个名字：%s"
                         % (len(missing), missing[:20]))


# ==================================================================== 阶段 B

def _find_class(tree, name):
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == name:
            return node
    return None


def _class_assign_literal(cls, target_name):
    for node in cls.body:
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == target_name for t in node.targets):
            return ast.literal_eval(node.value)
    return None


def _class_assign_node(cls, target_name):
    for node in cls.body:
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == target_name for t in node.targets):
            return node
    return None


def _kind_methods(cls):
    return [n for n in cls.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
            and n.name.startswith("_kind_")]


def core_export_names(ws):
    core = ws.app / "core.py"
    if not core.is_file():
        raise SplitError("没有 %s：请先执行 --phase A" % core)
    return CS.module_binding_names(core)


def _group_literal(groups):
    if not groups:
        return "()"
    return "(" + ", ".join(repr(g) for g in groups) + ("," if len(groups) == 1 else "") + ")"


def _build_kind_function(node, lines, protected, deco_line):
    """把一个 Store._kind_* 方法做成模块级 kind 函数源码块（去 4 空格缩进 + self→store）。

    只处理 kind 方法（签名固定 (self, ch)、无装饰器、单行签名）；不满足就抛错，
    绝不猜。多行字符串内部的行**不重排缩进**（否则会改字符串内容）。
    返回 (块文本, 依赖 {名字: 原文件行号})。
    """
    if node.decorator_list:
        raise SplitError("%s 带装饰器，不按 kind 方法搬：%s"
                         % (node.name, [ast.unparse(d) for d in node.decorator_list]))
    args = node.args
    if [a.arg for a in args.args] != ["self", "ch"] or args.vararg or args.kwarg \
            or args.kwonlyargs or args.defaults:
        raise SplitError("%s 的签名不是 (self, ch)：%s" % (node.name, ast.unparse(args)))

    s, e = node_span(node, lines, protected)
    raw = lines[s:e]
    dl = node.lineno - 1 - s                 # def 行在 raw 里的下标
    comment = raw[:dl]
    for ln in comment:
        if ln.strip() and not ln.strip().startswith("#"):
            raise SplitError("%s 的 def 之前混进了非注释行：%r" % (node.name, ln))
    body_raw = raw[dl:]
    protected_rel = {(ln - node.lineno + 1) for ln in range(node.lineno, node.end_lineno + 1)
                     if (ln - 1) in protected}
    dedented = dedent_block(body_raw, protected_rel)
    if not dedented[0].rstrip().endswith(":"):
        raise SplitError("%s 的签名不是单行（无法安全重排）：%r" % (node.name, dedented[0]))

    deps = CS.module_dependencies("\n".join(raw), "method", filename="kind:%s" % node.name)
    kind = node.name[len("_kind_"):]
    parts = []
    if any(c.strip() for c in comment):
        parts.append("\n".join(c.rstrip() for c in comment).strip("\n"))
    parts.append(deco_line)
    parts.append("def %s(store, ch):" % kind)
    parts.append("\n".join(dedented[1:]).rstrip("\n"))
    text = "\n".join(p for p in parts if p != "")
    # self → store（按 AST 字节偏移改名，绝不碰字符串/注释）
    text = rename_names(text, {"self": "store"})
    probe = ast.parse(text, filename="kind:%s" % kind)
    leftover = [n for n in ast.walk(probe) if isinstance(n, ast.Name) and n.id == "self"]
    if leftover:
        raise SplitError("%s 改名后仍有 self 引用（嵌套作用域里有同名参数？）" % node.name)
    return text, deps


def _mixin_block(node, lines, protected):
    """阶段 C：方法块原样保留（Store 体与 mixin 体的方法缩进都是 4 空格，零改写）。"""
    s, e = node_span(node, lines, protected)
    raw = lines[s:e]
    deps = CS.module_dependencies("\n".join(raw), "method", filename="mixin:%s" % node.name)
    return "\n".join(ln.rstrip() for ln in raw).strip("\n"), deps


def _import_block_from_core(names):
    if not names:
        return []
    out = ["from ..core import ("]
    row = "   "
    for n in names:
        piece = " " + n + ","
        if len(row) + len(piece) > 96:
            out.append(row)
            row = "   "
        row += piece
    out.append(row)
    out.append(")")
    return out


def plan_phase_b(ws, domain):
    lines = ws.read_server_lines()
    tree = ast.parse(text_of(lines))
    protected = protected_lines(tree)
    cls = _find_class(tree, "Store")
    if cls is None:
        raise SplitError("server.py 里没有 class Store（阶段 A 之后应该还在）")

    if domain not in KIND_DOMAINS:
        raise SplitError("未知 kind 域 %r；可选：%s" % (domain, ", ".join(DOMAINS)))
    want = KIND_DOMAINS[domain]
    groups_map = _class_assign_literal(cls, "CHANGE_GROUPS") or {}
    methods = {m.name: m for m in _kind_methods(cls)}

    todo = [k for k in want if ("_kind_" + k) in methods]
    done = [k for k in want if ("_kind_" + k) not in methods]
    if not todo:
        return {"noop": True, "domain": domain,
                "stdout": ["[B/%-10s] 该域 0 个待搬（已搬过：%d 个）" % (domain, len(done))]}
    if done:
        raise SplitError("域 %s 处于半搬状态：已搬 %s / 未搬 %s。请人工确认后再跑。"
                         % (domain, done, todo))

    core_names = core_export_names(ws)
    blocks = []
    deps = {}
    moved_lines = 0
    file_ref_stats = {}
    for kind in todo:
        node = methods["_kind_" + kind]
        deco_line = '@register_kind(%r, groups=%s)' % (
            kind, _group_literal(groups_map.get(kind, ())))
        block, block_deps = _build_kind_function(node, lines, protected, deco_line)
        if "__file__" in block:
            block = rewrite_file_refs(block, "kind:%s" % kind, file_ref_stats)
            block_deps["PROGRAM_DIR"] = node.lineno      # CS 把 __file__ 当内建名，依赖要手工补
        for name in block_deps:
            deps.setdefault(name, node.lineno + block_deps[name] - 1)
        blocks.append(block)
        s, e = node_span(node, lines, protected)
        moved_lines += e - s

    core_imports = sorted(n for n in deps
                          if n != "register_kind" and n not in CS._KNOWN_FREE)
    unknown = [n for n in core_imports if n not in core_names]
    if unknown:
        raise SplitError("域 %s 的方法引用了 app/core.py 里没有的名字：%s"
                         % (domain, unknown))

    doc = ('"""kind 域：%s（%d 个）—— 从 server.py 的 Store._kind_* 机械搬出。\n\n'
           '由 tools/split_backend.py 生成（阶段 B），勿手改。重新生成：\n'
           '    python tools/split_backend.py --phase B --domain %s\n"""'
           % (domain, len(todo), domain))
    head = [ENCODING_LINE, doc, "from ..registry import register_kind"]
    head.extend(_import_block_from_core(core_imports))
    file_text = "\n".join(head) + "\n\n\n" + "\n\n\n".join(blocks) + "\n"

    # ---- 重建 server.py
    edits = []
    for kind in todo:
        s, e = node_span(methods["_kind_" + kind], lines, protected)
        edits.append((s, e, []))
    remaining = [m for m in _kind_methods(cls) if m.name not in
                 set("_kind_" + k for k in todo)]

    files = {ws.app / "kinds" / (domain + ".py"): file_text}
    inserts = {}
    if not remaining:
        # 全部 kind 已搬完：_KIND_METHODS / CHANGE_GROUPS 改为从注册表派生
        for target, new_line in (
                ("_KIND_METHODS", '    _KIND_METHODS = {k: "_kind_" + k for k in KINDS}'),
                # 保持与重构前同形：只收「有联动组」的 kind（原表 69 条）
                ("CHANGE_GROUPS", "    CHANGE_GROUPS = {k: GROUPS[k] for k in GROUPS if GROUPS[k]}"),
        ):
            node = _class_assign_node(cls, target)
            if node is not None:
                edits.append((node.lineno - 1, node.end_lineno, [new_line]))

    anchors = _import_anchor(lines)
    inserts.setdefault(anchors, [])
    existing = "\n".join(lines)
    for want_line in ("import app.kinds  " + MARK + " 触发 kind 注册（显式 import 在 app/kinds/__init__.py）",
                      "from app.registry import GROUPS, KINDS  " + MARK + " 迁移期：分发与联动组派生"):
        key = want_line.split("#")[0].strip()
        if key not in _import_keys(lines):
            inserts[anchors].append(want_line)

    shim = None
    if SHIM_MARK not in existing:
        shim = [
            "",
            SHIM_MARK,
            "# 让 Store._KIND_METHODS 分发与 kind 互调（_kind_nest_rack → 兄弟 kind）零改动。",
            "for _split_kind_name, _split_kind_fn in list(KINDS.items()):",
            '    if not hasattr(Store, "_kind_" + _split_kind_name):',
            '        setattr(Store, "_kind_" + _split_kind_name, _split_kind_fn)',
        ]
        inserts.setdefault(cls.end_lineno, []).extend(shim)

    server_lines = rebase(lines, edits, inserts)
    server_lines = tidy_blank_lines(
        server_lines, protected_lines(ast.parse(text_of(server_lines))))
    server_text = text_of(server_lines)
    _validate_generated({domain + ".py": file_text, "server.py": server_text},
                        old_tree=tree, server_text=server_text, allow_extra_legacy=True)

    files[ws.server] = server_text
    files[ws.app / "kinds" / "__init__.py"] = kinds_init_text(ws, extra=[domain])
    moved_n = len(todo)
    stats = {
        "noop": False,
        "domain": domain,
        "files": files,
        "stdout": [
            "[B/%-10s] 搬出 kind %d 个 / %d 行 → app/kinds/%s.py（%d 行）；剩余 Store._kind_* %d 个"
            % (domain, moved_n, moved_lines, domain, file_text.count("\n"), len(remaining)),
            "[B/%-10s] 从 app/core.py 导入 %d 个名字：%s"
            % (domain, len(core_imports), ", ".join(core_imports) if core_imports else "（无）"),
            "[B/%-10s] __file__ 路径改写：%d 处 → PROGRAM_DIR 派生"
            % (domain, file_ref_stats.get("file_refs", 0)),
        ],
        "kind_count": moved_n,
        "remaining_kinds": len(remaining),
        "core_imports": core_imports,
    }
    return stats


def _import_keys(lines):
    """现有文件里 import 语句的「签名」集合（用于幂等：不重复插同一行）。"""
    keys = set()
    in_paren = False
    for ln in lines:
        s = ln.strip()
        if not s:
            continue
        keys.add(s.split("#")[0].strip())
    return keys


def _import_anchor(lines):
    """生成 import 的插入点：阶段 A 的 `from app.core import (...)` 块之后。"""
    for i, ln in enumerate(lines):
        if ln.startswith("from app.core import ("):
            j = i
            while j < len(lines) and lines[j].rstrip() != ")":
                j += 1
            return j + 1
    for i, ln in enumerate(lines):
        if ln.startswith("class Store"):
            return i
    return len(lines)


def kinds_init_text(ws, extra=()):
    """app/kinds/__init__.py：显式 import 列表（顺序固定；已存在的域 + 本次新增）。"""
    existing = set(extra)
    kdir = ws.app / "kinds"
    if kdir.is_dir():
        for p in kdir.glob("*.py"):
            if p.name not in ("__init__.py",) and p.stem in DOMAINS:
                existing.add(p.stem)
    out = [ENCODING_LINE,
           '"""kind 域注册入口：显式 import 列表触发注册（顺序固定，勿手改）。',
           "",
           "由 tools/split_backend.py 生成（阶段 B）。加新域 = 新增一个域文件 + 这里加一行。",
           '"""']
    for d in DOMAINS:
        if d in existing:
            out.append("from . import %s  # noqa: F401" % d)
    return "\n".join(out) + "\n"


# ==================================================================== 阶段 C

def classify_method(name):
    if name in MIXIN_OVERRIDES:
        return MIXIN_OVERRIDES[name]
    for domain, rx in MIXIN_RULES:
        if rx.search(name):
            return domain
    return "misc"


def plan_phase_c(ws, domain):
    lines = ws.read_server_lines()
    tree = ast.parse(text_of(lines))
    protected = protected_lines(tree)
    cls = _find_class(tree, "Store")
    if cls is None:
        raise SplitError("server.py 里没有 class Store")
    if domain not in MIXIN_DOMAINS:
        raise SplitError("未知 mixin 域 %r；可选：%s" % (domain, ", ".join(MIXIN_DOMAINS)))

    cand = [m for m in cls.body
            if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))
            and not m.name.startswith("_kind_") and m.name != "__init__"]
    todo = [m for m in cand if classify_method(m.name) == domain]
    if not todo:
        return {"noop": True, "domain": domain,
                "stdout": ["[C/%-10s] 该域 0 个待搬" % domain]}

    core_names = core_export_names(ws)
    # 引用 server.py 专属名字（Store / STORE / Handler…）的方法不能进 mixin 模块：
    # mixin 在 app/store/ 下，反向 import server 会循环。这类方法留在 class Store 里。
    keep_in_server = []
    movable = []
    blocks, deps, moved_lines = [], {}, 0
    file_ref_stats = {}
    for node in todo:
        block, block_deps = _mixin_block(node, lines, protected)
        if "__file__" in block:
            block = rewrite_file_refs(block, "mixin:%s" % node.name, file_ref_stats,
                                      wrap_class=True)
            block_deps["PROGRAM_DIR"] = node.lineno      # CS 把 __file__ 当内建名，依赖要手工补
        bad = sorted(n for n in block_deps if n not in core_names and n not in CS._KNOWN_FREE)
        if bad:
            keep_in_server.append((node.name, bad))
            continue
        movable.append(node)
        for name in block_deps:
            deps.setdefault(name, node.lineno + block_deps[name] - 1)
        blocks.append(block)
        s, e = node_span(node, lines, protected)
        moved_lines += e - s
    if keep_in_server:
        print("[C/%-10s] 留在 class Store（引用 server.py 专属名字 %s）：%s"
              % (domain, sorted({n for _, bad in keep_in_server for n in bad}),
                 [n for n, _ in keep_in_server]))
    if not movable:
        return {"noop": True, "domain": domain,
                "stdout": ["[C/%-10s] 该域可搬方法 0 个（%d 个引用 server 专属名字，留在原处）"
                           % (domain, len(keep_in_server))]}
    todo = movable

    core_imports = sorted(n for n in deps if n not in CS._KNOWN_FREE)
    unknown = [n for n in core_imports if n not in core_names]
    if unknown:
        raise SplitError("域 %s 的方法引用了 app/core.py 里没有的名字：%s" % (domain, unknown))

    cls_name = domain.title() + "Mixin"
    doc = ('"""Store 方法 mixin：%s 域（%d 个方法）。\n\n'
           '只搬方法、不搬状态（ARCH-CONTRACT §3）：实例字段 / 类常量 / __init__ 留在 server.py 的\n'
           'class Store。方法体里的 `self` 原样保留（含 staticmethod/classmethod 装饰器），\n'
           '跨 mixin 调用走 MRO。\n\n'
           '由 tools/split_backend.py 生成（阶段 C），勿手改。重新生成：\n'
           '    python tools/split_backend.py --phase C --domain %s\n"""'
           % (domain, len(todo), domain))
    head = [ENCODING_LINE, doc]
    head.extend(_import_block_from_core(core_imports))
    file_text = "\n".join(head) + "\n\n\nclass " + cls_name + ":\n" \
        + '    """%s 域方法（机械搬运，语义未改）。"""\n\n' % domain \
        + "\n\n".join(blocks) + "\n"

    # ---- 重建 server.py：删方法 + class Store 换基类 + 补 import
    edits = []
    for node in todo:
        s, e = node_span(node, lines, protected)
        edits.append((s, e, []))
    wanted = {ast.unparse(b) for b in cls.bases}
    wanted.add(cls_name)
    base_names = [d.title() + "Mixin" for d in MIXIN_DOMAINS
                  if (d.title() + "Mixin") in wanted]
    header = "class Store(" + ", ".join(base_names) + "):"
    cls_line = cls.lineno - 1
    edits.append((cls_line, cls.lineno, [header]))

    anchors = _import_anchor(lines)
    inserts = {anchors: []}
    keys = _import_keys(lines)
    for d in MIXIN_DOMAINS:
        name = d.title() + "Mixin"
        if name not in base_names:
            continue
        line = "from app.store.%s import %s  %s mixin（阶段 C）" % (d, name, MARK)
        if line.split("#")[0].strip() not in keys:
            inserts[anchors].append(line)

    server_lines = rebase(lines, edits, inserts)
    server_lines = tidy_blank_lines(
        server_lines, protected_lines(ast.parse(text_of(server_lines))))
    server_text = text_of(server_lines)
    _validate_generated({domain + ".py": file_text, "server.py": server_text},
                        old_tree=tree, server_text=server_text, allow_extra_legacy=True)

    remaining = [m for m in cand if m not in todo]
    files = {ws.app / "store" / (domain + ".py"): file_text, ws.server: server_text}
    if not (ws.app / "store" / "__init__.py").is_file():
        files[ws.app / "store" / "__init__.py"] = STORE_INIT_TEXT
    stats = {
        "noop": False,
        "domain": domain,
        "files": files,
        "stdout": [
            "[C/%-10s] 搬出方法 %d 个 / %d 行 → app/store/%s.py（%d 行）；Store 剩余方法 %d 个"
            % (domain, len(todo), moved_lines, domain, file_text.count("\n"), len(remaining)),
            "[C/%-10s] Store 基类：%s" % (domain, ", ".join(base_names)),
            "[C/%-10s] __file__ 路径改写：%d 处 → PROGRAM_DIR 派生"
            % (domain, file_ref_stats.get("file_refs", 0)),
        ],
        "method_count": len(todo),
        "core_imports": core_imports,
    }
    return stats


STORE_INIT_TEXT = ENCODING_LINE + '''
"""Store 方法 mixin 包（阶段 C）。

class Store 本体仍在 server.py（类常量 + __init__ + kind 注册面），只把方法按域搬进
mixin；所以这里是空的入口文件，便于 `from app.store.paths import PathsMixin` 使用。
见 ARCH-CONTRACT §3：只搬方法，不搬状态。
"""
'''


# ==================================================================== 阶段 D（Handler 路由表）

WEBAPI_INIT_TEXT = ENCODING_LINE + '''
"""Web 入口层（阶段 D）：Handler 的 GET/POST 路由表与处理函数。

* routes.py         有序路由表 + 统一分发 ``_dispatch``
* handlers_get.py   do_GET 的分支（GetRoutesMixin）
* handlers_post.py  do_POST 的分支（PostRoutesMixin）

分发语义与原 server.py 的 ``if`` 链**完全一致**：按源码顺序求值，命中即执行；
分支体正常 ``return`` 就返回；分支体自然结束（fall through）则继续求值后面的分支；
全都不命中时回到 server.py 里的 404 兜底。新增路由 = 表里加一行 + handlers_*.py 加一个方法。
"""
'''

ROUTES_TEXT = ENCODING_LINE + '''
"""Handler 路由表：按源码顺序保序的 ``(predicate, handler 方法名)`` 列表 + 分发器。

**顺序即优先级**（与重构前 do_GET/do_POST 的 if 链等价；长前缀/短前缀的相对优先级
也由这个顺序决定，例如 /api/ammo-chain/repair 排在 /api/ammo-chain 之前）。
由 tools/split_backend.py --phase D 机械提取，勿手改。
"""
_WT_CONT = object()   # 分支体自然结束（fall through）→ 继续求值后续路由
_WT_STOP = object()   # 分支体 bare return → 直接结束 do_GET/do_POST（原语义返回 None）


def _dispatch(handler, p, table, *args):
    """按顺序分发；返回 ``_WT_CONT`` 表示整张表都没命中（由调用方走 404 兜底）。"""
    for _test, _name in table:
        if not _test(handler, p):
            continue
        r = getattr(handler, _name)(p, *args)
        if r is _WT_STOP:
            return _WT_STOP
        if r is _WT_CONT:
            continue
        return r
    return _WT_CONT
'''

_WEBAPI_WRAP = "class _WTWrap:\n    def _wt_f(self, p):\n"


def _if_body_text(if_node, lines, protected):
    """取出 if 分支体的源码，重排到 8 空格（class 方法体），多行字符串续行不动。"""
    first = if_node.body[0].lineno
    last = if_node.body[-1].end_lineno
    raw = lines[first - 1:last]
    cur = len(raw[0]) - len(raw[0].lstrip(" "))
    delta = cur - 8
    if delta <= 0:
        raise SplitError("分支体缩进异常（%d 空格）：%r" % (cur, raw[0]))
    prot_rel = {(ln - first + 1) for ln in range(first, last + 1) if (ln - 1) in protected}
    return "\n".join(dedent_block(raw, prot_rel, delta)).rstrip("\n")


def _webapi_method_deps(body_text):
    """分支体（8 空格缩进）依赖的模块级名字。"""
    return CS.module_dependencies(_WEBAPI_WRAP + body_text, "module", filename="webapi")


def plan_phase_d(ws):
    """把 Handler.do_GET/do_POST 的 if 链机械提取成有序路由表 + mixin 方法。"""
    lines = ws.read_server_lines()
    tree = ast.parse(text_of(lines))
    protected = protected_lines(tree)
    handler = _find_class(tree, "Handler")
    if handler is None:
        raise SplitError("server.py 里没有 class Handler")
    bases = [ast.unparse(b) for b in handler.bases]
    if "GetRoutesMixin" in bases:
        return {"noop": True, "stdout": ["[D] Handler 已经接上路由 mixin（已搬过）"]}
    core_names = core_export_names(ws)

    edits = []
    files = {}
    summary = []
    insert_imports = []
    for kind, method_name, mod_name, cls_name, arity in (
            ("get", "do_GET", "handlers_get.py", "GetRoutesMixin", 1),
            ("post", "do_POST", "handlers_post.py", "PostRoutesMixin", 2)):
        method = next((m for m in handler.body if isinstance(m, ast.FunctionDef)
                       and m.name == method_name), None)
        if method is None:
            raise SplitError("Handler 里没有 %s" % method_name)
        try_node = None
        for st in method.body:
            if isinstance(st, ast.Try):
                ifs = [x for x in st.body if isinstance(x, ast.If)]
                if len(ifs) >= 3:
                    try_node = st
                    break
        if try_node is None:
            raise SplitError("%s 里找不到「包含 >=3 个 if 的 try」结构" % method_name)
        ifs = [x for x in try_node.body if isinstance(x, ast.If)]
        rest = [x for x in try_node.body if not isinstance(x, ast.If)]

        blocks = []
        table = []
        core_imports = set()
        need_runtime = False
        for idx, if_node in enumerate(ifs, 1):
            # 分支体
            span_s, span_e = node_span(if_node, lines, protected)
            body_text = _if_body_text(if_node, lines, protected)
            deps = _webapi_method_deps(body_text)
            if "STORE" in deps:
                body_text = _unwrap_method_wrap(
                    rename_names(_WEBAPI_WRAP + body_text, {"STORE": "_rt.STORE"}))
                deps.pop("STORE", None)
                need_runtime = True
            core_imports |= {n for n in deps
                             if n in core_names
                             and n not in CS._LEGACY_UNDEFINED.get("server.py", {})}
            legacy = set(CS._LEGACY_UNDEFINED.get("server.py", {}))
            unknown = sorted(n for n in deps
                             if n not in core_names and n not in CS._KNOWN_FREE
                             and n not in legacy)
            if unknown:
                raise SplitError("%s 第 %d 个分支引用了 app/core.py 里没有的名字：%s"
                                 % (method_name, idx, unknown))
            fname = "_route_%s_%d" % (kind, idx)
            test_src = ast.unparse(if_node.test)
            # 注释（紧贴 if 上方）随方法一起搬
            comment = "\n".join(
                ln.rstrip() for ln in lines[span_s:if_node.lineno - 1] if ln.strip())
            parts = []
            if comment:
                parts.append(comment)
            parts.append("    # 原 %s L%d：%s" % (method_name, if_node.lineno, test_src))
            parts.append("    def %s(self, p%s):" % (fname, ", payload" if arity == 2 else ""))
            parts.append(body_text)
            parts.append("        return _WT_CONT")
            blocks.append("\n".join(parts))
            table.append((test_src, fname, if_node.lineno))

        # ---- handlers 模块
        head = [ENCODING_LINE,
                '"""%s 分支（从 server.py 的 %s 机械提取）。\n\n'
                '由 tools/split_backend.py --phase D 生成，勿手改。\n'
                '"""' % (method_name, method_name)]
        if need_runtime:
            head.append("from .. import runtime as _rt")
        if core_imports:
            head.extend(_import_block_from_core(sorted(core_imports)))
        head.append("from .routes import _WT_CONT, _WT_STOP")
        body = "\n\n".join(blocks)
        files[ws.app / "webapi" / mod_name] = (
            "\n".join(head) + "\n\n\nclass " + cls_name + ":\n"
            + '    """%s 的分支实现（机械搬运，语义未改）。"""\n\n' % method_name
            + body + "\n")
        insert_imports.append("from app.webapi.%s import %s  %s"
                              % (mod_name[:-3], cls_name, MARK + " 阶段 D 路由 mixin"))

        # ---- do_GET/do_POST 里换成统一分发（trailing 的 404 兜底原样留在后面）
        dispatch = [
            "            _r = _dispatch(self, p, _%s_ROUTES%s)"
            % (kind.upper(), ", payload" if arity == 2 else ""),
            "            if _r is not _WT_CONT:",
            "                return None if _r is _WT_STOP else _r",
        ]
        edits.append((ifs[0].lineno - 1, ifs[-1].end_lineno, dispatch))
        # table 文本
        rows = []
        for test_src, fname, lineno in table:
            rows.append('    (lambda h, p: %s, "%s"),  # 原 %s L%d'
                        % (test_src, fname, method_name, lineno))
        key = "_%s_ROUTES" % kind.upper()
        files.setdefault(ws.app / "webapi" / "routes.py", None)
        file_key = ws.app / "webapi" / "routes.py"
        existing = files.get(file_key) or ROUTES_TEXT
        files[file_key] = existing + "\n\n" + key + " = [\n" + "\n".join(rows) + "\n]\n"
        summary.append("[D] %s：%d 个分支 → %s，剩余方法体内只留 3 行分发"
                       % (method_name, len(ifs), mod_name))

    files[ws.app / "webapi" / "__init__.py"] = WEBAPI_INIT_TEXT

    # ---- 重建 server.py
    anchor = _import_anchor(lines)
    inserts = {anchor: []}
    keys = _import_keys(lines)
    lines_to_add = list(insert_imports) + [
        "from app.webapi.routes import (_dispatch, _GET_ROUTES, _POST_ROUTES,"
        " _WT_CONT, _WT_STOP)  " + MARK + " 阶段 D 路由表"]
    for ln in lines_to_add:
        if ln.split("#")[0].strip() not in keys:
            inserts[anchor].append(ln)
    # Handler 基类
    cls_line = handler.lineno - 1
    edits.append((cls_line, handler.lineno,
                  ["class Handler(GetRoutesMixin, PostRoutesMixin, BaseHTTPRequestHandler):"]))
    server_lines = rebase(lines, edits, inserts)
    server_lines = tidy_blank_lines(
        server_lines, protected_lines(ast.parse(text_of(server_lines))))
    server_text = text_of(server_lines)
    _validate_generated({"server.py": server_text,
                         "routes.py": files[ws.app / "webapi" / "routes.py"]},
                        old_tree=tree, server_text=server_text, allow_extra_legacy=True)
    files[ws.server] = server_text
    summary.append("[D] server.py → %d 行；Handler 基类 = GetRoutesMixin + PostRoutesMixin + "
                   "BaseHTTPRequestHandler" % server_text.count("\n"))
    return {"noop": False, "files": files, "stdout": summary}


def _unwrap_method_wrap(wrapped_text):
    """去掉 _WEBAPI_WRAP 前缀（2 行）。"""
    return "\n".join(wrapped_text.split("\n")[2:])




class Runner(object):
    """把「规划 → 打印 → 写盘/不写盘」串起来。"""

    def __init__(self, ws, mode):
        self.ws = ws
        self.mode = mode
        self.scratch = ws.root != PROG.resolve()
        # 只对 `--dry-run --root 临时目录` 真写（用于验证生成物）；`--check` 在任何目录都不写。
        self.writing = (mode == "write") or (mode == "dry-run" and self.scratch)
        self.planned = []

    def label(self):
        if self.scratch and self.writing:
            return "临时根目录（真写，Program 不动）"
        if self.writing:
            return "写盘"
        return "只对账（不写盘）"

    def emit(self, plan, header):
        for line in plan.get("stdout", []):
            print(line)
        if plan.get("noop"):
            return False
        self.ws.write_or_check_files(plan["files"], "write" if self.writing else self.mode,
                                     header, scratch=self.scratch)
        self.planned.append((header, sorted(plan["files"]), plan))
        return True


def _run_phase_a(r):
    return r.emit(plan_phase_a(r.ws), "[A] 生成文件：")


def _run_phase_b(r, domains):
    for d in domains:
        r.emit(plan_phase_b(r.ws, d), "[B/%s] 生成文件：" % d)


def _run_phase_c(r, domains):
    for d in domains:
        r.emit(plan_phase_c(r.ws, d), "[C/%s] 生成文件：" % d)


def _run_phase_d(r):
    return r.emit(plan_phase_d(r.ws), "[D] 生成文件：")


def _run_all(r):
    _run_phase_a(r)
    _run_phase_b(r, DOMAINS)
    _run_phase_c(r, MIXIN_DOMAINS)
    return _final_report(r.ws, r.writing)


def _final_report(ws, wrote):
    """收尾对账：ast.parse + 自由名字完整 + 行数统计。"""
    print("\n" + "=" * 72)
    print("[对账] 根目录：%s（%s）" % (ws.root, "已写盘" if wrote else "只读检查"))
    files = [ws.server] if ws.server.is_file() else []
    if ws.app.is_dir():
        files.extend(sorted(ws.app.rglob("*.py")))
    total_lines = 0
    bad = 0
    for p in files:
        text = read_text(p)
        rel = os.path.relpath(str(p), str(ws.root))
        total_lines += text.count("\n")
        try:
            ast.parse(text, filename=str(p))
        except SyntaxError as e:
            print("  [FAIL] %s 语法错误：%s" % (rel, e))
            bad += 1
            continue
        undefined, problems, _ = CS.analyze_source(text, filename=str(p), check_imports=False)
        allowed = set(CS._LEGACY_UNDEFINED.get(Path(p).name, {}))
        real = [(n, ln) for n, ln in undefined if n not in allowed]
        if real or problems:
            bad += 1
            print("  [FAIL] %s：未定义 %s" % (rel, ["%s@L%d" % x for x in real]))
    if ws.server.is_file():
        print("  server.py   %5d 行" % read_text(ws.server).count("\n"))
    for p in sorted(ws.app.rglob("*.py")) if ws.app.is_dir() else []:
        print("  %-46s %5d 行" % (os.path.relpath(str(p), str(ws.root)),
                                  read_text(p).count("\n")))
    print("  文件 %d 个 / 合计 %d 行；问题 %d 个" % (len(files), total_lines, bad))
    if wrote:
        print("  下一步：py_compile + tools/check_symbols.py + 沙箱重启跑 golden 对比")
    print("=" * 72)
    return 1 if bad else 0


def main(argv):
    ap = argparse.ArgumentParser(
        description="把 server.py 的模块级/kind/Store 方法机械搬进 app/（先 --check 再写盘）")
    ap.add_argument("--phase", choices=["A", "B", "C", "D"], help="只跑某一阶段")
    ap.add_argument("--domain", help="阶段 B/C 的域（B: %s；C: %s）"
                    % ("/".join(DOMAINS), "/".join(MIXIN_DOMAINS)))
    ap.add_argument("--all", action="store_true", help="阶段 B/C 的域全跑")
    ap.add_argument("--full", action="store_true", help="A + 全部 B + 全部 C")
    ap.add_argument("--check", action="store_true", help="只对账校验，不写盘")
    ap.add_argument("--dry-run", action="store_true",
                    help="打印计划不写盘（--root 指向临时目录时仍会真写到那里，用于验证）")
    ap.add_argument("--root", default=str(PROG),
                    help="操作根目录（默认 Program；指向临时目录时先复制 server.py 与 app/）")
    args = ap.parse_args(argv[1:])

    mode = "check" if args.check else ("dry-run" if args.dry_run else "write")
    ws = Workspace(args.root)
    r = Runner(ws, mode)
    try:
        ws.prepare(seed=(r.writing or ws.root != PROG.resolve()))
        print("[split] 根目录：%s ｜ 模式：%s" % (ws.root, r.label()))
        if not args.phase and not args.full:
            return _final_report(ws, False)          # 纯现状对账
        if args.full:
            return _run_all(r)
        if args.phase == "A":
            _run_phase_a(r)
        elif args.phase == "B":
            if not args.all and not args.domain:
                raise SplitError("--phase B 需要 --domain <域> 或 --all")
            _run_phase_b(r, DOMAINS if args.all else [args.domain])
        elif args.phase == "C":
            if not args.all and not args.domain:
                raise SplitError("--phase C 需要 --domain <域> 或 --all")
            _run_phase_c(r, MIXIN_DOMAINS if args.all else [args.domain])
        elif args.phase == "D":
            _run_phase_d(r)
        if r.writing:
            return _final_report(ws, True)
        print("\n[split] 只对账模式：以上 %d 个批次均未写盘。"
              "确认无误后去掉 --check/--dry-run 执行。" % len(r.planned))
        return 0
    except SplitError as e:
        print("\n[split] 中止（未写盘）：%s" % e)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
