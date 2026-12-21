# -*- coding: utf-8 -*-
"""fix356 自测：P-01 跨页联动（_STALE_LINKS + 切页签 refetch） + P-09 按钮 busy 统一（setBtnBusy）.

纯静态。用法：runtime\\python\\python.exe selftest_fix356.py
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

    chk("P-01：LINK_GROUP_TABS / _STALE_LINKS / _staleLinksForTab / _refreshStaleLinks 存在",
        "LINK_GROUP_TABS=" in s and "const _STALE_LINKS=new Set();" in s
        and "function _staleLinksForTab(t)" in s and "function _refreshStaleLinks()" in s)
    chk("P-01：afterSave 对非当前页签组记 stale（_STALE_LINKS.add(g)）",
        "_STALE_LINKS.add(g)" in s and "const onCur=(ts===null)||((ts||[]).indexOf(tab)>=0);" in s)
    chk("P-01：两个切页签入口都调 _refreshStaleLinks（+定义 = 3 次）", s.count("_refreshStaleLinks()") >= 3, s.count("_refreshStaleLinks()"))
    chk("P-01：openUnit 开头清 _STALE_LINKS", "  try{ _STALE_LINKS.clear(); }catch(e){}\n  const mySeq=++_openSeq;" in s)
    chk("P-01：_refreshStaleLinks 内 refetchData().then(renderTab)", "refetchData().then(()=>{ try{ renderTab(); updateCrumbs(); }catch(e){} })" in s)

    chk("P-09：setBtnBusy 定义（busyOld/data-busy/aria-busy 还原）",
        "function setBtnBusy(btn,on,text){" in s and "btn.dataset.busyOld=btn.textContent" in s
        and "btn.setAttribute('aria-busy','true')" in s)
    chk("P-09：#btnInstall 采用 setBtnBusy（busy + finally 还原，不再硬编正文）",
        "setBtnBusy(btn,true,'安装中…')" in s and "setBtnBusy(btn,false);" in s
        and "btn.disabled=false; btn.textContent='保存并安装到游戏';" not in s)
    chk("P-09：CSS button[data-busy] 统一（index.html）", "button[data-busy]{cursor:progress;opacity:.72}" in h)

    print("\n====", "全部通过" if not FAIL else ("失败 %d: %s" % (len(FAIL), FAIL)), "====")
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
