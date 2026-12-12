# -*- coding: utf-8 -*-
"""kind 域：ammo（26 个）—— 从 server.py 的 Store._kind_* 机械搬出。

由 tools/split_backend.py 生成（阶段 B），勿手改。重新生成：
    python tools/split_backend.py --phase B --domain ammo
"""
from ..registry import register_kind
from ..services import for_kind
from ..core import (
    LO_DENSITY_STANDARD, LO_D_MAX_MM, LO_D_MIN_MM, LO_LD_MAX, LO_LD_MIN, LO_MATERIAL_DENSITY,
    LO_SPEED_MAX, LO_SPEED_MIN, LO_WL_MAX, LO_WL_MIN, Name, W, _cache_drop,
    _normalize_ammo_mod_entry, note, re,
)


@register_kind('ammo_count', groups=('ammo',), needs=('ammo', 'pkg', 'unit'))
def ammo_count(store, ch):
    """char:wpcost 的 ammoCount / maxCount —— 决定“带多少发”。"""
    svc = for_kind(store, ('ammo', 'pkg', 'unit'), 'ammo_count')
    wkey = svc.unit.wpcost_key(ch["unit"]) or ch.get("wpcostKey")
    if not wkey:
        raise KeyError("wpcost 里没有这台载具")
    want = str(ch.get("mod") or "")
    wc = svc.pkg.char.load(W.WPC)
    u = W.first(wc, wkey)
    m = W.first(u, "modifications")
    e, used = None, None
    if isinstance(m, dict):
        # 弹链 id ≠ 改装键名（T-34 家族 28 台 / 67 条受影响）→ 先用 belt2keys 反查真实 modKey，
        # 再按 effects.additiveBulletMod 回指兜底。
        cands = [want] + [str(x) for x in
                          (svc.ammo.ammo_def_map()["belt2keys"].get(want) or [])]
        for k in cands:
            node = W.first(m, k) if k else None
            if isinstance(node, dict):
                e, used = node, k
                break
        if e is None:
            for k in m.keys():
                node = W.first(m, k)
                eff = W.first(node, "effects") if isinstance(node, dict) else None
                if isinstance(eff, dict) and \
                        str(W.gvt(eff, "additiveBulletMod") or "") == want:
                    e, used = node, str(k)
                    break
    if not isinstance(e, dict):
        raise KeyError(f"wpcost/{wkey}/modifications 里没有 {want}")
    if ch.get("ammoCount") not in (None, ""):
        W.set_int(e, "ammoCount", int(float(ch["ammoCount"])))
    if ch.get("maxCount") not in (None, ""):
        W.set_int(e, "maxCount", int(float(ch["maxCount"])))
    svc.pkg.char.put(W.WPC, wc)
    return {"wpcost": wkey, "mod": used, "requested": want}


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
        W.set_str(rn, "bulletName", new_id)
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


