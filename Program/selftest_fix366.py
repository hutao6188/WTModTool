# -*- coding: utf-8 -*-
"""fix366 自测：跨国副本 add 后三张 UI 图没拷（_cross_mod_sync_ui 只走 registry，新副本还不在里面）.

修法：_cross_mod_sync_ui 再对每个 id 从 vehicles.json 取母体(src) 直接 copy_unit_ui_images。
boot Store 内存验证（删 3 张 loose 图→sync→恢复原字节）。用法：runtime\\python\\python.exe selftest_fix366.py
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wtlib as W

FAIL = []
UID = "mod_wt_cross_nation_cn_type_58_ussr"
REL3 = ["client/ui/tanks/%s.avif" % UID, "client/ui/units/%s.ddsx" % UID,
        "client/ui/gameuiskin/%s_ico.svg" % UID]


def chk(name, cond, detail=""):
    print(("  [OK]   " if cond else "  [FAIL] ") + name + ((" — " + str(detail)) if detail not in ("", None) else ""))
    if not cond:
        FAIL.append(name)


def main():
    root = Path(__file__).resolve().parent
    s = (root / "app/store/effects/crossmods.py").read_text(encoding="utf-8")
    chk("_cross_mod_sync_ui 直接 copy_unit_ui_images（不依赖 registry）",
        "from ...kinds.modui import sync_mod_ui_images, copy_unit_ui_images" in s
        and "rep = copy_unit_ui_images(uid, src)" in s)

    import server
    st = server.Store()
    st.boot()
    if not st.ready:
        print("Store 未就绪"); return 1
    g = Path(W.GAME)
    paths = [g / r for r in REL3]
    saved = {}
    for p in paths:
        if p.is_file():
            saved[p] = p.read_bytes()
    chk("三张图在当前状态存在（fix 后已补齐）", len(saved) == 3, [p.name for p in saved])

    # 模拟「刚 add、还没图」：删掉 3 张 loose，再调 _cross_mod_sync_ui
    try:
        for p in paths:
            if p.is_file():
                p.unlink()
        rep = st._cross_mod_sync_ui([UID])
        c = (rep or {}).get("copied") or []
        chk("_cross_mod_sync_ui 重新拷出 3 张", len(c) == 3, len(c))
        ok = all(p.is_file() and p.stat().st_size > 0 for p in paths)
        chk("3 张 loose 图都回来了", ok, [(p.name, p.stat().st_size if p.is_file() else 0) for p in paths])
        if ok:
            same = all(p.read_bytes() == saved.get(p) for p in paths if p in saved)
            chk("重拷内容与原图一致（从母体 cn_type_58 拷）", same)
    finally:
        # 恢复原字节（若拷出来的和原来一样则无需额外动作）
        for p in paths:
            if p in saved and (not p.is_file() or p.read_bytes() != saved[p]):
                p.write_bytes(saved[p])
        print("  (已恢复原字节)")

    print("\n====", "全部通过" if not FAIL else ("失败 %d: %s" % (len(FAIL), FAIL)), "====")
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
