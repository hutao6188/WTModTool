# -*- coding: utf-8 -*-
"""kind 域：crossnation（3 个）—— 从 server.py 的 Store._kind_* 机械搬出。

由 tools/split_backend.py 生成（阶段 B），勿手改。重新生成：
    python tools/split_backend.py --phase B --domain crossnation
"""
from ..registry import register_kind
from ..services import for_kind
from ..core import (_set_int_checked, _set_str_checked)  # task-16：字段写入过 schema 校验
from ..core import (
    BRANCH_BY_CLASS, N, Name, W, _cache_drop, _write_catalog_copy, _write_store_pack,
)


@register_kind('cross_nation_copy', groups=(), needs=('catalog', 'pkg', 'preset'))
def cross_nation_copy(store, ch):
    """跨国复制（防御性包装）：预检 id/catalog 可写 → 事务执行 → 失败回滚 aces/wpcost/shop。

    修复：「复制到一半 catalog 写失败，留下半复制（有车体、没 catalog/shop）」。
    """
    svc = for_kind(store, ('catalog', 'pkg', 'preset'), 'cross_nation_copy')
    unit = str(ch.get("unit") or "")
    country = str(ch.get("country") or "")
    if not country:
        raise KeyError("缺 country")
    if not country.startswith("country_"):
        country = "country_" + country
    new_id = str(ch.get("newId") or "").strip().lower() or (
        unit + "_" + country.replace("country_", ""))
    # ---- 预检 1：目标 id 不能已存在（aces / wpcost / catalog / shop 四处）
    aces = svc.pkg.aces
    existing = {p for p in aces.paths()}
    if any(p.lower().endswith("/%s.blk" % new_id) for p in existing):
        raise KeyError(f"新 id 已存在（aces 里已有 {new_id}.blk）；先删掉旧副本再复制")
    wc = svc.pkg.char.load(W.WPC)
    if W.first(wc, new_id) is not None:
        raise KeyError(f"新 id 已存在（wpcost 里已有 {new_id}）")
    shop0 = svc.pkg.char.load("config/shop.blk")
    def _shop_has(tree, key):
        for _ck in tree.keys():
            _cat = tree[_ck][0] if isinstance(tree[_ck], list) else tree[_ck]
            if not isinstance(_cat, dict):
                continue
            for _bk in _cat.keys():
                _kv = _cat[_bk][0] if isinstance(_cat[_bk], list) else _cat[_bk]
                _rng = _kv.get(Name.of("range")) if isinstance(_kv, dict) else None
                _rs = _rng if isinstance(_rng, list) else ([_rng] if _rng else [])
                for _r in _rs:
                    if isinstance(_r, dict) and any(str(k).lower() == key for k in _r.keys()):
                        return True
        return False
    if _shop_has(shop0, new_id):
        raise KeyError(f"新 id 已存在（shop.blk 里已有 {new_id}）")
    try:
        _cat_path = W.GAME / "data" / "unit-catalog.json"
        if _cat_path.is_file():
            _cat = json.loads(_cat_path.read_text(encoding="utf-8-sig"))
            if new_id in {str(k).lower() for k in (_cat.get("units") or {}).keys()}:
                raise KeyError(f"新 id 已存在（unit-catalog 里已有 {new_id}）")
    except KeyError:
        raise
    except Exception:
        pass
    # ---- 预检 2：catalog 必须可写（否则先写 aces 再失败 = 半复制）
    try:
        _tmp_probe = (W.GAME / "data" / "_wt_write_probe.tmp")
        _tmp_probe.write_bytes(b"")
        _tmp_probe.unlink()
    except Exception as e:
        raise KeyError("data/unit-catalog.json 不可写（游戏目录只读/被占用）：%r；"
                       "已取消跨国复制，未做任何修改" % (e,))
    # ---- 事务：快照 wpcost/shop + aces 成员表，失败回滚
    wc_snap = W.copy.deepcopy(wc)
    shop_snap = W.copy.deepcopy(shop0)
    try:
        return _cross_nation_copy_impl(store, ch)
    except Exception as e:
        try:
            svc.pkg.char.put(W.WPC, wc_snap)
            svc.pkg.char.put("config/shop.blk", shop_snap)
        except Exception:
            pass
        try:
            for p in list(aces.paths()):
                if p not in existing:
                    aces.remove_new(p)
        except Exception:
            pass
        raise KeyError("跨国复制失败，已回滚（aces/wpcost/shop）：%r" % (e,))