@register_kind('belt_mag', groups=('ammo',), needs=('ammo', 'catalog', 'effects', 'pkg'))
def belt_mag(store, ch):
    """弹夹长度（机枪/机炮都走这里，但**两类炮的容量字段不是同一个**）：

        * **有 bulletCount 的弹链**（机炮/火炮，如 155mm、GAU-8）：每发 `bulletCount` = 该弹位装几发，
          弹链容量 = 各发之和 → 写 `bulletCount`。
        * **没有 bulletCount 的弹链**（车载/航空机枪，如 7.62mm DT：子弹节点的 bulletCount 全是
          null）：引擎读的是 **炮/section 上的 `bulletsCartridge`**（一个弹匣/一条弹链装几发）。
          以前这里照样去写 `bulletCount`（**新建一个引擎不读的叶子**）→ 玩家把「弹巢容量」改到 300+，
          游戏里还是原来的 63/75 发（P1，网友反馈）。

        所以：**MG 型弹链把传入的 bulletCount 自动落到 bulletsCartridge**，并在返回里说明写了哪个字段
        （`field` / `note`），前端据此提示，避免"和改总备弹量一样白改"的错觉。
        孪生武器文件一起改。
        """
    svc = for_kind(store, ('ammo', 'catalog', 'effects', 'pkg'), 'belt_mag')
    rel, gun = svc.ammo.gun(ch["blk"])
    twins = svc.effects.twin_weapon_rels(rel)
    belt = svc.ammo.belt(gun, ch["belt"])
    bullets = belt["bullets"] or []
    mg_style = bool(bullets) and all(W.num_plain(W.gv(b, "bulletCount")) is None for b in bullets)
    wrote, field_written = [], None

    def _write_cartridge(node, val):
        W.set_int(node, "bulletsCartridge", int(float(val)))

    if ch.get("bulletCount") not in (None, ""):
        cnt = int(float(ch["bulletCount"]))
        if mg_style:
            # 机枪：容量在 gun（默认弹链）或 section 节点上
            _write_cartridge(belt["node"] if belt["kind"] == "section" else gun, cnt)
            field_written = "bulletsCartridge"
            wrote.append("bulletsCartridge=%d（机枪：弹匣/弹链长度）" % cnt)
        else:
            for bn in bullets:
                W.set_int(bn, "bulletCount", cnt)
            field_written = "bulletCount"
            wrote.append(f"bulletCount={ch['bulletCount']}×{len(bullets)}")
    if ch.get("bulletsCartridge") not in (None, ""):
        _write_cartridge(belt["node"] if belt["kind"] == "section" else gun,
                         ch["bulletsCartridge"])
        field_written = field_written or "bulletsCartridge"
        wrote.append(f"bulletsCartridge={ch['bulletsCartridge']}")
    if ch.get("bullets") not in (None, "") and ch.get("unit") is None:
        # 炮/枪顶层总备弹（不传 unit 时只改文件，不动载具携弹量）
        W.set_int(gun, "bullets", int(float(ch["bullets"])))
        wrote.append(f"bullets={ch['bullets']}")
    svc.pkg.aces.put(rel, gun)
    # ② 游戏内「这条弹链每种弹几发」读的是 wpcost 的 ammoCount/maxCount：
    #   只改炮文件的弹链弹数 → 进游戏看不到变化（用户报的"改完弹链不显示"）。
    #   前端带 unit + syncWpcost 时，把新数量同步进本车 wpcost 对应弹种条目。
    _wsync = None
    if ch.get("unit") and ch.get("syncWpcost") is not False:
        _cnt = ch.get("bulletCount")
        if _cnt in (None, ""):
            _cnt = ch.get("bulletsCartridge")
        if _cnt not in (None, ""):
            _wsync = svc.catalog.sync_belt_ammo_count(ch["unit"], belt["id"], int(float(_cnt)))
            if isinstance(_wsync, dict) and _wsync.get("ok"):
                wrote.append("wpcost ammoCount 已同步（%d 项）" % _wsync.get("updated", 0))

    def _mirror(t, _p):
        tb = next((b for b in W.gun_belts(t) if b["id"] == ch["belt"]), None)
        if tb is None:
            return None
        tbl = tb["bullets"] or []
        tmg = bool(tbl) and all(W.num_plain(W.gv(b, "bulletCount")) is None for b in tbl)
        if ch.get("bulletCount") not in (None, ""):
            if tmg:
                W.set_int(tb["node"] if tb["kind"] == "section" else t,
                          "bulletsCartridge", int(float(ch["bulletCount"])))
            else:
                for bn in tbl:
                    W.set_int(bn, "bulletCount", int(float(ch["bulletCount"])))
        if ch.get("bulletsCartridge") not in (None, ""):
            W.set_int(tb["node"] if tb["kind"] == "section" else t,
                      "bulletsCartridge", int(float(ch["bulletsCartridge"])))
        if ch.get("bullets") not in (None, "") and ch.get("unit") is None:
            W.set_int(t, "bullets", int(float(ch["bullets"])))
        return True

    tw = svc.effects.mirror_weapon_edit(twins, _mirror, None, "belt_mag")
    out = {"blk": rel, "belt": belt["id"], "wrote": wrote,
           "field": field_written, "mgStyle": mg_style}
    if mg_style and field_written == "bulletsCartridge":
        out["note"] = ("机枪没有单发 bulletCount：弹匣长度写在 bulletsCartridge 上"
                           "（总备弹在炮顶层 bullets / 载具 commonWeapons/Weapon/bullets）")
    if tw:
        out["twins"] = tw
    return out


