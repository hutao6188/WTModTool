# -*- coding: utf-8 -*-
"""app/kinds/loadout/rack.py —— A1 机械拆分（kind 函数体逐字符未改）。"""

from ...registry import register_kind, resolve as _resolve_kind
from ...services import for_kind
from ...core import (_set_float_checked, _set_int_checked, _set_str_checked)  # task-16：字段写入过 schema 校验
from ...core import (
    Int, Name, PRESET_IMAGE, PROGRAM_DIR, W, _PRESET_STRIP, _ammo_key_from_blk, _cache_drop,
    _preset_ammo_masks, _preset_base_mask, _preset_blk_dir, _preset_default_group,
    _preset_empty_tree, _preset_entries, _preset_entry_by_name, _preset_is_group,
    _preset_mask_of, _preset_new_sum_weapons, _preset_new_weapon, _preset_slot_valid,
    _preset_validate_name, _preset_weapon_match, _preset_weapon_template, copy, note,
    wpcost_weapon_key,
)
import re as _re


# ---------------------------------------------------------------- fix296：套娃 id/回滚助手
_NR_ID_BAD = _re.compile(r"[^a-z0-9_-]+")
_NR_LEGACY_GNAME = _re.compile(r"taowa_?\d+$")


def _nr_base_from_group(group):
    """用户填的编组名 → 合法容器 id 前缀（小写 ASCII，只留 [a-z0-9_-]，≤44 字符）。"""
    b = _NR_ID_BAD.sub("_", str(group or "").strip().lower()).strip("_-")
    b = _re.sub(r"_+", "_", b)
    if len(b) > 44:
        b = b[:44].rstrip("_-")
    return b


def _nr_id_used(aces, rec_ids, rec_rels, i, taken=None):
    if taken and i in taken:
        return True
    rel = "gamedata/weapons/containers/%s.blk" % i
    try:
        if aces.resolve(rel):
            return True
    except Exception:
        pass
    if i.lower() in rec_ids:
        return True
    return any(r.endswith("/" + i.lower() + ".blk") for r in rec_rels)


def _nr_unique_id(aces, rec_ids, rec_rels, base_id, taken=None):
    """自动生成的 id 撞名 → 加 `_(2)`、`_(3)`… 直到唯一（fix296，用户要求：不要报错让用户换）。"""
    cand = base_id
    n = 1
    while _nr_id_used(aces, rec_ids, rec_rels, cand, taken):
        n += 1
        cand = "%s_(%d)" % (base_id, n)
        if n > 500:
            raise KeyError("id %s 已被占用太多，无法自动加 _(N) 后缀" % base_id)
    return cand, (n > 1)


def _nr_resolve_ids(aces, effects, base, layers, slots):
    """解析这批要新建的容器 id：链容器 `<base>_<layers>_<n>`、每挂点副本 `<base>_s<si>`。
    任一与 aces/配方清单/本批已选 id 撞名 → 该 id 加 `_(2)`/`_(3)`… 直到唯一
    （如 zz_taowa_2_1 → zz_taowa_2_1_(2) → zz_taowa_2_1_(3)）。返回 (chain_ids, slot_ids, dup_list)。"""
    try:
        recs = effects.mod_weapon_recipes() or {}
        rec_ids = {str((r or {}).get("id") or "").lower() for r in recs.values() if isinstance(r, dict)}
        rec_rels = {str(k or "").lower() for k in recs.keys()}
    except Exception:
        rec_ids, rec_rels = set(), set()
    taken = set()
    dup = []
    chain_ids = []
    for n in range(layers + 1):
        want = "%s_%d_%d" % (base, layers, n + 1)
        got, duped = _nr_unique_id(aces, rec_ids, rec_rels, want, taken)
        taken.add(got)
        chain_ids.append(got)
        if duped:
            dup.append((want, got))
    slot_ids = {}
    for si in slots:
        want = "%s_s%d" % (base, si)
        got, duped = _nr_unique_id(aces, rec_ids, rec_rels, want, taken)
        taken.add(got)
        slot_ids[si] = got
        if duped:
            dup.append((want, got))
    return chain_ids, slot_ids, dup


