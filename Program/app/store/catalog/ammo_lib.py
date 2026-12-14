# -*- coding: utf-8 -*-
"""app/store/catalog/ammo_lib.py —— R3b 机械拆分（方法体逐字符未改）。"""

from ...core import (
    AMMO_USER_RE, BC, BOMB_FLAG_CN, BOMB_FLAG_ORDER, CACHE_VER, COUNTRY_ORDER, ITEM_VER,
    LO_LIMITS, MEMBER_VER, N, Name, ROOT, SHOP_GROUP_ORDER, SYNC, TOOL_DIR, W, _archive_fp,
    _archive_readable, _bomb_category, _bomb_class, _cache_load, _cache_load_any, _cache_save,
    _disambiguate_unit_names, _gun_shell_records, _is_edited, _is_new_unit, _load_catalog,
    _parse_guns_parallel, _stat_sig, _unittag_country, _variants_sig, ammo_country,
    check_game_running, country_of, hashlib, is_junk_unit, is_placeholder_unit, json, note, os,
    re, ship_classify, time,
)


class AmmoLibMixin:
    """R3b 子 mixin（方法为空壳，行为由 Store 的 MRO 决定）。"""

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
        _edited = bool(getattr(self.aces, "edited", None) or getattr(self.char, "edited", None))
        if not _edited:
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
        # 有未装机内存改动：跳过磁盘/旧快照缓存，直接前台重建（不落盘，见下方 save 条件）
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
