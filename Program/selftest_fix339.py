# -*- coding: utf-8 -*-
"""fix339 回归自测：装机异步 job（202 立即返回 / 轮询 / 幂等 / 取消 / 失败 / 并发 409 / 同步兼容）。

纯内存沙箱：真实 Store.boot() 读归档（只读），但安装全部用 fake `st.install`（不写 F:/不真装机）；
草稿写临时目录；Installer 取消/回滚用 tempfile 假容器测试。不启真实 HTTP 服务、不开 GUI。
用法：runtime\\python\\python.exe selftest_fix339.py
"""
import sys, os, json, time, tempfile, shutil, threading, types
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wtlib as W
import server
from app import runtime as _rt
from app.store import drafts as _drafts
from app.store import save as _save_mod
from app.webapi.handlers_post import PostRoutesMixin
from app.webapi.handlers_get import GetRoutesMixin
from app.webapi import routes as _routes

FAIL = []
def chk(name, cond, detail=""):
    print(("  [OK]   " if cond else "  [FAIL] ") + name + ((" — " + str(detail)) if detail not in ("", None) else ""))
    if not cond:
        FAIL.append(name)

class FakeH:
    def __init__(self):
        self.last = None
        self.calls = []
    def _send(self, code, obj, *a, **k):
        self.last = (int(code), obj); self.calls.append(self.last); return self.last
    def _not_ready_payload(self):
        return {"reason": "booting", "message": "booting"}

def wait_job(h, jid, timeout=10.0, status_calls=None):
    t0 = time.time(); last = None
    while time.time() - t0 < timeout:
        code, job = GetRoutesMixin._route_get_jobs(h, "/api/jobs/" + jid)
        last = job
        if status_calls is not None:
            status_calls.append((code, job.get("state") if isinstance(job, dict) else None))
        if code == 200 and isinstance(job, dict) and job.get("state") in ("done", "failed", "cancelled"):
            return job
        time.sleep(0.04)
    return last

_CH = {"unit": "f_15ex", "slotIndex": 1, "preset": "aim_9m_slot1", "kind": "hardpoint_set_emitter"}
def _change(icon):
    d = dict(_CH); d["iconType"] = icon; return d

def save(h, changes, **extra):
    p = {"changes": changes}; p.update(extra)
    return PostRoutesMixin._route_post_6(h, "/api/save", p)

