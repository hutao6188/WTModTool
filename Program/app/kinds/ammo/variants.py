# -*- coding: utf-8 -*-
"""app/kinds/ammo/variants.py —— A1 机械拆分（kind 函数体逐字符未改）。"""

from ...registry import register_kind
from ...services import for_kind
from ...core import (_set_int_checked, _set_str_checked)  # task-16：字段写入过 schema 校验
from ...core import (
    LO_DENSITY_STANDARD, LO_D_MAX_MM, LO_D_MIN_MM, LO_LD_MAX, LO_LD_MIN, LO_MATERIAL_DENSITY,
    LO_SPEED_MAX, LO_SPEED_MIN, LO_WL_MAX, LO_WL_MIN, Name, W, _cache_drop,
    _normalize_ammo_mod_entry, note, re,
)


@register_kind('ammo_unlock', groups=('ammo',), needs=('ammo', 'catalog', 'pkg', 'unit'))
def ammo_unlock(store, ch):
    """把「本车没有」的弹种加进本车（on）或移除（off）。

        只写 char:wpcost/<本车>/modifications/<modKey>（+ 本车 blk 的同键空块占位），
        **绝不改炮文件**（共享炮文件被多车共用，改了会影响所有用这门炮的车）。

        modKey 靠 config/modifications.blk 的 effects/additiveBulletMod 从 belt id 反查。
        on：深拷贝母车条目（没母车就用同车已有弹种条目/空模板）→ 删 reqModification
            + 清经济 + tier=0（方案 A：免费无前置）。
        off：只删本工具加过的（work/_ammo_unlocks.json 记账），原厂弹种不提供移除。
        """
    svc = for_kind(store, ('ammo', 'catalog', 'pkg', 'unit'), 'ammo_unlock')
    unit = ch["unit"]
    belt_id = str(ch.get("belt") or "")
    on = bool(ch.get("on"))
    if not belt_id:
        raise ValueError("缺 belt")
    dmap = svc.ammo.ammo_def_map()
    key2def = dmap["key2def"]
    keys = dmap["belt2keys"].get(belt_id) or []
    if not keys:
        raise ValueError("这个弹种在游戏的改装体系里没有定义（只存在于炮文件），不能加入/移除")
    wkey = svc.unit.wpcost_key(unit) or ch.get("wpcostKey")
    if not wkey:
        raise KeyError("wpcost 里没有这台载具")
    wc = svc.pkg.char.load(W.WPC)
    u = W.first(wc, wkey)
    m = W.first(u, "modifications")
    if not isinstance(m, dict):
        raise KeyError(f"wpcost/{wkey} 没有 modifications 块")
    have = [k for k in keys if W.first(m, k) is not None]
    modKey = have[0] if have else keys[0]
    unlocks = svc.catalog.load_ammo_unlocks()
    mine = unlocks.get(str(unit), [])
    if on:
        if have:
            return {"wpcost": wkey, "modKey": have[0], "state": "already_on"}
        donors = svc.ammo.ammo_donor_map()
        donor = donors.get(modKey)
        node = None
        if donor:
            src = W.first(W.first(wc, donor), "modifications")
            entry = W.first(src, modKey) if isinstance(src, dict) else None
            if isinstance(entry, dict):
                node = W.copy.deepcopy(entry)
        if node is None:      # 没母车：用同车已有弹种条目当模板，再不行用空块
            fallback = svc.ammo.ammo_fallback_max(m, key2def)
            tmpl = None
            for k in m.keys():
                if str(k) in key2def:
                    e = W.first(m, k)
                    if isinstance(e, dict):
                        tmpl = e
                        break
            node = W.copy.deepcopy(tmpl) if isinstance(tmpl, dict) else W.DictSection()
        _normalize_ammo_mod_entry(node, svc.ammo.ammo_fallback_max(m, key2def))
        m[Name.of(modKey)] = [node]
        svc.pkg.char.put(W.WPC, wc)
        # 载具 blk 的同键空块占位（真实数据里每条弹种都有一份；写失败不影响 wpcost 生效）
        wrote_blk = False
        try:
            rel, t = svc.unit.tree(unit)
            mb = W.first(t, "modifications")
            if isinstance(mb, dict) and W.first(mb, modKey) is None:
                mb[Name.of(modKey)] = [W.DictSection()]
                svc.pkg.aces.put(rel, t)
                wrote_blk = True
        except Exception as e:
            note(f"载具 blk 占位块写入失败（wpcost 已写，可忽略）: {e!r}")
        if modKey not in mine:
            mine.append(modKey)
        unlocks[str(unit)] = mine
        svc.catalog.save_ammo_unlocks(unlocks)
        return {"wpcost": wkey, "modKey": modKey, "state": "on",
                "donor": donor, "blk": wrote_blk}
    # ---- off
    if not have:
        return {"wpcost": wkey, "modKey": modKey, "state": "already_off"}
    target = have[0]
    if target not in mine and modKey not in mine:
        raise ValueError("这条弹种不是本工具加的，不提供移除（原厂弹种可用「备份/回滚」恢复）")
    del m[Name.of(target)]
    svc.pkg.char.put(W.WPC, wc)
    try:
        rel, t = svc.unit.tree(unit)
        mb = W.first(t, "modifications")
        if isinstance(mb, dict) and W.first(mb, target) is not None:
            del mb[Name.of(target)]
            svc.pkg.aces.put(rel, t)
    except Exception as e:
        note(f"载具 blk 占位块删除失败: {e!r}")
    mine = [k for k in mine if k != target]
    unlocks[str(unit)] = mine
    svc.catalog.save_ammo_unlocks(unlocks)
    return {"wpcost": wkey, "modKey": target, "state": "off"}


