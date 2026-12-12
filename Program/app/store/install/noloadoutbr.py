# -*- coding: utf-8 -*-
"""app/store/install/noloadoutbr.py —— A1 机械拆分（方法体逐字符未改）。"""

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

class NoloadoutbrMixin:
    """A1 子 mixin（noloadoutbr）：方法体逐字符未改。"""

    def _noloadoutbr_files(self):
        return (self._backend_file("mod_loader.py"),
                self._backend_file("dynamic_battle_ratings.py"))

    def _noloadoutbr_dir(self):
        return Path(W.GAME) / "Mod" / self.NO_LOADOUT_BR_ID

    def noloadoutbr_state(self):
        """开关状态：后端两处补丁 / 模组文件 / config 启用 / 是否完全生效。"""
        state = {"modId": self.NO_LOADOUT_BR_ID, "active": False,
                 "backendModLoader": False, "backendDynamicBR": False,
                 "modFiles": False, "enabled": False, "externalPatch": False,
                 "backup": [], "error": "",
                 "note": "改动后需要完全退出游戏再启动才生效（后端在游戏进程里运行）。"}
        try:
            ml, br = self._noloadoutbr_files()
            ml_text = _read_text_file(ml)[0] if ml.is_file() else ""
            br_text = _read_text_file(br)[0] if br.is_file() else ""
            state["backendModLoader"] = self.NOLOADOUTBR_KEY in ml_text
            state["backendDynamicBR"] = _DYN_BR_MARK in br_text
            state["backup"] = [str(p) for p in (
                ml.with_name(ml.name + ".bak-" + self.NOLOADOUTBR_BAK),
                br.with_name(br.name + ".bak-" + self.NOLOADOUTBR_BAK)) if p.is_file()]
            d = self._noloadoutbr_dir()
            state["modFiles"] = (d / "mod.json").is_file() and (d / "rules.json").is_file()
            state["enabled"] = self._mod_enabled_now(self.NO_LOADOUT_BR_ID)
            state["active"] = bool(state["backendModLoader"] and state["backendDynamicBR"]
                                   and state["modFiles"] and state["enabled"])
            state["externalPatch"] = bool((state["backendModLoader"] or state["backendDynamicBR"])
                                          and not state["backup"])
        except Exception as exc:
            state["error"] = str(exc)[:200]
        return state

    def _apply_noloadoutbr_backend(self):
        """给游戏 backend 打两处补丁（先编译校验、再备份、最后原子写）。"""
        changed = []
        ml, br = self._noloadoutbr_files()
        for path in (ml, br):
            if not path.is_file():
                raise ValueError("找不到 %s（游戏目录设置不对？）" % path)
        text, bom, nl = _read_text_file(ml)
        new, ch = _patch_mechanics_key(text, self.NOLOADOUTBR_KEY, self.NOLOADOUTBR_VALUE)
        if ch:
            _compile_check(new, ml)
            _backup_once(ml, self.NOLOADOUTBR_BAK)
            _write_text_atomic(ml, new, bom, nl)
            changed.append(ml.name)
        text, bom, nl = _read_text_file(br)
        new, ch = _patch_validate_loadout(text)
        if ch:
            _compile_check(new, br)
            _backup_once(br, self.NOLOADOUTBR_BAK)
            _write_text_atomic(br, new, bom, nl)
            changed.append(br.name)
        return changed

    def _restore_noloadoutbr_backend(self):
        """反向移除补丁：优先按补丁片段移除；移除结果与备份一致才整文件还原。"""
        changed = []
        ml, br = self._noloadoutbr_files()
        specs = ((ml, lambda t: _unpatch_mechanics_key(t, self.NOLOADOUTBR_KEY, self.NOLOADOUTBR_VALUE),
                  self.NOLOADOUTBR_KEY),
                 (br, _unpatch_validate_loadout, _DYN_BR_MARK))
        for path, unpatch, marker in specs:
            if not path.is_file():
                continue
            text, bom, nl = _read_text_file(path)
            if marker not in text:
                continue
            new = unpatch(text)
            if new == text:
                continue
            bak = path.with_name(path.name + ".bak-" + self.NOLOADOUTBR_BAK)
            if bak.is_file():
                bak_text = _read_text_file(bak)[0]
                if new.strip() == bak_text.strip():      # 期间没人改过游戏文件 → 直接还原原始字节
                    _write_bytes_atomic(path, bak.read_bytes())
                    changed.append(path.name + "（还原 .bak）")
                    continue
            _compile_check(new, path)
            _write_text_atomic(path, new, bom, nl)
            changed.append(path.name + "（只移除补丁片段）")
        return changed

    def _write_noloadoutbr_mod(self):
        d = self._noloadoutbr_dir()
        d.mkdir(parents=True, exist_ok=True)
        mod = {
            "apiVersion": 1,
            "id": self.NO_LOADOUT_BR_ID,
            "name": "解除挂载权重限制",
            "version": "1.0.0",
            "description": ("允许任意武器/挂载无视动态权重步骤出战，不再提示"
                            "「所选挂载超过该载具在本场对局锁定的权重」。"
                            "由 WT 改模工具开关生成，关闭开关即删除本模组。"),
            "defaultEnabled": True,
            "mechanics": "rules.json",
        }
        _write_bytes_atomic(d / "mod.json",
                            (json.dumps(mod, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        _write_bytes_atomic(d / "rules.json",
                            (json.dumps({self.NOLOADOUTBR_KEY: 1}, ensure_ascii=False, indent=2)
                             + "\n").encode("utf-8"))
        return d

    def _remove_noloadoutbr_mod(self):
        d = self._noloadoutbr_dir()
        if d.is_dir() and d.name == self.NO_LOADOUT_BR_ID:
            shutil.rmtree(d, ignore_errors=True)
        return not d.exists()

    def _verify_noloadoutbr(self, mode):
        """用游戏自己的 backend 实测：包能编译 + validate_loadout 的放行/拦截行为。"""
        mode = "on" if str(mode) == "on" else "off"
        game_py = Path(W.GAME) / "runtime" / "python" / "python.exe"
        python = str(game_py) if game_py.is_file() else sys.executable
        script = r'''
import json, sys
from pathlib import Path
proj = Path(__GAME__)
sys.path.insert(0, str(proj / "backend"))
import mod_loader, dynamic_battle_ratings
catalog = json.loads((proj / "data/unit-catalog.json").read_text(encoding="utf-8-sig"))["units"]
doc, rows, files = mod_loader.compile_packages(proj, catalog)
row = next((r for r in rows if r["id"] == "noloadoutbr"), None)
out = {"compileError": (row or {}).get("error", "missing"), "mechanics": doc.get("mechanics", {})}
unit = preset = None
for name, rules in dynamic_battle_ratings.DATA.items():
    for pname, steps in (rules.get("presets") or {}).items():
        if steps and pname:
            unit, preset = name, pname
            break
    if unit:
        break
out["probe"] = [unit, preset]
if unit:
    frozen = {"mrankDeltaByUnit": {unit: 0}}
    loadout = {"weapon": preset, "custom": {}, "customSlots": []}
    try:
        dynamic_battle_ratings.validate_loadout(
            {"modRules": {"allowOverBattleRatingLoadout": 1}, "modeRules": frozen}, unit, loadout)
        out["allowPass"] = True
    except Exception as exc:
        out["allowPass"] = False
        out["allowError"] = str(exc)[:80]
    try:
        dynamic_battle_ratings.validate_loadout(
            {"modRules": {}, "modeRules": frozen}, unit, loadout)
        out["offPass"] = True
    except Exception as exc:
        out["offPass"] = False
        out["offError"] = str(exc)[:80]
print("WTVERIFY:" + json.dumps(out, ensure_ascii=False))
'''.replace("__GAME__", json.dumps(str(W.GAME)))
        try:
            proc = subprocess.run([python, "-X", "utf8", "-c", script], cwd=str(W.GAME),
                                  capture_output=True, text=True, encoding="utf-8",
                                  errors="replace", timeout=240,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except Exception as exc:
            return {"ok": False, "mode": mode, "detail": "校验进程启动失败：%r" % (exc,)}
        payload = None
        for line in (proc.stdout or "").splitlines():
            if line.startswith("WTVERIFY:"):
                try:
                    payload = json.loads(line[len("WTVERIFY:"):])
                except Exception:
                    payload = None
        if payload is None:
            return {"ok": False, "mode": mode,
                    "detail": "校验无有效输出：%s" % ((proc.stderr or proc.stdout or "")[-300:])}
        mech = payload.get("mechanics") or {}
        probe = payload.get("probe") or [None, None]
        if mode == "on":
            ok = (payload.get("compileError") == ""
                  and mech.get(self.NOLOADOUTBR_KEY) == 1
                  and (payload.get("allowPass") is True or not probe[0]))
        else:
            ok = (payload.get("compileError") == "missing"
                  and payload.get("allowPass") is False
                  and (payload.get("offPass") is False or not probe[0]))
        return {"ok": bool(ok), "mode": mode, "detail": payload}

    def noloadoutbr_set(self, on):
        """打开/关闭「解除挂载权重限制」：三处一起改、失败自动回滚、改完实测。"""
        if not isinstance(on, bool):
            raise ValueError("on 必须是 true/false")
        if on:
            try:
                changed = self._apply_noloadoutbr_backend()
                self._write_noloadoutbr_mod()
                self._set_mod_enabled(self.NO_LOADOUT_BR_ID, True)
            except Exception as exc:
                try:
                    self._restore_noloadoutbr_backend()
                    self._remove_noloadoutbr_mod()
                    self._set_mod_enabled(self.NO_LOADOUT_BR_ID, False)
                except Exception:
                    pass
                return self._state_payload(self.noloadoutbr_state(), False,
                                           error="开启失败，已自动回滚：%s" % str(exc)[:240])
            verify = self._verify_noloadoutbr("on")
            if not verify.get("ok"):
                try:
                    self._restore_noloadoutbr_backend()
                    self._remove_noloadoutbr_mod()
                    self._set_mod_enabled(self.NO_LOADOUT_BR_ID, False)
                except Exception:
                    pass
                return self._state_payload(self.noloadoutbr_state(), False,
                                           error="开启后实测未通过，已自动回滚", verify=verify)
            note("已开启「解除挂载权重限制」：backend 两处补丁 + Mod/%s + config 启用；需重启游戏生效"
                 % self.NO_LOADOUT_BR_ID)
            return self._state_payload(self.noloadoutbr_state(), True, on=True, changed=changed,
                                       verify=verify,
                                       note="已开启：挂载不再受动态权重限制。完全退出游戏再启动后生效。")
        try:
            changed = self._restore_noloadoutbr_backend()
            self._remove_noloadoutbr_mod()
            self._set_mod_enabled(self.NO_LOADOUT_BR_ID, False)
        except Exception as exc:
            return self._state_payload(self.noloadoutbr_state(), False,
                                       error="关闭/还原失败：%s" % str(exc)[:240])
        verify = self._verify_noloadoutbr("off")
        if verify.get("ok"):
            note("已关闭「解除挂载权重限制」：backend 补丁已还原、Mod/%s 已删除、config 已撤销"
                 % self.NO_LOADOUT_BR_ID)
        else:
            note("关闭「解除挂载权重限制」后实测异常：%s"
                 % json.dumps(verify.get("detail"), ensure_ascii=False)[:300])
        return self._state_payload(self.noloadoutbr_state(), True, on=False, changed=changed,
                                   verify=verify,
                                   note=("已关闭并还原：恢复原版「所选挂载超过该载具在本场对局锁定的权重」校验。"
                                         "完全退出游戏再启动后生效。"))

    def _noloadoutbr_selfcheck(self):
        """启动自检：游戏升级可能覆盖 backend 文件。

        若 Mod/noloadoutbr 还在、但 backend 补丁没了（典型：游戏更新把 mod_loader.py
        / dynamic_battle_ratings.py 换回原版），整包会报「未知或越界的机制参数」。
        这里自动把两处补丁补回（幂等），并重新确认 config 启用。
        """
        state = self.noloadoutbr_state()
        if state.get("modFiles") and not (state.get("backendModLoader")
                                          and state.get("backendDynamicBR")):
            changed = self._apply_noloadoutbr_backend()
            self._set_mod_enabled(self.NO_LOADOUT_BR_ID, True)
            note("检测到挂载权重模组存在但 backend 补丁缺失（可能被游戏更新覆盖），"
                 "已自动补回：%s" % (", ".join(changed) or "无需改动"))
            return {"repaired": True, "changed": changed}
        return {"repaired": False}

    def _rebuild_script(self):
        return Path(W.GAME) / "tools" / "rebuild_mod_resources.py"
