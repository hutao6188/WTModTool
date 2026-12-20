# -*- coding: utf-8 -*-
"""app/kinds/ammo/weapons.py —— A1 机械拆分（kind 函数体逐字符未改）。"""

from ...registry import register_kind
from ...services import for_kind
from ...core import (_set_float_checked, _set_int_checked, _set_str_checked, _set_bool_checked)  # task-16：字段写入过 schema 校验
from ...core import (
    LO_DENSITY_STANDARD, LO_D_MAX_MM, LO_D_MIN_MM, LO_LD_MAX, LO_LD_MIN, LO_MATERIAL_DENSITY,
    LO_SPEED_MAX, LO_SPEED_MIN, LO_WL_MAX, LO_WL_MIN, Name, W, _cache_drop,
    _normalize_ammo_mod_entry, note, re,
)


@register_kind('bullet', groups=('ammo',), needs=('ammo', 'effects', 'pkg'))
def bullet(store, ch):
    """改一发弹的字段（装药/初速/质量/口径/Cx/破片/hitpower/德马尔系数）。
        字节等价的孪生武器文件（同名 _default 与异名同内容）一起写，否则「改了不生效」。"""
    svc = for_kind(store, ('ammo', 'effects', 'pkg'), 'bullet')
    rel, gun = svc.ammo.gun(ch["blk"])
    twins = svc.effects.twin_weapon_rels(rel)
    belt = svc.ammo.belt(gun, ch["belt"])
    idx = int(ch["index"])
    n_bul = len(belt["bullets"])
    if idx < 0 or idx >= n_bul:
        # 负数以前会被 Python 负索引静默接受（改到最后一发）→ 必须显式拒。
        # 报错带上「哪个炮 / 哪条弹链 / 要第几发 / 实际几发」：A-10 这类反馈里只看到
        # 「弹序号越界」根本没法定位，八成是页面里的弹链数据过期（增删弹/装机后没刷新）。
        raise KeyError(
            "弹序号越界：%s 弹链「%s」请求第 %d 发，但该弹链只有 %d 发弹"
                "（界面数据可能已过期：刷新页面后重试）"
            % (rel.split("/")[-1], ch["belt"], idx, n_bul))
    W.set_bullet(belt["bullets"][idx], fields=ch.get("fields"),
                 shatter=ch.get("shatter"), hitpower=ch.get("hitpower"),
                 kinetic=ch.get("kinetic"))
    svc.pkg.aces.put(rel, gun)

    def _mirror(t, _p):
        bl = svc.ammo.belt_bullets_of(t, ch["belt"])
        if bl is None or idx >= len(bl):
            return None
        return W.set_bullet(bl[idx], fields=ch.get("fields"), shatter=ch.get("shatter"),
                            hitpower=ch.get("hitpower"), kinetic=ch.get("kinetic"))

    tw = svc.effects.mirror_weapon_edit(twins, _mirror, None, "bullet")
    out = {"blk": rel, "belt": ch["belt"], "index": idx}
    if tw:
        out["twins"] = tw
    return out


