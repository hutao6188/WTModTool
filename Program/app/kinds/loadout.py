# -*- coding: utf-8 -*-
"""kind 域：loadout（12 个）—— 从 server.py 的 Store._kind_* 机械搬出。

由 tools/split_backend.py 生成（阶段 B），勿手改。重新生成：
    python tools/split_backend.py --phase B --domain loadout
"""
from ..registry import register_kind
from ..services import for_kind
from ..core import (
    Int, Name, PRESET_IMAGE, W, _PRESET_STRIP, _ammo_key_from_blk, _preset_ammo_masks,
    _preset_base_mask, _preset_blk_dir, _preset_default_group, _preset_empty_tree,
    _preset_entries, _preset_entry_by_name, _preset_is_group, _preset_mask_of,
    _preset_new_sum_weapons, _preset_new_weapon, _preset_slot_valid, _preset_validate_name,
    _preset_weapon_match, _preset_weapon_template, copy, note, wpcost_weapon_key,
)


@register_kind('hardpoint_add_ammo', groups=('ammo',), needs=('ammo', 'catalog', 'effects', 'pkg', 'unit'))
def hardpoint_add_ammo(store, ch):
    """给挂点新增可挂弹药：复制已有武器 blk → 改名 → 挂到挂点。

        三步（全部只进内存，装机才落盘；rule：新块必须 deepcopy 真实节点）：
          a) aces：deepcopy 源武器文件整棵 blk 树 → rocket 块 bulletName 改名 → 存成
             新成员 <同目录>/<newId>.blk。
          b) aces：机体 blk 的挂点追加新预设（deepcopy 该 slot 现有 WeaponPreset，
             把其中 Weapon.blk 换成新文件、改预设名）。WeaponSlots 格式按 slotIndex，
             旧格式 weapon_presets 按 preset。
          c) char：wpcost/<unit>/weapons 加 <newId> 条目（deepcopy 源武器的
             isWeaponForCustomSlot 条目）+ custom_presets/slot[index] 追加新预设映射。
        """
    svc = for_kind(store, ('ammo', 'catalog', 'effects', 'pkg', 'unit'), 'hardpoint_add_ammo')
    unit = ch["unit"]
    src_blk = ch["blk"]
    new_id = ch["newId"]
    slot_index = ch.get("slotIndex")
    if not src_blk or not new_id:
        raise KeyError("缺 blk / newId")
    src_rel = svc.pkg.aces.resolve(src_blk)
    if not src_rel:
        raise KeyError(f"源武器不存在：{src_blk}")
    # ---- a) 复制武器文件（只建树；校验通过才登记 → 失败不留半成品）
    src_tree = svc.pkg.aces.load(src_rel)
    base_rel = src_rel.rsplit("/", 1)[0]
    new_rel = base_rel + "/" + new_id + ".blk"
    if svc.pkg.aces.resolve(new_rel):
        # 同一种弹药加多次时自动换名（_user → _user2 → _user3…），别报错打断操作
        _base = new_id
        _n = 2
        while svc.pkg.aces.resolve(base_rel + "/" + f"{_base}{_n}" + ".blk"):
            _n += 1
        new_id = f"{_base}{_n}"
        new_rel = base_rel + "/" + new_id + ".blk"
    nt = W.copy.deepcopy(src_tree)
    rn = W.rocket_of(nt)
    if rn is not None:
        W.set_str(rn, "bulletName", new_id)
    # 源武器的挂载 trigger（导弹 aam / 空地 atgm / 火箭 rockets / 炸弹 bombs …）
    # 容器按它引用的弹药递归。挂载 Weapon 块的 trigger 必须匹配，否则游戏不识别。
    trig = W.weapon_trigger(src_tree, src_rel)
    is_container = W.weapon_category(src_tree, src_rel) == "container"
    if is_container:
        cref = W.gvt(src_tree, "blk") or ""
        if cref:
            try:
                cref_tree = svc.pkg.aces.load(svc.pkg.aces.resolve(cref))
                trig = W.weapon_trigger(cref_tree, cref)
            except Exception:
                pass
    # 复合挂架（container）一次挂载 = 容器里 N 枚子炸弹/子导弹。
    # 单体弹药 sub_count=1；容器的子发数读容器 blk 顶层的 bullets（uk_spear_paveway_iv_x2 → 2）。
    sub_count = 1
    if is_container:
        _cb = W.num_plain(W.gv(src_tree, "bullets"))
        if _cb:
            sub_count = max(1, int(_cb))
    # ---- b) 挂到机体挂点（在 unit 树的深拷贝上改；全部自检通过才 put）
    urel, _utree = svc.unit.tree(unit)   # 找不到机体 blk 就明确报错（别让 load(None) 抛文件错误）
    tree = W.copy.deepcopy(_utree)
    attached = None
    mount_count = 1                  # 该预设里新弹药挂几发（旧格式分支按 Weapon 节点数覆盖）
    preset_rel = None                # 旧格式：新建的 preset 文件（weaponPresets/<id>.blk）
    new_preset_tree = None
    weapon_holders = []              # 待写前自检的「含 Weapon 列表」节点
    ws = W.first(tree, "WeaponSlots")
    if slot_index is not None and isinstance(ws, dict):
        for slot in W.all_of(ws, "WeaponSlot"):
            if not isinstance(slot, dict):
                continue
            if W.num_plain(W.gv(slot, "index")) != slot_index:
                continue
            presets = W.all_of(slot, "WeaponPreset")
            if not presets or not isinstance(presets[0], dict):
                continue
            # 模板优先级：
            #  1) 已装着源弹药的那个预设（图标/改装件/挂点数量最准）；
            #  2) 复合挂架（container）→ 本挂点里已挂 container 的预设。挂架的 emitter
            #     是「挂架发射节点」（EF-2000 的 spear_launcher_002 / pylon_brimstone_002），
            #     与单体炸弹的 emitter（1000lb_mk_83_002）不是一回事；iconType 也是 ×N 组图标。
            #     照抄单体炸弹骨架会把挂架摆到炸弹节点上（错位/挂不上）。
            #  3) trigger 与本弹药一致的预设；
            #  4) 第一个预设。
            tmpl = None
            for pr in presets:
                if not isinstance(pr, dict):
                    continue
                for w in W.all_of(pr, "Weapon"):
                    if isinstance(w, dict) and W.gvt(w, "blk") == src_blk:
                        tmpl = pr
                        break
                if tmpl is not None:
                    break
            if tmpl is None and is_container:
                tmpl_fallback = None
                for pr in presets:
                    if not isinstance(pr, dict):
                        continue
                    for w in W.all_of(pr, "Weapon"):
                        if not isinstance(w, dict):
                            continue
                        wb = (W.gvt(w, "blk") or "").strip()
                        if not wb or wb == src_blk:
                            continue
                        try:
                            wt = svc.pkg.aces.load(svc.pkg.aces.resolve(wb))
                        except Exception:
                            continue
                        if W.weapon_category(wt, wb) != "container":
                            continue
                        if tmpl_fallback is None:
                            tmpl_fallback = pr
                        if (W.gvt(w, "trigger") or "") == trig:
                            tmpl = pr
                            break
                    if tmpl is not None:
                        break
                if tmpl is None:
                    tmpl = tmpl_fallback
            if tmpl is None:
                # 按武器类别判断 emitter 是否合适：导弹/炸弹→pylon/rail 挂架；火箭→pod；副油箱→drop_tank。
                def _emit_fits(w):
                    em = (W.gvt(w, "emitter") or "").lower()
                    if not em:
                        return False
                    if trig in ("aam", "atgm", "bombs", "guided bombs"):
                        return ("pylon" in em or "rail" in em or "lgb" in em
                                or "launcher" in em or "rack" in em or "hardpoint" in em)
                    if trig == "rockets":
                        return "pod" in em
                    if trig == "fuel tanks":
                        return "drop_tank" in em
                    return True
                # 模板优先级：①trigger 一致且 emitter 合适 → ②emitter 合适（先救 emitter，
                # 别让 AAM 落到火箭巢/副油箱节点）→ ③trigger 一致 → ④第一个预设。
                def _pick(match_trig, match_emit):
                    for pr in presets:
                        if not isinstance(pr, dict):
                            continue
                        for w in W.all_of(pr, "Weapon"):
                            if not isinstance(w, dict):
                                continue
                            ok_trig = ((W.gvt(w, "trigger") or "") == trig) if match_trig else True
                            ok_emit = _emit_fits(w) if match_emit else True
                            if ok_trig and ok_emit:
                                return pr
                    return None
                tmpl = _pick(True, True) or _pick(False, True) or _pick(True, False) or presets[0]
            new_preset = W.copy.deepcopy(tmpl)
            W.set_str(new_preset, "name", new_id)
            # 新挂载不能被改装件门槛挡住：模板可能带 reqModification（未研发→游戏里不显示）
            try:
                new_preset.pop(Name.of("reqModification"), None)
            except Exception:
                pass
            # 「＋弹药」= 挂 1 发新弹药到 1 个挂点。不能照抄模板的全部 Weapon
            # （否则把模板 4 枚炸弹全换成 4 发导弹）。只保留第一个 Weapon 作骨架。
            wnodes = [w for w in W.all_of(new_preset, "Weapon") if isinstance(w, dict)]
            if not wnodes:
                raise KeyError(f"模板预设 {W.gvt(tmpl,'name')} 没有 Weapon 节点")
            one = W.copy.deepcopy(wnodes[0])
            for _bad in ("slot", "preset"):
                try:
                    one.pop(Name.of(_bad), None)
                except Exception:
                    pass
            # 骨架必须带 emitter（模型上的挂点节点名）。模板若是 slot/preset 交叉引用，
            # 照抄会得到「有槽位、挂不上」的空挂载 → 换一个真挂点骨架；找不到就报错。
            if not (W.gvt(one, "emitter") or "").strip():
                alt = svc.ammo.slot_mount_weapon(slot, skip_blk=src_blk)
                if alt is not None:
                    one = alt
            if is_container:
                # 容器发数由容器 blk 顶层的 bullets 决定；单体炸弹模板会带 bullets=1，
                # 必须去掉，否则游戏按 1 发解析挂架（EF-2000 的 ×2/×3 挂架 Weapon 都不带 bullets）。
                try:
                    one.pop(Name.of("bullets"), None)
                except Exception:
                    pass
            W.set_str(one, "blk", new_rel)
            W.set_str(one, "trigger", trig)
            new_preset[Name.of("Weapon")] = [one]
            weapon_holders.append(new_preset)
            mount_count = 1
            cur = list(slot.get(Name.of("WeaponPreset")) or [])
            slot[Name.of("WeaponPreset")] = cur + [new_preset]
            attached = f"WeaponSlots[{slot_index}]"
            break
    if attached is None:
        wps = W.first(tree, "weapon_presets")
        if isinstance(wps, dict):
            # 旧格式：新建「挂载配置文件」weaponPresets/<newId>.blk（含 Weapon 块），
            # preset.blk 指向它。不能把 preset.blk 直接指向武器文件——
            # 武器文件（container/弹药）没有 Weapon 块，游戏会读成「无挂载」。
            tmpl_preset = None
            tmpl_weapon = None
            for p in W.all_of(wps, "preset"):
                if not isinstance(p, dict):
                    continue
                pb = W.gvt(p, "blk")
                if not pb:
                    continue
                try:
                    prel2 = svc.pkg.aces.resolve(pb)
                    if not prel2:
                        continue
                    ptree2 = svc.pkg.aces.load(prel2)
                    ws2 = W.all_of(ptree2, "Weapon")
                    if ws2 and isinstance(ws2[0], dict):
                        tmpl_preset = p
                        tmpl_weapon = W.copy.deepcopy(ws2[0])
                        break
                except Exception:
                    continue
            if tmpl_weapon is None:
                raise KeyError(f"{unit} 找不到可复制的 Weapon 模板 preset"
                                   "（该机没有可挂载的预设结构，不能挂弹药）")
            mount_count = 1
            # 旧格式（weapon_presets）的 Weapon 不能带 slot/preset（那是 WeaponSlots 专用），
            # 残留会让游戏解析成「无挂载」。
            for _bad in ("slot", "preset"):
                try:
                    tmpl_weapon.pop(Name.of(_bad), None)
                except Exception:
                    pass
            # 骨架必须是「真挂点」：带 emitter。像 il-2 这类单位的第一条预设是
            # Weapon{slot, preset} 交叉引用（没有 emitter），照抄 = 空挂载 → 换骨架。
            if not (W.gvt(tmpl_weapon, "emitter") or "").strip():
                alt = svc.ammo.old_mount_weapon(tree, src_blk)
                if alt is not None:
                    tmpl_weapon = alt
            # 改 Weapon：blk = 新武器文件、trigger = 源武器类别对应值；容器则 emitter = 容器第一个 emitter
            W.set_str(tmpl_weapon, "blk", new_rel)
            W.set_str(tmpl_weapon, "trigger", trig)
            # 旧格式 AAM/ATGM 预设的标准形态（external + separate）；缺了列表能显示但很难挂上
            if trig in ("aam", "atgm"):
                W.set_bool(tmpl_weapon, "external", True)
                W.set_bool(tmpl_weapon, "separate", True)
            try:
                nems = [W.gvt(e) for e in W.all_of(nt, "emitter")]
                if nems:
                    W.set_str(tmpl_weapon, "emitter", nems[0])
            except Exception:
                pass
            # 新配置文件只保留 Weapon（模板预设文件里的其它顶层键不能带过来，
            # 否则会把模板整机挂载也复制一份）
            preset_rel = "gamedata/flightmodels/weaponpresets/%s.blk" % new_id
            new_preset_tree = W.DictSection()
            new_preset_tree[Name.of("Weapon")] = [tmpl_weapon]
            weapon_holders.append(new_preset_tree)
            # 新 preset 条目**不能整条照抄模板**：模板的 weaponConfig 描述的是模板弹药
            # （工具/游戏两边都会按旧弹药解析 → 图标/数量错，严重时整条预设解析不出武器），
            # reqModification 还会把新挂载锁在无关改装件后面。这里重建 weaponConfig。
            preset_entry = W.copy.deepcopy(tmpl_preset)
            W.set_str(preset_entry, "name", new_id)
            W.set_str(preset_entry, "blk", preset_rel)
            try:
                preset_entry.pop(Name.of("reqModification"), None)
            except Exception:
                pass
            wc_node = W.first(preset_entry, "weaponConfig")
            if isinstance(wc_node, dict):
                for _k2 in list(wc_node.keys()):
                    del wc_node[_k2]
                cfg_w = W.DictSection()
                W.set_str(cfg_w, "blk", new_rel)
                W.set_float(cfg_w, "amountPerTier", 1.0)
                _icon = ""
                try:
                    _nnode = W.first(nt, "bomb")
                    if not isinstance(_nnode, dict):
                        _nnode = W.rocket_of(nt)
                    if isinstance(_nnode, dict):
                        _icon = str(W.gvt(_nnode, "iconType") or "")
                except Exception:
                    _icon = ""
                if _icon:
                    W.set_str(cfg_w, "iconType", _icon)
                wc_node[Name.of("Weapon")] = [cfg_w]
            cur = list(wps.get(Name.of("preset")) or [])
            wps[Name.of("preset")] = cur + [preset_entry]
            attached = "weapon_presets/%s" % new_id
    if attached is None:
        raise KeyError(f"{unit} 没有可追加的挂点结构（WeaponSlots / weapon_presets 都没有）")
    # ---- b2) 写前自检（引擎口径）：预设里必须有「blk 能解析 + 有挂点 emitter」的 Weapon。
    # 造出空预设 = 游戏里多一个空挂载；宁可明确报错也不写。
    svc.catalog.mount_selftest(weapon_holders, new_rel, unit)
    # ---- b3) 武器链完整性（弹体 + 模型 + emitter 在模型节点里）——断链直接拒绝写入
    svc.catalog.validate_weapon_chain(unit, nt, new_rel, weapon_holders, tree)
    # 自检通过才登记进内存（此后不再有会失败的步骤）
    svc.pkg.aces.put_new(new_rel, nt)
    if preset_rel:
        svc.pkg.aces.put_new(preset_rel, new_preset_tree)
    for _rel in ([new_rel] + ([preset_rel] if preset_rel else [])):
        if _rel not in svc.pkg.aces.paths():
            raise KeyError(f"挂载失败：新文件 {_rel} 未登记进归档成员表（引擎会读不到 → 空挂载）")
    svc.pkg.aces.put(urel, tree)
    # ---- c) wpcost
    wkey = svc.unit.wpcost_key(unit)
    if wkey:
        wc = svc.pkg.char.load(W.WPC)
        u = W.first(wc, wkey)
        ws2 = W.first(u, "weapons")
        if isinstance(ws2, dict):
            new_key = wpcost_weapon_key(new_rel)      # <目录>_<文件名>，游戏按它反查
            src_key = wpcost_weapon_key(src_rel)
            # 优先深拷贝「源弹药自己的」wpcost 条目（质量/伤害/mask/改装件才对得上）
            src_entry = W.first(ws2, src_key) if src_key != new_key else None
            if not isinstance(src_entry, dict):
                for k in ws2.keys():
                    e = W.first(ws2, k)
                    if isinstance(e, dict) and bool(W.gv(e, "isWeaponForCustomSlot")):
                        src_entry = e
                        break
            if not isinstance(src_entry, dict) and attached \
                    and str(attached).startswith("weapon_presets/"):
                # 旧格式单位找不到可抄的 isWeaponForCustomSlot 弹药条目时，补一个最小条目：
                # 这类条目会被 buildWeaponsList 跳过（不占挂载列表一行），只给整机预设的
                # sum_weapons 记账用；否则整机预设「有行无账目」，旧版工具的自检也要求它。
                _node, _ = svc.ammo.mount_ammo_node(new_rel)
                _mask, _bt = svc.ammo.weapon_kind_of(_node)
                src_entry = W.DictSection()
                W.set_bool(src_entry, "isWeaponForCustomSlot", True)
                W.set_int(src_entry, "weaponmask", int(_mask or 0))
                _mm = W.num_plain(W.gv(_node, "mass")) if isinstance(_node, dict) else None
                if _mm:
                    W.set_float(src_entry, "totalBombRocketMass", float(_mm))
                    W.set_int(src_entry, "totalBombCount", 1)
                _yy = W.num_plain(W.gv(_node, "explosiveMass")) if isinstance(_node, dict) else None
                if _yy:
                    W.set_int(src_entry, "weaponDamage", int(round(float(_yy) * 100)))
                if "aam" in _bt:
                    W.set_str(src_entry, "aamGuidanceType", "default")
            if isinstance(src_entry, dict) and W.first(ws2, new_key) is None:
                ws2[Name.of(new_key)] = [W.copy.deepcopy(src_entry)]
            # 关键修复：新条目的 weaponmask/引导类型必须按「新弹药」的真实类别重算，
            # 不能照抄源条目（源条目可能是炸弹 mask=8，会把导弹也标成炸弹）。
            ent = W.first(ws2, new_key)
            if isinstance(ent, dict):
                try:
                    node, _ = svc.ammo.mount_ammo_node(new_rel)   # 容器按引用解出真实弹药
                    mask, bt = svc.ammo.weapon_kind_of(node)
                    if mask:
                        W.set_int(ent, "weaponmask", int(mask))
                        if "aam" in bt and W.gvt(ent, "aamGuidanceType") is None:
                            W.set_str(ent, "aamGuidanceType", "default")
                    one_mass = W.num_plain(W.gv(node, "mass")) if isinstance(node, dict) else None
                    one_yield = W.num_plain(W.gv(node, "explosiveMass")) if isinstance(node, dict) else None
                    if one_mass:
                        # 复合挂架（container）一次挂 N 枚子炸弹 → 质量按子发数计
                        W.set_float(ent, "totalBombRocketMass",
                                    float(one_mass) * max(1, sub_count))
                    if is_container:
                        W.set_int(ent, "totalBombCount", int(max(1, sub_count)))
                    if one_yield:
                        W.set_int(ent, "weaponDamage", int(round(float(one_yield) * 100)))
                    # 新条目也别带改装件门槛；免费行不得带 maxCount/validIfBought
                    try:
                        ent.pop(Name.of("reqModification"), None)
                    except Exception:
                        pass
                    if (W.num_plain(W.gv(ent, "value")) or 0) <= 0:
                        for _bad in ("maxCount", "validIfBought"):
                            try:
                                ent.pop(Name.of(_bad), None)
                            except Exception:
                                pass
                except Exception:
                    pass
            # 新条目的「类别专属字段」校正：源条目可能是 ATGM/AAM（atgmVisibilityType /
            # aamGuidanceType），照抄到炸弹行会让 UI 按另一套规则解析；核弹补 totalNuclearYield。
            try:
                _n2, _ = svc.ammo.mount_ammo_node(new_rel)
                svc.effects.align_wpcost_ammo_fields(ent, nt, _n2)
            except Exception as _e2:
                note(f"wpcost 弹药字段校正失败（不影响挂载本身）：{_e2!r}")
            cp = W.first(ws2, "custom_presets")
            if isinstance(cp, dict) and slot_index is not None:
                for slot in W.all_of(cp, "slot"):
                    if not isinstance(slot, dict):
                        continue
                    if W.num_plain(W.gv(slot, "index")) != slot_index:
                        continue
                    subname = None
                    for k in slot.keys():
                        if str(k) != "index" and isinstance(W.first(slot, k), dict):
                            subname = str(k)
                            break
                    if subname:
                        nsub = W.copy.deepcopy(W.first(slot, subname))
                        for kk in list(nsub.keys()):
                            del nsub[kk]
                        # 数量 = 该预设里这个 ammoKey 的份数（= 挂了几发）
                        nsub[Name.of(new_key)] = [Int(max(1, mount_count))]
                        slot[Name.of(new_id)] = [nsub]
                    break
            # 旧格式单位（无 custom_presets）：游戏挂载列表来自 wpcost 的「整机预设」条目。
            # 注意：bf-109z 这类单位的整机预设**没有 sum_weapons 也有**，所以模板不能按
            # sum_weapons 找——取任意一个「非 custom」条目做骨架即可。
            if attached and str(attached).startswith("weapon_presets/") \
                    and W.first(ws2, new_id) is None:
                tmpl = None
                for k in ws2.keys():
                    e = W.first(ws2, k)
                    if not isinstance(e, dict):
                        continue
                    if bool(W.gv(e, "isWeaponForCustomSlot")):
                        continue
                    tmpl = e
                    break
                if isinstance(tmpl, dict):
                    np = W.copy.deepcopy(tmpl)
                    # 统计字段必须按「新弹药的真实值」重算：容器（LAU-115×AIM-120 这类）
                    # 本身没有 bomb/rocket 块，要按 blk 引用递归解出里面的弹药；否则会沿用
                    # 模板的炸弹 mask/质量/伤害（实测容器 AAM 被写成 weaponmask=12 或 2）。
                    node_d, _ = svc.ammo.mount_ammo_node(new_rel)
                    mask, bt = svc.ammo.weapon_kind_of(node_d)
                    if mask:
                        W.set_int(np, "weaponmask", int(mask))
                    if "aam" in bt:
                        W.set_str(np, "aamGuidanceType", "default")
                    one_mass = W.num_plain(W.gv(node_d, "mass")) if isinstance(node_d, dict) else None
                    one_yield = W.num_plain(W.gv(node_d, "explosiveMass")) if isinstance(node_d, dict) else None
                    W.set_int(np, "totalBombCount", int(max(1, mount_count)))
                    if one_mass:
                        W.set_float(np, "totalBombRocketMass",
                                    float(one_mass) * max(1, mount_count))
                    if one_yield:
                        W.set_int(np, "weaponDamage", int(round(float(one_yield) * 100)))
                    # 自定义预设不该被改装件门槛挡掉
                    try:
                        np.pop(Name.of("reqModification"), None)
                    except Exception:
                        pass
                    # 普通整机预设行是「免费行」：原版 13353 条全是 value=0、且**不带**
                    # maxCount/validIfBought。maxCount 会被 wp_get_weapon_max_count 读走，
                    # 对局按「0/30」判弹药不足 → respawn.nut 弹 zero_ammo_warning 拒绝出击。
                    # 只有 value>0 的可购买挂载才允许带这两个字段。
                    W.set_int(np, "value", 0)
                    for _bad in ("maxCount", "validIfBought"):
                        try:
                            np.pop(Name.of(_bad), None)
                        except Exception:
                            pass
                    sw = W.first(np, "sum_weapons")
                    if isinstance(sw, dict):
                        for kk in list(sw.keys()):
                            del sw[kk]
                        sw[Name.of(new_key)] = [Int(max(1, mount_count))]
                    elif W.first(ws2, new_key) is not None:
                        # 模板没有 sum_weapons（如 me-262 的默认预设），但这次确实新建了
                        # 该弹药的 wpcost 条目 → 补一条账目，和带 sum_weapons 的原版整机预设
                        # 保持一致（旧格式整机预设的弹药统计就靠它）。
                        sw = W.DictSection()
                        sw[Name.of(new_key)] = [Int(max(1, mount_count))]
                        np[Name.of("sum_weapons")] = [sw]
                    svc.catalog.mount_row_selftest(unit, new_id, np, tree)
                    # 类别专属字段校正（ATGM/AAM 可见性字段、核弹 yield）
                    try:
                        svc.effects.align_wpcost_ammo_fields(np, nt, node_d)
                    except Exception as _e3:
                        note(f"wpcost 整机预设字段校正失败（不影响挂载本身）：{_e3!r}")
                    ws2[Name.of(new_id)] = [np]
        svc.pkg.char.put(W.WPC, wc)
    return {"blk": src_rel, "newRel": new_rel, "newId": new_id,
            "attached": attached, "wpcost": wkey, "newBlk": new_rel, "presetName": (new_id if attached else None),
            # 这次挂载写进了游戏挂载列表（aces 预设 + char wpcost）
            "mountedPoints": max(1, mount_count),
            "mountState": "已挂载 %d 个挂点（游戏内可见）" % max(1, mount_count),
            "containerState": "已写入容器"}