def _nr_pick_group(ws, utree, requested):
    """编组名：先校格式（非法直接报错），撞名（wpcost weapons / blk weapon_presets /
    大小写变体 / 弹药键）→ 自动加 `_(2)`/`_(3)`… 后缀而不是失败。返回最终编组名。"""
    base = str(requested or "").strip()
    if not base:
        raise KeyError("缺少编组名")
    _preset_validate_name({}, base)          # 空 ws → 只校验格式/custom_presets/_default
    cand = base
    for i in range(2, 500):
        ok = True
        try:
            _preset_validate_name(ws, cand)
        except Exception:
            ok = False
        if ok:
            try:
                if _preset_entry_by_name(utree, cand) is not None:
                    ok = False
            except Exception:
                pass
        if ok:
            return cand
        suf = "_(%d)" % i
        cand = base[:max(1, 80 - len(suf))] + suf
    raise KeyError("编组名冲突过多：%s（请换个名字）" % base)


def _nr_snapshot(store, svc, rels, wc, wkey):
    """套娃动手前的快照：aces 成员集合 + 会被就地改的已有树 + wpcost 本车节点 + 配方清单。"""
    aces = store.aces
    char = store.char
    p = PROGRAM_DIR / "_custom_weapons.json"
    # fix336（P0 3.1）：启动时 install.boot() 把 _mod_weapons 置 None；旧代码
    # `set(store._mod_weapons) if hasattr(...)` 直接 set(None) → TypeError，首次「一键套娃」必崩。
    # 统一走 store._mod_weapon_set()/_mod_weapon_recipes()（惰性加载 _custom_weapons.json）。
    try:
        _recipes = dict(store._mod_weapon_recipes())
    except Exception:
        _recipes = None
    try:
        _wset = set(store._mod_weapon_set())
    except Exception:
        try:
            _wraw = getattr(store, "_mod_weapons", None)
            _wset = set(_wraw) if _wraw is not None else None
        except Exception:
            _wset = None
    snap = {"paths": set(aces.paths()), "trees": {}, "recipesText": None,
            "recipesExisted": p.is_file(),
            "recipesDict": _recipes,
            "weaponsSet": _wset,
            "wc": wc, "wkey": str(wkey), "wpcNode": None,
            "wpcAct": None, "wpcEdited": False}
    try:
        snap["recipesText"] = p.read_text(encoding="utf-8")
    except Exception:
        pass
    for rel in (rels or []):
        try:
            act = aces.resolve(rel) or rel
            snap["trees"][act] = [copy.deepcopy(aces.load(act)), act in aces.edited]
        except Exception:
            pass
    try:
        wn = W.first(wc, str(wkey))
        if isinstance(wn, dict):
            snap["wpcNode"] = copy.deepcopy(wn)
    except Exception:
        pass
    try:
        act = char.resolve(W.WPC) or W.WPC
        snap["wpcAct"] = act
        snap["wpcEdited"] = act in char.edited
    except Exception:
        pass
    return snap


