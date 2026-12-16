# -*- coding: utf-8 -*-
"""按需把一台载具的模型解成可点的 3D 网格（只在内存里，绝不落盘）。

铁律：
  * **按需**：只有前端切到 3D 页签、请求 /api/mesh/<unit> 时才解码这一台。
  * **不落盘**：顶点/索引只在进程内存里，进程退出即消失，游戏目录一个字节都不写。
  * **缓存上限 4 份**（同一台车带/不带 X 光算两份）：LRU，超了就把最久没用的丢掉。

三份模型拼在一起（都可以单独关掉）：
  1. 伤害模型 `<model>_dmg`：节点名就是 DamageParts 里的部件名
     （`ex_armor_l_01_dmg` ↔ `ex_armor_l_01_dm`），可以逐块点选编辑。
     **同一块板常见两套网格**：`_dmg`（完好）/ `_dstr`（打掉后的残骸），
     游戏里二选一显示；这里全部收下但按 `state` 分类，前端默认只画完好那套
     （见 dynmodel.classify_node）。
  2. 外观模型 `<model>`：取低 LOD 当"车身底图"（半透明灰），它按骨骼分组，
     只有 @root / bone_turret / bone_gun 这类粗块 —— 能看出车形，不能逐块板点。
     和伤害模型重复的粗块（同一块板已经有精细网格）会被跳过。
  3. X 光模型 `<model>_xray`（默认不开，前端勾「X 光内部模块」才解）：
     内部模块（发动机 / 弹药架 / 乘员 / 炮闩 / 复合装甲层…）。
     **`_dmg` 里没有发动机几何**（实测 11 台不同载具全都是这样），发动机只在
     `_xray` 里，所以 3D 页的发动机面板依赖这一份。

装甲板级别的"车体首上/炮塔正面"位置在 `_collision`（命中模型）里，那个资源的几何
没有解出来（见 README「已知边界」），所以这里用外观模型的粗块 + 位置提示兜底。
"""
import re
import os
import sys
import time
import math
import threading
import collections

import grp
import dynmodel
import wtlib as W
import grp as GRP
import skeleton as SKEL

# collision_decode.py（解码 `<model>_collision` 逐板几何）：优先工具同目录，其次上一级
_HERE = os.path.dirname(os.path.abspath(__file__))
_PARENT = os.path.dirname(_HERE)
for _d in (_HERE, _PARENT):
    if _d not in sys.path:
        sys.path.insert(0, _d)
import collision_decode

CACHE_MAX = 4                       # 同一台车「带 X 光 / 不带 X 光」算两份缓存
_cache = collections.OrderedDict()
_cache_lock = threading.RLock()

# 响应字节缓存：把 gzip 后的 JSON 直接缓存起来，二次打开跳过「json 序列化 + gzip」，
# 从 ~4 秒降到几十毫秒（首开仍然要解码，见 elapsedMs）。
RESP_CACHE_MAX = 16
_resp_cache = collections.OrderedDict()
_resp_lock = threading.RLock()


def cached_response(key):
    with _resp_lock:
        return _resp_cache.get(key)


def cache_response(key, gz_bytes):
    with _resp_lock:
        _resp_cache[key] = gz_bytes
        _resp_cache.move_to_end(key)
        while len(_resp_cache) > RESP_CACHE_MAX:
            _resp_cache.popitem(last=False)

# ------------------------------------------------------------------ 名字归一
#   伤害模型：ex_armor_l_01_dmg（完好）/ ex_armor_l_01_dstr（残骸）/ engine_xray（内部模块）
#   部件表  ：ex_armor_l_01_dm
_SUFFIX = re.compile(r"_(dstr|destroyed|burn|burned|dead|wreck|dmg|dm|xray)$")


def strip_suffix(node_name):
    """去掉状态后缀，得到"同一块板"的基名（`ex_armor_l_01_dstr` → `ex_armor_l_01`）。"""
    return dynmodel.classify_node(node_name)[2]


def part_key(node_name):
    """模型节点名 → 候选 DamageParts 键（按优先级）。"""
    n = str(node_name or "").lower()
    out = [n]
    base = strip_suffix(n)
    out.append(base + "_dm")
    out.append(base)
    if dynmodel.classify_node(n)[1] in dynmodel.INTACT_SUFFIXES:
        out.append(base + "_dstr")
    seen = set()
    return [x for x in out if not (x in seen or seen.add(x))]


# ------------------------------------------------------------------ 中文名
_CN_RULES = [
    (r"^body_front", "车体首下"), (r"^superstructure_front", "车体首上"),
    (r"^superstructure_side", "车体上段侧面"), (r"^superstructure_back", "车体上段后面"),
    (r"^body_side", "车体侧面"), (r"^body_back", "车体后面"),
    (r"^body_top", "车体顶部"), (r"^body_bottom", "车体底部"),
    (r"^body_shield", "车体侧裙板"),
    (r"^turret_0*1_front", "炮塔正面 I"), (r"^turret_0*2_front", "炮塔正面 II"),
    (r"^turret_0*1_back", "炮塔后面 I"), (r"^turret_0*2_back", "炮塔后面 II"),
    (r"^turret_0*2_side", "炮塔侧面 II"), (r"^turret_side", "炮塔侧面"),
    (r"^turret_back", "炮塔后面"), (r"^turret_top|^turret_03_top", "炮塔顶部"),
    (r"^turret_bottom", "炮塔底部"), (r"^turret_commander", "车长指挥塔"),
    (r"^gun_mask_0*2|^gun_mask", "炮盾（脸）"), (r"^gun_barrel_armor", "炮管护套"),
    (r"^gun_trunnion", "炮耳轴"), (r"^gun_barrel", "炮管"),
    (r"breech", "炮闩"), (r"^gun_", "火炮部件"),
    (r"^ex_armor_turret", "炮塔附加装甲"), (r"^ex_armor_body", "车体附加装甲"),
    (r"^ex_armor", "附加装甲"), (r"^ex_decor", "外部装饰件"),
    (r"^ex_lantern", "车灯"), (r"^ex_", "外部挂件"),
    (r"^track_l", "左履带"), (r"^track_r", "右履带"), (r"^track", "履带"),
    (r"^wheel_l_drive", "左主动轮"), (r"^wheel_r_drive", "右主动轮"),
    (r"^wheel_l_back", "左诱导轮"), (r"^wheel_r_back", "右诱导轮"),
    (r"^wheel_l", "左负重轮"), (r"^wheel_r", "右负重轮"), (r"^wheel", "负重轮"),
    (r"^suspension|^spring", "悬挂"), (r"^fuel_tank", "油箱"),
    (r"^ammo", "弹药架"), (r"^engine", "发动机"), (r"^transmission", "传动装置"),
    (r"^crew", "乘员舱"), (r"^armor", "装甲"), (r"^hatch", "舱盖"),
    (r"^optic", "观瞄设备"), (r"^cannon_breech", "炮闩"), (r"^commander", "车长设备"),
    (r"^hull", "车体主结构"), (r"^decor", "装饰件"), (r"^antenna", "天线"),
    (r"machinegun|^mg_", "机枪"), (r"^track", "履带"),
    (r"^drive_turret", "炮塔驱动"), (r"^turret_hydraulics", "炮塔液压"),
    (r"^radiator", "散热器"), (r"^radio_station", "电台"),
    (r"^electronic_equipment", "电子设备"), (r"^fire_control_system", "火控系统"),
    (r"^power_system", "供电系统"), (r"^autoloader", "自动装弹机"),
    (r"^submodule", "内部结构件"), (r"^composite_armor", "复合装甲层"),
    (r"^inner_armor", "内部装甲"), (r"^driver", "驾驶员"), (r"^gunner", "炮手"),
    (r"^loader", "装填手"), (r"^commander", "车长"),
]
_CN_COMPILED = [(re.compile(a), b) for a, b in _CN_RULES]


def cn_name(node_name):
    """节点/部件中文名。规则已上移到 wtlib.part_cn（装甲页/飞机部件页/3D 面板共用一张表），
    这里只做兼容转发，保证同一个部件在三处显示同一个中文名。"""
    return W.part_cn(node_name)


# ------------------------------------------------------------------ 分层
# 四层：外部附加装甲 / 车体炮塔主装甲 / 内部装甲与内部模块 / 其它。
# 规则是**有序**的，第一条命中的为准；`layerWhy` 会把命中的那条理由一起返回，
# 前端面板和图例直接显示它，免得"为什么这块算外部"说不清。
LAYERS = ("outer", "hull", "inner", "other")
LAYER_LABEL = {"outer": "外部", "hull": "车体", "inner": "内部", "other": "其它"}
LAYER_FULL = {"outer": "外部 / 附加装甲", "hull": "车体 / 炮塔主装甲",
              "inner": "内部装甲 / 内部模块", "other": "其它"}

BUCKETS = ("hull", "turret", "mask", "other")
BUCKET_LABEL = {"hull": "车体", "turret": "炮塔", "mask": "炮盾", "other": "其它"}
_BUCKET_OF_GROUP = {"hull": "hull", "turret": "turret", "mask": "mask"}

# 内部模块前缀：`_dmg` 与 `_xray` 共用同一张表，保证同一个部件在两套模型里落到同一层
_MODULE_PREFIXES = (
    "engine", "transmission", "radiator", "power_system", "electronic_equipment",
    "radio_station", "fire_control_system", "sensor", "optic", "ammo", "fuel_tank",
    "cannon_breech", "autoloader", "drive_turret", "turret_hydraulics", "crew",
)
# 主装甲（车体/炮塔/炮盾）名字前缀
_HULL_PREFIXES = ("body_", "superstructure_", "hull", "turret", "mask", "gun_mask",
                  "hatch", "case_", "upper_hull", "lower_hull", "armor")
_CREW_RE = re.compile(r"^(driver|gunner|loader|commander|machine_gunner)(_\d+)?$")
_ENGINE_RE = re.compile(r"^engine(\d+)?$")
# 挂在车体上的外部件（侧裙板 / 装饰板 / 车灯）：部位归"车体"
_SIDE_HULL_PREFIXES = ("ex_armor_l", "ex_armor_r", "ex_armor_0", "ex_armor_1", "ex_armor_2",
                       "ex_armor_3", "ex_decor_l", "ex_decor_r", "ex_decor_0",
                       "ex_lantern", "ex_track")
# 飞机外观模型里的**特效节点**（不是机体几何，不该当可点部件渲染）。
# 全量扫描 404 个 aircrafts/*.grp（155,621 个节点名）后统计到的实际特效前缀：
#   flare*       排气焰（各 4 三角的小片，含 flare_aim_7 / fuse_flare / tail_flare 等变体）
#   fire*        发动机起火 / 排气管火焰（fire1_1 … fire6_24）
#   prop_side*   螺旋桨桨盘侧视（转速可视化的透明片）
#   jet_flame*   喷气机加力/尾喷火焰（F-4 上实测 588 三角、长 9m 的火焰 plume）
#   emtr_*       Dagor 发射器（emtr_exhaust / emtr_flare，排气焰发射点）
# 注意：flame/smoke/afterburn/torch/jetfire 这些名字在 404 个包里**一个都没有**，
# 不必加入；exhaust 只出现在 exhaust_shutter（P-47 涡轮废气活门，是实体）与
# emtr_exhaust（发射器），所以也不加裸 "exhaust"，避免误删实体件。
#
# **nozzle 不在这里**：实测 nozzle 在 F-4 / MiG-21 / Su-7 / F/A-18 / Lightning 等
# 全部是**实体发动机喷管**（金属花瓣/圆环，围绕尾喷轴一圈），只是三角密度不同
# （F-4 花瓣 12~16 三角、Su-7 圆环 171 三角 + 3168 三角端面），不是特效层。
# 加力/尾喷**火焰**是 jet_flame*（444/588 三角 plume），已在上面；把 nozzle 也删掉
# 就会把 Su-7 / MiG-23 / F/A-18 这些实体喷管（发动机一部分）整个删掉 →「发动机被删」。
_AIR_EFFECT_PREFIXES = ("flare", "fire", "prop_side", "jet_flame", "emtr_")