@register_kind('hardpoint_remove_ammo', groups=('ammo',), needs=('catalog', 'effects', 'pkg', 'unit'))
def hardpoint_remove_ammo(store, ch):
    """从挂点删除弹药/预设：从机体 blk 的 WeaponSlots/WeaponPreset 或
        weapon_presets 里删掉匹配 blk 的 Weapon（预设空了就删整个 preset）；
        wpcost custom 条目同步删。"""
    svc = for_kind(store, ('catalog', 'effects', 'pkg', 'unit'), 'hardpoint_remove_ammo')
    unit = ch["unit"]
    blk = ch.get("blk") or ""
    slot_index = ch.get("slotIndex")
    preset_name = ch.get("presetName")
    _k, urel = svc.unit.rel(unit)
    tree = svc.pkg.aces.load(urel)
    removed = []

    def _strip_weapon(node):
        """从 node 的 Weapon 列表里删匹配 blk 的；返回删了几个。"""
        if not isinstance(node, dict):
            return 0
        wnodes = list(W.all_of(node, "Weapon"))
        nw = [w for w in wnodes if not isinstance(w, dict) or W.gvt(w, "blk") != blk]
        if len(nw) == len(wnodes):
            return 0
        node[Name.of("Weapon")] = nw
        return len(wnodes) - len(nw)

    sn = 0
    ws = W.first(tree, "WeaponSlots")
    if slot_index is not None and isinstance(ws, dict):
        for slot in W.all_of(ws, "WeaponSlot"):
            if not isinstance(slot, dict):
                continue
            if W.num_plain(W.gv(slot, "index")) != slot_index:
                continue
            cur = list(slot.get(Name.of("WeaponPreset")) or [])
            keep = []
            for pr in cur:
                if not isinstance(pr, dict):
                    keep.append(pr)
                    continue
                if preset_name and W.gvt(pr, "name") == preset_name:
                    removed.append(W.gvt(pr, "name"))
                    continue
                if _strip_weapon(pr):
                    sn += 1
                    if not W.all_of(pr, "Weapon"):
                        removed.append(W.gvt(pr, "name"))
                        continue
                keep.append(pr)
            slot[Name.of("WeaponPreset")] = keep
            break
    if sn == 0 and not removed:
        wps = W.first(tree, "weapon_presets")
        if isinstance(wps, dict):
            for pr in W.all_of(wps, "preset"):
                if not isinstance(pr, dict):
                    continue
                if preset_name and W.gvt(pr, "name") == preset_name:
                    removed.append(W.gvt(pr, "name"))
                    _pblk = W.gvt(pr, "blk")
                    _prel = svc.pkg.aces.resolve(_pblk) if _pblk else None
                    if _prel:
                        _low = str(_prel).lower()
                        _toolmade = ("_user" in _low or _low.endswith(("_fix.blk", "_v2.blk"))
                                     or _low in {str(x).lower() for x in (svc.effects.mod_weapon_set() or ())})
                        if svc.catalog.is_new_member(svc.pkg.aces, _prel) or _toolmade:
                            svc.pkg.aces.remove_new(_prel)   # 预设文件一起删，否则又成孤儿
                    continue
                pblk = W.gvt(pr, "blk")
                prel = svc.pkg.aces.resolve(pblk) if pblk else None
                if prel:
                    try:
                        ptree = svc.pkg.aces.load(prel)
                        if _strip_weapon(ptree):
                            sn += 1
                            if W.all_of(ptree, "Weapon"):
                                svc.pkg.aces.put(prel, ptree)
                            else:
                                removed.append(W.gvt(pr, "name"))
                    except Exception:
                        pass
            if removed:
                cur = list(wps.get(Name.of("preset")) or [])
                wps[Name.of("preset")] = [p for p in cur
                                           if not (isinstance(p, dict) and W.gvt(p, "name") in removed)]
    svc.pkg.aces.put(urel, tree)
    # wpcost 同步：删预设条目 + 删该预设里的弹药引用 + 无人引用时删弹药条目
    if removed or blk:
        wkey = svc.unit.wpcost_key(unit)
        if wkey:
            wc = svc.pkg.char.load(W.WPC)
            u = W.first(wc, wkey)
            ws2 = W.first(u, "weapons")
            if isinstance(ws2, dict):
                names = {str(x) for x in removed}
                if preset_name:
                    names.add(str(preset_name))
                # 旧格式的 wpcost「整机预设行」必须一起删，否则游戏挂载列表里会留下
                # 一行找不到同名预设的「孤儿行」（选中=空挂载/不可用）。
                for _nm in list(names):
                    if _nm and _nm != "index" and W.first(ws2, _nm) is not None:
                        ws2.pop(Name.of(_nm), None)
                akey = wpcost_weapon_key(blk) if blk else ""
                cp = W.first(ws2, "custom_presets")
                if isinstance(cp, dict):
                    for slot in W.all_of(cp, "slot"):
                        if not isinstance(slot, dict):
                            continue
                        for nm in list(names):          # 整条预设删掉
                            if nm and nm != "index" and W.first(slot, nm) is not None:
                                slot.pop(Name.of(nm), None)
                        for k in list(slot.keys()):     # 预设里的弹药引用（派生键）
                            if str(k) == "index":
                                continue
                            sub = W.first(slot, k)
                            if isinstance(sub, dict) and akey and W.first(sub, akey) is not None:
                                del sub[Name.of(akey)]
                    used = False                        # 还有别的预设引用它吗
                    for slot in W.all_of(cp, "slot"):
                        for k in slot.keys():
                            if str(k) == "index":
                                continue
                            sub = W.first(slot, k)
                            if isinstance(sub, dict) and akey and W.first(sub, akey) is not None:
                                used = True
                    if akey and not used:
                        ws2.pop(Name.of(akey), None)
                # ---- 删完必须重算幸存预设/条目的统计字段（写入侧 9269+ 是这么算的）：
                #      weaponmask（各类别位或）/ totalBombCount（份数合计）/
                #      totalBombRocketMass（质量合计）/ sum_weapons（悬空键清理）
                _drop = set()
                if akey:
                    _drop.add(str(akey))
                try:
                    for k in list(ws2.keys()):
                        kk = str(k)
                        if kk == "index":
                            continue
                        row = W.first(ws2, k)
                        if not isinstance(row, dict) or bool(W.gv(row, "isWeaponForCustomSlot")):
                            continue
                        sw = W.first(row, "sum_weapons")
                        if not isinstance(sw, dict):
                            continue
                        for sk in list(sw.keys()):
                            skk = str(sk)
                            # 悬空账目（弹药条目已被删掉）与被删的那一项一起清掉
                            if skk in _drop or W.first(ws2, skk) is None:
                                sw.pop(Name.of(skk), None)
                        cnt, mass, mask = 0, 0.0, 0
                        for sk in sw.keys():
                            skk = str(sk)
                            try:
                                c = int(float(W.num_plain(W.gv(sw, sk)) or 0))
                            except Exception:
                                c = 0
                            cnt += max(0, c)
                            ent = W.first(ws2, skk)
                            if isinstance(ent, dict):
                                m1 = W.num_plain(W.gv(ent, "totalBombRocketMass"))
                                mk = W.num_plain(W.gv(ent, "weaponmask"))
                                if isinstance(m1, (int, float)):
                                    mass += float(m1)
                                if isinstance(mk, (int, float)):
                                    mask |= int(mk)
                        try:
                            W.set_int(row, "totalBombCount", cnt)
                            W.set_float(row, "totalBombRocketMass", mass)
                            W.set_int(row, "weaponmask", mask)
                        except Exception:
                            pass
                except Exception as e:
                    note(f"删挂载后重算 wpcost 统计失败：{e!r}")
            svc.pkg.char.put(W.WPC, wc)
    return {"blk": urel, "removed": removed,
            "removedWeapons": sn}


