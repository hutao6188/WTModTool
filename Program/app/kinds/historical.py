# -*- coding: utf-8 -*-
"""kind 域：history（历史服务年代 → BR 映射 / 回滚）。

- `historical_br`：读 data/historical-years.json（{"<id>": 年份}），
  按 (rankType, rank) 分组，组内按年份线性映射到该组现有 BR 区间，
  再做「年代差 ≥ 8 年 ⇒ BR 差 ≥ 1.0」时间线约束；无年份车保留原值。
  应用前把当前 BR 全量备份到 data/br-backup.json。
- `restore_br`：读 data/br-backup.json 全量回写。

设计口径（fix159/160）：
  * 保 rank，只改 BR，不动研发链；
  * 顶层 battleRating 与 battleRatings.arcade 必须相等（游戏约定）；
  * realistic/simulator 与 battleRatingsByMode 各自保留与顶层的**原差值**；
  * 无年份 / catalog 缺失 → 进 uncovered，不改。
"""
from pathlib import Path

from ..registry import register_kind
from ..core import PROGRAM_DIR, W, _write_catalog_br, _write_wpcost_br, json
from ..services import for_kind

PROGRESS = {"active": False, "doing": "", "done": 0, "total": 0, "label": ""}
RESULT = {"ok": None, "started": False, "applied": 0, "unchanged": 0,
          "uncovered": 0, "restored": 0, "note": "", "error": None}

import threading as _threading


def _progress_set(**kw):
    PROGRESS.update(kw)


YEARS_FILE = "historical-years.json"
BACKUP_FILE = "br-backup.json"
BR_MIN_LIMIT, BR_MAX_LIMIT = 1.0, 15.0
GAP_YEARS = 5
GAP_BR = 1.0


def _data_path(name):
    """BR 备份等运行时数据：跟 catalog 同处（游戏 data/）。"""
    return Path(W.GAME) / "data" / name


def _years_path():
    """年代表是随工具发布的静态数据：优先工具自身 Program/data/，没有再回退游戏 data/。"""
    p = Path(PROGRAM_DIR) / "data" / YEARS_FILE
    if p.is_file():
        return p
    return Path(W.GAME) / "data" / YEARS_FILE


def _load_catalog_units():
    path = Path(W.GAME) / "data" / "unit-catalog.json"
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    units = data.get("units")
    if not isinstance(units, dict):
        raise KeyError("unit-catalog.json 里没有 units 字段")
    return units


def _load_years():
    p = _years_path()
    if not p.is_file():
        raise KeyError("年代表未就绪：Program/data/%s（或游戏 data/%s）不存在（等联网精查产出后灌入即可）"
                       % (YEARS_FILE, YEARS_FILE))
    raw = json.loads(p.read_text(encoding="utf-8-sig"))
    out = {}
    if isinstance(raw, dict):
        for k, v in raw.items():
            try:
                out[str(k).lower()] = int(round(float(v)))
            except (TypeError, ValueError):
                continue
    elif isinstance(raw, list):
        for it in raw:
            if isinstance(it, dict) and it.get("id"):
                try:
                    out[str(it["id"]).lower()] = int(round(float(it.get("year"))))
                except (TypeError, ValueError):
                    continue
    if not out:
        raise KeyError("年代表为空：data/%s 没有可用 id→year" % YEARS_FILE)
    return out


def _base_br(u):
    br = u.get("battleRating")
    if br is None:
        br = (u.get("battleRatings") or {}).get("realistic")
    try:
        return float(br)
    except (TypeError, ValueError):
        return None


def _float_key(u, key, default):
    try:
        return float(u.get(key))
    except (TypeError, ValueError):
        return default




def _sync_units_memory(store, mapping):
    """把新 BR 同步进 STORE.units（/api/units 直接返回它，不重读 catalog）。"""
    units = getattr(store, "units", None)
    if not isinstance(units, list) or not mapping:
        return 0
    n = 0
    for u in units:
        if not isinstance(u, dict):
            continue
        v = mapping.get(str(u.get("id") or "").lower())
        if v is not None:
            u["battleRating"] = v
            n += 1
    return n


