# -*- coding: utf-8 -*-
"""app/store/install/guipatch.py —— fix300 ②：GUI 补丁「科技树底部横向滚动 + 点击穿透」。

外部补丁（独立于 aces/char/lang 的「保存并安装」管线）：直接改 `client/gui.vromfs.bin`：
  * 只替换 3 个脚本成员：`scripts/shop/shop.nut`、`scripts/shop/shopunitcellfill.nut`、
    `scripts/modalinfo/modalinfo.nut`（实际路径全小写）；
  * 内存重打包（wtlib.fast_repack）+ `BinFile.pack_into` + 末尾 256 字节 trailer 原样追加；
  * 写前备份 `work/_backup_gui/<ts>/gui.vromfs.bin`；原子替换；更新 `data/client-build.json` 的 `guiSHA256`；
  * apply/restore 都幂等；restore 按 `// [WT-TOOL-GUITREE] BEGIN/END` 标记精确删除（保留用户其它 gui 改动）；
  * 游戏运行中（aces.exe / WarThunderOffline.exe）只读状态、拒改（`check_game_running`）；
  * 只做《科技树底部横向滚动_修改说明.md》说的 3 处：不加 onUpdate/定时器/标题重建/overflow-y/全局关 isModalTooltip。

补丁内容（严格按 md）：
  1) shop.nut::fillAircraftsList()：在 `let containersWidth = ...` 行后插横向滚动段（visible/scroll div、
     itemWidth*containersWidth>totalWidth → scrollDiv.width + overflow-x="auto"，否则 fw/visible，末尾 scrollToX(0)）。
  2) shopunitcellfill.nut：3 处 tooltip 参数 → `tooltipParams.__merge({ isShopTreeTooltip = true })`
     （getUnitFixedParams 的 UNIT；getGroupStatusTbl 的 UNIT_PACK 与 UNIT）。
  3) modalinfo.nut::addModalInfo()：`fillTooltip` + `applyPendingChanges(false)` 后插
     `if (params?.isShopTreeTooltip) { input-transparent/total-input-transparent = "yes"; 隐藏 closeAllWindowsInfo* }`。
"""
import hashlib
import io
import os
import re
import time
from pathlib import Path

from ...core import W, check_game_running, json, note

GUI_REL = "client/gui.vromfs.bin"
SHOP_REL = "scripts/shop/shop.nut"
CELL_REL = "scripts/shop/shopunitcellfill.nut"
MODAL_REL = "scripts/modalinfo/modalinfo.nut"
MARK = "// [WT-TOOL-GUITREE]"
BEGIN = "// [WT-TOOL-GUITREE] BEGIN"
END = "// [WT-TOOL-GUITREE] END"

SHOP_ANCHOR = "    let containersWidth = treeData.sectionsPos[treeData.sectionsPos.len() - 1] - treeData.sectionsPos[0]"
SHOP_BLOCK = [
    "    // [WT-TOOL-GUITREE] BEGIN 科技树比屏幕宽时启用原生横向滚动（只加这一段：不加定时器/不改标题/不重建页面）",
    '    let visibleDiv = this.scene.findObject("shop_items_visible_div")',
    '    let scrollDiv = this.scene.findObject("shop_items_scroll_div")',
    "    if (visibleDiv?.isValid() && scrollDiv?.isValid()) {",
    "      if (itemWidth * containersWidth > totalWidth) {",
    '        let extraScrollWidth = this.guiScene.calcString("1@modBlockTierNumHeight", null)',
    '          + this.guiScene.calcString("1@scrollBarSize", null)',
    "        scrollDiv.width = itemWidth * containersWidth + extraScrollWidth + 2",
    '        visibleDiv["overflow-x"] = "auto"',
    "      }",
    "      else {",
    '        scrollDiv.width = "fw"',
    '        visibleDiv["overflow-x"] = "visible"',
    "      }",
    "      visibleDiv.scrollToX(0)",
    "    }",
    "    // [WT-TOOL-GUITREE] END",
]