def _nr_rollback(store, snap):
    """套娃失败回滚：删本次新增 aces 成员 + 还原就地改过的树 + 还原 wpcost 节点 + 还原配方清单。"""
    aces = store.aces
    char = store.char
    try:
        new_rels = sorted(set(aces.paths()) - snap["paths"])
    except Exception:
        new_rels = []
    for rel in new_rels:
        try:
            aces.remove_new(rel)
        except Exception:
            try:
                aces.drop(rel)
            except Exception:
                pass
    for act, pair in (snap.get("trees") or {}).items():
        try:
            tree, was = pair
            if was:
                aces.put(act, tree)
            else:
                aces._trees[act] = tree
                aces.edited.pop(act, None)
        except Exception:
            pass
    try:
        if snap.get("wpcNode") is not None:
            wc = snap["wc"]
            wc[Name.of(str(snap["wkey"]))] = [snap["wpcNode"]]
            act = snap.get("wpcAct")
            if snap.get("wpcEdited") and act:
                char.put(act, wc)
            elif act:
                char._trees[act] = wc
                char.edited.pop(act, None)
    except Exception:
        pass
    try:
        p = PROGRAM_DIR / "_custom_weapons.json"
        if snap.get("recipesExisted") and snap.get("recipesText") is not None:
            p.write_text(snap["recipesText"], encoding="utf-8")
        elif not snap.get("recipesExisted") and p.is_file():
            try:
                p.unlink()
            except Exception:
                pass
    except Exception:
        pass
    for attr, val in (("_mod_recipes", snap.get("recipesDict")),
                      ("_mod_weapons", snap.get("weaponsSet"))):
        try:
            if val is None:
                if attr == "_mod_weapons":
                    # fix336：快照时若本来没有可用的 _mod_weapons（None）→ 回滚回 None（不 delattr），
                    # 下次 _mod_weapon_set() 会惰性重算。
                    setattr(store, attr, None)
                elif hasattr(store, attr):
                    delattr(store, attr)
            else:
                setattr(store, attr, val)
        except Exception:
            pass
    try:
        store._mod_mounts = None
    except Exception:
        pass
    for cn in ("ammo_library", "ammo_catalog"):
        try:
            _cache_drop(cn)
        except Exception:
            pass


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
    svc = for_kind(store, ('pkg', 'preset', 'effects'), 'nest_rack')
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
    # fix296：id 前缀不再固定用 zz_taowa —— 显式 baseId 优先，否则用「用户填的编组名」派生；
    # 编组名/容器 id 撞名时自动加后缀（不再直接失败），且失败会回滚半成品（见下方 try/except）。
    base_arg = "".join(c for c in str(ch.get("baseId") or "") if c.isalnum() or c in "_-")
    group_req = str(ch.get("groupName") or "").strip() or ("%s_nest_%d" % (unit, layers))
    wc, wkey, ws = svc.preset.ctx(unit)
    urel, utree, _wps0 = svc.preset.air_ctx(unit)
    # fix296：过滤「空挂点」——WeaponSlots 里该 slot 一条 WeaponPreset 都没有 = 没有挂载模板/发射
    # 节点（如 F-15EX 的 slot 9）：直接挂会落到整机预设分支 → 后续 set_ammo 找不到挂点预设而失败。
    # 这里跳过并回报 skippedSlots（不存在的挂点号仍直接报错，不动任何数据）。
    _skip_slots = []
    _wsl0 = W.first(utree, "WeaponSlots")
    if isinstance(_wsl0, dict):
        _avail = {}
        for _sl in W.all_of(_wsl0, "WeaponSlot"):
            if isinstance(_sl, dict):
                _avail[W.num_plain(W.gv(_sl, "index"))] = sum(
                    1 for _pr in W.all_of(_sl, "WeaponPreset") if isinstance(_pr, dict))
        _eff = []
        for si in slots:
            if si not in _avail:
                raise KeyError("挂点 %s 不存在（该机 WeaponSlots 里没有这个 index）" % si)
            if _avail.get(si, 0) <= 0:
                _skip_slots.append(si)
            else:
                _eff.append(si)
        if not _eff:
            raise KeyError("要挂的挂点在该机都是空挂点（没有挂载预设，无法挂载）：%s"
                           % ", ".join(str(x) for x in slots))
        slots = _eff
    group = _nr_pick_group(ws, utree, group_req)
    # id 前缀：显式 baseId 优先；否则用「用户填的编组名」派生（不再固定 zz_taowa）
    base = _nr_base_from_group(base_arg or group_req) or "zz_taowa"
    # 每个自动生成的 id 撞名 → 加 _(2)/_(3)… 直到唯一（用户要求：自动生成 id 用 _(N)，不要报错让用户换）
    chain_ids, slot_ids, _dup_ids = _nr_resolve_ids(svc.pkg.aces, svc.effects, base, layers, slots)
    # 快照（失败回滚用）：rack 母体 / 机体 blk / 可能被复用的同名预设文件 / 本车 wpcost 节点 / 配方清单
    _snap_rels = [rrel, urel]
    _preset_rel_guess = _preset_blk_dir(utree) + group + ".blk"
    try:
        if svc.pkg.aces.find(_preset_rel_guess):
            _snap_rels.append(_preset_rel_guess)
    except Exception:
        pass
    snap = _nr_snapshot(store, svc, _snap_rels, wc, wkey)

    try:
        # ---- ① 逐层套容器：chain[0]=最内层(引用目标弹)，最后一个=外层
        chain = []
        prev = arel
        for n in range(layers + 1):
            nid = chain_ids[n]
            r = _resolve_kind("custom_weapon")[1](store, {"unit": unit, "blk": rrel, "newId": nid, "mode": "conv",
                                          "isContainer": True, "refBlk": prev, "bullets": per})
            new_rel = r.get("newRel")
            if not new_rel:
                raise KeyError("内层容器 %s 创建失败" % nid)
            _resolve_kind("rack_set_ammo")[1](store, {"unit": unit, "rackBlk": new_rel,
                                      "ammoBlk": prev, "bullets": per})
            prev = new_rel
            chain.append(new_rel)
        outer = prev

        # ---- ② 新建空编组（不碰 default）
        _resolve_kind("preset_group_new")[1](store, {"unit": unit, "name": group, "ammos": {}})

        # ---- ③ 逐挂点：复制成品容器 → 挂上 → 写进新编组
        mounted = []
        for si in slots:
            nid = slot_ids[si]
            ad = _resolve_kind("hardpoint_add_ammo")[1](store, {"unit": unit, "blk": outer,
                                                "newId": nid, "slotIndex": si})
            am = ad.get("newBlk") or outer
            _resolve_kind("preset_group_set_ammo")[1](store, {"unit": unit, "name": group, "ammo": am,
                                              "slot": si, "preset": ad.get("presetName") or "",
                                              "delta": 1})
            mounted.append({"slot": si, "blk": am, "preset": ad.get("presetName") or ""})
    except Exception as _e:
        # 失败不留半成品：本次创建的容器/预设文件/挂点预设/编组/wpcost 行/配方全部回滚
        try:
            _nr_rollback(store, snap)
            note("一键套娃失败，已回滚本次创建的全部容器/编组/配方：%r" % (_e,))
        except Exception as _re_e:
            note("一键套娃失败，回滚也出错（请检查 pending / 重启工具重开归档）：%r / %r" % (_e, _re_e))
        raise
    per_slot = per ** (layers + 1)
    _notes = ["已套 %d 层：每挂点 %d×%d^%d = %d 发；编组 %s 已建好（原厂 default 未动）"
              % (layers + 1, per, per, layers, per_slot, group)]
    _renamed = (group != group_req) or bool(_dup_ids)
    if group != group_req:
        _notes.append("编组名 %s 已存在 → 自动改名为 %s" % (group_req, group))
    if _dup_ids:
        _shown = "、".join("%s→%s" % (a, b) for a, b in _dup_ids[:4])
        _notes.append("自动生成的 id 撞名 → 已按 _(N) 加后缀：%s%s"
                      % (_shown, (" 等 %d 个" % len(_dup_ids)) if len(_dup_ids) > 4 else ""))
    if _skip_slots:
        _notes.append("挂点 %s 在该机没有挂载预设（空挂点）→ 已跳过"
                      % ",".join(str(x) for x in _skip_slots))
    return {"group": group, "groupRequested": group_req, "renamed": bool(_renamed),
            "idPrefix": base, "duplicateIds": [{"base": a, "used": b} for a, b in _dup_ids],
            "layers": layers, "rack": rrel, "ammo": arel,
            "chain": chain, "perSlot": per, "perSlotTotal": per_slot,
            "slots": slots, "skippedSlots": _skip_slots, "mounted": mounted,
            "total": per_slot * len(slots),
            "note": "；".join(_notes)}


