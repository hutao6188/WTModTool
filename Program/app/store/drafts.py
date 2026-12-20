# -*- coding: utf-8 -*-
"""app/store/drafts.py —— fix338（修复建议 4.3）：服务端草稿落盘 + 恢复。

- 每次 /api/save 成功写入内存后，把「成功应用的 changes」累计追加进
  `<Program>/data/drafts/current.json`（单文件当前草稿；含 version/ts/changes/results）。
- 启动/新 Store 第一次访问时若发现草稿文件 → draft_info() 报告 exists/count/ts/version/orphan=True；
  前端显示「发现上次未安装的改动 → 恢复 / 丢弃」。
- restore：按顺序重放草稿 changes（走 self.apply）；全部成功才把 orphan 清掉并更新草稿；
  任一失败 → 返回 ok=False + 明细，**不覆盖原始草稿**。
- discard / install 成功 / reload / restore(备份) → 清草稿并递增 version（让旧标签页的 baseVersion 失效）。
- 版本冲突：/api/save 可带 baseVersion，与当前草稿 version 不一致 → 409（不会静默覆盖）。
"""
import copy
import json
import os
import time
from pathlib import Path

from ..core import PROGRAM_DIR, note

DRAFTS_DIR = Path(PROGRAM_DIR) / "data" / "drafts"
DRAFT_NAME = "current.json"
DRAFT_SCHEMA = "wtmodtool-draft-v1"


def _draft_path():
    return Path(DRAFTS_DIR) / DRAFT_NAME


def _now_ts():
    return time.strftime("%Y-%m-%d %H:%M:%S")


