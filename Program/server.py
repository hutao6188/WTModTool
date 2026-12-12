"""WT 改模工具 —— 本地网页版服务端（端口 8850）。

启动（独立进程，不要占用终端）：
  Start-Process "<游戏目录>\\runtime\\python\\python.exe" -ArgumentList '"<工具目录>\\server.py"' -WindowStyle Hidden
然后浏览器打开 http://127.0.0.1:8850

设计要点
--------
* **启动秒开**：只打开三个 vromfs 容器（aces / char / lang），不整包解包。
  读某个成员时直接从归档里解压该成员 → 解码 blk → 进缓存（LRU）。
* **编辑只进内存**：所有改动挂在 `Package.edited` 上，点“安装”才整包解包、
  覆盖成员、重打包、digest 自检、备份、双写、改清单、跑七项完整性。
* **独立工作目录**：`<工具目录>\\.wttool-<tag>-<pid>-<时间戳>`，
  绝不用游戏的 `work/_bigmod`（别的脚本会把它删掉 → build 中途 FileNotFoundError）。
* **血泪规则**见 wtlib.py 顶部注释（原地改叶子 / deepcopy 新块 / bullet 是列表 …）。
"""
import sys, os, re, json, time, threading, traceback, subprocess, gzip, shutil, hashlib, copy, struct, math
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, unquote, parse_qs
from pathlib import Path

# ---------------------------------------------------------------- 日志编码兜底（必须在任何 print 之前）
# 载具名里可能出现 GBK 编不出来的字符（例如 ▀ U+2580、假名、西里尔…）。
# 只要 stdout 不是真控制台而是**管道/文件**（隐藏窗口重定向、cmd `> log`、Git Bash 管道、任务计划），
# print 就会抛 UnicodeEncodeError；而 boot 是在后台线程里跑的 → 线程直接终止 → ready 永远 false。
# 这里把两个标准流都改成 UTF-8 + replace：编不出来的字符变 ?，绝不再抛异常。
for _stream_name in ("stdout", "stderr"):
    _stream = getattr(sys, _stream_name, None)
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass                                  # 某些宿主（pythonw / 自定义重定向对象）没有 reconfigure

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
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

ROOT = Path(__file__).resolve().parent / "web"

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
CROSS_MANIFEST = Path(__file__).resolve().parent / "_cross_nation.json"
COUNTRY_MANIFEST = Path(__file__).resolve().parent / "_change_country.json"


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
        base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web", "i18n")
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
TOOL_DIR = Path(__file__).resolve().parent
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
            h.update(Path(__file__).read_bytes())
            wl = Path(__file__).parent / "wtlib.py"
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


# ================================================================ 会话存储
class Store:
    def __init__(self):
        self.aces = W.Package("aces", W.ACES)
        self.char = W.Package("char", W.CHAR)
        self.lang = W.Package("lang", W.LANG)
        self.atlases = W.Package("atlases", W.GAME / "client/ui/atlases.vromfs.bin")
        self.tex = W.Package("tex", W.GAME / "client/ui/tex.vromfs.bin")
        self.packages = [self.aces, self.char, self.lang]
        self.ready = False
        self.err = None
        self.units = []
        self._meta = {}
        self._wc = {}             # wpcost 小写键 → 实际键
        self.meta = {"done": 0, "total": 0, "running": False}
        self.busy = None          # 正在跑的长任务（只是给人看的状态标记，**不是锁**）
        # 装机/回滚互斥锁：busy 只是状态标记，两个并发 /api/install 会同时跑 Installer.run()，
        # 同时解包+替换 aces/char 与清单 → 容器和 client-build.json 摘要对不上 → 客户端起不来。
        # 用非阻塞锁把「并发装机」变成明确报错（P0-1）。
        self._op_lock = threading.Lock()
        # boot 失败时这些属性可能还没赋值——/api/status 必须永远可用（前端靠它判断未就绪原因）
        self.integrity_ok = True
        self.integrity_msg = ""
        self.progress = []
        self.last_install = None
        self._mats = None         # 装甲材质名缓存（/api/materials）
        self._bt = None           # bulletType/explosiveType 取值缓存（/api/fieldoptions）
        self._ammo_lib = None     # 全局弹药库缓存（/api/ammo-library，按 bulletType 分类）
        self._rack_lib = None     # 挂架库缓存（/api/rack-library，containers/*.blk 分类）
        self._ammo_cat = None     # 全局弹药管理视图缓存（/api/ammo-catalog，按 weapon_category 分类）
        self._slope_eff = None    # 游戏 slope_effect.blk 表缓存（对比器转正模型用）
        self._mod_mounts = None   # 自制武器 → 游戏内已挂载挂点数（按 wpcost 账本统计；None=未算）
        self._shop_tree = None    # 科技树真身（char.vromfs.bin/config/shop.blk 解析结果）
        self._shop_groups = None  # 组显示名（lang/units.csv → shop/group/*）
        self._ammo_variants = {}  # 子弹药变体：父弹药 blk(lower) -> [变体 blk, ...]（内存态）
        self._ammo_users = {}     # 弹药 stem(lower) -> {使用该弹药的载具 wpcost 键 lower}（按载具国别归弹药国别）
        self._proj_cache = {}     # bulletType -> 角度预设名（projectile_types，弹药对比器只读展示用）
        self._images = None       # client/ui/images.vromfs.bin（国家国旗等 UI 图片，惰性打开，只读）
        self._atlases = None      # client/ui/atlases.vromfs.bin（游戏 UI 图集 gameuiskin，弹药图标在这里）
        self._flag_all = None     # 归档里全部国旗 code 缓存（86 面主国家 + 子国家 / 历史国旗）
        self._flag_list = None    # /api/flag/list 缓存（code / en / cn / main / group）
        self._elec_sources = None # 电子设备键 → 该键在某台真实载具 wpcost 里的源单位
        self._elec_template = None# 无 wpcost 源（RWR）时用的免费开关模板（deepcopy 真实条目而来）
        self._ammo_defs_cache = None  # 弹种改装映射：beltId → [modKey]、modKey → 定义（config/modifications.blk）
        self._ammo_donors = None      # 弹种 modKey → 装了它的第一台真实载具（深拷贝源）
        self._dev_sources = None  # 设备块注入的 deepcopy 源块（devices.source_pieces）
        self._avionics_meta = None  # 航电传感器目录 {stem: {type,name,band,tree}}（avionics.build_meta）
        self._avionics_src = None   # 航电 deepcopy 源块（avionics.source_pieces）
        self._avionics_air = None   # 飞机实际用到的雷达/RWR stem 集合
        self._air_cm_meta = None    # 飞机 ECM/IRCM kit 目录 {stem: {type,name}}（gamedata/counterMeasures/*.blk）
        self._aps_donors = None     # APS 母体源块 {donor: {tree, aps, dmg_parts}}（深拷贝素材）
        self._guidance_donors = None  # 制导结构母体 {gt: guidance 块 dict}（改制导方式整体换结构用）
        self.warmup = {}            # 后台预热任务状态：{key: "running"|"done"|"failed"}（给前端读取进程条）
        self.lock = threading.RLock()
        self._aces_acl_last = None  # 最近一次 aces 权限自动修复结果（设置页展示）
        # 待改动明细（/api/pending）：按「文件」缓存的逐字段 diff 结果。
        # {(容器, 成员路径): {"rows": [...]}}；apply/install/reload/restore 后整体失效，
        # 单条撤销后只重算被撤销的那一个文件（大文件如 wpcost.blk 解一次要 5s，不能全清）。
        self._pending_cache = {}
        self._pending_lock = threading.RLock()   # 只保护「明细/撤销」，不与长时间构建（弹药库等）互相卡住
        self._unit_by_id = None     # unit id(lower) → unit dict（明细里标「所属载具」用）
        self._unit_by_blk = None    # 载具 blk 路径(lower) → unit dict
        self._utt = None            # char/config/unittags.blk 索引（图鉴类别/国别/发布日）
        self._base_aces = None      # 底包 aces（读「原版载具 blk」用；惰性打开，优先原版备份）
        self._base_aces_src = None  # (路径, 来源标签, 归档版本) —— 本次用的是哪一份还原数据源
        self._restore_pkgs = None   # 全部还原数据源 [(label, Path, Package)]（惰性打开）

    # ---------------- 启动
    def boot(self):
        t0 = time.time()
        # 自检链起点：先清掉上一轮的失败态，否则一次失败后 err 会残留，
        # 下一次成功 ready=True 但仍带着旧 err → 前端「就绪/失败」反复横跳。
        self.err = None
        self.errTrace = None
        self.ready = False
        self._step_error = None
        self._ammo_lib = None     # 重开归档后弹药库缓存作废
        self._rack_lib = None     # 挂架库缓存作废
        self._ammo_cat = None     # 弹药管理视图缓存作废
        self._slope_eff = None    # 斜穿/转正表缓存作废（重开归档后要重读）
        self._bt = None           # 弹种/装药下拉选项缓存作废（P1-9：以前漏了这个）
        self._ammo_defs_cache = None   # 弹种定义映射（belt2keys/key2def）作废
        self._ammo_donors = None       # 弹种母车映射作废
        self._mod_weapons = None       # 自制武器清单作废
        self._wsize_idx = None         # 孪生武器「同大小」索引作废（归档已换新）
        self._mod_mounts = None   # 自制武器挂载状态缓存作废（重开归档后要按新 wpcost 重算）
        self._ammo_variants = {}  # 子弹药变体关系重置（重开归档后内存里的变体已不在）
        self._ammo_users = {}     # 弹药使用者反向索引重置
        self._images = None       # 国旗用的 images.vromfs.bin 句柄重开（只读）
        self._atlases = None      # 弹药图标用的 atlases.vromfs.bin 句柄重开（只读）
        self._flag_all = None     # 国旗 code 缓存作废（重开归档后重新扫）
        self._flag_list = None    # 国旗名单缓存作废
        # 待改动明细缓存 + 载具索引：重开归档后内存树已不是同一批对象，必须全部作废
        with self._pending_lock:
            self._pending_cache = {}
        self._unit_by_id = None
        self._unit_by_blk = None
        self._utt = None          # unittags 索引随 char 重开作废
        self._base_aces = None    # 底包归档句柄随重开作废（装机后 client-base 可能已换新）
        self._base_aces_src = None
        self._restore_pkgs = None # 还原数据源句柄随重开作废（原版备份/ client-base 都可能换新）
        # 免费声明防篡改自检：水印被删/被改 → 进入“文件已损坏”状态
        self.integrity_ok, self.integrity_msg = INTEG.check_html_file(ROOT / "index.html")
        if not self.integrity_ok:
            note("完整性自检失败：" + self.integrity_msg)
        # 一劳永逸：把 aces 权限自愈补丁注入游戏的重建脚本（幂等，失败只记日志不影响启动）
        try:
            _acl_patch_rep = self._ensure_aces_acl_patch()
            if _acl_patch_rep.get("changed"):
                note("aces 权限补丁已注入（游戏重建资源后会自动恢复普通用户可读）")
        except Exception as _acl_patch_exc:
            note("aces 权限补丁注入失败（不影响本次启动）：%r" % (_acl_patch_exc,))
        try:
            self._noloadoutbr_selfcheck()
        except Exception as _nlb_exc:
            note("挂载权重开关自检失败（不影响本次启动）：%r" % (_nlb_exc,))
        try:
            self._open_packages_with_acl_fix()
            W.refresh_rel_cache(self.aces)
            self._index_units()
            # 载具分类（cls/kind）上次已经算全过 → 直接读缓存，开机不再逐台解 3889 份 blk
            # （那一步实测要 ~69s 的后台 CPU，还会跟弹药库构建抢归档锁）
            _units_hit = _cache_load("units", _archive_fp())
            _units_warm_needed = True
            _cached_units = (_units_hit.get("units")
                             if isinstance(_units_hit, dict) and isinstance(_units_hit.get("units"), list)
                             else None)
            if _cached_units is not None:
                # 旧缓存里可能还有残骸/装饰物条目（点开 404）→ 过滤后再比对长度
                _cached_units = [u for u in _cached_units
                                 if not is_junk_unit((u or {}).get("id"))]
                if (isinstance(_units_hit, dict) and _units_hit.get("complete")
                        and len(_cached_units) == len(self.units)):
                    self.units = _cached_units
                    self.meta["total"] = len(self.units)
                    self.meta["done"] = len(self.units)
                    _units_warm_needed = False
            self._index_wpcost()
            self.ready = True
            note(f"就绪：{len(self.units)} 台载具 / {len(self.units)} 条索引，用时 {time.time()-t0:.1f}s")
            # P0 防御：catalog 条目缺 fullModsIncluded 会让后端 sync_units() KeyError → 登录崩。
            try:
                _audit = self.catalog_audit()
                if _audit.get("broken"):
                    _rep = self.catalog_repair()
                    note("改装目录自检：发现 %d 个载具条目缺必需字段，已自动补齐 %d 个"
                         % (_audit.get("broken"), _rep.get("fixedUnits", 0)))
            except Exception as _ce:
                note("改装目录自检失败（不影响启动）：%r" % (_ce,))
            try:
                self._restore_custom_weapons()
            except Exception:
                pass
            try:
                self._repair_legacy_mounts()
            except Exception:
                pass
            if _units_warm_needed:
                # 跨指纹复用：装机/回滚后 `units` 缓存指纹对不上，但**载具 id 基本没变**
                # （只是 aces.vromfs.bin 被重写）。按 id 把上一份的 cls/kind 搬过来，
                # 后台 _warm_meta 就只剩新增/未分类的少数几台要真解析 —— 实测 101s → ~0s。
                try:
                    _reused = self._reuse_units_classification()
                except Exception as _re_exc:
                    _reused = 0
                    note("载具分类沿用旧缓存失败（不影响启动）：%r" % (_re_exc,))
                threading.Thread(target=self._warm_meta, daemon=True).start()
                if _reused:
                    note("载具分类沿用旧缓存 %d 台，只补算新增（剩余 %d 台）"
                         % (_reused, len(self.units) - _reused))
            else:
                note("载具分类命中缓存（跳过逐台解析 %d 台，省约 1 分钟后台 CPU）" % len(self.units))
            # 重活（弹药库 195s / 挂架库 / 弹种选项 / 航电目录 …）不再开机预跑：
            # 六个线程同时啃 aces 会把 CPU 打满、锁争用导致整个界面「卡住」。
            # 改成首次真正用到时按需构建（有磁盘缓存，第二次秒开）。
        except Exception as _boot_exc:
            _tb = traceback.format_exc()
            self.errTrace = _tb
            _name = type(_boot_exc).__name__
            _msg = str(_boot_exc)
            _acl = (isinstance(_boot_exc, PermissionError)
                    or "Permission" in _name or "Permission denied" in _msg
                    or "Errno 13" in _tb or "拒绝访问" in _msg
                    or "资源包被系统权限锁住" in _msg)
            if _acl:
                # 人话错误：/api/status 的 _not_ready_payload 会据此判 acl_denied 并给按钮
                _cpath = ""
                try:
                    _cpath = str(W.ACES)
                except Exception:
                    _cpath = ""
                self.err = ("资源包权限不足（Permission denied%s）：当前用户读不了游戏容器。"
                            "请完全退出游戏后点页面上的「修复权限」，或右键工具目录的"
                            "「修复aces权限.cmd」→ 以管理员身份运行，再重启本工具。"
                            "\n原始错误：%s" % (("：" + _cpath) if _cpath else "",
                                                 _msg.splitlines()[0][:300] if _msg else ""))
                note("启动失败（权限）：" + (_msg.splitlines()[0][:200] if _msg else _name))
            else:
                self.err = _tb
                note("启动失败：" + _tb.splitlines()[-1])

    def _unittags(self):
        """char/config/unittags.blk → {unit_lower: {type,hangar,operator,releaseDate,tags}}。

        惰性解析一次（81KB blk，实测 <0.2s），随 char 归档重开作废（见 boot）。
        读不到时返回空 dict，所有调用方都按「没有图鉴数据」退化处理。
        """
        if self._utt is not None:
            return self._utt
        idx = {}
        try:
            rel = self.char.resolve("config/unittags.blk")
            tree = self.char.load(rel) if rel else None
            if isinstance(tree, dict):
                # 直接遍历 items（3600 条用 W.first(tree,k) 会退化成 O(n²)，实测 6s → 0.15s）
                for k, vlist in tree.items():
                    node = vlist[0] if isinstance(vlist, (list, tuple)) and vlist else vlist
                    if not isinstance(node, dict):
                        continue
                    tags = W.first(node, "tags")
                    idx[str(k).lower()] = {
                        "type": W.gvt(node, "type") or "",
                        "hangar": W.gvt(node, "hangar_place") or "",
                        "operator": W.gvt(node, "operatorCountry") or "",
                        "releaseDate": W.gvt(node, "releaseDate") or "",
                        "tags": tuple(str(x) for x in tags.keys()) if isinstance(tags, dict) else (),
                    }
        except Exception as e:
            note(f"unittags 索引失败（新载具类别/发布日退化为旧逻辑）：{e!r}")
            idx = {}
        self._utt = idx
        return idx

    def _index_units(self):
        cat = _load_catalog()
        utt_all = self._unittags()
        out, seen = [], set()
        for p in self.aces.paths():
            low = p.lower()
            kind = rel = None
            if low.startswith("gamedata/units/tankmodels/") and low.endswith(".blk"):
                if "/weaponpresets/" in low:
                    continue
                kind, rel = "tank", p
            elif low.startswith("gamedata/units/ships/") and low.endswith(".blk"):
                if "/weaponpresets/" in low:
                    continue
                kind, rel = "ship", p
            elif low.startswith("gamedata/flightmodels/") and low.endswith(".blk"):
                if "weaponpresets" in low or low.count("/") != 2:
                    continue
                kind, rel = "air", p
            elif low.startswith("gamedata/units/humans/") and low.endswith(".blk"):
                # 步兵/飞行员单位（exp_human）：顶层 blk 才是可驾驶单位；
                # weaponpresets/ 是武器预设，humanphysics/ 是骨架分段，都跳过。
                if "weaponpresets" in low or "humanphysics" in low or low.count("/") != 3:
                    continue
                kind, rel = "human", p
            else:
                continue
            uid = rel.rsplit("/", 1)[-1][:-4]
            if is_junk_unit(uid):
                continue
            if uid in seen:
                continue
            seen.add(uid)
            cat_entry = cat.get(uid.lower())
            rank = None
            shop_group = ""
            shop_order = None
            prev_unit = ""
            br = None
            premium = False
            silver = None
            gold = None
            if isinstance(cat_entry, dict):
                if cat_entry.get("rank") is not None:
                    try:
                        rank = int(round(float(cat_entry["rank"])))
                    except Exception:
                        rank = None
                shop_group = str(cat_entry.get("shopGroup") or "")
                try:
                    shop_order = int(cat_entry.get("shopOrder"))
                except Exception:
                    shop_order = None
                prev_unit = str(cat_entry.get("previousUnit") or "")
                try:
                    br = float(cat_entry.get("battleRating"))
                except Exception:
                    br = None
                try:
                    silver = int(cat_entry.get("silver"))
                except Exception:
                    silver = None
                try:
                    gold = int(cat_entry.get("gold"))
                except Exception:
                    gold = None
                # 高级/金币/礼包/活动载具：normalResearch 为 false（非正常研发线）
                premium = cat_entry.get("normalResearch") is False
            utt = utt_all.get(uid.lower()) or {}
            country = country_of(uid)
            if country == "其他国家":                       # P0-1：图鉴兜底国别
                country = _unittag_country(utt) or country
            entry = {"id": uid, "name": N.display(uid), "kind": kind,
                     "country": country, "cls": "", "water": None, "blk": rel,
                     "rank": rank, "shopGroup": shop_group, "shopOrder": shop_order,
                     "previousUnit": prev_unit, "battleRating": br, "premium": premium,
                     "silver": silver, "gold": gold,
                     # P0-1：图鉴发布日 + 「新载具」标记（60 天内/未来）
                     "releaseDate": utt.get("releaseDate") or "",
                     "isNew": _is_new_unit(utt),
                     # 占位/变体条目（nt_ 核雷霆活动机 / ucav_ 无人机变体）：与正式单位同名，
                     # UI 可据此分组或标注，避免玩家点到同名占位条目。
                     "placeholder": is_placeholder_unit(uid)}
            if kind == "ship":
                # 舰船类别 + 水域：catalog 给水域和类别，但**潜艇必须读 blk 复核**
                # （catalog 把潜艇 class 写成 exp_destroyer，只查 catalog 会全判成驱逐舰）
                # 新舰（不在 catalog）再兜底 unittags 的 type_* 标签（P0-2）
                entry["cls"], entry["water"] = ship_classify(uid, cat_entry, self.aces, utt)
            elif kind == "air" and isinstance(cat_entry, dict) \
                    and str(cat_entry.get("class")) == "exp_helicopter":
                # 直升机从「飞机」里分出来：catalog class=exp_helicopter（实测 119 台，
                # 与 blk 顶层 helicopter 块检测一致）。_warm_meta 还会用 blk 复核一遍。
                entry["kind"] = "helicopter"
                entry["cls"] = "直升机"
            elif kind == "human":
                entry["cls"] = "飞行员"
            out.append(entry)
        out.sort(key=lambda u: (COUNTRY_ORDER.index(u["country"]) if u["country"] in COUNTRY_ORDER else 99,
                                SHOP_GROUP_ORDER.get(u["shopGroup"], 9),
                                u["shopOrder"] if (u["shopOrder"] is not None and u["shopOrder"] >= 0) else 999999,
                                u["name"]))
        # 同名占位条目（nt_a_10a_early 与 a_10a_early 都叫 "A-10A"）加 (unit_id) 区分：
        # 玩家反馈"两个同名 A-10A，必点错"。不删单位，只改名，可编辑对象一个不少。
        renamed = _disambiguate_unit_names(out)
        if renamed:
            note("同名单位已加 (unit_id) 区分：%d 条（例：%s）"
                 % (len(renamed), "；".join(renamed[:3])))
        self.units = out
        self.meta["total"] = len(out)

    def _index_wpcost(self):
        try:
            wc = self.char.load(W.WPC)
            for k in wc.keys():
                self._wc.setdefault(str(k).lower(), str(k))
            self._index_ammo_users(wc)
        except Exception as e:
            note(f"wpcost 索引失败：{e!r}")

    def _index_ammo_users(self, wc):
        """弹药 → 使用者（载具）反向索引。

        wpcost 的 units/<unit>/weapons 里，武器键形如 rocketguns_us_aim9l / bombguns_de_sc50 /
        torpedoes_xxx，正好对应弹药 blk 的 stem（rocketguns_ / bombguns_ / torpedoes_ 前缀 +
        文件名）。据此建 stem(lower) → {unit wpcost 键 lower}，再用 country_of(unit) 得到
        该弹药实际被哪些国别的载具使用（AIM-120 美/德共用、PL 系列中国、R-73/77 苏联都由此
        确定，而不是靠文件名前缀猜）。
        """
        from blk.types import Name as _Name
        self._ammo_users = {}
        for uk in wc.keys():
            node = wc[uk]
            if isinstance(node, (list, tuple)):
                node = node[0] if node else None
            if not isinstance(node, dict):
                continue
            weapons = node.get(_Name.of("weapons"))
            if isinstance(weapons, (list, tuple)):
                weapons = weapons[0] if weapons else None
            if not isinstance(weapons, dict):
                continue
            uid = str(uk).lower()
            for wk in weapons.keys():
                m = AMMO_USER_RE.match(str(wk).lower())
                if not m:
                    continue
                stem = m.group(2)
                self._ammo_users.setdefault(stem, set()).add(uid)

    def _ammo_countries(self, stem):
        """弹药 stem → 国别列表（按使用该弹药的载具国别，去重、按 COUNTRY_ORDER 排序）。
        无使用者时退回文件名前缀（老逻辑）。"""
        users = self._ammo_users.get(str(stem).lower())
        if users:
            cn = []
            for uid in users:
                c = country_of(uid)
                if c and c not in cn:
                    cn.append(c)
            cn.sort(key=lambda x: COUNTRY_ORDER.index(x) if x in COUNTRY_ORDER else 999)
            if cn:
                return cn
        return [ammo_country(stem)]

    def _reuse_units_classification(self):
        """跨指纹复用载具分类（cls/kind）：按 unit id 搬上一份 units 缓存里的值。

        只搬「分类结果」，不搬整条 unit（名称/权重等仍以本次索引为准）。
        返回实际复用的台数；没有任何可复用数据时返回 0。
        """
        old = _cache_load_any("units")
        if not isinstance(old, dict) or not isinstance(old.get("units"), list):
            return 0
        known = {}
        for u in old["units"]:
            if isinstance(u, dict) and u.get("id"):
                known[u["id"]] = u
        if not known:
            return 0
        reused = 0
        for u in self.units:
            o = known.get(u.get("id"))
            if not o:
                continue
            if not u.get("cls") and o.get("cls"):
                u["cls"] = o["cls"]
                reused += 1
            # 直升机在索引期可能先被登记成 air，warm_meta 会用 blk 复核；这里直接沿用结论
            if o.get("kind") == "helicopter" and u.get("kind") == "air":
                u["kind"] = "helicopter"
        if reused:
            self.meta["total"] = len(self.units)
            self.meta["done"] = sum(1 for u in self.units if u.get("cls"))
        return reused

    def _warm_meta(self):
        """后台读坦克/飞机的 blk type 补全分类（舰船已在索引期按 catalog/ID 定好）。

        **让路规则**：每解一份 unit blk 会占住 Package 的归档锁 ~16ms。如果这时正好有别的
        视图在重建缓存（弹药库/弹药目录/挂架库，都是上千次 load），两边抢锁会把 6s 的构建
        拖到 35~45s（实测）。所以只要有 SYNC.running 就让路，等它建完再继续 —— 反正分类是
        后台任务，晚几秒不影响任何操作。
        """
        self.meta["running"] = True
        _fp0 = _archive_fp()          # 记住开工时的数据指纹
        try:
            for i, u in enumerate(self.units):
                if u["cls"]:
                    continue
                while SYNC.running:
                    time.sleep(0.1)
                try:
                    t = self.aces.load(u["blk"])
                    if u["kind"] == "air" and any(str(k) == "helicopter" for k in t.keys()):
                        # 直升机 unit blk 顶层有 helicopter 块（实测 ah_1g/ah_mk1/a_129_d 都有，
                        # me-262a-1a 没有），且 type 字段全写 typeFighter → 这里单独修正。
                        # catalog class=exp_helicopter 已在索引期归入 helicopter，这里再用
                        # blk 复核一遍（覆盖 catalog 极少数误标）。
                        u["kind"] = "helicopter"
                        u["cls"] = "直升机"
                    else:
                        u["cls"] = cls_of_type(W.gvt(t, "type"))
                except Exception:
                    u["cls"] = _cls_from_catalog(u["id"]) or "其他"
                self.meta["done"] = i + 1
        finally:
            self.meta["running"] = False
            note("载具分类已就绪")
            # 全部算完才落盘（中途被杀就下次重算，绝不把半成品写成"完整"缓存）；
            # 算的过程中归档又变了（玩家又装了一次）→ 不写，避免把旧数据标成新指纹。
            try:
                if self.meta.get("total", 0) > 0 and self.meta.get("done", 0) >= self.meta["total"]:
                    if _archive_fp() == _fp0:
                        _cache_save("units", _fp0,
                                    {"units": self.units, "complete": True})
                    else:
                        note("载具分类：计算期间归档又变了 → 本次结果不落盘（下次启动重建）")
            except Exception:
                pass

    # ---------------- 查询工具
    def unit_rel(self, unit):
        for rel, kind in ((f"gamedata/units/tankmodels/{unit}.blk", "tank"),
                          (f"gamedata/units/ships/{unit}.blk", "ship"),
                          (f"gamedata/flightmodels/{unit}.blk", "air"),
                          (f"gamedata/units/humans/{unit}.blk", "human")):
            act = self.aces.resolve(rel)
            if act:
                return kind, act
        # 跨国/自定义副本：独立 blk 由 `_cross_mod_materialize()` 写在 **Mod 包内**
        # （`Mod/wt_cross_nation/native/<id>.blk`），不在 aces → 以前这里返回 None，
        # 前端 `data-cross-card` 就回退到 `it.unit`（母体 id），点副本 = 打开母体，
        # 改什么都写到原国籍那台车。现在把它**按需载入 aces 作为独立成员**：
        # 点击/修改/还原都针对副本自己的 blk，母体不受影响。
        try:
            hit = self._cross_own_rel(unit)
        except Exception as _e:
            note("跨国副本解析失败（%s）：%r" % (unit, _e))
            hit = None
        if hit:
            return hit
        return None, None

    # ---------------- 跨国/自定义副本：独立 blk（Mod 包 native/ → aces 按需载入）
    MOD_NATIVE_SUB = {"tank": "gamedata/units/tankmodels",
                      "ship": "gamedata/units/ships",
                      "air": "gamedata/flightmodels"}

    def _cross_mod_native_map(self):
        """{副本 id(lower): (kind, 磁盘 Path)} —— 跨国外卡的独立单位 blk（Mod 包 native/ 下）。"""
        cached = getattr(self, "_cross_native_map", None)
        if cached is not None:
            return cached
        out = {}
        try:
            base = self._cross_mod_dir()
            doc = json.loads((base / "vehicles.json").read_text(encoding="utf-8-sig"))
            rows = doc.get("vehicles") if isinstance(doc, dict) else doc
            for r in (rows or []):
                if not isinstance(r, dict):
                    continue
                uid = str(r.get("id") or "").strip().lower()
                nf = str(r.get("nativeFile") or "").strip().replace("\\", "/").lstrip("/")
                if not uid or not nf:
                    continue
                p = base / nf
                if not p.is_file():
                    continue
                low = nf.lower()
                kind = "ship" if "/ships" in low else ("air" if "flightmodels" in low else "tank")
                out[uid] = (kind, p)
        except Exception:
            out = {}
        self._cross_native_map = out
        return out

    def _cross_own_rel(self, unit):
        """副本 id → (kind, aces rel)；首次调用把 Mod native blk 载入 aces（幂等）。"""
        uid = str(unit or "").strip().lower()
        hit = (self._cross_mod_native_map() or {}).get(uid)
        if not hit:
            return None
        kind, path = hit
        sub = self.MOD_NATIVE_SUB.get(kind, "gamedata/units/tankmodels")
        rel = "%s/%s.blk" % (sub, uid)
        act = self.aces.resolve(rel)
        if act:
            return kind, act
        tree = W.dec(path.read_bytes(), self.aces.arch)
        if tree is None:
            return None
        self.aces.put_new(rel, tree)
        note("跨国副本已按独立载具载入：%s → %s（之后改它不会动母体）" % (uid, rel))
        return kind, rel

    def _cross_flush_native(self):
        """装机后：把**被工具改过**的副本 blk 写回 Mod 包 native 文件（游戏实际加载的就是这份）。"""
        n = 0
        for uid, (kind, path) in list((self._cross_mod_native_map() or {}).items()):
            sub = self.MOD_NATIVE_SUB.get(kind, "gamedata/units/tankmodels")
            act = self.aces.resolve("%s/%s.blk" % (sub, uid))
            if not act or act not in self.aces.edited:
                continue
            try:
                path.write_bytes(self.aces.member_bytes(act))
                n += 1
            except Exception as _e:
                note("跨国副本回写失败（%s）：%r" % (uid, _e))
        self._cross_native_map = None
        return n

    def wpcost_key(self, unit):
        return self._wc.get(str(unit).lower())

    def unit_name(self, unit):
        for u in self.units:
            if u["id"] == unit:
                return u["name"]
        return N.display(unit)

    # ---------------- 飞行模型（气动 / 发动机 / 油量）成员路径
    def _air_fmfile(self, unit):
        """unit blk 顶层 fmFile 字段：该机气动模型的**权威**路径（相对 gamedata/flightmodels/）。"""
        kind, rel = self.unit_rel(unit)
        if kind != "air" or not rel:
            return None
        try:
            t = self.aces.load(rel)
        except Exception as e:
            note(f"读 {rel} 的 fmFile 失败：{e!r}")
            return None
        v = W.first(t, "fmFile")
        v = getattr(v, "value", v)
        return str(v) if v else None

    def _fm_has_engine(self, rel):
        """该 blk 是否像飞行模型（顶层有 Engine/EngineType/Propeller/Transmission 键）。

        用于把脏 fmFile（指向 weaponPresets / weapons / 贴图名 / 炸弹名 等非 FM 文件）
        挡在 air_fm_rel 之外：f_35a 的 fmFile 曾被写成 weaponPresets/sb2u_2_100lbs.blk，
        能 resolve 到文件但没有引擎键，直接返回会给 /api/air 报 0 台引擎。
        """
        try:
            t = self.aces.load(rel)
        except Exception:
            return False
        if not isinstance(t, dict):
            return False
        for k in t.keys():
            s = str(k)
            if s.startswith("Engine") or s.startswith("Propeller") or s.startswith("Transmission"):
                return True
        return False

    def air_fm_rel(self, unit):
        """该机真实存在的气动模型成员路径 → (rel, 试过的候选列表)。

        旧代码直接拼 `gamedata/flightmodels/fm/<unit>.blk`，但本构建里
        unit id 和 fm 文件名并不一致：a_10a_early 的 fmFile 是
        `fm/a-10a_early.blk`（连字符），写死拼字符串必然 404 —— A-10 全家、
        AH-64 系列、A-7E 等（本构建里按 unit id 拼路径有 517 架找不到）。
        查找顺序：fmFile（权威）→ fm/<unit>.blk → <unit>.blk（有些机只有根目录那份）。
        每个候选都要求「目标像飞行模型」（有引擎键），否则继续下一个——脏 fmFile
        （指向 weaponPresets/weapons 等）即使能 resolve 也不算命中。
        """
        tried = []
        fmf = self._air_fmfile(unit)
        if fmf:
            cand = fmf.replace("\\", "/").lstrip("/")
            if not cand.lower().startswith("gamedata/flightmodels/"):
                cand = "gamedata/flightmodels/" + cand
            tried.append(cand)
            hit = self.aces.find(cand)
            if hit and self._fm_has_engine(hit):
                return hit, tried
            if not cand.lower().endswith(".blk"):
                cand2 = cand + ".blk"       # fmFile 偶尔不写扩展名
                tried.append(cand2)
                hit = self.aces.find(cand2)
                if hit and self._fm_has_engine(hit):
                    return hit, tried
        for cand in W.air_fm_candidates(unit):
            tried.append(cand)
            hit = self.aces.find(cand)
            if hit and self._fm_has_engine(hit):
                return hit, tried
        return None, tried

    def icon_bytes(self, name):
        """按 iconType/图标名取 gameuiskin 里的图标字节 → (bytes, mime) 或 None。

        武器图标是 AVIF（gameuiskin/<name>.avif），载具/通用图标是 SVG。惰性打开 atlases 容器。
        **取不到时返回 None**，由路由层换成统一占位图（用户要求：取不到的别留空白）。
        """
        name = (name or "").strip()
        if not name:
            return None
        for n in self._icon_name_candidates(name):
            got = self._icon_exact(n)
            if got is not None:
                return got
        return None

    def _icon_exact(self, name):
        """精确名取图（带 memo）。"""
        memo = self.__dict__.setdefault("_icon_memo", {})
        if name in memo:
            return memo[name]
        try:
            self.atlases.open()
        except Exception:
            return None
        for ext, mime in ((".avif", "image/avif"), (".svg", "image/svg+xml"),
                          (".png", "image/png"), (".jpg", "image/jpeg")):
            rel = f"gameuiskin/{name}{ext}"
            try:
                if self.atlases.resolve(rel):
                    got = (self.atlases.raw(rel), mime)
                    memo[name] = got
                    if len(memo) > 3000:
                        memo.clear()
                    return got
            except Exception:
                continue
        return None

    @staticmethod
    def _icon_name_candidates(name):
        """图标名候选序列：原样 → 去 gameuiskin/ 前缀与扩展名 → <name>_ico。

        游戏里同一个东西常有两种写法（`ap_tank` 与 `ap_tank.avif`、单位 id 与 `<id>_ico`），
        统一在这里归一，调用方只传原始名即可。
        """
        raw = str(name or "").strip().replace("\\", "/")
        if raw.lower().startswith("gameuiskin/"):
            raw = raw[len("gameuiskin/"):]
        out = [raw]
        for ext in (".avif", ".svg", ".png", ".jpg"):
            if raw.lower().endswith(ext):
                raw = raw[:-len(ext)]
                break
        if raw != out[0]:
            out.append(raw)
        if not raw.lower().endswith("_ico"):
            out.append(raw + "_ico")
        seen, uniq = set(), []
        for n in out:
            if n and n.lower() not in seen:
                seen.add(n.lower())
                uniq.append(n)
        return uniq

    # ---- 统一占位图（取不到图标时用：一个中性的「武器/挂架」剪影，绝不空白）
    # 内联 SVG，不依赖归档，任何名字都能返回 200 → 前端 <img> 不会破图。
    _PLACEHOLDER_SVG = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
        '<rect x="2" y="2" width="60" height="60" rx="10" fill="#2b3442" '
        'stroke="#5b6b82" stroke-width="2"/>'
        '<path d="M14 38 L26 38 L32 26 L38 38 L50 38" fill="none" stroke="#8fa3bf" '
        'stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>'
        '<circle cx="32" cy="46" r="4" fill="none" stroke="#8fa3bf" stroke-width="2.4"/>'
        '<text x="32" y="18" font-size="9" text-anchor="middle" fill="#8fa3bf" '
        'font-family="sans-serif">?</text></svg>')
    # 武器类别 → 通用图标（都取自游戏图集 gameuiskin/*.avif，不是自己画的）
    ICON_BY_CATEGORY = {
        "missile_aam": "air_to_air_missile",
        "missile_agm": "agm_missile",
        "missile_atgm": "air_to_air_missile_atgm",
        "missile": "weap_missile",
        "rocket": "rockets",
        "bomb": "bombs_middle",
        "guided_bomb": "guided_bomb_middle_jdam",
        "torpedo": "weap_torpedo",
        "drop_tank": "weap_bomb",
        "targeting_pod": "weap_pod",
        "gunpod": "gunpods",
        "countermeasure_pod": "countermeasures",
        "countermeasure": "countermeasures",
        "cannon": "gun",
        "gun": "machine_gun",
        "container": "weap_pod",
        "mod": "weapon_icon",
        "other": "weapon_icon",
    }
    # 挂架类型（container 文件名规律）→ 通用图标：火箭巢/挂架/吊舱一眼能分
    ICON_BY_RACK_CATEGORY = {
        "mer": "weap_pod", "ter": "weap_pod", "aero3b": "weap_pod",
        "rocket_pod_6": "rockets", "rocket_pod_7": "rockets",
        "other": "pilon_block_rocket",
    }

    def icon_category_icon(self, category, rack_category=""):
        """按武器类别（+挂架类型）给一个**图集里真实存在**的通用图标名。"""
        if rack_category:
            hit = self.ICON_BY_RACK_CATEGORY.get(str(rack_category or ""))
            if hit:
                return hit
        return self.ICON_BY_CATEGORY.get(str(category or ""), "weapon_icon")

    def icon_placeholder(self):
        """统一占位图 → (svg bytes, 'image/svg+xml')。"""
        return self._PLACEHOLDER_SVG.encode("utf-8"), "image/svg+xml"


    def unit_image_bytes(self, kind, uid):
        """科技树载具侧视图（512x256）：tex.vromfs.bin → {aircrafts|tanks|ships}/{uid}.avif。
        返回 (bytes, 'image/avif') 或 None。"""
        sub = {"air": "aircrafts", "helicopter": "aircrafts",
               "tank": "tanks", "ship": "ships"}.get(kind)
        if not sub or not uid:
            return None
        memo = self.__dict__.setdefault("_unitimg_memo", {})
        ck = sub + "|" + str(uid)
        if ck in memo:
            return memo[ck]
        try:
            self.tex.open()
        except Exception:
            return None
        rel = f"{sub}/{uid}.avif"
        try:
            if self.tex.resolve(rel):
                got = (self.tex.raw(rel), "image/avif")
                memo[ck] = got
                if len(memo) > 1200:
                    memo.clear()
                return got
        except Exception:
            pass
        # 跨国副本没有自己的侧视图 → 回退用母体的图（_cross_nation.json: id→unit）
        for it in self._cross_load():
            if it.get("id") == uid and it.get("unit"):
                rel2 = f"{sub}/{it['unit']}.avif"
                try:
                    if self.tex.resolve(rel2):
                        got = (self.tex.raw(rel2), "image/avif")
                        memo[ck] = got
                        if len(memo) > 1200:
                            memo.clear()
                        return got
                except Exception:
                    pass
                break
        return None

    def _add_to_range(self, shop, country, branch, unit, rank=None, premium=False):
        """把 unit 放进某国某分支的 range。

        premium=True 时放进**独立的高级载具块**（range 变成 list 的第二项，
        节点带 reqAir:""），主研发线一条不动，避免把科技树排版弄乱。
        """
        cnode = W.first(shop, country)
        if not isinstance(cnode, dict):
            raise KeyError(f"shop.blk 没有 {country}")
        bnode = W.first(cnode, branch)
        if not isinstance(bnode, dict):
            bnode = {}
            cnode[Name.of(branch)] = [bnode]
        rng = W.first(bnode, "range")
        if rng is None:
            rng = {}
            bnode[Name.of("range")] = [rng]
        blocks = rng if isinstance(rng, list) else [rng]
        target = blocks[0] if blocks else {}
        if premium:
            # 找已有的高级块（所有节点都带 reqAir 且为空）
            prem_blk = None
            for blk in blocks[1:]:
                if isinstance(blk, dict) and blk:
                    prem_blk = blk
                    break
            if prem_blk is None:
                prem_blk = {}
                if isinstance(rng, list):
                    rng.append(prem_blk)
                else:
                    bnode[Name.of("range")] = [rng, prem_blk]
            target = prem_blk
        # 模板：同块第一条
        tmpl = None
        for k0 in list(target.keys()):
            v0 = W.first(target, k0)
            if isinstance(v0, dict):
                tmpl = v0
                break
        nv = W.copy.deepcopy(tmpl) if isinstance(tmpl, dict) else {}
        W.set_int(nv, "rank", int(float(rank)) if rank not in (None, "") else 1)
        if premium:
            W.set_str(nv, "reqAir", "")
        target[Name.of(unit)] = [nv]
        return {"block": "premium" if premium else "main", "rank": rank}

    # ------------------------------------------------------------ 跨国复制清单
    def _cross_load(self):
        try:
            return json.loads(CROSS_MANIFEST.read_text(encoding="utf-8"))
        except Exception:
            return []

    def _cross_save(self, items):
        CROSS_MANIFEST.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")

    def _cross_find(self, cid):
        for it in self._cross_load():
            if it.get("id") == cid:
                return it
        return None

    # ------------------------------------------------------------ 跨国复制（mod 系统版）
    # 走游戏自带的 Mod/<id>/vehicles.json：条目字段由 backend/mod_loader.py 校验。工具只写
    # 这个明文 JSON，游戏下次启动时自己跑 prepare_mods + rebuild 生效，不碰 shop/wpcost/catalog。
    #
    # 两版 mod_loader 的载具字段白名单不同，写入前先探测（_cross_mod_probe）：
    #   0.9.5  ：allowed 含 country/gold/shopAnchor → 国家由清单覆盖，gold>0 = 高级载具栏。
    #   0.9.5+ ：allowed 含 techTreeBeside… 且没有 country/gold → 国家/等级/类型/经济全部继承
    #            base。所以跨国副本必须「换壳」：
    #              base          = 目标国同型现役载具（提供国家/等级/经济/图标模板）
    #              nativeFile    = 母体自己的单位 blk（模型/装甲/武器仍是原车，逐字节复制）
    #              techTreeBeside= 目标国同型同等级的在售载具（决定树位/前置）
    CROSS_MOD_ID = "wt_cross_nation"

    MOD_FIELDS_COMMON = ("id", "base", "displayName", "silver", "research", "battleRating",
                         "rank", "nativeFile")
    MOD_FIELDS_095 = MOD_FIELDS_COMMON + ("country", "gold", "shopAnchor")
    MOD_FIELDS_095PLUS = MOD_FIELDS_COMMON + (
        "extraModules", "removeModules", "moduleEconomy", "techTreeBeside", "techTreeFolderWith",
        "exclusiveText", "previousUnit", "newReleaseBadge", "addModifications",
        "bulletsIconParams", "economySource")
    # 商店页 → aces 归档里「母体单位 blk」所在目录（模组 overlay 的目标目录另由 mod_loader 决定）
    MOD_SRC_DIR = {"army": "gamedata/units/tankmodels", "aviation": "gamedata/flightmodels",
                   "helicopters": "gamedata/flightmodels", "ships": "gamedata/units/ships",
                   "boats": "gamedata/units/ships"}
    # 0.9.5+ 条目里的独占/作者声明（exclusiveText 1～120 可打印字符）
    CROSS_EXCLUSIVE_TEXT = "「跨国复制 · 爱发电-无名氏制作」"

    def _cross_mod_dir(self):
        return W.GAME / "Mod" / self.CROSS_MOD_ID

    def _cross_mod_load(self):
        try:
            data = json.loads((self._cross_mod_dir() / "vehicles.json").read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except Exception:
            return []

    def _cross_mod_probe(self):
        """识别游戏 backend/mod_loader.py 的载具字段白名单版本。

        0.9.5+（新版）：allowed 里有 techTreeBeside（还有 economySource 等），没有 country/gold。
        0.9.5 （旧版）：allowed 里有 country/gold/shopAnchor（gold>0 → 高级载具栏、金币购买）。
        读不到 / 认不出 → 一律按 0.9.5 旧格式写，保证老版本用户不受影响。
        """
        path = W.GAME / "backend" / "mod_loader.py"
        info = {"path": str(path), "found": False, "schema": "old", "version": "0.9.5",
                "fields": list(self.MOD_FIELDS_095), "note": ""}
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except Exception:
            info["note"] = "没读到 backend/mod_loader.py，按 0.9.5 旧格式写"
            return info
        fields = ()
        for block in re.findall(r"allowed\s*=\s*\{([^}]*)\}", text):
            got = re.findall(r'"([A-Za-z][A-Za-z0-9_]*)"', block)
            if "base" in got and "nativeFile" in got:      # 只认载具白名单那个 allowed
                fields = tuple(got)
                break
        if not fields:
            info["note"] = "mod_loader.py 里没找到载具字段白名单，按 0.9.5 旧格式写"
            return info
        info.update(found=True, fields=fields)
        if "techTreeBeside" in fields:
            info.update(schema="new", version="0.9.5+",
                        note="mod_loader 载具白名单含 techTreeBeside（0.9.5+ 新 schema），按新格式写")
        elif "country" in fields or "gold" in fields:
            info.update(note="mod_loader 载具白名单含 country/gold（0.9.5 旧 schema），按旧格式写")
        else:
            info.update(version="0.9.5（无 country/gold）",
                        note="mod_loader 载具白名单既无 techTreeBeside 也无 country/gold，"
                             "只写两版都认的字段")
        return info

    def _cross_mod_allowed(self, info=None):
        info = info if info is not None else self._cross_mod_probe()
        return set(info.get("fields") or self.MOD_FIELDS_095)

    def _cross_mod_spec(self, ent):
        """任意一版 vehicles.json 条目 → 内部 spec（这样两版格式可以互相重渲染）。"""
        cat = _load_catalog()
        eid = str(ent.get("id") or "")
        base = str(ent.get("base") or "")
        native = str(ent.get("nativeFile") or "")
        country = str(ent.get("country") or "")
        base_entry = cat.get(base.lower()) or {}
        # 母体单位：新格式从 nativeFile 文件名反推；旧格式 base 本身就是母体
        src = native.rsplit("/", 1)[-1][:-4] if native else ""
        if not src:
            src = base
        src_entry = cat.get(src.lower()) or {}
        page = str(base_entry.get("shopGroup") or src_entry.get("shopGroup") or "")
        if not country:
            country = str(base_entry.get("country") or src_entry.get("country") or "")
        try:
            gold = int(ent.get("gold") or 10000)
        except Exception:
            gold = 10000
        return {
            "id": eid, "display_name": str(ent.get("displayName") or eid)[:100],
            "src": src, "base": base, "country": country, "gold": gold, "page": page,
            "rank": src_entry.get("rank", base_entry.get("rank")),
            "cls": str(src_entry.get("class") or base_entry.get("class") or ""),
            "br": src_entry.get("battleRating", base_entry.get("battleRating")),
            "native": native,
            "silver": ent.get("silver", src_entry.get("silver", base_entry.get("silver"))),
            "research": ent.get("research", src_entry.get("research", base_entry.get("research"))),
            "techTreeBeside": str(ent.get("techTreeBeside") or ""),
            "exclusive_text": str(ent.get("exclusiveText") or ""),
            "new_release_badge": ent.get("newReleaseBadge") is True,
        }

    def _cross_mod_shell_host(self, page, country, rank, cls=""):
        """0.9.5+ 换壳母体：目标国 + 同商店页 + 等级最接近 + 同类目优先的现役（研发线）载具。

        返回 data/unit-catalog.json 里的**原始键**；找不到返回空串。
        """
        if not page or not country:
            return ""
        orig = _catalog_original()
        best, best_key = "", None
        for low, entry in _load_catalog().items():
            if str(entry.get("country") or "") != country:
                continue
            if str(entry.get("shopGroup") or "") != page:
                continue
            if entry.get("masterUnit") or entry.get("slaveUnits"):      # 分体载具不能当 base
                continue
            if str(entry.get("class") or "") == "exp_human":
                continue
            if entry.get("inShop") is False or entry.get("normalResearch") is False:
                continue
            score = 0
            if cls and str(entry.get("class") or "") == cls:
                score += 1000                                          # 同类目（坦克找坦克、防空找防空）
            try:
                score -= abs(int(entry.get("rank")) - int(rank)) * 100  # 等级越近越好
            except (TypeError, ValueError):
                pass
            order = entry.get("shopOrder")
            order = order if isinstance(order, int) else 999999
            key = (score, -order)                                      # 同分取科技树里更靠前的
            if best_key is None or key > best_key:
                best, best_key = low, key
        return orig.get(best, best) if best else ""

    def _cross_mod_anchor(self, base, page, country, rank, research_only=False,
                          avoid_base=False, cls=""):
        """techTreeFolderWith / economySource 的锚点：目标国 + 同商店页 + **同等级**的在售载具。

        树位（avoid_base=False）：优先母体自己（游戏自带的 M1 AGDS 就是
        `techTreeFolderWith: 自己的 base`）。
        经济（avoid_base=True）：优先**另一台**同等级研发车（照 ZBD100 的 economySource 写法），
        同类目（坦克抄坦克、防空抄防空）优先。
        没有同等级锚点返回空串（树位退回 previousUnit 研发线 / 经济退回硬写数值）。
        research_only=True 时只认研发线载具（economySource 的要求）。
        """
        cat = _load_catalog()
        base_low = str(base or "").lower()
        base_entry = cat.get(base_low) or {}
        country = str(base_entry.get("country") or country or "")
        page = str(base_entry.get("shopGroup") or page or "")
        try:
            rank = int(rank if rank is not None else base_entry.get("rank"))
        except (TypeError, ValueError):
            return ""

        def fits(entry):
            return (entry.get("rank") == rank
                    and (not research_only or entry.get("normalResearch") is not False))

        pool = self._cross_mod_pool(page, country)
        cands = [(low, entry) for low, entry in pool.items() if fits(entry)]
        cands.sort(key=lambda c: (0 if (cls and str(c[1].get("class") or "") == cls) else 1,
                                  c[1].get("shopOrder") if isinstance(c[1].get("shopOrder"), int)
                                  else 999999, c[0]))
        others = [low for low, _ in cands if low != base_low]
        base_ok = base_low in pool and fits(pool[base_low])
        if avoid_base:
            # 经济：先挑另一台**同类目**研发车；没有同类目的再退回母体自己；最后才是别的类目
            same_others = [low for low in others
                           if cls and str(pool[low].get("class") or "") == cls]
            rest = [low for low in others if low not in same_others]
            order = same_others + ([base_low] if base_ok else []) + rest
        else:
            order = ([base_low] if base_ok else []) + others
        if not order:
            return ""
        return _catalog_original().get(order[0], order[0])

    def _cross_mod_prev_unit(self, page, country, rank):
        """没有同等级锚点时退回研发线：previousUnit = 同页、等级不高于本项目的前置研发车。"""
        try:
            rank = int(rank)
        except (TypeError, ValueError):
            return ""
        pool = self._cross_mod_pool(page, country)
        cands = [(low, entry) for low, entry in pool.items()
                 if isinstance(entry.get("rank"), int) and entry["rank"] <= rank
                 and entry.get("normalResearch") is not False]
        if not cands:
            return ""
        cands.sort(key=lambda c: (-c[1]["rank"],
                                  -(c[1].get("shopOrder") if isinstance(c[1].get("shopOrder"), int)
                                    else 999999), c[0]))
        low = cands[0][0]
        return _catalog_original().get(low, low)

    def _cross_mod_pool(self, page, country):
        """目标国 + 同商店页的在售载具（{小写 id: catalog 条目}，排除分体与步兵单位）。"""
        out = {}
        if not page or not country:
            return out
        for low, entry in _load_catalog().items():
            if str(entry.get("country") or "") != country:
                continue
            if str(entry.get("shopGroup") or "") != page:
                continue
            if entry.get("masterUnit") or entry.get("slaveUnits"):
                continue
            if str(entry.get("class") or "") == "exp_human":
                continue
            if entry.get("inShop") is False:
                continue
            out[low] = entry
        return out

    def _cross_mod_native_rel(self, src):
        """母体单位 → 模组内 native/<id>.blk（全小写；新增成员路径大小写敏感）。"""
        safe = re.sub(r"[^a-z0-9_]+", "_", str(src or "").lower()).strip("_")
        return ("native/%s.blk" % safe) if safe else ""

    def _cross_mod_relocate_native(self, old_rel, new_rel):
        """把旧路径（老的 units/）的单位 blk 原样搬到 native/，返回可用的相对路径。"""
        if not old_rel or not new_rel or old_rel == new_rel:
            return new_rel or old_rel
        d = self._cross_mod_dir()
        old_path, new_path = d / old_rel, d / new_rel
        try:
            if new_path.is_file():
                if old_path.is_file() and old_path.read_bytes() == new_path.read_bytes():
                    old_path.unlink()
                return new_rel
            if old_path.is_file():
                new_path.parent.mkdir(parents=True, exist_ok=True)
                old_path.replace(new_path)
                return new_rel
        except OSError:
            pass
        return old_rel

    def _cross_mod_materialize(self, src, page):
        """把 aces 归档里的母体单位 blk **逐字节**复制成模组 native/<id>.blk（二进制原样）。

        这是 0.9.5+ 换壳的关键：base 只提供国家/等级/经济/图标，模型/装甲/武器全来自这份 blk。
        返回模组内的相对路径；取不到返回空串。
        """
        src = str(src or "")
        folder = self.MOD_SRC_DIR.get(str(page or ""))
        if not src or not folder:
            return ""
        act = self.aces.resolve("%s/%s.blk" % (folder, src))
        if act is None:
            return ""
        raw = self.aces.member_bytes(act)
        rel = self._cross_mod_native_rel(src)
        if not rel:
            return ""
        path = self._cross_mod_dir() / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
        return rel

    def _cross_mod_as_spec(self, ent):
        """入参既可能是磁盘上的条目，也可能是内部 spec；统一成 spec。"""
        if isinstance(ent, dict) and "src" in ent and "display_name" in ent:
            spec = dict(ent)
            for key, default in (("base", ""), ("country", ""), ("gold", 10000),
                                 ("page", ""), ("rank", None), ("cls", ""), ("br", None),
                                 ("native", ""), ("silver", None), ("research", None),
                                 ("techTreeBeside", ""), ("exclusive_text", ""),
                                 ("new_release_badge", False)):
                spec.setdefault(key, default)
            return spec
        return self._cross_mod_spec(ent)

    @staticmethod
    def _cross_int(node, default=0):
        try:
            return int(node)
        except Exception:
            pass
        for s in (str(node), repr(getattr(node, "value", ""))):
            digits = "".join(ch for ch in s if ch.isdigit() or ch == "-")
            if digits and digits not in ("-",):
                try:
                    return int(digits)
                except Exception:
                    pass
        return default

    @staticmethod
    def _cross_mod_country_cc(country):
        c = str(country or "").strip().lower()
        if c.startswith("country_"):
            c = c[len("country_"):]
        return "us" if c == "usa" else (c or "xx")

    def _cross_mod_alias_migrate(self):
        """把旧命名 `<src>_modbase` 的别名迁到 `<src>_<cc>_modbase`，并同步 vehicles.json 的 base。"""
        path = W.GAME / "data" / "unit-catalog.json"
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            units = data["units"]
        except Exception:
            return {"moved": 0}
        moved = {}
        import re as _re
        for uid in list(units.keys()):
            e = units.get(uid)
            if not isinstance(e, dict):
                continue
            if "modAliasFor" not in e:
                # 兼容手工/旧版建的老式别名 <src>_modbase：
                # 若 uid 已经是 <母体>_<cc>_modbase（母体在 catalog 里）则不动；否则按 country 迁。
                if not uid.endswith("_modbase"):
                    continue
                m = _re.match(r"^(.+)_([a-z]+)_modbase$", uid)
                if m and m.group(1) in units:
                    continue          # 已是新式命名
                src_old = uid[: -len("_modbase")]
                if src_old not in units:
                    continue          # 母体不在 catalog，别乱动
                new_uid = "%s_%s_modbase" % (src_old, self._cross_mod_country_cc(e.get("country")))
                if new_uid == uid:
                    continue
                units[new_uid] = e
                units.pop(uid, None)
                moved[uid] = new_uid
                continue
            if "modAliasFor" not in e:
                continue
            src = str(e.get("modAliasFor") or "")
            new_uid = "%s_%s_modbase" % (src, self._cross_mod_country_cc(e.get("country")))
            if uid == new_uid:
                continue
            units[new_uid] = e
            units.pop(uid, None)
            moved[uid] = new_uid
        if moved:
            path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            # vehicles.json 的 base 同步
            try:
                d = self._cross_mod_dir()
                vp = d / "vehicles.json"
                veh = json.loads(vp.read_text(encoding="utf-8"))
                hit = 0
                for v in veh:
                    b = str(v.get("base") or "")
                    if b in moved:
                        v["base"] = moved[b]
                        hit += 1
                if hit:
                    vp.write_text(json.dumps(veh, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                    self._cross_mod_mark([v.get("id") for v in veh], "跨国别名命名迁移")
                note("跨国复制：别名迁移 %d 个（vehicles 命中 %d）" % (len(moved), hit))
            except Exception:
                pass
        return {"moved": len(moved), "map": moved}

    def _cross_mod_ensure_alias(self, src, page, country, rank, anchor=""):
        """给飞机/直升机母体建一个「宿主别名」（catalog only），让 modregistry 跳过 wpcost/unittags 克隆。

        别名不写 wpcost/unittags、inShop=False：科技树/AI 都不会把它当可见载具；
        它只负责让 mod 的 base 通过 mod_loader 校验，从而 wpcost 用我们写进 char 的母体克隆。
        """
        src = str(src or "").strip().lower()
        if not src or page not in ("aviation", "helicopters"):
            return ""
        cc = self._cross_mod_country_cc(country)
        alias = "%s_%s_modbase" % (src, cc)
        path = W.GAME / "data" / "unit-catalog.json"
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            units = data["units"]
        except Exception as exc:
            note("跨国复制：读 unit-catalog.json 失败（别名跳过）：%r" % (exc,))
            return ""
        if alias in units:
            return alias
        base = units.get(src)
        if not isinstance(base, dict):
            return ""
        bak = path.with_suffix(".json.bak-wttool-alias")
        if not bak.exists():
            try:
                bak.write_bytes(path.read_bytes())
            except Exception:
                pass
        ent = copy.deepcopy(base)
        ent.update(country=str(country or base.get("country") or ""),
                   shopGroup=str(page), inShop=False, normalResearch=False,
                   masterUnit="", slaveUnits=[], gold=0, gift="", event="",
                   requiredUnlock="", starter=False, marketplaceItemdefId=0, bundleGroup="")
        if anchor:
            ent["previousUnit"] = str(anchor).lower()
        ent["modAliasFor"] = src          # 标记（backend 不读，仅本工具辨识）
        units[alias] = ent
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, path)
        note("跨国复制：catalog 别名已建 %s ← %s（%s/%s）" % (alias, src, country, page))
        return alias

    def _cross_mod_sync_char(self, entries):
        """把母体的 wpcost/unittags 克隆进 char（别名宿主的前提），走正式安装落盘。"""
        pairs = []
        for ent in entries or []:
            if not isinstance(ent, dict):
                continue
            base = str(ent.get("base") or "")
            if not base.endswith("_modbase"):
                continue
            m = re.match(r"^(.+?)_([a-z]+)_modbase$", base)
            mother = m.group(1) if m else base[: -len("_modbase")]
            pairs.append((str(ent.get("id")), mother))
        if not pairs:
            return {"ok": True, "count": 0}
        try:
            wc = self.char.load(W.WPC)
            ut = self.char.load("config/unittags.blk")
            written = 0
            for mod_id, mother in pairs:
                src = W.first(wc, mother)
                if src is None:
                    continue
                wc[W.Name.of(mod_id)] = [copy.deepcopy(src)]
                usrc = W.first(ut, mother)
                if usrc is not None:
                    ublk = copy.deepcopy(usrc)
                    for f in ("country", "operatorCountry"):
                        if W.first(ublk, f) is not None:
                            W.set_str(ublk, f, "country_usa")
                    ut[W.Name.of(mod_id)] = [ublk]
                written += 1
            if not written:
                return {"ok": True, "count": 0}
            self.char.put(W.WPC, wc)
            self.char.put("config/unittags.blk", ut)
            # lang：给「母体预设名」补 weapons/<preset> 行（复制武器真实语言行），
            # 否则挂载下拉会显示 f_15ia_r73_default 这种内部 id。
            lang_added = 0
            for mod_id, mother in pairs:
                try:
                    blk_rel = W.unit_rel(mod_id, "air") or ("gamedata/flightmodels/%s.blk" % mod_id)
                    if not blk_rel:
                        continue
                    t = self.aces.load(blk_rel)
                    presets = W.all_of(W.first(t, "weapon_presets"), "preset") or []
                    for pr in presets:
                        pname = str(W.gvt(pr, "name") or "")
                        pblk = str(W.gvt(pr, "blk") or "")
                        if not pname or not pblk:
                            continue
                        try:
                            pt = self.aces.load(pblk)
                        except Exception:
                            continue
                        weapons = W.all_of(pt, "Weapon") if isinstance(pt, dict) else []
                        src_id = ""
                        # 新格式：preset 只有 slot/preset 名，真正的武器 blk 在单位 blk 的
                        # WeaponSlots/WeaponSlot[index]/WeaponPreset[name]/Weapon/blk。
                        slots = W.all_of(W.first(t, "WeaponSlots"), "WeaponSlot") or []
                        slot_map = {}
                        for s in slots:
                            try:
                                slot_map[self._cross_int(W.first(s, "index"))] = s
                            except Exception:
                                pass
                        for wp in weapons or []:
                            b = str(W.gvt(wp, "blk") or "")
                            if b and "dummy" not in b.lower():
                                src_id = b.rsplit("/", 1)[-1].rsplit(".", 1)[0]
                                break
                            try:
                                slot = slot_map.get(self._cross_int(W.first(wp, "slot")))
                            except Exception:
                                slot = None
                            want = str(W.gvt(wp, "preset") or "")
                            if slot is None or not want:
                                continue
                            for sp in W.all_of(slot, "WeaponPreset") or []:
                                if str(W.gvt(sp, "name")) != want:
                                    continue
                                for ww in W.all_of(sp, "Weapon") or []:
                                    b2 = str(W.gvt(ww, "blk") or "")
                                    if b2 and "dummy" not in b2.lower():
                                        src_id = b2.rsplit("/", 1)[-1].rsplit(".", 1)[0]
                                        break
                                break
                            if src_id:
                                break
                        if not src_id:
                            # 兜底：wpcost 里母体预设条目自带 sum_weapons（武器名→数量），
                            # 直接拿第一个武器名去复制语言行，覆盖所有预设。
                            try:
                                mnode = W.first(wc, mother)
                                wentry = W.first(W.first(mnode, "weapons"), pname) \
                                    if isinstance(mnode, dict) else None
                                sw = W.first(wentry, "sum_weapons") if isinstance(wentry, dict) else None
                                if isinstance(sw, dict):
                                    for k in sw.keys():
                                        src_id = str(k)
                                        break
                            except Exception:
                                src_id = ""
                        if not src_id:
                            continue
                        try:
                            r = W.lang_add_key(self.lang, src_id, pname, prefer="weaponry")
                            lang_added += len(r.get("keys") or [])
                        except Exception:
                            continue
                except Exception:
                    continue
            rep = self.install("crossair-alias")
            return {"ok": bool(rep.get("ok")), "count": written,
                    "langKeys": lang_added, "error": rep.get("error")}
        except Exception as exc:
            return {"ok": False, "count": 0, "error": repr(exc)}

    def _cross_mod_render(self, ent, info=None):
        """任意一版条目（或内部 spec）→ 目标版 mod_loader 认的字段集合（0.9.5 / 0.9.5+ 双向可转）。

        0.9.5+ 优先「母体当 base + country 覆盖」（本构建 mod_loader 两者都允许）：
          弹药/发动机传动改装、图标全部来自母体，避免换成"目标国宿主"后改装错配；
          若 mod_loader 不允许 country 才退回旧写法（宿主车 + nativeFile + 锚点）：
          * `rank` + `battleRating` 显式写（母体是别人的车，不能指望继承）；
          * 经济走 `economySource`（同国/同页/同等级的研发载具），拿不到才硬写 silver/research；
          * 树位走 `techTreeFolderWith`（同折叠组，M1 AGDS 挂 ADATS 那种），
            没有同等级锚点才退回 `previousUnit` 研发线（ZBD100 挂 ZBD04A 那种）；
          * 单位 blk 放 `native/` 子目录；可选 `exclusiveText` / `newReleaseBadge`。
        """
        info = info if info is not None else self._cross_mod_probe()
        allowed = self._cross_mod_allowed(info)
        spec = self._cross_mod_as_spec(ent)
        orig = _catalog_original()
        out = {"id": spec["id"], "displayName": spec["display_name"]}
        if info.get("schema") == "new":
            cat = _load_catalog()
            base = spec["base"]
            base_entry = cat.get(str(base).lower()) or {}
            # ★ 直接模式（本构建的 mod_loader 同时允许 base 与 country）：
            #   用「母体本人当 base + country 覆盖目标国」，
            #   这样 modregistry 的 wpcost/unittags 克隆都来自母体 →
            #   弹药（弹种/弹药改装）和发动机/传动改装与母体一致，
            #   不会再出现"移植后无炮弹 / 动力系统装不上"。
            if "country" in allowed and spec.get("country") in REAL_COUNTRIES and base:
                out["base"] = orig.get(str(base).lower(), str(base))
                out["country"] = spec["country"]
                page = str(base_entry.get("shopGroup") or spec["page"] or "")
                rank = spec.get("rank")
                if not (type(rank) is int and 1 <= rank <= 9):
                    rank = base_entry.get("rank")
                if type(rank) is int and 1 <= rank <= 9:
                    out["rank"] = rank
                br = spec.get("br")
                if type(br) in (int, float) and 1 <= br <= 15:
                    out["battleRating"] = float(br)
                gold = spec.get("gold")
                if type(gold) is int and 0 <= gold <= 1000000:
                    out["gold"] = gold
                for key in ("silver", "research"):
                    value = spec.get(key)
                    if type(value) is int and value >= 0:
                        out[key] = value
                src = str(spec["src"] or "")
                if src:
                    native = str(spec["native"] or "")
                    want = self._cross_mod_native_rel(src) if src else ""
                    if native and want:
                        native = self._cross_mod_relocate_native(native, want)
                    if not native:
                        native = self._cross_mod_materialize(src, page)
                    if not native:
                        raise ValueError("从归档复制母体 %s 的单位 blk 失败" % src)
                    out["nativeFile"] = native
                label = str(spec.get("exclusive_text") or "")
                if label:
                    out["exclusiveText"] = label
                if spec.get("new_release_badge") is True:
                    out["newReleaseBadge"] = True
                return {k: v for k, v in out.items() if k in allowed}

            if (not base or str(base_entry.get("country") or "") != spec["country"]
                    or str(base_entry.get("shopGroup") or "") != spec["page"]):
                base = self._cross_mod_shell_host(spec["page"], spec["country"],
                                                  spec["rank"], spec["cls"])
                if not base:
                    raise ValueError("目标国 %s 没有可当母体的 %s 载具"
                                     % (spec["country"], spec["page"]))
                base_entry = cat.get(str(base).lower()) or {}
            out["base"] = orig.get(str(base).lower(), str(base))
            page = str(base_entry.get("shopGroup") or spec["page"] or "")
            country = str(base_entry.get("country") or spec["country"] or "")
            # 1) 档位 / 分房：显式写死，避免跟母体走
            rank = spec.get("rank")
            if not (type(rank) is int and 1 <= rank <= 9):
                rank = base_entry.get("rank")
            if type(rank) is int and 1 <= rank <= 9:
                out["rank"] = rank
            br = spec.get("br")
            if type(br) in (int, float) and 1 <= br <= 15:
                out["battleRating"] = float(br)
            # 2) 单位 blk：母体自己的模型/装甲/武器，放 native/（全小写、二进制原样）
            src = str(spec["src"] or "")
            native = str(spec["native"] or "")
            want = self._cross_mod_native_rel(src) if src else ""
            if native and want:
                native = self._cross_mod_relocate_native(native, want)
            # 【飞机/直升机必须自带 nativeFile】原版这类单位的 blk 在
            # gamedata/flightmodels/<unit>.blk；而游戏 backend/mod_loader.py 的「继承 base」
            # 回退路径是 gamedata/units/flightmodels/<base>.blk（归档里没有这个目录）→ 一旦
            # 条目没写 nativeFile，mod_loader 直接抛「未找到基型原生单位文件」，
            # **整个 wt_cross_nation 包全部载具一起加载失败**（坦克/舰船的回退路径存在，所以只有
            # 飞机、直升机炸）。因此这两类即使是「本国复制」（src == base）也必须复制一份 blk。
            need_native = bool(src) and (str(base) == "" or src.lower() != str(base).lower()
                                         or page in ("aviation", "helicopters"))
            if not native and need_native:
                native = self._cross_mod_materialize(src, page)
                if not native:
                    raise ValueError("从归档复制母体 %s 的单位 blk 失败（0.9.5+ 换壳需要它）" % src)
            if native:
                out["nativeFile"] = native
            # 3) 经济：economySource 优先（同国/同页/同等级的**另一台**研发车），拿不到才写死数值
            econ = self._cross_mod_anchor(base, page, country, rank,
                                          research_only=True, avoid_base=True,
                                          cls=str(spec.get("cls") or ""))
            if econ:
                out["economySource"] = econ
            else:
                for key in ("silver", "research"):
                    value = spec.get(key)
                    if type(value) is int and value >= 0:
                        out[key] = value
            # 4) 树位：同折叠组（M1 AGDS 挂 ADATS）；没有同等级锚点才退回研发线
            anchor = self._cross_mod_anchor(base, page, country, rank)
            if anchor:
                out["techTreeFolderWith"] = anchor
            else:
                prev = self._cross_mod_prev_unit(page, country, rank)
                if prev:
                    out["previousUnit"] = prev
            # 5) 独占/作者声明、新载具角标
            label = str(spec.get("exclusive_text") or "")
            if label:
                out["exclusiveText"] = label
            if spec.get("new_release_badge") is True:
                out["newReleaseBadge"] = True
            # 飞机/直升机：base 写「宿主别名」，让客户端 modregistry 跳过 wpcost 克隆，
            # 直接用工具写进 char 的母体 wpcost（挂载/经济全继承母体）。
            if page in ("aviation", "helicopters") and src:
                alias = self._cross_mod_ensure_alias(
                    src, page, country, out.get("rank") or rank or 0,
                    out.get("techTreeFolderWith") or out.get("previousUnit") or "")
                if alias:
                    out["base"] = alias
        else:
            src = spec["src"]
            in_cat = str(src).lower() in _load_catalog()
            if in_cat:
                out["base"] = orig.get(str(src).lower(), str(src))
            elif spec["native"]:
                out["base"] = orig.get(str(spec["base"]).lower(), str(spec["base"]))
            else:
                raise ValueError("母体 %s 不在 catalog 且没有可用的单位 blk 副本" % src)
            if "country" in allowed and spec["country"]:
                out["country"] = spec["country"]
            premium = "gold" in allowed and "country" in allowed
            if premium:                       # 0.9.5：金鹰高级载具栏
                out["gold"] = spec["gold"]
            if spec["native"]:
                out["nativeFile"] = spec["native"]
            if not premium:                   # 没有 gold 的旧版：按研发载具写经济值
                for key in ("silver", "research"):
                    value = spec.get(key)
                    if type(value) is int and value >= 0:
                        out[key] = value
        return {k: v for k, v in out.items() if k in allowed}

    def _cross_mod_save(self, entries):
        """把条目集合按**探测到的 mod_loader 版本**写进 Mod/wt_cross_nation/。

        同时留一份 vehicles.095.json（0.9.5 旧白名单渲染），切回 0.9.5 时改回文件名即可。
        """
        info = self._cross_mod_probe()
        rendered = [self._cross_mod_render(e, info) for e in entries if isinstance(e, dict)]
        # 写盘前最后一道闸：飞机/直升机条目必须带 nativeFile（见 _cross_mod_render 里的说明）。
        # 天然缺失说明母体 blk 取不到，宁可不写也不要写出「整包加载失败」的 vehicles.json。
        if info.get("schema") == "new":
            cat = _load_catalog()
            for ent in rendered:
                base_entry = cat.get(str(ent.get("base") or "").lower()) or {}
                if str(base_entry.get("shopGroup") or "") in ("aviation", "helicopters") \
                        and not ent.get("nativeFile"):
                    raise ValueError("飞机/直升机副本缺少 nativeFile（会让游戏整包加载失败）：%s"
                                     % ent.get("id"))
        d = self._cross_mod_dir()
        d.mkdir(parents=True, exist_ok=True)
        new = info.get("schema") == "new"
        # 0.9.5+ 白名单没有 country/gold/shopAnchor：混进去会让 mod_loader 直接报
        # 「未知载具字段」→ **整个 wt_cross_nation 包加载失败**（实测 2026-12-06 的
        # mod_wt_cross_nation_j_35_china 就是这么把整包弄挂的）。写盘前强校验：
        dropped_bad = []
        kept = []
        legacy_keys = ("country", "gold", "shopAnchor")
        for ent in rendered:
            if not isinstance(ent, dict):
                continue
            if new:
                for k in legacy_keys:
                    ent.pop(k, None)
            # nativeFile 存在性：两版都校验（0.9.5 的 mod_loader 同样会因为
            # nativeFile 指向的文件不存在而整包加载失败）。
            native = str(ent.get("nativeFile") or "")
            if native and not (d / native).is_file():
                dropped_bad.append((ent.get("id"), "nativeFile 不存在：" + native))
                continue
            kept.append(ent)
        rendered = kept
        if dropped_bad:
            note("跨国复制：丢弃 %d 个无效条目（否则整包加载失败）：%s"
                 % (len(dropped_bad), dropped_bad[:6]))
        self._cross_mod_save_dropped = dropped_bad
        mod_json = {
            "apiVersion": 1,
            "id": self.CROSS_MOD_ID,
            "name": "跨国复制（高级载具）",
            "version": "1.2.0",
            "description": ("把载具克隆到目标国科技树：base=目标国同型现役车（国家/等级/经济/图标），"
                            "nativeFile=母体单位 blk（原车模型/武器），rank/battleRating 显式，"
                            "economySource 抄同国同等级研发车经济，techTreeFolderWith 进同折叠组。"
                            "0.9.5+ 新 schema；0.9.5 请用 vehicles.095.json 覆盖 vehicles.json"
                            "（见 README.md）。" if new else
                            "把载具复制到目标国家的高级载具栏，金币购买，等级/面板沿用母体。"
                            "0.9.5 旧 schema；0.9.5+ 请删除 country/gold 或改用工具自动改写。"),
            "defaultEnabled": True,
            "vehicles": "vehicles.json",
        }
        (d / "mod.json").write_text(
            json.dumps(mod_json, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (d / "vehicles.json").write_text(
            json.dumps(rendered, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        legacy_note = ""
        try:                                   # 0.9.5 回退副本（从**已渲染**的条目转，路径/母体才一致）
            legacy = [self._cross_mod_render(e, {"schema": "old",
                                                 "fields": list(self.MOD_FIELDS_095)})
                      for e in rendered]
            (d / "vehicles.095.json").write_text(
                json.dumps(legacy, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        except Exception as exc:
            legacy_note = "；vehicles.095.json 生成失败：%s" % str(exc)[:120]
        note("跨国复制：mod_loader 探测 = %s，按%s写入 %d 条（%s）%s"
             % (info["version"], "0.9.5+ 新格式" if new else "0.9.5 旧格式", len(rendered),
                info["note"], legacy_note))
        if new:
            try:
                info["aliasMigrate"] = self._cross_mod_alias_migrate()
            except Exception as exc:
                info["aliasMigrate"] = {"error": repr(exc)}
            try:
                info["charSync"] = self._cross_mod_sync_char(rendered)
            except Exception as exc:
                info["charSync"] = {"ok": False, "error": repr(exc)}
            if not info["charSync"].get("ok", True):
                note("跨国复制：char 克隆同步失败（挂载可能继承宿主）：%s"
                     % str(info["charSync"].get("error"))[:200])
        return info

    # ---------------------------------------------------------------- Mod 改动的「待生效」标记
    # Mod/ 目录的改动不经过 aces/char 内存包，所以以前跨国复制后 /api/pending 是空的、
    # 「保存并安装」永远是灰的，玩家以为没保存。这里给 Mod 改动单独记一个标记：
    # 游戏下次启动时 prepare_mods + rebuild_mod_resources 会写 data/client-build.json 和
    # work/mod-runtime/registry.json —— 这两个文件比标记新，就说明改动已经被消费，标记作废。
    def _cross_mod_pending_path(self):
        return Path(W.WT_HOME) / "work" / "mod-pending.json"

    def _cross_mod_mark(self, ids, reason=""):
        """记下「Mod 目录改了哪些副本、还没被游戏重建消费」。失败不影响主流程。"""
        try:
            path = self._cross_mod_pending_path()
            path.parent.mkdir(parents=True, exist_ok=True)
            old = {}
            try:
                old = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                old = {}
            acc = set(str(x) for x in (old.get("ids") or []))
            acc.update(str(x) for x in (ids or []) if x)
            path.write_text(json.dumps({"at": time.time(), "ids": sorted(acc),
                                        "reason": str(reason or "")},
                                       ensure_ascii=False, indent=1), encoding="utf-8")
        except Exception as exc:
            note("跨国复制：写 Mod 待生效标记失败：%r" % (exc,))

    def mods_pending_state(self):
        """Mod 改动是否还没生效（= 游戏还没重建资源）。给 /api/status、/api/pending 用。"""
        state = {"pending": False, "count": 0, "ids": [], "at": None,
                 "reason": "", "bakedAt": None, "value": 0}
        try:
            path = self._cross_mod_pending_path()
            if not path.is_file():
                return state
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return state
        try:
            at = float(data.get("at") or 0)
        except (TypeError, ValueError):
            at = 0.0
        baked = 0.0
        for rel in ("data/client-build.json", "work/mod-runtime/registry.json"):
            try:
                baked = max(baked, (Path(W.GAME) / rel).stat().st_mtime)
            except Exception:
                pass
        ids = [str(x) for x in (data.get("ids") or [])]
        state.update(at=at or None, ids=ids, count=len(ids),
                     reason=str(data.get("reason") or ""), bakedAt=baked or None)
        if baked >= at and at > 0:          # 游戏已经重建过 → 改动已生效，标记作废
            try:
                path.unlink()
            except Exception:
                pass
            return state
        # value：给前端「已改 N 项」用的计数值（至少 1，方便按钮亮）
        state.update(pending=True, value=max(1, len(ids)))
        return state

    def _cross_mod_vid(self, base, country):
        name = "mod_%s_%s_%s" % (self.CROSS_MOD_ID, base, country.replace("country_", ""))
        return name.lower()[:48].rstrip("_")

    def _cross_mod_dup_vid(self, base, country, seq):
        """「复制载具」用的唯一 id：seq<=0 用基础 id，否则末尾追加 _1/_2…；
        拼接后总长不超过 48（超了截短 base 部分，国家/序号后缀保持完整）。"""
        if int(seq) <= 0:
            return self._cross_mod_vid(base, country)
        prefix = "mod_%s_" % self.CROSS_MOD_ID                 # 固定前缀（20 字符）
        cc = str(country).replace("country_", "")
        fixed = "_%s_%d" % (cc, int(seq))                      # 国家 + 序号，必须完整
        b = str(base).lower()[:max(1, 48 - len(prefix) - len(fixed))].rstrip("_")
        vid = (prefix + b + fixed).lower()
        while len(vid) > 48 and len(b) > 1:                    # 兜底再砍 base
            b = b[:-1]
            vid = (prefix + b + fixed).lower()
        return vid

    def _cross_mod_add(self, base, country, gold, display_name=""):
        """把母体 base 克隆到目标国科技树（写 Mod/wt_cross_nation/vehicles.json）。

        按 _cross_mod_probe 探测到的 mod_loader 版本写对应格式：
          0.9.5  ：base=母体 + country/gold（金币高级载具栏，沿用老行为）
          0.9.5+ ：base=目标国同型现役车 + nativeFile=native/<母体>.blk + rank/battleRating
                   + economySource（同国同等级研发车）+ techTreeFolderWith（同折叠组）
        base 不在 unit-catalog 里的「隐藏载具」也支持（放宽了原来的硬拒绝）：
        这类单位在游戏里没有 wpcost 条目，直接当 base 会让 mod_loader 整包报错、
        连带现有高级载具全部消失；所以改用
          base = 同型现役车（提供 wpcost/图标/rank/BR 模板）
          nativeFile = 该隐藏载具自己的 blk（模型/装甲/武器全用它）
        """
        cat = _load_catalog()
        key = str(base).lower()
        if country not in REAL_COUNTRIES:
            return {"ok": False, "error": "未知国家 %s" % country}
        try:
            gold = int(gold)
        except Exception:
            return {"ok": False, "error": "金币价必须是整数"}
        if not 0 <= gold <= 1000000:
            return {"ok": False, "error": "金币价必须在 0～1000000"}
        info = self._cross_mod_probe()
        if key not in cat:
            unit = next((u for u in (self.units or [])
                         if str(u.get("id") or "").lower() == key), None)
            if unit is None:
                return {"ok": False, "error": "catalog 和单位索引里都没有 %s" % base}
            reason = self._hidden_drop_reason(unit)
            if reason:
                return {"ok": False, "error": "%s 不适合：%s" % (base, reason)}
            entries = self._cross_mod_load()
            used = {str(e.get("id")) for e in entries if isinstance(e, dict)}
            rel = self._cross_mod_native_rel(key) or ("units/%s.blk" % key)
            if any(isinstance(e, dict) and e.get("nativeFile") in (rel, "units/%s.blk" % key)
                   for e in entries):
                return {"ok": False, "error": "已存在（nativeFile=%s）" % rel}
            spec, err = self._cross_mod_hidden_entry(unit, country, gold, display_name,
                                                    used, True)
            if err:
                return {"ok": False, "error": err}
            try:
                rendered = self._cross_mod_render(spec, info)
            except Exception as exc:
                return {"ok": False, "error": str(exc)[:200]}
            entries.append(rendered)
            self._cross_mod_save(entries)
            self._cross_mod_mark([rendered.get("id")], "跨国复制：新增隐藏载具")
            return {"ok": True, "id": rendered.get("id"), "count": len(entries),
                    "modLoader": info["version"], "schema": info["schema"],
                    "host": rendered.get("base"),
                    "nativeFile": rendered.get("nativeFile", ""),
                    "note": "隐藏载具已按 %s 格式写入 Mod/wt_cross_nation（宿主 %s）；重启游戏后生效"
                            % (info["version"], rendered.get("base"))}
        entry = cat[key]
        if entry.get("masterUnit") or entry.get("slaveUnits"):
            return {"ok": False, "error": "%s 是分体载具，不能当母体" % base}
        if str(entry.get("class") or "") == "exp_human":
            return {"ok": False, "error": "%s 是步兵/飞行员单位，不能当载具" % base}
        vid = self._cross_mod_vid(base, country)
        entries = self._cross_mod_load()
        if any(e.get("id") == vid for e in entries):
            return {"ok": False, "error": "已存在 %s" % vid}
        if not display_name:
            display_name = (N.display(base) or base) if hasattr(N, "display") else base
        spec = {"id": vid, "display_name": str(display_name)[:100],
                "src": key, "base": key, "country": country, "gold": gold,
                "page": str(entry.get("shopGroup") or ""),
                "rank": entry.get("rank"), "cls": str(entry.get("class") or ""),
                "br": entry.get("battleRating"), "native": "",
                "silver": entry.get("silver"), "research": entry.get("research"),
                "techTreeBeside": "", "exclusive_text": self.CROSS_EXCLUSIVE_TEXT,
                "new_release_badge": True}
        try:
            rendered = self._cross_mod_render(spec, info)
        except Exception as exc:
            return {"ok": False, "error": str(exc)[:200]}
        entries.append(rendered)
        self._cross_mod_save(entries)
        self._cross_mod_mark([vid], "跨国复制：新增副本")
        if info["schema"] == "new":
            fmt = ("0.9.5+ 换壳（base=%s / rank=%s / BR=%s / native=%s / economySource=%s / "
                   "techTreeFolderWith=%s）"
                   % (rendered.get("base"), rendered.get("rank", ""),
                      rendered.get("battleRating", ""), rendered.get("nativeFile", ""),
                      rendered.get("economySource", ""),
                      rendered.get("techTreeFolderWith", "")))
        else:
            fmt = ("0.9.5（country=%s / gold=%s 高级载具栏）"
                   % (rendered.get("country", ""), rendered.get("gold")))
        return {"ok": True, "id": vid, "count": len(entries), "modLoader": info["version"],
                "schema": info["schema"], "format": fmt,
                "note": "已按 %s 格式写入 Mod/wt_cross_nation；重启游戏后生效" % info["version"]}

    # ------------------------------------------------------------ 隐藏载具批量进高级栏
    def _hidden_drop_reason(self, unit, include_props=False):
        """隐藏单位该不该排除；返回原因（空串=保留）。"""
        low = str(unit.get("id") or "").lower()
        if not low:
            return "没有 id"
        if low.startswith("mod_"):
            return "工具自己生成的 mod 单位（不是游戏原生隐藏载具）"
        for sub in HIDDEN_BAD_SUB:
            if sub in low:
                return "id 含 %s" % sub
        for pre in HIDDEN_BAD_PRE:
            if low.startswith(pre):
                return "id 以 %s 开头" % pre
        kind = str(unit.get("kind") or "")
        if kind == "human":
            return "human（步兵/飞行员武器单位，不是载具，mod API 无对应资源家族）"
        if kind not in ("tank", "air", "ship", "helicopter"):
            return "未知类型 %r" % kind
        if not include_props and any(kw in low for kw in HIDDEN_PROP_KW):
            return "场景道具/残骸/车厢（不是可驾驶载具）"
        return ""

    def _cross_mod_hosts(self, page):
        """某商店页（army/aviation/helicopters/ships/boats）可当经济宿主的现役车列表。"""
        cache = getattr(self, "_cross_host_cache", None)
        if cache is None:
            cache = self._cross_host_cache = {}
        if page in cache:
            return cache[page]
        cat = _load_catalog()
        orig = _catalog_original()
        out = []
        for low, entry in cat.items():
            if str(entry.get("shopGroup") or "") != page:
                continue
            if entry.get("masterUnit") or entry.get("slaveUnits"):
                continue
            if str(entry.get("class") or "") == "exp_human":
                continue
            out.append((orig.get(low, low), entry))
        cache[page] = out
        return out

    def _cross_mod_host_for(self, unit):
        """给隐藏载具挑宿主：同商店页 + 同国别优先 + id 最长公共前缀 + 同类目加分。"""
        kind = str(unit.get("kind") or "")
        if kind == "ship":
            pages = (["boats", "ships"] if unit.get("water") == "绿水" else ["ships", "boats"])
        elif kind == "air":
            pages = ["aviation"]
        elif kind == "tank":
            pages = ["army"]
        elif kind == "helicopter":
            pages = ["helicopters", "aviation"]
        else:
            return None
        uid = str(unit.get("id") or "").lower()
        cn = str(unit.get("country") or "")
        cls = str(unit.get("cls") or "")
        water = unit.get("water")
        best, best_score = None, None
        for page in pages:
            for base, entry in self._cross_mod_hosts(page):
                score = 0
                if COUNTRY_CN.get(str(entry.get("country") or "")) == cn:
                    score += 2000
                score += min(_common_prefix_len(uid, base.lower()), 40) * 10
                if kind == "ship":
                    hcls, hwater = ship_classify(base, entry, self.aces,
                                                 self._unittags().get(str(base).lower()))
                    if hcls and cls and hcls == cls:
                        score += 300
                    if hwater and water and hwater == water:
                        score += 100
                elif cls and EXP_CLASS_CN.get(str(entry.get("class") or "")) == cls:
                    score += 300
                if best_score is None or score > best_score:
                    best, best_score = (base, entry), score
        return best

    def _cross_mod_hidden_entry(self, unit, country, gold, display_name, used, materialize):
        """造一条隐藏载具 **spec**（base=同型宿主 + nativeFile=自己的 blk）。

        返回的是内部 spec，由 _cross_mod_render 按 mod_loader 版本渲染成条目。
        materialize=False 是 dry-run：只算不落盘（不写 blk、不写 vehicles.json）。
        """
        host = self._cross_mod_host_for(unit)
        if not host:
            return None, "没有同型宿主（catalog 里找不到可做经济模板的现役载具）"
        base, host_entry = host
        if country not in REAL_COUNTRIES:
            country = str(host_entry.get("country") or "")
        if country not in REAL_COUNTRIES:
            return None, "国别不在游戏 10 国里"
        uid = str(unit.get("id") or "")
        blk = str(unit.get("blk") or "")
        if not blk:
            return None, "单位索引里没有 blk 路径"
        if not self.aces.resolve(blk):
            return None, "aces 归档里找不到单位 blk"
        # 飞机/直升机的飞行模型是 fm/<单位>.blk（新格式用 fmFile 显式指；老格式靠单位名约定）。
        # mod 只能换单位 blk、不能附带 fm/*.blk，所以只接受带 fmFile 的飞机。
        if str(unit.get("kind") or "") in ("air", "helicopter"):
            fm = ""
            try:
                fm = str(W.gvt(self.aces.load(blk), "fmFile") or "")
            except Exception:
                fm = ""
            if not fm:
                return None, "飞机没有 fmFile（客户端会按 fm/<新id>.blk 找飞行模型，mod 不能附带）"
            if not self.aces.resolve("gamedata/flightmodels/" + fm):
                return None, "fmFile 指向的飞行模型不在归档里"
        # mod_loader 的 id 只允许 [a-z0-9_]（h-75a-7、b-25j-30 这类带 '-' 的必须转换）
        safe = re.sub(r"[^a-z0-9_]+", "_", uid.lower()).strip("_")
        if not safe or not safe[0].isalpha():
            return None, "id 无法转成合法的 mod 载具 id"
        seq = 0
        while True:
            vid = self._cross_mod_dup_vid(safe, country, seq)
            if vid not in used:
                break
            seq += 1
            if seq > 1000:
                return None, "生成唯一 id 失败"
        used.add(vid)
        rel = self._cross_mod_native_rel(uid) or ("units/%s.blk" % uid.lower())
        if materialize:
            try:
                raw = self.aces.member_bytes(blk)
            except Exception as exc:
                return None, "读取单位 blk 失败：%s" % str(exc)[:80]
            path = self._cross_mod_dir() / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
        if not display_name:
            display_name = str(unit.get("name") or uid)
        return {
            "id": vid, "display_name": str(display_name)[:100],
            "src": uid, "base": base, "country": country, "gold": gold,
            "page": str(host_entry.get("shopGroup") or ""),
            "rank": host_entry.get("rank"), "cls": str(host_entry.get("class") or ""),
            "br": host_entry.get("battleRating"), "native": rel,
            "silver": host_entry.get("silver"), "research": host_entry.get("research"),
            "techTreeBeside": "", "exclusive_text": self.CROSS_EXCLUSIVE_TEXT,
            "new_release_badge": True,
        }, ""

    def _cross_mod_add_hidden(self, include_props=False, write=False, gold=10000):
        """把「隐藏载具」（/api/units 里 shopGroup 为空）批量加进高级载具栏。

        dry-run（write=false）只统计；write=true 才写 blk + vehicles.json。
        """
        if not self.ready:
            return {"ok": False, "error": "正在打开归档，请稍候"}
        try:
            gold = 10000 if gold in (None, "") else int(gold)
        except Exception:
            return {"ok": False, "error": "金币价必须是整数"}
        if not 0 < gold <= 1000000:
            return {"ok": False, "error": "金币价必须在 1～1000000"}
        entries = self._cross_mod_load()
        used = {str(e.get("id")) for e in entries if isinstance(e, dict)}
        have = {str(e.get("nativeFile")) for e in entries if isinstance(e, dict)}
        hidden = [u for u in (self.units or []) if str(u.get("shopGroup") or "") == ""]
        added, kinds, dropped = [], [], {}
        for unit in hidden:
            reason = self._hidden_drop_reason(unit, include_props)
            if reason:
                dropped.setdefault(reason, []).append(unit["id"])
                continue
            rel = "units/%s.blk" % str(unit.get("id") or "").lower()
            if rel in have:
                dropped.setdefault("已加过（vehicles.json 里已有该 nativeFile）", []).append(unit["id"])
                continue
            ent, err = self._cross_mod_hidden_entry(unit, "", gold, "", used, bool(write))
            if err:
                dropped.setdefault(err, []).append(unit["id"])
                continue
            added.append(ent)
            kinds.append(str(unit.get("kind") or ""))
            have.add(rel)
        info = self._cross_mod_probe()
        rendered, render_errors = [], {}
        for spec in added:
            try:
                rendered.append(self._cross_mod_render(spec, info))
            except Exception as exc:
                render_errors.setdefault(str(exc)[:120], []).append(spec["src"])
        if write and rendered:
            current = self._cross_mod_load()          # 重新读，避免覆盖期间别人的改动
            known = {str(e.get("id")) for e in current if isinstance(e, dict)}
            current.extend([e for e in rendered if e["id"] not in known])
            self._cross_mod_save(current)
            self._cross_mod_mark([e.get("id") for e in rendered], "跨国复制：隐藏载具批量写入")
            entries = current
        by_country, by_kind = {}, {}
        for ent, kind in zip(added, kinds):
            by_country[ent["country"]] = by_country.get(ent["country"], 0) + 1
            by_kind[kind] = by_kind.get(kind, 0) + 1
        for reason, ids in render_errors.items():
            dropped.setdefault(reason, []).extend(ids)
        return {
            "ok": True, "write": bool(write), "gold": gold,
            "modLoader": info["version"], "schema": info["schema"],
            "totalHidden": len(hidden), "wouldAdd": len(added),
            "added": len(rendered) if write else 0,
            "byCountry": by_country, "byKind": by_kind,
            "dropped": {r: len(ids) for r, ids in dropped.items()},
            "droppedSample": {r: ids[:8] for r, ids in dropped.items()},
            "sample": rendered[:5],
            "count": len(entries),
            "note": ("已按 %s 格式写入 Mod/wt_cross_nation/vehicles.json + units/*.blk；重启游戏后生效"
                     % info["version"] if write else "dry-run：没有改任何文件"),
        }


    def _cross_mod_duplicate(self, unit, count, gold):
        """把本国 unit 在本国高级载具栏复制 count 份（复用跨国复制的 mod 系统）。

        国家自动取 unit-catalog 的 country 字段（catalog 里是 country_xxx）；
        id 由 base + 国家生成，已被占用/重复时追加 _1、_2… 后缀，总长不超过 48。
        """
        key = str(unit or "").strip().lower()
        if not key:
            return {"ok": False, "error": "缺少 unit"}
        info = _load_catalog().get(key)
        if not isinstance(info, dict):
            return {"ok": False, "error": "catalog 里没有载具 %s" % unit}
        country = str(info.get("country") or "")
        if not country:
            return {"ok": False, "error": "载具 %s 在 catalog 里没有国家字段" % unit}
        if country not in REAL_COUNTRIES:
            return {"ok": False, "error": "未知国家 %s" % country}
        if info.get("masterUnit") or info.get("slaveUnits"):
            return {"ok": False, "error": "%s 是分体载具，不能复制" % unit}
        try:
            count = 1 if count in (None, "") else int(count)
        except Exception:
            return {"ok": False, "error": "复制数量必须是整数"}
        if not 1 <= count <= 10:
            return {"ok": False, "error": "复制数量必须在 1～10"}
        try:
            gold = 10000 if gold in (None, "") else int(gold)
        except Exception:
            return {"ok": False, "error": "金币价必须是整数"}
        if not 0 < gold <= 1000000:
            return {"ok": False, "error": "金币价必须在 1～1000000"}

        display_name = (N.display(unit) or key) if hasattr(N, "display") else key
        probe = self._cross_mod_probe()
        entries = self._cross_mod_load()
        used = {str(e.get("id")) for e in entries if isinstance(e, dict)}
        created, seq = [], 0
        while len(created) < count and seq <= 1000:
            vid = self._cross_mod_dup_vid(key, country, seq)
            seq += 1
            if vid in used:          # 基础 id 已存在（已复制过）：换下一个序号
                continue
            used.add(vid)
            try:
                entries.append(self._cross_mod_render({
                    "id": vid, "display_name": str(display_name)[:100],
                    "src": key, "base": key, "country": country, "gold": gold,
                    "page": str(info.get("shopGroup") or ""), "rank": info.get("rank"),
                    "cls": str(info.get("class") or ""), "br": info.get("battleRating"),
                    "native": "", "silver": info.get("silver"),
                    "research": info.get("research"), "techTreeBeside": "",
                    "exclusive_text": self.CROSS_EXCLUSIVE_TEXT,
                    "new_release_badge": True}, probe))
            except Exception as exc:
                return {"ok": False, "error": str(exc)[:200]}
            created.append(vid)
        if not created:
            return {"ok": False, "error": "没有可用的唯一 id（同名副本过多）"}
        self._cross_mod_save(entries)
        self._cross_mod_mark(created, "跨国复制：本国复制")
        return {"ok": True, "created": created, "country": country, "gold": gold,
                "modLoader": probe["version"], "schema": probe["schema"],
                "count": len(entries),
                "note": "已按 %s 格式写入 Mod/wt_cross_nation；重启游戏后生效" % probe["version"]}

    # 商店页 → 科技树 kind（侧视图 / 页签用）
    PAGE_KIND = {"army": "tank", "aviation": "air", "helicopters": "helicopter",
                 "ships": "ship", "boats": "ship"}

    def _cross_mod_items(self):
        """Mod/wt_cross_nation/vehicles.json → 界面用的「自定义 / 跨国载具」列表（只读）。

        0.9.5 与 0.9.5+ 两种 schema 都先用 _cross_mod_spec 归一再取字段，界面不用关心版本。
        每条带：id / displayName / nameCn（母体官方名）/ unit（母体单位）/ country /
        countryCn / page / kind / rank / br / nativeFile / fileExists / img / icon。
        **不在游戏原版 shop.blk 里**，所以科技树只能单独一栏显示（见前端 tt-custom）。
        """
        out = []
        for ent in self._cross_mod_load():
            if not isinstance(ent, dict):
                continue
            try:
                spec = self._cross_mod_spec(ent)
            except Exception:
                spec = {}
            eid = str(ent.get("id") or spec.get("id") or "")
            if not eid:
                continue
            src = str(spec.get("src") or ent.get("base") or "")
            page = str(spec.get("page") or "")
            country = str(ent.get("country") or spec.get("country") or "")
            native = str(ent.get("nativeFile") or spec.get("native") or "")
            kind = self.PAGE_KIND.get(page, "")
            if not kind and src:
                hit = next((u for u in (self.units or [])
                            if str(u.get("id") or "").lower() == src.lower()), None)
                if hit:
                    kind = str(hit.get("kind") or "")
            name_cn = ""
            try:
                if hasattr(N, "display"):
                    name_cn = str(N.display(src) or "")
            except Exception:
                name_cn = ""
            item = dict(ent)                     # 原始条目字段保留（nativeFile 等）
            # 侧视图：母体有就直出；没有（如航母）就退回单位图标 —— 避免前端 404 + 空白
            img = ""
            try:
                if kind and src and self.unit_image_bytes(kind, src):
                    img = "/api/unitimg/%s/%s" % (kind, src)
            except Exception:
                img = ""
            item.update({
                "id": eid,
                "displayName": str(ent.get("displayName") or spec.get("display_name") or eid),
                "nameCn": name_cn, "unit": src, "country": country,
                "countryCn": COUNTRY_CN.get(country, ""),
                "page": page, "kind": kind,
                "rank": spec.get("rank", ent.get("rank")),
                "battleRating": spec.get("br", ent.get("battleRating")),
                "nativeFile": native,
                "fileExists": bool(native) and (self._cross_mod_dir() / native).is_file(),
                # 跨国副本自己没有侧视图 → 用母体的；没有侧视图的单位用图标；都没有则占位图
                "img": img,
                "icon": ("%s_ico" % src) if src else "",
                "custom": True,
                "tag": "跨国/自定义",
            })
            out.append(item)
        return out

    def _cross_mod_prune_files(self, keep):
        """删掉模组目录里不再被任何条目引用的 .blk（生成的 native/units 副本）。

        vehicles.json / vehicles.095.json / mod.json / README.md 不一概处理，只清 .blk。
        返回被删列表（相对路径）。删完顺手清空目录，避免留下空 native/。
        """
        d = self._cross_mod_dir()
        if not d.is_dir():
            return []
        used = set()
        for e in keep:
            if not isinstance(e, dict):
                continue
            for key in ("nativeFile",):
                v = str(e.get(key) or "")
                if v:
                    used.add(v.replace("\\", "/").lstrip("/").lower())
        removed = []
        try:
            for p in sorted(d.rglob("*.blk")):
                rel = p.relative_to(d).as_posix()
                if rel.lower() in used:
                    continue
                try:
                    p.unlink()
                    removed.append(rel)
                except OSError:
                    pass
            # 空目录清理（native/ units/ 这些由工具生成）
            for sub in ("native", "units"):
                q = d / sub
                if q.is_dir():
                    try:
                        next(q.iterdir())
                    except StopIteration:
                        q.rmdir()
                    except OSError:
                        pass
        except Exception:
            pass
        return removed

    def _cross_mod_purge_rows(self, vid):
        """防御性清理：把与副本 id 同名的 wpcost / shop / catalog 行删掉。

        0.9.5+ 的 Mod 方案本身**不写**这三处（游戏启动时由 mod_loader 临时建），所以正常
        情况这里什么都不做；但早期版本（0.9.5「写进 wpcost + shop」方案）或手工修补可能留下
        同名行，移除时一起清干净。wpcost/shop 是内存改动，需要随后「保存并安装」才落盘，
        返回值里的 needsInstall 就是提示这个的。
        """
        res = {"wpcost": False, "shop": 0, "catalog": False, "needsInstall": False}
        # 1) wpcost
        try:
            wc = self.char.load(W.WPC)
            hit = [k for k in list(wc.keys()) if str(k).lower() == str(vid).lower()]
            for k in hit:
                wc.pop(k, None)
            if hit:
                self.char.put(W.WPC, wc)
                res["wpcost"] = True
                res["needsInstall"] = True
        except Exception:
            pass
        # 2) shop.blk（任何国家/分支的 range 里）
        try:
            shop = self.char.load("config/shop.blk")
            hit = 0
            for cname in list(shop.keys()):
                cnode = W.first(shop, cname)
                if not isinstance(cnode, dict):
                    continue
                for br in list(cnode.keys()):
                    bnode = W.first(cnode, br)
                    blocks = W.first(bnode, "range") if isinstance(bnode, dict) else None
                    for blk in (blocks if isinstance(blocks, list) else [blocks]):
                        if not isinstance(blk, dict):
                            continue
                        for uk in [k for k in blk.keys() if str(k).lower() == str(vid).lower()]:
                            blk.pop(uk, None)
                            hit += 1
            if hit:
                self.char.put("config/shop.blk", shop)
                self._shop_tree = None
                _cache_drop("techtree")
                res["shop"] = hit
                res["needsInstall"] = True
        except Exception:
            pass
        # 3) data/unit-catalog.json（离线游戏的商店/科技树数据源）
        try:
            path = W.GAME / CATALOG_FILE
            raw = path.read_text(encoding="utf-8-sig")
            data = json.loads(raw)
            units = data.get("units") if isinstance(data, dict) else None
            if isinstance(units, dict):
                keys = [k for k in units.keys() if str(k).lower() == str(vid).lower()]
                if keys:
                    for k in keys:
                        units.pop(k, None)
                    newline = "\r\n" if "\r\n" in raw else "\n"
                    text = json.dumps(data, ensure_ascii=False, indent=2)
                    if newline != "\n":
                        text = text.replace("\n", newline)
                    if raw.endswith(newline):
                        text += newline
                    tmp = path.with_name(path.name + ".tmp")
                    tmp.write_text(text, encoding="utf-8")
                    os.replace(tmp, path)
                    res["catalog"] = True
                    _catalog_invalidate()
        except Exception:
            pass
        return res

    def _cross_mod_remove(self, vid):
        """移除一条自定义 / 跨国载具（**干净**：vehicles.json + 生成的 blk + 遗留 wpcost 行）。

        步骤：
          ① 从 Mod/wt_cross_nation/vehicles.json 删该条目，并按探测到的 mod_loader 版本重写
             （0.9.5+ 同时刷新 vehicles.095.json 回退副本；`_cross_mod_save` 已有逻辑不动）；
          ② 扫模组目录，删掉不再被其它条目引用的 .blk（自定义/隐藏载具的 native 副本）；
          ③ 若旧版清单 _cross_nation.json 里有同 id 记录（走 shop/wpcost 的老方案）→ 调
             cross_nation_remove 把 shop 行 / wpcost 行 / aces 文件一并撤掉（进内存，需装机）；
          ④ 防御性清 wpcost / shop / catalog 里同 id 的残留行（正常 0 条）。
        返回：{ok, count, removed, displayName, files(已删文件), wpcost, shop, catalog, needsInstall}
        """
        vid = str(vid or "").strip()
        if not vid:
            return {"ok": False, "error": "缺少 id"}
        entries = self._cross_mod_load()
        target = next((e for e in entries
                       if isinstance(e, dict) and str(e.get("id") or "") == vid), None)
        if target is None:
            return {"ok": False, "error": "Mod/wt_cross_nation/vehicles.json 里没有 id=%s" % vid}
        keep = [e for e in entries if not (isinstance(e, dict) and str(e.get("id") or "") == vid)]
        self._cross_mod_save(keep)                       # ①
        self._cross_mod_mark([vid], "跨国复制：移除副本")
        files = self._cross_mod_prune_files(keep)        # ②
        legacy = None
        try:                                             # ③
            if self._cross_find(vid):
                legacy = self._apply_one("cross_nation_remove", {"id": vid})
        except Exception as e:
            legacy = {"error": str(e)[:160]}
        rows = self._cross_mod_purge_rows(vid)           # ④
        note("跨国复制：移除 %s（剩余 %d 条；删 blk %s）"
             % (vid, len(keep), ", ".join(files) if files else "无"))
        return {"ok": True, "existed": True, "removed": vid, "count": len(keep),
                "displayName": str(target.get("displayName") or vid),
                "files": files, "legacy": legacy,
                "wpcost": rows["wpcost"], "shop": rows["shop"], "catalog": rows["catalog"],
                "needsInstall": bool(rows["needsInstall"]),
                "note": ("已从 Mod/wt_cross_nation/vehicles.json 删除，"
                         + ("并清理 %d 个生成的 blk 文件；" % len(files) if files else "没有需要清理的 blk；")
                         + ("发现遗留 wpcost/shop 行，已加入待安装改动，请点「保存并安装」。" 
                            if rows["needsInstall"] else "重启游戏后生效。"))}

    def shop_tree(self):
        """读 char.vromfs.bin/config/shop.blk（游戏科技树真身，见 docs/tech-tree-spec.md）。
        返回 {country: {type: [ [node,...], ... ]}}：外层 = range 块（研发线），内层 = 节点。
        node = {id, rank, reqAir, hasReqAir, futureReqAir, premium, children:[{id,rank}]}"""
        if self._shop_tree is not None:
            return self._shop_tree
        res = {}
        try:
            self.char.open()
            t = self.char.load("config/shop.blk")
        except Exception:
            self._shop_tree = res
            return res
        SKIP = {"rank", "reqAir", "image", "fakeReqUnitType", "fakeReqUnitImage",
                "fakeReqUnitRank", "fakeReqUnitPosXY", "reqUnlock", "futureReqAir",
                "rankPosXY", "slaveUnit", "gift", "showOnlyWhenBought",
                "showOnlyWhenAvailableForPurchase", "marketplaceItemdefId",
                "hideFeature", "event", "isClanVehicle", "reqFeature",
                "futureReqAirDesc", "customImage"}
        def keys(n):
            return [str(k) for k in n.keys()]
        def rank_of(n):
            if not isinstance(n, dict):
                return None
            for k in keys(n):
                if k == "rank":
                    s = str(W.gvt(n, k))
                    try:
                        return int(s.replace("Int(", "").replace(")", ""))
                    except Exception:
                        return None
            return None
        def str_of(n, name):
            if not isinstance(n, dict):
                return None
            for k in keys(n):
                if k == name:
                    return str(W.gvt(n, k))
            return None
        def node(nm, n):
            d = {"id": nm, "rank": rank_of(n), "children": [],
                 "reqAir": None, "hasReqAir": False, "futureReqAir": None}
            if isinstance(n, dict):
                for k in keys(n):
                    v = W.first(n, k)
                    if k == "reqAir":
                        d["reqAir"] = str(W.gvt(n, k))
                        d["hasReqAir"] = True
                    elif k == "futureReqAir":
                        d["futureReqAir"] = str(W.gvt(n, k))
                    elif k in SKIP:
                        continue
                    elif isinstance(v, dict):
                        d["children"].append({"id": k, "rank": rank_of(v)})
            # 组：rank 取第一个有 rank 的子载具
            if d["rank"] is None:
                for ch in d["children"]:
                    if ch.get("rank"):
                        d["rank"] = ch["rank"]
                        break
            return d
        for ck in keys(t):
            c = W.first(t, ck)
            if not isinstance(c, dict):
                continue
            d = res.setdefault(ck, {})
            for tk in keys(c):
                ty = W.first(c, tk)
                if not isinstance(ty, dict):
                    continue
                rng = None
                for k in keys(ty):
                    if k == "range":
                        rng = ty[k]
                        break
                if rng is None:
                    continue
                blocks = rng if isinstance(rng, list) else [rng]
                ranges = []
                for blk in blocks:
                    if not isinstance(blk, dict):
                        continue
                    ranges.append([node(k, W.first(blk, k)) for k in keys(blk)])
                d[tk] = ranges
        self._shop_tree = res
        return res

    def shop_groups(self):
        """组（折叠载具）显示名：lang.vromfs.bin → lang/units.csv 的 `shop/group/<组名>` 行。
        游戏 `getUnitGroupName()` 先查这个 key，查不到才用成员名拼接。"""
        if self._shop_groups is not None:
            return self._shop_groups
        res = {}
        try:
            self.lang.open()
            raw = self.lang.raw("lang/units.csv").decode("utf-8", "replace")
            import csv as _csv
            import io as _io
            for row in _csv.reader(_io.StringIO(raw), delimiter=";"):
                if not row:
                    continue
                k = row[0]
                if not k.startswith("shop/group/"):
                    continue
                name = ""
                if len(row) > 10 and row[10].strip():
                    name = row[10]
                elif len(row) > 1:
                    name = row[1]
                name = name.replace("\u200b", "").replace("\u200c", "").strip()
                if name:
                    res[k[len("shop/group/"):]] = name
        except Exception:
            pass
        self._shop_groups = res
        return res

    def _mod_tree_fold(self):
        """读 Mod/*/vehicles.json，返回 {锚点(lower): [{id, rank}]} —— 把 Mod 载具按
        techTreeFolderWith / techTreeBeside / previousUnit 折进锚点车的折叠组。

        只读、只返回清单；真正挂 children 由 _build_techtree() 在内存 raw 上做（不写 char）。
        """
        fold = {}
        mods_dir = W.GAME / "Mod"
        if not mods_dir.is_dir():
            return fold
        for mdir in mods_dir.iterdir():
            vj = mdir / "vehicles.json"
            if not vj.is_file():
                continue
            try:
                data = json.loads(vj.read_text(encoding="utf-8-sig"))
            except Exception:
                continue
            if not isinstance(data, list):
                continue
            for it in data:
                if not isinstance(it, dict):
                    continue
                vid = it.get("id")
                anchor = (it.get("techTreeFolderWith") or it.get("techTreeBeside")
                          or it.get("previousUnit"))
                if not vid or not anchor:
                    continue
                try:
                    rank = int(it.get("rank") or 1)
                except (TypeError, ValueError):
                    rank = 1
                fold.setdefault(str(anchor).lower(), []).append(
                    {"id": str(vid), "rank": rank})
        return fold

    def techtree(self, country=None, page_type=None):
        """按 shoptree.py（= 游戏 shoptree.nut 移植）算好的科技树布局。

        全量结果落盘（cache/techtree.json），?country=/?type= 只是在内存里切片，不再重算。
        """
        full = self._cached_view("techtree", self._build_techtree, "科技树布局") or {}
        if not country and not page_type:
            return full
        out = {}
        for ck, bucket in full.items():
            if country and ck != country:
                continue
            sub = {tk: lay for tk, lay in (bucket or {}).items()
                   if (not page_type or tk == page_type)}
            if sub:
                out[ck] = sub
        return out

    def _build_techtree(self):
        import shoptree as ST
        raw = self.shop_tree()
        # —— 把 Mod 载具折进锚点车的折叠组（纯内存，不写 char；找不到锚点宁可跳过，不弄乱原版树）
        fold = self._mod_tree_fold()
        if fold:
            anchor_map = {}   # anchor(lower) -> 目标组 node
            for ck, bucket in raw.items():
                for tk, ranges in (bucket or {}).items():
                    for rng in ranges:
                        for nd in rng:
                            anchor_map[str(nd.get("id") or "").lower()] = nd
                            # 组内折叠变体也登记：折进它的父组
                            for ch in (nd.get("children") or []):
                                anchor_map[str(ch.get("id") or "").lower()] = nd
            for anchor, modvs in fold.items():
                target = anchor_map.get(anchor)
                if target is None:
                    note(f"科技树折进：锚点 {anchor} 不在 shop.blk，跳过 {len(modvs)} 台 Mod 载具")
                    continue
                children = target.setdefault("children", [])
                existing = {str(c.get("id") or "") for c in children}
                for mv in modvs:
                    if mv["id"] in existing:
                        continue
                    children.append({"id": mv["id"], "rank": mv["rank"]})
                    existing.add(mv["id"])
        prem = {}
        for u in (self.units or []):
            try:
                prem[str(u.get("id") or "").lower()] = bool(u.get("premium"))
            except Exception:
                continue
        ckeys = list(raw.keys())
        out = {}
        for ck in ckeys:
            bucket = raw.get(ck)
            if not bucket:
                continue
            tkeys = list(bucket.keys())
            sub = {}
            for tk in tkeys:
                ranges = bucket.get(tk)
                if not ranges:
                    continue
                # premium：整条 range 内每个节点都是 reqAir==''（无研发前置）→ 该 range 是高级线
                for rng in ranges:
                    is_prem = bool(rng) and all(
                        nd.get("hasReqAir") and nd.get("reqAir") == "" for nd in rng)
                    for nd in rng:
                        nd["premium"] = is_prem
                try:
                    layout = ST.build_layout(ranges, prem)
                except Exception:
                    layout = None
                if layout:
                    # 同一个单位在布局里出现两次会把网页科技树画坏（实测：手工加进
                    # range 的单位若没有 reqAir，会被排进两条线里）。按 id 去重，保留第一个。
                    _seen = set()
                    _cells = []
                    for _c in layout.get("cells", []):
                        _cid = str(_c.get("id") or "")
                        if _cid and _cid in _seen:
                            continue
                        if _cid:
                            _seen.add(_cid)
                        _cells.append(_c)
                    layout["cells"] = _cells
                    layout["country"] = ck
                    layout["type"] = tk
                    # 组名：lang/units.csv 的 shop/group/<name>（游戏 getUnitGroupName 优先用它）
                    gp = self.shop_groups()
                    for cell in layout.get("cells", []):
                        if cell.get("group"):
                            cell["name"] = gp.get(cell.get("id"), "")
                    sub[tk] = layout
            if sub:
                out[ck] = sub
        return out

    def armor_materials_detail(self):
        """材质明细（给「复合材质成分比例」编辑用）：只返回**复合类**（没有 armorThickness/Through、
        只有成分比例的类，如 c_dural3 = {dural:0.9, dural3:0.1}）。

        来源：gamedata/damage_model/armor_classes.blk（坦克/舰船） ∪ 飞机 armorclasses.blk。
        返回 [{name, mix:{成分:比例}, source}]，按名字排序。
        """
        out = []
        seen = set()
        for rel in ("gamedata/damage_model/armor_classes.blk", W.AIR_ARMORCLASS):
            r = self.aces.resolve(rel)
            if not r:
                continue
            try:
                ac = self.aces.load(r)
            except Exception:
                continue
            cache = {}
            for k in ac.keys():
                name = str(k)
                if name in seen:
                    continue
                info = W.armorclass_info(ac, name)
                if not isinstance(info, dict) or info.get("kind") != "composite":
                    continue
                mix = {c: v for c, v in (info.get("mix") or {}).items() if isinstance(v, (int, float))}
                if not mix:
                    continue
                seen.add(name)
                out.append({"name": name, "mix": mix,
                            "source": "tank" if "damage_model" in rel else "air"})
        out.sort(key=lambda x: x["name"].lower())
        return {"items": out, "count": len(out)}

    def attachables_list(self):
        """装饰品清单（给「爆反装饰装甲」选择母体用）：char:config/attachable.blk 里、
        且 aces 有对应 gamedata/attachables/<id>.blk 的条目。带 category/limit/costGold。"""
        out = []
        try:
            ab = self.char.load("config/attachable.blk")
        except Exception as e:
            return {"items": [], "error": str(e)[:160]}
        for k in ab.keys():
            name = str(k)
            rel = None
            try:
                rel = self.aces.resolve("gamedata/attachables/%s.blk" % name)
            except Exception:
                rel = None
            if not rel:
                continue
            e = W.first(ab, name)
            item = {"id": name, "category": "", "limit": None, "costGold": None,
                    "hideUntilUnlocked": False}
            if isinstance(e, dict):
                item["category"] = str(W.gvt(e, "category") or "")
                item["limit"] = W.num_plain(W.gv(e, "limit"))
                item["costGold"] = W.num_plain(W.gv(e, "costGold"))
                item["hideUntilUnlocked"] = bool(W.gv(e, "hideUntilUnlocked"))
            out.append(item)
        out.sort(key=lambda x: (x["category"] or "", x["id"]))
        return {"items": out, "count": len(out)}

    def armor_materials(self):
        """装甲材质名列表（坦克/舰船 armor_classes.blk + 飞机 armorclasses.blk 的并集）。

        实测两者各 375 键且完全一致，合并去重后仍是同一份 375 名。
        结果进磁盘缓存（cache/materials.json），归档变了才重建。
        """
        if self._mats is None:
            with self.lock:
                if self._mats is None:
                    self._mats = self._cached_view(
                        "materials", self._build_armor_materials, "装甲材质表",
                        attr="_mats")
        return self._mats

    def _build_armor_materials(self):
        names = set()
        for rel in ("gamedata/damage_model/armor_classes.blk", W.AIR_ARMORCLASS):
            r = self.aces.resolve(rel)
            if not r:
                continue
            try:
                ac = self.aces.load(r)
                for k in ac.keys():
                    names.add(str(k))
            except Exception:
                continue
        return sorted(names)

    def weapon_names(self):
        """武器友好名表 {裸id_lower: 中文名}（lang 官方名，读一次后落盘 + 内存缓存）。"""
        if getattr(self, "_wn", None) is None:
            with self.lock:
                if getattr(self, "_wn", None) is None:
                    self._wn = self._cached_view(
                        "weaponnames", N.weapon_map, "武器名表", attr="_wn")
        return self._wn

    def explosives_page(self):
        """装药类型能量密度表：gamedata/damage_model/explosive.blk → explosiveTypes/<name>/。
        返回 [{name, strengthEquivalent, brisanceEquivalent, strengthEquivalentUnderwater}]。
        这是「相对 TNT」的系数：tnt=1.0 / rdx=1.6 / comp_b=1.31 / torpex=1.6。"""
        return self._cached_view("explosives", self._build_explosives_page, "装药能量表")

    def _build_explosives_page(self):
        rel = self.aces.resolve(W.EXPLOSIVE_BLK)
        if not rel:
            return {"blk": W.EXPLOSIVE_BLK, "types": [], "error": "找不到 explosive.blk"}
        tree = self.aces.load(rel)
        return {"blk": rel, "types": W.explosive_types(tree)}

    def overheat_page(self):
        """炮管过热表（全局）：gamedata/flightmodels/dm/overheat.blk →
        arcade/realistic/hardcore 三个模式的 gunOverheatTime（过热时间）/ gunOverheatCooldownTime
        （过热后冷却）/ gunCooldownTime（普通冷却）/ gunTempAfterOverheat（过热后剩余温度）。
        全局表，改一处影响所有载具。"""
        rel = self.aces.resolve(W.OVERHEAT_BLK)
        if not rel:
            return {"blk": W.OVERHEAT_BLK, "modes": {}, "error": "找不到 overheat.blk"}
        tree = self.aces.load(rel)
        modes = {}
        for mname in ("arcade", "realistic", "hardcore"):
            m = W.first(tree, mname)
            if not isinstance(m, dict):
                continue
            modes[mname] = {
                "gunOverheatTime": W.num_plain(W.gv(m, "gunOverheatTime")),
                "gunOverheatCooldownTime": W.num_plain(W.gv(m, "gunOverheatCooldownTime")),
                "gunCooldownTime": W.num_plain(W.gv(m, "gunCooldownTime")),
                "gunTempAfterOverheat": W.num_plain(W.gv(m, "gunTempAfterOverheat")),
            }
        return {"blk": rel, "modes": modes}

    def bullet_field_options(self):
        """子弹「弹种 bulletType / 装药 explosiveType」下拉选项（真实枚举武器 blk）。

        实测扫描 gamedata/weapons/** 共 4651 个 .blk：
          * bulletType 120 种（ap/aphe/heat_tank/apds_fs_tank/aam/…）
          * explosiveType 70 种（tnt/rdx/comp_b/a_ix_2/petn/…）
        惰性枚举一次后缓存（首次冷启动约 37 秒，只发生在浏览器首次打开弹种下拉时）；
        现在整份结果落盘（cache/fieldoptions.json），之后秒开。
        """
        if self._bt is not None:
            return self._bt
        with self.lock:
            if self._bt is not None:
                return self._bt
            self._bt = self._cached_view(
                "fieldoptions", self._build_bullet_field_options, "弹种/装药下拉选项",
                attr="_bt")
            return self._bt

    def _build_bullet_field_options(self):
        paths = [p for p in self.aces.paths()
                 if p.lower().startswith("gamedata/weapons/") and p.lower().endswith(".blk")]
        SYNC.set(total=len(paths))
        bt, et = set(), set()
        edited = set(p for p in paths if _is_edited(self.aces, p))
        remote = [p for p in paths if p not in edited]
        if edited:
            # 内存里改过的成员子进程看不到，必须在主进程解析
            for rel in edited:
                try:
                    _collect_field_options(self.aces.load(rel), bt, et)
                except Exception:
                    pass
        done = 0

        def _prog(n):
            SYNC.set(done=min(len(paths), len(edited) + n))

        def _scan_local(rels):
            """主进程用已打开的内存映像扫（子进程打不开归档时的兜底）。"""
            for rel in rels:
                try:
                    _collect_field_options(self.aces.load(rel), bt, et)
                except Exception:
                    pass

        if remote and not _archive_readable():
            note("归档暂时读不了（游戏运行中？）→ 单进程用内存映像扫弹种/装药")
            _scan_local(remote)
            return {"bulletType": sorted(bt), "explosiveType": sorted(et)}
        for bts, ets in _pool_map(_mp_scan_field_options, remote, _prog):
            bt.update(bts)
            et.update(ets)
        if remote and not bt and not et:
            # 子进程一个都没成（归档被占用 / 进程池起不来）→ 主进程补，别把空结果落盘
            note("弹种扫描子进程全部失败 → 主进程补扫 %d 份" % len(remote))
            _scan_local(remote)
        return {"bulletType": sorted(bt), "explosiveType": sorted(et)}

    def ammo_library(self):
        """全局弹药库：扫 aces 所有炮文件 → 每发弹按 bulletType 归类（AP/HE/其他 + 子类）。

        作为「添加弹药」AP/HE 抽屉的选项来源。按 (bulletType, bulletName) 去重，
        每个弹种保留首个来源 {blk,belt,index}（供复制）。返回：
          {groups:[{id,cn,subs:[{id,cn,count,shells:[{name,bulletType,blk,belt,index,
                    caliber,mass,speed,explosiveMass}]}]}],
           bulletTypes:{<bulletType>:{group,sub}}}
        惰性构建一次后缓存（首次请求约几十秒，只扫 1732 个炮文件）。
        """
        if self._ammo_lib is not None:
            return self._ammo_lib
        with self.lock:                       # 防后台预热与首次请求并发重复构建
            if self._ammo_lib is not None:
                return self._ammo_lib
            return self._build_ammo_library()

    def _gun_paths(self):
        """弹药库要扫的炮文件路径（纯路径过滤，不 load）。

        历史坑：`/cannon` 子串会把 gamedata/damage_model/projectile_types/cannon_ball.blk
        也收进来（弹道参数定义，里面没有弹链），光它一份解析就要 1.1s → 直接排除伤害模型目录。
        """
        out = []
        for p in self.aces.paths():
            low = p.lower()
            if not low.endswith(".blk"):
                continue
            if low.startswith("gamedata/damage_model/"):
                continue
            if ("/groundmodels_weapons/" in low or "/navalmodels_weapons/" in low
                    or "/ground_models_weapons/" in low or "/naval_models_weapons/" in low
                    or "/cannon" in low or "/guns/" in low
                    or low.startswith("gamedata/weapons/gun")):
                out.append(p)
        return out

    def _build_ammo_library(self):
        # ① 整份结果磁盘缓存：归档没变 → 直接读 cache/ammo_library.json（实测 ~10ms，秒开）。
        try:
            fp = _archive_fp({"customWeapons": _stat_sig(TOOL_DIR / "_custom_weapons.json")})
        except Exception:
            fp = {"v": CACHE_VER, "aces": None}
        hit = _cache_load("ammo_library", fp)
        if isinstance(hit, dict) and hit.get("groups") is not None:
            self._ammo_lib = hit
            return hit
        # ①-b stale-while-revalidate：装机/回滚/工具更新后指纹必然对不上。
        #     这时立刻返回上一份（毫秒级），后台按新指纹重建 —— 玩家不再卡 60~70 秒。
        old = _cache_load_any("ammo_library")
        if isinstance(old, dict) and old.get("groups") is not None:
            self._stale_serve(
                "ammo_library", fp,
                lambda: self._build_ammo_library_uncached(fp, self._gun_paths(), save=False),
                "弹药库", attr="_ammo_lib")
            self._ammo_lib = old
            return old
        # ② 构建：整段都包在降级出口里 —— 归档读不了（游戏运行中独占 aces.vromfs.bin）时
        #    返回 200 + 明确说明，绝不再抛成 500（见 _server_errors.log 的 PermissionError）。
        try:
            gun_paths = self._gun_paths()
            SYNC.begin("ammo_library", "弹药库（%d 份炮文件）" % len(gun_paths),
                       len(gun_paths) + 20)
            try:
                return self._build_ammo_library_uncached(fp, gun_paths)
            finally:
                SYNC.finish("弹药库已同步")
        except Exception as e:
            return self._ammo_library_degraded(fp, e)

    def _ammo_library_degraded(self, fp, err):
        """弹药库构建失败时的降级出口（典型原因：游戏运行中独占 client/aces.vromfs.bin）。

        · 先拿「上一次成功落盘的整份结果」救急（指纹对不上也用，但标 stale，
          绝不写回缓存、也不进 self._ammo_lib，下次请求会重新尝试正常构建）；
        · 连缓存都没有 → 返回 200 + {ok:false, reason, message}，让前端给友好提示；
        · 任何情况都不抛 500。
        """
        running = check_game_running()
        unreadable = not _archive_readable()
        why = ("游戏运行中，弹药库暂不可用，请关闭游戏后刷新"
               if (running or unreadable)
               else "游戏归档暂时读取失败，弹药库不可用；稍后重试或查看 _server_errors.log")
        try:
            note("弹药库构建失败（%r）→ 降级：游戏运行中=%r 归档可读=%r"
                 % (err, running, not unreadable))
        except Exception:
            pass
        stale = _cache_load_any("ammo_library")
        if isinstance(stale, dict) and stale.get("groups"):
            out = dict(stale)
            out["ok"] = True
            out["stale"] = True
            out["reason"] = "game_running" if (running or unreadable) else "archive_unreadable"
            out["message"] = ("游戏运行中，弹药库暂不可用（当前显示的是上次成功读取的缓存，"
                              "可能与当前版本略有差异）；关闭游戏后刷新即可重建")
            return out
        return {"ok": False, "reason": ("game_running" if (running or unreadable)
                                        else "archive_unreadable"),
                "message": why, "groups": [], "bulletTypes": {}, "error": None}

    def _build_ammo_library_uncached(self, fp, gun_paths, save=True):
        # ② 成员级缓存：按「成员内容 sha1」复用上次的解析结果。
        #    装机/回滚会重打包 aces.vromfs.bin（容器指纹变），但里面绝大多数炮 blk 字节没变，
        #    所以这里能命中 → 不再是「装一台车就 30 秒重建」。
        members = _cache_load("ammolib_members", {"v": MEMBER_VER}) or {}
        if not isinstance(members, dict):
            members = {}
        # 内存里改过的成员（还没落盘）不能走「归档字节 + 内容 sha」这条路：
        # 归档里还是旧字节，子进程也看不到内存改动 → 这些必须在主进程用 load() 解析。
        local = {}
        raws = {}
        _t_read = time.perf_counter()
        for rel in gun_paths:
            if _is_edited(self.aces, rel):
                try:
                    local[rel] = _gun_shell_records(rel, self.aces.load(rel))
                except Exception:
                    local[rel] = []
                continue
            try:
                raws[rel] = self.aces.raw(rel)
            except Exception:
                pass
        _dt_read = time.perf_counter() - _t_read
        sigs, todo = {}, []
        for rel in gun_paths:
            b = raws.get(rel)
            if b is None:
                continue
            sha = hashlib.sha1(b).hexdigest()
            sigs[rel] = sha
            if sha not in members:
                todo.append(rel)
        raws = None
        note("弹药库：%d 份炮文件，%d 份命中成员缓存、%d 份要解析、%d 份是内存改动"
             "（读成员 %.2fs）"
             % (len(gun_paths), len(gun_paths) - len(todo) - len(local), len(todo), len(local),
                _dt_read))
        SYNC.set(done=len(gun_paths) // 4)
        # ③ 没命中的解析：纯 CPU 的 construct 解析 → 进程池并行（线程池无收益，GIL）。
        if todo:
            base = len(gun_paths) // 4
            _t_parse = time.perf_counter()

            def _prog(n):
                SYNC.set(done=base + int(n * 0.7))

            parsed = _parse_guns_parallel(todo, _prog, self.aces)
            note("弹药库：解析 %d 份用了 %.2fs（%d 进程池并行）"
                 % (len(todo), time.perf_counter() - _t_parse,
                    min(8, max(1, (os.cpu_count() or 2) - 1))))
            if parsed:
                for rel, recs in parsed.items():
                    sha = sigs.get(rel)
                    if sha:
                        members[sha] = recs
                _cache_save("ammolib_members", {"v": MEMBER_VER}, members)
        # ④ 组装（顺序与原逻辑完全一致：先炮文件 → 再独立武器文件；去重保留首个来源）
        by_sub = {}
        seen = set()
        for rel in gun_paths:
            if rel in local:
                recs = local[rel]
            else:
                recs = members.get(sigs.get(rel)) or []
            for r in recs:
                # 去重键必须带口径：同 (bulletType, name) 在 11 种口径里出现（ap_t 有 349 个来源），
                # 只按名字去重会把别的口径的弹吞掉（实测 229 个键冲突）。
                _cal = r.get("caliber")
                try:
                    _cal = None if _cal is None else round(float(_cal), 4)
                except Exception:
                    _cal = None
                key = (r["bulletType"].lower(), r["name"], _cal)
                if key in seen:
                    continue
                seen.add(key)
                item = dict(r)
                item["blk"] = rel          # 同一份内容可能出现在多个路径，来源必须是当前路径
                by_sub.setdefault(item["group"], {}).setdefault(
                    item["sub"], []).append(item)
        # 追加：独立武器文件（rocketguns 导弹/火箭、bombguns 炸弹、torpedoes 鱼雷）。
        # 性能铁律：这里**绝不能逐个 load blk**（几千个文件 × zstd 解压，会把服务卡死几十秒到几分钟，
        # 曾经把 CPU 打满 28 分钟）。只按文件名/目录判断，名字就是文件名。
        for p in self.aces.paths():
            low = p.lower()
            if not low.endswith(".blk"):
                continue
            if low.startswith("gamedata/weapons/rocketguns/"):
                grp_dir = "rocketguns"
            elif low.startswith("gamedata/weapons/bombguns/"):
                grp_dir = "bombguns"
            elif low.startswith("gamedata/weapons/torpedoes/"):
                grp_dir = "torpedoes"
            else:
                continue
            stem = p.rsplit("/", 1)[-1][:-4]
            s_low = stem.lower()
            if grp_dir == "bombguns":
                bt = "bomb"
                grp, sub = "he", "bomb"
            elif grp_dir == "torpedoes":
                bt = "torpedo"
                grp, sub = "other", "torpedo"
            elif "aam" in s_low or s_low.startswith(("aim_", "r_", "pl", "r73", "r60")):
                bt = "aam"
                grp, sub = "other", "missile"
            elif "agm" in s_low or "atgm" in s_low:
                bt = "atgm"
                grp, sub = "other", "missile"
            else:
                bt = "rocket"
                grp, sub = "other", "rocket"
            name = stem
            key = (bt.lower(), name, None)
            if key in seen:
                continue
            seen.add(key)
            by_sub.setdefault(grp, {}).setdefault(sub, []).append({
                "name": name, "bulletType": bt, "sub": sub, "group": grp,
                "blk": p, "belt": None, "index": None,
                "caliber": None, "mass": None, "speed": None, "explosiveMass": None,
                "mod": str(p).lower() in self._mod_weapon_set(),
            })
        groups = []
        for grp in ("ap", "he", "other"):
            if grp not in by_sub:
                continue
            subs = []
            order = list(BC.BT_GROUP_SUB_ORDER.get(grp, ())) + \
                [s for s in by_sub[grp] if s not in BC.BT_GROUP_SUB_ORDER.get(grp, ())]
            for sub in order:
                shells = by_sub[grp].get(sub)
                if not shells:
                    continue
                shells.sort(key=lambda x: x["name"].lower())
                subs.append({"id": sub, "cn": BC.BT_SUB_CN.get(sub, sub),
                             "count": len(shells), "shells": shells})
            groups.append({"id": grp, "cn": BC.BT_GROUP_CN.get(grp, grp), "subs": subs})
        lib = {
            "groups": groups,
            "bulletTypes": {bt: {"group": g, "sub": s} for bt, (g, s) in BC.BT_CLASS.items()},
        }
        self._ammo_lib = lib
        # ⑤ 落盘（下次启动直接读，<1s）；写失败不影响本次返回。
        # P1-9：内存里有未装机的改动（self.aces.edited）时**不写**整库盘缓存 ——
        # 否则会把没装进游戏的数据固化成「缓存命中」，装机/回滚后看到的是假数据。
        # save=False：后台重建线程会自己在「指纹复核通过」之后落盘（避免把过期结果写回去）。
        if save and not getattr(self.aces, "edited", None):
            _cache_save("ammo_library", fp, lib)
        return lib

    def _stale_serve(self, name, fp, builder, label, extra=None, attr=None):
        """stale-while-revalidate 的「先给旧值 + 后台重建」半边。

        指纹对不上（装机/回滚/工具更新/游戏更新）时**不再**让玩家干等重建：
          1. 立刻返回上一次成功落盘的结果（`_cache_load_any`，毫秒级）；
          2. 后台线程按新指纹重建并落盘；
          3. 重建期间若指纹又变了（玩家又装了一次 / 游戏更新）→ **丢弃本次结果**，
             绝不用过期数据覆盖缓存；
          4. `attr` 给内存缓存属性名：重建成功后把它置 None，下一次请求就会重新读盘
             拿到新值（同一会话里也能在后台建完后自动变新）。
        返回 True 表示已接手（调用方应直接返回旧值）；重复请求不会重复建。
        """
        if builder is None:
            return False
        lock = getattr(self, "_reval_lock", None)
        if lock is None:
            lock = self._reval_lock = threading.RLock()
        with lock:
            busy = getattr(self, "_revalidating", None)
            if busy is None:
                busy = self._revalidating = set()
            if name in busy:
                return True                     # 已有同视图在后台重建
            busy.add(name)

        def _bg():
            _SYNC_BG.on = True
            _t0 = time.time()
            try:
                # 前台还有别的构建在跑（用户正在正常等待的那个）→ 先让路，别抢归档锁
                while SYNC.running:
                    time.sleep(0.2)
                val = builder()
                now = _archive_fp(extra)
                if now != fp:
                    note("%s：后台重建期间归档/代码又变了，本次结果丢弃（下次请求再建）" % label)
                    return
                # 内存里还有未装机的改动时不落盘（否则会把临时态固化成缓存）
                if not (getattr(self.aces, "edited", None)
                        or getattr(self.char, "edited", None)):
                    _cache_save(name, fp, val)
                if attr:
                    setattr(self, attr, None)   # 下次请求重新读盘 → 自动用上新值
                note("%s：后台重建完成，用时 %.1fs（下次读取即为最新）"
                     % (label, time.time() - _t0))
            except Exception as e:
                note("%s：后台重建失败（沿用旧缓存，不影响使用）：%r" % (label, e))
            finally:
                _SYNC_BG.on = False
                with lock:
                    busy.discard(name)

        try:
            threading.Thread(target=_bg, daemon=True).start()
        except Exception as e:
            with lock:
                busy.discard(name)
            note("%s：后台重建线程创建失败（改为前台构建）：%r" % (label, e))
            return False
        return True

    def _cached_view(self, name, builder, label, extra=None, stale_ok=True, attr=None):
        """只读视图的统一缓存入口（/api/ammo-catalog、rack-library、units …）。

        * 命中：直接读 `cache/<name>.json`（实测 5~20ms）→ 秒开，不解析归档；
        * 指纹不匹配但**有旧缓存**：立刻返回旧值 + 后台按新指纹重建（stale-while-revalidate）；
          玩家装机后重新打开界面不再卡 60~70 秒，只是先看到上一次的数据，后台建完自动更新；
        * 完全没有缓存（首次运行）：前台构建（可用 SYNC 报进度），完成后原子落盘；
        * `attr`：内存缓存属性名（如 "_ammo_cat"），后台重建成功后置 None 让下次读盘取新值。
        """
        fp = _archive_fp(extra)
        hit = _cache_load(name, fp)
        if hit is not None:
            return hit
        if stale_ok:
            old = _cache_load_any(name)
            if old is not None:
                if self._stale_serve(name, fp, builder, label, extra, attr):
                    return old
        SYNC.begin(name, label, 0)
        try:
            val = builder()
        finally:
            SYNC.finish(label + "已同步")
        # P1-9：有未装机的内存改动时不落盘（同上，避免把临时态固化成缓存）
        if not (getattr(self.aces, "edited", None) or getattr(self.char, "edited", None)):
            _cache_save(name, fp, val)
        return val

    def _warm(self, key, label, fn):
        """跑一个后台预热任务并记录状态到 self.warmup（给前端读取进程条用）。"""
        self.warmup[key] = "running"
        try:
            fn()
            self.warmup[key] = "done"
            note(f"{label}已就绪")
        except Exception as e:
            self.warmup[key] = "failed"
            note(f"{label}预热失败：{e!r}")

    def _warm_ammo_lib(self):
        """后台预热全局弹药库 + 弹种/装药下拉选项（首次打开不卡 100 秒）。"""
        self._warm("ammo_lib", "弹药库（bulletType 分类）", self.ammo_library)
        self._warm("fieldopts", "弹种/装药下拉选项", self.bullet_field_options)

    def _warm_rack_lib(self):
        """后台预热挂架库（首次打开「新增复合挂架」不卡）。"""
        self._warm("rack_lib", "挂架库（containers 分类）", self.rack_library)

    def _warm_elec(self):
        """后台预热电子设备源映射（首次勾选电子模块/设备注入不卡，扫描 wpcost 约 1 分钟）。"""
        self._warm("elec", "电子设备源映射", self._ensure_elec_sources)

    def _warm_avionics(self):
        """后台预热航电型号目录（首次打开航电页不卡，扫 gamedata/sensors/*.blk 约 2 分钟）。"""
        self._warm("avionics", "航电型号目录", self._ensure_avionics)

    def _warm_ammo_cat(self):
        """后台预热全局弹药管理视图（首次切「弹药」视图不卡）。"""
        self._warm("ammo_cat", "全局弹药管理视图", self.ammo_catalog)

    # ---------------- 全局弹药管理视图（按 weapon_category 分类 + 当量 + 国别）
    # 大类顺序固定：炸弹 → 制导炸弹 → 空空导弹 → 空地导弹 → 反坦克导弹 → 火箭 → 鱼雷 → 吊舱（瞄准/航炮/干扰物）→ 干扰物 → 其他。
    AMMO_CATEGORY_ORDER = ("bomb", "guided_bomb", "missile_aam", "missile_agm", "missile_atgm",
                           "rocket", "torpedo",
                           "targeting_pod", "gunpod", "countermeasure_pod",
                           "countermeasure")

    def ammo_catalog(self):
        """全局弹药管理视图：扫 aces 的 bombguns/rocketguns/torpedoes，按 weapon_category
        分类成并列大类，每个弹药带名称（names.weapon_cn）、当量（explosiveMass，火箭/炸弹按
        它从大到小排）、国别（文件名前缀）、blk 路径（供点击编辑）。

        返回 {total, groups:[{id, cn, count, countries:[{country, count,
               items:[{name, stem, blk, category, categoryCn, country, yield, mass,
                       caliber, bulletType, guidanceType, explosiveType,
                       rocket, bomb, torpedo}]}]}]}
        惰性构建一次后缓存；写入 aces 后失效（见 apply()）。
        整份结果落盘（cache/ammo_catalog.json），归档/自制清单/变体关系变了才重建。
        """
        if self._ammo_cat is not None:
            return self._ammo_cat
        with self.lock:
            if self._ammo_cat is not None:
                return self._ammo_cat
            self._ammo_cat = self._annotate_mod_mount_states(self._cached_view(
                "ammo_catalog", self._build_ammo_catalog, "全局弹药目录",
                {"customWeapons": _stat_sig(TOOL_DIR / "_custom_weapons.json"),
                 "variants": _variants_sig(self._ammo_variants)}, attr="_ammo_cat"))
            return self._ammo_cat

    def _annotate_mod_mount_states(self, view):
        """给弹药目录里的「自制武器」条目补 mounted/mountState。

        目录整份落盘缓存（cache/ammo_catalog.json），旧缓存里没有这两个字段；而且挂载状态
        会随 wpcost 变化，所以每次从这里返回前都按当前挂载账本重新标注一遍（幂等）。
        """
        try:
            self._mod_weapon_mounts()
            known = self._mod_weapon_set()
        except Exception:
            return view

        def fix(it):
            if not isinstance(it, dict) or it.get("category") != "mod":
                return
            rel = str(it.get("blk") or "").lower()
            try:
                n = int(self._mod_mount_count_for(rel) or 0)
            except Exception:
                n = 0
            # 只标真正的自制武器 / 它们的挂载副本；原厂 *_user_cannon 之类不标
            if rel in known or n > 0:
                it["mounted"] = n
                it["mountState"] = (f"已挂载 {n} 个挂点" if n > 0
                                    else "未挂载（游戏内不可见）")

        def walk(g):
            if not isinstance(g, dict):
                return
            for c in (g.get("countries") or []):
                for it in (c.get("items") or []):
                    fix(it)
            for s in (g.get("subs") or []):
                walk(s)

        for g in (view.get("groups") or []):
            walk(g)
        return view

    def _mod_weapon_set(self):
        """玩家自制武器的工具侧清单（只用于网页分类，不写进任何游戏文件）。"""
        if getattr(self, "_mod_weapons", None) is None:
            try:
                p = Path(__file__).resolve().parent / "_custom_weapons.json"
                raw = json.loads(p.read_text(encoding="utf-8"))
                self._mod_weapons = {
                    (str(x.get("rel")) if isinstance(x, dict) else str(x)).lower()
                    for x in raw
                }
            except Exception:
                self._mod_weapons = set()
        return self._mod_weapons

    def _mod_weapon_recipes(self):
        if not hasattr(self, "_mod_recipes"):
            try:
                p = Path(__file__).resolve().parent / "_custom_weapons.json"
                raw = json.loads(p.read_text(encoding="utf-8"))
                self._mod_recipes = {r["rel"]: r for r in raw if isinstance(r, dict) and r.get("rel")}
            except Exception:
                self._mod_recipes = {}
        return self._mod_recipes

    def _mark_custom_weapon(self, rel, recipe=None):
        s = self._mod_weapon_set()
        s.add(str(rel).lower())
        try:
            if recipe:
                self._mod_weapon_recipes()[str(rel).lower()] = recipe
        except Exception:
            pass
        try:
            p = Path(__file__).resolve().parent / "_custom_weapons.json"
            rs = list(self._mod_weapon_recipes().values())
            p.write_text(json.dumps(rs, ensure_ascii=False, indent=1), encoding="utf-8")
        except Exception:
            pass
        self._mod_mounts = None   # 新增配方 → 挂载状态要重算

    def _restore_custom_weapons(self):
        """开机把本地记录的自制武器重新建回内存（重启不丢）。

        自制挂架（母体是 container）必须把 refBlk/bullets 一起喂回去，
        否则重建出来的容器只会沿用母体的引用弹与发数（换了弹/改了发数的挂架 = 设置丢失）。
        """
        _seen_ids = set()
        for rel, r in list(self._mod_weapon_recipes().items()):
            try:
                r = r or {}
                _pid = str(r.get("id") or "").strip()
                _ppar = str(r.get("parent") or "").strip()
                # 坏配方（历史遗留的空 id/parent）直接跳过，别拿空值去 put_new 造怪文件
                if not _pid or not _ppar:
                    continue
                # 同名 id 去重：叠层 _user 配方里常有多条指向同一 id → 只重建一次（防「多冒一个」）
                if _pid.lower() in _seen_ids:
                    continue
                _seen_ids.add(_pid.lower())
                rel = str(rel or "").strip() or (str(_ppar).rsplit("/", 1)[0] + "/" + _pid + ".blk")
                if self.aces.resolve(rel):
                    continue
                self._apply_one("custom_weapon", {"blk": r.get("parent"), "newId": r.get("id"),
                                                  "mode": r.get("mode") or "conv",
                                                  "label": r.get("label") or "",
                                                  "fields": r.get("fields") or {},
                                                  # 挂架容器配方（老配方没有这三个键 → 空值 = 沿用母体）
                                                  "isContainer": bool(r.get("isContainer")),
                                                  "refBlk": r.get("refBlk") or "",
                                                  "bullets": r.get("bullets")})
            except Exception:
                pass

    def _mod_weapon_mounts(self):
        """自制武器 → 游戏内已挂载的挂点数（按 char/wpcost 挂载账本统计）。

        为什么需要它：`custom_weapon` 只把武器文件写进 aces 容器，**不写 wpcost**；
        游戏的挂载/弹药列表由 wpcost 驱动，所以「只生成不挂载」= 游戏里看不到。
        只有走挂载页「＋弹药」/ 自制武器对话框选挂点（`hardpoint_add_ammo`）才会在
        wpcost 里登记（挂载时还会先复制成 `<id>_mount` / `<id>_user…` 再登记）。

        统计口径（两个都算，避免漏）：
          * 弹药账目：新格式 custom_presets/slot[i]/<预设>/{ammoKey: 数量}、
            旧格式整机预设 sum_weapons/{ammoKey: 数量}；ammoKey 按 `_mount/_user/N…`
            后缀归到母体；
          * 旧格式整机预设**行名**：本工具新建的挂载预设行名默认就是 `<母体id>_user`
            或 `<id>_mount`（且这些行通常没有 sum_weapons），按行名前缀归到母体，每个行算 1 个挂点。
        返回 {武器 rel(小写): 挂点数}；0 = 未挂载（游戏内不可见）。
        """
        if getattr(self, "_mod_mounts", None) is not None:
            return self._mod_mounts
        recipes = self._mod_weapon_recipes()
        bases = {}      # wpcost 基键(小写) → 自制武器 rel(小写)
        ids = {}        # 自制武器 id(stem, 小写) → rel(小写)
        for rel in list(recipes.keys()):
            rel_l = rel.lower()
            stem = rel_l.rsplit("/", 1)[-1]
            if stem.endswith(".blk"):
                stem = stem[:-4]
            ids[stem] = rel_l
            try:
                b = wpcost_weapon_key(rel)
            except Exception:
                b = ""
            if b:
                bases[b.lower()] = rel_l

        def tail_ok(tail):
            return tail.startswith("_") or tail.isdigit()

        def owner_key(key):
            """wpcost 弹药键 → 母体自制武器（派生键 = 基键 + _mount/_user/N…）。"""
            k = str(key).lower()
            if not k:
                return None
            if k in bases:
                return bases[k]
            best, best_len = None, -1
            for b, arel in bases.items():
                if not k.startswith(b) or len(b) <= best_len:
                    continue
                if tail_ok(k[len(b):]):
                    best, best_len = arel, len(b)
            return best

        def owner_name(name):
            """旧格式整机预设行名 → 母体自制武器（行名 = <母体id>_user / <id>_mount …）。"""
            n = str(name).lower()
            if not n:
                return None
            if n in ids:
                return ids[n]
            best, best_len = None, -1
            for sid, arel in ids.items():
                if not n.startswith(sid) or len(sid) <= best_len:
                    continue
                if tail_ok(n[len(sid):]):
                    best, best_len = arel, len(sid)
            return best

        counts = {rel: 0 for rel in bases.values()}
        by_rel = {}          # 弹药键对应的武器文件（含派生副本）→ 挂点数，供弹药库条目上标状态
        try:
            wc = self.char.load(W.WPC)
        except Exception:
            self._mod_mounts = counts
            self._mod_mounts_by_rel = by_rel
            return counts

        def note_key(ak):
            """ammoKey → 武器文件 rel，记到 by_rel（副本卡片也要能显示「已挂载 N 个挂点」）。"""
            try:
                d, _sep, f = str(ak).lower().partition("_")
            except Exception:
                return ""
            if not d or not f:
                return ""
            wrel = "gamedata/weapons/%s/%s.blk" % (d, f)
            return wrel

        for unit in wc.keys():
            u = W.first(wc, unit)
            ws2 = W.first(u, "weapons") if isinstance(u, dict) else None
            if not isinstance(ws2, dict):
                continue
            cp = W.first(ws2, "custom_presets")      # 新格式：挂点预设 → ammoKey: 数量
            if isinstance(cp, dict):
                for slot in W.all_of(cp, "slot"):
                    if not isinstance(slot, dict):
                        continue
                    for pname in slot.keys():
                        if str(pname) == "index":
                            continue
                        sub = W.first(slot, pname)
                        if not isinstance(sub, dict):
                            continue
                        for ak in sub.keys():
                            arel = owner_key(ak)
                            if not arel:
                                continue
                            _c = int(W.num_plain(W.gv(sub, ak)) or 1)
                            counts[arel] += _c
                            _wrel = note_key(ak)
                            if _wrel:
                                by_rel[_wrel] = by_rel.get(_wrel, 0) + _c
            rows = [k for k in ws2.keys()]
            for k in rows:                           # 旧格式整机预设行
                e = W.first(ws2, k)
                if not isinstance(e, dict) or bool(W.gv(e, "isWeaponForCustomSlot")):
                    continue
                sw = W.first(e, "sum_weapons")
                matched = False
                if isinstance(sw, dict):
                    for ak in sw.keys():
                        arel = owner_key(ak)
                        if not arel:
                            continue
                        matched = True
                        _c = int(W.num_plain(W.gv(sw, ak)) or 1)
                        counts[arel] += _c
                        _wrel = note_key(ak)
                        if _wrel:
                            by_rel[_wrel] = by_rel.get(_wrel, 0) + _c
                if matched:
                    continue
                # 没有 sum_weapons（bf-109z/B-29 这类）→ 按行名归到母体，一行 = 一个挂点
                arel_n = owner_name(k)
                if arel_n:
                    counts[arel_n] += 1
        self._mod_mounts = counts
        self._mod_mounts_by_rel = by_rel
        return counts

    def _mod_mount_count_for(self, rel):
        """某武器文件（含挂载副本 `<id>_mount/_user…`）在游戏里已挂载的挂点数。"""
        rel_l = str(rel or "").lower()
        try:
            self._mod_weapon_mounts()
        except Exception:
            return 0
        by_rel = getattr(self, "_mod_mounts_by_rel", None) or {}
        if rel_l in by_rel:
            return int(by_rel.get(rel_l) or 0)
        counts = getattr(self, "_mod_mounts", None) or {}
        stem = rel_l.rsplit("/", 1)[-1]
        if stem.endswith(".blk"):
            stem = stem[:-4]
        best, best_len = 0, -1
        for base_rel, cnt in counts.items():
            b = base_rel.rsplit("/", 1)[-1]
            if b.endswith(".blk"):
                b = b[:-4]
            if stem == b:
                return int(cnt or 0)
            if stem.startswith(b) and len(b) > best_len:
                tail = stem[len(b):]
                if tail.startswith("_") or tail.isdigit():
                    best, best_len = int(cnt or 0), len(b)
        return int(best or 0)

    def _ammo_item(self, rel, gun):
        """单个弹药（原版或子弹药变体）→ 目录条目 dict。variant/parent 由调用方补。"""
        cat = W.weapon_category(gun, rel)
        cat = _bomb_category(gun, rel, cat)   # 深水炸弹并入铁炸弹（玩家要求的「铁炸弹」=无制导炸弹）
        _stem_l = rel.rsplit("/", 1)[-1][:-4].lower()
        # ① 干扰物（箔条弹/热焰弹/箔条发射器）不是火箭，单独归「干扰物」并在目录里排除
        if any(_stem_l.startswith(p) or p in _stem_l
               for p in ("chaff_launcher", "chaff_bullet", "flare_bullet")):
            cat = "countermeasure"
        # ② 名字叫「空对地导弹」但其实是制导/滑翔炸弹的（AGM-62 白星眼、AGM-154 JSOW、AGM-130）
        elif cat in ("missile_agm", "rocket", "other") and any(
                k in _stem_l for k in ("agm_62", "walleye", "agm_154", "jsow", "agm_130")):
            cat = "guided_bomb" if W.guidance_kinds(gun, rel) else "bomb"
        # 工具新建/复制的弹药 id 风格：<name>_user、<name>_user2、<name>_user67、
        # <name>_user_1 …（_kind_ammo_variant_add 会自动加数字后缀，_kind_bullet_add 默认 _user）。
        # 旧判断只认 endswith("_user")/"_user_" → `120mm_DM53_user67` 被当成原版弹药（用户报的 bug）。
        _tool_made = (re.search(r"_user\d*$", _stem_l) is not None
                      or re.search(r"_user\d*_", _stem_l) is not None)
        if rel.lower() in self._mod_weapon_set() or _tool_made:
            cat = "mod"            # 玩家自制武器（工具侧清单登记 + _user 副本）
        stem = rel.rsplit("/", 1)[-1][:-4]
        # 瞄准吊舱 _fov 视场变体：显示名/国别按基底名（xxx_targeting_pod），blk 仍指向真实 _fov 文件
        if cat == "targeting_pod" and stem.lower().endswith("_fov"):
            stem = stem[:-4]
        countries = self._ammo_countries(stem)
        item = {
            "name": N.weapon_cn(stem) or stem, "stem": stem, "blk": rel,
            "category": cat, "categoryCn": W.WEAPON_CATEGORY_CN.get(cat, cat),
            "country": countries[0], "countries": countries,
            "yield": None, "mass": None, "caliber": None,
            "bulletType": "", "guidanceType": "", "explosiveType": "",
            "iconType": "", "guidance": W.guidance_kinds(gun, rel),
            "rocket": None, "bomb": None, "torpedo": None,
            "variant": False, "parent": None,
            # 炸弹细分（铁炸弹/制导炸弹 + 特殊标记），前端「炸弹目录」的筛选胶囊用
            "bombClass": "", "bombFlags": [],
        }
        rnode = W.rocket_of(gun)
        bnode = W.bomb_of(gun)
        tnode = W.first(gun, "torpedo")
        if rnode is not None:
            s = W.rocket_summary(rnode)
            s["explosiveType"] = W.gvt(rnode, "explosiveType") or ""
            item["rocket"] = s
            item["yield"] = s.get("explosiveMass")
            item["mass"] = s.get("mass")
            item["caliber"] = s.get("caliber")
            item["bulletType"] = s.get("bulletType") or ""
            item["guidanceType"] = s.get("guidanceType") or ""
            item["explosiveType"] = s.get("explosiveType") or ""
        elif bnode is not None:
            s = W.bomb_summary(bnode)
            item["bomb"] = s
            item["yield"] = s.get("explosiveMass")
            item["mass"] = s.get("mass")
            item["caliber"] = s.get("caliber")
            item["bulletType"] = s.get("bulletType") or ""
            item["guidanceType"] = s.get("guidanceType") or ""   # 制导炸弹卡片上显示「引导 laser/optical/sns」
            item["explosiveType"] = s.get("explosiveType") or ""
        elif isinstance(tnode, dict):
            s = {
                "mass": W.num_plain(W.gv(tnode, "mass")),
                "caliber": W.num_plain(W.gv(tnode, "caliber")),
                "bulletType": W.gvt(tnode, "bulletType") or "",
                "guidanceType": W.gvt(tnode, "guidanceType") or "",
                "explosiveMass": W.num_plain(W.gv(tnode, "explosiveMass")),
                "explodeHitPower": W.num_plain(W.gv(tnode, "explodeHitPower")),
                "explodeArmorPower": W.num_plain(W.gv(tnode, "explodeArmorPower")),
                "maxSpeedInWater": W.num_plain(W.gv(tnode, "maxSpeedInWater")),
            }
            item["torpedo"] = s
            # 当量优先读 explosiveMass（真实字段，102 条鱼雷里 98 条当量为空的根因是
            # 老代码只读 explodeHitPower/explodeArmorPower，鱼雷 blk 里根本没这两个键）。
            item["yield"] = (s.get("explosiveMass") if s.get("explosiveMass") is not None
                             else s.get("explodeHitPower"))
            item["mass"] = s.get("mass")
            item["caliber"] = s.get("caliber")
            item["bulletType"] = s.get("bulletType") or ""
            item["guidanceType"] = s.get("guidanceType") or ""
        # 图标：rocket/bomb/torpedo 块或顶层 iconType
        icon = W.gvt(rnode, "iconType") if rnode is not None else \
               (W.gvt(bnode, "iconType") if bnode is not None else
                (W.gvt(tnode, "iconType") if isinstance(tnode, dict) else ""))
        item["iconType"] = icon or W.gvt(gun, "iconType") or ""
        # 制导炸弹图标兜底：iconType 是导弹/普通炸弹图标时，换成制导炸弹图标（AASM/LS-6 等游戏数据里图标写错了）
        if cat == "guided_bomb" and item["iconType"] \
                and "guided" not in item["iconType"] and "glide" not in item["iconType"]:
            item["iconType"] = "guided_bomb_middle_jdam"
        # 吊舱图标兜底：blk 里无 iconType 时用通用吊舱图标（瞄准吊舱→weap_pod，航炮吊舱→gunpods）
        if not item["iconType"]:
            if cat == "targeting_pod":
                item["iconType"] = "weap_pod"
            elif cat == "gunpod":
                item["iconType"] = "gunpods"
        # 最后兜底：按武器类别给图集里真实存在的通用图标（深水炸弹/迫击炮/反潜火箭等
        # 218 种原版 blk 根本没写 iconType，以前卡片上是空白 —— 现在不会了）
        if not item["iconType"]:
            item["iconType"] = self.icon_category_icon(cat)
        # 炸弹细分：铁炸弹（自由落体）/ 制导炸弹；再带集束/火箭助推/核弹/深水炸弹标记
        item["bombClass"], item["bombFlags"] = _bomb_class(gun, rel, cat)
        # 字节相同的 _default 双胞胎：游戏按挂载各挑一个用，改一个不会影响另一个。
        # 工具会**一起写**（见 apply 的 rocket/bomb/seeker/ref_weapon_dragcx），
        # 卡片上标出来，玩家才知道自己改的是"两个一模一样的文件"。
        try:
            item["twin"] = [t.rsplit("/", 1)[-1] for t in self._twin_weapon_rels(rel)]
        except Exception:
            item["twin"] = []
        # 玩家自制武器：标出「游戏内是否已挂载」。只生成不挂载 = 游戏里看不到（不是安装失败）
        if cat == "mod":
            _rel_l = rel.lower()
            try:
                _mounts = int(self._mod_mount_count_for(rel) or 0)
            except Exception:
                _mounts = 0
            # 只给「真正的自制武器」和「它们的挂载副本」打状态；
            # 原厂 *_user_cannon.blk 这类只是恰好带 _user 字样，不能误标成自制武器。
            if _rel_l in self._mod_weapon_set() or _mounts > 0:
                item["mounted"] = _mounts
                item["mountState"] = (f"已挂载 {_mounts} 个挂点" if _mounts > 0
                                      else "未挂载（游戏内不可见）")
        return item

    def _build_ammo_catalog(self):
        # 弹药大类路径：炸弹/火箭/鱼雷/机枪机炮吊舱（含转管/迷你炮吊舱）
        paths = [p for p in self.aces.paths()
                 if p.lower().endswith(".blk")
                 and ("/bombguns/" in p.lower() or "/rocketguns/" in p.lower()
                      or "/torpedoes/" in p.lower()
                      or (p.lower().count("/") == 2 and W._gunpod_name(p)))]
        # 瞄准吊舱：equipment/ 里含 targeting_pod 的 blk（含 _fov 视场变体）。
        # xxx_targeting_pod 与 xxx_targeting_pod_fov 是同一个吊舱的两个变体 → 去重成一条：
        # 基底文件存在就取基底；只有 _fov（无基底）的吊舱用 _fov 文件代表它（别漏掉
        # an_aaq_25_lantirn / an_aas_38a / su_goes_ka_52 / us_irads / spike_nlos_saraph 这类）。
        tpod_by_key = {}
        for p in self.aces.paths():
            pl = p.lower()
            if not (pl.endswith(".blk") and "/equipment/" in pl and "targeting_pod" in pl):
                continue
            stem_l = pl.rsplit("/", 1)[-1][:-4]
            key = stem_l[:-4] if stem_l.endswith("_fov") else stem_l
            if key not in tpod_by_key or not stem_l.endswith("_fov"):
                tpod_by_key[key] = p          # 基底优先于 _fov
        paths.extend(tpod_by_key.values())
        # 自制挂架（container）：只把「玩家自己的」复合挂架补进目录（_user 副本 / 自制清单登记的）。
        # 以前只扫 bombguns/rocketguns/torpedoes，所以「+ 加挂架」复制出来的 xxx_user.blk 在
        # 「玩家自制武器」里根本找不到（列表显示 14 种，就是不包含它）。原版 900 多个容器不收，
        # 那些走「挂架库」，不然目录会被撑爆。
        try:
            _modset = self._mod_weapon_set()
        except Exception:
            _modset = set()
        _have = set(paths)
        for _p in self.aces.paths():
            _pl = _p.lower()
            if not _pl.endswith(".blk") or "/containers/" not in _pl:
                continue
            if _p in _have:
                continue
            _stem_l = _pl.rsplit("/", 1)[-1][:-4]
            if _stem_l.endswith("_user") or "_user_" in _stem_l or _pl in _modset:
                paths.append(_p)
                _have.add(_p)
        # 成员级增量缓存：装机/回滚只重写 aces.vromfs.bin，弹药文件字节基本没变 →
        # 按「路径 + 成员内容 sha1」复用上一条结果，装机后的重建从 ~32s 降到 ~2s。
        # 国别/自制标记依赖 wpcost 与自制清单 → 这两个变了整份缓存失效。
        # 自制清单一律并入候选集：新建的武器（id 不一定带 _user）即使还没登记 wpcost、
        # 也没被 bombguns/rocketguns/containers 的类目规则覆盖，也必须出现在「玩家自制武器」里。
        try:
            _have2 = {str(x).lower() for x in paths}
            for _mr in list(_modset or ()):
                _mr2 = str(_mr)
                try:
                    _hit = self.aces.resolve(_mr2)
                except Exception:
                    _hit = None
                if _hit and str(_hit).lower() not in _have2:
                    paths.append(_hit)
                    _have2.add(str(_hit).lower())
                    _have.add(_hit)
        except Exception:
            pass
        _hdr = {"v": ITEM_VER,
                "char": _stat_sig(W.CHAR),
                "cw": _stat_sig(TOOL_DIR / "_custom_weapons.json")}
        _cached_items = _cache_load("ammocat_items", _hdr)
        if not isinstance(_cached_items, dict):
            _cached_items = {}
        _cache_dirty = False
        try:
            self._weapon_content_index()      # 先把孪生索引建好（1~2s，之后就只是字典命中）
        except Exception:
            pass
        items = []
        SYNC.set(total=len(paths))
        for i, rel in enumerate(paths):
            if i % 40 == 0:
                SYNC.set(done=i)
            it = None
            _sha = None
            if not _is_edited(self.aces, rel):
                try:
                    _sha = self._weapon_sha(rel)      # 走内容索引，不解压成员
                except Exception:
                    _sha = None
                if _sha:
                    _rec = _cached_items.get(rel)
                    if isinstance(_rec, dict) and _rec.get("sha") == _sha \
                            and isinstance(_rec.get("item"), dict):
                        it = dict(_rec["item"])
                        it["blk"] = rel
            if it is None:
                try:
                    gun = self.aces.load(rel)
                except Exception:
                    continue
                try:
                    it = self._ammo_item(rel, gun)
                except Exception:
                    continue
                if _sha:
                    try:
                        _cached_items[rel] = {"sha": _sha, "item": it}
                        _cache_dirty = True
                    except Exception:
                        pass
            # 孪生依赖整个归档的字节内容（别的文件也可能变）→ 每次重建都重算，不跟 item 缓存走
            try:
                it["twin"] = [t.rsplit("/", 1)[-1] for t in self._twin_weapon_rels(rel)]
            except Exception:
                it.setdefault("twin", [])
            # 干扰物（箔条/热焰弹，非吊舱形态）不进弹药管理视图——它在载具的「干扰物发射器」里单独展示。
            if it["category"] == "countermeasure":
                continue
            items.append(it)
        if _cache_dirty:
            try:
                _cache_save("ammocat_items", _hdr, _cached_items)
            except Exception:
                pass

        # 子弹药变体：折叠到父弹药下（变体不在顶层并列列表里重复出现）
        by_blk = {it["blk"].lower(): it for it in items}
        variant_blks = set()
        for parent_lower, vblks in self._ammo_variants.items():
            parent = by_blk.get(parent_lower)
            children = []
            for vb in vblks:
                child = by_blk.get(str(vb).lower())
                if child is None:
                    continue
                child["variant"] = True
                child["parent"] = parent["blk"] if parent else None
                children.append(child)
                variant_blks.add(child["blk"].lower())
            if parent is not None and children:
                children.sort(key=lambda x: x["name"].lower())
                parent["variants"] = children
        items = [it for it in items if it["blk"].lower() not in variant_blks]

        by_cat = {}        # cat -> country -> [item]
        for it in items:
            for cn in (it.get("countries") or [it["country"]]):
                by_cat.setdefault(it["category"], {}).setdefault(cn, []).append(it)

        def yield_key(it):
            y = it.get("yield")
            return (y is None, -(y if isinstance(y, (int, float)) else 0),
                    it["name"].lower())

        def build_countries(by_country):
            countries = []
            n = 0
            for cn in COUNTRY_ORDER:
                its = by_country.get(cn)
                if not its:
                    continue
                its.sort(key=yield_key)
                n += len(its)
                countries.append({"country": cn, "count": len(its), "items": its})
            extras = [it for c in by_country if c not in COUNTRY_ORDER
                      for it in by_country[c]]
            if extras:
                extras.sort(key=yield_key)
                n += len(extras)
                countries.append({"country": "其他国家", "count": len(extras),
                                  "items": extras})
            return countries, n

        # 需要按制导方式细分的大类（复合制导会重复出现在每个制导小类里）
        GUIDANCE_CATS = ("missile_aam", "missile_agm", "missile_atgm", "guided_bomb")

        groups = []
        order = list(self.AMMO_CATEGORY_ORDER) + \
            [c for c in sorted(by_cat) if c not in self.AMMO_CATEGORY_ORDER]
        total = 0
        for cat in order:
            by_country = by_cat.get(cat)
            if not by_country:
                continue
            if cat in GUIDANCE_CATS:
                # 按制导方式细分：红外/电视/激光/GPS/半主动雷达/主动雷达/…
                by_guidance = {}   # guidance -> country -> [item]
                for cn, its in by_country.items():
                    for it in its:
                        gs = it.get("guidance") or ["无引导"]
                        for g in gs:
                            by_guidance.setdefault(g, {}).setdefault(cn, []).append(it)
                subs = []
                n = 0
                for g in list(W.GUIDANCE_ORDER) + ["无引导"]:
                    bgc = by_guidance.get(g)
                    if not bgc:
                        continue
                    countries, sub_n = build_countries(bgc)
                    n += sub_n
                    subs.append({"id": g, "cn": g, "count": sub_n, "countries": countries})
                total += n
                groups.append({"id": cat, "cn": W.WEAPON_CATEGORY_CN.get(cat, cat),
                               "count": n, "subs": subs})
            else:
                countries, n = build_countries(by_country)
                total += n
                groups.append({"id": cat, "cn": W.WEAPON_CATEGORY_CN.get(cat, cat),
                               "count": n, "countries": countries})
        # 炸弹 + 制导炸弹折叠到一个「炸弹」组（放在列表最前）。玩家反馈「铁炸弹和制导炸弹混在
        # 炸弹目录里找不动」，所以子类名直接写成「铁炸弹（自由落体）」「制导炸弹」，并把
        # 集束/火箭助推/核弹/深水炸弹做成筛选胶囊（bombFilters），前端点一下只看那一类。
        BOMB_SUB_IDS = ("bomb", "guided_bomb")
        bomb_subs = [g for g in groups if g["id"] in BOMB_SUB_IDS]
        groups = [g for g in groups if g["id"] not in BOMB_SUB_IDS]
        if bomb_subs:
            bomb_cn = {"bomb": "铁炸弹（自由落体）", "guided_bomb": "制导炸弹"}
            for s in bomb_subs:
                s["cn"] = bomb_cn.get(s["id"], s["cn"])
                s["bombClass"] = "iron" if s["id"] == "bomb" else "guided"
            bomb_items = [it for it in items if it.get("bombClass")]
            uniq = {it["blk"].lower() for it in bomb_items}

            def bcount(pred):
                return len({it["blk"].lower() for it in bomb_items if pred(it)})

            def uniq_in_group(g):
                """一个分组下按 blk 去重后的条目数（原来 count 会把「多国共用/复合制导」重复计，
                炸弹组里和筛选胶囊并排显示时对不上，这里统一成去重数）。"""
                seen = set()

                def walk(o):
                    for c in o.get("countries") or []:
                        for it in c.get("items") or []:
                            seen.add(it["blk"].lower())
                    for s in o.get("subs") or []:
                        walk(s)
                walk(g)
                return len(seen)

            for s in bomb_subs:
                for sub2 in s.get("subs") or []:
                    sub2["count"] = uniq_in_group(sub2)
                s["count"] = uniq_in_group(s)
            filters = [
                {"id": "all", "cn": "全部炸弹", "count": len(uniq)},
                {"id": "iron", "cn": "铁炸弹", "count": bcount(lambda it: it["bombClass"] == "iron")},
                {"id": "guided", "cn": "制导炸弹", "count": bcount(lambda it: it["bombClass"] == "guided")},
            ]
            for fid in BOMB_FLAG_ORDER:
                n = bcount(lambda it, f=fid: f in (it.get("bombFlags") or []))
                if n:
                    filters.append({"id": fid, "cn": BOMB_FLAG_CN[fid], "count": n})
            groups.insert(0, {"id": "bomb_grp", "cn": "炸弹",
                              "count": sum(s["count"] for s in bomb_subs),
                              "subs": bomb_subs, "bombFilters": filters})
        # 吊舱三小类折叠到一个「吊舱」组，插在「鱼雷」之后。只保留瞄准吊舱 + 机枪机炮吊舱；
        # 干扰物吊舱（countermeasure_pod）归「干扰物/反制」，别混进吊舱（用户要求吊舱只两类）。
        POD_SUB_IDS = ("targeting_pod", "gunpod")
        pod_subs = [g for g in groups if g["id"] in POD_SUB_IDS]
        groups = [g for g in groups if g["id"] not in POD_SUB_IDS]
        if pod_subs:
            pod_group = {"id": "pod", "cn": "吊舱",
                         "count": sum(s["count"] for s in pod_subs),
                         "subs": pod_subs}
            pos = next((i for i, g in enumerate(groups) if g["id"] == "torpedo"), len(groups))
            groups.insert(pos + 1, pod_group)
        # ---- 计数口径统一（P1-1）：所有 count 一律按「blk 去重」的唯一条目数；
        #      国家/制导方式只用于分组，不再把「多国共用 / 复合制导」的同一份弹药重复计
        #      （修复「头部 2267 vs 实际 1302」）。
        def _uniq_count(o):
            seen = set()

            def walk(x):
                for c in x.get("countries") or []:
                    for it in c.get("items") or []:
                        seen.add(str(it.get("blk") or "").lower())
                for sb in x.get("subs") or []:
                    walk(sb)
            walk(o)
            return len(seen)

        for g in groups:
            for sb in (g.get("subs") or []):
                if sb.get("countries"):
                    sb["count"] = _uniq_count(sb)
            g["count"] = _uniq_count(g)
        total = len({str(it.get("blk") or "").lower() for it in items})
        self._ammo_cat = {"total": total, "groups": groups}
        return self._ammo_cat

    # ---------------- 挂架库（复合挂架 containers/*.blk 分类）
    def _container_nested_icon(self, rel, depth=0):
        """挂架引用挂架（TER/MER 里装的还是火箭巢）时，继续往下挖一层拿真实 iconType。

        否则这类双层容器只能拿「按类别」的通用图标（weap_pod），用户看到的图与内容不符。
        最多挖 2 层（防环），拿不到返回空串。
        """
        if not rel or depth > 2:
            return ""
        grel = self.aces.resolve(rel)
        if not grel:
            return ""
        try:
            g = self.aces.load(grel)
        except Exception:
            return ""
        rn = W.rocket_of(g)
        bn = W.first(g, "bomb")
        tn = W.first(g, "torpedo")
        icon = ((W.gvt(rn, "iconType") if isinstance(rn, dict) else "")
                or (W.gvt(bn, "iconType") if isinstance(bn, dict) else "")
                or (W.gvt(tn, "iconType") if isinstance(tn, dict) else "")
                or W.gvt(g, "iconType") or "")
        if icon:
            return icon
        try:
            if W.weapon_category(g, grel) == "container":
                nxt = W.container_target(g, grel)
                if nxt and nxt.lower() != str(rel).lower():
                    return self._container_nested_icon(nxt, depth + 1)
        except Exception:
            pass
        return ""

    def rack_library(self):
        """全局挂架库：扫 aces 的 gamedata/weapons/containers/*.blk（905 个），
        按命名规律分类（MER / TER / AERO-3B / 火箭巢 / 其它），每个挂架解析出：
        引用武器 blk、挂弹数量 bullets、容器自己的 dragCx（顶层，若有）、
        引用武器的 dragCx（rocket/dragCx 或 bomb/dragCx 或顶层）。

        返回 {total, groups:[{id, cn, count, racks:[{name, blk, category, categoryCn,
              mesh, emitters, bullets, amountPerTier, dragCx,
              ref:{blk, exists, category, categoryCn, name, dragCx}}]}]}
        惰性构建一次后缓存（首次冷启动约 6.5 秒，只扫 905 个 container 文件）；
        整份结果落盘（cache/rack_library.json），归档变了才重建。
        """
        if self._rack_lib is not None:
            return self._rack_lib
        with self.lock:
            if self._rack_lib is not None:
                return self._rack_lib
            self._rack_lib = self._cached_view(
                "rack_library", self._build_rack_library, "挂架库", attr="_rack_lib")
            return self._rack_lib

    def _build_rack_library(self):
        paths = [p for p in self.aces.paths()
                 if p.lower().startswith("gamedata/weapons/containers/")
                 and p.lower().endswith(".blk")]
        by_pc = {}
        SYNC.set(total=len(paths))
        for i, rel in enumerate(paths):
            if i % 25 == 0:
                SYNC.set(done=i)
            try:
                tree = self.aces.load(rel)
            except Exception:
                continue
            stem = rel.rsplit("/", 1)[-1][:-4]
            s = W.container_summary(tree)
            cat = W.rack_category(stem)
            ref = s["blk"]
            ref_info = {"blk": ref, "exists": False, "category": "other",
                        "categoryCn": W.WEAPON_CATEGORY_CN["other"], "name": "", "dragCx": None,
                        "icon": "weapon_icon", "iconType": ""}
            if ref:
                grel = self.aces.resolve(ref)
                if grel:
                    ref_info["exists"] = True
                    try:
                        g = self.aces.load(grel)
                        c = W.weapon_category(g, grel)
                        ref_info["category"] = c
                        ref_info["categoryCn"] = W.WEAPON_CATEGORY_CN.get(c, c)
                        ref_info["dragCx"] = W.weapon_dragcx(g)
                        rn = W.rocket_of(g)
                        bn_r = W.bomb_of(g)
                        tn_r = W.first(g, "torpedo")
                        itype = ((W.gvt(rn, "iconType") if isinstance(rn, dict) else "")
                                 or (W.gvt(bn_r, "iconType") if isinstance(bn_r, dict) else "")
                                 or (W.gvt(tn_r, "iconType") if isinstance(tn_r, dict) else "")
                                 or W.gvt(g, "iconType") or "")
                        ref_info["iconType"] = itype
                        ref_info["icon"] = itype or self.icon_category_icon(c)
                        if c == "container" and not itype:
                            # 双层容器（TER/MER 里再装火箭巢）：继续向下挖一层拿真实图标
                            _ni = self._container_nested_icon(ref)
                            if _ni:
                                ref_info["iconType"] = _ni
                                ref_info["icon"] = _ni
                        if rn is not None and W.gvt(rn, "bulletName"):
                            ref_info["name"] = W.gvt(rn, "bulletName")
                        else:
                            ref_info["name"] = grel.rsplit("/", 1)[-1][:-4]
                    except Exception:
                        pass
            rack = {
                "name": stem, "blk": rel, "category": cat,
                "categoryCn": W.RACK_CATEGORY_CN.get(cat, cat),
                "purpose": W.rack_purpose(ref_info["category"], cat),
                "purposeCn": W.RACK_PURPOSE_CN.get(W.rack_purpose(ref_info["category"], cat)),
                "mesh": s["mesh"], "emitters": s["emitters"],
                "bullets": s["bullets"], "amountPerTier": s["amountPerTier"],
                "dragCx": s["dragCx"],   # container 自己顶层 dragCx（无则 None）
                # 挂架图标：优先引用弹药自己的 iconType，其次按挂架类型给通用图标
                "icon": ref_info.get("iconType") or self.icon_category_icon(
                    ref_info["category"], cat),
                "ref": ref_info,
            }
            by_pc.setdefault((rack["purpose"], cat), []).append(rack)
        groups = []
        for purpose in W.RACK_PURPOSE_ORDER:
            subs = []
            for cat in W.RACK_CATEGORY_ORDER:
                racks = by_pc.get((purpose, cat))
                if not racks:
                    continue
                racks.sort(key=lambda x: x["name"].lower())
                subs.append({"id": cat, "cn": W.RACK_CATEGORY_CN[cat],
                             "count": len(racks), "racks": racks})
            if subs:
                groups.append({"id": purpose, "cn": W.RACK_PURPOSE_CN[purpose],
                               "count": sum(s["count"] for s in subs), "subs": subs})
        self._rack_lib = {"total": len(paths), "groups": groups}
        return self._rack_lib

    # ---------------- 干扰物发射器（飞机热焰弹/箔条）
    def _countermeasures(self, t):
        """飞机 blk → 该机引用的干扰物发射器（countermeasure_*.blk），按 blk 合并。

        返回 [{name, blk, path, exists, summary{bullets/bulletsCluster/shotFreq/dragCx/mass/reloadTime},
              error, mounts:[{bullets, slotIndex, tier, preset, external, source}]}]。
        """
        out, byblk = [], {}
        for w in W.weapons_of_unit(t, self.aces):
            blk = w["blk"] or ""
            if not W.is_countermeasure_blk(blk):
                continue
            key = blk.lower()
            g = byblk.get(key)
            if g is None:
                grel = self.aces.resolve(blk)
                summary, error = {}, None
                if grel:
                    try:
                        summary = W.countermeasure_summary(self.aces.load(grel))
                    except Exception as e:
                        error = repr(e)
                g = {"blk": blk, "path": grel, "exists": bool(grel),
                     "summary": summary, "error": error, "mounts": []}
                byblk[key] = g
                out.append(g)
            g["mounts"].append({"bullets": w["bullets"], "slotIndex": w["slotIndex"],
                                "tier": w["tier"], "preset": w["preset"],
                                "external": w["external"], "source": w["source"]})
        for g in out:
            raw = (g["path"] or g["blk"]).rsplit("/", 1)[-1]
            g["name"] = raw[:-4] if raw.lower().endswith(".blk") else raw
        return out

    # ---------------- 舰船武器（新格式 commonWeapons，bismarck/yamato 一类）
    def _ship_weapons(self, t, unit):
        """舰船武器 → 按 triggerGroup 分组的武器 + 弹种 + wpcost 弹量。

        来源有两处（以前只读了第一处，导致鱼雷/水雷/深弹/迫击炮整类不显示）：
          * `commonWeapons/Weapon`（主炮/副炮/防空/部分火箭）；
          * `weapon_presets/preset` → `ships/weaponPresets/<unit>_*.blk` 的 `Weapon`
            （triggerGroup = torpedoes/mine/depth_charge/mortar/rockets，见 W.SHIP_TRIGGER_CN）。
        同一物理发射器会在多个预设变体里重复出现，weapons_of_unit 已按 (blk, emitter) 去重，
        这里额外收集它出现在哪些预设（presets），便于界面提示。

        弹种 = 炮文件里的具名 section（主炮/副炮一节=1 发弹；防空炮一节=一条弹链含多弹）。
        弹量 = char/wpcost/<unit>/modifications/<sectionId>/ammoCount + maxCount。
        """
        wpns = W.weapons_of_unit(t, self.aces)
        groups, order, dsv = {}, [], {}
        for w in wpns:
            key = (w["blk"] or "").lower() or f"#{w['i']}"
            g = groups.get(key)
            if g is None:
                grp = w["triggerGroup"] or "special"
                g = {"blk": w["blk"], "path": None,
                     "group": grp,
                     "groupCn": W.SHIP_TRIGGER_CN.get(grp, grp or "其他"),
                     "mounts": 0, "bullets": w["bullets"], "presets": [],
                     "category": "", "categoryCn": "", "icon": "",
                     "torpedo": None, "bomb": None, "rocket": None,
                     "stats": {}, "shells": [], "error": None}
                groups[key] = g
                order.append(g)
            g["mounts"] += 1
            if w["bullets"] is not None:
                g["bullets"] = w["bullets"]
            # dropSpeed = 投放/发射初速（深弹、迫击炮这类预设里逐具写的数值，炮文件里没有）
            ds = w.get("dropSpeed")
            if isinstance(ds, (int, float)):
                dsv.setdefault(key, []).append(float(ds))
            for pn in (w.get("presets") or ([w["preset"]] if w.get("preset") else [])):
                if pn and pn not in g["presets"]:
                    g["presets"].append(pn)
        for g in order:
            if not g["blk"]:
                continue
            d = self._weapon_detail(g["blk"])
            g["path"] = d.get("path")
            g["category"] = d.get("category") or ""
            g["categoryCn"] = d.get("categoryCn") or ""
            g["icon"] = d.get("icon") or ""
            g["torpedo"] = d.get("torpedo")
            g["bomb"] = d.get("bomb")
            g["rocket"] = d.get("rocket")
            g["stats"] = d.get("stats") or {}
            ds = dsv.get((g["blk"] or "").lower())
            if ds:
                g["stats"]["dropSpeedMin"] = round(min(ds), 2)
                g["stats"]["dropSpeed"] = round(max(ds), 2)
            g["error"] = d.get("error")
            for src in (d.get("belts") or []):
                g["shells"].append({
                    "id": src.get("id"), "kind": src.get("kind"),
                    "bulletCountSum": src.get("bulletCountSum"),
                    "bulletsCartridge": src.get("bulletsCartridge"),
                    "bullets": src.get("bullets") or [],
                })
        # wpcost 弹量（modifications/<sectionId>/ammoCount + maxCount）
        mods = {}
        wkey = self.wpcost_key(unit)
        if wkey:
            try:
                wc = self.char.load(W.WPC)
                node = W.first(wc, wkey)
                m = W.first(node, "modifications")
                if isinstance(m, dict):
                    for k in m.keys():
                        e = W.first(m, k)
                        if not isinstance(e, dict):
                            continue
                        if W.gv(e, "ammoCount") is not None or W.gv(e, "maxCount") is not None:
                            mods[str(k)] = {
                                "ammoCount": W.num_plain(W.gv(e, "ammoCount")),
                                "maxCount": W.num_plain(W.gv(e, "maxCount")),
                            }
            except Exception as e:
                note(f"读舰船 wpcost 失败 {unit}: {e!r}")
        for g in order:
            for s in g["shells"]:
                md = mods.get(s["id"])
                s["mod"] = md
                s["registered"] = md is not None
        return {"weapons": order, "mods": mods}

    # ---------------- 飞机蒙皮材质反查（③）
    def _air_skin_materials(self, ac, groups):
        """从 DamageParts 分组反查该机用到的蒙皮材质（armorclasses.blk）。

        返回 {materials: 可编辑的基础材质（dural/dural7/…，带 armorThickness/armorThrough），
              composites: 复合材质（c_dural3/c_dural7，只读展示 mix）}。
        复合材质的等效厚度由基础材质决定，所以编辑基础材质即全局生效。
        """
        skin_names = set()
        for g in groups:
            if _air_section(g["group"]) == "skin":
                skin_names.add(g["group"])
        comps, bases = [], {}
        for name in sorted(skin_names):
            info = W.armorclass_info(ac, name) if ac is not None else None
            if info and info.get("kind") == "composite":
                comps.append({"name": name, "material": info})
                for k in info.get("mix", {}):
                    bases.setdefault(k, W.armorclass_info(ac, k) if ac is not None else None)
            else:
                bases.setdefault(name, info)
        return {
            "materials": [{"name": k, "material": bases[k]} for k in sorted(bases)],
            "composites": comps,
        }

    # ---------------- 装甲 / 动力
    @staticmethod
    def _trans_theory(t):
        """按 WT 传动模型算「理论极速」（km/h）：

            v = maxRPM × (2π/60) × driveGearRadius × 3.6 ÷ (档位比 × mainGearRatio × sideGearRatio)

        实测校验（BT-5）：maxRPM=1650、driveGearRadius=0.25、main=1.88、side=4.4、
        R 档 -1.89 → 9.9 km/h ≈ 游戏内倒车 10；F 最高档 0.371 → 50.7 km/h
        （顶层 maxFwdSpeed=75 只是引擎每帧封顶，所以"改 maxFwdSpeed 不提速"）。
        """
        try:
            vp = W.first(t, "VehiclePhys")
            mech = W.first(vp, "mechanics") if isinstance(vp, dict) else None
            eng = W.first(vp, "engine") if isinstance(vp, dict) else None
            rpm = W.num_plain(W.gv(eng, "maxRPM")) if isinstance(eng, dict) else None
            r = W.num_plain(W.gv(mech, "driveGearRadius")) if isinstance(mech, dict) else None
            main = W.num_plain(W.gv(mech, "mainGearRatio")) if isinstance(mech, dict) else None
            side = W.num_plain(W.gv(mech, "sideGearRatio")) if isinstance(mech, dict) else None
            gr = W.first(mech, "gearRatios") if isinstance(mech, dict) else None
            ratios = [W.num_plain(x) for x in W.all_of(gr, "ratio")] if isinstance(gr, dict) else []
            fwd = [x for x in ratios if isinstance(x, (int, float)) and x > 0]
            rev = [x for x in ratios if isinstance(x, (int, float)) and x < 0]
            main = main or 1.0
            side = side or 1.0
            k = (2 * 3.141592653589793 / 60) * 3.6          # rpm → rad/s → km/h 系数
            def kmh(ratio):
                if not (rpm and r and ratio):
                    return None
                return round(rpm * k * r / (abs(ratio) * main * side), 2)
            top = min(fwd) if fwd else None            # 传动比最小 = 速度最高档
            return {"rpm": rpm, "driveGearRadius": r, "mainGearRatio": main,
                    "sideGearRatio": side, "ratios": ratios,
                    "topRatio": top, "revRatio": max(rev) if rev else None,
                    "fwdKmh": kmh(top), "revKmh": kmh(max(rev) if rev else None)}
        except Exception:
            return {}

    def _transmission_info(self, t):
        """传动系统（给 UI）：

        * 顶层 maxFwdSpeed/maxRevSpeed/maxAngSpeed —— **物理封顶**，改高一般不提速；
        * VehiclePhys/mechanics —— driveGearRadius（驱动轮半径）、mainGearRatio（主减速比）、
          sideGearRatio（侧减速比）、maxBrakeForce（最大制动力）、steerType（转向类型）、
          gearRatios/ratio（档位比，负=倒、0=空、正=前进）；
        * theory —— 按上面这些算出来的**理论极速**，改完能立刻看到"到底快了多少"。
        """
        mech = W.first(W.first(t, "VehiclePhys"), "mechanics")
        gr = W.first(mech, "gearRatios") if isinstance(mech, dict) else None
        ratios = [W.num_plain(x) for x in W.all_of(gr, "ratio")] if isinstance(gr, dict) else []
        return {
            "maxFwdSpeed": W.num_plain(W.gv(t, "maxFwdSpeed")),
            "maxRevSpeed": W.num_plain(W.gv(t, "maxRevSpeed")),
            "maxAngSpeed": W.num_plain(W.gv(t, "maxAngSpeed")),
            "gearRatios": ratios,
            "driveGearRadius": W.num_plain(W.gv(mech, "driveGearRadius")),
            "mainGearRatio": W.num_plain(W.gv(mech, "mainGearRatio")),
            "sideGearRatio": W.num_plain(W.gv(mech, "sideGearRatio")),
            "maxBrakeForce": W.num_plain(W.gv(mech, "maxBrakeForce")),
            "steerType": W.gvt(mech, "steerType"),
            "theory": self._trans_theory(t),
        }

    def _optics_info(self, t):
        """炮镜/望远镜放大倍率（FOV 越小 = 倍率越高）。
        cockpit 块 = 炮手镜；commanderView 块 = 车长镜/周视镜。"""
        def zoom_of(block_name):
            b = W.first(t, block_name)
            if not isinstance(b, dict):
                return None
            return {
                "zoomOutFov": W.num_plain(W.gv(b, "zoomOutFov")),
                "zoomInFov": W.num_plain(W.gv(b, "zoomInFov")),
            }
        return {"gunner": zoom_of("cockpit"), "commander": zoom_of("commanderView")}

    def _smoke_grenade_of(self, wn, source="modification"):
        """一个 triggerGroup=smoke 的 Weapon 节点 → 烟雾弹摘要（数量/齐射 + 发射器 rocket 参数）。

        mod 路径（改装件 effects）与 commonWeapons 路径共用这一段：
        发射器 blk 的 rocket/smokeShellRad=范围、smokeTime=持续时间、smokeActivateTime=激活延迟。
        """
        launcher_blk = W.gvt(wn, "blk") or ""
        g = {"exists": True, "source": source,
             "count": W.num_plain(W.gv(wn, "bullets")),
             "salvo": W.num_plain(W.gv(wn, "salvo")),
             "salvoDelay": W.num_plain(W.gv(wn, "salvoDelay")),
             "launcherBlk": launcher_blk,
             "launcherShared": True}
        lrel = self.aces.resolve(launcher_blk) if launcher_blk else None
        if lrel:
            try:
                lt = self.aces.load(lrel)
                rk = W.first(lt, "rocket")
                if isinstance(rk, dict):
                    g["smokeShellRad"] = W.num_plain(W.gv(rk, "smokeShellRad"))
                    g["smokeTime"] = W.num_plain(W.gv(rk, "smokeTime"))
                    g["smokeActivateTime"] = W.num_plain(W.gv(rk, "smokeActivateTime"))
                    nm = W.gvt(rk, "bulletName")
                    if nm:
                        g["bulletName"] = nm
            except Exception as e:
                note(f"读烟雾发射器 {launcher_blk} 失败: {e!r}")
        return g

    def _smoke_info(self, t):
        """坦克烟雾系统：抛射烟雾弹 / 炮射烟雾弹 / 引擎烟(ESS) 三块。
        拆包依据：
          * 抛射：modifications/tank_smoke_screen_system_mod/effects/commonWeapons/Weapon[triggerGroup=smoke]
            **或** 直接挂在 commonWeapons/Weapon（P1-2：M1A2 SEP 全家族 / 挑战者2 多切斯特 /
            黑豹 II / TOG II 等 21 台车是这种写法，原来一律显示「本车没有抛射烟雾弹」）
            → bullets=数量, salvo=齐射；发射器 blk 的 rocket/smokeShellRad=范围, smokeTime=持续时间,
            smokeActivateTime=激活延迟（发射器 blk 是全库共享，改它要 clone 成 _user）。
          * 炮射：主炮 blk 顶层以改装名为 section，bullet.bulletType 含 smoke（如 105mm_us_M416_Smoke）
            → bullet.smokeShellRad=范围, bullet.smokeTime=发烟时长, bullet.bulletCount=数量。
          * 引擎烟：载具 blk 顶层 smokeScreenRad/smokeScreenEffectTime/smokeScreenActivateTime
            + modifications/tank_engine_smoke_screen_system（空 section = 该车有 ESS）。
        """
        info = {"grenade": {"exists": False}, "cannon": [], "engine": {"available": False}}
        mods = W.first(t, "modifications")
        sm = W.first(mods, "tank_smoke_screen_system_mod") if isinstance(mods, dict) else None
        if isinstance(sm, dict):
            eff = W.first(sm, "effects")
            cw = W.first(eff, "commonWeapons") if isinstance(eff, dict) else None
            for wn in W.all_of(cw, "Weapon") if isinstance(cw, dict) else []:
                if not isinstance(wn, dict):
                    continue
                if (W.gvt(wn, "triggerGroup") or "").lower() != "smoke":
                    continue
                info["grenade"] = self._smoke_grenade_of(wn, "modification")
                break
        if not info["grenade"].get("exists"):
            # P1-2 回退：车载 commonWeapons 里找烟雾发射器（triggerGroup=smoke，
            # 或 blk 名同时含 smoke 与 launcher/mortar —— 老数据两种写法都有）
            cw_all = W.first(t, "commonWeapons")
            for wn in (W.all_of(cw_all, "Weapon") if isinstance(cw_all, dict) else []):
                if not isinstance(wn, dict):
                    continue
                launcher_blk = (W.gvt(wn, "blk") or "").lower()
                is_smoke = (W.gvt(wn, "triggerGroup") or "").lower() == "smoke"
                if not is_smoke and not ("smoke" in launcher_blk
                                         and ("launcher" in launcher_blk or "mortar" in launcher_blk)):
                    continue
                info["grenade"] = self._smoke_grenade_of(wn, "commonWeapons")
                info["grenade"]["note"] = ("本车烟雾发射器直接挂在 commonWeapons/Weapon（不是改装件），"
                                           "游戏里默认就有，不需要装改装件")
                break
        wpn = W.first(W.first(t, "commonWeapons"), "Weapon")
        if isinstance(wpn, dict):
            cblk = W.gvt(wpn, "blk") or ""
            crel = self.aces.resolve(cblk) if cblk else None
            if crel:
                ct = self.aces.load(crel)
                for k in ct.keys():
                    e = W.first(ct, k)
                    if not isinstance(e, dict):
                        continue
                    b = W.first(e, "bullet")
                    if not isinstance(b, dict):
                        continue
                    if "smoke" not in (W.gvt(b, "bulletType") or "").lower():
                        continue
                    info["cannon"].append({
                        "modName": str(k),
                        "bulletName": W.gvt(b, "bulletName") or "",
                        "bulletCount": W.num_plain(W.gv(b, "bulletCount")),
                        "smokeShellRad": W.num_plain(W.gv(b, "smokeShellRad")),
                        "smokeTime": W.num_plain(W.gv(b, "smokeTime")),
                        "smokeActivateTime": W.num_plain(W.gv(b, "smokeActivateTime")),
                        "cannonBlk": cblk,
                    })
        if isinstance(mods, dict) and W.first(mods, "tank_engine_smoke_screen_system") is not None:
            info["engine"]["available"] = True
        info["engine"].update({
            "rad": W.num_plain(W.gv(t, "smokeScreenRad")),
            "effectTime": W.num_plain(W.gv(t, "smokeScreenEffectTime")),
            "activateTime": W.num_plain(W.gv(t, "smokeScreenActivateTime")),
            "fx": W.gvt(t, "smokeScreenFx"),
            "dmPart": W.gvt(t, "smokeScreenDmPart"),
        })
        return info

    def _clone_weapon_blk(self, blk):
        """把共享武器 blk 复制成同目录 _user 副本（已存在则复用），返回新 rel。
        用于「只改这一台车」的烟雾范围/时长，避免改动全库共享文件。"""
        rel = self.aces.resolve(blk)
        if not rel:
            raise KeyError(f"找不到武器 {blk}")
        new_rel = rel[:-4] + "_user.blk"
        if self.aces.resolve(new_rel):
            return new_rel
        tree = self.aces.load(rel)
        self.aces.put_new(new_rel, W.copy.deepcopy(tree))
        return new_rel

    def _annotate_parts(self, parts, unit, model, kind="tank"):
        """问题 8：给部件清单补「可读中文名 / 在车上哪个位置 / 3D 里有没有独立模型」。

        * cn       = 中文名（wtlib.part_cn，单一事实来源，前端不再另维护规则表）
        * where    = 位置提示（如「炮塔」「车体内部（设备舱）」）
        * in3d     = True 有独立网格 / False 只有伤害模型条目、3D 里看不到 / None 未能检测
        * in3dWhere= 来源层（dmg / collision / xray），前端可显示「需开 X 光才可见」

        3D 可见性只解模型节点名（不解顶点），单台 10~60ms 且按单位缓存；失败不阻断页面。
        """
        idx = None
        try:
            idx = MESH.parts3d_map(unit, model, kind)
        except Exception as e:
            note("3D 部件索引失败 %s：%r" % (unit, e))
        for p in parts:
            # P1-3：容器里的部件 name 带前缀（submodule/ex_armor_01_dm），
            # 中文名/位置/3D 匹配都要用叶子名，否则规则全不命中。
            nm = str(p.get("leaf") or p.get("name") or "")
            grp = str(p.get("group") or "")
            p["cn"] = W.part_cn(nm)
            p["groupCn"] = W.group_cn(grp)
            p["where"] = W.part_where(nm, grp, str(p.get("zone") or ""))
            if idx is None:
                p["in3d"] = None
                p["in3dWhere"] = []
                p["in3dMatch"] = ""
            else:
                ok, srcs, match = MESH.part_in3d(nm, idx)
                p["in3d"] = ok
                p["in3dWhere"] = srcs
                p["in3dMatch"] = match
        return parts

    def tank_page(self, unit):
        kind, rel = self.unit_rel(unit)
        if not rel:
            raise KeyError(f"找不到载具 {unit}（tankmodels / ships / flightmodels / humans 都没有）")
        t = self.aces.load(rel)
        top, groups, parts = W.armor_parts(t, kind=kind)
        # 问题 8：给每个部件补「中文名 / 在车上哪个位置 / 3D 里有没有独立模型」
        model = W.gvt(t, "model")
        self._annotate_parts(parts, unit, model, kind)
        n_3d = sum(1 for p in parts if p.get("in3d") is True)
        n_no3d = sum(1 for p in parts if p.get("in3d") is False)
        eng = W.first(W.first(t, "VehiclePhys"), "engine")
        wpn = W.first(W.first(t, "commonWeapons"), "Weapon")
        gsum = [{"group": g["group"], "groupCn": W.group_cn(g["group"]),
                 "defaults": g["defaults"],
                 "own": g.get("own") or {},
                 "topDefaults": g.get("top") or {},
                 "internal": g["group"].lower() in W.INTERNAL_GROUPS
                             or (kind == "ship" and g["group"].lower() in W.SHIP_INTERNAL_GROUPS),
                 "count": len(g["parts"]),
                 "withArmor": sum(1 for p in g["parts"] if "armorThickness" in p["own"])}
                for g in groups]
        shown = [p for p in parts
                 if not p["internal"] and not p["nonArmor"]]
        ship_weapons = None
        old_format = False
        old_materials = []
        old_weapons = []
        if kind == "ship":
            cw = W.first(t, "commonWeapons")
            old_format = not isinstance(cw, dict)
            if old_format:
                # 旧格式驱逐舰：DamageParts 是「材质类」分组（steel/armor40，同飞机），
                # 装甲厚度在全局材质库 armorclasses.blk；武器是顶层 weapon×N。
                ac_rel = self.aces.resolve(W.AIR_ARMORCLASS)
                ac = self.aces.load(ac_rel) if ac_rel else None
                for g in W.air_damage_groups(t):
                    old_materials.append({
                        "group": g["group"],
                        "material": W.armorclass_info(ac, g["group"]) if ac is not None else None,
                        "parts": [{k: p[k] for k in ("name", "hp")} for p in g["parts"]],
                    })
                for w in W.weapons_of_unit(t, self.aces):
                    old_weapons.append({
                        "blk": w["blk"], "path": self.aces.resolve(w["blk"]) or w["blk"],
                        "speedYaw": w["speedYaw"], "speedPitch": w["speedPitch"],
                        "bullets": w["bullets"],
                    })
            else:
                ship_weapons = self._ship_weapons(t, unit)
        return {
            "unit": unit, "name": self.unit_name(unit), "kind": kind, "blk": rel,
            # 一键还原：该载具在底包（client-base）里有没有原版 blk（mod 新增载具为 false → 按钮置灰）
            "restorable": self._unit_original_rel(unit, rel) is not None,
            "model": model,
            "engine": {"horsePowers": W.num_plain(W.gv(eng, "horsePowers")),
                       "maxRPM": W.num_plain(W.gv(eng, "maxRPM")),
                       "minRPM": W.num_plain(W.gv(eng, "minRPM"))},
            "turret": {"speedYaw": W.num_plain(W.gv(wpn, "speedYaw")),
                       "speedPitch": W.num_plain(W.gv(wpn, "speedPitch")),
                       "bullets": W.num_plain(W.gv(wpn, "bullets")),
                       "pitch": W.weapon_pitch(wpn),
                       "effective": self._weapon_effect_values(t, unit, wpn),
                       "overrides": self._weapon_effect_overrides(t, unit, wpn)},
            "optics": self._optics_info(t),
            "transmission": self._transmission_info(t),
            "tree": top, "groups": gsum, "parts": parts,
            "stats": {"total": len(parts), "groups": len(groups),
                      "coreArmor": len(shown),
                      # 问题 8：3D 里真实有独立模型的部件数 / 没有几何的部件数
                      "partsIn3d": n_3d, "partsNo3d": n_no3d,
                      "parts3dChecked": bool(model) and (n_3d + n_no3d) > 0,
                      "zones": {z: sum(1 for p in parts if p["zone"] == z)
                                for z in W.ZONE_LABEL}},
            "shipWeapons": ship_weapons,
            "oldFormat": old_format, "oldMaterials": old_materials, "oldWeapons": old_weapons,
            "smoke": self._smoke_info(t),
            "wpcostKey": self.wpcost_key(unit),
            "br": _catalog_br(unit),
            "docs": FIELD_DOCS,
            "hasImage": find_unit_image(unit) is not None,
            "imageUrl": ("/api/img/" + unit) if find_unit_image(unit) else None,
        }

    # ---------------- 弹药 / 弹链
    def _wing_arm(self, fm):
        """递归找 Aerodynamics/WingPlane 下的 Arm Float3 → [x,y,z]（主翼气动中心）。"""
        def _find(o):
            if isinstance(o, dict):
                for k, v in o.items():
                    if str(k) == "Arm" and not isinstance(v, (dict, list)):
                        try:
                            vals = [float(x) for x in v]
                            if len(vals) == 3:
                                return vals
                        except Exception:
                            pass
                    r = _find(v)
                    if r:
                        return r
            elif isinstance(o, list):
                for v in o:
                    r = _find(v)
                    if r:
                        return r
            return None
        return _find(W.first(fm, "Aerodynamics"))

    def _mesh_origin(self, unit, kind):
        """3D 预览物理原点：飞机 = 主翼气动中心（fmFile 的 WingPlane/Arm）。坦克/舰船由网格端算。"""
        if kind != "air":
            return None
        try:
            frel = self.air_fm_rel(unit)
            if not frel:
                return None
            return self._wing_arm(self.aces.load(frel))
        except Exception:
            return None
    def _dart_info(self, bnode):
        """一发弹的钢针（Lanz-Odermatt）参数；不是钢针返回 None。

        判据（研究员规格）：damage/kinetic 里存在 `lanzOdermattWorkingLength` 才是钢针分支。
        有 `demarre*` 的是普通穿甲（德马尔），两套系数互斥，绝不混用。
        返回的 P 是后端按校准公式算的当前穿深（mm），前端还会用同一公式做实时预览。
        """
        dmg, path = W._damage_root(bnode)
        kin = W.first(dmg, "kinetic") if isinstance(dmg, dict) else None
        if not isinstance(kin, dict) or W.first(kin, "lanzOdermattWorkingLength") is None:
            return None
        L = W.num_plain(W.gv(kin, "lanzOdermattWorkingLength"))
        rho = W.num_plain(W.gv(kin, "lanzOdermattDensity"))
        mat = W.gvt(kin, "lanzOdermattMaterial") or ""
        dc = W.num_plain(W.gv(bnode, "damageCaliber"))
        bc = W.num_plain(W.gv(bnode, "ballisticCaliber"))
        speed = W.num_plain(W.gv(bnode, "speed"))
        D = None
        if isinstance(dc, (int, float)):
            D = round(float(dc) * 1000.0, 4)
        p = lo_penetration(L, D, rho, speed)
        ld = None
        try:
            if float(L) > 0 and float(D) > 0:
                ld = round(float(L) / float(D), 3)     # 长径比 L/D（钢针穿深的一阶变量）
        except (TypeError, ValueError):
            ld = None
        # 当前值是否已经超出安全范围（老版本/别的工具写进去的脏数据也能标出来，提示玩家修复）
        unsafe = []

        def _chk_out(name, val, lo, hi):
            if isinstance(val, (int, float)) and not (lo <= float(val) <= hi):
                unsafe.append(name)

        _chk_out("L", L, LO_WL_MIN, LO_WL_MAX)
        _chk_out("D", D, LO_D_MIN_MM, LO_D_MAX_MM)
        _chk_out("L/D", ld, LO_LD_MIN, LO_LD_MAX)
        _chk_out("v", speed, LO_SPEED_MIN, LO_SPEED_MAX)
        if isinstance(rho, (int, float)) and not any(abs(float(rho) - x) < 1e-6 for x in LO_DENSITY_STANDARD):
            unsafe.append("ρ")
        return {"workingLength": L, "density": rho, "material": mat,
                "materialCn": LO_MATERIAL_CN.get(mat, mat),
                "brinell": W.num_plain(W.gv(kin, "lanzOdermattBrinellHardnessNumber")),
                "damageCaliber": dc, "ballisticCaliber": bc, "D": D, "ld": ld,
                "speed": speed, "unsafe": unsafe,
                "penetration": None if p is None else round(p, 1),
                "damagePath": path}

    @staticmethod
    def _torpedo_summary(tnode):
        """顶层 `torpedo` 块 → 只读摘要（鱼雷没有弹链，数值都在这里）。

        当量优先 explosiveMass（102 条鱼雷里 98 条只有它）；老字段 explodeHitPower 兜底。
        """
        if not isinstance(tnode, dict):
            return None
        return {
            "mass": W.num_plain(W.gv(tnode, "mass")),
            "caliber": W.num_plain(W.gv(tnode, "caliber")),
            "bulletType": W.gvt(tnode, "bulletType") or "",
            "guidanceType": W.gvt(tnode, "guidanceType") or "",
            "explosiveMass": W.num_plain(W.gv(tnode, "explosiveMass")),
            "explodeHitPower": W.num_plain(W.gv(tnode, "explodeHitPower")),
            "explodeArmorPower": W.num_plain(W.gv(tnode, "explodeArmorPower")),
            "maxSpeedInWater": W.num_plain(W.gv(tnode, "maxSpeedInWater")),
            "iconType": W.gvt(tnode, "iconType") or "",
        }

    def _weapon_detail(self, blk):
        """加载一个武器 blk → {path, exists, category, categoryCn, rocket, stats, belts, error}。

        导弹/火箭/炸弹/容器/副油箱用 rocket/bomb/container 块，机炮用 bullet 列表；
        这里统一分类并把 rocket 块字段（maxG=loadFactorMax / 动力段=timeFire / 阻力=dragCx）抽出。
        """
        if not blk:
            return {"path": None, "exists": False, "category": "other",
                    "categoryCn": W.WEAPON_CATEGORY_CN["other"], "rocket": None,
                    "bomb": None, "torpedo": None,
                    "stats": {}, "belts": [], "error": None}
        grel = self.aces.resolve(blk)
        if not grel and "//" in str(blk):        # 原生数据里有 containers//xxx 双斜杠，兜底解析
            grel = self.aces.resolve(str(blk).replace("//", "/"))
        if not grel:
            return {"path": blk, "exists": False, "category": "other",
                    "categoryCn": W.WEAPON_CATEGORY_CN["other"], "rocket": None,
                    "bomb": None, "torpedo": None,
                    "stats": {}, "belts": [], "error": None}
        try:
            gun = self.aces.load(grel)
        except Exception as e:
            return {"path": grel, "exists": True, "category": "other",
                    "categoryCn": W.WEAPON_CATEGORY_CN["other"], "rocket": None,
                    "bomb": None, "torpedo": None,
                    "stats": {}, "belts": [], "error": repr(e)}
        cat = W.weapon_category(gun, grel)
        rnode = W.rocket_of(gun)
        bnode = W.bomb_of(gun)
        tnode = W.first(gun, "torpedo")
        detail = {
            "path": grel, "exists": True, "category": cat,
            "categoryCn": W.WEAPON_CATEGORY_CN.get(cat, cat),
            "role": W.weapon_purpose(cat),
            "roleCn": W.WEAPON_PURPOSE_CN.get(W.weapon_purpose(cat), ""),
            "rocket": W.rocket_summary(rnode) if rnode is not None else None,
            "bomb": W.bomb_summary(bnode) if bnode is not None else None,
            # 鱼雷没有弹链，靠顶层 torpedo 块；舰船武器页/弹药页要显示当量、口径等
            "torpedo": (self._torpedo_summary(tnode) if isinstance(tnode, dict) else None),
            "stats": {k: W.num_plain(W.gv(gun, k)) for k in
                      ("bullets", "bulletsCartridge", "shotFreq", "shotFreqRndK",
                       "isBulletBelt", "cannon", "weaponType", "reloadTime", "traceFreq",
                       # 散布（射击精度）：炮 blk 顶层 maxDeltaAngle（水平）/ maxDeltaAngleVertical（垂直），单位 rad
                       "maxDeltaAngle", "maxDeltaAngleVertical")},
            "belts": [], "error": None,
        }
        # 图标：真实 iconType 优先（rocket/bomb/torpedo 块或顶层），没有就按类别给通用图标
        rn_ic = W.rocket_of(gun)
        bn_ic = W.bomb_of(gun)
        tn_ic = W.first(gun, "torpedo")
        icon = ((W.gvt(rn_ic, "iconType") if isinstance(rn_ic, dict) else "")
                or (W.gvt(bn_ic, "iconType") if isinstance(bn_ic, dict) else "")
                or (W.gvt(tn_ic, "iconType") if isinstance(tn_ic, dict) else "")
                or W.gvt(gun, "iconType") or "")
        detail["iconType"] = icon
        detail["icon"] = icon or self.icon_category_icon(cat)
        for b in W.gun_belts(gun):
            blist = []
            for i, bn in enumerate(b["bullets"]):
                bi = W.bullet_info(i, bn)
                bi["dart"] = self._dart_info(bn)   # 钢针参数（非钢针为 None）
                blist.append(bi)
            detail["belts"].append({
                "id": b["id"], "kind": b["kind"],
                "bulletsCartridge": b["bulletsCartridge"],
                "bulletCountSum": b["bulletCount_sum"],
                "bullets": blist,
            })
        return detail

    def _proj_angles(self, bullettype):
        """bulletType → 角度相关预设名（读 gamedata/damage_model/projectile_types/<bt>.blk）。

        只读展示用：对比器把 normalizationPreset / slopeEffectPreset 摆出来，说明
        「每个弹种在游戏里有自己的角度归一化」，具体曲线在引擎内部，不在这里。
        结果按 bulletType 缓存（文件很小，但同一弹种会被反复问到）。
        """
        bt = str(bullettype or "").strip()
        if not bt:
            return None
        if bt in self._proj_cache:
            return self._proj_cache[bt]
        out = None
        try:
            rel = self.aces.resolve("gamedata/damage_model/projectile_types/%s.blk" % bt)
            if rel:
                t = self.aces.load(rel)
                out = {
                    "normalizationPreset": W.gvt(t, "normalizationPreset") or "",
                    "slopeEffectPreset": W.gvt(t, "slopeEffectPreset") or "",
                    "ricochetPreset": W.gvt(t, "ricochetPreset") or "",
                }
        except Exception:
            out = None
        self._proj_cache[bt] = out
        return out

    def slope_effect(self):
        """游戏 gamedata/damage_model/slope_effect.blk → JSON（只读）。

        {presets:{<preset>:[{x:<caliberToArmor>, points:[[表角, 厚度倍率M], …]}]}}
        表角是相对装甲表面的角度（0°=掠射、90°=垂直）；着角 = 90° − 表角。
        """
        if getattr(self, "_slope_eff", None) is not None:
            return self._slope_eff
        with self.lock:
            if getattr(self, "_slope_eff", None) is not None:
                return self._slope_eff
            rel = self.aces.resolve("gamedata/damage_model/slope_effect.blk")
            if not rel:
                self._slope_eff = {"ok": False, "presets": {}, "error": "归档里没有 slope_effect.blk"}
                return self._slope_eff
            tree = self.aces.load(rel)
            presets = {}
            for pname in tree.keys():
                sec = W.first(tree, str(pname))
                if not isinstance(sec, dict):
                    continue
                groups = []
                for gname in sec.keys():
                    g = W.first(sec, str(gname))
                    if not isinstance(g, dict):
                        continue
                    x = W.num_plain(W.gv(g, "caliberToArmor"))
                    pts = []
                    for k in g.keys():
                        if not str(k).startswith("slopeEffect"):
                            continue
                        pair = W.first(g, str(k))
                        try:
                            ang = float(pair[0])
                            m = float(pair[1])
                        except Exception:
                            continue
                        pts.append([ang, m])
                    if x is not None and pts:
                        groups.append({"x": float(x), "points": sorted(pts)})
                if groups:
                    presets[str(pname)] = sorted(groups, key=lambda z: z["x"])
            self._slope_eff = {"ok": True, "presets": presets}
            return self._slope_eff

    def ammo_detail(self, blk):
        """单份武器 blk 的完整明细（「弹药 / 弹道对比器」用，**严格只读**）。

        复用 _weapon_detail：炮的每条弹链 + 每发弹的 bullet_info（mass/speed/caliber/Cx/
        explosiveType/explosiveMass/hitpower/kinetic 德马尔系数）+ 钢针 dart（LO 参数与穿深）。
        再补两样对比器需要的只读信息：
          * projectile：{bulletType: {normalizationPreset, slopeEffectPreset, ricochetPreset}}
          * users / userCount：用这份武器的载具名（wpcost 反查；导弹/炸弹/鱼雷有，钢炮弹没有）
        不写任何数据、不产生 change kind。
        """
        d = self._weapon_detail(blk)
        bts = set()
        for b in d.get("belts") or []:
            for bl in b.get("bullets") or []:
                if bl.get("bulletType"):
                    bts.add(bl["bulletType"])
        for key in ("rocket", "bomb"):
            node = d.get(key)
            if isinstance(node, dict) and node.get("bulletType"):
                bts.add(node["bulletType"])
        d["projectile"] = {bt: self._proj_angles(bt) for bt in sorted(bts)}
        p = str(d.get("path") or "")
        stem = p.rsplit("/", 1)[-1][:-4].lower() if p.lower().endswith(".blk") else ""
        users = sorted(self._ammo_users.get(stem) or [])
        d["users"] = [self.unit_name(u) for u in users[:12]]
        d["userCount"] = len(users)
        return d

    # ---------------- 国家国旗（对比器「选国家」卡片 / 科技树背景旗，严格只读）
    # 10 个可玩国家：code 与前端 COUNTRY_CN（country_<code>）一致。
    FLAG_CODES = ("usa", "germany", "ussr", "britain", "japan", "china",
                  "italy", "france", "sweden", "israel")
    # 归档里国旗的目录（10 主国旗 + 76 面子国家 / 历史国旗，共 86 面）
    FLAG_DIR = "images/flags/unit_tooltip/"
    FLAG_CODE_RE = re.compile(r"^[a-z0-9_]+$")
    # 语言表覆盖不到的名字，手工补（只用于「设置 → 科技树背景旗」显示，不参与任何写入）：
    #   · 10 主国家：menu.csv 里只有 `mainmenu/rank/country_<c>`（中文是「xx空军等级」），
    #     而 menu_options.csv 没有裸 country_<c> 行，所以这里按游戏内的国家名补；
    #   · egypt / ukraine / italy_modern / iraq_1963_1991 / somali(a) / sky_pirates /
    #     arachis_*(活动旗) 在语言表里没有国旗行，按旗子含义补中文；
    #   · 同名不同旗（现代版 / 海军旗 / 早期·晚期）加括号消歧，否则选择器里两格一模一样。
    FLAG_CN_EXTRA = {
        "usa": "美国", "germany": "德国", "ussr": "苏联", "britain": "英国",
        "japan": "日本", "china": "中国", "italy": "意大利", "france": "法国",
        "sweden": "瑞典", "israel": "以色列",
        "usa_modern": "美国（现代）", "germany_modern": "德国（现代）",
        "canada_modern": "加拿大（现代）", "hungary_modern": "匈牙利（现代）",
        "south_africa_modern": "南非（现代）", "italy_modern": "意大利（现代）",
        "greece_early": "希腊（早期）", "greece_modern": "希腊（现代）",
        "republic_china": "中华民国",
        "germany_empire_navy": "德意志帝国海军旗",
        "russia_empire_navy": "俄罗斯帝国海军旗",
        "britain_empire_navy": "大不列颠帝国海军旗",
        "south_vietnam_navy": "越南共和国海军旗",
        "egypt": "埃及", "ukraine": "乌克兰",
        "iraq_1963_1991": "伊拉克（1963–1991）",
        "somali": "索马里（旧拼写）", "somalia": "索马里",
        "sky_pirates": "天空海盗（活动）",
        "arachis_bull": "阿拉奇斯 · 公牛（活动）",
        "arachis_hawk": "阿拉奇斯 · 雄鹰（活动）",
    }
    FLAG_EN_EXTRA = {
        "usa": "USA", "germany": "Germany", "ussr": "USSR", "britain": "Britain",
        "japan": "Japan", "china": "China", "italy": "Italy", "france": "France",
        "sweden": "Sweden", "israel": "Israel",
    }

    def _images_pkg(self):
        """惰性打开 client/ui/images.vromfs.bin（国旗等 UI 图片，只读，不进 packages 列表）。"""
        with self.lock:
            if self._images is None:
                self._images = W.Package("images", W.GAME / "client/ui/images.vromfs.bin")
                self._images.open()
            return self._images

    def _flag_codes_all(self):
        """归档 images/flags/unit_tooltip/*.avif 里的全部国旗 code（只读 + 缓存）。

        返回小写 code（不含 country_ 前缀，如 "usa" / "germany_empire" / "russia"），
        按字母序排；主国家 10 面的判断在 flag_names() 里做。
        """
        with self.lock:
            if self._flag_all is not None:
                return self._flag_all
            codes = []
            try:
                pre = self.FLAG_DIR.lower()
                for p in self._images_pkg().paths():
                    low = p.lower()
                    if not low.startswith(pre) or not low.endswith(".avif"):
                        continue
                    stem = p[len(self.FLAG_DIR):-len(".avif")]
                    if stem.lower().startswith("country_"):
                        stem = stem[len("country_"):]
                    stem = stem.lower()
                    if self.FLAG_CODE_RE.match(stem):
                        codes.append(stem)
            except Exception as e:
                note(f"国旗目录扫描失败：{e!r}")
            self._flag_all = sorted(set(codes))
            return self._flag_all

    def flag_names(self):
        """全部可用国旗清单（只读）：[{code,file,en,cn,main,group}]。

        名字取自 lang/menu_options.csv 的 `country_<code>` 行（第 2 列英文 / 第 11 列中文，
        即游戏里国旗下面显示的国家名）；语言表缺行时按 FLAG_CN_EXTRA / code 补。
        主国家 10 面排最前，其余按中文名排。
        """
        if self._flag_list is not None:
            return self._flag_list
        names = {}
        try:
            import csv as _csv
            import io as _io
            raw = self.lang.raw("lang/menu_options.csv").decode("utf-8-sig", "replace")
            for row in _csv.reader(_io.StringIO(raw), delimiter=";"):
                if not row:
                    continue
                k = (row[0] or "").strip().strip('"')
                if not k.startswith("country"):
                    continue
                if k.startswith("country_"):
                    code = k[len("country_"):]
                elif k.startswith("country/"):
                    code = k.split("/", 1)[1]
                else:
                    continue
                en = (row[1] if len(row) > 1 else "").replace("\u200b", "").replace("\u200c", "").strip()
                cn = (row[10] if len(row) > 10 else "").replace("\u200b", "").replace("\u200c", "").strip()
                code = code.strip().lower()
                if code and self.FLAG_CODE_RE.match(code) and (en or cn):
                    names.setdefault(code, {"en": en, "cn": cn})
        except Exception as e:
            note(f"国旗名单读取语言表失败：{e!r}")
        out = []
        for code in self._flag_codes_all():
            hit = names.get(code) or {}
            en = self.FLAG_EN_EXTRA.get(code) or hit.get("en") or code.replace("_", " ").title()
            cn = self.FLAG_CN_EXTRA.get(code) or hit.get("cn") or en
            out.append({
                "code": code,
                "file": "country_%s.avif" % code,
                "en": en,
                "cn": cn,
                "main": code in self.FLAG_CODES,
                "group": "主国家" if code in self.FLAG_CODES else "子国家 / 历史国旗",
            })
        order = {c: i for i, c in enumerate(self.FLAG_CODES)}
        out.sort(key=lambda r: (0 if r["main"] else 1, order.get(r["code"], 99), r["cn"]))
        self._flag_list = out
        return out

    def flag_bytes(self, code):
        """国旗 code → (图片字节, mime) 或 (None, 原因)。只读。

        优先读游戏归档原图 images/flags/unit_tooltip/country_<code>.avif（512×256 AVIF，
        即游戏里 uid 悬浮提示的国旗）；归档读不到时退回导出过的 PNG（data/ui_flags/）。

        code 既可以是 10 个主国家（usa / germany / …），也可以是归档里任意一面
        子国家 / 历史国旗（germany_empire / russia / rok …，共 86 面，见 flag_names()）。
        """
        c = str(code or "").strip().lower()
        if c.startswith("country_"):
            c = c[len("country_"):]
        if not self.FLAG_CODE_RE.match(c):
            return None, "unknown flag: " + c
        if c not in self.FLAG_CODES and c not in self._flag_codes_all():
            return None, "unknown flag: " + c
        try:
            data = self._images_pkg().member_bytes(
                "images/flags/unit_tooltip/country_%s.avif" % c)
            if data:
                return data, "image/avif"
        except Exception as e:
            note(f"国旗读取失败（{c}）：{e!r}")
        if c in self.FLAG_CODES:
            f = ROOT.parent / "data" / "ui_flags" / ("country_%s.png" % c)
            try:
                if f.is_file():
                    return f.read_bytes(), "image/png"
            except Exception:
                pass
        return None, "no flag file: " + c

    # 国家卡片上半部分的主视觉（方案1）：官方「新等级」宣传横幅 800×400。
    # 10 国齐全；缺的依次退 first_battle_<c>（800×600）→ country_<c>_controls_help（教程图）。
    COUNTRY_BG_MEMBERS = ("images/new_rank_%s.avif", "images/first_battle_%s.avif",
                          "images/country_%s_controls_help.avif")

    def country_bg_bytes(self, code):
        """国家 code → (背景图字节, mime, 实际用的是哪一个) 或 (None, 原因, "")。只读。"""
        c = str(code or "").strip().lower()
        if c not in self.FLAG_CODES:
            return None, "unknown country: " + c, ""
        pkg = self._images_pkg()
        for tpl in self.COUNTRY_BG_MEMBERS:
            rel = tpl % c
            try:
                if not pkg.resolve(rel):
                    continue
                data = pkg.member_bytes(rel)
                if data:
                    return data, "image/avif", rel
            except Exception:
                continue
        # 归档里都没有 → 退回导出过的 PNG（data/ui_flags/banner_*.png）
        for name in ("banner_new_rank_%s.png" % c, "banner_first_battle_%s.png" % c):
            f = ROOT.parent / "data" / "ui_flags" / name
            try:
                if f.is_file():
                    return f.read_bytes(), "image/png", name
            except Exception:
                continue
        return None, "no country bg: " + c, ""

    # ---- 弹药图标：游戏 UI 图集 atlases.vromfs.bin → gameuiskin/<bulletType>.avif
    # 游戏里弹药列表（武器 / 弹药面板、X-Ray 装填）用的就是这套图标：
    #   炮弹：ac_shell_tank / ap_tank / aphe_tank / apcbc_tank / apcr_tank / apds_tank /
    #         apdsfs_tank / he_frag_tank / heat_tank / hesh_tank / sap_tank / practice_tank …
    # 归档实测：atlases.vromfs.bin（49.3 MB）里 gameuiskin/ 共 7113 个文件，其中
    #   gameuiskin/*_tank.avif 37 个（坦克 / 舰炮炮弹图标），另有 bullet_* 等 HUD 小图标。
    # 弹药库 127 个 bulletType 里 29 个能精确命中（如 ac_shell_tank、ap_tank）；
    # 其余（多为航炮 / 机枪弹，如 ap_ball_M2）按弹种子类型映射到 <sub>_tank，再退 ac_shell_tank。
    AMMO_ICON_RE = re.compile(r"^[a-z0-9_]{1,80}$")
    AMMO_SUB_ICON = {
        "ap": "ap_tank", "aphe": "aphe_tank", "aphebc": "aphebc_tank",
        "apc": "apc_tank", "apcbc": "apcbc_tank", "apbc": "apbc_tank",
        "apcr": "apcr_tank", "apds": "apds_tank", "apds_fs": "apdsfs_tank", "apfsds": "apdsfs_tank",
        "he": "he_frag_tank", "heat": "heat_tank", "hesh": "hesh_tank",
        "sap": "sap_tank", "saphe": "sap_tank", "sapbc": "sapbc_tank",
        "practice": "practice_tank", "smoke": "smoke_tank", "rocket": "rocket_tank",
        "missile": "rocket_tank", "shrapnel": "shrapnel_tank",
        "incendiary": "he_frag_tank", "special": "ac_shell_tank",
    }
    AMMO_ICON_FALLBACK = "gameuiskin/ac_shell_tank.avif"

    def _atlases_pkg(self):
        if self._atlases is None:
            self._atlases = W.Package("atlases", W.GAME / "client/ui/atlases.vromfs.bin")
            self._atlases.open()
        return self._atlases

    def ammoicon_bytes(self, name, sub=""):
        """弹药 bulletType（如 ac_shell_tank / ap_ball_M2，可带 sub=ap）→ (图片字节, mime)。只读。

        解析顺序：精确 gameuiskin/<bulletType>.avif → 按子类型 <sub>_tank.avif → ac_shell_tank.avif。
        全部从游戏归档读，不写任何数据。
        """
        n = str(name or "").strip().lower().replace("-", "_")
        if n.startswith("gameuiskin/"):
            n = n[len("gameuiskin/"):]
        if n.endswith(".avif"):
            n = n[:-5]
        s = str(sub or "").strip().lower()
        memo = self.__dict__.setdefault("_ammoicon_memo", {})
        ck = n + "|" + s
        if ck in memo:
            return memo[ck]
        try:
            pkg = self._atlases_pkg()
            for rel in self._ammo_icon_candidates(n, s):
                try:
                    if not pkg.resolve(rel):
                        continue
                    data = pkg.member_bytes(rel)
                    if data:
                        memo[ck] = (data, "image/avif")
                        if len(memo) > 3000:
                            memo.clear()
                        return memo[ck]
                except Exception:
                    continue
        except Exception as e:
            note(f"弹药图标读取失败（{n}）：{e!r}")
        return None, "no ammo icon: " + n

    def _ammo_icon_candidates(self, n, sub):
        out = []
        if n and self.AMMO_ICON_RE.match(n):
            out.append("gameuiskin/%s.avif" % n)
            # 精确名不行：按 _ 前缀逐级退化（apcbc_solid_medium_caliber_tank → apcbc_tank …）
            parts = n.split("_")
            for i in range(len(parts) - 1, 0, -1):
                stem = "_".join(parts[:i])
                if stem in self.AMMO_SUB_ICON:
                    out.append("gameuiskin/%s.avif" % self.AMMO_SUB_ICON[stem])
        if sub and self.AMMO_ICON_RE.match(sub) and sub in self.AMMO_SUB_ICON:
            out.append("gameuiskin/%s.avif" % self.AMMO_SUB_ICON[sub])
        out.append(self.AMMO_ICON_FALLBACK)
        seen, uniq = set(), []
        for rel in out:
            if rel not in seen:
                seen.add(rel)
                uniq.append(rel)
        return uniq

    def _custom_presets(self, node):
        """wpcost/<unit>/weapons/custom_presets → {slotIndex: {presetName: {ammoKey: count}}}。

        实测 fw-190d-9：custom_presets/slot[index=1..3]/<预设名>/{<ammoKey>: 数量}。
        这就是「某挂点能挂哪些弹药」的 wpcost 侧权威清单。
        """
        out = {}
        ws = W.first(node, "weapons")
        if not isinstance(ws, dict):
            return out
        cp = W.first(ws, "custom_presets")
        if not isinstance(cp, dict):
            return out
        for slot in W.all_of(cp, "slot"):
            if not isinstance(slot, dict):
                continue
            idx = W.num_plain(W.gv(slot, "index"))
            if idx is None:
                continue
            presets = {}
            for k in slot.keys():
                if str(k) in ("index", "BannedWeaponPreset", "DependentWeaponPreset",
                              "banedBannedWeaponPreset"):
                    continue          # 互斥/依赖声明块（含游戏里拼错的变体），不是预设名
                e = W.first(slot, k)
                if isinstance(e, dict):
                    # 预设块内部还嵌着 DependentWeaponPreset / BannedWeaponPreset 子块
                    # （声明「挂这个预设必须同时挂某个吊舱」），它们不是弹药 key。
                    # 不过滤的话会被当成弹药混进「添加挂载」列表（实测 ef_2000 的 17 条里 6 条是它）。
                    presets[str(k)] = {str(kk): W.num_plain(W.gv(e, kk))
                                       for kk in e.keys()
                                       if str(kk) not in ("DependentWeaponPreset", "BannedWeaponPreset",
                                                          "banedBannedWeaponPreset", "index")}
            out[idx] = presets
        return out

    def _custom_ammo_options(self, custom_map, items):
        """custom_presets 的 {预设名: {wpcost弹药key: 数量}} → 带图标/中文名的扁平列表。

        wpcost 的弹药 key 形如 `bombguns_us_500lb_gbu_54b` / `containers_lau_131a_hydra_70_m247_x3`，
        去掉第一个 `_` 前的前缀后通常等于弹药 blk 的文件名（`us_500lb_gbu_54b.blk`）。
        能匹配上本挂点的 items 就复用它的 icon / cnName；匹配不上退回 weapon_cn + 按前缀猜类别图标。
        前端「添加挂载」列表靠这份富信息画图标卡片（裸 key 画不出图）。
        """
        from names import weapon_cn
        CAT = {"bombguns": "bomb", "rocketguns": "rocket", "containers": "container",
               "torpedoes": "torpedo", "drop": "drop_tank", "weapons": "gun",
               "equipment": "container", "payloadguns": "bomb", "mines": "bomb"}
        by_name = {}
        for it in (items or []):
            if not isinstance(it, dict):
                continue
            nm = str(it.get("name") or "").lower()
            if nm:
                by_name.setdefault(nm, it)
            blk = str(it.get("blk") or "")
            if blk.lower().endswith(".blk"):
                by_name.setdefault(blk.rsplit("/", 1)[-1][:-4].lower(), it)
        out = []
        for pn, ammo in (custom_map or {}).items():
            for ak, cnt in (ammo or {}).items():
                ak = str(ak)
                prefix = ak.split("_", 1)[0].lower() if "_" in ak else ""
                bare = ak.split("_", 1)[1] if "_" in ak else ak
                hit = by_name.get(bare.lower())
                if hit:
                    out.append({"preset": str(pn), "ammo": ak, "count": cnt,
                                "blk": hit.get("blk") or "",
                                "icon": hit.get("icon") or "",
                                "cnName": hit.get("cnName") or weapon_cn(ak) or bare,
                                "categoryCn": hit.get("categoryCn") or ""})
                else:
                    cat = CAT.get(prefix, "")
                    out.append({"preset": str(pn), "ammo": ak, "count": cnt,
                                "blk": "", "icon": self.icon_category_icon(cat) if cat else "",
                                "cnName": weapon_cn(ak) or bare, "categoryCn": ""})
        return out

    def _hardpoint_item(self, blk, bullets):
        """把一条武器 blk 解析成挂点条目（容器会自动解出真实导弹/火箭）。
        容器条目额外带 container/ownDragCx/ref，供挂点视图编辑 dragCx。"""
        d = self._weapon_detail(blk)
        target = None
        own_dragcx = None
        ref_info = None
        ref = None
        is_container = d["exists"] and d["category"] == "container"
        if is_container:
            grel = self.aces.resolve(blk)
            if grel:
                try:
                    gun = self.aces.load(grel)
                    own_dragcx = W.container_summary(gun)["dragCx"]
                    ref = W.container_target(gun, grel)
                    if ref:
                        target = self._weapon_detail(ref)
                        ref_info = {"blk": ref, "dragCx": None}
                        grel2 = self.aces.resolve(ref)
                        if grel2:
                            try:
                                ref_info["dragCx"] = W.weapon_dragcx(self.aces.load(grel2))
                            except Exception:
                                pass
                except Exception:
                    target = None
        name = ""
        if d["rocket"] and d["rocket"].get("bulletName"):
            name = d["rocket"]["bulletName"]
        elif d["exists"] and d["path"]:
            name = d["path"].rsplit("/", 1)[-1][:-4]
        if target and target["rocket"] and target["rocket"].get("bulletName"):
            name = target["rocket"]["bulletName"]
        rocket = target["rocket"] if target else d.get("rocket")
        bomb = target.get("bomb") if target else d.get("bomb")
        length = None
        caliber = None
        for node in (rocket, bomb):
            if isinstance(node, dict):
                if length is None and node.get("length") is not None:
                    length = node["length"]
                if caliber is None and node.get("caliber") is not None:
                    caliber = node["caliber"]
        # 挂架（container）中文名：用「引用弹药的中文名 ×数量」拼（container 名本身通常没官方翻译）
        cn_name = None
        if not is_container:
            # 普通弹药（炸弹/导弹/火箭/机炮）：必须也给中文名。
            # 之前只给 container 生成，导致 A-10A 的 121 个条目里 70 个（58%）悬浮卡显示内部 ID。
            from names import weapon_cn
            _base_cn = weapon_cn(name) or (weapon_cn(d["path"]) if d.get("path") else None)
            if _base_cn:
                cn_name = _base_cn
        if is_container:
            ammo_cn = None
            if target and target.get("rocket") and target["rocket"].get("bulletName"):
                ammo_cn = target["rocket"]["bulletName"]
            elif ref:
                ammo_cn = ref
            if ammo_cn:
                from names import weapon_cn
                base_cn = weapon_cn(ammo_cn) or ammo_cn
                n_bullets = None
                grel = self.aces.resolve(blk)
                if grel:
                    try:
                        ctree = self.aces.load(grel)
                        n_bullets = W.num_plain(W.gv(ctree, "bullets"))
                    except Exception:
                        pass
                cn_name = base_cn + (f" ×{n_bullets}" if n_bullets else "")
        # 小图标：优先真实 iconType；**挂架/吊舱（container）自己没有图标** → 用引用弹药的图标，
        # 再退回「按类别/挂架类型」的通用图标（火箭巢→rockets、瞄准吊舱→weap_pod…）。
        # 这样挂点、挂架库、挂架卡片三处都有图，不会留空。
        icon = ""
        if target and target.get("icon"):
            icon = target["icon"]
        try:
            grel_i = self.aces.resolve(blk)
            if grel_i:
                gt = self.aces.load(grel_i)
                rn_i = W.rocket_of(gt)
                bn_i = W.first(gt, "bomb")
                tn_i = W.first(gt, "torpedo")
                icon = (W.gvt(rn_i, "iconType") if isinstance(rn_i, dict) else "") \
                    or (W.gvt(bn_i, "iconType") if isinstance(bn_i, dict) else "") \
                    or (W.gvt(tn_i, "iconType") if isinstance(tn_i, dict) else "") \
                    or W.gvt(gt, "iconType") or icon
        except Exception:
            pass
        if is_container and ref:
            # 双层容器（TER/MER 里再装火箭巢/吊舱）：继续往下挖一层，拿真实弹药图标
            _nested = self._container_nested_icon(ref)
            if _nested:
                icon = _nested
        if not icon:
            rack_cat = W.rack_category(blk.rsplit("/", 1)[-1][:-4]) if is_container else ""
            icon = self.icon_category_icon(
                (target["category"] if target else d["category"]), rack_cat)
        if ref_info is not None:
            ref_icon = icon if is_container else ((target.get("icon") if target else "") or "")
            if not ref_icon:
                ref_icon = self.icon_category_icon((target or {}).get("category") or "")
            ref_info["icon"] = ref_icon
        return {"blk": blk, "path": d["path"], "exists": d["exists"],
                "category": target["category"] if target else d["category"],
                "categoryCn": target["categoryCn"] if target else d["categoryCn"],
                "name": name, "cnName": cn_name, "bullets": bullets,
                "rocket": rocket, "bomb": bomb, "icon": icon,
                "length": length, "caliber": caliber,
                "container": is_container, "ownDragCx": own_dragcx,
                "ref": ref_info}

    def _hardpoints(self, unit, tree, custom):
        """飞机外部挂点：WeaponSlots 的 slot（tier 非空）+ 旧格式 weapon_presets。

        每个挂点列它能挂的弹药清单（weaponPreset 里的 blk，去重；容器解出真实导弹）。
        wpcost custom_presets/slot[index] 的 ammoKey → count 作为「挂点可挂弹药」另一侧。

        旧格式（如 sbd-3）：weapon_presets/<name>.blk 里不是直接写武器 blk，而是
        `Weapon{slot=N, preset="100lbs"}` —— 即「第 N 个挂点选它自己的哪个 WeaponPreset」。
        所以必须拿 WeaponSlots 的 slot/WeaponPreset 名单反查，才能还原真实弹药。
        """
        out = []
        slots = W.weapon_slots(tree)
        slot_presets = {}                    # slot index → {preset 名 → [weapon dict]}
        for s in slots:
            slot_presets[s["index"]] = {wp["name"]: wp["weapons"] for wp in s["presets"]}

        # 吊舱联动：WeaponPreset 下的 DependentWeaponPreset / BannedWeaponPreset
        # （{slot:Int=目标 WeaponSlot.index, preset:Str=目标预设名}，可多个）
        raw_dep = {}
        _wsn = W.first(tree, "WeaponSlots")
        for _slot in (W.all_of(_wsn, "WeaponSlot") if isinstance(_wsn, dict) else []):
            if not isinstance(_slot, dict):
                continue
            _si = W.num_plain(W.gv(_slot, "index"))
            for _pr in W.all_of(_slot, "WeaponPreset"):
                if not isinstance(_pr, dict):
                    continue
                _nm = W.gvt(_pr, "name") or ""
                deps = [{"slot": W.num_plain(W.gv(d, "slot")), "preset": W.gvt(d, "preset") or ""}
                        for d in W.all_of(_pr, "DependentWeaponPreset") if isinstance(d, dict)]
                bans = [{"slot": W.num_plain(W.gv(b, "slot")), "preset": W.gvt(b, "preset") or ""}
                        for b in W.all_of(_pr, "BannedWeaponPreset") if isinstance(b, dict)]
                if deps or bans:
                    raw_dep[(_si, _nm)] = {"depends": deps, "bans": bans}

        def resolve_slot_ref(node):
            """Weapon{slot, preset} → 该挂点该预设的武器列表。"""
            si = W.num_plain(W.gv(node, "slot"))
            pname = W.gvt(node, "preset") or ""
            cands = slot_presets.get(si)
            if cands is None and si is not None:
                cands = slot_presets.get(int(si))
            if not cands:
                return []
            if pname in cands:
                return cands[pname]
            for k2, v2 in cands.items():     # 大小写/后缀兜底
                if str(k2).lower() == pname.lower():
                    return v2
            return []

        for s in slots:
            if s["tier"] is None:            # 内置（tier 为空）归机炮
                continue
            items, seen = [], set()
            emitters = []
            for wp in s["presets"]:
                for w in wp["weapons"]:
                    if w.get("emitter") and w["emitter"] not in emitters:
                        emitters.append(w["emitter"])
                    if not w["blk"] or w["blk"] in seen:
                        continue
                    seen.add(w["blk"])
                    items.append(self._hardpoint_item(w["blk"], w["bullets"]))
            custom_map = custom.get(s["index"]) or {}
            custom_keys = {}
            for preset_name, ammo in custom_map.items():
                for ak, cnt in ammo.items():
                    custom_keys[ak] = cnt
            out.append({
                "index": s["index"], "tier": s["tier"], "order": s["order"],
                "kind": "slot", "emitters": emitters,
                "presets": [{"name": wp["name"],
                             "items": [self._hardpoint_item(w["blk"], w["bullets"])
                                       for w in wp["weapons"] if w["blk"]],
                             **(raw_dep.get((s["index"], wp["name"])) or {})}
                            for wp in s["presets"]],
                "items": items,
                "maxLen": max([it["length"] for it in items
                               if isinstance(it, dict) and it.get("length") is not None],
                              default=None),   # 该挂点原有弹药的最大长度（尺寸上限参考）
                "customKeys": custom_keys,
                # 完整映射 {WeaponPreset名: {wpcost弹药key: 数量}}：
                # 新建/编辑预设编组时要同时传 slot + preset(WeaponPreset名) + ammo(wpcost弹药key)，
                # 扁平化的 customKeys 丢了这层对应关系，前端没法选。
                "customPresets": custom.get(s["index"]) or {},
                # 上面是「裸 key」，前端画列表时需要图标/中文名，所以这里再给一份富信息：
                # wpcost 的弹药 key（bombguns_us_500lb_gbu_54b）→ 去前缀后按文件名匹配本挂点的 items，
                # 匹配上就复用 item 的 blk/icon/cnName；匹配不上退回 weapon_cn + 类别通用图标。
                "customAmmoOptions": self._custom_ammo_options(
                    custom.get(s["index"]) or {}, items),
            })
        for p in W.weapon_presets_old(tree):
            items, seen = [], set()
            emitters = []
            assignments = []                 # [{slot, preset, blks:[...]}] 每个挂点挂了什么
            weapons = list(p["weapons"])
            # 旧格式（me-262/bf-109z）的挂载在外部 preset blk 里（weaponPresets/<name>.blk）
            if not weapons and p["blk"]:
                try:
                    prel = self.aces.resolve(p["blk"])
                    if prel:
                        ptree = self.aces.load(prel)
                        for wnode in W.all_of(ptree, "Weapon"):
                            if not isinstance(wnode, dict):
                                continue
                            # 情况 A：直接写了 blk
                            if W.gvt(wnode, "blk"):
                                weapons.append({
                                    "blk": W.gvt(wnode, "blk") or "",
                                    "amountPerTier": W.num_plain(W.gv(wnode, "amountPerTier")),
                                    "iconType": W.gvt(wnode, "iconType"),
                                    "emitter": W.gvt(wnode, "emitter"),
                                    "bullets": W.num_plain(W.gv(wnode, "bullets")),
                                })
                                continue
                            # 情况 B：Weapon{slot, preset} → 反查该挂点的 WeaponPreset
                            resolved = resolve_slot_ref(wnode)
                            if not resolved:
                                continue
                            si = W.num_plain(W.gv(wnode, "slot"))
                            pname = W.gvt(wnode, "preset") or ""
                            blks = []
                            for w in resolved:
                                if not w.get("blk"):
                                    continue
                                blks.append(w["blk"])
                                weapons.append({
                                    "blk": w["blk"],
                                    "amountPerTier": w.get("amountPerTier"),
                                    "iconType": w.get("iconType"),
                                    "emitter": w.get("emitter"),
                                    "bullets": w.get("bullets"),
                                })
                            if blks:
                                assignments.append({"slot": si, "preset": pname, "blks": blks})
                except Exception:
                    pass
            for w in weapons:
                if not w.get("blk") or w["blk"] in seen:
                    continue
                seen.add(w["blk"])
                items.append(self._hardpoint_item(w["blk"], w.get("bullets")))
                em = w.get("emitter")
                if em and em not in emitters:
                    emitters.append(em)
            if p["blk"] and not emitters:
                try:
                    prel = self.aces.resolve(p["blk"])
                    if prel:
                        ptree = self.aces.load(prel)
                        for wnode in W.all_of(ptree, "Weapon"):
                            if isinstance(wnode, dict):
                                em = W.gvt(wnode, "emitter")
                                if em and em not in emitters:
                                    emitters.append(em)
                except Exception:
                    pass
            out.append({
                "index": None, "tier": None, "order": None, "kind": "preset",
                "name": p["name"], "reqModification": p["reqModification"],
                "blk": p["blk"], "presets": [], "items": items,
                "assignments": assignments,
                "emitters": emitters, "customKeys": {},
            })
        return out

    def air_hardpoint_page(self, unit):
        """飞机俯视图：机身轮廓 + 挂点标记（坐标来自 3D 骨架 named 节点世界矩阵）。"""
        kind, rel = self.unit_rel(unit)
        if not rel or kind != "air":
            raise KeyError(f"{unit} 不是飞机")
        t = self.aces.load(rel)
        model = W.gvt(t, "model") or ""
        custom = {}
        wkey = self.wpcost_key(unit)
        if wkey:
            try:
                custom = self._custom_presets(W.first(self.char.load(W.WPC), wkey))
            except Exception:
                pass
        hardpoints = self._hardpoints(unit, t, custom)
        geo = {"outline": [], "nodes": {}, "error": None}
        try:
            geo = MESH.air_hardpoint_geo(unit, model)
        except Exception as e:
            geo = {"outline": [], "nodes": {}, "error": str(e)}
        nodes = geo.get("nodes") or {}
        markers = []
        for h in hardpoints:
            xs, ys, zs = [], [], []
            for e in (h.get("emitters") or []):
                p = nodes.get(e)
                if p and (abs(p[0]) > 1e-6 or abs(p[2]) > 1e-6):
                    xs.append(p[0])
                    ys.append(p[1])
                    zs.append(p[2])
            if xs:
                markers.append({
                    "index": h["index"], "tier": h["tier"], "kind": h["kind"],
                    "name": h.get("name") or "",
                    "x": round(sum(xs) / len(xs), 3),
                    "y": round(sum(ys) / len(ys), 3),
                    "z": round(sum(zs) / len(zs), 3),
                    "emitters": h.get("emitters") or [],
                    "items": [{"name": it["name"], "category": it["category"],
                               "categoryCn": it["categoryCn"], "length": it.get("length"),
                               "bullets": it.get("bullets")} for it in h["items"]],
                })
        return {"unit": unit, "model": model, "outline": geo.get("outline") or [],
                "front": geo.get("front") or [], "side": geo.get("side") or [],
                "markers": markers, "error": geo.get("error")}

    def export_page(self, unit):
        """导出 Excel：整合 tank_page（装甲/动力/传动/炮镜）+ ammo_page（弹链/导弹/火箭/炸弹）。"""
        page = self.tank_page(unit)
        try:
            ammo = self.ammo_page(unit)
        except Exception:
            ammo = {"weapons": []}
        en, tu, tr, opt = page.get("engine") or {}, page.get("turret") or {}, \
            page.get("transmission") or {}, page.get("optics") or {}
        br = page.get("br") or {}
        info = [["项目", "值"],
                ["名称", page.get("name")], ["ID", page.get("unit")],
                ["类型", page.get("kind")], ["模型", page.get("model")],
                ["权重 BR", br.get("battleRating") if br.get("found") else "—"],
                ["部件 / 核心装甲", f'{page.get("stats", {}).get("total")} / {page.get("stats", {}).get("coreArmor")}'],
                ["马力（原始 / 游戏显示）",
                 f'{en.get("horsePowers")} / {round(en["horsePowers"] * 0.885, 1) if en.get("horsePowers") is not None else "—"}'],
                ["最高转速 RPM", en.get("maxRPM")],
                ["前进 / 倒车极速 km/h", f'{tr.get("maxFwdSpeed")} / {tr.get("maxRevSpeed")}'],
                ["车体转向 °/s", tr.get("maxAngSpeed")],
                ["方向机 / 高低机 °/s", f'{tu.get("speedYaw")} / {tu.get("speedPitch")}'],
                ["携弹量", tu.get("bullets")],
                ["炮手镜 FOV（低/高）",
                 f'{opt.get("gunner", {}).get("zoomOutFov")} / {opt.get("gunner", {}).get("zoomInFov")}' if opt.get("gunner") else "—"],
                ["车长镜 FOV（低/高）",
                 f'{opt.get("commander", {}).get("zoomOutFov")} / {opt.get("commander", {}).get("zoomInFov")}' if opt.get("commander") else "—"],
                ["档位传动比",
                 "  ".join(f"{'R' if g < 0 else 'N' if g == 0 else 'F'}{i}={g}" for i, g in enumerate(tr.get("gearRatios") or [])) or "—"]]
        armor = [["组", "部件", "部位", "厚度mm", "质量", "材质", "HP", "KE", "CE", "爆反KE", "爆反CE"]]
        for p in page.get("parts") or []:
            armor.append([p.get("group"), p.get("name"), p.get("zoneLabel"),
                          p.get("thickness"), p.get("quality"), p.get("class"),
                          p.get("hp"), p.get("ke"), p.get("ce"),
                          p.get("keEra"), p.get("ceEra")])
        ammo_rows = [["武器", "类型", "弹链/名称", "弹型", "质量kg", "装药kg", "弹速m/s", "口径mm", "引导"]]
        for wi, w in enumerate(ammo.get("weapons") or []):
            wname = self.unit_name(unit) and (w.get("blk") or "").rsplit("/", 1)[-1][:-4]
            for b in w.get("belts") or []:
                for bl in b.get("bullets") or []:
                    ammo_rows.append([f"{wi + 1}. {wname}", w.get("categoryCn"),
                                      bl.get("bulletName") or b.get("id"), bl.get("bulletType"),
                                      bl.get("mass"), bl.get("explosiveMass"), bl.get("speed"),
                                      round(bl["caliber"] * 1000, 1) if bl.get("caliber") is not None else None,
                                      ""])
            r = w.get("rocket")
            if r:
                ammo_rows.append([f"{wi + 1}. {wname}", w.get("categoryCn"),
                                  r.get("bulletName") or "导弹/火箭", r.get("bulletType"),
                                  r.get("mass"), r.get("explosiveMass"), r.get("endSpeed") or r.get("startSpeed"),
                                  round(r["caliber"] * 1000, 1) if r.get("caliber") is not None else None,
                                  r.get("guidanceType")])
            bm = w.get("bomb")
            if bm:
                ammo_rows.append([f"{wi + 1}. {wname}", w.get("categoryCn"),
                                  bm.get("bulletName") or "炸弹", bm.get("bulletType"),
                                  bm.get("mass"), bm.get("explosiveMass"), None,
                                  round(bm["caliber"] * 1000, 1) if bm.get("caliber") is not None else None,
                                  ""])
        sheets = [("基本信息", info), ("装甲", armor), ("弹药", ammo_rows)]
        xlsx = W.build_xlsx(sheets)
        # 直接保存一份到桌面（用户要的是能拿到的 Excel 文件，而不只是浏览器下载）
        saved = None
        try:
            desk = Path.home() / "Desktop" / "WTModTool-导出"
            desk.mkdir(parents=True, exist_ok=True)
            fp = desk / f"{unit}.xlsx"
            fp.write_bytes(xlsx)
            saved = str(fp)
        except Exception:
            pass
        return {"unit": unit, "name": page.get("name"), "xlsx": xlsx, "saved": saved}

    # ---------------- 弹种「本车有没有」映射（belt id ↔ 改装键）
    def _ammo_def_map(self):
        """读 char:config/modifications.blk，建两份映射（首次调用缓存，只读）：
          belt2keys: belt id → [modKey, ...]（靠 effects/additiveBulletMod 回指，**不是键名相等**）
          key2def:   modKey → 定义
        反例：T-34 1941 的弹链叫 76mm_ussr_AP_1942，改装键却叫 76mm_AP_1942，键名不相等；
        老代码按键名相等判断会把「本车其实有」的弹种误判成本车没有。
        """
        if self._ammo_defs_cache is not None:
            return self._ammo_defs_cache
        belt2keys, key2def = {}, {}
        try:
            mods = self.char.load(W.MODS)
            mt = W.first(mods, "modifications")
            if isinstance(mt, dict):
                for k in mt.keys():
                    kk = str(k)
                    d = W.first(mt, kk)
                    if not isinstance(d, dict):
                        continue
                    eff = W.first(d, "effects")
                    if not isinstance(eff, dict):
                        continue
                    if W.first(eff, "additiveBulletMod") is None:
                        continue
                    bid = W.gvt(eff, "additiveBulletMod")
                    if not bid:
                        continue
                    belt2keys.setdefault(bid, []).append(kk)
                    key2def[kk] = d
        except Exception as e:
            note(f"读弹种定义失败: {e!r}")
        self._ammo_defs_cache = {"belt2keys": belt2keys, "key2def": key2def}
        return self._ammo_defs_cache

    def _ammo_donor_map(self):
        """modKey → 第一台真的装了它的载具 wpcost 键（深拷贝源）；只扫 wpcost，惰性一次。"""
        if self._ammo_donors is not None:
            return self._ammo_donors
        donors = {}
        try:
            wc = self.char.load(W.WPC)
            keys = set(self._ammo_def_map()["key2def"].keys())
            for uk in wc.keys():
                u = W.first(wc, uk)
                if not isinstance(u, dict):
                    continue
                m = W.first(u, "modifications")
                if not isinstance(m, dict):
                    continue
                for k in m.keys():
                    kk = str(k)
                    if kk in keys and kk not in donors:
                        if isinstance(W.first(m, kk), dict):
                            donors[kk] = str(uk)
        except Exception as e:
            note(f"扫描弹种母车失败: {e!r}")
        self._ammo_donors = donors
        return donors

    def _ammo_unlocks_path(self):
        return TOOL_DIR / "_ammo_unlocks.json"

    def _load_ammo_unlocks(self):
        """本工具加过的弹种记账：{unit: [modKey, ...]}（只允许移除这里记过的）。"""
        try:
            p = self._ammo_unlocks_path()
            if p.exists():
                d = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(d, dict):
                    return {str(k): [str(x) for x in (v or [])] for k, v in d.items()}
        except Exception:
            pass
        return {}

    def _save_ammo_unlocks(self, d):
        try:
            p = self._ammo_unlocks_path()
            p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        except Exception as e:
            note(f"写 _ammo_unlocks.json 失败: {e!r}")

    def _ammo_fallback_max(self, m, key2def):
        """同车已有弹种条目的 maxCount（当从空模板合成时拿来当备弹上限）。"""
        if isinstance(m, dict):
            for k in m.keys():
                if str(k) not in key2def:
                    continue
                e = W.first(m, k)
                if isinstance(e, dict):
                    mx = W.gv(e, "maxCount")
                    if mx:
                        try:
                            return int(mx)
                        except Exception:
                            pass
        return None

    def _stowage_summary(self, tree):
        """弹药架（ammoStowages）摘要：待发弹药（firstStage）/ 自动装弹机弹匣（autoLoad|autoloader）。

        实测结构（2.61.0.11）：
            ammoStowages/<stow>/shells|charges/<dmPart>/count = Int
            shells/firstStage = true            → 首发弹架（待发、装填快）
            shells/autoLoad = true 或 shells/autoloader = "xxx_dm" → 自动装弹机弹匣
        弹量 = 各 <dmPart>/count 之和（通常每格 1，格数≈弹量）：
            Tiger II H 首发 22 格；T-34-85 20；AMX-13 弹匣 12；T-72 弹匣 22（+22 药筒）；
            BMP-1 40；Strv 103C 50。
        """
        st = W.first(tree, "ammoStowages")
        rows = []
        if not isinstance(st, dict):
            return rows
        skip = ("firstStage", "index", "autoLoad", "autoloader",
                "fireEvent", "explosionEvent", "wreckedPartId")
        for sk in st.keys():
            s = W.first(st, str(sk))
            if not isinstance(s, dict):
                continue
            trig = W.gvt(s, "weaponTrigger")
            for grp in ("shells", "charges"):
                g = W.first(s, grp)
                if not isinstance(g, dict):
                    continue
                slots = []
                for pk in g.keys():
                    if str(pk) in skip:
                        continue
                    node = W.first(g, str(pk))
                    if not isinstance(node, dict):
                        continue
                    cnt = W.gv(node, "count")          # gv 返回底层 int；gvt/num_plain 会变成 "Int(1)" 字符串
                    slots.append((str(pk), int(cnt) if isinstance(cnt, (int, float)) and not isinstance(cnt, bool) else 1))
                if not slots:
                    continue
                rows.append({
                    "stow": str(sk), "group": grp, "weaponTrigger": str(trig or ""),
                    "slots": len(slots),
                    "total": int(sum(v for _n, v in slots)),
                    "firstStage": bool(W.gvt(g, "firstStage")),
                    "autoLoad": bool(W.gvt(g, "autoLoad")) or bool(W.gvt(g, "autoloader")),
                })
        return rows

    def _kind_sensors_restore(self, ch):
        """恢复原车 sensors：清掉工具注入的雷达传感器（如虎王上残留的 Gepard SR/FR）。

        干净来源优先级：
          1) `work/patches/aces.vromfs.bin/gamedata/units/tankmodels/<unit>.blk`（工具留的原版块，实测干净）；
          2) `data/client-base/<版本>/aces.vromfs.bin` 里的同一台车（可能被安装器写脏）；
          3) 都没有 → 仅当 ch["drop"] 为真时，直接删掉顶层 sensors（无雷达车适用）。
        """
        unit = ch["unit"]
        rel, t = self._unit_tree(unit)
        clean = None
        src = None
        try:
            loose = W.GAME / "work/patches/aces.vromfs.bin" / (rel or "")
            if rel and loose.is_file():
                clean = W.dec(loose.read_bytes(), self.aces.arch)
                src = "work/patches/" + rel
        except Exception:
            clean = None
        if not isinstance(clean, dict):
            try:
                base = W.GAME / "data/client-base" / "2.61.0.11" / "aces.vromfs.bin"
                if base.is_file():
                    PK = W.Package("aces", base); PK.open()
                    try:
                        b = PK.load(PK.resolve(rel))
                        if isinstance(b, dict):
                            clean, src = b, "base-aces/" + rel
                    finally:
                        PK.close()
            except Exception:
                clean = None
        changed = []
        if isinstance(clean, dict):
            cs = W.first(clean, "sensors")
            if cs is None:
                if W.first(t, "sensors") is not None:
                    t.pop(Name.of("sensors"), None)
                    changed.append("sensors=删除")
            else:
                t[Name.of("sensors")] = [W.copy.deepcopy(cs)]
                changed.append("sensors=恢复快照")
            for f in ("radarAnimVar", "radarDeployTime", "radarAntenaSpeed", "onRadarAs"):
                cv = W.first(clean, f)
                if cv is None:
                    if W.first(t, f) is not None:
                        t.pop(Name.of(f), None)
                        changed.append(f + "=删除")
                else:
                    t[Name.of(f)] = [W.copy.deepcopy(cv)]
                    changed.append(f + "=恢复")
        elif ch.get("drop"):
            if W.first(t, "sensors") is not None:
                t.pop(Name.of("sensors"), None)
                changed.append("sensors=删除（无干净快照，按 drop 处理）")
        else:
            raise KeyError("没有该车的干净 sensors 快照（work/patches/base-aces 都没有）；可传 drop=true 直接删除顶层 sensors")
        self.aces.put(rel, t)
        return {"blk": rel, "source": src, "changed": changed}

    def _kind_stowage_ammo(self, ch):
        """待发弹药（首发弹架）/ 弹匣容量（自动装弹机）：按新总数重分配各格 count。

        定位：ammoStowages/<stow>/<group>（group = shells|charges）。
        约束：新总数必须 **≥ 格数**（不删格、不清零，否则伤害模型/弹药架可能坏）；0~200000。
        分配：q, r = divmod(total, slots)；前 r 格 q+1，其余 q。
        """
        unit = ch["unit"]
        stow = str(ch.get("stow") or "").strip()
        grp = str(ch.get("group") or "shells").strip()
        try:
            total = int(float(ch.get("total")))
        except (TypeError, ValueError):
            raise KeyError("待发弹药数/弹匣容量必须是数字")
        rel, t = self._unit_tree(unit)
        st = W.first(t, "ammoStowages")
        s = W.first(st, stow) if isinstance(st, dict) else None
        g = W.first(s, grp) if isinstance(s, dict) else None
        if not isinstance(g, dict):
            raise KeyError("该车没有弹药架 %s/%s" % (stow, grp))
        skip = ("firstStage", "index", "autoLoad", "autoloader",
                "fireEvent", "explosionEvent", "wreckedPartId")
        slots = [str(pk) for pk in g.keys()
                 if str(pk) not in skip and isinstance(W.first(g, str(pk)), dict)]
        if not slots:
            raise KeyError("该弹药架没有可写的格子")
        n = len(slots)
        if total < n:
            raise KeyError("不能少于格数 %d（只能增不能减，删格会破坏伤害模型）" % n)
        if total > 200000:
            raise KeyError("数值过大（上限 200000）")
        q, r = divmod(total, n)
        for i, pk in enumerate(slots):
            W.set_int(W.first(g, pk), "count", q + (1 if i < r else 0))
        # P2-2 互校：待发/弹匣总数不能超过「总携弹量」（战局按 bullets 封顶）
        warnings = []
        trig = W.gvt(s, "weaponTrigger")
        cw = W.first(t, "commonWeapons")
        gunblk = ""
        for w in (W.all_of(cw, "Weapon") if isinstance(cw, dict) else []):
            if isinstance(w, dict) and (not trig or W.gvt(w, "trigger") == trig):
                gunblk = str(W.gvt(w, "blk") or "")
                break
        bullets_eff = None
        if gunblk:
            try:
                bullets_eff = self.effective(t, unit, "commonWeapons/Weapon{blk=%s}/bullets" % gunblk)
            except Exception:
                bullets_eff = None
        clamped = False
        if isinstance(bullets_eff, (int, float)) and total > bullets_eff:
            if ch.get("clampBullets"):
                self.write_with_effects(t, "commonWeapons/Weapon{blk=%s}/bullets" % gunblk,
                                        int(total))
                clamped = True
            else:
                warnings.append("待发/弹匣总数 %d > 总携弹量 %d：战局仍按 bullets 封顶，"
                                "建议同时把「总弹量」改到 ≥ %d（或传 clampBullets=true 自动同步）"
                                % (total, int(bullets_eff), total))
        self.aces.put(rel, t)
        out = {"blk": rel, "stow": stow, "group": grp, "slots": n, "total": total,
               "bulletsEffective": bullets_eff, "clampedBullets": clamped}
        if warnings:
            out["warnings"] = warnings
        return out

    def ammo_page(self, unit):
        kind, rel = self.unit_rel(unit)
        if not rel:
            raise KeyError(f"找不到载具 {unit}")
        t = self.aces.load(rel)
        wpns = W.weapons_of_unit(t, self.aces)
        # 同一份炮文件可能被多个挂点共用（一架飞机 4 门 MK108）→ 按 blk 合并
        out, byblk = [], {}
        for w in wpns:
            key = (w["blk"] or "").lower() or f"#{w['i']}"
            g = byblk.get(key)
            if g is None:
                g = {"blk": w["blk"], "path": None, "exists": False, "mounts": [],
                     "stats": {}, "belts": [], "rocket": None,
                     "category": "other", "categoryCn": W.WEAPON_CATEGORY_CN["other"],
                     "error": None}
                byblk[key] = g
                out.append(g)
            g["mounts"].append({"i": w["i"], "source": w["source"],
                                "bullets": w["bullets"], "preset": w["preset"],
                                "slotIndex": w["slotIndex"], "tier": w["tier"],
                                "external": w["external"], "separate": w["separate"],
                                "order": w["order"], "dropSpeed": w["dropSpeed"]})
        _ov_info = self._bullet_override_info(t)          # 改装件 effects 里的携弹量覆写清单
        _enabled_mods = self._enabled_mods_of(unit)       # None = 读不到存档
        for g in out:
            d = self._weapon_detail(g["blk"])
            mounts = g["mounts"]
            g.update(d)
            g["mounts"] = mounts
            # 载具级携弹量（坦克「总弹量」）：commonWeapons/Weapon/bullets，按挂点收集。
            # 炮文件里的 stats.bullets 是 weapon.bullets —— 地面炮普遍是 -1（占位），
            # 不能当作「这辆车能带几发」（旧版界面就把它当成了携弹量，玩家反馈改不了）。
            vb = [m.get("bullets") for m in mounts]
            g["vehicleBullets"] = next((x for x in vb if x is not None), None)
            g["vehicleBulletsAll"] = vb
            # 「生效携弹量」= 顶层 bullets 再套用**已启用**改装件 effects 的覆写（虎王 smoke=70 就是这类）
            _blk_l = str(g.get("blk") or "").replace("\\", "/").lower()
            _ovs = []
            for o in _ov_info:
                if str(o["blk"] or "").replace("\\", "/").lower() != _blk_l:
                    continue
                _ovs.append({"mod": o["mod"],
                             "bullets": W.num_plain(o["bullets"]),
                             "enabled": (_enabled_mods is None or o["mod"] in _enabled_mods)})
            g["bulletOverrides"] = _ovs
            _eff = g["vehicleBullets"]
            _by = None
            for o in _ovs:
                if o["enabled"]:
                    _eff = o["bullets"]
                    _by = o["mod"]
            if len(mounts) > 1:
                # 同一炮文件被多个挂点共用（左右机枪等，trigger 不同、bullets 可能不同）：
                # 卡片级「生效携弹」无法唯一表示 → 只列覆写清单，不当成单个数值显示
                g["effectiveBullets"] = None
                g["effectiveOverriddenBy"] = None
            else:
                g["effectiveBullets"] = _eff
                g["effectiveOverriddenBy"] = _by
            # 射速/装填同样会被 effects 覆写（smoke 快照 shotFreq=0.1334）
            _sf_path = "commonWeapons/Weapon{blk=%s}/shotFreq" % (g.get("blk") or "")
            try:
                g["effectiveShotFreq"] = self.effective(t, unit, _sf_path)
                g["shotFreqOverrides"] = self.overrides_of(t, unit, _sf_path)
            except Exception:
                g["effectiveShotFreq"] = None
                g["shotFreqOverrides"] = []
        wkey = self.wpcost_key(unit)
        mods, wpreset = {}, {}
        custom = {}
        if wkey:
            try:
                wc = self.char.load(W.WPC)
                node = W.first(wc, wkey)
                m = W.first(node, "modifications")
                if isinstance(m, dict):
                    for k in m.keys():
                        e = W.first(m, k)
                        if not isinstance(e, dict):
                            continue
                        mods[str(k)] = {
                            "ammoCount": W.num_plain(W.gv(e, "ammoCount")),
                            "maxCount": W.num_plain(W.gv(e, "maxCount")),
                            "modeCount": W.num_plain(W.gv(e, "modeCount")),
                            "tier": W.num_plain(W.gv(e, "tier")),
                            "group": W.gvt(e, "group"),
                            "reqModification": W.gvt(e, "reqModification"),
                        }
                ws = W.first(node, "weapons")
                if isinstance(ws, dict):
                    for k in ws.keys():
                        e = W.first(ws, k)
                        if not isinstance(e, dict):
                            continue
                        sumw = W.first(e, "sum_weapons")
                        wpreset[str(k)] = {
                            "weaponmask": W.num_plain(W.gv(e, "weaponmask")),
                            "sum_weapons": {str(kk): W.num_plain(W.gv(sumw, kk))
                                            for kk in sumw.keys()} if isinstance(sumw, dict) else {},
                        }
                custom = self._custom_presets(node)
            except Exception as e:
                note(f"读 wpcost 失败 {unit}: {e!r}")
        # 把弹链和 wpcost 弹药条目对起来：靠 config/modifications.blk 的
        # effects/additiveBulletMod 从 belt id 反查改装键（**不能按键名相等**，见 _ammo_def_map）。
        dmap = self._ammo_def_map()
        belt2keys = dmap["belt2keys"]
        unlocks = set(self._load_ammo_unlocks().get(str(unit), []))
        for w in out:
            for b in w["belts"]:
                keys = belt2keys.get(str(b["id"]), [])
                mk = next((k for k in keys if k in mods), (keys[0] if keys else None))
                if not keys and str(b["id"]) in mods:      # 兜底：键名相等（极端情况）
                    mk = str(b["id"])
                b["modKey"] = mk
                b["mod"] = mods.get(mk) if mk else None
                b["registered"] = bool(mk and mk in mods)
                b["canAdd"] = bool(keys)                   # 有游戏定义才谈得上「加入」
                b["addedByTool"] = bool(mk and mk in unlocks)
        cannons = [w for w in out
                   if not any(m.get("external") for m in w["mounts"])
                   and not W.is_countermeasure_blk(w["blk"] or "")]
        countermeasures = self._countermeasures(t) if kind == "air" else []
        hardpoints = self._hardpoints(unit, t, custom)
        # 钢针清单（给「钢针修改器」区块）：只收 damage/kinetic 带 lanzOdermatt* 的弹。
        # weight = 写回时 bullet 节点的路径（默认弹链 'bullet'，具名 section '弹链名/bullet'），
        # 同时带上 blk/belt/index 让写回不依赖路径字符串（多弹位的炮也能定位）。
        # **active 是关键**：共享炮文件里常有多条**同名**钢针弹链（如 ZTZ99A 的
        # 125mm_china_APDS_FS 与 USSR_APDS_FS 都叫 125mm_125_1），只有 wpcost/config/modifications
        # 登记过的那条才会进游戏弹药列表；改没登记的那条 = 改了不生效（玩家反馈的根因）。
        darts = []
        for w in out:
            for b in w["belts"]:
                for bl in b["bullets"]:
                    if not bl.get("dart"):
                        continue
                    active = bool(b["kind"] == "default" or b.get("registered"))
                    darts.append({
                        "unit": unit, "name": self.unit_name(unit),
                        "blk": w["path"] or w["blk"], "belt": b["id"], "kind": b["kind"],
                        "index": bl["i"], "weight": "bullet" if b["kind"] == "default"
                                  else f"{b['id']}/bullet",
                        "bulletName": bl["bulletName"], "bulletType": bl["bulletType"],
                        "registered": bool(b.get("registered")), "modKey": b.get("modKey"),
                        "canAdd": bool(b.get("canAdd")), "active": active,
                        **bl["dart"],
                    })
        return {"unit": unit, "name": self.unit_name(unit), "kind": kind, "blk": rel,
                "weapons": out, "cannons": cannons, "hardpoints": hardpoints,
                "countermeasures": countermeasures, "darts": darts,
                "stowages": self._stowage_summary(t),
                "dartLimits": LO_LIMITS,
                "wpcostKey": wkey, "mods": mods, "weaponPresets": wpreset,
                "enabledModsKnown": _enabled_mods is not None,
                "effectMods": sorted({o["mod"] for o in _ov_info}),
                "lang": {"file": W.LANG_WEAPONRY}}

    # ---------------- 飞机（装甲 / 安定面舵面系数 / 蒙皮等效厚度）
    def _eng_entry(self, name, node, m, src_name=None):
        thr = W.first(m, "ThrustMax") if isinstance(m, dict) else None
        return {
            "name": name,
            "srcName": src_name or name,   # 写回时的真实 FM 键（类型式 = EngineType0）
            "power": W.num_plain(W.gv(m, "Power")),
            "rpmNom": W.num_plain(W.gv(m, "RPMNom")),
            "rpmMax": W.num_plain(W.gv(m, "RPMMax")),
            "rpmMaxAllowed": W.num_plain(W.gv(m, "RPMMaxAllowed")),
            "thrustMax0": W.num_plain(W.gv(thr, "ThrustMax0")) if isinstance(thr, dict) else None,
            "fuelFull": W.num_plain(W.gv(m, "FuelConsumptionOnFullThr")),
        }

    def _unit_is_heli(self, unit):
        """直升机判定（与设备/电子页一致：air 之外再看 blk 里有没有 helicopter 块）。"""
        try:
            kind, rel = self.unit_rel(str(unit))
            if kind == "helicopter":
                return True
            t = self.aces.load(rel) if rel else None
            return bool(t is not None and any(str(k) == "helicopter" for k in t.keys()))
        except Exception:
            return False

    def _air_engines(self, fm, is_heli=False):
        """飞机发动机（FM blk 的 EngineN/Main 或 EngineTypeN/Main）+ 质量（Mass 块）。

        直连式：bf-109z 用 Engine0/Engine1…/Main（Power/RPMNom/… 直接在里面）。
        类型式：EngineTypeN/Main 存真实引擎数据；EngineN 只是「挂载槽」（Type 指向
        EngineTypeN 序号、Main 只有 FuelSystemNum、另带 Nozzle0）。引擎台数 = EngineN 里
        Type 指向的 EngineTypeN **不是助推器(Booster=true)** 的实例数（RATO/JATO 助推器不算）。
        """
        engines = []
        # 1) 直连式 EngineN/Main（只有 Main 里真有 Power 的才算）
        for k in fm.keys():
            ks = str(k)
            if not ks.startswith("Engine") or not ks[6:].isdigit():
                continue
            node = W.first(fm, ks)
            if not isinstance(node, dict):
                continue
            m = W.first(node, "Main")
            if not isinstance(m, dict) or W.num_plain(W.gv(m, "Power")) is None:
                continue
            engines.append(self._eng_entry(ks, node, m))
        # 2) 类型式 EngineTypeN/Main：真实引擎数据在 EngineTypeN.Main，EngineN 只是「挂载槽」
        #    （Type 指向 EngineTypeN 序号，Main 只有 FuelSystemNum，另带 Nozzle0）。
        #    引擎台数 = EngineN 里 Type 指向的 EngineTypeN **不是助推器(Booster=true)** 的实例数。
        if not engines:
            etype = {}   # {序号: (是否助推器, node)}
            for k in fm.keys():
                ks = str(k)
                if not ks.startswith("EngineType") or not ks[10:].isdigit():
                    continue
                node = W.first(fm, ks)
                m = W.first(node, "Main") if isinstance(node, dict) else None
                if isinstance(m, dict) and W.num_plain(W.gv(m, "Power")) is not None:
                    b = W.gv(node, "Booster")
                    booster = bool(getattr(b, "value", b)) if b is not None else False
                    etype[int(ks[10:])] = (booster, node)
            real = []   # [(EngineN 序号, EngineTypeN 序号, EngineTypeN node)]
            for k in fm.keys():
                ks = str(k)
                if not ks.startswith("Engine") or not ks[6:].isdigit():
                    continue
                node = W.first(fm, ks)
                if not isinstance(node, dict):
                    continue
                t = W.num_plain(W.gv(node, "Type"))
                try:
                    ti = int(t)
                except (TypeError, ValueError):
                    continue
                info = etype.get(ti)
                if info is None or info[0]:   # 指向不存在的类型 / 助推器 → 不算真引擎
                    continue
                real.append((int(ks[6:]), ti, info[1]))
            if not real:
                # 兜底（全库实测不会走到：只有 EngineTypeN 没有 EngineN 挂载槽时才需要）
                types = sorted(etype.items(), key=lambda kv: kv[0])
                prop_count = sum(1 for k in fm.keys()
                                 if str(k).startswith("Propeller")
                                 and str(k)[len("Propeller"):].isdigit())
                count = prop_count or len([x for x in types if not x[1][0]]) or 1
                if types:
                    src_name = "EngineType%d" % types[0][0]
                    src_node = types[0][1]
                    for i in range(count):
                        engines.append(self._eng_entry("Engine%d" % i, src_node,
                                                       W.first(src_node, "Main"), src_name))
            else:
                for ei, ti, tnode in real:
                    engines.append(self._eng_entry("Engine%d" % ei, tnode,
                                                   W.first(tnode, "Main"),
                                                   "EngineType%d" % ti))
        ms = W.first(fm, "Mass")
        mass = {}
        if isinstance(ms, dict):
            for f in ("EmptyMass", "Takeoff", "MaxFuelMass0", "OilMass", "MaxNitro"):
                mass[f] = W.num_plain(W.gv(ms, f))
        return {"engines": engines, "mass": mass}

    G = 9.80665                      # 重力加速度（N = kg × G），推重比用

    def _air_perf(self, box):
        """飞机「发动机与质量」汇总 → 功重比 / 推重比（建议 1：按推重比联动的那组数）。

        推力取各发动机 Main/ThrustMax/ThrustMax0。**单位是 kgf**（wtlib 血泪规则：
        「飞机 Thrust 单位是牛顿（5000 kgf = 49000 N）」——实测 MiG-21bis 的 ThrustMax0=4040，
        按 4040 kgf ≈ 39.6 kN 算 T/W≈0.40，正好对上公开数据；按牛顿算只有 0.04，明显不对）。
        所以：推重比 T/W = 静态推力合计(kgf) ÷ 起飞质量(kg)，是无量纲比值。
        直升机/部分螺旋桨机的 ThrustMax0 只是象征值（AH-64E=150，算出来 0.014），
        用 twTrustworthy=False 标出来，界面据此禁用「按推重比联动」。
        """
        engs = box.get("engines") or []
        mass = box.get("mass") or {}
        power = 0.0
        thrust = 0.0
        for e in engs:
            try:
                power += float(e.get("power") or 0)
                thrust += float(e.get("thrustMax0") or 0)
            except (TypeError, ValueError):
                pass
        takeoff = mass.get("Takeoff")
        empty = mass.get("EmptyMass")
        fuel = mass.get("MaxFuelMass0")
        weight_kg = None
        for v in (takeoff, (empty or 0) + (fuel or 0) if (empty or fuel) else None):
            try:
                if v and float(v) > 0:
                    weight_kg = float(v)
                    break
            except (TypeError, ValueError):
                continue
        out = {"engineCount": len(engs), "powerTotal": round(power, 1) or None,
               "thrustTotal": round(thrust, 1) or None,
               "thrustN": round(thrust * self.G, 1) or None,
               "massTakeoff": takeoff, "massEmpty": empty, "massFuel": fuel,
               "weightN": round(weight_kg * self.G, 1) if weight_kg else None,
               "tw": None, "pw": None,
               "note": "推重比 T/W = 静态推力合计（kgf，ThrustMax0）÷ 起飞质量（kg）；"
                       "功重比 = 功率合计(马力) ÷ 起飞质量(t)。"}
        try:
            if weight_kg and thrust > 0:
                out["tw"] = round(thrust / weight_kg, 4)
        except (TypeError, ZeroDivisionError):
            pass
        try:
            if weight_kg and power > 0:
                out["pw"] = round(power / (weight_kg / 1000.0), 2)
        except (TypeError, ZeroDivisionError):
            pass
        # 螺旋桨机 / 直升机的 Main/ThrustMax0 往往只是象征值（实测 AH-64E = 150 kgf，
        # 算出来 T/W 0.014），当推重比用会得出荒唐结果 → 标记「这个字段不能当推重比用」。
        out["twTrustworthy"] = bool(out["tw"] and out["tw"] >= 0.05)
        return out

    def air_page(self, unit):
        kind, rel = self.unit_rel(unit)
        if not rel:
            raise KeyError(f"找不到载具 {unit}")
        if kind != "air":
            raise KeyError(f"{unit} 不是飞机（kind={kind}），飞机数据请用 /api/tank 或 /api/ammo")
        t = self.aces.load(rel)
        fm_rel, fm_tried = self.air_fm_rel(unit)
        if not fm_rel:
            raise KeyError(f"找不到该机的气动模型（{unit}）：试过 "
                           + "、".join(fm_tried or W.air_fm_candidates(unit))
                           + "；可在 /api/air 页面反馈该机型")
        fm = self.aces.load(fm_rel)
        ac_rel = self.aces.resolve(W.AIR_ARMORCLASS)
        ac = self.aces.load(ac_rel) if ac_rel else None

        groups = W.air_damage_groups(t)
        gsum = []
        n_armor = n_skin = 0
        for g in groups:
            mat = W.armorclass_info(ac, g["group"]) if ac is not None else None
            sec = _air_section(g["group"])
            if sec == "armor":
                n_armor += 1
            elif sec == "skin":
                n_skin += 1
            gsum.append({
                "group": g["group"], "section": sec, "material": mat,
                "parts": [{k: p.get(k) for k in ("name", "hp", "genericDamageMult",
                                                  "fireProtectionHp", "armorThickness",
                                                  "armorClass")}
                          for p in g["parts"]],
            })
        aero = W.air_aero_info(fm)
        n_parts = sum(len(g["parts"]) for g in gsum)
        # 问题 8：飞机部件也补中文名 / 位置 / 3D 可见性（与坦克同一套字段）
        _model_air = W.gvt(t, "model")
        for g in gsum:
            for p in g["parts"]:
                p.setdefault("group", g["group"])
            self._annotate_parts(g["parts"], unit, _model_air, "air")
        _all_air_parts = [p for g in gsum for p in g["parts"]]
        n3d = sum(1 for p in _all_air_parts if p.get("in3d") is True)
        nno3d = sum(1 for p in _all_air_parts if p.get("in3d") is False)
        skin_materials = self._air_skin_materials(ac, groups)
        # 出击油量（起飞油量）：fm blk Mass 块（满油总量 MaxFuelMass0 + 各箱 tankN_capacity）
        fuel = W.air_fuel_info(fm)
        # 挂载预设：char/config/wpcost.blk → units/<unit>/weapons（炸弹/火箭/机炮挂点）
        payload = []
        max_flight = None
        wkey = self.wpcost_key(unit)
        if wkey:
            try:
                wc = self.char.load(W.WPC)
                node = W.first(wc, wkey)
                if isinstance(node, dict):
                    payload = W.wpcost_presets(node)
                    max_flight = W.num_plain(W.gv(node, "maxFlightTimeMinutes"))
            except Exception as e:
                note(f"读飞机挂载失败 {unit}: {e!r}")
        fuel["maxFlightTimeMinutes"] = max_flight
        # 最大挂载重量：机体 blk 顶层 WeaponSlots 的 maxloadMass（左/右控制台另有 Left/RightConsoles）
        # 实测：f_15e=11793 / f_16c_block_50=5420 / su_25=4400（kg）
        loadout_limits = {}
        _ws = W.first(t, "WeaponSlots")
        if isinstance(_ws, dict):
            for _f in ("maxloadMass", "maxloadMassLeftConsoles", "maxloadMassRightConsoles"):
                loadout_limits[_f] = W.num_plain(W.gv(_ws, _f))
        _eng_box = self._air_engines(fm, self._unit_is_heli(unit))
        return {
            "unit": unit, "name": self.unit_name(unit), "kind": kind, "blk": rel,
            "fmBlk": fm_rel, "materialBlk": ac_rel, "model": W.gvt(t, "model"),
            "armor": {"groups": gsum,
                      "materialBlk": ac_rel,
                      "materialShared": True},   # 材质是全局库，改一处影响所有飞机
            "skinMaterials": skin_materials,     # 蒙皮等效厚度（③）
            "aero": aero,
            "engines": _eng_box,
            "perf": self._air_perf(_eng_box),    # 建议 1：功重比 / 推重比（界面显示+联动用）
            "fuel": fuel,
            "payload": payload,
            "loadoutLimits": loadout_limits,
            "wpcostKey": wkey,
            "br": _catalog_br(unit),
            "stats": {"groups": len(gsum), "parts": n_parts,
                      "armorGroups": n_armor, "skinGroups": n_skin,
                      "partsIn3d": n3d, "partsNo3d": nno3d,
                      "parts3dChecked": bool(_model_air) and (n3d + nno3d) > 0},
            "docs": AIR_DOCS,
        }

    # ---------------- 电子模块页
    def _ensure_elec_sources(self):
        """惰性扫一遍 wpcost，给每个电子设备键找一个真实装配该键的载具（deepcopy 源），
        并建一个「免费开关」模板（供 wpcost 里 0 装配的键如 RWR 使用）。"""
        if self._elec_sources is not None:
            return
        with self.lock:
            if self._elec_sources is not None:
                return
            sources, template = {}, None
            try:
                wc = self.char.load(W.WPC)
                for uk in wc.keys():
                    u = W.first(wc, uk)
                    if not isinstance(u, dict):
                        continue
                    m = W.first(u, "modifications")
                    if not isinstance(m, dict):
                        continue
                    for k in m.keys():
                        kk = str(k)
                        if kk in _ELEC_KEYS and kk not in sources:
                            entry = W.first(m, kk)
                            if isinstance(entry, dict):
                                sources[kk] = str(uk)
                                if template is None:
                                    template = W.copy.deepcopy(entry)
            except Exception as e:
                note(f"扫描电子设备源失败: {e!r}")
            if template is None:
                raise KeyError("wpcost 里找不到任何电子设备条目，无法 deepcopy")
            self._elec_sources = sources
            self._elec_template = _normalize_elec_entry(template)

    def _sync_wpcost_device(self, unit, key, on):
        """设备块注入时同步 wpcost 解锁/上锁——否则游戏里改装件不存在，块效果无效。
        只处理有对应 wpcost 改装件的设备（激光测距/热成像/夜视）；稳定器/供电/弹道计算机
        不是 wpcost 改装件，返回 None。"""
        wpkey = _DEVICE_WPCOST_KEY.get(key)
        if not wpkey:
            return None
        wkey = self.wpcost_key(unit)
        if not wkey:
            return {"error": "wpcost 里没有这台载具"}
        wc = self.char.load(W.WPC)
        u = W.first(wc, wkey)
        m = W.first(u, "modifications")
        if not isinstance(m, dict):
            return {"error": "wpcost 无 modifications"}
        exists = W.first(m, wpkey) is not None
        if on:
            if exists:
                # 条目已存在但可能是旧代码注入的坏条目（tier=2 / tutorialMission），
                # 重新 normalize 一遍，保证「免费 tier1 无前置」能直接装配。
                node = W.first(m, wpkey)
                _normalize_elec_entry(node)
                self.char.put(W.WPC, wc)
                return {"state": "renormalized", "key": wpkey}
            self._ensure_elec_sources()
            src_unit = self._elec_sources.get(wpkey)
            if src_unit:
                src_mods = W.first(W.first(wc, src_unit), "modifications")
                node = W.copy.deepcopy(W.first(src_mods, wpkey))
            else:
                node = W.copy.deepcopy(self._elec_template)
            _normalize_elec_entry(node)
            m[Name.of(wpkey)] = [node]
            self.char.put(W.WPC, wc)
            return {"state": "on", "key": wpkey}
        if not exists:
            return {"state": "already_off", "key": wpkey}
        del m[Name.of(wpkey)]
        self.char.put(W.WPC, wc)
        return {"state": "off", "key": wpkey}

    def electronics_page(self, unit):
        """电子模块页：列出该类型载具可装的电子设备 + 当前是否已装。"""
        kind, rel = self.unit_rel(unit)
        if not rel:
            raise KeyError(f"找不到载具 {unit}")
        # 直升机与固定翼同为 kind=air，但「直升机夜视系统」只该给直升机：按 blk 里有无
        # helicopter 块区分（与 _warm_meta 判据一致）。
        eff_kind = kind
        if kind == "air":
            try:
                t = self.aces.load(rel)
                if any(str(k) == "helicopter" for k in t.keys()):
                    eff_kind = "helicopter"
            except Exception:
                pass
        wkey = self.wpcost_key(unit)
        equipped = set()
        try:
            wc = self.char.load(W.WPC)
            if wkey:
                u = W.first(wc, wkey)
                m = W.first(u, "modifications")
                if isinstance(m, dict):
                    equipped = {str(k) for k in m.keys()}
        except Exception as e:
            note(f"读电子设备 {unit} 失败: {e!r}")
        cats = list(dict.fromkeys(e[0] for e in ELECTRONICS))
        groups = []
        for cat in cats:
            items = [{"key": e[1], "label": e[2], "tooltip": e[3],
                      "equipped": e[1] in equipped}
                     for e in ELECTRONICS if e[0] == cat and eff_kind in e[4]]
            if items:
                groups.append({"category": cat, "items": items})
        return {"unit": unit, "name": self.unit_name(unit), "kind": eff_kind,
                "wpcostKey": wkey, "groups": groups, "note": ELECTRONICS_NOTE}

    # ---------------- 设备块注入页（直接改坦克/飞机 blk，绕过改装件依赖）
    def _ensure_dev_sources(self):
        if self._dev_sources is not None:
            return
        with self.lock:
            if self._dev_sources is not None:
                return
            self._dev_sources = DEV.source_pieces(self.aces)

    def devices_page(self, unit):
        """设备块注入页：列出该载具可注入的设备块 + 当前是否已存在。"""
        kind, rel = self.unit_rel(unit)
        if not rel:
            raise KeyError(f"找不到载具 {unit}")
        if kind == "air":
            try:
                t = self.aces.load(rel)
                eff_kind = "helicopter" if any(str(k) == "helicopter" for k in t.keys()) else "air"
            except Exception:
                eff_kind = "air"
        else:
            eff_kind = kind
        tree = self.aces.load(rel)
        groups = DEV.report(tree, eff_kind, self.aces, unit)
        note_kind = "air" if eff_kind in ("air", "helicopter") else eff_kind
        return {"unit": unit, "name": self.unit_name(unit), "kind": eff_kind,
                "blk": rel, "groups": groups, "note": DEV.DEVICE_NOTES.get(note_kind, "")}

    # ---------------- 航电注入页（火控计算机 / RWR / 雷达）
    def _ensure_avionics(self):
        """惰性扫 gamedata/sensors/*.blk 建型号目录 + 取 f-4e 源块 + 飞机用到的雷达集合。"""
        if self._avionics_meta is not None:
            return
        with self.lock:
            if self._avionics_meta is not None:
                return
            self._avionics_meta = AV.build_meta(self.aces)
            self._avionics_src = AV.source_pieces(self.aces)
            self._avionics_air = AV.air_radar_stems(self.aces)

    def avionics_page(self, unit):
        """航电注入页：火控计算机（CCIP/CCRP 布尔）+ RWR + 雷达 的当前状态与可选型号。

        飞机/直升机（kind=air，unit_rel 统一归 air）与飞行员/步兵（kind=human）都可注入；
        火控计算机是顶层布尔，对任意单位 blk 均有效。
        """
        kind, rel = self.unit_rel(unit)
        if not rel:
            raise KeyError(f"找不到载具 {unit}")
        if kind not in ("air", "human"):
            raise KeyError(f"{unit} 不是飞机/飞行员（kind={kind}）")
        tree = self.aces.load(rel)
        self._ensure_avionics()
        r = AV.report(tree, self._avionics_meta)
        # 雷达可编辑字段（登记字段 + sensor blk 全数值叶子）挂到 radar 条目上：
        # 按这台飞机**实际装的那本雷达**（radar.blk）枚举，别拿同车 sensors 里顺手的 ESM。
        _rd = r.get("radar") if isinstance(r, dict) else None
        if isinstance(_rd, dict) and _rd.get("blk"):
            try:
                _rd["fields"] = DEV.radar_fields(tree, self.aces, blk=_rd["blk"])
            except Exception:
                _rd["fields"] = []
        cm_kits = W.air_countermeasure_info(tree)
        cm_catalog = self._air_cm_catalog()
        cm_meta = self._air_cm_meta or {}
        ecm_stems, ircm_stems, ecm_detail, ircm_detail = [], [], [], []
        seen = set()
        for it in cm_kits:
            stem = it["stem"]
            ty = (cm_meta.get(stem.lower()) or {}).get("type") or ""
            item = {"stem": stem, "source": it.get("source", "base"), "mod": it.get("mod")}
            if ty == "ecm":
                ecm_detail.append(item)
                if stem not in seen:
                    seen.add(stem)
                    ecm_stems.append(stem)
            else:
                ircm_detail.append(item)
                if stem not in seen:
                    seen.add(stem)
                    ircm_stems.append(stem)
        return {
            "unit": unit, "name": self.unit_name(unit), "kind": kind, "blk": rel,
            **r,
            "radarCatalog": AV.radar_catalog(self._avionics_meta, self._avionics_air),
            "rwrCatalog": AV.rwr_catalog(self._avionics_meta, self._avionics_air),
            "ecm": {"equipped": bool(ecm_stems), "kits": ecm_stems, "detail": ecm_detail},
            "ircm": {"equipped": bool(ircm_stems), "kits": ircm_stems, "detail": ircm_detail},
            "cmCatalog": cm_catalog,
            "note": AV.AVIONICS_NOTE,
        }

    def _air_cm_catalog(self):
        """gamedata/counterMeasures/*.blk → {ecm:[{stem,name,fields}], ircm:[...]}（懒建）。"""
        if self._air_cm_meta is None:
            with self.lock:
                if self._air_cm_meta is None:
                    meta = {}
                    for p in self.aces.paths():
                        low = p.lower()
                        if not (low.startswith("gamedata/countermeasures/") and low.endswith(".blk")):
                            continue
                        stem = p.rsplit("/", 1)[-1][:-4]
                        try:
                            t = self.aces.load(p)
                            meta[stem.lower()] = {"stem": stem,
                                                  "type": (W.gvt(t, "type") or "").lower(),
                                                  "name": W.gvt(t, "nameLocId") or stem,
                                                  "fields": W.cm_kit_fields(t)}
                        except Exception:
                            continue
                    self._air_cm_meta = meta

        def items(ty):
            out = [{"stem": m["stem"], "name": m["name"], "fields": m.get("fields") or []}
                   for m in self._air_cm_meta.values() if m["type"] == ty]
            out.sort(key=lambda x: x["stem"].lower())
            return out
        return {"ecm": items("ecm"), "ircm": items("ircm")}

    def aps_page(self, unit):
        """APS 主动防御系统页：当前状态 + 可复制的母体清单 + 能力边界说明。"""
        kind, rel = self.unit_rel(unit)
        if not rel:
            raise KeyError(f"找不到载具 {unit}")
        if kind != "tank":
            raise KeyError(f"{unit} 不是坦克（kind={kind}），APS 只对坦克有效")
        tree = self.aces.load(rel)
        return {
            "unit": unit, "name": self.unit_name(unit), "kind": kind, "blk": rel,
            "aps": W.aps_info(tree),
            "donors": [{"id": "arena", "cn": "竞技场 Arena-M（俄系硬杀伤）",
                        "donor": "ussr_t_90m_arena_m", "model": "arena_m"},
                       {"id": "trophy", "cn": "战利品 Trophy（以色列/美系硬杀伤）",
                        "donor": "il_merkava_mk_4m", "model": "trophy_hv"}],
            "note": ("实测：APS = 坦克 blk 顶层 ActiveProtectionSystem 块（model=arena_m/trophy_hv 决定"
                     "引擎用哪套拦截逻辑）+ DamageParts 的 aps_sensors/aps_launchers/aps_shields 部件。"
                     "「从母体复制」会把整套块 + 配套 DamageParts 深拷贝进目标车。"
                     "dmPart/launcherDmPart/mountNode/turretNodeName/emitter 引用的是目标车自己的 3D 骨架骨骼，"
                     "若目标车模型里没有同名骨骼，APS 的拦截弹可能无法从正确位置发射/显示（本工具只改 blk，不动 .grp 模型）。"),
        }

    def _ensure_aps_donors(self):
        """惰性取 APS 母体源块（arena_m / trophy_hv），深拷贝素材。"""
        if self._aps_donors is not None:
            return
        with self.lock:
            if self._aps_donors is not None:
                return
            donors = {}
            for did, rel in (("arena", "gamedata/units/tankmodels/ussr_t_90m_arena_m.blk"),
                             ("trophy", "gamedata/units/tankmodels/il_merkava_mk_4m.blk")):
                try:
                    t = self.aces.load(self.aces.resolve(rel))
                    dmg = W.first(t, "DamageParts")
                    donors[did] = {
                        "tree": t,
                        "aps": W.first(t, "ActiveProtectionSystem"),
                        "apsShields": W.first(dmg, "aps_shields") if isinstance(dmg, dict) else None,
                        "apsSensors": W.first(dmg, "aps_sensors") if isinstance(dmg, dict) else None,
                        "apsLaunchers": W.first(dmg, "aps_launchers") if isinstance(dmg, dict) else None,
                    }
                except Exception as e:
                    donors[did] = {"error": str(e)}
            self._aps_donors = donors

    def _ensure_guidance_donors(self):
        """惰性取「制导结构母体」的 guidance 块（改制导方式整体换结构用）。

        saclos→线控(TOW) / laser→激光(地狱火) / optical→光学红外(AIM-9L) / radar→雷达(AIM-120C-7)。
        """
        if self._guidance_donors is not None:
            return
        with self.lock:
            if self._guidance_donors is not None:
                return
            donors = {}
            for gt, rel in (("saclos", "gamedata/weapons/rocketguns/us_127mm_tow.blk"),
                            ("laser", "gamedata/weapons/rocketguns/us_hellfire_agm_114_k.blk"),
                            ("optical", "gamedata/weapons/rocketguns/us_aim9l_sidewinder.blk"),
                            ("radar", "gamedata/weapons/rocketguns/us_aim_120c_7.blk")):
                try:
                    act = self.aces.resolve(rel)
                    t = self.aces.load(act)
                    r = W.rocket_of(t)
                    gd = W.first(r, "guidance") if isinstance(r, dict) else None
                    donors[gt] = {"guidance": gd, "rel": act}
                except Exception as e:
                    donors[gt] = {"error": str(e)}
            self._guidance_donors = donors

    def _aps_copy(self, tree, donor_id):
        """把母体的 ActiveProtectionSystem 块 + aps_shields/sensors/launchers DamageParts
        深拷贝进目标车 blk（原地改，不重赋父节点）。返回写的键名列表。"""
        self._ensure_aps_donors()
        d = self._aps_donors.get(donor_id) or {}
        if not isinstance(d.get("aps"), dict):
            raise KeyError(f"母体 {donor_id} 没有可用的 ActiveProtectionSystem 源块：{d.get('error') or '未知'}")
        wrote = []
        tree[Name.of("ActiveProtectionSystem")] = [W.copy.deepcopy(d["aps"])]
        wrote.append("ActiveProtectionSystem")
        dmg = W.first(tree, "DamageParts")
        if isinstance(dmg, dict):
            for key, src in (("aps_shields", d.get("apsShields")),
                             ("aps_sensors", d.get("apsSensors")),
                             ("aps_launchers", d.get("apsLaunchers"))):
                if isinstance(src, dict):
                    dmg[Name.of(key)] = [W.copy.deepcopy(src)]
                    wrote.append(f"DamageParts/{key}")
        return wrote

    def _air_cm_inject(self, tree, unit, key, on, kit):
        """给飞机注入/删除顶层 counterMeasures 的 ECM/IRCM kit。
        深拷贝真实 counterMeasure 条目骨架（源来自 B-52 ECM / AH-64 IRCM），只改 blk 字符串叶子。"""
        catalog = self._air_cm_catalog()
        stems = [m["stem"] for m in catalog[key]]
        meta = self._air_cm_meta or {}
        if on:
            kit = str(kit or "").strip()
            if kit not in stems:
                kit = stems[0] if stems else ""
            if not kit:
                raise KeyError(f"没有可用的 {key} kit")
            blk = W.AIR_CM_DIR + kit + ".blk"
            src_unit = "nt_b_52h" if key == "ecm" else "ah_64d_i_saraph"
            src_rel = self.aces.resolve("gamedata/flightmodels/" + src_unit + ".blk")
            src_tree = self.aces.load(src_rel) if src_rel else None
            src_cm = W.first(src_tree, "counterMeasures") if isinstance(src_tree, dict) else None
            cm = W.first(tree, "counterMeasures")
            if not isinstance(cm, dict):
                # 血泪规则：新建块必须 deepcopy 真实存在的同类块（这里用母机的 counterMeasures 块）。
                if not isinstance(src_cm, dict):
                    raise KeyError("没有可深拷贝的 counterMeasures 源块")
                cm = W.copy.deepcopy(src_cm)
                cm[Name.of("counterMeasure")] = []   # 清空骨架，避免把母机原有条目一起带进来
                tree[Name.of("counterMeasures")] = [cm]
            entry = None
            for e in W.all_of(src_cm, "counterMeasure") if isinstance(src_cm, dict) else []:
                if isinstance(e, dict):
                    entry = W.copy.deepcopy(e)
                    break
            if entry is None:
                raise KeyError("没有可深拷贝的 counterMeasure 源条目")
            W.set_str(entry, "blk", blk)
            cur = list(cm.get(Name.of("counterMeasure")) or [])
            cm[Name.of("counterMeasure")] = cur + [entry]
            return {"state": "on", "added": [blk]}
        removed = []
        seen = set()
        for it in W.air_countermeasure_info(tree):
            stem = it["stem"]
            if stem in seen:
                continue
            seen.add(stem)
            ty = (meta.get(stem.lower()) or {}).get("type") or ""
            if ty == key:
                n = W.air_countermeasure_remove(tree, stem)
                if n:
                    removed.append(f"{stem}×{n}")
        return {"state": "off", "removed": removed}

    # ---------------- 写：通用
    def _gun(self, blk):
        rel = self.aces.resolve(blk)
        if not rel:
            raise KeyError(f"炮文件不存在：{blk}")
        return rel, self.aces.load(rel)

    def _weapon_size_index(self):
        """{小写成员路径: 归档解压后大小}，只扫 vromfs 元数据（不解压任何文件），惰性一次。"""
        idx = getattr(self, "_wsize_idx", None)
        if idx is not None:
            return idx
        idx = {}
        try:
            for info in self.aces.arch.info_map.values():
                p = str(getattr(info, "path", "")).replace("\\", "/").lower()
                if not p.startswith("gamedata/weapons/") or not p.endswith(".blk"):
                    continue
                try:
                    idx[p] = int(info.size)
                except Exception:
                    continue
        except Exception:
            idx = {}
        self._wsize_idx = idx
        return idx

    def _weapon_content_index(self):
        """{内容 sha1: [成员路径…]} —— gamedata/weapons/**/*.blk 的全库内容索引，惰性建一次。

        为什么要它：原来 `_twin_weapon_rels()` 对**每一发弹药**都要扫「同尺寸候选 + 逐个解压
        逐字节比对」，弹药目录 1319 条 → O(n²)：实测光这一项 **69~124 秒**（整份
        /api/ammo-catalog 冷建的绝大部分）。
        改成一次建「内容哈希 → 同内容文件列表」倒排索引（4651 份武器 blk，约 1s），之后每次
        查询只是一次字典命中。结果与逐字节比对**完全等价**（同字节 ⇔ 同 sha1）。
        同时保留 `_wcontent_rel2sha`（路径→sha），调用方可直接查而不用再解压一遍成员字节。
        """
        idx = getattr(self, "_wcontent_idx", None)
        if idx is not None:
            return idx
        idx = {}
        rel2sha = {}
        try:
            for p in self.aces.paths():
                low = p.lower()
                if not low.startswith("gamedata/weapons/") or not low.endswith(".blk"):
                    continue
                try:
                    sha = hashlib.sha1(self.aces.raw(p)).hexdigest()
                except Exception:
                    continue
                idx.setdefault(sha, []).append(p)
                rel2sha[p] = sha
        except Exception:
            idx = {}
            rel2sha = {}
        self._wcontent_idx = idx
        self._wcontent_rel2sha = rel2sha
        return idx

    def _weapon_sha(self, rel):
        """成员路径 → 内容 sha1（走索引；不在索引里再退回读成员字节）。"""
        self._weapon_content_index()
        sha = getattr(self, "_wcontent_rel2sha", {}).get(rel)
        if sha:
            return sha
        try:
            return hashlib.sha1(self.aces.member_bytes(rel)).hexdigest()
        except Exception:
            return None

    def _twin_weapon_rels(self, rel, limit=64):
        """和 rel **内容完全相同**的武器文件（不含自己）——改动要一起写才真的生效。

        两类孪生：
          ① 命名孪生：`<name>.blk` 与 `<name>_default.blk`（游戏按挂载/预设各挑一个用）；
          ② 异名孪生：文件名毫不相干但字节完全相同（实测 236 组 / 789 个文件）。
        实现：查 `_weapon_content_index()` 的 sha1 倒排索引（等价于逐字节比对，快约 70 倍）；
        内存里改过的成员退回 `_twin_weapon_rels_slow()`，保持「改过就不再算孪生」的语义。
        """
        low = rel.lower()
        if not low.startswith("gamedata/weapons/") or not low.endswith(".blk"):
            return []
        if _is_edited(self.aces, rel):
            return self._twin_weapon_rels_slow(rel, limit)
        sha = self._weapon_sha(rel)
        if not sha:
            return self._twin_weapon_rels_slow(rel, limit)
        group = self._weapon_content_index().get(sha)
        if not group:                       # 索引不可用 / 成员不在索引里 → 退回慢路径
            return self._twin_weapon_rels_slow(rel, limit)
        stem = rel[:-4]
        name_twin = (stem[:-len("_default")] + ".blk"
                     if stem.lower().endswith("_default") else stem + "_default.blk")
        out = []
        # ① 命名孪生优先（与老逻辑的返回顺序一致）
        for p in group:
            if p.lower() == name_twin.lower():
                out.append(p)
                break
        # ② 其余同内容成员（排序，结果稳定）
        for p in sorted(group):
            if len(out) >= limit:
                break
            if p.lower() == low or p in out:
                continue
            out.append(p)
        return out[:limit]

    def _twin_weapon_rels_slow(self, rel, limit=64):
        """和 rel **内容完全相同**的武器文件（慢路径：同尺寸候选 + 逐字节比对）。

        只在「该成员被内存改动过」时使用（改动后就不再与其它文件同字节，语义必须保守）。
        正常查询走 `_twin_weapon_rels()` 的内容 sha1 倒排索引。
        """
        low = rel.lower()
        if not low.startswith("gamedata/weapons/") or not low.endswith(".blk"):
            return []
        try:
            mine = self.aces.member_bytes(rel)
        except Exception:
            return []
        out, seen = [], {low}

        def _try(path):
            try:
                r = self.aces.resolve(path)
                if not r:
                    return
                rl = r.lower()
                if rl in seen:
                    return
                if self.aces.member_bytes(r) == mine:
                    seen.add(rl)
                    out.append(r)
            except Exception:
                return

        # ① 命名孪生（快路）
        stem = rel[:-4]
        if stem.lower().endswith("_default"):
            _try(stem[:-len("_default")] + ".blk")
        else:
            _try(stem + "_default.blk")
        # ② 异名孪生（同大小 → 逐字节比对）
        size = len(mine)
        for p in sorted(p for p, sz in self._weapon_size_index().items() if sz == size):
            if len(out) >= limit:
                break
            _try(p)
        return out

    def _mirror_weapon_edit(self, twins, fn, payload, kind_note):
        """把同一份改动同步写到字节相同的副本文件上。返回写入的旁支路径列表。

        fn(tree, payload) 是对单个 tree 施加改动的函数（返回 wrote 列表/值）。
        """
        done = []
        for t_rel in twins or []:
            try:
                t_tree = self.aces.load(t_rel)
                if fn(t_tree, payload) is None:
                    continue
                self.aces.put(t_rel, t_tree)
                done.append(t_rel)
            except Exception:
                continue          # 副本结构与母体不一致时跳过（不挡住主文件写入）
        return done

    def _belt(self, gun, belt_id):
        for b in W.gun_belts(gun):
            if b["id"] == belt_id:
                return b
        raise KeyError(f"弹链不存在：{belt_id}")

    @staticmethod
    def _belt_bullets_of(tree, belt_id):
        """孪生树里同一条弹链的 bullet 列表（找不到返回 None）。"""
        try:
            for b in W.gun_belts(tree):
                if b["id"] == belt_id:
                    return b["bullets"]
        except Exception:
            return None
        return None

    def _unit_tree(self, unit):
        kind, rel = self.unit_rel(unit)
        if not rel:
            raise KeyError(f"找不到载具 {unit}")
        return rel, self.aces.load(rel)

    # ---------------- 一键还原（载具本体 → 底包原版初始值）
    def _restore_source_defs(self):
        """「一键还原」的数据源候选（按可信度排序）：[(label, Path)]。

        ① **原版备份** `work/backups/aces-original.vromfs.bin` —— 唯一没被工具双写过的原版；
        ② `client-base`（同版本，但装机时会被**双写**进工具改动，可能已是"改过的值"，
           见 DEF-102）→ 只在 ① 里没有该载具时兜底。
        """
        out = []
        orig = getattr(W, "ORIGINAL_ACES", None)
        if orig:
            out.append(("原版备份", orig))
        if W.BASE_ACES:
            out.append(("client-base", W.BASE_ACES))
        return out

    def _restore_pkgs_all(self):
        """把所有还原数据源都打开（惰性 + 缓存）：[(label, Path, Package)]。"""
        if getattr(self, "_restore_pkgs", None) is None:
            self._restore_pkgs = []
            for label, path in self._restore_source_defs():
                try:
                    if not path.is_file():
                        continue
                    pkg = W.Package("base_aces:" + label, path)
                    pkg.open()
                except Exception as e:
                    note("打开还原数据源失败（%s → %s）：%r" % (label, path, e))
                    continue
                self._restore_pkgs.append((label, path, pkg))
        return self._restore_pkgs

    def _base_aces_pkg(self):
        """底包 aces（读「原版载具 blk」用）：优先原版备份，其次 client-base。

        惰性打开 + 缓存；boot/装机后由 boot() 重置。文件缺失时返回 None，
        此时该载具视为「无原版可还原」（与「mod 新增载具」一样，前端统一按不可还原处理）。
        """
        if getattr(self, "_base_aces", None) is None:
            srcs = self._restore_pkgs_all()
            if not srcs:
                return None
            label, path, pkg = srcs[0]
            self._base_aces = pkg
            self._base_aces_src = (str(path), label, W.archive_version(path))
            if label != "原版备份":
                note("还原底包：原版备份不可用，退回 %s（注意这份可能已被工具写入过）" % label)
        return self._base_aces

    def _unit_original_src(self, unit, rel=None):
        """在**所有**还原数据源里找到该载具的原版 blk。

        返回 (label, Path, Package, 成员路径) 或 None（= mod 新增载具，两边都没有）。
        逐个源查，保证「原版备份里没有、client-base 里有」的较新载具也能还原。
        """
        if rel is None:
            _kind, rel = self.unit_rel(unit)
        if not rel:
            return None
        for label, path, pkg in self._restore_pkgs_all():
            hit = pkg.find(rel) or pkg.resolve(rel)
            if hit:
                return (label, path, pkg, hit)
        return None

    def _unit_original_rel(self, unit, rel=None):
        """该载具在还原数据源里的 blk 路径；查不到返回 None（= mod 新增载具，无原版）。"""
        src = self._unit_original_src(unit, rel)
        return src[3] if src else None

    def _tree_diff_count(self, old_tree, new_tree):
        """old_tree → new_tree 逐字段差多少条（与 /api/pending 的 _diff_section 同一口径：
        标量字段逐条、整段新增/删除只算 1 条）。"""
        rows = []

        def add(op, tokens, **k):
            rows.append(op)

        self._diff_section(old_tree, new_tree, [], add, 0, rows)
        return len(rows)

    def _kind_restore_vehicle(self, ch):
        """一键还原：把该载具「本体数据」（单位 blk）还原成**原版**初始值。

        数据源（task-10 定稿，逐级兜底、每级都有明确说明）：
          ① **每车原版快照** `work/original-baseline/<clientVersion>/<unit>.blk`
             —— 首次编辑该车前自动存的原版字节，同版本、逐字节原样，**只读、不参与装机双写**；
          ② `work/backups/aces-original.vromfs.bin`（通常旧版本 → 逐字段合并，保留新版本字段）；
          ③ `data/client-base/<ver>/aces.vromfs.bin`（同版本，但**含工具改动**，只能兜底并给警告）。
        三个源都没有 → 明确报「该载具无原版可还原」（mod 新增载具属于这种）。

        两种还原方式（按数据源与当前客户端的版本是否一致决定）：
          * **同版本**（client-base，或原版备份恰好同版本）→ 整棵 blk 替换，最彻底；
          * **跨版本**（原版备份通常是较早版本）→ 用 `W.restore_values_from()` **逐字段**把
            原值合并进来，**保留**当前版本新增的字段/部件（整包替换会把 2.61 新增的
            stopSignalLights/油箱部件等抹掉 → 载具结构损坏）。

        只动 aces.vromfs.bin 里的单位 blk（gamedata/units/*/*.blk、gamedata/flightmodels/*.blk），
        不含经济（char/wpcost.blk）、语言（lang）、目录（unit-catalog.json）。
        实现 = 直接写回 self.aces.edited[rel]；逐字段 diff 由 /api/pending 自动生成，落地仍走 /api/install。
        mod 新增载具（两个源里都没有对应 blk）→ 报「无原版可还原」，前端据此把按钮置灰。
        """
        unit = str(ch.get("unit") or "").strip()
        if not unit:
            raise KeyError("缺少 unit")
        _kind, rel = self.unit_rel(unit)
        if not rel:
            raise KeyError(f"找不到载具 {unit}（tankmodels / ships / flightmodels / humans 都没有）")
        # 与「当前 client 归档」比，而不是与内存里的 edited 比：还原要覆盖掉所有未安装改动。
        with self.aces.lock:
            cur = W.dec(self.aces.raw(rel), self.aces.arch)
        target, source, cross, added = None, None, False, 0
        # ① 每车原版快照（同版本、逐字节原样）——最可靠，优先
        snap_raw = W.baseline_load(unit)
        if snap_raw:
            try:
                target = W.dec(snap_raw, self.aces.arch)
                source = "每车原版快照"
            except Exception as e:
                note("原版快照解不开（%s）：%r —— 改用下一级数据源" % (W.baseline_path(unit), e))
                target = None
        if target is None:
            # ② 原版备份（aces-original，通常旧版本 → 逐字段合并）/ ③ client-base（同版本但含工具改动）
            src = self._unit_original_src(unit, rel)
            if src is None:
                raise KeyError(
                    "该载具无原版可还原：①每车快照 %s 不存在；②原版备份 %s 里没有 %s；"
                    "③client-base %s 里也没有。mod 新增载具属于这种（原版本就没有它），无需还原。"
                    % (W.baseline_path(unit), getattr(W, "ORIGINAL_ACES", "—"), rel, W.BASE_ACES))
            label, src_path, base, orig_rel = src
            orig = base.load(orig_rel)
            source = label
            same_ver = (W.archive_version(src_path) == "%d.%d.%d.%d" % tuple(W.VERSION))
            if same_ver:
                target = orig                      # 同版本：整棵替换
            else:
                target = W.copy.deepcopy(cur)      # 跨版本：复制当前树后按字段覆盖原值
                st = W.restore_values_from(target, orig)
                added = int(st.get("added") or 0)
                cross = True
        note_txt = None
        if source == "client-base":
            note_txt = ("注意：这份 client-base 是「原厂 + 工具改动」的资源包，可能不含真正的原版值"
                        "（DEF-102）——建议先给该车补一份原版快照（编辑任意字段即可自动生成）")
        n = self._tree_diff_count(cur, target)
        if n == 0:
            # 游戏归档里的本体已是原版：没有「待改动」可生成，但仍要清掉内存里可能残留的
            # 未安装本体改动（用户点还原 = 丢弃该车本体的全部改动，含尚未安装的）。
            self.aces.edited.pop(rel, None)
            self.aces._trees.pop(rel, None)
            out = {"restored": False, "count": 0, "blk": rel, "source": source,
                   "crossVersion": cross, "note": "该载具已是原版，无需还原"}
            if note_txt:
                out["warnings"] = [note_txt]
            return out
        self.aces.put(rel, target)
        out = {"restored": True, "count": n, "blk": rel, "source": source,
               "crossVersion": cross, "added": added}
        if note_txt:
            out["warnings"] = [note_txt]
        return out

    # ---------------- 挂载自检（防「空挂载」）
    def _slot_mount_weapon(self, slot, skip_blk=None):
        """在该挂点的现有预设里找一个「带 emitter + blk」的完整 Weapon 骨架（深拷贝）。

        模板预设若只是槽位交叉引用（Weapon{slot, preset}，没有 blk/emitter），照抄会得到
        「有槽位、武器挂不上」的空挂载 —— 用这个函数换一个真挂点骨架。找不到返回 None。
        """
        for pr in W.all_of(slot, "WeaponPreset"):
            if not isinstance(pr, dict):
                continue
            for w in W.all_of(pr, "Weapon"):
                if not isinstance(w, dict):
                    continue
                b = (W.gvt(w, "blk") or "").strip()
                if not b or not (W.gvt(w, "emitter") or "").strip():
                    continue
                if skip_blk and b == skip_blk:
                    continue
                one = W.copy.deepcopy(w)
                for _bad in ("slot", "preset"):
                    try:
                        one.pop(Name.of(_bad), None)
                    except Exception:
                        pass
                return one
        return None

    def _old_mount_weapon(self, tree, skip_blk=None):
        """旧格式（weapon_presets）：从该机现有预设文件里找一个真挂点 Weapon 骨架（深拷贝）。

        老格式单位的第一条预设常常是 Weapon{slot, preset} 交叉引用（没有 emitter），
        所以还要从该机的新格式 WeaponSlots 预设里兜底借一个（同机模型上的挂点节点通用）。
        """
        def _skeleton(w):
            if not isinstance(w, dict):
                return None
            b = (W.gvt(w, "blk") or "").strip()
            if not b or not (W.gvt(w, "emitter") or "").strip():
                return None
            if skip_blk and b == skip_blk:
                return None
            one = W.copy.deepcopy(w)
            for _bad in ("slot", "preset"):
                try:
                    one.pop(Name.of(_bad), None)
                except Exception:
                    pass
            return one

        wps = W.first(tree, "weapon_presets")
        for p in W.all_of(wps, "preset"):
            if not isinstance(p, dict):
                continue
            pb = W.gvt(p, "blk")
            if not pb:
                continue
            try:
                prel = self.aces.resolve(pb)
                ptree = self.aces.load(prel) if prel else None
            except Exception:
                ptree = None
            if not isinstance(ptree, dict):
                continue
            for w in W.all_of(ptree, "Weapon"):
                one = _skeleton(w)
                if one is not None:
                    return one
        # 兜底：从新格式 WeaponSlots 的预设里借骨架（单位同时存在两套结构时）
        ws = W.first(tree, "WeaponSlots")
        for slot in W.all_of(ws, "WeaponSlot"):
            if not isinstance(slot, dict):
                continue
            for pr in W.all_of(slot, "WeaponPreset"):
                if not isinstance(pr, dict):
                    continue
                for w in W.all_of(pr, "Weapon"):
                    one = _skeleton(w)
                    if one is not None:
                        return one
        return None

    def _mount_selftest(self, holders, weapon_rel, unit=""):
        """挂载结果的写前自检（引擎口径，专治「预设建了、里面是空槽」）：

        * 每组预设里至少 1 个 Weapon；
        * 该 Weapon 的 blk 必须就是本次新增的武器文件（调用方在 put_new 之前调用这里，
          所以只查结构；登记后再查路径是否真的进了成员表）；
        * emitter 必须非空（模型上找不到挂点节点 = 槽位在、武器挂不上）。
        任一不满足 → 直接抛中文错误；调用方此时还没写内存/归档，等于「明确报错、不落盘」。
        """
        wrel = str(weapon_rel or "").strip()
        if not wrel:
            raise KeyError("挂载失败：缺新武器文件路径")
        if wrel != wrel.lower():
            raise KeyError(f"挂载失败：新武器路径必须全小写（{wrel}），否则引擎读不到")
        if not holders:
            raise KeyError("挂载失败：没有生成任何预设节点")
        for pt in holders:
            ws = [w for w in W.all_of(pt, "Weapon") if isinstance(w, dict)]
            if not ws:
                raise KeyError("挂载失败：生成的预设里没有任何 Weapon 节点（会变成空挂载），已中止")
            good = 0
            for w in ws:
                b = (W.gvt(w, "blk") or "").strip()
                em = (W.gvt(w, "emitter") or "").strip()
                if b == wrel and em:
                    good += 1
            if not good:
                raise KeyError(
                    "挂载失败：预设里的 Weapon 缺 emitter 或没指向新武器文件"
                    f"（{unit or '该机'}，新武器 {wrel}）。已中止，未写入任何改动。")
        return True

    # ---------------- 挂载行（wpcost）自检 / 旧数据修复
    def _ammo_node_of_tree(self, tree, depth=0):
        """已加载的武器树 → 真正的弹药节点（bomb/rocket/torpedo）+ 所属树。

        覆盖的武器树形态（容器引用千奇百怪，逐个实测补全）：
          * 顶层 bomb / rocket / torpedo（普通炸弹/导弹/火箭/鱼雷）；
          * bullet[0].rocket（干扰物发射器 countermeasure_*.blk：火箭块嵌在 bullet 子块里）；
          * container：`container:b=true` + `blk` 引用 → 递归解引用（最多 4 层防环）；
          * weaponPresets/*.blk：里面是 Weapon{blk,…} 列表 → 取第一个 blk 再递归。
        解不出返回 (None, tree)。
        """
        if not isinstance(tree, dict):
            return None, tree
        node = W.rocket_of(tree)
        if not isinstance(node, dict):
            node = W.first(tree, "bomb")
        if not isinstance(node, dict):
            node = W.first(tree, "torpedo")
        if isinstance(node, dict):
            return node, tree
        # 干扰物/炮：火箭块嵌在 bullet[0..n].rocket
        for b in W.all_of(tree, "bullet"):
            if isinstance(b, dict):
                rn = W.rocket_of(b)
                if isinstance(rn, dict):
                    return rn, b
        if depth < 4:
            # 容器：按 blk 引用递归
            if bool(W.gv(tree, "container")):
                ref = W.gvt(tree, "blk") or ""
                if ref:
                    nxt = self.aces.resolve(ref)
                    if nxt:
                        try:
                            return self._ammo_node_of_tree(self.aces.load(nxt), depth + 1)
                        except Exception:
                            pass
            # weaponPresets 预设文件：取第一个 Weapon.blk 再递归
            for w in W.all_of(tree, "Weapon"):
                if not isinstance(w, dict):
                    continue
                wb = W.gvt(w, "blk") or ""
                if not wb:
                    continue
                nxt = self.aces.resolve(wb)
                if nxt:
                    try:
                        return self._ammo_node_of_tree(self.aces.load(nxt), depth + 1)
                    except Exception:
                        continue
        return None, tree

    def _mount_ammo_node(self, rel, depth=0):
        """武器文件路径 → 真正的弹药节点（bomb/rocket/torpedo）+ 所属树。

        容器（containers/*.blk，`container:b=true` + `blk` 引用）本身没有 bomb/rocket 块，
        必须按引用递归解出里面的真实弹药；否则 weaponmask/质量/伤害会沿用模板（通常是炸弹）
        的值（实测 LAU-115×AIM-120 被写成 weaponmask=12/2，正确应为 130）。解不出返回 (None, tree)。
        """
        try:
            tree = self.aces.load(rel)
        except Exception:
            return None, None
        return self._ammo_node_of_tree(tree, depth)

    def _weapon_kind_of(self, node):
        """弹药节点 → (weaponmask 类别位, bulletType)。"""
        bt = str(W.gvt(node, "bulletType") or "").lower() if isinstance(node, dict) else ""
        if "aam" in bt:
            return 0x82, bt          # CANNON(0x2) | AAM(0x80)
        if "atgm" in bt:
            return 0x40, bt
        if "guided" in bt and "bomb" in bt:
            return 0x200, bt
        if "bomb" in bt:
            # 制导炸弹 bulletType 常是 he_bomb/…，但 bomb 块带 guidanceType/guidance；
            # 游戏里它的 weaponmask=512（guided bomb），不是普通炸弹 8。
            if isinstance(node, dict) and (
                    W.gvt(node, "guidanceType") or isinstance(W.first(node, "guidance"), dict)):
                return 0x200, bt
            return 0x8, bt
        if "rocket" in bt:
            return 0x20, bt
        return None, bt

    def _mount_row_selftest(self, unit, row_name, row, unit_tree):
        """挂载行的写前自检（防「对局里弹药 0 发 / 列表里空行不可用」）：

        * 行名必须与载具 blk 里的预设名一一对应（游戏按 wpcost 键反查载具预设）；
        * 免费行（value<=0）不得带 maxCount / validIfBought —— 游戏用
          wp_get_weapon_max_count 读 maxCount，对局会按「0/maxCount」判弹药不足并拒绝出击
          （respawn.nut → msgbox/zero_ammo_warning）。原版 13353 条免费整机预设行都不带。
        """
        name = str(row_name or "")
        if not isinstance(row, dict):
            raise KeyError(f"挂载失败：wpcost 行 {name} 没建成，已中止")
        metas = set()
        wps = W.first(unit_tree, "weapon_presets")
        for p in W.all_of(wps, "preset"):
            if isinstance(p, dict):
                metas.add(str(W.gvt(p, "name") or ""))
        for slot in W.all_of(W.first(unit_tree, "WeaponSlots"), "WeaponSlot"):
            if not isinstance(slot, dict):
                continue
            for pr in W.all_of(slot, "WeaponPreset"):
                if isinstance(pr, dict):
                    metas.add(str(W.gvt(pr, "name") or ""))
        if name not in metas:
            raise KeyError(
                f"挂载失败：wpcost 行 {name} 在载具 {unit} 的预设里找不到同名条目"
                "（游戏里会是一行没有武器的空挂载），已中止")
        if (W.num_plain(W.gv(row, "value")) or 0) <= 0:
            for bad in ("maxCount", "validIfBought"):
                if W.gv(row, bad) is not None:
                    raise KeyError(
                        f"挂载失败：免费挂载行 {name} 不能带 {bad}"
                        "（对局会按弹药 0 发判定、拒绝出击），已中止")
        return True

    def _is_new_member(self, pkg, rel):
        """rel 是不是 put_new 登记的新成员（只有新成员能 remove_new，删原厂成员会坏归档）。"""
        rel = str(rel or "").replace("\\", "/").lstrip("/")
        key = "_orig_paths_" + getattr(pkg, "key", "pkg")
        if not hasattr(self, key):
            try:
                setattr(self, key, {str(i.path).replace("\\", "/") for i in pkg.arch.info_map.values()})
            except Exception:
                setattr(self, key, set())
        return rel not in getattr(self, key)

    def _repair_legacy_mounts(self):
        """开机修复旧版工具写坏的挂载行（幂等，改的是内存，用户安装后落盘）：

        1) 免费整机预设行里多余的 maxCount/validIfBought 去掉（否则对局拒绝出击）；
        2) 删掉工具命名风格（_user/_fix/_v2 结尾）但载具里已无同名预设的「孤儿行」。
        """
        try:
            wc = self.char.load(W.WPC)
        except Exception:
            return 0
        bad_shape = orphan = 0
        for unit in list(wc.keys()):
            u = W.first(wc, unit)
            ws2 = W.first(u, "weapons") if isinstance(u, dict) else None
            if not isinstance(ws2, dict):
                continue
            # 1) 坏形态：免费行带 maxCount+validIfBought（全库只有工具造的那几条）
            for k in list(ws2.keys()):
                e = W.first(ws2, k)
                if not isinstance(e, dict) or bool(W.gv(e, "isWeaponForCustomSlot")):
                    continue
                if W.gv(e, "maxCount") is None or W.gv(e, "validIfBought") is None:
                    continue
                if (W.num_plain(W.gv(e, "value")) or 0) > 0:
                    continue
                if (W.gvt(e, "reqModification") or "").strip():
                    continue
                for bad in ("maxCount", "validIfBought"):
                    try:
                        e.pop(Name.of(bad), None)
                    except Exception:
                        pass
                bad_shape += 1
            # 2) 孤儿行：wpcost 有键但载具里没有同名预设（只清工具命名风格的，原厂行不动）
            # 先按名字筛候选，没候选的载具不加载机体 blk（否则开机要解 1600+ 份 blk，太慢）
            cand = [str(k) for k in ws2.keys()
                    if re.search(r"(_user\d*|_fix|_v2)$", str(k), re.I)
                    and isinstance(W.first(ws2, k), dict)
                    and not bool(W.gv(W.first(ws2, k), "isWeaponForCustomSlot"))]
            if not cand:
                continue
            try:
                _kind, rel = self.unit_rel(str(unit))
            except Exception:
                rel = None
            if not rel:
                continue
            try:
                tree = self.aces.load(rel)
            except Exception:
                continue
            names = set()
            for p in W.all_of(W.first(tree, "weapon_presets"), "preset"):
                if isinstance(p, dict):
                    names.add(str(W.gvt(p, "name") or ""))
            for slot in W.all_of(W.first(tree, "WeaponSlots"), "WeaponSlot"):
                if not isinstance(slot, dict):
                    continue
                for pr in W.all_of(slot, "WeaponPreset"):
                    if isinstance(pr, dict):
                        names.add(str(W.gvt(pr, "name") or ""))
            cp = W.first(ws2, "custom_presets")
            if isinstance(cp, dict):
                for slot in W.all_of(cp, "slot"):
                    if isinstance(slot, dict):
                        for k2 in slot.keys():
                            if str(k2) != "index":
                                names.add(str(k2))
            for k in list(ws2.keys()):
                e = W.first(ws2, k)
                if not isinstance(e, dict) or bool(W.gv(e, "isWeaponForCustomSlot")):
                    continue
                name = str(k)
                if name in names or name == "custom_presets":
                    continue
                if not re.search(r"(_user\d*|_fix|_v2)$", name, re.I):
                    continue
                ws2.pop(Name.of(name), None)
                orphan += 1
        if bad_shape or orphan:
            self.char.put(W.WPC, wc)
            try:
                note(f"修复旧版挂载行：坏形态 {bad_shape} 条 / 孤儿行 {orphan} 条"
                     "（点「安装」后落盘；修好后对局可直接出击）")
            except Exception:
                pass
        return bad_shape + orphan

    # ---------------- 写：一批改动
    def _snapshot_units_before_edit(self, changes):
        """**编辑前先记原数据**（task-10）：对本次要改的载具，若还没有原版快照，
        就用"它此刻的归档字节"存一份到 `<GAME>/work/original-baseline/<ver>/<unit>.blk`。

        时机很关键：必须在 `_apply_one` 之前读归档（之后内存树已被改，但归档仍是编辑前状态）。
        只写一次、写后只读，永不参与装机双写 → 之后「还原」优先读它，不依赖会被污染的
        client-base、也不依赖旧版本的 aces-original。

        只对**载具级**改动做（弹链/武器等改的是共享炮文件，不按载具存快照）。
        返回 [{"unit","created","path","sha256"}] 供 /api/save 回显。
        """
        out = []
        units = []
        # 「还原」不是编辑：不能因为 restore_vehicle 带了 unit 就把它**当前（可能是被污染的）**状态
        # 当成"原版"存下来 —— 否则一次误操作就把坏值固化成"原版基线"。同理，纯查询/安装类 kind 也跳过。
        SKIP_KINDS = {"restore_vehicle", "device_restore", "revert_weapon", "revert_ammo_count"}
        for ch in changes or []:
            if str(ch.get("kind") or "") in SKIP_KINDS:
                continue
            u = str(ch.get("unit") or "").strip()
            if u and u not in units:
                units.append(u)
        for u in units:
            try:
                if W.baseline_has(u):
                    continue
                _kind, rel = self.unit_rel(u)
                if not rel:
                    continue
                with self.aces.lock:
                    raw = self.aces.raw(rel)
                r = W.baseline_save(u, raw)
                if r.get("ok"):
                    out.append({"unit": u, "created": bool(r.get("created")),
                                "path": r.get("path"), "sha256": r.get("sha256")})
            except Exception as e:
                note("原版快照失败（%s）：%r" % (u, e))
        return out

    def apply(self, payload):
        results = []
        warns_all = []                  # P1-8：字段级区间提醒（不拒绝写入，前端标黄/提示）
        fields_all = []
        # task-10：先把"原数据"存好（只写一次），再动内存树
        snap = self._snapshot_units_before_edit(payload.get("changes") or [])
        with self._pending_lock:        # 与「待改动明细」互斥：明细不会读到改到一半的树
            for ch in payload.get("changes") or []:
                k = ch.get("kind")
                try:
                    warns, warn_fields = _validate_change(ch)   # 越界只收 warn（不拒绝）
                    r = self._apply_one(k, ch)
                    row = {"kind": k, "ok": True, **(r or {})}
                    if warns:
                        row["warnings"] = warns
                        row["warnFields"] = warn_fields
                        warns_all.extend(warns)
                        fields_all.extend(warn_fields)
                    results.append(row)
                except Exception as e:
                    results.append({"kind": k, "ok": False, "error": str(e)})
            self._pending_cache.clear()     # 内存树变了 → 待改动明细缓存全部作废（下次打开面板重算）
        self._mod_mounts = None         # 挂载/删挂载会改 wpcost → 自制武器「已挂载」状态作废
        if self.aces.edited:
            self._ammo_cat = None   # aces 有改动 → 弹药管理视图缓存作废（当量等已变）
            self._slope_eff = None  # aces 有改动 → 斜穿表缓存作废（虽然一般不会改它）
            self._ammo_lib = None   # 同样作废弹药库（新增/自制武器要立刻出现在「+弹药」里）
            # 磁盘缓存也要删：归档指纹没变（改动还在内存），不删就会读回旧结果
            _cache_drop("ammo_library", "ammo_catalog")
            MESH.clear()            # 3D 网格几何缓存 + 响应字节缓存作废（装甲/模型已变）
        # P0：工具注入的改装件（电子模块/设备块/新建件）必须同步到后端两套账本，
        # 否则游戏里"能看到但灰的装不上"（激光测距/夜视仪/测试装甲都中过这个坑）。
        _mod_units = sorted({str(ch.get("unit") or "") for ch in (payload.get("changes") or [])
                             if str(ch.get("unit") or "")})
        if _mod_units:
            try:
                _ms = self._sync_tool_modifications(_mod_units)
                self._last_mod_sync = _ms
            except Exception as _e:
                self._last_mod_sync = {"error": repr(_e)}
        out = {"ok": all(r["ok"] for r in results), "results": results,
               "dirty": {p.key: p.dirty() for p in self.packages if p.edited}}
        if getattr(self, "_last_mod_sync", None):
            out["modSync"] = self._last_mod_sync
        if snap:
            out["baselineSnapshots"] = snap   # task-10：本次编辑前新存的原版快照（供前端/日志留痕）
        if warns_all:
            out["warnings"] = warns_all      # P1-8：整批提示（前端 toast + 标黄）
            out["warnFields"] = sorted(set(fields_all))
        return out


    # P1-1：kind → 方法名 注册表（按原 _apply_one 里的顺序登记；未知 kind 仍报同一个错）
    _KIND_METHODS = {
        "br": "_kind_br",
        "armor": "_kind_armor",
        "armor_group": "_kind_armor_group",
        "smoke_grenade": "_kind_smoke_grenade",
        "smoke_cannon": "_kind_smoke_cannon",
        "weapon_pitch": "_kind_weapon_pitch",
        "smoke_engine": "_kind_smoke_engine",
        "era_batch": "_kind_era_batch",
        "air_engine": "_kind_air_engine",
        "ballistic_flag": "_kind_ballistic_flag",
        "air_autotune": "_kind_air_autotune",
        "air_tw": "_kind_air_tw",
        "engine": "_kind_engine",
        "bulk_power": "_kind_bulk_power",
        "turret": "_kind_turret",
        "vehicle_bullets": "_kind_vehicle_bullets",
        "optics": "_kind_optics",
        "transmission": "_kind_transmission",
        "air_part": "_kind_air_part",
        "air_simple": "_kind_air_simple",
        "air_material": "_kind_air_material",
        "armorclass_mix": "_kind_armorclass_mix",
        "air_aero": "_kind_air_aero",
        "air_fuel": "_kind_air_fuel",
        "bullet": "_kind_bullet",
        "unset_leaf": "_kind_unset_leaf",
        "dart_pen": "_kind_dart_pen",
        "bullet_mult": "_kind_bullet_mult",
        "belt_mag": "_kind_belt_mag",
        "custom_weapon": "_kind_custom_weapon",
        "preset_group_link": "_kind_preset_group_link",
        "custom_weapon_remove": "_kind_custom_weapon_remove",
        "new_belt": "_kind_new_belt",
        "gun_dispersion": "_kind_gun_dispersion",
        "belt_remove": "_kind_belt_remove",
        "weapon_mag": "_kind_weapon_mag",
        "ammo_count": "_kind_ammo_count",
        "revert_ammo_count": "_kind_revert_ammo_count",
        "sum_weapons": "_kind_sum_weapons",
        "payload": "_kind_payload",
        "new_bullet": "_kind_new_bullet",
        "rocket": "_kind_rocket",
        "bomb": "_kind_bomb",
        "seeker": "_kind_seeker",
        "seeker_detail": "_kind_seeker_detail",
        "guidance_convert": "_kind_guidance_convert",
        "revert_weapon": "_kind_revert_weapon",
        "container_dragcx": "_kind_container_dragcx",
        "ref_weapon_dragcx": "_kind_ref_weapon_dragcx",
        "countermeasure": "_kind_countermeasure",
        "vehicle_economy": "_kind_vehicle_economy",
        "tech_tree_add": "_kind_tech_tree_add",
        "tech_tree_remove": "_kind_tech_tree_remove",
        "cross_nation_fix_tree": "_kind_cross_nation_fix_tree",
        "change_country": "_kind_change_country",
        "change_country_restore": "_kind_change_country_restore",
        "cross_nation_copy": "_kind_cross_nation_copy",
        "cross_nation_remove": "_kind_cross_nation_remove",
        "hardpoint_add_ammo": "_kind_hardpoint_add_ammo",
        "hardpoint_remove_ammo": "_kind_hardpoint_remove_ammo",
        "hardpoint_replace": "_kind_hardpoint_replace",
        "rack_set_ammo": "_kind_rack_set_ammo",
        "nest_rack": "_kind_nest_rack",
        "era_armor_decor": "_kind_era_armor_decor",
        "preset_group_new": "_kind_preset_group_new",
        "preset_group_remove": "_kind_preset_group_remove",
        "preset_group_set_ammo": "_kind_preset_group_set_ammo",
        "hardpoint_set_emitter": "_kind_hardpoint_set_emitter",
        "bullet_add": "_kind_bullet_add",
        "bullet_remove": "_kind_bullet_remove",
        "ammo_variant_add": "_kind_ammo_variant_add",
        "ammo_variant_remove": "_kind_ammo_variant_remove",
        "explosive_type": "_kind_explosive_type",
        "overheat": "_kind_overheat",
        "weapon_reload": "_kind_weapon_reload",
        "ammo_unlock": "_kind_ammo_unlock",
        "electronics": "_kind_electronics",
        "aps": "_kind_aps",
        "devices": "_kind_devices",
        "device_restore": "_kind_device_restore",
        "avionics": "_kind_avionics",
        "cm_kit": "_kind_cm_kit",
        "radar_field": "_kind_radar_field",
        "radar_simple": "_kind_radar_simple",
        "restore_vehicle": "_kind_restore_vehicle",
        "crew_repair": "_kind_crew_repair",
        "loadout_limit": "_kind_loadout_limit",
        "stowage_ammo": "_kind_stowage_ammo",
        "sensors_restore": "_kind_sensors_restore",
    }
    # ---------------------------------------------------------------- 字段联动组（第二批）
    # 用途：/api/save 成功后把「本次动到哪些联动组」返回给前端（touched），
    # 前端 afterSave() 据此重取/重渲染对应面板，避免"改了 A，B 处显示还是旧值"。
    # 组内 fields 是给人看的字段名；stores 说明同一数据分布在哪些存储，
    # 供第二批 C 步（双存储语义提示）与后续"同步写"使用。
    FIELD_LINKS = {
        "ammo": {"cn": "弹药/携弹量",
                 "fields": ["bullets", "ammoCount", "maxCount", "bulletCount", "belts", "bulletType"],
                 "stores": ["unit blk commonWeapons/Weapon/bullets（游戏内实际携弹）",
                            "weapon blk bullet（弹种参数）",
                            "char wpcost modifications/*/ammoCount|maxCount（补给口径）"]},
        "cm": {"cn": "干扰弹/反制",
               "fields": ["bullets", "bulletsCluster", "shotFreq", "mass", "dragCx", "reloadTime"],
               "stores": ["gamedata/counterMeasures/<kit>.blk（全局共享）",
                          "unit blk WeaponSlots/WeaponPreset/bullets（挂载配额，只读）"]},
        "armor": {"cn": "装甲/结构件",
                  "fields": ["armorThickness", "armorQuality", "armorEffectiveThicknessMax",
                             "hp", "armorClass", "genericDamageMult", "fireProtectionHp"],
                  "stores": ["unit blk DamageParts（装甲页）", "3D 侧栏同字段", "有效抗穿显示"]},
        "radar": {"cn": "雷达",
                  "fields": ["range", "rangeMax", "period", "azimuthLimits", "elevationLimits",
                             "weaponTargetsMax", "scopeRangeSets", "power", "rcs"],
                  "stores": ["gamedata/sensors/<radar>.blk（全局共享）", "航电雷达面板/简易模式"]},
        "aero": {"cn": "气动",
                 "fields": ["Cl0", "CdMin", "Oswalds", "alphaCrit", "Areas", "Focus",
                            "EffectiveSpeed", "Angles"],
                 "stores": ["flightmodels/<unit>.blk", "气动详细页/简易滑块"]},
        "power": {"cn": "动力",
                  "fields": ["Thrust", "ThrustMax", "ThrustMax0", "Power", "Mass", "MaxRPM"],
                  "stores": ["unit blk commonWeapons(推力) + VehiclePhys(质量)",
                             "flightmodels fm EngineTypeN/Main", "动力页/推重比卡"]},
        "firecontrol": {"cn": "火控/炮塔",
                        "fields": ["speedYaw", "speedPitch", "limits", "limitsTable",
                                   "recoilOffset", "recoilTimes", "ballistic_flag"],
                        "stores": ["unit blk commonWeapons/Weapon",
                                   "modifications/*/effects（改装件覆写，已同步）"]},
        "optics": {"cn": "炮镜/热成像",
                   "fields": ["zoomOutFov", "zoomInFov", "resolution", "noiseFactor", "lightMult"],
                   "stores": ["unit blk cockpit/commanderView", "nightVision/*（effects 覆写已同步）"]},
        "economy": {"cn": "经济/BR",
                    "fields": ["battleRating", "economicRank", "silver", "research", "reqExp"],
                    "stores": ["data/unit-catalog.json", "char wpcost economicRank/reqExp"]},
        "devices": {"cn": "电子设备块",
                    "fields": ["sensors", "rangefinderMounted", "isLaser", "nightVision",
                               "sensors/sensor/blk"],
                    "stores": ["unit blk modifications/*/effects（设备块）",
                               "gamedata/sensors/<radar>.blk（全局共享）"]},
    }
    # kind → 联动组：哪些 change kind 会影响哪个组
    CHANGE_GROUPS = {
        "vehicle_bullets": ("ammo",), "ammo_count": ("ammo",), "revert_ammo_count": ("ammo",),
        "belt_mag": ("ammo",), "weapon_mag": ("ammo",), "sum_weapons": ("ammo",),
        "bullet": ("ammo",), "bullet_add": ("ammo",), "bullet_remove": ("ammo",),
        "new_bullet": ("ammo",), "new_belt": ("ammo",), "belt_remove": ("ammo",),
        "ammo_variant_add": ("ammo",), "ammo_variant_remove": ("ammo",), "ammo_unlock": ("ammo",),
        "custom_weapon": ("ammo",), "custom_weapon_remove": ("ammo",),
        "preset_group_set_ammo": ("ammo",), "stowage_ammo": ("ammo",), "hardpoint_add_ammo": ("ammo",),
        "hardpoint_remove_ammo": ("ammo",), "hardpoint_replace": ("ammo",),
        "rack_set_ammo": ("ammo",), "nest_rack": ("ammo",), "payload": ("ammo",),
        "rocket": ("ammo",), "bomb": ("ammo",), "seeker": ("ammo",),
        "countermeasure": ("cm",), "cm_kit": ("cm",),
        "armor": ("armor",), "armor_group": ("armor",), "armorclass_mix": ("armor",),
        "era_batch": ("armor",), "era_armor_decor": ("armor",), "air_part": ("armor",),
        "aps": ("armor",), "devices": ("armor",),
        "radar_field": ("radar",), "radar_simple": ("radar",), "avionics": ("radar",),
        "air_simple": ("aero", "power"), "air_aero": ("aero",), "air_autotune": ("aero", "power"),
        "air_engine": ("power",), "air_tw": ("power",), "engine": ("power",),
        "bulk_power": ("power",), "transmission": ("power",),
        # P1-6 联动补漏（audit §4.2）
        "turret": ("firecontrol", "ammo"),
        "weapon_pitch": ("firecontrol",),
        "weapon_reload": ("ammo", "firecontrol"),
        "gun_dispersion": ("ammo", "firecontrol"),
        "ballistic_flag": ("firecontrol",),
        "optics": ("optics",),
        "br": ("economy",), "vehicle_economy": ("economy",),
        "air_fuel": ("aero",), "air_material": ("aero", "armor"),
        "smoke_grenade": ("cm",), "smoke_cannon": ("cm",), "smoke_engine": ("cm",),
        "electronics": ("devices",), "device_restore": ("devices",),
        "loadout_limit": ("ammo",),
        "hardpoint_set_emitter": ("ammo",), "preset_group_new": ("ammo",),
        "preset_group_remove": ("ammo",), "preset_group_link": ("ammo",),
    }

    def touched_groups(self, changes):
        """changes → [{group, label, fields, stores, kinds}]（只列联动组，去重保序）。"""
        out = {}
        for ch in changes or []:
            if not isinstance(ch, dict):
                continue
            kind = str(ch.get("kind") or "")
            for g in self.CHANGE_GROUPS.get(kind, ()):
                meta = self.FIELD_LINKS.get(g) or {"cn": g, "fields": [], "stores": []}
                e = out.get(g)
                if e is None:
                    e = out[g] = {"group": g, "label": meta["cn"],
                                  "fields": list(meta["fields"]),
                                  "stores": list(meta["stores"]), "kinds": []}
                e["kinds"].append(kind)
        for e in out.values():
            e["kinds"] = sorted(set(e["kinds"]))
        return list(out.values())

    def _unit_effective_sensors(self, unit, ut):
        """按 effects 覆写解析「生效的 sensors/sensor/blk」；返回 (树副本, 重指向清单)。"""
        import copy as _copy
        changes = []
        tree = _copy.deepcopy(ut)
        sens = W.first(tree, "sensors")
        if not isinstance(sens, dict):
            return tree, changes
        for sn in W.all_of(sens, "sensor"):
            if not isinstance(sn, dict):
                continue
            b = str(W.gvt(sn, "blk") or "")
            if not b:
                continue
            eff = b
            for o in self.overrides_of(ut, unit, "sensors/sensor{blk=%s}/blk" % b):
                if o["enabled"] and isinstance(o["value"], str):
                    eff = o["value"]
            if eff and eff != b:
                W.set_str(sn, "blk", eff)
                changes.append({"from": b, "to": eff})
        return tree, changes

    def _kind_radar_simple(self, ch):
        """雷达简易模式：5 个倍率 → 传感器 blk 多字段联动。

        ⚠ 雷达 blk 全局共享：改的是 gamedata/sensors/<雷达>.blk，所有装同一雷达的载具一起变。
        payload: {kind:"radar_simple", unit, dryRun?:bool,
                  params:{searchRange,scanPeriod,sector,displayRange,targets}}
        """
        unit = str(ch.get("unit") or "")
        _, ut = self._unit_tree(unit)
        ut, redirected = self._unit_effective_sensors(unit, ut)
        dry = bool(ch.get("dryRun"))
        r = DEV.apply_radar_simple(ut, self.aces, ch.get("params") or {}, dry_run=dry)
        if redirected:
            r["sensorRedirected"] = redirected
        tree = r.pop("tree", None)
        if not dry and tree is not None:
            self.aces.put(r["blk"], tree)
        return {"unit": unit, "dryRun": dry, **r}

    def _kind_radar_field(self, ch):
        """雷达参数：改的是**全局共享**的 gamedata/sensors/<雷达>.blk（不是载具 blk）。

        雷达真正生效的参数（搜索距离/功率/频段/扫描周期/距离档/测距范围…）都在引用的
        sensor blk 里；载具 blk 只有一条 `sensors` 引用。所以这里改 sensor 成员，
        所有用同一雷达的载具一起变（界面已提示）。
        """
        field = str(ch.get("field") or "")
        if not field:
            raise KeyError("缺少 field（雷达参数 id）")
        _, t = self._unit_tree(ch["unit"])
        t, redirected = self._unit_effective_sensors(str(ch.get("unit") or ""), t)
        r = DEV.set_radar_field(t, self.aces, field, ch.get("value"))
        if redirected:
            r["sensorRedirected"] = redirected
        rel_s = r["blk"]
        self.aces.put(rel_s, self.aces.load(rel_s))
        return r

    def _apply_one(self, kind, ch):
        """按 kind 分发到对应 _kind_<x> 方法（P1-1 拆分；每条分支的代码原样搬过去，语义零变化）。"""
        name = self._KIND_METHODS.get(kind)
        if name is None:
            raise KeyError(f"未知改动类型 {kind}")
        return getattr(self, name)(ch)

    def _kind_br(self, ch):
        """分房权重：**两份数据**都要写，否则会出现「右上角分房是新值、载具卡片还是旧值」。

        1) data/unit-catalog.json —— 分房匹配 / 收益 / 研发（明文 JSON，走 _write_catalog_br）
        2) char.vromfs.bin → config/wpcost.blk 的 economicRank* —— **载具卡片 / 科技树显示**
           按 _write_catalog_br 实际写入的 BR 反算（BR = round(economicRank / 3 + 1, 1)）。
           找不到该载具 / 没有对应模式字段时只回 note（catalog 已经写了），不判失败。

        ch["bym"] = {模式: {子模式: 值}} 是 battleRatingsByMode 的**独立**字段
        （陆历 army.realistic / 陆战全真 army.simulator / 海战 fleet.*），
        只写传进来的项，不会和顶层 battleRatings 联动。
        """
        r = _write_catalog_br(ch["unit"], {
            "rank": ch.get("rank"),
            "battleRating": ch.get("battleRating"),
            "arcade": ch.get("arcade"),
            "realistic": ch.get("realistic"),
            "simulator": ch.get("simulator"),
            "bym": ch.get("bym") or {},
        })
        upd = (r or {}).get("brUpdates") or {}
        if upd:
            # wpcost 只在内存里改（char.edited），装机时随 char.vromfs.bin 一起落盘
            key_hint = None
            try:
                key_hint = self.wpcost_key(ch["unit"])
            except Exception:
                key_hint = None
            try:
                r["wpcost"] = _write_wpcost_br(self.char, ch["unit"], upd, key_hint=key_hint)
            except Exception as e:
                r["wpcost"] = {"ok": False,
                               "note": "写 wpcost 失败，只写了 catalog（卡片显示未同步）：%s" % e}
            # note 提到行级 notes：前端 flushPendingEdits 会把它 toast 出来，别让用户以为卡面也一起改了
            wp_note = (r.get("wpcost") or {}).get("note")
            if wp_note:
                r.setdefault("notes", []).append(wp_note)
        return r

    def _kind_armor(self, ch):
        rel, t = self._unit_tree(ch["unit"])
        dmg = W.first(t, "DamageParts")
        n = 0
        for it in ch.get("items") or []:
            # P1-3：容器里的部件名带前缀（submodule/ex_armor_01_dm），按 "/" 逐级定位
            p = W.damage_part_node(dmg, it["group"], it["name"])
            for f, key in (("thickness", "armorThickness"), ("quality", "armorQuality"),
                           ("max", "armorEffectiveThicknessMax"), ("hp", "hp"),
                           ("ke", "genericArmorQuality"), ("ce", "cumulativeArmorQuality"),
                           ("keEra", "kineticProtectionEquivalent"), ("ceEra", "cumulativeProtectionEquivalent")):
                if it.get(f) not in (None, ""):
                    W.set_float(p, key, float(it[f]))
            if it.get("class"):
                W.set_str(p, "armorClass", it["class"])
            n += 1
        self.aces.put(rel, t)
        return {"wrote": n, "blk": rel}

    def _kind_armor_group(self, ch):
        rel, t = self._unit_tree(ch["unit"])
        dmg = W.first(t, "DamageParts")
        g = W.first(dmg, ch["group"])
        if not isinstance(g, dict):
            raise KeyError(f"分组不存在 {ch['group']}")
        for f, key in (("thickness", "armorThickness"), ("quality", "armorQuality"),
                       ("max", "armorEffectiveThicknessMax"), ("hp", "hp"),
                       ("ke", "genericArmorQuality"), ("ce", "cumulativeArmorQuality"),
                       ("keEra", "kineticProtectionEquivalent"), ("ceEra", "cumulativeProtectionEquivalent")):
            if ch.get(f) not in (None, ""):
                W.set_float(g, key, float(ch[f]))
        if ch.get("class"):
            W.set_str(g, "armorClass", ch["class"])
        self.aces.put(rel, t)
        return {"blk": rel}

    def _kind_smoke_grenade(self, ch):
        """抛射烟雾弹：数量/齐射（车载 Weapon），范围/时长/激活延迟（发射器 blk，clone 成 _user）。

        找 Weapon 的顺序与 _smoke_info 一致：改装件 effects 优先，其次车载 commonWeapons
        （P1-2：M1A2 SEP 家族等 21 台车的发射器直接挂在 commonWeapons，没有改装件块）。
        """
        rel, t = self._unit_tree(ch["unit"])
        mods = W.first(t, "modifications")
        sm = W.first(mods, "tank_smoke_screen_system_mod") if isinstance(mods, dict) else None
        weapon = None
        if isinstance(sm, dict):
            eff = W.first(sm, "effects")
            cw = W.first(eff, "commonWeapons") if isinstance(eff, dict) else None
            for wn in W.all_of(cw, "Weapon") if isinstance(cw, dict) else []:
                if isinstance(wn, dict) and (W.gvt(wn, "triggerGroup") or "").lower() == "smoke":
                    weapon = wn
                    break
        if weapon is None:
            cw_all = W.first(t, "commonWeapons")
            for wn in (W.all_of(cw_all, "Weapon") if isinstance(cw_all, dict) else []):
                if not isinstance(wn, dict):
                    continue
                launcher_blk = (W.gvt(wn, "blk") or "").lower()
                if (W.gvt(wn, "triggerGroup") or "").lower() == "smoke" or \
                        ("smoke" in launcher_blk
                         and ("launcher" in launcher_blk or "mortar" in launcher_blk)):
                    weapon = wn
                    break
        if weapon is None:
            raise KeyError("该车没有抛射烟雾弹"
                           "（tank_smoke_screen_system_mod 与 commonWeapons 里都没有烟雾发射器）")
        wrote = []
        for f in ("count", "salvo", "salvoDelay"):
            key = "bullets" if f == "count" else f
            if ch.get(f) not in (None, ""):
                W.set_int(weapon, key, int(float(ch[f])))
                wrote.append(f)
        if any(ch.get(f) not in (None, "") for f in ("smokeShellRad", "smokeTime", "smokeActivateTime")):
            cur_blk = W.gvt(weapon, "blk") or ""
            new_rel = self._clone_weapon_blk(cur_blk)
            W.set_str(weapon, "blk", new_rel)
            lt = self.aces.load(new_rel)
            rk = W.first(lt, "rocket")
            if not isinstance(rk, dict):
                raise KeyError("发射器没有 rocket 块")
            for f, key in (("smokeShellRad", "smokeShellRad"), ("smokeTime", "smokeTime"),
                           ("smokeActivateTime", "smokeActivateTime")):
                if ch.get(f) not in (None, ""):
                    W.set_float(rk, key, float(ch[f]))
                    wrote.append(f)
            self.aces.put(new_rel, lt)
        self.aces.put(rel, t)
        return {"wrote": wrote, "blk": rel}

    def _kind_smoke_cannon(self, ch):
        """炮射烟雾弹：主炮 blk clone 成 _user 后改 [改装名].bullet 的范围/时长/数量。"""
        rel, t = self._unit_tree(ch["unit"])
        wpn = W.first(W.first(t, "commonWeapons"), "Weapon")
        if not isinstance(wpn, dict):
            raise KeyError("没有主炮")
        cur_blk = W.gvt(wpn, "blk") or ""
        new_rel = self._clone_weapon_blk(cur_blk)
        W.set_str(wpn, "blk", new_rel)
        ct = self.aces.load(new_rel)
        mod_name = ch.get("modName") or ""
        section = W.first(ct, mod_name)
        if not isinstance(section, dict):
            raise KeyError(f"主炮里没有 {mod_name} 弹种 section")
        b = W.first(section, "bullet")
        if not isinstance(b, dict):
            raise KeyError(f"{mod_name} 没有 bullet 块")
        wrote = []
        for f, key in (("smokeShellRad", "smokeShellRad"), ("smokeTime", "smokeTime"),
                       ("smokeActivateTime", "smokeActivateTime"), ("bulletCount", "bulletCount")):
            if ch.get(f) not in (None, ""):
                (W.set_int if key == "bulletCount" else W.set_float)(b, key, float(ch[f]))
                wrote.append(f)
        self.aces.put(new_rel, ct)
        self.aces.put(rel, t)
        return {"wrote": wrote, "blk": rel, "cannonBlk": new_rel}

    _AUX_WEAPON_RE = r"(machinegun|dummy|smoke|_mg\b|mg_)"

    def _kind_weapon_pitch(self, ch):
        """火炮射界：commonWeapons/Weapon 的 limits.pitch / limits.yaw / limitsTable（随炮塔 yaw 分段）。

        主炮选择（旧实现只取 `W.first(Weapon)` —— 有些车第 0 个是 dummy/机枪，改了没效果）：
          * 传 `index` → 只改该序号；
          * 传 `blk`   → 只改 blk 相同的（可能多门同型炮）；
          * 传 `all:true` → 改所有 Weapon；
          * 默认 → 改**所有非机枪/非占位炮**（dummy/machinegun/smoke），没有则退回第 0 个。
        """
        rel, t = self._unit_tree(ch["unit"])
        cw = W.first(t, "commonWeapons")
        if not isinstance(cw, dict):
            raise KeyError("没有 commonWeapons（不是坦克/舰船？）")
        wpns = [x for x in W.all_of(cw, "Weapon") if isinstance(x, dict)]
        if not wpns:
            raise KeyError("没有主炮")
        want_idx = ch.get("index")
        want_blk = str(ch.get("blk") or "").replace("\\", "/").lower()
        if want_idx not in (None, ""):
            try:
                _i = int(want_idx)
            except Exception:
                raise KeyError("index 不是整数")
            if _i < 0 or _i >= len(wpns):
                raise KeyError("index 越界（共 %d 门）" % len(wpns))
            targets = [_i]
        elif want_blk:
            targets = [i for i, x in enumerate(wpns)
                       if str(W.gvt(x, "blk") or "").replace("\\", "/").lower() == want_blk]
            if not targets:
                raise KeyError("该载具没有 blk = %s 的炮" % ch.get("blk"))
        elif ch.get("all") is True:
            targets = list(range(len(wpns)))
        else:
            targets = [i for i, x in enumerate(wpns)
                       if not __import__("re").search(self._AUX_WEAPON_RE,
                                                      str(W.gvt(x, "blk") or "").lower())]
            if not targets:
                targets = [0]
        pitch = ch.get("pitch")
        pmin = pmax = None
        if isinstance(pitch, (list, tuple)) and len(pitch) >= 2:
            pmin, pmax = pitch[0], pitch[1]
        elif isinstance(pitch, dict):
            pmin, pmax = pitch.get("min"), pitch.get("max")
        if pmin in (None, "") and pmax in (None, ""):
            raise KeyError("俯仰角上下限至少填一个")
        yaw = ch.get("yaw")
        ymin = ymax = None
        if isinstance(yaw, (list, tuple)) and len(yaw) >= 2:
            ymin, ymax = yaw[0], yaw[1]
        elif isinstance(yaw, dict):
            ymin, ymax = yaw.get("min"), yaw.get("max")
        written = []
        _report_pitch = None
        for _i in targets:
            wpn = wpns[_i]
            _cur = (W.weapon_pitch(wpn) or {}).get("pitch")
            _cmin, _cmax = (float(_cur[0]), float(_cur[1])) if isinstance(_cur, (list, tuple)) and len(_cur) >= 2 else (None, None)
            _emin = float(pmin) if pmin not in (None, "") else _cmin
            _emax = float(pmax) if pmax not in (None, "") else _cmax
            if _emin is None or _emax is None:
                raise KeyError("该炮没有原俯仰角（limits.pitch），不能只填单边")
            W.set_weapon_pitch(wpn, _emin, _emax, ch.get("table"),
                               None if ymin in (None, "") else float(ymin),
                               None if ymax in (None, "") else float(ymax))
            # 同步 effects 覆写（smoke 等改装件把 limits/limitsTable 整段复制过）
            _wb = str(W.gvt(wpn, "blk") or "")
            for _f in ("limits", "limitsTable"):
                _node = W.first(wpn, _f)
                if _node is not None:
                    self.write_with_effects(t, "commonWeapons/Weapon{blk=%s}/%s" % (_wb, _f),
                                            _node, must=False)
            written.append({"index": _i, "blk": _wb,
                            "trigger": str(W.gvt(wpn, "trigger") or "")})
            if _report_pitch is None:
                _report_pitch = [_emin, _emax]
        self.aces.put(rel, t)
        return {"blk": rel, "pitch": _report_pitch, "count": len(written),
                "written": written,
                "yaw": None if ymin is None else [float(ymin), float(ymax)]}

    def _kind_smoke_engine(self, ch):
        """引擎烟(ESS)：开关（增删 tank_engine_smoke_screen_system 空 mod）+ 顶层 smokeScreen* 参数。"""
        rel, t = self._unit_tree(ch["unit"])
        mods = W.first(t, "modifications")
        if not isinstance(mods, dict):
            mods = W.DictSection()
            t[Name.of("modifications")] = [mods]
        has = W.first(mods, "tank_engine_smoke_screen_system") is not None
        if ch.get("enable") is True and not has:
            mods[Name.of("tank_engine_smoke_screen_system")] = [W.copy.deepcopy(W.DictSection())]
            has = True
            # 首次启用：若顶层 smokeScreen* 缺失，补一套可用的默认值（对齐 t-72a 的 ESS）
            if W.gv(t, "smokeScreenRad") is None:
                W.set_float(t, "smokeScreenRad", 12.0)
                W.set_float(t, "smokeScreenEffectTime", 7.0)
                W.set_float(t, "smokeScreenActivateTime", 5.0)
                W.set_str(t, "smokeScreenDmPart", "engine_dm")
                W.set_str(t, "smokeScreenFxType", "tank_smokescreen")
                W.set_str(t, "smokeScreenFx", "smokescreen_no_therm_small")
        elif ch.get("enable") is False and has:
            mods.pop(Name.of("tank_engine_smoke_screen_system"), None)
        wrote = []
        for f, key in (("rad", "smokeScreenRad"), ("effectTime", "smokeScreenEffectTime"),
                       ("activateTime", "smokeScreenActivateTime")):
            if ch.get(f) not in (None, ""):
                W.set_float(t, key, float(ch[f]))
                wrote.append(f)
        self.aces.put(rel, t)
        return {"wrote": wrote, "enabled": has, "blk": rel}

    def _kind_era_batch(self, ch):
        """批量调整 ERA 爆反：**只写 `armorThickness`（实际防护来源）**。

        实测（exp7_t）：T-90A 首上 thickness 20→200 ⇒ 抗破 400→~2000、抗穿 300→650；
        而 `kineticProtectionEquivalent`/`cumulativeProtectionEquivalent` 只影响 X-ray 显示，
        用户明确不要显示值 ⇒ **不再写、也不换算 KE/CE**（旧 ke/ce 参数忽略并在返回里标注废弃）。
        参数：{unit, groups[], thickness}（hp/stopChance/shatters 仍保留为可选的高级字段）。
        """
        rel, t = self._unit_tree(ch["unit"])
        dmg = W.first(t, "DamageParts")
        wrote = []
        thickness = {}
        for gname in (ch.get("groups") or []):
            g = W.first(dmg, gname)
            if not isinstance(g, dict):
                continue
            if ch.get("thickness") not in (None, ""):
                try:
                    v = float(ch["thickness"])
                except Exception:
                    raise KeyError("thickness 不是有效数字：%s" % ch.get("thickness"))
                if v < 0:
                    raise KeyError("thickness 不能为负")
                W.set_float(g, "armorThickness", v)
                wrote.append(f"{gname}/armorThickness")
                thickness[gname] = v
            for f, key in (("hp", "hp"), ("stopChance", "stopChanceOnDeadPart")):
                if ch.get(f) not in (None, ""):
                    try:
                        hv = float(ch[f])
                    except Exception:
                        raise KeyError("%s 不是有效数字：%s" % (key, ch[f]))
                    if hv < 0:
                        raise KeyError("%s 不能为负" % key)
                    if W.first(g, key) is not None:
                        W.set_float(g, key, hv)
                        wrote.append(f"{gname}/{key}")
            if ch.get("shatters") is not None and W.first(g, "createSecondaryShatters") is not None:
                W.set_bool(g, "createSecondaryShatters", bool(ch["shatters"]))
                wrote.append(f"{gname}/createSecondaryShatters")
        if not wrote:
            raise KeyError("没有可写的 ERA 组（厚度/hp/停止概率/二次破片 至少填一项）")
        self.aces.put(rel, t)
        out = {"blk": rel, "wrote": wrote, "thickness": thickness,
               "note": "实际防护由 armorThickness（厚度）决定；KE/CE 显示值已废弃，不再写入。"}
        if ch.get("ke") not in (None, "") or ch.get("ce") not in (None, ""):
            out["deprecated"] = ["ke", "ce"]
            out["deprecatedNote"] = ("KE/CE（kineticProtectionEquivalent/cumulativeProtectionEquivalent）"
                                     "只影响 X-ray 显示、不影响实际防护，已忽略。")
        return out

    def _unwrap_blk(n):
        """把 blk 的「列表包一个 dict」解成 dict（如 EngineType0: [ {Main: [...] } ]）。

        blk 里每个节点的值都是列表：`{'EngineType0': [ {...} ]}`。W.first() 只解一层，
        遇到嵌套/多层包装（或调用方直接拿到列表）时 isinstance(x, dict) 会判 False，
        整段写入被跳过 —— 统一用这个解包，不是 dict 一律返回 None 让调用方 continue。
        """
        while isinstance(n, (list, tuple)) and len(n) == 1:
            n = n[0]
        return n if isinstance(n, dict) else None

    @staticmethod
    def _blk_leaf_num(v):
        """取 blk 标量叶子的数值：兼容「值统一是 [Float]」的列表包装。

        已经是 dict / 多层列表 / p2 向量 / 字符串时返回 None（交给调用方继续递归），
        只有能确定是单个数值叶子才返回数字。
        """
        if isinstance(v, (list, tuple)):
            if len(v) != 1:
                return None
            v = v[0]
        if isinstance(v, (dict, list, tuple)):
            return None
        x = W.num_plain(v)
        if isinstance(x, bool) or not isinstance(x, (int, float)):
            return None
        return x

    def _kind_air_engine(self, ch):
        """飞机发动机/质量：改 flightmodels/fm/<unit>.blk 的 EngineN/Main 与 Mass 块。
        （坦克的 VehiclePhys/engine 只对坦克有效，飞机没有那个块。）"""
        fm_rel, fm_tried = self.air_fm_rel(ch["unit"])
        if not fm_rel:
            raise KeyError(f"找不到该机的气动模型（{ch['unit']}）：试过 "
                           + "、".join(fm_tried))
        fm = self.aces.load(fm_rel)
        wrote = []
        for e in (ch.get("engines") or []):
            nm = str(e.get("name") or "")
            src = str(e.get("srcName") or nm)   # 类型式（me_264）写回 EngineType0 而非空实例 Engine0
            node = self._unwrap_blk(W.first(fm, src))
            m = self._unwrap_blk(W.first(node, "Main")) if node is not None else None
            if m is None:
                continue
            for f, key in (("power", "Power"), ("rpmNom", "RPMNom"),
                           ("rpmMax", "RPMMax"), ("rpmMaxAllowed", "RPMMaxAllowed"),
                           ("fuelFull", "FuelConsumptionOnFullThr")):
                if e.get(f) not in (None, ""):
                    _v = float(e[f])
                    # 防呆：功率/转速写 0 或离谱值会让游戏把马力算成负数（-313235 这种）
                    if key in ("Power", "RPMNom", "RPMMax", "RPMMaxAllowed") and _v <= 0:
                        raise KeyError(f"{nm}/{key} 必须是正数（当前 {e[f]}）")
                    if key == "Power" and _v > 20000:
                        raise KeyError(f"{nm}/Power={e[f]} 过大（正常螺旋桨机 300~3000）")
                    W.set_float(m, key, _v)
                    wrote.append(f"{src}/{key}")
            _tm = e.get("tableThrustMult")
            if _tm not in (None, ""):
                # 真正生效的推力在 EngineTypeN/Main/ThrustMax 的「高度 x 速度」网格上：
                # 把网格里所有数值叶子（排除 Altitude_*/Velocity_* 轴）整体乘一个系数。
                try:
                    _k = float(_tm)
                    _tmnode = self._unwrap_blk(W.first(m, "ThrustMax"))
                    if _tmnode is not None:
                        _cnt = [0]

                        def _scale_grid(n):
                            """把网格里所有数值叶子乘系数（z 轴 Altitude_*/Velocity_* 不动）。

                            关键：blk 的叶子值是 [Float]（列表包标量），必须先解包判「是不是
                            单个数值」，不能见 list 就当子节点递归 —— 否则永远写不到值。
                            """
                            if isinstance(n, dict):
                                for kk in list(n.keys()):
                                    ks = str(getattr(kk, "value", kk))
                                    if ks.startswith("Altitude_") or ks.startswith("Velocity_"):
                                        continue
                                    cur = self._blk_leaf_num(n[kk])
                                    if cur is None:
                                        _scale_grid(n[kk])
                                    else:
                                        # 用原 key 对象写回，保持 [Float] 的列表形状
                                        n[kk] = [W.Float(float(cur) * _k)]
                                        _cnt[0] += 1
                            elif isinstance(n, (list, tuple)):
                                for v in n:
                                    _scale_grid(v)

                        _scale_grid(_tmnode)
                        if _cnt[0]:
                            wrote.append("%s/Main/ThrustMax 网格 x%s (%d 点)" % (src, _k, _cnt[0]))
                except Exception:
                    pass
            _mult = e.get("nozzleThrustMult")
            if _mult not in (None, ""):
                # 喷气机（EF-2000 这类）推力上限在 EngineN/Nozzle0/ThrustMax，不在 Main/ThrustMax/ThrustMax0
                try:
                    _m = float(_mult)
                    _nz = self._unwrap_blk(W.first(node, "Nozzle0"))
                    if _nz is not None:
                        _cur = W.num_plain(W.gv(_nz, "ThrustMax"))
                        if _cur:
                            W.set_float(_nz, "ThrustMax", _cur * _m)
                            wrote.append("%s/Nozzle0/ThrustMax x%s" % (nm, _m))
                except Exception:
                    pass
            if e.get("thrustMax0") not in (None, ""):
                thr = self._unwrap_blk(W.first(m, "ThrustMax"))
                if thr is not None:
                    W.set_float(thr, "ThrustMax0", float(e["thrustMax0"]))
                    wrote.append(f"{src}/ThrustMax0")
            # 真正决定「最大功率/起飞功率」的是 Compressor 的功率-高度曲线，
            # 只改 Main/Power 游戏里几乎没变化。
            comp = e.get("compressor") or {}
            cp = self._unwrap_blk(W.first(node, "Compressor"))   # Compressor 是 Main 的兄弟节点
            if cp is not None:
                for ck in ("Power0", "PowerConstRPM0", "PowerAtCeiling0"):
                    if comp.get(ck) not in (None, ""):
                        W.set_float(cp, ck, float(comp[ck]))
                        wrote.append(f"{nm}/Compressor/{ck}")
        # 油耗：FuelConsumptionOn* 在 EngineTypeN/Main 里。同一个 EngineType 会被
        # Engine0/Engine1… 多处引用（前端也是每台发动机各发一条），必须按 srcName 去重，
        # 否则同一组叶子会被处理两次。
        #   fuelBurnMult —— 倍率（在当前值上乘）
        #   fuelBurn     —— 绝对值（4 个字段直接写成这个数，想“油耗设成 0.001”用它）
        _fb = ch.get("fuelBurnMult")
        _fa = ch.get("fuelBurn")
        if _fb not in (None, "") or _fa not in (None, ""):
            _fk = None if _fb in (None, "") else float(_fb)
            _fv = None if _fa in (None, "") else float(_fa)
            if _fk is not None and _fk <= 0:
                raise KeyError(f"fuelBurnMult 必须为正数（当前 {ch['fuelBurnMult']}）")
            if _fv is not None and _fv <= 0:
                raise KeyError(f"fuelBurn 必须为正数（当前 {ch['fuelBurn']}）")
            _done = set()
            _cnt_mul = 0
            _cnt_abs = 0
            for e in (ch.get("engines") or []):
                src = str(e.get("srcName") or e.get("name") or "")
                if not src or src in _done:
                    continue
                _done.add(src)
                _m = self._unwrap_blk(W.first(self._unwrap_blk(W.first(fm, src)), "Main"))
                if _m is None:
                    continue
                for _f in ("FuelConsumptionOnIdle", "FuelConsumptionOnHalfThr",
                           "FuelConsumptionOnFullThr", "FuelConsumptionOnWEP"):
                    if W.first(_m, _f) is None:
                        continue
                    if _fk is not None:
                        _cur = self._blk_leaf_num(W.first(_m, _f))
                        if _cur is None:
                            continue
                        W.set_float(_m, _f, float(_cur) * _fk)
                        _cnt_mul += 1
                    if _fv is not None:           # 绝对值后写，覆盖倍率结果
                        W.set_float(_m, _f, _fv)
                        _cnt_abs += 1
            if _cnt_mul:
                wrote.append("发动机油耗 FuelConsumptionOn* x%s (%d 项)" % (_fk, _cnt_mul))
            if _cnt_abs:
                wrote.append("发动机油耗 FuelConsumptionOn* = %s (%d 项)" % (_fa, _cnt_abs))
        ms = self._unwrap_blk(W.first(fm, "Mass"))
        # 起落架限速 Mass/GearDestructionIndSpeed（km/h）：接地/滑跑速度超过它就判「起落架折断」，
        # 与部件 hp 无关（hp 只影响被打时耐打）。留空 = 不改；机型没有该字段 → 不新建、不报错。
        if ch.get("gearSpeed") not in (None, ""):
            try:
                _gs = float(ch["gearSpeed"])
            except Exception:
                raise KeyError("起落架限速不是有效数字：%s" % (ch["gearSpeed"],))
            if _gs <= 0:
                raise KeyError("起落架限速必须 > 0（km/h）")
            if ms is not None and W.first(ms, "GearDestructionIndSpeed") is not None:
                W.set_float(ms, "GearDestructionIndSpeed", _gs)
                wrote.append("Mass/GearDestructionIndSpeed=%.0f km/h" % _gs)
            else:
                wrote.append("Mass/GearDestructionIndSpeed(该机型无此字段，已跳过)")
        # 超速解体（结构限速 Vne）：真正决定「机体超速解体」的是 fm 顶层的
        #   Vne（km/h，多数螺旋桨/早期喷气）/ VneMach（马赫限速）/ VneControl（受控速度上限，
        #   部分喷气机只有它、没有 Vne，如 mig-15）。
        # 注意：这**不是** G 过载（拉杆解体）——G 过载在 Mass/WingCritOverload（Float2），未在本组开放。
        for _f, _k, _unit in (("vne", "Vne", "km/h"),
                              ("vneControl", "VneControl", "km/h"),
                              ("vneMach", "VneMach", "Mach")):
            if ch.get(_f) in (None, ""):
                continue
            try:
                _vv = float(ch[_f])
            except Exception:
                raise KeyError("%s 不是有效数字：%s" % (_k, ch[_f]))
            if _vv <= 0:
                raise KeyError("%s 必须 > 0" % _k)
            if W.first(fm, _k) is not None:
                W.set_float(fm, _k, _vv)
                wrote.append("%s=%.3f %s（超速解体限速）" % (_k, _vv, _unit))
            else:
                wrote.append("%s(该机型无此字段，已跳过)" % _k)
        mm = ch.get("mass") or {}
        if ms is not None:
            # 油量倍率：MaxFuelMass0 是「可选择的最大载油量」，但真正存油的是
            # Mass/Parts/tankN_capacity（原版两者之和严格相等，改一个不改另一个会被游戏
            # 按小的那个卡住）。所以整体同倍率放大，保持「总容量 = 各油箱之和」。
            _fuel = ch.get("fuelMult")
            if _fuel not in (None, ""):
                _fk = float(_fuel)
                if _fk <= 0:
                    raise KeyError(f"fuelMult 必须为正数（当前 {ch['fuelMult']}）")
                _cnt_mf = 0
                for _f in ("MaxFuelMass0", "FuelAccumulatorCapacity0"):
                    _cur = self._blk_leaf_num(W.first(ms, _f))
                    if _cur:
                        W.set_float(ms, _f, float(_cur) * _fk)
                        _cnt_mf += 1
                _parts = self._unwrap_blk(W.first(ms, "Parts"))
                _cnt_tank = 0
                if _parts is not None:
                    for _k in list(_parts.keys()):
                        _ks = str(getattr(_k, "value", _k))
                        if not _ks.endswith("_capacity"):
                            continue
                        _cur = self._blk_leaf_num(_parts[_k])
                        if _cur is None:
                            continue
                        _parts[_k] = [W.Float(float(_cur) * _fk)]
                        _cnt_tank += 1
                if _cnt_mf:
                    wrote.append("Mass/MaxFuelMass0,+蓄压器 x%s" % _fk)
                if _cnt_tank:
                    wrote.append("Mass/Parts 油箱容量 x%s (%d 个)" % (_fk, _cnt_tank))
            for f in ("EmptyMass", "Takeoff", "MaxFuelMass0", "OilMass"):
                if mm.get(f) not in (None, ""):
                    W.set_float(ms, f, float(mm[f]))
                    wrote.append(f"Mass/{f}")
        if not wrote:
            raise KeyError("没有可写的发动机/质量字段")
        self.aces.put(fm_rel, fm)
        return {"blk": fm_rel, "wrote": wrote}

    def _kind_ballistic_flag(self, ch):
        """只单独写一个火控/瞄准布尔（例如 EEGS 的 haveCCRPForGun）。

        整组 fire_control 开关会一次写入 haveCCIPFor* / haveCCRPFor* / gyroSight /
        laserDesignator 等字段，对没有对应座舱/HUD 数据的老飞机可能让游戏崩溃；
        这里只动指定那一个。
        """
        flag = str(ch.get("flag") or "")
        if not flag or not flag.replace("_", "").isalnum():
            raise KeyError(f"非法字段名 {flag!r}")
        rel, t = self._unit_tree(ch["unit"])
        before = W.gv(t, flag)
        on = bool(ch.get("on"))
        if on:
            W.set_bool(t, flag, True)
        else:
            try:
                t.pop(Name.of(flag), None)
            except Exception:
                pass
        self.aces.put(rel, t)
        return {"blk": rel, "flag": flag, "before": before, "on": on}

    def _kind_air_autotune(self, ch):
        """按目标功率/推力自动联动调整整条动力链，并把「保护类上限」拉满。

        自变量：power（目标最大功率）、thrust（可选，目标静态推力）。
        联动：Compressor 功率-高度曲线、Main/Power、ThrustMax0 按比例缩放；
        上限类（转限、过热时间、水温/油温、结构过载、起落架/襟翼限速）推到允许上限。
        返回逐字段 {field, before, after, note}，供界面标注。
        """
        fm_rel, fm_tried = self.air_fm_rel(ch["unit"])
        if not fm_rel:
            raise KeyError(f"找不到该机的气动模型（{ch['unit']}）：试过 "
                           + "、".join(fm_tried))
        fm = self.aces.load(fm_rel)
        target = float(ch.get("power") or 0)
        t_thrust = ch.get("thrust")
        rows = []

        def _set(node, field, val, note):
            old = W.num_plain(W.gv(node, field))
            W.set_float(node, field, float(val))
            rows.append({"field": field, "before": old, "after": float(val), "note": note})

        # —— 每台发动机：功率曲线 + 推力 + 转限
        # P1-2：类型式（EngineTypeN/Main）时顶层 EngineN 只是空实例（只有 FuelSystemNum），
        # 以前这里遍历 EngineN → 除直连式以外什么都没改。改为复用 _air_engines 给出的真实 FM 键，
        # 并按 srcName 去重（同一个 EngineType0 只缩放一次）。
        _eng_box = self._air_engines(fm, self._unit_is_heli(ch["unit"]))
        _seen = set()
        for _e in _eng_box.get("engines") or []:
            ks = str(_e.get("srcName") or _e.get("name") or "")
            if not ks or ks in _seen:
                continue
            _seen.add(ks)
            eng = W.first(fm, ks)
            m = W.first(eng, "Main") if isinstance(eng, dict) else None
            c = W.first(eng, "Compressor") if isinstance(eng, dict) else None
            if not isinstance(m, dict):
                continue
            cur = W.num_plain(W.gv(m, "Power")) or 0
            base = (W.num_plain(W.gv(c, "PowerConstRPM0")) if isinstance(c, dict) else None) or cur
            if target > 0 and base > 0:
                kk = target / float(base)
                if isinstance(c, dict):
                    for f in ("Power0", "PowerConstRPM0", "PowerAtCeiling0"):
                        old = W.num_plain(W.gv(c, f))
                        if old:
                            _set(c, f, old * kk, f"功率曲线 ×{kk:.3f}")
                if cur:
                    _set(m, "Power", cur * kk, f"功率 ×{kk:.3f}")
            if t_thrust not in (None, "", 0):
                thr = W.first(m, "ThrustMax")
                old_t = W.num_plain(W.gv(thr, "ThrustMax0")) if isinstance(thr, dict) else None
                if old_t and isinstance(thr, dict):
                    kt = float(t_thrust) / old_t
                    _set(thr, "ThrustMax0", t_thrust, f"推力 ×{kt:.3f}")
            # 转限：拉到上限（RPMMax 的 1.2 倍，最多 4500）
            rpm_max = W.num_plain(W.gv(m, "RPMMax")) or 0
            if rpm_max:
                cap = min(round(rpm_max * 1.2), 4500)
                old_a = W.num_plain(W.gv(m, "RPMMaxAllowed")) or 0
                if old_a < cap:
                    _set(m, "RPMMaxAllowed", cap, "转限拉到上限")
            # 过热时间：拉到 600 s 上限
            t_node = W.first(eng, "Temperature")
            if isinstance(t_node, dict):
                old_oh = W.num_plain(W.gv(t_node, "OverheatTime")) or 0
                if old_oh and old_oh < 600:
                    _set(t_node, "OverheatTime", 600, "过热时间拉到上限")
                for tf in ("WaterMaxTemp", "OilMaxTemp", "WaterMaxRPMTemp", "OilOutMaxRPMTemp"):
                    old_tv = W.num_plain(W.gv(t_node, tf))
                    if old_tv:
                        _set(t_node, tf, old_tv * 1.3, "散热上限 +30%")

        # —— 机体保护：起落架限速拉到上限（结构过载是 Float2，暂不动）
        ms = W.first(fm, "Mass")
        if isinstance(ms, dict):
            for f in ("GearDestructionIndSpeed",):
                old = W.num_plain(W.gv(ms, f))
                if old:
                    _set(ms, f, old * 1.3, "起落架限速 +30%")
        if not rows:
            raise KeyError("没有可调整的字段")
        self.aces.put(fm_rel, fm)
        return {"blk": fm_rel, "rows": rows}

    def _kind_air_tw(self, ch):
        """建议 1：按**推重比**自动匹配联动（对应坦克侧已有的「按功率自动匹配联动」）。

        自变量：ratio = 目标推重比 T/W（静态推力 N ÷ (起飞质量 kg × 9.80665)）。
        mode：
          engine —— 只调发动机（各发动机 ThrustMax0 / Power / Compressor 功率曲线按同一比例缩放）
          mass   —— 只调质量（EmptyMass / Takeoff / MaxFuelMass0 / OilMass 按同一比例缩放）
          both   —— 两边各走一半（推力 ×√k、质量 ÷√k），推重比同样达标，手感折中
        返回逐字段 {field, before, after, note} + summary（联动前后的推重比 / 质量 / 推力），
        前端「按推重比自动匹配联动」弹窗直接拿 rows 列表逐项标注。
        """
        fm_rel, fm_tried = self.air_fm_rel(ch["unit"])
        if not fm_rel:
            raise KeyError(f"找不到该机的气动模型（{ch['unit']}）：试过 "
                           + "、".join(fm_tried))
        fm = self.aces.load(fm_rel)
        try:
            want = float(ch.get("ratio"))
        except (TypeError, ValueError):
            want = 0.0
        if not (0 < want <= 50):
            raise KeyError("目标推重比必须在 0～50 之间（例：F-16 空战约 1.1，客机约 0.3）")
        mode = str(ch.get("mode") or "both").lower()
        if mode not in ("engine", "mass", "both"):
            mode = "both"
        box = self._air_engines(fm, self._unit_is_heli(ch["unit"]))
        perf = self._air_perf(box)
        cur_tw = perf.get("tw")
        mass0 = perf.get("massTakeoff")
        if not cur_tw:
            raise KeyError("这台飞机没有可用的静态推力（Main/ThrustMax/ThrustMax0），"
                           "无法按推重比联动；请改用「按功率自动匹配联动」")
        if float(cur_tw) < 0.05:
            raise KeyError("这台飞机/直升机的静态推力字段只是象征值（推重比算出来 %.4f），"
                           "不能当推重比用；请改用「按功率自动匹配联动」" % float(cur_tw))
        if not mass0:
            raise KeyError("这台飞机没有 Mass/Takeoff，无法按推重比联动")
        cur_tw = float(cur_tw)
        mass0 = float(mass0)
        thrust0 = float(perf.get("thrustTotal") or 0)
        power0 = float(perf.get("powerTotal") or 0)
        if abs(want - cur_tw) < 1e-6:
            raise KeyError("目标推重比与当前值一致（%s），无需联动；改个目标值再执行" % cur_tw)
        k_thrust, k_mass = 1.0, 1.0
        if mode == "engine":
            k_thrust = want / cur_tw
        elif mode == "mass":
            k_mass = cur_tw / want
        else:
            r = (want / cur_tw) ** 0.5
            k_thrust, k_mass = r, 1.0 / r
        if not (0.05 <= k_thrust <= 20) or not (0.05 <= k_mass <= 20):
            raise KeyError("联动比例超出安全范围（推力 ×%.3f / 质量 ×%.3f）；请检查目标推重比"
                           % (k_thrust, k_mass))
        rows = []

        def _set(node, field, val, note):
            old = W.num_plain(W.gv(node, field))
            W.set_float(node, field, float(val))
            rows.append({"field": field, "before": old,
                         "after": round(float(val), 3), "note": note})

        # —— 发动机：静态推力 + 功率 + 功率曲线按同一比例缩放（保持原有推力/功率比）
        if k_thrust != 1.0:
            seen_src = set()
            for e in box.get("engines") or []:
                src = str(e.get("srcName") or e.get("name") or "")
                if not src or src in seen_src:
                    continue
                seen_src.add(src)
                node = W.first(fm, src)
                m = W.first(node, "Main") if isinstance(node, dict) else None
                if not isinstance(m, dict):
                    continue
                thr = W.first(m, "ThrustMax")
                old_t = W.num_plain(W.gv(thr, "ThrustMax0")) if isinstance(thr, dict) else None
                if isinstance(thr, dict) and old_t:
                    nv = float(old_t) * k_thrust
                    if not (0 < nv <= 2000000):
                        raise KeyError("%s/ThrustMax0 联动后为 %.1f N，超出安全范围" % (src, nv))
                    _set(thr, "ThrustMax0", nv, "推力 ×%.4f（推重比 %s → %s）"
                         % (k_thrust, cur_tw, want))
                old_p = W.num_plain(W.gv(m, "Power"))
                if old_p:
                    nv_p = float(old_p) * k_thrust
                    if not (0 < nv_p <= 50000):
                        raise KeyError("%s/Power 联动后为 %.1f，超出安全范围" % (src, nv_p))
                    _set(m, "Power", nv_p, "功率随推力同步 ×%.4f" % k_thrust)
                cp = W.first(node, "Compressor")      # 功率-高度曲线（真正决定最大功率）
                if isinstance(cp, dict):
                    for ck in ("Power0", "PowerConstRPM0", "PowerAtCeiling0"):
                        ov = W.num_plain(W.gv(cp, ck))
                        if ov:
                            _set(cp, ck, float(ov) * k_thrust,
                                 "功率曲线随推力同步 ×%.4f" % k_thrust)
        # —— 质量：空重 / 满油 / 起飞重量 / 滑油按同一比例缩放
        if k_mass != 1.0:
            ms = W.first(fm, "Mass")
            if not isinstance(ms, dict):
                raise KeyError("这台飞机没有 Mass 块，无法调整质量")
            for f in ("EmptyMass", "Takeoff", "MaxFuelMass0", "OilMass"):
                old = W.num_plain(W.gv(ms, f))
                if not old:
                    continue
                nv = float(old) * k_mass
                if not (1 <= nv <= 300000):
                    raise KeyError("Mass/%s 联动后为 %.1f kg，超出安全范围" % (f, nv))
                _set(ms, f, nv, "质量 ×%.4f（推重比 %s → %s）" % (k_mass, cur_tw, want))
        if not rows:
            raise KeyError("没有可调整的字段（这台飞机的推力/质量字段都不可用）")
        self.aces.put(fm_rel, fm)
        after_tw = cur_tw * k_thrust / k_mass
        return {"blk": fm_rel, "rows": rows, "mode": mode,
                "summary": {"twBefore": round(cur_tw, 4),
                            "twAfter": round(after_tw, 4),
                            "massBefore": round(mass0, 1),
                            "massAfter": round(mass0 * k_mass, 1),
                            "thrustBefore": round(thrust0, 1),
                            "thrustAfter": round(thrust0 * k_thrust, 1),
                            "powerBefore": round(power0, 1),
                            "powerAfter": round(power0 * k_thrust, 1),
                            "kThrust": round(k_thrust, 4),
                            "kMass": round(k_mass, 4)}}

    # ---------------- 改装件 → 后端两套账本（P0）
    # backend/modifications.py sync_units() L305/317 直接取 DATA[unit]['fullModsIncluded']，
    # 缺它 → KeyError → 登录服务崩（本地登录服务响应失败）。available() 还要求
    # tierRequiredPurchases / modules 存在。所有写 catalog 的地方都必须补齐这三样。
    _CATALOG_UNIT_DEFAULTS = ("modules", "tierRequiredPurchases", "fullModsIncluded")
    _CATALOG_UNIT_DEFAULT_VALUES = {"modules": {}, "tierRequiredPurchases": {},
                                    "fullModsIncluded": False}

    def _ensure_catalog_unit(self, unit_node):
        """给 catalog 里的 unit 条目补齐后端必需字段，返回补上的字段名列表。"""
        fixed = []
        if not isinstance(unit_node, dict):
            return fixed
        for k in self._CATALOG_UNIT_DEFAULTS:
            if k not in unit_node or unit_node[k] is None:
                unit_node[k] = (dict(self._CATALOG_UNIT_DEFAULT_VALUES[k])
                                if isinstance(self._CATALOG_UNIT_DEFAULT_VALUES[k], dict)
                                else self._CATALOG_UNIT_DEFAULT_VALUES[k])
                fixed.append(k)
            elif k == "modules" and not isinstance(unit_node[k], dict):
                unit_node[k] = {}
                fixed.append(k)
            elif k == "tierRequiredPurchases" and not isinstance(unit_node[k], dict):
                unit_node[k] = {}
                fixed.append(k)
        return fixed

    def catalog_audit(self):
        """诊断：catalog 里缺 fullModsIncluded/tierRequiredPurchases/modules 的 unit。"""
        try:
            cat = json.loads((self._tool_data_dir() / "modification-catalog.json").read_text(
                encoding="utf-8-sig"))
        except Exception as e:
            return {"error": "读 modification-catalog.json 失败：%r" % (e,)}
        units = cat.get("units") or {}
        bad = []
        for u, node in units.items():
            miss = [k for k in self._CATALOG_UNIT_DEFAULTS
                    if not isinstance(node, dict) or k not in node or node[k] is None]
            if miss:
                bad.append({"unit": str(u), "missing": miss})
        return {"units": len(units), "broken": len(bad), "items": bad[:200],
                "note": "缺 fullModsIncluded 会让 backend/modifications.py sync_units() KeyError → 登录崩"}

    def catalog_repair(self):
        """补齐 catalog 全部 unit 的必需字段（幂等）。"""
        path = self._tool_data_dir() / "modification-catalog.json"
        try:
            cat = json.loads(path.read_text(encoding="utf-8-sig"))
        except Exception as e:
            return {"ok": False, "error": "读 modification-catalog.json 失败：%r" % (e,)}
        fixed = {}
        for u, node in (cat.get("units") or {}).items():
            f = self._ensure_catalog_unit(node)
            if f:
                fixed[str(u)] = f
        if fixed:
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(cat, ensure_ascii=False, indent=2), encoding="utf-8")
            tmp.replace(path)
        return {"ok": True, "fixedUnits": len(fixed), "items": dict(list(fixed.items())[:100])}

    def _canon_unit(self, unit):
        """把 unit id 规范成游戏原目录里的大小写（混合大小写），避免造出重复 key。"""
        u = str(unit or "")
        try:
            for it in (self.units or []):
                try:
                    if str(it.get("id", "")).lower() == u.lower():
                        return str(it["id"])
                except Exception:
                    continue
        except Exception:
            pass
        return u

    @staticmethod
    def _ci_key(d, name):
        """在 dict 里按大小写不敏感找已有 key（返回原始大小写的 key），没有返回 None。"""
        if not isinstance(d, dict) or not name:
            return None
        low = str(name).lower()
        for k in d.keys():
            if str(k).lower() == low:
                return str(k)
        return None

    @staticmethod
    def _ci_merge(d, keep):
        """把 d 里与 keep 仅大小写不同的重复 key 合并进 keep（保留 keep 原始大小写）。

        * 值都是 dict（catalog units / profile modifications）→ 浅合并子 dict；
          modules/owned/enabled 列表做并集，research 取较大值。
        返回被删掉的重复 key 列表。
        """
        if not isinstance(d, dict) or not keep:
            return []
        low = str(keep).lower()
        dups = [str(k) for k in d.keys() if str(k).lower() == low and str(k) != keep]
        if not dups:
            return []
        target = dict(d.get(keep) or {}) if not isinstance(d.get(keep), dict) else d[keep]
        d[keep] = target
        for dup in dups:
            src = d.get(dup)
            del d[dup]
            if not isinstance(src, dict):
                continue
            for k2, v2 in src.items():
                kk = str(k2)
                cur = target.get(kk)
                if cur is None:
                    target[kk] = v2
                elif isinstance(cur, dict) and isinstance(v2, dict):
                    for k3, v3 in v2.items():
                        if str(k3) not in cur:
                            cur[k3] = v3
                elif isinstance(cur, list) and isinstance(v2, list):
                    for item in v2:
                        if item not in cur:
                            cur.append(item)
        return dups
    def _tool_data_dir(self):
        """后端数据目录（默认 <game>/data；可用环境变量 WT_DATA_DIR 覆盖，便于测试/多客户端）。"""
        import os as _os
        d = _os.environ.get("WT_DATA_DIR")
        return Path(d) if d else (W.GAME / "data")

    def _game_save_dir(self):
        """当前活动账号的存档目录（data/active-save.txt 指向 Save/<账号>）。

        注意：这个文件是**启动器**写的，编码可能是 UTF-8 也可能是 GBK（本机实测有 GBK），
        直接按 UTF-8 读会变成乱码 → 找不到 Save/<账号> → 误判"没有 profile.sqlite3"。
        依次尝试 utf-8-sig / gbk / utf-16，最后兜底选 Save 下最近修改的 profile.sqlite3 目录。
        """
        import os as _os
        _ov = _os.environ.get("WT_SAVE_DIR")
        if _ov:
            _d = Path(_ov)
            if _d.is_dir():
                return _d
        raw = b""
        try:
            raw = (self._tool_data_dir() / "active-save.txt").read_bytes()
        except Exception:
            raw = b""
        names = []
        for enc in ("utf-8-sig", "gbk", "utf-16"):
            try:
                t = raw.decode(enc).strip().strip("\x00")
            except Exception:
                continue
            if t and t not in names:
                names.append(t)
        for name in names:
            d = W.GAME / "Save" / name
            if d.is_dir():
                return d
        # 兜底：Save 下最近修改的 profile.sqlite3（多账号时仍能工作）
        best = None
        try:
            for d in (W.GAME / "Save").iterdir():
                db = d / "profile.sqlite3"
                if db.is_file():
                    mt = db.stat().st_mtime
                    if best is None or mt > best[1]:
                        best = (d, mt)
        except Exception:
            best = None
        return best[0] if best else None

    def _tool_mods_of_unit(self, unit):
        """该车所有"改装件 id"：unit blk 的 modifications 键 ∪ char wpcost 的 modifications 键。"""
        out = set()
        try:
            rel, t = self._unit_tree(unit)
            m = W.first(t, "modifications")
            if isinstance(m, dict):
                out.update(str(k) for k in m.keys())
        except Exception:
            pass
        try:
            wc = self.char.load(W.WPC)
            wm = W.first(W.first(wc, self.wpcost_key(unit)), "modifications")
            if isinstance(wm, dict):
                out.update(str(k) for k in wm.keys())
        except Exception:
            pass
        return sorted(out)

    @staticmethod
    def _mod_num(node, key, dft=0):
        v = W.num_plain(W.gv(node, key)) if isinstance(node, dict) else None
        return v if isinstance(v, (int, float)) else dft

    def modification_sync_state(self, unit=None):
        """诊断：这台车的改装件在"后端 catalog / 存档研究-拥有"里缺哪些（只读）。"""
        units = [unit] if unit else []
        if not units:
            return {"error": "需要 unit 参数"}
        u = self._canon_unit(units[0])
        try:
            cat = json.loads((self._tool_data_dir() / "modification-catalog.json").read_text(
                encoding="utf-8-sig"))
        except Exception as e:
            return {"error": "读 modification-catalog.json 失败：%r" % (e,)}
        node = (((cat.get("units") or {}).get(u) or {}).get("modules") or {})
        mods = self._tool_mods_of_unit(u)
        missing = [m for m in mods if m not in node]
        prof = {}
        prof_root = {}
        save_dir = self._game_save_dir()
        if save_dir is not None and (save_dir / "profile.sqlite3").is_file():
            try:
                import sqlite3
                conn = sqlite3.connect(str(save_dir / "profile.sqlite3"))
                try:
                    row = conn.execute("SELECT value FROM profile WHERE id=1").fetchone()
                    if row:
                        p = json.loads(row[0])
                        prof_root = p
                        prof = (p.get("modifications") or {}).get(u) or {}
                finally:
                    conn.close()
            except Exception as e:
                prof = {"error": repr(e)}
        # 大小写重复检测（登录失败/修复无效的根源）
        _dup_units = []
        try:
            _ut = cat.get("units") or {}
            _seen = {}
            for k in _ut.keys():
                _seen.setdefault(str(k).lower(), []).append(str(k))
            _dup_units = [v for v in _seen.values() if len(v) > 1]
        except Exception:
            _dup_units = []
        _dup_prof_units = []
        try:
            _mp = (prof_root.get("modifications") or {})
            _seen2 = {}
            for k in _mp.keys():
                _seen2.setdefault(str(k).lower(), []).append(str(k))
            _dup_prof_units = [v for v in _seen2.values() if len(v) > 1]
        except Exception:
            _dup_prof_units = []
        return {"unit": u, "mods": mods, "catalog": sorted(node.keys()),
                "duplicateCatalogKeys": _dup_units,
                "duplicateProfileKeys": _dup_prof_units,
                "missingInCatalog": missing,
                "profile": {"owned": prof.get("owned") or [], "enabled": prof.get("enabled") or [],
                            "research": prof.get("research") or {}},
                "saveDir": str(save_dir) if save_dir else None}

    def _sync_tool_modifications(self, units):
        """把工具加过的改装件同步进：① data/modification-catalog.json
        ② Save/<账号>/profile.sqlite3（owned/enabled/research，revision+1）③ profile.json 快照。
        返回 {unit: {"catalogAdded": [...], "profileAdded": [...]}, "revision": N}
        """
        g = W.GAME
        cat_path = self._tool_data_dir() / "modification-catalog.json"
        if not cat_path.is_file():
            return {"note": "没有 data/modification-catalog.json（非离线版？）"}
        try:
            cat = json.loads(cat_path.read_text(encoding="utf-8-sig"))
        except Exception as e:
            return {"error": "读 modification-catalog.json 失败：%r" % (e,)}
        # 全局定义（modClass/tier）与 wpcost 经济字段：用于生成 catalog 条目
        mk_blk = None
        try:
            mb = self.char.load("config/modifications.blk")
            mk_blk = W.first(mb, "modifications") or mb
        except Exception:
            mk_blk = {}
        wc = None
        try:
            wc = self.char.load(W.WPC)
        except Exception:
            wc = None

        save_dir = self._game_save_dir()
        db_path = (save_dir / "profile.sqlite3") if save_dir else None
        json_path = (save_dir / "profile.json") if save_dir else None
        conn = None
        prof = None
        revision = None
        if db_path is not None and db_path.is_file():
            try:
                import sqlite3
                conn = sqlite3.connect(str(db_path))
                row = conn.execute("SELECT revision,value FROM profile WHERE id=1").fetchone()
                if row:
                    revision, value = row
                    prof = json.loads(value)
                    try:
                        _crew_fixed = W.clamp_crew(prof)
                        if _crew_fixed:
                            prof_changed_by_clamp = True
                    except Exception:
                        prof_changed_by_clamp = False
            except Exception:
                if conn:
                    try:
                        conn.close()
                    except Exception:
                        pass
                conn = None
                prof = None

        added, prof_added = {}, {}
        _alias_all = {}
        _cat_changed = False
        try:
            for u in units:
                u = self._canon_unit(u)
                mods = self._tool_mods_of_unit(u)
                if not mods:
                    # 没有改装件的车（含跨过/新导入、工具读不到 unit blk 的载具）也保证
                    # catalog 有条目 + 必需字段，否则后端 DATA[unit] 缺失/字段不全。
                    _units_cat0 = cat.setdefault("units", {})
                    _k0 = self._ci_key(_units_cat0, u) or u
                    if self._ci_merge(_units_cat0, _k0):
                        _cat_changed = True
                    _n0 = _units_cat0.setdefault(_k0, {})
                    if self._ensure_catalog_unit(_n0):
                        _cat_changed = True
                        added.setdefault(u, [])  # 记为"已处理"，便于统计
                    continue
                # 母体专用 id → 真实 id（见 _LEGACY_MOD_ALIASES）；同时把 wpcost 里的旧条目迁掉
                _unit_mods = set()
                try:
                    _rel2, _t2 = self._unit_tree(u)
                    _um2 = W.first(_t2, "modifications")
                    if isinstance(_um2, dict):
                        _unit_mods = {str(k).lower() for k in _um2.keys()}
                except Exception:
                    _unit_mods = set()
                _migrated = []
                for _old in list(mods):
                    _new = _LEGACY_MOD_ALIASES.get(_old)
                    if _new and str(_old).lower() not in _unit_mods and str(_new).lower() in _unit_mods:
                        mods = [m for m in mods if m != _old]
                        if _new not in mods:
                            mods.append(_new)
                        _migrated.append((_old, _new))
                if _migrated:
                    _alias_all[u] = [{"from": a, "to": b} for a, b in _migrated]
                    try:
                        wc2 = self.char.load(W.WPC)
                        wm2 = W.first(W.first(wc2, self.wpcost_key(u)), "modifications")
                        if isinstance(wm2, dict):
                            for _old, _new in _migrated:
                                if W.first(wm2, _old) is not None and W.first(wm2, _new) is not None:
                                    del wm2[Name.of(_old)]
                            self.char.put(W.WPC, wc2)
                    except Exception:
                        pass
                    out_migrated = _migrated
                _units_cat = cat.setdefault("units", {})
                _ukeep = self._ci_key(_units_cat, u) or u
                _dup_cat = self._ci_merge(_units_cat, _ukeep)
                if _dup_cat:
                    _cat_changed = True
                    _alias_all.setdefault(u, [])
                    _alias_all[u].append({"mergedCatalogKeys": _dup_cat, "kept": _ukeep})
                _unode = _units_cat.setdefault(_ukeep, {})
                _fixed_fields = self._ensure_catalog_unit(_unode)
                if _fixed_fields:
                    _cat_changed = True
                node = _unode.setdefault("modules", {})
                _node_low = {str(k).lower() for k in node.keys()}
                wm = {}
                try:
                    wm = W.first(W.first(wc, self.wpcost_key(u)), "modifications") or {}
                except Exception:
                    wm = {}
                for mod in mods:
                    import re as _re2
                    _tool_made = _re2.search(r"_user\d*$", str(mod).lower()) is not None \
                        or _re2.search(r"_user\d*_", str(mod).lower()) is not None
                    # ★自带件（catalog 已有、且不是工具加的 *_user）完全跳过：
                    #   fix63/67 曾对每个 mod 都写 profile owned/enabled/research=1 →
                    #   自带研发弹被标成"已拥有"，游戏里不显示购买（且库存 0）→ 玩家报"全是 0、买不了"。
                    if str(mod).lower() in _node_low and not _tool_made:
                        continue
                    # ① catalog 缺就补（后端 available() 靠它判"能不能装"）
                    if str(mod).lower() not in _node_low:
                        d = W.first(mk_blk, mod) if isinstance(mk_blk, dict) else None
                        w = W.first(wm, mod) if isinstance(wm, dict) else None
                        cls = W.gvt(d, "modClass") if isinstance(d, dict) else ""
                        tier = int(self._mod_num(d, "tier", 1) or 1)
                        # 弹药（wpcost 里有 ammoCount/bulletsIconParam）在 catalog 里必须是 tier=0
                        # 且带 value/maxCount/ammoCount —— 后端 _supply_limit 只对 tier==0 生成补给，
                        # _supply_quote 还要求 price>0，否则游戏里就是「0 发、买不了」。
                        _is_ammo = isinstance(w, dict) and (
                            W.gv(w, "ammoCount") is not None
                            or W.gv(w, "bulletsIconParam") is not None)
                        entry = {"isHidden": False,
                                 "modClass": (cls or ("ammo" if _is_ammo else "protection")),
                                 "tier": (0 if _is_ammo else max(1, tier)),
                                 "repairCostCoef": float(self._mod_num(w, "repairCostCoef", 0.05) or 0.05),
                                 "reqExp": 0, "value": 0, "costGold": 0, "openCostGold": 0}
                        if _is_ammo:
                            for _f in ("ammoCount", "maxCount", "bulletsIconParam"):
                                _v = W.gv(w, _f)
                                if _v is not None:
                                    try:
                                        entry[_f] = int(W.num_plain(_v) or 0)
                                    except Exception:
                                        pass
                            _val = W.gv(w, "value")
                            try:
                                entry["value"] = int(W.num_plain(_val) or 0) if _val is not None else 10
                            except Exception:
                                entry["value"] = 10
                            if not entry["value"]:
                                entry["value"] = 10
                            entry.setdefault("ammoCount", 1)
                            entry.setdefault("maxCount", 60)
                            entry["validIfBought"] = True
                        node[mod] = entry
                        _node_low.add(str(mod).lower())
                        added.setdefault(u, []).append(mod)
                    # ② 存档：无论 catalog 是否已有，都确保"已研究/已拥有/已启用"
                    if prof is not None:
                        _mods_root = prof.setdefault("modifications", {})
                        _pkeep = self._ci_key(_mods_root, u) or u
                        _dup_prof = self._ci_merge(_mods_root, _pkeep)
                        if _dup_prof:
                            _alias_all.setdefault(u, [])
                            _alias_all[u].append({"mergedProfileKeys": _dup_prof, "kept": _pkeep})
                        st = _mods_root.setdefault(_pkeep, {"owned": [], "enabled": [], "research": {},
                                                            "target": "", "excess": 0})
                        for k in ("owned", "enabled"):
                            lst = st.setdefault(k, [])
                            if mod not in lst:
                                lst.append(mod)
                        rs = st.setdefault("research", {})
                        rs[mod] = max(int(rs.get(mod, 0) or 0), 1)
                        prof_added.setdefault(u, []).append(mod)
        finally:
            pass

        out = {"catalogAdded": added, "profileAdded": prof_added, "revision": revision}
        try:
            out["aliasesMigrated"] = _alias_all
        except Exception:
            pass
        if any(added.values()) or _cat_changed:
            try:
                tmp = cat_path.with_suffix(".tmp")
                tmp.write_text(json.dumps(cat, ensure_ascii=False, indent=2), encoding="utf-8")
                tmp.replace(cat_path)
                out["catalogWritten"] = True
            except Exception as e:
                out["catalogError"] = repr(e)
        if conn is not None and prof is not None and any(prof_added.values()):
            try:
                new_rev = int(revision or 0) + 1
                conn.execute("UPDATE profile SET revision=?,value=? WHERE id=1",
                             (new_rev, json.dumps(prof, ensure_ascii=False, separators=(",", ":"))))
                conn.commit()
                out["revision"] = new_rev
                out["profileWritten"] = True
                if json_path is not None:
                    try:
                        snap = {"schemaVersion": prof.get("schemaVersion", 2),
                                "revision": new_rev, "profile": prof}
                        json_path.write_text(json.dumps(snap, ensure_ascii=False),
                                             encoding="utf-8")
                        out["snapshotWritten"] = True
                    except Exception as e:
                        out["snapshotError"] = repr(e)
            except Exception as e:
                out["profileError"] = repr(e)
        elif conn is None and save_dir is not None:
            out["note"] = "存档目录里没有可读的 profile.sqlite3（只同步了 catalog）"
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
        return out

    _unpollute_lock = None

    def _unpollute_guard(self):
        """进程内互斥：同一时刻只允许一个 unpollute（避免全量/单台互相覆盖）。"""
        import threading
        if Store._unpollute_lock is None:
            Store._unpollute_lock = threading.Lock()
        return Store._unpollute_lock

    def modification_unpollute(self, units=None, offset=0, limit=0):
        """清理历史误标：把"自带件"从 profile 的 owned/enabled/research 移除（恢复可研发/购买）。

        - `units` 为 None → 遍历 profile.modifications 的所有车；给列表则只处理这些（会规范大小写）；
        - **单事务批量写**：只 connect/读/写各一次，revision 只 +1（不再每台 bump）；
        - 并发保护：同一时刻只允许一个 unpollute 在跑，否则返回 busy；
        - 支持 offset/limit 分批（大存档），返回 nextOffset。
        """
        import re as _re, sqlite3
        lock = self._unpollute_guard()
        if not lock.acquire(blocking=False):
            return {"ok": False, "busy": True, "error": "另一个 unpollute 正在执行，请稍后再试"}
        try:
            save_dir = self._game_save_dir()
            if save_dir is None or not (save_dir / "profile.sqlite3").is_file():
                return {"ok": False, "error": "找不到 profile.sqlite3"}
            try:
                cat = json.loads((self._tool_data_dir() / "modification-catalog.json").read_text(
                    encoding="utf-8-sig"))
            except Exception as e:
                return {"ok": False, "error": "读 catalog 失败：%r" % (e,)}
            units_cat = cat.get("units") or {}
            tool_made = lambda m: (_re.search(r"_user\d*$", str(m).lower()) is not None
                                   or _re.search(r"_user\d*_", str(m).lower()) is not None)
            try:
                conn = sqlite3.connect(str(save_dir / "profile.sqlite3"))
                row = conn.execute("SELECT revision,value FROM profile WHERE id=1").fetchone()
                if not row:
                    conn.close()
                    return {"ok": False, "error": "profile 表为空"}
                rev, val = row
                prof = json.loads(val)
            except Exception as e:
                return {"ok": False, "error": "读存档失败：%r" % (e,)}
            mroot = prof.setdefault("modifications", {})
            if units is None:
                targets = sorted([str(k) for k in mroot.keys()], key=lambda x: x.lower())
            else:
                targets = [self._canon_unit(u) for u in units]
            total = len(targets)
            off = max(0, int(offset or 0))
            lim = max(0, int(limit or 0))
            batch = targets[off:] if not lim else targets[off:off + lim]
            errors = []
            removed_total = 0
            changed_units = []
            removed_detail = {}
            for u in batch:
                try:
                    key = self._ci_key(units_cat, u) or u
                    mods_def = ((units_cat.get(key) or {}).get("modules") or {})
                    stock = {str(m) for m in mods_def.keys() if not tool_made(m)}
                    pkey = self._ci_key(mroot, key) or key
                    st = mroot.get(pkey)
                    if not isinstance(st, dict):
                        continue
                    removed = {"owned": [], "enabled": [], "research": []}
                    for m in list(st.get("owned") or []):
                        if str(m) in stock and not tool_made(m):
                            removed["owned"].append(str(m))
                    for m in list(st.get("enabled") or []):
                        if str(m) in stock and not tool_made(m):
                            removed["enabled"].append(str(m))
                    for m in list((st.get("research") or {}).keys()):
                        if str(m) in stock and not tool_made(m):
                            removed["research"].append(str(m))
                    if not any(removed.values()):
                        continue
                    for m in removed["owned"]:
                        try: st["owned"].remove(m)
                        except ValueError: pass
                    for m in removed["enabled"]:
                        try: st["enabled"].remove(m)
                        except ValueError: pass
                    for m in removed["research"]:
                        (st.get("research") or {}).pop(m, None)
                    if not isinstance(st.get("owned"), list):
                        st["owned"] = []
                    n = sum(len(v) for v in removed.values())
                    removed_total += n
                    changed_units.append(pkey)
                    removed_detail[pkey] = {k: len(v) for k, v in removed.items() if v}
                except Exception as e:
                    errors.append("%s: %r" % (u, e))
            new_rev = int(rev or 0) + (1 if removed_total else 0)
            if removed_total:
                try:
                    conn.execute("UPDATE profile SET revision=?,value=? WHERE id=1",
                                 (new_rev, json.dumps(prof, ensure_ascii=False,
                                                      separators=(",", ":"))))
                    conn.commit()
                except Exception as e:
                    conn.close()
                    return {"ok": False, "error": "写存档失败（已回滚，未提交）：%r" % (e,),
                            "removedWouldBe": removed_total}
            conn.close()
            if removed_total:
                jp = save_dir / "profile.json"
                try:
                    jp.write_text(json.dumps({"schemaVersion": prof.get("schemaVersion", 2),
                                              "revision": new_rev, "profile": prof},
                                             ensure_ascii=False), encoding="utf-8")
                except Exception:
                    pass
            next_off = (off + len(batch)) if (lim and off + len(batch) < total) else None
            return {"ok": True, "unitsScanned": len(batch), "unitsTotal": total,
                    "unitsChanged": len(changed_units), "removedTotal": removed_total,
                    "revision": new_rev, "offset": off, "nextOffset": next_off,
                    "changedUnits": changed_units[:200],
                    "removed": dict(list(removed_detail.items())[:100]),
                    "errors": errors}
        finally:
            lock.release()

    def modification_unpollute_all(self):
        """全量 unpollute（单事务、秒级）：等价于 modification_unpollute(None)。"""
        return self.modification_unpollute(None, 0, 0)

    def modification_repair_all(self, offset=0, limit=0):
        """一键全量修复：把 profile 里所有载具的"工具改装件账本"批量同步一次。

        覆盖历史遗留（fix63 之前加过改装件、但没同步过后端账本的车）。
        候选 = profile.sqlite3 的 ownedUnits ∪ modifications 的 key（含大小写变体，去重后
        交给 _sync_tool_modifications 统一做：别名迁移 + 大小写合并 + catalog 补字段 +
        owned/enabled/research 写入，**单个 sqlite 事务**）。
        支持 offset/limit 分批（几千台一次也行，但给了分批能力）。
        """
        save_dir = self._game_save_dir()
        db_path = (save_dir / "profile.sqlite3") if save_dir else None
        if db_path is None or not db_path.is_file():
            return {"ok": False, "error": "找不到 profile.sqlite3", "saveDir": str(save_dir)}
        units = set()
        try:
            import sqlite3
            conn = sqlite3.connect(str(db_path))
            try:
                row = conn.execute("SELECT value FROM profile WHERE id=1").fetchone()
            finally:
                conn.close()
            prof = json.loads(row[0]) if row else {}
            for u in (prof.get("ownedUnits") or []):
                units.add(str(u))
            for u in ((prof.get("modifications") or {}).keys()):
                units.add(str(u))
        except Exception as e:
            return {"ok": False, "error": "读存档失败：%r" % (e,)}
        ordered = sorted(units, key=lambda x: x.lower())
        total = len(ordered)
        off = max(0, int(offset or 0))
        lim = max(0, int(limit or 0))
        batch = ordered[off:] if not lim else ordered[off:off + lim]
        if not batch:
            return {"ok": True, "unitsScanned": 0, "unitsTotal": total, "unitsChanged": 0,
                    "offset": off, "nextOffset": None, "errors": []}
        try:
            res = self._sync_tool_modifications(batch)
        except Exception as e:
            return {"ok": False, "error": repr(e), "unitsScanned": 0, "unitsTotal": total}
        changed = set((res.get("catalogAdded") or {}).keys()) | set((res.get("profileAdded") or {}).keys())
        errors = []
        for k in ("catalogError", "profileError", "snapshotError", "error"):
            if res.get(k):
                errors.append("%s: %s" % (k, res[k]))
        next_off = None
        if lim and off + len(batch) < total:
            next_off = off + len(batch)
        return {"ok": True,
                "unitsScanned": len(batch), "unitsTotal": total,
                "unitsChanged": len(changed),
                "changedUnits": sorted(changed)[:200],
                "catalogAdded": sum(len(v) for v in (res.get("catalogAdded") or {}).values()),
                "profileAdded": sum(len(v) for v in (res.get("profileAdded") or {}).values()),
                "aliasesMigrated": res.get("aliasesMigrated") or {},
                "revision": res.get("revision"),
                "offset": off, "nextOffset": next_off,
                "errors": errors}

    def _bulk_power_targets(self, scope):
        """批量马力目标：tank = VehiclePhys/engine/horsePowers；air = fm/Engine*/Main/Power。
        只收本工具确认识别的位置，其它 blk 一概不碰。"""
        out = []
        for rel in self.aces.paths():
            low = str(rel).lower()
            if low.endswith(".blk") and "/weaponpresets/" not in low:
                if (scope in ("all", "tank")) and low.startswith("gamedata/units/tankmodels/"):
                    out.append(("tank", rel))
                elif (scope in ("all", "air")) and low.startswith("gamedata/flightmodels/fm/"):
                    out.append(("air", rel))
        out.sort(key=lambda x: x[1].lower())
        return out

    def _kind_bulk_power(self, ch):
        """一键批量改马力（分批）：mode=abs（改成 X）| mul（×N），scope=all|tank|air。

        分批：offset/limit（默认每批 300 台），前端循环直到 remaining==0。
        只写「本工具认识的字段」，读不到字段的载具计入 skipped（不会误伤）。
        * 坦克：`VehiclePhys/engine/horsePowers`（float）
        * 飞机：`EngineTypeN`/`EngineN` 的 `Main/Power`（螺旋桨/涡桨；喷气机的推力网格暂不支持）
        """
        mode = str(ch.get("mode") or "mul").lower()
        if mode not in ("abs", "mul"):
            raise KeyError("mode 只能是 abs 或 mul")
        try:
            val = float(str(ch.get("value")))
        except Exception:
            raise KeyError("value 不是数字")
        if mode == "abs" and not (1 <= val <= 100000):
            raise KeyError("绝对值需在 1~100000")
        if mode == "mul" and not (0.05 <= val <= 100):
            raise KeyError("倍数需在 0.05~100")
        scope = str(ch.get("scope") or "all").lower()
        if scope not in ("all", "tank", "air"):
            raise KeyError("scope 只能是 all/tank/air")
        try:
            offset = max(0, int(ch.get("offset") or 0))
            limit = max(1, min(1000, int(ch.get("limit") or 300)))
        except Exception:
            raise KeyError("offset/limit 不是整数")
        targets = self._bulk_power_targets(scope)
        batch = targets[offset:offset + limit]
        changed, skipped = [], 0
        for kind, rel in batch:
            try:
                t = self.aces.load(rel)
            except Exception:
                skipped += 1
                continue
            wrote = []
            if kind == "tank":
                eng = W.first(W.first(t, "VehiclePhys"), "engine")
                if not isinstance(eng, dict):
                    skipped += 1
                    continue
                old = W.num_plain(W.gv(eng, "horsePowers"))
                if old is None:
                    skipped += 1
                    continue
                new = val if mode == "abs" else float(old) * val
                if not (1 <= new <= 100000):
                    skipped += 1
                    continue
                W.set_float(eng, "horsePowers", round(new, 1))
                wrote.append("horsePowers")
            else:
                for k in list(t.keys()):
                    ks = str(getattr(k, "value", k))
                    if not (ks.startswith("EngineType") or ks.startswith("Engine")):
                        continue
                    node = self._unwrap_blk(W.first(t, k))
                    if not isinstance(node, dict):
                        continue
                    m = self._unwrap_blk(W.first(node, "Main"))
                    if not isinstance(m, dict):
                        continue
                    pw = W.num_plain(W.gv(m, "Power"))
                    if pw is None:
                        continue
                    new = val if mode == "abs" else float(pw) * val
                    if not (1 <= new <= 50000):
                        continue
                    W.set_float(m, "Power", round(new, 1))
                    wrote.append(ks + "/Power")
            if wrote:
                self.aces.put(rel, t)
                changed.append({"blk": rel, "kind": kind, "fields": wrote})
            else:
                skipped += 1
        done = offset + len(batch)
        return {"ok": True, "mode": mode, "value": val, "scope": scope,
                "total": len(targets), "offset": offset, "limit": limit,
                "done": done, "remaining": max(0, len(targets) - done),
                "changed": len(changed), "skipped": skipped,
                "samples": [c["blk"].rsplit("/", 1)[-1] for c in changed[:6]]}

    def _kind_engine(self, ch):
        rel, t = self._unit_tree(ch["unit"])
        eng = W.first(W.first(t, "VehiclePhys"), "engine")
        if not isinstance(eng, dict):
            raise KeyError("该载具没有 VehiclePhys/engine —— 这是坦克放发动机（马力/转速）的位置；"
                           "飞机没有这个块，它的发动机在 gamedata/flightmodels/fm/<unit>.blk 的 "
                           "Engine0 / Engine1 里（飞机/直升机请到「动力」页签改推力与质量）")
        before = W.num_plain(W.gv(eng, "horsePowers"))
        wrote = []
        if ch.get("horsePowers") not in (None, ""):
            W.set_float(eng, "horsePowers", float(ch["horsePowers"]))
            wrote.append("horsePowers")
        if ch.get("maxRPM") not in (None, ""):
            W.set_float(eng, "maxRPM", float(ch["maxRPM"]))
            wrote.append("maxRPM")
        if not wrote:
            raise KeyError("发动机参数没有可写字段（horsePowers/maxRPM 都没传）")
        self.aces.put(rel, t)
        return {"blk": rel, "before": before, "wrote": wrote}

    def _kind_turret(self, ch):
        """炮塔转速 + 总弹量：写载具 blk `commonWeapons/Weapon.speedYaw/speedPitch/bullets`，
        并同步 effects 覆写（smoke 等 66 台车都覆写了这些字段）。

        主炮选择：传 `blk`/`trigger`/`index` 指定；默认选第一门**非辅助炮**（旧实现取 Weapon[0]，
        多武器车常是 dummy/机枪 → 改了没效果）。
        """
        rel, t = self._unit_tree(ch["unit"])
        cw = W.first(t, "commonWeapons")
        if not isinstance(cw, dict):
            raise KeyError("该载具没有 commonWeapons/Weapon")
        wpns = [x for x in W.all_of(cw, "Weapon") if isinstance(x, dict)]
        if not wpns:
            raise KeyError("该载具没有 commonWeapons/Weapon")
        want_blk = str(ch.get("blk") or "").replace("\\", "/").lower()
        want_trig = str(ch.get("trigger") or "")
        idx = ch.get("index")
        target = None
        if idx not in (None, ""):
            try:
                target = wpns[int(idx)]
            except Exception:
                raise KeyError("index 越界（共 %d 门）" % len(wpns))
        elif want_blk:
            target = next((w for w in wpns
                           if str(W.gvt(w, "blk") or "").replace("\\", "/").lower() == want_blk), None)
        elif want_trig:
            target = next((w for w in wpns if str(W.gvt(w, "trigger") or "") == want_trig), None)
        if target is None:
            target = next((w for w in wpns
                           if not __import__("re").search(self._AUX_WEAPON_RE,
                                                          str(W.gvt(w, "blk") or "").lower())), wpns[0])
        blk = str(W.gvt(target, "blk") or "")
        wrote = []
        for f in ("speedYaw", "speedPitch"):
            if ch.get(f) not in (None, ""):
                wrote += self.write_with_effects(t, "commonWeapons/Weapon{blk=%s}/%s" % (blk, f),
                                                 float(ch[f]))
        if ch.get("bullets") not in (None, ""):
            wrote += self.write_with_effects(t, "commonWeapons/Weapon{blk=%s}/bullets" % blk,
                                             int(float(ch["bullets"])))
        if not wrote:
            raise KeyError("炮塔参数没有可写字段（speedYaw/speedPitch/bullets 都没传）")
        self.aces.put(rel, t)
        return {"blk": rel, "wrote": wrote, "weapon": {"blk": blk,
                "trigger": str(W.gvt(target, "trigger") or "")}}

    def _iter_bullet_overrides(self, tree):
        """遍历 unit blk 的 modifications/*/effects/commonWeapons/Weapon[*]，产出 (mod, Weapon 节点)。

        实测（虎王 H）：`modifications/tank_smoke_screen_system_mod/effects/commonWeapons/Weapon[gunner0]`
        里是一份完整 Weapon 拷贝（bullets=70）；改装件启用后游戏会应用它 → 覆盖顶层 bullets。
        """
        mods = W.first(tree, "modifications")
        if not isinstance(mods, dict):
            return
        for mk in mods.keys():
            m = W.first(mods, str(mk))
            eff = W.first(m, "effects") if isinstance(m, dict) else None
            cw = W.first(eff, "commonWeapons") if isinstance(eff, dict) else None
            if not isinstance(cw, dict):
                continue
            for w in W.all_of(cw, "Weapon"):
                if isinstance(w, dict) and W.gv(w, "bullets") is not None:
                    yield str(mk), w

    def _sync_bullet_overrides(self, tree, want_blk, want_trig, triggers, n, drop=False):
        """把改装件 effects 里匹配的 Weapon.bullets 改成 n（或 drop=True 删除该字段）。"""
        triggers = {str(t or "").lower() for t in (triggers or [])}
        out = []
        for mod, w in self._iter_bullet_overrides(tree):
            wb = str(W.gvt(w, "blk") or "").replace("\\", "/").lower()
            trig = str(W.gvt(w, "trigger") or "")
            if want_blk:
                matched = wb == want_blk
            else:
                matched = (not want_trig or trig == want_trig) or (trig.lower() in triggers)
            if not matched:
                continue
            try:
                if drop:
                    w.pop(Name.of("bullets"), None)
                    out.append("modifications/%s/effects/.../Weapon[%s]/bullets=删除覆写" % (mod, trig or wb))
                else:
                    W.set_int(w, "bullets", n)
                    out.append("modifications/%s/effects/.../Weapon[%s]/bullets=%d" % (mod, trig or wb, n))
            except Exception as e:
                out.append("modifications/%s/... 同步失败：%r" % (mod, e))
        return out

    def _bullet_override_info(self, tree):
        """[{mod, trigger, blk, bullets}]：改装件 effects 里对携弹量的覆写清单。"""
        rows = []
        for mod, w in self._iter_bullet_overrides(tree):
            rows.append({"mod": mod, "trigger": str(W.gvt(w, "trigger") or ""),
                         "blk": str(W.gvt(w, "blk") or ""),
                         "bullets": W.gv(w, "bullets")})
        return rows

    # ---------------- effects 覆写通用引擎（fix150/fix151）----------------
    # 载具 blk 的 modifications/<mod>/effects 里常有整段 commonWeapons/sensors/
    # nightVision 拷贝；游戏在改装件启用后会用它们覆盖顶层值（虎王 bullets/shotFreq
    # 被 smoke 快照覆盖、雷达被 laser effects 的 sensors 覆盖都是这一类）。
    # 这里统一：建索引 → 读生效值 → 写顶层时同步/删除 effects 覆写。

    # 这些 section 是「多条同名条目」，索引时用选择器区分（blk / trigger / index）
    _EFFECT_SECTION_SEL = {"Weapon": ("blk", "trigger"), "sensor": ("blk",)}

    @staticmethod
    def _split_path(path):
        """按 / 分段，但保留 {...} 内的 /（blk 路径里带斜杠）。"""
        parts, buf, depth = [], [], 0
        for ch in str(path or ""):
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth = max(0, depth - 1)
            if ch == "/" and depth == 0:
                parts.append("".join(buf)); buf = []
            else:
                buf.append(ch)
        if buf:
            parts.append("".join(buf))
        return [p.strip() for p in parts if p.strip()]

    @classmethod
    def _path_segments(cls, path):
        segs = []
        for part in cls._split_path(path):
            if not part:
                continue
            if "{" in part and part.endswith("}"):
                name, inner = part.split("{", 1)
                inner = inner[:-1]
                sel = {}
                for kv in inner.split(","):
                    if "=" in kv:
                        k, v = kv.split("=", 1)
                        sel[k.strip()] = v.strip()
                segs.append((name.strip(), sel))
            else:
                segs.append((part, {}))
        return segs

    @staticmethod
    def _same_blk(a, b):
        return str(a or "").replace("\\", "/").rstrip("/").lower() == \
               str(b or "").replace("\\", "/").rstrip("/").lower()

    def _selector_match(self, cand, sel):
        for k, v in (sel or {}).items():
            got = W.gvt(cand, k)
            if k == "blk" or k.endswith("blk"):
                if not self._same_blk(got, v):
                    return False
            elif str(got or "") != str(v):
                return False
        return True

    def _effects_entries(self, tree):
        """把 modifications/*/effects 展平成覆写条目：[{mod, path, node, field, kind}]。

        路径例：commonWeapons/Weapon{blk=...}/shotFreq、sensors/sensor{blk=...}/blk、
                nightVision/gunnerThermal/resolution、rangefinderMounted。
        """
        out = []
        mods = W.first(tree, "modifications")
        if not isinstance(mods, dict):
            return out

        def walk(mod, node, prefix):
            if not isinstance(node, dict):
                return
            for k in node.keys():
                name = str(k)
                path = prefix + "/" + name if prefix else name
                cands = W.all_of(node, name)
                dicts = [c for c in cands if isinstance(c, dict)]
                if dicts:
                    # 一条或多条同名 section（Weapon×N / sensor×N / 普通子块）
                    sels = self._EFFECT_SECTION_SEL.get(name, ())
                    multi = len(dicts) > 1 or bool(sels)
                    for i, item in enumerate(dicts):
                        if not multi:
                            walk(mod, item, path)
                            continue
                        sel = []
                        for sk in sels:
                            sv = W.gvt(item, sk)
                            if sv:
                                sel.append("%s=%s" % (sk, sv))
                        sub = path + ("{%s}" % ",".join(sel) if sel else "[%d]" % i)
                        walk(mod, item, sub)
                else:
                    out.append({"mod": mod, "path": path, "node": node,
                                "field": name, "value": W.gv(node, name)})

        for mk in mods.keys():
            m = W.first(mods, str(mk))
            eff = W.first(m, "effects") if isinstance(m, dict) else None
            if isinstance(eff, dict):
                walk(str(mk), eff, "")
        return out

    def _walk_targets(self, tree, segs):
        """按路径找顶层目标：返回 [(parent_node, field_name)]。"""
        results = []

        def step(node, i):
            if not isinstance(node, dict) or i >= len(segs):
                return
            name, sel = segs[i]
            if i == len(segs) - 1:
                if W.first(node, name) is not None:
                    results.append((node, name))
                return
            for cand in W.all_of(node, name):
                if isinstance(cand, dict) and self._selector_match(cand, sel):
                    step(cand, i + 1)

        step(tree, 0)
        return results

    def _set_field(self, parent, field, value):
        import copy as _copy
        if isinstance(value, bool):
            W.set_bool(parent, field, value)
        elif isinstance(value, int):
            W.set_int(parent, field, value)
        elif isinstance(value, float):
            W.set_float(parent, field, value)
        elif isinstance(value, str):
            W.set_str(parent, field, value)
        else:
            # blk 子树/Float2/Float4 等：按值对象整体写（limits / limitsTable / turret 骨头）
            parent[Name.of(field)] = [_copy.deepcopy(value)]

    def _entry_matches(self, entry_path, target_segs):
        """entry 路径是否命中目标路径（目标的选择器必须是 entry 的子集）。"""
        esegs = self._path_segments(entry_path)
        if len(esegs) != len(target_segs):
            return False
        for (en, esel), (tn, tsel) in zip(esegs, target_segs):
            if en != tn:
                return False
            for k, v in (tsel or {}).items():
                ev = esel.get(k)
                if ev is None:
                    return False
                if k == "blk" or k.endswith("blk"):
                    if not self._same_blk(ev, v):
                        return False
                elif str(ev) != str(v):
                    return False
        return True

    def write_with_effects(self, tree, path, value, drop=False, only_mods=None, must=True):
        """写载具 blk 顶层字段，并同步/删除 effects 里同路径的覆写。

        path 支持选择器：commonWeapons/Weapon{blk=...}/shotFreq、sensors/sensor{blk=...}/blk。
        返回写入明细列表。
        """
        segs = self._path_segments(path)
        out = []
        top_hits = self._walk_targets(tree, segs)
        if not top_hits and must:
            raise KeyError("写 %s 失败：载具 blk 里找不到该字段（字段名/选择器不匹配，"
                           "拒绝静默只写炮文件）" % path)
        for parent, field in top_hits:
            if drop:
                parent.pop(Name.of(field), None)
                out.append("top/%s=删除" % path)
            else:
                self._set_field(parent, field, value)
                out.append("top/%s=%r" % (path, value))
        for e in self._effects_entries(tree):
            if only_mods is not None and e["mod"] not in only_mods:
                continue
            if not self._entry_matches(e["path"], segs):
                continue
            if drop:
                if e["field"] in [str(k) for k in e["node"].keys()]:
                    e["node"].pop(Name.of(e["field"]), None)
                    out.append("effects/%s/%s=删除" % (e["mod"], e["path"]))
            else:
                self._set_field(e["node"], e["field"], value)
                out.append("effects/%s/%s=%r" % (e["mod"], e["path"], value))
        return out

    def effective(self, tree, unit, path):
        """生效值：顶层值 → 依次套用已启用改装件 effects 覆写后的结果。"""
        segs = self._path_segments(path)
        val = None
        for parent, field in self._walk_targets(tree, segs):
            val = W.gv(parent, field)
            break
        for o in self.overrides_of(tree, unit, path):
            if o["enabled"]:
                val = o["value"]
        return val

    def overrides_of(self, tree, unit, path):
        """该路径上的 effects 覆写清单：[{mod, value, enabled}]。"""
        segs = self._path_segments(path)
        enabled = self._enabled_mods_of(unit) if unit else None
        out = []
        for e in self._effects_entries(tree):
            if not self._entry_matches(e["path"], segs):
                continue
            out.append({"mod": e["mod"], "value": W.num_plain(e["value"]),
                        "enabled": (enabled is None or e["mod"] in enabled)})
        return out

    def _weapon_effect_values(self, tree, unit, wpn):
        """读侧：炮的「生效值」（顶层值套已启用 effects 覆写后）。"""
        if not isinstance(wpn, dict):
            return {}
        blk = str(W.gvt(wpn, "blk") or "")
        out = {}
        for f in ("speedYaw", "speedPitch", "bullets", "shotFreq", "fireConeAngle",
                  "accuracyGnd", "accuracyAir", "errTargetting"):
            try:
                out[f] = self.effective(tree, unit, "commonWeapons/Weapon{blk=%s}/%s" % (blk, f))
            except Exception:
                out[f] = None
        return out

    def _weapon_effect_overrides(self, tree, unit, wpn):
        """读侧：炮的 effects 覆写来源（按字段）。"""
        if not isinstance(wpn, dict):
            return {}
        blk = str(W.gvt(wpn, "blk") or "")
        out = {}
        for f in ("speedYaw", "speedPitch", "bullets", "shotFreq", "fireConeAngle",
                  "accuracyGnd", "accuracyAir", "errTargetting"):
            try:
                ov = self.overrides_of(tree, unit, "commonWeapons/Weapon{blk=%s}/%s" % (blk, f))
            except Exception:
                ov = []
            if ov:
                out[f] = ov
        return out

    def _enabled_mods_of(self, unit):
        """存档 profile 里该车已启用（enabled）的改装件集合；读不到返回 None。"""
        def _from_profile(prof):
            if not isinstance(prof, dict):
                return None
            mods = prof.get("modifications") or {}
            ent = None
            for k in mods.keys():
                if str(k).lower() == str(unit).lower():
                    ent = mods[k]
                    break
            if not isinstance(ent, dict):
                return set()
            return {str(x) for x in (ent.get("enabled") or [])}

        save = None
        try:
            save = self._game_save_dir()
        except Exception:
            save = None
        # ① 优先 sqlite 权威数据（带 mtime/size 缓存）
        try:
            if save is not None:
                db = save / "profile.sqlite3"
                if db.is_file():
                    st = db.stat()
                    ck = getattr(self, "_enabled_mods_cache", None)
                    if ck and ck.get("path") == str(db) and ck.get("mtime") == st.st_mtime \
                            and ck.get("size") == st.st_size:
                        prof = ck["prof"]
                    else:
                        import sqlite3
                        conn = sqlite3.connect(str(db))
                        try:
                            row = conn.execute("SELECT value FROM profile WHERE id=1").fetchone()
                        finally:
                            conn.close()
                        prof = json.loads(row[0]) if row else {}
                        self._enabled_mods_cache = {"path": str(db), "mtime": st.st_mtime,
                                                    "size": st.st_size, "prof": prof}
                    got = _from_profile(prof)
                    if got is not None:
                        return got
        except Exception:
            pass
        # ② 回退 profile.json 快照（sqlite 被游戏占用/权限不可读时）
        try:
            if save is not None:
                jp = save / "profile.json"
                if jp.is_file():
                    doc = json.loads(jp.read_bytes().decode("utf-8-sig"))
                    return _from_profile(doc.get("profile") or doc)
        except Exception:
            pass
        return None

    def _kind_vehicle_bullets(self, ch):
        r"""坦克/舰船「总弹量（携弹量）」：写载具 blk `commonWeapons/Weapon[*]/bullets`。

        游戏读载具 blk 的 bullets；但 `modifications/*/effects/commonWeapons/Weapon[*]/bullets`
        （如虎王 tank_smoke_screen_system_mod=70）会在改装件启用时覆盖它。
        这里走通用引擎：写顶层 + 同步所有命中的 effects 覆写（dropOverrides=True 时删除覆写）。
        """
        if ch.get("bullets") in (None, ""):
            raise KeyError("缺 bullets（总弹量）")
        n = int(float(ch["bullets"]))
        if n < 1 or n > 100000:
            raise KeyError("总弹量不合法（1~100000）：%s" % (ch["bullets"],))
        want_blk = str(ch.get("blk") or "").replace("\\", "/").lower()
        want_trig = str(ch.get("trigger") or "")
        rel, t = self._unit_tree(ch["unit"])
        cw = W.first(t, "commonWeapons")
        if not isinstance(cw, dict):
            raise KeyError("该载具没有 commonWeapons（不是坦克/舰船？飞机请用「武器挂载」页的携弹量）")
        targets = []
        for w in W.all_of(cw, "Weapon"):
            if not isinstance(w, dict) or W.gv(w, "bullets") is None:
                continue
            wb = str(W.gvt(w, "blk") or "").replace("\\", "/").lower()
            trig = str(W.gvt(w, "trigger") or "")
            if want_blk:
                if wb != want_blk:
                    continue
            elif want_trig and trig != want_trig:
                continue
            targets.append((wb, trig))
        if not targets:
            raise KeyError("commonWeapons 里没有匹配的 Weapon 条目（blk=%s trigger=%s）"
                           % (ch.get("blk") or "-", want_trig or "-"))
        drop = bool(ch.get("dropOverrides"))
        wrote, triggers = [], []
        for wb, trig in targets:
            path = "commonWeapons/Weapon{blk=%s}/bullets" % wb
            wrote += self.write_with_effects(t, path, n, drop=drop)
            triggers.append(trig or wb)
        self.aces.put(rel, t)
        # P2-2 反向互校：总携弹 < 首发弹架总数 → 战局会按 bullets 截断
        warnings = []
        st = W.first(t, "ammoStowages")
        if isinstance(st, dict):
            for sk in st.keys():
                sv = W.first(st, str(sk))
                trig = W.gvt(sv, "weaponTrigger")
                if trig and want_trig and trig != want_trig:
                    continue
                grp = W.first(sv, "shells")
                if isinstance(grp, dict) and W.gv(grp, "firstStage"):
                    ready = sum(int(W.gv(W.first(grp, str(pk)), "count") or 0)
                                for pk in grp.keys()
                                if str(pk) not in ("firstStage", "index", "autoLoad",
                                                   "autoloader", "fireEvent",
                                                   "explosionEvent", "wreckedPartId")
                                and isinstance(W.first(grp, str(pk)), dict))
                    if ready > n:
                        warnings.append("首发弹架 %d 发 > 新总弹量 %d：战局按总弹量封顶，"
                                        "可同时把「待发弹药数」降到 ≤ %d" % (ready, n, n))
        out = {"blk": rel, "bullets": n, "mounts": len(targets),
               "triggers": triggers, "wrote": wrote,
               "overridesSynced": [x for x in wrote if x.startswith("effects/")],
               "dropOverrides": drop}
        if warnings:
            out["warnings"] = warnings
        return out

    def _kind_optics(self, ch):
        """炮镜/望远镜放大倍率（FOV 越小倍率越高）。cockpit=炮手镜，commanderView=车长镜。"""
        rel, t = self._unit_tree(ch["unit"])
        wrote = []
        for slot, block_name in (("gunner", "cockpit"), ("commander", "commanderView")):
            zo = ch.get(slot)
            if not isinstance(zo, dict):
                continue
            b = W.first(t, block_name)
            if not isinstance(b, dict):
                continue
            for f, key in (("zoomOutFov", "zoomOutFov"), ("zoomInFov", "zoomInFov")):
                if zo.get(f) not in (None, ""):
                    W.set_float(b, key, float(zo[f]))
                    wrote.append(f"{block_name}/{key}")
        if not wrote:
            raise KeyError("没有可写的炮镜倍率字段")
        self.aces.put(rel, t)
        return {"blk": rel, "wrote": wrote}

    def _kind_transmission(self, ch):
        """传动系统（两层，别混）：

        ① **物理封顶**（顶层 maxFwdSpeed/maxRevSpeed/maxAngSpeed，km/h / °/s）——
           引擎每帧封顶，实测 1384 台里 1324 台都是 75/10/30；**调高不会让车跑更快**。
        ② **真实极速来源**（VehiclePhys/mechanics）：
             v = maxRPM × (2π/60) × driveGearRadius × 3.6 ÷ (档位比 × mainGearRatio × sideGearRatio)
           所以能提速的旋钮是：driveGearRadius ↑ / mainGearRatio ↓ / sideGearRatio ↓ /
           最高前进档比 ↓ / 发动机 maxRPM ↑（「动力」页）。
        本 kind 支持：
          * scalars: maxFwdSpeed / maxRevSpeed / maxAngSpeed
          * mechanics: driveGearRadius / mainGearRatio / sideGearRatio / maxBrakeForce（float）、
            steerType（str：clutch_braking / differential …）
          * gearRatios: 档位比数组（负=倒、0=空、正=前进）
          * **targetFwdSpeed / targetRevSpeed（km/h）→ 反算最高档/倒档的档位比**写进去（推荐用法：
            「我要 105 km/h」而不是自己猜档位比）
        返回 theory（同 `_trans_theory`），让界面能立刻显示"改完理论极速 = X"。
        """
        rel, t = self._unit_tree(ch["unit"])
        mech = W.first(W.first(t, "VehiclePhys"), "mechanics")
        wrote = []
        for f in ("maxFwdSpeed", "maxRevSpeed", "maxAngSpeed"):
            if ch.get(f) not in (None, ""):
                W.set_float(t, f, float(ch[f]))
                wrote.append(f)
        for f in ("driveGearRadius", "mainGearRatio", "sideGearRatio", "maxBrakeForce"):
            if ch.get(f) not in (None, ""):
                if not isinstance(mech, dict):
                    raise KeyError("该载具没有 VehiclePhys/mechanics 块")
                v = float(ch[f])
                if f in ("driveGearRadius", "mainGearRatio", "sideGearRatio") and v <= 0:
                    raise KeyError(f"{f} 必须是正数（当前 {ch[f]}）")
                W.set_float(mech, f, v)
                wrote.append(f)
        if ch.get("steerType") not in (None, ""):
            if not isinstance(mech, dict):
                raise KeyError("该载具没有 VehiclePhys/mechanics 块")
            W.set_str(mech, "steerType", str(ch["steerType"]))
            wrote.append("steerType")
        ratios = ch.get("gearRatios")
        if ratios:
            gr = W.first(mech, "gearRatios") if isinstance(mech, dict) else None
            if not isinstance(gr, dict):
                raise KeyError("该载具没有 VehiclePhys/mechanics/gearRatios 块")
            cur = gr.get(Name.of("ratio"))
            if isinstance(cur, list):
                for i, v in enumerate(ratios):
                    if i < len(cur) and v not in (None, ""):
                        cur[i] = Float(float(v))
                        wrote.append(f"ratio[{i}]")
        # ── 反算：目标极速 → 档位比（用的是"改完这些字段之后"的 rpm/r/main/side）
        th0 = self._trans_theory(t)
        for key, is_rev in (("targetFwdSpeed", False), ("targetRevSpeed", True)):
            if ch.get(key) in (None, ""):
                continue
            target = float(ch[key])
            if target <= 0:
                raise KeyError(f"{key} 必须是正数（当前 {ch[key]}）")
            rpm = th0.get("rpm")
            r = th0.get("driveGearRadius")
            main = th0.get("mainGearRatio") or 1.0
            side = th0.get("sideGearRatio") or 1.0
            if not rpm or not r:
                raise KeyError("这台车缺 maxRPM 或 driveGearRadius，无法按目标极速反算"
                               "（可先手动填 driveGearRadius / 到「动力」页改 maxRPM）")
            k = (2 * 3.141592653589793 / 60) * 3.6
            need = rpm * k * r / target          # = |档位比| × main × side
            ratio_abs = need / (main * side)
            gr = W.first(mech, "gearRatios") if isinstance(mech, dict) else None
            cur = gr.get(Name.of("ratio")) if isinstance(gr, dict) else None
            if not isinstance(cur, list):
                raise KeyError("该载具没有 gearRatios/ratio 列表，无法反算")
            if is_rev:
                idxs = [i for i, x in enumerate(cur) if W.num_plain(x) is not None
                        and float(W.num_plain(x)) < 0]
                if not idxs:
                    raise KeyError("没有倒车档（gearRatios 里没有负值）")
                i = min(idxs, key=lambda j: abs(float(W.num_plain(cur[j]))))  # 最慢倒档→最高速
                cur[i] = Float(-abs(ratio_abs))
                wrote.append(f"ratio[{i}]=-{round(ratio_abs, 4)}（按目标倒车 {target:g} km/h 反算）")
            else:
                idxs = [i for i, x in enumerate(cur) if W.num_plain(x) is not None
                        and float(W.num_plain(x)) > 0]
                if not idxs:
                    raise KeyError("没有前进档（gearRatios 里没有正值）")
                i = min(idxs, key=lambda j: float(W.num_plain(cur[j])))   # 传动比最小 = 最高速档
                cur[i] = Float(abs(ratio_abs))
                wrote.append(f"ratio[{i}]={round(ratio_abs, 4)}（按目标前进 {target:g} km/h 反算）")
        if not wrote:
            raise KeyError("没有可写的传动字段")
        self.aces.put(rel, t)
        theory = self._trans_theory(t)
        out = {"blk": rel, "wrote": wrote, "theory": theory}
        # 提示：物理封顶没动 + 理论极速已超上限 → 仍然跑不到（要让 maxFwdSpeed 一起跟上）
        try:
            cap = W.num_plain(W.gv(t, "maxFwdSpeed"))
            if theory.get("fwdKmh") and cap and theory["fwdKmh"] > cap:
                out["note"] = ("理论极速 %.1f km/h 已超过物理封顶 maxFwdSpeed=%g，游戏里会被封顶卡住："
                               "把「速度上限」一起改成 ≥ %.1f 才真能跑到"
                               % (theory["fwdKmh"], cap, theory["fwdKmh"]))
        except Exception:
            pass
        return out

    def _kind_air_simple(self, ch):
        """气动简易模式：4 个滑块（机动性/稳定性/极速/机体强度）→ 多字段联动写入。

        payload: {kind:"air_simple", unit, dryRun?:bool,
                  params:{maneuver,stability,speed,strength}}
        dryRun=true 时只返回预览（不写内存）。
        """
        unit = str(ch.get("unit") or "")
        fm_rel, tried = self.air_fm_rel(unit)
        if not fm_rel:
            raise KeyError("找不到该机的气动模型（%s）：试过 %s" % (unit, "、".join(tried or [])))
        fm = self.aces.load(fm_rel)
        urel, ut = self._unit_tree(unit)
        dry = bool(ch.get("dryRun"))
        r = DEV.apply_air_simple(fm, ut, ch.get("params") or {}, dry_run=dry)
        if not dry:
            self.aces.put(fm_rel, fm)
            self.aces.put(urel, ut)
        return {"blk": urel, "fmBlk": fm_rel, "dryRun": dry, **r}

    def _kind_air_part(self, ch):
        """飞机 DamageParts 部件级：hp / genericDamageMult / fireProtectionHp。
        只改该机自己的 blk（gamedata/flightmodels/<unit>.blk）。"""
        rel, t = self._unit_tree(ch["unit"])
        dmg = W.first(t, "DamageParts")
        g = W.first(dmg, ch["group"])
        if not isinstance(g, dict):
            raise KeyError(f"分组不存在 {ch['group']}")
        p = W.first(g, ch["name"])
        if not isinstance(p, dict):
            raise KeyError(f"部件不存在 {ch['group']}/{ch['name']}")
        wrote = []
        for f in W.AIR_PART_FIELDS:
            if ch.get(f) not in (None, ""):
                W.set_float(p, f, float(ch[f]))
                wrote.append(f)
        # 装甲类（字符串）：翼梁/钢索等结构件在某些机型上带 armorClass 覆盖
        if ch.get("armorClass") not in (None, ""):
            W.set_str(p, "armorClass", str(ch["armorClass"]))
            wrote.append("armorClass")
        self.aces.put(rel, t)
        return {"blk": rel, "wrote": wrote}

    def _kind_armorclass_mix(self, ch):
        """复合材质（armorclasses.blk 里没有 armorThickness/armorThrough、只有成分比例的类，
        如 `c_dural3 = {dural:0.9, dural3:0.1}`）的成分比例可调。

        payload: {name:"c_dural3", mix:{"dural":"0.9","dural3":"0.1"}}
        ⚠ 等效厚度是**按这些比例合成的**：改比例会直接改变抗穿/等效换算（不是改显示值）。
        **全局生效**：所有用该复合材质的飞机/载具一起变。只写真实存在的成分键（不新建）。
        """
        name = str(ch.get("name") or "").strip()
        if not name:
            raise KeyError("缺复合材质名")
        rel = self.aces.resolve(W.AIR_ARMORCLASS)
        if not rel:
            raise KeyError(f"找不到 {W.AIR_ARMORCLASS}")
        ac = self.aces.load(rel)
        node = W.first(ac, name)
        if not isinstance(node, dict):
            raise KeyError(f"材质库没有 {name}")
        wrote, skipped = [], []
        for comp, raw in (ch.get("mix") or {}).items():
            if raw in (None, ""):
                continue
            try:
                v = float(raw)
            except Exception:
                raise KeyError("%s.%s 不是有效数字：%s" % (name, comp, raw))
            if v <= 0 or v > 100:
                raise KeyError("%s.%s 超出合理范围 0~100：%s" % (name, comp, raw))
            if W.first(node, comp) is None:
                skipped.append(str(comp))      # 不新建成分键（会破坏等效合成）
                continue
            W.set_float(node, comp, v)
            wrote.append("%s=%s" % (comp, v))
        if not wrote:
            raise KeyError("没有可写的成分（成分键必须已存在：%s）" % ("、".join(skipped) or "mix 为空"))
        self.aces.put(rel, ac)
        return {"blk": rel, "name": name, "wrote": wrote, "skipped": skipped, "global": True}

    def _kind_air_material(self, ch):
        """改 armorclasses.blk 里某个材质类（全局库！改一处影响所有用该材质的飞机）。"""
        ac_rel = self.aces.resolve(W.AIR_ARMORCLASS)
        if not ac_rel:
            raise KeyError(f"找不到 {W.AIR_ARMORCLASS}")
        ac = self.aces.load(ac_rel)
        fields = {f: ch.get(f) for f in W.ARMORCLASS_FIELDS if ch.get(f) not in (None, "")}
        n = W.air_material_apply(ac, ch["material"], fields)
        self.aces.put(ac_rel, ac)
        return {"blk": ac_rel, "material": ch["material"], "wrote": n, "global": True}

    def _kind_air_aero(self, ch):
        """改 fm blk 的气动字段。两套方言共用这一个变更类型（沿用前端 data-aa 通道）：
        旧格式 top/areas/focus/aerodynamics/stab/fin/fuselage；
        新格式 wing/wingAreas/wingArm/fusplane*/horstab*/verstab*/ailerons/elevator/rudder。"""
        rel, fm_tried = self.air_fm_rel(ch["unit"])
        if not rel:
            raise KeyError(f"找不到气动模型（{ch['unit']}）：试过 "
                           + "、".join(fm_tried))
        fm = self.aces.load(rel)
        buckets = {k: ch.get(k) for k in W.air_aero_bucket_names()}
        n = W.set_air_aero(fm, buckets)
        if not n:
            raise KeyError("气动字段没有可写项（data-aa 字段名不匹配或未传）")
        self.aces.put(rel, fm)
        return {"blk": rel, "wrote": n, "dialect": ch.get("dialect")}

    def _kind_loadout_limit(self, ch):
        """飞机「最大挂载重量」：机体 blk 顶层 WeaponSlots/maxloadMass（及左/右控制台上限）。

        实测字段（f_15e / f_16c_block_50 / su_25）：
          WeaponSlots/maxloadMass                = 总挂载重量上限（kg）
          WeaponSlots/maxloadMassLeftConsoles    = 左侧控制台挂载上限
          WeaponSlots/maxloadMassRightConsoles   = 右侧控制台挂载上限
        游戏内自定义挂载的「超重」校验（lang/menu.csv weapons/pylonsWeightSummaryOverload）用的就是这些值。
        """
        rel, t = self._unit_tree(ch["unit"])
        ws = W.first(t, "WeaponSlots")
        if not isinstance(ws, dict):
            raise KeyError("该机没有 WeaponSlots（不是可挂载飞机？）")
        wrote = []
        for f in ("maxloadMass", "maxloadMassLeftConsoles", "maxloadMassRightConsoles"):
            v = ch.get(f)
            if v in (None, ""):
                continue
            try:
                n = int(float(v))
            except (TypeError, ValueError):
                raise KeyError("%s 不是数字：%s" % (f, v))
            if n < 0 or n > 1_000_000:
                raise KeyError("%s 超出合理范围（0~1000000 kg）：%s" % (f, v))
            W.set_float(ws, f, float(n))
            wrote.append("%s=%d" % (f, n))
        if not wrote:
            raise KeyError("没有要写的挂载重量上限")
        self.aces.put(rel, t)
        return {"blk": rel, "wrote": wrote}

    def _kind_air_fuel(self, ch):
        """出击油量（起飞油量）：fm blk Mass 块 MaxFuelMass0 + Parts/tankN_capacity。
        只改本机自己的气动模型 blk（fmFile 指向的那份，非全局）。"""
        rel, fm_tried = self.air_fm_rel(ch["unit"])
        if not rel:
            raise KeyError(f"找不到气动模型（{ch['unit']}）：试过 "
                           + "、".join(fm_tried))
        fm = self.aces.load(rel)
        n = W.set_air_fuel(fm, ch.get("fuel") or {})
        self.aces.put(rel, fm)
        return {"blk": rel, "wrote": n}

    def _kind_unset_leaf(self, ch):
        """删除一个标量叶子（原地 pop）。只用于「工具写进去、原厂没有」的字段。

        payload: {kind:"unset_leaf", blk:"<炮文件>", path:"155mm_M107_HE/bullet/recoilMultiplier"}
        安全约束：路径逐段存在才删；任一段不是 dict 直接报错；只删单值标量，
        目标若是块节点或多值列表一律拒绝，避免误删整段。
        """
        rel, gun = self._gun(ch["blk"])
        twins = self._twin_weapon_rels(rel)
        segs = [s for s in str(ch.get("path") or "").replace("\\", "/").split("/") if s]
        if not segs:
            raise KeyError("unset_leaf 缺 path（斜杠分隔的成员内相对路径）")
        leaf = segs[-1]

        def _parent(tree):
            node = tree
            for s in segs[:-1]:
                nxt = W.first(node, s)
                if not isinstance(nxt, dict):
                    return None
                node = nxt
            return node

        def _unset(tree):
            p = _parent(tree)
            if p is None:
                return None
            vals = p.get(Name.of(leaf))
            if vals is None:
                return None
            if not isinstance(vals, (list, tuple)):
                vals = [vals]
            if len(vals) > 1:
                raise KeyError("拒绝删除多值列表（会清空整段）：" + ch["path"])
            if vals and isinstance(vals[0], dict):
                raise KeyError("拒绝删除块节点（只能删标量叶子）：" + ch["path"])
            p.pop(Name.of(leaf), None)
            return True

        removed = _unset(gun)
        self.aces.put(rel, gun)
        tw = self._mirror_weapon_edit(twins, _unset, None, "unset_leaf")
        out = {"blk": rel, "unset": ch["path"]}
        if removed is None:
            out["nochange"] = True
        if tw:
            out["twins"] = tw
        return out

    def _kind_bullet(self, ch):
        """改一发弹的字段（装药/初速/质量/口径/Cx/破片/hitpower/德马尔系数）。
        字节等价的孪生武器文件（同名 _default 与异名同内容）一起写，否则「改了不生效」。"""
        rel, gun = self._gun(ch["blk"])
        twins = self._twin_weapon_rels(rel)
        belt = self._belt(gun, ch["belt"])
        idx = int(ch["index"])
        n_bul = len(belt["bullets"])
        if idx < 0 or idx >= n_bul:
            # 负数以前会被 Python 负索引静默接受（改到最后一发）→ 必须显式拒。
            # 报错带上「哪个炮 / 哪条弹链 / 要第几发 / 实际几发」：A-10 这类反馈里只看到
            # 「弹序号越界」根本没法定位，八成是页面里的弹链数据过期（增删弹/装机后没刷新）。
            raise KeyError(
                "弹序号越界：%s 弹链「%s」请求第 %d 发，但该弹链只有 %d 发弹"
                "（界面数据可能已过期：刷新页面后重试）"
                % (rel.split("/")[-1], ch["belt"], idx, n_bul))
        W.set_bullet(belt["bullets"][idx], fields=ch.get("fields"),
                     shatter=ch.get("shatter"), hitpower=ch.get("hitpower"),
                     kinetic=ch.get("kinetic"))
        self.aces.put(rel, gun)

        def _mirror(t, _p):
            bl = self._belt_bullets_of(t, ch["belt"])
            if bl is None or idx >= len(bl):
                return None
            return W.set_bullet(bl[idx], fields=ch.get("fields"), shatter=ch.get("shatter"),
                                hitpower=ch.get("hitpower"), kinetic=ch.get("kinetic"))

        tw = self._mirror_weapon_edit(twins, _mirror, None, "bullet")
        out = {"blk": rel, "belt": ch["belt"], "index": idx}
        if tw:
            out["twins"] = tw
        return out

    def _dart_active(self, unit, belt_id):
        """这发钢针在本车游戏里是否真的可用：默认弹链，或 wpcost 登记了该弹链对应的改装件。

        返回 True / False / None（None = 判断不了，比如没给 unit / 本车没有 wpcost）。
        这是「改了不生效」的根治点：共享炮文件里常有多条**同名**钢针弹链，只有
        wpcost/config/modifications 登记过的那条才会进游戏弹药列表，改另一条等于没改。
        """
        if not unit or not belt_id:
            return None
        if str(belt_id) == "<default>":
            return True                 # 顶层默认弹链 = 主弹种，游戏一定会加载
        wkey = self.wpcost_key(unit)
        if not wkey:
            return None
        try:
            wc = self.char.load(W.WPC)
            node = W.first(wc, wkey)
            mods = W.first(node, "modifications")
            if not isinstance(mods, dict):
                return False
            keys = list(self._ammo_def_map()["belt2keys"].get(str(belt_id), []))
            if str(belt_id) not in keys:
                keys.append(str(belt_id))
            return any(W.first(mods, k) is not None for k in keys)
        except Exception:
            return None

    def _dart_inactive_msg(self, unit, gun, belt_id, bn):
        """「这发弹游戏里不会用」的报错文案：指出同名牌里真正已登记的那一发。"""
        name = W.gvt(bn, "bulletName") or ""
        alt = []
        for b in W.gun_belts(gun):
            if str(b["id"]) == str(belt_id):
                continue
            if not any((W.gvt(x, "bulletName") or "") == name for x in b["bullets"]):
                continue
            if self._dart_active(unit, b["id"]) is True:
                alt.append(str(b["id"]))
        msg = (f"这发钢针所在的弹链「{belt_id}」没有登记进本车 wpcost 弹药表，"
               f"游戏里根本不会出现 —— 改了也不会生效。")
        if alt:
            msg += " 游戏里真正在用的同名钢针在弹链「" + "、".join(alt) + "」，请改那一发。"
        else:
            msg += "（可以到「弹药」页把这发弹加入本车后再改。）"
        return msg

    def _kind_dart_pen(self, ch):
        """钢针（APFSDS）穿深写回：只写 Lanz-Odermatt 分支的弹，绝不补写 demarre*。

        payload: {unit, blk, belt?, index?, weight?, workingLength?, damageCaliber?,
                  density?, material?, speed?, allowInactive?}
        真实写点（注意 damageCaliber 在 bullet 顶层，**不在** damage/ 下）：
          - bullet/damage/kinetic/lanzOdermattWorkingLength  （L，mm，主旋钮）
          - bullet/damage/kinetic/lanzOdermattDensity        （ρp，kg/m³，只取标准密度）
          - bullet/damage/kinetic/lanzOdermattMaterial       （tungsten / depletedUranium / steel）
          - bullet/speed                                     （初速，m/s）
          - bullet/damageCaliber + bullet/ballisticCaliber   （杆径 D，m；钢针上两者恒等，必须同步）
        LO 公式里 **没有质量项**：mass / caliber（火炮口径）不参与，刻意不动；
        但 **damageCaliber（杆径）参与** —— 它就是 L/D 里的 D，改它会改变 FirstChunk。
        所有字段先解析、硬校验（范围 + L/D 组合）通过后才写；越界直接报错，绝不半写。
        只允许改「游戏里真的会出现」的弹链（默认弹链或 wpcost 已登记），否则改了不生效。
        """
        rel, gun = self._gun(ch["blk"])
        # ── 0) 定位目标 bullet + 弹链 id
        if ch.get("belt"):
            belt_id = str(ch["belt"])
            belt = self._belt(gun, belt_id)
            idx = int(ch.get("index") or 0)
            n_bul = len(belt["bullets"])
            if idx < 0 or idx >= n_bul:
                raise KeyError(
                    "弹序号越界：%s 弹链「%s」请求第 %d 发，但该弹链只有 %d 发弹"
                    "（界面数据可能已过期：刷新页面后重试）"
                    % (rel.split("/")[-1], belt_id, idx, n_bul))
            bn = belt["bullets"][idx]
        else:
            weight = str(ch.get("weight") or "bullet").strip()
            segs = [s.strip() for s in weight.split("/") if s.strip()]
            belt_id = "<default>" if len(segs) <= 1 else segs[0]
            node = gun
            for seg in segs:
                node = W.first(node, seg)
                if not isinstance(node, dict):
                    raise KeyError(f"找不到 bullet 节点：{weight}")
            bn = node
        if not isinstance(bn, dict):
            raise KeyError("目标不是 bullet 节点")
        dmg = W.first(bn, "damage")
        kin = W.first(dmg, "kinetic") if isinstance(dmg, dict) else None
        if not isinstance(kin, dict) or W.first(kin, "lanzOdermattWorkingLength") is None:
            raise KeyError("这一发没有 lanzOdermatt* 字段（不是钢针 / 引擎走德马尔分支），拒绝写入")
        # ── 1) 「游戏里会不会用这发弹」——改死弹链是玩家反馈「不生效」的根因
        active = self._dart_active(ch.get("unit"), belt_id)
        if active is False and not ch.get("allowInactive"):
            raise ValueError(self._dart_inactive_msg(ch.get("unit"), gun, belt_id, bn))
        # ── 2) 解析 + 硬校验（全部通过才写，任何一项越界就整体拒绝）
        def _num(key, cn):
            raw = ch.get(key)
            if raw in (None, ""):
                return None
            try:
                return float(raw)
            except (TypeError, ValueError):
                raise ValueError(f"{cn} 不是有效数值：{raw!r}")
        cur_L = W.num_plain(W.gv(kin, "lanzOdermattWorkingLength"))
        cur_rho = W.num_plain(W.gv(kin, "lanzOdermattDensity"))
        cur_mat = W.gvt(kin, "lanzOdermattMaterial") or ""
        cur_v = W.num_plain(W.gv(bn, "speed"))
        cur_dc = W.num_plain(W.gv(bn, "damageCaliber"))
        cur_Dmm = float(cur_dc) * 1000.0 if isinstance(cur_dc, (int, float)) else None
        mat = str(ch.get("material") or "").strip()
        if mat and mat not in LO_MATERIAL_DENSITY:
            raise ValueError("材质只能是 " + " / ".join(LO_MATERIAL_DENSITY) + f"（收到 {mat}）")
        L = _num("workingLength", "工作长度")
        if L is not None and not (LO_WL_MIN <= L <= LO_WL_MAX):
            raise ValueError(f"工作杆长 {L:g} mm 超出安全范围 {LO_WL_MIN:g}~{LO_WL_MAX:g}"
                             f"（库内实测 100~685；改太大游戏内会异常）")
        Dmm = _num("damageCaliber", "杆径")
        if Dmm is not None and not (LO_D_MIN_MM <= Dmm <= LO_D_MAX_MM):
            raise ValueError(f"杆径 {Dmm:g} mm 超出安全范围 {LO_D_MIN_MM:g}~{LO_D_MAX_MM:g}"
                             f"（库内实测 9~44）")
        bore = W.num_plain(W.gv(bn, "caliber"))
        if (Dmm is not None and isinstance(bore, (int, float)) and bore > 0
                and Dmm > float(bore) * 1000.0):
            raise ValueError(f"杆径 {Dmm:g} mm 不能大于火炮口径 {float(bore) * 1000:g} mm")
        v = _num("speed", "初速")
        if v is not None and not (LO_SPEED_MIN <= v <= LO_SPEED_MAX):
            raise ValueError(f"初速 {v:g} m/s 超出安全范围 {LO_SPEED_MIN:g}~{LO_SPEED_MAX:g}"
                             f"（库内实测 1385~1980；太快会让弹道/物理算异常甚至闪退）")
        # 密度：没改就原样允许（兼容库外 17550 这类现成值）；改了只能是三档标准值且与材质一致
        rho = _num("density", "密度")
        rho_changed = (rho is not None and not (
            isinstance(cur_rho, (int, float)) and abs(rho - float(cur_rho)) < 1e-6))
        if rho_changed and not any(abs(rho - x) < 1e-6 for x in LO_DENSITY_STANDARD):
            raise ValueError("密度只能填标准值 7760（钢）/ 17500（钨）/ 18600（贫铀）"
                             "—— 非标准密度在游戏里没有意义")
        if rho_changed and mat and abs(rho - LO_MATERIAL_DENSITY[mat]) > 1e-6:
            raise ValueError("密度与材质不匹配：钢 7760 / 钨 17500 / 贫铀 18600")
        # 材质切换 → 密度自动跟随标准值（前端已联动；后端再兜一次，保证不自洽数据进不了包）
        if mat and mat != cur_mat and not rho_changed:
            rho = LO_MATERIAL_DENSITY[mat]
            rho_changed = True
        # L/D 组合硬校验（用「这次之后」的最终 L / D）
        final_L = L if L is not None else cur_L
        final_D = Dmm if Dmm is not None else cur_Dmm
        if (isinstance(final_L, (int, float)) and isinstance(final_D, (int, float))
                and float(final_L) > 0 and float(final_D) > 0):
            ld = float(final_L) / float(final_D)
            if not (LO_LD_MIN <= ld <= LO_LD_MAX):
                raise ValueError(f"长径比 L/D = {ld:.1f} 超出安全范围 {LO_LD_MIN:g}~{LO_LD_MAX:g}"
                                 f"（L={final_L:g}mm / D={final_D:g}mm；库内实测约 9~30）")
        if mat is None and rho is None and L is None and Dmm is None and v is None:
            raise KeyError("没有任何可写字段（workingLength / damageCaliber / density / material / speed 全为空）")
        # ── 3) 只写「真的变了」的字段（避免无谓地重写整段数据）
        wrote = []
        if mat and mat != cur_mat:
            W.set_str(kin, "lanzOdermattMaterial", mat)
            wrote.append(f"material={mat}")
            has_bhn = W.first(kin, "lanzOdermattBrinellHardnessNumber") is not None
            # 钢杆才写布氏硬度（全库 9 条 steel 全部 BHN=500；钨/铀杆不该有该字段）
            if mat == "steel" and not has_bhn:
                W.set_float(kin, "lanzOdermattBrinellHardnessNumber", 500.0)
                wrote.append("brinell=500")
            elif mat != "steel" and has_bhn:
                # 从钢切回钨/铀：把钢杆专用的 BHN 删掉，避免留下「钨杆带 BHN」的不自洽数据
                kin.pop(Name.of("lanzOdermattBrinellHardnessNumber"), None)
                wrote.append("brinell=removed")
        if rho is not None and rho_changed:
            W.set_float(kin, "lanzOdermattDensity", rho)
            wrote.append(f"density={rho:g}")
        if L is not None and (not isinstance(cur_L, (int, float)) or abs(L - float(cur_L)) > 1e-6):
            W.set_float(kin, "lanzOdermattWorkingLength", L)
            wrote.append(f"workingLength={L:g}")
        if Dmm is not None and (cur_Dmm is None or abs(Dmm - cur_Dmm) > 1e-6):
            Dm = Dmm / 1000.0
            W.set_float(bn, "damageCaliber", Dm)
            W.set_float(bn, "ballisticCaliber", Dm)      # 钢针上两者恒等，不同步会让弹道口径对不上
            wrote.append(f"damageCaliber={Dmm:g}mm")
        if v is not None and (not isinstance(cur_v, (int, float)) or abs(v - float(cur_v)) > 1e-6):
            W.set_float(bn, "speed", v)
            wrote.append(f"speed={v:g}")
        # ---- 孪生镜像：字节等价的武器文件（同名 _default / 异名同内容）一起写，
        #      否则游戏挑到另一份文件时「改了不生效」（同 rocket/bomb 的处理）。
        def _mirror(t, _p):
            if ch.get("belt"):
                tbl = self._belt_bullets_of(t, belt_id)
                if tbl is None or idx >= len(tbl):
                    return None
                tbn = tbl[idx]
            else:
                tnode = t
                for seg in segs:
                    tnode = W.first(tnode, seg)
                    if not isinstance(tnode, dict):
                        return None
                tbn = tnode
            tdmg = W.first(tbn, "damage")
            tkin = W.first(tdmg, "kinetic") if isinstance(tdmg, dict) else None
            if not isinstance(tkin, dict) or W.first(tkin, "lanzOdermattWorkingLength") is None:
                return None
            hit = 0
            try:
                for w in wrote:
                    if w.startswith("material="):
                        W.set_str(tkin, "lanzOdermattMaterial", mat)
                        hit += 1
                    elif w.startswith("brinell=500"):
                        W.set_float(tkin, "lanzOdermattBrinellHardnessNumber", 500.0)
                        hit += 1
                    elif w.startswith("brinell=removed"):
                        tkin.pop(Name.of("lanzOdermattBrinellHardnessNumber"), None)
                        hit += 1
                    elif w.startswith("density="):
                        W.set_float(tkin, "lanzOdermattDensity", rho)
                        hit += 1
                    elif w.startswith("workingLength="):
                        W.set_float(tkin, "lanzOdermattWorkingLength", L)
                        hit += 1
                    elif w.startswith("damageCaliber="):
                        W.set_float(tbn, "damageCaliber", Dmm / 1000.0)
                        W.set_float(tbn, "ballisticCaliber", Dmm / 1000.0)
                        hit += 1
                    elif w.startswith("speed="):
                        W.set_float(tbn, "speed", v)
                        hit += 1
            except Exception:
                return None
            return hit or None

        _tw = self._mirror_weapon_edit(self._twin_weapon_rels(rel), _mirror, None, "dart_pen")
        if not wrote:
            # 幂等：数值与当前完全一致 → 不算失败，前端提示「没有变化」即可
            return {"blk": rel, "belt": belt_id, "wrote": [], "nochange": True,
                    "active": active, "dart": self._dart_info(bn)}
        self.aces.put(rel, gun)
        _out = {"blk": rel, "belt": belt_id, "wrote": wrote, "active": active,
                "dart": self._dart_info(bn)}
        if _tw:
            _out["twins"] = _tw
        return _out

    def _kind_bullet_mult(self, ch):
        """整条弹链（或整门炮）按倍数放大：装药 / mass / 破片 countPortion。孪生文件一起改。"""
        rel, gun = self._gun(ch["blk"])
        twins = self._twin_weapon_rels(rel)
        belts = W.gun_belts(gun)
        if ch.get("belt") and ch["belt"] != "*":
            belts = [self._belt(gun, ch["belt"])]
        f_expl = float(ch.get("explosiveMassFactor") or 1)
        f_mass = float(ch.get("massFactor") or 1)
        f_cp = float(ch.get("countPortionFactor") or 1)
        f_hp = float(ch.get("hitpowerFactor") or 1)
        n = 0
        for b in belts:
            for bn in b["bullets"]:
                if f_expl != 1:
                    cur = W.gv(bn, "explosiveMass")
                    if cur is not None:
                        W.set_float(bn, "explosiveMass", float(cur) * f_expl)
                        n += 1
                if f_mass != 1:
                    cur = W.gv(bn, "mass")
                    if cur is not None:
                        W.set_float(bn, "mass", float(cur) * f_mass)
                if f_cp != 1:
                    dmg, _p = W._damage_root(bn)
                    sh = W.first(dmg, "shatter") if dmg is not None else None
                    if isinstance(sh, dict):
                        cur = W.gv(sh, "countPortion")
                        if cur is not None:
                            W.set_float(sh, "countPortion", float(cur) * f_cp)
                if f_hp != 1:
                    hp = W.first(bn, "hitpower")
                    if isinstance(hp, dict):
                        for k in hp.keys():
                            v = W.first(hp, k)
                            xy = W.vec2_list(v)
                            if xy and len(xy) == 2:
                                W.set_vec2(hp, str(k), xy[0] * f_hp, xy[1])
        self.aces.put(rel, gun)

        def _mirror(t, _p):
            tb = W.gun_belts(t)
            if ch.get("belt") and ch["belt"] != "*":
                tb = [b for b in tb if b["id"] == ch["belt"]]
            hit = 0
            for b in tb:
                for bn in b["bullets"]:
                    if f_expl != 1:
                        cur = W.gv(bn, "explosiveMass")
                        if cur is not None:
                            W.set_float(bn, "explosiveMass", float(cur) * f_expl)
                            hit += 1
                    if f_mass != 1:
                        cur = W.gv(bn, "mass")
                        if cur is not None:
                            W.set_float(bn, "mass", float(cur) * f_mass)
                    if f_cp != 1:
                        dmg, _q = W._damage_root(bn)
                        sh = W.first(dmg, "shatter") if dmg is not None else None
                        if isinstance(sh, dict):
                            cur = W.gv(sh, "countPortion")
                            if cur is not None:
                                W.set_float(sh, "countPortion", float(cur) * f_cp)
                    if f_hp != 1:
                        hp = W.first(bn, "hitpower")
                        if isinstance(hp, dict):
                            for k in hp.keys():
                                xy = W.vec2_list(W.first(hp, k))
                                if xy and len(xy) == 2:
                                    W.set_vec2(hp, str(k), xy[0] * f_hp, xy[1])
            return hit or True

        tw = self._mirror_weapon_edit(twins, _mirror, None, "bullet_mult")
        out = {"blk": rel, "belts": len(belts), "touched": n}
        if tw:
            out["twins"] = tw
        return out

    def _sync_belt_ammo_count(self, unit, belt_id, count):
        """把「这条弹链每种弹能带几发」同步到本车 wpcost（游戏内弹药列表/携弹数读的是这里）。

        游戏里弹药行 = char:wpcost/<本车>/modifications/<弹种改装键>，显示/可用数量用
        `ammoCount`（每次购买/装填发数）与 `maxCount`（补给上限）。只改炮文件的弹链弹数
        **不会**改这里 → 用户会看到「改完弹链游戏里没变化」。
        """
        try:
            wkey = self.wpcost_key(unit)
            if not wkey:
                return {"ok": False, "error": "本车不在 wpcost"}
            dmap = self._ammo_def_map()
            keys = [str(x) for x in (dmap["belt2keys"].get(str(belt_id)) or [])]
            if not keys:
                keys = [str(belt_id)]
            wc = self.char.load(W.WPC)
            u = W.first(wc, wkey)
            mods = W.first(u, "modifications")
            if not isinstance(mods, dict):
                return {"ok": False, "error": "本车 wpcost 没有 modifications"}
            n = 0
            for k in keys:
                e = W.first(mods, k)
                if not isinstance(e, dict):
                    continue
                W.set_int(e, "ammoCount", int(count))
                mc = W.num_plain(W.gv(e, "maxCount"))
                if mc is not None and int(count) > mc:
                    W.set_int(e, "maxCount", int(count))
                n += 1
            if n:
                self.char.put(W.WPC, wc)
            return {"ok": bool(n), "wpcostKey": wkey, "keys": keys[:8], "updated": n}
        except Exception as e:
            return {"ok": False, "error": str(e)[:200]}

    def _kind_belt_mag(self, ch):
        """弹夹长度（机枪/机炮都走这里，但**两类炮的容量字段不是同一个**）：

        * **有 bulletCount 的弹链**（机炮/火炮，如 155mm、GAU-8）：每发 `bulletCount` = 该弹位装几发，
          弹链容量 = 各发之和 → 写 `bulletCount`。
        * **没有 bulletCount 的弹链**（车载/航空机枪，如 7.62mm DT：子弹节点的 bulletCount 全是
          null）：引擎读的是 **炮/section 上的 `bulletsCartridge`**（一个弹匣/一条弹链装几发）。
          以前这里照样去写 `bulletCount`（**新建一个引擎不读的叶子**）→ 玩家把「弹巢容量」改到 300+，
          游戏里还是原来的 63/75 发（P1，网友反馈）。

        所以：**MG 型弹链把传入的 bulletCount 自动落到 bulletsCartridge**，并在返回里说明写了哪个字段
        （`field` / `note`），前端据此提示，避免"和改总备弹量一样白改"的错觉。
        孪生武器文件一起改。
        """
        rel, gun = self._gun(ch["blk"])
        twins = self._twin_weapon_rels(rel)
        belt = self._belt(gun, ch["belt"])
        bullets = belt["bullets"] or []
        mg_style = bool(bullets) and all(W.num_plain(W.gv(b, "bulletCount")) is None for b in bullets)
        wrote, field_written = [], None

        def _write_cartridge(node, val):
            W.set_int(node, "bulletsCartridge", int(float(val)))

        if ch.get("bulletCount") not in (None, ""):
            cnt = int(float(ch["bulletCount"]))
            if mg_style:
                # 机枪：容量在 gun（默认弹链）或 section 节点上
                _write_cartridge(belt["node"] if belt["kind"] == "section" else gun, cnt)
                field_written = "bulletsCartridge"
                wrote.append("bulletsCartridge=%d（机枪：弹匣/弹链长度）" % cnt)
            else:
                for bn in bullets:
                    W.set_int(bn, "bulletCount", cnt)
                field_written = "bulletCount"
                wrote.append(f"bulletCount={ch['bulletCount']}×{len(bullets)}")
        if ch.get("bulletsCartridge") not in (None, ""):
            _write_cartridge(belt["node"] if belt["kind"] == "section" else gun,
                             ch["bulletsCartridge"])
            field_written = field_written or "bulletsCartridge"
            wrote.append(f"bulletsCartridge={ch['bulletsCartridge']}")
        if ch.get("bullets") not in (None, "") and ch.get("unit") is None:
            # 炮/枪顶层总备弹（不传 unit 时只改文件，不动载具携弹量）
            W.set_int(gun, "bullets", int(float(ch["bullets"])))
            wrote.append(f"bullets={ch['bullets']}")
        self.aces.put(rel, gun)
        # ② 游戏内「这条弹链每种弹几发」读的是 wpcost 的 ammoCount/maxCount：
        #   只改炮文件的弹链弹数 → 进游戏看不到变化（用户报的"改完弹链不显示"）。
        #   前端带 unit + syncWpcost 时，把新数量同步进本车 wpcost 对应弹种条目。
        _wsync = None
        if ch.get("unit") and ch.get("syncWpcost") is not False:
            _cnt = ch.get("bulletCount")
            if _cnt in (None, ""):
                _cnt = ch.get("bulletsCartridge")
            if _cnt not in (None, ""):
                _wsync = self._sync_belt_ammo_count(ch["unit"], belt["id"], int(float(_cnt)))
                if isinstance(_wsync, dict) and _wsync.get("ok"):
                    wrote.append("wpcost ammoCount 已同步（%d 项）" % _wsync.get("updated", 0))

        def _mirror(t, _p):
            tb = next((b for b in W.gun_belts(t) if b["id"] == ch["belt"]), None)
            if tb is None:
                return None
            tbl = tb["bullets"] or []
            tmg = bool(tbl) and all(W.num_plain(W.gv(b, "bulletCount")) is None for b in tbl)
            if ch.get("bulletCount") not in (None, ""):
                if tmg:
                    W.set_int(tb["node"] if tb["kind"] == "section" else t,
                              "bulletsCartridge", int(float(ch["bulletCount"])))
                else:
                    for bn in tbl:
                        W.set_int(bn, "bulletCount", int(float(ch["bulletCount"])))
            if ch.get("bulletsCartridge") not in (None, ""):
                W.set_int(tb["node"] if tb["kind"] == "section" else t,
                          "bulletsCartridge", int(float(ch["bulletsCartridge"])))
            if ch.get("bullets") not in (None, "") and ch.get("unit") is None:
                W.set_int(t, "bullets", int(float(ch["bullets"])))
            return True

        tw = self._mirror_weapon_edit(twins, _mirror, None, "belt_mag")
        out = {"blk": rel, "belt": belt["id"], "wrote": wrote,
               "field": field_written, "mgStyle": mg_style}
        if mg_style and field_written == "bulletsCartridge":
            out["note"] = ("机枪没有单发 bulletCount：弹匣长度写在 bulletsCartridge 上"
                           "（总备弹在炮顶层 bullets / 载具 commonWeapons/Weapon/bullets）")
        if tw:
            out["twins"] = tw
        return out

    def _kind_preset_group_link(self, ch):
        """把某个挂点上刚挂上的 WeaponPreset 加进指定「预设编组」。

        综合图的行/格子读的是编组定义文件 gamedata/flightModels/weaponPresets/<group>.blk
        里的 Weapon{slot, preset} 列表；只改 wpcost 的 custom_presets 不会生成条目 ——
        所以「加了挂架/弹药但格子里还是空」的根因就在这。
        """
        group = str(ch.get("group") or "").strip()
        preset_name = str(ch.get("preset") or "").strip()
        slot_index = ch.get("slot")
        if not group or not preset_name:
            raise KeyError("缺 group / preset")
        rel = self.aces.resolve("gamedata/flightModels/weaponPresets/%s.blk" % group)
        if not rel:
            raise KeyError("找不到预设编组文件：%s" % group)
        tree = self.aces.load(rel)
        for w in W.all_of(tree, "Weapon"):
            if isinstance(w, dict) and (W.gvt(w, "preset") or "").strip() == preset_name:
                return {"group": group, "preset": preset_name, "added": False}
        tmpl = None
        for w in W.all_of(tree, "Weapon"):
            if not isinstance(w, dict):
                continue
            if slot_index is not None and W.num_plain(W.gv(w, "slot")) == int(slot_index):
                tmpl = w
                break
        if tmpl is None:
            for w in W.all_of(tree, "Weapon"):
                if isinstance(w, dict):
                    tmpl = w
                    break
        # 铁律：新块必须用 DictSection，不能用裸 {}（裸 dict 序列化时整块被静默丢弃 → roundtrip 拒装机）
        node = W.copy.deepcopy(tmpl) if tmpl is not None else W.DictSection()
        for _bad in ("blk", "emitter", "trigger", "bullets"):
            try:
                node.pop(Name.of(_bad), None)
            except Exception:
                pass
        if slot_index is not None:
            try:
                W.set_int(node, "slot", int(slot_index))
            except Exception:
                pass
        W.set_str(node, "preset", preset_name)
        key = Name.of("Weapon")
        cur = list(tree.get(key) or [])
        tree[key] = cur + [node]
        self.aces.put(rel, tree)
        return {"group": group, "preset": preset_name, "slot": slot_index, "added": True}

    def _kind_custom_weapon(self, ch):
        """自制武器：以现有武器为母体，复制出一件新武器并可改装药 / 核弹参数。

        payload: {blk: 母体武器, newId, mode: "conv"|"nuke",
                  fields: {explosiveType, explosiveMass, dragCx, mass, length, shatter???}}
        常规模式：只改本体的参数；核弹模式：把 bomb 块换成真实核弹模板
        （gamedata/weapons/bombguns/us_b28_ang45.blk 的 bomb 块：iconType=bombs_heavy_nuke、
        pressureDamage、巨大的 nearHitPower/armorPower…），再按母体外形参数覆盖。
        阻力系数 dragCx 两种模式共用，都能改。
        """
        src_rel = self.aces.resolve(ch["blk"])
        if not src_rel:
            raise KeyError(f"母体武器不存在：{ch.get('blk')}")
        # 热焰弹/干扰弹/烟幕不能当母体（做成核弹不合理）
        _bad = ("flare", "chaff", "counter", "cm_", "ir_flare", "smoke", "grenade", "dispenser")
        if any(b in src_rel.lower() for b in _bad):
            raise KeyError("热焰弹/干扰弹/烟幕类不能作为自制武器母体")
        # 必须整棵树深拷贝：aces.load 返回的是缓存对象，直接改会把母体武器也改掉
        tree = W.copy.deepcopy(self.aces.load(src_rel))
        new_id = str(ch.get("newId") or "").strip()
        if not new_id:
            raise KeyError("缺 newId")
        chain_warn = None
        if "_user_user" in new_id.lower():
            chain_warn = ("这个 id 是在一件自制武器上又自制出来的链式名（%s）。能生成，"
                          "但建议起个短一点的独立 id，否则列表里会堆出 xxx_user_user2_user 这种难分辨的名字。"
                          % new_id)
        mode = str(ch.get("mode") or "conv")
        fields = ch.get("fields") or {}
        # ---- 母体是复合挂架（container）→ 复制整个容器，做成「自制挂架」 ----
        # 容器自己没有 bomb/rocket 块（装药在它引用的那枚弹上），所以这里只改三样：
        #   引用哪枚弹（refBlk → tree.blk） / 一次挂几发（bullets） / 挂架自身阻力（dragCx）。
        # 以前母体选挂架时会被换成「里面那枚弹」，结果拿到的是单发弹而不是挂架。
        is_container = bool(W.gv(tree, "container")) or bool(ch.get("isContainer"))
        # 配方要记住「这个容器引用哪枚弹 / 一次挂几发」，重启时 _restore_custom_weapons
        # 才能原样重建；以前不存这两项 → 重启后容器还在，但引用弹和发数被打回母体的值。
        _ref_used = ""
        _bullets_used = None
        if is_container:
            if mode == "nuke":
                raise KeyError("复合挂架母体不能做成原子弹：挂架本身没有装药，核爆参数要套在弹上")
            _ref = str(ch.get("refBlk") or "").strip()
            if _ref:
                _rrel = self.aces.resolve(_ref)
                if not _rrel:
                    raise KeyError("要引用的弹药不存在：%s" % _ref)
                W.set_str(tree, "blk", _rrel)
            _b = ch.get("bullets")
            if _b not in (None, ""):
                try:
                    W.set_int(tree, "bullets", int(float(_b)))
                except Exception:
                    pass
            if fields.get("dragCx") not in (None, ""):
                try:
                    W.set_float(tree, "dragCx", float(fields["dragCx"]))
                except Exception:
                    pass
            # 记下「实际生效」的引用弹 / 发数（含没传、沿用母体的情形），供配方持久化重建用
            _ref_used = str(W.gvt(tree, "blk") or "")
            _bullets_used = W.num_plain(W.gv(tree, "bullets"))
            # 下面那些「改装药参数」的写法对容器无效 —— 给个一次性 dict 兜住，
            # 免得每处都要判空（写进这个 dict 不会影响 tree）。
            node = {}
        else:
            node = W.first(tree, "bomb")
            if not isinstance(node, dict):
                r = W.rocket_of(tree)
                node = r if isinstance(r, dict) else None
            if not isinstance(node, dict):
                raise KeyError("母体武器没有 bomb/rocket 块，不能改装药参数")

        if mode == "nuke":
            nrel = self.aces.resolve("gamedata/weapons/bombguns/us_b28_ang45.blk")
            if not nrel:
                raise KeyError("找不到核弹模板 us_b28_ang45.blk")
            nnode = W.first(self.aces.load(nrel), "bomb")
            if not isinstance(nnode, dict):
                raise KeyError("核弹模板缺少 bomb 块")
            nnode = W.copy.deepcopy(nnode)
            # 保留母体的外形/弹道参数（质量、口径、长度、阻力）
            for k_src, k_dst in (("mass", "mass"), ("caliber", "caliber"),
                                 ("length", "length"), ("dragCx", "dragCx")):
                v = W.gv(node, k_src)
                if W.num_plain(v) is not None:
                    W.set_float(nnode, k_dst, float(W.num_plain(v)))
            # 实测结论：火箭弹**无法**承载核弹代码——核爆强度用的是炸弹专属字段
            # （nearHitPower/midHitPower/farHitPower/nearArmorPower），火箭块根本没有这些键，
            # 火箭走的是 hitPower + explosiveMass + explosionPatchRadius 另一套爆炸路径。
            # 所以原子弹模式只对「炸弹」开放。
            is_rocket = isinstance(W.rocket_of(tree), dict) and W.first(tree, "bomb") is None
            if is_rocket:
                raise KeyError("火箭弹不能核弹化：核爆字段 nearHitPower/nearArmorPower 等是炸弹专属，"
                               "火箭块没有这些键。请改用「常规武器」，把装药质量/爆炸半径拉高。")
            tree[Name.of("bomb")] = [nnode]
            node = nnode
            if W.gv(tree, "tags") is None:
                pass

        # 通用字段
        if fields.get("explosiveType"):
            W.set_str(node, "explosiveType", str(fields["explosiveType"]))
        if fields.get("iconType"):
            W.set_str(node, "iconType", str(fields["iconType"]))
        for f_key in ("explosiveMass", "dragCx", "mass", "length", "caliber"):
            if fields.get(f_key) not in (None, ""):
                W.set_float(node, f_key, float(fields[f_key]))
        # 破片/杀伤参数（常规弹常用）
        for f_key in ("hitPowerMult", "explodeTreshold"):
            if fields.get(f_key) not in (None, ""):
                W.set_float(node, f_key, float(fields[f_key]))
        if mode == "nuke":
            W.set_str(node, "iconType", "bombs_heavy_nuke")

        if is_container:
            # 容器放在和母体同一个目录（weapons/containers/），别硬塞进 bombguns
            new_rel = src_rel.rsplit("/", 1)[0] + "/" + new_id + ".blk"
        else:
            sub = "bombguns" if "bombguns" in src_rel else ("rocketguns" if "rocketguns" in src_rel else "bombguns")
            new_rel = "gamedata/weapons/%s/%s.blk" % (sub, new_id)
        # 写前校验武器链：弹体节点 / mesh / bulletName 必须能对上（核弹也要过这一关）
        # 容器母体只改了 blk / bullets / dragCx，武器链还是母体原样 → 不再跑弹体校验器。
        if not is_container:
            self._validate_weapon_chain(str(ch.get("unit") or ""), tree, new_rel, [], None)
        self.aces.put_new(new_rel, tree)
        # 归类标记只存在工具侧清单里，绝不写进武器文件（避免影响游戏导入）
        try:
            self._mark_custom_weapon(new_rel, {"rel": new_rel, "id": new_id,
                                               "parent": src_rel, "mode": mode,
                                               "label": str(ch.get("label") or ch.get("displayName") or "").strip()[:60],
                                               "fields": fields,
                                               # 挂架配方：重启后要能原样重建（复制谁 + 引用哪枚弹 + 几发）
                                               "isContainer": bool(is_container),
                                               "refBlk": _ref_used,
                                               "bullets": _bullets_used})
        except Exception:
            pass
        # ---- P2：把新武器登记进 wpcost（否则「＋」/预设编组找不到它，游戏里也挂不上）。
        # 只在给了 unit 时登记（前端会传当前载具）；失败不影响生成。
        try:
            wkey = self.wpcost_key(str(ch.get("unit") or ""))
            if wkey:
                wc = self.char.load(W.WPC)
                u = W.first(wc, wkey)
                ws2 = W.first(u, "weapons") if isinstance(u, dict) else None
                if isinstance(ws2, dict):
                    new_key = _ammo_key_from_blk(new_rel) or str(new_id)
                    if W.first(ws2, new_key) is None:
                        src_entry = None
                        src_key = _ammo_key_from_blk(src_rel)
                        if src_key:
                            e = W.first(ws2, src_key)
                            if isinstance(e, dict):
                                src_entry = e
                        if not isinstance(src_entry, dict):
                            for k in ws2.keys():
                                e = W.first(ws2, k)
                                if isinstance(e, dict) and bool(W.gv(e, "isWeaponForCustomSlot")):
                                    src_entry = e
                                    break
                        if isinstance(src_entry, dict):
                            ent = W.copy.deepcopy(src_entry)
                            W.set_bool(ent, "isWeaponForCustomSlot", True)
                            try:
                                node2, _ = self._mount_ammo_node(new_rel)
                                mask, bt = self._weapon_kind_of(node2)
                                if mask:
                                    W.set_int(ent, "weaponmask", int(mask))
                                if "aam" in bt and W.gvt(ent, "aamGuidanceType") is None:
                                    W.set_str(ent, "aamGuidanceType", "default")
                            except Exception:
                                pass
                            ws2[Name.of(new_key)] = [ent]
                            self.char.put(W.WPC, wc)
        except Exception as _e:
            note("自制武器登记 wpcost 失败（不影响生成）：%r" % (_e,))
        # ---- 显示名（用户要求：文件名/内部 id 与「游戏内显示名」分离）----
        # 以前游戏里显示的是 lang 里 `weapons/<wpcost键>` 的名字，自制武器没登记 → 只能看到
        # 一串文件名/空名。这里把玩家填的「显示名」登记进 lang/units_weaponry.csv（复制母体同类
        # 条目的列结构再改 ID+译文，即 W.lang_add_key 的既有做法，lang 哈希随装机一起更新）。
        # **文件名 / id 完全不变**（挂载、配方、wpcost 引用都靠它）。
        _disp = str(ch.get("label") or ch.get("displayName") or "").strip()[:60]
        _lang_info = None
        if _disp:
            try:
                _src_lang_id = _ammo_key_from_blk(src_rel) or ""
                _new_lang_id = _ammo_key_from_blk(new_rel) or new_id
                # 优先用**母体自己的 lang 行**当模板（这样「描述/短名」等列从母体继承，语义正确）；
                # 母体键可能写成 wpcost 键（bombguns_xxx）或裸文件名（xxx）两种形态，逐个试，
                # 命中再写（避免 lang_add_key 的 fallback 借到不相干条目、写出牛头不对马嘴的描述）。
                _stem = src_rel.rsplit("/", 1)[-1][:-4]
                _cand = [c for c in (_src_lang_id, _stem) if c]
                _tpl_src = None
                for _c in _cand:
                    try:
                        for _rel, _pat in W.LANG_PATTERNS:
                            _rows, _bom = W.lang_rows(self.lang, _rel)
                            _k = _pat.format(id=_c)
                            if W.lang_find(_rows, _k) >= 0 or W.lang_find(_rows, _k + "/short") >= 0:
                                _tpl_src = _c
                                break
                    except Exception:
                        pass
                    if _tpl_src:
                        break
                _lang_info = W.lang_add_key(
                    self.lang, _tpl_src or _src_lang_id or _new_lang_id, _new_lang_id,
                    label_cn=_disp, prefer="weaponry")
            except Exception as _le:
                note("自制武器登记显示名失败（不影响生成）：%r" % (_le,))
        try:
            _cache_drop("ammo_library", "ammo_catalog")   # 新建后列表要能立刻出现
        except Exception:
            pass
        self._ammo_cat = None      # 内存目录视图也必须重算（否则仍返回旧列表，看不到新武器）
        self._ammo_lib = None
        _mounted = 0
        try:
            _mounted = int(self._mod_weapon_mounts().get(new_rel.lower(), 0) or 0)
        except Exception:
            _mounted = 0
        _out = {"newRel": new_rel, "newId": new_id, "mode": mode,
                "displayName": _disp or None,
                "lang": _lang_info,
                "parent": src_rel,
                "iconType": W.gvt(node, "iconType"),
                "hasPressure": isinstance(W.first(node, "pressureDamage"), dict),
                # 只写进 aces 容器 ≠ 游戏里能挂：没挂载时给明确引导
                "mounted": _mounted,
                "mountState": (f"已挂载 {_mounted} 个挂点" if _mounted > 0
                               else "未挂载（游戏内不可见）"),
                "note": ("已写入容器（aces），但还没挂到任何挂点 → 游戏内看不到。"
                         "请到「挂载」页用「＋ 弹药」把它加到某个挂点，再点「保存并安装」。"
                         if _mounted <= 0 else
                         "已写入容器，并且已经挂到 %d 个挂点（游戏内可见）。" % _mounted)}
        if chain_warn:
            _out["warning"] = chain_warn
        return _out

    def _kind_custom_weapon_remove(self, ch):
        """删除一件自制武器：清配方 + aces 文件 + 挂载账本（已挂载的挂点会一并卸掉）。

        与 `_kind_custom_weapon` 反向：生成写了 aces 文件 + `_custom_weapons.json` 配方，
        删除就把这两处清掉；若它还挂在挂点上，再走一次卸挂载（wpcost + 机体预设）。
        """
        raw = str(ch.get("rel") or ch.get("blk") or "").strip()
        if not raw:
            raise KeyError("缺 rel（自制武器的 blk 路径）")
        recipes = self._mod_weapon_recipes()
        # rel 归一：前端可能传 ① 归档成员路径 ② wpcost 键（bombguns_xxx）③ 裸文件名。
        # 以前只按「小写成员路径」精确匹配配方 → 传键/文件名时**配方删不掉**，
        # 重启后 _restore_custom_weapons 又照着配方把武器建回来 = 「删了还在 / 多冒一个」。
        rel = raw.replace("\\", "/").lstrip("/").lower()
        matched_by = "rel"
        if rel not in recipes:
            cands = []
            try:
                r2 = self.aces.resolve(raw)
                if r2:
                    cands.append(str(r2).replace("\\", "/").lstrip("/").lower())
            except Exception:
                pass
            cands += [rel, rel + ".blk"]
            stem = rel.rsplit("/", 1)[-1]
            if stem.endswith(".blk"):
                stem = stem[:-4]
            for k in list(recipes.keys()):
                rid = str((recipes[k] or {}).get("id") or "").lower()
                if not rid:
                    continue
                _base = k.rsplit("/", 1)[-1][:-4]
                # 传进来的可能是 wpcost 键（bombguns_xxx）/目录前缀形式，用「后缀匹配」兜底
                if (rid == stem or _base == stem
                        or stem.endswith("_" + rid) or stem.endswith("_" + _base)
                        or _base.endswith("_" + stem)):
                    cands.append(k)
            for c in cands:
                if c in recipes:
                    rel = c
                    matched_by = "id/alias"
                    break
        had_recipe = rel in recipes
        if had_recipe:
            recipes.pop(rel, None)
        try:
            p = Path(__file__).resolve().parent / "_custom_weapons.json"
            p.write_text(json.dumps(list(recipes.values()), ensure_ascii=False, indent=1),
                         encoding="utf-8")
        except Exception:
            pass
        try:
            self._mod_weapon_set().discard(rel)
        except Exception:
            pass
        self._mod_mounts = None
        removed_blk = False
        try:
            if self.aces.find(rel):
                self.aces.remove_new(rel)      # put_new 登记的新成员才能 remove_new
                removed_blk = True
        except Exception:
            pass
        mounts = 0
        try:
            mounts = int(self._mod_weapon_mounts().get(rel, 0) or 0)
        except Exception:
            mounts = 0
        # 删除后必须让弹药库/弹药目录的磁盘缓存失效：改动只在内存（归档指纹没变），
        # 不清就会读回「删除前」的列表 → 界面上删了还在。
        try:
            _cache_drop("ammo_library", "ammo_catalog")
        except Exception:
            pass
        # 内存缓存也要显式作废：删除后 aces.edited 可能已经空了，
        # apply() 末尾的 `if self.aces.edited:` 不再成立 → _ammo_cat 不清就会继续返回旧目录
        # （用户看到的「删了还在显示」）。
        self._ammo_cat = None
        self._ammo_lib = None
        return {"rel": rel, "matchedBy": matched_by,
                "hadRecipe": had_recipe, "blkRemoved": removed_blk,
                "mounts": mounts,
                "note": ("已删除配方 + 容器文件。" if mounts <= 0 else
                         "配方 + 容器文件已删，但它还挂在 %d 个挂点上——"
                         "请到「挂载」页卸掉这些挂载后再「保存并安装」。" % mounts)}

    def _kind_belt_remove(self, ch):
        """删除一条**具名 section 弹链**（炮文件顶层 key）。v3.8.2 之前只有 new_belt、没有删。

        护栏（与 bullet_remove 同一套思路）：
          * `<default>` 是顶层 `bullet` 列表的虚拟 id，删它 = 清空主弹种 → 直接拒；
          * 原厂弹链默认不删：炮文件多车共用，删一条所有用这门炮的车都会少一条；
            只允许删工具造的 `*_user` 名字，或显式 `allowBuiltin=true`；
          * wpcost 里的登记**不在这里动**（删它属于「改装表」操作，走 ammo_unlock off / 移除此炮弹），
            返回里给一句 note 提示。
        payload: {blk, belt, allowBuiltin?(bool)}
        """
        rel, gun = self._gun(ch["blk"])
        name = str(ch.get("belt") or "").strip()
        if not name or name == "<default>":
            raise KeyError("不能删除 <default> 弹链（它只是炮文件顶层 bullet 列表）")
        belt = self._belt(gun, name)
        if belt.get("kind") != "section":
            raise KeyError("只能删除具名 section 弹链：%s" % name)
        low = name.lower()
        tool_made = bool(re.search(r"_user\d*$", low)) or "_user_" in low
        if not tool_made and not ch.get("allowBuiltin"):
            raise ValueError(
                "「%s」看起来是原厂弹链，默认不允许删除（炮文件多车共用，删了所有同炮的车都会少这条）。"
                "只删本工具建的 *_user 弹链；确实要删原厂弹链请显式传 allowBuiltin=true。" % name)
        gun.pop(Name.of(name), None)
        self.aces.put(rel, gun)

        def _mirror(t, _p):
            if W.first(t, name) is None:
                return None
            t.pop(Name.of(name), None)
            return True

        tw = self._mirror_weapon_edit(self._twin_weapon_rels(rel), _mirror, None, "belt_remove")
        out = {"blk": rel, "belt": name, "removed": True,
               "note": "已从炮文件删掉这条弹链；wpcost 里的登记仍在（要清掉请到弹药页用「移除此炮弹」）"}
        if tw:
            out["twins"] = tw
        return out

    def _kind_gun_dispersion(self, ch):
        """枪炮散布（射击精度）：写炮 blk 顶层 maxDeltaAngle（水平）/ maxDeltaAngleVertical（垂直）。

        payload: {blk, horizontal?, vertical?} —— 单位 rad（游戏内就是弧度，0.028 ≈ 1.6°）。
        改小 = 更准（打得更集中）；改大 = 更散。留空 = 不改；字段不存在（如部分机炮没有垂直项）→ 跳过不报错。
        注意：这里改的是**这门炮的散布**（所有用该炮文件的载具都受影响，包含孪生副本）。
        """
        rel, gun = self._gun(ch["blk"])
        wrote = []
        for f, key in (("horizontal", "maxDeltaAngle"), ("vertical", "maxDeltaAngleVertical")):
            if ch.get(f) in (None, ""):
                continue
            try:
                v = float(ch[f])
            except Exception:
                raise KeyError("%s 不是有效数字：%s" % (key, ch[f]))
            if v < 0 or v > 3.2:
                raise KeyError("%s 超出合理范围 0~3.2 rad（≈0~183°）：%s" % (key, ch[f]))
            if W.first(gun, key) is not None:
                W.set_float(gun, key, v)
                wrote.append("%s=%.4f rad（≈%.2f°）" % (key, v, v * 57.29578))
            else:
                wrote.append("%s(该炮无此字段，已跳过)" % key)
        if not wrote:
            raise KeyError("没有可写的散布字段（horizontal/vertical 都空着）")
        self.aces.put(rel, gun)
        return {"blk": rel, "wrote": wrote}

    def _kind_new_belt(self, ch):
        """新建一条弹链：复制源弹链的 section，按指定顺序重建 bullet 列表。

        payload: {blk, name, source?, order:[{bullet:<bulletType或bulletName>, count:N}], isBulletBelt?}
        弹链的本质就是「按顺序发射预定的单发炮弹」，所以只需复制弹种节点、改 bulletCount。
        """
        rel, gun = self._gun(ch["blk"])
        name = str(ch.get("name") or "").strip()
        if not name:
            raise KeyError("缺弹链名")
        # 工具建的弹链统一带 _user 后缀：① 前端删除按钮只对 *_user 弹链显示；
        # ② belt_remove 只允许删工具建的弹链（共享炮文件被多车共用，原厂弹链不能乱删）。
        # 用户没写后缀时自动补，并在返回体里标 autoSuffix（前端提示实际名字）。
        _auto_suffix = False
        if not re.search(r"_user\d*$", name.lower()):
            name = name + "_user"
            _auto_suffix = True
        belts = W.gun_belts(gun)
        if not belts:
            raise KeyError("这把炮没有弹链")
        src_belt = next((b for b in belts if b["id"] == ch.get("source")), None)
        # <default> 是顶层 bullet 的虚拟弹链，没有同名 section 可复制；一律回退到第一条具名 section。
        if src_belt is None or src_belt.get("kind") == "default":
            src_belt = next((b for b in belts if b.get("kind") == "section"), None)
        if src_belt is None:
            raise KeyError("这把炮没有具名 section 可作为源弹链（<default> 只是顶层 bullet，不能直接复制）")
        snode = src_belt.get("node")
        if not isinstance(snode, dict):
            raise KeyError(f"找不到源弹链 {src_belt['id']}")
        by_type = {}
        for b in belts:
            for bn in b["bullets"]:
                if not isinstance(bn, dict):
                    continue
                for kk in (W.gvt(bn, "bulletName"), W.gvt(bn, "bulletType")):
                    if kk:
                        by_type.setdefault(str(kk), bn)
        out = []
        for item in (ch.get("order") or []):
            key = str(item.get("bullet") or "")
            cnt = int(item.get("count") or 1)
            src_bullet = by_type.get(key)
            if src_bullet is None:
                continue
            bn = W.copy.deepcopy(src_bullet)
            W.set_int(bn, "bulletCount", max(1, cnt))
            out.append(bn)
        if not out:
            raise KeyError("没有可用的弹种（order 里的 bullet 必须匹配已有弹种）")
        newnode = W.copy.deepcopy(snode)
        try:
            newnode[Name.of("bullet")] = out
        except Exception:
            snode_keys = list(newnode.keys())
            raise KeyError(f"弹链结构异常（{snode_keys}）")
        gun[Name.of(name)] = [newnode]
        if ch.get("isBulletBelt") is not None:
            W.set_bool(gun, "isBulletBelt", bool(ch["isBulletBelt"]))
        self.aces.put(rel, gun)
        # 登记进本车 wpcost：没有这条登记，游戏里这条弹链的弹种**解析不到**
        # （表现就是装完机进游戏看到「滚木」/占位图标）。前端一直传 register/label，以前后端没读。
        _wreg = None
        if ch.get("register") is not False and ch.get("unit"):
            try:
                _src_mod = str(src_belt.get("id") or "")
                if not _src_mod:
                    _src_mod = next((str(W.gvt(bn, "bulletName") or "") for bn in out
                                     if W.gvt(bn, "bulletName")), "")
                _wreg = self._register_ammo(ch["unit"], _src_mod, name,
                                            str(ch.get("label") or name), None, 0)
            except Exception as _re:
                _wreg = {"ok": False, "error": str(_re)[:200]}

        def _mirror(t, _p):
            if W.first(t, name) is not None:
                return None
            tbelts = W.gun_belts(t)
            if not tbelts:
                return None
            tsrc = next((b for b in tbelts if b["id"] == src_belt["id"]), None)
            if tsrc is None or tsrc.get("kind") == "default":
                tsrc = next((b for b in tbelts if b.get("kind") == "section"), None)
            if tsrc is None:
                return None
            tsnode = tsrc.get("node")
            if not isinstance(tsnode, dict):
                return None
            tby = {}
            for b in tbelts:
                for bn in b["bullets"]:
                    if not isinstance(bn, dict):
                        continue
                    for kk in (W.gvt(bn, "bulletName"), W.gvt(bn, "bulletType")):
                        if kk:
                            tby.setdefault(str(kk), bn)
            tput = []
            for item in (ch.get("order") or []):
                sb = tby.get(str(item.get("bullet") or ""))
                if sb is None:
                    continue
                nb2 = W.copy.deepcopy(sb)
                W.set_int(nb2, "bulletCount", max(1, int(item.get("count") or 1)))
                tput.append(nb2)
            if not tput:
                return None
            tnode = W.copy.deepcopy(tsnode)
            tnode[Name.of("bullet")] = tput
            t[Name.of(name)] = [tnode]
            if ch.get("isBulletBelt") is not None:
                W.set_bool(t, "isBulletBelt", bool(ch["isBulletBelt"]))
            return True

        tw = self._mirror_weapon_edit(self._twin_weapon_rels(rel), _mirror, None, "new_belt")
        _out = {"blk": rel, "name": name, "bullets": len(out), "source": src_belt["id"],
                "autoSuffix": _auto_suffix, "twins": tw}
        if _wreg is not None:
            _out["wpcostRegister"] = _wreg
        return _out
        # 登记进游戏改装表（否则游戏里看不到这条弹链）
        reg, warn = None, None
        want_reg = ch.get("register")
        if want_reg is None:
            want_reg = bool(ch.get("unit"))
        if want_reg and ch.get("unit"):
            try:
                reg = self._register_ammo(ch["unit"], src_belt["id"], name,
                                          ch.get("label") or name)
            except Exception as e:
                warn = ("弹链已写进炮文件，但没能登记进游戏改装表（%s）—— 游戏内可能看不到这条弹链；"
                        "可到「弹药」页用「弹种解锁」手动加入。" % (e,))
        elif not want_reg:
            warn = "弹链只写进了炮文件，没有登记 wpcost —— 游戏内弹药列表里不会出现它。"
        out = {"blk": rel, "belt": name, "bullets": len(out),
               "order": [str(i.get("bullet")) for i in (ch.get("order") or [])]}
        if tw:
            out["twins"] = tw
        if reg:
            out["register"] = reg
        if warn:
            out["warning"] = warn
        return out

    def _kind_weapon_mag(self, ch):
        rel, gun = self._gun(ch["blk"])
        twins = self._twin_weapon_rels(rel)
        for f in ("bullets", "bulletsCartridge", "bulletsCluster"):
            if ch.get(f) not in (None, ""):
                W.set_int(gun, f, int(float(ch[f])))
        # 弹夹/机炮化开关：isBulletBelt=true 表示按弹链连续供弹（88mm 也能改成"机炮弹链"）
        if ch.get("isBulletBelt") is not None:
            W.set_bool(gun, "isBulletBelt", bool(ch["isBulletBelt"]))
        self.aces.put(rel, gun)

        def _mirror(t, _p):
            for f in ("bullets", "bulletsCartridge", "bulletsCluster"):
                if ch.get(f) not in (None, ""):
                    W.set_int(t, f, int(float(ch[f])))
            if ch.get("isBulletBelt") is not None:
                W.set_bool(t, "isBulletBelt", bool(ch["isBulletBelt"]))
            return True

        tw = self._mirror_weapon_edit(twins, _mirror, None, "weapon_mag")
        # 关键：飞机真正生效的「每门备弹」不在炮文件里，而在载具 blk 的
        # commonWeapons/Weapon/bullets（实测 bf-109z: 65/门 × 4 门 = 游戏显示 260）。
        # 只改炮文件，游戏里数字不会变。
        vin = None
        if ch.get("unit") and ch.get("bullets") not in (None, ""):
            try:
                vrel, vt = self._unit_tree(ch["unit"])
                cw = W.first(vt, "commonWeapons")
                want = {str(ch["blk"]).lower(), str(rel).lower()}
                n_hit = 0
                for w in W.all_of(cw, "Weapon"):
                    if not isinstance(w, dict):
                        continue
                    wb = str(W.gvt(w, "blk") or "").lower()
                    if wb and wb in want:
                        # 同一门炮可能挂了多份（bf-109z 有 4 个 Weapon 条目），全部同步
                        n_hit += 1
                if n_hit:
                    _n = int(float(ch["bullets"]))
                    _wrote = []
                    for _wb in want:
                        _wrote += self.write_with_effects(
                            vt, "commonWeapons/Weapon{blk=%s}/bullets" % _wb, _n, must=False)
                    self.aces.put(vrel, vt)
                    vin = {"blk": vrel, "bullets": _n, "mounts": n_hit, "wrote": _wrote}
            except Exception:
                vin = None
        out = {"blk": rel, "vehicle": vin}
        if tw:
            out["twins"] = tw
        return out

    def _kind_ammo_count(self, ch):
        """char:wpcost 的 ammoCount / maxCount —— 决定“带多少发”。"""
        wkey = self.wpcost_key(ch["unit"]) or ch.get("wpcostKey")
        if not wkey:
            raise KeyError("wpcost 里没有这台载具")
        want = str(ch.get("mod") or "")
        wc = self.char.load(W.WPC)
        u = W.first(wc, wkey)
        m = W.first(u, "modifications")
        e, used = None, None
        if isinstance(m, dict):
            # 弹链 id ≠ 改装键名（T-34 家族 28 台 / 67 条受影响）→ 先用 belt2keys 反查真实 modKey，
            # 再按 effects.additiveBulletMod 回指兜底。
            cands = [want] + [str(x) for x in
                              (self._ammo_def_map()["belt2keys"].get(want) or [])]
            for k in cands:
                node = W.first(m, k) if k else None
                if isinstance(node, dict):
                    e, used = node, k
                    break
            if e is None:
                for k in m.keys():
                    node = W.first(m, k)
                    eff = W.first(node, "effects") if isinstance(node, dict) else None
                    if isinstance(eff, dict) and \
                            str(W.gvt(eff, "additiveBulletMod") or "") == want:
                        e, used = node, str(k)
                        break
        if not isinstance(e, dict):
            raise KeyError(f"wpcost/{wkey}/modifications 里没有 {want}")
        if ch.get("ammoCount") not in (None, ""):
            W.set_int(e, "ammoCount", int(float(ch["ammoCount"])))
        if ch.get("maxCount") not in (None, ""):
            W.set_int(e, "maxCount", int(float(ch["maxCount"])))
        self.char.put(W.WPC, wc)
        return {"wpcost": wkey, "mod": used, "requested": want}

    def _kind_revert_ammo_count(self, ch):
        """还原某弹种的备弹：把 char:wpcost/<unit>/modifications/<modKey> 的 ammoCount/maxCount
        写回「client 归档原值」（未改前的值）。只动这两个数，绝不碰别的弹种条目 / 别的字段。

        与 _kind_ammo_count 同一链路：写进内存 edited → /api/pending 自动生成待改动 → 用户点
        「保存并安装到游戏」落地。modKey 由前端 data-mod 传入（精确键，不做 belt2keys 猜测，
        避免误写别的弹种）。
        """
        wkey = self.wpcost_key(ch["unit"]) or ch.get("wpcostKey")
        if not wkey:
            raise KeyError("wpcost 里没有这台载具")
        mod = str(ch.get("mod") or "")
        if not mod:
            raise KeyError("缺 mod（wpcost 改装键）")
        # 1) 读 client 归档原值：raw() 永远返回归档字节，不受内存 edited 污染。
        #    raw+dec 必须在 char 包锁里做（zstd dctx 非线程安全，同 _kind_restore_vehicle 铁律）。
        with self.char.lock:
            orig_wc = W.dec(self.char.raw(W.WPC), self.char.arch)
        ou = W.first(orig_wc, wkey)
        om = W.first(ou, "modifications") if isinstance(ou, dict) else None
        oe = W.first(om, mod) if isinstance(om, dict) else None
        if not isinstance(oe, dict):
            raise KeyError(f"wpcost/{wkey}/modifications 里没有 {mod}（原值也读不到，无法还原）")
        # 2) 读当前内存树，定位同一弹种条目（只改它）
        wc = self.char.load(W.WPC)
        u = W.first(wc, wkey)
        m = W.first(u, "modifications") if isinstance(u, dict) else None
        e = W.first(m, mod) if isinstance(m, dict) else None
        if not isinstance(e, dict):
            raise KeyError(f"wpcost/{wkey}/modifications 里没有 {mod}")

        def _norm(v):
            return None if v is None else int(float(v))

        orig_ammo = _norm(W.gv(oe, "ammoCount"))
        orig_max = _norm(W.gv(oe, "maxCount"))
        changed = False
        for field, oval in (("ammoCount", orig_ammo), ("maxCount", orig_max)):
            cur = _norm(W.gv(e, field))
            if oval is None:
                # 原值没有该字段 → 删掉内存里的，真正还原成「未写这个字段」的状态
                if Name.of(field) in e:
                    del e[Name.of(field)]
                    changed = True
            elif cur != oval:
                W.set_int(e, field, oval)
                changed = True
        if changed:
            self.char.put(W.WPC, wc)
        return {"wpcost": wkey, "mod": mod,
                "ammoCount": orig_ammo, "maxCount": orig_max, "changed": changed}

    def _kind_sum_weapons(self, ch):
        wkey = self.wpcost_key(ch["unit"])
        wc = self.char.load(W.WPC)
        u = W.first(wc, wkey)
        ws = W.first(u, "weapons")
        e = W.first(ws, ch["preset"]) if isinstance(ws, dict) else None
        if not isinstance(e, dict):
            raise KeyError(f"wpcost/{wkey}/weapons 里没有预设 {ch['preset']}")
        if ch.get("weaponmask") not in (None, ""):
            W.set_int(e, "weaponmask", int(float(ch["weaponmask"])))
        sw = W.first(e, "sum_weapons")
        if isinstance(sw, dict) and ch.get("sum_weapons"):
            for gun_key, val in ch["sum_weapons"].items():
                if W.first(sw, gun_key) is not None:
                    W.set_int(sw, gun_key, int(float(val)))
        self.char.put(W.WPC, wc)
        return {"wpcost": wkey, "preset": ch["preset"]}

    def _kind_payload(self, ch):
        """飞机/舰船挂载预设：char:wpcost/<unit>/weapons/<preset>。
        改 sum_weapons（每类炸弹/火箭/机炮数量）、weaponmask、totalBombCount、
        totalBombRocketMass、reqModification、value、maxCount。只改已有叶子。"""
        wkey = self.wpcost_key(ch["unit"]) or ch.get("wpcostKey")
        if not wkey:
            raise KeyError("wpcost 里没有这台载具")
        wc = self.char.load(W.WPC)
        u = W.first(wc, wkey)
        ws = W.first(u, "weapons")
        e = W.first(ws, ch["preset"]) if isinstance(ws, dict) else None
        if not isinstance(e, dict):
            raise KeyError(f"wpcost/{wkey}/weapons 里没有预设 {ch['preset']}")
        for f in ("weaponmask", "totalBombCount", "totalBombRocketMass",
                  "totalNapalmBombMass", "value", "maxCount"):
            if ch.get(f) not in (None, ""):
                W.set_int(e, f, int(float(ch[f])))
        if ch.get("mass_per_sec") not in (None, ""):
            W.set_float(e, "mass_per_sec", float(ch["mass_per_sec"]))
        if ch.get("reqModification") not in (None, ""):
            W.set_str(e, "reqModification", ch["reqModification"])
        sw = W.first(e, "sum_weapons")
        if isinstance(sw, dict) and ch.get("sum_weapons"):
            for gun_key, val in ch["sum_weapons"].items():
                if W.first(sw, gun_key) is not None:
                    W.set_int(sw, gun_key, int(float(val)))
        self.char.put(W.WPC, wc)
        return {"wpcost": wkey, "preset": ch["preset"]}

    # ---------------- 挂载预设编组：新建 / 删除 / 增删弹药（都是 wpcost weapons 下的普通节点）
    def _preset_ctx(self, unit):
        """取 (wpcost 树, unit 实际键, weapons 节点)。这三类改动没有别的数据源可退，找不到就报错。"""
        wkey = None
        try:
            wkey = self.wpcost_key(unit)
        except Exception:
            wkey = None
        wc = self.char.load(W.WPC)
        node, key = _wpcost_unit_node(wc, unit, wkey)
        if not isinstance(node, dict):
            raise KeyError("wpcost 里没有这台载具：%s（只有 catalog 条目、没有改装/经济数据的载具无法操作挂载预设）" % unit)
        ws = _preset_weapons(node)
        if not isinstance(ws, dict):
            raise KeyError("wpcost/%s 里没有 weapons 段，无法操作挂载预设" % key)
        return wc, key, ws

    def _preset_air_ctx(self, unit):
        """取 (unit blk 相对路径, unit blk 树, weapon_presets 段)。

        预设编组的**主定义**在飞机 blk 的 weapon_presets 里；wpcost 只是经济/统计。
        blk 里没有这个段 → 抛 KeyError（这类载具本来就没有挂载预设）。
        """
        kind, rel = self.unit_rel(unit)
        if not rel:
            raise KeyError("找不到载具 %s 的单位 blk" % unit)
        t = self.aces.load(rel)
        wps = W.first(t, "weapon_presets")
        if not isinstance(wps, dict):
            raise KeyError("%s 的 blk（%s）里没有 weapon_presets，这台载具没有挂载预设结构" % (unit, rel))
        return rel, t, wps

    def _kind_preset_group_new(self, ch):
        """新建一个挂载预设编组 —— **三处都要写**，少一处游戏里就看不到：

        1) blk  gamedata/flightmodels/<unit>.blk → weapon_presets 追加
                preset { name = <新名>, blk = gamedata/flightModels/weaponPresets/<新名>.blk }
                （路径大小写照抄原厂条目：flightModels / weaponPresets 大写）
        2) aces 新建预设文件 gamedata/flightModels/weaponPresets/<新名>.blk（0 键，同 empty.blk）
        3) wpcost weapons/<name>（经济/统计：sum_weapons / weaponmask / 质量…）

        * 铁律：新块必须 deepcopy 真实节点（裸 {} 连 serialize_fat 都过不了 / 会被静默丢弃）
        * weaponmask = OR(ammos 的 mask) | 机型固定位（= 全机所有编组 mask 的 AND，见 _preset_base_mask）
        * image 用挂架图标；mass_per_sec / hasCountermeasures 等沿用该机默认编组
        * 空编组也建**空 sum_weapons**（deepcopy 模板后清空）
        * 重名拒绝（wpcost / blk 任一处已有同名都拒）
        """
        unit = ch["unit"]
        wc, key, ws = self._preset_ctx(unit)
        name = _preset_validate_name(ws, ch.get("name"))
        ammo_masks = _preset_ammo_masks(ws)
        ammos_in = ch.get("ammos") or {}
        if not isinstance(ammos_in, dict):
            raise ValueError("ammos 必须是 {弹药key: 数量} 对象")
        ammos = {}
        for k, v in ammos_in.items():
            k = str(k)
            if k not in ammo_masks:
                raise KeyError("弹药 %s 不在这台机的可挂列表里（weapons/ 里没有 isWeaponForCustomSlot 条目）" % k)
            try:
                n = int(round(float(v)))
            except Exception:
                raise ValueError("弹药 %s 的数量不是数字：%r" % (k, v))
            if n > 0:
                ammos[k] = n          # 0 / 负数 = 不挂，直接不写
        dflt = _preset_default_group(ws, unit)
        if not dflt:
            raise KeyError("这台车在 wpcost 里没有任何预设编组，没有可 deepcopy 的模板")
        # ---- blk 侧先全部校验（校验完才动手，避免写一半）
        urel, utree, wps = self._preset_air_ctx(unit)
        if _preset_entry_by_name(utree, name) is not None:
            raise KeyError("blk 的 weapon_presets 里已经有同名编组：%s" % name)
        entries = _preset_entries(utree)
        if not entries:
            raise KeyError("blk 的 weapon_presets 里没有任何 preset 条目，没有可 deepcopy 的模板")
        blk_dir = _preset_blk_dir(utree)
        preset_rel = blk_dir + name + ".blk"
        empty_tree = _preset_empty_tree(self.aces, utree)
        # ---- wpcost 节点（空编组：剥掉具体挂载的统计/解锁字段）
        node = copy.deepcopy(W.first(ws, dflt))
        for f in _PRESET_STRIP:
            node.pop(Name.of(f), None)
        if isinstance(W.first(node, "sum_weapons"), dict):
            node.pop(Name.of("sum_weapons"), None)  # 默认编组可能自带挂载（如 a_10c 副油箱）
        W.set_str(node, "image", PRESET_IMAGE)
        base = _preset_base_mask(ws, unit)
        mask = base
        for k in ammos:
            mask |= ammo_masks.get(k, 0)
        W.set_int(node, "weaponmask", mask)
        sw = _preset_new_sum_weapons(ws)
        if ammos:
            if sw is None:
                raise KeyError("没有可 deepcopy 的 sum_weapons 模板，无法新建带弹药的编组")
            for k, n in ammos.items():
                sw[Name.of(k)] = [Int(n)]
        if sw is not None:
            node[Name.of("sum_weapons")] = [sw]
        # ---- 应用：blk 追加 preset 条目 + 新建空预设文件 + wpcost 节点
        pnode = copy.deepcopy(entries[0])
        pnode.pop(Name.of("reqModification"), None)      # 新编组不该继承解锁条件
        W.set_str(pnode, "name", name)
        W.set_str(pnode, "blk", preset_rel)
        lst = wps.get(Name.of("preset"))
        if isinstance(lst, list):
            lst.append(pnode)                            # 重复键在 blk 里就是 list，保持 list
        else:
            wps[Name.of("preset")] = [pnode]
        if self.aces.find(preset_rel):
            self.aces.put(preset_rel, empty_tree)        # 同名文件已存在（删了编组又重建）→ 复用成空
        else:
            self.aces.put_new(preset_rel, empty_tree)    # put_new 会把成员名规范成小写（游戏按小写查）
        self.aces.put(urel, utree)
        ws[Name.of(name)] = [node]
        self.char.put(W.WPC, wc)
        wrote = ["blk weapon_presets/%s → %s" % (name, preset_rel),
                 "新预设文件 %s（0 键）" % preset_rel,
                 "wpcost weapons/%s" % name, "weaponmask=%s" % mask]
        wrote.extend("sum_weapons.%s=%s" % (k, v) for k, v in ammos.items())
        out = {"wrote": wrote, "name": name, "weaponmask": mask,
               "sum_weapons": ammos, "base": base, "template": dflt, "wpcost": key,
               "presetBlk": preset_rel, "unitBlk": urel}
        if ammos:
            out["note"] = ("ammos 只写了 wpcost 统计；预设文件仍是空的（游戏里看不到这些挂载），"
                           "要给游戏真正挂上，用 preset_group_set_ammo 传 slot + preset 逐个挂点写")
        return out

    def _kind_preset_group_remove(self, ch):
        """删掉一个挂载预设编组：blk 的 weapon_presets 条目 + wpcost 的 weapons 节点。

        默认编组不允许删（空挂载基准 + 新建编组的 deepcopy 模板）；两处都找不到不报错、回 note。
        预设文件本身没法从归档里删（只能删本会话 put_new 的新成员），留着无害——
        游戏是按 blk 条目找文件的，没有条目就不会出现。
        """
        unit = ch["unit"]
        wc, key, ws = self._preset_ctx(unit)
        name = str(ch.get("name") or "").strip()
        if not name:
            raise KeyError("缺少编组名")
        dflt = _preset_default_group(ws, unit)
        unit_low = str(unit).lower()
        if (dflt and name == dflt) or name.lower() in (unit_low + "_default", str(key).lower() + "_default"):
            raise KeyError("默认编组 %s 不允许删除（它是空挂载基准，也是新建编组的 deepcopy 模板）" % name)
        in_wpcost = _preset_is_group(ws, name)
        removed_entry = False
        try:
            urel, utree, wps = self._preset_air_ctx(unit)
            ents = _preset_entries(utree)
            kept = [p for p in ents if str(W.gvt(p, "name") or "") != name]
            if len(kept) != len(ents):
                wps[Name.of("preset")] = kept            # 空列表就写成空 list（原厂必有 ≥1 条）
                self.aces.put(urel, utree)
                removed_entry = True
        except KeyError:
            utree = None                                 # 没有 weapon_presets 段：只删 wpcost
        if not in_wpcost and not removed_entry:
            return {"removed": False, "name": name, "wpcost": key,
                    "note": "blk 和 wpcost 里都没有这个编组（可能已经删掉了）：%s" % name}
        if in_wpcost:
            ws.pop(Name.of(name), None)
            self.char.put(W.WPC, wc)
        wrote = []
        if removed_entry:
            wrote.append("blk weapon_presets/%s（已删除）" % name)
        if in_wpcost:
            wrote.append("wpcost weapons/%s（已删除）" % name)
        return {"removed": True, "name": name, "wpcost": key,
                "blkEntryRemoved": removed_entry, "wpcostRemoved": in_wpcost, "wrote": wrote}

    def _kind_preset_group_set_ammo(self, ch):
        """编组里加/删一种弹药：**预设文件写 Weapon{slot,preset}** + wpcost 数量/weaponmask。

        * delta=+1/-1 相对增减；count=绝对值；wpcost 数量减到 0 就删键
        * 预设文件里一个 (slot, preset) 只出现一个 Weapon 块：
          count>0 保证「有且只有一个」；count==0 删掉；delta>1（多联装）也只写一个块
        * slot = WeaponSlot.index，preset = 该挂点下的 WeaponPreset.name；
          该机有 WeaponSlots 时必须能查到这一组合（旧机型没有 WeaponSlots 时跳过校验）
        * 弹药必须在 wpcost weapons 里存在且 isWeaponForCustomSlot=true
        """
        unit = ch["unit"]
        wc, key, ws = self._preset_ctx(unit)
        name = str(ch.get("name") or "").strip()
        ammo = str(ch.get("ammo") or "").strip()
        if not name or not ammo:
            raise KeyError("缺少编组名 / 弹药 key")
        if not _preset_is_group(ws, name):
            raise KeyError("wpcost/%s/weapons 里没有预设编组 %s" % (key, name))
        ammo_masks = _preset_ammo_masks(ws)
        if ammo not in ammo_masks:
            # 兼容综合图 / 展开视图：它们传的是武器 blk 路径，这里换算成 wpcost key 再试一次
            cand = _ammo_key_from_blk(ammo)
            if cand and cand in ammo_masks:
                ammo = cand
        if ammo not in ammo_masks:
            raise KeyError("弹药 %s 不在这台机的可挂列表里（weapons/ 里没有 isWeaponForCustomSlot 条目）" % ammo)
        if ch.get("slot") in (None, ""):
            raise KeyError("缺少 slot（挂点 index）——预设文件里每个 Weapon 都要写 slot + preset")
        if not str(ch.get("preset") or "").strip():
            raise KeyError("缺少 preset（该挂点选用的弹药预设名）")
        try:
            slot = int(round(float(ch["slot"])))
        except Exception:
            raise ValueError("slot 不是数字：%r" % (ch.get("slot"),))
        preset = str(ch["preset"]).strip()
        urel, utree, wps = self._preset_air_ctx(unit)
        if not _preset_slot_valid(utree, slot, preset):
            raise KeyError("挂点 %s 上没有预设 %s（该机 WeaponSlots 里这个挂点的 WeaponPreset 名要一字不差）"
                           % (slot, preset))
        entry = _preset_entry_by_name(utree, name)
        if entry is None:
            raise KeyError("blk 的 weapon_presets 里没有编组 %s（它不会出现在游戏里；请重建该编组）" % name)
        preset_rel = str(W.gvt(entry, "blk") or "") or (_preset_blk_dir(utree) + name + ".blk")
        # ---- 目标数量（wpcost 数量口径）+ 预设文件动作（按 delta 的符号 / 绝对 0 决定）
        node = W.first(ws, name)
        sw = W.first(node, "sum_weapons")
        cur = int(W.num_plain(W.gv(sw, ammo)) or 0) if isinstance(sw, dict) else 0
        if ch.get("count") not in (None, ""):
            try:
                target = int(round(float(ch["count"])))
            except Exception:
                raise ValueError("count 不是数字：%r" % (ch.get("count"),))
            action = "ensure" if target > 0 else "remove"
        else:
            try:
                delta = int(round(float(ch.get("delta") or 0)))
            except Exception:
                raise ValueError("delta 不是数字：%r" % (ch.get("delta"),))
            target = cur + delta
            action = "ensure" if delta > 0 else ("remove" if delta < 0 else "none")
        if target < 0:
            target = 0
        # ---- 预设文件：一个 (slot,preset) 一个 Weapon 块
        if self.aces.find(preset_rel):
            ptree = self.aces.load(preset_rel)
            is_new = False
        else:
            ptree = _preset_empty_tree(self.aces, utree)
            is_new = True
        wlist = ptree.get(Name.of("Weapon"))
        wlist = list(wlist) if isinstance(wlist, list) else []
        have = any(isinstance(w, dict) and _preset_weapon_match(w, slot, preset) for w in wlist)
        blk_changed = False
        if action == "ensure" and not have:
            tpl = _preset_weapon_template(self.aces, utree)
            if tpl is None:
                raise KeyError("找不到任何 Weapon{slot,preset} 模板，无法写预设文件")
            wlist = wlist + [_preset_new_weapon(tpl, slot, preset)]
            blk_changed = True
        elif action == "remove" and have:
            wlist = [w for w in wlist if not (isinstance(w, dict) and _preset_weapon_match(w, slot, preset))]
            blk_changed = True
        if blk_changed:
            if wlist:
                ptree[Name.of("Weapon")] = wlist
            else:
                ptree.pop(Name.of("Weapon"), None)       # 删空 = 0 键文件（和 empty.blk 一致）
            if is_new:
                self.aces.put_new(preset_rel, ptree)
            else:
                self.aces.put(preset_rel, ptree)
        # ---- wpcost：数量 + weaponmask
        wrote = []
        if target == 0 and not isinstance(sw, dict):
            base0 = _preset_base_mask(ws, unit, exclude=name)
            mask = _preset_mask_of(ws, name, ammo_masks, base0)
            if blk_changed:
                wrote.append("%s: 删掉 Weapon{slot=%s, preset=%s}" % (preset_rel, slot, preset))
            return {"name": name, "ammo": ammo, "slot": slot, "preset": preset, "count": 0,
                    "weaponmask": mask, "wpcost": key, "presetBlk": preset_rel,
                    "blkChanged": blk_changed, "weaponBlocks": len(wlist), "wrote": wrote}
        if not isinstance(sw, dict):
            sw = _preset_new_sum_weapons(ws, exclude=name)
            if sw is None:
                raise KeyError("没有可 deepcopy 的 sum_weapons 模板，无法给该编组加弹药")
            node[Name.of("sum_weapons")] = [sw]
        if target == 0:
            sw.pop(Name.of(ammo), None)                  # 减到 0 = 删键（不写 0）
        else:
            W.set_int(sw, ammo, target)
        base = _preset_base_mask(ws, unit, exclude=name)
        mask = _preset_mask_of(ws, name, ammo_masks, base)
        W.set_int(node, "weaponmask", mask)
        self.char.put(W.WPC, wc)
        if blk_changed:
            wrote.append("%s: %s Weapon{slot=%s, preset=%s}" % (
                preset_rel, "加" if target > 0 else "删", slot, preset))
        wrote.append("wpcost weapons/%s/sum_weapons/%s=%s" % (name, ammo, target))
        wrote.append("wpcost weapons/%s/weaponmask=%s" % (name, mask))
        return {"name": name, "ammo": ammo, "slot": slot, "preset": preset, "count": target,
                "weaponmask": mask, "wpcost": key, "presetBlk": preset_rel,
                "blkChanged": blk_changed, "weaponBlocks": len(wlist),
                "sum_weapons": {str(k): int(W.num_plain(W.gv(sw, str(k))) or 0) for k in sw.keys()},
                "wrote": wrote}

    def _kind_new_bullet(self, ch):
        """新增弹种：
        A) 有具名 section 的炮（地面/舰炮）：deepcopy 一个真实 section → 改名加 _user
           → 原地写回同一父节点 → 补 lang 键 →（可选）并进现有弹链的 bullet 列表。
        B) 只有顶层 bullet 的炮（飞机机炮）：deepcopy 一发弹 → 改 bulletName → 追加到
           顶层 bullet 列表（blk 里就是 list）→ 补 lang 键。
        铁律：新块必须 deepcopy 真实节点（裸 {} 会被序列化器静默丢弃）。
        """
        rel, gun = self._gun(ch["blk"])
        src_id = ch.get("source") or ""
        new_id = ch.get("newId") or ""
        labels = ch.get("label") or new_id
        shorts = ch.get("short") or labels
        from_index = ch.get("fromIndex")
        src = W.first(gun, src_id) if src_id and src_id != "<default>" else None
        # 单发弹 + 自动注册：游戏靠 effects.additiveBulletMod 找**同名 section**，
        # 只往源 section 里塞一发 bullet 会报 "not found bullets"。这里提前决定是否要建同名 section。
        want_reg = ch.get("register")
        if want_reg is None:
            want_reg = bool(ch.get("unit"))
        do_register = bool(want_reg and ch.get("unit"))
        # 给了 fromIndex = 只复制一发弹；否则 source 是 section = 复制整条弹链
        copy_section = (from_index in (None, "")) and isinstance(src, dict) \
            and Name.of("bullet") in src
        src_belt_id, src_index = None, 0     # 孪生镜像定位用（分支 B 才有）
        created_section = False              # 单发 + register：是否自动建了同名 section
        sec_src_id = None                    # 建 section 时复制自哪一条 section

        if copy_section:
            # ---------- A) 复制整条弹链（section）
            if not new_id:
                new_id = f"{src_id}_user"
            if W.first(gun, new_id) is not None:
                raise KeyError(f"{new_id} 已存在")
            node = W.copy.deepcopy(src)
            gun[Name.of(new_id)] = [node]
            if ch.get("bulletCount") not in (None, ""):
                for bn in W.all_of(node, "bullet"):
                    W.set_int(bn, "bulletCount", int(float(ch["bulletCount"])))
            added_to = None
            tgt = ch.get("addToBelt")
            if tgt and tgt != "*":
                tb = self._belt(gun, tgt)
                new_bullets = [W.copy.deepcopy(b) for b in W.all_of(node, "bullet")]
                if tb["kind"] == "section":
                    cur = list(tb["node"].get(Name.of("bullet")) or [])
                    tb["node"][Name.of("bullet")] = cur + new_bullets
                else:
                    cur = list(gun.get(Name.of("bullet")) or [])
                    gun[Name.of("bullet")] = cur + new_bullets
                added_to = tgt
            lang_src = ch.get("langSource") or src_id
            lang_pairs_kind = "section"
        else:
            # ---------- B) 复制单发弹（飞机机炮的顶层 bullet 列表 / 指定 section 里的一发）
            belts = W.gun_belts(gun)
            if not belts:
                raise KeyError("这门炮既没有具名 section 也没有顶层 bullet，无从复制")
            want = src_id if src_id not in ("", "<default>") else None
            belt = next((b for b in belts if b["id"] == want), None) \
                or next((b for b in belts if b["kind"] == "default"), belts[0])
            idx = int(from_index or 0)
            if idx >= len(belt["bullets"]):
                raise KeyError("源弹序号越界")
            srcb = belt["bullets"][idx]
            base = W.gvt(srcb, "bulletName") or ""
            if not new_id:
                stem = base or (src_id if src_id not in ("", "<default>") else "bullet")
                new_id = f"{stem}_user"
            nb = W.copy.deepcopy(srcb)
            W.set_str(nb, "bulletName", new_id)
            if ch.get("bulletCount") not in (None, ""):
                W.set_int(nb, "bulletCount", int(float(ch["bulletCount"])))
            tgt_id = ch.get("addToBelt") or belt["id"]
            tgt = next((b for b in belts if b["id"] == tgt_id), belt)
            if do_register:
                # 单发弹注册：优先复制一条真实 section 作为模板，新建「与新弹同名」的 section，
                # 内容只放刚复制的这一发。这样 additiveBulletMod = new_id 才有节点可解析。
                section_src = belt if belt["kind"] == "section" else \
                    next((b for b in belts if b.get("kind") == "section"), None)
                if section_src is not None and W.first(gun, new_id) is None:
                    secnode = W.copy.deepcopy(section_src["node"])
                    try:
                        secnode[Name.of("bullet")] = [nb]
                    except Exception:
                        raise KeyError("源 section 结构异常，无法创建同名 section")
                    gun[Name.of(new_id)] = [secnode]
                    created_section = True
                    sec_src_id = section_src["id"]
                    # 用户明确指定「放到某条弹链」时，额外放一份副本；不指定则只建同名 section
                    if ch.get("addToBelt"):
                        if tgt["kind"] == "default":
                            cur = list(gun.get(Name.of("bullet")) or [])
                            gun[Name.of("bullet")] = cur + [W.copy.deepcopy(nb)]
                        else:
                            cur = list(tgt["node"].get(Name.of("bullet")) or [])
                            tgt["node"][Name.of("bullet")] = cur + [W.copy.deepcopy(nb)]
                        added_to = tgt["id"]
                    else:
                        added_to = new_id
                else:
                    if tgt["kind"] == "default":
                        cur = list(gun.get(Name.of("bullet")) or [])
                        gun[Name.of("bullet")] = cur + [nb]
                    else:
                        cur = list(tgt["node"].get(Name.of("bullet")) or [])
                        tgt["node"][Name.of("bullet")] = cur + [nb]
                    added_to = tgt["id"]
            else:
                if tgt["kind"] == "default":
                    cur = list(gun.get(Name.of("bullet")) or [])
                    gun[Name.of("bullet")] = cur + [nb]
                else:
                    cur = list(tgt["node"].get(Name.of("bullet")) or [])
                    tgt["node"][Name.of("bullet")] = cur + [nb]
                added_to = tgt["id"]
            src_belt_id, src_index = belt["id"], idx
            lang_src = base or src_id or "bullet"
            lang_pairs_kind = "bullet"

        self.aces.put(rel, gun)

        # 孪生镜像：同一份新弹种/新弹链也要写进字节等价的孪生炮文件
        def _mirror_new(t, _p):
            if W.first(t, new_id) is not None:
                return None
            if copy_section:
                tsrc = W.first(t, src_id) if src_id and src_id != "<default>" else None
                if not isinstance(tsrc, dict) or Name.of("bullet") not in tsrc:
                    return None
                tnode = W.copy.deepcopy(tsrc)
                t[Name.of(new_id)] = [tnode]
                if ch.get("bulletCount") not in (None, ""):
                    for bn2 in W.all_of(tnode, "bullet"):
                        W.set_int(bn2, "bulletCount", int(float(ch["bulletCount"])))
                if added_to and ch.get("addToBelt") not in (None, "", "*"):
                    tb = next((b for b in W.gun_belts(t) if b["id"] == added_to), None)
                    if tb is not None:
                        newb = [W.copy.deepcopy(b2) for b2 in W.all_of(tnode, "bullet")]
                        if tb["kind"] == "section":
                            cur = list(tb["node"].get(Name.of("bullet")) or [])
                            tb["node"][Name.of("bullet")] = cur + newb
                        else:
                            cur = list(t.get(Name.of("bullet")) or [])
                            t[Name.of("bullet")] = cur + newb
                return True
            if created_section:
                tsec = W.first(t, sec_src_id) if sec_src_id else None
                if not isinstance(tsec, dict) or Name.of("bullet") not in tsec:
                    return None
                tsnode = W.copy.deepcopy(tsec)
                tsnode[Name.of("bullet")] = [W.copy.deepcopy(nb)]
                t[Name.of(new_id)] = [tsnode]
                if ch.get("addToBelt"):
                    tb = next((b for b in W.gun_belts(t) if b["id"] == added_to), None)
                    if tb is not None:
                        if tb["kind"] == "default":
                            cur = list(t.get(Name.of("bullet")) or [])
                            t[Name.of("bullet")] = cur + [W.copy.deepcopy(nb)]
                        else:
                            cur = list(tb["node"].get(Name.of("bullet")) or [])
                            tb["node"][Name.of("bullet")] = cur + [W.copy.deepcopy(nb)]
                return True
            if not src_belt_id:
                return None
            tbl = self._belt_bullets_of(t, src_belt_id)
            if tbl is None or src_index >= len(tbl):
                return None
            nb2 = W.copy.deepcopy(tbl[src_index])
            W.set_str(nb2, "bulletName", new_id)
            if ch.get("bulletCount") not in (None, ""):
                W.set_int(nb2, "bulletCount", int(float(ch["bulletCount"])))
            tb = next((b for b in W.gun_belts(t) if b["id"] == added_to), None)
            if tb is None:
                return None
            if tb["kind"] == "default":
                cur = list(t.get(Name.of("bullet")) or [])
                t[Name.of("bullet")] = cur + [nb2]
            else:
                cur = list(tb["node"].get(Name.of("bullet")) or [])
                tb["node"][Name.of("bullet")] = cur + [nb2]
            return True

        _tw2 = self._mirror_weapon_edit(self._twin_weapon_rels(rel), _mirror_new, None, "new_bullet")
        # lang：复制一条真实条目 → 改 ID 与中文译文（rule：新增键必须复制真实行）
        if lang_pairs_kind == "section":
            langr = W.lang_add_key(self.lang, lang_src, new_id,
                                   label_cn=labels, short_cn=shorts,
                                   prefer="modification/")
        else:
            langr = W.lang_add_key(self.lang, lang_src, new_id,
                                   label_cn=labels, short_cn=shorts,
                                   prefer="weaponry")
        # 注册到弹药列表（wpcost + modifications.blk + lang + 记账），否则游戏里不会出现新弹。
        # 前端不传 register 时：有载具上下文就默认注册（老前端从不带这个字段 → 之前注册是死代码）。
        reg = None
        warn = None
        if do_register:
            try:
                reg_src = sec_src_id if created_section else (src_id or "")
                reg = self._register_ammo(ch["unit"], reg_src, new_id, labels, short=shorts)
            except Exception as e:
                warn = ("新弹种已写进炮文件，但没能登记进游戏改装表（%s）—— 游戏内可能看不到这发弹；"
                        "可到「弹药」页用「弹种解锁」手动加入。" % (e,))
        elif not want_reg:
            warn = ("只写了炮文件，没有登记 wpcost —— 游戏内弹药列表里不会出现这个新弹种。")
        out = {"blk": rel, "newId": new_id, "addToBelt": added_to,
               "section": (new_id if created_section else None),
               "lang": langr, "register": reg, "mode": ("bullet+section" if created_section else lang_pairs_kind)}
        if _tw2:
            out["twins"] = _tw2
        if warn:
            out["warning"] = warn
        return out

    def _kind_rocket(self, ch):
        """导弹/火箭专属参数：loadFactorMax(可承受过载) / timeFire(动力段时长) /
        dragCx / CxK(阻力系数) / force(推力) / mass / massEnd / endSpeed / machMax 等。
        只改 rocket 块的可编辑标量叶子（白名单 ROCKET_EDIT_FIELDS）。
        **同一份弹的 <name>_default.blk 副本（与母体字节相同）一起改**：
        游戏按挂载各挑一个用，只改一个正好是「改了不生效」的经典原因。"""
        rel, gun = self._gun(ch["blk"])
        twins = self._twin_weapon_rels(rel)
        rnode = W.rocket_of(gun)
        if rnode is None:
            raise KeyError(f"{ch['blk']} 没有 rocket 块（不是导弹/火箭）")
        wrote = W.set_rocket(rnode, ch.get("fields"))
        self.aces.put(rel, gun)
        tw = self._mirror_weapon_edit(
            twins,
            lambda t, f: W.set_rocket(W.rocket_of(t), f) if W.rocket_of(t) is not None else None,
            ch.get("fields"), "rocket")
        out = {"blk": rel, "wrote": wrote}
        if tw:
            out["twins"] = tw
        return out

    def _kind_bomb(self, ch):
        """炸弹装药/弹型：explosiveType / explosiveMass / mass / caliber / dragCx /
        bulletType 等（bomb 块，不是炮的 bullet 列表）。改的是整份炸弹文件，同型号共享。
        同样带上字节相同的 _default 副本（见 _twin_weapon_rels）。"""
        rel, gun = self._gun(ch["blk"])
        twins = self._twin_weapon_rels(rel)
        bnode = W.bomb_of(gun)
        if bnode is None:
            raise KeyError(f"{ch['blk']} 没有 bomb 块（不是炸弹）")
        wrote = W.set_bomb(bnode, ch.get("fields"))
        self.aces.put(rel, gun)
        tw = self._mirror_weapon_edit(
            twins,
            lambda t, f: W.set_bomb(W.bomb_of(t), f) if W.bomb_of(t) is not None else None,
            ch.get("fields"), "bomb")
        out = {"blk": rel, "wrote": wrote}
        if tw:
            out["twins"] = tw
        return out

    def _kind_seeker(self, ch):
        """导引头参数：guidance 块里的 radarSeeker/opticalSeeker/laserSeeker 标量 +
        guidance 顶层 breakLockMaxTime/warmUpTime/workTime/lockTimeOut。"""
        rel, gun = self._gun(ch["blk"])
        twins = self._twin_weapon_rels(rel)
        rnode = W.rocket_of(gun) or W.bomb_of(gun)
        if rnode is None:
            raise KeyError(f"{ch['blk']} 没有 rocket/bomb 块，无法改导引头")
        wrote = W.set_seeker(rnode, ch.get("fields"))
        self.aces.put(rel, gun)
        tw = self._mirror_weapon_edit(
            twins,
            lambda t, f: W.set_seeker(W.rocket_of(t) or W.bomb_of(t), f)
            if (W.rocket_of(t) or W.bomb_of(t)) is not None else None,
            ch.get("fields"), "seeker")
        out = {"blk": rel, "wrote": wrote}
        if tw:
            out["twins"] = tw
        return out

    def _kind_guidance_convert(self, ch):
        """改制导方式（整体结构转换）：线控(saclos)↔激光(laser)/光学(optical)/雷达(radar)。
        玩家实测教训：只改 guidanceType 字符串、不动 guidance 结构 → 游戏拿不到对应 seeker
        → 无法锁定 → 拒绝发射。所以这里保留 guidance 顶层标量、删旧结构块、从母体深拷贝
        新结构块、改 guidanceType。带 <name>_default 副本镜像。"""
        rel, gun = self._gun(ch["blk"])
        twins = self._twin_weapon_rels(rel)
        rnode = W.rocket_of(gun)
        if rnode is None:
            raise KeyError(f"{ch['blk']} 没有 rocket 块（不是导弹/火箭）")
        target = str(ch.get("to") or ch.get("guidanceType") or "").strip()
        if not target:
            raise KeyError("缺少目标制导方式 to（saclos/laser/optical/radar）")
        self._ensure_guidance_donors()
        d = self._guidance_donors.get(target) or {}
        donor_gd = d.get("guidance")
        if not isinstance(donor_gd, dict):
            raise KeyError(f"制导类型 {target} 缺母体结构：{d.get('error') or '未知'}（只支持 saclos/laser/optical/radar）")
        wrote = W.guidance_convert(rnode, target, donor_gd)
        self.aces.put(rel, gun)
        tw = self._mirror_weapon_edit(
            twins,
            lambda t, _p: (W.guidance_convert(W.rocket_of(t), target, donor_gd)
                           if W.rocket_of(t) is not None else None),
            None, "guidance_convert")
        out = {"blk": rel, "wrote": wrote, "guidanceType": target}
        if tw:
            out["twins"] = tw
        if target == "laser":
            out["warning"] = ("激光制导必须搭配载具的激光指示器/照射吊舱，否则无法锁定、"
                              "导弹打不出去；请确认载具有激光指示能力。")
        return out

    def _kind_seeker_detail(self, ch):
        """导引头细化：按 seeker 类型（雷达/红外/电视/激光/惯导）编辑 guidance 块里的
        具体字段（点分路径，只改叶子，不换 seeker 块）。带 <name>_default 副本镜像。"""
        rel, gun = self._gun(ch["blk"])
        twins = self._twin_weapon_rels(rel)
        rnode = W.rocket_of(gun)
        if rnode is None:
            raise KeyError(f"{ch['blk']} 没有 rocket 块（不是导弹/火箭）")
        wrote = W.set_seeker_detail(rnode, ch.get("fields"))
        self.aces.put(rel, gun)
        tw = self._mirror_weapon_edit(
            twins,
            lambda t, f: (W.set_seeker_detail(W.rocket_of(t), f)
                          if W.rocket_of(t) is not None else None),
            ch.get("fields"), "seeker_detail")
        out = {"blk": rel, "wrote": wrote}
        if tw:
            out["twins"] = tw
        return out

    def _kind_revert_weapon(self, ch):
        """一键还原此武器原值：丢弃该成员（含 <name>_default 副本）的 in-memory 编辑，
        回到归档原字节。只动内存，装机才落盘。"""
        rel = self.aces.resolve(ch["blk"])
        if not rel:
            raise KeyError(f"武器文件不存在：{ch['blk']}")
        targets = [rel] + self._twin_weapon_rels(rel)
        reverted = []
        for r in targets:
            if r in self.aces._trees or r in self.aces.edited:
                self.aces._trees.pop(r, None)
                self.aces.edited.pop(r, None)
                reverted.append(r)
        return {"blk": rel, "reverted": reverted or None}

    def _kind_container_dragcx(self, ch):
        """挂架自己的阻力系数：containers/*.blk 顶层 dragCx（没有就新建标量叶子，安全）。
        注意：挂架阻力 = container 顶层 dragCx（若有）+ 引用武器 dragCx，两者是独立字段。"""
        rel, gun = self._gun(ch["blk"])
        if not rel.lower().startswith("gamedata/weapons/containers/"):
            raise KeyError(f"{ch['blk']} 不是 containers 挂架（顶层 dragCx 只对挂架有效）")
        twins = self._twin_weapon_rels(rel)
        before = W.num_plain(W.gv(gun, "dragCx"))
        W.set_float(gun, "dragCx", float(ch["value"]))
        self.aces.put(rel, gun)
        tw = self._mirror_weapon_edit(
            twins, lambda t, v: (W.set_float(t, "dragCx", float(v)), True)[1],
            ch["value"], "container_dragcx")
        out = {"blk": rel, "before": before, "after": float(ch["value"])}
        if tw:
            out["twins"] = tw
        return out

    def _kind_ref_weapon_dragcx(self, ch):
        """引用武器的阻力系数：container 的 blk 指向的原版炸弹/导弹/火箭/干扰物。
        炸弹 → bomb/dragCx、导弹/火箭 → rocket/dragCx、其它 → 顶层 dragCx。
        改的是整份原版武器文件（全局，同型号共享）；字节相同的 _default 副本一起改。"""
        rel, gun = self._gun(ch["blk"])
        twins = self._twin_weapon_rels(rel)
        before = W.weapon_dragcx(gun)
        key = W.set_weapon_dragcx(gun, ch["value"])
        self.aces.put(rel, gun)
        tw = self._mirror_weapon_edit(
            twins, lambda t, v: W.set_weapon_dragcx(t, v), ch["value"], "ref_weapon_dragcx")
        out = {"blk": rel, "path": key, "before": before, "after": float(ch["value"]),
               "global": True}
        if tw:
            out["twins"] = tw
        return out

    def _kind_countermeasure(self, ch):
        """干扰物发射器：改 countermeasure_*.blk 标量。
        顶层：bullets = 热焰弹+箔条总数（Int）；bulletsCluster 每簇数量（Int）；
        shotFreq/dragCx/mass/reloadTime 是 Float。
        bullet[0]/rocket 子块：caliber 口径（Float，m）、length 长度（Float，m）。
        改的是整份发射器文件，同型号共享。"""
        rel, gun = self._gun(ch["blk"])
        if not W.is_countermeasure_blk(ch["blk"]):
            raise KeyError(f"{ch['blk']} 不是 countermeasure_*.blk 干扰物发射器")
        twins = self._twin_weapon_rels(rel)
        wrote = W.set_countermeasure(gun, ch.get("fields") or {})
        self.aces.put(rel, gun)
        tw = self._mirror_weapon_edit(
            twins, lambda t, f: (W.set_countermeasure(t, f) and True) or None,
            ch.get("fields") or {}, "countermeasure")
        out = {"blk": rel, "wrote": wrote, "global": True}
        if tw:
            out["twins"] = tw
        return out

    def _kind_vehicle_economy(self, ch):
        """改载具经济：value(银狮价) / reqExp(研发点) / trainCost / costGold(金币，
        None 或 0 = 非金币机)。传 delFields 可删字段（如 ['costGold']）。"""
        unit = ch["unit"]
        wc = self.char.load(W.WPC)
        ent = W.first(wc, unit)
        if not isinstance(ent, dict):
            raise KeyError(f"wpcost 里没有 {unit}")
        wrote = []
        for f in ("value", "reqExp", "trainCost", "train2Cost", "train3Cost_exp", "costGold"):
            if ch.get(f) not in (None, ""):
                W.set_int(ent, f, int(float(ch[f])))
                wrote.append(f)
        for f in (ch.get("delFields") or []):
            try:
                ent.pop(Name.of(f), None)
                wrote.append("-" + f)
            except Exception:
                pass
        self.char.put(W.WPC, wc)
        return {"unit": unit, "wrote": wrote}

    def _kind_tech_tree_add(self, ch):
        """把已有载具 id 加进某国科技树的 range（不改文件、不复制载具）。"""
        unit = ch["unit"]
        country = str(ch.get("country") or "").strip()
        if not country.startswith("country_"):
            country = "country_" + country
        wc = self.char.load(W.WPC)
        src = W.first(wc, unit)
        if not isinstance(src, dict):
            raise KeyError(f"wpcost 里没有 {unit}")
        branch = ch.get("branch") or BRANCH_BY_CLASS.get(W.gvt(src, "unitClass") or "", "aviation")
        rank = ch.get("rank")
        shop = self.char.load("config/shop.blk")
        _r = self._add_to_range(shop, country, branch, unit,
                                rank=rank, premium=bool(ch.get("premium")))
        self.char.put("config/shop.blk", shop)
        self._shop_tree = None
        _cache_drop("techtree")   # 内存里改了 shop.blk → 科技树磁盘缓存必须失效
        return {"added": unit, "country": country, "branch": branch, "block": _r["block"]}

    def _kind_tech_tree_remove(self, ch):
        """把载具 id 从某国科技树 range 里删掉（不删载具文件）。"""
        unit = ch["unit"]
        shop = self.char.load("config/shop.blk")
        hit = 0
        for cname in list(shop.keys()):
            cnode = W.first(shop, cname)
            if not isinstance(cnode, dict):
                continue
            for br in list(cnode.keys()):
                bnode = W.first(cnode, br)
                rng = W.first(bnode, "range") if isinstance(bnode, dict) else None
                if isinstance(rng, dict) and W.first(rng, unit) is not None:
                    rng.pop(Name.of(unit), None)
                    hit += 1
        if not hit:
            raise KeyError(f"科技树里没有 {unit}")
        self.char.put("config/shop.blk", shop)
        self._shop_tree = None
        _cache_drop("techtree")   # 内存里改了 shop.blk → 科技树磁盘缓存必须失效
        return {"removed": unit, "count": hit}

    def _kind_cross_nation_fix_tree(self, ch):
        """把 _cross_nation.json 里已有副本补写进目标国高级载具块（幂等）。

        旧版本复制只写了 wpcost、没写 shop，导致副本存在但树上/游戏里看不到。
        """
        shop = self.char.load("config/shop.blk")
        wc = self.char.load(W.WPC)

        fixed = []
        for it in self._cross_load():
            cid = it.get("id")
            if not cid:
                continue
            ent = W.first(wc, cid)
            if not isinstance(ent, dict):
                continue
            rank = W.gv(ent, "rank")
            rank = int(float(rank)) if rank is not None else 1
            target_range = None
            for _nk, _cat in shop.items():
                if str(_nk) != it["country"]:
                    continue
                _cats = _cat[0] if isinstance(_cat, list) else _cat
                _kv = _cats.get(Name.of(it["branch"]))
                if _kv is None:
                    continue
                _kv = _kv[0] if isinstance(_kv, list) else _kv
                _ranges = _kv.get(Name.of("range"))
                if not _ranges:
                    continue
                _ranges = list(_ranges) if isinstance(_ranges, (list, tuple)) else [_ranges]
                if _ranges:
                    target_range = _ranges[-1]
                break
            if target_range is None:
                continue
            if any(str(k) == cid for k in target_range.keys()):
                continue
            _tmpl = None
            for _k in target_range.keys():
                _tmpl = target_range[_k][0] if isinstance(target_range[_k], list) else target_range[_k]
                break
            _entry = W.copy.deepcopy(_tmpl) if _tmpl is not None else {}
            W.set_int(_entry, "rank", rank)
            W.set_str(_entry, "reqAir", "")
            target_range[Name.of(cid)] = [_entry]
            # 同步写 data/unit-catalog.json（离线游戏商店数据源）
            try:
                _write_catalog_copy(it.get("unit"), cid, it.get("country"), rank)
            except Exception:
                pass
            fixed.append(cid)
        self.char.put("config/shop.blk", shop)
        self._shop_tree = None
        _cache_drop("techtree")   # 内存里改了 shop.blk → 科技树磁盘缓存必须失效
        return {"fixed": fixed}

    def _kind_change_country(self, ch):
        """改国籍：只改 wpcost.country（不碰 shop.blk，载具留在原科技树位置，树不会崩）。"""
        unit = ch["unit"]
        country = str(ch.get("country") or "").strip()
        if not country:
            raise KeyError("缺 country")
        if not country.startswith("country_"):
            country = "country_" + country
        wc = self.char.load(W.WPC)
        ent = W.first(wc, unit)
        if not isinstance(ent, dict):
            raise KeyError(f"wpcost 里没有 {unit}")
        old = W.gvt(ent, "country") or ""
        if old == country:
            raise KeyError(f"{unit} 已经是 {country}")
        W.set_str(ent, "country", country)
        self.char.put(W.WPC, wc)
        items = []
        try:
            items = json.loads(COUNTRY_MANIFEST.read_text(encoding="utf-8"))
        except Exception:
            items = []
        items = [x for x in items if x.get("unit") != unit]
        items.append({"unit": unit, "from": old, "to": country})
        COUNTRY_MANIFEST.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
        return {"unit": unit, "from": old, "to": country}

    def _kind_change_country_restore(self, ch):
        """把某载具的国籍恢复成改之前。"""
        unit = ch["unit"]
        wc = self.char.load(W.WPC)
        ent = W.first(wc, unit)
        if not isinstance(ent, dict):
            raise KeyError(f"wpcost 里没有 {unit}")
        items = []
        try:
            items = json.loads(COUNTRY_MANIFEST.read_text(encoding="utf-8"))
        except Exception:
            items = []
        rec = next((x for x in items if x.get("unit") == unit), None)
        old = rec["from"] if rec else (ch.get("from") or "")
        if not old:
            raise KeyError(f"没有 {unit} 的原国籍记录")
        W.set_str(ent, "country", old)
        self.char.put(W.WPC, wc)
        items = [x for x in items if x.get("unit") != unit]
        COUNTRY_MANIFEST.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
        return {"unit": unit, "restored": old}

    def _kind_cross_nation_copy(self, ch):
        """跨国复制：把载具复制成新 id 放进指定国家的科技树（改国籍/跨国编队）。

        步骤：① aces 复制机体 blk + fm blk（+performance）→ 新 id；
              ② char wpcost 复制条目并改 country；
              ③ char shop.blk 在目标国家分支的 range 里加一条（带 rank）；
              ④ 记进 _cross_nation.json，便于一键移除。
        """
        unit = ch["unit"]
        country = str(ch.get("country") or "").strip()
        if not country:
            raise KeyError("缺 country")
        if not country.startswith("country_"):
            country = "country_" + country
        wc = self.char.load(W.WPC)
        src = W.first(wc, unit)
        if not isinstance(src, dict):
            raise KeyError(f"wpcost 里没有 {unit}")
        branch = ch.get("branch") or BRANCH_BY_CLASS.get(W.gvt(src, "unitClass") or "", "aviation")
        new_id = str(ch.get("newId") or "").strip().lower() or (
            unit + "_" + country.replace("country_", ""))
        if W.first(wc, new_id) is not None:
            raise KeyError(f"{new_id} 已存在")
        rank = ch.get("rank")
        # ① aces：复制载具机体文件（飞机在 flightmodels，坦克/舰船在 units/*/）
        copied = []
        src_blk = None
        for u in (self.units or []):
            if str(u.get("id") or "") == unit:
                src_blk = u.get("blk")
                break
        if not src_blk:
            for q in self.aces.paths():
                if q.endswith("/%s.blk" % unit):
                    src_blk = q
                    break
        if not src_blk:
            raise KeyError(f"找不到 {unit} 的机体文件")
        src_blk = self.aces.resolve(src_blk) or src_blk
        dname = src_blk.rsplit("/", 1)[0]
        main_dst = dname + "/" + new_id + ".blk"
        self.aces.put_new(main_dst, W.copy.deepcopy(self.aces.load(src_blk)))
        copied.append(main_dst)
        # 飞机额外复制 fm + performance（与主 blk 同父目录下 fm/、performance/ 子目录）
        if src_blk.startswith("gamedata/flightmodels/"):
            for sub in ("fm", "performance"):
                r2 = self.aces.resolve("gamedata/flightmodels/%s/%s.blk" % (sub, unit))
                if r2:
                    dst2 = "gamedata/flightmodels/%s/%s.blk" % (sub, new_id)
                    self.aces.put_new(dst2, W.copy.deepcopy(self.aces.load(r2)))
                    copied.append(dst2)
        if not copied:
            raise KeyError(f"找不到 {unit} 的机体文件")
        # ② wpcost：复制条目 + 改国籍
        ent = W.copy.deepcopy(src)
        W.set_str(ent, "country", country)
        if rank not in (None, ""):
            W.set_int(ent, "rank", int(float(rank)))
        # 删研发限制：reqAir 前置、研发点、训练费、解锁层级都去掉，
        # 否则它会带着原版的研发链（还会指向原国家的机），进不了高级栏。
        for _f in ("reqAir", "reqExp", "trainCost", "train2Cost", "train3Cost_gold",
                   "train3Cost_exp", "needBuyToOpenNextInTier1", "needBuyToOpenNextInTier2",
                   "needBuyToOpenNextInTier3", "needBuyToOpenNextInTier4"):
            try:
                ent.pop(Name.of(_f), None)
            except Exception:
                pass
        # 高级载具标记：离线游戏看 unit-catalog 的 normalResearch/gift/gold，
        # wpcost 里不再加 gift（否则 isStandardResearchUnit 会判成非研发车而隐藏）
        wc[Name.of(new_id)] = [ent]
        self.char.put(W.WPC, wc)
        # ②.5 data/unit-catalog.json（离线游戏商店/科技树数据源）
        _cat_res = _write_catalog_copy(unit, new_id, country, rank)
        try:
            _pack_res = _write_store_pack(new_id, country, rank,
                                           W.gv(src, "value"), W.gv(src, "battleRating"), N.display(unit))
        except Exception:
            _pack_res = {}
        # ③ shop.blk：写进目标国该分支的「高级载具」块（range 列表最后一块）。
        #    访问方式照搬 clone_vehicle.py（Name.of 键 + cat[0]/kv[0] 解包 + deepcopy 模板），
        #    手搓 {rank,reqAir} 节点会在序列化时丢失，deepcopy 现有条目才可靠。
        shop = self.char.load("config/shop.blk")
        target_range = None
        for _nk, _cat in shop.items():
            if str(_nk) != country:
                continue
            _cats = _cat[0] if isinstance(_cat, list) else _cat
            _kv = _cats.get(Name.of(branch))
            if _kv is None:
                continue
            _kv = _kv[0] if isinstance(_kv, list) else _kv
            _ranges = _kv.get(Name.of("range"))
            if not _ranges:
                continue
            _ranges = list(_ranges) if isinstance(_ranges, (list, tuple)) else [_ranges]
            if _ranges:
                target_range = _ranges[0]   # 主研发线（块0），不是高级块
            break
        if target_range is None:
            raise KeyError(f"shop 里找不到 {country}/{branch}")
        _tmpl = None
        for _k in target_range.keys():
            _tmpl = target_range[_k][0] if isinstance(target_range[_k], list) else target_range[_k]
            break
        _entry = W.copy.deepcopy(_tmpl) if _tmpl is not None else {}
        W.set_int(_entry, "rank", int(float(rank)) if rank not in (None, "") else 1)
        target_range[Name.of(new_id)] = [_entry]
        self.char.put("config/shop.blk", shop)
        self._shop_tree = None
        _cache_drop("techtree")   # 内存里改了 shop.blk → 科技树磁盘缓存必须失效
        # ④ 清单
        items = self._cross_load()
        items.append({"id": new_id, "unit": unit, "country": country,
                      "branch": branch, "rank": rank, "files": copied})
        self._cross_save(items)
        return {"crossId": new_id, "country": country, "branch": branch,
                "files": copied}

    def _kind_cross_nation_remove(self, ch):
        """撤销一次跨国复制（从科技树/账本/机体文件里删掉）。"""
        cid = str(ch.get("id") or ch.get("crossId") or "").strip().lower()
        rec = self._cross_find(cid)
        if not rec:
            raise KeyError(f"清单里没有 {cid}")
        shop = self.char.load("config/shop.blk")
        cnode = W.first(shop, rec["country"])
        bnode = W.first(cnode, rec["branch"]) if isinstance(cnode, dict) else None
        rng = W.first(bnode, "range") if isinstance(bnode, dict) else None
        if isinstance(rng, dict):
            rng.pop(Name.of(cid), None)
            self.char.put("config/shop.blk", shop)
            self._shop_tree = None
            _cache_drop("techtree")   # 内存里改了 shop.blk → 科技树磁盘缓存必须失效
        wc = self.char.load(W.WPC)
        wc.pop(Name.of(cid), None)
        self.char.put(W.WPC, wc)
        for f in rec.get("files") or []:
            try:
                self.aces.remove_new(f)
            except Exception:
                pass
        items = [x for x in self._cross_load() if x.get("id") != cid]
        self._cross_save(items)
        return {"removed": cid}

    # ---------------- 武器链完整性校验（J-35 教训：挂载是「全有或全无」）
    def _unit_emitters(self, unit_tree):
        """该机现有预设里所有「真实在用」的 emitter（模型挂点节点名，小写集合）。

        这些 emitter 都是游戏当前能渲染的行用过的 → 一定存在于模型节点里。
        用它做兜底校验：读不到模型骨架时，仍能证明 emitter 不是凭空编的。
        """
        out = set()
        for slot in W.all_of(W.first(unit_tree, "WeaponSlots"), "WeaponSlot"):
            if not isinstance(slot, dict):
                continue
            for pr in W.all_of(slot, "WeaponPreset"):
                if not isinstance(pr, dict):
                    continue
                for w in W.all_of(pr, "Weapon"):
                    if not isinstance(w, dict):
                        continue
                    em = (W.gvt(w, "emitter") or "").strip()
                    if em:
                        out.add(em.lower())
        wps = W.first(unit_tree, "weapon_presets")
        for p in W.all_of(wps, "preset"):
            if not isinstance(p, dict):
                continue
            pb = W.gvt(p, "blk")
            if not pb:
                continue
            try:
                prel = self.aces.resolve(pb)
                ptree = self.aces.load(prel) if prel else None
            except Exception:
                ptree = None
            if not isinstance(ptree, dict):
                continue
            for w in W.all_of(ptree, "Weapon"):
                if isinstance(w, dict):
                    em = (W.gvt(w, "emitter") or "").strip()
                    if em:
                        out.add(em.lower())
        return out

    def _model_node_names(self, unit):
        """该机模型（grp 里的 DynModel / 骨架）全部节点名（小写集合）；读不到返回 None。

        只用来做 emitter 校验（J-35 那次就是 emitter 写成 `pl_12_missile_007`，模型里
        根本没有这个节点 → 整行挂载被游戏丢弃）。读模型失败不算错，调用方会退回
        `_unit_emitters()` 这个强证据。
        """
        try:
            import grp as G
            import dynmodel
            kind, rel = self.unit_rel(unit)
            t = self.aces.load(rel) if rel else None
            model = str(W.gvt(t, "model") or "") if isinstance(t, dict) else ""
            g = G.open_unit(unit, model or None)
            out = set()
            for cand in {g.dynamic_model(model or None, prefer="_dmg"),
                         g.dynamic_model(model or None, prefer="")}:
                try:
                    dm = dynmodel.parse(g.resource(cand))
                    for lod in (dm.get("lods") or []):
                        for r in (lod.get("rigids") or []):
                            n = str(r.get("node") or "")
                            if n:
                                out.add(n.lower())
                except Exception:
                    continue
                for sfx in ("_dmg_skeleton", "_skeleton"):
                    name = (model or "") + sfx
                    try:
                        if g.entry(name):
                            out |= {str(k).lower() for k in dynmodel.parse_skeleton(g.resource(name))}
                    except Exception:
                        continue
            return out or None
        except Exception:
            return None

    def _grp_name_set(self):
        """全部 .grp 头部名字表（资源/模型名，小写）——判断 mesh 弹体模型是否真实存在。

        GRP2 的 u32@0x08 是「名字表 + 索引」的字节数，资源数据在那之后；只读这段头部，
        不碰几十 MB 的模型数据。注意 **aces.grp（弹药/航空件模型）不在 grp._all_grp_files()
        里**，必须补上，否则合法的炸弹模型（如 sc250_b）会被误判缺失。结果缓存。
        """
        global _GRP_NAMES_CACHE
        if _GRP_NAMES_CACHE is not None:
            return _GRP_NAMES_CACHE
        out = set()
        bases = [W.GAME / "client/content/base/res",
                 W.GAME / "client/patch/content/base/res",
                 W.GAME / "content/base/res"]
        paths = []
        for b in bases:
            if not b.is_dir():
                continue
            paths += list(b.glob("*.grp"))
            for sub in ("tanks", "aircrafts", "ships", "equipment", "characters"):
                d = b / sub
                if d.is_dir():
                    paths += list(d.glob("*.grp"))
        for p in paths:
            try:
                with open(p, "rb") as f:
                    head = f.read(16)
                    if head[:4] != b"GRP2":
                        continue
                    n = struct.unpack_from("<I", head, 8)[0]
                    if not (16 < n <= 32 << 20):
                        continue
                    blob = f.read(n - 16)
            except Exception:
                continue
            for tok in blob.split(b"\0"):
                if 3 <= len(tok) <= 64:
                    try:
                        out.add(tok.decode("latin-1").lower())
                    except Exception:
                        pass
        _GRP_NAMES_CACHE = out
        note(f"grp 名字表已缓存：{len(out)} 个名字 / {len(paths)} 个包")
        return out

    def _validate_weapon_chain(self, unit, tree, weapon_rel, holders, unit_tree=None):
        """写盘前校验「武器链」：弹体存在 + 模型存在 + emitter 在模型节点里。

        链（任一层断 = 游戏丢弃整行，甚至整张挂载菜单打不开）：
          武器 blk → 弹药节点(bomb/rocket) → 弹体模型 mesh / bulletName → emitter(模型节点)

        拒绝写入的情形：
          * 武器树里既没有 bomb/rocket 也没有 container 引用（空武器）；
          * 炸弹/火箭 mesh 为空；container 的 blk 引用解不到真实弹药；
          * rocket 的 bulletName 指向不存在的弹体 blk；
          * 预设 Weapon 的 emitter 既不在模型节点名里、也不在该机现有预设的 emitter 集合里。
        """
        if not isinstance(tree, dict):
            raise KeyError(f"挂载失败：新武器 {weapon_rel} 不是合法 blk 树，已中止")
        # 弹药节点：直接用「已加载的树」解（此刻 weapon_rel 还没 put_new 进归档，不能 load(weapon_rel)），
        # 覆盖 bomb/rocket/torpedo/bullet[].rocket/container 引用/weaponPresets 预设文件 多种形态。
        node, atree = self._ammo_node_of_tree(tree)
        if not isinstance(node, dict):
            raise KeyError(
                f"挂载失败：{weapon_rel} 里解不出弹药节点（bomb/rocket/torpedo，container 也递归不到），"
                "游戏会把它当成空武器 → 已中止，未写入任何改动。")
        # 弹体模型：炸弹/火箭的 3D 资源名在武器根节点 mesh（容器看被引用弹药）
        mesh = (W.gvt(atree, "mesh") or "").strip() if isinstance(atree, dict) else ""
        if not mesh and not bool(W.gv(tree, "container")):
            raise KeyError(f"挂载失败：{weapon_rel} 缺 mesh（弹体模型名），"
                           "游戏里这一行会因弹体模型缺失被整行丢弃，已中止。")
        if mesh:
            names = self._grp_name_set()
            if names and mesh.lower() not in names:
                raise KeyError(
                    f"挂载失败：mesh={mesh} 在任何 .grp 模型包里都找不到"
                    "（弹体模型缺失 → 游戏整行丢弃挂载），已中止。")
        # 火箭/导弹的 bulletName 必须非空（游戏靠它认这发弹）；炸弹走 bulletType
        bn = (W.gvt(node, "bulletName") or "").strip()
        bt = (W.gvt(node, "bulletType") or "").strip()
        is_rocket = isinstance(W.rocket_of(tree), dict) if isinstance(tree, dict) else False
        if is_rocket and not bn and not bt:
            raise KeyError(f"挂载失败：{weapon_rel} 的 rocket 既没有 bulletName 也没有 bulletType，"
                           "游戏会 not found bullets，已中止。")
        # emitter：必须在模型节点里（或至少是该机现有预设用过的 emitter）
        existing = self._unit_emitters(unit_tree) if isinstance(unit_tree, dict) else set()
        nodes = self._model_node_names(unit)
        for pt in (holders or []):
            for w in W.all_of(pt, "Weapon"):
                if not isinstance(w, dict):
                    continue
                em = (W.gvt(w, "emitter") or "").strip()
                if not em:
                    raise KeyError(f"挂载失败：{unit} 的预设 Weapon 没有 emitter（模型挂点节点），已中止")
                low = em.lower()
                if nodes is not None and low in nodes:
                    continue
                if low in existing:
                    continue
                raise KeyError(
                    f"挂载失败：emitter={em} 不在 {unit} 的模型节点里（也不在该机任何现有预设里）。"
                    "这就是 J-35 那种「挂载菜单空白/整行丢弃」的根因，已中止，未写入任何改动。")
        return True

    def _align_wpcost_ammo_fields(self, ent, tree, node):
        """按新弹药的真实类别把 wpcost 条目里「串类别」的字段清掉，核弹补 yield。

        实测踩坑：给 Su-30SM2 挂核弹时，源条目回退到第一个 isWeaponForCustomSlot
        条目（KH-38MT），把 `atgmVisibilityType=infraRed` 抄进了炸弹行；预设的
        iconType 也照抄成 `missile_type_b_air_to_air`。核弹还缺 `totalNuclearYield`
        → 游戏按普通炸弹处理（但武器 iconType 是 bombs_heavy_nuke）。
        """
        if not isinstance(ent, dict) or not isinstance(node, dict):
            return ent
        bt = str(W.gvt(node, "bulletType") or "").lower()
        icon = str(W.gvt(node, "iconType") or "")
        is_aam = "aam" in bt
        is_atgm = "atgm" in bt
        is_bomb = "bomb" in bt
        drop = []
        if not is_aam:
            drop.append("aamGuidanceType")
        if not is_atgm:
            drop += ["atgmVisibilityType", "atgmVisibilityTypeInternal"]
        if not (is_bomb and "guided" in bt):
            drop.append("guidedBombVisibilityType")
        for k in drop:
            try:
                ent.pop(Name.of(k), None)
            except Exception:
                pass
        # 核弹：iconType=bombs_heavy_nuke 的武器必须在 wpcost 行里带 totalNuclearYield，
        # 否则 respawn/combat 的 isNuclearWeapon() 认不出它是核弹（按普通炸弹结算）。
        if icon == "bombs_heavy_nuke" or "nuke" in bt:
            y = W.num_plain(W.gv(node, "yield"))
            if y is None:
                y = W.num_plain(W.gv(node, "explosiveMass"))
                y = (float(y) / 1000.0) if y else None
            if y:
                W.set_int(ent, "totalNuclearYield", max(1, int(round(float(y)))))
        return ent

    def _kind_hardpoint_set_emitter(self, ch):
        """把某挂点某预设的 Weapon.emitter 改成指定节点（修「AAM 挂到火箭巢/副油箱」这类兜底写错的 emitter）。"""
        unit = ch["unit"]
        slot_index = ch.get("slotIndex")
        preset_name = str(ch.get("preset") or "").strip()
        emitter = str(ch.get("emitter") or "").strip()
        if slot_index is None or not preset_name or not emitter:
            raise KeyError("缺 slotIndex / preset / emitter")
        try:
            slot_index = int(round(float(slot_index)))
        except Exception:
            raise ValueError("slotIndex 不是数字：%r" % (slot_index,))
        urel, _utree = self._unit_tree(unit)
        tree = W.copy.deepcopy(_utree)
        ws = W.first(tree, "WeaponSlots")
        done = False
        if isinstance(ws, dict):
            for slot in W.all_of(ws, "WeaponSlot"):
                if not isinstance(slot, dict) or W.num_plain(W.gv(slot, "index")) != slot_index:
                    continue
                for pr in W.all_of(slot, "WeaponPreset"):
                    if not isinstance(pr, dict) or W.gvt(pr, "name") != preset_name:
                        continue
                    for w in W.all_of(pr, "Weapon"):
                        if isinstance(w, dict):
                            W.set_str(w, "emitter", emitter)
                            done = True
        if not done:
            raise KeyError("挂点 %s 上没有预设 %s（或没有 Weapon 节点）" % (slot_index, preset_name))
        self.aces.put(urel, tree)
        return {"unit": unit, "slot": slot_index, "preset": preset_name, "emitter": emitter, "done": done}

    def _kind_hardpoint_add_ammo(self, ch):
        """给挂点新增可挂弹药：复制已有武器 blk → 改名 → 挂到挂点。

        三步（全部只进内存，装机才落盘；rule：新块必须 deepcopy 真实节点）：
          a) aces：deepcopy 源武器文件整棵 blk 树 → rocket 块 bulletName 改名 → 存成
             新成员 <同目录>/<newId>.blk。
          b) aces：机体 blk 的挂点追加新预设（deepcopy 该 slot 现有 WeaponPreset，
             把其中 Weapon.blk 换成新文件、改预设名）。WeaponSlots 格式按 slotIndex，
             旧格式 weapon_presets 按 preset。
          c) char：wpcost/<unit>/weapons 加 <newId> 条目（deepcopy 源武器的
             isWeaponForCustomSlot 条目）+ custom_presets/slot[index] 追加新预设映射。
        """
        unit = ch["unit"]
        src_blk = ch["blk"]
        new_id = ch["newId"]
        slot_index = ch.get("slotIndex")
        if not src_blk or not new_id:
            raise KeyError("缺 blk / newId")
        src_rel = self.aces.resolve(src_blk)
        if not src_rel:
            raise KeyError(f"源武器不存在：{src_blk}")
        # ---- a) 复制武器文件（只建树；校验通过才登记 → 失败不留半成品）
        src_tree = self.aces.load(src_rel)
        base_rel = src_rel.rsplit("/", 1)[0]
        new_rel = base_rel + "/" + new_id + ".blk"
        if self.aces.resolve(new_rel):
            # 同一种弹药加多次时自动换名（_user → _user2 → _user3…），别报错打断操作
            _base = new_id
            _n = 2
            while self.aces.resolve(base_rel + "/" + f"{_base}{_n}" + ".blk"):
                _n += 1
            new_id = f"{_base}{_n}"
            new_rel = base_rel + "/" + new_id + ".blk"
        nt = W.copy.deepcopy(src_tree)
        rn = W.rocket_of(nt)
        if rn is not None:
            W.set_str(rn, "bulletName", new_id)
        # 源武器的挂载 trigger（导弹 aam / 空地 atgm / 火箭 rockets / 炸弹 bombs …）
        # 容器按它引用的弹药递归。挂载 Weapon 块的 trigger 必须匹配，否则游戏不识别。
        trig = W.weapon_trigger(src_tree, src_rel)
        is_container = W.weapon_category(src_tree, src_rel) == "container"
        if is_container:
            cref = W.gvt(src_tree, "blk") or ""
            if cref:
                try:
                    cref_tree = self.aces.load(self.aces.resolve(cref))
                    trig = W.weapon_trigger(cref_tree, cref)
                except Exception:
                    pass
        # 复合挂架（container）一次挂载 = 容器里 N 枚子炸弹/子导弹。
        # 单体弹药 sub_count=1；容器的子发数读容器 blk 顶层的 bullets（uk_spear_paveway_iv_x2 → 2）。
        sub_count = 1
        if is_container:
            _cb = W.num_plain(W.gv(src_tree, "bullets"))
            if _cb:
                sub_count = max(1, int(_cb))
        # ---- b) 挂到机体挂点（在 unit 树的深拷贝上改；全部自检通过才 put）
        urel, _utree = self._unit_tree(unit)   # 找不到机体 blk 就明确报错（别让 load(None) 抛文件错误）
        tree = W.copy.deepcopy(_utree)
        attached = None
        mount_count = 1                  # 该预设里新弹药挂几发（旧格式分支按 Weapon 节点数覆盖）
        preset_rel = None                # 旧格式：新建的 preset 文件（weaponPresets/<id>.blk）
        new_preset_tree = None
        weapon_holders = []              # 待写前自检的「含 Weapon 列表」节点
        ws = W.first(tree, "WeaponSlots")
        if slot_index is not None and isinstance(ws, dict):
            for slot in W.all_of(ws, "WeaponSlot"):
                if not isinstance(slot, dict):
                    continue
                if W.num_plain(W.gv(slot, "index")) != slot_index:
                    continue
                presets = W.all_of(slot, "WeaponPreset")
                if not presets or not isinstance(presets[0], dict):
                    continue
                # 模板优先级：
                #  1) 已装着源弹药的那个预设（图标/改装件/挂点数量最准）；
                #  2) 复合挂架（container）→ 本挂点里已挂 container 的预设。挂架的 emitter
                #     是「挂架发射节点」（EF-2000 的 spear_launcher_002 / pylon_brimstone_002），
                #     与单体炸弹的 emitter（1000lb_mk_83_002）不是一回事；iconType 也是 ×N 组图标。
                #     照抄单体炸弹骨架会把挂架摆到炸弹节点上（错位/挂不上）。
                #  3) trigger 与本弹药一致的预设；
                #  4) 第一个预设。
                tmpl = None
                for pr in presets:
                    if not isinstance(pr, dict):
                        continue
                    for w in W.all_of(pr, "Weapon"):
                        if isinstance(w, dict) and W.gvt(w, "blk") == src_blk:
                            tmpl = pr
                            break
                    if tmpl is not None:
                        break
                if tmpl is None and is_container:
                    tmpl_fallback = None
                    for pr in presets:
                        if not isinstance(pr, dict):
                            continue
                        for w in W.all_of(pr, "Weapon"):
                            if not isinstance(w, dict):
                                continue
                            wb = (W.gvt(w, "blk") or "").strip()
                            if not wb or wb == src_blk:
                                continue
                            try:
                                wt = self.aces.load(self.aces.resolve(wb))
                            except Exception:
                                continue
                            if W.weapon_category(wt, wb) != "container":
                                continue
                            if tmpl_fallback is None:
                                tmpl_fallback = pr
                            if (W.gvt(w, "trigger") or "") == trig:
                                tmpl = pr
                                break
                        if tmpl is not None:
                            break
                    if tmpl is None:
                        tmpl = tmpl_fallback
                if tmpl is None:
                    # 按武器类别判断 emitter 是否合适：导弹/炸弹→pylon/rail 挂架；火箭→pod；副油箱→drop_tank。
                    def _emit_fits(w):
                        em = (W.gvt(w, "emitter") or "").lower()
                        if not em:
                            return False
                        if trig in ("aam", "atgm", "bombs", "guided bombs"):
                            return ("pylon" in em or "rail" in em or "lgb" in em
                                    or "launcher" in em or "rack" in em or "hardpoint" in em)
                        if trig == "rockets":
                            return "pod" in em
                        if trig == "fuel tanks":
                            return "drop_tank" in em
                        return True
                    # 模板优先级：①trigger 一致且 emitter 合适 → ②emitter 合适（先救 emitter，
                    # 别让 AAM 落到火箭巢/副油箱节点）→ ③trigger 一致 → ④第一个预设。
                    def _pick(match_trig, match_emit):
                        for pr in presets:
                            if not isinstance(pr, dict):
                                continue
                            for w in W.all_of(pr, "Weapon"):
                                if not isinstance(w, dict):
                                    continue
                                ok_trig = ((W.gvt(w, "trigger") or "") == trig) if match_trig else True
                                ok_emit = _emit_fits(w) if match_emit else True
                                if ok_trig and ok_emit:
                                    return pr
                        return None
                    tmpl = _pick(True, True) or _pick(False, True) or _pick(True, False) or presets[0]
                new_preset = W.copy.deepcopy(tmpl)
                W.set_str(new_preset, "name", new_id)
                # 新挂载不能被改装件门槛挡住：模板可能带 reqModification（未研发→游戏里不显示）
                try:
                    new_preset.pop(Name.of("reqModification"), None)
                except Exception:
                    pass
                # 「＋弹药」= 挂 1 发新弹药到 1 个挂点。不能照抄模板的全部 Weapon
                # （否则把模板 4 枚炸弹全换成 4 发导弹）。只保留第一个 Weapon 作骨架。
                wnodes = [w for w in W.all_of(new_preset, "Weapon") if isinstance(w, dict)]
                if not wnodes:
                    raise KeyError(f"模板预设 {W.gvt(tmpl,'name')} 没有 Weapon 节点")
                one = W.copy.deepcopy(wnodes[0])
                for _bad in ("slot", "preset"):
                    try:
                        one.pop(Name.of(_bad), None)
                    except Exception:
                        pass
                # 骨架必须带 emitter（模型上的挂点节点名）。模板若是 slot/preset 交叉引用，
                # 照抄会得到「有槽位、挂不上」的空挂载 → 换一个真挂点骨架；找不到就报错。
                if not (W.gvt(one, "emitter") or "").strip():
                    alt = self._slot_mount_weapon(slot, skip_blk=src_blk)
                    if alt is not None:
                        one = alt
                if is_container:
                    # 容器发数由容器 blk 顶层的 bullets 决定；单体炸弹模板会带 bullets=1，
                    # 必须去掉，否则游戏按 1 发解析挂架（EF-2000 的 ×2/×3 挂架 Weapon 都不带 bullets）。
                    try:
                        one.pop(Name.of("bullets"), None)
                    except Exception:
                        pass
                W.set_str(one, "blk", new_rel)
                W.set_str(one, "trigger", trig)
                new_preset[Name.of("Weapon")] = [one]
                weapon_holders.append(new_preset)
                mount_count = 1
                cur = list(slot.get(Name.of("WeaponPreset")) or [])
                slot[Name.of("WeaponPreset")] = cur + [new_preset]
                attached = f"WeaponSlots[{slot_index}]"
                break
        if attached is None:
            wps = W.first(tree, "weapon_presets")
            if isinstance(wps, dict):
                # 旧格式：新建「挂载配置文件」weaponPresets/<newId>.blk（含 Weapon 块），
                # preset.blk 指向它。不能把 preset.blk 直接指向武器文件——
                # 武器文件（container/弹药）没有 Weapon 块，游戏会读成「无挂载」。
                tmpl_preset = None
                tmpl_weapon = None
                for p in W.all_of(wps, "preset"):
                    if not isinstance(p, dict):
                        continue
                    pb = W.gvt(p, "blk")
                    if not pb:
                        continue
                    try:
                        prel2 = self.aces.resolve(pb)
                        if not prel2:
                            continue
                        ptree2 = self.aces.load(prel2)
                        ws2 = W.all_of(ptree2, "Weapon")
                        if ws2 and isinstance(ws2[0], dict):
                            tmpl_preset = p
                            tmpl_weapon = W.copy.deepcopy(ws2[0])
                            break
                    except Exception:
                        continue
                if tmpl_weapon is None:
                    raise KeyError(f"{unit} 找不到可复制的 Weapon 模板 preset"
                                   "（该机没有可挂载的预设结构，不能挂弹药）")
                mount_count = 1
                # 旧格式（weapon_presets）的 Weapon 不能带 slot/preset（那是 WeaponSlots 专用），
                # 残留会让游戏解析成「无挂载」。
                for _bad in ("slot", "preset"):
                    try:
                        tmpl_weapon.pop(Name.of(_bad), None)
                    except Exception:
                        pass
                # 骨架必须是「真挂点」：带 emitter。像 il-2 这类单位的第一条预设是
                # Weapon{slot, preset} 交叉引用（没有 emitter），照抄 = 空挂载 → 换骨架。
                if not (W.gvt(tmpl_weapon, "emitter") or "").strip():
                    alt = self._old_mount_weapon(tree, src_blk)
                    if alt is not None:
                        tmpl_weapon = alt
                # 改 Weapon：blk = 新武器文件、trigger = 源武器类别对应值；容器则 emitter = 容器第一个 emitter
                W.set_str(tmpl_weapon, "blk", new_rel)
                W.set_str(tmpl_weapon, "trigger", trig)
                # 旧格式 AAM/ATGM 预设的标准形态（external + separate）；缺了列表能显示但很难挂上
                if trig in ("aam", "atgm"):
                    W.set_bool(tmpl_weapon, "external", True)
                    W.set_bool(tmpl_weapon, "separate", True)
                try:
                    nems = [W.gvt(e) for e in W.all_of(nt, "emitter")]
                    if nems:
                        W.set_str(tmpl_weapon, "emitter", nems[0])
                except Exception:
                    pass
                # 新配置文件只保留 Weapon（模板预设文件里的其它顶层键不能带过来，
                # 否则会把模板整机挂载也复制一份）
                preset_rel = "gamedata/flightmodels/weaponpresets/%s.blk" % new_id
                new_preset_tree = W.DictSection()
                new_preset_tree[Name.of("Weapon")] = [tmpl_weapon]
                weapon_holders.append(new_preset_tree)
                # 新 preset 条目**不能整条照抄模板**：模板的 weaponConfig 描述的是模板弹药
                # （工具/游戏两边都会按旧弹药解析 → 图标/数量错，严重时整条预设解析不出武器），
                # reqModification 还会把新挂载锁在无关改装件后面。这里重建 weaponConfig。
                preset_entry = W.copy.deepcopy(tmpl_preset)
                W.set_str(preset_entry, "name", new_id)
                W.set_str(preset_entry, "blk", preset_rel)
                try:
                    preset_entry.pop(Name.of("reqModification"), None)
                except Exception:
                    pass
                wc_node = W.first(preset_entry, "weaponConfig")
                if isinstance(wc_node, dict):
                    for _k2 in list(wc_node.keys()):
                        del wc_node[_k2]
                    cfg_w = W.DictSection()
                    W.set_str(cfg_w, "blk", new_rel)
                    W.set_float(cfg_w, "amountPerTier", 1.0)
                    _icon = ""
                    try:
                        _nnode = W.first(nt, "bomb")
                        if not isinstance(_nnode, dict):
                            _nnode = W.rocket_of(nt)
                        if isinstance(_nnode, dict):
                            _icon = str(W.gvt(_nnode, "iconType") or "")
                    except Exception:
                        _icon = ""
                    if _icon:
                        W.set_str(cfg_w, "iconType", _icon)
                    wc_node[Name.of("Weapon")] = [cfg_w]
                cur = list(wps.get(Name.of("preset")) or [])
                wps[Name.of("preset")] = cur + [preset_entry]
                attached = "weapon_presets/%s" % new_id
        if attached is None:
            raise KeyError(f"{unit} 没有可追加的挂点结构（WeaponSlots / weapon_presets 都没有）")
        # ---- b2) 写前自检（引擎口径）：预设里必须有「blk 能解析 + 有挂点 emitter」的 Weapon。
        # 造出空预设 = 游戏里多一个空挂载；宁可明确报错也不写。
        self._mount_selftest(weapon_holders, new_rel, unit)
        # ---- b3) 武器链完整性（弹体 + 模型 + emitter 在模型节点里）——断链直接拒绝写入
        self._validate_weapon_chain(unit, nt, new_rel, weapon_holders, tree)
        # 自检通过才登记进内存（此后不再有会失败的步骤）
        self.aces.put_new(new_rel, nt)
        if preset_rel:
            self.aces.put_new(preset_rel, new_preset_tree)
        for _rel in ([new_rel] + ([preset_rel] if preset_rel else [])):
            if _rel not in self.aces.paths():
                raise KeyError(f"挂载失败：新文件 {_rel} 未登记进归档成员表（引擎会读不到 → 空挂载）")
        self.aces.put(urel, tree)
        # ---- c) wpcost
        wkey = self.wpcost_key(unit)
        if wkey:
            wc = self.char.load(W.WPC)
            u = W.first(wc, wkey)
            ws2 = W.first(u, "weapons")
            if isinstance(ws2, dict):
                new_key = wpcost_weapon_key(new_rel)      # <目录>_<文件名>，游戏按它反查
                src_key = wpcost_weapon_key(src_rel)
                # 优先深拷贝「源弹药自己的」wpcost 条目（质量/伤害/mask/改装件才对得上）
                src_entry = W.first(ws2, src_key) if src_key != new_key else None
                if not isinstance(src_entry, dict):
                    for k in ws2.keys():
                        e = W.first(ws2, k)
                        if isinstance(e, dict) and bool(W.gv(e, "isWeaponForCustomSlot")):
                            src_entry = e
                            break
                if not isinstance(src_entry, dict) and attached \
                        and str(attached).startswith("weapon_presets/"):
                    # 旧格式单位找不到可抄的 isWeaponForCustomSlot 弹药条目时，补一个最小条目：
                    # 这类条目会被 buildWeaponsList 跳过（不占挂载列表一行），只给整机预设的
                    # sum_weapons 记账用；否则整机预设「有行无账目」，旧版工具的自检也要求它。
                    _node, _ = self._mount_ammo_node(new_rel)
                    _mask, _bt = self._weapon_kind_of(_node)
                    src_entry = W.DictSection()
                    W.set_bool(src_entry, "isWeaponForCustomSlot", True)
                    W.set_int(src_entry, "weaponmask", int(_mask or 0))
                    _mm = W.num_plain(W.gv(_node, "mass")) if isinstance(_node, dict) else None
                    if _mm:
                        W.set_float(src_entry, "totalBombRocketMass", float(_mm))
                        W.set_int(src_entry, "totalBombCount", 1)
                    _yy = W.num_plain(W.gv(_node, "explosiveMass")) if isinstance(_node, dict) else None
                    if _yy:
                        W.set_int(src_entry, "weaponDamage", int(round(float(_yy) * 100)))
                    if "aam" in _bt:
                        W.set_str(src_entry, "aamGuidanceType", "default")
                if isinstance(src_entry, dict) and W.first(ws2, new_key) is None:
                    ws2[Name.of(new_key)] = [W.copy.deepcopy(src_entry)]
                # 关键修复：新条目的 weaponmask/引导类型必须按「新弹药」的真实类别重算，
                # 不能照抄源条目（源条目可能是炸弹 mask=8，会把导弹也标成炸弹）。
                ent = W.first(ws2, new_key)
                if isinstance(ent, dict):
                    try:
                        node, _ = self._mount_ammo_node(new_rel)   # 容器按引用解出真实弹药
                        mask, bt = self._weapon_kind_of(node)
                        if mask:
                            W.set_int(ent, "weaponmask", int(mask))
                            if "aam" in bt and W.gvt(ent, "aamGuidanceType") is None:
                                W.set_str(ent, "aamGuidanceType", "default")
                        one_mass = W.num_plain(W.gv(node, "mass")) if isinstance(node, dict) else None
                        one_yield = W.num_plain(W.gv(node, "explosiveMass")) if isinstance(node, dict) else None
                        if one_mass:
                            # 复合挂架（container）一次挂 N 枚子炸弹 → 质量按子发数计
                            W.set_float(ent, "totalBombRocketMass",
                                        float(one_mass) * max(1, sub_count))
                        if is_container:
                            W.set_int(ent, "totalBombCount", int(max(1, sub_count)))
                        if one_yield:
                            W.set_int(ent, "weaponDamage", int(round(float(one_yield) * 100)))
                        # 新条目也别带改装件门槛；免费行不得带 maxCount/validIfBought
                        try:
                            ent.pop(Name.of("reqModification"), None)
                        except Exception:
                            pass
                        if (W.num_plain(W.gv(ent, "value")) or 0) <= 0:
                            for _bad in ("maxCount", "validIfBought"):
                                try:
                                    ent.pop(Name.of(_bad), None)
                                except Exception:
                                    pass
                    except Exception:
                        pass
                # 新条目的「类别专属字段」校正：源条目可能是 ATGM/AAM（atgmVisibilityType /
                # aamGuidanceType），照抄到炸弹行会让 UI 按另一套规则解析；核弹补 totalNuclearYield。
                try:
                    _n2, _ = self._mount_ammo_node(new_rel)
                    self._align_wpcost_ammo_fields(ent, nt, _n2)
                except Exception as _e2:
                    note(f"wpcost 弹药字段校正失败（不影响挂载本身）：{_e2!r}")
                cp = W.first(ws2, "custom_presets")
                if isinstance(cp, dict) and slot_index is not None:
                    for slot in W.all_of(cp, "slot"):
                        if not isinstance(slot, dict):
                            continue
                        if W.num_plain(W.gv(slot, "index")) != slot_index:
                            continue
                        subname = None
                        for k in slot.keys():
                            if str(k) != "index" and isinstance(W.first(slot, k), dict):
                                subname = str(k)
                                break
                        if subname:
                            nsub = W.copy.deepcopy(W.first(slot, subname))
                            for kk in list(nsub.keys()):
                                del nsub[kk]
                            # 数量 = 该预设里这个 ammoKey 的份数（= 挂了几发）
                            nsub[Name.of(new_key)] = [Int(max(1, mount_count))]
                            slot[Name.of(new_id)] = [nsub]
                        break
                # 旧格式单位（无 custom_presets）：游戏挂载列表来自 wpcost 的「整机预设」条目。
                # 注意：bf-109z 这类单位的整机预设**没有 sum_weapons 也有**，所以模板不能按
                # sum_weapons 找——取任意一个「非 custom」条目做骨架即可。
                if attached and str(attached).startswith("weapon_presets/") \
                        and W.first(ws2, new_id) is None:
                    tmpl = None
                    for k in ws2.keys():
                        e = W.first(ws2, k)
                        if not isinstance(e, dict):
                            continue
                        if bool(W.gv(e, "isWeaponForCustomSlot")):
                            continue
                        tmpl = e
                        break
                    if isinstance(tmpl, dict):
                        np = W.copy.deepcopy(tmpl)
                        # 统计字段必须按「新弹药的真实值」重算：容器（LAU-115×AIM-120 这类）
                        # 本身没有 bomb/rocket 块，要按 blk 引用递归解出里面的弹药；否则会沿用
                        # 模板的炸弹 mask/质量/伤害（实测容器 AAM 被写成 weaponmask=12 或 2）。
                        node_d, _ = self._mount_ammo_node(new_rel)
                        mask, bt = self._weapon_kind_of(node_d)
                        if mask:
                            W.set_int(np, "weaponmask", int(mask))
                        if "aam" in bt:
                            W.set_str(np, "aamGuidanceType", "default")
                        one_mass = W.num_plain(W.gv(node_d, "mass")) if isinstance(node_d, dict) else None
                        one_yield = W.num_plain(W.gv(node_d, "explosiveMass")) if isinstance(node_d, dict) else None
                        W.set_int(np, "totalBombCount", int(max(1, mount_count)))
                        if one_mass:
                            W.set_float(np, "totalBombRocketMass",
                                        float(one_mass) * max(1, mount_count))
                        if one_yield:
                            W.set_int(np, "weaponDamage", int(round(float(one_yield) * 100)))
                        # 自定义预设不该被改装件门槛挡掉
                        try:
                            np.pop(Name.of("reqModification"), None)
                        except Exception:
                            pass
                        # 普通整机预设行是「免费行」：原版 13353 条全是 value=0、且**不带**
                        # maxCount/validIfBought。maxCount 会被 wp_get_weapon_max_count 读走，
                        # 对局按「0/30」判弹药不足 → respawn.nut 弹 zero_ammo_warning 拒绝出击。
                        # 只有 value>0 的可购买挂载才允许带这两个字段。
                        W.set_int(np, "value", 0)
                        for _bad in ("maxCount", "validIfBought"):
                            try:
                                np.pop(Name.of(_bad), None)
                            except Exception:
                                pass
                        sw = W.first(np, "sum_weapons")
                        if isinstance(sw, dict):
                            for kk in list(sw.keys()):
                                del sw[kk]
                            sw[Name.of(new_key)] = [Int(max(1, mount_count))]
                        elif W.first(ws2, new_key) is not None:
                            # 模板没有 sum_weapons（如 me-262 的默认预设），但这次确实新建了
                            # 该弹药的 wpcost 条目 → 补一条账目，和带 sum_weapons 的原版整机预设
                            # 保持一致（旧格式整机预设的弹药统计就靠它）。
                            sw = W.DictSection()
                            sw[Name.of(new_key)] = [Int(max(1, mount_count))]
                            np[Name.of("sum_weapons")] = [sw]
                        self._mount_row_selftest(unit, new_id, np, tree)
                        # 类别专属字段校正（ATGM/AAM 可见性字段、核弹 yield）
                        try:
                            self._align_wpcost_ammo_fields(np, nt, node_d)
                        except Exception as _e3:
                            note(f"wpcost 整机预设字段校正失败（不影响挂载本身）：{_e3!r}")
                        ws2[Name.of(new_id)] = [np]
            self.char.put(W.WPC, wc)
        return {"blk": src_rel, "newRel": new_rel, "newId": new_id,
                "attached": attached, "wpcost": wkey, "newBlk": new_rel, "presetName": (new_id if attached else None),
                # 这次挂载写进了游戏挂载列表（aces 预设 + char wpcost）
                "mountedPoints": max(1, mount_count),
                "mountState": "已挂载 %d 个挂点（游戏内可见）" % max(1, mount_count),
                "containerState": "已写入容器"}

    def _kind_hardpoint_remove_ammo(self, ch):
        """从挂点删除弹药/预设：从机体 blk 的 WeaponSlots/WeaponPreset 或
        weapon_presets 里删掉匹配 blk 的 Weapon（预设空了就删整个 preset）；
        wpcost custom 条目同步删。"""
        unit = ch["unit"]
        blk = ch.get("blk") or ""
        slot_index = ch.get("slotIndex")
        preset_name = ch.get("presetName")
        _k, urel = self.unit_rel(unit)
        tree = self.aces.load(urel)
        removed = []

        def _strip_weapon(node):
            """从 node 的 Weapon 列表里删匹配 blk 的；返回删了几个。"""
            if not isinstance(node, dict):
                return 0
            wnodes = list(W.all_of(node, "Weapon"))
            nw = [w for w in wnodes if not isinstance(w, dict) or W.gvt(w, "blk") != blk]
            if len(nw) == len(wnodes):
                return 0
            node[Name.of("Weapon")] = nw
            return len(wnodes) - len(nw)

        sn = 0
        ws = W.first(tree, "WeaponSlots")
        if slot_index is not None and isinstance(ws, dict):
            for slot in W.all_of(ws, "WeaponSlot"):
                if not isinstance(slot, dict):
                    continue
                if W.num_plain(W.gv(slot, "index")) != slot_index:
                    continue
                cur = list(slot.get(Name.of("WeaponPreset")) or [])
                keep = []
                for pr in cur:
                    if not isinstance(pr, dict):
                        keep.append(pr)
                        continue
                    if preset_name and W.gvt(pr, "name") == preset_name:
                        removed.append(W.gvt(pr, "name"))
                        continue
                    if _strip_weapon(pr):
                        sn += 1
                        if not W.all_of(pr, "Weapon"):
                            removed.append(W.gvt(pr, "name"))
                            continue
                    keep.append(pr)
                slot[Name.of("WeaponPreset")] = keep
                break
        if sn == 0 and not removed:
            wps = W.first(tree, "weapon_presets")
            if isinstance(wps, dict):
                for pr in W.all_of(wps, "preset"):
                    if not isinstance(pr, dict):
                        continue
                    if preset_name and W.gvt(pr, "name") == preset_name:
                        removed.append(W.gvt(pr, "name"))
                        _pblk = W.gvt(pr, "blk")
                        _prel = self.aces.resolve(_pblk) if _pblk else None
                        if _prel:
                            _low = str(_prel).lower()
                            _toolmade = ("_user" in _low or _low.endswith(("_fix.blk", "_v2.blk"))
                                         or _low in {str(x).lower() for x in (self._mod_weapon_set() or ())})
                            if self._is_new_member(self.aces, _prel) or _toolmade:
                                self.aces.remove_new(_prel)   # 预设文件一起删，否则又成孤儿
                        continue
                    pblk = W.gvt(pr, "blk")
                    prel = self.aces.resolve(pblk) if pblk else None
                    if prel:
                        try:
                            ptree = self.aces.load(prel)
                            if _strip_weapon(ptree):
                                sn += 1
                                if W.all_of(ptree, "Weapon"):
                                    self.aces.put(prel, ptree)
                                else:
                                    removed.append(W.gvt(pr, "name"))
                        except Exception:
                            pass
                if removed:
                    cur = list(wps.get(Name.of("preset")) or [])
                    wps[Name.of("preset")] = [p for p in cur
                                               if not (isinstance(p, dict) and W.gvt(p, "name") in removed)]
        self.aces.put(urel, tree)
        # wpcost 同步：删预设条目 + 删该预设里的弹药引用 + 无人引用时删弹药条目
        if removed or blk:
            wkey = self.wpcost_key(unit)
            if wkey:
                wc = self.char.load(W.WPC)
                u = W.first(wc, wkey)
                ws2 = W.first(u, "weapons")
                if isinstance(ws2, dict):
                    names = {str(x) for x in removed}
                    if preset_name:
                        names.add(str(preset_name))
                    # 旧格式的 wpcost「整机预设行」必须一起删，否则游戏挂载列表里会留下
                    # 一行找不到同名预设的「孤儿行」（选中=空挂载/不可用）。
                    for _nm in list(names):
                        if _nm and _nm != "index" and W.first(ws2, _nm) is not None:
                            ws2.pop(Name.of(_nm), None)
                    akey = wpcost_weapon_key(blk) if blk else ""
                    cp = W.first(ws2, "custom_presets")
                    if isinstance(cp, dict):
                        for slot in W.all_of(cp, "slot"):
                            if not isinstance(slot, dict):
                                continue
                            for nm in list(names):          # 整条预设删掉
                                if nm and nm != "index" and W.first(slot, nm) is not None:
                                    slot.pop(Name.of(nm), None)
                            for k in list(slot.keys()):     # 预设里的弹药引用（派生键）
                                if str(k) == "index":
                                    continue
                                sub = W.first(slot, k)
                                if isinstance(sub, dict) and akey and W.first(sub, akey) is not None:
                                    del sub[Name.of(akey)]
                        used = False                        # 还有别的预设引用它吗
                        for slot in W.all_of(cp, "slot"):
                            for k in slot.keys():
                                if str(k) == "index":
                                    continue
                                sub = W.first(slot, k)
                                if isinstance(sub, dict) and akey and W.first(sub, akey) is not None:
                                    used = True
                        if akey and not used:
                            ws2.pop(Name.of(akey), None)
                    # ---- 删完必须重算幸存预设/条目的统计字段（写入侧 9269+ 是这么算的）：
                    #      weaponmask（各类别位或）/ totalBombCount（份数合计）/
                    #      totalBombRocketMass（质量合计）/ sum_weapons（悬空键清理）
                    _drop = set()
                    if akey:
                        _drop.add(str(akey))
                    try:
                        for k in list(ws2.keys()):
                            kk = str(k)
                            if kk == "index":
                                continue
                            row = W.first(ws2, k)
                            if not isinstance(row, dict) or bool(W.gv(row, "isWeaponForCustomSlot")):
                                continue
                            sw = W.first(row, "sum_weapons")
                            if not isinstance(sw, dict):
                                continue
                            for sk in list(sw.keys()):
                                skk = str(sk)
                                # 悬空账目（弹药条目已被删掉）与被删的那一项一起清掉
                                if skk in _drop or W.first(ws2, skk) is None:
                                    sw.pop(Name.of(skk), None)
                            cnt, mass, mask = 0, 0.0, 0
                            for sk in sw.keys():
                                skk = str(sk)
                                try:
                                    c = int(float(W.num_plain(W.gv(sw, sk)) or 0))
                                except Exception:
                                    c = 0
                                cnt += max(0, c)
                                ent = W.first(ws2, skk)
                                if isinstance(ent, dict):
                                    m1 = W.num_plain(W.gv(ent, "totalBombRocketMass"))
                                    mk = W.num_plain(W.gv(ent, "weaponmask"))
                                    if isinstance(m1, (int, float)):
                                        mass += float(m1)
                                    if isinstance(mk, (int, float)):
                                        mask |= int(mk)
                            try:
                                W.set_int(row, "totalBombCount", cnt)
                                W.set_float(row, "totalBombRocketMass", mass)
                                W.set_int(row, "weaponmask", mask)
                            except Exception:
                                pass
                    except Exception as e:
                        note(f"删挂载后重算 wpcost 统计失败：{e!r}")
                self.char.put(W.WPC, wc)
        return {"blk": urel, "removed": removed,
                "removedWeapons": sn}

    def _kind_hardpoint_replace(self, ch):
        """替换挂点上的弹药/挂架：把 Weapon.blk 从 oldBlk 改成 newBlk（新块用 put_new
        登记的新武器文件，或原版已有 blk）。支持 WeaponSlots 与 weapon_presets 两种格式。"""
        unit = ch["unit"]
        old_blk = ch.get("oldBlk") or ""
        new_blk = ch.get("newBlk") or ""
        slot_index = ch.get("slotIndex")
        preset_name = ch.get("presetName")
        if not old_blk or not new_blk:
            raise KeyError("缺 oldBlk / newBlk")
        _k, urel = self.unit_rel(unit)
        tree = self.aces.load(urel)
        replaced = 0

        def _swap(node):
            nonlocal replaced
            if not isinstance(node, dict):
                return
            for wnode in W.all_of(node, "Weapon"):
                if isinstance(wnode, dict) and W.gvt(wnode, "blk") == old_blk:
                    W.set_str(wnode, "blk", new_blk)
                    replaced += 1

        ws = W.first(tree, "WeaponSlots")
        if slot_index is not None and isinstance(ws, dict):
            for slot in W.all_of(ws, "WeaponSlot"):
                if not isinstance(slot, dict):
                    continue
                if W.num_plain(W.gv(slot, "index")) != slot_index:
                    continue
                for pr in W.all_of(slot, "WeaponPreset"):
                    if not isinstance(pr, dict):
                        continue
                    if preset_name and W.gvt(pr, "name") != preset_name:
                        continue
                    _swap(pr)
                break
        if replaced == 0:
            wps = W.first(tree, "weapon_presets")
            if isinstance(wps, dict):
                for pr in W.all_of(wps, "preset"):
                    if not isinstance(pr, dict):
                        continue
                    if preset_name and W.gvt(pr, "name") != preset_name:
                        continue
                    pblk = W.gvt(pr, "blk")
                    prel = self.aces.resolve(pblk) if pblk else None
                    if prel:
                        try:
                            ptree = self.aces.load(prel)
                            _swap(ptree)
                            if replaced:
                                self.aces.put(prel, ptree)
                        except Exception:
                            pass
        if replaced == 0:
            raise KeyError(f"没找到 oldBlk={old_blk}")
        self.aces.put(urel, tree)
        # ---- 同步 wpcost：ammoKey 改名 + 补新弹药条目
        # 否则游戏仍按旧 ammoKey 解析 → 改了等于没改。
        old_key = wpcost_weapon_key(old_blk)
        new_key = wpcost_weapon_key(new_blk)
        wkey = self.wpcost_key(unit)
        if wkey and old_key != new_key:
            wc = self.char.load(W.WPC)
            u = W.first(wc, wkey)
            ws2 = W.first(u, "weapons") if isinstance(u, dict) else None
            if isinstance(ws2, dict):
                base = W.first(ws2, old_key)
                if not isinstance(base, dict):
                    base = W.first(ws2, new_key)
                if isinstance(base, dict) and W.first(ws2, new_key) is None:
                    ws2[Name.of(new_key)] = [W.copy.deepcopy(base)]
                cp = W.first(ws2, "custom_presets")
                if isinstance(cp, dict) and slot_index is not None:
                    for slot in W.all_of(cp, "slot"):
                        if not isinstance(slot, dict):
                            continue
                        if W.num_plain(W.gv(slot, "index")) != slot_index:
                            continue
                        for pname in list(slot.keys()):
                            if str(pname) == "index":
                                continue
                            sub = W.first(slot, pname)
                            if not isinstance(sub, dict):
                                continue
                            if preset_name and str(pname) != preset_name:
                                continue
                            cnt = W.num_plain(W.gv(sub, old_key))
                            if cnt is not None:
                                sub[Name.of(new_key)] = [Int(int(cnt))]
                                sub.pop(Name.of(old_key), None)   # 旧的 ammoKey 清掉，避免被算成两份
                        break
                # 旧格式/整机预设：把 sum_weapons 里的旧弹药键改名（否则整机预设还指向旧弹）
                for k in ws2.keys():
                    e = W.first(ws2, k)
                    if not isinstance(e, dict) or bool(W.gv(e, "isWeaponForCustomSlot")):
                        continue
                    sw = W.first(e, "sum_weapons")
                    if not isinstance(sw, dict) or W.first(sw, old_key) is None:
                        continue
                    sw[Name.of(new_key)] = list(sw.get(Name.of(old_key)) or [])
                    sw.pop(Name.of(old_key), None)
            self.char.put(W.WPC, wc)
        return {"blk": urel, "old": old_blk, "new": new_blk, "replaced": replaced,
                "oldKey": old_key, "newKey": new_key}

    def _kind_era_armor_decor(self, ch):
        """装饰品爆反装甲化（路 A）：复制一个装饰品 blk，把它的 DamageParts 换成**真 ERA 字段**
        （armorClass=ERA_K_V + KE/CE + 等效厚度上限 + genericDamageMult + hp + stopChance），
        再登记进 char:config/attachable.blk（可贴/可买）与 lang:unlocks_attachables.csv（显示名）。

        为什么路 A 可行：装饰品的 DamageParts 本来就是**真伤害部件**（官方 489/489 个 attachable
        都带 armorClass+armorThickness），只是没带 ERA 专属字段；ERA 的防护就是同一层节点上的
        kineticProtectionEquivalent / cumulativeProtectionEquivalent / *EffectiveThicknessMax。

        8 槽上限说明（不在本 kind 里改）：客户端 `decoratorbasetype.nut` 的
        ATTACHABLES.getMaxSlots() = native get_max_num_attachables_slots()，引擎里**没有**
        set_allowed_attachables_count（只有 decals 有），所以脚本/数据层改不动 8。
        本 kind 用 `multi` 提供替代：**一次贴 = N 块爆反**（同一 attachable 里复制 N 份
        DamageParts 部件），8 槽 × N 即可等效突破。
        """
        unit = str(ch.get("unit") or "")  # 仅用于日志，attachable 是全局的
        src_id = str(ch.get("srcId") or "decor_era_kontakt_1").strip()
        new_id = str(ch.get("newId") or "decor_era_kontakt_1_armor").strip().lower()
        if not new_id or "/" in new_id:
            raise KeyError("newId 非法")
        try:
            ke = float(ch.get("ke") if ch.get("ke") not in (None, "") else 120)
            ce = float(ch.get("ce") if ch.get("ce") not in (None, "") else 450)
            hp = float(ch.get("hp") if ch.get("hp") not in (None, "") else 250)
            mass = float(ch.get("mass") if ch.get("mass") not in (None, "") else 45)
            limit = int(float(ch.get("limit") if ch.get("limit") not in (None, "") else 30))
            multi = int(float(ch.get("multi") if ch.get("multi") not in (None, "") else 1))
        except Exception as e:
            raise KeyError("数值字段非法：%s" % e)
        if multi < 1 or multi > 64:
            raise KeyError("multi 需在 1~64")
        label = str(ch.get("label") or "ERA Kontakt-1 (armored)")

        # ---- ① aces：复制装饰品 blk，换 DamageParts 为 ERA 规格 ----
        src_rel = self.aces.resolve("gamedata/attachables/%s.blk" % src_id)
        if not src_rel:
            raise KeyError("母体装饰品不存在：%s" % src_id)
        tree = W.copy.deepcopy(self.aces.load(src_rel))
        dp = W.first(tree, "DamageParts")
        if not isinstance(dp, dict):
            raise KeyError("母体没有 DamageParts：%s" % src_id)
        body = W.first(dp, "body")
        if not isinstance(body, dict):
            # 没有 body 就借一个（deepcopy 真实节点，绝不能裸 {}）
            raise KeyError("母体 DamageParts 没有 body 节点")
        # ERA 规格（数值与真爆反 T-90A era_hull_front 对齐：armorClass/KE/CE/厚度/hp/倍率/停止概率）
        W.set_str(body, "armorClass", "ERA_K_V")
        W.set_float(body, "kineticProtectionEquivalent", ke)
        W.set_float(body, "cumulativeProtectionEquivalent", ce)
        W.set_float(body, "genericEffectiveThicknessMax", max(ke * 1.08, 130.0))
        W.set_float(body, "cumulativeEffectiveThicknessMax", max(ce, 450.0))
        W.set_float(body, "armorThickness", 20.0)
        W.set_float(body, "genericDamageMult", 3.0)
        W.set_float(body, "hp", hp)
        W.set_float(body, "stopChanceOnDeadPart", 0.0)
        W.set_bool(body, "createSecondaryShatters", False)
        W.set_float(tree, "mass", mass)
        # multi：一次贴 = N 块（复制 body 部件，绕开 8 槽上限）
        if multi > 1:
            base_parts = [str(k) for k in dp.keys()]
            for n in range(2, multi + 1):
                try:
                    dp[Name.of("body_%d" % n)] = [W.copy.deepcopy(body)]
                except Exception:
                    pass
            # DamageEffects 也要覆盖新增部件（onKill cut=1 → 打掉消失）
            de = W.first(tree, "DamageEffects")
            if isinstance(de, dict):
                tmpl = W.first(de, "part")
                if isinstance(tmpl, dict):
                    for n in range(2, multi + 1):
                        try:
                            de[Name.of("part_%d" % n)] = [W.copy.deepcopy(tmpl)]
                            nd = W.first(de, "part_%d" % n)
                            W.set_str(nd, "name", "body_%d" % n)
                        except Exception:
                            pass
        new_rel = "gamedata/attachables/%s.blk" % new_id
        self.aces.put_new(new_rel, tree)

        # ---- ② char：登记进 attachable.blk（可买可贴：costGold=0、去掉 hideUntilUnlocked） ----
        ab = self.char.load("config/attachable.blk")
        entry = W.first(ab, src_id)
        node = W.copy.deepcopy(entry) if isinstance(entry, dict) else W.DictSection()
        W.set_str(node, "category", "other")
        W.set_int(node, "costGold", 0)
        W.set_int(node, "limit", max(1, limit))
        W.set_str(node, "unitType", "tank")
        try:
            node.pop(Name.of("hideUntilUnlocked"), None)
        except Exception:
            pass
        try:
            node.pop(Name.of("unlock"), None)
        except Exception:
            pass
        ab[Name.of(new_id)] = [node]
        self.char.put("config/attachable.blk", ab)

        # ---- ③ lang：显示名（否则界面显示 key） ----
        # 装饰品名字在 lang/unlocks_attachables.csv，键是 `attachables/<id>`（**裸键，不带
        # modification/ 前缀**）。lang_add_key 走的是 modification/weaponry 模式，套不上这里，
        # 所以直接克隆母体那行、换键名和中文列。
        langr = None
        try:
            rows, bom = W.lang_rows(self.lang, "lang/unlocks_attachables.csv")
            src_key = "attachables/" + src_id
            new_key = "attachables/" + new_id
            import csv as _csv
            idx = None
            for i, ln in enumerate(rows):
                k = ln.split(";")[0].strip().strip('"')
                if k == src_key:
                    idx = i
                    break
            if idx is None:
                langr = {"error": "母体 %s 在 unlocks_attachables.csv 里没有名字行" % src_key}
            else:
                cells = next(_csv.reader([rows[idx]], delimiter=";", quotechar='"'))
                # 列顺序（实测表头）：ID,English,French,Italian,German,Spanish,Russian,Polish,Czech,
                # Turkish,Chinese,Japanese,Portuguese,Ukrainian,Serbian,Hungarian,Korean,Belarusian,Croatian…
                if len(cells) > 2:
                    cells = list(cells)
                    cells[0] = new_key
                    cells[1] = label              # English
                    if len(cells) > 10:
                        cells[10] = label         # Chinese
                    if len(cells) > 11:
                        cells[11] = label         # Japanese
                    import io as _io
                    buf = _io.StringIO()
                    _csv.writer(buf, delimiter=";", quotechar='"', lineterminator="").writerow(cells)
                    rows.append(buf.getvalue())
                    data = ("\r\n".join(rows) + "\r\n").encode("utf-8")
                    if bom:
                        data = b"\xef\xbb\xbf" + data
                    self.lang.put("lang/unlocks_attachables.csv", data)
                    langr = {"file": "lang/unlocks_attachables.csv", "keys": [new_key]}
                else:
                    langr = {"error": "母体名字行格式异常（列太少）"}
        except Exception as e:
            langr = {"error": str(e)[:160]}

        return {"ok": True, "unit": unit, "srcId": src_id, "newId": new_id,
                "acesRel": new_rel, "multi": multi,
                "fields": {"armorClass": "ERA_K_V", "ke": ke, "ce": ce, "hp": hp,
                           "mass": mass, "limit": limit, "label": label},
                "lang": langr,
                "slotLimitNote": ("装饰品槽位上限 8 在客户端 native "
                                  "get_max_num_attachables_slots() 里，脚本/数据层改不动；"
                                  "本工具用 multi=%d 让「一次贴=%d 块爆反」绕开它。" % (multi, multi)),
                "install": {"aces": new_rel, "char": "config/attachable.blk",
                            "lang": (langr or {}).get("file") if isinstance(langr, dict) else "lang/unlocks_attachables.csv"}}

    def _kind_nest_rack(self, ch):
        """一键套娃：把一个复合挂架（container）按层数套起来，最内层换成目标导弹，
        再把成品逐挂点复制、写进**新建**的预设编组（不动原厂 default）。

        payload:
          unit      载具 id
          rackBlk   母体复合挂架（container，如 9m120_x8_ataka_user.blk）
          ammoBlk   目标导弹/火箭武器 blk（如 us_aim_120d.blk）
          layers    套娃次数 0~5：
                    0 = 挂架 → 导弹（每挂点 per 发）
                    1 = 挂架 → 挂架 → 导弹（per²）
                    2 = per³ … 依此类推
          slots     要挂的挂点 index 列表（前端传；不传则报错，避免误挂全部）
          groupName 新编组名（默认 <rack>_<layers>）
          baseId    中间容器 id 前缀（默认 zz_taowa）

        复用现有链路：custom_weapon(容器) → rack_set_ammo(规范化 trigger/iconType+wpcost)
        → preset_group_new(建空组) → 逐挂点 hardpoint_add_ammo + preset_group_set_ammo。
        """
        unit = str(ch.get("unit") or "").strip()
        if not unit:
            raise KeyError("缺 unit")
        rack = str(ch.get("rackBlk") or "").strip()
        ammo = str(ch.get("ammoBlk") or "").strip()
        if not rack or not ammo:
            raise KeyError("缺 rackBlk / ammoBlk")
        try:
            layers = int(ch.get("layers") or 0)
        except Exception:
            raise KeyError("layers 不是有效数字：%s" % (ch.get("layers"),))
        if layers < 0 or layers > 5:
            raise KeyError("套娃次数需在 0~5（>3 发数会爆炸到几万发，注意重量）")
        rrel = self.aces.resolve(rack)
        if not rrel:
            raise KeyError("挂架不存在：%s" % rack)
        arel = self.aces.resolve(ammo)
        if not arel:
            raise KeyError("目标弹药不存在：%s" % ammo)
        rtree = self.aces.load(rrel)
        if not bool(W.gv(rtree, "container")):
            raise KeyError("%s 不是复合挂架（container）" % rack)
        per = W.num_plain(W.gv(rtree, "bullets"))
        try:
            per = max(1, int(per or 1))
        except Exception:
            per = 1
        slots_raw = ch.get("slots")
        if not isinstance(slots_raw, (list, tuple)) or not slots_raw:
            raise KeyError("缺 slots（要挂哪些挂点）")
        slots = []
        for x in slots_raw:
            try:
                slots.append(int(x))
            except Exception:
                continue
        if not slots:
            raise KeyError("slots 里没有有效挂点号")
        base = "".join(c for c in str(ch.get("baseId") or "zz_taowa") if c.isalnum() or c in "_-")
        group = str(ch.get("groupName") or "").strip() or ("%s_taowa_%d" % (unit, layers))

        # ---- ① 逐层套容器：chain[0]=最内层(引用目标弹)，最后一个=外层
        chain = []
        prev = arel
        for n in range(layers + 1):
            nid = "%s_%d_%d" % (base, layers, n + 1)
            r = self._kind_custom_weapon({"unit": unit, "blk": rrel, "newId": nid, "mode": "conv",
                                          "isContainer": True, "refBlk": prev, "bullets": per})
            new_rel = r.get("newRel")
            if not new_rel:
                raise KeyError("内层容器 %s 创建失败" % nid)
            self._kind_rack_set_ammo({"unit": unit, "rackBlk": new_rel,
                                      "ammoBlk": prev, "bullets": per})
            prev = new_rel
            chain.append(new_rel)
        outer = prev

        # ---- ② 新建空编组（不碰 default）
        self._kind_preset_group_new({"unit": unit, "name": group, "ammos": {}})

        # ---- ③ 逐挂点：复制成品容器 → 挂上 → 写进新编组
        mounted = []
        for si in slots:
            nid = "%s_s%d" % (base, si)
            ad = self._kind_hardpoint_add_ammo({"unit": unit, "blk": outer,
                                                "newId": nid, "slotIndex": si})
            am = ad.get("newBlk") or outer
            self._kind_preset_group_set_ammo({"unit": unit, "name": group, "ammo": am,
                                              "slot": si, "preset": ad.get("presetName") or "",
                                              "delta": 1})
            mounted.append({"slot": si, "blk": am, "preset": ad.get("presetName") or ""})
        per_slot = per ** (layers + 1)
        return {"group": group, "layers": layers, "rack": rrel, "ammo": arel,
                "chain": chain, "perSlot": per, "perSlotTotal": per_slot,
                "slots": slots, "mounted": mounted,
                "total": per_slot * len(slots),
                "note": "已套 %d 层：每挂点 %d×%d^%d = %d 发；编组 %s 已建好（原厂 default 未动）"
                        % (layers + 1, per, per, layers, per_slot, group)}

    def _kind_rack_set_ammo(self, ch):
        """改复合挂架（container）引用的弹药 = 改 container blk 的 blk 字段。
        这是「修改」挂架的子集弹药（挂架的 children），不是新建预设。"""
        rack_blk = ch["rackBlk"]
        ammo_blk = ch["ammoBlk"]
        rel = self.aces.resolve(rack_blk)
        if not rel:
            raise KeyError(f"挂架不存在：{rack_blk}")
        tree = self.aces.load(rel)
        if not bool(W.gv(tree, "container")):
            raise KeyError(f"{rack_blk} 不是 container 复合挂架")
        ar = self.aces.resolve(ammo_blk)
        if not ar:
            raise KeyError(f"弹药不存在：{ammo_blk}")
        old = W.gvt(tree, "blk")
        # 换弹不能只改 blk：容器是「用 old 母体复制出来的」，它自己还带着母体的外观/挂载字段，
        # 游戏里就出现「制导变成新弹了，但模型还是老弹」。这里按新弹药重算容器骨架：
        #   blk=引用弹药 / trigger=挂载类型 / iconType=图标，并清掉母体残留的外观字段。
        W.set_str(tree, "blk", ar)
        try:
            _at = self.aces.load(ar)
            _trig = W.weapon_trigger(_at, ar)
            if _trig:
                W.set_str(tree, "trigger", _trig)
            _icon = (W.gvt(_at, "iconType") or "")
            if not _icon:
                _rn = W.rocket_of(_at) or W.first(_at, "bomb")
                _icon = W.gvt(_rn, "iconType") if isinstance(_rn, dict) else ""
            if _icon:
                W.set_str(tree, "iconType", _icon)
        except Exception:
            pass
        # 可选：同时改发数（bullets）——「全部换成 ×8 联装」这类需求
        _b = ch.get("bullets")
        if _b not in (None, ""):
            try:
                W.set_int(tree, "bullets", int(float(_b)))
            except Exception:
                pass
        self.aces.put(rel, tree)
        # ---- 同步该挂架在 wpcost 里的账目（数量/质量/类别位），否则统计全是旧的
        synced = None
        unit = ch.get("unit")
        wkey = self.wpcost_key(unit) if unit else None
        if wkey:
            try:
                key = wpcost_weapon_key(rack_blk)   # 要更新的是「挂架容器」的账目，不是弹药自己的
                wc = self.char.load(W.WPC)
                u = W.first(wc, wkey)
                ws2 = W.first(u, "weapons") if isinstance(u, dict) else None
                entry = W.first(ws2, key) if isinstance(ws2, dict) else None
                if isinstance(entry, dict):
                    d = self._weapon_detail(ar)
                    node = d.get("bomb") or d.get("rocket") or {}
                    one_mass = node.get("mass") if isinstance(node, dict) else None
                    n = W.num_plain(W.gv(tree, "bullets")) or 1
                    mask = {"bomb": 8, "rocket": 32, "atgm": 64, "aam": 128,
                            "guided_bomb": 512, "gunpod": 1024}.get(d.get("category"))
                    W.set_int(entry, "totalBombCount", int(n))
                    if one_mass:
                        W.set_float(entry, "totalBombRocketMass", float(one_mass) * n)
                    if mask:
                        W.set_int(entry, "weaponmask", mask)
                    self.char.put(W.WPC, wc)
                    synced = {"key": key, "count": int(n), "mask": mask}
            except Exception as _e:
                synced = {"error": repr(_e)}
        return {"rack": rel, "old": old, "ammo": ar, "wpcost": synced}

    def _kind_bullet_add(self, ch):
        """按弹种分类添加弹药：把全局弹药库里的任意一发原版弹复制进当前载具的
        某门炮某条弹链（源 = sourceBlk/sourceBelt/sourceIndex，来自 /api/ammo-library；
        目标 = blk/belt）。deepcopy 源弹 → 改 bulletName →（可选）覆盖 fields →
        追加到目标弹链 → 补 lang。新块必须 deepcopy 真实节点（裸 {} 会被静默丢弃）。"""
        target_rel, tgun = self._gun(ch["blk"])
        tbelt = self._belt(tgun, ch["belt"])
        src_blk = ch.get("sourceBlk")
        if not src_blk:
            raise KeyError("缺 sourceBlk（弹药库来源炮文件）")
        src_rel = self.aces.resolve(src_blk)
        if not src_rel:
            raise KeyError(f"来源炮文件不存在：{src_blk}")
        sgun = self.aces.load(src_rel)
        sbelts = W.gun_belts(sgun)
        want = ch.get("sourceBelt")
        sbelt = next((b for b in sbelts if b["id"] == want), None) \
            or (sbelts[0] if sbelts else None)
        if not sbelt:
            raise KeyError("来源炮没有弹链")
        idx = int(ch.get("sourceIndex") or 0)
        if idx >= len(sbelt["bullets"]) or not isinstance(sbelt["bullets"][idx], dict):
            raise KeyError("来源弹序号越界")
        srcb = sbelt["bullets"][idx]
        base = W.gvt(srcb, "bulletName") or W.gvt(srcb, "bulletType") or "shell"
        new_id = ch.get("newId") or f"{base}_user"
        nb = W.copy.deepcopy(srcb)
        W.set_str(nb, "bulletName", new_id)
        _bt_warn = None
        # 弹种类型必须真实存在于 damage_model/projectile_types/（含炮射导弹 atgm_*_tank）。
        # 以前允许随便覆盖 bulletType → 写成不存在的类型，游戏里这发弹直接无效/看不见（写坏）。
        _want_bt = str(ch.get("bulletType") or "").strip()
        if _want_bt:
            try:
                _pt = self.aces.resolve("gamedata/damage_model/projectile_types/%s.blk" % _want_bt)
            except Exception:
                _pt = None
            if not _pt:
                raise ValueError(
                    "bulletType「%s」在 gamedata/damage_model/projectile_types/ 里不存在，"
                    "写进去这发弹在游戏里会失效。炮射导弹要用 atgm_he_tank / atgm_ke_tank / "
                    "atgm_tandem_tank / atgm_vt_fuze_tank（写之前先在弹药库挑一发已有的炮射导弹，"
                    "整节点复制会连制导参数一起带过来）。" % _want_bt)
            W.set_str(nb, "bulletType", _want_bt)
        # 引导类弹药提示：炮射导弹/导弹的制导在 bullet 节点里（guidance/seeker/…），
        # 复制整节点就够；但**坦克炮**只能用 atgm_*_tank 系列，飞机挂的 AAM/AGM 不能塞进炮膛。
        _src_bt = str(W.gvt(srcb, "bulletType") or "").lower()
        _guided = (_src_bt.startswith(("atgm", "sam", "aam", "agm")) or
                   isinstance(W.first(srcb, "guidance"), dict) or
                   isinstance(W.first(srcb, "seeker"), dict))
        if _guided:
            _is_tank_gun = "groundmodels_weapons" in str(target_rel).lower() or \
                str(ch.get("unitKin") or "") in ("tank",)
            if _is_tank_gun and not _src_bt.startswith("atgm"):
                _bt_warn = ("这是一发引导弹药（%s），但坦克炮只能用 atgm_*_tank 系列的炮射导弹；"
                            "建议改从已带炮射导弹的坦克炮（如 125mm_2A46 系）里复制那条弹。"
                            % (_src_bt or "guided"))
            elif not _is_tank_gun and _src_bt.startswith("atgm"):
                _bt_warn = ("atgm 炮射导弹是坦克炮专用弹种；飞机/直升机请用「挂载」页挂 AGM/AAM 武器，"
                            "不要把它当机炮弹链里的弹。")
        fields = {k: v for k, v in (ch.get("fields") or {}).items() if v not in (None, "")}
        if fields:
            W.set_bullet(nb, fields=fields)
        if ch.get("bulletCount") not in (None, ""):
            W.set_int(nb, "bulletCount", int(float(ch["bulletCount"])))
        shat = ch.get("shatter") or {}
        if shat.get("countPortion") not in (None, "") or shat.get("useRealShatters") is not None:
            dmg, _p = W._damage_root(nb)
            sh = W.first(dmg, "shatter") if dmg is not None else None
            if isinstance(sh, dict):
                if shat.get("countPortion") not in (None, ""):
                    W.set_float(sh, "countPortion", float(shat["countPortion"]))
                if shat.get("useRealShatters") is not None:
                    W.set_bool(sh, "useRealShatters", bool(shat["useRealShatters"]))
        # ★玩家反馈 bug：目标弹链是 <default>（炮文件顶层 bullet）时，旧实现直接往顶层追加 →
        # 炮文件是全库共享的，所有用这门炮的车/弹链都会被带上这发弹，表现就是
        # "只给一条弹链加了 1 种，游戏里却打出好多种"。
        # 改为：自动建一条**具名 section**（<new_id>_belt），内容 = 原默认弹链的弹 + 这发新弹，
        # 只影响这一条新弹链，不污染共享顶层 bullet。
        _auto_section = None
        if tbelt["kind"] == "default":
            # 知识库结论（docs/经验/新建弹药链路.md §2 P0-2 / §8-2）：
            # `<default>` 只是顶层 bullet 的虚拟 id，不能当 section 模板、也绝不能往顶层追加
            # （顶层 bullet 是全库共享的"默认弹链"，追加后所有用这门炮的车都会被带上 →
            # 玩家看到的"只加 1 种却打出好多种"）。
            # 正确做法（同库 §275「单发 + register 自动建同名 section」）：
            # **section 名必须等于 new_id**，因为游戏是用 modifications.blk 的
            # effects.additiveBulletMod = new_id 去找同名 section 的；名字对不上 → not found bullets。
            _auto_section = new_id
            _exist_sec = W.first(tgun, _auto_section)
            if isinstance(_exist_sec, dict) and _exist_sec.get(Name.of("bullet")) is not None:
                cur = list(_exist_sec.get(Name.of("bullet")) or [])
                _exist_sec[Name.of("bullet")] = cur + [nb]
            else:
                _sec = W.DictSection()
                _copied = [W.copy.deepcopy(b) for b in (tbelt.get("bullets") or [])
                           if isinstance(b, dict)]
                _sec[Name.of("bullet")] = _copied + [nb]
                tgun[Name.of(_auto_section)] = [_sec]
        else:
            cur = list(tbelt["node"].get(Name.of("bullet")) or [])
            tbelt["node"][Name.of("bullet")] = cur + [nb]
        self.aces.put(target_rel, tgun)

        def _mirror(t, _p):
            # 孪生炮文件里同一条弹链也要有这发弹，否则游戏挑到另一份文件时看不到
            if _auto_section:
                # 具名 section 镜像：section 名 = new_id（与 additiveBulletMod 同名才解析得到）
                _tnode = W.copy.deepcopy(nb)
                _tsec0 = W.first(t, _auto_section)
                if isinstance(_tsec0, dict) and _tsec0.get(Name.of("bullet")) is not None:
                    _cur2 = list(_tsec0.get(Name.of("bullet")) or [])
                    _tsec0[Name.of("bullet")] = _cur2 + [_tnode]
                    return True
                _tdef = next((b for b in W.gun_belts(t) if b["kind"] == "default"), None)
                _tsec = W.DictSection()
                _tcopied = [W.copy.deepcopy(b) for b in ((_tdef or {}).get("bullets") or [])
                            if isinstance(b, dict)]
                _tsec[Name.of("bullet")] = _tcopied + [_tnode]
                t[Name.of(_auto_section)] = [_tsec]
                return True
            tb = next((b for b in W.gun_belts(t) if b["id"] == tbelt["id"]), None)
            if tb is None:
                return None
            node = W.copy.deepcopy(nb)
            if tb["kind"] == "default":
                cur = list(t.get(Name.of("bullet")) or [])
                t[Name.of("bullet")] = cur + [node]
            else:
                cur = list(tb["node"].get(Name.of("bullet")) or [])
                tb["node"][Name.of("bullet")] = cur + [node]
            return True

        tw = self._mirror_weapon_edit(self._twin_weapon_rels(target_rel), _mirror, None, "bullet_add")
        labels = ch.get("label") or new_id
        shorts = ch.get("short") or labels
        langr = W.lang_add_key(self.lang, base, new_id, label_cn=labels,
                               short_cn=shorts, prefer="weaponry")
        # 一键登记到「本车」wpcost（前端弹种对话框默认勾选）：
        # bullet_add 只把弹写进**共享炮文件**；不登记 wpcost 的话本车改装/弹药页选不到，
        # 用户还得手动再点一次「＋ 加入此炮弹」。这里直接复用 _register_ammo：
        #   ① char:wpcost/<本车>/modifications/<new_id>（**只写本车**，绝不改炮文件、不污染别的车）
        #   ② char:config/modifications.blk/<new_id>：effects.additiveBulletMod = new_id
        #   ③ lang + _ammo_unlocks.json 记账（以后删弹只允许删这里记过的）
        # 失败不影响加弹本身，把错误放进返回体让前端提示。
        _wreg = None
        # ★ src_mod 必须优先用**来源弹链 id**（如炮射导弹的 `125mm_ussr_ATGM`），而不是 bulletName：
        #   _register_ammo 靠 _ammo_def_map 的 belt2keys 反查改装定义；bulletName（如 125mm_9m_119m1）
        #   不在弹链表里 → 会退回「同车任意弹药条目」当模板 → 登记出来的改装件图标/名称/类别都是别
        #   的弹种（用户看起来就像"炮射导弹坏了/图标不对/像滚木"）。用弹链 id 才能拿到 ATGM 自己的定义。
        if ch.get("unit") and ch.get("registerWpcost") is not False:
            try:
                _src_mod = (str(ch.get("sourceBelt") or "")
                            or str(getattr(sbelt, "get", lambda *_: "")("id") or "")
                            or str(W.gvt(srcb, "bulletName") or ""))
                _wreg = self._register_ammo(ch["unit"], _src_mod, new_id, labels, shorts, 0)
            except Exception as _re:
                _wreg = {"ok": False, "error": str(_re)[:200]}
        out = {"blk": target_rel, "belt": (_auto_section or tbelt["id"]), "newId": new_id,
               "sourceBlk": src_rel, "lang": langr}
        if _auto_section:
            out["autoSection"] = True
            out["note"] = ("目标原来是默认弹链（顶层 bullet，全库共享，见 docs/经验/新建弹药链路.md §2 P0-2）。"
                           "为避免污染其它车，已在炮文件里新建/复用与弹药同名的 section「%s」并把新弹放进去"
                           "（游戏靠 additiveBulletMod 同名解析）；游戏里请在该炮的弹药选择里选这条弹链。"
                           % _auto_section)
        if tw:
            out["twins"] = tw
        if _bt_warn:
            out["warning"] = _bt_warn
        if _wreg is not None:
            out["wpcostRegister"] = _wreg
        # 诊断：guided 弹（炮射导弹/导弹）是否把制导块完整带过来了（deepcopy 正常应全 True）
        try:
            _rk = W.first(nb, "rocket")
            _gd = W.first(_rk, "guidance") if isinstance(_rk, dict) else None
            out["guidanceKept"] = {
                "guided": bool(isinstance(_gd, dict) or W.first(nb, "seeker") is not None),
                "guidanceType": str(W.gvt(_rk, "guidanceType") or W.gvt(nb, "guidanceType") or ""),
                "beamRider": bool(isinstance(_gd, dict) and W.first(_gd, "beamRider") is not None),
                "lineOfSight": bool(isinstance(_gd, dict) and W.first(_gd, "lineOfSightAutopilot") is not None),
            }
            # 炮射导弹/导弹登记告警：本车改装表里没有对应定义时会退回"同车任意弹药条目"当模板，
            # 游戏里这件改装件会显示成那门弹（图标/名称不对，用户会以为"炮射导弹坏了/滚木"）。
            _gf = out["guidanceKept"]["guided"]
            if _gf and isinstance(_wreg, dict) and not _wreg.get("ok") is False:
                _lf = ((_wreg.get("lang") or {}).get("fallback"))
                if _lf:
                    out["warning"] = ("这门炮射导弹在本车的改装表里没有现成定义，登记时借用了近似弹药条目当模板："
                                      "游戏里图标/名称可能显示成别的弹种（功能仍以弹种类型为准）。"
                                      "想完全对得上，请从本车已有炮射导弹的炮复制，或到游戏改装界面确认一次。")
        except Exception:
            pass
        return out

    def ammo_chain_diagnose(self, unit):
        """诊断：本车自制弹药在「炮文件 → 孪生 → 本车 wpcost → 后端 catalog → lang」这条链上缺哪一环。

        用户报「局内不显示自制弹药/弹链」时用它定位（返回每发自制弹的逐环状态）。
        """
        import re as _re
        out = {"unit": unit, "items": [], "notes": []}
        try:
            rel, t = self._unit_tree(unit)
        except Exception as e:
            return {"error": "找不到载具：%r" % (e,)}
        # 1) 收集本车武器文件里所有 *_user\d* 弹（含弹链 section / 顶层 bullet）
        gun_rels = []
        try:
            cw = W.first(t, "commonWeapons")
            for w in (W.all_of(cw, "Weapon") if isinstance(cw, dict) else []):
                b = W.gvt(w, "blk")
                if b:
                    r = self.aces.resolve(str(b))
                    if r:
                        gun_rels.append(r)
        except Exception:
            pass
        if not gun_rels:
            out["notes"].append("该车遍历不到 commonWeapons/Weapon/blk（飞机/挂载请用挂载页诊断）")
        # 2) wpcost 已登记条目
        wm = {}
        try:
            wc = self.char.load(W.WPC)
            wm = W.first(W.first(wc, self.wpcost_key(unit)), "modifications") or {}
        except Exception:
            pass
        # 3) 后端 catalog modules
        cat_mods = {}
        try:
            cat = json.loads((self._tool_data_dir() / "modification-catalog.json").read_text(
                encoding="utf-8-sig"))
            cat_mods = (((cat.get("units") or {}).get(self._canon_unit(unit)) or {}).get("modules") or {})
        except Exception:
            pass
        # 4) lang 行（粗略包含匹配）
        lang_txt = ""
        try:
            rows, _bom = W.lang_rows(self.lang, "lang/units_weaponry.csv")
            lang_txt = "\n".join(rows)
        except Exception:
            pass
        seen = set()
        for gr in gun_rels:
            try:
                gt = self.aces.load(gr)
            except Exception:
                continue
            for belt in W.gun_belts(gt):
                for bn in belt["bullets"]:
                    if not isinstance(bn, dict):
                        continue
                    name = str(W.gvt(bn, "bulletName") or "")
                    if not name or not _re.search(r"_user\d*$", name.lower()):
                        continue
                    if name in seen:
                        continue
                    seen.add(name)
                    tw = self._twin_weapon_rels(gr) or []
                    tw_ok = []
                    for tr in tw:
                        try:
                            tt = self.aces.load(tr)
                            ok = any(str(W.gvt(x, "bulletName") or "") == name
                                     for bb in W.gun_belts(tt) for x in bb["bullets"]
                                     if isinstance(x, dict))
                            tw_ok.append({"blk": tr, "has": bool(ok)})
                        except Exception:
                            tw_ok.append({"blk": tr, "has": None})
                    out["items"].append({
                        "bulletName": name, "gun": gr, "belt": belt["id"],
                        "inWpcost": bool(W.first(wm, name) is not None),
                        "inCatalog": bool(str(name).lower() in {str(k).lower() for k in cat_mods}),
                        "inLang": name in lang_txt or name.rsplit("_user", 1)[0] in lang_txt,
                        "twins": tw_ok,
                        "missing": [k for k, v in (
                            ("wpcost", bool(W.first(wm, name) is not None)),
                            ("catalog", bool(str(name).lower() in {str(k).lower() for k in cat_mods})),
                            ("lang", name in lang_txt or name.rsplit("_user", 1)[0] in lang_txt),
                        ) if not v],
                    })
        if not out["items"]:
            out["notes"].append("本车炮文件里没有 *_user 自制弹（可能还没加，或加在别的车共用的炮文件里）")
        out["note"] = ("missing 里列的任何一环都会让游戏里不显示/选不到这发弹："
                       "wpcost=游戏改装/弹药页看不到；catalog=离线后端不认；lang=名字/图标缺失。"
                       "修：POST /api/modification-sync/repair {unit} 会补 catalog/研究-拥有，"
                       "wpcost/lang 需重新点一次加弹或在「弹药」页登记。")
        return out

    def ammo_chain_repair(self, unit, blk=None, bullet_name=None):
        """修复"局内看不到自制弹"：按 ammo_chain_diagnose 的 5 环把缺的补上。

        能补：孪生炮文件镜像 / 本车 wpcost 登记 / lang 名称 / 后端 catalog（走 _sync_tool_modifications）。
        不能补：炮文件里根本没有这发弹（aces 被覆盖/没装机）→ 返回 needReadd，让玩家重新加弹+保存并安装。
        """
        import re as _re
        bullet_name = str(bullet_name or "").strip()
        if not bullet_name:
            return {"ok": False, "error": "缺 bulletName"}
        rel, t = self._unit_tree(unit)
        # 找目标炮文件：优先传入 blk，否则从载具武器里找含这发弹（或同名 section）的炮
        target_rel = self.aces.resolve(blk) if blk else None
        gun_rels = []
        try:
            cw = W.first(t, "commonWeapons")
            for w in (W.all_of(cw, "Weapon") if isinstance(cw, dict) else []):
                b = W.gvt(w, "blk")
                r = self.aces.resolve(str(b)) if b else None
                if r:
                    gun_rels.append(r)
        except Exception:
            pass
        if target_rel is None:
            for gr in gun_rels:
                try:
                    gt = self.aces.load(gr)
                except Exception:
                    continue
                if any(str(W.gvt(b, "bulletName") or "") == bullet_name
                       for belt in W.gun_belts(gt) for b in belt["bullets"]
                       if isinstance(b, dict)):
                    target_rel = gr
                    break
        if target_rel is None:
            return {"ok": False, "needReadd": True,
                    "note": "载具的炮文件里找不到这发弹（多半是 aces 被覆盖/没装机）→ 请重新加弹并「保存并安装」"}
        gun = self.aces.load(target_rel)
        found = None
        for belt in W.gun_belts(gun):
            for b in belt["bullets"]:
                if isinstance(b, dict) and str(W.gvt(b, "bulletName") or "") == bullet_name:
                    found = (belt, b)
                    break
            if found:
                break
        if found is None:
            return {"ok": False, "needReadd": True, "blk": target_rel,
                    "note": "炮文件里没有这发弹（aces 被覆盖/没装机）→ 请重新加弹并「保存并安装」"}
        belt, bn = found
        rep = {"ok": True, "blk": target_rel, "belt": belt["id"], "bulletName": bullet_name,
               "fixed": []}
        node = W.copy.deepcopy(bn)

        # ① 孪生炮文件镜像（缺则补到同 id 弹链；没有同名 section 就补一个只含这发弹的 section）
        try:
            twins = self._twin_weapon_rels(target_rel) or []

            def _mirror(tt, _p):
                tb = next((x for x in W.gun_belts(tt) if x["id"] == belt["id"]), None)
                if tb is not None:
                    if any(isinstance(b, dict) and str(W.gvt(b, "bulletName") or "") == bullet_name
                           for b in tb["bullets"]):
                        return None
                    if tb["kind"] == "default":
                        return None        # 不往共享顶层 bullet 追加（同上）
                    cur = list(tb["node"].get(Name.of("bullet")) or [])
                    tb["node"][Name.of("bullet")] = cur + [W.copy.deepcopy(node)]
                    return True
                if belt["kind"] == "section":
                    sec = W.DictSection()
                    sec[Name.of("bullet")] = [W.copy.deepcopy(node)]
                    tt[Name.of(belt["id"])] = [sec]
                    return True
                return None

            twr = self._mirror_weapon_edit(twins, _mirror, None, "ammo_chain_repair")
            if twr:
                rep["fixed"].append("twins")
                rep["twins"] = twr
        except Exception as e:
            rep.setdefault("errors", []).append("twins: %r" % (e,))

        # ② 本车 wpcost 登记
        try:
            wc = self.char.load(W.WPC)
            wm = W.first(W.first(wc, self.wpcost_key(unit)), "modifications")
            if isinstance(wm, dict) and W.first(wm, bullet_name) is None:
                _base = _re.sub(r"_user\d*$", "", bullet_name)
                _src_mod = belt["id"] if belt["kind"] == "section" else _base
                _r = self._register_ammo(unit, _src_mod, bullet_name,
                                         bullet_name, None, 0)
                rep["fixed"].append("wpcost")
                rep["wpcost"] = _r
        except Exception as e:
            rep.setdefault("errors", []).append("wpcost: %r" % (e,))

        # ③ lang 名称
        try:
            _base = _re.sub(r"_user\d*$", "", bullet_name)
            rows, _bom = W.lang_rows(self.lang, "lang/units_weaponry.csv")
            if not any(bullet_name in ln for ln in rows):
                lr = W.lang_add_key(self.lang, _base, bullet_name, label_cn=bullet_name,
                                    short_cn=bullet_name, prefer="weaponry")
                rep["fixed"].append("lang")
                rep["lang"] = lr
        except Exception as e:
            rep.setdefault("errors", []).append("lang: %r" % (e,))

        # ④ 后端 catalog + profile（写 wpcost 后同步）
        try:
            rep["modSync"] = self._sync_tool_modifications([unit])
            rep["fixed"].append("catalog/profile")
        except Exception as e:
            rep.setdefault("errors", []).append("catalog: %r" % (e,))

        rep["note"] = ("已补：" + "、".join(rep["fixed"]) +
                       "。请「保存并安装到游戏」后进游戏看弹药列表；若仍看不到，用 "
                       "GET /api/ammo-chain?unit= 再查一次 missing。")
        return rep

    def _kind_bullet_remove(self, ch):
        """从某门炮某条弹链删除子弹药（bulletName 匹配，通常删的是 bullet_add 加的 _user 弹）。"""
        target_rel, tgun = self._gun(ch["blk"])
        tbelt = self._belt(tgun, ch["belt"])
        bullet_name = ch.get("bulletName")
        if not bullet_name:
            raise KeyError("缺 bulletName")
        # 删弹保护（P1-8）：默认只允许删工具自己加过的弹（*_user 命名 / 显式 allowBuiltin），
        # 原厂弹被误删会直接改变整门炮的弹药列表，属于不可逆破坏。
        bl = str(bullet_name).lower()
        tool_made = (re.search(r"_user\d*$", bl) is not None
                     or re.search(r"_user\d*_", bl) is not None)
        # force=true：玩家点"强制删除"时不再拦（连带清理 wpcost/catalog/lang）
        if not tool_made and not ch.get("allowBuiltin") and not ch.get("force"):
            raise ValueError(
                f"「{bullet_name}」看起来是原厂弹，默认不允许删除（避免误删共享炮文件的弹药）。"
                f"只删本工具加的 *_user 弹；确实要删原厂弹请确认风险后再操作。")
        if tbelt["kind"] == "default":
            cur = list(tgun.get(Name.of("bullet")) or [])
            keep = [b for b in cur
                    if not (isinstance(b, dict) and W.gvt(b, "bulletName") == bullet_name)]
            if len(keep) == len(cur):
                raise KeyError(f"弹链里没有 {bullet_name}")
            tgun[Name.of("bullet")] = keep
        else:
            cur = list(tbelt["node"].get(Name.of("bullet")) or [])
            keep = [b for b in cur
                    if not (isinstance(b, dict) and W.gvt(b, "bulletName") == bullet_name)]
            if len(keep) == len(cur):
                raise KeyError(f"弹链里没有 {bullet_name}")
            tbelt["node"][Name.of("bullet")] = keep
        self.aces.put(target_rel, tgun)

        def _mirror(t, _p):
            tb = next((b for b in W.gun_belts(t) if b["id"] == tbelt["id"]), None)
            if tb is None:
                return None
            if tb["kind"] == "default":
                cur = list(t.get(Name.of("bullet")) or [])
                keep = [b for b in cur if not (isinstance(b, dict)
                                               and W.gvt(b, "bulletName") == bullet_name)]
                if len(keep) == len(cur):
                    return None
                t[Name.of("bullet")] = keep
            else:
                cur = list(tb["node"].get(Name.of("bullet")) or [])
                keep = [b for b in cur if not (isinstance(b, dict)
                                               and W.gvt(b, "bulletName") == bullet_name)]
                if len(keep) == len(cur):
                    return None
                tb["node"][Name.of("bullet")] = keep
            return True

        tw = self._mirror_weapon_edit(self._twin_weapon_rels(target_rel), _mirror, None, "bullet_remove")
        out = {"blk": target_rel, "belt": tbelt["id"], "removed": bullet_name}
        if tw:
            out["twins"] = tw
        return out

    def _kind_ammo_variant_add(self, ch):
        """全局弹药视图：给父弹药加子弹药变体。deepcopy 父弹药整棵 blk → 改
        rocket 块 bulletName（炸弹/鱼雷无 bulletName 则只复制文件改名）→ 存成
        同目录新成员 <同目录>/<newId>.blk。只进内存，装机才落盘；变体关系记在
        Store._ammo_variants，目录里折叠显示在父弹药下。"""
        src_blk = ch["blk"]
        new_id = str(ch.get("newId") or "").strip()
        if not src_blk or not new_id:
            raise KeyError("缺 blk / newId")
        if not re.match(r"^[A-Za-z0-9_.\-]+$", new_id) or new_id.lower().endswith(".blk"):
            raise KeyError("newId 只能含字母/数字/下划线/点/连字符，且不带 .blk")
        src_rel = self.aces.resolve(src_blk)
        if not src_rel:
            raise KeyError(f"源弹药不存在：{src_blk}")
        src_tree = self.aces.load(src_rel)
        new_rel = src_rel.rsplit("/", 1)[0] + "/" + new_id + ".blk"
        if self.aces.resolve(new_rel):
            # 同一种弹药加多次时自动换名（_user → _user2 → _user3…），别报错打断操作
            _base = new_id
            _n = 2
            while self.aces.resolve(src_rel.rsplit("/", 1)[0] + "/" + f"{_base}{_n}" + ".blk"):
                _n += 1
            new_id = f"{_base}{_n}"
            new_rel = src_rel.rsplit("/", 1)[0] + "/" + new_id + ".blk"
        nt = W.copy.deepcopy(src_tree)
        rn = W.rocket_of(nt)
        if rn is not None:
            W.set_str(rn, "bulletName", new_id)
        self.aces.put_new(new_rel, nt)
        self._ammo_variants.setdefault(src_rel.lower(), [])
        if new_rel.lower() not in [v.lower() for v in self._ammo_variants[src_rel.lower()]]:
            self._ammo_variants[src_rel.lower()].append(new_rel)
        self._ammo_cat = None
        _cache_drop("ammo_catalog")   # 变体关系在内存里变了，磁盘缓存必须失效
        return {"blk": src_rel, "newRel": new_rel, "newId": new_id}

    def _kind_ammo_variant_remove(self, ch):
        """删除子弹药变体（撤销 ammo_variant_add 新加的成员）：移除新成员 + 清变体关系。"""
        blk = ch.get("blk")
        if not blk:
            raise KeyError("缺 blk")
        rel = self.aces.resolve(blk)
        if not rel:
            raise KeyError(f"变体不存在：{blk}")
        self.aces.remove_new(rel)
        for k in list(self._ammo_variants.keys()):
            lst = [v for v in self._ammo_variants.get(k, []) if v.lower() != rel.lower()]
            if lst:
                self._ammo_variants[k] = lst
            else:
                self._ammo_variants.pop(k, None)
        self._ammo_cat = None
        _cache_drop("ammo_catalog")
        return {"removed": rel}

    def _kind_explosive_type(self, ch):
        """装药类型能量密度（相对 TNT）：gamedata/damage_model/explosive.blk →
        explosiveTypes/<name>/strengthEquivalent + brisanceEquivalent（+水下 strengthEquivalentUnderwater）。
        全局表，改一处影响所有用该装药类型的弹药。"""
        rel = self.aces.resolve(W.EXPLOSIVE_BLK)
        if not rel:
            raise KeyError(f"找不到 {W.EXPLOSIVE_BLK}")
        tree = self.aces.load(rel)
        wrote = W.set_explosive_type(tree, ch["name"], ch.get("fields") or {})
        self.aces.put(rel, tree)
        return {"blk": rel, "name": ch["name"], "wrote": wrote, "global": True}

    def _kind_overheat(self, ch):
        """炮管过热表（全局）：overheat.blk 的 arcade/realistic/hardcore 三模式炮管过热参数。
        全局表，改一处影响所有载具。"""
        rel = self.aces.resolve(W.OVERHEAT_BLK)
        if not rel:
            raise KeyError(f"找不到 {W.OVERHEAT_BLK}")
        tree = self.aces.load(rel)
        wrote = []
        for mname, fields in (ch.get("modes") or {}).items():
            m = W.first(tree, mname)
            if not isinstance(m, dict):
                continue
            for f in ("gunOverheatTime", "gunOverheatCooldownTime",
                      "gunCooldownTime", "gunTempAfterOverheat"):
                if fields.get(f) not in (None, ""):
                    W.set_float(m, f, float(fields[f]))
                    wrote.append(f"{mname}/{f}")
        if not wrote:
            raise KeyError("没有可写的过热字段")
        self.aces.put(rel, tree)
        return {"blk": rel, "wrote": wrote, "global": True}

    def _kind_weapon_reload(self, ch):
        """炮/机枪装填：**游戏读载具 blk 的 `commonWeapons/Weapon[trigger].shotFreq`**
        （虎王 unit=0.1334 优先于炮文件的 0.117）；只写炮文件对这类车无效（fix150 根因）。

        现在同时写三处：
          1) 载具 blk `commonWeapons/Weapon{blk=...}/shotFreq|reloadTime`（游戏真正读的）；
          2) 炮文件 `shotFreq|reloadTime`（对载具 blk 没覆盖的车生效）；
          3) `modifications/*/effects/commonWeapons/Weapon{blk=...}/shotFreq|reloadTime`
             （smoke 等改装件的旧快照，启用时会覆盖，必须同步/删除）。
        返回 data["wrote"] 明细。
        """
        wrote = []
        rel, gun = self._gun(ch["blk"])
        unit = ch.get("unit")
        fields = [f for f in ("shotFreq", "reloadTime") if ch.get(f) not in (None, "")]
        if not fields:
            raise KeyError("缺 shotFreq/reloadTime")
        # 2) 炮文件
        for f in fields:
            W.set_float(gun, f, float(ch[f]))
            wrote.append("weapon-file/%s=%r" % (f, float(ch[f])))
        self.aces.put(rel, gun)
        # 1) 载具 blk + 3) effects 覆写（同一套通用引擎）
        if unit:
            urel, tree = self._unit_tree(unit)
            blk = str(ch.get("blk") or "")
            for f in fields:
                path = "commonWeapons/Weapon{blk=%s}/%s" % (blk, f)
                wrote += self.write_with_effects(tree, path, float(ch[f]))
            self.aces.put(urel, tree)
        # 孪生武器文件
        twins = self._twin_weapon_rels(rel)

        def _mirror(t, _p):
            n = 0
            for f in fields:
                W.set_float(t, f, float(ch[f]))
                n += 1
            return n or None

        tw = self._mirror_weapon_edit(twins, _mirror, None, "weapon_reload")
        out = {"blk": rel, "wrote": wrote}
        if tw:
            out["twins"] = tw
        return out

    def _kind_ammo_unlock(self, ch):
        """把「本车没有」的弹种加进本车（on）或移除（off）。

        只写 char:wpcost/<本车>/modifications/<modKey>（+ 本车 blk 的同键空块占位），
        **绝不改炮文件**（共享炮文件被多车共用，改了会影响所有用这门炮的车）。

        modKey 靠 config/modifications.blk 的 effects/additiveBulletMod 从 belt id 反查。
        on：深拷贝母车条目（没母车就用同车已有弹种条目/空模板）→ 删 reqModification
            + 清经济 + tier=0（方案 A：免费无前置）。
        off：只删本工具加过的（work/_ammo_unlocks.json 记账），原厂弹种不提供移除。
        """
        unit = ch["unit"]
        belt_id = str(ch.get("belt") or "")
        on = bool(ch.get("on"))
        if not belt_id:
            raise ValueError("缺 belt")
        dmap = self._ammo_def_map()
        key2def = dmap["key2def"]
        keys = dmap["belt2keys"].get(belt_id) or []
        if not keys:
            raise ValueError("这个弹种在游戏的改装体系里没有定义（只存在于炮文件），不能加入/移除")
        wkey = self.wpcost_key(unit) or ch.get("wpcostKey")
        if not wkey:
            raise KeyError("wpcost 里没有这台载具")
        wc = self.char.load(W.WPC)
        u = W.first(wc, wkey)
        m = W.first(u, "modifications")
        if not isinstance(m, dict):
            raise KeyError(f"wpcost/{wkey} 没有 modifications 块")
        have = [k for k in keys if W.first(m, k) is not None]
        modKey = have[0] if have else keys[0]
        unlocks = self._load_ammo_unlocks()
        mine = unlocks.get(str(unit), [])
        if on:
            if have:
                return {"wpcost": wkey, "modKey": have[0], "state": "already_on"}
            donors = self._ammo_donor_map()
            donor = donors.get(modKey)
            node = None
            if donor:
                src = W.first(W.first(wc, donor), "modifications")
                entry = W.first(src, modKey) if isinstance(src, dict) else None
                if isinstance(entry, dict):
                    node = W.copy.deepcopy(entry)
            if node is None:      # 没母车：用同车已有弹种条目当模板，再不行用空块
                fallback = self._ammo_fallback_max(m, key2def)
                tmpl = None
                for k in m.keys():
                    if str(k) in key2def:
                        e = W.first(m, k)
                        if isinstance(e, dict):
                            tmpl = e
                            break
                node = W.copy.deepcopy(tmpl) if isinstance(tmpl, dict) else W.DictSection()
            _normalize_ammo_mod_entry(node, self._ammo_fallback_max(m, key2def))
            m[Name.of(modKey)] = [node]
            self.char.put(W.WPC, wc)
            # 载具 blk 的同键空块占位（真实数据里每条弹种都有一份；写失败不影响 wpcost 生效）
            wrote_blk = False
            try:
                rel, t = self._unit_tree(unit)
                mb = W.first(t, "modifications")
                if isinstance(mb, dict) and W.first(mb, modKey) is None:
                    mb[Name.of(modKey)] = [W.DictSection()]
                    self.aces.put(rel, t)
                    wrote_blk = True
            except Exception as e:
                note(f"载具 blk 占位块写入失败（wpcost 已写，可忽略）: {e!r}")
            if modKey not in mine:
                mine.append(modKey)
            unlocks[str(unit)] = mine
            self._save_ammo_unlocks(unlocks)
            return {"wpcost": wkey, "modKey": modKey, "state": "on",
                    "donor": donor, "blk": wrote_blk}
        # ---- off
        if not have:
            return {"wpcost": wkey, "modKey": modKey, "state": "already_off"}
        target = have[0]
        if target not in mine and modKey not in mine:
            raise ValueError("这条弹种不是本工具加的，不提供移除（原厂弹种可用「备份/回滚」恢复）")
        del m[Name.of(target)]
        self.char.put(W.WPC, wc)
        try:
            rel, t = self._unit_tree(unit)
            mb = W.first(t, "modifications")
            if isinstance(mb, dict) and W.first(mb, target) is not None:
                del mb[Name.of(target)]
                self.aces.put(rel, t)
        except Exception as e:
            note(f"载具 blk 占位块删除失败: {e!r}")
        mine = [k for k in mine if k != target]
        unlocks[str(unit)] = mine
        self._save_ammo_unlocks(unlocks)
        return {"wpcost": wkey, "modKey": target, "state": "off"}

    def _kind_electronics(self, ch):
        """电子模块勾选：勾 = 给 char:wpcost/<unit>/modifications 加该改装件条目
        （deepcopy 真实条目 + 经济清零成免费开关）；取消 = 删除该键。
        只改 wpcost（每车「能不能装」+ 经济字段）；效果定义在 config/modifications.blk
        （全局、已存在），游戏靠它认效果。"""
        key = ch["key"]
        on = bool(ch.get("on"))
        if key not in _ELEC_KEYS:
            raise KeyError(f"{key} 不在电子设备清单里")
        wkey = self.wpcost_key(ch["unit"]) or ch.get("wpcostKey")
        if not wkey:
            raise KeyError("wpcost 里没有这台载具")
        wc = self.char.load(W.WPC)
        u = W.first(wc, wkey)
        m = W.first(u, "modifications")
        if not isinstance(m, dict):
            raise KeyError(f"wpcost/{wkey} 没有 modifications 块")
        exists = W.first(m, key) is not None
        if on:
            if exists:
                return {"wpcost": wkey, "key": key, "state": "already_on"}
            self._ensure_elec_sources()
            src_unit = self._elec_sources.get(key)
            if src_unit:
                src_mods = W.first(W.first(wc, src_unit), "modifications")
                node = W.copy.deepcopy(W.first(src_mods, key))
            else:
                node = W.copy.deepcopy(self._elec_template)
            _normalize_elec_entry(node)
            m[Name.of(key)] = [node]
        else:
            if not exists:
                return {"wpcost": wkey, "key": key, "state": "already_off"}
            del m[Name.of(key)]
        self.char.put(W.WPC, wc)
        # 关键（用户反馈「改装件列表里有、游戏里装不上/没效果」）：
        # wpcost 条目只负责让改装件**出现在列表**里；真正让激光测距/热成像生效的是
        # **载具 blk** 的 `modifications/<mod>` 设备块（effects: isLaser / rangefinderMounted /
        # rangefinderDmPart / sensors / distanceError…）。以前电子模块页只写 wpcost，
        # 设备块只有「设备块」页（_kind_devices）才写 → 两个入口做同一件事却只做了一半。
        # 这里把电子模块页也接到设备块注入上（幂等：_inj_* 已存在就跳过）。
        _DEVICE_ALIAS = {
            "modern_tank_laser_rangefinder": "laser_rangefinder",
            "night_vision_system": "thermal",
        }
        _dkey = _DEVICE_ALIAS.get(key)
        _dev_added = None
        if _dkey and ch.get("unit"):
            try:
                self._ensure_dev_sources()
                _urel, _utree = self._unit_tree(ch["unit"])
                _dev_added = DEV.apply_one(_utree, _dkey, on, ch.get("params"),
                                           self._dev_sources, self.aces, unit=ch["unit"])
                self.aces.put(_urel, _utree)
            except Exception as _de:
                note("电子模块同步设备块失败（%s → %s）：%r" % (key, _dkey, _de))
                _dev_added = {"error": str(_de)[:200]}
        return {"wpcost": wkey, "key": key, "state": "on" if on else "off"}
        _out_state = "on" if on else "off"
        _res = {"wpcost": wkey, "key": key, "state": _out_state}
        if _dev_added is not None:
            _res["deviceBlock"] = _dev_added
        return _res

    def _kind_crew_repair(self, ch):
        """修复乘员经验/技能点越界（游戏后端对 earnedExperience 的硬上限是 10,000,000）。

        报错原文（游戏后端 backend/profile_progression.py 抛的，不是本工具）：
            "Earned crew research experience must be an integer between 0 and 10000000"
        触发条件：存档 profile.sqlite3 的 crewSkills 里 earnedExperience 累积到 ≥ 10,000,000，
        或该字段被写成浮点/负数；下一次战斗结算就会整单失败。
        本入口把乘员数值统一「取整 + clamp」后写回 sqlite3（revision+1）与 profile.json 快照。
        """
        save_dir = self._game_save_dir()
        if save_dir is None:
            raise KeyError("找不到 Save/<账号> 目录")
        db = save_dir / "profile.sqlite3"
        if not db.is_file():
            raise KeyError("找不到 profile.sqlite3")
        import sqlite3
        try:
            conn = sqlite3.connect(str(db))
        except Exception as e:
            raise KeyError("打开存档失败：%r" % (e,))
        new_rev = None
        prof = None
        try:
            row = conn.execute("SELECT revision,value FROM profile WHERE id=1").fetchone()
            if not row:
                raise KeyError("profile 表为空")
            rev, val = row
            prof = json.loads(val)
            changed = W.clamp_crew(prof)
            if not changed:
                return {"ok": True, "changed": [], "changedCount": 0, "revision": rev,
                        "note": "乘员数值都在合法区间，无需修复"}
            new_rev = int(rev or 0) + 1
            conn.execute("UPDATE profile SET revision=?,value=? WHERE id=1",
                         (new_rev, json.dumps(prof, ensure_ascii=False, separators=(",", ":"))))
            conn.commit()
        finally:
            try:
                conn.close()
            except Exception:
                pass
        # profile.json 只是快照：写失败不影响 sqlite 权威数据
        try:
            jp = save_dir / "profile.json"
            jp.write_text(json.dumps({"schemaVersion": prof.get("schemaVersion", 2),
                                      "revision": new_rev, "profile": prof},
                                     ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass
        return {"ok": True, "changed": changed[:50], "changedCount": len(changed),
                "revision": new_rev, "saveDir": str(save_dir)}

    def _kind_aps(self, ch):
        """坦克主动防御系统（APS）：
        on=true 且目标车无 ActiveProtectionSystem 块 → 从母体（arena/trophy）深拷贝整套
        ActiveProtectionSystem + DamageParts 的 aps_shields/sensors/launchers；
        已有则只改 fields（顶层标量 + 各 module 标量）；on=false 删除整个块。
        边界：dmPart/launcherDmPart/mountNode/emitter 指向目标车 .grp 骨架骨骼，
        本工具只改 blk，不动 3D 模型，所以给没骨骼的车加 APS 视觉/命中未必完整。"""
        rel, t = self._unit_tree(ch["unit"])
        on = bool(ch.get("on"))
        donor = str(ch.get("donor") or "arena")
        if on:
            if not isinstance(W.first(t, "ActiveProtectionSystem"), dict):
                if donor not in ("arena", "trophy"):
                    raise KeyError("需要指定 donor=arena 或 trophy（从哪个母体复制）")
                wrote = self._aps_copy(t, donor)
            else:
                wrote = []
            fields = ch.get("fields") or {}
            if fields:
                wrote += W.set_aps(t, fields)
            if not wrote and W.first(t, "ActiveProtectionSystem") is None:
                raise KeyError("没有可写的 APS 字段")
            self.aces.put(rel, t)
            return {"blk": rel, "wrote": wrote}
        removed = False
        if Name.of("ActiveProtectionSystem") in t:
            del t[Name.of("ActiveProtectionSystem")]
            removed = True
        dmg = W.first(t, "DamageParts")
        if isinstance(dmg, dict):
            for k in ("aps_shields", "aps_sensors", "aps_launchers"):
                if Name.of(k) in dmg:
                    del dmg[Name.of(k)]
                    removed = True
        if removed:
            self.aces.put(rel, t)
        return {"blk": rel, "state": "off"}

    def _kind_devices(self, ch):
        """设备块注入：勾 = 把设备块 deepcopy 注入到该载具自己的 blk
        （gamedata/units/tankmodels/<unit>.blk 或 flightmodels/<unit>.blk），
        同时同步 wpcost 解锁对应改装件（否则游戏里改装件不存在，块效果无效）；
        取消 = 删除该块 + 上锁。依赖的火控/供电部件一并处理。"""
        key = ch["key"]
        on = bool(ch.get("on"))
        rel, t = self._unit_tree(ch["unit"])
        self._ensure_dev_sources()
        r = DEV.apply_one(t, key, on, ch.get("params"), self._dev_sources, self.aces,
                          unit=ch.get("unit"))
        self.aces.put(rel, t)
        wp = self._sync_wpcost_device(ch["unit"], key, on)
        out = {"blk": rel, "key": key, **r}
        if wp is not None:
            out["wpcost"] = wp
        return out

    def _kind_device_restore(self, ch):
        """恢复原厂：用注入台账里存的快照整块写回（P1-4）。"""
        unit = str(ch.get("unit") or "")
        key = str(ch.get("key") or "")
        rel, t = self._unit_tree(unit)
        snap_tree, info = DEV.restore_snapshot(unit, key)
        self.aces.put(rel, snap_tree)
        now_on = DEV.equipped(snap_tree, key, self.aces)
        try:
            wp = self._sync_wpcost_device(unit, key, bool(now_on))
        except Exception:
            wp = None
        DEV._ledger_del(unit, key)
        out = {"blk": rel, "key": key, "restored": True, "equipped": bool(now_on), **info}
        if wp is not None:
            out["wpcost"] = wp
        return out

    def _kind_avionics(self, ch):
        """飞机航电注入：火控计算机（CCIP/CCRP 布尔）/ RWR（rwrIndicator + rwr sensor）/
        雷达（radar sensor + DamageParts radar_dm 部件）/ ECM（顶层 counterMeasures +
        gamedata/counterMeasures/*.blk type=ecm）/ IRCM（同 ECM，type=ircm）。
        勾 = deepcopy 真实条目注入到 gamedata/flightmodels/<unit>.blk；取消 = 删除对应条目/字段。"""
        key = ch["key"]
        on = bool(ch.get("on"))
        rel, t = self._unit_tree(ch["unit"])
        if key in ("ecm", "ircm"):
            kit = str(ch.get("kit") or (ch.get("params") or {}).get("kit") or "").strip()
            if on and not kit:
                kits = self._air_cm_catalog()[key]
                kit = kits[0] if kits else ""
            if on and not kit:
                raise KeyError(f"没有可用的 {key} kit")
            r = self._air_cm_inject(t, ch["unit"], key, on, kit)
            self.aces.put(rel, t)
            return {"blk": rel, "key": key, **r}
        self._ensure_avionics()
        r = AV.apply_one(t, key, on, ch.get("params"),
                         self._avionics_meta, self._avionics_src, self.aces)
        self.aces.put(rel, t)
        return {"blk": rel, "key": key, **r}

    def _kind_cm_kit(self, ch):
        """改 ECM/IRCM kit 内部参数（gamedata/counterMeasures/<kit>.blk，全局共享文件）。
        fields = {field_id: value}，只改叶子（set_float/set_bool），不整段覆盖。"""
        kit = str(ch.get("kit") or "").strip()
        fields = ch.get("fields") or {}
        if not kit:
            raise KeyError("需要指定 kit")
        if not fields:
            raise KeyError("没有可写的 kit 参数")
        kit_rel = self.aces.resolve(W.AIR_CM_DIR + kit + ".blk")
        if not kit_rel:
            raise KeyError(f"kit 文件不存在：{kit}")
        kt = self.aces.load(kit_rel)
        wrote = W.set_cm_kit_fields(kt, fields)
        self.aces.put(kit_rel, kt)
        return {"blk": kit_rel, "kit": kit, "wrote": wrote, "global": True}

    def _register_ammo(self, unit, src_mod, new_mod, label, short=None, tier=0):
        """把新弹种 / 新弹链登记进游戏，否则「游戏里根本看不到」：

          ① char:wpcost/<unit>/modifications/<new>：深拷贝源弹药条目 → 删前置(reqModification)
             → tier=0（免费档）→ 经济字段归零；
          ② char:config/modifications.blk/<new>：深拷贝源定义 → effects.additiveBulletMod = 新 id
             （游戏靠它把改装件和弹种/弹链对上）；
          ③ lang：复制一条真实译文行（modification/<new>），中文名用 label；
          ④ _ammo_unlocks.json 记账：以后删弹只允许删这里记过的。

        源条目解析顺序：给定键 → belt2keys 反查（弹链 id 与改装键名经常不相等，如
        76mm_ussr_AP_1942 ↔ 76mm_AP_1942）→ 同车任意一个弹药改装条目。
        """
        wkey = self.wpcost_key(unit)
        if not wkey:
            raise KeyError("wpcost 里没有这台载具，不能注册弹药")
        wc = self.char.load(W.WPC)
        u = W.first(wc, wkey)
        m = W.first(u, "modifications")
        if not isinstance(m, dict):
            raise KeyError("wpcost 里没有 modifications 节点")
        dmap = self._ammo_def_map()
        cands = [str(src_mod)] + [str(x) for x in (dmap["belt2keys"].get(str(src_mod)) or [])]
        src_key, src = None, None
        for k in cands:
            if not k:
                continue
            node = W.first(m, k)
            if isinstance(node, dict):
                src_key, src = k, node
                break
        if src is None:                      # 退路：借同车任意一个弹药改装条目
            for k in m.keys():
                kk = str(k)
                if kk in dmap["key2def"] and isinstance(W.first(m, k), dict):
                    src_key, src = kk, W.first(m, k)
                    break
        if src is None:
            raise KeyError(f"wpcost 里没有可复制的弹药条目（源 {src_mod}）")

        entry = W.copy.deepcopy(src)
        try:
            entry.pop(Name.of("reqModification"), None)      # 无前置（免费）
        except Exception:
            pass
        try:
            W.set_int(entry, "tier", int(tier))
        except Exception:
            pass
        for f in ("reqExp", "trainCost", "train2Cost", "train3Cost_exp", "costGold"):
            try:
                W.set_int(entry, f, 0)
            except Exception:
                pass
        # ★玩家反馈「新建弹药数量 0、游戏里无法购买」的根因（知识库 docs/经验/新建弹药链路.md §11）：
        # 后端补弹/购买报价在 backend/modifications.py::_supply_quote 里 `if price<=0: continue`
        # → 把 value 清零 = 这发弹永远不进补给清单（0 发、点不了购买）。
        # 所以 value 保留源条目的真实单价（源是 0 时给个 10 SL 的象征价），并补齐购买所需的
        # ammoCount / maxCount / bulletsIconParam / validIfBought（缺了游戏侧也是 0 发）。
        try:
            _src_value = int(W.num_plain(W.gv(src, "value")) or 0)
            W.set_int(entry, "value", _src_value if _src_value > 0 else 10)
        except Exception:
            try:
                W.set_int(entry, "value", 10)
            except Exception:
                pass
        try:
            if W.gv(entry, "ammoCount") is None:
                W.set_int(entry, "ammoCount", int(W.num_plain(W.gv(src, "ammoCount")) or 1) or 1)
        except Exception:
            pass
        try:
            if W.gv(entry, "maxCount") is None:
                _m = int(W.num_plain(W.gv(src, "maxCount")) or 0)
                W.set_int(entry, "maxCount", _m if _m > 0 else 60)
        except Exception:
            pass
        try:
            if W.gv(entry, "bulletsIconParam") is None and W.gv(src, "bulletsIconParam") is not None:
                W.set_int(entry, "bulletsIconParam", int(W.num_plain(W.gv(src, "bulletsIconParam")) or 0))
        except Exception:
            pass
        try:
            if W.gv(entry, "validIfBought") is None:
                W.set_bool(entry, "validIfBought", True)
        except Exception:
            pass
        m[Name.of(new_mod)] = [entry]
        self.char.put(W.WPC, wc)

        # ② config/modifications.blk 定义
        mods_ok = False
        srcm = None
        try:
            mods = self.char.load(W.MODS)
            mt = W.first(mods, "modifications")
            for k in ([src_key] if src_key else []) + cands:
                if k and isinstance(W.first(mt, k), dict):
                    srcm = W.first(mt, k)
                    break
            if isinstance(srcm, dict):
                nm = W.copy.deepcopy(srcm)
                eff = W.first(nm, "effects")
                if isinstance(eff, dict):
                    W.set_str(eff, "additiveBulletMod", new_mod)
                mt[Name.of(new_mod)] = [nm]
                self.char.put(W.MODS, mods)
                mods_ok = True
        except Exception as e:
            note(f"新弹种 {new_mod} 写 modifications.blk 失败：{e!r}")

        # ③ lang
        lang = None
        try:
            lang = W.lang_add_key(self.lang, src_key or str(src_mod), new_mod,
                                  label_cn=label or new_mod,
                                  short_cn=(short or label or new_mod),
                                  prefer="modification/")
        except Exception as e:
            note(f"新弹种 {new_mod} 补 lang 失败：{e!r}")

        # ④ 记账（删弹只允许删这里记过的）
        try:
            d = self._load_ammo_unlocks()
            arr = d.setdefault(str(unit), [])
            if str(new_mod) not in arr:
                arr.append(str(new_mod))
            self._save_ammo_unlocks(d)
        except Exception:
            pass
        return {"wpcostKey": wkey, "srcMod": src_key, "modsBlk": mods_ok,
                "tier": int(tier), "lang": lang}

    # ---------------- WOP 后端挂载校验数据（weapon-entitlements / respawn-support-catalog）
    def _blk_plain(self, value):
        """blk 树 → JSON 形态（与 tools/build_dynamic_battle_ratings.py 的 plain() 一致）：
        单值取标量、同名多值取列表、Bool→bool、标量取 .value。"""
        if isinstance(value, dict):
            out = {}
            for name, vals in value.items():
                if isinstance(vals, (list, tuple)):
                    out[str(name)] = (self._blk_plain(vals[0]) if len(vals) == 1
                                      else [self._blk_plain(v) for v in vals])
                else:
                    out[str(name)] = self._blk_plain(vals)
            return out
        if isinstance(value, Bool):          # Bool 是 int 子类：必须转成真正的 bool，否则 JSON 会写成 1/0
            return bool(value)
        if isinstance(value, bool):
            return value
        if isinstance(value, tuple):
            return [self._blk_plain(v) for v in value]
        return getattr(value, "value", value)

    @staticmethod
    def _blk_text(value):
        v = getattr(value, "value", value)
        return "" if v is None else str(v)

    def _entitlement_rules(self, unit_tree):
        """按 tools/build_weapon_entitlements.py 的 unit_rules 算法，算出
        {moveType, presets:{预设: [requiredModification...]}, slots:{index:{预设:[组件, required]}}}。
        只依赖 wpcost，不动 requiredModDefinitions（那是 modification-catalog 派生的）。"""
        wb = W.first(unit_tree, "weapons")
        if not isinstance(wb, dict):
            return None
        weapons = {}
        for k in wb.keys():
            vals = wb[k]
            if isinstance(vals, (list, tuple)) and vals and isinstance(vals[0], dict):
                weapons[str(k)] = vals[0]
        custom = weapons.pop("custom_presets", None)

        def req_names(sec):
            out = set()
            if isinstance(sec, dict):
                for v in (sec.get(Name.of("reqModification")) or []):
                    s = self._blk_text(v)
                    if s:
                        out.add(s)
            return out

        def comp_counts(sec):
            out = {}
            if not isinstance(sec, dict):
                return out
            for k, vals in sec.items():
                v = vals[0] if isinstance(vals, (list, tuple)) and vals else vals
                v = getattr(v, "value", v)
                if isinstance(v, bool) or not isinstance(v, (int, float)):
                    continue
                out[str(k)] = v
            return out

        def required_by(name, visited):
            if name in visited or name not in weapons:
                return set()
            visited.add(name)
            d = weapons[name]
            res = req_names(d)
            children = [self._blk_text(v) for v in (d.get(Name.of("reqWeapon")) or [])]
            children += list(comp_counts(W.first(d, "sum_weapons")))
            for ch in children:
                res |= required_by(ch, visited)
            return res

        presets = {name: sorted(required_by(name, set())) for name in weapons}
        slots = {}
        cps = W.all_of(custom, "slot") if isinstance(custom, dict) else []
        for slot in cps:
            if not isinstance(slot, dict):
                continue
            idx = W.num_plain(W.gv(slot, "index"))
            if idx is None:
                continue
            variants = {}
            for name in slot.keys():
                vals = slot.get(name)
                variant = (vals[0] if isinstance(vals, (list, tuple)) and vals else vals)
                if not isinstance(variant, dict):
                    continue
                comps = {k: c for k, c in comp_counts(variant).items() if k in weapons}
                required = req_names(variant)
                children = list(comps) + [self._blk_text(v)
                                          for v in (variant.get(Name.of("reqWeapon")) or [])]
                for ch in children:
                    required |= set(presets.get(ch, ()))
                variants[str(name)] = [comps, sorted(required)]
            slots[str(int(idx))] = variants
        return {"moveType": self._blk_text(W.gv(unit_tree, "unitMoveType") or ""),
                "presets": presets, "slots": slots}

    def _backend_sync_payload(self, wpcost_tree=None, units=None):
        """算出后端两个 JSON 的新内容（不落盘）。

        units: 只同步这些载具（装机时传本次改动的载具 id 集合）；None = 全量（自检/修复用）。
        返回 {ok, skipped, ent, cat, entChanged, catChanged, shaChanged, note}

        注意：respawn-support-catalog.json 是从 datamine 快照生成的，和当前 char 可能本来就
        有一批陈旧差异（实测 1148 台）。装机时按「本次改到的载具」定向同步，避免把无关的
        陈旧单位一起改写。
        """
        ent_path = W.GAME / "data/weapon-entitlements.json"
        cat_path = W.GAME / "data/respawn-support-catalog.json"
        if not ent_path.is_file() or not cat_path.is_file():
            return {"ok": False, "skipped": True,
                    "note": "该离线端没有 data/weapon-entitlements.json / respawn-support-catalog.json，无需同步"}
        try:
            ent = json.loads(ent_path.read_text(encoding="utf-8"))
            cat = json.loads(cat_path.read_text(encoding="utf-8"))
        except Exception as e:
            return {"ok": False, "error": "读取后端 JSON 失败：%s" % e}
        try:
            tree = wpcost_tree if wpcost_tree is not None else self.char.load(W.WPC)
        except Exception as e:
            return {"ok": False, "error": "读取 wpcost 失败：%s" % e}
        ent_units = ent.setdefault("units", {})
        cat_units = cat.setdefault("units", {})
        ent_changed = cat_changed = 0
        pool = list(tree.keys()) if units is None else [Name.of(str(u)) for u in units]
        for unit in pool:
            uid = str(unit)
            ut = W.first(tree, uid)
            if not isinstance(ut, dict):
                continue
            rules = self._entitlement_rules(ut)
            if rules is not None and uid in ent_units:
                cur = ent_units[uid] if isinstance(ent_units[uid], dict) else {}
                if (cur.get("moveType") != rules["moveType"] or cur.get("presets") != rules["presets"]
                        or cur.get("slots") != rules["slots"]):
                    cur.update(rules)          # 保留 requiredModDefinitions 等派生字段
                    ent_units[uid] = cur
                    ent_changed += 1
            if uid in cat_units:
                u = cat_units[uid] if isinstance(cat_units[uid], dict) else {}
                wb = W.first(ut, "weapons")
                changed = False
                if isinstance(wb, dict):
                    new_weapons = self._blk_plain(wb)
                    if u.get("weapons") != new_weapons:
                        u["weapons"] = new_weapons
                        changed = True
                mods = W.first(ut, "modifications")
                cost_mods = {}
                if isinstance(mods, dict):
                    for k in mods.keys():
                        e = W.first(mods, k)
                        if isinstance(e, dict) and W.gv(e, "spawnCostMul") is not None:
                            cost_mods[str(k)] = {"spawnCostMul": W.num_plain(W.gv(e, "spawnCostMul"))}
                if cost_mods and u.get("modifications") != cost_mods:
                    u["modifications"] = cost_mods
                    changed = True
                dbp = W.first(ut, "defaultBeltParam")
                if isinstance(dbp, dict):
                    ndbp = self._blk_plain(dbp)
                    if u.get("defaultBeltParam") != ndbp:
                        u["defaultBeltParam"] = ndbp
                        changed = True
                if changed:
                    cat_units[uid] = u
                    cat_changed += 1
        # entitlements 记录 char.vromfs.bin 的 sha256；装机后要更新
        sha_changed = False
        try:
            import hashlib as _hl
            _h = _hl.sha256()
            with open(W.CHAR, "rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    _h.update(chunk)
            _sha = _h.hexdigest()
            if ent.get("economySHA256") != _sha:
                ent["economySHA256"] = _sha
                sha_changed = True
        except Exception:
            pass
        return {"ok": True, "skipped": False, "ent": ent, "cat": cat,
                "entChanged": ent_changed, "catChanged": cat_changed, "shaChanged": sha_changed,
                "note": "已同步后端挂载校验数据（weapon-entitlements / respawn-support-catalog）；"
                        "后端有进程内缓存，需完全退出离线端再重开才生效"}

    def _custom_weapon_keys_by_unit(self):
        """{unit: [wpcost 里 isWeaponForCustomSlot=true 的武器键]}（自制武器/挂载改造清单）。"""
        out = {}
        try:
            wc = self.char.load(W.WPC)
        except Exception:
            return out
        for uk in wc.keys():
            u = W.first(wc, uk)
            wb = W.first(u, "weapons") if isinstance(u, dict) else None
            if not isinstance(wb, dict):
                continue
            ks = []
            for k in wb.keys():
                e = W.first(wb, k)
                if isinstance(e, dict) and bool(W.num_plain(W.gv(e, "isWeaponForCustomSlot"))):
                    ks.append(str(k))
            if ks:
                out[str(uk)] = ks
        return out

    def _units_with_custom_weapons(self):
        """wpcost 里带 `isWeaponForCustomSlot` 条目的单位（= 自制武器/挂载改造过的车）。

        这些车的自制武器必须同时出现在后端 weapon-entitlements / respawn-support-catalog 里，
        否则**陆战（地面战）**出生会判「无效的载具挂载预设 / Unknown spawn weapon preset」；
        空战不看这两份清单，所以表现是"空战可用、陆历不可用"。
        """
        out = set()
        try:
            wc = self.char.load(W.WPC)
        except Exception:
            return out
        for uk in wc.keys():
            u = W.first(wc, uk)
            wb = W.first(u, "weapons") if isinstance(u, dict) else None
            if not isinstance(wb, dict):
                continue
            for k in wb.keys():
                e = W.first(wb, k)
                if isinstance(e, dict) and bool(W.num_plain(W.gv(e, "isWeaponForCustomSlot"))):
                    out.add(str(uk))
                    break
        return out

    def backend_catalogs_state(self):
        """后端挂载校验数据诊断（只读）：找「有自制武器但清单里没有」的单位。"""
        ent_p = W.GAME / "data/weapon-entitlements.json"
        cat_p = W.GAME / "data/respawn-support-catalog.json"
        out = {"ok": True, "entPath": str(ent_p), "catPath": str(cat_p),
               "exists": bool(ent_p.is_file() and cat_p.is_file()),
               "units": [], "missing": 0, "pendingEdits": bool(self.char.edited)}
        if not out["exists"]:
            out["note"] = "该离线端没有这两份后端清单，无需同步"
            return out
        try:
            ent = json.loads(ent_p.read_text(encoding="utf-8"))
            cat = json.loads(cat_p.read_text(encoding="utf-8"))
        except Exception as e:
            out["ok"] = False
            out["error"] = "读取后端清单失败：%s" % e
            return out
        ent_u = ent.get("units") or {}
        cat_u = cat.get("units") or {}
        custom_units = self._units_with_custom_weapons()
        keys_by_unit = self._custom_weapon_keys_by_unit()
        for uid in sorted(custom_units):
            ukey = [k for k in ent_u.keys() if k.lower() == str(uid).lower()]
            e_presets = set((ent_u[ukey[0]].get("presets") or {}).keys()) if ukey else set()
            ckey = [k for k in cat_u.keys() if k.lower() == str(uid).lower()]
            c_weapons = set((cat_u[ckey[0]].get("weapons") or {}).keys()) if ckey else set()
            want = keys_by_unit.get(uid) or []
            miss = [k for k in want if k not in c_weapons]
            row = {"unit": uid, "customWeapons": len(want),
                   "inEntitlements": bool(ukey), "inCatalog": bool(ckey),
                   "missingInCatalog": len(miss), "missingSample": miss[:5]}
            if miss or not ckey:
                out["missing"] += 1
            out["units"].append(row)
        out["note"] = ("有 %d 台车带自制武器（共 %d 件）；其中 %d 台的后端 respawn 清单缺条目 → "
                       "陆战（地面战）可能选不到/出生被判「无效挂载预设」。"
                       "点「修复后端挂载清单」或重新装机一次即可补上"
                       % (len(out["units"]), sum(len(v) for v in keys_by_unit.values()), out["missing"]))
        return out
        return out

    def backend_catalogs_repair(self):
        """修复：把「所有带自制武器的单位」重新同步进两份后端清单（需先装机落盘）。"""
        if self.char.edited:
            return {"ok": False, "error": "还有未安装的改动：请先点「保存并安装到游戏」，再修复后端清单"}
        units = self._units_with_custom_weapons()
        if not units:
            return {"ok": True, "entitlementUnits": 0, "catalogUnits": 0,
                    "note": "没有找到自制武器条目（无需修复）"}
        return self._sync_backend_catalogs(units=units)

    def _sync_backend_catalogs(self, wpcost_tree=None, write=True, paths=None, units=None):
        """装机后同步后端两个挂载校验 JSON。paths 仅供测试；units=本次改动的载具集合。"""
        p = self._backend_sync_payload(wpcost_tree, units=units)
        if not p.get("ok"):
            return {"ok": False, "skipped": bool(p.get("skipped")),
                    "error": p.get("error"), "note": p.get("note")}
        ent_changed, cat_changed, sha_changed = p["entChanged"], p["catChanged"], p["shaChanged"]
        if not (ent_changed or cat_changed or sha_changed):
            return {"ok": True, "skipped": False, "entitlementUnits": 0, "catalogUnits": 0,
                    "note": "后端挂载校验数据已是最新（无需改动）"}
        if write:
            ent_path, cat_path = (paths or (W.GAME / "data/weapon-entitlements.json",
                                            W.GAME / "data/respawn-support-catalog.json"))
            try:
                # 只写真正变了的文件：catalog 是排序紧凑编码，没必要为 sha 变化整体重写
                if ent_changed or sha_changed:
                    Path(ent_path).write_text(
                        json.dumps(p["ent"], ensure_ascii=False, separators=(",", ":")) + "\n",
                        encoding="utf-8")
                if cat_changed:
                    Path(cat_path).write_text(
                        json.dumps(p["cat"], ensure_ascii=False, sort_keys=True,
                                   separators=(",", ":")) + "\n",
                        encoding="utf-8", newline="\n")
            except Exception as e:
                return {"ok": False, "error": "写后端 JSON 失败：%s" % e,
                        "entitlementUnits": ent_changed, "catalogUnits": cat_changed}
        return {"ok": True, "skipped": False, "entitlementUnits": ent_changed,
                "catalogUnits": cat_changed, "shaChanged": sha_changed, "note": p["note"]}

    # ---------------- 安装
    def install(self, tag="webtool"):
        # 并发保护：先抢锁再干活。抢不到 = 已有装机/回滚在跑 → 立刻返回明确错误，
        # 绝不并发跑两个 Installer.run()（否则 aces 与 manifest 摘要会不一致，客户端起不来）。
        if not self._op_lock.acquire(blocking=False):
            return {"ok": False, "error": "已有任务在跑（安装/回滚），请稍等再试"}
        self.busy = "安装中"
        self.progress = []
        pre_mounts = None
        dirty_files = 0
        try:
            # 装机前先从内存账本统计「自制武器挂载状态」（Installer.run() 之后内存树会被清空）
            dirty_units = set()
            try:
                pre_mounts = self._mod_weapon_mounts()
                dirty_files = sum(len(p.dirty()) for p in self.packages)
                # 本次改到哪些载具（挂载会同时改「机体 blk + wpcost」）→ 只同步它们的后端数据
                for _p in self.packages:
                    for _rel in _p.dirty():
                        _low = str(_rel).lower()
                        for _pref in ("gamedata/flightmodels/", "gamedata/units/tankmodels/",
                                      "gamedata/units/ships/", "gamedata/units/humans/"):
                            if _low.startswith(_pref) and _low.endswith(".blk") \
                                    and "weaponpresets" not in _low:
                                dirty_units.add(_low.rsplit("/", 1)[-1][:-4])
                # 关键（陆历「自定义武器不可用」）：很久前做的自制武器，那台车这次没被改动，
                # 但它可能**从来没进过**后端的 weapon-entitlements / respawn-support-catalog 清单
                # → 空战能选（走机体 weapon_presets），陆战出生时被后端判「无效挂载预设」。
                # 这些单位一并纳入本次后端同步（数量个位数~几十台）。
                dirty_units |= self._units_with_custom_weapons()
            except Exception:
                pre_mounts, dirty_files = None, 0
            # 装机首轮失败自动重试一次：常见瞬时原因（游戏进程刚退出仍被判"在运行"、
            # Windows 上容器/清单被短暂占用、ACL 生效延迟）。失败时 Installer 不会清
            # edited（wtlib Installer.run 只在成功时 clear），所以重试是幂等安全的。
            _TRANSIENT = ("还在运行", "占用", "被锁", "Permission", "WinError 5", "WinError 32",
                          "拒绝访问", "AccessDenied", "sharing violation", "cannot access",
                          "另一个程序正在使用")
            rep = {}
            for _attempt in (1, 2):
                inst = W.Installer(self.packages, tag=tag,
                                   progress=lambda msg, **kw: self.progress.append(msg))
                rep = inst.run()
                self.progress = inst.report.get("steps", [])
                if rep.get("ok"):
                    if _attempt == 2:
                        rep["retried"] = True
                        note("安装首轮失败，自动重试后成功（瞬时占用/进程未退净）")
                    break
                _err = str(rep.get("error") or "")
                if _attempt == 2 or not any(t in _err for t in _TRANSIENT):
                    break
                note("安装失败（疑似瞬时原因），1.5 秒后自动重试一次：" + _err.splitlines()[0][:160])
                time.sleep(1.5)
            # 安装完成提示必须区分两类结果：写进容器 ≠ 游戏里能挂
            if rep.get("ok"):
                ms = {"containerFiles": dirty_files,
                      "containerNote": f"已写入容器：{dirty_files} 个改动文件（aces/char）"}
                if isinstance(pre_mounts, dict) and pre_mounts:
                    mounted_n = sum(1 for n in pre_mounts.values() if n > 0)
                    total_n = len(pre_mounts)
                    points = sum(pre_mounts.values())
                    ms.update({"weapons": total_n, "mountedWeapons": mounted_n,
                               "unmountedWeapons": total_n - mounted_n,
                               "mountedPoints": points})
                    _mn = f"玩家自制武器：已挂载 {mounted_n}/{total_n} 件（共 {points} 个挂点）"
                    if total_n - mounted_n > 0:
                        _mn += (f"，另有 {total_n - mounted_n} 件未挂载（游戏内不可见；"
                                "到「挂载」页用「＋ 弹药」挂上）")
                    ms["mountNote"] = _mn
                rep["mountSummary"] = ms
                self._mod_mounts = None   # 装机后按新归档重算
                note(ms["containerNote"] + ("；" + ms["mountNote"] if ms.get("mountNote") else ""))
            if rep.get("ok"):
                # 跨国/自定义副本：工具改的是 aces 里的独立成员，游戏读的是 Mod 包 native blk
                # → 装机后把这批**被改过**的副本写回 Mod 包，否则游戏里看到的还是旧值。
                try:
                    _n_cross = self._cross_flush_native()
                    if _n_cross:
                        note("跨国副本已回写 %d 个 Mod native blk" % _n_cross)
                except Exception as _e:
                    note("跨国副本回写失败（不影响装机）：%r" % (_e,))
            if rep.get("ok"):
                # WOP 后端还读 data/weapon-entitlements.json + data/respawn-support-catalog.json：
                # 不同步 → 机库能选但出生报「无效的载具挂载预设 / Unknown spawn weapon preset」。
                try:
                    ds = self._sync_backend_catalogs(units=dirty_units)
                except Exception as _e:
                    ds = {"ok": False, "error": str(_e)}
                rep["dataSync"] = ds
                if ds.get("note"):
                    note(ds["note"])
                # P0：把本次改动载具身上的"工具注入改装件"同步到后端两套账本
                # （catalog + profile.sqlite3），否则游戏里改装件灰着装不上。
                try:
                    _ms2 = self._sync_tool_modifications(sorted(dirty_units))
                    rep["modSync"] = _ms2
                    _added = sum(len(v) for v in (_ms2.get("profileAdded") or {}).values())
                    if _added:
                        note("后端改装账本已同步：%d 个改装件（catalog/存档研究·拥有）" % _added)
                except Exception as _e:
                    rep["modSync"] = {"error": repr(_e)}
                    note("后端改装账本同步失败（不影响装机）：%r" % (_e,))
                if ds.get("ok") and (ds.get("entitlementUnits") or ds.get("catalogUnits")):
                    note("  后端数据：weapon-entitlements 更新 %s 个单位 / respawn-support-catalog 更新 %s 个单位"
                         % (ds.get("entitlementUnits"), ds.get("catalogUnits")))
            if rep.get("ok"):
                # 装机成功后磁盘归档已换新，但服务端内存里可能还是装机前的旧归档/缓存
                # → 紧接着的 /api/ammo、/api/tank 仍会返回旧值，玩家会误判「改了没生效」。
                # 这里立刻重开归档，让读接口拿到装进游戏的新数据（不必手动 /api/reload）。
                # P0-4：先修 ACL，再重开归档。旧顺序是先 reopen（新 aces 可能暂时读不了）→
                # boot 直接失败 → ready=False / 改动被清 → 之后修好 ACL 也不会再打开。
                try:
                    rep["acesAcl"] = self._repair_aces_acl_now()
                    note("装机后 aces 权限检查/修复：%s"
                         % json.dumps(rep["acesAcl"], ensure_ascii=False)[:240])
                except Exception as _acl_exc:
                    rep["acesAclError"] = repr(_acl_exc)
                try:
                    self._reopen_after_install()
                    rep["reloaded"] = True
                    note("已重开归档：后续读接口直接返回装机后的新数据")
                except Exception as _e:
                    rep["reloaded"] = False
                    rep["reloadError"] = repr(_e)
                    rep["reopenFailed"] = True
                    note("⚠ 装机成功但重开归档失败（已保留未安装改动；请点「修复权限」或重新打开工具）：%r" % (_e,))
            if rep.get("ok"):
                # 权限已在 reopen 之前修过；这里只补「重建脚本补丁」（幂等）。
                try:
                    rep["acesAclPatch"] = self._ensure_aces_acl_patch()
                except Exception as _acl_exc:
                    rep["acesAclPatchError"] = repr(_acl_exc)
            self.last_install = {**rep, "when": time.strftime("%Y-%m-%d %H:%M:%S")}
            note(("安装成功" if rep["ok"] else "安装失败") + f"：{rep.get('error') or ''}")
            for k, v in (rep.get("sha") or {}).items():
                note(f"  {k} sha256 = {v[:16]}…")
            if rep.get("backup"):
                note(f"  备份 = {rep['backup']}")
            if rep.get("integrity"):
                note(f"  完整性 [OK] {rep['integrity']['ok_lines']} 项 / 异常 {rep['integrity']['bad_lines']} 项")
            return rep
        except Exception:
            self.last_install = {"ok": False, "error": traceback.format_exc(),
                                 "when": time.strftime("%Y-%m-%d %H:%M:%S")}
            note("安装异常：" + self.last_install["error"].splitlines()[-1])
            return self.last_install
        finally:
            self.busy = None
            try:
                self._op_lock.release()
            except Exception:
                pass
            with self._pending_lock:
                self._pending_cache.clear()   # Installer.run() 会清空 edited，明细缓存同步作废

    # ================================================================ 便捷开关：解除「挂载超过权重」限制
    # 思路来自玩家反馈（mod 机制开关），但补丁实现是重写的、按特征行/AST 定位：
    #   backend/mod_loader.py            MECHANICS 里增加 allowOverBattleRatingLoadout: (0, 1)
    #   backend/dynamic_battle_ratings.py  validate_loadout() 开头按机制开关放行
    #   Mod/noloadoutbr/{mod.json,rules.json} + Mod/config.json 启用
    # 默认关闭；关闭时反向移除补丁 + 删模组 + 撤 config（不整文件覆盖、不动其它 mod）。
    NO_LOADOUT_BR_ID = "noloadoutbr"
    NOLOADOUTBR_KEY = "allowOverBattleRatingLoadout"
    NOLOADOUTBR_VALUE = "(0, 1)"
    NOLOADOUTBR_BAK = "wttool"

    def _backend_file(self, name):
        return Path(W.GAME) / "backend" / name

    def _noloadoutbr_files(self):
        return (self._backend_file("mod_loader.py"),
                self._backend_file("dynamic_battle_ratings.py"))

    def _noloadoutbr_dir(self):
        return Path(W.GAME) / "Mod" / self.NO_LOADOUT_BR_ID

    def _mod_config_path(self):
        return Path(W.GAME) / "Mod" / "config.json"

    def _mod_enabled_now(self, mod_id):
        try:
            data = json.loads(self._mod_config_path().read_text(encoding="utf-8-sig"))
            return bool(((data.get("enabled") or {}) if isinstance(data, dict) else {}).get(mod_id))
        except Exception:
            return False

    @staticmethod
    def _state_payload(state, ok, **extra):
        out = dict(state or {})
        out.pop("ok", None)
        out["ok"] = bool(ok)
        out.update(extra)
        return out

    def noloadoutbr_state(self):
        """开关状态：后端两处补丁 / 模组文件 / config 启用 / 是否完全生效。"""
        state = {"modId": self.NO_LOADOUT_BR_ID, "active": False,
                 "backendModLoader": False, "backendDynamicBR": False,
                 "modFiles": False, "enabled": False, "externalPatch": False,
                 "backup": [], "error": "",
                 "note": "改动后需要完全退出游戏再启动才生效（后端在游戏进程里运行）。"}
        try:
            ml, br = self._noloadoutbr_files()
            ml_text = _read_text_file(ml)[0] if ml.is_file() else ""
            br_text = _read_text_file(br)[0] if br.is_file() else ""
            state["backendModLoader"] = self.NOLOADOUTBR_KEY in ml_text
            state["backendDynamicBR"] = _DYN_BR_MARK in br_text
            state["backup"] = [str(p) for p in (
                ml.with_name(ml.name + ".bak-" + self.NOLOADOUTBR_BAK),
                br.with_name(br.name + ".bak-" + self.NOLOADOUTBR_BAK)) if p.is_file()]
            d = self._noloadoutbr_dir()
            state["modFiles"] = (d / "mod.json").is_file() and (d / "rules.json").is_file()
            state["enabled"] = self._mod_enabled_now(self.NO_LOADOUT_BR_ID)
            state["active"] = bool(state["backendModLoader"] and state["backendDynamicBR"]
                                   and state["modFiles"] and state["enabled"])
            state["externalPatch"] = bool((state["backendModLoader"] or state["backendDynamicBR"])
                                          and not state["backup"])
        except Exception as exc:
            state["error"] = str(exc)[:200]
        return state

    def _apply_noloadoutbr_backend(self):
        """给游戏 backend 打两处补丁（先编译校验、再备份、最后原子写）。"""
        changed = []
        ml, br = self._noloadoutbr_files()
        for path in (ml, br):
            if not path.is_file():
                raise ValueError("找不到 %s（游戏目录设置不对？）" % path)
        text, bom, nl = _read_text_file(ml)
        new, ch = _patch_mechanics_key(text, self.NOLOADOUTBR_KEY, self.NOLOADOUTBR_VALUE)
        if ch:
            _compile_check(new, ml)
            _backup_once(ml, self.NOLOADOUTBR_BAK)
            _write_text_atomic(ml, new, bom, nl)
            changed.append(ml.name)
        text, bom, nl = _read_text_file(br)
        new, ch = _patch_validate_loadout(text)
        if ch:
            _compile_check(new, br)
            _backup_once(br, self.NOLOADOUTBR_BAK)
            _write_text_atomic(br, new, bom, nl)
            changed.append(br.name)
        return changed

    def _restore_noloadoutbr_backend(self):
        """反向移除补丁：优先按补丁片段移除；移除结果与备份一致才整文件还原。"""
        changed = []
        ml, br = self._noloadoutbr_files()
        specs = ((ml, lambda t: _unpatch_mechanics_key(t, self.NOLOADOUTBR_KEY, self.NOLOADOUTBR_VALUE),
                  self.NOLOADOUTBR_KEY),
                 (br, _unpatch_validate_loadout, _DYN_BR_MARK))
        for path, unpatch, marker in specs:
            if not path.is_file():
                continue
            text, bom, nl = _read_text_file(path)
            if marker not in text:
                continue
            new = unpatch(text)
            if new == text:
                continue
            bak = path.with_name(path.name + ".bak-" + self.NOLOADOUTBR_BAK)
            if bak.is_file():
                bak_text = _read_text_file(bak)[0]
                if new.strip() == bak_text.strip():      # 期间没人改过游戏文件 → 直接还原原始字节
                    _write_bytes_atomic(path, bak.read_bytes())
                    changed.append(path.name + "（还原 .bak）")
                    continue
            _compile_check(new, path)
            _write_text_atomic(path, new, bom, nl)
            changed.append(path.name + "（只移除补丁片段）")
        return changed

    def _write_noloadoutbr_mod(self):
        d = self._noloadoutbr_dir()
        d.mkdir(parents=True, exist_ok=True)
        mod = {
            "apiVersion": 1,
            "id": self.NO_LOADOUT_BR_ID,
            "name": "解除挂载权重限制",
            "version": "1.0.0",
            "description": ("允许任意武器/挂载无视动态权重步骤出战，不再提示"
                            "「所选挂载超过该载具在本场对局锁定的权重」。"
                            "由 WT 改模工具开关生成，关闭开关即删除本模组。"),
            "defaultEnabled": True,
            "mechanics": "rules.json",
        }
        _write_bytes_atomic(d / "mod.json",
                            (json.dumps(mod, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        _write_bytes_atomic(d / "rules.json",
                            (json.dumps({self.NOLOADOUTBR_KEY: 1}, ensure_ascii=False, indent=2)
                             + "\n").encode("utf-8"))
        return d

    def _remove_noloadoutbr_mod(self):
        d = self._noloadoutbr_dir()
        if d.is_dir() and d.name == self.NO_LOADOUT_BR_ID:
            shutil.rmtree(d, ignore_errors=True)
        return not d.exists()

    def _set_mod_enabled(self, mod_id, on):
        """改 Mod/config.json 的 enabled（保留其它模组与格式无关字段）。"""
        path = self._mod_config_path()
        bak = path.with_name(path.name + ".bak-" + self.NOLOADOUTBR_BAK)
        if path.is_file() and not bak.exists():
            shutil.copy2(path, bak)          # 首次开关前留一份原样备份，关回时能原样还原格式
        data = {}
        if path.is_file():
            try:
                data = json.loads(path.read_text(encoding="utf-8-sig"))
            except Exception:
                data = {}
        if not isinstance(data, dict):
            data = {}
        enabled = data.get("enabled")
        if not isinstance(enabled, dict):
            enabled = {}
        data["enabled"] = enabled
        data.setdefault("apiVersion", 1)
        if on:
            enabled[mod_id] = True
        else:
            enabled.pop(mod_id, None)
        if not on and bak.is_file():         # 关回后与原始内容等价 → 直接还原原始字节（保住原格式）
            try:
                if json.loads(bak.read_text(encoding="utf-8-sig")) == data:
                    _write_bytes_atomic(path, bak.read_bytes())
                    return data
            except Exception:
                pass
        _write_bytes_atomic(path, (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        return data

    def _verify_noloadoutbr(self, mode):
        """用游戏自己的 backend 实测：包能编译 + validate_loadout 的放行/拦截行为。"""
        mode = "on" if str(mode) == "on" else "off"
        game_py = Path(W.GAME) / "runtime" / "python" / "python.exe"
        python = str(game_py) if game_py.is_file() else sys.executable
        script = r'''
import json, sys
from pathlib import Path
proj = Path(__GAME__)
sys.path.insert(0, str(proj / "backend"))
import mod_loader, dynamic_battle_ratings
catalog = json.loads((proj / "data/unit-catalog.json").read_text(encoding="utf-8-sig"))["units"]
doc, rows, files = mod_loader.compile_packages(proj, catalog)
row = next((r for r in rows if r["id"] == "noloadoutbr"), None)
out = {"compileError": (row or {}).get("error", "missing"), "mechanics": doc.get("mechanics", {})}
unit = preset = None
for name, rules in dynamic_battle_ratings.DATA.items():
    for pname, steps in (rules.get("presets") or {}).items():
        if steps and pname:
            unit, preset = name, pname
            break
    if unit:
        break
out["probe"] = [unit, preset]
if unit:
    frozen = {"mrankDeltaByUnit": {unit: 0}}
    loadout = {"weapon": preset, "custom": {}, "customSlots": []}
    try:
        dynamic_battle_ratings.validate_loadout(
            {"modRules": {"allowOverBattleRatingLoadout": 1}, "modeRules": frozen}, unit, loadout)
        out["allowPass"] = True
    except Exception as exc:
        out["allowPass"] = False
        out["allowError"] = str(exc)[:80]
    try:
        dynamic_battle_ratings.validate_loadout(
            {"modRules": {}, "modeRules": frozen}, unit, loadout)
        out["offPass"] = True
    except Exception as exc:
        out["offPass"] = False
        out["offError"] = str(exc)[:80]
print("WTVERIFY:" + json.dumps(out, ensure_ascii=False))
'''.replace("__GAME__", json.dumps(str(W.GAME)))
        try:
            proc = subprocess.run([python, "-X", "utf8", "-c", script], cwd=str(W.GAME),
                                  capture_output=True, text=True, encoding="utf-8",
                                  errors="replace", timeout=240,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except Exception as exc:
            return {"ok": False, "mode": mode, "detail": "校验进程启动失败：%r" % (exc,)}
        payload = None
        for line in (proc.stdout or "").splitlines():
            if line.startswith("WTVERIFY:"):
                try:
                    payload = json.loads(line[len("WTVERIFY:"):])
                except Exception:
                    payload = None
        if payload is None:
            return {"ok": False, "mode": mode,
                    "detail": "校验无有效输出：%s" % ((proc.stderr or proc.stdout or "")[-300:])}
        mech = payload.get("mechanics") or {}
        probe = payload.get("probe") or [None, None]
        if mode == "on":
            ok = (payload.get("compileError") == ""
                  and mech.get(self.NOLOADOUTBR_KEY) == 1
                  and (payload.get("allowPass") is True or not probe[0]))
        else:
            ok = (payload.get("compileError") == "missing"
                  and payload.get("allowPass") is False
                  and (payload.get("offPass") is False or not probe[0]))
        return {"ok": bool(ok), "mode": mode, "detail": payload}

    def noloadoutbr_set(self, on):
        """打开/关闭「解除挂载权重限制」：三处一起改、失败自动回滚、改完实测。"""
        if not isinstance(on, bool):
            raise ValueError("on 必须是 true/false")
        if on:
            try:
                changed = self._apply_noloadoutbr_backend()
                self._write_noloadoutbr_mod()
                self._set_mod_enabled(self.NO_LOADOUT_BR_ID, True)
            except Exception as exc:
                try:
                    self._restore_noloadoutbr_backend()
                    self._remove_noloadoutbr_mod()
                    self._set_mod_enabled(self.NO_LOADOUT_BR_ID, False)
                except Exception:
                    pass
                return self._state_payload(self.noloadoutbr_state(), False,
                                           error="开启失败，已自动回滚：%s" % str(exc)[:240])
            verify = self._verify_noloadoutbr("on")
            if not verify.get("ok"):
                try:
                    self._restore_noloadoutbr_backend()
                    self._remove_noloadoutbr_mod()
                    self._set_mod_enabled(self.NO_LOADOUT_BR_ID, False)
                except Exception:
                    pass
                return self._state_payload(self.noloadoutbr_state(), False,
                                           error="开启后实测未通过，已自动回滚", verify=verify)
            note("已开启「解除挂载权重限制」：backend 两处补丁 + Mod/%s + config 启用；需重启游戏生效"
                 % self.NO_LOADOUT_BR_ID)
            return self._state_payload(self.noloadoutbr_state(), True, on=True, changed=changed,
                                       verify=verify,
                                       note="已开启：挂载不再受动态权重限制。完全退出游戏再启动后生效。")
        try:
            changed = self._restore_noloadoutbr_backend()
            self._remove_noloadoutbr_mod()
            self._set_mod_enabled(self.NO_LOADOUT_BR_ID, False)
        except Exception as exc:
            return self._state_payload(self.noloadoutbr_state(), False,
                                       error="关闭/还原失败：%s" % str(exc)[:240])
        verify = self._verify_noloadoutbr("off")
        if verify.get("ok"):
            note("已关闭「解除挂载权重限制」：backend 补丁已还原、Mod/%s 已删除、config 已撤销"
                 % self.NO_LOADOUT_BR_ID)
        else:
            note("关闭「解除挂载权重限制」后实测异常：%s"
                 % json.dumps(verify.get("detail"), ensure_ascii=False)[:300])
        return self._state_payload(self.noloadoutbr_state(), True, on=False, changed=changed,
                                   verify=verify,
                                   note=("已关闭并还原：恢复原版「所选挂载超过该载具在本场对局锁定的权重」校验。"
                                         "完全退出游戏再启动后生效。"))

    # ================================================================ aces 权限自动修复
    # 主方案：把 _repair_aces_acl 补丁注入游戏自己的 tools/rebuild_mod_resources.py
    #        （游戏以管理员重建资源后，重建脚本自己把权限修回普通用户可读 → 一劳永逸）；
    # 兜底：工具启动/装机时现场修复两份 aces（只碰 aces 文件，不动其它文件）。
    ACES_ACL_BAK = "wttool"

    def _rebuild_script(self):
        return Path(W.GAME) / "tools" / "rebuild_mod_resources.py"

    def _aces_files(self):
        files = [Path(W.ACES)]
        try:
            files += sorted((Path(W.GAME) / "data" / "client-base").glob("*/aces.vromfs.bin"))
        except Exception:
            pass
        return files

    def aces_fix_state(self):
        state = {"patched": False, "backup": "", "aces": {},
                 "lastRepair": getattr(self, "_aces_acl_last", None), "error": ""}
        try:
            path = self._rebuild_script()
            if path.is_file():
                state["patched"] = _ACES_ACL_MARK in _read_text_file(path)[0]
                bak = path.with_name(path.name + ".bak-" + self.ACES_ACL_BAK)
                state["backup"] = str(bak) if bak.is_file() else ""
            else:
                state["error"] = "找不到 tools/rebuild_mod_resources.py"
        except Exception as exc:
            state["error"] = str(exc)[:200]
        state["aces"] = {str(p): ("readable" if _acl_readable(p) else "denied")
                         for p in self._aces_files() if p.is_file()}
        return state

    def _ensure_aces_acl_patch(self):
        path = self._rebuild_script()
        if not path.is_file():
            return {"ok": False, "error": "找不到 tools/rebuild_mod_resources.py"}
        text, bom, nl = _read_text_file(path)
        if _ACES_ACL_MARK in text:
            return {"ok": True, "changed": False}
        new, ch = _patch_rebuild_aces_acl(text)
        if not ch:
            return {"ok": True, "changed": False}
        _compile_check(new, path)
        _backup_once(path, self.ACES_ACL_BAK)
        _write_text_atomic(path, new, bom, nl)
        note("已给 tools/rebuild_mod_resources.py 注入 aces 权限自愈补丁"
             "（以后游戏重建资源不会再弄丢权限）")
        return {"ok": True, "changed": True}

    def _restore_aces_acl_patch(self):
        path = self._rebuild_script()
        if not path.is_file():
            return {"ok": False, "error": "找不到 tools/rebuild_mod_resources.py"}
        text, bom, nl = _read_text_file(path)
        if _ACES_ACL_MARK not in text:
            return {"ok": True, "changed": False, "note": "重建脚本本来就没有本工具的补丁"}
        new = _unpatch_rebuild_aces_acl(text)
        if new == text:
            return {"ok": False, "error": "找到补丁标记但无法按特征行移除，未改动文件"}
        bak = path.with_name(path.name + ".bak-" + self.ACES_ACL_BAK)
        if bak.is_file():
            bak_text = _read_text_file(bak)[0]
            if new.strip() == bak_text.strip():
                _write_bytes_atomic(path, bak.read_bytes())
                return {"ok": True, "changed": True, "note": "已从 .bak 还原重建脚本"}
        _compile_check(new, path)
        _write_text_atomic(path, new, bom, nl)
        return {"ok": True, "changed": True,
                "note": "已按补丁片段移除（游戏脚本被更新过，未用旧备份覆盖）"}

    def _repair_aces_acl_now(self):
        res = repair_acl_files(self._aces_files())
        self._aces_acl_last = {"at": time.strftime("%Y-%m-%d %H:%M:%S"), "result": res}
        return res

    def _open_packages_with_acl_fix(self):
        """打开归档；权限被锁死时逐级自救（普通权限也能起来）：

        ① Python 侧 icacls/takeown（`_repair_aces_acl_now`，**需要管理员权限**）；
        ② 修不动 → 回退 **UAC 提权脚本** `fix_aces_acl.ps1`（`_try_fix_acl`，会自己弹 UAC）；
        ③ 仍失败 → 抛**人话**错误（不再把原始 PermissionError 堆栈丢给启动流程）。

        背景：管理员启动过游戏/被管理员重建过的 aces.vromfs.bin，普通用户会读不了；
        旧实现只做 ①，普通权限下 takeown/icacls 本身就会失败 → 再 open 仍报错 → 整个工具崩。
        """

        def _attempt():
            for p in self.packages:
                p.open()

        try:
            _attempt()
            return
        except Exception as exc:
            if "Permission" not in (type(exc).__name__ + str(exc))                     and "拒绝访问" not in str(exc):
                raise
            note("检测到资源包权限问题（%s），先尝试 Python 侧修复…" % type(exc).__name__)
            # ① Python 侧（需管理员）
            try:
                res = self._repair_aces_acl_now()
                note("aces 权限自动修复（Python）：%s"
                     % json.dumps(res, ensure_ascii=False)[:300])
            except Exception as exc2:
                note("aces 权限自动修复（Python）失败：%r" % (exc2,))
            try:
                _attempt()
                return
            except Exception:
                pass
            # ② 回退 UAC 提权脚本（会请求管理员）
            try:
                uac = _try_fix_acl()
                note("aces 权限回退 UAC 提权修复：%s"
                     % json.dumps(uac, ensure_ascii=False)[:300])
            except Exception as exc3:
                note("aces 权限回退 UAC 修复失败：%r" % (exc3,))
            try:
                _attempt()
                return
            except Exception:
                pass
            # ③ 仍失败：人话错误（不带原始堆栈），交给 boot 的 acl_denied 分支展示
            _c = ""
            try:
                _c = str(self.packages[0].container) if self.packages else ""
            except Exception:
                _c = ""
            raise RuntimeError(
                "资源包被系统权限锁住，当前用户读不了（Permission denied%s）。\n"
                "处理办法：完全退出游戏后 ① 点页面上的「修复权限」重试；"
                "② 或右键工具目录的「修复aces权限.cmd」→ 以管理员身份运行；"
                "③ 若刚才用管理员启动过游戏，用普通权限重开一次游戏即可。"
                % (("：" + _c) if _c else ""))

    def aces_fix_action(self, action):
        action = str(action or "repair")
        if action == "repair":
            res = self._repair_aces_acl_now()
            note("手动修复 aces 权限：%s" % json.dumps(res, ensure_ascii=False)[:300])
            ok = all(v in ("readable", "granted", "reset", "missing") for v in res.values())
            return self._state_payload(self.aces_fix_state(), ok, action=action, result=res)
        if action == "apply":
            rep = self._ensure_aces_acl_patch()
            return self._state_payload(self.aces_fix_state(), bool(rep.get("ok")),
                                       action=action, result=rep)
        if action == "restore":
            rep = self._restore_aces_acl_patch()
            return self._state_payload(self.aces_fix_state(), bool(rep.get("ok")),
                                       action=action, result=rep)
        raise ValueError("未知 action：%s" % action)

    def _noloadoutbr_selfcheck(self):
        """启动自检：游戏升级可能覆盖 backend 文件。

        若 Mod/noloadoutbr 还在、但 backend 补丁没了（典型：游戏更新把 mod_loader.py
        / dynamic_battle_ratings.py 换回原版），整包会报「未知或越界的机制参数」。
        这里自动把两处补丁补回（幂等），并重新确认 config 启用。
        """
        state = self.noloadoutbr_state()
        if state.get("modFiles") and not (state.get("backendModLoader")
                                          and state.get("backendDynamicBR")):
            changed = self._apply_noloadoutbr_backend()
            self._set_mod_enabled(self.NO_LOADOUT_BR_ID, True)
            note("检测到挂载权重模组存在但 backend 补丁缺失（可能被游戏更新覆盖），"
                 "已自动补回：%s" % (", ".join(changed) or "无需改动"))
            return {"repaired": True, "changed": changed}
        return {"repaired": False}

    def _reopen_after_install(self):
        """装机成功后重开归档：让下一次读接口立刻看到「装进游戏」的新数据。

        P0-4 修复：
        * **不再先清 edited**（旧实现先 close+清空+ready=False 再 boot，boot 失败就把用户改动
          一起丢掉，界面还 503 —— 审计窗口里真发生过）；
        * 失败**重试一次**（新写的 client aces 可能刚写完 ACL 还没生效/被杀软短暂占用）；
        * 仍失败 → 恢复全部内存改动、保持 ready=False、错误写进 report，交给前端提示
          「修权限 / 重开归档」，绝不静默清空。
        """
        saved = {}
        for pk in self.packages:
            try:
                saved[pk.key] = dict(pk.edited)
            except Exception:
                saved[pk.key] = {}
        for pk in self.packages:
            try:
                pk.close()
            except Exception:
                pass
        self.ready = False
        last_err = None
        for attempt in (1, 2):
            try:
                self.boot()
                if self.ready:
                    break
                last_err = RuntimeError(self.err or "boot() 后仍未就绪")
            except Exception as e:
                last_err = e
            self._step_error = repr(last_err)
            if attempt == 1:
                # 重试间隙清掉 err：否则这 0.8s 里 /api/status 会把徽标误报成「启动失败」，
                # 而实际上还在重试，下一次可能就成功了 → 徽标「就绪/启动失败」反复横跳。
                self.err = None
                time.sleep(0.8)
        if not self.ready:
            # 恢复用户改动（boot 失败时 Package.edited 可能被 boot 流程动过，这里以快照为准）
            for pk in self.packages:
                try:
                    pk.edited.clear()
                    pk.edited.update(saved.get(pk.key) or {})
                except Exception:
                    pass
            raise RuntimeError("重开归档失败（已保留 %d 个文件的未安装改动）：%r"
                              % (len(saved), last_err))
        # 成功后才清空改动与树缓存
        for pk in self.packages:
            try:
                pk.edited.clear()
                pk._trees.clear()
            except Exception:
                pass

    @staticmethod
    def _safe(fn, default=None):
        """status 里的可选字段：boot 失败/未完成时降级，绝不让 /api/status 500。"""
        try:
            return fn()
        except Exception:
            return default

    # tasklist 子进程在高负载（游戏重建资源/杀软扫描）下会明显变慢，而 /api/status 每 4s 被轮询一次。
    # 结果做 5 秒内存缓存：绝不让两个 tasklist 串行阻塞把 status 拖到前端 30s 超时。
    def _cached_proc_running(self):
        # 只读后台线程刷新好的缓存，绝不在 /api/status 里同步起 tasklist 子进程
        # （游戏重建资源时 tasklist 可能几秒~几十秒才返回 → /api/status 被拖超时 → 徽标「读取游戏数据」跳）
        c = getattr(self, "_proc_cache", None)
        return c[1] if c else None

    def _cached_python_running(self):
        c = getattr(self, "_python_cache", None)
        return c[1] if c else 0

    def status(self):
        return {
            "ready": self.ready, "error": self.err, "port": PORT,
            "units": self._safe(lambda: len(self.units), 0), "meta": self.meta,
            "warmup": self._safe(lambda: dict(self.warmup), {}),
            "sync": self._safe(SYNC.snapshot, {}),   # 进度（前端轮询 /api/sync）
            "busy": self.busy, "progress": self.progress[-40:],
            "dirty": self._safe(lambda: {p.key: p.dirty() for p in self.packages if p.edited}, {}),
            # Mod/ 目录（跨国/自定义副本）的待生效状态：不经过 aces/char 内存包，
            # 但玩家要能看到「已改、还没生效」，并让「保存并安装」按钮亮起来。
            "mods": self._safe(self.mods_pending_state, {}),
            "lastInstall": self.last_install,
            "log": MSG[-40:],
            "logJa": self._safe(lambda: [_log_ja(m) for m in MSG[-40:]], []),
            "logLangs": self._safe(lambda: {lg: [_log_lang(m, lg) for m in MSG[-40:]]
                                    for lg in ("ja", "en", "ru", "ko")}, {}),
            # 跨国复制写 vehicles.json 时的目标格式（由游戏 backend/mod_loader.py 白名单决定）
            "modLoader": self._safe(self._cross_mod_probe, {}),
            # 便捷开关：解除「挂载超过权重」限制 / aces 权限自动修复（设置页用）
            "noloadoutbr": self._safe(self.noloadoutbr_state, {}),
            "acesFix": self._safe(self.aces_fix_state, {}),
            "game": self._safe(self._cached_proc_running, None),
            "python": self._safe(self._cached_python_running, 0),
            "work": self._safe(lambda: str(W.WT_HOME), ""),
            "version": self._safe(lambda: ".".join(map(str, W.VERSION)), ""),
            "toolVersion": W.TOOL_VERSION,
            "gamePath": self._safe(lambda: str(W.GAME) if W.GAME else None, None),
            "integrity": {"ok": self._safe(lambda: self.integrity_ok, True),
                          "msg": self._safe(lambda: self.integrity_msg, "")},
        }

    # ================================================================ 待改动明细（预览 / 撤销）
    """玩家要「预览本次所有改动 + 单条删除」。

    wtlib 的编辑模型是「整棵树进内存」（`Package.edited[成员] = blk 树`），没有逐字段的修改
    流水；100 多个写点逐个补记既不可靠也容易漏。所以明细改为「归档原树 vs 内存树」按字段
    递归比较：
      * 只列出真正不同的标量字段（段落/字段路径 + 原值 → 新值）；
      * 整段新增/删除只记 1 条，不把新段落展开成几十行；
      * 新增成员（put_new）、非 blk 成员（lang/*.csv 这类 bytes）各记 1 条文件级改动。
    撤销 = 把原树里的那个节点写回内存树；该文件改回原样后自动从 dirty 里消失。
    结果按「文件」缓存：apply/install/reload/restore 后整体失效，单条撤销后只重算那一个文件
    （wpcost.blk 这类大文件解一次约 5s，不能每次都全量重算）。
    """
    _PENDING_CAP = 2000       # 单个文件最多列多少条（超出截断并提示）

    def _unit_index(self):
        """载具 id / blk 路径 → unit（明细里标「所属载具」用）。"""
        if self._unit_by_id is None or self._unit_by_blk is None:
            by_id, by_blk = {}, {}
            for u in self.units or []:
                uid = str(u.get("id") or "").lower()
                if uid:
                    by_id.setdefault(uid, u)
                blk = str(u.get("blk") or "").lower()
                if blk:
                    by_blk.setdefault(blk, u)
            self._unit_by_id, self._unit_by_blk = by_id, by_blk
        return self._unit_by_id, self._unit_by_blk

    def _pending_file_label(self, pkg, act):
        """成员路径 → 玩家看得懂的文件名（载具名 / 武器名 / 全局表名）。"""
        low = act.lower()
        stem = low.rsplit("/", 1)[-1]
        if stem.endswith(".blk"):
            stem = stem[:-4]
        by_id, by_blk = self._unit_index()
        u = by_blk.get(low)
        if u:
            return str(u.get("name") or u.get("id") or stem)
        if pkg.key == "char":
            if low == W.WPC.lower():
                return "改装 / 经济成本表（全载具）"
            if low == "config/shop.blk":
                return "科技树商店"
            if low == W.MODS.lower():
                return "改装件效果表"
            return "char/" + act
        if pkg.key == "lang":
            return "语言表 " + stem
        if "/weapons/" in low:
            return "兵器 " + (N.weapon_cn(stem) or stem)
        if "/flightmodels/" in low:
            u = by_id.get(stem.lower())
            if u:
                return str(u.get("name") or stem) + " · 气动模型"
            return "飞行模型 " + stem
        if "/damage_model/" in low or "explosive" in low:
            return "全局表 " + stem
        u = by_id.get(stem.lower())
        if u:
            return str(u.get("name") or stem)
        return act.rsplit("/", 1)[-1]

    def _pending_ctx(self, tokens):
        """从字段路径里再找一层「所属载具」：wpcost 顶层键就是 unit 键；shop.blk 里单位 id 在深层。"""
        by_id, _ = self._unit_index()
        for k, _i, _s in reversed(tokens or []):
            u = by_id.get(str(k).lower())
            if u:
                return str(u.get("name") or u.get("id") or k)
        return ""

    def _pending_file_rows(self, pkg, act, tree):
        """一个内存成员的逐字段明细 → (rows, truncated)。"""
        label = self._pending_file_label(pkg, act)
        rows, truncated = [], False

        def add(op, tokens, old=None, new=None, old_node=None, okey=None, ekey=None):
            rows.append({
                "op": op, "container": pkg.key, "path": act,
                "field": _p_field(tokens), "tokens": list(tokens),
                "label": label, "ctx": self._pending_ctx(tokens),
                "old": old, "new": new,
                "_old_node": old_node, "_okey": okey, "_ekey": ekey,
            })

        # 1) 非 blk 成员（lang/*.csv 这类 bytes/str）：整文件一条
        if not isinstance(tree, dict):
            try:
                orig = pkg.raw(act)
            except Exception:
                orig = b""
            add("file", [], old="文件", new=_p_file_delta(orig, tree), old_node=orig)
            return rows, False

        # 2) blk 树：先取归档里的原树
        # 注意：必须和 Package.load() 一样在包锁里做 raw+dec —— arch.dctx（zstd 解压上下文）
        # 不是线程安全的，并发解码会偶发失败（开机 _warm_meta 线程还在读 blk 时特别容易撞）。
        try:
            with pkg.lock:
                orig = W.dec(pkg.raw(act), pkg.arch)
        except Exception as e:
            if self._is_new_member(pkg, act):
                add("newfile", [], old=None,
                    new="新增文件（%d 个字段）" % _p_leaves(tree))
            else:
                add("opaque", [], old=None,
                    new="无法读取原文件（%r），只能整文件撤销" % (e,))
            return rows, False
        if not isinstance(orig, dict):
            add("file", [], old="文件", new=_p_file_delta(orig, tree), old_node=orig)
            return rows, False

        truncated = self._diff_section(orig, tree, [], add, 0, rows)
        return rows, truncated

    def _diff_section(self, o_sec, e_sec, tokens, add, depth, rows):
        """递归比较两个段落，只把不同的字段写进 add()。返回是否因条数上限被截断。"""
        for ekey, e_vals in e_sec.items():
            if len(rows) >= self._PENDING_CAP:
                return True
            k = str(ekey)
            e_list = list(e_vals) if isinstance(e_vals, (list, tuple)) else [e_vals]
            o_vals = o_sec.get(k, _MISS)
            if o_vals is _MISS:
                o_list, okey = [], None
            else:
                o_list = list(o_vals) if isinstance(o_vals, (list, tuple)) else [o_vals]
                okey = next((kk for kk in o_sec.keys() if str(kk) == k), None)
            show = max(len(o_list), len(e_list)) > 1
            for i, ev in enumerate(e_list):
                tok = (k, i, show)
                tk = tokens + [tok]
                if i < len(o_list):
                    ov = o_list[i]
                    if isinstance(ov, dict) and isinstance(ev, dict):
                        if depth > 200:
                            continue
                        if self._diff_section(ov, ev, tk, add, depth + 1, rows):
                            return True
                        continue
                    if isinstance(ov, dict) or isinstance(ev, dict):
                        add("changed", tk, old=_p_plain(ov), new=_p_plain(ev),
                            old_node=ov, okey=okey, ekey=ekey)
                    elif not _p_same(ov, ev):
                        add("changed", tk, old=_p_plain(ov), new=_p_plain(ev),
                            old_node=ov, okey=okey, ekey=ekey)
                else:
                    if isinstance(ev, dict):
                        add("addsec", tk, old=None,
                            new="新增段落（%d 个字段）" % _p_leaves(ev), ekey=ekey)
                    else:
                        add("added", tk, old=None, new=_p_plain(ev), ekey=ekey)
                if len(rows) >= self._PENDING_CAP:
                    return True
            for i in range(len(e_list), len(o_list)):
                ov = o_list[i]
                tok = (k, i, show)
                if isinstance(ov, dict):
                    add("delsec", tokens + [tok], old="删除段落（%d 个字段）" % _p_leaves(ov),
                        new=None, old_node=ov, okey=okey)
                else:
                    add("removed", tokens + [tok], old=_p_plain(ov), new=None,
                        old_node=ov, okey=okey)
                if len(rows) >= self._PENDING_CAP:
                    return True
        return False

    def pending(self):
        """GET /api/pending：本次所有待写入的内存改动（逐字段）。"""
        with self._pending_lock:
            rows, files, truncated = [], 0, False
            for pkg in self.packages:
                for act, tree in list(pkg.edited.items()):
                    key = (pkg.key, act.lower())
                    cache = self._pending_cache.get(key)
                    if cache is None or cache.get("tree") is not tree:
                        fres, trunc = self._pending_file_rows(pkg, act, tree)
                        cache = {"rows": fres, "truncated": trunc, "tree": tree}
                        self._pending_cache[key] = cache
                    if cache["rows"]:
                        files += 1
                    truncated = truncated or cache["truncated"]
                    for r in cache["rows"]:
                        rows.append(_p_public_row(r))
                # 纯删除（已装盘成员）：也列进待改动，否则前端看不到、计数为 0
                for act in sorted(getattr(pkg, "dropped", ()) or ()):
                    if not act or any(act.lower() == str(a).lower() for a in pkg.edited):
                        continue
                    files += 1
                    rows.append(_p_public_row({
                        "container": pkg.key, "path": act, "field": "", "op": "delete",
                        "before": "成员已装盘", "after": "安装时从容器剔除",
                        "note": "纯删除：安装后文件从容器里移除"}))
            mods = self.mods_pending_state()
            return {"ok": True, "count": len(rows) + (mods.get("value") or 0),
                    "files": files + (1 if mods.get("pending") else 0),
                    "truncated": truncated, "rows": rows, "mods": mods,
                    "dirty": {p.key: p.dirty() for p in self.packages if p.edited}}

    def revert_pending(self, rid):
        """POST /api/pending action=revert：撤销一条改动（只动内存，不碰游戏文件）。"""
        with self._pending_lock:
            self.pending()      # 保证缓存是最新的（前端一般是先 GET 再点撤销）
            target = None
            for pkg in self.packages:
                for act in list(pkg.edited.keys()):
                    cache = self._pending_cache.get((pkg.key, act.lower()))
                    if not cache:
                        continue
                    for row in cache["rows"]:
                        if _p_rid(pkg.key, act, row) == rid:
                            target = (pkg, act, row)
                            break
                    if target:
                        break
                if target:
                    break
            if target is None:
                raise KeyError("这条改动已经不存在（可能已被撤销或安装）")
            pkg, act, row = target
            op = row["op"]
            if op == "delete":
                pkg.dropped.discard(str(act).lower())
                try:
                    pkg.close()
                    pkg.open()
                except Exception:
                    pass
            elif op == "newfile":
                pkg.remove_new(act)
            elif op in ("file", "opaque"):
                pkg.edited.pop(act, None)
                pkg._trees.pop(act, None)
            else:
                tree = pkg.edited.get(act)
                if not isinstance(tree, dict):
                    raise KeyError("该改动所在文件已不是 blk 树，只能整文件撤销")
                self._revert_row(tree, row)
                pkg._trees[act] = tree
            # 明细里的每一条改动是互不重叠的（新增/删除段落不展开子字段），撤销一条 = 从缓存里
            # 删掉这一条；删空了说明这个文件已和归档原样完全一致 → 从 dirty 里消失（load 会重读原树）。
            # 这里刻意不重新解码原文件：wpcost.blk 这类大表解一次要 5s，单条撤销不该再等一次。
            key = (pkg.key, act.lower())
            cache = self._pending_cache.get(key) or {"rows": [], "truncated": False}
            cache["rows"] = [r for r in cache["rows"] if _p_rid(pkg.key, act, r) != rid]
            left = cache["rows"]
            if left:
                self._pending_cache[key] = cache
            else:
                self._pending_cache.pop(key, None)
                pkg.edited.pop(act, None)
                pkg._trees.pop(act, None)
            # 数据缓存失效（与 apply() 一致：当量和挂载/装甲视图都要重建）
            self._ammo_cat = None
            self._ammo_lib = None
            _cache_drop("ammo_library", "ammo_catalog")
            if pkg.key == "aces":
                MESH.clear()
            note("已撤销 1 处内存改动：" + (row["field"] or row["label"]))
            count = sum(len(c["rows"]) for c in self._pending_cache.values())
            return {"ok": True, "id": rid, "count": count,
                    "fileCleared": not left, "file": act, "container": pkg.key,
                    "dirty": {p.key: p.dirty() for p in self.packages if p.edited}}

    def _revert_row(self, tree, row):
        """把明细里这一条改动写回原值（定位用 row['tokens']，不信任前端传来的路径）。"""
        tokens = row.get("tokens") or []
        if not tokens:
            raise KeyError("无法定位改动字段")
        cur = tree
        for k, i, _show in tokens[:-1]:
            vals = cur.get(k)
            if not isinstance(vals, (list, tuple)) or i >= len(vals) \
                    or not isinstance(vals[i], dict):
                raise KeyError("字段路径已变化（%s），请重新打开预览再试" % row["field"])
            cur = vals[i]
        k, i, _show = tokens[-1]
        vals = cur.get(k)
        old = row.get("_old_node")
        op = row["op"]
        if op == "changed":
            if not isinstance(vals, (list, tuple)) or i >= len(vals):
                raise KeyError("字段位置已变化（%s）" % row["field"])
            vals[i] = old
        elif op in ("added", "addsec"):
            if not isinstance(vals, (list, tuple)) or i >= len(vals):
                raise KeyError("字段位置已变化（%s）" % row["field"])
            del vals[i]
            if not vals:
                del cur[row.get("_ekey") or k]
        elif op in ("removed", "delsec"):
            if isinstance(vals, (list, tuple)):
                vals.insert(i, old)
            else:
                cur[row.get("_okey") or Name.of(k)] = [old]
        else:
            raise KeyError("不支持的撤销类型：%s" % op)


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


STORE = Store()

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


# ================================================================ HTTP
class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    # 可 gzip 的响应类型（JSON / HTML / JS / CSS / 纯文本）。图片等二进制自己走 _send_img。
    _GZIP_TYPES = ("application/json", "text/html", "text/plain",
                   "application/javascript", "text/javascript", "text/css",
                   "image/svg+xml", "application/xml", "text/xml")

    def _send(self, code, body, ctype="application/json; charset=utf-8", gzip_ok=False, extra_headers=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False, default=str).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        # 禁止浏览器缓存：改完/回滚后刷新一定是新状态（之前会拿旧 JSON 显示旧树）。
        # P2-2：这里只发**一个** Cache-Control（以前下面又补了一个 no-store，浏览器收到两个头）。
        # 调用方通过 extra_headers 显式给了 Cache-Control（如 favicon）时，就不要再塞默认值。
        _has_cc = any(str(k).lower() == "cache-control" for k in (extra_headers or {}))
        if not _has_cc:
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
            self.send_header("Pragma", "no-cache")
            self.send_header("Expires", "0")
        for k, v in (extra_headers or {}).items():
            self.send_header(k, v)
        # P2-1：默认给文本类响应 gzip（index.html 655 KB、vendor JS、大的 JSON 目录）。
        # 阈值 1024 字节，太小的响应压缩反而更慢；客户端不支持就照旧明文。
        enc = False
        want_gzip = gzip_ok or str(ctype).split(";")[0].strip().lower() in self._GZIP_TYPES
        if want_gzip and len(body) > 1024 and "gzip" in (self.headers.get("Accept-Encoding") or "").lower():
            body = gzip.compress(body, 6)
            enc = True
        self.send_header("Content-Length", str(len(body)))
        if enc:
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Vary", "Accept-Encoding")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError, OSError):
            # 浏览器刷新/跳转会掐断连接，这是正常现象，静默即可，别刷屏 traceback
            pass

    def _send_img(self, data, mime, etag=None):
        """图片字节（图标/侧视图/科技树背景旗）：带 ETag + 长缓存。

        这些图都来自**只读归档图集**（atlases/tex/images.vromfs.bin），装机不会改它们；
        以前统一发 no-store，浏览器每切一次弹药/科技树视图都要重新请求上千个图标，
        页面迟迟不 "load"，截图/首屏都被拖慢。这里改成 public,max-age 一天 + ETag，
        浏览器第二次直接用缓存或 304，不再重新下载、也不再占服务端连接。
        """
        if etag is None and data:
            etag = '"' + hashlib.sha1(data).hexdigest()[:20] + '"'
        inm = (self.headers.get("If-None-Match") or "").strip()
        if etag and inm and (etag in inm or inm == "*"):
            self.send_response(304)
            self.send_header("ETag", etag)
            self.send_header("Cache-Control", "public, max-age=86400")
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "public, max-age=86400")
        if etag:
            self.send_header("ETag", etag)
        self.end_headers()
        self.wfile.write(data)

    def _send_gz(self, gz_bytes, ctype="application/json; charset=utf-8"):
        """发送已经 gzip 压缩好的字节（响应字节缓存用，避免重复 json 序列化 + gzip）。"""
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(gz_bytes)))
        self.send_header("Content-Encoding", "gzip")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(gz_bytes)

    # ---------------- 安全：同源 / Content-Type / 内部错误
    # 本工具是本地 HTTP 服务，**任何网页都能对 127.0.0.1 发跨域 POST**（CORS 不拦"发出"，
    # 只是拦"读回结果"；而我们的接口有副作用）。所以写接口必须校验来源：
    #   * Sec-Fetch-Site 存在且不是 same-origin / same-site / none → 拒绝（浏览器一定会带）；
    #   * Origin 存在时必须是本机回环（127.0.0.1 / localhost / [::1]，端口不限——端口会换）；
    #   * 没有 Origin = curl / 本地脚本 / 老浏览器 → 放行（不挡自己的自动化脚本）。
    _LOOPBACK_ORIGIN = re.compile(r"^https?://(127\.0\.0\.1|localhost|\[::1\])(:\d+)?$", re.I)

    def _is_same_origin(self):
        site = (self.headers.get("Sec-Fetch-Site") or "").strip().lower()
        if site and site not in ("same-origin", "same-site", "none"):
            return False
        origin = (self.headers.get("Origin") or "").strip()
        if not origin:
            return True                    # curl / 脚本调用：没有 Origin，放行
        if origin.lower() == "null":
            return False                   # file:// / 沙箱页面
        return bool(self._LOOPBACK_ORIGIN.match(origin))

    def _wants_debug(self):
        try:
            qs = parse_qs(urlparse(self.path).query)
            if (qs.get("debug") or [""])[0].strip() in ("1", "true", "yes"):
                return True
        except Exception:
            pass
        if API_DEBUG:
            return True
        return (self.headers.get("X-Debug") or "").strip() in ("1", "true")

    def _internal_error(self, e):
        return self._send(500, api_error_payload(e, where=self.path, debug=self._wants_debug()))

    # 服务未就绪时放行的接口（不影响启动排障；其它 /api/ 读接口统一 503 结构化说明）
    _NOT_READY_ALLOW = ("/api/status", "/api/sync", "/api/config",
                        "/api/errors", "/api/backups")

    def _not_ready_payload(self):
        """把「未就绪」细分成 booting / acl_denied / boot_failed，附人话说明和下一步。"""
        err = str(STORE.err or "")
        low = err.lower()
        if not err.strip():
            reason = "booting"
            msg = "服务正在启动/重建索引（首次启动通常 10~60 秒）"
            action = "等待启动完成；页面会自动恢复，无需反复刷新"
        elif ("permission" in low or "errno 13" in low or "access is denied" in low
              or "拒绝访问" in err or "eacces" in low):
            reason = "acl_denied"
            msg = "游戏容器文件当前用户读不了（aces/char/lang 权限问题），不是某个机型坏了"
            action = "点下面的「修复权限」按钮；或右键「修复aces权限.cmd」→ 以管理员身份运行，然后重启工具"
        else:
            reason = "boot_failed"
            msg = "服务启动失败（归档读取/解析异常）"
            action = "查看工具目录 logs\\server.log 与 _server_errors.log；必要时点「修复权限」"
        detail = ""
        if err:
            lines = [x.strip() for x in err.strip().splitlines() if x.strip()]
            detail = lines[-1][:300] if lines else err[:300]
        return {"error": "服务未就绪", "reason": reason,
                "message": msg, "action": action, "detail": detail}

    # ---------------- GET
    def do_GET(self):
        p = unquote(urlparse(self.path).path)
        # P0：未经就绪的 /api/ 读接口统一返回结构化 503（别让玩家把环境问题误判成"某机型坏了"）
        if p.startswith("/api/") and not STORE.ready and p not in self._NOT_READY_ALLOW:
            return self._send(503, self._not_ready_payload())
        try:
            if p in ("/", "/index.html"):
                return self._send(200, (ROOT / "index.html").read_bytes(),
                                  "text/html; charset=utf-8")
            if p in ("/favicon.ico", "/favicon.svg"):
                # P2-12：内联 SVG，别再 404（控制台每条页都报错）
                return self._send(200, _FAVICON_SVG, "image/svg+xml; charset=utf-8",
                                  extra_headers={"Cache-Control": "public, max-age=86400"})
            if p.startswith("/vendor/"):
                # three.js 与 3D 视图脚本（本地文件，离线可用；白名单防目录穿越）
                name = p[len("/vendor/"):]
                if "/" in name or "\\" in name or name.startswith("."):
                    return self._send(404, {"error": "not found"})
                f = ROOT / "vendor" / name
                if not f.is_file():
                    return self._send(404, {"error": "no such asset"})
                ctype = ("application/javascript; charset=utf-8"
                         if f.suffix in (".js", ".mjs") else "application/octet-stream")
                return self._send(200, f.read_bytes(), ctype, gzip_ok=True)
            if p.startswith("/i18n/"):
                # 多语言资源（data-zh.js / data-ja.js / i18n.js）：只读白名单，防目录穿越
                name = p[len("/i18n/"):]
                if "/" in name or "\\" in name or name.startswith("."):
                    return self._send(404, {"error": "not found"})
                f = ROOT / "i18n" / name
                if not f.is_file():
                    return self._send(404, {"error": "no such asset"})
                ctype = ("application/javascript; charset=utf-8"
                         if f.suffix in (".js", ".mjs") else
                         ("application/json; charset=utf-8" if f.suffix == ".json"
                          else "application/octet-stream"))
                return self._send(200, f.read_bytes(), ctype, gzip_ok=True)
            if p == "/api/status":
                return self._send(200, STORE.status())
            if p == "/api/sync":
                # 轻量进度接口：前端在长接口（>400ms）期间轮询它，显示「正在同步数据中… N%」
                snap = SYNC.snapshot()
                snap["warmup"] = dict(STORE.warmup)
                snap["ready"] = STORE.ready
                snap["meta"] = dict(STORE.meta)
                return self._send(200, snap)
            if p == "/api/cross-nation":
                # 跨国复制：已复制列表 + 可选国家/分支
                items = STORE._cross_load()
                shop = STORE.char.load("config/shop.blk")
                countries = [str(k) for k in shop.keys()]
                return self._send(200, {"items": items, "countries": countries,
                                        "branches": ["aviation", "helicopters", "army", "ships", "boats"]})
            if p == "/api/cross-mod":
                # 跨国复制（mod 系统版）：Mod/wt_cross_nation/vehicles.json 的列表 + 国家。
                # items 由 _cross_mod_items 归一（0.9.5 / 0.9.5+ 双 schema），并补界面用的
                # 派生字段（unit=母体、country=目标国、kind/page/rank/BR/img/icon）。
                # 这些副本**不在游戏原版 shop.blk** 里，科技树视图靠 items 单独一栏展示 + 移除。
                items = STORE._cross_mod_items()
                # 可选 unit=：带出该载具在 catalog 里的本国（「复制载具」弹窗显示用）
                unit = (parse_qs(urlparse(self.path).query).get("unit") or [""])[0].strip()
                unit_country = ""
                if unit:
                    unit_country = str((_load_catalog().get(unit.lower()) or {}).get("country") or "")
                    if not unit_country:
                        # 隐藏载具不在 catalog：国别从工具单位索引推
                        hit = next((u for u in (STORE.units or [])
                                    if str(u.get("id") or "").lower() == unit.lower()), None)
                        if hit:
                            unit_country = COUNTRY_IDS.get(hit.get("country") or "", "")
                probe = STORE._cross_mod_probe()
                return self._send(200, {"items": items,
                                        "countries": list(REAL_COUNTRIES),
                                        "countryNames": COUNTRY_CN,
                                        "unitCountry": unit_country,
                                        "unitCountryName": COUNTRY_CN.get(unit_country, ""),
                                        # 写入格式取决于游戏 backend/mod_loader.py 的版本
                                        # 0.9.5=旧 schema(country/gold) / 0.9.5+=新 schema(换壳)
                                        "modLoader": {"version": probe["version"],
                                                      "schema": probe["schema"],
                                                      "fields": list(probe["fields"]),
                                                      "note": probe["note"],
                                                      "path": probe["path"]},
                                        "modId": STORE.CROSS_MOD_ID})
            if p == "/api/pending":
                # 待改动明细（只读）：本次进内存、尚未安装的逐字段改动（预览面板数据源）
                if not STORE.ready:
                    return self._send(503, {"ok": False, **self._not_ready_payload()})
                return self._send(200, STORE.pending())
            if p == "/api/noloadoutbr":
                return self._send(200, {"ok": True, **STORE.noloadoutbr_state()})
            if p == "/api/backend-catalogs":
                try:
                    return self._send(200, STORE.backend_catalogs_state())
                except Exception as e:
                    return self._send(500, {"ok": False, "error": str(e)})
            if p == "/api/aces-fix":
                return self._send(200, {"ok": True, **STORE.aces_fix_state()})
            if p == "/api/country-changes":
                # 改国籍清单（只动 wpcost.country，不碰科技树）
                items = []
                try:
                    items = json.loads(COUNTRY_MANIFEST.read_text(encoding="utf-8"))
                except Exception:
                    items = []
                shop = STORE.char.load("config/shop.blk")
                countries = [str(k) for k in shop.keys()]
                return self._send(200, {"items": items, "countries": countries})
            if p == "/api/config":
                cfg = gameloc.read_config() or {}
                return self._send(200, {
                    "gamePath": str(W.GAME) if W.GAME else None,
                    "valid": gameloc.valid(W.GAME),
                    "configured": cfg.get("game_path"),
                })
            if p == "/api/shutdown":
                # GET 不该有副作用：以前 GET /api/shutdown 能直接结束进程（一张 <img> 就能关掉工具）。
                # 现在只接受 POST（见 do_POST），GET 明确 405，并顺带做同源校验。
                if not self._is_same_origin():
                    return self._send(403, {"error": "跨域请求被拒绝（同源校验失败）"})
                return self._send(405, {"error": "请用 POST /api/shutdown 停止服务（GET 不允许产生副作用）",
                                        "allow": "POST"})
            if p.startswith("/api/img/"):
                uid = p[len("/api/img/"):]
                img = find_unit_image(uid)
                if img is None:
                    return self._send(404, {"error": "no image"})
                return self._send_img(img.read_bytes(), "image/png")
            if p.startswith("/api/icon/"):
                # 武器/挂架/吊舱/单位图标。<name> 可以是 iconType、文件基名、单位 id（会再试 <id>_ico）。
                # 归档里没有的 → 返回统一占位图（200），前端 <img> 永远不会空白/破图。
                name = unquote(p[len("/api/icon/"):])
                got = STORE.icon_bytes(name)
                if got is None:
                    got = STORE.icon_placeholder()
                data, mime = got
                return self._send_img(data, mime)
            if p.startswith("/api/ammoicon/"):
                # 只读：弹药图标（游戏原版 UI 图集 client/ui/atlases.vromfs.bin → gameuiskin/<bulletType>.avif）
                # <name> = bulletType（如 ac_shell_tank / ap_ball_M2），?sub=ap 供退化映射用。
                if STORE.busy:
                    return self._send(503, {"error": "正在安装，稍等（打包中不能读归档）"})
                _iname = unquote(p[len("/api/ammoicon/"):]).strip()
                _iqs = parse_qs(urlparse(self.path).query)
                _isub = (_iqs.get("sub") or [""])[0].strip()
                _idata, _imime = STORE.ammoicon_bytes(_iname, _isub)
                if _idata is None:
                    return self._send(404, {"error": str(_imime)})
                return self._send_img(_idata, _imime)
            if p.startswith("/api/unitimg/"):
                # /api/unitimg/<kind>/<uid>  → 科技树侧视图 AVIF
                rest = p[len("/api/unitimg/"):].split("/", 1)
                if len(rest) != 2:
                    return self._send(404, {"error": "bad unitimg"})
                kind, uid = rest
                got = STORE.unit_image_bytes(kind, uid)
                if got is None:
                    return self._send(404, {"error": "no unit image"})
                data, mime = got
                return self._send_img(data, mime)
            if p == "/api/units":
                if not STORE.ready:
                    return self._send(503, {"error": "正在打开归档，请稍候", "detail": STORE.err})
                return self._send(200, STORE.units)
            if p == "/api/techtree":
                if not STORE.ready:
                    return self._send(503, {"error": "正在打开归档，请稍候", "detail": STORE.err})
                qs = parse_qs(urlparse(self.path).query)
                cq = (qs.get("country") or [None])[0]
                tq = (qs.get("type") or [None])[0]
                return self._send(200, STORE.techtree(cq, tq))
            if p == "/api/attachables":
                if not STORE.ready:
                    return self._send(503, {"error": "正在打开归档，请稍候", "detail": STORE.err})
                return self._send(200, STORE.attachables_list(), gzip_ok=True)
            if p == "/api/ammo-chain/repair":
                if not STORE.ready:
                    return self._send(503, {"ok": False, "error": "正在打开归档，请稍候"})
                return self._send(200, STORE.ammo_chain_repair(
                    str(payload.get("unit") or ""), payload.get("blk"),
                    payload.get("bulletName")))
            if p == "/api/ammo-chain":
                if not STORE.ready:
                    return self._send(503, {"error": "正在打开归档，请稍候", "detail": STORE.err})
                _qq = parse_qs(urlparse(self.path).query)
                return self._send(200, STORE.ammo_chain_diagnose((_qq.get("unit") or [""])[0]))
            if p == "/api/modification-sync":
                if not STORE.ready:
                    return self._send(503, {"error": "正在打开归档，请稍候", "detail": STORE.err})
                _qs2 = parse_qs(urlparse(self.path).query); u = (_qs2.get("unit") or [""])[0]
                if not u:
                    return self._send(200, STORE.catalog_audit())
                return self._send(200, STORE.modification_sync_state(u))
            if p == "/api/materials-detail":
                if not STORE.ready:
                    return self._send(503, {"error": "正在打开归档，请稍候", "detail": STORE.err})
                return self._send(200, STORE.armor_materials_detail(), gzip_ok=True)
            if p == "/api/materials":
                if not STORE.ready:
                    return self._send(503, {"error": "正在打开归档，请稍候", "detail": STORE.err})
                return self._send(200, STORE.armor_materials())
            if p == "/api/weaponnames":
                if not STORE.ready:
                    return self._send(503, {"error": "正在打开归档，请稍候", "detail": STORE.err})
                return self._send(200, STORE.weapon_names(), gzip_ok=True)
            if p == "/api/fieldoptions":
                if not STORE.ready:
                    return self._send(503, {"error": "正在打开归档，请稍候", "detail": STORE.err})
                return self._send(200, STORE.bullet_field_options())
            if p == "/api/explosives":
                if not STORE.ready:
                    return self._send(503, {"error": "正在打开归档，请稍候", "detail": STORE.err})
                return self._send(200, STORE.explosives_page())
            if p == "/api/overheat":
                if not STORE.ready:
                    return self._send(503, {"error": "正在打开归档，请稍候", "detail": STORE.err})
                return self._send(200, STORE.overheat_page())
            if p == "/api/ammo-library":
                if STORE.busy:
                    return self._send(503, {"error": "正在安装，稍等（打包中不能读归档）"})
                return self._send(200, STORE.ammo_library(), gzip_ok=True)
            if p == "/api/ammo-catalog":
                if STORE.busy:
                    return self._send(503, {"error": "正在安装，稍等（打包中不能读归档）"})
                return self._send(200, STORE.ammo_catalog(), gzip_ok=True)
            if p == "/api/flag/list":
                # 只读：全部可用国旗清单（86 面 = 10 主国家 + 76 面子国家 / 历史国旗）。
                # 名称来自 lang/menu_options.csv 的 country_<code> 行；供「设置 → 科技树背景旗」选择器用。
                if STORE.busy:
                    return self._send(503, {"error": "正在安装，稍等（打包中不能读归档）"})
                return self._send(200, STORE.flag_names(), gzip_ok=True)
            if p.startswith("/api/flag/"):
                # 只读：国旗图（科技树背景旗 / 对比器「选国家」卡片）。读游戏归档原图，绝不写任何数据。
                # <code> 可为 10 主国家（usa/germany/…）或归档里任意子国家 / 历史国旗（germany_empire/russia/…）。
                # ?kind=bg → 国卡上半部分主视觉（官方 new_rank_<c> 800×400 横幅，缺的依次退回
                #             first_battle_<c> / country_<c>_controls_help；仅对 10 主国家可用）
                if STORE.busy:
                    return self._send(503, {"error": "正在安装，稍等（打包中不能读归档）"})
                _code = p[len("/api/flag/"):].strip().lower()
                _qs = parse_qs(urlparse(self.path).query)
                _kind = (_qs.get("kind") or ["flag"])[0].strip().lower()
                if _kind == "bg":
                    _data, _mime, _used = STORE.country_bg_bytes(_code)
                else:
                    _data, _mime = STORE.flag_bytes(_code)
                if _data is None:
                    return self._send(404, {"error": str(_mime)})
                return self._send(200, _data, _mime)
            if p == "/api/ammo-detail":
                # 只读：单份武器 blk 的完整明细（「弹药 / 弹道对比器」用）。
                # 这里只 LOAD 归档 + 返回 JSON，绝不写 aces、不产生 change kind。
                if STORE.busy:
                    return self._send(503, {"error": "正在安装，稍等（打包中不能读归档）"})
                qs = parse_qs(urlparse(self.path).query)
                _blk = (qs.get("blk") or [""])[0].strip()
                if not _blk:
                    return self._send(400, {"error": "缺少 blk 参数"})
                return self._send(200, STORE.ammo_detail(_blk), gzip_ok=True)
            if p == "/api/slope-effect":
                # 只读：游戏 slope_effect.blk（对比器「转正」模型用）
                if not STORE.ready:
                    return self._send(503, {"error": "正在打开归档，请稍候", "detail": STORE.err})
                if STORE.busy:
                    return self._send(503, {"error": "正在安装，稍等（打包中不能读归档）"})
                return self._send(200, STORE.slope_effect(), gzip_ok=True)
            if p == "/api/rack-library":
                if STORE.busy:
                    return self._send(503, {"error": "正在安装，稍等（打包中不能读归档）"})
                return self._send(200, STORE.rack_library(), gzip_ok=True)
            if p.startswith("/api/tank/"):
                if STORE.busy:
                    return self._send(503, {"error": "正在安装，稍等（打包中不能读归档）"})
                return self._send(200, STORE.tank_page(p[len("/api/tank/"):]))
            if p.startswith("/api/export/"):
                if STORE.busy:
                    return self._send(503, {"error": "正在安装，稍等（打包中不能读归档）"})
                uid = p[len("/api/export/"):]
                try:
                    rep = STORE.export_page(uid)
                except Exception as e:
                    return self._send(422, {"error": "导出失败：" + str(e)})
                fname = f"{uid}.xlsx"
                return self._send(200, rep["xlsx"],
                                  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                  extra_headers={"Content-Disposition": f'attachment; filename="{fname}"'})
            if p.startswith("/api/unit/"):        # 兼容旧地址
                if STORE.busy:
                    return self._send(503, {"error": "正在安装，稍等"})
                return self._send(200, STORE.tank_page(p[len("/api/unit/"):]))
            if p.startswith("/api/ammo/"):
                if STORE.busy:
                    return self._send(503, {"error": "正在安装，稍等"})
                return self._send(200, STORE.ammo_page(p[len("/api/ammo/"):]))
            if p.startswith("/api/radar-simple/"):
                if STORE.busy:
                    return self._send(503, {"error": "正在安装，稍等"})
                unit = p[len("/api/radar-simple/"):]
                q = parse_qs(urlparse(self.path).query)
                params = {}
                for k in ("searchRange", "scanPeriod", "sector", "displayRange", "targets"):
                    if q.get(k):
                        params[k] = q[k][0]
                try:
                    return self._send(200, STORE._kind_radar_simple(
                        {"unit": unit, "params": params, "dryRun": True}))
                except Exception as e:
                    return self._send(422, {"error": str(e)})
            if p.startswith("/api/air-simple/"):
                if STORE.busy:
                    return self._send(503, {"error": "正在安装，稍等"})
                unit = p[len("/api/air-simple/"):]
                q = parse_qs(urlparse(self.path).query)
                params = {}
                for k in ("maneuver", "stability", "speed", "strength"):
                    if q.get(k):
                        params[k] = q[k][0]
                try:
                    return self._send(200, STORE._kind_air_simple(
                        {"unit": unit, "params": params, "dryRun": True}))
                except Exception as e:
                    return self._send(422, {"error": str(e)})
            if p.startswith("/api/air/"):
                if STORE.busy:
                    return self._send(503, {"error": "正在安装，稍等"})
                return self._send(200, STORE.air_page(p[len("/api/air/"):]))
            if p.startswith("/api/electronics/"):
                if STORE.busy:
                    return self._send(503, {"error": "正在安装，稍等"})
                return self._send(200, STORE.electronics_page(p[len("/api/electronics/"):]))
            if p.startswith("/api/devices/"):
                if STORE.busy:
                    return self._send(503, {"error": "正在安装，稍等"})
                return self._send(200, STORE.devices_page(p[len("/api/devices/"):]))
            if p.startswith("/api/avionics/"):
                if STORE.busy:
                    return self._send(503, {"error": "正在安装，稍等"})
                return self._send(200, STORE.avionics_page(p[len("/api/avionics/"):]))
            if p.startswith("/api/aps/"):
                if STORE.busy:
                    return self._send(503, {"error": "正在安装，稍等"})
                return self._send(200, STORE.aps_page(p[len("/api/aps/"):]))
            if p.startswith("/api/airhardpoints/"):
                if STORE.busy:
                    return self._send(503, {"error": "正在安装，稍等"})
                return self._send(200, STORE.air_hardpoint_page(p[len("/api/airhardpoints/"):]))
            if p.startswith("/api/mesh/"):
                # 按需解码这一台载具的 3D 网格（几何 LRU 4 份 + 响应字节缓存 16 份）
                #   /api/mesh/<unit>          伤害模型 + 车身底图
                #   /api/mesh/<unit>?xray=1   再加 X 光模型（内部模块 / 发动机）
                if STORE.busy:
                    return self._send(503, {"error": "正在安装，稍等（打包中不能读归档）"})
                unit = p[len("/api/mesh/"):]
                q = parse_qs(urlparse(self.path).query)
                use_xray = str((q.get("xray") or ["0"])[0]).lower() in ("1", "true", "yes", "on")
                key = unit + ("|xray" if use_xray else "")
                gz = MESH.cached_response(key)
                if gz is None:
                    page = STORE.tank_page(unit)
                    try:
                        _origin = STORE._mesh_origin(unit, page.get("kind") if isinstance(page, dict) else "")
                        out = MESH.mesh_for(unit, page, use_xray=use_xray, origin=_origin)
                    except Exception as e:
                        return self._send(422, {"error": "模型解码失败：" + str(e),
                                                "unit": unit,
                                                "model": page.get("model"),
                                                "trace": traceback.format_exc()[-1200:]})
                    try:
                        if str((page or {}).get("kind") or "") in ("air", "helicopter"):
                            out["structure"] = MESH.air_structure(unit, page)
                            MESH.append_structure(out, out["structure"])
                            MESH.air_visual_categories(out)
                    except Exception as e:
                        note(f"飞机骨架结构件失败 {unit}: {e!r}")
                    st = out["stats"]
                    lay = st.get("layers") or {}
                    note("3D 网格 %s%s：%d 顶点 / %d 三角形 / %d 子块 / 命中 %d / 层 %s / 残骸 %d(藏 %d)（%s）"
                         % (unit, " +X光" if use_xray else "", st["vertices"], st["triangles"],
                            len(out["submeshes"]), st["matched"],
                            "/".join("%s%d" % (k, lay.get(k, 0)) for k in ("outer", "hull", "inner", "other")),
                            st.get("destroyed", 0), st.get("hiddenByDefault", 0),
                            "缓存" if out["cached"] else "%d ms" % out["elapsedMs"]))
                    body = json.dumps(out, ensure_ascii=False, default=str).encode("utf-8")
                    gz = gzip.compress(body, 6)
                    MESH.cache_response(key, gz)
                return self._send_gz(gz)
            if p == "/api/meshinfo":
                return self._send(200, MESH.cache_info())
            if p == "/api/backups":
                # 总量要按「全部备份」算，不能被展示条数（40）截断
                rows_all = W.backups(limit=100000)
                total = sum(int(r.get("size") or 0) for r in rows_all)
                return self._send(200, {"items": rows_all[:40], "count": len(rows_all),
                                        "totalBytes": total,
                                        "keep": W.BACKUP_KEEP, "maxMb": W.BACKUP_MAX_MB,
                                        "dir": str(W.GAME / "work")})
            if p == "/api/errors":
                # 只读：最近若干行内部错误日志（「设置 → 查看错误日志」用）
                qs2 = parse_qs(urlparse(self.path).query)
                lim = (qs2.get("limit") or ["120"])[0]
                try:
                    lim = int(lim)
                except Exception:
                    lim = 120
                return self._send(200, {"ok": True, "file": ERRLOG.name,
                                        "exists": ERRLOG.is_file(),
                                        "lines": read_error_log_tail(lim)})
            if p == "/api/update/check":
                # 便捷更新：只读检查 GitHub 最新版本号，和本地 TOOL_VERSION 比（带 60s 内存缓存）
                if UP is None:
                    return self._send(200, {"ok": False, "current": W.TOOL_VERSION,
                                            "latest": None, "hasUpdate": False,
                                            "latestNewer": False, "source": None,
                                            "verified": False, "note": None,
                                            "error": "更新模块不可用：%s" % (_UPDATER_IMPORT_ERR or "未加载")})
                return self._send(200, UP.check_update_cached(W.TOOL_VERSION))
            return self._send(404, {"error": "not found"})
        except KeyError as e:
            return self._send(404, {"error": str(e)})
        except Exception as e:
            return self._internal_error(e)

    # ---------------- POST
    def do_POST(self):
        # ---- CSRF 防护：写接口只接受「同源页面」或「没有 Origin 的本地脚本/curl」
        # 跨域网页能用 text/plain 发"简单请求"绕过 CORS 预检，所以两道都要查：
        if not self._is_same_origin():
            return self._send(403, {"error": "跨域写入被拒绝（同源校验失败：Origin / Sec-Fetch-Site 不是本机页面）"})
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ctype != "application/json":
            return self._send(415, {"error": "Content-Type 必须是 application/json（拒绝 text/plain 等简单请求）"})
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except Exception:
            n = 0
        if n > 64 * 1024 * 1024:
            return self._send(413, {"error": "请求体过大"})
        raw = self.rfile.read(n).decode("utf-8", "replace") if n else "{}"
        try:
            payload = json.loads(raw or "{}")
        except Exception:
            return self._send(400, {"error": "bad json"})
        p = urlparse(self.path).path
        try:
            if p == "/api/fix_acl":
                """修复 aces/char/lang 权限；顺手尝试重开归档（P0-4 的「修权限 / 重开归档」入口）。"""
                acl = {}
                try:
                    acl = self._repair_aces_acl_now() if hasattr(self, "_repair_aces_acl_now") else {}
                except Exception as e:
                    acl = {"error": repr(e)}
                reloaded = None
                reopen_err = None
                if not STORE.ready:
                    try:
                        STORE._reopen_after_install()
                        reloaded = True
                    except Exception as e:
                        reloaded = False
                        reopen_err = repr(e)
                return self._send(200, {"ok": bool(STORE.ready), "acl": acl,
                                        "reloaded": reloaded, "reopenError": reopen_err,
                                        "ready": STORE.ready,
                                        "msg": ("已修复权限并重开归档" if STORE.ready
                                                else "权限已尝试修复，但归档仍打不开（见 reopenError）")})
            if p == "/api/launch_game":
                """一键启动游戏：已运行 → 切前台；未运行 → 检查 aces 可读性 → 启动 exe。
                四种情况分别返回 state: already_running / launched / acl_need_fix / no_exe。
                """
                pid, img = _game_running_pid()
                if pid:
                    front = _bring_window_to_front(pid)
                    return self._send(200, {"ok": True, "state": "already_running",
                                            "pid": pid, "image": img, "front": front,
                                            "msg": "游戏已经在运行（%s，pid %s），已尝试切到前台" % (img, pid)})
                if not _aces_readable():
                    fix = _try_fix_acl()
                    if not _aces_readable():
                        return self._send(200, {"ok": False, "state": "acl_need_fix",
                                                "error": "aces.vromfs.bin 当前用户读不了，游戏启动会报资源错误",
                                                "fix": fix,
                                                "hint": "请用管理员运行工具目录下的「修复aces权限.cmd」，再点启动游戏"})
                exe = _game_exe_path()
                if exe is None:
                    return self._send(200, {"ok": False, "state": "no_exe",
                                            "error": "游戏目录里找不到 WarThunderOffline.exe / aces.exe",
                                            "game": str(W.GAME)})
                try:
                    proc = subprocess.Popen([str(exe)], cwd=str(Path(W.GAME)),
                                            creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
                except OSError as e:
                    # 实测：WarThunderOffline.exe 的清单是 requireAdministrator，非管理员直接拉起会
                    # WinError 740（"请求的操作需要提升"）→ 改用 UAC 提权启动（玩家点「是」即可）。
                    if getattr(e, "winerror", None) == 740:
                        try:
                            ps = ("Start-Process -FilePath '%s' -WorkingDirectory '%s' -Verb RunAs"
                                  % (str(exe).replace("'", "''"), str(Path(W.GAME)).replace("'", "''")))
                            r2 = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                                                 "-Command", ps], capture_output=True, timeout=60,
                                                encoding="utf-8", errors="replace")
                            if r2.returncode == 0:
                                note("启动游戏（UAC 提权）：" + str(exe))
                                return self._send(200, {"ok": True, "state": "launched",
                                                        "elevated": True, "pid": None,
                                                        "exe": str(exe), "game": str(W.GAME),
                                                        "msg": "已请求管理员权限启动游戏（请在 UAC 弹窗点「是」）"})
                        except Exception:
                            pass
                        return self._send(200, {"ok": False, "state": "launch_failed",
                                                "error": "游戏需要管理员权限，提权启动也被取消/失败",
                                                "hint": "右键工具「以管理员身份运行」后，再点「启动游戏」",
                                                "exe": str(exe)})
                    return self._send(200, {"ok": False, "state": "launch_failed",
                                            "error": "启动失败：%s" % e, "exe": str(exe)})
                note("启动游戏：" + str(exe) + "（pid " + str(proc.pid) + "）")
                return self._send(200, {"ok": True, "state": "launched",
                                        "pid": proc.pid, "exe": str(exe), "game": str(W.GAME),
                                        "msg": "已启动游戏"})
            if p == "/api/shutdown":
                # 网页里的「停止」按钮：结束本工具进程（延迟退出，先让响应发出去）。
                # 只允许 POST（GET 在 do_GET 里返回 405）——GET 不该产生副作用。
                def _shutdown():
                    time.sleep(0.4)
                    os._exit(0)
                threading.Thread(target=_shutdown, daemon=True).start()
                return self._send(200, {"ok": True, "msg": "正在停止 WT 改模工具…"})
            if p == "/api/config":
                ok, msg = gameloc.set_game(payload.get("gamePath"))
                return self._send(200, {"ok": ok, "message": msg,
                                        "restartRequired": True if ok else False})
            if p == "/api/pending":
                # 待改动明细的「撤销」：只动内存（Package.edited），不写任何游戏文件。
                if not STORE.ready:
                    return self._send(503, {"ok": False, **self._not_ready_payload()})
                if STORE.busy:
                    return self._send(409, {"error": "任务进行中：" + STORE.busy})
                action = payload.get("action") or "revert"
                if action == "revert":
                    rid = str(payload.get("id") or "")
                    if not rid:
                        return self._send(400, {"error": "缺少 id"})
                    try:
                        return self._send(200, STORE.revert_pending(rid))
                    except KeyError as e:
                        return self._send(404, {"error": str(e)})
                return self._send(400, {"error": "unknown action"})
            if p == "/api/save":
                if not STORE.ready:
                    return self._send(503, {"ok": False, **self._not_ready_payload()})
                if not STORE.integrity_ok:
                    return self._send(403, {"error": "文件已损坏：" + STORE.integrity_msg})
                # 双保险（P0-1）：装机/回滚进行中不接受新改动——apply 会改内存树，
                # 而装机正在用它打包，边装边改会产出「容器与清单不一致」的坏档。
                if STORE.busy:
                    return self._send(409, {"error": "任务进行中：" + STORE.busy + "，请等它结束"})
                rep = STORE.apply(payload)
                try:
                    rep["touched"] = STORE.touched_groups(payload.get("changes") or [])
                except Exception:
                    rep["touched"] = []
                if payload.get("install") and rep["ok"]:
                    if any(pk.edited for pk in STORE.packages):
                        rep["install"] = STORE.install(payload.get("tag") or "webtool")
                    else:
                        # 只有直接改明文 JSON 的改动（如分房权重 BR）：已直接落盘，无需打包安装
                        mods = STORE.mods_pending_state()
                        if mods.get("pending"):
                            rep["install"] = {
                                "ok": True, "direct": True, "modsOnly": True, "mods": mods,
                                "note": ("Mod/ 目录（跨国/自定义副本）已写入，本次没有需要打包的容器改动；"
                                         "完全退出游戏再启动，游戏会自动 prepare_mods + 重建资源。")}
                        else:
                            rep["install"] = {"ok": True, "direct": True,
                                              "note": "权重等字段已直接写入 unit-catalog.json，无需打包安装"}
                rep["mods"] = STORE.mods_pending_state()
                return self._send(200, rep)
            if p == "/api/install":
                if not STORE.ready:
                    return self._send(503, {"ok": False, **self._not_ready_payload()})
                if not STORE.integrity_ok:
                    return self._send(403, {"error": "文件已损坏：" + STORE.integrity_msg})
                if STORE.busy:
                    return self._send(409, {"error": "已有任务在跑：" + STORE.busy})
                if not any(pk.edited for pk in STORE.packages):
                    mods = STORE.mods_pending_state()
                    if mods.get("pending"):
                        # 只有 Mod/ 目录改动：不经过 aces/char，游戏启动时自己重建；不能当错误。
                        return self._send(200, {"ok": True, "modsOnly": True, "mods": mods,
                                                "note": ("跨国/自定义副本已写进 Mod/ 目录，"
                                                         "无需安装；完全退出游戏再启动即可自动生效。")})
                    return self._send(400, {"error": "没有待写入的改动"})
                rep = STORE.install(payload.get("tag") or "webtool")
                rep["mods"] = STORE.mods_pending_state()
                return self._send(200, rep)
            if p == "/api/restore":
                if STORE.busy:
                    return self._send(409, {"error": "任务进行中"})
                try:
                    rep = W.restore(payload.get("dir") or "")
                except FileNotFoundError as e:
                    return self._send(404, {"error": "备份目录不存在：%s" % e})
                except ValueError as e:
                    # 备份校验不通过（版本不符 / 摘要不符 / 缺校验信息）——拒绝回滚，别写坏客户端
                    return self._send(422, {"error": str(e)})
                if rep.get("rolledBack"):
                    # 恢复过程/恢复后校验失败 → restore() 已自动回滚整单，客户端保持恢复前状态
                    note("恢复失败，已自动回滚整单：" + str(rep.get("error") or "")[:300]
                         + " ← " + (payload.get("dir") or ""))
                else:
                    note(("回滚成功 " if rep["ok"] else "回滚后完整性异常 ")
                         + (payload.get("dir") or "")
                         + (("（" + rep["note"] + "）") if rep.get("note") else ""))
                for pk in STORE.packages:
                    pk.close()
                    pk.edited.clear()
                    pk._trees.clear()
                STORE.ready = False
                STORE.boot()
                return self._send(200, rep)
            if p == "/api/backups/cleanup":
                # P1-3：清理旧备份（保留最近 N 份 + 总量上限），避免 work/_before-* 无限膨胀
                if STORE.busy:
                    return self._send(409, {"error": "任务进行中"})
                keep = payload.get("keep")
                max_mb = payload.get("maxMb")
                pr = W.prune_backups(keep=keep, max_mb=max_mb)
                note("清理旧备份：删除 %d 份，释放 %.1f MB，剩余 %d 份 / %.1f MB"
                     % (len(pr["removed"]), pr["freedBytes"] / 1048576.0,
                        pr["kept"], pr["totalBytes"] / 1048576.0))
                return self._send(200, {"ok": True, **pr})
            if p == "/api/reload":
                # 丢弃内存改动，重新打开归档（改了别的工具后刷新用）
                if STORE.busy:
                    return self._send(409, {"error": "任务进行中"})
                for pk in STORE.packages:
                    pk.close()
                    pk.edited.clear()
                    pk._trees.clear()
                STORE.ready = False
                STORE.boot()
                return self._send(200, {"ok": True})
            if p == "/api/cross-mod":
                action = payload.get("action")
                if action == "add":
                    rep = STORE._cross_mod_add(
                        payload.get("base") or "", payload.get("country") or "",
                        payload.get("gold"), payload.get("displayName") or "")
                    return self._send(200, rep)
                if action == "remove":
                    rep = STORE._cross_mod_remove(payload.get("id") or "")
                    return self._send(200, rep)
                if action == "duplicate":
                    # 复制载具：在本国高级载具栏复制 N 份
                    rep = STORE._cross_mod_duplicate(
                        payload.get("unit") or "", payload.get("count"),
                        payload.get("gold"))
                    return self._send(200, rep)
                if action == "hidden-batch":
                    # 隐藏载具（无 shopGroup）批量进高级栏；默认 dry-run
                    rep = STORE._cross_mod_add_hidden(
                        include_props=bool(payload.get("includeProps")),
                        write=bool(payload.get("write")),
                        gold=payload.get("gold"))
                    return self._send(200, rep)
                return self._send(400, {"error": "unknown action"})
            if p == "/api/modification-sync/unpollute":
                if not STORE.ready:
                    return self._send(503, {"ok": False, "error": "正在打开归档，请稍候"})
                _u = str(payload.get("unit") or "")
                try:
                    _off = int(payload.get("offset") or 0)
                    _lim = int(payload.get("limit") or 0)
                except Exception:
                    _off, _lim = 0, 0
                if _u:
                    return self._send(200, STORE.modification_unpollute([_u]))
                return self._send(200, STORE.modification_unpollute(None, _off, _lim))
            if p == "/api/modification-sync/repair-all":
                if not STORE.ready:
                    return self._send(503, {"ok": False, "error": "正在打开归档，请稍候"})
                try:
                    _off = int(payload.get("offset") or 0)
                    _lim = int(payload.get("limit") or 0)
                except Exception:
                    _off, _lim = 0, 0
                return self._send(200, STORE.modification_repair_all(_off, _lim))
            if p == "/api/modification-sync/catalog-repair":
                if not STORE.ready:
                    return self._send(503, {"ok": False, "error": "正在打开归档，请稍候"})
                return self._send(200, STORE.catalog_repair())
            if p == "/api/modification-sync/repair":
                if not STORE.ready:
                    return self._send(503, {"ok": False, "error": "正在打开归档，请稍候"})
                u = str(payload.get("unit") or "")
                if not u:
                    return self._send(400, {"ok": False, "error": "缺 unit"})
                return self._send(200, {"ok": True, **STORE._sync_tool_modifications([u])})
            if p == "/api/backend-catalogs/repair":
                if not STORE.ready:
                    return self._send(503, {"ok": False, **self._not_ready_payload()})
                if STORE.busy:
                    return self._send(409, {"error": "任务进行中：" + STORE.busy})
                try:
                    return self._send(200, STORE.backend_catalogs_repair())
                except Exception as e:
                    return self._send(500, {"ok": False, "error": str(e)})
            if p == "/api/noloadoutbr":
                # 便捷开关：解除「挂载超过权重」限制（写游戏 backend 补丁 + Mod/noloadoutbr + config）
                if STORE.busy:
                    return self._send(409, {"error": "已有任务在跑：" + STORE.busy})
                on = payload.get("on")
                if type(on) is not bool:
                    return self._send(400, {"error": "缺少 on: true/false"})
                rep = STORE.noloadoutbr_set(on)
                return self._send(200, rep)
            if p == "/api/aces-fix":
                # aces 权限：apply=注入重建脚本补丁 / restore=还原 / repair=立即修当前两份 aces
                if STORE.busy:
                    return self._send(409, {"error": "已有任务在跑：" + STORE.busy})
                rep = STORE.aces_fix_action(payload.get("action") or "repair")
                return self._send(200, rep)
            if p == "/api/update/apply":
                # 便捷更新：一键自更新（备份 → 替换 → 校验 → 失败回滚）。
                # dryRun=true 只下载+解压+出替换清单，不动本地文件（预览用）。
                if UP is None:
                    return self._send(200, {"ok": False,
                                            "error": "更新模块不可用：%s" % (_UPDATER_IMPORT_ERR or "未加载")})
                if STORE.busy:
                    return self._send(409, {"error": "任务进行中：" + STORE.busy + "，请等它结束"})
                dry_run = bool(payload.get("dryRun"))
                try:
                    rep = UP.apply_update(W.TOOL_VERSION, dry_run=dry_run)
                    if rep.get("ok") and not rep.get("dryRun"):
                        note("便捷更新：%s（备份 %s，替换 %d 个文件）"
                             % (rep.get("message") or "成功", rep.get("backupDir") or "?",
                                len(rep.get("replaced") or [])))
                    return self._send(200, rep)
                except Exception as e:
                    return self._internal_error(e)
            return self._send(404, {"error": "not found"})
        except KeyError as e:
            return self._send(404, {"error": str(e)})
        except Exception as e:
            return self._internal_error(e)


def already_running():
    """端口上已经有本工具的服务？有就直接退出，避免第二个实例抢端口
    （Windows 上 SO_REUSEADDR 允许重复绑定，抢了端口会出现"两个服务轮 answering"的怪象）。

    **必须解析 JSON 看 ready 的真值**：以前用 `b'"ready"' in body` 匹配的是键名，
    boot 死掉（ready:false）的僵尸进程也被当成「已在运行」→ 用户重启无门，只能手动杀进程（P0-4）。
    僵尸进程判定为「没在运行」→ 正常起第二个实例；不过端口已被占会 bind 失败，
    所以下面再兜一层：端口被占且对方不是本工具（ready 不为 true）时，提示用户手动处理并退出。
    """
    import urllib.request
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/status", timeout=2) as f:
            raw = f.read(262144)
    except Exception:
        return False
    try:
        st = json.loads(raw.decode("utf-8", "replace") or "{}")
    except Exception:
        return False
    return st.get("ready") is True


def main():
    if already_running():
        print(f"端口 {PORT} 上已有一个 WT 改模工具在跑，本进程退出（直接开浏览器即可）。")
        note(f"端口 {PORT} 已被占用：已有本工具实例在跑（ready=true），本进程退出")
        return
    note(f"服务启动 http://127.0.0.1:{PORT}  （工作根 {W.WT_HOME}）")
    def _boot_retry():
        # 启动期 boot 也带重试：游戏正在重建资源时会短暂锁 aces.vromfs.bin，
        # 单次 boot 失败就永久报「启动失败」会让徽标卡死；重试间隙清 err → 徽标显示「读取游戏数据…」。
        for attempt in (1, 2, 3):
            STORE.boot()
            if STORE.ready:
                return
            if attempt < 3:
                STORE.err = None
                time.sleep(1.0)
        if not STORE.ready:
            note("启动失败：重试 3 次后仍未就绪")
    threading.Thread(target=_boot_retry, daemon=True).start()
    def _refresh_proc():
        # 后台线程刷新进程状态：把 tasklist 子进程从 /api/status 的同步路径里挪出来，
        # 保证 /api/status 恒快（不会被游戏重建资源时的慢 tasklist 拖超时 → 徽标横跳）。
        while True:
            try:
                STORE._proc_cache = (time.time(), W.proc_running("aces.exe"))
                STORE._python_cache = (time.time(), W.python_running())
            except Exception:
                pass
            time.sleep(5.0)
    threading.Thread(target=_refresh_proc, daemon=True).start()
    try:
        class _QuietServer(ThreadingHTTPServer):
            def handle_error(self, request, client_address):
                exc = sys.exc_info()[1] if sys else None
                if isinstance(exc, (ConnectionResetError, ConnectionAbortedError, BrokenPipeError)):
                    return   # 浏览器掐断连接是正常现象，静默，不刷 traceback
                super().handle_error(request, client_address)
        srv = _QuietServer(("127.0.0.1", PORT), Handler)
    except OSError as e:
        # 端口被占但 /api/status 不是 ready（多半是 boot 挂掉的僵尸进程，见 P0-4）：
        # 以前这里直接抛 traceback 退出，玩家看到闪退、又不知道谁占着端口。
        print(f"启动失败：端口 {PORT} 已被占用（{e}）。\n"
              f"可能是上一个工具进程没退干净（隐藏窗口）。请先运行「停止.bat」，"
              f"或到任务管理器结束占用该端口的 python.exe，再重新启动。")
        note(f"启动失败：端口 {PORT} 被占用 {e}")
        return
    srv.daemon_threads = True
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
