# -*- coding: utf-8 -*-
"""app/kinds/loadout/presets.py —— A1 机械拆分（kind 函数体逐字符未改）。"""

from ...registry import register_kind
from ...services import for_kind
from ... import schema as _schema  # task-20：BLOCK 整块增删统一入口
from ...core import (_set_int_checked, _set_str_checked)  # task-16：字段写入过 schema 校验
from ...core import (
    Int, Name, PRESET_IMAGE, W, _PRESET_STRIP, _ammo_key_from_blk, _preset_ammo_masks,
    _preset_base_mask, _preset_blk_dir, _preset_default_group, _preset_empty_tree,
    _preset_entries, _preset_entry_by_name, _preset_is_group, _preset_mask_of,
    _preset_new_sum_weapons, _preset_new_weapon, _preset_slot_valid, _preset_validate_name,
    _preset_weapon_match, _preset_weapon_template, copy, note, wpcost_weapon_key,
)


@register_kind('preset_group_new', groups=('ammo',), needs=('pkg', 'preset'))
def preset_group_new(store, ch):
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
    svc = for_kind(store, ('pkg', 'preset'), 'preset_group_new')
    unit = ch["unit"]
    wc, key, ws = svc.preset.ctx(unit)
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
    urel, utree, wps = svc.preset.air_ctx(unit)
    if _preset_entry_by_name(utree, name) is not None:
        raise KeyError("blk 的 weapon_presets 里已经有同名编组：%s" % name)
    entries = _preset_entries(utree)
    if not entries:
        raise KeyError("blk 的 weapon_presets 里没有任何 preset 条目，没有可 deepcopy 的模板")
    blk_dir = _preset_blk_dir(utree)
    preset_rel = blk_dir + name + ".blk"
    empty_tree = _preset_empty_tree(svc.pkg.aces, utree)
    # ---- wpcost 节点（空编组：剥掉具体挂载的统计/解锁字段）
    node = copy.deepcopy(W.first(ws, dflt))
    for f in _PRESET_STRIP:
        node.pop(Name.of(f), None)
    if isinstance(W.first(node, "sum_weapons"), dict):
        node.pop(Name.of("sum_weapons"), None)  # 默认编组可能自带挂载（如 a_10c 副油箱）
    _set_str_checked(node, "image", PRESET_IMAGE)
    base = _preset_base_mask(ws, unit)
    mask = base
    for k in ammos:
        mask |= ammo_masks.get(k, 0)
    _set_int_checked(node, "weaponmask", mask)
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
    _set_str_checked(pnode, "name", name)
    _set_str_checked(pnode, "blk", preset_rel)
    # task-20：weapon_presets 的 preset 条目（重名键 list）增删走 schema.apply_block
    _schema.apply_block(utree, "weapon_presets_entry", True, key_factory=Name.of,
                        select={"preset": name}, create=lambda: pnode)
    if svc.pkg.aces.find(preset_rel):
        svc.pkg.aces.put(preset_rel, empty_tree)        # 同名文件已存在（删了编组又重建）→ 复用成空
    else:
        svc.pkg.aces.put_new(preset_rel, empty_tree)    # put_new 会把成员名规范成小写（游戏按小写查）
    svc.pkg.aces.put(urel, utree)
    ws[Name.of(name)] = [node]
    svc.pkg.char.put(W.WPC, wc)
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


@register_kind('preset_group_remove', groups=('ammo',), needs=('pkg', 'preset'))
def preset_group_remove(store, ch):
    """删掉一个挂载预设编组：blk 的 weapon_presets 条目 + wpcost 的 weapons 节点。

        默认编组不允许删（空挂载基准 + 新建编组的 deepcopy 模板）；两处都找不到不报错、回 note。
        预设文件本身没法从归档里删（只能删本会话 put_new 的新成员），留着无害——
        游戏是按 blk 条目找文件的，没有条目就不会出现。
        """
    svc = for_kind(store, ('pkg', 'preset'), 'preset_group_remove')
    unit = ch["unit"]
    wc, key, ws = svc.preset.ctx(unit)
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
        urel, utree, wps = svc.preset.air_ctx(unit)
        # task-20：删除走 schema.apply_block（按 name 过滤；删空也写回空 list，同原实现）
        if _schema.apply_block(utree, "weapon_presets_entry", False, key_factory=Name.of,
                               select={"preset": name}):
            svc.pkg.aces.put(urel, utree)
            removed_entry = True
    except KeyError:
        utree = None                                 # 没有 weapon_presets 段：只删 wpcost
    if not in_wpcost and not removed_entry:
        return {"removed": False, "name": name, "wpcost": key,
                "note": "blk 和 wpcost 里都没有这个编组（可能已经删掉了）：%s" % name}
    if in_wpcost:
        ws.pop(Name.of(name), None)
        svc.pkg.char.put(W.WPC, wc)
    wrote = []
    if removed_entry:
        wrote.append("blk weapon_presets/%s（已删除）" % name)
    if in_wpcost:
        wrote.append("wpcost weapons/%s（已删除）" % name)
    return {"removed": True, "name": name, "wpcost": key,
            "blkEntryRemoved": removed_entry, "wpcostRemoved": in_wpcost, "wrote": wrote}


