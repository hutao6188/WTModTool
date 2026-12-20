# -*- coding: utf-8 -*-
"""app/core/paths.py —— 路径 / 常量 / 启动兜底 / 系统补丁（ROOT、TOOL_DIR、PORT、FIELD_* 文档、ACL 补丁、游戏进程探针）。

由 tools 从 app/core.py 机械拆分（R3a），函数体逐字符未改；
不要手改本文件的 import 关系（见 app/core/__init__.py 的 re-export 顺序）。
"""
import sys, os, re, json, time, threading, traceback, subprocess, gzip, shutil, hashlib, copy, struct, math
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, unquote, parse_qs
from pathlib import Path


"""阶段 A：从 server.py 抽出的模块级内容（导入块 / 常量 / helper 函数 / 单例）。

由 tools/split_backend.py 生成，勿手改。重新生成：
    python tools/split_backend.py --phase A
"""


# ---------------------------------------------------------------- 路径与日志编码兜底
# **重要**：被搬进 app/** 的代码里，原 server.py 的 `__file__` 派生量全部改写成 PROGRAM_DIR
# （抽取工具自动改写，见 ARCH-CONTRACT §4.0）。因为一旦搬进 app/，`__file__` 就变成
# app/core.py 或 app/kinds/xxx.py，"工具根目录" 会算错一整层（曾导致 /i18n、/vendor 404、
# 首页 500、integrity 读不到页面）。
PROGRAM_DIR = Path(__file__).resolve().parents[2]  # app/core/paths.py → Program 根     # = 仓库 Program 目录


_APP_DIR = str(Path(PROGRAM_DIR) / "app")        # = Program/app


if str(PROGRAM_DIR) not in sys.path:
    sys.path.insert(0, str(PROGRAM_DIR))


# core 也可能被单独 import（selftest / 工具脚本），所以它自己保证标准流是 UTF-8
#（与 server.py 顶部同逻辑；重复 reconfigure 无副作用）。
for _stream_name in ("stdout", "stderr"):
    _stream = getattr(sys, _stream_name, None)
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


# 全部 .grp 头部名字表缓存（武器链校验用：mesh 弹体模型是否真实存在）
_GRP_NAMES_CACHE = None


# 依赖模块在 import 期就要解析游戏目录（gameloc.GAME）。找不到时 gameloc 抛
# GameNotFound（**不再 import 期 sys.exit**）——这里统一接住、打中文提示、退出码 2。
try:
    import gameloc
    import wtlib as W
    import names as N
    import meshsrv as MESH
    import bulletclass as BC
    import devices as DEV
    import avionics as AV
    import integrity as INTEG
    from blk.types import Name, Float, Int, Str, Bool
except Exception as _import_err:                      # 典型：找不到游戏目录
    _msg = str(_import_err) or repr(_import_err)
    _is_gamenotfound = False
    try:
        _gl = sys.modules.get("gameloc")
        _is_gamenotfound = bool(_gl is not None and isinstance(_import_err, _gl.GameNotFound))
    except Exception:
        pass
    if not _is_gamenotfound:                          # 其它 import 错误：保留前 3 行栈便于排障
        import traceback as _tb
        _msg = _msg + "\n" + _tb.format_exc(limit=3)
    try:
        print("=" * 62)
        print(_msg)
        print("=" * 62)
    except Exception:
        pass
    try:
        sys.stderr.write(_msg + "\n")
    except Exception:
        pass
    sys.exit(2)


# ---------------------------------------------------------------- 便捷更新（自更新）
# updater.py 只依赖标准库 + integrity.py，缺失/损坏也不影响工具启动（更新按钮会提示不可用）。
_UPDATER_IMPORT_ERR = None


try:
    import updater as UP
except Exception as _up_err:
    UP = None
    _UPDATER_IMPORT_ERR = str(_up_err)


