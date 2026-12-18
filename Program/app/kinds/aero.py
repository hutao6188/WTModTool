# -*- coding: utf-8 -*-
"""kind 域：aero（5 个）—— 从 server.py 的 Store._kind_* 机械搬出。

由 tools/split_backend.py 生成（阶段 B），勿手改。重新生成：
    python tools/split_backend.py --phase B --domain aero
"""
from ..registry import register_kind
from ..services import for_kind
from ..core import (_set_float_checked)  # task-16：字段写入过 schema 校验
from ..core import (
    DEV, W,
)


@register_kind('air_simple', groups=('aero', 'power'), needs=('pkg', 'unit'))
def air_simple(store, ch):
    """气动简易模式：4 个滑块（机动性/稳定性/极速/机体强度）→ 多字段联动写入。

        payload: {kind:"air_simple", unit, dryRun?:bool,
                  params:{maneuver,stability,speed,strength}}
        dryRun=true 时只返回预览（不写内存）。
        """
    svc = for_kind(store, ('pkg', 'unit'), 'air_simple')
    unit = str(ch.get("unit") or "")
    fm_rel, tried = svc.unit.fm_rel(unit)
    if not fm_rel:
        raise KeyError("找不到该机的气动模型（%s）：试过 %s" % (unit, "、".join(tried or [])))
    fm = svc.pkg.aces.load(fm_rel)
    urel, ut = svc.unit.tree(unit)
    dry = bool(ch.get("dryRun"))
    r = DEV.apply_air_simple(fm, ut, ch.get("params") or {}, dry_run=dry)
    if not dry:
        svc.pkg.aces.put(fm_rel, fm)
        svc.pkg.aces.put(urel, ut)
    return {"blk": urel, "fmBlk": fm_rel, "dryRun": dry, **r}


@register_kind('air_aero', groups=('aero',), needs=('pkg', 'unit'))
def air_aero(store, ch):
    """改 fm blk 的气动字段。两套方言共用这一个变更类型（沿用前端 data-aa 通道）：
        旧格式 top/areas/focus/aerodynamics/stab/fin/fuselage；
        新格式 wing/wingAreas/wingArm/fusplane*/horstab*/verstab*/ailerons/elevator/rudder。"""
    svc = for_kind(store, ('pkg', 'unit'), 'air_aero')
    rel, fm_tried = svc.unit.fm_rel(ch["unit"])
    if not rel:
        raise KeyError(f"找不到气动模型（{ch['unit']}）：试过 "
                       + "、".join(fm_tried))
    fm = svc.pkg.aces.load(rel)
    buckets = {k: ch.get(k) for k in W.air_aero_bucket_names()}
    n = W.set_air_aero(fm, buckets)
    if not n:
        raise KeyError("气动字段没有可写项（data-aa 字段名不匹配或未传）")
    svc.pkg.aces.put(rel, fm)
    return {"blk": rel, "wrote": n, "dialect": ch.get("dialect")}


