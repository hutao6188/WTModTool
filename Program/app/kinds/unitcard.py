# -*- coding: utf-8 -*-
"""kind 域：unitcard（2 个，fix299）—— 新载具 / Mod 车「资料卡图 + 资料卡文字」一键化。

1) unit_ui_image：给任意 unit 写/换/撤三张 **loose UI 图**（文件名严格 = unit id，先备份旧 loose）：
   * avif（★主目标：资料卡/科技树卡片大图）`client/ui/tanks/<unit>.avif`，严格 512×256 AVIF；
   * ddsx（载具小图标，资料卡/编组/列表小图标，**不是**资料卡大图）`client/ui/units/<unit>.ddsx`，
     按实测放宽：DDSx+DXT5+高=68+宽 64–128（游戏内 4095 个图标高恒 68、宽 68–112；76×68 只是其中一种）；
   * svg（HUD/击杀图标）`client/ui/gameuiskin/<unit>_ico.svg`，`<svg` + viewBox≈40×40。
   来源：`dataB64`（上传现成文件）或 `from`（从模板车 loose/容器复制）；`remove` 撤销 loose 恢复容器默认。
   AVIF **只收现成文件**（本机无 Pillow/avifenc，工具不内置 AVIF 编码）；不合法一律拒绝并给中文原因。
   loose 覆盖立即生效（不用「保存并安装」）；工具预览/`/api/unitimg` 也 loose 优先。
2) unit_card_text：资料卡附加文字：
   * 活动载具（event）：wpcost `<wpcostKey>.event = wttool_event_<unit>` + `lang/menu.csv` 的
     `event/<id>` 行（en/ru/zh/ja/ko/zh-TW 六语同值，其余语列也填同值）；清空只删 wpcost `event`；
     改 char/lang → 走正常「保存并安装」（安装自动更新 charSHA256/langSHA256）。
   * 独占载具（exclusiveText，优先于活动载具）：写 `Mod/<mod>/vehicles.json` 对应条目的 `exclusiveText`
     （跨国副本同时记 `data/_cross_nation.json` 台账 `exclusiveText`，重启游戏由 WOP 启动器重建 registry）；
     清空=删字段；原生载具（无 Mod 条目）的独占文字需改 `gui/scripts/airinfo.nut`，本工具不改，明确报错提示。
"""
import base64
import json
import re
import struct
import time
from pathlib import Path

from ..core import Name, W, note
from ..registry import register_kind
from ..services import for_kind

_UNIT_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.\-]*$")

# slot → (宽松系路径模板, 容器名, 容器内成员模板, 中文用途/规格)
_SLOTS = {
    "avif": {"rel": "tanks/%s.avif", "pkg": "tex", "member": "tanks/%s.avif",
             "container": "client/ui/tex.vromfs.bin",
             "label": "资料卡图（资料卡 / 科技树卡片大图）",
             "spec": "512×256 AVIF"},
    "ddsx": {"rel": "units/%s.ddsx", "pkg": "atlases", "member": "units/%s.ddsx",
             "container": "client/ui/atlases.vromfs.bin",
             "label": "载具小图标（资料卡/编组/列表小图标，不是资料卡大图）",
             "spec": "WT DDSX/DXT5，高 68，宽 64–128（常用 76×68，按原图宽高）"},
    "svg": {"rel": "gameuiskin/%s_ico.svg", "pkg": "atlases", "member": "gameuiskin/%s_ico.svg",
            "container": "client/ui/atlases.vromfs.bin",
            "label": "HUD / 击杀图标（40×40 SVG）",
            "spec": "SVG，viewBox≈40×40"},
}


def _game_root():
    """游戏根目录（测试可 monkeypatch）。"""
    g = getattr(W, "GAME", None)
    if not g:
        raise RuntimeError("找不到游戏目录")
    return Path(g)


_KIND_DIRS = {"tank": "tanks", "air": "aircrafts", "helicopter": "aircrafts", "ship": "ships"}
_AIR_CLASSES = ("exp_fighter", "exp_assault", "exp_bomber", "exp_helicopter", "exp_strike_aircraft")
_SHIP_CLASSES = ("exp_cruiser", "exp_destroyer", "exp_gun_boat", "exp_torpedo_boat", "exp_submarine")


