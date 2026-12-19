# -*- coding: utf-8 -*-
"""kind 域：weapon（8 个）—— 从 server.py 的 Store._kind_* 机械搬出。

由 tools/split_backend.py 生成（阶段 B），勿手改。重新生成：
    python tools/split_backend.py --phase B --domain weapon
"""
from ..registry import register_kind
from ..services import for_kind
from ..core import (_set_float_checked, _set_bool_checked)  # task-16：字段写入过 schema 校验
from ..core import (
    Name, W,
)


@register_kind('turret', groups=('firecontrol', 'ammo'), needs=('catalog', 'effects', 'pkg', 'unit'))
def turret(store, ch):
    """炮塔转速 + 总弹量：写载具 blk `commonWeapons/Weapon.speedYaw/speedPitch/bullets`，
        并同步 effects 覆写（smoke 等 66 台车都覆写了这些字段）。

        主炮选择：传 `blk`/`trigger`/`index` 指定；默认选第一门**非辅助炮**（旧实现取 Weapon[0]，
        多武器车常是 dummy/机枪 → 改了没效果）。
        """
    svc = for_kind(store, ('catalog', 'effects', 'pkg', 'unit'), 'turret')
    rel, t = svc.unit.tree(ch["unit"])
    cw = W.first(t, "commonWeapons")
    if not isinstance(cw, dict):
        raise KeyError("该载具没有 commonWeapons/Weapon")
    wpns = [x for x in W.all_of(cw, "Weapon") if isinstance(x, dict)]
    if not wpns:
        raise KeyError("该载具没有 commonWeapons/Weapon")
    want_blk = str(ch.get("blk") or "").replace("\\", "/").lower()
    want_trig = str(ch.get("trigger") or "")
    idx = ch.get("index")
    target = None
    if idx not in (None, ""):
        try:
            target = wpns[int(idx)]
        except Exception:
            raise KeyError("index 越界（共 %d 门）" % len(wpns))
    elif want_blk:
        target = next((w for w in wpns
                       if str(W.gvt(w, "blk") or "").replace("\\", "/").lower() == want_blk), None)
    elif want_trig:
        target = next((w for w in wpns if str(W.gvt(w, "trigger") or "") == want_trig), None)
    if target is None:
        target = next((w for w in wpns
                       if not __import__("re").search(svc.catalog.aux_weapon_re,
                                                      str(W.gvt(w, "blk") or "").lower())), wpns[0])
    blk = str(W.gvt(target, "blk") or "")
    wrote = []
    for f in ("speedYaw", "speedPitch"):
        if ch.get(f) not in (None, ""):
            wrote += svc.effects.write_with_effects(t, "commonWeapons/Weapon{blk=%s}/%s" % (blk, f),
                                             float(ch[f]))
    if ch.get("bullets") not in (None, ""):
        wrote += svc.effects.write_with_effects(t, "commonWeapons/Weapon{blk=%s}/bullets" % blk,
                                         int(float(ch["bullets"])))
    if not wrote:
        raise KeyError("炮塔参数没有可写字段（speedYaw/speedPitch/bullets 都没传）")
    svc.pkg.aces.put(rel, t)
    return {"blk": rel, "wrote": wrote, "weapon": {"blk": blk,
            "trigger": str(W.gvt(target, "trigger") or "")}}


