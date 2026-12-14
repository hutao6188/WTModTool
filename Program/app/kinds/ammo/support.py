# -*- coding: utf-8 -*-
"""app/kinds/ammo/support.py —— A1 机械拆分（kind 函数体逐字符未改）。"""

from ...registry import register_kind
from ...services import for_kind
from ...core import (_set_float_checked, _set_str_checked)  # task-16：字段写入过 schema 校验
from ...core import (
    LO_DENSITY_STANDARD, LO_D_MAX_MM, LO_D_MIN_MM, LO_LD_MAX, LO_LD_MIN, LO_MATERIAL_DENSITY,
    LO_SPEED_MAX, LO_SPEED_MIN, LO_WL_MAX, LO_WL_MIN, Name, W, _cache_drop,
    _normalize_ammo_mod_entry, note, re,
)


@register_kind('countermeasure', groups=('cm',), needs=('ammo', 'effects', 'pkg'))
def countermeasure(store, ch):
    """干扰物发射器：改 countermeasure_*.blk 标量。
        顶层：bullets = 热焰弹+箔条总数（Int）；bulletsCluster 每簇数量（Int）；
        shotFreq/dragCx/mass/reloadTime 是 Float。
        bullet[0]/rocket 子块：caliber 口径（Float，m）、length 长度（Float，m）。
        改的是整份发射器文件，同型号共享。"""
    svc = for_kind(store, ('ammo', 'effects', 'pkg'), 'countermeasure')
    rel, gun = svc.ammo.gun(ch["blk"])
    if not W.is_countermeasure_blk(ch["blk"]):
        raise KeyError(f"{ch['blk']} 不是 countermeasure_*.blk 干扰物发射器")
    twins = svc.effects.twin_weapon_rels(rel)
    wrote = W.set_countermeasure(gun, ch.get("fields") or {})
    svc.pkg.aces.put(rel, gun)
    tw = svc.effects.mirror_weapon_edit(
        twins, lambda t, f: (W.set_countermeasure(t, f) and True) or None,
        ch.get("fields") or {}, "countermeasure")
    out = {"blk": rel, "wrote": wrote, "global": True}
    if tw:
        out["twins"] = tw
    return out


@register_kind('cm_kit', groups=('cm',), needs=('pkg',))
def cm_kit(store, ch):
    """改 ECM/IRCM kit 内部参数（gamedata/counterMeasures/<kit>.blk，全局共享文件）。
        fields = {field_id: value}，只改叶子（set_float/set_bool），不整段覆盖。"""
    svc = for_kind(store, ('pkg',), 'cm_kit')
    kit = str(ch.get("kit") or "").strip()
    fields = ch.get("fields") or {}
    if not kit:
        raise KeyError("需要指定 kit")
    if not fields:
        raise KeyError("没有可写的 kit 参数")
    kit_rel = svc.pkg.aces.resolve(W.AIR_CM_DIR + kit + ".blk")
    if not kit_rel:
        raise KeyError(f"kit 文件不存在：{kit}")
    kt = svc.pkg.aces.load(kit_rel)
    wrote = W.set_cm_kit_fields(kt, fields)
    svc.pkg.aces.put(kit_rel, kt)
    return {"blk": kit_rel, "kit": kit, "wrote": wrote, "global": True}


@register_kind('rocket', groups=('ammo',), needs=('ammo', 'effects', 'pkg'))
def rocket(store, ch):
    """导弹/火箭专属参数：loadFactorMax(可承受过载) / timeFire(动力段时长) /
        dragCx / CxK(阻力系数) / force(推力) / mass / massEnd / endSpeed / machMax 等。
        只改 rocket 块的可编辑标量叶子（白名单 ROCKET_EDIT_FIELDS）。
        **同一份弹的 <name>_default.blk 副本（与母体字节相同）一起改**：
        游戏按挂载各挑一个用，只改一个正好是「改了不生效」的经典原因。"""
    svc = for_kind(store, ('ammo', 'effects', 'pkg'), 'rocket')
    rel, gun = svc.ammo.gun(ch["blk"])
    twins = svc.effects.twin_weapon_rels(rel)
    rnode = W.rocket_of(gun)
    if rnode is None:
        raise KeyError(f"{ch['blk']} 没有 rocket 块（不是导弹/火箭）")
    wrote = W.set_rocket(rnode, ch.get("fields"))
    svc.pkg.aces.put(rel, gun)
    tw = svc.effects.mirror_weapon_edit(
        twins,
        lambda t, f: W.set_rocket(W.rocket_of(t), f) if W.rocket_of(t) is not None else None,
        ch.get("fields"), "rocket")
    out = {"blk": rel, "wrote": wrote}
    if tw:
        out["twins"] = tw
    return out


