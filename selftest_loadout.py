# -*- coding: utf-8 -*-
"""挂载写入链路自检（纯内存，不装机、不落盘）。

覆盖四条写入路径，验证「wpcost 账本」与「aces 预设」都写对：
  1) hardpoint_add_ammo  新增弹药：派生键名 / 字段取源弹药 / 数量=挂载节点数
  2) hardpoint_replace   替换弹药：ammoKey 改名（旧键删除）+ 新条目补建
  3) rack_set_ammo       换挂架弹药：重算 totalBombCount / totalBombRocketMass / weaponmask
  4) 老格式单位          写整机预设条目（sum_weapons，含派生键）

用法：F:\\WarThunderOffline\\runtime\\python\\python.exe selftest_loadout.py
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wtlib as W
import server

FAIL = []
def check(name, cond, detail=""):
    print(("  [OK]   " if cond else "  [FAIL] ") + name + ((" — " + str(detail)) if detail else ""))
    if not cond:
        FAIL.append(name)

def weapons(store, unit):
    u = W.first(store.char.load(W.WPC), store.wpcost_key(unit))
    return W.first(u, "weapons") if isinstance(u, dict) else None

def main():
    st = server.Store(); st.boot()
    if not st.ready:
        print("Store 未就绪"); return 1

    print("\n[1] 新增弹药 hardpoint_add_ammo（fw-190d-9 + 250kg，slot2）")
    r = st._apply_one("hardpoint_add_ammo", {
        "unit": "fw-190d-9", "blk": "gamedata/weapons/bombguns/de_sc250.blk",
        "newId": "de_sc250_st", "slotIndex": 2})
    ws = weapons(st, "fw-190d-9")
    key = "bombguns_de_sc250_st"
    e = W.first(ws, key)
    check("派生键条目存在", isinstance(e, dict), key)
    check("裸 newId 未写入", W.first(ws, "de_sc250_st") is None)
    if isinstance(e, dict):
        check("质量取源弹药(250)", W.num_plain(W.gv(e, "totalBombRocketMass")) == 250,
              W.num_plain(W.gv(e, "totalBombRocketMass")))
        check("类别位=炸弹(8)", W.num_plain(W.gv(e, "weaponmask")) == 8,
              W.num_plain(W.gv(e, "weaponmask")))
    cp = W.first(ws, "custom_presets")
    got = None
    for slot in W.all_of(cp, "slot"):
        if W.num_plain(W.gv(slot, "index")) != 2:
            continue
        for k in slot.keys():
            if str(k) == "de_sc250_st":
                sub = W.first(slot, k)
                got = [(str(x), W.num_plain(W.gv(sub, x))) for x in sub.keys()]
    check("custom_presets 用派生键 + 数量", got == [(key, 1)], got)

    print("\n[2] 替换弹药 hardpoint_replace（de_sc250 → de_sc50）")
    r = st._apply_one("hardpoint_replace", {
        "unit": "fw-190d-9", "oldBlk": "gamedata/weapons/bombguns/de_sc250.blk",
        "newBlk": "gamedata/weapons/bombguns/de_sc50.blk", "slotIndex": 2})
    print("     ", r)
    ws = weapons(st, "fw-190d-9")
    check("新键 bombguns_de_sc50 存在", W.first(ws, "bombguns_de_sc50") is not None)

    print("\n[3] 换挂架弹药 rack_set_ammo（f-4e 容器 → 1000lb 炸弹）")
    hs = st._hardpoints("f-4e", st.aces.load(st.unit_rel("f-4e")[1]), {})
    cont = None
    for h in hs:
        for it in (h.get("items") or []):
            if it.get("container") and it.get("blk"):
                cont = it["blk"]; break
        if cont:
            break
    if cont:
        ckey = server.wpcost_weapon_key(cont)
        before = W.first(weapons(st, "f-4e"), ckey)
        r = st._apply_one("rack_set_ammo", {
            "unit": "f-4e", "rackBlk": cont,
            "ammoBlk": "gamedata/weapons/bombguns/us_1000lb_anm65a1.blk"})
        after = W.first(weapons(st, "f-4e"), ckey)
        print("     ", r)
        check("挂架账目已同步", isinstance(r.get("wpcost"), dict) and "error" not in r["wpcost"], r.get("wpcost"))
        if isinstance(after, dict):
            check("类别位=炸弹(8)", W.num_plain(W.gv(after, "weaponmask")) == 8,
                  W.num_plain(W.gv(after, "weaponmask")))
            check("质量已重算", W.num_plain(W.gv(after, "totalBombRocketMass")) not in (None, 511),
                  W.num_plain(W.gv(after, "totalBombRocketMass")))
    else:
        check("找到 f-4e 容器挂架", False)

    print("\n[4] 老格式单位写整机预设（me-262a-1a 加火箭）")
    r = st._apply_one("hardpoint_add_ammo", {
        "unit": "me-262a-1a", "blk": "gamedata/weapons/rocketguns/de_r4m.blk",
        "newId": "de_r4m_st", "slotIndex": None})
    ws = weapons(st, "me-262a-1a")
    e = W.first(ws, "de_r4m_st")
    check("整机预设条目存在", isinstance(e, dict))
    if isinstance(e, dict):
        check("不是 custom 条目", W.gv(e, "isWeaponForCustomSlot") is None)
        sw = W.first(e, "sum_weapons")
        check("sum_weapons 用派生键",
              isinstance(sw, dict) and W.first(sw, "rocketguns_de_r4m_st") is not None,
              [str(k) for k in sw.keys()] if isinstance(sw, dict) else None)

    print("\n[5] _custom_presets 不把 Banned/DependentWeaponPreset 当预设名")
    cp = st._custom_presets(W.first(st.char.load(W.WPC), st.wpcost_key("f-4e")))
    bad = [p for pr in cp.values() for p in pr if p in ("BannedWeaponPreset", "DependentWeaponPreset")]
    check("无伪预设名", not bad, bad)

    print("\n[6] 删除 hardpoint_remove_ammo 同步清 wpcost")
    st._apply_one("hardpoint_add_ammo", {
        "unit": "fw-190d-9", "blk": "gamedata/weapons/bombguns/de_sc250.blk",
        "newId": "de_sc250_del", "slotIndex": 2})
    ws = weapons(st, "fw-190d-9")
    check("删除前条目存在", W.first(ws, "bombguns_de_sc250_del") is not None)
    r = st._apply_one("hardpoint_remove_ammo", {
        "unit": "fw-190d-9", "blk": "gamedata/weapons/bombguns/de_sc250_del.blk",
        "slotIndex": 2, "presetName": "de_sc250_del"})
    print("     ", r)
    ws = weapons(st, "fw-190d-9")
    check("删除后弹药条目已清", W.first(ws, "bombguns_de_sc250_del") is None)
    cp = W.first(ws, "custom_presets")
    left = [str(k) for slot in W.all_of(cp, "slot") for k in slot.keys() if str(k) == "de_sc250_del"]
    check("删除后预设条目已清", not left, left)

    print("\n[7] 吊舱联动：读侧暴露依赖 + 新增预设自动继承 DependentWeaponPreset")
    hs = st._hardpoints("av_8b_na", st.aces.load(st.unit_rel("av_8b_na")[1]), {})
    dep_ok = False
    for h in hs:
        for pr in (h.get("presets") or []):
            if pr.get("name") == "us_gbu_54" and pr.get("depends"):
                dep_ok = pr["depends"][0].get("preset") == "litening_pod"
    check("读侧暴露 us_gbu_54 → 需 litening_pod", dep_ok)
    st._apply_one("hardpoint_add_ammo", {
        "unit": "av_8b_na", "blk": "gamedata/weapons/bombguns/us_500lb_gbu_54b_navy.blk",
        "newId": "us_gbu54_selftest", "slotIndex": 2})
    t = st.aces.load(st.aces.resolve("gamedata/flightmodels/av_8b_na.blk"))
    got = None
    for slot in W.all_of(W.first(t, "WeaponSlots"), "WeaponSlot"):
        for pr in W.all_of(slot, "WeaponPreset"):
            if isinstance(pr, dict) and W.gvt(pr, "name") == "us_gbu54_selftest":
                got = [(W.num_plain(W.gv(d, "slot")), W.gvt(d, "preset"))
                       for d in W.all_of(pr, "DependentWeaponPreset")]
    check("新增预设继承依赖声明", got == [(5, "litening_pod")], got)

    print("\n==== %s ====" % ("全部通过" if not FAIL else "失败 %d 项: %s" % (len(FAIL), FAIL)))
    return 0 if not FAIL else 2

if __name__ == "__main__":
    sys.exit(main())
