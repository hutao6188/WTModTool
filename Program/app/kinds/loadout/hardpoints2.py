# -*- coding: utf-8 -*-
"""app/kinds/loadout/hardpoints2.py —— A1 机械拆分（kind 函数体逐字符未改）。"""

from ...registry import register_kind
from ...services import for_kind
from ...core import (_set_bool_checked, _set_str_checked)  # task-16：字段写入过 schema 校验
from ...core import (
    Int, Name, PRESET_IMAGE, W, _PRESET_STRIP, _ammo_key_from_blk, _preset_ammo_masks,
    _preset_base_mask, _preset_blk_dir, _preset_default_group, _preset_empty_tree,
    _preset_entries, _preset_entry_by_name, _preset_is_group, _preset_mask_of,
    _preset_new_sum_weapons, _preset_new_weapon, _preset_slot_valid, _preset_validate_name,
    _preset_weapon_match, _preset_weapon_template, copy, note, wpcost_weapon_key,
)


@register_kind('hardpoint_set_emitter', groups=('ammo',), needs=('pkg', 'unit'))
def hardpoint_set_emitter(store, ch):
    """把某挂点某预设的 Weapon.emitter 改成指定节点（修「AAM 挂到火箭巢/副油箱」这类兜底写错的 emitter）。

    fix336：可选 `iconType` —— 同一入口改该预设的 iconType（UI 的「发射节点/图标」编辑入口；
    只改一个时另一个可省略）。emitter 只能落到该挂点模型里真实存在的节点（由调用方/前端校验）。
    """
    svc = for_kind(store, ('pkg', 'unit'), 'hardpoint_set_emitter')
    unit = ch["unit"]
    slot_index = ch.get("slotIndex")
    preset_name = str(ch.get("preset") or "").strip()
    emitter = str(ch.get("emitter") or "").strip()
    icon_type = str(ch.get("iconType") or "").strip()
    if slot_index is None or not preset_name or (not emitter and not icon_type):
        raise KeyError("缺 slotIndex / preset / emitter（或 iconType）")
    try:
        slot_index = int(round(float(slot_index)))
    except Exception:
        raise ValueError("slotIndex 不是数字：%r" % (slot_index,))
    urel, _utree = svc.unit.tree(unit)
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
                        if emitter:
                            _set_str_checked(w, "emitter", emitter)
                            done = True
                if icon_type:
                    _set_str_checked(pr, "iconType", icon_type)
                    done = True
    if not done:
        raise KeyError("挂点 %s 上没有预设 %s（或没有 Weapon 节点）" % (slot_index, preset_name))
    svc.pkg.aces.put(urel, tree)
    return {"unit": unit, "slot": slot_index, "preset": preset_name, "emitter": emitter,
            "iconType": icon_type, "done": done}


@register_kind('hardpoint_fix_jettison', groups=('ammo',), needs=('pkg', 'unit'))
def hardpoint_fix_jettison(store, ch):
    """一键修复：给本机缺 external/separate 的挂载（炸弹/火箭/导弹/容器）补上可抛标记。

    覆盖 WeaponSlots/*/WeaponPreset/Weapon 与旧格式 weapon_presets 引用的预设文件。
    返回 fixed 清单（slot/preset/blk/原标记），供前端展示。
    """
    svc = for_kind(store, ('pkg', 'unit'), 'hardpoint_fix_jettison')
    unit = ch['unit']
    urel, utree = svc.unit.tree(unit)
    tree = W.copy.deepcopy(utree)
    fixed = []

    def is_ordnance(blk):
        b = str(blk or '').lower()
        return ('/bombguns/' in b or '/rocketguns/' in b or '/containers/' in b
                or 'countermeasures' in b)

    def fix_weapons(container, label):
        for w in W.all_of(container, 'Weapon'):
            if not isinstance(w, dict):
                continue
            b = str(W.gvt(w, 'blk') or '')
            if not is_ordnance(b):
                continue
            ext = bool(W.gv(w, 'external'))
            sep = bool(W.gv(w, 'separate'))
            if ext and sep:
                continue
            _set_bool_checked(w, 'external', True)
            _set_bool_checked(w, 'separate', True)
            fixed.append({'where': label, 'blk': b.rsplit('/', 1)[-1],
                          'hadExternal': ext, 'hadSeparate': sep})

    ws = W.first(tree, 'WeaponSlots')
    if isinstance(ws, dict):
        for si, slot in enumerate(W.all_of(ws, 'WeaponSlot')):
            for pr in W.all_of(slot, 'WeaponPreset'):
                if isinstance(pr, dict):
                    fix_weapons(pr, 'slot%s/%s' % (
                        W.num_plain(W.gv(slot, 'index')), W.gvt(pr, 'name')))
    wps = W.first(tree, 'weapon_presets')
    if isinstance(wps, dict):
        for pr in W.all_of(wps, 'preset'):
            b = W.gvt(pr, 'blk')
            rel = svc.pkg.aces.resolve(b) if b else None
            if not rel:
                continue
            ptree = svc.pkg.aces.load(rel)
            if not isinstance(ptree, dict):
                continue
            ptree = W.copy.deepcopy(ptree)
            before = len(fixed)
            fix_weapons(ptree, 'preset:' + str(W.gvt(pr, 'name')))
            if len(fixed) > before:
                svc.pkg.aces.put(rel, ptree)
    svc.pkg.aces.put(urel, tree)
    return {'unit': unit, 'count': len(fixed), 'fixed': fixed,
            'note': ('已补 %d 处可抛标记（external/separate）' % len(fixed)) if fixed
                    else '该机没有缺可抛标记的挂载'}
