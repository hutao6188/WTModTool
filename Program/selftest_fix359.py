# -*- coding: utf-8 -*-
"""fix359 自测：高频内联 style → utility class（u-*）+ P-03 appliedChanges/MODS_PENDING 唯一写入入口.

纯静态。用法：runtime\\python\\python.exe selftest_fix359.py
"""
import os
import re
import sys
from pathlib import Path

FAIL = []


def chk(name, cond, detail=""):
    print(("  [OK]   " if cond else "  [FAIL] ") + name + ((" — " + str(detail)) if detail not in ("", None) else ""))
    if not cond:
        FAIL.append(name)


def main():
    root = Path(__file__).resolve().parent
    h = (root / "web/index.html").read_text(encoding="utf-8")
    main_js = (root / "web/js/legacy/03-app-main.js").read_text(encoding="utf-8")
    js_files = [p for p in (root / "web/js").rglob("*.js") if "i18n" not in p.as_posix()]
    alljs = "\n".join(p.read_text(encoding="utf-8") for p in js_files)

    classes = ["u-w100", "u-gc-all", "u-my-2", "u-my-1-3", "u-mt-3", "u-mt-4", "u-mt-5", "u-mt-7",
               "u-color-dim", "u-color-warn", "u-color-acc", "u-flex-1", "u-p-5", "u-my-1", "u-mb-4",
               "u-my-3", "u-my-3-1", "u-ml-3", "u-ml-3px", "u-w260", "u-w60", "u-w280"]
    chk("index.html 定义了 22 个 utility class（.u-*，!important）",
        all(("." + c + "{") in h for c in classes) and ".u-w100{width:100%!important}" in h, sum(1 for c in classes if ("." + c + "{") in h))
    chk("JS 里不再有这些 style 原样：width:100% / grid-column:1/-1 / margin:var(--sp-2) 0 …",
        'style="width:100%"' not in alljs and 'style="grid-column:1/-1"' not in alljs
        and 'style="margin:var(--sp-2) 0"' not in alljs and 'style="color:var(--dim)"' not in alljs)
    chk("class=\"u-*\" 应用 ≥ 180 处（含合并 class=\"x u-*\"）", len(re.findall(r'class="[^"]*\bu-[a-z0-9-]+', alljs)) >= 180,
        len(re.findall(r'class="[^"]*\bu-[a-z0-9-]+', alljs)))

    chk("P-03：setApplied/addApplied/setModsPending 定义（03-app-main 顶层）",
        "function setApplied(n){ appliedChanges=Math.max(0,Number(n)||0); }" in main_js
        and "function addApplied(n){ setApplied((appliedChanges||0)+(Number(n)||0)); }" in main_js
        and "function setModsPending(n){ MODS_PENDING=Math.max(0,Number(n)||0); }" in main_js)
    # 直接写入检查：除 03-app-main 声明/helper 行外，全 web/js 不得出现 appliedChanges 的 ++ / += / = 赋值
    bad = []
    for p in js_files:
        for i, l in enumerate(p.read_text(encoding="utf-8").split("\n"), 1):
            if "addApplied" in l or "setApplied" in l or "setModsPending" in l:
                continue
            if re.search(r'appliedChanges\s*(\+\+|--|\+=|-=|=)[^=]', l) and p.name == "03-app-main.js" and ("let appliedChanges=0" in l or "appliedChanges=Math.max(0,Number(n)||0)" in l):
                continue
            if re.search(r'appliedChanges\s*(\+\+|--|\+=|-=|=)[^=]', l) or re.search(r'MODS_PENDING\s*=[^=]', l):
                if "let appliedChanges=0" in l or "let MODS_PENDING=0" in l:
                    continue
                if "appliedChanges=" in l and ("function setApplied" in l or "function addApplied" in l):
                    continue
                if "MODS_PENDING=" in l and "function setModsPending" in l:
                    continue
                bad.append("%s:%d %s" % (p.name, i, l.strip()[:70]))
    chk("除 helper/声明外没有任何地方直接写 appliedChanges / MODS_PENDING", not bad, bad[:6])
    chk("其他文件都改用 addApplied/setModsPending（≥40 处）",
        len(re.findall(r'addApplied\(', alljs)) >= 40 and alljs.count("setModsPending(") >= 3,
        len(re.findall(r'addApplied\(', alljs)))

    print("\n====", "全部通过" if not FAIL else ("失败 %d: %s" % (len(FAIL), FAIL)), "====")
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