CELL_OLD_UNIT = 'getTooltipType("UNIT").getTooltipId(unit.name, tooltipParams)'
CELL_NEW_UNIT = 'getTooltipType("UNIT").getTooltipId(unit.name, tooltipParams.__merge({ isShopTreeTooltip = true }))'
CELL_OLD_PACK_END = "        }, tooltipParams)"
CELL_NEW_PACK_END = "        }, tooltipParams.__merge({ isShopTreeTooltip = true }))"
CELL_OLD_GROUP_UNIT = 'getTooltipType("UNIT").getTooltipId(isAgdsGroup ? unitsList[0].name : primaryUnit.name, tooltipParams)'
CELL_NEW_GROUP_UNIT = 'getTooltipType("UNIT").getTooltipId(isAgdsGroup ? unitsList[0].name : primaryUnit.name, tooltipParams.__merge({ isShopTreeTooltip = true }))'
_CELL_MERGE = "tooltipParams.__merge({ isShopTreeTooltip = true })"
CELL_REPL = ((CELL_OLD_UNIT, CELL_NEW_UNIT), (CELL_OLD_PACK_END, CELL_NEW_PACK_END),
             (CELL_OLD_GROUP_UNIT, CELL_NEW_GROUP_UNIT))

MODAL_ANCHOR = "  infoWnd.getScene().applyPendingChanges(false)"
MODAL_BLOCK = [
    "  // [WT-TOOL-GUITREE] BEGIN 科技树悬停资料卡点击穿透（不全局关 isModalTooltip）",
    "  if (params?.isShopTreeTooltip) {",
    '    infoWnd["input-transparent"] = "yes"',
    '    infoWnd["total-input-transparent"] = "yes"',
    '    foreach (hintId in ["closeAllWindowsInfo", "closeAllWindowsInfoByMouse"]) {',
    "      let hintObj = infoWnd.findObject(hintId)",
    "      if (hintObj?.isValid())",
    "        hintObj.show(false)",
    "    }",
    "  }",
    "  // [WT-TOOL-GUITREE] END",
]

_BLOCK_RE = re.compile(
    r"[ \t]*// \[WT-TOOL-GUITREE\] BEGIN[^\r\n]*\r?\n"
    r".*?[ \t]*// \[WT-TOOL-GUITREE\] END[^\r\n]*(?:\r?\n)?", re.S)


def _game_root():
    g = getattr(W, "GAME", None)
    if not g:
        raise RuntimeError("找不到游戏目录")
    return Path(g)


def _game_running():
    """游戏客户端是否在跑（True/False/None）。测试可 monkeypatch。"""
    try:
        return check_game_running()
    except Exception:
        return None


def _eol(text):
    return "\r\n" if "\r\n" in text else "\n"


def _decode(raw):
    bom = raw[:3] == b"\xef\xbb\xbf"
    return raw[3:].decode("utf-8") if bom else raw.decode("utf-8"), bom


def _encode(text, bom):
    return (b"\xef\xbb\xbf" if bom else b"") + text.encode("utf-8")


def _line_re(line):
    return re.compile(r"(?m)^" + re.escape(line) + r"\r?$")


def _insert_block(text, anchor, block):
    """在 anchor 行后插入 block（保留文件 EOL 风格；anchor 必须唯一整行匹配）。"""
    hits = _line_re(anchor).findall(text)
    if len(hits) != 1:
        raise ValueError("锚点行不唯一/缺失（找到 %d 处）：%s" % (len(hits), anchor.strip()[:80]))
    eol = _eol(text)
    m = _line_re(anchor).search(text)
    pos = text.find("\n", m.start())
    if pos < 0:
        pos = len(text)
        ins = eol + eol.join(block) + eol
    else:
        pos += 1
        ins = eol.join(block) + eol
    return text[:pos] + ins + text[pos:]


def _strip_block(text):
    return _BLOCK_RE.sub("", text, count=1)


