# -*- coding: utf-8 -*-
"""kind 域：Mod 车资料卡 UI 图补齐（fix302）。

## 为什么 Mod 车资料卡大图空白
客户端资料卡大图（`gui/scripts/unit/unitinfotexts.nut::getUnitTooltipImage`）按**自身 unit id** 找：
`!ui/{tanks|aircrafts|ships}/<unit>.avif`（坦克/飞机/舰船分目录）。WOP `modregistry.nut` 的
`customImage = modBase` 只影响小图标/部分图标（`image_for_air`/`get_unit_icon_by_unit`），
**不改变资料卡大图路径**；而 WOP Mod 车（`mod_*`）从来没有自己的 `ui/<dir>/<mod_*>.avif` →
资料卡大图空白（有 `exclusiveText` 的连小图标/HUD 图标也缺）。`zbd100`/`m1agds` 另有
`!ui/images/offline/{zbd100,m1agds}_tooltip.png` 等兜底；F: 的 `client/ui` loose 被清过 →
这些 png/svg 也没了（同样空白）。

## 本模块
* `copy_unit_ui_images(new_id, base, kind=None, ...)`：从 base 的三张图（loose 优先、容器回退，
  大小写不敏感）拷到 new_id 的三张 loose 路径：
  - `client/ui/{tanks|aircrafts|ships}/<new_id>.avif`（512×256 AVIF）
  - `client/ui/units/<new_id>.ddsx`
  - `client/ui/gameuiskin/<new_id>_ico.svg`
  写前校验（复用 unitcard `_validate_*`）、备份旧 loose 到 `work/_backup_unit_ui/<ts>/<rel>`；
  已有 own（loose 或容器）→ 跳过；base 缺图（如潜艇 `germ_sub_type_7` 无大 AVIF）→ warning。
* `sync_mod_ui_images(store=None, game_root=None, write_root=None, unit_ids=None)`：
  读 `work/mod-runtime/registry.json → units`，给所有 `mod_*`（或 unit_ids）补齐 own 三张 loose 图
  （幂等；已存在即跳过）。`write_root` 供测试写到临时目录。
* `remove_unit_ui_images(uid, ...)`：删 loose（先备份）。
* kind `mod_ui_sync`：`POST /api/save {changes:[{kind:'mod_ui_sync'}]}` 全库补齐（可选 `units=[...]`）。
* WOP Mod 系统跨国复制（`crossmods2.py` 新增/复制/移除）已接入本模块 → 以后新建的跨国车自带图。
"""
import json
import time
from pathlib import Path

from ..core import W, note
from ..registry import register_kind

_KIND_DIRS = {"tank": "tanks", "air": "aircrafts", "helicopter": "aircrafts", "ship": "ships"}
_AIR_CLASSES = ("exp_fighter", "exp_assault", "exp_bomber", "exp_helicopter", "exp_strike_aircraft")
_SHIP_CLASSES = ("exp_cruiser", "exp_destroyer", "exp_gun_boat", "exp_torpedo_boat", "exp_submarine")


def _game_root(game_root=None):
    g = game_root if game_root is not None else getattr(W, "GAME", None)
    if not g:
        raise RuntimeError("找不到游戏目录")
    return Path(g)


def _kind_dir(kind):
    k = str(kind or "tank").lower()
    if k in ("air", "helicopter", "aircraft"):
        return "aircrafts"
    if k in ("ship", "boat", "naval"):
        return "ships"
    return _KIND_DIRS.get(k, "tanks")


def _kind_from_entry(ent):
    if not isinstance(ent, dict):
        return "tank"
    cls = str(ent.get("class") or "")
    sg = str(ent.get("shopGroup") or "").lower()
    if cls in _AIR_CLASSES or sg in ("aviation", "helicopters"):
        return "air"
    if cls in _SHIP_CLASSES or sg in ("ships", "boats") or str(ent.get("rankType") or "") in ("Ship", "Boat"):
        return "ship"
    return "tank"


def _registry_units(game_root):
    p = Path(game_root) / "work" / "mod-runtime" / "registry.json"
    try:
        doc = json.loads(p.read_text(encoding="utf-8-sig"))
        units = doc.get("units") if isinstance(doc, dict) else None
        return {str(k).lower(): v for k, v in units.items() if isinstance(v, dict)} if isinstance(units, dict) else {}
    except Exception:
        return {}


