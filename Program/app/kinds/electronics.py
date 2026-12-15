# -*- coding: utf-8 -*-
"""kind 域：electronics（8 个）—— 从 server.py 的 Store._kind_* 机械搬出。

由 tools/split_backend.py 生成（阶段 B），勿手改。重新生成：
    python tools/split_backend.py --phase B --domain electronics
"""
from ..registry import register_kind
from ..services import for_kind
from .. import schema as _schema  # task-20：BLOCK 整块增删统一入口
from ..core import (_set_float_checked)  # task-16：字段写入过 schema 校验
from ..core import (
    AV, DEV, Name, W, _ELEC_KEYS, _normalize_elec_entry, note,
)


@register_kind('radar_field', groups=('radar',), needs=('pkg', 'unit'))
def radar_field(store, ch):
    """雷达参数：改的是**全局共享**的 gamedata/sensors/<雷达>.blk（不是载具 blk）。

        雷达真正生效的参数（搜索距离/功率/频段/扫描周期/距离档/测距范围…）都在引用的
        sensor blk 里；载具 blk 只有一条 `sensors` 引用。所以这里改 sensor 成员，
        所有用同一雷达的载具一起变（界面已提示）。
        """
    svc = for_kind(store, ('pkg', 'unit'), 'radar_field')
    field = str(ch.get("field") or "")
    if not field:
        raise KeyError("缺少 field（雷达参数 id）")
    _, t = svc.unit.tree(ch["unit"])
    t, redirected = svc.unit.effective_sensors(str(ch.get("unit") or ""), t)
    r = DEV.set_radar_field(t, svc.pkg.aces, field, ch.get("value"))
    if redirected:
        r["sensorRedirected"] = redirected
    rel_s = r["blk"]
    svc.pkg.aces.put(rel_s, svc.pkg.aces.load(rel_s))
    return r


@register_kind('radar_simple', groups=('radar',), needs=('pkg', 'unit'))
def radar_simple(store, ch):
    """雷达简易模式：5 个倍率 → 传感器 blk 多字段联动。

        ⚠ 雷达 blk 全局共享：改的是 gamedata/sensors/<雷达>.blk，所有装同一雷达的载具一起变。
        payload: {kind:"radar_simple", unit, dryRun?:bool,
                  params:{searchRange,scanPeriod,sector,displayRange,targets}}
        """
    svc = for_kind(store, ('pkg', 'unit'), 'radar_simple')
    unit = str(ch.get("unit") or "")
    _, ut = svc.unit.tree(unit)
    ut, redirected = svc.unit.effective_sensors(unit, ut)
    dry = bool(ch.get("dryRun"))
    r = DEV.apply_radar_simple(ut, svc.pkg.aces, ch.get("params") or {}, dry_run=dry)
    if redirected:
        r["sensorRedirected"] = redirected
    tree = r.pop("tree", None)
    if not dry and tree is not None:
        svc.pkg.aces.put(r["blk"], tree)
    return {"unit": unit, "dryRun": dry, **r}


@register_kind('avionics', groups=('radar',), needs=('catalog', 'pkg', 'unit'))
def avionics(store, ch):
    """飞机航电注入：火控计算机（CCIP/CCRP 布尔）/ RWR（rwrIndicator + rwr sensor）/
        雷达（radar sensor + DamageParts radar_dm 部件）/ ECM（顶层 counterMeasures +
        gamedata/counterMeasures/*.blk type=ecm）/ IRCM（同 ECM，type=ircm）。
        勾 = deepcopy 真实条目注入到 gamedata/flightmodels/<unit>.blk；取消 = 删除对应条目/字段。"""
    svc = for_kind(store, ('catalog', 'pkg', 'unit'), 'avionics')
    key = ch["key"]
    on = bool(ch.get("on"))
    rel, t = svc.unit.tree(ch["unit"])
    if key in ("ecm", "ircm"):
        kit = str(ch.get("kit") or (ch.get("params") or {}).get("kit") or "").strip()
        if on and not kit:
            kits = svc.catalog.air_cm_catalog()[key]
            kit = kits[0] if kits else ""
        if on and not kit:
            raise KeyError(f"没有可用的 {key} kit")
        r = svc.catalog.air_cm_inject(t, ch["unit"], key, on, kit)
        svc.pkg.aces.put(rel, t)
        return {"blk": rel, "key": key, **r}
    svc.catalog.ensure_avionics()
    r = AV.apply_one(t, key, on, ch.get("params"),
                     svc.catalog.avionics_meta, svc.catalog.avionics_src, svc.pkg.aces)
    svc.pkg.aces.put(rel, t)
    return {"blk": rel, "key": key, **r}


