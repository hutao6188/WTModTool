# -*- coding: utf-8 -*-
"""app/kinds/loadout/hardpoints.py —— A1 机械拆分（kind 函数体逐字符未改）。"""

from ...registry import register_kind
from ...services import for_kind
from .seeker_optics import ensure_seeker_optics
_JETTISON_TRIGGERS = ("bombs", "rockets", "aam", "atgm", "torpedoes")


def _force_jettison(node, trig, is_container=False, force=None):
    """外挂弹药/容器统一标可抛：external=true + separate=true。

    实测：游戏「抛弃副武器」只分离 Weapon.separate=true 的外挂（bombguns 95% 有、
    containers 仅 69% 有）→ 工具生成的机腹 3 连挂架常缺 separate，抛不掉。
    """
    if force is False:
        return False
    if not (is_container or str(trig or "").lower() in _JETTISON_TRIGGERS):
        return False
    _set_bool_checked(node, "external", True)
    _set_bool_checked(node, "separate", True)
    return True
from ...core import (_set_float_checked, _set_int_checked, _set_str_checked, _set_bool_checked)  # task-16：字段写入过 schema 校验
from ...core import (
    Int, Name, PRESET_IMAGE, W, _PRESET_STRIP, _ammo_key_from_blk, _preset_ammo_masks,
    _preset_base_mask, _preset_blk_dir, _preset_default_group, _preset_empty_tree,
    _preset_entries, _preset_entry_by_name, _preset_is_group, _preset_mask_of,
    _preset_new_sum_weapons, _preset_new_weapon, _preset_slot_valid, _preset_validate_name,
    _preset_weapon_match, _preset_weapon_template, copy, note, wpcost_weapon_key,
)


def _apply_cm_entry(wnode, blk, aces=None):
    """fix362：把 Weapon 条目改成真正的「干扰物发射器」条目（只换 blk 不够！）。

    实测可用的干扰吊舱 Weapon 条目（mig_23mla / tornado_* / ef_2000 / f-4f 内置干扰弹）：
        trigger=countermeasures, emitter=emtr_flareN, bullets=N, bulletsCartridge=1, external=1, separate=1
    以前「换干扰挂架」只改 blk，trigger 还是原挂载的 aam/rockets → 游戏里只有个壳，按干扰键不发射箔条/热焰弹。
    emitter：原有 emitter 是挂点位置名（如 aero_3b_001 / emtr_inversion_l 都是可用的）→ 保留；空才兜底 emtr_flare1。
    bullets：以新 blk 顶层的 bullets 默认值（如 90）为准，覆盖原挂载残留的 1 / None。
    """
    if not W.is_countermeasure_blk(blk):
        return False
    try:
        _set_str_checked(wnode, "trigger", "countermeasures")
    except Exception:
        pass
    try:
        if not (W.gvt(wnode, "emitter") or "").strip():
            _set_str_checked(wnode, "emitter", "emtr_flare1")
    except Exception:
        pass
    cnt = None
    try:
        rel = aces.resolve(blk) if aces is not None else None
        if rel:
            cnt = W.num_plain(W.gv(aces.load(rel), "bullets"))
    except Exception:
        cnt = None
    try:
        _set_int_checked(wnode, "bullets", int(cnt) if cnt else 90)
    except Exception:
        pass
    try:
        _set_int_checked(wnode, "bulletsCartridge", 1)
    except Exception:
        pass
    try:
        _set_bool_checked(wnode, "external", True)
        _set_bool_checked(wnode, "separate", True)
    except Exception:
        pass
    return True


