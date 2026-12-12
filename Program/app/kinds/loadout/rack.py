# -*- coding: utf-8 -*-
"""app/kinds/loadout/rack.py —— A1 机械拆分（kind 函数体逐字符未改）。"""

from ...registry import register_kind, resolve as _resolve_kind
from ...services import for_kind
from ...core import (_set_float_checked, _set_int_checked, _set_str_checked)  # task-16：字段写入过 schema 校验
from ...core import (
    Int, Name, PRESET_IMAGE, W, _PRESET_STRIP, _ammo_key_from_blk, _preset_ammo_masks,
    _preset_base_mask, _preset_blk_dir, _preset_default_group, _preset_empty_tree,
    _preset_entries, _preset_entry_by_name, _preset_is_group, _preset_mask_of,
    _preset_new_sum_weapons, _preset_new_weapon, _preset_slot_valid, _preset_validate_name,
    _preset_weapon_match, _preset_weapon_template, copy, note, wpcost_weapon_key,
)


@register_kind('nest_rack', groups=('ammo',), needs=('pkg',))
def nest_rack(store, ch):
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
    svc = for_kind(store, ('pkg',), 'nest_rack')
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
    rrel = svc.pkg.aces.resolve(rack)
    if not rrel:
        raise KeyError("挂架不存在：%s" % rack)
    arel = svc.pkg.aces.resolve(ammo)
    if not arel:
        raise KeyError("目标弹药不存在：%s" % ammo)
    rtree = svc.pkg.aces.load(rrel)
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
        r = _resolve_kind("custom_weapon")[1](store, {"unit": unit, "blk": rrel, "newId": nid, "mode": "conv",
                                      "isContainer": True, "refBlk": prev, "bullets": per})
        new_rel = r.get("newRel")
        if not new_rel:
            raise KeyError("内层容器 %s 创建失败" % nid)
        _resolve_kind("rack_set_ammo")[1](store, {"unit": unit, "rackBlk": new_rel,
                                  "ammoBlk": prev, "bullets": per})
        prev = new_rel
        chain.append(new_rel)
    outer = prev

    # ---- ② 新建空编组（不碰 default）
    _resolve_kind("preset_group_new")[1](store, {"unit": unit, "name": group, "ammos": {}})

    # ---- ③ 逐挂点：复制成品容器 → 挂上 → 写进新编组
    mounted = []
    for si in slots:
        nid = "%s_s%d" % (base, si)
        ad = _resolve_kind("hardpoint_add_ammo")[1](store, {"unit": unit, "blk": outer,
                                            "newId": nid, "slotIndex": si})
        am = ad.get("newBlk") or outer
        _resolve_kind("preset_group_set_ammo")[1](store, {"unit": unit, "name": group, "ammo": am,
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


@register_kind('rack_set_ammo', groups=('ammo',), needs=('catalog', 'pkg', 'unit'))
def rack_set_ammo(store, ch):
    """改复合挂架（container）引用的弹药 = 改 container blk 的 blk 字段。
        这是「修改」挂架的子集弹药（挂架的 children），不是新建预设。"""
    svc = for_kind(store, ('catalog', 'pkg', 'unit'), 'rack_set_ammo')
    rack_blk = ch["rackBlk"]
    ammo_blk = ch["ammoBlk"]
    rel = svc.pkg.aces.resolve(rack_blk)
    if not rel:
        raise KeyError(f"挂架不存在：{rack_blk}")
    tree = svc.pkg.aces.load(rel)
    if not bool(W.gv(tree, "container")):
        raise KeyError(f"{rack_blk} 不是 container 复合挂架")
    ar = svc.pkg.aces.resolve(ammo_blk)
    if not ar:
        raise KeyError(f"弹药不存在：{ammo_blk}")
    old = W.gvt(tree, "blk")
    # 换弹不能只改 blk：容器是「用 old 母体复制出来的」，它自己还带着母体的外观/挂载字段，
    # 游戏里就出现「制导变成新弹了，但模型还是老弹」。这里按新弹药重算容器骨架：
    #   blk=引用弹药 / trigger=挂载类型 / iconType=图标，并清掉母体残留的外观字段。
    _set_str_checked(tree, "blk", ar)
    try:
        _at = svc.pkg.aces.load(ar)
        _trig = W.weapon_trigger(_at, ar)
        if _trig:
            _set_str_checked(tree, "trigger", _trig)
        _icon = (W.gvt(_at, "iconType") or "")
        if not _icon:
            _rn = W.rocket_of(_at) or W.first(_at, "bomb")
            _icon = W.gvt(_rn, "iconType") if isinstance(_rn, dict) else ""
        if _icon:
            _set_str_checked(tree, "iconType", _icon)
    except Exception:
        pass
    # 可选：同时改发数（bullets）——「全部换成 ×8 联装」这类需求
    _b = ch.get("bullets")
    if _b not in (None, ""):
        try:
            _set_int_checked(tree, "bullets", int(float(_b)))
        except Exception:
            pass
    svc.pkg.aces.put(rel, tree)
    # ---- 同步该挂架在 wpcost 里的账目（数量/质量/类别位），否则统计全是旧的
    synced = None
    unit = ch.get("unit")
    wkey = svc.unit.wpcost_key(unit) if unit else None
    if wkey:
        try:
            key = wpcost_weapon_key(rack_blk)   # 要更新的是「挂架容器」的账目，不是弹药自己的
            wc = svc.pkg.char.load(W.WPC)
            u = W.first(wc, wkey)
            ws2 = W.first(u, "weapons") if isinstance(u, dict) else None
            entry = W.first(ws2, key) if isinstance(ws2, dict) else None
            if isinstance(entry, dict):
                d = svc.catalog.weapon_detail(ar)
                node = d.get("bomb") or d.get("rocket") or {}
                one_mass = node.get("mass") if isinstance(node, dict) else None
                n = W.num_plain(W.gv(tree, "bullets")) or 1
                mask = {"bomb": 8, "rocket": 32, "atgm": 64, "aam": 128,
                        "guided_bomb": 512, "gunpod": 1024}.get(d.get("category"))
                _set_int_checked(entry, "totalBombCount", int(n))
                if one_mass:
                    _set_float_checked(entry, "totalBombRocketMass", float(one_mass) * n)
                if mask:
                    _set_int_checked(entry, "weaponmask", mask)
                svc.pkg.char.put(W.WPC, wc)
                synced = {"key": key, "count": int(n), "mask": mask}
        except Exception as _e:
            synced = {"error": repr(_e)}
    return {"rack": rel, "old": old, "ammo": ar, "wpcost": synced}


@register_kind('loadout_limit', groups=('ammo',), needs=('pkg', 'unit'))
def loadout_limit(store, ch):
    """飞机「最大挂载重量」：机体 blk 顶层 WeaponSlots/maxloadMass（及左/右控制台上限）。

        实测字段（f_15e / f_16c_block_50 / su_25）：
          WeaponSlots/maxloadMass                = 总挂载重量上限（kg）
          WeaponSlots/maxloadMassLeftConsoles    = 左侧控制台挂载上限
          WeaponSlots/maxloadMassRightConsoles   = 右侧控制台挂载上限
        游戏内自定义挂载的「超重」校验（lang/menu.csv weapons/pylonsWeightSummaryOverload）用的就是这些值。
        """
    svc = for_kind(store, ('pkg', 'unit'), 'loadout_limit')
    rel, t = svc.unit.tree(ch["unit"])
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
        _set_float_checked(ws, f, float(n))
        wrote.append("%s=%d" % (f, n))
    if not wrote:
        raise KeyError("没有要写的挂载重量上限")
    svc.pkg.aces.put(rel, t)
    return {"blk": rel, "wrote": wrote}


@register_kind('payload', groups=('ammo',), needs=('pkg', 'unit'))
def payload(store, ch):
    """飞机/舰船挂载预设：char:wpcost/<unit>/weapons/<preset>。
        改 sum_weapons（每类炸弹/火箭/机炮数量）、weaponmask、totalBombCount、
        totalBombRocketMass、reqModification、value、maxCount。只改已有叶子。"""
    svc = for_kind(store, ('pkg', 'unit'), 'payload')
    wkey = svc.unit.wpcost_key(ch["unit"]) or ch.get("wpcostKey")
    if not wkey:
        raise KeyError("wpcost 里没有这台载具")
    wc = svc.pkg.char.load(W.WPC)
    u = W.first(wc, wkey)
    ws = W.first(u, "weapons")
    e = W.first(ws, ch["preset"]) if isinstance(ws, dict) else None
    if not isinstance(e, dict):
        raise KeyError(f"wpcost/{wkey}/weapons 里没有预设 {ch['preset']}")
    for f in ("weaponmask", "totalBombCount", "totalBombRocketMass",
              "totalNapalmBombMass", "value", "maxCount"):
        if ch.get(f) not in (None, ""):
            _set_int_checked(e, f, int(float(ch[f])))
    if ch.get("mass_per_sec") not in (None, ""):
        _set_float_checked(e, "mass_per_sec", float(ch["mass_per_sec"]))
    if ch.get("reqModification") not in (None, ""):
        _set_str_checked(e, "reqModification", ch["reqModification"])
    sw = W.first(e, "sum_weapons")
    if isinstance(sw, dict) and ch.get("sum_weapons"):
        for gun_key, val in ch["sum_weapons"].items():
            if W.first(sw, gun_key) is not None:
                _set_int_checked(sw, gun_key, int(float(val)))
    svc.pkg.char.put(W.WPC, wc)
    return {"wpcost": wkey, "preset": ch["preset"]}
