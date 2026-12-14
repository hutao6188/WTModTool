# -*- coding: utf-8 -*-
"""app/store/misc.py（R3b）：聚合 readers/workdir 子 mixin + 余下的杂项方法。

方法体逐字符未改（从原 misc.py 机械切分）。
"""

from .readers.tank import TankReaderMixin
from .readers.air import AirReaderMixin
from .workdir import WorkdirMixin

from .. import schema as _schema  # task-20：BLOCK 整块增删统一入口

from ..core import (
    AIR_DOCS, AV, Bool, CROSS_MANIFEST, DEV, ELECTRONICS, ELECTRONICS_NOTE, FIELD_DOCS,
    HIDDEN_BAD_PRE, HIDDEN_BAD_SUB, HIDDEN_PROP_KW, LO_DENSITY_STANDARD, LO_D_MAX_MM,
    LO_D_MIN_MM, LO_LD_MAX, LO_LD_MIN, LO_MATERIAL_CN, LO_SPEED_MAX, LO_SPEED_MIN, LO_WL_MAX,
    LO_WL_MIN, MESH, Name, Path, SYNC, W, _ELEC_KEYS, _GRP_NAMES_CACHE, _SYNC_BG, _air_section,
    _archive_fp, _cache_load, _cache_load_any, _cache_save, _catalog_br, _cls_from_catalog,
    _normalize_elec_entry, _preset_weapons, _wpcost_unit_node, cls_of_type, find_unit_image,
    json, lo_penetration, note, struct, threading, time,
    _blk_text,
)


class MiscMixin(TankReaderMixin, AirReaderMixin, WorkdirMixin):
    """杂项页/读侧组合（MRO：readers → workdir → 本类余下方法）。"""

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

    def _warm_rack_lib(self):
        """后台预热挂架库（首次打开「新增复合挂架」不卡）。"""
        self._warm("rack_lib", "挂架库（containers 分类）", self.rack_library)

    def _warm_elec(self):
        """后台预热电子设备源映射（首次勾选电子模块/设备注入不卡，扫描 wpcost 约 1 分钟）。"""
        self._warm("elec", "电子设备源映射", self._ensure_elec_sources)

    def _warm_avionics(self):
        """后台预热航电型号目录（首次打开航电页不卡，扫 gamedata/sensors/*.blk 约 2 分钟）。"""
        self._warm("avionics", "航电型号目录", self._ensure_avionics)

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
            # fix269：按「目标类型 + 弹种/目标域」配母体；key = 前端目标选项
            _table = (
                ("ir_aam", "gamedata/weapons/rocketguns/us_aim9l_sidewinder.blk", "optical", "air", "红外（对空，AIM-9L）"),
                ("ir_ground", "gamedata/weapons/rocketguns/us_agm_65d.blk", "optical", "ground", "红外（对地，AGM-65D）"),
                ("tv", "gamedata/weapons/rocketguns/us_agm_65b.blk", "optical", "ground", "电视（AGM-65B）"),
                ("laser", "gamedata/weapons/rocketguns/us_hellfire_agm_114_k.blk", "laser", "ground", "激光半主动（地狱火）"),
                ("radar_active", "gamedata/weapons/rocketguns/us_aim_120c_7.blk", "radar", "air", "雷达-主动（AIM-120C）"),
                ("radar_semi", "gamedata/weapons/rocketguns/us_agm_122.blk", "radar", "air", "雷达-半主动（AGM-122 结构）"),
                ("saclos", "gamedata/weapons/rocketguns/us_127mm_tow.blk", "saclos", "ground", "线控（TOW）"),
                ("sns", "gamedata/weapons/rocketguns/su_grom_1.blk", "sns", "ground", "GPS/INS 惯导（Grom-1）"),
            )
            for key, rel, gt, domain, label in _table:
                try:
                    act = self.aces.resolve(rel)
                    t = self.aces.load(act)
                    r = W.rocket_of(t)
                    gd = W.first(r, "guidance") if isinstance(r, dict) else None
                    if not isinstance(gd, dict):
                        raise KeyError("母体没有 guidance 块")
                    donors[key] = {"guidance": gd, "rel": act, "gt": gt,
                                   "domain": domain, "label": label}
                except Exception as e:
                    donors[key] = {"error": str(e)}
            self._guidance_donors = donors

    def _aps_copy(self, tree, donor_id):
        """把母体的 ActiveProtectionSystem 块 + aps_shields/sensors/launchers DamageParts
        深拷贝进目标车 blk（原地改，不重赋父节点）。返回写的键名列表。"""
        self._ensure_aps_donors()
        d = self._aps_donors.get(donor_id) or {}
        if not isinstance(d.get("aps"), dict):
            raise KeyError(f"母体 {donor_id} 没有可用的 ActiveProtectionSystem 源块：{d.get('error') or '未知'}")
        wrote = []
        # task-20：APS 整块 + DamageParts 的 APS 三组都用 schema.apply_block 写回（键型 Name.of）
        _schema.apply_block(tree, "active_protection_system", True, key_factory=Name.of,
                            create=lambda: [W.copy.deepcopy(d["aps"])])
        wrote.append("ActiveProtectionSystem")
        dmg = W.first(tree, "DamageParts")
        if isinstance(dmg, dict):
            for key, src in (("aps_shields", d.get("apsShields")),
                             ("aps_sensors", d.get("apsSensors")),
                             ("aps_launchers", d.get("apsLaunchers"))):
                if isinstance(src, dict):
                    _schema.apply_block(tree, "damage_parts_aps_groups", True,
                                        key_factory=Name.of, select={"group": key},
                                        replace=lambda: [W.copy.deepcopy(src)])
                    wrote.append(f"DamageParts/{key}")
        return wrote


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
                    s = _blk_text(v)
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
            children = [_blk_text(v) for v in (d.get(Name.of("reqWeapon")) or [])]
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
                children = list(comps) + [_blk_text(v)
                                          for v in (variant.get(Name.of("reqWeapon")) or [])]
                for ch in children:
                    required |= set(presets.get(ch, ()))
                variants[str(name)] = [comps, sorted(required)]
            slots[str(int(idx))] = variants
        return {"moveType": _blk_text(W.gv(unit_tree, "unitMoveType") or ""),
                "presets": presets, "slots": slots}