@register_kind('belt_remove', groups=('ammo',), needs=('ammo', 'effects', 'pkg'))
def belt_remove(store, ch):
    """删除一条**具名 section 弹链**（炮文件顶层 key）。v3.8.2 之前只有 new_belt、没有删。

        护栏（与 bullet_remove 同一套思路）：
          * `<default>` 是顶层 `bullet` 列表的虚拟 id，删它 = 清空主弹种 → 直接拒；
          * 原厂弹链默认不删：炮文件多车共用，删一条所有用这门炮的车都会少一条；
            只允许删工具造的 `*_user` 名字，或显式 `allowBuiltin=true`；
          * wpcost 里的登记**不在这里动**（删它属于「改装表」操作，走 ammo_unlock off / 移除此炮弹），
            返回里给一句 note 提示。
        payload: {blk, belt, allowBuiltin?(bool)}
        """
    svc = for_kind(store, ('ammo', 'effects', 'pkg'), 'belt_remove')
    rel, gun = svc.ammo.gun(ch["blk"])
    name = str(ch.get("belt") or "").strip()
    if not name or name == "<default>":
        raise KeyError("不能删除 <default> 弹链（它只是炮文件顶层 bullet 列表）")
    belt = svc.ammo.belt(gun, name)
    if belt.get("kind") != "section":
        raise KeyError("只能删除具名 section 弹链：%s" % name)
    low = name.lower()
    tool_made = bool(re.search(r"_user\d*$", low)) or "_user_" in low
    if not tool_made and not ch.get("allowBuiltin"):
        raise ValueError(
            "「%s」看起来是原厂弹链，默认不允许删除（炮文件多车共用，删了所有同炮的车都会少这条）。"
                "只删本工具建的 *_user 弹链；确实要删原厂弹链请显式传 allowBuiltin=true。" % name)
    gun.pop(Name.of(name), None)
    svc.pkg.aces.put(rel, gun)

    def _mirror(t, _p):
        if W.first(t, name) is None:
            return None
        t.pop(Name.of(name), None)
        return True

    tw = svc.effects.mirror_weapon_edit(svc.effects.twin_weapon_rels(rel), _mirror, None, "belt_remove")
    out = {"blk": rel, "belt": name, "removed": True,
           "note": "已从炮文件删掉这条弹链；wpcost 里的登记仍在（要清掉请到弹药页用「移除此炮弹」）"}
    if tw:
        out["twins"] = tw
    return out