def _br_grid(x):
    """游戏 BR 网格 = 1/3 步进（1.0/1.3/1.7/2.0…），保留 1 位小数。"""
    try:
        v = float(x)
    except (TypeError, ValueError):
        v = BR_MIN_LIMIT
    return round(round(v * 3.0) / 3.0, 1)


def _br_grid_above(x):
    """严格大于 x 的最近 BR 网格值（用于「差必须 >2.0」的约束）。"""
    try:
        v = float(x)
    except (TypeError, ValueError):
        v = BR_MIN_LIMIT
    k = int(round(v * 3.0))
    # 网格值是 round(k/3,1)；要「严格大于 x」，逐档加到候选 > x（处理 11.3→11.7 这种）
    while k < 45 and round(k / 3.0, 1) <= v + 1e-9:
        k += 1
    return round(min(BR_MAX_LIMIT, max(BR_MIN_LIMIT, k / 3.0)), 1)


def _year_to_br(year):
    """用户最终分段：二战 1-6、冷战 7.3-12.7、现代 13-15。"""
    y = int(year)
    if y <= 1939:
        return 1.0
    if y <= 1945:
        return 1.0 + (y - 1939) * (5.0 / 6.0)        # 1939-1945: 1.0→6.0
    if y <= 1990:
        return 7.3 + (y - 1946) * (5.4 / 44.0)       # 1946-1990: 7.3→12.7
    if y <= 2025:
        return 13.0 + (y - 1991) * (2.0 / 34.0)      # 1991-2025: 13.0→15.0
    return 15.0

def _naval_year_to_br(rank_type, year):
    """海战独立梯子：远洋 Ship 1900→13.0；近岸 Boat 1900→11.3。海战取消 prewar 例外。"""
    y = int(year)
    if rank_type == "Ship":
        if y <= 1900: return 1.0
        if y <= 1920: return 1.0 + (y - 1900) * (2.0 / 20.0)
        if y <= 1939: return 3.3 + (y - 1921) * (2.0 / 18.0)
        if y <= 1945: return 5.7 + (y - 1939) * (1.3 / 6.0)
        if y <= 1990: return 7.3 + (y - 1946) * (4.4 / 44.0)
        if y <= 2025: return 12.0 + (y - 1991) * (1.0 / 34.0)
        return 13.0
    # Boat 近岸
    if y <= 1900: return 1.0
    if y <= 1920: return 1.0 + (y - 1900) * (0.7 / 20.0)
    if y <= 1939: return 2.0 + (y - 1921) * (1.0 / 18.0)
    if y <= 1945: return 3.3 + (y - 1939) * (2.0 / 6.0)
    if y <= 2025: return 5.7 + (y - 1946) * (5.6 / 79.0)
    return 11.3