@register_kind('preset_group_link', groups=('ammo',), needs=('pkg',))
def preset_group_link(store, ch):
    """把某个挂点上刚挂上的 WeaponPreset 加进指定「预设编组」。

        综合图的行/格子读的是编组定义文件 gamedata/flightModels/weaponPresets/<group>.blk
        里的 Weapon{slot, preset} 列表；只改 wpcost 的 custom_presets 不会生成条目 ——
        所以「加了挂架/弹药但格子里还是空」的根因就在这。
        """
    svc = for_kind(store, ('pkg',), 'preset_group_link')
    group = str(ch.get("group") or "").strip()
    preset_name = str(ch.get("preset") or "").strip()
    slot_index = ch.get("slot")
    if not group or not preset_name:
        raise KeyError("缺 group / preset")
    rel = svc.pkg.aces.resolve("gamedata/flightModels/weaponPresets/%s.blk" % group)
    if not rel:
        raise KeyError("找不到预设编组文件：%s" % group)
    tree = svc.pkg.aces.load(rel)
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
            _set_int_checked(node, "slot", int(slot_index))
        except Exception:
            pass
    _set_str_checked(node, "preset", preset_name)
    key = Name.of("Weapon")
    cur = list(tree.get(key) or [])
    tree[key] = cur + [node]
    svc.pkg.aces.put(rel, tree)
    return {"group": group, "preset": preset_name, "slot": slot_index, "added": True}


@register_kind('preset_group_set_ammo', groups=('ammo',), needs=('pkg', 'preset'))
def preset_group_set_ammo(store, ch):
    """编组里加/删一种弹药：**预设文件写 Weapon{slot,preset}** + wpcost 数量/weaponmask。

        * delta=+1/-1 相对增减；count=绝对值；wpcost 数量减到 0 就删键
        * 预设文件里一个 (slot, preset) 只出现一个 Weapon 块：
          count>0 保证「有且只有一个」；count==0 删掉；delta>1（多联装）也只写一个块
        * slot = WeaponSlot.index，preset = 该挂点下的 WeaponPreset.name；
          该机有 WeaponSlots 时必须能查到这一组合（旧机型没有 WeaponSlots 时跳过校验）
        * 弹药必须在 wpcost weapons 里存在且 isWeaponForCustomSlot=true
        """
    svc = for_kind(store, ('pkg', 'preset'), 'preset_group_set_ammo')
    unit = ch["unit"]
    wc, key, ws = svc.preset.ctx(unit)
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
    urel, utree, wps = svc.preset.air_ctx(unit)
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
    if svc.pkg.aces.find(preset_rel):
        ptree = svc.pkg.aces.load(preset_rel)
        is_new = False
    else:
        ptree = _preset_empty_tree(svc.pkg.aces, utree)
        is_new = True
    wlist = ptree.get(Name.of("Weapon"))
    wlist = list(wlist) if isinstance(wlist, list) else []
    have = any(isinstance(w, dict) and _preset_weapon_match(w, slot, preset) for w in wlist)
    blk_changed = False
    if action == "ensure" and not have:
        tpl = _preset_weapon_template(svc.pkg.aces, utree)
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
            svc.pkg.aces.put_new(preset_rel, ptree)
        else:
            svc.pkg.aces.put(preset_rel, ptree)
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
        _set_int_checked(sw, ammo, target)
    base = _preset_base_mask(ws, unit, exclude=name)
    mask = _preset_mask_of(ws, name, ammo_masks, base)
    _set_int_checked(node, "weaponmask", mask)
    svc.pkg.char.put(W.WPC, wc)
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
