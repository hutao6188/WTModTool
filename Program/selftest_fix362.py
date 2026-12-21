# -*- coding: utf-8 -*-
"""fix362 自测：换干扰挂架只换 blk 没功能（只有壳）→ trigger=countermeasures + bullets/bulletsCartridge 等.

boot Store 内存验证（不写盘）。用法：runtime\\python\\python.exe selftest_fix362.py
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wtlib as W
import server
from app.core import wpcost_weapon_key

FAIL = []


def chk(name, cond, detail=""):
    print(("  [OK]   " if cond else "  [FAIL] ") + name + ((" — " + str(detail)) if detail not in ("", None) else ""))
    if not cond:
        FAIL.append(name)


def main():
    root = Path(__file__).resolve().parent
    t = (root / "app/kinds/loadout/hardpoints.py").read_text(encoding="utf-8")
    w = (root / "wtlib.py").read_text(encoding="utf-8")
    chk("weapon_trigger 有 countermeasure / countermeasure_pod → countermeasures 映射",
        '"countermeasure": "countermeasures"' in w and '"countermeasure_pod": "countermeasures"' in w)
    chk("hardpoints._apply_cm_entry 存在 + 在 _swap/add_ammo 里被调用",
        "def _apply_cm_entry(wnode, blk, aces=None):" in t and t.count("_apply_cm_entry(") >= 4)
    chk("CM 条目字段：trigger=countermeasures / bulletsCartridge=1 / external+separate", 'set_str_checked(wnode, "trigger", "countermeasures")' in t)

    st = server.Store()
    st.boot()
    if not st.ready:
        print("Store 未就绪"); return 1

    uid = "f-4f_kws_lv"
    old_blk = "gamedata/weapons/containers/aero_3b_aim9l_i_left_wing_default.blk"
    new_blk = "gamedata/weapons/rocketguns/countermeasure_split_launcher_jet_add_pod.blk"
    # weapon_trigger 直接映射
    try:
        cn = st.aces.resolve(new_blk)
        cm_tree = st.aces.load(cn) if cn else {}
        chk("W.weapon_trigger(干扰吊舱) == countermeasures", W.weapon_trigger(cm_tree, new_blk) == "countermeasures",
            W.weapon_trigger(cm_tree, new_blk))
    except Exception as e:
        chk("W.weapon_trigger(干扰吊舱) == countermeasures", False, repr(e))

    r = st._apply_one("hardpoint_replace", {"unit": uid, "oldBlk": old_blk, "newBlk": new_blk,
                                            "slotIndex": 3, "presetName": "aim_9l_i_default_slot3"})
    chk("hardpoint_replace(aim9l → 干扰吊舱) 成功", bool(r) and (r.get("replaced") or 0) >= 1, str(r)[:200])
    tree = st.aces.load(st.aces.resolve("gamedata/flightmodels/f-4f_kws_lv.blk"))
    ws = W.first(tree, "WeaponSlots")
    hit = None
    for slot in W.all_of(ws, "WeaponSlot"):
        for p in W.all_of(slot, "WeaponPreset"):
            for wn in W.all_of(p, "Weapon"):
                if W.gvt(wn, "blk") == new_blk and str(W.gvt(p, "name")) == "aim_9l_i_default_slot3":
                    hit = wn
    chk("找到被替换后的 Weapon 条目", hit is not None)
    if hit is not None:
        chk("trigger == countermeasures", W.gvt(hit, "trigger") == "countermeasures", W.gvt(hit, "trigger"))
        chk("bullets == 90（取 blk 默认）", W.num_plain(W.gv(hit, "bullets")) == 90, W.num_plain(W.gv(hit, "bullets")))
        chk("bulletsCartridge == 1", W.num_plain(W.gv(hit, "bulletsCartridge")) == 1)
        chk("external/separate 为真", bool(W.gv(hit, "external")) and bool(W.gv(hit, "separate")))
        chk("emitter 保留（非空）", bool((W.gvt(hit, "emitter") or "").strip()), W.gvt(hit, "emitter"))

    wc = st.char.load(W.WPC)
    u = W.first(wc, "f-4f_kws_lv")
    ws2 = W.first(u, "weapons")
    new_key = wpcost_weapon_key(new_blk)
    node = W.first(ws2, new_key) if isinstance(ws2, dict) else None
    chk("wpcost 新弹药条目已建 + hasCountermeasures=true",
        isinstance(node, dict) and bool(W.gv(node, "hasCountermeasures")), new_key)

    print("\n====", "全部通过" if not FAIL else ("失败 %d: %s" % (len(FAIL), FAIL)), "====")
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