def _apply_shop(text):
    if MARK in text:
        return text, False
    if "shop_items_scroll_div" in text or 'overflow-x' in text:
        raise ValueError("scripts/shop/shop.nut 里已有同类横向滚动补丁（没有 WT-TOOL 标记），为避免重复注入已中止；请先还原成干净脚本")
    return _insert_block(text, SHOP_ANCHOR, SHOP_BLOCK), True


def _restore_shop(text):
    if MARK not in text:
        return text, False
    out = _strip_block(text)
    if MARK in out:
        raise ValueError("scripts/shop/shop.nut 里有多处 WT-TOOL 标记，无法精确还原；请用备份手动恢复")
    return out, True


def _apply_cell(text):
    has = text.count("isShopTreeTooltip")
    if has:
        if all(new in text for _o, new in CELL_REPL):
            return text, False
        raise ValueError("scripts/shop/shopunitcellfill.nut 已有部分 isShopTreeTooltip 改动（非本工具完整补丁），请先还原/手动处理")
    out = text
    for old, new in CELL_REPL:
        c = out.count(old)
        if c != 1:
            raise ValueError("scripts/shop/shopunitcellfill.nut 锚点不唯一/缺失（找到 %d 处）：%s" % (c, old[:70]))
        out = out.replace(old, new, 1)
    return out, True


def _restore_cell(text):
    if "isShopTreeTooltip" not in text:
        return text, False
    out = text.replace(_CELL_MERGE, "tooltipParams")
    if "isShopTreeTooltip" in out:
        raise ValueError("scripts/shop/shopunitcellfill.nut 还原后仍残留 isShopTreeTooltip（可能含非本工具改动），未写盘")
    return out, True


def _apply_modal(text):
    if MARK in text:
        return text, False
    if "isShopTreeTooltip" in text or "input-transparent" in text:
        raise ValueError("scripts/modalinfo/modalinfo.nut 里已有同类点击穿透补丁（没有 WT-TOOL 标记），为避免重复注入已中止；请先还原成干净脚本")
    return _insert_block(text, MODAL_ANCHOR, MODAL_BLOCK), True


def _restore_modal(text):
    if MARK not in text:
        return text, False
    out = _strip_block(text)
    if MARK in out or "isShopTreeTooltip" in out:
        raise ValueError("scripts/modalinfo/modalinfo.nut 里有多处 WT-TOOL 标记/残留，无法精确还原；请用备份手动恢复")
    return out, True


# ------------------------------------------------------------------ 容器读写/校验
_TARGETS = ((SHOP_REL, _apply_shop, _restore_shop),
            (CELL_REL, _apply_cell, _restore_cell),
            (MODAL_REL, _apply_modal, _restore_modal))


def _read_container(container):
    """读 gui 容器 → (成员路径列表, {lower: 实际路径}, {lower: raw bytes})。只读。"""
    with W.BinFile(container) as bp, W.VromfsFile(bp) as ap:
        paths = [str(i.path).replace("\\", "/") for i in ap.info_map.values()]
        lower = {p.lower(): p for p in paths}
        raws = {}
        for p in paths:
            if p.lower() not in (SHOP_REL, CELL_REL, MODAL_REL):
                continue
            buf = io.BytesIO()
            ap.unpack_into(Path(p), buf)
            raws[p.lower()] = buf.getvalue()
    return paths, lower, raws


def _container_sha1_map(container):
    """整个容器所有成员的 sha1（用于校验：非目标成员一律不变）。"""
    out = {}
    with W.BinFile(container) as bp, W.VromfsFile(bp) as ap:
        for info in ap.info_map.values():
            p = str(info.path).replace("\\", "/")
            buf = io.BytesIO()
            ap.unpack_into(Path(p), buf)
            out[p] = hashlib.sha1(buf.getvalue()).hexdigest()
    return out


