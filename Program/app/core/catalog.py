# -*- coding: utf-8 -*-
"""app/core/catalog.py —— 目录 / 科技树 / wpcost / BR（catalog 与跨国清单）。

由 tools 从 app/core.py 机械拆分（R3a），函数体逐字符未改；
不要手改本文件的 import 关系（见 app/core/__init__.py 的 re-export 顺序）。
"""
import sys, os, re, json, time, threading, traceback, subprocess, gzip, shutil, hashlib, copy, struct, math
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, unquote, parse_qs
from pathlib import Path
from .paths import (PROGRAM_DIR, W)
from .text import (_fmt)
from .units import (EXP_CLASS_CN, _load_catalog)

FIELD_DOCS = {
    "horsePowers":  "发动机马力（原始值）。游戏里显示的功率 = horsePowers × 0.885（aces.exe 硬编码系数），前端已按此换算",
    "maxRPM":       "发动机最高转速。与马力配合影响功率曲线与极速",
    "speedYaw":     "炮塔/方向机转速（度/秒，基础值）。游戏内还要乘乘员技能与改装件",
    "speedPitch":   "火炮高低机转速（度/秒，基础值）",
    "thickness":    "标称装甲厚度（毫米）。实测只影响 X 光\"厚度\"显示行，不参与穿深计算",
    "quality":      "装甲质量系数（armorQuality）。乘在厚度上，真正影响抗穿；实测填 20 后首上\"无法击穿\"",
    "max":          "有效厚度上限（armorEffectiveThicknessMax）。超过此值的部分被截断",
    "class":        "装甲材质类别（如 CHA_tank 铸造匀质 / RHA_tank 轧制 / tank_structural_steel 结构钢）",
}


