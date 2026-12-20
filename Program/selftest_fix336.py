# -*- coding: utf-8 -*-
"""fix336 回归自测（对应《WTModTool-修复建议》Phase 0；纯内存，不装机、不写游戏文件）。

覆盖：
  A) 3.1 新实例第一次 nest_rack 不崩（_mod_weapons=None → _mod_weapon_set()）
  B) 3.2 weapon_trigger 嵌套 container 递归（ATGM/火箭/炸弹；深度上限+环检测；默认 loader）
  C) 3.3 hardpoint_add_ammo 模板按类别/弹药族选，iconType 取被挂弹药，emitter 不落火箭巢；
        hardpoint_set_emitter 可选 iconType
  D) 3.4 set_container_bullets：bullets + amountPerTier + wpcost totalBombCount/Mass + _default 孪生；
        rack_set_ammo 与 weapon_mag 都走它
  E) 3.6 _preflight 用统一游戏/启动器进程名单 + 容器独占占用检查
  F) 3.7 restore 入口先查游戏/启动器（在跑/被占用直接拒绝，不创建 _before-restore-*）
  G) 3.5 _adopt_untouched 返回差异清单+警告（不再静默；临时目录里测，不碰真实清单）
用法：runtime\\python\\python.exe selftest_fix336.py
注意：A 会临时写 _custom_weapons.json（nest_rack→custom_weapon 的配方持久化），finally 还原原文。
"""
import sys, os, json, copy, time, tempfile, shutil
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wtlib as W
import server
from app.core import PROGRAM_DIR, wpcost_weapon_key

FAIL = []
def chk(name, cond, detail=""):
    print(("  [OK]   " if cond else "  [FAIL] ") + name + ((" — " + str(detail)) if detail not in ("", None) else ""))
    if not cond:
        FAIL.append(name)

def _d(**kw):
    d = W.DictSection()
    for k, v in kw.items():
        d[W.Name.of(k)] = v if isinstance(v, list) else [v]
    return d

def _containers_loader(st, extra=None):
    ext = dict(extra or {})
    def load(rel):
        if rel in ext:
            return ext[rel]
        try:
            r = st.aces.resolve(rel)
            return st.aces.load(r) if r else None
        except Exception:
            return None
    return load

