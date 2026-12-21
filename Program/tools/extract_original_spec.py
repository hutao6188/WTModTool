# -*- coding: utf-8 -*-
"""从「原版 aces 基线」提取原版载具性能表 → data/original-vehicle-spec.json.gz

用法：
    python tools/extract_original_spec.py                 # 从 W.BASE_ACES（client-base）提取
    python tools/extract_original_spec.py --aces <path>   # 指定其它原版 aces
    python tools/extract_original_spec.py --out <path>

表结构（schema=1）：
{
  "schema": 1,
  "clientVersion": "2.61.0.11",
  "generatedUTC": "...",
  "source": {"file": "...", "sha256": "..."},
  "units": {
     "<unit>": {
        "blkPath": "gamedata/units/tankmodels/<unit>.blk",
        "sha256": "<原版 unit blk 文本 sha256>",
        "blkText": "<原版 unit blk 原文>",
        "fields": { battleRating, battleRatings, weapons[], armor{}, sensors[], modifications[], engine{}, mass, ... },
        "sourcePaths": { "<field>": "<blk 路径模板>" },
        "economy": null,
        "economyNote": "原版 char 未提供"
     }
  }
}
"""
import argparse
import gzip
import hashlib
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROG = HERE.parent
if str(PROG) not in sys.path:
    sys.path.insert(0, str(PROG))

import wtlib as W  # noqa: E402


SPEC_VERSION = 2
STEAM_DIR = Path(r"G:\SteamLibrary\steamapps\common\War Thunder")
ECON_FIELDS = (
    "value", "reqExp", "trainCost", "train2Cost", "train3Cost_gold", "train3Cost_exp",
    "costGold", "silver", "gold", "economicRank",
    "rewardMulArcade", "rewardMulHistorical", "rewardMulSimulation", "expMul",
    "repairCostArcade", "repairCostHistorical", "repairCostSimulation",
    "repairCostFullUpgradedArcade", "repairCostFullUpgradedHistorical", "repairCostFullUpgradedSimulation",
    "repairCostPerMinArcade", "repairCostPerMinHistorical", "repairCostPerMinSimulation",
    "repairTimeHrsArcade", "repairTimeHrsHistorical", "repairTimeHrsSimulation",
)
UNIT_PREFIXES = ("gamedata/units/", "gamedata/flightmodels/")
BR_BACKUP = Path(getattr(W, "GAME", Path("."))) / "data" / "br-backup.json"


def _u32_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _first(node, key):
    try:
        return W.first(node, key)
    except Exception:
        return None


def _gv(node, key):
    try:
        return W.gv(node, key)
    except Exception:
        return None


def _plain(v):
    """把 blk 标量转成 JSON 友好值。"""
    try:
        n = W.num_plain(v)
        return n
    except Exception:
        pass
    try:
        s = W.gvt(v)
        return str(s) if s is not None else None
    except Exception:
        return None


def _weapons(tree):
    cw = _first(tree, "commonWeapons")
    out = []
    for w in (W.all_of(cw, "Weapon") or []):
        if not isinstance(w, dict):
            continue
        d = {"trigger": _gv(w, "trigger"), "blk": _gv(w, "blk")}
        for f in ("bullets", "shotFreq", "reloadTime", "weaponType", "triggerGroup"):
            v = _plain(_gv(w, f))
            if v is not None:
                d[f] = v
        out.append(d)
    return out


def _armor(tree):
    dmg = _first(tree, "DamageParts")
    out = {}
    for gk in (dmg.keys() if isinstance(dmg, dict) else []):
        gname = str(gk)
        g = _first(dmg, gname)
        if not isinstance(g, dict):
            continue
        for pk in g.keys():
            pname = str(pk)
            p = _first(g, pname)
            if not isinstance(p, dict):
                continue
            rec = {}
            for f, key in (("thickness", "armorThickness"), ("quality", "armorQuality"),
                           ("class", "armorClass"), ("hp", "hp"), ("max", "armorEffectiveThicknessMax")):
                v = _plain(_gv(p, key))
                if v is not None:
                    rec[f] = v
            if rec:
                out.setdefault(gname, {})[pname] = rec
    return out