def _cross_nation_copy_impl(store, ch):
    """跨国复制：把载具复制成新 id 放进指定国家的科技树（改国籍/跨国编队）。

        步骤：① aces 复制机体 blk + fm blk（+performance）→ 新 id；
              ② char wpcost 复制条目并改 country；
              ③ char shop.blk 在目标国家分支的 range 里加一条（带 rank）；
              ④ 记进 _cross_nation.json，便于一键移除。
        """
    svc = for_kind(store, ('catalog', 'pkg', 'preset'), 'cross_nation_copy')
    unit = ch["unit"]
    country = str(ch.get("country") or "").strip()
    if not country:
        raise KeyError("缺 country")
    if not country.startswith("country_"):
        country = "country_" + country
    wc = svc.pkg.char.load(W.WPC)
    src = W.first(wc, unit)
    if not isinstance(src, dict):
        raise KeyError(f"wpcost 里没有 {unit}")
    branch = ch.get("branch") or BRANCH_BY_CLASS.get(W.gvt(src, "unitClass") or "", "aviation")
    new_id = str(ch.get("newId") or "").strip().lower() or (
        unit + "_" + country.replace("country_", ""))
    if W.first(wc, new_id) is not None:
        raise KeyError(f"{new_id} 已存在")
    rank = ch.get("rank")
    # ① aces：复制载具机体文件（飞机在 flightmodels，坦克/舰船在 units/*/）
    copied = []
    src_blk = None
    for u in (svc.catalog.units or []):
        if str(u.get("id") or "") == unit:
            src_blk = u.get("blk")
            break
    if not src_blk:
        for q in svc.pkg.aces.paths():
            if q.endswith("/%s.blk" % unit):
                src_blk = q
                break
    if not src_blk:
        raise KeyError(f"找不到 {unit} 的机体文件")
    src_blk = svc.pkg.aces.resolve(src_blk) or src_blk
    dname = src_blk.rsplit("/", 1)[0]
    main_dst = dname + "/" + new_id + ".blk"
    svc.pkg.aces.put_new(main_dst, W.copy.deepcopy(svc.pkg.aces.load(src_blk)))
    copied.append(main_dst)
    # 飞机额外复制 fm + performance（与主 blk 同父目录下 fm/、performance/ 子目录）
    if src_blk.startswith("gamedata/flightmodels/"):
        for sub in ("fm", "performance"):
            r2 = svc.pkg.aces.resolve("gamedata/flightmodels/%s/%s.blk" % (sub, unit))
            if r2:
                dst2 = "gamedata/flightmodels/%s/%s.blk" % (sub, new_id)
                svc.pkg.aces.put_new(dst2, W.copy.deepcopy(svc.pkg.aces.load(r2)))
                copied.append(dst2)
    if not copied:
        raise KeyError(f"找不到 {unit} 的机体文件")
    # ② wpcost：复制条目 + 改国籍
    ent = W.copy.deepcopy(src)
    _set_str_checked(ent, "country", country)
    if rank not in (None, ""):
        _set_int_checked(ent, "rank", int(float(rank)))
    # 删研发限制：reqAir 前置、研发点、训练费、解锁层级都去掉，
    # 否则它会带着原版的研发链（还会指向原国家的机），进不了高级栏。
    for _f in ("reqAir", "reqExp", "trainCost", "train2Cost", "train3Cost_gold",
               "train3Cost_exp", "needBuyToOpenNextInTier1", "needBuyToOpenNextInTier2",
               "needBuyToOpenNextInTier3", "needBuyToOpenNextInTier4"):
        try:
            ent.pop(Name.of(_f), None)
        except Exception:
            pass
    # 高级载具标记：离线游戏看 unit-catalog 的 normalResearch/gift/gold，
    # wpcost 里不再加 gift（否则 isStandardResearchUnit 会判成非研发车而隐藏）
    wc[Name.of(new_id)] = [ent]
    svc.pkg.char.put(W.WPC, wc)
    # ②.5 data/unit-catalog.json（离线游戏商店/科技树数据源）
    _cat_res = _write_catalog_copy(unit, new_id, country, rank)
    try:
        _pack_res = _write_store_pack(new_id, country, rank,
                                       W.gv(src, "value"), W.gv(src, "battleRating"), N.display(unit))
    except Exception:
        _pack_res = {}
    # ③ shop.blk：写进目标国该分支的「高级载具」块（range 列表最后一块）。
    #    访问方式照搬 clone_vehicle.py（Name.of 键 + cat[0]/kv[0] 解包 + deepcopy 模板），
    #    手搓 {rank,reqAir} 节点会在序列化时丢失，deepcopy 现有条目才可靠。
    shop = svc.pkg.char.load("config/shop.blk")
    target_range = None
    for _nk, _cat in shop.items():
        if str(_nk) != country:
            continue
        _cats = _cat[0] if isinstance(_cat, list) else _cat
        _kv = _cats.get(Name.of(branch))
        if _kv is None:
            continue
        _kv = _kv[0] if isinstance(_kv, list) else _kv
        _ranges = _kv.get(Name.of("range"))
        if not _ranges:
            continue
        _ranges = list(_ranges) if isinstance(_ranges, (list, tuple)) else [_ranges]
        if _ranges:
            target_range = _ranges[0]   # 主研发线（块0），不是高级块
        break
    if target_range is None:
        raise KeyError(f"shop 里找不到 {country}/{branch}")
    _tmpl = None
    for _k in target_range.keys():
        _tmpl = target_range[_k][0] if isinstance(target_range[_k], list) else target_range[_k]
        break
    _entry = W.copy.deepcopy(_tmpl) if _tmpl is not None else {}
    _set_int_checked(_entry, "rank", int(float(rank)) if rank not in (None, "") else 1)
    target_range[Name.of(new_id)] = [_entry]
    svc.pkg.char.put("config/shop.blk", shop)
    svc.preset.invalidate_shop_tree()
    _cache_drop("techtree")   # 内存里改了 shop.blk → 科技树磁盘缓存必须失效
    # ③.5 UI 图片（loose 覆盖）：资料卡/科技树/HUD 图标
    ui_files, ui_warnings = _copy_ui_images(unit, new_id)
    # ④ 清单
    items = svc.catalog.cross_load()
    items.append({"id": new_id, "unit": unit, "country": country,
                  "branch": branch, "rank": rank, "files": copied,
                  "uiFiles": ui_files})
    svc.catalog.cross_save(items)
    out = {"crossId": new_id, "country": country, "branch": branch,
           "files": copied, "uiFiles": ui_files}
    if ui_warnings:
        out["warnings"] = ui_warnings
    return out