@register_kind('bullet_add', groups=('ammo',), needs=('ammo', 'effects', 'lang', 'pkg'))
def bullet_add(store, ch):
    """按弹种分类添加弹药：把全局弹药库里的任意一发原版弹复制进当前载具的
        某门炮某条弹链（源 = sourceBlk/sourceBelt/sourceIndex，来自 /api/ammo-library；
        目标 = blk/belt）。deepcopy 源弹 → 改 bulletName →（可选）覆盖 fields →
        追加到目标弹链 → 补 lang。新块必须 deepcopy 真实节点（裸 {} 会被静默丢弃）。"""
    svc = for_kind(store, ('ammo', 'effects', 'lang', 'pkg'), 'bullet_add')
    target_rel, tgun = svc.ammo.gun(ch["blk"])
    tbelt = svc.ammo.belt(tgun, ch["belt"])
    src_blk = ch.get("sourceBlk")
    if not src_blk:
        raise KeyError("缺 sourceBlk（弹药库来源炮文件）")
    src_rel = svc.pkg.aces.resolve(src_blk)
    if not src_rel:
        raise KeyError(f"来源炮文件不存在：{src_blk}")
    sgun = svc.pkg.aces.load(src_rel)
    sbelts = W.gun_belts(sgun)
    want = ch.get("sourceBelt")
    sbelt = next((b for b in sbelts if b["id"] == want), None) \
        or (sbelts[0] if sbelts else None)
    if not sbelt:
        raise KeyError("来源炮没有弹链")
    idx = int(ch.get("sourceIndex") or 0)
    if idx >= len(sbelt["bullets"]) or not isinstance(sbelt["bullets"][idx], dict):
        raise KeyError("来源弹序号越界")
    srcb = sbelt["bullets"][idx]
    base = W.gvt(srcb, "bulletName") or W.gvt(srcb, "bulletType") or "shell"
    new_id = ch.get("newId") or f"{base}_user"
    nb = W.copy.deepcopy(srcb)
    _set_str_checked(nb, "bulletName", new_id)
    _bt_warn = None
    # 弹种类型必须真实存在于 damage_model/projectile_types/（含炮射导弹 atgm_*_tank）。
    # 以前允许随便覆盖 bulletType → 写成不存在的类型，游戏里这发弹直接无效/看不见（写坏）。
    _want_bt = str(ch.get("bulletType") or "").strip()
    if _want_bt:
        try:
            _pt = svc.pkg.aces.resolve("gamedata/damage_model/projectile_types/%s.blk" % _want_bt)
        except Exception:
            _pt = None
        if not _pt:
            raise ValueError(
                "bulletType「%s」在 gamedata/damage_model/projectile_types/ 里不存在，"
                    "写进去这发弹在游戏里会失效。炮射导弹要用 atgm_he_tank / atgm_ke_tank / "
                    "atgm_tandem_tank / atgm_vt_fuze_tank（写之前先在弹药库挑一发已有的炮射导弹，"
                    "整节点复制会连制导参数一起带过来）。" % _want_bt)
        _set_str_checked(nb, "bulletType", _want_bt)
    # 引导类弹药提示：炮射导弹/导弹的制导在 bullet 节点里（guidance/seeker/…），
    # 复制整节点就够；但**坦克炮**只能用 atgm_*_tank 系列，飞机挂的 AAM/AGM 不能塞进炮膛。
    _src_bt = str(W.gvt(srcb, "bulletType") or "").lower()
    _guided = (_src_bt.startswith(("atgm", "sam", "aam", "agm")) or
               isinstance(W.first(srcb, "guidance"), dict) or
               isinstance(W.first(srcb, "seeker"), dict))
    if _guided:
        _is_tank_gun = "groundmodels_weapons" in str(target_rel).lower() or \
            str(ch.get("unitKin") or "") in ("tank",)
        if _is_tank_gun and not _src_bt.startswith("atgm"):
            _bt_warn = ("这是一发引导弹药（%s），但坦克炮只能用 atgm_*_tank 系列的炮射导弹；"
                            "建议改从已带炮射导弹的坦克炮（如 125mm_2A46 系）里复制那条弹。"
                        % (_src_bt or "guided"))
        elif not _is_tank_gun and _src_bt.startswith("atgm"):
            _bt_warn = ("atgm 炮射导弹是坦克炮专用弹种；飞机/直升机请用「挂载」页挂 AGM/AAM 武器，"
                            "不要把它当机炮弹链里的弹。")
    fields = {k: v for k, v in (ch.get("fields") or {}).items() if v not in (None, "")}
    if fields:
        W.set_bullet(nb, fields=fields)
    if ch.get("bulletCount") not in (None, ""):
        _set_int_checked(nb, "bulletCount", int(float(ch["bulletCount"])))
    shat = ch.get("shatter") or {}
    if shat.get("countPortion") not in (None, "") or shat.get("useRealShatters") is not None:
        dmg, _p = W._damage_root(nb)
        sh = W.first(dmg, "shatter") if dmg is not None else None
        if isinstance(sh, dict):
            if shat.get("countPortion") not in (None, ""):
                _set_float_checked(sh, "countPortion", float(shat["countPortion"]))
            if shat.get("useRealShatters") is not None:
                _set_bool_checked(sh, "useRealShatters", bool(shat["useRealShatters"]))
    # ★玩家反馈 bug：目标弹链是 <default>（炮文件顶层 bullet）时，旧实现直接往顶层追加 →
    # 炮文件是全库共享的，所有用这门炮的车/弹链都会被带上这发弹，表现就是
    # "只给一条弹链加了 1 种，游戏里却打出好多种"。
    # 改为：自动建一条**具名 section**（<new_id>_belt），内容 = 原默认弹链的弹 + 这发新弹，
    # 只影响这一条新弹链，不污染共享顶层 bullet。
    _auto_section = None
    if tbelt["kind"] == "default":
        # 知识库结论（docs/经验/新建弹药链路.md §2 P0-2 / §8-2）：
        # `<default>` 只是顶层 bullet 的虚拟 id，不能当 section 模板、也绝不能往顶层追加
        # （顶层 bullet 是全库共享的"默认弹链"，追加后所有用这门炮的车都会被带上 →
        # 玩家看到的"只加 1 种却打出好多种"）。
        # 正确做法（同库 §275「单发 + register 自动建同名 section」）：
        # **section 名必须等于 new_id**，因为游戏是用 modifications.blk 的
        # effects.additiveBulletMod = new_id 去找同名 section 的；名字对不上 → not found bullets。
        _auto_section = new_id
        _exist_sec = W.first(tgun, _auto_section)
        if isinstance(_exist_sec, dict) and _exist_sec.get(Name.of("bullet")) is not None:
            cur = list(_exist_sec.get(Name.of("bullet")) or [])
            _exist_sec[Name.of("bullet")] = cur + [nb]
        else:
            _sec = W.DictSection()
            _copied = [W.copy.deepcopy(b) for b in (tbelt.get("bullets") or [])
                       if isinstance(b, dict)]
            _sec[Name.of("bullet")] = _copied + [nb]
            tgun[Name.of(_auto_section)] = [_sec]
    else:
        cur = list(tbelt["node"].get(Name.of("bullet")) or [])
        tbelt["node"][Name.of("bullet")] = cur + [nb]
    svc.pkg.aces.put(target_rel, tgun)

    def _mirror(t, _p):
        # 孪生炮文件里同一条弹链也要有这发弹，否则游戏挑到另一份文件时看不到
        if _auto_section:
            # 具名 section 镜像：section 名 = new_id（与 additiveBulletMod 同名才解析得到）
            _tnode = W.copy.deepcopy(nb)
            _tsec0 = W.first(t, _auto_section)
            if isinstance(_tsec0, dict) and _tsec0.get(Name.of("bullet")) is not None:
                _cur2 = list(_tsec0.get(Name.of("bullet")) or [])
                _tsec0[Name.of("bullet")] = _cur2 + [_tnode]
                return True
            _tdef = next((b for b in W.gun_belts(t) if b["kind"] == "default"), None)
            _tsec = W.DictSection()
            _tcopied = [W.copy.deepcopy(b) for b in ((_tdef or {}).get("bullets") or [])
                        if isinstance(b, dict)]
            _tsec[Name.of("bullet")] = _tcopied + [_tnode]
            t[Name.of(_auto_section)] = [_tsec]
            return True
        tb = next((b for b in W.gun_belts(t) if b["id"] == tbelt["id"]), None)
        if tb is None:
            return None
        node = W.copy.deepcopy(nb)
        if tb["kind"] == "default":
            cur = list(t.get(Name.of("bullet")) or [])
            t[Name.of("bullet")] = cur + [node]
        else:
            cur = list(tb["node"].get(Name.of("bullet")) or [])
            tb["node"][Name.of("bullet")] = cur + [node]
        return True

    tw = svc.effects.mirror_weapon_edit(svc.effects.twin_weapon_rels(target_rel), _mirror, None, "bullet_add")
    labels = ch.get("label") or new_id
    shorts = ch.get("short") or labels
    langr = W.lang_add_key(svc.lang.package, base, new_id, label_cn=labels,
                           short_cn=shorts, prefer="weaponry")
    # 一键登记到「本车」wpcost（前端弹种对话框默认勾选）：
    # bullet_add 只把弹写进**共享炮文件**；不登记 wpcost 的话本车改装/弹药页选不到，
    # 用户还得手动再点一次「＋ 加入此炮弹」。这里直接复用 _register_ammo：
    #   ① char:wpcost/<本车>/modifications/<new_id>（**只写本车**，绝不改炮文件、不污染别的车）
    #   ② char:config/modifications.blk/<new_id>：effects.additiveBulletMod = new_id
    #   ③ lang + _ammo_unlocks.json 记账（以后删弹只允许删这里记过的）
    # 失败不影响加弹本身，把错误放进返回体让前端提示。
    _wreg = None
    # ★ src_mod 必须优先用**来源弹链 id**（如炮射导弹的 `125mm_ussr_ATGM`），而不是 bulletName：
    #   _register_ammo 靠 _ammo_def_map 的 belt2keys 反查改装定义；bulletName（如 125mm_9m_119m1）
    #   不在弹链表里 → 会退回「同车任意弹药条目」当模板 → 登记出来的改装件图标/名称/类别都是别
    #   的弹种（用户看起来就像"炮射导弹坏了/图标不对/像滚木"）。用弹链 id 才能拿到 ATGM 自己的定义。
    if ch.get("unit") and ch.get("registerWpcost") is not False:
        try:
            _src_mod = (str(ch.get("sourceBelt") or "")
                        or str(getattr(sbelt, "get", lambda *_: "")("id") or "")
                        or str(W.gvt(srcb, "bulletName") or ""))
            _wreg = svc.ammo.register_ammo(ch["unit"], _src_mod, new_id, labels, shorts, 0)
        except Exception as _re:
            _wreg = {"ok": False, "error": str(_re)[:200]}
    out = {"blk": target_rel, "belt": (_auto_section or tbelt["id"]), "newId": new_id,
           "sourceBlk": src_rel, "lang": langr}
    if _auto_section:
        out["autoSection"] = True
        out["note"] = ("目标原来是默认弹链（顶层 bullet，全库共享，见 docs/经验/新建弹药链路.md §2 P0-2）。"
                           "为避免污染其它车，已在炮文件里新建/复用与弹药同名的 section「%s」并把新弹放进去"
                           "（游戏靠 additiveBulletMod 同名解析）；游戏里请在该炮的弹药选择里选这条弹链。"
                       % _auto_section)
    if tw:
        out["twins"] = tw
    if _bt_warn:
        out["warning"] = _bt_warn
    if _wreg is not None:
        out["wpcostRegister"] = _wreg
    # 诊断：guided 弹（炮射导弹/导弹）是否把制导块完整带过来了（deepcopy 正常应全 True）
    try:
        _rk = W.first(nb, "rocket")
        _gd = W.first(_rk, "guidance") if isinstance(_rk, dict) else None
        out["guidanceKept"] = {
            "guided": bool(isinstance(_gd, dict) or W.first(nb, "seeker") is not None),
            "guidanceType": str(W.gvt(_rk, "guidanceType") or W.gvt(nb, "guidanceType") or ""),
            "beamRider": bool(isinstance(_gd, dict) and W.first(_gd, "beamRider") is not None),
            "lineOfSight": bool(isinstance(_gd, dict) and W.first(_gd, "lineOfSightAutopilot") is not None),
        }
        # 炮射导弹/导弹登记告警：本车改装表里没有对应定义时会退回"同车任意弹药条目"当模板，
        # 游戏里这件改装件会显示成那门弹（图标/名称不对，用户会以为"炮射导弹坏了/滚木"）。
        _gf = out["guidanceKept"]["guided"]
        if _gf and isinstance(_wreg, dict) and not _wreg.get("ok") is False:
            _lf = ((_wreg.get("lang") or {}).get("fallback"))
            if _lf:
                out["warning"] = ("这门炮射导弹在本车的改装表里没有现成定义，登记时借用了近似弹药条目当模板："
                                      "游戏里图标/名称可能显示成别的弹种（功能仍以弹种类型为准）。"
                                      "想完全对得上，请从本车已有炮射导弹的炮复制，或到游戏改装界面确认一次。")
    except Exception:
        pass
    return out