@register_kind('bomb', groups=('ammo',), needs=('ammo', 'effects', 'pkg'))
def bomb(store, ch):
    """炸弹装药/弹型：explosiveType / explosiveMass / mass / caliber / dragCx /
        bulletType 等（bomb 块，不是炮的 bullet 列表）。改的是整份炸弹文件，同型号共享。
        同样带上字节相同的 _default 副本（见 _twin_weapon_rels）。"""
    svc = for_kind(store, ('ammo', 'effects', 'pkg'), 'bomb')
    rel, gun = svc.ammo.gun(ch["blk"])
    twins = svc.effects.twin_weapon_rels(rel)
    bnode = W.bomb_of(gun)
    if bnode is None:
        raise KeyError(f"{ch['blk']} 没有 bomb 块（不是炸弹）")
    wrote = W.set_bomb(bnode, ch.get("fields"))
    svc.pkg.aces.put(rel, gun)
    tw = svc.effects.mirror_weapon_edit(
        twins,
        lambda t, f: W.set_bomb(W.bomb_of(t), f) if W.bomb_of(t) is not None else None,
        ch.get("fields"), "bomb")
    out = {"blk": rel, "wrote": wrote}
    if tw:
        out["twins"] = tw
    return out


@register_kind('seeker', groups=('ammo',), needs=('ammo', 'effects', 'pkg'))
def seeker(store, ch):
    """导引头参数：guidance 块里的 radarSeeker/opticalSeeker/laserSeeker 标量 +
        guidance 顶层 breakLockMaxTime/warmUpTime/workTime/lockTimeOut。"""
    svc = for_kind(store, ('ammo', 'effects', 'pkg'), 'seeker')
    rel, gun = svc.ammo.gun(ch["blk"])
    twins = svc.effects.twin_weapon_rels(rel)
    rnode = W.rocket_of(gun) or W.bomb_of(gun)
    if rnode is None:
        raise KeyError(f"{ch['blk']} 没有 rocket/bomb 块，无法改导引头")
    wrote = W.set_seeker(rnode, ch.get("fields"))
    svc.pkg.aces.put(rel, gun)
    tw = svc.effects.mirror_weapon_edit(
        twins,
        lambda t, f: W.set_seeker(W.rocket_of(t) or W.bomb_of(t), f)
        if (W.rocket_of(t) or W.bomb_of(t)) is not None else None,
        ch.get("fields"), "seeker")
    out = {"blk": rel, "wrote": wrote}
    if tw:
        out["twins"] = tw
    _sk = svc.effects.last_twins_skipped
    if _sk:
        out["twinsSkipped"] = _sk
    return out


@register_kind('seeker_detail', groups=(), needs=('ammo', 'effects', 'pkg'))
def seeker_detail(store, ch):
    """导引头细化：按 seeker 类型（雷达/红外/电视/激光/惯导）编辑 guidance 块里的
        具体字段（点分路径，只改叶子，不换 seeker 块）。带 <name>_default 副本镜像。"""
    svc = for_kind(store, ('ammo', 'effects', 'pkg'), 'seeker_detail')
    rel, gun = svc.ammo.gun(ch["blk"])
    twins = svc.effects.twin_weapon_rels(rel)
    rnode = W.rocket_of(gun)
    if rnode is None:
        raise KeyError(f"{ch['blk']} 没有 rocket 块（不是导弹/火箭）")
    wrote = W.set_seeker_detail(rnode, ch.get("fields"))
    svc.pkg.aces.put(rel, gun)
    tw = svc.effects.mirror_weapon_edit(
        twins,
        lambda t, f: (W.set_seeker_detail(W.rocket_of(t), f)
                      if W.rocket_of(t) is not None else None),
        ch.get("fields"), "seeker_detail")
    out = {"blk": rel, "wrote": wrote}
    if tw:
        out["twins"] = tw
    _sk = svc.effects.last_twins_skipped
    if _sk:
        out["twinsSkipped"] = _sk
    return out


