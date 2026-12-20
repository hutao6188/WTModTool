# -*- coding: utf-8 -*-
"""fix338 回归自测：服务端草稿落盘 + 启动恢复/丢弃 + 版本冲突 409 + install 清草稿。

纯本地内存沙箱：真实 Store.boot() 读归档（只读）但不 install、不写 F: 游戏文件；
草稿写到 tempfile 目录（monkeypatch app.store.drafts.DRAFTS_DIR），不碰真实 data/drafts。
用法：runtime\\python\\python.exe selftest_fix338.py
"""
import sys, os, json, tempfile, shutil
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wtlib as W
import server
from app import runtime as _rt
from app.store import drafts as _drafts
from app.store import save as _save_mod
from app.webapi.handlers_post import PostRoutesMixin
from app.core import PROGRAM_DIR

FAIL = []
def chk(name, cond, detail=""):
    print(("  [OK]   " if cond else "  [FAIL] ") + name + ((" — " + str(detail)) if detail not in ("", None) else ""))
    if not cond:
        FAIL.append(name)

class FakeH:
    def __init__(self):
        self.last = None
        self.calls = []
    def _send(self, code, obj, *a, **k):
        self.last = (int(code), obj)
        self.calls.append(self.last)
        return self.last
    def _not_ready_payload(self):
        return {"reason": "booting", "message": "booting"}

def _icon(st, unit, slot, preset):
    rr = st.unit_rel(unit); rel = rr[1] if isinstance(rr, (tuple, list)) else rr
    t = st.aces.load(rel); ws = W.first(t, "WeaponSlots")
    for sl in W.all_of(ws, "WeaponSlot"):
        if W.num_plain(W.gv(sl, "index")) != slot:
            continue
        for pr in W.all_of(sl, "WeaponPreset"):
            if W.gvt(pr, "name") == preset:
                return W.gvt(pr, "iconType")
    return None

def _save(h, changes, **extra):
    p = {"changes": changes}; p.update(extra)
    return PostRoutesMixin._route_post_6(h, "/api/save", p)

def _draft(h, action):
    return PostRoutesMixin._route_post_draft(h, "/api/draft", {"action": action})

