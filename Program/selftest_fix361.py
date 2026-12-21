# -*- coding: utf-8 -*-
"""fix361 自测：飞机「干扰措施」独立页签（从「武器挂载」页拆出）.

纯静态。用法：runtime\\python\\python.exe selftest_fix361.py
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
    main_js = (root / "web/js/legacy/03-app-main.js").read_text(encoding="utf-8")
    air_js = (root / "web/js/pages/air.js").read_text(encoding="utf-8")
    col = (root / "web/js/legacy/06-collect.js").read_text(encoding="utf-8")
    glo = (root / "web/js/shared/glossary.js").read_text(encoding="utf-8")

    chk("KIND_TABS：air + helicopter 都加了 ['air_cm','干扰措施']（在 air_payload 后、air_ammo 前）",
        main_js.count("['air_payload','武器挂载'],['air_cm','干扰措施'],['air_ammo','弹药']") == 2)
    chk("TAB_GROUPS 火力组含 air_cm", "tabs:['ammo','air_ammo','air_payload','air_cm','ship_weapon','electronics']" in main_js)
    chk("renderTab 路由 air_cm → renderAirCm()", "else if(tab==='air_cm')renderAirCm();" in main_js)
    chk("afterSave cm 处理器覆盖 air_cm", "else if(tab==='air_cm') renderAirCm();" in main_js)
    chk("LINK_GROUP_TABS cm → ['air_payload','air_cm']", "cm:['air_payload','air_cm']" in main_js)
    chk("06-collect：countermeasure 收集条件含 air_cm", "(tab==='air_cm'&&M)" in col)
    chk("06-collect：air 区块条件含 air_cm", "tab==='air_payload'||tab==='air_cm')&&AIR" in col)
    chk("glossary TAB_DOMAIN 含 air_cm: 'loadout'", "air_cm: 'loadout'" in glo)

    chk("air.js：export renderAirCm + window.renderAirCm 别名", "export function renderAirCm(){" in air_js and "window.renderAirCm = renderAirCm;" in air_js)
    chk("renderAirCm 渲染 countermeasuresHtml(M) 且有独立读数据（干扰措施读取失败 toast）",
        "干扰措施读取失败" in air_js and "countermeasuresHtml(M)" in air_js.split("export function renderAirCm(){")[1].split("export function airSimpleHtml")[0])
    payload_part = air_js.split("export function renderAirPayload(){")[1].split("export function renderAirCm(){")[0]
    chk("renderAirPayload 不再内嵌 countermeasuresHtml(M)，改为提示去「干扰措施」页签",
        "countermeasuresHtml(M)" not in payload_part and "已独立为「<b>干扰措施</b>」页签" in payload_part)
    chk("air.js 里 countermeasuresHtml 只剩渲染函数定义 + renderAirCm 一处调用", air_js.count("countermeasuresHtml(M)") == 1,
        air_js.count("countermeasuresHtml(M)"))

    print("\n====", "全部通过" if not FAIL else ("失败 %d: %s" % (len(FAIL), FAIL)), "====")
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