# ---------------------------------------------------------------- 3D 预览缓存上限
# 用户要求：「3D 就存 5 个（这玩意应该挺占存储的）」。
# 说明（实测）：3D 产物**不落盘**，全在 meshsrv 的内存 OrderedDict 里（几何 + 响应字节），
# 所以它不占硬盘、也不存在「越攒越多」；这里限制的是内存里同时留几台车的网格。
# 几何缓存与响应字节缓存都用同一条上限，LRU 淘汰（访问到的移到队首，超了丢最久没用的）。
MESH_CACHE_LIMIT = 5


try:
    MESH.CACHE_MAX = MESH_CACHE_LIMIT        # 几何（顶点/三角面）缓存份数
    MESH.RESP_CACHE_MAX = MESH_CACHE_LIMIT   # 已 gzip 的响应字节缓存份数
except Exception:
    pass


UNIT_IMG_DIR = W.GAME / "data/shop/assets/units"


ROOT = PROGRAM_DIR / "web"


def _pick_port():
    """端口：环境变量 WT_PORT > config.json 的 port（数字=固定）> 自动找空闲端口。"""
    env = os.environ.get("WT_PORT")
    if env:
        try:
            return int(env)
        except Exception:
            pass
    cfg = gameloc.read_config() or {}
    p = cfg.get("port")
    if isinstance(p, int) and 1 <= p <= 65535:
        return p
    if isinstance(p, str) and p.strip().isdigit():
        return int(p.strip())
    # 自动：从 8850 起找第一个能绑定的端口
    import socket
    for cand in range(8850, 8900):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.bind(("127.0.0.1", cand))
            return cand
        except OSError:
            continue
    return 8850


PORT = _pick_port()


MSG = []          # 页脚滚动日志


def note(msg):
    """页脚滚动日志 + 控制台输出。

    绝不能因为日志编码问题影响业务：stdout 被重定向成 GBK 管道/文件时，
    `▀` 之类的字符会让 print 抛 UnicodeEncodeError；这里兜底吞掉，只放弃这一行日志。
    """
    line = f"{time.strftime('%H:%M:%S')} {msg}"
    try:
        MSG.append(line)
        del MSG[:-200]
    except Exception:
        pass
    try:
        print(line, flush=True)
    except Exception:
        try:
            sys.stderr.write(line + "\n")
        except Exception:
            pass
    # 双写滚动文件日志（P1-6）：控制台编码/重定向出问题时，磁盘上仍有完整记录
    try:
        if LOGGER is not None:
            LOGGER.info(line)
    except Exception:
        pass


# 为什么要有这一层（2026-12-05 实测，见 _perf_probe_ammolib.py）：
#   * /api/ammo-library 冷启动 30.2s，拆开是：
#       - 归档成员读取（odf 解压）        0.34s
#       - **blk 解析（construct，纯 Python）29.0s**   ← 97%
#       - 弹链归类 + JSON                0.33s
#   * 解析是纯 CPU 的 Python 字节码，**线程池拿不到收益（GIL）**；实测 8 线程比单线程还慢。
#   * 所以真正的答案是「解析一次 → 落盘 → 下次直读」，只有**归档变了**才重新解析（自动，不需要
#     玩家手动清缓存）。首次/重建走进程池并行（见 _parse_guns_parallel），30s → 数秒。
#   * 指纹 = aces/char/lang 容器 (mtime_ns,size) + unit-catalog + server.py 代码内容 + 缓存版本。
#     代码或数据一变，指纹就对不上 → 自动重建并覆盖缓存。
TOOL_DIR = PROGRAM_DIR


# ---------------------------------------------------------------- 落盘日志（P1-6）
# MSG 只是内存 200 行环形缓冲：P0-3 那种「boot 线程被日志编码打死」的情况，
# 磁盘上一点证据都没有。这里再挂一个滚动文件日志：4 MB × 5 份，UTF-8 + 替换坏字符。
LOG_DIR = TOOL_DIR / "logs"


LOG_FILE = LOG_DIR / "server.log"


LOGGER = None