@register_kind('new_belt', groups=('ammo',), needs=('ammo', 'effects', 'pkg'))
def new_belt(store, ch):
    """新建一条弹链：复制源弹链的 section，按指定顺序重建 bullet 列表。

        payload: {blk, name, source?, order:[{bullet:<bulletType或bulletName>, count:N}], isBulletBelt?}
        弹链的本质就是「按顺序发射预定的单发炮弹」，所以只需复制弹种节点、改 bulletCount。
        """
    svc = for_kind(store, ('ammo', 'effects', 'pkg'), 'new_belt')
    rel, gun = svc.ammo.gun(ch["blk"])
    name = str(ch.get("name") or "").strip()
    if not name:
        raise KeyError("缺弹链名")
    # 工具建的弹链统一带 _user 后缀：① 前端删除按钮只对 *_user 弹链显示；
    # ② belt_remove 只允许删工具建的弹链（共享炮文件被多车共用，原厂弹链不能乱删）。
    # 用户没写后缀时自动补，并在返回体里标 autoSuffix（前端提示实际名字）。
    _auto_suffix = False
    if not re.search(r"_user\d*$", name.lower()):
        name = name + "_user"
        _auto_suffix = True
    belts = W.gun_belts(gun)
    if not belts:
        raise KeyError("这把炮没有弹链")
    src_belt = next((b for b in belts if b["id"] == ch.get("source")), None)
    # <default> 是顶层 bullet 的虚拟弹链，没有同名 section 可复制；一律回退到第一条具名 section。
    if src_belt is None or src_belt.get("kind") == "default":
        src_belt = next((b for b in belts if b.get("kind") == "section"), None)
    if src_belt is None:
        raise KeyError("这把炮没有具名 section 可作为源弹链（<default> 只是顶层 bullet，不能直接复制）")
    snode = src_belt.get("node")
    if not isinstance(snode, dict):
        raise KeyError(f"找不到源弹链 {src_belt['id']}")
    by_type = {}
    for b in belts:
        for bn in b["bullets"]:
            if not isinstance(bn, dict):
                continue
            for kk in (W.gvt(bn, "bulletName"), W.gvt(bn, "bulletType")):
                if kk:
                    by_type.setdefault(str(kk), bn)
    out = []
    for item in (ch.get("order") or []):
        key = str(item.get("bullet") or "")
        cnt = int(item.get("count") or 1)
        src_bullet = by_type.get(key)
        if src_bullet is None:
            continue
        bn = W.copy.deepcopy(src_bullet)
        W.set_int(bn, "bulletCount", max(1, cnt))
        out.append(bn)
    if not out:
        raise KeyError("没有可用的弹种（order 里的 bullet 必须匹配已有弹种）")
    newnode = W.copy.deepcopy(snode)
    try:
        newnode[Name.of("bullet")] = out
    except Exception:
        snode_keys = list(newnode.keys())
        raise KeyError(f"弹链结构异常（{snode_keys}）")
    gun[Name.of(name)] = [newnode]
    if ch.get("isBulletBelt") is not None:
        W.set_bool(gun, "isBulletBelt", bool(ch["isBulletBelt"]))
    svc.pkg.aces.put(rel, gun)
    # 登记进本车 wpcost：没有这条登记，游戏里这条弹链的弹种**解析不到**
    # （表现就是装完机进游戏看到「滚木」/占位图标）。前端一直传 register/label，以前后端没读。
    _wreg = None
    if ch.get("register") is not False and ch.get("unit"):
        try:
            _src_mod = str(src_belt.get("id") or "")
            if not _src_mod:
                _src_mod = next((str(W.gvt(bn, "bulletName") or "") for bn in out
                                 if W.gvt(bn, "bulletName")), "")
            _wreg = svc.ammo.register_ammo(ch["unit"], _src_mod, name,
                                        str(ch.get("label") or name), None, 0)
        except Exception as _re:
            _wreg = {"ok": False, "error": str(_re)[:200]}

    def _mirror(t, _p):
        if W.first(t, name) is not None:
            return None
        tbelts = W.gun_belts(t)
        if not tbelts:
            return None
        tsrc = next((b for b in tbelts if b["id"] == src_belt["id"]), None)
        if tsrc is None or tsrc.get("kind") == "default":
            tsrc = next((b for b in tbelts if b.get("kind") == "section"), None)
        if tsrc is None:
            return None
        tsnode = tsrc.get("node")
        if not isinstance(tsnode, dict):
            return None
        tby = {}
        for b in tbelts:
            for bn in b["bullets"]:
                if not isinstance(bn, dict):
                    continue
                for kk in (W.gvt(bn, "bulletName"), W.gvt(bn, "bulletType")):
                    if kk:
                        tby.setdefault(str(kk), bn)
        tput = []
        for item in (ch.get("order") or []):
            sb = tby.get(str(item.get("bullet") or ""))
            if sb is None:
                continue
            nb2 = W.copy.deepcopy(sb)
            W.set_int(nb2, "bulletCount", max(1, int(item.get("count") or 1)))
            tput.append(nb2)
        if not tput:
            return None
        tnode = W.copy.deepcopy(tsnode)
        tnode[Name.of("bullet")] = tput
        t[Name.of(name)] = [tnode]
        if ch.get("isBulletBelt") is not None:
            W.set_bool(t, "isBulletBelt", bool(ch["isBulletBelt"]))
        return True

    tw = svc.effects.mirror_weapon_edit(svc.effects.twin_weapon_rels(rel), _mirror, None, "new_belt")
    _out = {"blk": rel, "name": name, "bullets": len(out), "source": src_belt["id"],
            "autoSuffix": _auto_suffix, "twins": tw}
    if _wreg is not None:
        _out["wpcostRegister"] = _wreg
    return _out
    # 登记进游戏改装表（否则游戏里看不到这条弹链）
    reg, warn = None, None
    want_reg = ch.get("register")
    if want_reg is None:
        want_reg = bool(ch.get("unit"))
    if want_reg and ch.get("unit"):
        try:
            reg = svc.ammo.register_ammo(ch["unit"], src_belt["id"], name,
                                      ch.get("label") or name)
        except Exception as e:
            warn = ("弹链已写进炮文件，但没能登记进游戏改装表（%s）—— 游戏内可能看不到这条弹链；"
                        "可到「弹药」页用「弹种解锁」手动加入。" % (e,))
    elif not want_reg:
        warn = "弹链只写进了炮文件，没有登记 wpcost —— 游戏内弹药列表里不会出现它。"
    out = {"blk": rel, "belt": name, "bullets": len(out),
           "order": [str(i.get("bullet")) for i in (ch.get("order") or [])]}
    if tw:
        out["twins"] = tw
    if reg:
        out["register"] = reg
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
            W.set_int(gun, f, int(float(ch[f])))
    # 弹夹/机炮化开关：isBulletBelt=true 表示按弹链连续供弹（88mm 也能改成"机炮弹链"）
    if ch.get("isBulletBelt") is not None:
        W.set_bool(gun, "isBulletBelt", bool(ch["isBulletBelt"]))
    svc.pkg.aces.put(rel, gun)

    def _mirror(t, _p):
        for f in ("bullets", "bulletsCartridge", "bulletsCluster"):
            if ch.get(f) not in (None, ""):
                W.set_int(t, f, int(float(ch[f])))
        if ch.get("isBulletBelt") is not None:
            W.set_bool(t, "isBulletBelt", bool(ch["isBulletBelt"]))
        return True

    tw = svc.effects.mirror_weapon_edit(twins, _mirror, None, "weapon_mag")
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
    out = {"blk": rel, "vehicle": vin}
    if tw:
        out["twins"] = tw
    return out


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
        W.set_int(e, "weaponmask", int(float(ch["weaponmask"])))
    sw = W.first(e, "sum_weapons")
    if isinstance(sw, dict) and ch.get("sum_weapons"):
        for gun_key, val in ch["sum_weapons"].items():
            if W.first(sw, gun_key) is not None:
                W.set_int(sw, gun_key, int(float(val)))
    svc.pkg.char.put(W.WPC, wc)
    return {"wpcost": wkey, "preset": ch["preset"]}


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
    W.set_str(nb, "bulletName", new_id)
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
        W.set_str(nb, "bulletType", _want_bt)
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
        W.set_int(nb, "bulletCount", int(float(ch["bulletCount"])))
    shat = ch.get("shatter") or {}
    if shat.get("countPortion") not in (None, "") or shat.get("useRealShatters") is not None:
        dmg, _p = W._damage_root(nb)
        sh = W.first(dmg, "shatter") if dmg is not None else None
        if isinstance(sh, dict):
            if shat.get("countPortion") not in (None, ""):
                W.set_float(sh, "countPortion", float(shat["countPortion"]))
            if shat.get("useRealShatters") is not None:
                W.set_bool(sh, "useRealShatters", bool(shat["useRealShatters"]))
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
                    W.set_float(bn, "explosiveMass", float(cur) * f_expl)
                    n += 1
            if f_mass != 1:
                cur = W.gv(bn, "mass")
                if cur is not None:
                    W.set_float(bn, "mass", float(cur) * f_mass)
            if f_cp != 1:
                dmg, _p = W._damage_root(bn)
                sh = W.first(dmg, "shatter") if dmg is not None else None
                if isinstance(sh, dict):
                    cur = W.gv(sh, "countPortion")
                    if cur is not None:
                        W.set_float(sh, "countPortion", float(cur) * f_cp)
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
                        W.set_float(bn, "explosiveMass", float(cur) * f_expl)
                        hit += 1
                if f_mass != 1:
                    cur = W.gv(bn, "mass")
                    if cur is not None:
                        W.set_float(bn, "mass", float(cur) * f_mass)
                if f_cp != 1:
                    dmg, _q = W._damage_root(bn)
                    sh = W.first(dmg, "shatter") if dmg is not None else None
                    if isinstance(sh, dict):
                        cur = W.gv(sh, "countPortion")
                        if cur is not None:
                            W.set_float(sh, "countPortion", float(cur) * f_cp)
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
                W.set_int(bn, "bulletCount", int(float(ch["bulletCount"])))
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
        W.set_str(nb, "bulletName", new_id)
        if ch.get("bulletCount") not in (None, ""):
            W.set_int(nb, "bulletCount", int(float(ch["bulletCount"])))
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
                    W.set_int(bn2, "bulletCount", int(float(ch["bulletCount"])))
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
        W.set_str(nb2, "bulletName", new_id)
        if ch.get("bulletCount") not in (None, ""):
            W.set_int(nb2, "bulletCount", int(float(ch["bulletCount"])))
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