_UI_IMAGES = (("tanks/%s.avif", "tex.vromfs.bin"),
              ("units/%s.ddsx", "atlases.vromfs.bin"),
              ("gameuiskin/%s_ico.svg", "atlases.vromfs.bin"))


def _copy_ui_images(unit, new_id, game_root=None):
    """跨国复制时同时生成三张 loose UI 图（母体有才复制；失败仅 warning）。"""
    from pathlib import Path as _P
    g = _P(game_root) if game_root else W.GAME
    ui = g / "client" / "ui"
    written, warnings = [], []
    pkgs = {}
    for rel_t, container in _UI_IMAGES:
        try:
            src = ui / (rel_t % unit)
            raw = src.read_bytes() if src.is_file() else None
            if raw is None:
                if container not in pkgs:
                    name = "tex" if container.startswith("tex") else "atlases"
                    pkg = W.Package(name, g / "client" / "ui" / container)
                    pkg.open()
                    pkgs[container] = pkg
                raw = pkgs[container].raw(rel_t % unit)
            if raw is None:
                warnings.append("母体没有 %s，跳过" % (rel_t % unit))
                continue
            dst = ui / (rel_t % new_id)
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(raw)
            written.append(str(dst.relative_to(g)))
        except Exception as exc:
            warnings.append("%s 复制失败：%r" % (rel_t % new_id, exc))
    for pkg in pkgs.values():
        try:
            pkg.close()
        except Exception:
            pass
    return written, warnings