def _compute_plan(units, years):
    """全局按服役年代映射 BR（不再按 rank 分组）；rank 完全不动。

    时间线约束：同组/全库内年代差 ≥15 年 ⇒ BR 差 >2.0（保证 ±1.0 分房碰不到），
    按年份升序迭代拉开；无年份车保留原 BR 进 uncovered。
    """
    rows, uncovered = [], []
    for uid, u in units.items():
        if not isinstance(u, dict):
            continue
        y = years.get(str(uid).lower())
        br = _base_br(u)
        if y is None or br is None:
            uncovered.append({"unit": uid, "year": y, "reason": "no_year"})
            continue
        _rt = str(u.get("rankType") or "")
        if _rt in ("Ship", "Boat"):
            # 海战独立梯子（取消 prewar 例外）：一战舰也按年代映射
            rows.append({"id": uid, "year": int(y), "br": br, "u": u,
                         "naval": True,
                         "nv": _br_grid(min(BR_MAX_LIMIT, max(BR_MIN_LIMIT,
                                                              _naval_year_to_br(_rt, int(y)))))})
            continue
        if int(y) < 1939:
            # 一战/间战车：按最终口径**保持原版 BR、完全不参与映射**（当未覆盖处理）
            uncovered.append({"unit": uid, "year": int(y), "reason": "prewar"})
            continue
        rows.append({"id": uid, "year": int(y), "br": br, "u": u})
    rows.sort(key=lambda r: (r["year"], r["id"]))
    vals = []
    for r in rows:
        if r.get("naval"):
            vals.append(r["nv"])
            continue
        v = _br_grid(min(BR_MAX_LIMIT, max(BR_MIN_LIMIT, _year_to_br(r["year"]))))
        vals.append(v)
    # 时间线约束：年差 ≥5 → 最终 BR 差 ≥1.3（网格；±1.0 分房区间不重叠即可）
    # 只对 **≥1939（二战及以后）** 的载具生效：一战/间战车（<1939）保持 1.0，不参与参照，
    # 否则 1917 年的 1.0 会把所有 1932+ 的二战车顶到 ≥3.05。
    post = [i for i, r in enumerate(rows) if r["year"] >= 1939 and not r.get("naval")]
    def _apply_gap(vals, y0, y1, gap, cap=None):
        """仅对 y0..y1 年份段内的车，按「年差 ≥gap ⇒ BR 差 ≥1.3」拉开。"""
        idx = [i for i, r in enumerate(rows) if y0 <= r["year"] <= y1 and not r.get("naval")]
        j = 0
        floor = BR_MIN_LIMIT
        for k, i in enumerate(idx):
            while j < k and rows[i]["year"] - rows[idx[j]]["year"] >= gap:
                floor = max(floor, _br_grid_above(vals[idx[j]] + GAP_BR))
                j += 1
            if vals[i] < floor:
                vals[i] = _br_grid(min(BR_MAX_LIMIT, floor if cap is None else min(cap, floor)))

    # 二战内部：年差≥3 ⇒ ≥1.3；冷战内部：年差≥10 ⇒ ≥1.3
    _apply_gap(vals, 1939, 1945, 3)
    _apply_gap(vals, 1946, 1990, 10, cap=12.7)
    # 1945/1946 边界：1946+ 必须 ≥ max(≤1945)+1.3（网格）
    m45 = max((v for r, v in zip(rows, vals) if r["year"] <= 1945 and not r.get("naval")), default=BR_MIN_LIMIT)
    base = _br_grid_above(m45 + GAP_BR)
    for i, r in enumerate(rows):
        if r["year"] >= 1946 and not r.get("naval") and vals[i] < base:
            vals[i] = _br_grid(min(BR_MAX_LIMIT, base))
    _apply_gap(vals, 1946, 1990, 10, cap=12.7)
    # 1990/1991 边界：现代 ≥ max(1946-1990) 的下一网格（用户允许 0.3；保证现代不低于冷战）
    m90 = max((v for r, v in zip(rows, vals) if 1946 <= r["year"] <= 1990 and not r.get("naval")), default=BR_MIN_LIMIT)
    base2 = _br_grid_above(m90 - 1e-6)
    for i, r in enumerate(rows):
        if r["year"] >= 1991 and not r.get("naval") and vals[i] < base2:
            vals[i] = _br_grid(min(BR_MAX_LIMIT, base2))
    plan = {}
    for r, v in zip(rows, vals):
        u = r["u"]
        top_old = r["br"]
        delta = v - top_old
        brm = u.get("battleRatings") if isinstance(u.get("battleRatings"), dict) else {}
        bym = u.get("battleRatingsByMode") if isinstance(u.get("battleRatingsByMode"), dict) else {}
        # 三个模式（街机/历史/全真）都按服役年代映射 → 统一取同一个历史 BR 值；
        # battleRatingsByMode 的各模式子值同样写这个值（避免模式间差异导致分房区间重叠）。
        plan[r["id"]] = {
            "unit": r["id"], "year": r["year"], "old": top_old, "new": v,
            "realistic": v,
            "simulator": v,
            "bym": {mode: {sub: v for sub in (subs or {}).keys()}
                    for mode, subs in bym.items() if isinstance(subs, dict)},
        }
    return plan, uncovered, {"global": len(plan), "uncovered": len(uncovered)}

def _clamp(v):
    return round(min(BR_MAX_LIMIT, max(BR_MIN_LIMIT, float(v))), 2)