@register_kind('ammo_variant_add', groups=('ammo',), needs=('ammo', 'pkg'))
def ammo_variant_add(store, ch):
    """全局弹药视图：给父弹药加子弹药变体。deepcopy 父弹药整棵 blk → 改
        rocket 块 bulletName（炸弹/鱼雷无 bulletName 则只复制文件改名）→ 存成
        同目录新成员 <同目录>/<newId>.blk。只进内存，装机才落盘；变体关系记在
        Store._ammo_variants，目录里折叠显示在父弹药下。"""
    svc = for_kind(store, ('ammo', 'pkg'), 'ammo_variant_add')
    src_blk = ch["blk"]
    new_id = str(ch.get("newId") or "").strip()
    if not src_blk or not new_id:
        raise KeyError("缺 blk / newId")
    if not re.match(r"^[A-Za-z0-9_.\-]+$", new_id) or new_id.lower().endswith(".blk"):
        raise KeyError("newId 只能含字母/数字/下划线/点/连字符，且不带 .blk")
    src_rel = svc.pkg.aces.resolve(src_blk)
    if not src_rel:
        raise KeyError(f"源弹药不存在：{src_blk}")
    src_tree = svc.pkg.aces.load(src_rel)
    new_rel = src_rel.rsplit("/", 1)[0] + "/" + new_id + ".blk"
    if svc.pkg.aces.resolve(new_rel):
        # 同一种弹药加多次时自动换名（_user → _user2 → _user3…），别报错打断操作
        _base = new_id
        _n = 2
        while svc.pkg.aces.resolve(src_rel.rsplit("/", 1)[0] + "/" + f"{_base}{_n}" + ".blk"):
            _n += 1
        new_id = f"{_base}{_n}"
        new_rel = src_rel.rsplit("/", 1)[0] + "/" + new_id + ".blk"
    nt = W.copy.deepcopy(src_tree)
    rn = W.rocket_of(nt)
    if rn is not None:
        _set_str_checked(rn, "bulletName", new_id)
    svc.pkg.aces.put_new(new_rel, nt)
    svc.ammo.ammo_variants.setdefault(src_rel.lower(), [])
    if new_rel.lower() not in [v.lower() for v in svc.ammo.ammo_variants[src_rel.lower()]]:
        svc.ammo.ammo_variants[src_rel.lower()].append(new_rel)
    svc.ammo.invalidate_ammo_cat()
    _cache_drop("ammo_catalog")   # 变体关系在内存里变了，磁盘缓存必须失效
    return {"blk": src_rel, "newRel": new_rel, "newId": new_id}


