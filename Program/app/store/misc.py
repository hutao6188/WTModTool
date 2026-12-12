# -*- coding: utf-8 -*-
"""Store 方法 mixin：misc 域（69 个方法）。

只搬方法、不搬状态（ARCH-CONTRACT §3）：实例字段 / 类常量 / __init__ 留在 server.py 的
class Store。方法体里的 `self` 原样保留（含 staticmethod/classmethod 装饰器），
跨 mixin 调用走 MRO。

由 tools/split_backend.py 生成（阶段 C），勿手改。重新生成：
    python tools/split_backend.py --phase C --domain misc
"""
from ..core import (
    AIR_DOCS, AV, Bool, CROSS_MANIFEST, DEV, ELECTRONICS, ELECTRONICS_NOTE, FIELD_DOCS,
    HIDDEN_BAD_PRE, HIDDEN_BAD_SUB, HIDDEN_PROP_KW, LO_DENSITY_STANDARD, LO_D_MAX_MM,
    LO_D_MIN_MM, LO_LD_MAX, LO_LD_MIN, LO_MATERIAL_CN, LO_SPEED_MAX, LO_SPEED_MIN, LO_WL_MAX,
    LO_WL_MIN, MESH, Name, Path, SYNC, W, _ELEC_KEYS, _GRP_NAMES_CACHE, _SYNC_BG, _air_section,
    _archive_fp, _cache_load, _cache_load_any, _cache_save, _catalog_br, _cls_from_catalog,
    _normalize_elec_entry, _preset_weapons, _wpcost_unit_node, cls_of_type, find_unit_image,
    json, lo_penetration, note, struct, threading, time,
)


