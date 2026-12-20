# -*- coding: utf-8 -*-
"""fix345 自测：1.4 UI 小项（挂载矩阵叠放图标+数量角标 / 灰格 toast / foldHints 豁免 details.fold）.

纯静态（不启浏览器/HTTP）。用法：runtime\\python\\python.exe selftest_fix345.py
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
    hp = (root / "web/js/pages/air-hardpoints.js").read_text(encoding="utf-8")
    mainjs = (root / "web/js/legacy/03-app-main.js").read_text(encoding="utf-8")
    idx = (root / "web/index.html").read_text(encoding="utf-8")

    chk("灰格带 data-hp-gray + title", 'data-hp-gray title="该位置没有挂点"' in hp)
    chk("灰格点击 → toast 该位置没有挂点", ".hp-mx-gray').forEach(td=>td.addEventListener('click',()=>{ toast('该位置没有挂点'" in hp)
    chk("叠放：uniq + hp-mx-stack + hp-mx-icons", "const uniq=Array.from(new Set((a&&a.blks)||[]))" in hp and "hp-mx-stack" in hp and "hp-mx-icons" in hp)
    chk("数量角标 hp-mx-count", 'hp-mx-count' in hp and '${n>1?`<span class="hp-mx-count">${n}</span>`:\'\'}' in hp)
    chk("单弹药仍走单图标 iconHtml 分支", 'hpItemIcon(HP_INFO[b],b)' in hp and 'hpItemIcon(it,blk)' in hp)
    chk("CSS：.hp-mx-count + .hp-mx-stack 规则在 index.html", ".hp-mx .hp-mx-count{" in idx and ".hp-mx .hp-mx-stack img{" in idx)
    chk("foldHints 豁免 details.fold", "if(el.closest('details.fold')) return;" in mainjs)
    chk("foldHints 原有豁免仍在（.q-help / td,th,form / id）",
        "if(el.closest('.q-help')) return;" in mainjs and "if(el.closest('td,th,form')) return;" in mainjs)

    print("\n====", "全部通过" if not FAIL else ("失败 %d: %s" % (len(FAIL), FAIL)), "====")
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