@register_kind('ammo_variant_remove', groups=('ammo',), needs=('ammo', 'pkg'))
def ammo_variant_remove(store, ch):
    """删除子弹药变体（撤销 ammo_variant_add 新加的成员）：移除新成员 + 清变体关系。"""
    svc = for_kind(store, ('ammo', 'pkg'), 'ammo_variant_remove')
    blk = ch.get("blk")
    if not blk:
        raise KeyError("缺 blk")
    rel = svc.pkg.aces.resolve(blk)
    if not rel:
        raise KeyError(f"变体不存在：{blk}")
    svc.pkg.aces.remove_new(rel)
    for k in list(svc.ammo.ammo_variants.keys()):
        lst = [v for v in svc.ammo.ammo_variants.get(k, []) if v.lower() != rel.lower()]
        if lst:
            svc.ammo.ammo_variants[k] = lst
        else:
            svc.ammo.ammo_variants.pop(k, None)
    svc.ammo.invalidate_ammo_cat()
    _cache_drop("ammo_catalog")
    return {"removed": rel}


@register_kind('revert_ammo_count', groups=('ammo',), needs=('pkg', 'unit'))
def revert_ammo_count(store, ch):
    """还原某弹种的备弹：把 char:wpcost/<unit>/modifications/<modKey> 的 ammoCount/maxCount
        写回「client 归档原值」（未改前的值）。只动这两个数，绝不碰别的弹种条目 / 别的字段。

        与 _kind_ammo_count 同一链路：写进内存 edited → /api/pending 自动生成待改动 → 用户点
        「保存并安装到游戏」落地。modKey 由前端 data-mod 传入（精确键，不做 belt2keys 猜测，
        避免误写别的弹种）。
        """
    svc = for_kind(store, ('pkg', 'unit'), 'revert_ammo_count')
    wkey = svc.unit.wpcost_key(ch["unit"]) or ch.get("wpcostKey")
    if not wkey:
        raise KeyError("wpcost 里没有这台载具")
    mod = str(ch.get("mod") or "")
    if not mod:
        raise KeyError("缺 mod（wpcost 改装键）")
    # 1) 读 client 归档原值：raw() 永远返回归档字节，不受内存 edited 污染。
    #    raw+dec 必须在 char 包锁里做（zstd dctx 非线程安全，同 _kind_restore_vehicle 铁律）。
    with svc.pkg.char.lock:
        orig_wc = W.dec(svc.pkg.char.raw(W.WPC), svc.pkg.char.arch)
    ou = W.first(orig_wc, wkey)
    om = W.first(ou, "modifications") if isinstance(ou, dict) else None
    oe = W.first(om, mod) if isinstance(om, dict) else None
    if not isinstance(oe, dict):
        raise KeyError(f"wpcost/{wkey}/modifications 里没有 {mod}（原值也读不到，无法还原）")
    # 2) 读当前内存树，定位同一弹种条目（只改它）
    wc = svc.pkg.char.load(W.WPC)
    u = W.first(wc, wkey)
    m = W.first(u, "modifications") if isinstance(u, dict) else None
    e = W.first(m, mod) if isinstance(m, dict) else None
    if not isinstance(e, dict):
        raise KeyError(f"wpcost/{wkey}/modifications 里没有 {mod}")

    def _norm(v):
        return None if v is None else int(float(v))

    orig_ammo = _norm(W.gv(oe, "ammoCount"))
    orig_max = _norm(W.gv(oe, "maxCount"))
    changed = False
    for field, oval in (("ammoCount", orig_ammo), ("maxCount", orig_max)):
        cur = _norm(W.gv(e, field))
        if oval is None:
            # 原值没有该字段 → 删掉内存里的，真正还原成「未写这个字段」的状态
            if Name.of(field) in e:
                del e[Name.of(field)]
                changed = True
        elif cur != oval:
            _set_int_checked(e, field, oval)
            changed = True
    if changed:
        svc.pkg.char.put(W.WPC, wc)
    return {"wpcost": wkey, "mod": mod,
            "ammoCount": orig_ammo, "maxCount": orig_max, "changed": changed}