try:
    import logging
    from logging.handlers import RotatingFileHandler
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    LOGGER = logging.getLogger("wtmodtool")
    LOGGER.setLevel(logging.INFO)
    LOGGER.propagate = False
    if not LOGGER.handlers:
        try:
            _lh = RotatingFileHandler(str(LOG_FILE), maxBytes=4 * 1024 * 1024,
                                      backupCount=5, encoding="utf-8", errors="replace",
                                      delay=True)
        except TypeError:      # 老 Python 的 FileHandler 不认 errors=
            _lh = RotatingFileHandler(str(LOG_FILE), maxBytes=4 * 1024 * 1024,
                                      backupCount=5, encoding="utf-8", delay=True)
        _lh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        LOGGER.addHandler(_lh)
except Exception:
    LOGGER = None


class _SyncState:
    """「正在同步数据中… N%」的数据源（GET /api/sync 供前端轮询）。

    * 只有真要重建缓存时才 running=True、才亮进度条；命中缓存秒开时不显示任何提示。
    * pct<0 表示进度未知（前端显示「正在同步数据中…」不带百分比）。
    """

    def __init__(self):
        self._lk = threading.RLock()
        self.key = ""
        self.label = ""
        self.done = 0
        self.total = 0
        self.running = False
        self.started = 0.0
        self.last = ""

    def begin(self, key, label, total=0):
        if _in_bg_sync():
            return                      # 后台重建不弹「正在同步」模态（不打扰玩家操作）
        with self._lk:
            self.key, self.label = key, label
            self.done, self.total = 0, int(total or 0)
            self.running = True
            self.started = time.time()

    def step(self, n=1):
        if _in_bg_sync():
            return
        with self._lk:
            self.done += n

    def set(self, done=None, total=None):
        if _in_bg_sync():
            return
        with self._lk:
            if done is not None:
                self.done = done
            if total is not None:
                self.total = total

    def finish(self, label=""):
        if _in_bg_sync():
            return
        with self._lk:
            if label:
                self.last = label
            self.running = False
            self.done = self.total

    def snapshot(self):
        with self._lk:
            pct = -1
            if self.total > 0:
                pct = max(0, min(100, int(self.done * 100 / self.total)))
            return {
                "running": self.running,
                "key": self.key,
                "label": self.label,
                "done": self.done,
                "total": self.total,
                "pct": pct,
                "elapsed": (round(time.time() - self.started, 1)
                            if self.started else 0),
                "last": self.last,
            }


# 线程级「我是后台重建线程」标记：后台线程里 SYNC 的 begin/set/finish 一律不生效，
# 免得后台重建把前端的「正在同步数据中」模态弹出来（玩家在装机后打开界面那一刻正是这样被挡住的）。
_SYNC_BG = threading.local()


def _in_bg_sync():
    return bool(getattr(_SYNC_BG, "on", False))


SYNC = _SyncState()


def _read_members(fn_raw, rels):
    """串行读归档成员原始字节。

    **实测：这里用线程池是负优化**（1730 份炮 blk，总计 2.4MB）：
      串行 0.23s / 2 线程 0.72s / 4 线程 3.55s / 8 线程 5.31s。
    原因：单个成员解压只要 ~0.13ms，线程间抢 Package 的 RLock + GIL 切换代价远大于收益。
    所以成员读取保持串行；真正值得并行的是后面的 blk 解析 —— 那是纯 CPU，必须用**进程池**
    （见 _parse_guns_parallel），线程池对它同样无效。
    """
    out = {}
    for r in rels:
        try:
            out[r] = fn_raw(r)
        except Exception:
            pass
    return out


def _collect_field_options(t, bt, et):
    """从一个武器 blk 树里收集弹种 / 装药取值（纯函数，子进程与主进程共用）。"""
    for k in t.keys():
        node = W.first(t, k)
        if not isinstance(node, dict):
            continue
        bl = node.get(W.Name.of("bullet"))
        if bl is not None:
            for bn in (list(bl) if isinstance(bl, (list, tuple)) else [bl]):
                if isinstance(bn, dict):
                    v = W.gvt(bn, "bulletType")
                    if v:
                        bt.add(v)
                    v = W.gvt(bn, "explosiveType")
                    if v:
                        et.add(v)
        r = W.first(node, "rocket")
        if isinstance(r, dict):
            v = W.gvt(r, "bulletType")
            if v:
                bt.add(v)
            v = W.gvt(r, "explosiveType")
            if v:
                et.add(v)
        b = W.first(node, "bomb")
        if isinstance(b, dict):
            v = W.gvt(b, "bulletType")
            if v:
                bt.add(v)
            v = W.gvt(b, "explosiveType")
            if v:
                et.add(v)
        # 顶层 rocket / bomb 块（导弹/炸弹的 rocketGun/bombGun 结构）
        if str(k).lower() in ("rocket", "bomb"):
            v = W.gvt(node, "bulletType")
            if v:
                bt.add(v)
            v = W.gvt(node, "explosiveType")
            if v:
                et.add(v)
    return bt, et