def _sensors(tree):
    sen = _first(tree, "sensors")
    out = []
    for s in (W.all_of(sen, "sensor") or []):
        if isinstance(s, dict):
            b = _gv(s, "blk")
            if b:
                out.append(str(b))
    return out


def _mods(tree):
    m = _first(tree, "modifications")
    out = []
    for mk in (m.keys() if isinstance(m, dict) else []):
        out.append(str(mk))
    return sorted(out)


def _engine(tree):
    vp = _first(tree, "VehiclePhys")
    en = _first(vp, "engine") if isinstance(vp, dict) else None
    out = {}
    for f in ("horsePowers", "maxRPM"):
        v = _plain(_gv(en, f))
        if v is not None:
            out[f] = v
    return out


def _spec_of(tree):
    return {
        "fields": {
            "battleRating": _plain(_gv(tree, "battleRating")),
            "battleRatings": _plain(_first(tree, "battleRatings")),
            "mass": _plain(_gv(tree, "mass")),
            "weapons": _weapons(tree),
            "armor": _armor(tree),
            "sensors": _sensors(tree),
            "modifications": _mods(tree),
            "engine": _engine(tree),
        },
        "sourcePaths": {
            "battleRating": "battleRating",
            "battleRatings": "battleRatings",
            "mass": "mass",
            "weapons[].bullets": "commonWeapons/Weapon{trigger=<T>}/bullets",
            "weapons[].shotFreq": "commonWeapons/Weapon{trigger=<T>}/shotFreq",
            "weapons[].reloadTime": "commonWeapons/Weapon{trigger=<T>}/reloadTime",
            "armor{group/part}.thickness": "DamageParts/<group>/<part>/armorThickness",
            "armor{group/part}.quality": "DamageParts/<group>/<part>/armorQuality",
            "armor{group/part}.hp": "DamageParts/<group>/<part>/hp",
            "sensors[]": "sensors/sensor{blk=<B>}/blk",
            "modifications[]": "modifications/<mod>",
            "engine.horsePowers": "VehiclePhys/engine/horsePowers",
            "engine.maxRPM": "VehiclePhys/engine/maxRPM",
        },
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--aces", default=str(getattr(W, "BASE_ACES", "")))
    ap.add_argument("--out", default=str(PROG / "data" / "original-vehicle-spec.json.gz"))
    ap.add_argument("--br", default=str(BR_BACKUP))
    ap.add_argument("--char", default=str(STEAM_DIR / "char.vromfs.bin"),
                    help="干净的 char.vromfs.bin（经济 wpcost 原版来源；默认 Steam 2.61.0）")
    ap.add_argument("--catalog", default=str(Path(getattr(W, "GAME", ".")) / "data" / "unit-catalog.json"),
                    help="只提取 unit-catalog.json 里的真实载具（默认开；传空串=全部）")
    args = ap.parse_args()
    aces_path = Path(args.aces)
    if not aces_path.is_file():
        raise SystemExit("原版 aces 不存在：%s" % aces_path)
    src_sha = hashlib.sha256(aces_path.read_bytes()).hexdigest()
    char_sha = ""
    try:
        cp0 = Path(args.char)
        if cp0.is_file():
            char_sha = hashlib.sha256(cp0.read_bytes()).hexdigest()
    except Exception:
        char_sha = ""
    wanted = None
    if args.catalog:
        try:
            cat = json.loads(Path(args.catalog).read_text(encoding="utf-8-sig"))
            rows = cat.get("units") if isinstance(cat, dict) and isinstance(cat.get("units"), dict) else cat
            wanted = {str(k).lower() for k in (rows.keys() if isinstance(rows, dict) else [])}
            print("catalog units: %d" % len(wanted))
        except Exception as exc:
            print("读 catalog 失败（改为提取全部）：%r" % (exc,))
    pk = W.Package("aces", aces_path)
    pk.open()
    try:
        paths = [p for p in pk.paths()
                 if str(p).lower().startswith(UNIT_PREFIXES) and str(p).lower().endswith(".blk")]
        units = {}
        t0 = time.time()
        for i, p in enumerate(paths, 1):
            rel = str(p)
            unit = rel.rsplit("/", 1)[-1][:-4]
            if wanted is not None and unit.lower() not in wanted:
                continue
            # fix364：同一个 stem 会有多个文件（flightmodels/<u>.blk / flightmodels/fm/<u>.blk /
            # flightmodels/performance/<u>.blk）→ 以前后扫到的子块把本体覆盖了（703/3471 条 blkPath 错）。
            # 规则：只认 unit blk 本体（路径不含 /fm/ 或 /performance/）；已有本体就别被覆盖。
            if unit in units:
                prev = str(units[unit].get("blkPath") or "").lower()
                cur = rel.lower()
                prev_sub = ("/fm/" in prev) or ("/performance/" in prev)
                cur_sub = ("/fm/" in cur) or ("/performance/" in cur)
                if prev_sub and not cur_sub:
                    pass            # 当前是本体重写
                elif cur_sub or not prev_sub:
                    continue        # 已有本体 / 两个都是子块 → 保留先来的
            try:
                raw = pk.raw(rel)
                tree = W.dec(raw, pk.arch)
                spec = _spec_of(tree)
                raw_sha = hashlib.sha256(raw).hexdigest() if isinstance(raw, bytes) else _u32_hash(str(raw))
            except Exception as exc:
                units[unit] = {"blkPath": rel, "error": repr(exc)[:200], "economy": None}
                continue
            units[unit] = {
                "blkPath": rel,
                "rawSha256": raw_sha,
                "fields": spec["fields"],
                "sourcePaths": spec["sourcePaths"],
                "economy": None,
            }
            if i % 500 == 0:
                print("  %d/%d  %.1fs" % (i, len(paths), time.time() - t0), flush=True)
    finally:
        pk.close()
    # 经济：并入干净 char 的 wpcost（原版经济来源）
    n_eco = 0
    if args.char:
        cp = Path(args.char)
        try:
            if cp.is_file():
                C = W.Package("char", cp)
                C.open()
                try:
                    wc = C.load(W.WPC)
                    wc_map = {str(k).lower(): str(k) for k in (wc.keys() if isinstance(wc, dict) else [])}
                    for unit, ent in units.items():
                        wu = W.first(wc, wc_map.get(str(unit).lower(), unit))
                        if not isinstance(wu, dict):
                            continue
                        eco = {}
                        for f in ECON_FIELDS:
                            v = _plain(_gv(wu, f))
                            if v is not None:
                                eco[f] = v
                        if eco:
                            ent["economy"] = eco
                            n_eco += 1
                finally:
                    C.close()
        except Exception as exc:
            print("经济基线合并失败：%r" % (exc,))
    # BR：并入 br-backup（原版 BR 来源）
    n_br = 0
    try:
        br = json.loads(Path(args.br).read_text(encoding="utf-8-sig"))
        if isinstance(br, dict):
            for unit, ent in br.items():
                u = units.get(str(unit))
                if not isinstance(ent, dict):
                    continue
                if u is None:
                    continue
                for k in ("battleRating", "battleRatings", "battleRatingsByMode"):
                    if k in ent and u.get("fields") is not None:
                        u["fields"][k] = ent[k]
                        n_br += 1
    except Exception as exc:
        print("BR 备份合并失败：%r" % (exc,))
    version = "?"
    try:
        import json as _json
        cb = _json.loads((Path(getattr(W, "GAME", ".")) / "data" / "client-build.json")
                         .read_text(encoding="utf-8-sig"))
        version = cb.get("clientVersion") or cb.get("resourceBuild", {}).get("clientVersion") or "?"
    except Exception:
        pass
    doc = {
        "schema": SPEC_VERSION,
        "clientVersion": version,
        "generatedUTC": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "source": {
            "aces": {"file": str(aces_path), "sha256": src_sha},
            "char": {"file": str(args.char or ""), "sha256": char_sha, "note": "干净 Steam 2.61.0（经济）"},
        },
        "brSource": str(args.br),
        "economyNote": "经济来自干净 char（Steam），与游戏 2.61.0.11 实测一致",
        "units": units,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    raw_json = json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    with gzip.open(out, "wb", compresslevel=6) as f:
        f.write(raw_json)
    print("units=%d  raw=%.1fMB  gz=%.1fMB  br=%d  -> %s"
          % (len(units), len(raw_json) / 1048576, out.stat().st_size / 1048576, n_br, out))


if __name__ == "__main__":
    main()
