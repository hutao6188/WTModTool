# -*- coding: utf-8 -*-
"""B0 沙箱服务：一键建沙箱并起/停 server.py（仓库零写入，运行产物全落沙箱）。

为什么需要它
------------
重构期间"行为不变"的唯一证据是 golden 快照，而 golden 必须跑在**可控的独立实例**上：
  * 玩家实例 8850 属于玩家（只读访问可以，不能重启/替换/写入）；
  * server.py 把 TOOL_DIR（= server.py 所在目录）当工作根：cache / logs / data /
    _server_errors.log 全写在那里。直接跑仓库里的 server.py 会污染仓库，
    所以沙箱里放一份完整副本，跑**沙箱内的 server.py**，TOOL_DIR 自然落在沙箱里；
  * WT_WORK_HOME 指向沙箱（wtlib.WT_HOME），WT_PORT=8851。

子命令
------
  python tools/sandbox.py build            # 建/增量同步沙箱（不启动服务）
  python tools/sandbox.py build --rebuild  # 清空重建（慢：重新播种 data/ cache/）
  python tools/sandbox.py start            # build（增量）+ 启动 + 等 /api/status ready=true
  python tools/sandbox.py start --rebuild  # 清空重建后再启动
  python tools/sandbox.py serve            # 前台跑 server.py（阻塞；给后台任务长驻用）
  python tools/sandbox.py wait-ready [--timeout 180]
  python tools/sandbox.py status           # 打印 JSON：进程 / 端口 / 就绪 / 仓库是否被写
  python tools/sandbox.py stop             # 只停沙箱实例（先校验 work 根=沙箱）
  python tools/sandbox.py check-source     # 校验仓库 Program 没被写入运行产物
  python tools/sandbox.py logs [-n 60]     # 看沙箱服务日志尾巴

加速启动
--------
首次建沙箱时从 %LOCALAPPDATA%\\WTModTool\\Program 复制 data/ 与 cache/
（玩家实例已解析好的只读缓存，能让启动从几分钟降到数秒）。
排除项：新载具安装包 / work / logs / __pycache__ / .wttool-* / 运行日志。
data/ 与 cache/ 只在沙箱缺失时播种，之后是沙箱自己的运行产物，不会被覆盖。

环境提示（重要）
----------------
DSH 代理的命令会在结束时回收其子进程（Windows job kill-on-close），所以：
  * `start` 在本环境里能让服务 ready，但命令一结束进程就被回收；
  * 需要**跨命令长驻**（例如前端用浏览器测页面）时，用后台任务方式：
        python tools/sandbox.py serve        # 挂成后台任务，生命期 = 任务生命期
  * `tools/golden.py` 的采集/对比命令会**自动起停**沙箱（同一命令内完成），
    所以"golden.py compare 一条命令跑通"不受这个限制影响。
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

# ---------------------------------------------------------------- 路径与端口
PROGRAM = Path(__file__).resolve().parent.parent          # 仓库 Program 目录


def _find_workspace():
    """仓库根（E:\\DSH）：向上找同时有 team/work/wtmodtool 与 _wt/WTModTool 的那一层。

    这样即使脚本被复制到沙箱里跑，也不会把沙箱当成仓库。
    """
    env = os.environ.get("WT_WORKSPACE")
    if env and Path(env).is_dir():
        return Path(env)
    for up in [PROGRAM] + list(PROGRAM.parents):
        if ((up / "team" / "work" / "wtmodtool" / "refactor2").is_dir()
                and (up / "_wt" / "WTModTool").is_dir()):
            return up
    if len(PROGRAM.parents) > 2:
        return PROGRAM.parents[2]
    return PROGRAM.parent


WORKSPACE = _find_workspace()


def _default_sandbox():
    return WORKSPACE / "team" / "work" / "wtmodtool" / "refactor2" / "sandbox"


SANDBOX = Path(os.environ.get("WT_SANDBOX") or _default_sandbox())
APPDATA_PROGRAM = (Path(os.environ.get("LOCALAPPDATA") or
                        (Path.home() / "AppData" / "Local")) / "WTModTool" / "Program")
PORT = int(os.environ.get("WT_SANDBOX_PORT") or 8851)
URL = "http://127.0.0.1:%d" % PORT

# 项目自带 python（只用标准库）；可用 WT_PYTHON 覆盖
PY_DEFAULT = r"F:\warrr\WarThunderOffline_0.9.5\WarThunderOffline\WarThunderOffline\runtime\python\python.exe"

PID_FILE = SANDBOX / "_sandbox.pid"
META_FILE = SANDBOX / "_sandbox_meta.json"
MANIFEST_FILE = SANDBOX / "_sandbox_manifest.json"
SNAPSHOT_FILE = SANDBOX / "_source_snapshot.json"
OUT_LOG = SANDBOX / "logs" / "_sandbox.out.log"
ERR_LOG = SANDBOX / "logs" / "_sandbox.err.log"


def configure(sandbox_dir=None, port=None):
    """切换"实例"（沙箱目录 + 端口），重算所有派生的模块级路径。

    用途：golden 用**自己的专用实例**（sandbox-golden / 8852），
    不借用前端常驻的 8851 实例（避免"代码已改却复用旧进程"的假零 diff）。
    只改本模块的全局，不碰环境变量与别人的进程。
    """
    global SANDBOX, PORT, URL, PID_FILE, META_FILE, MANIFEST_FILE, SNAPSHOT_FILE, OUT_LOG, ERR_LOG
    if sandbox_dir is not None:
        SANDBOX = Path(sandbox_dir)
    if port is not None:
        PORT = int(port)
    URL = "http://127.0.0.1:%d" % PORT
    PID_FILE = SANDBOX / "_sandbox.pid"
    META_FILE = SANDBOX / "_sandbox_meta.json"
    MANIFEST_FILE = SANDBOX / "_sandbox_manifest.json"
    SNAPSHOT_FILE = SANDBOX / "_source_snapshot.json"
    OUT_LOG = SANDBOX / "logs" / "_sandbox.out.log"
    ERR_LOG = SANDBOX / "logs" / "_sandbox.err.log"
    return SANDBOX, PORT

# 顶层要同步的源文件后缀（运行产物/缓存/大包另有处理）
SRC_TOP_SUFFIX = {".py", ".json", ".dll", ".ps1", ".bat", ".cmd"}
# 顶层跳过的运行产物名（即使后缀命中也不搬）
SRC_TOP_SKIP = {"selftest_api.txt"}
# 递归同步的目录（web 要服务页面；tools/app/webapi 供重构后代码/工具使用）
SRC_DIRS = ("web", "tools", "app", "webapi")
SRC_DIR_SUFFIX = {".py", ".json", ".js", ".mjs", ".css", ".html", ".htm", ".svg",
                  ".png", ".jpg", ".jpeg", ".avif", ".ico", ".woff", ".woff2", ".map",
                  ".txt", ".md", ".dll", ".ps1", ".bat", ".cmd"}

# 关键文件：记录 sha1（写进报告 / 让基线能对上"哪份代码"）
KEY_FILES = ("server.py", "wtlib.py", "devices.py", "meshsrv.py", "avionics.py",
             "collision_decode.py", "integrity.py", "gameloc.py", "web/index.html")

# 仓库 Program 里的"运行产物"目录：沙箱服务绝不能写它们
RUNTIME_DIRS = ("cache", "data", "logs", "work")
RUNTIME_TOP_FILES = ("_server_errors.log", "_server_errors.log.1", "_start_web.log",
                     "selftest_api.txt")


def _find_python():
    for cand in (os.environ.get("WT_PYTHON"), PY_DEFAULT):
        if cand and Path(cand).is_file():
            return cand
    return sys.executable


PYTHON = _find_python()


# ---------------------------------------------------------------- 小工具
def _say(msg, quiet=False):
    if not quiet:
        print(msg, flush=True)


def _sha1(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _stat_sig(path):
    st = path.stat()
    return [st.st_size, st.st_mtime_ns]


def _tail(path, n=60):
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except Exception:
        return []
    return lines[-n:]


def _http_json(path, timeout=5):
    """GET 一个 JSON；失败返回 None（不抛，便于轮询）。"""
    try:
        with urllib.request.urlopen(URL + path, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except Exception:
        return None


def _same_path(a, b):
    if not a or not b:
        return False
    try:
        return Path(a).resolve() == Path(b).resolve()
    except Exception:
        return str(a).lower() == str(b).lower()


# ---------------------------------------------------------------- 建沙箱
def _iter_sources():
    """列出要同步到沙箱的仓库源文件（确定性排序）。"""
    out = []
    for p in PROGRAM.iterdir():
        if p.is_file() and p.suffix.lower() in SRC_TOP_SUFFIX and p.name not in SRC_TOP_SKIP:
            out.append(p)
    for d in SRC_DIRS:
        base = PROGRAM / d
        if not base.is_dir():
            continue
        for p in base.rglob("*"):
            if not p.is_file():
                continue
            if "__pycache__" in p.parts:
                continue
            if p.suffix.lower() not in SRC_DIR_SUFFIX:
                continue
            out.append(p)
    out.sort(key=lambda p: str(p.relative_to(PROGRAM)).lower())
    return out


def _sync_sources(quiet=False):
    """增量同步：只复制新增/变化的文件，并删掉上一轮同步过、这轮已消失的文件。"""
    wanted = {}
    for src in _iter_sources():
        rel = str(src.relative_to(PROGRAM))
        wanted[rel] = src

    prev = {}
    try:
        prev = json.loads(MANIFEST_FILE.read_text(encoding="utf-8")).get("files") or {}
    except Exception:
        prev = {}

    added = updated = unchanged = 0
    total_bytes = 0
    for rel, src in wanted.items():
        dst = SANDBOX / rel
        sig = _stat_sig(src)
        if dst.is_file():
            try:
                if _stat_sig(dst) == sig:
                    unchanged += 1
                    continue
            except Exception:
                pass
            updated += 1
        else:
            added += 1
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        total_bytes += sig[0]

    removed = 0
    for rel in sorted(set(prev) - set(wanted), reverse=True):
        dst = SANDBOX / rel
        try:
            if dst.is_file():
                dst.unlink()
                removed += 1
        except Exception:
            pass
        # 顺手清空空的父目录（只清到沙箱根为止）
        try:
            d = dst.parent
            while d != SANDBOX and d.is_dir() and not any(d.iterdir()):
                d.rmdir()
                d = d.parent
        except Exception:
            pass

    MANIFEST_FILE.write_text(json.dumps(
        {"files": {rel: _stat_sig(src) for rel, src in wanted.items()}},
        ensure_ascii=False, indent=0), encoding="utf-8")

    _say("[build] 源文件同步：新增 %d / 更新 %d / 未变 %d / 删除 %d（%s）"
         % (added, updated, unchanged, removed, _human(total_bytes)), quiet)
    return {"added": added, "updated": updated, "unchanged": unchanged,
            "removed": removed, "bytes": total_bytes}


def _seed_runtime(reseed=False, quiet=False):
    """播种 data/ 与 cache/（优先从玩家实例复制，加速启动）。"""
    result = {}
    for name in ("data", "cache"):
        dst = SANDBOX / name
        exists = dst.is_dir() and any(dst.iterdir())
        if exists and not reseed:
            result[name] = {"source": "sandbox(已有)", "files": _count_files(dst)}
            continue
        src = None
        for cand in (APPDATA_PROGRAM / name, PROGRAM / name):
            if cand.is_dir() and any(cand.iterdir()):
                src = cand
                break
        if src is None:
            dst.mkdir(parents=True, exist_ok=True)
            result[name] = {"source": "空", "files": 0}
            continue
        t0 = time.time()
        shutil.copytree(src, dst, dirs_exist_ok=True)
        result[name] = {"source": str(src), "files": _count_files(dst),
                        "bytes": _dir_size(dst), "seconds": round(time.time() - t0, 2)}
        _say("[build] 播种 %-5s ← %s（%d 个文件 / %s / %.2fs）"
             % (name, src, result[name]["files"], _human(result[name]["bytes"]),
                result[name]["seconds"]), quiet)
    return result


def _count_files(p):
    try:
        return sum(1 for _ in p.rglob("*") if _.is_file())
    except Exception:
        return 0


def _dir_size(p):
    try:
        return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())
    except Exception:
        return 0


def _human(n):
    n = float(n or 0)
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return ("%.1f%s" % (n, unit)) if unit != "B" else ("%d%s" % (n, unit))
        n /= 1024


def _snapshot_source(quiet=False):
    """记录仓库 Program 运行产物目录的指纹，供 check-source 对比。"""
    entries = {}
    for name in RUNTIME_DIRS:
        d = PROGRAM / name
        if not d.is_dir():
            continue
        # work/ 体量很大：只记目录 mtime（够判定"有没有被写"）
        if name == "work":
            try:
                entries["work/"] = ["dir", d.stat().st_mtime_ns]
            except Exception:
                pass
            continue
        for f in d.rglob("*"):
            if f.is_file():
                try:
                    entries[str(f.relative_to(PROGRAM))] = _stat_sig(f)
                except Exception:
                    pass
    for name in RUNTIME_TOP_FILES:
        f = PROGRAM / name
        if f.is_file():
            entries[name] = _stat_sig(f)
    for f in PROGRAM.glob("_t_*.json"):
        if f.is_file():
            entries[f.name] = _stat_sig(f)
    for d in PROGRAM.glob(".wttool-*"):
        if d.is_dir():
            entries[d.name + "/"] = ["dir", d.stat().st_mtime_ns]
    ob = PROGRAM / "original-baseline"
    if ob.is_dir():
        entries["original-baseline/"] = ["dir", ob.stat().st_mtime_ns]
    SNAPSHOT_FILE.write_text(json.dumps(
        {"savedAt": time.strftime("%Y-%m-%d %H:%M:%S"), "entries": entries},
        ensure_ascii=False, indent=0), encoding="utf-8")
    _say("[build] 仓库运行产物快照：%d 项（check-source 用）" % len(entries), quiet)


def _read_snapshot():
    try:
        return (json.loads(SNAPSHOT_FILE.read_text(encoding="utf-8")) or {}).get("entries") or {}
    except Exception:
        return None


def _current_source_entries():
    """当前仓库运行产物的指纹（与 _snapshot_source 的取法保持一致）。"""
    entries = {}
    for name in RUNTIME_DIRS:
        d = PROGRAM / name
        if not d.is_dir():
            continue
        if name == "work":
            try:
                entries["work/"] = ["dir", d.stat().st_mtime_ns]
            except Exception:
                pass
            continue
        for f in d.rglob("*"):
            if f.is_file():
                try:
                    entries[str(f.relative_to(PROGRAM))] = _stat_sig(f)
                except Exception:
                    pass
    for name in RUNTIME_TOP_FILES:
        f = PROGRAM / name
        if f.is_file():
            entries[name] = _stat_sig(f)
    for f in PROGRAM.glob("_t_*.json"):
        if f.is_file():
            entries[f.name] = _stat_sig(f)
    for d in PROGRAM.glob(".wttool-*"):
        if d.is_dir():
            entries[d.name + "/"] = ["dir", d.stat().st_mtime_ns]
    ob = PROGRAM / "original-baseline"
    if ob.is_dir():
        entries["original-baseline/"] = ["dir", ob.stat().st_mtime_ns]
    return entries


def check_source(quiet=False):
    """校验仓库 Program 没被写入运行产物。返回 0=干净 / 3=有变化。"""
    before = _read_snapshot()
    if before is None:
        _say("[check-source] 没有快照（先跑 build）；按当前状态建一份并视为干净。", quiet)
        _snapshot_source(quiet)
        return 0
    now = _current_source_entries()
    added = sorted(set(now) - set(before))
    removed = sorted(set(before) - set(now))
    changed = sorted(k for k in (set(now) & set(before)) if now[k] != before[k])
    if not (added or removed or changed):
        _say("[check-source] OK：仓库 Program 的运行产物目录在快照后没有任何写入。", quiet)
        return 0
    _say("[check-source] 警告：仓库 Program 的运行产物有变化（沙箱服务本不该写仓库）：", quiet)
    for tag, rows in (("新增", added), ("删除", removed), ("变化", changed)):
        for r in rows[:20]:
            _say("  %s %s" % (tag, r), quiet)
        if len(rows) > 20:
            _say("  ...（%s共 %d 项）" % (tag, len(rows)), quiet)
    return 3


def build(rebuild=False, reseed=False, quiet=False):
    t0 = time.time()
    if rebuild and SANDBOX.exists():
        st = _http_json("/api/status", timeout=2)
        if st is not None and _same_path(st.get("work") or "", SANDBOX):
            _say("[build] 拒绝清空重建：沙箱服务正在运行，先跑 stop。", quiet)
            return 2
        _say("[build] 清空重建：%s" % SANDBOX, quiet)
        shutil.rmtree(SANDBOX, ignore_errors=True)
    if not SANDBOX.exists():
        SANDBOX.mkdir(parents=True, exist_ok=True)
    for d in ("logs", "cache", "data"):
        (SANDBOX / d).mkdir(parents=True, exist_ok=True)
    if not (SANDBOX / "config.json").is_file() and (PROGRAM / "config.json").is_file():
        shutil.copy2(PROGRAM / "config.json", SANDBOX / "config.json")

    seed = _seed_runtime(reseed=reseed, quiet=quiet)
    synced = _sync_sources(quiet=quiet)

    source_sig = {}
    for rel in KEY_FILES:
        f = SANDBOX / rel
        if f.is_file():
            source_sig[rel] = {"size": f.stat().st_size, "sha1": _sha1(f)}
    meta = {
        "builtAt": time.strftime("%Y-%m-%d %H:%M:%S"),
        "sandbox": str(SANDBOX),
        "program": str(PROGRAM),
        "appdataProgram": str(APPDATA_PROGRAM),
        "python": PYTHON,
        "port": PORT,
        "seed": seed,
        "sync": synced,
        "source": source_sig,
        "buildSeconds": round(time.time() - t0, 2),
    }
    META_FILE.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    _snapshot_source(quiet=quiet)
    _say("[build] 完成：%s（%.2fs，沙箱已就绪）"
         % (_human(_dir_size(SANDBOX)), meta["buildSeconds"]), quiet)
    return 0


# ---------------------------------------------------------------- 起停
def _port_listener_pid(port):
    """netstat 找监听端口的 PID（Windows）。"""
    try:
        out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True,
                             text=True, encoding="utf-8", errors="replace", timeout=20)
    except Exception:
        return None
    for line in (out.stdout or "").splitlines():
        parts = line.split()
        if len(parts) >= 5 and parts[0].upper() == "TCP" and parts[3].upper() == "LISTENING":
            if parts[1].endswith(":%d" % port):
                try:
                    return int(parts[-1])
                except Exception:
                    return None
    return None


def _pid_alive(pid):
    """进程是否还活着。

    注意：Windows 上 os.kill(pid, 0) 会真的 TerminateProcess（sig=0 被当退出码），
    所以这里用 OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION) 只探测不动作。
    """
    if not pid:
        return False
    try:
        pid = int(pid)
    except Exception:
        return False
    if os.name == "nt":
        try:
            import ctypes
            k32 = ctypes.windll.kernel32
            h = k32.OpenProcess(0x1000, False, pid)   # QUERY_LIMITED_INFORMATION
            if not h:
                return False
            k32.CloseHandle(h)
            return True
        except Exception:
            pass
    try:
        os.kill(pid, 0)
        return True
    except Exception:
        return False


def _read_pid_file():
    try:
        return json.loads(PID_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def status_dict():
    st = _http_json("/api/status", timeout=3)
    listener = _port_listener_pid(PORT)
    pidf = _read_pid_file()
    work = (st or {}).get("work")
    meta = {}
    try:
        meta = json.loads(META_FILE.read_text(encoding="utf-8"))
    except Exception:
        pass
    return {
        "sandbox": str(SANDBOX),
        "port": PORT,
        "url": URL + "/",
        "pid": listener or pidf.get("pid"),
        "pidAlive": _pid_alive(listener or pidf.get("pid")),
        "ready": bool((st or {}).get("ready")),
        "units": (st or {}).get("units"),
        "work": work,
        "workIsSandbox": bool(work and _same_path(work, SANDBOX)),
        "error": (st or {}).get("error"),
        "builtAt": meta.get("builtAt"),
        "buildSeconds": meta.get("buildSeconds"),
        "python": meta.get("python") or PYTHON,
    }


def wait_ready(timeout=180, quiet=False, poll=0.5):
    t0 = time.time()
    last = None
    while time.time() - t0 < timeout:
        st = _http_json("/api/status", timeout=3)
        if st and st.get("ready"):
            if not _same_path(st.get("work") or "", SANDBOX):
                _say("[wait-ready] 端口 %d 上的实例 work 根不是本沙箱（%s）——拒绝当成本沙箱。"
                     % (PORT, st.get("work")), quiet)
                return False
            _say("[wait-ready] ready=true（%.1fs，%s 台载具）"
                 % (time.time() - t0, st.get("units")), quiet)
            return True
        last = (st or {}).get("error")
        time.sleep(poll)
    return False


def start(rebuild=False, timeout=180, quiet=False, build_first=True):
    t0 = time.time()
    if build_first:
        rc = build(rebuild=rebuild, quiet=quiet)
        if rc:
            return rc
    else:
        # HEAD 模式：沙箱内容来自 git archive，不能再用工作树覆盖
        for d in ("logs", "cache", "data"):
            (SANDBOX / d).mkdir(parents=True, exist_ok=True)
    st = _http_json("/api/status", timeout=3)
    if st and st.get("ready"):
        if _same_path(st.get("work") or "", SANDBOX):
            _say("[start] 沙箱服务已在跑且就绪：%s（无需重启）" % (URL + "/"), quiet)
            return check_source(quiet=quiet)
        _say("[start] 端口 %d 被别的实例占用（work=%s）——请换 WT_SANDBOX_PORT 或先停掉它。"
             % (PORT, st.get("work")), quiet)
        return 2

    listener = _port_listener_pid(PORT)
    if listener:
        pidf = _read_pid_file()
        if int(pidf.get("pid") or 0) == listener:
            _say("[start] 进程 %d 已在启动中，等它就绪…" % listener, quiet)
        else:
            _say("[start] 端口 %d 被 PID %d 占用且不是沙箱记录里的进程——不启动（避免抢端口）。"
                 % (PORT, listener), quiet)
            return 2
    else:
        env = dict(os.environ)
        env.update({
            "WT_PORT": str(PORT),
            "WT_WORK_HOME": str(SANDBOX),
            "PYTHONUTF8": "1",
            "PYTHONIOENCODING": "utf-8",
            "PYTHONUNBUFFERED": "1",
        })
        # 沙箱服务绝不读写仓库：确认关键环境变量没有指回仓库
        if env.get("WT_WORK_HOME") and _same_path(env["WT_WORK_HOME"], PROGRAM):
            _say("[start] 拒绝启动：WT_WORK_HOME 指向仓库 Program。", quiet)
            return 2
        OUT_LOG.parent.mkdir(parents=True, exist_ok=True)
        flags = 0
        if os.name == "nt":
            flags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS
        with open(OUT_LOG, "ab") as fo, open(ERR_LOG, "ab") as fe:
            fo.write(("\n===== %s start =====\n" % time.strftime("%Y-%m-%d %H:%M:%S")).encode("utf-8"))
            fe.write(("\n===== %s start =====\n" % time.strftime("%Y-%m-%d %H:%M:%S")).encode("utf-8"))
            fo.flush()
            fe.flush()
            proc = subprocess.Popen(
                [PYTHON, "-B", "-X", "utf8", "server.py"],
                cwd=str(SANDBOX), env=env, stdin=subprocess.DEVNULL,
                stdout=fo, stderr=fe, creationflags=flags, close_fds=True)
        PID_FILE.write_text(json.dumps(
            {"pid": proc.pid, "port": PORT, "sandbox": str(SANDBOX),
             "startedAt": time.strftime("%Y-%m-%d %H:%M:%S")},
            ensure_ascii=False, indent=1), encoding="utf-8")
        _say("[start] 已启动 server.py（PID %d，端口 %d，work 根 %s），等待 ready…"
             % (proc.pid, PORT, SANDBOX), quiet)

    if not wait_ready(timeout=timeout, quiet=quiet):
        _say("[start] 失败：%.0fs 内未就绪。最近日志：" % timeout, quiet)
        for tag, log in (("stdout", OUT_LOG), ("stderr", ERR_LOG)):
            lines = _tail(log, 40)
            if lines:
                _say("[start] ---- %s 尾巴 ----" % tag, quiet)
                for ln in lines:
                    _say("  " + ln, quiet)
        return 1
    _say("[start] 就绪：%s  （总耗时 %.1fs）" % (URL + "/", time.time() - t0), quiet)
    return check_source(quiet=quiet)


def stop(quiet=False):
    st = _http_json("/api/status", timeout=3)
    pid = _read_pid_file().get("pid") or _port_listener_pid(PORT)
    if st is None and not _pid_alive(pid):
        _say("[stop] 沙箱服务没在跑（端口 %d 无响应）。" % PORT, quiet)
        try:
            PID_FILE.unlink()
        except Exception:
            pass
        return 0
    if st is not None and not _same_path(st.get("work") or "", SANDBOX):
        _say("[stop] 拒绝停止：端口 %d 上的实例 work 根是 %s，不是本沙箱。"
             % (PORT, st.get("work")), quiet)
        return 2
    # 先走正规停机接口（延迟 0.4s 后 os._exit），失败再 taskkill
    try:
        req = urllib.request.Request(
            URL + "/api/shutdown", data=b"{}", method="POST",
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=5) as r:
            r.read()
    except Exception:
        pass
    t0 = time.time()
    while time.time() - t0 < 8:
        if _http_json("/api/status", timeout=1) is None:
            break
        time.sleep(0.3)
    if _http_json("/api/status", timeout=1) is not None:
        if pid and _pid_alive(pid):
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"],
                           capture_output=True, text=True)
            time.sleep(0.5)
    try:
        PID_FILE.unlink()
    except Exception:
        pass
    still = _http_json("/api/status", timeout=1)
    if still is not None:
        _say("[stop] 失败：端口 %d 仍在响应（PID %s）。" % (PORT, pid), quiet)
        return 1
    _say("[stop] 已停止沙箱服务（端口 %d）。" % PORT, quiet)
    return 0


def cmd_logs(n=60, quiet=False):
    for tag, log in (("stdout", OUT_LOG), ("stderr", ERR_LOG)):
        lines = _tail(log, n)
        _say("---- %s（%s）----" % (tag, log), quiet)
        for ln in lines:
            _say(ln, quiet)
    return 0


def serve(quiet=False):
    """前台跑 server.py（阻塞到服务退出）。

    用途：DSH/CI 里"命令结束会回收子进程"的环境（job kill-on-close），
    跨命令长驻要用**后台任务**方式起：
        pwsh(run_in_background) → python tools/sandbox.py serve
    这样服务生命期 = 后台任务生命期；前台 `start` 则只适合普通终端/脚本。
    """
    rc = build(quiet=quiet)
    if rc:
        return rc
    env = dict(os.environ)
    env.update({
        "WT_PORT": str(PORT),
        "WT_WORK_HOME": str(SANDBOX),
        "PYTHONUTF8": "1",
        "PYTHONIOENCODING": "utf-8",
        "PYTHONUNBUFFERED": "1",
    })
    _say("[serve] 前台启动 server.py（端口 %d，work 根 %s；Ctrl+C 停）" % (PORT, SANDBOX), quiet)
    try:
        return subprocess.call([PYTHON, "-B", "-X", "utf8", "server.py"],
                               cwd=str(SANDBOX), env=env)
    except KeyboardInterrupt:
        return 0


# ---------------------------------------------------------------- CLI
def main(argv=None):
    ap = argparse.ArgumentParser(
        description="WTModTool 重构沙箱（默认 8851）：建/起/停沙箱服务，仓库零写入")
    ap.add_argument("--port", type=int, default=None,
                    help="实例端口（默认 8851；可用 WT_SANDBOX_PORT 覆盖）")
    ap.add_argument("--dir", default=None,
                    help="实例沙箱目录（默认 team/work/wtmodtool/refactor2/sandbox）")
    sub = ap.add_subparsers(dest="cmd")

    p = sub.add_parser("build", help="建/增量同步沙箱（不启动）")
    p.add_argument("--rebuild", action="store_true", help="清空沙箱重建（慢）")
    p.add_argument("--reseed", action="store_true", help="重新播种 data/ 与 cache/")
    p.add_argument("--quiet", action="store_true")

    p = sub.add_parser("start", help="建（增量）+ 启动 + 等 ready=true")
    p.add_argument("--rebuild", action="store_true", help="清空沙箱重建（慢）")
    p.add_argument("--timeout", type=int, default=180)
    p.add_argument("--quiet", action="store_true")

    p = sub.add_parser("serve", help="前台跑 server.py（阻塞；给后台任务/终端长驻用）")
    p.add_argument("--quiet", action="store_true")

    p = sub.add_parser("stop", help="停止沙箱服务")
    p.add_argument("--quiet", action="store_true")

    p = sub.add_parser("wait-ready", help="等待 /api/status ready=true")
    p.add_argument("--timeout", type=int, default=180)
    p.add_argument("--quiet", action="store_true")

    p = sub.add_parser("status", help="打印沙箱状态（JSON）")
    p = sub.add_parser("check-source", help="校验仓库 Program 没被写入运行产物")
    p.add_argument("--quiet", action="store_true")

    p = sub.add_parser("logs", help="看沙箱服务日志尾巴")
    p.add_argument("-n", type=int, default=60)

    args = ap.parse_args(argv)
    cmd = args.cmd or "status"
    if args.dir or args.port:
        configure(args.dir, args.port)
        _say("[sandbox] 实例：%s（端口 %d）" % (SANDBOX, PORT), getattr(args, "quiet", False))
    try:
        sys.stdout.reconfigure(errors="replace")
    except Exception:
        pass

    if cmd == "build":
        return build(rebuild=args.rebuild, reseed=args.reseed, quiet=args.quiet)
    if cmd == "start":
        return start(rebuild=args.rebuild, timeout=args.timeout, quiet=args.quiet)
    if cmd == "serve":
        return serve(quiet=args.quiet)
    if cmd == "stop":
        return stop(quiet=args.quiet)
    if cmd == "wait-ready":
        ok = wait_ready(timeout=args.timeout, quiet=args.quiet)
        if not ok:
            _say("[wait-ready] 超时未就绪", args.quiet)
        return 0 if ok else 1
    if cmd == "status":
        print(json.dumps(status_dict(), ensure_ascii=False, indent=1))
        return 0
    if cmd == "check-source":
        return check_source(quiet=args.quiet)
    if cmd == "logs":
        return cmd_logs(n=args.n)
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