# 飞机字段说明（/api/air 页）。飞机的“装甲”是材质类（armorclasses.blk 全局库），
# 与坦克“每个部件自带 armorThickness/armorQuality”的结构不同。
AIR_DOCS = {
    "hp":              "部件结构生命值（DamageParts 部件节点上的 hp）。打空该部件就损坏/脱离",
    "genericDamageMult":"该部件受到的通用伤害倍率（0.3=只吃 30%，舵面/蒙皮常见；1.6=发动机更脆）",
    "fireProtectionHp":"防火生命值（飞行员座椅等有）。打空后失去防火保护",
    "armorThickness":  "材质物理厚度（毫米，armorclasses.blk 全局材质库）。改一处影响所有用该材质的飞机",
    "armorThrough":    "材质等效抗穿厚度（毫米）。这是真正决定“能不能打穿”的值（等效厚度）",
    "armorQuality":    "抗穿质量系数，乘在等效厚度上（玻璃 0.2 / 铝合金 0.42~0.5 / 钢 1.0 左右）",
    "genericArmorQuality":"对普通弹药的抗穿系数（引擎/油箱等内部件常写）",
    "shatterArmorQuality":"对破片的抗穿系数",
    "explosionArmorQuality":"对爆炸的抗穿系数",
    "ricochetAngle":   "跳弹判定角（度）",
    "restrainDamage":  "损伤衰减系数（0=装甲不衰减，1=完全吸收）",
    "AileronEffectiveSpeed":"副翼效率速度（km/h，越大舵效越好）",
    "RudderEffectiveSpeed":"方向舵效率速度（km/h）",
    "ElevatorsEffectiveSpeed":"升降舵效率速度（km/h）",
    "AileronPowerLoss": "副翼高速舵效损失系数",
    "AileronSens":      "副翼操纵灵敏度",
    "RudderSens":       "方向舵操纵灵敏度",
    "ElevatorSens":     "升降舵操纵灵敏度",
    "AileronAngles":    "副翼偏转限位 [上,下]（度）",
    "ElevatorAngles":   "升降舵偏转限位 [上,下]（度）",
    "RudderAngles":     "方向舵偏转限位 [左,右]（度）",
    "StabWidth":        "水平安定面翼展（米）",
    "FinHeight":        "垂直安定面/垂尾高度（米）",
    "Stabilizer":       "水平安定面面积（m²，Areas 块）",
    "Keel":             "垂尾/龙骨面积（m²，Areas 块）",
    "Rudder":           "方向舵面积（m²，Areas 块）",
    "Elevator":         "升降舵面积（m²，Areas 块）",
    "Aileron":          "副翼面积（m²，Areas 块）",
    "OswaldsEfficiencyNumber":"奥斯瓦尔德效率因子（翼面升阻效率，安定面/垂尾各自也有）",
    "lineClCoeff":      "升力线斜率系数",
    "Cl0":              "零迎角升力系数",
    "CdMin":            "最小阻力系数",
    "StabFlowInertia":  "水平安定面流动惯性（阻尼）",
    "VertStabFlowInertia":"垂直安定面流动惯性（阻尼）",
    "DownwashCoeff":    "下洗系数",
    "ClToCmCoeff":      "升力→俯仰力矩系数",
    # ---- 新格式气动（Aerodynamics/WingPlane 方言，1144 架：A-10 全系 / I-16 / Bf-110 / 多数喷气与直升机）
    "Span":             "翼展 / 舵面展长（米）。在 WingPlane 里就是主翼展，HorStabPlane 是平尾展长，VerStabPlane 是垂尾展长",
    "SweptAngle":       "机翼后掠角（度）。正值后掠、负值前掠；越大高速越稳、低速升力越差",
    "TaperRatio":       "梢根比（翼尖弦长 / 翼根弦长）。1=矩形翼，越小越接近三角翼",
    "Angle":            "气动面安装角（度）。WingPlane=机翼安装角，HorStabPlane=平尾安装角（影响配平）",
    "VAngle":           "上反角（度）。左/右翼上翘角度，影响横滚稳定性",
    "SpinCdloss":       "尾旋时阻力增量",
    "SpinClloss":       "尾旋时升力损失",
    "DownwashType":     "下洗模型类型（整数，0=无下洗 / 1=线性 / 2=标准）",
    "Arm":              "焦点/力臂坐标 [x, y, z]（米，机体系）。这是气动中心的受力位置，改错会明显改变俯仰/偏航平衡",
    "SineAosMultiplier":"侧滑角正弦修正系数",
    "VFocusMultiplier": "垂向焦点修正系数",
    "AoaShift":         "迎角偏移（度）",
    "FlowInertia":      "流动惯性（阻尼系数）：越大越「钝」，动态响应越慢",
    "ClockWiseAOA":     "迎角方向取反（布尔）。平尾专用，一般别动",
    "SlipStreamDistance":"螺旋桨滑流对垂尾的作用距离（米）",
    "LeftIn":           "左翼内段面积（m²）。机翼面积按 6 段给出，改动影响升力与失速",
    "LeftMid":          "左翼中段面积（m²）",
    "LeftOut":          "左翼外段面积（m²）",
    "RightIn":          "右翼内段面积（m²）",
    "RightMid":         "右翼中段面积（m²）",
    "RightOut":         "右翼外段面积（m²）",
    "Main":             "主气动面面积（m²）",
    "Sensitivity":      "操纵面灵敏度（Ailerons/Elevator/Rudder 各自的舵效系数）",
    "ArcadeSensitivityMultiplier":"街机模式灵敏度倍率",
    "SensitivityWingAoa":"机翼迎角对操纵效率的影响系数",
    "AnglesRoll":       "操纵面横滚偏转限位 [上, 下]（度）",
    "AnglesPitch":      "操纵面俯仰偏转限位 [上, 下]（度）",
    "AnglesYaw":        "操纵面偏航偏转限位 [左, 右]（度）",
}