@register_kind('electronics', groups=('devices',), needs=('catalog', 'pkg', 'unit'))
def electronics(store, ch):
    """电子模块勾选：勾 = 给 char:wpcost/<unit>/modifications 加该改装件条目
        （deepcopy 真实条目 + 经济清零成免费开关）；取消 = 删除该键。
        只改 wpcost（每车「能不能装」+ 经济字段）；效果定义在 config/modifications.blk
        （全局、已存在），游戏靠它认效果。"""
    svc = for_kind(store, ('catalog', 'pkg', 'unit'), 'electronics')
    key = ch["key"]
    on = bool(ch.get("on"))
    if key not in _ELEC_KEYS:
        raise KeyError(f"{key} 不在电子设备清单里")
    wkey = svc.unit.wpcost_key(ch["unit"]) or ch.get("wpcostKey")
    if not wkey:
        raise KeyError("wpcost 里没有这台载具")
    wc = svc.pkg.char.load(W.WPC)
    u = W.first(wc, wkey)
    m = W.first(u, "modifications")
    if not isinstance(m, dict):
        raise KeyError(f"wpcost/{wkey} 没有 modifications 块")
    exists = W.first(m, key) is not None
    if on:
        if exists:
            return {"wpcost": wkey, "key": key, "state": "already_on"}
        svc.catalog.ensure_elec_sources()
        src_unit = svc.catalog.elec_sources.get(key)
        if src_unit:
            src_mods = W.first(W.first(wc, src_unit), "modifications")
            node = W.copy.deepcopy(W.first(src_mods, key))
        else:
            node = W.copy.deepcopy(svc.catalog.elec_template)
        _normalize_elec_entry(node)
        # task-20：wpcost 改装条目整条增删走 schema.apply_block（键型 Name.of）
        _schema.apply_block(wc, "wpcost_mod_entry", True, key_factory=Name.of,
                            select={"unit": wkey, "mod": key},
                            create=lambda: [node])
    else:
        if not exists:
            return {"wpcost": wkey, "key": key, "state": "already_off"}
        _schema.apply_block(wc, "wpcost_mod_entry", False, key_factory=Name.of,
                            select={"unit": wkey, "mod": key})
    svc.pkg.char.put(W.WPC, wc)
    # 关键（用户反馈「改装件列表里有、游戏里装不上/没效果」）：
    # wpcost 条目只负责让改装件**出现在列表**里；真正让激光测距/热成像生效的是
    # **载具 blk** 的 `modifications/<mod>` 设备块（effects: isLaser / rangefinderMounted /
    # rangefinderDmPart / sensors / distanceError…）。以前电子模块页只写 wpcost，
    # 设备块只有「设备块」页（_kind_devices）才写 → 两个入口做同一件事却只做了一半。
    # 这里把电子模块页也接到设备块注入上（幂等：_inj_* 已存在就跳过）。
    _DEVICE_ALIAS = {
        "modern_tank_laser_rangefinder": "laser_rangefinder",
        "night_vision_system": "thermal",
    }
    _dkey = _DEVICE_ALIAS.get(key)
    _dev_added = None
    if _dkey and ch.get("unit"):
        try:
            svc.catalog.ensure_dev_sources()
            _urel, _utree = svc.unit.tree(ch["unit"])
            _dev_added = DEV.apply_one(_utree, _dkey, on, ch.get("params"),
                                       svc.catalog.dev_sources, svc.pkg.aces, unit=ch["unit"])
            svc.pkg.aces.put(_urel, _utree)
        except Exception as _de:
            note("电子模块同步设备块失败（%s → %s）：%r" % (key, _dkey, _de))
            _dev_added = {"error": str(_de)[:200]}
    return {"wpcost": wkey, "key": key, "state": "on" if on else "off"}
    _out_state = "on" if on else "off"
    _res = {"wpcost": wkey, "key": key, "state": _out_state}
    if _dev_added is not None:
        _res["deviceBlock"] = _dev_added
    return _res


