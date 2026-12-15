# -*- coding: utf-8 -*-
"""WTModTool 字段声明式 schema（阶段 B5a：**只声明、不接线**）。

一句话
------
把"字段逻辑散落在 89 个 `_kind_*` 里"收敛成一张可查询的字段表：一处声明，
将来给 kind 写入、统一校验 / clamp、前端渲染、自测覆盖率共用。

硬约束（改动本文件前必读）
------------------------
1. **只依赖标准库，且 import 无副作用**：绝对不许 `import server` / `import wtlib` /
   `import app.core`。原因：那些模块在 import 期就会解析游戏目录 / 装 vromfs 包，
   一 import 就把"没装游戏也要能加载字段表"这条路堵死了（工具要能在裸环境里自检）。
2. **纯数据 + 纯函数**：本模块不在 import 期做 IO、不读文件、不建缓存目录。
3. **本期只声明不接线**：schema 不改变任何现有写入路径。接线（把 kind 改成查表写）
   是后续批次的事，必须单开任务并经 lead 批准。

path 写法（与现有代码里的真实写入路径一致）
-----------------------------------------
* 分段用 `/`；`{...}` 内的 `/` 不参与分段（炮文件路径里带斜杠）。
* **选择器段**：`段名{key}`（可多 key：`段名{key1,key2}`）——等价于代码里的
  `"commonWeapons/Weapon{blk=%s}/bullets" % gunblk`，值运行时定。语义与
  `Store._path_segments` / `_EFFECT_SECTION_SEL` 完全一致，实测 key 只有
  `blk` / `trigger` / `index` 三种。
* **位置占位段**：`{占位名}`（如 `DamageParts/{group}/{name}/hp` 的 group/name、
  `{stow}`/`{slot}`/`{mod}`/`{preset}`/`{engine}`/`{skill}`）——运行时按名字传值。
* **列表下标段**：`bullet[{index}]`（炮文件的 `bullet` 是列表）。
* 叶子只允许是普通段名，不得带 `{` / `[`。
* `render(path, **sel)` 可以把模板渲染成代码里真正写的那条字符串，便于核对：
  `render("commonWeapons/Weapon{blk}/bullets", blk="x.blk")`
  → `"commonWeapons/Weapon{blk=x.blk}/bullets"`。

字段属性
--------
id / path / cn / type / unit / range / clamp / effects / page / link /
read_effective / container / op / op_notes / doc

### type 语义（7 种，2026-12 增补 vec2 / blk）

| type | 含义 | range/clamp |
|---|---|---|
| `float` | 单个浮点 | 允许，按值校验 |
| `int` | 单个整数 | 允许，按值校验 |
| `bool` | 布尔 | 不允许 |
| `str` | 字符串（blk 引用、材质类名、枚举取值） | 不允许 |
| `enum` | 有限取值（取值表由消费方给，schema 只标类型） | 不允许 |
| `vec2` | **二元浮点**（Float2/ip2，如 `limits.pitch=[min,max]`、热成像 `resolution`） | 允许；`range` 表示**每个分量**的合法区间，`clamp` 逐分量执行；值形态为 `[x, y]` |
| `blk` | **整棵子树 / 叶子列表**（如 `limits`、`limitsTable`、`sensors`）——schema **只做"可写"声明，不做逐叶约束** | **不允许** range/clamp（越界/形状交给具体写入函数，如 `W.set_weapon_pitch` 自己保证 Float2/Float4 形状） |

> `blk` 的存在理由：`_kind_weapon_pitch` **已经在用 `write_with_effects` 写** `limits` / `limitsTable`，
> 装不进 schema 就是 schema 在说谎。这里只声明"这个路径整体可写、会走 effects 同步"，
> 不假装知道子树内部的每个叶子。

### op 语义（3 种，默认 set）

| op | 含义 | 适用 |
|---|---|---|
| `set` | 改值（默认） | 绝大多数字段 |
| `del` | **删字段**（值无所谓；删掉 = 恢复"原厂没有这一项"的语义） | `reqModification`（删掉 = 无条件可用）|
| `toggle` | **增删整块**（块在 / 不在 = 开 / 关） | 引擎烟空块、APS 整块、nightVision 整段 |

`op != "set"` 的声明**必须**填 `op_notes` 说明"为什么不是改值"，否则 selftest FAIL。
"整段 / 整块"这类没有标量叶子的改动，用下面的 `BLOCKS`（`BLOCK(id, path, cn, op, page, doc)`）
单独声明，与 `FIELDS` **分开索引**（`block(id)` / `blocks_by_page` / `blocks_by_kind`）。

### effects=True 判定规则（★ 后来人照这个判，别再逐条拍脑袋）

满足**任一**条件就是 `effects=True`：

(a) **有 kind 写它，且走 `write_with_effects()`** —— 例如 `_kind_turret` / `_kind_vehicle_bullets` /
    `_kind_weapon_reload` / `_kind_weapon_mag` / `_kind_stowage_ammo` / `_kind_weapon_pitch`；
(b) **已启用改装件的 effects 里确实出现过该叶子 / 该段** —— 例如
    `modifications/tank_smoke_screen_system_mod/effects/commonWeapons/Weapon[*]`（66/129 台坦克有）、
    `modifications/night_vision_system/effects/nightVision/*`、
    `modifications/modern_tank_laser_rangefinder/effects/sensors/*`；
(c) **读写链路经过 `effective()` / `overrides_of()`** —— 例如
    `_weapon_effect_values()` / `_weapon_effect_overrides()`（读侧把这些字段按"生效值"显示）。

三条**都不满足**才允许 `effects=False`。每条 `effects=True` 的依据记在 `EFFECTS_EVIDENCE` 里；
`selftest_schema.py` 第 5 步用"独立抄写的人工判定表 + 两条代码规则"双重校验。
禁止为了省事随手标 True / False。

其他属性（沿用第一批）：

* `read_effective=True`：读侧已有"生效值"通道（`turret.effective` /
  `ammo.effectiveBullets` / `shotFreqOverrides` / `overrides_of`），UI 显示的是
  套用 effects 之后的值。
* `container`：字段落在哪个容器/文件里（默认 `unit` = 载具 blk）。
  没有它，`Engine0/Main/Power`（在 fm blk 里）会和载具 blk 的同名路径混为一谈。
* `link`：真正负责写这个字段的 kind 名（`_kind_<link>`）；一个字段可被多个
  kind 写，这里记"主入口"，其余写在 `doc` 里。

与"重构前"的差异
---------------
零差异。本文件是新增的纯声明，`server.py` / `app/kinds/**` 一行没动。
"""

from __future__ import annotations

__all__ = [
    "CONTAINERS", "PAGES", "TYPES", "SELECTOR_KEYS", "PLACEHOLDERS", "OPS",
    "FIELD", "FIELDS", "BY_ID", "EFFECTS_EVIDENCE",
    "BLOCK", "BLOCKS", "BY_BLOCK_ID",
    "all_fields", "by_id", "by_page", "by_kind", "for_kind", "by_container",
    "for_path_prefix", "split_path", "path_segments", "render", "template_of",
    "validate", "to_api", "summary",
    "block", "blocks_by_page", "blocks_by_kind", "blocks_by_container",
]

# ---------------------------------------------------------------- 枚举与合法集合

# 字段落在哪个容器（文件）里；unit = 载具 blk（gamedata/units/tankmodels|flightmodels）
CONTAINERS = (
    "unit",        # 载具 blk 顶层（gamedata/units/tankmodels/<u>.blk 或 gamedata/flightmodels/<u>.blk）
    "weapon",      # 炮/武器 blk（gamedata/weapons/**，全局共享，改一发弹=所有用这门炮的车一起变）
    "fm",          # 气动模型 blk（gamedata/flightmodels/fm/<u>.blk）
    "sensor",      # 雷达/传感器 blk（gamedata/sensors/<雷达>.blk，全局共享）
    "wpcost",      # char.vromfs.bin → config/wpcost.blk（改装/经济/挂载预设）
    "shop",        # char.vromfs.bin → config/shop.blk（科技树）
    "explosion",   # gamedata/damage_model/explosive.blk（装药能量表，全局）
    "overheat",    # gamedata/flightmodels/dm/overheat.blk（炮管过热表，全局）
    "projectile",  # gamedata/damage_model/projectile_types/<x>.blk
    "armorclass",  # gamedata/flightmodels/dm/armorclasses.blk（材质库，全局）
    "profile",     # 存档 profile.sqlite3 的 profile JSON（乘员经验/资质）
    "catalog",     # data/unit-catalog.json（分房权重等，明文 JSON）
    "lang",        # lang.vromfs.bin 的本地化 csv
)

# 页面分组：与前端页签对齐（ARCH-CONTRACT §8 的 pages 命名）
PAGES = (
    "armor",       # 装甲
    "weapon",      # 火力（射速/装填/炮塔转速/射界）
    "ammo",        # 弹药（携弹/弹仓/弹链/挂载预设/projectile 参数）
    "power",       # 动力（发动机 + 传动）
    "air",         # 气动 / 机体（fm + 机体结构 + 挂载上限）
    "radar",       # 雷达（sensor blk / 载具 sensors 引用）
    "optics",      # 观瞄（炮镜倍率 / 夜视热成像）
    "smoke",       # 烟雾（抛射烟雾弹 / 炮射烟雾弹 / 引擎烟）
    "devices",     # 设备块（APS/稳定器/激光测距/供电）
    "crew",        # 乘员
    "economy",     # 经济（价格 / 研发 / 分房权重）
    "tech",        # 科技树
    "crossnation", # 跨国
    "files",       # 文件 / 安装
)

# 允许的字段类型。vec2 = 二元浮点（Float2/ip2）；blk = 整棵子树/叶子列表（只声明可写，不逐叶约束）
TYPES = ("float", "int", "bool", "str", "enum", "vec2", "blk")

# 操作种类：set=改值（默认）/ del=删字段 / toggle=增删整块
OPS = ("set", "del", "toggle")

