# -*- coding: utf-8 -*-
"""B0 golden 快照：采集只读 API + 对比基线（重构"行为不变"的唯一证据）。

思路
----
1. 对**专用临时实例**（默认 127.0.0.1:8852，沙箱目录 refactor2/sandbox-golden）按
   **固定顺序** GET 一组只读接口，响应归一化后存进 golden/baseline.json
   （重构前采集，一旦生成不得覆盖）；
2. 重构后再采集一次，和基线逐路径对比：有差异打印「json 路径 → 期望/实际」（最多 50 条），
   退出码非 0；
3. **确定性**：同一份代码连续采集两遍必须逐字节零 diff（collect 内部固定跑两遍自检，
   非确定性直接报错、不写基线）；归一化规则见 NORMALIZATION_NOTES；
4. **namespace 用例**（防"重构把模块命名空间搞丢"）：在沙箱里 import server，取
   sorted(dir(server)) 与 hasattr(server, ...) 关键名字。HTTP 用例查不出
   `from app.core import *` 漏回导这类问题（那个名字可能没被 HTTP 入口用到）。
   对比规则：**只允许新增名字，不允许减少**（减少 = 回导漏了，退出码非 0 并列出丢失的名字）。

防"假零 diff"（重要）
---------------------
* golden **永远自己拉一个临时实例**：每次采集前从仓库增量同步代码、校验沙箱里
  server.py 与仓库 sha1 一致，采集结束即停止；**绝不复用** frontend 常驻的 8851；
* 目标端口（默认 8852）已被占用 → 直接报错退出，不"借用"别人的进程；
* 日志头部会打印：沙箱 server.py sha1、沙箱构建时间、本次同步统计；
* 采集前后各校验一次仓库源码 sha1；采集期间代码被改动 → 直接失败（结果不可信）。
* 前端用 8851（`sandbox.py serve` 后台任务），golden 用 8852/8853，互不干扰。
* **`baseline --source-head`**：基线用 `git archive HEAD` 解到临时目录后采集
  （端口 8853），不读工作树 → 基线永远来自 HEAD commit，任何时刻可复现。

覆盖面（不只是 /api/*）
-----------------------
* JSON 用例：40 个 /api/*（含 status / units / tank / ammo / air / devices /
  radar-simple / air-simple / avionics / mesh(X光) / pending / fieldoptions …）；
* **静态资源等价用例**：GET / · /i18n/data-zh.js · /i18n/i18n.js ·
  /vendor/viewer3d.js · /favicon.ico · /api/img/<车> · /api/icon/…（状态码 +
  Content-Type + 关键特征，必要时长度/摘要；**不比全量 body**）；
  这一组专治"ROOT/TOOL_DIR 被抽进 app/ 导致静态文件 404/500 但 JSON 全零 diff"；
* **pathcheck 用例**：实例内 import server，断言 ROOT/index.html 可读、
  TOOL_DIR/server.py 可读、CROSS_MANIFEST/COUNTRY_MANIFEST 父目录 = TOOL_DIR、
  W.GAME 存在、/api/status.integrity.ok=true；
* **namespace 用例**：dir(server) 只增不减；
* **forward 正向断言**（只在 compare/repeat 跑，不进基线等价对比）：
  B3 的 /js/ 外置脚本可访问、首页水印/免费声明、integrity。

子命令
------
  python tools/golden.py baseline            # 采集基线 → golden/baseline.json（已存在则拒绝）
  python tools/golden.py collect             # 只采集（开发调试）→ golden/last.json
  python tools/golden.py compare             # 与基线对比（退出码 0=零 diff / 1=有差异）
  python tools/golden.py repeat              # 确定性自检：连续采集两遍，零 diff 才过
  python tools/golden.py namespace           # 只跑 namespace 用例并打印
  python tools/golden.py list                # 列出用例清单与基线信息

常用参数：--case a,b 只跑子集；--max-diff N；--baseline 路径；--clean 采完删专用沙箱。
环境变量：WT_GOLDEN_PORT（默认 8852）/ WT_GOLDEN_SANDBOX / WT_GOLDEN_BASE（指向外部实例时
只读采集、不自动起停）/ WT_PYTHON。
基线保护：`baseline` 子命令发现 baseline.json 已存在会拒绝覆盖；
只有 lead 明确批准时才能用 `--force` + 环境变量 WT_GOLDEN_OVERWRITE=1 重建。

退出码：0=通过 / 1=有差异 / 2=采集失败（服务没起、接口报错、非确定性、代码中途被改）
        / 3=基线缺失或拒绝覆盖
"""
import argparse
import fnmatch
import gzip
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

# ---------------------------------------------------------------- 路径
PROGRAM = Path(__file__).resolve().parent.parent          # 仓库 Program 目录


def _find_workspace():
    env = os.environ.get("WT_WORKSPACE")
    if env and Path(env).is_dir():
        return Path(env)
    for up in [PROGRAM] + list(PROGRAM.parents):
        if ((up / "team" / "work" / "wtmodtool" / "refactor2").is_dir()
                and (up / "_wt" / "WTModTool").is_dir()):
            return up
    return PROGRAM.parents[2] if len(PROGRAM.parents) > 2 else PROGRAM.parent


WORKSPACE = _find_workspace()
REFACTOR_DIR = WORKSPACE / "team" / "work" / "wtmodtool" / "refactor2"
GOLDEN_DIR = REFACTOR_DIR / "golden"

# ---------------------------------------------------------------- 专用临时实例
# 关键防假阳性设计（lead 要求）：
#   * golden **永远用自己的临时实例**，绝不复用 frontend 常驻的 8851；
#   * 端口默认 8852、沙箱目录默认 refactor2/sandbox-golden；
#   * 每次采集前都从仓库增量同步代码，并校验沙箱里的 server.py 与仓库 sha1 相同；
#   * 目标端口若已被占用 → 直接报错退出，不"借用"。
GOLDEN_SANDBOX = Path(os.environ.get("WT_GOLDEN_SANDBOX") or (REFACTOR_DIR / "sandbox-golden"))
GOLDEN_PORT = int(os.environ.get("WT_GOLDEN_PORT") or 8852)
GOLDEN_HEAD_PORT = int(os.environ.get("WT_GOLDEN_HEAD_PORT") or 8853)   # --source-head 专用
SANDBOX = GOLDEN_SANDBOX          # 归一化令牌 / work 根校验都用专用沙箱
PORT = GOLDEN_PORT
BASE = (os.environ.get("WT_GOLDEN_BASE") or "http://127.0.0.1:%d" % GOLDEN_PORT).rstrip("/")

# 运行期可切换的 Base（--source-head 时指向 HEAD 实例的端口）
_RUNTIME_BASE = None


def _base_url():
    return _RUNTIME_BASE or BASE

BASELINE = GOLDEN_DIR / "baseline.json"
NAMESPACE_BASELINE = GOLDEN_DIR / "namespace-baseline.json"
LAST_JSON = GOLDEN_DIR / "last.json"
LAST_META = GOLDEN_DIR / "last-meta.json"
SNAPSHOT_SOURCE = GOLDEN_DIR / "source-fingerprint.json"

PY_DEFAULT = r"F:\warrr\WarThunderOffline_0.9.5\WarThunderOffline\WarThunderOffline\runtime\python\python.exe"
SCHEMA = "wtmodtool-golden/1"
NORM_VERSION = 4

# 复用 tools/sandbox.py：沙箱没起时 golden 自己拉起来（同一命令内完成，见 _ensure_server）
_TOOLS_DIR = Path(__file__).resolve().parent
if str(_TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(_TOOLS_DIR))
try:
    import sandbox as _sandbox_tool          # noqa: E402
    _SANDBOX_IMPORT_ERR = None
except Exception as _e:                      # 允许 golden 单独拷走用（对 8850 只读采集时）
    _sandbox_tool = None
    _SANDBOX_IMPORT_ERR = _e
_AUTO_STARTED = False
_HEAD_TREE = None        # --source-head 临时目录（Program/）
_HEAD_COMMIT = None      # --source-head 解析出的 commit sha
_HEAD_REF = None         # --source-head 传入的 ref（默认 HEAD；基线建议钉重构前 commit）

# ---------------------------------------------------------------- 预期变更登记（有意行为变更）
# 核心原则：**不许用重采基线来掩盖行为变化**。基线永远钉 c201e6d；
# 产品需求明确要改的行为，登记在这里 → compare 命中时打印 [预期变更] 并算通过；
# 没登记的变化 → 照旧 FAIL。
#
# 匹配字段：
#   case  ：用例名（compare 差异路径的第二段，如 "pending"、"tank_tig"）
#   path  ：fnmatch 风格路径（可写 "*"；相对 cases.<case> 的 `rest` 也参与匹配）
#   old   ：可选，要求**基线值**深相等（"<缺失>" 表示基线里没有这个键）
#   new   ：可选，要求**当前值**深相等（"<缺失>"）
#   reason / commit：人话原因 + 关联提交，compare 输出里会打印
ENABLE_INTENDED = True
INTENDED_CHANGES = [
    # ---- 本批有意变更 1：GET /api/ammo-chain/repair 必 500 → 405 + 明确 error（A3 已完成）----
    # 说明：probe_repair 是"正向断言用例"，本身不在基线里；这条登记的价值是
    #   (a) 记录实际契约值，将来若重采基线/换基线可直接复用；
    #   (b) 若该 case 的其它字段进入基线对比，只放行下列精确路径，不掩盖别的回归。
    {
        "case": "probe_repair",
        "path": "get.status",
        "new": 405,
        "reason": "A3：GET /api/ammo-chain/repair 从历史缺陷（必 500）改为 405 + error",
        "commit": "b5aedf0 fix(A3): 修 GET /api/ammo-chain/repair 的 payload 历史缺陷（改为 POST + GET 405）",
    },
    {
        "case": "probe_repair",
        "path": "get.state",
        "new": "ok",
        "reason": "A3：GET 明确拒绝（405）视为契约成立",
        "commit": "b5aedf0",
    },
    {
        "case": "probe_repair",
        "path": "post.status",
        "new": 200,
        "reason": "A3：修链入口改为 POST /api/ammo-chain/repair（200；单位无待补链时 ok:false 属业务语义）",
        "commit": "b5aedf0",
    },
    {
        "case": "probe_repair",
        "path": "post.state",
        "new": "ok",
        "reason": "A3：POST 200 视为契约成立",
        "commit": "b5aedf0",
    },
    # ---- 本批有意变更 2：schema 接线（第一版已落地：/api/schema 已挂；clamp 结构定型）----
    # 说明：probe_* 是正向断言用例，不在基线里；这里登记的是**实际契约值**，
    # 将来若重采基线可直接复用，且只放行下列精确路径，不掩盖别的回归。
    {
        "case": "probe_schema",
        "path": "available",
        "new": True,
        "reason": "task-16：GET /api/schema 已挂路由（200，含 fields/blocks/params/wiring）",
        "commit": "HEAD（task-16 第一版；等 lead 提交后换实际 sha）",
    },
    {
        "case": "probe_schema",
        "path": "status",
        "new": 200,
        "reason": "task-16：GET /api/schema 返回 200",
        "commit": "HEAD（task-16 第一版）",
    },
    {
        "case": "probe_schema",
        "path": "problems",
        "new": [],
        "reason": "task-16：schema 契约自洽（counts.total==len(fields)、params/wiring 齐全）",
        "commit": "HEAD（task-16 第一版）",
    },
    {
        "case": "probe_clamp",
        "path": "wired",
        "new": True,
        "reason": "task-16：越界写入返回 clamped=[{param|field, from, to}]，回读=夹紧值",
        "commit": "HEAD（task-16 第一版）",
    },
    {
        "case": "probe_clamp",
        "path": "probes[*].status",
        "new": "pass",
        "reason": "task-16：3 个越界写入探测全部 clamped 结构合法 + 回读一致",
        "commit": "HEAD（task-16 第一版）",
    },
    # ---- 模板（复制后改字段用）----
    # {"case": "pending", "path": "rows[0].new", "old": "旧文本", "new": "新文本",
    #  "reason": "……", "commit": "abc1234"},
]
# namespace 允许"减少"的名字白名单（name -> 原因）；空 = 一个都不许少
NAMESPACE_REMOVAL_ALLOW = {}


def _case_and_rest(path):
    parts = str(path).split(".", 2)
    if len(parts) >= 2 and parts[0] == "cases":
        return parts[1], (parts[2] if len(parts) > 2 else "")
    return None, str(path)


def _deep_eq(a, b):
    """JSON 深相等（_MISSING 与 "<缺失>" 特殊处理）。"""
    if a is _MISSING or b is _MISSING:
        return False
    try:
        return (json.loads(json.dumps(a, sort_keys=True, ensure_ascii=False, default=str))
                == json.loads(json.dumps(b, sort_keys=True, ensure_ascii=False, default=str)))
    except Exception:
        return a == b


def _raw_is(raw, expected):
    if expected == "<缺失>":
        return raw is _MISSING
    return _deep_eq(raw, expected)


def classify_intended(diffs):
    """把差异分两类：命中 INTENDED_CHANGES 的（预期变更）与未登记的（回归）。"""
    intended, remaining = [], []
    for d in diffs:
        case, rest = _case_and_rest(d[0])
        hit = None
        if ENABLE_INTENDED:
            for e in INTENDED_CHANGES:
                if e.get("case") != case:
                    continue
                pat = e.get("path") or "*"
                if not (fnmatch.fnmatchcase(d[0], pat) or fnmatch.fnmatchcase(rest, pat)):
                    continue
                if "old" in e and not _raw_is(d[3], e["old"]):
                    continue
                if "new" in e and not _raw_is(d[4], e["new"]):
                    continue
                hit = e
                break
        if hit is not None:
            intended.append((d, hit))
        else:
            remaining.append(d)
    return intended, remaining


