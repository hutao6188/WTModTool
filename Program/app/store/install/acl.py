# -*- coding: utf-8 -*-
"""app/store/install/acl.py —— A1 机械拆分（方法体逐字符未改）。"""

from ...core import (
    INTEG, MSG, Name, PORT, Path, ROOT, SYNC, W, _ACES_ACL_MARK, _DEVICE_WPCOST_KEY,
    _DYN_BR_MARK, _LEGACY_MOD_ALIASES, _acl_readable, _archive_fp, _backup_once, _cache_load,
    _compile_check, _log_ja, _log_lang, _normalize_elec_entry, _patch_mechanics_key,
    _patch_rebuild_aces_acl, _patch_validate_loadout, _read_text_file, _try_fix_acl,
    _unpatch_mechanics_key, _unpatch_rebuild_aces_acl, _unpatch_validate_loadout,
    _write_bytes_atomic, _write_text_atomic, copy, is_junk_unit, json, note, re,
    repair_acl_files, shutil, subprocess, sys, threading, time, traceback,
    _blk_plain,
    _ci_key,
    _ci_merge,
)

class AclMixin:
    """A1 子 mixin（acl）：方法体逐字符未改。"""

    def aces_fix_state(self):
        state = {"patched": False, "backup": "", "aces": {},
                 "lastRepair": getattr(self, "_aces_acl_last", None), "error": ""}
        try:
            path = self._rebuild_script()
            if path.is_file():
                state["patched"] = _ACES_ACL_MARK in _read_text_file(path)[0]
                bak = path.with_name(path.name + ".bak-" + self.ACES_ACL_BAK)
                state["backup"] = str(bak) if bak.is_file() else ""
            else:
                state["error"] = "找不到 tools/rebuild_mod_resources.py"
        except Exception as exc:
            state["error"] = str(exc)[:200]
        state["aces"] = {str(p): ("readable" if _acl_readable(p) else "denied")
                         for p in self._aces_files() if p.is_file()}
        return state

    def _ensure_aces_acl_patch(self):
        path = self._rebuild_script()
        if not path.is_file():
            return {"ok": False, "error": "找不到 tools/rebuild_mod_resources.py"}
        text, bom, nl = _read_text_file(path)
        if _ACES_ACL_MARK in text:
            return {"ok": True, "changed": False}
        new, ch = _patch_rebuild_aces_acl(text)
        if not ch:
            return {"ok": True, "changed": False}
        _compile_check(new, path)
        _backup_once(path, self.ACES_ACL_BAK)
        _write_text_atomic(path, new, bom, nl)
        note("已给 tools/rebuild_mod_resources.py 注入 aces 权限自愈补丁"
             "（以后游戏重建资源不会再弄丢权限）")
        return {"ok": True, "changed": True}

    def _restore_aces_acl_patch(self):
        path = self._rebuild_script()
        if not path.is_file():
            return {"ok": False, "error": "找不到 tools/rebuild_mod_resources.py"}
        text, bom, nl = _read_text_file(path)
        if _ACES_ACL_MARK not in text:
            return {"ok": True, "changed": False, "note": "重建脚本本来就没有本工具的补丁"}
        new = _unpatch_rebuild_aces_acl(text)
        if new == text:
            return {"ok": False, "error": "找到补丁标记但无法按特征行移除，未改动文件"}
        bak = path.with_name(path.name + ".bak-" + self.ACES_ACL_BAK)
        if bak.is_file():
            bak_text = _read_text_file(bak)[0]
            if new.strip() == bak_text.strip():
                _write_bytes_atomic(path, bak.read_bytes())
                return {"ok": True, "changed": True, "note": "已从 .bak 还原重建脚本"}
        _compile_check(new, path)
        _write_text_atomic(path, new, bom, nl)
        return {"ok": True, "changed": True,
                "note": "已按补丁片段移除（游戏脚本被更新过，未用旧备份覆盖）"}

    def _repair_aces_acl_now(self):
        res = repair_acl_files(self._aces_files())
        self._aces_acl_last = {"at": time.strftime("%Y-%m-%d %H:%M:%S"), "result": res}
        return res

    def _open_packages_with_acl_fix(self):
        """打开归档；权限被锁死时逐级自救（普通权限也能起来）：

        ① Python 侧 icacls/takeown（`_repair_aces_acl_now`，**需要管理员权限**）；
        ② 修不动 → 回退 **UAC 提权脚本** `fix_aces_acl.ps1`（`_try_fix_acl`，会自己弹 UAC）；
        ③ 仍失败 → 抛**人话**错误（不再把原始 PermissionError 堆栈丢给启动流程）。

        背景：管理员启动过游戏/被管理员重建过的 aces.vromfs.bin，普通用户会读不了；
        旧实现只做 ①，普通权限下 takeown/icacls 本身就会失败 → 再 open 仍报错 → 整个工具崩。
        """

        def _attempt():
            for p in self.packages:
                p.open()

        try:
            _attempt()
            return
        except Exception as exc:
            if "Permission" not in (type(exc).__name__ + str(exc))                     and "拒绝访问" not in str(exc):
                raise
            note("检测到资源包权限问题（%s），先尝试 Python 侧修复…" % type(exc).__name__)
            # ① Python 侧（需管理员）
            try:
                res = self._repair_aces_acl_now()
                note("aces 权限自动修复（Python）：%s"
                     % json.dumps(res, ensure_ascii=False)[:300])
            except Exception as exc2:
                note("aces 权限自动修复（Python）失败：%r" % (exc2,))
            try:
                _attempt()
                return
            except Exception:
                pass
            # ② 回退 UAC 提权脚本（会请求管理员）
            try:
                uac = _try_fix_acl()
                note("aces 权限回退 UAC 提权修复：%s"
                     % json.dumps(uac, ensure_ascii=False)[:300])
            except Exception as exc3:
                note("aces 权限回退 UAC 修复失败：%r" % (exc3,))
            try:
                _attempt()
                return
            except Exception:
                pass
            # ③ 仍失败：人话错误（不带原始堆栈），交给 boot 的 acl_denied 分支展示
            _c = ""
            try:
                _c = str(self.packages[0].container) if self.packages else ""
            except Exception:
                _c = ""
            raise RuntimeError(
                "资源包被系统权限锁住，当前用户读不了（Permission denied%s）。\n"
                "处理办法：完全退出游戏后 ① 点页面上的「修复权限」重试；"
                "② 或右键工具目录的「修复aces权限.cmd」→ 以管理员身份运行；"
                "③ 若刚才用管理员启动过游戏，用普通权限重开一次游戏即可。"
                % (("：" + _c) if _c else ""))

    def aces_fix_action(self, action):
        action = str(action or "repair")
        if action == "repair":
            res = self._repair_aces_acl_now()
            note("手动修复 aces 权限：%s" % json.dumps(res, ensure_ascii=False)[:300])
            ok = all(v in ("readable", "granted", "reset", "missing") for v in res.values())
            return self._state_payload(self.aces_fix_state(), ok, action=action, result=res)
        if action == "apply":
            rep = self._ensure_aces_acl_patch()
            return self._state_payload(self.aces_fix_state(), bool(rep.get("ok")),
                                       action=action, result=rep)
        if action == "restore":
            rep = self._restore_aces_acl_patch()
            return self._state_payload(self.aces_fix_state(), bool(rep.get("ok")),
                                       action=action, result=rep)
        raise ValueError("未知 action：%s" % action)
