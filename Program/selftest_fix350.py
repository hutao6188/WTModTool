# -*- coding: utf-8 -*-
"""fix350 自测：挂载矩阵/展开视图的「枚数」改读 wpcost sum_weapons（+1/-1 后界面能看出变化）.

纯静态（不启浏览器/HTTP）。用法：runtime\\python\\python.exe selftest_fix350.py
"""
import os
import sys
import json
from pathlib import Path

FAIL = []


def chk(name, cond, detail=""):
    print(("  [OK]   " if cond else "  [FAIL] ") + name + ((" — " + str(detail)) if detail not in ("", None) else ""))
    if not cond:
        FAIL.append(name)


def main():
    root = Path(__file__).resolve().parent
    s = (root / "web/js/pages/air-hardpoints.js").read_text(encoding="utf-8")

    chk("hpSwCount 助手存在（weaponPresets[group].sum_weapons 反查）",
        "function hpSwCount(WP, group, blk)" in s and "g.sum_weapons" in s and "l.endsWith('_'+base)" in s)
    chk("矩阵里枚数改读 hpSwCount(WP, p.name, blk)", "const _swc=hpSwCount(WP, p.name, blk);" in s
        and "const n=(_swc!=null)?_swc:" in s)
    chk("展开视图里枚数改读 hpSwCount(WP, preset.name, blk)", "const _swc=WP?hpSwCount(WP, preset.name, blk):null;" in s)
    chk("hpMatrixHtml 取 m.weaponPresets 并传给 hpMatrixExpHtml", "const WP=m.weaponPresets||{};" in s
        and "hpMatrixExpHtml(p,meta,WP)" in s and "hpMatrixExpHtml(preset, meta, WP)" in s)
    chk("hpSwCount 容错：空/异常返回 null", "return null;" in s and "catch(_e){ return null; }" in s)
    chk("data-hp-n / hover-card 仍用 n（会展示 ×count）", 'data-hp-n="${n}"' in s and "hpItemCardHtml(HP_INFO[blk],blk,n)" in s)
    chk("+1/-1 仍调 preset_group_set_ammo delta", "kind:'preset_group_set_ammo'" in s and "data-hp-add-more" in s and "data-hp-set-ammo" in s)

    doc = json.loads((root / "data/field-glossary.json").read_text(encoding="utf-8"))
    chk("glossary 数据未受影响", isinstance(doc.get("entries"), list) and len(doc["entries"]) > 50)

    print("\n====", "全部通过" if not FAIL else ("失败 %d: %s" % (len(FAIL), FAIL)), "====")
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