def print_intended(intended):
    if not intended:
        return
    _say("")
    _say("[预期变更] %d 条（已登记，算通过）：" % len(intended))
    for d, e in intended:
        _say("  ✓ %s" % d[0])
        _say("      基线 %s → 当前 %s" % (d[1], d[2]))
        _say("      原因：%s（关联：%s）" % (e.get("reason") or "?", e.get("commit") or "?"))


# ---------------------------------------------------------------- 归一化规则
# 只抹「运行期噪声」，不抹数据：
#   * 键名命中 VOLATILE_KEYS → 值替换成 SENTINEL（保留键，能发现"键被删了"）
#   * 字符串里的已知绝对路径根 → 令牌（<GAME>/<SANDBOX>/<APPDATA>/<PROGRAM>/<LOCALAPPDATA>/<TEMP>），
#     保留相对子路径（文件引用仍然参与对比）
#   * 反斜杠统一成正斜杠（避免 Windows 路径转义影响可读性）
# 刻意**不**做：
#   * 不按正则抹所有 "YYYY-MM-DD hh:mm:ss"：/api/units 的 releaseDate 是真实数据
#     （2024-03-13 00:00:00），抹掉会丢覆盖；
#   * 不抹 32/64 位 hex：当前所有响应里的 hash 都是从游戏数据派生的稳定值，抹了反而查不出问题；
#   * 不抹 "time"：弹药目录里 rocket/propulsion/time 是燃烧时间（真实数值）。
# 真正的时间戳/耗时/日志只出现在下面这些已知键里（status.log* / at / elapsedMs / cached …），
# 已全部覆盖；新增用例时必须复核归一化规则（见 NORMALIZATION_NOTES）。
SENTINEL = "<VOLATILE>"
# 按键名归一化：这些键名在任何用例里都只可能是运行期噪声（日志/耗时/缓存命中/进度）
VOLATILE_KEYS = {
    "elapsedms", "elapsed", "cached", "cachesize", "cachehit",
    "at", "bakedat", "lastinstall", "warmup", "sync", "busy", "progress",
    "log", "logja", "loglangs",
    "ms", "duration", "took", "durationms",
}
# 按**精确 json 路径**归一化：宿主机实时状态，不是工具行为。
#   为什么不用键名 global：业务字段里也有同名键——`cases.pathcheck.game` 是游戏目录路径
#   （已被路径令牌化），`cases.namespace.flags.PORT/SYNC` 是 hasattr 结果；
#   用 global 键会误伤它们。所以这里逐个路径列。
VOLATILE_PATHS = {
    # 游戏本体是否在运行（tasklist 实时探测；玩家开着游戏就 true）
    "cases.status.game",
    # 当前机器上 python 进程数（tasklist 采样，多 agent/沙箱并行时 5/14 乱跳）
    "cases.status.python",
    # 端口：部署配置（8850 玩家 / 8851 dev / 8852 golden / 8853 基线采集）
    "cases.status.port",
}
NORMALIZATION_NOTES = [
    "键名在 %s 内 → 值记为 <VOLATILE>（时间戳/耗时/缓存命中/日志/进度）" % sorted(VOLATILE_KEYS),
    "按精确路径归一化 → <VOLATILE>（宿主机实时状态，不算工具行为）：%s" % sorted(VOLATILE_PATHS),
    "已知绝对路径根替换为令牌：<GAME> <SANDBOX> <APPDATA> <PROGRAM> <LOCALAPPDATA> <TEMP>；反斜杠统一成 /",
    "releaseDate / rocket.propulsion.time 等真实数据**不**归一化",
    "同一代码必须能收敛到「连续两遍逐字节零 diff」（collect 内置收敛自检）",
    "v2：port 加入易变键；旧基线读入时用当前规则重新归一化一次（无需重写基线文件）",
    "v3：python（实时 python 进程数）加入易变键",
    "v4：宿主机实时状态改为精确路径归一化（status.game / status.python / status.port），"
    "避免误伤 pathcheck.game、namespace.flags.PORT 这类业务字段",
]

# ---------------------------------------------------------------- 用例清单
# 样本单位取自 selftest_api.py / selftest_mesh.py / selftest_avionics.py 里现成可用的
TIG = "germ_pzkpfw_vi_ausf_b_tiger_iih"        # 虎王 H：装甲/残骸最多（selftest_mesh 默认）
GEP = "germ_flakpz_1a2_Gepard"                  # 猎豹 1A2：SPAA + 雷达（selftest_api 默认）
MK108 = "gamedata/weapons/cannonMK108.blk"      # Me 262 机炮（selftest_api 用过）

HTTP_CASES = [
    # name, path, timeout(s), 说明
    # 注意：/api/tank 等页面接口会**预注入自定义武器**（zz_ 开头的 blk + lang 条目），
    # 属于内存副作用；所以 status / sync / pending 这三个"反映内存状态"的用例
    # 必须放在**最后**，两遍采集才落在同一个状态上（见文件末尾注释）。
    ("units", "/api/units", 180, "单位索引（3896 条）"),
    ("techtree", "/api/techtree", 120, "科技树布局（shop.blk 派生）"),
    ("tank_tig", "/api/tank/" + TIG, 240, "坦克页：装甲板/生效值/动力/传动"),
    ("tank_gep", "/api/tank/" + GEP, 240, "坦克页：SPAA（雷达车）"),
    ("unit_legacy", "/api/unit/" + GEP, 240, "旧地址 /api/unit/<uid> 兼容路由"),
    ("ammo_gep", "/api/ammo/" + GEP, 240, "弹药页：弹链/弹种/挂点/改装件"),
    ("ammo_me262", "/api/ammo/me-262a-1a", 240, "弹药页：飞机机炮"),
    ("air_me262", "/api/air/me-262a-1a", 240, "飞机页：气动/发动机/机翼"),
    ("air_f4e", "/api/air/f-4e", 240, "飞机页：喷气机/挂载上限"),
    ("devices_gep", "/api/devices/" + GEP, 240, "设备块页：APS/激光/热成像/供电"),
    ("electronics_gep", "/api/electronics/" + GEP, 120, "电子设备页"),
    ("aps_gep", "/api/aps/" + GEP, 120, "APS 主动防护页"),
    ("avionics_me262", "/api/avionics/me-262a-1a", 300, "航电页：火控/RWR/雷达目录"),
    ("radar_simple_gep", "/api/radar-simple/" + GEP, 120, "雷达改写（GET dryRun，无参）"),
    ("radar_simple_params",
     "/api/radar-simple/" + GEP + "?searchRange=30&scanPeriod=1.5&sector=60&displayRange=20&targets=8",
     120, "雷达改写（GET dryRun，带参）"),
    ("air_simple_me262",
     "/api/air-simple/me-262a-1a?maneuver=1.1&stability=1.05&speed=0.95&strength=1.1",
     120, "气动改写（GET dryRun，kind 入口）"),
    ("airhardpoints_me262", "/api/airhardpoints/me-262a-1a", 120, "挂点/挂架页"),
    ("mesh_tig", "/api/mesh/" + TIG, 600, "3D 网格：伤害模型+车身（碰撞体几何来源）"),
    ("mesh_air_xray", "/api/mesh/me-262a-1a?xray=1", 600, "3D 网格：飞机 X 光（结构件/碰撞解码）"),
    ("lang_zh", "/i18n/zh.json", 120, "多语言资源 zh（静态 /i18n/ 路由）"),
    ("lang_en", "/i18n/en.json", 120, "多语言资源 en"),
    ("fieldoptions", "/api/fieldoptions", 60, "弹药字段可选值"),
    ("materials", "/api/materials", 120, "装甲材料表"),
    ("materials_detail", "/api/materials-detail", 120, "装甲材料明细"),
    ("attachables", "/api/attachables", 120, "可挂载件清单"),
    ("weaponnames", "/api/weaponnames", 120, "武器名索引"),
    ("ammo_library", "/api/ammo-library", 600, "弹链库（缓存视图）"),
    ("ammo_catalog", "/api/ammo-catalog", 900, "弹药目录（缓存视图）"),
    ("ammo_detail", "/api/ammo-detail?blk=" + MK108, 120, "单份武器 blk 明细"),
    ("slope_effect", "/api/slope-effect", 120, "slope_effect 预设"),
    ("explosives", "/api/explosives", 120, "炸药类型页"),
    ("overheat", "/api/overheat", 120, "过热参数页"),
    ("flag_list", "/api/flag/list", 120, "国旗清单"),
    ("cross_nation", "/api/cross-nation", 60, "跨国复制清单/国家"),
    ("config", "/api/config", 60, "游戏路径配置（只读字段）"),
    ("ammo_chain", "/api/ammo-chain?unit=" + GEP, 120, "弹药链诊断"),
    ("modsync_unit", "/api/modification-sync?unit=" + GEP, 120, "改装件同步状态"),
    # ↓ 以下 3 个反映"当前内存状态"，必须最后采（前面 tank/ammo 页会有内存副作用）
    ("pending", "/api/pending", 60, "待改动明细（只读；含前面页面预注入的条目）"),
    ("status", "/api/status", 60, "服务状态：ready/units/版本/完整性/游戏路径"),
    ("sync", "/api/sync", 60, "启动与同步进度信封"),
]

# 派生用例：不额外发请求，从已有响应里提取子结构（让 collision / 3D 结构单独可定位）
DERIVED_CASES = [
    ("collision_tig", "mesh_tig", "碰撞体：stats.collision* + source=collision 的子块"),
    ("collision_air", "mesh_air_xray", "飞机碰撞/结构：submeshes 的 collision 来源子块"),
]

# ---------------------------------------------------------------- 静态资源等价用例
# 教训（frontend-web 抓到的真实回归）：阶段 A 把 `Path(__file__).parent` 抽进 app/core.py，
# 结果 ROOT/TOOL_DIR 变成 Program/app/ → GET / 变 500、/i18n /vendor 变 404，
# 而 43 个 /api/* 用例全部零 diff（JSON 结构没变，只是静态路径挂了）。
# 所以必须外加「静态资源 + 路径自检」两类用例。
#
# 只比状态码 / Content-Type / 关键特征（+ 必要时长度/摘要），不比全量 body——避免前端改版噪声。
#   keep_len / keep_sha：是否参与长度/字节摘要等价对比。
#   features：必须为 True 的关键特征名（见 _collect_static）。
STATIC_EQUIV_CASES = [
    # name, path, timeout, keep_len, keep_sha, features, note
    ("static_home", "/", 120, False, False, ("html", "wm", "notice"),
     "首页：200 + text/html + 水印 id=wm + 免费声明（长度/字节**不比**：前端 B3 会改版）"),
    ("static_i18n_zh", "/i18n/data-zh.js", 120, True, True, ("javascript",),
     "中文语言包：静态 /i18n/ 路由（长度+摘要都比：data-*.js 不许手改）"),
    ("static_i18n_js", "/i18n/i18n.js", 120, True, False, ("javascript",),
     "i18n 运行时：200 + javascript + 长度"),
    ("static_vendor_viewer3d", "/vendor/viewer3d.js", 120, True, True, ("javascript",),
     "3D 视图模块：静态 /vendor/ 路由（长度+摘要）"),
    ("static_favicon", "/favicon.ico", 60, True, True, ("svg",),
     "内联 SVG favicon：200 + image/svg+xml"),
    ("static_img", "/api/img/" + TIG, 120, True, True, ("image",),
     "载具大图（二进制，最容易被 TOOL_DIR/ROOT 错位搞挂）"),
    ("static_icon", "/api/icon/radar", 120, True, True, ("image",),
     "图标（/api/icon 路由，二进制）"),
]

# ---------------------------------------------------------------- 正向断言（不进 baseline 等价对比）
# 这些是"当前工作树应该成立、但基线（HEAD）本来就不同"的项——比如前端 B3 才引入 web/js。
# 只在校验当前实例时断言，不写进 baseline 做等价对比，否则基线永远红。
FORWARD_CASES_NOTE = [
    "GET / 返回 text/html 且含 id=wm 水印与免费声明（与基线等价，但这里再正向断言一次）",
    "GET / 引用的 /js/ 外置脚本全部 200 + javascript，且至少一个 > 100KB（B3 新功能）",
    "GET /api/status 的 integrity.ok === true（免费声明完整性）",
]

# pathcheck 用例：在实例进程里 import server，校验 ROOT/TOOL_DIR/清单父目录/游戏目录
# 本地运行状态文件（.gitignore 里，不在 HEAD 里，但会影响接口响应）：
#   例如 tank 页会按 _custom_weapons.json 预注入自定义武器（zz_*），
#   不带上它 HEAD 实例与工作树实例的 status.dirty/pending 就会不同。
# HEAD 基线里复制它们，并把 sha1 记进基线 meta（可追溯）。
LOCAL_STATE_FILES = ("config.json", "_custom_weapons.json", "_ammo_unlocks.json",
                     "_cross_nation.json", "_change_country.json")

REQUIRED_NAMES = ("STORE", "Store", "Handler", "main", "already_running",
                  "wpcost_weapon_key", "SYNC", "PORT", "ROOT")


# ---------------------------------------------------------------- 基础工具
def _say(msg, quiet=False):
    if not quiet:
        print(msg, flush=True)


def _canonical(obj):
    """确定性序列化（字节级）：sort_keys + 紧凑分隔符 + UTF-8 原字符。"""
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _sha256(obj):
    return hashlib.sha256(_canonical(obj)).hexdigest()