def _backup_once(path, suffix="wttool"):
    """首次打补丁前备份原文件；已有同名备份就不覆盖（保住最初那份原始版本）。"""
    path = Path(path)
    bak = path.with_name(path.name + ".bak-" + suffix)
    if not bak.exists():
        shutil.copy2(path, bak)
    return bak


def _compile_check(text, path):
    compile(text, str(path), "exec")


def _patch_mechanics_key(text, key, value_text):
    """在 `MECHANICS = {...}` 字典里插入一项（AST 定位，兼容单行/多行写法）。

    返回 (新文本, 是否真的改动)；已经存在该键则原样返回（幂等）。
    """
    if key in text:
        return text, False
    import ast
    tree = ast.parse(text)
    starts = [0]
    for line in text.splitlines(keepends=True):
        starts.append(starts[-1] + len(line))
    for node in ast.walk(tree):
        if (isinstance(node, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id == "MECHANICS" for t in node.targets)
                and isinstance(node.value, ast.Dict)):
            d = node.value
            if d.end_lineno is None:
                continue
            end_abs = starts[d.end_lineno - 1] + d.end_col_offset
            if end_abs <= 0 or text[end_abs - 1:end_abs] != "}":
                continue
            prev = text[:end_abs - 1].rstrip()[-1:]
            piece = ('"%s": %s' % (key, value_text)) if prev == "," else (', "%s": %s' % (key, value_text))
            return text[:end_abs - 1] + piece + text[end_abs - 1:], True
    raise ValueError("找不到 MECHANICS = {...} 定义（游戏 backend 版本不同？）")


def _unpatch_mechanics_key(text, key, value_text):
    """移除本工具插入的那一项；找不到就原样返回。"""
    if key not in text:
        return text
    for piece in (', "%s": %s' % (key, value_text),
                  '"%s": %s' % (key, value_text),
                  ',"%s": %s' % (key, value_text)):
        if piece in text:
            return text.replace(piece, "", 1)
    return text


_DYN_BR_MARK = "# [WT-TOOL-NOLOADOUTBR]"


_DYN_BR_BLOCK = (
    "    # [WT-TOOL-NOLOADOUTBR] 离线 mod 机制 allowOverBattleRatingLoadout 打开时直接放行；\n"
    "    # 关掉开关后本段会被移除，原版「挂载超过动态权重」校验完全恢复。\n"
    "    _mod_rules = active.get(\"modRules\") if isinstance(active, dict) else None\n"
    "    if isinstance(_mod_rules, dict) and _mod_rules.get(\"allowOverBattleRatingLoadout\"):\n"
    "        return\n"
)


def _patch_validate_loadout(text):
    """在 dynamic_battle_ratings.validate_loadout() 开头插入机制开关放行（幂等）。"""
    if _DYN_BR_MARK in text:
        return text, False
    m = re.search(r"(?m)^def validate_loadout\([^)]*\):[^\n]*\n", text)
    if not m:
        raise ValueError("找不到 validate_loadout() 定义（游戏 backend 版本不同？）")
    return text[:m.end()] + _DYN_BR_BLOCK + text[m.end():], True


def _unpatch_validate_loadout(text):
    pattern = re.compile(
        r"(?m)^[ \t]*# \[WT-TOOL-NOLOADOUTBR\][^\n]*\n"
        r"[ \t]*# [^\n]*\n"
        r"[ \t]*_mod_rules = [^\n]*\n"
        r"[ \t]*if isinstance\(_mod_rules, dict\)[^\n]*\n"
        r"[ \t]*return\n")
    return pattern.sub("", text, count=1)


