# -*- coding: utf-8 -*-
"""游戏目录定位 —— 单一事实来源，wtlib / names / grp / server 都从这里取 GAME。

优先级（与 README 一致）：
  1. 环境变量 WT_GAME（若设置且有效）
  2. 本工具同目录 config.json 里的 game_path
  3. 自动探测 D:\\ E:\\ F:\\ 下的 WarThunderOffline\\client\\aces.vromfs.bin
  4. 都找不到 → 打印中文提示并退出

判定“有效”的唯一标准：`<路径>/client/aces.vromfs.bin` 存在。
"""
import os
import re
import sys
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONFIG = HERE / "config.json"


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
        txt = CONFIG.read_text(encoding="utf-8", errors="replace")
        m = re.search(r'["\']?game_path["\']?\s*:\s*["\'](.+?)["\']', txt)
        if m:
            return {"game_path": m.group(1)}
        return {}


def _resolve_game():
    # 1. 环境变量
    env = os.environ.get("WT_GAME")
    if env:
        p = Path(env)
        if _valid(p):
            return p
        print(f"[WTModTool] 环境变量 WT_GAME={env!r} 无效（缺少 client\\aces.vromfs.bin），已忽略。")

    # 2. config.json（与工具同目录）
    cfg = _read_config()
    gp = cfg.get("game_path") if cfg else None
    if gp:
        p = Path(gp)
        if _valid(p):
            return p
        print(f"[WTModTool] config.json 里的 game_path={gp!r} 无效，继续自动探测…")

    # 3. 自动探测常见盘符
    for drive in ("D", "E", "F"):
        p = Path(f"{drive}:\\WarThunderOffline")
        if _valid(p):
            print(f"[WTModTool] 自动探测到游戏目录：{p}")
            return p

    # 4. 找不到
    print("=" * 62)
    print("找不到战争雷霆离线版（WarThunderOffline）的游戏目录。")
    print("请在工具同目录的 config.json 里填 game_path，例如：")
    print('  {"game_path": "F:\\\\WarThunderOffline"}')
    print("或者设置环境变量 WT_GAME 指向游戏目录，然后重新启动。")
    print("=" * 62)
    sys.exit(1)


GAME = _resolve_game()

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

__all__ = ["GAME", "CONFIG", "HERE", "valid", "read_config", "set_game"]