def _fmt(v, n=200):
    try:
        s = json.dumps(v, ensure_ascii=False, sort_keys=True, default=str)
    except Exception:
        s = repr(v)
    s = s.replace("\n", "\\n")
    return s if len(s) <= n else s[:n] + "…"


def _same_path(a, b):
    if not a or not b:
        return False
    try:
        return Path(a).resolve() == Path(b).resolve()
    except Exception:
        return str(a).lower() == str(b).lower()


def _find_python():
    for cand in (os.environ.get("WT_PYTHON"), PY_DEFAULT):
        if cand and Path(cand).is_file():
            return cand
    return sys.executable


PYTHON = _find_python()


class CollectionError(RuntimeError):
    pass


class NondeterministicError(RuntimeError):
    def __init__(self, diffs):
        self.diffs = diffs
        super().__init__("连续两次采集不一致（%d 条）" % len(diffs))


# ---------------------------------------------------------------- HTTP
def _http_json(path, timeout, quiet=False):
    url = _base_url() + path
    last = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"Accept": "application/json, */*"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read()
                enc = (r.headers.get("Content-Encoding") or "").lower()
            if enc == "gzip":
                raw = gzip.decompress(raw)
            return json.loads(raw.decode("utf-8"))
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")
            last = "HTTP %s %s → %s" % (e.code, path, body[:300])
            # 4xx 是真实错误（没有就绪 / 参数不对），重试没意义
            if 400 <= e.code < 500:
                raise CollectionError(last)
        except Exception as e:
            last = "%s → %r" % (path, e)
        if attempt < 2:
            time.sleep(1.0)
    raise CollectionError(last or ("%s 采集失败" % path))


