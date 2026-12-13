# -*- coding: utf-8 -*-
"""载具模型包（GRP2）读取 —— 只读取、不落盘、不改游戏文件。

格式（已完全逆出，见 wtlib 文档与本文件）：

    0x00 "GRP2"   0x04 dataStartOfs-8   0x08 dataStartOfs-4   0x0C fileSize-0x10
    0x10 nameMapOff/Num   0x20 entriesOff/Num   0x30 resDataOff/Num   （各带 u64 零）
    0x40 起：名字字符串区（NUL 分隔）；nameMap = num×u32 绝对偏移
    entries: num×0xC = {u32 classId, u32 dataOffset, u16 realResId, u16 resv}
    resData: num×0x18 = {u32 classId, u16 resId, u16 realResId, u32 off2, u32 parentCnt, u64 pOff}
    资源 size = 下一块 offset 差

资源级压缩（classId 0xACE50000）：+0 u32、+4 u32(size | 0x40000000)、+8 zstd 帧。

用法：
    g = TankGrp.open('germ_pzkpfw_vi_ausf_b_tiger_iih')
    data = g.resource('pzkpfw_VI_ausf_B_tiger_h_dmg')
"""
import sys
import struct
from pathlib import Path

# 游戏自带的 vromfs/blk 工具链目录里有 zstandard（wtlib 也是这么加的）
from gameloc import GAME
for _rel in ("work/python-libs", "work/vromfs-tool/src", "work/blk-tool/src"):
    _p = GAME / _rel
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import zstandard

# 模型包分目录存（实测 WT 2.61）：
#   res/tanks        977 个 .grp（陆战）
#   res/aircrafts    404 个 .grp（空战，家族包：germ_fw_190.grp 里装 fw_190d_9 等变体）
#   res/ships        619 个 .grp（海军，前缀用 ger_/jap_/usa_，不是 germ_/jp_/us_）
#   res/equipment      6 个 .grp
#   res/characters     7 个 .grp
RES_SUBDIRS = ("tanks", "aircrafts", "ships", "equipment", "characters")
# 顶层 res/ 下还散落着几包不在子目录里的航空/直升机模型包（实测 2.61）：
# 直升机全在 heliaircrafts.grp，固定翼共享件在 aircrafts.grp，X 光/碰撞在 *_xray / *_logic。
RES_EXTRA_FILES = ("heliaircrafts.grp", "aircrafts.grp", "aircraft_xray.grp", "aircraft_logic.grp")


def res_dirs():
    """所有模型资源目录（base / patch 两个前缀都收，patch 里的同名包由 find_grp 去重）。"""
    out = []
    for sub in RES_SUBDIRS:
        for base in (GAME / "client/content/base/res",
                     GAME / "client/patch/content/base/res",
                     GAME / "client/content/pkg_local/res/pkg_local_",
                     GAME / "content/base/res",
                     GAME / "content/pkg_local/res/pkg_local_"):
            d = base / sub
            if d.is_dir() and d not in out:
                out.append(d)
    # pkg_local 的模型直接放在 res/pkg_local_/ 下（无 tanks/aircrafts 子目录）
    for base in (GAME / "client/content/pkg_local/res/pkg_local_",
                 GAME / "content/pkg_local/res/pkg_local_"):
        if base.is_dir() and base not in out:
            out.append(base)
    return out

CLASS_NAMES = {
    0xB4B7D9C4: "DynModel",
    0x56F81B6D: "Skeleton",
    0x855A1BE6: "FastPhys",
    0xA6F87A9B: "Character",
    0xACE50000: "CompressedData",
}
CLS_COMPRESSED = 0xACE50000
ZSTD_MAGIC = b"\x28\xb5\x2f\xfd"


class GrpError(RuntimeError):
    pass


def _zstd(data, expect):
    d = zstandard.ZstdDecompressor()
    if expect:
        return d.decompress(data, max_output_size=expect)
    return d.decompress(data)


