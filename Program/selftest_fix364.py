# -*- coding: utf-8 -*-
"""fix364 自测：一键还原（restore_vehicle）两处 —— 快照解码要持包锁 + 表 blkPath 必须 == unit blk 本体.

boot Store 内存验证（不写盘）。用法：runtime\\python\\python.exe selftest_fix364.py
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
    t = (root / "app/kinds/custom.py").read_text(encoding="utf-8")
    chk("快照解码在包锁内（with svc.pkg.aces.lock: W.dec(snap_raw...)）",
        "with svc.pkg.aces.lock:\n                target = W.dec(snap_raw, svc.pkg.aces.arch)" in t)
    chk("表 blkPath != unit blk 时跳过查表还原（带 note）",
        'str(_spec.get("blkPath")).lower() != str(rel).lower()' in t and "不是本车 unit blk 本体" in t)

    inst_bl = Path(r"C:\Users\hutao\AppData\Local\WTModTool\original-baseline")
    if inst_bl.is_dir():
        os.environ["WT_BASELINE_ROOT"] = str(inst_bl)
    chk("快照目录可定位（WT_BASELINE_ROOT）", W.baseline_has("cn_ztl_11") or inst_bl.is_dir(),
        str(W.baseline_dir()))

    st = server.Store()
    st.boot()
    if not st.ready:
        print("Store 未就绪"); return 1

    if W.baseline_has("cn_ztl_11"):
        # 1) 持锁解码：反复解码快照不再 ComposeError
        snap = W.baseline_load("cn_ztl_11")
        ok = 0
        for _ in range(20):
            try:
                with st.aces.lock:
                    W.dec(snap, st.aces.arch); ok += 1
            except Exception:
                pass
        chk("持锁解码快照 20/20 OK", ok == 20, ok)

        # 2) 一键还原应走「每车原版快照」（同版本，非跨版本合并）
        r = st._apply_one("restore_vehicle", {"unit": "cn_ztl_11"})
        chk("cn_ztl_11 一键还原 source == 每车原版快照、crossVersion=False",
            r.get("source") == "每车原版快照" and r.get("crossVersion") is False,
            {k: r.get(k) for k in ("source", "crossVersion", "count")})
    else:
        print("  (skip dynamic: 无 cn_ztl_11 快照)")

    # 3) 表条目 blkPath 错（f-4f_kws_lv 表里是 flightmodels/fm/…）：必须跳过查表，不能写错 blk
    if W.baseline_has("f-4f_kws_lv"):
        r2 = st._apply_one("restore_vehicle", {"unit": "f-4f_kws_lv"})
        chk("f-4f_kws_lv 表 blkPath 不是本体 → source 不是「原版性能表」",
            r2.get("source") != "原版性能表", r2.get("source"))

    print("\n====", "全部通过" if not FAIL else ("失败 %d: %s" % (len(FAIL), FAIL)), "====")
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