# 螺旋桨/旋翼节点名（只用来圈定"哪些节点是螺旋桨"，blur vs 叶片靠顶点几何判断，
# 绝不靠 prop02/prop03 这种名字一刀切）。含 propeller_shaft / prop_pitch 等，它们
# 由几何判断兜底（太小或非空心方片都判叶片/实体，不会被半透明）。
_PROP_GEOM_RE = re.compile(r"prop|rotor|propeller")


def _is_blur_billboard(pts):
    """判断一个螺旋桨子块的顶点投影是不是 blur 公告板（空心方片/圆盘）而非叶片。

    实测全机队 5883 个 prop/rotor/propeller 子块的顶点投影到 YZ（桨盘平面）后：
      * 叶片：顶点沿半径**连续**分布（hub→桨尖，2~4 条臂），中间环带
        (0.25R~0.6R) 必有顶点（2 叶桨至少 ~4%，4 叶桨 11%~63%）。
      * blur 公告板：正方形/圆盘**轮廓**，顶点只落在中心 hub(<0.25R) + 外圈
        （四角=1.0R、方边中点=0.707R），0.25R~0.6R 这一段**完全为空**。
    因此「0.25R~0.6R 环带顶点数为 0」是空心公告板的充分必要条件；叶片必然 >0。
    宁保守：顶点太少 / 半径太小的都判叶片（不半透明），绝不误半透明叶片。
    """
    if len(pts) < 8:
        return False
    ys = [p[1] for p in pts]
    zs = [p[2] for p in pts]
    cy = (min(ys) + max(ys)) / 2
    cz = (min(zs) + max(zs)) / 2
    rs = [math.hypot(p[1] - cy, p[2] - cz) for p in pts]
    r = max(rs)
    if r < 0.8:
        return False                       # 太小（hub / 轴 / 小件 / 喷气机风扇），不是桨盘公告板
    mid = sum(1 for rr in rs if 0.25 * r < rr < 0.6 * r)
    return mid == 0


def _mark_prop_blur(merged):
    """按顶点几何给螺旋桨子块打 propBlur 标记（在拼装完、_reindex 之后调用）。

    只对名字带 prop/rotor/propeller 的子块做顶点投影判断，其余一律 False。
    merged 里已经带了 world 坐标的 vertices / indices 与每个子块的 start/count。
    """
    idx = merged["indices"]
    verts = merged["vertices"]
    nv = len(verts) // 3
    for s in merged["submeshes"]:
        s["propBlur"] = False
        base = s.get("base") or s.get("name") or ""
        if not _PROP_GEOM_RE.search(base):
            continue
        seen = set()
        pts = []
        for k in range(s["start"], s["start"] + s["count"]):
            vi = idx[k]
            if vi >= nv or vi in seen:
                continue
            seen.add(vi)
            pts.append((verts[vi * 3], verts[vi * 3 + 1], verts[vi * 3 + 2]))
        s["propBlur"] = _is_blur_billboard(pts)


def _is_crew(base):
    return bool(_CREW_RE.match(base))


def classify_layer(node, part=None, source="dmg"):
    """节点名/部件 → (layer, why)。规则顺序即优先级。"""
    raw = str(node or "").lower()
    base = strip_suffix(raw)
    group = str((part or {}).get("group") or "").lower()
    pname = str((part or {}).get("name") or "").lower()
    key = strip_suffix(pname) if pname else base

    # ── 1 外部 / 附加装甲
    if group == "body_shields":
        return "outer", "组 body_shields（外部附加装甲）"
    if key.startswith("ex_") or base.startswith("ex_"):
        return "outer", "名字以 ex_ 开头（外部 / 附加件）"

    # ── 2 内部装甲 / 内部模块
    if group == "inner_armor" or key.startswith("inner_armor"):
        return "inner", "inner_armor（内部装甲）"
    if key.startswith("composite_armor") or base.startswith("composite_armor"):
        return "inner", "composite_armor_*（复合装甲层）"
    if key.startswith("submodule") or base.startswith("submodule"):
        return "inner", "submodule（内部结构件）"
    if group in W.INTERNAL_GROUPS:
        return "inner", "组 %s（内部件）" % group
    if _is_crew(key) or _is_crew(base):
        return "inner", "乘员"
    for pre in _MODULE_PREFIXES:
        if key.startswith(pre) or base.startswith(pre):
            return "inner", "内部模块 %s*" % pre

    # ── 3 车体 / 炮塔 / 炮盾主装甲
    if key.startswith("gun_trunnion") or base.startswith("gun_trunnion"):
        return "hull", "gun_trunnion（炮耳轴）"
    if base in ("@root", "root") or base.startswith("bone_"):
        return "hull", "车身外形粗块（骨骼 %s）" % base
    for pre in _HULL_PREFIXES:
        if key.startswith(pre) or base.startswith(pre):
            return "hull", "主装甲 %s*" % pre
    if group in _BUCKET_OF_GROUP:
        return "hull", "组 %s（主装甲）" % group

    # ── 4 剩下的
    if source == "xray":
        return "inner", "X 光模型内部模块"
    return "other", "没命中任何层规则，归其它"


def classify_bucket(node, part=None, has_turret_group=True):
    """部位分桶：车体 / 炮塔 / 炮盾 / 其它（按名字 + DamageParts 组名）。

    * `gun_mask*` / `mask` → 炮盾
    * 名字带 `turret` → 炮塔；但**没有 turret 组**的车（斐迪南这类固定战斗室）
      名字里的 turret_* 其实是战斗室，归车体
    * `body_*` / `superstructure_*` / `@root` / 舱盖 → 车体
    * 裙板类 `ex_armor_l|r|0*`、`ex_decor_l|r|0*`、车灯 → 车体（挂在车体侧面/前后）
    * 负重轮 / 悬挂 / 履带 / 炮管 / 其它挂件 → 其它
    """
    raw = str(node or "").lower()
    base = strip_suffix(raw)
    group = str((part or {}).get("group") or "").lower()
    pname = str((part or {}).get("name") or "").lower()
    key = strip_suffix(pname) if pname else base
    for k in (key, base):
        if "mask" in k:
            return "mask", "名字含 mask（炮盾）"
    for k in (key, base):
        if "turret" in k:
            if has_turret_group:
                return "turret", "名字含 turret（炮塔）"
            return "hull", "名字含 turret，但这台车没有 turret 组（固定战斗室）→ 车体"
    for k in (key, base):
        if k.startswith(("body_", "superstructure_")) or k in ("@root", "root") \
                or k.startswith(("hull", "hatch", "case_")):
            return "hull", "名字是车体/战斗室（%s）" % k
    for k in (key, base):
        if k.startswith(_SIDE_HULL_PREFIXES):
            return "hull", "挂在车体上的外部件（%s）" % k
    for gname, bucket in _BUCKET_OF_GROUP.items():
        if group.startswith(gname):
            return bucket, "组 %s" % group
    return "other", "其它"


# ------------------------------------------------------------------ 部件表
def _part_index(tank_page):
    """名字 -> 装甲字段（含继承后的值）。

    容器里的部件 name 带前缀（submodule/ex_armor_01_dm），3D 模型的节点名只有叶子名，
    所以额外用 leaf 建一份索引（不覆盖已有的完整名）。
    """
    idx = {}
    for p in tank_page.get("parts") or []:
        idx[p["name"].lower()] = p
    for p in tank_page.get("parts") or []:
        leaf = str(p.get("leaf") or "").lower()
        if leaf and leaf not in idx:
            idx[leaf] = p
    return idx


def _family_pick(node_name, fam):
    """节点名 → DamageParts 部件（family 反查；与装甲页 part_in3d 同一套规则）。
    直升机/飞机的模型节点名常和 DamageParts 不同词：prop01_1 ↔ propeller_shaft1_dm、
    blister1 ↔ armor1_dm、gun1 ↔ cannon1_dm、optic1_gun ↔ optic_block1_dm…
    只做精确匹配会把这些部件判成「没有对应 DamageParts」→ 3D 面板只读、hp 不让调。"""
    if not fam:
        return None
    base = strip_suffix(str(node_name or "").lower())
    cands = fam.get(base)
    if not cands:
        return None
    def _score(p):
        z = str(p.get("zone") or "")
        return (0 if (z and z != "其他") else 1, len(str(p.get("name") or "")))
    return sorted(cands, key=_score)[0]


def _match_part(node_name, idx, fam=None):
    for k in part_key(node_name):
        hit = idx.get(k)
        if hit:
            return hit
    fp = _family_pick(node_name, fam)
    if fp is not None:
        return fp
    return None


def _has_turret_group(tank_page):
    for p in tank_page.get("parts") or []:
        if str(p.get("group") or "").lower().startswith("turret"):
            return True
    return False


# ------------------------------------------------------------------ 部件 ↔ 3D
# 「这个部件在 3D 里到底有没有模型」——只读节点名（dynmodel.parse 不碰顶点数据），
# 单台 10~60ms，按单位 LRU 缓存；装甲页用它给每个部件标「3D 可见 / 无独立模型」。
_PARTS3D_CACHE = collections.OrderedDict()
_PARTS3D_MAX = 64
_PARTS3D_LOCK = threading.RLock()


