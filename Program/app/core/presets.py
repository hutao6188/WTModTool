# -*- coding: utf-8 -*-
"""app/core/presets.py —— 武器预设（PRESET_* / _preset_*）。

由 tools 从 app/core.py 机械拆分（R3a），函数体逐字符未改；
不要手改本文件的 import 关系（见 app/core/__init__.py 的 re-export 顺序）。
"""
import sys, os, re, json, time, threading, traceback, subprocess, gzip, shutil, hashlib, copy, struct, math
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, unquote, parse_qs
from pathlib import Path
from .paths import (Name, W)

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


# fix296：允许括号 —— 套娃/编组名撞名时自动加 `_(2)`/`_(3)`… 后缀（用户要求：自动生成 id 用 _(N)）
_PRESET_NAME_RE = re.compile(r"^[A-Za-z0-9_.\-()]{1,80}$")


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
        raise ValueError("编组名只能含字母/数字/下划线/点/连字符/括号，且不超过 80 字符：%s" % name)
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