@register_kind('hardpoint_replace', groups=('ammo',), needs=('pkg', 'unit'))
def hardpoint_replace(store, ch):
    """替换挂点上的弹药/挂架：把 Weapon.blk 从 oldBlk 改成 newBlk（新块用 put_new
        登记的新武器文件，或原版已有 blk）。支持 WeaponSlots 与 weapon_presets 两种格式。"""
    svc = for_kind(store, ('pkg', 'unit'), 'hardpoint_replace')
    unit = ch["unit"]
    old_blk = ch.get("oldBlk") or ""
    new_blk = ch.get("newBlk") or ""
    slot_index = ch.get("slotIndex")
    preset_name = ch.get("presetName")
    if not old_blk or not new_blk:
        raise KeyError("缺 oldBlk / newBlk")
    _k, urel = svc.unit.rel(unit)
    tree = svc.pkg.aces.load(urel)
    replaced = 0

    def _swap(node):
        nonlocal replaced
        if not isinstance(node, dict):
            return
        for wnode in W.all_of(node, "Weapon"):
            if isinstance(wnode, dict) and W.gvt(wnode, "blk") == old_blk:
                W.set_str(wnode, "blk", new_blk)
                replaced += 1

    ws = W.first(tree, "WeaponSlots")
    if slot_index is not None and isinstance(ws, dict):
        for slot in W.all_of(ws, "WeaponSlot"):
            if not isinstance(slot, dict):
                continue
            if W.num_plain(W.gv(slot, "index")) != slot_index:
                continue
            for pr in W.all_of(slot, "WeaponPreset"):
                if not isinstance(pr, dict):
                    continue
                if preset_name and W.gvt(pr, "name") != preset_name:
                    continue
                _swap(pr)
            break
    if replaced == 0:
        wps = W.first(tree, "weapon_presets")
        if isinstance(wps, dict):
            for pr in W.all_of(wps, "preset"):
                if not isinstance(pr, dict):
                    continue
                if preset_name and W.gvt(pr, "name") != preset_name:
                    continue
                pblk = W.gvt(pr, "blk")
                prel = svc.pkg.aces.resolve(pblk) if pblk else None
                if prel:
                    try:
                        ptree = svc.pkg.aces.load(prel)
                        _swap(ptree)
                        if replaced:
                            svc.pkg.aces.put(prel, ptree)
                    except Exception:
                        pass
    if replaced == 0:
        raise KeyError(f"没找到 oldBlk={old_blk}")
    svc.pkg.aces.put(urel, tree)
    # ---- 同步 wpcost：ammoKey 改名 + 补新弹药条目
    # 否则游戏仍按旧 ammoKey 解析 → 改了等于没改。
    old_key = wpcost_weapon_key(old_blk)
    new_key = wpcost_weapon_key(new_blk)
    wkey = svc.unit.wpcost_key(unit)
    if wkey and old_key != new_key:
        wc = svc.pkg.char.load(W.WPC)
        u = W.first(wc, wkey)
        ws2 = W.first(u, "weapons") if isinstance(u, dict) else None
        if isinstance(ws2, dict):
            base = W.first(ws2, old_key)
            if not isinstance(base, dict):
                base = W.first(ws2, new_key)
            if isinstance(base, dict) and W.first(ws2, new_key) is None:
                ws2[Name.of(new_key)] = [W.copy.deepcopy(base)]
            cp = W.first(ws2, "custom_presets")
            if isinstance(cp, dict) and slot_index is not None:
                for slot in W.all_of(cp, "slot"):
                    if not isinstance(slot, dict):
                        continue
                    if W.num_plain(W.gv(slot, "index")) != slot_index:
                        continue
                    for pname in list(slot.keys()):
                        if str(pname) == "index":
                            continue
                        sub = W.first(slot, pname)
                        if not isinstance(sub, dict):
                            continue
                        if preset_name and str(pname) != preset_name:
                            continue
                        cnt = W.num_plain(W.gv(sub, old_key))
                        if cnt is not None:
                            sub[Name.of(new_key)] = [Int(int(cnt))]
                            sub.pop(Name.of(old_key), None)   # 旧的 ammoKey 清掉，避免被算成两份
                    break
            # 旧格式/整机预设：把 sum_weapons 里的旧弹药键改名（否则整机预设还指向旧弹）
            for k in ws2.keys():
                e = W.first(ws2, k)
                if not isinstance(e, dict) or bool(W.gv(e, "isWeaponForCustomSlot")):
                    continue
                sw = W.first(e, "sum_weapons")
                if not isinstance(sw, dict) or W.first(sw, old_key) is None:
                    continue
                sw[Name.of(new_key)] = list(sw.get(Name.of(old_key)) or [])
                sw.pop(Name.of(old_key), None)
        svc.pkg.char.put(W.WPC, wc)
    return {"blk": urel, "old": old_blk, "new": new_blk, "replaced": replaced,
            "oldKey": old_key, "newKey": new_key}