# ================================================================ 电子模块（实测清单）
# 实测扫描 char/config/wpcost.blk 全部 3472 台载具的 modifications（去重 3501 键）+ 对照
# config/modifications.blk（3924 键）得到。结论（诚实边界）：
#   * 没有独立的「弹道计算机」改装件：ballistic / fire_control / computer / targeting / fcs
#     在 wpcost 与 modifications.blk 里全部 0 命中；
#   * 没有独立的「热成像」改装件：thermal / flir / imaging / ir_sight 全部 0 命中——
#     热成像观瞄在 WT 里由 night_vision_system 承担（其 image=thermal_sight.avif），
#     另有 night_vision_system_upgrade_nv_to_thermal（夜视升级为热成像）；
#   * 所有电子设备条目都没有 generation / gen 字段 → 不做分代下拉，只做开关；
#   * 雷达告警 RWR（Radar_warning_receiver_system）在 modifications.blk 有定义、但 wpcost
#     里 0 台载具装配，勾选时用「深拷贝真实条目 + 经济清零」的模板加进 wpcost。
# 每个键都存在于 config/modifications.blk（游戏靠它认效果）；wpcost 里只是「该车能不能装 + 经济字段」。
ELECTRONICS = [
    # (分类, 键名, 显示名, tooltip, 适用载具 kind 集合)
    ("激光测距仪", "modern_tank_laser_rangefinder", "现代激光测距仪",
     "激光测距：自动测距并解算弹道（isLaser，含 distanceError 误差曲线）", {"tank"}),
    ("激光测距仪", "tank_rangefinder", "坦克测距仪",
     "早期光学测距仪：手动测距", {"tank"}),
    ("激光测距仪", "modern_tank_stereo_rangefinder", "现代立体测距仪",
     "双目立体光学测距（非激光）", {"tank"}),
    ("激光测距仪", "laser_rangefinder_lws", "激光测距+激光告警",
     "激光测距 + 激光告警接收（LWS，含 it_ralm-101 传感器）", {"tank"}),
    ("激光测距仪", "laser_rangefinder_lws_sep", "激光测距+激光告警 SEP",
     "M1A2 SEP 型：激光测距 + 激光告警", {"tank"}),
    ("激光测距仪", "laser_rangefinder_ircm_lws_t_90a", "激光测距+IRCM+激光告警",
     "T-90A 型：激光测距 + 红外对抗（IRCM）+ 激光告警", {"tank"}),
    ("激光测距仪", "ship_rangefinder", "舰船测距仪",
     "舰炮光学测距（海军）", {"ship"}),
    ("夜视/热成像", "night_vision_system", "夜视系统（热成像观瞄）",
     "夜视观瞄，游戏里图像就是热成像 sight（thermal_sight.avif）", {"tank"}),
    ("夜视/热成像", "heli_night_vision_system", "直升机夜视系统",
     "直升机夜视/热成像观瞄", {"helicopter"}),
    ("夜视/热成像", "night_vision_system_panther_2", "夜视系统（黑豹II）",
     "黑豹 II 专属夜视设备", {"tank"}),
    ("夜视/热成像", "night_vision_system_upgrade_nv_to_thermal", "夜视升级为热成像",
     "把已有夜视升级为热成像（T-80 系）", {"tank"}),
    ("观瞄改进", "improved_optics", "改进观瞄",
     "观瞄放大倍率提升（improvedOpticsMult=1.3）", {"tank"}),
    ("雷达/告警", "Radar_warning_receiver_system", "雷达告警接收机 RWR",
     "雷达告警接收机（对空；modClass=weapon / group=warning_receiver_system）", {"air"}),
]


ELECTRONICS_NOTE = (
    "实测边界：wpcost/modifications 里没有独立的「弹道计算机」「热成像」改装件——"
    "热成像观瞄由「夜视系统」承担（其图片就是 thermal_sight.avif）；"
    "所有电子设备条目都没有 generation/gen 字段，故不提供分代下拉，只提供勾选开关。"
)


_ELEC_KEYS = {e[1] for e in ELECTRONICS}


# 「设备块注入」的 key → 需要同步解锁的 wpcost 改装件键。
# 关键：坦克 blk 的 modifications 块只是「效果定义」，游戏里改装件是否可用由 wpcost 决定；
# 只注入 blk 块而不解锁 wpcost → 游戏里根本没有这个改装件（这是之前激光测距仪「注入不生效」的根因）。
# 旧版工具在给"别的车"加电子设备时，会把母体车的专用改装件 id 直接抄过去
# （典型：虎王被写了 T-90A 的 laser_rangefinder_ircm_lws_t_90a）→ 游戏里能看到、
# 点"安装"也能成功，但载具 blk 里真实块是 modern_tank_laser_rangefinder，装了不生效。
# 同步账本时把这类"母体专用 id"迁移成真实 id。
_LEGACY_MOD_ALIASES = {
    "laser_rangefinder_ircm_lws_t_90a": "modern_tank_laser_rangefinder",
}


