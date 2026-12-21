# -*- coding: utf-8 -*-
"""fix365 自测：跨国副本改动回写 Mod native。

旧 bug：_cross_flush_native() 在 Installer.run() 之后调用，而 run() 成功后 aces.edited 已被清空
→ `act not in self.aces.edited` 永远成立 → 回写 0 个 → 玩家改副本装甲/参数「没用」。

boot Store 内存验证（不写盘到容器；只临时改 Mod native 文件后还原）。用法：runtime\\python\\python.exe selftest_fix365.py
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wtlib as W
import server

FAIL = []
UID = "mod_wt_cross_nation_cn_type_58_ussr"


def chk(name, cond, detail=""):
    print(("  [OK]   " if cond else "  [FAIL] ") + name + ((" — " + str(detail)) if detail not in ("", None) else ""))
    if not cond:
        FAIL.append(name)


def main():
    root = Path(__file__).resolve().parent
    s = (root / "app/store/save.py").read_text(encoding="utf-8")
    ins = (root / "app/store/install/install.py").read_text(encoding="utf-8")
    chk("save.py 有 _cross_pending_native + W.enc 序列化",
        "def _cross_pending_native(self):" in s and "out[uid] = W.enc(t)" in s)
    chk("install.py 装机前抓 pending，再传给 _cross_flush_native",
        "_cross_pending = self._cross_pending_native()" in ins and "_cross_flush_native(_cross_pending)" in ins)
    chk("_cross_flush_native 接受 pending 且不再依赖 edited",
        "def _cross_flush_native(self, pending=None):" in s)

    st = server.Store()
    st.boot()
    if not st.ready:
        print("Store 未就绪"); return 1
    kind, rel = st.unit_rel(UID)
    chk("副本 unit_rel 可解析", bool(rel), (kind, rel))
    if not rel:
        return 1
    npath = None
    for uid2, (k2, p2) in (st._cross_mod_native_map() or {}).items():
        if uid2 == UID:
            npath = p2
    chk("找到副本 Mod native 文件", npath is not None and Path(npath).is_file(), npath)
    if npath is None:
        return 1
    orig = Path(npath).read_bytes()

    try:
        t = st.aces.load(rel)
        dmg = W.first(t, "DamageParts")
        # 找一条带 armorThickness 的装甲部件
        target = None
        for g in list(dmg.keys()):
            gv = W.first(dmg, g)
            if isinstance(gv, dict):
                for nm in list(gv.keys()):
                    pv = W.first(gv, nm)
                    if isinstance(pv, dict) and W.gv(pv, "armorThickness") is not None:
                        target = (str(g), str(nm), W.num_plain(W.gv(pv, "armorThickness")), pv)
                        break
            if target:
                break
        chk("找到带 armorThickness 的部件", target is not None, target[:3] if target else None)
        if not target:
            return 1
        gname, part, oldv, pv = target
        newv = float(oldv) + 54.0
        pv[W.Name.of("armorThickness")] = [W.Float(newv)]
        st.aces.put(rel, t)
        chk("改动已进 aces.edited", rel in st.aces.edited)

        pending = st._cross_pending_native()
        chk("装机前 pending 抓到该副本 bytes", isinstance(pending.get(UID), (bytes, bytearray)) and len(pending[UID]) > 0)
        if not pending.get(UID):
            return 1
        try:
            t2 = W.dec(bytes(pending[UID]), st.aces.arch)
            pv2 = W.first(W.first(W.first(t2, "DamageParts"), gname), part)
            chk("pending bytes 可解码，且里面是改后的装甲值",
                pv2 is not None and abs(float(W.num_plain(W.gv(pv2, "armorThickness"))) - newv) < 1e-3,
                W.num_plain(W.gv(pv2, "armorThickness")) if pv2 is not None else None)
        except Exception as e:
            chk("pending bytes 可解码，且里面是改后的装甲值", False, repr(e)[:120])

        # 模拟 Installer.run() 成功后的状态：edited 被清空
        st.aces.edited.clear()
        old = st._cross_flush_native()          # 旧口径（无 pending）→ 0，说明旧实现回写不了
        chk("edited 清空后旧口径 _cross_flush_native() 回写 0 个（复现旧 bug）", old == 0, old)
        n = st._cross_flush_native(pending)      # 新口径：用装机前抓的快照
        chk("用 pending 回写：n == 1", n == 1, n)
        after = Path(npath).read_bytes()
        chk("Mod native 文件字节变了", after != orig, (len(orig), len(after)))
        try:
            t3 = W.dec(after, st.aces.arch)
            pv3 = W.first(W.first(W.first(t3, "DamageParts"), gname), part)
            chk("回写后的 native 解码后装甲值 == 新值",
                pv3 is not None and abs(float(W.num_plain(W.gv(pv3, "armorThickness"))) - newv) < 1e-3,
                W.num_plain(W.gv(pv3, "armorThickness")) if pv3 is not None else None)
        except Exception as e:
            chk("回写后的 native 解码后装甲值 == 新值", False, repr(e)[:120])
    finally:
        Path(npath).write_bytes(orig)            # 还原测试写
        print("  (已还原 Mod native 原字节)")

    print("\n====", "全部通过" if not FAIL else ("失败 %d: %s" % (len(FAIL), FAIL)), "====")
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