def parts3d_map(unit, model, kind="tank"):
    """{基名: ["dmg"|"collision"|"xray", ...]} —— 该载具 3D 模型里真实存在的部件节点。

    3D 视图画出来的东西只有三类：伤害模型（`_dmg`，飞机退回外观模型）、碰撞壳
    （`<model>_collision`）、X 光内部模块（`<model>_xray`）。不在这些节点名里的
    DamageParts 部件 = 伤害模型里有条目、但**没有独立几何** → 3D 里看不到。
    读不到模型时返回 None（=未知，界面显示「未能检测」，不瞎标）。
    """
    key = "%s|%s" % (str(unit or "").lower(), str(model or "").lower())
    with _PARTS3D_LOCK:
        hit = _PARTS3D_CACHE.get(key)
        if hit is not None:
            _PARTS3D_CACHE.move_to_end(key)
            return hit
    if not model:
        return None
    out = {}
    try:
        g = grp.open_unit(unit, model)
    except Exception:
        return None

    def _add(name, src):
        base = strip_suffix(str(name or "").lower())
        if not base or base.startswith("@"):
            return
        out.setdefault(base, set()).add(src)

    # 伤害模型（飞机没有 _dmg 时 dynamic_model 会退回外观模型，节点名同样是部件名）
    try:
        dm_name = g.dynamic_model(model=model, prefer="_dmg")
        dm = dynmodel.parse(g.resource(dm_name))
        lod = min(1, len(dm["lods"]) - 1)
        for r in dm["lods"][lod]["rigids"]:
            _add(r["node"], "dmg")
    except Exception:
        pass
    # 碰撞壳（主装甲板的精确逐板几何）
    try:
        cname = str(model) + "_collision"
        if g.entry(cname):
            _, nodes, _, _ = collision_decode.parse_data(g.resource(cname))
            for n in nodes:
                _add(getattr(n, "name", ""), "collision")
    except Exception:
        pass
    # X 光内部模块（发动机/弹药架/乘员…）
    try:
        xname = str(model) + "_xray"
        if g.entry(xname):
            xm = dynmodel.parse(g.resource(xname))
            lod = min(1, len(xm["lods"]) - 1)
            for r in xm["lods"][lod]["rigids"]:
                _add(r["node"], "xray")
    except Exception:
        pass
    val = {k: sorted(v) for k, v in out.items()}
    with _PARTS3D_LOCK:
        _PARTS3D_CACHE[key] = val
        _PARTS3D_CACHE.move_to_end(key)
        while len(_PARTS3D_CACHE) > _PARTS3D_MAX:
            _PARTS3D_CACHE.popitem(last=False)
    return val


def part_in3d(part_name, idx):
    """部件名 → (是否在 3D 里, 来源列表, 匹配方式)。

    匹配方式：
      "exact"  —— 名字直接对上模型节点（part_key 归一，最可靠）
      "family" —— 名称族 + 序号对上（飞机常见：DamageParts 叫 `cannon1_dm`，模型节点叫 `gun1`；
                  `optic_block1_dm` ↔ `optic1_turret`；`propeller_shaft1_dm` ↔ `prop01_1`）
      ""       —— 没对上（这类部件伤害模型里有条目，但 3D 模型里没有它的网格）
    """
    if not idx:
        return None, [], ""
    for k in part_key(part_name):
        hit = idx.get(k)
        if hit:
            return True, hit, "exact"
    base = strip_suffix(str(part_name or "").lower())
    m = re.match(r"^([a-z_]+?)(\d+)$", base)
    stem, num = (m.group(1), m.group(2)) if m else (base, "")
    fams = None
    for key, fam in _PART3D_FAMILY.items():
        if stem == key or stem.startswith(key):
            fams = fam
            break
    if not fams:
        return False, [], ""
    hits = []
    for k in idx.keys():
        kf = None
        for f in fams:
            if k == f or k.startswith(f + "_") or re.match("^" + re.escape(f) + r"\d", k):
                kf = f
                break
        if not kf:
            continue
        if num:
            # 序号必须一致：optic_block1 ↔ optic1_* / optic01_*，不会把 optic2 当成 optic1
            if not re.match("^" + re.escape(kf) + r"0*" + re.escape(num) + r"(?:$|[_a-z0-9])", k):
                continue
        hits.append(k)
    if not hits:
        return False, [], ""
    srcs = sorted({s for k in hits for s in idx[k]})
    return True, ["family:" + ",".join(sorted(hits)[:4])] + srcs, "family"


# 部件名主干 → 3D 模型节点名族（飞机/直升机的伤害模型名与模型节点名经常不同词）
_PART3D_FAMILY = {
    "cannon": ("gun", "cannon", "mgun"),
    "mgun": ("mg", "mgun", "gun", "machinegun"),
    "machinegun": ("mg", "machinegun", "gun"),
    "optic_block": ("optic",),
    "optical_block": ("optic", "optical"),
    "optic": ("optic", "optical"),
    "cockpit_countrol": ("cockpit", "pilot"),
    "cockpit_control": ("cockpit", "pilot"),
    "cockpit": ("cockpit", "pilot"),
    "electronic_block": ("electronic",),
    "electronic_equipment": ("electronic",),
    "electronic": ("electronic",),
    "engine": ("engine", "eng"),
    "transmission": ("transmission",),
    "apu": ("apu",),
    "propeller_shaft": ("prop", "rotor"),
    "propeller": ("prop", "rotor"),
    "rotor": ("rotor", "prop"),
    "radar": ("radar",),
    "ircm": ("ircm",),
    "oil": ("oil",),
    "tank": ("tank",),
    "tail": ("tail",),
    "wing": ("wing",),
    "fin": ("fin",),
    "fuse": ("fuse",),
    "gear": ("gear", "wheel"),
    "armor": ("armor", "blister"),
    "turret": ("turret",),
    "gun": ("gun",),
}


def parts_family_reverse(unit, model, kind, tank_page):
    """{3D 节点基名: [DamageParts 部件 dict, ...]} —— 与装甲页 part_in3d 的 family 结果一致，
    按单位缓存。3D _decorate 用它把 prop01_1/blister1/gun1/optic1_* 这类节点接回 DamageParts。"""
    key = "fam|%s|%s" % (str(unit or "").lower(), str(model or "").lower())
    with _PARTS3D_LOCK:
        hit = _PARTS3D_CACHE.get(key)
        if hit is not None:
            _PARTS3D_CACHE.move_to_end(key)
            return hit
    p3 = parts3d_map(unit, model, kind)
    rev = {}
    if p3:
        for p in (tank_page or {}).get("parts") or []:
            try:
                _ok, where, how = part_in3d(p.get("name"), p3)
            except Exception:
                continue
            if how != "family":
                continue
            for tok in where:
                if not str(tok).startswith("family:"):
                    continue
                for n in str(tok)[7:].split(","):
                    n = n.strip().lower()
                    if not n:
                        continue
                    rev.setdefault(n, {})[str(p.get("name"))] = p
    val = {k: list(v.values()) for k, v in rev.items()}
    with _PARTS3D_LOCK:
        _PARTS3D_CACHE[key] = val
        _PARTS3D_CACHE.move_to_end(key)
        while len(_PARTS3D_CACHE) > _PARTS3D_MAX:
            _PARTS3D_CACHE.popitem(last=False)
    return val


# ------------------------------------------------------------------ 网格
def _node_transforms(g, model, prefer):
    """取 `<model><prefer>_skeleton` 的节点世界矩阵；拿不到就返回空表（部件会堆在原点）。"""
    for name in (model + prefer + "_skeleton", model + "_skeleton"):
        if g.entry(name):
            try:
                return dynmodel.parse_skeleton(g.resource(name)), name
            except Exception as e:
                return {}, "解码失败：" + str(e)[:100]
    return {}, None


def _engine_info(g, model, submeshes):
    """发动机几何到底在哪：先查已经解出来的 `_dmg` 部件，再查 `_xray` 的骨架（不解模型）。"""
    dmg_hits = [s for s in submeshes
                if s.get("source") == "dmg" and _ENGINE_RE.match(s.get("base") or "")]
    dmg_total = sum(1 for s in submeshes if s.get("source") == "dmg")
    xray_hits, xray_skel = [], None
    try:
        xn = model + "_xray_skeleton"
        if g.entry(xn):
            names = dynmodel.parse_skeleton(g.resource(xn))
            xray_skel = xn
            xray_hits = sorted(n for n in names if _ENGINE_RE.match(strip_suffix(n)))
    except Exception:
        xray_hits, xray_skel = [], None
    xray_loaded = any(s.get("source") == "xray" for s in submeshes)
    if dmg_hits:
        note = "发动机几何在 _dmg 里（%d 个：%s），橙色渲染" % (
            len(dmg_hits), ", ".join(s["name"] for s in dmg_hits[:4]))
    elif xray_hits and xray_loaded:
        note = ("该车 _dmg 不含发动机网格（已核实 %d 个 _dmg 部件全无 engine*）；"
                "_xray 里有 %s，已橙色渲染" % (dmg_total, ", ".join(xray_hits)))
    elif xray_hits:
        note = ("该车 _dmg 不含发动机网格（已核实 %d 个 _dmg 部件全无 engine*）；"
                "_xray 骨架里有 %s —— 勾「X 光内部模块」即可显示并改马力"
                % (dmg_total, ", ".join(xray_hits)))
    else:
        note = "该车 _dmg 与 _xray 都不含发动机网格（_dmg %d 个部件、_xray 骨架 %s）" % (
            dmg_total, "有" if xray_skel else "缺")
    return {"inDmg": len(dmg_hits), "inXray": len(xray_hits), "xrayLoaded": xray_loaded,
            "xraySkeleton": xray_skel, "dmgParts": dmg_total,
            "names": [s["name"] for s in dmg_hits] + xray_hits, "note": note}


def _collision_plates(g, model):
    """解码 `<model>_collision`，返回主装甲板（layer==hull）的逐板网格（世界坐标）。

    碰撞壳里 198 块 = 完整 DamageParts 集合：主装甲（body_/superstructure_/turret_/
    gun_mask …）用这里解出来的精确逐板几何；ex_* 附加装甲、履带/炮管、内部模块
    （发动机/弹药/乘员）仍走 `_dmg` / `_xray`，不重复收。所以这里只收 layer==hull。

    返回 dict 与 dynmodel.build_mesh 同构：{vertices, indices, submeshes, bbox}，
    每个 submesh = {name, start, count, bbox, state, suffix, base}。
    没有 collision 资源 / 解码失败时返回 None（该载具仍能看 _dmg + 车身底图）。
    """
    cname = str(model) + "_collision"
    if not g.entry(cname):
        return None
    try:
        _, nodes, _, _ = collision_decode.parse_data(g.resource(cname))
    except Exception:
        return None
    verts = []
    idx = []
    subs = []
    lo = [1e30] * 3
    hi = [-1e30] * 3
    for n in nodes:
        if classify_layer(n.name, None, "collision")[0] != "hull":
            continue
        if not n.vertices or not n.indices:
            continue
        voff = len(verts) // 3
        start = len(idx)
        sub_lo = [1e30] * 3
        sub_hi = [-1e30] * 3
        for p in n.vertices:
            w = collision_decode.apply_node_tm(n, p)
            verts.extend((w[0], w[1], w[2]))
            for k in range(3):
                if w[k] < sub_lo[k]:
                    sub_lo[k] = w[k]
                if w[k] > sub_hi[k]:
                    sub_hi[k] = w[k]
                if w[k] < lo[k]:
                    lo[k] = w[k]
                if w[k] > hi[k]:
                    hi[k] = w[k]
        nv = len(n.vertices)
        for vi in n.indices:
            if 0 <= vi < nv:
                idx.append(voff + vi)
        if len(idx) == start:
            continue
        _, sfx, base = dynmodel.classify_node(n.name)
        subs.append({"name": n.name, "start": start, "count": len(idx) - start,
                     "state": "intact", "suffix": sfx, "base": base,
                     "bbox": [sub_lo, sub_hi]})
    if not subs:
        lo = hi = [0.0, 0.0, 0.0]
    return {"vertices": verts, "indices": idx, "submeshes": subs, "bbox": [lo, hi]}