@register_kind('hardpoint_set_emitter', groups=('ammo',), needs=('pkg', 'unit'))
def hardpoint_set_emitter(store, ch):
    """把某挂点某预设的 Weapon.emitter 改成指定节点（修「AAM 挂到火箭巢/副油箱」这类兜底写错的 emitter）。"""
    svc = for_kind(store, ('pkg', 'unit'), 'hardpoint_set_emitter')
    unit = ch["unit"]
    slot_index = ch.get("slotIndex")
    preset_name = str(ch.get("preset") or "").strip()
    emitter = str(ch.get("emitter") or "").strip()
    if slot_index is None or not preset_name or not emitter:
        raise KeyError("缺 slotIndex / preset / emitter")
    try:
        slot_index = int(round(float(slot_index)))
    except Exception:
        raise ValueError("slotIndex 不是数字：%r" % (slot_index,))
    urel, _utree = svc.unit.tree(unit)
    tree = W.copy.deepcopy(_utree)
    ws = W.first(tree, "WeaponSlots")
    done = False
    if isinstance(ws, dict):
        for slot in W.all_of(ws, "WeaponSlot"):
            if not isinstance(slot, dict) or W.num_plain(W.gv(slot, "index")) != slot_index:
                continue
            for pr in W.all_of(slot, "WeaponPreset"):
                if not isinstance(pr, dict) or W.gvt(pr, "name") != preset_name:
                    continue
                for w in W.all_of(pr, "Weapon"):
                    if isinstance(w, dict):
                        W.set_str(w, "emitter", emitter)
                        done = True
    if not done:
        raise KeyError("挂点 %s 上没有预设 %s（或没有 Weapon 节点）" % (slot_index, preset_name))
    svc.pkg.aces.put(urel, tree)
    return {"unit": unit, "slot": slot_index, "preset": preset_name, "emitter": emitter, "done": done}