def _read_scripts(container):
    """当前 3 个脚本的文本 + BOM 标记 + 实际成员路径（只读）。"""
    with W.BinFile(container) as bp, W.VromfsFile(bp) as ap:
        lower = {str(i.path).replace("\\", "/").lower(): str(i.path).replace("\\", "/")
                 for i in ap.info_map.values()}
        out = {}
        for rel in (SHOP_REL, CELL_REL, MODAL_REL):
            actual = lower.get(rel)
            if not actual:
                raise ValueError("gui 容器里找不到 %s" % rel)
            buf = io.BytesIO()
            ap.unpack_into(Path(actual), buf)
            text, bom = _decode(buf.getvalue())
            out[rel] = {"path": actual, "text": text, "bom": bom}
        return out


def _sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _manifest_info(root):
    mp = root / "data/client-build.json"
    try:
        m = json.loads(mp.read_text(encoding="utf-8-sig"))
        return mp, m
    except Exception:
        return mp, {}


def _set_gui_sha_manifest(root, sha):
    """更新 data/client-build.json 的 guiSHA256（保留其它键/顺序；原子写）。"""
    mp, m = _manifest_info(root)
    if not isinstance(m, dict) or not m:
        raise ValueError("读不到 data/client-build.json，无法更新 guiSHA256")
    m["guiSHA256"] = sha
    tmp = mp.with_suffix(mp.suffix + ".tmp")
    tmp.write_text(json.dumps(m, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, mp)


def _backup_path(root, name="gui.vromfs.bin"):
    ts = time.strftime("%Y%m%d-%H%M%S")
    d = root / "work" / "_backup_gui" / ts
    d.mkdir(parents=True, exist_ok=True)
    return d / name


def _verify_new(new_container, source_container, edited_sha1, orig_sha1, log_note=None):
    """校验新容器：成员集合一致；非目标成员 sha1 不变；目标成员 = 新字节 sha1；末尾 256B trailer 与源一致。"""
    new_map = _container_sha1_map(new_container)
    if set(new_map) != set(orig_sha1):
        raise RuntimeError("成员集合变化：多 %s / 少 %s"
                           % (sorted(set(new_map) - set(orig_sha1))[:5],
                              sorted(set(orig_sha1) - set(new_map))[:5]))
    changed_ok = True
    for p, sha in new_map.items():
        if p in edited_sha1:
            if sha != edited_sha1[p]:
                changed_ok = False
                raise RuntimeError("目标成员校验失败（%s）" % p)
        elif sha != orig_sha1[p]:
            raise RuntimeError("非目标成员被意外改动：%s" % p)
    src_tail = Path(source_container).read_bytes()[-256:]
    new_tail = Path(new_container).read_bytes()[-256:]
    if src_tail != new_tail:
        raise RuntimeError("末尾 256 字节 trailer 不一致（引擎/启动器会不认）")
    if not changed_ok:
        raise RuntimeError("目标成员内容校验失败")
    return new_map


def _rewrite_container(root, edits, action):
    """按 edits={rel: (new_text, bom)} 重打包 gui 容器并原子替换 + 更新量单。返回结果 dict。"""
    container = root / GUI_REL
    if not container.is_file():
        raise ValueError("找不到 %s" % GUI_REL)
    _mp, _m = _manifest_info(root)
    if not isinstance(_m, dict) or "guiSHA256" not in _m:
        raise ValueError("data/client-build.json 不可读或缺 guiSHA256，无法更新清单（未改动 gui）")
    old_sha = _sha256_file(container)
    orig_map = _container_sha1_map(container)
    scripts = _read_scripts(container)
    edited_paths = {}
    edited_sha1 = {}
    for rel, (new_text, bom) in edits.items():
        raw = _encode(new_text, bom)
        edited_paths[scripts[rel]["path"]] = raw
        edited_sha1[scripts[rel]["path"]] = hashlib.sha1(raw).hexdigest()
    # 内存重打包（只替换目标成员；其余成员逐字节沿用原容器）
    with W.BinFile(container) as bp, W.VromfsFile(bp) as ap:
        raw_bytes, wanted = W.fast_repack(ap, edited_paths, extended=False, checked=False)
    if set(wanted) != set(orig_map):
        raise RuntimeError("重打包成员集合不一致（%s vs %s）" % (len(wanted), len(orig_map)))
    for p, sha in wanted.items():
        if p not in edited_sha1 and sha != orig_map[p]:
            raise RuntimeError("重打包后非目标成员内容变化：%s" % p)
    tmp = container.with_name(container.name + ".incoming")
    try:
        raw = io.BytesIO(raw_bytes)
        with tmp.open("wb") as f:
            W.BinFile.pack_into(raw, f, W.PlatformType.PC, W.VERSION, True, True, len(raw_bytes))
            with container.open("rb") as tr:          # 末尾 256 字节原样追加（少了游戏不认）
                tr.seek(-256, 2)
                f.write(tr.read(256))
        _verify_new(tmp, container, edited_sha1, orig_map)
        # 重新读脚本确认补丁在（新容器可被 VromfsFile 正常打开）
        s2 = _read_scripts(tmp)
        for rel, (new_text, _bom) in edits.items():
            if s2[rel]["text"] != new_text:
                raise RuntimeError("新容器回读脚本不一致：%s" % rel)
        bkp = _backup_path(root, "gui.vromfs.bin" if action == "apply" else "gui.before-restore.vromfs.bin")
        bkp.write_bytes(container.read_bytes())
        os.replace(tmp, container)
    finally:
        try:
            if tmp.exists():
                tmp.unlink()
        except Exception:
            pass
    new_sha = _sha256_file(container)
    try:
        _set_gui_sha_manifest(root, new_sha)
    except Exception:
        # 清单写不进去 → 回滚容器（不留「文件换了、清单没换」的半成品）
        try:
            container.write_bytes(Path(bkp).read_bytes())
        except Exception:
            pass
        raise
    return {"container": str(container), "guiSha256": new_sha, "oldGuiSha256": old_sha,
            "backup": str(bkp), "changedMembers": sorted(edited_paths), "memberCount": len(wanted)}


# ------------------------------------------------------------------ 对外：状态 / 应用 / 还原
def gui_patch_state(root=None):
    root = Path(root) if root else _game_root()
    st = {"applied": False, "partial": False, "external": False,
          "shop": False, "cell": False, "modal": False,
          "anchors": {"shop": False, "cell": False, "modal": False},
          "hasBackup": False, "backup": "",
          "guiSha256": "", "manifestGuiSha256": "", "manifestMatches": False,
          "gameRunning": False, "error": ""}
    try:
        run = _game_running()
        st["gameRunning"] = run is True
        st["gameRunningUnknown"] = run is None
        container = root / GUI_REL
        if not container.is_file():
            st["error"] = "找不到 %s" % GUI_REL
            return st
        st["guiSha256"] = _sha256_file(container)
        _mp, m = _manifest_info(root)
        st["manifestGuiSha256"] = str(m.get("guiSHA256") or "")
        st["manifestMatches"] = bool(st["manifestGuiSha256"]) and st["manifestGuiSha256"] == st["guiSha256"]
        sc = _read_scripts(container)
        shop, cell, modal = sc[SHOP_REL]["text"], sc[CELL_REL]["text"], sc[MODAL_REL]["text"]
        st["shop"] = MARK in shop
        st["cell"] = "isShopTreeTooltip" in cell
        st["modal"] = MARK in modal
        st["anchors"] = {
            "shop": len(_line_re(SHOP_ANCHOR).findall(shop)) == 1 or st["shop"],
            "cell": all(cell.count(o) == 1 for o, _n in CELL_REPL) or st["cell"],
            "modal": len(_line_re(MODAL_ANCHOR).findall(modal)) == 1 or st["modal"],
        }
        st["external"] = bool(("shop_items_scroll_div" in shop or "overflow-x" in shop) and not st["shop"]) \
            or bool(("isShopTreeTooltip" in modal or "input-transparent" in modal) and not st["modal"])
        st["applied"] = st["shop"] and st["cell"] and st["modal"]
        st["partial"] = (st["shop"] or st["cell"] or st["modal"]) and not st["applied"]
        bdir = root / "work" / "_backup_gui"
        if bdir.is_dir():
            baks = sorted(bdir.glob("*/gui.vromfs.bin"))
            if baks:
                st["hasBackup"] = True
                st["backup"] = str(baks[-1])
    except Exception as exc:
        st["error"] = "%s: %s" % (type(exc).__name__, exc)
    return st


def _guard_running(action):
    run = _game_running()
    if run is True:
        raise RuntimeError("游戏正在运行（aces.exe / WarThunderOffline.exe）：请先关闭游戏再%s界面补丁" % action)
    if run is None:
        raise RuntimeError("无法确认游戏是否在运行，为安全起见未%s界面补丁（请关闭游戏后重试）" % action)


def gui_patch_apply(root=None):
    root = Path(root) if root else _game_root()
    st = gui_patch_state(root)
    if st.get("error") and not st.get("guiSha256"):
        raise ValueError(st["error"])
    _guard_running("应用")
    if st["applied"]:
        return {"ok": True, "already": True, "note": "界面补丁已经应用（无需重复）", **st}
    if st["external"]:
        raise ValueError("gui 里已有非本工具打的同类补丁（没有 [WT-TOOL-GUITREE] 标记），为避免重复注入已中止；"
                         "请先还原为干净脚本或手动处理")
    container = root / GUI_REL
    scripts = _read_scripts(container)
    edits, changed = {}, []
    for rel, apply_fn, _restore_fn in _TARGETS:
        text, bom = scripts[rel]["text"], scripts[rel]["bom"]
        new_text, did = apply_fn(text)
        if did:
            edits[rel] = (new_text, bom)
            changed.append(rel)
    if not edits:
        return {"ok": True, "already": True, "note": "界面补丁已经应用（无需重复）", **gui_patch_state(root)}
    info = _rewrite_container(root, edits, "apply")
    out = {"ok": True, "already": False, "note": "界面补丁已应用（重启游戏后生效）", **gui_patch_state(root)}
    out.update(info)
    return out


def gui_patch_restore(root=None):
    root = Path(root) if root else _game_root()
    st = gui_patch_state(root)
    if st.get("error") and not st.get("guiSha256"):
        raise ValueError(st["error"])
    _guard_running("还原")
    if not (st["shop"] or st["cell"] or st["modal"]):
        if st["external"]:
            raise ValueError("gui 里是别人/手工打的同类补丁（没有 [WT-TOOL-GUITREE] 标记），无法按标记精确还原；"
                             "请用备份 gui.vromfs.bin 手动恢复")
        return {"ok": True, "already": True, "restored": True, "note": "界面补丁本来就没打（无需还原）", **st}
    container = root / GUI_REL
    scripts = _read_scripts(container)
    edits, changed = {}, []
    for rel, _apply_fn, restore_fn in _TARGETS:
        text, bom = scripts[rel]["text"], scripts[rel]["bom"]
        new_text, did = restore_fn(text)
        if did:
            edits[rel] = (new_text, bom)
            changed.append(rel)
    if not edits:
        return {"ok": True, "already": True, "restored": True, "note": "界面补丁本来就没打（无需还原）", **st}
    info = _rewrite_container(root, edits, "restore")
    out = {"ok": True, "already": False, "restored": True, "note": "界面补丁已还原（重启游戏后生效）", **gui_patch_state(root)}
    out.update(info)
    return out


class GuiPatchMixin:
    """fix300 ②：设置页「界面补丁：科技树底部横向滚动 + 点击穿透」的 Store 方法。"""

    def gui_patch_state(self):
        return gui_patch_state()

    def gui_patch_action(self, action):
        act = str(action or "").strip().lower()
        try:
            if act == "apply":
                return gui_patch_apply()
            if act == "restore":
                return gui_patch_restore()
            return {"ok": False, "error": "action 只能是 apply / restore", **gui_patch_state()}
        except Exception as exc:
            return {"ok": False, "error": "%s: %s" % (type(exc).__name__, exc), **gui_patch_state()}
