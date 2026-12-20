# -*- coding: utf-8 -*-
"""fix352 自测：2/3 层套娃容器显示（追到最内层真实弹药 + totalBullets 连乘 + cnName ×总数）.

boot Store 内存（不写盘）。若 F: 里没有 2/3 层太空飞鼠套娃预设则跳过动态断言。
用法：runtime\\python\\python.exe selftest_fix352.py
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wtlib as W
import server

FAIL = []


def chk(name, cond, detail=""):
    print(("  [OK]   " if cond else "  [FAIL] ") + name + ((" — " + str(detail)) if detail not in ("", None) else ""))
    if not cond:
        FAIL.append(name)


def main():
    root = Path(__file__).resolve().parent
    m = (root / "app/store/links/mounts.py").read_text(encoding="utf-8")
    js = (root / "web/js/pages/air-hardpoints.js").read_text(encoding="utf-8")
    chk("mounts：fix352 深层 target 解析 + totalBullets + cnName 用 _tot",
        "fix352" in m and "totalBullets" in m and "container_target(_g2" in m
        and "_tot = total_bullets if total_bullets else n_bullets" in m)
    chk("JS hpAmmoCount 优先用 totalBullets", "it.totalBullets!=null? Number(it.totalBullets)" in js)

    st = server.Store()
    st.boot()
    if not st.ready:
        print("Store 未就绪"); return 1
    U = "ef_2000_block_10"
    try:
        rel = st.unit_rel(U)
        rel = rel[1] if isinstance(rel, (tuple, list)) else rel
        if not rel:
            print("  (skip: 没找到 EF2000)"); print("====", "全部通过" if not FAIL else FAIL, "===="); return 0
        ut = st.aces.load(rel)
        names = [str(W.gvt(p, "name")) for p in (W.all_of(W.first(ut, "weapon_presets"), "preset") or [])] if isinstance(W.first(ut, "weapon_presets"), dict) else []
        if "preset_ffar_120d_3" not in names:
            print("  (skip 动态：F: 里还没有 3 层太空飞鼠套娃预设)")
        else:
            it = st._hardpoint_item("gamedata/weapons/containers/preset_ffar_120d_2_s1.blk", None)
            chk("2 层容器项：totalBullets=361、cnName 含 AIM-120D ×361、category=missile_aam",
                it.get("totalBullets") == 361 and "AIM-120D" in (it.get("cnName") or "") and "361" in (it.get("cnName") or "")
                and it.get("category") == "missile_aam", (it.get("totalBullets"), it.get("cnName"), it.get("category")))
            it3 = st._hardpoint_item("gamedata/weapons/containers/preset_ffar_120d_3_s1.blk", None)
            chk("3 层容器项：totalBullets=6859、cnName 含 ×6859",
                it3.get("totalBullets") == 6859 and "6859" in (it3.get("cnName") or ""), (it3.get("totalBullets"), it3.get("cnName")))
            it1 = st._hardpoint_item("gamedata/weapons/containers/preset_ffar_120d_s1.blk", None)
            chk("1 层容器项：totalBullets=19、containerBullets=19",
                it1.get("totalBullets") == 19 and it1.get("containerBullets") == 19, (it1.get("totalBullets"), it1.get("containerBullets")))
    except Exception as e:
        chk("动态断言异常：" + repr(e)[:120], False)

    print("\n====", "全部通过" if not FAIL else ("失败 %d: %s" % (len(FAIL), FAIL)), "====")
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