def _rel_for(slot, uid, kind="tank"):
    """fix302：资料卡大图按 kind 分目录（tanks/aircrafts/ships，客户端 getUnitTooltipImage 同款）。"""
    if slot == "avif":
        return "%s/%s.avif" % (_KIND_DIRS.get(str(kind or "tank").lower(), "tanks"), uid)
    return _SLOTS[slot]["rel"] % uid


def _unit_kind(store, uid):
    """unit → tank/air/ship（先查 STORE.units，再回退 catalog；未知按 tank）。"""
    low = str(uid or "").lower()
    try:
        for u in (getattr(store, "units", None) or []):
            if str(u.get("id") or "").lower() == low:
                return str(u.get("kind") or "tank")
    except Exception:
        pass
    try:
        from ..core.units import _load_catalog
        c = _load_catalog().get(low) or {}
        cls = str(c.get("class") or "")
        if cls in _AIR_CLASSES:
            return "air"
        if cls in _SHIP_CLASSES or str(c.get("rankType") or "") in ("Ship", "Boat"):
            return "ship"
    except Exception:
        pass
    return "tank"


def _check_unit(unit):
    u = str(unit or "").strip()
    if not u or len(u) > 80 or not _UNIT_RE.match(u):
        raise ValueError("unit id 不合法（只能是字母/数字/下划线/点/连字符，且不能以点或连字符开头）：%r" % (unit,))
    return u


# ------------------------------------------------------------------ 图片校验
def _png_like(raw):
    if raw[:8] == b"\x89PNG\r\n\x1a\n":
        return "PNG"
    if raw[:3] == b"\xff\xd8\xff":
        return "JPG"
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "WEBP"
    if raw[:6] in (b"GIF87a", b"GIF89a"):
        return "GIF"
    if raw[:2] == b"BM":
        return "BMP"
    return ""


def _validate_avif(raw):
    """资料卡图：AVIF（ftyp avif/avis）+ ispe 尺寸严格 512×256。返回 (w,h)。"""
    if len(raw) < 32:
        raise ValueError("资料卡图文件太小（%d 字节），不是有效 AVIF" % len(raw))
    other = _png_like(raw)
    if other:
        raise ValueError("这是 %s，不是 AVIF：请先转成 512×256 透明 AVIF（PS/Krita 导出 PNG → avifenc，"
                         "或 Pillow `save(..., format='AVIF')`，或在线转换工具）；工具不内置 AVIF 编码" % other)
    if raw[4:8] != b"ftyp" or raw[8:12] not in (b"avif", b"avis"):
        raise ValueError("不是 AVIF（文件头缺 ftyp/avif）；资料卡图必须是 512×256 AVIF")
    i = raw.find(b"ispe")
    if i < 0 or i + 16 > len(raw):
        raise ValueError("AVIF 文件头正常但读不到尺寸（缺 ispe）；请用 avifenc / Pillow 重新导出标准 AVIF")
    w = int.from_bytes(raw[i + 8:i + 12], "big")
    h = int.from_bytes(raw[i + 12:i + 16], "big")
    if (w, h) != (512, 256):
        raise ValueError("资料卡图必须是 512×256（2:1）的 AVIF，当前 %d×%d；请重新导出（资料卡/科技树卡片大图按 512×256 显示）" % (w, h))
    return w, h


_DDSX_COMP = (b"DXT5", b"DXT1", b"DXT3", b"BC7 ", b"ETC1", b"ETC2")


def _validate_ddsx(raw):
    """载具小图标：DDSx 头 + DXT5 + 高=68 + 宽 64–128（实测 4095 个图标高恒 68、宽 68–112）。返回 (w,h)。"""
    if len(raw) < 16:
        raise ValueError("载具小图标文件太小（%d 字节），不是有效 DDSX" % len(raw))
    if raw[:4] != b"DDSx":
        if raw[:4] == b"DDS ":
            raise ValueError("这是标准 .dds，不是 WT 的 .ddsx（游戏读不了）：请复制同尺寸原版 .ddsx 模板只替换像素，"
                             "或用 WT 图标导出/导入工具生成（保持 76×68、DXT5）")
        raise ValueError("不是 WT DDSX（文件头应为 DDSx，当前 %s）；不要直接放 .png/.jpg，请用原版 .ddsx 模板" % raw[:4].hex())
    comp = raw[4:8]
    if comp != b"DXT5":
        raise ValueError("DDSX 压缩格式必须是 DXT5（当前 %r）；请用 DXT5 原版 .ddsx 模板" % comp)
    w, h = struct.unpack_from("<HH", raw, 12)
    if h != 68 or not (64 <= w <= 128):
        raise ValueError("载具小图标 DDSX 尺寸不合游戏（实测高恒 68、宽 68–112，常用 76×68；按原图宽高）；"
                         "当前 %d×%d" % (w, h))
    return w, h


