# -*- coding: utf-8 -*-
"""修复「给 Su-30SM2 挂核弹后挂载菜单全坏 / 游戏卡住」。

用法（**先完全退出游戏**）：
    python fix_nuke_mount.py --list                 # 只读：列出会被删的条目
    python fix_nuke_mount.py --apply                # 真正写入（自动备份 + 完整性校验）
    python fix_nuke_mount.py --apply --fix-grpcache # 顺带修 aces.grpcache.bin 截断
    python fix_nuke_mount.py --unit su_30sm2 --apply

它做三件事（都是把「工具写进去的东西」撤掉，不碰官方数据）：
  1. 删 char/config/wpcost.blk 里该机 weapons 下新增的核弹弹药条目；
  2. 删同一条目在 weapons/custom_presets/slot[i]/<预设> 里的引用；
  3. 删机体 blk（aces）里 Weapon 指向该武器文件的 WeaponPreset；
  4. --fix-grpcache：grp_hdr.vromfs.bin 里的 aces.grpcache.bin 长度必须是
     aces.grp 的 dataStart + max(off2_rel) + 8（cache == grp 前缀；u32@0x08 会少 16 字节），否则游戏启动就
     `FATAL ERROR: Corrupt file .../aces.grpcache.bin` → 弹错误框卡住。

只删「工具自己加的核弹挂载」（名字含 _user / 条目带 totalNuclearYield /
武器 blk 的 bomb.iconType == bombs_heavy_nuke），原厂条目一律不动。
"""
import argparse
import struct
import sys
from pathlib import Path

PROG = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROG))
import wtlib as W                      # noqa: E402
from blk.types import Name             # noqa: E402

GRP_HDR = W.GAME / "client/content/base/res/grp_hdr.vromfs.bin"
ACES_GRP = W.GAME / "client/content/base/res/aces.grp"
WEAPON_DIRS = ("bombguns", "rocketguns", "containers", "torpedoes")


def rel_of_key(key):
    """wpcost 武器键 → 武器 blk 相对路径（bombguns_xxx → gamedata/weapons/bombguns/xxx.blk）。"""
    k = str(key)
    for d in WEAPON_DIRS:
        if k.startswith(d + "_"):
            return "gamedata/weapons/%s/%s.blk" % (d, k[len(d) + 1:])
    return None


def is_nuke_entry(aces, key, ent):
    """这条 wpcost 条目是不是「工具加的核弹」：有 totalNuclearYield，或武器 blk 标了核弹图标。"""
    if isinstance(ent, dict) and W.gv(ent, "totalNuclearYield") is not None:
        return True
    rel = rel_of_key(key)
    if not rel:
        return False
    try:
        act = aces.resolve(rel)
        if not act:
            return False
        t = aces.load(act)
        node = W.first(t, "bomb") or W.rocket_of(t)
        if isinstance(node, dict) and str(W.gvt(node, "iconType") or "") == "bombs_heavy_nuke":
            return True
    except Exception:
        pass
    return False


def strip_from_sub(node, key):
    """从 custom_presets/slot[i]/<预设> 这种 {ammoKey: n} 子块里删掉 key。"""
    if isinstance(node, dict) and node.get(Name.of(key)) is not None:
        try:
            node.pop(Name.of(key), None)
            return True
        except Exception:
            pass
    return False