@register_kind('bullet_mult', groups=(), needs=('ammo', 'effects', 'pkg'))
def bullet_mult(store, ch):
    """整条弹链（或整门炮）按倍数放大：装药 / mass / 破片 countPortion。孪生文件一起改。"""
    svc = for_kind(store, ('ammo', 'effects', 'pkg'), 'bullet_mult')
    rel, gun = svc.ammo.gun(ch["blk"])
    twins = svc.effects.twin_weapon_rels(rel)
    belts = W.gun_belts(gun)
    if ch.get("belt") and ch["belt"] != "*":
        belts = [svc.ammo.belt(gun, ch["belt"])]
    f_expl = float(ch.get("explosiveMassFactor") or 1)
    f_mass = float(ch.get("massFactor") or 1)
    f_cp = float(ch.get("countPortionFactor") or 1)
    f_hp = float(ch.get("hitpowerFactor") or 1)
    n = 0
    for b in belts:
        for bn in b["bullets"]:
            if f_expl != 1:
                cur = W.gv(bn, "explosiveMass")
                if cur is not None:
                    _set_float_checked(bn, "explosiveMass", float(cur) * f_expl)
                    n += 1
            if f_mass != 1:
                cur = W.gv(bn, "mass")
                if cur is not None:
                    _set_float_checked(bn, "mass", float(cur) * f_mass)
            if f_cp != 1:
                dmg, _p = W._damage_root(bn)
                sh = W.first(dmg, "shatter") if dmg is not None else None
                if isinstance(sh, dict):
                    cur = W.gv(sh, "countPortion")
                    if cur is not None:
                        _set_float_checked(sh, "countPortion", float(cur) * f_cp)
            if f_hp != 1:
                hp = W.first(bn, "hitpower")
                if isinstance(hp, dict):
                    for k in hp.keys():
                        v = W.first(hp, k)
                        xy = W.vec2_list(v)
                        if xy and len(xy) == 2:
                            W.set_vec2(hp, str(k), xy[0] * f_hp, xy[1])
    svc.pkg.aces.put(rel, gun)

    def _mirror(t, _p):
        tb = W.gun_belts(t)
        if ch.get("belt") and ch["belt"] != "*":
            tb = [b for b in tb if b["id"] == ch["belt"]]
        hit = 0
        for b in tb:
            for bn in b["bullets"]:
                if f_expl != 1:
                    cur = W.gv(bn, "explosiveMass")
                    if cur is not None:
                        _set_float_checked(bn, "explosiveMass", float(cur) * f_expl)
                        hit += 1
                if f_mass != 1:
                    cur = W.gv(bn, "mass")
                    if cur is not None:
                        _set_float_checked(bn, "mass", float(cur) * f_mass)
                if f_cp != 1:
                    dmg, _q = W._damage_root(bn)
                    sh = W.first(dmg, "shatter") if dmg is not None else None
                    if isinstance(sh, dict):
                        cur = W.gv(sh, "countPortion")
                        if cur is not None:
                            _set_float_checked(sh, "countPortion", float(cur) * f_cp)
                if f_hp != 1:
                    hp = W.first(bn, "hitpower")
                    if isinstance(hp, dict):
                        for k in hp.keys():
                            xy = W.vec2_list(W.first(hp, k))
                            if xy and len(xy) == 2:
                                W.set_vec2(hp, str(k), xy[0] * f_hp, xy[1])
        return hit or True

    tw = svc.effects.mirror_weapon_edit(twins, _mirror, None, "bullet_mult")
    out = {"blk": rel, "belts": len(belts), "touched": n}
    if tw:
        out["twins"] = tw
    return out


