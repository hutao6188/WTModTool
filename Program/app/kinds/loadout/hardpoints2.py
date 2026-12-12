# -*- coding: utf-8 -*-
"""app/kinds/loadout/hardpoints2.py —— A1 机械拆分（kind 函数体逐字符未改）。"""

from ...registry import register_kind
from ...services import for_kind
from ...core import (_set_str_checked)  # task-16：字段写入过 schema 校验
from ...core import (
    Int, Name, PRESET_IMAGE, W, _PRESET_STRIP, _ammo_key_from_blk, _preset_ammo_masks,
    _preset_base_mask, _preset_blk_dir, _preset_default_group, _preset_empty_tree,
    _preset_entries, _preset_entry_by_name, _preset_is_group, _preset_mask_of,
    _preset_new_sum_weapons, _preset_new_weapon, _preset_slot_valid, _preset_validate_name,
    _preset_weapon_match, _preset_weapon_template, copy, note, wpcost_weapon_key,
)


@register_kind('hardpoint_set_emitter', groups=('ammo',), needs=('pkg', 'unit'))
def hardpoint_set_emitter(store, ch):
    """把某挂点某预设的 Weapon.emitter 改成指定节点（修「AAM 挂到火箭巢/副油箱」这类兜底写错的 emitter）。"""
    svc = for_kind(store, ('pkg', 'unit'), 'hardpoint_set_emitter')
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
                        _set_str_checked(w, "emitter", emitter)
                        done = True
    if not done:
        raise KeyError("挂点 %s 上没有预设 %s（或没有 Weapon 节点）" % (slot_index, preset_name))
    svc.pkg.aces.put(urel, tree)
    return {"unit": unit, "slot": slot_index, "preset": preset_name, "emitter": emitter, "done": done}
