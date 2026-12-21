# -*- coding: utf-8 -*-
"""fix355 自测：UI 交互第二批（toast 队列 / clDlg+cmpBig 焦点圈定 / saveErrBar 令牌 / 缓存失效集中 / surface BOM）.

纯静态（不启浏览器/HTTP）。用法：runtime\\python\\python.exe selftest_fix355.py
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
    s = (root / "web/js/legacy/03-app-main.js").read_text(encoding="utf-8")
    h = (root / "web/index.html").read_text(encoding="utf-8")
    t = (root / "tools/check_web_surface.py").read_text(encoding="utf-8")

    chk("toast 队列：_TOAST_Q / _toastNext / 错误插队", "_TOAST_Q" in s and "function _toastNext()" in s
        and "_TOAST_Q.unshift(it)" in s and "it.isErr?'alert':'status'" in s)
    chk("toast 不再单例覆盖（旧 setTimeout 行已无）", "clearTimeout(t._h);t._h=setTimeout(()=>t.style.display='none',ms)}" not in s)
    chk("二级层焦点圈定：clDlg + cmpBigMask observer + Tab 循环",
        "clDlg（更新日志详情）与 .cmp-big-dlg（3D 放大层）焦点圈定" in s and "cmpBigMask" in s
        and "attributeFilter:['hidden']" in s and "clPrev" in s and "bigPrev" in s)
    chk("saveErrBar 走 CSS 令牌（无内联 style.cssText）",
        "#saveErrBar{" in h and "var(--color-status-danger" in h and "b.style.cssText='position:fixed;left:50%;transform:translateX(-50%);bottom:44px;z-index:100001;'" not in s
        and 'id="saveErrMsg" style=' not in s)
    chk("缓存失效集中 invalidateClientCaches + 4 处调用",
        "function invalidateClientCaches(why)" in s and s.count("invalidateClientCaches(") >= 4
        and "'pending-change'" in s and "'installed'" in s and "'factory-reset'" in s)
    chk("check_web_surface read() 使用 utf-8-sig", "decode('utf-8-sig')" in t)

    print("\n====", "全部通过" if not FAIL else ("失败 %d: %s" % (len(FAIL), FAIL)), "====")
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