def _build_payload(unit, tank_page, kind, use_body=True, use_xray=False, origin=None):
    model = tank_page.get("model")
    if not model:
        raise ValueError("这台载具的 blk 里没有 model 字段，找不到模型包")
    g = grp.open_unit(unit, model)
    warnings = []

    # 0.5) 碰撞壳先解出来：既拿主装甲板的精确逐板几何（世界坐标），也用它的基名
    #     压掉 `_dmg` 里同名的粗块（碰撞壳优先）。
    col = _collision_plates(g, model)
    col_hull_bases = set(s["base"] for s in col["submeshes"]) if col else set()

    # 1) 伤害模型（可点选；完好与残骸都收下，靠 state 区分）
    dm_name = g.dynamic_model(model=model, prefer="_dmg")
    dm = dynmodel.parse(g.resource(dm_name))
    skel, skel_name = _node_transforms(g, model, "_dmg")
    if not skel:
        warnings.append("伤害模型的骨架没读到（%s），部件会堆在原点" % (skel_name or "缺资源"))
    lod = 1 if len(dm["lods"]) > 1 else 0

    # 飞机没有 `<model>_dmg` 伤害模型：`dynamic_model(prefer="_dmg")` 会退回外观模型
    # `<model>`（实测 411 个飞机 grp 里 0 个有 _dmg；飞机的 _xray 在单独的
    # aircraft_xray.grp 里，也不在家族包里）。外观模型里 `_dmg` 后缀 = 损坏状态
    # （prop01_1_dmg 是打坏/顺桨后的螺旋桨），与坦克伤害模型相反；flare/fire/
    # prop_side 这类特效节点也不是机体。这里把两者都从"可点部件"里剥掉。
    is_air = kind == "air"
    air_effect_bases = set()
    if is_air:
        for r in dm["lods"][lod]["rigids"]:
            base = dynmodel.classify_node(r["node"])[2]
            if base.startswith(_AIR_EFFECT_PREFIXES):
                air_effect_bases.add(base)

    # 0) 外观模型先解出来：它决定"哪些 `_dmg` 网格要让位"
    #    **炮管**是唯一必须让位的：`gun_barrel_dmg` 是**损坏状态**的炮管（实测比外观模型短
    #    0.58 m、炮口是一撮散开的细三角），游戏里完好状态下画的是外观模型那根。所以炮管
    #    改从外观模型取（走"完好替身"那条路），`_dmg` 那根不建。
    PREFER_BODY_PREFIXES = ("gun_barrel",)
    body_name = None
    bm = None
    bskel = {}
    if use_body:
        try:
            cand = g.dynamic_model(model=model, prefer="")
            if cand != dm_name:
                body_name = cand
        except Exception as e:
            warnings.append("外观模型不可用：" + str(e)[:120])
    if body_name:
        try:
            bm = dynmodel.parse(g.resource(body_name))
            bskel, bskel_name = _node_transforms(g, model, "")
        except Exception as e:
            warnings.append("外观模型解码失败：" + str(e)[:160])
            bm, body_name = None, None
    prefer_body = set()        # 让位给外观模型的基名
    if bm is not None:
        s_lod = min(1, len(bm["lods"]) - 1)
        body_bases = set(dynmodel.classify_node(r["node"])[2]
                         for r in bm["lods"][s_lod]["rigids"])
        for r in dm["lods"][lod]["rigids"]:
            base = dynmodel.classify_node(r["node"])[2]
            if base.lower().startswith(PREFER_BODY_PREFIXES) and base in body_bases:
                prefer_body.add(base)
        if prefer_body:
            warnings.append("炮管改用外观模型（%s）：`_dmg` 里那套是损坏状态"
                            % ", ".join(sorted(prefer_body)[:4]))

    parts_mesh = dynmodel.build_mesh(dm, lod, node_tm=skel,
                                     skip_bases=prefer_body | col_hull_bases | air_effect_bases,
                                     dmg_is_damaged=is_air)
    if parts_mesh["untransformed"]:
        warnings.append("骨架里缺 %d 个部件节点（%s），这些按原点摆"
                        % (len(parts_mesh["untransformed"]),
                           ", ".join(parts_mesh["untransformed"][:4])))

    merged = {"vertices": list(parts_mesh["vertices"]),
              "indices": list(parts_mesh["indices"]),
              "submeshes": [], "bbox": None}
    dmg_bases = set()          # 伤害模型里出现过的全部基名
    intact_bases = set()       # 伤害模型里**有完好网格**的基名
    for s in parts_mesh["submeshes"]:
        dmg_bases.add(s["base"])
        if s["state"] == "intact":
            intact_bases.add(s["base"])
        merged["submeshes"].append({"name": s["name"], "count": s["count"],
                                    "bbox": s["bbox"], "role": "part", "source": "dmg",
                                    "state": s["state"], "suffix": s["suffix"],
                                    "base": s["base"]})

    # 1.5) 碰撞壳主装甲板：世界坐标、逐板独立（首上/首下/炮塔正面/炮盾…）
    if col is None:
        warnings.append("碰撞资源 %s_collision 不可用，主装甲板仍用车身粗块兜底" % model)
    else:
        voff = len(merged["vertices"]) // 3
        merged["vertices"].extend(col["vertices"])
        merged["indices"].extend(i + voff for i in col["indices"])
        for s in col["submeshes"]:
            merged["submeshes"].append({"name": s["name"], "count": s["count"],
                                        "bbox": s["bbox"], "role": "part",
                                        "source": "collision", "state": "intact",
                                        "suffix": s["suffix"], "base": s["base"]})

    # 2) 外观模型（车身底图，低 LOD；按骨骼分组，只有 @root / bone_* 这类粗块）
    #    分两拨建：
    #      a) 底图粗块 LOD2：跳过伤害模型里**有网格**的基名，同一块板不画两遍；
    #      b) 完好替身 LOD1：伤害模型里**只有残骸**（`_dstr` 有、`_dmg` 没有）的板，
    #         加上"故意让位"的炮管 —— 在外观模型里正是它的完好外观，
    #         残骸默认藏起来，默认视图画替身 → 默认看到的就是没坏的车。
    body_lod = None
    standin_lod = None
    body_skipped = 0
    standin_bases = set(b for b in dmg_bases if b not in intact_bases) | set(prefer_body)
    if body_name and bm is not None:
        try:
            body_lod = min(2, len(bm["lods"]) - 1)
            # 底图粗块要跳过"伤害模型已经画了"和"要由替身来画"的全部基名，否则同一块板画两遍
            body = dynmodel.build_mesh(bm, body_lod, node_tm=bskel,
                                       skip_bases=dmg_bases | standin_bases)
            body_skipped = body.get("skipped", 0)
            voff = len(merged["vertices"]) // 3
            merged["vertices"].extend(body["vertices"])
            merged["indices"].extend(i + voff for i in body["indices"])
            for s in body["submeshes"]:
                merged["submeshes"].append({"name": s["name"], "count": s["count"],
                                            "bbox": s["bbox"], "role": "body",
                                            "source": "body", "state": "intact",
                                            "suffix": s["suffix"], "base": s["base"]})
        except Exception as e:
            warnings.append("外观模型解码失败：" + str(e)[:160])
            body_name = None
            body_lod = None
        # b) 只有残骸的板（+ 让位的炮管）→ 用外观模型的高 LOD 建完好替身
        if bm is not None and standin_bases:
            try:
                standin_lod = min(1, len(bm["lods"]) - 1)
                stn = dynmodel.build_mesh(bm, standin_lod, node_tm=bskel,
                                          only_bases=standin_bases)
                if stn["submeshes"]:
                    voff = len(merged["vertices"]) // 3
                    merged["vertices"].extend(stn["vertices"])
                    merged["indices"].extend(i + voff for i in stn["indices"])
                    for s in stn["submeshes"]:
                        merged["submeshes"].append({
                            "name": s["name"], "count": s["count"], "bbox": s["bbox"],
                            "role": "body", "source": "body", "state": "intact",
                            "suffix": s["suffix"], "base": s["base"],
                            "standInFor": s["base"],
                            "standInWhy": ("prefer_body" if s["base"] in prefer_body
                                           else "no_intact_dmg")})
            except Exception as e:
                warnings.append("完好替身没建出来（%s）：%s"
                                % (", ".join(sorted(standin_bases)[:4]), str(e)[:120]))

    # 3) X 光模型（内部模块；默认不解，勾了才解）
    xray_name = None
    if use_xray:
        xn = model + "_xray"
        if not g.entry(xn):
            # 飞机 _xray 不在载具家族 grp，而在 aircraft_xray.grp（+ aircraft_logic.grp 骨架）；
            # 旧逻辑直接放弃 → 飞机的「X 光内部模块」永远为空。这里改用 xray_geometry。
            _xg = []
            if kind in ("air", "helicopter"):
                try:
                    _xg = xray_geometry(model)
                except Exception:
                    _xg = []
            if _xg:
                for _it in _xg:
                    _vs = _it.get("verts") or []
                    _ix = _it.get("indices") or []
                    if not _vs or not _ix:
                        continue
                    _voff = len(merged["vertices"]) // 3
                    merged["vertices"].extend(_vs)
                    merged["indices"].extend(i + _voff for i in _ix)
                    _xs = _it.get("name") or "xray"
                    merged["submeshes"].append({
                        "name": _xs, "count": len(_ix), "role": "part",
                        "source": "xray", "state": "intact",
                        "suffix": "_xray", "base": _xs,
                        "bbox": [[min(_vs[0::3]), min(_vs[1::3]), min(_vs[2::3])],
                                 [max(_vs[0::3]), max(_vs[1::3]), max(_vs[2::3])]],
                    })
                xray_name = "aircraft_xray.grp"
            else:
                warnings.append("这台载具的 grp 里没有 %s，X 光内部模块不可用" % xn)
        else:
            try:
                xm = dynmodel.parse(g.resource(xn))
                xskel, xskel_name = _node_transforms(g, model, "_xray")
                if not xskel:
                    warnings.append("X 光模型的骨架没读到（%s），模块会堆在原点"
                                    % (xskel_name or "缺资源"))
                xlod = 0
                xr = dynmodel.build_mesh(xm, xlod, node_tm=xskel)
                voff = len(merged["vertices"]) // 3
                merged["vertices"].extend(xr["vertices"])
                merged["indices"].extend(i + voff for i in xr["indices"])
                for s in xr["submeshes"]:
                    merged["submeshes"].append({"name": s["name"], "count": s["count"],
                                                "bbox": s["bbox"], "role": "part",
                                                "source": "xray", "state": "intact",
                                                "suffix": s["suffix"], "base": s["base"]})
                xray_name = xn
            except Exception as e:
                warnings.append("X 光模型解码失败：" + str(e)[:160])

    # 4) 残骸 / 完好 配对
    #    一块板可能有三种来源：`_dmg` 完好网格 / `_dmg` 残骸网格 / 外观模型里的完好替身。
    #    默认视图只要"完好"那一份：
    #      * 有完好网格   → 画它，残骸默认藏
    #      * 只有残骸     → 有替身就画替身、藏残骸
    #      * 只有残骸且没替身 → 只能画残骸，前端标「仅损毁模型可用」
    standin_ok = set(s["base"] for s in merged["submeshes"] if s.get("standInFor"))
    for s in merged["submeshes"]:
        base = s["base"]
        if s["source"] == "body":
            s["siblingIntact"] = False
            s["onlyDestroyed"] = False
            s["hiddenByDefault"] = False
            s.setdefault("standInFor", None)
            s["destroyedBase"] = bool(s["standInFor"])
            continue
        if s["source"] != "dmg":
            s["standInFor"] = None
            s["siblingIntact"] = False
            s["onlyDestroyed"] = False
            s["hiddenByDefault"] = False
            s["destroyedBase"] = False
            continue
        destroyed = s["state"] == "destroyed"
        has_intact = base in intact_bases
        has_standin = base in standin_ok
        s["standInFor"] = None
        s["siblingIntact"] = bool(destroyed and has_intact)
        s["onlyDestroyed"] = bool(destroyed and not has_intact and not has_standin)
        s["hiddenByDefault"] = bool(destroyed and (has_intact or has_standin))
        s["destroyedBase"] = False

    _reindex(merged)
    _mark_prop_blur(merged)
    stats = _stats(merged)
    stats["dmgResource"] = dm_name
    stats["bodyResource"] = body_name
    stats["xrayResource"] = xray_name
    stats["skeleton"] = skel_name
    stats["skeletonNodes"] = len(skel)
    stats["dmgLod"] = lod
    stats["bodyLod"] = body_lod
    stats["lodCount"] = len(dm["lods"])
    stats["sourceNodes"] = len(dm["names"])
    stats["bodySkipped"] = max(0, body_skipped)
    stats["standinLod"] = standin_lod
    stats["standinBases"] = sorted(standin_bases)
    stats["preferBody"] = sorted(prefer_body)
    stats["collisionResource"] = (model + "_collision") if col is not None else None
    stats["collisionPlates"] = len(col["submeshes"]) if col is not None else 0
    stats["collisionSkippedDmg"] = len(col_hull_bases & dmg_bases) if col is not None else 0
    stats["engine"] = _engine_info(g, model, merged["submeshes"])
    # 物理原点：坦克 = 方向机中心（bone_turret 节点世界坐标）；飞机/舰船退回包围盒中心
    _turret = None
    for _n, _w in (skel or {}).items():
        if "turret" in str(_n).lower():
            _turret = [_w[12], _w[13], _w[14]]
            break
    _ship_origin = None
    if kind == "ship" and merged.get("bbox"):
        lo, hi = merged["bbox"]
        # 吃水线 ≈ 龙骨往上 60% 船高（无现成 draft 字段，用经验比例）
        _ship_origin = [(lo[0] + hi[0]) / 2, lo[1] + 0.6 * (hi[1] - lo[1]), (lo[2] + hi[2]) / 2]
    merged["origin"] = origin if origin is not None else (_turret or _ship_origin)
    return merged, stats, warnings


