# -*- coding: utf-8 -*-
"""app/store/catalog/ammo_catalog.py —— R3b 机械拆分（方法体逐字符未改）。"""

from ...core import (
    AMMO_USER_RE, BC, BOMB_FLAG_CN, BOMB_FLAG_ORDER, CACHE_VER, COUNTRY_ORDER, ITEM_VER,
    LO_LIMITS, MEMBER_VER, N, Name, ROOT, SHOP_GROUP_ORDER, SYNC, TOOL_DIR, W, _archive_fp,
    _archive_readable, _bomb_category, _bomb_class, _cache_load, _cache_load_any, _cache_save,
    _disambiguate_unit_names, _gun_shell_records, _is_edited, _is_new_unit, _load_catalog,
    _parse_guns_parallel, _stat_sig, _unittag_country, _variants_sig, ammo_country,
    check_game_running, country_of, hashlib, is_junk_unit, is_placeholder_unit, json, note, os,
    re, ship_classify, time,
)


class AmmoCatalogMixin:
    """R3b 子 mixin（方法为空壳，行为由 Store 的 MRO 决定）。"""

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
                 "variants": _variants_sig(self._ammo_variants)}, attr="_ammo_cat",
                stale_ok=False, fresh_when_edited=True))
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
        # 只把**配方清单登记过**的算「自制武器」。以前还按文件名 _user 判定，
        # 结果「＋弹药」给飞机挂现成导弹时复制出的 xxx_user.blk 也被误标成自制
        # （玩家反馈：挂 AIM-9 进了自制武器列表）。stock 挂载副本不该进自制清单。
        if rel.lower() in self._mod_weapon_set():
            cat = "mod"            # 玩家自制武器（_custom_weapons.json 配方登记）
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
            # fix295：制导弹种域（air/ground，给前端「对地红外/对空红外」供体选择与限制用）
            # 与「疑似旧版只换块转换的坏弹」标记（非空=疑似母体 key，前端给重新转换迁移提示）
            "guidanceDomain": "", "guidanceLegacy": "",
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
            # fix295：弹种域（air/ground）+ 旧版只换块坏弹检测（供前端区分对地/对空红外供体）
            try:
                item["guidanceDomain"] = W.guidance_domain(gun, rel)
            except Exception:
                item["guidanceDomain"] = ""
            try:
                self._ensure_guidance_donors()
                item["guidanceLegacy"] = W.guidance_legacy_partial(rnode, self._guidance_donors) or ""
            except Exception:
                item["guidanceLegacy"] = ""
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

        # 0) 判断源是「机炮弹链（effects.bulletMod）」还是「坦克弹种（effects.additiveBulletMod）」：
        #    机炮只写 bulletMod=新弹链（不要 ammo_pack），坦克才建 *_ammo_pack 研发件。
        _is_bullet_mod = False
        try:
            _mods0 = self.char.load(W.MODS)
            _mt0 = W.first(_mods0, "modifications")
            for _k in cands:
                if _k and isinstance(W.first(_mt0, _k), dict):
                    _s0 = W.first(_mt0, _k)
                    _e0 = W.first(_s0, "effects")
                    _is_bullet_mod = isinstance(_e0, dict) and W.first(_e0, "bulletMod") is not None
                    break
        except Exception:
            pass

        entry = W.copy.deepcopy(src)
        # 研发弹：坦克弹种才建同名 *_ammo_pack；机炮弹链（bulletMod）不需要弹药包。
        if not _is_bullet_mod:
            _pack = new_mod + "_ammo_pack"
            try:
                W.set_str(entry, "reqModification", _pack)
            except Exception:
                pass
            _pack_entry = W.mk_section({
                Name.of("tier"): [W.Int(1)],
                Name.of("reqExp"): [W.Int(1500)],
                Name.of("value"): [W.Int(2900)],
                Name.of("costGold"): [W.Int(0)],
                Name.of("openCostGold"): [W.Int(110)],
            })
            m[Name.of(_pack)] = [_pack_entry]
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
                if _is_bullet_mod:
                    # 机炮弹链：effects.bulletMod = 新弹链 id（不是 additiveBulletMod，也没有弹药包）
                    nm.pop(Name.of("additiveBulletMod"), None)
                    if isinstance(eff, dict):
                        W.set_str(eff, "bulletMod", new_mod)
                    mt[Name.of(new_mod)] = [nm]
                else:
                    _pack = new_mod + "_ammo_pack"
                    # 研发弹：reqModification 指向本弹种自己的 *_ammo_pack（不继承源弹种的）
                    try:
                        W.set_str(nm, "reqModification", _pack)
                    except Exception:
                        pass
                    if isinstance(eff, dict):
                        W.set_str(eff, "additiveBulletMod", new_mod)
                    mt[Name.of(new_mod)] = [nm]
                    # 研发改装件定义（弹药包）
                    _pack_def = W.mk_section({
                        Name.of("image"): [W.Str("!#ui/gameuiskin#tank_ammo.avif")],
                        Name.of("tier"): [W.Int(1)],
                        Name.of("modClass"): [W.Str("firepower")],
                        Name.of("deactivationIsAllowed"): [W.Bool(False)],
                    })
                    mt[Name.of(_pack)] = [_pack_def]
                self.char.put(W.MODS, mods)
                mods_ok = True
        except Exception as e:
            note(f"新弹种 {new_mod} 写 modifications.blk 失败：{e!r}")

        # ②.5 载具 blk 占位块（像原厂弹一样：弹药 + 弹药包各一个空块占位）
        try:
            rel, tree = self._unit_tree(unit)
            mb = W.first(tree, "modifications")
            if isinstance(mb, dict):
                for _mk in (new_mod, _pack):
                    if W.first(mb, _mk) is None:
                        mb[Name.of(_mk)] = [W.DictSection()]
                self.aces.put(rel, tree)
        except Exception as e:
            note(f"新弹种 {new_mod} 写载具 blk 占位块失败：{e!r}")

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