@register_kind('stowage_ammo', groups=('ammo',), needs=('catalog', 'effects', 'pkg', 'unit'))
def stowage_ammo(store, ch):
    """待发弹药（首发弹架）/ 弹匣容量（自动装弹机）：按新总数重分配各格 count。

        定位：ammoStowages/<stow>/<group>（group = shells|charges）。
        约束：新总数必须 **≥ 格数**（不删格、不清零，否则伤害模型/弹药架可能坏）；0~200000。
        分配：q, r = divmod(total, slots)；前 r 格 q+1，其余 q。
        fix297：同一 stow/group 可有**多个 block**（M1A2 shells 3 块 18+6+18；虎王 H 3 块）
        —— 旧实现只取第一块（W.first）→ 合计只算第一块、改总数也只改第一块（多块车会被改坏）。
        现在把所有 block 的格子合起来分配（Σ=total），并同步改装件 effects 里覆写的格 count。
        """
    svc = for_kind(store, ('catalog', 'effects', 'pkg', 'unit'), 'stowage_ammo')
    unit = ch["unit"]
    stow = str(ch.get("stow") or "").strip()
    grp = str(ch.get("group") or "shells").strip()
    try:
        total = int(float(ch.get("total")))
    except (TypeError, ValueError):
        raise KeyError("待发弹药数/弹匣容量必须是数字")
    rel, t = svc.unit.tree(unit)
    st = W.first(t, "ammoStowages")
    s = W.first(st, stow) if isinstance(st, dict) else None
    if not isinstance(s, dict):
        raise KeyError("该车没有弹药架 %s/%s" % (stow, grp))
    skip = ("firstStage", "index", "autoLoad", "autoloader",
            "fireEvent", "explosionEvent", "wreckedPartId",
            "entityMunition", "damageEffect", "reloadTimeMult",
            "fireParamsPreset", "ammoLoadedInGun",
            "dstrElevatorDisablesShooting", "weaponTrigger",
            "fatalFire", "fatalExplosion")
    blks = [b for b in W.all_of(s, grp) if isinstance(b, dict)]
    if not blks:
        raise KeyError("该车没有弹药架 %s/%s" % (stow, grp))
    slots = []
    for bi, g in enumerate(blks):
        for pk in g.keys():
            nm = str(pk)
            if nm in skip:
                continue
            node = W.first(g, nm)
            if isinstance(node, dict):
                slots.append((bi, nm, node))
    if not slots:
        raise KeyError("该弹药架没有可写的格子")
    n = len(slots)
    if total < n:
        raise KeyError("不能少于格数 %d（只能增不能减，删格会破坏伤害模型）" % n)
    if total > 200000:
        raise KeyError("数值过大（上限 200000）")
    q, r = divmod(total, n)
    new_vals = []
    for i, (bi, nm, node) in enumerate(slots):
        newc = q + (1 if i < r else 0)
        oldc = W.num_plain(W.gv(node, "count"))
        new_vals.append((bi, nm, newc, oldc))
        if oldc is None or int(oldc) != newc:
            _set_int_checked(node, "count", newc)
    # 改装件 effects 覆写了这些格 count 的同步成同值（否则启用改装件时仍按旧值）
    eff_n = 0
    _sync = None
    try:
        from .belts import _sync_stowage_effects, _sync_ammo_stowages
        _sync = _sync_ammo_stowages
        eff_n = _sync_stowage_effects(t, stow, grp, new_vals)
    except Exception as _ee:
        note("弹药架 effects 覆写同步失败（不影响本次写入）：%r" % (_ee,))
    # P2-2 互校：待发/弹匣总数不能超过「总携弹量」（战局按 bullets 封顶）
    warnings = []
    trig = W.gvt(s, "weaponTrigger")
    cw = W.first(t, "commonWeapons")
    gunblk = ""
    for w in (W.all_of(cw, "Weapon") if isinstance(cw, dict) else []):
        if isinstance(w, dict) and (not trig or W.gvt(w, "trigger") == trig):
            gunblk = str(W.gvt(w, "blk") or "")
            break
    bullets_eff = None
    if gunblk:
        try:
            bullets_eff = svc.catalog.effective(t, unit, "commonWeapons/Weapon{blk=%s}/bullets" % gunblk)
        except Exception:
            bullets_eff = None
    clamped = False
    clamp_sync = None
    if isinstance(bullets_eff, (int, float)) and total > bullets_eff:
        if ch.get("clampBullets"):
            svc.effects.write_with_effects(t, "commonWeapons/Weapon{blk=%s}/bullets" % gunblk,
                                    int(total))
            clamped = True
            # fix297：clamp 改 bullets 后也要同步该炮弹药架（否则 HUD=total 但弹药架还是旧的）
            if _sync is not None:
                try:
                    ctrigs = [str(W.gvt(w, "trigger") or "") for w in W.all_of(cw, "Weapon")
                              if isinstance(w, dict) and str(W.gvt(w, "blk") or "") == gunblk]
                    clamp_sync = _sync(svc, t, ctrigs)
                except Exception as _ce:
                    warnings.append("clampBullets 后同步弹药架失败（请手动再改一次总弹量）：%r" % (_ce,))
        else:
            warnings.append("待发/弹匣总数 %d > 总携弹量 %d：战局仍按 bullets 封顶，"
                                "建议同时把「总弹量」改到 ≥ %d（或传 clampBullets=true 自动同步）"
                            % (total, int(bullets_eff), total))
    svc.pkg.aces.put(rel, t)
    out = {"blk": rel, "stow": stow, "group": grp, "slots": n, "blocks": len(blks),
           "total": total, "bulletsEffective": bullets_eff, "clampedBullets": clamped}
    if eff_n:
        out["effectsSynced"] = eff_n
    if clamp_sync is not None:
        out["stowage"] = clamp_sync
    if warnings:
        out["warnings"] = warnings
    return out

