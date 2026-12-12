# -*- coding: utf-8 -*-


"""阶段 A：从 server.py 抽出的模块级内容（导入块 / 常量 / helper 函数 / 单例）。

由 tools/split_backend.py 生成，勿手改。重新生成：
    python tools/split_backend.py --phase A
"""


import sys, os, re, json, time, threading, traceback, subprocess, gzip, shutil, hashlib, copy, struct, math
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, unquote, parse_qs
from pathlib import Path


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


# 全部 .grp 头部名字表缓存（武器链校验用：mesh 弹体模型是否真实存在）
_GRP_NAMES_CACHE = None


# 依赖模块在 import 期就要解析游戏目录（gameloc.GAME）。找不到时 gameloc 抛
# GameNotFound（**不再 import 期 sys.exit**）——这里统一接住、打中文提示、退出码 2。
try:
    import gameloc
    import wtlib as W
    import names as N
    import meshsrv as MESH
    import bulletclass as BC
    import devices as DEV
    import avionics as AV
    import integrity as INTEG
    from blk.types import Name, Float, Int, Str, Bool
except Exception as _import_err:                      # 典型：找不到游戏目录
    _msg = str(_import_err) or repr(_import_err)
    _is_gamenotfound = False
    try:
        _gl = sys.modules.get("gameloc")
        _is_gamenotfound = bool(_gl is not None and isinstance(_import_err, _gl.GameNotFound))
    except Exception:
        pass
    if not _is_gamenotfound:                          # 其它 import 错误：保留前 3 行栈便于排障
        import traceback as _tb
        _msg = _msg + "\n" + _tb.format_exc(limit=3)
    try:
        print("=" * 62)
        print(_msg)
        print("=" * 62)
    except Exception:
        pass
    try:
        sys.stderr.write(_msg + "\n")
    except Exception:
        pass
    sys.exit(2)


# ---------------------------------------------------------------- 便捷更新（自更新）
# updater.py 只依赖标准库 + integrity.py，缺失/损坏也不影响工具启动（更新按钮会提示不可用）。
_UPDATER_IMPORT_ERR = None


try:
    import updater as UP
except Exception as _up_err:
    UP = None
    _UPDATER_IMPORT_ERR = str(_up_err)


# ---------------------------------------------------------------- 3D 预览缓存上限
# 用户要求：「3D 就存 5 个（这玩意应该挺占存储的）」。
# 说明（实测）：3D 产物**不落盘**，全在 meshsrv 的内存 OrderedDict 里（几何 + 响应字节），
# 所以它不占硬盘、也不存在「越攒越多」；这里限制的是内存里同时留几台车的网格。
# 几何缓存与响应字节缓存都用同一条上限，LRU 淘汰（访问到的移到队首，超了丢最久没用的）。
MESH_CACHE_LIMIT = 5


try:
    MESH.CACHE_MAX = MESH_CACHE_LIMIT        # 几何（顶点/三角面）缓存份数
    MESH.RESP_CACHE_MAX = MESH_CACHE_LIMIT   # 已 gzip 的响应字节缓存份数
except Exception:
    pass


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


def _normalize_elec_entry(e):
    """把深拷贝来的真实 modification 条目规整成「免费开关型」：
    删前置/联动/教程任务字段、经济字段清零、tier 压到 1（最底层免费层）。
    注意：很多老车的条目是空 DictSection（连 tier/value 都没有），游戏会当「无效改装件」
    显示但装配不了——所以这里无条件补字段（set_* 新建叶子是允许的）。"""
    if e is None:
        e = W.DictSection()   # 源条目/模板取不到时兜底成空块，避免 in 报 NoneType
    for k in ("reqModification", "prevModification", "weaponUpgrade1", "weaponUpgrade2", "weaponUpgrade3",
              "tutorialMission"):
        if Name.of(k) in e:
            del e[Name.of(k)]
    for k in ("value", "costGold", "openCostGold", "reqExp"):
        W.set_int(e, k, 0)
    W.set_int(e, "tier", 1)
    W.set_float(e, "repairCostCoef", 0.0)
    return e


def _normalize_ammo_mod_entry(e, fallback_max=None):
    """把深拷贝来的「弹种改装」条目规整成免费、无前置（方案 A：删 reqModification）。

    和电子设备的 _normalize_elec_entry 同一套思路，但弹种条目要保留
    ammoCount / maxCount / bulletsIconParam / validIfBought 这些「备弹与图标」字段：
      · 删 reqModification / prevModification / 升级链 / 教程任务（否则前置的
        *_ammo_pack 在本车不存在 = 游戏里锁定或不可用）；
      · 经济字段清零、tier 压到 0（免费层）；
      · ammoCount 缺省 1、maxCount 缺省用同车已有弹种（fallback_max）。
    """
    if e is None:
        e = W.DictSection()
    for k in ("reqModification", "prevModification", "weaponUpgrade1", "weaponUpgrade2",
              "weaponUpgrade3", "tutorialMission"):
        if Name.of(k) in e:
            del e[Name.of(k)]
    for k in ("value", "costGold", "openCostGold", "reqExp"):
        if Name.of(k) in e:
            W.set_int(e, k, 0)
    W.set_int(e, "tier", 0)
    if W.gv(e, "ammoCount") is None:
        W.set_int(e, "ammoCount", 1)
    if W.gv(e, "maxCount") is None:
        W.set_int(e, "maxCount", int(fallback_max or 0))
    if Name.of("validIfBought") in e:
        W.set_int(e, "validIfBought", 1)
    return e


# ---- 全局数值校验：拒绝 NaN/Inf/超大值，防「改坏数据把游戏改崩」
_MAX_NUM = 1e8   # 绝对值上限（超过必然不是真实游戏数据，如装甲 1e20、马力 -1e9）


# P1-8：字段级区间。**只提醒、不拒绝**（超出区间照样写，只回 warn + 前端标黄），
# 避免「合法但夸张」的数值被拦成 bug 报告；NaN/Inf/1e8 仍然硬拒（见下面 chk）。
# 区间来源：本机归档实测分布（1384 坦克 + 3890 载具）× 合理倍率，覆盖高频字段。
FIELD_RANGES = {
    "armorThickness": (0.0, 1500.0, "装甲厚度（mm）"),
    "armorEffectiveThicknessMax": (0.0, 3000.0, "有效厚度上限（mm）"),
    "armorQuality": (0.05, 60.0, "装甲抗穿系数"),
    "armorThicknessMax": (0.0, 3000.0, "厚度上限（mm）"),
    "hp": (1.0, 4000.0, "结构 HP"),
    "mass": (0.01, 60000.0, "质量（kg）"),
    "massEnd": (0.01, 60000.0, "末段质量（kg）"),
    "horsePower": (50.0, 5000.0, "马力"),
    "maxRPM": (300.0, 12000.0, "最高转速（RPM）"),
    "maxSpeed": (10.0, 500.0, "极速（km/h）"),
    "speed": (0.0, 300.0, "速度（m/s）"),
    "elevationSpeed": (0.2, 60.0, "俯仰速度（度/秒）"),
    "azimuthSpeed": (0.2, 180.0, "方向机速度（度/秒）"),
    "reloadTime": (0.2, 180.0, "装填/换弹时间（秒）"),
    "shotFreq": (0.001, 6000.0, "射击频率（发/秒）"),
    "caliber": (0.001, 0.8, "口径（m）"),
    "startSpeed": (0.0, 4000.0, "初速（m/s）"),
    "endSpeed": (5.0, 4000.0, "末速（m/s）"),
    "maxDistance": (10.0, 80000.0, "最大距离（m）"),
    "bullets": (1.0, 8000.0, "弹药数"),
    "ammoCount": (1.0, 8000.0, "备弹数"),
    "maxCount": (1.0, 400.0, "备弹组上限"),
    "force": (0.0, 400000.0, "推力（N）"),
    "explosiveMass": (0.0, 2000.0, "装药质量（kg TNT 当量）"),
    "timeFire": (0.0, 120.0, "动力段时长（秒）"),
    "dragCx": (0.0, 5.0, "阻力系数（0 表示无阻力）"),
    "CxK": (0.0, 50.0, "阻力系数 K"),
    "armorPenetration": (0.0, 1500.0, "穿深（mm）"),
}


def _validate_change(ch):
    """遍历一批改动里的所有数值字段：NaN/Inf/异常大值**硬拒**；字段级区间越界**只收 warn**。

    返回 warnings 列表（每条是给玩家看的一句话）。"""
    import math
    warns = []
    warn_fields = []

    def _warn(field, val, where):
        # 钢针字段有专用硬校验（_kind_dart_pen：范围 + L/D 组合），不走通用软提醒；
        # 否则会被通用 "speed 0~300" 之类的粗糙区间误报（钢针初速 1385~1980 m/s）。
        if str(ch.get("kind") or "") == "dart_pen":
            return
        spec = FIELD_RANGES.get(str(field))
        if not spec:
            return
        lo, hi, label = spec
        try:
            fv = float(val)
        except Exception:
            return
        if fv < lo or fv > hi:
            warns.append("%s 超出常见范围 %s~%s（当前 %s）——已写入，如游戏内异常请核对"
                         % (label, _fmt(lo), _fmt(hi), _fmt(fv)))
            if str(field) not in warn_fields:
                warn_fields.append(str(field))

    def chk(v, where):
        # 前端 collectChanges() 提交的数值大多是「字符串」（input.value），必须先按数字解析再校验，
        # 否则 "1e20" / "-5" 这类字符串会直接绕过校验进内存树。
        if isinstance(v, bool):
            return
        if isinstance(v, str):
            s = v.strip()
            if not s:
                return
            try:
                fv = float(s)
            except Exception:
                return          # 非数字字符串（blk 路径、布尔字面量等），跳过
            if math.isnan(fv) or math.isinf(fv):
                raise ValueError(f"{where} 不是有效数值（NaN/Inf）")
            if abs(fv) > _MAX_NUM:
                raise ValueError(f"{where} 数值过大（{v}），已拒绝写入，避免改崩游戏")
            _warn(where.rsplit(".", 1)[-1].split("[")[0], fv, where)
            return
        if not isinstance(v, (int, float)):
            return
        if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
            raise ValueError(f"{where} 不是有效数值（NaN/Inf）")
        if abs(v) > _MAX_NUM:
            raise ValueError(f"{where} 数值过大（{v}），已拒绝写入，避免改崩游戏")
        _warn(where.rsplit(".", 1)[-1].split("[")[0], v, where)
    for k, v in ch.items():
        if k in ("unit", "kind", "tag"):
            continue
        if isinstance(v, (list, tuple)):
            for i, x in enumerate(v):
                if isinstance(x, dict):
                    for kk, xv in x.items(): chk(xv, f"{k}[{i}].{kk}")
                else:
                    chk(x, f"{k}[{i}]")
        elif isinstance(v, dict):
            for kk, xv in v.items():
                if isinstance(xv, (list, tuple)):
                    for i, x2 in enumerate(xv): chk(x2, f"{k}.{kk}[{i}]")
                else:
                    chk(xv, f"{k}.{kk}")
        else:
            chk(v, k)
    return warns, warn_fields


def _fmt(x):
    """数值友好显示（整数不带小数点）。"""
    try:
        f = float(x)
        return str(int(f)) if abs(f - int(f)) < 1e-9 else ("%.4g" % f)
    except Exception:
        return str(x)


# ---- 钢针（APFSDS）Lanz-Odermatt 穿深模型 ----
# 关键结论（_research_apfsds.md）：钢针（apds_fs_*）用 lanzOdermatt* 字段，普通 AP 用德马尔
# （demarre*），两者**互斥**。LO 公式里没有质量项：mass / caliber（火炮口径）不参与穿深；
# 但 **damageCaliber（杆径）参与** —— 它就是 L/D 里的 D，改它会改变 FirstChunk。
# 真正的旋钮：workingLength（主）/ 杆径 D / 材质密度 / speed。
#   P = C·L·FirstChunk·√(ρp/7850)·exp(-K/(ρp·v²))，FirstChunk = 1/tanh(0.283+0.0656·L/D)
#   C=0.99、K=2.47e10 是研究员用 5 个游戏内实测点反解的校准值（误差 <0.5%）。
LO_MATERIAL_DENSITY = {"tungsten": 17500.0, "depletedUranium": 18600.0, "steel": 7760.0}


LO_MATERIAL_CN = {"tungsten": "钨", "depletedUranium": "贫铀", "steel": "钢"}


LO_C, LO_K = 0.99, 2.47e10


# **硬性写回范围**（超出直接拒绝，不是建议值）。这是「开炮闪退」的护栏：
# 库内实测：L 100~685mm、D 9~44mm、v 1385~1980m/s、L/D≈9~30。
# 旧版只卡 10~5000mm / 100~3000m/s，玩家把 L 写成 4370、v 写成 3000（L/D=156）也能装进游戏；
# 这种远超原厂数据的弹丸一旦被开火使用，弹道/穿深计算会拿到极端值（闪退常见诱因）。
# 现在按「原厂数据 ± 少量余量」硬卡，超界直接报错、一个字段都不写。
LO_WL_MIN, LO_WL_MAX = 20.0, 1200.0         # workingLength（mm）