@register_kind('weapon_pitch', groups=('firecontrol',), needs=('catalog', 'effects', 'pkg', 'unit'))
def weapon_pitch(store, ch):
    """火炮射界：commonWeapons/Weapon 的 limits.pitch / limits.yaw / limitsTable（随炮塔 yaw 分段）。

        主炮选择（旧实现只取 `W.first(Weapon)` —— 有些车第 0 个是 dummy/机枪，改了没效果）：
          * 传 `index` → 只改该序号；
          * 传 `blk`   → 只改 blk 相同的（可能多门同型炮）；
          * 传 `all:true` → 改所有 Weapon；
          * 默认 → 改**所有非机枪/非占位炮**（dummy/machinegun/smoke），没有则退回第 0 个。
        """
    svc = for_kind(store, ('catalog', 'effects', 'pkg', 'unit'), 'weapon_pitch')
    rel, t = svc.unit.tree(ch["unit"])
    cw = W.first(t, "commonWeapons")
    if not isinstance(cw, dict):
        raise KeyError("没有 commonWeapons（不是坦克/舰船？）")
    wpns = [x for x in W.all_of(cw, "Weapon") if isinstance(x, dict)]
    if not wpns:
        raise KeyError("没有主炮")
    want_idx = ch.get("index")
    want_blk = str(ch.get("blk") or "").replace("\\", "/").lower()
    if want_idx not in (None, ""):
        try:
            _i = int(want_idx)
        except Exception:
            raise KeyError("index 不是整数")
        if _i < 0 or _i >= len(wpns):
            raise KeyError("index 越界（共 %d 门）" % len(wpns))
        targets = [_i]
    elif want_blk:
        targets = [i for i, x in enumerate(wpns)
                   if str(W.gvt(x, "blk") or "").replace("\\", "/").lower() == want_blk]
        if not targets:
            raise KeyError("该载具没有 blk = %s 的炮" % ch.get("blk"))
    elif ch.get("all") is True:
        targets = list(range(len(wpns)))
    else:
        targets = [i for i, x in enumerate(wpns)
                   if not __import__("re").search(svc.catalog.aux_weapon_re,
                                                  str(W.gvt(x, "blk") or "").lower())]
        if not targets:
            targets = [0]
    pitch = ch.get("pitch")
    pmin = pmax = None
    if isinstance(pitch, (list, tuple)) and len(pitch) >= 2:
        pmin, pmax = pitch[0], pitch[1]
    elif isinstance(pitch, dict):
        pmin, pmax = pitch.get("min"), pitch.get("max")
    if pmin in (None, "") and pmax in (None, ""):
        raise KeyError("俯仰角上下限至少填一个")
    yaw = ch.get("yaw")
    ymin = ymax = None
    if isinstance(yaw, (list, tuple)) and len(yaw) >= 2:
        ymin, ymax = yaw[0], yaw[1]
    elif isinstance(yaw, dict):
        ymin, ymax = yaw.get("min"), yaw.get("max")
    written = []
    _report_pitch = None
    for _i in targets:
        wpn = wpns[_i]
        _cur = (W.weapon_pitch(wpn) or {}).get("pitch")
        _cmin, _cmax = (float(_cur[0]), float(_cur[1])) if isinstance(_cur, (list, tuple)) and len(_cur) >= 2 else (None, None)
        _emin = float(pmin) if pmin not in (None, "") else _cmin
        _emax = float(pmax) if pmax not in (None, "") else _cmax
        if _emin is None or _emax is None:
            raise KeyError("该炮没有原俯仰角（limits.pitch），不能只填单边")
        W.set_weapon_pitch(wpn, _emin, _emax, ch.get("table"),
                           None if ymin in (None, "") else float(ymin),
                           None if ymax in (None, "") else float(ymax))
        # 同步 effects 覆写（smoke 等改装件把 limits/limitsTable 整段复制过）
        _wb = str(W.gvt(wpn, "blk") or "")
        for _f in ("limits", "limitsTable"):
            _node = W.first(wpn, _f)
            if _node is not None:
                svc.effects.write_with_effects(t, "commonWeapons/Weapon{blk=%s}/%s" % (_wb, _f),
                                        _node, must=False)
        written.append({"index": _i, "blk": _wb,
                        "trigger": str(W.gvt(wpn, "trigger") or "")})
        if _report_pitch is None:
            _report_pitch = [_emin, _emax]
    svc.pkg.aces.put(rel, t)
    return {"blk": rel, "pitch": _report_pitch, "count": len(written),
            "written": written,
            "yaw": None if ymin is None else [float(ymin), float(ymax)]}