_DEVICE_WPCOST_KEY = {
    "laser_rangefinder": "modern_tank_laser_rangefinder",
    "thermal": "night_vision_system",
    "night_vision": "night_vision_system",
    "fire_control": "modern_tank_laser_rangefinder",
    "auto_track": "modern_tank_laser_rangefinder",
}


CROSS_MANIFEST = PROGRAM_DIR / "_cross_nation.json"


COUNTRY_MANIFEST = PROGRAM_DIR / "_change_country.json"


CATALOG_FILE = "data/unit-catalog.json"


_CATALOG_ORIG = None


def _invalidate_catalog_cache():
    """catalog 文件被改过 → 丢掉内存缓存（含 core.units._load_catalog 的那份）。

    fix301：`_CATALOG` 在 core.units（_load_catalog 的缓存）与 core.catalog 里各有一个全局；
    旧实现只清本模块的 `_CATALOG`，`core.units._CATALOG` 仍是旧值 → 装机后
    `_reopen_after_install()` → `boot()` → `_index_units()` 读旧 catalog，
    `/api/units` 的 BR 会回退到改前值，直到重启工具。这里两份一起清。
    """
    global _CATALOG, _CATALOG_ORIG
    _CATALOG = None
    _CATALOG_ORIG = None
    try:
        # fix347：不再 `from . import units`（会形成 app.core.catalog -> app.core 的包级边与环）。
        # units 已在模块顶层 `from .units import ...` 加载；用 sys.modules 取模块对象清缓存。
        import sys as _sys
        _um = _sys.modules.get((__package__ or "app.core") + ".units")
        if _um is not None:
            _um._CATALOG = None
    except Exception:
        pass


def _catalog_invalidate():
    """catalog 文件被直接改过 → 丢掉内存缓存（下次 _load_catalog 重读）。"""
    _invalidate_catalog_cache()


def _catalog_original():
    """{小写: catalog 原始键}。catalog 里有 109 个键带大写（uk_challenger_II_…），
    而 mod_loader 的 base 是按原样查表的，所以写 vehicles.json 时必须用原始键。"""
    global _CATALOG_ORIG
    if _CATALOG_ORIG is None:
        try:
            uc = json.loads((W.GAME / CATALOG_FILE).read_text(encoding="utf-8-sig"))
            _CATALOG_ORIG = {str(k).lower(): str(k) for k in (uc.get("units") or {})}
        except Exception:
            _CATALOG_ORIG = {}
    return _CATALOG_ORIG


def _historical_mod_br(unit, field="units"):
    """特殊模式（Mod/historical_br）里该车的 BR；没有该模组/该车 → None。

    field: "units" = 真实历史表, "yearlyUnits" = 真实年份表。
    只读，给权重页标注用；普通 BR 仍然以 unit-catalog/wpcost 为准。"""
    try:
        p = W.GAME / "Mod" / "historical_br" / "battle-ratings.json"
        v = json.loads(p.read_text(encoding="utf-8-sig"))
        units = v.get(field) or {}
        key = str(unit)
        if key in units:
            return units[key]
        low = key.lower()
        for k, x in units.items():
            if str(k).lower() == low:
                return x
    except Exception:
        pass
    return None


def _yearly_mod_br(unit):
    """真实年份（Mod/historical_br → yearlyUnits）里该车的 BR。"""
    return _historical_mod_br(unit, "yearlyUnits")


def _catalog_br(unit):
    """unit-catalog.json 里该 unit 的分房权重字段。

    返回 {found, rank, battleRating, battleRatings{arcade,realistic,simulator},
          battleRatingsByMode}；不在 catalog 里时 found=False。
    """
    u = _load_catalog().get(str(unit).lower())
    if not isinstance(u, dict):
        return {"found": False}
    br = u.get("battleRatings")
    if not isinstance(br, dict):
        br = {}
    brm = u.get("battleRatingsByMode")
    if not isinstance(brm, dict):
        brm = {}
    return {
        "found": True,
        "rank": u.get("rank"),
        "battleRating": u.get("battleRating"),
        "battleRatings": {
            "arcade": br.get("arcade"),
            "realistic": br.get("realistic"),
            "simulator": br.get("simulator"),
        },
        "battleRatingsByMode": brm,
        "historicalBattleRating": _historical_mod_br(unit),
        "yearlyBattleRating": _yearly_mod_br(unit),
    }


