# -*- coding: utf-8 -*-
"""fix342 自测：5.3.2 字段级历史/撤销（真实 Store 内存沙箱）+ 5.3.7 一键回原厂（临时 fake game 目录）.

不写 F:、不启 HTTP、无 GUI。用法：runtime\\python\\python.exe selftest_fix342.py
"""
import sys, os, json, time, tempfile, shutil, hashlib
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wtlib as W
import server
from app import runtime as _rt
from app.store import drafts as _drafts
from app.store import save as save_mod
from app.webapi.handlers_post import PostRoutesMixin
from app.webapi.handlers_get import GetRoutesMixin
from app.webapi import routes as _routes

FAIL = []
def chk(name, cond, detail=""):
    print(("  [OK]   " if cond else "  [FAIL] ") + name + ((" — " + str(detail)) if detail not in ("", None) else ""))
    if not cond:
        FAIL.append(name)

def sha(b):
    return hashlib.sha256(b).hexdigest() if isinstance(b, bytes) else hashlib.sha256(str(b).encode()).hexdigest()

class FakeH:
    def __init__(self, path="/"):
        self.path = path; self.last = None
    def _send(self, code, obj, *a, **k):
        self.last = (int(code), obj); return self.last

def save(h, changes, **extra):
    p = {"changes": changes}; p.update(extra)
    return PostRoutesMixin._route_post_6(h, "/api/save", p)

def hist_get(q=""):
    h = FakeH("/api/history" + (("?" + q) if q else ""))
    return GetRoutesMixin._route_get_history(h, h.path)

def undo(payload):
    return PostRoutesMixin._route_post_history_undo(FakeH("/api/history/undo"), "/api/history/undo", payload)

def icon_of(st, unit="f_15ex", slot=1, preset="aim_9m_slot1"):
    try:
        rel = st.unit_rel(unit)[1]; t = st.aces.load(rel); ws = W.first(t, "WeaponSlots")
        for sl in W.all_of(ws, "WeaponSlot"):
            if W.num_plain(W.gv(sl, "index")) != slot: continue
            for pr in W.all_of(sl, "WeaponPreset"):
                if W.gvt(pr, "name") == preset: return W.gvt(pr, "iconType")
    except Exception:
        pass
    return None

