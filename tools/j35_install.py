# -*- coding: utf-8 -*-
"""J-35 installer worker (called by 安装J35.ps1).

    python -X utf8 tools/j35_install.py verify
    python -X utf8 tools/j35_install.py install
    python -X utf8 tools/j35_install.py rollback

方案（2026-12-06 真机验证通过的那一版）:
  模型资源   : 2.62 的 air.grp / dynModelDesc.bin / aircraft_logic.grp /
               aircraft_xray.grp / chn_air_bq.dxp.bin
  grp_hdr    : 上述 .grp/.dxp 的 hash_md5 (= 文件真实 md5) + *.cache.bin (= 包前缀)
               缓存直接从 **测试服 grp_hdr 里取正确答案**，不再自行推算
  载具本体   : Mod/wt_cross_nation/vehicles.json 条目 + native/j_35.blk
  char/lang  : wpcost / unittags / units.csv 行车 全部从 2.62 克隆

TODO(玩家自行处理): 不包含高清贴图 bundle（usa_air_bq / weaponry 等 100MB+ 的大包）。
                      本脚本只保证 J-35 能显示、能飞；高清贴图请另行安装。
"""
import hashlib
import io
import json
import shutil
import struct
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent            # <project>/tools
PROJECT = HERE.parent                              # <project>
sys.path.insert(0, str(PROJECT))
import wtlib as W

GAME = Path(r"F:\WarThunderOffline")
DEV = Path(r"E:\WarThunderDev")
RES = GAME / "client/content/base/res"
HDR = RES / "grp_hdr.vromfs.bin"
DEV_HDR = DEV / "content/base/res/grp_hdr.vromfs.bin"
MOD = GAME / "Mod/wt_cross_nation"
MOD_ID = "mod_wt_cross_nation_j_35_china"
UNIT_REL = "gamedata/flightmodels/j_35.blk"
BACKUP_ROOT = PROJECT / "work"
PY = str(GAME / "runtime/python/python.exe")

# 2.62 assets that must be swapped in (grp -> its cache member name)
SWAP = [
    ("aircrafts/air.grp", "aircrafts/air.grpcache.bin"),
    ("aircrafts/aircraft_logic.grp", "aircrafts/aircraft_logic.grpcache.bin"),
    ("aircrafts/aircraft_xray.grp", "aircrafts/aircraft_xray.grpcache.bin"),
    ("aircrafts/chn_air_bq.dxp.bin", "aircrafts/chn_air_bq.dxp.bincache.bin"),
    ("dynModelDesc.bin", None),          # not tracked in grp_hdr, plain data file
]
DEPS = ["gamedata/flightmodels/fm/j_35.blk",
        "gamedata/flightmodels/weaponpresets/j_35_default.blk",
        "gamedata/flightmodels/weaponpresets/j_35_pl12a.blk",
        "gamedata/sensors/cn_klj_j35.blk",
        "gamedata/weapons/rocketguns/cn_pl10_default.blk"]
# produced by server.py::_cross_mod_render on 2026-12-06 and verified against
# backend/mod_loader.py's `allowed` whitelist
ENTRY = {
    "id": MOD_ID,
    "displayName": "J-35 (歼-35)",
    "base": "j_16_china_modbase",
    "rank": 9,
    "battleRating": 14.7,
    "nativeFile": "native/j_35.blk",
    "economySource": "f_16a_block_72v_china",
    "techTreeFolderWith": "f_16a_block_72v_china",
    "newReleaseBadge": True,
}
fails = []
def ck(cond, msg):
    print("  [%s] %s" % ("OK" if cond else "FAIL", msg))
    if not cond:
        fails.append(msg)
    return cond

def md5(p):
    return hashlib.md5(Path(p).read_bytes()).hexdigest()

