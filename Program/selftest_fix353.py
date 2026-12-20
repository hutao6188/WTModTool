# -*- coding: utf-8 -*-
"""fix353 自测：两栖 / 水上调参（amphibious kind + tank_page.amphibious + 动力页 UI 接线）.

boot Store 内存里跑（不装机、不写盘）。
用法：runtime\\python\\python.exe selftest_fix353.py
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wtlib as W
import server

FAIL = []
U = "cn_ztl_11"


def chk(name, cond, detail=""):
    print(("  [OK]   " if cond else "  [FAIL] ") + name + ((" — " + str(detail)) if detail not in ("", None) else ""))
    if not cond:
        FAIL.append(name)


def main():
    root = Path(__file__).resolve().parent
    eng = (root / "app/kinds/engine.py").read_text(encoding="utf-8")
    pw = (root / "web/js/pages/power.js").read_text(encoding="utf-8")
    col = (root / "web/js/legacy/06-collect.js").read_text(encoding="utf-8")
    chk("engine.py 注册 amphibious kind", "register_kind('amphibious'" in eng and "def amphibious(store, ch)" in eng)
    chk("tank.py 有 _amphibious_info 且 tank_page 带 amphibious", "_amphibious_info" in (root / "app/store/readers/tank.py").read_text(encoding="utf-8"))
    chk("power.js 有 两栖/水上 面板 + data-amph 输入 + 推力倍率按钮",
        "两栖 / 水上推进" in pw and 'data-amph="thrust"' in pw and "data-amph-mul" in pw and "amphAddVolBtn" in pw)
    chk("06-collect.js 有 amphibious 收集器", "kind:'amphibious'" in col and "data-amph-volnew" in col)

    st = server.Store()
    st.boot()
    if not st.ready:
        print("Store 未就绪"); return 1

    page = st.tank_page(U)
    am = page.get("amphibious") or {}
    chk("tank_page(cn_ztl_11).amphibious：has / 2 具 waterJet / 11 个 volume",
        am.get("has") is True and len(am.get("waterJet") or []) == 2 and len(am.get("volumes") or []) == 11,
        (am.get("has"), len(am.get("waterJet") or []), len(am.get("volumes") or [])))
    jets0 = am.get("waterJet") or []
    chk("初始 thrust=30000 ×2、reverseMult=0.2", jets0 and all(j.get("thrust") == 30000 for j in jets0)
        and all(abs((j.get("reverseMult") or 0) - 0.2) < 1e-9 for j in jets0), jets0[:1])

    r = st._apply_one("amphibious", {"unit": U, "thrust": 510000})
    chk("thrust=510000 → 两具都变 510000", r.get("thrust") == [510000, 510000], r.get("thrust"))
    am2 = st._tank_page_impl(U).get("amphibious") or {}
    chk("tank_page 读回 thrust 510000 ×2", [j.get("thrust") for j in am2.get("waterJet") or []] == [510000, 510000])

    r2 = st._apply_one("amphibious", {"unit": U, "addVolumes": [[4.2, 1.5, 1.0, 1.6], [4.2, 1.5, -1.0, 1.6],
                                                                 [-4.6, 1.4, 1.0, 1.0], [-4.6, 1.4, -1.0, 1.0]]})
    chk("addVolumes +4 → volumeCount 11→15", r2.get("volumeCount") == 15, r2.get("volumeCount"))
    v15 = st._tank_page_impl(U).get("amphibious", {}).get("volumes") or []
    chk("追加的 4 个浮箱在列表尾部且数值对（手册：4.2,1.5,±1.0,1.6 / -4.6,1.4,±1.0,1.0）",
        [round(x, 2) for x in v15[-4]] == [4.2, 1.5, 1.0, 1.6] and [round(x, 2) for x in v15[-3]] == [4.2, 1.5, -1.0, 1.6]
        and [round(x, 2) for x in v15[-2]] == [-4.6, 1.4, 1.0, 1.0] and [round(x, 2) for x in v15[-1]] == [-4.6, 1.4, -1.0, 1.0],
        v15[-4:])

    r3 = st._apply_one("amphibious", {"unit": U, "reverseMult": 0.3, "thrust": [520000, 520000]})
    chk("reverseMult + thrust 数组分别改", r3.get("thrust") == [520000, 520000]
        and abs((st._tank_page_impl(U)["amphibious"]["waterJet"][0].get("reverseMult") or 0) - 0.3) < 1e-9)

    try:
        st._apply_one("amphibious", {"unit": "cn_ztz_99a", "thrust": 1})
        chk("非两栖车 → 拒绝（没有 VehiclePhys/floats）", False)
    except Exception as e:
        chk("非两栖车 → 拒绝（没有 VehiclePhys/floats）", "floats" in str(e), str(e)[:80])

    print("\n====", "全部通过" if not FAIL else ("失败 %d: %s" % (len(FAIL), FAIL)), "====")
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
