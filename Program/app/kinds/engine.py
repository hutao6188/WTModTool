# -*- coding: utf-8 -*-
"""kind 域：engine（6 个）—— 从 server.py 的 Store._kind_* 机械搬出。

由 tools/split_backend.py 生成（阶段 B），勿手改。重新生成：
    python tools/split_backend.py --phase B --domain engine
"""
from ..registry import register_kind
from ..services import for_kind
from ..core import (_set_float_checked, _set_str_checked)  # task-16：字段写入过 schema 校验
from ..core import (
    Float, Name, W,
)


@register_kind('engine', groups=('power',), needs=('pkg', 'unit'))
def engine(store, ch):
    svc = for_kind(store, ('pkg', 'unit'), 'engine')
    rel, t = svc.unit.tree(ch["unit"])
    eng = W.first(W.first(t, "VehiclePhys"), "engine")
    if not isinstance(eng, dict):
        raise KeyError("该载具没有 VehiclePhys/engine —— 这是坦克放发动机（马力/转速）的位置；"
                           "飞机没有这个块，它的发动机在 gamedata/flightmodels/fm/<unit>.blk 的 "
                           "Engine0 / Engine1 里（飞机/直升机请到「动力」页签改推力与质量）")
    before = W.num_plain(W.gv(eng, "horsePowers"))
    wrote = []
    if ch.get("horsePowers") not in (None, ""):
        _set_float_checked(eng, "horsePowers", float(ch["horsePowers"]))
        wrote.append("horsePowers")
    if ch.get("maxRPM") not in (None, ""):
        _set_float_checked(eng, "maxRPM", float(ch["maxRPM"]))
        wrote.append("maxRPM")
    if not wrote:
        raise KeyError("发动机参数没有可写字段（horsePowers/maxRPM 都没传）")
    svc.pkg.aces.put(rel, t)
    return {"blk": rel, "before": before, "wrote": wrote}


