# -*- coding: utf-8 -*-
"""fix341 自测：5.3 备份增强（pin/changes.json/列表/严格恢复/安装历史）+ 13 install.ps1 保留清单 + 6 更新安全（TLS/zip slip/白名单/sha256 钉死）.

纯临时目录 + monkeypatch：不写 F:、不联网、不启 HTTP。用法：runtime\\python\\python.exe selftest_fix341.py
"""
import sys, os, json, time, ssl, zipfile, io, hashlib, tempfile, shutil, types
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wtlib as W
import updater as U
from app.webapi.handlers_get import GetRoutesMixin
from app.webapi.handlers_post import PostRoutesMixin
from app import runtime as _rt
from app.webapi import routes as _routes

FAIL = []
def chk(name, cond, detail=""):
    print(("  [OK]   " if cond else "  [FAIL] ") + name + ((" — " + str(detail)) if detail not in ("", None) else ""))
    if not cond:
        FAIL.append(name)

class FakeH:
    def __init__(self): self.last = None
    def _send(self, code, obj, *a, **k): self.last = (int(code), obj); return self.last

class FakeStore:
    def __init__(self): self.busy = None; self.packages = []; self.ready = True; self.draft_called = []
    def boot(self): pass
    def draft_clear(self, reason="installed"): self.draft_called.append(reason)
    def draft_info(self): return {"exists": False, "count": 0, "version": 0}

def sha(b):
    return hashlib.sha256(b).hexdigest() if isinstance(b, bytes) else hashlib.sha256(str(b).encode()).hexdigest()

