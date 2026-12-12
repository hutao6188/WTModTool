# -*- coding: utf-8 -*-
"""app/store/install/backend.py —— A1 机械拆分（方法体逐字符未改）。"""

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

class BackendMixin:
    """A1 子 mixin（backend）：方法体逐字符未改。"""

    def _backend_sync_payload(self, wpcost_tree=None, units=None):
        """算出后端两个 JSON 的新内容（不落盘）。

        units: 只同步这些载具（装机时传本次改动的载具 id 集合）；None = 全量（自检/修复用）。
        返回 {ok, skipped, ent, cat, entChanged, catChanged, shaChanged, note}

        注意：respawn-support-catalog.json 是从 datamine 快照生成的，和当前 char 可能本来就
        有一批陈旧差异（实测 1148 台）。装机时按「本次改到的载具」定向同步，避免把无关的
        陈旧单位一起改写。
        """
        ent_path = W.GAME / "data/weapon-entitlements.json"
        cat_path = W.GAME / "data/respawn-support-catalog.json"
        if not ent_path.is_file() or not cat_path.is_file():
            return {"ok": False, "skipped": True,
                    "note": "该离线端没有 data/weapon-entitlements.json / respawn-support-catalog.json，无需同步"}
        try:
            ent = json.loads(ent_path.read_text(encoding="utf-8"))
            cat = json.loads(cat_path.read_text(encoding="utf-8"))
        except Exception as e:
            return {"ok": False, "error": "读取后端 JSON 失败：%s" % e}
        try:
            tree = wpcost_tree if wpcost_tree is not None else self.char.load(W.WPC)
        except Exception as e:
            return {"ok": False, "error": "读取 wpcost 失败：%s" % e}
        ent_units = ent.setdefault("units", {})
        cat_units = cat.setdefault("units", {})
        ent_changed = cat_changed = 0
        pool = list(tree.keys()) if units is None else [Name.of(str(u)) for u in units]
        for unit in pool:
            uid = str(unit)
            ut = W.first(tree, uid)
            if not isinstance(ut, dict):
                continue
            rules = self._entitlement_rules(ut)
            if rules is not None and uid in ent_units:
                cur = ent_units[uid] if isinstance(ent_units[uid], dict) else {}
                if (cur.get("moveType") != rules["moveType"] or cur.get("presets") != rules["presets"]
                        or cur.get("slots") != rules["slots"]):
                    cur.update(rules)          # 保留 requiredModDefinitions 等派生字段
                    ent_units[uid] = cur
                    ent_changed += 1
            if uid in cat_units:
                u = cat_units[uid] if isinstance(cat_units[uid], dict) else {}
                wb = W.first(ut, "weapons")
                changed = False
                if isinstance(wb, dict):
                    new_weapons = _blk_plain(wb)
                    if u.get("weapons") != new_weapons:
                        u["weapons"] = new_weapons
                        changed = True
                mods = W.first(ut, "modifications")
                cost_mods = {}
                if isinstance(mods, dict):
                    for k in mods.keys():
                        e = W.first(mods, k)
                        if isinstance(e, dict) and W.gv(e, "spawnCostMul") is not None:
                            cost_mods[str(k)] = {"spawnCostMul": W.num_plain(W.gv(e, "spawnCostMul"))}
                if cost_mods and u.get("modifications") != cost_mods:
                    u["modifications"] = cost_mods
                    changed = True
                dbp = W.first(ut, "defaultBeltParam")
                if isinstance(dbp, dict):
                    ndbp = _blk_plain(dbp)
                    if u.get("defaultBeltParam") != ndbp:
                        u["defaultBeltParam"] = ndbp
                        changed = True
                if changed:
                    cat_units[uid] = u
                    cat_changed += 1
        # entitlements 记录 char.vromfs.bin 的 sha256；装机后要更新
        sha_changed = False
        try:
            import hashlib as _hl
            _h = _hl.sha256()
            with open(W.CHAR, "rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    _h.update(chunk)
            _sha = _h.hexdigest()
            if ent.get("economySHA256") != _sha:
                ent["economySHA256"] = _sha
                sha_changed = True
        except Exception:
            pass
        return {"ok": True, "skipped": False, "ent": ent, "cat": cat,
                "entChanged": ent_changed, "catChanged": cat_changed, "shaChanged": sha_changed,
                "note": "已同步后端挂载校验数据（weapon-entitlements / respawn-support-catalog）；"
                        "后端有进程内缓存，需完全退出离线端再重开才生效"}

    def backend_catalogs_state(self):
        """后端挂载校验数据诊断（只读）：找「有自制武器但清单里没有」的单位。"""
        ent_p = W.GAME / "data/weapon-entitlements.json"
        cat_p = W.GAME / "data/respawn-support-catalog.json"
        out = {"ok": True, "entPath": str(ent_p), "catPath": str(cat_p),
               "exists": bool(ent_p.is_file() and cat_p.is_file()),
               "units": [], "missing": 0, "pendingEdits": bool(self.char.edited)}
        if not out["exists"]:
            out["note"] = "该离线端没有这两份后端清单，无需同步"
            return out
        try:
            ent = json.loads(ent_p.read_text(encoding="utf-8"))
            cat = json.loads(cat_p.read_text(encoding="utf-8"))
        except Exception as e:
            out["ok"] = False
            out["error"] = "读取后端清单失败：%s" % e
            return out
        ent_u = ent.get("units") or {}
        cat_u = cat.get("units") or {}
        custom_units = self._units_with_custom_weapons()
        keys_by_unit = self._custom_weapon_keys_by_unit()
        for uid in sorted(custom_units):
            ukey = [k for k in ent_u.keys() if k.lower() == str(uid).lower()]
            e_presets = set((ent_u[ukey[0]].get("presets") or {}).keys()) if ukey else set()
            ckey = [k for k in cat_u.keys() if k.lower() == str(uid).lower()]
            c_weapons = set((cat_u[ckey[0]].get("weapons") or {}).keys()) if ckey else set()
            want = keys_by_unit.get(uid) or []
            miss = [k for k in want if k not in c_weapons]
            row = {"unit": uid, "customWeapons": len(want),
                   "inEntitlements": bool(ukey), "inCatalog": bool(ckey),
                   "missingInCatalog": len(miss), "missingSample": miss[:5]}
            if miss or not ckey:
                out["missing"] += 1
            out["units"].append(row)
        out["note"] = ("有 %d 台车带自制武器（共 %d 件）；其中 %d 台的后端 respawn 清单缺条目 → "
                       "陆战（地面战）可能选不到/出生被判「无效挂载预设」。"
                       "点「修复后端挂载清单」或重新装机一次即可补上"
                       % (len(out["units"]), sum(len(v) for v in keys_by_unit.values()), out["missing"]))
        return out
        return out

    def backend_catalogs_repair(self):
        """修复：把「所有带自制武器的单位」重新同步进两份后端清单（需先装机落盘）。"""
        if self.char.edited:
            return {"ok": False, "error": "还有未安装的改动：请先点「保存并安装到游戏」，再修复后端清单"}
        units = self._units_with_custom_weapons()
        if not units:
            return {"ok": True, "entitlementUnits": 0, "catalogUnits": 0,
                    "note": "没有找到自制武器条目（无需修复）"}
        return self._sync_backend_catalogs(units=units)

    def _sync_backend_catalogs(self, wpcost_tree=None, write=True, paths=None, units=None):
        """装机后同步后端两个挂载校验 JSON。paths 仅供测试；units=本次改动的载具集合。"""
        p = self._backend_sync_payload(wpcost_tree, units=units)
        if not p.get("ok"):
            return {"ok": False, "skipped": bool(p.get("skipped")),
                    "error": p.get("error"), "note": p.get("note")}
        ent_changed, cat_changed, sha_changed = p["entChanged"], p["catChanged"], p["shaChanged"]
        if not (ent_changed or cat_changed or sha_changed):
            return {"ok": True, "skipped": False, "entitlementUnits": 0, "catalogUnits": 0,
                    "note": "后端挂载校验数据已是最新（无需改动）"}
        if write:
            ent_path, cat_path = (paths or (W.GAME / "data/weapon-entitlements.json",
                                            W.GAME / "data/respawn-support-catalog.json"))
            try:
                # 只写真正变了的文件：catalog 是排序紧凑编码，没必要为 sha 变化整体重写
                if ent_changed or sha_changed:
                    Path(ent_path).write_text(
                        json.dumps(p["ent"], ensure_ascii=False, separators=(",", ":")) + "\n",
                        encoding="utf-8")
                if cat_changed:
                    Path(cat_path).write_text(
                        json.dumps(p["cat"], ensure_ascii=False, sort_keys=True,
                                   separators=(",", ":")) + "\n",
                        encoding="utf-8", newline="\n")
            except Exception as e:
                return {"ok": False, "error": "写后端 JSON 失败：%s" % e,
                        "entitlementUnits": ent_changed, "catalogUnits": cat_changed}
        return {"ok": True, "skipped": False, "entitlementUnits": ent_changed,
                "catalogUnits": cat_changed, "shaChanged": sha_changed, "note": p["note"]}

    def _backend_file(self, name):
        return Path(W.GAME) / "backend" / name