def _apply_gunpod_entry(wnode, blk, tree=None, aces=None):
    """fix363：机炮/机枪吊舱 —— 只换 blk 也会「只有个壳 / 打不响」。

    实测原厂机炮吊舱 Weapon 条目（bf-110 cannonMG15120_underwing / f-4f suu_23a cannonGAU4 / cn_12_7_additionalpod_gun）：
        trigger = "additional gun"（多数 155/177；少数 machine gun / gunner0-2）
        bullets / spread / flash / dm / shell / traceOffset / counterIndex / emitter / external …
    做法：① 同机树里找同 blk 的原厂条目当模板 → 整条抄（emitter 保留当前挂点的）；
          ② 没有模板 → trigger=additional gun，bullets=blk 顶层默认（兜底 500）。
    """
    try:
        is_gp = W.weapon_category(None, blk) == "gunpod"
    except Exception:
        is_gp = False
    if not is_gp:
        return False
    tmpl = None
    if isinstance(tree, dict):
        try:
            ws = W.first(tree, "WeaponSlots")
            for slot in W.all_of(ws, "WeaponSlot"):
                for p in W.all_of(slot, "WeaponPreset"):
                    for w in W.all_of(p, "Weapon"):
                        if W.gvt(w, "blk") == blk:
                            tmpl = w
                            break
                    if tmpl is not None:
                        break
                if tmpl is not None:
                    break
        except Exception:
            tmpl = None
    if tmpl is not None:
        try:
            tcopy = W.copy.deepcopy(tmpl)
            em = (W.gvt(wnode, "emitter") or "").strip()
            if em:
                _set_str_checked(tcopy, "emitter", em)
            wnode.clear()
            wnode.update(tcopy)
            return True
        except Exception:
            pass
    try:
        _set_str_checked(wnode, "trigger", "additional gun")
    except Exception:
        pass
    try:
        cnt = None
        rel = aces.resolve(blk) if aces is not None else None
        if rel:
            cnt = W.num_plain(W.gv(aces.load(rel), "bullets"))
        _set_int_checked(wnode, "bullets", int(cnt) if cnt else 500)
    except Exception:
        pass
    return True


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
        _set_str_checked(rn, "bulletName", new_id)
    # 源武器的挂载 trigger（导弹 aam / 空地 atgm / 火箭 rockets / 炸弹 bombs …）
    # 容器按它引用的弹药递归（fix336：weapon_trigger 自己沿 blk 递归，带深度/环检测）。
    # loader 用 svc.pkg.aces 的实时树：嵌套容器可能是本次内存里刚新建的，不在磁盘归档。
    _aces_tree = W.weapon_aces_tree_loader(svc.pkg.aces)
    trig = W.weapon_trigger(src_tree, src_rel, loader=_aces_tree)
    is_container = W.weapon_category(src_tree, src_rel) == "container"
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
            # 模板优先级（fix336：同 blk → 同「容器/单体」+ 同弹药类别 + 同弹药族 + 同 trigger + emitter 合适）：
            #  1) 已装着源弹药的那个预设（图标/改装件/挂点数量最准）；
            #  2) 复合挂架（container）必须优先抄 container 预设：挂架的 emitter 是「挂架发射
            #     节点」（EF-2000 的 spear_launcher_002 / pylon_brimstone_002），与单体弹的
            #     emitter（1000lb_mk_83_002）不是一回事；照抄单体炸弹骨架会把挂架摆到炸弹节点上。
            #  3) 按「最内层弹药类别（aam/atgm/rocket/bomb…）+ 弹药族（aim_120 / agm_84 / spike…）
            #     + trigger + emitter 合适」打分选最优，不再拿「第一个同 trigger 预设」——
            #     以前 AIM-120D 新预设就因此拿了 AIM-9M 的 iconType、Spike 拿了火箭巢 emitter。
            tmpl, tmpl_same_blk, _src_icon = W.choose_weapon_template(
                presets, src_tree, src_blk, src_rel, trig, is_container, svc.pkg.aces)
            new_preset = W.copy.deepcopy(tmpl)
            _set_str_checked(new_preset, "name", new_id)
            if (not tmpl_same_blk) and _src_icon:
                try:
                    _set_str_checked(new_preset, "iconType", _src_icon)
                except Exception:
                    pass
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
            _set_str_checked(one, "blk", new_rel)
            _set_str_checked(one, "trigger", trig)
            try:
                if W.is_countermeasure_blk(new_rel):
                    _apply_cm_entry(one, new_rel, svc.pkg.aces)
                else:
                    _apply_gunpod_entry(one, new_rel, tree, svc.pkg.aces)
            except Exception:
                pass
            _force_jettison(one, trig, is_container, ch.get("forceJettison"))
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
            _set_str_checked(tmpl_weapon, "blk", new_rel)
            _set_str_checked(tmpl_weapon, "trigger", trig)
            try:
                if W.is_countermeasure_blk(new_rel):
                    _apply_cm_entry(tmpl_weapon, new_rel, svc.pkg.aces)
                else:
                    _apply_gunpod_entry(tmpl_weapon, new_rel, tree, svc.pkg.aces)
            except Exception:
                pass
            # 旧格式同样统一标外挂+可抛（AAM/ATGM/炸弹/火箭/容器）
            _force_jettison(tmpl_weapon, trig, is_container, ch.get("forceJettison"))
            try:
                nems = [W.gvt(e) for e in W.all_of(nt, "emitter")]
                if nems:
                    _set_str_checked(tmpl_weapon, "emitter", nems[0])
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
            _set_str_checked(preset_entry, "name", new_id)
            _set_str_checked(preset_entry, "blk", preset_rel)
            try:
                preset_entry.pop(Name.of("reqModification"), None)
            except Exception:
                pass
            wc_node = W.first(preset_entry, "weaponConfig")
            if isinstance(wc_node, dict):
                for _k2 in list(wc_node.keys()):
                    del wc_node[_k2]
                cfg_w = W.DictSection()
                _set_str_checked(cfg_w, "blk", new_rel)
                _set_float_checked(cfg_w, "amountPerTier", 1.0)
                _icon = ""
                try:
                    _nnode = W.first(nt, "bomb")
                    if not isinstance(_nnode, dict):
                        _nnode = W.rocket_of(nt)
                    if isinstance(_nnode, dict):
                        _icon = str(W.gvt(_nnode, "iconType") or "")
                except Exception:
                    _icon = ""
                if not _icon:
                    _icon = _src_icon   # fix336：容器/弹药自身 iconType 兜底（不再像 AIM-9M 模板）
                if _icon:
                    _set_str_checked(cfg_w, "iconType", _icon)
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
                _set_bool_checked(src_entry, "isWeaponForCustomSlot", True)
                _set_int_checked(src_entry, "weaponmask", int(_mask or 0))
                _mm = W.num_plain(W.gv(_node, "mass")) if isinstance(_node, dict) else None
                if _mm:
                    _set_float_checked(src_entry, "totalBombRocketMass", float(_mm))
                    _set_int_checked(src_entry, "totalBombCount", 1)
                _yy = W.num_plain(W.gv(_node, "explosiveMass")) if isinstance(_node, dict) else None
                if _yy:
                    _set_int_checked(src_entry, "weaponDamage", int(round(float(_yy) * 100)))
                if "aam" in _bt:
                    _set_str_checked(src_entry, "aamGuidanceType", "default")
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
                        _set_int_checked(ent, "weaponmask", int(mask))
                        if "aam" in bt and W.gvt(ent, "aamGuidanceType") is None:
                            _set_str_checked(ent, "aamGuidanceType", "default")
                    one_mass = W.num_plain(W.gv(node, "mass")) if isinstance(node, dict) else None
                    one_yield = W.num_plain(W.gv(node, "explosiveMass")) if isinstance(node, dict) else None
                    if one_mass:
                        # 复合挂架（container）一次挂 N 枚子炸弹 → 质量按子发数计
                        _set_float_checked(ent, "totalBombRocketMass",
                                    float(one_mass) * max(1, sub_count))
                    if is_container:
                        _set_int_checked(ent, "totalBombCount", int(max(1, sub_count)))
                    if one_yield:
                        _set_int_checked(ent, "weaponDamage", int(round(float(one_yield) * 100)))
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
                        _set_int_checked(np, "weaponmask", int(mask))
                    if "aam" in bt:
                        _set_str_checked(np, "aamGuidanceType", "default")
                    one_mass = W.num_plain(W.gv(node_d, "mass")) if isinstance(node_d, dict) else None
                    one_yield = W.num_plain(W.gv(node_d, "explosiveMass")) if isinstance(node_d, dict) else None
                    _set_int_checked(np, "totalBombCount", int(max(1, mount_count)))
                    if one_mass:
                        _set_float_checked(np, "totalBombRocketMass",
                                    float(one_mass) * max(1, mount_count))
                    if one_yield:
                        _set_int_checked(np, "weaponDamage", int(round(float(one_yield) * 100)))
                    # 自定义预设不该被改装件门槛挡掉
                    try:
                        np.pop(Name.of("reqModification"), None)
                    except Exception:
                        pass
                    # 普通整机预设行是「免费行」：原版 13353 条全是 value=0、且**不带**
                    # maxCount/validIfBought。maxCount 会被 wp_get_weapon_max_count 读走，
                    # 对局按「0/30」判弹药不足 → respawn.nut 弹 zero_ammo_warning 拒绝出击。
                    # 只有 value>0 的可购买挂载才允许带这两个字段。
                    _set_int_checked(np, "value", 0)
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
    # ---- d) 光学制导武器的载具导引头 optics：见 seeker_optics.py
    # GROM-B→JH-7 的反馈：只挂武器/改 emitter 不够；载具缺 gunnerOpticFps/TV2
    # (name=GROM_B) 时导引头相机看到机身/全黑。这里自动从同弹原生载具补。
    optics = ensure_seeker_optics(store, unit, new_rel, source_rel=src_rel)
    return {"blk": src_rel, "newRel": new_rel, "newId": new_id,
            "attached": attached, "wpcost": wkey, "newBlk": new_rel, "presetName": (new_id if attached else None),
            # 这次挂载写进了游戏挂载列表（aces 预设 + char wpcost）
            "mountedPoints": max(1, mount_count),
            "mountState": "已挂载 %d 个挂点（游戏内可见）" % max(1, mount_count),
            "containerState": "已写入容器",
            "optics": optics}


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
                            _set_int_checked(row, "totalBombCount", cnt)
                            _set_float_checked(row, "totalBombRocketMass", mass)
                            _set_int_checked(row, "weaponmask", mask)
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
                _set_str_checked(wnode, "blk", new_blk)
                # fix362：换成干扰物吊舱时还要补 trigger=countermeasures / bullets / bulletsCartridge 等
                try:
                    if W.is_countermeasure_blk(new_blk):
                        _apply_cm_entry(wnode, new_blk, svc.pkg.aces)
                    else:
                        _apply_gunpod_entry(wnode, new_blk, tree, svc.pkg.aces)
                except Exception:
                    pass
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
                if W.is_countermeasure_blk(new_blk):
                    try:
                        _set_bool_checked(W.first(ws2, new_key), "hasCountermeasures", True)
                    except Exception:
                        pass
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
    # 换挂架/换弹同样要保证新弹的光学 seeker 有载具 optics；见 seeker_optics.py。
    optics = ensure_seeker_optics(store, unit, new_blk, source_rel=new_blk)
    return {"blk": urel, "old": old_blk, "new": new_blk, "replaced": replaced,
            "oldKey": old_key, "newKey": new_key, "optics": optics}