def _backup_all(units):
    path = _data_path(BACKUP_FILE)
    if path.is_file():
        return {"already": True, "path": str(path)}
    snap = {}
    for uid, u in units.items():
        if not isinstance(u, dict):
            continue
        snap[uid] = {
            "battleRating": u.get("battleRating"),
            "battleRatings": dict(u.get("battleRatings") or {}),
            "battleRatingsByMode": json.loads(json.dumps(u.get("battleRatingsByMode") or {})),
        }
    path.write_text(json.dumps(snap, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"already": False, "path": str(path), "units": len(snap)}


def _run_historical_br(store, ch):
    """一键改为历史服役年代权重（保 rank，只改 BR）。"""
    svc = for_kind(store, ('pkg', 'unit'), 'historical_br')
    units = _load_catalog_units()
    years = _load_years()
    plan, uncovered, group_stats = _compute_plan(units, years)
    backup = _backup_all(units)
    applied = unchanged = 0
    errors = []
    _total = len(plan)
    _progress_set(active=True, doing="historical_br", done=0, total=_total, label="改动中")
    _done = 0
    for uid, p in plan.items():
        try:
            if abs(p["new"] - p["old"]) < 0.001:
                unchanged += 1
                continue
            _r = _write_catalog_br(uid, {
                "battleRating": p["new"], "arcade": p["new"],
                "realistic": p["realistic"], "simulator": p["simulator"],
                "bym": p["bym"],
            })
            # 游戏科技树/卡片显示读的是 char wpcost.economicRank*（catalog 只管分房/收益）
            # → 必须用 catalog 实际写入值反算 wpcost（与 _kind_br 同款）。
            _upd = (_r or {}).get("brUpdates") or {}
            if _upd:
                try:
                    _kh = svc.unit.wpcost_key(uid)
                except Exception:
                    _kh = None
                try:
                    _write_wpcost_br(svc.pkg.char, uid, _upd, key_hint=_kh)
                except Exception:
                    pass
            applied += 1
        except Exception as exc:  # 单台失败不影响其它
            errors.append("%s: %r" % (uid, exc))
        _done += 1
        if _done % 100 == 0 or _done == _total:
            _progress_set(active=True, doing="historical_br", done=_done, total=_total,
                          label="改动中")
    uncovered_units = []
    for it in sorted(uncovered, key=lambda x: (str(x.get("reason") or ""), str(x.get("unit")))):
        uid = it.get("unit")
        try:
            nm = store.unit_name(uid)
        except Exception:
            nm = ""
        uncovered_units.append({"id": uid, "name": nm or uid,
                                "year": it.get("year"),
                                "reason": it.get("reason") or "no_year"})
    try:
        _sync_units_memory(store, {uid: p["new"] for uid, p in plan.items()})
    except Exception:
        pass
    _progress_set(active=False, doing="historical_br", done=_total, total=_total, label="完成")
    return {"ok": True, "applied": applied, "unchanged": unchanged,
            "uncovered": len(uncovered), "uncoveredUnits": uncovered_units,
            "total": len(units),
            "groups": group_stats, "backup": backup,
            "errors": errors[:20], "errorCount": len(errors),
            "note": "历史权重已写入 data/unit-catalog.json（%d 台改、%d 台不变、%d 台未覆盖：其中一战/间战 %d 台、无年份 %d 台）"
                    % (applied, unchanged, len(uncovered),
                       sum(1 for x in uncovered if x.get("reason") == "prewar"),
                       sum(1 for x in uncovered if x.get("reason") == "no_year"))}


def _run_restore_br(store, ch):
    """返回现有科技树权重：读 data/br-backup.json 全量回写。"""
    p = _data_path(BACKUP_FILE)
    if not p.is_file():
        raise KeyError("没有 BR 备份（data/%s 不存在）：还没点过「一键改为历史权重」" % BACKUP_FILE)
    svc = for_kind(store, ('pkg', 'unit'), 'restore_br')
    snap = json.loads(p.read_text(encoding="utf-8-sig"))
    if not isinstance(snap, dict) or not snap:
        raise KeyError("BR 备份为空或格式不对：data/%s" % BACKUP_FILE)
    restored = 0
    errors = []
    _total = len(snap)
    _progress_set(active=True, doing="restore_br", done=0, total=_total, label="还原中")
    _done = 0
    for uid, rec in snap.items():
        if not isinstance(rec, dict):
            continue
        try:
            top = rec.get("battleRating")
            if top is None:
                top = (rec.get("battleRatings") or {}).get("arcade")
            if top is None:
                continue
            _br_in = {
                "battleRating": float(top), "arcade": float(top),
                "realistic": (rec.get("battleRatings") or {}).get("realistic"),
                "simulator": (rec.get("battleRatings") or {}).get("simulator"),
                "bym": rec.get("battleRatingsByMode") or {},
            }
            _r2 = _write_catalog_br(uid, _br_in)
            _upd2 = (_r2 or {}).get("brUpdates") or {}
            if _upd2:
                try:
                    _kh2 = svc.unit.wpcost_key(uid)
                except Exception:
                    _kh2 = None
                try:
                    _write_wpcost_br(svc.pkg.char, uid, _upd2, key_hint=_kh2)
                except Exception:
                    pass
            restored += 1
        except Exception as exc:
            errors.append("%s: %r" % (uid, exc))
        _done += 1
        if _done % 100 == 0 or _done == _total:
            _progress_set(active=True, doing="restore_br", done=_done, total=_total, label="还原中")
    try:
        _sync_units_memory(store, {str(uid).lower(): ((rec.get("battleRating") if isinstance(rec, dict) else None))
                                   for uid, rec in snap.items() if isinstance(rec, dict)})
    except Exception:
        pass
    _progress_set(active=False, doing="restore_br", done=_total, total=_total, label="完成")
    return {"ok": True, "restored": restored, "errors": errors[:20],
            "errorCount": len(errors),
            "note": "已按 data/%s 还原 %d 台车的 BR" % (BACKUP_FILE, restored)}


def _bg_run(store, fn, ch, doing):
    PROGRESS.update(active=True, doing=doing, done=0, total=0, label="准备中")
    RESULT.clear()
    RESULT.update({"ok": None, "started": True, "applied": 0, "unchanged": 0,
                   "uncovered": 0, "restored": 0, "note": "后台任务已启动", "error": None})

    def _worker():
        try:
            rep = fn(store, ch)
            RESULT.clear()
            RESULT.update({"ok": bool(rep.get("ok", True)),
                           "started": True,
                           "applied": rep.get("applied", 0),
                           "unchanged": rep.get("unchanged", 0),
                           "uncovered": rep.get("uncovered", 0),
                           "uncoveredUnits": rep.get("uncoveredUnits", []),
                           "restored": rep.get("restored", 0),
                           "note": rep.get("note", ""), "error": None})
        except Exception as exc:
            RESULT.clear()
            RESULT.update({"ok": False, "started": True, "applied": 0, "unchanged": 0,
                           "uncovered": 0, "restored": 0, "error": repr(exc),
                           "note": "后台任务失败：%r" % (exc,)})
        finally:
            PROGRESS.update(active=False, label="完成" if RESULT.get("ok") else "失败")
            try:
                store.hist_result = dict(RESULT)
            except Exception:
                pass

    _threading.Thread(target=_worker, daemon=True, name="hist-" + doing).start()


@register_kind('historical_br', groups=('economy',), needs=('pkg', 'unit'))
def historical_br(store, ch):
    """历史权重：默认后台异步（单次 POST 立即返回），进度/结果走 PROGRESS/RESULT。"""
    if ch.get("sync"):
        return _run_historical_br(store, ch)
    if PROGRESS.get("active"):
        raise KeyError("已有历史权重任务在运行，请等它完成")
    _bg_run(store, _run_historical_br, ch, "historical_br")
    return {"ok": True, "async": True, "started": True,
            "note": "后台开始调整历史 BR；用 /api/status 的 hist 进度，完成后见 histResult"}


@register_kind('restore_br', groups=('economy',), needs=('pkg', 'unit'))
def restore_br(store, ch):
    """返回现有权重：默认后台异步。"""
    if ch.get("sync"):
        return _run_restore_br(store, ch)
    if PROGRESS.get("active"):
        raise KeyError("已有历史权重任务在运行，请等它完成")
    _bg_run(store, _run_restore_br, ch, "restore_br")
    return {"ok": True, "async": True, "started": True,
            "note": "后台开始还原 BR；用 /api/status 的 hist 进度，完成后见 histResult"}