_ACES_ACL_MARK = "# [WT-TOOL-ACESACL]"


_ACES_ACL_FUNC = '''# [WT-TOOL-ACESACL] 资源包重建后把 aces 权限修回「普通用户可读」，避免工具打不开。
# 由 WT 改模工具注入：只处理 client/aces.vromfs.bin 与 data/client-base/<版本>/aces.vromfs.bin；
# 不需要本补丁时，删掉本函数与 commit() 里的调用即可（或用工具设置页「还原」）。
def _repair_aces_acl(project, target):
    import subprocess
    from pathlib import Path
    files = [Path(target)]
    try:
        files += sorted((Path(project) / 'data' / 'client-base').glob('*/aces.vromfs.bin'))
    except Exception:
        pass
    flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)

    def run(*args):
        try:
            return subprocess.run(list(args), capture_output=True, creationflags=flags)
        except Exception:
            return None

    def readable(path):
        try:
            with open(path, 'rb') as stream:
                stream.read(16)
            return True
        except OSError:
            return False

    # 当前用户 token SID（用于逐条授权；避免域/用户名解析失败）
    try:
        _w = subprocess.run(['whoami', '/user', '/fo', 'csv', '/nh'], capture_output=True,
                            creationflags=flags, timeout=10)
        _out = (_w.stdout or b'').decode('utf-8', 'replace')
        _sid = _out.split(',')[-1].strip().strip('"').strip()
        if not _sid.upper().startswith('S-1-'):
            _sid = ''
    except Exception:
        _sid = ''

    def _grants(name):
        # 逐条授权并检查退出码（一条失败不影响其它条）；不 /reset、不改继承
        gs = ['*S-1-5-32-545:(RX)', '*S-1-5-11:(M)']
        if _sid:
            gs.append('*%s:(M)' % _sid)
        ok_n = 0
        for g in gs:
            r = run('icacls', name, '/grant', g)
            if r is not None and getattr(r, 'returncode', 1) == 0:
                ok_n += 1
        return ok_n

    result = {}
    for path in files:
        name = str(path)
        try:
            if readable(path):
                result[name] = 'readable'
                continue
            # 1) 只追加授权（Users 读、Authenticated Users 改、当前用户改）
            _grants(name)
            if readable(path):
                result[name] = 'granted'
                continue
            # 2) 兜底：takeown(/a) + /reset（恢复父目录继承）+ 重授权；每步后自检
            run('takeown', '/F', name, '/A')
            run('icacls', name, '/reset')
            if not readable(path):
                _grants(name)
            result[name] = 'reset' if readable(path) else 'failed'
        except Exception as exc:
            result[name] = 'error: %s' % exc
    return result


'''


def _patch_rebuild_aces_acl(text):
    """给 tools/rebuild_mod_resources.py 注入 aces 权限自愈（幂等，特征行定位）。"""
    if _ACES_ACL_MARK in text:
        return text, False
    m = re.search(r"(?m)^def rebuild\(", text)
    if not m:
        raise ValueError("找不到 def rebuild(...)（游戏 tools 版本不同？）")
    insert_at = m.start()
    text = text[:insert_at] + _ACES_ACL_FUNC + text[insert_at:]
    anchor = "raise ValueError('Committed mod resources failed verification')"
    idx = text.find(anchor)
    if idx < 0:
        raise ValueError("找不到资源替换校验行（游戏 tools 版本不同？）")
    line_end = text.find("\n", idx) + 1
    call = ("        try:\n"
            "            _repair_aces_acl(project, target)\n"
            "        except Exception:\n"
            "            pass\n")
    return text[:line_end] + call + text[line_end:], True


def _unpatch_rebuild_aces_acl(text):
    text = re.sub(
        r"(?m)^        try:\n            _repair_aces_acl\(project, target\)\n"
        r"        except Exception:\n            pass\n", "", text, count=1)
    m = re.search(r"(?ms)^# \[WT-TOOL-ACESACL\].*?(?=^def rebuild\()", text)
    if m:
        text = text[:m.start()] + text[m.end():]
    return text


