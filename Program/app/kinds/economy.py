# -*- coding: utf-8 -*-
"""kind 域：economy（6 个）—— 从 server.py 的 Store._kind_* 机械搬出。

由 tools/split_backend.py 生成（阶段 B），勿手改。重新生成：
    python tools/split_backend.py --phase B --domain economy
"""
from ..registry import register_kind
from ..services import for_kind
from ..core import (_set_int_checked, _set_str_checked)  # task-16：字段写入过 schema 校验
from ..core import (
    BRANCH_BY_CLASS, COUNTRY_MANIFEST, Name, W, _cache_drop, _write_catalog_br,
    _write_wpcost_br, json,
)


@register_kind('br', groups=('economy',), needs=('pkg', 'unit'))
def br(store, ch):
    """分房权重：**两份数据**都要写，否则会出现「右上角分房是新值、载具卡片还是旧值」。

        1) data/unit-catalog.json —— 分房匹配 / 收益 / 研发（明文 JSON，走 _write_catalog_br）
        2) char.vromfs.bin → config/wpcost.blk 的 economicRank* —— **载具卡片 / 科技树显示**
           按 _write_catalog_br 实际写入的 BR 反算（BR = round(economicRank / 3 + 1, 1)）。
           找不到该载具 / 没有对应模式字段时只回 note（catalog 已经写了），不判失败。

        ch["bym"] = {模式: {子模式: 值}} 是 battleRatingsByMode 的**独立**字段
        （陆历 army.realistic / 陆战全真 army.simulator / 海战 fleet.*），
        只写传进来的项，不会和顶层 battleRatings 联动。
        """
    svc = for_kind(store, ('pkg', 'unit'), 'br')
    r = _write_catalog_br(ch["unit"], {
        "rank": ch.get("rank"),
        "battleRating": ch.get("battleRating"),
        "arcade": ch.get("arcade"),
        "realistic": ch.get("realistic"),
        "simulator": ch.get("simulator"),
        "bym": ch.get("bym") or {},
    })
    upd = (r or {}).get("brUpdates") or {}
    if upd:
        # wpcost 只在内存里改（char.edited），装机时随 char.vromfs.bin 一起落盘
        key_hint = None
        try:
            key_hint = svc.unit.wpcost_key(ch["unit"])
        except Exception:
            key_hint = None
        try:
            r["wpcost"] = _write_wpcost_br(svc.pkg.char, ch["unit"], upd, key_hint=key_hint)
        except Exception as e:
            r["wpcost"] = {"ok": False,
                           "note": "写 wpcost 失败，只写了 catalog（卡片显示未同步）：%s" % e}
        # note 提到行级 notes：前端 flushPendingEdits 会把它 toast 出来，别让用户以为卡面也一起改了
        wp_note = (r.get("wpcost") or {}).get("note")
        if wp_note:
            r.setdefault("notes", []).append(wp_note)
    return r


@register_kind('vehicle_economy', groups=('economy',), needs=('pkg',))
def vehicle_economy(store, ch):
    """改载具经济：value(银狮价) / reqExp(研发点) / trainCost / costGold(金币，
        None 或 0 = 非金币机)。传 delFields 可删字段（如 ['costGold']）。"""
    svc = for_kind(store, ('pkg',), 'vehicle_economy')
    unit = ch["unit"]
    wc = svc.pkg.char.load(W.WPC)
    ent = W.first(wc, unit)
    if not isinstance(ent, dict):
        raise KeyError(f"wpcost 里没有 {unit}")
    _FIELDS = {
        "rewardMulArcade": "float", "rewardMulHistorical": "float", "rewardMulSimulation": "float",
        "expMul": "float", "economicRank": "int",
        "repairCostArcade": "int", "repairCostHistorical": "int", "repairCostSimulation": "int",
        "repairCostPerMinArcade": "int", "repairCostPerMinHistorical": "int", "repairCostPerMinSimulation": "int",
        "repairCostFullUpgradedArcade": "int", "repairCostFullUpgradedHistorical": "int",
        "repairCostFullUpgradedSimulation": "int",
        "repairTimeHrsArcade": "float", "repairTimeHrsHistorical": "float", "repairTimeHrsSimulation": "float",
        "repairTimeHrsNoCrewArcade": "float", "repairTimeHrsNoCrewHistorical": "float",
        "repairTimeHrsNoCrewSimulation": "float",
        "train3Cost_gold": "int",
    }
    fields = ch.get("fields") or {}
    _forbid = [k for k in fields if k in ("economicRankArcade", "economicRankHistorical", "economicRankSimulation")]
    if _forbid:
        raise KeyError("这些是 BR 的整数编码，不是经济数据：%s —— 请到「权重」页改分跑 BR"
                       % ", ".join(_forbid))
    wrote = []
    for f, typ in _FIELDS.items():
        if f not in fields or fields[f] in (None, ""):
            continue
        if W.gv(ent, f) is None:
            continue
        v = fields[f]
        if typ == "int":
            W.set_int(ent, f, int(round(float(v))))
        else:
            W.set_float(ent, f, float(v))
        wrote.append(f)
    for f in ("value", "reqExp", "trainCost", "train2Cost", "train3Cost_exp", "costGold"):
        if ch.get(f) not in (None, ""):
            _set_int_checked(ent, f, int(float(ch[f])))
            wrote.append(f)
    for f in (ch.get("delFields") or []):
        try:
            ent.pop(Name.of(f), None)
            wrote.append("-" + f)
        except Exception:
            pass
    svc.pkg.char.put(W.WPC, wc)
    return {"unit": unit, "wrote": wrote, "needInstall": bool(wrote)}