@register_kind('air_engine', groups=('power',), needs=('pkg', 'unit'))
def air_engine(store, ch):
    """飞机发动机/质量：改 flightmodels/fm/<unit>.blk 的 EngineN/Main 与 Mass 块。
        （坦克的 VehiclePhys/engine 只对坦克有效，飞机没有那个块。）"""
    svc = for_kind(store, ('pkg', 'unit'), 'air_engine')
    fm_rel, fm_tried = svc.unit.fm_rel(ch["unit"])
    if not fm_rel:
        raise KeyError(f"找不到该机的气动模型（{ch['unit']}）：试过 "
                       + "、".join(fm_tried))
    fm = svc.pkg.aces.load(fm_rel)
    wrote = []
    for e in (ch.get("engines") or []):
        nm = str(e.get("name") or "")
        src = str(e.get("srcName") or nm)   # 类型式（me_264）写回 EngineType0 而非空实例 Engine0
        node = svc.pkg.unwrap_blk(W.first(fm, src))
        m = svc.pkg.unwrap_blk(W.first(node, "Main")) if node is not None else None
        if m is None:
            continue
        for f, key in (("power", "Power"), ("rpmNom", "RPMNom"),
                       ("rpmMax", "RPMMax"), ("rpmMaxAllowed", "RPMMaxAllowed"),
                       ("fuelFull", "FuelConsumptionOnFullThr")):
            if e.get(f) not in (None, ""):
                _v = float(e[f])
                # 防呆：功率/转速写 0 或离谱值会让游戏把马力算成负数（-313235 这种）
                if key in ("Power", "RPMNom", "RPMMax", "RPMMaxAllowed") and _v <= 0:
                    raise KeyError(f"{nm}/{key} 必须是正数（当前 {e[f]}）")
                if key == "Power" and _v > 20000:
                    raise KeyError(f"{nm}/Power={e[f]} 过大（正常螺旋桨机 300~3000）")
                _set_float_checked(m, key, _v)
                wrote.append(f"{src}/{key}")
        _tm = e.get("tableThrustMult")
        if _tm not in (None, ""):
            # 真正生效的推力在 EngineTypeN/Main/ThrustMax 的「高度 x 速度」网格上：
            # 把网格里所有数值叶子（排除 Altitude_*/Velocity_* 轴）整体乘一个系数。
            try:
                _k = float(_tm)
                _tmnode = svc.pkg.unwrap_blk(W.first(m, "ThrustMax"))
                if _tmnode is not None:
                    _cnt = [0]

                    def _scale_grid(n):
                        """把网格里所有数值叶子乘系数（z 轴 Altitude_*/Velocity_* 不动）。

                            关键：blk 的叶子值是 [Float]（列表包标量），必须先解包判「是不是
                            单个数值」，不能见 list 就当子节点递归 —— 否则永远写不到值。
                            """
                        if isinstance(n, dict):
                            for kk in list(n.keys()):
                                ks = str(getattr(kk, "value", kk))
                                if ks.startswith("Altitude_") or ks.startswith("Velocity_"):
                                    continue
                                cur = svc.pkg.blk_leaf_num(n[kk])
                                if cur is None:
                                    _scale_grid(n[kk])
                                else:
                                    # 用原 key 对象写回，保持 [Float] 的列表形状
                                    n[kk] = [W.Float(float(cur) * _k)]
                                    _cnt[0] += 1
                        elif isinstance(n, (list, tuple)):
                            for v in n:
                                _scale_grid(v)

                    _scale_grid(_tmnode)
                    if _cnt[0]:
                        wrote.append("%s/Main/ThrustMax 网格 x%s (%d 点)" % (src, _k, _cnt[0]))
            except Exception:
                pass
        _mult = e.get("nozzleThrustMult")
        if _mult not in (None, ""):
            # 喷气机（EF-2000 这类）推力上限在 EngineN/Nozzle0/ThrustMax，不在 Main/ThrustMax/ThrustMax0
            try:
                _m = float(_mult)
                _nz = svc.pkg.unwrap_blk(W.first(node, "Nozzle0"))
                if _nz is not None:
                    _cur = W.num_plain(W.gv(_nz, "ThrustMax"))
                    if _cur:
                        _set_float_checked(_nz, "ThrustMax", _cur * _m)
                        wrote.append("%s/Nozzle0/ThrustMax x%s" % (nm, _m))
            except Exception:
                pass
        if e.get("thrustMax0") not in (None, ""):
            thr = svc.pkg.unwrap_blk(W.first(m, "ThrustMax"))
            if thr is not None:
                _set_float_checked(thr, "ThrustMax0", float(e["thrustMax0"]))
                wrote.append(f"{src}/ThrustMax0")
        # 真正决定「最大功率/起飞功率」的是 Compressor 的功率-高度曲线，
        # 只改 Main/Power 游戏里几乎没变化。
        comp = e.get("compressor") or {}
        cp = svc.pkg.unwrap_blk(W.first(node, "Compressor"))   # Compressor 是 Main 的兄弟节点
        if cp is not None:
            for ck in ("Power0", "PowerConstRPM0", "PowerAtCeiling0"):
                if comp.get(ck) not in (None, ""):
                    _set_float_checked(cp, ck, float(comp[ck]))
                    wrote.append(f"{nm}/Compressor/{ck}")
    # 油耗：FuelConsumptionOn* 在 EngineTypeN/Main 里。同一个 EngineType 会被
    # Engine0/Engine1… 多处引用（前端也是每台发动机各发一条），必须按 srcName 去重，
    # 否则同一组叶子会被处理两次。
    #   fuelBurnMult —— 倍率（在当前值上乘）
    #   fuelBurn     —— 绝对值（4 个字段直接写成这个数，想“油耗设成 0.001”用它）
    _fb = ch.get("fuelBurnMult")
    _fa = ch.get("fuelBurn")
    if _fb not in (None, "") or _fa not in (None, ""):
        _fk = None if _fb in (None, "") else float(_fb)
        _fv = None if _fa in (None, "") else float(_fa)
        if _fk is not None and _fk <= 0:
            raise KeyError(f"fuelBurnMult 必须为正数（当前 {ch['fuelBurnMult']}）")
        if _fv is not None and _fv <= 0:
            raise KeyError(f"fuelBurn 必须为正数（当前 {ch['fuelBurn']}）")
        _done = set()
        _cnt_mul = 0
        _cnt_abs = 0
        for e in (ch.get("engines") or []):
            src = str(e.get("srcName") or e.get("name") or "")
            if not src or src in _done:
                continue
            _done.add(src)
            _m = svc.pkg.unwrap_blk(W.first(svc.pkg.unwrap_blk(W.first(fm, src)), "Main"))
            if _m is None:
                continue
            for _f in ("FuelConsumptionOnIdle", "FuelConsumptionOnHalfThr",
                       "FuelConsumptionOnFullThr", "FuelConsumptionOnWEP"):
                if W.first(_m, _f) is None:
                    continue
                if _fk is not None:
                    _cur = svc.pkg.blk_leaf_num(W.first(_m, _f))
                    if _cur is None:
                        continue
                    _set_float_checked(_m, _f, float(_cur) * _fk)
                    _cnt_mul += 1
                if _fv is not None:           # 绝对值后写，覆盖倍率结果
                    _set_float_checked(_m, _f, _fv)
                    _cnt_abs += 1
        if _cnt_mul:
            wrote.append("发动机油耗 FuelConsumptionOn* x%s (%d 项)" % (_fk, _cnt_mul))
        if _cnt_abs:
            wrote.append("发动机油耗 FuelConsumptionOn* = %s (%d 项)" % (_fa, _cnt_abs))
    ms = svc.pkg.unwrap_blk(W.first(fm, "Mass"))
    # 起落架限速 Mass/GearDestructionIndSpeed（km/h）：接地/滑跑速度超过它就判「起落架折断」，
    # 与部件 hp 无关（hp 只影响被打时耐打）。留空 = 不改；机型没有该字段 → 不新建、不报错。
    if ch.get("gearSpeed") not in (None, ""):
        try:
            _gs = float(ch["gearSpeed"])
        except Exception:
            raise KeyError("起落架限速不是有效数字：%s" % (ch["gearSpeed"],))
        if _gs <= 0:
            raise KeyError("起落架限速必须 > 0（km/h）")
        if ms is not None and W.first(ms, "GearDestructionIndSpeed") is not None:
            _set_float_checked(ms, "GearDestructionIndSpeed", _gs)
            wrote.append("Mass/GearDestructionIndSpeed=%.0f km/h" % _gs)
        else:
            wrote.append("Mass/GearDestructionIndSpeed(该机型无此字段，已跳过)")
    # 超速解体（结构限速 Vne）：真正决定「机体超速解体」的是 fm 顶层的
    #   Vne（km/h，多数螺旋桨/早期喷气）/ VneMach（马赫限速）/ VneControl（受控速度上限，
    #   部分喷气机只有它、没有 Vne，如 mig-15）。
    # 注意：这**不是** G 过载（拉杆解体）——G 过载在 Mass/WingCritOverload（Float2），未在本组开放。
    for _f, _k, _unit in (("vne", "Vne", "km/h"),
                          ("vneControl", "VneControl", "km/h"),
                          ("vneMach", "VneMach", "Mach")):
        if ch.get(_f) in (None, ""):
            continue
        try:
            _vv = float(ch[_f])
        except Exception:
            raise KeyError("%s 不是有效数字：%s" % (_k, ch[_f]))
        if _vv <= 0:
            raise KeyError("%s 必须 > 0" % _k)
        if W.first(fm, _k) is not None:
            _set_float_checked(fm, _k, _vv)
            wrote.append("%s=%.3f %s（超速解体限速）" % (_k, _vv, _unit))
        else:
            wrote.append("%s(该机型无此字段，已跳过)" % _k)
    mm = ch.get("mass") or {}
    if ms is not None:
        # 油量倍率：MaxFuelMass0 是「可选择的最大载油量」，但真正存油的是
        # Mass/Parts/tankN_capacity（原版两者之和严格相等，改一个不改另一个会被游戏
        # 按小的那个卡住）。所以整体同倍率放大，保持「总容量 = 各油箱之和」。
        _fuel = ch.get("fuelMult")
        if _fuel not in (None, ""):
            _fk = float(_fuel)
            if _fk <= 0:
                raise KeyError(f"fuelMult 必须为正数（当前 {ch['fuelMult']}）")
            _cnt_mf = 0
            for _f in ("MaxFuelMass0", "FuelAccumulatorCapacity0"):
                _cur = svc.pkg.blk_leaf_num(W.first(ms, _f))
                if _cur:
                    _set_float_checked(ms, _f, float(_cur) * _fk)
                    _cnt_mf += 1
            _parts = svc.pkg.unwrap_blk(W.first(ms, "Parts"))
            _cnt_tank = 0
            if _parts is not None:
                for _k in list(_parts.keys()):
                    _ks = str(getattr(_k, "value", _k))
                    if not _ks.endswith("_capacity"):
                        continue
                    _cur = svc.pkg.blk_leaf_num(_parts[_k])
                    if _cur is None:
                        continue
                    _parts[_k] = [W.Float(float(_cur) * _fk)]
                    _cnt_tank += 1
            if _cnt_mf:
                wrote.append("Mass/MaxFuelMass0,+蓄压器 x%s" % _fk)
            if _cnt_tank:
                wrote.append("Mass/Parts 油箱容量 x%s (%d 个)" % (_fk, _cnt_tank))
        for f in ("EmptyMass", "Takeoff", "MaxFuelMass0", "OilMass"):
            if mm.get(f) not in (None, ""):
                _set_float_checked(ms, f, float(mm[f]))
                wrote.append(f"Mass/{f}")
    if not wrote:
        raise KeyError("没有可写的发动机/质量字段")
    svc.pkg.aces.put(fm_rel, fm)
    return {"blk": fm_rel, "wrote": wrote}