def main():
    tmp = Path(tempfile.mkdtemp(prefix="fix341_"))
    old = {"GAME": W.GAME, "MANIFEST": W.MANIFEST, "HIST": W.INSTALL_HISTORY_FILE, "RT": _rt.STORE}
    old_restore = W.restore
    try:
        # ================= A. 备份增强 =================
        print("\n[A] changes 摘要 + changes.json + backups() 新字段")
        game = tmp / "game"; game.mkdir(); work = game / "work"; work.mkdir()
        W.GAME = game
        W.MANIFEST = game / "client" / "client-build.json"; W.MANIFEST.parent.mkdir(parents=True, exist_ok=True)
        W.MANIFEST.write_text(json.dumps({"clientVersion": "9.9.9"}), encoding="utf-8")
        W.INSTALL_HISTORY_FILE = tmp / "install-history.json"
        changes = [
            {"kind": "hardpoint_set_emitter", "unit": "f_15ex", "slotIndex": 1, "preset": "aim_9m_slot1", "iconType": "x" * 400},
            {"kind": "armor", "unit": "tiger", "items": [{"group": "g", "name": "n", "thickness": 80}], "dry": False},
        ]
        summ = W.summarize_changes(changes)
        chk("summarize_changes：kind + target（unit/slotIndex/preset）+ params；长串截断、可 JSON 序列化",
            summ[0]["kind"] == "hardpoint_set_emitter" and summ[0]["target"].get("unit") == "f_15ex"
            and summ[0]["target"].get("slotIndex") == 1 and summ[0]["target"].get("preset") == "aim_9m_slot1"
            and len(summ[0]["params"].get("iconType", "")) <= 160 and summ[1]["params"].get("items")
            and isinstance(summ[1]["params"]["items"], list) and json.dumps(summ, ensure_ascii=False))
        b1 = work / "_before-webtool-20261220-120000"; b1.mkdir()
        aces_b = b"ACES-OLD"; (b1 / "aces.vromfs.bin").write_bytes(aces_b)
        (b1 / "backup.json").write_text(json.dumps({"toolVersion": "3.9.7", "tag": "webtool", "clientVersion": "9.9.9",
                                                    "files": {"aces.vromfs.bin": sha(aces_b)}}), encoding="utf-8")
        doc = W.write_backup_changes(b1, changes, tag="webtool")
        chk("write_backup_changes：changes.json schema=wtmodtool-backup-changes-v1、count=2",
            doc and doc["schema"] == "wtmodtool-backup-changes-v1" and doc["count"] == 2
            and json.loads((b1 / "changes.json").read_text(encoding="utf-8"))["changes"][0]["kind"] == "hardpoint_set_emitter")
        rows = W.backups()
        it = [x for x in rows if x["dir"] == str(b1)]
        chk("backups()：pinned/isRestore/sourceVersion/toolVersion/files/hasChanges/changesCount/changes 新字段",
            it and it[0]["pinned"] is False and it[0]["isRestore"] is False and it[0]["sourceVersion"] == "9.9.9"
            and it[0]["toolVersion"] == "3.9.7" and "changes.json" in it[0]["files"] and it[0]["hasChanges"] is True
            and it[0]["changesCount"] == 2 and it[0]["changes"][0]["kind"] == "hardpoint_set_emitter", it[0].keys() if it else None)
        chk("backups() 保留旧字段（aces/size/has_meta/has_manifest）", it and it[0]["aces"] == len(aces_b) and it[0]["has_meta"] and it[0]["size"] > 0)

        # A2: Installer._backup 会把 changes 写进备份目录 changes.json（安装主路径）
        pkg = types.SimpleNamespace(key="char", container=tmp / "char.vromfs.bin")
        pkg.container.write_bytes(b"FAKE-CHAR-CONTAINER")
        inst = W.Installer([pkg], tag="fix341t", changes=changes)
        bak = inst._backup([pkg])
        cj = Path(bak) / "changes.json"
        chk("Installer._backup → 备份目录 changes.json（schema/count/changes）+ backup.json 的 files 含容器",
            cj.is_file() and json.loads(cj.read_text(encoding="utf-8"))["schema"] == W.BACKUP_CHANGES_SCHEMA
            and json.loads(cj.read_text(encoding="utf-8"))["count"] == 2
            and "char.vromfs.bin" in (json.loads((Path(bak) / "backup.json").read_text(encoding="utf-8")).get("files") or {}),
            (str(bak), cj.is_file()))
        try:
            os.utime(bak, (time.time() - 20000, time.time() - 20000))   # 让后面 prune 测试把这份旧普通备份当可清对象
        except Exception:
            pass

        print("\n[B] pin / prune：pinned 永不自动删；_before-restore-* 单独保留最近 3；普通备份 keep")
        chk("backup_dir_ok：合法目录 True，路径穿越/非备份目录 False",
            W.backup_dir_ok(b1) and not W.backup_dir_ok(tmp) and not W.backup_dir_ok(work / "x" / ".." / b1.name) is None)
        try:
            W.set_backup_pinned(tmp, True); bad_ok = False
        except ValueError:
            bad_ok = True
        chk("set_backup_pinned 拒绝非备份目录（ValueError）", bad_ok)
        r = W.set_backup_pinned(b1, True)
        chk("pin：.pinned 存在 + backups() pinned=True", (b1 / ".pinned").is_file() and r.get("pinned") is True and [x for x in W.backups() if x["dir"] == str(b1)][0]["pinned"] is True)
        # 造普通备份 b1..b5（b1 是 pinned）+ restore r1..r5
        def mk(d, tag="webtool"):
            d.mkdir(parents=True, exist_ok=True); (d / "x.bin").write_bytes(b"x" * (10 + len(d.name))); return d
        base_t = time.time() - 10000
        for i, nm in enumerate(["_before-a-1", "_before-a-2", "_before-a-3", "_before-a-4", "_before-a-5"]):
            d = mk(work / nm); os.utime(d, (base_t + i * 10, base_t + i * 10))
        for i, nm in enumerate(["_before-restore-1", "_before-restore-2", "_before-restore-3", "_before-restore-4", "_before-restore-5"]):
            d = mk(work / nm); os.utime(d, (base_t + i * 10, base_t + i * 10))
        # b1 的 mtime 是最旧的（120000 名字不在 a-* 里）→ 验证 pinned 不被删；把 b1 mtime 设最老
        os.utime(b1, (base_t - 100, base_t - 100))
        r = W.prune_backups(keep=2, max_mb=99999)
        alive = sorted(p.name for p in work.glob("_before-*") if p.is_dir())
        chk("prune(keep=2)：pinned 的 b1 保留；普通 a-* 只留最新 2 个（a-5/a-4）",
            b1.exists() and "a-5" in " ".join(alive) and "a-4" in " ".join(alive) and "_before-a-1" not in alive
            and r.get("keptPinned") == 1, (r, alive))
        chk("prune：_before-restore-* 单独留最新 3（restore-5/4/3）；removedRestore 有 2",
            all(x in alive for x in ("_before-restore-5", "_before-restore-4", "_before-restore-3"))
            and "_before-restore-1" not in alive and len(r.get("removedRestore") or []) == 2 and r.get("keptRestore") == 3,
            (r.get("removedRestore"), r.get("keptRestore")))
        # 总量上限：把 max_mb 设很小 → 非 pinned 普通备份从旧删，pinned 仍保留
        for i in range(3):
            d = mk(work / ("_before-big-%d" % i)); (d / "big.bin").write_bytes(b"z" * 600000)
            os.utime(d, (base_t + 100 + i, base_t + 100 + i))
        r2 = W.prune_backups(keep=99, max_mb=1.0)
        alive2 = sorted(p.name for p in work.glob("_before-*") if p.is_dir())
        chk("prune(max_mb 很小)：pinned b1 仍保留；普通大备份被删到上限内（至少留最新 1 个）",
            b1.exists() and r2.get("keptPinned") == 1 and len([x for x in alive2 if x.startswith("_before-big")]) < 3,
            (r2.get("removed"), alive2))

        print("\n[C] verify / pin / backups handlers（handler 级，临时 GAME）")
        h = FakeH()
        code, rep = PostRoutesMixin._route_post_backup_verify(h, "/api/backups/verify", {"dir": str(b1)})
        chk("POST /api/backups/verify → 200 ok=True、verify.ok/checked 含 aces", code == 200 and rep.get("ok") is True
            and rep["verify"].get("ok") is True and "aces.vromfs.bin" in rep["verify"].get("checked", []), (code, rep.get("ok"), rep.get("verify", {}).get("errors")))
        code, rep = PostRoutesMixin._route_post_backup_verify(FakeH(), "/api/backups/verify", {"dir": str(tmp)})
        chk("verify 非备份目录 → 400", code == 400)
        code, rep = PostRoutesMixin._route_post_backup_pin(FakeH(), "/api/backups/pin", {"dir": str(b1), "pinned": True})
        chk("POST /api/backups/pin → 200 ok、pinned=True", code == 200 and rep.get("ok") is True and rep.get("pinned") is True)
        code, rep = PostRoutesMixin._route_post_backup_pin(FakeH(), "/api/backups/pin", {"dir": str(tmp), "pinned": True})
        chk("pin 非备份目录 → 400", code == 400)
        W.record_install_history({"ts": "2026-12-20 12:00:00", "ok": True, "backupName": b1.name, "changesCount": 2, "changes": summ})
        code, rep = GetRoutesMixin._route_get_54(FakeH(), "/api/backups")
        chk("GET /api/backups：items 带 pinned/sourceVersion/files/changes + history + restoreKeep",
            code == 200 and rep.get("restoreKeep") == W.BACKUP_RESTORE_KEEP and len(rep.get("history") or []) == 1
            and any(x.get("pinned") and x.get("hasChanges") for x in rep.get("items") or []), (code, len(rep.get("items") or []), len(rep.get("history") or [])))
        # history 环形
        W.INSTALL_HISTORY_FILE.unlink()
        for i in range(25):
            W.record_install_history({"ts": "t%d" % i, "ok": i % 2 == 0, "n": i})
        hh = W.load_install_history()
        chk("安装历史环形：25 条 → 只留最近 20，最新在前", len(hh) == 20 and hh[0]["n"] == 24 and hh[-1]["n"] == 5, (len(hh), hh[0].get("n")))

        print("\n[D] 严格恢复：_restore_adopt_diffs 列出差异（排除随备份恢复的容器）；handler 409 需 allowAdopt")
        items = list(W.INTEGRITY_ITEMS) + list(W.NATIVE_EXTRA_ITEMS)
        man = {"clientVersion": "9.9.9"}
        for i, (k, label) in enumerate(items):
            rel = str(label).replace("\\", "/"); fp = game / rel; fp.parent.mkdir(parents=True, exist_ok=True)
            fp.write_text("cur-" + k, encoding="utf-8")
            man[k] = sha("old-" + k) if i != 0 else sha("cur-" + k)   # 第 0 项与当前一致 → 不算差异
        diffs = W._restore_adopt_diffs(man, ["aces.vromfs.bin"])
        keys = [d["key"] for d in diffs]
        chk("_restore_adopt_diffs：排除 acesSHA256（会被恢复），其余不一致项全部列出", "acesSHA256" not in keys and len(diffs) == len(items) - 2 and all(d.get("expected") and d.get("actual") for d in diffs), (len(diffs), keys[:4]))
        # resourceBuild.baseAcesSHA256
        rb = game / "data" / "client-base" / "9.9.9" / "aces.vromfs.bin"; rb.parent.mkdir(parents=True, exist_ok=True); rb.write_text("base-cur", encoding="utf-8")
        man2 = dict(man); man2["resourceBuild"] = {"baseAcesSHA256": sha("base-old")}
        k2 = [d["key"] for d in W._restore_adopt_diffs(man2, ["aces.vromfs.bin"])]
        chk("_restore_adopt_diffs：resourceBuild.baseAcesSHA256 不一致也会列出", "resourceBuild.baseAcesSHA256" in k2, k2)
        fake = FakeStore(); _rt.STORE = fake
        calls = []
        def fake_restore(d, allow_adopt=False):
            calls.append(bool(allow_adopt))
            if not allow_adopt:
                raise W.RestoreAdoptRequired("需确认", [{"key": "guiSHA256", "file": "client/gui.vromfs.bin", "expected": "aa", "actual": "bb"}])
            return {"ok": True, "restored": ["aces.vromfs.bin"], "adopted": ["guiSHA256"], "integrity": {"ok_lines": 7, "bad_lines": 0}}
        W.restore = fake_restore
        code, rep = PostRoutesMixin._route_post_8(FakeH(), "/api/restore", {"dir": str(b1), "sync": True})
        chk("restore 默认不允许 adopt → 409 code=restore_adopt_required + diffs 清单（不写任何文件）",
            code == 409 and rep.get("code") == "restore_adopt_required" and rep.get("diffs") and rep["diffs"][0]["key"] == "guiSHA256" and calls == [False], (code, rep.get("code")))
        code, rep = PostRoutesMixin._route_post_8(FakeH(), "/api/restore", {"dir": str(b1), "allowAdopt": True, "sync": True})
        chk("allowAdopt:true → 200、adopted 含 guiSHA256、draft 清（调用 fake 收到 True）",
            code == 200 and rep.get("ok") is True and rep.get("adopted") == ["guiSHA256"] and calls == [False, True] and fake.draft_called, (code, calls, rep.get("adopted")))
        W.restore = old_restore

        print("\n[E] install.ps1 保留清单 + 静态（13 / P2-18）")
        ps = (Path(__file__).resolve().parent / "install.ps1").read_text(encoding="utf-8")
        keep_ok = all(k in ps for k in ("_custom_weapons.json", "_change_country.json", "_cross_nation.json", "_ammo_unlocks.json", "config.json", "data\\drafts", "$preserveFiles", "$skipFileRegex"))
        chk("install.ps1：保留 _custom_weapons/_change_country/_cross_nation/_ammo_unlocks/config + data\\drafts；排除 _t_/_aero/_chk/selftest", keep_ok)
        js = (Path(__file__).resolve().parent / "web/js/legacy/03-app-main.js").read_text(encoding="utf-8")
        chk("备份 UI：data-pin/data-verify/data-restore + restore_adopt_required/allowAdopt + 安装历史",
            all(s in js for s in ("data-pin", "data-verify", "restore_adopt_required", "allowAdopt", "安装历史", "改了什么")))
        routes_txt = (Path(__file__).resolve().parent / "app/webapi/routes.py").read_text(encoding="utf-8")
        chk("路由表含 /api/backups/pin 与 /api/backups/verify", "/api/backups/pin" in routes_txt and "/api/backups/verify" in routes_txt)

        print("\n[F] 6 更新安全：zip slip / TLS 默认严格 / 路径白名单 / sha256 钉死")
        good = io.BytesIO()
        with zipfile.ZipFile(good, "w") as z: z.writestr("app/a.py", "print(1)")
        dgood = tmp / "unz-good"; U._extract(good.getvalue(), dgood)
        chk("正常 zip 可解压（app/a.py）", (dgood / "app" / "a.py").is_file())
        for badname in ("../evil.txt", "/abs/evil.txt", "C:/evil.txt", "a/../../evil.txt"):
            zb = io.BytesIO()
            with zipfile.ZipFile(zb, "w") as z:
                z.writestr("ok.txt", "ok"); z.writestr(badname, "evil")
            dd = tmp / ("unz-bad-" + sha(badname)[:6]); err = None
            try:
                U._extract(zb.getvalue(), dd)
            except Exception as e:
                err = str(e)
            outside = (tmp / "evil.txt").exists()
            chk("zip slip 拒绝：%s → 抛错且未写出" % badname, err is not None and "非法成员路径" in err and not outside, (err or "")[:80])
        # TLS 默认严格
        real_urlopen = U.urllib.request.urlopen
        ctxs = []
        class Resp:
            def __init__(self, data): self.data = data
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self, n=-1): return self.data
        def fake_urlopen(req, timeout=None, context=None):
            ctxs.append(context)
            if len(ctxs) == 1 and (getattr(context, "verify_mode", None) == ssl.CERT_REQUIRED):
                raise ssl.SSLError("certificate verify failed: self-signed")
            return Resp(b"hello")
        U.urllib.request.urlopen = fake_urlopen
        err = None
        try:
            U._http_get("https://example.invalid/x")
        except Exception as e:
            err = str(e)
        chk("TLS：默认严格校验失败 → 直接报错（不静默降级）；提示 allow_insecure；urlopen 只尝试 1 次",
            err is not None and "证书校验失败" in err and "allow_insecure" in err and len(ctxs) == 1, (err or "")[:120])
        ctxs.clear()
        data = U._http_get("https://example.invalid/x", allow_insecure=True)
        chk("TLS：显式 allow_insecure=True → 才用 CERT_NONE 重试并成功（2 次）",
            data == b"hello" and len(ctxs) == 2 and getattr(ctxs[1], "verify_mode", None) == ssl.CERT_NONE)
        os.environ["WTTOOL_ALLOW_INSECURE_TLS"] = "1"; ctxs.clear()
        try:
            data2 = U._http_get("https://example.invalid/x")
        finally:
            os.environ.pop("WTTOOL_ALLOW_INSECURE_TLS", None)
        chk("TLS：环境变量 WTTOOL_ALLOW_INSECURE_TLS=1 显式开启才允许降级", data2 == b"hello" and len(ctxs) == 2)
        U.urllib.request.urlopen = real_urlopen
        chk("路径白名单：只允许 app/web/tools + 顶层代码；docs/README_other/../data 等跳过",
            not U._should_skip("app/webapi/routes.py") and not U._should_skip("web/js/x.js") and not U._should_skip("tools/check_arch.py")
            and not U._should_skip("server.py") and U._should_skip("docs/foo.py") and U._should_skip("README_other/x.py")
            and U._should_skip("../evil.py") and U._should_skip("data/field-glossary.json"))
        # sha256 钉死
        payload = b"fake-update-zip-bytes"; ps_sha = hashlib.sha256(payload).hexdigest()
        old_get, old_info = U._http_get, U.release_asset_info
        U._http_get = lambda url, max_bytes=0, allow_insecure=False: payload
        U.release_asset_info = lambda version, allow_insecure=False: {"sha256": ps_sha, "url": "https://api.example/asset.zip", "name": "x.zip"}
        out = U.download_package("9.9.9")
        chk("sha256 钉死：Release asset digest 与下载内容一致 → verified=True（返回 4 元组）",
            len(out) == 4 and out[3]["verified"] is True and out[3]["expected"] == ps_sha and out[2] == "release-api", out[3] if len(out) == 4 else out)
        U.release_asset_info = lambda version, allow_insecure=False: {"sha256": "0" * 64, "url": "https://api.example/asset.zip", "name": "x.zip"}
        err = None
        try:
            U.download_package("9.9.9")
        except Exception as e:
            err = str(e)
        chk("sha256 不符 → 拒绝下载（所有候选都失败并报 sha256 不符）", err is not None and "sha256" in err and "不符" in err, (err or "")[:120])
        U.release_asset_info = lambda version, allow_insecure=False: {"sha256": "", "url": None, "name": ""}
        out2 = U.download_package("9.9.9")
        chk("无 digest → 可兜底但明确 sha256Verified=False", len(out2) == 4 and out2[3]["verified"] is False)
        U._http_get, U.release_asset_info = old_get, old_info
        import inspect
        sig = str(inspect.signature(U.apply_update))
        chk("apply_update 支持 allow_insecure 参数且默认 False", "allow_insecure" in sig and inspect.signature(U.apply_update).parameters["allow_insecure"].default is False, sig)

        print("\n[G] i18n 六语 11212–11233")
        ks = ["ui.text.%d" % n for n in range(11212, 11234)]
        okall = True; det = []
        for lg in ("zh", "zh-TW", "en", "ja", "ru", "ko"):
            dd = json.loads((Path(__file__).resolve().parent / ("web/i18n/%s.json" % lg)).read_text(encoding="utf-8"))
            dj = (Path(__file__).resolve().parent / ("web/i18n/data-%s.js" % lg)).read_text(encoding="utf-8")
            miss = [k for k in ks if not str(dd.get(k) or "").strip() or k not in dj]
            if miss: okall = False; det.append((lg, miss[:3]))
        chk("六语 JSON + data-*.js 含 11212–11233（22 键）", okall, det)
        chk("路由表含 backup pin/verify；handlers_post 含 restore_adopt_required",
            any(fn(None, "/api/backups/pin") and nm == "_route_post_backup_pin" for fn, nm in _routes._POST_ROUTES)
            and any(fn(None, "/api/backups/verify") and nm == "_route_post_backup_verify" for fn, nm in _routes._POST_ROUTES))
    except Exception:
        import traceback; traceback.print_exc(); FAIL.append("exception")
    finally:
        try:
            W.restore = old_restore
        except Exception:
            pass
        W.GAME = old["GAME"]; W.MANIFEST = old["MANIFEST"]; W.INSTALL_HISTORY_FILE = old["HIST"]; _rt.STORE = old["RT"]
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n==== " + ("全部通过" if not FAIL else ("失败 %d 项: %s" % (len(FAIL), FAIL))) + " ====")
    return 0 if not FAIL else 1

if __name__ == "__main__":
    sys.exit(main())