def _acl_readable(path):
    try:
        with Path(path).open("rb") as stream:
            stream.read(16)
        return True
    except OSError:
        return False


def _acl_run(*args):
    try:
        return subprocess.run(list(args), capture_output=True, text=True,
                              encoding="utf-8", errors="replace",
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception:
        return None


def repair_acl_files(files):
    """只给传入的 aces 文件补回「普通用户可读」，不碰其它文件。

    顺序：能读 → 跳过；否则先只补读权限（icacls /grant，不改所有者）；
    仍不可读才 takeown + icacls /reset + 补权限。任何失败都不抛异常。
    """
    out = {}
    for path in files:
        p = Path(path)
        name = str(p)
        if not p.is_file():
            out[name] = "missing"
            continue
        if _acl_readable(p):
            out[name] = "readable"
            continue
        _acl_run("icacls", name, "/grant", "*S-1-5-32-545:(RX)", "*S-1-5-11:(M)")
        if _acl_readable(p):
            out[name] = "granted"
            continue
        _acl_run("takeown", "/F", name, "/A")
        _acl_run("icacls", name, "/reset")
        _acl_run("icacls", name, "/grant", "*S-1-5-32-545:(RX)", "*S-1-5-11:(M)")
        out[name] = "reset" if _acl_readable(p) else "failed"
    return out


# fix336（3.6）：与 wtlib.GAME_RUNNING_IMAGES 对齐——官方 aces / 离线 WarThunderOffline / launcher
_GAME_EXE_NAMES = ("aces.exe", "aces_x64.exe", "aces64.exe", "warthunder.exe",
                   "warthunderoffline.exe", "launcher.exe")


def check_game_running():
    """游戏客户端是否在跑：官方版进程是 aces.exe，**离线版是 WarThunderOffline.exe**。
    结果：True / False / None（查询失败=未知）。"""
    # 注意：必须显式 encoding/errors —— tasklist 在中文/俄文 Windows 上输出本地代码页（GBK/CP1251），
    # 用 text=True 会按 UTF-8 解码 → subprocess 读取线程抛 UnicodeDecodeError、stderr 被丢弃。
    try:
        out = subprocess.run('tasklist /NH /FO CSV', shell=True,
                             capture_output=True, timeout=15,
                             encoding="utf-8", errors="replace").stdout or ""
        low = out.lower()
        if any(n in low for n in _GAME_EXE_NAMES):
            return True
    except Exception:
        return None
    try:   # 兜底：全量列表可能被截断，单独再查官方进程名
        out2 = subprocess.run('tasklist /FI "IMAGENAME eq aces.exe" /NH', shell=True,
                              capture_output=True, timeout=15,
                              encoding="utf-8", errors="replace").stdout
        return "aces.exe" in (out2 or "").lower()
    except Exception:
        return None


def check_other_python():
    """别的 python 进程会删共享 work 目录 → build 时 FileNotFoundError。"""
    try:
        out = subprocess.run('tasklist /FI "IMAGENAME eq python.exe" /NH', shell=True,
                             capture_output=True, timeout=15,
                             encoding="utf-8", errors="replace").stdout or ""
        n = sum(1 for ln in out.splitlines() if "python.exe" in ln.lower())
        return max(0, n - 1)          # 减去自己
    except Exception:
        return None


# ---------------------------------------------------------------- 一键启动游戏
GAME_EXE_CANDIDATES = ("WarThunderOffline.exe", "aces.exe",
                       "client/win64/aces.exe", "client/aces.exe")


GAME_PROC_NAMES = ("WarThunderOffline.exe", "aces.exe")


def _game_exe_path():
    """游戏启动器路径（找不到返回 None）。"""
    for rel in GAME_EXE_CANDIDATES:
        cand = Path(W.GAME) / rel
        if cand.is_file():
            return cand
    return None


def _proc_pid_by_name(image):
    """按镜像名找进程 pid（tasklist，参数列表调用，不用 shell）。"""
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq " + image, "/FO", "CSV", "/NH"],
                             capture_output=True, timeout=15, encoding="utf-8",
                             errors="replace",
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout or ""
    except Exception:
        return None
    for line in out.splitlines():
        low = line.lower()
        if not low.startswith('"' + image.lower() + '"'):
            continue
        parts = [p.strip('" ') for p in line.split('","')]
        for part in parts[1:]:
            if part.isdigit():
                return int(part)
    return None


def _game_running_pid():
    """游戏是否在跑：返回 (pid, image) 或 (None, None)。aces.exe / WarThunderOffline.exe 都算。"""
    for img in GAME_PROC_NAMES:
        pid = _proc_pid_by_name(img)
        if pid:
            return pid, img
    return None, None


def _bring_window_to_front(pid):
    """尽力把该进程的主窗口切到前台（失败返回 False，不影响「已在运行」的结论）。"""
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        found = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def _cb(hwnd, _lp):
            wpid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(wpid))
            if wpid.value == pid and user32.IsWindowVisible(hwnd):
                found.append(hwnd)
            return True

        user32.EnumWindows(_cb, 0)
        if not found:
            return False
        hwnd = found[0]
        user32.ShowWindow(hwnd, 9)          # SW_RESTORE
        user32.SetForegroundWindow(hwnd)
        return True
    except Exception:
        return False