@register_kind('weapon_reload', groups=('ammo', 'firecontrol'), needs=('ammo', 'effects', 'pkg', 'unit'))
def weapon_reload(store, ch):
    """炮/机枪装填：**游戏读载具 blk 的 `commonWeapons/Weapon[trigger].shotFreq`**
        （虎王 unit=0.1334 优先于炮文件的 0.117）；只写炮文件对这类车无效（fix150 根因）。

        现在同时写三处：
          1) 载具 blk `commonWeapons/Weapon{blk=...}/shotFreq|reloadTime`（游戏真正读的）；
          2) 炮文件 `shotFreq|reloadTime`（对载具 blk 没覆盖的车生效）；
          3) `modifications/*/effects/commonWeapons/Weapon{blk=...}/shotFreq|reloadTime`
             （smoke 等改装件的旧快照，启用时会覆盖，必须同步/删除）。
        返回 data["wrote"] 明细。
        """
    svc = for_kind(store, ('ammo', 'effects', 'pkg', 'unit'), 'weapon_reload')
    wrote = []
    rel, gun = svc.ammo.gun(ch["blk"])
    unit = ch.get("unit")
    fields = [f for f in ("shotFreq", "reloadTime") if ch.get(f) not in (None, "")]
    if not fields:
        raise KeyError("缺 shotFreq/reloadTime")
    # 2) 炮文件
    for f in fields:
        _set_float_checked(gun, f, float(ch[f]))
        wrote.append("weapon-file/%s=%r" % (f, float(ch[f])))
    svc.pkg.aces.put(rel, gun)
    # 1) 载具 blk + 3) effects 覆写（同一套通用引擎）
    if unit:
        urel, tree = svc.unit.tree(unit)
        blk = str(ch.get("blk") or "")
        for f in fields:
            path = "commonWeapons/Weapon{blk=%s}/%s" % (blk, f)
            try:
                wrote += svc.effects.write_with_effects(tree, path, float(ch[f]))
            except KeyError:
                # 该车载具层没有这个字段（如 Maus/E-100 的 128mm_KwK44：只有炮文件有 shotFreq）
                # → 不报错，炮文件已经写过；返回里说明「载具层无覆盖」。
                wrote.append("vehicle-layer/%s 缺失（该车只有炮文件层，已写炮文件）" % f)
        svc.pkg.aces.put(urel, tree)
    # 孪生武器文件
    twins = svc.effects.twin_weapon_rels(rel)

    def _mirror(t, _p):
        n = 0
        for f in fields:
            _set_float_checked(t, f, float(ch[f]))
            n += 1
        return n or None

    tw = svc.effects.mirror_weapon_edit(twins, _mirror, None, "weapon_reload")
    out = {"blk": rel, "wrote": wrote}
    if tw:
        out["twins"] = tw
    return out


@register_kind('gun_dispersion', groups=('ammo', 'firecontrol'), needs=('ammo', 'pkg'))
def gun_dispersion(store, ch):
    """枪炮散布（射击精度）：写炮 blk 顶层 maxDeltaAngle（水平）/ maxDeltaAngleVertical（垂直）。

        payload: {blk, horizontal?, vertical?} —— 单位 rad（游戏内就是弧度，0.028 ≈ 1.6°）。
        改小 = 更准（打得更集中）；改大 = 更散。留空 = 不改；字段不存在（如部分机炮没有垂直项）→ 跳过不报错。
        注意：这里改的是**这门炮的散布**（所有用该炮文件的载具都受影响，包含孪生副本）。
        """
    svc = for_kind(store, ('ammo', 'pkg'), 'gun_dispersion')
    rel, gun = svc.ammo.gun(ch["blk"])
    wrote = []
    for f, key in (("horizontal", "maxDeltaAngle"), ("vertical", "maxDeltaAngleVertical")):
        if ch.get(f) in (None, ""):
            continue
        try:
            v = float(ch[f])
        except Exception:
            raise KeyError("%s 不是有效数字：%s" % (key, ch[f]))
        if v < 0 or v > 3.2:
            raise KeyError("%s 超出合理范围 0~3.2 rad（≈0~183°）：%s" % (key, ch[f]))
        if W.first(gun, key) is not None:
            _set_float_checked(gun, key, v)
            wrote.append("%s=%.4f rad（≈%.2f°）" % (key, v, v * 57.29578))
        else:
            wrote.append("%s(该炮无此字段，已跳过)" % key)
    if not wrote:
        raise KeyError("没有可写的散布字段（horizontal/vertical 都空着）")
    svc.pkg.aces.put(rel, gun)
    return {"blk": rel, "wrote": wrote}