# 不允许带 range / clamp 的类型（无标量值可校验）
NO_RANGE_TYPES = ("bool", "str", "enum", "blk")

# 选择器 key：与 Store._EFFECT_SECTION_SEL = {"Weapon": ("blk","trigger"), "sensor": ("blk",)} 对齐
SELECTOR_KEYS = ("blk", "trigger", "index")

# 位置占位名白名单（{x} 这种纯占位段）
PLACEHOLDERS = (
    "group", "name", "part",        # DamageParts/<group>/<part>
    "stow",                         # ammoStowages/<stow>/...
    "slot",                         # ammoStowages 的弹位；nightVision/<slot>（gunnerThermal 等）
    "mod", "preset", "unit",        # wpcost/<unit>/modifications|weapons/<x>
    "engine", "belt", "index",      # fm 的 EngineN / 炮文件的弹链 / bullet 下标
    "skill",                        # crewSkills/<key>
    "nationality",                  # crewQualifications/<国>/<车>
    "pattern",                      # 雷达 ScanPatterns/<模式>
)


# ---------------------------------------------------------------- FIELD

class FIELD:
    """一个可写字段的声明（不可变；FIELDS 是模块级常量）。

    刻意不用 dataclass：本模块要求"能被 importlib 按文件路径直接加载"（自检/工具会这么干），
    而 dataclass 在模块没登记进 sys.modules 时会炸（AttributeError: 'NoneType'）。
    这里用最朴素的类 + __slots__，任何加载方式都稳。
    """

    __slots__ = ("id", "path", "cn", "type", "unit", "range", "clamp", "effects",
                 "page", "link", "read_effective", "container", "op", "op_notes", "doc")

    def __init__(self, id, path, cn, type="float", unit="", range=None, clamp=False,
                 effects=False, page="", link="", read_effective=False,
                 container="unit", op="set", op_notes="", doc=""):
        object.__setattr__(self, "id", id)
        object.__setattr__(self, "path", path)
        object.__setattr__(self, "cn", cn)
        object.__setattr__(self, "type", type)
        object.__setattr__(self, "unit", unit)
        object.__setattr__(self, "range", tuple(range) if range else None)
        object.__setattr__(self, "clamp", bool(clamp))
        object.__setattr__(self, "effects", bool(effects))
        object.__setattr__(self, "page", page)
        object.__setattr__(self, "link", link)
        object.__setattr__(self, "read_effective", bool(read_effective))
        object.__setattr__(self, "container", container)
        object.__setattr__(self, "op", op)
        object.__setattr__(self, "op_notes", op_notes)
        object.__setattr__(self, "doc", doc)

    # 不可变：任何赋值都报错（防止运行期偷偷改表）
    def __setattr__(self, k, v):
        raise AttributeError("FIELD 是只读声明，不能修改（改 schema.py 里的 FIELDS）")

    def __delattr__(self, k):
        raise AttributeError("FIELD 是只读声明，不能删除")

    def __repr__(self):
        return "<FIELD %s %s %s>" % (self.id, self.type, self.op)

    def __eq__(self, other):
        return isinstance(other, FIELD) and other.id == self.id

    def __hash__(self):
        return hash(self.id)

    def to_dict(self) -> dict:
        """给 /api/schema 用的纯数据视图（tuple → list，保证 JSON 可序列化）。"""
        return {
            "id": self.id,
            "path": self.path,
            "cn": self.cn,
            "type": self.type,
            "unit": self.unit,
            "range": list(self.range) if self.range else None,
            "clamp": self.clamp,
            "effects": self.effects,
            "page": self.page,
            "link": self.link,
            "readEffective": self.read_effective,
            "container": self.container,
            "op": self.op,
            "opNotes": self.op_notes,
            "doc": self.doc,
        }


class BLOCK:
    """一段/一块"整段增删"的声明（与 FIELD 分开索引；同样只是声明，不接线）。

    用于"没有标量叶子"的改动：整段 sensors 的删除、`modifications/<mod>` 空块开关、
    `ActiveProtectionSystem` 整块注入/删除、`nightVision` 整段增删……
    这些用 FIELD 表达会变成"路径写着写着就指到一棵树"，所以单列一张表。

    属性：id / path / cn / op / page / doc / container / link / effects
    （`container` 默认 unit；`effects` 表示该段会被改装件 effects 整段覆盖）

    仅供 apply_block 消费、**不进 /api/schema 输出**的两个实现提示：
      * `values`：`{占位段}` 的默认取值（例如 APS 的三个 DamageParts 部件组名）；
      * `entry_key`：路径末段是"重名键条目"时的条目标识字段（例如 weapon_presets 的
        `preset` 是 list，每条用 `name` 区分）。空字符串 = 普通"键 → 值"语义。
        to_dict() 不含这两个字段，保证契约视图与接线前逐字节一致。
    """

    __slots__ = ("id", "path", "cn", "op", "page", "doc", "container", "link", "effects",
                 "values", "entry_key")

    def __init__(self, id, path, cn, op="del", page="", doc="",
                 container="unit", link="", effects=False, values=(), entry_key=""):
        object.__setattr__(self, "id", id)
        object.__setattr__(self, "path", path)
        object.__setattr__(self, "cn", cn)
        object.__setattr__(self, "op", op)
        object.__setattr__(self, "page", page)
        object.__setattr__(self, "doc", doc)
        object.__setattr__(self, "container", container)
        object.__setattr__(self, "link", link)
        object.__setattr__(self, "effects", bool(effects))
        object.__setattr__(self, "values", tuple(values or ()))
        object.__setattr__(self, "entry_key", str(entry_key or ""))

    def __setattr__(self, k, v):
        raise AttributeError("BLOCK 是只读声明，不能修改（改 schema.py 里的 BLOCKS）")

    def __repr__(self):
        return "<BLOCK %s %s %s>" % (self.id, self.op, self.path)

    def __eq__(self, other):
        return isinstance(other, BLOCK) and other.id == self.id

    def __hash__(self):
        return hash(self.id)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "path": self.path,
            "cn": self.cn,
            "op": self.op,
            "page": self.page,
            "doc": self.doc,
            "container": self.container,
            "link": self.link,
            "effects": self.effects,
        }


def _f(*args, **kw) -> FIELD:
    return FIELD(*args, **kw)


# ---------------------------------------------------------------- 字段表（本期 ~57 个高频字段）