@register_kind('loadout_limit', groups=('ammo',), needs=('pkg', 'unit'))
def loadout_limit(store, ch):
    """飞机「最大挂载重量」：机体 blk 顶层 WeaponSlots/maxloadMass（及左/右控制台上限）。

        实测字段（f_15e / f_16c_block_50 / su_25）：
          WeaponSlots/maxloadMass                = 总挂载重量上限（kg）
          WeaponSlots/maxloadMassLeftConsoles    = 左侧控制台挂载上限
          WeaponSlots/maxloadMassRightConsoles   = 右侧控制台挂载上限
        游戏内自定义挂载的「超重」校验（lang/menu.csv weapons/pylonsWeightSummaryOverload）用的就是这些值。
        """
    svc = for_kind(store, ('pkg', 'unit'), 'loadout_limit')
    rel, t = svc.unit.tree(ch["unit"])
    ws = W.first(t, "WeaponSlots")
    if not isinstance(ws, dict):
        raise KeyError("该机没有 WeaponSlots（不是可挂载飞机？）")
    wrote = []
    for f in ("maxloadMass", "maxloadMassLeftConsoles", "maxloadMassRightConsoles"):
        v = ch.get(f)
        if v in (None, ""):
            continue
        try:
            n = int(float(v))
        except (TypeError, ValueError):
            raise KeyError("%s 不是数字：%s" % (f, v))
        if n < 0 or n > 1_000_000:
            raise KeyError("%s 超出合理范围（0~1000000 kg）：%s" % (f, v))
        W.set_float(ws, f, float(n))
        wrote.append("%s=%d" % (f, n))
    if not wrote:
        raise KeyError("没有要写的挂载重量上限")
    svc.pkg.aces.put(rel, t)
    return {"blk": rel, "wrote": wrote}