def _grp_cache_len(path):
    """grpcache 正确长度 = dataStart + max(off2_rel) + 8（cache == grp 前缀）。

    不能用 u32@0x08（实测对 aces.grp 少 16 字节，会再截断 16 字节）——
    与 install_worker._grp_cache_len 同源，见《载具植入与grp索引.md》§2.2 / 《40台安装包打包排障.md》。
    """
    with open(path, "rb") as fh:
        head = fh.read(0x40)
    data_start = struct.unpack_from("<I", head, 0x04)[0] + 8
    res_data_off, res_data_num = struct.unpack_from("<2I", head, 0x30)
    maxrel = 0
    with open(path, "rb") as fh:
        fh.seek(res_data_off)
        rd = fh.read(res_data_num * 24)
    for i in range(res_data_num):
        off2 = struct.unpack_from("<I", rd, i * 24 + 8)[0]
        if off2 >= data_start:
            maxrel = max(maxrel, off2 - data_start)
    return data_start + maxrel + 8


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--unit", default="su_30sm2")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--fix-grpcache", action="store_true")
    args = ap.parse_args()

    aces = W.Package("aces", W.ACES).open()
    char = W.Package("char", W.CHAR).open()
    changed = False
    rep = {"unit": args.unit, "wpcost": [], "custom_presets": [], "presets": [], "grpcache": None}

    wc = char.load(W.WPC)
    ukey = None
    for k in wc.keys():
        if str(k).lower() == args.unit.lower():
            ukey = k
            break
    if ukey is None:
        print("wpcost 里没有 %s" % args.unit)
        return 2
    unit = W.first(wc, ukey)
    ws = W.first(unit, "weapons")
    if not isinstance(ws, dict):
        print("%s 没有 weapons 块" % args.unit)
        return 2

    # ---- 1) 找核弹条目
    targets = []
    for k in list(ws.keys()):
        ent = W.first(ws, k)
        if not isinstance(ent, dict):
            continue
        if not bool(W.gv(ent, "isWeaponForCustomSlot")):
            continue
        if is_nuke_entry(aces, k, ent):
            targets.append(str(k))
    print("候删核弹条目（%s）：%s" % (args.unit, targets or "无"))
    if not targets:
        print("没有发现工具加的核弹挂载；若挂载菜单仍坏，先跑 --fix-grpcache 或从工具「备份/恢复」回滚。")
    rel_targets = [rel_of_key(k) for k in targets]
    rep["wpcost"] = targets

    # ---- 2) 机体 blk：删 Weapon 指向这些武器的 WeaponPreset
    kind, urel = None, None
    for rel in ("gamedata/flightmodels/%s.blk" % args.unit,
                "gamedata/units/tankmodels/%s.blk" % args.unit,
                "gamedata/units/ships/%s.blk" % args.unit):
        hit = aces.find(rel)
        if hit:
            kind, urel = "blk", hit
            break
    if urel:
        ut = aces.load(urel)
        removed = []
        for slot in W.all_of(W.first(ut, "WeaponSlots"), "WeaponSlot"):
            if not isinstance(slot, dict):
                continue
            keep, drop = [], []
            for pr in W.all_of(slot, "WeaponPreset"):
                bad = False
                if isinstance(pr, dict):
                    for w in W.all_of(pr, "Weapon"):
                        if isinstance(w, dict) and str(W.gvt(w, "blk") or "") in rel_targets:
                            bad = True
                (drop if bad else keep).append(pr)
            if drop:
                slot[Name.of("WeaponPreset")] = keep
                removed += [str(W.gvt(p, "name")) for p in drop if isinstance(p, dict)]
        if removed:
            aces.put(urel, ut)
            changed = True
            rep["presets"] = removed
            print("机体 blk %s：删预设 %s" % (urel, removed))

    # ---- 3) wpcost：删条目 + custom_presets 里的引用
    if targets:
        for k in targets:
            try:
                ws.pop(Name.of(k), None)
            except Exception:
                pass
        cp = W.first(ws, "custom_presets")
        for slot in W.all_of(cp, "slot"):
            if not isinstance(slot, dict):
                continue
            for k in list(slot.keys()):
                v = W.first(slot, k)
                if isinstance(v, dict):
                    hit = False
                    for t in targets:
                        hit |= strip_from_sub(v, t)
                    if hit:
                        rep["custom_presets"].append("%s/%s" % (W.num_plain(W.gv(slot, "index")), k))
        char.put(W.WPC, wc)
        changed = True

    # ---- 4) aces.grpcache.bin 截断修复
    if args.fix_grpcache and GRP_HDR.is_file() and ACES_GRP.is_file():
        grp = ACES_GRP.read_bytes()
        want = _grp_cache_len(str(ACES_GRP))
        gpkg = W.Package("grp", GRP_HDR).open()
        m = gpkg.find("aces.grpcache.bin")
        cur = len(gpkg.member_bytes(m)) if m else -1
        rep["grpcache"] = {"want": want, "cur": cur}
        print("aces.grpcache.bin：现在 %d，应为 %d" % (cur, want))
        if m and cur != want:
            gpkg.edited[m] = grp[:want]
            changed = True
            print("将把它重写成 aces.grp[:%d]" % want)
        gpkg.close()

    if not changed:
        print("没有需要写的改动。")
        return 0
    if not args.apply:
        print("\n[只读] 以上是待改内容；确认后加 --apply 写入（会自动备份 + 完整性校验）。")
        return 0

    # ---- 5) 装机
    pkgs = [char] + ([W.Package("grp", GRP_HDR).open()] if (args.fix_grpcache and rep.get("grpcache") and rep["grpcache"]["cur"] != rep["grpcache"]["want"]) else [])
    inst = W.Installer(pkgs, tag="fix-nuke", progress=lambda m, **k: print("  " + m))
    inst.report["no_edits_ok"] = True
    inst.run()
    print("装机结果：", "OK" if inst.report.get("ok") else "失败")
    if inst.report.get("error"):
        print(inst.report["error"])
    return 0 if inst.report.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
