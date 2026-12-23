# -*- coding: utf-8 -*-
"""挂载光学制导武器时，自动补齐载具的 `gunnerOpticFps` 光学设备。

2026-12-23 反馈（JH-7 + GROM-B）：
  工具把 GROM-B 挂到歼轰-7 后，导弹能挂、能锁地、能发射，但导引头视角看到机身蒙皮/全黑。
  根因是弹体 `rocket/gunnerOpticsName=GROM_B`，而载具单位 blk
  `gamedata/flightmodels/<unit>.blk` 的 `gunnerOpticFps` 里没有 `name=GROM_B` 的设备；
  改 emitter / ShowNodes / pylonEjectionVel / trigger 都治不好。

本模块在硬点编辑给某台载具挂上带 `gunnerOpticsName` 的武器（含容器递归到子弹药）后：
  1. 找出武器所有 `gunnerOpticsName`；
  2. 载具 unit blk（以及 fm blk，若该机习惯把 optics 放 fm）已有同名 optics → 不动；
  3. 否则从 **同弹原生载具** 的 `gunnerOpticFps` 中复制同名条目。
     候选由 char wpcost 的 weapons 键反查（原生就能挂这个武器/容器的机种）；
     再用载具模型节点名校验条目的 `head`（避免把 donor 的相机挂到不存在的骨骼上）。
  4. 找不到 donor / head 不兼容 → 不硬造 optics，返回 warning 让界面/日志提示。

只改 unit blk 的 `gunnerOpticFps`，不动 emitter/ShowNodes/trigger 等挂载字段。
已在 `hardpoint_add_ammo`（新增挂载）与 `hardpoint_replace`（换挂架/改挂）后调用。
"""

import copy

from ...core import Name, W, note
from ...services import for_kind


def _unwrap(v):
    """blk 的子块/向量值常是单元素 list；迭代 dict 时按需拆掉。"""
    if isinstance(v, (list, tuple)) and len(v) == 1:
        return v[0]
    return v


def _text(v):
    v = _unwrap(v)
    v = getattr(v, "value", v)
    return str(v) if v is not None else ""


def _optics_entries(tree):
    """{key: (entry_dict, entry_name)}；没有 gunnerOpticFps / 非 dict → {}。"""
    out = {}
    go = W.first(tree, "gunnerOpticFps") if isinstance(tree, dict) else None
    if not isinstance(go, dict):
        return out
    for k, v in go.items():
        e = _unwrap(v)
        if isinstance(e, dict):
            out[str(k)] = (e, _text(W.first(e, "name")))
    return out


def _iter_gunner_optics_names(node):
    """从一棵武器树（容器或弹药 blk）里递归找所有 gunnerOpticsName。"""
    if isinstance(node, dict):
        for k, v in node.items():
            if str(k) == "gunnerOpticsName":
                nm = _text(v)
                if nm:
                    yield nm
            yield from _iter_gunner_optics_names(v)
    elif isinstance(node, (list, tuple)):
        for v in node:
            yield from _iter_gunner_optics_names(v)


def collect_weapon_optics_names(svc, weapon_rel):
    """武器（含容器 → 子弹药 blk 引用）需要的所有载具 optics 名（去重保序）。"""
    names = []
    seen = set()

    def add_tree(tree):
        for nm in _iter_gunner_optics_names(tree):
            if nm not in seen:
                seen.add(nm)
                names.append(str(nm))

    # 容器自身可能没有 gunnerOpticsName，必须递归到它引用的真实弹药（如
    # rs_lau_117_grom_b.blk → rs_grom_b.blk）。mount_ammo_node 会按 blk 引用递归。
    try:
        add_tree(svc.pkg.aces.load(weapon_rel))
    except Exception:
        pass
    try:
        _node, sub_tree = svc.ammo.mount_ammo_node(weapon_rel)
        if sub_tree is not None:
            add_tree(sub_tree)
    except Exception:
        pass
    return names


def _target_model_nodes(store, unit):
    """目标载具模型全部节点名（小写 set）；读不到 → None（=未知）。"""
    # hardpoint_add_ammo 刚在 validate_weapon_chain 里解过同一台机的模型节点；
    # 优先复用，避免同一次 save 里重复解 GRP（首轮冷缓存可能多花数秒）。
    last = getattr(store, "_last_model_nodes", None)
    if isinstance(last, tuple) and len(last) == 2 and str(last[0]) == str(unit):
        return last[1]
    try:
        return store._model_node_names(unit)
    except Exception:
        return None


def _air_unit_ids(svc):
    out = []
    for u in (svc.catalog.units or []):
        if not isinstance(u, dict):
            continue
        if str(u.get("kind") or "") not in ("air", "helicopter"):
            continue
        uid = str(u.get("id") or "")
        if uid:
            out.append(uid)
    return out


def _native_carriers(svc, weapon_keys):
    """wpcost 里 weapons 带这些武器键的机种（原生就能挂该武器/容器的载具）。"""
    keys = {str(k) for k in (weapon_keys or []) if k}
    if not keys:
        return []
    try:
        wc = svc.pkg.char.load(W.WPC)
    except Exception:
        return []
    if not isinstance(wc, dict):
        return []
    # wpcost 的 unit key（如 j_22m1a）→ unit id。大部分相等，少部分不同，这里按
    # store.wpcost_key() 建反表；只收 air/helicopter，避开坦克。
    by_wkey = {}
    for uid in _air_unit_ids(svc):
        try:
            wk = svc.unit.wpcost_key(uid)
        except Exception:
            wk = None
        if wk:
            by_wkey[str(wk).lower()] = uid
    out = []
    seen = set()
    for k, v in wc.items():
        uid = by_wkey.get(str(k).lower())
        if not uid or uid in seen:
            continue
        ws = W.first(_unwrap(v), "weapons")
        if not isinstance(ws, dict):
            continue
        for key in keys:
            if W.first(ws, key) is not None:
                seen.add(uid)
                out.append(uid)
                break
    return out


