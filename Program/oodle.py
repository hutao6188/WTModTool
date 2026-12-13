# -*- coding: utf-8 -*-
"""Oodle 解压 —— 只用于按需解码载具模型（dynModel 顶点块的内部压缩层）。

为什么需要它
------------
WT 的 dynModel 资源头里的顶点块（第 5 个 u32 带 0xC0000000 标记的那种）不是 zstd，
而是 **RAD Oodle** 流。本仓库实测老虎 H 的 `_dmg` 块头是 `A3 35 29 00 | 8C 0C 01 60 ...`：

    8C -> Oodle 块头字节 0（低 4 位必须是 0xC，bit6=存储未压, bit7=重启解码器）
    0C -> 解码器类型 = 12 = **Leviathan**（bit7 = 校验和标志 = 0）

Oodle 是商业闭源编解码器，Python 没有可用实现。这里调用 Dagor 官方的
`daKernel-dev.dll`（导出的 `oodle_decompress`，序号 574），来自社区工具
Dagor-Asset-Explorer 的 `lib/` 目录，函数原型：

    size_t oodle_decompress(void *dst, unsigned __int64 maxOriginalSize,
                            const void *src, unsigned __int64 compressedSize);

DLL 是**可选**依赖：找不到就抛 OodleError，调用方（server 的 /api/mesh）会退化成
"只有结构、没有顶点"的结果并在界面上说明原因，不会崩。

放置位置（按顺序查找）：
  1. 环境变量 `WT_DAKERNEL` 指向的 dll 路径
  2. 本工具目录（放 WTModTool/daKernel-dev.dll）
  3. 游戏目录下的 daKernel-dev.dll / oo2core*.dll（如果哪天随客户端发布）
"""
import os
import sys
import ctypes
import struct
import threading
from ctypes import c_void_p, c_int64, c_size_t, create_string_buffer
from pathlib import Path

HERE = Path(__file__).resolve().parent
DLL_NAMES = ("daKernel-dev.dll", "daKernel.dll", "oo2core_9_win64.dll", "oo2core_8_win64.dll")
ORDINAL_DECOMPRESS = 574          # daKernel-dev.dll: __int64 oodle_decompress(...)
ORDINAL_COMPRESS = 572            # 备用：oodle_compress，本工具不用

_lock = threading.Lock()
_state = {"tried": False, "lib": None, "path": None, "err": None}


class OodleError(RuntimeError):
    pass


def _candidate_paths():
    env = os.environ.get("WT_DAKERNEL")
    if env:
        yield Path(env)
    try:
        import wtlib
        game = Path(wtlib.GAME)
    except Exception:
        game = None
    for name in DLL_NAMES:
        yield HERE / name
    if game is not None:
        for name in DLL_NAMES:
            yield game / name
            yield game / "client" / name
            yield game / "client" / "win64" / name


def _load():
    """返回 (lib, path)；失败时把原因写进 _state['err']。"""
    if _state["tried"]:
        return _state["lib"], _state["path"]
    with _lock:
        if _state["tried"]:
            return _state["lib"], _state["path"]
        _state["tried"] = True
        seen = []
        for p in _candidate_paths():
            if not p or str(p) in seen:
                continue
            seen.append(str(p))
            if not p.is_file():
                continue
            try:
                lib = ctypes.WinDLL(str(p))
                fn = lib[ORDINAL_DECOMPRESS]
                fn.argtypes = (c_void_p, c_int64, c_void_p, c_int64)
                fn.restype = c_int64
                _state["lib"] = fn
                _state["path"] = p
                _state["err"] = None
                return fn, p
            except Exception as e:                        # 序不对/DLL 依赖缺失都到这里
                _state["err"] = f"{p.name}: {type(e).__name__}: {e}"
                continue
        if _state["err"] is None:
            _state["err"] = ("没找到 daKernel-dev.dll（可用环境变量 WT_DAKERNEL 指定路径；"
                             "已尝试 " + ", ".join(seen) + "）")
        return None, None


def available():
    lib, _ = _load()
    return lib is not None


def status():
    """给 /api/status 用的自述信息。"""
    lib, path = _load()
    return {"ok": lib is not None,
            "dll": str(path) if path else None,
            "reason": None if lib is not None else _state["err"]}


def _call(fn, data, expected):
    out = create_string_buffer(expected)
    return fn(out, c_int64(expected), data, c_int64(len(data))), out


def _stored(expected, data, off):
    if off + expected <= len(data):
        return data[off:off + expected]
    return None


def decompress(buf, expected=None):
    """解一个 Oodle 块。

    兼容 Dagor 的 `[u32 原始长度][Oodle 流]`，以及 MOD grp 里多一层
    （`[u32 原始长度][u32 块计数/标志][Oodle 流]`）的布局：
    逐个候选偏移尝试，块头 0x40 位=存原文则直接切字节；都失败时给出明确错误。
    """
    fn, _ = _load()
    if fn is None:
        raise OodleError(_state["err"] or "Oodle 不可用")
    data = bytes(buf)
    if expected is None:
        if len(data) < 5:
            raise OodleError("块太短，读不出原始长度")
        expected = struct.unpack_from("<I", data, 0)[0]
        data = data[4:]
        if not (0 < expected <= 512 * 1024 * 1024):
            raise OodleError(f"原始长度不合理：{expected}")
    last = None
    for off in (0, 4, 8, 12, 16):
        cand = data[off:]
        if len(cand) < 2:
            continue
        b0 = cand[0]
        if b0 & 0x40:                       # stored/未压缩
            got = _stored(expected, data, off)
            if got is not None:
                return got
        try:
            res, out = _call(fn, cand, expected)
        except Exception as exc:
            last = exc
            continue
        if res == expected:
            return out.raw
        last = "返回 %s" % res
    raise OodleError("Oodle 解压失败（%s；已尝试偏移 0/4/8/12/16）：%r"
                     % (describe_block(data), last))


def describe_block(buf):
    """读 Oodle 流头，返回人话描述（解码失败时打日志用）。"""
    d = bytes(buf)
    if len(d) < 2:
        return "太短"
    b0, b1 = d[0], d[1]
    kinds = {5: "LZNA", 6: "Kraken", 10: "Mermaid/Selkie", 11: "BitKnit", 12: "Leviathan"}
    ok_hdr = (b1 & 0x7F) != 0   # 类型字段为 0 才视为不合规（MOD grp 的类型 7 是合法压缩器）
    return ("Oodle 块头 %02X %02X -> 类型=%s 校验和=%s 重启=%s 存原文=%s%s"
            % (b0, b1, kinds.get(b1 & 0x7F, "未知(%d)" % (b1 & 0x7F)),
               "有" if b1 & 0x80 else "无", "是" if b0 & 0x80 else "否",
               "是" if b0 & 0x40 else "否", "" if ok_hdr else "（块头不合规）"))