@register_kind('bullet_remove', groups=('ammo',), needs=('ammo', 'effects', 'pkg'))
def bullet_remove(store, ch):
    """从某门炮某条弹链删除子弹药（bulletName 匹配，通常删的是 bullet_add 加的 _user 弹）。"""
    svc = for_kind(store, ('ammo', 'effects', 'pkg'), 'bullet_remove')
    target_rel, tgun = svc.ammo.gun(ch["blk"])
    tbelt = svc.ammo.belt(tgun, ch["belt"])
    bullet_name = ch.get("bulletName")
    if not bullet_name:
        raise KeyError("缺 bulletName")
    # 删弹保护（P1-8）：默认只允许删工具自己加过的弹（*_user 命名 / 显式 allowBuiltin），
    # 原厂弹被误删会直接改变整门炮的弹药列表，属于不可逆破坏。
    bl = str(bullet_name).lower()
    tool_made = (re.search(r"_user\d*$", bl) is not None
                 or re.search(r"_user\d*_", bl) is not None)
    # force=true：玩家点"强制删除"时不再拦（连带清理 wpcost/catalog/lang）
    if not tool_made and not ch.get("allowBuiltin") and not ch.get("force"):
        raise ValueError(
            f"「{bullet_name}」看起来是原厂弹，默认不允许删除（避免误删共享炮文件的弹药）。"
                f"只删本工具加的 *_user 弹；确实要删原厂弹请确认风险后再操作。")
    if tbelt["kind"] == "default":
        cur = list(tgun.get(Name.of("bullet")) or [])
        keep = [b for b in cur
                if not (isinstance(b, dict) and W.gvt(b, "bulletName") == bullet_name)]
        if len(keep) == len(cur):
            raise KeyError(f"弹链里没有 {bullet_name}")
        tgun[Name.of("bullet")] = keep
    else:
        cur = list(tbelt["node"].get(Name.of("bullet")) or [])
        keep = [b for b in cur
                if not (isinstance(b, dict) and W.gvt(b, "bulletName") == bullet_name)]
        if len(keep) == len(cur):
            raise KeyError(f"弹链里没有 {bullet_name}")
        tbelt["node"][Name.of("bullet")] = keep
    svc.pkg.aces.put(target_rel, tgun)

    def _mirror(t, _p):
        tb = next((b for b in W.gun_belts(t) if b["id"] == tbelt["id"]), None)
        if tb is None:
            return None
        if tb["kind"] == "default":
            cur = list(t.get(Name.of("bullet")) or [])
            keep = [b for b in cur if not (isinstance(b, dict)
                                           and W.gvt(b, "bulletName") == bullet_name)]
            if len(keep) == len(cur):
                return None
            t[Name.of("bullet")] = keep
        else:
            cur = list(tb["node"].get(Name.of("bullet")) or [])
            keep = [b for b in cur if not (isinstance(b, dict)
                                           and W.gvt(b, "bulletName") == bullet_name)]
            if len(keep) == len(cur):
                return None
            tb["node"][Name.of("bullet")] = keep
        return True

    tw = svc.effects.mirror_weapon_edit(svc.effects.twin_weapon_rels(target_rel), _mirror, None, "bullet_remove")
    out = {"blk": target_rel, "belt": tbelt["id"], "removed": bullet_name}
    if tw:
        out["twins"] = tw
    return out