def _remove_ui_images(unit, game_root=None):
    from pathlib import Path as _P
    g = _P(game_root) if game_root else W.GAME
    removed = []
    for rel_t, _c in _UI_IMAGES:
        p = g / "client" / "ui" / (rel_t % unit)
        try:
            if p.is_file():
                p.unlink()
                removed.append(str(p.relative_to(g)))
        except Exception:
            pass
    return removed


@register_kind('cross_nation_fix_tree', groups=(), needs=('catalog', 'pkg', 'preset'))
def cross_nation_fix_tree(store, ch):
    """把 _cross_nation.json 里已有副本补写进目标国高级载具块（幂等）。

        旧版本复制只写了 wpcost、没写 shop，导致副本存在但树上/游戏里看不到。
        """
    svc = for_kind(store, ('catalog', 'pkg', 'preset'), 'cross_nation_fix_tree')
    shop = svc.pkg.char.load("config/shop.blk")
    wc = svc.pkg.char.load(W.WPC)

    fixed = []
    # fix266：ledger（data/_cross_nation.json）里有、但 vehicles.json 缺的副本 → 先补回再渲染
    try:
        _ents = svc.effects._cross_mod_load()
        _have = {str(e.get("id") or "").lower() for e in _ents if isinstance(e, dict)}
        _missing = []
        for _it in svc.catalog.cross_load():
            _cid = str(_it.get("id") or "")
            if not _cid or _cid.lower() in _have:
                continue
            _missing.append({"id": _cid, "src": str(_it.get("unit") or ""),
                             "base": str(_it.get("unit") or ""),
                             "country": str(_it.get("country") or ""), "gold": 0,
                             "page": str(_it.get("branch") or "army"),
                             "rank": _it.get("rank"), "native": "",
                             "exclusive_text": (str(_it.get("exclusiveText") or "")
                                                or svc.effects.CROSS_EXCLUSIVE_TEXT),
                             "new_release_badge": True})
        if _missing:
            _ents = _ents + _missing
        # 旧条目修复：按当前 schema 重新渲染 vehicles.json（补 country/economySource/树位 + 存档 owned）
        svc.effects._cross_mod_save(_ents)
    except Exception:
        pass
    try:
        _schema_new = svc.effects._cross_mod_probe().get("schema") == "new"
    except Exception:
        _schema_new = False
    for it in svc.catalog.cross_load():
        cid = it.get("id")
        if not cid:
            continue
        ent = W.first(wc, cid)
        if not isinstance(ent, dict):
            continue
        rank = W.gv(ent, "rank")
        rank = int(float(rank)) if rank is not None else 1
        target_range = None
        for _nk, _cat in shop.items():
            if str(_nk) != it["country"]:
                continue
            _cats = _cat[0] if isinstance(_cat, list) else _cat
            _kv = _cats.get(Name.of(it["branch"]))
            if _kv is None:
                continue
            _kv = _kv[0] if isinstance(_kv, list) else _kv
            _ranges = _kv.get(Name.of("range"))
            if not _ranges:
                continue
            _ranges = list(_ranges) if isinstance(_ranges, (list, tuple)) else [_ranges]
            if _ranges:
                target_range = _ranges[-1]
            break
        if target_range is None:
            continue
        if any(str(k) == cid for k in target_range.keys()):
            continue
        _tmpl = None
        for _k in target_range.keys():
            _tmpl = target_range[_k][0] if isinstance(target_range[_k], list) else target_range[_k]
            break
        _entry = W.copy.deepcopy(_tmpl) if _tmpl is not None else {}
        _set_int_checked(_entry, "rank", rank)
        _set_str_checked(_entry, "reqAir", "")
        target_range[Name.of(cid)] = [_entry]
        # 同步写 data/unit-catalog.json（**仅 0.9.5 旧 schema**；新 schema 由 mod_loader 装入，
        # 写进去会让 mod_loader.install 的 `name in catalog` 校验失败 → 整包加载失败）
        if not _schema_new:
            try:
                _write_catalog_copy(it.get("unit"), cid, it.get("country"), rank)
            except Exception:
                pass
        fixed.append(cid)
    svc.pkg.char.put("config/shop.blk", shop)
    svc.preset.invalidate_shop_tree()
    _cache_drop("techtree")   # 内存里改了 shop.blk → 科技树磁盘缓存必须失效
    return {"fixed": fixed}