@register_kind('nest_rack', groups=('ammo',), needs=('pkg',))
def nest_rack(store, ch):
    """一键套娃：把一个复合挂架（container）按层数套起来，最内层换成目标导弹，
        再把成品逐挂点复制、写进**新建**的预设编组（不动原厂 default）。

        payload:
          unit      载具 id
          rackBlk   母体复合挂架（container，如 9m120_x8_ataka_user.blk）
          ammoBlk   目标导弹/火箭武器 blk（如 us_aim_120d.blk）
          layers    套娃次数 0~5：
                    0 = 挂架 → 导弹（每挂点 per 发）
                    1 = 挂架 → 挂架 → 导弹（per²）
                    2 = per³ … 依此类推
          slots     要挂的挂点 index 列表（前端传；不传则报错，避免误挂全部）
          groupName 新编组名（默认 <rack>_<layers>）
          baseId    中间容器 id 前缀（默认 zz_taowa）

        复用现有链路：custom_weapon(容器) → rack_set_ammo(规范化 trigger/iconType+wpcost)
        → preset_group_new(建空组) → 逐挂点 hardpoint_add_ammo + preset_group_set_ammo。
        """
    svc = for_kind(store, ('pkg',), 'nest_rack')
    unit = str(ch.get("unit") or "").strip()
    if not unit:
        raise KeyError("缺 unit")
    rack = str(ch.get("rackBlk") or "").strip()
    ammo = str(ch.get("ammoBlk") or "").strip()
    if not rack or not ammo:
        raise KeyError("缺 rackBlk / ammoBlk")
    try:
        layers = int(ch.get("layers") or 0)
    except Exception:
        raise KeyError("layers 不是有效数字：%s" % (ch.get("layers"),))
    if layers < 0 or layers > 5:
        raise KeyError("套娃次数需在 0~5（>3 发数会爆炸到几万发，注意重量）")
    rrel = svc.pkg.aces.resolve(rack)
    if not rrel:
        raise KeyError("挂架不存在：%s" % rack)
    arel = svc.pkg.aces.resolve(ammo)
    if not arel:
        raise KeyError("目标弹药不存在：%s" % ammo)
    rtree = svc.pkg.aces.load(rrel)
    if not bool(W.gv(rtree, "container")):
        raise KeyError("%s 不是复合挂架（container）" % rack)
    per = W.num_plain(W.gv(rtree, "bullets"))
    try:
        per = max(1, int(per or 1))
    except Exception:
        per = 1
    slots_raw = ch.get("slots")
    if not isinstance(slots_raw, (list, tuple)) or not slots_raw:
        raise KeyError("缺 slots（要挂哪些挂点）")
    slots = []
    for x in slots_raw:
        try:
            slots.append(int(x))
        except Exception:
            continue
    if not slots:
        raise KeyError("slots 里没有有效挂点号")
    base = "".join(c for c in str(ch.get("baseId") or "zz_taowa") if c.isalnum() or c in "_-")
    group = str(ch.get("groupName") or "").strip() or ("%s_taowa_%d" % (unit, layers))

    # ---- ① 逐层套容器：chain[0]=最内层(引用目标弹)，最后一个=外层
    chain = []
    prev = arel
    for n in range(layers + 1):
        nid = "%s_%d_%d" % (base, layers, n + 1)
        r = store._kind_custom_weapon({"unit": unit, "blk": rrel, "newId": nid, "mode": "conv",
                                      "isContainer": True, "refBlk": prev, "bullets": per})
        new_rel = r.get("newRel")
        if not new_rel:
            raise KeyError("内层容器 %s 创建失败" % nid)
        store._kind_rack_set_ammo({"unit": unit, "rackBlk": new_rel,
                                  "ammoBlk": prev, "bullets": per})
        prev = new_rel
        chain.append(new_rel)
    outer = prev

    # ---- ② 新建空编组（不碰 default）
    store._kind_preset_group_new({"unit": unit, "name": group, "ammos": {}})

    # ---- ③ 逐挂点：复制成品容器 → 挂上 → 写进新编组
    mounted = []
    for si in slots:
        nid = "%s_s%d" % (base, si)
        ad = store._kind_hardpoint_add_ammo({"unit": unit, "blk": outer,
                                            "newId": nid, "slotIndex": si})
        am = ad.get("newBlk") or outer
        store._kind_preset_group_set_ammo({"unit": unit, "name": group, "ammo": am,
                                          "slot": si, "preset": ad.get("presetName") or "",
                                          "delta": 1})
        mounted.append({"slot": si, "blk": am, "preset": ad.get("presetName") or ""})
    per_slot = per ** (layers + 1)
    return {"group": group, "layers": layers, "rack": rrel, "ammo": arel,
            "chain": chain, "perSlot": per, "perSlotTotal": per_slot,
            "slots": slots, "mounted": mounted,
            "total": per_slot * len(slots),
            "note": "已套 %d 层：每挂点 %d×%d^%d = %d 发；编组 %s 已建好（原厂 default 未动）"
                    % (layers + 1, per, per, layers, per_slot, group)}


@register_kind('payload', groups=('ammo',), needs=('pkg', 'unit'))
def payload(store, ch):
    """飞机/舰船挂载预设：char:wpcost/<unit>/weapons/<preset>。
        改 sum_weapons（每类炸弹/火箭/机炮数量）、weaponmask、totalBombCount、
        totalBombRocketMass、reqModification、value、maxCount。只改已有叶子。"""
    svc = for_kind(store, ('pkg', 'unit'), 'payload')
    wkey = svc.unit.wpcost_key(ch["unit"]) or ch.get("wpcostKey")
    if not wkey:
        raise KeyError("wpcost 里没有这台载具")
    wc = svc.pkg.char.load(W.WPC)
    u = W.first(wc, wkey)
    ws = W.first(u, "weapons")
    e = W.first(ws, ch["preset"]) if isinstance(ws, dict) else None
    if not isinstance(e, dict):
        raise KeyError(f"wpcost/{wkey}/weapons 里没有预设 {ch['preset']}")
    for f in ("weaponmask", "totalBombCount", "totalBombRocketMass",
              "totalNapalmBombMass", "value", "maxCount"):
        if ch.get(f) not in (None, ""):
            W.set_int(e, f, int(float(ch[f])))
    if ch.get("mass_per_sec") not in (None, ""):
        W.set_float(e, "mass_per_sec", float(ch["mass_per_sec"]))
    if ch.get("reqModification") not in (None, ""):
        W.set_str(e, "reqModification", ch["reqModification"])
    sw = W.first(e, "sum_weapons")
    if isinstance(sw, dict) and ch.get("sum_weapons"):
        for gun_key, val in ch["sum_weapons"].items():
            if W.first(sw, gun_key) is not None:
                W.set_int(sw, gun_key, int(float(val)))
    svc.pkg.char.put(W.WPC, wc)
    return {"wpcost": wkey, "preset": ch["preset"]}


@register_kind('preset_group_new', groups=('ammo',), needs=('pkg', 'preset'))
def preset_group_new(store, ch):
    """新建一个挂载预设编组 —— **三处都要写**，少一处游戏里就看不到：

        1) blk  gamedata/flightmodels/<unit>.blk → weapon_presets 追加
                preset { name = <新名>, blk = gamedata/flightModels/weaponPresets/<新名>.blk }
                （路径大小写照抄原厂条目：flightModels / weaponPresets 大写）
        2) aces 新建预设文件 gamedata/flightModels/weaponPresets/<新名>.blk（0 键，同 empty.blk）
        3) wpcost weapons/<name>（经济/统计：sum_weapons / weaponmask / 质量…）

        * 铁律：新块必须 deepcopy 真实节点（裸 {} 连 serialize_fat 都过不了 / 会被静默丢弃）
        * weaponmask = OR(ammos 的 mask) | 机型固定位（= 全机所有编组 mask 的 AND，见 _preset_base_mask）
        * image 用挂架图标；mass_per_sec / hasCountermeasures 等沿用该机默认编组
        * 空编组也建**空 sum_weapons**（deepcopy 模板后清空）
        * 重名拒绝（wpcost / blk 任一处已有同名都拒）
        """
    svc = for_kind(store, ('pkg', 'preset'), 'preset_group_new')
    unit = ch["unit"]
    wc, key, ws = svc.preset.ctx(unit)
    name = _preset_validate_name(ws, ch.get("name"))
    ammo_masks = _preset_ammo_masks(ws)
    ammos_in = ch.get("ammos") or {}
    if not isinstance(ammos_in, dict):
        raise ValueError("ammos 必须是 {弹药key: 数量} 对象")
    ammos = {}
    for k, v in ammos_in.items():
        k = str(k)
        if k not in ammo_masks:
            raise KeyError("弹药 %s 不在这台机的可挂列表里（weapons/ 里没有 isWeaponForCustomSlot 条目）" % k)
        try:
            n = int(round(float(v)))
        except Exception:
            raise ValueError("弹药 %s 的数量不是数字：%r" % (k, v))
        if n > 0:
            ammos[k] = n          # 0 / 负数 = 不挂，直接不写
    dflt = _preset_default_group(ws, unit)
    if not dflt:
        raise KeyError("这台车在 wpcost 里没有任何预设编组，没有可 deepcopy 的模板")
    # ---- blk 侧先全部校验（校验完才动手，避免写一半）
    urel, utree, wps = svc.preset.air_ctx(unit)
    if _preset_entry_by_name(utree, name) is not None:
        raise KeyError("blk 的 weapon_presets 里已经有同名编组：%s" % name)
    entries = _preset_entries(utree)
    if not entries:
        raise KeyError("blk 的 weapon_presets 里没有任何 preset 条目，没有可 deepcopy 的模板")
    blk_dir = _preset_blk_dir(utree)
    preset_rel = blk_dir + name + ".blk"
    empty_tree = _preset_empty_tree(svc.pkg.aces, utree)
    # ---- wpcost 节点（空编组：剥掉具体挂载的统计/解锁字段）
    node = copy.deepcopy(W.first(ws, dflt))
    for f in _PRESET_STRIP:
        node.pop(Name.of(f), None)
    if isinstance(W.first(node, "sum_weapons"), dict):
        node.pop(Name.of("sum_weapons"), None)  # 默认编组可能自带挂载（如 a_10c 副油箱）
    W.set_str(node, "image", PRESET_IMAGE)
    base = _preset_base_mask(ws, unit)
    mask = base
    for k in ammos:
        mask |= ammo_masks.get(k, 0)
    W.set_int(node, "weaponmask", mask)
    sw = _preset_new_sum_weapons(ws)
    if ammos:
        if sw is None:
            raise KeyError("没有可 deepcopy 的 sum_weapons 模板，无法新建带弹药的编组")
        for k, n in ammos.items():
            sw[Name.of(k)] = [Int(n)]
    if sw is not None:
        node[Name.of("sum_weapons")] = [sw]
    # ---- 应用：blk 追加 preset 条目 + 新建空预设文件 + wpcost 节点
    pnode = copy.deepcopy(entries[0])
    pnode.pop(Name.of("reqModification"), None)      # 新编组不该继承解锁条件
    W.set_str(pnode, "name", name)
    W.set_str(pnode, "blk", preset_rel)
    lst = wps.get(Name.of("preset"))
    if isinstance(lst, list):
        lst.append(pnode)                            # 重复键在 blk 里就是 list，保持 list
    else:
        wps[Name.of("preset")] = [pnode]
    if svc.pkg.aces.find(preset_rel):
        svc.pkg.aces.put(preset_rel, empty_tree)        # 同名文件已存在（删了编组又重建）→ 复用成空
    else:
        svc.pkg.aces.put_new(preset_rel, empty_tree)    # put_new 会把成员名规范成小写（游戏按小写查）
    svc.pkg.aces.put(urel, utree)
    ws[Name.of(name)] = [node]
    svc.pkg.char.put(W.WPC, wc)
    wrote = ["blk weapon_presets/%s → %s" % (name, preset_rel),
             "新预设文件 %s（0 键）" % preset_rel,
             "wpcost weapons/%s" % name, "weaponmask=%s" % mask]
    wrote.extend("sum_weapons.%s=%s" % (k, v) for k, v in ammos.items())
    out = {"wrote": wrote, "name": name, "weaponmask": mask,
           "sum_weapons": ammos, "base": base, "template": dflt, "wpcost": key,
           "presetBlk": preset_rel, "unitBlk": urel}
    if ammos:
        out["note"] = ("ammos 只写了 wpcost 统计；预设文件仍是空的（游戏里看不到这些挂载），"
                           "要给游戏真正挂上，用 preset_group_set_ammo 传 slot + preset 逐个挂点写")
    return out