@register_kind('new_bullet', groups=('ammo',), needs=('ammo', 'effects', 'lang', 'pkg'))
def new_bullet(store, ch):
    """新增弹种：
        A) 有具名 section 的炮（地面/舰炮）：deepcopy 一个真实 section → 改名加 _user
           → 原地写回同一父节点 → 补 lang 键 →（可选）并进现有弹链的 bullet 列表。
        B) 只有顶层 bullet 的炮（飞机机炮）：deepcopy 一发弹 → 改 bulletName → 追加到
           顶层 bullet 列表（blk 里就是 list）→ 补 lang 键。
        铁律：新块必须 deepcopy 真实节点（裸 {} 会被序列化器静默丢弃）。
        """
    svc = for_kind(store, ('ammo', 'effects', 'lang', 'pkg'), 'new_bullet')
    rel, gun = svc.ammo.gun(ch["blk"])
    src_id = ch.get("source") or ""
    new_id = ch.get("newId") or ""
    labels = ch.get("label") or new_id
    shorts = ch.get("short") or labels
    from_index = ch.get("fromIndex")
    src = W.first(gun, src_id) if src_id and src_id != "<default>" else None
    # 单发弹 + 自动注册：游戏靠 effects.additiveBulletMod 找**同名 section**，
    # 只往源 section 里塞一发 bullet 会报 "not found bullets"。这里提前决定是否要建同名 section。
    want_reg = ch.get("register")
    if want_reg is None:
        want_reg = bool(ch.get("unit"))
    do_register = bool(want_reg and ch.get("unit"))
    # 给了 fromIndex = 只复制一发弹；否则 source 是 section = 复制整条弹链
    copy_section = (from_index in (None, "")) and isinstance(src, dict) \
        and Name.of("bullet") in src
    src_belt_id, src_index = None, 0     # 孪生镜像定位用（分支 B 才有）
    created_section = False              # 单发 + register：是否自动建了同名 section
    sec_src_id = None                    # 建 section 时复制自哪一条 section

    if copy_section:
        # ---------- A) 复制整条弹链（section）
        if not new_id:
            new_id = f"{src_id}_user"
        if W.first(gun, new_id) is not None:
            raise KeyError(f"{new_id} 已存在")
        node = W.copy.deepcopy(src)
        gun[Name.of(new_id)] = [node]
        if ch.get("bulletCount") not in (None, ""):
            for bn in W.all_of(node, "bullet"):
                _set_int_checked(bn, "bulletCount", int(float(ch["bulletCount"])))
        added_to = None
        tgt = ch.get("addToBelt")
        if tgt and tgt != "*":
            tb = svc.ammo.belt(gun, tgt)
            new_bullets = [W.copy.deepcopy(b) for b in W.all_of(node, "bullet")]
            if tb["kind"] == "section":
                cur = list(tb["node"].get(Name.of("bullet")) or [])
                tb["node"][Name.of("bullet")] = cur + new_bullets
            else:
                cur = list(gun.get(Name.of("bullet")) or [])
                gun[Name.of("bullet")] = cur + new_bullets
            added_to = tgt
        lang_src = ch.get("langSource") or src_id
        lang_pairs_kind = "section"
    else:
        # ---------- B) 复制单发弹（飞机机炮的顶层 bullet 列表 / 指定 section 里的一发）
        belts = W.gun_belts(gun)
        if not belts:
            raise KeyError("这门炮既没有具名 section 也没有顶层 bullet，无从复制")
        want = src_id if src_id not in ("", "<default>") else None
        belt = next((b for b in belts if b["id"] == want), None) \
            or next((b for b in belts if b["kind"] == "default"), belts[0])
        idx = int(from_index or 0)
        if idx >= len(belt["bullets"]):
            raise KeyError("源弹序号越界")
        srcb = belt["bullets"][idx]
        base = W.gvt(srcb, "bulletName") or ""
        if not new_id:
            stem = base or (src_id if src_id not in ("", "<default>") else "bullet")
            new_id = f"{stem}_user"
        nb = W.copy.deepcopy(srcb)
        _set_str_checked(nb, "bulletName", new_id)
        if ch.get("bulletCount") not in (None, ""):
            _set_int_checked(nb, "bulletCount", int(float(ch["bulletCount"])))
        tgt_id = ch.get("addToBelt") or belt["id"]
        tgt = next((b for b in belts if b["id"] == tgt_id), belt)
        if do_register:
            # 单发弹注册：优先复制一条真实 section 作为模板，新建「与新弹同名」的 section，
            # 内容只放刚复制的这一发。这样 additiveBulletMod = new_id 才有节点可解析。
            section_src = belt if belt["kind"] == "section" else \
                next((b for b in belts if b.get("kind") == "section"), None)
            if section_src is not None and W.first(gun, new_id) is None:
                secnode = W.copy.deepcopy(section_src["node"])
                try:
                    secnode[Name.of("bullet")] = [nb]
                except Exception:
                    raise KeyError("源 section 结构异常，无法创建同名 section")
                gun[Name.of(new_id)] = [secnode]
                created_section = True
                sec_src_id = section_src["id"]
                # 用户明确指定「放到某条弹链」时，额外放一份副本；不指定则只建同名 section
                if ch.get("addToBelt"):
                    if tgt["kind"] == "default":
                        cur = list(gun.get(Name.of("bullet")) or [])
                        gun[Name.of("bullet")] = cur + [W.copy.deepcopy(nb)]
                    else:
                        cur = list(tgt["node"].get(Name.of("bullet")) or [])
                        tgt["node"][Name.of("bullet")] = cur + [W.copy.deepcopy(nb)]
                    added_to = tgt["id"]
                else:
                    added_to = new_id
            else:
                if tgt["kind"] == "default":
                    cur = list(gun.get(Name.of("bullet")) or [])
                    gun[Name.of("bullet")] = cur + [nb]
                else:
                    cur = list(tgt["node"].get(Name.of("bullet")) or [])
                    tgt["node"][Name.of("bullet")] = cur + [nb]
                added_to = tgt["id"]
        else:
            if tgt["kind"] == "default":
                cur = list(gun.get(Name.of("bullet")) or [])
                gun[Name.of("bullet")] = cur + [nb]
            else:
                cur = list(tgt["node"].get(Name.of("bullet")) or [])
                tgt["node"][Name.of("bullet")] = cur + [nb]
            added_to = tgt["id"]
        src_belt_id, src_index = belt["id"], idx
        lang_src = base or src_id or "bullet"
        lang_pairs_kind = "bullet"

    svc.pkg.aces.put(rel, gun)

    # 孪生镜像：同一份新弹种/新弹链也要写进字节等价的孪生炮文件
    def _mirror_new(t, _p):
        if W.first(t, new_id) is not None:
            return None
        if copy_section:
            tsrc = W.first(t, src_id) if src_id and src_id != "<default>" else None
            if not isinstance(tsrc, dict) or Name.of("bullet") not in tsrc:
                return None
            tnode = W.copy.deepcopy(tsrc)
            t[Name.of(new_id)] = [tnode]
            if ch.get("bulletCount") not in (None, ""):
                for bn2 in W.all_of(tnode, "bullet"):
                    _set_int_checked(bn2, "bulletCount", int(float(ch["bulletCount"])))
            if added_to and ch.get("addToBelt") not in (None, "", "*"):
                tb = next((b for b in W.gun_belts(t) if b["id"] == added_to), None)
                if tb is not None:
                    newb = [W.copy.deepcopy(b2) for b2 in W.all_of(tnode, "bullet")]
                    if tb["kind"] == "section":
                        cur = list(tb["node"].get(Name.of("bullet")) or [])
                        tb["node"][Name.of("bullet")] = cur + newb
                    else:
                        cur = list(t.get(Name.of("bullet")) or [])
                        t[Name.of("bullet")] = cur + newb
            return True
        if created_section:
            tsec = W.first(t, sec_src_id) if sec_src_id else None
            if not isinstance(tsec, dict) or Name.of("bullet") not in tsec:
                return None
            tsnode = W.copy.deepcopy(tsec)
            tsnode[Name.of("bullet")] = [W.copy.deepcopy(nb)]
            t[Name.of(new_id)] = [tsnode]
            if ch.get("addToBelt"):
                tb = next((b for b in W.gun_belts(t) if b["id"] == added_to), None)
                if tb is not None:
                    if tb["kind"] == "default":
                        cur = list(t.get(Name.of("bullet")) or [])
                        t[Name.of("bullet")] = cur + [W.copy.deepcopy(nb)]
                    else:
                        cur = list(tb["node"].get(Name.of("bullet")) or [])
                        tb["node"][Name.of("bullet")] = cur + [W.copy.deepcopy(nb)]
            return True
        if not src_belt_id:
            return None
        tbl = svc.ammo.belt_bullets_of(t, src_belt_id)
        if tbl is None or src_index >= len(tbl):
            return None
        nb2 = W.copy.deepcopy(tbl[src_index])
        _set_str_checked(nb2, "bulletName", new_id)
        if ch.get("bulletCount") not in (None, ""):
            _set_int_checked(nb2, "bulletCount", int(float(ch["bulletCount"])))
        tb = next((b for b in W.gun_belts(t) if b["id"] == added_to), None)
        if tb is None:
            return None
        if tb["kind"] == "default":
            cur = list(t.get(Name.of("bullet")) or [])
            t[Name.of("bullet")] = cur + [nb2]
        else:
            cur = list(tb["node"].get(Name.of("bullet")) or [])
            tb["node"][Name.of("bullet")] = cur + [nb2]
        return True

    _tw2 = svc.effects.mirror_weapon_edit(svc.effects.twin_weapon_rels(rel), _mirror_new, None, "new_bullet")
    # lang：复制一条真实条目 → 改 ID 与中文译文（rule：新增键必须复制真实行）
    if lang_pairs_kind == "section":
        langr = W.lang_add_key(svc.lang.package, lang_src, new_id,
                               label_cn=labels, short_cn=shorts,
                               prefer="modification/")
    else:
        langr = W.lang_add_key(svc.lang.package, lang_src, new_id,
                               label_cn=labels, short_cn=shorts,
                               prefer="weaponry")
    # 注册到弹药列表（wpcost + modifications.blk + lang + 记账），否则游戏里不会出现新弹。
    # 前端不传 register 时：有载具上下文就默认注册（老前端从不带这个字段 → 之前注册是死代码）。
    reg = None
    warn = None
    if do_register:
        try:
            reg_src = sec_src_id if created_section else (src_id or "")
            reg = svc.ammo.register_ammo(ch["unit"], reg_src, new_id, labels, short=shorts)
        except Exception as e:
            warn = ("新弹种已写进炮文件，但没能登记进游戏改装表（%s）—— 游戏内可能看不到这发弹；"
                        "可到「弹药」页用「弹种解锁」手动加入。" % (e,))
    elif not want_reg:
        warn = ("只写了炮文件，没有登记 wpcost —— 游戏内弹药列表里不会出现这个新弹种。")
    out = {"blk": rel, "newId": new_id, "addToBelt": added_to,
           "section": (new_id if created_section else None),
           "lang": langr, "register": reg, "mode": ("bullet+section" if created_section else lang_pairs_kind)}
    if _tw2:
        out["twins"] = _tw2
    if warn:
        out["warning"] = warn
    return out