@register_kind('tech_tree_add', groups=(), needs=('catalog', 'pkg', 'preset'))
def tech_tree_add(store, ch):
    """把已有载具 id 加进某国科技树的 range（不改文件、不复制载具）。"""
    svc = for_kind(store, ('catalog', 'pkg', 'preset'), 'tech_tree_add')
    unit = ch["unit"]
    country = str(ch.get("country") or "").strip()
    if not country.startswith("country_"):
        country = "country_" + country
    wc = svc.pkg.char.load(W.WPC)
    src = W.first(wc, unit)
    if not isinstance(src, dict):
        raise KeyError(f"wpcost 里没有 {unit}")
    branch = ch.get("branch") or BRANCH_BY_CLASS.get(W.gvt(src, "unitClass") or "", "aviation")
    rank = ch.get("rank")
    shop = svc.pkg.char.load("config/shop.blk")
    _r = svc.catalog.add_to_range(shop, country, branch, unit,
                            rank=rank, premium=bool(ch.get("premium")))
    svc.pkg.char.put("config/shop.blk", shop)
    svc.preset.invalidate_shop_tree()
    _cache_drop("techtree")   # 内存里改了 shop.blk → 科技树磁盘缓存必须失效
    return {"added": unit, "country": country, "branch": branch, "block": _r["block"]}


@register_kind('tech_tree_remove', groups=(), needs=('pkg', 'preset'))
def tech_tree_remove(store, ch):
    """把载具 id 从某国科技树 range 里删掉（不删载具文件）。"""
    svc = for_kind(store, ('pkg', 'preset'), 'tech_tree_remove')
    unit = ch["unit"]
    shop = svc.pkg.char.load("config/shop.blk")
    hit = 0
    for cname in list(shop.keys()):
        cnode = W.first(shop, cname)
        if not isinstance(cnode, dict):
            continue
        for br in list(cnode.keys()):
            bnode = W.first(cnode, br)
            rng = W.first(bnode, "range") if isinstance(bnode, dict) else None
            if isinstance(rng, dict) and W.first(rng, unit) is not None:
                rng.pop(Name.of(unit), None)
                hit += 1
    if not hit:
        raise KeyError(f"科技树里没有 {unit}")
    svc.pkg.char.put("config/shop.blk", shop)
    svc.preset.invalidate_shop_tree()
    _cache_drop("techtree")   # 内存里改了 shop.blk → 科技树磁盘缓存必须失效
    return {"removed": unit, "count": hit}


@register_kind('change_country', groups=(), needs=('pkg',))
def change_country(store, ch):
    """改国籍：只改 wpcost.country（不碰 shop.blk，载具留在原科技树位置，树不会崩）。"""
    svc = for_kind(store, ('pkg',), 'change_country')
    unit = ch["unit"]
    country = str(ch.get("country") or "").strip()
    if not country:
        raise KeyError("缺 country")
    if not country.startswith("country_"):
        country = "country_" + country
    wc = svc.pkg.char.load(W.WPC)
    ent = W.first(wc, unit)
    if not isinstance(ent, dict):
        raise KeyError(f"wpcost 里没有 {unit}")
    old = W.gvt(ent, "country") or ""
    if old == country:
        raise KeyError(f"{unit} 已经是 {country}")
    _set_str_checked(ent, "country", country)
    svc.pkg.char.put(W.WPC, wc)
    items = []
    try:
        items = json.loads(COUNTRY_MANIFEST.read_text(encoding="utf-8"))
    except Exception:
        items = []
    items = [x for x in items if x.get("unit") != unit]
    items.append({"unit": unit, "from": old, "to": country})
    COUNTRY_MANIFEST.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"unit": unit, "from": old, "to": country}


@register_kind('change_country_restore', groups=(), needs=('pkg',))
def change_country_restore(store, ch):
    """把某载具的国籍恢复成改之前。"""
    svc = for_kind(store, ('pkg',), 'change_country_restore')
    unit = ch["unit"]
    wc = svc.pkg.char.load(W.WPC)
    ent = W.first(wc, unit)
    if not isinstance(ent, dict):
        raise KeyError(f"wpcost 里没有 {unit}")
    items = []
    try:
        items = json.loads(COUNTRY_MANIFEST.read_text(encoding="utf-8"))
    except Exception:
        items = []
    rec = next((x for x in items if x.get("unit") == unit), None)
    old = rec["from"] if rec else (ch.get("from") or "")
    if not old:
        raise KeyError(f"没有 {unit} 的原国籍记录")
    _set_str_checked(ent, "country", old)
    svc.pkg.char.put(W.WPC, wc)
    items = [x for x in items if x.get("unit") != unit]
    COUNTRY_MANIFEST.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"unit": unit, "restored": old}
