# -*- coding: utf-8 -*-
"""fix358 自测：3.9.8→3.9.10 版本 + 颜色/间距 token 化（--viz-* / --sp-*）.

纯静态。用法：runtime\\python\\python.exe selftest_fix358.py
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
    w = (root / "wtlib.py").read_text(encoding="utf-8")
    js_files = [p for p in (root / "web/js").rglob("*.js") if "i18n" not in p.as_posix()]

    chk("版本 3.9.10：wtlib TOOL_VERSION + badge + __WTV", 'TOOL_VERSION = "3.9.10"' in w
        and '<span class="badge">v3.9.10</span>' in h and "v3.9.10" in (root / "web/js/legacy/01-boot-version-errbar.js").read_text(encoding="utf-8"))
    chk("index.html ?v=3.9.10 且无 ?v=3.9.8 残留", "?v=3.9.10" in h and "?v=3.9.8" not in h)
    chk("changelog：30 页 + v3.9.10 页 + 仅 1 个「最新」",
        (root / "web/js/pages/changelog.js").read_text(encoding="utf-8").count("{v:'v") == 30
        and "v3.9.10" in (root / "web/js/pages/changelog.js").read_text(encoding="utf-8")
        and (root / "web/js/pages/changelog.js").read_text(encoding="utf-8").count('class="tag ok">最新') == 1)

    chk("--viz-* 色板 token 定义在 :root（14 色）",
        all(x in h for x in ("--viz-blue:#3b82f6", "--viz-orange:#f97316", "--viz-red:#ef4444", "--viz-purple:#a855f7",
                             "--viz-slate:#334155", "--viz-gray:#94a3b8", "--viz-green:#10b981", "--viz-amber:#f59e0b",
                             "--viz-red-deep:#dc2626", "--viz-teal:#51dec5", "--viz-red-soft:#f87171", "--viz-olive:#4d7c0f",
                             "--viz-night:#0f172a", "--viz-white:#ffffff")))
    alljs = "\n".join(p.read_text(encoding="utf-8") for p in js_files)
    left = {hx: len(re.findall(re.escape(hx) + r'(?![0-9a-fA-F])', alljs, re.I))
            for hx in ("#3b82f6", "#f97316", "#ef4444", "#a855f7", "#334155", "#94a3b8", "#10b981", "#f59e0b",
                       "#dc2626", "#51dec5", "#f87171", "#4d7c0f", "#0f172a")}
    chk("JS 中这些 hex 已全部替换为 var(--viz-*)（剩余 0）", sum(left.values()) == 0, left)
    chk("JS 里有 var(--viz-*) 使用（>80 处）", alljs.count("var(--viz-") >= 80, alljs.count("var(--viz-"))
    chk("console.log %c 的 CSS 未 token 化（console 不认 var）", "background:#2b6cb0;color:#fff" in alljs)

    chk("内联 style 间距 token 化：margin/padding/gap 里的 px → var(--sp-N)",
        "margin:var(--sp-2) 0" in alljs and "margin-top:var(--sp-4)" in alljs and alljs.count("var(--sp-") > 150,
        alljs.count("var(--sp-"))

    print("\n====", "全部通过" if not FAIL else ("失败 %d: %s" % (len(FAIL), FAIL)), "====")
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