@register_kind('nest_cleanup', groups=('ammo',), needs=('pkg', 'preset', 'effects'))
def nest_cleanup(store, ch):
    """清理旧版「一键套娃」默认命名空间的残留（fix296）。

    旧版把中间容器 id 固定成 `zz_taowa_<层>_<n>` / 每挂点副本 `zz_taowa_s<挂点>`（更早是
    `zz_taowa<层>_s<挂点>`）、默认编组 `<unit>_taowa_<层>`，且失败不回滚 → 配方清单/aces/wpcost
    会留 orphan 条目（配方一留，custom_weapon 的唯一性检查就把下一次套娃顶回去）。
    这里只清「旧默认命名空间」：
      * 配方 id / 容器文件名以 prefix（默认 zz_taowa）开头（aces containers + 配方清单）；
      * 编组名含 taowa 或引用 prefix 容器/挂点预设的旧编组（blk weapon_presets 条目 + 预设文件）
        + 其 WeaponSlots 里前缀同名挂点 WeaponPreset + wpcost 行/custom_presets 子项；
    删掉的容器/配方走 custom_weapon_remove（进回收站可恢复）；幂等（第二次全 0）。
    新方案（fix296）用编组名当 id 前缀、失败回滚，不再产生这类残留。
    """
    svc = for_kind(store, ('pkg', 'preset', 'effects'), 'nest_cleanup')
    prefix = "".join(c for c in str(ch.get("prefix") or "zz_taowa").strip().lower()
                     if c.isalnum() or c in "_-") or "zz_taowa"
    out = {"prefix": prefix, "recipes": [], "containers": [], "groups": [], "presetFiles": [],
           "mountPresets": [], "wpcostKeys": [], "units": [],
           "cleaned": {"recipesRemoved": 0, "containersRemoved": 0, "groupsRemoved": 0,
                       "mountPresetsRemoved": 0, "presetFilesRemoved": 0, "wpcostKeysRemoved": 0},
           "note": ""}
    aces = svc.pkg.aces
    C = svc.pkg.char
    wc = C.load(W.WPC)

    def _is_prefix(s):
        return str(s or "").strip().lower().startswith(prefix)

    def _is_taowa_name(s):
        sl = str(s or "").strip().lower()
        return sl.startswith(prefix) or ("taowa" in sl)

    # ---- 候选单位：wpcost 里带 taowa 痕迹的载具（旧套娃必经 wpcost 登记）
    cand_units = []
    for uk in list(wc.keys()):
        u = W.first(wc, uk)
        ws = W.first(u, "weapons") if isinstance(u, dict) else None
        if not isinstance(ws, dict):
            continue
        hit = any("taowa" in str(k).lower() for k in ws.keys())
        if not hit:
            cp = W.first(ws, "custom_presets")
            if isinstance(cp, dict):
                for sl in W.all_of(cp, "slot"):
                    if any("taowa" in str(k).lower() for k in sl.keys()):
                        hit = True
                        break
        if hit:
            cand_units.append(str(uk))

    # ---- ① 单位：旧编组 + 挂点 WeaponPreset + wpcost 行
    for unit in cand_units:
        try:
            u_wc, wkey, ws = svc.preset.ctx(unit)
        except Exception:
            continue
        blk_changed = False
        wpc_changed = False
        urel = None
        utree = None
        try:
            urel, utree, _wps_u = svc.preset.air_ctx(unit)
        except Exception:
            urel = None
        unit_groups = []
        if isinstance(utree, dict):
            wps = W.first(utree, "weapon_presets")
            if isinstance(wps, dict):
                keep = []
                removed = False
                for e in W.all_of(wps, "preset"):
                    if not isinstance(e, dict):
                        continue
                    nm = str(W.gvt(e, "name") or "")
                    sblk = str(W.gvt(e, "blk") or "")
                    legacy = _is_taowa_name(nm)
                    if not legacy and sblk:
                        try:
                            prel = aces.resolve(sblk)
                            if prel:
                                ptt = aces.load(prel)
                                for w in W.all_of(ptt, "Weapon"):
                                    if not isinstance(w, dict):
                                        continue
                                    if _is_prefix(W.gvt(w, "preset")) or _is_prefix(W.gvt(w, "blk")):
                                        legacy = True
                                        break
                        except Exception:
                            pass
                    if legacy:
                        removed = True
                        unit_groups.append(nm)
                        out["groups"].append({"unit": unit, "name": nm, "blk": sblk})
                        try:
                            if sblk:
                                prel = aces.resolve(sblk)
                                if prel:
                                    out["presetFiles"].append(str(prel))
                        except Exception:
                            pass
                    else:
                        keep.append(e)
                if removed:
                    wps[Name.of("preset")] = keep
                    blk_changed = True
            # 挂点里的旧 WeaponPreset（名字以 prefix 开头，如 zz_taowa1_s1）
            wsl = W.first(utree, "WeaponSlots")
            if isinstance(wsl, dict):
                for sl in W.all_of(wsl, "WeaponSlot"):
                    if not isinstance(sl, dict):
                        continue
                    prs = W.all_of(sl, "WeaponPreset")
                    keep = []
                    rm = 0
                    for pr in prs:
                        if not isinstance(pr, dict):
                            continue
                        pn = str(W.gvt(pr, "name") or "")
                        if _is_prefix(pn):
                            rm += 1
                            out["mountPresets"].append(
                                {"unit": unit, "slot": W.num_plain(W.gv(sl, "index")), "preset": pn})
                        else:
                            keep.append(pr)
                    if rm:
                        sl[Name.of("WeaponPreset")] = keep
                        blk_changed = True
        # wpcost：旧编组行 / containers_<prefix> 行 / custom_presets 的旧挂点预设
        gnames = {n for n in unit_groups}
        for k in list(ws.keys()):
            ks = str(k)
            if ks == "custom_presets":
                continue
            kl = ks.lower()
            if (ks in gnames) or _is_prefix(kl) or kl.startswith("containers_" + prefix):
                ws.pop(k, None)
                out["wpcostKeys"].append({"unit": unit, "key": ks})
                wpc_changed = True
        cp = W.first(ws, "custom_presets")
        if isinstance(cp, dict):
            for sl in W.all_of(cp, "slot"):
                if not isinstance(sl, dict):
                    continue
                for k in list(sl.keys()):
                    ks = str(k)
                    if ks == "index":
                        continue
                    if _is_prefix(ks):
                        sl.pop(k, None)
                        out["wpcostKeys"].append(
                            {"unit": unit, "preset": ks, "slot": W.num_plain(W.gv(sl, "index"))})
                        wpc_changed = True
        if blk_changed and urel:
            aces.put(urel, utree)
            if unit not in out["units"]:
                out["units"].append(unit)
        if wpc_changed:
            C.put(W.WPC, wc)
            if unit not in out["units"]:
                out["units"].append(unit)

    # ---- ② 删旧预设文件（模板/条目都已删；文件只会是旧套娃建的）
    seen_pf = []
    for rel in out["presetFiles"]:
        if rel in seen_pf:
            continue
        seen_pf.append(rel)
        try:
            if aces.find(rel):
                aces.remove_new(rel)
                out["cleaned"]["presetFilesRemoved"] += 1
        except Exception:
            pass

    # ---- ③ 删旧容器（aces containers 里前缀同名的）与旧配方（配方 id 前缀同名的）
    rels = set()
    try:
        recs = svc.effects.mod_weapon_recipes() or {}
    except Exception:
        recs = {}
    for rel, r in list(recs.items()):
        rid = str((r or {}).get("id") or "") if isinstance(r, dict) else ""
        stem = str(rel or "").lower().rsplit("/", 1)[-1]
        if stem.endswith(".blk"):
            stem = stem[:-4]
        if _is_prefix(rid) or _is_prefix(stem):
            rels.add(str(rel).lower())
            out["recipes"].append({"rel": str(rel), "id": rid})
    try:
        cont_paths = [str(p) for p in aces.paths()
                      if str(p).lower().startswith("gamedata/weapons/containers/")]
    except Exception:
        cont_paths = []
    for p in cont_paths:
        stem = str(p).lower().rsplit("/", 1)[-1]
        if stem.endswith(".blk"):
            stem = stem[:-4]
        if _is_prefix(stem):
            rels.add(str(p).lower())
            out["containers"].append(str(p))
    for rel in sorted(rels):
        try:
            _resolve_kind("custom_weapon_remove")[1](store, {"rel": rel})
        except Exception as e:
            note("清理旧套娃条目失败（%s）：%r" % (rel, e))
    out["cleaned"]["recipesRemoved"] = len(out["recipes"])
    out["cleaned"]["containersRemoved"] = len(out["containers"])
    out["cleaned"]["groupsRemoved"] = len(out["groups"])
    out["cleaned"]["mountPresetsRemoved"] = len(out["mountPresets"])
    out["cleaned"]["wpcostKeysRemoved"] = len(out["wpcostKeys"])
    try:
        _cache_drop("ammo_library", "ammo_catalog")
    except Exception:
        pass
    c = out["cleaned"]
    out["note"] = ("已清理旧套娃残留：配方 %d、容器 %d、编组 %d、挂点预设 %d、预设文件 %d、wpcost 行 %d"
                   "（旧容器/配方进回收站，可在「自制武器→回收站」恢复）；保存并安装后生效。"
                   % (c["recipesRemoved"], c["containersRemoved"], c["groupsRemoved"],
                      c["mountPresetsRemoved"], c["presetFilesRemoved"], c["wpcostKeysRemoved"]))
    return out