_SVG_SIZE_RE = re.compile(r'(?:viewBox\s*=\s*["\'])([^"\']+)(?:["\'])|(?:width\s*=\s*["\'])([0-9.]+)(?:px)?(?:["\'])|(?:height\s*=\s*["\'])([0-9.]+)(?:px)?(?:["\'])', re.I)


def _validate_svg(raw):
    """HUD/击杀图标：合法 <svg> + viewBox≈40×40（或 width/height≈40）+ 无脚本/外部实体。返回 (w,h)。"""
    if len(raw) > 512 * 1024:
        raise ValueError("SVG 过大（%d 字节，上限 512KB）；图标只需简单车形剪影" % len(raw))
    try:
        text = raw.decode("utf-8-sig")
    except Exception:
        raise ValueError("SVG 不是 UTF-8 文本")
    low = text.lower()
    if "<svg" not in low or "</svg>" not in low:
        raise ValueError("不是 SVG（缺 <svg>…</svg>）")
    if "<script" in low or "<!entity" in low or "javascript:" in low or "<foreignobject" in low:
        raise ValueError("SVG 含脚本/外部实体/foreignObject，已拒绝（只接受纯矢量图标）")
    vb = re.search(r'viewBox\s*=\s*["\']([^"\']+)["\']', text, re.I)
    w = h = None
    if vb:
        nums = re.findall(r"-?[0-9]*\.?[0-9]+", vb.group(1))
        if len(nums) == 4:
            w, h = float(nums[2]), float(nums[3])
    if w is None or h is None:
        mw = re.search(r'\bwidth\s*=\s*["\']([0-9.]+)(?:px)?["\']', text, re.I)
        mh = re.search(r'\bheight\s*=\s*["\']([0-9.]+)(?:px)?["\']', text, re.I)
        if mw and mh:
            w, h = float(mw.group(1)), float(mh.group(1))
    if w is None or h is None:
        raise ValueError("读不到 SVG 尺寸（需要 viewBox=\"0 0 40 40\" 或 width/height=40）")
    if not (39.0 <= w <= 41.0 and 39.0 <= h <= 41.0):
        raise ValueError("HUD/击杀图标应为 40×40（viewBox≈40×40，参考原版 viewBox=\"0 0 39.969 40\"），当前 %g×%g" % (w, h))
    return round(w, 3), round(h, 3)


_VALIDATORS = {"avif": _validate_avif, "ddsx": _validate_ddsx, "svg": _validate_svg}


def _validate(slot, raw):
    w, h = _VALIDATORS[slot](raw)
    return {"width": w, "height": h, "spec": _SLOTS[slot]["spec"], "label": _SLOTS[slot]["label"]}


# ------------------------------------------------------------------ 图片读写
def _read_image(root, slot, uid, kind="tank"):
    """loose 优先 → 容器；返回 (raw|None, source)。"""
    spec = _SLOTS[slot]
    rel = _rel_for(slot, uid, kind)
    p = root / "client" / "ui" / rel
    try:
        if p.is_file():
            return p.read_bytes(), "loose"
    except Exception:
        pass
    cp = root / spec["container"]
    if not cp.is_file():
        return None, ""
    pkg = None
    try:
        pkg = W.Package(spec["pkg"], cp)
        pkg.open()
        raw = pkg.raw(rel)
        return (raw, spec["container"]) if raw is not None else (None, "")
    except Exception:
        return None, ""
    finally:
        try:
            if pkg is not None:
                pkg.close()
        except Exception:
            pass


