# -*- coding: utf-8 -*-
"""app/core/cache.py —— 缓存 / 指纹（cache 目录、_cache_*、_archive_fp、代码指纹）。

由 tools 从 app/core.py 机械拆分（R3a），函数体逐字符未改；
不要手改本文件的 import 关系（见 app/core/__init__.py 的 re-export 顺序）。
"""
import sys, os, re, json, time, threading, traceback, subprocess, gzip, shutil, hashlib, copy, struct, math
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, unquote, parse_qs
from pathlib import Path
from .paths import (PROGRAM_DIR, TOOL_DIR, W, note)

_IMG_CACHE = None


CACHE_DIR = TOOL_DIR / "cache"        # 只读产物缓存（.gitignore 已忽略）


CACHE_VER = 5                          # 改了任一视图的构建逻辑就 +1（强制全量重建一次；5 = fix295 弹药条目加 guidanceDomain/guidanceLegacy）


MEMBER_VER = 1                         # 单个炮文件解析结果（按成员内容 sha1 存）的格式版本


ITEM_VER = 2                           # 弹药目录「单个弹药条目」增量缓存（路径+内容 sha1）的格式版本（2 = fix295 加 guidanceDomain/guidanceLegacy）


_SERVER_SIG = None


def _stat_sig(path):
    """文件指纹 "mtime_ns:size"（读不到给 "-"）。"""
    try:
        st = Path(path).stat()
        return "%d:%d" % (st.st_mtime_ns, st.st_size)
    except Exception:
        return "-"


def _server_code_sig():
    """server.py + wtlib.py 内容哈希（只算一次）。分类逻辑在 wtlib（weapon_category /
    rack_purpose 等），构建逻辑在 server.py —— 两个文件任一变了，只读视图缓存都要失效。"""
    global _SERVER_SIG
    if _SERVER_SIG is None:
        try:
            h = hashlib.sha1()
            h.update((PROGRAM_DIR / "server.py").read_bytes())
            wl = PROGRAM_DIR / "wtlib.py"
            if wl.is_file():
                h.update(wl.read_bytes())
            _SERVER_SIG = h.hexdigest()[:16]
        except Exception:
            _SERVER_SIG = "-"
    return _SERVER_SIG


def _archive_fp(extra=None):
    """只读视图缓存的指纹：归档一变（装机/回滚/游戏更新）就自动失配并重建。"""
    fp = {
        "v": CACHE_VER,
        "aces": _stat_sig(W.ACES),
        "char": _stat_sig(W.CHAR),
        "lang": _stat_sig(W.LANG),
        "catalog": _stat_sig(W.GAME / "data/unit-catalog.json"),
        "code": _server_code_sig(),
    }
    if extra:
        fp.update(extra)
    return fp


def _archive_readable(path=None):
    """归档文件现在能不能被「新进程」读（游戏运行时会独占 → PermissionError）。

    只读 1 个字节就关，绝不留句柄。用来决定「并行/子进程解析」还需不需要尝试：
    子进程必须自己 open() 归档，被游戏锁住时它们必然全部失败（曾经因此把
    /api/ammo-library 打成 500，见 _server_errors.log）。
    """
    try:
        with open(path or W.ACES, "rb") as f:
            f.read(1)
        return True
    except Exception:
        return False


def _cache_load_any(name):
    """读 cache/<name>.json 的 data，**忽略指纹**（降级时拿上一次成功的结果救急用）。

    依次尝试：
      1. `cache/<name>.json`      —— 最近一次成功落盘的结果（可能指纹已过期）；
      2. `cache/<name>.prev.json` —— 装机/回滚时 `_cache_drop()` 保留的上一份。
    这样「装机把缓存删掉」不再等于「没有旧数据可用」。
    """
    for fn in (name + ".json", name + ".prev.json"):
        p = CACHE_DIR / fn
        if not p.is_file():
            continue
        try:
            blob = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(blob, dict) and blob.get("data") is not None:
                return blob.get("data")
        except Exception:
            pass
    return None


def _is_edited(pkg, rel):
    """这个归档成员在内存里被改过（还没装盘）？改过的不能用归档字节算指纹。"""
    try:
        act = pkg.resolve(rel)
        return bool((act is not None and act in pkg.edited) or (rel in pkg.edited))
    except Exception:
        return False


def _cache_drop(*names):
    """删掉指定缓存文件（内存里改了数据、归档还没变时用：逼下一次重新构建）。

    删之前先复制一份 `<name>.prev.json`：装机后第一次打开界面时，
    `_cache_load_any()` 还能拿它先顶上（stale-while-revalidate），玩家不用干等重建。
    """
    for n in names:
        try:
            src = CACHE_DIR / (n + ".json")
            if src.is_file():
                try:
                    shutil.copyfile(src, CACHE_DIR / (n + ".prev.json"))
                except Exception:
                    pass
            src.unlink()
        except Exception:
            pass


def _variants_sig(variants):
    """内存里的子弹药变体关系 → 短哈希（变体变了，弹药目录缓存必须失效）。"""
    try:
        parts = []
        for k in sorted(variants or {}):
            parts.append(str(k) + "=" + ",".join(sorted(str(x) for x in variants[k])))
        return hashlib.sha1("\n".join(parts).encode("utf-8")).hexdigest()[:16]
    except Exception:
        return "-"


def _cache_load(name, fp):
    """命中返回 data，否则 None。只读 cache/ 下的 json，不碰游戏目录。"""
    p = CACHE_DIR / (name + ".json")
    if not p.is_file():
        return None
    try:
        blob = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(blob, dict) and blob.get("fp") == fp:
            return blob.get("data")
    except Exception:
        pass
    return None


def _cache_save(name, fp, data):
    """原子写（先写 .tmp 再 os.replace），写失败只记日志、绝不影响功能。"""
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        p = CACHE_DIR / (name + ".json")
        tmp = CACHE_DIR / (name + ".json.tmp")
        tmp.write_text(json.dumps({"fp": fp, "data": data}, ensure_ascii=False),
                       encoding="utf-8")
        os.replace(tmp, p)
        return True
    except Exception as e:
        note("缓存写入失败（不影响使用）：%s：%r" % (name, e))
        return False
