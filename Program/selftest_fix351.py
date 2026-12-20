# -*- coding: utf-8 -*-
"""fix351 自测：挂载矩阵 ＋1/－1 → 每挂架备弹 ±1（pylon_bullets_delta），不新增挂架 / 不动 sum_weapons.

在 boot 的 Store 内存里跑（不装机、不写盘、不写草稿）。
用法：runtime\\python\\python.exe selftest_fix351.py
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wtlib as W
import server

FAIL = []
U = "su_30sm"
KH = "gamedata/weapons/rocketGuns/su_kh_38ml.blk"
POD = "gamedata/weapons/containers/b8m_s8ko.blk"


def chk(name, cond, detail=""):
    print(("  [OK]   " if cond else "  [FAIL] ") + name + ((" — " + str(detail)) if detail not in ("", None) else ""))
    if not cond:
        FAIL.append(name)


def unit_tree(st):
    rr = st.unit_rel(U)
    return st.aces.load(rr[1] if isinstance(rr, (tuple, list)) else rr)


def weapon_bullets(st, slot_idx, preset_name, blk):
    t = unit_tree(st)
    ws = W.first(t, "WeaponSlots")
    for s in W.all_of(ws, "WeaponSlot"):
        if W.num_plain(W.gv(s, "index")) != slot_idx:
            continue
        for p in W.all_of(s, "WeaponPreset"):
            if W.gvt(p, "name") != preset_name:
                continue
            for w in W.all_of(p, "Weapon"):
                if isinstance(w, dict) and (W.gvt(w, "blk") or "").endswith(blk.rsplit("/", 1)[-1]):
                    if W.gv(w, "bullets") is not None:
                        return int(W.num_plain(W.gv(w, "bullets")))
    return None


def sum_weapons(st, group, key):
    wc = st.char.load(W.WPC)
    u = W.first(wc, st.wpcost_key(U))
    ws = W.first(u, "weapons")
    e = W.first(ws, group)
    sw = W.first(e, "sum_weapons")
    return int(W.num_plain(W.gv(sw, key)) or 0)


def main():
    st = server.Store()
    st.boot()
    if not st.ready:
        print("Store 未就绪")
        return 1

    b0 = weapon_bullets(st, 3, "kh_38_slot3", KH)
    s0 = sum_weapons(st, "su_30sm_kh_38l", "rocketguns_su_kh_38ml")
    chk("初始：kh_38_slot3 每挂架备弹=1、sum_weapons=5（挂点件数）", b0 == 1 and s0 == 5, (b0, s0))

    ch = {"kind": "pylon_bullets_delta", "unit": U, "slotIndex": 3, "preset": "kh_38_slot3", "blk": KH, "delta": 1}
    r = st._apply_one("pylon_bullets_delta", ch)
    chk("+1：bullets 1→2、mode=weapon_bullets、count=2", r.get("bullets") == 2 and r.get("count") == 2
        and r.get("mode") == "weapon_bullets", r)
    chk("+1 后树里 Weapon.bullets=2", weapon_bullets(st, 3, "kh_38_slot3", KH) == 2)
    chk("+1 不动 sum_weapons（仍 5，不新增挂点/挂架）", sum_weapons(st, "su_30sm_kh_38l", "rocketguns_su_kh_38ml") == 5)

    ch2 = dict(ch); ch2["delta"] = -1
    r2 = st._apply_one("pylon_bullets_delta", ch2)
    chk("-1：回 1", r2.get("bullets") == 1 and weapon_bullets(st, 3, "kh_38_slot3", KH) == 1, r2)
    try:
        st._apply_one("pylon_bullets_delta", ch2)
        chk("备弹=1 再 -1 → 拒绝", False)
    except Exception as e:
        chk("备弹=1 再 -1 → 拒绝（已是 1）", "已是 1" in str(e), str(e)[:80])

    # 容器（火箭巢）：Weapon 无 bullets → 改容器 blk 顶层 bullets（走 set_container_bullets）
    ct = st.aces.load(st.aces.resolve(POD))
    c0 = int(W.num_plain(W.gv(ct, "bullets")) or 0)
    ch3 = {"kind": "pylon_bullets_delta", "unit": U, "slotIndex": 3, "preset": "s_8ko_slot3", "blk": POD, "delta": 1}
    r3 = st._apply_one("pylon_bullets_delta", ch3)
    ct2 = st.aces.load(st.aces.resolve(POD))
    chk("容器 +1：容器 bullets %d→%d、mode=container_bullets、同步 amountPerTier" % (c0, c0 + 1),
        r3.get("bullets") == c0 + 1 and r3.get("mode") == "container_bullets"
        and int(W.num_plain(W.gv(ct2, "amountPerTier")) or 0) == c0 + 1, r3)
    ch4 = dict(ch3); ch4["delta"] = -1
    r4 = st._apply_one("pylon_bullets_delta", ch4)
    chk("容器 -1：回 %d" % c0, r4.get("bullets") == c0, r4)

    # 容器条目带 containerBullets（前端显示用）
    it = st._hardpoint_item(POD, None)
    chk("_hardpoint_item(容器) 带 containerBullets == %d" % c0, it.get("containerBullets") == c0, it.get("containerBullets"))
    it2 = st._hardpoint_item(KH, 1)
    chk("_hardpoint_item(单体) bullets=1、containerBullets=None", it2.get("bullets") == 1 and it2.get("containerBullets") is None)

    root = Path(__file__).resolve().parent
    wp = (root / "app/kinds/ammo/weapons.py").read_text(encoding="utf-8")
    chk("weapons.py 注册 pylon_bullets_delta", "register_kind('pylon_bullets_delta'" in wp)
    chk("mounts.py 带 containerBullets", "containerBullets" in (root / "app/store/links/mounts.py").read_text(encoding="utf-8"))
    js = (root / "web/js/pages/air-hardpoints.js").read_text(encoding="utf-8")
    chk("JS：hpAmmoCount + data-hp-ammo-minus + pylon_bullets_delta",
        "hpAmmoCount" in js and "data-hp-ammo-minus" in js and js.count("pylon_bullets_delta") >= 4)

    print("\n====", "全部通过" if not FAIL else ("失败 %d: %s" % (len(FAIL), FAIL)), "====")
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