def main():
    tmp = Path(tempfile.mkdtemp(prefix="fix338_drafts_"))
    old_dir = _drafts.DRAFTS_DIR
    old_rt = _rt.STORE
    _old_hist_file = _save_mod.FIELD_HISTORY_FILE
    _save_mod.FIELD_HISTORY_FILE = tmp / "field-history.json"
    _drafts.DRAFTS_DIR = tmp
    try:
        print("\n[A] 首次保存 → 草稿落盘（data/drafts/current.json）")
        st1 = server.Store(); st1.boot()
        if not st1.ready:
            print("Store 未就绪"); return 1
        _rt.STORE = st1
        h = FakeH()
        chk("全新启动：无草稿（exists=False, version=0）", st1.draft_info().get("exists") is False and st1.draft_info().get("version") == 0, st1.draft_info())
        C1 = {"kind": "hardpoint_set_emitter", "unit": "f_15ex", "slotIndex": 1,
              "preset": "aim_9m_slot1", "iconType": "fix338_test_icon"}
        code, rep = _save(h, [C1])
        f = tmp / "current.json"
        chk("/api/save（不带 baseVersion）成功；响应 draftVersion=1、draft.count=1",
            code == 200 and rep.get("ok") and rep.get("draftVersion") == 1 and (rep.get("draft") or {}).get("count") == 1,
            (code, rep.get("ok"), rep.get("draftVersion"), rep.get("draft")))
        chk("草稿文件已落盘且内容含 change/ts/version", f.is_file() and json.loads(f.read_text(encoding="utf-8")).get("changes") == [C1],
            f.is_file() and f.stat().st_size)
        d1 = json.loads(f.read_text(encoding="utf-8"))
        chk("草稿 schema/字段：schema=wtmodtool-draft-v1、ts 有值、results 记录 kind",
            d1.get("schema") == "wtmodtool-draft-v1" and bool(d1.get("ts")) and isinstance(d1.get("results"), list),
            (d1.get("schema"), d1.get("ts"), d1.get("results")))
        chk("内存当前值 = fix338_test_icon；draft_info orphan=False", _icon(st1, "f_15ex", 1, "aim_9m_slot1") == "fix338_test_icon" and st1.draft_info().get("orphan") is False)
        chk("status() 带 draft 摘要（exists/count/ts/version/orphan）",
            isinstance(st1.status().get("draft"), dict) and st1.status()["draft"].get("exists") is True
            and st1.status()["draft"].get("count") == 1, st1.status().get("draft"))

        print("\n[B] 第二次保存累计 → 草稿 count=2、version=2；旧 baseVersion → 409，不静默覆盖")
        C2 = {"kind": "hardpoint_set_emitter", "unit": "f_15ex", "slotIndex": 1,
              "preset": "aim_120d_slot1", "iconType": "fix338_test_icon2"}
        code, rep = _save(h, [C2], baseVersion=1)
        chk("带正确 baseVersion=1 → 200、version=2、count=2（累计）",
            code == 200 and rep.get("ok") and rep.get("draftVersion") == 2 and (rep.get("draft") or {}).get("count") == 2,
            (code, rep.get("draftVersion"), (rep.get("draft") or {}).get("count")))
        C3 = {"kind": "hardpoint_set_emitter", "unit": "f_15ex", "slotIndex": 1,
              "preset": "aim_120b_slot1", "iconType": "fix338_should_not_apply"}
        old_icon = _icon(st1, "f_15ex", 1, "aim_120b_slot1")
        code, rep = _save(h, [C3], baseVersion=1)      # 旧版本
        chk("旧 baseVersion=1 → HTTP 409 + code=draft_conflict + 当前 draftVersion=2",
            code == 409 and rep.get("code") == "draft_conflict" and rep.get("draftVersion") == 2, (code, rep.get("code"), rep.get("draftVersion")))
        chk("409 时未 apply（aim_120b_slot1 icon 未变）/ 草稿仍 count=2 version=2",
            _icon(st1, "f_15ex", 1, "aim_120b_slot1") == old_icon and st1.draft_info().get("count") == 2 and st1.draft_info().get("version") == 2,
            (_icon(st1, "f_15ex", 1, "aim_120b_slot1"), old_icon, st1.draft_info()))

        print("\n[C] 模拟重启（新 Store.boot）→ 检测到上次未安装草稿；恢复重放")
        st2 = server.Store(); st2.boot()
        if not st2.ready:
            print("Store2 未就绪"); return 1
        _rt.STORE = st2
        before_icon = _icon(st2, "f_15ex", 1, "aim_9m_slot1")
        di = st2.draft_info()
        chk("新进程读到草稿：exists=True、count=2、version=2、orphan=True、ts 保留",
            di.get("exists") is True and di.get("count") == 2 and di.get("version") == 2 and di.get("orphan") is True and bool(di.get("ts")), di)
        chk("重启后内存未自动应用（aim_9m_slot1 icon 仍是原值，等用户选择恢复/丢弃）", before_icon != "fix338_test_icon", before_icon)
        h2 = FakeH()
        code, rep = _draft(h2, "restore")
        chk("/api/draft restore → 200 ok、restored=2、orphan 清掉（False）",
            code == 200 and rep.get("ok") is True and rep.get("restored") == 2 and (rep.get("draft") or {}).get("orphan") is False,
            (code, rep.get("ok"), rep.get("restored"), (rep.get("draft") or {}).get("orphan")))
        chk("恢复重放成功：aim_9m_slot1=fix338_test_icon、aim_120d_slot1=fix338_test_icon2",
            _icon(st2, "f_15ex", 1, "aim_9m_slot1") == "fix338_test_icon" and _icon(st2, "f_15ex", 1, "aim_120d_slot1") == "fix338_test_icon2",
            (_icon(st2, "f_15ex", 1, "aim_9m_slot1"), _icon(st2, "f_15ex", 1, "aim_120d_slot1")))
        chk("恢复后草稿仍在（未安装，可继续保存/安装）且 version 递增", st2.draft_info().get("exists") is True and st2.draft_info().get("count") == 2 and st2.draft_info().get("version", 0) > 2, st2.draft_info())
        chk("恢复后 /api/pending 能看到改动（dirty 非空）", any(pk.edited for pk in st2.packages))

        print("\n[D] install 成功 → 草稿清掉（用假 install 验证 handler 清理，不真正写 F:）")
        real_install = st2.install
        st2.install = lambda tag="webtool": {"ok": True, "note": "fake-install-for-test"}
        h3 = FakeH()
        try:
            code, rep = PostRoutesMixin._route_post_7(h3, "/api/install", {"sync": 1})
        finally:
            st2.install = real_install
        chk("/api/install 返回 ok → 草稿文件删除、draft_info exists=False",
            code == 200 and rep.get("ok") is True and not (tmp / "current.json").is_file() and st2.draft_info().get("exists") is False,
            (code, rep.get("ok"), st2.draft_info()))

        print("\n[E] 丢弃（discard）：写一条新草稿 → 冷加载 orphan=True → discard 删文件")
        code, rep = _save(h2, [C1], baseVersion=st2.draft_info().get("version"))
        chk("install 后（version 已递增）用新版本保存 → 200 并生成新草稿", code == 200 and (rep.get("draft") or {}).get("exists") is True, (code, rep.get("draftVersion")))
        st2._draft_reset_loaded()
        di2 = st2.draft_info()
        chk("冷加载新草稿 → orphan=True、count=1", di2.get("orphan") is True and di2.get("count") == 1, di2)
        code, rep = _draft(h2, "discard")
        chk("/api/draft discard → ok、discarded=1、文件删除、exists=False",
            code == 200 and rep.get("ok") is True and rep.get("discarded") == 1 and not (tmp / "current.json").is_file() and st2.draft_info().get("exists") is False,
            (code, rep.get("ok"), rep.get("discarded"), st2.draft_info()))

        print("\n[F] 前端/六语静态：/api/save 带 baseVersion、/api/draft 恢复条、i18n 11143–11154")
        js = (PROGRAM_DIR / "web/js/legacy/03-app-main.js").read_text(encoding="utf-8")
        chk("前端：/api/save 自动带 baseVersion；onSaveDraftResponse/syncDraftFromStatus/draftRecoverBar 存在",
            "baseVersion=window.__draftVersion" in js and "onSaveDraftResponse(j)" in js
            and "function onSaveDraftResponse" in js and "function syncDraftFromStatus" in js
            and "draftRecoverBar" in js and "function restoreDraft" in js and "function discardDraft" in js)
        chk("前端：/api/draft restore/discard 调用与 409 draft_conflict 文案钩子",
            "post('/api/draft',{action:'restore'})" in js and "post('/api/draft',{action:'discard'})" in js
            and "draft_conflict" in js and "ui.text.11152" in js)
        k_ok = True
        for _lg in ("zh", "zh-TW", "en", "ja", "ru", "ko"):
            _jp = PROGRAM_DIR / ("web/i18n/%s.json" % _lg)
            _d = json.loads(_jp.read_text(encoding="utf-8"))
            _miss = [k for k in ("ui.text.%d" % n for n in range(11143, 11155)) if not str(_d.get(k) or "").strip()]
            _dj = (PROGRAM_DIR / ("web/i18n/data-%s.js" % _lg)).read_text(encoding="utf-8")
            if _miss or not all(("ui.text.%d" % n) in _dj for n in range(11143, 11155)):
                k_ok = False
        chk("六语 JSON + data-*.js 都含 11143–11154（12 键，非空）", k_ok)
    except Exception:
        import traceback; traceback.print_exc(); FAIL.append("exception")
    finally:
        _drafts.DRAFTS_DIR = old_dir
        _save_mod.FIELD_HISTORY_FILE = _old_hist_file
        _rt.STORE = old_rt
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n==== " + ("全部通过" if not FAIL else ("失败 %d 项: %s" % (len(FAIL), FAIL))) + " ====")
    return 0 if not FAIL else 1

if __name__ == "__main__":
    sys.exit(main())
