# -*- coding: utf-8 -*-
"""P1：只读扫描 client/content/pkg_local 里的本地 MOD 载具（明文 blk）。"""

_SUBS = (
    ("units/tankModels", "tank"),
    ("units/tankmodels", "tank"),
    ("units/ships", "ship"),
    ("units/aircraft", "air"),
    ("units/helicopters", "heli"),
    ("flightModels", "air"),
    ("flightmodels", "air"),
)


def scan_pkg_local(game_root):
    """返回 (units, errors)。只读；坏文件跳过记录，绝不抛给主流程。"""
    from ...core import W, json  # 局部导入避免循环
    root = None
    for cand in (game_root / "client" / "content" / "pkg_local" / "gameData",
                 game_root / "content" / "pkg_local" / "gameData",
                 game_root / "pkg_local" / "gameData",
                 game_root / "gameData"):
        if cand.is_dir():
            root = cand
            break
    if root is None:
        return [], []
    units, errors = [], []
    if not root.is_dir():
        return units, errors
    seen = set()
    for sub, kind in _SUBS:
        d = root / sub
        if not d.is_dir():
            continue
        for p in sorted(d.rglob("*.blk")):
            rel = str(p.relative_to(root)).replace("\\", "/")
            low = rel.lower()
            if "/weaponpresets/" in low or "/weapons/" in low or low.endswith("/fm/"):
                continue
            uid = p.name[:-4]
            if uid.lower() in seen:
                continue
            seen.add(uid.lower())
            try:
                text = p.read_text(encoding="utf-8-sig", errors="replace")
                t = W.parse_text_blk(text)
            except Exception as exc:
                errors.append({"file": rel, "error": repr(exc)})
                continue
            if not isinstance(t, dict):
                errors.append({"file": rel, "error": "parse 结果不是 section"})
                continue
            cw = W.first(t, "commonWeapons")
            weapons = []
            if isinstance(cw, dict):
                for w in W.all_of(cw, "Weapon"):
                    if isinstance(w, dict):
                        weapons.append({"blk": W.gvt(w, "blk"),
                                        "bullets": W.num_plain(W.gv(w, "bullets")),
                                        "trigger": W.gvt(w, "trigger")})
            units.append({
                "id": uid, "name": uid, "kind": kind, "country": "mod",
                "cls": str(W.gvt(t, "type") or ""), "water": None,
                "rank": None, "shopGroup": "", "shopOrder": None,
                "previousUnit": "", "battleRating": None, "premium": False,
                "silver": None, "gold": None, "releaseDate": "", "isNew": False,
                "placeholder": False,
                "blk": "pkg_local:" + rel,
                "mod": True, "modId": "pkg_local", "modPath": rel,
                "modClass": str(W.gvt(t, "unitClass") or W.gvt(t, "type") or ""),
                "modMass": W.num_plain(W.gv(t, "mass")),
                "modModel": W.gvt(t, "model"),
                "modWeapons": weapons[:20],
            })
    return units, errors