# ---------------------------------------------------------------- 双稳改装件可见性
_STAB_MOD = "tank_stabilizer_system_mod"
_UI_MODS_CSV = "lang/units_modifications.csv"
# 名称/描述：语言列顺序 = CSV 原列（ID;English;French;Italian;German;Spanish;Russian;
# Polish;Czech;Turkish;Chinese;Japanese;Portuguese;Ukrainian;Serbian;Hungarian;
# Korean;Belarusian;Romanian;TChinese;HChinese;Vietnamese;Comments）
_STAB_ROWS = [
    ["modification/tank_stabilizer_system_mod",
     "Two-plane stabilizer", "Stabilisateur deux axes", "Stabilizzatore su due assi",
     "Zweiachsiger Waffenstabilisator", "Estabilizador de dos ejes",
     "Двухплоскостной стабилизатор", "Stabilizator dwupłaszczyznowy",
     "Dvouosý stabilizátor", "İki eksenli stabilizatör",
     "双向稳定器", "双軸スタビライザー", "Estabilizador de dois eixos",
     "Двоплощинний стабілізатор", "Dvoosni stabilizator", "Kéttengelyes stabilizátor",
     "이축 안정기", "Двухплоскасны стабілізатар", "Stabilizator pe două axe",
     "雙向穩定器", "双向稳定器", "Bộ ổn định hai trục", ""],
    ["modification/tank_stabilizer_system_mod/desc",
     "Adds a two-plane gun stabilizer to older vehicles.",
     "Ajoute un stabilisateur deux axes aux véhicules anciens.",
     "Aggiunge uno stabilizzatore su due assi ai veicoli più vecchi.",
     "Fügt älteren Fahrzeugen einen zweiachsigen Waffenstabilisator hinzu.",
     "Añade un estabilizador de dos ejes a los vehículos antiguos.",
     "Добавляет двухплоскостной стабилизатор старым машинам.",
     "Dodaje dwupłaszczyznowy stabilizator do starszych pojazdów.",
     "Přidá starším vozidlům dvouosý stabilizátor.",
     "Eski araçlara iki eksenli stabilizatör ekler.",
     "为历史/老式载具加装双向稳定器。",
     "旧型車両に双軸スタビライザーを追加します。",
     "Adiciona um estabilizador de dois eixos a veículos antigos.",
     "Додає двоплощинний стабілізатор старим машинам.",
     "Dodaje dvoosni stabilizator starijim vozilima.",
     "Kéttengelyes stabilizátort ad a régebbi járművekhez.",
     "구형 차량에 이축 안정기를 추가합니다.",
     "Дадае двухплоскасны стабілізатар старым машынам.",
     "Adaugă un stabilizator pe două axe vehiculelor vechi.",
     "為歷史/老式載具加裝雙向穩定器。",
     "为历史/老式载具加装双向稳定器。",
     "Thêm bộ ổn định hai trục cho xe cũ.", ""],
]


def _csv_cell(v):
    return '"' + str(v).replace('"', '""') + '"'