@register_kind('preset_group_remove', groups=('ammo',), needs=('pkg', 'preset'))
def preset_group_remove(store, ch):
    """删掉一个挂载预设编组：blk 的 weapon_presets 条目 + wpcost 的 weapons 节点。

        默认编组不允许删（空挂载基准 + 新建编组的 deepcopy 模板）；两处都找不到不报错、回 note。
        预设文件本身没法从归档里删（只能删本会话 put_new 的新成员），留着无害——
        游戏是按 blk 条目找文件的，没有条目就不会出现。
        """
    svc = for_kind(store, ('pkg', 'preset'), 'preset_group_remove')
    unit = ch["unit"]
    wc, key, ws = svc.preset.ctx(unit)
    name = str(ch.get("name") or "").strip()
    if not name:
        raise KeyError("缺少编组名")
    dflt = _preset_default_group(ws, unit)
    unit_low = str(unit).lower()
    if (dflt and name == dflt) or name.lower() in (unit_low + "_default", str(key).lower() + "_default"):
        raise KeyError("默认编组 %s 不允许删除（它是空挂载基准，也是新建编组的 deepcopy 模板）" % name)
    in_wpcost = _preset_is_group(ws, name)
    removed_entry = False
    try:
        urel, utree, wps = svc.preset.air_ctx(unit)
        ents = _preset_entries(utree)
        kept = [p for p in ents if str(W.gvt(p, "name") or "") != name]
        if len(kept) != len(ents):
            wps[Name.of("preset")] = kept            # 空列表就写成空 list（原厂必有 ≥1 条）
            svc.pkg.aces.put(urel, utree)
            removed_entry = True
    except KeyError:
        utree = None                                 # 没有 weapon_presets 段：只删 wpcost
    if not in_wpcost and not removed_entry:
        return {"removed": False, "name": name, "wpcost": key,
                "note": "blk 和 wpcost 里都没有这个编组（可能已经删掉了）：%s" % name}
    if in_wpcost:
        ws.pop(Name.of(name), None)
        svc.pkg.char.put(W.WPC, wc)
    wrote = []
    if removed_entry:
        wrote.append("blk weapon_presets/%s（已删除）" % name)
    if in_wpcost:
        wrote.append("wpcost weapons/%s（已删除）" % name)
    return {"removed": True, "name": name, "wpcost": key,
            "blkEntryRemoved": removed_entry, "wpcostRemoved": in_wpcost, "wrote": wrote}


@register_kind('preset_group_link', groups=('ammo',), needs=('pkg',))
def preset_group_link(store, ch):
    """把某个挂点上刚挂上的 WeaponPreset 加进指定「预设编组」。

        综合图的行/格子读的是编组定义文件 gamedata/flightModels/weaponPresets/<group>.blk
        里的 Weapon{slot, preset} 列表；只改 wpcost 的 custom_presets 不会生成条目 ——
        所以「加了挂架/弹药但格子里还是空」的根因就在这。
        """
    svc = for_kind(store, ('pkg',), 'preset_group_link')
    group = str(ch.get("group") or "").strip()
    preset_name = str(ch.get("preset") or "").strip()
    slot_index = ch.get("slot")
    if not group or not preset_name:
        raise KeyError("缺 group / preset")
    rel = svc.pkg.aces.resolve("gamedata/flightModels/weaponPresets/%s.blk" % group)
    if not rel:
        raise KeyError("找不到预设编组文件：%s" % group)
    tree = svc.pkg.aces.load(rel)
    for w in W.all_of(tree, "Weapon"):
        if isinstance(w, dict) and (W.gvt(w, "preset") or "").strip() == preset_name:
            return {"group": group, "preset": preset_name, "added": False}
    tmpl = None
    for w in W.all_of(tree, "Weapon"):
        if not isinstance(w, dict):
            continue
        if slot_index is not None and W.num_plain(W.gv(w, "slot")) == int(slot_index):
            tmpl = w
            break
    if tmpl is None:
        for w in W.all_of(tree, "Weapon"):
            if isinstance(w, dict):
                tmpl = w
                break
    # 铁律：新块必须用 DictSection，不能用裸 {}（裸 dict 序列化时整块被静默丢弃 → roundtrip 拒装机）
    node = W.copy.deepcopy(tmpl) if tmpl is not None else W.DictSection()
    for _bad in ("blk", "emitter", "trigger", "bullets"):
        try:
            node.pop(Name.of(_bad), None)
        except Exception:
            pass
    if slot_index is not None:
        try:
            W.set_int(node, "slot", int(slot_index))
        except Exception:
            pass
    W.set_str(node, "preset", preset_name)
    key = Name.of("Weapon")
    cur = list(tree.get(key) or [])
    tree[key] = cur + [node]
    svc.pkg.aces.put(rel, tree)
    return {"group": group, "preset": preset_name, "slot": slot_index, "added": True}


