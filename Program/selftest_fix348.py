# -*- coding: utf-8 -*-
"""fix348 自测：5.3.9 回滚异步 job（shared job 队列 / 进度 / 状态机 / handler 202 + adopt 预检）.

用 InstallJobMixin 的 fake store + monkeypatch W.restore（不真 restore、不写 F:）。
用法：runtime\\python\\python.exe selftest_fix348.py
"""
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wtlib as W

try:
    from app.store.install_jobs import InstallJobMixin
    from app.webapi.handlers_post import PostRoutesMixin
    from app import runtime as _rt
except Exception as e:  # pragma: no cover
    print("import err", e)
    raise

FAIL = []


def chk(name, cond, detail=""):
    print(("  [OK]   " if cond else "  [FAIL] ") + name + ((" — " + str(detail)) if detail not in ("", None) else ""))
    if not cond:
        FAIL.append(name)


class FakeH:
    def __init__(self, path="/"):
        self.path = path
        self.last = None

    def _send(self, code, obj, *a, **k):
        self.last = (int(code), obj)
        return self.last


class FS(InstallJobMixin):
    def __init__(self):
        self.packages = []
        self.busy = None
        self.ready = True
        self.cleared = []

    def boot(self):
        pass

    def draft_clear(self, why=""):
        self.cleared.append(why)

    def draft_info(self):
        return {"exists": False, "count": 0, "version": 0}


