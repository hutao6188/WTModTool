# -*- coding: utf-8 -*-
"""app/store/links/mounts.py —— A1 机械拆分（方法体逐字符未改）。"""

from ...core import (
    MESH, N, Name, PROGRAM_DIR, Path, SYNC, W, _archive_readable, _collect_field_options,
    _is_edited, _mp_scan_field_options, _pool_map, hashlib, json, note,
    _same_blk,
)

class MountsMixin:
    """A1 子 mixin（mounts）：方法体逐字符未改。"""

    def _hardpoint_item(self, blk, bullets):
        """把一条武器 blk 解析成挂点条目（容器会自动解出真实导弹/火箭）。
        容器条目额外带 container/ownDragCx/ref，供挂点视图编辑 dragCx。"""
        d = self._weapon_detail(blk)
        target = None
        own_dragcx = None
        ref_info = None
        ref = None
        total_bullets = None
        if d["exists"] and d["category"] == "container":
            # fix352：套娃总发数 = 每层容器 bullets 连乘（1 层 19，2 层 361，3 层 6859…）
            try:
                _tr = self.aces.load(self.aces.resolve(blk))
                _t = 1
                for _d in range(10):
                    _b = W.num_plain(W.gv(_tr, "bullets"))
                    if _b:
                        _t *= max(1, int(_b))
                    if not bool(W.gv(_tr, "container")):
                        break
                    _nb = W.gvt(_tr, "blk") or ""
                    _nr = self.aces.resolve(_nb) if _nb else None
                    if not _nr:
                        break
                    _tr = self.aces.load(_nr)
                total_bullets = _t
            except Exception:
                total_bullets = None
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
                        # fix352：嵌套套娃（container→container→…）→ 继续追到最内层真实弹药，
                        # 否则 2/3 层套娃的条目只显示内层容器路径、参数卡也是空的。
                        _seen = {str(grel).lower()}
                        for _ in range(8):
                            try:
                                if not (isinstance(target, dict) and target.get("exists") and target.get("category") == "container"):
                                    break
                                _r2 = self.aces.resolve(target.get("path") or ref)
                                if not _r2 or _r2.lower() in _seen:
                                    break
                                _seen.add(_r2.lower())
                                _g2 = self.aces.load(_r2)
                                _nxt = W.container_target(_g2, _r2)
                                if not _nxt:
                                    break
                                ref = _nxt
                                target = self._weapon_detail(ref)
                            except Exception:
                                break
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
        container_bullets = None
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
                _tot = total_bullets if total_bullets else n_bullets
                cn_name = base_cn + (f" ×{_tot}" if _tot else "")
                container_bullets = n_bullets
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
                "containerBullets": container_bullets,
                "totalBullets": total_bullets,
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
        """弹药架（ammoStowages）摘要：各架 shells/charges 的格数/容量合计/flags。

        实测结构（2.61.0.11）：
            ammoStowages/<stow>/shells|charges/<dmPart>/count = Int
            **同一 stow/group 可有多个 block**（fix297：M1A2 shells 3 块 18+6+18=42；
            虎王 H 3 块 22×10+36+12）—— 必须全部相加，否则只看到第一块（旧实现只取
            W.first(s, grp) → M1A2 只显示 18，与 bullets 42 对不上）。
            shells/firstStage = true            → 首发弹架（待发、装填快）
            shells/autoLoad = true 或 shells/autoloader = "xxx_dm" → 自动装弹机弹匣
        弹量 = 各格 count 之和（缺 count 的格旧口径按 1 显示）；total 与 bullets 关系见
        KB §86 / `app/kinds/ammo/belts.py::_sync_ammo_stowages`：
            Tiger II H 原名 22 格 firstStage + 36 + 12 格；T-34-85 20；AMX-13 弹匣 12；
            T-72 弹匣 22（+22 药筒）；BMP-1 40；Strv 103C 50。
        """
        st = W.first(tree, "ammoStowages")
        rows = []
        if not isinstance(st, dict):
            return rows
        skip = ("firstStage", "index", "autoLoad", "autoloader",
                "fireEvent", "explosionEvent", "wreckedPartId",
                "entityMunition", "damageEffect", "reloadTimeMult",
                "fireParamsPreset", "ammoLoadedInGun",
                "dstrElevatorDisablesShooting", "weaponTrigger",
                "fatalFire", "fatalExplosion")
        for sk in st.keys():
            s = W.first(st, str(sk))
            if not isinstance(s, dict):
                continue
            trig = W.gvt(s, "weaponTrigger")
            for grp in ("shells", "charges"):
                blks = [b for b in W.all_of(s, grp) if isinstance(b, dict)]
                if not blks:
                    continue
                slots = []
                first = False
                auto = False
                for g in blks:
                    first = first or bool(W.gvt(g, "firstStage"))
                    auto = auto or bool(W.gvt(g, "autoLoad")) or bool(W.gvt(g, "autoloader"))
                    for pk in g.keys():
                        if str(pk) in skip:
                            continue
                        node = W.first(g, str(pk))
                        if not isinstance(node, dict):
                            continue
                        cnt = W.gv(node, "count")      # gv 返回底层 int；gvt/num_plain 会变成 "Int(1)" 字符串
                        slots.append((str(pk), int(cnt) if isinstance(cnt, (int, float)) and not isinstance(cnt, bool) else 1))
                if not slots:
                    continue
                rows.append({
                    "stow": str(sk), "group": grp, "weaponTrigger": str(trig or ""),
                    "slots": len(slots),
                    "total": int(sum(v for _n, v in slots)),
                    "blocks": len(blks),
                    "firstStage": first,
                    "autoLoad": auto,
                })
        return rows

    def ammo_rack_index(self, unit):
        """弹药架格 ↔ 3D 子块（DM 部件）映射 —— fix297：3D 视图里点「弹药架」可直接看/改该格 count。

        返回 {dmPart名: {dm, stow, group, block, slotIndex, slotTotal, count, capacity,
                         bullets, triggers, blocks, mismatch}}；不在弹药架里的部件不出现。
        口径与 `app/kinds/ammo/belts.py::_sync_ammo_stowages` 一致：
          * 同 stow/group 可**多块**（M1A2 shells 3 块 18+6+18；虎王 H 3 块）→ 容量 = 全部 block 的 count 之和；
          * 缺 count 的格按 0 计（弹性格）；
          * bullets = 绑定到该架（weaponTrigger）的所有炮 `commonWeapons/Weapon.bullets` 之和（同 trigger 多门相加）；
          * mismatch: 'capacity<bullets'（会丢弹/打完不装填）/ 'capacity>bullets'（战局按 bullets 封顶）/''
        """
        try:
            _kind, rel = self.unit_rel(unit)
            t = self.aces.load(rel)
        except Exception:
            return {}
        ast = W.first(t, "ammoStowages")
        if not isinstance(ast, dict):
            return {}
        cw = W.first(t, "commonWeapons")
        wb = {}
        for w in (W.all_of(cw, "Weapon") if isinstance(cw, dict) else []):
            if not isinstance(w, dict):
                continue
            trg = str(W.gvt(w, "trigger") or "")
            bv = W.num_plain(W.gv(w, "bullets"))
            if trg and isinstance(bv, (int, float)) and not isinstance(bv, bool):
                wb[trg] = wb.get(trg, 0) + int(bv)

        def _blocks(node, name):
            for k in (node.keys() if isinstance(node, dict) else []):
                if str(k) == name:
                    raw = node.get(k)
                    if isinstance(raw, list):
                        return [x for x in raw if isinstance(x, dict)]
                    if isinstance(raw, dict):
                        return [raw]
            return []

        def _trigs(node):
            out = []
            for k in (node.keys() if isinstance(node, dict) else []):
                if str(k) != "weaponTrigger":
                    continue
                raw = node.get(k)
                vals = raw if isinstance(raw, list) else [raw]
                for x in vals:
                    v = getattr(x, "value", x)
                    if v:
                        out.append(str(v))
            return out

        out = {}
        for sk in ast.keys():
            sv = W.first(ast, str(sk))
            if not isinstance(sv, dict):
                continue
            st_trigs = _trigs(sv)
            for gt in ("shells", "charges"):
                blks = _blocks(sv, gt)
                if not blks:
                    continue
                trig_all = list(st_trigs)
                for b in blks:
                    for x in _trigs(b):
                        if x not in trig_all:
                            trig_all.append(x)
                total_bullets = sum(wb.get(x, 0) for x in trig_all)
                slots = []
                cap = 0
                for bi, b in enumerate(blks):
                    for pk in b.keys():
                        node = W.first(b, str(pk))
                        if not isinstance(node, dict):
                            continue
                        c = W.num_plain(W.gv(node, "count"))
                        c = int(c) if isinstance(c, (int, float)) and not isinstance(c, bool) else 0
                        cap += c
                        slots.append((bi, str(pk), c))
                mis = ""
                if total_bullets > 0:
                    if cap < total_bullets:
                        mis = "capacity<bullets"
                    elif cap > total_bullets:
                        mis = "capacity>bullets"
                for idx, (bi, nm, c) in enumerate(slots):
                    if nm in out:
                        continue          # 同名格（极少见）：取第一处
                    out[nm] = {"dm": nm, "stow": str(sk), "group": gt, "block": bi,
                               "slotIndex": idx, "slotTotal": len(slots), "count": c,
                               "capacity": cap, "bullets": total_bullets,
                               "triggers": trig_all, "blocks": len(blks),
                               "mismatch": mis}
        return out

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