@register_kind('gun_overheat', groups=('ammo',), needs=('ammo', 'pkg'))
def gun_overheat(store, ch):
    """枪炮过热：把 overheat 两点曲线往「长时连射才起热」拉。
    payload: {blk, time?: 起热秒数（默认 200）}
    写炮文件顶层 overheat 与 *_new_gun 改装件的 overheat（所有用该炮文件的载具共享）。"""
    svc = for_kind(store, ('ammo', 'pkg'), 'gun_overheat')
    rel, gun = svc.ammo.gun(ch["blk"])
    t = float(ch.get("time") or 200)
    if t < 1 or t > 1000000:
        raise KeyError("time 超出合理范围 1~1000000")
    blocks = []
    if isinstance(W.first(gun, "overheat"), dict):
        blocks.append(W.first(gun, "overheat"))
    for k in list(gun.keys()):
        if str(k).endswith("_new_gun"):
            ng = W.first(gun, str(k))
            oh = W.first(ng, "overheat") if isinstance(ng, dict) else None
            if isinstance(oh, dict):
                blocks.append(oh)
    for oh in blocks:
        oh[Name.of("overheat")] = [W.Float2.of((t, 0.0)), W.Float2.of((t * 2, 0.001))]
    if not blocks:
        raise KeyError("该炮文件没有 overheat 块")
    svc.pkg.aces.put(rel, gun)
    return {"blk": rel, "wrote": len(blocks), "time": t}


@register_kind('bullet_edit', groups=('ammo',), needs=('ammo', 'pkg'))
def bullet_edit(store, ch):
    """原地改一条弹链里某一发弹的标量字段（caliber/mass/speed/Cx/bulletType/explosiveMass…）。
    payload: {blk, belt, index, fields:{...}}
    用 W.set_bullet 写；bulletType 必须真实存在。"""
    svc = for_kind(store, ('ammo', 'pkg'), 'bullet_edit')
    rel, gun = svc.ammo.gun(ch["blk"])
    belt = svc.ammo.belt(gun, str(ch.get("belt") or ""))
    idx = int(ch.get("index") or 0)
    if idx < 0 or idx >= len(belt.get("bullets") or []):
        raise KeyError("弹序号越界")
    bn = belt["bullets"][idx]
    fields = {k: v for k, v in (ch.get("fields") or {}).items() if v not in (None, "")}
    if "bulletType" in fields:
        bt = str(fields["bulletType"])
        if not svc.pkg.aces.resolve("gamedata/damage_model/projectile_types/%s.blk" % bt):
            raise ValueError("bulletType 不存在：%s" % bt)
    if not fields:
        raise KeyError("没有可写字段")
    W.set_bullet(bn, fields=fields)
    svc.pkg.aces.put(rel, gun)
    return {"blk": rel, "belt": belt["id"], "index": idx, "wrote": list(fields.keys())}


@register_kind('ammo_reregister', groups=('ammo',), needs=('ammo', 'catalog', 'lang', 'pkg', 'unit'))
def ammo_reregister(store, ch):
    """重登记一条弹种/弹链（覆盖旧的 wpcost/mods.blk 条目），修历史错误注册。
    payload: {unit, srcMod, newMod, label?, short?, tier?}"""
    svc = for_kind(store, ('ammo', 'catalog', 'lang', 'pkg', 'unit'), 'ammo_reregister')
    r = svc.ammo.register_ammo(str(ch["unit"]), str(ch["srcMod"]), str(ch["newMod"]),
                               str(ch.get("label") or ch["newMod"]), ch.get("short"),
                               int(ch.get("tier") or 0))
    return {"ok": True, **r}


