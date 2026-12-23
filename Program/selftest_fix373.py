# -*- coding: utf-8 -*-
"""fix373 自测：顶栏「🧰 工具箱」按钮 + 原有维护项从「更多」迁移（静态）。"""
import re
import sys
from pathlib import Path

PROG = Path(__file__).resolve().parent
HTML = (PROG / "web" / "index.html").read_text(encoding="utf-8")
JS = (PROG / "web" / "js" / "legacy" / "03-app-main.js").read_text(encoding="utf-8")
FAIL = []


def chk(name, cond, detail=""):
    print(("  [OK]   " if cond else "  [FAIL] ") + name + (" — " + str(detail) if detail != "" else ""))
    if not cond:
        FAIL.append(name)


def ids(block):
    return re.findall(r'id="([^"]+)"', block)


def main():
    tb = HTML[HTML.index('id="toolboxMenu"'):HTML.index('id="moreWrap"')]
    mm = HTML[HTML.index('id="moreMenu"'):HTML.index('id="btnSettings"')]
    tb_ids, mm_ids = ids(tb), ids(mm)

    moved = ["btnGlossary", "btnDup", "fontSel", "btnFixAcl", "btnSyncMods",
             "btnFixCrew", "btnHistBrHdr", "btnRestoreBrHdr"]
    print("\n[A] 顶栏按钮")
    chk("btnToolbox 存在且带动手 aria", 'id="btnToolbox"' in HTML and 'aria-controls="toolboxMenu"' in HTML)
    chk("toolboxMenu 位于 toolboxWrap 与 moreWrap 之间",
        HTML.index('id="toolboxWrap"') < HTML.index('id="toolboxMenu"') < HTML.index('id="moreWrap"'))
    chk("按钮文案是 🧰 工具箱", '🧰 工具箱' in HTML)
    chk("btnMore 仍保留", 'id="btnMore"' in HTML and 'id="moreMenu"' in HTML)
    chk("tools / more 两个按钮都在顶栏 hdr-grp 中",
        HTML.index('id="btnToolbox"') < HTML.index('id="btnMore"') < HTML.index('id="btnTheme"'))

    print("\n[B] 迁移后的菜单内容")
    for i in moved:
        chk("工具箱含 %s（且全页只出现 1 次）" % i, i in tb_ids and HTML.count('id="%s"' % i) == 1)
    chk("更多菜单保留 btnChangelog / btnStop", mm_ids == ["moreMenu", "btnChangelog", "btnStop"], mm_ids)
    chk("迁移项已从更多菜单移除", all(('id="%s"' % i) not in mm for i in moved))
    chk("设置按钮仍 hidden（唯一入口仍在左栏）", 'id="btnSettings" class="ghost" hidden' in HTML)

    print("\n[C] 菜单交互 JS")
    chk("JS 用两套 wrap/btn/menu 数组", "'#toolboxWrap','#btnToolbox','#toolboxMenu'" in JS and "'#moreWrap','#btnMore','#moreMenu'" in JS)
    chk("两个菜单互斥：open 前 closeAll", "const willOpen=it.menu.hidden;" in JS and "closeAll();" in JS)
    chk("点外部 / Esc / resize 都会收", "document.addEventListener('click'" in JS and "e.key==='Escape'" in JS and "addEventListener('resize',closeAll)" in JS)
    chk("窄屏菜单按视口 rect 做水平平移", "const position=it=>" in JS and "translateX(" in JS and "getBoundingClientRect" in JS)
    chk("选中菜单按钮后收起（select 不提前收）", "if(e.target.closest('button')) close(it)" in JS)

    print("\n==== " + ("全部通过" if not FAIL else ("失败 %d 项: %s" % (len(FAIL), FAIL))) + " ====")
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