def _reindex(merged):
    """按顺序累加每个子块在 indices 里的区间（拼装后必须重算 start）。"""
    at = 0
    for s in merged["submeshes"]:
        s["start"] = at
        at += s["count"]


def _stats(merged):
    v = merged["vertices"]
    lo = [1e30] * 3
    hi = [-1e30] * 3
    for i in range(0, len(v), 3):
        for k in range(3):
            if v[i + k] < lo[k]:
                lo[k] = v[i + k]
            if v[i + k] > hi[k]:
                hi[k] = v[i + k]
    if lo[0] > hi[0]:
        lo, hi = [0, 0, 0], [0, 0, 0]
    merged["bbox"] = [lo, hi]
    return {"vertices": len(v) // 3, "indices": len(merged["indices"]),
            "triangles": len(merged["indices"]) // 3,
            "submeshes": len(merged["submeshes"])}


def _decorate(geom, stats, tank_page, warnings):
    """把装箱值/中文名/装甲字段/分层挂到每个子块上（每次请求都重算，改动后立刻生效）。"""
    idx = _part_index(tank_page)
    _kind = str((tank_page or {}).get("kind") or "")
    _fam = None
    if _kind in ("air", "helicopter"):
        try:
            _fam = parts_family_reverse(tank_page.get("unit"), tank_page.get("model"),
                                        _kind, tank_page)
        except Exception:
            _fam = None
    has_turret = _has_turret_group(tank_page)
    subs = []
    matched = 0
    layers = {k: 0 for k in LAYERS}
    layer_tris = {k: 0 for k in LAYERS}
    buckets = {k: 0 for k in BUCKETS}
    state_count = {"intact": 0, "destroyed": 0}
    only_destroyed = 0
    hidden_default = 0
    for s in geom["submeshes"]:
        p = _match_part(s["name"], idx, _fam)
        layer, layer_why = classify_layer(s["name"], p, s.get("source") or "dmg")
        bucket, bucket_why = classify_bucket(s["name"], p, has_turret)
        cn = cn_name(p.get("leaf") or p["name"] if p else s["name"])
        tris = s["count"] // 3
        row = {"name": s["name"], "cn": cn, "start": s["start"], "count": s["count"],
               "bbox": [[round(c, 4) for c in s["bbox"][0]],
                        [round(c, 4) for c in s["bbox"][1]]],
               "role": s["role"], "source": s.get("source") or "dmg",
               "part": p["name"] if p else None,
               "group": p["group"] if p else None,
               "zone": p["zone"] if p else None,
               "zoneLabel": p["zoneLabel"] if p else None,
               "internal": bool(p["internal"]) if p else False,
               "nonArmor": bool(p["nonArmor"]) if p else False,
               "layer": layer, "layerLabel": LAYER_LABEL[layer], "layerWhy": layer_why,
               "bucket": bucket, "bucketLabel": BUCKET_LABEL[bucket],
               "bucketWhy": bucket_why,
               "state": s.get("state") or "intact",
               "suffix": s.get("suffix"),
               "base": s.get("base") or strip_suffix(s["name"]),
                "era": bool(str(s.get("base") or strip_suffix(s["name"]) or "").lower().startswith("ex_armor")),
               "module": bool(s.get("module")) or (s.get("source") == "xray"),
               "engine": bool(_ENGINE_RE.match(s.get("base") or "")),
               "propBlur": bool(s.get("propBlur")),
               "siblingIntact": bool(s.get("siblingIntact")),
               "onlyDestroyed": bool(s.get("onlyDestroyed")),
               "hiddenByDefault": bool(s.get("hiddenByDefault")),
               "standInFor": s.get("standInFor"),
               "standInWhy": s.get("standInWhy"),
               "destroyedBase": bool(s.get("destroyedBase")),
               "armor": ({"thickness": p["thickness"], "quality": p["quality"],
                          "class": p["class"], "max": p["max"], "hp": p["hp"],
                          "inherited": p["inherited"],
                          # fix309（只读）：受击强制切断规则（DamageEffects；air/heli 才有）
                          "effects": p.get("effects") or {},
                          "forcedBy": p.get("forcedBy") or []} if p else None)}
        if p:
            matched += 1
        layers[layer] += 1
        layer_tris[layer] += tris
        buckets[bucket] += 1
        state_count[row["state"]] = state_count.get(row["state"], 0) + 1
        if row["onlyDestroyed"]:
            only_destroyed += 1
        if row["hiddenByDefault"]:
            hidden_default += 1
        subs.append(row)
    stats = dict(stats)
    stats["matched"] = matched
    stats["matchRate"] = round(matched / max(1, len(subs)), 3)
    stats["layers"] = layers
    stats["layerTriangles"] = layer_tris
    stats["buckets"] = buckets
    stats["intact"] = state_count["intact"]
    stats["destroyed"] = state_count["destroyed"]
    stats["onlyDestroyed"] = only_destroyed
    stats["hiddenByDefault"] = hidden_default
    stats["parts"] = sum(1 for s in subs if s["role"] == "part")
    stats["bodyBlocks"] = sum(1 for s in subs if s["role"] == "body")
    stats["standIns"] = sum(1 for s in subs if s["standInFor"])
    stats["xray"] = any(s["source"] == "xray" for s in subs)
    stats["xraySubmeshes"] = sum(1 for s in subs if s["source"] == "xray")
    stats["engine"] = dict(stats.get("engine") or {})
    stats["engine"]["submeshes"] = sum(1 for s in subs if s["engine"])
    stats["engine"]["ids"] = [s["name"] for s in subs if s["engine"]]
    return {"unit": tank_page.get("unit"), "name": tank_page.get("name"),
            "model": tank_page.get("model"), "kind": tank_page.get("kind"),
            "layers": {k: {"label": LAYER_LABEL[k], "full": LAYER_FULL[k]} for k in LAYERS},
            "buckets": {k: BUCKET_LABEL[k] for k in BUCKETS},
            "vertices": geom["vertices"], "indices": geom["indices"],
            "submeshes": subs, "bbox": [[round(c, 4) for c in geom["bbox"][0]],
                                        [round(c, 4) for c in geom["bbox"][1]]],
            "origin": ([round(c, 4) for c in geom["origin"]] if geom.get("origin")
                       else [round((geom["bbox"][0][i] + geom["bbox"][1][i]) / 2, 4) for i in range(3)]),
            "stats": stats, "warnings": warnings}


_LOGIC_CACHE = {}
_LOGIC_RE = re.compile(r"(armor|spar|control|cable|wire|longeron|stringer|engine|motor|prop|fuel|tank|oil|radiator|cockpit|pilot|crew|gear|wheel|cannon|mgun|gun|bomb|rocket|missile|ammo|rack|pylon|fin|stab|rudder|elevator|aileron|flap|wing|tail|fuse|frame|body|hull|bulkhead)", re.I)


def _cat_of(name):
    """节点名 → 类别。注意：`wingcontrol_*` 实际是翼面控制板（3m×0.77×0.28 的大板），
    不是"钢索"；只有细长比 ≥11 的控制件才算 control（见 collision_geometry 里的尺寸二次判定）。"""
    low = str(name or "").lower()
    if "wingcontrol" in low:
        return "surface"
    for rx, cat in (("armor|shield", "armor"), ("spar", "spar"),
                    ("control|cable|wire|longeron|stringer", "control"),
                    ("engine|motor|compressor|propeller|prop", "engine"),
                    ("fuel|tank|oil|water|coolant|radiator", "fuel"),
                    ("cockpit|pilot|crew|seat|instrument", "cockpit"),
                    ("gear|wheel|suspension", "gear"),
                    ("cannon|mgun|gun|bomb|rocket|missile|ammo|rack|pylon", "weapon"),
                    ("fin|stab|rudder|elevator|aileron|flap|wing|tail", "surface"),
                    ("fuse|frame|beam|body|hull|bulkhead", "fuselage")):
        if re.search(rx, low):
            return cat
    return "other"


def air_visual_categories(out):
    """给视觉模型子块标 category/hex（平滑翼面/机身），用于内构模式下按类别上色。"""
    subs = (out or {}).get("submeshes") or []
    for s in subs:
        if s.get("structure"):
            continue
        nm = str(s.get("name") or s.get("part") or "")
        cat = _cat_of(nm)
        if cat in ("surface", "fuselage", "armor"):
            s["category"] = cat
            s["smooth"] = True
            s["hex"] = _CAT_HEX.get(cat, _CAT_HEX["other"])
    return out