class MiscMixin:
    """misc 域方法（机械搬运，语义未改）。"""

    def _warm_meta(self):
        """后台读坦克/飞机的 blk type 补全分类（舰船已在索引期按 catalog/ID 定好）。

        **让路规则**：每解一份 unit blk 会占住 Package 的归档锁 ~16ms。如果这时正好有别的
        视图在重建缓存（弹药库/弹药目录/挂架库，都是上千次 load），两边抢锁会把 6s 的构建
        拖到 35~45s（实测）。所以只要有 SYNC.running 就让路，等它建完再继续 —— 反正分类是
        后台任务，晚几秒不影响任何操作。
        """
        self.meta["running"] = True
        _fp0 = _archive_fp()          # 记住开工时的数据指纹
        try:
            for i, u in enumerate(self.units):
                if u["cls"]:
                    continue
                while SYNC.running:
                    time.sleep(0.1)
                try:
                    t = self.aces.load(u["blk"])
                    if u["kind"] == "air" and any(str(k) == "helicopter" for k in t.keys()):
                        # 直升机 unit blk 顶层有 helicopter 块（实测 ah_1g/ah_mk1/a_129_d 都有，
                        # me-262a-1a 没有），且 type 字段全写 typeFighter → 这里单独修正。
                        # catalog class=exp_helicopter 已在索引期归入 helicopter，这里再用
                        # blk 复核一遍（覆盖 catalog 极少数误标）。
                        u["kind"] = "helicopter"
                        u["cls"] = "直升机"
                    else:
                        u["cls"] = cls_of_type(W.gvt(t, "type"))
                except Exception:
                    u["cls"] = _cls_from_catalog(u["id"]) or "其他"
                self.meta["done"] = i + 1
        finally:
            self.meta["running"] = False
            note("载具分类已就绪")
            # 全部算完才落盘（中途被杀就下次重算，绝不把半成品写成"完整"缓存）；
            # 算的过程中归档又变了（玩家又装了一次）→ 不写，避免把旧数据标成新指纹。
            try:
                if self.meta.get("total", 0) > 0 and self.meta.get("done", 0) >= self.meta["total"]:
                    if _archive_fp() == _fp0:
                        _cache_save("units", _fp0,
                                    {"units": self.units, "complete": True})
                    else:
                        note("载具分类：计算期间归档又变了 → 本次结果不落盘（下次启动重建）")
            except Exception:
                pass

    def _fm_has_engine(self, rel):
        """该 blk 是否像飞行模型（顶层有 Engine/EngineType/Propeller/Transmission 键）。

        用于把脏 fmFile（指向 weaponPresets / weapons / 贴图名 / 炸弹名 等非 FM 文件）
        挡在 air_fm_rel 之外：f_35a 的 fmFile 曾被写成 weaponPresets/sb2u_2_100lbs.blk，
        能 resolve 到文件但没有引擎键，直接返回会给 /api/air 报 0 台引擎。
        """
        try:
            t = self.aces.load(rel)
        except Exception:
            return False
        if not isinstance(t, dict):
            return False
        for k in t.keys():
            s = str(k)
            if s.startswith("Engine") or s.startswith("Propeller") or s.startswith("Transmission"):
                return True
        return False

    def _add_to_range(self, shop, country, branch, unit, rank=None, premium=False):
        """把 unit 放进某国某分支的 range。

        premium=True 时放进**独立的高级载具块**（range 变成 list 的第二项，
        节点带 reqAir:""），主研发线一条不动，避免把科技树排版弄乱。
        """
        cnode = W.first(shop, country)
        if not isinstance(cnode, dict):
            raise KeyError(f"shop.blk 没有 {country}")
        bnode = W.first(cnode, branch)
        if not isinstance(bnode, dict):
            bnode = {}
            cnode[Name.of(branch)] = [bnode]
        rng = W.first(bnode, "range")
        if rng is None:
            rng = {}
            bnode[Name.of("range")] = [rng]
        blocks = rng if isinstance(rng, list) else [rng]
        target = blocks[0] if blocks else {}
        if premium:
            # 找已有的高级块（所有节点都带 reqAir 且为空）
            prem_blk = None
            for blk in blocks[1:]:
                if isinstance(blk, dict) and blk:
                    prem_blk = blk
                    break
            if prem_blk is None:
                prem_blk = {}
                if isinstance(rng, list):
                    rng.append(prem_blk)
                else:
                    bnode[Name.of("range")] = [rng, prem_blk]
            target = prem_blk
        # 模板：同块第一条
        tmpl = None
        for k0 in list(target.keys()):
            v0 = W.first(target, k0)
            if isinstance(v0, dict):
                tmpl = v0
                break
        nv = W.copy.deepcopy(tmpl) if isinstance(tmpl, dict) else {}
        W.set_int(nv, "rank", int(float(rank)) if rank not in (None, "") else 1)
        if premium:
            W.set_str(nv, "reqAir", "")
        target[Name.of(unit)] = [nv]
        return {"block": "premium" if premium else "main", "rank": rank}

    # ------------------------------------------------------------ 跨国复制清单
    def _cross_load(self):
        try:
            return json.loads(CROSS_MANIFEST.read_text(encoding="utf-8"))
        except Exception:
            return []

    def _cross_find(self, cid):
        for it in self._cross_load():
            if it.get("id") == cid:
                return it
        return None

    @staticmethod
    def _cross_int(node, default=0):
        try:
            return int(node)
        except Exception:
            pass
        for s in (str(node), repr(getattr(node, "value", ""))):
            digits = "".join(ch for ch in s if ch.isdigit() or ch == "-")
            if digits and digits not in ("-",):
                try:
                    return int(digits)
                except Exception:
                    pass
        return default

    # ------------------------------------------------------------ 隐藏载具批量进高级栏
    def _hidden_drop_reason(self, unit, include_props=False):
        """隐藏单位该不该排除；返回原因（空串=保留）。"""
        low = str(unit.get("id") or "").lower()
        if not low:
            return "没有 id"
        if low.startswith("mod_"):
            return "工具自己生成的 mod 单位（不是游戏原生隐藏载具）"
        for sub in HIDDEN_BAD_SUB:
            if sub in low:
                return "id 含 %s" % sub
        for pre in HIDDEN_BAD_PRE:
            if low.startswith(pre):
                return "id 以 %s 开头" % pre
        kind = str(unit.get("kind") or "")
        if kind == "human":
            return "human（步兵/飞行员武器单位，不是载具，mod API 无对应资源家族）"
        if kind not in ("tank", "air", "ship", "helicopter"):
            return "未知类型 %r" % kind
        if not include_props and any(kw in low for kw in HIDDEN_PROP_KW):
            return "场景道具/残骸/车厢（不是可驾驶载具）"
        return ""

    def attachables_list(self):
        """装饰品清单（给「爆反装饰装甲」选择母体用）：char:config/attachable.blk 里、
        且 aces 有对应 gamedata/attachables/<id>.blk 的条目。带 category/limit/costGold。"""
        out = []
        try:
            ab = self.char.load("config/attachable.blk")
        except Exception as e:
            return {"items": [], "error": str(e)[:160]}
        for k in ab.keys():
            name = str(k)
            rel = None
            try:
                rel = self.aces.resolve("gamedata/attachables/%s.blk" % name)
            except Exception:
                rel = None
            if not rel:
                continue
            e = W.first(ab, name)
            item = {"id": name, "category": "", "limit": None, "costGold": None,
                    "hideUntilUnlocked": False}
            if isinstance(e, dict):
                item["category"] = str(W.gvt(e, "category") or "")
                item["limit"] = W.num_plain(W.gv(e, "limit"))
                item["costGold"] = W.num_plain(W.gv(e, "costGold"))
                item["hideUntilUnlocked"] = bool(W.gv(e, "hideUntilUnlocked"))
            out.append(item)
        out.sort(key=lambda x: (x["category"] or "", x["id"]))
        return {"items": out, "count": len(out)}

    def explosives_page(self):
        """装药类型能量密度表：gamedata/damage_model/explosive.blk → explosiveTypes/<name>/。
        返回 [{name, strengthEquivalent, brisanceEquivalent, strengthEquivalentUnderwater}]。
        这是「相对 TNT」的系数：tnt=1.0 / rdx=1.6 / comp_b=1.31 / torpex=1.6。"""
        return self._cached_view("explosives", self._build_explosives_page, "装药能量表")

    def _build_explosives_page(self):
        rel = self.aces.resolve(W.EXPLOSIVE_BLK)
        if not rel:
            return {"blk": W.EXPLOSIVE_BLK, "types": [], "error": "找不到 explosive.blk"}
        tree = self.aces.load(rel)
        return {"blk": rel, "types": W.explosive_types(tree)}

    def overheat_page(self):
        """炮管过热表（全局）：gamedata/flightmodels/dm/overheat.blk →
        arcade/realistic/hardcore 三个模式的 gunOverheatTime（过热时间）/ gunOverheatCooldownTime
        （过热后冷却）/ gunCooldownTime（普通冷却）/ gunTempAfterOverheat（过热后剩余温度）。
        全局表，改一处影响所有载具。"""
        rel = self.aces.resolve(W.OVERHEAT_BLK)
        if not rel:
            return {"blk": W.OVERHEAT_BLK, "modes": {}, "error": "找不到 overheat.blk"}
        tree = self.aces.load(rel)
        modes = {}
        for mname in ("arcade", "realistic", "hardcore"):
            m = W.first(tree, mname)
            if not isinstance(m, dict):
                continue
            modes[mname] = {
                "gunOverheatTime": W.num_plain(W.gv(m, "gunOverheatTime")),
                "gunOverheatCooldownTime": W.num_plain(W.gv(m, "gunOverheatCooldownTime")),
                "gunCooldownTime": W.num_plain(W.gv(m, "gunCooldownTime")),
                "gunTempAfterOverheat": W.num_plain(W.gv(m, "gunTempAfterOverheat")),
            }
        return {"blk": rel, "modes": modes}

    def _stale_serve(self, name, fp, builder, label, extra=None, attr=None):
        """stale-while-revalidate 的「先给旧值 + 后台重建」半边。

        指纹对不上（装机/回滚/工具更新/游戏更新）时**不再**让玩家干等重建：
          1. 立刻返回上一次成功落盘的结果（`_cache_load_any`，毫秒级）；
          2. 后台线程按新指纹重建并落盘；
          3. 重建期间若指纹又变了（玩家又装了一次 / 游戏更新）→ **丢弃本次结果**，
             绝不用过期数据覆盖缓存；
          4. `attr` 给内存缓存属性名：重建成功后把它置 None，下一次请求就会重新读盘
             拿到新值（同一会话里也能在后台建完后自动变新）。
        返回 True 表示已接手（调用方应直接返回旧值）；重复请求不会重复建。
        """
        if builder is None:
            return False
        lock = getattr(self, "_reval_lock", None)
        if lock is None:
            lock = self._reval_lock = threading.RLock()
        with lock:
            busy = getattr(self, "_revalidating", None)
            if busy is None:
                busy = self._revalidating = set()
            if name in busy:
                return True                     # 已有同视图在后台重建
            busy.add(name)

        def _bg():
            _SYNC_BG.on = True
            _t0 = time.time()
            try:
                # 前台还有别的构建在跑（用户正在正常等待的那个）→ 先让路，别抢归档锁
                while SYNC.running:
                    time.sleep(0.2)
                val = builder()
                now = _archive_fp(extra)
                if now != fp:
                    note("%s：后台重建期间归档/代码又变了，本次结果丢弃（下次请求再建）" % label)
                    return
                # 内存里还有未装机的改动时不落盘（否则会把临时态固化成缓存）
                if not (getattr(self.aces, "edited", None)
                        or getattr(self.char, "edited", None)):
                    _cache_save(name, fp, val)
                if attr:
                    setattr(self, attr, None)   # 下次请求重新读盘 → 自动用上新值
                note("%s：后台重建完成，用时 %.1fs（下次读取即为最新）"
                     % (label, time.time() - _t0))
            except Exception as e:
                note("%s：后台重建失败（沿用旧缓存，不影响使用）：%r" % (label, e))
            finally:
                _SYNC_BG.on = False
                with lock:
                    busy.discard(name)

        try:
            threading.Thread(target=_bg, daemon=True).start()
        except Exception as e:
            with lock:
                busy.discard(name)
            note("%s：后台重建线程创建失败（改为前台构建）：%r" % (label, e))
            return False
        return True

    def _cached_view(self, name, builder, label, extra=None, stale_ok=True, attr=None):
        """只读视图的统一缓存入口（/api/ammo-catalog、rack-library、units …）。

        * 命中：直接读 `cache/<name>.json`（实测 5~20ms）→ 秒开，不解析归档；
        * 指纹不匹配但**有旧缓存**：立刻返回旧值 + 后台按新指纹重建（stale-while-revalidate）；
          玩家装机后重新打开界面不再卡 60~70 秒，只是先看到上一次的数据，后台建完自动更新；
        * 完全没有缓存（首次运行）：前台构建（可用 SYNC 报进度），完成后原子落盘；
        * `attr`：内存缓存属性名（如 "_ammo_cat"），后台重建成功后置 None 让下次读盘取新值。
        """
        fp = _archive_fp(extra)
        hit = _cache_load(name, fp)
        if hit is not None:
            return hit
        if stale_ok:
            old = _cache_load_any(name)
            if old is not None:
                if self._stale_serve(name, fp, builder, label, extra, attr):
                    return old
        SYNC.begin(name, label, 0)
        try:
            val = builder()
        finally:
            SYNC.finish(label + "已同步")
        # P1-9：有未装机的内存改动时不落盘（同上，避免把临时态固化成缓存）
        if not (getattr(self.aces, "edited", None) or getattr(self.char, "edited", None)):
            _cache_save(name, fp, val)
        return val

    def _warm_rack_lib(self):
        """后台预热挂架库（首次打开「新增复合挂架」不卡）。"""
        self._warm("rack_lib", "挂架库（containers 分类）", self.rack_library)

    def _warm_elec(self):
        """后台预热电子设备源映射（首次勾选电子模块/设备注入不卡，扫描 wpcost 约 1 分钟）。"""
        self._warm("elec", "电子设备源映射", self._ensure_elec_sources)

    def _warm_avionics(self):
        """后台预热航电型号目录（首次打开航电页不卡，扫 gamedata/sensors/*.blk 约 2 分钟）。"""
        self._warm("avionics", "航电型号目录", self._ensure_avionics)

    # ---------------- 干扰物发射器（飞机热焰弹/箔条）
    def _countermeasures(self, t):
        """飞机 blk → 该机引用的干扰物发射器（countermeasure_*.blk），按 blk 合并。

        返回 [{name, blk, path, exists, summary{bullets/bulletsCluster/shotFreq/dragCx/mass/reloadTime},
              error, mounts:[{bullets, slotIndex, tier, preset, external, source}]}]。
        """
        out, byblk = [], {}
        for w in W.weapons_of_unit(t, self.aces):
            blk = w["blk"] or ""
            if not W.is_countermeasure_blk(blk):
                continue
            key = blk.lower()
            g = byblk.get(key)
            if g is None:
                grel = self.aces.resolve(blk)
                summary, error = {}, None
                if grel:
                    try:
                        summary = W.countermeasure_summary(self.aces.load(grel))
                    except Exception as e:
                        error = repr(e)
                g = {"blk": blk, "path": grel, "exists": bool(grel),
                     "summary": summary, "error": error, "mounts": []}
                byblk[key] = g
                out.append(g)
            g["mounts"].append({"bullets": w["bullets"], "slotIndex": w["slotIndex"],
                                "tier": w["tier"], "preset": w["preset"],
                                "external": w["external"], "source": w["source"]})
        for g in out:
            raw = (g["path"] or g["blk"]).rsplit("/", 1)[-1]
            g["name"] = raw[:-4] if raw.lower().endswith(".blk") else raw
        return out

    # ---------------- 飞机蒙皮材质反查（③）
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

    # ---------------- 装甲 / 动力
    @staticmethod
    def _trans_theory(t):
        """按 WT 传动模型算「理论极速」（km/h）：

            v = maxRPM × (2π/60) × driveGearRadius × 3.6 ÷ (档位比 × mainGearRatio × sideGearRatio)

        实测校验（BT-5）：maxRPM=1650、driveGearRadius=0.25、main=1.88、side=4.4、
        R 档 -1.89 → 9.9 km/h ≈ 游戏内倒车 10；F 最高档 0.371 → 50.7 km/h
        （顶层 maxFwdSpeed=75 只是引擎每帧封顶，所以"改 maxFwdSpeed 不提速"）。
        """
        try:
            vp = W.first(t, "VehiclePhys")
            mech = W.first(vp, "mechanics") if isinstance(vp, dict) else None
            eng = W.first(vp, "engine") if isinstance(vp, dict) else None
            rpm = W.num_plain(W.gv(eng, "maxRPM")) if isinstance(eng, dict) else None
            r = W.num_plain(W.gv(mech, "driveGearRadius")) if isinstance(mech, dict) else None
            main = W.num_plain(W.gv(mech, "mainGearRatio")) if isinstance(mech, dict) else None
            side = W.num_plain(W.gv(mech, "sideGearRatio")) if isinstance(mech, dict) else None
            gr = W.first(mech, "gearRatios") if isinstance(mech, dict) else None
            ratios = [W.num_plain(x) for x in W.all_of(gr, "ratio")] if isinstance(gr, dict) else []
            fwd = [x for x in ratios if isinstance(x, (int, float)) and x > 0]
            rev = [x for x in ratios if isinstance(x, (int, float)) and x < 0]
            main = main or 1.0
            side = side or 1.0
            k = (2 * 3.141592653589793 / 60) * 3.6          # rpm → rad/s → km/h 系数
            def kmh(ratio):
                if not (rpm and r and ratio):
                    return None
                return round(rpm * k * r / (abs(ratio) * main * side), 2)
            top = min(fwd) if fwd else None            # 传动比最小 = 速度最高档
            return {"rpm": rpm, "driveGearRadius": r, "mainGearRatio": main,
                    "sideGearRatio": side, "ratios": ratios,
                    "topRatio": top, "revRatio": max(rev) if rev else None,
                    "fwdKmh": kmh(top), "revKmh": kmh(max(rev) if rev else None)}
        except Exception:
            return {}

    def _transmission_info(self, t):
        """传动系统（给 UI）：

        * 顶层 maxFwdSpeed/maxRevSpeed/maxAngSpeed —— **物理封顶**，改高一般不提速；
        * VehiclePhys/mechanics —— driveGearRadius（驱动轮半径）、mainGearRatio（主减速比）、
          sideGearRatio（侧减速比）、maxBrakeForce（最大制动力）、steerType（转向类型）、
          gearRatios/ratio（档位比，负=倒、0=空、正=前进）；
        * theory —— 按上面这些算出来的**理论极速**，改完能立刻看到"到底快了多少"。
        """
        mech = W.first(W.first(t, "VehiclePhys"), "mechanics")
        gr = W.first(mech, "gearRatios") if isinstance(mech, dict) else None
        ratios = [W.num_plain(x) for x in W.all_of(gr, "ratio")] if isinstance(gr, dict) else []
        return {
            "maxFwdSpeed": W.num_plain(W.gv(t, "maxFwdSpeed")),
            "maxRevSpeed": W.num_plain(W.gv(t, "maxRevSpeed")),
            "maxAngSpeed": W.num_plain(W.gv(t, "maxAngSpeed")),
            "gearRatios": ratios,
            "driveGearRadius": W.num_plain(W.gv(mech, "driveGearRadius")),
            "mainGearRatio": W.num_plain(W.gv(mech, "mainGearRatio")),
            "sideGearRatio": W.num_plain(W.gv(mech, "sideGearRatio")),
            "maxBrakeForce": W.num_plain(W.gv(mech, "maxBrakeForce")),
            "steerType": W.gvt(mech, "steerType"),
            "theory": self._trans_theory(t),
        }

    def _optics_info(self, t):
        """炮镜/望远镜放大倍率（FOV 越小 = 倍率越高）。
        cockpit 块 = 炮手镜；commanderView 块 = 车长镜/周视镜。"""
        def zoom_of(block_name):
            b = W.first(t, block_name)
            if not isinstance(b, dict):
                return None
            return {
                "zoomOutFov": W.num_plain(W.gv(b, "zoomOutFov")),
                "zoomInFov": W.num_plain(W.gv(b, "zoomInFov")),
            }
        return {"gunner": zoom_of("cockpit"), "commander": zoom_of("commanderView")}

    def _smoke_grenade_of(self, wn, source="modification"):
        """一个 triggerGroup=smoke 的 Weapon 节点 → 烟雾弹摘要（数量/齐射 + 发射器 rocket 参数）。

        mod 路径（改装件 effects）与 commonWeapons 路径共用这一段：
        发射器 blk 的 rocket/smokeShellRad=范围、smokeTime=持续时间、smokeActivateTime=激活延迟。
        """
        launcher_blk = W.gvt(wn, "blk") or ""
        g = {"exists": True, "source": source,
             "count": W.num_plain(W.gv(wn, "bullets")),
             "salvo": W.num_plain(W.gv(wn, "salvo")),
             "salvoDelay": W.num_plain(W.gv(wn, "salvoDelay")),
             "launcherBlk": launcher_blk,
             "launcherShared": True}
        lrel = self.aces.resolve(launcher_blk) if launcher_blk else None
        if lrel:
            try:
                lt = self.aces.load(lrel)
                rk = W.first(lt, "rocket")
                if isinstance(rk, dict):
                    g["smokeShellRad"] = W.num_plain(W.gv(rk, "smokeShellRad"))
                    g["smokeTime"] = W.num_plain(W.gv(rk, "smokeTime"))
                    g["smokeActivateTime"] = W.num_plain(W.gv(rk, "smokeActivateTime"))
                    nm = W.gvt(rk, "bulletName")
                    if nm:
                        g["bulletName"] = nm
            except Exception as e:
                note(f"读烟雾发射器 {launcher_blk} 失败: {e!r}")
        return g

    def _smoke_info(self, t):
        """坦克烟雾系统：抛射烟雾弹 / 炮射烟雾弹 / 引擎烟(ESS) 三块。
        拆包依据：
          * 抛射：modifications/tank_smoke_screen_system_mod/effects/commonWeapons/Weapon[triggerGroup=smoke]
            **或** 直接挂在 commonWeapons/Weapon（P1-2：M1A2 SEP 全家族 / 挑战者2 多切斯特 /
            黑豹 II / TOG II 等 21 台车是这种写法，原来一律显示「本车没有抛射烟雾弹」）
            → bullets=数量, salvo=齐射；发射器 blk 的 rocket/smokeShellRad=范围, smokeTime=持续时间,
            smokeActivateTime=激活延迟（发射器 blk 是全库共享，改它要 clone 成 _user）。
          * 炮射：主炮 blk 顶层以改装名为 section，bullet.bulletType 含 smoke（如 105mm_us_M416_Smoke）
            → bullet.smokeShellRad=范围, bullet.smokeTime=发烟时长, bullet.bulletCount=数量。
          * 引擎烟：载具 blk 顶层 smokeScreenRad/smokeScreenEffectTime/smokeScreenActivateTime
            + modifications/tank_engine_smoke_screen_system（空 section = 该车有 ESS）。
        """
        info = {"grenade": {"exists": False}, "cannon": [], "engine": {"available": False}}
        mods = W.first(t, "modifications")
        sm = W.first(mods, "tank_smoke_screen_system_mod") if isinstance(mods, dict) else None
        if isinstance(sm, dict):
            eff = W.first(sm, "effects")
            cw = W.first(eff, "commonWeapons") if isinstance(eff, dict) else None
            for wn in W.all_of(cw, "Weapon") if isinstance(cw, dict) else []:
                if not isinstance(wn, dict):
                    continue
                if (W.gvt(wn, "triggerGroup") or "").lower() != "smoke":
                    continue
                info["grenade"] = self._smoke_grenade_of(wn, "modification")
                break
        if not info["grenade"].get("exists"):
            # P1-2 回退：车载 commonWeapons 里找烟雾发射器（triggerGroup=smoke，
            # 或 blk 名同时含 smoke 与 launcher/mortar —— 老数据两种写法都有）
            cw_all = W.first(t, "commonWeapons")
            for wn in (W.all_of(cw_all, "Weapon") if isinstance(cw_all, dict) else []):
                if not isinstance(wn, dict):
                    continue
                launcher_blk = (W.gvt(wn, "blk") or "").lower()
                is_smoke = (W.gvt(wn, "triggerGroup") or "").lower() == "smoke"
                if not is_smoke and not ("smoke" in launcher_blk
                                         and ("launcher" in launcher_blk or "mortar" in launcher_blk)):
                    continue
                info["grenade"] = self._smoke_grenade_of(wn, "commonWeapons")
                info["grenade"]["note"] = ("本车烟雾发射器直接挂在 commonWeapons/Weapon（不是改装件），"
                                           "游戏里默认就有，不需要装改装件")
                break
        wpn = W.first(W.first(t, "commonWeapons"), "Weapon")
        if isinstance(wpn, dict):
            cblk = W.gvt(wpn, "blk") or ""
            crel = self.aces.resolve(cblk) if cblk else None
            if crel:
                ct = self.aces.load(crel)
                for k in ct.keys():
                    e = W.first(ct, k)
                    if not isinstance(e, dict):
                        continue
                    b = W.first(e, "bullet")
                    if not isinstance(b, dict):
                        continue
                    if "smoke" not in (W.gvt(b, "bulletType") or "").lower():
                        continue
                    info["cannon"].append({
                        "modName": str(k),
                        "bulletName": W.gvt(b, "bulletName") or "",
                        "bulletCount": W.num_plain(W.gv(b, "bulletCount")),
                        "smokeShellRad": W.num_plain(W.gv(b, "smokeShellRad")),
                        "smokeTime": W.num_plain(W.gv(b, "smokeTime")),
                        "smokeActivateTime": W.num_plain(W.gv(b, "smokeActivateTime")),
                        "cannonBlk": cblk,
                    })
        if isinstance(mods, dict) and W.first(mods, "tank_engine_smoke_screen_system") is not None:
            info["engine"]["available"] = True
        info["engine"].update({
            "rad": W.num_plain(W.gv(t, "smokeScreenRad")),
            "effectTime": W.num_plain(W.gv(t, "smokeScreenEffectTime")),
            "activateTime": W.num_plain(W.gv(t, "smokeScreenActivateTime")),
            "fx": W.gvt(t, "smokeScreenFx"),
            "dmPart": W.gvt(t, "smokeScreenDmPart"),
        })
        return info

    def _annotate_parts(self, parts, unit, model, kind="tank"):
        """问题 8：给部件清单补「可读中文名 / 在车上哪个位置 / 3D 里有没有独立模型」。

        * cn       = 中文名（wtlib.part_cn，单一事实来源，前端不再另维护规则表）
        * where    = 位置提示（如「炮塔」「车体内部（设备舱）」）
        * in3d     = True 有独立网格 / False 只有伤害模型条目、3D 里看不到 / None 未能检测
        * in3dWhere= 来源层（dmg / collision / xray），前端可显示「需开 X 光才可见」

        3D 可见性只解模型节点名（不解顶点），单台 10~60ms 且按单位缓存；失败不阻断页面。
        """
        idx = None
        try:
            idx = MESH.parts3d_map(unit, model, kind)
        except Exception as e:
            note("3D 部件索引失败 %s：%r" % (unit, e))
        for p in parts:
            # P1-3：容器里的部件 name 带前缀（submodule/ex_armor_01_dm），
            # 中文名/位置/3D 匹配都要用叶子名，否则规则全不命中。
            nm = str(p.get("leaf") or p.get("name") or "")
            grp = str(p.get("group") or "")
            p["cn"] = W.part_cn(nm)
            p["groupCn"] = W.group_cn(grp)
            p["where"] = W.part_where(nm, grp, str(p.get("zone") or ""))
            if idx is None:
                p["in3d"] = None
                p["in3dWhere"] = []
                p["in3dMatch"] = ""
            else:
                ok, srcs, match = MESH.part_in3d(nm, idx)
                p["in3d"] = ok
                p["in3dWhere"] = srcs
                p["in3dMatch"] = match
        return parts

    def tank_page(self, unit):
        kind, rel = self.unit_rel(unit)
        if not rel:
            raise KeyError(f"找不到载具 {unit}（tankmodels / ships / flightmodels / humans 都没有）")
        t = self.aces.load(rel)
        top, groups, parts = W.armor_parts(t, kind=kind)
        # 问题 8：给每个部件补「中文名 / 在车上哪个位置 / 3D 里有没有独立模型」
        model = W.gvt(t, "model")
        self._annotate_parts(parts, unit, model, kind)
        n_3d = sum(1 for p in parts if p.get("in3d") is True)
        n_no3d = sum(1 for p in parts if p.get("in3d") is False)
        eng = W.first(W.first(t, "VehiclePhys"), "engine")
        wpn = W.first(W.first(t, "commonWeapons"), "Weapon")
        gsum = [{"group": g["group"], "groupCn": W.group_cn(g["group"]),
                 "defaults": g["defaults"],
                 "own": g.get("own") or {},
                 "topDefaults": g.get("top") or {},
                 "internal": g["group"].lower() in W.INTERNAL_GROUPS
                             or (kind == "ship" and g["group"].lower() in W.SHIP_INTERNAL_GROUPS),
                 "count": len(g["parts"]),
                 "withArmor": sum(1 for p in g["parts"] if "armorThickness" in p["own"])}
                for g in groups]
        shown = [p for p in parts
                 if not p["internal"] and not p["nonArmor"]]
        ship_weapons = None
        old_format = False
        old_materials = []
        old_weapons = []
        if kind == "ship":
            cw = W.first(t, "commonWeapons")
            old_format = not isinstance(cw, dict)
            if old_format:
                # 旧格式驱逐舰：DamageParts 是「材质类」分组（steel/armor40，同飞机），
                # 装甲厚度在全局材质库 armorclasses.blk；武器是顶层 weapon×N。
                ac_rel = self.aces.resolve(W.AIR_ARMORCLASS)
                ac = self.aces.load(ac_rel) if ac_rel else None
                for g in W.air_damage_groups(t):
                    old_materials.append({
                        "group": g["group"],
                        "material": W.armorclass_info(ac, g["group"]) if ac is not None else None,
                        "parts": [{k: p[k] for k in ("name", "hp")} for p in g["parts"]],
                    })
                for w in W.weapons_of_unit(t, self.aces):
                    old_weapons.append({
                        "blk": w["blk"], "path": self.aces.resolve(w["blk"]) or w["blk"],
                        "speedYaw": w["speedYaw"], "speedPitch": w["speedPitch"],
                        "bullets": w["bullets"],
                    })
            else:
                ship_weapons = self._ship_weapons(t, unit)
        return {
            "unit": unit, "name": self.unit_name(unit), "kind": kind, "blk": rel,
            # 一键还原：该载具在底包（client-base）里有没有原版 blk（mod 新增载具为 false → 按钮置灰）
            "restorable": self._unit_original_rel(unit, rel) is not None,
            "model": model,
            "engine": {"horsePowers": W.num_plain(W.gv(eng, "horsePowers")),
                       "maxRPM": W.num_plain(W.gv(eng, "maxRPM")),
                       "minRPM": W.num_plain(W.gv(eng, "minRPM"))},
            "turret": {"speedYaw": W.num_plain(W.gv(wpn, "speedYaw")),
                       "speedPitch": W.num_plain(W.gv(wpn, "speedPitch")),
                       "bullets": W.num_plain(W.gv(wpn, "bullets")),
                       "pitch": W.weapon_pitch(wpn),
                       "effective": self._weapon_effect_values(t, unit, wpn),
                       "overrides": self._weapon_effect_overrides(t, unit, wpn)},
            "optics": self._optics_info(t),
            "transmission": self._transmission_info(t),
            "tree": top, "groups": gsum, "parts": parts,
            "stats": {"total": len(parts), "groups": len(groups),
                      "coreArmor": len(shown),
                      # 问题 8：3D 里真实有独立模型的部件数 / 没有几何的部件数
                      "partsIn3d": n_3d, "partsNo3d": n_no3d,
                      "parts3dChecked": bool(model) and (n_3d + n_no3d) > 0,
                      "zones": {z: sum(1 for p in parts if p["zone"] == z)
                                for z in W.ZONE_LABEL}},
            "shipWeapons": ship_weapons,
            "oldFormat": old_format, "oldMaterials": old_materials, "oldWeapons": old_weapons,
            "smoke": self._smoke_info(t),
            "wpcostKey": self.wpcost_key(unit),
            "br": _catalog_br(unit),
            "docs": FIELD_DOCS,
            "hasImage": find_unit_image(unit) is not None,
            "imageUrl": ("/api/img/" + unit) if find_unit_image(unit) else None,
        }

    # ---------------- 弹药 / 弹链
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

    def _dart_info(self, bnode):
        """一发弹的钢针（Lanz-Odermatt）参数；不是钢针返回 None。

        判据（研究员规格）：damage/kinetic 里存在 `lanzOdermattWorkingLength` 才是钢针分支。
        有 `demarre*` 的是普通穿甲（德马尔），两套系数互斥，绝不混用。
        返回的 P 是后端按校准公式算的当前穿深（mm），前端还会用同一公式做实时预览。
        """
        dmg, path = W._damage_root(bnode)
        kin = W.first(dmg, "kinetic") if isinstance(dmg, dict) else None
        if not isinstance(kin, dict) or W.first(kin, "lanzOdermattWorkingLength") is None:
            return None
        L = W.num_plain(W.gv(kin, "lanzOdermattWorkingLength"))
        rho = W.num_plain(W.gv(kin, "lanzOdermattDensity"))
        mat = W.gvt(kin, "lanzOdermattMaterial") or ""
        dc = W.num_plain(W.gv(bnode, "damageCaliber"))
        bc = W.num_plain(W.gv(bnode, "ballisticCaliber"))
        speed = W.num_plain(W.gv(bnode, "speed"))
        D = None
        if isinstance(dc, (int, float)):
            D = round(float(dc) * 1000.0, 4)
        p = lo_penetration(L, D, rho, speed)
        ld = None
        try:
            if float(L) > 0 and float(D) > 0:
                ld = round(float(L) / float(D), 3)     # 长径比 L/D（钢针穿深的一阶变量）
        except (TypeError, ValueError):
            ld = None
        # 当前值是否已经超出安全范围（老版本/别的工具写进去的脏数据也能标出来，提示玩家修复）
        unsafe = []

        def _chk_out(name, val, lo, hi):
            if isinstance(val, (int, float)) and not (lo <= float(val) <= hi):
                unsafe.append(name)

        _chk_out("L", L, LO_WL_MIN, LO_WL_MAX)
        _chk_out("D", D, LO_D_MIN_MM, LO_D_MAX_MM)
        _chk_out("L/D", ld, LO_LD_MIN, LO_LD_MAX)
        _chk_out("v", speed, LO_SPEED_MIN, LO_SPEED_MAX)
        if isinstance(rho, (int, float)) and not any(abs(float(rho) - x) < 1e-6 for x in LO_DENSITY_STANDARD):
            unsafe.append("ρ")
        return {"workingLength": L, "density": rho, "material": mat,
                "materialCn": LO_MATERIAL_CN.get(mat, mat),
                "brinell": W.num_plain(W.gv(kin, "lanzOdermattBrinellHardnessNumber")),
                "damageCaliber": dc, "ballisticCaliber": bc, "D": D, "ld": ld,
                "speed": speed, "unsafe": unsafe,
                "penetration": None if p is None else round(p, 1),
                "damagePath": path}

    @staticmethod
    def _torpedo_summary(tnode):
        """顶层 `torpedo` 块 → 只读摘要（鱼雷没有弹链，数值都在这里）。

        当量优先 explosiveMass（102 条鱼雷里 98 条只有它）；老字段 explodeHitPower 兜底。
        """
        if not isinstance(tnode, dict):
            return None
        return {
            "mass": W.num_plain(W.gv(tnode, "mass")),
            "caliber": W.num_plain(W.gv(tnode, "caliber")),
            "bulletType": W.gvt(tnode, "bulletType") or "",
            "guidanceType": W.gvt(tnode, "guidanceType") or "",
            "explosiveMass": W.num_plain(W.gv(tnode, "explosiveMass")),
            "explodeHitPower": W.num_plain(W.gv(tnode, "explodeHitPower")),
            "explodeArmorPower": W.num_plain(W.gv(tnode, "explodeArmorPower")),
            "maxSpeedInWater": W.num_plain(W.gv(tnode, "maxSpeedInWater")),
            "iconType": W.gvt(tnode, "iconType") or "",
        }

    def _proj_angles(self, bullettype):
        """bulletType → 角度相关预设名（读 gamedata/damage_model/projectile_types/<bt>.blk）。

        只读展示用：对比器把 normalizationPreset / slopeEffectPreset 摆出来，说明
        「每个弹种在游戏里有自己的角度归一化」，具体曲线在引擎内部，不在这里。
        结果按 bulletType 缓存（文件很小，但同一弹种会被反复问到）。
        """
        bt = str(bullettype or "").strip()
        if not bt:
            return None
        if bt in self._proj_cache:
            return self._proj_cache[bt]
        out = None
        try:
            rel = self.aces.resolve("gamedata/damage_model/projectile_types/%s.blk" % bt)
            if rel:
                t = self.aces.load(rel)
                out = {
                    "normalizationPreset": W.gvt(t, "normalizationPreset") or "",
                    "slopeEffectPreset": W.gvt(t, "slopeEffectPreset") or "",
                    "ricochetPreset": W.gvt(t, "ricochetPreset") or "",
                }
        except Exception:
            out = None
        self._proj_cache[bt] = out
        return out

    def _custom_presets(self, node):
        """wpcost/<unit>/weapons/custom_presets → {slotIndex: {presetName: {ammoKey: count}}}。

        实测 fw-190d-9：custom_presets/slot[index=1..3]/<预设名>/{<ammoKey>: 数量}。
        这就是「某挂点能挂哪些弹药」的 wpcost 侧权威清单。
        """
        out = {}
        ws = W.first(node, "weapons")
        if not isinstance(ws, dict):
            return out
        cp = W.first(ws, "custom_presets")
        if not isinstance(cp, dict):
            return out
        for slot in W.all_of(cp, "slot"):
            if not isinstance(slot, dict):
                continue
            idx = W.num_plain(W.gv(slot, "index"))
            if idx is None:
                continue
            presets = {}
            for k in slot.keys():
                if str(k) in ("index", "BannedWeaponPreset", "DependentWeaponPreset",
                              "banedBannedWeaponPreset"):
                    continue          # 互斥/依赖声明块（含游戏里拼错的变体），不是预设名
                e = W.first(slot, k)
                if isinstance(e, dict):
                    # 预设块内部还嵌着 DependentWeaponPreset / BannedWeaponPreset 子块
                    # （声明「挂这个预设必须同时挂某个吊舱」），它们不是弹药 key。
                    # 不过滤的话会被当成弹药混进「添加挂载」列表（实测 ef_2000 的 17 条里 6 条是它）。
                    presets[str(k)] = {str(kk): W.num_plain(W.gv(e, kk))
                                       for kk in e.keys()
                                       if str(kk) not in ("DependentWeaponPreset", "BannedWeaponPreset",
                                                          "banedBannedWeaponPreset", "index")}
            out[idx] = presets
        return out

    def export_page(self, unit):
        """导出 Excel：整合 tank_page（装甲/动力/传动/炮镜）+ ammo_page（弹链/导弹/火箭/炸弹）。"""
        page = self.tank_page(unit)
        try:
            ammo = self.ammo_page(unit)
        except Exception:
            ammo = {"weapons": []}
        en, tu, tr, opt = page.get("engine") or {}, page.get("turret") or {}, \
            page.get("transmission") or {}, page.get("optics") or {}
        br = page.get("br") or {}
        info = [["项目", "值"],
                ["名称", page.get("name")], ["ID", page.get("unit")],
                ["类型", page.get("kind")], ["模型", page.get("model")],
                ["权重 BR", br.get("battleRating") if br.get("found") else "—"],
                ["部件 / 核心装甲", f'{page.get("stats", {}).get("total")} / {page.get("stats", {}).get("coreArmor")}'],
                ["马力（原始 / 游戏显示）",
                 f'{en.get("horsePowers")} / {round(en["horsePowers"] * 0.885, 1) if en.get("horsePowers") is not None else "—"}'],
                ["最高转速 RPM", en.get("maxRPM")],
                ["前进 / 倒车极速 km/h", f'{tr.get("maxFwdSpeed")} / {tr.get("maxRevSpeed")}'],
                ["车体转向 °/s", tr.get("maxAngSpeed")],
                ["方向机 / 高低机 °/s", f'{tu.get("speedYaw")} / {tu.get("speedPitch")}'],
                ["携弹量", tu.get("bullets")],
                ["炮手镜 FOV（低/高）",
                 f'{opt.get("gunner", {}).get("zoomOutFov")} / {opt.get("gunner", {}).get("zoomInFov")}' if opt.get("gunner") else "—"],
                ["车长镜 FOV（低/高）",
                 f'{opt.get("commander", {}).get("zoomOutFov")} / {opt.get("commander", {}).get("zoomInFov")}' if opt.get("commander") else "—"],
                ["档位传动比",
                 "  ".join(f"{'R' if g < 0 else 'N' if g == 0 else 'F'}{i}={g}" for i, g in enumerate(tr.get("gearRatios") or [])) or "—"]]
        armor = [["组", "部件", "部位", "厚度mm", "质量", "材质", "HP", "KE", "CE", "爆反KE", "爆反CE"]]
        for p in page.get("parts") or []:
            armor.append([p.get("group"), p.get("name"), p.get("zoneLabel"),
                          p.get("thickness"), p.get("quality"), p.get("class"),
                          p.get("hp"), p.get("ke"), p.get("ce"),
                          p.get("keEra"), p.get("ceEra")])
        ammo_rows = [["武器", "类型", "弹链/名称", "弹型", "质量kg", "装药kg", "弹速m/s", "口径mm", "引导"]]
        for wi, w in enumerate(ammo.get("weapons") or []):
            wname = self.unit_name(unit) and (w.get("blk") or "").rsplit("/", 1)[-1][:-4]
            for b in w.get("belts") or []:
                for bl in b.get("bullets") or []:
                    ammo_rows.append([f"{wi + 1}. {wname}", w.get("categoryCn"),
                                      bl.get("bulletName") or b.get("id"), bl.get("bulletType"),
                                      bl.get("mass"), bl.get("explosiveMass"), bl.get("speed"),
                                      round(bl["caliber"] * 1000, 1) if bl.get("caliber") is not None else None,
                                      ""])
            r = w.get("rocket")
            if r:
                ammo_rows.append([f"{wi + 1}. {wname}", w.get("categoryCn"),
                                  r.get("bulletName") or "导弹/火箭", r.get("bulletType"),
                                  r.get("mass"), r.get("explosiveMass"), r.get("endSpeed") or r.get("startSpeed"),
                                  round(r["caliber"] * 1000, 1) if r.get("caliber") is not None else None,
                                  r.get("guidanceType")])
            bm = w.get("bomb")
            if bm:
                ammo_rows.append([f"{wi + 1}. {wname}", w.get("categoryCn"),
                                  bm.get("bulletName") or "炸弹", bm.get("bulletType"),
                                  bm.get("mass"), bm.get("explosiveMass"), None,
                                  round(bm["caliber"] * 1000, 1) if bm.get("caliber") is not None else None,
                                  ""])
        sheets = [("基本信息", info), ("装甲", armor), ("弹药", ammo_rows)]
        xlsx = W.build_xlsx(sheets)
        # 直接保存一份到桌面（用户要的是能拿到的 Excel 文件，而不只是浏览器下载）
        saved = None
        try:
            desk = Path.home() / "Desktop" / "WTModTool-导出"
            desk.mkdir(parents=True, exist_ok=True)
            fp = desk / f"{unit}.xlsx"
            fp.write_bytes(xlsx)
            saved = str(fp)
        except Exception:
            pass
        return {"unit": unit, "name": page.get("name"), "xlsx": xlsx, "saved": saved}

    # ---------------- 飞机（装甲 / 安定面舵面系数 / 蒙皮等效厚度）
    def _eng_entry(self, name, node, m, src_name=None):
        thr = W.first(m, "ThrustMax") if isinstance(m, dict) else None
        return {
            "name": name,
            "srcName": src_name or name,   # 写回时的真实 FM 键（类型式 = EngineType0）
            "power": W.num_plain(W.gv(m, "Power")),
            "rpmNom": W.num_plain(W.gv(m, "RPMNom")),
            "rpmMax": W.num_plain(W.gv(m, "RPMMax")),
            "rpmMaxAllowed": W.num_plain(W.gv(m, "RPMMaxAllowed")),
            "thrustMax0": W.num_plain(W.gv(thr, "ThrustMax0")) if isinstance(thr, dict) else None,
            "fuelFull": W.num_plain(W.gv(m, "FuelConsumptionOnFullThr")),
        }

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
                      "materialShared": True},   # 材质是全局库，改一处影响所有飞机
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

    # ---------------- 电子模块页
    def _ensure_elec_sources(self):
        """惰性扫一遍 wpcost，给每个电子设备键找一个真实装配该键的载具（deepcopy 源），
        并建一个「免费开关」模板（供 wpcost 里 0 装配的键如 RWR 使用）。"""
        if self._elec_sources is not None:
            return
        with self.lock:
            if self._elec_sources is not None:
                return
            sources, template = {}, None
            try:
                wc = self.char.load(W.WPC)
                for uk in wc.keys():
                    u = W.first(wc, uk)
                    if not isinstance(u, dict):
                        continue
                    m = W.first(u, "modifications")
                    if not isinstance(m, dict):
                        continue
                    for k in m.keys():
                        kk = str(k)
                        if kk in _ELEC_KEYS and kk not in sources:
                            entry = W.first(m, kk)
                            if isinstance(entry, dict):
                                sources[kk] = str(uk)
                                if template is None:
                                    template = W.copy.deepcopy(entry)
            except Exception as e:
                note(f"扫描电子设备源失败: {e!r}")
            if template is None:
                raise KeyError("wpcost 里找不到任何电子设备条目，无法 deepcopy")
            self._elec_sources = sources
            self._elec_template = _normalize_elec_entry(template)

    def electronics_page(self, unit):
        """电子模块页：列出该类型载具可装的电子设备 + 当前是否已装。"""
        kind, rel = self.unit_rel(unit)
        if not rel:
            raise KeyError(f"找不到载具 {unit}")
        # 直升机与固定翼同为 kind=air，但「直升机夜视系统」只该给直升机：按 blk 里有无
        # helicopter 块区分（与 _warm_meta 判据一致）。
        eff_kind = kind
        if kind == "air":
            try:
                t = self.aces.load(rel)
                if any(str(k) == "helicopter" for k in t.keys()):
                    eff_kind = "helicopter"
            except Exception:
                pass
        wkey = self.wpcost_key(unit)
        equipped = set()
        try:
            wc = self.char.load(W.WPC)
            if wkey:
                u = W.first(wc, wkey)
                m = W.first(u, "modifications")
                if isinstance(m, dict):
                    equipped = {str(k) for k in m.keys()}
        except Exception as e:
            note(f"读电子设备 {unit} 失败: {e!r}")
        cats = list(dict.fromkeys(e[0] for e in ELECTRONICS))
        groups = []
        for cat in cats:
            items = [{"key": e[1], "label": e[2], "tooltip": e[3],
                      "equipped": e[1] in equipped}
                     for e in ELECTRONICS if e[0] == cat and eff_kind in e[4]]
            if items:
                groups.append({"category": cat, "items": items})
        return {"unit": unit, "name": self.unit_name(unit), "kind": eff_kind,
                "wpcostKey": wkey, "groups": groups, "note": ELECTRONICS_NOTE}

    # ---------------- 设备块注入页（直接改坦克/飞机 blk，绕过改装件依赖）
    def _ensure_dev_sources(self):
        if self._dev_sources is not None:
            return
        with self.lock:
            if self._dev_sources is not None:
                return
            self._dev_sources = DEV.source_pieces(self.aces)

    def devices_page(self, unit):
        """设备块注入页：列出该载具可注入的设备块 + 当前是否已存在。"""
        kind, rel = self.unit_rel(unit)
        if not rel:
            raise KeyError(f"找不到载具 {unit}")
        if kind == "air":
            try:
                t = self.aces.load(rel)
                eff_kind = "helicopter" if any(str(k) == "helicopter" for k in t.keys()) else "air"
            except Exception:
                eff_kind = "air"
        else:
            eff_kind = kind
        tree = self.aces.load(rel)
        groups = DEV.report(tree, eff_kind, self.aces, unit)
        note_kind = "air" if eff_kind in ("air", "helicopter") else eff_kind
        return {"unit": unit, "name": self.unit_name(unit), "kind": eff_kind,
                "blk": rel, "groups": groups, "note": DEV.DEVICE_NOTES.get(note_kind, "")}

    # ---------------- 航电注入页（火控计算机 / RWR / 雷达）
    def _ensure_avionics(self):
        """惰性扫 gamedata/sensors/*.blk 建型号目录 + 取 f-4e 源块 + 飞机用到的雷达集合。"""
        if self._avionics_meta is not None:
            return
        with self.lock:
            if self._avionics_meta is not None:
                return
            self._avionics_meta = AV.build_meta(self.aces)
            self._avionics_src = AV.source_pieces(self.aces)
            self._avionics_air = AV.air_radar_stems(self.aces)

    def avionics_page(self, unit):
        """航电注入页：火控计算机（CCIP/CCRP 布尔）+ RWR + 雷达 的当前状态与可选型号。

        飞机/直升机（kind=air，unit_rel 统一归 air）与飞行员/步兵（kind=human）都可注入；
        火控计算机是顶层布尔，对任意单位 blk 均有效。
        """
        kind, rel = self.unit_rel(unit)
        if not rel:
            raise KeyError(f"找不到载具 {unit}")
        if kind not in ("air", "human"):
            raise KeyError(f"{unit} 不是飞机/飞行员（kind={kind}）")
        tree = self.aces.load(rel)
        self._ensure_avionics()
        r = AV.report(tree, self._avionics_meta)
        # 雷达可编辑字段（登记字段 + sensor blk 全数值叶子）挂到 radar 条目上：
        # 按这台飞机**实际装的那本雷达**（radar.blk）枚举，别拿同车 sensors 里顺手的 ESM。
        _rd = r.get("radar") if isinstance(r, dict) else None
        if isinstance(_rd, dict) and _rd.get("blk"):
            try:
                _rd["fields"] = DEV.radar_fields(tree, self.aces, blk=_rd["blk"])
            except Exception:
                _rd["fields"] = []
        cm_kits = W.air_countermeasure_info(tree)
        cm_catalog = self._air_cm_catalog()
        cm_meta = self._air_cm_meta or {}
        ecm_stems, ircm_stems, ecm_detail, ircm_detail = [], [], [], []
        seen = set()
        for it in cm_kits:
            stem = it["stem"]
            ty = (cm_meta.get(stem.lower()) or {}).get("type") or ""
            item = {"stem": stem, "source": it.get("source", "base"), "mod": it.get("mod")}
            if ty == "ecm":
                ecm_detail.append(item)
                if stem not in seen:
                    seen.add(stem)
                    ecm_stems.append(stem)
            else:
                ircm_detail.append(item)
                if stem not in seen:
                    seen.add(stem)
                    ircm_stems.append(stem)
        return {
            "unit": unit, "name": self.unit_name(unit), "kind": kind, "blk": rel,
            **r,
            "radarCatalog": AV.radar_catalog(self._avionics_meta, self._avionics_air),
            "rwrCatalog": AV.rwr_catalog(self._avionics_meta, self._avionics_air),
            "ecm": {"equipped": bool(ecm_stems), "kits": ecm_stems, "detail": ecm_detail},
            "ircm": {"equipped": bool(ircm_stems), "kits": ircm_stems, "detail": ircm_detail},
            "cmCatalog": cm_catalog,
            "note": AV.AVIONICS_NOTE,
        }

    def aps_page(self, unit):
        """APS 主动防御系统页：当前状态 + 可复制的母体清单 + 能力边界说明。"""
        kind, rel = self.unit_rel(unit)
        if not rel:
            raise KeyError(f"找不到载具 {unit}")
        if kind != "tank":
            raise KeyError(f"{unit} 不是坦克（kind={kind}），APS 只对坦克有效")
        tree = self.aces.load(rel)
        return {
            "unit": unit, "name": self.unit_name(unit), "kind": kind, "blk": rel,
            "aps": W.aps_info(tree),
            "donors": [{"id": "arena", "cn": "竞技场 Arena-M（俄系硬杀伤）",
                        "donor": "ussr_t_90m_arena_m", "model": "arena_m"},
                       {"id": "trophy", "cn": "战利品 Trophy（以色列/美系硬杀伤）",
                        "donor": "il_merkava_mk_4m", "model": "trophy_hv"}],
            "note": ("实测：APS = 坦克 blk 顶层 ActiveProtectionSystem 块（model=arena_m/trophy_hv 决定"
                     "引擎用哪套拦截逻辑）+ DamageParts 的 aps_sensors/aps_launchers/aps_shields 部件。"
                     "「从母体复制」会把整套块 + 配套 DamageParts 深拷贝进目标车。"
                     "dmPart/launcherDmPart/mountNode/turretNodeName/emitter 引用的是目标车自己的 3D 骨架骨骼，"
                     "若目标车模型里没有同名骨骼，APS 的拦截弹可能无法从正确位置发射/显示（本工具只改 blk，不动 .grp 模型）。"),
        }

    def _ensure_aps_donors(self):
        """惰性取 APS 母体源块（arena_m / trophy_hv），深拷贝素材。"""
        if self._aps_donors is not None:
            return
        with self.lock:
            if self._aps_donors is not None:
                return
            donors = {}
            for did, rel in (("arena", "gamedata/units/tankmodels/ussr_t_90m_arena_m.blk"),
                             ("trophy", "gamedata/units/tankmodels/il_merkava_mk_4m.blk")):
                try:
                    t = self.aces.load(self.aces.resolve(rel))
                    dmg = W.first(t, "DamageParts")
                    donors[did] = {
                        "tree": t,
                        "aps": W.first(t, "ActiveProtectionSystem"),
                        "apsShields": W.first(dmg, "aps_shields") if isinstance(dmg, dict) else None,
                        "apsSensors": W.first(dmg, "aps_sensors") if isinstance(dmg, dict) else None,
                        "apsLaunchers": W.first(dmg, "aps_launchers") if isinstance(dmg, dict) else None,
                    }
                except Exception as e:
                    donors[did] = {"error": str(e)}
            self._aps_donors = donors

    def _ensure_guidance_donors(self):
        """惰性取「制导结构母体」的 guidance 块（改制导方式整体换结构用）。

        saclos→线控(TOW) / laser→激光(地狱火) / optical→光学红外(AIM-9L) / radar→雷达(AIM-120C-7)。
        """
        if self._guidance_donors is not None:
            return
        with self.lock:
            if self._guidance_donors is not None:
                return
            donors = {}
            for gt, rel in (("saclos", "gamedata/weapons/rocketguns/us_127mm_tow.blk"),
                            ("laser", "gamedata/weapons/rocketguns/us_hellfire_agm_114_k.blk"),
                            ("optical", "gamedata/weapons/rocketguns/us_aim9l_sidewinder.blk"),
                            ("radar", "gamedata/weapons/rocketguns/us_aim_120c_7.blk")):
                try:
                    act = self.aces.resolve(rel)
                    t = self.aces.load(act)
                    r = W.rocket_of(t)
                    gd = W.first(r, "guidance") if isinstance(r, dict) else None
                    donors[gt] = {"guidance": gd, "rel": act}
                except Exception as e:
                    donors[gt] = {"error": str(e)}
            self._guidance_donors = donors

    def _aps_copy(self, tree, donor_id):
        """把母体的 ActiveProtectionSystem 块 + aps_shields/sensors/launchers DamageParts
        深拷贝进目标车 blk（原地改，不重赋父节点）。返回写的键名列表。"""
        self._ensure_aps_donors()
        d = self._aps_donors.get(donor_id) or {}
        if not isinstance(d.get("aps"), dict):
            raise KeyError(f"母体 {donor_id} 没有可用的 ActiveProtectionSystem 源块：{d.get('error') or '未知'}")
        wrote = []
        tree[Name.of("ActiveProtectionSystem")] = [W.copy.deepcopy(d["aps"])]
        wrote.append("ActiveProtectionSystem")
        dmg = W.first(tree, "DamageParts")
        if isinstance(dmg, dict):
            for key, src in (("aps_shields", d.get("apsShields")),
                             ("aps_sensors", d.get("apsSensors")),
                             ("aps_launchers", d.get("apsLaunchers"))):
                if isinstance(src, dict):
                    dmg[Name.of(key)] = [W.copy.deepcopy(src)]
                    wrote.append(f"DamageParts/{key}")
        return wrote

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

    def _unwrap_blk(n):
        """把 blk 的「列表包一个 dict」解成 dict（如 EngineType0: [ {Main: [...] } ]）。

        blk 里每个节点的值都是列表：`{'EngineType0': [ {...} ]}`。W.first() 只解一层，
        遇到嵌套/多层包装（或调用方直接拿到列表）时 isinstance(x, dict) 会判 False，
        整段写入被跳过 —— 统一用这个解包，不是 dict 一律返回 None 让调用方 continue。
        """
        while isinstance(n, (list, tuple)) and len(n) == 1:
            n = n[0]
        return n if isinstance(n, dict) else None

    @staticmethod
    def _blk_leaf_num(v):
        """取 blk 标量叶子的数值：兼容「值统一是 [Float]」的列表包装。

        已经是 dict / 多层列表 / p2 向量 / 字符串时返回 None（交给调用方继续递归），
        只有能确定是单个数值叶子才返回数字。
        """
        if isinstance(v, (list, tuple)):
            if len(v) != 1:
                return None
            v = v[0]
        if isinstance(v, (dict, list, tuple)):
            return None
        x = W.num_plain(v)
        if isinstance(x, bool) or not isinstance(x, (int, float)):
            return None
        return x

    @staticmethod
    def _ci_key(d, name):
        """在 dict 里按大小写不敏感找已有 key（返回原始大小写的 key），没有返回 None。"""
        if not isinstance(d, dict) or not name:
            return None
        low = str(name).lower()
        for k in d.keys():
            if str(k).lower() == low:
                return str(k)
        return None

    @staticmethod
    def _ci_merge(d, keep):
        """把 d 里与 keep 仅大小写不同的重复 key 合并进 keep（保留 keep 原始大小写）。

        * 值都是 dict（catalog units / profile modifications）→ 浅合并子 dict；
          modules/owned/enabled 列表做并集，research 取较大值。
        返回被删掉的重复 key 列表。
        """
        if not isinstance(d, dict) or not keep:
            return []
        low = str(keep).lower()
        dups = [str(k) for k in d.keys() if str(k).lower() == low and str(k) != keep]
        if not dups:
            return []
        target = dict(d.get(keep) or {}) if not isinstance(d.get(keep), dict) else d[keep]
        d[keep] = target
        for dup in dups:
            src = d.get(dup)
            del d[dup]
            if not isinstance(src, dict):
                continue
            for k2, v2 in src.items():
                kk = str(k2)
                cur = target.get(kk)
                if cur is None:
                    target[kk] = v2
                elif isinstance(cur, dict) and isinstance(v2, dict):
                    for k3, v3 in v2.items():
                        if str(k3) not in cur:
                            cur[k3] = v3
                elif isinstance(cur, list) and isinstance(v2, list):
                    for item in v2:
                        if item not in cur:
                            cur.append(item)
        return dups

    def modification_unpollute(self, units=None, offset=0, limit=0):
        """清理历史误标：把"自带件"从 profile 的 owned/enabled/research 移除（恢复可研发/购买）。

        - `units` 为 None → 遍历 profile.modifications 的所有车；给列表则只处理这些（会规范大小写）；
        - **单事务批量写**：只 connect/读/写各一次，revision 只 +1（不再每台 bump）；
        - 并发保护：同一时刻只允许一个 unpollute 在跑，否则返回 busy；
        - 支持 offset/limit 分批（大存档），返回 nextOffset。
        """
        import re as _re, sqlite3
        lock = self._unpollute_guard()
        if not lock.acquire(blocking=False):
            return {"ok": False, "busy": True, "error": "另一个 unpollute 正在执行，请稍后再试"}
        try:
            save_dir = self._game_save_dir()
            if save_dir is None or not (save_dir / "profile.sqlite3").is_file():
                return {"ok": False, "error": "找不到 profile.sqlite3"}
            try:
                cat = json.loads((self._tool_data_dir() / "modification-catalog.json").read_text(
                    encoding="utf-8-sig"))
            except Exception as e:
                return {"ok": False, "error": "读 catalog 失败：%r" % (e,)}
            units_cat = cat.get("units") or {}
            tool_made = lambda m: (_re.search(r"_user\d*$", str(m).lower()) is not None
                                   or _re.search(r"_user\d*_", str(m).lower()) is not None)
            try:
                conn = sqlite3.connect(str(save_dir / "profile.sqlite3"))
                row = conn.execute("SELECT revision,value FROM profile WHERE id=1").fetchone()
                if not row:
                    conn.close()
                    return {"ok": False, "error": "profile 表为空"}
                rev, val = row
                prof = json.loads(val)
            except Exception as e:
                return {"ok": False, "error": "读存档失败：%r" % (e,)}
            mroot = prof.setdefault("modifications", {})
            if units is None:
                targets = sorted([str(k) for k in mroot.keys()], key=lambda x: x.lower())
            else:
                targets = [self._canon_unit(u) for u in units]
            total = len(targets)
            off = max(0, int(offset or 0))
            lim = max(0, int(limit or 0))
            batch = targets[off:] if not lim else targets[off:off + lim]
            errors = []
            removed_total = 0
            changed_units = []
            removed_detail = {}
            for u in batch:
                try:
                    key = self._ci_key(units_cat, u) or u
                    mods_def = ((units_cat.get(key) or {}).get("modules") or {})
                    stock = {str(m) for m in mods_def.keys() if not tool_made(m)}
                    pkey = self._ci_key(mroot, key) or key
                    st = mroot.get(pkey)
                    if not isinstance(st, dict):
                        continue
                    removed = {"owned": [], "enabled": [], "research": []}
                    for m in list(st.get("owned") or []):
                        if str(m) in stock and not tool_made(m):
                            removed["owned"].append(str(m))
                    for m in list(st.get("enabled") or []):
                        if str(m) in stock and not tool_made(m):
                            removed["enabled"].append(str(m))
                    for m in list((st.get("research") or {}).keys()):
                        if str(m) in stock and not tool_made(m):
                            removed["research"].append(str(m))
                    if not any(removed.values()):
                        continue
                    for m in removed["owned"]:
                        try: st["owned"].remove(m)
                        except ValueError: pass
                    for m in removed["enabled"]:
                        try: st["enabled"].remove(m)
                        except ValueError: pass
                    for m in removed["research"]:
                        (st.get("research") or {}).pop(m, None)
                    if not isinstance(st.get("owned"), list):
                        st["owned"] = []
                    n = sum(len(v) for v in removed.values())
                    removed_total += n
                    changed_units.append(pkey)
                    removed_detail[pkey] = {k: len(v) for k, v in removed.items() if v}
                except Exception as e:
                    errors.append("%s: %r" % (u, e))
            new_rev = int(rev or 0) + (1 if removed_total else 0)
            if removed_total:
                try:
                    conn.execute("UPDATE profile SET revision=?,value=? WHERE id=1",
                                 (new_rev, json.dumps(prof, ensure_ascii=False,
                                                      separators=(",", ":"))))
                    conn.commit()
                except Exception as e:
                    conn.close()
                    return {"ok": False, "error": "写存档失败（已回滚，未提交）：%r" % (e,),
                            "removedWouldBe": removed_total}
            conn.close()
            if removed_total:
                jp = save_dir / "profile.json"
                try:
                    jp.write_text(json.dumps({"schemaVersion": prof.get("schemaVersion", 2),
                                              "revision": new_rev, "profile": prof},
                                             ensure_ascii=False), encoding="utf-8")
                except Exception:
                    pass
            next_off = (off + len(batch)) if (lim and off + len(batch) < total) else None
            return {"ok": True, "unitsScanned": len(batch), "unitsTotal": total,
                    "unitsChanged": len(changed_units), "removedTotal": removed_total,
                    "revision": new_rev, "offset": off, "nextOffset": next_off,
                    "changedUnits": changed_units[:200],
                    "removed": dict(list(removed_detail.items())[:100]),
                    "errors": errors}
        finally:
            lock.release()

    def modification_unpollute_all(self):
        """全量 unpollute（单事务、秒级）：等价于 modification_unpollute(None)。"""
        return self.modification_unpollute(None, 0, 0)

    def _bulk_power_targets(self, scope):
        """批量马力目标：tank = VehiclePhys/engine/horsePowers；air = fm/Engine*/Main/Power。
        只收本工具确认识别的位置，其它 blk 一概不碰。"""
        out = []
        for rel in self.aces.paths():
            low = str(rel).lower()
            if low.endswith(".blk") and "/weaponpresets/" not in low:
                if (scope in ("all", "tank")) and low.startswith("gamedata/units/tankmodels/"):
                    out.append(("tank", rel))
                elif (scope in ("all", "air")) and low.startswith("gamedata/flightmodels/fm/"):
                    out.append(("air", rel))
        out.sort(key=lambda x: x[1].lower())
        return out

    @staticmethod
    def _same_blk(a, b):
        return str(a or "").replace("\\", "/").rstrip("/").lower() == \
               str(b or "").replace("\\", "/").rstrip("/").lower()

    def _entry_matches(self, entry_path, target_segs):
        """entry 路径是否命中目标路径（目标的选择器必须是 entry 的子集）。"""
        esegs = self._path_segments(entry_path)
        if len(esegs) != len(target_segs):
            return False
        for (en, esel), (tn, tsel) in zip(esegs, target_segs):
            if en != tn:
                return False
            for k, v in (tsel or {}).items():
                ev = esel.get(k)
                if ev is None:
                    return False
                if k == "blk" or k.endswith("blk"):
                    if not self._same_blk(ev, v):
                        return False
                elif str(ev) != str(v):
                    return False
        return True

    def _dart_active(self, unit, belt_id):
        """这发钢针在本车游戏里是否真的可用：默认弹链，或 wpcost 登记了该弹链对应的改装件。

        返回 True / False / None（None = 判断不了，比如没给 unit / 本车没有 wpcost）。
        这是「改了不生效」的根治点：共享炮文件里常有多条**同名**钢针弹链，只有
        wpcost/config/modifications 登记过的那条才会进游戏弹药列表，改另一条等于没改。
        """
        if not unit or not belt_id:
            return None
        if str(belt_id) == "<default>":
            return True                 # 顶层默认弹链 = 主弹种，游戏一定会加载
        wkey = self.wpcost_key(unit)
        if not wkey:
            return None
        try:
            wc = self.char.load(W.WPC)
            node = W.first(wc, wkey)
            mods = W.first(node, "modifications")
            if not isinstance(mods, dict):
                return False
            keys = list(self._ammo_def_map()["belt2keys"].get(str(belt_id), []))
            if str(belt_id) not in keys:
                keys.append(str(belt_id))
            return any(W.first(mods, k) is not None for k in keys)
        except Exception:
            return None

    def _dart_inactive_msg(self, unit, gun, belt_id, bn):
        """「这发弹游戏里不会用」的报错文案：指出同名牌里真正已登记的那一发。"""
        name = W.gvt(bn, "bulletName") or ""
        alt = []
        for b in W.gun_belts(gun):
            if str(b["id"]) == str(belt_id):
                continue
            if not any((W.gvt(x, "bulletName") or "") == name for x in b["bullets"]):
                continue
            if self._dart_active(unit, b["id"]) is True:
                alt.append(str(b["id"]))
        msg = (f"这发钢针所在的弹链「{belt_id}」没有登记进本车 wpcost 弹药表，"
               f"游戏里根本不会出现 —— 改了也不会生效。")
        if alt:
            msg += " 游戏里真正在用的同名钢针在弹链「" + "、".join(alt) + "」，请改那一发。"
        else:
            msg += "（可以到「弹药」页把这发弹加入本车后再改。）"
        return msg

    # ---------------- 挂载预设编组：新建 / 删除 / 增删弹药（都是 wpcost weapons 下的普通节点）
    def _preset_ctx(self, unit):
        """取 (wpcost 树, unit 实际键, weapons 节点)。这三类改动没有别的数据源可退，找不到就报错。"""
        wkey = None
        try:
            wkey = self.wpcost_key(unit)
        except Exception:
            wkey = None
        wc = self.char.load(W.WPC)
        node, key = _wpcost_unit_node(wc, unit, wkey)
        if not isinstance(node, dict):
            raise KeyError("wpcost 里没有这台载具：%s（只有 catalog 条目、没有改装/经济数据的载具无法操作挂载预设）" % unit)
        ws = _preset_weapons(node)
        if not isinstance(ws, dict):
            raise KeyError("wpcost/%s 里没有 weapons 段，无法操作挂载预设" % key)
        return wc, key, ws

    def _preset_air_ctx(self, unit):
        """取 (unit blk 相对路径, unit blk 树, weapon_presets 段)。

        预设编组的**主定义**在飞机 blk 的 weapon_presets 里；wpcost 只是经济/统计。
        blk 里没有这个段 → 抛 KeyError（这类载具本来就没有挂载预设）。
        """
        kind, rel = self.unit_rel(unit)
        if not rel:
            raise KeyError("找不到载具 %s 的单位 blk" % unit)
        t = self.aces.load(rel)
        wps = W.first(t, "weapon_presets")
        if not isinstance(wps, dict):
            raise KeyError("%s 的 blk（%s）里没有 weapon_presets，这台载具没有挂载预设结构" % (unit, rel))
        return rel, t, wps

    def _model_node_names(self, unit):
        """该机模型（grp 里的 DynModel / 骨架）全部节点名（小写集合）；读不到返回 None。

        只用来做 emitter 校验（J-35 那次就是 emitter 写成 `pl_12_missile_007`，模型里
        根本没有这个节点 → 整行挂载被游戏丢弃）。读模型失败不算错，调用方会退回
        `_unit_emitters()` 这个强证据。
        """
        try:
            import grp as G
            import dynmodel
            kind, rel = self.unit_rel(unit)
            t = self.aces.load(rel) if rel else None
            model = str(W.gvt(t, "model") or "") if isinstance(t, dict) else ""
            g = G.open_unit(unit, model or None)
            out = set()
            for cand in {g.dynamic_model(model or None, prefer="_dmg"),
                         g.dynamic_model(model or None, prefer="")}:
                try:
                    dm = dynmodel.parse(g.resource(cand))
                    for lod in (dm.get("lods") or []):
                        for r in (lod.get("rigids") or []):
                            n = str(r.get("node") or "")
                            if n:
                                out.add(n.lower())
                except Exception:
                    continue
                for sfx in ("_dmg_skeleton", "_skeleton"):
                    name = (model or "") + sfx
                    try:
                        if g.entry(name):
                            out |= {str(k).lower() for k in dynmodel.parse_skeleton(g.resource(name))}
                    except Exception:
                        continue
            return out or None
        except Exception:
            return None

    def _grp_name_set(self):
        """全部 .grp 头部名字表（资源/模型名，小写）——判断 mesh 弹体模型是否真实存在。

        GRP2 的 u32@0x08 是「名字表 + 索引」的字节数，资源数据在那之后；只读这段头部，
        不碰几十 MB 的模型数据。注意 **aces.grp（弹药/航空件模型）不在 grp._all_grp_files()
        里**，必须补上，否则合法的炸弹模型（如 sc250_b）会被误判缺失。结果缓存。
        """
        global _GRP_NAMES_CACHE
        if _GRP_NAMES_CACHE is not None:
            return _GRP_NAMES_CACHE
        out = set()
        bases = [W.GAME / "client/content/base/res",
                 W.GAME / "client/patch/content/base/res",
                 W.GAME / "content/base/res"]
        paths = []
        for b in bases:
            if not b.is_dir():
                continue
            paths += list(b.glob("*.grp"))
            for sub in ("tanks", "aircrafts", "ships", "equipment", "characters"):
                d = b / sub
                if d.is_dir():
                    paths += list(d.glob("*.grp"))
        for p in paths:
            try:
                with open(p, "rb") as f:
                    head = f.read(16)
                    if head[:4] != b"GRP2":
                        continue
                    n = struct.unpack_from("<I", head, 8)[0]
                    if not (16 < n <= 32 << 20):
                        continue
                    blob = f.read(n - 16)
            except Exception:
                continue
            for tok in blob.split(b"\0"):
                if 3 <= len(tok) <= 64:
                    try:
                        out.add(tok.decode("latin-1").lower())
                    except Exception:
                        pass
        _GRP_NAMES_CACHE = out
        note(f"grp 名字表已缓存：{len(out)} 个名字 / {len(paths)} 个包")
        return out

    # ---------------- WOP 后端挂载校验数据（weapon-entitlements / respawn-support-catalog）
    def _blk_plain(self, value):
        """blk 树 → JSON 形态（与 tools/build_dynamic_battle_ratings.py 的 plain() 一致）：
        单值取标量、同名多值取列表、Bool→bool、标量取 .value。"""
        if isinstance(value, dict):
            out = {}
            for name, vals in value.items():
                if isinstance(vals, (list, tuple)):
                    out[str(name)] = (self._blk_plain(vals[0]) if len(vals) == 1
                                      else [self._blk_plain(v) for v in vals])
                else:
                    out[str(name)] = self._blk_plain(vals)
            return out
        if isinstance(value, Bool):          # Bool 是 int 子类：必须转成真正的 bool，否则 JSON 会写成 1/0
            return bool(value)
        if isinstance(value, bool):
            return value
        if isinstance(value, tuple):
            return [self._blk_plain(v) for v in value]
        return getattr(value, "value", value)

    @staticmethod
    def _blk_text(value):
        v = getattr(value, "value", value)
        return "" if v is None else str(v)

    def _entitlement_rules(self, unit_tree):
        """按 tools/build_weapon_entitlements.py 的 unit_rules 算法，算出
        {moveType, presets:{预设: [requiredModification...]}, slots:{index:{预设:[组件, required]}}}。
        只依赖 wpcost，不动 requiredModDefinitions（那是 modification-catalog 派生的）。"""
        wb = W.first(unit_tree, "weapons")
        if not isinstance(wb, dict):
            return None
        weapons = {}
        for k in wb.keys():
            vals = wb[k]
            if isinstance(vals, (list, tuple)) and vals and isinstance(vals[0], dict):
                weapons[str(k)] = vals[0]
        custom = weapons.pop("custom_presets", None)

        def req_names(sec):
            out = set()
            if isinstance(sec, dict):
                for v in (sec.get(Name.of("reqModification")) or []):
                    s = self._blk_text(v)
                    if s:
                        out.add(s)
            return out

        def comp_counts(sec):
            out = {}
            if not isinstance(sec, dict):
                return out
            for k, vals in sec.items():
                v = vals[0] if isinstance(vals, (list, tuple)) and vals else vals
                v = getattr(v, "value", v)
                if isinstance(v, bool) or not isinstance(v, (int, float)):
                    continue
                out[str(k)] = v
            return out

        def required_by(name, visited):
            if name in visited or name not in weapons:
                return set()
            visited.add(name)
            d = weapons[name]
            res = req_names(d)
            children = [self._blk_text(v) for v in (d.get(Name.of("reqWeapon")) or [])]
            children += list(comp_counts(W.first(d, "sum_weapons")))
            for ch in children:
                res |= required_by(ch, visited)
            return res

        presets = {name: sorted(required_by(name, set())) for name in weapons}
        slots = {}
        cps = W.all_of(custom, "slot") if isinstance(custom, dict) else []
        for slot in cps:
            if not isinstance(slot, dict):
                continue
            idx = W.num_plain(W.gv(slot, "index"))
            if idx is None:
                continue
            variants = {}
            for name in slot.keys():
                vals = slot.get(name)
                variant = (vals[0] if isinstance(vals, (list, tuple)) and vals else vals)
                if not isinstance(variant, dict):
                    continue
                comps = {k: c for k, c in comp_counts(variant).items() if k in weapons}
                required = req_names(variant)
                children = list(comps) + [self._blk_text(v)
                                          for v in (variant.get(Name.of("reqWeapon")) or [])]
                for ch in children:
                    required |= set(presets.get(ch, ()))
                variants[str(name)] = [comps, sorted(required)]
            slots[str(int(idx))] = variants
        return {"moveType": self._blk_text(W.gv(unit_tree, "unitMoveType") or ""),
                "presets": presets, "slots": slots}

    @staticmethod
    def _state_payload(state, ok, **extra):
        out = dict(state or {})
        out.pop("ok", None)
        out["ok"] = bool(ok)
        out.update(extra)
        return out

    @staticmethod
    def _safe(fn, default=None):
        """status 里的可选字段：boot 失败/未完成时降级，绝不让 /api/status 500。"""
        try:
            return fn()
        except Exception:
            return default

    # tasklist 子进程在高负载（游戏重建资源/杀软扫描）下会明显变慢，而 /api/status 每 4s 被轮询一次。
    # 结果做 5 秒内存缓存：绝不让两个 tasklist 串行阻塞把 status 拖到前端 30s 超时。
    def _cached_proc_running(self):
        # 只读后台线程刷新好的缓存，绝不在 /api/status 里同步起 tasklist 子进程
        # （游戏重建资源时 tasklist 可能几秒~几十秒才返回 → /api/status 被拖超时 → 徽标「读取游戏数据」跳）
        c = getattr(self, "_proc_cache", None)
        return c[1] if c else None

    def _cached_python_running(self):
        c = getattr(self, "_python_cache", None)
        return c[1] if c else 0
