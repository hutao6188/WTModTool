# -*- coding: utf-8 -*-
"""app/store/install_jobs.py —— fix339（修复建议 2.1）：装机异步 job + 进度 + 取消 + 单写保护。

- `start_install_job(tag)`：立刻返回 {ok, jobId, state}，后台线程跑 `self.install(tag, cancel_event, on_progress)`；
  同时把 `self.busy="安装中"` 置上 → /api/save、/api/restore、/api/install 都因 busy 被拒绝（409，带 jobId）。
- job：state queued/running/done/failed/cancelled、stage 1..7、percent、message、steps、error、backup、result、cancelRequested。
- `cancel_job(jid)`：设 Event；Installer 在安全点（预检后、每个容器替换前、备份后）检查并抛
  InstallCancelled；已替换的容器由 `_install` 的 undo 回滚（沿用现有事务回滚）；job 记 cancelled + rollback。
- 旧同步路径保留：/api/install 传 sync:1 → 直接调 self.install（selftest/脚本兼容）。
- TTL：完成后保留 30 分钟、最多 40 条；`job_get/job_list/job_summary/start` 时顺手清理。
"""
import threading
import time

from ..core import note

JOB_TTL_SECONDS = 1800.0
JOB_KEEP_MAX = 40
JOB_TERMINAL = ("done", "failed", "cancelled")


def _ts():
    return time.strftime("%Y-%m-%d %H:%M:%S")