class _UIReader:
    """按需读 loose / 容器（tex / atlases），容器只打开一次；路径大小写不敏感。"""

    def __init__(self, root):
        self.root = Path(root)
        self._pkgs = {}
        self._paths = {}

    def _pkg(self, container):
        if container not in self._pkgs:
            key = "tex" if container == "tex.vromfs.bin" else "atlases"
            pkg = W.Package(key, self.root / "client" / "ui" / container)
            pkg.open()
            self._pkgs[container] = (pkg, {str(x).lower(): str(x) for x in pkg.paths()})
        return self._pkgs[container]

    def close(self):
        for pkg, _m in self._pkgs.values():
            try:
                pkg.close()
            except Exception:
                pass
        self._pkgs = {}

    def _container_of(self, rel):
        low = str(rel or "").lower()
        if low.startswith(("tanks/", "aircrafts/", "ships/")):
            return "tex.vromfs.bin"
        if low.startswith(("units/", "gameuiskin/")):
            return "atlases.vromfs.bin"
        return None

    def find_existing(self, rel):
        """own/base 文件是否存在（loose 优先，其次容器；大小写不敏感）。返回实际 rel 或 None。"""
        r = str(rel or "").replace("\\", "/")
        if (self.root / "client" / "ui" / r).is_file():
            return r
        c = self._container_of(r)
        if not c:
            return None
        try:
            _pkg, lowmap = self._pkg(c)
        except Exception:
            return None
        return lowmap.get(r.lower())

    def read(self, rel):
        """读文件字节（loose 优先）；返回 (raw, source) 或 (None, "")。"""
        r = str(rel or "").replace("\\", "/")
        p = self.root / "client" / "ui" / r
        try:
            if p.is_file():
                return p.read_bytes(), "loose"
        except Exception:
            pass
        actual = self.find_existing(r)
        if not actual:
            return None, ""
        if (self.root / "client" / "ui" / actual).is_file():
            try:
                return (self.root / "client" / "ui" / actual).read_bytes(), "loose"
            except Exception:
                return None, ""
        c = self._container_of(actual)
        if not c:
            return None, ""
        try:
            pkg, lowmap = self._pkg(c)
            real = lowmap.get(actual.lower())
            if not real:
                return None, ""
            raw = pkg.raw(real)
            return (raw, c) if raw is not None else (None, "")
        except Exception:
            return None, ""


def _validate(slot, raw):
    from .unitcard import _validate as _uc_validate
    return _uc_validate(slot, raw)


def _backup_loose(root, rel, ts):
    src = root / "client" / "ui" / rel
    if not src.is_file():
        return ""
    dst = root / "work" / "_backup_unit_ui" / ts / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(src.read_bytes())
    return str(dst)


def _write_loose(root, rel, raw, ts):
    """写 loose（先校验、先备份旧 loose）。"""
    slot = "avif" if rel.lower().endswith(".avif") else ("ddsx" if rel.lower().endswith(".ddsx") else "svg")
    if slot == "svg":
        # 母体 HUD 图标有一批是 80×40（不是 40×40）：直接沿用原版图，不套 unitcard 的 40×40 上传校验；
        # 只做基本合法性检查（<svg + viewBox）。
        txt = raw.decode("utf-8", "replace") if isinstance(raw, (bytes, bytearray)) else str(raw)
        if "<svg" not in txt or "viewBox" not in txt:
            raise ValueError("不是带 viewBox 的 SVG")
        info = {"width": None, "height": None}
    else:
        info = _validate(slot, raw)
    bkp = _backup_loose(root, rel, ts)
    dst = root / "client" / "ui" / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(raw)
    return {"rel": rel, "path": "client/ui/" + rel, "bytes": len(raw), "width": info.get("width"),
            "height": info.get("height"), "backup": bkp}


def _target_rels(new_id, kind):
    d = _kind_dir(kind)
    return [("avif", "%s/%s.avif" % (d, new_id), "avif"),
            ("ddsx", "units/%s.ddsx" % new_id, "ddsx"),
            ("svg", "gameuiskin/%s_ico.svg" % new_id, "svg")]


def _base_rels(base, kind):
    d = _kind_dir(kind)
    return [("avif", "%s/%s.avif" % (d, base), "avif"),
            ("ddsx", "units/%s.ddsx" % base, "ddsx"),
            ("svg", "gameuiskin/%s_ico.svg" % base, "svg")]


