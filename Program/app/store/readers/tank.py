# -*- coding: utf-8 -*-
"""app/store/readers/tank.py —— R3b 机械拆分（方法体逐字符未改）。"""

from ...core import (
    AIR_DOCS, AV, Bool, CROSS_MANIFEST, DEV, ELECTRONICS, ELECTRONICS_NOTE, FIELD_DOCS,
    HIDDEN_BAD_PRE, HIDDEN_BAD_SUB, HIDDEN_PROP_KW, LO_DENSITY_STANDARD, LO_D_MAX_MM,
    LO_D_MIN_MM, LO_LD_MAX, LO_LD_MIN, LO_MATERIAL_CN, LO_SPEED_MAX, LO_SPEED_MIN, LO_WL_MAX,
    LO_WL_MIN, MESH, Name, Path, SYNC, W, _ELEC_KEYS, _GRP_NAMES_CACHE, _SYNC_BG, _air_section,
    _archive_fp, _cache_load, _cache_load_any, _cache_save, _catalog_br, _cls_from_catalog,
    _normalize_elec_entry, _preset_weapons, _wpcost_unit_node, cls_of_type, find_unit_image,
    json, lo_penetration, note, struct, threading, time,
)


class TankReaderMixin:
    """R3b 子 mixin（方法为空壳，行为由 Store 的 MRO 决定）。"""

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

    def assets_page(self, unit):
        """详情页「资源」：三张 UI 图 + 资料卡文字（只读；改图/改文字走 unit_ui_image / unit_card_text）。
        loose 优先，回落容器；本函数只读不写。"""
        import base64 as _b64
        import hashlib as _hl
        import json as _json
        import struct as _st
        from pathlib import Path as _P
        from ..ddsx import decode_dxt5
        try:
            from ...core import W as _W
            g = _P(_W.GAME)
        except Exception:
            g = None
        out = {"unit": unit, "images": {}, "text": {}, "notes": []}

        def loose(rel):
            try:
                p = g / "client" / "ui" / rel
                return p.read_bytes() if p.is_file() else None
            except Exception:
                return None

        def container(pkg, rel):
            try:
                return pkg.raw(rel)
            except Exception:
                return None

        # --- avif（资料卡图 / 科技树卡片大图 512×256）
        # fix302：按 kind 分目录（tanks/aircrafts/ships，与客户端 getUnitTooltipImage 一致）
        _ukind = "tank"
        try:
            for _u in (self.units or []):
                if str(_u.get("id") or "").lower() == str(unit or "").lower():
                    _ukind = str(_u.get("kind") or "tank"); break
        except Exception:
            pass
        _idir = {"air": "aircrafts", "helicopter": "aircrafts", "ship": "ships"}.get(_ukind, "tanks")
        _arel = "%s/%s.avif" % (_idir, unit)
        raw = loose(_arel); src = "loose"
        if raw is None:
            raw = container(self.tex, _arel); src = "tex.vromfs.bin"
        out["imageDir"] = _idir
        rec = {"found": raw is not None, "source": src if raw is not None else "",
               "bytes": len(raw or b""), "mime": "image/avif",
               "b64": _b64.b64encode(raw).decode() if raw else "",
               "width": 0, "height": 0,
               "label": "资料卡图（资料卡 / 科技树卡片大图）", "spec": "512×256 AVIF"}
        if raw:
            i = raw.find(b"ispe")
            if i > 0 and i + 16 <= len(raw):
                rec["width"] = int.from_bytes(raw[i + 8:i + 12], "big")
                rec["height"] = int.from_bytes(raw[i + 12:i + 16], "big")
        out["images"]["avif"] = rec

        # --- ico svg（HUD / 击杀图标 40×40）
        raw = loose("gameuiskin/%s_ico.svg" % unit); src = "loose"
        if raw is None:
            raw = container(self.atlases, "gameuiskin/%s_ico.svg" % unit); src = "atlases.vromfs.bin"
        out["images"]["ico"] = {"found": raw is not None, "source": src if raw is not None else "",
                                "bytes": len(raw or b""),
                                "svg": raw.decode("utf-8", "replace") if raw else "",
                                "label": "HUD / 击杀图标（40×40 SVG）", "spec": "viewBox≈40×40"}

        # --- ddsx（载具小图标：资料卡/编组/列表小图标，不是资料卡大图）
        raw = loose("units/%s.ddsx" % unit); src = "loose"
        if raw is None:
            raw = container(self.atlases, "units/%s.ddsx" % unit); src = "atlases.vromfs.bin"
        rec = {"found": raw is not None, "source": src if raw is not None else "",
               "bytes": len(raw or b""), "head": (raw[:4].hex() if raw else ""),
               "sha256": (_hl.sha256(raw).hexdigest() if raw else ""), "pngB64": "",
               "width": 0, "height": 0, "note": "",
               "label": "载具小图标（资料卡/编组/列表小图标，不是资料卡大图）",
               "spec": "DDSX/DXT5，高 68，宽 64–128（常用 76×68）"}
        if raw:
            if raw[:4] == b"DDSx" and len(raw) >= 16:
                rec["width"], rec["height"] = _st.unpack_from("<HH", raw, 12)
                rec["note"] = "纯 DDSx 容器（%s）：只读解析宽高，暂不支持预览" % raw[:8].decode("latin1", "replace")
            else:
                try:
                    w, h, png, note = decode_dxt5(raw)
                    rec.update(width=w, height=h, note=note,
                               pngB64=_b64.b64encode(png).decode() if png else "")
                except Exception as exc:
                    rec["note"] = "DXT5 解码失败：%r" % (exc,)
        out["images"]["ddsx"] = rec

        # --- event（wpcost）+ eventName（lang/menu.csv event/<id>）
        eid = ""; ename = ""
        try:
            from ...core import W as _W2
            wc = self.char.load("config/wpcost.blk")
            node = None
            for k in wc.keys():
                if str(k).lower() == str(unit).lower():
                    node = wc[str(k)]
                    break
            if isinstance(node, list) and node:
                node = node[0]
            eid = (str(_W2.gvt(node, "event") or "") if isinstance(node, dict) else "")
            if eid:
                try:
                    rows, _b = _W2.lang_rows(self.lang, "lang/menu.csv")
                    j = _W2.lang_find(rows, "event/" + eid)
                    if j >= 0:
                        ps = rows[j].split(";")
                        pick = ""
                        for idx in (10, 1, 11, 16, 19):
                            if idx < len(ps) and ps[idx].strip('"').strip():
                                pick = ps[idx].strip('"').strip()
                                break
                        ename = pick.replace("\\t", " ")
                except Exception:
                    pass
        except Exception:
            pass
        out["text"]["event"] = eid
        out["text"]["eventName"] = ename
        out["text"]["eventLangKey"] = ("event/" + eid) if eid else ""

        # --- exclusiveText（Mod/*/vehicles.json；按 id/displayName/nativeFile 主干匹配）
        ex = ""; mod_ent = None
        try:
            mods = g / "Mod"
            if mods.is_dir():
                ul = str(unit).lower()
                for mf in sorted(mods.glob("*/vehicles.json")):
                    try:
                        arr = _json.loads(mf.read_text(encoding="utf-8-sig"))
                    except Exception:
                        continue
                    for it in (arr if isinstance(arr, list) else []):
                        if not isinstance(it, dict):
                            continue
                        cands = {"id": str(it.get("id") or "").strip().lower(),
                                 "displayName": str(it.get("displayName") or "").strip().lower()}
                        nf = str(it.get("nativeFile") or "").replace("\\", "/").lower()
                        stem = nf.rsplit("/", 1)[-1]
                        if stem.endswith(".blk"):
                            stem = stem[:-4]
                        cands["nativeFile"] = stem
                        hit = next((k for k, v in cands.items() if v and v == ul), None)
                        if hit:
                            mod_ent = {"mod": mf.parent.name,
                                       "file": "Mod/%s/vehicles.json" % mf.parent.name,
                                       "id": it.get("id"), "displayName": it.get("displayName"),
                                       "exclusiveText": str(it.get("exclusiveText") or ""),
                                       "matchedBy": hit}
                            break
                    if mod_ent:
                        break
        except Exception:
            pass
        out["text"]["exclusiveText"] = (mod_ent or {}).get("exclusiveText", "")
        out["text"]["modEntry"] = mod_ent
        out["text"]["hasModEntry"] = bool(mod_ent)
        if mod_ent:
            out["notes"].append("独占载具文字写在 %s 的该条目 exclusiveText（优先于活动载具）；"
                                "重启游戏（WOP 启动器重建 registry）后生效" % mod_ent["file"])
        else:
            out["notes"].append("该车不在任何 Mod/vehicles.json：独占载具文字需改 gui.vromfs.bin/scripts/airinfo.nut"
                                "（本工具不改）；活动载具文字走 wpcost event + lang event/<id>（需该车有 wpcost 条目）")
        return out

    def _hist_year(self, unit):
        """服役年份（Program/data/historical-years.json；无则 None）。"""
        import json as _json
        from ...core.paths import PROGRAM_DIR as _PROGRAM_DIR
        try:
            p = _PROGRAM_DIR / "data" / "historical-years.json"
            doc = _json.loads(p.read_text(encoding="utf-8-sig"))
            v = next((y for k, y in doc.items() if k.lower() == str(unit).lower()), None)
            return int(v) if v is not None else None
        except Exception:
            return None

    def _economy_fields(self, unit):
        """经济页数据：wpcost 收益/修理/经济等级 + catalog 购买价。"""
        out = {}
        try:
            wc = self.char.load(W.WPC)
            key = self._unit_wpcost_key(unit) if hasattr(self, "_unit_wpcost_key") else unit
            node = W.first(wc, str(key)) if key else None
            if not isinstance(node, dict):
                node = None
                for k in wc.keys():
                    if str(k).lower() == str(unit).lower():
                        node = W.first(wc, str(k)); break
            if isinstance(node, dict):
                for f in ("rewardMulArcade", "rewardMulHistorical", "rewardMulSimulation", "expMul",
                          "economicRank", "repairCostArcade", "repairCostHistorical", "repairCostSimulation",
                          "repairCostPerMinArcade", "repairCostPerMinHistorical", "repairCostPerMinSimulation",
                          "repairCostFullUpgradedArcade", "repairCostFullUpgradedHistorical",
                          "repairCostFullUpgradedSimulation", "repairTimeHrsArcade",
                          "repairTimeHrsHistorical", "repairTimeHrsSimulation",
                          "trainCost", "train2Cost", "costGold", "reqExp", "value"):
                    v = W.gv(node, f)
                    if v is not None:
                        out[f] = W.num_plain(v)
        except Exception:
            pass
        return out

    def _amphibious_info(self, t):
        """fix353：两栖 / 水上（VehiclePhys/floats 的 waterJet + volume）。
        参考 ZLT11B 调参手册：水中极速主要由 waterJet.thrust 决定；floats 影响吃水/姿态/稳性。
        没有 floats/waterJet 的载具返回 {"has": False}。"""
        try:
            vp = W.first(t, "VehiclePhys")
            fl = W.first(vp, "floats") if isinstance(vp, dict) else None
            if not isinstance(fl, dict):
                return {"has": False}
            jets = []
            _wj = fl.get(Name.of("waterJet"))
            for j in (_wj if isinstance(_wj, list) else []):
                if not isinstance(j, dict):
                    continue
                intake = j.get(Name.of("intake"))
                jets.append({
                    "exhaustNode": W.gvt(j, "exhaustNode") or "",
                    "intake": [W.num_plain(x) for x in intake] if isinstance(intake, (list, tuple)) else [],
                    "thrust": W.num_plain(W.gv(j, "thrust")),
                    "reverseMult": W.num_plain(W.gv(j, "reverseMult")),
                })
            vols = []
            _vol = fl.get(Name.of("volume"))
            for v in (_vol if isinstance(_vol, list) else []):
                try:
                    vals = [W.num_plain(x) for x in v]
                except Exception:
                    vals = []
                if len(vals) >= 4:
                    vols.append(vals[:4])
            return {"has": bool(jets or vols), "waterJet": jets, "volumes": vols,
                    "hullWaterCoeff": W.num_plain(W.gv(vp, "hullWaterCoeff")) if isinstance(vp, dict) else None}
        except Exception:
            return {"has": False}

    def tank_page(self, unit):
        """整页缓存（按 unit + _edit_epoch）：warm 时跳过 armor_parts/注解/武器收集。"""
        _ck = (unit, int(getattr(self, "_edit_epoch", 0)))
        _c = getattr(self, "_tank_page_cache", None)
        if _c is None:
            _c = self._tank_page_cache = {}
        if _ck in _c:
            return _c[_ck]
        _val = self._tank_page_impl(unit)
        _c[_ck] = _val
        if len(_c) > 64:
            for _k in list(_c.keys())[:len(_c) - 64]:
                _c.pop(_k, None)
        return _val

    def _tank_page_impl(self, unit):
        kind, rel = self.unit_rel(unit)
        if not rel:
            raise KeyError(f"找不到载具 {unit}（tankmodels / ships / flightmodels / humans 都没有）")
        t = self.aces.load(rel)
        _ck = (unit, int(getattr(self, "_edit_epoch", 0)))
        _cache = getattr(self, "_tank_cache", None)
        if _cache is None:
            _cache = self._tank_cache = {}
        if _ck in _cache:
            top, groups, parts = _cache[_ck]
        else:
            top, groups, parts = W.armor_parts(t, kind=kind)
            _cache[_ck] = (top, groups, parts)
            if len(_cache) > 64:
                for _k in list(_cache.keys())[:len(_cache)-64]:
                    _cache.pop(_k, None)
        # 问题 8：给每个部件补「中文名 / 在车上哪个位置 / 3D 里有没有独立模型」
        model = W.gvt(t, "model")
        self._annotate_parts(parts, unit, model, kind)
        # fix309（只读阶段）：air/heli 部件附 DamageEffects 受击切断规则（cut / 跨部件）
        _de = None
        if kind in ("air", "helicopter"):
            try:
                _de = W.damage_effects(t)
            except Exception:
                _de = {"parts": {}, "forcedBy": {}}
            for _p in parts:
                _p["effects"] = _de["parts"].get(_p["name"]) or {}
                _p["forcedBy"] = _de["forcedBy"].get(_p["name"]) or []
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
            "mod": str(rel).startswith("pkg_local:"),
            "year": self._hist_year(unit),
            "modPath": str(rel).split(":", 1)[1] if str(rel).startswith("pkg_local:") else "",
            "economy": ({} if str(rel).startswith("pkg_local:") else self._economy_fields(unit)),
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
            "damageEffects": ({"count": _de.get("count", 0),
                               "partCount": len(_de.get("parts") or {})} if _de else None),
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
            "amphibious": self._amphibious_info(t),
            "wpcostKey": self.wpcost_key(unit),
            "br": _catalog_br(unit),
            "docs": FIELD_DOCS,
            "hasImage": find_unit_image(unit) is not None,
            "imageUrl": ("/api/img/" + unit) if find_unit_image(unit) else None,
        }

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