BRM_MODES = ("army", "fleet")            # battleRatingsByMode 的合法模式（陆战 / 海战）


BRM_SUBS = ("arcade", "realistic", "simulator")


BRM_MIN, BRM_MAX = 1.0, 100.0            # BR 范围（上限按用户要求放宽到 100；>20 属整活，慎用，避免把分房改崩）


# BR 字段 → char.vromfs.bin 里 config/wpcost.blk 的 economicRank* 字段
# （tools/build_unit_catalog.py 的反向映射；全库 11055 组实测核对 0 不一致）
# 载具卡片 / 科技树显示读的是这份，不写就会出现「右上角分房是新值、卡片还是旧值」。
BR_WPC_FIELDS = {
    "arcade": "economicRankArcade",           # battleRating 与 battleRatings.arcade 联动的那个
    "realistic": "economicRankHistorical",
    "simulator": "economicRankSimulation",
    "army.arcade": "economicRankTankArcade",
    "army.realistic": "economicRankTankHistorical",
    "army.simulator": "economicRankTankSimulation",
    "fleet.arcade": "economicRankShipArcade",
    "fleet.realistic": "economicRankShipHistorical",
    "fleet.simulator": "economicRankShipSimulation",
}


def _br_to_economic_rank(br):
    """BR → economicRank（0..120）。

    换算方向是 economicRank/3+1 再 round(…,1)，所以**不能**用 (BR-1)*3 反算
    （10.7 → 29.1 落在 29/30 边界上会算歪）。这里在 0..120 里整段反查，
    取使 round(r/3+1, 1) 最接近目标 BR 的那个整数（等距取小）。

    可表示的 BR 是 {1.0, 1.3, 1.7, 2.0, 2.3, …}（每 rank 0.333 一挡，不是每个 0.1 都有解）。
    游戏里真实存在的 BR 全部来自某个 rank：实测 rank 0~120 往返 100% 一致、
    catalog 里 43 个不同 BR 值也 100% 精确往返。用户手填的不在序列里的值
    （如 8.15）会落到最接近的可表示值，卡片按那个值显示。
    """
    v = float(br)
    if math.isnan(v) or math.isinf(v):
        raise ValueError("BR 不是有效数值：%r" % (br,))
    best_r, best_d = 0, None
    for r in range(0, 121):
        d = abs(round(r / 3 + 1, 1) - v)
        if best_d is None or d < best_d - 1e-12:
            best_r, best_d = r, d
    return best_r


def _wpcost_unit_node(tree, unit, key_hint=None):
    """在 wpcost 树里**大小写不敏感**地找 unit 节点，返回 (节点, 实际键)。

    必须这么找：`W.first()` 是精确匹配，而 wpcost 里有 `ussr_t_34E` /
    `uk_challenger_II_…` 这种大小写混合的键，直接用 unit id 查会 miss。
    """
    node, key = None, None
    if key_hint:
        n = W.first(tree, key_hint)
        if isinstance(n, dict):
            node, key = n, str(key_hint)
    if not isinstance(node, dict):
        low = str(unit).lower()
        for k in (tree.keys() if isinstance(tree, dict) else []):
            if str(k).lower() == low:
                v = tree[k]
                node = v[0] if isinstance(v, (list, tuple)) and v else v
                key = str(k)
                break
    return node, key