LO_D_MIN_MM, LO_D_MAX_MM = 5.0, 60.0        # 杆径 damageCaliber（mm）


LO_LD_MIN, LO_LD_MAX = 5.0, 45.0            # 长径比 L/D


LO_SPEED_MIN, LO_SPEED_MAX = 100.0, 2200.0  # 初速（m/s）


LO_DENSITY_STANDARD = tuple(sorted(set(LO_MATERIAL_DENSITY.values())))


LO_LIMITS = {
    "workingLength": [LO_WL_MIN, LO_WL_MAX],
    "D": [LO_D_MIN_MM, LO_D_MAX_MM],
    "ld": [LO_LD_MIN, LO_LD_MAX],
    "speed": [LO_SPEED_MIN, LO_SPEED_MAX],
    "density": list(LO_DENSITY_STANDARD),
    "materialDensity": dict(LO_MATERIAL_DENSITY),
}


LO_MAX_WORKING_LENGTH = LO_WL_MAX   # 兼容旧引用


def lo_penetration(L_mm, D_mm, rho, v_mps, C=LO_C, K=LO_K):
    """Lanz-Odermatt 穿深（mm RHA @0°，垂直入射）。参数无效返回 None。

    L_mm=lanzOdermattWorkingLength(mm)，D_mm=damageCaliber*1000(mm)，
    rho=lanzOdermattDensity(kg/m³)，v_mps=bullet/speed(m/s)。
    """
    import math
    try:
        L_mm, D_mm, rho, v_mps = float(L_mm), float(D_mm), float(rho), float(v_mps)
    except (TypeError, ValueError):
        return None
    if not (L_mm > 0 and D_mm > 0 and rho > 0 and v_mps > 0):
        return None
    ld = L_mm / D_mm
    first_chunk = 1.0 / math.tanh(0.283 + 0.0656 * ld)
    return C * L_mm * first_chunk * math.sqrt(rho / 7850.0) * math.exp(
        -K / (rho * v_mps * v_mps))


UNIT_IMG_DIR = W.GAME / "data/shop/assets/units"


_IMG_CACHE = None


def find_unit_image(uid):
    global _IMG_CACHE
    if _IMG_CACHE is None:
        _IMG_CACHE = {q.name.lower(): q for q in UNIT_IMG_DIR.glob("*.png")}
    key = uid.lower() + ".png"
    if key in _IMG_CACHE:
        return _IMG_CACHE[key]
    target = uid.lower().replace("_", "")
    for name, path in _IMG_CACHE.items():
        if target in name.replace("_", ""):
            return path
    return None


ROOT = PROGRAM_DIR / "web"


# ---------------------------------------------------------------- 跨国复制（改国籍）
# 载具类型 → 科技树分支
BRANCH_BY_CLASS = {
    "exp_fighter": "aviation", "exp_bomber": "aviation", "exp_assault": "aviation",
    "exp_hydroplane": "aviation", "exp_stormovik": "aviation",
    "exp_tank": "army", "exp_tank_destroyer": "army", "exp_heavy_tank": "army",
    "exp_SPAA": "army", "exp_SPG": "army",
    "exp_helicopter": "helicopters",
    "exp_cruiser": "ships", "exp_destroyer": "ships", "exp_battlecruiser": "ships",
    "exp_battleship": "ships", "exp_light_cruiser": "ships", "exp_heavy_cruiser": "ships",
    "exp_torpedo_boat": "boats", "exp_gun_boat": "boats", "exp_submarine": "boats",
}


CROSS_MANIFEST = PROGRAM_DIR / "_cross_nation.json"


COUNTRY_MANIFEST = PROGRAM_DIR / "_change_country.json"


def _pick_port():
    """端口：环境变量 WT_PORT > config.json 的 port（数字=固定）> 自动找空闲端口。"""
    env = os.environ.get("WT_PORT")
    if env:
        try:
            return int(env)
        except Exception:
            pass
    cfg = gameloc.read_config() or {}
    p = cfg.get("port")
    if isinstance(p, int) and 1 <= p <= 65535:
        return p
    if isinstance(p, str) and p.strip().isdigit():
        return int(p.strip())
    # 自动：从 8850 起找第一个能绑定的端口
    import socket
    for cand in range(8850, 8900):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.bind(("127.0.0.1", cand))
            return cand
        except OSError:
            continue
    return 8850


PORT = _pick_port()


COUNTRY = (("germ_", "德国"), ("ussr_", "苏联"), ("us_", "美国"), ("uk_", "英国"),
           ("jp_", "日本"), ("cn_", "中国"), ("it_", "意大利"), ("fr_", "法国"),
           ("sw_", "瑞典"), ("il_", "以色列"),
           # 舰船海军前缀（实测 uss_/ijn_/hms_/ital_ 出现在舰船 ID 里，见分析报告）
           ("uss_", "美国"), ("ijn_", "日本"), ("hms_", "英国"), ("ital_", "意大利"))


# 无歧义海军前缀，优先于 catalog（catalog 里部分舰船国别写错，如 ijn_cv_hiryu → country_germany）
NAVY_PREFIX = (("uss_", "美国"), ("ijn_", "日本"), ("hms_", "英国"), ("ital_", "意大利"))


# ------------------------------------------------------------------ 弹药国别（全局弹药管理视图）
# 弹药文件名前缀 → 国别。实测 aces gamedata/weapons/{bombguns,rocketguns,torpedoes}/*.blk：
#   us_=美国 / de_=德国 / su_=苏联（火箭炸弹几乎全用 su_，不是 ussr_）/ uk_=英国 / jp_=日本 /
#   cn_=中国 / it_=意大利 / fr_=法国 / sw_·swd_·sws_=瑞典 / il_·is_=以色列。
# 只映射无歧义的主流前缀，其余归「其他国家」（不瞎编）。
AMMO_COUNTRY_PREFIX = (
    ("de", "德国"), ("germ", "德国"),
    ("su", "苏联"), ("ussr", "苏联"),
    ("us", "美国"),
    ("uk", "英国"),
    ("jp", "日本"),
    ("cn", "中国"),
    ("it", "意大利"),
    ("fr", "法国"),
    ("sw", "瑞典"), ("swd", "瑞典"), ("sws", "瑞典"),
    ("il", "以色列"), ("is", "以色列"),
)


AMMO_COUNTRY_RE = re.compile(r"^([a-z]{2,4})_")


# wpcost weapons 键 → 弹药 stem：rocketguns_/bombguns_/torpedoes_ 前缀 + 文件名
AMMO_USER_RE = re.compile(r"^(rocketguns|bombguns|torpedoes)_(.+)$")


def wpcost_weapon_key(blk_rel):
    """武器 blk 相对路径 → wpcost weapons 里的键名。

    与客户端 getWpcostWeaponNameFromBlkPath 完全一致：整段路径小写、去掉 .blk，
    取「倒数第二段目录名 + '_' + 文件名」。游戏凭这个约定把 wpcost 条目和 aces 的
    Weapon.blk 对应起来，写错 = 这件弹药在游戏里「没有定义」（挂载不生效）。
    例：gamedata/weapons/rocketguns/us_aim7e2.blk → rocketguns_us_aim7e2
    """
    low = str(blk_rel or "").lower()
    if low.endswith(".blk"):
        low = low[:-4]
    parts = low.split("/")
    return f"{parts[-2]}_{parts[-1]}" if len(parts) > 1 else parts[0]


def ammo_country(stem):
    """弹药文件名（不带目录/.blk）→ 国别。前缀形如 us_xxx / swd_xxx；或 bomb_<cc>_xxx
    （实测 bomb_de_375mm_erika / bomb_it_bas / bomb_uk_hedgehog 把国别嵌在 bomb_ 后）。

    特例：中国的霹雳系列（PL）在游戏数据里一部分用 cn_ 前缀、一部分被误用 su_ 前缀
    （su_pl2 / su_pl5b / su_pl5c / su_pl5e2 / su_pl7 / su_pl8 / su_pl9），
    但它们都是中国「霹雳」导弹，这里强制归中国。"""
    low = str(stem or "").lower()
    # 霹雳（PL）系列一律中国：cn_pl* 与误用 su_pl* 前缀的都要归中国
    if re.match(r"^(cn|su)_pl", low):
        return "中国"
    m = AMMO_COUNTRY_RE.match(low)
    if m:
        cc = m.group(1)
        for pre, cn in AMMO_COUNTRY_PREFIX:
            if cc == pre:
                return cn
    m = re.match(r"^bomb_([a-z]{2,4})_", low)
    if m:
        for pre, cn in AMMO_COUNTRY_PREFIX:
            if m.group(1) == pre:
                return cn
    return "其他国家"


TYPE_CN = {
    "typeLightTank": "轻型坦克", "typeMediumTank": "中型坦克", "typeHeavyTank": "重型坦克",
    "typeTankDestroyer": "坦克歼击车", "typeSPAA": "自行防空炮", "typeSPG": "自行火炮",
    "typeFloatingTank": "轻型坦克", "typeLightTank_special": "轻型坦克",
    "typeFighter": "战斗机", "typeBomber": "轰炸机", "typeAttack": "攻击机",
    "typeAssault": "重型攻击机", "typeStormovik": "攻击机", "typeHydroplane": "水上飞机",
    "typeTransport": "运输机", "typeHelicopter": "直升机", "typeBoat": "快艇",
    "typeBattleship": "战列舰", "typeCruiser": "巡洋舰", "typeDestroyer": "驱逐舰",
    "typeTorpedoBoat": "鱼雷艇", "typeSubmarine": "潜艇", "typeGunBoat": "炮艇",
    "typeFrigate": "护卫舰", "typeBarge": "驳船", "typeHeavyBoat": "重型快艇",
    # 实测舰船 blk type 字段还出现了下面这些（见分析报告）
    "typeShip": "舰船", "typeTorpedoGunBoat": "鱼雷炮艇", "typeSubmarineChaser": "猎潜艇",
    "typeMinelayer": "布雷舰", "typeNavalFerryBarge": "登陆驳船",
}


KIND_CN = {"tank": "陆战", "air": "空战", "ship": "海军", "human": "飞行员"}


COUNTRY_ORDER = ["德国", "苏联", "美国", "英国", "日本", "中国", "意大利", "法国",
                 "瑞典", "以色列", "其他国家"]


# unit-catalog.json 的 shopGroup → 科技树分支顺序（空战 → 直升机 → 陆战 → 海军远洋 → 海军绿水 → 其它）。
SHOP_GROUP_ORDER = {"aviation": 0, "helicopters": 1, "army": 2, "ships": 3, "boats": 4, "": 9}


# unit-catalog.json 权威国别（覆盖 3471 台可玩载具，含全部飞机/直升机/舰船/坦克）。
# country_britain 与 country_uk 是同一个英国的两种写法（实测都出现）。
COUNTRY_CN = {
    "country_usa": "美国", "country_germany": "德国", "country_ussr": "苏联",
    "country_britain": "英国", "country_uk": "英国", "country_japan": "日本",
    "country_france": "法国", "country_italy": "意大利", "country_china": "中国",
    "country_sweden": "瑞典", "country_israel": "以色列",
}


# 游戏 shop.blk 里真实存在的 10 个国家（country_uk 只是 COUNTRY_CN 里的别名，不是真国家）。
REAL_COUNTRIES = (
    "country_usa", "country_germany", "country_ussr", "country_britain",
    "country_japan", "country_china", "country_italy", "country_france",
    "country_sweden", "country_israel",
)


# 工具单位索引里的 country 是中文 → country_xxx（country_uk 是别名，排除）。
COUNTRY_IDS = {cn: cid for cid, cn in COUNTRY_CN.items() if cid != "country_uk"}


# ---------------------------------------------------------------- 隐藏载具（无 shopGroup）
# 过滤规则（用户指定）：id 含这些片段 / 这些前缀的不要。
HIDDEN_BAD_SUB = ("_ai", "_test", "skeleton", "_tutorial", "at_gun", "metaparts")


HIDDEN_BAD_PRE = ("1x_", "2x_", "3x_", "4x_")


# 466 台隐藏单位里混着大量「不是载具」的场景道具（残骸/浮标/渔船/火车车厢/假目标…），
# 默认不放进高级栏（可以用 includeProps=true 关掉这层过滤）。
HIDDEN_PROP_KW = ("debris", "buoy", "fishboat", "cargo_ship", "railway", "destroyed",
                  "dummy", "shooting_range", "giftbox", "float_barrel", "barge",
                  "landing_craft", "tram", "locomotive", "wagon", "boom", "_wreck",
                  "space_rocket", "launcher_vertical", "leichter_ladungstrager")


