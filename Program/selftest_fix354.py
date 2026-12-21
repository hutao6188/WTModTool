# -*- coding: utf-8 -*-
"""fix354 自测：导弹调参向导（参考《战争雷霆导弹逻辑》docx）+ 字段说明修订.

boot Store 内存（不写盘）。用法：runtime\\python\\python.exe selftest_fix354.py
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
    js = (root / "web/js/pages/ammo-editors.js").read_text(encoding="utf-8")
    chk("ammo-editors.js：调参向导渲染 + 定位按钮 + 跳转监听",
        "sd-tune" in js and "data-sd-jump" in js and "__sdTuneJump" in js and "调参向导" in js)
    chk("_SD_TUNE 数据存在（6 组？>=4 组 items）", isinstance(getattr(W, "_SD_TUNE", None), dict)
        and len(W._SD_TUNE.get("groups") or []) >= 4)
    chk("_SD_DESC 修订：CyMaxAoA 不是角度 / finsLatAccel 非直接过载 / fov 全角",
        "不是角度" in W._SD_DESC.get("CyMaxAoA", "") and "不是直接过载上限" in W._SD_DESC.get("finsLatAccel", "")
        and "全角" in W._SD_DESC.get("fov", ""))
    chk("_SD_DESC 新增 trackResetTimeMax", "trackResetTimeMax" in W._SD_DESC)

    st = server.Store()
    st.boot()
    if not st.ready:
        print("Store 未就绪"); return 1
    rels = ["gamedata/weapons/rocketguns/su_r_77_1.blk", "gamedata/weapons/rocketguns/us_aim_120d.blk",
            "gamedata/weapons/rocketguns/su_r_27er.blk"]
    sd = None; used = None
    for r in rels:
        try:
            rr = st.aces.resolve(r)
            if not rr:
                continue
            t = st.aces.load(rr)
            rn = W.rocket_of(t)
            if not isinstance(rn, dict):
                continue
            d = W.seeker_detail(rn)
            if d.get("groups"):
                sd = d; used = r; break
        except Exception:
            continue
    chk("找到一个带 guidance 的导弹做动态验证", sd is not None, used)
    if sd is not None:
        tune = sd.get("tune") or {}
        groups = tune.get("groups") or []
        chk("seeker_detail 输出带 tune：>=4 组 + note", len(groups) >= 4 and bool(tune.get("note")), len(groups))
        g0 = groups[0] if groups else {}
        chk("第一组 agility 有 items 且含 propNavMult / regAccelMax",
            any(it[0] == "propNavMult" for it in (g0.get("items") or []))
            and any(it[0] == "regAccelMax" for it in (g0.get("items") or [])), g0.get("cn"))
        # 修订后的字段 desc 在真实弹上生效
        allf = []
        for g in sd.get("groups") or []:
            allf.extend(g.get("fields") or [])
        for gg in ("simple", "detail"):
            allf.extend((sd.get("aero") or {}).get(gg) or [])
        byk = {}
        for f in allf:
            byk.setdefault(f.get("key"), f)
        if "CyMaxAoA" in byk:
            chk("真实弹 CyMaxAoA 字段 label/desc 已改（不是角度）",
                "不是角度" in (byk["CyMaxAoA"].get("desc") or "") and "rad" not in (byk["CyMaxAoA"].get("unit") or ""),
                (byk["CyMaxAoA"].get("label"), byk["CyMaxAoA"].get("unit")))
        if "finsLatAccel" in byk:
            chk("真实弹 finsLatAccel desc 已改（非直接过载上限）", "不是直接过载上限" in (byk["finsLatAccel"].get("desc") or ""))
        chk("字段 desc 数量 > 60", sum(1 for f in allf if f.get("desc")) > 60, sum(1 for f in allf if f.get("desc")))

    print("\n====", "全部通过" if not FAIL else ("失败 %d: %s" % (len(FAIL), FAIL)), "====")
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