@register_kind('cross_nation_remove', groups=(), needs=('catalog', 'effects', 'pkg', 'preset'))
def cross_nation_remove(store, ch):
    """撤销一次跨国复制（从科技树/账本/机体文件里删掉）。"""
    svc = for_kind(store, ('catalog', 'pkg', 'preset'), 'cross_nation_remove')
    cid = str(ch.get("id") or ch.get("crossId") or "").strip().lower()
    rec = svc.catalog.cross_find(cid)
    if not rec:
        # 账本（data/_cross_nation.json）缺失/不同步时，回退到 Mod/wt_cross_nation/vehicles.json
        ent = next((e for e in svc.effects._cross_mod_load()
                    if str(e.get("id") or "").lower() == cid), None)
        if isinstance(ent, dict):
            try:
                spec = svc.effects._cross_mod_spec(ent)
            except Exception:
                spec = {}
            rec = {"id": cid, "unit": ent.get("base") or spec.get("src") or "",
                   "country": ent.get("country") or spec.get("country") or "",
                   "branch": spec.get("page") or "army",
                   "files": [ent.get("nativeFile")] if ent.get("nativeFile") else []}
    if not rec:
        raise KeyError(f"清单里没有 {cid}（data/_cross_nation.json 与 Mod/wt_cross_nation/vehicles.json 都没有）")
    shop = svc.pkg.char.load("config/shop.blk")
    cnode = W.first(shop, rec["country"])
    bnode = W.first(cnode, rec["branch"]) if isinstance(cnode, dict) else None
    rng = W.first(bnode, "range") if isinstance(bnode, dict) else None
    if isinstance(rng, dict):
        rng.pop(Name.of(cid), None)
        svc.pkg.char.put("config/shop.blk", shop)
        svc.preset.invalidate_shop_tree()
        _cache_drop("techtree")   # 内存里改了 shop.blk → 科技树磁盘缓存必须失效
    wc = svc.pkg.char.load(W.WPC)
    wc.pop(Name.of(cid), None)
    svc.pkg.char.put(W.WPC, wc)
    for f in rec.get("files") or []:
        try:
            svc.pkg.aces.remove_new(f)
        except Exception:
            pass
    ui_removed = _remove_ui_images(cid)
    items = [x for x in svc.catalog.cross_load() if x.get("id") != cid]
    svc.catalog.cross_save(items)
    # fix266：清 profile 里的 owned/unlocked/modifications/crew 引用（先备份）
    prof_clean = None
    try:
        prof_clean = svc.effects._profile_remove_ids([cid])
    except Exception as e:
        prof_clean = {"ok": False, "error": repr(e)}
    return {"removed": cid, "uiRemoved": ui_removed, "profileClean": prof_clean}