def _http_raw(path, timeout):
    """GET 原始字节：返回 (status, content_type, body_bytes)；HTTP 错误码也当数据返回。"""
    url = _base_url() + path
    try:
        req = urllib.request.Request(url, headers={"Accept": "*/*"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
            status = r.status
            ctype = r.headers.get("Content-Type") or ""
            enc = (r.headers.get("Content-Encoding") or "").lower()
    except urllib.error.HTTPError as e:
        return e.code, (e.headers.get("Content-Type") or ""), e.read()
    if enc == "gzip":
        raw = gzip.decompress(raw)
    return status, ctype, raw


def _server_status(timeout=10):
    try:
        return _http_json("/api/status", timeout)
    except Exception:
        return None


def _sha1_file(path):
    try:
        h = hashlib.sha1()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()
    except Exception:
        return None


def _read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return None


def _repo_source_hashes():
    """仓库里决定行为的源文件 sha1（用来证明"本次采集跑的是当前代码"）。

    阶段 A/B 之后大部分逻辑在 `app/**`（core/registry/kinds/store/...），
    所以 app 下所有 .py 也纳入哨兵：采集中途被人改一个字都会判红。
    """
    out = {}
    names = ("server.py", "wtlib.py", "devices.py", "meshsrv.py", "avionics.py",
             "collision_decode.py", "integrity.py", "gameloc.py", "web/index.html")
    for n in names:
        out[n] = _sha1_file(PROGRAM / n)
    app = PROGRAM / "app"
    if app.is_dir():
        for p in sorted(app.rglob("*.py")):
            if "__pycache__" in p.parts:
                continue
            out["app/" + p.relative_to(app).as_posix()] = _sha1_file(p)
    return out


def _print_instance_header(meta, sync_result, quiet=False, mode="worktree", extra=None):
    """把"本次用的是哪个实例、跑的是哪份代码"打到日志开头（防假零 diff 自证）。"""
    extra = extra or {}
    _say("[golden] ===== 本次采集实例 =====", quiet)
    if mode == "head":
        _say("[golden] 模式：--source-head（git archive HEAD，不读工作树）", quiet)
        _say("[golden] HEAD commit = %s" % extra.get("commit"), quiet)
        _say("[golden] 端口 %d / 临时目录 %s" % (GOLDEN_HEAD_PORT, extra.get("tree")), quiet)
        _say("[golden] HEAD server.py sha1=%s（与 git blob 校验一致）" % extra.get("server_sha1"), quiet)
    else:
        meta = meta or {}
        src = (meta.get("source") or {})
        server_sha = (src.get("server.py") or {}).get("sha1") or _sha1_file(GOLDEN_SANDBOX / "server.py")
        _say("[golden] 模式：工作树（从仓库增量同步到专用沙箱）", quiet)
        _say("[golden] 端口 %d / 沙箱 %s" % (GOLDEN_PORT, GOLDEN_SANDBOX), quiet)
        _say("[golden] 沙箱 server.py sha1=%s（与仓库同源校验一致）" % server_sha, quiet)
        _say("[golden] 沙箱构建于 %s；本次同步：新增 %s / 更新 %s / 未变 %s / 删除 %s"
             % (meta.get("builtAt") or "?",
                (sync_result or {}).get("added"), (sync_result or {}).get("updated"),
                (sync_result or {}).get("unchanged"), (sync_result or {}).get("removed")), quiet)
    _say("[golden] 实例由 golden.py 临时拉起，采集结束即停止（不复用任何常驻实例）", quiet)


def _port_listener(port):
    if _sandbox_tool is None:
        return None
    try:
        return _sandbox_tool._port_listener_pid(port)
    except Exception:
        return None


def _git(args, cwd=None):
    p = subprocess.run(["git", "-C", str(cwd or (PROGRAM.parent))] + list(args),
                       capture_output=True)
    return p.returncode, p.stdout, p.stderr


def _head_commit(ref="HEAD"):
    rc, out, err = _git(["rev-parse", ref])
    if rc != 0:
        raise CollectionError("git rev-parse %s 失败：%s"
                              % (ref, (err or b"").decode("utf-8", "replace")[:300]))
    return out.decode("utf-8", "replace").strip()


def _prepare_head_tree(ref="HEAD", quiet=False):
    """把某个 ref（默认 HEAD）的 Program 解到临时目录（git archive，不碰工作树）。

    基线要钉**重构前**的 commit，因为 HEAD 会随团队提交往前跑：
        python tools/golden.py baseline --source-head c201e6d
    """
    import io
    import tarfile
    sha = _head_commit(ref)
    root = REFACTOR_DIR / "tmp" / ("head-%s" % sha[:12])
    if root.exists():
        shutil.rmtree(root, ignore_errors=True)
    root.mkdir(parents=True, exist_ok=True)
    # core.autocrlf=false：本机 core.autocrlf=true，直接 archive 会把文本文件转成 CRLF，
    # 导致静态资源字节长度/摘要和"仓库原样"不一致（基线/对比出现假 diff）。
    rc, out, err = _git(["-c", "core.autocrlf=false", "archive", "--format=tar", ref, "Program"])
    if rc != 0:
        raise CollectionError("git archive %s 失败：%s"
                              % (ref, (err or b"").decode("utf-8", "replace")[:500]))
    with tarfile.open(fileobj=io.BytesIO(out)) as tf:
        tf.extractall(str(root))
    head_prog = root / "Program"
    if not (head_prog / "server.py").is_file():
        raise CollectionError("%s 解包里没有 Program/server.py" % ref)
    # 本地运行状态（.gitignore，不在版本库）：config.json 决定游戏目录；
    # _custom_weapons.json 等会被接口读取（如 tank 页预注入自定义武器）。
    # 只复制这些"本地状态"，不混入任何工作树代码文件。
    copied = []
    for n in LOCAL_STATE_FILES:
        src = PROGRAM / n
        if src.is_file():
            shutil.copy2(src, head_prog / n)
            copied.append(n)
    _say("[golden] HEAD 已解包：%s（commit %s；本地状态 %s）"
         % (head_prog, sha[:12], ", ".join(copied) or "无"), quiet)
    return head_prog, sha


def _status_on(port, timeout=3):
    """直接问某个端口的 /api/status（不经过 _base_url，避免模式切换时看错实例）。"""
    try:
        u = "http://127.0.0.1:%d/api/status" % int(port)
        with urllib.request.urlopen(u, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except Exception:
        return None


def _ensure_server(quiet=False, source="worktree", ref=None):
    """准备"本次采集专用的临时实例"：同步代码 → 起服务 → 等稳定。

    设计要点（防"假零 diff"）：
      * 只用自己的端口/目录，**绝不借用**别人常驻的 8851；
      * 端口已被占用 → 直接报错退出（不擅自复用/不杀别人进程）；
      * 工作树模式：从仓库增量同步并校验 server.py sha1；
      * HEAD 模式（--source-head）：git archive HEAD 到临时目录后启动，基线永远来自 HEAD；
      * 采集结束自动停止实例并清理临时目录（DSH 环境命令结束会回收子进程，起停必须自包含）。
    """
    global _AUTO_STARTED, _HEAD_TREE, _HEAD_COMMIT, _HEAD_REF, _RUNTIME_BASE, SANDBOX
    if _sandbox_tool is None:
        raise CollectionError("加载 tools/sandbox.py 失败（%r）——golden 需要它来建临时实例"
                              % (_SANDBOX_IMPORT_ERR,))

    if source == "head":
        ref = ref or "HEAD"
        if _HEAD_TREE is not None:            # 第二遍采集：复用本次命令起好的实例
            _wait_stable(quiet=quiet)
            return _server_status()
        if _status_on(GOLDEN_HEAD_PORT) is not None or _port_listener(GOLDEN_HEAD_PORT):
            raise CollectionError("端口 %d 已被占用（--source-head 专用实例），先停掉占用者"
                                  % GOLDEN_HEAD_PORT)
        head_prog, sha = _prepare_head_tree(ref, quiet=quiet)
        _HEAD_TREE, _HEAD_COMMIT, _HEAD_REF = head_prog, sha, ref
        SANDBOX = head_prog          # 归一化令牌 / cwd / work 根校验都指向 HEAD 临时目录
        _sandbox_tool.configure(head_prog, GOLDEN_HEAD_PORT)
        # 播种只读缓存（data/cache）加速启动；它们不是行为，fingerprint 不匹配会自动重建
        _sandbox_tool._seed_runtime(reseed=False, quiet=quiet)
        rc = _sandbox_tool.start(build_first=False, timeout=180, quiet=quiet)
        if rc != 0:
            raise CollectionError("HEAD 实例启动失败（rc=%s）：看 `python tools/sandbox.py --port %d logs`"
                                  % (rc, GOLDEN_HEAD_PORT))
        _RUNTIME_BASE = "http://127.0.0.1:%d" % GOLDEN_HEAD_PORT
        _AUTO_STARTED = True      # 先登记：后面任何校验失败，finally 都会把它停掉
        st = _status_on(GOLDEN_HEAD_PORT)
        if not st or not st.get("ready"):
            raise CollectionError("HEAD 实例启动后仍未就绪")
        # 校验：临时目录里的 server.py 必须等于 git ref 的 blob（防止拿错代码）
        rc2, blob, _ = _git(["show", "%s:Program/server.py" % _HEAD_REF])
        if rc2 != 0:
            raise CollectionError("git show %s:Program/server.py 失败" % _HEAD_REF)
        exp = hashlib.sha1(blob).hexdigest()
        got = _sha1_file(head_prog / "server.py")
        if exp != got:
            raise CollectionError("HEAD 实例 server.py 与 git blob 不一致（exp=%s got=%s）" % (exp, got))
        _check_work_root(st)
        _print_instance_header(None, None, quiet=quiet, mode="head",
                               extra={"commit": "%s (%s)" % (sha, _HEAD_REF),
                                      "tree": str(head_prog), "server_sha1": got})
        _wait_stable(quiet=quiet)
        _AUTO_STARTED = True
        return st

    # ---- 外部指定的 Base（只读采集，不自动起停；例如临时核对 8850）
    if source != "head" and BASE != "http://127.0.0.1:%d" % GOLDEN_PORT:
        st = _server_status()
        if not st or not st.get("ready"):
            raise CollectionError("WT_GOLDEN_BASE 指定的外部实例 %s 未就绪（golden 不会拉起它）" % BASE)
        _say("[golden] 外部 Base（只读采集，不自动起停）：%s" % BASE, quiet)
        _wait_stable(quiet=quiet)
        return st

    # ---- 工作树模式
    if _RUNTIME_BASE is not None:
        raise CollectionError("状态冲突：--source-head 实例还在跑，不能再起工作树实例")
    st = _status_on(GOLDEN_PORT)
    if st is not None:
        if _AUTO_STARTED and _same_path(st.get("work") or "", SANDBOX):
            _wait_stable(quiet=quiet)
            return st
        raise CollectionError(
            "端口 %d 已被占用：golden 只使用自己临时拉起的专用实例，"
            "不会复用/借用常驻实例（否则可能拿旧代码快照报假零 diff）。\n"
            "  先停掉占用者（如 `python tools/sandbox.py --port %d stop`），"
            "或用 WT_GOLDEN_PORT 换一个端口。" % (GOLDEN_PORT, GOLDEN_PORT))
    if _port_listener(GOLDEN_PORT):
        raise CollectionError("端口 %d 已被其它进程占用（不是 HTTP 服务也拒绝借用）" % GOLDEN_PORT)

    _sandbox_tool.configure(GOLDEN_SANDBOX, GOLDEN_PORT)
    _say("[golden] 同步仓库代码 → 专用沙箱 %s（端口 %d）…" % (GOLDEN_SANDBOX, GOLDEN_PORT), quiet)
    rc = _sandbox_tool.build(quiet=quiet)
    if rc:
        raise CollectionError("建专用沙箱失败（rc=%s）" % rc)
    sb_server = GOLDEN_SANDBOX / "server.py"
    if _sha1_file(sb_server) != _sha1_file(PROGRAM / "server.py"):
        raise CollectionError("沙箱 server.py 与仓库不一致（同步未生效），拒绝采集")
    meta = _read_json(_sandbox_tool.META_FILE) or {}
    sync_result = meta.get("sync") or {}

    rc = _sandbox_tool.start(build_first=False, timeout=180, quiet=quiet)
    if rc == 3:
        # check-source 在多人并行时会因"别人跑 in-process 自测写仓库 logs"而报变化；
        # 沙箱是否真的写穿仓库要用归因证据判断（仓库日志里有没有本沙箱 work 根/端口）。
        if _repo_log_mentions_sandbox():
            raise CollectionError("沙箱把运行产物写进了仓库 Program（仓库 logs/server.log 出现本沙箱"
                                  " work 根/端口）——TOOL_DIR 配置错误，拒绝采集")
        _say("[golden] 注意：仓库 Program 的运行产物有变化（多半是同事的 in-process 自测写的），"
             "但仓库日志里没有本沙箱痕迹 → 归因为非沙箱写入，继续采集", quiet)
    elif rc != 0:
        raise CollectionError("启动专用沙箱失败（rc=%s）：看 `python tools/sandbox.py logs`" % rc)
    _AUTO_STARTED = True          # 先登记：后面任何校验失败，finally 都会把它停掉
    st = _status_on(GOLDEN_PORT)
    if not st or not st.get("ready"):
        raise CollectionError("专用沙箱启动后仍未就绪：看 `python tools/sandbox.py logs`")
    _check_work_root(st)
    if _sha1_file(sb_server) != _sha1_file(PROGRAM / "server.py"):
        raise CollectionError("启动后沙箱 server.py 与仓库不一致，拒绝采集")
    _print_instance_header(meta, sync_result, quiet=quiet)
    _wait_stable(quiet=quiet)
    _AUTO_STARTED = True
    return st


def _repo_log_mentions_sandbox():
    """仓库 logs/server.log 里有没有"本次沙箱"的启动痕迹（真正的 TOOL_DIR 错位证据）。

    多 agent 并行时，别的同事跑 in-process 自测也会写仓库 Program/logs，check-source
    会把这些算成"仓库被写"——那不是沙箱的锅。这里做**归因**：只有当仓库日志里出现
    本沙箱的 work 根 / 端口时，才判定沙箱确实写穿了仓库。
    """
    log = PROGRAM / "logs" / "server.log"
    if not log.is_file():
        return False
    try:
        txt = log.read_text(encoding="utf-8", errors="replace")[-40000:]
    except Exception:
        return False
    for token in ("sandbox-golden", str(GOLDEN_PORT), str(GOLDEN_HEAD_PORT)):
        if token and token in txt:
            return True
    return False


def _check_work_root(st):
    if not _same_path(st.get("work") or "", SANDBOX):
        raise CollectionError("实例 work 根不是本次采集的沙箱（%s ≠ %s）——拒绝采集"
                              % (st.get("work"), SANDBOX))


def _wait_stable(timeout=300, quiet=False):
    """等"后台任务"跑完再采集。

    server 的 /api/status ready=true 只代表归档/索引就绪；随后还有后台线程算
    载具分类（cls/kind），期间 /api/units 的 cls 是空串、status.meta.done 还没满。
    第一遍就采会把"半成品"写进基线，第二遍就变了 → 必须等稳定。
    """
    t0 = time.time()
    note = ""
    while time.time() - t0 < timeout:
        st = _server_status()
        if st and st.get("ready"):
            meta = st.get("meta") or {}
            sync_ = st.get("sync") or {}
            warm = st.get("warmup") or {}
            done = int(meta.get("done") or 0)
            total = int(meta.get("total") or 0)
            if (done >= total and not meta.get("running")
                    and not sync_.get("running") and not warm):
                try:
                    units = _http_json("/api/units", 180)
                    empty = sum(1 for u in units if not (u or {}).get("cls"))
                except CollectionError:
                    empty = 1
                if empty == 0:
                    if time.time() - t0 > 1.5:
                        _say("[wait-stable] 后台任务已完成（等了 %.1fs）" % (time.time() - t0), quiet)
                    return st
                note = "还有 %d 台载具未分类（cls 为空）" % empty
            else:
                note = "meta=%s/%s sync=%s warmup=%d" % (done, total, sync_.get("running"), len(warm))
        time.sleep(1.0)
    raise CollectionError("等待服务稳定超时（%ds）：%s" % (timeout, note))


def _stop_autostart(quiet=False, clean=False):
    """命令结束前把"本次命令内自动拉起的实例"停掉，并清理 HEAD 临时目录。"""
    global _AUTO_STARTED, _HEAD_TREE, _HEAD_COMMIT, _HEAD_REF, _RUNTIME_BASE, SANDBOX
    if _AUTO_STARTED and _sandbox_tool is not None:
        _AUTO_STARTED = False
        try:
            _sandbox_tool.stop(quiet=True)
        except Exception as e:
            _say("[golden] 自动停止实例失败（可忽略）：%r" % (e,), quiet)
    if _HEAD_TREE is not None:
        root = _HEAD_TREE.parent if _HEAD_TREE.name == "Program" else _HEAD_TREE
        shutil.rmtree(root, ignore_errors=True)
        _say("[golden] 已清理 HEAD 临时目录 %s" % root, quiet)
        _HEAD_TREE, _HEAD_COMMIT, _HEAD_REF, _RUNTIME_BASE = None, None, None, None
        SANDBOX = GOLDEN_SANDBOX
        _sandbox_tool.configure(GOLDEN_SANDBOX, GOLDEN_PORT)
    if clean and GOLDEN_SANDBOX.exists():
        shutil.rmtree(GOLDEN_SANDBOX, ignore_errors=True)
        _say("[golden] 已清理专用沙箱目录（下次首采要从 AppData 重新播种，会慢一些）", quiet)


def _build_roots(status):
    """归一化用的绝对路径根（长的优先替换）。"""
    roots = []
    cands = [
        ("<SANDBOX>", str(SANDBOX)),
        ("<APPDATA>", str(Path(os.environ.get("LOCALAPPDATA") or
                               (Path.home() / "AppData" / "Local")) / "WTModTool" / "Program")),
        ("<PROGRAM>", str(PROGRAM)),
        ("<GAME>", str((status or {}).get("gamePath") or "")),
        ("<LOCALAPPDATA>", os.environ.get("LOCALAPPDATA") or ""),
        ("<TEMP>", tempfile.gettempdir()),
    ]
    seen = set()
    for token, root in cands:
        if not root:
            continue
        norm = root.replace("\\", "/").rstrip("/")
        if not norm or norm in seen or len(norm) < 4:
            continue
        seen.add(norm)
        roots.append((token, norm))
    roots.sort(key=lambda x: len(x[1]), reverse=True)
    return roots


def _norm_str(s, roots):
    t = s.replace("\\", "/")
    for token, root in roots:
        if root in t:
            t = t.replace(root, token)
    return t


def normalize(obj, roots, path="cases"):
    """按 NORMALIZATION_NOTES 归一化（递归）。

    path 是"当前所在的 json 路径"（如 `cases.status`），用于**精确路径**规则
    （VOLATILE_PATHS）；键名规则（VOLATILE_KEYS）对任何层级生效。
    """
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            sub = path + "." + str(k)
            if sub.lower() in VOLATILE_PATHS or str(k).lower() in VOLATILE_KEYS:
                out[k] = SENTINEL
            else:
                out[k] = normalize(v, roots, sub)
        return out
    if isinstance(obj, list):
        return [normalize(v, roots, "%s[%d]" % (path, i)) for i, v in enumerate(obj)]
    if isinstance(obj, str):
        return _norm_str(obj, roots)
    return obj


# ---------------------------------------------------------------- namespace 用例
_NS_SCRIPT = r'''
import json, sys
sys.path.insert(0, __import__("os").environ["WT_WORK_HOME"])
import server
names = sorted(n for n in dir(server) if not n.startswith("__"))
flags = {n: hasattr(server, n) for n in __import__("json").loads(sys.argv[1])}
print("__WTNS__" + json.dumps({"names": names, "flags": flags}))
'''


def collect_namespace(timeout=300, quiet=False):
    """在沙箱里 import server，记录 dir(server) 与关键名字的 hasattr。

    * 用沙箱目录当 cwd 且 sys.path[0]=沙箱，保证 import 的是沙箱里的 server.py；
    * 环境与沙箱服务一致（WT_WORK_HOME=沙箱、WT_PORT=8851），但**不启动服务**
      （server.py 的 main 在 __main__ 保护里，import 只定义常量/类，不监听端口）；
    * 要求 REQUIRED_NAMES 全部为 True——基线阶段就缺名字说明代码已坏，直接报错。
    """
    env = dict(os.environ)
    env.update({
        "WT_PORT": str(PORT),
        "WT_WORK_HOME": str(SANDBOX),
        "PYTHONUTF8": "1",
        "PYTHONIOENCODING": "utf-8",
        "PYTHONDONTWRITEBYTECODE": "1",
    })
    t0 = time.time()
    try:
        p = subprocess.run(
            [PYTHON, "-B", "-X", "utf8", "-c", _NS_SCRIPT, json.dumps(list(REQUIRED_NAMES))],
            cwd=str(SANDBOX), env=env, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired:
        raise CollectionError("namespace 用例超时（%ds）：import server 卡住" % timeout)
    lines = [ln for ln in (p.stdout or "").splitlines() if ln.startswith("__WTNS__")]
    if p.returncode != 0 or not lines:
        raise CollectionError("namespace 用例失败（rc=%s）：\n%s"
                              % (p.returncode, ((p.stderr or "").strip() or (p.stdout or ""))[-1500:]))
    data = json.loads(lines[-1][len("__WTNS__"):])
    missing = [n for n in REQUIRED_NAMES if not data["flags"].get(n)]
    if missing:
        raise CollectionError("namespace 用例基线不合法：server 缺少关键名字 %s" % missing)
    data["seconds"] = round(time.time() - t0, 2)
    _say("[namespace] import server OK：%d 个名字，关键名字齐全（%.2fs）"
         % (len(data["names"]), data["seconds"]), quiet)
    return data


# ---------------------------------------------------------------- 静态资源 / 正向断言 / 路径自检
NOTICE_TEXT = "本模组为免费创作，任何收费售卖均为诈骗，谨防上当受骗"
NOTICE_BYTES = NOTICE_TEXT.encode("utf-8")


def _collect_static(path, timeout, keep_len, keep_sha, features):
    """静态资源签名：状态码 + Content-Type + 关键特征（可选长度/摘要）。

    文本资源的长度/摘要按 **LF 归一化后**的字节算：同一份 blob 在不同机器上
    checkout 出来的行尾可能是 LF 或 CRLF（core.autocrlf），浏览器行为完全一样，
    不能因此报 diff（本机实测 data-zh.js 就差 1 个 CRLF 字节）。
    """
    status, ctype, raw = _http_raw(path, timeout)
    low = (ctype or "").lower()
    has = {
        "html": "text/html" in low,
        "javascript": "javascript" in low,
        "svg": "image/svg+xml" in low,
        "png": "image/png" in low,
        "image": low.startswith("image/"),
        "wm": b'id="wm"' in raw,
        "notice": NOTICE_BYTES in raw,
    }
    sig = {
        "status": status,
        "content_type": ctype,
        "features": {k: bool(has.get(k)) for k in features},
    }
    text_like = "image" not in low
    norm = raw.replace(b"\r\n", b"\n") if text_like else raw
    if keep_len:
        sig["length"] = len(norm)
    if keep_sha:
        sig["sha256"] = hashlib.sha256(norm).hexdigest()
    return sig


_PC_SCRIPT = r'''
import json, os, sys, urllib.request
sys.path.insert(0, os.environ["WT_WORK_HOME"])
import server
import wtlib as W
out = {}
root = getattr(server, "ROOT", None)
tool = getattr(server, "TOOL_DIR", None)
cross = getattr(server, "CROSS_MANIFEST", None)
country = getattr(server, "COUNTRY_MANIFEST", None)
def _s(x):
    return str(x) if x is not None else None
out["root"] = _s(root)
out["root_dir"] = bool(root and os.path.isdir(str(root)))
out["index_readable"] = bool(root and os.path.isfile(os.path.join(str(root), "index.html")))
out["tool_dir"] = _s(tool)
out["tool_dir_exists"] = bool(tool and os.path.isdir(str(tool)))
out["server_readable"] = bool(tool and os.path.isfile(os.path.join(str(tool), "server.py")))
out["cross_parent"] = os.path.dirname(str(cross)) if cross else None
out["country_parent"] = os.path.dirname(str(country)) if country else None
out["manifests_parent_ok"] = bool(
    cross and country and tool
    and os.path.normcase(os.path.dirname(str(cross))) == os.path.normcase(str(tool))
    and os.path.normcase(os.path.dirname(str(country))) == os.path.normcase(str(tool)))
out["game"] = _s(W.GAME)
out["game_dir_ok"] = bool(W.GAME and os.path.isdir(str(W.GAME)))
try:
    with urllib.request.urlopen(sys.argv[1].rstrip("/") + "/api/status", timeout=30) as r:
        st = json.loads(r.read().decode("utf-8"))
    out["integrity_ok"] = bool((st.get("integrity") or {}).get("ok"))
    out["ready"] = bool(st.get("ready"))
    out["status_work"] = _s(st.get("work"))
    out["work_matches_tool_dir"] = bool(
        tool and st.get("work") and os.path.normcase(str(tool)) == os.path.normcase(str(st.get("work"))))
except Exception as e:
    out["integrity_ok"] = False
    out["ready"] = False
    out["work_matches_tool_dir"] = False
    out["error"] = repr(e)[:200]
print("__WTPC__" + json.dumps(out))
'''


def collect_pathcheck(timeout=300, quiet=False):
    """路径自检：import 实例里的 server，断言 ROOT/TOOL_DIR/清单父目录/游戏目录/integrity。

    这是对"阶段 A 把 Path(__file__).parent 抽进 app/ 导致 ROOT 错位"那类事故的直接探针，
    HTTP JSON 用例查不出来（JSON 结构不变，只是静态文件 404/500）。
    """
    env = dict(os.environ)
    env.update({
        "WT_PORT": str(urllib.parse.urlsplit(_base_url()).port or 0),
        "WT_WORK_HOME": str(SANDBOX),
        "PYTHONUTF8": "1",
        "PYTHONIOENCODING": "utf-8",
        "PYTHONDONTWRITEBYTECODE": "1",
    })
    t0 = time.time()
    try:
        p = subprocess.run(
            [PYTHON, "-B", "-X", "utf8", "-c", _PC_SCRIPT, _base_url()],
            cwd=str(SANDBOX), env=env, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired:
        raise CollectionError("pathcheck 用例超时（%ds）" % timeout)
    lines = [ln for ln in (p.stdout or "").splitlines() if ln.startswith("__WTPC__")]
    if p.returncode != 0 or not lines:
        raise CollectionError("pathcheck 用例失败（rc=%s）：\n%s"
                              % (p.returncode, ((p.stderr or "").strip() or (p.stdout or ""))[-1500:]))
    data = json.loads(lines[-1][len("__WTPC__"):])
    bad = [k for k, v in data.items() if v is False]
    if bad:
        _say("[pathcheck] 异常项：%s" % ", ".join(bad), quiet)
    data["seconds"] = round(time.time() - t0, 2)
    _say("[pathcheck] ROOT=%s TOOL_DIR=%s 全部断言%s（%.2fs）"
         % (data.get("root"), data.get("tool_dir"),
            "通过" if not bad else "有 %d 项异常" % len(bad), data["seconds"]), quiet)
    return data


def _json_find(obj, key):
    """在 JSON 里递归找第一个名为 key 的键的值（用于探测 clamped 标记）。"""
    if isinstance(obj, dict):
        if key in obj:
            return obj[key]
        for v in obj.values():
            r = _json_find(v, key)
            if r is not None:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = _json_find(v, key)
            if r is not None:
                return r
    return None


def _probe_schema(timeout, fails, pending, quiet=False):
    """GET /api/schema 契约（task-16 第一版已挂路由，实际结构）：
    200 + 键 version/status/counts/fields/blocks/**params**/**wiring** 齐全；
    counts.total == len(fields)、counts.blocks.total == len(blocks)；fields.id 唯一且必填键齐全；
    params 为非空列表（kind 入参契约）；wiring 为 dict（接线报告）。ids 序列稳定性由收敛采集保证。
    """
    status, ctype, raw = _http_raw("/api/schema", timeout)
    if status == 404:
        pending.append("GET /api/schema 尚未挂路由（task-16 未上线）")
        return {"available": False, "status": status}
    if status != 200:
        fails.append("GET /api/schema 状态码 %r ≠ 200" % (status,))
        return {"available": True, "status": status}
    try:
        doc = json.loads(raw.decode("utf-8"))
    except Exception as e:
        fails.append("GET /api/schema 返回非 JSON：%r" % (e,))
        return {"available": True, "status": status}
    problems = []
    for k in ("version", "status", "counts", "fields", "blocks", "params", "wiring"):
        if k not in doc:
            problems.append("缺键 %s" % k)
    fields = doc.get("fields") or []
    blocks = doc.get("blocks") or []
    params = doc.get("params") or []
    wiring = doc.get("wiring")
    counts = doc.get("counts") or {}
    if not fields:
        problems.append("fields 为空")
    if counts.get("total") != len(fields):
        problems.append("counts.total=%r != len(fields)=%d" % (counts.get("total"), len(fields)))
    if (counts.get("blocks") or {}).get("total") != len(blocks):
        problems.append("counts.blocks.total != len(blocks)=%d" % len(blocks))
    ids = [f.get("id") for f in fields if isinstance(f, dict)]
    if len(ids) != len(set(ids)):
        problems.append("fields.id 有重复")
    required = {"id", "path", "cn", "type", "clamp", "range", "effects", "container", "op"}
    bad = [f.get("id") for f in fields if isinstance(f, dict) and not required <= set(f.keys())]
    if bad:
        problems.append("字段缺必填键：%s" % bad[:5])
    if not params:
        problems.append("params 为空（kind 入参契约缺失）")
    else:
        pkeys = {"kind", "name", "cn", "type", "range", "clamp"}
        pbad = [str(p.get("kind")) + "." + str(p.get("name"))
                for p in params if isinstance(p, dict) and not pkeys <= set(p.keys())]
        if pbad:
            problems.append("params 缺必填键：%s" % pbad[:5])
    if not isinstance(wiring, dict):
        problems.append("wiring 不是对象（接线报告缺失）")
    if problems:
        fails.append("GET /api/schema 契约不符：%s" % "；".join(problems))
    return {
        "available": True,
        "status": status,
        "version": doc.get("version"),
        "schemaStatus": doc.get("status"),
        "fieldCount": len(fields),
        "blockCount": len(blocks),
        "paramCount": len(params),
        "wiringKeys": sorted(wiring.keys())[:12] if isinstance(wiring, dict) else None,
        "countsTotal": counts.get("total"),
        "idsSha256": hashlib.sha256(
            json.dumps(ids, ensure_ascii=False).encode("utf-8")).hexdigest()[:16],
        "problems": problems,
    }


def _probe_repair(timeout, fails, pending, quiet=False, unit=None):
    """GET/POST /api/ammo-chain/repair 的行为契约（本批有意变更之一，A3 已落地）。

    收紧后的实际契约（commit b5aedf0）：
      GET  → **405** + JSON {"error": "...只支持 POST..."}（历史缺陷"必 500"已修）
      POST → **200**（单位无待补链时 ok:false + 说明，属业务语义，不算失败）
    任何 5xx / 非 405 的 GET / 非 2xx 的 POST 都算回归（不再宽容为[待接线]）。
    """
    unit = unit or TIG
    gs, gct, graw = _http_raw("/api/ammo-chain/repair?unit=" + urllib.parse.quote(unit), timeout)
    get = {"status": gs}
    try:
        gbody = json.loads(graw.decode("utf-8")) if graw else {}
    except Exception:
        gbody = None
    get["error"] = (gbody or {}).get("error") if isinstance(gbody, dict) else None
    if gs == 405:
        get["state"] = "ok"
        if not isinstance(gbody, dict) or not gbody.get("error"):
            fails.append("GET /api/ammo-chain/repair 405 但返回体缺 error 字段")
        elif "POST" not in str(gbody.get("error")):
            fails.append("GET /api/ammo-chain/repair 405 的 error 文案应指引 POST：%r"
                         % str(gbody.get("error"))[:120])
    else:
        get["state"] = "unexpected"
        fails.append("GET /api/ammo-chain/repair 状态码 %r（期望 405；500 表示 A3 修复未生效）" % (gs,))

    ps, praw = 0, b""
    try:
        body = json.dumps({"unit": unit, "blk": None, "bulletName": None}).encode("utf-8")
        req = urllib.request.Request(_base_url() + "/api/ammo-chain/repair", data=body,
                                     method="POST",
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            ps, praw = r.status, r.read()
    except urllib.error.HTTPError as e:
        ps, praw = e.code, e.read()
    except Exception as e:
        fails.append("POST /api/ammo-chain/repair 请求失败：%r" % (e,))
    post = {"status": ps}
    try:
        pbody = json.loads(praw.decode("utf-8")) if praw else {}
    except Exception:
        pbody = None
    post["ok"] = pbody.get("ok") if isinstance(pbody, dict) else None
    if 200 <= ps < 300:
        post["state"] = "ok"
    else:
        post["state"] = "unexpected"
        fails.append("POST /api/ammo-chain/repair 状态码 %r（期望 2xx；404/405 表示迁移未完成）"
                     % (ps,))
    return {"get": get, "post": post}


def _schema_ranges(timeout):
    """从 /api/schema 取声明的 clamp 范围：返回 (param_rng, field_rng)。

    param_rng[(kind, name)] = (lo, hi)；field_rng[id] = (lo, hi)（仅 clamp=True 的）。
    """
    doc = _http_json("/api/schema", timeout)
    prng, frng = {}, {}
    for p in (doc.get("params") or []):
        r = p.get("range")
        if p.get("clamp") and isinstance(r, (list, tuple)) and len(r) == 2:
            try:
                prng[(str(p.get("kind")), str(p.get("name")))] = (float(r[0]), float(r[1]))
            except Exception:
                pass
    for f in (doc.get("fields") or []):
        r = f.get("range")
        if f.get("clamp") and isinstance(r, (list, tuple)) and len(r) == 2:
            try:
                frng[str(f.get("id"))] = (float(r[0]), float(r[1]))
            except Exception:
                pass
    return prng, frng


def _clamp_expected(value, lohi):
    lo, hi = lohi
    v = float(value)
    return min(max(v, lo), hi)


def _num(v):
    """把 pending/new 里的值统一成 float 便于比较（夹紧值可能是 1000 / 1000.0）。"""
    try:
        return float(v)
    except Exception:
        return v


def _probe_clamp(timeout, fails, pending, quiet=False, schema_available=False):
    """clamp 行为探测（本批有意变更之二，task-16 第一版已落地）。

    3 个越界写入（参数都在 schema PARAM_SPECS 声明 clamp）：
      1) 响应 row["clamped"] 必须是列表，每项 {"param"|"field", "from", "to"}；
      2) from == 发送的越界值；to == 按 /api/schema 声明 range 夹紧后的值（回读=夹紧值）；
      3) 对 param 型：用夹紧后的 to 再写一次 → 应不再出现 clamped（证明 to 是生效值）；
         对 field 型：/api/pending 回读里必须有 new == to；
      4) 每个探测后 POST /api/reload 复位。
    schema 未挂路由时 → [待接线] pending；接线后任何不满足 → FAIL。
    """
    probes = [
        {"name": "air_simple_maneuver", "kind": "air_simple",
         "change": {"kind": "air_simple", "unit": "me-262a-1a",
                    "params": {"maneuver": 5000, "stability": -5,
                               "speed": 5000, "strength": 0.0001}}},
        {"name": "radar_simple_range", "kind": "radar_simple",
         "change": {"kind": "radar_simple", "unit": GEP,
                    "params": {"searchRange": 999999, "scanPeriod": -1,
                               "sector": 99999, "displayRange": -5, "targets": 9999}}},
        {"name": "ammo_belt_bullets", "kind": "belt_mag",
         "change": {"kind": "belt_mag", "unit": GEP,
                    "blk": "gamedata/weapons/groundmodels_weapons/35mm_oerlikon_kda_user_cannon.blk",
                    "belt": "35mm_kda_HE", "bulletCount": 999999,
                    "bulletsCartridge": 999999}},
    ]
    if not schema_available:
        pending.append("GET /api/schema 未挂路由：clamp 契约无从校验（task-16 未上线）")
        return {"probes": [{"name": p["name"], "status": "pending"} for p in probes],
                "wired": False}
    try:
        prng, frng = _schema_ranges(timeout)
    except Exception as e:
        fails.append("clamp 探测：读 /api/schema 参数范围失败：%r" % (e,))
        return {"probes": [], "wired": False}

    results = []
    wired = False
    for spec in probes:
        one = {"name": spec["name"], "status": "pending"}
        try:
            ch = spec["change"]
            body = _http_post_json("/api/save", {"changes": [ch]}, timeout)
            row = ((body.get("results") or [{}])[0] or {})
            clamped = row.get("clamped")
            if clamped is None or (isinstance(clamped, list) and not clamped):
                one["status"] = "fail"
                fails.append("clamp 探测 %s：schema 已接线但越界写入没有 clamped（row.ok=%r error=%r）"
                             % (spec["name"], row.get("ok"), row.get("error")))
                results.append(one)
                continue
            items = clamped if isinstance(clamped, list) else []
            one["clamped"] = items
            problems = []
            if not all(isinstance(it, dict) for it in items):
                problems.append("clamped 不是对象列表：%r" % (clamped,))
            else:
                sent_params = dict(ch.get("params") or {})
                for it in items:
                    src = None
                    where = None
                    if "param" in it:
                        key, rng = str(it["param"]), prng.get((spec["kind"], str(it["param"])))
                        if key in sent_params:
                            src, where = sent_params.get(key), "params"
                        elif key in ch:
                            src, where = ch.get(key), "top"
                    elif "field" in it:
                        key, rng = str(it["field"]), frng.get(str(it["field"]))
                        src = ch.get(key)
                        where = "top"
                        if src is None:
                            src, where = sent_params.get(key), "params"
                    else:
                        problems.append("clamped 项既无 param 也无 field：%r" % (it,))
                        continue
                    if rng is None:
                        problems.append("%s 没有 schema range 声明（无法核对夹紧值）" % key)
                        continue
                    if src is None:
                        problems.append("%s 找不到发送值（无法核对 from）" % key)
                        continue
                    it["_where"] = where
                    want_to = _clamp_expected(src, rng)
                    if _num(it.get("from")) != _num(src):
                        problems.append("%s from=%r != 发送值 %r" % (key, it.get("from"), src))
                    if _num(it.get("to")) != _num(want_to):
                        problems.append("%s to=%r != 按 range %r 夹紧值 %r"
                                        % (key, it.get("to"), rng, want_to))
                # 回读：param 型用夹紧值再写一次（不应再 clamped）；field 型在 pending 里找 new==to
                param_items = [it for it in items if "param" in it]
                field_items = [it for it in items if "field" in it]
                if param_items:
                    fixed = dict(ch)
                    fp = dict(fixed.get("params") or {})
                    for it in param_items:
                        key = str(it["param"])
                        if it.get("_where") == "params":
                            fp[key] = it["to"]
                        else:
                            fixed[key] = it["to"]
                    if fp:
                        fixed["params"] = fp
                    body2 = _http_post_json("/api/save", {"changes": [fixed]}, timeout)
                    row2 = ((body2.get("results") or [{}])[0] or {})
                    if row2.get("clamped"):
                        problems.append("用夹紧值再写仍被 clamped=%r（to 不是生效值）"
                                        % (row2.get("clamped"),))
                    if row2.get("ok") is not True:
                        problems.append("用夹紧值再写失败：%r" % (row2.get("error"),))
                if field_items:
                    pend = _http_json("/api/pending", timeout)
                    news = {_num(r0.get("new")) for r0 in (pend.get("rows") or [])
                            if isinstance(r0, dict) and "new" in r0}
                    for it in field_items:
                        if _num(it.get("to")) not in news:
                            problems.append("pending 回读里没有 %s 的夹紧值 %r"
                                            % (it.get("field"), it.get("to")))
            if problems:
                for it in items:
                    if isinstance(it, dict):
                        it.pop("_where", None)
                one["status"] = "fail"
                fails.append("clamp 探测 %s：%s" % (spec["name"], "；".join(problems)))
            else:
                for it in items:
                    if isinstance(it, dict):
                        it.pop("_where", None)
                wired = True
                one["status"] = "pass"
                one["detail"] = ("clamped %d 项：from=发送值、to=schema 夹紧值；"
                                 "回读（param 再写不夹紧 / field pending new=to）通过"
                                 % len(items))
        except Exception as e:
            one["status"] = "fail"
            one["detail"] = repr(e)[:200]
            fails.append("clamp 探测 %s 异常：%r" % (spec["name"], e))
        finally:
            try:
                _http_post_json("/api/reload", {}, timeout)
            except Exception:
                pass
        results.append(one)
    if not wired and any(r["status"] == "pending" for r in results):
        pending.append("schema clamp 未生效：越界写入未返回合法的 clamped=[{param|field,from,to}]")
    return {"probes": results, "wired": wired}


def _http_post_json(path, body, timeout):
    """POST JSON（走同源校验：脚本无 Origin 被放行）。返回解析后的 JSON。"""
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(_base_url() + path, data=data, method="POST",
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
            enc = (r.headers.get("Content-Encoding") or "").lower()
    except urllib.error.HTTPError as e:
        raw = e.read()
        enc = ""
    if enc == "gzip":
        raw = gzip.decompress(raw)
    return json.loads(raw.decode("utf-8", "replace"))


def collect_forward(timeout=120, quiet=False):
    """正向断言（**不进 baseline 等价对比**）：B3 新功能 + 免费声明 + 本批新契约。

    返回 (数据, 失败说明列表)；[待接线] 项放在 data["pending"] 里，由 compare 决定
    默认判红（零遗留）还是 --allow-pending 降级为 WARN。
    """
    fails, pending = [], []
    status, ctype, raw = _http_raw("/", timeout)
    home = {
        "status": status,
        "content_type": ctype,
        "has_wm": b'id="wm"' in raw,
        "has_notice": NOTICE_BYTES in raw,
        "has_external_js": b"/js/" in raw,
    }
    if status != 200:
        fails.append("GET / 状态码 %r ≠ 200" % (status,))
    if "text/html" not in (ctype or "").lower():
        fails.append("GET / Content-Type=%r 不是 text/html" % (ctype,))
    if not home["has_wm"]:
        fails.append('GET / 缺水印 id="wm"')
    if not home["has_notice"]:
        fails.append("GET / 缺免费声明原文")
    if not home["has_external_js"]:
        fails.append("GET / 没有引用 /js/ 外置脚本（B3 外置未生效？）")

    srcs = []
    for m in re.finditer(rb'<script[^>]*\bsrc\s*=\s*["\']([^"\']+)["\']', raw):
        s = m.group(1).decode("utf-8", "replace").split("?")[0]
        if s.startswith("/js/"):
            srcs.append(s)
    assets = []
    for s in srcs:
        try:
            ast, act, araw = _http_raw(s, timeout)
            assets.append({"src": s, "status": ast,
                           "content_type": act, "length": len(araw)})
        except Exception as e:
            assets.append({"src": s, "status": None, "error": repr(e)[:120]})
    js_ok = bool(assets) and all(
        a.get("status") == 200 and "javascript" in (a.get("content_type") or "").lower()
        for a in assets)
    max_len = max([a.get("length") or 0 for a in assets] + [0])
    if not assets:
        fails.append("GET / 没有引用任何 /js/ 外置脚本")
    elif not js_ok:
        bad = [a for a in assets if not (a.get("status") == 200
                                         and "javascript" in (a.get("content_type") or "").lower())]
        fails.append("/js/ 外置脚本有非 200/非 javascript：%s" % _fmt(bad[:3], 300))
    if max_len <= 100000:
        fails.append("没有 >100KB 的外置脚本（最大 %d）——B3 大脚本可能没外置成功" % max_len)

    integrity = False
    try:
        stj = _http_json("/api/status", timeout)
        integrity = bool((stj.get("integrity") or {}).get("ok"))
    except Exception as e:
        fails.append("GET /api/status 失败：%r" % (e,))
    if not integrity:
        fails.append("/api/status 的 integrity.ok != true（免费声明完整性）")

    schema = _probe_schema(timeout, fails, pending, quiet=quiet)
    repair = _probe_repair(timeout, fails, pending, quiet=quiet)
    clamp = _probe_clamp(timeout, fails, pending, quiet=quiet,
                         schema_available=bool(schema.get("available")))

    data = {"home": home,
            "js_assets": {"count": len(assets), "maxLength": max_len, "items": assets},
            "integrity_ok": integrity,
            "schema": schema, "repair": repair, "clamp": clamp,
            "pending": pending}
    if fails:
        _say("[forward] 正向断言失败 %d 项：%s" % (len(fails), "；".join(fails[:6])), quiet)
    else:
        _say("[forward] 正向断言通过：首页/外置脚本(%d 个, 最大 %d 字节)/integrity/schema/repair/clamp"
             % (len(assets), max_len), quiet)
    if pending:
        _say("[forward] 待接线 %d 项：%s" % (len(pending), "；".join(pending[:4])), quiet)
    return data, fails


# ---------------------------------------------------------------- 派生用例
_COLL_SUB_FIELDS = ("name", "source", "role", "layer", "count", "bbox", "group",
                    "part", "state", "nonArmor", "internal", "armor")


def _derive_collision(mesh):
    """从 /api/mesh 响应里抽碰撞体相关的可对比子结构（覆盖 collision_decode / 结构件）。"""
    if not isinstance(mesh, dict):
        return {"error": "mesh 响应不是对象"}
    st = mesh.get("stats") or {}
    subs = mesh.get("submeshes") or []
    coll = []
    for s in subs:
        if not isinstance(s, dict):
            continue
        if str(s.get("source") or "").lower() == "collision":
            coll.append({k: s.get(k) for k in _COLL_SUB_FIELDS})
    if not coll:      # 没有 source=collision 的子块就用整张子块清单的结构摘要兜底
        coll = [{k: s.get(k) for k in ("name", "source", "role", "layer", "count")}
                for s in subs if isinstance(s, dict)]
    return {
        "unit": mesh.get("unit"),
        "kind": mesh.get("kind"),
        "model": mesh.get("model"),
        "collisionStats": {k: v for k, v in st.items() if "collision" in str(k).lower()},
        "collisionSubmeshCount": len([s for s in subs if isinstance(s, dict)
                                      and str(s.get("source") or "").lower() == "collision"]),
        "collisionSubmeshes": coll,
    }


# ---------------------------------------------------------------- 采集
def _case_filter(only):
    if not only:
        return None
    names = set()
    for part in str(only).replace(";", ",").split(","):
        part = part.strip()
        if part:
            names.add(part)
    return names or None


def collect_all(only=None, quiet=False, include_namespace=True,
                include_forward=False, source="worktree", ref=None):
    """采集全部（或子集）用例。

    返回 (归一化用例 dict, 各用例耗时 dict, 正向断言失败列表)。
    正向断言（include_forward）只对"当前实例"有意义，baseline 采集时关掉。
    ref：source="head" 时要用的 git ref（默认 HEAD；基线建议钉重构前 commit）。
    """
    want = _case_filter(only)
    status = _ensure_server(quiet=quiet, source=source, ref=ref)
    roots = _build_roots(status)

    out, timings, forward_fails = {}, {}, []
    t_all = time.time()
    for name, path, timeout, note in HTTP_CASES:
        if want and name not in want:
            continue
        t0 = time.time()
        data = _http_json(path, timeout, quiet=quiet)
        out[name] = normalize(data, roots, "cases." + name)
        timings[name] = round(time.time() - t0, 2)
        _say("  %-22s %6.2fs  %s" % (name, timings[name], note), quiet)

    for spec in STATIC_EQUIV_CASES:
        name, path, timeout, keep_len, keep_sha, features, note = spec
        if want and name not in want:
            continue
        t0 = time.time()
        out[name] = normalize(_collect_static(path, timeout, keep_len, keep_sha, features),
                              roots, "cases." + name)
        timings[name] = round(time.time() - t0, 2)
        _say("  %-22s %6.2fs  %s" % (name, timings[name], note), quiet)

    for name, src, note in DERIVED_CASES:
        if want and name not in want:
            continue
        if src not in out:
            # 只点名单个派生用例时，把它的源用例也采了
            src_spec = next((c for c in HTTP_CASES if c[0] == src), None)
            if src_spec is None:
                raise CollectionError("派生用例 %s 的源用例 %s 不存在" % (name, src))
            t0 = time.time()
            out[src] = normalize(_http_json(src_spec[1], src_spec[2]), roots, "cases." + src)
            timings[src] = round(time.time() - t0, 2)
        out[name] = normalize(_derive_collision(out[src]), roots, "cases." + name)
        _say("  %-22s （派生自 %s）%s" % (name, src, note), quiet)

    if not want or "pathcheck" in want:
        out["pathcheck"] = normalize(collect_pathcheck(quiet=quiet), roots, "cases.pathcheck")
        timings["pathcheck"] = out["pathcheck"].pop("seconds", None)

    if include_forward and (not want or "forward" in want):
        fwd, forward_fails = collect_forward(quiet=quiet)
        out["forward"] = normalize(fwd, roots, "cases.forward")
        timings["forward"] = None

    if include_namespace and (not want or "namespace" in want):
        ns = collect_namespace(quiet=quiet)
        out["namespace"] = {"names": ns["names"], "flags": ns["flags"]}
        timings["namespace"] = ns["seconds"]

    if not quiet:
        _say("[collect] %d 个用例，用时 %.2fs" % (len(out), time.time() - t_all))
    return out, timings, forward_fails


def collect_stable(only=None, quiet=False, include_namespace=True,
                   include_forward=False, source="worktree", ref=None,
                   max_rounds=6):
    """反复采集，直到**连续两遍完全一致**，返回那一份结果 + 确定性证据。

    为什么不是"固定跑两遍"：
      * /api/tank /api/ammo 等页面接口会**渐进注入**自定义武器（zz_* blk + lang 条目），
        有些缓存视图（/api/ammo-library 的 shells 数 487 → 488）要等注入 + 重建都完成
        才变化，第一遍采到的可能是"还没注入完"的中间态 → 两遍必然不等。
      * 所以这里循环：第 1 遍预热/固化，之后任意连续两遍字节级一致才收工；
        最多 max_rounds 遍，超时就报"不稳定"并打印最后两遍的差异（绝不写基线）。
    另外在采集前后各取一次仓库源码 sha1：中途被别的 agent 改了就直接失败——
    代码在变的情况下采集出来的东西不能当"行为不变"的证据。
    （--source-head 模式跑的是 git ref 归档，工作树改动不影响结果，所以跳过该检查。）
    """
    check_repo = source != "head"
    h0 = _repo_source_hashes() if check_repo else None
    prev = None
    timings = {}
    last_diffs = []
    for r in range(1, max_rounds + 1):
        note = "（预热：固化内存副作用/缓存重建，不参与对比）" if r == 1 else ""
        _say("[collect] 第 %d 遍%s…" % (r, note), quiet)
        cur, t, fwd = collect_all(only, quiet=quiet, include_namespace=include_namespace,
                                  include_forward=include_forward, source=source, ref=ref)
        timings["pass%d" % r] = t
        if prev is not None:
            diffs = []
            diff_values("cases", prev, cur, diffs, 50)
            if not diffs:
                h1 = _repo_source_hashes() if check_repo else None
                if check_repo and h0 != h1:
                    changed = [k for k in h0 if h0[k] != h1.get(k)]
                    raise CollectionError("采集期间仓库代码被改动（%s）——本次结果不可信，请重跑"
                                          % ", ".join(changed))
                _say("[determinism] 第 %d/%d 遍与上一遍逐字节零 diff（%d 个用例）"
                     % (r, r - 1, len(cur)), quiet)
                return cur, timings, fwd
            last_diffs = diffs
            if r == max_rounds:
                raise NondeterministicError(diffs)
            _say("[collect] 与上一遍有 %d 处不同（状态还没饱和），继续…" % len(diffs), quiet)
        prev = cur
    raise NondeterministicError(last_diffs)


def _sandbox_meta():
    try:
        return json.loads((SANDBOX / "_sandbox_meta.json").read_text(encoding="utf-8"))
    except Exception:
        return {}


def _source_fingerprint():
    meta = _sandbox_meta()
    src = meta.get("source") or {}
    return {
        "sandboxBuiltAt": meta.get("builtAt"),
        "files": {k: v.get("sha1") for k, v in src.items() if isinstance(v, dict)},
        "python": sys.version.split()[0],
        "platform": sys.platform,
    }


# ---------------------------------------------------------------- 对比
# 差异记录统一为 5 元组：(path, 期望显示, 实际显示, 期望原始值, 实际原始值)
#   后两位给 INTENDED_CHANGES 做精确匹配用；"键不存在"用 _MISSING 表示。
_MISSING = object()


def _mkdiff(path, exp, act, exp_raw, act_raw):
    return (path, _fmt(exp), _fmt(act), exp_raw, act_raw)


def diff_values(path, exp, act, out, limit):
    """递归对比，输出 5 元组差异列表，最多 limit 条。"""
    if len(out) >= limit:
        return
    if type(exp) is not type(act):
        out.append(_mkdiff(path, exp, act, exp, act))
        return
    if isinstance(exp, dict):
        for k in sorted(exp.keys() | act.keys(), key=lambda x: str(x)):
            if len(out) >= limit:
                return
            sub = path + "." + str(k)
            if k not in act:
                out.append(_mkdiff(sub, exp[k], "<缺失>", exp[k], _MISSING))
            elif k not in exp:
                out.append(_mkdiff(sub, "<不存在>", act[k], _MISSING, act[k]))
            else:
                diff_values(sub, exp[k], act[k], out, limit)
        return
    if isinstance(exp, list):
        if len(exp) != len(act):
            out.append(_mkdiff(path + ".length", len(exp), len(act), len(exp), len(act)))
        for i in range(min(len(exp), len(act))):
            if len(out) >= limit:
                return
            diff_values("%s[%d]" % (path, i), exp[i], act[i], out, limit)
        return
    if exp != act:
        out.append(_mkdiff(path, exp, act, exp, act))


def compare_namespace(exp, act, diffs, limit, quiet=False):
    """namespace：只允许新增名字，不允许减少；flags 必须保持原值。

    允许"减少"的白名单在 NAMESPACE_REMOVAL_ALLOW（空 = 一个都不许少）。
    """
    exp_names = set(exp.get("names") or [])
    act_names = set(act.get("names") or [])
    missing = sorted(exp_names - act_names)
    added = sorted(act_names - exp_names)
    for n in missing:
        if len(diffs) >= limit:
            break
        if n in NAMESPACE_REMOVAL_ALLOW:
            _say("[namespace] 允许移除（白名单）：%s（%s）"
                 % (n, NAMESPACE_REMOVAL_ALLOW[n]), quiet)
            continue
        diffs.append(_mkdiff("cases.namespace.names", "有 " + n, "<丢失>", n, _MISSING))
    for k, v in (exp.get("flags") or {}).items():
        if len(diffs) >= limit:
            break
        got = (act.get("flags") or {}).get(k)
        if got != v:
            diffs.append(_mkdiff("cases.namespace.flags." + str(k), v, _MISSING if got is None else got,
                                 v, _MISSING if got is None else got))
    if added:
        _say("[namespace] 新增名字 %d 个（允许）：%s"
             % (len(added), ", ".join(added[:12]) + ("…" if len(added) > 12 else "")), quiet)


def compare_cases(baseline_cases, current, diffs, limit, quiet=False):
    for name in sorted(baseline_cases.keys()):
        if len(diffs) >= limit:
            break
        exp = baseline_cases[name]
        if name not in current:
            diffs.append(_mkdiff("cases." + name, exp, "<缺失>", exp, _MISSING))
            continue
        if name == "namespace":
            compare_namespace(exp, current[name], diffs, limit, quiet=quiet)
        else:
            diff_values("cases." + name, exp, current[name], diffs, limit)


def print_diffs(diffs, limit):
    if not diffs:
        return
    _say("")
    _say("差异 %d 条（最多显示 %d）：" % (len(diffs), limit))
    for i, d in enumerate(diffs[:limit], 1):
        _say("  %2d) %s" % (i, d[0]))
        _say("      期望: %s" % d[1])
        _say("      实际: %s" % d[2])


# ---------------------------------------------------------------- 自检（机制本身不出错）
def cmd_selfcheck(args):
    """快速自检：归一化路径规则 / 预期变更匹配 / diff 记录形状（不需要起服务）。

    用途：防止"归一化或预期变更机制自己坏了"导致假绿/假红；终验矩阵里也跑这一步。
    """
    fails = []

    def chk(name, cond, extra=""):
        print(("  PASS  " if cond else "  FAIL  ") + name
              + (("   " + str(extra)) if (extra and not cond) else ""))
        if not cond:
            fails.append(name)

    roots = [("<GAME>", "E:/game"), ("<SANDBOX>", "E:/sbx")]
    st_a = {"game": True, "python": 14, "port": 8852, "ready": True,
            "work": "E:/sbx", "acesFix": {"patched": True}, "dirty": {}}
    st_b = {"game": False, "python": 0, "port": 8850, "ready": True,
            "work": "E:/sbx", "acesFix": {"patched": True}, "dirty": {}}
    a = normalize(dict(st_a), roots, "cases.status")
    b = normalize(dict(st_b), roots, "cases.status")
    chk("status 宿主机实时字段（game/python/port）两种状态归一化后一致", a == b, (a, b))
    chk("status.game → <VOLATILE>", a.get("game") == SENTINEL, a)
    chk("status 业务字段保留（ready/acesFix/dirty）",
        a.get("ready") is True and a.get("acesFix") == {"patched": True} and a.get("dirty") == {})
    pc = normalize({"game": "E:/game", "game_dir_ok": True}, roots, "cases.pathcheck")
    chk("pathcheck.game（业务路径字段）不被误抹", pc.get("game") == "<GAME>", pc)
    chk("路径令牌生效", pc.get("game") == "<GAME>")
    chk("NORM_VERSION 与规则表一致（v4）", NORM_VERSION == 4)

    global INTENDED_CHANGES, ENABLE_INTENDED
    old_int, old_en = INTENDED_CHANGES, ENABLE_INTENDED
    try:
        INTENDED_CHANGES = [{"case": "demo", "path": "x*", "old": 1, "new": 2,
                             "reason": "自检", "commit": "selftest"}]
        ENABLE_INTENDED = True
        diffs = [
            _mkdiff("cases.demo.x.y", 1, 2, 1, 2),      # 命中
            _mkdiff("cases.demo.z", 1, 2, 1, 2),        # case 对但 path 不匹配
            _mkdiff("cases.other.x", 1, 2, 1, 2),       # case 不对
            _mkdiff("cases.demo.x.w", 9, 2, 9, 2),      # path 命中但 old 不符
        ]
        intended, remaining = classify_intended(diffs)
        chk("预期变更：命中（case+path+old+new）",
            len(intended) == 1 and intended[0][0][0] == "cases.demo.x.y", intended)
        chk("预期变更：未登记差异保留（3 条）", len(remaining) == 3, [d[0] for d in remaining])
        ENABLE_INTENDED = False
        i2, r2 = classify_intended(diffs)
        chk("--no-intended 时全部按回归处理", len(i2) == 0 and len(r2) == 4)
    finally:
        INTENDED_CHANGES, ENABLE_INTENDED = old_int, old_en

    out = []
    diff_values("cases.t", {"a": 1, "b": [1, 2]}, {"a": 2, "b": [1, 3]}, out, 10)
    chk("diff_values 产出 5 元组（含期望/实际原始值）",
        len(out) == 2 and all(len(d) == 5 for d in out), out)
    chk("差异带原始值（可给预期变更匹配）", out and out[0][3] == 1 and out[0][4] == 2, out)

    print("")
    print("%s selfcheck：%s" % ("✅" if not fails else "❌",
                               "全部通过" if not fails else "失败 %d 项：%s" % (len(fails), fails)))
    return 0 if not fails else 1


# ---------------------------------------------------------------- 基线读写
def _load_baseline(path):
    p = Path(path)
    if not p.is_file():
        raise CollectionError("基线不存在：%s（先跑 `python tools/golden.py baseline`）" % p)
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        raise CollectionError("基线读不了：%s（%r）" % (p, e))
    if not isinstance(doc.get("cases"), dict) or not doc["cases"]:
        raise CollectionError("基线格式不对（缺少 cases）：%s" % p)
    # 归一化规则升级（例如 v2 把 port 纳入易变键）时，旧基线在这里用**当前规则**
    # 重新归一化一次；只重写易变键值，不重写基线文件本身（基线仍是那一份原始证据）。
    # 注意：只对 case 的"值"归一化，不能对顶层 case 名归一化（有个用例就叫 sync），
    # namespace 用例也不归一化（它的 flags 键名就是 PORT/SYNC 这种大写标识符）。
    doc["cases"] = {k: (v if k == "namespace" else normalize(v, [], "cases." + k))
                    for k, v in doc["cases"].items()}
    return doc


def _write_json(path, obj, compact=True):
    path.parent.mkdir(parents=True, exist_ok=True)
    text = (json.dumps(obj, ensure_ascii=False, sort_keys=True,
                       separators=(",", ":")) if compact else
            json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=1))
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _write_meta(extra):
    doc = dict(extra)
    doc.update({"base": BASE, "sandbox": str(SANDBOX), "savedAt": time.strftime("%Y-%m-%d %H:%M:%S")})
    _write_json(LAST_META, doc, compact=False)


def _head_source_fingerprint(head_commit, ref="HEAD"):
    files = {}
    for n in ("server.py", "wtlib.py", "devices.py", "meshsrv.py", "avionics.py",
              "collision_decode.py", "integrity.py", "gameloc.py", "web/index.html"):
        rc, blob, _ = _git(["show", "%s:Program/%s" % (ref, n)])
        files[n] = hashlib.sha1(blob).hexdigest() if rc == 0 else None
    local_state = {}
    for n in LOCAL_STATE_FILES:
        p = PROGRAM / n
        local_state[n] = _sha1_file(p) if p.is_file() else None
    return {"mode": "head", "headRef": ref, "headCommit": head_commit, "files": files,
            "localState": local_state,
            "python": sys.version.split()[0], "platform": sys.platform}


def _build_baseline_doc(cases, timings, source_mode="worktree", head_commit=None, head_ref="HEAD"):
    if source_mode == "head":
        fp = _head_source_fingerprint(head_commit, ref=head_ref)
        base = "http://127.0.0.1:%d" % GOLDEN_HEAD_PORT
    else:
        fp = _source_fingerprint()
        base = BASE
    return {
        "schema": SCHEMA,
        "createdAt": time.strftime("%Y-%m-%d %H:%M:%S"),
        "sourceMode": source_mode,
        "base": base,
        "normalization": {
            "version": NORM_VERSION,
            "volatileKeys": sorted(VOLATILE_KEYS),
            "sentinel": SENTINEL,
            "notes": NORMALIZATION_NOTES,
        },
        "source": fp,
        "caseList": ([name for name, *_ in HTTP_CASES]
                     + [c[0] for c in STATIC_EQUIV_CASES]
                     + [c[0] for c in DERIVED_CASES]
                     + ["pathcheck", "namespace"]),
        "forwardCases": FORWARD_CASES_NOTE,
        "caseCount": len(cases),
        "caseSha256": {name: _sha256(val) for name, val in cases.items()},
        "timings": timings.get("pass2") or (list(timings.values())[-1] if timings else {}),
        "cases": cases,
    }


# ---------------------------------------------------------------- 子命令
def cmd_baseline(args):
    if BASELINE.is_file():
        force = bool(args.force) and os.environ.get("WT_GOLDEN_OVERWRITE") == "1"
        if not force:
            _say("[baseline] 拒绝覆盖：基线已存在 %s" % BASELINE)
            _say("           基线是重构前的行为证据，一旦生成不得覆盖（除 lead 批准）。")
            _say("           仅调试可用：--force 且设置环境变量 WT_GOLDEN_OVERWRITE=1。")
            return 3
        bak = BASELINE.with_name("baseline.%s.bak.json" % time.strftime("%Y%m%d-%H%M%S"))
        BASELINE.replace(bak)
        _say("[baseline] 已按批准备份旧基线 → %s" % bak)

    sh = getattr(args, "source_head", None)
    if sh == "":
        _say("[baseline] 拒绝采集：--source-head 必须显式给 ref/commit。")
        _say("           基线是「行为不变」的参照系，不能随 HEAD 漂移——请钉重构前最后一个提交：")
        _say("             python tools/golden.py baseline --source-head c201e6d --force")
        return 3
    source_mode = "head" if sh else "worktree"
    head_ref = sh or "HEAD"
    head_commit = None
    try:
        cases, timings, _ = collect_stable(only=args.case, quiet=args.quiet,
                                           include_forward=False, source=source_mode,
                                           ref=head_ref)
        head_commit = _HEAD_COMMIT
    except NondeterministicError as e:
        _say("[baseline] 失败：同一份代码连续两次采集不一致（%d 条），基线不写" % len(e.diffs))
        print_diffs(e.diffs, 50)
        return 2
    except CollectionError as e:
        _say("[baseline] 采集失败：%s" % e)
        return 2
    finally:
        _stop_autostart(quiet=args.quiet, clean=getattr(args, "clean", False))
    doc = _build_baseline_doc(cases, timings, source_mode=source_mode,
                             head_commit=head_commit, head_ref=head_ref)
    _write_json(BASELINE, doc)
    _write_json(NAMESPACE_BASELINE, {
        "schema": "wtmodtool-golden-namespace/1",
        "createdAt": doc["createdAt"],
        "purpose": "防重构把 server 模块命名空间搞丢：import server 后 dir(server) 只许增不许减",
        "rule": "compare 时 expected - actual（丢失的名字）判失败；actual - expected（新增）允许",
        "requiredNames": list(REQUIRED_NAMES),
        "source": doc["source"],
        "names": cases["namespace"]["names"],
        "flags": cases["namespace"]["flags"],
    })
    _write_json(SNAPSHOT_SOURCE, doc["source"], compact=False)
    _write_meta({"mode": "baseline", "sourceMode": source_mode,
                 "headCommit": head_commit, "caseCount": doc["caseCount"],
                 "timings": timings, "baselineBytes": BASELINE.stat().st_size})
    _say("")
    _say("[baseline] 已写入 %s（%.1f MB，%d 个用例）"
         % (BASELINE, BASELINE.stat().st_size / 1048576.0, doc["caseCount"]))
    if source_mode == "head":
        _say("[baseline] 基线来源 = %s → commit %s（git archive，与工作树无关）"
             % (head_ref, head_commit))
    else:
        _say("[baseline] 基线来源 = 工作树（未用 --source-head）")
    for name, sha in sorted(doc["caseSha256"].items()):
        _say("   %-22s %s" % (name, sha[:16]))
    return 0


def cmd_collect(args):
    try:
        cases, timings, _ = collect_stable(only=args.case, quiet=args.quiet,
                                          include_forward=False)
    except NondeterministicError as e:
        _say("[collect] 失败：连续两次采集不一致（%d 条）" % len(e.diffs))
        print_diffs(e.diffs, 50)
        return 2
    except CollectionError as e:
        _say("[collect] 采集失败：%s" % e)
        return 2
    finally:
        _stop_autostart(quiet=args.quiet, clean=getattr(args, "clean", False))
    out = Path(args.dump) if args.dump else LAST_JSON
    _write_json(out, {"schema": SCHEMA, "base": _base_url(),
                      "createdAt": time.strftime("%Y-%m-%d %H:%M:%S"), "cases": cases})
    _write_meta({"mode": "collect", "caseCount": len(cases), "timings": timings})
    _say("[collect] 已写入 %s（%d 个用例）" % (out, len(cases)))
    return 0


def cmd_compare(args):
    bp = Path(args.baseline) if args.baseline else BASELINE
    if not bp.is_file():
        _say("[compare] 基线不存在：%s" % bp)
        _say("          先跑 `python tools/golden.py baseline --source-head c201e6d --force`"
             "（基线必须钉重构前 commit c201e6d，只做一次）。")
        return 3
    base_doc = _load_baseline(bp)
    try:
        cases, timings, forward_fails = collect_stable(only=args.case, quiet=args.quiet,
                                                       include_forward=True)
    except NondeterministicError as e:
        _say("[compare] 失败：同一份代码连续两次采集不一致（说明存在非确定性噪声）")
        print_diffs(e.diffs, args.max_diff)
        _say("")
        _say("  这不是重构差异，是采集本身不稳定：先修归一化（加噪键进 VOLATILE_KEYS）再对比。")
        return 2
    except CollectionError as e:
        _say("[compare] 采集失败：%s" % e)
        return 2
    finally:
        _stop_autostart(quiet=args.quiet, clean=getattr(args, "clean", False))

    filt = _case_filter(args.case)
    base_cases = {k: v for k, v in base_doc["cases"].items() if not filt or k in filt}
    diffs = []
    compare_cases(base_cases, cases, diffs, args.max_diff, quiet=args.quiet)
    intended, diffs = classify_intended(diffs)
    _write_meta({"mode": "compare", "caseCount": len(base_cases), "timings": timings,
                 "diffCount": len(diffs), "intendedCount": len(intended),
                 "forwardFails": forward_fails})
    if args.dump:
        _write_json(Path(args.dump), {"schema": SCHEMA, "base": _base_url(), "cases": cases})

    _say("")
    _say("=== golden 对比 ===")
    _say("基线：%s（采集于 %s，%d 个用例，来源 %s）"
         % (args.baseline or BASELINE, base_doc.get("createdAt"), base_doc.get("caseCount"),
            (base_doc.get("source") or {}).get("headCommit") or base_doc.get("sourceMode")))
    _say("当前：%s（%d 个用例）" % (_base_url(), len(cases)))
    _say("对比用例：%d 个%s" % (len(base_cases), ("（子集：%s）" % args.case) if filt else ""))
    # [待接线]：schema / repair / clamp 未上线时，默认按"零遗留"判红；开发期可 --allow-pending
    pending = list((cases.get("forward") or {}).get("pending") or [])
    if pending:
        if getattr(args, "allow_pending", False):
            _say("待接线（已按 --allow-pending 降级为 WARN）：%d 项" % len(pending))
            for p in pending:
                _say("   … %s" % p)
        else:
            forward_fails = list(forward_fails) + ["[待接线] " + p for p in pending]
    if not forward_fails:
        _say("正向断言（B3 外置脚本 / 首页水印 / integrity / schema / repair / clamp）：全部通过 ✅")
    else:
        _say("正向断言（不进基线等价对比）：%d 项失败 ❌" % len(forward_fails))
        for f in forward_fails:
            _say("   ✗ %s" % f)
    print_intended(intended)
    if not diffs:
        extra = ("；预期变更 %d 条已登记" % len(intended)) if intended else ""
        _say("结果：零 diff ✅（行为与基线一致%s）" % extra)
        return 0 if not forward_fails else 1
    print_diffs(diffs, args.max_diff)
    _say("")
    _say("结果：%d 条未登记差异 ❌（另有预期变更 %d 条）" % (len(diffs), len(intended)))
    if args.update:
        _say("（--update 仅开发调试：已把本次采集写到 golden/last.json；"
             "baseline.json 不覆盖，需 lead 批准）")
    return 1


def cmd_repeat(args):
    try:
        cases, timings, forward_fails = collect_stable(only=args.case, quiet=args.quiet,
                                                       include_forward=True)
    except NondeterministicError as e:
        _say("[repeat] 非确定性：连续两遍采集有 %d 条差异" % len(e.diffs))
        print_diffs(e.diffs, args.max_diff)
        return 1
    except CollectionError as e:
        _say("[repeat] 采集失败：%s" % e)
        return 2
    finally:
        _stop_autostart(quiet=args.quiet, clean=getattr(args, "clean", False))
    _write_meta({"mode": "repeat", "caseCount": len(cases), "timings": timings,
                 "forwardFails": forward_fails})
    _say("[repeat] 通过：%d 个用例连续两遍零 diff" % len(cases))
    pending = list((cases.get("forward") or {}).get("pending") or [])
    if pending:
        if getattr(args, "allow_pending", False):
            _say("[repeat] 待接线 %d 项（--allow-pending 降级为 WARN）：" % len(pending))
            for p in pending:
                _say("   … %s" % p)
        else:
            forward_fails = list(forward_fails) + ["[待接线] " + p for p in pending]
    if forward_fails:
        _say("[repeat] 但正向断言有 %d 项失败：" % len(forward_fails))
        for f in forward_fails:
            _say("   ✗ %s" % f)
        return 1
    return 0


def cmd_namespace(args):
    if _sandbox_tool is not None:
        _sandbox_tool.configure(GOLDEN_SANDBOX, GOLDEN_PORT)
        rc = _sandbox_tool.build(quiet=True)
        if rc:
            _say("[namespace] 建专用沙箱失败（rc=%s）" % rc)
            return 2
    ns = collect_namespace(quiet=args.quiet)
    print(json.dumps({"names": ns["names"], "flags": ns["flags"]}, ensure_ascii=False, indent=1))
    return 0


def cmd_list(args):
    _say("用例清单（%d 个 HTTP + %d 个静态资源 + %d 个派生 + pathcheck + namespace + forward 正向断言）："
         % (len(HTTP_CASES), len(STATIC_EQUIV_CASES), len(DERIVED_CASES)))
    for name, path, timeout, note in HTTP_CASES:
        _say("  %-22s %-70s  %s" % (name, path, note))
    for name, path, timeout, keep_len, keep_sha, features, note in STATIC_EQUIV_CASES:
        _say("  %-22s %-70s  %s" % (name, path, note))
    for name, src, note in DERIVED_CASES:
        _say("  %-22s %-70s  %s" % (name, "（派生自 " + src + "）", note))
    _say("  %-22s %-70s  %s" % ("pathcheck", "（实例内 import server）",
                                "ROOT/TOOL_DIR/清单父目录/游戏目录/integrity"))
    _say("  %-22s %-70s  %s" % ("namespace", "（实例内 import server）", "模块命名空间：只增不减"))
    _say("  %-22s %-70s  %s" % ("forward", "（仅 compare/repeat，不进基线）",
                                "B3 外置脚本 + 首页水印 + integrity 正向断言"))
    if BASELINE.is_file():
        try:
            doc = _load_baseline(BASELINE)
            _say("")
            _say("基线：%s（%d 个用例，采集于 %s，%.1f MB，来源 %s）"
                 % (BASELINE, doc.get("caseCount"), doc.get("createdAt"),
                    BASELINE.stat().st_size / 1048576.0,
                    (doc.get("source") or {}).get("headCommit") or doc.get("sourceMode")))
        except CollectionError as e:
            _say("基线读不了：%s" % e)
    else:
        _say("")
        _say("基线：尚未生成（%s）" % BASELINE)
    return 0


# ---------------------------------------------------------------- CLI
def main(argv=None):
    ap = argparse.ArgumentParser(
        description="WTModTool 重构 golden 快照：采集只读 API + namespace 并与基线对比")
    sub = ap.add_subparsers(dest="cmd")

    p = sub.add_parser("baseline", help="采集基线（只做一次；已存在会拒绝覆盖）")
    p.add_argument("--case", default="", help="只采子集（逗号分隔）")
    p.add_argument("--source-head", nargs="?", const="", default=None, metavar="REF",
                   help="基线来源 = git archive <REF>；**必须显式给 commit/ref**"
                        "（如 --source-head c201e6d）。不给 ref 会报错，防止基线随 HEAD 漂移")
    p.add_argument("--force", action="store_true", help="仅 lead 批准时配合 WT_GOLDEN_OVERWRITE=1")
    p.add_argument("--clean", action="store_true", help="采集后删除专用沙箱目录（下次首采变慢）")
    p.add_argument("--quiet", action="store_true")

    p = sub.add_parser("collect", help="只采集（开发调试）→ golden/last.json")
    p.add_argument("--case", default="")
    p.add_argument("--dump", default="", help="输出到指定文件")
    p.add_argument("--clean", action="store_true")
    p.add_argument("--quiet", action="store_true")

    p = sub.add_parser("compare", help="与基线对比（0=零 diff / 1=有差异）")
    p.add_argument("--case", default="")
    p.add_argument("--baseline", default="", help="基线文件（默认 golden/baseline.json）")
    p.add_argument("--max-diff", type=int, default=50)
    p.add_argument("--dump", default="", help="把本次采集另存到指定文件（排查用）")
    p.add_argument("--update", action="store_true", help="开发调试：另存 last.json（不覆盖基线）")
    p.add_argument("--no-intended", action="store_true",
                   help="忽略 INTENDED_CHANGES（把预期变更也按回归判失败，用于审计）")
    p.add_argument("--allow-pending", action="store_true",
                   help="把正向断言里的 [待接线]（schema/repair/clamp 未上线）降级为 WARN")
    p.add_argument("--clean", action="store_true", help="对比后删除专用沙箱目录")
    p.add_argument("--quiet", action="store_true")

    p = sub.add_parser("repeat", help="确定性自检：连续采集两遍零 diff")
    p.add_argument("--case", default="")
    p.add_argument("--max-diff", type=int, default=50)
    p.add_argument("--allow-pending", action="store_true")
    p.add_argument("--clean", action="store_true")
    p.add_argument("--quiet", action="store_true")

    p = sub.add_parser("selfcheck", help="机制自检：归一化/预期变更/diff 记录（不需起服务）")
    p.add_argument("--quiet", action="store_true")

    p = sub.add_parser("namespace", help="只跑 namespace 用例")
    p.add_argument("--quiet", action="store_true")

    p = sub.add_parser("list", help="列出用例清单与基线信息")

    args = ap.parse_args(argv)
    cmd = args.cmd or "list"
    global ENABLE_INTENDED
    if getattr(args, "no_intended", False):
        ENABLE_INTENDED = False
    try:
        sys.stdout.reconfigure(errors="replace")
    except Exception:
        pass
    if cmd == "baseline":
        return cmd_baseline(args)
    if cmd == "collect":
        return cmd_collect(args)
    if cmd == "compare":
        return cmd_compare(args)
    if cmd == "repeat":
        return cmd_repeat(args)
    if cmd == "namespace":
        return cmd_namespace(args)
    if cmd == "selfcheck":
        return cmd_selfcheck(args)
    if cmd == "list":
        return cmd_list(args)
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