def _write_wpcost_br(char, unit, br_updates, key_hint=None):
    """把 BR 写进 char.vromfs.bin → config/wpcost.blk 的 economicRank*
    （载具卡片 / 科技树显示用的是这份数据）。

    * br_updates = {catalog 字段: 目标 BR}，例如 {"arcade": 11.7, "army.realistic": 10.7}
    * 只写**真正改过**、且 wpcost 里**已存在**的字段；不新建叶子
      （坦克没有 economicRankTankArcade，凭空新建可能让游戏换一套分房规则）
    * wpcost 里找不到该 unit（大小写不敏感查找）→ 不抛错，返回 note：
      「只写了 catalog，卡片未同步」——catalog 已落盘，不能因此把整条改动判失败
    """
    try:
        wc = char.load(W.WPC)
    except Exception as e:
        return {"ok": False, "note": "读取 wpcost 失败，只写了 catalog（卡片显示未同步）：%s" % e}
    node, key = _wpcost_unit_node(wc, unit, key_hint)
    if not isinstance(node, dict):
        return {"ok": False,
                "note": "wpcost 里没有该载具，只写了 catalog（卡片/科技树显示未同步）"}
    wrote, skipped, pairs = [], [], []
    for cat_field, br in (br_updates or {}).items():
        wf = BR_WPC_FIELDS.get(str(cat_field))
        if wf is None:
            skipped.append(str(cat_field))
            continue
        if W.gv(node, wf) is None:
            skipped.append(wf)                 # 该载具没有这个模式字段 → 跳过，不新建
            continue
        pairs.append((wf, _br_to_economic_rank(br)))
    # 先算完再改：反算抛错（NaN 等）时一个字段都没动，不会留下「改了一半还没登记」的树
    for wf, rank in pairs:
        W.set_int(node, wf, rank)
        wrote.append("%s=%s→BR %s" % (wf, rank, _fmt(round(rank / 3 + 1, 1))))
    if wrote:
        char.put(W.WPC, wc)
    out = {"ok": bool(wrote), "unitKey": key, "wrote": wrote}
    if skipped:
        out["skipped"] = skipped
        out["note"] = "wpcost 里没有这些字段，已跳过（不新建）：%s" % " / ".join(skipped)
    return out


