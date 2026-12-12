# -*- coding: utf-8 -*-
"""字段 schema 自检（阶段 B5a）。

设计目标：**在没有游戏文件、没有起服务、没有缓存的环境里也能跑通**。
所以主流程全是"读源码做静态检查"，只有最后一段 API 核验是"沙箱可用时才跑"的可选项。

用法（在 Program 目录下）：
    python -B -X utf8 selftest_schema.py
    python -B -X utf8 selftest_schema.py --verbose        # 打印全部未覆盖清单
    python -B -X utf8 selftest_schema.py --no-api         # 跳过沙箱核验
    python -B -X utf8 selftest_schema.py --api-base http://127.0.0.1:8851

检查项
------
 1  schema.validate() 全绿（id / path 语法 / type / range / clamp / page / container）
 2  import 无副作用：不经 server / wtlib，且 app.schema 能用命名空间包方式 import
 3  path 模板语义：render() 渲染结果与现有代码写法一致；template_of() 可归一化
 4  page 合法 + link 指向的 kind 真实存在（从源码静态发现，不 import server）
 5  effects 标记与"人工判定表"+ 代码规则一致（详见 EFFECTS_TRUTH / _effects_rule_check）
 6  每个 effects=True 都有 EFFECTS_EVIDENCE 依据（防止"随手标一下"）
 7  to_api() 可 JSON 序列化、summary 自洽
 8  覆盖率报告（不 FAIL，只打印）：代码里出现过但 schema 未声明的路径/叶子

退出码：0 = 全绿；1 = 有 FAIL。
"""

from __future__ import annotations

import ast
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

PROG = Path(__file__).resolve().parent
SERVER_PY = PROG / "server.py"
APP_DIR = PROG / "app"
SCHEMA_PY = APP_DIR / "schema.py"

RESULTS = []      # [(级别, 编号, 文案)]  级别 FAIL / WARN / PASS / INFO / SKIP
VERBOSE = "--verbose" in sys.argv


def ok(tag, msg):
    RESULTS.append(("PASS", tag, msg))


def fail(tag, msg):
    RESULTS.append(("FAIL", tag, msg))


def warn(tag, msg):
    RESULTS.append(("WARN", tag, msg))


def skip(tag, msg):
    RESULTS.append(("SKIP", tag, msg))


def info(tag, msg):
    RESULTS.append(("INFO", tag, msg))


# ---------------------------------------------------------------- 载入 schema

def load_schema():
    """优先用 importlib 直接按文件加载（不依赖 app 包是否已被别人改造）。"""
    import importlib.util

    spec = importlib.util.spec_from_file_location("_wt_schema_under_test", SCHEMA_PY)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ---------------------------------------------------------------- 源码静态发现

def _iter_ast_funcs(tree, cls_name="Store"):
    """遍历 Store 类里的方法（返回 (类名, 函数节点)）。"""
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == cls_name:
            for sub in node.body:
                if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    yield sub


def discover_kinds():
    """静态发现全部 kind 名，不 import server。

    来源：① server.py 里 class Store 的 `_kind_*` 方法；② app/kinds/*.py 里
    `@register_kind("x")` / `register_kind("x", ...)` 的字面量。
    """
    kinds = {}
    if SERVER_PY.is_file():
        tree = ast.parse(SERVER_PY.read_text(encoding="utf-8", errors="replace"))
        for fn in _iter_ast_funcs(tree):
            if fn.name.startswith("_kind_"):
                kinds[fn.name[len("_kind_"):]] = "server.py:L%d" % fn.lineno
    if APP_DIR.is_dir():
        for py in sorted((APP_DIR / "kinds").rglob("*.py")) if (APP_DIR / "kinds").is_dir() else []:
            try:
                tree = ast.parse(py.read_text(encoding="utf-8", errors="replace"))
            except Exception:
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, (ast.Name, ast.Attribute)):
                    fname = getattr(node.func, "id", None) or getattr(node.func, "attr", None)
                    if fname == "register_kind" and node.args and \
                            isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                        kinds.setdefault(node.args[0].value, "%s:L%d" % (py.name, node.lineno))
    return kinds


# 形如 blk 路径的字面量（与 schema 的 path 同一套写法）
_PATH_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*/[A-Za-z0-9_\.\[\]\{\} =/,%\-]*$")
_PATH_ROOTS = (
    "commonWeapons", "weaponSlots", "WeaponSlots", "sensors", "nightVision", "armor",
    "DamageParts", "damage", "VehiclePhys", "Engine", "Mass", "ammoStowages",
    "modifications", "gamedata", "config", "lang", "wpcost", "weapon_presets",
    "flights", "bullet", "bomb", "rocket",
)


def _looks_like_path(s):
    if not isinstance(s, str) or not (3 <= len(s) <= 160) or "/" not in s:
        return False
    if s.startswith(("http", "/api", "ui.", "web/", "docs/", "%s", "C:", "\\")):
        return False
    if not _PATH_RE.match(s):
        return False
    return s.split("/", 1)[0] in _PATH_ROOTS


_SET_LEAF_FUNCS = ("set_float", "set_int", "set_str", "set_bool", "set_vec2", "set_scalar_or_vec")