def _backup_loose(root, rel, ts):
    """备份旧 loose 文件（若存在）到 work/_backup_unit_ui/<ts>/<rel>；返回备份路径或 ""。"""
    src = root / "client" / "ui" / rel
    if not src.is_file():
        return ""
    dst = root / "work" / "_backup_unit_ui" / ts / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(src.read_bytes())
    return str(dst)


def _write_loose(root, slot, uid, raw, source, ts, kind="tank"):
    spec = _SLOTS[slot]
    rel = _rel_for(slot, uid, kind)
    info = _validate(slot, raw)          # 落盘前再次校验（模板/上传统一走这里）
    bkp = _backup_loose(root, rel, ts)
    dst = root / "client" / "ui" / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(raw)
    return {"slot": slot, "unit": uid, "path": "client/ui/" + rel, "bytes": len(raw),
            "width": info["width"], "height": info["height"], "spec": info["spec"],
            "label": info["label"], "source": source, "backup": bkp,
            "note": "已写 loose 覆盖（游戏优先读 client/ui/ 下同名文件），不用「保存并安装」；重启/重进游戏后生效"}


def _decode_b64(data, slot):
    s = str(data or "").strip()
    if s.startswith("data:"):
        s = s.split(",", 1)[-1]
    s = re.sub(r"\s+", "", s)
    if not s:
        raise ValueError("缺文件内容（dataB64 为空）")
    lim = {"avif": 4 * 1024 * 1024, "ddsx": 1 * 1024 * 1024, "svg": 512 * 1024}[slot]
    if len(s) > lim * 2:
        raise ValueError("文件过大（%s 上限约 %d KB）" % (_SLOTS[slot]["label"], lim // 1024))
    try:
        return base64.b64decode(s, validate=True)
    except Exception:
        raise ValueError("上传内容不是合法 base64（dataB64）")


@register_kind('unit_ui_image', groups=(), needs=())
def unit_ui_image(store, ch):
    """资料卡图/载具小图标/HUD 图标的 loose 覆盖写/换/撤（fix299）。见模块 docstring。"""
    root = _game_root()
    unit = _check_unit(ch.get("unit"))
    slot = str(ch.get("slot") or "").strip().lower()
    if slot not in _SLOTS and slot not in ("all",):
        raise ValueError("slot 只能是 avif（资料卡图）/ ddsx（载具小图标）/ svg（HUD 图标）/ all：%r" % (slot,))
    ts = time.strftime("%Y%m%d-%H%M%S")
    remove = bool(ch.get("remove"))
    src = str(ch.get("from") or "").strip()
    data = ch.get("dataB64")
    kind = _unit_kind(store, unit)          # fix302：资料卡大图按 kind 目录（tanks/aircrafts/ships）

    def one(sl):
        if remove:
            rel = _rel_for(sl, unit, kind)
            dst = root / "client" / "ui" / rel
            if not dst.is_file():
                return {"slot": sl, "unit": unit, "path": "client/ui/" + rel, "removed": False,
                        "note": "没有 loose 覆盖（当前显示容器默认图）"}
            bkp = _backup_loose(root, rel, ts)
            try:
                dst.unlink()
            except Exception as e:
                raise ValueError("删除旧 loose 失败：%r" % (e,))
            return {"slot": sl, "unit": unit, "path": "client/ui/" + rel, "removed": True,
                    "backup": bkp,
                    "note": "已撤销 loose 覆盖（恢复容器默认图）；不用「保存并安装」，重启/重进游戏后生效"}
        if src:
            tpl = _check_unit(src)
            raw, where = _read_image(root, sl, tpl, kind=kind)
            if raw is None:
                raise ValueError("模板车 %s 没有 %s（loose 与 %s 都没有）" % (tpl, _rel_for(sl, tpl, kind),
                                                                       _SLOTS[sl]["container"]))
            return _write_loose(root, sl, unit, raw, "from:%s(%s)" % (tpl, where), ts, kind=kind)
        if data is not None:
            raw = _decode_b64(data, sl)
            return _write_loose(root, sl, unit, raw, "upload", ts, kind=kind)
        raise ValueError("缺来源：请给 dataB64（上传文件）或 from（模板车 unit id），或 remove=true 撤销")

    if slot == "all":
        if not (remove or src):
            raise ValueError("slot=all 只支持 from（三张一起从模板复制）或 remove（三张一起撤销）；单张上传请用 avif/ddsx/svg")
        results, warnings = [], []
        for sl in ("avif", "ddsx", "svg"):
            try:
                results.append(one(sl))
            except Exception as e:
                if remove:
                    raise
                warnings.append("%s：%s" % (sl, e))
        if not results and warnings:
            raise ValueError("三张图都没写成功：" + "；".join(warnings))
        out = {"unit": unit, "slot": "all", "results": results}
        if warnings:
            out["warnings"] = warnings
        return out

    out = one(slot)
    out["unit"] = unit
    return out


# ------------------------------------------------------------------ 资料卡文字
def _sanitize_text(s, maxlen):
    t = re.sub(r"[\x00-\x1f\x7f]+", " ", str(s or "")).strip()
    t = t.replace('"', "'")
    if len(t) > maxlen:
        t = t[:maxlen]
    return t


def _find_mod_entry(root, unit):
    """在所有 Mod/*/vehicles.json 里按 unit 找条目：id / displayName / nativeFile 文件名主干（大小写不敏感）。
    返回 (mod名, 文件 Path, 数组, 下标, 条目 dict) 或 None。"""
    ul = str(unit).lower()
    mods = root / "Mod"
    if not mods.is_dir():
        return None
    for mf in sorted(mods.glob("*/vehicles.json")):
        try:
            arr = json.loads(mf.read_text(encoding="utf-8-sig"))
        except Exception:
            continue
        if not isinstance(arr, list):
            continue
        for i, ent in enumerate(arr):
            if not isinstance(ent, dict):
                continue
            cands = [str(ent.get("id") or "").strip().lower(),
                     str(ent.get("displayName") or "").strip().lower()]
            nf = str(ent.get("nativeFile") or "").replace("\\", "/").lower()
            stem = nf.rsplit("/", 1)[-1]
            if stem.endswith(".blk"):
                stem = stem[:-4]
            cands.append(stem)
            if ul and ul in cands:
                return mf.parent.name, mf, arr, i, ent
    return None


@register_kind('unit_card_text', groups=(), needs=('pkg', 'unit', 'lang', 'catalog'))
def unit_card_text(store, ch):
    """资料卡文字：活动载具 event（wpcost+lang 六语同值）/ 独占载具 exclusiveText（Mod vehicles.json）。"""
    svc = for_kind(store, ('pkg', 'unit', 'lang', 'catalog'), 'unit_card_text')
    root = _game_root()
    unit = _check_unit(ch.get("unit"))
    want_event = ("eventName" in ch) or bool(ch.get("clearEvent"))
    want_ex = ("exclusiveText" in ch) or bool(ch.get("clearExclusive"))
    if not want_event and not want_ex:
        raise ValueError("缺动作：eventName / clearEvent / exclusiveText / clearExclusive 至少给一个")
    out = {"unit": unit}
    notes = []

    # ---- ① 活动载具：wpcost event + lang/menu.csv event/<id> ----
    if want_event:
        wc = svc.pkg.char.load(W.WPC)
        wkey = None
        try:
            wkey = svc.unit.wpcost_key(unit)
        except Exception:
            wkey = None
        if not wkey:
            wkey = next((str(k) for k in wc.keys() if str(k).lower() == unit.lower()), None)
        node = W.first(wc, wkey) if wkey else None
        if not isinstance(node, dict):
            raise ValueError("wpcost 里没有该车 %s：活动载具 event 需要该车有 wpcost 条目（Mod/新载具请改用「独占载具文字」exclusiveText）" % unit)
        if bool(ch.get("clearEvent")) or not str(ch.get("eventName") or "").strip():
            if W.first(node, "event") is not None:
                try:
                    del node[Name.of("event")]
                except Exception:
                    node.pop(Name.of("event"), None)
                svc.pkg.char.put(W.WPC, wc)
                out["event"] = {"cleared": True, "wpcostKey": wkey}
                notes.append("活动载具 event 已删除（lang 里旧的 event/<id> 行保留未动）；改 char → 需点「保存并安装」才落盘")
            else:
                out["event"] = {"cleared": True, "wpcostKey": wkey, "note": "本来就没有 event"}
        else:
            txt = _sanitize_text(ch.get("eventName"), 80)
            if not txt:
                raise ValueError("活动载具文字为空（要清除请用 clearEvent=true）")
            eid = "wttool_event_" + re.sub(r"[^a-z0-9_]", "_", unit.lower())[:40]
            W.set_str(node, "event", eid)
            svc.pkg.char.put(W.WPC, wc)
            # lang/menu.csv：event/<id> 行（24 列；1..21 为各语言文字，22 Comments、23 max_chars）
            rows, bom = W.lang_rows(svc.lang.package, "lang/menu.csv")
            key = "event/" + eid
            row = ";".join(['"%s"' % key] + ['"%s"' % txt] * 21 + ['""', '""'])
            i = W.lang_find(rows, key)
            if i >= 0:
                rows[i] = row
            else:
                rows.append(row)
            data = (b"\xef\xbb\xbf" if bom else b"") + ("\r\n".join(rows) + "\r\n").encode("utf-8")
            svc.lang.package.put("lang/menu.csv", data)
            out["event"] = {"id": eid, "name": txt, "langKey": key, "wpcostKey": wkey,
                            "langFile": "lang/menu.csv", "langRowReplaced": i >= 0}
            notes.append("活动载具 event=%s / lang event/%s（六语同值同显示名）已写入内存；改 char+lang → 需点「保存并安装」才落盘" % (eid, eid))

    # ---- ② 独占载具：Mod/*/vehicles.json exclusiveText（优先于活动载具） ----
    if want_ex:
        found = _find_mod_entry(root, unit)
        if not found:
            raise ValueError("没找到该车的 Mod 条目（Mod/*/vehicles.json 的 id/displayName/nativeFile）："
                             "原生载具的独占文字需改 gui.vromfs.bin/scripts/airinfo.nut，本工具不改；"
                             "请确认是 Mod/新载具（如 mod_xxx / 新载具 id），或改用「活动载具」event")
        mod_name, mf, arr, idx, ent = found
        ts = time.strftime("%Y%m%d-%H%M%S")
        raw_txt = mf.read_text(encoding="utf-8-sig")
        try:
            bkp = root / "work" / "_backup_mod_vehicles" / ts / mod_name / "vehicles.json"
            bkp.parent.mkdir(parents=True, exist_ok=True)
            bkp.write_text(raw_txt, encoding="utf-8")
        except Exception:
            bkp = None
        clearing = bool(ch.get("clearExclusive")) or not str(ch.get("exclusiveText") or "").strip()
        txt = "" if clearing else _sanitize_text(ch.get("exclusiveText"), 120)
        if clearing:
            ent.pop("exclusiveText", None)
        else:
            ent["exclusiveText"] = txt
        mf.write_text(json.dumps(arr, ensure_ascii=False, indent=2) + ("\n" if raw_txt.endswith("\n") or True else ""),
                      encoding="utf-8")
        # 跨国副本：同步 data/_cross_nation.json 台账里的 exclusiveText，防 fix_tree 重渲染回旧值
        ledger_hit = False
        if mod_name == "wt_cross_nation":
            try:
                items = svc.catalog.cross_load()
                for it in items:
                    if isinstance(it, dict) and str(it.get("id") or "").lower() == unit.lower():
                        if clearing:
                            it.pop("exclusiveText", None)
                        else:
                            it["exclusiveText"] = txt
                        ledger_hit = True
                if ledger_hit:
                    svc.catalog.cross_save(items)
            except Exception as e:
                note("跨国台账同步失败（vehicles.json 已改）：%r" % (e,))
        out["exclusiveText"] = {"mod": mod_name, "file": "Mod/%s/vehicles.json" % mod_name,
                                "entryId": ent.get("id"), "text": txt, "cleared": clearing,
                                "ledgerSynced": ledger_hit,
                                "backup": str(bkp) if bkp else ""}
        notes.append("独占载具 exclusiveText 已%s Mod/%s/vehicles.json（优先于活动载具）；重启游戏（WOP 启动器重建 registry）后生效%s"
                     % ("清除" if clearing else "写入", mod_name, "；台账已同步" if ledger_hit else ""))

    if notes:
        out["notes"] = notes
    return out
