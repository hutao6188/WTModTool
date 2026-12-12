# -*- coding: utf-8 -*-
"""app/store/catalog/techtree.py —— R3b 机械拆分（方法体逐字符未改）。"""

from ...core import (
    AMMO_USER_RE, BC, BOMB_FLAG_CN, BOMB_FLAG_ORDER, CACHE_VER, COUNTRY_ORDER, ITEM_VER,
    LO_LIMITS, MEMBER_VER, N, Name, ROOT, SHOP_GROUP_ORDER, SYNC, TOOL_DIR, W, _archive_fp,
    _archive_readable, _bomb_category, _bomb_class, _cache_load, _cache_load_any, _cache_save,
    _disambiguate_unit_names, _gun_shell_records, _is_edited, _is_new_unit, _load_catalog,
    _parse_guns_parallel, _stat_sig, _unittag_country, _variants_sig, ammo_country,
    check_game_running, country_of, hashlib, is_junk_unit, is_placeholder_unit, json, note, os,
    re, ship_classify, time,
)


class TechtreeMixin:
    """R3b 子 mixin（方法为空壳，行为由 Store 的 MRO 决定）。"""

    def shop_tree(self):
        """读 char.vromfs.bin/config/shop.blk（游戏科技树真身，见 docs/tech-tree-spec.md）。
        返回 {country: {type: [ [node,...], ... ]}}：外层 = range 块（研发线），内层 = 节点。
        node = {id, rank, reqAir, hasReqAir, futureReqAir, premium, children:[{id,rank}]}"""
        if self._shop_tree is not None:
            return self._shop_tree
        res = {}
        try:
            self.char.open()
            t = self.char.load("config/shop.blk")
        except Exception:
            self._shop_tree = res
            return res
        SKIP = {"rank", "reqAir", "image", "fakeReqUnitType", "fakeReqUnitImage",
                "fakeReqUnitRank", "fakeReqUnitPosXY", "reqUnlock", "futureReqAir",
                "rankPosXY", "slaveUnit", "gift", "showOnlyWhenBought",
                "showOnlyWhenAvailableForPurchase", "marketplaceItemdefId",
                "hideFeature", "event", "isClanVehicle", "reqFeature",
                "futureReqAirDesc", "customImage"}
        def keys(n):
            return [str(k) for k in n.keys()]
        def rank_of(n):
            if not isinstance(n, dict):
                return None
            for k in keys(n):
                if k == "rank":
                    s = str(W.gvt(n, k))
                    try:
                        return int(s.replace("Int(", "").replace(")", ""))
                    except Exception:
                        return None
            return None
        def str_of(n, name):
            if not isinstance(n, dict):
                return None
            for k in keys(n):
                if k == name:
                    return str(W.gvt(n, k))
            return None
        def node(nm, n):
            d = {"id": nm, "rank": rank_of(n), "children": [],
                 "reqAir": None, "hasReqAir": False, "futureReqAir": None}
            if isinstance(n, dict):
                for k in keys(n):
                    v = W.first(n, k)
                    if k == "reqAir":
                        d["reqAir"] = str(W.gvt(n, k))
                        d["hasReqAir"] = True
                    elif k == "futureReqAir":
                        d["futureReqAir"] = str(W.gvt(n, k))
                    elif k in SKIP:
                        continue
                    elif isinstance(v, dict):
                        d["children"].append({"id": k, "rank": rank_of(v)})
            # 组：rank 取第一个有 rank 的子载具
            if d["rank"] is None:
                for ch in d["children"]:
                    if ch.get("rank"):
                        d["rank"] = ch["rank"]
                        break
            return d
        for ck in keys(t):
            c = W.first(t, ck)
            if not isinstance(c, dict):
                continue
            d = res.setdefault(ck, {})
            for tk in keys(c):
                ty = W.first(c, tk)
                if not isinstance(ty, dict):
                    continue
                rng = None
                for k in keys(ty):
                    if k == "range":
                        rng = ty[k]
                        break
                if rng is None:
                    continue
                blocks = rng if isinstance(rng, list) else [rng]
                ranges = []
                for blk in blocks:
                    if not isinstance(blk, dict):
                        continue
                    ranges.append([node(k, W.first(blk, k)) for k in keys(blk)])
                d[tk] = ranges
        self._shop_tree = res
        return res

    def techtree(self, country=None, page_type=None):
        """按 shoptree.py（= 游戏 shoptree.nut 移植）算好的科技树布局。

        全量结果落盘（cache/techtree.json），?country=/?type= 只是在内存里切片，不再重算。
        """
        full = self._cached_view("techtree", self._build_techtree, "科技树布局") or {}
        if not country and not page_type:
            return full
        out = {}
        for ck, bucket in full.items():
            if country and ck != country:
                continue
            sub = {tk: lay for tk, lay in (bucket or {}).items()
                   if (not page_type or tk == page_type)}
            if sub:
                out[ck] = sub
        return out

    def _build_techtree(self):
        import shoptree as ST
        raw = self.shop_tree()
        # —— 把 Mod 载具折进锚点车的折叠组（纯内存，不写 char；找不到锚点宁可跳过，不弄乱原版树）
        fold = self._mod_tree_fold()
        if fold:
            anchor_map = {}   # anchor(lower) -> 目标组 node
            for ck, bucket in raw.items():
                for tk, ranges in (bucket or {}).items():
                    for rng in ranges:
                        for nd in rng:
                            anchor_map[str(nd.get("id") or "").lower()] = nd
                            # 组内折叠变体也登记：折进它的父组
                            for ch in (nd.get("children") or []):
                                anchor_map[str(ch.get("id") or "").lower()] = nd
            for anchor, modvs in fold.items():
                target = anchor_map.get(anchor)
                if target is None:
                    note(f"科技树折进：锚点 {anchor} 不在 shop.blk，跳过 {len(modvs)} 台 Mod 载具")
                    continue
                children = target.setdefault("children", [])
                existing = {str(c.get("id") or "") for c in children}
                for mv in modvs:
                    if mv["id"] in existing:
                        continue
                    children.append({"id": mv["id"], "rank": mv["rank"]})
                    existing.add(mv["id"])
        prem = {}
        for u in (self.units or []):
            try:
                prem[str(u.get("id") or "").lower()] = bool(u.get("premium"))
            except Exception:
                continue
        ckeys = list(raw.keys())
        out = {}
        for ck in ckeys:
            bucket = raw.get(ck)
            if not bucket:
                continue
            tkeys = list(bucket.keys())
            sub = {}
            for tk in tkeys:
                ranges = bucket.get(tk)
                if not ranges:
                    continue
                # premium：整条 range 内每个节点都是 reqAir==''（无研发前置）→ 该 range 是高级线
                for rng in ranges:
                    is_prem = bool(rng) and all(
                        nd.get("hasReqAir") and nd.get("reqAir") == "" for nd in rng)
                    for nd in rng:
                        nd["premium"] = is_prem
                try:
                    layout = ST.build_layout(ranges, prem)
                except Exception:
                    layout = None
                if layout:
                    # 同一个单位在布局里出现两次会把网页科技树画坏（实测：手工加进
                    # range 的单位若没有 reqAir，会被排进两条线里）。按 id 去重，保留第一个。
                    _seen = set()
                    _cells = []
                    for _c in layout.get("cells", []):
                        _cid = str(_c.get("id") or "")
                        if _cid and _cid in _seen:
                            continue
                        if _cid:
                            _seen.add(_cid)
                        _cells.append(_c)
                    layout["cells"] = _cells
                    layout["country"] = ck
                    layout["type"] = tk
                    # 组名：lang/units.csv 的 shop/group/<name>（游戏 getUnitGroupName 优先用它）
                    gp = self.shop_groups()
                    for cell in layout.get("cells", []):
                        if cell.get("group"):
                            cell["name"] = gp.get(cell.get("id"), "")
                    sub[tk] = layout
            if sub:
                out[ck] = sub
        return out

    def armor_materials_detail(self):
        """材质明细（给「复合材质成分比例」编辑用）：只返回**复合类**（没有 armorThickness/Through、
        只有成分比例的类，如 c_dural3 = {dural:0.9, dural3:0.1}）。

        来源：gamedata/damage_model/armor_classes.blk（坦克/舰船） ∪ 飞机 armorclasses.blk。
        返回 [{name, mix:{成分:比例}, source}]，按名字排序。
        """
        out = []
        seen = set()
        for rel in ("gamedata/damage_model/armor_classes.blk", W.AIR_ARMORCLASS):
            r = self.aces.resolve(rel)
            if not r:
                continue
            try:
                ac = self.aces.load(r)
            except Exception:
                continue
            cache = {}
            for k in ac.keys():
                name = str(k)
                if name in seen:
                    continue
                info = W.armorclass_info(ac, name)
                if not isinstance(info, dict) or info.get("kind") != "composite":
                    continue
                mix = {c: v for c, v in (info.get("mix") or {}).items() if isinstance(v, (int, float))}
                if not mix:
                    continue
                seen.add(name)
                out.append({"name": name, "mix": mix,
                            "source": "tank" if "damage_model" in rel else "air"})
        out.sort(key=lambda x: x["name"].lower())
        return {"items": out, "count": len(out)}

    def armor_materials(self):
        """装甲材质名列表（坦克/舰船 armor_classes.blk + 飞机 armorclasses.blk 的并集）。

        实测两者各 375 键且完全一致，合并去重后仍是同一份 375 名。
        结果进磁盘缓存（cache/materials.json），归档变了才重建。
        """
        if self._mats is None:
            with self.lock:
                if self._mats is None:
                    self._mats = self._cached_view(
                        "materials", self._build_armor_materials, "装甲材质表",
                        attr="_mats")
        return self._mats

    def _build_armor_materials(self):
        names = set()
        for rel in ("gamedata/damage_model/armor_classes.blk", W.AIR_ARMORCLASS):
            r = self.aces.resolve(rel)
            if not r:
                continue
            try:
                ac = self.aces.load(r)
                for k in ac.keys():
                    names.add(str(k))
            except Exception:
                continue
        return sorted(names)