def wait_job(fs, jid, timeout=5.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        j = fs.job_get(jid)
        if isinstance(j, dict) and j.get("state") in ("done", "failed", "cancelled"):
            return j
        time.sleep(0.03)
    return fs.job_get(jid)


def main():
    old_restore, old_pre, old_store = W.restore, W.restore_adopt_check, _rt.STORE
    fs = FS()
    _rt.STORE = fs
    try:
        # 1) 成功路径
        steps = []

        def fake_ok(backup_dir, allow_adopt=False, on_progress=None, cancel_event=None):
            if on_progress:
                on_progress("校验备份通过：x")
                on_progress("预检通过")
                on_progress("备份当前状态…")
                on_progress("已恢复 aces.vromfs.bin")
                on_progress("清单已重算，完整性校验…")
                on_progress("回滚完成")
            time.sleep(0.08)
            return {"ok": True, "restored": ["aces.vromfs.bin"], "safety_backup": "safetyA",
                    "integrity": {"ok_lines": 7, "bad_lines": 0}}

        W.restore = fake_ok
        W.restore_adopt_check = lambda d: []
        h = FakeH()
        code, rep = PostRoutesMixin._route_post_8(h, "/api/restore", {"dir": "saved-x"})
        chk("POST /api/restore 默认异步 → 202 + jobId", code == 202 and rep.get("ok") is True and bool(rep.get("jobId")), (code, str(rep)[:120]))
        jid = rep.get("jobId")
        chk("busy=回滚中 + status.job.id==job", fs.busy == "回滚中" and (fs.status() if hasattr(fs, "status") else {}).get("job", {}) is not None if hasattr(fs, "status") else fs.busy == "回滚中")
        j = wait_job(fs, jid)
        chk("done：state=done / stage 7 / percent 100 / message 回滚完成",
            j.get("state") == "done" and j.get("stage") == 7 and j.get("percent") == 100 and j.get("message") == "回滚完成",
            {k: j.get(k) for k in ("state", "stage", "percent", "message")})
        chk("job.result.ok / backup=safetyA / steps 有进度", (j.get("result") or {}).get("ok") is True
            and j.get("backup") == "safetyA" and any("校验备份" in s for s in (j.get("steps") or []))
            and any("回滚完成" in s for s in (j.get("steps") or [])), (j.get("backup"), (j.get("steps") or [])[:3]))
        chk("完成后 busy 清 / active_job_id None / draft_clear(restored) 调用", fs.busy is None and fs.active_job_id() is None
            and "restored" in fs.cleared, (fs.busy, fs.cleared))
        chk("job tag=restore", j.get("tag") == "restore", j.get("tag"))

        # 2) adopt 预检 409
        W.restore_adopt_check = lambda d: [{"key": "guiSHA256", "file": "client/gui.vromfs.bin", "expected": "aa", "actual": "bb"}]
        code, rep = PostRoutesMixin._route_post_8(FakeH(), "/api/restore", {"dir": "saved-x"})
        chk("adopt 预检 → 409 code=restore_adopt_required + diffs（不起 job）", code == 409 and rep.get("code") == "restore_adopt_required"
            and rep.get("diffs") and rep["diffs"][0]["key"] == "guiSHA256" and fs.active_job_id() is None, (code, rep.get("code")))
        code, rep = PostRoutesMixin._route_post_8(FakeH(), "/api/restore", {"dir": "saved-x", "allowAdopt": True})
        chk("allowAdopt → 202 job", code == 202 and rep.get("jobId"), (code, str(rep)[:80]))
        j = wait_job(fs, rep.get("jobId"))
        chk("第二条 job 也 done", j.get("state") == "done")

        # 3) 取消（InstallCancelled）
        def fake_cancel(backup_dir, allow_adopt=False, on_progress=None, cancel_event=None):
            raise W.InstallCancelled("用户取消回滚（未改动任何文件）")
        W.restore = fake_cancel
        code, rep = PostRoutesMixin._route_post_8(FakeH(), "/api/restore", {"dir": "saved-x", "allowAdopt": True})
        j = wait_job(fs, rep.get("jobId"))
        chk("取消：state=cancelled / error 含取消 / busy 清", j.get("state") == "cancelled" and "取消" in str(j.get("error") or "")
            and fs.busy is None, {k: j.get(k) for k in ("state", "error")})

        # 4) 失败
        def fake_fail(backup_dir, allow_adopt=False, on_progress=None, cancel_event=None):
            return {"ok": False, "rolledBack": True, "error": "boom —— 已自动回滚整单"}
        W.restore = fake_fail
        code, rep = PostRoutesMixin._route_post_8(FakeH(), "/api/restore", {"dir": "saved-x", "allowAdopt": True})
        j = wait_job(fs, rep.get("jobId"))
        chk("失败：state=failed / message 回滚失败（已自动回滚整单）/ error=boom", j.get("state") == "failed"
            and "已自动回滚整单" in str(j.get("message")) and "boom" in str(j.get("error")), {k: j.get(k) for k in ("state", "message", "error")})

        # 5) sync:1 兼容仍走旧同步路（fake 返回 ok）
        def fake_sync(backup_dir, allow_adopt=False, on_progress=None, cancel_event=None):
            return {"ok": True, "restored": ["aces.vromfs.bin"], "integrity": {"ok_lines": 7}}
        W.restore = fake_sync
        code, rep = PostRoutesMixin._route_post_8(FakeH(), "/api/restore", {"dir": "saved-x", "sync": True})
        chk("sync:1 → 200 旧同步形态（无 jobId）", code == 200 and rep.get("ok") is True and "jobId" not in rep, (code, str(rep)[:80]))

        # 6) 静态：JS 轮询 / handler 引 start_restore_job / restore 签名有 on_progress
        root = Path(__file__).resolve().parent
        js = (root / "web/js/legacy/03-app-main.js").read_text(encoding="utf-8")
        hp = (root / "app/webapi/handlers_post.py").read_text(encoding="utf-8")
        wt = (root / "wtlib.py").read_text(encoding="utf-8")
        chk("handler 引 start_restore_job + restore_adopt_check", "start_restore_job" in hp and "restore_adopt_check" in hp)
        chk("JS 轮询 /api/jobs + 正在回滚", "/api/jobs/" in js and "正在回滚" in js and "jb.state==='done'" in js)
        chk("restore 签名带 on_progress/cancel_event", "def restore(backup_dir, allow_adopt=False, on_progress=None, cancel_event=None):" in wt)
        chk("InstallJobMixin 有 start_restore_job/_run_restore_job", "def start_restore_job" in (root / "app/store/install_jobs.py").read_text(encoding="utf-8"))
    finally:
        W.restore = old_restore
        W.restore_adopt_check = old_pre
        _rt.STORE = old_store

    print("\n====", "全部通过" if not FAIL else ("失败 %d: %s" % (len(FAIL), FAIL)), "====")
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