class InstallJobMixin:
    """装机 job 管理（懒状态，不要求 Store.__init__ 改动）。"""

    def _jobs_ensure(self):
        if getattr(self, "_job_lock", None) is None:
            self._job_lock = threading.RLock()
            self._jobs = {}
            self._job_events = {}
            self._active_job_id = None
            self._job_seq = 0

    def _job_summary(self, job):
        if not isinstance(job, dict):
            return None
        return {k: job.get(k) for k in (
            "id", "state", "tag", "stage", "percent", "message", "error", "backup",
            "cancelRequested", "created", "started", "finished", "createdTs", "startedTs", "finishedTs")}

    def _job_public(self, job, full=False):
        if not isinstance(job, dict):
            return None
        d = self._job_summary(job)
        if full:
            d["steps"] = list(job.get("steps") or [])
            d["result"] = job.get("result")
            d["rollback"] = job.get("rollback")
        return d

    def _job_prune_locked(self):
        now = time.time()
        for jid, j in list(self._jobs.items()):
            if j.get("state") in JOB_TERMINAL:
                end = j.get("finishedTs") or j.get("createdTs") or now
                if now - end > JOB_TTL_SECONDS:
                    self._jobs.pop(jid, None)
                    self._job_events.pop(jid, None)
        fin = [(j.get("finishedTs") or j.get("createdTs") or 0, jid) for jid, j in self._jobs.items()
               if j.get("state") in JOB_TERMINAL]
        if len(fin) > JOB_KEEP_MAX:
            fin.sort()
            for _, jid in fin[:len(fin) - JOB_KEEP_MAX]:
                self._jobs.pop(jid, None)
                self._job_events.pop(jid, None)

    def active_job_id(self):
        self._jobs_ensure()
        with self._job_lock:
            jid = self._active_job_id
            j = self._jobs.get(jid) if jid else None
            if j and j.get("state") not in JOB_TERMINAL:
                return jid
            return None

    def job_summary(self):
        """给 /api/status 的 job 概要：当前 active job，否则最近一条（TTL 内）。"""
        self._jobs_ensure()
        with self._job_lock:
            self._job_prune_locked()
            jid = self._active_job_id
            if jid and self._jobs.get(jid) and self._jobs[jid].get("state") not in JOB_TERMINAL:
                return self._job_public(self._jobs[jid])
            if not self._jobs:
                return None
            last = max(self._jobs.values(), key=lambda j: j.get("createdTs") or 0)
            return self._job_public(last)

    def job_list(self, full=False):
        self._jobs_ensure()
        with self._job_lock:
            self._job_prune_locked()
            return [self._job_public(j, full=full) for j in
                    sorted(self._jobs.values(), key=lambda x: x.get("createdTs") or 0, reverse=True)]

    def job_get(self, jid):
        self._jobs_ensure()
        with self._job_lock:
            self._job_prune_locked()
            return self._job_public(self._jobs.get(str(jid)), full=True)

    def start_install_job(self, tag="webtool"):
        """起一个后台安装 job；若已有写任务在跑 → 返回 busy（handler 转 409）。"""
        self._jobs_ensure()
        with self._job_lock:
            self._job_prune_locked()
            jid_act = self._active_job_id
            jact = self._jobs.get(jid_act) if jid_act else None
            if jact and jact.get("state") not in JOB_TERMINAL:
                return {"ok": False, "busy": True, "code": "busy", "jobId": jid_act,
                        "queuePosition": 0, "job": self._job_public(jact),
                        "error": "已有安装任务在运行（%s），请等它结束" % jid_act}
            if getattr(self, "busy", None):
                return {"ok": False, "busy": True, "code": "busy", "jobId": None,
                        "queuePosition": 0,
                        "error": "已有任务在运行：" + str(self.busy)}
            self._job_seq = int(getattr(self, "_job_seq", 0)) + 1
            now = time.time()
            jid = "job-%d-%d" % (int(now), self._job_seq)
            job = {"id": jid, "state": "queued", "tag": str(tag or "webtool"),
                   "created": _ts(), "createdTs": now, "started": None, "startedTs": None,
                   "finished": None, "finishedTs": None,
                   "stage": 0, "percent": 0, "message": "排队中…", "steps": [],
                   "error": None, "backup": None, "result": None,
                   "cancelRequested": False, "rollback": None}
            ev = threading.Event()
            self._jobs[jid] = job
            self._job_events[jid] = ev
            self._active_job_id = jid
            self.busy = "安装中"
            self.progress = []
        try:
            th = threading.Thread(target=self._run_install_job, args=(jid, tag, ev),
                                  name="wtmod-install-" + jid, daemon=True)
            th.start()
        except Exception as e:
            with self._job_lock:
                job["state"] = "failed"
                job["error"] = "启动安装线程失败：%r" % (e,)
                job["finished"] = _ts()
                job["finishedTs"] = time.time()
                if self._active_job_id == jid:
                    self._active_job_id = None
                self.busy = None
                self._job_events.pop(jid, None)
            return {"ok": False, "code": "job_start_failed", "error": job["error"], "job": self._job_public(job)}
        return {"ok": True, "jobId": jid, "state": "queued", "job": self._job_public(job)}

    def _job_progress(self, jid, msg):
        try:
            msg = str(msg or "")
            with self._job_lock:
                job = self._jobs.get(jid)
                if not job:
                    return
                job["steps"].append(msg)
                if len(job["steps"]) > 400:
                    del job["steps"][:-400]
                job["message"] = msg[:400]
                st = int(job.get("stage") or 0)
                for i, _name, kws in self._INSTALL_PHASES:
                    if any(k in msg for k in kws) and i > st:
                        st = i
                job["stage"] = st
                if st:
                    job["percent"] = max(int(job.get("percent") or 0), min(96, int(st * 100 / 7)))
                    if job.get("cancelRequested") and st < 4:
                        pass
        except Exception:
            pass

    def _run_install_job(self, jid, tag, ev):
        self._jobs_ensure()
        with self._job_lock:
            job = self._jobs.get(jid)
            if job is None:
                try:
                    self._job_events.pop(jid, None)
                except Exception:
                    pass
                if self._active_job_id == jid:
                    self._active_job_id = None
                if getattr(self, "busy", None) == "安装中":
                    self.busy = None
                return
            job["state"] = "running"
            job["started"] = _ts()
            job["startedTs"] = time.time()
            job["message"] = "开始安装…"
            job["percent"] = max(2, int(job.get("percent") or 0))

        def _prog(msg):
            self._job_progress(jid, msg)

        rep = None
        exc = None
        try:
            rep = self.install(tag=tag, cancel_event=ev, on_progress=_prog)
        except Exception as e:
            exc = e
        finally:
            # 成功 → 先清草稿，再把 job 标成 done（保证轮询看到 done 时草稿已清）
            if rep is not None and rep.get("ok"):
                try:
                    self.draft_clear("installed")
                except Exception:
                    pass
            with self._job_lock:
                job["finished"] = _ts()
                job["finishedTs"] = time.time()
                if rep is None:
                    job["state"] = "failed"
                    job["error"] = ("安装异常：%r" % (exc,)) if exc is not None else "安装异常"
                    job["message"] = "安装异常"
                else:
                    job["result"] = rep
                    job["backup"] = rep.get("backup")
                    job["error"] = rep.get("error")
                    job["rollback"] = rep.get("rollback")
                    steps = []
                    try:
                        steps = list(self.progress or [])
                    except Exception:
                        steps = []
                    if steps:
                        job["steps"] = steps[-400:]
                    if rep.get("ok"):
                        job["state"] = "done"
                        job["stage"] = 7
                        job["percent"] = 100
                        job["message"] = "安装完成"
                        job["error"] = None
                    elif rep.get("cancelled"):
                        job["state"] = "cancelled"
                        rb = rep.get("rollback") or {}
                        if isinstance(rb, dict) and rb.get("restored"):
                            job["message"] = "已取消安装（已回滚 %d 个文件）" % len(rb.get("restored") or [])
                        else:
                            job["message"] = "已取消安装（未写入客户端文件）"
                        job["error"] = rep.get("error") or "已取消安装"
                    else:
                        job["state"] = "failed"
                        job["message"] = "安装失败"
                if self._active_job_id == jid:
                    self._active_job_id = None
                self._job_events.pop(jid, None)
                self.busy = None
            try:
                note("安装任务 %s 结束：%s%s" % (jid, job.get("state"),
                                              ("（" + str(job.get("error") or "")[:120] + "）") if job.get("error") else ""))
            except Exception:
                pass

    def cancel_job(self, jid):
        """请求取消：设 cancel_event，由 Installer 在安全点停 + 回滚。幂等。"""
        self._jobs_ensure()
        jid = str(jid or "")
        with self._job_lock:
            job = self._jobs.get(jid)
            if job is None:
                return None
            if job.get("state") in JOB_TERMINAL:
                return {"ok": True, "jobId": jid, "state": job.get("state"), "cancelRequested": False,
                        "note": "任务已结束，无需取消", "job": self._job_public(job)}
            job["cancelRequested"] = True
            job["message"] = "正在取消（等待安全点回滚）…"
            ev = self._job_events.get(jid)
            if ev is not None:
                ev.set()
            out = {"ok": True, "jobId": jid, "state": job.get("state"), "cancelRequested": True,
                   "note": "已请求取消：将在安全点停止并回滚（通常几秒内）", "job": self._job_public(job)}
        return out


    # ------------------------------------------------------------------ fix348（5.3.9）：恢复（回滚）异步 job
    def start_restore_job(self, backup_dir, allow_adopt=False):
        """回滚异步 job：与装机共用同一队列（_jobs/busy/active_job_id/status.job）。"""
        self._jobs_ensure()
        with self._job_lock:
            self._job_prune_locked()
            jid_act = self._active_job_id
            jact = self._jobs.get(jid_act) if jid_act else None
            if jact and jact.get("state") not in JOB_TERMINAL:
                return {"ok": False, "busy": True, "code": "busy", "jobId": jid_act,
                        "queuePosition": 0, "job": self._job_public(jact),
                        "error": "已有任务在运行（%s），请等它结束" % jid_act}
            if getattr(self, "busy", None):
                return {"ok": False, "busy": True, "code": "busy", "jobId": None, "queuePosition": 0,
                        "error": "已有任务在运行：" + str(self.busy)}
            self._job_seq = int(getattr(self, "_job_seq", 0)) + 1
            now = time.time()
            jid = "job-%d-%d" % (int(now), self._job_seq)
            job = {"id": jid, "state": "queued", "tag": "restore",
                   "created": _ts(), "createdTs": now, "started": None, "startedTs": None,
                   "finished": None, "finishedTs": None,
                   "stage": 0, "percent": 0, "message": "排队中…", "steps": [],
                   "error": None, "backup": str(backup_dir or ""), "result": None,
                   "cancelRequested": False, "rollback": None}
            ev = threading.Event()
            self._jobs[jid] = job
            self._job_events[jid] = ev
            self._active_job_id = jid
            self.busy = "回滚中"
            self.progress = []
        try:
            th = threading.Thread(target=self._run_restore_job,
                                  args=(jid, str(backup_dir or ""), bool(allow_adopt), ev),
                                  name="wtmod-restore-" + jid, daemon=True)
            th.start()
        except Exception as e:
            with self._job_lock:
                job["state"] = "failed"
                job["error"] = "启动回滚线程失败：%r" % (e,)
                job["finished"] = _ts()
                job["finishedTs"] = time.time()
                if self._active_job_id == jid:
                    self._active_job_id = None
                self.busy = None
                self._job_events.pop(jid, None)
            return {"ok": False, "code": "job_start_failed", "error": job["error"], "job": self._job_public(job)}
        return {"ok": True, "jobId": jid, "state": "queued", "job": self._job_public(job)}

    def _restore_job_progress(self, jid, msg):
        try:
            with self._job_lock:
                job = self._jobs.get(jid)
                if not job:
                    return
                msg = str(msg or "")[:400]
                job["steps"].append(msg)
                if len(job["steps"]) > 400:
                    del job["steps"][:-400]
                job["message"] = msg
                m = msg
                st, pc = job.get("stage") or 0, job.get("percent") or 0
                if "校验备份" in m:
                    st, pc = 2, 20
                elif "预检" in m:
                    st, pc = 2, 28
                elif "备份当前" in m:
                    st, pc = 4, 40
                elif "备份完成" in m:
                    st, pc = 4, 48
                elif "替换容器" in m:
                    st, pc = 5, 55
                elif "已恢复" in m:
                    st, pc = 5, min(72, (job.get("percent") or 55) + 6)
                elif "清单" in m:
                    st, pc = 6, 80
                elif "完整性" in m:
                    st, pc = 7, 90
                elif "回滚完成" in m:
                    st, pc = 7, 100
                job["stage"] = max(job.get("stage") or 0, st)
                job["percent"] = max(job.get("percent") or 0, pc)
        except Exception:
            pass

    def _run_restore_job(self, jid, backup_dir, allow_adopt, ev):
        from ..core import W as _W
        self._jobs_ensure()
        with self._job_lock:
            job = self._jobs.get(jid)
            if job is None:
                self._job_events.pop(jid, None)
                if self._active_job_id == jid:
                    self._active_job_id = None
                if getattr(self, "busy", None) == "回滚中":
                    self.busy = None
                return
            job["state"] = "running"
            job["started"] = _ts()
            job["startedTs"] = time.time()
            job["message"] = "开始回滚…"
            job["percent"] = max(2, int(job.get("percent") or 0))

        def _prog(msg):
            self._restore_job_progress(jid, msg)

        rep = None
        exc = None
        try:
            rep = _W.restore(backup_dir, allow_adopt=allow_adopt, on_progress=_prog, cancel_event=ev)
        except Exception as e:
            exc = e
        finally:
            if rep is not None and rep.get("ok"):
                try:
                    for pk in self.packages:
                        pk.close()
                        pk.edited.clear()
                        pk._trees.clear()
                    self.ready = False
                    self.boot()
                    if not rep.get("rolledBack"):
                        self.draft_clear("restored")
                except Exception:
                    pass
            with self._job_lock:
                job["finished"] = _ts()
                job["finishedTs"] = time.time()
                if rep is None:
                    cancelled = isinstance(exc, _W.InstallCancelled)
                    job["state"] = "cancelled" if cancelled else "failed"
                    job["error"] = str(exc) if exc is not None else "回滚异常"
                    job["message"] = "已取消回滚（未写入）" if cancelled else "回滚异常"
                else:
                    job["result"] = rep
                    job["backup"] = rep.get("safety_backup") or rep.get("backup") or job.get("backup")
                    job["error"] = rep.get("error")
                    job["rollback"] = {"rolledBack": bool(rep.get("rolledBack"))}
                    if rep.get("ok"):
                        job["state"] = "done"
                        job["stage"] = 7
                        job["percent"] = 100
                        job["message"] = "回滚完成"
                        job["error"] = None
                    else:
                        job["state"] = "failed"
                        job["message"] = "回滚失败" + ("（已自动回滚整单）" if rep.get("rolledBack") else "")
                if self._active_job_id == jid:
                    self._active_job_id = None
                self._job_events.pop(jid, None)
                self.busy = None
            try:
                note("回滚任务 %s 结束：%s%s" % (jid, job.get("state"),
                                            ("（" + str(job.get("error") or "")[:120] + "）") if job.get("error") else ""))
            except Exception:
                pass
