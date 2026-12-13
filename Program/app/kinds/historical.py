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
from ..core import PROGRAM_DIR, W, _write_catalog_br, json

YEARS_FILE = "historical-years.json"
BACKUP_FILE = "br-backup.json"
BR_MIN_LIMIT, BR_MAX_LIMIT = 1.0, 15.0
GAP_YEARS = 8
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


def _compute_plan(units, years):
    """返回 (plan, uncovered, groups)。plan: id → {br, ...原差值}。"""
    groups = {}
    uncovered = []
    for uid, u in units.items():
        if not isinstance(u, dict):
            continue
        y = years.get(str(uid).lower())
        br = _base_br(u)
        if y is None or br is None:
            uncovered.append(uid)
            continue
        key = (str(u.get("rankType") or ""), str(u.get("rank") or ""))
        groups.setdefault(key, []).append({"id": uid, "year": y, "br": br, "u": u})

    plan = {}
    for key, rows in groups.items():
        rows.sort(key=lambda r: (r["year"], r["id"]))
        if len(rows) == 1:
            newvals = [round(rows[0]["br"], 2)]
        else:
            lo = min(r["br"] for r in rows)
            hi = max(r["br"] for r in rows)
            y0, y1 = rows[0]["year"], rows[-1]["year"]
            span = (y1 - y0) or 0
            newvals = []
            for r in rows:
                if span <= 0:
                    v = lo
                else:
                    v = lo + (r["year"] - y0) / float(span) * (hi - lo)
                newvals.append(round(min(BR_MAX_LIMIT, max(BR_MIN_LIMIT, v)), 2))
        # 时间线约束：按年份升序，年代差≥8 且 BR 差<1 → 后车至少 +1
        for i in range(1, len(rows)):
            for j in range(0, i):
                if rows[i]["year"] - rows[j]["year"] >= GAP_YEARS:
                    if abs(newvals[i] - newvals[j]) < GAP_BR:
                        need = newvals[j] + GAP_BR
                        if need <= BR_MAX_LIMIT:
                            newvals[i] = round(max(newvals[i], need), 2)
        for r, v in zip(rows, newvals):
            u = r["u"]
            top_old = r["br"]
            delta = v - top_old
            brm = u.get("battleRatings") if isinstance(u.get("battleRatings"), dict) else {}
            bym = u.get("battleRatingsByMode") if isinstance(u.get("battleRatingsByMode"), dict) else {}
            plan[r["id"]] = {
                "unit": r["id"], "year": r["year"], "old": top_old, "new": v,
                "realistic": _clamp(_float_key(brm, "realistic", top_old) + delta),
                "simulator": _clamp(_float_key(brm, "simulator", top_old) + delta),
                "bym": {mode: {sub: _clamp(float(val) + delta)
                               for sub, val in (subs or {}).items()}
                        for mode, subs in bym.items() if isinstance(subs, dict)},
            }
    return plan, uncovered, {("%s/%s" % k): len(v) for k, v in groups.items()}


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


@register_kind('historical_br', groups=('economy',), needs=())
def historical_br(store, ch):
    """一键改为历史服役年代权重（保 rank，只改 BR）。"""
    units = _load_catalog_units()
    years = _load_years()
    plan, uncovered, group_stats = _compute_plan(units, years)
    backup = _backup_all(units)
    applied = unchanged = 0
    errors = []
    for uid, p in plan.items():
        try:
            if abs(p["new"] - p["old"]) < 0.001:
                unchanged += 1
                continue
            _write_catalog_br(uid, {
                "battleRating": p["new"], "arcade": p["new"],
                "realistic": p["realistic"], "simulator": p["simulator"],
                "bym": p["bym"],
            })
            applied += 1
        except Exception as exc:  # 单台失败不影响其它
            errors.append("%s: %r" % (uid, exc))
    uncovered_ids = sorted(uncovered)
    uncovered_units = []
    for uid in uncovered_ids:
        try:
            nm = store.unit_name(uid)
        except Exception:
            nm = ""
        uncovered_units.append({"id": uid, "name": nm or uid})
    try:
        _sync_units_memory(store, {uid: p["new"] for uid, p in plan.items()})
    except Exception:
        pass
    return {"ok": True, "applied": applied, "unchanged": unchanged,
            "uncovered": len(uncovered), "uncoveredUnits": uncovered_units,
            "total": len(units),
            "groups": group_stats, "backup": backup,
            "errors": errors[:20], "errorCount": len(errors),
            "note": "历史权重已写入 data/unit-catalog.json（%d 台改、%d 台不变、%d 台无年份未动）"
                    % (applied, unchanged, len(uncovered))}


@register_kind('restore_br', groups=('economy',), needs=())
def restore_br(store, ch):
    """返回现有科技树权重：读 data/br-backup.json 全量回写。"""
    p = _data_path(BACKUP_FILE)
    if not p.is_file():
        raise KeyError("没有 BR 备份（data/%s 不存在）：还没点过「一键改为历史权重」" % BACKUP_FILE)
    snap = json.loads(p.read_text(encoding="utf-8-sig"))
    if not isinstance(snap, dict) or not snap:
        raise KeyError("BR 备份为空或格式不对：data/%s" % BACKUP_FILE)
    restored = 0
    errors = []
    for uid, rec in snap.items():
        if not isinstance(rec, dict):
            continue
        try:
            top = rec.get("battleRating")
            if top is None:
                top = (rec.get("battleRatings") or {}).get("arcade")
            if top is None:
                continue
            _write_catalog_br(uid, {
                "battleRating": float(top), "arcade": float(top),
                "realistic": (rec.get("battleRatings") or {}).get("realistic"),
                "simulator": (rec.get("battleRatings") or {}).get("simulator"),
                "bym": rec.get("battleRatingsByMode") or {},
            })
            restored += 1
        except Exception as exc:
            errors.append("%s: %r" % (uid, exc))
    try:
        _sync_units_memory(store, {str(uid).lower(): ((rec.get("battleRating") if isinstance(rec, dict) else None))
                                   for uid, rec in snap.items() if isinstance(rec, dict)})
    except Exception:
        pass
    return {"ok": True, "restored": restored, "errors": errors[:20],
            "errorCount": len(errors),
            "note": "已按 data/%s 还原 %d 台车的 BR" % (BACKUP_FILE, restored)}
