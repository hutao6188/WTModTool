# -*- coding: utf-8 -*-
"""kind 域：smoke（3 个）—— 从 server.py 的 Store._kind_* 机械搬出。

由 tools/split_backend.py 生成（阶段 B），勿手改。重新生成：
    python tools/split_backend.py --phase B --domain smoke
"""
from ..registry import register_kind
from ..services import for_kind
from .. import schema as _schema  # task-20：BLOCK 整块增删统一入口
from ..core import (_set_float_checked, _set_int_checked, _set_str_checked)  # task-16：字段写入过 schema 校验
from ..core import (
    Name, W,
)


@register_kind('smoke_grenade', groups=('cm',), needs=('catalog', 'pkg', 'unit'))
def smoke_grenade(store, ch):
    """抛射烟雾弹：数量/齐射（车载 Weapon），范围/时长/激活延迟（发射器 blk，clone 成 _user）。

        找 Weapon 的顺序与 _smoke_info 一致：改装件 effects 优先，其次车载 commonWeapons
        （P1-2：M1A2 SEP 家族等 21 台车的发射器直接挂在 commonWeapons，没有改装件块）。
        """
    svc = for_kind(store, ('catalog', 'pkg', 'unit'), 'smoke_grenade')
    rel, t = svc.unit.tree(ch["unit"])
    mods = W.first(t, "modifications")
    sm = W.first(mods, "tank_smoke_screen_system_mod") if isinstance(mods, dict) else None
    weapon = None
    if isinstance(sm, dict):
        eff = W.first(sm, "effects")
        cw = W.first(eff, "commonWeapons") if isinstance(eff, dict) else None
        for wn in W.all_of(cw, "Weapon") if isinstance(cw, dict) else []:
            if isinstance(wn, dict) and (W.gvt(wn, "triggerGroup") or "").lower() == "smoke":
                weapon = wn
                break
    if weapon is None:
        cw_all = W.first(t, "commonWeapons")
        for wn in (W.all_of(cw_all, "Weapon") if isinstance(cw_all, dict) else []):
            if not isinstance(wn, dict):
                continue
            launcher_blk = (W.gvt(wn, "blk") or "").lower()
            if (W.gvt(wn, "triggerGroup") or "").lower() == "smoke" or \
                    ("smoke" in launcher_blk
                     and ("launcher" in launcher_blk or "mortar" in launcher_blk)):
                weapon = wn
                break
    if weapon is None:
        raise KeyError("该车没有抛射烟雾弹"
                           "（tank_smoke_screen_system_mod 与 commonWeapons 里都没有烟雾发射器）")
    wrote = []
    for f in ("count", "salvo", "salvoDelay"):
        key = "bullets" if f == "count" else f
        if ch.get(f) not in (None, ""):
            _set_int_checked(weapon, key, int(float(ch[f])))
            wrote.append(f)
    if any(ch.get(f) not in (None, "") for f in ("smokeShellRad", "smokeTime", "smokeActivateTime")):
        cur_blk = W.gvt(weapon, "blk") or ""
        new_rel = svc.catalog.clone_weapon_blk(cur_blk)
        _set_str_checked(weapon, "blk", new_rel)
        lt = svc.pkg.aces.load(new_rel)
        rk = W.first(lt, "rocket")
        if not isinstance(rk, dict):
            raise KeyError("发射器没有 rocket 块")
        for f, key in (("smokeShellRad", "smokeShellRad"), ("smokeTime", "smokeTime"),
                       ("smokeActivateTime", "smokeActivateTime")):
            if ch.get(f) not in (None, ""):
                _set_float_checked(rk, key, float(ch[f]))
                wrote.append(f)
        svc.pkg.aces.put(new_rel, lt)
    svc.pkg.aces.put(rel, t)
    return {"wrote": wrote, "blk": rel}