@register_kind('ballistic_flag', groups=('firecontrol',), needs=('pkg', 'unit'))
def ballistic_flag(store, ch):
    """只单独写一个火控/瞄准布尔（例如 EEGS 的 haveCCRPForGun）。

        整组 fire_control 开关会一次写入 haveCCIPFor* / haveCCRPFor* / gyroSight /
        laserDesignator 等字段，对没有对应座舱/HUD 数据的老飞机可能让游戏崩溃；
        这里只动指定那一个。
        """
    svc = for_kind(store, ('pkg', 'unit'), 'ballistic_flag')
    flag = str(ch.get("flag") or "")
    if not flag or not flag.replace("_", "").isalnum():
        raise KeyError(f"非法字段名 {flag!r}")
    rel, t = svc.unit.tree(ch["unit"])
    before = W.gv(t, flag)
    on = bool(ch.get("on"))
    if on:
        _set_bool_checked(t, flag, True)
    else:
        try:
            t.pop(Name.of(flag), None)
        except Exception:
            pass
    svc.pkg.aces.put(rel, t)
    return {"blk": rel, "flag": flag, "before": before, "on": on}


@register_kind('revert_weapon', groups=(), needs=('effects', 'pkg'))
def revert_weapon(store, ch):
    """一键还原此武器原值：丢弃该成员（含 <name>_default 副本）的 in-memory 编辑，
        回到归档原字节。只动内存，装机才落盘。"""
    svc = for_kind(store, ('effects', 'pkg'), 'revert_weapon')
    rel = svc.pkg.aces.resolve(ch["blk"])
    if not rel:
        raise KeyError(f"武器文件不存在：{ch['blk']}")
    targets = [rel] + svc.effects.twin_weapon_rels(rel)
    reverted = []
    for r in targets:
        if r in svc.pkg.aces._trees or r in svc.pkg.aces.edited:
            svc.pkg.aces._trees.pop(r, None)
            svc.pkg.aces.edited.pop(r, None)
            reverted.append(r)
    return {"blk": rel, "reverted": reverted or None}


@register_kind('overheat', groups=(), needs=('pkg',))
def overheat(store, ch):
    """炮管过热表（全局）：overheat.blk 的 arcade/realistic/hardcore 三模式炮管过热参数。
        全局表，改一处影响所有载具。"""
    svc = for_kind(store, ('pkg',), 'overheat')
    rel = svc.pkg.aces.resolve(W.OVERHEAT_BLK)
    if not rel:
        raise KeyError(f"找不到 {W.OVERHEAT_BLK}")
    tree = svc.pkg.aces.load(rel)
    wrote = []
    for mname, fields in (ch.get("modes") or {}).items():
        m = W.first(tree, mname)
        if not isinstance(m, dict):
            continue
        for f in ("gunOverheatTime", "gunOverheatCooldownTime",
                  "gunCooldownTime", "gunTempAfterOverheat"):
            if fields.get(f) not in (None, ""):
                _set_float_checked(m, f, float(fields[f]))
                wrote.append(f"{mname}/{f}")
    if not wrote:
        raise KeyError("没有可写的过热字段")
    svc.pkg.aces.put(rel, tree)
    return {"blk": rel, "wrote": wrote, "global": True}


@register_kind('ref_weapon_dragcx', groups=(), needs=('ammo', 'effects', 'pkg'))
def ref_weapon_dragcx(store, ch):
    """引用武器的阻力系数：container 的 blk 指向的原版炸弹/导弹/火箭/干扰物。
        炸弹 → bomb/dragCx、导弹/火箭 → rocket/dragCx、其它 → 顶层 dragCx。
        改的是整份原版武器文件（全局，同型号共享）；字节相同的 _default 副本一起改。"""
    svc = for_kind(store, ('ammo', 'effects', 'pkg'), 'ref_weapon_dragcx')
    rel, gun = svc.ammo.gun(ch["blk"])
    twins = svc.effects.twin_weapon_rels(rel)
    before = W.weapon_dragcx(gun)
    key = W.set_weapon_dragcx(gun, ch["value"])
    svc.pkg.aces.put(rel, gun)
    tw = svc.effects.mirror_weapon_edit(
        twins, lambda t, v: W.set_weapon_dragcx(t, v), ch["value"], "ref_weapon_dragcx")
    out = {"blk": rel, "path": key, "before": before, "after": float(ch["value"]),
           "global": True}
    if tw:
        out["twins"] = tw
    return out