@register_kind('weapon_mag', groups=('ammo',), needs=('ammo', 'effects', 'pkg', 'unit'))
def weapon_mag(store, ch):
    svc = for_kind(store, ('ammo', 'effects', 'pkg', 'unit'), 'weapon_mag')
    rel, gun = svc.ammo.gun(ch["blk"])
    twins = svc.effects.twin_weapon_rels(rel)
    for f in ("bullets", "bulletsCartridge", "bulletsCluster"):
        if ch.get(f) not in (None, ""):
            _set_int_checked(gun, f, int(float(ch[f])))
    # 弹夹/机炮化开关：isBulletBelt=true 表示按弹链连续供弹（88mm 也能改成"机炮弹链"）
    if ch.get("isBulletBelt") is not None:
        _set_bool_checked(gun, "isBulletBelt", bool(ch["isBulletBelt"]))
    svc.pkg.aces.put(rel, gun)

    def _mirror(t, _p):
        for f in ("bullets", "bulletsCartridge", "bulletsCluster"):
            if ch.get(f) not in (None, ""):
                _set_int_checked(t, f, int(float(ch[f])))
        if ch.get("isBulletBelt") is not None:
            _set_bool_checked(t, "isBulletBelt", bool(ch["isBulletBelt"]))
        return True

    tw = svc.effects.mirror_weapon_edit(twins, _mirror, None, "weapon_mag")
    # fix336（3.4）：容器备弹数 → 同步 amountPerTier + wpcost 账目（totalBombCount /
    # totalBombRocketMass）+ _default 孪生（统一走 store._set_container_bullets）。
    container_sync = None
    if ch.get("bullets") not in (None, "") and bool(W.gv(gun, "container")):
        try:
            container_sync = svc.effects.set_container_bullets(
                rel, int(float(ch["bullets"])), unit=ch.get("unit"))
        except Exception as _e:
            container_sync = {"error": repr(_e)}
    # 关键：飞机真正生效的「每门备弹」不在炮文件里，而在载具 blk 的
    # commonWeapons/Weapon/bullets（实测 bf-109z: 65/门 × 4 门 = 游戏显示 260）。
    # 只改炮文件，游戏里数字不会变。
    vin = None
    if ch.get("unit") and ch.get("bullets") not in (None, ""):
        try:
            vrel, vt = svc.unit.tree(ch["unit"])
            cw = W.first(vt, "commonWeapons")
            want = {str(ch["blk"]).lower(), str(rel).lower()}
            n_hit = 0
            for w in W.all_of(cw, "Weapon"):
                if not isinstance(w, dict):
                    continue
                wb = str(W.gvt(w, "blk") or "").lower()
                if wb and wb in want:
                    # 同一门炮可能挂了多份（bf-109z 有 4 个 Weapon 条目），全部同步
                    n_hit += 1
            if n_hit:
                _n = int(float(ch["bullets"]))
                _wrote = []
                for _wb in want:
                    _wrote += svc.effects.write_with_effects(
                        vt, "commonWeapons/Weapon{blk=%s}/bullets" % _wb, _n, must=False)
                svc.pkg.aces.put(vrel, vt)
                vin = {"blk": vrel, "bullets": _n, "mounts": n_hit, "wrote": _wrote}
        except Exception:
            vin = None
    # 飞机真正生效的备弹：挂载预设 Weapon 实例（每预设一份，游戏按当前预设读）
    pin = 0
    if ch.get("unit") and ch.get("bullets") not in (None, ""):
        try:
            from .belts import _write_preset_bullets
            vrel2, vt2 = svc.unit.tree(ch["unit"])
            pin = _write_preset_bullets(vt2, str(ch.get("blk") or rel), "", int(float(ch["bullets"])))
            if pin:
                svc.pkg.aces.put(vrel2, vt2)
        except Exception:
            pin = 0
    out = {"blk": rel, "vehicle": vin, "presets": pin, "container": container_sync}
    if tw:
        out["twins"] = tw
    return out


