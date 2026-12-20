# -*- coding: utf-8 -*-
"""fix343 自测：5.3.6 跨工具 .wttool.lock + 5.3.5 磁盘空间预检（临时目录 + 静态接线）.

不写 F:、不启 HTTP、无 GUI。用法：runtime\\python\\python.exe selftest_fix343.py
"""
import os
import sys
import json
import time
import tempfile
import shutil
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wtlib as W

FAIL = []


def chk(name, cond, detail=""):
    print(("  [OK]   " if cond else "  [FAIL] ") + name + ((" — " + str(detail)) if detail not in ("", None) else ""))
    if not cond:
        FAIL.append(name)


def main():
    root = Path(__file__).resolve().parent
    old_game = W.GAME
    tmp = Path(tempfile.mkdtemp(prefix="fix343_lock_"))
    try:
        W.GAME = tmp
        # 1) 空 → 无锁
        st = W.tool_lock_status()
        chk("空状态 held=False", st.get("held") is False and st.get("own") is False, st)
        # 2) acquire → 写文件，own
        info = W.acquire_tool_lock("WTModTool", "selftest")
        p = W.tool_lock_path()
        chk("acquire 写 .wttool.lock", p.is_file() and info.get("pid") == os.getpid(), str(p))
        st = W.tool_lock_status()
        chk("status held/own", st.get("held") and st.get("own") and not st.get("stale"), st)
        d = json.loads(p.read_text(encoding="utf-8"))
        chk("lock 含 pid/tool/purpose",
            d.get("pid") == os.getpid() and d.get("tool") == "WTModTool" and d.get("purpose") == "selftest", d)
        # 3) 自己重复 acquire → 放行并刷新 purpose
        info2 = W.acquire_tool_lock("WTModTool", "selftest2")
        chk("重复 acquire 放行 + purpose 刷新",
            info2.get("purpose") == "selftest2" and info2.get("pid") == os.getpid(), info2)
        # 4) release → 删
        chk("release 返回 True", W.release_tool_lock() is True)
        chk("release 后无锁", not p.exists() and W.tool_lock_status().get("held") is False)
        chk("再 release 返回 False", W.release_tool_lock() is False)
        # 5) stale（pid 已死）→ 接管
        p.write_text(json.dumps({"pid": 99999999, "tool": "OtherTool", "time": "x",
                                 "tsMs": int(time.time() * 1000), "purpose": "old"}), encoding="utf-8")
        chk("stale 识别", W.tool_lock_status().get("stale") is True)
        info3 = W.acquire_tool_lock("WTModTool", "takeover")
        chk("stale 接管成功", info3.get("pid") == os.getpid(), info3)
        # 6) 别的活进程持锁 → 拒绝
        W.release_tool_lock()
        other = {"pid": os.getppid(), "tool": "OtherTool", "time": "now",
                 "tsMs": int(time.time() * 1000), "purpose": "busy"}
        p.write_text(json.dumps(other), encoding="utf-8")
        chk("他进程活锁被识别 held/非own", W.tool_lock_status().get("held") is True and W.tool_lock_status().get("own") is False)
        try:
            W.acquire_tool_lock("WTModTool", "should-fail")
            chk("活锁 → RuntimeError", False, "no raise")
        except RuntimeError as e:
            chk("活锁 → RuntimeError", "占用" in str(e), str(e)[:90])
        chk("不删别人 lock", W.release_tool_lock() is False and p.exists())
        p.unlink()
        # 7) ensure_tool_lock / tool_lock_status 可调用
        W.ensure_tool_lock("install")
        chk("ensure_tool_lock 可用", W.tool_lock_status().get("own") is True)
        W.release_tool_lock()
        # 8) 磁盘预检
        chk("disk_free_bytes 返回 int", isinstance(W.disk_free_bytes(), int) and W.disk_free_bytes() > 0)
        chk("ensure_disk_space(1024) ok", W.ensure_disk_space(1024, "t").get("ok") is True)
        try:
            W.ensure_disk_space(10 ** 18, "太大")
            chk("磁盘不足 → RuntimeError", False)
        except RuntimeError as e:
            chk("磁盘不足 → RuntimeError", "磁盘空间不足" in str(e), str(e)[:90])
    finally:
        try:
            if W.tool_lock_path().exists() and W.tool_lock_status().get("own"):
                W.release_tool_lock()
        except Exception:
            pass
        W.GAME = old_game
        shutil.rmtree(tmp, ignore_errors=True)

    # 9) 静态接线
    w = (root / "wtlib.py").read_text(encoding="utf-8")
    ip = (root / "app/store/install/install.py").read_text(encoding="utf-8")
    sp = (root / "server.py").read_text(encoding="utf-8")
    hp = (root / "app/webapi/handlers_post.py").read_text(encoding="utf-8")
    chk("wtlib: restore 调 ensure_tool_lock + 磁盘预检",
        'ensure_tool_lock("restore")' in w and 'ensure_disk_space(_need_r, "回滚")' in w)
    chk("wtlib: factory_reset 调 ensure_tool_lock + 磁盘预检",
        'ensure_tool_lock("factory-reset")' in w and 'ensure_disk_space(_need_f, "一键回原厂")' in w)
    chk("install.py: 安装入口 lock + 磁盘预检",
        'W.ensure_tool_lock("install")' in ip and 'W.ensure_disk_space(_need, "安装")' in ip)
    chk("server.py: 启动 acquire / 退出 release",
        'acquire_tool_lock("WTModTool"' in sp and 'release_tool_lock()' in sp)
    chk("handlers_post: shutdown 释放 lock", 'release_tool_lock()' in hp)
    chk("status 含 lock 字段", '"lock": self._safe(W.tool_lock_status' in ip)

    print("\n====", "全部通过" if not FAIL else ("失败 %d: %s" % (len(FAIL), FAIL)), "====")
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