@register_kind('dart_pen', groups=(), needs=('ammo', 'effects', 'pkg'))
def dart_pen(store, ch):
    """钢针（APFSDS）穿深写回：只写 Lanz-Odermatt 分支的弹，绝不补写 demarre*。

        payload: {unit, blk, belt?, index?, weight?, workingLength?, damageCaliber?,
                  density?, material?, speed?, allowInactive?}
        真实写点（注意 damageCaliber 在 bullet 顶层，**不在** damage/ 下）：
          - bullet/damage/kinetic/lanzOdermattWorkingLength  （L，mm，主旋钮）
          - bullet/damage/kinetic/lanzOdermattDensity        （ρp，kg/m³，只取标准密度）
          - bullet/damage/kinetic/lanzOdermattMaterial       （tungsten / depletedUranium / steel）
          - bullet/speed                                     （初速，m/s）
          - bullet/damageCaliber + bullet/ballisticCaliber   （杆径 D，m；钢针上两者恒等，必须同步）
        LO 公式里 **没有质量项**：mass / caliber（火炮口径）不参与，刻意不动；
        但 **damageCaliber（杆径）参与** —— 它就是 L/D 里的 D，改它会改变 FirstChunk。
        所有字段先解析、硬校验（范围 + L/D 组合）通过后才写；越界直接报错，绝不半写。
        只允许改「游戏里真的会出现」的弹链（默认弹链或 wpcost 已登记），否则改了不生效。
        """
    svc = for_kind(store, ('ammo', 'effects', 'pkg'), 'dart_pen')
    rel, gun = svc.ammo.gun(ch["blk"])
    # ── 0) 定位目标 bullet + 弹链 id
    if ch.get("belt"):
        belt_id = str(ch["belt"])
        belt = svc.ammo.belt(gun, belt_id)
        idx = int(ch.get("index") or 0)
        n_bul = len(belt["bullets"])
        if idx < 0 or idx >= n_bul:
            raise KeyError(
                "弹序号越界：%s 弹链「%s」请求第 %d 发，但该弹链只有 %d 发弹"
                    "（界面数据可能已过期：刷新页面后重试）"
                % (rel.split("/")[-1], belt_id, idx, n_bul))
        bn = belt["bullets"][idx]
    else:
        weight = str(ch.get("weight") or "bullet").strip()
        segs = [s.strip() for s in weight.split("/") if s.strip()]
        belt_id = "<default>" if len(segs) <= 1 else segs[0]
        node = gun
        for seg in segs:
            node = W.first(node, seg)
            if not isinstance(node, dict):
                raise KeyError(f"找不到 bullet 节点：{weight}")
        bn = node
    if not isinstance(bn, dict):
        raise KeyError("目标不是 bullet 节点")
    dmg = W.first(bn, "damage")
    kin = W.first(dmg, "kinetic") if isinstance(dmg, dict) else None
    if not isinstance(kin, dict) or W.first(kin, "lanzOdermattWorkingLength") is None:
        raise KeyError("这一发没有 lanzOdermatt* 字段（不是钢针 / 引擎走德马尔分支），拒绝写入")
    # ── 1) 「游戏里会不会用这发弹」——改死弹链是玩家反馈「不生效」的根因
    active = svc.ammo.dart_active(ch.get("unit"), belt_id)
    if active is False and not ch.get("allowInactive"):
        raise ValueError(svc.ammo.dart_inactive_msg(ch.get("unit"), gun, belt_id, bn))
    # ── 2) 解析 + 硬校验（全部通过才写，任何一项越界就整体拒绝）
    def _num(key, cn):
        raw = ch.get(key)
        if raw in (None, ""):
            return None
        try:
            return float(raw)
        except (TypeError, ValueError):
            raise ValueError(f"{cn} 不是有效数值：{raw!r}")
    cur_L = W.num_plain(W.gv(kin, "lanzOdermattWorkingLength"))
    cur_rho = W.num_plain(W.gv(kin, "lanzOdermattDensity"))
    cur_mat = W.gvt(kin, "lanzOdermattMaterial") or ""
    cur_v = W.num_plain(W.gv(bn, "speed"))
    cur_dc = W.num_plain(W.gv(bn, "damageCaliber"))
    cur_Dmm = float(cur_dc) * 1000.0 if isinstance(cur_dc, (int, float)) else None
    mat = str(ch.get("material") or "").strip()
    if mat and mat not in LO_MATERIAL_DENSITY:
        raise ValueError("材质只能是 " + " / ".join(LO_MATERIAL_DENSITY) + f"（收到 {mat}）")
    L = _num("workingLength", "工作长度")
    if L is not None and not (LO_WL_MIN <= L <= LO_WL_MAX):
        raise ValueError(f"工作杆长 {L:g} mm 超出安全范围 {LO_WL_MIN:g}~{LO_WL_MAX:g}"
                         f"（库内实测 100~685；改太大游戏内会异常）")
    Dmm = _num("damageCaliber", "杆径")
    if Dmm is not None and not (LO_D_MIN_MM <= Dmm <= LO_D_MAX_MM):
        raise ValueError(f"杆径 {Dmm:g} mm 超出安全范围 {LO_D_MIN_MM:g}~{LO_D_MAX_MM:g}"
                         f"（库内实测 9~44）")
    bore = W.num_plain(W.gv(bn, "caliber"))
    if (Dmm is not None and isinstance(bore, (int, float)) and bore > 0
            and Dmm > float(bore) * 1000.0):
        raise ValueError(f"杆径 {Dmm:g} mm 不能大于火炮口径 {float(bore) * 1000:g} mm")
    v = _num("speed", "初速")
    if v is not None and not (LO_SPEED_MIN <= v <= LO_SPEED_MAX):
        raise ValueError(f"初速 {v:g} m/s 超出安全范围 {LO_SPEED_MIN:g}~{LO_SPEED_MAX:g}"
                         f"（库内实测 1385~1980；太快会让弹道/物理算异常甚至闪退）")
    # 密度：没改就原样允许（兼容库外 17550 这类现成值）；改了只能是三档标准值且与材质一致
    rho = _num("density", "密度")
    rho_changed = (rho is not None and not (
        isinstance(cur_rho, (int, float)) and abs(rho - float(cur_rho)) < 1e-6))
    if rho_changed and not any(abs(rho - x) < 1e-6 for x in LO_DENSITY_STANDARD):
        raise ValueError("密度只能填标准值 7760（钢）/ 17500（钨）/ 18600（贫铀）"
                             "—— 非标准密度在游戏里没有意义")
    if rho_changed and mat and abs(rho - LO_MATERIAL_DENSITY[mat]) > 1e-6:
        raise ValueError("密度与材质不匹配：钢 7760 / 钨 17500 / 贫铀 18600")
    # 材质切换 → 密度自动跟随标准值（前端已联动；后端再兜一次，保证不自洽数据进不了包）
    if mat and mat != cur_mat and not rho_changed:
        rho = LO_MATERIAL_DENSITY[mat]
        rho_changed = True
    # L/D 组合硬校验（用「这次之后」的最终 L / D）
    final_L = L if L is not None else cur_L
    final_D = Dmm if Dmm is not None else cur_Dmm
    if (isinstance(final_L, (int, float)) and isinstance(final_D, (int, float))
            and float(final_L) > 0 and float(final_D) > 0):
        ld = float(final_L) / float(final_D)
        if not (LO_LD_MIN <= ld <= LO_LD_MAX):
            raise ValueError(f"长径比 L/D = {ld:.1f} 超出安全范围 {LO_LD_MIN:g}~{LO_LD_MAX:g}"
                             f"（L={final_L:g}mm / D={final_D:g}mm；库内实测约 9~30）")
    if mat is None and rho is None and L is None and Dmm is None and v is None:
        raise KeyError("没有任何可写字段（workingLength / damageCaliber / density / material / speed 全为空）")
    # ── 3) 只写「真的变了」的字段（避免无谓地重写整段数据）
    wrote = []
    if mat and mat != cur_mat:
        _set_str_checked(kin, "lanzOdermattMaterial", mat)
        wrote.append(f"material={mat}")
        has_bhn = W.first(kin, "lanzOdermattBrinellHardnessNumber") is not None
        # 钢杆才写布氏硬度（全库 9 条 steel 全部 BHN=500；钨/铀杆不该有该字段）
        if mat == "steel" and not has_bhn:
            _set_float_checked(kin, "lanzOdermattBrinellHardnessNumber", 500.0)
            wrote.append("brinell=500")
        elif mat != "steel" and has_bhn:
            # 从钢切回钨/铀：把钢杆专用的 BHN 删掉，避免留下「钨杆带 BHN」的不自洽数据
            kin.pop(Name.of("lanzOdermattBrinellHardnessNumber"), None)
            wrote.append("brinell=removed")
    if rho is not None and rho_changed:
        _set_float_checked(kin, "lanzOdermattDensity", rho)
        wrote.append(f"density={rho:g}")
    if L is not None and (not isinstance(cur_L, (int, float)) or abs(L - float(cur_L)) > 1e-6):
        _set_float_checked(kin, "lanzOdermattWorkingLength", L)
        wrote.append(f"workingLength={L:g}")
    if Dmm is not None and (cur_Dmm is None or abs(Dmm - cur_Dmm) > 1e-6):
        Dm = Dmm / 1000.0
        _set_float_checked(bn, "damageCaliber", Dm)
        _set_float_checked(bn, "ballisticCaliber", Dm)      # 钢针上两者恒等，不同步会让弹道口径对不上
        wrote.append(f"damageCaliber={Dmm:g}mm")
    if v is not None and (not isinstance(cur_v, (int, float)) or abs(v - float(cur_v)) > 1e-6):
        _set_float_checked(bn, "speed", v)
        wrote.append(f"speed={v:g}")
    # ---- 孪生镜像：字节等价的武器文件（同名 _default / 异名同内容）一起写，
    #      否则游戏挑到另一份文件时「改了不生效」（同 rocket/bomb 的处理）。
    def _mirror(t, _p):
        if ch.get("belt"):
            tbl = svc.ammo.belt_bullets_of(t, belt_id)
            if tbl is None or idx >= len(tbl):
                return None
            tbn = tbl[idx]
        else:
            tnode = t
            for seg in segs:
                tnode = W.first(tnode, seg)
                if not isinstance(tnode, dict):
                    return None
            tbn = tnode
        tdmg = W.first(tbn, "damage")
        tkin = W.first(tdmg, "kinetic") if isinstance(tdmg, dict) else None
        if not isinstance(tkin, dict) or W.first(tkin, "lanzOdermattWorkingLength") is None:
            return None
        hit = 0
        try:
            for w in wrote:
                if w.startswith("material="):
                    _set_str_checked(tkin, "lanzOdermattMaterial", mat)
                    hit += 1
                elif w.startswith("brinell=500"):
                    _set_float_checked(tkin, "lanzOdermattBrinellHardnessNumber", 500.0)
                    hit += 1
                elif w.startswith("brinell=removed"):
                    tkin.pop(Name.of("lanzOdermattBrinellHardnessNumber"), None)
                    hit += 1
                elif w.startswith("density="):
                    _set_float_checked(tkin, "lanzOdermattDensity", rho)
                    hit += 1
                elif w.startswith("workingLength="):
                    _set_float_checked(tkin, "lanzOdermattWorkingLength", L)
                    hit += 1
                elif w.startswith("damageCaliber="):
                    _set_float_checked(tbn, "damageCaliber", Dmm / 1000.0)
                    _set_float_checked(tbn, "ballisticCaliber", Dmm / 1000.0)
                    hit += 1
                elif w.startswith("speed="):
                    _set_float_checked(tbn, "speed", v)
                    hit += 1
        except Exception:
            return None
        return hit or None

    _tw = svc.effects.mirror_weapon_edit(svc.effects.twin_weapon_rels(rel), _mirror, None, "dart_pen")
    if not wrote:
        # 幂等：数值与当前完全一致 → 不算失败，前端提示「没有变化」即可
        return {"blk": rel, "belt": belt_id, "wrote": [], "nochange": True,
                "active": active, "dart": svc.ammo.dart_info(bn)}
    svc.pkg.aces.put(rel, gun)
    _out = {"blk": rel, "belt": belt_id, "wrote": wrote, "active": active,
            "dart": svc.ammo.dart_info(bn)}
    if _tw:
        _out["twins"] = _tw
    return _out


