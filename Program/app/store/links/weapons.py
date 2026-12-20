# -*- coding: utf-8 -*-
"""app/store/links/weapons.py —— A1 机械拆分（方法体逐字符未改）。"""

from ...core import (
    MESH, N, Name, PROGRAM_DIR, Path, SYNC, W, _archive_readable, _collect_field_options,
    _is_edited, _mp_scan_field_options, _pool_map, hashlib, json, note,
    _same_blk, wpcost_weapon_key,
)

class WeaponsMixin:
    """A1 子 mixin（weapons）：方法体逐字符未改。"""

    def _mark_custom_weapon(self, rel, recipe=None):
        s = self._mod_weapon_set()
        s.add(str(rel).lower())
        try:
            if recipe:
                self._mod_weapon_recipes()[str(rel).lower()] = recipe
        except Exception:
            pass
        try:
            p = PROGRAM_DIR / "_custom_weapons.json"
            rs = list(self._mod_weapon_recipes().values())
            p.write_text(json.dumps(rs, ensure_ascii=False, indent=1), encoding="utf-8")
        except Exception:
            pass
        self._mod_mounts = None   # 新增配方 → 挂载状态要重算

    def _restore_custom_weapons(self):
        """开机把本地记录的自制武器重新建回内存（重启不丢）。

        自制挂架（母体是 container）必须把 refBlk/bullets 一起喂回去，
        否则重建出来的容器只会沿用母体的引用弹与发数（换了弹/改了发数的挂架 = 设置丢失）。
        """
        _seen_ids = set()
        for rel, r in list(self._mod_weapon_recipes().items()):
            try:
                r = r or {}
                _pid = str(r.get("id") or "").strip()
                _ppar = str(r.get("parent") or "").strip()
                # 坏配方（历史遗留的空 id/parent）直接跳过，别拿空值去 put_new 造怪文件
                if not _pid or not _ppar:
                    continue
                # 同名 id 去重：叠层 _user 配方里常有多条指向同一 id → 只重建一次（防「多冒一个」）
                if _pid.lower() in _seen_ids:
                    continue
                _seen_ids.add(_pid.lower())
                rel = str(rel or "").strip() or (str(_ppar).rsplit("/", 1)[0] + "/" + _pid + ".blk")
                if self.aces.resolve(rel):
                    continue
                self._apply_one("custom_weapon", {"blk": r.get("parent"), "newId": r.get("id"),
                                                  "mode": r.get("mode") or "conv",
                                                  "label": r.get("label") or "",
                                                  "fields": r.get("fields") or {},
                                                  # 挂架容器配方（老配方没有这三个键 → 空值 = 沿用母体）
                                                  "isContainer": bool(r.get("isContainer")),
                                                  "refBlk": r.get("refBlk") or "",
                                                  "bullets": r.get("bullets")})
            except Exception:
                pass

    def _ship_weapons(self, t, unit):
        """舰船武器 → 按 triggerGroup 分组的武器 + 弹种 + wpcost 弹量。

        来源有两处（以前只读了第一处，导致鱼雷/水雷/深弹/迫击炮整类不显示）：
          * `commonWeapons/Weapon`（主炮/副炮/防空/部分火箭）；
          * `weapon_presets/preset` → `ships/weaponPresets/<unit>_*.blk` 的 `Weapon`
            （triggerGroup = torpedoes/mine/depth_charge/mortar/rockets，见 W.SHIP_TRIGGER_CN）。
        同一物理发射器会在多个预设变体里重复出现，weapons_of_unit 已按 (blk, emitter) 去重，
        这里额外收集它出现在哪些预设（presets），便于界面提示。

        弹种 = 炮文件里的具名 section（主炮/副炮一节=1 发弹；防空炮一节=一条弹链含多弹）。
        弹量 = char/wpcost/<unit>/modifications/<sectionId>/ammoCount + maxCount。
        """
        wpns = W.weapons_of_unit(t, self.aces)
        groups, order, dsv = {}, [], {}
        for w in wpns:
            key = (w["blk"] or "").lower() or f"#{w['i']}"
            g = groups.get(key)
            if g is None:
                grp = w["triggerGroup"] or "special"
                g = {"blk": w["blk"], "path": None,
                     "group": grp,
                     "groupCn": W.SHIP_TRIGGER_CN.get(grp, grp or "其他"),
                     "mounts": 0, "bullets": w["bullets"], "presets": [],
                     "category": "", "categoryCn": "", "icon": "",
                     "torpedo": None, "bomb": None, "rocket": None,
                     "stats": {}, "shells": [], "error": None}
                groups[key] = g
                order.append(g)
            g["mounts"] += 1
            if w["bullets"] is not None:
                g["bullets"] = w["bullets"]
            # dropSpeed = 投放/发射初速（深弹、迫击炮这类预设里逐具写的数值，炮文件里没有）
            ds = w.get("dropSpeed")
            if isinstance(ds, (int, float)):
                dsv.setdefault(key, []).append(float(ds))
            for pn in (w.get("presets") or ([w["preset"]] if w.get("preset") else [])):
                if pn and pn not in g["presets"]:
                    g["presets"].append(pn)
        for g in order:
            if not g["blk"]:
                continue
            d = self._weapon_detail(g["blk"])
            g["path"] = d.get("path")
            g["category"] = d.get("category") or ""
            g["categoryCn"] = d.get("categoryCn") or ""
            g["icon"] = d.get("icon") or ""
            g["torpedo"] = d.get("torpedo")
            g["bomb"] = d.get("bomb")
            g["rocket"] = d.get("rocket")
            g["stats"] = d.get("stats") or {}
            ds = dsv.get((g["blk"] or "").lower())
            if ds:
                g["stats"]["dropSpeedMin"] = round(min(ds), 2)
                g["stats"]["dropSpeed"] = round(max(ds), 2)
            g["error"] = d.get("error")
            for src in (d.get("belts") or []):
                g["shells"].append({
                    "id": src.get("id"), "kind": src.get("kind"),
                    "bulletCountSum": src.get("bulletCountSum"),
                    "bulletsCartridge": src.get("bulletsCartridge"),
                    "bullets": src.get("bullets") or [],
                })
        # wpcost 弹量（modifications/<sectionId>/ammoCount + maxCount）
        mods = {}
        wkey = self.wpcost_key(unit)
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
                        if W.gv(e, "ammoCount") is not None or W.gv(e, "maxCount") is not None:
                            mods[str(k)] = {
                                "ammoCount": W.num_plain(W.gv(e, "ammoCount")),
                                "maxCount": W.num_plain(W.gv(e, "maxCount")),
                            }
            except Exception as e:
                note(f"读舰船 wpcost 失败 {unit}: {e!r}")
        for g in order:
            for s in g["shells"]:
                md = mods.get(s["id"])
                s["mod"] = md
                s["registered"] = md is not None
        return {"weapons": order, "mods": mods}

    def _clone_weapon_blk(self, blk):
        """把共享武器 blk 复制成同目录 _user 副本（已存在则复用），返回新 rel。
        用于「只改这一台车」的烟雾范围/时长，避免改动全库共享文件。"""
        rel = self.aces.resolve(blk)
        if not rel:
            raise KeyError(f"找不到武器 {blk}")
        new_rel = rel[:-4] + "_user.blk"
        if self.aces.resolve(new_rel):
            return new_rel
        tree = self.aces.load(rel)
        self.aces.put_new(new_rel, W.copy.deepcopy(tree))
        return new_rel

    def _weapon_detail(self, blk):
        """加载一个武器 blk → {path, exists, category, categoryCn, rocket, stats, belts, error}。

        导弹/火箭/炸弹/容器/副油箱用 rocket/bomb/container 块，机炮用 bullet 列表；
        这里统一分类并把 rocket 块字段（maxG=loadFactorMax / 动力段=timeFire / 阻力=dragCx）抽出。
        """
        if not blk:
            return {"path": None, "exists": False, "category": "other",
                    "categoryCn": W.WEAPON_CATEGORY_CN["other"], "rocket": None,
                    "bomb": None, "torpedo": None,
                    "stats": {}, "belts": [], "error": None}
        grel = self.aces.resolve(blk)
        if not grel and "//" in str(blk):        # 原生数据里有 containers//xxx 双斜杠，兜底解析
            grel = self.aces.resolve(str(blk).replace("//", "/"))
        if not grel:
            return {"path": blk, "exists": False, "category": "other",
                    "categoryCn": W.WEAPON_CATEGORY_CN["other"], "rocket": None,
                    "bomb": None, "torpedo": None,
                    "stats": {}, "belts": [], "error": None}
        try:
            gun = self.aces.load(grel)
        except Exception as e:
            return {"path": grel, "exists": True, "category": "other",
                    "categoryCn": W.WEAPON_CATEGORY_CN["other"], "rocket": None,
                    "bomb": None, "torpedo": None,
                    "stats": {}, "belts": [], "error": repr(e)}
        cat = W.weapon_category(gun, grel)
        rnode = W.rocket_of(gun)
        bnode = W.bomb_of(gun)
        tnode = W.first(gun, "torpedo")
        detail = {
            "path": grel, "exists": True, "category": cat,
            "categoryCn": W.WEAPON_CATEGORY_CN.get(cat, cat),
            "role": W.weapon_purpose(cat),
            "roleCn": W.WEAPON_PURPOSE_CN.get(W.weapon_purpose(cat), ""),
            "rocket": W.rocket_summary(rnode) if rnode is not None else None,
            # fix295：制导弹种域（air/ground）与「旧版只换块坏弹」标记（前端红外供体选择/迁移提示）
            "guidanceDomain": (W.guidance_domain(gun, grel) if rnode is not None else ""),
            "guidanceLegacy": "",
            "bomb": W.bomb_summary(bnode) if bnode is not None else None,
            # 鱼雷没有弹链，靠顶层 torpedo 块；舰船武器页/弹药页要显示当量、口径等
            "torpedo": (self._torpedo_summary(tnode) if isinstance(tnode, dict) else None),
            "stats": {k: W.num_plain(W.gv(gun, k)) for k in
                      ("bullets", "bulletsCartridge", "shotFreq", "shotFreqRndK",
                       "isBulletBelt", "cannon", "weaponType", "reloadTime", "traceFreq",
                       # 散布（射击精度）：炮 blk 顶层 maxDeltaAngle（水平）/ maxDeltaAngleVertical（垂直），单位 rad
                       "maxDeltaAngle", "maxDeltaAngleVertical")},
            "belts": [], "error": None,
        }
        # 图标：真实 iconType 优先（rocket/bomb/torpedo 块或顶层），没有就按类别给通用图标
        rn_ic = W.rocket_of(gun)
        bn_ic = W.bomb_of(gun)
        tn_ic = W.first(gun, "torpedo")
        icon = ((W.gvt(rn_ic, "iconType") if isinstance(rn_ic, dict) else "")
                or (W.gvt(bn_ic, "iconType") if isinstance(bn_ic, dict) else "")
                or (W.gvt(tn_ic, "iconType") if isinstance(tn_ic, dict) else "")
                or W.gvt(gun, "iconType") or "")
        detail["iconType"] = icon
        detail["icon"] = icon or self.icon_category_icon(cat)
        if rnode is not None:
            try:
                self._ensure_guidance_donors()
                detail["guidanceLegacy"] = W.guidance_legacy_partial(rnode, self._guidance_donors) or ""
            except Exception:
                detail["guidanceLegacy"] = ""
        for b in W.gun_belts(gun):
            blist = []
            for i, bn in enumerate(b["bullets"]):
                bi = W.bullet_info(i, bn)
                bi["dart"] = self._dart_info(bn)   # 钢针参数（非钢针为 None）
                blist.append(bi)
            detail["belts"].append({
                "id": b["id"], "kind": b["kind"],
                "bulletsCartridge": b["bulletsCartridge"],
                "bulletCountSum": b["bulletCount_sum"],
                "bullets": blist,
            })
        return detail

    def _gun(self, blk):
        rel = self.aces.resolve(blk)
        if not rel:
            raise KeyError(f"炮文件不存在：{blk}")
        return rel, self.aces.load(rel)

    def _weapon_size_index(self):
        """{小写成员路径: 归档解压后大小}，只扫 vromfs 元数据（不解压任何文件），惰性一次。"""
        idx = getattr(self, "_wsize_idx", None)
        if idx is not None:
            return idx
        idx = {}
        try:
            for info in self.aces.arch.info_map.values():
                p = str(getattr(info, "path", "")).replace("\\", "/").lower()
                if not p.startswith("gamedata/weapons/") or not p.endswith(".blk"):
                    continue
                try:
                    idx[p] = int(info.size)
                except Exception:
                    continue
        except Exception:
            idx = {}
        self._wsize_idx = idx
        return idx

    def _weapon_content_index(self):
        """{内容 sha1: [成员路径…]} —— gamedata/weapons/**/*.blk 的全库内容索引，惰性建一次。

        为什么要它：原来 `_twin_weapon_rels()` 对**每一发弹药**都要扫「同尺寸候选 + 逐个解压
        逐字节比对」，弹药目录 1319 条 → O(n²)：实测光这一项 **69~124 秒**（整份
        /api/ammo-catalog 冷建的绝大部分）。
        改成一次建「内容哈希 → 同内容文件列表」倒排索引（4651 份武器 blk，约 1s），之后每次
        查询只是一次字典命中。结果与逐字节比对**完全等价**（同字节 ⇔ 同 sha1）。
        同时保留 `_wcontent_rel2sha`（路径→sha），调用方可直接查而不用再解压一遍成员字节。
        """
        idx = getattr(self, "_wcontent_idx", None)
        if idx is not None:
            return idx
        idx = {}
        rel2sha = {}
        try:
            for p in self.aces.paths():
                low = p.lower()
                if not low.startswith("gamedata/weapons/") or not low.endswith(".blk"):
                    continue
                try:
                    sha = hashlib.sha1(self.aces.raw(p)).hexdigest()
                except Exception:
                    continue
                idx.setdefault(sha, []).append(p)
                rel2sha[p] = sha
        except Exception:
            idx = {}
            rel2sha = {}
        self._wcontent_idx = idx
        self._wcontent_rel2sha = rel2sha
        return idx

    def _weapon_sha(self, rel):
        """成员路径 → 内容 sha1（走索引；不在索引里再退回读成员字节）。"""
        self._weapon_content_index()
        sha = getattr(self, "_wcontent_rel2sha", {}).get(rel)
        if sha:
            return sha
        try:
            return hashlib.sha1(self.aces.member_bytes(rel)).hexdigest()
        except Exception:
            return None

    def _twin_weapon_rels(self, rel, limit=64):
        """和 rel 同组的武器文件（不含自己）——改动要一起写才真的生效（fix269）。

        组 = ① 命名孪生 `<name>.blk` ↔ `<name>_default.blk`（**即使内容不同也覆盖**：
            全库有 31 组 `_default` 与 base 内容不同，游戏可能按预设/挂点挑其中一份）；
        ② 内容完全相同（sha1）的异名孪生（实测 236 组 / 789 个文件）；
        ③ 本会话首次编辑时记下的**整组关系**（`_weapon_twin_groups`）：之后即使某个
            副本镜像失败/结构不一致，也继续尝试同步它（不会"一次跳过永远漏"）。
        """
        low = rel.lower()
        if not low.startswith("gamedata/weapons/") or not low.endswith(".blk"):
            return []
        groups = getattr(self, "_weapon_twin_groups", None)
        if groups is None:
            groups = self._weapon_twin_groups = {}
        prev = groups.get(low)
        if prev:
            return [p for p in prev if p.lower() != low][:limit]
        out = []

        def _add(p):
            if not p:
                return
            try:
                rp = self.aces.resolve(p)
            except Exception:
                rp = None
            if not rp:      # 不存在的命名孪生（xxx_default.blk 不存在）直接跳过，不算 skipped
                return
            if rp.lower() == low or any(x.lower() == rp.lower() for x in out):
                return
            out.append(rp)

        # ① 命名孪生：即使内容不同也纳入（覆盖内容不同的 _default 变体）
        stem = rel[:-4]
        name_twin = (stem[:-len("_default")] + ".blk"
                     if stem.lower().endswith("_default") else stem + "_default.blk")
        _add(name_twin)
        # ② 内容相同孪生（未编辑走 sha 倒排；已编辑走慢路径兜底）
        if _is_edited(self.aces, rel):
            for p in self._twin_weapon_rels_slow(rel, limit):
                _add(p)
        else:
            sha = self._weapon_sha(rel)
            group = self._weapon_content_index().get(sha) if sha else None
            if group:
                for p in sorted(group):
                    if len(out) >= limit:
                        break
                    _add(p)
            else:
                for p in self._twin_weapon_rels_slow(rel, limit):
                    _add(p)
        out = out[:limit]
        # ③ 记住整组：每个成员都能查到其它成员；后续编辑直接复用（含上次镜像失败的副本）
        allm = [rel] + out
        for p in allm:
            groups[p.lower()] = [q for q in allm if q.lower() != p.lower()]
        return out

    def _twin_weapon_rels_slow(self, rel, limit=64):
        """和 rel **内容完全相同**的武器文件（慢路径：同尺寸候选 + 逐字节比对）。

        只在「该成员被内存改动过」时使用（改动后就不再与其它文件同字节，语义必须保守）。
        正常查询走 `_twin_weapon_rels()` 的内容 sha1 倒排索引。
        """
        low = rel.lower()
        if not low.startswith("gamedata/weapons/") or not low.endswith(".blk"):
            return []
        try:
            mine = self.aces.member_bytes(rel)
        except Exception:
            return []
        out, seen = [], {low}

        def _try(path):
            try:
                r = self.aces.resolve(path)
                if not r:
                    return
                rl = r.lower()
                if rl in seen:
                    return
                if self.aces.member_bytes(r) == mine:
                    seen.add(rl)
                    out.append(r)
            except Exception:
                return

        # ① 命名孪生（快路）
        stem = rel[:-4]
        if stem.lower().endswith("_default"):
            _try(stem[:-len("_default")] + ".blk")
        else:
            _try(stem + "_default.blk")
        # ② 异名孪生（同大小 → 逐字节比对）
        size = len(mine)
        for p in sorted(p for p, sz in self._weapon_size_index().items() if sz == size):
            if len(out) >= limit:
                break
            _try(p)
        return out

    def _mirror_weapon_edit(self, twins, fn, payload, kind_note):
        """把同一份改动同步写到字节相同的副本文件上。返回写入的旁支路径列表。

        fn(tree, payload) 是对单个 tree 施加改动的函数（返回 wrote 列表/值）。
        """
        done = []
        skipped = []
        for t_rel in twins or []:
            try:
                t_tree = self.aces.load(t_rel)
                if fn(t_tree, payload) is None:
                    skipped.append({"rel": t_rel, "reason": "结构不匹配（没有目标块/字段）"})
                    continue
                self.aces.put(t_rel, t_tree)
                done.append(t_rel)
            except Exception as e:
                # 副本结构与母体不一致时跳过（不挡住主文件写入），但必须上报（fix269）
                skipped.append({"rel": t_rel, "reason": str(e)[:160]})
                continue
        self._last_twins_skipped = skipped
        return done

    def _set_container_bullets(self, rel, n, unit=None):
        """fix336：容器备弹数统一写（weapon_mag / rack_set_ammo 共用）。

        一次写全：容器树 `bullets` + `amountPerTier`（主 + `_default`/同内容孪生）
        + wpcost 账目 `totalBombCount` / `totalBombRocketMass`（主容器条目 + 孪生条目，存在才写）。
        返回 {"rel","bullets","amountPerTier","twins","wpcost"}；失败项放 twinsError/wpcostError。
        """
        out = {"rel": rel, "bullets": None, "amountPerTier": None, "twins": [], "wpcost": {}}
        try:
            n_int = int(float(n))
        except Exception:
            raise ValueError("容器备弹数不是有效数字：%r" % (n,))
        if n_int < 1 or n_int > 100000:
            raise ValueError("容器备弹数不合法（1~100000）：%s" % (n,))
        act = self.aces.resolve(rel) or rel
        out["rel"] = act

        def _apply(tree, _payload=None):
            if not isinstance(tree, dict) or not bool(W.gv(tree, "container")):
                return None
            W.set_int(tree, "bullets", n_int)
            W.set_int(tree, "amountPerTier", n_int)
            return [n_int]

        tree = self.aces.load(act)
        if _apply(tree) is None:
            raise KeyError("不是 container 复合挂架：%s" % rel)
        self.aces.put(act, tree)
        out["bullets"] = n_int
        out["amountPerTier"] = n_int
        twins = []
        try:
            twins = self._twin_weapon_rels(act) or []
        except Exception:
            twins = []
        if twins:
            try:
                out["twins"] = self._mirror_weapon_edit(twins, _apply, None, "container_bullets") or []
            except Exception as _e:
                out["twinsError"] = repr(_e)
        if unit:
            try:
                node, _ = self._mount_ammo_node(act)
                one_mass = W.num_plain(W.gv(node, "mass")) if isinstance(node, dict) else None
                wkey = self.wpcost_key(unit)
                if wkey:
                    wc = self.char.load(W.WPC)
                    u = W.first(wc, wkey)
                    ws2 = W.first(u, "weapons") if isinstance(u, dict) else None
                    synced = {}
                    if isinstance(ws2, dict):
                        rels = [act] + [self.aces.resolve(t) or t for t in (out.get("twins") or [])]
                        for _r in rels:
                            key = wpcost_weapon_key(_r)
                            e = W.first(ws2, key)
                            if isinstance(e, dict):
                                W.set_int(e, "totalBombCount", n_int)
                                if one_mass:
                                    W.set_float(e, "totalBombRocketMass", float(one_mass) * n_int)
                                synced[key] = {"count": n_int,
                                               "mass": (float(one_mass) * n_int if one_mass else None)}
                    if synced:
                        self.char.put(W.WPC, wc)
                    out["wpcost"] = synced
            except Exception as _e:
                out["wpcostError"] = repr(_e)
        return out

    def _belt(self, gun, belt_id):
        for b in W.gun_belts(gun):
            if b["id"] == belt_id:
                return b
        raise KeyError(f"弹链不存在：{belt_id}")

    @staticmethod
    def _belt_bullets_of(tree, belt_id):
        """孪生树里同一条弹链的 bullet 列表（找不到返回 None）。"""
        try:
            for b in W.gun_belts(tree):
                if b["id"] == belt_id:
                    return b["bullets"]
        except Exception:
            return None
        return None

    def _weapon_kind_of(self, node):
        """弹药节点 → (weaponmask 类别位, bulletType)。"""
        bt = str(W.gvt(node, "bulletType") or "").lower() if isinstance(node, dict) else ""
        if "aam" in bt:
            return 0x82, bt          # CANNON(0x2) | AAM(0x80)
        if "atgm" in bt:
            return 0x40, bt
        if "guided" in bt and "bomb" in bt:
            return 0x200, bt
        if "bomb" in bt:
            # 制导炸弹 bulletType 常是 he_bomb/…，但 bomb 块带 guidanceType/guidance；
            # 游戏里它的 weaponmask=512（guided bomb），不是普通炸弹 8。
            if isinstance(node, dict) and (
                    W.gvt(node, "guidanceType") or isinstance(W.first(node, "guidance"), dict)):
                return 0x200, bt
            return 0x8, bt
        if "rocket" in bt:
            return 0x20, bt
        return None, bt

    def _custom_weapon_keys_by_unit(self):
        """{unit: [wpcost 里 isWeaponForCustomSlot=true 的武器键]}（自制武器/挂载改造清单）。"""
        out = {}
        try:
            wc = self.char.load(W.WPC)
        except Exception:
            return out
        for uk in wc.keys():
            u = W.first(wc, uk)
            wb = W.first(u, "weapons") if isinstance(u, dict) else None
            if not isinstance(wb, dict):
                continue
            ks = []
            for k in wb.keys():
                e = W.first(wb, k)
                if isinstance(e, dict) and bool(W.num_plain(W.gv(e, "isWeaponForCustomSlot"))):
                    ks.append(str(k))
            if ks:
                out[str(uk)] = ks
        return out

    def _units_with_custom_weapons(self):
        """wpcost 里带 `isWeaponForCustomSlot` 条目的单位（= 自制武器/挂载改造过的车）。

        这些车的自制武器必须同时出现在后端 weapon-entitlements / respawn-support-catalog 里，
        否则**陆战（地面战）**出生会判「无效的载具挂载预设 / Unknown spawn weapon preset」；
        空战不看这两份清单，所以表现是"空战可用、陆历不可用"。
        """
        out = set()
        try:
            wc = self.char.load(W.WPC)
        except Exception:
            return out
        for uk in wc.keys():
            u = W.first(wc, uk)
            wb = W.first(u, "weapons") if isinstance(u, dict) else None
            if not isinstance(wb, dict):
                continue
            for k in wb.keys():
                e = W.first(wb, k)
                if isinstance(e, dict) and bool(W.num_plain(W.gv(e, "isWeaponForCustomSlot"))):
                    out.add(str(uk))
                    break
        return out
