# -*- coding: utf-8 -*-
r"""游戏目录定位 —— **唯一**的事实来源（wtlib / names / grp / server / PowerShell 都从这里取）。

优先级：
  1. 环境变量 WT_GAME（若设置且有效）
  2. 工具同目录 config.json 里的 game_path
  3. 自动探测：D:\ ~ I:\ 下的 WarThunderOffline（含 1~3 层嵌套，例如
     `E:\WarThunderOffline_0.9.5\WarThunderOffline.7z\WarThunderOffline`）
  4. 都找不到 → 抛 GameNotFound（**不再 import 期 sys.exit**，由调用方/main() 统一处理）

判定“有效”的唯一标准：`<路径>/client/aces.vromfs.bin` 存在。

命令行（供启动器/其它脚本复用，不要再各写一套探测）：
    python gameloc.py --json
  → {"ok": true, "game": "F:\\WarThunderOffline", "source": "auto:E:（嵌套 2 层）"}
  → {"ok": false, "error": "..."}   （exit code 2）
"""
import os
import re
import sys
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONFIG = HERE / "config.json"
DRIVES = tuple("DEFGHI")
NEST_MAX_DEPTH = 6
NEST_NAME_HINT = re.compile(r"(warthunder|war_thunder|wop)", re.I)


class GameNotFound(RuntimeError):
    """找不到游戏目录（由 main() / 启动器统一处理，不在这里 sys.exit）。"""


def _valid(p):
    try:
        return (Path(p) / "client" / "aces.vromfs.bin").is_file()
    except Exception:
        return False


def _read_config():
    """读 config.json，返回 dict；文件不存在/坏 JSON 时尽量容错。

    手工编辑时最常见的错误是路径写成单反斜杠（Windows 习惯），这会让 JSON
    解析失败，所以这里兜底用正则把 game_path 抠出来。
    """
    if not CONFIG.is_file():
        return {}
    try:
        return json.loads(CONFIG.read_text(encoding="utf-8-sig")) or {}
    except Exception:
        try:
            txt = CONFIG.read_text(encoding="utf-8", errors="replace")
        except Exception:
            return {}
        m = re.search(r'["\']?game_path["\']?\s*:\s*["\'](.+?)["\']', txt)
        if m:
            return {"game_path": m.group(1)}
        return {}


def _nested_candidates(root, max_depth=NEST_MAX_DEPTH):
    """在 root 下找名字像游戏目录的文件夹（限深，避免全盘遍历）。"""
    if not root.is_dir():
        return
    try:
        entries = [d for d in root.iterdir() if d.is_dir()]
    except Exception:
        return
    # 顶层目录全部入队（不按名字过滤），只在下钻时按名字过滤——
    # 玩家可能把游戏塞进任意目录名（如 F:\warrr\WarThunderOffline_0.9.5\...），
    # 顶层过滤会漏掉；_valid() 只是文件存在性检查，全量入队开销可接受。
    stack = [(d, 1) for d in entries]
    seen = set()
    while stack:
        d, depth = stack.pop()
        if str(d) in seen:
            continue
        seen.add(str(d))
        if _valid(d):
            yield d, depth
        if depth >= max_depth:
            continue
        try:
            for sub in d.iterdir():
                if sub.is_dir() and NEST_NAME_HINT.search(sub.name):
                    stack.append((sub, depth + 1))
        except Exception:
            continue


def probe_game():
    """唯一探测实现。返回 (Path|None, source:str, notes:[str])；不打印、不退出。”"""
    notes = []

    # 1. 环境变量
    env = os.environ.get("WT_GAME")
    if env:
        p = Path(env)
        if _valid(p):
            return p, "env:WT_GAME", notes
        notes.append("环境变量 WT_GAME=%r 无效（缺少 client\\aces.vromfs.bin），已忽略。" % env)

    # 2. config.json
    cfg = _read_config()
    gp = cfg.get("game_path") if isinstance(cfg, dict) else None
    if gp:
        p = Path(gp)
        if _valid(p):
            return p, "config:game_path", notes
        notes.append("config.json 里的 game_path=%r 无效，继续自动探测…" % gp)

    # 3a. 常见盘符的固定目录
    for drive in DRIVES:
        p = Path("%s:\\WarThunderOffline" % drive)
        if _valid(p):
            return p, "auto:%s:\\WarThunderOffline" % drive, notes

    # 3b. 嵌套目录（0.9.5 解压后常见多层）
    for drive in DRIVES:
        root = Path("%s:\\" % drive)
        if not root.is_dir():
            continue
        for cand, depth in _nested_candidates(root):
            return cand, "auto:%s:（嵌套 %d 层）" % (drive, depth), notes

    return None, "", notes


def _not_found_message():
    return ("找不到战争雷霆离线版（WarThunderOffline）的游戏目录。\n"
            "请在工具同目录的 config.json 里填 game_path，例如：\n"
            '  {"game_path": "F:\\\\WarThunderOffline"}\n'
            "或者设置环境变量 WT_GAME 指向游戏目录，然后重新启动。")


# 兼容旧接口
def valid(p):
    """判断目录是否有效（存在 client/aces.vromfs.bin）。"""
    return _valid(p) if p is not None else False


def read_config():
    """读取 config.json 的完整 dict（供设置页显示当前配置）。"""
    return _read_config()


def set_game(game_path):
    """把用户输入的游戏目录写入 config.json（验证通过才写）。
    返回 (ok, message)。注意：GAME 在进程启动时解析，改 config.json 后需重启服务生效。"""
    gp = str(game_path or "").strip().strip('"')
    if not gp:
        return False, "路径为空"
    p = Path(gp)
    if not _valid(p):
        return False, f"无效目录：{p}\\client\\aces.vromfs.bin 不存在"
    cfg = _read_config() or {}
    cfg["game_path"] = str(p)
    try:
        CONFIG.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception as e:
        return False, f"写入 config.json 失败：{e}"
    return True, str(p)


def main(argv=None):
    """CLI：给启动器/其它脚本用。找到→打印 JSON 并 exit 0；找不到→打印 JSON 并 exit 2。"""
    import argparse
    ap = argparse.ArgumentParser(description="定位 WarThunderOffline 游戏目录（输出 JSON）")
    ap.add_argument("--json", action="store_true", help="输出 JSON（启动器解析用）")
    args = ap.parse_args(argv)
    game, source, notes = probe_game()
    if game is None:
        out = {"ok": False, "error": _not_found_message(), "notes": notes}
        print(json.dumps(out, ensure_ascii=False))
        return 2
    out = {"ok": True, "game": str(game), "source": source,
           "notes": notes,
           "python": str(game / "runtime" / "python" / "python.exe")}
    if args.json:
        print(json.dumps(out, ensure_ascii=False))
    else:
        print("游戏目录：%s（来源：%s）" % (game, source))
        for n in notes:
            print("  注：", n)
    return 0


_PROBE = probe_game()
if __name__ == "__main__":
    sys.exit(main())
else:
    if _PROBE[0] is None:
        raise GameNotFound(_not_found_message())
    GAME = _PROBE[0]
    GAME_SOURCE = _PROBE[1]

__all__ = ["GAME", "GAME_SOURCE", "CONFIG", "HERE", "GameNotFound",
           "probe_game", "valid", "read_config", "set_game", "main"]