@register_kind('air_tw', groups=('power',), needs=('catalog', 'pkg', 'unit'))
def air_tw(store, ch):
    """建议 1：按**推重比**自动匹配联动（对应坦克侧已有的「按功率自动匹配联动」）。

        自变量：ratio = 目标推重比 T/W（静态推力 N ÷ (起飞质量 kg × 9.80665)）。
        mode：
          engine —— 只调发动机（各发动机 ThrustMax0 / Power / Compressor 功率曲线按同一比例缩放）
          mass   —— 只调质量（EmptyMass / Takeoff / MaxFuelMass0 / OilMass 按同一比例缩放）
          both   —— 两边各走一半（推力 ×√k、质量 ÷√k），推重比同样达标，手感折中
        返回逐字段 {field, before, after, note} + summary（联动前后的推重比 / 质量 / 推力），
        前端「按推重比自动匹配联动」弹窗直接拿 rows 列表逐项标注。
        """
    svc = for_kind(store, ('catalog', 'pkg', 'unit'), 'air_tw')
    fm_rel, fm_tried = svc.unit.fm_rel(ch["unit"])
    if not fm_rel:
        raise KeyError(f"找不到该机的气动模型（{ch['unit']}）：试过 "
                       + "、".join(fm_tried))
    fm = svc.pkg.aces.load(fm_rel)
    try:
        want = float(ch.get("ratio"))
    except (TypeError, ValueError):
        want = 0.0
    if not (0 < want <= 50):
        raise KeyError("目标推重比必须在 0～50 之间（例：F-16 空战约 1.1，客机约 0.3）")
    mode = str(ch.get("mode") or "both").lower()
    if mode not in ("engine", "mass", "both"):
        mode = "both"
    box = svc.unit.engines(fm, svc.unit.is_heli(ch["unit"]))
    perf = svc.catalog.air_perf(box)
    cur_tw = perf.get("tw")
    mass0 = perf.get("massTakeoff")
    if not cur_tw:
        raise KeyError("这台飞机没有可用的静态推力（Main/ThrustMax/ThrustMax0），"
                           "无法按推重比联动；请改用「按功率自动匹配联动」")
    if float(cur_tw) < 0.05:
        raise KeyError("这台飞机/直升机的静态推力字段只是象征值（推重比算出来 %.4f），"
                           "不能当推重比用；请改用「按功率自动匹配联动」" % float(cur_tw))
    if not mass0:
        raise KeyError("这台飞机没有 Mass/Takeoff，无法按推重比联动")
    cur_tw = float(cur_tw)
    mass0 = float(mass0)
    thrust0 = float(perf.get("thrustTotal") or 0)
    power0 = float(perf.get("powerTotal") or 0)
    if abs(want - cur_tw) < 1e-6:
        raise KeyError("目标推重比与当前值一致（%s），无需联动；改个目标值再执行" % cur_tw)
    k_thrust, k_mass = 1.0, 1.0
    if mode == "engine":
        k_thrust = want / cur_tw
    elif mode == "mass":
        k_mass = cur_tw / want
    else:
        r = (want / cur_tw) ** 0.5
        k_thrust, k_mass = r, 1.0 / r
    if not (0.05 <= k_thrust <= 20) or not (0.05 <= k_mass <= 20):
        raise KeyError("联动比例超出安全范围（推力 ×%.3f / 质量 ×%.3f）；请检查目标推重比"
                       % (k_thrust, k_mass))
    rows = []

    def _set(node, field, val, note):
        old = W.num_plain(W.gv(node, field))
        _set_float_checked(node, field, float(val))
        rows.append({"field": field, "before": old,
                     "after": round(float(val), 3), "note": note})

    # —— 发动机：静态推力 + 功率 + 功率曲线按同一比例缩放（保持原有推力/功率比）
    if k_thrust != 1.0:
        seen_src = set()
        for e in box.get("engines") or []:
            src = str(e.get("srcName") or e.get("name") or "")
            if not src or src in seen_src:
                continue
            seen_src.add(src)
            node = W.first(fm, src)
            m = W.first(node, "Main") if isinstance(node, dict) else None
            if not isinstance(m, dict):
                continue
            thr = W.first(m, "ThrustMax")
            old_t = W.num_plain(W.gv(thr, "ThrustMax0")) if isinstance(thr, dict) else None
            if isinstance(thr, dict) and old_t:
                nv = float(old_t) * k_thrust
                if not (0 < nv <= 2000000):
                    raise KeyError("%s/ThrustMax0 联动后为 %.1f N，超出安全范围" % (src, nv))
                _set(thr, "ThrustMax0", nv, "推力 ×%.4f（推重比 %s → %s）"
                     % (k_thrust, cur_tw, want))
            old_p = W.num_plain(W.gv(m, "Power"))
            if old_p:
                nv_p = float(old_p) * k_thrust
                if not (0 < nv_p <= 50000):
                    raise KeyError("%s/Power 联动后为 %.1f，超出安全范围" % (src, nv_p))
                _set(m, "Power", nv_p, "功率随推力同步 ×%.4f" % k_thrust)
            cp = W.first(node, "Compressor")      # 功率-高度曲线（真正决定最大功率）
            if isinstance(cp, dict):
                for ck in ("Power0", "PowerConstRPM0", "PowerAtCeiling0"):
                    ov = W.num_plain(W.gv(cp, ck))
                    if ov:
                        _set(cp, ck, float(ov) * k_thrust,
                             "功率曲线随推力同步 ×%.4f" % k_thrust)
    # —— 质量：空重 / 满油 / 起飞重量 / 滑油按同一比例缩放
    if k_mass != 1.0:
        ms = W.first(fm, "Mass")
        if not isinstance(ms, dict):
            raise KeyError("这台飞机没有 Mass 块，无法调整质量")
        for f in ("EmptyMass", "Takeoff", "MaxFuelMass0", "OilMass"):
            old = W.num_plain(W.gv(ms, f))
            if not old:
                continue
            nv = float(old) * k_mass
            if not (1 <= nv <= 300000):
                raise KeyError("Mass/%s 联动后为 %.1f kg，超出安全范围" % (f, nv))
            _set(ms, f, nv, "质量 ×%.4f（推重比 %s → %s）" % (k_mass, cur_tw, want))
    if not rows:
        raise KeyError("没有可调整的字段（这台飞机的推力/质量字段都不可用）")
    svc.pkg.aces.put(fm_rel, fm)
    after_tw = cur_tw * k_thrust / k_mass
    return {"blk": fm_rel, "rows": rows, "mode": mode,
            "summary": {"twBefore": round(cur_tw, 4),
                        "twAfter": round(after_tw, 4),
                        "massBefore": round(mass0, 1),
                        "massAfter": round(mass0 * k_mass, 1),
                        "thrustBefore": round(thrust0, 1),
                        "thrustAfter": round(thrust0 * k_thrust, 1),
                        "powerBefore": round(power0, 1),
                        "powerAfter": round(power0 * k_thrust, 1),
                        "kThrust": round(k_thrust, 4),
                        "kMass": round(k_mass, 4)}}