def copy_unit_ui_images(new_id, base, kind=None, game_root=None, write_root=None, reader=None, ts=None):
    """把 base 的三张 UI 图拷给 new_id（loose；own 已有则跳过；base 缺图 warning）。

    kind: tank/air/ship（默认按 base 在 catalog 的 class/rankType 推断）。
    返回 {unit, base, kind, copied:[{rel,path,width,height,source,backup}], skipped:[...], warnings:[...]}。
    """
    g = _game_root(game_root)
    wr = Path(write_root) if write_root is not None else g
    ts = ts or time.strftime("%Y%m%d-%H%M%S")
    own_reader = reader is None
    rd = reader or _UIReader(g)
    out = {"unit": new_id, "base": base, "kind": None, "copied": [], "skipped": [], "warnings": []}
    try:
        if kind is None:
            from ..core.units import _load_catalog
            ent = _load_catalog().get(str(base or "").lower()) or {}
            kind = _kind_from_entry(ent)
        out["kind"] = kind
        tgt = _target_rels(new_id, kind)
        srcs = _base_rels(base, kind)
        same_root = (wr.resolve() == g.resolve())
        for (slot, trel, _s), (_slot, srel, _s2) in zip(tgt, srcs):
            # own 已存在？loose 看 write_root（测试目录也算）；容器只有在同根（真实游戏目录）时才看
            own_loose = (wr / "client" / "ui" / trel).is_file()
            own_cont = rd.find_existing(trel) if same_root else None
            if own_loose or own_cont:
                out["skipped"].append({"rel": trel, "reason": "own 已存在"})
                continue
            raw, where = rd.read(srel)
            if raw is None:
                out["warnings"].append("母体 %s 没有 %s（%s），跳过" % (base, srel, slot))
                continue
            try:
                rec = _write_loose(wr, trel, raw, ts)
            except Exception as exc:
                out["warnings"].append("%s 校验/写入失败：%r" % (trel, exc))
                continue
            rec["source"] = "from:%s(%s)" % (base, where)
            out["copied"].append(rec)
    finally:
        if own_reader:
            rd.close()
    return out


def sync_mod_ui_images(store=None, game_root=None, write_root=None, unit_ids=None):
    """给 registry 里的 Mod 车补齐自己的三张 UI 图（幂等）。返回汇总。"""
    g = _game_root(game_root)
    wr = Path(write_root) if write_root is not None else g
    ts = time.strftime("%Y%m%d-%H%M%S")
    units = _registry_units(g)
    want = None
    if unit_ids is not None:
        want = {str(x).lower() for x in unit_ids if x}
    rd = _UIReader(g)
    res = {"ok": True, "gameRoot": str(g), "writeRoot": str(wr), "units": 0, "copied": [], "skipped": [],
           "warnings": [], "byUnit": {}}
    try:
        for uid, ent in sorted(units.items()):
            if want is not None and uid not in want:
                continue
            res["units"] += 1
            base = str(ent.get("modBase") or "").strip()
            kind = _kind_from_entry(ent)
            if not base:
                res["warnings"].append("%s 没有 modBase，跳过" % uid)
                continue
            rep = copy_unit_ui_images(uid, base, kind=kind, game_root=g, write_root=wr, reader=rd, ts=ts)
            res["byUnit"][uid] = {"base": base, "kind": kind,
                                  "copied": [x["rel"] for x in rep["copied"]],
                                  "skipped": [x["rel"] for x in rep["skipped"]],
                                  "warnings": rep["warnings"]}
            res["copied"].extend(rep["copied"])
            res["skipped"].extend(rep["skipped"])
            res["warnings"].extend(rep["warnings"])
    finally:
        rd.close()
    res["copiedCount"] = len(res["copied"])
    return res


def remove_unit_ui_images(uid, game_root=None, write_root=None):
    """删掉某 unit 的三张 loose 图（先备份到 work/_backup_unit_ui/<ts>/）。返回已删列表。"""
    g = _game_root(game_root)
    wr = Path(write_root) if write_root is not None else g
    ts = time.strftime("%Y%m%d-%H%M%S")
    removed = []
    rels = ["tanks/%s.avif" % uid, "aircrafts/%s.avif" % uid, "ships/%s.avif" % uid,
            "units/%s.ddsx" % uid, "gameuiskin/%s_ico.svg" % uid]
    for rel in rels:
        p = wr / "client" / "ui" / rel
        try:
            if p.is_file():
                _backup_loose(wr, rel, ts)
                p.unlink()
                removed.append("client/ui/" + rel)
        except Exception as exc:
            note("移除 loose UI 失败 %s：%r" % (rel, exc))
    return removed


@register_kind('mod_ui_sync', groups=(), needs=())
def mod_ui_sync(store, ch):
    """全库补齐 Mod 车三张资料卡 UI 图（loose；幂等）。可传 units=[...] 只补指定单位。"""
    rep = sync_mod_ui_images(store, unit_ids=ch.get("units"))
    return {"ok": True, "units": rep["units"], "copied": rep["copiedCount"],
            "files": [x["path"] for x in rep["copied"]][:200],
            "skipped": len(rep["skipped"]), "warnings": rep["warnings"][:40],
            "byUnit": rep["byUnit"],
            "note": "Mod 车资料卡图补齐：新写 %d 张 loose、跳过 %d 张、警告 %d 条（重启游戏后生效；不用保存并安装）"
                    % (rep["copiedCount"], len(rep["skipped"]), len(rep["warnings"]))}