def _kind_sources():
    """产出 (kind 名, 函数 AST, 来源标签)：同时覆盖
    ① server.py 里残留的 `_kind_*`（重构后应为 0 个）；② app/kinds/*.py 的 @register_kind 函数。
    重构把 89 个 kind 搬到 app/kinds/* 之后，只扫 server.py 会得到 0 个样本 → 覆盖率永远是 0/0，
    等于这项自检静默失效（本次实测发现），所以必须两边都扫。
    """
    if SERVER_PY.is_file():
        tree = ast.parse(SERVER_PY.read_text(encoding="utf-8", errors="replace"))
        for fn in _iter_ast_funcs(tree):
            if fn.name.startswith("_kind_"):
                yield fn.name[len("_kind_"):], fn, "server.py:L%d" % fn.lineno
    kinds_dir = APP_DIR / "kinds"
    if kinds_dir.is_dir():
        for py in sorted(kinds_dir.glob("*.py")):
            try:
                tree = ast.parse(py.read_text(encoding="utf-8", errors="replace"))
            except Exception:
                continue
            for fn in [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
                kname = None
                for d in fn.decorator_list:
                    if isinstance(d, ast.Call) and d.args \
                            and isinstance(d.args[0], ast.Constant) \
                            and isinstance(d.args[0].value, str) \
                            and (getattr(d.func, "id", None) or getattr(d.func, "attr", None)) == "register_kind":
                        kname = d.args[0].value
                if kname:
                    yield kname, fn, "%s:L%d" % (py.name, fn.lineno)


def scrape_code_facts(kinds_only=True):
    """静态抽取代码里的"字段事实"：路径字面量、set_* 的字段名叶子。

    返回 dict：
      paths      : {路径字面量: {kind 名…}}
      leaves     : {叶子名: {kind 名…}}
      kinds_src  : {kind 名: 来源行号}
    """
    paths, leaves, kinds_src = {}, {}, {}
    for kname, fn, src in _kind_sources():
        kinds_src[kname] = src
        for node in ast.walk(fn):
            if isinstance(node, ast.Constant) and _looks_like_path(node.value):
                paths.setdefault(node.value, set()).add(kname)
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                    and node.func.attr in _SET_LEAF_FUNCS and len(node.args) >= 2 \
                    and isinstance(node.args[1], ast.Constant) \
                    and isinstance(node.args[1].value, str):
                leaves.setdefault(node.args[1].value, set()).add(kname)
            # `for f in ("limits", "limitsTable"):` 这类"字段名元组"也是代码里的字段名事实来源
            elif isinstance(node, ast.For) and isinstance(node.iter, (ast.Tuple, ast.List)):
                for el in node.iter.elts:
                    if isinstance(el, ast.Constant) and isinstance(el.value, str) \
                            and re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", el.value) \
                            and len(el.value) > 2:
                        leaves.setdefault(el.value, set()).add(kname)
    return {"paths": paths, "leaves": leaves, "kinds_src": kinds_src}


# ---------------------------------------------------------------- 检查 1：schema.validate

def check_validate(sc):
    errs = sc.validate()
    if errs:
        for e in errs:
            fail("1-validate", e)
    else:
        ok("1-validate", "schema.validate() 全绿（%d 个字段）" % len(sc.FIELDS))


# ---------------------------------------------------------------- 检查 2：import 无副作用

def check_import_purity(sc):
    heavy = [m for m in ("server", "wtlib", "devices", "avionics", "meshsrv",
                         "collision_decode", "app.core", "app.registry")
             if m in sys.modules]
    if heavy:
        fail("2-import", "载入 schema 时连带 import 了重模块（会在没装游戏的环境里直接炸）：%r" % heavy)
    else:
        ok("2-import", "schema 只依赖标准库，未拉起 server/wtlib/devices 等重模块")

    # 命名空间包方式 import：python -c "import app.schema"
    py = sys.executable
    code = ("import sys; sys.path.insert(0, %r); import app.schema as s; "
            "bad=[m for m in ('server','wtlib','devices') if m in sys.modules]; "
            "print(len(s.FIELDS), bad)" % str(PROG))
    try:
        p = subprocess.run([py, "-B", "-X", "utf8", "-c", code], capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=120)
    except Exception as e:
        fail("2-import", "子进程 import app.schema 失败：%r" % (e,))
        return
    if p.returncode != 0:
        fail("2-import", "`python -c \"import app.schema\"` 失败（app 包可能被改重了）：\n%s"
             % (p.stderr or "").strip()[-1500:])
        return
    out = (p.stdout or "").strip().splitlines()[-1] if p.stdout else ""
    if "[]" not in out:
        fail("2-import", "import app.schema 后 sys.modules 里出现了重模块：%s" % out)
        return
    ok("2-import", "`import app.schema` 通过且无副作用（字段数 %s）" % out.split(" ", 1)[0])


# ---------------------------------------------------------------- 检查 2b：静态 import 白名单

_ALLOWED_IMPORTS = {"__future__", "typing", "json", "dataclasses", "math", "re", "collections"}


def check_imports_static():
    """AST 静态检查：schema.py 顶部只允许标准库里的少数模块，禁止相对 import。

    运行时检查（check_import_purity）是黑名单，这里补白名单，双保险。
    """
    if not SCHEMA_PY.is_file():
        fail("2b-imports", "找不到 %s" % SCHEMA_PY)
        return
    tree = ast.parse(SCHEMA_PY.read_text(encoding="utf-8"))
    bad = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                root = a.name.split(".")[0]
                if root not in _ALLOWED_IMPORTS:
                    bad.append("import %s" % a.name)
        elif isinstance(node, ast.ImportFrom):
            if node.level and node.level > 0:
                bad.append("相对 import（from %s%s）" % ("." * node.level, node.module or ""))
            elif (node.module or "").split(".")[0] not in _ALLOWED_IMPORTS:
                bad.append("from %s import ..." % (node.module or ""))
    if bad:
        fail("2b-imports", "schema.py 出现不允许的 import：%r（只允许标准库 %s，且禁止相对 import）"
             % (bad, sorted(_ALLOWED_IMPORTS)))
    else:
        ok("2b-imports", "静态 import 白名单通过（只用标准库，无相对 import）")


# ---------------------------------------------------------------- 检查 3：path 模板语义

def check_path_semantics(sc):
    cases = [
        ("commonWeapons/Weapon{blk}/bullets", {"blk": "x.blk"},
         "commonWeapons/Weapon{blk=x.blk}/bullets"),
        ("Weapon{blk,trigger}/shotFreq", {"blk": "a", "trigger": "gunner0"},
         "Weapon{blk=a,trigger=gunner0}/shotFreq"),
        ("DamageParts/{group}/{name}/hp", {"group": "hull", "name": "body"},
         "DamageParts/hull/body/hp"),
        ("{belt}/bullet[{index}]/mass", {"belt": "b1", "index": "2"},
         "b1/bullet[2]/mass"),
    ]
    bad = 0
    for path, sel, want in cases:
        got = sc.render(path, **sel)
        if got != want:
            fail("3-path", "render(%r, %r) = %r，期望 %r" % (path, sel, got, want))
            bad += 1
    # template_of 归一化：代码里的 {blk=%s} 写法要和 schema 的 {blk} 对上
    pairs = [
        ("commonWeapons/Weapon{blk=%s}/shotFreq", "commonWeapons/Weapon{blk}/shotFreq"),
        ("sensors/sensor{blk=%s}/blk", "sensors/sensor{blk}/blk"),
        ("commonWeapons/Weapon{blk=%s,trigger=%s}/bullets",
         "commonWeapons/Weapon{blk,trigger}/bullets"),
    ]
    for raw, want in pairs:
        got = sc.template_of(raw)
        if got != want:
            fail("3-path", "template_of(%r) = %r，期望 %r" % (raw, got, want))
            bad += 1
    # 每个声明字段的模板都必须是"稳定"的（模板的模板 = 自己）
    for f in sc.FIELDS:
        t1 = sc.template_of(f.path)
        t2 = sc.template_of(t1)
        if t1 != t2:
            fail("3-path", "%s：模板归一化不稳定 %r != %r" % (f.id, t1, t2))
            bad += 1
        if t1 != f.path:
            info("3-path", "%s：path 可归一化为 %r（声明里写法冗余但合法）" % (f.id, t1))
    if not bad:
        ok("3-path", "path 模板语法/渲染/归一化 %d 组用例全过" % (len(cases) + len(pairs)))


# ---------------------------------------------------------------- 检查 4：page / link 合法

def check_pages_links(sc, kinds):
    bad = 0
    # page
    for f in sc.FIELDS:
        if f.page not in sc.PAGES:
            fail("4-page", "%s：page=%r 不在 PAGES 内" % (f.id, f.page))
            bad += 1
    used_pages = sorted({f.page for f in sc.FIELDS})
    if len(used_pages) < 6:
        fail("4-page", "只覆盖了 %d 个 page（%s），低于 6 个的门槛" % (len(used_pages), used_pages))
        bad += 1
    # link → kind 必须真实存在（静态发现；发现不到就跳过，不误报）
    links = sorted({f.link for f in sc.FIELDS if f.link})
    if not kinds:
        skip("4-link", "源码里没发现任何 kind（server.py/app/kinds 都没有？），跳过 link 校验")
    else:
        for k in links:
            if k not in kinds:
                fail("4-link", "link=%r 在代码里找不到对应 kind（现有 %d 个 kind）" % (k, len(kinds)))
                bad += 1
    # link 为空只允许出现在"本期没有 kind 写它、但读侧已被 effects 影响"的字段
    for f in sc.FIELDS:
        if not f.link and not f.effects:
            warn("4-link", "%s：既没有 link 也没有 effects 标记（说明它没有写入入口？）" % f.id)
    # BLOCK 的 link 也要命中真实 kind
    for b in getattr(sc, "BLOCKS", []):
        if kinds and b.link and b.link not in kinds:
            fail("4-link", "BLOCK %s：link=%r 在代码里找不到对应 kind" % (b.id, b.link))
            bad += 1
    blk_pages = sorted({b.page for b in getattr(sc, "BLOCKS", [])})
    if not bad:
        ok("4-page", "page 覆盖 %d 个（%s）；link %d 个全部命中真实 kind（共发现 %d 个 kind）；"
                     "BLOCKS 覆盖 page %d 个（%s）"
           % (len(used_pages), ",".join(used_pages), len(links), len(kinds),
              len(blk_pages), ",".join(blk_pages)))


# ---------------------------------------------------------------- 检查 5：effects 人工判定表
#
# 【判定规则（2026-12 lead 拍板，把这条当唯一口径）】
# 满足**任一**条件就是 effects=True：
#   (a) 有 kind 写它，且走 write_with_effects()；
#   (b) 已启用改装件的 effects 里确实出现过该叶子/该段；
#   (c) 读写链路经过 effective() / overrides_of()。
# 三条都不满足才允许 False。lead 明确"仅读侧依据也接受"（即 (c) 单独成立即可）。
#
# 本文件用三层校验：
#   ① EFFECTS_TRUTH —— 独立抄写的人工判定表（**不是从 schema 反推**），写死期望值；
#   ② 两条代码规则 —— Weapon 已知被覆写叶子 / effects 整段替换的 section，必须 True；
#   ③ 依据标记 —— 每个 effects=True 的 EFFECTS_EVIDENCE 必须以"规则(a)/(b)/(c)"开头，
#      防止后人随手标 True 却给不出属于哪一条。

# 人工判定表：id → 是否可能被"已启用改装件 effects"覆写。
# 这张表是**独立抄写**的（不是从 schema 反推），抄写依据见 EFFECTS_EVIDENCE 与 docs/知识库 §56。
EFFECTS_TRUTH = {
    # —— 必须 effects=True（写它不走 write_with_effects 就会被盖回；或读侧按 effects 口径）
    "weapon_shot_freq": True,
    "weapon_reload_time": True,
    "weapon_speed_yaw": True,
    "weapon_speed_pitch": True,
    "weapon_fire_cone_angle": True,
    "weapon_accuracy_gnd": True,
    "weapon_bullets": True,
    "night_vision_noise_factor": True,
    "night_vision_light_mult": True,
    "night_vision_resolution": True,
    "sensor_blk_ref": True,
    "weapon_accuracy_air": True,
    "weapon_err_targetting": True,
    "weapon_limits": True,
    "weapon_limits_table": True,
    # —— 明确不参与 effects 覆写
    "damage_part_armor_thickness": False,
    "damage_part_armor_quality": False,
    "damage_part_hp": False,
    "damage_part_effective_thickness_max": False,
    "damage_part_kinetic_equiv": False,
    "damage_part_cumulative_equiv": False,
    "damage_part_armor_class": False,
    "damage_part_generic_damage_mult": False,
    "stowage_slot_count": False,
    "wpcost_ammo_count": False,
    "wpcost_max_count": False,
    "weapon_file_bullets_cartridge": False,
    "weapon_file_is_bullet_belt": False,
    "ammo_explosive_mass": False,
    "ammo_bullet_speed": False,
    "ammo_bullet_mass": False,
    "wpcost_preset_req_modification": False,
    "ammo_mod_req_modification": False,
    "engine_horse_powers": False,
    "engine_max_rpm": False,
    "trans_max_fwd_speed": False,
    "trans_max_ang_speed": False,
    "mech_drive_gear_radius": False,
    "mech_main_gear_ratio": False,
    "mech_side_gear_ratio": False,
    "air_engine_power": False,
    "air_engine_rpm_max_allowed": False,
    "air_engine_thrust_max0": False,
    "air_compressor_power0": False,
    "air_mass_takeoff": False,
    "air_max_fuel_mass0": False,
    "air_loadout_max_mass": False,
    "optics_gunner_zoom_out_fov": False,
    "optics_gunner_zoom_in_fov": False,
    "optics_commander_zoom_out_fov": False,
    "radar_weapon_targets_max": False,
    "radar_transiver_range": False,
    "radar_transiver_range_max": False,
    "smoke_engine_radius": False,
    "smoke_engine_effect_time": False,
    "smoke_engine_activate_time": False,
    "smoke_grenade_shell_rad": False,
    "smoke_grenade_time": False,
    "wpcost_value": False,
    "wpcost_req_exp": False,
    "wpcost_cost_gold": False,
    "catalog_battle_rating": False,
    "wpcost_economic_rank_arcade": False,
    "crew_earned_experience": False,
    "crew_skill_points": False,
    "crew_ace_experience": False,
    "crew_qualification_code": False,
}

# 代码规则：走 write_with_effects / effective() 的 Weapon 叶子 —— 无论谁声明，只要
# 出现在载具 blk 的 commonWeapons/Weapon{blk}/ 下，就必须 effects=True。
EFFECT_WEAPON_LEAVES = (
    "bullets", "shotFreq", "reloadTime", "speedYaw", "speedPitch",
    "fireConeAngle", "accuracyGnd", "accuracyAir", "errTargetting",
)
# 代码规则：effects 会整段替换的 section（_EFFECT_SECTION_SEL / _effects_entries 注释）
EFFECT_SECTION_ROOTS = ("sensors", "nightVision")


def check_effects(sc):
    bad = 0
    # 5.1 与人工判定表一致
    unknown = [f.id for f in sc.FIELDS if f.id not in EFFECTS_TRUTH]
    for fid in unknown:
        fail("5-effects", "%s：人工判定表里没有这一项（新增字段必须同时更新 EFFECTS_TRUTH）" % fid)
        bad += 1
    stale = [k for k in EFFECTS_TRUTH if sc.by_id(k) is None]
    for k in stale:
        warn("5-effects", "人工判定表里的 %s 已不在 FIELDS 里（清理一下）" % k)
    for f in sc.FIELDS:
        if f.id in EFFECTS_TRUTH and f.effects != EFFECTS_TRUTH[f.id]:
            fail("5-effects", "%s：schema effects=%r，人工判定=%r"
                 % (f.id, f.effects, EFFECTS_TRUTH[f.id]))
            bad += 1
    # 5.2 代码规则：Weapon 下的已知被覆写叶子必须 effects=True
    for f in sc.FIELDS:
        if f.container != "unit":
            continue
        segs = sc.split_path(f.path)
        leaf = segs[-1] if segs else ""
        if segs and segs[0] == "commonWeapons" and leaf in EFFECT_WEAPON_LEAVES and not f.effects:
            fail("5-effects", "%s：commonWeapons/.../%s 是 write_with_effects 覆盖的叶子，必须 effects=True"
                 % (f.id, leaf))
            bad += 1
        if segs and segs[0] in EFFECT_SECTION_ROOTS and f.container == "unit" and not f.effects:
            fail("5-effects", "%s：%s/ 是 effects 整段替换的 section，顶层字段必须 effects=True"
                 % (f.id, segs[0]))
            bad += 1
    # 5.3 每个 effects=True 必须有依据，且依据要挂在某条规则上
    for f in sc.FIELDS:
        ev = (sc.EFFECTS_EVIDENCE.get(f.id) or "").strip()
        if f.effects and not ev:
            fail("5-effects", "%s：effects=True 但 EFFECTS_EVIDENCE 没写依据" % f.id)
            bad += 1
        elif f.effects and "规则(" not in ev:
            fail("5-effects", "%s：依据没标属于哪条规则（要以 规则(a)/(b)/(c) 开头）" % f.id)
            bad += 1
    # 5.4 反向：不需要 effects 的字段如果给了依据，说明推导混乱（只提示）
    for k in sc.EFFECTS_EVIDENCE:
        f = sc.by_id(k)
        if f is not None and not f.effects:
            warn("5-effects", "%s：effects=False 却写了 EFFECTS_EVIDENCE（应清掉或改标 True）" % k)
    if not bad:
        ok("5-effects", "effects 标记与人工判定表(%d 项)+代码规则(a)(b)(c)一致；%d 个 effects 字段都有规则依据"
           % (len(EFFECTS_TRUTH), sum(1 for f in sc.FIELDS if f.effects)))
    # 5.5 read_effective 规则
    for f in sc.FIELDS:
        if f.read_effective and not f.effects:
            fail("5-effects", "%s：read_effective 只能在 effects 字段上" % f.id)
            bad += 1


# ---------------------------------------------------------------- 检查 5b：能力面（type / op / BLOCKS）

def check_caps(sc, kinds):
    """检查本期新增的两项能力**真的被用上了**（否则等于没做）：

    * `vec2` / `blk` 在 TYPES 里，且至少各有一个字段用；
    * `op ∈ {set,del,toggle}`，且至少有 del/toggle 的声明（配 op_notes）；
    * `BLOCKS` 非空、可查询、link 命中真实 kind。
    """
    bad = 0
    for t in ("vec2", "blk"):
        if t not in sc.TYPES:
            fail("5b-caps", "TYPES 里没有 %r（lead 已拍板要支持）" % t)
            bad += 1
    by_type = {}
    for f in sc.FIELDS:
        by_type.setdefault(f.type, []).append(f.id)
    for t in ("vec2", "blk"):
        if t in sc.TYPES and not by_type.get(t):
            fail("5b-caps", "type=%r 已声明但没有任何字段用它（能力空转）" % t)
            bad += 1
    for t, ids in sorted(by_type.items()):
        info("5b-caps", "type=%-5s %2d 个：%s" % (t, len(ids), ", ".join(ids[:6]) + (" …" if len(ids) > 6 else "")))
    # vec2/blk 的形状约束
    for f in sc.FIELDS:
        if f.type == "blk" and (f.range is not None or f.clamp):
            fail("5b-caps", "%s：type=blk 不允许 range/clamp" % f.id)
            bad += 1
        if f.type == "vec2" and f.range is not None and not f.unit:
            warn("5b-caps", "%s：vec2 带 range 但没写 unit（range 是按分量解释的）" % f.id)
    # op
    for f in sc.FIELDS:
        if f.op not in sc.OPS:
            fail("5b-caps", "%s：op=%r 不在 %r" % (f.id, f.op, sc.OPS))
            bad += 1
        if f.op != "set" and not str(f.op_notes or "").strip():
            fail("5b-caps", "%s：op=%s 缺 op_notes" % (f.id, f.op))
            bad += 1
    non_set = [f for f in sc.FIELDS if f.op != "set"]
    if not non_set:
        fail("5b-caps", "没有任何 op != set 的字段声明（del/toggle 能力空转）")
        bad += 1
    else:
        info("5b-caps", "op 非 set 的字段 %d 个：%s"
             % (len(non_set), ", ".join("%s(%s)" % (f.id, f.op) for f in non_set)))
    # BLOCKS
    if not getattr(sc, "BLOCKS", None):
        fail("5b-caps", "BLOCKS 为空（整段/整块增删没有声明）")
        bad += 1
    else:
        for b in sc.BLOCKS:
            if b.op not in sc.OPS:
                fail("5b-caps", "BLOCK %s：op=%r 非法" % (b.id, b.op))
                bad += 1
            if b.page not in sc.PAGES:
                fail("5b-caps", "BLOCK %s：page=%r 非法" % (b.id, b.page))
                bad += 1
            if not str(b.doc or "").strip():
                fail("5b-caps", "BLOCK %s：没写 doc" % b.id)
                bad += 1
            if sc.by_id(b.id) is not None:
                fail("5b-caps", "BLOCK %s 与 FIELD 撞 id" % b.id)
                bad += 1
            if kinds and b.link and b.link not in kinds:
                fail("5b-caps", "BLOCK %s：link=%r 找不到真实 kind" % (b.id, b.link))
                bad += 1
        if sc.block(sc.BLOCKS[0].id) is None:
            fail("5b-caps", "BLOCKS 索引不可用（block() 取不到第一项）")
            bad += 1
        if sum(len(sc.blocks_by_page(p)) for p in sc.PAGES) != len(sc.BLOCKS):
            fail("5b-caps", "blocks_by_page() 求和 != BLOCKS 长度")
            bad += 1
        info("5b-caps", "BLOCKS %d 条：%s"
             % (len(sc.BLOCKS), ", ".join("%s(%s)" % (b.id, b.op) for b in sc.BLOCKS)))
    if not bad:
        ok("5b-caps", "type 能力（vec2/blk）与 op 能力（del/toggle）+ BLOCKS 都已落地且被使用")


# ---------------------------------------------------------------- 检查 5c：apply_block（BLOCK 统一入口）

class _FakeName(str):
    """模拟 blk 的 Name（str 子类）；apply_block 只依赖 str 相等语义。"""


def _N(s):
    return _FakeName(s)


def check_apply_block(sc):
    """apply_block 扩展选项的纯函数断言（不 import server/wtlib，不需要游戏文件）。

    覆盖：del / del+replace（恢复快照）/ toggle+create_missing / 多组（BLOCK.values）/
    select 占位模板 / entry 模式（重名键 list 按 entry_key 匹配）/ 边界返回 False。
    """
    if not hasattr(sc, "apply_block"):
        fail("5c-apply", "schema 没有 apply_block（BLOCK 统一入口缺失）")
        return
    bad = 0

    def t(cond, msg):
        nonlocal bad
        if not cond:
            fail("5c-apply", msg)
            bad += 1

    try:
        # 1) del 删除 + 幂等
        tree = {_N("sensors"): [{_N("x"): ["1"]}], _N("keep"): ["v"]}
        t(sc.apply_block(tree, "sensors_drop", False, key_factory=_N) is True, "del 删除未返回 True")
        t("sensors" not in [str(k) for k in tree] and list(tree) == [_N("keep")], "del 删错/多删键")
        t(sc.apply_block(tree, "sensors_drop", False, key_factory=_N) is False, "del 重复删未返回 False")
        # 2) del + replace（恢复快照；键型必须走 key_factory）
        tree = {}
        t(sc.apply_block(tree, "sensors_drop", True, key_factory=_N,
                         replace=lambda: [{"cs": 1}]) is True, "del+replace 未写回")
        t(list(tree.keys()) == [_N("sensors")] and isinstance(list(tree)[0], _FakeName),
          "del+replace 键型不对（应为 Name 型，不是裸 str）")
        # 3) toggle 增删 + create_missing 补建中间节点
        tree = {}
        t(sc.apply_block(tree, "engine_smoke_block", True, key_factory=_N, create_missing=True,
                         missing_factory=lambda name: [{}], create=lambda: [{}]) is True,
          "toggle on + create_missing 未建块")
        t(list(tree) == [_N("modifications")]
          and _N("tank_engine_smoke_screen_system") in tree[_N("modifications")][0],
          "toggle 建的中间节点/块位置不对")
        t(sc.apply_block(tree, "engine_smoke_block", True, key_factory=_N) is False,
          "toggle 重复 on 未返回 False")
        t(sc.apply_block(tree, "engine_smoke_block", False, key_factory=_N) is True, "toggle off 未删块")
        # 4) 多组（BLOCK.values 驱动：damage_parts_aps_groups 三组）
        dmg = {_N("aps_shields"): [{}], _N("aps_sensors"): [{}],
               _N("aps_launchers"): [{}], _N("hull"): [{}]}
        tree = {_N("DamageParts"): [dmg]}
        t(sc.apply_block(tree, "damage_parts_aps_groups", False, key_factory=_N) is True,
          "多组删除未返回 True")
        t([str(k) for k in dmg] == ["hull"], "多组删除误删普通部件组")
        # 5) select 占位模板（wpcost {unit}/modifications/{mod}）
        tree = {_N("germ_x"): {_N("modifications"): {_N("a"): ["1"]}}}
        t(sc.apply_block(tree, "wpcost_mod_entry", True, key_factory=_N,
                         select={"unit": "germ_x", "mod": "laser"}, create=lambda: [{}]) is True,
          "select 模板 on 未写条目")
        t(sc.apply_block(tree, "wpcost_mod_entry", False, key_factory=_N,
                         select={"unit": "germ_x", "mod": "laser"}) is True,
          "select 模板 off 未删条目")
        t(sc.apply_block(tree, "wpcost_mod_entry", True, key_factory=_N,
                         select={"unit": "germ_x"}, create=lambda: [{}]) is False,
          "缺占位取值未返回 False")
        # 6) entry 模式（weapon_presets 的 preset list，按 entry_key=name 匹配）
        wps = {_N("preset"): [{_N("name"): ["a"]}, {_N("name"): ["b"]}]}
        tree = {_N("weapon_presets"): wps}
        t(sc.apply_block(tree, "weapon_presets_entry", True, key_factory=_N,
                         select={"preset": "c"}, create=lambda: {_N("name"): ["c"]}) is True,
          "entry 模式 append 未生效")
        t([str(p[_N("name")][0]) for p in wps[_N("preset")]] == ["a", "b", "c"],
          "entry append 未保序")
        t(sc.apply_block(tree, "weapon_presets_entry", False, key_factory=_N,
                         select={"preset": "a"}) is True, "entry 模式删除未生效")
        t([str(p[_N("name")][0]) for p in wps[_N("preset")]] == ["b", "c"],
          "entry 删除误删其它条目")
        t(_N("preset") in wps, "entry 删除把 preset 键删掉了（应保留 list）")
        # 7) 边界
        t(sc.apply_block({}, "no_such_block", False) is False, "未知 block_id 未返回 False")
        t(sc.apply_block({_N("weapon_presets"): {_N("preset"): []}},
                         "weapon_presets_entry", False, key_factory=_N) is False,
          "entry 缺 select 未返回 False")
    except Exception as e:
        fail("5c-apply", "apply_block 断言抛异常：%r" % (e,))
        return
    if not bad:
        ok("5c-apply", "apply_block 扩展选项断言全过（del/replace/toggle/create_missing/多组/select/entry）")


def check_apply_block_coverage(sc):
    """静态统计 apply_block 覆盖的 BLOCK 数：AST 扫 app/** 与 devices.py 的第 2 个实参。

    返回 {known, covered, missing}；未覆盖的 BLOCK 只 WARN（接线是逐步的），
    调用未声明的 block_id 直接 FAIL（拼错会静默无效，必须拦）。
    """
    ids = set()
    files = sorted(APP_DIR.rglob("*.py")) if APP_DIR.is_dir() else []
    dv = PROG / "devices.py"
    if dv.is_file():
        files.append(dv)
    for py in files:
        try:
            tree = ast.parse(py.read_text(encoding="utf-8", errors="replace"))
        except Exception:
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            fn = node.func
            name = getattr(fn, "attr", None) or getattr(fn, "id", None)
            if name != "apply_block":
                continue
            if len(node.args) >= 2 and isinstance(node.args[1], ast.Constant) \
                    and isinstance(node.args[1].value, str):
                ids.add(node.args[1].value)
    known = {b.id for b in getattr(sc, "BLOCKS", [])}
    covered = sorted(ids & known)
    unknown = sorted(ids - known)
    miss = sorted(known - ids)
    info("5c-cover", "apply_block 覆盖 BLOCK %d/%d：%s"
         % (len(covered), len(known), ",".join(covered) or "-"))
    if unknown:
        fail("5c-cover", "apply_block 调用了未声明的 block_id：%s" % unknown)
    if miss:
        warn("5c-cover", "未走 apply_block 的 BLOCK %d 个：%s" % (len(miss), ",".join(miss)))
    if covered:
        ok("5c-cover", "apply_block 统一入口已覆盖 %d 条 BLOCK（%s）"
           % (len(covered), ",".join(covered)))
    else:
        fail("5c-cover", "没有任何 BLOCK 走 apply_block（统一入口空转）")
    return {"known": sorted(known), "covered": covered, "missing": miss}


# ---------------------------------------------------------------- 检查 6：对外视图

def check_api_view(sc):
    try:
        payload = sc.to_api()
        text = json.dumps(payload, ensure_ascii=False)
    except Exception as e:
        fail("6-api", "to_api() 不可 JSON 序列化：%r" % (e,))
        return
    bad = 0
    if payload.get("status") != "declared-only":
        fail("6-api", "to_api().status 应为 declared-only（本期只声明不接线）")
        bad += 1
    if payload.get("version") != 2:
        fail("6-api", "to_api().version 应为 2（v2 = 增补 vec2/blk + op + blocks）")
        bad += 1
    if payload.get("counts", {}).get("total") != len(sc.FIELDS):
        fail("6-api", "counts.total 与 FIELDS 长度不一致")
        bad += 1
    if sum(payload.get("counts", {}).get("byPage", {}).values()) != len(sc.FIELDS):
        fail("6-api", "counts.byPage 求和 != 字段总数")
        bad += 1
    if sum(payload.get("counts", {}).get("byType", {}).values()) != len(sc.FIELDS):
        fail("6-api", "counts.byType 求和 != 字段总数")
        bad += 1
    if sum(payload.get("counts", {}).get("byOp", {}).values()) != len(sc.FIELDS):
        fail("6-api", "counts.byOp 求和 != 字段总数")
        bad += 1
    if len(payload.get("blocks") or []) != len(getattr(sc, "BLOCKS", [])):
        fail("6-api", "to_api().blocks 与 BLOCKS 长度不一致")
        bad += 1
    if not bad:
        ok("6-api", "to_api() 可序列化（%d 字节，v2：%d 字段 + %d 整段声明），counts 自洽"
           % (len(text), len(payload.get("fields") or []), len(payload.get("blocks") or [])))


# ---------------------------------------------------------------- 检查 7：覆盖率（只报不判）

def check_coverage(sc, facts, kinds):
    declared_tpl = {sc.template_of(f.path): f.id for f in sc.FIELDS}
    declared_leaves = set()
    for f in sc.FIELDS:
        segs = sc.split_path(f.path)
        if segs:
            declared_leaves.add(segs[-1])
    # 代码里的字符串字面量要分两类：**文件路径**（gamedata/xxx.blk 之类，和字段表无关）
    # 与**字段路径**（commonWeapons/.../bullets 之类）。只有后者能跟 schema 比。
    FILE_ROOTS = ("gamedata", "config", "lang", "work", "data", "weapon_presets",
                  "flightmodels", "flightModels", "sensors", "unit", "units")
    code_paths, code_files = {}, {}
    for raw, ks in facts["paths"].items():
        root = raw.split("/", 1)[0]
        # 顶层 section 名 + 至少 2 段才算"字段路径"；gamedata/** 这类一律算文件路径
        if root in FILE_ROOTS and (raw.endswith(".blk") or raw.endswith(".bin") or raw.endswith(".csv")):
            code_files[raw] = ks
        else:
            code_paths[raw] = ks
    # A) 字段路径字面量覆盖
    hit, miss = [], []
    for raw, ks in sorted(code_paths.items()):
        tpl = sc.template_of(raw)
        if tpl in declared_tpl:
            hit.append((tpl, declared_tpl[tpl], sorted(ks)))
        else:
            miss.append((raw, sorted(ks)))
    # B) 叶子名覆盖
    code_leaves = facts["leaves"]
    leaf_hit = sorted(l for l in code_leaves if l in declared_leaves)
    leaf_miss = sorted(l for l in code_leaves if l not in declared_leaves)
    # C) kind 覆盖：有多少 kind 至少被一个字段的 link 认领
    linked = {f.link for f in sc.FIELDS if f.link}
    kinds_covered = sorted(k for k in kinds if k in linked)
    kinds_missing = sorted(k for k in kinds if k not in linked)

    rate = (100.0 * len(hit) / len(code_paths)) if code_paths else 0.0
    info("7-cover", "字段路径字面量：代码 %d 条 / schema 命中 %d 条 / 命中率 %.1f%%"
         % (len(code_paths), len(hit), rate))
    info("7-cover", "文件路径字面量 %d 条（gamedata/config/lang/work 等，与字段表无关）"
         % len(code_files))
    info("7-cover", "叶子名：代码 %d 个 / schema 声明 %d 个 / 命中 %d 个"
         % (len(code_leaves), len(declared_leaves), len(leaf_hit)))
    info("7-cover", "kind 覆盖：%d/%d 个 kind 有字段声明"
         % (len(kinds_covered), len(kinds)))
    if VERBOSE:
        for tpl, fid, ks in hit:
            info("7-cover", "  命中 %-60s → %-32s (%s)" % (tpl, fid, ",".join(ks)))
        for raw, ks in miss:
            info("7-cover", "  未声明字段路径 %-52s (%s)" % (raw, ",".join(ks)))
        for l in leaf_miss[:80]:
            info("7-cover", "  未声明叶子 %-40s (%s)" % (l, ",".join(sorted(code_leaves[l]))[:60]))
    else:
        info("7-cover", "（--verbose 可看未声明的路径/叶子明细）")
    info("7-cover", "未声明字段路径 %d 条；未声明叶子 %d 个" % (len(miss), len(leaf_miss)))
    info("7-cover", "未覆盖 kind %d 个：%s"
         % (len(kinds_missing), ",".join(kinds_missing) if kinds_missing else "-"))
    return {"paths": {"code": len(code_paths), "hit": len(hit), "miss": [m[0] for m in miss]},
            "files": {"code": len(code_files)},
            "leaves": {"code": len(code_leaves), "declared": len(declared_leaves),
                       "hit": leaf_hit, "miss": leaf_miss},
            "kinds": {"total": len(kinds), "covered": kinds_covered,
                      "missing": kinds_missing}}


# ---------------------------------------------------------------- 检查 8：沙箱可用时的 API 核验（可选）

# 抽样核验表：样本车 → 该页面返回里"必须有"的键（证明 schema 声明的字段真实存在）
API_SAMPLES = {
    "tank": {
        "unit": "germ_pzkpfw_vi_ausf_b_tiger_iih",
        "need": [
            ("engine", ("horsePowers", "maxRPM")),
            ("turret", ("speedYaw", "speedPitch", "effective", "overrides")),
            ("turret.effective", ("shotFreq", "fireConeAngle", "accuracyGnd", "bullets")),
            ("optics", ("gunner", "commander")),
            ("optics.gunner", ("zoomOutFov", "zoomInFov")),
            ("transmission", ("maxFwdSpeed", "maxAngSpeed", "driveGearRadius",
                              "mainGearRatio", "sideGearRatio")),
            ("smoke", ("grenade", "engine")),
            ("br", ("battleRating", "battleRatings")),
        ],
    },
    "ammo": {
        "unit": "germ_pzkpfw_vi_ausf_b_tiger_iih",
        "need": [
            ("weapons[0]", ("vehicleBullets", "effectiveBullets", "shotFreqOverrides",
                            "bulletOverrides")),
            ("weapons[0].stats", ("shotFreq", "bulletsCartridge", "isBulletBelt")),
        ],
    },
}


def _get(base, path, timeout=25):
    with urllib.request.urlopen(base + path, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _pick_ready_base(argv):
    bases = []
    for i, a in enumerate(argv):
        if a == "--api-base" and i + 1 < len(argv):
            bases.append(argv[i + 1])
    bases += ["http://127.0.0.1:8851", "http://127.0.0.1:8850"]
    why = "8851/8850 都没起或都不可达"
    for b in bases:
        try:
            st = _get(b, "/api/status", timeout=6)
        except Exception:
            continue
        if st.get("ready"):
            return b, None
        why = "%s 起了但 ready=false（还在预热/同步）" % b
    return None, why


def check_api(argv, sc):
    if "--no-api" in argv:
        skip("8-api", "--no-api：跳过沙箱只读核验")
        return
    base, why = _pick_ready_base(argv)
    if not base:
        skip("8-api", "沙箱不可用（%s）→ 跳过；静态检查不依赖它" % why)
        return
    bad = 0
    tol = 0
    for case, spec in API_SAMPLES.items():
        path = ("/api/tank/" if case in ("tank", "ammo") else "/api/") + spec["unit"]
        try:
            data = _get(base, path, timeout=90)
        except Exception as e:
            if isinstance(e, urllib.error.HTTPError) and e.code == 503:
                skip("8-api", "%s 还没就绪（503），跳过这一项" % case)
                continue
            fail("8-api", "GET %s%s 失败：%r" % (base, path, e))
            bad += 1
            continue
        for keypath, fields in spec["need"]:
            node = data
            for seg in keypath.split("."):
                if seg.endswith("[0]"):
                    node = (node or {}).get(seg[:-3]) if isinstance(node, dict) else None
                    node = node[0] if isinstance(node, list) and node else None
                else:
                    node = node.get(seg) if isinstance(node, dict) else None
            if not isinstance(node, dict):
                if case == "ammo" and keypath.startswith("weapons"):
                    tol += 1
                    continue        # 装甲车没炮文件时 weapons 可能为空，不算错
                fail("8-api", "%s/%s 不是 dict（schema 里这些字段在真实载具上不存在？）" % (case, keypath))
                bad += 1
                continue
            missing = [f for f in fields if f not in node]
            if missing:
                fail("8-api", "%s/%s 缺字段 %r（真实数据里没有 → schema 声明有误）"
                     % (case, keypath, missing))
                bad += 1
    bad += check_api_armor(sc, base)
    if not bad:
        ok("8-api", "沙箱 %s 只读核验通过：抽样页面的字段在真实载具上都存在%s"
           % (base, "（部分项因数据为空跳过）" if tol else ""))


# /api/tank 的 parts[] 把 blk 叶子换成了界面别名；这里做别名 → blk 叶子的映射，
# 用来核对 schema 里 DamageParts/* 的声明在真实载具上确实存在（比"猜"强）。
PART_ALIAS = {
    "armorThickness": "thickness",
    "armorQuality": "quality",
    "armorEffectiveThicknessMax": "max",
    "hp": "hp",
    "genericArmorQuality": "ke",
    "cumulativeArmorQuality": "ce",
    "kineticProtectionEquivalent": "keEra",
    "cumulativeProtectionEquivalent": "ceEra",
    "armorClass": "class",
}



def check_api_armor(sc, base):
    """核对 DamageParts/* 声明：从样本车 parts[] 的 own/groupDefaults 里找同名叶子。"""
    unit = API_SAMPLES["tank"]["unit"]
    try:
        data = _get(base, "/api/tank/" + unit, timeout=90)
    except Exception as e:
        warn("8-api", "装甲字段核验取数失败（%r）" % (e,))
        return 0
    seen = set()          # 真实出现的 blk 叶子名（own / groupDefaults 里有值的）
    seen_alias = set()    # 页面暴露的别名（值可能是 null，但键存在）
    for p in (data.get("parts") or []):
        seen_alias.update(str(k) for k in p)
        for blk in ("own", "groupDefaults"):
            node = p.get(blk)
            if isinstance(node, dict):
                seen.update(str(k) for k in node)
    # 飞机专用部件字段（air_part）不在坦克样本上核验
    declared = [f for f in sc.FIELDS
                if f.container == "unit" and sc.split_path(f.path)[:1] == ["DamageParts"]
                and f.link != "air_part"]
    hit = [f.id for f in declared
           if f.path.rsplit("/", 1)[-1] in seen
           or PART_ALIAS.get(f.path.rsplit("/", 1)[-1], "") in seen_alias]
    if not declared:
        return 0
    if len(hit) == len(declared):
        ok("8-api", "装甲字段核验：%d/%d 个 DamageParts 声明在样本车 %s 的 real 数据里命中"
           % (len(hit), len(declared), unit))
        return 0
    miss = [f.id for f in declared if f.id not in hit]
    warn("8-api", "装甲字段核验：%d/%d 命中，未命中 %r（页面可能不暴露这些叶子，需人工确认）"
         % (len(hit), len(declared), miss))
    return 0


# ---------------------------------------------------------------- 主流程

def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    print("=" * 78)
    print("WTModTool 字段 schema 自检（只声明不接线 · 静态为主）")
    print("=" * 78)
    if not SCHEMA_PY.is_file():
        print("FATAL：找不到 %s" % SCHEMA_PY)
        return 1
    sc = load_schema()
    kinds = discover_kinds()
    info("0-meta", "schema: %s（%d 个字段 / %d 个 page）"
         % (SCHEMA_PY, len(sc.FIELDS), len({f.page for f in sc.FIELDS})))
    info("0-meta", "静态发现 kind %d 个（server.py + app/kinds/*.py）" % len(kinds))

    check_validate(sc)
    check_import_purity(sc)
    check_imports_static()
    check_path_semantics(sc)
    check_pages_links(sc, kinds)
    check_effects(sc)
    check_caps(sc, kinds)
    check_apply_block(sc)
    ab_cov = check_apply_block_coverage(sc)
    check_api_view(sc)
    facts = scrape_code_facts()
    cov = check_coverage(sc, facts, kinds)
    check_api(sys.argv, sc)

    print()
    order = {"FAIL": 0, "WARN": 1, "PASS": 2, "SKIP": 3, "INFO": 4}
    for lvl, tag, msg in sorted(RESULTS, key=lambda r: (order.get(r[0], 9), r[1])):
        print("[%-4s] %-12s %s" % (lvl, tag, msg))
    nfail = sum(1 for r in RESULTS if r[0] == "FAIL")
    nwarn = sum(1 for r in RESULTS if r[0] == "WARN")
    npass = sum(1 for r in RESULTS if r[0] == "PASS")
    nskip = sum(1 for r in RESULTS if r[0] == "SKIP")
    print()
    print("-" * 78)
    print("汇总：PASS %d / FAIL %d / WARN %d / SKIP %d" % (npass, nfail, nwarn, nskip))
    _wr = sc.wiring_report()
    _checked = _bare = _kfiles = 0
    for _p in sorted((APP_DIR / "kinds").rglob("*.py")):
        _t = _p.read_text(encoding="utf-8", errors="replace")
        _checked += len(re.findall(r"_set_(?:float|int|str|bool)_checked\(", _t))
        _bare += len(re.findall(r"(?<!_)\bW\.set_(?:float|int|str|bool)\(", _t))
        _kfiles += 1
    print("接线（声明驱动）：checked 写点 %d 处（%d 个 kind 文件）/ 剩余裸 W.set_* %d 处"
          % (_checked, _kfiles, _bare))
    print("接线（声明面）：clamp 字段 %d / 参数 %d / paramKinds %d；其中静态字面量可对上的 FIELD.id 见 _cov_wire（下限，不是上限）"
          % (_wr["clampFields"], _wr["params"], _wr["paramKinds"]))
    print("运行期已触达字段：%d 个（/api/schema 的 wiring.seenFields；实例跑写操作后才增长）"
          % _wr["seenFields"])
    print("字段：%d 个；effects=%d；readEffective=%d；page=%d；容器=%d"
          % (len(sc.FIELDS), sum(1 for f in sc.FIELDS if f.effects),
             sum(1 for f in sc.FIELDS if f.read_effective),
             len({f.page for f in sc.FIELDS}), len({f.container for f in sc.FIELDS})))
    _types, _ops = {}, {}
    for f in sc.FIELDS:
        _types[f.type] = _types.get(f.type, 0) + 1
        _ops[f.op] = _ops.get(f.op, 0) + 1
    print("类型：%s" % ", ".join("%s=%d" % kv for kv in sorted(_types.items())))
    print("op  ：%s；整段/整块 BLOCKS %d 条（%s）"
          % (", ".join("%s=%d" % kv for kv in sorted(_ops.items())),
             len(getattr(sc, "BLOCKS", [])),
             ", ".join("%s=%d" % (o, sum(1 for b in sc.BLOCKS if b.op == o))
                       for o in sc.OPS if any(b.op == o for b in sc.BLOCKS)) or "无"))
    print("apply_block：覆盖 BLOCK %d/%d（%s）"
          % (len(ab_cov["covered"]), len(ab_cov["known"]),
             ", ".join(ab_cov["covered"]) or "-"))
    print("覆盖率：字段路径字面量 %d/%d（%.1f%%）；叶子名 %d/%d；kind %d/%d"
          % (cov["paths"]["hit"], cov["paths"]["code"],
             (100.0 * cov["paths"]["hit"] / cov["paths"]["code"]) if cov["paths"]["code"] else 0.0,
             len(cov["leaves"]["hit"]), cov["leaves"]["declared"],
             len(cov["kinds"]["covered"]), cov["kinds"]["total"]))
    print("结果：%s" % ("全绿 ✅" if nfail == 0 else "有 %d 项 FAIL ❌" % nfail))
    return 0 if nfail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
