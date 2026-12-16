# -*- coding: utf-8 -*-
"""app/store/readers/air.py —— R3b 机械拆分（方法体逐字符未改）。"""

from ...core import (
    AIR_DOCS, AV, Bool, CROSS_MANIFEST, DEV, ELECTRONICS, ELECTRONICS_NOTE, FIELD_DOCS,
    HIDDEN_BAD_PRE, HIDDEN_BAD_SUB, HIDDEN_PROP_KW, LO_DENSITY_STANDARD, LO_D_MAX_MM,
    LO_D_MIN_MM, LO_LD_MAX, LO_LD_MIN, LO_MATERIAL_CN, LO_SPEED_MAX, LO_SPEED_MIN, LO_WL_MAX,
    LO_WL_MIN, MESH, Name, Path, SYNC, W, _ELEC_KEYS, _GRP_NAMES_CACHE, _SYNC_BG, _air_section,
    _archive_fp, _cache_load, _cache_load_any, _cache_save, _catalog_br, _cls_from_catalog,
    _normalize_elec_entry, _preset_weapons, _wpcost_unit_node, cls_of_type, find_unit_image,
    json, lo_penetration, note, struct, threading, time,
)


class AirReaderMixin:
    """R3b 子 mixin（方法为空壳，行为由 Store 的 MRO 决定）。"""

    def _air_skin_materials(self, ac, groups):
        """从 DamageParts 分组反查该机用到的蒙皮材质（armorclasses.blk）。

        返回 {materials: 可编辑的基础材质（dural/dural7/…，带 armorThickness/armorThrough），
              composites: 复合材质（c_dural3/c_dural7，只读展示 mix）}。
        复合材质的等效厚度由基础材质决定，所以编辑基础材质即全局生效。
        """
        skin_names = set()
        for g in groups:
            if _air_section(g["group"]) == "skin":
                skin_names.add(g["group"])
        comps, bases = [], {}
        for name in sorted(skin_names):
            info = W.armorclass_info(ac, name) if ac is not None else None
            if info and info.get("kind") == "composite":
                comps.append({"name": name, "material": info})
                for k in info.get("mix", {}):
                    bases.setdefault(k, W.armorclass_info(ac, k) if ac is not None else None)
            else:
                bases.setdefault(name, info)
        return {
            "materials": [{"name": k, "material": bases[k]} for k in sorted(bases)],
            "composites": comps,
        }

    def _wing_arm(self, fm):
        """递归找 Aerodynamics/WingPlane 下的 Arm Float3 → [x,y,z]（主翼气动中心）。"""
        def _find(o):
            if isinstance(o, dict):
                for k, v in o.items():
                    if str(k) == "Arm" and not isinstance(v, (dict, list)):
                        try:
                            vals = [float(x) for x in v]
                            if len(vals) == 3:
                                return vals
                        except Exception:
                            pass
                    r = _find(v)
                    if r:
                        return r
            elif isinstance(o, list):
                for v in o:
                    r = _find(v)
                    if r:
                        return r
            return None
        return _find(W.first(fm, "Aerodynamics"))

    def _mesh_origin(self, unit, kind):
        """3D 预览物理原点：飞机 = 主翼气动中心（fmFile 的 WingPlane/Arm）。坦克/舰船由网格端算。"""
        if kind != "air":
            return None
        try:
            frel = self.air_fm_rel(unit)
            if not frel:
                return None
            return self._wing_arm(self.aces.load(frel))
        except Exception:
            return None

    def _air_engines(self, fm, is_heli=False):
        """飞机发动机（FM blk 的 EngineN/Main 或 EngineTypeN/Main）+ 质量（Mass 块）。

        直连式：bf-109z 用 Engine0/Engine1…/Main（Power/RPMNom/… 直接在里面）。
        类型式：EngineTypeN/Main 存真实引擎数据；EngineN 只是「挂载槽」（Type 指向
        EngineTypeN 序号、Main 只有 FuelSystemNum、另带 Nozzle0）。引擎台数 = EngineN 里
        Type 指向的 EngineTypeN **不是助推器(Booster=true)** 的实例数（RATO/JATO 助推器不算）。
        """
        engines = []
        # 1) 直连式 EngineN/Main（只有 Main 里真有 Power 的才算）
        for k in fm.keys():
            ks = str(k)
            if not ks.startswith("Engine") or not ks[6:].isdigit():
                continue
            node = W.first(fm, ks)
            if not isinstance(node, dict):
                continue
            m = W.first(node, "Main")
            if not isinstance(m, dict) or W.num_plain(W.gv(m, "Power")) is None:
                continue
            engines.append(self._eng_entry(ks, node, m))
        # 2) 类型式 EngineTypeN/Main：真实引擎数据在 EngineTypeN.Main，EngineN 只是「挂载槽」
        #    （Type 指向 EngineTypeN 序号，Main 只有 FuelSystemNum，另带 Nozzle0）。
        #    引擎台数 = EngineN 里 Type 指向的 EngineTypeN **不是助推器(Booster=true)** 的实例数。
        if not engines:
            etype = {}   # {序号: (是否助推器, node)}
            for k in fm.keys():
                ks = str(k)
                if not ks.startswith("EngineType") or not ks[10:].isdigit():
                    continue
                node = W.first(fm, ks)
                m = W.first(node, "Main") if isinstance(node, dict) else None
                if isinstance(m, dict) and W.num_plain(W.gv(m, "Power")) is not None:
                    b = W.gv(node, "Booster")
                    booster = bool(getattr(b, "value", b)) if b is not None else False
                    etype[int(ks[10:])] = (booster, node)
            real = []   # [(EngineN 序号, EngineTypeN 序号, EngineTypeN node)]
            for k in fm.keys():
                ks = str(k)
                if not ks.startswith("Engine") or not ks[6:].isdigit():
                    continue
                node = W.first(fm, ks)
                if not isinstance(node, dict):
                    continue
                t = W.num_plain(W.gv(node, "Type"))
                try:
                    ti = int(t)
                except (TypeError, ValueError):
                    continue
                info = etype.get(ti)
                if info is None or info[0]:   # 指向不存在的类型 / 助推器 → 不算真引擎
                    continue
                real.append((int(ks[6:]), ti, info[1]))
            if not real:
                # 兜底（全库实测不会走到：只有 EngineTypeN 没有 EngineN 挂载槽时才需要）
                types = sorted(etype.items(), key=lambda kv: kv[0])
                prop_count = sum(1 for k in fm.keys()
                                 if str(k).startswith("Propeller")
                                 and str(k)[len("Propeller"):].isdigit())
                count = prop_count or len([x for x in types if not x[1][0]]) or 1
                if types:
                    src_name = "EngineType%d" % types[0][0]
                    src_node = types[0][1]
                    for i in range(count):
                        engines.append(self._eng_entry("Engine%d" % i, src_node,
                                                       W.first(src_node, "Main"), src_name))
            else:
                for ei, ti, tnode in real:
                    engines.append(self._eng_entry("Engine%d" % ei, tnode,
                                                   W.first(tnode, "Main"),
                                                   "EngineType%d" % ti))
        ms = W.first(fm, "Mass")
        mass = {}
        if isinstance(ms, dict):
            for f in ("EmptyMass", "Takeoff", "MaxFuelMass0", "OilMass", "MaxNitro"):
                mass[f] = W.num_plain(W.gv(ms, f))
        return {"engines": engines, "mass": mass}

    def _air_perf(self, box):
        """飞机「发动机与质量」汇总 → 功重比 / 推重比（建议 1：按推重比联动的那组数）。

        推力取各发动机 Main/ThrustMax/ThrustMax0。**单位是 kgf**（wtlib 血泪规则：
        「飞机 Thrust 单位是牛顿（5000 kgf = 49000 N）」——实测 MiG-21bis 的 ThrustMax0=4040，
        按 4040 kgf ≈ 39.6 kN 算 T/W≈0.40，正好对上公开数据；按牛顿算只有 0.04，明显不对）。
        所以：推重比 T/W = 静态推力合计(kgf) ÷ 起飞质量(kg)，是无量纲比值。
        直升机/部分螺旋桨机的 ThrustMax0 只是象征值（AH-64E=150，算出来 0.014），
        用 twTrustworthy=False 标出来，界面据此禁用「按推重比联动」。
        """
        engs = box.get("engines") or []
        mass = box.get("mass") or {}
        power = 0.0
        thrust = 0.0
        for e in engs:
            try:
                power += float(e.get("power") or 0)
                thrust += float(e.get("thrustMax0") or 0)
            except (TypeError, ValueError):
                pass
        takeoff = mass.get("Takeoff")
        empty = mass.get("EmptyMass")
        fuel = mass.get("MaxFuelMass0")
        weight_kg = None
        for v in (takeoff, (empty or 0) + (fuel or 0) if (empty or fuel) else None):
            try:
                if v and float(v) > 0:
                    weight_kg = float(v)
                    break
            except (TypeError, ValueError):
                continue
        out = {"engineCount": len(engs), "powerTotal": round(power, 1) or None,
               "thrustTotal": round(thrust, 1) or None,
               "thrustN": round(thrust * self.G, 1) or None,
               "massTakeoff": takeoff, "massEmpty": empty, "massFuel": fuel,
               "weightN": round(weight_kg * self.G, 1) if weight_kg else None,
               "tw": None, "pw": None,
               "note": "推重比 T/W = 静态推力合计（kgf，ThrustMax0）÷ 起飞质量（kg）；"
                       "功重比 = 功率合计(马力) ÷ 起飞质量(t)。"}
        try:
            if weight_kg and thrust > 0:
                out["tw"] = round(thrust / weight_kg, 4)
        except (TypeError, ZeroDivisionError):
            pass
        try:
            if weight_kg and power > 0:
                out["pw"] = round(power / (weight_kg / 1000.0), 2)
        except (TypeError, ZeroDivisionError):
            pass
        # 螺旋桨机 / 直升机的 Main/ThrustMax0 往往只是象征值（实测 AH-64E = 150 kgf，
        # 算出来 T/W 0.014），当推重比用会得出荒唐结果 → 标记「这个字段不能当推重比用」。
        out["twTrustworthy"] = bool(out["tw"] and out["tw"] >= 0.05)
        return out

    def air_page(self, unit):
        kind, rel = self.unit_rel(unit)
        if not rel:
            raise KeyError(f"找不到载具 {unit}")
        if kind != "air":
            raise KeyError(f"{unit} 不是飞机（kind={kind}），飞机数据请用 /api/tank 或 /api/ammo")
        t = self.aces.load(rel)
        fm_rel, fm_tried = self.air_fm_rel(unit)
        if not fm_rel:
            raise KeyError(f"找不到该机的气动模型（{unit}）：试过 "
                           + "、".join(fm_tried or W.air_fm_candidates(unit))
                           + "；可在 /api/air 页面反馈该机型")
        fm = self.aces.load(fm_rel)
        ac_rel = self.aces.resolve(W.AIR_ARMORCLASS)
        ac = self.aces.load(ac_rel) if ac_rel else None

        groups = W.air_damage_groups(t)
        gsum = []
        n_armor = n_skin = 0
        for g in groups:
            mat = W.armorclass_info(ac, g["group"]) if ac is not None else None
            sec = _air_section(g["group"])
            if sec == "armor":
                n_armor += 1
            elif sec == "skin":
                n_skin += 1
            gsum.append({
                "group": g["group"], "section": sec, "material": mat,
                "parts": [{k: p.get(k) for k in ("name", "hp", "genericDamageMult",
                                                  "fireProtectionHp", "armorThickness",
                                                  "armorClass")}
                          for p in g["parts"]],
            })
        aero = W.air_aero_info(fm)
        n_parts = sum(len(g["parts"]) for g in gsum)
        # 问题 8：飞机部件也补中文名 / 位置 / 3D 可见性（与坦克同一套字段）
        _model_air = W.gvt(t, "model")
        for g in gsum:
            for p in g["parts"]:
                p.setdefault("group", g["group"])
            self._annotate_parts(g["parts"], unit, _model_air, "air")
        # fix309（只读阶段）：DamageEffects 受击切断规则（cut / 跨部件），按部件挂 effects/forcedBy
        try:
            _de = W.damage_effects(t)
        except Exception:
            _de = {"parts": {}, "forcedBy": {}, "order": [], "count": 0}
        for g in gsum:
            for p in g["parts"]:
                p["effects"] = _de["parts"].get(p["name"]) or {}
                p["forcedBy"] = _de["forcedBy"].get(p["name"]) or []
        _all_air_parts = [p for g in gsum for p in g["parts"]]
        n3d = sum(1 for p in _all_air_parts if p.get("in3d") is True)
        nno3d = sum(1 for p in _all_air_parts if p.get("in3d") is False)
        skin_materials = self._air_skin_materials(ac, groups)
        # 出击油量（起飞油量）：fm blk Mass 块（满油总量 MaxFuelMass0 + 各箱 tankN_capacity）
        fuel = W.air_fuel_info(fm)
        # 挂载预设：char/config/wpcost.blk → units/<unit>/weapons（炸弹/火箭/机炮挂点）
        payload = []
        max_flight = None
        wkey = self.wpcost_key(unit)
        if wkey:
            try:
                wc = self.char.load(W.WPC)
                node = W.first(wc, wkey)
                if isinstance(node, dict):
                    payload = W.wpcost_presets(node)
                    max_flight = W.num_plain(W.gv(node, "maxFlightTimeMinutes"))
            except Exception as e:
                note(f"读飞机挂载失败 {unit}: {e!r}")
        fuel["maxFlightTimeMinutes"] = max_flight
        # 最大挂载重量：机体 blk 顶层 WeaponSlots 的 maxloadMass（左/右控制台另有 Left/RightConsoles）
        # 实测：f_15e=11793 / f_16c_block_50=5420 / su_25=4400（kg）
        loadout_limits = {}
        _ws = W.first(t, "WeaponSlots")
        if isinstance(_ws, dict):
            for _f in ("maxloadMass", "maxloadMassLeftConsoles", "maxloadMassRightConsoles"):
                loadout_limits[_f] = W.num_plain(W.gv(_ws, _f))
        _eng_box = self._air_engines(fm, self._unit_is_heli(unit))
        return {
            "unit": unit, "name": self.unit_name(unit), "kind": kind, "blk": rel,
            "fmBlk": fm_rel, "materialBlk": ac_rel, "model": W.gvt(t, "model"),
            "armor": {"groups": gsum,
                      "materialBlk": ac_rel,
                      "materialShared": True,   # 材质是全局库，改一处影响所有飞机
                      # fix309：受击强制切断规则摘要（只读；完整规则在各 part.effects / part.forcedBy）
                      "damageEffects": {"count": _de.get("count", 0),
                                        "partCount": len(_de.get("parts") or {})}},
            "skinMaterials": skin_materials,     # 蒙皮等效厚度（③）
            "aero": aero,
            "engines": _eng_box,
            "perf": self._air_perf(_eng_box),    # 建议 1：功重比 / 推重比（界面显示+联动用）
            "fuel": fuel,
            "payload": payload,
            "loadoutLimits": loadout_limits,
            "wpcostKey": wkey,
            "br": _catalog_br(unit),
            "stats": {"groups": len(gsum), "parts": n_parts,
                      "armorGroups": n_armor, "skinGroups": n_skin,
                      "partsIn3d": n3d, "partsNo3d": nno3d,
                      "parts3dChecked": bool(_model_air) and (n3d + nno3d) > 0},
            "docs": AIR_DOCS,
        }

    def _air_cm_inject(self, tree, unit, key, on, kit):
        """给飞机注入/删除顶层 counterMeasures 的 ECM/IRCM kit。
        深拷贝真实 counterMeasure 条目骨架（源来自 B-52 ECM / AH-64 IRCM），只改 blk 字符串叶子。"""
        catalog = self._air_cm_catalog()
        stems = [m["stem"] for m in catalog[key]]
        meta = self._air_cm_meta or {}
        if on:
            kit = str(kit or "").strip()
            if kit not in stems:
                kit = stems[0] if stems else ""
            if not kit:
                raise KeyError(f"没有可用的 {key} kit")
            blk = W.AIR_CM_DIR + kit + ".blk"
            src_unit = "nt_b_52h" if key == "ecm" else "ah_64d_i_saraph"
            src_rel = self.aces.resolve("gamedata/flightmodels/" + src_unit + ".blk")
            src_tree = self.aces.load(src_rel) if src_rel else None
            src_cm = W.first(src_tree, "counterMeasures") if isinstance(src_tree, dict) else None
            cm = W.first(tree, "counterMeasures")
            if not isinstance(cm, dict):
                # 血泪规则：新建块必须 deepcopy 真实存在的同类块（这里用母机的 counterMeasures 块）。
                if not isinstance(src_cm, dict):
                    raise KeyError("没有可深拷贝的 counterMeasures 源块")
                cm = W.copy.deepcopy(src_cm)
                cm[Name.of("counterMeasure")] = []   # 清空骨架，避免把母机原有条目一起带进来
                tree[Name.of("counterMeasures")] = [cm]
            entry = None
            for e in W.all_of(src_cm, "counterMeasure") if isinstance(src_cm, dict) else []:
                if isinstance(e, dict):
                    entry = W.copy.deepcopy(e)
                    break
            if entry is None:
                raise KeyError("没有可深拷贝的 counterMeasure 源条目")
            W.set_str(entry, "blk", blk)
            cur = list(cm.get(Name.of("counterMeasure")) or [])
            cm[Name.of("counterMeasure")] = cur + [entry]
            return {"state": "on", "added": [blk]}
        removed = []
        seen = set()
        for it in W.air_countermeasure_info(tree):
            stem = it["stem"]
            if stem in seen:
                continue
            seen.add(stem)
            ty = (meta.get(stem.lower()) or {}).get("type") or ""
            if ty == key:
                n = W.air_countermeasure_remove(tree, stem)
                if n:
                    removed.append(f"{stem}×{n}")
        return {"state": "off", "removed": removed}