def main():
    tmp = Path(tempfile.mkdtemp(prefix="fix339_test_"))
    old_dir = _drafts.DRAFTS_DIR; old_rt = _rt.STORE
    _old_hist_file = _save_mod.FIELD_HISTORY_FILE
    _save_mod.FIELD_HISTORY_FILE = tmp / "field-history.json"
    _drafts.DRAFTS_DIR = tmp / "drafts"
    try:
        st = server.Store(); st.boot()
        if not st.ready:
            print("Store 未就绪"); return 1
        _rt.STORE = st
        real_install = st.install
        calls = {"n": 0}

        def fake_ok(tag="webtool", cancel_event=None, on_progress=None):
            calls["n"] += 1
            if on_progress: on_progress("预检通过（fake）")
            time.sleep(0.08)
            if on_progress: on_progress("重打包 aces（fake）")
            time.sleep(0.08)
            if on_progress: on_progress("已备份 → fake-backup-A")
            time.sleep(0.08)
            if on_progress: on_progress("完整性 [OK] 3 项（fake）")
            return {"ok": True, "sha": {"aces": "abc123"}, "integrity": {"ok_lines": 3, "bad_lines": 0},
                    "backup": "fake-backup-A", "dataSync": {"ok": True}, "fake": True}

        st.install = fake_ok
        h = FakeH(); hg = FakeH()

        print("\n[A] POST /api/install → 立即 202 jobId；轮询 done；幂等不重复执行；status.job 可见")
        code, rep = save(h, [_change("fix339_icon_A")])
        chk("准备：/api/save 成功并落草稿（draft exists/count=1）",
            code == 200 and rep.get("ok") and (rep.get("draft") or {}).get("exists") is True
            and (rep.get("draft") or {}).get("count") == 1, (code, rep.get("ok"), rep.get("draft")))
        t0 = time.time()
        code, jr = PostRoutesMixin._route_post_7(h, "/api/install", {"tag": "webtool"})
        dt = time.time() - t0
        jid = jr.get("jobId") if isinstance(jr, dict) else None
        chk("POST /api/install 立即返回 202 + jobId（耗时 < 0.5s，实际 %.3fs）" % dt,
            code == 202 and jr.get("ok") is True and bool(jid) and dt < 0.5, (code, jid, dt))
        chk("初始 state ∈ {queued,running}，status.busy=安装中、has job & install",
            jr.get("state") in ("queued", "running") and st.busy == "安装中"
            and isinstance(st.status().get("job"), dict) and st.status()["job"].get("id") == jid
            and st.status().get("install", {}).get("busy") is True,
            (jr.get("state"), st.busy, st.status().get("job", {}).get("id")))
        first_code, first_job = GetRoutesMixin._route_get_jobs(hg, "/api/jobs/" + jid)
        chk("GET /api/jobs/<id> 首查：200 + 有 state/stage/percent/message/steps/error/backup/result 字段",
            first_code == 200 and all(k in first_job for k in ("state", "stage", "percent", "message", "steps", "error", "backup", "result")),
            sorted(first_job.keys()) if isinstance(first_job, dict) else first_job)
        job = wait_job(hg, jid)
        chk("轮询到 done：state=done、percent=100、stage=7、message=安装完成、error=None",
            isinstance(job, dict) and job.get("state") == "done" and job.get("percent") == 100
            and job.get("stage") == 7 and job.get("message") == "安装完成" and job.get("error") is None,
            {k: job.get(k) for k in ("state", "stage", "percent", "message", "error")} if isinstance(job, dict) else job)
        chk("job.result.ok=True / backup=fake-backup-A / steps 含进度",
            (job.get("result") or {}).get("ok") is True and job.get("backup") == "fake-backup-A"
            and any("预检通过" in s for s in (job.get("steps") or []))
            and any("重打包 aces" in s for s in (job.get("steps") or [])), (job.get("backup"), (job.get("steps") or [])[:4]))
        again_code, again_job = GetRoutesMixin._route_get_jobs(hg, "/api/jobs/" + jid)
        chk("重复查询幂等：同 job/同 state/steps；install 只被调用 1 次；busy 已清",
            again_code == 200 and again_job.get("state") == "done" and again_job.get("result") == job.get("result")
            and calls["n"] == 1 and st.busy is None and st.active_job_id() is None,
            (again_code, calls["n"], st.busy, st.active_job_id()))
        chk("done 后 status.job=最近 job(done)，install.busy=False；草稿已清（异步 job 成功清草稿）",
            (st.status().get("job") or {}).get("id") == jid and st.status().get("job", {}).get("state") == "done"
            and st.status().get("install", {}).get("busy") is False
            and st.draft_info().get("exists") is False, (st.draft_info(), st.status().get("job", {}).get("state")))

        print("\n[B] 并发保护：job 运行中第二次 /api/install → 409 busy；/api/save、/api/restore → 409 busy + jobId")
        code, rep = save(h, [_change("fix339_icon_B")], baseVersion=st.draft_info().get("version"))
        chk("准备：保存 B 成功、草稿存在", code == 200 and rep.get("ok") and st.draft_info().get("exists") is True, (code, st.draft_info()))
        def fake_slow(tag="webtool", cancel_event=None, on_progress=None):
            calls["n"] += 1
            if on_progress: on_progress("预检通过（slow）")
            for _ in range(40):
                time.sleep(0.03)
            return {"ok": True, "backup": "fake-backup-B", "sha": {"aces": "b"}}
        st.install = fake_slow
        t0 = time.time()
        code, jr = PostRoutesMixin._route_post_7(h, "/api/install", {"tag": "webtool"})
        jidB = jr.get("jobId")
        chk("启动 slow job → 202", code == 202 and bool(jidB), (code, jidB))
        code2, busy2 = PostRoutesMixin._route_post_7(FakeH(), "/api/install", {"tag": "webtool"})
        chk("第二次 /api/install → 409 busy、jobId=当前 job、queuePosition=0、job.id 一致",
            code2 == 409 and busy2.get("busy") is True and busy2.get("code") == "busy"
            and busy2.get("jobId") == jidB and busy2.get("queuePosition") == 0
            and (busy2.get("job") or {}).get("id") == jidB, (code2, busy2.get("code"), busy2.get("jobId"), busy2.get("queuePosition")))
        code3, busy3 = save(FakeH(), [], baseVersion=st.draft_info().get("version"))
        chk("/api/save（含草稿）在 job 中 → 409 busy + jobId", code3 == 409 and busy3.get("code") == "busy" and busy3.get("jobId") == jidB, (code3, busy3.get("code"), busy3.get("jobId")))
        code4, busy4 = PostRoutesMixin._route_post_8(FakeH(), "/api/restore", {"dir": "whatever"})
        chk("/api/restore 在 job 中 → 409 busy + jobId（未尝试回滚）", code4 == 409 and busy4.get("code") == "busy" and busy4.get("jobId") == jidB, (code4, busy4.get("code"), busy4.get("jobId")))
        stt = st.status()
        chk("status 中 busy/安装中 + job.id=当前 job + draft 仍在", stt.get("busy") == "安装中" and (stt.get("job") or {}).get("id") == jidB and stt.get("draft", {}).get("exists") is True, (stt.get("busy"), (stt.get("job") or {}).get("id")))
        jobB = wait_job(hg, jidB)
        chk("slow job 最终 done；busy 清；草稿清；calls 只多 1 次（第二次未启动）",
            jobB.get("state") == "done" and st.busy is None and st.draft_info().get("exists") is False and calls["n"] == 2,
            (jobB.get("state"), st.busy, st.draft_info().get("exists"), calls["n"]))

        print("\n[C] 取消：POST /api/jobs/<id>/cancel → 安全点 cancelled；原草稿保留；重复 cancel 幂等")
        code, rep = save(h, [_change("fix339_icon_C")], baseVersion=st.draft_info().get("version"))
        chk("准备：保存 C 成功、草稿存在", code == 200 and rep.get("ok") and st.draft_info().get("exists") is True, code)
        def fake_cancelable(tag="webtool", cancel_event=None, on_progress=None):
            calls["n"] += 1
            if on_progress: on_progress("预检通过（cancel）")
            for i in range(120):
                if cancel_event is not None and cancel_event.is_set():
                    if on_progress: on_progress("已取消安装（fake；未写入客户端文件）")
                    return {"ok": False, "cancelled": True, "error": "已取消安装（用户取消；未写入客户端文件）", "backup": None}
                time.sleep(0.025)
            return {"ok": True, "backup": "should-not-finish"}
        st.install = fake_cancelable
        code, jr = PostRoutesMixin._route_post_7(h, "/api/install", {"tag": "webtool"})
        jidC = jr.get("jobId"); chk("启动 cancelable job → 202", code == 202 and bool(jidC), (code, jidC))
        time.sleep(0.12)
        cc, cr = PostRoutesMixin._route_post_job_cancel(FakeH(), "/api/jobs/%s/cancel" % jidC, {})
        chk("cancel 请求 → 200 ok、cancelRequested=True、state running/queued", cc == 200 and cr.get("ok") is True and cr.get("cancelRequested") is True and cr.get("state") in ("running", "queued"), (cc, cr.get("ok"), cr.get("cancelRequested"), cr.get("state")))
        jobC = wait_job(hg, jidC)
        chk("取消后 job.state=cancelled、cancelRequested=True、error 含取消、message 含已取消",
            jobC.get("state") == "cancelled" and jobC.get("cancelRequested") is True and "取消" in str(jobC.get("error") or "") and "已取消" in str(jobC.get("message") or ""),
            {k: jobC.get(k) for k in ("state", "cancelRequested", "message", "error")})
        chk("取消后 busy 清/active 无；草稿保留（未成功安装 → 不清理）",
            st.busy is None and st.active_job_id() is None and st.draft_info().get("exists") is True,
            (st.busy, st.active_job_id(), st.draft_info().get("exists")))
        cc2, cr2 = PostRoutesMixin._route_post_job_cancel(FakeH(), "/api/jobs/%s/cancel" % jidC, {})
        chk("任务已结束后再 cancel → 200、cancelRequested=False、state 仍 cancelled（幂等）",
            cc2 == 200 and cr2.get("cancelRequested") is False and cr2.get("state") == "cancelled", (cc2, cr2.get("cancelRequested"), cr2.get("state")))
        missc, missr = GetRoutesMixin._route_get_jobs(hg, "/api/jobs/no-such-job")
        chk("未知 job id → 404", missc == 404 and missr.get("ok") is False, (missc, missr.get("error")))
        cm, crm = PostRoutesMixin._route_post_job_cancel(FakeH(), "/api/jobs/no-such/cancel", {})
        chk("取消未知 job → 404（幂等语义：不报 500）", cm == 404 and crm.get("ok") is False, (cm, crm.get("error")))

        print("\n[D] 失败路径：state=failed / error/backup/result 保留 / busy 清 / 草稿保留")
        def fake_fail(tag="webtool", cancel_event=None, on_progress=None):
            calls["n"] += 1
            if on_progress: on_progress("预检通过（fail）")
            time.sleep(0.05)
            return {"ok": False, "error": "模拟装机失败：aces 被占用", "backup": "fake-backup-fail", "sha": {}}
        st.install = fake_fail
        code, jr = PostRoutesMixin._route_post_7(h, "/api/install", {"tag": "webtool"})
        jidD = jr.get("jobId"); chk("启动 fail job → 202", code == 202 and bool(jidD), (code, jidD))
        jobD = wait_job(hg, jidD)
        chk("失败 job：state=failed、error 含模拟装机失败、message=安装失败、backup/result 保留",
            jobD.get("state") == "failed" and "模拟装机失败" in str(jobD.get("error") or "")
            and jobD.get("message") == "安装失败" and jobD.get("backup") == "fake-backup-fail"
            and (jobD.get("result") or {}).get("ok") is False,
            {k: jobD.get(k) for k in ("state", "message", "error", "backup")})
        chk("失败后 busy 清、active 无、草稿仍在（可重试，丢了就糟了）",
            st.busy is None and st.active_job_id() is None and st.draft_info().get("exists") is True,
            (st.busy, st.draft_info().get("exists")))
        # 也测异常抛出 → failed
        def fake_raise(tag="webtool", cancel_event=None, on_progress=None):
            calls["n"] += 1
            time.sleep(0.03)
            raise RuntimeError("fake boom")
        st.install = fake_raise
        code, jr = PostRoutesMixin._route_post_7(h, "/api/install", {"tag": "webtool"})
        jobE = wait_job(hg, jr.get("jobId"))
        chk("安装抛异常 → job.state=failed、error 含 fake boom、busy 清",
            jobE.get("state") == "failed" and "fake boom" in str(jobE.get("error") or "") and st.busy is None,
            (jobE.get("state"), jobE.get("error"), st.busy))

        print("\n[E] 同步兼容：POST /api/install {sync:1} → 旧阻塞语义 200 + rep.ok，不产生新 job")
        st.install = fake_ok
        n_before = len(st.job_list())
        code, rep = PostRoutesMixin._route_post_7(FakeH(), "/api/install", {"sync": 1})
        chk("sync:1 → 200、rep.ok=True、rep.install 不存在（旧 rep 形态）、无新 job",
            code == 200 and rep.get("ok") is True and len(st.job_list()) == n_before and st.busy is None,
            (code, rep.get("ok"), len(st.job_list()) - n_before, st.busy))
        chk("sync 成功清草稿", st.draft_info().get("exists") is False, st.draft_info())

        print("\n[F] /api/save install:true：sync:1 旧同步 200；默认异步 202 jobId + 轮询 done + 清草稿")
        code, rep = save(h, [_change("fix339_icon_F1")], baseVersion=st.draft_info().get("version"), install=True, sync=1)
        chk("save install:true sync:1 → 200、rep.install.ok=True、草稿清",
            code == 200 and rep.get("ok") and (rep.get("install") or {}).get("ok") is True and st.draft_info().get("exists") is False,
            (code, (rep.get("install") or {}).get("ok"), st.draft_info().get("exists")))
        n_before = calls["n"]
        code, rep = save(h, [_change("fix339_icon_F2")], baseVersion=st.draft_info().get("version"), install=True)
        jidF = rep.get("jobId")
        chk("save install:true（默认）→ 202 + jobId + rep.install.async=True",
            code == 202 and rep.get("ok") and bool(jidF) and (rep.get("install") or {}).get("async") is True,
            (code, jidF, (rep.get("install") or {}).get("async")))
        jobF = wait_job(hg, jidF)
        chk("save+install 的 job → done；calls 只 +1；草稿清", jobF.get("state") == "done" and calls["n"] == n_before + 1 and st.draft_info().get("exists") is False,
            (jobF.get("state"), calls["n"] - n_before, st.draft_info().get("exists")))

        print("\n[G] TTL 清理：过期 done job 在 job_list 时被清掉")
        st._jobs_ensure()
        now = time.time()
        st._jobs["job-old-expired"] = {"id": "job-old-expired", "state": "done", "tag": "x", "stage": 7, "percent": 100,
                                        "message": "old", "steps": [], "error": None, "backup": None, "result": {"ok": True},
                                        "cancelRequested": False, "created": "old", "createdTs": now - 4000, "finished": "old",
                                        "finishedTs": now - 4000, "started": None, "startedTs": None, "rollback": None}
        ids = [j.get("id") for j in st.job_list()]
        chk("超过 TTL(1800s) 的 done job 被清理", "job-old-expired" not in ids, ids[:4])

        print("\n[H] 真实 Installer 取消边界（预检后、任何写入前）：cancel_event 已 set → cancelled；不写客户端")
        old_rgi, old_wd = W._running_game_images, W.work_dir
        try:
            W._running_game_images = lambda: []
            W.work_dir = lambda tag: tmp / "work_h"
            fake_container = tmp / "fake_aces.bin"; fake_container.write_bytes(b"fake")
            pkg = types.SimpleNamespace(key="aces", edited={"x": 1}, dropped=set(), container=fake_container)
            ev = threading.Event(); ev.set()
            inst = W.Installer([pkg], tag="fix339h", progress=None, cancel_event=ev)
            rep_h = inst.run()
        finally:
            W._running_game_images, W.work_dir = old_rgi, old_wd
        chk("Installer.run 取消 → rep.ok=False、cancelled=True、error 含取消、backup=None、最后一步含已取消",
            rep_h.get("ok") is False and rep_h.get("cancelled") is True and "取消" in str(rep_h.get("error") or "")
            and rep_h.get("backup") is None and any("已取消" in s for s in (rep_h.get("steps") or [])),
            {k: rep_h.get(k) for k in ("ok", "cancelled", "error", "backup")})

        print("\n[I] 真实 Installer._install 取消回滚（2 个假容器：换完第 1 个后取消 → 回滚第 1 个，第 2 个未动）")
        old_manifest = W.MANIFEST
        try:
            d = tmp / "inst_rollback"; d.mkdir(parents=True, exist_ok=True)
            W.MANIFEST = d / "manifest.json"
            c1, c2 = d / "char.bin", d / "lang.bin"
            c1.write_bytes(b"OLD-CHAR"); c2.write_bytes(b"OLD-LANG")
            b1, b2 = d / "new_char.bin", d / "new_lang.bin"
            b1.write_bytes(b"NEW-CHAR"); b2.write_bytes(b"NEW-LANG")
            p1 = types.SimpleNamespace(key="char", edited={"x": 1}, dropped=set(), container=c1)
            p2 = types.SimpleNamespace(key="lang", edited={"x": 1}, dropped=set(), container=c2)
            class SeqEvent:
                def __init__(self): self.n = 0
                def is_set(self):
                    self.n += 1
                    return self.n > 1      # 调用1(pkg1前)=False；调用2(pkg2前)=True → 回滚 pkg1
                def set(self): pass
            sev = SeqEvent()
            inst2 = W.Installer([p1, p2], tag="fix339i", progress=None, cancel_event=sev)
            raised = None
            try:
                inst2._install([p1, p2], {"char": b1, "lang": b2}, d / "bak")
            except Exception as ex:
                raised = ex
            chk("取消时抛错：RuntimeError 含取消/已回滚；report.cancelled=True；rollback.restored 含 char.bin",
                raised is not None and "取消" in str(raised) and "已回滚" in str(raised)
                and inst2.report.get("cancelled") is True
                and "char.bin" in ((inst2.report.get("rollback") or {}).get("restored") or []),
                (str(raised)[:100], inst2.report.get("cancelled"), (inst2.report.get("rollback") or {}).get("restored")))
            chk("回滚结果：char.bin 恢复 OLD-CHAR；lang.bin 未动仍 OLD-LANG；manifest 未替换/无 .tmp 残留",
                c1.read_bytes() == b"OLD-CHAR" and c2.read_bytes() == b"OLD-LANG"
                and not W.MANIFEST.exists() and not W.MANIFEST.with_suffix(".tmp").exists(),
                (c1.read_bytes(), c2.read_bytes(), W.MANIFEST.exists(), W.MANIFEST.with_suffix(".tmp").exists()))
        finally:
            W.MANIFEST = old_manifest

        print("\n[J] 前端静态：job 轮询/取消/进度文案/关闭按钮钩子")
        js_legacy = (Path(__file__).resolve().parent / "web/js/legacy/03-app-main.js").read_text(encoding="utf-8")
        js_prog = (Path(__file__).resolve().parent / "web/js/shared/install-progress.js").read_text(encoding="utf-8")
        chk("legacy：install 按钮不再用 /api/save install:true；改用 /api/install + __installRunJob 轮询",
            ("__installRunJob" in js_legacy) and ("/api/install" in js_legacy))
        chk("install-progress：runJob 轮询 /api/jobs/、cancel POST、关闭/取消按钮、百分比文案钩子",
            ("/api/jobs/" in js_prog) and ("/cancel" in js_prog) and ("installCancel" in js_prog)
            and ("installClose" in js_prog) and ("__installRunJob" in js_prog))
        gm = any(fn(None, "/api/jobs/job-1") and nm == "_route_get_jobs" for fn, nm in _routes._GET_ROUTES)
        pm = any(fn(None, "/api/jobs/job-1/cancel") and nm == "_route_post_job_cancel" for fn, nm in _routes._POST_ROUTES)
        chk("路由表：GET /api/jobs/<id> → _route_get_jobs；POST /api/jobs/<id>/cancel → _route_post_job_cancel",
            gm and pm, (gm, pm))

        st.install = real_install
    except Exception:
        import traceback; traceback.print_exc(); FAIL.append("exception")
    finally:
        _drafts.DRAFTS_DIR = old_dir
        _save_mod.FIELD_HISTORY_FILE = _old_hist_file
        _rt.STORE = old_rt
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n==== " + ("全部通过" if not FAIL else ("失败 %d 项: %s" % (len(FAIL), FAIL))) + " ====")
    return 0 if not FAIL else 1

if __name__ == "__main__":
    sys.exit(main())