@register_kind('stowage_slot', groups=('ammo',), needs=('catalog', 'effects', 'pkg', 'unit'))
def stowage_slot(store, ch):
    """单格弹药架容量（3D 视图点「弹药架 #N」直接改这一格 count）。

    与 stowage_ammo 的区别：stowage_ammo 改「本组总容量」并重分配所有格；这里只改**选中的那一格**
    （其它格不动；改装件 effects 覆写同 block/同名格同步成同值）。
    改完若本组合计 < 总弹量 → warning（超出的发不会装填），可再点「按总弹量同步本车弹药架」
    （stowage_sync）或改「总弹量」（vehicle_bullets 自动同步）。
    payload: {unit, stow, group, slot, count}
    """
    svc = for_kind(store, ('catalog', 'effects', 'pkg', 'unit'), 'stowage_slot')
    unit = ch["unit"]
    stow = str(ch.get("stow") or "").strip()
    grp = str(ch.get("group") or "shells").strip()
    slot = str(ch.get("slot") or "").strip()
    if not slot:
        raise KeyError("缺 slot（弹药架格 / DM 部件名）")
    try:
        count = int(float(ch.get("count")))
    except (TypeError, ValueError):
        raise KeyError("该格弹药数量必须是数字")
    if count < 0 or count > 200000:
        raise KeyError("该格数量超出范围（0~200000）")
    rel, t = svc.unit.tree(unit)
    ast = W.first(t, "ammoStowages")
    s = W.first(ast, stow) if isinstance(ast, dict) else None
    if not isinstance(s, dict):
        raise KeyError("该车没有弹药架 %s" % stow)
    skip = ("firstStage", "index", "autoLoad", "autoloader",
            "fireEvent", "explosionEvent", "wreckedPartId",
            "entityMunition", "damageEffect", "reloadTimeMult",
            "fireParamsPreset", "ammoLoadedInGun",
            "dstrElevatorDisablesShooting", "weaponTrigger",
            "fatalFire", "fatalExplosion")
    blks = [b for b in W.all_of(s, grp) if isinstance(b, dict)]
    hits = []
    for bi, b in enumerate(blks):
        for pk in b.keys():
            if str(pk) != slot:
                continue
            node = W.first(b, str(pk))
            if isinstance(node, dict):
                hits.append((bi, node))
    if not hits:
        raise KeyError("弹药架 %s/%s 里没有格 %s" % (stow, grp, slot))
    if len(hits) > 1:
        raise KeyError("格 %s 在多个 block 里都有（%d 处）——请用「待发弹药」栏或改「总弹量」自动重分配"
                       % (slot, len(hits)))
    bi, node = hits[0]
    oldc = W.num_plain(W.gv(node, "count"))
    _set_int_checked(node, "count", count)
    eff_n = 0
    try:
        from .belts import _sync_stowage_effects
        eff_n = _sync_stowage_effects(t, stow, grp, [(bi, slot, count, oldc)])
    except Exception as _ee:
        note("弹药架 effects 覆写同步失败（不影响本次写入）：%r" % (_ee,))
    # 本组合计（全部 block 的 count 之和）& 总弹量（绑定炮的 bullets 之和）→ 互校 warning
    cap = 0
    for b in blks:
        for pk in b.keys():
            if str(pk) in skip:
                continue
            n2 = W.first(b, str(pk))
            if not isinstance(n2, dict):
                continue
            c = W.num_plain(W.gv(n2, "count"))
            cap += int(c) if isinstance(c, (int, float)) and not isinstance(c, bool) else 0
    cw = W.first(t, "commonWeapons")
    wb = {}
    for w in (W.all_of(cw, "Weapon") if isinstance(cw, dict) else []):
        if not isinstance(w, dict):
            continue
        trg = str(W.gvt(w, "trigger") or "")
        bv = W.num_plain(W.gv(w, "bullets"))
        if trg and isinstance(bv, (int, float)) and not isinstance(bv, bool):
            wb[trg] = wb.get(trg, 0) + int(bv)
    trigs = []
    for k in s.keys():
        if str(k) != "weaponTrigger":
            continue
        raw = s.get(k)
        vals = raw if isinstance(raw, list) else [raw]
        for x in vals:
            v = getattr(x, "value", x)
            if v:
                trigs.append(str(v))
    bullets = sum(wb.get(x, 0) for x in trigs)
    warnings = []
    if bullets > 0 and cap < bullets:
        warnings.append("本组弹药架合计 %d < 总弹量 %d：超出的 %d 发不会装填——点「按总弹量同步本车弹药架」"
                        "重分配（或改「总弹量」自动同步）" % (cap, bullets, bullets - cap))
    elif bullets > 0 and cap > bullets:
        warnings.append("本组弹药架合计 %d > 总弹量 %d：战局按总弹量封顶（多余容量空着）"
                        % (cap, bullets))
    svc.pkg.aces.put(rel, t)
    out = {"blk": rel, "stow": stow, "group": grp, "slot": slot,
           "old": int(oldc) if isinstance(oldc, (int, float)) and not isinstance(oldc, bool) else oldc,
           "count": count, "capacity": cap, "bullets": bullets, "effectsSynced": eff_n}
    if warnings:
        out["warnings"] = warnings
    return out