def _common_prefix_len(a, b):
    n = 0
    for x, y in zip(str(a), str(b)):
        if x != y:
            break
        n += 1
    return n


# ---------------------------------------------------------------- 同名占位单位
# `nt_*`（核雷霆活动机）与 `ucav_*`（无人机 / 各国连杀变体）是**真实单位**，
# 但它们的显示名与正式单位完全一样：索引里会并排出现两个 "A-10A"
# （a_10a_early / nt_a_10a_early），玩家几乎一定点错。
# 处理：保留全部单位（不丢可编辑对象），只给同国别同类型的"非首选"那条加 (unit_id)。
PLACEHOLDER_PREFIXES = ("nt_", "ucav_")


# 视觉残骸/装饰物：不是可编辑载具，出现在列表里点开必然 404（玩家反馈「点开就报错」）。
# debris_preset_*（沉船残骸）、ships_debris_*、fishboat*（渔船装饰）、buoy*（浮标）、giftbox（礼盒）。
# 场景道具前缀（2.62 起 unit 目录里混进了铁路车厢/有轨电车/AI 岸基发射车/运输卡车）：
# 它们也在 gamedata/units/tankmodels/，但没有 shop 条目、没有 wpcost，被当成「载具」列出来
# 玩家点开只有一堆结构件、没有武器。这里按前缀先滤掉一批（P0-5）。
JUNK_UNIT_PREFIXES = ("debris_preset_", "ships_debris_", "fishboat", "buoy", "mooring_buoy",
                      "giftbox", "germ_railway_", "ussr_railway_", "ussr_ural_")


# 不带国家前缀的道具命名（us_ai_coastal_asm_* / ussr_ai_tbm_* 等）→ 用「包含」判定。
# railway / freight_car 也走包含：除了 germ_/ussr_ 前缀，还有 us_railway_*、
# railway_covered_bcna / railway_wam_4_locomotive（无国家前缀）、ussr_freight_car_1926_a。
# 这 34 台全是 exp_zero 的铁路车辆/车厢（数据见 work/_devprobe/p0_scan.log），
# 唯独 germ_panzerzug_* 不在此列（装甲列车，有乘员+75mm 炮+改装，按隐藏载具保留）。
JUNK_UNIT_SUBSTR = ("_ai_coastal_asm_", "_ai_tbm_", "railway", "freight_car")


def is_placeholder_unit(uid):
    return str(uid or "").lower().startswith(PLACEHOLDER_PREFIXES)


def is_junk_unit(uid):
    low = str(uid or "").lower()
    return low.startswith(JUNK_UNIT_PREFIXES) or any(s in low for s in JUNK_UNIT_SUBSTR)


def _disambiguate_unit_names(units):
    """同名条目去重：同一国家 + 同一类型的显示名重复时，给非首选条目加 (unit_id)。

    首选（不加后缀）= 不带占位前缀 → 有科技树分组 → id 最短的那条（通常就是正式单位）。
    返回改名的条目描述列表（供日志/自测）。
    """
    groups = {}
    for u in units:
        groups.setdefault((u.get("country") or "", u.get("kind") or "",
                           u.get("name") or ""), []).append(u)
    renamed = []
    for key, group in groups.items():
        if len(group) < 2:
            continue
        group.sort(key=lambda u: (
            is_placeholder_unit(u.get("id")),
            0 if u.get("shopGroup") else 1,
            len(str(u.get("id") or "")), str(u.get("id") or "")))
        for u in group[1:]:
            old = u["name"]
            u["name"] = "%s (%s)" % (old, u["id"])
            renamed.append("%s → %s" % (old, u["name"]))
    return renamed


# unit-catalog.json 的 class 字段 → 中文（舰船/飞机兜底用；坦克仍用 blk type 更细）。
EXP_CLASS_CN = {
    "exp_fighter": "战斗机", "exp_bomber": "轰炸机", "exp_assault": "攻击机",
    "exp_helicopter": "直升机", "exp_tank": "坦克", "exp_heavy_tank": "重型坦克",
    "exp_tank_destroyer": "坦克歼击车", "exp_SPAA": "自行防空炮",
    "exp_cruiser": "巡洋舰", "exp_destroyer": "驱逐舰", "exp_torpedo_boat": "鱼雷艇",
    "exp_gun_boat": "炮艇", "exp_submarine_chaser": "猎潜艇", "exp_torpedo_gun_boat": "鱼雷炮艇",
    "exp_naval_ferry_barge": "登陆驳船", "exp_human": "乘员",
}


# 舰船 ID 关键字 → (中文类别, 水域)。顺序即优先级。
# 大舰（远洋）：战列舰/航母/巡洋舰/驱逐舰/护卫舰。catalog 把战列舰也归 exp_cruiser，
# 所以用 ID 里的 battleship/_bb_ 细分出「战列舰」。
SHIP_OCEAN_KW = (
    ("battleship", "战列舰"), ("_bb_", "战列舰"),
    ("aircraftcarrier", "航空母舰"), ("_cv_", "航空母舰"), ("_cvl_", "轻型航空母舰"),
    ("cruiser", "巡洋舰"), ("_ca_", "巡洋舰"), ("_cl_", "巡洋舰"),
    ("leander", "巡洋舰"), ("brooklyn", "巡洋舰"),
    ("destroyer", "驱逐舰"), ("_dd_", "驱逐舰"),
    ("frigate", "护卫舰"),
)


# 小艇（绿水）：鱼雷艇/炮艇/巡逻艇/猎潜艇/扫雷舰/登陆艇/布雷舰/潜艇/快艇。
SHIP_COASTAL_KW = (
    ("torpedo_gun_boat", "鱼雷炮艇"), ("torpedo_boat", "鱼雷艇"),
    ("gun_boat", "炮艇"), ("submarine_chaser", "猎潜艇"),
    ("minelayer", "布雷舰"), ("minesweeper", "扫雷舰"),
    ("patrol", "巡逻艇"), ("submarine", "潜艇"), ("_sub_", "潜艇"),
    ("_pt_", "鱼雷艇"), ("_tb_", "鱼雷艇"), ("mtb", "鱼雷艇"), ("mpk", "猎潜艇"),
    ("lcvp", "登陆艇"), ("lst", "登陆舰"), ("landing", "登陆艇"),
    ("hydrofoil", "快艇"), ("brander", "火攻船"),
)


MSG = []          # 页脚滚动日志


def note(msg):
    """页脚滚动日志 + 控制台输出。

    绝不能因为日志编码问题影响业务：stdout 被重定向成 GBK 管道/文件时，
    `▀` 之类的字符会让 print 抛 UnicodeEncodeError；这里兜底吞掉，只放弃这一行日志。
    """
    line = f"{time.strftime('%H:%M:%S')} {msg}"
    try:
        MSG.append(line)
        del MSG[:-200]
    except Exception:
        pass
    try:
        print(line, flush=True)
    except Exception:
        try:
            sys.stderr.write(line + "\n")
        except Exception:
            pass
    # 双写滚动文件日志（P1-6）：控制台编码/重定向出问题时，磁盘上仍有完整记录
    try:
        if LOGGER is not None:
            LOGGER.info(line)
    except Exception:
        pass


# ---- 日志本地化：服务端直接把日志按前端语言翻好再发，前端不必再翻（免去词表漏翻 + 抽风） ----
_I18N_CACHE = None


def _i18n_tables():
    global _I18N_CACHE
    if _I18N_CACHE is not None:
        return _I18N_CACHE
    try:
        base = os.path.join(str(PROGRAM_DIR), "web", "i18n")
        zh = json.load(open(os.path.join(base, "zh.json"), encoding="utf-8"))
        byZh, tpls = {}, {}
        for lg in ("ja", "en", "ru", "ko"):
            p = os.path.join(base, lg + ".json")
            if not os.path.isfile(p):
                continue
            d = json.load(open(p, encoding="utf-8"))
            byZh[lg] = {zh[k]: d[k] for k in zh if k in d and zh[k]}
            t = []
            for k in zh:
                if k.startswith("log.") and k in d and "{t" in zh[k]:
                    pat = re.sub(r"\\\{t\d+\\\}", "(.+?)", re.escape(zh[k]))
                    t.append((re.compile("^" + pat + "$"), zh[k], d[k]))
            t.sort(key=lambda x: -len(x[1]))
            tpls[lg] = t
        # 词表：ja 用 data-wordmap.js；en/ru/ko 用 data-wordmap-<lang>.js（若存在）
        wm_all = {}
        for lg in ("ja", "en", "ru", "ko"):
            fn = "data-wordmap.js" if lg == "ja" else "data-wordmap-%s.js" % lg
            p = os.path.join(base, fn)
            wm = {}
            if os.path.isfile(p):
                txt = open(p, encoding="utf-8").read()
                wm = json.loads(txt[txt.index("{"):].rstrip().rstrip(";"))
            wkeys = sorted(wm.keys(), key=len, reverse=True)
            wpat = re.compile("(" + "|".join(re.escape(w) for w in wkeys) + ")") if wkeys else None
            wm_all[lg] = (wm, wpat)
        _I18N_CACHE = (byZh, tpls, wm_all)
    except Exception:
        _I18N_CACHE = ({}, {}, {})
    return _I18N_CACHE


def _wm_lang(s, lang):
    byZh, tpls, wm_all = _i18n_tables()
    wm, wpat = wm_all.get(lang, ({}, None))
    if not s or wpat is None:
        return s
    return wpat.sub(lambda m: wm.get(m.group(0), m.group(0)), s)


def _wm_ja(s):
    return _wm_lang(s, "ja")


def _log_lang(line, lang):
    """一条中文日志 → 指定语言（模板 + 词表）；失败原样返回。"""
    if lang == "zh":
        return line
    byZh, tpls, wm_all = _i18n_tables()
    m = re.match(r"^(\d{2}:\d{2}:\d{2}) (.*)$", line)
    ts, body = (m.group(1), m.group(2)) if m else ("", line)
    out = None
    if body in byZh.get(lang, {}):
        out = byZh[lang][body]
    else:
        for r, zt, jt in tpls.get(lang, []):
            mm = r.match(body)
            if not mm:
                continue
            o = jt
            for i, c in enumerate(mm.groups()):
                cc = c
                if cc and any("\u4e00" <= ch <= "\u9fff" for ch in cc):
                    cc = _wm_lang(cc, lang)
                o = o.replace("{t%d}" % (i + 1), cc)
            out = o
            break
    if out is None:
        out = _wm_lang(body, lang)
    return (ts + " " if ts else "") + out


def _log_ja(line):
    return _log_lang(line, "ja")


# 为什么要有这一层（2026-12-05 实测，见 _perf_probe_ammolib.py）：
#   * /api/ammo-library 冷启动 30.2s，拆开是：
#       - 归档成员读取（odf 解压）        0.34s
#       - **blk 解析（construct，纯 Python）29.0s**   ← 97%
#       - 弹链归类 + JSON                0.33s
#   * 解析是纯 CPU 的 Python 字节码，**线程池拿不到收益（GIL）**；实测 8 线程比单线程还慢。
#   * 所以真正的答案是「解析一次 → 落盘 → 下次直读」，只有**归档变了**才重新解析（自动，不需要
#     玩家手动清缓存）。首次/重建走进程池并行（见 _parse_guns_parallel），30s → 数秒。
#   * 指纹 = aces/char/lang 容器 (mtime_ns,size) + unit-catalog + server.py 代码内容 + 缓存版本。
#     代码或数据一变，指纹就对不上 → 自动重建并覆盖缓存。
TOOL_DIR = PROGRAM_DIR


CACHE_DIR = TOOL_DIR / "cache"        # 只读产物缓存（.gitignore 已忽略）


CACHE_VER = 4                          # 改了任一视图的构建逻辑就 +1（强制全量重建一次；4 = 机枪机炮吊舱补转管/迷你炮）


MEMBER_VER = 1                         # 单个炮文件解析结果（按成员内容 sha1 存）的格式版本


ITEM_VER = 1                           # 弹药目录「单个弹药条目」增量缓存（路径+内容 sha1）的格式版本


# ---------------------------------------------------------------- API 内部错误：日志 + 短错误码
# 500 不再把完整 traceback 塞回前端（会泄露本地绝对路径/源码片段，也没人看得懂）：
# 只回 {"error": "内部错误（id=xxxxxxxx）", "id": ..., "log": ...}，完整 traceback 落到本文件。
ERRLOG = TOOL_DIR / "_server_errors.log"


API_DEBUG = (os.environ.get("WT_DEBUG") == "1")   # 环境变量强制调试（排障用）


ERRLOG_MAX = 512 * 1024                           # 超过就轮转一份 .1（避免无限长）


# ---------------------------------------------------------------- 落盘日志（P1-6）
# MSG 只是内存 200 行环形缓冲：P0-3 那种「boot 线程被日志编码打死」的情况，
# 磁盘上一点证据都没有。这里再挂一个滚动文件日志：4 MB × 5 份，UTF-8 + 替换坏字符。
LOG_DIR = TOOL_DIR / "logs"