@register_kind('preset_group_set_ammo', groups=('ammo',), needs=('pkg', 'preset'))
def preset_group_set_ammo(store, ch):
    """编组里加/删一种弹药：**预设文件写 Weapon{slot,preset}** + wpcost 数量/weaponmask。

        * delta=+1/-1 相对增减；count=绝对值；wpcost 数量减到 0 就删键
        * 预设文件里一个 (slot, preset) 只出现一个 Weapon 块：
          count>0 保证「有且只有一个」；count==0 删掉；delta>1（多联装）也只写一个块
        * slot = WeaponSlot.index，preset = 该挂点下的 WeaponPreset.name；
          该机有 WeaponSlots 时必须能查到这一组合（旧机型没有 WeaponSlots 时跳过校验）
        * 弹药必须在 wpcost weapons 里存在且 isWeaponForCustomSlot=true
        """
    svc = for_kind(store, ('pkg', 'preset'), 'preset_group_set_ammo')
    unit = ch["unit"]
    wc, key, ws = svc.preset.ctx(unit)
    name = str(ch.get("name") or "").strip()
    ammo = str(ch.get("ammo") or "").strip()
    if not name or not ammo:
        raise KeyError("缺少编组名 / 弹药 key")
    if not _preset_is_group(ws, name):
        raise KeyError("wpcost/%s/weapons 里没有预设编组 %s" % (key, name))
    ammo_masks = _preset_ammo_masks(ws)
    if ammo not in ammo_masks:
        # 兼容综合图 / 展开视图：它们传的是武器 blk 路径，这里换算成 wpcost key 再试一次
        cand = _ammo_key_from_blk(ammo)
        if cand and cand in ammo_masks:
            ammo = cand
    if ammo not in ammo_masks:
        raise KeyError("弹药 %s 不在这台机的可挂列表里（weapons/ 里没有 isWeaponForCustomSlot 条目）" % ammo)
    if ch.get("slot") in (None, ""):
        raise KeyError("缺少 slot（挂点 index）——预设文件里每个 Weapon 都要写 slot + preset")
    if not str(ch.get("preset") or "").strip():
        raise KeyError("缺少 preset（该挂点选用的弹药预设名）")
    try:
        slot = int(round(float(ch["slot"])))
    except Exception:
        raise ValueError("slot 不是数字：%r" % (ch.get("slot"),))
    preset = str(ch["preset"]).strip()
    urel, utree, wps = svc.preset.air_ctx(unit)
    if not _preset_slot_valid(utree, slot, preset):
        raise KeyError("挂点 %s 上没有预设 %s（该机 WeaponSlots 里这个挂点的 WeaponPreset 名要一字不差）"
                       % (slot, preset))
    entry = _preset_entry_by_name(utree, name)
    if entry is None:
        raise KeyError("blk 的 weapon_presets 里没有编组 %s（它不会出现在游戏里；请重建该编组）" % name)
    preset_rel = str(W.gvt(entry, "blk") or "") or (_preset_blk_dir(utree) + name + ".blk")
    # ---- 目标数量（wpcost 数量口径）+ 预设文件动作（按 delta 的符号 / 绝对 0 决定）
    node = W.first(ws, name)
    sw = W.first(node, "sum_weapons")
    cur = int(W.num_plain(W.gv(sw, ammo)) or 0) if isinstance(sw, dict) else 0
    if ch.get("count") not in (None, ""):
        try:
            target = int(round(float(ch["count"])))
        except Exception:
            raise ValueError("count 不是数字：%r" % (ch.get("count"),))
        action = "ensure" if target > 0 else "remove"
    else:
        try:
            delta = int(round(float(ch.get("delta") or 0)))
        except Exception:
            raise ValueError("delta 不是数字：%r" % (ch.get("delta"),))
        target = cur + delta
        action = "ensure" if delta > 0 else ("remove" if delta < 0 else "none")
    if target < 0:
        target = 0
    # ---- 预设文件：一个 (slot,preset) 一个 Weapon 块
    if svc.pkg.aces.find(preset_rel):
        ptree = svc.pkg.aces.load(preset_rel)
        is_new = False
    else:
        ptree = _preset_empty_tree(svc.pkg.aces, utree)
        is_new = True
    wlist = ptree.get(Name.of("Weapon"))
    wlist = list(wlist) if isinstance(wlist, list) else []
    have = any(isinstance(w, dict) and _preset_weapon_match(w, slot, preset) for w in wlist)
    blk_changed = False
    if action == "ensure" and not have:
        tpl = _preset_weapon_template(svc.pkg.aces, utree)
        if tpl is None:
            raise KeyError("找不到任何 Weapon{slot,preset} 模板，无法写预设文件")
        wlist = wlist + [_preset_new_weapon(tpl, slot, preset)]
        blk_changed = True
    elif action == "remove" and have:
        wlist = [w for w in wlist if not (isinstance(w, dict) and _preset_weapon_match(w, slot, preset))]
        blk_changed = True
    if blk_changed:
        if wlist:
            ptree[Name.of("Weapon")] = wlist
        else:
            ptree.pop(Name.of("Weapon"), None)       # 删空 = 0 键文件（和 empty.blk 一致）
        if is_new:
            svc.pkg.aces.put_new(preset_rel, ptree)
        else:
            svc.pkg.aces.put(preset_rel, ptree)
    # ---- wpcost：数量 + weaponmask
    wrote = []
    if target == 0 and not isinstance(sw, dict):
        base0 = _preset_base_mask(ws, unit, exclude=name)
        mask = _preset_mask_of(ws, name, ammo_masks, base0)
        if blk_changed:
            wrote.append("%s: 删掉 Weapon{slot=%s, preset=%s}" % (preset_rel, slot, preset))
        return {"name": name, "ammo": ammo, "slot": slot, "preset": preset, "count": 0,
                "weaponmask": mask, "wpcost": key, "presetBlk": preset_rel,
                "blkChanged": blk_changed, "weaponBlocks": len(wlist), "wrote": wrote}
    if not isinstance(sw, dict):
        sw = _preset_new_sum_weapons(ws, exclude=name)
        if sw is None:
            raise KeyError("没有可 deepcopy 的 sum_weapons 模板，无法给该编组加弹药")
        node[Name.of("sum_weapons")] = [sw]
    if target == 0:
        sw.pop(Name.of(ammo), None)                  # 减到 0 = 删键（不写 0）
    else:
        W.set_int(sw, ammo, target)
    base = _preset_base_mask(ws, unit, exclude=name)
    mask = _preset_mask_of(ws, name, ammo_masks, base)
    W.set_int(node, "weaponmask", mask)
    svc.pkg.char.put(W.WPC, wc)
    if blk_changed:
        wrote.append("%s: %s Weapon{slot=%s, preset=%s}" % (
            preset_rel, "加" if target > 0 else "删", slot, preset))
    wrote.append("wpcost weapons/%s/sum_weapons/%s=%s" % (name, ammo, target))
    wrote.append("wpcost weapons/%s/weaponmask=%s" % (name, mask))
    return {"name": name, "ammo": ammo, "slot": slot, "preset": preset, "count": target,
            "weaponmask": mask, "wpcost": key, "presetBlk": preset_rel,
            "blkChanged": blk_changed, "weaponBlocks": len(wlist),
            "sum_weapons": {str(k): int(W.num_plain(W.gv(sw, str(k))) or 0) for k in sw.keys()},
            "wrote": wrote}


@register_kind('rack_set_ammo', groups=('ammo',), needs=('catalog', 'pkg', 'unit'))
def rack_set_ammo(store, ch):
    """改复合挂架（container）引用的弹药 = 改 container blk 的 blk 字段。
        这是「修改」挂架的子集弹药（挂架的 children），不是新建预设。"""
    svc = for_kind(store, ('catalog', 'pkg', 'unit'), 'rack_set_ammo')
    rack_blk = ch["rackBlk"]
    ammo_blk = ch["ammoBlk"]
    rel = svc.pkg.aces.resolve(rack_blk)
    if not rel:
        raise KeyError(f"挂架不存在：{rack_blk}")
    tree = svc.pkg.aces.load(rel)
    if not bool(W.gv(tree, "container")):
        raise KeyError(f"{rack_blk} 不是 container 复合挂架")
    ar = svc.pkg.aces.resolve(ammo_blk)
    if not ar:
        raise KeyError(f"弹药不存在：{ammo_blk}")
    old = W.gvt(tree, "blk")
    # 换弹不能只改 blk：容器是「用 old 母体复制出来的」，它自己还带着母体的外观/挂载字段，
    # 游戏里就出现「制导变成新弹了，但模型还是老弹」。这里按新弹药重算容器骨架：
    #   blk=引用弹药 / trigger=挂载类型 / iconType=图标，并清掉母体残留的外观字段。
    W.set_str(tree, "blk", ar)
    try:
        _at = svc.pkg.aces.load(ar)
        _trig = W.weapon_trigger(_at, ar)
        if _trig:
            W.set_str(tree, "trigger", _trig)
        _icon = (W.gvt(_at, "iconType") or "")
        if not _icon:
            _rn = W.rocket_of(_at) or W.first(_at, "bomb")
            _icon = W.gvt(_rn, "iconType") if isinstance(_rn, dict) else ""
        if _icon:
            W.set_str(tree, "iconType", _icon)
    except Exception:
        pass
    # 可选：同时改发数（bullets）——「全部换成 ×8 联装」这类需求
    _b = ch.get("bullets")
    if _b not in (None, ""):
        try:
            W.set_int(tree, "bullets", int(float(_b)))
        except Exception:
            pass
    svc.pkg.aces.put(rel, tree)
    # ---- 同步该挂架在 wpcost 里的账目（数量/质量/类别位），否则统计全是旧的
    synced = None
    unit = ch.get("unit")
    wkey = svc.unit.wpcost_key(unit) if unit else None
    if wkey:
        try:
            key = wpcost_weapon_key(rack_blk)   # 要更新的是「挂架容器」的账目，不是弹药自己的
            wc = svc.pkg.char.load(W.WPC)
            u = W.first(wc, wkey)
            ws2 = W.first(u, "weapons") if isinstance(u, dict) else None
            entry = W.first(ws2, key) if isinstance(ws2, dict) else None
            if isinstance(entry, dict):
                d = svc.catalog.weapon_detail(ar)
                node = d.get("bomb") or d.get("rocket") or {}
                one_mass = node.get("mass") if isinstance(node, dict) else None
                n = W.num_plain(W.gv(tree, "bullets")) or 1
                mask = {"bomb": 8, "rocket": 32, "atgm": 64, "aam": 128,
                        "guided_bomb": 512, "gunpod": 1024}.get(d.get("category"))
                W.set_int(entry, "totalBombCount", int(n))
                if one_mass:
                    W.set_float(entry, "totalBombRocketMass", float(one_mass) * n)
                if mask:
                    W.set_int(entry, "weaponmask", mask)
                svc.pkg.char.put(W.WPC, wc)
                synced = {"key": key, "count": int(n), "mask": mask}
        except Exception as _e:
            synced = {"error": repr(_e)}
    return {"rack": rel, "old": old, "ammo": ar, "wpcost": synced}