@register_kind('air_fuel', groups=('aero',), needs=('pkg', 'unit'))
def air_fuel(store, ch):
    """出击油量（起飞油量）：fm blk Mass 块 MaxFuelMass0 + Parts/tankN_capacity。
        只改本机自己的气动模型 blk（fmFile 指向的那份，非全局）。"""
    svc = for_kind(store, ('pkg', 'unit'), 'air_fuel')
    rel, fm_tried = svc.unit.fm_rel(ch["unit"])
    if not rel:
        raise KeyError(f"找不到气动模型（{ch['unit']}）：试过 "
                       + "、".join(fm_tried))
    fm = svc.pkg.aces.load(rel)
    n = W.set_air_fuel(fm, ch.get("fuel") or {})
    svc.pkg.aces.put(rel, fm)
    return {"blk": rel, "wrote": n}


@register_kind('bulk_power', groups=('power',), needs=('catalog', 'pkg'))
def bulk_power(store, ch):
    """一键批量改马力（分批）：mode=abs（改成 X）| mul（×N），scope=all|tank|air。

        分批：offset/limit（默认每批 300 台），前端循环直到 remaining==0。
        只写「本工具认识的字段」，读不到字段的载具计入 skipped（不会误伤）。
        * 坦克：`VehiclePhys/engine/horsePowers`（float）
        * 飞机：`EngineTypeN`/`EngineN` 的 `Main/Power`（螺旋桨/涡桨；喷气机的推力网格暂不支持）
        """
    svc = for_kind(store, ('catalog', 'pkg'), 'bulk_power')
    mode = str(ch.get("mode") or "mul").lower()
    if mode not in ("abs", "mul"):
        raise KeyError("mode 只能是 abs 或 mul")
    try:
        val = float(str(ch.get("value")))
    except Exception:
        raise KeyError("value 不是数字")
    if mode == "abs" and not (1 <= val <= 100000):
        raise KeyError("绝对值需在 1~100000")
    if mode == "mul" and not (0.05 <= val <= 100):
        raise KeyError("倍数需在 0.05~100")
    scope = str(ch.get("scope") or "all").lower()
    if scope not in ("all", "tank", "air"):
        raise KeyError("scope 只能是 all/tank/air")
    try:
        offset = max(0, int(ch.get("offset") or 0))
        limit = max(1, min(1000, int(ch.get("limit") or 300)))
    except Exception:
        raise KeyError("offset/limit 不是整数")
    targets = svc.catalog.bulk_power_targets(scope)
    batch = targets[offset:offset + limit]
    changed, skipped = [], 0
    for kind, rel in batch:
        try:
            t = svc.pkg.aces.load(rel)
        except Exception:
            skipped += 1
            continue
        wrote = []
        if kind == "tank":
            eng = W.first(W.first(t, "VehiclePhys"), "engine")
            if not isinstance(eng, dict):
                skipped += 1
                continue
            old = W.num_plain(W.gv(eng, "horsePowers"))
            if old is None:
                skipped += 1
                continue
            new = val if mode == "abs" else float(old) * val
            if not (1 <= new <= 100000):
                skipped += 1
                continue
            _set_float_checked(eng, "horsePowers", round(new, 1))
            wrote.append("horsePowers")
        else:
            for k in list(t.keys()):
                ks = str(getattr(k, "value", k))
                if not (ks.startswith("EngineType") or ks.startswith("Engine")):
                    continue
                node = svc.pkg.unwrap_blk(W.first(t, k))
                if not isinstance(node, dict):
                    continue
                m = svc.pkg.unwrap_blk(W.first(node, "Main"))
                if not isinstance(m, dict):
                    continue
                pw = W.num_plain(W.gv(m, "Power"))
                if pw is None:
                    continue
                new = val if mode == "abs" else float(pw) * val
                if not (1 <= new <= 50000):
                    continue
                _set_float_checked(m, "Power", round(new, 1))
                wrote.append(ks + "/Power")
        if wrote:
            svc.pkg.aces.put(rel, t)
            changed.append({"blk": rel, "kind": kind, "fields": wrote})
        else:
            skipped += 1
    done = offset + len(batch)
    return {"ok": True, "mode": mode, "value": val, "scope": scope,
            "total": len(targets), "offset": offset, "limit": limit,
            "done": done, "remaining": max(0, len(targets) - done),
            "changed": len(changed), "skipped": skipped,
            "samples": [c["blk"].rsplit("/", 1)[-1] for c in changed[:6]]}