def _find_collision(model):
    """在 content/base/res/aircrafts/*_aircraft_logic.grp 里找 <model>_collision。"""
    key = str(model or "").lower()
    if not key:
        return None
    if key in _LOGIC_CACHE:
        return _LOGIC_CACHE[key]
    hit = None
    try:
        root = W.GAME / "client/content/base/res/aircrafts"
        want = key + "_collision"
        for p in sorted(root.glob("*aircraft_logic.grp")):
            try:
                g = GRP.TankGrp(p)
            except Exception:
                continue
            if want in g.names:
                hit = (p, want)
                break
    except Exception:
        hit = None
    _LOGIC_CACHE[key] = hit
    return hit


def collision_geometry(model):
    """真实碰撞几何（游戏 X 光里那些实体形状）：返回 [ {name, category, verts(世界), indices} ]。"""
    found = _find_collision(model)
    if not found:
        return []
    p, res = found
    try:
        g = GRP.TankGrp(p)
        raw, nodes, _flags, _cnt = collision_decode.parse_data(bytes(g.resource(res)))
    except Exception:
        return []
    out = []
    for n in nodes:
        if getattr(n, "index_bytes", 0) <= 0 or not getattr(n, "vertices", None):
            continue
        try:
            wv = collision_decode.world_vertices(n)
            idx = list(n.indices or [])
        except Exception:
            continue
        if not wv or not idx:
            continue
        flat = []
        for v in wv:
            flat.extend((round(float(v[0]), 4), round(float(v[1]), 4), round(float(v[2]), 4)))
        mx = max(idx) if idx else 0
        if mx >= len(wv):
            continue
        cat = _cat_of(n.name)
        # 尺寸二次判定：控制件必须细长（最长/最薄 ≥11），否则其实是翼面板/蒙皮
        try:
            xs = wv and [v[0] for v in wv]; ys = [v[1] for v in wv]; zs = [v[2] for v in wv]
            sp = sorted([max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs)], reverse=True)
            ratio = sp[0] / max(sp[2], 1e-6)
            if cat == "control" and ratio < 11:
                cat = "surface"
            if cat == "spar" and ratio < 3:
                cat = "surface"
        except Exception:
            pass
        out.append({"name": n.name, "category": cat,
                    "verts": flat, "indices": [int(i) for i in idx],
                    "tris": len(idx) // 3})
    return out


_STRUCT_RE = re.compile(r"(spar|control|cable|longeron|stringer)", re.I)


_XRAY_CACHE = {}


def _grp_find(res_name, patterns, root_dir):
    """在 root_dir 下匹配 patterns 的 grp 里找 res_name，返回 (path, res)。"""
    try:
        for pat in patterns:
            for p in sorted(root_dir.glob(pat)):
                try:
                    g = GRP.TankGrp(p)
                except Exception:
                    continue
                if res_name in g.names:
                    return p, res_name
    except Exception:
        pass
    return None


def xray_geometry(model):
    """现代机 X 光专用平滑模型：<model>_xray（aircraft_xray.grp）+ <model>_xray_skeleton（*_aircraft_logic.grp）。"""
    key = str(model or "").lower()
    if not key:
        return []
    if key in _XRAY_CACHE:
        return _XRAY_CACHE[key]
    out = []
    try:
        res_root = W.GAME / "client/content/base/res"
        res_air = res_root / "aircrafts"
        want = key + "_xray"
        hit = (_grp_find(want, ("aircraft_xray.grp", "*aircraft_xray.grp"), res_root)
               or _grp_find(want, ("aircraft_xray.grp", "*aircraft_xray.grp"), res_air))
        if not hit:
            _XRAY_CACHE[key] = out
            return out
        p, res = hit
        g = GRP.TankGrp(p)
        dm = dynmodel.parse(bytes(g.resource(res)))
        skel = None
        # 注意：骨架在 `aircraft_logic.grp`（没有前导下划线）里；旧 pattern `*_aircraft_logic.grp`
        # 匹配不到 → 找不到骨架 → 所有内部件按模型局部坐标画（轴/位置全错）。两个都试。
        sk_hit = (_grp_find(want + "_skeleton", ("*aircraft_logic.grp",), res_air)
                  or _grp_find(want + "_skeleton", ("*aircraft_logic.grp",), res_root))
        if sk_hit:
            gs = GRP.TankGrp(sk_hit[0])
            skel = dynmodel.parse_skeleton(bytes(gs.resource(sk_hit[1])))
        lod = 1 if len(dm.get("lods") or []) > 1 else 0
        merged = dynmodel.build_mesh(dm, lod=lod, node_tm=skel)
        verts_all = merged["vertices"]
        for sm in merged.get("submeshes") or []:
            st, cnt = sm.get("start") or 0, sm.get("count") or 0
            if cnt <= 0:
                continue
            idx = merged["indices"][st:st + cnt]
            used = sorted(set(idx))
            remap = {v: i for i, v in enumerate(used)}
            flat = []
            for v in used:
                flat.extend((round(float(verts_all[v * 3]), 4),
                             round(float(verts_all[v * 3 + 1]), 4),
                             round(float(verts_all[v * 3 + 2]), 4)))
            nm = str(sm.get("name") or sm.get("base") or "")
            out.append({"name": nm, "category": _cat_of(nm),
                        "verts": flat, "indices": [remap[i] for i in idx],
                        "tris": len(idx) // 3})
    except Exception:
        out = []
    _XRAY_CACHE[key] = out
    return out


def air_structure(unit, tank_page):
    """飞机骨架（<model>_skeleton）里的结构件节点 → 3D 示意盒用的位置列表。

    飞机 X 光里"翼梁/操纵钢索"不是 dynmodel 网格，而是 GeomNodeTree 的节点
    （名字 + 4x4 变换）；引擎按节点位置程序化绘制。这里把与 unit blk
    DamageParts 部件同名的节点挑出来，带模型空间位置。
    """
    out = []
    model = ""
    try:
        model = str((tank_page or {}).get("model") or "")
        if not model:
            return out
        g = GRP.open_unit(model)
        rel = None
        for nm in g.names:
            if nm == model + "_skeleton":
                rel = nm
                break
        if not rel:
            return out
        tree = SKEL.parse(bytes(g.resource(rel)))
    except Exception:
        return out
    parts = {}
    t = None
    for cand in ("gamedata/flightmodels/%s.blk" % unit,
                 "gamedata/flightmodels/fm/%s.blk" % unit):
        try:
            ac = W.Package("aces", W.ACES)
            ac.open()
            try:
                if ac.resolve(cand):
                    t = ac.load(cand)
            finally:
                ac.close()
        except Exception:
            t = None
        if t is not None:
            break
    # 部件名 → 组 / 装甲+hp（DamageParts；结构件也有 hp，只是不提供装甲）
    pinfo = {}
    if t is not None and isinstance(W.first(t, "DamageParts"), dict):
        dmg = W.first(t, "DamageParts")
        for gk in dmg.keys():
            gn = W.first(dmg, gk)
            if not isinstance(gn, dict):
                continue
            for pk in gn.keys():
                pn = W.first(gn, pk)
                if not isinstance(pn, dict):
                    continue
                parts[str(pk)] = str(gk)
                arm = {}
                for _f, _k in (("hp", "hp"), ("thickness", "armorThickness"),
                               ("quality", "armorQuality"), ("class", "armorClass"),
                               ("max", "armorEffectiveThicknessMax")):
                    try:
                        _v = W.num_plain(W.gv(pn, _k))
                    except Exception:
                        _v = None
                    if _v is not None:
                        arm[_f] = _v
                try:
                    if str(W.gvt(pn, "armorClass") or "") == "":
                        arm.pop("class", None)
                except Exception:
                    pass
                if arm:
                    pinfo[str(pk)] = {"group": str(gk), "armor": arm}

    # fix309（只读）：把 DamageEffects 受击切断规则挂到 3D 结构件 armor（tank_page 部件已带 effects/forcedBy）
    try:
        _de_by = {p.get("name"): p for p in ((tank_page or {}).get("parts") or [])}
        for _nm, _pi in pinfo.items():
            _tp = _de_by.get(_nm)
            if _tp is not None and isinstance(_pi.get("armor"), dict):
                _pi["armor"]["effects"] = _tp.get("effects") or {}
                _pi["armor"]["forcedBy"] = _tp.get("forcedBy") or []
    except Exception:
        pass

    _fa = {}
    try:
        _ak = str((tank_page or {}).get("kind") or "air")
        if (tank_page or {}).get("parts"):
            _fa = parts_family_reverse(unit, model, _ak, tank_page)
    except Exception:
        _fa = {}

    def _match_part(nm):
        """xray/骨架名 → DamageParts 名：`engine1_xray` → `engine1_dm`；数字归一兜底；
        再不行走 family（直升机/飞机的 prop01_1/blister1/gun1/optic1_* ↔ DamageParts）。"""
        cands = [nm]
        if nm.endswith("_xray"):
            cands.append(nm[:-5] + "_dm")
            cands.append(nm[:-5])
        for c in cands:
            if c in parts:
                return c
        fp = _family_pick(nm, _fa)
        if fp is not None:
            nm2 = str(fp.get("name") or "")
            if nm2 in parts:
                return nm2
        return None
    # 类别规则（按顺序匹配；决定 3D 分色与图例）
    _CAT = (
        (r"armor|shield", "armor"),
        (r"spar", "spar"),
        (r"control|cable|wire|longeron|stringer", "control"),
        (r"engine|motor|compressor|propeller|prop", "engine"),
        (r"fuel|tank|oil|water|coolant|radiator", "fuel"),
        (r"cockpit|pilot|crew|seat|instrument", "cockpit"),
        (r"gear|wheel|suspension", "gear"),
        (r"cannon|mgun|gun|bomb|rocket|missile|ammo|rack|pylon", "weapon"),
        (r"fin|stab|rudder|elevator|aileron|flap|aileron|wing|tail", "surface"),
        (r"fuse|frame|beam|body|hull|bulkhead", "fuselage"),
    )
    _SKIP = re.compile(r"^(emtr_|flare|prop_side|fire|fx_|smoke|tracer|blister|antenna)", re.I)
    # 优先级：①现代机 <model>_xray 平滑模型 ②碰撞几何（游戏 X 光同款实体）③骨架近似
    geo = xray_geometry(model) if model else []
    if not geo:
        geo = collision_geometry(model) if model else []
    if geo:
        part_group = parts
        for it in geo:
            nm = it["name"]
            try:
                cn = W.part_cn(nm) or ""
            except Exception:
                cn = ""
            _pm = _match_part(nm)
            _pi = pinfo.get(_pm) if _pm else None
            out.append({"name": nm, "cn": cn, "group": (_pi or {}).get("group", ""),
                        "part": _pm, "armor": (_pi or {}).get("armor"),
                        "category": it["category"], "kind": "mesh",
                        "inParts": bool(_pm),
                        "verts": it["verts"], "indices": it["indices"], "tris": it["tris"]})
        if out:
            return out

    for n in tree["nodes"]:
        nm = n.get("name") or ""
        if not nm or _SKIP.search(nm):
            continue
        cat = ""
        for rx, c in _CAT:
            if re.search(rx, nm, re.I):
                cat = c
                break
        if not cat:
            cat = "other"
        p = n.get("pos") or (0.0, 0.0, 0.0)
        cn = ""
        try:
            cn = W.part_cn(nm) or ""
        except Exception:
            cn = ""
        if cat in ("spar", "control"):
            kind = "line"
        elif cat in ("armor", "fuselage", "surface", "fuel"):
            kind = "plate"
        else:
            kind = "box"
        _pm = _match_part(nm)
        _pi = pinfo.get(_pm) if _pm else None
        out.append({"name": nm, "cn": cn, "group": (_pi or {}).get("group", ""),
                    "part": _pm, "armor": (_pi or {}).get("armor"),
                    "category": cat,
                    "kind": kind, "inParts": bool(_pm), "to": None,
                    "pos": [round(float(p[0]), 4), round(float(p[1]), 4), round(float(p[2]), 4)]})
    # 每个节点连到"同类最近邻"（≤3.5m），把离散点连成梁，避免 3D 里一堆孤立方块
    import math as _m
    for i, a in enumerate(out):
        best = None
        bd = 3.5
        ax, ay, az = a["pos"]
        for j, b in enumerate(out):
            if i == j or b["category"] != a["category"]:
                continue
            dx = b["pos"][0] - ax; dy = b["pos"][1] - ay; dz = b["pos"][2] - az
            d = _m.sqrt(dx * dx + dy * dy + dz * dz)
            if 0.05 < d < bd:
                bd = d
                best = b["pos"]
        if best is not None:
            a["to"] = list(best)
    return out


_CAT_HEX = {"engine": 0x3FB950, "fuel": 0xD29922, "cockpit": 0x39C5CF, "spar": 0xC9D1D9,
            "control": 0x58A6FF, "armor": 0xF85149, "gear": 0xFF9F43, "weapon": 0xBC8CFF,
            "surface": 0xD0E04A, "fuselage": 0x8B949E, "other": 0x6E7681}
_CAT_HALF = {"spar": 0.10, "control": 0.05, "engine": 0.35, "fuel": 0.30, "cockpit": 0.35,
             "gear": 0.15, "weapon": 0.12, "armor": 0.30, "surface": 0.20, "fuselage": 0.40}
# 面（薄板）半尺寸：armor 装甲板 / fuselage 机身段 / surface 翼面 / fuel 油箱（米）
_PLATE = {"armor": (0.45, 0.35), "fuselage": (0.70, 0.55),
          "surface": (0.55, 0.40), "fuel": (0.35, 0.28)}
_BOX_FACES = ((0, 1, 2), (1, 3, 2), (4, 6, 5), (5, 6, 7),
              (0, 4, 1), (1, 4, 5), (2, 3, 6), (3, 7, 6),
              (0, 2, 4), (2, 6, 4), (1, 5, 3), (3, 5, 7))


def append_structure(out, structs):
    """把骨架结构件作为示意盒并入 3D 网格（submeshes 里带 structure=true / hex / cn）。"""
    if not structs:
        return 0
    verts = out.setdefault("vertices", [])
    idx = out.setdefault("indices", [])
    subs = out.setdefault("submeshes", [])
    added = 0
    for st in structs:
        p = st.get("pos") or (0.0, 0.0, 0.0)
        cat = st.get("category") or "other"
        h = _CAT_HALF.get(cat, 0.15)
        kind = st.get("kind") or "box"
        if kind == "mesh":
            # 真实碰撞几何（游戏 X 光同款实体网格）
            src_v = st.get("verts") or []
            src_i = st.get("indices") or []
            if not src_v or not src_i:
                continue
            base = len(verts) // 3
            verts.extend(src_v)
            start = len(idx)
            idx.extend(base + int(i) for i in src_i)
            _lay = "struct" if cat in ("spar", "control") else "inner"
            subs.append({"start": start, "count": len(idx) - start, "role": "part", "layer": _lay,
                         "layerLabel": ("机体结构件" if _lay == "struct" else "内部"),
                         "layerWhy": ("翼梁/操纵钢索等机体结构件" if _lay == "struct" else "内部模块"),
                         "name": st.get("name") or "", "part": st.get("part") or "",
                         "group": st.get("group") or "", "armor": st.get("armor"),
                         "cn": st.get("cn") or "", "hex": _CAT_HEX.get(cat, _CAT_HEX["other"]),
                         "structure": True, "partName": st.get("name") or "",
                         "inParts": bool(st.get("inParts")), "category": cat})
            added += 1
            continue
        pp = st.get("to")
        if kind == "line" and pp:
            # 骨骼链 → 画从父节点到自己的一段"梁"（轴对齐包围盒），结构件才能连成机体形状
            lo = [min(float(p[i]), float(pp[i])) for i in range(3)]
            hi = [max(float(p[i]), float(pp[i])) for i in range(3)]
            # 线：截面 0.02（翼梁/操纵索），比盒细得多
            pad = 0.02
            lo = [lo[i] - pad for i in range(3)]
            hi = [hi[i] + pad for i in range(3)]
            base = len(verts) // 3
            for dx in (lo[0], hi[0]):
                for dy in (lo[1], hi[1]):
                    for dz in (lo[2], hi[2]):
                        verts.extend((dx, dy, dz))
        elif kind == "plate":
            # 面：薄板（厚度 0.01），尺寸按类别给默认平面
            hx, hz = _PLATE.get(cat, (0.30, 0.25))
            th = 0.005
            base = len(verts) // 3
            for dx in (-hx, hx):
                for dy in (-th, th):
                    for dz in (-hz, hz):
                        verts.extend((float(p[0]) + dx, float(p[1]) + dy, float(p[2]) + dz))
        else:
            base = len(verts) // 3
            for dx in (-h, h):
                for dy in (-h, h):
                    for dz in (-h, h):
                        verts.extend((float(p[0]) + dx, float(p[1]) + dy, float(p[2]) + dz))
        start = len(idx)
        for f in _BOX_FACES:
            for v in f:
                idx.append(base + v)
        _lay = "struct" if cat in ("spar", "control") else "inner"
        subs.append({"start": start, "count": len(idx) - start, "role": "part", "layer": _lay,
                     "layerLabel": ("机体结构件" if _lay == "struct" else "内部"),
                     "layerWhy": ("翼梁/操纵钢索等机体结构件" if _lay == "struct" else "内部模块"),
                     "name": st.get("name") or "", "part": st.get("part") or "",
                     "group": st.get("group") or "", "armor": st.get("armor"),
                     "cn": st.get("cn") or "", "hex": _CAT_HEX.get(cat, _CAT_HEX["other"]),
                     "structure": True, "partName": st.get("name") or "",
                     "inParts": bool(st.get("inParts")), "category": cat})
        added += 1
    return added


def mesh_for(unit, tank_page, use_body=True, use_xray=False, origin=None):
    """对外入口。同一台车「带 / 不带 X 光」各占一份缓存，最多 CACHE_MAX 份。"""
    t0 = time.time()
    key = unit if not use_xray else unit + "|xray"
    with _cache_lock:
        hit = key in _cache
        if hit:
            _cache.move_to_end(key)
            geom, stats, warnings = _cache[key]
    if not hit:
        geom, stats, warnings = _build_payload(unit, tank_page, tank_page.get("kind"),
                                               use_body=use_body, use_xray=use_xray, origin=origin)
        with _cache_lock:
            _cache[key] = (geom, stats, warnings)
            _cache.move_to_end(key)
            while len(_cache) > CACHE_MAX:
                _cache.popitem(last=False)
    out = _decorate(geom, stats, tank_page, warnings)
    out["cached"] = hit
    out["elapsedMs"] = int((time.time() - t0) * 1000)
    out["cacheSize"] = len(_cache)
    out["xray"] = bool(use_xray)
    return out


def cache_info():
    with _cache_lock:
        return {"max": CACHE_MAX, "units": list(_cache.keys())}


def clear():
    with _cache_lock:
        _cache.clear()
    with _resp_lock:
        _resp_cache.clear()
    with _GEO_LOCK:
        _GEO_CACHE.clear()


# ------------------------------------------------------------------ 挂点俯视图
def _convex_hull(points):
    """2D 凸包（monotone chain）。points=[(x,z)...]，返回顶点序列（逆时针）。"""
    pts = sorted(set((round(x, 4), round(z, 4)) for x, z in points))
    if len(pts) <= 2:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower = []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    upper = []
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def _concave_hull(points, bins=180):
    """2D 凹包（角度分箱）：绕质心按角度分桶、每桶取最远点，连成凹多边形。
    比凸包更接近真实正投影轮廓（机翼 / 机身之间的凹陷不会被凸包填平）。"""
    pts = [(round(x, 4), round(z, 4)) for x, z in points]
    if len(pts) <= 3:
        return pts
    import math
    cx = sum(x for x, _ in pts) / len(pts)
    cy = sum(y for _, y in pts) / len(pts)
    buckets = {}
    for x, y in pts:
        ang = math.atan2(y - cy, x - cx)
        idx = int((ang + math.pi) / (2 * math.pi) * bins) % bins
        d = (x - cx) ** 2 + (y - cy) ** 2
        if idx not in buckets or d > buckets[idx][1]:
            buckets[idx] = ((x, y), d)
    return [buckets[i][0] for i in sorted(buckets.keys())]


def _silhouette_components(grid, res):
    """栅格里的 8 连通填充块 → [cells...]，按块大小降序（cells = [(X,Y), ...]）。"""
    seen = [[False] * (res + 1) for _ in range(res + 1)]
    comps = []
    for Y in range(res + 1):
        row = grid[Y]
        for X in range(res + 1):
            if not row[X] or seen[Y][X]:
                continue
            q = collections.deque([(X, Y)])
            seen[Y][X] = True
            cells = []
            while q:
                x, y = q.popleft()
                cells.append((x, y))
                for dx in (-1, 0, 1):
                    nx = x + dx
                    if nx < 0 or nx > res:
                        continue
                    for dy in (-1, 0, 1):
                        if dx == 0 and dy == 0:
                            continue
                        ny = y + dy
                        if 0 <= ny <= res and grid[ny][nx] and not seen[ny][nx]:
                            seen[ny][nx] = True
                            q.append((nx, ny))
            comps.append(cells)
    comps.sort(key=len, reverse=True)
    return comps


def _grid_close(grid, res):
    """1 格闭运算（先膨胀后腐蚀）：桥接栅格化留下的 ≤2 格细缝，整体外形基本不变。"""
    def dilate(g):
        out = [[False] * (res + 1) for _ in range(res + 1)]
        for Y in range(res + 1):
            row = g[Y]
            for X in range(res + 1):
                if not row[X]:
                    continue
                for dx in (-1, 0, 1):
                    nx = X + dx
                    if nx < 0 or nx > res:
                        continue
                    for dy in (-1, 0, 1):
                        ny = Y + dy
                        if 0 <= ny <= res:
                            out[ny][nx] = True
        return out

    def erode(g):
        out = [[False] * (res + 1) for _ in range(res + 1)]
        for Y in range(1, res):
            row = g[Y]
            for X in range(1, res):
                if not row[X]:
                    continue
                ok = True
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        if dx == 0 and dy == 0:
                            continue
                        if not g[Y + dy][X + dx]:
                            ok = False
                            break
                    if not ok:
                        break
                if ok:
                    out[Y][X] = True
        return out

    return erode(dilate(grid))


def _project_silhouette(verts, indices, axis, res=320, max_tris=None):
    """真正的正投影轮廓：网格三角形栅格化到平面，再用 Moore 邻域追踪外边界。

    栅格化保留真实投影形状（含凹陷），Moore 追踪按邻接顺序输出边界链（不炸毛）。
    axis='top'   → XZ 平面（顶面俯视，投影方向 Y）：返回 [[z,x]...]，横=翼展、纵=机长
    axis='front' → YZ 平面（正面：从机头向机尾看，投影方向 X）：返回 [[z,y]...]
    axis='side'  → XY 平面（右视图：x=机头方向, y=向上，投影方向 Z）：返回 [[x,y]...]
    返回 [[x,y]...] 轮廓顶点（米）。

    —— 2026-12-06 根治「俯视图退化」（Su-27 顶视 7 点 / Su-30SM2 侧视 3 点）：
      1) 以前默认按 max_tris=20000 抽样三角形（Su-27 16.5 万面 → 每 8 个只画 1 个），
         大模型的栅格出现成片空洞，轮廓碎成十几块；Moore 追踪从「最上一行最左的填充格」
         起步，经常踩到 3~7 像素的碎片 → 返回 3~7 个点的退化轮廓，前端只能显示挂点。
         现在默认**逐三角形全画**（实测 320 分辨率、22 万面单视图约 0.5s）。
      2) 追踪前先找 **最大连通块**，只追它（碎块/挂件不再抢起始点）；
         若还剩多块且最大块不足 90%，做一次 1 格闭运算把细缝桥接后再追。
      3) 分辨率 160 → 320：轮廓点更多、拐角更顺（前端还有一层平滑兜底）。
    """
    n = len(verts) // 3
    if n == 0 or not indices:
        return []
    if axis == "top":
        # 俯视：横轴 = z（左右/翼展），纵轴 = x（前后/机长）。
        # 实测 WT 世界坐标：**x = 前后（+x 朝机头）、z = 左右、y = 上下**；
        # 之前按 px=x / py=z 画，整机躺倒 90°（用户反馈「上下颠倒」）。
        # 返回 [[z, x]...]，前端直接用 (z, x) 两个分量，不用再换。
        px = [verts[i * 3 + 2] for i in range(n)]
        py = [verts[i * 3] for i in range(n)]
    elif axis == "side":
        # 右视图：XY 平面（x=机头方向, y=向上），投影方向 Z
        px = [verts[i * 3] for i in range(n)]
        py = [verts[i * 3 + 1] for i in range(n)]
    else:  # front (YZ)
        px = [verts[i * 3 + 2] for i in range(n)]
        py = [verts[i * 3 + 1] for i in range(n)]
    minx, maxx = min(px), max(px)
    miny, maxy = min(py), max(py)
    if maxx - minx < 1e-6 or maxy - miny < 1e-6:
        return []
    sx = res / (maxx - minx)
    sy = res / (maxy - miny)
    grid = [[False] * (res + 1) for _ in range(res + 1)]

    def fill_tri(ax, ay, bx, by, cx, cy):
        # 扫描线填充三角形（正确覆盖细长三角形，如机翼薄片）
        if ay > by:
            ax, bx, ay, by = bx, ax, by, ay
        if ay > cy:
            ax, cx, ay, cy = cx, ax, cy, ay
        if by > cy:
            bx, cx, by, cy = cx, bx, cy, by
        y0, y2 = max(0, int(ay)), min(res, int(cy))
        if y2 < y0:
            return
        for Y in range(y0, y2 + 1):
            yy = Y + 0.5
            xs = []
            for (x1, y1e, x2, y2e) in ((ax, ay, bx, by), (bx, by, cx, cy), (cx, cy, ax, ay)):
                if y1e == y2e:
                    continue
                t = (yy - y1e) / (y2e - y1e)
                if 0 <= t <= 1:
                    xs.append(x1 + (x2 - x1) * t)
            if len(xs) >= 2:
                xl = max(0, int(min(xs)))
                xr = min(res, int(max(xs)))
                row = grid[Y]
                for X in range(xl, xr + 1):
                    row[X] = True

    ntris = len(indices) // 3
    step = 1
    if max_tris and ntris > max_tris:
        step = max(1, ntris // max_tris)
    for ti in range(0, ntris, step):
        i = ti * 3
        a, b, c = indices[i], indices[i + 1], indices[i + 2]
        fill_tri((px[a] - minx) * sx, (py[a] - miny) * sy,
                 (px[b] - minx) * sx, (py[b] - miny) * sy,
                 (px[c] - minx) * sx, (py[c] - miny) * sy)

    # ---- 追踪前的连通块处理：只追最大的那块 ----
    comps = _silhouette_components(grid, res)
    if not comps:
        return []
    total = sum(len(c) for c in comps)
    if len(comps) > 1 and len(comps[0]) < total * 0.9:
        grid = _grid_close(grid, res)
        comps = _silhouette_components(grid, res)
        if not comps:
            return []
    cells = comps[0]
    start = min(cells, key=lambda c: (c[1], c[0]))   # 该块里最上一行最左

    # Moore 邻域追踪外边界（8 方向，顺时针，Y 向下）
    dirs = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]

    def filled(X, Y):
        return 0 <= X <= res and 0 <= Y <= res and grid[Y][X]

    boundary = [start]
    c = start
    b = (start[0] - 1, start[1])
    for _ in range((res + 1) * (res + 1) * 4):
        db = 0
        for k, d in enumerate(dirs):
            if (b[0] - c[0], b[1] - c[1]) == d:
                db = k
                break
        nxt = None
        for m in range(1, 9):
            d = dirs[(db + m) % 8]
            nx, ny = c[0] + d[0], c[1] + d[1]
            if filled(nx, ny):
                nxt = (nx, ny)
                pd = dirs[(db + m - 1) % 8]
                b = (c[0] + pd[0], c[1] + pd[1])
                break
        if nxt is None:
            break
        if nxt == start:
            break
        boundary.append(nxt)
        c = nxt
    if len(boundary) < 3:
        return []
    pts = [(minx + X / sx, miny + Y / sy) for X, Y in boundary]
    # 平滑（滑动平均，减轻栅格阶梯毛刺）
    m = len(pts)
    if m > 12:
        # 320 分辨率下栅格阶梯已经细到 ~0.07m，再做 5 点滑动平均会把细节磨平，
        # 所以高分辨率只做 3 点平均（前端还有一层 Chaikin 平滑兜底）。
        k = 1 if res >= 240 else 2
        sm = []
        for i in range(m):
            sxx = syy = 0.0
            for j in range(-k, k + 1):
                x, y = pts[(i + j) % m]
                sxx += x
                syy += y
            sm.append((sxx / (2 * k + 1), syy / (2 * k + 1)))
        pts = sm
    return _simplify(pts, 0.01)


def _simplify(points, eps):
    """Douglas-Peucker 折线简化（闭合多边形，保留外形、去锯齿）。"""
    if len(points) <= 4:
        return points
    ax, ay = points[0]
    bx, by = points[-1]
    dmax = -1.0
    idx = 0
    for i in range(1, len(points) - 1):
        x, y = points[i]
        d = abs((bx - ax) * (ay - y) - (ax - x) * (by - ay))
        d /= ((bx - ax) ** 2 + (by - ay) ** 2) ** 0.5
        if d > dmax:
            dmax = d
            idx = i
    if dmax > eps:
        left = _simplify(points[:idx + 1], eps)
        right = _simplify(points[idx:], eps)
        return left[:-1] + right
    return [points[0], points[-1]]


# 尾焰/燃烧特效节点（投影轮廓时必须剔掉）：
#   jet_flame / jet_flame1..3  喷气尾焰（实测 F-16A 的 jet_flame 有 1332 个三角面，
#                              混进投影会让机身轮廓多出火焰形状）
#   fire1_1..fire1_12 / fire2_*  燃烧特效
# ⚠️ flare1/2/3 是「热焰弹发射器」挂点节点，**不能**被这条规则误伤——所以只认
#   jet_flame<数字> 和 fire<数字>_<数字>，不做 fire|flame 的模糊匹配。
_FX_NODE_RE = re.compile(r"^(jet_flame\d*|fire\d+_\d+)$", re.I)

# 俯视/侧视/正视轮廓的缓存：320 分辨率 + 逐三角形栅格化，单机首次 ~2~4s（大头是网格解码），
# 同样一台飞机反复打开武器挂载页不该每次都重算；安装/回滚后 server 会调 MESH.clear() 统一失效。
_GEO_CACHE = collections.OrderedDict()
_GEO_LOCK = threading.RLock()
GEO_CACHE_MAX = 8


def air_hardpoint_geo(unit, model):
    """飞机正投影轮廓（顶面 + 正面）+ 骨架节点世界坐标（给「挂点标记」用）。

    返回 {outline: [[z,x]...] 顶面轮廓(米), front: [[z,y]...] 正面轮廓(米),
          side: [[x,y]...] 侧视轮廓(米), nodes: {节点名: [x,y,z]}}。
    轮廓来自网格三角形栅格化后的边界（真正的正投影，非点云包络）。
    只读、不改游戏；骨架里 named 节点（bomb*/rocket*/aim_*/agm_*/mer_*/cannon*_dm…）
    才有真实坐标，pylon_* 空锚点多为原点（前端按需要过滤）。
    """
    _ckey = (str(unit or "").lower(), str(model or "").lower())
    with _GEO_LOCK:
        _hit = _GEO_CACHE.get(_ckey)
        if _hit is not None:
            _GEO_CACHE.move_to_end(_ckey)
            return dict(_hit)
    g = grp.open_unit(unit, model)
    skel, _ = _node_transforms(g, model, "")
    if not skel:
        skel, _ = _node_transforms(g, model, "_dmg")
    nodes = {}
    for name, wtm in skel.items():
        nodes[name] = [round(wtm[12], 4), round(wtm[13], 4), round(wtm[14], 4)]
    outline = []
    outline_front = []
    outline_side = []
    # 尾焰/燃烧特效节点：投影轮廓时剔掉（否则机身轮廓会带上火焰形状）。
    # 用骨架节点名收集，因为 build_mesh 的 skip_bases 比的是 classify_node 的 base（小写）。
    fx_bases = {str(n).lower() for n in (skel or {}).keys() if _FX_NODE_RE.match(str(n))}
    try:
        body_name = g.dynamic_model(model=model, prefer="")
        if body_name:
            bm = dynmodel.parse(g.resource(body_name))
            bskel, _ = _node_transforms(g, model, "")
            lod = min(1, len(bm["lods"]) - 1)
            mesh = dynmodel.build_mesh(bm, lod, node_tm=bskel or skel,
                                       skip_bases=fx_bases or None)
            verts = mesh["vertices"]
            inds = mesh["indices"]
            # 真正的正投影轮廓（栅格化网格 → 提取边界）：顶面 XZ / 正面 YZ / 侧视 XY
            outline = _project_silhouette(verts, inds, "top")
            outline_front = _project_silhouette(verts, inds, "front")
            outline_side = _project_silhouette(verts, inds, "side")
    except Exception:
        outline = []
        outline_front = []
        outline_side = []
    _result = {"outline": outline, "front": outline_front,
               "side": outline_side, "nodes": nodes}
    with _GEO_LOCK:
        _GEO_CACHE[_ckey] = _result
        _GEO_CACHE.move_to_end(_ckey)
        while len(_GEO_CACHE) > GEO_CACHE_MAX:
            _GEO_CACHE.popitem(last=False)
    return dict(_result)