def _write_catalog_br(unit, fields):
    """直接改 data/unit-catalog.json 里该 unit 的 BR 字段（明文 JSON，不走 vromfs）。

    * 改前备份到 work/_before-br-<时间戳>/unit-catalog.json
    * 写 rank / battleRating / battleRatings{arcade,realistic,simulator}
      —— battleRating 与 battleRatings.arcade 在游戏里是同一个 BR（全库 0 例外相等），
      写任一个都会把另一个联动成同值（各自被「分房」和「卡片显示」两处读取）
    * 另写 battleRatingsByMode.<mode>.<sub>：fields["bym"] = {模式: {子模式: 值}}，
      例如 {"army": {"realistic": 11.7}}（陆历 = army.realistic、陆战全真 = army.simulator、
      海战 = fleet.arcade / fleet.realistic）。这些是**独立字段**，只写传进来的那一项，
      **不再**被顶层 battleRatings 同步/覆盖（旧版就是这里把陆历权重强制改回和空战一致）。
    * 只写用户填了的字段（None / 空串 = 这一项不修改）
    * 保存时 UTF-8 写回（保持 2 空格缩进 + 原换行符，原子替换），不碰其它字段
    * 返回里带 brUpdates = {catalog 字段: 实际写入的 BR}，供 _kind_br 反算写 wpcost
    """
    global _CATALOG
    path = W.GAME / CATALOG_FILE
    raw_bytes = path.read_bytes()
    raw = raw_bytes.decode("utf-8-sig")          # bytes.decode 不做换行转换，\r\n 原样保留
    newline = "\r\n" if "\r\n" in raw else "\n"
    data = json.loads(raw)
    units = data.get("units")
    if not isinstance(units, dict):
        raise KeyError("unit-catalog.json 里没有 units 字段")
    target = next((k for k in units.keys() if str(k).lower() == str(unit).lower()), None)
    if target is None:
        raise KeyError(f"unit-catalog.json 里没有载具 {unit}")
    u = units[target]
    if not isinstance(u, dict):
        raise KeyError(f"{target} 不是有效载具条目")

    before = {
        "rank": u.get("rank"),
        "battleRating": u.get("battleRating"),
        "battleRatings": dict(u.get("battleRatings") or {}),
        "battleRatingsByMode": copy.deepcopy(u.get("battleRatingsByMode") or {}),
    }
    wrote = []
    br_updates = {}        # {catalog 字段: 实际写入的 BR} → 给 _write_wpcost_br 反算 economicRank
    notes = []             # 不致命但要让用户知道的说明（字段冲突等）

    if fields.get("rank") is not None:
        u["rank"] = int(round(float(fields["rank"])))
        wrote.append("rank")

    # 顶层两个 BR 是同一份数据（battleRating == battleRatings.arcade，全库 3490 台 0 例外），
    # 分别被「分房匹配」和「卡片/科技树显示」读取，所以写任一个都要把另一个联动成同值。
    br = u.get("battleRatings")
    if not isinstance(br, dict):
        br = {}
        u["battleRatings"] = br
    if fields.get("battleRating") is not None or fields.get("arcade") is not None:
        a, b = fields.get("battleRating"), fields.get("arcade")
        if a is not None and b is not None and abs(float(a) - float(b)) > 1e-9:
            notes.append("battleRating=%s 与 arcade=%s 不一致，已统一成 %s"
                         "（游戏里这两个值必须相等）" % (_fmt(a), _fmt(b), _fmt(a)))
        want = float(a if a is not None else b)
        u["battleRating"] = want
        wrote.append("battleRating")
        br["arcade"] = want
        wrote.append("battleRatings.arcade")
        br_updates["arcade"] = want

    for sub in ("realistic", "simulator"):
        if fields.get(sub) is None:
            continue
        val = float(fields[sub])
        br[sub] = val
        wrote.append(f"battleRatings.{sub}")
        br_updates[sub] = val
        # 旧版在这里把 battleRatingsByMode.<mode>.<sub> 也一起改成同一个值，导致
        # 「陆历权重」根本改不独立（改完又被空战/基础权重覆盖）。现在不再同步：
        # 陆历/陆战全真/海战只由下面的 bym 分支按用户填的值单独写。

    # battleRatingsByMode：独立子字段，只写传进来的（留空 / None 跳过）
    bym_in = fields.get("bym") or {}
    if not isinstance(bym_in, dict):
        raise ValueError("bym 必须是 {模式: {子模式: 数值}} 结构")
    for mode, subs in bym_in.items():
        mode = str(mode)
        if mode not in BRM_MODES:
            raise ValueError("battleRatingsByMode 不支持的模式 %s（只支持 %s）"
                             % (mode, " / ".join(BRM_MODES)))
        if not isinstance(subs, dict):
            raise ValueError(f"battleRatingsByMode.{mode} 必须是对象")
        for sub, raw_val in subs.items():
            sub = str(sub)
            if sub not in BRM_SUBS:
                raise ValueError("battleRatingsByMode.%s 不支持的子字段 %s（只支持 %s）"
                                 % (mode, sub, " / ".join(BRM_SUBS)))
            if raw_val is None or (isinstance(raw_val, str) and not raw_val.strip()):
                continue                       # 留空 = 这一项不修改
            try:
                fv = float(raw_val)
            except Exception:
                raise ValueError("battleRatingsByMode.%s.%s 不是有效数值：%s" % (mode, sub, raw_val))
            if math.isnan(fv) or math.isinf(fv):
                raise ValueError("battleRatingsByMode.%s.%s 不是有效数值（NaN/Inf）" % (mode, sub))
            if fv < BRM_MIN or fv > BRM_MAX:
                raise ValueError("battleRatingsByMode.%s.%s=%s 超出 BR 合理范围 %s~%s，已拒绝写入"
                                 % (mode, sub, _fmt(fv), _fmt(BRM_MIN), _fmt(BRM_MAX)))
            node = u.get("battleRatingsByMode")
            if not isinstance(node, dict):
                node = {}
                u["battleRatingsByMode"] = node
            m = node.get(mode)
            if not isinstance(m, dict):
                m = {}
                node[mode] = m
            m[sub] = fv
            wrote.append(f"battleRatingsByMode.{mode}.{sub}")
            br_updates[f"{mode}.{sub}"] = fv

    if not wrote:
        return {"wrote": [], "note": "没有可写的 BR 字段"}

    bak = W.GAME / f"work/_before-br-{time.strftime('%Y%m%d-%H%M%S')}"
    bak.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, bak / "unit-catalog.json")

    text = json.dumps(data, ensure_ascii=False, indent=2)
    if newline != "\n":
        text = text.replace("\n", newline)
    if raw.endswith(newline):
        text += newline
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(text.encode("utf-8"))
    os.replace(tmp, path)

    _invalidate_catalog_cache()   # 写回后缓存作废（含 core.units._load_catalog 那份），下次读重新解析

    after = {
        "rank": u.get("rank"),
        "battleRating": u.get("battleRating"),
        "battleRatings": dict(u.get("battleRatings") or {}),
        "battleRatingsByMode": copy.deepcopy(u.get("battleRatingsByMode") or {}),
    }
    out = {"backup": str(bak), "wrote": wrote, "before": before, "after": after,
           "key": str(target), "brUpdates": br_updates}
    if notes:
        out["notes"] = notes
    return out