FIELDS = [
    # ============================================================ 装甲（armor）
    # 真实写入点：server._kind_armor（逐部件）/ _kind_armor_group（按分组）/ _kind_air_part（飞机）
    # 定位：W.damage_part_node(dmg, group, name) 逐级下钻；group 可多级（如 submodule/ex_armor_01_dm）。
    _f("damage_part_armor_thickness", "DamageParts/{group}/{name}/armorThickness",
       "装甲厚度", "float", "mm", (0, 2000), True, False, "armor", "armor",
       doc="DamageParts 不参与改装件 effects 覆写（effects 只复制 commonWeapons/sensors/nightVision 等段）；"
           "集团内外多层装甲同一路径。飞机部件页 air_part 也写此字段。"),
    _f("damage_part_armor_quality", "DamageParts/{group}/{name}/armorQuality",
       "装甲质量系数", "float", "×", (0, 10), True, False, "armor", "armor",
       doc="与 armorThickness 一起决定等效厚度；同一路径也被 _kind_air_part 用于飞机结构件。"),
    _f("damage_part_hp", "DamageParts/{group}/{name}/hp",
       "部件结构耐久", "float", "hp", (0, 1e9), True, False, "armor", "armor",
       doc="坦克装甲页与飞机内部结构件页共用同一路径（_kind_armor / _kind_air_part）。"),
    _f("damage_part_effective_thickness_max", "DamageParts/{group}/{name}/armorEffectiveThicknessMax",
       "等效厚度上限", "float", "mm", (0, 5000), True, False, "armor", "armor"),
    _f("damage_part_kinetic_equiv", "DamageParts/{group}/{name}/kineticProtectionEquivalent",
       "动能防护等效", "float", "mm", (0, 5000), True, False, "armor", "era_batch",
       doc="ERA/复合装甲的动能等效，_kind_era_batch 只写这一族（armorThickness 与实际防护来源不同）。"),
    _f("damage_part_cumulative_equiv", "DamageParts/{group}/{name}/cumulativeProtectionEquivalent",
       "化学能防护等效", "float", "mm", (0, 5000), True, False, "armor", "era_batch"),
    _f("damage_part_armor_class", "DamageParts/{group}/{name}/armorClass",
       "装甲材质类", "str", "", None, False, False, "armor", "armor",
       doc="材质类名，指向 armorclasses.blk 的定义（改这里只换材质，不改厚度）。"),
    _f("damage_part_generic_damage_mult", "DamageParts/{group}/{name}/genericDamageMult",
       "通用伤害倍率", "float", "×", (0, 100), True, False, "air", "air_part",
       doc="飞机内部结构件专用（翼梁/钢索/发动机/油箱），见 W.AIR_PART_FIELDS。"),

    # ============================================================ 火力（weapon）
    # 真实写入点：_kind_weapon_reload / _kind_turret / _kind_weapon_pitch（前两者走 write_with_effects）
    _f("weapon_shot_freq", "commonWeapons/Weapon{blk}/shotFreq",
       "射速（发/秒）", "float", "发/秒", (0.01, 100), True, True, "weapon", "weapon_reload",
       True, "unit",
       doc="★ 游戏读的是载具 blk 这个值（不是炮文件，炮文件量纲不同）。"
           "_kind_weapon_reload 走 write_with_effects 同步 effects；66/129 台坦克的 smoke effects 里也有它。"),
    _f("weapon_reload_time", "commonWeapons/Weapon{blk}/reloadTime",
       "装填时间（秒）", "float", "s", (0.01, 300), True, True, "weapon", "weapon_reload",
       False, "unit",
       doc="_kind_weapon_reload 对 shotFreq|reloadTime 都走 write_with_effects（同一循环），"
           "effects 同步逻辑相同；读侧暂未提供 reloadTime 的生效值。"),
    _f("weapon_speed_yaw", "commonWeapons/Weapon{blk}/speedYaw",
       "炮塔水平转速", "float", "°/s", (0.1, 720), True, True, "weapon", "turret",
       True, "unit",
       doc="_kind_turret 走 write_with_effects；读侧 turret.effective.speedYaw + overrides（虎王实车可验）。"),
    _f("weapon_speed_pitch", "commonWeapons/Weapon{blk}/speedPitch",
       "火炮俯仰速度", "float", "°/s", (0.1, 720), True, True, "weapon", "turret",
       True, "unit",
       doc="同上（turret.effective.speedPitch）。"),
    _f("weapon_fire_cone_angle", "commonWeapons/Weapon{blk}/fireConeAngle",
       "散布锥角", "float", "°", (0, 180), True, True, "weapon", "",
       True, "unit",
       doc="本期没有 kind 写它，但读侧 _weapon_effect_values() 用 effective() 取它 → "
           "smoke effects 里确有该叶子，将来要写必须走 write_with_effects。"),
    _f("weapon_accuracy_gnd", "commonWeapons/Weapon{blk}/accuracyGnd",
       "对地精度", "float", "", (0, 1000), True, True, "weapon", "",
       True, "unit",
       doc="同 fireConeAngle：读侧走 effective()（_weapon_effect_values / _weapon_effect_overrides）。"),
    _f("weapon_accuracy_air", "commonWeapons/Weapon{blk}/accuracyAir",
       "对空精度", "float", "", (0, 1000), True, True, "weapon", "",
       True, "unit",
       doc="同 accuracyGnd：读侧 _weapon_effect_values() 用 effective() 取；写侧目前无 kind"
           "（本期只声明，接线时必须走 write_with_effects）。"),
    _f("weapon_err_targetting", "commonWeapons/Weapon{blk}/errTargetting",
       "瞄准误差", "float", "", (0, 1000), True, True, "weapon", "",
       True, "unit",
       doc="同 accuracyAir：读侧 effective()/overrides_of() 已按 effects 覆写口径处理。"),
    _f("weapon_limits", "commonWeapons/Weapon{blk}/limits",
       "火炮射界（limits 子树）", "blk", "", None, False, True, "weapon", "weapon_pitch",
       False, "unit",
       doc="★ type=blk：limit 子树 = {pitch: Float2(min,max), yaw: Float2(min,max)}。"
           "_kind_weapon_pitch 用 W.set_weapon_pitch 写、再用 write_with_effects 同步 effects"
           "（smoke 等改装件把 limits 整段复制过）。形状必须是 [Float2] 列表，"
           "写成列表套列表会被序列化丢掉（历史 bug，见 wtlib.set_weapon_pitch 注释）。"
           "schema 不做逐叶约束。"),
    _f("weapon_limits_table", "commonWeapons/Weapon{blk}/limitsTable",
       "随炮塔 yaw 分段的射界表", "blk", "", None, False, True, "weapon", "weapon_pitch",
       False, "unit",
       doc="★ type=blk：limitsTable 子树 = {lim1: Float4(yawMin,yawMax,pitchMin,pitchMax), lim2: …}。"
           "游戏实际按它限制俯仰，只改 limits.pitch 不生效；同样走 write_with_effects 同步。"),

    # ============================================================ 弹药（ammo）
    _f("weapon_bullets", "commonWeapons/Weapon{blk}/bullets",
       "总携弹量（备弹上限）", "int", "发", (1, 100000), True, True, "ammo", "vehicle_bullets",
       True, "unit",
       doc="★ 属性卡「备弹量」。_kind_vehicle_bullets / _kind_turret / _kind_stowage_ammo / "
           "_kind_weapon_mag 四处都走 write_with_effects（虎王 smoke effects=70 会盖回）。"
           "fix297：改 bullets 时 vehicle_bullets 会自动把 ammoStowages 各格 count 重分配到合计=bullets"
           "（实际可用=min(bullets, 弹药架容量)）；wpcost maxCount 是补给口径，三套语义别混。"),
    _f("stowage_slot_count", "ammoStowages/{stow}/{group}/{slot}/count",
       "首发弹架/弹匣每格数量", "int", "发", (0, 200000), True, False, "ammo", "stowage_ammo",
       doc="_kind_stowage_ammo 按新总数重新分配各格（fix297：多 block 合并分配；effects 覆写同步）。"
           "group = shells|charges；弹药架各格 count = 容量（改总弹量时 vehicle_bullets 自动同步）。"),
    _f("wpcost_ammo_count", "{unit}/modifications/{mod}/ammoCount",
       "弹药补给口径（ammoCount）", "int", "发", (0, 100000), True, False, "ammo", "ammo_count",
       False, "wpcost",
       doc="_kind_ammo_count 写 wpcost/<unit>/modifications/<modKey>/ammoCount；"
           "modKey 要用 config/modifications.blk 的 effects/additiveBulletMod 反查（弹链 id ≠ 改装键名）。"),
    _f("wpcost_max_count", "{unit}/modifications/{mod}/maxCount",
       "弹药携带上限（maxCount）", "int", "发", (0, 100000), True, False, "ammo", "ammo_count",
       False, "wpcost",
       doc="补给口径上限。写在免费整机预设行上会让对局判「弹药 0 发」禁止出击（知识库 §2）。"),
    _f("weapon_file_bullets_cartridge", "bulletsCartridge",
       "代发/弹夹容量（炮文件）", "int", "发", (0, 100000), True, False, "ammo", "weapon_mag",
       False, "weapon",
       doc="_kind_weapon_mag 写炮文件**根级**（含孪生武器文件镜像）。坦克炮 blk 普遍没有这个字段，"
           "坦克弹位数由 DamageParts/弹仓决定。"),
    _f("weapon_file_is_bullet_belt", "isBulletBelt",
       "按弹链连续供弹", "bool", "", None, False, False, "ammo", "weapon_mag",
       False, "weapon",
       doc="true = 按弹链连发（88mm 也能改成机炮式供弹）。"),
    _f("ammo_explosive_mass", "{belt}/bullet[{index}]/explosiveMass",
       "装药质量", "float", "kg", (0, 500), True, False, "ammo", "bullet",
       False, "weapon",
       doc="W.set_bullet 的 fields.explosiveMass；{belt} 为弹链 id（顶层默认弹链是 bullet 列表，"
           "具名弹链是 <belt>/bullet 列表）。"),
    _f("ammo_bullet_speed", "{belt}/bullet[{index}]/speed",
       "初速", "float", "m/s", (0, 5000), True, False, "ammo", "bullet", False, "weapon",
       doc="炮文件全局共享：改一发弹会影响所有用这门炮的载具（工具已有孪生文件镜像逻辑）。"),
    _f("ammo_bullet_mass", "{belt}/bullet[{index}]/mass",
       "弹丸质量", "float", "kg", (0, 2000), True, False, "ammo", "bullet", False, "weapon"),
    _f("wpcost_preset_req_modification", "{unit}/weapons/{preset}/reqModification",
       "挂载预设的研发前置", "str", "", None, False, False, "ammo", "payload",
       False, "wpcost", "del",
       op_notes="op=del：语义是**删掉这个字段**（删掉 = 该挂载无条件可用），不是把值改成空串；"
                "_kind_payload 直接 set_str 改值，_kind_ammo_unlock / preset_group_* 走删除。",
       doc="删掉后游戏不再要求研发改装件（知识库 §26A「要不要研发才能用」）。"),
    _f("ammo_mod_req_modification", "{unit}/modifications/{mod}/reqModification",
       "弹药改装件的研发前置", "str", "", None, False, False, "ammo", "ammo_unlock",
       False, "wpcost", "del",
       op_notes="op=del：_kind_ammo_unlock(on) 深拷贝母车条目后**删掉** reqModification 并清经济、tier=0，"
                "让这个弹种免费无条件可用；off 时只删本工具加过的（靠 work/_ammo_unlocks.json 记账）。",
       doc="原厂弹种不提供移除；别把别人的弹种改坏。"),

    # ============================================================ 动力（power）
    _f("engine_horse_powers", "VehiclePhys/engine/horsePowers",
       "发动机马力", "float", "hp", (1, 100000), True, False, "power", "engine",
       doc="坦克专用（_kind_engine / _kind_bulk_power 批量）。飞机的动力在 fm blk，"
           "改这里对飞机无效（代码里有明确报错文案）。"),
    _f("engine_max_rpm", "VehiclePhys/engine/maxRPM",
       "发动机最大转速", "float", "rpm", (100, 20000), True, False, "power", "engine",
       doc="传动极速反算的输入之一（_trans_theory）。"),
    _f("trans_max_fwd_speed", "maxFwdSpeed",
       "物理极速上限", "float", "km/h", (1, 300), True, False, "power", "transmission",
       doc="引擎每帧封顶的**物理上限**，不是真实极速来源：调高不会让车跑更快，"
           "真正提速要改 driveGearRadius/gearRatios（见 _kind_transmission docstring）。"),
    _f("trans_max_ang_speed", "maxAngSpeed",
       "车体转向角速度上限", "float", "°/s", (0, 720), True, False, "power", "transmission"),
    _f("mech_drive_gear_radius", "VehiclePhys/mechanics/driveGearRadius",
       "驱动轮半径", "float", "m", (0.01, 10), True, False, "power", "transmission",
       doc="理论极速 v = maxRPM×(2π/60)×r×3.6 ÷ (档位比×main×side)；r 越大越跑得快。"),
    _f("mech_main_gear_ratio", "VehiclePhys/mechanics/mainGearRatio",
       "主减速比", "float", "", (0.01, 100), True, False, "power", "transmission"),
    _f("mech_side_gear_ratio", "VehiclePhys/mechanics/sideGearRatio",
       "侧减速比", "float", "", (0.01, 100), True, False, "power", "transmission"),

    # ============================================================ 气动 / 机体（air，fm blk）
    _f("air_engine_power", "{engine}/Main/Power",
       "航空发动机功率", "float", "hp", (1, 20000), True, False, "air", "air_engine",
       doc="container=fm：写在 gamedata/flightmodels/fm/<unit>.blk。{engine} = EngineN（直连式）"
           "或 EngineTypeN（类型式，按 srcName 解析）。只改 Main/Power 游戏里几乎没变化，"
           "真正决定最大功率的是 Compressor 的功率-高度曲线。"),
    _f("air_engine_rpm_max_allowed", "{engine}/Main/RPMMaxAllowed",
       "允许转速上限", "float", "rpm", (100, 30000), True, False, "air", "air_engine",
       doc="_kind_air_autotune 会把上限拉到 min(RPMMax×1.2, 4500)。"),
    _f("air_engine_thrust_max0", "{engine}/Main/ThrustMax/ThrustMax0",
       "静态推力", "float", "N", (0, 500000), True, False, "air", "air_engine",
       doc="喷气机真推力网格在 EngineN/Main/ThrustMax（按高度×速度的网格），"
           "类型式另有 Nozzle0/ThrustMax。"),
    _f("air_compressor_power0", "{engine}/Compressor/Power0",
       "功率曲线（Power0）", "float", "hp", (0, 20000), True, False, "air", "air_engine",
       doc="Compressor 是 Main 的兄弟节点；Power0/PowerConstRPM0/PowerAtCeiling0 是功率-高度曲线。"),
    _f("air_mass_takeoff", "Mass/Takeoff",
       "起飞重量", "float", "kg", (0, 200000), True, False, "air", "air_tw",
       doc="推重比联动（_kind_air_tw mode=mass）会按比例缩放 EmptyMass/Takeoff/MaxFuelMass0。"),
    _f("air_max_fuel_mass0", "Mass/MaxFuelMass0",
       "满油总量", "float", "kg", (0, 200000), True, False, "air", "air_fuel",
       doc="_kind_air_fuel 写 MaxFuelMass0 + Mass/Parts/tankN_capacity（出击油量按比例换算）。"),
    _f("air_loadout_max_mass", "WeaponSlots/maxloadMass",
       "最大挂载重量", "float", "kg", (0, 1000000), True, False, "air", "loadout_limit",
       doc="游戏内自定义挂载的「超重」校验读它；同族还有 Left/RightConsoles 两项。"),

    # ============================================================ 观瞄（optics）
    _f("optics_gunner_zoom_out_fov", "cockpit/zoomOutFov",
       "炮手镜最小倍率 FOV", "float", "°", (0.5, 180), True, False, "optics", "optics",
       doc="_kind_optics：FOV 越小倍率越高；cockpit=炮手镜，commanderView=车长镜。"),
    _f("optics_gunner_zoom_in_fov", "cockpit/zoomInFov",
       "炮手镜最大倍率 FOV", "float", "°", (0.5, 180), True, False, "optics", "optics"),
    _f("optics_commander_zoom_out_fov", "commanderView/zoomOutFov",
       "车长镜最小倍率 FOV", "float", "°", (0.5, 180), True, False, "optics", "optics",
       doc="同族 zoomInFov 见 optics_gunner_zoom_in_fov 的注释（_kind_optics 一起写）。"),
    _f("night_vision_noise_factor", "nightVision/{slot}/noiseFactor",
       "夜视/热成像噪声系数", "float", "", (0, 1), True, True, "optics", "devices",
       doc="★ 设备块（devices.py）**写的就是 effects 层**："
           "modifications/night_vision_system/effects/nightVision/... 覆盖顶层同路径，"
           "所以顶层这一份必须走 write_with_effects，否则改了没效果（交接文档 §10.3 的「别套娃」）。"),
    _f("night_vision_light_mult", "nightVision/{slot}/lightMult",
       "夜视增亮倍数", "float", "×", (0, 100), True, True, "optics", "devices",
       doc="同 night_vision_noise_factor：顶层与 effects 层各有一份，effects 优先。"),
    _f("night_vision_resolution", "nightVision/{slot}/resolution",
       "热成像分辨率（Float2）", "vec2", "px", (1, 20000), True, True, "optics", "devices",
       False, "unit",
       doc="★ type=vec2（ip2，值形态 [w, h]）：devices.py 的 _set_thermal_gen 写"
           "modifications/night_vision_system/effects/nightVision/<slot>/resolution，"
           "即 effects 层；分辨率越高 = 代数越高。range 表示每个分量的合法区间。"),

    # ============================================================ 雷达（radar）
    _f("sensor_blk_ref", "sensors/sensor{blk}/blk",
       "传感器引用（雷达 blk）", "str", "", None, False, True, "radar", "sensors_restore",
       True, "unit",
       doc="★ 改写载具引用的传感器 blk。modern_tank_laser_rangefinder/effects 会把整段 sensors 换掉"
           "（虎王 SR/FR 雷达消失的根因）→ 必须走 write_with_effects；"
           "不要整段替换 sensors（双雷达车会吞掉另一部）。"),
    _f("radar_weapon_targets_max", "weaponTargetsMax",
       "可同时跟踪目标数", "int", "个", (1, 64), True, False, "radar", "radar_simple",
       False, "sensor",
       doc="container=sensor：改的是 gamedata/sensors/<雷达>.blk（全局共享，安装同一雷达的所有车一起变）。"),
    _f("radar_transiver_range", "Transivers/range",
       "雷达探测距离", "float", "m", (100, 500000), True, False, "radar", "radar_simple",
       False, "sensor",
       doc="_kind_radar_simple 按倍率联动 range/rangemax、ScanPatterns/*/period、ScopeRangesets/range*。"),
    _f("radar_transiver_range_max", "Transivers/rangemax",
       "雷达最大探测距离", "float", "m", (3000, 500000), True, False, "radar", "radar_simple",
       False, "sensor"),

    # ============================================================ 烟雾（smoke）
    _f("smoke_engine_radius", "smokeScreenRad",
       "引擎烟半径", "float", "m", (0, 200), True, False, "smoke", "smoke_engine",
       doc="_kind_smoke_engine：勾选 = 增删 modifications/tank_engine_smoke_screen_system 空块，"
           "参数写在载具 blk 顶层 smokeScreen* （首次启用时补一套默认值）。"),
    _f("smoke_engine_effect_time", "smokeScreenEffectTime",
       "引擎烟持续时间", "float", "s", (0, 120), True, False, "smoke", "smoke_engine"),
    _f("smoke_engine_activate_time", "smokeScreenActivateTime",
       "引擎烟起效延迟", "float", "s", (0, 60), True, False, "smoke", "smoke_engine"),
    _f("smoke_grenade_shell_rad", "rocket/smokeShellRad",
       "烟雾弹半径", "float", "m", (0, 200), True, False, "smoke", "smoke_grenade",
       False, "weapon",
       doc="container=weapon：写在发射器 blk 的 rocket 块（_kind_smoke_grenade 会先把炮文件 clone 成 _user 再改，"
           "避免污染共享文件）。"),
    _f("smoke_grenade_time", "rocket/smokeTime",
       "烟雾弹持续时间", "float", "s", (0, 120), True, False, "smoke", "smoke_grenade",
       False, "weapon",
       doc="同族的 smokeActivateTime / bulletCount 也在同一 rocket 块（_kind_smoke_cannon 用 {mod}/bullet/bulletCount）。"),

    # ============================================================ 经济（economy）
    _f("wpcost_value", "{unit}/value",
       "银狮价格", "int", "SL", (0, 100000000), True, False, "economy", "vehicle_economy",
       False, "wpcost",
       doc="_kind_vehicle_economy 写 wpcost/<unit>/value|reqExp|trainCost|costGold，传 delFields 可删字段。"),
    _f("wpcost_req_exp", "{unit}/reqExp",
       "研发需求点数", "int", "RP", (0, 100000000), True, False, "economy", "vehicle_economy",
       False, "wpcost"),
    _f("wpcost_cost_gold", "{unit}/costGold",
       "金币价（0=非金币机）", "int", "GE", (0, 100000), True, False, "economy", "vehicle_economy",
       False, "wpcost"),
    _f("catalog_battle_rating", "{unit}/battleRating",
       "分房权重 BR（明文档）", "float", "BR", (1, 100), True, False, "economy", "br",
       False, "catalog",
       doc="★ BR 有两份数据源：data/unit-catalog.json 的 battleRating（分房匹配/收益）+ "
           "wpcost 的 economicRank*（载具卡片/科技树显示）。只写一份会出现「右上角新值、卡片旧值」。"),
    _f("wpcost_economic_rank_arcade", "{unit}/economicRankArcade",
       "街机分房权重（economicRank）", "int", "rank", (0, 120), True, False, "economy", "br",
       False, "wpcost",
       doc="BR = round(economicRank/3+1, 1)，所以不能拿 (BR-1)*3 反算（见 _br_to_economic_rank）；"
           "陆战还有 economicRankTankArcade/Historical/Simulation、海战 economicRankShip*。"),

    # ============================================================ 乘员（crew）
    _f("crew_earned_experience", "crewSkills/{skill}/earnedExperience",
       "乘员研发经验", "int", "xp", (0, 10000000), True, False, "crew", "crew_repair",
       False, "profile",
       doc="★ 游戏后端硬上限 10,000,000：超了下一场结算整单失败（报错原文见 _kind_crew_repair）。"
           "container=profile：写在存档 profile.sqlite3 的 profile JSON，不走 vromfs。"),
    _f("crew_skill_points", "crewSkills/{skill}/skillPoints",
       "乘员技能点", "int", "pt", (0, 1000000000000), True, False, "crew", "crew_repair",
       False, "profile",
       doc="上限 1e12（W.CREW_POINTS_MAX）；与 earnedSkillPoints/spentGold 同族。"),
    _f("crew_ace_experience", "crewQualifications/{nationality}/{unit}/aceExperience",
       "王牌乘员经验", "int", "xp", (0, 1000000000000), True, False, "crew", "crew_repair",
       False, "profile"),
    _f("crew_qualification_code", "crewQualifications/{nationality}/{unit}/code",
       "乘员资质等级", "int", "", (0, 2), True, False, "crew", "crew_repair",
       False, "profile",
       doc="0=未训练 / 1=专家 / 2=王牌（W.CREW_QUAL_LIMITS）。"),
]