@register_kind('explosive_type', groups=(), needs=('pkg',))
def explosive_type(store, ch):
    """装药类型能量密度（相对 TNT）：gamedata/damage_model/explosive.blk →
        explosiveTypes/<name>/strengthEquivalent + brisanceEquivalent（+水下 strengthEquivalentUnderwater）。
        全局表，改一处影响所有用该装药类型的弹药。"""
    svc = for_kind(store, ('pkg',), 'explosive_type')
    rel = svc.pkg.aces.resolve(W.EXPLOSIVE_BLK)
    if not rel:
        raise KeyError(f"找不到 {W.EXPLOSIVE_BLK}")
    tree = svc.pkg.aces.load(rel)
    wrote = W.set_explosive_type(tree, ch["name"], ch.get("fields") or {})
    svc.pkg.aces.put(rel, tree)
    return {"blk": rel, "name": ch["name"], "wrote": wrote, "global": True}


@register_kind('guidance_convert', groups=(), needs=('ammo', 'catalog', 'effects', 'pkg'))
def guidance_convert(store, ch):
    """改制导方式（fix269：**整块**换母体 guidance + 按弹种/目标域选母体 + 回读校验）。

    玩家实测：旧版只换「块」、保留旧顶层标量并缺母体顶层字段（TOW→optical 缺
    warmUpTime/workTime/uncageBeforeLaunch，AGM-65D→laser 缺 permanentlyActivated/
    inertialNavigation* 等），导致游戏里锁不了/打不出；optical 母体 AIM-9L 是 AAM 红外，
    对地弹转 optical 也锁不了地面。现在：
      * 目标 key：ir（按弹种自动选对空/对地母体）/ tv / laser / radar_active /
        radar_semi / saclos / sns；兼容旧 optical→ir、radar→radar_active；
      * 整块 deepcopy 母体 guidance（顶层+所有块），只迁移新旧都有的通用标量；
      * 跨域（如对地弹→对空母体）给 warning；转换后回读校验 guidanceType/seeker 块/顶层字段；
      * 孪生组镜像（含内容不同的 _default）；被跳过的副本列入 twinsSkipped。
    """
    svc = for_kind(store, ('ammo', 'catalog', 'effects', 'pkg'), 'guidance_convert')
    rel, gun = svc.ammo.gun(ch["blk"])
    twins = svc.effects.twin_weapon_rels(rel)
    rnode = W.rocket_of(gun)
    if rnode is None:
        raise KeyError(f"{ch['blk']} 没有 rocket 块（不是导弹/火箭）")
    raw = str(ch.get("to") or ch.get("guidanceType") or "").strip().lower()
    alias = {"optical": "ir", "radar": "radar_active"}
    key = alias.get(raw, raw)
    if key not in ("ir", "tv", "laser", "radar_active", "radar_semi", "saclos", "sns"):
        raise KeyError("未知的改制导目标 %r（支持 红外/电视/激光/雷达主动/雷达半主动/线控/GPS-INS）" % raw)
    # ---- 弹种/目标域：对空(aam) vs 对地(agm/atgm/ground) ----
    cat = W.weapon_category(gun, rel)
    btype = (W.gvt(rnode, "bulletType") or "").lower()
    gd0 = W.first(rnode, "guidance")
    dom = ""
    if isinstance(gd0, dict):
        for k in ("groundVehiclesAsTarget", "surfaceAsTarget", "boundaryTrack"):
            try:
                v = W.gv(gd0, k)
            except Exception:
                v = None
            if v in (True, 1):
                dom = "ground"
                break
        if not dom:
            try:
                v = W.gv(gd0, "aircraftAsTarget")
            except Exception:
                v = None
            if v in (True, 1):
                dom = "air"
    if not dom:
        if cat == "missile_aam" or btype == "aam":
            dom = "air"
        elif "atgm" in btype or "agm" in btype or cat in ("missile_agm", "missile_atgm"):
            dom = "ground"
        else:
            dom = "ground" if any(k in rel.lower() for k in ("agm", "atgm", "tow", "hellfire", "maverick")) else "air"
    svc.catalog.ensure_guidance_donors()
    donors = svc.catalog.guidance_donors or {}
    dkey = key
    if key == "ir":
        dkey = "ir_aam" if dom == "air" else "ir_ground"
    d = donors.get(dkey) or {}
    if d.get("error") or not isinstance(d.get("guidance"), dict):
        raise KeyError("制导母体 %s 不可用：%s（只支持 红外/电视/激光/雷达主动/雷达半主动/线控/GPS-INS）"
                       % (dkey, d.get("error") or "未知"))
    donor_gd = d["guidance"]
    target_gt = d.get("gt") or {"laser": "laser", "saclos": "saclos", "sns": "sns",
                                "optical": "optical", "radar": "radar"}.get(key, "optical")
    warnings = []
    ddom = str(d.get("domain") or "")
    if ddom and dom and ddom != dom:
        warnings.append("跨域转换：母体「%s」是%s弹，本弹是%s弹；结构/标志位来自母体，若锁不了请改用同域目标或手动调 seeker 字段"
                        % (d.get("label") or dkey,
                           "对空" if ddom == "air" else "对地",
                           "对空" if dom == "air" else "对地"))
    wrote = W.guidance_convert(rnode, target_gt, donor_gd)
    svc.pkg.aces.put(rel, gun)
    tw = svc.effects.mirror_weapon_edit(
        twins,
        lambda t, _p: (W.guidance_convert(W.rocket_of(t), target_gt, donor_gd)
                       if W.rocket_of(t) is not None else None),
        None, "guidance_convert")
    skipped = svc.effects.last_twins_skipped
    # ---- 回读校验：guidanceType 与 seeker 块/母体顶层字段一致 ----
    issues = []
    gd_new = W.first(rnode, "guidance")
    if (W.gvt(rnode, "guidanceType") or "") != target_gt:
        issues.append("guidanceType 没写成 %s" % target_gt)
    expect = {"optical": "opticalSeeker", "laser": "laserSeeker", "radar": "radarSeeker"}.get(target_gt)
    if expect and not isinstance(W.first(gd_new, expect), dict):
        issues.append("缺 %s 块" % expect)
    if target_gt == "saclos" and not isinstance(W.first(gd_new, "lineOfSightAutopilot"), dict):
        issues.append("缺 lineOfSightAutopilot 块")
    missing = []
    if isinstance(donor_gd, dict) and isinstance(gd_new, dict):
        for k in donor_gd.keys():
            v = W.first(donor_gd, k)
            if not isinstance(v, dict) and W.first(gd_new, k) is None:
                missing.append(str(k))
    if missing:
        issues.append("缺母体顶层字段 " + ",".join(missing[:8]))
    if issues:
        warnings.append("转换后校验异常：" + "；".join(issues))
    out = {"blk": rel, "wrote": wrote, "guidanceType": target_gt,
           "guidanceLabel": W.guidance_label(rnode),
           "donor": d.get("rel") or "", "donorKey": dkey,
           "domain": dom, "issues": issues}
    if tw:
        out["twins"] = tw
    if skipped:
        out["twinsSkipped"] = skipped
    if warnings:
        out["warning"] = "；".join(warnings)
    return out