def main():
    RF = PROGRAM_DIR / "_custom_weapons.json"
    rf_bak = RF.read_text(encoding="utf-8") if RF.is_file() else None
    st = server.Store(); st.boot()
    if not st.ready:
        print("Store 未就绪"); return 1
    try:
        print("\n[A] 3.1 新实例第一次 nest_rack（_mod_weapons=None）")
        chk("boot 后 _mod_weapons 为 None（旧代码 set(None) 必崩的前置）", getattr(st, "_mod_weapons", "?") is None, repr(getattr(st, "_mod_weapons", "?")))
        RACK = "gamedata/weapons/containers/aero_3b_aim9b.blk"
        AMMO = "gamedata/weapons/rocketguns/us_agm_84h_slam_er.blk"
        GROUP = "fix336_qa_grp"
        r = st._apply_one("nest_rack", {"unit": "f_15ex", "rackBlk": RACK, "ammoBlk": AMMO,
                                       "layers": 1, "slots": [1, 2], "groupName": GROUP})
        chk("新实例第一次 nest_rack 成功（不再 TypeError）", r.get("group") == GROUP and len(r.get("mounted", [])) == 2, (r.get("group"), r.get("mounted")))
        chk("每挂点 2^2=4 发、总 8", r.get("perSlotTotal") == 4 and r.get("total") == 8, (r.get("perSlotTotal"), r.get("total")))
        load = _containers_loader(st)
        chain = r.get("chain", [])
        chk("chain 2 层容器：blk 引用关系正确",
            len(chain) == 2 and (W.gvt(st.aces.load(st.aces.resolve(chain[1])), "blk") or "") == chain[0]
            and (W.gvt(st.aces.load(st.aces.resolve(chain[0])), "blk") or "") == st.aces.resolve(AMMO), [x.rsplit("/", 1)[-1] for x in chain])
        c0 = st.aces.load(st.aces.resolve(chain[0])); c1 = st.aces.load(st.aces.resolve(chain[1]))
        chk("嵌套 AGM-84H → 外层/内层 container trigger=atgm（以前 aam）",
            W.gvt(c0, "trigger") == "atgm" and W.gvt(c1, "trigger") == "atgm",
            (W.gvt(c0, "trigger"), W.gvt(c1, "trigger")))
        chk("递归 weapon_trigger（内层→外层）都=atgm", W.weapon_trigger(c0, chain[0], loader=load) == "atgm"
            and W.weapon_trigger(c1, chain[1], loader=load) == "atgm")
        chk("嵌套容器 amountPerTier 跟随 bullets=2", W.num_plain(W.gv(c0, "amountPerTier")) == 2 and W.num_plain(W.gv(c1, "amountPerTier")) == 2,
            (W.num_plain(W.gv(c0, "amountPerTier")), W.num_plain(W.gv(c1, "amountPerTier"))))
        need_icon = W.gvt(st.aces.load(st.aces.resolve(AMMO)), "iconType") or ""
        rn = W.rocket_of(st.aces.load(st.aces.resolve(AMMO)))
        need_icon = need_icon or (W.gvt(rn, "iconType") if rn else "")
        chk("容器 iconType 取目标弹药（AGM-84H → %s）" % need_icon, W.gvt(c0, "iconType") == need_icon and W.gvt(c1, "iconType") == need_icon,
            (W.gvt(c0, "iconType"), W.gvt(c1, "iconType")))
        # 新挂点预设：trigger/icon/emitter
        urel = st.unit_rel("f_15ex"); urel = urel[1] if isinstance(urel, (tuple, list)) else urel
        ut = st.aces.load(urel); wsl = W.first(ut, "WeaponSlots")
        newp = None
        for sl in W.all_of(wsl, "WeaponSlot"):
            if W.num_plain(W.gv(sl, "index")) != 1:
                continue
            for pr in W.all_of(sl, "WeaponPreset"):
                if W.gvt(pr, "name") == GROUP + "_s1":
                    newp = pr
        chk("新挂点预设存在 fix336_qa_grp_s1", isinstance(newp, dict))
        if isinstance(newp, dict):
            w = W.first(newp, "Weapon")
            chk("新预设 trigger=atgm、iconType=目标弹药 icon", W.gvt(w, "trigger") == "atgm" and W.gvt(newp, "iconType") == need_icon,
                (W.gvt(w, "trigger"), W.gvt(newp, "iconType")))
            _em = (W.gvt(w, "emitter") or "")
            chk("长钉/AGM 类外层容器 emitter 不落火箭巢（取同类别 launcher 预设）", _em == "us_lau118_launcher_001" and "aero_7" not in _em, _em)
        # 失败回滚：不存在的挂点 → 抛错且 _mod_weapons 恢复为 set（不是 None） / 文件还原
        _paths0 = set(st.aces.paths()); _rf0 = RF.read_text(encoding="utf-8")
        _err = None
        try:
            st._apply_one("nest_rack", {"unit": "f_15ex", "rackBlk": RACK, "ammoBlk": AMMO, "layers": 0,
                                       "slots": [999], "groupName": "fix336_qa_bad"})
        except Exception as e:
            _err = e
        chk("非法挂点报错且回滚不落盘（_custom_weapons 原文还原 / aces 无新成员）",
            _err is not None and RF.read_text(encoding="utf-8") == _rf0 and set(st.aces.paths()) == _paths0, repr(_err)[:80])

        print("\n[B] 3.2 weapon_trigger 嵌套递归/环/深度")
        cont = st.aces.load(st.aces.resolve(RACK))
        lf_atgm = st.aces.load(st.aces.resolve(AMMO))
        lf_bomb = st.aces.load(st.aces.resolve("gamedata/weapons/bombguns/us_1000lb_anm65a1.blk"))
        lf_rocket = _d(rocket=_d(bulletType=W.Str("rocket")))
        def _nest_leaf(leaf_rel, leaf_tree=None):
            inner = copy.deepcopy(cont); W.set_str(inner, "blk", leaf_rel)
            outer = copy.deepcopy(cont); W.set_str(outer, "blk", "gamedata/weapons/containers/__fix336_inner.blk")
            ex = {"gamedata/weapons/containers/__fix336_inner.blk": inner}
            if leaf_tree is not None:
                ex[leaf_rel] = leaf_tree
            return outer, _containers_loader(st, ex)
        o, ld = _nest_leaf(AMMO, lf_atgm)
        chk("嵌套 2 层 container → ATGM trigger=atgm", W.weapon_trigger(o, "gamedata/weapons/containers/__fix336_outer.blk", loader=ld) == "atgm")
        o, ld = _nest_leaf("gamedata/weapons/bombguns/us_1000lb_anm65a1.blk", lf_bomb)
        chk("嵌套 2 层 container → 炸弹 trigger=bombs", W.weapon_trigger(o, "gamedata/weapons/containers/__fix336_outer.blk", loader=ld) == "bombs")
        o, ld = _nest_leaf("gamedata/weapons/rocketguns/__fix336_fake_rocket.blk", lf_rocket)
        chk("嵌套 2 层 container → 火箭 trigger=rockets", W.weapon_trigger(o, "gamedata/weapons/containers/__fix336_outer.blk", loader=ld) == "rockets")
        # 默认 loader（不传 loader → 懒打开 aces 读真实弹药）
        o_def = copy.deepcopy(cont); W.set_str(o_def, "blk", AMMO)
        chk("默认 loader（wtlib 懒打开 aces）也能递归 → atgm", W.weapon_trigger(o_def, "gamedata/weapons/containers/__fix336_outer.blk") == "atgm")
        # 环：a → b → a
        a = _d(container=W.Int(1), blk=W.Str("gamedata/weapons/containers/__fix336_cyc_b.blk"), bullets=W.Int(2))
        b = _d(container=W.Int(1), blk=W.Str("gamedata/weapons/containers/__fix336_cyc_a.blk"), bullets=W.Int(2))
        t0 = time.time()
        tr_cyc = W.weapon_trigger(a, "gamedata/weapons/containers/__fix336_cyc_a.blk",
                                  loader=_containers_loader(st, {"gamedata/weapons/containers/__fix336_cyc_a.blk": a,
                                                                 "gamedata/weapons/containers/__fix336_cyc_b.blk": b}))
        chk("环检测：a↔b 不死循环（立即返回触发串）", isinstance(tr_cyc, str) and time.time() - t0 < 2.0, (tr_cyc, round(time.time() - t0, 2)))
        # 超深链：7 层 > 上限 6
        ex = {}
        for i in range(7):
            nm = "gamedata/weapons/containers/__fix336_deep_%d.blk" % i
            nxt = ("gamedata/weapons/containers/__fix336_deep_%d.blk" % (i + 1)) if i < 6 else "gamedata/weapons/bombguns/us_1000lb_anm65a1.blk"
            ex[nm] = _d(container=W.Int(1), blk=W.Str(nxt), bullets=W.Int(2))
        t0 = time.time()
        tr_deep = W.weapon_trigger(ex["gamedata/weapons/containers/__fix336_deep_0.blk"], "gamedata/weapons/containers/__fix336_deep_0.blk",
                                   loader=_containers_loader(st, ex))
        chk("深度上限：7 层链不死循环、有界返回", isinstance(tr_deep, str) and time.time() - t0 < 2.0, (tr_deep, round(time.time() - t0, 2)))

        print("\n[C] 3.3 模板/图标/发射节点 + hardpoint_set_emitter iconType")
        r = st._apply_one("hardpoint_add_ammo", {"unit": "f_15ex", "blk": AMMO, "newId": "fix336_agm84_test", "slotIndex": 1})
        _np = None
        for sl in W.all_of(W.first(st.aces.load(urel), "WeaponSlots"), "WeaponSlot"):
            if W.num_plain(W.gv(sl, "index")) == 1:
                for pr in W.all_of(sl, "WeaponPreset"):
                    if W.gvt(pr, "name") == "fix336_agm84_test":
                        _np = pr
        w = W.first(_np, "Weapon") if isinstance(_np, dict) else None
        chk("AGM-84H 单弹新预设：icon 取弹药（不是模板 AIM-9 的 icon）、同类别发射节点",
            isinstance(_np, dict) and W.gvt(_np, "iconType") == need_icon and W.gvt(w, "emitter") == "us_lau118_launcher_001"
            and W.gvt(w, "trigger") == "atgm", (W.gvt(_np, "iconType") if isinstance(_np, dict) else None, W.gvt(w, "emitter") if isinstance(w, dict) else None))
        r = st._apply_one("hardpoint_add_ammo", {"unit": "f_15ex", "blk": "gamedata/weapons/rocketguns/us_aim_120c_5_default.blk",
                                                 "newId": "fix336_aim120_test", "slotIndex": 2})
        _np2 = None
        for sl in W.all_of(W.first(st.aces.load(urel), "WeaponSlots"), "WeaponSlot"):
            if W.num_plain(W.gv(sl, "index")) == 2:
                for pr in W.all_of(sl, "WeaponPreset"):
                    if W.gvt(pr, "name") == "fix336_aim120_test":
                        _np2 = pr
        w2 = W.first(_np2, "Weapon") if isinstance(_np2, dict) else None
        ammo_tree = st.aces.load(st.aces.resolve("gamedata/weapons/rocketguns/us_aim_120c_5_default.blk"))
        ammo_icon = W.gvt(W.rocket_of(ammo_tree), "iconType")
        chk("AIM-120 族新预设：模板选同族 aim_120（emitter=aim_120a_001，不是 aim_9m 的 aim_9_001）；icon 取弹药",
            isinstance(_np2, dict) and W.gvt(w2, "emitter") == "aim_120a_001" and W.gvt(_np2, "iconType") == ammo_icon,
            (W.gvt(w2, "emitter") if isinstance(w2, dict) else None, W.gvt(_np2, "iconType") if isinstance(_np2, dict) else None, ammo_icon))
        # hardpoint_set_emitter 可选 iconType（只改 icon 也行）
        rr = st._apply_one("hardpoint_set_emitter", {"unit": "f_15ex", "slotIndex": 1, "preset": "fix336_agm84_test",
                                                    "iconType": "fix336_test_icon"})
        _np3 = None
        for sl in W.all_of(W.first(st.aces.load(urel), "WeaponSlots"), "WeaponSlot"):
            if W.num_plain(W.gv(sl, "index")) == 1:
                for pr in W.all_of(sl, "WeaponPreset"):
                    if W.gvt(pr, "name") == "fix336_agm84_test":
                        _np3 = pr
        chk("hardpoint_set_emitter 可只改 iconType（API 入口）", isinstance(_np3, dict) and W.gvt(_np3, "iconType") == "fix336_test_icon"
            and W.gvt(W.first(_np3, "Weapon"), "emitter") == "us_lau118_launcher_001", rr)

        print("\n[D] 3.4 set_container_bullets（rack_set_ammo + weapon_mag + twin）")
        CB = "gamedata/weapons/containers/us_lau118_launcher_agm_88c.blk"
        crel = st.aces.resolve(CB)
        ctree = st.aces.load(crel)
        node, _ = st._mount_ammo_node(crel)
        one_mass = W.num_plain(W.gv(node, "mass"))
        r = st._apply_one("rack_set_ammo", {"unit": "f_15ex", "rackBlk": CB, "ammoBlk": "gamedata/weapons/rocketguns/us_agm_88c.blk", "bullets": 3})
        wc = st.char.load(W.WPC); ws2 = W.first(W.first(wc, st.wpcost_key("f_15ex")), "weapons")
        e = W.first(ws2, wpcost_weapon_key(crel))
        chk("rack_set_ammo bullets=3 → 容器 bullets/amountPerTier=3", W.num_plain(W.gv(ctree, "bullets")) == 3 and W.num_plain(W.gv(ctree, "amountPerTier")) == 3,
            (W.num_plain(W.gv(ctree, "bullets")), W.num_plain(W.gv(ctree, "amountPerTier"))))
        chk("wpcost totalBombCount=3、totalBombRocketMass=3×mass(%.2f)" % (one_mass * 3),
            isinstance(e, dict) and W.num_plain(W.gv(e, "totalBombCount")) == 3 and abs((W.num_plain(W.gv(e, "totalBombRocketMass")) or 0) - one_mass * 3) < 0.05,
            (W.num_plain(W.gv(e, "totalBombCount")) if isinstance(e, dict) else None, W.num_plain(W.gv(e, "totalBombRocketMass")) if isinstance(e, dict) else None))
        r = st._apply_one("weapon_mag", {"unit": "f_15ex", "blk": CB, "bullets": 5})
        ctree = st.aces.load(crel); e = W.first(ws2, wpcost_weapon_key(crel))
        chk("weapon_mag bullets=5 → bullets/amountPerTier=5 且 wpcost count=5/mass=5×mass",
            W.num_plain(W.gv(ctree, "bullets")) == 5 and W.num_plain(W.gv(ctree, "amountPerTier")) == 5
            and W.num_plain(W.gv(e, "totalBombCount")) == 5 and abs((W.num_plain(W.gv(e, "totalBombRocketMass")) or 0) - one_mass * 5) < 0.05,
            (W.num_plain(W.gv(ctree, "amountPerTier")), W.num_plain(W.gv(e, "totalBombCount")), W.num_plain(W.gv(e, "totalBombRocketMass"))))
        # _default 孪生：内存里造一个命名孪生，同一 helper 同步两棵树
        twin_rel = crel[:-4] + "_default.blk"
        if not st.aces.resolve(twin_rel):
            st.aces.put_new(twin_rel, copy.deepcopy(ctree))
        st._weapon_twin_groups = None
        r = st._apply_one("rack_set_ammo", {"unit": "f_15ex", "rackBlk": CB, "ammoBlk": "gamedata/weapons/rocketguns/us_agm_88c.blk", "bullets": 4})
        tw = st.aces.load(twin_rel); ct2 = st.aces.load(crel)
        chk("_default 孪生同步：主 bullets/apt=4，孪生 bullets/apt=4",
            W.num_plain(W.gv(ct2, "bullets")) == 4 and W.num_plain(W.gv(ct2, "amountPerTier")) == 4
            and W.num_plain(W.gv(tw, "bullets")) == 4 and W.num_plain(W.gv(tw, "amountPerTier")) == 4,
            (W.num_plain(W.gv(ct2, "bullets")), W.num_plain(W.gv(ct2, "amountPerTier")), W.num_plain(W.gv(tw, "bullets")), W.num_plain(W.gv(tw, "amountPerTier"))))
        chk("containerSync 返回 twins 清单（供 UI/日志展示）", (r.get("containerSync") or {}).get("twins") is not None, (r.get("containerSync") or {}).get("twins"))

        print("\n[E] 3.6 _preflight 统一进程名单 + 容器占用")
        tmpd = Path(tempfile.mkdtemp(prefix="fix336_pf_")); cfile = tmpd / "aces.vromfs.bin"; cfile.write_bytes(b"x")
        class _P:
            container = cfile
        _orig_rg, _orig_xo = W._running_game_images, W._exclusive_open_probe
        try:
            W._running_game_images = lambda: ["WarThunderOffline.exe", "launcher.exe"]
            _e = None
            try:
                W.Installer([_P()])._preflight()
            except Exception as ex:
                _e = ex
            chk("预检识别离线 WarThunderOffline/launcher（不只 aces.exe）", _e is not None and "WarThunderOffline.exe" in str(_e) and "launcher.exe" in str(_e), str(_e)[:90])
            W._running_game_images = lambda: []
            W._exclusive_open_probe = lambda p: True
            _e = None
            try:
                W.Installer([_P()])._preflight()
            except Exception as ex:
                _e = ex
            chk("预检发现容器被占 → 拒绝并说明占用", _e is not None and "占用" in str(_e) and "aces.vromfs.bin" in str(_e), str(_e)[:90])
            W._exclusive_open_probe = lambda p: False
            inst = W.Installer([_P()]); inst._preflight()
            chk("进程未运行且容器可独占打开 → 预检通过", any("预检通过" in s for s in inst.report["steps"]), inst.report["steps"][-1:])
        finally:
            W._running_game_images, W._exclusive_open_probe = _orig_rg, _orig_xo
            shutil.rmtree(tmpd, ignore_errors=True)

        print("\n[F] 3.7 restore 入口预检（在跑/占用直接拒绝，不创建 safety 备份）")
        tmpb = Path(tempfile.mkdtemp(prefix="fix336_bak_"))
        try:
            _before = len(list(W.GAME.glob("work/_before-restore-*")))
            _orig_rg, _orig_xo, _orig_vb = W._running_game_images, W._exclusive_open_probe, W.verify_backup
            try:
                W._running_game_images = lambda: ["WarThunderOffline.exe"]
                _e = None
                try:
                    W.restore(str(tmpb))
                except Exception as ex:
                    _e = ex
                chk("restore：游戏/启动器在跑 → 入口直接拒绝（RuntimeError）", _e is not None and "WarThunderOffline.exe" in str(_e), str(_e)[:90])
                W._running_game_images = lambda: []
                W.verify_backup = lambda b: {"ok": True, "errors": [], "missing": []}
                W._exclusive_open_probe = lambda p: True
                _e2 = None
                try:
                    W.restore(str(tmpb))
                except Exception as ex:
                    _e2 = ex
                chk("restore：容器被占用 → 直接拒绝（未进写文件阶段）", _e2 is not None and "占用" in str(_e2), str(_e2)[:90])
            finally:
                W._running_game_images, W._exclusive_open_probe, W.verify_backup = _orig_rg, _orig_xo, _orig_vb
            _after = len(list(W.GAME.glob("work/_before-restore-*")))
            chk("被拒绝的 restore 不创建 _before-restore-*（未写任何文件）", _after == _before, (_before, _after))
        finally:
            shutil.rmtree(tmpb, ignore_errors=True)

        print("\n[G] 3.5 _adopt_untouched 差异清单 + 警告（临时目录）")
        tmpg = Path(tempfile.mkdtemp(prefix="fix336_adopt_"))
        _orig_game, _orig_man = W.GAME, W.MANIFEST
        try:
            W.GAME = tmpg
            (tmpg / "client/win64").mkdir(parents=True, exist_ok=True)
            (tmpg / "client/win64/aces.exe").write_bytes(b"actual-aces-bytes")
            W.MANIFEST = tmpg / "client-build.json"
            import hashlib as _hl
            actual = _hl.sha256(b"actual-aces-bytes").hexdigest()
            W.MANIFEST.write_text(json.dumps({"patchedSHA256": "deadbeef" * 8}, ensure_ascii=False), encoding="utf-8")
            inst = W.Installer([])
            ch = inst._adopt_untouched()
            _adj = inst.report.get("adoptUntouched") or []
            _msg = " ".join(inst.report.get("steps") or [])
            chk("_adopt_untouched 返回差异清单 & report['adoptUntouched']（不再静默）",
                ch == ["client/win64/aces.exe"] and len(_adj) == 1 and _adj[0].get("rel") == "client/win64/aces.exe"
                and _adj[0].get("manifest") == ("deadbeef" * 8)[:16] and _adj[0].get("actual") == actual[:16], _adj)
            chk("步骤日志明确提示「检测到未由本工具修改的文件与清单不一致」", "检测到未由本工具修改的文件与清单不一致" in _msg, _msg[:120])
            m2 = json.loads(W.MANIFEST.read_text(encoding="utf-8"))
            chk("清单已按实际文件更新（兼容旧行为）", str(m2.get("patchedSHA256")) == actual)
            inst2 = W.Installer([]); ch2 = inst2._adopt_untouched()
            chk("一致时不再产生差异/警告", ch2 == [] and not inst2.report.get("adoptUntouched"), (ch2, inst2.report.get("adoptUntouched")))
        finally:
            W.GAME, W.MANIFEST = _orig_game, _orig_man
            shutil.rmtree(tmpg, ignore_errors=True)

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