# ---------------------------------------------------------------- 整段/整块声明（BLOCKS）
#
# 这里只放"没有标量叶子"的改动：整段删除 / 整块增删（op=del|toggle）。
# 用 FIELD 表达会写成"指到一棵树"的假字段，所以单列一张表、单独索引。
# 与 FIELDS 一样：**只声明、不接线**。

BLOCKS = [
    BLOCK("sensors_drop", "sensors",
          "整段 sensors（删/恢复快照）", "del", "radar",
          doc="_kind_sensors_restore：优先用 work/patches 或 base-aces 的干净快照整段写回，"
              "ch.drop=true 时直接删顶层 sensors。**不要整段替换**（双雷达车会吞掉另一部；"
              "曾残留猎豹雷达）。laser_rangefinder 改装件的 effects 也会整段换 sensors。",
          container="unit", link="sensors_restore", effects=True),
    BLOCK("engine_smoke_block", "modifications/tank_engine_smoke_screen_system",
          "引擎烟(ESS)开关块", "toggle", "smoke",
          doc="_kind_smoke_engine：块在 = 已启用，块不在 = 未启用。首次启用时若顶层 smokeScreen* "
              "缺失会补一套默认值（见 smoke_engine_* 字段）。",
          container="unit", link="smoke_engine"),
    BLOCK("active_protection_system", "ActiveProtectionSystem",
          "主动防御系统整块", "toggle", "devices",
          doc="_kind_aps：on 且没有该块 → 从母体（arena/trophy）深拷贝整套 + DamageParts 的 "
              "aps_shields/aps_sensors/aps_launchers；off → 删块+删这三个部件组。"
              "dmPart/launcherDmPart 指向 3D 骨架，本工具只改 blk。",
          container="unit", link="aps"),
    BLOCK("night_vision_block", "nightVision",
          "夜视/热成像整段", "toggle", "optics",
          doc="devices.py 的 _inj_night_vision/_rm_night_vision：整段 nightVision（gunnerIr/"
              "commanderViewIr/driverIr）注入或删除。热成像的另一条路写在 "
              "modifications/night_vision_system/effects/nightVision（effects 层）。",
          container="unit", link="devices", effects=True),
    BLOCK("wpcost_mod_entry", "{unit}/modifications/{mod}",
          "电子模块/改装件条目整条", "toggle", "devices",
          doc="_kind_electronics：勾选 = deepcopy 一条真实改装件条目 + 经济清零成免费开关；"
              "取消 = 删该键。效果定义在 config/modifications.blk（全局、已存在），这里只改"
              "「本车能不能装」。",
          container="wpcost", link="electronics"),
    BLOCK("weapon_presets_entry", "weapon_presets/{preset}",
          "挂载预设编组整条", "toggle", "ammo",
          doc="_kind_preset_group_new/_remove：三处同写 —— 载具 blk 的 weapon_presets 条目 + "
              "aces 新建 gamedata/flightModels/weaponPresets/<name>.blk + wpcost weapons/<name>。"
              "空块必须 deepcopy 真实节点，裸 {} 会被静默丢弃。",
          container="unit", link="preset_group_new", entry_key="name"),
    BLOCK("damage_parts_aps_groups", "DamageParts/{group}",
          "APS 相关部件组（整组删）", "del", "devices",
          doc="_kind_aps(off) 会删 DamageParts 下的 aps_shields/aps_sensors/aps_launchers 三组；"
              "普通装甲部件组不适用（那些用 damage_part_* 字段改值）。",
          container="unit", link="aps",
          values=("aps_shields", "aps_sensors", "aps_launchers")),
]


