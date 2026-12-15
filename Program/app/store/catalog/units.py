# -*- coding: utf-8 -*-
"""app/store/catalog/units.py —— R3b 机械拆分（方法体逐字符未改）。"""

from ...core import (
    AMMO_USER_RE, BC, BOMB_FLAG_CN, BOMB_FLAG_ORDER, CACHE_VER, COUNTRY_CN, COUNTRY_ORDER, ITEM_VER,
    LO_LIMITS, MEMBER_VER, N, Name, ROOT, SHOP_GROUP_ORDER, SYNC, TOOL_DIR, W, _archive_fp,
    _archive_readable, _bomb_category, _bomb_class, _cache_load, _cache_load_any, _cache_save,
    _disambiguate_unit_names, _gun_shell_records, _is_edited, _is_new_unit, _load_catalog,
    _parse_guns_parallel, _stat_sig, _unittag_country, _variants_sig, ammo_country,
    check_game_running, country_of, hashlib, is_junk_unit, is_placeholder_unit, json, note, os,
    re, ship_classify, time,
)


class UnitsMixin:
    """R3b 子 mixin（方法为空壳，行为由 Store 的 MRO 决定）。"""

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
        # fix300：WOP 0.9.5+ Mod 元数据在 work/mod-runtime/registry.json → units（键小写）。
        # data/unit-catalog.json 只有基础载具，没有 mod_* 条目；Mod 飞机 blk 又编译在
        # gamedata/units/flightmodels/（多一层 units/）。缺失/异常时退化为空 dict，不影响原流程。
        mod_units = {}
        try:
            _reg = json.loads((W.GAME / "work/mod-runtime/registry.json")
                              .read_text(encoding="utf-8-sig"))
            _mu = _reg.get("units") if isinstance(_reg, dict) else None
            if isinstance(_mu, dict):
                mod_units = {str(k).lower(): v for k, v in _mu.items() if isinstance(v, dict)}
        except Exception as _me:
            mod_units = {}
            if _me.__class__.__name__ not in ("FileNotFoundError", "JSONDecodeError"):
                note(f"Mod 注册表读取失败（Mod 载具元数据不可用）：{_me!r}")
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
            elif low.startswith("gamedata/units/flightmodels/") and low.endswith(".blk"):
                # fix300：WOP 0.9.5+ mod_loader 把 Mod 飞机编译到这里（多一层 units/）
                if "weaponpresets" in low or low.count("/") != 3:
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
            if not isinstance(cat_entry, dict) and uid.lower().startswith("mod_"):
                # fix300：mod_* 不在 unit-catalog.json → 用 registry 条目（字段名与 catalog 同口径）
                cat_entry = mod_units.get(uid.lower())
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
            # fix300：Mod 条目的 country 是 country_xxx（catalog 同口径）→ 经 COUNTRY_CN 转中文；
            # 原生条目若已有 country_* 也统一走这张表（country_of 已查 catalog，这里只兜底/覆盖）。
            if isinstance(cat_entry, dict):
                _c = str(cat_entry.get("country") or "")
                if _c.startswith("country_"):
                    country = COUNTRY_CN.get(_c) or country
            if country == "其他国家":                       # P0-1：图鉴兜底国别
                country = _unittag_country(utt) or country
            entry = {"id": uid,
                     "name": ((str(cat_entry.get("displayName") or "") if isinstance(cat_entry, dict) else "")
                              or N.display(uid)),
                     "kind": kind,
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
        # P1：合并 client/content/pkg_local 的本地 MOD 载具（只读，失败不影响主流程）
        try:
            from .localmods import scan_pkg_local
            _base_ids = {str(u.get("id") or "").lower() for u in out}
            _mods, _errs = scan_pkg_local(W.GAME)
            for _u in _mods:
                _u["overrides"] = str(_u.get("id") or "").lower() in _base_ids
                out.append(_u)
            self._pkg_local_errors = _errs
        except Exception as _exc:
            self._pkg_local_errors = [{"error": repr(_exc)}]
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