@register_kind('smoke_cannon', groups=('cm',), needs=('catalog', 'pkg', 'unit'))
def smoke_cannon(store, ch):
    """炮射烟雾弹：主炮 blk clone 成 _user 后改 [改装名].bullet 的范围/时长/数量。"""
    svc = for_kind(store, ('catalog', 'pkg', 'unit'), 'smoke_cannon')
    rel, t = svc.unit.tree(ch["unit"])
    wpn = W.first(W.first(t, "commonWeapons"), "Weapon")
    if not isinstance(wpn, dict):
        raise KeyError("没有主炮")
    cur_blk = W.gvt(wpn, "blk") or ""
    # 关键：改装件 effects 的 commonWeapons/Weapon[gunner0] 会覆写主炮 blk（实测 T-72/豹2
    # 的 tank_smoke_screen_system_mod 里就带原炮 blk）。只改顶层的话，该改装件启用时
    # 游戏读 effects 里的原炮文件，克隆出来的 _user 炮（含改后的 smoke bullet）永远不生效。
    eff_wpns = []
    mods = W.first(t, "modifications")
    if isinstance(mods, dict):
        for mk in mods.keys():
            eff = W.first(W.first(mods, str(mk)), "effects")
            cwe = W.first(eff, "commonWeapons") if isinstance(eff, dict) else None
            if not isinstance(cwe, dict):
                continue
            for we in W.all_of(cwe, "Weapon"):
                if not isinstance(we, dict):
                    continue
                if W.gvt(we, "blk") == cur_blk and \
                        str(W.gvt(we, "trigger") or "") == str(W.gvt(wpn, "trigger") or ""):
                    eff_wpns.append(we)
    new_rel = svc.catalog.clone_weapon_blk(cur_blk)
    _set_str_checked(wpn, "blk", new_rel)
    for we in eff_wpns:
        _set_str_checked(we, "blk", new_rel)
    ct = svc.pkg.aces.load(new_rel)
    mod_name = ch.get("modName") or ""
    section = W.first(ct, mod_name)
    if not isinstance(section, dict):
        raise KeyError(f"主炮里没有 {mod_name} 弹种 section")
    b = W.first(section, "bullet")
    if not isinstance(b, dict):
        raise KeyError(f"{mod_name} 没有 bullet 块")
    wrote = []
    for f, key in (("smokeShellRad", "smokeShellRad"), ("smokeTime", "smokeTime"),
                   ("smokeActivateTime", "smokeActivateTime"), ("bulletCount", "bulletCount")):
        if ch.get(f) not in (None, ""):
            (W.set_int if key == "bulletCount" else W.set_float)(b, key, float(ch[f]))
            wrote.append(f)
    svc.pkg.aces.put(new_rel, ct)
    svc.pkg.aces.put(rel, t)
    return {"wrote": wrote, "blk": rel, "cannonBlk": new_rel,
            "effectsSynced": len(eff_wpns)}


@register_kind('smoke_engine', groups=('cm',), needs=('pkg', 'unit'))
def smoke_engine(store, ch):
    """引擎烟(ESS)：开关（增删 tank_engine_smoke_screen_system 空 mod）+ 顶层 smokeScreen* 参数。"""
    svc = for_kind(store, ('pkg', 'unit'), 'smoke_engine')
    rel, t = svc.unit.tree(ch["unit"])
    mods = W.first(t, "modifications")
    if not isinstance(mods, dict):
        mods = W.DictSection()
        t[Name.of("modifications")] = [mods]
    has = W.first(mods, "tank_engine_smoke_screen_system") is not None
    if ch.get("enable") is True and not has:
        # task-20：ESS 整块增删走 schema.apply_block（mods 已由上文保证存在；
        # 键必须用 Name.of，块值仍是 [deepcopy(DictSection())]，与原实现逐字节一致）
        _schema.apply_block(t, "engine_smoke_block", True, key_factory=Name.of,
                            create=lambda: [W.copy.deepcopy(W.DictSection())])
        has = True
        # 首次启用：若顶层 smokeScreen* 缺失，补一套可用的默认值（对齐 t-72a 的 ESS）
        if W.gv(t, "smokeScreenRad") is None:
            _set_float_checked(t, "smokeScreenRad", 12.0)
            _set_float_checked(t, "smokeScreenEffectTime", 7.0)
            _set_float_checked(t, "smokeScreenActivateTime", 5.0)
            _set_str_checked(t, "smokeScreenDmPart", "engine_dm")
            _set_str_checked(t, "smokeScreenFxType", "tank_smokescreen")
            _set_str_checked(t, "smokeScreenFx", "smokescreen_no_therm_small")
    elif ch.get("enable") is False and has:
        _schema.apply_block(t, "engine_smoke_block", False, key_factory=Name.of)
    wrote = []
    for f, key in (("rad", "smokeScreenRad"), ("effectTime", "smokeScreenEffectTime"),
                   ("activateTime", "smokeScreenActivateTime")):
        if ch.get(f) not in (None, ""):
            _set_float_checked(t, key, float(ch[f]))
            wrote.append(f)
    svc.pkg.aces.put(rel, t)
    return {"wrote": wrote, "enabled": has, "blk": rel}
