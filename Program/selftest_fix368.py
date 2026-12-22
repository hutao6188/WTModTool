# -*- coding: utf-8 -*-
"""fix368 自测：装甲质量(质量 field) → 写 genericArmorQuality + cumulativeArmorQuality（游戏真读的）

背景：80 台坦克 6092 块装甲里 0 块有 armorQuality（这版游戏不读）；真有的是
genericArmorQuality(81) / cumulativeArmorQuality(128) / armorEffectiveThicknessMax(148)。
用法：runtime\\python\\python.exe selftest_fix368.py（内存验证，不写盘）
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wtlib as W

FAIL = []
UNIT = "germ_pzkpfw_vi_ausf_b_tiger_iip"
GRP = "hull"
PART = "superstructure_front_dm"


def chk(name, cond, detail=""):
    print(("  [OK]   " if cond else "  [FAIL] ") + name + ((" — " + str(detail)) if detail not in ("", None) else ""))
    if not cond:
        FAIL.append(name)


def main():
    root = Path(__file__).resolve().parent
    s = (root / "app/kinds/armor.py").read_text(encoding="utf-8")
    chk("armor kind: quality → genericArmorQuality + cumulativeArmorQuality",
        '_set_float_checked(p, "genericArmorQuality", _qv)' in s
        and '_set_float_checked(p, "cumulativeArmorQuality", _qv)' in s)
    chk("armor kind 不再把 quality 映射到 armorQuality",
        '("quality", "armorQuality")' not in s)
    t = (root / "wtlib.py").read_text(encoding="utf-8")
    chk("armor_parts: 读质量优先 genericArmorQuality → cumulativeArmorQuality → armorQuality",
        'qu = own.get("genericArmorQuality", pdef.get("genericArmorQuality"))' in t)

    import server
    st = server.Store(); st.boot()
    if not st.ready:
        print("Store 未就绪"); return 1
    kind, rel = st.unit_rel(UNIT)
    chk("定位到虎王(P) blk", bool(rel), rel)
    t0 = st.aces.load(rel)
    d0 = W.first(t0, "DamageParts")
    p0 = W.first(W.first(d0, GRP), PART)
    before = {k: W.num_plain(W.gv(p0, k)) for k in ("armorThickness", "armorQuality", "genericArmorQuality", "cumulativeArmorQuality")}
    print("   before:", before)

    st._apply_one("armor", {"unit": UNIT, "items": [{"group": GRP, "name": PART, "quality": "20"}]})
    t1 = st.aces.load(rel)
    p1 = W.first(W.first(W.first(t1, "DamageParts"), GRP), PART)
    vals = {k: W.num_plain(W.gv(p1, k)) for k in ("armorThickness", "armorQuality", "genericArmorQuality", "cumulativeArmorQuality")}
    print("   after: ", vals)
    chk("quality 20 → genericArmorQuality == 20", vals.get("genericArmorQuality") == 20, vals.get("genericArmorQuality"))
    chk("quality 20 → cumulativeArmorQuality == 20", vals.get("cumulativeArmorQuality") == 20, vals.get("cumulativeArmorQuality"))
    chk("没有再写 armorQuality（保持原值）", vals.get("armorQuality") == before.get("armorQuality"), vals.get("armorQuality"))

    # reader：armor_parts 的 quality 应显示 20（KE 优先，不被旧 armorQuality 10 盖住）
    top, groups, parts = W.armor_parts(t1, kind="tank")
    row = next((x for x in parts if x.get("group") == GRP and x.get("name") == PART), None)
    chk("armor_parts 行 quality == 20（KE 读到了）", row is not None and row.get("quality") == 20, row.get("quality") if row else None)
    if row is not None:
        chk("有效抗穿 = 厚度 1500 × 质量 20 = 30000", (row.get("thickness") or 0) * (row.get("quality") or 0) == 30000,
            (row.get("thickness"), row.get("quality")))

    print("\n====", "全部通过" if not FAIL else ("失败 %d: %s" % (len(FAIL), FAIL)), "====")
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
