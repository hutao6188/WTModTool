# -*- coding: utf-8 -*-
"""Store 方法 mixin：catalog 域（55 个方法）。

只搬方法、不搬状态（ARCH-CONTRACT §3）：实例字段 / 类常量 / __init__ 留在 server.py 的
class Store。方法体里的 `self` 原样保留（含 staticmethod/classmethod 装饰器），
跨 mixin 调用走 MRO。

由 tools/split_backend.py 生成（阶段 C），勿手改。重新生成：
    python tools/split_backend.py --phase C --domain catalog
"""
from ..core import (
    AMMO_USER_RE, BC, BOMB_FLAG_CN, BOMB_FLAG_ORDER, CACHE_VER, COUNTRY_ORDER, ITEM_VER,
    LO_LIMITS, MEMBER_VER, N, Name, ROOT, SHOP_GROUP_ORDER, SYNC, TOOL_DIR, W, _archive_fp,
    _archive_readable, _bomb_category, _bomb_class, _cache_load, _cache_load_any, _cache_save,
    _disambiguate_unit_names, _gun_shell_records, _is_edited, _is_new_unit, _load_catalog,
    _parse_guns_parallel, _stat_sig, _unittag_country, _variants_sig, ammo_country,
    check_game_running, country_of, hashlib, is_junk_unit, is_placeholder_unit, json, note, os,
    re, ship_classify, time,
)


