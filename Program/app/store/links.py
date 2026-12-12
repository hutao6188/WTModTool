# -*- coding: utf-8 -*-
"""Store 方法 mixin：links 域（36 个方法）。

只搬方法、不搬状态（ARCH-CONTRACT §3）：实例字段 / 类常量 / __init__ 留在 server.py 的
class Store。方法体里的 `self` 原样保留（含 staticmethod/classmethod 装饰器），
跨 mixin 调用走 MRO。

由 tools/split_backend.py 生成（阶段 C），勿手改。重新生成：
    python tools/split_backend.py --phase C --domain links
"""
from ..core import (
    MESH, N, Name, PROGRAM_DIR, Path, SYNC, W, _archive_readable, _collect_field_options,
    _is_edited, _mp_scan_field_options, _pool_map, hashlib, json, note,
    _same_blk,
)


class LinksMixin:
    """links 域方法（机械搬运，语义未改）。"""

    def shop_groups(self):
        """组（折叠载具）显示名：lang.vromfs.bin → lang/units.csv 的 `shop/group/<组名>` 行。
        游戏 `getUnitGroupName()` 先查这个 key，查不到才用成员名拼接。"""
        if self._shop_groups is not None:
            return self._shop_groups
        res = {}
        try:
            self.lang.open()
            raw = self.lang.raw("lang/units.csv").decode("utf-8", "replace")
            import csv as _csv
            import io as _io
            for row in _csv.reader(_io.StringIO(raw), delimiter=";"):
                if not row:
                    continue
                k = row[0]
                if not k.startswith("shop/group/"):
                    continue
                name = ""
                if len(row) > 10 and row[10].strip():
                    name = row[10]
                elif len(row) > 1:
                    name = row[1]
                name = name.replace("\u200b", "").replace("\u200c", "").strip()
                if name:
                    res[k[len("shop/group/"):]] = name
        except Exception:
            pass
        self._shop_groups = res
        return res

    def weapon_names(self):
        """武器友好名表 {裸id_lower: 中文名}（lang 官方名，读一次后落盘 + 内存缓存）。"""
        if getattr(self, "_wn", None) is None:
            with self.lock:
                if getattr(self, "_wn", None) is None:
                    self._wn = self._cached_view(
                        "weaponnames", N.weapon_map, "武器名表", attr="_wn")
        return self._wn

    def bullet_field_options(self):
        """子弹「弹种 bulletType / 装药 explosiveType」下拉选项（真实枚举武器 blk）。

        实测扫描 gamedata/weapons/** 共 4651 个 .blk：
          * bulletType 120 种（ap/aphe/heat_tank/apds_fs_tank/aam/…）
          * explosiveType 70 种（tnt/rdx/comp_b/a_ix_2/petn/…）
        惰性枚举一次后缓存（首次冷启动约 37 秒，只发生在浏览器首次打开弹种下拉时）；
        现在整份结果落盘（cache/fieldoptions.json），之后秒开。
        """
        if self._bt is not None:
            return self._bt
        with self.lock:
            if self._bt is not None:
                return self._bt
            self._bt = self._cached_view(
                "fieldoptions", self._build_bullet_field_options, "弹种/装药下拉选项",
                attr="_bt")
            return self._bt

    def _build_bullet_field_options(self):
        paths = [p for p in self.aces.paths()
                 if p.lower().startswith("gamedata/weapons/") and p.lower().endswith(".blk")]
        SYNC.set(total=len(paths))
        bt, et = set(), set()
        edited = set(p for p in paths if _is_edited(self.aces, p))
        remote = [p for p in paths if p not in edited]
        if edited:
            # 内存里改过的成员子进程看不到，必须在主进程解析
            for rel in edited:
                try:
                    _collect_field_options(self.aces.load(rel), bt, et)
                except Exception:
                    pass
        done = 0

        def _prog(n):
            SYNC.set(done=min(len(paths), len(edited) + n))

        def _scan_local(rels):
            """主进程用已打开的内存映像扫（子进程打不开归档时的兜底）。"""
            for rel in rels:
                try:
                    _collect_field_options(self.aces.load(rel), bt, et)
                except Exception:
                    pass

        if remote and not _archive_readable():
            note("归档暂时读不了（游戏运行中？）→ 单进程用内存映像扫弹种/装药")
            _scan_local(remote)
            return {"bulletType": sorted(bt), "explosiveType": sorted(et)}
        for bts, ets in _pool_map(_mp_scan_field_options, remote, _prog):
            bt.update(bts)
            et.update(ets)
        if remote and not bt and not et:
            # 子进程一个都没成（归档被占用 / 进程池起不来）→ 主进程补，别把空结果落盘
            note("弹种扫描子进程全部失败 → 主进程补扫 %d 份" % len(remote))
            _scan_local(remote)
        return {"bulletType": sorted(bt), "explosiveType": sorted(et)}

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

    # ---------------- 舰船武器（新格式 commonWeapons，bismarck/yamato 一类）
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

    def _hardpoint_item(self, blk, bullets):
        """把一条武器 blk 解析成挂点条目（容器会自动解出真实导弹/火箭）。
        容器条目额外带 container/ownDragCx/ref，供挂点视图编辑 dragCx。"""
        d = self._weapon_detail(blk)
        target = None
        own_dragcx = None
        ref_info = None
        ref = None
        is_container = d["exists"] and d["category"] == "container"
        if is_container:
            grel = self.aces.resolve(blk)
            if grel:
                try:
                    gun = self.aces.load(grel)
                    own_dragcx = W.container_summary(gun)["dragCx"]
                    ref = W.container_target(gun, grel)
                    if ref:
                        target = self._weapon_detail(ref)
                        ref_info = {"blk": ref, "dragCx": None}
                        grel2 = self.aces.resolve(ref)
                        if grel2:
                            try:
                                ref_info["dragCx"] = W.weapon_dragcx(self.aces.load(grel2))
                            except Exception:
                                pass
                except Exception:
                    target = None
        name = ""
        if d["rocket"] and d["rocket"].get("bulletName"):
            name = d["rocket"]["bulletName"]
        elif d["exists"] and d["path"]:
            name = d["path"].rsplit("/", 1)[-1][:-4]
        if target and target["rocket"] and target["rocket"].get("bulletName"):
            name = target["rocket"]["bulletName"]
        rocket = target["rocket"] if target else d.get("rocket")
        bomb = target.get("bomb") if target else d.get("bomb")
        length = None
        caliber = None
        for node in (rocket, bomb):
            if isinstance(node, dict):
                if length is None and node.get("length") is not None:
                    length = node["length"]
                if caliber is None and node.get("caliber") is not None:
                    caliber = node["caliber"]
        # 挂架（container）中文名：用「引用弹药的中文名 ×数量」拼（container 名本身通常没官方翻译）
        cn_name = None
        if not is_container:
            # 普通弹药（炸弹/导弹/火箭/机炮）：必须也给中文名。
            # 之前只给 container 生成，导致 A-10A 的 121 个条目里 70 个（58%）悬浮卡显示内部 ID。
            from names import weapon_cn
            _base_cn = weapon_cn(name) or (weapon_cn(d["path"]) if d.get("path") else None)
            if _base_cn:
                cn_name = _base_cn
        if is_container:
            ammo_cn = None
            if target and target.get("rocket") and target["rocket"].get("bulletName"):
                ammo_cn = target["rocket"]["bulletName"]
            elif ref:
                ammo_cn = ref
            if ammo_cn:
                from names import weapon_cn
                base_cn = weapon_cn(ammo_cn) or ammo_cn
                n_bullets = None
                grel = self.aces.resolve(blk)
                if grel:
                    try:
                        ctree = self.aces.load(grel)
                        n_bullets = W.num_plain(W.gv(ctree, "bullets"))
                    except Exception:
                        pass
                cn_name = base_cn + (f" ×{n_bullets}" if n_bullets else "")
        # 小图标：优先真实 iconType；**挂架/吊舱（container）自己没有图标** → 用引用弹药的图标，
        # 再退回「按类别/挂架类型」的通用图标（火箭巢→rockets、瞄准吊舱→weap_pod…）。
        # 这样挂点、挂架库、挂架卡片三处都有图，不会留空。
        icon = ""
        if target and target.get("icon"):
            icon = target["icon"]
        try:
            grel_i = self.aces.resolve(blk)
            if grel_i:
                gt = self.aces.load(grel_i)
                rn_i = W.rocket_of(gt)
                bn_i = W.first(gt, "bomb")
                tn_i = W.first(gt, "torpedo")
                icon = (W.gvt(rn_i, "iconType") if isinstance(rn_i, dict) else "") \
                    or (W.gvt(bn_i, "iconType") if isinstance(bn_i, dict) else "") \
                    or (W.gvt(tn_i, "iconType") if isinstance(tn_i, dict) else "") \
                    or W.gvt(gt, "iconType") or icon
        except Exception:
            pass
        if is_container and ref:
            # 双层容器（TER/MER 里再装火箭巢/吊舱）：继续往下挖一层，拿真实弹药图标
            _nested = self._container_nested_icon(ref)
            if _nested:
                icon = _nested
        if not icon:
            rack_cat = W.rack_category(blk.rsplit("/", 1)[-1][:-4]) if is_container else ""
            icon = self.icon_category_icon(
                (target["category"] if target else d["category"]), rack_cat)
        if ref_info is not None:
            ref_icon = icon if is_container else ((target.get("icon") if target else "") or "")
            if not ref_icon:
                ref_icon = self.icon_category_icon((target or {}).get("category") or "")
            ref_info["icon"] = ref_icon
        return {"blk": blk, "path": d["path"], "exists": d["exists"],
                "category": target["category"] if target else d["category"],
                "categoryCn": target["categoryCn"] if target else d["categoryCn"],
                "name": name, "cnName": cn_name, "bullets": bullets,
                "rocket": rocket, "bomb": bomb, "icon": icon,
                "length": length, "caliber": caliber,
                "container": is_container, "ownDragCx": own_dragcx,
                "ref": ref_info}

    def _hardpoints(self, unit, tree, custom):
        """飞机外部挂点：WeaponSlots 的 slot（tier 非空）+ 旧格式 weapon_presets。

        每个挂点列它能挂的弹药清单（weaponPreset 里的 blk，去重；容器解出真实导弹）。
        wpcost custom_presets/slot[index] 的 ammoKey → count 作为「挂点可挂弹药」另一侧。

        旧格式（如 sbd-3）：weapon_presets/<name>.blk 里不是直接写武器 blk，而是
        `Weapon{slot=N, preset="100lbs"}` —— 即「第 N 个挂点选它自己的哪个 WeaponPreset」。
        所以必须拿 WeaponSlots 的 slot/WeaponPreset 名单反查，才能还原真实弹药。
        """
        out = []
        slots = W.weapon_slots(tree)
        slot_presets = {}                    # slot index → {preset 名 → [weapon dict]}
        for s in slots:
            slot_presets[s["index"]] = {wp["name"]: wp["weapons"] for wp in s["presets"]}

        # 吊舱联动：WeaponPreset 下的 DependentWeaponPreset / BannedWeaponPreset
        # （{slot:Int=目标 WeaponSlot.index, preset:Str=目标预设名}，可多个）
        raw_dep = {}
        _wsn = W.first(tree, "WeaponSlots")
        for _slot in (W.all_of(_wsn, "WeaponSlot") if isinstance(_wsn, dict) else []):
            if not isinstance(_slot, dict):
                continue
            _si = W.num_plain(W.gv(_slot, "index"))
            for _pr in W.all_of(_slot, "WeaponPreset"):
                if not isinstance(_pr, dict):
                    continue
                _nm = W.gvt(_pr, "name") or ""
                deps = [{"slot": W.num_plain(W.gv(d, "slot")), "preset": W.gvt(d, "preset") or ""}
                        for d in W.all_of(_pr, "DependentWeaponPreset") if isinstance(d, dict)]
                bans = [{"slot": W.num_plain(W.gv(b, "slot")), "preset": W.gvt(b, "preset") or ""}
                        for b in W.all_of(_pr, "BannedWeaponPreset") if isinstance(b, dict)]
                if deps or bans:
                    raw_dep[(_si, _nm)] = {"depends": deps, "bans": bans}

        def resolve_slot_ref(node):
            """Weapon{slot, preset} → 该挂点该预设的武器列表。"""
            si = W.num_plain(W.gv(node, "slot"))
            pname = W.gvt(node, "preset") or ""
            cands = slot_presets.get(si)
            if cands is None and si is not None:
                cands = slot_presets.get(int(si))
            if not cands:
                return []
            if pname in cands:
                return cands[pname]
            for k2, v2 in cands.items():     # 大小写/后缀兜底
                if str(k2).lower() == pname.lower():
                    return v2
            return []

        for s in slots:
            if s["tier"] is None:            # 内置（tier 为空）归机炮
                continue
            items, seen = [], set()
            emitters = []
            for wp in s["presets"]:
                for w in wp["weapons"]:
                    if w.get("emitter") and w["emitter"] not in emitters:
                        emitters.append(w["emitter"])
                    if not w["blk"] or w["blk"] in seen:
                        continue
                    seen.add(w["blk"])
                    items.append(self._hardpoint_item(w["blk"], w["bullets"]))
            custom_map = custom.get(s["index"]) or {}
            custom_keys = {}
            for preset_name, ammo in custom_map.items():
                for ak, cnt in ammo.items():
                    custom_keys[ak] = cnt
            out.append({
                "index": s["index"], "tier": s["tier"], "order": s["order"],
                "kind": "slot", "emitters": emitters,
                "presets": [{"name": wp["name"],
                             "items": [self._hardpoint_item(w["blk"], w["bullets"])
                                       for w in wp["weapons"] if w["blk"]],
                             **(raw_dep.get((s["index"], wp["name"])) or {})}
                            for wp in s["presets"]],
                "items": items,
                "maxLen": max([it["length"] for it in items
                               if isinstance(it, dict) and it.get("length") is not None],
                              default=None),   # 该挂点原有弹药的最大长度（尺寸上限参考）
                "customKeys": custom_keys,
                # 完整映射 {WeaponPreset名: {wpcost弹药key: 数量}}：
                # 新建/编辑预设编组时要同时传 slot + preset(WeaponPreset名) + ammo(wpcost弹药key)，
                # 扁平化的 customKeys 丢了这层对应关系，前端没法选。
                "customPresets": custom.get(s["index"]) or {},
                # 上面是「裸 key」，前端画列表时需要图标/中文名，所以这里再给一份富信息：
                # wpcost 的弹药 key（bombguns_us_500lb_gbu_54b）→ 去前缀后按文件名匹配本挂点的 items，
                # 匹配上就复用 item 的 blk/icon/cnName；匹配不上退回 weapon_cn + 类别通用图标。
                "customAmmoOptions": self._custom_ammo_options(
                    custom.get(s["index"]) or {}, items),
            })
        for p in W.weapon_presets_old(tree):
            items, seen = [], set()
            emitters = []
            assignments = []                 # [{slot, preset, blks:[...]}] 每个挂点挂了什么
            weapons = list(p["weapons"])
            # 旧格式（me-262/bf-109z）的挂载在外部 preset blk 里（weaponPresets/<name>.blk）
            if not weapons and p["blk"]:
                try:
                    prel = self.aces.resolve(p["blk"])
                    if prel:
                        ptree = self.aces.load(prel)
                        for wnode in W.all_of(ptree, "Weapon"):
                            if not isinstance(wnode, dict):
                                continue
                            # 情况 A：直接写了 blk
                            if W.gvt(wnode, "blk"):
                                weapons.append({
                                    "blk": W.gvt(wnode, "blk") or "",
                                    "amountPerTier": W.num_plain(W.gv(wnode, "amountPerTier")),
                                    "iconType": W.gvt(wnode, "iconType"),
                                    "emitter": W.gvt(wnode, "emitter"),
                                    "bullets": W.num_plain(W.gv(wnode, "bullets")),
                                })
                                continue
                            # 情况 B：Weapon{slot, preset} → 反查该挂点的 WeaponPreset
                            resolved = resolve_slot_ref(wnode)
                            if not resolved:
                                continue
                            si = W.num_plain(W.gv(wnode, "slot"))
                            pname = W.gvt(wnode, "preset") or ""
                            blks = []
                            for w in resolved:
                                if not w.get("blk"):
                                    continue
                                blks.append(w["blk"])
                                weapons.append({
                                    "blk": w["blk"],
                                    "amountPerTier": w.get("amountPerTier"),
                                    "iconType": w.get("iconType"),
                                    "emitter": w.get("emitter"),
                                    "bullets": w.get("bullets"),
                                })
                            if blks:
                                assignments.append({"slot": si, "preset": pname, "blks": blks})
                except Exception:
                    pass
            for w in weapons:
                if not w.get("blk") or w["blk"] in seen:
                    continue
                seen.add(w["blk"])
                items.append(self._hardpoint_item(w["blk"], w.get("bullets")))
                em = w.get("emitter")
                if em and em not in emitters:
                    emitters.append(em)
            if p["blk"] and not emitters:
                try:
                    prel = self.aces.resolve(p["blk"])
                    if prel:
                        ptree = self.aces.load(prel)
                        for wnode in W.all_of(ptree, "Weapon"):
                            if isinstance(wnode, dict):
                                em = W.gvt(wnode, "emitter")
                                if em and em not in emitters:
                                    emitters.append(em)
                except Exception:
                    pass
            out.append({
                "index": None, "tier": None, "order": None, "kind": "preset",
                "name": p["name"], "reqModification": p["reqModification"],
                "blk": p["blk"], "presets": [], "items": items,
                "assignments": assignments,
                "emitters": emitters, "customKeys": {},
            })
        return out

    def air_hardpoint_page(self, unit):
        """飞机俯视图：机身轮廓 + 挂点标记（坐标来自 3D 骨架 named 节点世界矩阵）。"""
        kind, rel = self.unit_rel(unit)
        if not rel or kind != "air":
            raise KeyError(f"{unit} 不是飞机")
        t = self.aces.load(rel)
        model = W.gvt(t, "model") or ""
        custom = {}
        wkey = self.wpcost_key(unit)
        if wkey:
            try:
                custom = self._custom_presets(W.first(self.char.load(W.WPC), wkey))
            except Exception:
                pass
        hardpoints = self._hardpoints(unit, t, custom)
        geo = {"outline": [], "nodes": {}, "error": None}
        try:
            geo = MESH.air_hardpoint_geo(unit, model)
        except Exception as e:
            geo = {"outline": [], "nodes": {}, "error": str(e)}
        nodes = geo.get("nodes") or {}
        markers = []
        for h in hardpoints:
            xs, ys, zs = [], [], []
            for e in (h.get("emitters") or []):
                p = nodes.get(e)
                if p and (abs(p[0]) > 1e-6 or abs(p[2]) > 1e-6):
                    xs.append(p[0])
                    ys.append(p[1])
                    zs.append(p[2])
            if xs:
                markers.append({
                    "index": h["index"], "tier": h["tier"], "kind": h["kind"],
                    "name": h.get("name") or "",
                    "x": round(sum(xs) / len(xs), 3),
                    "y": round(sum(ys) / len(ys), 3),
                    "z": round(sum(zs) / len(zs), 3),
                    "emitters": h.get("emitters") or [],
                    "items": [{"name": it["name"], "category": it["category"],
                               "categoryCn": it["categoryCn"], "length": it.get("length"),
                               "bullets": it.get("bullets")} for it in h["items"]],
                })
        return {"unit": unit, "model": model, "outline": geo.get("outline") or [],
                "front": geo.get("front") or [], "side": geo.get("side") or [],
                "markers": markers, "error": geo.get("error")}

    def _stowage_summary(self, tree):
        """弹药架（ammoStowages）摘要：待发弹药（firstStage）/ 自动装弹机弹匣（autoLoad|autoloader）。

        实测结构（2.61.0.11）：
            ammoStowages/<stow>/shells|charges/<dmPart>/count = Int
            shells/firstStage = true            → 首发弹架（待发、装填快）
            shells/autoLoad = true 或 shells/autoloader = "xxx_dm" → 自动装弹机弹匣
        弹量 = 各 <dmPart>/count 之和（通常每格 1，格数≈弹量）：
            Tiger II H 首发 22 格；T-34-85 20；AMX-13 弹匣 12；T-72 弹匣 22（+22 药筒）；
            BMP-1 40；Strv 103C 50。
        """
        st = W.first(tree, "ammoStowages")
        rows = []
        if not isinstance(st, dict):
            return rows
        skip = ("firstStage", "index", "autoLoad", "autoloader",
                "fireEvent", "explosionEvent", "wreckedPartId")
        for sk in st.keys():
            s = W.first(st, str(sk))
            if not isinstance(s, dict):
                continue
            trig = W.gvt(s, "weaponTrigger")
            for grp in ("shells", "charges"):
                g = W.first(s, grp)
                if not isinstance(g, dict):
                    continue
                slots = []
                for pk in g.keys():
                    if str(pk) in skip:
                        continue
                    node = W.first(g, str(pk))
                    if not isinstance(node, dict):
                        continue
                    cnt = W.gv(node, "count")          # gv 返回底层 int；gvt/num_plain 会变成 "Int(1)" 字符串
                    slots.append((str(pk), int(cnt) if isinstance(cnt, (int, float)) and not isinstance(cnt, bool) else 1))
                if not slots:
                    continue
                rows.append({
                    "stow": str(sk), "group": grp, "weaponTrigger": str(trig or ""),
                    "slots": len(slots),
                    "total": int(sum(v for _n, v in slots)),
                    "firstStage": bool(W.gvt(g, "firstStage")),
                    "autoLoad": bool(W.gvt(g, "autoLoad")) or bool(W.gvt(g, "autoloader")),
                })
        return rows

    # ---------------- 写：通用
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
        """和 rel **内容完全相同**的武器文件（不含自己）——改动要一起写才真的生效。

        两类孪生：
          ① 命名孪生：`<name>.blk` 与 `<name>_default.blk`（游戏按挂载/预设各挑一个用）；
          ② 异名孪生：文件名毫不相干但字节完全相同（实测 236 组 / 789 个文件）。
        实现：查 `_weapon_content_index()` 的 sha1 倒排索引（等价于逐字节比对，快约 70 倍）；
        内存里改过的成员退回 `_twin_weapon_rels_slow()`，保持「改过就不再算孪生」的语义。
        """
        low = rel.lower()
        if not low.startswith("gamedata/weapons/") or not low.endswith(".blk"):
            return []
        if _is_edited(self.aces, rel):
            return self._twin_weapon_rels_slow(rel, limit)
        sha = self._weapon_sha(rel)
        if not sha:
            return self._twin_weapon_rels_slow(rel, limit)
        group = self._weapon_content_index().get(sha)
        if not group:                       # 索引不可用 / 成员不在索引里 → 退回慢路径
            return self._twin_weapon_rels_slow(rel, limit)
        stem = rel[:-4]
        name_twin = (stem[:-len("_default")] + ".blk"
                     if stem.lower().endswith("_default") else stem + "_default.blk")
        out = []
        # ① 命名孪生优先（与老逻辑的返回顺序一致）
        for p in group:
            if p.lower() == name_twin.lower():
                out.append(p)
                break
        # ② 其余同内容成员（排序，结果稳定）
        for p in sorted(group):
            if len(out) >= limit:
                break
            if p.lower() == low or p in out:
                continue
            out.append(p)
        return out[:limit]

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
        for t_rel in twins or []:
            try:
                t_tree = self.aces.load(t_rel)
                if fn(t_tree, payload) is None:
                    continue
                self.aces.put(t_rel, t_tree)
                done.append(t_rel)
            except Exception:
                continue          # 副本结构与母体不一致时跳过（不挡住主文件写入）
        return done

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

    # ---------------- 挂载自检（防「空挂载」）
    def _slot_mount_weapon(self, slot, skip_blk=None):
        """在该挂点的现有预设里找一个「带 emitter + blk」的完整 Weapon 骨架（深拷贝）。

        模板预设若只是槽位交叉引用（Weapon{slot, preset}，没有 blk/emitter），照抄会得到
        「有槽位、武器挂不上」的空挂载 —— 用这个函数换一个真挂点骨架。找不到返回 None。
        """
        for pr in W.all_of(slot, "WeaponPreset"):
            if not isinstance(pr, dict):
                continue
            for w in W.all_of(pr, "Weapon"):
                if not isinstance(w, dict):
                    continue
                b = (W.gvt(w, "blk") or "").strip()
                if not b or not (W.gvt(w, "emitter") or "").strip():
                    continue
                if skip_blk and b == skip_blk:
                    continue
                one = W.copy.deepcopy(w)
                for _bad in ("slot", "preset"):
                    try:
                        one.pop(Name.of(_bad), None)
                    except Exception:
                        pass
                return one
        return None

    def _old_mount_weapon(self, tree, skip_blk=None):
        """旧格式（weapon_presets）：从该机现有预设文件里找一个真挂点 Weapon 骨架（深拷贝）。

        老格式单位的第一条预设常常是 Weapon{slot, preset} 交叉引用（没有 emitter），
        所以还要从该机的新格式 WeaponSlots 预设里兜底借一个（同机模型上的挂点节点通用）。
        """
        def _skeleton(w):
            if not isinstance(w, dict):
                return None
            b = (W.gvt(w, "blk") or "").strip()
            if not b or not (W.gvt(w, "emitter") or "").strip():
                return None
            if skip_blk and b == skip_blk:
                return None
            one = W.copy.deepcopy(w)
            for _bad in ("slot", "preset"):
                try:
                    one.pop(Name.of(_bad), None)
                except Exception:
                    pass
            return one

        wps = W.first(tree, "weapon_presets")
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
                one = _skeleton(w)
                if one is not None:
                    return one
        # 兜底：从新格式 WeaponSlots 的预设里借骨架（单位同时存在两套结构时）
        ws = W.first(tree, "WeaponSlots")
        for slot in W.all_of(ws, "WeaponSlot"):
            if not isinstance(slot, dict):
                continue
            for pr in W.all_of(slot, "WeaponPreset"):
                if not isinstance(pr, dict):
                    continue
                for w in W.all_of(pr, "Weapon"):
                    one = _skeleton(w)
                    if one is not None:
                        return one
        return None

    def _mount_selftest(self, holders, weapon_rel, unit=""):
        """挂载结果的写前自检（引擎口径，专治「预设建了、里面是空槽」）：

        * 每组预设里至少 1 个 Weapon；
        * 该 Weapon 的 blk 必须就是本次新增的武器文件（调用方在 put_new 之前调用这里，
          所以只查结构；登记后再查路径是否真的进了成员表）；
        * emitter 必须非空（模型上找不到挂点节点 = 槽位在、武器挂不上）。
        任一不满足 → 直接抛中文错误；调用方此时还没写内存/归档，等于「明确报错、不落盘」。
        """
        wrel = str(weapon_rel or "").strip()
        if not wrel:
            raise KeyError("挂载失败：缺新武器文件路径")
        if wrel != wrel.lower():
            raise KeyError(f"挂载失败：新武器路径必须全小写（{wrel}），否则引擎读不到")
        if not holders:
            raise KeyError("挂载失败：没有生成任何预设节点")
        for pt in holders:
            ws = [w for w in W.all_of(pt, "Weapon") if isinstance(w, dict)]
            if not ws:
                raise KeyError("挂载失败：生成的预设里没有任何 Weapon 节点（会变成空挂载），已中止")
            good = 0
            for w in ws:
                b = (W.gvt(w, "blk") or "").strip()
                em = (W.gvt(w, "emitter") or "").strip()
                if b == wrel and em:
                    good += 1
            if not good:
                raise KeyError(
                    "挂载失败：预设里的 Weapon 缺 emitter 或没指向新武器文件"
                    f"（{unit or '该机'}，新武器 {wrel}）。已中止，未写入任何改动。")
        return True

    def _mount_ammo_node(self, rel, depth=0):
        """武器文件路径 → 真正的弹药节点（bomb/rocket/torpedo）+ 所属树。

        容器（containers/*.blk，`container:b=true` + `blk` 引用）本身没有 bomb/rocket 块，
        必须按引用递归解出里面的真实弹药；否则 weaponmask/质量/伤害会沿用模板（通常是炸弹）
        的值（实测 LAU-115×AIM-120 被写成 weaponmask=12/2，正确应为 130）。解不出返回 (None, tree)。
        """
        try:
            tree = self.aces.load(rel)
        except Exception:
            return None, None
        return self._ammo_node_of_tree(tree, depth)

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

    def _mount_row_selftest(self, unit, row_name, row, unit_tree):
        """挂载行的写前自检（防「对局里弹药 0 发 / 列表里空行不可用」）：

        * 行名必须与载具 blk 里的预设名一一对应（游戏按 wpcost 键反查载具预设）；
        * 免费行（value<=0）不得带 maxCount / validIfBought —— 游戏用
          wp_get_weapon_max_count 读 maxCount，对局会按「0/maxCount」判弹药不足并拒绝出击
          （respawn.nut → msgbox/zero_ammo_warning）。原版 13353 条免费整机预设行都不带。
        """
        name = str(row_name or "")
        if not isinstance(row, dict):
            raise KeyError(f"挂载失败：wpcost 行 {name} 没建成，已中止")
        metas = set()
        wps = W.first(unit_tree, "weapon_presets")
        for p in W.all_of(wps, "preset"):
            if isinstance(p, dict):
                metas.add(str(W.gvt(p, "name") or ""))
        for slot in W.all_of(W.first(unit_tree, "WeaponSlots"), "WeaponSlot"):
            if not isinstance(slot, dict):
                continue
            for pr in W.all_of(slot, "WeaponPreset"):
                if isinstance(pr, dict):
                    metas.add(str(W.gvt(pr, "name") or ""))
        if name not in metas:
            raise KeyError(
                f"挂载失败：wpcost 行 {name} 在载具 {unit} 的预设里找不到同名条目"
                "（游戏里会是一行没有武器的空挂载），已中止")
        if (W.num_plain(W.gv(row, "value")) or 0) <= 0:
            for bad in ("maxCount", "validIfBought"):
                if W.gv(row, bad) is not None:
                    raise KeyError(
                        f"挂载失败：免费挂载行 {name} 不能带 {bad}"
                        "（对局会按弹药 0 发判定、拒绝出击），已中止")
        return True

    def touched_groups(self, changes):
        """changes → [{group, label, fields, stores, kinds}]（只列联动组，去重保序）。"""
        out = {}
        for ch in changes or []:
            if not isinstance(ch, dict):
                continue
            kind = str(ch.get("kind") or "")
            for g in self.CHANGE_GROUPS.get(kind, ()):
                meta = self.FIELD_LINKS.get(g) or {"cn": g, "fields": [], "stores": []}
                e = out.get(g)
                if e is None:
                    e = out[g] = {"group": g, "label": meta["cn"],
                                  "fields": list(meta["fields"]),
                                  "stores": list(meta["stores"]), "kinds": []}
                e["kinds"].append(kind)
        for e in out.values():
            e["kinds"] = sorted(set(e["kinds"]))
        return list(out.values())

    def _selector_match(self, cand, sel):
        for k, v in (sel or {}).items():
            got = W.gvt(cand, k)
            if k == "blk" or k.endswith("blk"):
                if not _same_blk(got, v):
                    return False
            elif str(got or "") != str(v):
                return False
        return True

    def _walk_targets(self, tree, segs):
        """按路径找顶层目标：返回 [(parent_node, field_name)]。"""
        results = []

        def step(node, i):
            if not isinstance(node, dict) or i >= len(segs):
                return
            name, sel = segs[i]
            if i == len(segs) - 1:
                if W.first(node, name) is not None:
                    results.append((node, name))
                return
            for cand in W.all_of(node, name):
                if isinstance(cand, dict) and self._selector_match(cand, sel):
                    step(cand, i + 1)

        step(tree, 0)
        return results

    def _set_field(self, parent, field, value):
        import copy as _copy
        if isinstance(value, bool):
            W.set_bool(parent, field, value)
        elif isinstance(value, int):
            W.set_int(parent, field, value)
        elif isinstance(value, float):
            W.set_float(parent, field, value)
        elif isinstance(value, str):
            W.set_str(parent, field, value)
        else:
            # blk 子树/Float2/Float4 等：按值对象整体写（limits / limitsTable / turret 骨头）
            parent[Name.of(field)] = [_copy.deepcopy(value)]

    def _validate_weapon_chain(self, unit, tree, weapon_rel, holders, unit_tree=None):
        """写盘前校验「武器链」：弹体存在 + 模型存在 + emitter 在模型节点里。

        链（任一层断 = 游戏丢弃整行，甚至整张挂载菜单打不开）：
          武器 blk → 弹药节点(bomb/rocket) → 弹体模型 mesh / bulletName → emitter(模型节点)

        拒绝写入的情形：
          * 武器树里既没有 bomb/rocket 也没有 container 引用（空武器）；
          * 炸弹/火箭 mesh 为空；container 的 blk 引用解不到真实弹药；
          * rocket 的 bulletName 指向不存在的弹体 blk；
          * 预设 Weapon 的 emitter 既不在模型节点名里、也不在该机现有预设的 emitter 集合里。
        """
        if not isinstance(tree, dict):
            raise KeyError(f"挂载失败：新武器 {weapon_rel} 不是合法 blk 树，已中止")
        # 弹药节点：直接用「已加载的树」解（此刻 weapon_rel 还没 put_new 进归档，不能 load(weapon_rel)），
        # 覆盖 bomb/rocket/torpedo/bullet[].rocket/container 引用/weaponPresets 预设文件 多种形态。
        node, atree = self._ammo_node_of_tree(tree)
        if not isinstance(node, dict):
            raise KeyError(
                f"挂载失败：{weapon_rel} 里解不出弹药节点（bomb/rocket/torpedo，container 也递归不到），"
                "游戏会把它当成空武器 → 已中止，未写入任何改动。")
        # 弹体模型：炸弹/火箭的 3D 资源名在武器根节点 mesh（容器看被引用弹药）
        mesh = (W.gvt(atree, "mesh") or "").strip() if isinstance(atree, dict) else ""
        if not mesh and not bool(W.gv(tree, "container")):
            raise KeyError(f"挂载失败：{weapon_rel} 缺 mesh（弹体模型名），"
                           "游戏里这一行会因弹体模型缺失被整行丢弃，已中止。")
        if mesh:
            names = self._grp_name_set()
            if names and mesh.lower() not in names:
                raise KeyError(
                    f"挂载失败：mesh={mesh} 在任何 .grp 模型包里都找不到"
                    "（弹体模型缺失 → 游戏整行丢弃挂载），已中止。")
        # 火箭/导弹的 bulletName 必须非空（游戏靠它认这发弹）；炸弹走 bulletType
        bn = (W.gvt(node, "bulletName") or "").strip()
        bt = (W.gvt(node, "bulletType") or "").strip()
        is_rocket = isinstance(W.rocket_of(tree), dict) if isinstance(tree, dict) else False
        if is_rocket and not bn and not bt:
            raise KeyError(f"挂载失败：{weapon_rel} 的 rocket 既没有 bulletName 也没有 bulletType，"
                           "游戏会 not found bullets，已中止。")
        # emitter：必须在模型节点里（或至少是该机现有预设用过的 emitter）
        existing = self._unit_emitters(unit_tree) if isinstance(unit_tree, dict) else set()
        nodes = self._model_node_names(unit)
        for pt in (holders or []):
            for w in W.all_of(pt, "Weapon"):
                if not isinstance(w, dict):
                    continue
                em = (W.gvt(w, "emitter") or "").strip()
                if not em:
                    raise KeyError(f"挂载失败：{unit} 的预设 Weapon 没有 emitter（模型挂点节点），已中止")
                low = em.lower()
                if nodes is not None and low in nodes:
                    continue
                if low in existing:
                    continue
                raise KeyError(
                    f"挂载失败：emitter={em} 不在 {unit} 的模型节点里（也不在该机任何现有预设里）。"
                    "这就是 J-35 那种「挂载菜单空白/整行丢弃」的根因，已中止，未写入任何改动。")
        return True

    def _align_wpcost_ammo_fields(self, ent, tree, node):
        """按新弹药的真实类别把 wpcost 条目里「串类别」的字段清掉，核弹补 yield。

        实测踩坑：给 Su-30SM2 挂核弹时，源条目回退到第一个 isWeaponForCustomSlot
        条目（KH-38MT），把 `atgmVisibilityType=infraRed` 抄进了炸弹行；预设的
        iconType 也照抄成 `missile_type_b_air_to_air`。核弹还缺 `totalNuclearYield`
        → 游戏按普通炸弹处理（但武器 iconType 是 bombs_heavy_nuke）。
        """
        if not isinstance(ent, dict) or not isinstance(node, dict):
            return ent
        bt = str(W.gvt(node, "bulletType") or "").lower()
        icon = str(W.gvt(node, "iconType") or "")
        is_aam = "aam" in bt
        is_atgm = "atgm" in bt
        is_bomb = "bomb" in bt
        drop = []
        if not is_aam:
            drop.append("aamGuidanceType")
        if not is_atgm:
            drop += ["atgmVisibilityType", "atgmVisibilityTypeInternal"]
        if not (is_bomb and "guided" in bt):
            drop.append("guidedBombVisibilityType")
        for k in drop:
            try:
                ent.pop(Name.of(k), None)
            except Exception:
                pass
        # 核弹：iconType=bombs_heavy_nuke 的武器必须在 wpcost 行里带 totalNuclearYield，
        # 否则 respawn/combat 的 isNuclearWeapon() 认不出它是核弹（按普通炸弹结算）。
        if icon == "bombs_heavy_nuke" or "nuke" in bt:
            y = W.num_plain(W.gv(node, "yield"))
            if y is None:
                y = W.num_plain(W.gv(node, "explosiveMass"))
                y = (float(y) / 1000.0) if y else None
            if y:
                W.set_int(ent, "totalNuclearYield", max(1, int(round(float(y)))))
        return ent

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