def _sync_stab_visibility(svc, unit, on, store=None):
    """wpcost 条目 + lang/units_modifications.csv 六语行（名称/描述）。失败不阻断注入。"""
    out = {}
    if not unit:
        return out
    # 1) wpcost：modifications/<mod> 条目（tier/成本/效果引用）
    try:
        wkey = svc.unit.wpcost_key(unit) or unit
        wc = svc.pkg.char.load(W.WPC)
        u = W.first(wc, wkey)
        mods = W.first(u, "modifications") if isinstance(u, dict) else None
        if isinstance(mods, dict):
            node = W.first(mods, _STAB_MOD)
            if on and node is None:
                tpl = (W.first(mods, "tank_smoke_screen_system_mod")
                       or W.first(mods, "modern_tank_laser_rangefinder"))
                node = W.copy.deepcopy(tpl) if isinstance(tpl, dict) else W.mk_section({})
                for f, v in (("tier", 3), ("reqExp", 0), ("silver", 0),
                             ("value", 0), ("costGold", 0), ("openCostGold", 0)):
                    try:
                        if W.first(node, f) is None:
                            W.set_int(node, f, v)
                    except Exception:
                        pass
                _schema.apply_block(wc, "wpcost_mod_entry", True, key_factory=Name.of,
                                    select={"unit": wkey, "mod": _STAB_MOD},
                                    create=lambda: [node])
                svc.pkg.char.put(W.WPC, wc)
                out["wpcost"] = _STAB_MOD
            elif not on and node is not None:
                _schema.apply_block(wc, "wpcost_mod_entry", False, key_factory=Name.of,
                                    select={"unit": wkey, "mod": _STAB_MOD})
                svc.pkg.char.put(W.WPC, wc)
                out["wpcostRemoved"] = _STAB_MOD
    except Exception as exc:
        out["wpcostError"] = str(exc)[:160]
    # 1.5) 全局定义 config/modifications.blk：图标/modClass/tier（游戏改装件列表用）
    try:
        mb = svc.pkg.char.load("config/modifications.blk")
        gm = W.first(mb, "modifications") or mb
        if on and isinstance(gm, dict) and W.first(gm, _STAB_MOD) is None:
            gm[Name.of(_STAB_MOD)] = [W.mk_section({
                Name.of("modClass"): [W.Str("firepower")],
                Name.of("tier"): [W.Int(3)],
                Name.of("image"): [W.Str("!#ui/gameuiskin#tank_laser_rangefinder.avif")],
                Name.of("requiresModelReload"): [W.Bool(True)],
            })]
            svc.pkg.char.put("config/modifications.blk", mb)
            out["globalMod"] = _STAB_MOD
    except Exception as exc:
        out["globalModError"] = str(exc)[:160]
    # 2) lang csv：名称/描述（六语；其余语言回退英文）
    try:
        pkg = None
        for _get in ((lambda: store.lang) if store is not None else None,
                     lambda: svc.lang._store.lang,
                     lambda: svc.lang.package,
                     lambda: getattr(svc.pkg, "lang", None)):
            if _get is None:
                continue
            try:
                pkg = _get()
            except Exception:
                pkg = None
            if pkg is not None:
                break
        if pkg is None:
            raise RuntimeError("没有 lang 服务（needs 里要声明 'lang'，或 store.lang 不存在）")
        raw = pkg.raw(_UI_MODS_CSV)
        _bom = isinstance(raw, bytes) and raw.startswith(b"\xef\xbb\xbf")
        txt = raw.decode("utf-8-sig") if isinstance(raw, bytes) else str(raw)
        have = "modification/" + _STAB_MOD in txt
        if on and not have:
            nl = "\r\n" if "\r\n" in txt else "\n"
            lines = [ln for ln in txt.splitlines() if ln.strip()]
            rows = [";".join(_csv_cell(c) for c in r) for r in _STAB_ROWS]
            new_txt = nl.join(lines + rows) + nl
            pkg.put(_UI_MODS_CSV, (b"\xef\xbb\xbf" if _bom else b"") + new_txt.encode("utf-8"))
            out["langRows"] = len(rows)
        elif not on and have:
            lines = [ln for ln in txt.splitlines()
                     if "modification/" + _STAB_MOD not in ln or ln.strip() == ""]
            nl = "\r\n" if "\r\n" in txt else "\n"
            pkg.put(_UI_MODS_CSV, (b"\xef\xbb\xbf" if _bom else b"") + (nl.join(lines) + nl).encode("utf-8"))
            out["langRowsRemoved"] = True
    except Exception as exc:
        out["langError"] = str(exc)[:160]
    return out