# ---------------------------------------------------------------- 索引（纯数据，import 期只建 dict）

BY_ID = {f.id: f for f in FIELDS}
BY_BLOCK_ID = {b.id: b for b in BLOCKS}


# ---------------------------------------------------------------- effects 判定依据（人工判定表 + 代码事实）
#
# 每条都以 规则(a)/(b)/(c) 开头（对应模块头 docstring 的三条判定规则），
# selftest 会强制检查"每条 effects=True 的依据里必须出现 规则( ) 标记"。

EFFECTS_EVIDENCE = {
    "weapon_shot_freq":
        "规则(a)：_kind_weapon_reload 用 write_with_effects 写 commonWeapons/Weapon{blk}/shotFreq；"
        "规则(c)：读侧 turret.effective.shotFreq + shotFreqOverrides 实测被 tank_smoke_screen_system_mod 覆写。",
    "weapon_reload_time":
        "规则(a)：_kind_weapon_reload 的同一个 for f in (\"shotFreq\",\"reloadTime\") 循环里都走 write_with_effects。",
    "weapon_speed_yaw":
        "规则(a)：_kind_turret → write_with_effects；规则(c)：读侧 turret.effective.speedYaw / overrides 可验。",
    "weapon_speed_pitch":
        "规则(a)：_kind_turret → write_with_effects；规则(c)：读侧 turret.effective.speedPitch / overrides 可验。",
    "weapon_fire_cone_angle":
        "规则(b)：smoke effects 的 Weapon 快照里有 fireConeAngle；"
        "规则(c)：读侧 _weapon_effect_values() 用 effective() 取它 → 写它必须同步 effects。",
    "weapon_accuracy_gnd":
        "规则(b)：smoke effects 里有 accuracyGnd；规则(c)：_weapon_effect_values()/_weapon_effect_overrides() 用 effective()/overrides_of() 取它。",
    "weapon_accuracy_air":
        "规则(b)：effects 的 Weapon 快照带 accuracyAir；规则(c)：_weapon_effect_values() 字段清单里有 accuracyAir（effective() 取生效值）。",
    "weapon_err_targetting":
        "规则(b)：effects 的 Weapon 快照带 errTargetting；规则(c)：_weapon_effect_values()/_weapon_effect_overrides() 的字段清单里有它。",
    "weapon_limits":
        "规则(a)：_kind_weapon_pitch 用 write_with_effects 写 commonWeapons/Weapon{blk}/limits；"
        "规则(b)：smoke effects 的 Weapon 快照里有 limits。",
    "weapon_limits_table":
        "规则(a)：_kind_weapon_pitch 的 for _f in (\"limits\",\"limitsTable\") 循环里同样走 write_with_effects。",
    "night_vision_resolution":
        "规则(b)：devices.py 的 _set_thermal_gen 直接写 "
        "modifications/night_vision_system/effects/nightVision/<slot>/resolution（effects 层）。",
    "weapon_bullets":
        "规则(a)：_kind_vehicle_bullets / _kind_turret / _kind_stowage_ammo / _kind_weapon_mag 四处都走 write_with_effects；"
        "规则(c)：_bullet_override_info / ammo.effectiveBullets 读侧也按 effects 覆写算生效值。",
    "night_vision_noise_factor":
        "规则(b)：devices.py 的热成像/夜视注入直接写 modifications/night_vision_system/effects/nightVision/... "
        "（effects 层），顶层同路径会被它覆盖。",
    "night_vision_light_mult":
        "规则(b)：顶层 nightVision/<slot>/lightMult 与 effects 层各一份，effects 优先。",
    "sensor_blk_ref":
        "规则(b)：_effects_entries docstring 明列 sensors/sensor{blk=...}/blk；"
        "规则(c)：_kind_sensors_restore + _kind_radar_field 的 overrides_of 调用都按 effects 覆写处理。",
}


# ---------------------------------------------------------------- 纯函数：查询

def all_fields() -> tuple:
    """全部字段（按声明顺序）。"""
    return tuple(FIELDS)


def by_id(field_id: str):
    """按 id 取字段；没有返回 None。"""
    return BY_ID.get(str(field_id))


def by_page(page: str) -> tuple:
    """按页签取字段（顺序与声明一致）。"""
    p = str(page)
    return tuple(f for f in FIELDS if f.page == p)


def by_kind(kind: str) -> tuple:
    """按主写入 kind 取字段（kind 名不带 `_kind_` 前缀）。"""
    k = str(kind)
    if k.startswith("_kind_"):
        k = k[len("_kind_"):]
    return tuple(f for f in FIELDS if f.link == k)


# 别名：任务书里两种叫法都出现过，都保留，避免调用方记错
for_kind = by_kind


def by_container(container: str) -> tuple:
    c = str(container)
    return tuple(f for f in FIELDS if f.container == c)


def for_path_prefix(prefix: str) -> tuple:
    """路径前缀匹配（按段边界，不会把 Weapon 当成 WeaponSlots）。"""
    segs = split_path(prefix)
    out = []
    for f in FIELDS:
        fp = split_path(f.path)
        if len(fp) >= len(segs) and [s["raw"] for s in fp[:len(segs)]] == [s["raw"] for s in segs]:
            out.append(f)
    return tuple(out)


# ---------------------------------------------------------------- 纯函数：BLOCK 查询

def block(block_id: str):
    """按 id 取整段/整块声明；没有返回 None。"""
    return BY_BLOCK_ID.get(str(block_id))


def blocks_by_page(page: str) -> tuple:
    p = str(page)
    return tuple(b for b in BLOCKS if b.page == p)


def blocks_by_kind(kind: str) -> tuple:
    k = str(kind)
    if k.startswith("_kind_"):
        k = k[len("_kind_"):]
    return tuple(b for b in BLOCKS if b.link == k)


def blocks_by_container(container: str) -> tuple:
    c = str(container)
    return tuple(b for b in BLOCKS if b.container == c)


# ---------------------------------------------------------------- 纯函数：路径解析

