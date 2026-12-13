# -*- coding: utf-8 -*-
"""app/store/effects/read.py —— A1 机械拆分（方法体逐字符未改）。"""

from ...core import (
    CATALOG_FILE, COUNTRY_CN, EXP_CLASS_CN, N, Name, PROGRAM_DIR, Path, REAL_COUNTRIES, W,
    _cache_drop, _catalog_invalidate, _catalog_original, _common_prefix_len, _load_catalog,
    _write_bytes_atomic, copy, json, note, os, re, ship_classify, shutil, time,
    wpcost_weapon_key,
)

class ReadMixin:
    """A1 子 mixin（read）：方法体逐字符未改。"""

    def slope_effect(self):
        """游戏 gamedata/damage_model/slope_effect.blk → JSON（只读）。

        {presets:{<preset>:[{x:<caliberToArmor>, points:[[表角, 厚度倍率M], …]}]}}
        表角是相对装甲表面的角度（0°=掠射、90°=垂直）；着角 = 90° − 表角。
        """
        if getattr(self, "_slope_eff", None) is not None:
            return self._slope_eff
        with self.lock:
            if getattr(self, "_slope_eff", None) is not None:
                return self._slope_eff
            rel = self.aces.resolve("gamedata/damage_model/slope_effect.blk")
            if not rel:
                self._slope_eff = {"ok": False, "presets": {}, "error": "归档里没有 slope_effect.blk"}
                return self._slope_eff
            tree = self.aces.load(rel)
            presets = {}
            for pname in tree.keys():
                sec = W.first(tree, str(pname))
                if not isinstance(sec, dict):
                    continue
                groups = []
                for gname in sec.keys():
                    g = W.first(sec, str(gname))
                    if not isinstance(g, dict):
                        continue
                    x = W.num_plain(W.gv(g, "caliberToArmor"))
                    pts = []
                    for k in g.keys():
                        if not str(k).startswith("slopeEffect"):
                            continue
                        pair = W.first(g, str(k))
                        try:
                            ang = float(pair[0])
                            m = float(pair[1])
                        except Exception:
                            continue
                        pts.append([ang, m])
                    if x is not None and pts:
                        groups.append({"x": float(x), "points": sorted(pts)})
                if groups:
                    presets[str(pname)] = sorted(groups, key=lambda z: z["x"])
            self._slope_eff = {"ok": True, "presets": presets}
            return self._slope_eff

    def _unit_effective_sensors(self, unit, ut):
        """按 effects 覆写解析「生效的 sensors/sensor/blk」；返回 (树副本, 重指向清单)。"""
        import copy as _copy
        changes = []
        tree = _copy.deepcopy(ut)
        sens = W.first(tree, "sensors")
        if not isinstance(sens, dict):
            return tree, changes
        for sn in W.all_of(sens, "sensor"):
            if not isinstance(sn, dict):
                continue
            b = str(W.gvt(sn, "blk") or "")
            if not b:
                continue
            eff = b
            for o in self.overrides_of(ut, unit, "sensors/sensor{blk=%s}/blk" % b):
                if o["enabled"] and isinstance(o["value"], str):
                    eff = o["value"]
            if eff and eff != b:
                W.set_str(sn, "blk", eff)
                changes.append({"from": b, "to": eff})
        # 改装件 effects 里的 sensors/sensor 也要并入生效列表（雷达与激光共存；
        # 只读 UI/校验用，不写回树）。按 blk 去重，保留顶层已有条目。
        try:
            have = {str(W.gvt(x, "blk") or "").lower()
                    for x in (W.all_of(sens, "sensor") or []) if isinstance(x, dict)}
            extra = []
            mods = W.first(tree, "modifications")
            for mk in (mods.keys() if isinstance(mods, dict) else []):
                m = W.first(mods, str(mk))
                me = W.first(m, "effects") if isinstance(m, dict) else None
                ms = W.first(me, "sensors") if isinstance(me, dict) else None
                for x in (W.all_of(ms, "sensor") or []):
                    if not isinstance(x, dict):
                        continue
                    b = str(W.gvt(x, "blk") or "").lower()
                    if b and b not in have:
                        have.add(b)
                        extra.append(_copy.deepcopy(x))
            if extra:
                sens[Name.of("sensor")] = list(W.all_of(sens, "sensor") or []) + extra
                changes.append({"mergedFromEffects": len(extra)})
        except Exception:
            pass
        return tree, changes

    def _effects_entries(self, tree):
        """把 modifications/*/effects 展平成覆写条目：[{mod, path, node, field, kind}]。

        路径例：commonWeapons/Weapon{blk=...}/shotFreq、sensors/sensor{blk=...}/blk、
                nightVision/gunnerThermal/resolution、rangefinderMounted。
        """
        out = []
        mods = W.first(tree, "modifications")
        if not isinstance(mods, dict):
            return out

        def walk(mod, node, prefix):
            if not isinstance(node, dict):
                return
            for k in node.keys():
                name = str(k)
                path = prefix + "/" + name if prefix else name
                cands = W.all_of(node, name)
                dicts = [c for c in cands if isinstance(c, dict)]
                if dicts:
                    # 一条或多条同名 section（Weapon×N / sensor×N / 普通子块）
                    sels = self._EFFECT_SECTION_SEL.get(name, ())
                    multi = len(dicts) > 1 or bool(sels)
                    for i, item in enumerate(dicts):
                        if not multi:
                            walk(mod, item, path)
                            continue
                        sel = []
                        for sk in sels:
                            sv = W.gvt(item, sk)
                            if sv:
                                sel.append("%s=%s" % (sk, sv))
                        sub = path + ("{%s}" % ",".join(sel) if sel else "[%d]" % i)
                        walk(mod, item, sub)
                else:
                    out.append({"mod": mod, "path": path, "node": node,
                                "field": name, "value": W.gv(node, name)})

        for mk in mods.keys():
            m = W.first(mods, str(mk))
            eff = W.first(m, "effects") if isinstance(m, dict) else None
            if isinstance(eff, dict):
                walk(str(mk), eff, "")
        return out

    def effective(self, tree, unit, path):
        """生效值：顶层值 → 依次套用已启用改装件 effects 覆写后的结果。"""
        segs = self._path_segments(path)
        val = None
        for parent, field in self._walk_targets(tree, segs):
            val = W.gv(parent, field)
            break
        for o in self.overrides_of(tree, unit, path):
            if o["enabled"]:
                val = o["value"]
        return val

    def overrides_of(self, tree, unit, path):
        """该路径上的 effects 覆写清单：[{mod, value, enabled}]。"""
        segs = self._path_segments(path)
        enabled = self._enabled_mods_of(unit) if unit else None
        out = []
        for e in self._effects_entries(tree):
            if not self._entry_matches(e["path"], segs):
                continue
            out.append({"mod": e["mod"], "value": W.num_plain(e["value"]),
                        "enabled": (enabled is None or e["mod"] in enabled)})
        return out

    def _weapon_effect_values(self, tree, unit, wpn):
        """读侧：炮的「生效值」（顶层值套已启用 effects 覆写后）。"""
        if not isinstance(wpn, dict):
            return {}
        blk = str(W.gvt(wpn, "blk") or "")
        out = {}
        for f in ("speedYaw", "speedPitch", "bullets", "shotFreq", "fireConeAngle",
                  "accuracyGnd", "accuracyAir", "errTargetting"):
            try:
                out[f] = self.effective(tree, unit, "commonWeapons/Weapon{blk=%s}/%s" % (blk, f))
            except Exception:
                out[f] = None
        return out

    def _weapon_effect_overrides(self, tree, unit, wpn):
        """读侧：炮的 effects 覆写来源（按字段）。"""
        if not isinstance(wpn, dict):
            return {}
        blk = str(W.gvt(wpn, "blk") or "")
        out = {}
        for f in ("speedYaw", "speedPitch", "bullets", "shotFreq", "fireConeAngle",
                  "accuracyGnd", "accuracyAir", "errTargetting"):
            try:
                ov = self.overrides_of(tree, unit, "commonWeapons/Weapon{blk=%s}/%s" % (blk, f))
            except Exception:
                ov = []
            if ov:
                out[f] = ov
        return out

    def _iter_bullet_overrides(self, tree):
        """遍历 unit blk 的 modifications/*/effects/commonWeapons/Weapon[*]，产出 (mod, Weapon 节点)。

        实测（虎王 H）：`modifications/tank_smoke_screen_system_mod/effects/commonWeapons/Weapon[gunner0]`
        里是一份完整 Weapon 拷贝（bullets=70）；改装件启用后游戏会应用它 → 覆盖顶层 bullets。
        """
        mods = W.first(tree, "modifications")
        if not isinstance(mods, dict):
            return
        for mk in mods.keys():
            m = W.first(mods, str(mk))
            eff = W.first(m, "effects") if isinstance(m, dict) else None
            cw = W.first(eff, "commonWeapons") if isinstance(eff, dict) else None
            if not isinstance(cw, dict):
                continue
            for w in W.all_of(cw, "Weapon"):
                if isinstance(w, dict) and W.gv(w, "bullets") is not None:
                    yield str(mk), w

    def _bullet_override_info(self, tree):
        """[{mod, trigger, blk, bullets}]：改装件 effects 里对携弹量的覆写清单。"""
        rows = []
        for mod, w in self._iter_bullet_overrides(tree):
            rows.append({"mod": mod, "trigger": str(W.gvt(w, "trigger") or ""),
                         "blk": str(W.gvt(w, "blk") or ""),
                         "bullets": W.gv(w, "bullets")})
        return rows

    def _annotate_mod_mount_states(self, view):
        """给弹药目录里的「自制武器」条目补 mounted/mountState。

        目录整份落盘缓存（cache/ammo_catalog.json），旧缓存里没有这两个字段；而且挂载状态
        会随 wpcost 变化，所以每次从这里返回前都按当前挂载账本重新标注一遍（幂等）。
        """
        try:
            self._mod_weapon_mounts()
            known = self._mod_weapon_set()
        except Exception:
            return view

        def fix(it):
            if not isinstance(it, dict) or it.get("category") != "mod":
                return
            rel = str(it.get("blk") or "").lower()
            try:
                n = int(self._mod_mount_count_for(rel) or 0)
            except Exception:
                n = 0
            # 只标真正的自制武器 / 它们的挂载副本；原厂 *_user_cannon 之类不标
            if rel in known or n > 0:
                it["mounted"] = n
                it["mountState"] = (f"已挂载 {n} 个挂点" if n > 0
                                    else "未挂载（游戏内不可见）")

        def walk(g):
            if not isinstance(g, dict):
                return
            for c in (g.get("countries") or []):
                for it in (c.get("items") or []):
                    fix(it)
            for s in (g.get("subs") or []):
                walk(s)

        for g in (view.get("groups") or []):
            walk(g)
        return view

    def _tool_mods_of_unit(self, unit):
        """该车所有"改装件 id"：unit blk 的 modifications 键 ∪ char wpcost 的 modifications 键。"""
        out = set()
        try:
            rel, t = self._unit_tree(unit)
            m = W.first(t, "modifications")
            if isinstance(m, dict):
                out.update(str(k) for k in m.keys())
        except Exception:
            pass
        try:
            wc = self.char.load(W.WPC)
            wm = W.first(W.first(wc, self.wpcost_key(unit)), "modifications")
            if isinstance(wm, dict):
                out.update(str(k) for k in wm.keys())
        except Exception:
            pass
        return sorted(out)

    def _mod_tree_fold(self):
        """读 Mod/*/vehicles.json，返回 {锚点(lower): [{id, rank}]} —— 把 Mod 载具按
        techTreeFolderWith / techTreeBeside / previousUnit 折进锚点车的折叠组。

        只读、只返回清单；真正挂 children 由 _build_techtree() 在内存 raw 上做（不写 char）。
        """
        fold = {}
        mods_dir = W.GAME / "Mod"
        if not mods_dir.is_dir():
            return fold
        for mdir in mods_dir.iterdir():
            vj = mdir / "vehicles.json"
            if not vj.is_file():
                continue
            try:
                data = json.loads(vj.read_text(encoding="utf-8-sig"))
            except Exception:
                continue
            if not isinstance(data, list):
                continue
            for it in data:
                if not isinstance(it, dict):
                    continue
                vid = it.get("id")
                anchor = (it.get("techTreeFolderWith") or it.get("techTreeBeside")
                          or it.get("previousUnit"))
                if not vid or not anchor:
                    continue
                try:
                    rank = int(it.get("rank") or 1)
                except (TypeError, ValueError):
                    rank = 1
                fold.setdefault(str(anchor).lower(), []).append(
                    {"id": str(vid), "rank": rank})
        return fold
