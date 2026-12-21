# -*- coding: utf-8 -*-
"""fix363 自测：机炮/机枪吊舱 同款「只有壳/打不响」问题 —— trigger=additional gun + 模板字段(bullets/spread/dm/flash...) 抄过来.

boot Store 内存验证（不写盘）。用法：runtime\\python\\python.exe selftest_fix363.py
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wtlib as W
import server

FAIL = []


def chk(name, cond, detail=""):
    print(("  [OK]   " if cond else "  [FAIL] ") + name + ((" — " + str(detail)) if detail not in ("", None) else ""))
    if not cond:
        FAIL.append(name)


def main():
    root = Path(__file__).resolve().parent
    t = (root / "app/kinds/loadout/hardpoints.py").read_text(encoding="utf-8")
    w = (root / "wtlib.py").read_text(encoding="utf-8")
    chk("weapon_trigger 有 gunpod → additional gun 映射", '"gunpod": "additional gun"' in w)
    chk("hardpoints._apply_gunpod_entry 存在 + 3 处调用（replace + add×2）",
        "def _apply_gunpod_entry(" in t and t.count("_apply_gunpod_entry(") >= 4, t.count("_apply_gunpod_entry("))

    st = server.Store()
    st.boot()
    if not st.ready:
        print("Store 未就绪"); return 1
    from app.kinds.loadout.hardpoints import _apply_gunpod_entry

    gp_blk = "gamedata/weapons/cannonMG15120_underwing.blk"
    tree = st.aces.load(st.aces.resolve("gamedata/flightmodels/bf-110f-2.blk"))

    # 1) weapon_trigger 映射
    try:
        gtree = st.aces.load(st.aces.resolve(gp_blk))
        gcnt = W.num_plain(W.gv(gtree, "bullets"))
        chk("W.weapon_trigger(机炮吊舱) == additional gun",
            W.weapon_trigger(gtree, gp_blk) == "additional gun", W.weapon_trigger(gtree, gp_blk))
        print("   gunpod blk bullets =", gcnt)
    except Exception as e:
        chk("W.weapon_trigger(机炮吊舱) == additional gun", False, repr(e))

    # 2) 模板路径（bf-110f-2 原厂有 cannonMG15120_underwing）：拿另一条普通武器条目直接喂 _apply_gunpod_entry
    ws = W.first(tree, "WeaponSlots")
    non_gp = None
    for slot in W.all_of(ws, "WeaponSlot"):
        for p in W.all_of(slot, "WeaponPreset"):
            for wn in W.all_of(p, "Weapon"):
                b = W.gvt(wn, "blk") or ""
                if b and W.weapon_category(None, b) != "gunpod":
                    non_gp = wn
                    break
            if non_gp is not None: break
        if non_gp is not None: break
    chk("bf-110f-2 找到一条非吊舱武器条目做样本", non_gp is not None)
    if non_gp is not None:
        old_em = W.gvt(non_gp, "emitter") or ""
        res = _apply_gunpod_entry(non_gp, gp_blk, tree, st.aces)
        chk("_apply_gunpod_entry 模板路径返回 True", res is True)
        chk("trigger 变 additional gun", W.gvt(non_gp, "trigger") == "additional gun", W.gvt(non_gp, "trigger"))
        chk("blk 仍是机炮吊舱 blk", W.gvt(non_gp, "blk") == gp_blk)
        has_spread = W.gv(non_gp, "spread") is not None
        has_dm = bool(W.gvt(non_gp, "dm"))
        has_flash = bool(W.gvt(non_gp, "flash"))
        chk("模板字段 spread / dm / flash 抄到了", has_spread and has_dm and has_flash,
            (has_spread, has_dm, has_flash, W.gvt(non_gp, "dm")))
        chk("emitter 保留当前挂点（非空）", bool((W.gvt(non_gp, "emitter") or "").strip()), W.gvt(non_gp, "emitter"))
        chk("bullets 抄到模板的弹药数", W.num_plain(W.gv(non_gp, "bullets")) not in (None, 0, 1),
            W.num_plain(W.gv(non_gp, "bullets")))

    # 3) 回退路径（单位没有该吊舱模板）：新建 f-4f_kws_lv 的拷贝场景 → 只填 trigger + bullets 默认
    tree2 = st.aces.load(st.aces.resolve("gamedata/flightmodels/f-4f_kws_lv.blk"))
    ws2 = W.first(tree2, "WeaponSlots")
    w2 = None
    for slot in W.all_of(ws2, "WeaponSlot"):
        for p in W.all_of(slot, "WeaponPreset"):
            for wn in W.all_of(p, "Weapon"):
                b = W.gvt(wn, "blk") or ""
                if b and W.weapon_category(None, b) == "container":
                    w2 = wn; break
            if w2 is not None: break
        if w2 is not None: break
    if w2 is not None:
        res2 = _apply_gunpod_entry(w2, gp_blk, tree2, st.aces)
        chk("f-4f（无同 blk 模板）回退路径：trigger=additional gun + bullets=blk 默认",
            res2 is True and W.gvt(w2, "trigger") == "additional gun" and W.num_plain(W.gv(w2, "bullets")) == gcnt,
            (res2, W.gvt(w2, "trigger"), W.num_plain(W.gv(w2, "bullets")), gcnt))

    print("\n====", "全部通过" if not FAIL else ("失败 %d: %s" % (len(FAIL), FAIL)), "====")
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