def split_path(path: str) -> list:
    """按 `/` 分段，但保留 `{...}` 内的 `/`（blk 路径里带斜杠，如 {blk=gamedata/weapons/x.blk}）。

    与 Store._split_path 行为一致（本模块不 import server，故单独实现一份）。
    """
    parts, buf, depth = [], [], 0
    for ch in str(path or ""):
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth = max(0, depth - 1)
        if ch == "/" and depth == 0:
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    if buf:
        parts.append("".join(buf))
    return [p.strip() for p in parts if p.strip()]


def path_segments(path: str) -> list:
    """把路径模板拆成段描述（给校验/渲染/selftest 用）。

    每段是 dict：
      raw       原始文本
      name      段名（纯占位段为 ""）
      selector  {key: value 或 ""} —— `Weapon{blk}` → {"blk": ""}；`Weapon{blk=x}` → {"blk": "x"}
      placeholder 纯占位段的占位名（`{group}` → "group"），否则 ""
      list_index  列表下标占位（`bullet[{index}]` → "index"），否则 ""
    """
    out = []
    for raw in split_path(path):
        seg = {"raw": raw, "name": raw, "selector": {}, "placeholder": "", "list_index": ""}
        if raw.startswith("{") and raw.endswith("}"):
            seg["placeholder"] = raw[1:-1].strip()
            seg["name"] = ""
            out.append(seg)
            continue
        if raw.endswith("}"):
            idx = raw.find("{")
            if idx >= 0:
                seg["name"] = raw[:idx].strip()
                inner = raw[idx + 1:-1]
                for kv in inner.split(","):
                    kv = kv.strip()
                    if not kv:
                        continue
                    if "=" in kv:
                        k, v = kv.split("=", 1)
                        seg["selector"][k.strip()] = v.strip()
                    else:
                        seg["selector"][kv] = ""
        if "[" in seg["name"] and seg["name"].endswith("]"):
            li = seg["name"].find("[")
            seg["list_index"] = seg["name"][li + 1:-1].strip().strip("{}").strip()
            seg["name"] = seg["name"][:li].strip()
        out.append(seg)
    return out


def template_of(path: str) -> str:
    """规范化模板：`Weapon{blk=%s}` → `Weapon{blk}`（便于跟 schema 比对代码里的写法）。"""
    segs = path_segments(path)
    parts = []
    for s in segs:
        if s["placeholder"]:
            parts.append("{%s}" % s["placeholder"])
            continue
        body = s["name"]
        if s["selector"]:
            body += "{%s}" % ",".join(sorted(s["selector"]))
        if s["list_index"]:
            body += "[{%s}]" % s["list_index"]
        parts.append(body)
    return "/".join(parts)


def render(path: str, **sel) -> str:
    """把模板渲染成代码里真正写的那条路径字符串。

    render("commonWeapons/Weapon{blk}/bullets", blk="a.blk")
      → "commonWeapons/Weapon{blk=a.blk}/bullets"   （与 write_with_effects 收到的完全一致）
    未提供的占位保持 `{名字}` 原样，方便"套模板给用户看"。
    """
    parts = []
    for s in path_segments(path):
        if s["placeholder"]:
            v = sel.get(s["placeholder"])
            parts.append(str(v) if v not in (None, "") else "{%s}" % s["placeholder"])
            continue
        body = s["name"]
        if s["selector"]:
            kv = []
            for k in sorted(s["selector"]):
                v = sel.get(k)
                if v in (None, ""):
                    v = s["selector"][k]
                kv.append("%s=%s" % (k, v) if v not in (None, "") else k)
            body += "{%s}" % ",".join(kv)
        if s["list_index"]:
            v = sel.get(s["list_index"])
            body += "[%s]" % (v if v not in (None, "") else "{%s}" % s["list_index"])
        parts.append(body)
    return "/".join(parts)


# ---------------------------------------------------------------- 纯函数：校验

def validate() -> list:
    """自检字段表是否合法；返回错误文案列表（空 = 通过）。

    纯函数、不抛异常，`selftest_schema.py` 直接拿它当第一道闸。
    """
    errs = []
    seen_id, seen_path = {}, {}
    for f in FIELDS:
        if not f.id or not f.id.replace("_", "").isalnum() or not f.id.isascii() \
                or f.id != f.id.lower():
            errs.append("id 非法（要求小写 ASCII snake_case）：%r" % (f.id,))
        if f.id in seen_id:
            errs.append("id 重复：%s" % f.id)
        seen_id[f.id] = f
        if not f.cn:
            errs.append("%s：缺中文标签 cn" % f.id)
        if f.type not in TYPES:
            errs.append("%s：type=%r 不在 %r 内" % (f.id, f.type, TYPES))
        if f.page not in PAGES:
            errs.append("%s：page=%r 不在 PAGES 内" % (f.id, f.page))
        if f.container not in CONTAINERS:
            errs.append("%s：container=%r 不在 CONTAINERS 内" % (f.id, f.container))
        if f.read_effective and not f.effects:
            errs.append("%s：read_effective=True 但 effects=False（只在有 effects 覆写的字段上有意义）" % f.id)
        # op 组合
        if f.op not in OPS:
            errs.append("%s：op=%r 不在 %r 内" % (f.id, f.op, OPS))
        if f.op != "set" and not str(f.op_notes or "").strip():
            errs.append("%s：op=%s 必须填 op_notes（说明为什么不是改值）" % (f.id, f.op))
        if f.op in ("del", "toggle") and f.clamp:
            errs.append("%s：op=%s 不该 clamp（没有值可夹）" % (f.id, f.op))
        if f.op in ("del", "toggle") and f.range is not None:
            errs.append("%s：op=%s 不该带 range" % (f.id, f.op))
        # range / clamp / type 组合
        if f.range is not None:
            if not (isinstance(f.range, tuple) and len(f.range) == 2):
                errs.append("%s：range 必须是 (min,max) 二元组" % f.id)
            else:
                lo, hi = f.range
                if not (isinstance(lo, (int, float)) and isinstance(hi, (int, float))):
                    errs.append("%s：range 两端必须是数字" % f.id)
                elif lo >= hi:
                    errs.append("%s：range 下界必须小于上界（%r >= %r）" % (f.id, lo, hi))
            if f.type in NO_RANGE_TYPES:
                errs.append("%s：type=%s 不该带 range" % (f.id, f.type))
        if f.clamp and f.range is None:
            errs.append("%s：clamp=True 但没有 range（无法执行 clamp）" % f.id)
        if f.type == "blk":
            if f.range is not None or f.clamp:
                errs.append("%s：type=blk 只声明整棵可写，不允许 range/clamp（逐叶约束交给写入函数）" % f.id)
            if f.unit:
                errs.append("%s：type=blk 不该有 unit（子树没有单一量纲）" % f.id)
        if f.type == "vec2" and not f.unit and f.range is not None:
            errs.append("%s：type=vec2 带 range 时建议填 unit（range 按分量解释，写清楚量纲）" % f.id)
        # path 语法
        errs.extend(_check_path(f))
        # 路径唯一
        tpl = template_of(f.path)
        if tpl in seen_path:
            errs.append("path 重复：%s（%s 与 %s）" % (tpl, seen_path[tpl], f.id))
        seen_path[tpl] = f.id
    # ---- BLOCK 校验
    seen_bid, seen_bpath = {}, {}
    for b in BLOCKS:
        if not b.id or not b.id.replace("_", "").isalnum() or not b.id.isascii() \
                or b.id != b.id.lower():
            errs.append("BLOCK id 非法（要求小写 ASCII snake_case）：%r" % (b.id,))
        if b.id in seen_bid:
            errs.append("BLOCK id 重复：%s" % b.id)
        seen_bid[b.id] = b
        if b.id in BY_ID:
            errs.append("BLOCK id 与 FIELD id 撞名：%s（两张表分开索引，id 也不能混）" % b.id)
        if not b.cn:
            errs.append("BLOCK %s：缺中文标签 cn" % b.id)
        if not str(b.doc or "").strip():
            errs.append("BLOCK %s：必须写 doc（整段/整块改动最容易踩坑，说明依据）" % b.id)
        if b.op not in OPS:
            errs.append("BLOCK %s：op=%r 不在 %r 内" % (b.id, b.op, OPS))
        if b.page not in PAGES:
            errs.append("BLOCK %s：page=%r 不在 PAGES 内" % (b.id, b.page))
        if b.container not in CONTAINERS:
            errs.append("BLOCK %s：container=%r 不在 CONTAINERS 内" % (b.id, b.container))
        tp = template_of(b.path)
        if tp in seen_bpath:
            errs.append("BLOCK path 重复：%s（%s 与 %s）" % (tp, seen_bpath[tp], b.id))
        seen_bpath[tp] = b.id
        if tp in seen_path:
            errs.append("BLOCK %s 的 path 与 FIELD %s 撞车：%s"
                        % (b.id, seen_path[tp], tp))
        # 复用 FIELD 的路径语法检查（BLOCK 允许"叶子就是占位/整段"，如 DamageParts/{group}）
        errs.extend(_check_path(_PathView(b.id, b.path), allow_leaf_placeholder=True))
    return errs


class _PathView:
    """给 _check_path 用的轻量视图（BLOCK 与 FIELD 共用同一套 path 语法检查）。"""

    __slots__ = ("id", "path")

    def __init__(self, id, path):
        self.id = id
        self.path = path