class TankGrp:
    """一个载具模型包。全部只读。"""

    def __init__(self, path):
        self.path = Path(path)
        self.buf = self.path.read_bytes()
        b = self.buf
        if b[:4] != b"GRP2":
            raise GrpError(f"{self.path.name} 不是 GRP2（头 {b[:4]!r}）")
        self.nameMapOff, self.nameMapNum = struct.unpack_from("<2I", b, 0x10)
        self.entriesOff, self.entriesNum = struct.unpack_from("<2I", b, 0x20)
        self.resDataOff, self.resDataNum = struct.unpack_from("<2I", b, 0x30)
        self.names = []
        for i in range(self.nameMapNum):
            idx = struct.unpack_from("<I", b, self.nameMapOff + 4 * i)[0]
            end = b.find(b"\0", idx)
            self.names.append(b[idx:end if end >= 0 else len(b)].decode("latin-1"))
        self.entries = []
        for i in range(self.entriesNum):
            cls, off, real, resv = struct.unpack_from("<IIHH", b, self.entriesOff + 12 * i)
            self.entries.append({"name": self.names[i] if i < len(self.names) else "?",
                                 "classId": cls, "offset": off, "realResId": real})
        offs = sorted({e["offset"] for e in self.entries})
        self._end = {}
        for e in self.entries:
            nxt = [o for o in offs if o > e["offset"]]
            self._end[e["offset"]] = nxt[0] if nxt else len(b)

    # ---------------------------------------------------------------- 基本
    def __repr__(self):
        return f"<TankGrp {self.path.name} res={len(self.entries)} size={len(self.buf)}>"

    def raw(self, e):
        off = e["offset"]
        return self.buf[off:self._end[off]]

    def entry(self, name):
        low = str(name).lower()
        for e in self.entries:
            if e["name"].lower() == low:
                return e
        return None

    def resource(self, name):
        """按资源名取解压后的内容（资源级 zstd 自动展开）。

        压缩资源的头是 `{u32 classId|flags, u32 压缩后长度 | 0x40000000}`，
        后面紧跟 zstd 帧（实测 +4 的低 30 位是**压缩**长度 125639，不是解压后长度
        240565 —— 解压后长度由 zstd 帧自己带）。
        """
        e = self.entry(name)
        if e is None:
            raise GrpError(f"{self.path.name} 里没有资源 {name!r}；有 "
                           + ", ".join(x["name"] for x in self.entries[:8]) + " …")
        d = self.raw(e)
        if e["classId"] == CLS_COMPRESSED:
            if len(d) < 8:
                raise GrpError("压缩资源头不完整")
            w0, w1 = struct.unpack_from("<2I", d, 0)
            csize = w1 & 0x3FFFFFFF
            body = d[8:8 + csize] if 0 < csize <= len(d) - 8 else d[8:]
            if body[:4] != ZSTD_MAGIC:
                raise GrpError(f"压缩资源不是 zstd 帧（体头 {body[:8].hex()}）")
            d = _zstd(body, None)
        return d

    def models(self):
        return [e["name"] for e in self.entries if e["classId"] == 0xB4B7D9C4]

    def dynamic_model(self, model=None, prefer="_dmg"):
        """挑出要渲染的 dynModel 资源。

        优先级：`<model><prefer>`（默认 `<model>_dmg`，它的节点名和 DamageParts 一一对应）
        -> `<model>`（外观模型）-> 任意后缀为 prefer 的资源 -> 第一个 dynModel。
        """
        cands = self.models()
        if not cands:
            raise GrpError(f"{self.path.name} 里没有 DynModel 资源")
        low = {c.lower(): c for c in cands}
        order = []
        if model:
            for suf in (prefer, "", "_xray"):
                order.append(str(model) + (suf or ""))
        for c in order:
            if c.lower() in low:
                return low[c.lower()]
        if prefer:
            for c in cands:
                if c.lower().endswith(prefer.lower()):
                    return c
        return cands[0]


# -------------------------------------------------------------------- 定位
def tank_dir():
    """（兼容旧调用）返回 tanks 资源目录；找不到抛 GrpError。"""
    for d in res_dirs():
        if d.name == "tanks":
            return d
    raise GrpError("找不到 res/tanks 目录")


def _extra_grp_files():
    """顶层 res/ 下的航空/直升机模型包（不在 RES_SUBDIRS 子目录里）。"""
    out = []
    for base in (GAME / "client/content/base/res",
                 GAME / "client/patch/content/base/res",
                 GAME / "client/content/pkg_local/res/pkg_local_",
                 GAME / "content/base/res",
                 GAME / "content/pkg_local/res/pkg_local_"):
        for fn in RES_EXTRA_FILES:
            p = base / fn
            if p.is_file() and p not in out:
                out.append(p)
    return out


def _all_grp_files():
    """{文件名(小写) -> 路径}，跨所有资源目录（base 在前，同名以 base 为准）。"""
    files = {}
    for d in res_dirs():
        for p in d.glob("*.grp"):
            files.setdefault(p.name.lower(), p)
    for p in _extra_grp_files():
        files.setdefault(p.name.lower(), p)
    return files


