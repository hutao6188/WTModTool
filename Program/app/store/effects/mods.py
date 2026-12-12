# -*- coding: utf-8 -*-
"""app/store/effects/mods.py —— A1 机械拆分（方法体逐字符未改）。"""

from ...core import (
    CATALOG_FILE, COUNTRY_CN, EXP_CLASS_CN, N, Name, PROGRAM_DIR, Path, REAL_COUNTRIES, W,
    _cache_drop, _catalog_invalidate, _catalog_original, _common_prefix_len, _load_catalog,
    _write_bytes_atomic, copy, json, note, os, re, ship_classify, shutil, time,
    wpcost_weapon_key,
)

class ModsMixin:
    """A1 子 mixin（mods）：方法体逐字符未改。"""

    def _mod_weapon_set(self):
        """玩家自制武器的工具侧清单（只用于网页分类，不写进任何游戏文件）。"""
        if getattr(self, "_mod_weapons", None) is None:
            try:
                p = PROGRAM_DIR / "_custom_weapons.json"
                raw = json.loads(p.read_text(encoding="utf-8"))
                self._mod_weapons = {
                    (str(x.get("rel")) if isinstance(x, dict) else str(x)).lower()
                    for x in raw
                }
            except Exception:
                self._mod_weapons = set()
        return self._mod_weapons

    def _mod_weapon_recipes(self):
        if not hasattr(self, "_mod_recipes"):
            try:
                p = PROGRAM_DIR / "_custom_weapons.json"
                raw = json.loads(p.read_text(encoding="utf-8"))
                self._mod_recipes = {r["rel"]: r for r in raw if isinstance(r, dict) and r.get("rel")}
            except Exception:
                self._mod_recipes = {}
        return self._mod_recipes

    def _mod_weapon_mounts(self):
        """自制武器 → 游戏内已挂载的挂点数（按 char/wpcost 挂载账本统计）。

        为什么需要它：`custom_weapon` 只把武器文件写进 aces 容器，**不写 wpcost**；
        游戏的挂载/弹药列表由 wpcost 驱动，所以「只生成不挂载」= 游戏里看不到。
        只有走挂载页「＋弹药」/ 自制武器对话框选挂点（`hardpoint_add_ammo`）才会在
        wpcost 里登记（挂载时还会先复制成 `<id>_mount` / `<id>_user…` 再登记）。

        统计口径（两个都算，避免漏）：
          * 弹药账目：新格式 custom_presets/slot[i]/<预设>/{ammoKey: 数量}、
            旧格式整机预设 sum_weapons/{ammoKey: 数量}；ammoKey 按 `_mount/_user/N…`
            后缀归到母体；
          * 旧格式整机预设**行名**：本工具新建的挂载预设行名默认就是 `<母体id>_user`
            或 `<id>_mount`（且这些行通常没有 sum_weapons），按行名前缀归到母体，每个行算 1 个挂点。
        返回 {武器 rel(小写): 挂点数}；0 = 未挂载（游戏内不可见）。
        """
        if getattr(self, "_mod_mounts", None) is not None:
            return self._mod_mounts
        recipes = self._mod_weapon_recipes()
        bases = {}      # wpcost 基键(小写) → 自制武器 rel(小写)
        ids = {}        # 自制武器 id(stem, 小写) → rel(小写)
        for rel in list(recipes.keys()):
            rel_l = rel.lower()
            stem = rel_l.rsplit("/", 1)[-1]
            if stem.endswith(".blk"):
                stem = stem[:-4]
            ids[stem] = rel_l
            try:
                b = wpcost_weapon_key(rel)
            except Exception:
                b = ""
            if b:
                bases[b.lower()] = rel_l

        def tail_ok(tail):
            return tail.startswith("_") or tail.isdigit()

        def owner_key(key):
            """wpcost 弹药键 → 母体自制武器（派生键 = 基键 + _mount/_user/N…）。"""
            k = str(key).lower()
            if not k:
                return None
            if k in bases:
                return bases[k]
            best, best_len = None, -1
            for b, arel in bases.items():
                if not k.startswith(b) or len(b) <= best_len:
                    continue
                if tail_ok(k[len(b):]):
                    best, best_len = arel, len(b)
            return best

        def owner_name(name):
            """旧格式整机预设行名 → 母体自制武器（行名 = <母体id>_user / <id>_mount …）。"""
            n = str(name).lower()
            if not n:
                return None
            if n in ids:
                return ids[n]
            best, best_len = None, -1
            for sid, arel in ids.items():
                if not n.startswith(sid) or len(sid) <= best_len:
                    continue
                if tail_ok(n[len(sid):]):
                    best, best_len = arel, len(sid)
            return best

        counts = {rel: 0 for rel in bases.values()}
        by_rel = {}          # 弹药键对应的武器文件（含派生副本）→ 挂点数，供弹药库条目上标状态
        try:
            wc = self.char.load(W.WPC)
        except Exception:
            self._mod_mounts = counts
            self._mod_mounts_by_rel = by_rel
            return counts

        def note_key(ak):
            """ammoKey → 武器文件 rel，记到 by_rel（副本卡片也要能显示「已挂载 N 个挂点」）。"""
            try:
                d, _sep, f = str(ak).lower().partition("_")
            except Exception:
                return ""
            if not d or not f:
                return ""
            wrel = "gamedata/weapons/%s/%s.blk" % (d, f)
            return wrel

        for unit in wc.keys():
            u = W.first(wc, unit)
            ws2 = W.first(u, "weapons") if isinstance(u, dict) else None
            if not isinstance(ws2, dict):
                continue
            cp = W.first(ws2, "custom_presets")      # 新格式：挂点预设 → ammoKey: 数量
            if isinstance(cp, dict):
                for slot in W.all_of(cp, "slot"):
                    if not isinstance(slot, dict):
                        continue
                    for pname in slot.keys():
                        if str(pname) == "index":
                            continue
                        sub = W.first(slot, pname)
                        if not isinstance(sub, dict):
                            continue
                        for ak in sub.keys():
                            arel = owner_key(ak)
                            if not arel:
                                continue
                            _c = int(W.num_plain(W.gv(sub, ak)) or 1)
                            counts[arel] += _c
                            _wrel = note_key(ak)
                            if _wrel:
                                by_rel[_wrel] = by_rel.get(_wrel, 0) + _c
            rows = [k for k in ws2.keys()]
            for k in rows:                           # 旧格式整机预设行
                e = W.first(ws2, k)
                if not isinstance(e, dict) or bool(W.gv(e, "isWeaponForCustomSlot")):
                    continue
                sw = W.first(e, "sum_weapons")
                matched = False
                if isinstance(sw, dict):
                    for ak in sw.keys():
                        arel = owner_key(ak)
                        if not arel:
                            continue
                        matched = True
                        _c = int(W.num_plain(W.gv(sw, ak)) or 1)
                        counts[arel] += _c
                        _wrel = note_key(ak)
                        if _wrel:
                            by_rel[_wrel] = by_rel.get(_wrel, 0) + _c
                if matched:
                    continue
                # 没有 sum_weapons（bf-109z/B-29 这类）→ 按行名归到母体，一行 = 一个挂点
                arel_n = owner_name(k)
                if arel_n:
                    counts[arel_n] += 1
        self._mod_mounts = counts
        self._mod_mounts_by_rel = by_rel
        return counts

    def _mod_mount_count_for(self, rel):
        """某武器文件（含挂载副本 `<id>_mount/_user…`）在游戏里已挂载的挂点数。"""
        rel_l = str(rel or "").lower()
        try:
            self._mod_weapon_mounts()
        except Exception:
            return 0
        by_rel = getattr(self, "_mod_mounts_by_rel", None) or {}
        if rel_l in by_rel:
            return int(by_rel.get(rel_l) or 0)
        counts = getattr(self, "_mod_mounts", None) or {}
        stem = rel_l.rsplit("/", 1)[-1]
        if stem.endswith(".blk"):
            stem = stem[:-4]
        best, best_len = 0, -1
        for base_rel, cnt in counts.items():
            b = base_rel.rsplit("/", 1)[-1]
            if b.endswith(".blk"):
                b = b[:-4]
            if stem == b:
                return int(cnt or 0)
            if stem.startswith(b) and len(b) > best_len:
                tail = stem[len(b):]
                if tail.startswith("_") or tail.isdigit():
                    best, best_len = int(cnt or 0), len(b)
        return int(best or 0)