def _check_path(f, allow_leaf_placeholder=False) -> list:
    errs = []
    p = f.path
    if not p:
        return ["%s：path 为空" % f.id]
    if p != p.strip():
        errs.append("%s：path 首尾有空白" % f.id)
    if p.startswith("/") or p.endswith("/"):
        errs.append("%s：path 不能以 / 开头或结尾" % f.id)
    if "//" in p:
        errs.append("%s：path 出现空段 //" % f.id)
    if p.count("{") != p.count("}"):
        errs.append("%s：path 花括号不配对" % f.id)
        return errs
    if p.count("[") != p.count("]"):
        errs.append("%s：path 方括号不配对" % f.id)
        return errs
    segs = path_segments(p)
    if not segs:
        return ["%s：path 解析不出任何段" % f.id]
    last = segs[-1]
    if not allow_leaf_placeholder and \
            (last["selector"] or last["list_index"] or last["placeholder"]):
        errs.append("%s：叶子必须是普通段名（不得带选择器/占位/下标）：%s" % (f.id, last["raw"]))
    check_segs = segs if allow_leaf_placeholder else segs[:-1]
    if allow_leaf_placeholder and last["placeholder"] and last["placeholder"] not in PLACEHOLDERS:
        errs.append("%s：未知占位名 {%s}（允许：%s）"
                    % (f.id, last["placeholder"], ", ".join(PLACEHOLDERS)))
    for s in check_segs:
        if s["placeholder"]:
            if s["placeholder"] not in PLACEHOLDERS:
                errs.append("%s：未知占位名 {%s}（允许：%s）"
                            % (f.id, s["placeholder"], ", ".join(PLACEHOLDERS)))
        for k in s["selector"]:
            if "=" in k or not k:
                errs.append("%s：选择器键非法 %r" % (f.id, k))
            elif k not in SELECTOR_KEYS:
                errs.append("%s：未知选择器键 %r（允许：%s）"
                            % (f.id, k, ", ".join(SELECTOR_KEYS)))
        if s["list_index"] and s["list_index"] not in PLACEHOLDERS:
            errs.append("%s：未知列表下标占位 [{%s}]" % (f.id, s["list_index"]))
        if not s["name"] and not s["placeholder"]:
            errs.append("%s：段名为空：%r" % (f.id, s["raw"]))
    return errs


# ---------------------------------------------------------------- 纯函数：给 /api/schema 的对外视图

def to_api() -> dict:
    """一次性打包成 /api/schema 的返回体（本期只提供函数，**不挂路由**）。"""
    return {
        "version": 2,                  # v2：增补 vec2/blk 类型 + op + BLOCKS
        "status": "declared-only",     # 本期只声明不接线：写入路径未接 schema
        "containers": list(CONTAINERS),
        "pages": list(PAGES),
        "types": list(TYPES),
        "ops": list(OPS),
        "counts": summary(),
        "fields": [f.to_dict() for f in FIELDS],
        "params": [p.to_dict() for p in PARAM_SPECS],
        "wiring": wiring_report(),
        "blocks": [b.to_dict() for b in BLOCKS],
    }


def summary() -> dict:
    """各页字段数 / 各容器字段数 / 类型分布 / op 分布 / effects 字段数 / BLOCK 数。"""
    pages, conts, types, ops = {}, {}, {}, {}
    for f in FIELDS:
        pages[f.page] = pages.get(f.page, 0) + 1
        conts[f.container] = conts.get(f.container, 0) + 1
        types[f.type] = types.get(f.type, 0) + 1
        ops[f.op] = ops.get(f.op, 0) + 1
    bops, bpages = {}, {}
    for b in BLOCKS:
        bops[b.op] = bops.get(b.op, 0) + 1
        bpages[b.page] = bpages.get(b.page, 0) + 1
    return {
        "total": len(FIELDS),
        "effects": sum(1 for f in FIELDS if f.effects),
        "readEffective": sum(1 for f in FIELDS if f.read_effective),
        "byPage": pages,
        "byContainer": conts,
        "byType": types,
        "byOp": ops,
        "blocks": {
            "total": len(BLOCKS),
            "byOp": bops,
            "byPage": bpages,
            "effects": sum(1 for b in BLOCKS if b.effects),
        },
    }


# ================================================================ PARAM（kind 输入参数契约）
# params（倍率/数量等）与 blk 字段是两类东西，但都是「kind 的输入契约」：
# 把参数也纳入 schema，前端/脚本看 /api/schema 就知道某个 kind 接受哪些参数、范围多少。
# 纯数据 + 纯函数（不 import server / wtlib）——与 FIELDS 同一约束。

class PARAM:
    """一个 kind 参数声明（不可变；PARAM_SPECS 是模块级常量）。"""
    __slots__ = ("kind", "name", "cn", "type", "range", "clamp", "default", "doc")

    def __init__(self, kind, name, cn, type="float", range=None, clamp=False, default=None, doc=""):
        object.__setattr__(self, "kind", kind)
        object.__setattr__(self, "name", name)
        object.__setattr__(self, "cn", cn)
        object.__setattr__(self, "type", type)
        object.__setattr__(self, "range", tuple(range) if range else None)
        object.__setattr__(self, "clamp", bool(clamp))
        object.__setattr__(self, "default", default)
        object.__setattr__(self, "doc", doc)

    def __setattr__(self, k, v):
        raise AttributeError("PARAM 是只读声明，不能修改（改 schema.py 里的 PARAM_SPECS）")

    def to_dict(self):
        return {"kind": self.kind, "name": self.name, "cn": self.cn, "type": self.type,
                "range": list(self.range) if self.range else None,
                "clamp": self.clamp, "default": self.default, "doc": self.doc}


PARAM_SPECS = [
    # 气动简易模式（倍率，1=原值；允许 1~1000% 的调整幅度）
    PARAM("air_simple", "maneuver", "机动性倍率", "float", (1, 1000), True, 100),
    PARAM("air_simple", "stability", "稳定性倍率", "float", (1, 1000), True, 100),
    PARAM("air_simple", "speed", "极速倍率", "float", (1, 1000), True, 100),
    PARAM("air_simple", "strength", "机体强度倍率", "float", (1, 1000), True, 100),
    # 雷达简易模式（倍率）
    PARAM("radar_simple", "searchRange", "搜索距离倍率", "float", (1, 1000), True, 100),
    PARAM("radar_simple", "scanPeriod", "扫描周期倍率", "float", (1, 1000), True, 100),
    PARAM("radar_simple", "sector", "扫描扇区倍率", "float", (1, 1000), True, 100),
    PARAM("radar_simple", "displayRange", "显示距离倍率", "float", (1, 1000), True, 100),
    PARAM("radar_simple", "targets", "目标数倍率", "float", (1, 1000), True, 100),
    # 高频写点参数（数量类）
    PARAM("belt_mag", "bulletCount", "弹链携弹数", "int", (1, 100000), True),
    PARAM("belt_mag", "bulletsCartridge", "单发弹头数", "int", (1, 100), True),
    PARAM("armor", "thickness", "装甲厚度", "float", (0, 2000), True),
    PARAM("armor", "quality", "装甲质量系数", "float", (0, 10), True),
    PARAM("era_batch", "thickness", "ERA 等效厚度", "float", (0, 5000), True),
    PARAM("weapon_reload", "shotFreq", "射速（发/秒）", "float", (0.01, 100), True),
    PARAM("weapon_reload", "reloadTime", "装填时间（秒）", "float", (0.01, 300), True),
    PARAM("engine", "horsePowers", "引擎马力", "float", (1, 100000), True),
    PARAM("engine", "maxRpm", "最大转速", "float", (100, 20000), True),
    PARAM("smoke_engine", "radius", "烟幕半径", "float", (0, 200), True),
    PARAM("smoke_engine", "effectTime", "烟幕持续时间", "float", (0, 120), True),
    PARAM("smoke_engine", "activateTime", "激活延迟", "float", (0, 60), True),
]

PARAM_BY_KIND = {}
for _p in PARAM_SPECS:
    PARAM_BY_KIND.setdefault(_p.kind, {})[_p.name] = _p

NUMERIC_TYPES = ("float", "int")


def _coerce_type(field_type, cn, value):
    """类型校验/转换；不合法返回 (None, error)。"""
    if field_type in NUMERIC_TYPES:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            try:
                value = float(value)
            except (TypeError, ValueError):
                return None, "%s：期望数值（%s），实际 %r" % (cn, field_type, value)
        if field_type == "int":
            value = int(round(float(value)))
        else:
            value = float(value)
        return value, None
    if field_type == "bool":
        if isinstance(value, bool):
            return value, None
        if isinstance(value, (int, float)) and value in (0, 1):
            return bool(value), None
        return None, "%s：期望 bool，实际 %r" % (cn, value)
    if field_type == "str":
        if isinstance(value, str):
            return value, None
        return None, "%s：期望字符串，实际 %r" % (cn, value)
    return value, None          # blk/vec2 等复杂类型：交给各 kind 自己校验


def check_param(kind, name, value):
    """校验一个 kind 参数。返回 (新值, error|None, clamped|None)。

    * 未声明的参数：**放行**（返回原值），不能因此拒绝业务；
    * 声明的：类型不符 → error；越界且 clamp=True → 夹紧并返回 clamped {param, from, to}。
    """
    spec = PARAM_BY_KIND.get(kind, {}).get(name)
    if spec is None:
        return value, None, None
    v, err = _coerce_type(spec.type, "%s.%s（%s）" % (kind, name, spec.cn), value)
    if err:
        return None, err, None
    if spec.range and spec.type in NUMERIC_TYPES:
        lo, hi = spec.range
        if v < lo or v > hi:
            if spec.clamp:
                nv = min(max(v, lo), hi)
                return nv, None, {"param": name, "from": v, "to": nv}
            return None, "%s.%s（%s）越界：%r 不在 [%r, %r]" % (kind, name, spec.cn, v, lo, hi), None
    return v, None, None


_WIRED_SEEN = set()


def check_field(field_id, value):
    """校验一个 blk 字段（按 FIELD.id）。返回 (新值, error|None, clamped|None)。"""
    f = by_id(field_id)
    if f is not None:
        _WIRED_SEEN.add(field_id)
    if f is None:
        return value, None, None
    v, err = _coerce_type(f.type, "%s（%s）" % (field_id, f.cn), value)
    if err:
        return None, err, None
    if f.range and f.type in NUMERIC_TYPES:
        lo, hi = f.range
        if v < lo or v > hi:
            if f.clamp:
                nv = min(max(v, lo), hi)
                return nv, None, {"field": field_id, "from": v, "to": nv}
            return None, "%s（%s）越界：%r 不在 [%r, %r]" % (field_id, f.cn, v, lo, hi), None
    return v, None, None