@register_kind('air_autotune', groups=('aero', 'power'), needs=('pkg', 'unit'))
def air_autotune(store, ch):
    """按目标功率/推力自动联动调整整条动力链，并把「保护类上限」拉满。

        自变量：power（目标最大功率）、thrust（可选，目标静态推力）。
        联动：Compressor 功率-高度曲线、Main/Power、ThrustMax0 按比例缩放；
        上限类（转限、过热时间、水温/油温、结构过载、起落架/襟翼限速）推到允许上限。
        返回逐字段 {field, before, after, note}，供界面标注。
        """
    svc = for_kind(store, ('pkg', 'unit'), 'air_autotune')
    fm_rel, fm_tried = svc.unit.fm_rel(ch["unit"])
    if not fm_rel:
        raise KeyError(f"找不到该机的气动模型（{ch['unit']}）：试过 "
                       + "、".join(fm_tried))
    fm = svc.pkg.aces.load(fm_rel)
    target = float(ch.get("power") or 0)
    t_thrust = ch.get("thrust")
    rows = []

    def _set(node, field, val, note):
        old = W.num_plain(W.gv(node, field))
        _set_float_checked(node, field, float(val))
        rows.append({"field": field, "before": old, "after": float(val), "note": note})

    # —— 每台发动机：功率曲线 + 推力 + 转限
    # P1-2：类型式（EngineTypeN/Main）时顶层 EngineN 只是空实例（只有 FuelSystemNum），
    # 以前这里遍历 EngineN → 除直连式以外什么都没改。改为复用 _air_engines 给出的真实 FM 键，
    # 并按 srcName 去重（同一个 EngineType0 只缩放一次）。
    _eng_box = svc.unit.engines(fm, svc.unit.is_heli(ch["unit"]))
    _seen = set()
    for _e in _eng_box.get("engines") or []:
        ks = str(_e.get("srcName") or _e.get("name") or "")
        if not ks or ks in _seen:
            continue
        _seen.add(ks)
        eng = W.first(fm, ks)
        m = W.first(eng, "Main") if isinstance(eng, dict) else None
        c = W.first(eng, "Compressor") if isinstance(eng, dict) else None
        if not isinstance(m, dict):
            continue
        cur = W.num_plain(W.gv(m, "Power")) or 0
        base = (W.num_plain(W.gv(c, "PowerConstRPM0")) if isinstance(c, dict) else None) or cur
        if target > 0 and base > 0:
            kk = target / float(base)
            if isinstance(c, dict):
                for f in ("Power0", "PowerConstRPM0", "PowerAtCeiling0"):
                    old = W.num_plain(W.gv(c, f))
                    if old:
                        _set(c, f, old * kk, f"功率曲线 ×{kk:.3f}")
            if cur:
                _set(m, "Power", cur * kk, f"功率 ×{kk:.3f}")
        if t_thrust not in (None, "", 0):
            thr = W.first(m, "ThrustMax")
            old_t = W.num_plain(W.gv(thr, "ThrustMax0")) if isinstance(thr, dict) else None
            if old_t and isinstance(thr, dict):
                kt = float(t_thrust) / old_t
                _set(thr, "ThrustMax0", t_thrust, f"推力 ×{kt:.3f}")
        # 转限：拉到上限（RPMMax 的 1.2 倍，最多 4500）
        rpm_max = W.num_plain(W.gv(m, "RPMMax")) or 0
        if rpm_max:
            cap = min(round(rpm_max * 1.2), 4500)
            old_a = W.num_plain(W.gv(m, "RPMMaxAllowed")) or 0
            if old_a < cap:
                _set(m, "RPMMaxAllowed", cap, "转限拉到上限")
        # 过热时间：拉到 600 s 上限
        t_node = W.first(eng, "Temperature")
        if isinstance(t_node, dict):
            old_oh = W.num_plain(W.gv(t_node, "OverheatTime")) or 0
            if old_oh and old_oh < 600:
                _set(t_node, "OverheatTime", 600, "过热时间拉到上限")
            for tf in ("WaterMaxTemp", "OilMaxTemp", "WaterMaxRPMTemp", "OilOutMaxRPMTemp"):
                old_tv = W.num_plain(W.gv(t_node, tf))
                if old_tv:
                    _set(t_node, tf, old_tv * 1.3, "散热上限 +30%")

    # —— 机体保护：起落架限速拉到上限（结构过载是 Float2，暂不动）
    ms = W.first(fm, "Mass")
    if isinstance(ms, dict):
        for f in ("GearDestructionIndSpeed",):
            old = W.num_plain(W.gv(ms, f))
            if old:
                _set(ms, f, old * 1.3, "起落架限速 +30%")
    if not rows:
        raise KeyError("没有可调整的字段")
    svc.pkg.aces.put(fm_rel, fm)
    return {"blk": fm_rel, "rows": rows}


@register_kind('air_material', groups=('aero', 'armor'), needs=('pkg',))
def air_material(store, ch):
    """改 armorclasses.blk 里某个材质类（全局库！改一处影响所有用该材质的飞机）。"""
    svc = for_kind(store, ('pkg',), 'air_material')
    ac_rel = svc.pkg.aces.resolve(W.AIR_ARMORCLASS)
    if not ac_rel:
        raise KeyError(f"找不到 {W.AIR_ARMORCLASS}")
    ac = svc.pkg.aces.load(ac_rel)
    fields = {f: ch.get(f) for f in W.ARMORCLASS_FIELDS if ch.get(f) not in (None, "")}
    n = W.air_material_apply(ac, ch["material"], fields)
    svc.pkg.aces.put(ac_rel, ac)
    return {"blk": ac_rel, "material": ch["material"], "wrote": n, "global": True}