@register_kind('transmission', groups=('power',), needs=('pkg', 'unit'))
def transmission(store, ch):
    """传动系统（两层，别混）：

        ① **物理封顶**（顶层 maxFwdSpeed/maxRevSpeed/maxAngSpeed，km/h / °/s）——
           引擎每帧封顶，实测 1384 台里 1324 台都是 75/10/30；**调高不会让车跑更快**。
        ② **真实极速来源**（VehiclePhys/mechanics）：
             v = maxRPM × (2π/60) × driveGearRadius × 3.6 ÷ (档位比 × mainGearRatio × sideGearRatio)
           所以能提速的旋钮是：driveGearRadius ↑ / mainGearRatio ↓ / sideGearRatio ↓ /
           最高前进档比 ↓ / 发动机 maxRPM ↑（「动力」页）。
        本 kind 支持：
          * scalars: maxFwdSpeed / maxRevSpeed / maxAngSpeed
          * mechanics: driveGearRadius / mainGearRatio / sideGearRatio / maxBrakeForce（float）、
            steerType（str：clutch_braking / differential …）
          * gearRatios: 档位比数组（负=倒、0=空、正=前进）
          * **targetFwdSpeed / targetRevSpeed（km/h）→ 反算最高档/倒档的档位比**写进去（推荐用法：
            「我要 105 km/h」而不是自己猜档位比）
        返回 theory（同 `_trans_theory`），让界面能立刻显示"改完理论极速 = X"。
        """
    svc = for_kind(store, ('pkg', 'unit'), 'transmission')
    rel, t = svc.unit.tree(ch["unit"])
    mech = W.first(W.first(t, "VehiclePhys"), "mechanics")
    wrote = []
    for f in ("maxFwdSpeed", "maxRevSpeed", "maxAngSpeed"):
        if ch.get(f) not in (None, ""):
            _set_float_checked(t, f, float(ch[f]))
            wrote.append(f)
    for f in ("driveGearRadius", "mainGearRatio", "sideGearRatio", "maxBrakeForce"):
        if ch.get(f) not in (None, ""):
            if not isinstance(mech, dict):
                raise KeyError("该载具没有 VehiclePhys/mechanics 块")
            v = float(ch[f])
            if f in ("driveGearRadius", "mainGearRatio", "sideGearRatio") and v <= 0:
                raise KeyError(f"{f} 必须是正数（当前 {ch[f]}）")
            _set_float_checked(mech, f, v)
            wrote.append(f)
    if ch.get("steerType") not in (None, ""):
        if not isinstance(mech, dict):
            raise KeyError("该载具没有 VehiclePhys/mechanics 块")
        _set_str_checked(mech, "steerType", str(ch["steerType"]))
        wrote.append("steerType")
    ratios = ch.get("gearRatios")
    if ratios:
        gr = W.first(mech, "gearRatios") if isinstance(mech, dict) else None
        if not isinstance(gr, dict):
            raise KeyError("该载具没有 VehiclePhys/mechanics/gearRatios 块")
        cur = gr.get(Name.of("ratio"))
        if isinstance(cur, list):
            for i, v in enumerate(ratios):
                if i < len(cur) and v not in (None, ""):
                    cur[i] = Float(float(v))
                    wrote.append(f"ratio[{i}]")
    # ── 反算：目标极速 → 档位比（用的是"改完这些字段之后"的 rpm/r/main/side）
    th0 = svc.unit.transmission_theory(t)
    for key, is_rev in (("targetFwdSpeed", False), ("targetRevSpeed", True)):
        if ch.get(key) in (None, ""):
            continue
        target = float(ch[key])
        if target <= 0:
            raise KeyError(f"{key} 必须是正数（当前 {ch[key]}）")
        rpm = th0.get("rpm")
        r = th0.get("driveGearRadius")
        main = th0.get("mainGearRatio") or 1.0
        side = th0.get("sideGearRatio") or 1.0
        if not rpm or not r:
            raise KeyError("这台车缺 maxRPM 或 driveGearRadius，无法按目标极速反算"
                               "（可先手动填 driveGearRadius / 到「动力」页改 maxRPM）")
        k = (2 * 3.141592653589793 / 60) * 3.6
        need = rpm * k * r / target          # = |档位比| × main × side
        ratio_abs = need / (main * side)
        gr = W.first(mech, "gearRatios") if isinstance(mech, dict) else None
        cur = gr.get(Name.of("ratio")) if isinstance(gr, dict) else None
        if not isinstance(cur, list):
            raise KeyError("该载具没有 gearRatios/ratio 列表，无法反算")
        if is_rev:
            idxs = [i for i, x in enumerate(cur) if W.num_plain(x) is not None
                    and float(W.num_plain(x)) < 0]
            if not idxs:
                raise KeyError("没有倒车档（gearRatios 里没有负值）")
            i = min(idxs, key=lambda j: abs(float(W.num_plain(cur[j]))))  # 最慢倒档→最高速
            cur[i] = Float(-abs(ratio_abs))
            wrote.append(f"ratio[{i}]=-{round(ratio_abs, 4)}（按目标倒车 {target:g} km/h 反算）")
        else:
            idxs = [i for i, x in enumerate(cur) if W.num_plain(x) is not None
                    and float(W.num_plain(x)) > 0]
            if not idxs:
                raise KeyError("没有前进档（gearRatios 里没有正值）")
            i = min(idxs, key=lambda j: float(W.num_plain(cur[j])))   # 传动比最小 = 最高速档
            cur[i] = Float(abs(ratio_abs))
            wrote.append(f"ratio[{i}]={round(ratio_abs, 4)}（按目标前进 {target:g} km/h 反算）")
    if not wrote:
        raise KeyError("没有可写的传动字段")
    svc.pkg.aces.put(rel, t)
    theory = svc.unit.transmission_theory(t)
    out = {"blk": rel, "wrote": wrote, "theory": theory}
    # 提示：物理封顶没动 + 理论极速已超上限 → 仍然跑不到（要让 maxFwdSpeed 一起跟上）
    try:
        cap = W.num_plain(W.gv(t, "maxFwdSpeed"))
        if theory.get("fwdKmh") and cap and theory["fwdKmh"] > cap:
            out["note"] = ("理论极速 %.1f km/h 已超过物理封顶 maxFwdSpeed=%g，游戏里会被封顶卡住："
                               "把「速度上限」一起改成 ≥ %.1f 才真能跑到"
                           % (theory["fwdKmh"], cap, theory["fwdKmh"]))
    except Exception:
        pass
    return out


