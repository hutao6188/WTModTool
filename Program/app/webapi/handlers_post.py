# -*- coding: utf-8 -*-
"""do_POST 分支（从 server.py 的 do_POST 机械提取）。

由 tools/split_backend.py --phase D 生成，勿手改。
"""
from .. import runtime as _rt
from ..core import (
    Path, UP, W, _UPDATER_IMPORT_ERR, _aces_readable, _bring_window_to_front, _game_exe_path,
    _game_running_pid, _try_fix_acl, gameloc, note, os, subprocess, threading, time,
)
from .routes import _WT_CONT, _WT_STOP


def _busy_json(store):
    """fix339：统一 409 busy 负载（带当前 jobId / 排队位置 / job 概要）。"""
    jid = None
    job = None
    try:
        jid = store.active_job_id()
    except Exception:
        pass
    try:
        job = store.job_summary()
    except Exception:
        job = None
    return {"ok": False, "busy": True, "code": "busy", "jobId": jid, "queuePosition": 0,
            "error": "任务进行中：" + str(getattr(store, "busy", "") or "安装中"),
            "job": job}


class PostRoutesMixin:
    """do_POST 的分支实现（机械搬运，语义未改）。"""

    # 原 do_POST L1073：p == '/api/fix_acl'
    def _route_post_1(self, p, payload):
        """修复 aces/char/lang 权限；顺手尝试重开归档（P0-4 的「修权限 / 重开归档」入口）。"""
        acl = {}
        try:
            acl = self._repair_aces_acl_now() if hasattr(self, "_repair_aces_acl_now") else {}
        except Exception as e:
            acl = {"error": repr(e)}
        _fix = None
        try:
            _acl_ok = True
            with open(W.ACES, "rb") as _f:
                _f.read(16)
        except Exception:
            _acl_ok = False
        if not _acl_ok:
            try:
                _fix = _try_fix_acl()
            except Exception as _fe:
                _fix = {"tried": True, "ok": False, "needAdmin": True, "detail": repr(_fe)}
            if isinstance(_fix, dict):
                acl["fix"] = _fix
        reloaded = None
        reopen_err = None
        if not _rt.STORE.ready:
            try:
                _rt.STORE._reopen_after_install()
                reloaded = True
            except Exception as e:
                reloaded = False
                reopen_err = repr(e)
        _need = bool(isinstance(_fix, dict) and _fix.get("needAdmin"))
        _user = (os.environ.get("USERDOMAIN", "") + "\\" + os.environ.get("USERNAME", "")).strip("\\")
        _path = str(getattr(W, "ACES", ""))
        return self._send(200, {"ok": bool(_rt.STORE.ready), "acl": acl,
                                "needAdmin": _need, "path": _path, "user": _user or "?",
                                "reloaded": reloaded, "reopenError": reopen_err,
                                "ready": _rt.STORE.ready,
                                "action": ("右键「修复aces权限.cmd」→ 以管理员身份运行（当前用户 %s）" % (_user or "?")) if _need else "",
                                "msg": ("已修复权限并重开归档" if _rt.STORE.ready
                                        else ("aces 无法读取：%s（当前用户 %s）→ 右键「修复aces权限.cmd」以管理员运行" % (_path, _user or "?")) if _need
                                        else "权限已尝试修复，但归档仍打不开（见 reopenError）")})
        return _WT_CONT

    # 原 do_POST L1094：p == '/api/launch_game'
    def _route_post_2(self, p, payload):
        """一键启动游戏：已运行 → 切前台；未运行 → 检查 aces 可读性 → 启动 exe。
                四种情况分别返回 state: already_running / launched / acl_need_fix / no_exe。
                """
        pid, img = _game_running_pid()
        if pid:
            front = _bring_window_to_front(pid)
            return self._send(200, {"ok": True, "state": "already_running",
                                    "pid": pid, "image": img, "front": front,
                                    "msg": "游戏已经在运行（%s，pid %s），已尝试切到前台" % (img, pid)})
        if not _aces_readable():
            fix = _try_fix_acl()
            if not _aces_readable():
                return self._send(200, {"ok": False, "state": "acl_need_fix",
                                        "error": "aces.vromfs.bin 当前用户读不了，游戏启动会报资源错误",
                                        "fix": fix,
                                        "hint": "请用管理员运行工具目录下的「修复aces权限.cmd」，再点启动游戏"})
        exe = _game_exe_path()
        if exe is None:
            return self._send(200, {"ok": False, "state": "no_exe",
                                    "error": "游戏目录里找不到 WarThunderOffline.exe / aces.exe",
                                    "game": str(W.GAME)})
        try:
            proc = subprocess.Popen([str(exe)], cwd=str(Path(W.GAME)),
                                    creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
        except OSError as e:
            # 实测：WarThunderOffline.exe 的清单是 requireAdministrator，非管理员直接拉起会
            # WinError 740（"请求的操作需要提升"）→ 改用 UAC 提权启动（玩家点「是」即可）。
            if getattr(e, "winerror", None) == 740:
                try:
                    ps = ("Start-Process -FilePath '%s' -WorkingDirectory '%s' -Verb RunAs"
                          % (str(exe).replace("'", "''"), str(Path(W.GAME)).replace("'", "''")))
                    r2 = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                                         "-Command", ps], capture_output=True, timeout=60,
                                        encoding="utf-8", errors="replace")
                    if r2.returncode == 0:
                        note("启动游戏（UAC 提权）：" + str(exe))
                        return self._send(200, {"ok": True, "state": "launched",
                                                "elevated": True, "pid": None,
                                                "exe": str(exe), "game": str(W.GAME),
                                                "msg": "已请求管理员权限启动游戏（请在 UAC 弹窗点「是」）"})
                except Exception:
                    pass
                return self._send(200, {"ok": False, "state": "launch_failed",
                                        "error": "游戏需要管理员权限，提权启动也被取消/失败",
                                        "hint": "右键工具「以管理员身份运行」后，再点「启动游戏」",
                                        "exe": str(exe)})
            return self._send(200, {"ok": False, "state": "launch_failed",
                                    "error": "启动失败：%s" % e, "exe": str(exe)})
        note("启动游戏：" + str(exe) + "（pid " + str(proc.pid) + "）")
        return self._send(200, {"ok": True, "state": "launched",
                                "pid": proc.pid, "exe": str(exe), "game": str(W.GAME),
                                "msg": "已启动游戏"})
        return _WT_CONT

    # 原 do_POST L1147：p == '/api/shutdown'
    def _route_post_3(self, p, payload):
        def _shutdown():
            time.sleep(0.4)
            try:
                W.release_tool_lock()   # fix343：/api/shutdown 走 os._exit → 必须先释放 .wttool.lock
            except Exception:
                pass
            os._exit(0)
        threading.Thread(target=_shutdown, daemon=True).start()
        return self._send(200, {"ok": True, "msg": "正在停止 WT 改模工具…"})
        return _WT_CONT

    # 原 do_POST L1155：p == '/api/config'
    def _route_post_4(self, p, payload):
        ok, msg = gameloc.set_game(payload.get("gamePath"))
        return self._send(200, {"ok": ok, "message": msg,
                                "restartRequired": True if ok else False})
        return _WT_CONT

    # 原 do_POST L1159：p == '/api/pending'
    def _route_post_5(self, p, payload):
        if not _rt.STORE.ready:
            return self._send(503, {"ok": False, **self._not_ready_payload()})
        if _rt.STORE.busy:
            return self._send(409, {"error": "任务进行中：" + _rt.STORE.busy})
        action = payload.get("action") or "revert"
        if action == "revert":
            rid = str(payload.get("id") or "")
            if not rid:
                return self._send(400, {"error": "缺少 id"})
            try:
                res = _rt.STORE.revert_pending(rid)
                # fix338：内存 pending 已清空（且无 Mod/ 待生效）→ 草稿也清掉
                try:
                    if res.get("count") == 0 and not res.get("dirty") \
                            and not ((_rt.STORE.mods_pending_state() or {}).get("pending")):
                        _rt.STORE.draft_clear("pending-empty")
                except Exception:
                    pass
                res["draft"] = _rt.STORE.draft_info()
                return self._send(200, res)
            except KeyError as e:
                return self._send(404, {"error": str(e)})
        return self._send(400, {"error": "unknown action"})
        return _WT_CONT

    # 原 do_POST L1175：p == '/api/save'
    def _route_post_6(self, p, payload):
        if not _rt.STORE.ready:
            return self._send(503, {"ok": False, **self._not_ready_payload()})
        if not _rt.STORE.integrity_ok:
            return self._send(403, {"error": "文件已损坏：" + _rt.STORE.integrity_msg})
        # 双保险（P0-1）：装机/回滚进行中不接受新改动——apply 会改内存树，
        # 而装机正在用它打包，边装边改会产出「容器与清单不一致」的坏档。
        if _rt.STORE.busy:
            return self._send(409, _busy_json(_rt.STORE))
        # fix338（4.3）：草稿版本冲突 → 409（另一个标签页已改）；不静默覆盖。
        _base = payload.get("baseVersion")
        if _base is not None:
            try:
                _bv = int(_base)
            except Exception:
                _bv = None
            _dg = _rt.STORE.draft_info()
            if _bv is None or _bv != int(_dg.get("version") or 0):
                return self._send(409, {
                    "ok": False, "code": "draft_conflict",
                    "error": ("另一个页面已修改未安装改动（草稿版本 %s → 当前 %s）；本次未写入，请刷新页面后再试"
                              % (_base, _dg.get("version"))),
                    "baseVersion": _base, "draftVersion": _dg.get("version"), "draft": _dg})
        rep = _rt.STORE.apply(payload)
        # fix338：成功应用的改动立即落盘为服务端草稿（手动保存 / 30s 自动保存同一入口）。
        try:
            _ac = list(getattr(_rt.STORE, "_last_applied_changes", None) or [])
            if _ac:
                _d = _rt.STORE.draft_record(_ac, results=rep.get("results") or [],
                                            session=payload.get("session") or "")
                rep["draft"] = _d
                rep["draftVersion"] = _d.get("version")
        except Exception as _de:
            rep["draftError"] = repr(_de)
        try:
            rep["touched"] = _rt.STORE.touched_groups(payload.get("changes") or [])
        except Exception:
            rep["touched"] = []
        # fix342（5.3.2）：字段级历史（只记本次成功 apply 后新出现/值变化的 pending 字段）
        try:
            if list(getattr(_rt.STORE, "_last_applied_changes", None) or []):
                _hrec = _rt.STORE.history_record_apply(payload)
                if isinstance(_hrec, dict) and _hrec.get("ok"):
                    rep["history"] = {"recorded": _hrec.get("recorded", 0), "batchId": _hrec.get("batchId")}
                    rep["historyRecorded"] = _hrec.get("recorded", 0)
        except Exception as _he:
            rep["historyError"] = repr(_he)
        _async_started = False
        _sync = bool(payload.get("sync"))
        if payload.get("install") and rep["ok"]:
            if any(pk.edited for pk in _rt.STORE.packages):
                if _sync:
                    rep["install"] = _rt.STORE.install(payload.get("tag") or "webtool")
                else:
                    # fix339（2.1）：异步 job —— 立刻返回 202 jobId，重活在后台线程
                    _jr = _rt.STORE.start_install_job(payload.get("tag") or "webtool")
                    if _jr.get("ok"):
                        _async_started = True
                        rep["jobId"] = _jr.get("jobId")
                        rep["install"] = {"ok": True, "async": True, "jobId": _jr.get("jobId"),
                                          "state": _jr.get("state") or "queued", "job": _jr.get("job")}
                    else:
                        rep["jobId"] = _jr.get("jobId")
                        rep["install"] = {"ok": False, "async": True, "busy": bool(_jr.get("busy")),
                                          "code": _jr.get("code") or "busy", "error": _jr.get("error"),
                                          "jobId": _jr.get("jobId"), "job": _jr.get("job")}
            else:
                # 只有直接改明文 JSON 的改动（如分房权重 BR）：已直接落盘，无需打包安装
                mods = _rt.STORE.mods_pending_state()
                if mods.get("pending"):
                    rep["install"] = {
                        "ok": True, "direct": True, "modsOnly": True, "mods": mods,
                        "note": ("Mod/ 目录（跨国/自定义副本）已写入，本次没有需要打包的容器改动；"
                                         "完全退出游戏再启动，游戏会自动 prepare_mods + 重建资源。")}
                else:
                    rep["install"] = {"ok": True, "direct": True,
                                      "note": "权重等字段已直接写入 unit-catalog.json，无需打包安装"}
        rep["mods"] = _rt.STORE.mods_pending_state()
        # install 成功（含 modsOnly/direct 分支）→ 清草稿；/api/save 里 install:true 同样走这里
        try:
            if (not _async_started) and rep.get("install") and rep["install"].get("ok"):
                _rt.STORE.draft_clear("installed")
        except Exception:
            pass
        rep["draft"] = _rt.STORE.draft_info()
        rep["draftVersion"] = rep["draft"].get("version")
        _code = 202 if _async_started else (409 if (rep.get("install") or {}).get("busy") else 200)
        return self._send(_code, rep)
        return _WT_CONT

    # 原 do_POST L1205：p == '/api/install'
    def _route_post_7(self, p, payload):
        if not _rt.STORE.ready:
            return self._send(503, {"ok": False, **self._not_ready_payload()})
        if not _rt.STORE.integrity_ok:
            return self._send(403, {"error": "文件已损坏：" + _rt.STORE.integrity_msg})
        if _rt.STORE.busy:
            return self._send(409, _busy_json(_rt.STORE))
        if not any(pk.edited for pk in _rt.STORE.packages):
            mods = _rt.STORE.mods_pending_state()
            if mods.get("pending"):
                # 只有 Mod/ 目录改动：不经过 aces/char，游戏启动时自己重建；不能当错误。
                try:
                    _rt.STORE.draft_clear("installed")
                except Exception:
                    pass
                return self._send(200, {"ok": True, "modsOnly": True, "mods": mods,
                                        "note": ("跨国/自定义副本已写进 Mod/ 目录，"
                                                         "无需安装；完全退出游戏再启动即可自动生效。")})
            return self._send(400, {"error": "没有待写入的改动"})
        if payload.get("sync"):
            # fix339：同步兼容模式（selftest/脚本）——旧行为，阻塞到完成
            rep = _rt.STORE.install(payload.get("tag") or "webtool")
            try:
                if rep.get("ok"):
                    _rt.STORE.draft_clear("installed")
            except Exception:
                pass
            rep["draft"] = _rt.STORE.draft_info()
            rep["draftVersion"] = rep["draft"].get("version")
            rep["mods"] = _rt.STORE.mods_pending_state()
            return self._send(200, rep)
        # fix339（2.1）：默认异步 —— 立刻 202 jobId；进度查 GET /api/jobs/<id>；取消 POST /api/jobs/<id>/cancel
        _jr = _rt.STORE.start_install_job(payload.get("tag") or "webtool")
        if not _jr.get("ok"):
            return self._send(409, {"ok": False, "busy": True, "code": _jr.get("code") or "busy",
                                    "error": _jr.get("error"), "jobId": _jr.get("jobId"),
                                    "queuePosition": _jr.get("queuePosition", 0), "job": _jr.get("job")})
        return self._send(202, {"ok": True, "jobId": _jr.get("jobId"), "state": _jr.get("state") or "queued",
                                "job": _jr.get("job"), "draft": _rt.STORE.draft_info(),
                                "draftVersion": _rt.STORE.draft_info().get("version")})
        return _WT_CONT

    # 原 do_POST L1223：p == '/api/restore'
    # 原 do_POST L1223：p == '/api/restore'
    def _route_post_8(self, p, payload):
        if _rt.STORE.busy:
            return self._send(409, _busy_json(_rt.STORE))
        _allow_adopt = bool(payload.get("allowAdopt") or payload.get("allow_adopt"))
        _dir = payload.get("dir") or ""
        # fix348（5.3.9）：默认异步 job（202 jobId + /api/jobs/<id> 轮询）；sync:1 保留旧同步路径（selftest/脚本）。
        if not bool(payload.get("sync")):
            if not _allow_adopt:
                try:
                    _diffs = W.restore_adopt_check(_dir)
                except Exception:
                    _diffs = []
                if _diffs:
                    return self._send(409, {"ok": False, "code": "restore_adopt_required",
                                            "error": "恢复前发现 %d 个『备份未包含的校验文件』与备份清单不一致（当前磁盘 ≠ 备份时刻）；默认不静默采纳。请确认：保持现状并按实际文件重算清单（allowAdopt=true），或中止。" % len(_diffs),
                                            "diffs": _diffs, "dir": _dir})
            _jr = _rt.STORE.start_restore_job(_dir, _allow_adopt)
            if not _jr.get("ok"):
                if _jr.get("busy"):
                    return self._send(409, _busy_json(_rt.STORE))
                return self._send(500, {"ok": False, "error": _jr.get("error") or "回滚任务启动失败", "job": _jr.get("job")})
            return self._send(202, {"ok": True, "async": True, "jobId": _jr.get("jobId"),
                                    "state": _jr.get("state"), "job": _jr.get("job")})
        try:
            rep = W.restore(payload.get("dir") or "", allow_adopt=_allow_adopt)
        except W.RestoreAdoptRequired as e:
            # fix341（5.3）：备份未包含的校验文件与备份清单不一致 → 不静默 adopt；列差异让前端确认
            return self._send(409, {"ok": False, "code": "restore_adopt_required",
                                    "error": str(e), "diffs": e.diffs,
                                    "dir": payload.get("dir") or ""})
        except FileNotFoundError as e:
            return self._send(404, {"error": "备份目录不存在：%s" % e})
        except ValueError as e:
            # 备份校验不通过（版本不符 / 摘要不符 / 缺校验信息）——拒绝回滚，别写坏客户端
            return self._send(422, {"error": str(e)})
        if rep.get("rolledBack"):
            # 恢复过程/恢复后校验失败 → restore() 已自动回滚整单，客户端保持恢复前状态
            note("恢复失败，已自动回滚整单：" + str(rep.get("error") or "")[:300]
                 + " ← " + (payload.get("dir") or ""))
        else:
            note(("回滚成功 " if rep["ok"] else "回滚后完整性异常 ")
                 + (payload.get("dir") or "")
                 + (("（" + rep["note"] + "）") if rep.get("note") else ""))
        for pk in _rt.STORE.packages:
            pk.close()
            pk.edited.clear()
            pk._trees.clear()
        _rt.STORE.ready = False
        _rt.STORE.boot()
        # fix338：回滚到备份后旧草稿已无意义 → 清掉（只有未回滚时才清）
        try:
            if not rep.get("rolledBack"):
                _rt.STORE.draft_clear("restored")
        except Exception:
            pass
        rep["draft"] = _rt.STORE.draft_info()
        return self._send(200, rep)
        return _WT_CONT

    # 原 do_POST L1248：p == '/api/backups/cleanup'
    def _route_post_9(self, p, payload):
        if _rt.STORE.busy:
            return self._send(409, _busy_json(_rt.STORE))
        keep = payload.get("keep")
        max_mb = payload.get("maxMb")
        pr = W.prune_backups(keep=keep, max_mb=max_mb)
        note("清理旧备份：删除 %d 份，释放 %.1f MB，剩余 %d 份 / %.1f MB"
             % (len(pr["removed"]), pr["freedBytes"] / 1048576.0,
                pr["kept"], pr["totalBytes"] / 1048576.0))
        return self._send(200, {"ok": True, **pr})
        return _WT_CONT

    # 原 do_POST L1259：p == '/api/reload'
    def _route_post_10(self, p, payload):
        if _rt.STORE.busy:
            return self._send(409, _busy_json(_rt.STORE))
        for pk in _rt.STORE.packages:
            pk.close()
            pk.edited.clear()
            pk._trees.clear()
        _rt.STORE.ready = False
        _rt.STORE.boot()
        # fix338：/api/reload = 丢弃全部内存改动 → 待改动清空 → 草稿也清掉
        try:
            _rt.STORE.draft_clear("reload")
        except Exception:
            pass
        return self._send(200, {"ok": True, "draft": _rt.STORE.draft_info()})
        return _WT_CONT

    # fix342（5.3.7）：一键回原厂（默认 dry-run/需 confirm='RESET'；本轮只实现+mock 测试，不在真实 F: 执行）
    def _route_post_factory_reset(self, p, payload):
        if not _rt.STORE.ready:
            return self._send(503, {"ok": False, **self._not_ready_payload()})
        if _rt.STORE.busy:
            return self._send(409, _busy_json(_rt.STORE))
        confirm = str(payload.get("confirm") or "")
        try:
            if not confirm:
                return self._send(400, {"ok": False, "code": "confirm_required",
                                        "error": "一键回原厂需要显式确认：danger 操作，请先看 /api/factory-reset/info 清单并在 confirm 传 'RESET'",
                                        "plan": W.factory_reset_plan()})
            rep = W.factory_reset(apply=True, confirm=confirm,
                                  allow_partial=(payload.get("allowPartial", True) is not False))
            if rep.get("ok"):
                try:
                    for pk in _rt.STORE.packages:
                        pk.close(); pk.edited.clear(); pk.dropped.clear(); pk._trees.clear()
                    _rt.STORE.ready = False
                    _rt.STORE.boot()
                    try:
                        _rt.STORE.history_reset_seen()
                    except Exception:
                        pass
                    try:
                        _rt.STORE.draft_clear("factory-reset")
                    except Exception:
                        pass
                    rep["ready"] = _rt.STORE.ready
                    rep["units"] = len(_rt.STORE.units)
                    rep["draft"] = _rt.STORE.draft_info()
                except Exception as e:
                    rep["postError"] = repr(e)
            _code = 400 if rep.get("code") == "confirm_required" else 200
            return self._send(_code, rep)
        except Exception as e:
            return self._send(500, {"ok": False, "error": str(e)})

    # fix342（5.3.2）：字段级历史撤销（单条 / ids / 最近一批 / batchId）
    def _route_post_history_undo(self, p, payload):
        if not _rt.STORE.ready:
            return self._send(503, {"ok": False, **self._not_ready_payload()})
        if _rt.STORE.busy:
            return self._send(409, _busy_json(_rt.STORE))
        rep = _rt.STORE.history_undo(
            ident=payload.get("id"),
            ids=payload.get("ids") if isinstance(payload.get("ids"), list) else None,
            last=bool(payload.get("last")),
            batch_id=payload.get("batchId") or payload.get("batch_id"),
            force=bool(payload.get("force")))
        # 撤销后若 pending 已清空 → 草稿（fix338）也清掉，避免重启恢复把已撤销改动重新应用
        try:
            if rep.get("ok") and rep.get("pendingCount") == 0:
                _rt.STORE.draft_clear("history-undo")
        except Exception:
            pass
        rep["draft"] = _rt.STORE.draft_info()
        return self._send(200, rep)

    # fix341（5.3）：备份增强 —— pin 切换 / 立即校验
    def _route_post_backup_pin(self, p, payload):
        try:
            r = W.set_backup_pinned(payload.get("dir") or "", bool(payload.get("pinned", True)))
        except ValueError as e:
            return self._send(400, {"ok": False, "error": str(e)})
        except FileNotFoundError:
            return self._send(404, {"ok": False, "error": "备份目录不存在"})
        try:
            r["items"] = W.backups()[:40]
        except Exception:
            pass
        return self._send(200, r)

    def _route_post_backup_verify(self, p, payload):
        d = payload.get("dir") or ""
        if not W.backup_dir_ok(d):
            return self._send(400, {"ok": False, "error": "不是合法的备份目录（仅允许 work/_before-*）"})
        try:
            chk = W.verify_backup(d)
        except Exception as e:
            return self._send(500, {"ok": False, "error": str(e)})
        return self._send(200, {"ok": bool(chk.get("ok")), "dir": d, "verify": chk})

    # fix344（5.3.3）：导入备份 zip（payload: {filename, data: base64 或 dataURL}）
    def _route_post_backup_import(self, p, payload):
        try:
            if _rt.STORE.busy:
                return self._send(409, _busy_json(_rt.STORE))
        except Exception:
            pass
        try:
            import base64 as _b64
            raw = payload.get("data") or ""
            if not isinstance(raw, str) or not raw:
                return self._send(400, {"ok": False, "error": "缺少 zip 数据（data，base64）"})
            if raw.startswith("data:") and "," in raw:
                raw = raw.split(",", 1)[1]
            try:
                b = _b64.b64decode(raw)
            except Exception as e:
                return self._send(400, {"ok": False, "error": "base64 解码失败：%s" % e})
            r = W.import_backup_zip(b, payload.get("filename") or "")
        except ValueError as e:
            return self._send(400, {"ok": False, "error": str(e)})
        except Exception as e:
            return self._send(500, {"ok": False, "error": str(e)})
        try:
            r["items"] = W.backups()[:40]
        except Exception:
            pass
        return self._send(200, r)

    # fix338（4.3）：服务端草稿恢复/丢弃/查询
    def _route_post_draft(self, p, payload):
        if not _rt.STORE.ready:
            return self._send(503, {"ok": False, **self._not_ready_payload()})
        if _rt.STORE.busy:
            return self._send(409, _busy_json(_rt.STORE))
        action = str(payload.get("action") or "").strip()
        try:
            if action == "restore":
                rep = _rt.STORE.draft_restore()
            elif action == "discard":
                rep = _rt.STORE.draft_discard()
            elif action == "info":
                rep = {"ok": True}
            else:
                return self._send(400, {"ok": False, "error": "unknown action: %s" % action})
        except Exception as e:
            rep = {"ok": False, "error": str(e)[:400]}
        rep["draft"] = _rt.STORE.draft_info()
        rep["draftVersion"] = rep["draft"].get("version")
        return self._send(200, rep)

    # fix339（2.1）：取消装机 job（安全点停 + 回滚）
    def _route_post_job_cancel(self, p, payload):
        jid = str(p or "").strip()
        if jid.startswith("/api/jobs/"):
            jid = jid[len("/api/jobs/"):]
        if jid.endswith("/cancel"):
            jid = jid[:-len("/cancel")]
        jid = jid.strip("/")
        r = _rt.STORE.cancel_job(jid)
        if r is None:
            return self._send(404, {"ok": False, "error": "job 不存在或已过期：%s" % jid})
        r["job"] = _rt.STORE.job_get(jid)
        return self._send(200, r)

    # 原 do_POST L1270：p == '/api/cross-mod'
    def _route_post_11(self, p, payload):
        action = payload.get("action")
        if action == "add":
            rep = _rt.STORE._cross_mod_add(
                payload.get("base") or "", payload.get("country") or "",
                payload.get("gold"), payload.get("displayName") or "")
            return self._send(200, rep)
        if action == "remove":
            rep = _rt.STORE._cross_mod_remove(payload.get("id") or "")
            return self._send(200, rep)
        if action == "duplicate":
            # 复制载具：在本国高级载具栏复制 N 份
            rep = _rt.STORE._cross_mod_duplicate(
                payload.get("unit") or "", payload.get("count"),
                payload.get("gold"))
            return self._send(200, rep)
        if action == "hidden-batch":
            # 隐藏载具（无 shopGroup）批量进高级栏；默认 dry-run
            rep = _rt.STORE._cross_mod_add_hidden(
                include_props=bool(payload.get("includeProps")),
                write=bool(payload.get("write")),
                gold=payload.get("gold"))
            return self._send(200, rep)
        return self._send(400, {"error": "unknown action"})
        return _WT_CONT

    # 原 do_POST L1294：p == '/api/modification-sync/unpollute'
    def _route_post_12(self, p, payload):
        if not _rt.STORE.ready:
            return self._send(503, {"ok": False, "error": "正在打开归档，请稍候"})
        _u = str(payload.get("unit") or "")
        try:
            _off = int(payload.get("offset") or 0)
            _lim = int(payload.get("limit") or 0)
        except Exception:
            _off, _lim = 0, 0
        if _u:
            return self._send(200, _rt.STORE.modification_unpollute([_u]))
        return self._send(200, _rt.STORE.modification_unpollute(None, _off, _lim))
        return _WT_CONT

    # 原 do_POST L1306：p == '/api/modification-sync/repair-all'
    def _route_post_13(self, p, payload):
        if not _rt.STORE.ready:
            return self._send(503, {"ok": False, "error": "正在打开归档，请稍候"})
        try:
            _off = int(payload.get("offset") or 0)
            _lim = int(payload.get("limit") or 0)
        except Exception:
            _off, _lim = 0, 0
        return self._send(200, _rt.STORE.modification_repair_all(_off, _lim))
        return _WT_CONT

    # 原 do_POST L1315：p == '/api/modification-sync/catalog-repair'
    def _route_post_14(self, p, payload):
        if not _rt.STORE.ready:
            return self._send(503, {"ok": False, "error": "正在打开归档，请稍候"})
        return self._send(200, _rt.STORE.catalog_repair())
        return _WT_CONT

    # 原 do_POST L1319：p == '/api/modification-sync/repair'
    def _route_post_15(self, p, payload):
        if not _rt.STORE.ready:
            return self._send(503, {"ok": False, "error": "正在打开归档，请稍候"})
        u = str(payload.get("unit") or "")
        if not u:
            return self._send(400, {"ok": False, "error": "缺 unit"})
        return self._send(200, {"ok": True, **_rt.STORE._sync_tool_modifications([u])})
        return _WT_CONT

    # 原 do_POST L1326：p == '/api/backend-catalogs/repair'
    def _route_post_16(self, p, payload):
        if not _rt.STORE.ready:
            return self._send(503, {"ok": False, **self._not_ready_payload()})
        if _rt.STORE.busy:
            return self._send(409, {"error": "任务进行中：" + _rt.STORE.busy})
        try:
            return self._send(200, _rt.STORE.backend_catalogs_repair())
        except Exception as e:
            return self._send(500, {"ok": False, "error": str(e)})
        return _WT_CONT

    # 原 do_POST L1335：p == '/api/noloadoutbr'
    def _route_post_17(self, p, payload):
        if _rt.STORE.busy:
            return self._send(409, {"error": "已有任务在跑：" + _rt.STORE.busy})
        on = payload.get("on")
        if type(on) is not bool:
            return self._send(400, {"error": "缺少 on: true/false"})
        rep = _rt.STORE.noloadoutbr_set(on)
        return self._send(200, rep)
        return _WT_CONT

    # 原 do_POST L1344：p == '/api/aces-fix'
    def _route_post_18(self, p, payload):
        if _rt.STORE.busy:
            return self._send(409, {"error": "已有任务在跑：" + _rt.STORE.busy})
        rep = _rt.STORE.aces_fix_action(payload.get("action") or "repair")
        return self._send(200, rep)
        return _WT_CONT

    # 原 do_POST L1350：p == '/api/update/apply'
    def _route_post_19(self, p, payload):
        if UP is None:
            return self._send(200, {"ok": False,
                                    "error": "更新模块不可用：%s" % (_UPDATER_IMPORT_ERR or "未加载")})
        if _rt.STORE.busy:
            return self._send(409, {"error": "任务进行中：" + _rt.STORE.busy + "，请等它结束"})
        dry_run = bool(payload.get("dryRun"))
        try:
            _allow_insecure = bool(payload.get("allowInsecure") or payload.get("allow_insecure"))
            rep = UP.apply_update(W.TOOL_VERSION, dry_run=dry_run, allow_insecure=_allow_insecure)
            if _allow_insecure:
                note("⚠ 更新使用了 allow_insecure（跳过 TLS 证书校验）—— 请确认网络环境可信")
            if rep.get("ok") and not rep.get("dryRun"):
                note("便捷更新：%s（备份 %s，替换 %d 个文件）"
                     % (rep.get("message") or "成功", rep.get("backupDir") or "?",
                        len(rep.get("replaced") or [])))
            return self._send(200, rep)
        except Exception as e:
            return self._internal_error(e)
        return _WT_CONT

    # A3：GET→POST 迁移后的正式入口（原 GET 分支引用未定义 payload，必 500）
    def _route_post_20(self, p, payload):
        """补弹药链：twin/wpcost/lang/catalog 一路补齐（{unit, blk, bulletName}）。"""
        if not _rt.STORE.ready:
            return self._send(503, {"ok": False, "error": "正在打开归档，请稍候"})
        unit = str(payload.get("unit") or "")
        if not unit:
            return self._send(400, {"error": "缺少 unit（要修哪台载具的弹药链）"})
        try:
            return self._send(200, _rt.STORE.ammo_chain_repair(
                unit, payload.get("blk"), payload.get("bulletName")))
        except Exception as e:
            return self._internal_error(e)

    def _route_post_profile_clean(self, p, payload):
        """POST /api/profile-clean：清 profile 孤儿 cross/mod 引用（先备份；游戏运行中拒绝）。"""
        if not _rt.STORE.ready:
            return self._send(503, {"ok": False, "error": "正在打开归档，请稍候"})
        try:
            return self._send(200, _rt.STORE.profile_clean_orphans())
        except Exception as e:
            return self._internal_error(e)

    # fix300：POST /api/gui-patch —— 界面补丁 应用/还原（直接改 client/gui.vromfs.bin；游戏运行中拒绝）
    def _route_post_gui_patch(self, p, payload):
        if _rt.STORE.busy:
            return self._send(409, {"error": "已有任务在跑：" + _rt.STORE.busy})
        if not _rt.STORE.ready:
            return self._send(503, {"ok": False, "error": "正在打开归档，请稍候"})
        action = str((payload or {}).get("action") or "").strip().lower()
        if action not in ("apply", "restore"):
            return self._send(400, {"ok": False, "error": "action 只能是 apply / restore"})
        rep = _rt.STORE.gui_patch_action(action)
        return self._send(200, rep)
        return _WT_CONT