def check_params(kind, params):
    """批量校验 kind 参数；返回 (新 params, errors, clamped_list)。未声明的键原样保留。"""
    if not isinstance(params, dict):
        return params, [], []
    out, errs, clamped = {}, [], []
    for k, v in params.items():
        nv, err, cl = check_param(kind, k, v)
        if err:
            errs.append(err)
            out[k] = v
            continue
        out[k] = nv
        if cl:
            clamped.append(cl)
    return out, errs, clamped


def check_change(kind, ch):
    """写入口统一校验：params + 已声明的高频数量参数。返回 (新 ch, errors, clamped_list)。"""
    if not isinstance(ch, dict):
        return ch, [], []
    out = dict(ch)
    errs, clamped = [], []
    if isinstance(out.get("params"), dict):
        out["params"], e, cl = check_params(kind, out["params"])
        errs.extend(e)
        clamped.extend(cl)
    spec = PARAM_BY_KIND.get(kind) or {}
    for k in list(out):
        if k in ("kind", "params", "unit", "dryRun"):
            continue
        if k in spec:
            nv, err, cl = check_param(kind, k, out[k])
            if err:
                errs.append(err)
                continue
            out[k] = nv
            if cl:
                clamped.append(cl)
    return out, errs, clamped


# 已声明 range+clamp 的字段总数；_WIRED_SEEN 是运行期真实调用过 check_field 的字段
def wiring_report():
    """接线覆盖率（selftest_schema 输出）：声明数 / 运行期已触达数 / 参数数。"""
    return {"clampFields": sum(1 for f in FIELDS if f.range and f.clamp),
            "seenFields": len(_WIRED_SEEN), "params": len(PARAM_SPECS),
            "paramKinds": len(PARAM_BY_KIND)}


def field_for_path(path):
    """把写入路径（可能带 {blk=X} 选择器值）归一到 FIELD 模板后查找；找不到返回 None。"""
    try:
        tpl = template_of(path)
    except Exception:
        tpl = str(path)
    tpl = str(tpl).replace("{blk=*}", "{blk}")
    for f in FIELDS:
        if f.path == tpl:
            return f
    # 再试"以 FIELD 模板结尾"（载具/炮文件前缀不同但末段一致）
    for f in FIELDS:
        if tpl.endswith("/" + f.path.rsplit("/", 1)[-1]) and f.path.rsplit("/", 1)[0] in tpl:
            return f
    return None

# task-16：写入过程中产生的 clamped（save.apply 每个 change 前清空/后 drain）
RECORD = []


def field_id_for_name(name):
    """按 FIELD.path 的末段匹配字段名；唯一命中才返回 id（避免同名歧义）。"""
    hits = {f.id for f in FIELDS if f.path.rsplit("/", 1)[-1] == name}
    return hits.pop() if len(hits) == 1 else None

# ================================================================ BLOCK 统一入口（op=del/toggle）
def _blk_get(node, name):
    """在 blk 节点（dict，键是 Name 或 str）里取子节点的**第一个值**（同 W.first：值统一是 list）。"""
    if not isinstance(node, dict):
        return None
    for k, v in node.items():
        if getattr(k, "name", k) == name:
            if isinstance(v, (list, tuple)):
                return v[0] if v else None
            return v
    return None


def _blk_raw(node, name):
    """取子节点的原始值（不拆 list；重名键 list 条目增删用）。"""
    if not isinstance(node, dict):
        return None
    for k, v in node.items():
        if getattr(k, "name", k) == name:
            return v
    return None


def _blk_has(node, name):
    """是否已有该子节点（同 W.first(...) is not None：空 list 视作没有）。"""
    return _blk_get(node, name) is not None


def _blk_drop(node, name):
    """按名字删掉全部同名键（Name 对象键与 str 键都认，两者 str 相等）；返回是否删了。"""
    hit = False
    for k in list(node):
        if getattr(k, "name", k) == name:
            del node[k]
            hit = True
    return hit


def _blk_value(node, name):
    """取 node 下某键的第一个值并拆掉 blk 标量壳（Str → str，None 保持 None）。"""
    v = _blk_get(node, name)
    if isinstance(v, (list, tuple)):
        v = v[0] if v else None
    return getattr(v, "value", v)


def _block_value_pool(spec, name, select):
    """占位段的候选取值：调用方 select 优先，否则用 BLOCK.values（多组声明）。"""
    v = select[name] if select and name in select else (getattr(spec, "values", ()) or ())
    if isinstance(v, (list, tuple, set)):
        return [str(x) for x in v if x not in (None, "")]
    if v in (None, ""):
        return []
    return [str(v)]


def _block_plans(spec, select):
    """把 BLOCK.path 展开成若干条写入计划。

    每条计划：{"keys": [逐段真实键名], "entry": (重名键名, 条目匹配值) 或 None}
    * 普通占位段（`{group}` / `{unit}` / `{mod}`）按 select / spec.values 展开成多个值；
    * **entry 模式**（BLOCK.entry_key 非空，且末段是纯占位段）：末段占位名就是"重名键名"
      （如 weapon_presets 下的 `preset`），占位取值是要匹配的条目标识（如 name）；
      此时 keys 只含它前面的真实段落。
    """
    segs = path_segments(spec.path)
    if not segs:
        return []
    plans = [{"keys": [], "entry": None}]
    for i, s in enumerate(segs):
        last = (i == len(segs) - 1)
        if s["placeholder"]:
            ph = s["placeholder"]
            vals = _block_value_pool(spec, ph, select)
            if not vals:
                return []
            if last and getattr(spec, "entry_key", ""):
                plans = [{"keys": p["keys"], "entry": (ph, v)}
                         for p in plans for v in vals]
            else:
                plans = [{"keys": p["keys"] + [v], "entry": p["entry"]}
                         for p in plans for v in vals]
        else:
            plans = [{"keys": p["keys"] + [s["name"]], "entry": p["entry"]}
                     for p in plans]
    return plans


def _block_walk(tree, keys, keyf, create_missing, missing_factory):
    """按 keys 逐层下钻；中间节点缺失/不是 dict 时按 create_missing 决定是否补建。"""
    node = tree
    for name in keys:
        child = _blk_get(node, name)
        if not isinstance(child, dict):
            if not create_missing:
                return None
            node[keyf(name)] = missing_factory(name) if missing_factory is not None else {}
            child = _blk_get(node, name)
            if not isinstance(child, dict):
                return None
        node = child
    return node


def _apply_block_one(tree, spec, plan, enable, create, replace, keyf,
                     create_missing, missing_factory):
    keys = plan["keys"]
    if plan["entry"] is not None:
        # 重名键条目模式：weapon_presets/preset 是一个 list，每条用 entry_key 区分。
        list_key, entry_name = plan["entry"]
        node = _block_walk(tree, keys, keyf, create_missing, missing_factory)
        if not isinstance(node, dict):
            return False
        if enable:
            item = create() if create is not None else {}
            cur = _blk_raw(node, list_key)
            if isinstance(cur, list):
                cur.append(item)          # 原实现：list.append，不重建键
            else:
                node[keyf(list_key)] = [item]
            return True
        cur = _blk_raw(node, list_key)
        if cur is None:
            return False
        items = list(cur) if isinstance(cur, (list, tuple)) else [cur]
        kept = [x for x in items
                if str(_blk_value(x, spec.entry_key)) != str(entry_name)]
        if len(kept) == len(items):
            return False
        node[keyf(list_key)] = kept       # 原实现：即使删空也写成空 list
        return True
    node = _block_walk(tree, keys[:-1], keyf, create_missing, missing_factory)
    if not isinstance(node, dict):
        return False
    last = keys[-1]
    if spec.op == "del":
        if enable:
            if replace is None:
                return False
            node[keyf(last)] = replace()  # 恢复快照/整组写回
            return True
        return _blk_drop(node, last)
    # toggle
    if enable:
        if _blk_has(node, last):
            return False
        node[keyf(last)] = create() if create is not None else {}
        return True
    return _blk_drop(node, last)


def apply_block(tree, block_id, enable=True, create=None, replace=None,
                key_factory=None, select=None, create_missing=False,
                missing_factory=None):
    """按 BLOCKS 声明对整块做 del / toggle；返回 True=有变化。

    * op="del"：enable=False 删除该整段；enable=True 时若给了 `replace` 则写回
      `replace()`（恢复快照 / 整组写回），否则无操作（语义同原 kind）；
    * op="toggle"：enable=True 时写入 `create()`（默认空 dict），enable=False 时删除；
    * `key_factory`：写新键时用哪种键（blk 树必须传 `Name.of`，否则键型写坏；默认 str）；
    * `select`：占位段取值字典（`{unit}` / `{mod}` / `{group}` / `{preset}`）；值为 list
      时按多个值展开（多组声明）；缺省则用 BLOCK.values；
    * `create_missing`：路径中间节点缺失/不是 dict 时补建（`missing_factory(段名)` 给值，
      默认 `{}`；blk 树应传 `lambda name: [W.DictSection()]`）；
    * `entry_key` 由 BLOCK 声明驱动：末段是纯占位段且 BLOCK.entry_key 非空时，按
      "重名键 list 的条目"处理（增 = append，删 = 按 entry_key 过滤后写回）。

    纯函数：只操作传入的 dict 树，不 import server/wtlib；找不到 block/容器时返回 False。
    不抛异常，返回值只表示"树有没有被改"。
    """
    spec = block(block_id)
    if spec is None:
        return False
    plans = _block_plans(spec, select)
    if not plans:
        return False
    keyf = key_factory or (lambda name: name)
    changed = False
    for plan in plans:
        if _apply_block_one(tree, spec, plan, enable, create, replace, keyf,
                            create_missing, missing_factory):
            changed = True
    return changed