def _aces_readable():
    """aces.vromfs.bin 当前用户是否可读（启动游戏前必须能读，否则游戏读不到资源）。"""
    try:
        with open(W.ACES, "rb") as f:
            f.read(16)
        return True
    except Exception:
        return False


def _try_fix_acl():
    """不可读时尝试修复：复用 fix_aces_acl.ps1（会自己请求管理员 UAC）。

    返回 {"tried": bool, "ok": bool, "detail": str}；不抛异常。
    """
    script = Path(TOOL_DIR) / "fix_aces_acl.ps1"
    if not script.is_file():
        return {"tried": False, "ok": False, "detail": "找不到 fix_aces_acl.ps1"}
    env = dict(os.environ)
    env["WT_NONINTERACTIVE"] = "1"
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
             "-File", str(script), "-NoPause"],
            capture_output=True, timeout=180, encoding="utf-8", errors="replace",
            env=env, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        _ok = proc.returncode == 0
        _read = False
        try:
            with open(W.ACES, "rb") as _f:
                _f.read(16)
            _read = True
        except Exception:
            _read = False
        _user = (os.environ.get("USERDOMAIN", "") + "\\" + os.environ.get("USERNAME", "")).strip("\\")
        return {"tried": True, "ok": bool(_ok and _read),
                "needAdmin": not bool(_ok and _read),
                "path": str(W.ACES), "user": _user or "?",
                "action": "右键「修复aces权限.cmd」→ 以管理员身份运行（或管理员 PowerShell 给当前用户加读写）",
                "detail": ((proc.stdout or "") + (proc.stderr or ""))[-800:]}
    except Exception as e:
        _user = (os.environ.get("USERDOMAIN", "") + "\\" + os.environ.get("USERNAME", "")).strip("\\")
        return {"tried": True, "ok": False, "needAdmin": True, "path": str(W.ACES),
                "user": _user or "?", "detail": repr(e),
                "action": "右键「修复aces权限.cmd」→ 以管理员身份运行"}


# ---------------------------------------------------------------- 内联 favicon（P2-12）
# 以前 GET /favicon.ico 返回 404，每开一次页面控制台就报一条错。这里发一个极小的 SVG，
# 不占硬盘、不需要额外文件，长期缓存。
_FAVICON_SVG = (
    b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
    b'<rect width="64" height="64" rx="12" fill="#2b3a55"/>'
    b'<rect x="10" y="34" width="44" height="14" rx="3" fill="#8fb3d9"/>'
    b'<rect x="18" y="26" width="16" height="10" rx="2" fill="#8fb3d9"/>'
    b'<rect x="20" y="44" width="24" height="6" rx="3" fill="#5d7fa8"/>'
    b'<text x="32" y="60" font-family="Segoe UI,Arial" font-size="11" fill="#dbe7f5" '
    b'text-anchor="middle">WT</text></svg>'
)