@register_kind('devices', groups=('armor',), needs=('catalog', 'lang', 'pkg', 'unit'))
def devices(store, ch):
    """设备块注入：勾 = 把设备块 deepcopy 注入到该载具自己的 blk
        （gamedata/units/tankmodels/<unit>.blk 或 flightmodels/<unit>.blk），
        同时同步 wpcost 解锁对应改装件（否则游戏里改装件不存在，块效果无效）；
        取消 = 删除该块 + 上锁。依赖的火控/供电部件一并处理。"""
    svc = for_kind(store, ('catalog', 'pkg', 'unit'), 'devices')
    key = ch["key"]
    on = bool(ch.get("on"))
    rel, t = svc.unit.tree(ch["unit"])
    svc.catalog.ensure_dev_sources()
    r = DEV.apply_one(t, key, on, ch.get("params"), svc.catalog.dev_sources, svc.pkg.aces,
                      unit=ch.get("unit"))
    svc.pkg.aces.put(rel, t)
    wp = svc.catalog.sync_wpcost_device(ch["unit"], key, on)
    out = {"blk": rel, "key": key, **r}
    if wp is not None:
        out["wpcost"] = wp
    if key == "stabilizer" and on and isinstance(W.first(W.first(t, "modifications"), "tank_stabilizer_system_mod"), dict):
        try:
            out["visible"] = _sync_stab_visibility(svc, ch.get("unit"), True, store=store)
        except Exception as _ve:
            out["visibleError"] = str(_ve)[:160]
    elif key == "stabilizer" and not on:
        try:
            out["visible"] = _sync_stab_visibility(svc, ch.get("unit"), False, store=store)
        except Exception as _ve:
            out["visibleError"] = str(_ve)[:160]
    return out


@register_kind('device_restore', groups=('devices',), needs=('catalog', 'lang', 'pkg', 'unit'))
def device_restore(store, ch):
    """恢复原厂：用注入台账里存的快照整块写回（P1-4）。"""
    svc = for_kind(store, ('catalog', 'lang', 'pkg', 'unit'), 'device_restore')
    unit = str(ch.get("unit") or "")
    key = str(ch.get("key") or "")
    rel, t = svc.unit.tree(unit)
    rec = DEV._ledger_get(unit, key)
    if not rec or not rec.get("snap"):
        raise KeyError("没有该设备的原厂快照（只有本工具注入过/移除过的设备才有）")
    info = {"unit": unit, "key": key, "mode": rec.get("mode"), "when": rec.get("when")}
    # fix287：不再用「整车快照」覆盖整台车！只在该设备自己的范围内恢复（快照来自首次注入前，
    # 整车覆盖会把之后注入的 IRCM/自动跟踪/夜视/热成像/激光/雷达/APS 和用户改动一起抹掉）。
    r = DEV.restore_device(t, key, rec)
    svc.pkg.aces.put(rel, t)
    now_on = DEV.equipped(t, key, svc.pkg.aces)
    try:
        wp = svc.catalog.sync_wpcost_device(unit, key, bool(now_on))
    except Exception:
        wp = None
    DEV._ledger_del(unit, key)
    if key == "stabilizer":
        try:
            _sync_stab_visibility(svc, unit, False, store=store)   # 恢复原厂后清 wpcost + lang 行
        except Exception:
            pass
    out = {"blk": rel, "key": key, "restored": True, "equipped": bool(now_on), **info,
           "restore": r}
    if wp is not None:
        out["wpcost"] = wp
    return out


