# -*- coding: utf-8 -*-
"""app/core/guns.py —— 炮文件解析 / 穿深公式（LO_*、并行解析、field options）。

由 tools 从 app/core.py 机械拆分（R3a），函数体逐字符未改；
不要手改本文件的 import 关系（见 app/core/__init__.py 的 re-export 顺序）。
"""
import sys, os, re, json, time, threading, traceback, subprocess, gzip, shutil, hashlib, copy, struct, math
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, unquote, parse_qs
from pathlib import Path
from .paths import (BC, W, _collect_field_options, note)
from .cache import (_archive_readable)

# ---- 钢针（APFSDS）Lanz-Odermatt 穿深模型 ----
# 关键结论（_research_apfsds.md）：钢针（apds_fs_*）用 lanzOdermatt* 字段，普通 AP 用德马尔
# （demarre*），两者**互斥**。LO 公式里没有质量项：mass / caliber（火炮口径）不参与穿深；
# 但 **damageCaliber（杆径）参与** —— 它就是 L/D 里的 D，改它会改变 FirstChunk。
# 真正的旋钮：workingLength（主）/ 杆径 D / 材质密度 / speed。
#   P = C·L·FirstChunk·√(ρp/7850)·exp(-K/(ρp·v²))，FirstChunk = 1/tanh(0.283+0.0656·L/D)
#   C=0.99、K=2.47e10 是研究员用 5 个游戏内实测点反解的校准值（误差 <0.5%）。
LO_MATERIAL_DENSITY = {"tungsten": 17500.0, "depletedUranium": 18600.0, "steel": 7760.0}


LO_MATERIAL_CN = {"tungsten": "钨", "depletedUranium": "贫铀", "steel": "钢"}


LO_C, LO_K = 0.99, 2.47e10


# **硬性写回范围**（超出直接拒绝，不是建议值）。这是「开炮闪退」的护栏：
# 库内实测：L 100~685mm、D 9~44mm、v 1385~1980m/s、L/D≈9~30。
# 旧版只卡 10~5000mm / 100~3000m/s，玩家把 L 写成 4370、v 写成 3000（L/D=156）也能装进游戏；
# 这种远超原厂数据的弹丸一旦被开火使用，弹道/穿深计算会拿到极端值（闪退常见诱因）。
# 现在按「原厂数据 ± 少量余量」硬卡，超界直接报错、一个字段都不写。
LO_WL_MIN, LO_WL_MAX = 20.0, 1200.0         # workingLength（mm）


LO_D_MIN_MM, LO_D_MAX_MM = 5.0, 60.0        # 杆径 damageCaliber（mm）


LO_LD_MIN, LO_LD_MAX = 5.0, 45.0            # 长径比 L/D


LO_SPEED_MIN, LO_SPEED_MAX = 100.0, 2200.0  # 初速（m/s）


LO_DENSITY_STANDARD = tuple(sorted(set(LO_MATERIAL_DENSITY.values())))


LO_LIMITS = {
    "workingLength": [LO_WL_MIN, LO_WL_MAX],
    "D": [LO_D_MIN_MM, LO_D_MAX_MM],
    "ld": [LO_LD_MIN, LO_LD_MAX],
    "speed": [LO_SPEED_MIN, LO_SPEED_MAX],
    "density": list(LO_DENSITY_STANDARD),
    "materialDensity": dict(LO_MATERIAL_DENSITY),
}


LO_MAX_WORKING_LENGTH = LO_WL_MAX   # 兼容旧引用


def lo_penetration(L_mm, D_mm, rho, v_mps, C=LO_C, K=LO_K):
    """Lanz-Odermatt 穿深（mm RHA @0°，垂直入射）。参数无效返回 None。

    L_mm=lanzOdermattWorkingLength(mm)，D_mm=damageCaliber*1000(mm)，
    rho=lanzOdermattDensity(kg/m³)，v_mps=bullet/speed(m/s)。
    """
    import math
    try:
        L_mm, D_mm, rho, v_mps = float(L_mm), float(D_mm), float(rho), float(v_mps)
    except (TypeError, ValueError):
        return None
    if not (L_mm > 0 and D_mm > 0 and rho > 0 and v_mps > 0):
        return None
    ld = L_mm / D_mm
    first_chunk = 1.0 / math.tanh(0.283 + 0.0656 * ld)
    return C * L_mm * first_chunk * math.sqrt(rho / 7850.0) * math.exp(
        -K / (rho * v_mps * v_mps))


def _gun_shell_records(rel, gun):
    """一个炮 blk → 这门的弹链里每发弹的记录（字段与 /api/ammo-library 输出一致）。

    只依赖 wtlib / bulletclass 的纯函数，所以能安全地在子进程里跑、结果也能直接缓存。
    """
    out = []
    try:
        belts = W.gun_belts(gun)
    except Exception:
        return out
    for b in belts:
        for bi, bn in enumerate(b["bullets"]):
            if not isinstance(bn, dict):
                continue
            bt = W.gvt(bn, "bulletType") or ""
            if not bt:
                continue
            grp, sub = BC.classify_bullettype(bt)
            name = W.gvt(bn, "bulletName") or bt
            info = W.bullet_info(bi, bn)
            out.append({
                "name": name, "bulletType": bt, "sub": sub, "group": grp,
                "blk": rel, "belt": b["id"], "index": bi,
                "caliber": info["caliber"], "mass": info["mass"],
                "speed": info["speed"], "explosiveMass": info["explosiveMass"],
            })
    return out