@register_kind('pylon_bullets', groups=('ammo',), needs=('effects', 'pkg', 'unit'))
def pylon_bullets(store, ch):
    """飞机挂架/机炮「每挂架/每门数量」：写 WeaponSlots 预设里指定 blk 的 Weapon.bullets。

    payload: {unit, blk?(武器 blk，空=全部), trigger?, bullets}
    与 weapon_mag 的区别：不做炮文件/wpcost，只改载具预设实例（炸弹/火箭/导弹/GAU 等）。
    """
    from .belts import _write_preset_bullets
    svc = for_kind(store, ('effects', 'pkg', 'unit'), 'pylon_bullets')
    if ch.get("bullets") in (None, ""):
        raise KeyError("缺 bullets（每挂架/每门数量）")
    n = int(float(ch["bullets"]))
    if n < 1 or n > 100000:
        raise KeyError("数量不合法（1~100000）：%s" % (ch["bullets"],))
    unit = ch.get("unit")
    if not unit:
        raise KeyError("缺 unit（载具 id）")
    rel, t = svc.unit.tree(unit)
    want = str(ch.get("blk") or "").replace("\\", "/").lower()
    trig = str(ch.get("trigger") or "")
    hits = _write_preset_bullets(t, want, trig, n)
    if not hits:
        raise KeyError("载具预设里没有匹配的 Weapon（blk=%s trigger=%s）"
                       % (want or "-", trig or "-"))
    svc.pkg.aces.put(rel, t)
    return {"unit": unit, "blk": want or "全部", "trigger": trig or "-",
            "bullets": n, "presets": hits}