@register_kind('amphibious', groups=('power',), needs=('pkg', 'unit'))
def amphibious(store, ch):
    """fix353：两栖 / 水上推进调参（参考 ZLT11B 调参手册）。

    payload: {unit, thrust?, reverseMult?, volumes?, addVolumes?, hullWaterCoeff?}
      thrust: 数字（两具同值）或 [左, 右] —— 每具 VehiclePhys/floats/waterJet[i].thrust（主要决定水中极速）
      reverseMult: 倒车推力比例
      volumes: [[x,y,z,体积] …] 整个 floats/volume 列表替换
      addVolumes: [[x,y,z,体积] …] 追加浮箱体积（手册里的加长船头/船尾浮箱）
      hullWaterCoeff: 仅 VehiclePhys 已有该字段时改（车体水阻；越大越慢）
    手册结论：水中极速主要由 waterJet.thrust 决定（±5~10% 小步调）；浮箱影响吃水/姿态/稳性，对极速影响有限。
    """
    svc = for_kind(store, ('pkg', 'unit'), 'amphibious')
    rel, t = svc.unit.tree(ch["unit"])
    vp = W.first(t, "VehiclePhys")
    fl = W.first(vp, "floats") if isinstance(vp, dict) else None
    if not isinstance(fl, dict):
        raise KeyError("该载具没有 VehiclePhys/floats（不是两栖 / 水上载具）")
    wrote = []

    def _num(x, nm):
        try:
            return float(x)
        except Exception:
            raise KeyError("%s 不是数字：%r" % (nm, x))

    jets = fl.get(Name.of("waterJet"))
    jets = [j for j in jets if isinstance(j, dict)] if isinstance(jets, list) else []
    if ch.get("thrust") not in (None, ""):
        if not jets:
            raise KeyError("该载具没有 VehiclePhys/floats/waterJet")
        th = ch["thrust"]
        if isinstance(th, (list, tuple)):
            if len(th) != len(jets):
                raise KeyError("thrust 数组长度 %d ≠ 喷水推进数 %d" % (len(th), len(jets)))
            vals = [_num(v, "thrust") for v in th]
        else:
            vals = [_num(th, "thrust")] * len(jets)
        for i, (j, v) in enumerate(zip(jets, vals)):
            if v <= 0:
                raise KeyError("thrust 必须 > 0（当前 %r）" % (v,))
            _set_float_checked(j, "thrust", v)
            wrote.append("waterJet[%d].thrust=%g" % (i, v))
    if ch.get("reverseMult") not in (None, ""):
        v = _num(ch["reverseMult"], "reverseMult")
        if v < 0:
            raise KeyError("reverseMult 不能为负")
        for i, j in enumerate(jets):
            _set_float_checked(j, "reverseMult", v)
            wrote.append("waterJet[%d].reverseMult=%g" % (i, v))

    def _vol4(arr, nm):
        try:
            vals = [float(x) for x in list(arr)[:4]]
        except Exception:
            raise KeyError("%s 体积不是 4 个数：[x,y,z,体积]" % nm)
        if len(vals) != 4:
            raise KeyError("%s 体积不是 4 个数：[x,y,z,体积]" % nm)
        if vals[3] <= 0:
            raise KeyError("%s 体积必须 > 0" % nm)
        return W.Float4.of(tuple(vals))

    if ch.get("volumes"):
        cur = fl.get(Name.of("volume"))
        vols = ch["volumes"]
        if not isinstance(vols, (list, tuple)) or not vols:
            raise KeyError("volumes 必须是非空数组")
        arr = [_vol4(v, "volumes[%d]" % i) for i, v in enumerate(vols)]
        if isinstance(cur, list) and len(cur) == len(arr):
            for i, v in enumerate(arr):
                cur[i] = v
        else:
            fl[Name.of("volume")] = arr
        wrote.append("floats/volume ×%d" % len(arr))
    if ch.get("addVolumes"):
        cur = fl.get(Name.of("volume"))
        if not isinstance(cur, list):
            raise KeyError("该载具没有 floats/volume 列表")
        add = ch["addVolumes"]
        arr = [_vol4(v, "addVolumes[%d]" % i) for i, v in enumerate(add)]
        cur.extend(arr)
        wrote.append("floats/volume +%d → %d 个" % (len(arr), len(cur)))
    if ch.get("hullWaterCoeff") not in (None, ""):
        if not isinstance(vp, dict) or W.first(vp, "hullWaterCoeff") is None:
            raise KeyError("该载具没有 VehiclePhys/hullWaterCoeff 字段，无法修改")
        _set_float_checked(vp, "hullWaterCoeff", _num(ch["hullWaterCoeff"], "hullWaterCoeff"))
        wrote.append("hullWaterCoeff=%g" % float(ch["hullWaterCoeff"]))
    if not wrote:
        raise KeyError("没有要改的项（thrust / reverseMult / volumes / addVolumes / hullWaterCoeff）")
    svc.pkg.aces.put(rel, t)
    return {"unit": ch["unit"], "wrote": wrote,
            "thrust": [W.num_plain(W.gv(j, "thrust")) for j in jets],
            "volumeCount": len(fl.get(Name.of("volume")) or [])}