def _mp_worker_init():
    """子进程初始化：只开一次 20MB 归档（每个 worker 一次，不是每批一次）。"""
    global _WORKER_PKG
    try:
        pk = W.Package("aces", W.ACES)
        pk.open()
        _WORKER_PKG = pk
    except Exception:
        _WORKER_PKG = None


_WORKER_PKG = None


def _mp_parse_guns(rels):
    """子进程入口：解析这一批炮 blk → {rel: [记录]}。

    必须是模块顶层函数（Windows spawn 要按名字 import 回来）。子进程不会启动服务：
    main() 在 __main__ 保护里，导入本模块只做常量/类定义。
    """
    pk = _WORKER_PKG
    if pk is None:
        _mp_worker_init()
        pk = _WORKER_PKG
    out = {}
    if pk is None:
        return out
    for rel in rels:
        try:
            gun = W.dec(pk.raw(rel), pk.arch)
        except Exception:
            continue
        out[rel] = _gun_shell_records(rel, gun)
    return out


def _parse_guns_serial(rels, on_progress=None, pkg=None):
    """解析一批炮 blk（单进程）。

    pkg：**已打开的归档包**（通常传 STORE.aces）。归档被游戏独占时新开 Package 会
    PermissionError，但主进程的内存映像还能用 —— 传进来就不会再读磁盘。
    pkg=None 时才自己开一个（打不开就返回空字典，绝不往上抛）。
    """
    pk = pkg
    own = None
    if pk is None:
        try:
            own = W.Package("aces", W.ACES)
            own.open()
            pk = own
        except Exception as e:
            note("串行解析打不开归档（%r）——多半是游戏正在运行、独占 aces.vromfs.bin" % (e,))
            return {}
    out = {}
    try:
        for i, rel in enumerate(rels):
            try:
                gun = W.dec(pk.raw(rel), pk.arch)
            except Exception:
                continue
            out[rel] = _gun_shell_records(rel, gun)
            if on_progress and (i % 20 == 0):
                try:
                    on_progress(i + 1)
                except Exception:
                    pass
    finally:
        if own is not None:
            try:
                own.close()
            except Exception:
                pass
    return out


def _pool_map(worker, items, on_progress=None, min_items=120):
    """把 items 切块丢进进程池跑 worker(chunk)，返回结果列表；任何异常都退回串行。

    worker 必须是本模块的顶层函数（Windows spawn 按名字 import 回来）。
    进程池的 worker 用 initializer 只开一次归档（见 _mp_worker_init）。
    """
    n = len(items)
    if not n:
        return []
    workers = min(8, max(1, (os.cpu_count() or 2) - 1)) if n >= min_items else 1
    if workers < 2:
        return [worker(items)]
    nchunk = workers * 3
    # 交错切分：慢的多是大文件，均匀摊给每个 worker
    chunks = [c for c in (items[i::nchunk] for i in range(nchunk)) if c]
    outs, done = [], 0
    try:
        import concurrent.futures as _cf
        import multiprocessing as _mp
        ctx = _mp.get_context("spawn")
        with _cf.ProcessPoolExecutor(max_workers=workers, mp_context=ctx,
                                     initializer=_mp_worker_init) as ex:
            futs = {ex.submit(worker, c): len(c) for c in chunks}
            for f in _cf.as_completed(futs):
                done += futs[f]
                try:
                    outs.append(f.result())
                except Exception:
                    pass
                if on_progress:
                    try:
                        on_progress(done)
                    except Exception:
                        pass
    except Exception as e:
        note("并行处理不可用（%r），改用单进程（会慢十几秒）" % (e,))
        return [worker(items)]
    return outs


def _parse_guns_parallel(rels, on_progress=None, pkg=None):
    """纯 CPU 的 blk 解析 → 进程池并行（线程池无效：construct 是纯 Python，GIL 锁死）。

    任何异常（子进程起不来 / 内存不足 / 打包成 exe）都自动退回单进程：宁慢不崩。
    返回 {rel: [记录]}；子进程大面积失败时单进程补全，绝不少数据。

    归档被游戏独占（_archive_readable() 为假）时子进程必然全部 `PermissionError`，
    这时直接走单进程 + pkg（主进程内存映像），不再白起一堆子进程。
    """
    if not rels:
        return {}
    n = len(rels)
    if not _archive_readable():
        note("归档暂时读不了（游戏运行中？）→ 单进程用内存映像解析 %d 份炮文件" % n)
        return _parse_guns_serial(rels, on_progress, pkg)
    out = {}
    for part in _pool_map(_mp_parse_guns, rels, on_progress):
        if isinstance(part, dict):
            out.update(part)
    if len(out) < n * 0.8:
        miss = [r for r in rels if r not in out]
        note("并行解析只拿到 %d/%d 份，单进程补全 %d 份" % (len(out), n, len(miss)))
        out.update(_parse_guns_serial(miss, None, pkg))
    return out


def _mp_scan_field_options(rels):
    """子进程：扫一批武器 blk，收集 bulletType / explosiveType 取值。"""
    pk = _WORKER_PKG
    if pk is None:
        _mp_worker_init()
        pk = _WORKER_PKG
    bt, et = set(), set()
    if pk is None:
        return (sorted(bt), sorted(et))
    for rel in rels:
        try:
            t = W.dec(pk.raw(rel), pk.arch)
        except Exception:
            continue
        _collect_field_options(t, bt, et)
    return (sorted(bt), sorted(et))