@register_kind('pylon_bullets_delta', groups=('ammo',), needs=('effects', 'pkg', 'unit'))
def pylon_bullets_delta(store, ch):
    """fix351：矩阵 ＋1/－1 → 「每挂架备弹」±1（Weapon.bullets），不新增挂架、不动 sum_weapons。

    payload: {unit, slotIndex, preset(WeaponPreset 名), blk, delta}
      - 单体弹药：该挂点该 WeaponPreset 里 blk 匹配的 Weapon.bullets += delta（最小 1）。
        多条同 blk Weapon（x2 预设）：+1 加第一条，-1 从 bullets 最大的那条减。
      - 容器（Weapon 里没有 bullets）：改容器 blk 顶层 bullets（set_container_bullets 同步
        amountPerTier / wpcost 质量）。
    """
    svc = for_kind(store, ('effects', 'pkg', 'unit'), 'pylon_bullets_delta')
    unit = ch.get("unit")
    if not unit:
        raise KeyError("缺 unit")
    try:
        slot_index = int(round(float(ch.get("slotIndex"))))
    except Exception:
        raise KeyError("缺 slotIndex（挂点 index）：%r" % (ch.get("slotIndex"),))
    preset_name = str(ch.get("preset") or "").strip()
    if not preset_name:
        raise KeyError("缺 preset（WeaponPreset 名）")
    blk = str(ch.get("blk") or "").replace("\\", "/").strip()
    try:
        delta = int(round(float(ch.get("delta") or 0)))
    except Exception:
        raise ValueError("delta 不是数字：%r" % (ch.get("delta"),))
    if delta == 0:
        raise ValueError("delta 不能为 0")
    rel, t = svc.unit.tree(unit)
    ws = W.first(t, "WeaponSlots")
    if not isinstance(ws, dict):
        raise KeyError("该机没有 WeaponSlots（旧格式可能不支持 ±1 备弹）")
    slot = None
    for s in W.all_of(ws, "WeaponSlot"):
        if isinstance(s, dict) and W.num_plain(W.gv(s, "index")) == slot_index:
            slot = s
            break
    if slot is None:
        raise KeyError("挂点 %s 不存在" % slot_index)
    pr = None
    for p in W.all_of(slot, "WeaponPreset"):
        if isinstance(p, dict) and str(W.gvt(p, "name") or "") == preset_name:
            pr = p
            break
    if pr is None:
        raise KeyError("挂点 %s 上没有 WeaponPreset %s" % (slot_index, preset_name))
    want = blk.rsplit("/", 1)[-1].lower()
    if want.endswith(".blk"):
        want = want[:-4]

    def _match(w):
        wb = str(W.gvt(w, "blk") or "").replace("\\", "/").rsplit("/", 1)[-1].lower()
        if wb.endswith(".blk"):
            wb = wb[:-4]
        return (not want) or wb == want

    wnodes = [w for w in W.all_of(pr, "Weapon") if isinstance(w, dict) and _match(w)]
    if not wnodes:
        raise KeyError("WeaponPreset %s 里没有 blk=%s 的 Weapon" % (preset_name, blk or "-"))
    nums = [w for w in wnodes if W.gv(w, "bullets") is not None]
    if nums:
        if delta > 0:
            w0 = nums[0]
        else:
            w0 = max(nums, key=lambda w: int(W.num_plain(W.gv(w, "bullets")) or 0))
        cur = int(W.num_plain(W.gv(w0, "bullets")) or 0)
        nv = cur + delta
        if nv < 1:
            raise KeyError("该挂架备弹已是 1，不能再减")
        if nv > 100000:
            raise KeyError("备弹过大（上限 100000）")
        W.set_int(w0, "bullets", nv)
        svc.pkg.aces.put(rel, t)
        total = sum(int(W.num_plain(W.gv(w, "bullets")) or 0) for w in nums)
        return {"unit": unit, "slot": slot_index, "preset": preset_name, "blk": blk,
                "bullets": nv, "count": total, "container": False, "mode": "weapon_bullets"}
    # 容器：改容器 blk 顶层 bullets
    w0 = wnodes[0]
    cblk = str(W.gvt(w0, "blk") or blk or "")
    crel = svc.pkg.aces.resolve(cblk)
    if not crel:
        raise KeyError("找不到容器 blk：%s" % cblk)
    ct = svc.pkg.aces.load(crel)
    if not bool(W.gv(ct, "container")):
        raise KeyError("%s 的 Weapon 没有 bullets，也不是 container，无法 ±1 备弹" % preset_name)
    cur = int(W.num_plain(W.gv(ct, "bullets")) or 0) or 1
    nv = cur + delta
    if nv < 1:
        raise KeyError("该挂架备弹已是 1，不能再减")
    if nv > 100000:
        raise KeyError("备弹过大（上限 100000）")
    sync = svc.effects.set_container_bullets(crel, nv, unit=unit)
    return {"unit": unit, "slot": slot_index, "preset": preset_name, "blk": cblk,
            "bullets": nv, "count": nv, "container": True, "mode": "container_bullets",
            "sync": sync, "containerBlk": crel}


@register_kind('sum_weapons', groups=('ammo',), needs=('pkg', 'unit'))
def sum_weapons(store, ch):
    svc = for_kind(store, ('pkg', 'unit'), 'sum_weapons')
    wkey = svc.unit.wpcost_key(ch["unit"])
    wc = svc.pkg.char.load(W.WPC)
    u = W.first(wc, wkey)
    ws = W.first(u, "weapons")
    e = W.first(ws, ch["preset"]) if isinstance(ws, dict) else None
    if not isinstance(e, dict):
        raise KeyError(f"wpcost/{wkey}/weapons 里没有预设 {ch['preset']}")
    if ch.get("weaponmask") not in (None, ""):
        _set_int_checked(e, "weaponmask", int(float(ch["weaponmask"])))
    sw = W.first(e, "sum_weapons")
    if isinstance(sw, dict) and ch.get("sum_weapons"):
        for gun_key, val in ch["sum_weapons"].items():
            if W.first(sw, gun_key) is not None:
                _set_int_checked(sw, gun_key, int(float(val)))
    svc.pkg.char.put(W.WPC, wc)
    return {"wpcost": wkey, "preset": ch["preset"]}