def sha256(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def stage_replace(target, src):
    """write next to the target then atomic replace (never leave a half file)."""
    target = Path(target)
    tmp = target.with_name(target.name + ".j35tmp")
    shutil.copyfile(src, tmp)
    try:
        import os
        os.replace(tmp, target)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass

def install_state():
    """-> (done_flags, missing_flags) for idempotency."""
    st = {}
    try:
        h = W.Package("h", str(HDR)); h.open()
        low = {p.lower(): p for p in h.paths()}
        t = W.dec(h.member_bytes(low["respacks.blk"]), h.arch)
        hm = W.first(t, "hash_md5")
        for rel, cname in SWAP:
            if cname is None:
                continue
            want = md5(RES / rel) if (RES / rel).is_file() else None
            st[rel] = (want is not None and W.gvt(hm, rel) == want
                       and cname in low
                       and h.member_bytes(low[cname]) == (RES / rel).read_bytes()[:len(h.member_bytes(low[cname]))])
        h.close()
    except Exception as exc:
        print("  (grp_hdr probe failed: %r)" % (exc,))
        for rel, cname in SWAP:
            if cname:
                st[rel] = False
    try:
        vj = json.loads((MOD / "vehicles.json").read_text(encoding="utf-8-sig"))
        st["mod_entry"] = any(e.get("id") == MOD_ID for e in vj)
    except Exception:
        st["mod_entry"] = False
    st["native_blk"] = (MOD / "native/j_35.blk").is_file()
    try:
        c = W.Package("c", str(GAME / "client/char.vromfs.bin")); c.open()
        cl = {p.lower(): p for p in c.paths()}
        st["char"] = (W.first(c.load(cl["config/wpcost.blk"]), MOD_ID) is not None
                      and W.first(c.load(cl["config/unittags.blk"]), MOD_ID) is not None)
        c.close()
    except Exception:
        st["char"] = False
    try:
        l = W.Package("l", str(GAME / "client/lang.vromfs.bin")); l.open()
        ll = {p.lower(): p for p in l.paths()}
        txt = l.member_bytes(ll["lang/units.csv"]).decode("utf-8", "replace")
        st["lang"] = ('"%s' % MOD_ID) in txt
        l.close()
    except Exception:
        st["lang"] = False
    return st

def backup():
    ts = time.strftime("%Y%m%d-%H%M%S")
    b = BACKUP_ROOT / ("_j35-install-%s" % ts)
    b.mkdir(parents=True, exist_ok=True)
    for rel, _ in SWAP:
        src = RES / rel
        if src.is_file():
            shutil.copyfile(src, b / rel.replace("/", "__"))
    for src, name in ((HDR, "grp_hdr.vromfs.bin"),
                      (GAME / "client/char.vromfs.bin", "char.vromfs.bin"),
                      (GAME / "client/lang.vromfs.bin", "lang.vromfs.bin"),
                      (GAME / "client/aces.vromfs.bin", "aces.vromfs.bin"),
                      (GAME / "data/client-base/2.61.0.11/aces.vromfs.bin", "aces.base.vromfs.bin"),
                      (GAME / "data/client-build.json", "client-build.json"),
                      (MOD / "vehicles.json", "vehicles.json"),
                      (GAME / "work/mod-runtime/registry.json", "registry.json")):
        if src.is_file():
            shutil.copyfile(src, b / name)
    (b / "sha256.json").write_text(json.dumps(
        {p.name: sha256(p) for p in b.iterdir() if p.is_file()}, indent=1), encoding="utf-8")
    print("  backup ->", b)
    return b

def dev_caches_and_hashes():
    d = W.Package("devh", str(DEV_HDR)); d.open()
    dl = {p.lower(): p for p in d.paths()}
    dt = W.dec(d.member_bytes(dl["respacks.blk"]), d.arch)
    dhm = W.first(dt, "hash_md5")
    caches, hashes = {}, {}
    for rel, cname in SWAP:
        if cname is None:
            continue
        caches[rel] = d.member_bytes(dl[cname])
        hashes[rel] = W.gvt(dhm, rel)
    d.close()
    return caches, hashes

def do_install():
    print("=== 1) 前置检查（源文件） ===")
    for rel, _ in SWAP:
        src = DEV / "content/base/res" / rel
        ck(src.is_file(), "2.62 源文件存在: %s (%s B)"
           % (rel, src.stat().st_size if src.is_file() else "-"))
    ck((DEV / "aces.vromfs.bin").is_file(), "2.62 aces.vromfs.bin 存在（取单位 blk）")
    if fails:
        raise SystemExit("前置检查失败，未改动任何文件")

    print("\n=== 2) 读测试服的『正确答案』（cache / hash） ===")
    caches, hashes = dev_caches_and_hashes()
    for rel, cname in SWAP:
        if cname is None:
            continue
        blob = (DEV / "content/base/res" / rel).read_bytes()
        ck(caches[rel] == blob[:len(caches[rel])], "%s: dev cache == 文件前缀 (%d B)" % (rel, len(caches[rel])))
        ck(hashes[rel] == hashlib.md5(blob).hexdigest(), "%s: dev hash == 文件 md5" % rel)
    if fails:
        raise SystemExit("测试服索引校验失败，未改动任何文件")

    print("\n=== 3) 备份 ===")
    b = backup()

    try:
        print("\n=== 4) 换模型资源（事务化：临时文件 + 原子替换） ===")
        for rel, _ in SWAP:
            src = DEV / "content/base/res" / rel
            stage_replace(RES / rel, src)
            print("  %-34s -> %12d B  md5=%s" % (rel, (RES / rel).stat().st_size, md5(RES / rel)))

        print("\n=== 5) grp_hdr 登记（hash_md5 + *.cache.bin） ===")
        h = W.Package("grp", str(HDR)); h.open()
        rel_rs = h.resolve("respacks.blk")
        raw = h.member_bytes(rel_rs)
        tree = W.dec(raw, h.arch)
        hm = W.first(tree, "hash_md5")
        for rel, cname in SWAP:
            if cname is None:
                continue
            W.set_str(hm, rel, md5(RES / rel))
            h.edited[h.resolve(cname)] = caches[rel]
            print("  %-34s hash + cache(%d B)" % (rel, len(caches[rel])))
        enc = W.enc(tree)
        diff = W.roundtrip_diffs(tree, enc) if hasattr(W, "roundtrip_diffs") else []
        real = [x for x in diff if str(x[1]).replace("-0", "0") != str(x[2]).replace("-0", "0")]
        if real:
            raise RuntimeError("respacks 重编码有损: %s" % real[:3])
        h.edited[rel_rs] = enc
        wd = PROJECT / "work/_j35-work"; wd.mkdir(parents=True, exist_ok=True)
        inst = W.Installer([h], tag="j35-inst", progress=lambda m, **k: print("   " + m))
        inst.report["no_edits_ok"] = True
        bak = inst._backup([h])
        built = inst._build(h, wd)
        inst._install([h], {h.key: built}, bak)

        print("\n=== 6) 载具本体（Mod + native blk） ===")
        devaces = W.Package("deva", str(DEV / "aces.vromfs.bin")); devaces.open()
        dal = {p.lower(): p for p in devaces.paths()}
        unit_enc = W.enc(devaces.load(dal[UNIT_REL]))
        devaces.close()
        (MOD / "native").mkdir(parents=True, exist_ok=True)
        (MOD / "native/j_35.blk").write_bytes(unit_enc)
        print("  native/j_35.blk %d B" % len(unit_enc))
        vj = MOD / "vehicles.json"
        entries = json.loads(vj.read_text(encoding="utf-8-sig"))
        entries = [e for e in entries if e.get("id") != MOD_ID] + [dict(ENTRY)]
        vj.write_text(json.dumps(entries, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("  vehicles.json %d 条" % len(entries))

        print("\n=== 7) char / lang ===")
        import copy
        c62 = W.Package("c262", str(DEV / "char.vromfs.bin")); c62.open()
        cl = {p.lower(): p for p in c62.paths()}
        wc62 = c62.load(cl["config/wpcost.blk"]); ut62 = c62.load(cl["config/unittags.blk"])
        jwc, jut = W.first(wc62, "j_35"), W.first(ut62, "j_35")
        c62.close()
        if jwc is None or jut is None:
            raise RuntimeError("2.62 char 缺少 j_35 的 wpcost/unittags")
        ch = W.Package("char", str(GAME / "client/char.vromfs.bin")); ch.open()
        wc = ch.load(W.WPC); ut = ch.load("config/unittags.blk")
        wc[W.Name.of(MOD_ID)] = [copy.deepcopy(jwc)]
        ut[W.Name.of(MOD_ID)] = [copy.deepcopy(jut)]
        try:
            W.set_str(W.first(ut, MOD_ID), "country", "country_china")
        except Exception:
            pass
        # cn_pl10 改装件定义（2.61 原本没有）
        mods_node = W.first(ch.load("config/modifications.blk"), "modifications")
        if mods_node is not None and W.first(mods_node, "cn_pl10") is None:
            c622 = W.Package("c262b", str(DEV / "char.vromfs.bin")); c622.open()
            c622l = {p.lower(): p for p in c622.paths()}
            m62 = W.first(c622.load(c622l["config/modifications.blk"]), "modifications")
            src = W.first(m62, "cn_pl10")
            if src is not None:
                mtree = ch.load("config/modifications.blk")
                mnode = W.first(mtree, "modifications")
                mnode[W.Name.of("cn_pl10")] = [copy.deepcopy(src)]
                ch.edited["config/modifications.blk"] = W.enc(mtree)
                print("  补 cn_pl10 改装件定义")
            c622.close()
        ch.edited[W.WPC] = W.enc(wc)
        ch.edited["config/unittags.blk"] = W.enc(ut)
        inst2 = W.Installer([ch], tag="j35-char", progress=lambda m, **k: print("   " + m))
        inst2.report["no_edits_ok"] = True
        bak2 = inst2._backup([ch])
        inst2._install([ch], {ch.key: inst2._build(ch, wd)}, bak2)

        # lang
        l62 = W.Package("l262", str(DEV / "lang.vromfs.bin")); l62.open()
        ll62 = {p.lower(): p for p in l62.paths()}
        csv62 = l62.member_bytes(ll62["lang/units.csv"]).decode("utf-8", "replace")
        l62.close()
        rows = []
        for line in csv62.splitlines():
            if line.startswith('"j_35_shop";'):
                rows.append(line.replace('"j_35_shop"', '"%s"' % MOD_ID, 1))
        lg = W.Package("lang", str(GAME / "client/lang.vromfs.bin")); lg.open()
        ll = {p.lower(): p for p in lg.paths()}
        txt = lg.member_bytes(ll["lang/units.csv"]).decode("utf-8", "replace")
        if ('"%s' % MOD_ID) not in txt and rows:
            lg.edited[lg.resolve("lang/units.csv")] = (
                txt.rstrip("\r\n") + "\n" + "\n".join(rows) + "\n").encode("utf-8")
            inst3 = W.Installer([lg], tag="j35-lang", progress=lambda m, **k: print("   " + m))
            inst3.report["no_edits_ok"] = True
            bak3 = inst3._backup([lg])
            inst3._install([lg], {lg.key: inst3._build(lg, wd)}, bak3)
            print("  语言行已加")
        else:
            lg.close()
            print("  语言行已存在，跳过")

        print("\n=== 8) prepare_mods + Sync-ModResources ===")
        for cmd, label in (([PY, "-X", "utf8", "-B", "tools/prepare_mods.py"], "prepare"),
                           (["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
                             "-File", "tools/Sync-ModResources.ps1"], "sync")):
            p = subprocess.run(cmd, cwd=str(GAME), capture_output=True, text=True,
                               encoding="utf-8", errors="replace")
            print("  " + (p.stdout or "").strip()[:400])
            if p.returncode != 0:
                raise RuntimeError("%s 失败: %s" % (label, (p.stderr or "")[:300]))

        # manifest hygiene
        man = json.loads((GAME / "data/client-build.json").read_text(encoding="utf-8-sig"))
        if "grpSHA256" in man:
            man.pop("grpSHA256")
            (GAME / "data/client-build.json").write_text(
                json.dumps(man, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except BaseException as exc:
        print("\n!! 安装失败：%r —— 自动回滚" % (exc,))
        do_rollback(silent_source=b)
        raise

    print("\n=== 9) 自检 ===")
    ok = verify(quiet=False)
    print("\n备份目录：", b)
    return ok

def do_rollback(silent_source=None):
    backs = sorted(BACKUP_ROOT.glob("_j35-install-*"))
    b = silent_source or (backs[-1] if backs else None)
    if not b or not Path(b).is_dir():
        raise SystemExit("找不到备份目录（%s）" % BACKUP_ROOT)
    print("从备份还原：", b)
    for rel, _ in SWAP:
        saved = Path(b) / rel.replace("/", "__")
        if saved.is_file():
            stage_replace(RES / rel, saved)
            print("  还原 %-34s" % rel)
    for name, dst in (("grp_hdr.vromfs.bin", HDR),
                      ("char.vromfs.bin", GAME / "client/char.vromfs.bin"),
                      ("lang.vromfs.bin", GAME / "client/lang.vromfs.bin"),
                      ("aces.vromfs.bin", GAME / "client/aces.vromfs.bin"),
                      ("aces.base.vromfs.bin", GAME / "data/client-base/2.61.0.11/aces.vromfs.bin"),
                      ("client-build.json", GAME / "data/client-build.json"),
                      ("vehicles.json", MOD / "vehicles.json"),
                      ("registry.json", GAME / "work/mod-runtime/registry.json")):
        saved = Path(b) / name
        if saved.is_file():
            stage_replace(dst, saved)
            print("  还原 %-34s" % name)
    nat = MOD / "native/j_35.blk"
    if nat.is_file():
        nat.unlink()
        print("  删除 native/j_35.blk")
    print("回滚完成。若要重新配平 mod 资源，请再运行一次安装脚本（或手动 prepare_mods + Sync-ModResources）。")

def verify(quiet=False):
    global fails
    fails = []
    print("=== 校验 ===")
    # 1 grp_hdr: hash + cache for the swapped files
    try:
        h = W.Package("h", str(HDR)); h.open()
        low = {p.lower(): p for p in h.paths()}
        t = W.dec(h.member_bytes(low["respacks.blk"]), h.arch)
        hm = W.first(t, "hash_md5")
        for rel, cname in SWAP:
            if cname is None:
                continue
            ck(W.gvt(hm, rel) == md5(RES / rel), "%s: hash_md5 == 文件 md5" % rel)
            blob = h.member_bytes(low[cname])
            ck(blob == (RES / rel).read_bytes()[:len(blob)], "%s: cache == 文件前缀 (%d B)" % (rel, len(blob)))
        h.close()
    except Exception as exc:
        ck(False, "grp_hdr 读取失败: %r" % (exc,))
    # 2 model reachable by name
    try:
        import grp as GRP
        air = GRP.TankGrp(RES / "aircrafts/air.grp")
        ck(air.entry("j_35") is not None, "air.grp 里能按名找到资源 j_35")
        ck(air.entry("j_35_animtree") is not None, "air.grp 里有 j_35_animtree")
    except Exception as exc:
        ck(False, "air.grp 打不开: %r" % (exc,))
    # 3 mod files + aces
    ck((MOD / "native/j_35.blk").is_file(), "native/j_35.blk 存在")
    try:
        vj = json.loads((MOD / "vehicles.json").read_text(encoding="utf-8-sig"))
        ck(any(e.get("id") == MOD_ID for e in vj), "vehicles.json 有 J-35 条目")
    except Exception as exc:
        ck(False, "vehicles.json 读取失败: %r" % (exc,))
    try:
        a = W.Package("a", str(GAME / "client/aces.vromfs.bin")); a.open()
        al = {p.lower() for p in a.paths()}
        ck(("gamedata/flightmodels/%s.blk" % MOD_ID) in al, "aces 有单位 blk")
        ck(all(d.lower() in al for d in DEPS), "aces 有 5 个依赖 blk")
        a.close()
    except Exception as exc:
        ck(False, "aces 读取失败: %r" % (exc,))
    # 4 char / lang / registry / fingerprint
    try:
        c = W.Package("c", str(GAME / "client/char.vromfs.bin")); c.open()
        cl = {p.lower(): p for p in c.paths()}
        ck(W.first(c.load(cl["config/wpcost.blk"]), MOD_ID) is not None, "char wpcost 有 J-35")
        ck(W.first(c.load(cl["config/unittags.blk"]), MOD_ID) is not None, "char unittags 有 J-35")
        mnode = W.first(c.load(cl["config/modifications.blk"]), "modifications")
        ck(mnode is not None and W.first(mnode, "cn_pl10") is not None, "cn_pl10 改装件定义存在")
        c.close()
    except Exception as exc:
        ck(False, "char 读取失败: %r" % (exc,))
    try:
        l = W.Package("l", str(GAME / "client/lang.vromfs.bin")); l.open()
        ll = {p.lower(): p for p in l.paths()}
        txt = l.member_bytes(ll["lang/units.csv"]).decode("utf-8", "replace")
        ck(('"%s' % MOD_ID) in txt, "lang 有 J-35 名字行")
        l.close()
    except Exception as exc:
        ck(False, "lang 读取失败: %r" % (exc,))
    try:
        reg = json.loads((GAME / "work/mod-runtime/registry.json").read_text(encoding="utf-8-sig"))
        man = json.loads((GAME / "data/client-build.json").read_text(encoding="utf-8-sig"))
        ck(MOD_ID in reg["units"], "registry 有 J-35（共 %d 台）" % len(reg["units"]))
        ck("wt_cross_nation" in reg["loaded"], "wt_cross_nation 已加载")
        ck(man.get("modsFingerprint") == reg.get("fingerprint"), "modsFingerprint == registry 指纹")
        ck(sha256(GAME / "client/aces.vromfs.bin") == man.get("acesSHA256"), "aces 哈希与清单一致")
    except Exception as exc:
        ck(False, "清单读取失败: %r" % (exc,))
    ok = not fails
    print("\n校验结果：", "PASS" if ok else "FAIL -> %s" % fails)
    return ok

if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "verify"
    if cmd == "install":
        st = install_state()
        if all(st.get(("aircrafts/%s" % r) if False else k, False)
               for k in list(st)):
            print("检测到 J-35 已完整安装（%d 项全部就绪），无需重复安装。" % len(st))
            print("如需强制重装，先运行：安装J35.cmd -Rollback")
            sys.exit(0)
        ok = do_install()
        sys.exit(0 if ok else 1)
    elif cmd == "rollback":
        do_rollback()
        sys.exit(0)
    elif cmd == "verify":
        sys.exit(0 if verify() else 1)
    else:
        raise SystemExit("用法: j35_install.py {install|rollback|verify}")