class CatalogMixin:
    """catalog 域方法（机械搬运，语义未改）。"""

    def _unittags(self):
        """char/config/unittags.blk → {unit_lower: {type,hangar,operator,releaseDate,tags}}。

        惰性解析一次（81KB blk，实测 <0.2s），随 char 归档重开作废（见 boot）。
        读不到时返回空 dict，所有调用方都按「没有图鉴数据」退化处理。
        """
        if self._utt is not None:
            return self._utt
        idx = {}
        try:
            rel = self.char.resolve("config/unittags.blk")
            tree = self.char.load(rel) if rel else None
            if isinstance(tree, dict):
                # 直接遍历 items（3600 条用 W.first(tree,k) 会退化成 O(n²)，实测 6s → 0.15s）
                for k, vlist in tree.items():
                    node = vlist[0] if isinstance(vlist, (list, tuple)) and vlist else vlist
                    if not isinstance(node, dict):
                        continue
                    tags = W.first(node, "tags")
                    idx[str(k).lower()] = {
                        "type": W.gvt(node, "type") or "",
                        "hangar": W.gvt(node, "hangar_place") or "",
                        "operator": W.gvt(node, "operatorCountry") or "",
                        "releaseDate": W.gvt(node, "releaseDate") or "",
                        "tags": tuple(str(x) for x in tags.keys()) if isinstance(tags, dict) else (),
                    }
        except Exception as e:
            note(f"unittags 索引失败（新载具类别/发布日退化为旧逻辑）：{e!r}")
            idx = {}
        self._utt = idx
        return idx

    def _index_units(self):
        cat = _load_catalog()
        utt_all = self._unittags()
        out, seen = [], set()
        for p in self.aces.paths():
            low = p.lower()
            kind = rel = None
            if low.startswith("gamedata/units/tankmodels/") and low.endswith(".blk"):
                if "/weaponpresets/" in low:
                    continue
                kind, rel = "tank", p
            elif low.startswith("gamedata/units/ships/") and low.endswith(".blk"):
                if "/weaponpresets/" in low:
                    continue
                kind, rel = "ship", p
            elif low.startswith("gamedata/flightmodels/") and low.endswith(".blk"):
                if "weaponpresets" in low or low.count("/") != 2:
                    continue
                kind, rel = "air", p
            elif low.startswith("gamedata/units/humans/") and low.endswith(".blk"):
                # 步兵/飞行员单位（exp_human）：顶层 blk 才是可驾驶单位；
                # weaponpresets/ 是武器预设，humanphysics/ 是骨架分段，都跳过。
                if "weaponpresets" in low or "humanphysics" in low or low.count("/") != 3:
                    continue
                kind, rel = "human", p
            else:
                continue
            uid = rel.rsplit("/", 1)[-1][:-4]
            if is_junk_unit(uid):
                continue
            if uid in seen:
                continue
            seen.add(uid)
            cat_entry = cat.get(uid.lower())
            rank = None
            shop_group = ""
            shop_order = None
            prev_unit = ""
            br = None
            premium = False
            silver = None
            gold = None
            if isinstance(cat_entry, dict):
                if cat_entry.get("rank") is not None:
                    try:
                        rank = int(round(float(cat_entry["rank"])))
                    except Exception:
                        rank = None
                shop_group = str(cat_entry.get("shopGroup") or "")
                try:
                    shop_order = int(cat_entry.get("shopOrder"))
                except Exception:
                    shop_order = None
                prev_unit = str(cat_entry.get("previousUnit") or "")
                try:
                    br = float(cat_entry.get("battleRating"))
                except Exception:
                    br = None
                try:
                    silver = int(cat_entry.get("silver"))
                except Exception:
                    silver = None
                try:
                    gold = int(cat_entry.get("gold"))
                except Exception:
                    gold = None
                # 高级/金币/礼包/活动载具：normalResearch 为 false（非正常研发线）
                premium = cat_entry.get("normalResearch") is False
            utt = utt_all.get(uid.lower()) or {}
            country = country_of(uid)
            if country == "其他国家":                       # P0-1：图鉴兜底国别
                country = _unittag_country(utt) or country
            entry = {"id": uid, "name": N.display(uid), "kind": kind,
                     "country": country, "cls": "", "water": None, "blk": rel,
                     "rank": rank, "shopGroup": shop_group, "shopOrder": shop_order,
                     "previousUnit": prev_unit, "battleRating": br, "premium": premium,
                     "silver": silver, "gold": gold,
                     # P0-1：图鉴发布日 + 「新载具」标记（60 天内/未来）
                     "releaseDate": utt.get("releaseDate") or "",
                     "isNew": _is_new_unit(utt),
                     # 占位/变体条目（nt_ 核雷霆活动机 / ucav_ 无人机变体）：与正式单位同名，
                     # UI 可据此分组或标注，避免玩家点到同名占位条目。
                     "placeholder": is_placeholder_unit(uid)}
            if kind == "ship":
                # 舰船类别 + 水域：catalog 给水域和类别，但**潜艇必须读 blk 复核**
                # （catalog 把潜艇 class 写成 exp_destroyer，只查 catalog 会全判成驱逐舰）
                # 新舰（不在 catalog）再兜底 unittags 的 type_* 标签（P0-2）
                entry["cls"], entry["water"] = ship_classify(uid, cat_entry, self.aces, utt)
            elif kind == "air" and isinstance(cat_entry, dict) \
                    and str(cat_entry.get("class")) == "exp_helicopter":
                # 直升机从「飞机」里分出来：catalog class=exp_helicopter（实测 119 台，
                # 与 blk 顶层 helicopter 块检测一致）。_warm_meta 还会用 blk 复核一遍。
                entry["kind"] = "helicopter"
                entry["cls"] = "直升机"
            elif kind == "human":
                entry["cls"] = "飞行员"
            out.append(entry)
        out.sort(key=lambda u: (COUNTRY_ORDER.index(u["country"]) if u["country"] in COUNTRY_ORDER else 99,
                                SHOP_GROUP_ORDER.get(u["shopGroup"], 9),
                                u["shopOrder"] if (u["shopOrder"] is not None and u["shopOrder"] >= 0) else 999999,
                                u["name"]))
        # 同名占位条目（nt_a_10a_early 与 a_10a_early 都叫 "A-10A"）加 (unit_id) 区分：
        # 玩家反馈"两个同名 A-10A，必点错"。不删单位，只改名，可编辑对象一个不少。
        renamed = _disambiguate_unit_names(out)
        if renamed:
            note("同名单位已加 (unit_id) 区分：%d 条（例：%s）"
                 % (len(renamed), "；".join(renamed[:3])))
        self.units = out
        self.meta["total"] = len(out)

    def _index_wpcost(self):
        try:
            wc = self.char.load(W.WPC)
            for k in wc.keys():
                self._wc.setdefault(str(k).lower(), str(k))
            self._index_ammo_users(wc)
        except Exception as e:
            note(f"wpcost 索引失败：{e!r}")

    def _index_ammo_users(self, wc):
        """弹药 → 使用者（载具）反向索引。

        wpcost 的 units/<unit>/weapons 里，武器键形如 rocketguns_us_aim9l / bombguns_de_sc50 /
        torpedoes_xxx，正好对应弹药 blk 的 stem（rocketguns_ / bombguns_ / torpedoes_ 前缀 +
        文件名）。据此建 stem(lower) → {unit wpcost 键 lower}，再用 country_of(unit) 得到
        该弹药实际被哪些国别的载具使用（AIM-120 美/德共用、PL 系列中国、R-73/77 苏联都由此
        确定，而不是靠文件名前缀猜）。
        """
        from blk.types import Name as _Name
        self._ammo_users = {}
        for uk in wc.keys():
            node = wc[uk]
            if isinstance(node, (list, tuple)):
                node = node[0] if node else None
            if not isinstance(node, dict):
                continue
            weapons = node.get(_Name.of("weapons"))
            if isinstance(weapons, (list, tuple)):
                weapons = weapons[0] if weapons else None
            if not isinstance(weapons, dict):
                continue
            uid = str(uk).lower()
            for wk in weapons.keys():
                m = AMMO_USER_RE.match(str(wk).lower())
                if not m:
                    continue
                stem = m.group(2)
                self._ammo_users.setdefault(stem, set()).add(uid)

    def _ammo_countries(self, stem):
        """弹药 stem → 国别列表（按使用该弹药的载具国别，去重、按 COUNTRY_ORDER 排序）。
        无使用者时退回文件名前缀（老逻辑）。"""
        users = self._ammo_users.get(str(stem).lower())
        if users:
            cn = []
            for uid in users:
                c = country_of(uid)
                if c and c not in cn:
                    cn.append(c)
            cn.sort(key=lambda x: COUNTRY_ORDER.index(x) if x in COUNTRY_ORDER else 999)
            if cn:
                return cn
        return [ammo_country(stem)]

    def _reuse_units_classification(self):
        """跨指纹复用载具分类（cls/kind）：按 unit id 搬上一份 units 缓存里的值。

        只搬「分类结果」，不搬整条 unit（名称/权重等仍以本次索引为准）。
        返回实际复用的台数；没有任何可复用数据时返回 0。
        """
        old = _cache_load_any("units")
        if not isinstance(old, dict) or not isinstance(old.get("units"), list):
            return 0
        known = {}
        for u in old["units"]:
            if isinstance(u, dict) and u.get("id"):
                known[u["id"]] = u
        if not known:
            return 0
        reused = 0
        for u in self.units:
            o = known.get(u.get("id"))
            if not o:
                continue
            if not u.get("cls") and o.get("cls"):
                u["cls"] = o["cls"]
                reused += 1
            # 直升机在索引期可能先被登记成 air，warm_meta 会用 blk 复核；这里直接沿用结论
            if o.get("kind") == "helicopter" and u.get("kind") == "air":
                u["kind"] = "helicopter"
        if reused:
            self.meta["total"] = len(self.units)
            self.meta["done"] = sum(1 for u in self.units if u.get("cls"))
        return reused

    def wpcost_key(self, unit):
        return self._wc.get(str(unit).lower())

    def unit_name(self, unit):
        for u in self.units:
            if u["id"] == unit:
                return u["name"]
        return N.display(unit)

    def icon_bytes(self, name):
        """按 iconType/图标名取 gameuiskin 里的图标字节 → (bytes, mime) 或 None。

        武器图标是 AVIF（gameuiskin/<name>.avif），载具/通用图标是 SVG。惰性打开 atlases 容器。
        **取不到时返回 None**，由路由层换成统一占位图（用户要求：取不到的别留空白）。
        """
        name = (name or "").strip()
        if not name:
            return None
        for n in self._icon_name_candidates(name):
            got = self._icon_exact(n)
            if got is not None:
                return got
        return None

    def _icon_exact(self, name):
        """精确名取图（带 memo）。"""
        memo = self.__dict__.setdefault("_icon_memo", {})
        if name in memo:
            return memo[name]
        try:
            self.atlases.open()
        except Exception:
            return None
        for ext, mime in ((".avif", "image/avif"), (".svg", "image/svg+xml"),
                          (".png", "image/png"), (".jpg", "image/jpeg")):
            rel = f"gameuiskin/{name}{ext}"
            try:
                if self.atlases.resolve(rel):
                    got = (self.atlases.raw(rel), mime)
                    memo[name] = got
                    if len(memo) > 3000:
                        memo.clear()
                    return got
            except Exception:
                continue
        return None

    @staticmethod
    def _icon_name_candidates(name):
        """图标名候选序列：原样 → 去 gameuiskin/ 前缀与扩展名 → <name>_ico。

        游戏里同一个东西常有两种写法（`ap_tank` 与 `ap_tank.avif`、单位 id 与 `<id>_ico`），
        统一在这里归一，调用方只传原始名即可。
        """
        raw = str(name or "").strip().replace("\\", "/")
        if raw.lower().startswith("gameuiskin/"):
            raw = raw[len("gameuiskin/"):]
        out = [raw]
        for ext in (".avif", ".svg", ".png", ".jpg"):
            if raw.lower().endswith(ext):
                raw = raw[:-len(ext)]
                break
        if raw != out[0]:
            out.append(raw)
        if not raw.lower().endswith("_ico"):
            out.append(raw + "_ico")
        seen, uniq = set(), []
        for n in out:
            if n and n.lower() not in seen:
                seen.add(n.lower())
                uniq.append(n)
        return uniq

    def icon_category_icon(self, category, rack_category=""):
        """按武器类别（+挂架类型）给一个**图集里真实存在**的通用图标名。"""
        if rack_category:
            hit = self.ICON_BY_RACK_CATEGORY.get(str(rack_category or ""))
            if hit:
                return hit
        return self.ICON_BY_CATEGORY.get(str(category or ""), "weapon_icon")

    def icon_placeholder(self):
        """统一占位图 → (svg bytes, 'image/svg+xml')。"""
        return self._PLACEHOLDER_SVG.encode("utf-8"), "image/svg+xml"

    def unit_image_bytes(self, kind, uid):
        """科技树载具侧视图（512x256）：tex.vromfs.bin → {aircrafts|tanks|ships}/{uid}.avif。
        返回 (bytes, 'image/avif') 或 None。"""
        sub = {"air": "aircrafts", "helicopter": "aircrafts",
               "tank": "tanks", "ship": "ships"}.get(kind)
        if not sub or not uid:
            return None
        memo = self.__dict__.setdefault("_unitimg_memo", {})
        ck = sub + "|" + str(uid)
        if ck in memo:
            return memo[ck]
        try:
            self.tex.open()
        except Exception:
            return None
        rel = f"{sub}/{uid}.avif"
        try:
            if self.tex.resolve(rel):
                got = (self.tex.raw(rel), "image/avif")
                memo[ck] = got
                if len(memo) > 1200:
                    memo.clear()
                return got
        except Exception:
            pass
        # 跨国副本没有自己的侧视图 → 回退用母体的图（_cross_nation.json: id→unit）
        for it in self._cross_load():
            if it.get("id") == uid and it.get("unit"):
                rel2 = f"{sub}/{it['unit']}.avif"
                try:
                    if self.tex.resolve(rel2):
                        got = (self.tex.raw(rel2), "image/avif")
                        memo[ck] = got
                        if len(memo) > 1200:
                            memo.clear()
                        return got
                except Exception:
                    pass
                break
        return None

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

    def ammo_library(self):
        """全局弹药库：扫 aces 所有炮文件 → 每发弹按 bulletType 归类（AP/HE/其他 + 子类）。

        作为「添加弹药」AP/HE 抽屉的选项来源。按 (bulletType, bulletName) 去重，
        每个弹种保留首个来源 {blk,belt,index}（供复制）。返回：
          {groups:[{id,cn,subs:[{id,cn,count,shells:[{name,bulletType,blk,belt,index,
                    caliber,mass,speed,explosiveMass}]}]}],
           bulletTypes:{<bulletType>:{group,sub}}}
        惰性构建一次后缓存（首次请求约几十秒，只扫 1732 个炮文件）。
        """
        if self._ammo_lib is not None:
            return self._ammo_lib
        with self.lock:                       # 防后台预热与首次请求并发重复构建
            if self._ammo_lib is not None:
                return self._ammo_lib
            return self._build_ammo_library()

    def _build_ammo_library(self):
        # ① 整份结果磁盘缓存：归档没变 → 直接读 cache/ammo_library.json（实测 ~10ms，秒开）。
        try:
            fp = _archive_fp({"customWeapons": _stat_sig(TOOL_DIR / "_custom_weapons.json")})
        except Exception:
            fp = {"v": CACHE_VER, "aces": None}
        hit = _cache_load("ammo_library", fp)
        if isinstance(hit, dict) and hit.get("groups") is not None:
            self._ammo_lib = hit
            return hit
        # ①-b stale-while-revalidate：装机/回滚/工具更新后指纹必然对不上。
        #     这时立刻返回上一份（毫秒级），后台按新指纹重建 —— 玩家不再卡 60~70 秒。
        old = _cache_load_any("ammo_library")
        if isinstance(old, dict) and old.get("groups") is not None:
            self._stale_serve(
                "ammo_library", fp,
                lambda: self._build_ammo_library_uncached(fp, self._gun_paths(), save=False),
                "弹药库", attr="_ammo_lib")
            self._ammo_lib = old
            return old
        # ② 构建：整段都包在降级出口里 —— 归档读不了（游戏运行中独占 aces.vromfs.bin）时
        #    返回 200 + 明确说明，绝不再抛成 500（见 _server_errors.log 的 PermissionError）。
        try:
            gun_paths = self._gun_paths()
            SYNC.begin("ammo_library", "弹药库（%d 份炮文件）" % len(gun_paths),
                       len(gun_paths) + 20)
            try:
                return self._build_ammo_library_uncached(fp, gun_paths)
            finally:
                SYNC.finish("弹药库已同步")
        except Exception as e:
            return self._ammo_library_degraded(fp, e)

    def _ammo_library_degraded(self, fp, err):
        """弹药库构建失败时的降级出口（典型原因：游戏运行中独占 client/aces.vromfs.bin）。

        · 先拿「上一次成功落盘的整份结果」救急（指纹对不上也用，但标 stale，
          绝不写回缓存、也不进 self._ammo_lib，下次请求会重新尝试正常构建）；
        · 连缓存都没有 → 返回 200 + {ok:false, reason, message}，让前端给友好提示；
        · 任何情况都不抛 500。
        """
        running = check_game_running()
        unreadable = not _archive_readable()
        why = ("游戏运行中，弹药库暂不可用，请关闭游戏后刷新"
               if (running or unreadable)
               else "游戏归档暂时读取失败，弹药库不可用；稍后重试或查看 _server_errors.log")
        try:
            note("弹药库构建失败（%r）→ 降级：游戏运行中=%r 归档可读=%r"
                 % (err, running, not unreadable))
        except Exception:
            pass
        stale = _cache_load_any("ammo_library")
        if isinstance(stale, dict) and stale.get("groups"):
            out = dict(stale)
            out["ok"] = True
            out["stale"] = True
            out["reason"] = "game_running" if (running or unreadable) else "archive_unreadable"
            out["message"] = ("游戏运行中，弹药库暂不可用（当前显示的是上次成功读取的缓存，"
                              "可能与当前版本略有差异）；关闭游戏后刷新即可重建")
            return out
        return {"ok": False, "reason": ("game_running" if (running or unreadable)
                                        else "archive_unreadable"),
                "message": why, "groups": [], "bulletTypes": {}, "error": None}

    def _build_ammo_library_uncached(self, fp, gun_paths, save=True):
        # ② 成员级缓存：按「成员内容 sha1」复用上次的解析结果。
        #    装机/回滚会重打包 aces.vromfs.bin（容器指纹变），但里面绝大多数炮 blk 字节没变，
        #    所以这里能命中 → 不再是「装一台车就 30 秒重建」。
        members = _cache_load("ammolib_members", {"v": MEMBER_VER}) or {}
        if not isinstance(members, dict):
            members = {}
        # 内存里改过的成员（还没落盘）不能走「归档字节 + 内容 sha」这条路：
        # 归档里还是旧字节，子进程也看不到内存改动 → 这些必须在主进程用 load() 解析。
        local = {}
        raws = {}
        _t_read = time.perf_counter()
        for rel in gun_paths:
            if _is_edited(self.aces, rel):
                try:
                    local[rel] = _gun_shell_records(rel, self.aces.load(rel))
                except Exception:
                    local[rel] = []
                continue
            try:
                raws[rel] = self.aces.raw(rel)
            except Exception:
                pass
        _dt_read = time.perf_counter() - _t_read
        sigs, todo = {}, []
        for rel in gun_paths:
            b = raws.get(rel)
            if b is None:
                continue
            sha = hashlib.sha1(b).hexdigest()
            sigs[rel] = sha
            if sha not in members:
                todo.append(rel)
        raws = None
        note("弹药库：%d 份炮文件，%d 份命中成员缓存、%d 份要解析、%d 份是内存改动"
             "（读成员 %.2fs）"
             % (len(gun_paths), len(gun_paths) - len(todo) - len(local), len(todo), len(local),
                _dt_read))
        SYNC.set(done=len(gun_paths) // 4)
        # ③ 没命中的解析：纯 CPU 的 construct 解析 → 进程池并行（线程池无收益，GIL）。
        if todo:
            base = len(gun_paths) // 4
            _t_parse = time.perf_counter()

            def _prog(n):
                SYNC.set(done=base + int(n * 0.7))

            parsed = _parse_guns_parallel(todo, _prog, self.aces)
            note("弹药库：解析 %d 份用了 %.2fs（%d 进程池并行）"
                 % (len(todo), time.perf_counter() - _t_parse,
                    min(8, max(1, (os.cpu_count() or 2) - 1))))
            if parsed:
                for rel, recs in parsed.items():
                    sha = sigs.get(rel)
                    if sha:
                        members[sha] = recs
                _cache_save("ammolib_members", {"v": MEMBER_VER}, members)
        # ④ 组装（顺序与原逻辑完全一致：先炮文件 → 再独立武器文件；去重保留首个来源）
        by_sub = {}
        seen = set()
        for rel in gun_paths:
            if rel in local:
                recs = local[rel]
            else:
                recs = members.get(sigs.get(rel)) or []
            for r in recs:
                # 去重键必须带口径：同 (bulletType, name) 在 11 种口径里出现（ap_t 有 349 个来源），
                # 只按名字去重会把别的口径的弹吞掉（实测 229 个键冲突）。
                _cal = r.get("caliber")
                try:
                    _cal = None if _cal is None else round(float(_cal), 4)
                except Exception:
                    _cal = None
                key = (r["bulletType"].lower(), r["name"], _cal)
                if key in seen:
                    continue
                seen.add(key)
                item = dict(r)
                item["blk"] = rel          # 同一份内容可能出现在多个路径，来源必须是当前路径
                by_sub.setdefault(item["group"], {}).setdefault(
                    item["sub"], []).append(item)
        # 追加：独立武器文件（rocketguns 导弹/火箭、bombguns 炸弹、torpedoes 鱼雷）。
        # 性能铁律：这里**绝不能逐个 load blk**（几千个文件 × zstd 解压，会把服务卡死几十秒到几分钟，
        # 曾经把 CPU 打满 28 分钟）。只按文件名/目录判断，名字就是文件名。
        for p in self.aces.paths():
            low = p.lower()
            if not low.endswith(".blk"):
                continue
            if low.startswith("gamedata/weapons/rocketguns/"):
                grp_dir = "rocketguns"
            elif low.startswith("gamedata/weapons/bombguns/"):
                grp_dir = "bombguns"
            elif low.startswith("gamedata/weapons/torpedoes/"):
                grp_dir = "torpedoes"
            else:
                continue
            stem = p.rsplit("/", 1)[-1][:-4]
            s_low = stem.lower()
            if grp_dir == "bombguns":
                bt = "bomb"
                grp, sub = "he", "bomb"
            elif grp_dir == "torpedoes":
                bt = "torpedo"
                grp, sub = "other", "torpedo"
            elif "aam" in s_low or s_low.startswith(("aim_", "r_", "pl", "r73", "r60")):
                bt = "aam"
                grp, sub = "other", "missile"
            elif "agm" in s_low or "atgm" in s_low:
                bt = "atgm"
                grp, sub = "other", "missile"
            else:
                bt = "rocket"
                grp, sub = "other", "rocket"
            name = stem
            key = (bt.lower(), name, None)
            if key in seen:
                continue
            seen.add(key)
            by_sub.setdefault(grp, {}).setdefault(sub, []).append({
                "name": name, "bulletType": bt, "sub": sub, "group": grp,
                "blk": p, "belt": None, "index": None,
                "caliber": None, "mass": None, "speed": None, "explosiveMass": None,
                "mod": str(p).lower() in self._mod_weapon_set(),
            })
        groups = []
        for grp in ("ap", "he", "other"):
            if grp not in by_sub:
                continue
            subs = []
            order = list(BC.BT_GROUP_SUB_ORDER.get(grp, ())) + \
                [s for s in by_sub[grp] if s not in BC.BT_GROUP_SUB_ORDER.get(grp, ())]
            for sub in order:
                shells = by_sub[grp].get(sub)
                if not shells:
                    continue
                shells.sort(key=lambda x: x["name"].lower())
                subs.append({"id": sub, "cn": BC.BT_SUB_CN.get(sub, sub),
                             "count": len(shells), "shells": shells})
            groups.append({"id": grp, "cn": BC.BT_GROUP_CN.get(grp, grp), "subs": subs})
        lib = {
            "groups": groups,
            "bulletTypes": {bt: {"group": g, "sub": s} for bt, (g, s) in BC.BT_CLASS.items()},
        }
        self._ammo_lib = lib
        # ⑤ 落盘（下次启动直接读，<1s）；写失败不影响本次返回。
        # P1-9：内存里有未装机的改动（self.aces.edited）时**不写**整库盘缓存 ——
        # 否则会把没装进游戏的数据固化成「缓存命中」，装机/回滚后看到的是假数据。
        # save=False：后台重建线程会自己在「指纹复核通过」之后落盘（避免把过期结果写回去）。
        if save and not getattr(self.aces, "edited", None):
            _cache_save("ammo_library", fp, lib)
        return lib

    def _warm_ammo_lib(self):
        """后台预热全局弹药库 + 弹种/装药下拉选项（首次打开不卡 100 秒）。"""
        self._warm("ammo_lib", "弹药库（bulletType 分类）", self.ammo_library)
        self._warm("fieldopts", "弹种/装药下拉选项", self.bullet_field_options)

    def _warm_ammo_cat(self):
        """后台预热全局弹药管理视图（首次切「弹药」视图不卡）。"""
        self._warm("ammo_cat", "全局弹药管理视图", self.ammo_catalog)

    def ammo_catalog(self):
        """全局弹药管理视图：扫 aces 的 bombguns/rocketguns/torpedoes，按 weapon_category
        分类成并列大类，每个弹药带名称（names.weapon_cn）、当量（explosiveMass，火箭/炸弹按
        它从大到小排）、国别（文件名前缀）、blk 路径（供点击编辑）。

        返回 {total, groups:[{id, cn, count, countries:[{country, count,
               items:[{name, stem, blk, category, categoryCn, country, yield, mass,
                       caliber, bulletType, guidanceType, explosiveType,
                       rocket, bomb, torpedo}]}]}]}
        惰性构建一次后缓存；写入 aces 后失效（见 apply()）。
        整份结果落盘（cache/ammo_catalog.json），归档/自制清单/变体关系变了才重建。
        """
        if self._ammo_cat is not None:
            return self._ammo_cat
        with self.lock:
            if self._ammo_cat is not None:
                return self._ammo_cat
            self._ammo_cat = self._annotate_mod_mount_states(self._cached_view(
                "ammo_catalog", self._build_ammo_catalog, "全局弹药目录",
                {"customWeapons": _stat_sig(TOOL_DIR / "_custom_weapons.json"),
                 "variants": _variants_sig(self._ammo_variants)}, attr="_ammo_cat"))
            return self._ammo_cat

    def _ammo_item(self, rel, gun):
        """单个弹药（原版或子弹药变体）→ 目录条目 dict。variant/parent 由调用方补。"""
        cat = W.weapon_category(gun, rel)
        cat = _bomb_category(gun, rel, cat)   # 深水炸弹并入铁炸弹（玩家要求的「铁炸弹」=无制导炸弹）
        _stem_l = rel.rsplit("/", 1)[-1][:-4].lower()
        # ① 干扰物（箔条弹/热焰弹/箔条发射器）不是火箭，单独归「干扰物」并在目录里排除
        if any(_stem_l.startswith(p) or p in _stem_l
               for p in ("chaff_launcher", "chaff_bullet", "flare_bullet")):
            cat = "countermeasure"
        # ② 名字叫「空对地导弹」但其实是制导/滑翔炸弹的（AGM-62 白星眼、AGM-154 JSOW、AGM-130）
        elif cat in ("missile_agm", "rocket", "other") and any(
                k in _stem_l for k in ("agm_62", "walleye", "agm_154", "jsow", "agm_130")):
            cat = "guided_bomb" if W.guidance_kinds(gun, rel) else "bomb"
        # 工具新建/复制的弹药 id 风格：<name>_user、<name>_user2、<name>_user67、
        # <name>_user_1 …（_kind_ammo_variant_add 会自动加数字后缀，_kind_bullet_add 默认 _user）。
        # 旧判断只认 endswith("_user")/"_user_" → `120mm_DM53_user67` 被当成原版弹药（用户报的 bug）。
        _tool_made = (re.search(r"_user\d*$", _stem_l) is not None
                      or re.search(r"_user\d*_", _stem_l) is not None)
        if rel.lower() in self._mod_weapon_set() or _tool_made:
            cat = "mod"            # 玩家自制武器（工具侧清单登记 + _user 副本）
        stem = rel.rsplit("/", 1)[-1][:-4]
        # 瞄准吊舱 _fov 视场变体：显示名/国别按基底名（xxx_targeting_pod），blk 仍指向真实 _fov 文件
        if cat == "targeting_pod" and stem.lower().endswith("_fov"):
            stem = stem[:-4]
        countries = self._ammo_countries(stem)
        item = {
            "name": N.weapon_cn(stem) or stem, "stem": stem, "blk": rel,
            "category": cat, "categoryCn": W.WEAPON_CATEGORY_CN.get(cat, cat),
            "country": countries[0], "countries": countries,
            "yield": None, "mass": None, "caliber": None,
            "bulletType": "", "guidanceType": "", "explosiveType": "",
            "iconType": "", "guidance": W.guidance_kinds(gun, rel),
            "rocket": None, "bomb": None, "torpedo": None,
            "variant": False, "parent": None,
            # 炸弹细分（铁炸弹/制导炸弹 + 特殊标记），前端「炸弹目录」的筛选胶囊用
            "bombClass": "", "bombFlags": [],
        }
        rnode = W.rocket_of(gun)
        bnode = W.bomb_of(gun)
        tnode = W.first(gun, "torpedo")
        if rnode is not None:
            s = W.rocket_summary(rnode)
            s["explosiveType"] = W.gvt(rnode, "explosiveType") or ""
            item["rocket"] = s
            item["yield"] = s.get("explosiveMass")
            item["mass"] = s.get("mass")
            item["caliber"] = s.get("caliber")
            item["bulletType"] = s.get("bulletType") or ""
            item["guidanceType"] = s.get("guidanceType") or ""
            item["explosiveType"] = s.get("explosiveType") or ""
        elif bnode is not None:
            s = W.bomb_summary(bnode)
            item["bomb"] = s
            item["yield"] = s.get("explosiveMass")
            item["mass"] = s.get("mass")
            item["caliber"] = s.get("caliber")
            item["bulletType"] = s.get("bulletType") or ""
            item["guidanceType"] = s.get("guidanceType") or ""   # 制导炸弹卡片上显示「引导 laser/optical/sns」
            item["explosiveType"] = s.get("explosiveType") or ""
        elif isinstance(tnode, dict):
            s = {
                "mass": W.num_plain(W.gv(tnode, "mass")),
                "caliber": W.num_plain(W.gv(tnode, "caliber")),
                "bulletType": W.gvt(tnode, "bulletType") or "",
                "guidanceType": W.gvt(tnode, "guidanceType") or "",
                "explosiveMass": W.num_plain(W.gv(tnode, "explosiveMass")),
                "explodeHitPower": W.num_plain(W.gv(tnode, "explodeHitPower")),
                "explodeArmorPower": W.num_plain(W.gv(tnode, "explodeArmorPower")),
                "maxSpeedInWater": W.num_plain(W.gv(tnode, "maxSpeedInWater")),
            }
            item["torpedo"] = s
            # 当量优先读 explosiveMass（真实字段，102 条鱼雷里 98 条当量为空的根因是
            # 老代码只读 explodeHitPower/explodeArmorPower，鱼雷 blk 里根本没这两个键）。
            item["yield"] = (s.get("explosiveMass") if s.get("explosiveMass") is not None
                             else s.get("explodeHitPower"))
            item["mass"] = s.get("mass")
            item["caliber"] = s.get("caliber")
            item["bulletType"] = s.get("bulletType") or ""
            item["guidanceType"] = s.get("guidanceType") or ""
        # 图标：rocket/bomb/torpedo 块或顶层 iconType
        icon = W.gvt(rnode, "iconType") if rnode is not None else \
               (W.gvt(bnode, "iconType") if bnode is not None else
                (W.gvt(tnode, "iconType") if isinstance(tnode, dict) else ""))
        item["iconType"] = icon or W.gvt(gun, "iconType") or ""
        # 制导炸弹图标兜底：iconType 是导弹/普通炸弹图标时，换成制导炸弹图标（AASM/LS-6 等游戏数据里图标写错了）
        if cat == "guided_bomb" and item["iconType"] \
                and "guided" not in item["iconType"] and "glide" not in item["iconType"]:
            item["iconType"] = "guided_bomb_middle_jdam"
        # 吊舱图标兜底：blk 里无 iconType 时用通用吊舱图标（瞄准吊舱→weap_pod，航炮吊舱→gunpods）
        if not item["iconType"]:
            if cat == "targeting_pod":
                item["iconType"] = "weap_pod"
            elif cat == "gunpod":
                item["iconType"] = "gunpods"
        # 最后兜底：按武器类别给图集里真实存在的通用图标（深水炸弹/迫击炮/反潜火箭等
        # 218 种原版 blk 根本没写 iconType，以前卡片上是空白 —— 现在不会了）
        if not item["iconType"]:
            item["iconType"] = self.icon_category_icon(cat)
        # 炸弹细分：铁炸弹（自由落体）/ 制导炸弹；再带集束/火箭助推/核弹/深水炸弹标记
        item["bombClass"], item["bombFlags"] = _bomb_class(gun, rel, cat)
        # 字节相同的 _default 双胞胎：游戏按挂载各挑一个用，改一个不会影响另一个。
        # 工具会**一起写**（见 apply 的 rocket/bomb/seeker/ref_weapon_dragcx），
        # 卡片上标出来，玩家才知道自己改的是"两个一模一样的文件"。
        try:
            item["twin"] = [t.rsplit("/", 1)[-1] for t in self._twin_weapon_rels(rel)]
        except Exception:
            item["twin"] = []
        # 玩家自制武器：标出「游戏内是否已挂载」。只生成不挂载 = 游戏里看不到（不是安装失败）
        if cat == "mod":
            _rel_l = rel.lower()
            try:
                _mounts = int(self._mod_mount_count_for(rel) or 0)
            except Exception:
                _mounts = 0
            # 只给「真正的自制武器」和「它们的挂载副本」打状态；
            # 原厂 *_user_cannon.blk 这类只是恰好带 _user 字样，不能误标成自制武器。
            if _rel_l in self._mod_weapon_set() or _mounts > 0:
                item["mounted"] = _mounts
                item["mountState"] = (f"已挂载 {_mounts} 个挂点" if _mounts > 0
                                      else "未挂载（游戏内不可见）")
        return item

    def _build_ammo_catalog(self):
        # 弹药大类路径：炸弹/火箭/鱼雷/机枪机炮吊舱（含转管/迷你炮吊舱）
        paths = [p for p in self.aces.paths()
                 if p.lower().endswith(".blk")
                 and ("/bombguns/" in p.lower() or "/rocketguns/" in p.lower()
                      or "/torpedoes/" in p.lower()
                      or (p.lower().count("/") == 2 and W._gunpod_name(p)))]
        # 瞄准吊舱：equipment/ 里含 targeting_pod 的 blk（含 _fov 视场变体）。
        # xxx_targeting_pod 与 xxx_targeting_pod_fov 是同一个吊舱的两个变体 → 去重成一条：
        # 基底文件存在就取基底；只有 _fov（无基底）的吊舱用 _fov 文件代表它（别漏掉
        # an_aaq_25_lantirn / an_aas_38a / su_goes_ka_52 / us_irads / spike_nlos_saraph 这类）。
        tpod_by_key = {}
        for p in self.aces.paths():
            pl = p.lower()
            if not (pl.endswith(".blk") and "/equipment/" in pl and "targeting_pod" in pl):
                continue
            stem_l = pl.rsplit("/", 1)[-1][:-4]
            key = stem_l[:-4] if stem_l.endswith("_fov") else stem_l
            if key not in tpod_by_key or not stem_l.endswith("_fov"):
                tpod_by_key[key] = p          # 基底优先于 _fov
        paths.extend(tpod_by_key.values())
        # 自制挂架（container）：只把「玩家自己的」复合挂架补进目录（_user 副本 / 自制清单登记的）。
        # 以前只扫 bombguns/rocketguns/torpedoes，所以「+ 加挂架」复制出来的 xxx_user.blk 在
        # 「玩家自制武器」里根本找不到（列表显示 14 种，就是不包含它）。原版 900 多个容器不收，
        # 那些走「挂架库」，不然目录会被撑爆。
        try:
            _modset = self._mod_weapon_set()
        except Exception:
            _modset = set()
        _have = set(paths)
        for _p in self.aces.paths():
            _pl = _p.lower()
            if not _pl.endswith(".blk") or "/containers/" not in _pl:
                continue
            if _p in _have:
                continue
            _stem_l = _pl.rsplit("/", 1)[-1][:-4]
            if _stem_l.endswith("_user") or "_user_" in _stem_l or _pl in _modset:
                paths.append(_p)
                _have.add(_p)
        # 成员级增量缓存：装机/回滚只重写 aces.vromfs.bin，弹药文件字节基本没变 →
        # 按「路径 + 成员内容 sha1」复用上一条结果，装机后的重建从 ~32s 降到 ~2s。
        # 国别/自制标记依赖 wpcost 与自制清单 → 这两个变了整份缓存失效。
        # 自制清单一律并入候选集：新建的武器（id 不一定带 _user）即使还没登记 wpcost、
        # 也没被 bombguns/rocketguns/containers 的类目规则覆盖，也必须出现在「玩家自制武器」里。
        try:
            _have2 = {str(x).lower() for x in paths}
            for _mr in list(_modset or ()):
                _mr2 = str(_mr)
                try:
                    _hit = self.aces.resolve(_mr2)
                except Exception:
                    _hit = None
                if _hit and str(_hit).lower() not in _have2:
                    paths.append(_hit)
                    _have2.add(str(_hit).lower())
                    _have.add(_hit)
        except Exception:
            pass
        _hdr = {"v": ITEM_VER,
                "char": _stat_sig(W.CHAR),
                "cw": _stat_sig(TOOL_DIR / "_custom_weapons.json")}
        _cached_items = _cache_load("ammocat_items", _hdr)
        if not isinstance(_cached_items, dict):
            _cached_items = {}
        _cache_dirty = False
        try:
            self._weapon_content_index()      # 先把孪生索引建好（1~2s，之后就只是字典命中）
        except Exception:
            pass
        items = []
        SYNC.set(total=len(paths))
        for i, rel in enumerate(paths):
            if i % 40 == 0:
                SYNC.set(done=i)
            it = None
            _sha = None
            if not _is_edited(self.aces, rel):
                try:
                    _sha = self._weapon_sha(rel)      # 走内容索引，不解压成员
                except Exception:
                    _sha = None
                if _sha:
                    _rec = _cached_items.get(rel)
                    if isinstance(_rec, dict) and _rec.get("sha") == _sha \
                            and isinstance(_rec.get("item"), dict):
                        it = dict(_rec["item"])
                        it["blk"] = rel
            if it is None:
                try:
                    gun = self.aces.load(rel)
                except Exception:
                    continue
                try:
                    it = self._ammo_item(rel, gun)
                except Exception:
                    continue
                if _sha:
                    try:
                        _cached_items[rel] = {"sha": _sha, "item": it}
                        _cache_dirty = True
                    except Exception:
                        pass
            # 孪生依赖整个归档的字节内容（别的文件也可能变）→ 每次重建都重算，不跟 item 缓存走
            try:
                it["twin"] = [t.rsplit("/", 1)[-1] for t in self._twin_weapon_rels(rel)]
            except Exception:
                it.setdefault("twin", [])
            # 干扰物（箔条/热焰弹，非吊舱形态）不进弹药管理视图——它在载具的「干扰物发射器」里单独展示。
            if it["category"] == "countermeasure":
                continue
            items.append(it)
        if _cache_dirty:
            try:
                _cache_save("ammocat_items", _hdr, _cached_items)
            except Exception:
                pass

        # 子弹药变体：折叠到父弹药下（变体不在顶层并列列表里重复出现）
        by_blk = {it["blk"].lower(): it for it in items}
        variant_blks = set()
        for parent_lower, vblks in self._ammo_variants.items():
            parent = by_blk.get(parent_lower)
            children = []
            for vb in vblks:
                child = by_blk.get(str(vb).lower())
                if child is None:
                    continue
                child["variant"] = True
                child["parent"] = parent["blk"] if parent else None
                children.append(child)
                variant_blks.add(child["blk"].lower())
            if parent is not None and children:
                children.sort(key=lambda x: x["name"].lower())
                parent["variants"] = children
        items = [it for it in items if it["blk"].lower() not in variant_blks]

        by_cat = {}        # cat -> country -> [item]
        for it in items:
            for cn in (it.get("countries") or [it["country"]]):
                by_cat.setdefault(it["category"], {}).setdefault(cn, []).append(it)

        def yield_key(it):
            y = it.get("yield")
            return (y is None, -(y if isinstance(y, (int, float)) else 0),
                    it["name"].lower())

        def build_countries(by_country):
            countries = []
            n = 0
            for cn in COUNTRY_ORDER:
                its = by_country.get(cn)
                if not its:
                    continue
                its.sort(key=yield_key)
                n += len(its)
                countries.append({"country": cn, "count": len(its), "items": its})
            extras = [it for c in by_country if c not in COUNTRY_ORDER
                      for it in by_country[c]]
            if extras:
                extras.sort(key=yield_key)
                n += len(extras)
                countries.append({"country": "其他国家", "count": len(extras),
                                  "items": extras})
            return countries, n

        # 需要按制导方式细分的大类（复合制导会重复出现在每个制导小类里）
        GUIDANCE_CATS = ("missile_aam", "missile_agm", "missile_atgm", "guided_bomb")

        groups = []
        order = list(self.AMMO_CATEGORY_ORDER) + \
            [c for c in sorted(by_cat) if c not in self.AMMO_CATEGORY_ORDER]
        total = 0
        for cat in order:
            by_country = by_cat.get(cat)
            if not by_country:
                continue
            if cat in GUIDANCE_CATS:
                # 按制导方式细分：红外/电视/激光/GPS/半主动雷达/主动雷达/…
                by_guidance = {}   # guidance -> country -> [item]
                for cn, its in by_country.items():
                    for it in its:
                        gs = it.get("guidance") or ["无引导"]
                        for g in gs:
                            by_guidance.setdefault(g, {}).setdefault(cn, []).append(it)
                subs = []
                n = 0
                for g in list(W.GUIDANCE_ORDER) + ["无引导"]:
                    bgc = by_guidance.get(g)
                    if not bgc:
                        continue
                    countries, sub_n = build_countries(bgc)
                    n += sub_n
                    subs.append({"id": g, "cn": g, "count": sub_n, "countries": countries})
                total += n
                groups.append({"id": cat, "cn": W.WEAPON_CATEGORY_CN.get(cat, cat),
                               "count": n, "subs": subs})
            else:
                countries, n = build_countries(by_country)
                total += n
                groups.append({"id": cat, "cn": W.WEAPON_CATEGORY_CN.get(cat, cat),
                               "count": n, "countries": countries})
        # 炸弹 + 制导炸弹折叠到一个「炸弹」组（放在列表最前）。玩家反馈「铁炸弹和制导炸弹混在
        # 炸弹目录里找不动」，所以子类名直接写成「铁炸弹（自由落体）」「制导炸弹」，并把
        # 集束/火箭助推/核弹/深水炸弹做成筛选胶囊（bombFilters），前端点一下只看那一类。
        BOMB_SUB_IDS = ("bomb", "guided_bomb")
        bomb_subs = [g for g in groups if g["id"] in BOMB_SUB_IDS]
        groups = [g for g in groups if g["id"] not in BOMB_SUB_IDS]
        if bomb_subs:
            bomb_cn = {"bomb": "铁炸弹（自由落体）", "guided_bomb": "制导炸弹"}
            for s in bomb_subs:
                s["cn"] = bomb_cn.get(s["id"], s["cn"])
                s["bombClass"] = "iron" if s["id"] == "bomb" else "guided"
            bomb_items = [it for it in items if it.get("bombClass")]
            uniq = {it["blk"].lower() for it in bomb_items}

            def bcount(pred):
                return len({it["blk"].lower() for it in bomb_items if pred(it)})

            def uniq_in_group(g):
                """一个分组下按 blk 去重后的条目数（原来 count 会把「多国共用/复合制导」重复计，
                炸弹组里和筛选胶囊并排显示时对不上，这里统一成去重数）。"""
                seen = set()

                def walk(o):
                    for c in o.get("countries") or []:
                        for it in c.get("items") or []:
                            seen.add(it["blk"].lower())
                    for s in o.get("subs") or []:
                        walk(s)
                walk(g)
                return len(seen)

            for s in bomb_subs:
                for sub2 in s.get("subs") or []:
                    sub2["count"] = uniq_in_group(sub2)
                s["count"] = uniq_in_group(s)
            filters = [
                {"id": "all", "cn": "全部炸弹", "count": len(uniq)},
                {"id": "iron", "cn": "铁炸弹", "count": bcount(lambda it: it["bombClass"] == "iron")},
                {"id": "guided", "cn": "制导炸弹", "count": bcount(lambda it: it["bombClass"] == "guided")},
            ]
            for fid in BOMB_FLAG_ORDER:
                n = bcount(lambda it, f=fid: f in (it.get("bombFlags") or []))
                if n:
                    filters.append({"id": fid, "cn": BOMB_FLAG_CN[fid], "count": n})
            groups.insert(0, {"id": "bomb_grp", "cn": "炸弹",
                              "count": sum(s["count"] for s in bomb_subs),
                              "subs": bomb_subs, "bombFilters": filters})
        # 吊舱三小类折叠到一个「吊舱」组，插在「鱼雷」之后。只保留瞄准吊舱 + 机枪机炮吊舱；
        # 干扰物吊舱（countermeasure_pod）归「干扰物/反制」，别混进吊舱（用户要求吊舱只两类）。
        POD_SUB_IDS = ("targeting_pod", "gunpod")
        pod_subs = [g for g in groups if g["id"] in POD_SUB_IDS]
        groups = [g for g in groups if g["id"] not in POD_SUB_IDS]
        if pod_subs:
            pod_group = {"id": "pod", "cn": "吊舱",
                         "count": sum(s["count"] for s in pod_subs),
                         "subs": pod_subs}
            pos = next((i for i, g in enumerate(groups) if g["id"] == "torpedo"), len(groups))
            groups.insert(pos + 1, pod_group)
        # ---- 计数口径统一（P1-1）：所有 count 一律按「blk 去重」的唯一条目数；
        #      国家/制导方式只用于分组，不再把「多国共用 / 复合制导」的同一份弹药重复计
        #      （修复「头部 2267 vs 实际 1302」）。
        def _uniq_count(o):
            seen = set()

            def walk(x):
                for c in x.get("countries") or []:
                    for it in c.get("items") or []:
                        seen.add(str(it.get("blk") or "").lower())
                for sb in x.get("subs") or []:
                    walk(sb)
            walk(o)
            return len(seen)

        for g in groups:
            for sb in (g.get("subs") or []):
                if sb.get("countries"):
                    sb["count"] = _uniq_count(sb)
            g["count"] = _uniq_count(g)
        total = len({str(it.get("blk") or "").lower() for it in items})
        self._ammo_cat = {"total": total, "groups": groups}
        return self._ammo_cat

    # ---------------- 挂架库（复合挂架 containers/*.blk 分类）
    def _container_nested_icon(self, rel, depth=0):
        """挂架引用挂架（TER/MER 里装的还是火箭巢）时，继续往下挖一层拿真实 iconType。

        否则这类双层容器只能拿「按类别」的通用图标（weap_pod），用户看到的图与内容不符。
        最多挖 2 层（防环），拿不到返回空串。
        """
        if not rel or depth > 2:
            return ""
        grel = self.aces.resolve(rel)
        if not grel:
            return ""
        try:
            g = self.aces.load(grel)
        except Exception:
            return ""
        rn = W.rocket_of(g)
        bn = W.first(g, "bomb")
        tn = W.first(g, "torpedo")
        icon = ((W.gvt(rn, "iconType") if isinstance(rn, dict) else "")
                or (W.gvt(bn, "iconType") if isinstance(bn, dict) else "")
                or (W.gvt(tn, "iconType") if isinstance(tn, dict) else "")
                or W.gvt(g, "iconType") or "")
        if icon:
            return icon
        try:
            if W.weapon_category(g, grel) == "container":
                nxt = W.container_target(g, grel)
                if nxt and nxt.lower() != str(rel).lower():
                    return self._container_nested_icon(nxt, depth + 1)
        except Exception:
            pass
        return ""

    def rack_library(self):
        """全局挂架库：扫 aces 的 gamedata/weapons/containers/*.blk（905 个），
        按命名规律分类（MER / TER / AERO-3B / 火箭巢 / 其它），每个挂架解析出：
        引用武器 blk、挂弹数量 bullets、容器自己的 dragCx（顶层，若有）、
        引用武器的 dragCx（rocket/dragCx 或 bomb/dragCx 或顶层）。

        返回 {total, groups:[{id, cn, count, racks:[{name, blk, category, categoryCn,
              mesh, emitters, bullets, amountPerTier, dragCx,
              ref:{blk, exists, category, categoryCn, name, dragCx}}]}]}
        惰性构建一次后缓存（首次冷启动约 6.5 秒，只扫 905 个 container 文件）；
        整份结果落盘（cache/rack_library.json），归档变了才重建。
        """
        if self._rack_lib is not None:
            return self._rack_lib
        with self.lock:
            if self._rack_lib is not None:
                return self._rack_lib
            self._rack_lib = self._cached_view(
                "rack_library", self._build_rack_library, "挂架库", attr="_rack_lib")
            return self._rack_lib

    def _build_rack_library(self):
        paths = [p for p in self.aces.paths()
                 if p.lower().startswith("gamedata/weapons/containers/")
                 and p.lower().endswith(".blk")]
        by_pc = {}
        SYNC.set(total=len(paths))
        for i, rel in enumerate(paths):
            if i % 25 == 0:
                SYNC.set(done=i)
            try:
                tree = self.aces.load(rel)
            except Exception:
                continue
            stem = rel.rsplit("/", 1)[-1][:-4]
            s = W.container_summary(tree)
            cat = W.rack_category(stem)
            ref = s["blk"]
            ref_info = {"blk": ref, "exists": False, "category": "other",
                        "categoryCn": W.WEAPON_CATEGORY_CN["other"], "name": "", "dragCx": None,
                        "icon": "weapon_icon", "iconType": ""}
            if ref:
                grel = self.aces.resolve(ref)
                if grel:
                    ref_info["exists"] = True
                    try:
                        g = self.aces.load(grel)
                        c = W.weapon_category(g, grel)
                        ref_info["category"] = c
                        ref_info["categoryCn"] = W.WEAPON_CATEGORY_CN.get(c, c)
                        ref_info["dragCx"] = W.weapon_dragcx(g)
                        rn = W.rocket_of(g)
                        bn_r = W.bomb_of(g)
                        tn_r = W.first(g, "torpedo")
                        itype = ((W.gvt(rn, "iconType") if isinstance(rn, dict) else "")
                                 or (W.gvt(bn_r, "iconType") if isinstance(bn_r, dict) else "")
                                 or (W.gvt(tn_r, "iconType") if isinstance(tn_r, dict) else "")
                                 or W.gvt(g, "iconType") or "")
                        ref_info["iconType"] = itype
                        ref_info["icon"] = itype or self.icon_category_icon(c)
                        if c == "container" and not itype:
                            # 双层容器（TER/MER 里再装火箭巢）：继续向下挖一层拿真实图标
                            _ni = self._container_nested_icon(ref)
                            if _ni:
                                ref_info["iconType"] = _ni
                                ref_info["icon"] = _ni
                        if rn is not None and W.gvt(rn, "bulletName"):
                            ref_info["name"] = W.gvt(rn, "bulletName")
                        else:
                            ref_info["name"] = grel.rsplit("/", 1)[-1][:-4]
                    except Exception:
                        pass
            rack = {
                "name": stem, "blk": rel, "category": cat,
                "categoryCn": W.RACK_CATEGORY_CN.get(cat, cat),
                "purpose": W.rack_purpose(ref_info["category"], cat),
                "purposeCn": W.RACK_PURPOSE_CN.get(W.rack_purpose(ref_info["category"], cat)),
                "mesh": s["mesh"], "emitters": s["emitters"],
                "bullets": s["bullets"], "amountPerTier": s["amountPerTier"],
                "dragCx": s["dragCx"],   # container 自己顶层 dragCx（无则 None）
                # 挂架图标：优先引用弹药自己的 iconType，其次按挂架类型给通用图标
                "icon": ref_info.get("iconType") or self.icon_category_icon(
                    ref_info["category"], cat),
                "ref": ref_info,
            }
            by_pc.setdefault((rack["purpose"], cat), []).append(rack)
        groups = []
        for purpose in W.RACK_PURPOSE_ORDER:
            subs = []
            for cat in W.RACK_CATEGORY_ORDER:
                racks = by_pc.get((purpose, cat))
                if not racks:
                    continue
                racks.sort(key=lambda x: x["name"].lower())
                subs.append({"id": cat, "cn": W.RACK_CATEGORY_CN[cat],
                             "count": len(racks), "racks": racks})
            if subs:
                groups.append({"id": purpose, "cn": W.RACK_PURPOSE_CN[purpose],
                               "count": sum(s["count"] for s in subs), "subs": subs})
        self._rack_lib = {"total": len(paths), "groups": groups}
        return self._rack_lib

    def ammo_detail(self, blk):
        """单份武器 blk 的完整明细（「弹药 / 弹道对比器」用，**严格只读**）。

        复用 _weapon_detail：炮的每条弹链 + 每发弹的 bullet_info（mass/speed/caliber/Cx/
        explosiveType/explosiveMass/hitpower/kinetic 德马尔系数）+ 钢针 dart（LO 参数与穿深）。
        再补两样对比器需要的只读信息：
          * projectile：{bulletType: {normalizationPreset, slopeEffectPreset, ricochetPreset}}
          * users / userCount：用这份武器的载具名（wpcost 反查；导弹/炸弹/鱼雷有，钢炮弹没有）
        不写任何数据、不产生 change kind。
        """
        d = self._weapon_detail(blk)
        bts = set()
        for b in d.get("belts") or []:
            for bl in b.get("bullets") or []:
                if bl.get("bulletType"):
                    bts.add(bl["bulletType"])
        for key in ("rocket", "bomb"):
            node = d.get(key)
            if isinstance(node, dict) and node.get("bulletType"):
                bts.add(node["bulletType"])
        d["projectile"] = {bt: self._proj_angles(bt) for bt in sorted(bts)}
        p = str(d.get("path") or "")
        stem = p.rsplit("/", 1)[-1][:-4].lower() if p.lower().endswith(".blk") else ""
        users = sorted(self._ammo_users.get(stem) or [])
        d["users"] = [self.unit_name(u) for u in users[:12]]
        d["userCount"] = len(users)
        return d

    def _flag_codes_all(self):
        """归档 images/flags/unit_tooltip/*.avif 里的全部国旗 code（只读 + 缓存）。

        返回小写 code（不含 country_ 前缀，如 "usa" / "germany_empire" / "russia"），
        按字母序排；主国家 10 面的判断在 flag_names() 里做。
        """
        with self.lock:
            if self._flag_all is not None:
                return self._flag_all
            codes = []
            try:
                pre = self.FLAG_DIR.lower()
                for p in self._images_pkg().paths():
                    low = p.lower()
                    if not low.startswith(pre) or not low.endswith(".avif"):
                        continue
                    stem = p[len(self.FLAG_DIR):-len(".avif")]
                    if stem.lower().startswith("country_"):
                        stem = stem[len("country_"):]
                    stem = stem.lower()
                    if self.FLAG_CODE_RE.match(stem):
                        codes.append(stem)
            except Exception as e:
                note(f"国旗目录扫描失败：{e!r}")
            self._flag_all = sorted(set(codes))
            return self._flag_all

    def flag_names(self):
        """全部可用国旗清单（只读）：[{code,file,en,cn,main,group}]。

        名字取自 lang/menu_options.csv 的 `country_<code>` 行（第 2 列英文 / 第 11 列中文，
        即游戏里国旗下面显示的国家名）；语言表缺行时按 FLAG_CN_EXTRA / code 补。
        主国家 10 面排最前，其余按中文名排。
        """
        if self._flag_list is not None:
            return self._flag_list
        names = {}
        try:
            import csv as _csv
            import io as _io
            raw = self.lang.raw("lang/menu_options.csv").decode("utf-8-sig", "replace")
            for row in _csv.reader(_io.StringIO(raw), delimiter=";"):
                if not row:
                    continue
                k = (row[0] or "").strip().strip('"')
                if not k.startswith("country"):
                    continue
                if k.startswith("country_"):
                    code = k[len("country_"):]
                elif k.startswith("country/"):
                    code = k.split("/", 1)[1]
                else:
                    continue
                en = (row[1] if len(row) > 1 else "").replace("\u200b", "").replace("\u200c", "").strip()
                cn = (row[10] if len(row) > 10 else "").replace("\u200b", "").replace("\u200c", "").strip()
                code = code.strip().lower()
                if code and self.FLAG_CODE_RE.match(code) and (en or cn):
                    names.setdefault(code, {"en": en, "cn": cn})
        except Exception as e:
            note(f"国旗名单读取语言表失败：{e!r}")
        out = []
        for code in self._flag_codes_all():
            hit = names.get(code) or {}
            en = self.FLAG_EN_EXTRA.get(code) or hit.get("en") or code.replace("_", " ").title()
            cn = self.FLAG_CN_EXTRA.get(code) or hit.get("cn") or en
            out.append({
                "code": code,
                "file": "country_%s.avif" % code,
                "en": en,
                "cn": cn,
                "main": code in self.FLAG_CODES,
                "group": "主国家" if code in self.FLAG_CODES else "子国家 / 历史国旗",
            })
        order = {c: i for i, c in enumerate(self.FLAG_CODES)}
        out.sort(key=lambda r: (0 if r["main"] else 1, order.get(r["code"], 99), r["cn"]))
        self._flag_list = out
        return out

    def flag_bytes(self, code):
        """国旗 code → (图片字节, mime) 或 (None, 原因)。只读。

        优先读游戏归档原图 images/flags/unit_tooltip/country_<code>.avif（512×256 AVIF，
        即游戏里 uid 悬浮提示的国旗）；归档读不到时退回导出过的 PNG（data/ui_flags/）。

        code 既可以是 10 个主国家（usa / germany / …），也可以是归档里任意一面
        子国家 / 历史国旗（germany_empire / russia / rok …，共 86 面，见 flag_names()）。
        """
        c = str(code or "").strip().lower()
        if c.startswith("country_"):
            c = c[len("country_"):]
        if not self.FLAG_CODE_RE.match(c):
            return None, "unknown flag: " + c
        if c not in self.FLAG_CODES and c not in self._flag_codes_all():
            return None, "unknown flag: " + c
        try:
            data = self._images_pkg().member_bytes(
                "images/flags/unit_tooltip/country_%s.avif" % c)
            if data:
                return data, "image/avif"
        except Exception as e:
            note(f"国旗读取失败（{c}）：{e!r}")
        if c in self.FLAG_CODES:
            f = ROOT.parent / "data" / "ui_flags" / ("country_%s.png" % c)
            try:
                if f.is_file():
                    return f.read_bytes(), "image/png"
            except Exception:
                pass
        return None, "no flag file: " + c

    def country_bg_bytes(self, code):
        """国家 code → (背景图字节, mime, 实际用的是哪一个) 或 (None, 原因, "")。只读。"""
        c = str(code or "").strip().lower()
        if c not in self.FLAG_CODES:
            return None, "unknown country: " + c, ""
        pkg = self._images_pkg()
        for tpl in self.COUNTRY_BG_MEMBERS:
            rel = tpl % c
            try:
                if not pkg.resolve(rel):
                    continue
                data = pkg.member_bytes(rel)
                if data:
                    return data, "image/avif", rel
            except Exception:
                continue
        # 归档里都没有 → 退回导出过的 PNG（data/ui_flags/banner_*.png）
        for name in ("banner_new_rank_%s.png" % c, "banner_first_battle_%s.png" % c):
            f = ROOT.parent / "data" / "ui_flags" / name
            try:
                if f.is_file():
                    return f.read_bytes(), "image/png", name
            except Exception:
                continue
        return None, "no country bg: " + c, ""

    def ammoicon_bytes(self, name, sub=""):
        """弹药 bulletType（如 ac_shell_tank / ap_ball_M2，可带 sub=ap）→ (图片字节, mime)。只读。

        解析顺序：精确 gameuiskin/<bulletType>.avif → 按子类型 <sub>_tank.avif → ac_shell_tank.avif。
        全部从游戏归档读，不写任何数据。
        """
        n = str(name or "").strip().lower().replace("-", "_")
        if n.startswith("gameuiskin/"):
            n = n[len("gameuiskin/"):]
        if n.endswith(".avif"):
            n = n[:-5]
        s = str(sub or "").strip().lower()
        memo = self.__dict__.setdefault("_ammoicon_memo", {})
        ck = n + "|" + s
        if ck in memo:
            return memo[ck]
        try:
            pkg = self._atlases_pkg()
            for rel in self._ammo_icon_candidates(n, s):
                try:
                    if not pkg.resolve(rel):
                        continue
                    data = pkg.member_bytes(rel)
                    if data:
                        memo[ck] = (data, "image/avif")
                        if len(memo) > 3000:
                            memo.clear()
                        return memo[ck]
                except Exception:
                    continue
        except Exception as e:
            note(f"弹药图标读取失败（{n}）：{e!r}")
        return None, "no ammo icon: " + n

    def _ammo_icon_candidates(self, n, sub):
        out = []
        if n and self.AMMO_ICON_RE.match(n):
            out.append("gameuiskin/%s.avif" % n)
            # 精确名不行：按 _ 前缀逐级退化（apcbc_solid_medium_caliber_tank → apcbc_tank …）
            parts = n.split("_")
            for i in range(len(parts) - 1, 0, -1):
                stem = "_".join(parts[:i])
                if stem in self.AMMO_SUB_ICON:
                    out.append("gameuiskin/%s.avif" % self.AMMO_SUB_ICON[stem])
        if sub and self.AMMO_ICON_RE.match(sub) and sub in self.AMMO_SUB_ICON:
            out.append("gameuiskin/%s.avif" % self.AMMO_SUB_ICON[sub])
        out.append(self.AMMO_ICON_FALLBACK)
        seen, uniq = set(), []
        for rel in out:
            if rel not in seen:
                seen.add(rel)
                uniq.append(rel)
        return uniq

    def _custom_ammo_options(self, custom_map, items):
        """custom_presets 的 {预设名: {wpcost弹药key: 数量}} → 带图标/中文名的扁平列表。

        wpcost 的弹药 key 形如 `bombguns_us_500lb_gbu_54b` / `containers_lau_131a_hydra_70_m247_x3`，
        去掉第一个 `_` 前的前缀后通常等于弹药 blk 的文件名（`us_500lb_gbu_54b.blk`）。
        能匹配上本挂点的 items 就复用它的 icon / cnName；匹配不上退回 weapon_cn + 按前缀猜类别图标。
        前端「添加挂载」列表靠这份富信息画图标卡片（裸 key 画不出图）。
        """
        from names import weapon_cn
        CAT = {"bombguns": "bomb", "rocketguns": "rocket", "containers": "container",
               "torpedoes": "torpedo", "drop": "drop_tank", "weapons": "gun",
               "equipment": "container", "payloadguns": "bomb", "mines": "bomb"}
        by_name = {}
        for it in (items or []):
            if not isinstance(it, dict):
                continue
            nm = str(it.get("name") or "").lower()
            if nm:
                by_name.setdefault(nm, it)
            blk = str(it.get("blk") or "")
            if blk.lower().endswith(".blk"):
                by_name.setdefault(blk.rsplit("/", 1)[-1][:-4].lower(), it)
        out = []
        for pn, ammo in (custom_map or {}).items():
            for ak, cnt in (ammo or {}).items():
                ak = str(ak)
                prefix = ak.split("_", 1)[0].lower() if "_" in ak else ""
                bare = ak.split("_", 1)[1] if "_" in ak else ak
                hit = by_name.get(bare.lower())
                if hit:
                    out.append({"preset": str(pn), "ammo": ak, "count": cnt,
                                "blk": hit.get("blk") or "",
                                "icon": hit.get("icon") or "",
                                "cnName": hit.get("cnName") or weapon_cn(ak) or bare,
                                "categoryCn": hit.get("categoryCn") or ""})
                else:
                    cat = CAT.get(prefix, "")
                    out.append({"preset": str(pn), "ammo": ak, "count": cnt,
                                "blk": "", "icon": self.icon_category_icon(cat) if cat else "",
                                "cnName": weapon_cn(ak) or bare, "categoryCn": ""})
        return out

    # ---------------- 弹种「本车有没有」映射（belt id ↔ 改装键）
    def _ammo_def_map(self):
        """读 char:config/modifications.blk，建两份映射（首次调用缓存，只读）：
          belt2keys: belt id → [modKey, ...]（靠 effects/additiveBulletMod 回指，**不是键名相等**）
          key2def:   modKey → 定义
        反例：T-34 1941 的弹链叫 76mm_ussr_AP_1942，改装键却叫 76mm_AP_1942，键名不相等；
        老代码按键名相等判断会把「本车其实有」的弹种误判成本车没有。
        """
        if self._ammo_defs_cache is not None:
            return self._ammo_defs_cache
        belt2keys, key2def = {}, {}
        try:
            mods = self.char.load(W.MODS)
            mt = W.first(mods, "modifications")
            if isinstance(mt, dict):
                for k in mt.keys():
                    kk = str(k)
                    d = W.first(mt, kk)
                    if not isinstance(d, dict):
                        continue
                    eff = W.first(d, "effects")
                    if not isinstance(eff, dict):
                        continue
                    if W.first(eff, "additiveBulletMod") is None:
                        continue
                    bid = W.gvt(eff, "additiveBulletMod")
                    if not bid:
                        continue
                    belt2keys.setdefault(bid, []).append(kk)
                    key2def[kk] = d
        except Exception as e:
            note(f"读弹种定义失败: {e!r}")
        self._ammo_defs_cache = {"belt2keys": belt2keys, "key2def": key2def}
        return self._ammo_defs_cache

    def _ammo_donor_map(self):
        """modKey → 第一台真的装了它的载具 wpcost 键（深拷贝源）；只扫 wpcost，惰性一次。"""
        if self._ammo_donors is not None:
            return self._ammo_donors
        donors = {}
        try:
            wc = self.char.load(W.WPC)
            keys = set(self._ammo_def_map()["key2def"].keys())
            for uk in wc.keys():
                u = W.first(wc, uk)
                if not isinstance(u, dict):
                    continue
                m = W.first(u, "modifications")
                if not isinstance(m, dict):
                    continue
                for k in m.keys():
                    kk = str(k)
                    if kk in keys and kk not in donors:
                        if isinstance(W.first(m, kk), dict):
                            donors[kk] = str(uk)
        except Exception as e:
            note(f"扫描弹种母车失败: {e!r}")
        self._ammo_donors = donors
        return donors

    def _ammo_fallback_max(self, m, key2def):
        """同车已有弹种条目的 maxCount（当从空模板合成时拿来当备弹上限）。"""
        if isinstance(m, dict):
            for k in m.keys():
                if str(k) not in key2def:
                    continue
                e = W.first(m, k)
                if isinstance(e, dict):
                    mx = W.gv(e, "maxCount")
                    if mx:
                        try:
                            return int(mx)
                        except Exception:
                            pass
        return None

    def ammo_page(self, unit):
        kind, rel = self.unit_rel(unit)
        if not rel:
            raise KeyError(f"找不到载具 {unit}")
        t = self.aces.load(rel)
        wpns = W.weapons_of_unit(t, self.aces)
        # 同一份炮文件可能被多个挂点共用（一架飞机 4 门 MK108）→ 按 blk 合并
        out, byblk = [], {}
        for w in wpns:
            key = (w["blk"] or "").lower() or f"#{w['i']}"
            g = byblk.get(key)
            if g is None:
                g = {"blk": w["blk"], "path": None, "exists": False, "mounts": [],
                     "stats": {}, "belts": [], "rocket": None,
                     "category": "other", "categoryCn": W.WEAPON_CATEGORY_CN["other"],
                     "error": None}
                byblk[key] = g
                out.append(g)
            g["mounts"].append({"i": w["i"], "source": w["source"],
                                "bullets": w["bullets"], "preset": w["preset"],
                                "slotIndex": w["slotIndex"], "tier": w["tier"],
                                "external": w["external"], "separate": w["separate"],
                                "order": w["order"], "dropSpeed": w["dropSpeed"]})
        _ov_info = self._bullet_override_info(t)          # 改装件 effects 里的携弹量覆写清单
        _enabled_mods = self._enabled_mods_of(unit)       # None = 读不到存档
        for g in out:
            d = self._weapon_detail(g["blk"])
            mounts = g["mounts"]
            g.update(d)
            g["mounts"] = mounts
            # 载具级携弹量（坦克「总弹量」）：commonWeapons/Weapon/bullets，按挂点收集。
            # 炮文件里的 stats.bullets 是 weapon.bullets —— 地面炮普遍是 -1（占位），
            # 不能当作「这辆车能带几发」（旧版界面就把它当成了携弹量，玩家反馈改不了）。
            vb = [m.get("bullets") for m in mounts]
            g["vehicleBullets"] = next((x for x in vb if x is not None), None)
            g["vehicleBulletsAll"] = vb
            # 「生效携弹量」= 顶层 bullets 再套用**已启用**改装件 effects 的覆写（虎王 smoke=70 就是这类）
            _blk_l = str(g.get("blk") or "").replace("\\", "/").lower()
            _ovs = []
            for o in _ov_info:
                if str(o["blk"] or "").replace("\\", "/").lower() != _blk_l:
                    continue
                _ovs.append({"mod": o["mod"],
                             "bullets": W.num_plain(o["bullets"]),
                             "enabled": (_enabled_mods is None or o["mod"] in _enabled_mods)})
            g["bulletOverrides"] = _ovs
            _eff = g["vehicleBullets"]
            _by = None
            for o in _ovs:
                if o["enabled"]:
                    _eff = o["bullets"]
                    _by = o["mod"]
            if len(mounts) > 1:
                # 同一炮文件被多个挂点共用（左右机枪等，trigger 不同、bullets 可能不同）：
                # 卡片级「生效携弹」无法唯一表示 → 只列覆写清单，不当成单个数值显示
                g["effectiveBullets"] = None
                g["effectiveOverriddenBy"] = None
            else:
                g["effectiveBullets"] = _eff
                g["effectiveOverriddenBy"] = _by
            # 射速/装填同样会被 effects 覆写（smoke 快照 shotFreq=0.1334）
            _sf_path = "commonWeapons/Weapon{blk=%s}/shotFreq" % (g.get("blk") or "")
            try:
                g["effectiveShotFreq"] = self.effective(t, unit, _sf_path)
                g["shotFreqOverrides"] = self.overrides_of(t, unit, _sf_path)
            except Exception:
                g["effectiveShotFreq"] = None
                g["shotFreqOverrides"] = []
        wkey = self.wpcost_key(unit)
        mods, wpreset = {}, {}
        custom = {}
        if wkey:
            try:
                wc = self.char.load(W.WPC)
                node = W.first(wc, wkey)
                m = W.first(node, "modifications")
                if isinstance(m, dict):
                    for k in m.keys():
                        e = W.first(m, k)
                        if not isinstance(e, dict):
                            continue
                        mods[str(k)] = {
                            "ammoCount": W.num_plain(W.gv(e, "ammoCount")),
                            "maxCount": W.num_plain(W.gv(e, "maxCount")),
                            "modeCount": W.num_plain(W.gv(e, "modeCount")),
                            "tier": W.num_plain(W.gv(e, "tier")),
                            "group": W.gvt(e, "group"),
                            "reqModification": W.gvt(e, "reqModification"),
                        }
                ws = W.first(node, "weapons")
                if isinstance(ws, dict):
                    for k in ws.keys():
                        e = W.first(ws, k)
                        if not isinstance(e, dict):
                            continue
                        sumw = W.first(e, "sum_weapons")
                        wpreset[str(k)] = {
                            "weaponmask": W.num_plain(W.gv(e, "weaponmask")),
                            "sum_weapons": {str(kk): W.num_plain(W.gv(sumw, kk))
                                            for kk in sumw.keys()} if isinstance(sumw, dict) else {},
                        }
                custom = self._custom_presets(node)
            except Exception as e:
                note(f"读 wpcost 失败 {unit}: {e!r}")
        # 把弹链和 wpcost 弹药条目对起来：靠 config/modifications.blk 的
        # effects/additiveBulletMod 从 belt id 反查改装键（**不能按键名相等**，见 _ammo_def_map）。
        dmap = self._ammo_def_map()
        belt2keys = dmap["belt2keys"]
        unlocks = set(self._load_ammo_unlocks().get(str(unit), []))
        for w in out:
            for b in w["belts"]:
                keys = belt2keys.get(str(b["id"]), [])
                mk = next((k for k in keys if k in mods), (keys[0] if keys else None))
                if not keys and str(b["id"]) in mods:      # 兜底：键名相等（极端情况）
                    mk = str(b["id"])
                b["modKey"] = mk
                b["mod"] = mods.get(mk) if mk else None
                b["registered"] = bool(mk and mk in mods)
                b["canAdd"] = bool(keys)                   # 有游戏定义才谈得上「加入」
                b["addedByTool"] = bool(mk and mk in unlocks)
        cannons = [w for w in out
                   if not any(m.get("external") for m in w["mounts"])
                   and not W.is_countermeasure_blk(w["blk"] or "")]
        countermeasures = self._countermeasures(t) if kind == "air" else []
        hardpoints = self._hardpoints(unit, t, custom)
        # 钢针清单（给「钢针修改器」区块）：只收 damage/kinetic 带 lanzOdermatt* 的弹。
        # weight = 写回时 bullet 节点的路径（默认弹链 'bullet'，具名 section '弹链名/bullet'），
        # 同时带上 blk/belt/index 让写回不依赖路径字符串（多弹位的炮也能定位）。
        # **active 是关键**：共享炮文件里常有多条**同名**钢针弹链（如 ZTZ99A 的
        # 125mm_china_APDS_FS 与 USSR_APDS_FS 都叫 125mm_125_1），只有 wpcost/config/modifications
        # 登记过的那条才会进游戏弹药列表；改没登记的那条 = 改了不生效（玩家反馈的根因）。
        darts = []
        for w in out:
            for b in w["belts"]:
                for bl in b["bullets"]:
                    if not bl.get("dart"):
                        continue
                    active = bool(b["kind"] == "default" or b.get("registered"))
                    darts.append({
                        "unit": unit, "name": self.unit_name(unit),
                        "blk": w["path"] or w["blk"], "belt": b["id"], "kind": b["kind"],
                        "index": bl["i"], "weight": "bullet" if b["kind"] == "default"
                                  else f"{b['id']}/bullet",
                        "bulletName": bl["bulletName"], "bulletType": bl["bulletType"],
                        "registered": bool(b.get("registered")), "modKey": b.get("modKey"),
                        "canAdd": bool(b.get("canAdd")), "active": active,
                        **bl["dart"],
                    })
        return {"unit": unit, "name": self.unit_name(unit), "kind": kind, "blk": rel,
                "weapons": out, "cannons": cannons, "hardpoints": hardpoints,
                "countermeasures": countermeasures, "darts": darts,
                "stowages": self._stowage_summary(t),
                "dartLimits": LO_LIMITS,
                "wpcostKey": wkey, "mods": mods, "weaponPresets": wpreset,
                "enabledModsKnown": _enabled_mods is not None,
                "effectMods": sorted({o["mod"] for o in _ov_info}),
                "lang": {"file": W.LANG_WEAPONRY}}

    def _unit_is_heli(self, unit):
        """直升机判定（与设备/电子页一致：air 之外再看 blk 里有没有 helicopter 块）。"""
        try:
            kind, rel = self.unit_rel(str(unit))
            if kind == "helicopter":
                return True
            t = self.aces.load(rel) if rel else None
            return bool(t is not None and any(str(k) == "helicopter" for k in t.keys()))
        except Exception:
            return False

    def _air_cm_catalog(self):
        """gamedata/counterMeasures/*.blk → {ecm:[{stem,name,fields}], ircm:[...]}（懒建）。"""
        if self._air_cm_meta is None:
            with self.lock:
                if self._air_cm_meta is None:
                    meta = {}
                    for p in self.aces.paths():
                        low = p.lower()
                        if not (low.startswith("gamedata/countermeasures/") and low.endswith(".blk")):
                            continue
                        stem = p.rsplit("/", 1)[-1][:-4]
                        try:
                            t = self.aces.load(p)
                            meta[stem.lower()] = {"stem": stem,
                                                  "type": (W.gvt(t, "type") or "").lower(),
                                                  "name": W.gvt(t, "nameLocId") or stem,
                                                  "fields": W.cm_kit_fields(t)}
                        except Exception:
                            continue
                    self._air_cm_meta = meta

        def items(ty):
            out = [{"stem": m["stem"], "name": m["name"], "fields": m.get("fields") or []}
                   for m in self._air_cm_meta.values() if m["type"] == ty]
            out.sort(key=lambda x: x["stem"].lower())
            return out
        return {"ecm": items("ecm"), "ircm": items("ircm")}

    def _unit_original_src(self, unit, rel=None):
        """在**所有**还原数据源里找到该载具的原版 blk。

        返回 (label, Path, Package, 成员路径) 或 None（= mod 新增载具，两边都没有）。
        逐个源查，保证「原版备份里没有、client-base 里有」的较新载具也能还原。
        """
        if rel is None:
            _kind, rel = self.unit_rel(unit)
        if not rel:
            return None
        for label, path, pkg in self._restore_pkgs_all():
            hit = pkg.find(rel) or pkg.resolve(rel)
            if hit:
                return (label, path, pkg, hit)
        return None

    # ---------------- 挂载行（wpcost）自检 / 旧数据修复
    def _ammo_node_of_tree(self, tree, depth=0):
        """已加载的武器树 → 真正的弹药节点（bomb/rocket/torpedo）+ 所属树。

        覆盖的武器树形态（容器引用千奇百怪，逐个实测补全）：
          * 顶层 bomb / rocket / torpedo（普通炸弹/导弹/火箭/鱼雷）；
          * bullet[0].rocket（干扰物发射器 countermeasure_*.blk：火箭块嵌在 bullet 子块里）；
          * container：`container:b=true` + `blk` 引用 → 递归解引用（最多 4 层防环）；
          * weaponPresets/*.blk：里面是 Weapon{blk,…} 列表 → 取第一个 blk 再递归。
        解不出返回 (None, tree)。
        """
        if not isinstance(tree, dict):
            return None, tree
        node = W.rocket_of(tree)
        if not isinstance(node, dict):
            node = W.first(tree, "bomb")
        if not isinstance(node, dict):
            node = W.first(tree, "torpedo")
        if isinstance(node, dict):
            return node, tree
        # 干扰物/炮：火箭块嵌在 bullet[0..n].rocket
        for b in W.all_of(tree, "bullet"):
            if isinstance(b, dict):
                rn = W.rocket_of(b)
                if isinstance(rn, dict):
                    return rn, b
        if depth < 4:
            # 容器：按 blk 引用递归
            if bool(W.gv(tree, "container")):
                ref = W.gvt(tree, "blk") or ""
                if ref:
                    nxt = self.aces.resolve(ref)
                    if nxt:
                        try:
                            return self._ammo_node_of_tree(self.aces.load(nxt), depth + 1)
                        except Exception:
                            pass
            # weaponPresets 预设文件：取第一个 Weapon.blk 再递归
            for w in W.all_of(tree, "Weapon"):
                if not isinstance(w, dict):
                    continue
                wb = W.gvt(w, "blk") or ""
                if not wb:
                    continue
                nxt = self.aces.resolve(wb)
                if nxt:
                    try:
                        return self._ammo_node_of_tree(self.aces.load(nxt), depth + 1)
                    except Exception:
                        continue
        return None, tree

    def _ensure_catalog_unit(self, unit_node):
        """给 catalog 里的 unit 条目补齐后端必需字段，返回补上的字段名列表。"""
        fixed = []
        if not isinstance(unit_node, dict):
            return fixed
        for k in self._CATALOG_UNIT_DEFAULTS:
            if k not in unit_node or unit_node[k] is None:
                unit_node[k] = (dict(self._CATALOG_UNIT_DEFAULT_VALUES[k])
                                if isinstance(self._CATALOG_UNIT_DEFAULT_VALUES[k], dict)
                                else self._CATALOG_UNIT_DEFAULT_VALUES[k])
                fixed.append(k)
            elif k == "modules" and not isinstance(unit_node[k], dict):
                unit_node[k] = {}
                fixed.append(k)
            elif k == "tierRequiredPurchases" and not isinstance(unit_node[k], dict):
                unit_node[k] = {}
                fixed.append(k)
        return fixed

    def catalog_audit(self):
        """诊断：catalog 里缺 fullModsIncluded/tierRequiredPurchases/modules 的 unit。"""
        try:
            cat = json.loads((self._tool_data_dir() / "modification-catalog.json").read_text(
                encoding="utf-8-sig"))
        except Exception as e:
            return {"error": "读 modification-catalog.json 失败：%r" % (e,)}
        units = cat.get("units") or {}
        bad = []
        for u, node in units.items():
            miss = [k for k in self._CATALOG_UNIT_DEFAULTS
                    if not isinstance(node, dict) or k not in node or node[k] is None]
            if miss:
                bad.append({"unit": str(u), "missing": miss})
        return {"units": len(units), "broken": len(bad), "items": bad[:200],
                "note": "缺 fullModsIncluded 会让 backend/modifications.py sync_units() KeyError → 登录崩"}

    def _canon_unit(self, unit):
        """把 unit id 规范成游戏原目录里的大小写（混合大小写），避免造出重复 key。"""
        u = str(unit or "")
        try:
            for it in (self.units or []):
                try:
                    if str(it.get("id", "")).lower() == u.lower():
                        return str(it["id"])
                except Exception:
                    continue
        except Exception:
            pass
        return u

    # ---------------- 武器链完整性校验（J-35 教训：挂载是「全有或全无」）
    def _unit_emitters(self, unit_tree):
        """该机现有预设里所有「真实在用」的 emitter（模型挂点节点名，小写集合）。

        这些 emitter 都是游戏当前能渲染的行用过的 → 一定存在于模型节点里。
        用它做兜底校验：读不到模型骨架时，仍能证明 emitter 不是凭空编的。
        """
        out = set()
        for slot in W.all_of(W.first(unit_tree, "WeaponSlots"), "WeaponSlot"):
            if not isinstance(slot, dict):
                continue
            for pr in W.all_of(slot, "WeaponPreset"):
                if not isinstance(pr, dict):
                    continue
                for w in W.all_of(pr, "Weapon"):
                    if not isinstance(w, dict):
                        continue
                    em = (W.gvt(w, "emitter") or "").strip()
                    if em:
                        out.add(em.lower())
        wps = W.first(unit_tree, "weapon_presets")
        for p in W.all_of(wps, "preset"):
            if not isinstance(p, dict):
                continue
            pb = W.gvt(p, "blk")
            if not pb:
                continue
            try:
                prel = self.aces.resolve(pb)
                ptree = self.aces.load(prel) if prel else None
            except Exception:
                ptree = None
            if not isinstance(ptree, dict):
                continue
            for w in W.all_of(ptree, "Weapon"):
                if isinstance(w, dict):
                    em = (W.gvt(w, "emitter") or "").strip()
                    if em:
                        out.add(em.lower())
        return out

    def ammo_chain_diagnose(self, unit):
        """诊断：本车自制弹药在「炮文件 → 孪生 → 本车 wpcost → 后端 catalog → lang」这条链上缺哪一环。

        用户报「局内不显示自制弹药/弹链」时用它定位（返回每发自制弹的逐环状态）。
        """
        import re as _re
        out = {"unit": unit, "items": [], "notes": []}
        try:
            rel, t = self._unit_tree(unit)
        except Exception as e:
            return {"error": "找不到载具：%r" % (e,)}
        # 1) 收集本车武器文件里所有 *_user\d* 弹（含弹链 section / 顶层 bullet）
        gun_rels = []
        try:
            cw = W.first(t, "commonWeapons")
            for w in (W.all_of(cw, "Weapon") if isinstance(cw, dict) else []):
                b = W.gvt(w, "blk")
                if b:
                    r = self.aces.resolve(str(b))
                    if r:
                        gun_rels.append(r)
        except Exception:
            pass
        if not gun_rels:
            out["notes"].append("该车遍历不到 commonWeapons/Weapon/blk（飞机/挂载请用挂载页诊断）")
        # 2) wpcost 已登记条目
        wm = {}
        try:
            wc = self.char.load(W.WPC)
            wm = W.first(W.first(wc, self.wpcost_key(unit)), "modifications") or {}
        except Exception:
            pass
        # 3) 后端 catalog modules
        cat_mods = {}
        try:
            cat = json.loads((self._tool_data_dir() / "modification-catalog.json").read_text(
                encoding="utf-8-sig"))
            cat_mods = (((cat.get("units") or {}).get(self._canon_unit(unit)) or {}).get("modules") or {})
        except Exception:
            pass
        # 4) lang 行（粗略包含匹配）
        lang_txt = ""
        try:
            rows, _bom = W.lang_rows(self.lang, "lang/units_weaponry.csv")
            lang_txt = "\n".join(rows)
        except Exception:
            pass
        seen = set()
        for gr in gun_rels:
            try:
                gt = self.aces.load(gr)
            except Exception:
                continue
            for belt in W.gun_belts(gt):
                for bn in belt["bullets"]:
                    if not isinstance(bn, dict):
                        continue
                    name = str(W.gvt(bn, "bulletName") or "")
                    if not name or not _re.search(r"_user\d*$", name.lower()):
                        continue
                    if name in seen:
                        continue
                    seen.add(name)
                    tw = self._twin_weapon_rels(gr) or []
                    tw_ok = []
                    for tr in tw:
                        try:
                            tt = self.aces.load(tr)
                            ok = any(str(W.gvt(x, "bulletName") or "") == name
                                     for bb in W.gun_belts(tt) for x in bb["bullets"]
                                     if isinstance(x, dict))
                            tw_ok.append({"blk": tr, "has": bool(ok)})
                        except Exception:
                            tw_ok.append({"blk": tr, "has": None})
                    out["items"].append({
                        "bulletName": name, "gun": gr, "belt": belt["id"],
                        "inWpcost": bool(W.first(wm, name) is not None),
                        "inCatalog": bool(str(name).lower() in {str(k).lower() for k in cat_mods}),
                        "inLang": name in lang_txt or name.rsplit("_user", 1)[0] in lang_txt,
                        "twins": tw_ok,
                        "missing": [k for k, v in (
                            ("wpcost", bool(W.first(wm, name) is not None)),
                            ("catalog", bool(str(name).lower() in {str(k).lower() for k in cat_mods})),
                            ("lang", name in lang_txt or name.rsplit("_user", 1)[0] in lang_txt),
                        ) if not v],
                    })
        if not out["items"]:
            out["notes"].append("本车炮文件里没有 *_user 自制弹（可能还没加，或加在别的车共用的炮文件里）")
        out["note"] = ("missing 里列的任何一环都会让游戏里不显示/选不到这发弹："
                       "wpcost=游戏改装/弹药页看不到；catalog=离线后端不认；lang=名字/图标缺失。"
                       "修：POST /api/modification-sync/repair {unit} 会补 catalog/研究-拥有，"
                       "wpcost/lang 需重新点一次加弹或在「弹药」页登记。")
        return out

    def _register_ammo(self, unit, src_mod, new_mod, label, short=None, tier=0):
        """把新弹种 / 新弹链登记进游戏，否则「游戏里根本看不到」：

          ① char:wpcost/<unit>/modifications/<new>：深拷贝源弹药条目 → 删前置(reqModification)
             → tier=0（免费档）→ 经济字段归零；
          ② char:config/modifications.blk/<new>：深拷贝源定义 → effects.additiveBulletMod = 新 id
             （游戏靠它把改装件和弹种/弹链对上）；
          ③ lang：复制一条真实译文行（modification/<new>），中文名用 label；
          ④ _ammo_unlocks.json 记账：以后删弹只允许删这里记过的。

        源条目解析顺序：给定键 → belt2keys 反查（弹链 id 与改装键名经常不相等，如
        76mm_ussr_AP_1942 ↔ 76mm_AP_1942）→ 同车任意一个弹药改装条目。
        """
        wkey = self.wpcost_key(unit)
        if not wkey:
            raise KeyError("wpcost 里没有这台载具，不能注册弹药")
        wc = self.char.load(W.WPC)
        u = W.first(wc, wkey)
        m = W.first(u, "modifications")
        if not isinstance(m, dict):
            raise KeyError("wpcost 里没有 modifications 节点")
        dmap = self._ammo_def_map()
        cands = [str(src_mod)] + [str(x) for x in (dmap["belt2keys"].get(str(src_mod)) or [])]
        src_key, src = None, None
        for k in cands:
            if not k:
                continue
            node = W.first(m, k)
            if isinstance(node, dict):
                src_key, src = k, node
                break
        if src is None:                      # 退路：借同车任意一个弹药改装条目
            for k in m.keys():
                kk = str(k)
                if kk in dmap["key2def"] and isinstance(W.first(m, k), dict):
                    src_key, src = kk, W.first(m, k)
                    break
        if src is None:
            raise KeyError(f"wpcost 里没有可复制的弹药条目（源 {src_mod}）")

        entry = W.copy.deepcopy(src)
        try:
            entry.pop(Name.of("reqModification"), None)      # 无前置（免费）
        except Exception:
            pass
        try:
            W.set_int(entry, "tier", int(tier))
        except Exception:
            pass
        for f in ("reqExp", "trainCost", "train2Cost", "train3Cost_exp", "costGold"):
            try:
                W.set_int(entry, f, 0)
            except Exception:
                pass
        # ★玩家反馈「新建弹药数量 0、游戏里无法购买」的根因（知识库 docs/经验/新建弹药链路.md §11）：
        # 后端补弹/购买报价在 backend/modifications.py::_supply_quote 里 `if price<=0: continue`
        # → 把 value 清零 = 这发弹永远不进补给清单（0 发、点不了购买）。
        # 所以 value 保留源条目的真实单价（源是 0 时给个 10 SL 的象征价），并补齐购买所需的
        # ammoCount / maxCount / bulletsIconParam / validIfBought（缺了游戏侧也是 0 发）。
        try:
            _src_value = int(W.num_plain(W.gv(src, "value")) or 0)
            W.set_int(entry, "value", _src_value if _src_value > 0 else 10)
        except Exception:
            try:
                W.set_int(entry, "value", 10)
            except Exception:
                pass
        try:
            if W.gv(entry, "ammoCount") is None:
                W.set_int(entry, "ammoCount", int(W.num_plain(W.gv(src, "ammoCount")) or 1) or 1)
        except Exception:
            pass
        try:
            if W.gv(entry, "maxCount") is None:
                _m = int(W.num_plain(W.gv(src, "maxCount")) or 0)
                W.set_int(entry, "maxCount", _m if _m > 0 else 60)
        except Exception:
            pass
        try:
            if W.gv(entry, "bulletsIconParam") is None and W.gv(src, "bulletsIconParam") is not None:
                W.set_int(entry, "bulletsIconParam", int(W.num_plain(W.gv(src, "bulletsIconParam")) or 0))
        except Exception:
            pass
        try:
            if W.gv(entry, "validIfBought") is None:
                W.set_bool(entry, "validIfBought", True)
        except Exception:
            pass
        m[Name.of(new_mod)] = [entry]
        self.char.put(W.WPC, wc)

        # ② config/modifications.blk 定义
        mods_ok = False
        srcm = None
        try:
            mods = self.char.load(W.MODS)
            mt = W.first(mods, "modifications")
            for k in ([src_key] if src_key else []) + cands:
                if k and isinstance(W.first(mt, k), dict):
                    srcm = W.first(mt, k)
                    break
            if isinstance(srcm, dict):
                nm = W.copy.deepcopy(srcm)
                eff = W.first(nm, "effects")
                if isinstance(eff, dict):
                    W.set_str(eff, "additiveBulletMod", new_mod)
                mt[Name.of(new_mod)] = [nm]
                self.char.put(W.MODS, mods)
                mods_ok = True
        except Exception as e:
            note(f"新弹种 {new_mod} 写 modifications.blk 失败：{e!r}")

        # ③ lang
        lang = None
        try:
            lang = W.lang_add_key(self.lang, src_key or str(src_mod), new_mod,
                                  label_cn=label or new_mod,
                                  short_cn=(short or label or new_mod),
                                  prefer="modification/")
        except Exception as e:
            note(f"新弹种 {new_mod} 补 lang 失败：{e!r}")

        # ④ 记账（删弹只允许删这里记过的）
        try:
            d = self._load_ammo_unlocks()
            arr = d.setdefault(str(unit), [])
            if str(new_mod) not in arr:
                arr.append(str(new_mod))
            self._save_ammo_unlocks(d)
        except Exception:
            pass
        return {"wpcostKey": wkey, "srcMod": src_key, "modsBlk": mods_ok,
                "tier": int(tier), "lang": lang}

    def _unit_index(self):
        """载具 id / blk 路径 → unit（明细里标「所属载具」用）。"""
        if self._unit_by_id is None or self._unit_by_blk is None:
            by_id, by_blk = {}, {}
            for u in self.units or []:
                uid = str(u.get("id") or "").lower()
                if uid:
                    by_id.setdefault(uid, u)
                blk = str(u.get("blk") or "").lower()
                if blk:
                    by_blk.setdefault(blk, u)
            self._unit_by_id, self._unit_by_blk = by_id, by_blk
        return self._unit_by_id, self._unit_by_blk