class DraftsMixin:
    """草稿持久化 mixin（懒状态：不要求 Store.__init__ 改动）。"""

    def _draft_ensure(self):
        if getattr(self, "_draft_loaded", False):
            return
        self._draft_loaded = True
        self._draft_changes = []
        self._draft_results = []
        self._draft_version = 0
        self._draft_ts = ""
        self._draft_orphan = False
        self._draft_session = "webtool"
        p = _draft_path()
        try:
            if p.is_file():
                d = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(d, dict):
                    self._draft_version = int(d.get("version") or 0)
                    self._draft_changes = list(d.get("changes") or [])
                    self._draft_results = list(d.get("results") or [])
                    self._draft_ts = str(d.get("ts") or "")
                    self._draft_session = str(d.get("session") or "webtool")
                    # 新进程/新 Store：文件里的改动还没重放进当前内存 → 需要用户恢复/丢弃。
                    # 同进程正常保存后 orphan=False；只有从磁盘「冷加载」才置 True。
                    self._draft_orphan = True
        except Exception as _e:
            try:
                note("读取草稿文件失败（按无草稿处理）：%r" % (_e,))
            except Exception:
                pass

    def _draft_reset_loaded(self):
        """清掉内存里的草稿缓存，强制下次 draft_info 从磁盘重新读（测试/重载用）。"""
        for _a in ("_draft_loaded", "_draft_changes", "_draft_results", "_draft_version",
                   "_draft_ts", "_draft_orphan", "_draft_session"):
            try:
                delattr(self, _a)
            except Exception:
                pass

    def draft_info(self):
        """给 /api/status、/api/save、/api/draft 的草稿摘要。"""
        self._draft_ensure()
        p = _draft_path()
        exists = p.is_file()
        if not exists:
            # 文件外部没了：内存状态同步清空（version 保留递增后的值，继续让旧 baseVersion 失效）
            self._draft_changes = []
            self._draft_results = []
            self._draft_ts = ""
            self._draft_orphan = False
            return {"exists": False, "count": 0, "ts": "", "version": int(self._draft_version),
                    "orphan": False, "session": self._draft_session}
        return {"exists": True, "count": len(self._draft_changes), "ts": self._draft_ts,
                "version": int(self._draft_version), "orphan": bool(self._draft_orphan),
                "session": self._draft_session}

    def _draft_write(self):
        d = Path(DRAFTS_DIR)
        d.mkdir(parents=True, exist_ok=True)
        payload = {"schema": DRAFT_SCHEMA, "version": int(self._draft_version),
                   "ts": self._draft_ts, "session": self._draft_session,
                   "count": len(self._draft_changes),
                   "changes": self._draft_changes, "results": self._draft_results}
        p = _draft_path()
        tmp = p.with_name(p.name + ".tmp.%d" % os.getpid())
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, p)

    def draft_record(self, changes, results=None, session=None):
        """把一批**已成功应用**的 changes 追加进草稿并落盘；返回最新 draft_info()（含 version）。"""
        self._draft_ensure()
        if not changes:
            return self.draft_info()
        self._draft_changes.extend(copy.deepcopy(list(changes)))
        for _r in (results or []):
            if isinstance(_r, dict):
                self._draft_results.append({"kind": _r.get("kind"), "ok": bool(_r.get("ok"))})
            else:
                self._draft_results.append({"kind": None, "ok": True})
        self._draft_version = int(self._draft_version) + 1
        self._draft_ts = _now_ts()
        if session:
            self._draft_session = str(session)[:120]
        self._draft_write()
        return self.draft_info()

    def draft_restore(self):
        """按顺序重放草稿 changes。全部成功才清 orphan 并更新草稿；失败保留原始草稿。"""
        self._draft_ensure()
        p = _draft_path()
        if not p.is_file():
            return {"ok": False, "error": "没有可恢复的草稿"}
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            changes = list(d.get("changes") or [])
        except Exception as _e:
            return {"ok": False, "error": "草稿文件损坏，无法恢复：%r" % (_e,)}
        if not changes:
            return {"ok": False, "error": "草稿里没有改动"}
        rep = self.apply({"changes": copy.deepcopy(changes)})
        results = list(rep.get("results") or [])
        applied = list(getattr(self, "_last_applied_changes", None) or [])
        ok_all = bool(rep.get("ok")) and len(applied) == len(changes)
        if not ok_all:
            errs = []
            for i, r in enumerate(results):
                if not isinstance(r, dict) or not r.get("ok"):
                    errs.append("#%d %s：%s" % (i + 1, (r or {}).get("kind") if isinstance(r, dict) else "?",
                                               (r or {}).get("error") if isinstance(r, dict) else "?"))
            if len(applied) != len(changes) and not errs:
                errs.append("已应用 %d/%d 项" % (len(applied), len(changes)))
            return {"ok": False, "code": "draft_restore_partial",
                    "error": "恢复草稿未全部成功（原始草稿保留未覆盖）：" + "；".join(errs[:6]),
                    "results": results, "applied": len(applied), "total": len(changes),
                    "draft": self.draft_info()}
        # 全部成功：草稿里的 changes 更新为实际生效版本（schema clamp 后的值），orphan 清掉
        self._draft_changes = copy.deepcopy(applied)
        self._draft_results = [{"kind": (r or {}).get("kind"), "ok": True} for r in results]
        self._draft_version = int(self._draft_version) + 1
        self._draft_ts = _now_ts()
        self._draft_orphan = False
        try:
            self._draft_write()
        except Exception as _e:
            return {"ok": False, "error": "草稿已重放但写回草稿文件失败：%r" % (_e,),
                    "results": results, "applied": len(applied), "total": len(changes),
                    "draft": self.draft_info()}
        return {"ok": True, "restored": len(applied), "total": len(changes),
                "results": results, "draft": self.draft_info()}

    def draft_discard(self):
        """丢弃草稿（删文件）；递增 version 让旧标签页 baseVersion 失效。"""
        self._draft_ensure()
        p = _draft_path()
        n = len(self._draft_changes)
        try:
            if p.is_file():
                p.unlink()
        except Exception as _e:
            return {"ok": False, "error": "删除草稿文件失败：%r" % (_e,)}
        self._draft_changes = []
        self._draft_results = []
        self._draft_ts = ""
        self._draft_orphan = False
        self._draft_version = int(self._draft_version) + 1
        return {"ok": True, "discarded": n, "draft": self.draft_info()}

    def draft_clear(self, reason="installed"):
        """清草稿（安装成功 / reload / restore / pending 清空）。与 discard 类似，返回 infO。"""
        self._draft_ensure()
        p = _draft_path()
        n = len(self._draft_changes)
        had = p.is_file()
        try:
            if had:
                p.unlink()
        except Exception as _e:
            try:
                note("清草稿失败（%s）：%r" % (reason, _e))
            except Exception:
                pass
        self._draft_changes = []
        self._draft_results = []
        self._draft_ts = ""
        self._draft_orphan = False
        self._draft_version = int(self._draft_version) + 1
        try:
            self._hist_seen = {}      # fix342：待改动清空 → 历史记录基线也重置（重新编辑同值仍会记历史）
        except Exception:
            pass
        if had or n:
            try:
                note("草稿已清除（%s，%d 项）" % (reason, n))
            except Exception:
                pass
        return {"ok": True, "cleared": n, "reason": reason, "draft": self.draft_info()}
