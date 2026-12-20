# -*- coding: utf-8 -*-
"""fix337 回归自测：火箭弹巢 → R-73 套娃（鹰 T Mk 1A = hawk_t1a_early）+ UI 下拉不截断/去重。

纯内存（不装机、不写 F:）；nest_rack 会写 _custom_weapons.json → finally 还原原文。
用法：runtime\\python\\python.exe selftest_fix337.py
"""
import sys, os, json, time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wtlib as W
import server
from app.core import PROGRAM_DIR

FAIL = []
def chk(name, cond, detail=""):
    print(("  [OK]   " if cond else "  [FAIL] ") + name + ((" — " + str(detail)) if detail not in ("", None) else ""))
    if not cond:
        FAIL.append(name)

U = "hawk_t1a_early"
RACK = "gamedata/weapons/containers/matra_lr_f4.blk"
AMMO = "gamedata/weapons/rocketguns/su_r_73.blk"
SLOTS = [2, 4]
ICON_R73 = "missile_type_b_air_to_air"
POD_EMIT = {2: "matra_lr_f4_2", 4: "matra_lr_f4_3"}
R73_MASS = 105.0

def _unit_tree(st, urel):
    return st.aces.load(urel)

def main():
    RF = PROGRAM_DIR / "_custom_weapons.json"
    rf_bak = RF.read_text(encoding="utf-8") if RF.is_file() else None
    st = server.Store(); st.boot()
    if not st.ready:
        print("Store 未就绪"); return 1
    try:
        rr = st.unit_rel(U); urel = rr[1] if isinstance(rr, (tuple, list)) else rr
        chk("目标机 hawk_t1a_early 存在", bool(urel), urel)
        orig_rack = st.aces.load(st.aces.resolve(RACK))
        chk("原厂弹巢 matra_lr_f4：bullets=18、引用 fr_sneb_type23_late、未被编辑",
            W.num_plain(W.gv(orig_rack, "bullets")) == 18
            and (W.gvt(orig_rack, "blk") or "").endswith("fr_sneb_type23_late.blk")
            and st.aces.resolve(RACK) not in st.aces.edited,
            (W.num_plain(W.gv(orig_rack, "bullets")), W.gvt(orig_rack, "blk")))
        load = lambda r: (st.aces.load(st.aces.resolve(r)) if st.aces.resolve(r) else None)

        print("\n[A] layers=0：matra_lr_f4(SNEB 18 发) → R-73 ×18/挂点，slots [2,4]")
        G0 = "fix337_qa_hawk_l0"
        r0 = st._apply_one("nest_rack", {"unit": U, "rackBlk": RACK, "ammoBlk": AMMO, "layers": 0,
                                        "slots": SLOTS, "groupName": G0})
        chk("layers=0 nest_rack 成功、编组名保持、slots 2/4 都挂上",
            r0.get("group") == G0 and len(r0.get("mounted", [])) == 2 and sorted(m["slot"] for m in r0["mounted"]) == SLOTS,
            (r0.get("group"), r0.get("mounted")))
        chk("每挂点 18 发、总 36（per=18）", r0.get("perSlotTotal") == 18 and r0.get("total") == 36, (r0.get("perSlotTotal"), r0.get("total")))
        chain0 = r0.get("chain", [])
        chk("1 个链容器 fix337_qa_hawk_l0_0_1.blk，引用 R-73",
            len(chain0) == 1 and chain0[0].endswith("/fix337_qa_hawk_l0_0_1.blk")
            and (W.gvt(st.aces.load(st.aces.resolve(chain0[0])), "blk") or "") == st.aces.resolve(AMMO), chain0)
        c0 = st.aces.load(st.aces.resolve(chain0[0]))
        chk("容器 trigger=aam、icon=%s、bullets/amountPerTier=18" % ICON_R73,
            W.gvt(c0, "trigger") == "aam" and W.gvt(c0, "iconType") == ICON_R73
            and W.num_plain(W.gv(c0, "bullets")) == 18 and W.num_plain(W.gv(c0, "amountPerTier")) == 18,
            (W.gvt(c0, "trigger"), W.gvt(c0, "iconType"), W.num_plain(W.gv(c0, "bullets")), W.num_plain(W.gv(c0, "amountPerTier"))))
        chk("递归 weapon_trigger(loader)=aam", W.weapon_trigger(c0, chain0[0], loader=load) == "aam")
        ut = _unit_tree(st, urel); wsl = W.first(ut, "WeaponSlots")
        for idx in SLOTS:
            got = None
            for sl in W.all_of(wsl, "WeaponSlot"):
                if W.num_plain(W.gv(sl, "index")) != idx:
                    continue
                for pr in W.all_of(sl, "WeaponPreset"):
                    if W.gvt(pr, "name") == "%s_s%d" % (G0, idx):
                        got = pr
            w = W.first(got, "Weapon") if isinstance(got, dict) else None
            chk("slot%d 新预设 %s_s%d：trigger=aam、emitter 仍是弹巢挂点 %s（不是 aim_9 之类）、icon=%s" % (idx, G0, idx, POD_EMIT[idx], ICON_R73),
                isinstance(got, dict) and W.gvt(w, "trigger") == "aam" and W.gvt(w, "emitter") == POD_EMIT[idx]
                and W.gvt(got, "iconType") == ICON_R73 and (W.gvt(w, "blk") or "").endswith("/%s_s%d.blk" % (G0, idx)),
                (W.gvt(w, "trigger") if isinstance(w, dict) else None, W.gvt(w, "emitter") if isinstance(w, dict) else None,
                 W.gvt(got, "iconType") if isinstance(got, dict) else None))
        # 原厂预设/弹巢/默认编组没被改
        orig_ok = True
        for idx in SLOTS:
            for sl in W.all_of(wsl, "WeaponSlot"):
                if W.num_plain(W.gv(sl, "index")) != idx:
                    continue
                pr0 = W.all_of(sl, "WeaponPreset")[0]
                w0 = W.first(pr0, "Weapon")
                if not (W.gvt(pr0, "name") == "matra_sneb" and W.gvt(w0, "trigger") == "rockets"
                        and (W.gvt(w0, "blk") or "").endswith("/matra_lr_f4.blk") and W.gvt(w0, "emitter") == POD_EMIT[idx]):
                    orig_ok = False
            if W.gvt(W.all_of(W.first(wsl, "WeaponSlot"), "WeaponPreset")[0], "name") == "":
                orig_ok = False
        rk2 = st.aces.load(st.aces.resolve(RACK))
        chk("原厂 matra_sneb 预设 / matra_lr_f4 弹巢 / default 未被改动",
            orig_ok and W.gvt(rk2, "trigger") is None and W.gvt(rk2, "iconType") is None
            and W.num_plain(W.gv(rk2, "bullets")) == 18
            and W.num_plain(W.gv(rk2, "amountPerTier")) == 18
            and st.aces.resolve(RACK) not in st.aces.edited)
        # wpcost
        wc = st.char.load(W.WPC); ws2 = W.first(W.first(wc, st.wpcost_key(U)), "weapons")
        e_chain = W.first(ws2, "containers_" + chain0[0].rsplit("/", 1)[-1][:-4])
        e_s2 = W.first(ws2, "containers_%s_s2" % G0); e_s4 = W.first(ws2, "containers_%s_s4" % G0)
        chk("wpcost：链容器/挂点容器条目 totalBombCount=18、totalBombRocketMass=18×105=1890、weaponmask=130(aam)",
            all(isinstance(e, dict) and W.num_plain(W.gv(e, "totalBombCount")) == 18
                and abs((W.num_plain(W.gv(e, "totalBombRocketMass")) or 0) - R73_MASS * 18) < 0.1
                and W.num_plain(W.gv(e, "weaponmask")) == 130
                for e in (e_chain, e_s2, e_s4)),
            [(W.num_plain(W.gv(e, "totalBombCount")) if isinstance(e, dict) else None,
              W.num_plain(W.gv(e, "totalBombRocketMass")) if isinstance(e, dict) else None,
              W.num_plain(W.gv(e, "weaponmask")) if isinstance(e, dict) else None) for e in (e_chain, e_s2, e_s4)])
        chk("wpcost 新编组行 %s 存在" % G0, isinstance(W.first(ws2, G0), dict))
        chk("挂点副本容器 bullets/apt=18、trigger=aam、icon=%s" % ICON_R73,
            all(W.num_plain(W.gv(t, "bullets")) == 18 and W.num_plain(W.gv(t, "amountPerTier")) == 18
                and W.gvt(t, "trigger") == "aam" and W.gvt(t, "iconType") == ICON_R73
                for t in (st.aces.load(st.aces.resolve(m["blk"])) for m in r0["mounted"])))

        print("\n[B] layers=1：再套一层（两级容器，18²=324 发/挂点）")
        G1 = "fix337_qa_hawk_l1"
        r1 = st._apply_one("nest_rack", {"unit": U, "rackBlk": RACK, "ammoBlk": AMMO, "layers": 1,
                                        "slots": SLOTS, "groupName": G1})
        chk("layers=1 nest_rack 成功、slots 2/4 挂上", r1.get("group") == G1 and len(r1.get("mounted", [])) == 2,
            (r1.get("group"), r1.get("mounted")))
        chk("每挂点 324 发、总 648（18²×2）", r1.get("perSlotTotal") == 324 and r1.get("total") == 648, (r1.get("perSlotTotal"), r1.get("total")))
        chain1 = r1.get("chain", [])
        chk("2 个链容器：_1_1 → R-73，_1_2 → _1_1",
            len(chain1) == 2
            and (W.gvt(st.aces.load(st.aces.resolve(chain1[1])), "blk") or "") == chain1[0]
            and (W.gvt(st.aces.load(st.aces.resolve(chain1[0])), "blk") or "") == st.aces.resolve(AMMO), chain1)
        c0 = st.aces.load(st.aces.resolve(chain1[0])); c1 = st.aces.load(st.aces.resolve(chain1[1]))
        chk("两级容器 trigger/icon/bullets/apt 全对（aam / %s / 18 / 18）" % ICON_R73,
            all(W.gvt(t, "trigger") == "aam" and W.gvt(t, "iconType") == ICON_R73
                and W.num_plain(W.gv(t, "bullets")) == 18 and W.num_plain(W.gv(t, "amountPerTier")) == 18 for t in (c0, c1)),
            [(W.gvt(t, "trigger"), W.gvt(t, "iconType"), W.num_plain(W.gv(t, "bullets")), W.num_plain(W.gv(t, "amountPerTier"))) for t in (c0, c1)])
        chk("递归 weapon_trigger：内层/外层都=aam", W.weapon_trigger(c0, chain1[0], loader=load) == "aam"
            and W.weapon_trigger(c1, chain1[1], loader=load) == "aam")
        ut = _unit_tree(st, urel); wsl = W.first(ut, "WeaponSlots")
        for idx in SLOTS:
            got = None
            for sl in W.all_of(wsl, "WeaponSlot"):
                if W.num_plain(W.gv(sl, "index")) == idx:
                    for pr in W.all_of(sl, "WeaponPreset"):
                        if W.gvt(pr, "name") == "%s_s%d" % (G1, idx):
                            got = pr
            w = W.first(got, "Weapon") if isinstance(got, dict) else None
            chk("slot%d 新预设 %s_s%d：trigger=aam、emitter=%s（弹巢节点）、icon=%s" % (idx, G1, idx, POD_EMIT[idx], ICON_R73),
                isinstance(got, dict) and W.gvt(w, "trigger") == "aam" and W.gvt(w, "emitter") == POD_EMIT[idx]
                and W.gvt(got, "iconType") == ICON_R73,
                (W.gvt(w, "trigger") if isinstance(w, dict) else None, W.gvt(w, "emitter") if isinstance(w, dict) else None,
                 W.gvt(got, "iconType") if isinstance(got, dict) else None))
        wc = st.char.load(W.WPC); ws2 = W.first(W.first(wc, st.wpcost_key(U)), "weapons")
        e_chain1 = W.first(ws2, "containers_" + chain1[0].rsplit("/", 1)[-1][:-4])
        e_chain2 = W.first(ws2, "containers_" + chain1[1].rsplit("/", 1)[-1][:-4])
        e_s2 = W.first(ws2, "containers_%s_s2" % G1); e_s4 = W.first(ws2, "containers_%s_s4" % G1)
        chk("wpcost：两级链容器/两挂点副本 均 count=18、mass=1890、mask=130",
            all(isinstance(e, dict) and W.num_plain(W.gv(e, "totalBombCount")) == 18
                and abs((W.num_plain(W.gv(e, "totalBombRocketMass")) or 0) - R73_MASS * 18) < 0.1
                and W.num_plain(W.gv(e, "weaponmask")) == 130 for e in (e_chain1, e_chain2, e_s2, e_s4)),
            [(W.num_plain(W.gv(e, "totalBombCount")) if isinstance(e, dict) else None,
              W.num_plain(W.gv(e, "totalBombRocketMass")) if isinstance(e, dict) else None) for e in (e_chain1, e_chain2, e_s2, e_s4)])
        chk("挂点副本容器 bullets/apt=18、trigger=aam", all(
            W.num_plain(W.gv(st.aces.load(st.aces.resolve(m["blk"])), "bullets")) == 18
            and W.num_plain(W.gv(st.aces.load(st.aces.resolve(m["blk"])), "amountPerTier")) == 18
            and W.gvt(st.aces.load(st.aces.resolve(m["blk"])), "trigger") == "aam" for m in r1["mounted"]))

        print("\n[C] UI 静态：nestRackDialog 不再截断、含 purpose 分组与按 blk 去重")
        js = (PROGRAM_DIR / "web/js/pages/air-dialogs.js").read_text(encoding="utf-8")
        chk("移除 racks.slice(0,600) / ammos.slice(0,600)", "racks.slice(0,600)" not in js and "ammos.slice(0,600)" not in js)
        chk("挂架按 purpose 分 <optgroup>（rackGroups + g.racks.length）", "rackGroups" in js and "<optgroup label=" in js and "g.racks.length" in js)
        chk("弹药按 blk 小写去重（seen[k] / toLowerCase）与类别 optgroup", "seen[k]" in js and "ammoGroups" in js and "toLowerCase()" in js)
    except Exception:
        import traceback; traceback.print_exc(); FAIL.append("exception")
    finally:
        if rf_bak is None:
            try: RF.unlink()
            except Exception: pass
        else:
            try: RF.write_text(rf_bak, encoding="utf-8")
            except Exception: pass
    print("\n==== " + ("全部通过" if not FAIL else ("失败 %d 项: %s" % (len(FAIL), FAIL))) + " ====")
    return 0 if not FAIL else 1

if __name__ == "__main__":
    sys.exit(main())