def _find_donor(svc, target_unit, optics_name, candidates, target_nodes):
    """从候选机种里找一个有同名 optics 且 head 在目标模型里存在的 donor。

    返回 (donor_unit, donor_key, entry_dict) 或 None。
    """
    for uid in candidates:
        if uid == target_unit:
            continue
        try:
            _rel, tree = svc.unit.tree(uid)
        except Exception:
            continue
        for k, (entry, nm) in _optics_entries(tree).items():
            if nm != optics_name:
                continue
            head = _text(W.first(entry, "head"))
            if target_nodes is not None and (not head or head.lower() not in target_nodes):
                # donor 的相机骨骼在目标模型里不存在 → 不能用，继续找下一台。
                continue
            return uid, k, entry
    return None


def _has_name_in_tree(tree, optics_name):
    return any(nm == optics_name for _e, nm in _optics_entries(tree).values())


def _unique_key(go, wanted):
    used = {str(k).lower() for k in go.keys()} if isinstance(go, dict) else set()
    base = str(wanted or "TV2")
    key = base
    n = 2
    while key.lower() in used:
        key = "%s_%d" % (base, n)
        n += 1
    return key


def ensure_seeker_optics(store, unit, weapon_rel, source_rel=None):
    """确保 unit 的载具 optics 有 weapon_rel 所需的 gunnerOpticsName。

    返回 {"names": [...], "added": [...], "matched": [...], "warnings": [...]}。
    不抛异常给调用方（缺 optics 不应让挂载操作失败）；异常转成 warnings。
    """
    out = {"names": [], "added": [], "matched": [], "warnings": []}
    try:
        svc = for_kind(store, ("pkg", "unit", "ammo", "catalog"), "seeker_optics")
        names = collect_weapon_optics_names(svc, weapon_rel)
        out["names"] = list(names)
        if not names:
            return out
        urel, old_utree = svc.unit.tree(unit)
        if not isinstance(old_utree, dict):
            out["warnings"].append("找不到 %s 的单位 blk，无法补 gunnerOpticFps" % unit)
            return out

        # 该机可能把 optics 放在 fm blk（部分机型）；先检查，避免重复补。
        fm_tree = None
        try:
            fm_rel, _tried = svc.unit.fm_rel(unit)
            if fm_rel:
                fm_tree = svc.pkg.aces.load(fm_rel)
        except Exception:
            fm_tree = None

        # 目标机已有就跳过；没有的记下来。注意用 in-memory 树（caller 可能刚刚
        # 把新挂载 put 进来，读同一份 Package 树即可看到）。
        missing = []
        for nm in names:
            if _has_name_in_tree(old_utree, nm) or _has_name_in_tree(fm_tree, nm):
                out["matched"].append(nm)
            else:
                missing.append(nm)
        if not missing:
            return out

        utree = copy.deepcopy(old_utree)
        target_nodes = _target_model_nodes(store, unit)

        # donor 候选：先按原生能挂同一武器/容器的机种（wpcost weapons）；没有
        # 再按 optics 名的全库扫描（慢，但只发生在用户自制克隆弹等情况）。
        weapon_keys = []
        for rel in (source_rel, weapon_rel):
            if not rel:
                continue
            try:
                from ...core import wpcost_weapon_key
                k = wpcost_weapon_key(rel)
                if k and k not in weapon_keys:
                    weapon_keys.append(k)
            except Exception:
                pass
        candidates = _native_carriers(svc, weapon_keys)
        if not candidates:
            # 兜底：只加载候选直到找到。全量 1665 台约 30s，所以只在 wpcost
            # 查不到原生载具时走；对本反馈的 GROM-B 不走这里（j_22m1a 命中）。
            candidates = _air_unit_ids(svc)

        go = W.first(utree, "gunnerOpticFps")
        if not isinstance(go, dict):
            go = None

        for nm in missing:
            hit = _find_donor(svc, unit, nm, candidates, target_nodes)
            if hit is None:
                out["warnings"].append(
                    "没有找到可用的 gunnerOpticFps（name=%s）；导引头视角仍可能异常" % nm)
                continue
            donor_uid, donor_key, entry = hit
            if go is None:
                go = W.DictSection()
                utree[Name.of("gunnerOpticFps")] = [go]
            new_key = _unique_key(go, donor_key)
            go[Name.of(new_key)] = [copy.deepcopy(entry)]
            out["added"].append({"name": nm, "key": new_key,
                                 "donor": donor_uid, "donorKey": donor_key})
            note("导引头 optics：%s 缺 %s → 从原生 %s/%s 复制 gunnerOpticFps/%s"
                 % (unit, nm, donor_uid, donor_key, new_key))

        if out["added"]:
            svc.pkg.aces.put(urel, utree)
        return out
    except Exception as e:
        out["warnings"].append("自动补导引头 optics 失败：%r" % (e,))
        try:
            note("自动补导引头 optics 失败 %s: %r" % (unit, e))
        except Exception:
            pass
        return out
