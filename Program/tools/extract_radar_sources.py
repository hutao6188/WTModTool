# -*- coding: utf-8 -*-
"""扫原版 aces，生成 data/radar-sources.json（雷达可选源目录）。

条目：
{ "<sensorBlk>": { "role": "search"|"track"|"combined",
                   "params": {...sensor blk 里的标量...},
                   "units": [使用该 sensor 的单位...],
                   "dmPart": [...], "turretIndex": n, "onRadarAs": "...",
                   "air": bool } }
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROG = HERE.parent
if str(PROG) not in sys.path:
    sys.path.insert(0, str(PROG))
import wtlib as W  # noqa: E402

OUT = PROG / "data" / "radar-sources.json"
PARAM_KEYS = ("scanPeriod", "range", "maxDistance", "distance", "detectionRange",
              "trackingRange", "maxTargets", "band", "frequency", "azimuthLimits",
              "elevationLimits", "type", "radarType", "sensorType", "designationRange")


def _plain(v):
    try:
        return W.num_plain(v)
    except Exception:
        pass
    try:
        s = W.gvt(v)
        return str(s) if s is not None else None
    except Exception:
        return None


def _sensor_params(aces, blk):
    out = {}
    try:
        rel = aces.resolve(blk)
        if not rel:
            return out
        tree = aces.load(rel)
    except Exception:
        return out
    for k in PARAM_KEYS:
        v = _plain(W.gv(tree, k))
        if v is not None:
            out[k] = v
    for k in tree.keys() if isinstance(tree, dict) else []:
        if len(out) >= 12:
            break
        kk = str(k)
        if kk.lower() in out:
            continue
        v = _plain(W.gv(tree, kk))
        if isinstance(v, (int, float)) and abs(float(v)) < 1e7:
            out.setdefault(kk, v)
    return out


def _sensor_type(pk, blk):
    """sensor blk 顶层 type：radar / lds / lws / mlws …（用来判定是不是雷达，别靠文件名猜）。"""
    try:
        rel = pk.resolve(blk)
        if not rel:
            return ""
        tree = pk.load(rel)
        return str(W.gvt(tree, "type") or "").strip().lower()
    except Exception:
        return ""


def _role(blk):
    b = blk.lower()
    if "_sr." in b or "search" in b or "_sr_" in b:
        return "search"
    if "_fr." in b or "track" in b or "_fr_" in b:
        return "track"
    return "combined"


def main():
    aces_path = Path(getattr(W, "BASE_ACES", ""))
    if not aces_path.is_file():
        raise SystemExit("没有原版 aces：%s" % aces_path)
    pk = W.Package("aces", aces_path)
    pk.open()
    out = {}
    n_units = 0
    try:
        for p in pk.paths():
            rel = str(p)
            low = rel.lower()
            if not low.endswith(".blk"):
                continue
            if not (low.startswith("gamedata/units/") or low.startswith("gamedata/flightmodels/")):
                continue
            try:
                tree = W.dec(pk.raw(rel), pk.arch)
            except Exception:
                continue
            sen = W.first(tree, "sensors")
            if not isinstance(sen, dict):
                continue
            unit = rel.rsplit("/", 1)[-1][:-4]
            onradar = W.gvt(tree, "onRadarAs")
            # 载体域：飞机/直升机(air) / 舰船(ship) / 地面车辆(ground) / 其它
            if low.startswith("gamedata/flightmodels/"):
                _dom = "air"
            elif "/units/ships/" in low:
                _dom = "ship"
            elif any(("/units/" + x + "/") in low for x in
                     ("tankmodels", "air_defence", "tracked_vehicles", "wheeled_vehicles", "radars")):
                _dom = "ground"
            else:
                _dom = "other"
            for s in (W.all_of(sen, "sensor") or []):
                if not isinstance(s, dict):
                    continue
                blk = W.gvt(s, "blk")
                if not blk:
                    continue
                blk = str(blk)
                rec = out.setdefault(blk, {
                    "blk": blk, "role": _role(blk),
                    "params": {}, "units": [], "dmPart": [],
                    "turretIndex": None, "onRadarAs": onradar,
                    "air": low.startswith("gamedata/flightmodels/"),
                    "domains": [],
                })
                rec["units"].append(unit)
                if _dom not in rec["domains"]:
                    rec["domains"].append(_dom)
                for dmp in (s.get(W.Name.of("dmPart")) or []):
                    if dmp and str(dmp) not in rec["dmPart"]:
                        rec["dmPart"].append(str(dmp))
                ti = _plain(W.gv(s, "turretIndex"))
                if ti is not None and rec["turretIndex"] is None:
                    rec["turretIndex"] = ti
                _flds = rec.setdefault("fields", {})
                for _f in ("turretIndex", "designationTurretIndex", "designationFromBody",
                           "radarParkingAzimuth", "powerButtonIdx"):
                    _v = _plain(W.gv(s, _f))
                    if _v is not None and _f not in _flds:
                        _flds[_f] = _v
                if not rec["params"]:
                    rec["params"] = _sensor_params(pk, blk)
            n_units += 1
    finally:
        pk.close()
    for blk, rec in out.items():
        rec["sensorType"] = _sensor_type(pk, blk)
        rec["isRadar"] = (rec["sensorType"] == "radar")
    for rec in out.values():
        rec["units"] = sorted(set(rec["units"]))[:40]
        doms = rec.get("domains") or []
        # 主域：地面优先（同一传感器地面/舰船共用时仍算地面，域列表里都保留）
        rec["domain"] = ("ground" if "ground" in doms else
                         "air" if "air" in doms else
                         "ship" if "ship" in doms else "other")
        rec["domains"] = sorted(set(doms)) or ["other"]
    doc = {"schema": 2, "source": str(aces_path), "unitsScanned": n_units,
           "sensors": out}
    OUT.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    print("sensors=%d units=%d -> %s (%.1f KB)"
          % (len(out), n_units, OUT, OUT.stat().st_size / 1024))


if __name__ == "__main__":
    main()