LOG_FILE = LOG_DIR / "server.log"


LOGGER = None


try:
    import logging
    from logging.handlers import RotatingFileHandler
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    LOGGER = logging.getLogger("wtmodtool")
    LOGGER.setLevel(logging.INFO)
    LOGGER.propagate = False
    if not LOGGER.handlers:
        try:
            _lh = RotatingFileHandler(str(LOG_FILE), maxBytes=4 * 1024 * 1024,
                                      backupCount=5, encoding="utf-8", errors="replace",
                                      delay=True)
        except TypeError:      # 老 Python 的 FileHandler 不认 errors=
            _lh = RotatingFileHandler(str(LOG_FILE), maxBytes=4 * 1024 * 1024,
                                      backupCount=5, encoding="utf-8", delay=True)
        _lh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        LOGGER.addHandler(_lh)
except Exception:
    LOGGER = None


def _err_id():
    return hashlib.sha1(("%s-%s-%s" % (time.time(), os.getpid(), threading.get_ident()))
                        .encode("utf-8")).hexdigest()[:8]


def log_exception(eid, where, tb):
    """把完整 traceback 写到 _server_errors.log（UTF-8，编不出来就替换，绝不因日志再抛异常）。"""
    try:
        if ERRLOG.is_file() and ERRLOG.stat().st_size > ERRLOG_MAX:
            try:
                os.replace(ERRLOG, ERRLOG.with_name(ERRLOG.name + ".1"))
            except Exception:
                pass
        with open(ERRLOG, "a", encoding="utf-8", errors="replace") as f:
            f.write("\n===== %s  id=%s  %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), eid, where))
            f.write(tb or "")
            f.write("\n")
    except Exception:
        pass
    # 同一份 traceback 也进滚动日志（P1-6）：_server_errors.log 只留最近一次轮转范围，
    # 长期证据在 logs/server.log* 里。
    try:
        if LOGGER is not None:
            LOGGER.error("内部错误 id=%s %s\n%s", eid, where, tb or "")
    except Exception:
        pass


def api_error_payload(e, where="", debug=False):
    """构造 500 响应体：默认简短，debug=True（?debug=1 / WT_DEBUG=1）才带 trace。"""
    eid = _err_id()
    tb = traceback.format_exc()
    log_exception(eid, where, tb if tb and tb.strip() != "NoneType: None" else repr(e))
    body = {"error": "内部错误（id=%s）——详情见工具目录 %s「设置 → 查看错误日志」"
                      % (eid, ERRLOG.name),
            "id": eid, "log": ERRLOG.name}
    if debug:
        body["detail"] = "%s: %s" % (type(e).__name__, e)
        body["trace"] = tb[-4000:]
    return body


def read_error_log_tail(limit=120):
    """读 _server_errors.log 的尾部若干行（给「设置 → 查看错误日志」用）。"""
    try:
        if not ERRLOG.is_file():
            return []
        data = ERRLOG.read_bytes()
        if len(data) > 256 * 1024:
            data = data[-256 * 1024:]
        txt = data.decode("utf-8", "replace")
        lines = txt.splitlines()
        return lines[-max(1, min(int(limit or 120), 1000)):]
    except Exception:
        return []


_SERVER_SIG = None


_CATALOG = None


def _stat_sig(path):
    """文件指纹 "mtime_ns:size"（读不到给 "-"）。"""
    try:
        st = Path(path).stat()
        return "%d:%d" % (st.st_mtime_ns, st.st_size)
    except Exception:
        return "-"


def _server_code_sig():
    """server.py + wtlib.py 内容哈希（只算一次）。分类逻辑在 wtlib（weapon_category /
    rack_purpose 等），构建逻辑在 server.py —— 两个文件任一变了，只读视图缓存都要失效。"""
    global _SERVER_SIG
    if _SERVER_SIG is None:
        try:
            h = hashlib.sha1()
            h.update((PROGRAM_DIR / "server.py").read_bytes())
            wl = PROGRAM_DIR / "wtlib.py"
            if wl.is_file():
                h.update(wl.read_bytes())
            _SERVER_SIG = h.hexdigest()[:16]
        except Exception:
            _SERVER_SIG = "-"
    return _SERVER_SIG


def _archive_fp(extra=None):
    """只读视图缓存的指纹：归档一变（装机/回滚/游戏更新）就自动失配并重建。"""
    fp = {
        "v": CACHE_VER,
        "aces": _stat_sig(W.ACES),
        "char": _stat_sig(W.CHAR),
        "lang": _stat_sig(W.LANG),
        "catalog": _stat_sig(W.GAME / "data/unit-catalog.json"),
        "code": _server_code_sig(),
    }
    if extra:
        fp.update(extra)
    return fp


def _archive_readable(path=None):
    """归档文件现在能不能被「新进程」读（游戏运行时会独占 → PermissionError）。

    只读 1 个字节就关，绝不留句柄。用来决定「并行/子进程解析」还需不需要尝试：
    子进程必须自己 open() 归档，被游戏锁住时它们必然全部失败（曾经因此把
    /api/ammo-library 打成 500，见 _server_errors.log）。
    """
    try:
        with open(path or W.ACES, "rb") as f:
            f.read(1)
        return True
    except Exception:
        return False


def _cache_load_any(name):
    """读 cache/<name>.json 的 data，**忽略指纹**（降级时拿上一次成功的结果救急用）。

    依次尝试：
      1. `cache/<name>.json`      —— 最近一次成功落盘的结果（可能指纹已过期）；
      2. `cache/<name>.prev.json` —— 装机/回滚时 `_cache_drop()` 保留的上一份。
    这样「装机把缓存删掉」不再等于「没有旧数据可用」。
    """
    for fn in (name + ".json", name + ".prev.json"):
        p = CACHE_DIR / fn
        if not p.is_file():
            continue
        try:
            blob = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(blob, dict) and blob.get("data") is not None:
                return blob.get("data")
        except Exception:
            pass
    return None


def _is_edited(pkg, rel):
    """这个归档成员在内存里被改过（还没装盘）？改过的不能用归档字节算指纹。"""
    try:
        act = pkg.resolve(rel)
        return bool((act is not None and act in pkg.edited) or (rel in pkg.edited))
    except Exception:
        return False


def _cache_drop(*names):
    """删掉指定缓存文件（内存里改了数据、归档还没变时用：逼下一次重新构建）。

    删之前先复制一份 `<name>.prev.json`：装机后第一次打开界面时，
    `_cache_load_any()` 还能拿它先顶上（stale-while-revalidate），玩家不用干等重建。
    """
    for n in names:
        try:
            src = CACHE_DIR / (n + ".json")
            if src.is_file():
                try:
                    shutil.copyfile(src, CACHE_DIR / (n + ".prev.json"))
                except Exception:
                    pass
            src.unlink()
        except Exception:
            pass


def _variants_sig(variants):
    """内存里的子弹药变体关系 → 短哈希（变体变了，弹药目录缓存必须失效）。"""
    try:
        parts = []
        for k in sorted(variants or {}):
            parts.append(str(k) + "=" + ",".join(sorted(str(x) for x in variants[k])))
        return hashlib.sha1("\n".join(parts).encode("utf-8")).hexdigest()[:16]
    except Exception:
        return "-"


def _cache_load(name, fp):
    """命中返回 data，否则 None。只读 cache/ 下的 json，不碰游戏目录。"""
    p = CACHE_DIR / (name + ".json")
    if not p.is_file():
        return None
    try:
        blob = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(blob, dict) and blob.get("fp") == fp:
            return blob.get("data")
    except Exception:
        pass
    return None


def _cache_save(name, fp, data):
    """原子写（先写 .tmp 再 os.replace），写失败只记日志、绝不影响功能。"""
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        p = CACHE_DIR / (name + ".json")
        tmp = CACHE_DIR / (name + ".json.tmp")
        tmp.write_text(json.dumps({"fp": fp, "data": data}, ensure_ascii=False),
                       encoding="utf-8")
        os.replace(tmp, p)
        return True
    except Exception as e:
        note("缓存写入失败（不影响使用）：%s：%r" % (name, e))
        return False


class _SyncState:
    """「正在同步数据中… N%」的数据源（GET /api/sync 供前端轮询）。

    * 只有真要重建缓存时才 running=True、才亮进度条；命中缓存秒开时不显示任何提示。
    * pct<0 表示进度未知（前端显示「正在同步数据中…」不带百分比）。
    """

    def __init__(self):
        self._lk = threading.RLock()
        self.key = ""
        self.label = ""
        self.done = 0
        self.total = 0
        self.running = False
        self.started = 0.0
        self.last = ""

    def begin(self, key, label, total=0):
        if _in_bg_sync():
            return                      # 后台重建不弹「正在同步」模态（不打扰玩家操作）
        with self._lk:
            self.key, self.label = key, label
            self.done, self.total = 0, int(total or 0)
            self.running = True
            self.started = time.time()

    def step(self, n=1):
        if _in_bg_sync():
            return
        with self._lk:
            self.done += n

    def set(self, done=None, total=None):
        if _in_bg_sync():
            return
        with self._lk:
            if done is not None:
                self.done = done
            if total is not None:
                self.total = total

    def finish(self, label=""):
        if _in_bg_sync():
            return
        with self._lk:
            if label:
                self.last = label
            self.running = False
            self.done = self.total

    def snapshot(self):
        with self._lk:
            pct = -1
            if self.total > 0:
                pct = max(0, min(100, int(self.done * 100 / self.total)))
            return {
                "running": self.running,
                "key": self.key,
                "label": self.label,
                "done": self.done,
                "total": self.total,
                "pct": pct,
                "elapsed": (round(time.time() - self.started, 1)
                            if self.started else 0),
                "last": self.last,
            }


# 线程级「我是后台重建线程」标记：后台线程里 SYNC 的 begin/set/finish 一律不生效，
# 免得后台重建把前端的「正在同步数据中」模态弹出来（玩家在装机后打开界面那一刻正是这样被挡住的）。
_SYNC_BG = threading.local()


def _in_bg_sync():
    return bool(getattr(_SYNC_BG, "on", False))


SYNC = _SyncState()


def _read_members(fn_raw, rels):
    """串行读归档成员原始字节。

    **实测：这里用线程池是负优化**（1730 份炮 blk，总计 2.4MB）：
      串行 0.23s / 2 线程 0.72s / 4 线程 3.55s / 8 线程 5.31s。
    原因：单个成员解压只要 ~0.13ms，线程间抢 Package 的 RLock + GIL 切换代价远大于收益。
    所以成员读取保持串行；真正值得并行的是后面的 blk 解析 —— 那是纯 CPU，必须用**进程池**
    （见 _parse_guns_parallel），线程池对它同样无效。
    """
    out = {}
    for r in rels:
        try:
            out[r] = fn_raw(r)
        except Exception:
            pass
    return out


def _gun_shell_records(rel, gun):
    """一个炮 blk → 这门的弹链里每发弹的记录（字段与 /api/ammo-library 输出一致）。

    只依赖 wtlib / bulletclass 的纯函数，所以能安全地在子进程里跑、结果也能直接缓存。
    """
    out = []
    try:
        belts = W.gun_belts(gun)
    except Exception:
        return out
    for b in belts:
        for bi, bn in enumerate(b["bullets"]):
            if not isinstance(bn, dict):
                continue
            bt = W.gvt(bn, "bulletType") or ""
            if not bt:
                continue
            grp, sub = BC.classify_bullettype(bt)
            name = W.gvt(bn, "bulletName") or bt
            info = W.bullet_info(bi, bn)
            out.append({
                "name": name, "bulletType": bt, "sub": sub, "group": grp,
                "blk": rel, "belt": b["id"], "index": bi,
                "caliber": info["caliber"], "mass": info["mass"],
                "speed": info["speed"], "explosiveMass": info["explosiveMass"],
            })
    return out


def _mp_worker_init():
    """子进程初始化：只开一次 20MB 归档（每个 worker 一次，不是每批一次）。"""
    global _WORKER_PKG
    try:
        pk = W.Package("aces", W.ACES)
        pk.open()
        _WORKER_PKG = pk
    except Exception:
        _WORKER_PKG = None


_WORKER_PKG = None


def _mp_parse_guns(rels):
    """子进程入口：解析这一批炮 blk → {rel: [记录]}。

    必须是模块顶层函数（Windows spawn 要按名字 import 回来）。子进程不会启动服务：
    main() 在 __main__ 保护里，导入本模块只做常量/类定义。
    """
    pk = _WORKER_PKG
    if pk is None:
        _mp_worker_init()
        pk = _WORKER_PKG
    out = {}
    if pk is None:
        return out
    for rel in rels:
        try:
            gun = W.dec(pk.raw(rel), pk.arch)
        except Exception:
            continue
        out[rel] = _gun_shell_records(rel, gun)
    return out


def _parse_guns_serial(rels, on_progress=None, pkg=None):
    """解析一批炮 blk（单进程）。

    pkg：**已打开的归档包**（通常传 STORE.aces）。归档被游戏独占时新开 Package 会
    PermissionError，但主进程的内存映像还能用 —— 传进来就不会再读磁盘。
    pkg=None 时才自己开一个（打不开就返回空字典，绝不往上抛）。
    """
    pk = pkg
    own = None
    if pk is None:
        try:
            own = W.Package("aces", W.ACES)
            own.open()
            pk = own
        except Exception as e:
            note("串行解析打不开归档（%r）——多半是游戏正在运行、独占 aces.vromfs.bin" % (e,))
            return {}
    out = {}
    try:
        for i, rel in enumerate(rels):
            try:
                gun = W.dec(pk.raw(rel), pk.arch)
            except Exception:
                continue
            out[rel] = _gun_shell_records(rel, gun)
            if on_progress and (i % 20 == 0):
                try:
                    on_progress(i + 1)
                except Exception:
                    pass
    finally:
        if own is not None:
            try:
                own.close()
            except Exception:
                pass
    return out


def _pool_map(worker, items, on_progress=None, min_items=120):
    """把 items 切块丢进进程池跑 worker(chunk)，返回结果列表；任何异常都退回串行。

    worker 必须是本模块的顶层函数（Windows spawn 按名字 import 回来）。
    进程池的 worker 用 initializer 只开一次归档（见 _mp_worker_init）。
    """
    n = len(items)
    if not n:
        return []
    workers = min(8, max(1, (os.cpu_count() or 2) - 1)) if n >= min_items else 1
    if workers < 2:
        return [worker(items)]
    nchunk = workers * 3
    # 交错切分：慢的多是大文件，均匀摊给每个 worker
    chunks = [c for c in (items[i::nchunk] for i in range(nchunk)) if c]
    outs, done = [], 0
    try:
        import concurrent.futures as _cf
        import multiprocessing as _mp
        ctx = _mp.get_context("spawn")
        with _cf.ProcessPoolExecutor(max_workers=workers, mp_context=ctx,
                                     initializer=_mp_worker_init) as ex:
            futs = {ex.submit(worker, c): len(c) for c in chunks}
            for f in _cf.as_completed(futs):
                done += futs[f]
                try:
                    outs.append(f.result())
                except Exception:
                    pass
                if on_progress:
                    try:
                        on_progress(done)
                    except Exception:
                        pass
    except Exception as e:
        note("并行处理不可用（%r），改用单进程（会慢十几秒）" % (e,))
        return [worker(items)]
    return outs


def _parse_guns_parallel(rels, on_progress=None, pkg=None):
    """纯 CPU 的 blk 解析 → 进程池并行（线程池无效：construct 是纯 Python，GIL 锁死）。

    任何异常（子进程起不来 / 内存不足 / 打包成 exe）都自动退回单进程：宁慢不崩。
    返回 {rel: [记录]}；子进程大面积失败时单进程补全，绝不少数据。

    归档被游戏独占（_archive_readable() 为假）时子进程必然全部 `PermissionError`，
    这时直接走单进程 + pkg（主进程内存映像），不再白起一堆子进程。
    """
    if not rels:
        return {}
    n = len(rels)
    if not _archive_readable():
        note("归档暂时读不了（游戏运行中？）→ 单进程用内存映像解析 %d 份炮文件" % n)
        return _parse_guns_serial(rels, on_progress, pkg)
    out = {}
    for part in _pool_map(_mp_parse_guns, rels, on_progress):
        if isinstance(part, dict):
            out.update(part)
    if len(out) < n * 0.8:
        miss = [r for r in rels if r not in out]
        note("并行解析只拿到 %d/%d 份，单进程补全 %d 份" % (len(out), n, len(miss)))
        out.update(_parse_guns_serial(miss, None, pkg))
    return out


def _mp_scan_field_options(rels):
    """子进程：扫一批武器 blk，收集 bulletType / explosiveType 取值。"""
    pk = _WORKER_PKG
    if pk is None:
        _mp_worker_init()
        pk = _WORKER_PKG
    bt, et = set(), set()
    if pk is None:
        return (sorted(bt), sorted(et))
    for rel in rels:
        try:
            t = W.dec(pk.raw(rel), pk.arch)
        except Exception:
            continue
        _collect_field_options(t, bt, et)
    return (sorted(bt), sorted(et))


def _collect_field_options(t, bt, et):
    """从一个武器 blk 树里收集弹种 / 装药取值（纯函数，子进程与主进程共用）。"""
    for k in t.keys():
        node = W.first(t, k)
        if not isinstance(node, dict):
            continue
        bl = node.get(W.Name.of("bullet"))
        if bl is not None:
            for bn in (list(bl) if isinstance(bl, (list, tuple)) else [bl]):
                if isinstance(bn, dict):
                    v = W.gvt(bn, "bulletType")
                    if v:
                        bt.add(v)
                    v = W.gvt(bn, "explosiveType")
                    if v:
                        et.add(v)
        r = W.first(node, "rocket")
        if isinstance(r, dict):
            v = W.gvt(r, "bulletType")
            if v:
                bt.add(v)
            v = W.gvt(r, "explosiveType")
            if v:
                et.add(v)
        b = W.first(node, "bomb")
        if isinstance(b, dict):
            v = W.gvt(b, "bulletType")
            if v:
                bt.add(v)
            v = W.gvt(b, "explosiveType")
            if v:
                et.add(v)
        # 顶层 rocket / bomb 块（导弹/炸弹的 rocketGun/bombGun 结构）
        if str(k).lower() in ("rocket", "bomb"):
            v = W.gvt(node, "bulletType")
            if v:
                bt.add(v)
            v = W.gvt(node, "explosiveType")
            if v:
                et.add(v)
    return bt, et


def _load_catalog():
    """懒加载 data/unit-catalog.json → {id_lower: {country, class, rankType, shopGroup}}。"""
    global _CATALOG
    if _CATALOG is None:
        try:
            uc = json.loads((W.GAME / "data/unit-catalog.json")
                            .read_text(encoding="utf-8-sig"))
            _CATALOG = {str(k).lower(): v for k, v in (uc.get("units") or {}).items()
                        if isinstance(v, dict)}
        except Exception:
            _CATALOG = {}
    return _CATALOG


CATALOG_FILE = "data/unit-catalog.json"


_CATALOG_ORIG = None


def _catalog_invalidate():
    """catalog 文件被直接改过 → 丢掉内存缓存（下次 _load_catalog 重读）。"""
    global _CATALOG, _CATALOG_ORIG
    _CATALOG = None
    _CATALOG_ORIG = None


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


# ================================================================ 挂载预设编组（wpcost/weapons）
# 预设编组就是 wpcost 里的普通节点（**不需要动飞机 blk**）：
#   wpcost/<unit>/weapons/<编组名> = {
#       image               = !#ui/gameuiskin#pilons.avif     （Str，卡片图标）
#       hasCountermeasures  = true                            （Bool，沿用该机默认编组）
#       mass_per_sec        = Float(28.28)                    （沿用该机默认编组）
#       weaponmask          = Int(10)                         （见下面的规则）
#       sum_weapons { <弹药key> = Int(数量) … }
#   }
# weaponmask 规则（实测全库 903 台 / 10265 个编组，100% 成立）：
#   编组 mask = OR(该编组 sum_weapons 里每种弹药的 weaponmask) | 机型固定位
#   机型固定位 = 该机**所有预设编组** weaponmask 的 AND（固定的机炮/内置挂架位）
#   —— 注意不能用「默认编组的 mask」：MiG-23 默认编组是 130，但它的火箭/炸弹编组只要 2 位，
#      全库用默认编组当固定位会有 2360/10265 个编组对不上；用 AND 是 0 个对不上。
# 同层里 isWeaponForCustomSlot=true 的条目是「可挂弹药」（自带单 bit mask），不是编组；
# custom_presets 是自定义挂点槽位，也不是编组。
PRESET_IMAGE = "!#ui/gameuiskin#pilons.avif"


_PRESET_NAME_RE = re.compile(r"^[A-Za-z0-9_.\-]{1,80}$")


# 从默认编组 deepcopy 出来时要剥掉的「具体挂载」字段（新编组是空挂载，不该继承统计值）
_PRESET_STRIP = ("weaponDamage", "totalBombCount", "totalBombRocketMass", "totalNapalmBombMass",
                 "reqModification", "value", "maxCount", "validIfBought", "aamGuidanceType",
                 "isWeaponForCustomSlot")


def _preset_weapons(node):
    """wpcost/<unit>/weapons 节点（不是的话返回 None）。"""
    ws = W.first(node, "weapons") if isinstance(node, dict) else None
    return ws if isinstance(ws, dict) else None


def _preset_is_group(ws, name):
    """weapons 下的某个条目是不是「预设编组」：不是可挂弹药、也不是 custom_presets。"""
    if not isinstance(ws, dict) or not name:
        return False
    n = W.first(ws, name)
    if not isinstance(n, dict):
        return False
    if str(name).lower() == "custom_presets":
        return False
    if bool(W.gv(n, "isWeaponForCustomSlot")):
        return False          # 这是「可挂弹药」条目
    return True


def _preset_groups(ws):
    """该机所有预设编组名（不含弹药条目 / custom_presets）。"""
    return [str(k) for k in (ws.keys() if isinstance(ws, dict) else [])
            if _preset_is_group(ws, str(k))]


def _preset_ammo_masks(ws):
    """{弹药key: 单 bit weaponmask}，只含 isWeaponForCustomSlot=true 的条目。"""
    out = {}
    for k in (ws.keys() if isinstance(ws, dict) else []):
        n = W.first(ws, str(k))
        if isinstance(n, dict) and bool(W.gv(n, "isWeaponForCustomSlot")):
            m = W.gv(n, "weaponmask")
            if m is not None:
                try:
                    out[str(k)] = int(m)
                except Exception:
                    pass
    return out


def _ammo_key_from_blk(path):
    """武器 blk 路径 → wpcost 弹药 key（`<父目录小写>_<文件名小写>`）。

    前端综合图 / 展开视图的 ＋/－ 传的是 blk（gamedata/weapons/rocketguns/xxx.blk），
    后端 wpcost 的弹药 key 是 rocketguns_xxx —— 这里做一次换算，两边都能用。
    """
    p = str(path or "").replace("\\", "/").strip().lower()
    if not p:
        return ""
    parts = [x for x in p.split("/") if x]
    if len(parts) < 2 or not parts[-1].endswith(".blk"):
        return ""
    return parts[-2] + "_" + parts[-1][:-4]


def _preset_default_group(ws, unit):
    """找「机型默认编组」名（只用来当*新建模板*和*删保护*，不用于算 mask）。

    顺序：① `<unit>_default` ② 唯一的 `*_default` ③ mask 最小的 `*_default`
          （a_10c 有 4 个 *_default，真正的默认编组 mask 最小）④ mask 最小的编组。
    """
    names = _preset_groups(ws)
    if not names:
        return None
    low = str(unit or "").lower()
    for n in names:
        if n.lower() == low + "_default":
            return n
    defs = [n for n in names if n.lower().endswith("_default")]
    if len(defs) == 1:
        return defs[0]
    pool = defs or names
    def mask_of(n):
        m = W.gv(W.first(ws, n), "weaponmask")
        return int(m) if m is not None else 1 << 30
    return sorted(pool, key=mask_of)[0]


def _preset_base_mask(ws, unit=None, exclude=None):
    """机型**固定位** = 所有预设编组 weaponmask 的 AND。

    实测依据（全库 903 台 / 10265 个编组）：`mask == OR(自身 sum 弹药 mask) | AND(全部编组)`
    **100% 成立**；而用「默认编组的 mask」当固定位有 2360 个不一致
    （例：MiG-23 默认编组 mask=130，但它的火箭/炸弹编组只要 2 位；
    `nt_a_6e_tram` 默认 648，AND 是 0）。所以固定位必须用 AND，不能用默认编组。

    exclude：正在改的那个编组要排除（它自己的新 mask 还没定，不能拿旧值参与）。
    """
    base = None
    others = [g for g in _preset_groups(ws) if not (exclude and g == exclude)]
    for g in others:
        m = W.gv(W.first(ws, g), "weaponmask")
        if m is None:
            continue
        base = int(m) if base is None else (base & int(m))
    if base is None:
        # 没有「其它编组」可参考（只有它自己 / 没有任何编组）→ 退化用全部编组的 AND
        for g in _preset_groups(ws):
            m = W.gv(W.first(ws, g), "weaponmask")
            if m is None:
                continue
            base = int(m) if base is None else (base & int(m))
    return base or 0


def _preset_sum_weapons_template(ws, exclude=None):
    """找一个真实的 sum_weapons 节点当模板（新块必须 deepcopy 真节点：裸 {} 会被
    序列化器静默丢弃 —— 已用 W.roundtrip_diffs 实测复现/规避）。"""
    for g in _preset_groups(ws):
        if exclude and g == exclude:
            continue
        sw = W.first(W.first(ws, g), "sum_weapons")
        if isinstance(sw, dict):
            return sw
    return None


def _preset_new_sum_weapons(ws, exclude=None):
    """新建一个**空** sum_weapons（deepcopy 真实节点后清空；没有模板时返回 None）。"""
    tpl = _preset_sum_weapons_template(ws, exclude)
    if tpl is None:
        return None
    sw = copy.deepcopy(tpl)
    for k in [k for k in sw.keys()]:
        sw.pop(Name.of(str(k)), None)
    return sw


def _preset_mask_of(ws, name, ammo_masks, base):
    """按 sum_weapons 里剩余弹药重算 mask = OR(剩余弹药 mask) | 基础位。"""
    node = W.first(ws, name)
    sw = W.first(node, "sum_weapons") if isinstance(node, dict) else None
    mask = base
    if isinstance(sw, dict):
        for k in sw.keys():
            mask |= ammo_masks.get(str(k), 0)
    return mask


def _preset_validate_name(ws, name):
    """新编组名校验：格式合法 + 不与已有条目重名（含弹药 / custom_presets / 大小写变体）。"""
    name = str(name or "").strip()
    if not name:
        raise KeyError("缺少编组名")
    if not _PRESET_NAME_RE.match(name):
        raise ValueError("编组名只能含字母/数字/下划线/点/连字符，且不超过 80 字符：%s" % name)
    low = name.lower()
    if low == "custom_presets":
        raise KeyError("custom_presets 是自定义挂点槽位，不能当编组名")
    if low.endswith("_default"):
        raise KeyError("编组名不能以 _default 结尾（和机型默认编组混淆，且删保护会认错）：%s" % name)
    for k in (ws.keys() if isinstance(ws, dict) else []):
        if str(k).lower() == low:
            raise KeyError("weapons 里已有同名条目（弹药或编组），不能覆盖：%s" % name)
    return name


# ---------------------------------------------------------------- 预设编组的「主定义」在飞机 blk
# 实测 A-10A：
#   gamedata/flightmodels/<unit>.blk → weapon_presets { preset { name, blk } … }（21 条）
#   blk 字段名是 gamedata/flightModels/weaponPresets/<name>.blk（**F/P 大写**，归档成员本身是小写）
#   预设文件内容：空编组 = 0 键（同 empty.blk）；有挂载 = 多个 Weapon { slot=Int, preset=Str }
#     slot = WeaponSlots/WeaponSlot[index] 的 index，preset = 该挂点下的 WeaponPreset[name]
#   wpcost 的 weapons/<name> 只是经济/统计（见上一节）。少了 blk 这两处，游戏里根本看不到新编组。
PRESET_BLK_PREFIX = "gamedata/flightModels/weaponPresets/"   # 照抄原厂 preset 条目里的大小写


_PRESET_EMPTY_REL = "gamedata/flightmodels/weaponpresets/empty.blk"


def _preset_blk_dir(utree):
    """该机 preset 条目里 blk 的目录前缀（大小写照抄原厂）；拿不到再用常量。"""
    for p in W.all_of(W.first(utree, "weapon_presets"), "preset"):
        b = W.gvt(p, "blk") or ""
        if "/" in b:
            return b.rsplit("/", 1)[0] + "/"
    return PRESET_BLK_PREFIX


def _preset_entries(utree):
    """blk weapon_presets 下的 preset 节点列表。"""
    return [p for p in W.all_of(W.first(utree, "weapon_presets"), "preset") if isinstance(p, dict)]


def _preset_entry_by_name(utree, name):
    for p in _preset_entries(utree):
        if str(W.gvt(p, "name") or "") == str(name):
            return p
    return None


def _preset_weapon_template(aces, utree):
    """找一个真实的 `Weapon{slot,preset}` 节点当模板（新块必须 deepcopy 真节点）。"""
    order = []
    for p in _preset_entries(utree):
        b = W.gvt(p, "blk") or ""
        if b:
            order.append(b)                      # 条目里写的路径
            order.append(_preset_blk_dir(utree) + (W.gvt(p, "name") or "") + ".blk")
    seen = set()
    for rel in order:
        low = rel.lower()
        if not rel or low in seen:
            continue
        seen.add(low)
        try:
            t = aces.load(rel)
        except Exception:
            continue
        ws = W.all_of(t, "Weapon")
        if ws and isinstance(ws[0], dict):
            return ws[0]
    for p in aces.paths():                       # 退化：随便一个 weaponpresets 文件里的 Weapon
        low = p.lower()
        if "/weaponpresets/" not in low or not low.endswith(".blk"):
            continue
        try:
            t = aces.load(p)
        except Exception:
            continue
        ws = W.all_of(t, "Weapon")
        if ws and isinstance(ws[0], dict):
            return ws[0]
    return None


def _preset_new_weapon(template, slot, preset):
    """deepcopy 一个真实 Weapon 后只留 slot/preset 两个字段。"""
    node = copy.deepcopy(template)
    for k in [k for k in node.keys()]:
        if str(k) not in ("slot", "preset"):
            node.pop(Name.of(str(k)), None)
    W.set_int(node, "slot", int(slot))
    W.set_str(node, "preset", str(preset))
    return node


def _preset_weapon_match(node, slot, preset):
    return (W.num_plain(W.gv(node, "slot")), str(W.gvt(node, "preset") or "")) == (int(slot), str(preset))


def _preset_empty_tree(aces, utree):
    """空预设文件的树：deepcopy 真实的 empty.blk（裸 {} 连序列化都过不了：
    serialize_fat 会 AttributeError: 'dict' object has no attribute 'names'）。"""
    cands = [_preset_blk_dir(utree) + "empty.blk", _PRESET_EMPTY_REL]
    for rel in cands:
        try:
            return copy.deepcopy(aces.load(rel))
        except Exception:
            continue
    raise KeyError("找不到 weaponPresets/empty.blk，无法新建空预设文件")


def _preset_slot_valid(utree, slot, preset):
    """(slot, preset) 是否是该机 WeaponSlots 里的合法组合。

    WeaponSlots 不存在的旧机型返回 True（不做校验）；存在但查不到 → False。
    """
    slots = W.all_of(W.first(utree, "WeaponSlots"), "WeaponSlot")
    if not slots:
        return True
    for s in slots:
        if not isinstance(s, dict):
            continue
        if W.num_plain(W.gv(s, "index")) != int(slot):
            continue
        for wp in W.all_of(s, "WeaponPreset"):
            if isinstance(wp, dict) and str(W.gvt(wp, "name") or "") == str(preset):
                return True
        return False
    return False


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

    _CATALOG = None            # 写回后缓存作废，下次读重新解析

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
    _CATALOG = None
    return {"added": True, "key": new_id}


def country_of(uid):
    """载具国别：无歧义海军前缀优先（catalog 部分舰船国别写错），其次 unit-catalog 权威国别，
    再其次 ID 前缀（坦克/舰船），再其次其他国家。"""
    low = uid.lower()
    # 无歧义海军前缀（USS/IJN/HMS/Ital）优先于 catalog——catalog 里 ijn_cv_hiryu 被错写成 country_germany
    for pre, cn in NAVY_PREFIX:
        if low.startswith(pre):
            return cn
    cat = _load_catalog().get(low)
    if cat:
        cn = COUNTRY_CN.get(str(cat.get("country")))
        if cn:
            return cn
    for pre, cn in COUNTRY:
        if low.startswith(pre):
            return cn
    return "其他国家"


def cls_of_type(ty):
    ty = str(ty or "")
    if ty in TYPE_CN:
        return TYPE_CN[ty]
    return ty[4:] if ty.startswith("type") else "其他"


def _cls_from_catalog(uid):
    cat = _load_catalog().get(uid.lower())
    if not cat:
        return None
    return EXP_CLASS_CN.get(str(cat.get("class")))


# ---------------------------------------------------------------- 图鉴数据 unittags（P0-1 / P0-2）
# char/config/unittags.blk：每台一张卡（2.61 就有，3604 条；以前工具完全没用过）
#   "f_35a" { "type":t="aircraft"  "hangar_place":t="aircraft"
#             "operatorCountry":t="country_usa_modern"  "releaseDate":t="2026-12-15 00:00:00"
#             "tags" { country_usa air type_fighter type_jet_fighter … }
#             "Shop" { maxSpeed / climbSpeed / turnTime … } }
# 价值：**新载具还没进 catalog 时，这里照样有类别标签和发布日**，用来
#   1) 补舰船类别（P0-2：PCE-842 / Mark VI / Marder / TK-1003 都不在 catalog、id 也没关键词）
#   2) 补国别（文件名前缀和 catalog 都查不到时，用 operatorCountry / country_* 标签）
#   3) 标「新载具」（releaseDate 距今 ≤ NEW_UNIT_DAYS 天，含未来日期）
# 顺序 = 优先级：先具体船型，最后才是泛化的 type_boat。
UNITTAG_TYPE_CN = (
    ("type_submarine", "潜艇", "ship"),
    ("type_submarine_chaser", "猎潜艇", "boat"),
    ("type_aircraft_carrier", "航空母舰", "ship"),
    ("type_battleship", "战列舰", "ship"),
    ("type_battlecruiser", "战列巡洋舰", "ship"),
    ("type_heavy_cruiser", "重巡洋舰", "ship"),
    ("type_light_cruiser", "轻巡洋舰", "ship"),
    ("type_cruiser", "巡洋舰", "ship"),
    ("type_destroyer", "驱逐舰", "ship"),
    ("type_frigate", "护卫舰", "ship"),
    ("type_torpedo_gun_boat", "鱼雷炮艇", "boat"),
    ("type_torpedo_boat", "鱼雷艇", "boat"),
    ("type_gun_boat", "炮艇", "boat"),
    ("type_minesweeper", "扫雷舰", "boat"),
    ("type_minelayer", "布雷舰", "boat"),
    ("type_landing_craft", "登陆艇", "boat"),
    ("type_heavy_boat", "重型快艇", "boat"),
    ("type_boat", "快艇", "boat"),
)


NEW_UNIT_DAYS = 60            # 发布日在此天数内（含未来）→ 列表里标「新」


def _unittag_classify(utt):
    """unittags 一条 → (中文类别, 水域) 或 None。只给 ship_classify 兜底用。"""
    if not isinstance(utt, dict):
        return None
    low = {str(t).lower() for t in (utt.get("tags") or ())}
    for tag, cn, water in UNITTAG_TYPE_CN:
        if tag in low:
            return cn, water
    return None


def _unittag_country(utt):
    """unittags 一条 → 中文国别 或 None（operatorCountry 优先，其次 country_* 标签）。"""
    if not isinstance(utt, dict):
        return None
    cands = [utt.get("operator") or ""] + list(utt.get("tags") or ())
    for raw in cands:
        low = str(raw or "").lower()
        if not low:
            continue
        for cid, cn in COUNTRY_CN.items():
            if low == cid or low.startswith(cid + "_"):
                return cn
    return None


def _unittag_ts(s):
    try:
        return time.mktime(time.strptime(str(s or "")[:19], "%Y-%m-%d %H:%M:%S"))
    except Exception:
        return None


def _is_new_unit(utt):
    """发布日在最近 NEW_UNIT_DAYS 天内（含未来日期，dev 会提前放数据）→ 标「新」。"""
    ts = _unittag_ts((utt or {}).get("releaseDate"))
    if ts is None:
        return False
    return ts >= time.time() - NEW_UNIT_DAYS * 86400


# ---------------------------------------------------------------- 潜艇判定（P0-1）
# 权威标记在 unit blk 里：`subclass=warShip` + `type=typeSubmarine` / `isSubmarine=true`
# （实测 germ_sub_type_7 / germ_sub_type_21 / us_sub_tang 全有）。
# **不能只看 catalog**：catalog 把 germ_sub_type_7 的 class 写成 exp_destroyer，旧逻辑
# 「先查 catalog → EXP_CLASS_CN[exp_destroyer]」把整条潜艇线判成「驱逐舰」。
# **也不能只看 ID**：us_*_sub_chaser（猎潜艇）这类 id 含 sub 但不是潜艇。
# 性能：给 700+ 艘船每台解一次 blk 会让开机的载具索引多花十几秒（Package 归档锁 ~16ms/次），
# 所以先用 ID 里的 "sub" 收窄候选（WT 现有潜艇 id 都含 sub），再读 blk 复核；
# blk 读不到时退回 ID 判定（不比旧逻辑差）。
SUB_ID_HINTS = ("sub",)


def _ship_blk_flags(aces, unit):
    """unit blk → (type_lower, isSubmarine)；读不到返回 (None, None)。"""
    if aces is None:
        return None, None
    try:
        rel = aces.resolve("gamedata/units/ships/%s.blk" % unit)
        if not rel:
            return None, None
        t = aces.load(rel)
        return str(W.gvt(t, "type") or "").lower(), W.gv(t, "isSubmarine")
    except Exception:
        return None, None


def unit_is_submarine(unit, aces=None):
    """该舰是不是潜艇 → True / False / None（None=没证据，交回原 catalog/关键字逻辑）。

    结果缓存在「归档句柄」上（`aces._sub_flags`）：装机/回滚后 Package 重开，缓存自然失效，
    不会把旧容器的结论留在内存里。
    """
    low = str(unit or "").lower()
    if not low or not any(h in low for h in SUB_ID_HINTS):
        return None
    cache = getattr(aces, "_sub_flags", None)
    if isinstance(cache, dict) and low in cache:
        return cache[low]
    ty, issub = _ship_blk_flags(aces, low)
    if ty is not None:
        verdict = ty == "typesubmarine" or bool(issub)
    else:
        verdict = "sub" in low      # blk 读不到：ID 兜底
    if aces is not None and not isinstance(cache, dict):
        try:
            aces._sub_flags = cache = {}
        except Exception:
            cache = None
    if isinstance(cache, dict):
        cache[low] = verdict
    return verdict


def ship_classify(uid, cat=None, aces=None, unittags=None):
    """舰船 → (中文类别, 水域)。水域：远洋/绿水/None（道具无水域）。

    catalog 的 rankType（Ship/Boat）是权威水域；老格式舰（不在 catalog）靠 ID 关键字。
    **潜艇单独判**（unit_is_submarine：blk 的 type=typeSubmarine / isSubmarine=true 优先），
    因为 catalog 的 class 对潜艇是错的（exp_destroyer）；水域沿用原逻辑，不动树位置。
    **最后兜底走 unittags 的类别标签**（2.62：PCE-842 / Mark VI / Marder / TK-1003 这类新舰
    不在 catalog、id 也没有 gun_boat/destroyer 关键词，以前一律显示「其他」）。
    """
    low = uid.lower()
    if cat is None:
        cat = _load_catalog().get(low)
    is_sub = unit_is_submarine(uid, aces)
    if cat:
        rt = str(cat.get("rankType"))
        if rt == "Ship":
            if is_sub:
                return "潜艇", "远洋"
            for kw, cn in SHIP_OCEAN_KW:
                if kw in low:
                    return cn, "远洋"
            return EXP_CLASS_CN.get(str(cat.get("class")), "舰船"), "远洋"
        if rt == "Boat":
            if is_sub:
                return "潜艇", "绿水"
            for kw, cn in SHIP_COASTAL_KW:
                if kw in low:
                    return cn, "绿水"
            return EXP_CLASS_CN.get(str(cat.get("class")), "快艇"), "绿水"
    # 不在 catalog（老格式舰 / 道具）：ID 关键字
    for kw, cn in SHIP_OCEAN_KW:
        if kw in low:
            return ("潜艇" if is_sub else cn), "远洋"
    for kw, cn in SHIP_COASTAL_KW:
        if kw in low:
            return ("潜艇" if is_sub else cn), "绿水"
    # 兜底：unittags 的类别标签（新舰）
    hit = _unittag_classify(unittags)
    if hit:
        return hit
    if is_sub:
        return "潜艇", None
    return "其他", None


def _air_section(name):
    """飞机材质组分到页签分区：armor（装甲/防护）/ skin（蒙皮/结构）/ other。"""
    n = str(name).lower()
    if n.startswith(("armor", "steel", "glass", "protected", "kevlar", "boron",
                     "graphite", "ceramic", "composite", "titan", "aramid", "alum")):
        return "armor"
    if n.startswith(("dural", "c_dural", "c_wood", "c_percal", "wood", "percal")):
        return "skin"
    return "other"


# ================================================================ 游戏文件补丁工具
# 用途：把 mod 机制开关 / 权限自愈补丁**按特征行或 AST 定位**插进游戏自己的 Python 文件。
# 纪律（吸取玩家补丁包的教训）：绝不整文件覆盖；打补丁前备份 .bak-wttool；写盘前先语法编译；
# 关闭时只反向移除本工具插入的片段（游戏文件若被官方更新过，也不会被旧备份覆盖回退）。

def _read_text_file(path):
    """读文本并保留 BOM / 换行风格，供打补丁后原样写回。"""
    raw = Path(path).read_bytes()
    bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw[3:].decode("utf-8") if bom else raw.decode("utf-8")
    return text, bom, ("\r\n" if "\r\n" in text else "\n")


def _write_bytes_atomic(path, data):
    path = Path(path)
    tmp = path.with_name(path.name + ".wt-tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)
    return path


def _write_text_atomic(path, text, bom=False, newline="\n"):
    text = text.replace("\r\n", "\n")
    if newline == "\r\n":
        text = text.replace("\n", "\r\n")
    data = text.encode("utf-8")
    if bom:
        data = b"\xef\xbb\xbf" + data
    return _write_bytes_atomic(path, data)


def _backup_once(path, suffix="wttool"):
    """首次打补丁前备份原文件；已有同名备份就不覆盖（保住最初那份原始版本）。"""
    path = Path(path)
    bak = path.with_name(path.name + ".bak-" + suffix)
    if not bak.exists():
        shutil.copy2(path, bak)
    return bak


def _compile_check(text, path):
    compile(text, str(path), "exec")


def _patch_mechanics_key(text, key, value_text):
    """在 `MECHANICS = {...}` 字典里插入一项（AST 定位，兼容单行/多行写法）。

    返回 (新文本, 是否真的改动)；已经存在该键则原样返回（幂等）。
    """
    if key in text:
        return text, False
    import ast
    tree = ast.parse(text)
    starts = [0]
    for line in text.splitlines(keepends=True):
        starts.append(starts[-1] + len(line))
    for node in ast.walk(tree):
        if (isinstance(node, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id == "MECHANICS" for t in node.targets)
                and isinstance(node.value, ast.Dict)):
            d = node.value
            if d.end_lineno is None:
                continue
            end_abs = starts[d.end_lineno - 1] + d.end_col_offset
            if end_abs <= 0 or text[end_abs - 1:end_abs] != "}":
                continue
            prev = text[:end_abs - 1].rstrip()[-1:]
            piece = ('"%s": %s' % (key, value_text)) if prev == "," else (', "%s": %s' % (key, value_text))
            return text[:end_abs - 1] + piece + text[end_abs - 1:], True
    raise ValueError("找不到 MECHANICS = {...} 定义（游戏 backend 版本不同？）")


def _unpatch_mechanics_key(text, key, value_text):
    """移除本工具插入的那一项；找不到就原样返回。"""
    if key not in text:
        return text
    for piece in (', "%s": %s' % (key, value_text),
                  '"%s": %s' % (key, value_text),
                  ',"%s": %s' % (key, value_text)):
        if piece in text:
            return text.replace(piece, "", 1)
    return text


_DYN_BR_MARK = "# [WT-TOOL-NOLOADOUTBR]"


_DYN_BR_BLOCK = (
    "    # [WT-TOOL-NOLOADOUTBR] 离线 mod 机制 allowOverBattleRatingLoadout 打开时直接放行；\n"
    "    # 关掉开关后本段会被移除，原版「挂载超过动态权重」校验完全恢复。\n"
    "    _mod_rules = active.get(\"modRules\") if isinstance(active, dict) else None\n"
    "    if isinstance(_mod_rules, dict) and _mod_rules.get(\"allowOverBattleRatingLoadout\"):\n"
    "        return\n"
)


def _patch_validate_loadout(text):
    """在 dynamic_battle_ratings.validate_loadout() 开头插入机制开关放行（幂等）。"""
    if _DYN_BR_MARK in text:
        return text, False
    m = re.search(r"(?m)^def validate_loadout\([^)]*\):[^\n]*\n", text)
    if not m:
        raise ValueError("找不到 validate_loadout() 定义（游戏 backend 版本不同？）")
    return text[:m.end()] + _DYN_BR_BLOCK + text[m.end():], True


def _unpatch_validate_loadout(text):
    pattern = re.compile(
        r"(?m)^[ \t]*# \[WT-TOOL-NOLOADOUTBR\][^\n]*\n"
        r"[ \t]*# [^\n]*\n"
        r"[ \t]*_mod_rules = [^\n]*\n"
        r"[ \t]*if isinstance\(_mod_rules, dict\)[^\n]*\n"
        r"[ \t]*return\n")
    return pattern.sub("", text, count=1)


_ACES_ACL_MARK = "# [WT-TOOL-ACESACL]"


_ACES_ACL_FUNC = '''# [WT-TOOL-ACESACL] 资源包重建后把 aces 权限修回「普通用户可读」，避免工具打不开。
# 由 WT 改模工具注入：只处理 client/aces.vromfs.bin 与 data/client-base/<版本>/aces.vromfs.bin；
# 不需要本补丁时，删掉本函数与 commit() 里的调用即可（或用工具设置页「还原」）。
def _repair_aces_acl(project, target):
    import subprocess
    from pathlib import Path
    files = [Path(target)]
    try:
        files += sorted((Path(project) / 'data' / 'client-base').glob('*/aces.vromfs.bin'))
    except Exception:
        pass
    flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)

    def run(*args):
        try:
            return subprocess.run(list(args), capture_output=True, creationflags=flags)
        except Exception:
            return None

    def readable(path):
        try:
            with open(path, 'rb') as stream:
                stream.read(16)
            return True
        except OSError:
            return False

    result = {}
    for path in files:
        name = str(path)
        try:
            if readable(path):
                result[name] = 'readable'
                continue
            # 先试「只补读权限」：不动所有者，最不容易误伤
            run('icacls', name, '/grant', '*S-1-5-32-545:(RX)', '*S-1-5-11:(M)')
            if readable(path):
                result[name] = 'granted'
                continue
            # 权限不足（文件归管理员/SYSTEM）才拿回所有权再按父目录重置
            run('takeown', '/F', name, '/A')
            run('icacls', name, '/reset')
            run('icacls', name, '/grant', '*S-1-5-32-545:(RX)', '*S-1-5-11:(M)')
            result[name] = 'reset' if readable(path) else 'failed'
        except Exception as exc:
            result[name] = 'error: %s' % exc
    return result


'''


def _patch_rebuild_aces_acl(text):
    """给 tools/rebuild_mod_resources.py 注入 aces 权限自愈（幂等，特征行定位）。"""
    if _ACES_ACL_MARK in text:
        return text, False
    m = re.search(r"(?m)^def rebuild\(", text)
    if not m:
        raise ValueError("找不到 def rebuild(...)（游戏 tools 版本不同？）")
    insert_at = m.start()
    text = text[:insert_at] + _ACES_ACL_FUNC + text[insert_at:]
    anchor = "raise ValueError('Committed mod resources failed verification')"
    idx = text.find(anchor)
    if idx < 0:
        raise ValueError("找不到资源替换校验行（游戏 tools 版本不同？）")
    line_end = text.find("\n", idx) + 1
    call = ("        try:\n"
            "            _repair_aces_acl(project, target)\n"
            "        except Exception:\n"
            "            pass\n")
    return text[:line_end] + call + text[line_end:], True


def _unpatch_rebuild_aces_acl(text):
    text = re.sub(
        r"(?m)^        try:\n            _repair_aces_acl\(project, target\)\n"
        r"        except Exception:\n            pass\n", "", text, count=1)
    m = re.search(r"(?ms)^# \[WT-TOOL-ACESACL\].*?(?=^def rebuild\()", text)
    if m:
        text = text[:m.start()] + text[m.end():]
    return text


def _acl_readable(path):
    try:
        with Path(path).open("rb") as stream:
            stream.read(16)
        return True
    except OSError:
        return False


def _acl_run(*args):
    try:
        return subprocess.run(list(args), capture_output=True, text=True,
                              encoding="utf-8", errors="replace",
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception:
        return None


def repair_acl_files(files):
    """只给传入的 aces 文件补回「普通用户可读」，不碰其它文件。

    顺序：能读 → 跳过；否则先只补读权限（icacls /grant，不改所有者）；
    仍不可读才 takeown + icacls /reset + 补权限。任何失败都不抛异常。
    """
    out = {}
    for path in files:
        p = Path(path)
        name = str(p)
        if not p.is_file():
            out[name] = "missing"
            continue
        if _acl_readable(p):
            out[name] = "readable"
            continue
        _acl_run("icacls", name, "/grant", "*S-1-5-32-545:(RX)", "*S-1-5-11:(M)")
        if _acl_readable(p):
            out[name] = "granted"
            continue
        _acl_run("takeown", "/F", name, "/A")
        _acl_run("icacls", name, "/reset")
        _acl_run("icacls", name, "/grant", "*S-1-5-32-545:(RX)", "*S-1-5-11:(M)")
        out[name] = "reset" if _acl_readable(p) else "failed"
    return out


# ------------------------------------------------------------------ 待改动明细的小工具
_MISS = object()


def _p_field(tokens):
    """tokens → 人看的段落/字段路径：Engine0/Power、WeaponSlots/WeaponSlot[2]/WeaponPreset[1]。"""
    parts = []
    for k, i, show in tokens or []:
        parts.append("%s[%d]" % (k, i) if show else str(k))
    return "/".join(parts)


def _p_rid(container, act, row):
    """一条改动的稳定 id（前端只传 id，服务端自己按缓存里的 tokens 定位）。"""
    return "%s|%s|%s" % (container, act, row.get("field") or "")


def _p_public_row(row):
    out = {k: v for k, v in row.items() if not k.startswith("_") and k != "tokens"}
    out["id"] = _p_rid(row.get("container"), row.get("path"), row)
    return out


def _p_plain(v):
    """blk 值 → JSON 可显示的普通值（Float/Int/Bool/Str/Name/Vector 全覆盖）。"""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float):
        f = float(v)
        return int(f) if f.is_integer() and abs(f) < 1e15 else round(f, 6)
    if isinstance(v, int):
        return int(v)
    if isinstance(v, (tuple, list)):
        return [_p_plain(x) for x in v]
    return str(v)


def _p_same(a, b):
    """两个 blk 值是否等价（Float 是 float 子类、Bool 是 int 子类、Vector 是 tuple）。"""
    if isinstance(a, dict) or isinstance(b, dict):
        return a is b
    if isinstance(a, bool) or isinstance(b, bool):
        return bool(a) == bool(b)
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return float(a) == float(b)
    if isinstance(a, (tuple, list)) or isinstance(b, (tuple, list)):
        if not (isinstance(a, (tuple, list)) and isinstance(b, (tuple, list))):
            return False
        return len(a) == len(b) and all(_p_same(x, y) for x, y in zip(a, b))
    return str(a) == str(b)


def _p_leaves(node, cap=20000):
    """段落里的标量叶子数（只用于「新增/删除段落（N 个字段）」的说明文字）。"""
    n = 0
    if isinstance(node, dict):
        for vals in node.values():
            for v in (vals if isinstance(vals, (list, tuple)) else [vals]):
                n += _p_leaves(v, cap) if isinstance(v, dict) else 1
                if n > cap:
                    return n
    return n


def _p_file_delta(old, new):
    """整文件改动：字节数 + 行增删（文本成员才有行数）。"""
    def as_bytes(x):
        if isinstance(x, (bytes, bytearray)):
            return bytes(x)
        return str(x).encode("utf-8")
    try:
        ob, nb = as_bytes(old), as_bytes(new)
    except Exception:
        return "已改动"
    note = "%d → %d 字节" % (len(ob), len(nb))
    try:
        ol = [x for x in ob.decode("utf-8").replace("\r\n", "\n").split("\n") if x.strip()]
        nl = [x for x in nb.decode("utf-8").replace("\r\n", "\n").split("\n") if x.strip()]
        if max(len(ol), len(nl)) > 200000:
            return note
        oc, nc = {}, {}
        for x in ol:
            oc[x] = oc.get(x, 0) + 1
        for x in nl:
            nc[x] = nc.get(x, 0) + 1
        add = sum(max(0, c - oc.get(k, 0)) for k, c in nc.items())
        rem = sum(max(0, c - nc.get(k, 0)) for k, c in oc.items())
        note += "，新增 %d 行 / 删除 %d 行" % (add, rem)
    except Exception:
        pass
    return note


# ------------------------------------------------------------------ 炸弹细分（铁炸弹 / 制导炸弹）
# 实测字段（扫 aces gamedata/weapons/bombguns/*.blk 477 份得出，不是猜的）：
#   bulletType      he_bomb / ke_bomb / heat_cluster_bomb / ''（集束弹在这里就写 heat_cluster_bomb）
#   guidanceType    '' / laser（激光） / optical（电视=optics） / sns（GPS/卫星）
#   guidance 块      laserSeeker / opticalSeeker / radarSeeker（有就是制导）
#   clusterMunition 集束弹（7 份）
#   isDepthCharge   深水炸弹（36 份；wtlib 按文件名把一部分归进「其他」，这里并回铁炸弹）
#   nuclearExplosionFx 核弹（5 份：cn_kb1_5kt / fr_an52_5kt_nt / su_rds4_5kt_nt / su_rn_28_nt / us_b61_5kt）
#   bombguns 目录里带 rocket 块 = 火箭助推炸弹（AASM/PGM/AGM-130 共 24 份）
BOMB_FLAG_CN = {"cluster": "集束弹", "rocket": "火箭助推", "nuke": "核弹", "depth": "深水炸弹"}


BOMB_FLAG_ORDER = ("cluster", "rocket", "nuke", "depth")


def _bomb_node(gun):
    """炸弹/制导炸弹的「真身」块：优先 bomb，其次 rocket（AASM/PGM 这类火箭助推炸弹）。"""
    b = W.first(gun, "bomb")
    if isinstance(b, dict):
        return b, "bomb"
    r = W.rocket_of(gun)
    if isinstance(r, dict):
        return r, "rocket"
    return None, ""


def _bomb_category(gun, rel, cat):
    """深水炸弹并入铁炸弹（wtlib 的 weapon_category 把它们归成 depth_charge/rocket/other）。

    注意：反潜深弹里有 5 条（bomb_de_375mm_erika 等）是 **rocket 节点** 不是 bomb 节点，
    按文件名会被归进「火箭」；这里按 isDepthCharge 字段统一并回炸弹。
    （2.61.0.65 起 wtlib 新增了 depth_charge 分类：舰船武器页/弹药卡片显示「深弹」，
      但玩家反馈过的「深水炸弹要能在炸弹目录里按深水炸弹筛出来」这条呈现方式不变，
      所以这里把 depth_charge 也并回 bomb。）
    """
    if cat in ("other", "rocket", "missile_agm", "depth_charge"):
        for node in (W.first(gun, "bomb"), W.rocket_of(gun)):
            if isinstance(node, dict) and bool(W.gv(node, "isDepthCharge")):
                return "bomb"
    return cat


def _bomb_class(gun, rel, cat):
    """炸弹条目 → (bombClass, bombFlags)。

    bombClass: "iron"（铁炸弹/自由落体）/ "guided"（制导炸弹）/ ""（不是炸弹）。
    判定沿用 wtlib.weapon_category 已算好的 cat（bomb ↔ guided_bomb），不另立一套标准；
    flags 只是「可选的更细标签」，不改变铁/制导的两分。
    """
    if cat not in ("bomb", "guided_bomb"):
        return "", []
    node, which = _bomb_node(gun)
    cls = "guided" if cat == "guided_bomb" else "iron"
    if node is None:
        return cls, []
    low = (rel or "").lower()
    flags = []
    bt = (W.gvt(node, "bulletType") or "").lower()
    if bt == "heat_cluster_bomb" or W.first(node, "clusterMunition") is not None:
        flags.append("cluster")
    if "/bombguns/" in low and isinstance(W.rocket_of(gun), dict):
        flags.append("rocket")
    if W.first(node, "nuclearExplosionFx") is not None:
        flags.append("nuke")
    if bool(W.gv(node, "isDepthCharge")) or bool(W.gv(W.rocket_of(gun) or {}, "isDepthCharge")):
        flags.append("depth")
    return cls, flags


_GAME_EXE_NAMES = ("aces.exe", "aces64.exe", "warthunder.exe", "warthunderoffline.exe")


def check_game_running():
    """游戏客户端是否在跑：官方版进程是 aces.exe，**离线版是 WarThunderOffline.exe**。
    结果：True / False / None（查询失败=未知）。"""
    # 注意：必须显式 encoding/errors —— tasklist 在中文/俄文 Windows 上输出本地代码页（GBK/CP1251），
    # 用 text=True 会按 UTF-8 解码 → subprocess 读取线程抛 UnicodeDecodeError、stderr 被丢弃。
    try:
        out = subprocess.run('tasklist /NH /FO CSV', shell=True,
                             capture_output=True, timeout=15,
                             encoding="utf-8", errors="replace").stdout or ""
        low = out.lower()
        if any(n in low for n in _GAME_EXE_NAMES):
            return True
    except Exception:
        return None
    try:   # 兜底：全量列表可能被截断，单独再查官方进程名
        out2 = subprocess.run('tasklist /FI "IMAGENAME eq aces.exe" /NH', shell=True,
                              capture_output=True, timeout=15,
                              encoding="utf-8", errors="replace").stdout
        return "aces.exe" in (out2 or "").lower()
    except Exception:
        return None


def check_other_python():
    """别的 python 进程会删共享 work 目录 → build 时 FileNotFoundError。"""
    try:
        out = subprocess.run('tasklist /FI "IMAGENAME eq python.exe" /NH', shell=True,
                             capture_output=True, timeout=15,
                             encoding="utf-8", errors="replace").stdout or ""
        n = sum(1 for ln in out.splitlines() if "python.exe" in ln.lower())
        return max(0, n - 1)          # 减去自己
    except Exception:
        return None


# ---------------------------------------------------------------- 一键启动游戏
GAME_EXE_CANDIDATES = ("WarThunderOffline.exe", "aces.exe",
                       "client/win64/aces.exe", "client/aces.exe")


GAME_PROC_NAMES = ("WarThunderOffline.exe", "aces.exe")


def _game_exe_path():
    """游戏启动器路径（找不到返回 None）。"""
    for rel in GAME_EXE_CANDIDATES:
        cand = Path(W.GAME) / rel
        if cand.is_file():
            return cand
    return None


def _proc_pid_by_name(image):
    """按镜像名找进程 pid（tasklist，参数列表调用，不用 shell）。"""
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq " + image, "/FO", "CSV", "/NH"],
                             capture_output=True, timeout=15, encoding="utf-8",
                             errors="replace",
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout or ""
    except Exception:
        return None
    for line in out.splitlines():
        low = line.lower()
        if not low.startswith('"' + image.lower() + '"'):
            continue
        parts = [p.strip('" ') for p in line.split('","')]
        for part in parts[1:]:
            if part.isdigit():
                return int(part)
    return None


def _game_running_pid():
    """游戏是否在跑：返回 (pid, image) 或 (None, None)。aces.exe / WarThunderOffline.exe 都算。"""
    for img in GAME_PROC_NAMES:
        pid = _proc_pid_by_name(img)
        if pid:
            return pid, img
    return None, None


def _bring_window_to_front(pid):
    """尽力把该进程的主窗口切到前台（失败返回 False，不影响「已在运行」的结论）。"""
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        found = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def _cb(hwnd, _lp):
            wpid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(wpid))
            if wpid.value == pid and user32.IsWindowVisible(hwnd):
                found.append(hwnd)
            return True

        user32.EnumWindows(_cb, 0)
        if not found:
            return False
        hwnd = found[0]
        user32.ShowWindow(hwnd, 9)          # SW_RESTORE
        user32.SetForegroundWindow(hwnd)
        return True
    except Exception:
        return False


def _aces_readable():
    """aces.vromfs.bin 当前用户是否可读（启动游戏前必须能读，否则游戏读不到资源）。"""
    try:
        with open(W.ACES, "rb") as f:
            f.read(16)
        return True
    except Exception:
        return False


def _try_fix_acl():
    """不可读时尝试修复：复用 fix_aces_acl.ps1（会自己请求管理员 UAC）。

    返回 {"tried": bool, "ok": bool, "detail": str}；不抛异常。
    """
    script = Path(TOOL_DIR) / "fix_aces_acl.ps1"
    if not script.is_file():
        return {"tried": False, "ok": False, "detail": "找不到 fix_aces_acl.ps1"}
    env = dict(os.environ)
    env["WT_NONINTERACTIVE"] = "1"
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
             "-File", str(script), "-NoPause"],
            capture_output=True, timeout=180, encoding="utf-8", errors="replace",
            env=env, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return {"tried": True, "ok": proc.returncode == 0,
                "detail": ((proc.stdout or "") + (proc.stderr or ""))[-800:]}
    except Exception as e:
        return {"tried": True, "ok": False, "detail": repr(e)}


# ---------------------------------------------------------------- 内联 favicon（P2-12）
# 以前 GET /favicon.ico 返回 404，每开一次页面控制台就报一条错。这里发一个极小的 SVG，
# 不占硬盘、不需要额外文件，长期缓存。
_FAVICON_SVG = (
    b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
    b'<rect width="64" height="64" rx="12" fill="#2b3a55"/>'
    b'<rect x="10" y="34" width="44" height="14" rx="3" fill="#8fb3d9"/>'
    b'<rect x="18" y="26" width="16" height="10" rx="2" fill="#8fb3d9"/>'
    b'<rect x="20" y="44" width="24" height="6" rx="3" fill="#5d7fa8"/>'
    b'<text x="32" y="60" font-family="Segoe UI,Arial" font-size="11" fill="#dbe7f5" '
    b'text-anchor="middle">WT</text></svg>'
)
