# -*- coding: utf-8 -*-
"""kind 域：history（历史服务年代 → 历史权重 · 特殊模式）。

fix318 起「历史权重」不再覆盖普通街机/历史/全真 BR：
- `historical_br`：读 data/historical-years.json（{"<id>": 年份}），按服役年代映射出
  「历史权重 · 特殊模式」用的 BR 表，写入 Mod/historical_br/battle-ratings.json
  （WOP Mod 包，启用后游戏里出现 空战/陆战/海战 · 历史权重 三个模式）。
  **不写** data/unit-catalog.json / char.vromfs.bin 的普通 BR。
- `restore_br`：停用 historical_br 模组（Mod/config.json enabled.historical_br=false）——
  历史权重模式随之消失，普通模式本来就没被改过，不受影响。

普通 BR 的旧备份 data/br-backup.json（fix318 已按它还原过普通 BR）保留作回滚资料，
本模块不再写它。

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


# ------------------------------------------------------------------ fix318 Mod 输出
HIST_MOD_ID = "historical_br"
HIST_MOD_DIR = "Mod/historical_br"
HIST_MOD_FILE = "battle-ratings.json"
HIST_MOD_MANIFEST = {
    "apiVersion": 1, "id": "historical_br", "name": "真实历史 / 真实年份 · 特殊模式", "version": "1.1.0",
    "description": "两套特殊权重（真实历史 / 真实年份），独立于普通街机/历史权重。"
                   "启用后模式选择里出现 真实历史-历史-* 与 真实年份-街机/历史-*；只有这些模式按本表分房。"
                   "真实历史用街机+历史地图并集；真实年份按难度用各自的普通地图池。"
                   "关闭本模组后这些模式与权重表一起消失，普通模式不受影响。",
    "defaultEnabled": True, "battleRatings": "battle-ratings.json",
}

# fix319/fix320: 「真实年份」——1935=1.0，每年前进一个 BR 档(1/3)；1946 起从 6.0 继续（步 15）；**不封顶**（fix320 去掉 15.0 的 min 钳制）。
YEARLY_START_YEAR = 1935
YEARLY_WW2_END = 1945
YEARLY_COLD_START = 1946
YEARLY_COLD_START_STEP = 15   # 6.0 = 1.0 + 15/3


def _yearly_step(year):
    y = int(year)
    if y <= YEARLY_START_YEAR:
        return 0
    if y <= YEARLY_WW2_END:
        return y - YEARLY_START_YEAR
    return YEARLY_COLD_START_STEP + (y - YEARLY_COLD_START)


def _yearly_br(year):
    step = max(_yearly_step(year), 0)   # fix320: 不封顶（2025 年 = 32.3）
    return round(1.0 + step / 3.0, 1)


def _mod_dir():
    return Path(W.GAME) / "Mod" / "historical_br"


def _mod_config_path():
    return Path(W.GAME) / "Mod" / "config.json"


def _read_mod_config():
    p = _mod_config_path()
    if not p.is_file():
        return {"apiVersion": 1, "enabled": {}}
    try:
        v = json.loads(p.read_text(encoding="utf-8-sig"))
        if isinstance(v, dict) and isinstance(v.get("enabled"), dict):
            return v
    except Exception:
        pass
    return {"apiVersion": 1, "enabled": {}}


def _write_mod_enabled(enabled):
    cfg = _read_mod_config()
    cfg.setdefault("enabled", {})[HIST_MOD_ID] = bool(enabled)
    _mod_config_path().write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return cfg


def load_hist_table():
    """{unit_id: 历史模式 BR}：读 Mod/historical_br/battle-ratings.json（没有/坏了→{}）。"""
    p = _mod_dir() / HIST_MOD_FILE
    try:
        v = json.loads(p.read_text(encoding="utf-8-sig"))
        u = v.get("units")
        if isinstance(u, dict):
            return {str(k): float(x) for k, x in u.items()
                    if isinstance(x, (int, float))}
    except Exception:
        pass
    return {}


def load_yearly_table():
    """{unit_id: 真实年份模式 BR}：读 battle-ratings.json 的 yearlyUnits。"""
    p = _mod_dir() / HIST_MOD_FILE
    try:
        v = json.loads(p.read_text(encoding="utf-8-sig"))
        u = v.get("yearlyUnits")
        if isinstance(u, dict):
            return {str(k): float(x) for k, x in u.items()
                    if isinstance(x, (int, float))}
    except Exception:
        pass
    return {}


def _registry_mod_units():
    """WOP mod_loader 编译出的 mod 载具（不在 data/unit-catalog.json 里那一批）。"""
    try:
        reg = json.loads((Path(W.GAME) / "work" / "mod-runtime" / "registry.json")
                         .read_text(encoding="utf-8-sig"))
        return reg.get("units") or {}
    except Exception:
        return {}


def _run_prepare_mods():
    """调用游戏自带的 tools/prepare_mods.py：把 Mod/historical_br 编进 work/mod-runtime/registry.json。
    游戏下次启动也会自己跑这一步；这里先跑是为了让结果立即可见 / 把错误及时报出来。"""
    try:
        import subprocess as _sp, sys as _sys
        script = Path(W.GAME) / "tools" / "prepare_mods.py"
        if not script.is_file():
            return {"ran": False, "note": "没有 tools/prepare_mods.py，等游戏启动时自行 prepare"}
        r = _sp.run([_sys.executable, "-X", "utf8", str(script)], cwd=str(W.GAME),
                    capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        out = (r.stdout or "").strip()
        last = out.splitlines()[-1] if out else ""
        try:
            info = json.loads(last)
        except Exception:
            info = {}
        if r.returncode != 0:
            return {"ran": False, "note": "prepare_mods 失败：" + ((r.stderr or "")[-300:] or last[-300:])}
        if "historical_br" not in (info.get("loaded") or []):
            errs = [x for x in (info.get("report") or []) if x.get("id") == "historical_br"]
            return {"ran": False, "note": "prepare_mods 没有加载 historical_br：" + str(errs)[:300],
                    "info": info}
        return {"ran": True, "info": info,
                "note": "registry 已更新（模组已加载）；若游戏正在运行，重开游戏后生效"}
    except Exception as exc:
        return {"ran": False, "note": "prepare_mods 调用失败：%r" % (exc,)}


def _run_historical_br(store, ch):
    """生成「历史权重 · 特殊模式」BR 表并写入 historical_br 模组（绝不再改普通 BR）。"""
    units = _load_catalog_units()
    years = _load_years()
    plan, uncovered, group_stats = _compute_plan(units, years)
    hist = {uid: float(p["new"]) for uid, p in plan.items()}
    for it in uncovered:
        uid = it.get("unit")
        u = units.get(uid) or {}
        try:
            hist[uid] = float(u.get("battleRating"))
        except (TypeError, ValueError):
            pass
    # mod_loader 编出来的载具（不在 unit-catalog.json 里）：无年份资料 → 保持其 battleRating
    for name, u in _registry_mod_units().items():
        if name not in hist and isinstance(u, dict) and u.get("battleRating") is not None:
            try:
                hist[name] = float(u["battleRating"])
            except (TypeError, ValueError):
                pass

    # fix319: 真实年份表（同一年表，街机/历史两个难度共用；无年份车 / mod 载具保持 battleRating）
    yearly = {}
    for uid, u in units.items():
        y = years.get(str(uid).lower())
        if y is not None:
            yearly[uid] = _yearly_br(y)
        else:
            try:
                yearly[uid] = float(u.get("battleRating"))
            except (TypeError, ValueError):
                pass
    for name, u in _registry_mod_units().items():
        if name not in yearly and isinstance(u, dict) and u.get("battleRating") is not None:
            try:
                yearly[name] = float(u["battleRating"])
            except (TypeError, ValueError):
                pass

    _progress_set(active=True, doing="historical_br", done=0, total=len(units), label="改动中")
    mod_dir = _mod_dir()
    mod_dir.mkdir(parents=True, exist_ok=True)
    manifest = mod_dir / "mod.json"
    if not manifest.is_file():
        manifest.write_text(json.dumps(HIST_MOD_MANIFEST, ensure_ascii=False, indent=2) + "\n",
                            encoding="utf-8")
    doc = {
        "schema": 2,
        "kind": "historical_service_year_battle_rating",
        "description": "units=真实历史（offline_*_historical）的 BR；yearlyUnits=真实年份（offline_*_yearly_*）的 BR。"
                       "普通街机/历史/全真权重仍来自 unit-catalog.json 与 wpcost。",
        "units": {k: round(float(v), 1) for k, v in sorted(hist.items())},
        "yearlyDescription": "真实年份：1935=1.0，每年前进一个 BR 档(1/3)；1946 起从 6.0 继续每年前进一档，不封顶（fix320）；"
                             "无年份车保持原 battleRating。",
        "yearlyUnits": {k: round(float(v), 1) for k, v in sorted(yearly.items())},
    }
    (mod_dir / HIST_MOD_FILE).write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n",
                                         encoding="utf-8")
    _write_mod_enabled(True)
    prep = _run_prepare_mods()
    _progress_set(active=False, doing="historical_br", done=len(units), total=len(units), label="完成")
    uncovered_units = []
    for it in sorted(uncovered, key=lambda x: (str(x.get("reason") or ""), str(x.get("unit")))):
        uid = it.get("unit")
        try:
            nm = store.unit_name(uid)
        except Exception:
            nm = ""
        uncovered_units.append({"id": uid, "name": nm or uid, "year": it.get("year"),
                                "reason": it.get("reason") or "no_year"})
    return {"ok": True, "applied": len(hist), "unchanged": 0, "yearly": len(yearly),
            "uncovered": len(uncovered), "uncoveredUnits": uncovered_units,
            "total": len(units), "groups": group_stats,
            "note": "已写入 Mod/historical_br：真实历史 %d 台 / 真实年份 %d 台（无年份/未覆盖 %d 台保持原权重）；"
                    "普通街机/历史/全真 BR 未改。%s"
                    % (len(hist), len(yearly), len(uncovered), prep.get("note") or ""),
            "prep": prep,
            "errors": [], "errorCount": 0}


def _run_restore_br(store, ch):
    """停用 historical_br 模组（不碰普通 BR——它们本来就没被历史权重改过）。"""
    table = load_hist_table()
    _progress_set(active=True, doing="restore_br", done=0, total=len(table), label="还原中")
    _write_mod_enabled(False)
    prep = _run_prepare_mods()
    _progress_set(active=False, doing="restore_br", done=len(table), total=len(table), label="完成")
    return {"ok": True, "restored": len(table), "errors": [], "errorCount": 0,
            "note": "已停用 historical_br 模组（真实历史 / 真实年份 模式会随重开游戏消失；普通权重本来就没被改过）。"
                    + (prep.get("note") or ""),
            "prep": prep}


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


@register_kind('historical_br', groups=('economy',))
def historical_br(store, ch):
    """真实历史 / 真实年份 特殊模式：生成/刷新 Mod/historical_br（后台异步）。"""
    if ch.get("sync"):
        return _run_historical_br(store, ch)
    if PROGRESS.get("active"):
        raise KeyError("已有历史权重任务在运行，请等它完成")
    _bg_run(store, _run_historical_br, ch, "historical_br")
    return {"ok": True, "async": True, "started": True,
            "note": "后台开始生成 真实历史 / 真实年份 模组；用 /api/status 的 hist 进度，完成后见 histResult"}


@register_kind('restore_br', groups=('economy',))
def restore_br(store, ch):
    """停用 historical_br 模组（后台异步）。"""
    if ch.get("sync"):
        return _run_restore_br(store, ch)
    if PROGRESS.get("active"):
        raise KeyError("已有历史权重任务在运行，请等它完成")
    _bg_run(store, _run_restore_br, ch, "restore_br")
    return {"ok": True, "async": True, "started": True,
            "note": "后台开始停用历史权重模组；用 /api/status 的 hist 进度，完成后见 histResult"}