@register_kind('vehicle_bullets', groups=('ammo',), needs=('effects', 'pkg', 'unit'))
def vehicle_bullets(store, ch):
    r"""坦克/舰船「总弹量（携弹量）」：写载具 blk `commonWeapons/Weapon[*]/bullets`。

        游戏读载具 blk 的 bullets；但 `modifications/*/effects/commonWeapons/Weapon[*]/bullets`
        （如虎王 tank_smoke_screen_system_mod=70）会在改装件启用时覆盖它。
        这里走通用引擎：写顶层 + 同步所有命中的 effects 覆写（dropOverrides=True 时删除覆写）。
        """
    svc = for_kind(store, ('effects', 'pkg', 'unit'), 'vehicle_bullets')
    if ch.get("bullets") in (None, ""):
        raise KeyError("缺 bullets（总弹量）")
    n = int(float(ch["bullets"]))
    if n < 1 or n > 100000:
        raise KeyError("总弹量不合法（1~100000）：%s" % (ch["bullets"],))
    want_blk = str(ch.get("blk") or "").replace("\\", "/").lower()
    want_trig = str(ch.get("trigger") or "")
    rel, t = svc.unit.tree(ch["unit"])
    cw = W.first(t, "commonWeapons")
    if not isinstance(cw, dict):
        raise KeyError("该载具没有 commonWeapons（不是坦克/舰船？飞机请用「武器挂载」页的携弹量）")
    targets = []
    for w in W.all_of(cw, "Weapon"):
        if not isinstance(w, dict) or W.gv(w, "bullets") is None:
            continue
        wb = str(W.gvt(w, "blk") or "").replace("\\", "/").lower()
        trig = str(W.gvt(w, "trigger") or "")
        if want_blk:
            if wb != want_blk:
                continue
        elif want_trig and trig != want_trig:
            continue
        targets.append((wb, trig))
    if not targets:
        raise KeyError("commonWeapons 里没有匹配的 Weapon 条目（blk=%s trigger=%s）"
                       % (ch.get("blk") or "-", want_trig or "-"))
    drop = bool(ch.get("dropOverrides"))
    wrote, triggers = [], []
    for wb, trig in targets:
        path = "commonWeapons/Weapon{blk=%s}/bullets" % wb
        wrote += svc.effects.write_with_effects(t, path, n, drop=drop)
        triggers.append(trig or wb)
    svc.pkg.aces.put(rel, t)
    # P2-2 反向互校：总携弹 < 首发弹架总数 → 战局会按 bullets 截断
    warnings = []
    st = W.first(t, "ammoStowages")
    if isinstance(st, dict):
        for sk in st.keys():
            sv = W.first(st, str(sk))
            trig = W.gvt(sv, "weaponTrigger")
            if trig and want_trig and trig != want_trig:
                continue
            grp = W.first(sv, "shells")
            if isinstance(grp, dict) and W.gv(grp, "firstStage"):
                ready = sum(int(W.gv(W.first(grp, str(pk)), "count") or 0)
                            for pk in grp.keys()
                            if str(pk) not in ("firstStage", "index", "autoLoad",
                                               "autoloader", "fireEvent",
                                               "explosionEvent", "wreckedPartId")
                            and isinstance(W.first(grp, str(pk)), dict))
                if ready > n:
                    warnings.append("首发弹架 %d 发 > 新总弹量 %d：战局按总弹量封顶，"
                                        "可同时把「待发弹药数」降到 ≤ %d" % (ready, n, n))
    out = {"blk": rel, "bullets": n, "mounts": len(targets),
           "triggers": triggers, "wrote": wrote,
           "overridesSynced": [x for x in wrote if x.startswith("effects/")],
           "dropOverrides": drop}
    if warnings:
        out["warnings"] = warnings
    return out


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
            W.set_int(e, field, oval)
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
    g = W.first(s, grp) if isinstance(s, dict) else None
    if not isinstance(g, dict):
        raise KeyError("该车没有弹药架 %s/%s" % (stow, grp))
    skip = ("firstStage", "index", "autoLoad", "autoloader",
            "fireEvent", "explosionEvent", "wreckedPartId")
    slots = [str(pk) for pk in g.keys()
             if str(pk) not in skip and isinstance(W.first(g, str(pk)), dict)]
    if not slots:
        raise KeyError("该弹药架没有可写的格子")
    n = len(slots)
    if total < n:
        raise KeyError("不能少于格数 %d（只能增不能减，删格会破坏伤害模型）" % n)
    if total > 200000:
        raise KeyError("数值过大（上限 200000）")
    q, r = divmod(total, n)
    for i, pk in enumerate(slots):
        W.set_int(W.first(g, pk), "count", q + (1 if i < r else 0))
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
    if isinstance(bullets_eff, (int, float)) and total > bullets_eff:
        if ch.get("clampBullets"):
            svc.effects.write_with_effects(t, "commonWeapons/Weapon{blk=%s}/bullets" % gunblk,
                                    int(total))
            clamped = True
        else:
            warnings.append("待发/弹匣总数 %d > 总携弹量 %d：战局仍按 bullets 封顶，"
                                "建议同时把「总弹量」改到 ≥ %d（或传 clampBullets=true 自动同步）"
                            % (total, int(bullets_eff), total))
    svc.pkg.aces.put(rel, t)
    out = {"blk": rel, "stow": stow, "group": grp, "slots": n, "total": total,
           "bulletsEffective": bullets_eff, "clampedBullets": clamped}
    if warnings:
        out["warnings"] = warnings
    return out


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
        W.set_str(kin, "lanzOdermattMaterial", mat)
        wrote.append(f"material={mat}")
        has_bhn = W.first(kin, "lanzOdermattBrinellHardnessNumber") is not None
        # 钢杆才写布氏硬度（全库 9 条 steel 全部 BHN=500；钨/铀杆不该有该字段）
        if mat == "steel" and not has_bhn:
            W.set_float(kin, "lanzOdermattBrinellHardnessNumber", 500.0)
            wrote.append("brinell=500")
        elif mat != "steel" and has_bhn:
            # 从钢切回钨/铀：把钢杆专用的 BHN 删掉，避免留下「钨杆带 BHN」的不自洽数据
            kin.pop(Name.of("lanzOdermattBrinellHardnessNumber"), None)
            wrote.append("brinell=removed")
    if rho is not None and rho_changed:
        W.set_float(kin, "lanzOdermattDensity", rho)
        wrote.append(f"density={rho:g}")
    if L is not None and (not isinstance(cur_L, (int, float)) or abs(L - float(cur_L)) > 1e-6):
        W.set_float(kin, "lanzOdermattWorkingLength", L)
        wrote.append(f"workingLength={L:g}")
    if Dmm is not None and (cur_Dmm is None or abs(Dmm - cur_Dmm) > 1e-6):
        Dm = Dmm / 1000.0
        W.set_float(bn, "damageCaliber", Dm)
        W.set_float(bn, "ballisticCaliber", Dm)      # 钢针上两者恒等，不同步会让弹道口径对不上
        wrote.append(f"damageCaliber={Dmm:g}mm")
    if v is not None and (not isinstance(cur_v, (int, float)) or abs(v - float(cur_v)) > 1e-6):
        W.set_float(bn, "speed", v)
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
                    W.set_str(tkin, "lanzOdermattMaterial", mat)
                    hit += 1
                elif w.startswith("brinell=500"):
                    W.set_float(tkin, "lanzOdermattBrinellHardnessNumber", 500.0)
                    hit += 1
                elif w.startswith("brinell=removed"):
                    tkin.pop(Name.of("lanzOdermattBrinellHardnessNumber"), None)
                    hit += 1
                elif w.startswith("density="):
                    W.set_float(tkin, "lanzOdermattDensity", rho)
                    hit += 1
                elif w.startswith("workingLength="):
                    W.set_float(tkin, "lanzOdermattWorkingLength", L)
                    hit += 1
                elif w.startswith("damageCaliber="):
                    W.set_float(tbn, "damageCaliber", Dmm / 1000.0)
                    W.set_float(tbn, "ballisticCaliber", Dmm / 1000.0)
                    hit += 1
                elif w.startswith("speed="):
                    W.set_float(tbn, "speed", v)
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
    """改制导方式（整体结构转换）：线控(saclos)↔激光(laser)/光学(optical)/雷达(radar)。
        玩家实测教训：只改 guidanceType 字符串、不动 guidance 结构 → 游戏拿不到对应 seeker
        → 无法锁定 → 拒绝发射。所以这里保留 guidance 顶层标量、删旧结构块、从母体深拷贝
        新结构块、改 guidanceType。带 <name>_default 副本镜像。"""
    svc = for_kind(store, ('ammo', 'catalog', 'effects', 'pkg'), 'guidance_convert')
    rel, gun = svc.ammo.gun(ch["blk"])
    twins = svc.effects.twin_weapon_rels(rel)
    rnode = W.rocket_of(gun)
    if rnode is None:
        raise KeyError(f"{ch['blk']} 没有 rocket 块（不是导弹/火箭）")
    target = str(ch.get("to") or ch.get("guidanceType") or "").strip()
    if not target:
        raise KeyError("缺少目标制导方式 to（saclos/laser/optical/radar）")
    svc.catalog.ensure_guidance_donors()
    d = svc.catalog.guidance_donors.get(target) or {}
    donor_gd = d.get("guidance")
    if not isinstance(donor_gd, dict):
        raise KeyError(f"制导类型 {target} 缺母体结构：{d.get('error') or '未知'}（只支持 saclos/laser/optical/radar）")
    wrote = W.guidance_convert(rnode, target, donor_gd)
    svc.pkg.aces.put(rel, gun)
    tw = svc.effects.mirror_weapon_edit(
        twins,
        lambda t, _p: (W.guidance_convert(W.rocket_of(t), target, donor_gd)
                       if W.rocket_of(t) is not None else None),
        None, "guidance_convert")
    out = {"blk": rel, "wrote": wrote, "guidanceType": target}
    if tw:
        out["twins"] = tw
    if target == "laser":
        out["warning"] = ("激光制导必须搭配载具的激光指示器/照射吊舱，否则无法锁定、"
                              "导弹打不出去；请确认载具有激光指示能力。")
    return out
