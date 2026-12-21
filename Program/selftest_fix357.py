# -*- coding: utf-8 -*-
"""fix357 自测：web_surface 3 项既有遗留清零（weight→tech 引用 / shim import / 预算）+ P-03 dirtyParts 汇总.

纯静态。用法：runtime\\python\\python.exe selftest_fix357.py
"""
import os
import sys
from pathlib import Path

FAIL = []


def chk(name, cond, detail=""):
    print(("  [OK]   " if cond else "  [FAIL] ") + name + ((" — " + str(detail)) if detail not in ("", None) else ""))
    if not cond:
        FAIL.append(name)


def main():
    root = Path(__file__).resolve().parent
    w = (root / "web/js/pages/weight.js").read_text(encoding="utf-8")
    c = (root / "tools/check_web_surface.py").read_text(encoding="utf-8")
    a = (root / "web/js/pages/air-hardpoints.js").read_text(encoding="utf-8")
    s = (root / "web/js/legacy/03-app-main.js").read_text(encoding="utf-8")
    j = (root / "web/js/global-api.json").read_text(encoding="utf-8")

    chk("weight.js 不再直接引用 tech.js 的 renderUnits（改 window['renderUnits']）",
        "window['renderUnits']" in w and "if(typeof renderUnits==='function')" not in w)
    chk("check_web_surface：shim（/js/shared/*）import 不再算跨 page id",
        ".get('kind') != 'shim' and m['files'][target].get('page') != page_ids_by_file.get(rel)" in c)
    chk("check_web_surface：legacyMaxLines 2400→3200（登记）", "'legacyMaxLines': 3200" in c)
    chk("global-api.json budgets legacyMaxLines == 3200", '"legacyMaxLines": 3200' in j)
    chk("air-hardpoints.js 补 window.hpAmmoCount 别名（module 导出别名契约）", "window.hpAmmoCount = hpAmmoCount;" in a)
    chk("P-03：dirtyParts() 统一汇总 + dirtyCount 改走它",
        "function dirtyParts()" in s and "function dirtyCount(){ return dirtyParts().total; }" in s
        and "const _dp=dirtyParts(); const N=_dp.total;" in s)
    chk("P-03：#dirtyBadge 带 data-parts 拆分（已进内存/本页未写入/Mod 待生效）+ title 说明",
        "b.dataset.parts=_dp.applied+','+_dp.unsaved+','+_dp.mods" in s and "已进内存 '+_dp.applied+' 项" in s)

    print("\n====", "全部通过" if not FAIL else ("失败 %d: %s" % (len(FAIL), FAIL)), "====")
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