def _grp_meta(path):
    """只读一个 GRP2 的元数据（名字表 + 条目表），返回 [(name, classId), ...]。

    不读资源数据 —— 元数据区只有几 KB，扫全目录建索引只要 ~4 MB I/O。
    不是 GRP2 / 读不完整时返回 None（坏包跳过，不打断整批扫描）。
    """
    try:
        with open(path, "rb") as f:
            head = f.read(0x40)
        if len(head) < 0x40 or head[:4] != b"GRP2":
            return None
        nameMapOff, nameMapNum = struct.unpack_from("<2I", head, 0x10)
        entriesOff, entriesNum = struct.unpack_from("<2I", head, 0x20)
        resDataOff, resDataNum = struct.unpack_from("<2I", head, 0x30)
        need = max(nameMapOff + nameMapNum * 4,
                   entriesOff + entriesNum * 12,
                   resDataOff + resDataNum * 24,
                   0x40)
        with open(path, "rb") as f:
            buf = f.read(need)
        if len(buf) < need:
            return None
        names = []
        for i in range(nameMapNum):
            idx = struct.unpack_from("<I", buf, nameMapOff + 4 * i)[0]
            end = buf.find(b"\0", idx)
            names.append(buf[idx:end if end >= 0 else len(buf)].decode("latin-1"))
        out = []
        for i in range(entriesNum):
            cls, off, real, resv = struct.unpack_from("<IIHH", buf, entriesOff + 12 * i)
            out.append((names[i] if i < len(names) else "?", cls))
        return out
    except Exception:
        return None


_res_index_cache = None


def res_index():
    """{DynModel 资源名(小写) -> grp 路径}。惰性构建并缓存。

    解决两类「包名 ≠ 模型基名」的情况：
      * 飞机家族包：`germ_fw_190.grp` 里装 `fw_190a_1` / `fw_190d_9` / `fw_190f_8` 等变体，
        单位 blk 的 model 字段是**变体名**（fw_190d_9），而包名是**家族名**（germ_fw_190）；
      * 舰船前缀：包名用 `jap_battleship_yamato.grp`，model 字段是 `battleship_yamato`。
    所以按「资源名 → 包」建索引，才能用 model 字段精确命中。
    """
    global _res_index_cache
    if _res_index_cache is not None:
        return _res_index_cache
    idx = {}
    for d in res_dirs():
        for p in d.glob("*.grp"):
            meta = _grp_meta(p)
            if not meta:
                continue
            for name, cls in meta:
                if cls == 0xB4B7D9C4:       # DynModel（模型基名）
                    idx.setdefault(name.lower(), p)
    for p in _extra_grp_files():
        meta = _grp_meta(p)
        if not meta:
            continue
        for name, cls in meta:
            if cls == 0xB4B7D9C4:
                idx.setdefault(name.lower(), p)
    _res_index_cache = idx
    return idx


def find_grp(unit, model=None):
    """unit 或 model 基名 -> grp 路径。

    规则（实测 WT 2.61）：
      1. 单位 blk 里的 `model` 字段给模型基名（坦克 pzkpfw_VI_ausf_B_tiger_h、
         飞机 me_262a_1 / fw_190d_9、舰船 battleship_yamato）。
      2. 先按文件名匹配（陆战：包名 = 国别前缀 + 基名；也覆盖舰船 *_battleship_yamato.grp）。
      3. 文件名匹配不上再查「资源名索引」（飞机家族包、舰船不同前缀），
         这是把 model 字段（变体名）精确对到包的唯一可靠办法。
    """
    files = _all_grp_files()
    tries = []
    if model:
        m = str(model).lower()
        tries += [m + ".grp", "_" + m + ".grp"]
    if unit:
        u = str(unit).lower()
        tries += [u + ".grp"]
    for t in tries:
        if t in files:
            return files[t]
        if t.startswith("_"):
            hit = [v for k, v in files.items() if k.endswith(t)]
            if len(hit) == 1:
                return hit[0]
            if hit:
                pref = u.split("_")[0] if unit else ""
                for v in hit:
                    if v.name.lower().startswith(pref + "_"):
                        return v
                return sorted(hit, key=lambda p: len(p.name))[0]
    if model:
        hit = [v for k, v in files.items() if k.endswith("_" + str(model).lower() + ".grp")]
        if hit:
            return sorted(hit, key=lambda p: len(p.name))[0]

    # ---- 资源名索引兜底（精确命中 DynModel 资源名，绝不猜前缀）
    idx = res_index()
    if model:
        m = str(model).lower()
        if m in idx:
            return idx[m]
    if unit:
        u = str(unit).lower()
        for cand in (u, u.replace("-", "_")):
            if cand in idx:
                return idx[cand]
    raise GrpError(f"找不到 {unit or model} 对应的 grp（模型基名 {model!r}）")


def open_unit(unit, model=None):
    return TankGrp(find_grp(unit, model))
