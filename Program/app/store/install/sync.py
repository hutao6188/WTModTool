# -*- coding: utf-8 -*-
"""app/store/install/sync.py —— A1 机械拆分（方法体逐字符未改）。"""

from ...core import (
    INTEG, MSG, Name, PORT, Path, ROOT, SYNC, W, _ACES_ACL_MARK, _DEVICE_WPCOST_KEY,
    _DYN_BR_MARK, _LEGACY_MOD_ALIASES, _acl_readable, _archive_fp, _backup_once, _cache_load,
    _compile_check, _log_ja, _log_lang, _normalize_elec_entry, _patch_mechanics_key,
    _patch_rebuild_aces_acl, _patch_validate_loadout, _read_text_file, _try_fix_acl,
    _unpatch_mechanics_key, _unpatch_rebuild_aces_acl, _unpatch_validate_loadout,
    _write_bytes_atomic, _write_text_atomic, check_game_running, copy, is_junk_unit, json, note, os, re,
    repair_acl_files, shutil, subprocess, sys, threading, time, traceback,
    _blk_plain,
    _ci_key,
    _ci_merge,
)

class SyncMixin:
    """A1 子 mixin（sync）：方法体逐字符未改。"""

    def modification_sync_state(self, unit=None):
        """诊断：这台车的改装件在"后端 catalog / 存档研究-拥有"里缺哪些（只读）。"""
        units = [unit] if unit else []
        if not units:
            return {"error": "需要 unit 参数"}
        u = self._canon_unit(units[0])
        try:
            cat = json.loads((self._tool_data_dir() / "modification-catalog.json").read_text(
                encoding="utf-8-sig"))
        except Exception as e:
            return {"error": "读 modification-catalog.json 失败：%r" % (e,)}
        node = (((cat.get("units") or {}).get(u) or {}).get("modules") or {})
        mods = self._tool_mods_of_unit(u)
        missing = [m for m in mods if m not in node]
        prof = {}
        prof_root = {}
        save_dir = self._game_save_dir()
        if save_dir is not None and (save_dir / "profile.sqlite3").is_file():
            try:
                import sqlite3
                conn = sqlite3.connect(str(save_dir / "profile.sqlite3"))
                try:
                    row = conn.execute("SELECT value FROM profile WHERE id=1").fetchone()
                    if row:
                        p = json.loads(row[0])
                        prof_root = p
                        prof = (p.get("modifications") or {}).get(u) or {}
                finally:
                    conn.close()
            except Exception as e:
                prof = {"error": repr(e)}
        # 大小写重复检测（登录失败/修复无效的根源）
        _dup_units = []
        try:
            _ut = cat.get("units") or {}
            _seen = {}
            for k in _ut.keys():
                _seen.setdefault(str(k).lower(), []).append(str(k))
            _dup_units = [v for v in _seen.values() if len(v) > 1]
        except Exception:
            _dup_units = []
        _dup_prof_units = []
        try:
            _mp = (prof_root.get("modifications") or {})
            _seen2 = {}
            for k in _mp.keys():
                _seen2.setdefault(str(k).lower(), []).append(str(k))
            _dup_prof_units = [v for v in _seen2.values() if len(v) > 1]
        except Exception:
            _dup_prof_units = []
        return {"unit": u, "mods": mods, "catalog": sorted(node.keys()),
                "duplicateCatalogKeys": _dup_units,
                "duplicateProfileKeys": _dup_prof_units,
                "missingInCatalog": missing,
                "profile": {"owned": prof.get("owned") or [], "enabled": prof.get("enabled") or [],
                            "research": prof.get("research") or {}},
                "saveDir": str(save_dir) if save_dir else None}

    # ---- 存档 profile 安全读写（fix266）----------------------------------------
    def _profile_paths(self):
        save_dir = self._game_save_dir()
        if save_dir is None:
            return None, None
        return save_dir / "profile.sqlite3", save_dir / "profile.json"

    def _profile_valid_units(self):
        """游戏运行时认识的 unit：data/unit-catalog.json（已装盘）+ Mod cross vehicles.json。"""
        valid = set()
        try:
            cat = json.loads((W.GAME / "data/unit-catalog.json").read_text(encoding="utf-8-sig"))
            valid.update(str(k).lower() for k in (cat.get("units") or {}).keys())
        except Exception:
            pass
        try:
            for e in self._cross_mod_load():
                if isinstance(e, dict) and e.get("id"):
                    valid.add(str(e["id"]).lower())
        except Exception:
            pass
        return valid

    def _profile_backup(self, db_path, json_path, tag="profile"):
        """在线备份 profile.sqlite3（sqlite backup）+ profile.json 到 backups_dsh/<ts>-<tag>/。"""
        try:
            import sqlite3
            stamp = time.strftime("%Y%m%d_%H%M%S")
            bdir = db_path.parent / "backups_dsh" / ("%s-%s" % (stamp, tag))
            bdir.mkdir(parents=True, exist_ok=True)
            src = sqlite3.connect(str(db_path))
            dst = sqlite3.connect(str(bdir / "profile.sqlite3"))
            try:
                src.backup(dst)
            finally:
                dst.close()
                src.close()
            if json_path is not None and json_path.is_file():
                tmp = bdir / "profile.json.tmp"
                shutil.copy2(str(json_path), str(tmp))
                os.replace(tmp, bdir / "profile.json")
            return str(bdir)
        except Exception:
            return ""

    def _profile_write_json_atomic(self, json_path, prof, revision):
        """profile.json 原子写（tmp + os.replace）；不再 write_text 直接覆盖 8MB 文件。"""
        try:
            snap = {"schemaVersion": prof.get("schemaVersion", 1), "revision": int(revision),
                    "profile": prof}
            tmp = json_path.with_name(json_path.name + ".tmp")
            tmp.write_text(json.dumps(snap, ensure_ascii=False, separators=(",", ":")),
                           encoding="utf-8")
            os.replace(tmp, json_path)
            return True
        except Exception:
            return False

    def _profile_apply(self, mutator, tag="profile", backup=True):
        """读 profile → mutator(prof) 改内存 → 单事务写 DB + 原子写 profile.json。
        游戏运行中不写（避免 WAL/文件锁冲突）；异常保证连接关闭。返回 dict。"""
        db_path, json_path = self._profile_paths()
        if db_path is None or not db_path.is_file():
            return {"ok": False, "note": "找不到 profile.sqlite3"}
        if check_game_running() is True:
            return {"ok": False, "gameRunning": True,
                    "note": "游戏正在运行：请先退出游戏再同步存档（避免 WAL/文件锁冲突）"}
        import sqlite3
        conn = None
        try:
            conn = sqlite3.connect(str(db_path), timeout=5)
            row = conn.execute("SELECT revision,value FROM profile WHERE id=1").fetchone()
            if not row:
                return {"ok": False, "note": "profile 表为空"}
            revision, value = row
            prof = json.loads(value)
            before = json.dumps(prof, ensure_ascii=False, sort_keys=True)
            info = mutator(prof) or {}
            changed = json.dumps(prof, ensure_ascii=False, sort_keys=True) != before
            if not changed:
                return dict(info, ok=True, changed=False, revision=revision,
                            backup="", profileWritten=False)
            bdir = self._profile_backup(db_path, json_path, tag) if backup else ""
            new_rev = int(revision or 0) + 1
            conn.execute("UPDATE profile SET revision=?,value=? WHERE id=1",
                         (new_rev, json.dumps(prof, ensure_ascii=False, separators=(",", ":"))))
            conn.commit()
            json_ok = (self._profile_write_json_atomic(json_path, prof, new_rev)
                       if json_path is not None else True)
            return dict(info, ok=True, changed=True, revision=new_rev, backup=bdir,
                        profileWritten=True, snapshotWritten=bool(json_ok))
        except Exception as e:
            return {"ok": False, "error": repr(e)}
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass

    def _profile_ensure_owned(self, ids):
        """把 cross/mod 副本 id 加进 ownedUnits(+unlockedUnits)，否则游戏报 not owned。"""
        ids = [str(x) for x in (ids or []) if x]
        if not ids:
            return {"ok": True, "added": []}
        valid = self._profile_valid_units()
        ids = [x for x in ids if x.lower() in valid]
        def _mut(prof):
            own = prof.setdefault("ownedUnits", [])
            unl = prof.setdefault("unlockedUnits", [])
            added = []
            for vid in ids:
                if vid not in own:
                    own.append(vid); added.append(vid)
                if vid not in unl:
                    unl.append(vid)
            return {"added": added}
        return self._profile_apply(_mut, tag="cross-owned", backup=False)

    def _profile_remove_ids(self, ids):
        """从 profile 彻底移除指定 id：ownedUnits/unlockedUnits/modifications/crew 引用。先备份。"""
        ids = {str(x) for x in (ids or []) if x}
        if not ids:
            return {"ok": True, "removed": []}
        low = {x.lower() for x in ids}
        def _is(uid):
            return isinstance(uid, str) and uid.lower() in low
        def _mut(prof):
            removed = []
            for field in ("ownedUnits", "unlockedUnits"):
                lst = prof.get(field)
                if isinstance(lst, list):
                    for x in [x for x in lst if _is(x)]:
                        lst.remove(x); removed.append(str(x))
            mods = prof.get("modifications")
            if isinstance(mods, dict):
                for k in [k for k in list(mods.keys()) if _is(k)]:
                    mods.pop(k, None); removed.append(str(k))
            def _clean(groups):
                if not isinstance(groups, dict):
                    return
                for gname, arr in groups.items():
                    if isinstance(arr, list):
                        for i, v in enumerate(arr):
                            if _is(v):
                                arr[i] = ""
            for cname, cval in (prof.get("countryCrews") or {}).items():
                _clean(cval)
            _clean(prof.get("crewGroups"))
            sel = prof.get("countrySelections")
            if isinstance(sel, dict):
                for cname, gv in sel.items():
                    if isinstance(gv, dict):
                        for gname, v in list(gv.items()):
                            if _is(v):
                                gv[gname] = ""
            ct = prof.get("crewTraining")
            if isinstance(ct, dict):
                for k, arr in ct.items():
                    if isinstance(arr, list) and any(_is(x) for x in arr):
                        ct[k] = [x for x in arr if not _is(x)]
            return {"removed": sorted(set(removed))}
        return self._profile_apply(_mut, tag="cross-remove", backup=True)

    def _profile_orphan_report(self):
        """只读体检：profile 里哪些 mod_ 开头的 id 已不在 vehicles.json/unit-catalog（孤儿）。"""
        db_path, json_path = self._profile_paths()
        if db_path is None or not db_path.is_file():
            return {"ok": False, "note": "找不到 profile.sqlite3"}
        valid = self._profile_valid_units()
        try:
            import sqlite3
            conn = sqlite3.connect(str(db_path), timeout=5)
            try:
                row = conn.execute("SELECT revision,value FROM profile WHERE id=1").fetchone()
            finally:
                conn.close()
            prof = json.loads(row[1]) if row else {}
        except Exception as e:
            return {"ok": False, "error": repr(e)}
        def _orph(uid):
            ul = str(uid).lower()
            return ul.startswith("mod_") and ul not in valid
        refs = {"ownedUnits": [], "unlockedUnits": [], "modifications": [], "crews": [], "crewTraining": []}
        for f in ("ownedUnits", "unlockedUnits"):
            refs[f] = sorted({str(x) for x in (prof.get(f) or []) if _orph(x)})
        refs["modifications"] = sorted({str(k) for k in (prof.get("modifications") or {}).keys() if _orph(k)})
        crew_refs = set()
        for src in (prof.get("countryCrews") or {}, prof.get("crewGroups") or {}):
            if isinstance(src, dict):
                for cname, cval in src.items():
                    if isinstance(cval, dict):
                        for gname, arr in cval.items():
                            if isinstance(arr, list):
                                crew_refs.update(str(x) for x in arr if _orph(x))
        sel = prof.get("countrySelections")
        if isinstance(sel, dict):
            for cname, gv in sel.items():
                if isinstance(gv, dict):
                    crew_refs.update(str(v) for v in gv.values() if _orph(v))
        refs["crews"] = sorted(crew_refs)
        ct = prof.get("crewTraining")
        if isinstance(ct, dict):
            refs["crewTraining"] = sorted({str(x) for arr in ct.values() if isinstance(arr, list) for x in arr if _orph(x)})
        orphans = sorted({x for v in refs.values() for x in v})
        return {"ok": True, "profilePath": str(db_path), "revision": row[0] if row else None,
                "gameRunning": check_game_running() is True,
                "validCount": len(valid), "orphans": orphans, "refs": refs}

    def _profile_clean_orphans(self):
        """清理孤儿 mod_/cross id（owned/unlocked/modifications/crew 引用），先备份。"""
        db_path, _ = self._profile_paths()
        if db_path is None or not db_path.is_file():
            return {"ok": False, "note": "找不到 profile.sqlite3"}
        valid = self._profile_valid_units()
        def _is(uid):
            ul = str(uid).lower()
            return ul.startswith("mod_") and ul not in valid
        removed = []
        def _mut(prof):
            for field in ("ownedUnits", "unlockedUnits"):
                lst = prof.get(field)
                if isinstance(lst, list):
                    for x in [x for x in lst if _is(x)]:
                        lst.remove(x); removed.append(str(x))
            mods = prof.get("modifications")
            if isinstance(mods, dict):
                for k in [k for k in list(mods.keys()) if _is(k)]:
                    mods.pop(k, None); removed.append(str(k))
            for src in (prof.get("countryCrews") or {}, prof.get("crewGroups") or {}):
                if isinstance(src, dict):
                    for cname, cval in src.items():
                        if isinstance(cval, dict):
                            for gname, arr in cval.items():
                                if isinstance(arr, list):
                                    for i, v in enumerate(arr):
                                        if _is(v):
                                            arr[i] = ""
            sel = prof.get("countrySelections")
            if isinstance(sel, dict):
                for cname, gv in sel.items():
                    if isinstance(gv, dict):
                        for gname, v in list(gv.items()):
                            if _is(v):
                                gv[gname] = ""
            ct = prof.get("crewTraining")
            if isinstance(ct, dict):
                for k, arr in ct.items():
                    if isinstance(arr, list) and any(_is(x) for x in arr):
                        ct[k] = [x for x in arr if not _is(x)]
            return {"removed": sorted(set(removed))}
        return self._profile_apply(_mut, tag="profile-clean", backup=True)

    def profile_orphan_report(self):
        """GET /api/profile-check：只读存档体检（孤儿 mod_/cross id）。"""
        return self._profile_orphan_report()

    def profile_clean_orphans(self):
        """POST /api/profile-clean：清理孤儿 mod_/cross id（先备份）。"""
        return self._profile_clean_orphans()

    def _sync_tool_modifications(self, units):
        """把工具加过的改装件同步进：① data/modification-catalog.json
        ② Save/<账号>/profile.sqlite3（owned/enabled/research，revision+1）③ profile.json 快照。
        返回 {unit: {"catalogAdded": [...], "profileAdded": [...]}, "revision": N}
        """
        g = W.GAME
        cat_path = self._tool_data_dir() / "modification-catalog.json"
        if not cat_path.is_file():
            return {"note": "没有 data/modification-catalog.json（非离线版？）"}
        try:
            cat = json.loads(cat_path.read_text(encoding="utf-8-sig"))
        except Exception as e:
            return {"error": "读 modification-catalog.json 失败：%r" % (e,)}
        # 全局定义（modClass/tier）与 wpcost 经济字段：用于生成 catalog 条目
        mk_blk = None
        try:
            mb = self.char.load("config/modifications.blk")
            mk_blk = W.first(mb, "modifications") or mb
        except Exception:
            mk_blk = {}
        wc = None
        try:
            wc = self.char.load(W.WPC)
        except Exception:
            wc = None

        save_dir = self._game_save_dir()
        db_path = (save_dir / "profile.sqlite3") if save_dir else None
        json_path = (save_dir / "profile.json") if save_dir else None
        # 游戏运行中不写 profile（WAL/锁冲突会让游戏报 Local profile request failed / transaction failed）
        _profile_skipped_running = False
        try:
            _profile_skipped_running = (check_game_running() is True)
        except Exception:
            _profile_skipped_running = False
        if _profile_skipped_running:
            db_path = None
            json_path = None
        # 只把「游戏运行时会认识的 unit」写进 profile（unit-catalog ∪ Mod cross vehicles.json）；
        # 否则游戏后端 DATA[unit]/catalog[unit] 会 KeyError → 通用 Local profile request failed。
        _valid_units = self._profile_valid_units()
        _profile_skipped_unknown = []
        conn = None
        prof = None
        revision = None
        if db_path is not None and db_path.is_file():
            try:
                import sqlite3
                conn = sqlite3.connect(str(db_path), timeout=5)
                row = conn.execute("SELECT revision,value FROM profile WHERE id=1").fetchone()
                if row:
                    revision, value = row
                    prof = json.loads(value)
                    try:
                        _crew_fixed = W.clamp_crew(prof)
                        if _crew_fixed:
                            prof_changed_by_clamp = True
                    except Exception:
                        prof_changed_by_clamp = False
            except Exception:
                if conn:
                    try:
                        conn.close()
                    except Exception:
                        pass
                conn = None
                prof = None

        added, prof_added = {}, {}
        _alias_all = {}
        _cat_changed = False
        try:
            for u in units:
                u = self._canon_unit(u)
                mods = self._tool_mods_of_unit(u)
                if not mods:
                    # 没有改装件的车（含跨过/新导入、工具读不到 unit blk 的载具）也保证
                    # catalog 有条目 + 必需字段，否则后端 DATA[unit] 缺失/字段不全。
                    _units_cat0 = cat.setdefault("units", {})
                    _k0 = _ci_key(_units_cat0, u) or u
                    if _ci_merge(_units_cat0, _k0):
                        _cat_changed = True
                    _n0 = _units_cat0.setdefault(_k0, {})
                    if self._ensure_catalog_unit(_n0):
                        _cat_changed = True
                        added.setdefault(u, [])  # 记为"已处理"，便于统计
                    continue
                # 母体专用 id → 真实 id（见 _LEGACY_MOD_ALIASES）；同时把 wpcost 里的旧条目迁掉
                _unit_mods = set()
                try:
                    _rel2, _t2 = self._unit_tree(u)
                    _um2 = W.first(_t2, "modifications")
                    if isinstance(_um2, dict):
                        _unit_mods = {str(k).lower() for k in _um2.keys()}
                except Exception:
                    _unit_mods = set()
                _migrated = []
                for _old in list(mods):
                    _new = _LEGACY_MOD_ALIASES.get(_old)
                    if _new and str(_old).lower() not in _unit_mods and str(_new).lower() in _unit_mods:
                        mods = [m for m in mods if m != _old]
                        if _new not in mods:
                            mods.append(_new)
                        _migrated.append((_old, _new))
                if _migrated:
                    _alias_all[u] = [{"from": a, "to": b} for a, b in _migrated]
                    try:
                        wc2 = self.char.load(W.WPC)
                        wm2 = W.first(W.first(wc2, self.wpcost_key(u)), "modifications")
                        if isinstance(wm2, dict):
                            for _old, _new in _migrated:
                                if W.first(wm2, _old) is not None and W.first(wm2, _new) is not None:
                                    del wm2[Name.of(_old)]
                            self.char.put(W.WPC, wc2)
                    except Exception:
                        pass
                    out_migrated = _migrated
                _units_cat = cat.setdefault("units", {})
                _ukeep = _ci_key(_units_cat, u) or u
                _dup_cat = _ci_merge(_units_cat, _ukeep)
                if _dup_cat:
                    _cat_changed = True
                    _alias_all.setdefault(u, [])
                    _alias_all[u].append({"mergedCatalogKeys": _dup_cat, "kept": _ukeep})
                _unode = _units_cat.setdefault(_ukeep, {})
                _fixed_fields = self._ensure_catalog_unit(_unode)
                if _fixed_fields:
                    _cat_changed = True
                node = _unode.setdefault("modules", {})
                _node_low = {str(k).lower() for k in node.keys()}
                wm = {}
                try:
                    wm = W.first(W.first(wc, self.wpcost_key(u)), "modifications") or {}
                except Exception:
                    wm = {}
                for mod in mods:
                    import re as _re2
                    _tool_made = _re2.search(r"_user\d*$", str(mod).lower()) is not None \
                        or _re2.search(r"_user\d*_", str(mod).lower()) is not None
                    # ★自带件（catalog 已有、且不是工具加的 *_user）完全跳过：
                    #   fix63/67 曾对每个 mod 都写 profile owned/enabled/research=1 →
                    #   自带研发弹被标成"已拥有"，游戏里不显示购买（且库存 0）→ 玩家报"全是 0、买不了"。
                    if str(mod).lower() in _node_low and not _tool_made:
                        continue
                    # ① catalog 缺就补（后端 available() 靠它判"能不能装"）
                    if str(mod).lower() not in _node_low:
                        d = W.first(mk_blk, mod) if isinstance(mk_blk, dict) else None
                        w = W.first(wm, mod) if isinstance(wm, dict) else None
                        cls = W.gvt(d, "modClass") if isinstance(d, dict) else ""
                        tier = int(self._mod_num(d, "tier", 1) or 1)
                        # 弹药（wpcost 里有 ammoCount/bulletsIconParam）在 catalog 里必须是 tier=0
                        # 且带 value/maxCount/ammoCount —— 后端 _supply_limit 只对 tier==0 生成补给，
                        # _supply_quote 还要求 price>0，否则游戏里就是「0 发、买不了」。
                        _is_ammo = isinstance(w, dict) and (
                            W.gv(w, "ammoCount") is not None
                            or W.gv(w, "bulletsIconParam") is not None)
                        entry = {"isHidden": False,
                                 "modClass": (cls or ("ammo" if _is_ammo else "protection")),
                                 "tier": (0 if _is_ammo else max(1, tier)),
                                 "repairCostCoef": float(self._mod_num(w, "repairCostCoef", 0.05) or 0.05),
                                 "reqExp": 0, "value": 0, "costGold": 0, "openCostGold": 0}
                        if _is_ammo:
                            for _f in ("ammoCount", "maxCount", "bulletsIconParam"):
                                _v = W.gv(w, _f)
                                if _v is not None:
                                    try:
                                        entry[_f] = int(W.num_plain(_v) or 0)
                                    except Exception:
                                        pass
                            _val = W.gv(w, "value")
                            try:
                                entry["value"] = int(W.num_plain(_val) or 0) if _val is not None else 10
                            except Exception:
                                entry["value"] = 10
                            if not entry["value"]:
                                entry["value"] = 10
                            entry.setdefault("ammoCount", 1)
                            entry.setdefault("maxCount", 60)
                            entry["validIfBought"] = True
                        node[mod] = entry
                        _node_low.add(str(mod).lower())
                        added.setdefault(u, []).append(mod)
                    # ② 存档：无论 catalog 是否已有，都确保"已研究/已拥有/已启用"；
                    #    但只在游戏 catalog 认识这个 unit 时才写（别写孤儿 id）
                    # 弹药类（tier0 且带 ammoCount）不写 owned：客户端 offline/modifications.nut
                    # purchased() 一旦在 owned 里看到该弹药就 return 1（=「已拥有」），导致
                    # 「数量 1/…、显示不足、点购买没反应」。弹药应靠 *_ammo_pack 解锁，
                    # 库存读 ammunition[name]。
                    if prof is not None and str(u).lower() in _valid_units and not _is_ammo:
                        _mods_root = prof.setdefault("modifications", {})
                        _pkeep = _ci_key(_mods_root, u) or u
                        _dup_prof = _ci_merge(_mods_root, _pkeep)
                        if _dup_prof:
                            _alias_all.setdefault(u, [])
                            _alias_all[u].append({"mergedProfileKeys": _dup_prof, "kept": _pkeep})
                        st = _mods_root.setdefault(_pkeep, {"owned": [], "enabled": [], "research": {},
                                                            "target": "", "excess": 0})
                        for k in ("owned", "enabled"):
                            lst = st.setdefault(k, [])
                            if mod not in lst:
                                lst.append(mod)
                        rs = st.setdefault("research", {})
                        rs[mod] = max(int(rs.get(mod, 0) or 0), 1)
                        prof_added.setdefault(u, []).append(mod)
                    elif prof is not None:
                        _profile_skipped_unknown.append(u)
        except BaseException:
            # 异常也必须关连接，否则 WAL 锁残留会让游戏读不了 profile
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
            raise
        finally:
            pass

        out = {"catalogAdded": added, "profileAdded": prof_added, "revision": revision}
        if _profile_skipped_running:
            out["gameRunning"] = True
            out["note"] = "游戏正在运行：已跳过 profile 写入（先退出游戏，再保存/同步即可写入存档）"
        if _profile_skipped_unknown:
            out["profileSkippedUnknown"] = sorted(set(_profile_skipped_unknown))
        try:
            out["aliasesMigrated"] = _alias_all
        except Exception:
            pass
        if any(added.values()) or _cat_changed:
            try:
                tmp = cat_path.with_suffix(".tmp")
                tmp.write_text(json.dumps(cat, ensure_ascii=False, indent=2), encoding="utf-8")
                tmp.replace(cat_path)
                out["catalogWritten"] = True
            except Exception as e:
                out["catalogError"] = repr(e)
        if conn is not None and prof is not None and any(prof_added.values()):
            try:
                new_rev = int(revision or 0) + 1
                conn.execute("UPDATE profile SET revision=?,value=? WHERE id=1",
                             (new_rev, json.dumps(prof, ensure_ascii=False, separators=(",", ":"))))
                conn.commit()
                out["revision"] = new_rev
                out["profileWritten"] = True
                if json_path is not None:
                    try:
                        # 原子写：先写 .tmp 再 os.replace，避免游戏/前端读到半截 8MB profile.json
                        out["snapshotWritten"] = self._profile_write_json_atomic(json_path, prof, new_rev)
                    except Exception as e:
                        out["snapshotError"] = repr(e)
            except Exception as e:
                out["profileError"] = repr(e)
        elif conn is None and save_dir is not None and not _profile_skipped_running:
            out["note"] = "存档目录里没有可读的 profile.sqlite3（只同步了 catalog）"
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
        return out

    def modification_repair_all(self, offset=0, limit=0):
        """一键全量修复：把 profile 里所有载具的"工具改装件账本"批量同步一次。

        覆盖历史遗留（fix63 之前加过改装件、但没同步过后端账本的车）。
        候选 = profile.sqlite3 的 ownedUnits ∪ modifications 的 key（含大小写变体，去重后
        交给 _sync_tool_modifications 统一做：别名迁移 + 大小写合并 + catalog 补字段 +
        owned/enabled/research 写入，**单个 sqlite 事务**）。
        支持 offset/limit 分批（几千台一次也行，但给了分批能力）。
        """
        save_dir = self._game_save_dir()
        db_path = (save_dir / "profile.sqlite3") if save_dir else None
        if db_path is None or not db_path.is_file():
            return {"ok": False, "error": "找不到 profile.sqlite3", "saveDir": str(save_dir)}
        units = set()
        try:
            import sqlite3
            conn = sqlite3.connect(str(db_path))
            try:
                row = conn.execute("SELECT value FROM profile WHERE id=1").fetchone()
            finally:
                conn.close()
            prof = json.loads(row[0]) if row else {}
            for u in (prof.get("ownedUnits") or []):
                units.add(str(u))
            for u in ((prof.get("modifications") or {}).keys()):
                units.add(str(u))
        except Exception as e:
            return {"ok": False, "error": "读存档失败：%r" % (e,)}
        ordered = sorted(units, key=lambda x: x.lower())
        total = len(ordered)
        off = max(0, int(offset or 0))
        lim = max(0, int(limit or 0))
        batch = ordered[off:] if not lim else ordered[off:off + lim]
        if not batch:
            return {"ok": True, "unitsScanned": 0, "unitsTotal": total, "unitsChanged": 0,
                    "offset": off, "nextOffset": None, "errors": []}
        try:
            res = self._sync_tool_modifications(batch)
        except Exception as e:
            return {"ok": False, "error": repr(e), "unitsScanned": 0, "unitsTotal": total}
        changed = set((res.get("catalogAdded") or {}).keys()) | set((res.get("profileAdded") or {}).keys())
        errors = []
        for k in ("catalogError", "profileError", "snapshotError", "error"):
            if res.get(k):
                errors.append("%s: %s" % (k, res[k]))
        next_off = None
        if lim and off + len(batch) < total:
            next_off = off + len(batch)
        return {"ok": True,
                "unitsScanned": len(batch), "unitsTotal": total,
                "unitsChanged": len(changed),
                "changedUnits": sorted(changed)[:200],
                "catalogAdded": sum(len(v) for v in (res.get("catalogAdded") or {}).values()),
                "profileAdded": sum(len(v) for v in (res.get("profileAdded") or {}).values()),
                "aliasesMigrated": res.get("aliasesMigrated") or {},
                "revision": res.get("revision"),
                "offset": off, "nextOffset": next_off,
                "errors": errors}

    def _cross_mod_sync_char(self, entries):
        """把母体的 wpcost/unittags 克隆进 char（别名宿主的前提），走正式安装落盘。"""
        pairs = []
        for ent in entries or []:
            if not isinstance(ent, dict):
                continue
            base = str(ent.get("base") or "")
            if not base.endswith("_modbase"):
                continue
            m = re.match(r"^(.+?)_([a-z]+)_modbase$", base)
            mother = m.group(1) if m else base[: -len("_modbase")]
            pairs.append((str(ent.get("id")), mother))
        if not pairs:
            return {"ok": True, "count": 0}
        try:
            wc = self.char.load(W.WPC)
            ut = self.char.load("config/unittags.blk")
            written = 0
            for mod_id, mother in pairs:
                src = W.first(wc, mother)
                if src is None:
                    continue
                wc[W.Name.of(mod_id)] = [copy.deepcopy(src)]
                usrc = W.first(ut, mother)
                if usrc is not None:
                    ublk = copy.deepcopy(usrc)
                    for f in ("country", "operatorCountry"):
                        if W.first(ublk, f) is not None:
                            W.set_str(ublk, f, "country_usa")
                    ut[W.Name.of(mod_id)] = [ublk]
                written += 1
            if not written:
                return {"ok": True, "count": 0}
            self.char.put(W.WPC, wc)
            self.char.put("config/unittags.blk", ut)
            # lang：给「母体预设名」补 weapons/<preset> 行（复制武器真实语言行），
            # 否则挂载下拉会显示 f_15ia_r73_default 这种内部 id。
            lang_added = 0
            for mod_id, mother in pairs:
                try:
                    blk_rel = W.unit_rel(mod_id, "air") or ("gamedata/flightmodels/%s.blk" % mod_id)
                    if not blk_rel:
                        continue
                    t = self.aces.load(blk_rel)
                    presets = W.all_of(W.first(t, "weapon_presets"), "preset") or []
                    for pr in presets:
                        pname = str(W.gvt(pr, "name") or "")
                        pblk = str(W.gvt(pr, "blk") or "")
                        if not pname or not pblk:
                            continue
                        try:
                            pt = self.aces.load(pblk)
                        except Exception:
                            continue
                        weapons = W.all_of(pt, "Weapon") if isinstance(pt, dict) else []
                        src_id = ""
                        # 新格式：preset 只有 slot/preset 名，真正的武器 blk 在单位 blk 的
                        # WeaponSlots/WeaponSlot[index]/WeaponPreset[name]/Weapon/blk。
                        slots = W.all_of(W.first(t, "WeaponSlots"), "WeaponSlot") or []
                        slot_map = {}
                        for s in slots:
                            try:
                                slot_map[self._cross_int(W.first(s, "index"))] = s
                            except Exception:
                                pass
                        for wp in weapons or []:
                            b = str(W.gvt(wp, "blk") or "")
                            if b and "dummy" not in b.lower():
                                src_id = b.rsplit("/", 1)[-1].rsplit(".", 1)[0]
                                break
                            try:
                                slot = slot_map.get(self._cross_int(W.first(wp, "slot")))
                            except Exception:
                                slot = None
                            want = str(W.gvt(wp, "preset") or "")
                            if slot is None or not want:
                                continue
                            for sp in W.all_of(slot, "WeaponPreset") or []:
                                if str(W.gvt(sp, "name")) != want:
                                    continue
                                for ww in W.all_of(sp, "Weapon") or []:
                                    b2 = str(W.gvt(ww, "blk") or "")
                                    if b2 and "dummy" not in b2.lower():
                                        src_id = b2.rsplit("/", 1)[-1].rsplit(".", 1)[0]
                                        break
                                break
                            if src_id:
                                break
                        if not src_id:
                            # 兜底：wpcost 里母体预设条目自带 sum_weapons（武器名→数量），
                            # 直接拿第一个武器名去复制语言行，覆盖所有预设。
                            try:
                                mnode = W.first(wc, mother)
                                wentry = W.first(W.first(mnode, "weapons"), pname) \
                                    if isinstance(mnode, dict) else None
                                sw = W.first(wentry, "sum_weapons") if isinstance(wentry, dict) else None
                                if isinstance(sw, dict):
                                    for k in sw.keys():
                                        src_id = str(k)
                                        break
                            except Exception:
                                src_id = ""
                        if not src_id:
                            continue
                        try:
                            r = W.lang_add_key(self.lang, src_id, pname, prefer="weaponry")
                            lang_added += len(r.get("keys") or [])
                        except Exception:
                            continue
                except Exception:
                    continue
            rep = self.install("crossair-alias")
            return {"ok": bool(rep.get("ok")), "count": written,
                    "langKeys": lang_added, "error": rep.get("error")}
        except Exception as exc:
            return {"ok": False, "count": 0, "error": repr(exc)}
