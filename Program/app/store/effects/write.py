# -*- coding: utf-8 -*-
"""app/store/effects/write.py —— A1 机械拆分（方法体逐字符未改）。"""

from ... import schema as _schema  # task-16：字段契约校验
from ...core import (
    CATALOG_FILE, COUNTRY_CN, EXP_CLASS_CN, N, Name, PROGRAM_DIR, Path, REAL_COUNTRIES, W,
    _cache_drop, _catalog_invalidate, _catalog_original, _common_prefix_len, _load_catalog,
    _write_bytes_atomic, copy, json, note, os, re, ship_classify, shutil, time,
    wpcost_weapon_key,
)

class WriteMixin:
    """A1 子 mixin（write）：方法体逐字符未改。"""

    def write_with_effects(self, tree, path, value, drop=False, only_mods=None, must=True):
        """写载具 blk 顶层字段，并同步/删除 effects 里同路径的覆写。

        path 支持选择器：commonWeapons/Weapon{blk=...}/shotFreq、sensors/sensor{blk=...}/blk。
        返回写入明细列表。
        """
        segs = self._path_segments(path)
        out = []
        top_hits = self._walk_targets(tree, segs)
        if not top_hits and must:
            raise KeyError("写 %s 失败：载具 blk 里找不到该字段（字段名/选择器不匹配，"
                           "拒绝静默只写炮文件）" % path)
        for parent, field in top_hits:
            if drop:
                parent.pop(Name.of(field), None)
                out.append("top/%s=删除" % path)
            else:
                _fld = _schema.field_for_path(path)
                if _fld is not None:
                    _v, _err, _cl = _schema.check_field(_fld.id, value)
                    if _err:
                        raise ValueError(_err)
                    value = _v
                    if _cl:
                        self._schema_clamped_extra = list(getattr(self, "_schema_clamped_extra", ()) or []) + [_cl]
                self._set_field(parent, field, value)
                out.append("top/%s=%r" % (path, value))
        for e in self._effects_entries(tree):
            if only_mods is not None and e["mod"] not in only_mods:
                continue
            if not self._entry_matches(e["path"], segs):
                continue
            if drop:
                if e["field"] in [str(k) for k in e["node"].keys()]:
                    e["node"].pop(Name.of(e["field"]), None)
                    out.append("effects/%s/%s=删除" % (e["mod"], e["path"]))
            else:
                self._set_field(e["node"], e["field"], value)
                out.append("effects/%s/%s=%r" % (e["mod"], e["path"], value))
        return out

    def _set_mod_enabled(self, mod_id, on):
        """改 Mod/config.json 的 enabled（保留其它模组与格式无关字段）。"""
        path = self._mod_config_path()
        bak = path.with_name(path.name + ".bak-" + self.NOLOADOUTBR_BAK)
        if path.is_file() and not bak.exists():
            shutil.copy2(path, bak)          # 首次开关前留一份原样备份，关回时能原样还原格式
        data = {}
        if path.is_file():
            try:
                data = json.loads(path.read_text(encoding="utf-8-sig"))
            except Exception:
                data = {}
        if not isinstance(data, dict):
            data = {}
        enabled = data.get("enabled")
        if not isinstance(enabled, dict):
            enabled = {}
        data["enabled"] = enabled
        data.setdefault("apiVersion", 1)
        if on:
            enabled[mod_id] = True
        else:
            enabled.pop(mod_id, None)
        if not on and bak.is_file():         # 关回后与原始内容等价 → 直接还原原始字节（保住原格式）
            try:
                if json.loads(bak.read_text(encoding="utf-8-sig")) == data:
                    _write_bytes_atomic(path, bak.read_bytes())
                    return data
            except Exception:
                pass
        _write_bytes_atomic(path, (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        return data

    def _mod_enabled_now(self, mod_id):
        try:
            data = json.loads(self._mod_config_path().read_text(encoding="utf-8-sig"))
            return bool(((data.get("enabled") or {}) if isinstance(data, dict) else {}).get(mod_id))
        except Exception:
            return False

    def _enabled_mods_of(self, unit):
        """存档 profile 里该车已启用（enabled）的改装件集合；读不到返回 None。"""
        def _from_profile(prof):
            if not isinstance(prof, dict):
                return None
            mods = prof.get("modifications") or {}
            ent = None
            for k in mods.keys():
                if str(k).lower() == str(unit).lower():
                    ent = mods[k]
                    break
            if not isinstance(ent, dict):
                return set()
            return {str(x) for x in (ent.get("enabled") or [])}

        save = None
        try:
            save = self._game_save_dir()
        except Exception:
            save = None
        # ① 优先 sqlite 权威数据（带 mtime/size 缓存）
        try:
            if save is not None:
                db = save / "profile.sqlite3"
                if db.is_file():
                    st = db.stat()
                    ck = getattr(self, "_enabled_mods_cache", None)
                    if ck and ck.get("path") == str(db) and ck.get("mtime") == st.st_mtime \
                            and ck.get("size") == st.st_size:
                        prof = ck["prof"]
                    else:
                        import sqlite3
                        conn = sqlite3.connect(str(db))
                        try:
                            row = conn.execute("SELECT value FROM profile WHERE id=1").fetchone()
                        finally:
                            conn.close()
                        prof = json.loads(row[0]) if row else {}
                        self._enabled_mods_cache = {"path": str(db), "mtime": st.st_mtime,
                                                    "size": st.st_size, "prof": prof}
                    got = _from_profile(prof)
                    if got is not None:
                        return got
        except Exception:
            pass
        # ② 回退 profile.json 快照（sqlite 被游戏占用/权限不可读时）
        try:
            if save is not None:
                jp = save / "profile.json"
                if jp.is_file():
                    doc = json.loads(jp.read_bytes().decode("utf-8-sig"))
                    return _from_profile(doc.get("profile") or doc)
        except Exception:
            pass
        return None

    @staticmethod
    def _mod_num(node, key, dft=0):
        v = W.num_plain(W.gv(node, key)) if isinstance(node, dict) else None
        return v if isinstance(v, (int, float)) else dft