@register_kind('rack_set_ammo', groups=('ammo',), needs=('catalog', 'pkg', 'unit', 'effects'))
def rack_set_ammo(store, ch):
    """改复合挂架（container）引用的弹药 = 改 container blk 的 blk 字段。
        这是「修改」挂架的子集弹药（挂架的 children），不是新建预设。"""
    svc = for_kind(store, ('catalog', 'pkg', 'unit', 'effects'), 'rack_set_ammo')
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
    _set_str_checked(tree, "blk", ar)
    try:
        _at = svc.pkg.aces.load(ar)
        def _at_loader(_r):
            try:
                _rr = svc.pkg.aces.resolve(_r)
                return svc.pkg.aces.load(_rr) if _rr else None
            except Exception:
                return None
        _trig = W.weapon_trigger(_at, ar, loader=_at_loader)
        if _trig:
            _set_str_checked(tree, "trigger", _trig)
        _icon = (W.gvt(_at, "iconType") or "")
        if not _icon:
            _rn = W.rocket_of(_at) or W.first(_at, "bomb")
            _icon = W.gvt(_rn, "iconType") if isinstance(_rn, dict) else ""
        if _icon:
            _set_str_checked(tree, "iconType", _icon)
    except Exception:
        pass
    svc.pkg.aces.put(rel, tree)
    # 可选：同时改发数（bullets）——「全部换成 ×8 联装」这类需求。
    # fix336（3.4）：统一走 set_container_bullets → bullets + amountPerTier
    # + wpcost totalBombCount/totalBombRocketMass + _default 孪生一次写全。
    _b = ch.get("bullets")
    container_sync = None
    if _b not in (None, ""):
        try:
            container_sync = svc.effects.set_container_bullets(rel, int(float(_b)), unit=ch.get("unit"))
        except Exception as _e:
            container_sync = {"error": repr(_e)}
            try:      # 兜底：至少把顶层 bullets 写上（旧行为），其余账目由下面 wpcost 块部分补
                _set_int_checked(tree, "bullets", int(float(_b)))
                svc.pkg.aces.put(rel, tree)
            except Exception:
                pass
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
                _set_int_checked(entry, "totalBombCount", int(n))
                if one_mass:
                    _set_float_checked(entry, "totalBombRocketMass", float(one_mass) * n)
                if mask:
                    _set_int_checked(entry, "weaponmask", mask)
                svc.pkg.char.put(W.WPC, wc)
                synced = {"key": key, "count": int(n), "mask": mask}
        except Exception as _e:
            synced = {"error": repr(_e)}
    return {"rack": rel, "old": old, "ammo": ar, "wpcost": synced,
            "containerSync": container_sync}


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
        _set_float_checked(ws, f, float(n))
        wrote.append("%s=%d" % (f, n))
    if not wrote:
        raise KeyError("没有要写的挂载重量上限")
    svc.pkg.aces.put(rel, t)
    return {"blk": rel, "wrote": wrote}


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
            _set_int_checked(e, f, int(float(ch[f])))
    if ch.get("mass_per_sec") not in (None, ""):
        _set_float_checked(e, "mass_per_sec", float(ch["mass_per_sec"]))
    if ch.get("reqModification") not in (None, ""):
        _set_str_checked(e, "reqModification", ch["reqModification"])
    sw = W.first(e, "sum_weapons")
    if isinstance(sw, dict) and ch.get("sum_weapons"):
        for gun_key, val in ch["sum_weapons"].items():
            if W.first(sw, gun_key) is not None:
                _set_int_checked(sw, gun_key, int(float(val)))
    svc.pkg.char.put(W.WPC, wc)
    return {"wpcost": wkey, "preset": ch["preset"]}