def _write_store_pack(copy_id, country, rank, silver, br, name):
    """给 store-catalog.json 加一个「高级载具包」条目（离线游戏商店据此显示/购买）。"""
    path = W.GAME / "data/store-catalog.json"
    raw_bytes = path.read_bytes()
    raw = raw_bytes.decode("utf-8-sig")
    newline = "\r\n" if "\r\n" in raw else "\n"
    data = json.loads(raw)
    items = data.get("items")
    if not isinstance(items, dict):
        return {"added": False, "note": "store-catalog 没有 items"}
    short = country.replace("country_", "")
    pack_id = "offline_pack_" + copy_id
    if pack_id in items:
        return {"added": False, "note": "包已存在"}
    items[pack_id] = {
        "chapter": "bonuses",
        "unit": copy_id,
        "units": [copy_id],
        "unitTitles": [name],
        "flagImage": "/shop/assets/flag-%s.png" % short,
        "country": country,
        "title": name + " 包",
        "officialTitle": name + " Pack",
        "image": "/shop/assets/packs/%s.jpg" % pack_id,
        "goldCost": 0,
        "silver": int(silver) if silver else 0,
        "battleRating": float(br) if br else 0.0,
        "rank": int(rank) if rank else 1,
        "repeatable": False,
        "maxQuantity": 1,
    }
    text = json.dumps(data, ensure_ascii=False, indent=2)
    if newline != "\n":
        text = text.replace("\n", newline)
    if raw.endswith(newline):
        text += newline
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(text.encode("utf-8"))
    os.replace(tmp, path)
    return {"added": True, "key": pack_id}


def _write_catalog_copy(unit, new_id, country, rank=None):
    """把 data/unit-catalog.json 里母体的条目 deepcopy 成 new_id，改 country，
    保留 rank/silver/gold 等，并标记 normalResearch=false（高级载具）。
    离线游戏的科技树/商店读这个文件，不写它游戏里看不到。"""
    global _CATALOG
    path = W.GAME / CATALOG_FILE
    raw_bytes = path.read_bytes()
    raw = raw_bytes.decode("utf-8-sig")
    newline = "\r\n" if "\r\n" in raw else "\n"
    data = json.loads(raw)
    units = data.get("units")
    if not isinstance(units, dict):
        raise KeyError("unit-catalog.json 里没有 units 字段")
    target = next((k for k in units.keys() if str(k).lower() == str(unit).lower()), None)
    if target is None:
        return {"added": False, "note": "catalog 里没有母体 %s" % unit}
    src_entry = units[target]
    if not isinstance(src_entry, dict):
        return {"added": False, "note": "母体条目无效"}
    ent = W.copy.deepcopy(src_entry)
    ent["country"] = country
    if rank is not None:
        ent["rank"] = int(round(float(rank)))
    # 离线游戏 profile.nut 的 isStandardResearchUnit 要求：inShop=true 且
    # normalResearch!=false 且 gold==0 且 gift==""。设成 false 会直接不显示。
    ent["normalResearch"] = True
    ent["inShop"] = True
    ent["gold"] = 0
    ent["gift"] = ""
    ent["event"] = ""
    units[new_id] = ent
    text = json.dumps(data, ensure_ascii=False, indent=2)
    if newline != "\n":
        text = text.replace("\n", newline)
    if raw.endswith(newline):
        text += newline
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(text.encode("utf-8"))
    os.replace(tmp, path)
    _invalidate_catalog_cache()
    return {"added": True, "key": new_id}


def _cls_from_catalog(uid):
    cat = _load_catalog().get(uid.lower())
    if not cat:
        return None
    return EXP_CLASS_CN.get(str(cat.get("class")))