def main():
    tmp = Path(tempfile.mkdtemp(prefix="fix342_"))
    old = {"GAME": W.GAME, "ACES": W.ACES, "CHAR": W.CHAR, "LANG": W.LANG, "BASE_ACES": W.BASE_ACES,
           "MANIFEST": W.MANIFEST, "WT_HOME": W.WT_HOME, "HISTFILE": save_mod.FIELD_HISTORY_FILE,
           "DRAFTS": _drafts.DRAFTS_DIR, "RT": _rt.STORE}
    old_rgi = W._running_game_images
    try:
        # ================= A. 字段级历史 / 撤销（真实 Store.boot + 真实 /api/save handler） =================
        print("\n[A] 历史记录（真实 save → history_record_apply）")
        _drafts.DRAFTS_DIR = tmp / "drafts_real"
        save_mod.FIELD_HISTORY_FILE = tmp / "field-history.json"
        st = server.Store(); st.boot()
        if not st.ready:
            print("Store 未就绪"); return 1
        _rt.STORE = st
        h = FakeH()
        base_icon = icon_of(st)
        CH = lambda icon: {"kind": "hardpoint_set_emitter", "unit": "f_15ex", "slotIndex": 1, "preset": "aim_9m_slot1", "iconType": icon}
        code, rep = save(h, [CH("fix342_iconA")])
        chk("save A → 200 + history.recorded>=1", code == 200 and rep.get("ok") is True and int(rep.get("historyRecorded") or 0) >= 1, (code, rep.get("ok"), rep.get("historyRecorded"), rep.get("historyError")))
        chk("field-history.json 落盘：schema/entries/batchId/nextId", (tmp / "field-history.json").is_file()
            and (lambda d: d.get("schema") == "wtmodtool-field-history-v1" and len(d.get("entries") or []) >= 1 and d["entries"][0].get("batchId") and d.get("nextId", 0) >= 1)(json.loads((tmp / "field-history.json").read_text(encoding="utf-8"))))
        hg = hist_get()
        items = (hg[1] or {}).get("items") or []
        eA = next((e for e in items if e.get("new") == "fix342_iconA" and e.get("op") == "changed"), None)
        chk("GET /api/history：有 iconType 记录，old=原值、new=fix342_iconA、field/target/container/path/tokens 齐全",
            eA is not None and eA.get("old") == base_icon and eA.get("field") and (eA.get("target") or {}).get("preset") == "aim_9m_slot1"
            and eA.get("container") == "aces" and "f_15ex" in (eA.get("path") or "") and eA.get("tokens"), {k: (eA or {}).get(k) for k in ("id", "old", "new", "field", "unit")})
        hq = hist_get("unit=f_15ex&limit=20"); hn = hist_get("unit=no_such_unit_zzz")
        chk("GET /api/history?unit=f_15ex 命中；不存在 unit 过滤为 0", len((hq[1] or {}).get("items") or []) >= 1 and len((hn[1] or {}).get("items") or []) == 0, (len((hq[1] or {}).get("items") or []), len((hn[1] or {}).get("items") or [])))
        chk("内存当前值=fix342_iconA；pending 有该项", icon_of(st) == "fix342_iconA" and st.pending().get("count", 0) >= 1)

        print("\n[B] 单条撤销 → 写回 old / pending 变化 / 再撤销失败")
        code, ur = undo({"id": eA["id"]})
        chk("POST /api/history/undo {id} → 200 ok、undone 含该 id、pendingCount=0",
            code == 200 and ur.get("ok") is True and len(ur.get("undone") or []) == 1 and ur.get("pendingCount") == 0, (code, ur.get("ok"), ur.get("undone"), ur.get("pendingCount"), ur.get("error")))
        chk("撤销后内存值回到原值、pending 清空、历史条目标记 undone",
            icon_of(st) == base_icon and st.pending().get("count") == 0 and any(e.get("id") == eA["id"] and e.get("undone") is True for e in (hist_get()[1].get("items") or [])))
        code, ur2 = undo({"id": eA["id"]})
        chk("同一条再撤销 → ok=False 明确失败（不改）", ur2.get("ok") is False and ur2.get("failed"), (ur2.get("ok"), ur2.get("error")))

        print("\n[C] 多步（A→B）与『撤销上一步』（last 批）逆序回退")
        save(h, [CH("fix342_iconA")]); save(h, [CH("fix342_iconB")])
        hh = hist_get()[1].get("items") or []
        b2 = next((e for e in hh if e.get("new") == "fix342_iconB"), None)
        b1 = next((e for e in hh if e.get("new") == "fix342_iconA" and e.get("undone") is False), None)
        chk("两批记录：B 批 old=iconA、new=iconB；A 批 old=原值", b2 is not None and b2.get("old") == "fix342_iconA" and b1 is not None, (b2 or {}).get("old"))
        # 冲突：在 B 已应用时直接撤销较早的 A 批
        code, uc = undo({"id": b1["id"]}) if b1 else (0, {})
        chk("冲突保护：当前=iconB，直接撤销旧 A 批 → 拒绝（当前值已被后续修改），值不变",
            uc.get("ok") is False and "已被后续修改" in str(uc.get("error") or "") and icon_of(st) == "fix342_iconB", (uc.get("ok"), uc.get("error")))
        code, ul = undo({"last": True})
        chk("undo last（最近一批 B）→ ok；内存回到 iconA；pending 仍 1 项（相对原值）",
            ul.get("ok") is True and icon_of(st) == "fix342_iconA" and st.pending().get("count") == 1, (ul.get("ok"), icon_of(st), ul.get("pendingCount"), ul.get("error")))
        code, ul2 = undo({"last": True})
        chk("再 undo last（A 批）→ 内存回原值；pending 0；所有 changed 记录已 undone",
            ul2.get("ok") is True and icon_of(st) == base_icon and st.pending().get("count") == 0 and all(e.get("undone") for e in (hist_get()[1].get("items") or []) if e.get("op") == "changed"), (ul2.get("ok"), icon_of(st), ul2.get("pendingCount"), ul2.get("error")))

        print("\n[D] 失败不改 / 结构类拒绝 / 环形上限 / 保存回归")
        n_hist = (hist_get()[1] or {}).get("total")
        code, rep_bad = save(h, [{"kind": "no_such_kind_fix342_xyz", "unit": "f_15ex"}])
        chk("保存失败（未知 kind）→ ok=False 且不新增历史", rep_bad.get("ok") is False and (hist_get()[1] or {}).get("total") == n_hist, (rep_bad.get("ok"), (hist_get()[1] or {}).get("total"), n_hist))
        d = json.loads((tmp / "field-history.json").read_text(encoding="utf-8"))
        d["entries"].append({"id": "h9999", "batchId": "bX", "ts": "2026-12-20 00:00:00", "tsMs": 0, "kind": "test", "unit": "x",
                             "ctx": "x", "target": {"unit": "x"}, "container": "aces", "path": "nope", "label": "x", "field": "x",
                             "op": "added", "old": None, "new": 1, "tokens": [["a", 0, False]], "undone": False})
        (tmp / "field-history.json").write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        code, us = undo({"id": "h9999"})
        chk("结构类记录（op=added）撤销 → 拒绝并提示用待改动预览；不改变内存", us.get("ok") is False and "结构" in str(us.get("error") or "") and icon_of(st) == base_icon, (us.get("ok"), us.get("error")))
        # 环形：临时改小常量测试 prune
        old_kb, old_kf = save_mod.HISTORY_KEEP_BATCHES, save_mod.HISTORY_KEEP_FIELDS
        try:
            save_mod.HISTORY_KEEP_BATCHES = 2; save_mod.HISTORY_KEEP_FIELDS = 3
            dd = {"entries": [{"id": "h%d" % i, "batchId": "b%d" % (i // 2), "op": "changed"} for i in range(10)]}
            st._hist_prune(dd)
            chk("环形上限：最多 2 批 / 3 字段（从最旧删）→ 仅保留 h7,h8,h9（b3/b4）", len(dd["entries"]) == 3 and [e["id"] for e in dd["entries"]] == ["h7", "h8", "h9"], [e["id"] for e in dd["entries"]])
        finally:
            save_mod.HISTORY_KEEP_BATCHES, save_mod.HISTORY_KEEP_FIELDS = old_kb, old_kf
        chk("路由表：GET /api/history、POST /api/history/undo、GET /api/factory-reset/info、POST /api/factory-reset",
            any(fn(None, "/api/history") and nm == "_route_get_history" for fn, nm in _routes._GET_ROUTES)
            and any(fn(None, "/api/history/undo") and nm == "_route_post_history_undo" for fn, nm in _routes._POST_ROUTES)
            and any(fn(None, "/api/factory-reset/info") and nm == "_route_get_factory_info" for fn, nm in _routes._GET_ROUTES)
            and any(fn(None, "/api/factory-reset") and nm == "_route_post_factory_reset" for fn, nm in _routes._POST_ROUTES))

        # ================= E. 一键回原厂（临时 fake game；不触碰真实 F:） =================
        print("\n[E] 一键回原厂：预检 / 确认门 / mock 执行 / 回滚")
        g = tmp / "fakegame"; (g / "client" / "win64").mkdir(parents=True); (g / "client-base-placeholder").mkdir()
        (g / "data" / "client-base" / "9.9.9").mkdir(parents=True); (g / "work" / "backups").mkdir(parents=True)
        (g / "tools").mkdir(); (g / "Mod" / "noloadoutbr").mkdir(parents=True); (g / "Mod" / "historical_br").mkdir(); (g / "Mod" / "Examples").mkdir()
        home = tmp / "fakehome"; (home / "data" / "drafts").mkdir(parents=True)
        cur = {"aces": b"ACE-CUR", "char": b"CHAR-CUR", "lang": b"LANG-CUR", "gui": b"GUI-CUR", "game": b"GAME-CUR"}
        for n, b in cur.items(): (g / "client" / (n + ".vromfs.bin")).write_bytes(b)
        (g / "client" / "win64" / "aces.exe").write_bytes(b"EXE-CUR"); (g / "client" / "win64" / "cefprocess.exe").write_bytes(b"CEF-CUR")
        base = g / "data" / "client-base" / "9.9.9" / "aces.vromfs.bin"; base.write_bytes(b"ACE-BASE")
        (g / "work" / "backups" / "aces-original.vromfs.bin").write_bytes(b"ACE-ORIG")
        (g / "work" / "backups" / "gui-original.vromfs.bin").write_bytes(b"GUI-ORIG")
        (g / "work" / "backups" / "game-original.vromfs.bin").write_bytes(b"GAME-ORIG")
        (g / "tools" / "rebuild_mod_resources.py").write_text("# patched\n# [WT-TOOL-ACESACL]\ndef _repair_aces_acl(): pass\n", encoding="utf-8")
        (g / "tools" / "rebuild_mod_resources.py.bak-wttool").write_text("# original rebuild script\ndef original(): pass\n", encoding="utf-8")
        (g / "Mod" / "noloadoutbr" / "mod.json").write_text('{"id":"noloadoutbr"}', encoding="utf-8")
        (g / "Mod" / "historical_br" / "x.json").write_text("{}", encoding="utf-8")
        (g / "Mod" / "config.json").write_text(json.dumps({"enabled": {"noloadoutbr": True, "historical_br": True}}), encoding="utf-8")
        (g / "data" / "unit-catalog.json").write_text("{}", encoding="utf-8")
        m0 = {"clientVersion": "9.9.9"}
        for key, label in list(W.INTEGRITY_ITEMS) + list(W.NATIVE_EXTRA_ITEMS):
            rel = str(label).replace("\\", "/"); p = g / rel
            if not p.is_file(): p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(("X-" + key).encode())
            m0[key] = sha(p.read_bytes())
        m0["resourceBuild"] = {"baseAcesArchive": "data/client-base/9.9.9/aces.vromfs.bin", "baseAcesSHA256": sha(base.read_bytes())}
        W.GAME = g; W.ACES = g / "client" / "aces.vromfs.bin"; W.CHAR = g / "client" / "char.vromfs.bin"; W.LANG = g / "client" / "lang.vromfs.bin"
        W.BASE_ACES = base; W.MANIFEST = g / "data" / "client-build.json"; W.WT_HOME = home
        W.MANIFEST.write_text(json.dumps(m0, ensure_ascii=False, indent=1), encoding="utf-8")
        for n in ("_custom_weapons.json", "_change_country.json", "_cross_nation.json", "_ammo_unlocks.json", "config.json"):
            (g / n).write_text('{"keep":true}', encoding="utf-8")
        (home / "data" / "drafts" / "current.json").write_text("{}", encoding="utf-8")
        (home / "data" / "field-history.json").write_text("{}", encoding="utf-8")
        (home / "data" / "install-history.json").write_text("[]", encoding="utf-8")
        W._running_game_images = lambda: []
        plan = W.factory_reset_plan()
        cont = {c["name"]: c for c in plan["containers"]}
        chk("预检：aces/gui/game 有原厂基线（work/backups/*-original），char/lang 缺基线（missing）",
            plan["available"] == ["aces", "gui", "game"] and plan["missing"] == ["char", "lang"]
            and cont["aces"]["baselineKind"] == "true-original" and cont["gui"]["available"] and cont["game"]["available"], (plan["available"], plan["missing"]))
        chk("预检：rebuild 补丁可还原（.bak-wttool）；Mod/noloadoutbr 存在；state 3 文件存在；用户数据保留清单",
            plan["rebuild"]["patched"] and plan["rebuild"]["restorable"] and plan["mod"]["noloadoutbr"] is True
            and all(plan["state"][k]["exists"] for k in ("draftCurrent", "fieldHistory", "installHistory"))
            and any("_custom_weapons.json" in x for x in plan["keptUserData"]) and "wt_cross_nation" not in (plan.get("missing") or []))
        chk("dry-run 不改任何文件", W.factory_reset(apply=False)["dryRun"] is True and (g / "client" / "aces.vromfs.bin").read_bytes() == b"ACE-CUR")
        bad = W.factory_reset(apply=True, confirm="")
        chk("apply=True 但 confirm 不对 → 拒绝，不改文件", bad.get("ok") is False and bad.get("code") == "confirm_required" and (g / "client" / "aces.vromfs.bin").read_bytes() == b"ACE-CUR")
        rep = W.factory_reset(apply=True, confirm="RESET")
        chk("confirm=RESET → 成功；applied=aces,gui,game；skipped=char,lang（保持现状不篡改）",
            rep.get("ok") is True and rep.get("applied") == ["aces", "gui", "game"] and rep.get("skipped") == ["char", "lang"]
            and (g / "client" / "aces.vromfs.bin").read_bytes() == b"ACE-ORIG" and (g / "client" / "gui.vromfs.bin").read_bytes() == b"GUI-ORIG"
            and (g / "client" / "game.vromfs.bin").read_bytes() == b"GAME-ORIG" and (g / "client" / "char.vromfs.bin").read_bytes() == b"CHAR-CUR"
            and (g / "client" / "lang.vromfs.bin").read_bytes() == b"LANG-CUR", (rep.get("ok"), rep.get("applied"), rep.get("skipped"), rep.get("error")))
        chk("还原 rebuild 补丁（← .bak-wttool）；移除 Mod/noloadoutbr + config.enabled.noloadoutbr；其它 Mod 保留",
            "original rebuild script" in (g / "tools" / "rebuild_mod_resources.py").read_text(encoding="utf-8")
            and not (g / "Mod" / "noloadoutbr").exists() and "noloadoutbr" not in (json.loads((g / "Mod" / "config.json").read_text(encoding="utf-8")).get("enabled") or {})
            and "historical_br" in (json.loads((g / "Mod" / "config.json").read_text(encoding="utf-8")).get("enabled") or {})
            and (g / "Mod" / "historical_br" / "x.json").is_file())
        chk("清空工具 state 三文件；用户数据保留（_custom_weapons 等 5 个文件仍在）",
            not (home / "data" / "drafts" / "current.json").exists() and not (home / "data" / "field-history.json").exists()
            and not (home / "data" / "install-history.json").exists() and all((g / n).is_file() for n in ("_custom_weapons.json", "_change_country.json", "_cross_nation.json", "_ammo_unlocks.json", "config.json")))
        safes = list((g / "work").glob("_before-factoryreset-*"))
        sb = safes[0] if safes else None
        chk("安全备份 work/_before-factoryreset-* 存在 + .pinned + backup.json files + changes.json action=factory-reset",
            sb is not None and (sb / ".pinned").is_file() and (sb / "backup.json").is_file() and (sb / "changes.json").is_file()
            and "aces.vromfs.bin" in (json.loads((sb / "backup.json").read_text(encoding="utf-8")).get("files") or {})
            and json.loads((sb / "changes.json").read_text(encoding="utf-8")).get("action") == "factory-reset"
            and (sb / "aces.vromfs.bin").read_bytes() == b"ACE-CUR", str(sb))
        chk("完整性门禁通过（integrity.ok=True）", (rep.get("integrity") or {}).get("ok") is True, rep.get("integrity"))
        # 失败回滚：native_integrity_text 抛错 → 恢复所有容器/脚本/config；noloadoutbr 目录也恢复
        # 先把状态改回「还有可回原厂的东西」：容器 ORIG2、补丁版脚本、noloadoutbr、config 键
        (g / "client" / "aces.vromfs.bin").write_bytes(b"ACE-ORIG2")
        (g / "client" / "gui.vromfs.bin").write_bytes(b"GUI-ORIG2")
        (g / "client" / "game.vromfs.bin").write_bytes(b"GAME-ORIG2")
        (g / "tools" / "rebuild_mod_resources.py").write_text("# patched2\n# [WT-TOOL-ACESACL]\ndef _repair_aces_acl(): pass\n", encoding="utf-8")
        (g / "Mod" / "noloadoutbr").mkdir(parents=True, exist_ok=True)
        (g / "Mod" / "noloadoutbr" / "mod.json").write_text('{"id":"noloadoutbr"}', encoding="utf-8")
        (g / "Mod" / "config.json").write_text(json.dumps({"enabled": {"noloadoutbr": True, "historical_br": True}}), encoding="utf-8")
        real_nit = W.native_integrity_text
        try:
            W.native_integrity_text = lambda m: (_ for _ in ()).throw(RuntimeError("fake integrity boom"))
            rep2 = W.factory_reset(apply=True, confirm="RESET")
        finally:
            W.native_integrity_text = real_nit
        chk("失败路径：ok=False、rolledBack=True；容器/脚本/config/noloadoutbr 全部回到执行前",
            rep2.get("ok") is False and rep2.get("rolledBack") is True
            and (g / "client" / "aces.vromfs.bin").read_bytes() == b"ACE-ORIG2"
            and "patched2" in (g / "tools" / "rebuild_mod_resources.py").read_text(encoding="utf-8")
            and (g / "Mod" / "noloadoutbr" / "mod.json").is_file()
            and "noloadoutbr" in (json.loads((g / "Mod" / "config.json").read_text(encoding="utf-8")).get("enabled") or {})
            and (g / "client" / "gui.vromfs.bin").read_bytes() == b"GUI-ORIG2",
            (rep2.get("rolledBack"), rep2.get("error"), (g / "client" / "aces.vromfs.bin").read_bytes()))
    except Exception:
        import traceback; traceback.print_exc(); FAIL.append("exception")
    finally:
        W._running_game_images = old_rgi
        for k, v in (("GAME", old["GAME"]), ("ACES", old["ACES"]), ("CHAR", old["CHAR"]), ("LANG", old["LANG"]),
                     ("BASE_ACES", old["BASE_ACES"]), ("MANIFEST", old["MANIFEST"]), ("WT_HOME", old["WT_HOME"])):
            try: setattr(W, k, v)
            except Exception: pass
        save_mod.FIELD_HISTORY_FILE = old["HISTFILE"]; _drafts.DRAFTS_DIR = old["DRAFTS"]; _rt.STORE = old["RT"]
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n==== " + ("全部通过" if not FAIL else ("失败 %d 项: %s" % (len(FAIL), FAIL))) + " ====")
    return 0 if not FAIL else 1

if __name__ == "__main__":
    sys.exit(main())