@register_kind('container_dragcx', groups=(), needs=('ammo', 'effects', 'pkg'))
def container_dragcx(store, ch):
    """挂架自己的阻力系数：containers/*.blk 顶层 dragCx（没有就新建标量叶子，安全）。
        注意：挂架阻力 = container 顶层 dragCx（若有）+ 引用武器 dragCx，两者是独立字段。"""
    svc = for_kind(store, ('ammo', 'effects', 'pkg'), 'container_dragcx')
    rel, gun = svc.ammo.gun(ch["blk"])
    if not rel.lower().startswith("gamedata/weapons/containers/"):
        raise KeyError(f"{ch['blk']} 不是 containers 挂架（顶层 dragCx 只对挂架有效）")
    twins = svc.effects.twin_weapon_rels(rel)
    before = W.num_plain(W.gv(gun, "dragCx"))
    _set_float_checked(gun, "dragCx", float(ch["value"]))
    svc.pkg.aces.put(rel, gun)
    tw = svc.effects.mirror_weapon_edit(
        twins, lambda t, v: (_set_float_checked(t, "dragCx", float(v)), True)[1],
        ch["value"], "container_dragcx")
    out = {"blk": rel, "before": before, "after": float(ch["value"])}
    if tw:
        out["twins"] = tw
    return out


@register_kind('air_limits', groups=('aero',), needs=('pkg', 'unit'))
def air_limits(store, ch):
    """飞机结构/速度上限直写（fm blk 已存在的叶子）：给「高速不损坏 / 结构上限」用。

    payload: {unit, fields: {"路径/字段": 值}}
      路径按 / 分层，例："Aerodynamics/WingPlane/Strength/VNE"、"Aerodynamics/WingPlane/Strength/MNE"、
      "VneControl"、"Mass/GearDestructionIndSpeed"、"flapsLimByMach"。
      值：数字，或 [x,y]/[a,b,c,d]（沿用原 Float2/3/4 类型写回）。
      只改已存在叶子；不存在 → 返回 skipped（不凭空造字段）；非有限数/负值/超大 → 报错不写。
    """
    svc = for_kind(store, ('pkg', 'unit'), 'air_limits')
    fm_rel, tried = svc.unit.fm_rel(ch["unit"])
    if not fm_rel:
        raise KeyError("找不到该机的气动模型（%s）：试过 %s" % (ch["unit"], "、".join(tried or [])))
    fm = svc.pkg.aces.load(fm_rel)
    wrote, skipped = [], []
    for path, val in (ch.get("fields") or {}).items():
        if val is None or val == "":
            continue
        segs = [s for s in str(path).split("/") if s]
        node = fm
        for s in segs[:-1]:
            node = W.first(node, s)
            if not isinstance(node, dict):
                node = None
                break
        key = segs[-1]
        cur = W.first(node, key) if isinstance(node, dict) else None
        if cur is None:
            skipped.append(str(path))
            continue
        try:
            if isinstance(cur, (list, tuple)):
                cls = type(cur)
                raw = val if isinstance(val, (list, tuple)) else [val]
                vals = [float(x) for x in raw]
                if len(vals) != len(cur):
                    raise ValueError("分量数应为 %d" % len(cur))
                if any((v != v) or abs(v) == float("inf") or v < 0 or v > 1e7 for v in vals):
                    raise ValueError("分量越界")
                node[W.Name.of(key)] = [cls.of(tuple(vals))]
            else:
                fv = float(val)
                if (fv != fv) or abs(fv) == float("inf") or fv < 0 or fv > 1e7:
                    raise ValueError("数值越界")
                W.set_float(node, key, fv)
            wrote.append(str(path))
        except Exception as e:
            raise KeyError("字段 %s 写失败：%r" % (path, e))
    if wrote:
        svc.pkg.aces.put(fm_rel, fm)
    return {"fmBlk": fm_rel, "wrote": wrote, "skipped": skipped}