@register_kind('optics', groups=('optics',), needs=('pkg', 'unit'))
def optics(store, ch):
    """炮镜/望远镜放大倍率（FOV 越小倍率越高）。cockpit=炮手镜，commanderView=车长镜。"""
    svc = for_kind(store, ('pkg', 'unit'), 'optics')
    rel, t = svc.unit.tree(ch["unit"])
    wrote = []
    for slot, block_name in (("gunner", "cockpit"), ("commander", "commanderView")):
        zo = ch.get(slot)
        if not isinstance(zo, dict):
            continue
        b = W.first(t, block_name)
        if not isinstance(b, dict):
            continue
        for f, key in (("zoomOutFov", "zoomOutFov"), ("zoomInFov", "zoomInFov")):
            if zo.get(f) not in (None, ""):
                _set_float_checked(b, key, float(zo[f]))
                wrote.append(f"{block_name}/{key}")
    if not wrote:
        raise KeyError("没有可写的炮镜倍率字段")
    svc.pkg.aces.put(rel, t)
    return {"blk": rel, "wrote": wrote}


@register_kind('sensors_restore', groups=(), needs=('pkg', 'unit'))
def sensors_restore(store, ch):
    """恢复原车 sensors：清掉工具注入的雷达传感器（如虎王上残留的 Gepard SR/FR）。

        干净来源优先级：
          1) `work/patches/aces.vromfs.bin/gamedata/units/tankmodels/<unit>.blk`（工具留的原版块，实测干净）；
          2) `data/client-base/<版本>/aces.vromfs.bin` 里的同一台车（可能被安装器写脏）；
          3) 都没有 → 仅当 ch["drop"] 为真时，直接删掉顶层 sensors（无雷达车适用）。
        """
    svc = for_kind(store, ('pkg', 'unit'), 'sensors_restore')
    unit = ch["unit"]
    rel, t = svc.unit.tree(unit)
    clean = None
    src = None
    try:
        loose = W.GAME / "work/patches/aces.vromfs.bin" / (rel or "")
        if rel and loose.is_file():
            clean = W.dec(loose.read_bytes(), svc.pkg.aces.arch)
            src = "work/patches/" + rel
    except Exception:
        clean = None
    if not isinstance(clean, dict):
        try:
            base = W.GAME / "data/client-base" / "2.61.0.11" / "aces.vromfs.bin"
            if base.is_file():
                PK = W.Package("aces", base); PK.open()
                try:
                    b = PK.load(PK.resolve(rel))
                    if isinstance(b, dict):
                        clean, src = b, "base-aces/" + rel
                finally:
                    PK.close()
        except Exception:
            clean = None
    changed = []
    if isinstance(clean, dict):
        cs = W.first(clean, "sensors")
        if cs is None:
            if W.first(t, "sensors") is not None:
                _schema.apply_block(t, "sensors_drop", False, key_factory=Name.of)
                changed.append("sensors=删除")
        else:
            _schema.apply_block(t, "sensors_drop", True, key_factory=Name.of,
                                replace=lambda: [W.copy.deepcopy(cs)])
            changed.append("sensors=恢复快照")
        for f in ("radarAnimVar", "radarDeployTime", "radarAntenaSpeed", "onRadarAs"):
            cv = W.first(clean, f)
            if cv is None:
                if W.first(t, f) is not None:
                    t.pop(Name.of(f), None)
                    changed.append(f + "=删除")
            else:
                t[Name.of(f)] = [W.copy.deepcopy(cv)]
                changed.append(f + "=恢复")
    elif ch.get("drop"):
        if W.first(t, "sensors") is not None:
            _schema.apply_block(t, "sensors_drop", False, key_factory=Name.of)
            changed.append("sensors=删除（无干净快照，按 drop 处理）")
    else:
        raise KeyError("没有该车的干净 sensors 快照（work/patches/base-aces 都没有）；可传 drop=true 直接删除顶层 sensors")
    svc.pkg.aces.put(rel, t)
    return {"blk": rel, "source": src, "changed": changed}
