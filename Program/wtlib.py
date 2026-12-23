"""WTModTool 核心库 —— 战争雷霆离线版 vromfs/blk 读写、打包装机、完整性校验。

================================================================ 血泪规则（改代码前必读）
1. **只原地改叶子节点**：`node[Name.of("k")] = [Float(v)]`。
   绝不能 `p = first(parent, "x")` → 改 p → `parent[Name.of("x")] = [p]`：
   父节点取出再赋回会让 `serialize_fat` **静默截断整个 blk**
   （实测 char/shop.blk 2,930 条 → 709 条、10 国别 → 4）。
2. **新增“块”节点必须 copy.deepcopy 一个真实存在的同类节点**。
   裸 `{}` 拼出来的节点：内存回读正常、digest 自检也过，但打包后**静默丢弃**
   → “文件里有、游戏里没有”。（补“标量叶子”，如给部件补 armorThickness，
   直接 set_float/set_int 是安全的。）
3. **同一父节点下的重名键在 blk 里就是 list**：`Weapon`×N、`bullet`×N、`segment`×5、
   `armorArrayHull`×N。给 `bullet` 赋 dict（而不是 list）会把该段清空。
4. **改包前确认没有别的 python 在跑**（别的脚本会删共享 work 目录 → build 中途
   FileNotFoundError）。因此本工具用**独立工作目录**
   `<工具目录>\\.wttool-<tag>-<pid>-<时间戳>`，绝不使用 `work/_bigmod`。
5. **装机顺序固定（事务化）**：build → digest 自检 → 备份 → 新清单先写 `.tmp`
   → 容器逐个原子替换（aces 还要双写 client-base）→ 全部成功才 `os.replace` 清单
   → 七项完整性校验。中途任一步失败都用备份回滚，绝不留「文件换了、清单没换」的半成品。
6. **p2 字段**（`p2 = a, b`）读出来是 `Float2`/`Int2` 元组，回写必须
   `type(cur).of((a, b))`，换成别的类型会写错编码。
7. `useRealShatters` 是 `Bool`（int 子类），不要用 Float 写。
8. **清单键名大小写不能重复**：`acesSHA256` / `charSHA256` /
   `resourceBase.baseAcesSHA256`；同时存在 `baseAcesSha256` 会让
   `ConvertFrom-Json` 报重复键，校验脚本直接崩。
9. `armorThickness` 只影响 X 光显示的“厚度”；**真正决定抗穿的是 `armorQuality`**。
10. 飞机 `Thrust` 单位是牛顿（5000 kgf = 49000 N）；`ThrustMax` 是按高度/速度的**表**，
    不能写成标量；`Mode0..4/ThrustMult` 会影响实际输出，改 `Thrust` 要把倍率设为 1.0。
================================================================

命令行自测：
  python wtlib.py digest                    # 只解包/重打包/摘要比对，不装机
  python wtlib.py read <unit>               # 读某台载具的装甲/动力字段
  python wtlib.py ammo <unit>               # 读某台载具的武器与弹链
  python wtlib.py hp <unit> <value>         # 改坦克马力并装机
"""
import sys, io, os, json, copy, time, shutil, hashlib, subprocess, threading, re, zipfile

from pathlib import Path

from gameloc import GAME
for _rel in ("work/python-libs", "work/vromfs-tool/src", "work/blk-tool/src"):
    sys.path.insert(0, str(GAME / _rel))

import construct as ct
ct.stream_seek  = lambda s, o, w=0, p=None: s.seek(o, w)
ct.stream_tell  = lambda s, p=None: s.tell()
ct.stream_read  = lambda s, l, p=None: s.read(l)
ct.stream_write = lambda s, d, p=None: s.write(d)

from vromfs.bin import BinFile, PlatformType
from vromfs.vromfs import VromfsFile
from blk.binary import (BlkType, compose_partial_fat, compose_partial_fat_zst,
                        compose_partial_slim, compose_partial_slim_zst, serialize_fat)
from blk.types import (Name, Float, Int, Str, Bool, Float2, Int2, Color,
                        DictSection, Float3, Float4, Float12, Int3, Int4, Long,
                        Parameter)

__all__ = [
    "GAME", "ACES", "CHAR", "LANG", "BASE_ACES", "MANIFEST", "VERSION",
    "ORIGINAL_ACES", "archive_version", "restore_values_from",
    "BASELINE_ROOT", "baseline_root", "baseline_dir", "baseline_path", "baseline_has",
    "baseline_save", "baseline_load", "baseline_list",
    "Package", "Installer", "Session", "edits_none",
    "dec", "enc", "parse_fat_blk", "flatten_tree", "roundtrip_diffs", "txt", "first", "all_of", "gv", "gvt",
    "set_float", "set_int", "set_str", "set_bool", "set_vec2",
    "unit_blk", "unit_rel", "armor_parts", "armor_group_rows", "apply_armor_batch",
    "damage_part_node", "armor_groups",
    "zone_of", "is_non_armor", "gun_belts", "bullet_info", "set_bullet",
    "weapons_of_unit", "armor_render_tree", "lang_csv_rows", "lang_add_rows",
    "lang_add_key", "lang_rows", "LANG_MODS", "LANG_WEAPONRY",
    "read_tank", "set_tank_hp", "work_dir", "backups", "restore", "VERSION",
    "is_countermeasure_blk", "countermeasure_summary", "set_countermeasure",
    "COUNTERMEASURE_FIELDS", "COUNTERMEASURE_ROCKET_FIELDS",
    "air_fuel_info", "set_air_fuel",
    "EXPLOSIVE_BLK", "explosive_types", "set_explosive_type",
]

ACES      = GAME / "client/aces.vromfs.bin"
CHAR      = GAME / "client/char.vromfs.bin"
LANG      = GAME / "client/lang.vromfs.bin"
MANIFEST  = GAME / "data/client-build.json"
# BASE_ACES 在下面按 manifest 的 clientVersion / baseAcesArchive 自动解析（兼容不同客户端版本）
INTEGRITY = GAME / "Check-ClientIntegrity.ps1"

# 本工具自己的工作根（与游戏的 work/_bigmod 完全隔离，别的脚本删不到）。
# 默认放工具同目录，可解压到任意位置直接用；也可用环境变量 WT_WORK_HOME 覆盖。
WT_HOME = Path(os.environ.get("WT_WORK_HOME") or Path(__file__).resolve().parent)
WPC = "config/wpcost.blk"
MODS = "config/modifications.blk"
LANG_WEAPONRY = "lang/units_weaponry.csv"


def _manifest():
    try:
        return json.loads(MANIFEST.read_text(encoding="utf-8-sig"))
    except Exception:
        return {}


def _version():
    v = str(_manifest().get("clientVersion") or "2.61.0.11")
    try:
        a, b, c, d = (v.split(".") + ["0", "0", "0"])[:4]
        return (int(a), int(b), int(c), int(d))
    except Exception:
        return (2, 61, 0, 11)


VERSION = _version()


def _base_aces():
    """client-base 下的 aces 路径：兼容不同客户端版本。

    优先用 manifest 的 resourceBuild.baseAcesArchive（游戏自己记录的基准路径），
    其次按 clientVersion 拼，再次自动扫描 data/client-base/*/aces.vromfs.bin，最后兜底 2.61.0.11。
    """
    m = _manifest()
    try:
        rel = (m.get("resourceBuild") or {}).get("baseAcesArchive")
        if rel:
            p = GAME / str(rel)
            if p.is_file():
                return p
    except Exception:
        pass
    v = str(m.get("clientVersion") or "").strip()
    if v:
        for cand in (GAME / "data/client-base" / v / "aces.vromfs.bin",
                     GAME / "data/client-base" / v.rsplit(".", 1)[0] / "aces.vromfs.bin"):
            if cand.is_file():
                return cand
    try:
        hits = sorted((GAME / "data/client-base").glob("*/aces.vromfs.bin"))
        if hits:
            return hits[-1]      # 多版本时取最新的一个
    except Exception:
        pass
    return GAME / "data/client-base/2.61.0.11/aces.vromfs.bin"


BASE_ACES = _base_aces()


def archive_version(path):
    """读 vromfs 头的版本字节（raw[20:24]，小端反序）→ "2.61.0.11"；读不到返回 None。"""
    try:
        with open(str(path), "rb") as f:
            head = f.read(24)
        if len(head) < 24:
            return None
        v = head[20:24]
        return "%d.%d.%d.%d" % (v[3], v[2], v[1], v[0])
    except Exception:
        return None


def _original_aces():
    """「干净原版」aces：`<GAME>/work/backups/aces-original.vromfs.bin`（游戏自己留的原始归档）。

    为什么不用 BASE_ACES（client-base）：装机时工具会把改动**双写**进 client-base，
    所以那份可能已经被写成"改过的值"（DEF-102）；只有这份 original 没被工具碰过。

    ⚠️ 它通常是**较早版本**（成员数比当前 client 少），只能按字段取原值，
    不能整包替换（会丢新版本成员）→ 用 restore_values_from()。
    """
    for p in (GAME / "work" / "backups" / "aces-original.vromfs.bin",):
        try:
            if p.is_file() and p.stat().st_size > 1024:
                return p
        except Exception:
            continue
    return None


ORIGINAL_ACES = _original_aces()

# ---------------------------------------------------------------- 每车原始基线快照（task-10）
# 为什么需要：client-base 被**设计**成「原厂 + 工具改动」（装机时双写，游戏重建资源要用它），
# 所以它天生不能当"原版基线"（DEF-102 的根因）；aces-original 又是旧版本（2.59，少 391 成员）。
# 于是：在**第一次编辑某载具之前**，把它当前的原版 blk 原样存一份到
#   <工具根>/original-baseline/<clientVersion>/<unit>.blk
# 这份快照只写一次（写后设只读），永不参与装机双写 → 是真正"永久记住的原数据"。
#
# 【为什么放在**工具根**（Program 的上一级）而不是游戏 work/ 或 Program/ 里】
#   ① 换新版本工具时通常只替换 Program/（或整包重装）→ 快照在 Program **外**，更新后还在、还能还原；
#      放 Program/ 里会被覆盖/删掉；
#   ② 放游戏目录（旧方案 <GAME>/work/original-baseline）会被游戏自身的清理/回滚/重装冲掉，
#      而且游戏装在只读盘/共享盘时根本写不进去。
# 目录形态：<工具根>/original-baseline/<2.61.0.11>/<unit>.blk（按客户端版本分目录，跨版本不混）。
TOOL_HOME = Path(__file__).resolve().parent.parent
BASELINE_ROOT = TOOL_HOME / "original-baseline"
# 旧位置（历史版本工具把快照写在这里）：仅在**首次访问**时自动迁移，见 baseline_migrate_legacy()
LEGACY_BASELINE_ROOT = GAME / "work" / "original-baseline"
_BASELINE_MIGRATED = False


def _baseline_dst_root():
    env = os.environ.get("WT_BASELINE_ROOT")
    return Path(env) if env else BASELINE_ROOT


def baseline_migrate_legacy():
    """把旧位置 `<GAME>/work/original-baseline/<ver>/*.blk` 迁移到新根（同版本目录逐个搬）。

    规则：
      * **新根已有同名文件 → 不动**（绝不覆盖新快照；旧的多半是被污染的副本）；
      * 只复制不删除旧文件（保守：万一是只读盘/用户想留底，旧目录保持原样）；
      * 设了 `WT_BASELINE_ROOT`（测试/便携）时**不迁移**，避免把真实快照灌进测试目录。
    返回 {"moved","kept","from","to"[,"error"]}。
    """
    out = {"moved": 0, "kept": 0, "from": str(LEGACY_BASELINE_ROOT), "to": str(_baseline_dst_root())}
    if os.environ.get("WT_BASELINE_ROOT"):
        return out
    try:
        import shutil as _shutil
        src_root, dst_root = LEGACY_BASELINE_ROOT, BASELINE_ROOT
        try:
            if os.path.abspath(str(src_root)) == os.path.abspath(str(dst_root)):
                return out
        except Exception:
            pass
        if not Path(src_root).is_dir():
            return out
        for ver_dir in sorted(Path(src_root).iterdir()):
            if not ver_dir.is_dir():
                continue
            for src in sorted(ver_dir.glob("*.blk")):
                dst = Path(dst_root) / ver_dir.name / src.name
                if dst.exists():
                    out["kept"] += 1
                    continue
                dst.parent.mkdir(parents=True, exist_ok=True)
                _shutil.copy2(str(src), str(dst))     # 旧文件可能只读 → 用 copy2 再设只读
                try:
                    dst.chmod(0o444)
                except Exception:
                    pass
                out["moved"] += 1
    except Exception as e:
        out["error"] = "%s: %s" % (type(e).__name__, e)
    return out


def baseline_root():
    """快照根目录：默认 `<工具根>/original-baseline`；可用环境变量 `WT_BASELINE_ROOT` 改
    （便携安装/自动化测试时把快照放到可写位置）。**首次调用**会自动把游戏目录里的旧快照迁过来。"""
    global _BASELINE_MIGRATED
    if not _BASELINE_MIGRATED:
        _BASELINE_MIGRATED = True
        try:
            r = baseline_migrate_legacy()
            if r.get("moved"):
                print("[baseline] 已从旧位置迁移 %d 个原版快照到 %s（旧目录保留）"
                      % (r["moved"], r["to"]))
        except Exception:
            pass
    return _baseline_dst_root()


def baseline_dir():
    """当前客户端版本对应的快照目录：<root>/<2.61.0.11>/。"""
    return baseline_root() / ("%d.%d.%d.%d" % tuple(VERSION))


def baseline_path(unit):
    """某载具的快照路径（unit 只用于文件名，做安全清洗）。"""
    safe = "".join(ch if (ch.isalnum() or ch in "._-") else "_" for ch in str(unit or "unit"))
    return baseline_dir() / (safe + ".blk")


def baseline_has(unit):
    p = baseline_path(unit)
    try:
        return p.is_file() and p.stat().st_size > 0
    except Exception:
        return False


def baseline_save(unit, raw):
    """写快照（**只写一次**；已存在则原样返回，绝不覆盖）。

    先写 .tmp 再 os.replace（原子）；写完置只读，防止后续误写。
    返回 {"ok":True,"path","size","sha256","created":bool}。
    """
    p = baseline_path(unit)
    raw = bytes(raw or b"")
    if not raw:
        return {"ok": False, "path": str(p), "reason": "空字节，拒绝写快照"}
    if baseline_has(unit):
        b = p.read_bytes()
        return {"ok": True, "path": str(p), "size": len(b),
                "sha256": hashlib.sha256(b).hexdigest(), "created": False}
    d = p.parent
    d.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_bytes(raw)
    os.replace(tmp, p)
    try:
        p.chmod(0o444)          # 只读：后续任何"双写/装机"都不会动它
    except Exception:
        pass
    return {"ok": True, "path": str(p), "size": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(), "created": True}


def baseline_load(unit):
    """读该车的原版快照；没有返回 None。"""
    try:
        p = baseline_path(unit)
        if p.is_file() and p.stat().st_size > 0:
            return p.read_bytes()
    except Exception:
        pass
    return None


def baseline_list():
    """快照清单：[{unit, path, size, sha256}]（给报告/诊断用）。"""
    out = []
    try:
        for p in sorted(baseline_dir().glob("*.blk")):
            try:
                b = p.read_bytes()
                out.append({"unit": p.stem, "path": str(p), "size": len(b),
                            "sha256": hashlib.sha256(b).hexdigest()})
            except Exception:
                continue
    except Exception:
        pass
    return out


def restore_values_from(cur, base, stats=None):
    """把 base 树的字段值**逐字段**合并进 cur 树（原地），返回 {"wrote", "added"}。

    * base 里有的标量叶子 → cur 同位置写成 base 的值（不同才写）；
    * base 里有、cur 里缺的块/叶子 → deepcopy 插入（真实节点，符合「裸 {} 会被静默丢弃」的规则）；
    * **cur 里多出来的字段一律保留** —— 这样「用较早版本的原版还原」不会把新版本新增的
      字段/部件抹掉（整包替换就会）。类型冲突（base 标量 vs cur 块）时保守跳过。

    写入方式与 set_float/set_int 一致：只动叶子/整块，不把父节点取出再赋回（血泪规则 1）。
    """
    st = stats if isinstance(stats, dict) else {}
    st.setdefault("wrote", 0)
    st.setdefault("added", 0)
    if not isinstance(cur, dict) or not isinstance(base, dict):
        return st
    for k in list(base.keys()):
        bvals = base[k]
        blist = list(bvals) if isinstance(bvals, list) else [bvals]
        if not blist:
            continue
        cvals = cur.get(k)
        clist = list(cvals) if isinstance(cvals, list) else ([cvals] if cvals is not None else [])
        # 类型冲突（base 是标量、cur 是块，或反之）→ 跳过，绝不把块写成标量
        if clist and isinstance(clist[0], dict) != isinstance(blist[0], dict):
            continue
        if len(blist) == 1 and not isinstance(blist[0], dict):
            if len(clist) == 1 and not isinstance(clist[0], dict):
                if _leaf_sig(clist[0]) != _leaf_sig(blist[0]):
                    cur[k] = [copy.deepcopy(blist[0])]
                    st["wrote"] += 1
            else:
                cur[k] = [copy.deepcopy(blist[0])]
                st["wrote"] += 1
            continue
        out = []
        for i, bv in enumerate(blist):
            if i < len(clist) and isinstance(bv, dict) and isinstance(clist[i], dict):
                restore_values_from(clist[i], bv, st)
                out.append(clist[i])
            elif i < len(clist) and not isinstance(bv, dict) and not isinstance(clist[i], dict):
                if _leaf_sig(clist[i]) != _leaf_sig(bv):
                    st["wrote"] += 1
                out.append(copy.deepcopy(bv))
            else:
                out.append(copy.deepcopy(bv))
                st["added"] += 1
        out.extend(clist[len(blist):])      # cur 多出来的尾部项保留（新版本/工具新增）
        cur[k] = out
    return st

# 工具自身版本号：**必须跟发行号一致**（/api/status 的 toolVersion 直接透出它，
# 玩家反馈问题时靠它定位构建；历史上停在 1.1.2 导致"发行 v3.1.0、接口报 1.1.2"）
TOOL_VERSION = "3.9.14"


def work_dir(tag="tool", keep=2):
    """在 WT_HOME 下开一个独立工作目录（保留最近 keep 个，其余清掉）。

    **不能按 mtime 一刀切**：另一个实例正在用 `.wttool-install-<pid>-*` 打包时，
    这边启动就把它删了 → 对方打包中途 FileNotFoundError（P1-4）。
    所以先按目录名里的 pid 判断进程是否还活着，活着的目录一律跳过。
    """
    WT_HOME.mkdir(parents=True, exist_ok=True)
    d = WT_HOME / f".wttool-{tag}-{os.getpid()}-{time.strftime('%Y%m%d-%H%M%S')}"
    d.mkdir(parents=True, exist_ok=True)
    olds = sorted([p for p in WT_HOME.glob(".wttool-*") if p.is_dir() and p != d],
                  key=lambda p: p.stat().st_mtime, reverse=True)
    removed = 0
    for old in olds[keep:]:
        m = re.search(r"-(\d+)-\d{8}-\d{6}$", old.name)
        if m:
            try:
                if _pid_alive(int(m.group(1))):
                    continue          # 别的实例正在用，绝不能删
            except Exception:
                pass
        try:
            shutil.rmtree(old, ignore_errors=True)
            removed += 1
        except Exception:
            pass
    return d


def _pid_alive(pid):
    """pid 进程是否还活着（Windows；不引第三方库）。查不到就当活着 → 保守不删。"""
    if not pid or int(pid) <= 0:
        return False
    if os.name != "nt":
        try:
            os.kill(int(pid), 0)
            return True
        except Exception:
            return False
    try:
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x1000, False, int(pid))   # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        ok = k.GetExitCodeProcess(h, ctypes.byref(code))
        k.CloseHandle(h)
        return bool(ok) and code.value == 259        # STILL_ACTIVE
    except Exception:
        return True          # 判断不了就当成活着（宁可少删，不可误删别实例的打包目录）



# ------------------------------------------------------------------ blk 编解码
# 文本 blk 的类型标签 → 类型（WT 文本 blk 用 :t/:b/:i/:r/:p2… 标注字段类型）
_TEXT_TYPES = {
    "b": Bool, "t": Str, "i": Int, "i64": Long, "r": Float,
    "ip2": Int2, "ip3": Int3, "ip4": Int4, "c": Color,
    "p2": Float2, "p3": Float3, "p4": Float4, "m": Float12,
}
_TEXT_BOOL_TRUE = {"yes", "true", "on", "1"}
_TEXT_BOOL_FALSE = {"no", "false", "off", "0"}


def _unquote(s):
    s = s.strip()
    if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
        return s[1:-1]
    return s


def _strip_text_comment(s):
    out, inq, i = [], False, 0
    while i < len(s):
        c = s[i]
        if c == '"':
            inq = not inq
            out.append(c)
        elif c == '/' and i + 1 < len(s) and s[i + 1] == '/' and not inq:
            break
        else:
            out.append(c)
        i += 1
    return "".join(out)


def _parse_text_value(tag, s):
    cls = _TEXT_TYPES.get(tag)
    if cls is None:
        return None
    if cls is Str:
        return Str(_unquote(s))
    if cls is Bool:
        low = s.strip().lower()
        if low in _TEXT_BOOL_TRUE:
            return Bool(1)
        if low in _TEXT_BOOL_FALSE:
            return Bool(0)
        return None
    if cls in (Int, Long):
        try:
            return cls(int(s.strip(), 0))
        except ValueError:
            return None
    if cls is Float:
        try:
            return cls(float(s.strip()))
        except ValueError:
            return None
    if cls in (Int2, Int3, Int4, Color, Float2, Float3, Float4, Float12):
        parts = [p.strip() for p in s.split(",") if p.strip() != ""]
        try:
            if cls in (Int2, Int3, Int4, Color):
                nums = [int(p, 0) for p in parts]
            else:
                nums = [float(p) for p in parts]
            return cls(tuple(nums))
        except (ValueError, TypeError):
            return None
    return None


def parse_text_blk(text):
    """解析 WT 文本格式 blk（部分新载具如 germ_leopard_2a8.blk 是纯文本，不是二进制
    FAT/SLIM）。返回与二进制解析一致的 DictSection（Name → [值]）。"""
    root = DictSection()
    stack = [root]
    for raw in text.splitlines():
        line = _strip_text_comment(raw).strip()
        if not line:
            continue
        if line == "}":
            if len(stack) > 1:
                stack.pop()
            continue
        if line.endswith("{"):
            name = _unquote(line[:-1].strip())
            block = DictSection()
            stack[-1].append(Name.of(name), block)
            stack.append(block)
            continue
        m = re.match(r'^(.+?):([a-z0-9]+)\s*=\s*(.*)$', line)
        if not m:
            continue
        name = _unquote(m.group(1).strip())
        val = _parse_text_value(m.group(2), m.group(3).strip())
        if val is None:
            continue
        stack[-1].append(Name.of(name), val)
    return root


def dec(raw, arch):
    kind = BlkType.from_byte(raw[:1])
    st = io.BytesIO(raw[1:])
    if kind == BlkType.FAT:     return compose_partial_fat(st)
    if kind == BlkType.FAT_ZST: return compose_partial_fat_zst(st, arch.dctx)
    if kind == BlkType.SLIM:    return compose_partial_slim(arch.nm, st)
    if kind in (BlkType.SLIM_ZST, BlkType.SLIM_ZST_DICT):
        return compose_partial_slim_zst(arch.nm, st, arch.dctx)
    # OTHER（首字节是可见字符）= 文本 blk，按文本解析
    return parse_text_blk(raw.decode("utf-8", "replace"))


def enc(tree):
    o = io.BytesIO()
    serialize_fat(tree, o)
    return o.getvalue()


# ---------------------------------------------------------------- 序列化往返校验（P1-2）
# 规则 #2 的血泪教训：裸 `{}` 节点在序列化时会被**静默丢弃**——内存回读正常、
# digest 自检也过（因为比对的是字节），但打包进容器后那个节点就没了。
# 所以装机前必须对每个被编辑成员做「序列化 → 重新解析 → 逐路径比对」。
def parse_fat_blk(raw):
    """把 enc() 产出的 FAT blk 字节解析回树（往返校验专用）。"""
    if not raw:
        raise RuntimeError("空字节，无法解析")
    kind = BlkType.from_byte(raw[:1])
    if kind != BlkType.FAT:
        raise RuntimeError("非 FAT blk（kind=%s），无法做往返校验" % kind)
    return compose_partial_fat(io.BytesIO(raw[1:]))


def _norm_leaf_num(x):
    """数值叶子的**规范化值**（只给往返比对用）：float 先量化 float32，再把 -0.0 归一成 0.0；
    向量类型（Float2/Int2/Float3/Float4/Float12/Color…，其 `.value` 都是 tuple）逐分量递归。

    为什么要归一 -0.0：float32 存取不保证保住零的符号位——实测 `po-2.blk` 的
    `Float2((0, 0))` 打包再读回来是 `Float2((-0, 0))`，repr 不同 → 误报「37 处内容会丢失/改变」
    并拒绝装机（P0，v3.8.2）。归一化只抹掉「零的正负号」这种数值上完全等价的差异，
    真正的改值/丢节点仍然会被检出。
    """
    if isinstance(x, float):
        try:
            import struct as _struct
            x = _struct.unpack("<f", _struct.pack("<f", x))[0]
        except Exception:
            pass
        return 0.0 if x == 0.0 else x          # -0.0 == 0.0 → 统一成 0.0
    if isinstance(x, (tuple, list)):
        return tuple(_norm_leaf_num(e) for e in x)
    return x


def _leaf_sig(v):
    """标量/向量的稳定签名（类型 + 值），用于逐路径比对。

    blk 的 Float 是 32 位：内存里可能存着双精度（UI 输入 564.971751），打包后量化为
    float32（564.9717407226562）。直接 repr 比对会误报「序列化往返校验失败：内容会丢失」，
    所以数值先走 `_norm_leaf_num()`（float32 量化 + -0.0 归一 + 向量逐分量），
    真正丢节点/改值的差异仍会被检出。
    """
    val = getattr(v, "value", v)
    if isinstance(val, (bytes, bytearray)):
        val = bytes(val)
    val = _norm_leaf_num(val)
    try:
        tname = type(v).__name__
    except Exception:
        tname = "?"
    return (tname, repr(val))


def flatten_tree(node, prefix="", out=None):
    """把 blk 树展开成 {路径: 签名}，用于「逐路径比对」。列表用 [i]，字典用 /key。"""
    if out is None:
        out = {}
    if isinstance(node, dict):
        out[prefix or "/"] = ("dict", None)
        for k in node.keys():
            flatten_tree(first(node, k), prefix + "/" + str(k), out)
    elif isinstance(node, list):
        out[prefix or "/"] = ("list", len(node))
        for i, v in enumerate(node):
            flatten_tree(v, prefix + "[%d]" % i, out)
    else:
        out[prefix] = ("leaf", _leaf_sig(node))
    return out


def roundtrip_diffs(tree, raw):
    """比对「内存树」与「序列化后重新解析出来的树」，返回差异列表 [(路径, 内存, 解析)]。

    空列表 = 序列化无损；非空 = 该成员打包后会丢/变内容 → 必须拒绝装机。
    """
    try:
        back = parse_fat_blk(raw)
    except Exception as e:
        return [("/<parse>", "可解析", repr(e))]
    a = flatten_tree(tree)
    b = flatten_tree(back)
    diffs = []
    for path in sorted(set(a) | set(b)):
        va, vb = a.get(path), b.get(path)
        if va != vb:
            diffs.append((path, va, vb))
    return diffs


def fast_repack(arch, edited, extended=False, checked=False, drop=None):
    """内存重打包 vromfs：从原容器按成员读字节（内存解压，约 0.2s）+
    edited 覆盖 → 直接组装新容器字节，**不经过磁盘 tree**。
    原 VromfsFile.pack_into 需要先 unpack_all 到 26343 个磁盘小文件再读回来，
    Windows 上光磁盘 IO 就要 2 分钟；这里全程内存，把安装从 4 分钟降到几秒。
    默认 extended=False/checked=False（与原版 _build 的 pack_into 默认一致，游戏可读）。
    注意：extended=True 时 digests_header 的 begin 是 Int16ul，容器大了会溢出——不要开。

    drop：要**剔除**的成员路径集合（大小写不敏感），用于把 Mod 运行时覆盖成员
    从 client-base 基准包里摘掉（pinned base 只能是原厂 + 工具改动）。
    """
    import hashlib
    from pathlib import Path as _Path
    from vromfs.vromfs.common import NamesData

    drop = {str(x).replace("\\", "/").lower() for x in (drop or ())}
    items = []
    seen = set()
    for info in arch.info_map.values():
        rel = _Path(str(info.path))
        key = rel.as_posix()
        if key.lower() in drop:
            continue
        seen.add(key)
        if key in edited:
            t = edited[key]
            if isinstance(t, (bytes, bytearray)):
                bs = bytes(t)
            elif isinstance(t, str):
                bs = t.encode("utf-8")
            else:
                bs = enc(t)
        else:
            buf = io.BytesIO()
            try:
                arch.unpack_into(rel, buf)
            except Exception as e:
                raise RuntimeError(f"解包成员失败 {key}: {e}") from e
            bs = buf.getvalue()
        items.append((rel, bs))
    # 关键修复：put_new 登记的新成员（原名录里没有的文件，如 <id>.blk / <名>_user.blk）
    # 只进了 edited，不在 arch.info_map 里。这里必须补进来，否则装机时被静默丢弃
    # →「实装成功、重新读不到、游戏内不生效」。
    for key, t in edited.items():
        if key in seen or str(key).replace("\\", "/").lower() in drop:
            continue
        rel = _Path(key)
        if isinstance(t, (bytes, bytearray)):
            bs = bytes(t)
        elif isinstance(t, str):
            bs = t.encode("utf-8")
        else:
            bs = enc(t)
        items.append((rel, bs))
    dmap = {p.as_posix(): d for p, d in items}
    rpaths = [p for p, _ in items]
    rpaths.sort(key=lambda p: p.as_posix().encode("utf-8"))
    try:
        i = rpaths.index(_Path("nm"))
        if i != len(rpaths) - 1:
            rpaths.append(rpaths.pop(i))
    except ValueError:
        pass
    count = len(rpaths)

    ostream = io.BytesIO()
    names_info_offset = 0x30 if extended else 0x20
    names_header_con = ct.Aligned(16, ct.Struct(
        "offset" / ct.Int32ul, "count" / ct.Int32ul))
    names_header_con.build_stream(dict(offset=names_info_offset, count=count), ostream)
    data_header_offset = 0x10
    digests_header_offset = 0x20
    names_info_con = ct.Aligned(16, ct.Int64ul[count])
    names_data_offset = names_info_offset + names_info_con.sizeof()
    ct.stream_seek(ostream, names_data_offset)
    offsets = []
    names_data_con = ct.Aligned(16, NamesData(offsets))
    names_data_con.build_stream(rpaths, ostream)
    data_info_offset = ct.stream_tell(ostream)
    ct.stream_seek(ostream, data_header_offset)
    data_header_con = ct.Aligned(16, ct.Struct(
        "offset" / ct.Int32ul, "count" / ct.Int32ul))
    data_header_con.build_stream(dict(offset=data_info_offset, count=count), ostream)
    ct.stream_seek(ostream, names_info_offset)
    names_info_con.build_stream(offsets, ostream)
    data_info_con = ct.Aligned(16, ct.Aligned(16, ct.Struct(
        "offset" / ct.Int32ul, "size" / ct.Int32ul))[count])
    if checked:
        digest_size = 20
        digests_data_con = ct.Aligned(16, ct.Bytes(digest_size)[count])
        digests_data_offset = data_info_offset + data_info_con.sizeof()
        data_offset = digests_data_offset + digests_data_con.sizeof()
        digests_data = []
    else:
        data_offset = data_info_offset + data_info_con.sizeof()

    ct.stream_seek(ostream, data_offset)
    data_info = []
    for rpath in rpaths:
        bs = dmap[rpath.as_posix()]
        size = len(bs)
        offset = ct.stream_tell(ostream)
        data_info.append(dict(offset=offset, size=size))
        if checked:
            digests_data.append(hashlib.sha1(bs).digest())
        ct.Aligned(16, ct.Bytes(size)).build_stream(bs, ostream)
    ct.stream_seek(ostream, data_info_offset)
    data_info_con.build_stream(data_info, ostream)
    if checked:
        ct.stream_seek(ostream, digests_data_offset)
        digests_data_con.build_stream(digests_data, ostream)
    if extended:
        if checked:
            begin, end = digests_data_offset, digests_data_offset + digest_size * count
        else:
            begin, end = 0, data_offset
        ct.stream_seek(ostream, digests_header_offset)
        digests_header_con = ct.Aligned(16, ct.Struct(
            "end" / ct.Int64ul, "begin" / ct.Int16ul))
        digests_header_con.build_stream(dict(end=end, begin=begin), ostream)
    ct.stream_seek(ostream, 0, 2)
    wanted = {p.as_posix(): hashlib.sha1(dmap[p.as_posix()]).hexdigest() for p in rpaths}
    return ostream.getvalue(), wanted


# ------------------------------------------------------------------ client-base 洁净包
# Mod 系统（backend/mod_loader.py）把 Mod/ 里的载具/武器生成为
#   gamedata/units/{tankmodels,ships,flightmodels}/mod_<模组id>_*.blk
#   gamedata/weapons/mod_<模组id>/*.blk
# 这些是**运行时覆盖成员**：每次启动由 tools/rebuild_mod_resources.py 用
# 「pinned base + 覆盖」重新生成进 client/aces.vromfs.bin。
# 它们绝不能出现在 data/client-base 的基准包里，否则每次重建都会把它们当原厂内容带回来。
_MOD_OVERLAY_MARK = "mod_"


def is_mod_overlay_member(rel):
    """该成员是否由 Mod 系统生成（路径里有以 `mod_` 开头的目录/文件名）。"""
    parts = str(rel or "").replace("\\", "/").lower().split("/")
    return any(p.startswith(_MOD_OVERLAY_MARK) for p in parts)


def overlay_members(container_path):
    """列出容器里属于 Mod 运行时覆盖的成员（保持原大小写）。"""
    with BinFile(container_path) as bp, VromfsFile(bp) as ap:
        return [str(i.path).replace("\\", "/") for i in ap.info_map.values()
                if is_mod_overlay_member(str(i.path))]


def make_stripped_container(src, dst, drop):
    """把 src 容器里 drop 集合命中的成员剔掉，写出一个新容器到 dst。

    用于：① 装机时把「client aces（含 Mod 覆盖）」转成**干净 base**；
          ② 一次性清理被污染的 client-base。
    返回 (剔除的成员列表, 新文件 sha256)。新容器会重新校验：成员集合与摘要必须与预期一致。
    """
    src, dst = Path(src), Path(dst)
    drop = {str(x).replace("\\", "/").lower() for x in (drop or ())}
    with BinFile(src) as bp, VromfsFile(bp) as ap:
        kept = []
        for info in ap.info_map.values():
            rel = str(info.path).replace("\\", "/")
            if rel.lower() not in drop:
                kept.append(rel)
        raw_bytes, wanted = fast_repack(ap, {}, extended=False, checked=False, drop=drop)
    raw = io.BytesIO(raw_bytes)
    dst.parent.mkdir(parents=True, exist_ok=True)
    with dst.open("wb") as f:
        BinFile.pack_into(raw, f, PlatformType.PC, VERSION, True, True, len(raw_bytes))
        with src.open("rb") as tr:          # 末尾 256 字节原样追加（少了游戏不认）
            tr.seek(-256, 2)
            f.write(tr.read(256))
    # 自检：成员集合 + 每个成员 sha1 都要对得上
    with BinFile(dst) as bp, VromfsFile(bp) as ap:
        actual = {}
        for info in ap.info_map.values():
            rp = Path(str(info.path))
            buf = io.BytesIO()
            ap.unpack_into(rp, buf)
            actual[rp.as_posix()] = hashlib.sha1(buf.getvalue()).hexdigest()
    if actual != wanted:
        diff = [k for k in set(actual) | set(wanted) if actual.get(k) != wanted.get(k)]
        raise RuntimeError(f"剔除成员后摘要不一致，拒绝使用：{diff[:8]}")
    removed = sorted(drop)
    return removed, _sha256_file(dst)


def clean_container_to(src, dst, mode="mod"):
    """按用途生成"该有的成员"的容器：
      * mode="mod"  → 去掉 Mod 运行时覆盖成员（client-base 用）
      * mode="test" → 去掉 selftest 测试成员（client / base 都该去掉）
      * mode="base" → 两者都去掉
    """
    src = Path(src)
    with BinFile(src) as bp, VromfsFile(bp) as ap:
        names = [str(i.path).replace("\\", "/") for i in ap.info_map.values()]
    drop = set()
    for rel in names:
        low = rel.lower()
        if mode in ("mod", "base") and is_mod_overlay_member(rel):
            drop.add(low)
        if mode in ("test", "base") and "selftest" in low.rsplit("/", 1)[-1]:
            drop.add(low)
    if not drop:
        # 没有要剔的：不做无意义重打包（保持字节一致）
        if src.resolve() != Path(dst).resolve():
            Path(dst).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
        return [], _sha256_file(dst)
    return make_stripped_container(src, dst, drop)


def txt(tree):
    from blk import serialize_text
    sio = io.StringIO()
    serialize_text(tree, sio)
    return sio.getvalue()


# ------------------------------------------------------------------ Excel 导出
def build_xlsx(sheets):
    """生成最小 .xlsx（zip + inline-string XML，纯标准库，不依赖 openpyxl）。

    sheets = [(title, [ [cell, ...], ... ])]，每 sheet 第一行当表头加粗。
    数字(int/float)写成数值单元格，其余写成字符串。
    """
    from xml.sax.saxutils import escape

    def col_name(i):
        s = ""
        while i >= 0:
            s = chr(ord('A') + i % 26) + s
            i = i // 26 - 1
        return s

    def cell_xml(v, ri, ci):
        ref = f"{col_name(ci)}{ri + 1}"
        if isinstance(v, bool):
            v = "是" if v else "否"
        if isinstance(v, (int, float)):
            return f'<c r="{ref}"><v>{v}</v></c>'
        txt_ = escape(str(v if v is not None else ""))
        return f'<c r="{ref}" t="inlineStr"><is><t>{txt_}</t></is></c>'

    def row_xml(ri, row, bold):
        cells = "".join(cell_xml(c, ri, ci) for ci, c in enumerate(row))
        st = ' s="1"' if bold else ""
        return f'<row r="{ri + 1}"{st}>{cells}</row>'

    sheets_xml = []
    content_overrides = []
    rel_entries = []
    for si, (title, rows) in enumerate(sheets):
        body = "".join(row_xml(ri, r, ri == 0) for ri, r in enumerate(rows))
        sheets_xml.append(
            f'<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            f'<sheetData>{body}</sheetData></worksheet>')
        content_overrides.append(
            f'<Override PartName="/xl/worksheets/sheet{si + 1}.xml" '
            f'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>')
        rel_entries.append(
            f'<Relationship Id="rId{si + 1}" '
            f'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
            f'Target="worksheets/sheet{si + 1}.xml"/>')

    def sheet_entries():
        return "".join(
            f'<sheet name="{escape(str(t))}" sheetId="{i + 1}" r:id="rId{i + 1}"/>'
            for i, (t, _) in enumerate(sheets))

    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
        + "".join(content_overrides) + '</Types>')
    root_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
        '</Relationships>')
    workbook = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<sheets>' + sheet_entries() + '</sheets></workbook>')
    workbook_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        + "".join(rel_entries) + '</Relationships>')
    styles = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<fonts><font><sz val="11"/><name val="Calibri"/></font>'
        '<font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
        '<fills><fill><patternFill patternType="none"/></fill>'
        '<fill><patternFill patternType="gray125"/></fill></fills>'
        '<borders><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
        '<cellStyleXfs count="1"><xf/></cellStyleXfs>'
        '<cellXfs count="2"><xf/><xf fontId="1" applyFont="1"/></cellXfs>'
        '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
        '</styleSheet>')

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", content_types)
        z.writestr("_rels/.rels", root_rels)
        z.writestr("xl/workbook.xml", workbook)
        z.writestr("xl/_rels/workbook.xml.rels", workbook_rels)
        z.writestr("xl/styles.xml", styles)
        for i, x in enumerate(sheets_xml):
            z.writestr(f"xl/worksheets/sheet{i + 1}.xml", x)
    return buf.getvalue()


# ------------------------------------------------------------------ 字段读写
def first(node, key):
    """blk 节点的值统一是列表，这里取第一个元素。"""
    if not isinstance(node, dict):
        return None
    v = node.get(Name.of(key))
    if v is None:
        return None
    return v[0] if isinstance(v, (list, tuple)) else v


def all_of(node, key):
    """取重名键的全部元素（Weapon×N / bullet×N / segment×5）。"""
    if not isinstance(node, dict):
        return []
    v = node.get(Name.of(key))
    if v is None:
        return []
    return list(v) if isinstance(v, (list, tuple)) else [v]


def mk_section(obj=None):
    """普通 dict → DictSection（blk 块），递归转换嵌套 dict/列表里的 dict。

    fix272：`serialize_fat` 只把 `Section`（DictSection）当块、把 `Parameter` 当叶子；
    普通 Python dict/裸 bool 会被**静默丢弃**（内存回读正常，打包后整个块消失 →
    往返校验失败 / 游戏读不到）。所有「新建块」都必须用它。
    """
    if isinstance(obj, DictSection):
        return obj
    sec = DictSection()
    for k, v in (obj or {}).items():
        key = k if isinstance(k, Name) else Name.of(str(k))
        if isinstance(v, dict):
            sec[key] = [mk_section(v)]
        elif isinstance(v, (list, tuple)):
            items = []
            for x in v:
                if isinstance(x, dict):
                    items.append(mk_section(x))
                elif isinstance(x, Parameter):
                    items.append(x)
                elif isinstance(x, bool):
                    items.append(Bool(int(x)))
                elif isinstance(x, str):
                    items.append(Str(x))
                elif isinstance(x, int):
                    items.append(Int(x))
                elif isinstance(x, float):
                    items.append(Float(x))
                else:
                    items.append(x)
            sec[key] = items
        elif isinstance(v, Parameter):
            sec[key] = [v]
        elif isinstance(v, bool):
            sec[key] = [Bool(int(v))]
        elif isinstance(v, str):
            sec[key] = [Str(v)]
        elif isinstance(v, int):
            sec[key] = [Int(v)]
        elif isinstance(v, float):
            sec[key] = [Float(v)]
        else:
            sec[key] = [v]
    return sec


def gv(node, key):
    v = first(node, key)
    return getattr(v, "value", v)


def gvt(node, key):
    """取文本字段（Name/Str 都会转成 str）。"""
    v = first(node, key)
    v = getattr(v, "value", v)
    return None if v is None else str(v)


def set_float(node, key, value):
    """原地写浮点字段（不存在则新增一个标量叶子，安全）。"""
    node[Name.of(key)] = [Float(float(value))]


def set_int(node, key, value):
    node[Name.of(key)] = [Int(int(value))]


def set_str(node, key, value):
    node[Name.of(key)] = [Str(str(value))]


def set_bool(node, key, value):
    node[Name.of(key)] = [Bool(bool(value))]


def set_vec2(node, key, x, y):
    """写 p2 字段。必须沿用原类型（Float2 / Int2），否则编码错。"""
    cur = first(node, key)
    cls = type(cur) if isinstance(cur, tuple) and hasattr(cur, "of") else Float2
    try:
        node[Name.of(key)] = [cls.of((float(x), float(y)))]
    except Exception:
        node[Name.of(key)] = [Float2.of((float(x), float(y)))]


def vec2_list(v):
    """把 p2 读成 [x, y]（给 JSON 用）。"""
    if isinstance(v, (tuple, list)):
        return [num_plain(x) for x in v]
    v = getattr(v, "value", v)
    if isinstance(v, (tuple, list)):
        return [num_plain(x) for x in v]
    return None


def num_plain(x):
    x = getattr(x, "value", x)
    if isinstance(x, bool):
        return bool(x)
    if isinstance(x, str):
        return str(x)
    if isinstance(x, float):
        return round(x, 6)
    if isinstance(x, int):
        return int(x)
    return x


# ------------------------------------------------------------------ 包（容器）
class ContainerAclError(PermissionError):
    """归档文件当前用户读不了（ACL/权限问题）。带 path + user，供 API 返回 503 acl_denied。"""
    def __init__(self, path, exc=None):
        import os as _os
        user = (_os.environ.get("USERDOMAIN", "") + "\\" + _os.environ.get("USERNAME", "")).strip("\\")
        self.path = str(path)
        self.user = user or "?"
        self.original = repr(exc) if exc is not None else ""
        super().__init__("无法读取归档 %s（当前用户 %s）：权限被拒绝；请点「修复权限」或授予当前用户读写"
                         % (self.path, self.user))


def _read_container_bytes(container):
    """把整个 .vromfs.bin 一次性读进内存并立刻释放文件句柄。
    这样工具不锁 aces.vromfs.bin，游戏启动重建时随时 os.replace，不用手动关工具。"""
    try:
        with open(container, 'rb') as f:
            return f.read()
    except PermissionError as exc:
        raise ContainerAclError(container, exc) from exc


class Package:
    """一个 .vromfs.bin 容器：**只打开、按需读成员**（不整包解包，启动秒开）。

    读某个成员 = 直接从归档里取出该成员解压 → 解码 blk；结果进缓存。
    编辑过的树留在 `self.edited`，装机时才整包解包、覆盖、重打包。
    """

    def __init__(self, key, container, cache=192):
        self.key = key
        self.container = Path(container)
        self.cache = cache
        self.packed = None
        self.arch = None
        self._mem = None
        self._paths = None
        self._lower = None
        self._trees = {}
        self.edited = {}
        # 要**从容器里剔除**的成员（安装过的文件被删除时必须记这里，否则重打包时又抄回来）
        self.dropped = set()
        # 最近一次 open() 时容器里已有的成员（小写路径）→ 用来判断"删除的是已装盘成员"还是"撤销还没装盘的 put_new"
        self._orig = set()
        self.lock = threading.RLock()

    # ---- 生命周期
    def open(self):
        with self.lock:
            if self.arch is not None:
                return self
            # 整包读进内存（约 20MB），立刻关掉磁盘句柄 → 不锁文件，游戏能随时重建
            self._mem = io.BytesIO(_read_container_bytes(self.container))
            self.packed = BinFile(self._mem)
            self.arch = VromfsFile(self.packed)
            self._paths = [str(i.path).replace("\\", "/") for i in self.arch.info_map.values()]
            self._lower = {}
            for p in self._paths:
                self._lower.setdefault(p.lower(), p)
            # 每次重新打开容器都刷新基线：装机后新容器里的成员才算"已装盘"
            self._orig = {p.lower() for p in self._paths}
        return self

    def close(self):
        with self.lock:
            try:
                if self.arch is not None:
                    self.arch.close()
            except Exception:
                pass
            try:
                if self.packed is not None:
                    self.packed.close()
            except Exception:
                pass
            try:
                if self._mem is not None:
                    self._mem.close()
            except Exception:
                pass
            self.arch = self.packed = None
            self._mem = None

    def __enter__(self):
        return self.open()

    def __exit__(self, *a):
        self.close()

    # ---- 路径
    def paths(self):
        self.open()
        return self._paths

    def find(self, rel):
        """**精确**解析成员路径：只做大小写不敏感匹配，不做任何路径猜测。

        调用方要判断"这个成员到底在不在包里"时用它；需要容错回退时才用 resolve()。
        """
        self.open()
        rel = str(rel).replace("\\", "/").lstrip("/")
        if rel in self._paths:
            return rel
        return self._lower.get(rel.lower())

    def resolve(self, rel):
        """大小写不敏感地解析成员路径（aces 里 `groundModels_weapons` 与
        磁盘上的 `groundmodels_weapons` 就是大小写不同的）。

        额外容忍 2.61 构建里飞行模型的两种放法：老逻辑拼死的
        `gamedata/flightmodels/fm/<unit>.blk` 不存在时，回退到
        `gamedata/flightmodels/<unit>.blk`（本构建有 517 架只有根目录那份）。
        **真正定位飞机气动模型请用 server.Store.air_fm_rel()**——权威来源是
        unit blk 的 fmFile 字段（unit id 与 fm 文件名不一定一致）。
        """
        hit = self.find(rel)
        if hit:
            return hit
        rel = str(rel).replace("\\", "/").lstrip("/")
        low = rel.lower()
        prefix = "gamedata/flightmodels/fm/"
        if low.startswith(prefix) and low.endswith(".blk"):
            return self.find("gamedata/flightmodels/" + rel[len(prefix):])
        return None

    # ---- 读
    def raw(self, rel):
        self.open()
        act = self.resolve(rel)
        if act is None:
            raise FileNotFoundError(f"{self.key}:{rel} 不在包里")
        with self.lock:
            return self.arch.unpack_into(Path(act), io.BytesIO()).getvalue()

    def member_bytes(self, rel):
        """读成员的当前字节：**已编辑过就返回内存里的版本**（不会被归档旧值覆盖）。"""
        act = self.resolve(rel)
        if act is None:
            raise FileNotFoundError(f"{self.key}:{rel} 不在包里")
        cur = self.edited.get(act)
        if isinstance(cur, (bytes, bytearray)):
            return bytes(cur)
        if isinstance(cur, str):
            return cur.encode("utf-8")
        return self.raw(act)

    def load(self, rel):
        """读成 blk 树（带缓存；编辑过的成员永远留在缓存里）。"""
        act = self.resolve(rel)
        if act is None:
            raise FileNotFoundError(f"{self.key}:{rel} 不在包里")
        if act in self._trees:
            return self._trees[act]
        with self.lock:
            t = dec(self.raw(act), self.arch)
            if len(self._trees) >= self.cache:
                for k in [k for k in self._trees if k not in self.edited][:64]:
                    self._trees.pop(k, None)
            self._trees[act] = t
        return t

    # ---- 写（只进内存，装机时才落盘）
    def put(self, rel, tree):
        act = self.resolve(rel)
        if act is None:
            raise FileNotFoundError(f"{self.key}:{rel} 不在包里")
        with self.lock:
            self._trees[act] = tree
            self.edited[act] = tree
            self.dropped.discard(act.lower())

    def put_new(self, rel, tree):
        """登记一个**新的**成员（归档里还没有）。装机时整包解包后写入新文件再打包。

        rel 用正斜杠、不带前导斜杠（与 paths() 一致）。返回登记后的键。
        同时登记进 _paths/_lower，这样 resolve()/load()/paths() 立刻能看到这个新成员
        （子弹药变体、复制武器等都靠它，否则内存里的新文件无法被解析/列出）。
        """
        rel = str(rel).replace("\\", "/").lstrip("/").lower()
        # 存档路径必须全小写：游戏查找时会把请求路径归一化成小写再精确匹配，
        # 原厂成员几乎全小写。新成员若带大写，引擎报 "no file on filePath ... skipping
        # blk load"，表现就是「挂载条目可见但里面是空槽 / 改了不生效」。
        self.open()
        with self.lock:
            self._trees[rel] = tree
            self.edited[rel] = tree
            self.dropped.discard(rel.lower())
            if rel not in self._paths:
                self._paths.append(rel)
            self._lower.setdefault(rel.lower(), rel)
        return rel

    def remove_new(self, rel):
        """删除一个成员（工具新增武器的 `*_user.blk`、子弹药变体、预设文件等）。

        两种情况：
        * **还没装盘**（只由 put_new 登记在内存里）→ 只从 _trees/edited/_paths/_lower 移除；
        * **已经装盘**（上次装机写进容器了）→ 额外记进 `self.dropped`，重打包时从容器里剔除，
          否则 `fast_repack` 会照原容器把成员抄回来（用户看到的现象：「删了重启又回来」）。

        注意：原厂（从未被工具写过）的成员不要走这里——那会把游戏原文件删掉。
        """
        rel = str(rel).replace("\\", "/").lstrip("/")
        self.open()
        low = rel.lower()
        with self.lock:
            act = self._lower.get(low) or rel
            installed = low in self._orig
            self._trees.pop(act, None)
            self.edited.pop(act, None)
            if act in self._paths:
                self._paths.remove(act)
            self._lower.pop(low, None)
            if installed:
                self.dropped.add(act.lower())
                self._orig.discard(low)
        return rel

    def drop(self, rel):
        """直接登记「把这个成员从容器里删掉」（已装盘成员专用，原厂成员禁止使用）。"""
        rel = str(rel).replace("\\", "/").lstrip("/")
        self.open()
        with self.lock:
            low = rel.lower()
            act = self._lower.get(low) or rel
            if low not in self._orig and low not in self._lower:
                return False
            self._trees.pop(act, None)
            self.edited.pop(act, None)
            if act in self._paths:
                self._paths.remove(act)
            self._lower.pop(low, None)
            self.dropped.add(act.lower())
            self._orig.discard(low)
        return True

    def dirty(self):
        """待写入的成员：编辑过的 + 要剔除的（纯删除也算改动，否则前端计数为 0）。"""
        return sorted(set(self.edited) | set(self.dropped))

    # ---- 整包解包（装机用；约 20~30 秒）
    def unpack_all(self, tree):
        tree.mkdir(parents=True, exist_ok=True)
        with self.lock:
            for _ in self.arch.unpack_iter(path=tree):
                pass
        return tree


def edits_none(*pkgs):
    return not any(p.edited for p in pkgs)


# ------------------------------------------------------------------ 装机
def _set_manifest(manifest, dotted, value):
    """写清单字段，去掉大小写重复键（否则 ConvertFrom-Json 会崩）。"""
    if "." in dotted:
        head, tail = dotted.split(".", 1)
        sub = manifest.setdefault(head, {})
        for k in [k for k in sub if k.lower() == tail.lower() and k != tail]:
            sub.pop(k, None)
        sub[tail] = value
    else:
        for k in [k for k in manifest if k.lower() == dotted.lower() and k != dotted]:
            manifest.pop(k, None)
        manifest[dotted] = value


def proc_running(image):
    """tasklist 判断进程是否在跑（aces.exe 运行时会锁住 aces.vromfs.bin）。

    注意：**必须显式指定 encoding/errors**。tasklist 在中文/俄文 Windows 上输出的是
    本地代码页（GBK/CP1251）字节，`text=True` 会按 UTF-8 解码 → 读取线程抛
    UnicodeDecodeError，stderr 直接丢失（排障盲区）。
    """
    try:
        out = subprocess.run(f'tasklist /FI "IMAGENAME eq {image}" /FO CSV /NH',
                             shell=True, capture_output=True, timeout=20,
                             encoding="utf-8", errors="replace").stdout or ""
    except Exception:
        return None
    low = out.lower()
    if "no tasks" in low or "没有运行" in out or "信息:" in low:
        return False
    return f'"{image.lower()}"' in low or image.lower() in low


# fix336（3.6/3.7）：预检/回滚统一进程名单（官方 aces + 离线启动器/游戏 + launcher）。
# paths.check_game_running 也用同一组名字（大小写不敏感）。
GAME_RUNNING_IMAGES = ("aces.exe", "aces_x64.exe", "WarThunderOffline.exe", "launcher.exe")


def _running_game_images():
    """当前在跑的游戏/启动器进程名列表（查询失败/未知不算在跑）。"""
    out = []
    for _img in GAME_RUNNING_IMAGES:
        try:
            if proc_running(_img) is True:
                out.append(_img)
        except Exception:
            pass
    return out


def _exclusive_open_probe(path):
    """尝试以「独占（不共享）」方式打开文件：True=被其他句柄占用，False=可独占打开，None=未知。

    只在 Windows 用 CreateFileW(dwShareMode=0)；用 GENERIC_READ 不需要写权限
    （ACL 只读也能测），任何已有句柄（含游戏/其他工具/资源管理器预览）都会让独占打开失败。
    """
    if os.name != "nt":
        return None
    try:
        import ctypes
        from ctypes import wintypes
        _k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        _k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                     ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
        _k32.CreateFileW.restype = ctypes.c_void_p
        _k32.CloseHandle.argtypes = [ctypes.c_void_p]
        _k32.CloseHandle.restype = wintypes.BOOL
        GENERIC_READ = 0x80000000
        OPEN_EXISTING = 3
        FILE_ATTRIBUTE_NORMAL = 0x80
        INVALID = ctypes.c_void_p(-1).value
        _h = _k32.CreateFileW(str(path), GENERIC_READ, 0, None, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, None)
        if _h in (None, INVALID):
            _err = ctypes.get_last_error()
            if _err in (32, 33):        # ERROR_SHARING_VIOLATION / ERROR_LOCK_VIOLATION
                return True
            return None
        _k32.CloseHandle(_h)
        return False
    except Exception:
        return None


def python_running():
    """还有几个别的 python 进程（别的脚本会删共享 work 目录 → build 中途 FileNotFoundError）。"""
    try:
        out = subprocess.run('tasklist /FI "IMAGENAME eq python.exe" /FO CSV /NH',
                             shell=True, capture_output=True, timeout=20,
                             encoding="utf-8", errors="replace").stdout or ""
    except Exception:
        return 0
    n = sum(1 for ln in out.splitlines() if ln.lower().startswith('"python.exe"'))
    return max(0, n - 1)


# ------------------------------------------------------------------ 完整性输出解析
# Check-ClientIntegrity.ps1 的校验项（清单键 → 脚本里打印的路径）。
# 逐项解析而不是数 "[OK]" 的个数：脚本对空键会 continue、缺 resourceBuild 会整段跳过，
# 数个数时这些"没校验"的情况会变成 0 项 OK / 0 项异常，被误判成"未全绿"甚至"全绿"。
INTEGRITY_ITEMS = (
    ("patchedSHA256", "client\\win64\\aces.exe"),
    ("cefHelperSHA256", "client\\win64\\cefprocess.exe"),
    ("guiSHA256", "client\\gui.vromfs.bin"),
    ("acesSHA256", "client\\aces.vromfs.bin"),
    ("gameSHA256", "client\\game.vromfs.bin"),
    ("charSHA256", "client\\char.vromfs.bin"),
)
BASE_ACES_LABEL = "基础 aces (client-base)"
# 内置 SHA-256 校验比 PS1 多查一项 langSHA256：本工具会改 lang 包，必须校验它，
# 否则 lang 写坏了也会报"全绿"。它只出现在内置校验的输出里（PS1 不查），
# parse_integrity_log 把"超出预期之外的 [OK]"算作加分项而不是异常。
NATIVE_EXTRA_ITEMS = (
    ("langSHA256", "client\\lang.vromfs.bin"),
)


def _sha256_file(path, chunk=1 << 20):
    """分块算文件 SHA-256（升到 GB 级也不会一次吃满内存）。"""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def native_integrity_text(manifest=None):
    """**内置** SHA-256 完整性校验（不依赖 PowerShell、不依赖游戏自带的脚本）。

    WOP 0.9.5+ 的发布包里**没有** Check-ClientIntegrity.ps1（游戏启动器用自己的校验），
    脚本不存在时旧代码直接调 powershell -File → 报错 → [OK] 计数 0 → 把本来装好的
    客户端误判成"完整性校验未全绿"，还提示"可用备份回滚"，害玩家回滚掉正确安装。

    输出格式与 Check-ClientIntegrity.ps1 完全一致（[OK]/[不符]/[缺失]），
    所以 parse_integrity_log() 原样解析；返回值是文本，调用方决定落不落日志。
    """
    m = manifest if isinstance(manifest, dict) else _manifest()
    if not m:
        return ("[缺失] data/client-build.json\n"
                "完整性校验：通过 0 项，异常 1 项（内置 Python 校验）\n")
    lines = []
    ok = bad = 0
    for key, label in INTEGRITY_ITEMS + NATIVE_EXTRA_ITEMS:
        expect = str(m.get(key) or "").strip()
        if not expect:
            lines.append("[跳过] %s（清单无此哈希）" % label)
            continue
        path = GAME / label.replace("\\", "/")
        if not path.is_file():
            lines.append("[缺失] %s" % label)
            bad += 1
            continue
        try:
            actual = _sha256_file(path)
        except Exception as e:
            lines.append("[不符] %s 读取失败：%r" % (label, e))
            bad += 1
            continue
        if actual.lower() == expect.lower():
            lines.append("[OK] %s sha256=%s" % (label, actual))
            ok += 1
        else:
            lines.append("[不符] %s 期望=%s 实际=%s"
                         % (label, expect.lower(), actual))
            bad += 1
    # 基础 aces（client-base）：与 PS1 一致，清单有哈希且文件存在才校验
    rb = m.get("resourceBuild") or {}
    base_hash = str((rb or {}).get("baseAcesSHA256") or "").strip() if isinstance(rb, dict) else ""
    base_rel = str((rb or {}).get("baseAcesArchive") or "").strip() if isinstance(rb, dict) else ""
    if base_hash:
        if not base_rel:
            base_rel = "data/client-base/%s/aces.vromfs.bin" % (
                str(m.get("clientVersion") or "").strip() or "2.61.0.11")
        bp = GAME / base_rel
        if bp.is_file():
            try:
                actual = _sha256_file(bp)
            except Exception as e:
                lines.append("[不符] %s 读取失败：%r" % (BASE_ACES_LABEL, e))
                bad += 1
            else:
                if actual.lower() == base_hash.lower():
                    lines.append("[OK] %s sha256=%s" % (BASE_ACES_LABEL, actual))
                    ok += 1
                else:
                    lines.append("[不符] %s 期望=%s 实际=%s"
                                 % (BASE_ACES_LABEL, base_hash.lower(), actual))
                    bad += 1
    lines.append("完整性校验：通过 %d 项，异常 %d 项（内置 Python SHA-256 校验，"
                 "无需 Check-ClientIntegrity.ps1）" % (ok, bad))
    return "\n".join(lines) + "\n"


def _integ_label(raw):
    """把脚本输出里的一项名字归一化成固定标签。

    兼容三种写法（不同版本客户端自带的 Check-ClientIntegrity.ps1 输出格式不同）：
      * 老版（本机 0.9.5 自带）：`[OK]   client\\win64\\aces.exe`、`[OK]   基础 aces (client-base)`
      * 玩家改好的参考脚本 / 内置校验：`[OK] client/gui.vromfs.bin sha256=…`
      * 路径版基础 aces：`[OK] data/client-base/2.61.0.11/aces.vromfs.bin sha256=…`
        —— 这种**不带「基础 aces」文字**，必须按路径认出来，否则会被当成
        "应校验但输出里整行都没有"，把装好的客户端误判成失败（v3.5.7 的玩家报告）。
    """
    raw = str(raw or "").strip()
    if "基础 aces" in raw:              # 老脚本：[不符] 基础 aces: F:\…\aces.vromfs.bin
        return BASE_ACES_LABEL
    # 去掉行尾的 sha256=… / 期望=… / 实际=… / （清单无此哈希）
    s = re.split(r"\s+(?:sha256=|期望=|实际=)", raw, 1)[0]
    s = re.sub(r"\s*[（(][^）)]*[）)]\s*$", "", s)
    low = s.strip().replace("/", "\\").lower()
    if low.endswith("aces.vromfs.bin") and "client-base" in low:
        return BASE_ACES_LABEL            # data\client-base\…\aces.vromfs.bin
    for _key, label in INTEGRITY_ITEMS + NATIVE_EXTRA_ITEMS:
        ll = label.lower()
        if low == ll or low.endswith("\\" + ll):
            return label
    tail = low.rsplit("\\", 1)[-1]
    if tail == "aces.vromfs.bin":         # 光一个文件名分不清 client / base，别乱认
        return low
    hits = [label for _k, label in INTEGRITY_ITEMS + NATIVE_EXTRA_ITEMS
            if label.lower().rsplit("\\", 1)[-1] == tail]
    return hits[0] if len(hits) == 1 else low


def expected_integrity_items(manifest=None):
    """按清单算出「这一次应该校验几项」。清单里为空/缺失的键脚本会 continue 跳过，
    所以"该校验但没校验"必须能算出来，不能靠数 [OK] 的个数。"""
    m = manifest if isinstance(manifest, dict) else _manifest()
    want = []
    for key, label in INTEGRITY_ITEMS:
        if str(m.get(key) or "").strip():
            want.append(label)
    rb = m.get("resourceBuild") or {}
    if isinstance(rb, dict) and str(rb.get("baseAcesSHA256") or "").strip():
        rel = str(rb.get("baseAcesArchive") or "").strip()
        # 脚本同样要求 base 文件存在才校验（Test-Path）
        if rel and (GAME / rel).is_file():
            want.append(BASE_ACES_LABEL)
    return want


def _unchecked_items(manifest):
    """清单缺键 → PS1 会 continue / 整段跳过，这些项根本不会被校验。"""
    m = manifest if isinstance(manifest, dict) else _manifest()
    out = []
    for key, label in INTEGRITY_ITEMS:
        if not str(m.get(key) or "").strip():
            out.append(label)
    rb = m.get("resourceBuild") or {}
    if not isinstance(rb, dict) or not str(rb.get("baseAcesSHA256") or "").strip():
        out.append(BASE_ACES_LABEL)
    elif not str(rb.get("baseAcesArchive") or "").strip():
        # 有哈希没路径：脚本会 Join-Path 成根目录去 Get-FileHash，直接崩
        out.append(BASE_ACES_LABEL)
    return out


def parse_integrity_log(text, manifest=None):
    """逐项解析 Check-ClientIntegrity.ps1 / 内置校验的输出。

    返回 {ok, ok_lines, ok_all, bad_lines, expected, ok_items, mismatch, missing,
          unchecked, absent, skipped_by_script, extra}：
      * mismatch  = 脚本标 [不符] 的项（哈希不符 → 真问题）
      * missing   = 脚本标 [缺失] 的项
      * unchecked = 清单缺键、脚本根本没校验的项（不能算通过）
      * absent    = 应该校验、但输出里整行都没有的项（脚本提前崩/版本不同 → 输出缺项）
      * skipped_by_script = 脚本自己打了 [跳过]（清单无此哈希）的项，不算失败
      * extra     = 脚本多校验的项（内置校验多查 langSHA256 等），只作参考
    """
    items, skipped_by_script = {}, []
    for line in str(text or "").splitlines():
        m = re.search(r"\[(OK|不符|缺失|跳过)\]\s*(.+?)\s*$", line)
        if not m:
            continue
        state, label = m.group(1), _integ_label(m.group(2))
        if state == "跳过":
            skipped_by_script.append(label)
            continue
        # 同一项若同时出现 OK 和 不符，以「不符」为准（宁可误报，不可漏报）
        if items.get(label) in (None, "OK"):
            items[label] = state
    m = manifest if isinstance(manifest, dict) else _manifest()
    want = expected_integrity_items(m)
    ok_items = sorted(k for k, v in items.items() if v == "OK")
    mismatch = sorted(k for k, v in items.items() if v == "不符")
    missing = sorted(k for k, v in items.items() if v == "缺失")
    ok_required = [w for w in want if items.get(w) == "OK"]
    absent = [w for w in want if w not in items]
    # 清单缺键 + 脚本没给任何交代 = 未校验；脚本自己打了 [跳过] 的，按"脚本主动跳过"算，不算失败
    unchecked = [l for l in _unchecked_items(m)
                 if l not in items and l not in skipped_by_script]
    # 超出"应校验"范围的 [OK]（内置校验多查的 langSHA256 等）算加分项，不算异常：
    # 校验了更多文件且全对，当然比少校验更绿。**但不能把它算进 expected**，
    # 否则 7 个必备项 + 1 个额外项全 OK 会显示成 "8/9"，看着像少了什么。
    extra = [k for k in ok_items if k not in want]
    res = {"ok_lines": len(ok_required), "ok_all": len(ok_items),
           "bad_lines": len(mismatch) + len(missing), "expected": len(want),
           "required": len(want), "ok_items": ok_items, "mismatch": mismatch,
           "missing": missing, "unchecked": unchecked, "absent": absent,
           "skipped_by_script": skipped_by_script, "extra": extra}
    res["skipped"] = unchecked + absent          # 兼容旧字段名
    res["ok"] = (not mismatch and not missing and not unchecked and not absent
                 and len(want) > 0 and not (set(want) - set(ok_items)))
    return res


# 校验输出里"能直接定位"的行：不满足于"见 integrity.log"，把关键行贴到错误里
_INTEG_ERROR_HINTS = ("无法将", "不存在", "不是内部或外部命令", "PermissionDenied",
                      "ExecutionPolicy", "UnauthorizedAccess", "Exception",
                      "Traceback", "拒绝访问", "找不到")


def integrity_key_lines(res, limit=6, width=200):
    """从校验输出里挑几行关键内容（[不符]/[缺失] 优先，其次是脚本/PowerShell 报错行）。"""
    text = str((res or {}).get("text") or "")
    hits, fallback = [], []
    for line in text.splitlines():
        s = line.strip()
        if not s:
            continue
        if "[不符]" in s or "[缺失]" in s:
            hits.append(s)
        elif any(h in s for h in _INTEG_ERROR_HINTS):
            hits.append(s)
        elif not s.startswith("[OK]") and not s.startswith("[跳过]"):
            fallback.append(s)
    out = (hits or fallback[-3:])[:limit]
    return [s if len(s) <= width else s[:width] + "…" for s in out]


def integrity_error(res):
    """把解析结果翻成一句能直接定位的中文（给 UI / 日志）。

    关键：把「哈希不符/文件缺失」与「校验输出缺项」分开说清楚 —— 后者通常是
    游戏自带脚本的版本/输出格式不同，**不是装机写坏**，不能让玩家据此回滚正确安装。
    """
    res = res or {}
    parts = []
    if res.get("mismatch"):
        parts.append("哈希不符：" + "、".join(res["mismatch"]))
    if res.get("missing"):
        parts.append("文件缺失：" + "、".join(res["missing"]))
    if res.get("unchecked"):
        parts.append("未校验（清单缺键）：" + "、".join(res["unchecked"]))
    if not parts:
        msg = "计数不足（[OK] %s/%s）" % (res.get("ok_lines", 0),
                                          res.get("expected", 0))
        if res.get("absent"):
            msg += "；脚本输出缺项：" + "、".join(res["absent"])
        msg += "（这是校验脚本的版本/输出格式不同，不代表装机写坏）"
        parts.append(msg)
    msg = "完整性校验未通过：" + "；".join(parts)
    lines = integrity_key_lines(res)
    if lines:
        msg += "（integrity.log 关键行：" + " ｜ ".join(lines) + "）"
    return msg


class InstallCancelled(Exception):
    """fix339：装机在安全点被用户取消（job 取消 → Installer 在阶段边界抛此异常）。"""


class Installer:
    """把各容器的改动打回包 → digest 自检 → 备份 → 双写 → 清单 → 七项完整性。"""

    def __init__(self, packages, tag="webtool", progress=None, cancel_event=None, changes=None):
        self.packages = list(packages)
        self.tag = tag
        self.progress = progress or (lambda msg, **kw: None)
        self.cancel_event = cancel_event   # fix339：threading.Event；set 后在安全点取消并回滚
        self.changes = changes             # fix341：本次安装的 changes（写进备份 changes.json）
        self.report = {"ok": False, "steps": [], "sha": {}, "backup": None,
                       "integrity": None, "work": None, "error": None}

    def _check_cancel(self):
        ev = getattr(self, "cancel_event", None)
        if ev is not None and ev.is_set():
            raise InstallCancelled("用户取消安装")

    def _step(self, msg, **kw):
        self.report["steps"].append(msg)
        try:
            self.progress(msg, **kw)
        except Exception:
            pass

    # ---- 0) 预检：游戏没退、文件被占时直接拒绝，绝不半途失败
    def _preflight(self):
        running = _running_game_images()
        if running:
            raise RuntimeError("游戏/启动器还在运行：%s —— 完全退出游戏/启动器再安装"
                               "（运行中的游戏锁着 aces.vromfs.bin 等容器，写不进去）"
                               % "、".join(running))
        for pkg in self.packages:
            if not pkg.container.exists():
                raise RuntimeError(f"找不到容器 {pkg.container}")
        locked = []
        for pkg in self.packages:
            try:
                if _exclusive_open_probe(pkg.container) is True:
                    locked.append(pkg.container.name)
            except Exception:
                pass
        if locked:
            raise RuntimeError("容器文件被其他程序占用（独占打开失败）：%s —— 关闭占用它的程序后再安装"
                               % "、".join(locked))
        self._step("预检通过（游戏/启动器未运行，容器未被占用）")

    # 受完整性脚本校验、但本工具不会修改的文件（用户自己装的 MOD 可能改过它们）
    _UNTOUCHED_FILES = (("patchedSHA256", "client/win64/aces.exe"),
                        ("cefHelperSHA256", "client/win64/cefprocess.exe"),
                        ("guiSHA256", "client/gui.vromfs.bin"),
                        ("gameSHA256", "client/game.vromfs.bin"))

    def _adopt_untouched(self):
        """把用户现有的 MOD 状态「认下来」：对于工具不会改的文件，若实际哈希与清单不符，
        就按实际哈希更新清单——避免装机后七项完整性把别人的 MOD 误报成「损坏/未全绿」。"""
        m = _manifest()
        if not m:
            return []
        changed = []
        diffs = []
        for key, rel in self._UNTOUCHED_FILES:
            p = GAME / rel
            if not p.is_file():
                continue
            expect = str(m.get(key) or "").strip()
            if not expect:
                continue
            try:
                actual = hashlib.sha256(p.read_bytes()).hexdigest()
            except Exception:
                continue
            if actual.upper() != expect.upper():
                diffs.append({"rel": rel, "manifest": expect[:16], "actual": actual[:16]})
                _set_manifest(m, key, actual)
                changed.append(rel)
        if changed:
            tmp = MANIFEST.with_suffix(".tmp")
            tmp.write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, MANIFEST)
            # fix336（3.5）：不再静默——把差异写进 report，步骤日志明确标出「检测到未由本工具
            # 修改的文件与清单不一致」，装机自检再把它们列入 warnings（UI 会 toast/步骤里可见）。
            self.report["adoptUntouched"] = diffs
            self._step("⚠ 检测到未由本工具修改的文件与清单不一致（client-build.json；可能是其他 MOD/工具改过）："
                       + "、".join(diffs and ["%s（清单 %s… → 实际 %s…）" % (d["rel"], d["manifest"], d["actual"]) for d in diffs] or changed)
                       + " —— 已按当前实际文件更新清单；若这不是你期望的，请保留备份并回滚")
        return changed

    # ---- 1) 打包 + 摘要自检
    def _build(self, pkg, wd):
        out = wd / pkg.key / f"{pkg.key}.next"
        out.parent.mkdir(parents=True, exist_ok=True)
        # 关键：重新读磁盘上的容器，而不是 boot 时打开的旧句柄——
        # 其他插件若在工具运行期间改过该容器，旧句柄会丢掉它们的改动。
        pkg.close()
        pkg.open()
        # 内存重打包：从原容器按成员读字节（约 0.2s）+ edited 覆盖，
        # 不再 unpack_all 到 26343 个磁盘小文件再读回来（Windows 上光 IO 就要 2 分钟）。
        # 间歇性 .dict 成员解包失败（读内存流偶发抽风）：关掉重开重试一次，别让用户反复点。
        t0 = time.time()
        raw_bytes = wanted = None
        for attempt in (1, 2):
            try:
                # 持锁重打包，避免和并发的成员读取（轮询/读载具）在共享内存流上 seek/read 交错，
                # 导致 .dict 等成员间歇性解包失败。
                with pkg.lock:
                    raw_bytes, wanted = fast_repack(pkg.arch, pkg.edited, extended=False, checked=False,
                                                     drop=pkg.dropped)
                break
            except Exception as e:
                if attempt == 2:
                    raise
                pkg.close()
                pkg.open()
        size = len(raw_bytes)
        self._step(f"[{pkg.key}] 内存重打包 {size/1048576:.1f} MB（{time.time()-t0:.1f}s）")
        raw = io.BytesIO(raw_bytes)
        with out.open("wb") as f:
            BinFile.pack_into(raw, f, PlatformType.PC, VERSION, True, True, size)
            with pkg.container.open("rb") as tr:      # 末尾 256 字节原样追加（少了游戏不认）
                tr.seek(-256, 2)
                f.write(tr.read(256))
        # digest 自检：从新容器逐个成员读回算 sha1，对照源数据（内存，约 0.2s）
        # + P1-2 序列化往返校验：被编辑的 blk 成员「序列化→重新解析→逐路径比对」，
        #   不一致（典型：裸 {} 被静默丢弃）就**拒绝装机**并指出文件与路径。
        edited_trees = {str(k).lower(): (str(k), t) for k, t in pkg.edited.items()
                        if isinstance(t, dict)}
        rt_checked = 0
        with BinFile(out) as bp, VromfsFile(bp) as ap:
            actual = {}
            for info in ap.info_map.values():
                rp = Path(str(info.path))
                buf = io.BytesIO()
                ap.unpack_into(rp, buf)
                blob = buf.getvalue()
                key = rp.as_posix()
                actual[key] = hashlib.sha1(blob).hexdigest()
                hit = edited_trees.get(key.lower())
                if hit:
                    diffs = roundtrip_diffs(hit[1], blob)
                    if diffs:
                        show = "；".join("%s（内存 %r → 打包后 %r）" % d for d in diffs[:4])
                        raise RuntimeError(
                            "[%s] 序列化往返校验失败：%s 有 %d 处内容会在打包时丢失/改变"
                            "（例：%s）——已拒绝装机。请反馈该文件+字段。"
                            % (pkg.key, hit[0], len(diffs), show))
                    rt_checked += 1
        if rt_checked:
            self._step(f"[{pkg.key}] 序列化往返校验通过（{rt_checked} 个被编辑成员）")
        if actual != wanted:
            diff = [k for k in set(actual) | set(wanted) if actual.get(k) != wanted.get(k)]
            raise RuntimeError(f"[{pkg.key}] 摘要不一致，拒绝装机：{diff[:8]}")
        self._step(f"[{pkg.key}] digest 自检通过（{len(actual)} 个成员）")
        return out

    # ---- 2) 备份
    def _backup(self, pkgs):
        bak = GAME / f"work/_before-{self.tag}-{time.strftime('%Y%m%d-%H%M%S')}"
        bak.mkdir(parents=True, exist_ok=True)
        files_sha = {}
        for pkg in pkgs:
            shutil.copy2(pkg.container, bak / pkg.container.name)
            try:
                files_sha[pkg.container.name] = _sha256_file(bak / pkg.container.name)
            except Exception:
                pass
            if pkg.key == "aces" and BASE_ACES.is_file():
                # base 那份 aces 也存一份：装机失败时双写的那份要一起回滚
                try:
                    shutil.copy2(BASE_ACES, bak / "aces.base.vromfs.bin")
                except Exception as e:
                    raise RuntimeError(
                        f"读不了 base aces（权限）：{BASE_ACES}（{e}）"
                        f"——请以管理员运行「修复aces权限.cmd」后再装机") from e
        if MANIFEST.exists():
            shutil.copy2(MANIFEST, bak / "client-build.json")
            try:
                files_sha["client-build.json"] = _sha256_file(bak / "client-build.json")
            except Exception:
                pass
        # 备份自描述（P0-5 回滚前校验用）：版本 + 各文件 sha256。
        # 没有这份清单的老备份，回滚时会退回用备份里的 client-build.json 校验。
        try:
            meta = {"toolVersion": TOOL_VERSION, "tag": self.tag,
                    "clientVersion": str(_manifest().get("clientVersion") or ""),
                    "when": time.strftime("%Y-%m-%d %H:%M:%S"),
                    "game": str(GAME), "files": files_sha}
            (bak / "backup.json").write_text(
                json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass
        # fix341（5.3）：本次安装 changes 摘要 → 备份目录 changes.json
        try:
            if getattr(self, "changes", None) is not None:
                write_backup_changes(bak, self.changes, tag=self.tag)
        except Exception:
            pass
        self.report["backup"] = str(bak)
        self._step(f"已备份 → {bak}")
        # 备份保留策略（P1-3）：实测 261 个目录 / 3.3 GB 且无清理入口
        try:
            pr = prune_backups()
            if pr.get("removed"):
                self._step("清理旧备份 %d 份，释放 %.1f MB（保留 %d 份 / %d MB 上限）"
                           % (len(pr["removed"]), pr["freedBytes"] / 1048576.0,
                              pr["kept"], int(BACKUP_MAX_MB)))
        except Exception:
            pass
        return bak

    # ---- 3) 装机（事务：清单先落 .tmp → 容器逐个原子替换 → 全成功才换清单；失败回滚）
    def _stash(self, target, bak):
        """把 target 的「改前」内容存一份进备份目录（没有备份目录就现开一个），返回路径。"""
        target = Path(target)
        bak = Path(bak) if bak else (
            GAME / f"work/_before-{self.tag}-{time.strftime('%Y%m%d-%H%M%S')}")
        bak.mkdir(parents=True, exist_ok=True)
        try:
            rel = target.resolve().relative_to(Path(GAME).resolve()).as_posix()
        except Exception:
            rel = target.name
        saved = bak / (rel.replace("/", "__") + ".preinstall")
        if not saved.is_file() and target.is_file():
            shutil.copy2(target, saved)
            self._step(f"已暂存改前文件 → {saved.name}")
        return saved

    def _preinstall_copy(self, target, bak, name):
        """改前副本：优先复用 _backup 已经拷好的那份，没有再现场拷。"""
        if bak:
            p = Path(bak) / name
            if p.is_file():
                return p
        return self._stash(target, bak)

    def _stage_replace(self, target, src):
        """同目录临时文件 + os.replace：单次原子替换，不会留下「写了一半」的容器。
        （实现在模块级 stage_replace()，回滚 restore() 也走同一份。）"""
        stage_replace(target, src)

    def _rollback(self, undo):
        """按 undo（逆序）把已经换掉的容器还原成装机前内容，返回还原成功的文件名。"""
        done = []
        for target, saved in reversed(undo):
            try:
                self._stage_replace(target, saved)
                done.append(Path(target).name)
            except Exception as e:
                self._step(f"⚠ 回滚失败：{target}（{e!r}）；请用备份 {saved} 手工还原")
        return done

    def _install(self, pkgs, built, bak=None):
        """事务化装机。

        顺序：算好新清单落 `client-build.tmp`（先不替换）→ 逐个容器
        「暂存改前副本 → 同盘 .incoming + os.replace 原子替换」→ 全部成功后才
        `os.replace` 清单。任何一步失败（最典型的是 data/client-base 那份 aces
        权限不够写不进去）都用暂存副本把已换掉的容器回滚，绝不留
        「文件换了、清单没换」的半成品 —— 那正是完整性校验报 [不符] 的来源。
        """
        # 0) 先把新清单算好写到临时文件（此时还没碰任何客户端文件）
        sha = {}
        for pkg in pkgs:
            out = Path(built[pkg.key])
            if not out.is_file():
                raise RuntimeError(f"打包结果不存在：{out}")
            sha[pkg.key] = hashlib.sha256(out.read_bytes()).hexdigest()
        # client-base 的**真实语义**（task-10 查清）：它是「原厂 + 工具改动」的资源包，
        # 装机时必须双写——游戏每次启动用 pinned base + Mod/ 覆盖重建 client aces，
        # 基准包里**必须带着工具改动**，否则玩家的数值改动会在重建时被还原掉。
        # ⚠️ 因此 client-base **天然不是"原版基线"**（DEF-102 根因）：任何一次装机都会把
        #    编辑值写进去。真正的"原版"靠：① 每车快照 work/original-baseline/<ver>/<unit>.blk
        #    ② work/backups/aces-original.vromfs.bin（旧版本，按字段合并）。
        # 这里只剔除**Mod 运行时覆盖成员**（gamedata/.../mod_*、selftest_*）：
        #   * 否则副本被当原厂内容反复带回，还能进玩家的载具/武器列表；
        base_out, base_sha, base_dropped = None, None, []
        if "aces" in sha:
            out = Path(built["aces"])
            base_out = out.with_name(out.name + ".base")
            try:
                base_dropped, base_sha = clean_container_to(out, base_out, mode="base")
            except Exception as e:
                raise RuntimeError(
                    f"生成 client-base 洁净包失败（装机已中止，客户端未改动）：{e!r}") from e
            self.report["baseClean"] = {"dropped": len(base_dropped), "sha256": base_sha,
                                        "note": "client-base = 原厂 + 工具改动（游戏重建要用），"
                                                "不是原版基线；原版基线见 work/original-baseline"}
        m = _manifest()
        if "aces" in sha:
            # aces 双写 client/ 与 data/client-base/，两个文件内容不同，必须分别写各自的哈希：
            # client/  = 原厂 + 工具改动 + 当前 Mod 覆盖（acesSHA256）
            # client-base = 原厂 + 工具改动，去掉 Mod 覆盖/测试成员（baseAcesSHA256）
            _set_manifest(m, "acesSHA256", sha["aces"])
            _set_manifest(m, "resourceBuild.baseAcesSHA256", base_sha)
        if "char" in sha:
            _set_manifest(m, "charSHA256", sha["char"])
        if "lang" in sha:
            # 本工具会改 client/lang.vromfs.bin（补新弹种的键/译文），安装后必须同步
            # langSHA256 + langSize，否则内置完整性校验会拿旧哈希比新语言档，误报 [不符]。
            _set_manifest(m, "langSHA256", sha["lang"])
            _set_manifest(m, "langSize", Path(built["lang"]).stat().st_size)
        tmp = MANIFEST.with_suffix(".tmp")
        tmp.write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")
        if "aces" in sha:
            self._step("client-base 洁净包：剔除 %d 个 Mod 覆盖/测试成员"
                       "（base=%s… / client=%s…）"
                       % (len(base_dropped), str(base_sha)[:12], sha["aces"][:12]))

        # 1) 替换容器：每次替换前先有改前副本，替换成功才登记回滚
        undo = []
        try:
            for pkg in pkgs:
                self._check_cancel()               # fix339：每个容器替换前 = 安全点；取消 → 回滚已替换的
                out = Path(built[pkg.key])
                saved = self._preinstall_copy(pkg.container, bak, pkg.container.name)
                self._stage_replace(pkg.container, out)
                undo.append((pkg.container, saved))
                if pkg.key == "aces" and BASE_ACES.parent.exists():
                    saved_base = self._preinstall_copy(BASE_ACES, bak,
                                                       "aces.base.vromfs.bin")
                    try:
                        self._stage_replace(BASE_ACES, base_out)   # base 写洁净包
                    except Exception as e:
                        raise RuntimeError(
                            f"base aces 写不进去（权限）：{BASE_ACES}（{e}）") from e
                    undo.append((BASE_ACES, saved_base))
                    self._step("aces 双写：client/（原厂+工具改动+Mod 覆盖）与 "
                               "data/client-base/（洁净基准包），清单两个 SHA 已分别同步")
                    # 硬校验：client == 构建结果；base == 洁净包；base 里不得再有覆盖/测试成员
                    for _attempt in (1, 2):
                        h_client = _sha256_file(pkg.container)
                        h_base = _sha256_file(BASE_ACES)
                        if h_client == sha["aces"] and h_base == base_sha:
                            break
                        self._step("⚠ 双写校验不符（client=%s…/%s… base=%s…/%s…），重写（第 %d 次）"
                                   % (h_client[:12], sha["aces"][:12],
                                      h_base[:12], str(base_sha)[:12], _attempt))
                        self._stage_replace(pkg.container, out)
                        self._stage_replace(BASE_ACES, base_out)
                    else:
                        h_client = _sha256_file(pkg.container)
                        h_base = _sha256_file(BASE_ACES)
                        raise RuntimeError(
                            "aces 双写校验失败：client=%s… base=%s…（重写后仍不符，已拒绝装机）"
                            % (h_client[:12], h_base[:12]))
                    leftovers = overlay_members(BASE_ACES)
                    if leftovers:
                        raise RuntimeError(
                            "client-base 里仍残留 Mod 覆盖成员（已拒绝装机）：%s" % leftovers[:5])
                    self.report["dualWrite"] = "ok"
            # 2) 容器全部就位后才原子替换清单
            os.replace(tmp, MANIFEST)
        except BaseException as e:
            try:
                if tmp.is_file():
                    tmp.unlink()
            except OSError:
                pass
            if isinstance(e, InstallCancelled):
                self.report["cancelled"] = True
            restored = self._rollback(undo)
            self.report["rollback"] = {"restored": restored, "error": str(e)}
            if restored:
                self._step("已回滚到装机前状态：" + ", ".join(restored))
            else:
                self._step("未改动任何客户端文件（失败发生在第一次替换之前）")
            if len(restored) < len(undo):
                msg = "（部分回滚失败，见步骤日志/备份目录）"
            elif restored:
                msg = f"（已回滚 {len(restored)} 个文件，客户端与清单均保持装机前状态）"
            else:
                msg = "（未改动客户端文件，清单也未更新）"
            raise RuntimeError(f"{e}{msg}") from e
        self.report["sha"] = sha
        self._step("清单已更新：" + ", ".join(f"{k}={v[:12]}…" for k, v in sha.items()))

    # ---- 4) 完整性：先逐项解析 PS1 输出；脚本缺席/没产出时用内置 SHA-256
    def _run_integrity_script(self, log):
        """跑游戏目录里的 Check-ClientIntegrity.ps1，返回它的输出文本（读不到就空串）。

        P2-10：改用参数列表、不用 shell=True —— 游戏路径里带 `&` / `"` / 空格也不会断
        （旧写法 f-string + shell=True，路径含 `&` 时命令直接被截断）。
        """
        cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
               "-File", str(INTEGRITY), "-Root", str(GAME)]
        try:
            log.parent.mkdir(parents=True, exist_ok=True)
            with open(log, "wb") as lf:
                subprocess.run(cmd, stdout=lf, stderr=subprocess.STDOUT, timeout=600,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except Exception as e:
            self._step(f"完整性脚本调用失败：{e!r}")
        text = ""
        if log.exists():
            raw = log.read_bytes()
            for cod in ("utf-8-sig", "utf-8", "gbk", "cp936"):
                try:
                    text = raw.decode(cod)
                    break
                except Exception:
                    continue
            else:
                text = raw.decode("utf-8", "replace")
        return text

    def _integrity(self, wd):
        log = wd / "integrity.log"
        text = ""
        source = "ps1"
        ps1_res = None
        if INTEGRITY.is_file():
            text = self._run_integrity_script(log)
            ps1_res = parse_integrity_log(text, _manifest())
            unusable = (not ps1_res["ok_items"] and not ps1_res["bad_lines"])
            # 「输出缺项」（脚本少打了几项）≠「哈希不符」：玩家机器上的脚本版本不同，
            # 输出的是路径标签（data/client-base/…/aces.vromfs.bin），v3.5.7 会把它当成
            # "应校验但输出里没有"直接判安装失败。这种情况先用内置 SHA-256 复核，以它为准。
            incomplete = (not ps1_res["ok"] and not ps1_res["mismatch"]
                          and not ps1_res["missing"]
                          and bool(ps1_res["absent"] or ps1_res["unchecked"]))
            if unusable or incomplete:
                why = ("没有产出任何结果" if unusable else
                       "输出缺项（" + "、".join(ps1_res["absent"] + ps1_res["unchecked"]) + "）")
                self._step(f"完整性脚本{why}（见 {log.name}），改用内置 SHA-256 校验复核")
                source = "native"
        else:
            # WOP 0.9.5+ 的发布包不带这个脚本（游戏启动器用独立校验）。
            # 以前这里照旧调 powershell -File → 报错 → 计数 0 → 把装好的客户端误判成
            # "完整性校验未全绿"并提示"可用备份回滚"，害玩家回滚掉正确安装。
            self._step(f"没有 {INTEGRITY.name}（0.9.5+ 发布包不带它），改用内置 SHA-256 校验")
            source = "native"
        if source == "native":
            text = native_integrity_text(_manifest())
            try:
                log.write_text(text, encoding="utf-8-sig")
            except Exception as e:
                self._step(f"写 {log.name} 失败：{e!r}")
            res = parse_integrity_log(text, _manifest())
            res["ps1_text"] = (ps1_res or {}).get("text") or ""
            if ps1_res and not res["ok"] and (ps1_res["mismatch"] or ps1_res["missing"]):
                # 脚本报的是真哈希不符/缺失，内置校验也没过 → 用脚本的明细更贴近现场
                res = ps1_res
                text = ps1_res.get("text") or text
                source = "ps1"
        else:
            res = ps1_res
        res["source"] = source
        res["log"] = str(log)
        res["text"] = text
        self.report["integrity"] = res
        detail = "；".join(x for x in (
            ("哈希不符 " + "、".join(res["mismatch"])) if res["mismatch"] else "",
            ("缺失 " + "、".join(res["missing"])) if res["missing"] else "",
            ("未校验 " + "、".join(res["skipped"])) if res["skipped"] else "",
            ("脚本主动跳过 " + "、".join(res.get("skipped_by_script") or ""))
            if res.get("skipped_by_script") else "",
            ("另校验 " + "%d 项" % len(res["extra"])) if res.get("extra") else "",
        ) if x)
        self._step(f"完整性校验（{'内置 SHA-256' if source == 'native' else 'PS1 脚本'}）："
                   f"[OK] {res['ok_lines']} 项 / 异常 {res['bad_lines']} 项"
                   f"（应校验 {res['expected']} 项）" + (f"：{detail}" if detail else ""))
        return self.report["integrity"]

    # ---- 主流程
    def run(self):
        t0 = time.time()
        pkgs = [p for p in self.packages if p.edited or p.dropped]
        if not pkgs:
            raise RuntimeError("没有待写入的改动")
        wd = work_dir(self.tag)
        self.report["work"] = str(wd)
        try:
            self._preflight()
            self._check_cancel()
            self._adopt_untouched()   # 先认下用户已有的 MOD，避免完整性误报
            built = {}
            for pkg in pkgs:                       # 先全部打包自检通过，再碰客户端
                self._check_cancel()
                built[pkg.key] = self._build(pkg, wd)
            self._check_cancel()                   # 打包完、备份前：取消则未写任何客户端文件
            # Windows 上文件被占用时覆盖会失败/读到半截 → 先关句柄再覆盖
            for pkg in self.packages:
                pkg.close()
            try:
                bak = self._backup(pkgs)
                self._check_cancel()               # 备份后、写客户端前：取消 → 未写客户端
                self._install(pkgs, built, bak)
                integ = self._integrity(wd)
            finally:
                for pkg in self.packages:
                    try:
                        pkg.open()
                        pkg._trees.clear()
                        if pkg.key == "aces":
                            refresh_rel_cache(pkg)
                    except Exception as e:
                        self._step(f"重新打开 {pkg.key} 失败：{e!r}")
            self.report["ok"] = bool(integ and integ["ok"])
            if not self.report["ok"]:
                # 别再一句"可用备份回滚"：玩家真会拿它回滚掉本来正确的安装。
                # 先把关键行贴出来，回滚只作为"确认写坏之后"的选项。
                self.report["error"] = (integrity_error(self.report.get("integrity"))
                                        + "（备份目录见步骤日志「已备份 →」那一行；"
                                          "先核对上面的关键行，确认是装机写坏再回滚）")
            for pkg in pkgs:
                pkg.edited.clear()
                pkg.dropped.clear()
            self._step(f"完成，用时 {time.time()-t0:.0f}s")
        except InstallCancelled as e:
            # fix339：安全点取消（预检/打包/备份后/写容器前）→ 未写客户端或已回滚
            self.report["ok"] = False
            self.report["cancelled"] = True
            self.report["error"] = "已取消安装（用户取消；%s）" % (
                "已回滚，客户端保持装机前状态" if self.report.get("rollback") else "未写入客户端文件")
            self._step("已取消安装（安全点；客户端保持装机前状态）")
        except Exception as e:
            self.report["ok"] = False
            cause = e.__cause__ or e.__context__
            msg = str(e)
            if cause is not None and str(cause) not in msg and str(cause).strip():
                msg = f"{msg}（{cause}）"
            self.report["error"] = msg
            self._step(f"失败：{e!r}")
        return self.report


# ------------------------------------------------------------------ 载具基础
def unit_rel(unit, kind=None):
    """unit id → 载具 blk 成员路径。会自动判断是坦克还是飞机。"""
    for rel, k in ((f"gamedata/units/tankmodels/{unit}.blk", "tank"),
                   (f"gamedata/units/ships/{unit}.blk", "ship"),
                   (f"gamedata/flightmodels/{unit}.blk", "air")):
        if kind and k != kind:
            continue
        if rel.lower() in _REL_CACHE:
            return rel
    return None


_REL_CACHE = set()


def refresh_rel_cache(aces):
    global _REL_CACHE
    _REL_CACHE = {p.lower() for p in aces.paths()}


def unit_blk(unit):
    """兼容旧代码：坦克 blk 路径。"""
    return f"gamedata/units/tankmodels/{unit}.blk"


# ------------------------------------------------------------------ 装甲
# 内部件分组：改了没意义（弹药架/乘员/设备/油箱），UI 默认隐藏
INTERNAL_GROUPS = {
    "ammo", "crew", "equipment_body_turret", "fuel_tanks", "fuel_tanks_exterior",
    "power_block", "engine", "transmission", "sensor",
}
# 舰船内部/结构组：这些不是"装甲"，是舱室/炮座/设备（薄结构钢），改了没意义，UI 默认隐藏。
# （实测 germ_battleship_bismarck / jp_battleship_yamato 的 DamageParts 40 组里，
#   armor=ship_RHA/ship_RGA 的才是真装甲带：citadel_armor / belt_armor_plates / turret_armor /
#   gun_masks / hull_armor / superstructures / bulkheads / cover / hull_construction / bulges。）
# P0-2（2.61.0.65 测试服潜艇/反潜上线后补）：整组舰船里全库统计过的「纯结构钢、无 RHA/RGA」
# 组。582~782 艘舰船逐组扫出来的（armorClass/厚度分布见 work/_devprobe_groups.py）：
#   depth_charges    527 艘 / 5315 件，全 ship_structural_steel 2mm   ← 新反潜系统，单艘最多 68 件
#   torpedos         412 艘 / 1740 件，全 2mm（注意是 torpedos，旧的 "torpedoes" 是另一种拼写）
#   mines            529 艘 /  947 件，全 2mm
#   asw_mounts       326 艘 /  656 件，全 4mm（反潜炮架）
#   explosives_mounts 201 艘 / 611 件，全 3~10mm
#   pressure_hull/air_tanks/ballast_tanks/batteries/periscope/engines/transmissions
#                    潜艇专用舱段，全 ship_structural_steel 4~26mm
# 没有加进来的（保持显示，属实车/装甲语义，需要时玩家自己判断）：bulkheads（673 艘 5271 件、
# 结构钢+木，旧注释里当装甲）、superstructures（670 艘、结构钢为主，少数 ship_RHA 13 件）、
# cover / hull_construction（同上）。
SHIP_INTERNAL_GROUPS = {
    "crew_compartments", "control_compartments",
    "ammo_storages_shells", "ammo_storages_charges", "ammo_storages_auxiliary",
    "ammo_first_stage", "elevators", "boiler_rooms", "engine_rooms", "shafts",
    "pumps", "fire_control", "radiolocation", "steering_gear", "fuel_tanks",
    "coal_bunkers", "masts", "funnels", "aircrafts", "torpedo_tubes",
    "turrets_main_caliber", "turrets_aux_caliber", "turrets_aa_caliber",
    "gun_main_caliber", "gun_aux_caliber", "gun_aa_caliber", "gun_barrels",
    "torpedoes",
    # ---- 2.61.0.65 起：潜艇舱段 + 反潜/水雷舱段（全结构钢，见上面实测统计）
    "torpedos", "mines", "depth_charges", "asw_mounts", "explosives_mounts",
    "pressure_hull", "air_tanks", "ballast_tanks", "batteries", "periscope",
    "engines", "transmissions",
}

# 非装甲件前缀：改了会污染 X 光显示/没有实际抗穿
SKIP_PREFIXES = ("track_", "wheel_", "ex_armor_", "gun_barrel", "decor_")

ZONE_LABEL = {"front": "正面组", "side": "侧面组", "top": "顶部组", "bottom": "底部组",
              "other": "其他"}

# ------------------------------------------------------------------ 部件中文名 / 位置
# **单一事实来源**：坦克/舰船装甲页、飞机部件页、3D 面板的子块中文名都从这张表取，
# 前端不再各自维护一份（以前前端 cnPart 与 meshsrv._CN_RULES 两套规则会走偏）。
# 顺序即优先级：先具体（optical_block / electronic_block），再泛化（optic / electronic）。
PART_CN_RULES = [
    # ---- 观瞄 / 光电 / 驾驶操纵（用户反馈「optical_block1_dm 不知道对应车上哪」的那类）
    (r"^optical_block", "观瞄设备模块"),
    (r"^optical_", "观瞄设备"),
    (r"^optic_turret", "炮塔观瞄设备"),
    (r"^optic_body", "车体观瞄设备"),
    (r"^optic_gun", "火炮/炮镜座"),
    (r"^optic", "观瞄设备"),
    (r"^cockpit_countrol|^cockpit_control", "驾驶舱操纵机构"),
    (r"^cockpit", "驾驶舱设备"),
    (r"^pilot", "飞行员"),
    # ---- 飞机 / 直升机部件（AH-64E 的 optic_block1_dm / cockpit_countrol1_dm /
    #      electronic_block1_dm 就是这一类；以前这些名字一个中文都匹配不到）
    (r"^cannon", "机炮"),
    (r"^mgun", "机枪"),
    (r"^aileron", "副翼"),
    (r"^rudder", "方向舵"),
    (r"^elevator", "升降舵"),
    (r"^flap", "襟翼"),
    (r"^stab", "水平安定面"),
    (r"^spar", "翼梁"),
    (r"^wingcontrol", "机翼操纵"),
    (r"^wing", "机翼"),
    (r"^tailcontrol", "尾翼操纵"),
    (r"^tail", "尾段"),
    (r"^fin", "垂尾"),
    (r"^fuse", "机身"),
    (r"^cover", "蒙皮盖板"),
    (r"^radar", "雷达"),
    (r"^ircm", "红外干扰机"),
    (r"^propeller|^prop", "螺旋桨/旋翼"),
    (r"^gear", "起落架"),
    (r"^oil", "滑油系统"),
    (r"^apu", "辅助动力装置"),
    (r"^tank", "油箱"),
    (r"^electronic_block", "电子设备模块"),
    (r"^electronic_equipment", "电子设备"),
    (r"^electronic_", "电子设备"),
    (r"^radio_station", "电台"),
    (r"^fire_control_system", "火控系统"),
    (r"^power_block", "供电模块"),
    (r"^power_system", "供电系统"),
    (r"^auxiliary_power_unit", "辅助动力装置（APU）"),
    (r"^aps_sensor", "主动防护雷达传感器"),
    (r"^sensor", "传感器"),
    (r"^autoloader", "自动装弹机"),
    (r"^drive_turret", "炮塔驱动"),
    (r"^turret_hydraulics", "炮塔液压"),
    (r"^radiator", "散热器"),
    (r"^equipment_body_turret", "车体/炮塔内部设备"),
    (r"^equipment", "车内设备"),
    # ---- 车身 / 炮塔主装甲
    (r"^body_front", "车体首下"),
    (r"^superstructure_front", "车体首上"),
    (r"^superstructure_side", "车体上段侧面"),
    (r"^superstructure_back", "车体上段后面"),
    (r"^body_side", "车体侧面"),
    (r"^body_back", "车体后面"),
    (r"^body_top", "车体顶部"),
    (r"^body_bottom", "车体底部"),
    (r"^body_shield", "车体侧裙板"),
    (r"^turret_0*1_front", "炮塔正面 I"),
    (r"^turret_0*2_front", "炮塔正面 II"),
    (r"^turret_0*1_back", "炮塔后面 I"),
    (r"^turret_0*2_back", "炮塔后面 II"),
    (r"^turret_0*2_side", "炮塔侧面 II"),
    (r"^turret_side", "炮塔侧面"),
    (r"^turret_back", "炮塔后面"),
    (r"^turret_top|^turret_03_top", "炮塔顶部"),
    (r"^turret_bottom", "炮塔底部"),
    (r"^turret_commander", "车长指挥塔"),
    (r"^gun_mask_0*2|^gun_mask", "炮盾（脸）"),
    (r"^gun_barrel_armor", "炮管护套"),
    (r"^gun_trunnion", "炮耳轴"),
    (r"^gun_barrel", "炮管"),
    (r"breech", "炮闩"),
    (r"^gun_", "火炮部件"),
    (r"^ex_armor_turret", "炮塔附加装甲"),
    (r"^ex_armor_body", "车体附加装甲"),
    (r"^ex_armor", "附加装甲"),
    (r"^ex_decor", "外部装饰件"),
    (r"^ex_lantern", "车灯"),
    (r"^ex_", "外部挂件"),
    (r"^track_l", "左履带"),
    (r"^track_r", "右履带"),
    (r"^track", "履带"),
    (r"^wheel_l_drive", "左主动轮"),
    (r"^wheel_r_drive", "右主动轮"),
    (r"^wheel_l_back", "左诱导轮"),
    (r"^wheel_r_back", "右诱导轮"),
    (r"^wheel_l", "左负重轮"),
    (r"^wheel_r", "右负重轮"),
    (r"^wheel", "负重轮"),
    (r"^suspension|^spring", "悬挂"),
    (r"^fuel_tank", "油箱"),
    (r"^ammo", "弹药架"),
    (r"^engine", "发动机"),
    (r"^transmission", "传动装置"),
    (r"^crew", "乘员舱"),
    (r"^armor", "装甲"),
    (r"^hatch", "舱盖"),
    (r"^commander", "车长设备"),
    (r"^hull", "车体主结构"),
    (r"^decor", "装饰件"),
    (r"^antenna", "天线"),
    (r"machinegun|^mg_", "机枪"),
    (r"^composite_armor", "复合装甲层"),
    (r"^inner_armor", "内部装甲"),
    (r"^submodule", "内部结构件"),
    (r"^driver", "驾驶员"),
    (r"^gunner", "炮手"),
    (r"^loader", "装填手"),
]

# 伤害模型分组（DamageParts 组名）中文名
GROUP_CN = {
    "equipment_body_turret": "车体/炮塔内部设备",
    "equipment": "车内设备",
    "engine": "发动机",
    "transmission": "传动装置",
    "ammo": "弹药架",
    "crew": "乘员舱",
    "fuel_tanks": "车内油箱",
    "fuel_tanks_exterior": "外挂油箱",
    "power_block": "供电模块",
    "sensor": "传感器",
    "body_shields": "车体侧裙板（附加装甲）",
    "inner_armor": "内部装甲",
    "composite_armor": "复合装甲层",
    "hull": "车体主装甲",
    "turret": "炮塔主装甲",
    "mask": "炮盾",
    "gun_mask": "炮盾",
    "era": "爆炸反应装甲",
    # ---- 舰船（2.61.0.65 潜艇/反潜上线后补；此前这些组在界面上只剩英文原名）
    "control_compartments": "控制舱",
    "superstructures": "上层建筑",
    "pressure_hull": "耐压壳体",
    "air_tanks": "高压气瓶",
    "ballast_tanks": "压载水舱",
    "batteries": "蓄电池组",
    "periscope": "潜望镜",
    "shafts": "传动轴",
    "funnels": "烟囱",
    "pumps": "水泵",
    "radiolocation": "雷达设备",
    "fire_control": "火控设备",
    "steering_gear": "操舵装置",
    "mines": "水雷舱",
    "torpedos": "鱼雷舱",
    "torpedo_tubes": "鱼雷发射管",
    "depth_charges": "深弹架",
    "asw_mounts": "反潜炮架",
    "explosives_mounts": "爆破装置架",
    "bulkheads": "舱壁",
    "compartments": "舱室",
    # 战列舰/重巡的真装甲带组（P0-3：2.62 新舰与现役战列舰一直显示英文原名）
    "belt_armor_plates": "装甲带板",
    "citadel_armor": "核心区装甲",
    "citadel_armor_plates": "核心区装甲板",
    "bulges": "防雷突出部",
    "coal_bunkers": "煤舱",
    "boiler_rooms": "锅炉舱",
    "engine_rooms": "轮机舱",
    "elevators": "升降机",
    "aircrafts": "舰载机设施",
    "ammo_first_stage": "弹药架（待发弹）",
    "ammo_storages_shells": "弹药架（炮弹）",
    "ammo_storages_charges": "弹药架（发射药）",
    "ammo_storages_auxiliary": "弹药架（副炮）",
}

# 部件「在车上哪个位置」的提示（给用户看「具体对应车上哪」）
PART_WHERE_RULES = [
    # ---- 飞机 / 直升机
    (r"^cockpit|^pilot", "座舱"),
    (r"^wingcontrol|^aileron|^flap|^spar|^wing", "机翼"),
    (r"^tailcontrol|^elevator|^rudder|^stab|^fin|^tail", "尾翼 / 尾部"),
    (r"^fuse", "机身"),
    (r"^gear", "起落架"),
    (r"^propeller|^prop", "发动机短舱 / 旋翼轴"),
    (r"^radar", "机头（雷达舱）"),
    (r"^cannon|^mgun", "机炮 / 机枪"),
    # ---- 车辆
    (r"^optic_turret|^optical_turret", "炮塔"),
    (r"^optic_body|^optical_body", "车体"),
    (r"^optic_gun|^optical_gun", "火炮/炮镜座"),
    (r"^optic|^optical", "观瞄设备安装位（炮塔 / 机头）"),
    (r"^turret|_turret", "炮塔"),
    (r"^gun_mask|^compartment", "炮盾/炮塔正面"),
    (r"^gun_barrel|^gun_trunnion|breech|^gun_", "火炮"),
    (r"^track_l|^wheel_l|^suspension_l", "车体左侧"),
    (r"^track_r|^wheel_r|^suspension_r", "车体右侧"),
    (r"^track|^wheel|^suspension", "行走装置（车体两侧）"),
    (r"^body|^superstructure|^hull", "车体"),
    (r"^ex_armor_l|^ex_decor_l|^ex_lantern_l", "车体左侧外部"),
    (r"^ex_armor_r|^ex_decor_r|^ex_lantern_r", "车体右侧外部"),
    (r"^ex_armor|^ex_decor|^ex_", "车体外部"),
    (r"^engine|^transmission|^radiator|^apu|^oil", "动力舱（车体后部 / 机身内）"),
    (r"^ammo", "车体/机身内（弹药架）"),
    (r"^fuel_tank|^tank", "车体/机身内部（油箱）"),
    (r"^crew|^driver|^loader|^commander", "车体/炮塔内（乘员舱）"),
    (r"^optical|^optic|^electronic|^equipment|^power|^radio|^fire_control|^sensor|^aps_|^autoloader|^ircm",
     "车体/机身内部（设备舱）"),
    (r"^armor|^inner_armor|^composite_armor|^submodule", "车体/机身内部装甲"),
]


def _cn_rules():
    """编译一次，缓存在函数属性上（避免每次调用重新编译 60+ 条正则）。"""
    c = getattr(_cn_rules, "_c", None)
    if c is None:
        c = [(re.compile(a), b) for a, b in PART_CN_RULES]
        setattr(_cn_rules, "_c", c)
    return c


def _where_rules():
    c = getattr(_where_rules, "_c", None)
    if c is None:
        c = [(re.compile(a), b) for a, b in PART_WHERE_RULES]
        setattr(_where_rules, "_c", c)
    return c


def part_no(name):
    """部件名末尾的序号（`optic_turret_03_dm` → '#3'）；没有返回空串。"""
    m = re.search(r"[_ ]?0*(\d{1,2})_(?:dmg|dstr|dm|xray)?$", str(name or "").lower())
    if not m:
        return ""
    n = int(m.group(1))
    return (" #%d" % n) if n > 0 else ""


def part_cn(name):
    """部件名/节点名 → 可读中文名（取不到返回空串，由调用方退回原名）。"""
    s = str(name or "").lower()
    if not s:
        return ""
    for rx, cn in _cn_rules():
        if rx.search(s):
            return cn + part_no(s)
    return ""


def group_cn(group):
    """DamageParts 组名 → 中文（取不到时尝试当部件名解析）。"""
    g = str(group or "").lower()
    if g in GROUP_CN:
        return GROUP_CN[g]
    for key, cn in GROUP_CN.items():
        if g.startswith(key):
            return cn
    return part_cn(g)


def part_where(name, group="", zone=""):
    """部件「在车上哪个位置」的提示；取不到时退回位置组中文名。"""
    s = str(name or "").lower()
    for rx, where in _where_rules():
        if rx.search(s):
            return where
    return ZONE_LABEL.get(str(zone or ""), "")


def is_non_armor(name, skip_ex_armor=True):
    n = str(name).lower()
    for p in SKIP_PREFIXES:
        if p == "ex_armor_" and not skip_ex_armor:
            continue
        if n.startswith(p):
            return True
    return False


def zone_of(name):
    """按名字猜位置分组：front/mask/shield/trunnion → 正面，side/back → 侧面，
    top → 顶部，bottom → 底部。"""
    n = str(name).lower()
    if any(k in n for k in ("front", "mask", "shield", "trunnion")):
        return "front"
    if "bottom" in n or "belly" in n:
        return "bottom"
    if any(k in n for k in ("side", "back", "rear")):
        return "side"
    if "top" in n:
        return "top"
    return "other"


ARMOR_FIELDS = ("armorThickness", "armorQuality", "armorClass",
                "armorEffectiveThicknessMax", "variableThickness", "hp",
                 "genericArmorQuality", "cumulativeArmorQuality",
                 "kineticProtectionEquivalent", "cumulativeProtectionEquivalent")


def _node_fields(node):
    out = {}
    for f in ARMOR_FIELDS:
        if Name.of(f) in node:
            out[f] = num_plain(gv(node, f))
    return out


_ARMOR_MAX_NEST = 2      # 容器最多再展开 2 层（实测游戏数据只有 chassis/submodule 这 1 层）


def _armor_is_container(node):
    """判断一个节点是不是「容器组」（组里套组）。

    实测（全量 1384 台）：DamageParts/<组>/<节点> 里，**真部件从不带 dict 子节点**，
    而容器（chassis/submodule、hull/body_shields、hull/timber、turret/chassis …）下面
    一定有部件节点。所以判据 = 有 dict 子节点。容器自己的 armorClass/armorThickness/hp
    是它给子件的默认值（如 submodule 的 20mm / tank_traks），不是它自己的装甲。

    P1-3：原来只扫两层 → 容器里的附加装甲件（93 台车 / 292 件带自己的厚度值，
    含继承值的更多）整片漏出装甲表；容器本身还被当成一个可编辑部件。
    """
    if not isinstance(node, dict):
        return False
    for k in node.keys():
        if isinstance(first(node, k), dict):
            return True
    return False


def _armor_group_parts(gnode, prefix="", depth=0, inherited=None, chain=None):
    """组节点 → 部件清单；容器递归展开（容器自己不进清单，避免被误当部件写回）。

    继承链：部件自身 > 容器自身 > 组自身 > DamageParts 顶层（越靠近部件优先级越高）。
    返回 [{"name": 展示名（submodule/ex_armor_01_dm）, "leaf": 叶子名, "node": 节点,
           "own": 部件自身字段, "defaults": 该部件可用的默认值, "chain": [(级别, 字段)]}]。
    写回时用 damage_part_node() 按 "/" 逐级定位。
    """
    out = []
    if not isinstance(gnode, dict) or depth > _ARMOR_MAX_NEST:
        return out
    base = dict(inherited or {})
    base.update(_node_fields(gnode))          # 容器/组自身字段 = 下一级的默认
    for pk in gnode.keys():
        pnode = first(gnode, pk)
        if not isinstance(pnode, dict):
            continue
        nm = str(pk)
        if depth < _ARMOR_MAX_NEST and _armor_is_container(pnode):
            out.extend(_armor_group_parts(pnode, prefix + nm + "/", depth + 1, base, chain))
            continue
        out.append({"name": prefix + nm, "leaf": nm, "node": pnode,
                    "own": _node_fields(pnode), "defaults": base,
                    "chain": list(chain or [])})
    return out


def damage_part_node(dmg_root, group, name):
    """按「组 + 部件名」取节点；部件名可带容器前缀（submodule/ex_armor_01_dm）。

    写回用：容器里的部件不能用 first(组节点, 部件名) 一步命中。
    """
    g = first(dmg_root, group)
    if not isinstance(g, dict):
        raise KeyError(f"分组不存在 {group}")
    cur = g
    for part in [x for x in str(name or "").split("/") if x]:
        cur = first(cur, part)
        if not isinstance(cur, dict):
            raise KeyError(f"部件不存在 {group}/{name}")
    return cur


def armor_groups(dmg_root):
    """遍历 DamageParts：返回 [{group, node, defaults, own, top, parts}]。

    defaults = 组自身字段 **叠加 DamageParts 顶层默认**（P1-1）。坦克的装甲材质/HP 默认值
    写在 DamageParts 顶层（如 germ_pzkpfw_35t 的 armorClass=RHA_tank），组和部件都不写；
    原来只做「部件→组」两级继承 → 1059 台车 / 22328 个部件材质显示空（UI 全是「—」）。
    parts    = 含容器展开（P1-3），每件带自己的默认值链。
    """
    out = []
    if not isinstance(dmg_root, dict):
        return out
    top = _node_fields(dmg_root)
    for gk in dmg_root.keys():
        gnode = first(dmg_root, gk)
        if not isinstance(gnode, dict):
            continue
        own = _node_fields(gnode)
        defaults = dict(top)
        defaults.update(own)                  # 组 > 顶层
        out.append({"group": str(gk), "node": gnode, "defaults": defaults,
                    "own": own, "top": top,
                    "parts": _armor_group_parts(gnode, "", 0, defaults,
                                                [("top", top), ("group", own)])})
    return out


def armor_render_tree(tree):
    """给前端「X 光式部件树」用的结构（按 hull/turret/mask/其它 分组）。"""
    dmg = first(tree, "DamageParts")
    groups = armor_groups(dmg)
    top = {"hull": [], "turret": [], "mask": [], "other": []}
    for g in groups:
        name = g["group"].lower()
        bucket = "hull" if name.startswith("hull") else \
                 "turret" if name.startswith("turret") else \
                 "mask" if name.startswith("mask") else "other"
        top[bucket].append(g["group"])
    return top, groups


def armor_parts(tree, kind="tank"):
    """给 API 用：展平的部件清单（含继承值、位置组、非装甲标记）。

    kind 为 "ship" 时用舰船自己的内部组清单（舱室/炮座/设备），其余与坦克同构。

    继承三级：部件自身 → 组默认 → DamageParts 顶层默认（P1-1）。
    每个部件额外给 leaf（叶子名，不带容器前缀）和 inheritedFrom（值到底来自哪一级），
    面板用 leaf 做中文名/部位/3D 匹配，用 name 显示完整路径（如 submodule/ex_armor_01_dm）。
    """
    top, groups = armor_render_tree(tree)
    out = []
    for g in groups:
        gdef = g["defaults"]                 # 组默认（已叠加 DamageParts 顶层）
        gon = g.get("own") or {}
        gtop = g.get("top") or {}
        gl = g["group"].lower()
        internal = gl in INTERNAL_GROUPS or (kind == "ship" and gl in SHIP_INTERNAL_GROUPS)
        for p in g["parts"]:
            name = p["name"]
            leaf = p.get("leaf") or name
            own = p["own"]
            pdef = p.get("defaults") or gdef     # 容器链（容器 > 组 > 顶层）
            chain = p.get("chain") or [("top", gtop), ("group", gon)]

            def _from(key):
                if key in own:
                    return "own"
                for label, d in reversed(chain):
                    if key in (d or {}):
                        return label
                if key in gtop:
                    return "top"
                return ""

            th = own.get("armorThickness", pdef.get("armorThickness"))
            # fix368：优先读真正生效的 KE/CE 系数（genericArmorQuality → cumulativeArmorQuality）；
            # 都没有才退回旧 armorQuality（这版游戏坦克件不读它，旧编辑残留的 10 不要盖过新值）
            qu = own.get("genericArmorQuality", pdef.get("genericArmorQuality"))
            if qu is None:
                qu = own.get("cumulativeArmorQuality", pdef.get("cumulativeArmorQuality"))
            if qu is None:
                qu = own.get("armorQuality", pdef.get("armorQuality"))
            cl = own.get("armorClass", pdef.get("armorClass"))
            mx = own.get("armorEffectiveThicknessMax", pdef.get("armorEffectiveThicknessMax"))
            hp = own.get("hp", pdef.get("hp"))
            ke = own.get("genericArmorQuality", pdef.get("genericArmorQuality"))
            ce = own.get("cumulativeArmorQuality", pdef.get("cumulativeArmorQuality"))
            ke_era = own.get("kineticProtectionEquivalent", pdef.get("kineticProtectionEquivalent"))
            ce_era = own.get("cumulativeProtectionEquivalent", pdef.get("cumulativeProtectionEquivalent"))
            out.append({
                "group": g["group"], "name": name, "leaf": leaf, "zone": zone_of(leaf),
                "zoneLabel": ZONE_LABEL[zone_of(leaf)],
                "thickness": th, "quality": qu, "class": cl, "max": mx, "hp": hp,
                "ke": ke, "ce": ce, "keEra": ke_era, "ceEra": ce_era,
                "own": own, "groupDefaults": gdef,
                "container": ("/" in name),
                "inherited": {
                    "thickness": "armorThickness" not in own,
                    "quality": not ("armorQuality" in own or "genericArmorQuality" in own or "cumulativeArmorQuality" in own),
                    "class": "armorClass" not in own,
                    "max": "armorEffectiveThicknessMax" not in own,
                    "hp": "hp" not in own,
                    "ke": "genericArmorQuality" not in own,
                    "ce": "cumulativeArmorQuality" not in own,
                    "keEra": "kineticProtectionEquivalent" not in own,
                    "ceEra": "cumulativeProtectionEquivalent" not in own,
                },
                "inheritedFrom": {
                    "thickness": _from("armorThickness"),
                    "quality": _from("armorQuality"),
                    "class": _from("armorClass"),
                    "max": _from("armorEffectiveThicknessMax"),
                    "hp": _from("hp"),
                    "ke": _from("genericArmorQuality"),
                    "ce": _from("cumulativeArmorQuality"),
                    "keEra": _from("kineticProtectionEquivalent"),
                    "ceEra": _from("cumulativeProtectionEquivalent"),
                },
                "internal": internal,
                "nonArmor": is_non_armor(leaf),
                "variableThickness": bool(own.get("variableThickness", False)),
            })
    return top, groups, out


def apply_armor_batch(tree, zones, skip_non_armor=True, write_group_defaults=False,
                      field="armorQuality"):
    """按位置批量写 quality（或 thickness）。返回 {wrote, skipped, groups}。"""
    dmg = first(tree, "DamageParts")
    groups = armor_groups(dmg)
    wrote = skipped = 0
    touched_groups = []
    for g in groups:
        gname = g["group"].lower()
        if gname in INTERNAL_GROUPS:
            skipped += len(g["parts"])
            continue
        gvals = {}
        for p in g["parts"]:
            if skip_non_armor and is_non_armor(p.get("leaf") or p["name"]):
                skipped += 1
                continue
            z = zone_of(p.get("leaf") or p["name"])
            if z not in zones:
                skipped += 1
                continue
            val = float(zones[z])
            if field == "armorThickness":
                set_float(p["node"], "armorThickness", val)
            else:
                set_float(p["node"], "armorQuality", val)
            gvals[z] = val
            wrote += 1
        if write_group_defaults and gvals:
            # 组节点上的同名标量是该组子件缺省值，顺手一起改（只改标量叶子，安全）
            if len(gvals) == 1:
                val = next(iter(gvals.values()))
                if field == "armorThickness":
                    set_float(g["node"], "armorThickness", val)
                else:
                    set_float(g["node"], "armorQuality", val)
                touched_groups.append(g["group"])
    return {"wrote": wrote, "skipped": skipped, "groups": touched_groups}


# ------------------------------------------------------------------ 弹药 / 弹链
# 舰船 commonWeapons 里 Weapon/triggerGroup 的分组（实测 bismarck/yamato + 全库枚举）
# 舰船的鱼雷/水雷/深弹/迫击炮/反潜火箭**不在 commonWeapons**，而在
# `weapon_presets/preset` 指向的 `weaponPresets/<unit>_*.blk` 的 Weapon 条目里，
# 这些条目的 triggerGroup 是 torpedoes / mine / depth_charge / mortar / rockets（见 SHIP_PRESET_*）。
SHIP_TRIGGER_CN = {
    "primary": "主炮", "secondary": "副炮", "machinegun": "防空",
    "special": "特殊", "rockets": "火箭", "rockets_secondary": "火箭(副)",
    "rockets_tertiary": "火箭(三)", "depth_charge": "深弹", "mortar": "迫击炮",
    "torpedoes": "鱼雷", "mine": "水雷", "smoke": "烟幕",
}


def ship_weapon_presets(tree):
    """舰船 blk 顶层的 `weapon_presets/preset` → [{name, blk}]。

    舰船的单位 blk 里没有把鱼雷/水雷/深弹放进 commonWeapons：它们只在
    `gamedata/units/ships/weaponPresets/<unit>_<变体>.blk` 里（Weapon/triggerGroup）。
    这里只挑出「指向 ships/weaponPresets/ 的 preset」；飞机同名块指向
    `gamedata/flightModels/weaponPresets/`，不走这条路径（飞机挂载由 WeaponSlots 解析）。
    """
    out = []
    wp = first(tree, "weapon_presets")
    if not isinstance(wp, dict):
        return out
    for p in all_of(wp, "preset"):
        if not isinstance(p, dict):
            continue
        blk = gvt(p, "blk") or ""
        if not blk or not blk.lower().startswith("gamedata/units/ships/weaponpresets/"):
            continue
        out.append({"name": gvt(p, "name") or "", "blk": blk})
    return out



def weapons_of_unit(tree, arch=None):
    """载具 blk → 武器条目（坦克/舰船读 commonWeapons，飞机还要读 WeaponSlots；
    旧格式舰船读顶层 weapon×N；旧格式飞机（me-262）读 weapon_presets）。

    舰船额外：`weapon_presets/preset` → `gamedata/units/ships/weaponPresets/<unit>_*.blk`
    的 `Weapon` 条目（鱼雷/水雷/深弹/迫击炮/反潜火箭，triggerGroup 见 SHIP_TRIGGER_CN）。
    这一步需要 `arch`（Package）才能读到预设文件；不传时保持原来的纯 blk 解析行为。
    同一物理发射器会在多个预设变体里重复出现，这里按 (blk, emitter, ammoDP) 去重，
    并把它出现在哪些预设里收进 `presets`。

    返回 [{i, blk, source, bullets, speedYaw, speedPitch, triggerGroup,
           slotIndex, tier, external, separate, order, preset, presets,
           emitter, ammoDP, dropSpeed, weaponType}]；
    同一炮文件出现多次时由调用方按 blk 合并（一架飞机的 4 门 MK108 共用同一份炮文件）。
    """
    out = []

    def add(wnode, source, **meta):
        if not isinstance(wnode, dict):
            return
        blk = gvt(wnode, "blk") or ""
        if not blk:                 # {slot, preset} 这种占位项没有 blk，真实武器在 WeaponSlots 里
            return
        e = {"i": len(out), "source": source, "blk": blk,
             "bullets": num_plain(gv(wnode, "bullets")),
             "speedYaw": num_plain(gv(wnode, "speedYaw")),
             "speedPitch": num_plain(gv(wnode, "speedPitch")),
             "recoilMultiplier": num_plain(gv(wnode, "recoilMultiplier")),
             "triggerGroup": gvt(wnode, "triggerGroup"),
             "preset": gvt(wnode, "preset"), "presets": [],
             "emitter": gvt(wnode, "emitter"), "ammoDP": gvt(wnode, "ammoDP"),
             "dropSpeed": num_plain(gv(wnode, "dropSpeed")),
             "weaponType": gvt(wnode, "weaponType"),
             "slotIndex": None, "tier": None, "external": None,
             "separate": None, "order": None}
        e.update(meta)
        out.append(e)

    cw = first(tree, "commonWeapons")
    if isinstance(cw, dict):
        for wnode in all_of(cw, "Weapon"):
            add(wnode, "commonWeapons", slotIndex=0, external=False)
    if not out:
        # 旧格式舰船（germ_dd_z28 / germ_bb_tirpitz / ijn_bb_yamato …）：顶层 weapon×N
        for wnode in all_of(tree, "weapon"):
            add(wnode, "topLevel")
    # 飞机：机体 WeaponSlots/WeaponSlot[N]/WeaponPreset/Weapon
    ws = first(tree, "WeaponSlots")
    if isinstance(ws, dict):
        for si, slot in enumerate(all_of(ws, "WeaponSlot")):
            if not isinstance(slot, dict):
                continue
            idx = num_plain(gv(slot, "index"))
            tier = num_plain(gv(slot, "tier"))
            for wp in all_of(slot, "WeaponPreset"):
                if not isinstance(wp, dict):
                    continue
                for wnode in all_of(wp, "Weapon"):
                    add(wnode, f"WeaponSlots[{si}]/{gvt(wp, 'name') or ''}",
                        slotIndex=idx if idx is not None else si, tier=tier,
                        external=bool(gv(wnode, "external") or False),
                        separate=bool(gv(wnode, "separate") or False),
                        order=num_plain(gv(wnode, "order")))
    # 旧格式飞机（me-262a-1a）：weapon_presets/preset/weaponConfig/Weapon/blk（外部挂载）
    for p in weapon_presets_old(tree):
        for w in p["weapons"]:
            if w["blk"]:
                add({"blk": w["blk"]}, f"weapon_presets/{p['name']}",
                    slotIndex=None, tier=None, external=True, preset=p["name"])
    # 舰船：鱼雷/水雷/深弹/迫击炮/反潜火箭只在 weapon_presets 指向的预设文件里
    if arch is not None:
        seen = {}
        for p in ship_weapon_presets(tree):
            prel = arch.resolve(p["blk"]) if p["blk"] else None
            if not prel:
                continue
            try:
                pt = arch.load(prel)
            except Exception:
                continue
            for wnode in all_of(pt, "Weapon"):
                if not isinstance(wnode, dict):
                    continue
                blk = gvt(wnode, "blk") or ""
                if not blk:
                    continue
                emitter = (gvt(wnode, "emitter") or "").lower()
                ammo_dp = (gvt(wnode, "ammoDP") or "").lower()
                key = (blk.lower(), emitter, ammo_dp)
                if emitter or ammo_dp:
                    got = seen.get(key)
                    if got is not None:
                        if p["name"] and p["name"] not in got["presets"]:
                            got["presets"].append(p["name"])
                        continue
                e = {"i": len(out), "source": "weapon_presets", "blk": blk,
                     "bullets": num_plain(gv(wnode, "bullets")),
                     "speedYaw": num_plain(gv(wnode, "speedYaw")),
                     "speedPitch": num_plain(gv(wnode, "speedPitch")),
                     "recoilMultiplier": num_plain(gv(wnode, "recoilMultiplier")),
                     "triggerGroup": gvt(wnode, "triggerGroup") or gvt(wnode, "trigger"),
                     "preset": p["name"],
                     "presets": [p["name"]] if p["name"] else [],
                     "slotIndex": None, "tier": None,
                     "external": bool(gv(wnode, "external") or False),
                     "separate": None, "order": None,
                     "emitter": gvt(wnode, "emitter"), "ammoDP": gvt(wnode, "ammoDP"),
                     "dropSpeed": num_plain(gv(wnode, "dropSpeed")),
                     "weaponType": gvt(wnode, "weaponType")}
                out.append(e)
                if emitter or ammo_dp:
                    seen[key] = e
    return out


def gun_belts(gun):
    """炮文件 → 弹链列表。

    地面/舰炮（`*_user_cannon.blk`）：顶层 `bullet` = 主弹种（默认弹链，如 292 的 APFSDS 钢针），
      **每个具名顶层 section 也是一条弹链**（备弹，如 152mm_ussr_HE）。
      "35mm_kda_HE" { bulletsCartridge:320  bullet {…} bullet {…} … }
    飞机机炮（`cannon*.blk`）：整个文件是平的，顶层 `bullet` 列表就是那条弹链。
    修复：默认弹链无条件带上——之前 `if not out` 会在「有具名段」时把默认弹链丢掉，
    导致 292 的钢针这类「主弹在顶层 bullet、备弹在具名段」的地面炮漏主弹。
    """
    out = []
    # 顶层 bullet = 默认弹链（放最前，作为主弹种）
    bl = gun.get(Name.of("bullet"))
    if bl is not None:
        bullets = list(bl) if isinstance(bl, (list, tuple)) else [bl]
        out.append({"id": "<default>", "kind": "default", "node": gun,
                    "bullets": bullets,
                    "bulletsCartridge": num_plain(gv(gun, "bulletsCartridge")),
                    "bulletCount_sum": sum(int(gv(b, "bulletCount") or 0) for b in bullets)})
    # 具名 section = 额外弹链
    for k in gun.keys():
        if str(k) == "bullet":      # 顶层 bullet 已处理
            continue
        node = first(gun, k)
        if not isinstance(node, dict):
            continue
        bl = node.get(Name.of("bullet"))
        if bl is None:
            continue
        bullets = list(bl) if isinstance(bl, (list, tuple)) else [bl]
        out.append({"id": str(k), "kind": "section", "node": node,
                    "bullets": bullets,
                    "bulletsCartridge": num_plain(gv(node, "bulletsCartridge")),
                    "bulletCount_sum": sum(int(gv(b, "bulletCount") or 0) for b in bullets)})
    return out


def weapon_pitch(wnode):
    """坦克炮/机枪的俯仰角限制（commonWeapons/Weapon 里）。

    limits = [{ yaw:[[ymin,ymax]], pitch:[[pmin,pmax]] }]  → 主俯仰限制
    verOriginLimits = [[vmin, vmax]]                       → 垂直起点限制
    limitsTable = [{ lim1:[ymin,ymax,pmin,pmax], lim2:… }] → 随炮塔 yaw 分段的俯仰限制

    返回 {pitch:[min,max], yaw:[min,max], verOrigin:[min,max], table:[{id,yawMin,yawMax,pitchMin,pitchMax}]}，
    没有的字段省略。
    """
    out = {}
    lims = first(wnode, "limits")
    if isinstance(lims, dict):
        p = first(lims, "pitch")
        if isinstance(p, (list, tuple)) and len(p) >= 2:
            out["pitch"] = [num_plain(p[0]), num_plain(p[1])]
        y = first(lims, "yaw")
        if isinstance(y, (list, tuple)) and len(y) >= 2:
            out["yaw"] = [num_plain(y[0]), num_plain(y[1])]
    v = first(wnode, "verOriginLimits")
    if isinstance(v, (list, tuple)) and len(v) >= 2:
        out["verOrigin"] = [num_plain(v[0]), num_plain(v[1])]
    tbl = first(wnode, "limitsTable")
    if isinstance(tbl, dict):
        rows = []
        for kk in tbl.keys():
            row = first(tbl, str(kk))
            if isinstance(row, (list, tuple)) and len(row) >= 4:
                rows.append({"id": str(kk),
                             "yawMin": num_plain(row[0]), "yawMax": num_plain(row[1]),
                             "pitchMin": num_plain(row[2]), "pitchMax": num_plain(row[3])})
        if rows:
            out["table"] = rows
    return out


def set_weapon_pitch(wnode, pmin, pmax, table=None, ymin=None, ymax=None):
    """写坦克炮射界（commonWeapons/Weapon）。

    limits.pitch / limits.yaw 是 Float2 列表 [Float2((min,max))]；
    limitsTable.limN 是 Float4 列表 [Float4((yawMin,yawMax,pitchMin,pitchMax))]。
    之前误写成 [[Float,Float]]（列表套列表），序列化后字段丢失 → 游戏里不生效。"""
    if not isinstance(wnode, dict):
        raise ValueError("没有武器节点")
    lims = first(wnode, "limits")
    if not isinstance(lims, dict):
        lims = {}
        wnode[Name.of("limits")] = [lims]
    lims[Name.of("pitch")] = [Float2.of((float(pmin), float(pmax)))]
    if ymin is not None and ymax is not None:
        lims[Name.of("yaw")] = [Float2.of((float(ymin), float(ymax)))]
    if table:
        tbl = {}
        for i, row in enumerate(table, 1):
            tbl[Name.of("lim%d" % i)] = [Float4.of((float(row.get("yawMin", 0)), float(row.get("yawMax", 0)),
                                                    float(row.get("pitchMin", 0)), float(row.get("pitchMax", 0))))]
        wnode[Name.of("limitsTable")] = [tbl]
    else:
        # 没显式给 table：把已有 limitsTable 每段的俯仰角也改成新值（保留各自 yaw 段）。
        # 游戏实际按 limitsTable 的 pitchMin/pitchMax 限制俯仰，只改 limits.pitch 不生效。
        existing = first(wnode, "limitsTable")
        if isinstance(existing, dict):
            for k in list(existing.keys()):
                row = first(existing, str(k))
                if isinstance(row, (tuple, list)) and len(row) >= 4:
                    existing[k] = [Float4.of((num_plain(row[0]), num_plain(row[1]),
                                              float(pmin), float(pmax)))]
        else:
            # 无炮塔坦歼没有 limitsTable：补一个单段，覆盖整个水平射界。
            # 292 靠 limitsTable 生效，坦歼缺这个，所以补上。
            y0 = float(ymin) if ymin is not None else -180.0
            y1 = float(ymax) if ymax is not None else 180.0
            tbl = DictSection([(Name.of("lim1"), [Float4.of((y0, y1, float(pmin), float(pmax)))])])
            wnode[Name.of("limitsTable")] = [tbl]
    # 关键：炮管视觉俯仰角实际被 turret/linkedAnimPart 的 verLimits/verOriginLimits 卡住。
    # 有炮塔车通常有 verNode 项；无炮塔坦歼（如犟埃米尔）没有，要补一个 verNode 项去覆盖模型动画。
    tur = first(wnode, "turret")
    if isinstance(tur, dict):
        laps = tur.get(Name.of("linkedAnimPart"))
        ver_lap = None
        if isinstance(laps, (list, tuple)):
            for e in laps:
                if isinstance(e, dict) and first(e, "verNode") is not None:
                    ver_lap = e
                    break
        elif isinstance(laps, dict) and first(laps, "verNode") is not None:
            ver_lap = laps
        if ver_lap is not None:
            ver_lap[Name.of("verLimits")] = [Float2.of((float(pmin), float(pmax)))]
            ver_lap[Name.of("verOriginLimits")] = [Float2.of((float(pmin), float(pmax)))]
        else:
            # 无 verNode 项：新建一个。无炮塔坦歼的垂直俯仰骨是 bone_roll_turret_v（模型里确认存在）。
            # 炮管骨骼 bone_gun_barrel 是「炮管」而非「垂直转轴」，用它覆盖可能无效。
            vn = "bone_roll_turret_v"
            new_lap = DictSection([(Name.of("verNode"), [Str(vn)]),
                                   (Name.of("verLimits"), [Float2.of((float(pmin), float(pmax)))]),
                                   (Name.of("verOriginLimits"), [Float2.of((float(pmin), float(pmax)))])])
            if isinstance(laps, list):
                laps.append(new_lap)
            elif isinstance(laps, dict):
                # 原来只有单个 DictSection（通常是 horNode 水平件）：转成列表并**保留**，
                # 不能整段覆盖 —— 覆盖会让水平联动/其他件丢失。
                tur[Name.of("linkedAnimPart")] = [laps, new_lap]
            else:
                tur[Name.of("linkedAnimPart")] = [new_lap]
    return True


KINETIC_FIELDS = ("damageType", "demarrePenetrationK", "demarreSpeedPow",
                  "demarreMassPow", "demarreCaliberPow")


def _damage_root(bnode):
    """弹的伤害块可能在 `bullet/damage`，也可能在 `bullet/testProperties/damage`。
    返回 (damage_node, 路径字符串) 或 (None, "")。"""
    d = first(bnode, "damage")
    if isinstance(d, dict):
        return d, "damage"
    tp = first(bnode, "testProperties")
    if isinstance(tp, dict):
        d = first(tp, "damage")
        if isinstance(d, dict):
            return d, "testProperties/damage"
    return None, ""


def _shatter_root(bnode):
    """找 shatter 块：HE 在 `bullet/damage/shatter`，AP/APDS 在 `bullet/testProperties/damage/shatter`
    （实测 88mm_Kwk43 AP 弹 testProperties/damage/shatter 有 5 段，damage 里只有 kinetic）。
    返回 (damage_node, 路径字符串) 或 (None, "")，优先找真正带 shatter 的那一层。"""
    for path in ("damage", "testProperties/damage"):
        node = bnode
        ok = True
        for seg in path.split("/"):
            node = first(node, seg)
            if not isinstance(node, dict):
                ok = False
                break
        if ok and isinstance(first(node, "shatter"), dict):
            return node, path
    return None, ""


def hitpower_pairs(bnode):
    hp = first(bnode, "hitpower")
    out = []
    if isinstance(hp, dict):
        for k in hp.keys():
            out.append([str(k), vec2_list(first(hp, k))])
    return out


def shatter_info(bnode):
    dmg, path = _shatter_root(bnode)
    if dmg is None:
        return None
    sh = first(dmg, "shatter")
    if not isinstance(sh, dict):
        return None
    segs = []
    for seg in all_of(sh, "segment"):
        if not isinstance(seg, dict):
            continue
        segs.append({
            "countPortion": num_plain(gv(seg, "countPortion")),
            "penetrationScale": num_plain(gv(seg, "penetrationScale")),
            "radiusScale": num_plain(gv(seg, "radiusScale")),
            "damageScale": num_plain(gv(seg, "damageScale")),
            "angles": vec2_list(first(seg, "angles")),
        })
    return {
        "path": path,
        "useRealShatters": bool(gv(sh, "useRealShatters") or False),
        "countPortion": num_plain(gv(sh, "countPortion")),
        "realShattersSplicing": num_plain(gv(sh, "realShattersSplicing")),
        "segments": segs,
    }


def kinetic_info(bnode):
    dmg, path = _damage_root(bnode)
    if dmg is None:
        return {}
    kin = first(dmg, "kinetic")
    if not isinstance(kin, dict):
        return {}
    return {"path": path, **{f: num_plain(gv(kin, f)) for f in KINETIC_FIELDS
                             if Name.of(f) in kin}}


def bullet_info(idx, bnode):
    """一发弹的完整摘要（前端弹种行 + 展开编辑器都用它）。"""
    return {
        "i": idx,
        "bulletName": gvt(bnode, "bulletName") or "",
        "bulletType": gvt(bnode, "bulletType") or "",
        "explosiveType": gvt(bnode, "explosiveType") or "",
        "mass": num_plain(gv(bnode, "mass")),
        "explosiveMass": num_plain(gv(bnode, "explosiveMass")),
        "caliber": num_plain(gv(bnode, "caliber")),
        "speed": num_plain(gv(bnode, "speed")),
        "Cx": num_plain(gv(bnode, "Cx")),
        "maxDistance": num_plain(gv(bnode, "maxDistance")),
        "recoilMultiplier": num_plain(gv(bnode, "recoilMultiplier")),
        "bulletCount": num_plain(gv(bnode, "bulletCount")),
        "explosionPatchRadius": num_plain(gv(bnode, "explosionPatchRadius")),
        "rendinstDamageRadius": num_plain(gv(bnode, "rendinstDamageRadius")),
        "hitpower": hitpower_pairs(bnode),
        "shatter": shatter_info(bnode),
        "kinetic": kinetic_info(bnode),
    }


def set_bullet(bnode, fields=None, shatter=None, hitpower=None, kinetic=None):
    """原地改一发弹。只碰叶子节点；缺失的标量叶子才新建。

    fields    : {explosiveMass, mass, speed, Cx, caliber, recoilMultiplier,
                 explosionPatchRadius, rendinstDamageRadius, bulletCount, bulletName, bulletType}
    shatter   : {countPortion, useRealShatters, realShattersSplicing,
                 segments:[{countPortion,penetrationScale,radiusScale,damageScale,angles:[a,b]}]}
    hitpower  : [[key,[x,y]], …]   （p2 沿用原类型回写）
    kinetic   : {demarrePenetrationK, demarreSpeedPow, demarreMassPow, demarreCaliberPow, damageType}
    """
    fields = fields or {}
    for k, v in fields.items():
        if v is None or v == "":
            continue
        if k in ("bulletName", "bulletType", "explosiveType"):
            set_str(bnode, k, v)
        elif k == "bulletCount":
            set_int(bnode, k, int(float(v)))
        else:
            set_float(bnode, k, float(v))
    if hitpower:
        hp = first(bnode, "hitpower")
        if not isinstance(hp, dict):
            raise KeyError("该弹没有 hitpower 块，先复制一个真实节点再改")
        for key, xy in hitpower:
            if not xy or len(xy) != 2 or xy[0] in (None, "") or xy[1] in (None, ""):
                continue
            set_vec2(hp, key, xy[0], xy[1])
    dmg, path = _damage_root(bnode)
    if kinetic:
        kin = first(dmg, "kinetic") if dmg is not None else None
        if isinstance(kin, dict):
            for k, v in kinetic.items():
                if v is None or v == "":
                    continue
                if k == "damageType":
                    set_str(kin, k, v)
                else:
                    set_float(kin, k, float(v))
    if shatter:
        sdmg, spath = _shatter_root(bnode)
        sh = first(sdmg, "shatter") if sdmg is not None else None
        if not isinstance(sh, dict):
            raise KeyError("该弹没有 damage/shatter 块（AP 弹在 testProperties/damage/shatter），先复制一个带 shatter 的弹种")
        for f in ("countPortion", "realShattersSplicing"):
            if shatter.get(f) not in (None, ""):
                set_float(sh, f, float(shatter[f]))
        if shatter.get("useRealShatters") is not None:
            set_bool(sh, "useRealShatters", bool(shatter["useRealShatters"]))
        segs = all_of(sh, "segment")
        for i, s in enumerate(shatter.get("segments") or []):
            if i >= len(segs) or not isinstance(segs[i], dict):
                break
            for f in ("countPortion", "penetrationScale", "radiusScale", "damageScale"):
                if s.get(f) not in (None, ""):
                    set_float(segs[i], f, float(s[f]))
            if s.get("angles") and len(s["angles"]) == 2:
                set_vec2(segs[i], "angles", s["angles"][0], s["angles"][1])
    return bnode


# ------------------------------------------------------------------ 装药类型（爆炸物能量密度表）
# 实测 gamedata/damage_model/explosive.blk → explosiveTypes/<name>/strengthEquivalent
# （相对 TNT 的强度，tnt=1.0 / rdx=1.6 / comp_b=1.31 / torpex=1.6）+ brisanceEquivalent
# （相对 TNT 的猛度）。bullet 的 explosiveType 值（h10/h5/fp02/…）都在这张表里有对应项。
EXPLOSIVE_BLK = "gamedata/damage_model/explosive.blk"
OVERHEAT_BLK = "gamedata/flightmodels/dm/overheat.blk"


def explosive_types(tree):
    """explosive.blk → [{name, strengthEquivalent, brisanceEquivalent, strengthEquivalentUnderwater}]。"""
    out = []
    et = first(tree, "explosiveTypes")
    if not isinstance(et, dict):
        return out
    for k in et.keys():
        e = first(et, k)
        if not isinstance(e, dict):
            continue
        out.append({
            "name": str(k),
            "strengthEquivalent": num_plain(gv(e, "strengthEquivalent")),
            "brisanceEquivalent": num_plain(gv(e, "brisanceEquivalent")),
            "strengthEquivalentUnderwater": num_plain(gv(e, "strengthEquivalentUnderwater")),
        })
    out.sort(key=lambda x: x["name"])
    return out


def set_explosive_type(tree, name, fields):
    """原地改 explosiveTypes/<name>/ 的强度/猛度系数（全局表，改一处影响所有用该装药的弹药）。"""
    et = first(tree, "explosiveTypes")
    if not isinstance(et, dict):
        raise KeyError("explosive.blk 里没有 explosiveTypes 表")
    e = first(et, name)
    if not isinstance(e, dict):
        raise KeyError(f"装药类型不存在：{name}")
    wrote = []
    for f in ("strengthEquivalent", "brisanceEquivalent", "strengthEquivalentUnderwater"):
        if fields.get(f) not in (None, ""):
            set_float(e, f, float(fields[f]))
            wrote.append(f)
    return wrote


# ------------------------------------------------------------------ wpcost 挂载预设（飞机/舰船）
def wpcost_presets(node):
    """wpcost/<unit>/weapons → 挂载预设清单（含 sum_weapons / weaponmask / 炸弹火箭计数等）。

    实测 fw-190d-9 / me-262a-1a 三种条目：
      * 默认预设（如 fw-190d-9_default）：只有 image / mass_per_sec / weaponmask，无 sum_weapons；
      * 挂载预设（如 fw_190d_4xsc50）：weaponmask + sum_weapons{bombguns_*: n} +
        totalBombCount / totalBombRocketMass / mass_per_sec / value；
      * 挂点定义（如 bombguns_de_sc50_default）：isWeaponForCustomSlot=true +
        weaponmask + totalBombCount + reqModification（单独的炸弹/火箭挂点）。
    """
    out = []
    ws = first(node, "weapons")
    if not isinstance(ws, dict):
        return out
    for k in ws.keys():
        e = first(ws, k)
        if not isinstance(e, dict):
            continue
        sw = first(e, "sum_weapons")
        out.append({
            "name": str(k),
            "weaponmask": num_plain(gv(e, "weaponmask")),
            "sum_weapons": {str(kk): num_plain(gv(sw, kk)) for kk in sw.keys()}
                           if isinstance(sw, dict) else {},
            "totalBombCount": num_plain(gv(e, "totalBombCount")),
            "totalBombRocketMass": num_plain(gv(e, "totalBombRocketMass")),
            "totalNapalmBombMass": num_plain(gv(e, "totalNapalmBombMass")),
            "image": gvt(e, "image"),
            "value": num_plain(gv(e, "value")),
            "mass_per_sec": num_plain(gv(e, "mass_per_sec")),
            "reqModification": gvt(e, "reqModification"),
            "isWeaponForCustomSlot": bool(gv(e, "isWeaponForCustomSlot") or False),
            "maxCount": num_plain(gv(e, "maxCount")),
            "validIfBought": bool(gv(e, "validIfBought") or False),
        })
    return out


# ------------------------------------------------------------------ 导弹 / 火箭 / 挂点
# 实测字段（dump gamedata/weapons/rocketguns/jp_aam3.blk、us_agm_65b.blk、
# us_hellfire_agm_114_b.blk、de_r4m.blk、su_rs82.blk）：
#   * 导弹/火箭都是 `rocketGun:b=true` + 顶层 `rocket` 块（不是炮的 `bullet` 列表）。
#   * 可承受过载 = rocket/loadFactorMax（只导弹有，火箭没有）：jp_aam3=40、jp_aam4=32、
#     us_agm_65b=5、uk_sraam=20。
#   * 动力段时长 = rocket/timeFire（秒）：jp_aam3=5.2、jp_aam4=4.0、hellfire=3.0、de_r4m=0.7。
#   * 阻力系数 = rocket/dragCx（+ rocket/CxK 阻力修正）：jp_aam3 dragCx=0.018 CxK=2.85、
#     us_agm_65b dragCx=0.0035、de_r4m dragCx=0.04。
#   * 引导 = rocket/guidanceType("optical"/"radar"/"laser") + rocket/guidance 块（含
#     opticalSeeker/radarSeeker/laserSeeker/inertialGuidance）+ rocket/bulletType
#     ("aam"/"atgm_tank"/"atgm_tandem_tank"/"rocket_tank")。
#   * 区分：导弹有 guidance 块/guidanceType + loadFactorMax；火箭无（bulletType=rocket_tank）。
#   * 二级动力段 = rocket/timeFire1 + rocket/force1（225 份两级发动机的弹，如 米兰/短号）。
#   * 舵面横向过载 = rocket/finsLatAccel（232 份，含霹雳-15 全系）——玩家反馈界面上没有输入框，
#     只能直接改 blk，所以补进白名单（前端 web/index.html 的 ROCKET_FLDS 与这里必须同步）。
#   * 新格式（62 份，如霹雳-15）把动力段挪进 propulsion0/1/impulse0{time,force,massLost}，
#     顶层没有 timeFire/force → 前端只做只读展示（写入需新的 change kind）。
ROCKET_EDIT_FIELDS = (
    "dragCx", "CxK", "timeFire", "loadFactorMax", "force", "finsLatAccel",
    "timeFire1", "force1",
    "mass", "massEnd", "endSpeed", "startSpeed", "machMax", "maxSpeed",
    "maxDistance", "rangeMax", "timeLife", "explosiveMass",
    "warheadMass", "maxDeltaAngle", "caliber", "length",
)

# 导引头相关字符串字段（guidanceType=寻的方式 optical/radar/saclos/laser/sns，
# guidanceSfx=锁定/跟踪告警音）。set_rocket 会自动按类型写 str。
ROCKET_STR_FIELDS = ("guidanceType", "guidanceSfx")

# 导引头（guidance 块）可编辑标量：seeker 子块通用字段。
SEEKER_FIELDS = ("rangeMax", "fov", "gateWidth", "lockAngleMax", "angleMax", "rateMax",
                 "minAngleToSun", "sideLobesAttenuation", "angleGateRate", "lockDistance",
                 "prolongationTimeMax", "targetRadiusMin")

# guidance 块顶层（seeker 外）可编辑标量。
GUIDANCE_TOP_FIELDS = ("breakLockMaxTime", "warmUpTime", "workTime", "lockTimeOut")


def seeker_summary(rnode):
    """guidance 块 → 扁平 dict（顶层标量 + 各 seeker 子块标量；同名键先到先得）。"""
    out = {}
    gd = first(rnode, "guidance")
    if not isinstance(gd, dict):
        return out
    for k in gd.keys():
        v = first(gd, k)
        if isinstance(v, dict):
            continue
        out[str(k)] = num_plain(getattr(v, "value", v))
    for sk in ("radarSeeker", "opticalSeeker", "laserSeeker", "inertialGuidance"):
        s = first(gd, sk)
        if isinstance(s, dict):
            for k in s.keys():
                v = first(s, k)
                if isinstance(v, dict):
                    continue
                if str(k) not in out:
                    out[str(k)] = num_plain(getattr(v, "value", v))
    return out


def set_seeker(rnode, fields):
    """旧扁平导引头写入（兼容）：先按 guidance 顶层标量匹配，再按 seeker 子块匹配；
    值按现有叶子类型写（bool/int/float/str），不再一律 set_float；支持 `guidance.*` 点分路径。
    （修正：lockDistance/angleGateRate 等顶层字段以前被当子块找导致写不进/报错。）"""
    wrote = []
    gd = first(rnode, "guidance")
    if not isinstance(gd, dict):
        return wrote
    for f, v in (fields or {}).items():
        if v in (None, ""):
            continue
        key = str(f)
        if key.startswith("guidance."):
            wrote.extend(set_seeker_detail(rnode, {key: v}))
            continue
        # ① guidance 顶层标量（lockDistance / angleGateRate / warmUpTime ...）
        tv = first(gd, key)
        if tv is not None and not isinstance(tv, dict):
            _sd_set_leaf(gd, key, v)
            wrote.append(key)
            continue
        # ② 第一个含该标量的 seeker 子块
        done = False
        for sk in ("radarSeeker", "opticalSeeker", "laserSeeker", "inertialGuidance"):
            sb = first(gd, sk)
            if isinstance(sb, dict):
                sv = first(sb, key)
                if sv is not None and not isinstance(sv, dict):
                    _sd_set_leaf(sb, key, v)
                    wrote.append(key)
                    done = True
                    break
        if not done:
            raise KeyError(f"不支持的导引头字段 {f}")
    return wrote


# ===================================================================== 导引头细化（按 seeker 类型 / 对空 vs 对地）
# 实测 dump（us_aim_120c_7 / su_kh_31p_l_111 / us_aim9l_sidewinder / us_agm_65b/d /
# us_hellfire_agm_114_k）：guidance 块按 seeker 子块分型，字段集不同：
#   radarSeeker    对空(AAM)有 dopplerSpeed/distance/dopplerSpeedGate/distGate/transmitter/receiver；
#                  对地反辐射(ARM)有 groundVehiclesAsTarget/targetSignatureType=radarIntercept 等。
#   opticalSeeker  对空红外 designationSourceType=sensor/radar/helmet；对地电视/红外
#                  targetSignatureType=optic/infraRed + groundVehiclesAsTarget/surfaceAsTarget/boundaryTrack。
#   laserSeeker    激光半主动（地狱火）：range/rangeMax/fov/filterAlpha/filterBetta。
#   inertialGuidance 惯导：inertialNavigationDriftSpeed/datalink。
# 字段路径用「点分」相对 rocket 块（guidance.<seeker>.<...>），只改叶子，不换整块。
# 类型 kind ∈ float/int/bool/str。
SEEKER_DETAIL_SPECS = (
    # ---- guidance 顶层（所有制导共用的一部分）----
    ("guidance.warmUpTime", "预热时间 warmUpTime", "s", "float"),
    ("guidance.workTime", "工作时间 workTime", "s", "float"),
    ("guidance.breakLockMaxTime", "脱锁最大时间 breakLockMaxTime", "s", "float"),
    ("guidance.lockTimeOut", "锁定超时 lockTimeOut", "s", "float"),
    ("guidance.lockDistance", "锁定距离 lockDistance", "m", "float"),
    ("guidance.launchSector", "发射扇区 launchSector", "°", "float"),
    ("guidance.controlConeFov", "控制锥视场 controlConeFov", "°", "float"),
    ("guidance.acquisitionTime", "截获时间 acquisitionTime", "s", "float"),
    ("guidance.inertialNavigationDriftSpeed", "惯导漂移速度 inertialNavigationDriftSpeed", "", "float"),
    ("guidance.uncageBeforeLaunch", "发射前解锁 uncageBeforeLaunch", "", "bool"),
    ("guidance.lockAfterLaunch", "发射后锁定 lockAfterLaunch", "", "bool"),
    ("guidance.useTargetVel", "使用目标速度 useTargetVel", "", "bool"),
    ("guidance.reacquireTarget", "重新截获 reacquireTarget", "", "bool"),
    ("guidance.inertialNavigation", "惯性导航 inertialNavigation", "", "bool"),
    ("guidance.disableTOFInHud", "HUD 禁用飞行时间 disableTOFInHud", "", "bool"),
    ("guidance.permanentlyActivated", "常开 permanentlyActivated", "", "bool"),
    ("guidance.beamRider", "驾束制导 beamRider", "", "bool"),
    # ---- radarSeeker ----
    ("guidance.radarSeeker.band", "工作频段 band", "", "int"),
    ("guidance.radarSeeker.active", "主动雷达 active（false=半主动）", "", "bool"),
    ("guidance.radarSeeker.angleGateRate", "角门速率 angleGateRate", "°/s", "float"),
    ("guidance.radarSeeker.prolongationTimeMax", "最大延长锁定 prolongationTimeMax", "s", "float"),
    ("guidance.radarSeeker.sideLobesAttenuation", "旁瓣衰减 sideLobesAttenuation", "dB", "float"),
    ("guidance.radarSeeker.lockAngleMax", "最大锁定角 lockAngleMax", "°", "float"),
    ("guidance.radarSeeker.angleMax", "最大跟踪角 angleMax", "°", "float"),
    ("guidance.radarSeeker.rateMax", "最大跟踪速率 rateMax", "°/s", "float"),
    ("guidance.radarSeeker.groundVehiclesAsTarget", "地面车辆为目标 groundVehiclesAsTarget", "", "bool"),
    ("guidance.radarSeeker.aircraftAsTarget", "飞机为目标 aircraftAsTarget", "", "bool"),
    ("guidance.radarSeeker.groundClutter", "地面杂波抑制 groundClutter", "", "bool"),
    ("guidance.radarSeeker.useTargetId", "使用目标编号 useTargetId", "", "bool"),
    ("guidance.radarSeeker.targetSignatureType", "目标信号类型 targetSignatureType", "", "str"),
    ("guidance.radarSeeker.transmitter.power", "发射功率 transmitter.power", "W", "float"),
    ("guidance.radarSeeker.transmitter.antenna.angleHalfSens", "发射天线半敏感角", "°", "float"),
    ("guidance.radarSeeker.transmitter.antenna.sideLobesSensitivity", "发射天线旁瓣敏感度", "dB", "float"),
    ("guidance.radarSeeker.receiver.rcs", "接收 RCS receiver.rcs", "m²", "float"),
    ("guidance.radarSeeker.receiver.range", "接收距离 receiver.range", "m", "float"),
    ("guidance.radarSeeker.receiver.rangeMax", "接收最大距离 receiver.rangeMax", "m", "float"),
    ("guidance.radarSeeker.receiver.timeGainControl", "时间增益控制 timeGainControl", "", "bool"),
    ("guidance.radarSeeker.receiver.antenna.angleHalfSens", "接收天线半敏感角", "°", "float"),
    ("guidance.radarSeeker.receiver.antenna.sideLobesSensitivity", "接收天线旁瓣敏感度", "dB", "float"),
    ("guidance.radarSeeker.dopplerSpeed.presents", "多普勒速度存在 dopplerSpeed.presents", "", "bool"),
    ("guidance.radarSeeker.dopplerSpeed.minValue", "多普勒速度最小", "", "float"),
    ("guidance.radarSeeker.dopplerSpeed.maxValue", "多普勒速度最大", "", "float"),
    ("guidance.radarSeeker.dopplerSpeed.width", "多普勒速度宽度", "", "float"),
    ("guidance.radarSeeker.dopplerSpeed.refWidth", "多普勒参考宽度", "", "float"),
    ("guidance.radarSeeker.dopplerSpeed.signalWidthMin", "多普勒最小信号宽度", "", "float"),
    ("guidance.radarSeeker.distance.presents", "距离存在 distance.presents", "", "bool"),
    ("guidance.radarSeeker.distance.minValue", "距离最小", "m", "float"),
    ("guidance.radarSeeker.distance.maxValue", "距离最大", "m", "float"),
    ("guidance.radarSeeker.distance.width", "距离宽度", "m", "float"),
    ("guidance.radarSeeker.distance.refWidth", "距离参考宽度", "m", "float"),
    ("guidance.radarSeeker.distance.signalWidthMin", "距离最小信号宽度", "m", "float"),
    ("guidance.radarSeeker.dopplerSpeedGate.filterAlpha", "多普勒门滤波α", "", "float"),
    ("guidance.radarSeeker.dopplerSpeedGate.filterBetta", "多普勒门滤波β", "", "float"),
    ("guidance.radarSeeker.dopplerSpeedGate.dopplerSpeedGateSearchRange", "多普勒门搜索范围", "", "float"),
    ("guidance.radarSeeker.distGate.filterAlpha", "距离门滤波α", "", "float"),
    ("guidance.radarSeeker.distGate.filterBetta", "距离门滤波β", "", "float"),
    ("guidance.radarSeeker.distGate.distGateSearchRange", "距离门搜索范围", "m", "float"),
    # ---- opticalSeeker（红外 / 电视 / 光学）----
    ("guidance.opticalSeeker.rangeMax", "最大探测距离 rangeMax", "m", "float"),
    ("guidance.opticalSeeker.rangeSurface", "对地最大距离 rangeSurface", "m", "float"),
    ("guidance.opticalSeeker.fov", "视场角 fov", "°", "float"),
    ("guidance.opticalSeeker.minAngleToSun", "最小太阳角 minAngleToSun", "°", "float"),
    ("guidance.opticalSeeker.lockAngleMax", "最大锁定角 lockAngleMax", "°", "float"),
    ("guidance.opticalSeeker.angleMax", "最大跟踪角 angleMax", "°", "float"),
    ("guidance.opticalSeeker.rateMax", "最大跟踪速率 rateMax", "°/s", "float"),
    ("guidance.opticalSeeker.prolongationTimeMax", "最大延长锁定", "s", "float"),
    ("guidance.opticalSeeker.targetRadiusMin", "最小目标半径 targetRadiusMin", "", "float"),
    ("guidance.opticalSeeker.groundVehiclesAsTarget", "地面车辆为目标", "", "bool"),
    ("guidance.opticalSeeker.surfaceAsTarget", "地面为目标 surfaceAsTarget", "", "bool"),
    ("guidance.opticalSeeker.boundaryTrack", "边界跟踪 boundaryTrack", "", "bool"),
    ("guidance.opticalSeeker.targetSignatureType", "目标信号类型 targetSignatureType（optic/infraRed）", "", "str"),
    ("guidance.opticalSeeker.rangeBand0", "频段0探测距离 rangeBand0", "m", "float"),
    ("guidance.opticalSeeker.rangeBand1", "频段1探测距离 rangeBand1", "m", "float"),
    ("guidance.opticalSeeker.rangeBand2", "频段2探测距离 rangeBand2", "m", "float"),
    ("guidance.opticalSeeker.rangeBand3", "频段3探测距离 rangeBand3", "m", "float"),
    ("guidance.opticalSeeker.rangeBand4", "频段4探测距离 rangeBand4", "m", "float"),
    ("guidance.opticalSeeker.rangeBand5", "频段5探测距离 rangeBand5", "m", "float"),
    ("guidance.opticalSeeker.rangeBand6", "频段6探测距离 rangeBand6", "m", "float"),
    ("guidance.opticalSeeker.rangeBand7", "频段7探测距离 rangeBand7", "m", "float"),
    ("guidance.opticalSeeker.rangeBand8", "频段8探测距离 rangeBand8", "m", "float"),
    # ---- laserSeeker（激光半主动）----
    ("guidance.laserSeeker.range", "探测距离 range", "m", "float"),
    ("guidance.laserSeeker.rangeMax", "最大探测距离 rangeMax", "m", "float"),
    ("guidance.laserSeeker.fov", "视场角 fov", "°", "float"),
    ("guidance.laserSeeker.lockAngleMax", "最大锁定角 lockAngleMax", "°", "float"),
    ("guidance.laserSeeker.angleMax", "最大跟踪角 angleMax", "°", "float"),
    ("guidance.laserSeeker.rateMax", "最大跟踪速率 rateMax", "°/s", "float"),
    ("guidance.laserSeeker.prolongationTimeMax", "最大延长锁定", "s", "float"),
    ("guidance.laserSeeker.filterAlpha", "滤波α filterAlpha", "", "float"),
    ("guidance.laserSeeker.filterBetta", "滤波β filterBetta", "", "float"),
    # ---- inertialGuidance（惯导）----
    ("guidance.inertialGuidance.inertialNavigationDriftSpeed", "惯导漂移速度", "", "float"),
    ("guidance.inertialGuidance.datalink", "数据链 datalink", "", "bool"),
)


def _get_dotted(node, path):
    """按点分路径取节点（相对 node，逐级 first()）。不存在返回 None。"""
    cur = node
    for seg in path.split("."):
        cur = first(cur, seg) if isinstance(cur, dict) else None
        if cur is None:
            return None
    return cur


def _set_dotted(node, path, value, kind):
    """按点分路径写叶子（只改叶子）。父节点中途缺失则报错。"""
    segs = path.split(".")
    parent = node
    for seg in segs[:-1]:
        nxt = first(parent, seg)
        if not isinstance(nxt, dict):
            raise KeyError(f"路径 {path} 在 {seg} 处不存在")
        parent = nxt
    leaf = segs[-1]
    if kind == "bool":
        set_bool(parent, leaf, bool(value))
    elif kind == "int":
        set_int(parent, leaf, int(float(value)))
    elif kind == "str":
        set_str(parent, leaf, str(value))
    else:
        set_float(parent, leaf, float(value))


# ===== C（fix270）：导引头/制导参数全量 schema 导出（按 guidance 块，不靠手写白名单）=====
_SD_GROUP_CN = {
    "top": "顶层参数（guidance）",
    "radarSeeker": "雷达导引头 radarSeeker",
    "opticalSeeker": "光学/红外/电视导引头 opticalSeeker",
    "laserSeeker": "激光导引头 laserSeeker",
    "inertialGuidance": "惯性导航 inertialGuidance",
    "guidanceAutopilot": "自动驾驶仪 guidanceAutopilot",
    "selfHomingAutopilot": "自动导引 selfHomingAutopilot",
    "lineOfSightAutopilot": "视线指令 lineOfSightAutopilot",
    "orientationAutopilot": "姿态控制 orientationAutopilot",
    "propulsionAutopilot": "动力段控制 propulsionAutopilot",
    "table0": "射程/时间表 table0", "table1": "射程/时间表 table1",
    "table2": "射程/时间表 table2", "table3": "射程/时间表 table3",
    "table4": "射程/时间表 table4",
}
_SD_GROUP_ORDER = ["top", "opticalSeeker", "radarSeeker", "laserSeeker", "inertialGuidance",
                   "guidanceAutopilot", "selfHomingAutopilot", "lineOfSightAutopilot",
                   "orientationAutopilot", "propulsionAutopilot",
                   "table0", "table1", "table2", "table3", "table4"]
_SD_SPEC = {p: (label, unit, kind) for p, label, unit, kind in SEEKER_DETAIL_SPECS}
_SD_EXTRA_LABELS = {
    "launchAngleMax": ("发射角上限 launchAngleMax", "°"),
    "launchDistanceRange": ("发射距离范围 launchDistanceRange", "m"),
    "range": ("射程范围 range", "m"),
    "rangeMax": ("最大距离 rangeMax", "m"),
    "rangeMin": ("最小距离 rangeMin", "m"),
    "rangeSurface": ("对地距离 rangeSurface", "m"),
    "designationSourceType": ("指示来源类型 designationSourceType", ""),
    "constantDesignationSourceType": ("固定指示来源 constantDesignationSourceType", ""),
    "designationError": ("指示误差 designationError", ""),
    "positionError": ("位置误差 positionError", ""),
    "lockMode": ("锁定模式 lockMode", ""),
    "lockOnAfterLaunch": ("发射后锁定 lockOnAfterLaunch", ""),
    "inertialNavigationMandatory": ("惯导必需 inertialNavigationMandatory", ""),
    "enableLoftWithoutLock": ("无锁抛射 enableLoftWithoutLock", ""),
    "hasBallisticComputerAssist": ("弹道计算机辅助 hasBallisticComputerAssist", ""),
    "hasTimeToHitTimer": ("命中时间计时 hasTimeToHitTimer", ""),
    "showSeekerZone": ("显示导引头区 showSeekerZone", ""),
    "aimFromBody": ("从车体瞄准 aimFromBody", ""),
    "allowCCRP": ("允许 CCPR allowCCRP", ""),
    "applyExtraDifficultyParameters": ("附加难度参数 applyExtraDifficultyParameters", ""),
    "useThrustVectoring": ("推力矢量 useThrustVectoring", ""),
    "useTrippleClickLockInTpv": ("第三人称三击锁定 useTrippleClickLockInTpv", ""),
    "orientationAutopilotLeadingMult": ("姿态前置系数 orientationAutopilotLeadingMult", ""),
    "beaconBand": ("信标频段 beaconBand", ""),
    "afterLaunchSpeedUp": ("发射后加速 afterLaunchSpeedUp", "m/s"),
    "targetSignatureType": ("目标信号类型 targetSignatureType", ""),
    "groundVehiclesAsTarget": ("地面车辆为目标 groundVehiclesAsTarget", ""),
    "surfaceAsTarget": ("地面为目标 surfaceAsTarget", ""),
    "aircraftAsTarget": ("飞机为目标 aircraftAsTarget", ""),
    "boundaryTrack": ("边界跟踪 boundaryTrack", ""),
    "rangeBand0": ("频段0探测距离 rangeBand0", "m"),
    "rangeBand1": ("频段1探测距离 rangeBand1", "m"),
    "rangeBand2": ("频段2探测距离 rangeBand2", "m"),
    "rangeBand3": ("频段3探测距离 rangeBand3", "m"),
    "rangeBand6": ("频段6探测距离 rangeBand6", "m"),
    "rangeBand7": ("频段7探测距离 rangeBand7", "m"),
    "rangeBand8": ("频段8探测距离 rangeBand8", "m"),
    "targetRadiusMin": ("最小目标半径 targetRadiusMin", ""),
    "allowOffsetAim": ("允许偏置瞄准 allowOffsetAim", ""),
    "arretAngles": ("停锁角 arretAngles", ""),
    "bandMaskToReject": ("频段掩码 bandMaskToReject", ""),
    "scanHalfSector": ("扫描半扇区 scanHalfSector", "°"),
    "scanPeriod": ("扫描周期 scanPeriod", "s"),
    "signalRelRejectedTreshold": ("相对拒绝阈值 signalRelRejectedTreshold", ""),
    "targetsResolution": ("目标分辨率 targetsResolution", ""),
    "rejectionReactionTime": ("拒绝反应时间 rejectionReactionTime", "s"),
    "windAngleMax": ("风偏角上限 windAngleMax", "°"),
    "filterAlpha": ("滤波 α filterAlpha", ""),
    "filterBetta": ("滤波 β filterBetta", ""),
    "designationSourceTypeMask": ("指示来源掩码 designationSourceTypeMask", ""),
    "mandatoryDesignationSources": ("必需指示来源 mandatoryDesignationSources", ""),
    "active": "主动雷达：true=导弹自己发射；缺省 false（semiActive 缺省取反值 → 进半主动分支）",
    "semiActive": ("半主动 semiActive", ""),
    "useTargetId": ("使用目标编号 useTargetId", ""),
    "multipathEffect": ("多径效应 multipathEffect", ""),
    "sideLobesAttenuation": ("旁瓣衰减 sideLobesAttenuation", "dB"),
    "dopplerSpeedGateSearchRange": ("多普勒门搜索范围", ""),
    "distGateSearchRange": ("距离门搜索范围", "m"),
    "limitTimeOut": ("门限超时 limitTimeOut", "s"),
    "rateLimit": ("速率限制 rateLimit", ""),
    "propNavMult": ("比例导引系数 propNavMult", ""),
    "baseIndSpeed": ("基准指示速度 baseIndSpeed", ""),
    "reqAccelMax": ("最大需求过载 reqAccelMax", ""),
    "reqCrossVelRationMax": ("最大横向速度比 reqCrossVelRationMax", ""),
    "timeOut": ("超时 timeOut", "s"),
    "targetMach": ("目标马赫 targetMach", ""),
    "fighterMach": ("载机马赫 fighterMach", ""),
    "altitude": ("高度 altitude", "m"),
    "rangeMaxAltDiff": ("最大距离高度差 rangeMaxAltDiff", "m"),
    "timeMax": ("最大时间 timeMax", "s"),
    "timeMaxAltDiff": ("最大时间高度差 timeMaxAltDiff", "s"),
    "targetMach2Mult": ("目标马赫平方系数 targetMach2Mult", ""),
    "altDiff": ("高度差 altDiff", "m"),
    "loftEnabled": ("抛射 loftEnabled", ""),
    "loftElevation": ("抛射仰角 loftElevation", ""),
    "loftTargetElevation": ("目标抛射仰角 loftTargetElevation", ""),
    "loftAngleToAccelMult": ("抛射角→过载系数 loftAngleToAccelMult", ""),
    "loftTargetOmegaMax": ("目标抛射角速度 loftTargetOmegaMax", ""),
    "accelControlProp": ("过载控制比例 accelControlProp", ""),
    "accelControlIntg": ("过载控制积分 accelControlIntg", ""),
    "accelControlIntgLim": ("过载控制积分限 accelControlIntgLim", ""),
    "accelControlDiff": ("过载控制微分 accelControlDiff", ""),
    "emissionProfile": ("热诱弹辐射曲线 emissionProfile", ""),
    "emission2": ("辐射曲线标度 emission2", ""),
    "timeToHitToGain0": ("命中时间增益 timeToHitToGain0", ""),
    "timeToHitToGain1": ("命中时间增益 timeToHitToGain1", ""),
    "timeToHitToGain2": ("命中时间增益 timeToHitToGain2", ""),
    "pid0": ("PID0", ""), "pid1": ("PID1", ""), "pid2": ("PID2", ""), "pid3": ("PID3", ""),
}
_SD_ENUMS = {
    "targetSignatureType": ["infraRed", "optic", "radarIntercept"],
    "designationSourceType": ["sensor", "camera", "ins", "radar", "radarSs", "helmet"],
    "constantDesignationSourceType": ["sensor", "camera", "ins", "radar", "radarSs", "helmet"],
}


def _sd_labels(path):
    last = path.rsplit(".", 1)[-1]
    if ".pid" in path:   # fix299：AIM-120 等的 PID 参数表（pid0/pid1 下 prop/intg/diff/intgLim/time）
        _pl = {"prop": ("PID 比例 P prop", ""), "intg": ("PID 积分 I intg", ""),
               "diff": ("PID 微分 D diff", ""), "intgLim": ("PID 积分限幅 intgLim", ""),
               "time": ("PID 参数表时间点 time", "s")}
        if last in _pl:
            return _pl[last]
    if path in _SD_SPEC:
        lab, unit, _k = _SD_SPEC[path]
        return lab, unit
    if last in _SD_EXTRA_LABELS:
        lab, unit = _SD_EXTRA_LABELS[last]
        return lab, unit
    if last in _SD_AERO_LABELS:
        return _SD_AERO_LABELS[last]
    if last.startswith("CyMachMult"):
        return ("升力-马赫倍率曲线点 " + last, "（马赫, 倍率）")
    if last.startswith("pid"):
        return last, ""
    return last, ""


def _sd_plain(v):
    """blk 叶子（Bool/Int/Float/Str/FloatN/IntN）→ JSON 值；Bool 是 int 子类，须按类名判。"""
    cn = type(v).__name__
    if cn == "Bool":
        return bool(int(v))
    if isinstance(v, (tuple, list)):
        return [num_plain(x) for x in v]
    return num_plain(v)


def _sd_kind(path, node):
    """按**节点类型**判 kind（Bool 是 int 子类、Str 是 str 子类，不能用 isinstance 判 bool/int）。"""
    last = path.rsplit(".", 1)[-1]
    cn = type(node).__name__
    if cn == "Bool":
        return "bool"
    if cn == "Int":
        return "int"
    if cn == "Float":
        return "float"
    if cn in ("Str", "Name"):
        return "enum" if last in _SD_ENUMS else "str"
    if isinstance(node, (tuple, list)):
        return "array"
    val = node
    if isinstance(val, bool):
        return "bool"
    if isinstance(val, int):
        return "int"
    if isinstance(val, float):
        return "float"
    if isinstance(val, str):
        return "enum" if last in _SD_ENUMS else "str"
    return "str"


# ===================================================================== fix299：导弹气动（rocket 块）简易/详细 + 字段中文说明
# 气动字段在 rocket 块（不是 guidance）：实测 732 个 rocketguns 里的分布见 KB §93。
# 简易档 = 常用关键项（只列该弹实际有的）；详细档 = 全部气动叶子（含 CyMachMult* 马赫曲线点等）。
# 说明文字来自社区逆向整理（贴吧“熊孩子skyking”帖），部分公式/数值有误差 → 以包内 blk 为准。
_SD_AERO_SIMPLE = (
    "dragCx", "CxK", "CyK", "CyMaxAoA", "wingAreaMult",
    "finsAoaHor", "finsAoaVer", "finsLatAccel", "distFromCmToStab",
)
_SD_AERO_KEYS = set(_SD_AERO_SIMPLE) | {
    "CxAoA", "brakeCxK", "maxDeltaAngle", "loadFactorMax", "machMax",
    "rollStabilization", "rollStabilizationDelay",
    "stabilityThreshold", "stabilityCaliberToArmorThreshold",
    "stabilityReductionAfterRicochet", "stabilityReductionAfterPenetration",
    "caliber", "length", "damageCaliber", "CyMachMult", "stability",
}
_SD_AERO_LABELS = {
    "dragCx": ("基础阻力系数 dragCx", ""),
    "CxK": ("阻力系数 K CxK", ""),
    "CyK": ("升力系数 CyK", ""),
    "CyMaxAoA": ("升力折返阈值 CyMaxAoA（不是角度）", ""),
    "CxAoA": ("迎角附加阻力 CxAoA", ""),
    "brakeCxK": ("制动/减速阻力 brakeCxK", ""),
    "wingAreaMult": ("翼面积倍率 wingAreaMult", "×"),
    "finsAoaHor": ("舵面虚拟偏置系数 finsAoaHor", "rad"),
    "finsAoaVer": ("舵面虚拟偏置系数 finsAoaVer", "rad"),
    "finsLatAccel": ("舵面偏置限幅系数 finsLatAccel", ""),
    "distFromCmToStab": ("质心到稳定面距离 distFromCmToStab", "m"),
    "maxDeltaAngle": ("初始最大偏角 maxDeltaAngle", "rad"),
    "loadFactorMax": ("可承受过载上限 loadFactorMax", "G"),
    "machMax": ("最大马赫 machMax", ""),
    "rollStabilization": ("滚转稳定 rollStabilization", ""),
    "rollStabilizationDelay": ("滚转稳定延迟 rollStabilizationDelay", "s"),
    "stabilityThreshold": ("稳定性阈值 stabilityThreshold", ""),
    "stabilityCaliberToArmorThreshold": ("稳定性口径/装甲阈值", ""),
    "stabilityReductionAfterRicochet": ("跳弹后稳定性衰减", ""),
    "stabilityReductionAfterPenetration": ("穿透后稳定性衰减", ""),
    "caliber": ("口径 caliber", "m"),
    "length": ("弹长 length", "m"),
    "damageCaliber": ("伤害口径 damageCaliber", "m"),
}
# 字段中文说明（按叶字段名；CyMachMult* 前缀特殊处理）。只用于 tooltip/字段说明，不改任何取值/写入。
_SD_DESC = {
    # ---- 链路 / INS / 状态机（guidance 顶层）----
    "lockTimeOut": "发射后经过这段时间（判断为严格大于）导引头才进入主动搜索/开锁；R-77-1 与 AIM-120 均为 0.75 s",
    "trackResetTimeMax": "角状态重建阈值：丢失时间超过它（常 1 s）后角速率从零种子重新初始化；未超过则沿用原观测器状态（trackResetTimeMax）",
    "lockDistance": "导引头允许进入主动搜索/锁定的距离条件（不是雷达最大探测距离）；R-77-1 16 km、AIM-120 20 km",
    "prolongationTimeMax": "无新测量时允许继续用预测（Held）制导的上限：累计丢失 < 它仍可预测，超过即真失锁回 mode2；R-77-1 / AIM-120 = 1 s、AIM-9M / AAM-3 = 3 s",
    "inertialNavigation": "惯性导航（INS）中制导：发射后按载机指示/缓存的目标位置与速度外推预测，载机暂时不给新数据也能继续",
    "inertialNavigationDriftSpeed": "INS 预测的目标状态漂移速度（时间越久外推误差越大）",
    "inertialNavigationMandatory": "强制使用惯导中制导（不满足则不允许发射/锁定）",
    "useTargetVel": "PN 是否使用目标速度/闭合速度估计（vg=W×(nR)+nD）；关掉则用导弹自身速度当 vg",
    "uncageBeforeLaunch": "发射前即可解锁导引头（先锁定、后发射）；与 lockAfterLaunch（发射后才锁）相对",
    "lockAfterLaunch": "发射后才允许锁定（LOAL）；与 uncageBeforeLaunch 相对",
    "reacquireTarget": "失锁后允许重新搜索并复锁（mode4 重试）",
    "warmUpTime": "导引头预热时间（发射前/启动需要的时间）",
    "workTime": "导引头工作时间（超过后停止工作）",
    "breakLockMaxTime": "脱锁允许的最长时间",
    "acquisitionTime": "截获目标所需时间",
    "launchSector": "允许发射的扇区角",
    "controlConeFov": "控制锥视场（制导指令有效范围）",
    "designationSourceType": "目标指示来源类型（sensor/camera/ins/radar/radarSs/helmet）",
    "constantDesignationSourceType": "固定目标指示来源类型",
    "designationError": "指示误差",
    "positionError": "位置误差",
    "lockMode": "锁定模式",
    "lockOnAfterLaunch": "发射后锁定标志（LOAL）",
    "enableLoftWithoutLock": "无锁时也允许抛射（Loft）",
    "hasBallisticComputerAssist": "弹道计算机辅助",
    "hasTimeToHitTimer": "显示命中时间计时",
    "showSeekerZone": "显示导引头作用区",
    "aimFromBody": "从车体瞄准",
    "applyExtraDifficultyParameters": "附加难度参数",
    "useThrustVectoring": "使用推力矢量",
    "afterLaunchSpeedUp": "发射后加速（m/s）",
    # ---- 雷达/半主动搜索门 & 回波检测 ----
    "range": "搜索/锁定距离门范围（m）",
    "rangeMax": "最大距离（m）",
    "rangeMin": "最小距离（m）",
    "rangeSurface": "对地距离（m）",
    "launchAngleMax": "发射角上限",
    "launchDistanceRange": "发射距离范围",
    "lockAngleMax": "最大锁定角（目标偏离天线轴多少度内可锁）",
    "angleMax": "最大跟踪角（跟踪时允许的最大偏角）",
    "rateMax": "机构最大跟踪角速率（°/s）；和 angleGateRate（角误差门）不是一回事；也不是所有角状态更新的绝对上限",
    "angleGateRate": "角误差门：|ei| ≤ angleGateRate×dt 的测量方向才被接受（不是角限幅/角速率上限）。R-77-1 / AIM-120 = 30°/s",
    "angleHalfSens": "天线半敏感角（波束半宽，影响增益/偏角衰减）",
    "sideLobesAttenuation": "旁瓣衰减（dB，抑制旁瓣回波/干扰）",
    "distGateSearchRange": "距离门搜索范围（m，主动搜索时距离门可扫的范围）",
    "dopplerSpeedGateSearchRange": "多普勒速度门搜索范围（速度门可扫范围）",
    "signalWidthMin": "回波信号最小宽度门限（太窄的回波不算有效测量）",
    "limitTimeOut": "距离/速度门限超时",
    "fov": "导引头视场角（全角）：加载后 /2 得半角；fov 3.6° → 半角 1.8°（不是左右各 3.6°）",
    "gateWidth": "跟踪门宽度（全角、下限）：缺省 90° 比 fov 上限还大 → 实际停在 FOV 上限（AIM-9M / AAM-3 不会自动缩门）；只有搜索/指示初始化才重新打开",
    "targetRadiusMin": "最小目标半径（过小目标/杂波门限）",
    "targetSignatureType": "目标信号类型（infraRed 红外 / optic 光学 / radarIntercept 雷达反射）",
    "groundVehiclesAsTarget": "以地面车辆为目标",
    "surfaceAsTarget": "以地面/水面为目标",
    "aircraftAsTarget": "以飞机为目标",
    "groundClutter": "地面杂波抑制",
    "useTargetId": "使用目标编号",
    "multipathEffect": "多径效应（低空目标回波经地面反射造成角度/距离偏差）",
    "windAngleMax": "风偏角上限",
    "scanHalfSector": "扫描半扇区（雷达搜索左右扫的角度）",
    "scanPeriod": "扫描周期（s）",
    "semiActive": "半主动（SARH，需外部照射）",
    "targetsResolution": "目标分辨率",
    "filterAlpha": "Alpha-Beta 滤波 α（新测量修正比例；越大越跟新测量）",
    "filterBetta": "Alpha-Beta 滤波 β（速度/角速率修正比例）",
    "rateLimit": "速率限制（Alpha-Beta 滤波/角速率预测的上限，防丢测后预测发散）",
    "designationSourceTypeMask": "指示来源掩码",
    "mandatoryDesignationSources": "必需指示来源",
    "arretAngles": "停锁角",
    "allowOffsetAim": "允许偏置瞄准",
    "boundaryTrack": "边界跟踪",
    "beaconBand": "信标频段",
    "reloadTime": "装填/换弹时间（秒）",
    # ---- 红外导引头（IR）----
    "emissionProfile": "热诱弹/热源辐射梯形曲线 [上升, 峰值, 下降]（加载时前面补 0）：普通 0.4,4,4.4；BOL 0.75,1.65,1.8（峰值平台数秒）",
    "emission2": "第二辐射曲线/内部标度（热诱弹分 band 曲线的标度系数）",
    "bandMaskToReject": "拒斥频段位掩码（AIM-9M / AAM-3 = 4 → band2）：先给每个目标选最强 band 再和掩码比对；不是直接判断「是不是热诱弹」",
    "rejectionReactionTime": "拒斥反应时间（s）：比例持续超阈值的时间严格大于它，本轮测量才失败（AIM-9M 0.02、AAM-3 0）；不是固定闭眼时长",
    "signalRelRejectedTreshold": "拒斥阈值：被拒信号 / 当前聚合总信号 严格大于它才累计拒斥（AIM-9M 0.1、AAM-3 0.001）；比例回落即清零",
    "rangeBand0": "频段0 探测距离（红外各波段作用距离）",
    "rangeBand1": "频段1 探测距离（红外各波段作用距离）",
    "rangeBand2": "频段2 探测距离（红外各波段作用距离）",
    "rangeBand3": "频段3 探测距离（红外各波段作用距离）",
    "rangeBand4": "频段4 探测距离（红外各波段作用距离）",
    "rangeBand5": "频段5 探测距离（红外各波段作用距离）",
    "rangeBand6": "频段6 探测距离（红外各波段作用距离）",
    "rangeBand7": "频段7 探测距离（红外各波段作用距离）",
    "rangeBand8": "频段8 探测距离（红外各波段作用距离）",
    "minAngleToSun": "最小太阳角（太阳太近会致盲/丢跟踪）",
    # ---- PN / Loft / PID（guidanceAutopilot 等）----
    "propNavMult": "比例导引系数 N（a=vg×(G·N·W)）；R-77-1 与 AIM-120 均为 6，越大越“追”目标（更耗能量）",
    "reqAccelMax": "PN 请求加速度上限（G；R-77-1 50g、AIM-120 35g）；只是请求上限，实际还受气动/速度/高度限制",
    "regAccelMax": "PN 请求加速度上限（G；R-77-1 50g、AIM-120 35g）；只是请求上限，实际还受气动/速度/高度限制",
    "baseIndSpeed": "PID 增益调度的基准速度（km/h；1800 km/h=500 m/s）；动压补偿 s=(Vbase/VEAS)² 按它算",
    "accelControlProp": "自动驾驶仪 PID 的比例系数 P；有效增益 Kp=P√s（s 为动压补偿，低空低速会放大）",
    "accelControlIntg": "自动驾驶仪 PID 的积分系数 I；有效增益 Ki=I√s，积分项 J 每步 +=Ki·e·dt 并有独立限幅",
    "accelControlDiff": "自动驾驶仪 PID 的微分系数 D；有效增益 Kd=D·s，对加速度误差变化率作阻尼",
    "accelControlIntgLim": "PID 积分项 J 的限幅（正负；防积分饱和）",
    "loftEnabled": "开启 Loft 弹道抬升（发射后先爬高再俯冲，增射程）",
    "loftElevation": "Loft 抛射仰角（R-77-1 24°、AIM-120 22°）；越大弹道越高",
    "loftTargetElevation": "Loft 目标仰角",
    "loftAngleToAccelMult": "Loft 仰角偏差→竖直加速度的系数（R-77-1 17.5、AIM-120 5，m/s² 每 rad）",
    "loftTargetOmegaMax": "Loft 目标仰角变化率上限",
    "orientationAutopilotLeadingMult": "姿态控制前置系数",
    "pid0": "PID0 参数表", "pid1": "PID1 参数表", "pid2": "PID2 参数表", "pid3": "PID3 参数表",
    "targetMach": "目标马赫（弹道表用）",
    "fighterMach": "载机马赫（弹道表用）",
    "altitude": "高度（弹道表用）",
    "altDiff": "高度差（弹道表用）",
    "timeMax": "最大飞行时间",
    "timeMaxAltDiff": "最大时间高度差",
    "rangeMaxAltDiff": "最大距离高度差",
    "targetMach2Mult": "目标马赫平方系数",
    "reqCrossVelRationMax": "最大横向速度比",
    "timeOut": "超时",
    # ---- 气动（rocket 块）----
    "dragCx": "基础阻力系数（0.018 左右）；越小飞行/存速越远（配合 CxK 一起决定阻力）",
    "CxK": "阻力系数 K：CD = CxK·F(M) + CxK·CxAOA_eff·sin²α·H(M)；基础阻力与迎角附加阻力都乘它。R-77-1 1.4、AIM-120 1.225",
    "CyK": "升力中间系数倍率：t=CyK·CyMachMult·sinα（再按 CyMaxAoA 折返）；同时出现在 Kfin 分母。R-77-1 / AIM-120 都是 2.2",
    "CyMaxAoA": "升力折返阈值 C*（不是角度）：t=CyK·CyMachMult·sinα；t>C* 后升力按 2C*−t 折返（t=2C* 时 CL=0）。R-77-1 1.3、AIM-120 1.0；不要当「最大迎角 rad」",
    "CxAoA": "迎角附加阻力系数 CxAOA（全局 9）：CDa=CxK·CxAOA_eff·sin²α·H(M)；applyWingAreaMultToCxAoA=true 时 CxAOA_eff=CxAOA×wingAreaMult²",
    "brakeCxK": "制动/减速阻力系数（打开减速/制动时）",
    "wingAreaMult": "翼面积倍率：同时改 Sw 升力面积、有效力臂 l=distFromCmToStab/wingAreaMult、Kfin——不是单纯「升力乘数」。R-77-1 1.5、AIM-120A 1.745",
    "finsAoaHor": "舵面虚拟来流偏置系数（rad）：δH=uH×finsAoaHor，d_v=normalize(d+δH·ez+δV·ey)；不是舵面最大偏角/失速迎角。R-77-1 0.698132、AIM-120 0.452936",
    "finsAoaVer": "舵面虚拟来流偏置系数（rad）：δV=uV×finsAoaVer；不是舵面最大偏角/失速迎角。R-77-1 0.698132、AIM-120 0.452936",
    "finsLatAccel": "偏置限幅系数（不是直接过载上限）：Kfin=finsLatAccel×g×m0/(Sw×CyK)；g·√(δH²+δV²)>Kfin 时两轴一起缩小。R-77-1 55、AIM-120 35",
    "distFromCmToStab": "质心到稳定面的距离（m）：有效力臂 l=distFromCmToStab/wingAreaMult；R-77-1 0.4",
    "maxDeltaAngle": "初始最大偏角（rad）",
    "loadFactorMax": "可承受过载上限（G；同时影响导弹能否跟得上目标机动）",
    "machMax": "最大马赫数",
    "rollStabilization": "滚转稳定开关",
    "rollStabilizationDelay": "滚转稳定延迟（s）",
    "stabilityThreshold": "稳定性阈值",
    "stabilityCaliberToArmorThreshold": "稳定性口径/装甲阈值",
    "stabilityReductionAfterRicochet": "跳弹后稳定性衰减",
    "stabilityReductionAfterPenetration": "穿透后稳定性衰减",
    "caliber": "口径（m）",
    "length": "弹长（m）",
    "damageCaliber": "伤害口径（m）",
}
# ===================================================================== fix354：导弹调参向导
# 参考《战争雷霆导弹逻辑_楼主发言按楼层整理.docx》（贴吧“熊孩子skyking” 2026-10-26）。
# 只做「按效果找字段」的参考卡片：每项 = [字段 id, 调什么, 参考值（原厂/文档示例）, 建议范围/备注]。
# 字段 id 与 seekerDetail 的 field.id 对应（guidance 顶层用叶名 / seeker 内用叶名；气动用 rocket 叶名）。
_SD_TUNE = {
    "note": "参考《战争雷霆导弹逻辑》（社区逆向，2026-10-26）：数值以包内 blk 为准；一次只小步改一项（±10~20%），改完「保存并安装」再实测。"
            " 转弯链：PN a=vg×(G·N·W) → |a|≤regAccelMax×9.81 → PID（Kp=P√s、Ki=I√s、Kd=D·s）→ δ=u×finsAoa → 气动力矩 → 姿态 → 升力。"
            " 动力段（force/timeFire/mass/massEnd）在「基础参数 / 高级参数」里改：R-77-1 23835 N×7 s、190→119 kg；AIM-120A 两段 26687.5 N×1.4 s + 13346.5 N×5.3 s。",
    "groups": [
        {"id": "agility", "cn": "转弯 / 过载（更灵活）",
         "desc": "PN 请求 → 限幅 → PID → 舵面虚拟来流 → 气动力矩 → 姿态 → 升力；改大不一定更强，先小步。",
         "items": [
             ["propNavMult", "比例导引系数 N（a=vg×(G·N·W)）", "R-77-1 / AIM-120 = 6", "4~8；>10 容易抖、耗能"],
             ["regAccelMax", "PN 请求过载上限（g）", "R-77-1 50 / AIM-120 35", "30~55 g（只是请求上限）"],
             ["finsAoaHor", "水平舵虚拟偏置系数（rad）", "R-77-1 0.698 / AIM-120 0.453", "0.30~0.75 rad（不是角度）"],
             ["finsAoaVer", "垂直舵虚拟偏置系数（rad）", "R-77-1 0.698 / AIM-120 0.453", "0.30~0.75 rad"],
             ["finsLatAccel", "偏置限幅系数 Kfin（非直接过载）", "R-77-1 55 / AIM-120 35", "30~60"],
             ["CyK", "升力中间系数倍率", "R-77-1 2.2 / AIM-120 2.2", "1.8~2.6"],
             ["CyMaxAoA", "升力折返阈值 C*（不是角度）", "R-77-1 1.3 / AIM-120 1.0", "1.0~1.6"],
             ["distFromCmToStab", "质心→稳定面距离（m）", "R-77-1 0.4", "0.30~0.50 m；l=dist/wingAreaMult"],
             ["wingAreaMult", "翼面积倍率（同时改力臂/Kfin）", "R-77-1 1.5 / AIM-120A 1.745", "1.3~1.9（不是单纯升力倍率）"],
             ["accelControlProp", "PID P（固定值弹）", "R-77-1 0.002125", "0.0015~0.003"],
             ["accelControlIntg", "PID I", "R-77-1 0.006481", "0.004~0.010"],
             ["accelControlDiff", "PID D", "R-77-1 0.000023", "0.00001~0.00005"],
             ["accelControlIntgLim", "PID 积分限幅", "1", "0.5~2"],
             ["baseIndSpeed", "PID 速度调度基准（km/h）", "1800（500 m/s）", "1200~2400"],
         ]},
        {"id": "range", "cn": "射程 / 能量（打得更远）",
         "desc": "Loft 负责高抛弹道，CxK/dragCx 决定存速；推力/质量在基础/高级参数里。",
         "items": [
             ["loftEnabled", "Loft 弹道抬升开关", "R-77-1 / AIM-120 开", "开 / 关"],
             ["loftElevation", "Loft 仰角（°）", "R-77-1 24 / AIM-120 22", "18~28°"],
             ["loftAngleToAccelMult", "仰角偏差→竖直加速度系数", "R-77-1 17.5 / AIM-120 5", "3~20"],
             ["CxK", "阻力 K（基础 + 迎角附加阻力）", "R-77-1 1.4 / AIM-120 1.225", "1.0~1.5"],
             ["dragCx", "基础阻力 dragCx", "常见 ~0.018", "0.010~0.030"],
             ["CxAoA", "迎角附加阻力系数 CxAOA", "全局 9", "6~12"],
         ]},
        {"id": "seeker", "cn": "雷达 / 半主动导引头（锁得稳、抗干扰）",
         "desc": "搜索→捕获（Fresh）→跟踪（mode3）→无测量时 Held（≤prolongationTimeMax）→失锁重搜（mode2/4）。",
         "items": [
             ["lockTimeOut", "发射后多久才进主动搜索（严格大于）", "R-77-1 / AIM-120 = 0.75 s", "0.5~1.0 s"],
             ["lockDistance", "进入主动搜索的距离条件（不是最大探测）", "R-77-1 16 km / AIM-120 20 km", "16000~25000 m"],
             ["prolongationTimeMax", "Held 保持上限（无新测量还能预测多久）", "R-77-1 / AIM-120 1 s；红外 3 s", "1~3 s"],
             ["trackResetTimeMax", "角速率重建阈值（超时从零种子重来）", "1 s", "0.5~2 s"],
             ["angleGateRate", "角误差门（|ei|≤angleGateRate×dt 才收）", "30°/s", "25~40°/s"],
             ["rateMax", "机构最大跟踪角速率", "20°/s", "20~40°/s"],
             ["fov", "视场角（全角；3.6°→半角 1.8°）", "3.6°", "2~6°"],
             ["gateWidth", "跟踪门宽度下限（缺省 90°→停在 FOV 上限，不缩门）", "AIM-9M / AAM-3 缺省 90°", "非 90° 才真正收窄"],
             ["filterAlpha", "Alpha-Beta 滤波 α（新测量修正）", "0.25", "0.15~0.35"],
             ["filterBetta", "Alpha-Beta 滤波 β（变化率修正）", "0.03", "0.01~0.08"],
         ]},
        {"id": "ir", "cn": "红外导引头（热诱弹对抗）",
         "desc": "单目标内选最强 band；多目标按信号加权合成方向；拒斥 = 被拒信号/聚合总信号 持续超阈值才「闭眼」。",
         "items": [
             ["bandMaskToReject", "拒斥频段位掩码（band2 = 4）", "AIM-9M / AAM-3 = 4", "4；0=关闭拒斥"],
             ["signalRelRejectedTreshold", "拒斥阈值（被拒/聚合总信号）", "AIM-9M 0.1 / AAM-3 0.001", "0.01~0.3"],
             ["rejectionReactionTime", "拒斥反应时间（持续多久才本轮失败）", "AIM-9M 0.02 s / AAM-3 0", "0~0.1 s"],
             ["prolongationTimeMax", "Held 保持上限", "AIM-9M / AAM-3 = 3 s", "1~3 s"],
             ["fov", "视场角（全角）", "3.6°（半角 1.8°）", "2~6°"],
             ["gateWidth", "跟踪门宽度下限（缺省 90° → 不缩门）", "缺省 90°", "—"],
             ["rangeBand0", "band0 探测距离（平方反比衰减）", "按弹体", "rangeBand0~3"],
         ]},
    ],
}

_SD_DESC_NOTE = ("字段说明来自社区逆向整理（贴吧“熊孩子skyking”帖，2026-10-26）：部分公式/数值有 OCR/推算误差，"
                 "以包内 blk 实际值为准；这里只加说明，不改任何取值/写入逻辑。气动字段在 rocket 块（CxK/CyK/CyMaxAoA/"
                 "wingAreaMult/fins*/distFromCmToStab…），链路/导引头/PN/PID/Loft 在 guidance 块。")


def _sd_desc(path, key):
    """字段中文说明（按叶 key；CyMachMult* 曲线点前缀特判）。没有则 None。"""
    k = str(key or "").rsplit(".", 1)[-1]
    _p = str(path or "")
    if ".pid" in _p:   # fix299：PID 参数表（按发射年龄插值）
        _pd = {"prop": "PID 参数表比例项 P（按发射年龄插值；AIM-120 等用它代替固定 accelControlProp）",
               "intg": "PID 参数表积分项 I（按发射年龄插值）",
               "diff": "PID 参数表微分项 D（按发射年龄插值）",
               "intgLim": "PID 参数表积分限幅 Ilim",
               "time": "PID 参数表的时间点（发射年龄 s；该行 prop/intg/diff/intgLim 从此时刻起生效，段间线性插值）"}
        if k in _pd:
            return _pd[k]
    if k.startswith("timeToHitToGain"):
        return "预计命中时间 tgo 增益曲线的取值（tgo 越大增益越低，如 10s→1、25s→0.8、50s→0.5 为示例）；决定 PN 在不同剩余飞行时间下的导引强度"
    if k in _SD_DESC:
        return _SD_DESC[k]
    if k.startswith("CyMachMult"):
        return "升力-马赫倍率曲线点（数组 [马赫, 倍率]）：马赫数 → 升力系数倍率；详细档可逐点改"
    if str(path or "").startswith("CyMachMult"):
        return "升力-马赫倍率曲线点（数组 [马赫, 倍率]）：马赫数 → 升力系数倍率；详细档可逐点改"
    return None


def _aero_detail(rnode):
    """rocket 块 → 气动字段两档：{simple:[…], detail:[…], simpleMissing:[…], allCount, note}。

    字段结构与 seeker_detail 的 guidance 字段一致，id 以 `rocket.` 开头（如 rocket.CxK、
    rocket.CyMachMult.CyMachMult0）；只导出该弹实际存在的叶子。simple=常用 9 项；detail=全部气动叶子。
    """
    out = {"simple": [], "detail": [], "simpleMissing": [], "allCount": 0, "note": ""}
    if not isinstance(rnode, dict):
        return out

    def _mk(path, key, node):
        lab, unit = _sd_labels(path)
        kind = _sd_kind(path, node)
        f = {"id": "rocket." + path, "key": str(key), "label": lab, "unit": unit,
             "kind": kind, "value": _sd_plain(node), "group": "aero",
             "tier": ("simple" if path in _SD_AERO_SIMPLE else "detail")}
        if kind == "enum" and str(key) in _SD_ENUMS:
            f["options"] = _SD_ENUMS[str(key)]
        d = _sd_desc(path, key)
        if d:
            f["desc"] = d
        return f

    found = {}
    order = []

    def _walk(node, prefix):
        for kk in node.keys():
            vv = first(node, kk)
            pth = prefix + "." + str(kk)
            if isinstance(vv, dict):
                _walk(vv, pth)
                continue
            if isinstance(vv, (tuple, list)):
                # 曲线点/数组叶子（如 Float2）；若元素是块则跳过
                if vv and not isinstance(vv[0], (int, float, bool, str)):
                    continue
            elif not isinstance(vv, (int, float, bool, str)):
                continue
            if pth not in found:
                found[pth] = _mk(pth, kk, vv)
                order.append(pth)

    for k in rnode.keys():
        ks = str(k)
        if ks not in _SD_AERO_KEYS:
            continue
        v = first(rnode, k)
        if isinstance(v, dict):
            _walk(v, ks)
        elif isinstance(v, (tuple, list)):
            if v and not isinstance(v[0], (int, float, bool, str)):
                continue
            found[ks] = _mk(ks, ks, v)
            order.append(ks)
        elif isinstance(v, (int, float, bool, str)):
            found[ks] = _mk(ks, ks, v)
            order.append(ks)
    detail = [found[p] for p in order]
    out["detail"] = detail
    out["allCount"] = len(detail)
    simp = []
    for k in _SD_AERO_SIMPLE:
        if k in found:
            simp.append(found[k])
        else:
            out["simpleMissing"].append(k)
    out["simple"] = simp
    if not detail:
        out["note"] = "该弹 rocket 块里没有识别到气动字段"
    return out


def seeker_detail(rnode):
    """rocket 块 → 导引头/制导**全量**参数（按 guidance 块 schema 自动导出，fix270）。

    返回 {guidanceType, guidanceLabel, groups:[{id,cn,fields}], seekers, guidanceTop}。
    每个 field={id(点分路径), key, label, unit, kind(float/int/bool/str/enum/array),
    value, options?, group}；只导出这枚弹实际存在的叶子；按块分组：顶层 + 各 seeker +
    inertialGuidance/guidanceAutopilot/selfHomingAutopilot/lineOfSightAutopilot/
    orientationAutopilot/propulsionAutopilot/table0..4 及其子块（transmitter/receiver/pid0…）。
    seekers/guidanceTop 为兼容旧字段。"""
    out = {"guidanceType": gvt(rnode, "guidanceType") or "",
           "guidanceLabel": guidance_label(rnode),
           "groups": [], "seekers": [], "guidanceTop": []}
    gd = first(rnode, "guidance")
    if not isinstance(gd, dict):
        return out

    def _add(gid, fields, top=False):
        if not fields:
            return
        cn = _SD_GROUP_CN.get(gid, gid)
        out["groups"].append({"id": gid, "cn": cn, "fields": fields})
        if top:
            out["guidanceTop"] = fields
        elif gid in ("radarSeeker", "opticalSeeker", "laserSeeker"):
            out["seekers"].append({"type": gid, "cn": cn, "fields": fields})

    top_fields = []
    for k in gd.keys():
        v = first(gd, k)
        if isinstance(v, dict):
            continue
        path = "guidance." + str(k)
        lab, unit = _sd_labels(path)
        kind = _sd_kind(path, v)
        f = {"id": path, "key": str(k), "label": lab, "unit": unit, "kind": kind,
             "value": _sd_plain(v), "group": "top"}
        if kind == "enum":
            f["options"] = _SD_ENUMS[str(k)]
        _d = _sd_desc(path, k)
        if _d:
            f["desc"] = _d
        top_fields.append(f)
    _add("top", top_fields, top=True)

    block_fields = {}
    for k in gd.keys():
        v = first(gd, k)
        if not isinstance(v, dict):
            continue
        gid = str(k)
        fields = []

        def _walk(node, prefix):
            for kk in node.keys():
                vv = first(node, kk)
                if isinstance(vv, dict):
                    _walk(vv, prefix + "." + str(kk))
                    continue
                path = prefix + "." + str(kk)
                lab, unit = _sd_labels(path)
                kind = _sd_kind(path, vv)
                f = {"id": path, "key": str(kk), "label": lab, "unit": unit, "kind": kind,
                     "value": _sd_plain(vv), "group": gid}
                if kind == "enum":
                    f["options"] = _SD_ENUMS[str(kk)]
                _d = _sd_desc(path, kk)
                if _d:
                    f["desc"] = _d
                fields.append(f)

        _walk(v, "guidance." + gid)
        if fields:
            block_fields[gid] = fields
    order = [g for g in _SD_GROUP_ORDER if g in block_fields] + \
            sorted(g for g in block_fields if g not in _SD_GROUP_ORDER)
    for gid in order:
        _add(gid, block_fields[gid])
    # fix299：气动两档（rocket 块）+ 字段说明备注
    out["aero"] = _aero_detail(rnode)
    out["descNote"] = _SD_DESC_NOTE
    out["tune"] = _SD_TUNE
    return out


def _sd_set_leaf(parent, key, value):
    """按现有节点类型写标量/数组：Bool/Int/Float/Str/FloatN·IntN（保持原类型）。"""
    cur = first(parent, key)
    cn = type(cur).__name__
    if isinstance(cur, (tuple, list)):
        if isinstance(value, (tuple, list)):
            vals = list(value)
        else:
            txt = str(value).strip().strip("[]()")
            vals = [x for x in txt.replace(";", ",").replace(" ", ",").split(",") if x.strip() != ""]
        if len(vals) != len(cur):
            raise KeyError("字段 %s 是 %d 元数组，当前给了 %d 个值" % (key, len(cur), len(vals)))
        cls = type(cur)
        is_int = cls.__name__.lower().startswith("int")
        nums = tuple(int(float(v)) if is_int else float(v) for v in vals)
        try:
            parent[Name.of(key)] = [cls.of(nums)]
        except Exception:
            parent[Name.of(key)] = [cls(nums)]
        return
    if cn == "Bool":
        if isinstance(value, str):
            v = value.strip().lower() in ("1", "true", "yes", "on", "开")
        else:
            v = bool(value)
        set_bool(parent, key, v)
        return
    if isinstance(cur, int):          # Int（Bool 已在上方处理）
        set_int(parent, key, int(float(value)))
        return
    if isinstance(cur, str):
        set_str(parent, key, str(value))
        return
    set_float(parent, key, float(value))


def set_seeker_detail(rnode, fields):
    """按 `guidance.*` / `rocket.*` 点分路径写**实际存在**的标量/数组叶子（fix270/fix299）。
    布尔/整数/浮点/字符串/数组/枚举（含 Float2 曲线点）按现有叶子类型写；路径不存在则报错（不新建字段）。
    `rocket.*` 是 fix299 的导弹气动字段（rocket 块，如 rocket.CxK / rocket.CyMachMult.CyMachMult0）。"""
    wrote = []
    gd = first(rnode, "guidance")
    for path, val in (fields or {}).items():
        if val in (None, ""):
            continue
        p = str(path)
        if p.startswith("rocket."):
            segs = p.split(".")[1:]
            root = rnode
        elif p.startswith("guidance."):
            if not isinstance(gd, dict):
                raise KeyError("没有 guidance 块")
            segs = p.split(".")[1:]
            root = gd
        else:
            raise KeyError(f"字段路径必须以 guidance. 或 rocket. 开头：{p}")
        if not segs:
            raise KeyError(f"字段路径为空：{p}")
        parent = root
        ok = True
        for seg in segs[:-1]:
            nxt = first(parent, seg)
            if not isinstance(nxt, dict):
                ok = False
                break
            parent = nxt
        if not ok or first(parent, segs[-1]) is None:
            raise KeyError(f"字段不存在：{p}")
        _sd_set_leaf(parent, segs[-1], val)
        wrote.append(p)
    return wrote


# ===================================================================== 改制导方式（整体结构转换）
# 血泪教训（玩家实测 TOW）：只改 guidanceType 字符串、不动 guidance 结构 → 游戏拿不到
# 对应 seeker 块 → 无法锁定 → 拒绝发射。改制导必须「整体换结构」：
#   * 保留 guidance 顶层标量（range/warmUpTime/breakLockMaxTime 等 = 这枚弹自己的通用参数）；
#   * 删除 guidance 里所有「块」（seeker/autopilot/table 等旧结构）；
#   * 从母体深拷贝对应制导类型的所有「块」进来；
#   * 改 guidanceType。
# 各类型的结构模板（实测母体）：
#   saclos  → us_127mm_tow         （lineOfSightAutopilot + table0/1）
#   laser   → us_hellfire_agm_114_k（laserSeeker + guidanceAutopilot + table0/1）
#   optical → us_aim9l_sidewinder  （opticalSeeker + guidanceAutopilot + table0..3）
#   radar   → us_aim_120c_7        （radarSeeker + inertialGuidance + guidanceAutopilot + table0..3）
GUIDANCE_TYPE_CN = {
    "saclos": "半自动指令线导（SACLOS，线控）",
    "laser": "激光半主动（laserSeeker）",
    "optical": "光学/红外/电视寻的（opticalSeeker）",
    "radar": "雷达寻的（radarSeeker）",
    "sns": "卫星/惯导（GPS/INS）",
}
# 支持结构转换的制导类型（其余未摸清结构的先不做，避免只改字符串把弹改废）。
GUIDANCE_CONVERT_TYPES = ("saclos", "laser", "optical", "radar", "sns")

# 转换时可从旧 guidance 迁到新 guidance 的「通用标量」（新旧两边都有同名且类型一致才保留）；
# 其余旧顶层标量属于旧制导专用，整块替换时一律丢弃（fix269：残留旧字段会让游戏锁不了）。
GUIDANCE_MIGRATE_TOP = ("breakLockMaxTime", "warmUpTime", "workTime", "lockTimeOut", "acquisitionTime")
GUIDANCE_MIGRATE_PREFIX = "inertialNavigation"


def guidance_label(rnode):
    """guidanceType + seeker 块/字段 → 可读制导标签（区分 IR/TV、雷达主动/半主动）。"""
    gt = (gvt(rnode, "guidanceType") or "").lower()
    gd = first(rnode, "guidance")
    if gt == "optical":
        os_ = first(gd, "opticalSeeker") if isinstance(gd, dict) else None
        if isinstance(os_, dict):
            dst = (gvt(os_, "designationSourceType") or "").lower()
            tst = (gvt(os_, "targetSignatureType") or "").lower()
            # targetSignatureType 优先（AGM-65D: camera+infraRed = 红外成像；AGM-65B: camera+optic = 电视）
            if tst == "optic":
                return "电视制导（TV，optical）"
            if tst == "infrared" or dst in ("sensor", "ins", "radar", "radarss"):
                return "红外制导（IR，optical）"
            if dst == "camera":
                return "电视制导（TV，optical）"
        return "光学制导（optical）"
    if gt == "radar":
        rs = first(gd, "radarSeeker") if isinstance(gd, dict) else None
        act = gv(rs, "active") if isinstance(rs, dict) else None
        return "雷达-主动（radar）" if act in (True, 1) else "雷达-半主动（radar）"
    return {"laser": "激光半主动（laser）", "saclos": "线控（SACLOS）",
            "sns": "GPS/INS 惯导（sns）"}.get(gt, gt or "无制导")


def guidance_convert(rnode, target_gt, donor_guidance):
    """整体转换制导结构（fix269）：**整块**换成母体的 guidance（顶层标量 + 全部块），
    只把新旧两边都有的通用标量（breakLockMaxTime/warmUpTime/workTime/lockTimeOut/
    acquisitionTime/inertialNavigation*）保留为本弹原值；旧制导专用顶层一律丢弃。

    原因：旧实现只换「块」、保留旧顶层（如 TOW 的 range/launchSector/controlConeFov、
    AGM-65D 的 useTrippleClickLockInTpv/acquisitionTime），同时缺母体顶层必需字段
    （Hellfire 的 permanentlyActivated/inertialNavigation*/launchDistanceRange、
    AIM-9L 的 warmUpTime/workTime/uncageBeforeLaunch 等）→ 游戏内锁不了/打不出。
    donor_guidance = 母体（对应制导类型）的 guidance 块 dict（已加载）。返回写入说明列表。"""
    if target_gt not in GUIDANCE_CONVERT_TYPES:
        raise KeyError(f"暂不支持转换到 {target_gt}（只支持 {', '.join(GUIDANCE_CONVERT_TYPES)}）")
    if not isinstance(donor_guidance, dict):
        raise KeyError("缺少母体 guidance 块")
    old = first(rnode, "guidance")
    new = copy.deepcopy(donor_guidance)
    kept = []
    if isinstance(old, dict):
        for k in old.keys():
            ks = str(k)
            if not (ks in GUIDANCE_MIGRATE_TOP or ks.startswith(GUIDANCE_MIGRATE_PREFIX)):
                continue
            ov = first(old, k)
            nv = first(new, k)
            if nv is None or isinstance(nv, dict) or isinstance(ov, dict):
                continue
            try:
                if type(ov) is not type(nv):
                    continue
            except Exception:
                continue
            new[Name.of(ks)] = [copy.deepcopy(ov)]
            kept.append(ks)
    rnode[Name.of("guidance")] = [new]
    set_str(rnode, "guidanceType", target_gt)
    wrote = ["replace guidance(block+top)", "guidanceType=" + target_gt]
    if kept:
        wrote.append("keep:" + ",".join(kept))
    return wrote


def guidance_domain(gun, rel=""):
    """弹种/目标域判定：'air'（对空）| 'ground'（对地）—— fix295 从 guidance_convert 抽出。

    优先级：① 本弹 guidance 的目标标志（groundVehiclesAsTarget/surfaceAsTarget/boundaryTrack
    → 对地；aircraftAsTarget → 对空）；② 弹种/弹型（missile_aam / bulletType aam → 对空；
    atgm/agm → 对地）；③ 文件名关键词；④ 默认对空（与 fix269 原逻辑一致）。
    """
    rnode = rocket_of(gun)
    if not isinstance(rnode, dict):
        return "ground"
    cat = weapon_category(gun, rel)
    btype = (gvt(rnode, "bulletType") or "").lower()
    gd0 = first(rnode, "guidance")
    dom = ""
    if isinstance(gd0, dict):
        # fix295：目标域标志实际在 seeker 子块里（AGM-65D 的 opticalSeeker.groundVehiclesAsTarget
        # /surfaceAsTarget/boundaryTrack；AIM-9L 没有这些）——同时看 guidance 顶层与各子块。
        _nodes = [gd0] + [first(gd0, str(k)) for k in gd0.keys()
                          if isinstance(first(gd0, str(k)), dict)]
        for _nd in _nodes:
            if not isinstance(_nd, dict):
                continue
            for k in ("groundVehiclesAsTarget", "surfaceAsTarget", "boundaryTrack"):
                try:
                    v = gv(_nd, k)
                except Exception:
                    v = None
                if v in (True, 1):
                    dom = "ground"
                    break
            if dom:
                break
            try:
                v = gv(_nd, "aircraftAsTarget")
            except Exception:
                v = None
            if v in (True, 1):
                dom = "air"
                break
    if not dom:
        if cat == "missile_aam" or btype == "aam":
            dom = "air"
        elif "atgm" in btype or "agm" in btype or cat in ("missile_agm", "missile_atgm"):
            dom = "ground"
        else:
            dom = "ground" if any(k in str(rel or "").lower() for k in
                                  ("agm", "atgm", "tow", "hellfire", "maverick")) else "air"
    return dom


def guidance_legacy_partial(rnode, donors=None):
    """fix295：疑似「旧版只换块」转换留下的坏弹 → 返回该母体 key（如 'ir_aam'）；否则 None。

    旧版 bug（12-13/12-14 那批）：guidance 的 seeker/autopilot/table 等子块整块抄母体，
    但顶层标量仍是旧制导的（缺母体顶层必需字段）→ 游戏里锁不了/打不出去（硫磺石转红外即此）。
    判定（刻意收紧，避免误报原生弹）：
      * 本弹有 guidance 子块、且有 guidanceType；
      * 存在某个母体：其 gt == 本弹 guidanceType，且**子块集合与内容完全一致**（旧版整块抄），
        但**顶层标量集合 != 母体顶层标量集合**；
    新版整块转换后顶层+子块都与母体一致 → 不算；原生弹子块极少逐块全同于我们这几个母体 → 不算。
    donors = store._guidance_donors（{key: {guidance, gt, label, ...}}）。
    """
    gd = first(rnode, "guidance")
    if not isinstance(gd, dict):
        return None
    gt = str(gvt(rnode, "guidanceType") or "").strip()
    if not gt:
        return None
    top = {str(x) for x in gd.keys() if not isinstance(first(gd, str(x)), dict)}
    blocks = {str(x): gd.get(Name.of(str(x))) for x in gd.keys()
              if isinstance(first(gd, str(x)), dict)}
    if not blocks:
        return None
    for dk, d in (donors or {}).items():
        if not isinstance(d, dict):
            continue
        dg = d.get("guidance")
        if not isinstance(dg, dict):
            continue
        if str(d.get("gt") or "") != gt:
            continue
        dtop = {str(x) for x in dg.keys() if not isinstance(first(dg, str(x)), dict)}
        dblocks = {str(x): dg.get(Name.of(str(x))) for x in dg.keys()
                   if isinstance(first(dg, str(x)), dict)}
        if not dblocks or set(dblocks) != set(blocks):
            continue
        try:
            if not all(flatten_tree(blocks[x]) == flatten_tree(dblocks[x]) for x in blocks):
                continue
        except Exception:
            continue
        if top != dtop:
            return str(dk)
    return None


WEAPON_CATEGORY_CN = {
    "mod": "玩家自制武器",
    "missile_aam": "空空导弹 AAM",
    "missile_agm": "空地导弹 AGM",
    "missile_atgm": "反坦克导弹 ATGM",
    "missile": "制导武器",
    "rocket": "火箭",
    "bomb": "炸弹",
    "guided_bomb": "制导炸弹",
    "cannon": "机炮/火炮",
    "gun": "机枪",
    "container": "挂载容器",
    "drop_tank": "副油箱",
    "torpedo": "鱼雷",
    "depth_charge": "深弹",
    "countermeasure": "干扰物",
    "countermeasure_pod": "干扰物吊舱",
    "targeting_pod": "瞄准吊舱",
    "gunpod": "航炮吊舱",
    "other": "其他",
}

# 武器用途大类（给弹药管理视图分组）：
#   对空 = 空空导弹；对地 = 空地/反坦克导弹/火箭/炸弹；吊舱 = 瞄准吊舱/航炮吊舱/干扰物吊舱；其它 = 鱼雷等。
WEAPON_PURPOSE_CN = {
    "air": "对空武器",
    "ground": "对地武器",
    "pod": "吊舱",
    "other": "其它武器",
}
WEAPON_PURPOSE_ORDER = ("air", "ground", "pod", "other")


def weapon_purpose(cat):
    """武器用途大类：按 weapon_category 归对空/对地/吊舱/其它。"""
    if cat == "missile_aam":
        return "air"
    if cat in ("missile_agm", "missile_atgm", "missile", "rocket", "bomb"):
        return "ground"
    if cat in ("targeting_pod", "gunpod", "countermeasure_pod"):
        return "pod"
    return "other"


def rocket_of(gun):
    """gun blk → rocket 块（导弹/火箭都是 rocketGun 结构）。无则返回 None。"""
    r = first(gun, "rocket")
    return r if isinstance(r, dict) else None


# 制导方式（中文）展示顺序。
GUIDANCE_ORDER = ("红外", "电视", "激光", "GPS", "半自动瞄准线", "半主动雷达", "主动雷达", "光学")


def guidance_kinds(gun, blk=""):
    """该武器的制导方式列表（中文，去重，按 GUIDANCE_ORDER 排）。复合制导返回多个。

    依据 guidanceType + guidance 块里的 seeker 类型 + 文件名 ir/tv 关键词：
      激光 / GPS / 半自动瞄准线 / 主动雷达 / 半主动雷达 / 红外 / 电视 / 光学。
    复合（如 laserSeeker + opticalSeeker 同时存在）会返回多个，供调用方重复排列。
    """
    r = rocket_of(gun)
    if r is None:
        r = first(gun, "bomb")
    if not isinstance(r, dict):
        return []
    stem = (blk or "").rsplit("/", 1)[-1].lower()
    gt = (gvt(r, "guidanceType") or "").lower()
    gd = first(r, "guidance")
    kinds = set()

    def opt_kind():
        # 优先看 opticalSeeker：designationSourceType=camera→电视，=sensor→红外（实测 R-73/Maverick）
        os = first(gd, "opticalSeeker") if isinstance(gd, dict) else None
        if isinstance(os, dict):
            dst = (gvt(os, "designationSourceType") or "").lower()
            tst = (gvt(os, "targetSignatureType") or "").lower()
            if tst == "optic":
                return "电视"
            if tst == "infrared" or dst in ("sensor", "ins", "radar", "radarss"):
                return "红外"
            if dst == "camera":
                return "电视"
        if "ir" in stem:
            return "红外"
        if "tv" in stem:
            return "电视"
        return "光学"

    def radar_kind(rs):
        active = isinstance(rs, dict) and (gvt(rs, "active") or "").lower() == "true"
        return "主动雷达" if active else "半主动雷达"

    if gt == "laser":
        kinds.add("激光")
    elif gt == "sns":
        kinds.add("GPS")
    elif gt == "saclos":
        kinds.add("半自动瞄准线")
    elif gt == "radar":
        rs = first(gd, "radarSeeker") if isinstance(gd, dict) else None
        kinds.add(radar_kind(rs))
    elif gt == "optical":
        kinds.add(opt_kind())

    # guidance 块里的 seeker（复合制导：同时有 laserSeeker + opticalSeeker 等）
    if isinstance(gd, dict):
        for k in gd.keys():
            ks = str(k).lower()
            if ks == "laserseeker":
                kinds.add("激光")
            elif ks == "radarseeker":
                kinds.add(radar_kind(first(gd, k)))
            elif ks == "opticalseeker":
                kinds.add(opt_kind())

    return [k for k in GUIDANCE_ORDER if k in kinds]


# 反潜深弹/深水炸弹/反潜刺猬弹：文件名（stem）里这些词 → 独立分类 depth_charge（深弹），
# 不当「炸弹」；全局弹药管理视图再由 server._bomb_category 按 isDepthCharge 并回铁炸弹。
_DEPTH_CHARGE_WORDS = ("depth_charge", "hedgehog", "limbo", "erika", "_bas", "mbu",
                       "rbm", "rgb", "rku", "guiraud", "btg", "bb1", "bm1", "wbd",
                       "wbf", "wbg", "flower", "mk_vii")


def _gunpod_name(blk):
    """判断 blk 是不是「机枪机炮吊舱」。

    两类：
      1. 名字带 gunpod / gun_pod / pod_gun / underwing（Ju87 WB81/WB151 等翼下吊舱）；
      2. 转管/迷你炮吊舱（外挂）：M134 迷你炮 / GAU-13/A / GAU-12/U / GAU-22/A / GAU-19。
    第 2 类**只按文件名精确匹配**——内置机头转管炮（cannongau4/cannonjgau4/cannongau_8a
    = GAU-8/A）不含这些名；模糊子串还会误拉 25mm_gau_12u_*（陆战炮）、
    ah_6m_2_gau_19（weaponPresets 预设文件）、toon_cannon_minigun（低模）。
    """
    bl = str(blk or "").lower()
    if "gunpod" in bl or "gun_pod" in bl or "pod_gun" in bl or "underwing" in bl:
        return True
    stem = bl.rsplit("/", 1)[-1]
    if stem.endswith(".blk"):
        stem = stem[:-4]
    return stem.startswith("gunm134_minigun") or stem in (
        "cannongau_13a", "cannongau_12u", "cannongau_22a", "gungau_19")


def weapon_category(gun, blk=""):
    """按「文件路径 + 块内容」给武器分类。

    判定依据（实测字段）：
      * 有 rocket 块 → 导弹/火箭：bulletType=="aam"→AAM；bulletType 以 "atgm" 开头→
        AGM/ATGM（tandem=串联战斗部）；有 guidance 块/guidanceType→制导武器；否则火箭。
      * 路径 bombguns/→炸弹、containers/→容器、drop_tank→副油箱、torpedoes/→鱼雷、
        groundmodels_weapons|navalmodels_weapons→火炮、cannon*→机炮、gun*→机枪。
    """
    bl = (blk or "").lower()
    # 瞄准吊舱（gamedata/weapons/equipment/*_targeting_pod*）先按路径判，避免被 rocket 块误判成导弹。
    if "targeting_pod" in bl:
        return "targeting_pod"
    # 航炮吊舱 / 机枪机炮吊舱（*_gunpod / *_gun_pod / *_pod_gun / *_underwing / 转管迷你炮吊舱）。
    if _gunpod_name(bl):
        return "gunpod"
    # 干扰物吊舱（countermeasure/chaff/flare *_pod，先于 rocket 块判，避免被误判成火箭）。
    if ("countermeasure" in bl or "chaff" in bl or "flare" in bl) and "pod" in bl:
        return "countermeasure_pod"
    if "/bombguns/" in bl:
        # 反潜深弹/深水炸弹/反潜刺猬弹 → 独立一类「深弹」（以前归 other，舰船武器页/弹药卡片
        # 显示成「其他」，玩家看不出这是深弹）。注：全局弹药管理视图另有 _bomb_category()
        # 按 isDepthCharge 把它们并回「铁炸弹」并打 depth 标记（那条是玩家要求的呈现方式）。
        stem = bl.rsplit("/", 1)[-1][:-4]
        if "depth_charge" in stem or any(k in stem for k in _DEPTH_CHARGE_WORDS):
            return "depth_charge"
        # SRBOC 等舰载诱饵发射系统 → 干扰物（不是炸弹）。
        if "srboc" in stem or "decoy" in stem:
            return "countermeasure"
        # AGM-130 / AGM-62 / AGM-154 等虽在 bombguns/ 目录、但名字带 agm → 空地导弹，不是炸弹。
        if "agm" in stem:
            return "missile_agm"
        # 炸弹/制导炸弹：先按路径判（rocket-boosted 制导炸弹如 AASM/PGM 也有 rocket 块，
        # 但路径在 bombguns/ 就归炸弹；引导看 bomb 块或 rocket 块的 guidanceType/guidance）。
        b = first(gun, "bomb")
        r = rocket_of(gun)
        guided = False
        if isinstance(b, dict):
            guided = bool(gvt(b, "guidanceType")) or isinstance(first(b, "guidance"), dict)
        if not guided and r is not None:
            guided = bool(gvt(r, "guidanceType")) or isinstance(first(r, "guidance"), dict)
        return "guided_bomb" if guided else "bomb"
    r = rocket_of(gun)
    if r is not None:
        bt = (gvt(r, "bulletType") or "").lower()
        icon = (gvt(r, "iconType") or "").lower()
        gd = first(r, "guidance")
        gt = gvt(r, "guidanceType")
        guided = isinstance(gd, dict) or bool(gt)
        if "air_to_air" in icon:
            return "missile_aam"   # 星痕等地对空/空空弹：icon 是空空图标，按 icon 判
        if bt == "aam" and guided:
            return "missile_aam"
        if "helfire" in icon or "air_to_surface" in icon:
            return "missile_agm"   # 直升机AGM（地狱火）/反舰导弹（Ki-148）：icon 是空地/反舰图标
        if bt.startswith("atgm"):
            return "missile_atgm"   # 其余 atgm（含 atgm_tank / atgm_tandem）都是反坦克导弹
        if guided:
            return "missile_agm"   # rocket_tank 等地面制导弹归空地导弹（原「制导武器」并入）
        return "rocket"
    if "/containers/" in bl:
        return "container"
    if "/drop_tank" in bl:
        return "drop_tank"
    if "/torpedoes/" in bl:
        return "torpedo"
    if "countermeasure" in bl:
        return "countermeasure"
    if "/rocketguns/" in bl:
        return "rocket"
    if "/groundmodels_weapons/" in bl or "/navalmodels_weapons/" in bl:
        return "cannon"
    if bl.startswith("gamedata/weapons/cannon") or "_cannon" in bl:
        return "cannon"
    if bl.startswith("gamedata/weapons/gun"):
        return "gun"
    return "other"


_WEAPON_TRIGGER_MAX_HOPS = 6          # fix336：nest_rack 允许 layers=5 → 最多 6 层 container（5 次 container→…→ammo 之外的最后一跳）
_TRIGGER_LOAD_PKG = None


def _weapon_trigger_loader(rel):
    """weapon_trigger 默认的 blk 加载器：懒打开 aces 包按成员读（只读、缓存）。"""
    global _TRIGGER_LOAD_PKG
    try:
        rel = str(rel or "").replace("\\", "/").lstrip("/")
        if not rel:
            return None
        if _TRIGGER_LOAD_PKG is None:
            _TRIGGER_LOAD_PKG = Package("aces", ACES, cache=48)
        hit = _TRIGGER_LOAD_PKG.resolve(rel)
        if hit is None and not rel.lower().startswith("gamedata/"):
            hit = _TRIGGER_LOAD_PKG.resolve("gamedata/weapons/" + rel)
        if hit is None:
            return None
        return _TRIGGER_LOAD_PKG.load(hit)
    except Exception:
        return None


def weapon_trigger(gun, blk="", loader=None, _depth=0, _seen=None):
    """按武器类别给「挂载 Weapon 块」的 trigger 字段取值。

    Weapon 块的 trigger 必须和武器类型匹配，否则游戏里不识别/不发射：
      空空导弹→aam，空地/反坦克导弹→atgm，火箭→rockets，炸弹→bombs，
      副油箱→fuel tanks，鱼雷→torpedoes，容器→按引用弹药递归。
    实测（全库 WeaponSlots 枚举）：AIM-120 等 trigger=aam；火箭 trigger=rockets；
    炸弹 trigger=bombs；制导炸弹 trigger="guided bombs"；副油箱 trigger="fuel tanks"。
    """
    cat = weapon_category(gun, blk)
    if cat == "container":
        # fix336：沿 container 的 blk 递归解析到最内层弹药（以前只查容器自身 rocket/bomb
        # 块 → 嵌套 ATGM/火箭/炸弹都落到 aam）。带深度上限 + 环检测；loader 可由调用方
        # 传入（用其内存里已编辑的包树），缺省懒打开 aces 只读包。
        ref = (gvt(gun, "blk") or "").strip()
        if ref and _depth < _WEAPON_TRIGGER_MAX_HOPS:
            seen = set(_seen or ())
            key = ref.replace("\\", "/").lower()
            if key not in seen:
                seen.add(key)
                tree = None
                try:
                    tree = loader(ref) if loader is not None else _weapon_trigger_loader(ref)
                except Exception:
                    tree = None
                if isinstance(tree, dict):
                    return weapon_trigger(tree, ref, loader=loader, _depth=_depth + 1, _seen=seen)
        if ref:
            try:
                # 兜底：引用解析不了（或环/太深）时，仍看容器自身是否带 rocket/bomb 块。
                r = rocket_of(gun)
                if r is not None:
                    bt = (gvt(r, "bulletType") or "").lower()
                    if bt == "aam":
                        return "aam"
                    if bt.startswith("atgm"):
                        return "atgm"
                    return "rockets"
                b = first(gun, "bomb")
                if isinstance(b, dict):
                    return "bombs"
            except Exception:
                pass
        return "aam"
    return {
        "missile_aam": "aam",
        "missile_agm": "atgm",
        "missile_atgm": "atgm",
        "missile": "aam",
        "rocket": "rockets",
        "bomb": "bombs",
        # 制导炸弹（bombguns/ 里带 guidance 的）游戏 trigger 是 "guided bombs"，不是 "bombs"；
        # 写错会让机库按普通炸弹解析（实测 EF-2000 的 paveway/gbu 预设全是 "guided bombs"）。
        "guided_bomb": "guided bombs",
        "drop_tank": "fuel tanks",
        "torpedo": "torpedoes",
        # fix362：干扰物发射器/干扰物吊舱 → trigger 必须是 countermeasures（实测 mig_23mla / ef_2000 / f-4f 内置）；
        # 以前没映射 → 落到默认 "bombs"，换/加干扰挂架后游戏里只有个壳、不发射干扰弹。
        "countermeasure": "countermeasures",
        "countermeasure_pod": "countermeasures",
        # fix363：机炮/机枪吊舱 → "additional gun"（实测全库 177 条吊舱条目：additional gun 155 多数，少数 machine gun / gunner0-2）
        "gunpod": "additional gun",
    }.get(cat, "bombs")


def rocket_summary(rnode):
    """rocket 块 → 摘要 dict（给 API/前端）。含可编辑标量 + 引导/弹型标识。"""
    out = {}
    for f in ROCKET_EDIT_FIELDS:
        if Name.of(f) in rnode:
            out[f] = num_plain(gv(rnode, f))
    out["bulletType"] = gvt(rnode, "bulletType") or ""
    out["bulletName"] = gvt(rnode, "bulletName") or ""
    out["guidanceType"] = gvt(rnode, "guidanceType") or ""
    out["guidanceLabel"] = guidance_label(rnode)
    out["guidanceSfx"] = gvt(rnode, "guidanceSfx") or ""
    out["iconType"] = gvt(rnode, "iconType") or ""
    out["seeker"] = seeker_summary(rnode)
    out["seekerDetail"] = seeker_detail(rnode)
    g = first(rnode, "guidance")
    if isinstance(g, dict):
        out["guidance"] = {
            "seekers": [str(k) for k in g.keys()
                        if isinstance(first(g, k), dict) and "eeker" in str(k)],
            "warmUpTime": num_plain(gv(g, "warmUpTime")),
            "workTime": num_plain(gv(g, "workTime")),
        }
    # 新格式导弹（62 份，如霹雳-15）的动力段在 propulsion0/1 的 impulse0{time,force,massLost}，
    # 顶层没有 timeFire/force。这里只导出**只读**摘要：前端据此展示"该弹动力段在 propulsion 块里"，
    # 而不是让玩家改了顶层 timeFire 发现游戏里没反应。写入需要新的 change kind（未支持）。
    props = []
    for k in rnode.keys():
        ks = str(k)
        if not ks.startswith("propulsion"):
            continue
        blk = first(rnode, ks)
        imp = first(blk, "impulse0") if isinstance(blk, dict) else None
        if not isinstance(imp, dict):
            continue
        props.append({"stage": ks,
                      "time": num_plain(gv(imp, "time")),
                      "force": num_plain(gv(imp, "force")),
                      "massLost": num_plain(gv(imp, "massLost"))})
    if props:
        out["propulsion"] = props
    return out


def set_rocket(rnode, fields):
    """原地改 rocket 块的可编辑标量叶子（只白名单字段，字符串字段自动写 str，其余写 float）。"""
    wrote = []
    for f, v in (fields or {}).items():
        if v in (None, ""):
            continue
        if f in ROCKET_STR_FIELDS:
            set_str(rnode, f, str(v))
        elif f in ROCKET_EDIT_FIELDS:
            set_float(rnode, f, float(v))
        else:
            raise KeyError(f"不支持的导弹/火箭字段 {f}")
        wrote.append(f)
    return wrote


def weapon_slots(tree):
    """飞机 WeaponSlots → [{index, tier, order, defaultCommon,
    presets:[{name, weapons:[{blk,bullets,external,separate,order,trigger,slot,preset}]}]}]。

    实测 fw-190d-9 / f_4e / mig_21：slot index=0 且预设名 "default_common" = 内置机炮；
    其余 slot = 外部挂点（tier/order 是挂架层级/顺序），Weapon 节点带 external 标志。
    """
    out = []
    ws = first(tree, "WeaponSlots")
    if not isinstance(ws, dict):
        return out
    for si, slot in enumerate(all_of(ws, "WeaponSlot")):
        if not isinstance(slot, dict):
            continue
        presets = []
        default_common = False
        for wp in all_of(slot, "WeaponPreset"):
            if not isinstance(wp, dict):
                continue
            name = gvt(wp, "name") or ""
            if name == "default_common":
                default_common = True
            weapons = []
            for wnode in all_of(wp, "Weapon"):
                if not isinstance(wnode, dict):
                    continue
                weapons.append({
                    "blk": gvt(wnode, "blk") or "",
                    "bullets": num_plain(gv(wnode, "bullets")),
                    "external": bool(gv(wnode, "external") or False),
                    "separate": bool(gv(wnode, "separate") or False),
                    "order": num_plain(gv(wnode, "order")),
                    "trigger": gvt(wnode, "trigger"),
                    "slot": gvt(wnode, "slot"),
                    "preset": gvt(wnode, "preset"),
                    "emitter": gvt(wnode, "emitter"),
                    "dm": gvt(wnode, "dm"),
                })
            presets.append({"name": name, "weapons": weapons})
        out.append({
            "index": num_plain(gv(slot, "index")),
            "tier": num_plain(gv(slot, "tier")),
            "order": num_plain(gv(slot, "order")),
            "defaultCommon": default_common,
            "presets": presets,
        })
    return out


def weapon_presets_old(tree):
    """飞机 weapon_presets（旧格式，实测 me-262a-1a）→ [{name, blk, reqModification,
    weapons:[{blk, amountPerTier, iconType}]}]。

    默认预设（name 含 _default）指向内置机炮 preset 文件；其余是外部挂载（火箭）。
    """
    out = []
    wp = first(tree, "weapon_presets")
    if not isinstance(wp, dict):
        return out
    for p in all_of(wp, "preset"):
        if not isinstance(p, dict):
            continue
        name = gvt(p, "name") or ""
        blk = gvt(p, "blk") or ""
        weapons = []
        wc = first(p, "weaponConfig")
        if isinstance(wc, dict):
            for wnode in all_of(wc, "Weapon"):
                if not isinstance(wnode, dict):
                    continue
                weapons.append({
                    "blk": gvt(wnode, "blk") or "",
                    "amountPerTier": num_plain(gv(wnode, "amountPerTier")),
                    "iconType": gvt(wnode, "iconType"),
                })
        out.append({"name": name, "blk": blk,
                    "reqModification": gvt(p, "reqModification"), "weapons": weapons})
    return out


def container_target(gun, blk=""):
    """容器（containers/*.blk，`container:b=true` + `blk` 引用真实武器）→ 被引用武器 blk。

    用于挂点视图：把 `aero_3b_aim9l` 这类容器解析成真正挂的导弹 us_aim9l_sidewinder。
    非容器返回 None。
    """
    if bool(gv(gun, "container") or False):
        ref = gvt(gun, "blk") or ""
        if ref:
            return ref
    return None


# ------------------------------------------------------------------ 复合挂架（containers/*.blk）
# 实测 gamedata/weapons/containers/*.blk（共 905 个）：
#   "container":b=true, "mesh":t（挂架 3D 模型）, "emitter":t ×N（子挂点位置，重名键=列表）、
#   "blk":t（引用真实武器）、"bullets":i（挂弹数量）、"amountPerTier":i、
#   "dragCx":r（仅 145 个顶层有，其余没有）。
# 命名规律：mer_*=MER 多弹、ter_*=TER 三联、aero_3b_*=双联、aero_6a/7a_*=火箭巢。
RACK_CATEGORY_CN = {
    "mer": "MER 复合挂架（多弹）",
    "ter": "TER 三联挂架（3枚）",
    "aero3b": "AERO-3B 双联挂架（2枚）",
    "rocket_pod_6": "AERO-6A 火箭巢（7管）",
    "rocket_pod_7": "AERO-7A 火箭巢（19管）",
    "other": "其它挂架",
}
RACK_CATEGORY_ORDER = ("mer", "ter", "aero3b", "rocket_pod_6", "rocket_pod_7", "other")

# 挂架用途大类（按引用弹药的 weapon_category 归）：
#   对空 = 空空导弹；对地导弹 = 空地/反坦克导弹；炸弹 = 铁炸弹/制导炸弹；
#   火箭弹 = 火箭（含火箭巢）；吊舱 = 只留瞄准吊舱 + 机枪机炮吊舱；其它 = 鱼雷/干扰物/副油箱等。
RACK_PURPOSE_CN = {
    "air": "对空导弹挂架",
    "agm": "对地导弹挂架",
    "bomb": "炸弹挂架",
    "rocket": "火箭弹挂架",
    "pod": "吊舱",
    "other": "其它挂架",
}
RACK_PURPOSE_ORDER = ("air", "agm", "bomb", "rocket", "pod", "other")


def rack_purpose(ref_cat, rack_cat=""):
    """挂架用途：按引用弹药类别归清晰大类。

    对空 = 空空导弹；对地导弹 = 空地/反坦克/其它制导对地；炸弹 = 铁炸弹/制导炸弹；
    火箭弹 = 火箭（含火箭巢，别再塞进「吊舱」）；吊舱 = 只留瞄准吊舱 + 机枪机炮吊舱；
    其它 = 鱼雷/干扰物/副油箱等。
    """
    if ref_cat == "missile_aam":
        return "air"
    if ref_cat in ("missile_agm", "missile_atgm", "missile"):
        return "agm"
    if ref_cat in ("bomb", "guided_bomb"):
        return "bomb"
    if ref_cat == "rocket":
        return "rocket"
    if ref_cat in ("targeting_pod", "gunpod"):
        return "pod"
    return "other"


def rack_category(stem):
    """container 文件名（不带目录、不带 .blk）→ 挂架分类 id。"""
    s = str(stem).lower()
    if s.startswith("mer_"):
        return "mer"
    if s.startswith("ter_"):
        return "ter"
    if s.startswith("aero_3b_"):
        return "aero3b"
    if s.startswith("aero_6a"):
        return "rocket_pod_6"
    if s.startswith("aero_7a"):
        return "rocket_pod_7"
    return "other"


def container_summary(tree):
    """container blk → 摘要（顶层标量 + emitters 列表 + 引用武器 blk + 顶层 dragCx）。"""
    emitters = [str(getattr(e, "value", e)) for e in all_of(tree, "emitter")]
    return {
        "container": bool(gv(tree, "container") or False),
        "mesh": gvt(tree, "mesh") or "",
        "emitters": emitters,
        "blk": gvt(tree, "blk") or "",
        "bullets": num_plain(gv(tree, "bullets")),
        "amountPerTier": num_plain(gv(tree, "amountPerTier")),
        "dragCx": num_plain(gv(tree, "dragCx")),
    }


def weapon_dragcx_path(gun):
    """被引用武器的 dragCx 所在节点与该字段名。

    实测：导弹/火箭 → rocket/dragCx；炸弹 → bomb/dragCx（炸弹不是顶层！dump
    us_500lb_mk_82_ldgp.blk：顶层没有 dragCx，bomb 块里 dragCx=0.0257）；
    干扰物/嵌套容器/其它 → 顶层 dragCx。炮/机枪的阻力在 bullet 的 Cx（本函数返回顶层，
    仅用于 containers 引用武器；containers 从不引用炮，见全库枚举）。
    """
    r = rocket_of(gun)
    if r is not None:
        return r, "dragCx"
    b = first(gun, "bomb")
    if isinstance(b, dict):
        return b, "dragCx"
    return gun, "dragCx"


def weapon_dragcx(gun):
    """被引用武器的 dragCx 当前值（无则 None）。"""
    node, key = weapon_dragcx_path(gun)
    return num_plain(gv(node, key))


def set_weapon_dragcx(gun, value):
    """原地写被引用武器的 dragCx（新建标量叶子是安全的）。返回写的字段名。"""
    node, key = weapon_dragcx_path(gun)
    if node is None or not isinstance(node, dict):
        raise KeyError("该武器没有可编辑的 dragCx")
    set_float(node, key, float(value))
    return key


# ------------------------------------------------------------------ 炸弹（bomb 块）
# 实测 gamedata/weapons/bombguns/de_sc50.blk：顶层 bombGun:b=true + bomb 块，
# 装药在 bomb/explosiveType（如 fp60_40）+ bomb/explosiveMass；弹型 bomb/bulletType=he_bomb。
# 炸弹不是炮的 bullet 列表（gun_belts 返回空），所以单独提供编辑入口。
BOMB_EDIT_FIELDS = ("explosiveType", "explosiveMass", "mass", "caliber", "length",
                    "dragCx", "bulletType", "warheadMass")


def bomb_of(gun):
    """gun blk → bomb 块。无则返回 None。"""
    b = first(gun, "bomb")
    return b if isinstance(b, dict) else None


def bomb_summary(bnode):
    """bomb 块 → 可编辑摘要（字符串字段用 gvt，标量用 num_plain）。"""
    out = {}
    for f in BOMB_EDIT_FIELDS:
        if Name.of(f) in bnode:
            out[f] = gvt(bnode, f) if f in ("explosiveType", "bulletType") else num_plain(gv(bnode, f))
    out["guidanceType"] = gvt(bnode, "guidanceType") or ""
    out["iconType"] = gvt(bnode, "iconType") or ""
    out["seeker"] = seeker_summary(bnode)
    return out


def set_bomb(bnode, fields):
    """原地改 bomb 块的可编辑叶子（explosiveType/bulletType 是字符串，其余浮点）。"""
    wrote = []
    for f, v in (fields or {}).items():
        if v in (None, ""):
            continue
        if f not in BOMB_EDIT_FIELDS:
            raise KeyError(f"不支持的炸弹字段 {f}")
        if f in ("explosiveType", "bulletType"):
            set_str(bnode, f, str(v))
        else:
            set_float(bnode, f, float(v))
        wrote.append(f)
    return wrote


# ------------------------------------------------------------------ 干扰物发射器（热焰弹/箔条）
# 实测 dump gamedata/weapons/rocketguns/countermeasure_*.blk（f-4e / a_10a_late / mig-21_bis）：
#   * 结构是「炮/弹链」结构（顶层 bullet 列表），**不是** rocket 块（rocket_of 返回 None）。
#   * 干扰物数量 = 顶层 `bullets`（Int，实测 90 = 热焰弹+箔条总数）。
#   * 其余标量：bulletsCluster（Int，每簇数量，chaff_only=0 / split_launcher=1）、
#     shotFreq（Float，100）、dragCx（Float，5e-05）、mass（Float，chaff_only=0.15 / split_launcher_jet=0.0）、
#     reloadTime（Float，48.0）。
#   * 飞机通过 WeaponSlots/WeaponPreset/Weapon/blk 引用；Weapon.bullets 是每挂点配额
#     （实测 f-4e=15/30、a_10a_late=120、mig-21_bis=32），发射器文件 bullets=90 是发射器本身容量。
COUNTERMEASURE_FIELDS = ("bullets", "bulletsCluster", "shotFreq", "dragCx", "mass", "reloadTime")

# 口径/长度不在顶层，而在 bullet[0]/rocket 子块里（实测 countermeasure_chaff_only.blk：
#   bullet{bulletType=chff, rocket{caliber=0.026, length=0.08, bulletType=flare}}）。
# 即「大口径」与「普通」的核心差异 = bullet/rocket/caliber（0.026 vs 0.05，单位 m）
# + bullet/rocket/length（0.08 vs 0.2）。
COUNTERMEASURE_ROCKET_FIELDS = ("caliber", "length")


def is_countermeasure_blk(blk):
    """blk 路径是否是干扰物发射器（countermeasure_*.blk）。"""
    return "countermeasure" in str(blk or "").lower()


def _countermeasure_rocket(gun):
    """countermeasure_*.blk → 第一个 bullet 的 rocket 子块（口径/长度所在）。无则返回 None。

    bullet 是重名 list（可能有多个），口径/长度取 bullet[0] 的 rocket 子块。
    """
    bullets = all_of(gun, "bullet")
    if not bullets or not isinstance(bullets[0], dict):
        return None
    r = first(bullets[0], "rocket")
    return r if isinstance(r, dict) else None


def countermeasure_summary(gun):
    """countermeasure_*.blk → 可编辑标量摘要。

    顶层 6 字段（bullets/bulletsCluster/shotFreq/dragCx/mass/reloadTime）+
    bullet[0]/rocket 子块里的 caliber（口径，m）/ length（长度，m）。
    """
    out = {f: num_plain(gv(gun, f)) for f in COUNTERMEASURE_FIELDS if Name.of(f) in gun}
    r = _countermeasure_rocket(gun)
    if r is not None:
        for f in COUNTERMEASURE_ROCKET_FIELDS:
            if Name.of(f) in r:
                out[f] = num_plain(gv(r, f))
    return out


def set_countermeasure(gun, fields):
    """原地改干扰物发射器的标量叶子。

    顶层 bullets/bulletsCluster 是 Int、其余顶层是 Float；
    caliber/length 在 bullet[0]/rocket 子块里（Float，单位 m），只改叶子不重赋父节点。
    """
    wrote = []
    for f, v in (fields or {}).items():
        if v in (None, ""):
            continue
        if f in COUNTERMEASURE_ROCKET_FIELDS:
            r = _countermeasure_rocket(gun)
            if r is None:
                raise KeyError(f"该干扰物发射器没有 bullet/rocket 子块（找不到 {f}）")
            set_float(r, f, float(v))
            wrote.append(f)
            continue
        if f not in COUNTERMEASURE_FIELDS:
            raise KeyError(f"不支持的干扰物字段 {f}")
        if f in ("bullets", "bulletsCluster"):
            set_int(gun, f, int(float(v)))
        else:
            set_float(gun, f, float(v))
        wrote.append(f)
    return wrote


# ------------------------------------------------------------------ 飞机
# 飞机三块数据（实测 me-262a-1a / fw-190d-9 定位）：
#   ① 装甲：   gamedata/flightmodels/<unit>.blk 的 DamageParts —— 分组名 = 材质类
#              （armor10 / steel_pilot / glass90 …），部件名 = <name>_dm（字段 hp /
#              genericDamageMult / fireProtectionHp）；材质类的 armorThickness /
#              armorThrough / armorQuality 等在共享库 gamedata/flightmodels/dm/
#              armorclasses.blk（全局，改一处影响所有用该材质的飞机）。
#   ② 安定面/舵面系数：gamedata/flightmodels/fm/<unit>.blk 顶层 + Areas / Focus /
#              Aerodynamics（Stab / Fin / Fuselage）。
#   ③ 蒙皮等效厚度：dural / dural2 / dural3 / dural40 等“蒙皮”材质类（armorclasses.blk），
#              机身/机翼蒙皮在 c_dural7 组、舵面在 c_dural3 组、翼梁在 dural40 组。
AIR_ARMORCLASS = "gamedata/flightmodels/dm/armorclasses.blk"


def air_fm_candidates(unit):
    """该机气动模型的候选成员路径（按优先级从高到低）。

    注意：unit id 与 fm 文件名**不一定一致**（a_10a_early 的 fmFile 是
    `fm/a-10a_early.blk`，连字符），权威来源是 unit blk 顶层的 fmFile 字段。
    server.Store.air_fm_rel() 会先查 fmFile，再依次试这里的候选。
    """
    u = str(unit or "").strip()
    if not u:
        return []
    return [f"gamedata/flightmodels/fm/{u}.blk",
            f"gamedata/flightmodels/{u}.blk"]


def air_fm_rel(unit):
    """（保留兼容）老逻辑拼出来的气动模型路径。新代码请用 air_fm_candidates()
    或 server.Store.air_fm_rel()，否则 A-10 全家等 500+ 架飞机找不到 fm。"""
    return f"gamedata/flightmodels/fm/{unit}.blk"


def gplain(node, key):
    """取标量或 p2 字段的纯值：元组转 list，标量转 number（给 JSON 用）。"""
    v = first(node, key)
    v = getattr(v, "value", v)
    if isinstance(v, (tuple, list)):
        return [num_plain(x) for x in v]
    return num_plain(v)


# 材质类里跟“装甲/损伤”相关的字段（armorclasses.blk 每个材质类都可能带其中一部分）
ARMORCLASS_FIELDS = (
    "armorThickness", "armorThrough", "armorQuality",
    "genericArmorQuality", "shatterArmorQuality", "explosionArmorQuality",
    "restrainDamage", "ricochetAngle", "ricochetCosinePower", "ricochetDamage",
    "genericEffectiveThicknessMax", "shatterEffectiveThicknessMax",
    "explosionEffectiveThicknessMax",
)


def armorclass_info(ac, name):
    """从 armorclasses.blk 取某材质类的信息。
    装甲类返回 {name, kind:'armor', armorThickness, armorThrough, …}；
    复合类（如 c_dural3 {dural:0.9, dural3:0.1}）返回 {name, kind:'composite', mix:{…}}。"""
    node = first(ac, name)
    if not isinstance(node, dict):
        return None
    info = {"name": str(name), "kind": "armor"}
    for f in ARMORCLASS_FIELDS:
        if Name.of(f) in node:
            info[f] = num_plain(gv(node, f))
    if "armorThickness" not in info and "armorThrough" not in info:
        info["kind"] = "composite"
        mix = {}
        for k in node.keys():
            v = first(node, k)
            if v is None or isinstance(v, (dict, list, tuple)):
                continue
            mix[str(k)] = num_plain(v)
        info["mix"] = mix
    return info


AIR_PART_FIELDS = ("hp", "genericDamageMult", "fireProtectionHp", "armorThickness")


def air_damage_groups(tree):
    """飞机 DamageParts → [{group, node, parts:[{name, node, hp, genericDamageMult,
    fireProtectionHp}]}]。分组名就是 armorclasses.blk 里的材质类名。"""
    dmg = first(tree, "DamageParts")
    out = []
    if not isinstance(dmg, dict):
        return out
    for gk in dmg.keys():
        gnode = first(dmg, gk)
        if not isinstance(gnode, dict):
            continue
        parts = []
        for pk in gnode.keys():
            pnode = first(gnode, pk)
            if not isinstance(pnode, dict):
                continue
            parts.append({"name": str(pk), "node": pnode,
                          "hp": gplain(pnode, "hp"),
                          "genericDamageMult": gplain(pnode, "genericDamageMult"),
                          "fireProtectionHp": gplain(pnode, "fireProtectionHp"),
                          "armorThickness": gplain(pnode, "armorThickness"),
                          "armorClass": (gvt(pnode, "armorClass")
                                         if isinstance(pnode, dict) else None)})
        out.append({"group": str(gk), "node": gnode, "parts": parts})
    return out


def _de_scalar(x):
    """DamageEffects 值解包（单元素 list / 标量包装 → Python 原生）。"""
    if hasattr(x, "keys"):
        return {str(k): _de_scalar(x[k]) for k in x.keys()}
    if isinstance(x, list):
        if len(x) == 1:
            return _de_scalar(x[0])
        return [_de_scalar(i) for i in x]
    for a in ("value", "v"):
        if hasattr(x, a):
            try:
                v = getattr(x, a)
                if v is not x:
                    return _de_scalar(v)
            except Exception:
                pass
    if isinstance(x, bool):
        return bool(x)
    if isinstance(x, int):
        return int(x)
    if isinstance(x, float):
        return float(x)
    if isinstance(x, str):
        return str(x)
    return str(x)


def damage_effects(tree):
    """DamageEffects → 受击/击毁强制效果（cut + 跨部件 <part>_dm）。

    返回 {"parts": {name: {"onHit": [...], "onKill": [...]}}, "order": [...],
          "forcedBy": {target: [{part, mode, index, value, damage, damageType, cut}]},
          "count": 规则数}
    每条规则：{"damage"?, "damageType"?, "cut"?, "targets": {<部件>: 值}, "others": {…}}。
    只读辅助（fix309）：不改树；air/heli 的 cut/跨部件规则；tank/ship 的 part 规则不参与 cut 摘要。
    """
    out = {"parts": {}, "order": [], "forcedBy": {}, "count": 0}
    de = first(tree, "DamageEffects")
    if not isinstance(de, dict):
        return out
    try:
        part = de["part"]
    except Exception:
        return out
    items = part if isinstance(part, list) else ([part] if isinstance(part, dict) else [])
    for it in items:
        if not isinstance(it, dict):
            continue
        try:
            raw_name = it["name"]
        except Exception:
            continue
        nm0 = _de_scalar(raw_name)
        names = [str(x) for x in (nm0 if isinstance(nm0, list) else [nm0]) if x not in (None, "")]
        if not names:
            continue
        info = {}
        for mode in ("onHit", "onKill"):
            try:
                rv = it[mode]
            except Exception:
                rv = None
            if rv is None:
                continue
            rules = rv if isinstance(rv, list) else ([rv] if isinstance(rv, dict) else [])
            lst = []
            for r in rules:
                if not isinstance(r, dict):
                    continue
                canon = {"targets": {}, "others": {}}
                for k in r.keys():
                    ks = str(k)
                    val = _de_scalar(r[k])
                    if ks in ("damage", "cut", "damageType"):
                        canon[ks] = val
                    elif ks.endswith("_dm") and isinstance(val, (int, float)) and not isinstance(val, bool):
                        canon["targets"][ks] = val
                    else:
                        canon["others"][ks] = val
                lst.append(canon)
            if lst:
                info[mode] = lst
        if not info:
            continue
        for nm in names:
            if nm not in out["parts"]:
                out["parts"][nm] = {}
                out["order"].append(nm)
            for mode, lst in info.items():
                out["parts"][nm].setdefault(mode, []).extend(lst)
                for idx, canon in enumerate(lst):
                    for tgt, tv in canon["targets"].items():
                        out["forcedBy"].setdefault(tgt, []).append({
                            "part": nm, "mode": mode, "index": idx, "value": tv,
                            "damage": canon.get("damage"), "damageType": canon.get("damageType"),
                            "cut": canon.get("cut"),
                        })
                    out["count"] += 1
    return out


# ---- DamageEffects 写入（fix334）：受击/击毁强制切断规则可编辑（cut / 跨部件 *_dm / 阈值）
DE_MODES = ("onHit", "onKill")


def _de_try_num(v):
    """尝试转 float；bool/None/非数/NaN/Inf 返回 None。"""
    import math
    if isinstance(v, bool) or v is None:
        return None
    try:
        f = float(v)
    except Exception:
        return None
    return f if math.isfinite(f) else None


def _de_items(tree):
    """DamageEffects.part 的原始条目（DictSection 列表）。"""
    de = first(tree, "DamageEffects")
    if not isinstance(de, dict):
        return []
    try:
        raw = de["part"]
    except Exception:
        return []
    items = raw if isinstance(raw, list) else ([raw] if isinstance(raw, dict) else [])
    return [it for it in items if isinstance(it, dict)]


def _de_item_names(it):
    """一条 part 条目声明的部件名（name 可能是单值或多值）。"""
    try:
        v = _de_scalar(it["name"])
    except Exception:
        return []
    return [str(x) for x in (v if isinstance(v, list) else [v]) if x not in (None, "")]


def _de_raw_rules(it, mode):
    """该 part 条目下某阶段（onHit/onKill）的原始规则列表对象；不存在返回 None。"""
    if mode not in DE_MODES:
        return None
    try:
        v = it[Name.of(mode)]
    except Exception:
        return None
    return v if isinstance(v, list) else None


def _de_rule_keys(r):
    return {str(k) for k in r.keys()}


def _de_known_targets(tree):
    """可作为跨部件目标的部件名（DamageEffects 规则里出现过的 + DamageParts 里的）。"""
    names = set()
    for it in _de_items(tree):
        names.update(_de_item_names(it))
    dmg = first(tree, "DamageParts")
    if isinstance(dmg, dict):
        for gk in dmg.keys():
            g = first(dmg, gk)
            if isinstance(g, dict):
                for pk in g.keys():
                    names.add(str(pk))
    return names


def _de_find(tree, part, mode, index):
    """按 damage_effects() 合并后的序号定位一条规则 → (item, 原始规则列表, 列表内下标)。"""
    if mode not in DE_MODES:
        raise KeyError("mode 只能是 onHit 或 onKill")
    try:
        idx = int(index)
    except Exception:
        raise KeyError("缺少规则序号 index")
    if idx < 0:
        raise KeyError("index 不能为负数")
    g = 0
    for it in _de_items(tree):
        if part not in _de_item_names(it):
            continue
        rules = _de_raw_rules(it, mode)
        if not rules:
            continue
        for ri, r in enumerate(rules):
            if not isinstance(r, dict):
                continue
            if g == idx:
                return it, rules, ri
            g += 1
    raise KeyError("找不到规则 %s.%s[%d]（可能已被改动，请刷新后重试）" % (part, mode, idx))


def _de_num(v, lo, hi, label):
    f = _de_try_num(v)
    if f is None:
        raise ValueError("%s 必须是数字" % label)
    if f < lo or f > hi:
        raise ValueError("%s 超出允许范围 %g..%g（当前 %g）" % (label, lo, hi, f))
    return f


def _de_target_key(k, known):
    k = str(k)
    if not k.endswith("_dm"):
        raise ValueError("跨部件目标名必须以 _dm 结尾：%s" % k)
    if k not in known:
        raise ValueError("跨部件目标不存在：%s" % k)
    return k


def damage_effect_edit(tree, ch):
    """编辑 DamageEffects 受击/击毁强制切断规则（fix334，只动指定字段/目标键）。

    ch = {part, op, mode?, index?, damage?, cut?, targets?, target?, factor?}
      op='set'            改一条规则：damage / cut / targets（targets 值为 null 或空串 = 删该目标键）
      op='delete'         删一条规则
      op='delete_target'  删一条规则的某个跨部件目标键（target=）
      op='add'            给 (part, mode) 追加一条新规则（至少 damage/cut/targets 之一）
      op='silence'        关闭本部件强制切断：本部件规则 cut→0、本部件规则的目标值→0、
                          其它部件规则里指向本部件的目标值→0（不改 hp/视觉/阈值）
      op='raise'          提高阈值：本部件规则 + 指向本部件的规则里 damage×factor（默认 3；
                          无 damage 的无条件规则不动，计入 unconditional）
    保留 flame/smoke/nothing/leak/... 等其它字段与 damageType；返回 {"changed": bool, ...}。
    """
    part = str(ch.get("part") or "")
    op = str(ch.get("op") or "set")
    items = _de_items(tree)
    if op not in ("set", "delete", "delete_target", "add", "silence", "raise"):
        raise ValueError("不支持的 op：%s" % op)
    if not part:
        raise KeyError("缺少部件名 part")
    own_names = set()
    for it in items:
        own_names.update(_de_item_names(it))

    # ---------------- 整部件快捷操作
    if op == "silence":
        if part not in own_names:
            raise KeyError("DamageEffects 里没有部件 %s" % part)
        cut_n = own_n = in_n = 0
        for it in items:
            names = set(_de_item_names(it))
            is_own = part in names
            for mode in DE_MODES:
                for r in (_de_raw_rules(it, mode) or []):
                    if not isinstance(r, dict):
                        continue
                    rk = _de_rule_keys(r)
                    if is_own and "cut" in rk:
                        cur = _de_try_num(_de_scalar(r["cut"]))
                        if cur is None or cur != 0.0:
                            set_float(r, "cut", 0.0)
                            cut_n += 1
                    for tk in [k for k in rk if k.endswith("_dm")]:
                        if is_own:
                            cur = _de_try_num(_de_scalar(r[tk]))
                            if cur is None or cur != 0.0:
                                set_float(r, tk, 0.0)
                                own_n += 1
                        elif tk == part:
                            cur = _de_try_num(_de_scalar(r[tk]))
                            if cur is None or cur != 0.0:
                                set_float(r, tk, 0.0)
                                in_n += 1
        return {"op": op, "part": part, "changed": bool(cut_n or own_n or in_n),
                "cutZeroed": cut_n, "ownTargetsZeroed": own_n, "incomingZeroed": in_n}

    if op == "raise":
        if part not in own_names:
            raise KeyError("DamageEffects 里没有部件 %s" % part)
        factor = _de_num(ch.get("factor", 3), 1.0001, 100.0, "factor")
        raised = uncond = 0
        for it in items:
            names = set(_de_item_names(it))
            is_own = part in names
            for mode in DE_MODES:
                for r in (_de_raw_rules(it, mode) or []):
                    if not isinstance(r, dict):
                        continue
                    rk = _de_rule_keys(r)
                    targets = [k for k in rk if k.endswith("_dm")]
                    own_cut = is_own and ("cut" in rk or targets)
                    incoming = (not is_own) and (part in targets)
                    if not (own_cut or incoming):
                        continue
                    if "damage" in rk:
                        cur = _de_try_num(_de_scalar(r["damage"]))
                        if cur is None:
                            uncond += 1
                            continue
                        nv = min(cur * factor, 1e6)
                        if nv != cur:
                            set_float(r, "damage", nv)
                            raised += 1
                    else:
                        uncond += 1
        return {"op": op, "part": part, "factor": factor,
                "changed": raised > 0, "raised": raised, "unconditional": uncond}

    # ---------------- 单条规则操作
    if op in ("set", "delete", "delete_target"):
        mode = str(ch.get("mode") or "")
        it, rules, ri = _de_find(tree, part, mode, ch.get("index"))
        r = rules[ri]
        if op == "delete":
            rules.pop(ri)
            removed_mode = False
            if not rules:
                try:
                    del it[Name.of(mode)]
                    removed_mode = True
                except Exception:
                    pass
            return {"op": op, "part": part, "mode": mode, "index": int(ch["index"]),
                    "changed": True, "modeRemoved": removed_mode}
        if op == "delete_target":
            target = str(ch.get("target") or "")
            if target not in _de_rule_keys(r):
                raise KeyError("这条规则里没有目标 %s" % target)
            del r[Name.of(target)]
            return {"op": op, "part": part, "mode": mode, "index": int(ch["index"]),
                    "target": target, "changed": True}
        # set
        changed = False
        rk = _de_rule_keys(r)
        if ch.get("damage") is not None:
            v = _de_num(ch["damage"], 0.0, 1e6, "damage")
            cur = _de_try_num(_de_scalar(r["damage"])) if "damage" in rk else None
            if cur is None or cur != v:
                set_float(r, "damage", v)
                changed = True
        if ch.get("cut") is not None:
            v = _de_num(ch["cut"], 0.0, 1.0, "cut")
            cur = _de_try_num(_de_scalar(r["cut"])) if "cut" in rk else None
            if cur is None or cur != v:
                set_float(r, "cut", v)
                changed = True
        targets = ch.get("targets") or {}
        if not isinstance(targets, dict):
            raise ValueError("targets 必须是对象")
        if targets:
            known = _de_known_targets(tree)
            for k, val in targets.items():
                tk = _de_target_key(k, known)
                rk = _de_rule_keys(r)
                if val is None or val == "":
                    if tk in rk:
                        del r[Name.of(tk)]
                        changed = True
                    continue
                v = _de_num(val, 0.0, 1.0, tk)
                cur = _de_try_num(_de_scalar(r[tk])) if tk in rk else None
                if cur is None or cur != v:
                    set_float(r, tk, v)
                    changed = True
        return {"op": op, "part": part, "mode": mode, "index": int(ch["index"]),
                "changed": changed}

    # ---------------- add
    mode = str(ch.get("mode") or "")
    if mode not in DE_MODES:
        raise KeyError("mode 只能是 onHit 或 onKill")
    if part not in own_names:
        raise KeyError("DamageEffects 里没有部件 %s（不能给它新增规则）" % part)
    rule = DictSection()
    if ch.get("damage") is not None:
        set_float(rule, "damage", _de_num(ch["damage"], 0.0, 1e6, "damage"))
    if ch.get("cut") is not None:
        set_float(rule, "cut", _de_num(ch["cut"], 0.0, 1.0, "cut"))
    targets = ch.get("targets") or {}
    if isinstance(targets, dict):
        known = _de_known_targets(tree)
        for k, val in targets.items():
            if val is None or val == "":
                continue
            tk = _de_target_key(k, known)
            set_float(rule, tk, _de_num(val, 0.0, 1.0, tk))
    if not [k for k in rule.keys()]:
        raise ValueError("新增规则至少要有 damage / cut / 跨部件目标 之一")
    for cand in items:
        if part not in _de_item_names(cand):
            continue
        rules = _de_raw_rules(cand, mode)
        if rules is None:
            cand[Name.of(mode)] = [rule]
            newidx = 0
        else:
            newidx = len(rules)
            rules.append(rule)
        return {"op": op, "part": part, "mode": mode, "index": newidx, "changed": True}
    raise KeyError("DamageEffects 里没有部件 %s" % part)


# ---- 安定面/舵面系数（fm blk）
AIR_TOP_FIELDS = (
    "AileronEffectiveSpeed", "RudderEffectiveSpeed", "ElevatorsEffectiveSpeed",
    "AileronPowerLoss", "RudderPowerLoss", "ElevatorPowerLoss",
    "AileronSens", "RudderSens", "ElevatorSens",
    "AileronAngles", "ElevatorAngles", "RudderAngles",
    "Wingspan", "Length", "StabWidth", "FinHeight",
    "SweptWingAngle", "WingTaperRatio", "WingAngle", "StabAngle", "KeelAngle",
)
AIR_AREAS_FIELDS = ("Aileron", "Stabilizer", "Elevator", "Keel", "Rudder", "Fuselage")
AIR_FOCUS_FIELDS = ("Stabilizer", "Keel", "Rudder", "FocusOffset", "WingV")
AIR_AERO_TOP_FIELDS = ("OswaldsEfficiencyNumber", "lineClCoeff", "StabFlowInertia",
                       "VertStabFlowInertia", "DownwashType", "DownwashCoeff", "ClToCmCoeff")
AIR_SURFACE_FIELDS = ("OswaldsEfficiencyNumber", "lineClCoeff", "Cl0",
                      "alphaCritHigh", "alphaCritLow", "ClCritHigh", "ClCritLow",
                      "CdMin", "AfterCritParabAngle", "AfterCritDeclineCoeff")

# ============================ 两套气动方言 ============================
# 旧方言（518 架，如 Me-262）：气动面在**顶层** Areas{...} / Focus{...}，
#   系数在 Aerodynamics{ OswaldsEfficiencyNumber … } 与 Aerodynamics/Stab|Fin|Fuselage。
#   → air_aero_info 的 areas/focus/aerodynamics/stab/fin/fuselage 六个桶。
# 新方言（1144 架，A-10 全系 / I-16 / Bf-110 / 大部分喷气与直升机）：气动面拆成
#   Aerodynamics/WingPlane{ 几何, Areas{...}, Arm{...} }、
#   Aerodynamics/FuselagePlane|HorStabPlane|VerStabPlane{ Span Angle Arm FlowInertia … }，
#   操纵面在 Aerodynamics/Ailerons|Elevator|Rudder。
#   两套不通用：只认旧方言时 A-10 的「气动」页一个输入框都渲染不出来。
# 实测分布（1665 架）：WingPlane 方言 1136 / 旧方言 518 / 两者都有 8（AH-64 等）/ 无气动块 3。
AERO_WING_GEOM = ("Span", "SweptAngle", "TaperRatio", "Angle", "VAngle",
                  "SpinCdloss", "SpinClloss", "DownwashType", "DownwashCoeff")
AERO_WING_AREAS = ("LeftIn", "LeftMid", "LeftOut", "RightIn", "RightMid",
                   "RightOut", "Aileron")
AERO_WING_ARM = ("Arm", "ClToCmCoeff", "SineAosMultiplier", "VFocusMultiplier", "AoaShift")
AERO_FUSELAGE_PLANE = ("Span", "Angle", "Arm")
AERO_FUSELAGE_AREAS = ("Main",)
AERO_HORSTAB = ("Span", "Angle", "Arm", "FlowInertia", "ClockWiseAOA")
AERO_HORSTAB_AREAS = ("Main", "Elevator")
AERO_VERSTAB = ("Span", "Angle", "Arm", "FlowInertia", "SlipStreamDistance")
AERO_VERSTAB_AREAS = ("Main", "Rudder")
# 操纵面（Ailerons / Elevator / Rudder 三个块的公共字段；Angle* 是 p2 对）
AERO_CTRL_SURF = ("AnglesRoll", "AnglesPitch", "AnglesYaw", "Sensitivity",
                  "ArcadeSensitivityMultiplier", "SensitivityWingAoa")

# bucket 名 → 子块路径（新方言）。bucket 名刻意和旧方言区分（fusplane ≠ fuselage）。
AERO_WINGPLANE_BUCKETS = (
    ("wing", "Aerodynamics/WingPlane"),
    ("wingAreas", "Aerodynamics/WingPlane/Areas"),
    ("wingArm", "Aerodynamics/WingPlane/Arm"),
    ("fusplane", "Aerodynamics/FuselagePlane"),
    ("fusplaneAreas", "Aerodynamics/FuselagePlane/Areas"),
    ("horstab", "Aerodynamics/HorStabPlane"),
    ("horstabAreas", "Aerodynamics/HorStabPlane/Areas"),
    ("verstab", "Aerodynamics/VerStabPlane"),
    ("verstabAreas", "Aerodynamics/VerStabPlane/Areas"),
    ("ailerons", "Aerodynamics/Ailerons"),
    ("elevator", "Aerodynamics/Elevator"),
    ("rudder", "Aerodynamics/Rudder"),
)


def _scalar_dict(node, fields):
    out = {}
    for f in fields:
        if node is not None and Name.of(f) in node:
            out[f] = gplain(node, f)
    return out


def air_aero_info(fm):
    """fm blk → 气动字段，**两套方言都读**（自动识别，互不覆盖）。

    旧方言：顶层 Areas/Focus + Aerodynamics/Stab|Fin|Fuselage → areas/focus/aerodynamics/stab/fin/fuselage
    新方言：Aerodynamics/WingPlane（含 Areas/Arm）、FuselagePlane、HorStabPlane、VerStabPlane、
            Ailerons/Elevator/Rudder → wing/wingAreas/wingArm/…/ailerons/elevator/rudder
    另外给出 hasWingPlane / hasClassic / dialect，前端据此标注"当前是哪套格式"。
    """
    aero = first(fm, "Aerodynamics")
    wp = first(aero, "WingPlane")
    fp = first(aero, "FuselagePlane")
    hs = first(aero, "HorStabPlane")
    vs = first(aero, "VerStabPlane")
    out = {
        # ---- 旧方言
        "top": _scalar_dict(fm, AIR_TOP_FIELDS),
        "areas": _scalar_dict(first(fm, "Areas"), AIR_AREAS_FIELDS),
        "focus": _scalar_dict(first(fm, "Focus"), AIR_FOCUS_FIELDS),
        "aerodynamics": _scalar_dict(aero, AIR_AERO_TOP_FIELDS),
        "stab": _scalar_dict(first(aero, "Stab"), AIR_SURFACE_FIELDS),
        "fin": _scalar_dict(first(aero, "Fin"), AIR_SURFACE_FIELDS),
        "fuselage": _scalar_dict(first(aero, "Fuselage"), AIR_SURFACE_FIELDS),
        # ---- 新方言（WingPlane 系）
        "wing": _scalar_dict(wp, AERO_WING_GEOM),
        "wingAreas": _scalar_dict(first(wp, "Areas"), AERO_WING_AREAS),
        "wingArm": _scalar_dict(first(wp, "Arm"), AERO_WING_ARM),
        "fusplane": _scalar_dict(fp, AERO_FUSELAGE_PLANE),
        "fusplaneAreas": _scalar_dict(first(fp, "Areas"), AERO_FUSELAGE_AREAS),
        "horstab": _scalar_dict(hs, AERO_HORSTAB),
        "horstabAreas": _scalar_dict(first(hs, "Areas"), AERO_HORSTAB_AREAS),
        "verstab": _scalar_dict(vs, AERO_VERSTAB),
        "verstabAreas": _scalar_dict(first(vs, "Areas"), AERO_VERSTAB_AREAS),
    }
    for bname, _path in AERO_WINGPLANE_BUCKETS[-3:]:      # ailerons/elevator/rudder
        node = first(aero, {"ailerons": "Ailerons", "elevator": "Elevator",
                            "rudder": "Rudder"}[bname])
        out[bname] = _scalar_dict(node, AERO_CTRL_SURF)
    # 方言识别：hasWingPlane 看几何子块（操纵面单独存在时不算新方言主体）
    planes = (out["wing"] or out["fusplane"] or out["horstab"] or out["verstab"]
              or out["wingAreas"] or out["horstabAreas"] or out["verstabAreas"]
              or out["fusplaneAreas"])
    classic = (out["areas"] or out["focus"] or out["stab"] or out["fin"] or out["fuselage"])
    out["hasWingPlane"] = bool(planes)
    out["hasClassic"] = bool(classic)
    out["dialect"] = ("mixed" if planes and classic
                      else "wingplane" if planes
                      else "classic" if classic
                      else None)
    return out


def set_vec3(node, key, x, y, z):
    """写 p3 字段（Float3 / Int3）。必须沿用原类型，否则编码错。"""
    cur = first(node, key)
    cls = type(cur) if isinstance(cur, tuple) and hasattr(cur, "of") else Float3
    try:
        node[Name.of(key)] = [cls.of((float(x), float(y), float(z)))]
    except Exception:
        node[Name.of(key)] = [Float3.of((float(x), float(y), float(z)))]


def set_scalar_or_vec(node, key, value):
    """按现有值类型回写标量/p2/p3：3 元组 → vec3（Arm 焦点坐标等），
    2 元组 → vec2，bool → bool，int → int，否则 float。只原地改叶子，安全。"""
    cur = first(node, key)
    curv = getattr(cur, "value", cur)
    if isinstance(curv, (tuple, list)):
        n = len(curv)
        vals = list(value) if isinstance(value, (tuple, list)) else None
        if n == 3:
            if vals and len(vals) == 3:
                set_vec3(node, key, vals[0], vals[1], vals[2])
            else:
                set_vec3(node, key, float(value), float(value), float(value))
        elif vals and len(vals) == 2:
            set_vec2(node, key, vals[0], vals[1])
        else:
            set_vec2(node, key, float(value), float(value))
    elif isinstance(curv, bool):
        set_bool(node, key, bool(value))
    elif isinstance(curv, int):
        set_int(node, key, int(float(value)))
    else:
        set_float(node, key, float(value))


_AERO_BUCKETS = (("top", None), ("areas", "Areas"), ("focus", "Focus"),
                 ("aerodynamics", "Aerodynamics"), ("stab", "Aerodynamics/Stab"),
                 ("fin", "Aerodynamics/Fin"), ("fuselage", "Aerodynamics/Fuselage")) \
    + AERO_WINGPLANE_BUCKETS


def air_aero_bucket_names():
    """所有可写的气动 bucket 名（前端 data-aa 的 bucket 必须在这份清单里）。"""
    return tuple(b for b, _p in _AERO_BUCKETS)


def set_air_aero(fm, buckets):
    """按 bucket 写回 fm 气动字段。buckets 里的 key 只能是上面白名单里的名字。"""
    wrote = 0
    for bname, path in _AERO_BUCKETS:
        vals = buckets.get(bname) or {}
        if not vals:
            continue
        node = fm
        for seg in (path or "").split("/"):
            if seg:
                node = first(node, seg)
                if node is None:
                    break
        if node is None:
            continue
        for k, v in vals.items():
            if v is None or v == "":
                continue
            if Name.of(k) not in node:
                continue          # 只改已有叶子；不存在的字段不凭空造（避免字段名打错）
            set_scalar_or_vec(node, k, v)
            wrote += 1
    return wrote


def air_material_apply(ac, material, fields):
    """改 armorclasses.blk 里某个材质类的标量叶子（armorThickness/armorThrough/…）。
    这是**全局**材质库，改一处影响所有用该材质的飞机。返回写了几个字段。"""
    node = first(ac, material)
    if not isinstance(node, dict):
        raise KeyError(f"armorclasses.blk 里没有材质 {material}")
    wrote = 0
    for f, v in (fields or {}).items():
        if v is None or v == "":
            continue
        if f not in ARMORCLASS_FIELDS:
            raise KeyError(f"不支持的材质字段 {f}")
        set_float(node, f, float(v))
        wrote += 1
    return wrote


# ---- 出击油量（起飞油量）＝ fm blk 的 Mass 块油箱容量（kg）
# 实测 dump fw-190d-9 / me-262a-1a 的 gamedata/flightmodels/fm/<unit>.blk：
#   Mass/MaxFuelMass0              = 满油总量（kg）：fw-190d-9=388、me-262=1950
#   Mass/Parts/tankN_capacity      = 各油箱容量（kg），之和 = MaxFuelMass0
#   Mass/Parts/tankN_external      = 是否外挂（副油箱，Bool，可能缺省）
#   Mass/Parts/tankN_priority      = 供油优先级（Int）
#   Mass/EmptyMass / Mass/Takeoff  = 空重 / 起飞重量（kg，只读展示）
#   Mass/SeparateFuelTanks         = 是否分箱供油（Bool）
# 而出击界面「最低/20分钟/30分钟/满油」选的是**占总油量的比例**，实际油量由
# 上述总量 + 发动机 FuelConsumptionOn* 换算；wpcost 里**没有**按预设的油量数值
# （全库只搜到 modifications/<fuel_type> 燃油牌号改装件 + 副油箱挂载，都不是油量）。
AIR_FUEL_TANK_RE = __import__("re").compile(r"^tank(\d+)_capacity$")


def air_fuel_info(fm):
    """fm blk → 出击油量摘要：满油总量 MaxFuelMass0 + 各油箱 tankN_capacity。

    返回 {maxFuelMass0, emptyMass, takeoff, separateFuelTanks, advancedMass,
          tanks:[{name, capacity, external, priority, system}]}。"""
    mass = first(fm, "Mass")
    if not isinstance(mass, dict):
        return {"maxFuelMass0": None, "tanks": []}
    parts = first(mass, "Parts")
    tanks = []
    if isinstance(parts, dict):
        for k in sorted(parts.keys(), key=str):
            ks = str(k)
            m = AIR_FUEL_TANK_RE.match(ks)
            if not m:
                continue
            stem = ks[: -len("_capacity")]     # tank1_capacity → tank1
            tanks.append({
                "name": stem,
                "capacity": num_plain(gv(parts, ks)),
                "external": bool(gv(parts, stem + "_external") or False),
                "priority": num_plain(gv(parts, stem + "_priority")),
                "system": num_plain(gv(parts, stem + "_system")),
            })
    return {
        "maxFuelMass0": num_plain(gv(mass, "MaxFuelMass0")),
        "emptyMass": num_plain(gv(mass, "EmptyMass")),
        "takeoff": num_plain(gv(mass, "Takeoff")),
        "separateFuelTanks": bool(gv(mass, "SeparateFuelTanks") or False),
        "advancedMass": bool(gv(mass, "AdvancedMass") or False),
        "tanks": tanks,
    }


def set_air_fuel(fm, fields):
    """原地改 fm blk 的出击油量：MaxFuelMass0（总量）+ Parts/tankN_capacity（各箱）。
    只改已有叶子；tank 名必须匹配 tankN，且对应 _capacity 叶子必须已存在。
    返回写了几个字段。"""
    fields = fields or {}
    mass = first(fm, "Mass")
    if not isinstance(mass, dict):
        raise KeyError("该机 fm 没有 Mass 块，无法改油量")
    wrote = 0
    if fields.get("maxFuelMass0") not in (None, ""):
        set_float(mass, "MaxFuelMass0", float(fields["maxFuelMass0"]))
        wrote += 1
    tanks = fields.get("tanks") or {}
    parts = first(mass, "Parts")
    if tanks:
        if not isinstance(parts, dict):
            raise KeyError("该机 fm 的 Mass 没有 Parts 块，无法改单箱容量")
        for name, val in tanks.items():
            if val in (None, ""):
                continue
            if not AIR_FUEL_TANK_RE.match(str(name) + "_capacity"):
                raise KeyError(f"油箱名必须是 tankN（收到 {name!r}）")
            key = str(name) + "_capacity"
            if Name.of(key) not in parts:
                raise KeyError(f"Parts 里没有 {key}")
            set_float(parts, key, float(val))
            wrote += 1
    return wrote


# ------------------------------------------------------------------ 主动防御系统（APS，坦克）
# 实测 gamedata/units/tankmodels/{ussr_t_90m_arena_m, il_merkava_mk_4m,
# us_m1a2_sep2_abrams_trophy, ussr_t_72b3_arena_m}.blk：
#   顶层 `ActiveProtectionSystem` 块：model:t="arena_m"/"trophy_hv"（引擎硬编码的 APS 行为）+
#   rearmTime/reactionTime/reloadTime/shotCount/targetSpeed/verAngles/horAngles 标量 +
#   N 个 `*Module` 子块（每个带 dmPart/launcherDmPart 指向 DamageParts 的 aps_sensor/launcher
#   部件、mountNode/turretNodeName/emitter/emitterGenFmt 指向 3D 骨架骨骼、ammo/targets 等）。
#   DamageParts 里配套 aps_shields / aps_sensors(aps_sensor_XX_dm) / aps_launchers(aps_launcher_XX_dm)。
#   注：dmPart/launcherDmPart/mountNode/turretNodeName/emitter 引用的是该车自己的 .grp 骨架骨骼，
#   深拷贝 blk 块本身是安全的，但「拦截弹从哪发射/能否命中」取决于目标车有没有同名骨骼——
#   这是 3D 模型层（本工具只改 blk，不动 .grp），所以给没骨骼的车加 APS 是「数据层面有、视觉/命中未必完整」。
APS_TOP_FIELDS = ("rearmTime", "reactionTime", "reloadTime", "shotCount")
APS_MODULE_FIELDS = ("shotCount", "distance", "sensorDistance", "blastDistance",
                     "reloadTime", "reactionTime", "additionalHeight")


def aps_info(tree):
    """坦克 blk → ActiveProtectionSystem 摘要（顶层标量 + 各 module）。无则 {present:False}。"""
    node = first(tree, "ActiveProtectionSystem")
    if not isinstance(node, dict):
        return {"present": False}
    out = {
        "present": True,
        "model": gvt(node, "model") or "",
        "rearmTime": num_plain(gv(node, "rearmTime")),
        "reactionTime": num_plain(gv(node, "reactionTime")),
        "reloadTime": num_plain(gv(node, "reloadTime")),
        "shotCount": num_plain(gv(node, "shotCount")),
        "targetSpeed": vec2_list(first(node, "targetSpeed")),
        "verAngles": vec2_list(first(node, "verAngles")),
        "horAngles": vec2_list(first(node, "horAngles")),
        "modules": [],
    }
    for k in node.keys():
        m = first(node, k)
        if not isinstance(m, dict):
            continue
        ammo = first(m, "ammo")
        out["modules"].append({
            "name": str(k),
            "dmPart": gvt(m, "dmPart"),
            "launcherDmPart": gvt(m, "launcherDmPart"),
            "shotCount": num_plain(gv(m, "shotCount")),
            "distance": num_plain(gv(m, "distance")),
            "sensorDistance": num_plain(gv(m, "sensorDistance")),
            "blastDistance": num_plain(gv(m, "blastDistance")),
            "reactionTime": num_plain(gv(m, "reactionTime")),
            "reloadTime": num_plain(gv(m, "reloadTime")),
            "explosiveMass": num_plain(gv(ammo, "explosiveMass")) if isinstance(ammo, dict) else None,
        })
    return out


# ------------------------------------------------------------------ 乘员经验/技能点越界修复
# 游戏后端 backend/profile_progression.py 对乘员经验做严格校验：
#   _integer(value, 'Earned crew research experience', maximum=10_000_000)
# 只要存档里积到 10,000,000 以上（或写成浮点/负数），战斗结算就会直接抛
#   "Earned crew research experience must be an integer between 0 and 10000000"
# 这里把乘员状态里的数值统一「取整 + clamp」，供修复入口和写存档前兜底使用。
CREW_XP_MAX = 10_000_000
CREW_POINTS_MAX = 1_000_000_000_000
CREW_FIELD_LIMITS = {
    "earnedExperience": (0, CREW_XP_MAX),
    "skillPoints": (0, CREW_POINTS_MAX),
    "earnedSkillPoints": (0, CREW_POINTS_MAX),
    "purchasedSkillPoints": (0, CREW_POINTS_MAX),
    "spentGold": (0, CREW_POINTS_MAX),
    "xpRemainder": (0, 999_999),
}
# 乘员资质：code 0~2（未训练/专家/王牌）；aceExperience 上限与后端 crew_qualifications._int 一致（1e12）
CREW_QUAL_LIMITS = {"aceExperience": (0, CREW_POINTS_MAX), "code": (0, 2)}


def _clamp_num(v, lo, hi):
    try:
        import math
        f = float(v)
        if math.isnan(f) or math.isinf(f):
            return lo
        n = int(f) if f >= 0 else int(math.ceil(f))
    except Exception:
        return lo
    return max(lo, min(hi, n))


def clamp_crew(profile):
    """把 profile 里所有乘员数值取整并 clamp；返回改动清单（空 = 已正常）。

    覆盖：crewSkills[*] 的 earnedExperience / skillPoints / earnedSkillPoints / xpRemainder，
    以及 crewQualifications[*][*] 的 aceExperience。只改数值字段，不动 skills 结构。
    """
    changed = []
    cs = profile.get("crewSkills")
    if isinstance(cs, dict):
        for key, st in cs.items():
            if not isinstance(st, dict):
                continue
            for field, (lo, hi) in CREW_FIELD_LIMITS.items():
                if field not in st:
                    continue
                old = st.get(field)
                new = _clamp_num(old, lo, hi)
                if new != old:
                    st[field] = new
                    changed.append({"key": str(key), "field": field, "before": old, "after": new})
    cq = profile.get("crewQualifications")
    if isinstance(cq, dict):
        for ckey, units in cq.items():
            if not isinstance(units, dict):
                continue
            for u, st in units.items():
                if not isinstance(st, dict):
                    continue
                for field, (lo, hi) in CREW_QUAL_LIMITS.items():
                    if field not in st:
                        continue
                    old = st.get(field)
                    new = _clamp_num(old, lo, hi)
                    if new != old:
                        st[field] = new
                        changed.append({"key": "%s/%s" % (ckey, u), "field": field,
                                        "before": old, "after": new})
    return changed


def set_aps(tree, fields):
    """原地改 ActiveProtectionSystem：顶层标量 + targetSpeed/verAngles/horAngles（p2）+
    modules 里每个 module 的标量。只改已有叶子，不新增块。返回写的字段名列表。"""
    node = first(tree, "ActiveProtectionSystem")
    if not isinstance(node, dict):
        raise KeyError("该车没有 ActiveProtectionSystem 块（先「从母体复制一套」）")
    fields = fields or {}
    wrote = []
    for f in APS_TOP_FIELDS:
        if fields.get(f) in (None, ""):
            continue
        if f == "shotCount":
            set_int(node, f, int(float(fields[f])))
        else:
            set_float(node, f, float(fields[f]))
        wrote.append(f)
    for f in ("targetSpeed", "verAngles", "horAngles"):
        v = fields.get(f)
        if isinstance(v, (list, tuple)) and len(v) == 2 and v[0] not in (None, "") and v[1] not in (None, ""):
            set_vec2(node, f, float(v[0]), float(v[1]))
            wrote.append(f)
    mods = fields.get("modules") or {}
    for name, mf in mods.items():
        if not isinstance(mf, dict):
            continue
        m = first(node, name)
        if not isinstance(m, dict):
            continue
        for f in APS_MODULE_FIELDS:
            if mf.get(f) in (None, ""):
                continue
            if f == "shotCount":
                set_int(m, f, int(float(mf[f])))
            else:
                set_float(m, f, float(mf[f]))
            wrote.append(f"{name}/{f}")
    return wrote


# ------------------------------------------------------------------ 飞机 ECM / IRCM（gamedata/counterMeasures/*.blk）
# 实测：ECM（雷达电子干扰）与 IRCM（红外干扰机）共用同一套表达——飞机 blk 顶层
#   counterMeasures { counterMeasure { blk:t = "gamedata/counterMeasures/<kit>.blk" [dmPart][node][turretIndex] } }
# kit 文件顶层 `type` 字段区分：type:"ecm"（如 strategic_bomber_ecm，B-52/Tu-95 用）、
#   type:"ircm"（an_alq_144/circm_b_kit/l_166/tshu_1/muss_mjh/l_370 等，直升机/攻击机用）。
# 顶层 counterMeasures 是「机体内置」形式（不需要挂载点/吊舱），因此直接 deepcopy 注入即可。
# 血泪规则：注入必须 deepcopy 真实 counterMeasure 条目；只改叶子（blk 字符串）。dmPart/node/turretIndex
# 是指向 3D 骨架/伤害模型的引用，缺失时 kit 仍生效（发光/干扰逻辑在 kit 文件里），只是没有定向转塔/可破坏部件。
AIR_CM_DIR = "gamedata/counterMeasures/"


def _cm_kits_in_block(cm, source, mod=None):
    """一个 counterMeasures 块 → [{stem, blk, source, mod}]（source: base/mod）。"""
    out = []
    if not isinstance(cm, dict):
        return out
    for e in all_of(cm, "counterMeasure"):
        if not isinstance(e, dict):
            continue
        blk = (gvt(e, "blk") or "").replace("\\", "/")
        if not blk.lower().endswith(".blk"):
            continue
        stem = blk.rsplit("/", 1)[-1][:-4]
        if stem:
            out.append({"stem": stem, "blk": blk, "source": source, "mod": mod})
    return out


def air_countermeasure_info(tree):
    """飞机 blk → 装了哪些 ECM/IRCM kit。

    两种写法都扫：
      * 顶层 `counterMeasures`（固定翼写法，如 B-52/Tu-95 的 ECM）→ source="base"；
      * `modifications/*/effects/counterMeasures`（直升机写法，如 AH-64 的 heli_counterMeasures）
        → source="mod" + mod 名。
    返回 [{stem, blk, source, mod}]；同一 stem 若两处都有，保留两条（前端据此区分基础/改装件）。"""
    out = []
    seen = set()

    def add_all(items):
        for it in items:
            if it["stem"] in seen:
                continue
            seen.add(it["stem"])
            out.append(it)

    add_all(_cm_kits_in_block(first(tree, "counterMeasures"), "base"))
    mods = first(tree, "modifications")
    if isinstance(mods, dict):
        for mk in mods.keys():
            m = first(mods, mk)
            if not isinstance(m, dict):
                continue
            eff = first(m, "effects")
            cm = first(eff, "counterMeasures") if isinstance(eff, dict) else None
            add_all(_cm_kits_in_block(cm, "mod", str(mk)))
    return out


def _remove_cm_from_block(parent, cm_key, stem):
    """从某个父块下的 counterMeasures 块里删掉指定 kit；空块连壳一起删。返回删除条数。"""
    cm = first(parent, cm_key)
    if not isinstance(cm, dict):
        return 0
    cur = list(cm.get(Name.of("counterMeasure")) or [])
    keep, removed = [], 0
    for e in cur:
        blk = (gvt(e, "blk") if isinstance(e, dict) else "") or ""
        s = blk.replace("\\", "/").rsplit("/", 1)[-1][:-4] if blk.lower().endswith(".blk") else ""
        if s == stem:
            removed += 1
        else:
            keep.append(e)
    if removed:
        if keep:
            cm[Name.of("counterMeasure")] = keep
        else:
            cm.pop(Name.of("counterMeasure"), None)
            if len(cm) == 0:
                # 整块已空 → 连 counterMeasures 空壳一起删掉（删干净，别留空块）。
                parent.pop(Name.of(cm_key), None)
    return removed


def air_countermeasure_remove(tree, stem):
    """删掉指定 kit（顶层 + 全部 modifications/*/effects，按 blk 后缀精确匹配）。返回删除条数。"""
    removed = _remove_cm_from_block(tree, "counterMeasures", stem)
    mods = first(tree, "modifications")
    if isinstance(mods, dict):
        for mk in mods.keys():
            m = first(mods, mk)
            if not isinstance(m, dict):
                continue
            eff = first(m, "effects")
            if isinstance(eff, dict):
                removed += _remove_cm_from_block(eff, "counterMeasures", stem)
    return removed


# ---- kit 内部参数（ECM/IRCM 的 gamedata/counterMeasures/*.blk）
# 实测 21 份 kit 顶层字段集：
#   * ircm 平铺标量：visibilityBand3/4/6/8、deceptionBand3/4/6/8、deceptionPolarAngle、
#     frequency0..3、azimuth/elevation/azimuthSector/elevationSector、enableOnTurretEngage(Bool)。
#   * ecm（仅 strategic_bomber_ecm）：azimuth/elevation/*Sector + visibilityBands{band×12,visibility}
#     + 多个 program{ angle/distance/dopplerSpeed{noise{speed,amplitude}},
#                     distanceWidth/dopplerSpeedWidth{static{amplitude,hold,pause}} }。
#   * muss_mjh 特例：azimuth/elevation/*Sector + harmonic{frequency,amplitude}×N。
CM_IRCM_SCALAR = (
    ("visibilityBand3", "可见频段 band3（诱饵可见强度）", "", "float"),
    ("deceptionBand3", "欺骗频段 band3（诱偏强度）", "", "float"),
    ("visibilityBand4", "可见频段 band4", "", "float"),
    ("deceptionBand4", "欺骗频段 band4", "", "float"),
    ("visibilityBand6", "可见频段 band6", "", "float"),
    ("deceptionBand6", "欺骗频段 band6", "", "float"),
    ("visibilityBand8", "可见频段 band8", "", "float"),
    ("deceptionBand8", "欺骗频段 band8", "", "float"),
    ("deceptionPolarAngle", "欺骗极化角 deceptionPolarAngle", "°", "float"),
    ("frequency0", "调制频率 frequency0", "Hz", "float"),
    ("frequency1", "调制频率 frequency1", "Hz", "float"),
    ("frequency2", "调制频率 frequency2", "Hz", "float"),
    ("frequency3", "调制频率 frequency3", "Hz", "float"),
    ("azimuth", "方位角 azimuth（发射器朝向）", "°", "float"),
    ("elevation", "俯仰角 elevation", "°", "float"),
    ("azimuthSector", "方位覆盖扇区 azimuthSector", "°", "float"),
    ("elevationSector", "俯仰覆盖扇区 elevationSector", "°", "float"),
    ("enableOnTurretEngage", "交战即启用 enableOnTurretEngage", "", "bool"),
)
CM_ECM_TOP = (
    ("azimuth", "方位角 azimuth（发射器朝向）", "°", "float"),
    ("elevation", "俯仰角 elevation", "°", "float"),
    ("azimuthSector", "方位覆盖扇区 azimuthSector", "°", "float"),
    ("elevationSector", "俯仰覆盖扇区 elevationSector", "°", "float"),
)
# ECM 每个 program 子块：(子块名, 中文, 子层块名 noise/static, 叶子字段)。
CM_ECM_PROGRAMS = (
    ("angle", "角度", "noise", (("speed", "噪声速度", ""), ("amplitude", "噪声幅度", ""))),
    ("distance", "距离", "noise", (("speed", "噪声速度", ""), ("amplitude", "噪声幅度", ""))),
    ("distanceWidth", "距离宽度（拖引）", "static", (("amplitude", "幅度", ""), ("hold", "保持", "s"), ("pause", "暂停", "s"))),
    ("dopplerSpeed", "多普勒速度", "noise", (("speed", "噪声速度", ""), ("amplitude", "噪声幅度", ""))),
    ("dopplerSpeedWidth", "多普勒速度宽度", "static", (("amplitude", "幅度", ""), ("hold", "保持", "s"), ("pause", "暂停", "s"))),
)


def cm_kit_fields(tree):
    """counterMeasures kit blk → 可编辑字段列表 [{id, group, label, unit, kind, value}]。
    只列「该 kit 实际存在的叶子」；缺的字段不出现（前端据此显示「该 kit 无此参数」）。"""
    ty = (gvt(tree, "type") or "").lower()
    out = []

    def emit(fid, group, label, unit, kind, val):
        out.append({"id": fid, "group": group, "label": label, "unit": unit,
                    "kind": kind, "value": num_plain(val)})

    if ty == "ecm":
        for k, lab, unit, kind in CM_ECM_TOP:
            if Name.of(k) in tree:
                emit(k, "顶层", lab, unit, kind, gv(tree, k))
        vb = first(tree, "visibilityBands")
        if isinstance(vb, dict) and Name.of("visibility") in vb:
            emit("visibility", "顶层", "可见距离 visibility（最远探测/告警距离）", "m", "float", gv(vb, "visibility"))
        for i, pr in enumerate(all_of(tree, "program")):
            if not isinstance(pr, dict):
                continue
            grp = f"干扰程序 {i + 1}"
            for sub, subcn, child, fields in CM_ECM_PROGRAMS:
                snode = first(pr, sub)
                cnode = first(snode, child) if isinstance(snode, dict) else None
                if not isinstance(cnode, dict):
                    continue
                for fk, flab, funit in fields:
                    if Name.of(fk) in cnode:
                        emit(f"program{i}.{sub}.{fk}", grp, f"{subcn}·{flab} {fk}", funit, "float", gv(cnode, fk))
    else:
        for k, lab, unit, kind in CM_IRCM_SCALAR:
            if Name.of(k) in tree:
                emit(k, "顶层", lab, unit, kind, gv(tree, k))
        for i, h in enumerate(all_of(tree, "harmonic")):
            if not isinstance(h, dict):
                continue
            for fk, flab, funit in (("frequency", "频率", "Hz"), ("amplitude", "幅度", "")):
                if Name.of(fk) in h:
                    emit(f"harmonic{i}.{fk}", f"谐波 {i + 1}", f"{flab} {fk}", funit, "float", gv(h, fk))
    return out


def _cm_leaf_of(tree, fid):
    """field id → (节点, 键, 是否布尔)。解析 program{i}.{sub}.{fk} / harmonic{i}.{fk} /
    visibility / 顶层标量。找不到返回 (None, None, False)。"""
    m = re.match(r"^(program|harmonic)(\d+)\.(.+)$", str(fid))
    if m:
        blkname, idx, rest = m.group(1), int(m.group(2)), m.group(3)
        nodes = all_of(tree, blkname)
        if idx >= len(nodes) or not isinstance(nodes[idx], dict):
            return None, None, False
        if blkname == "program":
            sub, fk = rest.split(".", 1)
            child = "static" if sub in ("distanceWidth", "dopplerSpeedWidth") else "noise"
            cnode = first(first(nodes[idx], sub), child)
            return (cnode, fk, False) if isinstance(cnode, dict) else (None, None, False)
        return nodes[idx], rest, False
    if fid == "visibility":
        vb = first(tree, "visibilityBands")
        return (vb, "visibility", False) if isinstance(vb, dict) else (None, None, False)
    if Name.of(fid) not in tree:
        return None, None, False
    return tree, fid, (fid == "enableOnTurretEngage")


def set_cm_kit_fields(tree, fields):
    """按 {field_id: value} 写回 kit 叶子（只改叶子，不整段覆盖）。返回写的 id 列表。"""
    wrote = []
    for fid, val in (fields or {}).items():
        if val in (None, ""):
            continue
        node, key, is_bool = _cm_leaf_of(tree, fid)
        if node is None or not isinstance(node, dict):
            raise KeyError(f"该 kit 没有字段 {fid}")
        if is_bool:
            set_bool(node, key, bool(val))
        else:
            set_float(node, key, float(val))
        wrote.append(fid)
    return wrote


# ------------------------------------------------------------------ lang
LANG_MODS = "lang/units_modifications.csv"
LANG_FILES = (LANG_WEAPONRY, LANG_MODS)


def lang_rows(pkg, rel):
    raw = pkg.member_bytes(rel)
    text = raw.decode("utf-8-sig", "replace")
    return text.splitlines(), raw.startswith(b"\xef\xbb\xbf")


def lang_csv_rows(pkg):
    return lang_rows(pkg, LANG_WEAPONRY)


def lang_find(rows, key):
    for i, ln in enumerate(rows):
        if ln.startswith(f'"{key}"'):
            return i
    return -1


def lang_clone_row(rows, src_key, new_key, english=None, chinese=None):
    """复制一条真实存在的语言条目，只改第一列（ID）与译文。

    新增键必须复制真实行——空行/裸行会被 CSV 解析器吃掉。
    """
    i = lang_find(rows, src_key)
    if i < 0:
        for i2, ln in enumerate(rows):
            if ln.startswith(f'"{src_key.split("/")[-1]}"'):
                i = i2
                break
    if i < 0:
        raise KeyError(f"lang 里找不到可复制的条目：{src_key}")
    parts = rows[i].split(";")
    parts[0] = f'"{new_key}"'
    if english and len(parts) > 1:
        parts[1] = '"%s"' % english.replace('"', "'")
    if chinese and len(parts) > 10:
        parts[10] = '"%s"' % chinese.replace('"', "'")
    return ";".join(parts)


# 语言键的三种真实形态（顺序就是查找优先级）：
#   modification/<id>   ← char/modifications 里的改装件/弹链名（lang/units_modifications.csv）
#   weapons/<id>        ← 炮本身的名字（lang/units_weaponry.csv）
#   <id>                ← 弹种名，如 35mm_pmd062（lang/units_weaponry.csv）
LANG_PATTERNS = ((LANG_MODS, "modification/{id}"),
                 (LANG_WEAPONRY, "weapons/{id}"),
                 (LANG_WEAPONRY, "{id}"))


def lang_add_key(pkg, src_id, new_id, label_cn=None, short_cn=None, prefer=None):
    """给新弹种/新弹链补 lang 键：**复制一条真实条目**再改 ID 与中文译文。

    prefer: "modification/" | "weaponry" | None —— 优先用哪一种键形态。
    返回 {file, keys, template, fallback, missed}
    """
    order = list(LANG_PATTERNS)
    if prefer == "modification/":
        order = [p for p in order if p[1].startswith("modification")] + \
                [p for p in order if not p[1].startswith("modification")]
    elif prefer == "weaponry":
        order = [p for p in order if p[0] == LANG_WEAPONRY] + \
                [p for p in order if p[0] != LANG_WEAPONRY]

    found = None
    for rel, pat in order:
        rows, _bom = lang_rows(pkg, rel)
        key = pat.format(id=src_id)
        if lang_find(rows, key) >= 0 or lang_find(rows, key + "/short") >= 0:
            found = (rel, key)
            break

    fallback = False
    if not found:
        # 找不到同名条目：借一条同类真实条目当模板（只借列结构，不改它的内容）
        rel = LANG_MODS if (prefer == "modification/" or prefer is None) else LANG_WEAPONRY
        rows, _bom = lang_rows(pkg, rel)
        prefix = "modification/" if rel == LANG_MODS else "weapons/"
        want_bare = (rel == LANG_WEAPONRY and prefer == "weaponry")
        best = None
        for ln in rows[:3000]:
            key = ln.split(";")[0].strip('"')
            low = key.lower()
            if not key or "/short" in low or "/desc" in low or "header" in low:
                continue
            if len(ln.split(";")) < 20:
                continue
            if want_bare:
                if "/" in key:
                    continue
            elif not key.startswith(prefix):
                continue
            if best is None or len(key) < len(best[1]):
                best = (ln, key)
        if best:
            found = (rel, best[1])
            fallback = True
        if not found:
            raise KeyError("lang 里连一条可复制的模板条目都没找到")

    rel, template_key = found
    rows, bom = lang_rows(pkg, rel)
    prefix = template_key.rsplit("/", 1)[0] + "/" if "/" in template_key else ""
    full_key = prefix + new_id
    if fallback and prefix == "weapons/" and rel == LANG_WEAPONRY:
        full_key = new_id                     # 弹种名是裸键
    short_key = full_key + "/short"
    label = label_cn or new_id
    short = short_cn or label
    keys = []
    if lang_find(rows, full_key) >= 0:
        pass
    else:
        rows.append(lang_clone_row(rows, template_key, full_key, label, label))
        keys.append(full_key)
    if lang_find(rows, short_key) < 0:
        src_short = template_key + "/short"
        rows.append(lang_clone_row(rows, src_short, short_key, short, short)
                    if lang_find(rows, src_short) >= 0
                    else lang_clone_row(rows, template_key, short_key, short, short))
        keys.append(short_key)
    text = "\r\n".join(rows) + "\r\n"
    data = (b"\xef\xbb\xbf" if bom else b"") + text.encode("utf-8")
    pkg.put(rel, data)
    return {"file": rel, "keys": keys, "template": template_key, "fallback": fallback,
            "missed": [] if not fallback else [src_id]}


def lang_add_rows(pkg, pairs):
    """（保留）批量追加：pairs = [(src_key, new_key, english, chinese)] → units_weaponry。"""
    rows, bom = lang_csv_rows(pkg)
    added, missed = [], []
    for src, new, en, cn in pairs:
        try:
            rows.append(lang_clone_row(rows, src, new, en, cn))
            added.append(new)
        except KeyError:
            missed.append(src)
    text = "\r\n".join(rows) + "\r\n"
    data = (b"\xef\xbb\xbf" if bom else b"") + text.encode("utf-8")
    return {"added": added, "missed": missed, "rows": len(rows), "data": data}


def lang_write(pkg, data):
    """把新的 csv 文本登记为该容器的待写成员（装机时才落盘）。"""
    pkg.put(LANG_WEAPONRY, bytes(data))


class LangText(str):
    """（保留）把 lang 的 CSV 文本当成一个成员塞进 Package.edited。"""
    pass


# ------------------------------------------------------------------ 备份 / 回滚
BACKUP_KEEP = 8             # 保留最近 N 份装机备份（P1-3）
BACKUP_MAX_MB = 800         # 备份目录总量上限（MB），超了从最旧的删


# fix341（5.3）：备份增强 —— pinned / changes.json / 恢复安全备份单独保留 / 严格恢复 / 安装历史
BACKUP_RESTORE_KEEP = 3      # work/_before-restore-*（回滚前的安全备份）单独只保留最近 N 份
BACKUP_CHANGES_SCHEMA = "wtmodtool-backup-changes-v1"
BACKUP_DF_PIN = ".pinned"
INSTALL_HISTORY_FILE = WT_HOME / "data" / "install-history.json"
INSTALL_HISTORY_KEEP = 20


def backup_dir_ok(p):
    """只允许 <GAME>/work/_before-* 目录（防任意路径操作/读取）。"""
    try:
        d = Path(p).resolve()
        root = (GAME / "work").resolve()
        return d.is_dir() and root in d.parents and d.name.startswith("_before-")
    except Exception:
        return False


def backup_is_pinned(d):
    """pinned：`.pinned` 标记文件 或 backup.json 里 pinned=true（任一）。"""
    d = Path(d)
    try:
        if (d / BACKUP_DF_PIN).is_file():
            return True
        bj = d / "backup.json"
        if bj.is_file():
            return bool(json.loads(bj.read_text(encoding="utf-8-sig")).get("pinned"))
    except Exception:
        pass
    return False


def set_backup_pinned(backup_dir, pinned=True):
    """设置/取消备份 pinned（写 .pinned 并尽力同步 backup.json）。返回 {ok,dir,pinned}。"""
    d = Path(backup_dir)
    if not backup_dir_ok(d):
        raise ValueError("不是合法的备份目录（仅允许 work/_before-*）")
    pf = d / BACKUP_DF_PIN
    if pinned:
        pf.write_text(time.strftime("%Y-%m-%d %H:%M:%S") + "\n", encoding="utf-8")
    else:
        try:
            if pf.is_file():
                pf.unlink()
        except OSError:
            pass
    bj = d / "backup.json"
    if bj.is_file():
        try:
            m = json.loads(bj.read_text(encoding="utf-8-sig"))
            if isinstance(m, dict) and ("pinned" in m or pinned):
                if pinned:
                    m["pinned"] = True
                else:
                    m.pop("pinned", None)
                bj.write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass
    return {"ok": True, "dir": str(d), "pinned": backup_is_pinned(d)}


def set_backup_note(backup_dir, note=""):
    """给 backup.json 写一句备注（如回滚前安全备份/来源）。尽力而为。"""
    bj = Path(backup_dir) / "backup.json"
    try:
        m = json.loads(bj.read_text(encoding="utf-8-sig")) if bj.is_file() else {}
        if not isinstance(m, dict):
            m = {}
        m["note"] = str(note or "")
        bj.write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")
        return True
    except Exception:
        return False


def _short_json(v, depth=0):
    """changes 摘要用：截断长字符串/长数组，保证 changes.json 小而可读、可 JSON 序列化。"""
    try:
        if v is None or isinstance(v, (bool, int, float)):
            return v
        if isinstance(v, str):
            return v if len(v) <= 160 else v[:157] + "…"
        if isinstance(v, (list, tuple)):
            arr = [_short_json(x, depth + 1) for x in list(v)[:10]]
            if len(v) > 10:
                arr.append("…(+%d)" % (len(v) - 10))
            return arr
        if isinstance(v, dict):
            out = {}
            for k, x in list(v.items())[:16]:
                out[str(k)] = _short_json(x, depth + 1)
            if len(v) > 16:
                out["…"] = "+%d keys" % (len(v) - 16)
            return out
        return str(v)[:160]
    except Exception:
        return "?"


_TGT_KEYS = ("unit", "blk", "blkA", "blkB", "slotIndex", "slot", "preset", "belt", "group",
             "name", "path", "mod", "material", "container", "id", "index")


def summarize_changes(changes):
    """把本次安装的 changes 压成 [{kind,target:{unit/blk/preset/...},params:{关键参数}}] 摘要。"""
    out = []
    for ch in (changes or []):
        if not isinstance(ch, dict):
            continue
        kind = str(ch.get("kind") or "")
        target = {}
        for k in _TGT_KEYS:
            v = ch.get(k)
            if v is None or v == "" or isinstance(v, (dict, list)):
                continue
            target[k] = _short_json(v)
        params = {}
        for k, v in ch.items():
            if k == "kind" or k in target:
                continue
            params[str(k)] = _short_json(v)
        out.append({"kind": kind, "target": target, "params": params})
    return out


def write_backup_changes(backup_dir, changes, tag="webtool", extra=None):
    """把 changes 摘要写进备份目录 changes.json（schema wtmodtool-backup-changes-v1）。"""
    d = Path(backup_dir)
    if not d.is_dir():
        return None
    summ = summarize_changes(changes)
    doc = {"schema": BACKUP_CHANGES_SCHEMA, "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
           "tag": str(tag or "webtool"), "toolVersion": str(TOOL_VERSION),
           "count": len(summ), "changes": summ}
    if isinstance(extra, dict):
        for k, v in extra.items():
            if k not in doc:
                doc[k] = v
    try:
        (d / "changes.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception:
        return None
    return doc


def load_install_history():
    try:
        d = json.loads(INSTALL_HISTORY_FILE.read_text(encoding="utf-8-sig"))
        return d if isinstance(d, list) else []
    except Exception:
        return []


def record_install_history(entry, keep=INSTALL_HISTORY_KEEP):
    """data/install-history.json 环形（最近 N 次）—— 每次安装尝试一条。"""
    try:
        arr = load_install_history()
        arr.insert(0, entry)
        arr = arr[:max(1, int(keep or INSTALL_HISTORY_KEEP))]
        INSTALL_HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = INSTALL_HISTORY_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(arr, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, INSTALL_HISTORY_FILE)
        return True
    except Exception:
        return False


def _dir_bytes(p):
    """目录总字节数（读不到的跳过）。"""
    total = 0
    try:
        for f in Path(p).rglob("*"):
            if f.is_file():
                try:
                    total += f.stat().st_size
                except OSError:
                    pass
    except Exception:
        pass
    return total


def prune_backups(keep=None, max_mb=None, restore_keep=None):
    """清理 <游戏>/work/_before-* 旧备份。

    fix341（5.3）：
    * pinned 备份（.pinned）永不自动删；
    * `_before-restore-*`（回滚前安全备份）不参与普通计数/总量：单独只保留最近 BACKUP_RESTORE_KEEP(3) 份；
    * 其余安装备份保留最近 keep 份（不含 pinned），总量上限只从「非 pinned 的旧安装备份」里删。
    返回 {"removed":[...],"removedRestore":[...],"freedBytes":n,"kept":n,"keptPinned":n,
          "keptRestore":n,"totalBytes":n}。
    """
    try:
        keep = BACKUP_KEEP if keep is None else max(1, int(keep))
        max_mb = BACKUP_MAX_MB if max_mb is None else max(1.0, float(max_mb))
        rkeep = BACKUP_RESTORE_KEEP if restore_keep is None else max(0, int(restore_keep))
    except Exception:
        keep, max_mb, rkeep = 8, 800.0, BACKUP_RESTORE_KEEP
    all_dirs = [d for d in GAME.glob("work/_before-*") if d.is_dir()]
    if not all_dirs:
        return {"removed": [], "removedRestore": [], "freedBytes": 0, "kept": 0,
                "keptPinned": 0, "keptRestore": 0, "totalBytes": 0}
    restore_dirs = sorted([d for d in all_dirs if d.name.startswith("_before-restore-")],
                          key=lambda d: d.stat().st_mtime, reverse=True)
    inst_dirs = [d for d in all_dirs if not d.name.startswith("_before-restore-")]
    inst_dirs.sort(key=lambda d: d.stat().st_mtime, reverse=True)
    pinned = [d for d in inst_dirs if backup_is_pinned(d)]
    normal = [d for d in inst_dirs if not backup_is_pinned(d)]
    removed, removed_restore, freed = [], [], 0

    # 1) 回滚前安全备份：单独只留最近 rkeep 份（pinned 的保留）；从最旧的删
    for d in reversed(restore_dirs):
        if len([x for x in restore_dirs if x.exists()]) <= rkeep:
            break
        if backup_is_pinned(d):
            continue
        try:
            sz = _dir_bytes(d)
            shutil.rmtree(d)
            removed_restore.append(d.name)
            freed += sz
        except Exception:
            pass
    # 2) 普通安装备份：份数上限（pinned 不占名额、不删）
    for d in normal[keep:]:
        try:
            sz = _dir_bytes(d)
            shutil.rmtree(d)
            removed.append(d.name)
            freed += sz
        except Exception:
            pass
    # 3) 总量上限：只从最旧的非 pinned 安装备份删（至少留最新 1 份普通备份；pinned 永不动）
    alive_normal = [d for d in normal if d.exists()]
    alive_pinned = [d for d in pinned if d.exists()]
    total = sum(_dir_bytes(d) for d in alive_normal) + sum(_dir_bytes(d) for d in alive_pinned)
    cap = max_mb * 1024 * 1024
    if total > cap and alive_normal:
        for d in sorted(alive_normal[1:], key=lambda x: x.stat().st_mtime):
            if total <= cap:
                break
            try:
                sz = _dir_bytes(d)
                shutil.rmtree(d)
                removed.append(d.name)
                freed += sz
                total -= sz
            except Exception:
                pass
    kept_dirs = [d for d in all_dirs if d.exists()]
    return {"removed": removed, "removedRestore": removed_restore, "freedBytes": freed,
            "kept": len(kept_dirs),
            "keptPinned": len([d for d in kept_dirs if backup_is_pinned(d)]),
            "keptRestore": len([d for d in kept_dirs if d.name.startswith("_before-restore-")]),
            "totalBytes": total}


def stage_replace(target, src):
    """同目录临时文件 + os.replace：原子替换，不会留下「写了一半」的文件。

    装机（Installer._stage_replace）和回滚（restore）都必须走这条，
    否则中途被杀会留下半截容器（P0-5）。
    """
    target = Path(target)
    incoming = target.with_name(target.name + ".incoming")
    try:
        shutil.copy2(src, incoming)
        os.replace(incoming, target)
    finally:
        try:
            if incoming.is_file():
                incoming.unlink()
        except OSError:
            pass


def _backup_expected(backup_dir):
    """读备份的校验信息：优先 backup.json，其次备份里的 client-build.json。

    返回 {"clientVersion": str, "files": {name: sha256}, "source": "backup.json"/"manifest"}；
    两者都没有 → None（无法校验）。
    """
    bak = Path(backup_dir)
    bj = bak / "backup.json"
    if bj.is_file():
        try:
            d = json.loads(bj.read_text(encoding="utf-8-sig"))
            return {"clientVersion": str(d.get("clientVersion") or ""),
                    "files": {str(k): str(v) for k, v in (d.get("files") or {}).items()},
                    "source": "backup.json"}
        except Exception:
            pass
    man = bak / "client-build.json"
    if man.is_file():
        try:
            m = json.loads(man.read_text(encoding="utf-8-sig"))
            files = {}
            for k, v in (m.get("files") or {}).items():
                name = str(k).replace("\\", "/").rsplit("/", 1)[-1]
                if not name.endswith(".vromfs.bin"):
                    name = name + ".vromfs.bin"
                files[name] = str(v)
            if not files:
                # 真实 client-build.json 的写法是平铺的 acesSHA256 / charSHA256 / langSHA256
                for k in ("aces", "char", "lang"):
                    sha = m.get(k + "SHA256") or m.get(k + "sha256")
                    if sha:
                        files[k + ".vromfs.bin"] = str(sha)
            return {"clientVersion": str(m.get("clientVersion") or ""),
                    "files": files, "source": "manifest"}
        except Exception:
            pass
    return None


# ================================================================== fix344（5.3.3）：备份导出 / 导入 zip
BACKUP_ZIP_MAX = 512 * 1024 * 1024
BACKUP_ZIP_MAX_UNCOMPRESSED = 1024 * 1024 * 1024


def _backup_zip_member_ok(name):
    """zip 成员名安全：拒绝绝对路径 / 盘符 / .. / NUL。"""
    s = str(name or "")
    if not s or "\x00" in s:
        return False
    s2 = s.replace("\\", "/")
    if s2.startswith("/") or ":" in s2:
        return False
    for part in s2.split("/"):
        if part == "..":
            return False
    return True


def export_backup_zip(backup_dir):
    """fix344（5.3.3）：把一份备份目录压成 zip 字节。返回 (bytes, filename)。"""
    d = Path(backup_dir)
    if not backup_dir_ok(d):
        raise ValueError("不是合法的备份目录（仅允许 work/_before-*）")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as z:
        for p in sorted(d.rglob("*")):
            if not p.is_file():
                continue
            rel = p.relative_to(d).as_posix()
            if not _backup_zip_member_ok(rel):
                raise ValueError("备份里有非法文件名：%s" % rel)
            z.write(p, rel)
            if buf.tell() > BACKUP_ZIP_MAX:
                raise ValueError("备份过大（> %d MB），无法导出" % (BACKUP_ZIP_MAX // 1048576))
    return buf.getvalue(), d.name + ".zip"


def import_backup_zip(data, filename=""):
    """fix344（5.3.3）：把上传的备份 zip 解到 work/_before-import-<ts>/，校验后返回 {ok, dir, verify}。

    - 只接受合法 zip；成员名必须安全（无 ..、绝对路径、盘符、NUL）；
    - 解压上限（成员数 / 解压后总字节数）；
    - 必须有 backup.json 或 client-build.json，且 verify_backup 通过；失败删临时目录。
    """
    if not isinstance(data, (bytes, bytearray)) or not data:
        raise ValueError("缺少 zip 数据")
    if len(data) > BACKUP_ZIP_MAX:
        raise ValueError("zip 过大（> %d MB）" % (BACKUP_ZIP_MAX // 1048576))
    try:
        zf = zipfile.ZipFile(io.BytesIO(bytes(data)))
    except Exception as e:
        raise ValueError("不是有效的 zip：%s" % e)
    try:
        infos = zf.infolist()
        if len(infos) > 20000:
            raise ValueError("zip 成员过多（%d）" % len(infos))
        total = 0
        for zi in infos:
            if not _backup_zip_member_ok(zi.filename):
                raise ValueError("zip 含非法路径：%r" % zi.filename)
            total += int(zi.file_size or 0)
            if total > BACKUP_ZIP_MAX_UNCOMPRESSED:
                raise ValueError("zip 解压后过大（> %d MB）" % (BACKUP_ZIP_MAX_UNCOMPRESSED // 1048576))
        names = [zi.filename.replace("\\", "/") for zi in infos if not zi.is_dir()]
        low = [n.rsplit("/", 1)[-1].lower() for n in names]
        if "backup.json" not in low and "client-build.json" not in low:
            raise ValueError("不是备份包（缺 backup.json / client-build.json）")
        work = GAME / "work"
        work.mkdir(parents=True, exist_ok=True)
        base = "_before-import-" + time.strftime("%Y%m%d-%H%M%S")
        dest = work / base
        i = 1
        while dest.exists():
            i += 1
            dest = work / (base + "-%d" % i)
        dest.mkdir(parents=True)
        try:
            for zi in infos:
                rel = zi.filename.replace("\\", "/")
                if zi.is_dir():
                    (dest / rel).mkdir(parents=True, exist_ok=True)
                    continue
                tgt = dest / rel
                tgt.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(zi, "r") as src, open(tgt, "wb") as out:
                    shutil.copyfileobj(src, out, 1024 * 1024)
            if filename:
                try:
                    (dest / "imported.json").write_text(
                        json.dumps({"filename": str(filename), "ts": time.strftime("%Y-%m-%d %H:%M:%S")}, ensure_ascii=False),
                        encoding="utf-8")
                except Exception:
                    pass
            chk = verify_backup(dest)
            if not chk.get("ok"):
                raise ValueError("导入的备份校验失败：" + "；".join(chk.get("errors") or ["未知"]))
            return {"ok": True, "dir": str(dest), "verify": chk, "name": dest.name,
                    "importedFrom": str(filename or "")}
        except Exception:
            shutil.rmtree(dest, ignore_errors=True)
            raise
    finally:
        try:
            zf.close()
        except Exception:
            pass


def verify_backup(backup_dir):
    """校验备份能不能安全回滚：版本对得上 + 每个容器 sha256 与记录一致。

    返回 {"ok": bool, "errors": [str], "checked": [名], "present": [名],
          "missing": [名], "source": str}。
    任何不符都拒绝回滚（以前是拷完才报完整性异常，客户端已经坏了）。
    missing = 备份里没有的容器（gui/game 本来就不在备份里；aces/char/lang 可能缺）。
    """
    bak = Path(backup_dir)
    if not bak.is_dir():
        return {"ok": False, "errors": ["备份目录不存在：%s" % bak], "checked": [],
                "present": [], "missing": [], "source": "-"}
    exp = _backup_expected(bak)
    errs, checked = [], []
    names = ("aces.vromfs.bin", "char.vromfs.bin", "lang.vromfs.bin",
             "client-build.json", "unit-catalog.json")
    present = [n for n in names if (bak / n).is_file()]
    missing = [n for n in ("aces.vromfs.bin", "char.vromfs.bin", "lang.vromfs.bin")
               if not (bak / n).is_file()]
    common = {"present": present, "missing": missing}
    cur_ver = str(_manifest().get("clientVersion") or "")
    if exp is None:
        return {"ok": False, "source": "-", **common,
                "errors": ["备份里没有 backup.json / client-build.json，无法校验（为了不写坏客户端，拒绝回滚）"],
                "checked": []}
    if exp.get("clientVersion") and cur_ver and exp["clientVersion"] != cur_ver:
        errs.append("备份版本 %s 与当前客户端 %s 不一致（旧版本备份不能直接回滚）"
                    % (exp["clientVersion"], cur_ver))
    for name in ("aces.vromfs.bin", "char.vromfs.bin", "lang.vromfs.bin"):
        src = bak / name
        if not src.is_file():
            continue
        want = exp["files"].get(name)
        if not want:
            continue
        try:
            got = _sha256_file(src)
        except Exception as e:
            errs.append("%s 读不出来：%s" % (name, e))
            continue
        if got != want:
            errs.append("%s 摘要不符（备份里 %s…，记录 %s…）" % (name, got[:12], want[:12]))
        else:
            checked.append(name)
    return {"ok": not errs, "errors": errs, "checked": checked,
            "source": exp.get("source", "-"), **common}


# 回滚时清单里"必须按实际文件重算"的键（备份里没有 gui/game/可执行文件，
# 整份回滚清单会让它们退回到备份时刻的旧哈希 → 启动器拒绝启动）
_RESTORE_CONTAINER_KEYS = {"aces.vromfs.bin": "acesSHA256",
                          "char.vromfs.bin": "charSHA256",
                          "lang.vromfs.bin": "langSHA256"}


def _manifest_after_restore(bak_manifest, restored_containers):
    """按"备份清单为底 + 磁盘实际文件重算哈希"生成回滚后的 client-build.json。

    为什么不能整份写回备份的 client-build.json（玩家报告 2026-12-06 第三节）：
    备份只含被改过的容器（aces/char/lang），gui / game / aces.exe / cefprocess
    从来不在备份里。原样写回旧清单，这几个键就成了备份时刻的旧哈希，与实际文件不符，
    启动器 `tools\\Start-IsolatedProbe.ps1` 会直接拒绝启动
    （`Unexpected independent resource archive: gui`，游戏打不开）。

    返回 (新清单 dict, 重算明细 {键: 哈希})。
    """
    cur = _manifest()
    src = bak_manifest if isinstance(bak_manifest, dict) and bak_manifest else cur
    m = copy.deepcopy(src) if isinstance(src, dict) else {}
    if not isinstance(m, dict):
        m = {}
    # 老备份可能没有 resourceBuild：沿用当前清单的（启动器 archive_config 要求这两个键）
    if not isinstance(m.get("resourceBuild"), dict) and isinstance(cur.get("resourceBuild"), dict):
        m["resourceBuild"] = copy.deepcopy(cur["resourceBuild"])
    keep = {_RESTORE_CONTAINER_KEYS[n] for n in restored_containers
            if n in _RESTORE_CONTAINER_KEYS}
    recalc = {}
    for key, label in INTEGRITY_ITEMS + NATIVE_EXTRA_ITEMS:
        if not m.get(key) and key not in keep:
            continue
        p = GAME / label.replace("\\", "/")
        if not p.is_file():
            continue
        try:
            m[key] = _sha256_file(p)
            recalc[key] = m[key]
        except Exception:
            continue
    rb = m.get("resourceBuild")
    if isinstance(rb, dict):
        rel = str(rb.get("baseAcesArchive") or "").strip()
        if not rel:
            rel = "data/client-base/%s/aces.vromfs.bin" % (
                str(m.get("clientVersion") or "").strip() or "2.61.0.11")
            rb["baseAcesArchive"] = rel
        bp = GAME / rel
        if bp.is_file():
            try:
                rb["baseAcesSHA256"] = _sha256_file(bp)
                recalc["resourceBuild.baseAcesSHA256"] = rb["baseAcesSHA256"]
            except Exception:
                pass
    return m, recalc


def _restore_rollback(safety, catalog, had_catalog):
    """把 restore 中途失败的状态整单还原（用 safety 备份）。返回还原成功的文件名。"""
    done = []
    pairs = [("aces.vromfs.bin", ACES), ("char.vromfs.bin", CHAR),
             ("lang.vromfs.bin", LANG), ("aces.base.vromfs.bin", BASE_ACES),
             ("client-build.json", MANIFEST)]
    for name, target in pairs:
        src = Path(safety) / name
        if not src.is_file():
            continue
        try:
            stage_replace(target, src)
            done.append(name)
        except Exception:
            pass
    if had_catalog:
        src = Path(safety) / "unit-catalog.json"
        if src.is_file():
            try:
                stage_replace(catalog, src)
                done.append("unit-catalog.json")
            except Exception:
                pass
    return done


class RestoreAdoptRequired(Exception):
    """fix341：恢复时发现「备份未包含的校验文件」与备份清单不一致 → 默认拒绝，需显式 allow_adopt。"""
    def __init__(self, message, diffs=None):
        super().__init__(message)
        self.diffs = list(diffs or [])


def _restore_adopt_diffs(bak_manifest, restored_containers):
    """备份清单里未随备份恢复的校验文件：备份期望哈希 vs 当前磁盘实际哈希。返回差异清单。"""
    diffs = []
    if not isinstance(bak_manifest, dict) or not bak_manifest:
        return diffs
    restored_keys = {_RESTORE_CONTAINER_KEYS[n] for n in (restored_containers or [])
                     if n in _RESTORE_CONTAINER_KEYS}
    for key, label in INTEGRITY_ITEMS + NATIVE_EXTRA_ITEMS:
        if key in restored_keys:
            continue
        rel = str(label).replace("\\", "/")
        p = GAME / rel
        if not p.is_file():
            continue
        want = str(bak_manifest.get(key) or "").strip()
        if not want:
            continue
        try:
            got = _sha256_file(p)
        except Exception:
            continue
        if got.lower() != want.lower():
            diffs.append({"key": key, "file": rel, "expected": want, "actual": got})
    rb = bak_manifest.get("resourceBuild")
    if isinstance(rb, dict):
        want = str(rb.get("baseAcesSHA256") or "").strip()
        rel = str(rb.get("baseAcesArchive") or "").strip() or (
            "data/client-base/%s/aces.vromfs.bin" % (str(bak_manifest.get("clientVersion") or "").strip() or "2.61.0.11"))
        bp = GAME / rel
        if want and bp.is_file():
            try:
                got = _sha256_file(bp)
            except Exception:
                got = ""
            if got and got.lower() != want.lower():
                diffs.append({"key": "resourceBuild.baseAcesSHA256", "file": rel,
                              "expected": want, "actual": got})
    return diffs


def restore_adopt_check(backup_dir):
    """fix348：只读预览恢复时的 adopt 差异（与 restore() 相同判定），供异步 handler 先判 409。"""
    bak = Path(backup_dir)
    man_src = bak / "client-build.json"
    if not bak.is_dir() or not man_src.is_file():
        return []
    containers = [name for name in ("aces.vromfs.bin", "char.vromfs.bin", "lang.vromfs.bin") if (bak / name).is_file()]
    try:
        m = json.loads(man_src.read_text(encoding="utf-8-sig"))
    except Exception:
        return []
    try:
        return _restore_adopt_diffs(m, containers)
    except Exception:
        return []


def restore(backup_dir, allow_adopt=False, on_progress=None, cancel_event=None):
    """把备份目录里的容器拷回客户端 + 恢复清单（回滚）。

    顺序：校验备份（版本 + sha256）→ 扫描备份完整性（缺文件要明说）→ 备份"当前"状态
    → 原子替换容器 → **清单按实际文件重算后再写**（不再整份写回旧清单）
    → 内置 SHA-256 整单校验；不通过就**自动回滚整单**，绝不把客户端留在启动不了的状态。

    返回 {"ok", "restored", "safety_backup", "verify", "integrity", "note",
          "rolledBack", "error", "manifestRecalc"}。
    """
    if cancel_event is not None and cancel_event.is_set():
        raise InstallCancelled("用户取消回滚（未改动任何文件）")
    def _rp(msg):
        try:
            if on_progress:
                on_progress(msg)
        except Exception:
            pass

    bak = Path(backup_dir)
    if not bak.is_dir():
        raise FileNotFoundError(bak)
    # fix336（3.7）：入口先查游戏/启动器是否在跑（与装机预检共用同一份进程名单）；
    # 在跑直接拒绝，绝不写到一半再回滚。也不碰任何文件。
    running = _running_game_images()
    if running:
        raise RuntimeError("游戏/启动器还在运行：%s —— 完全退出后再回滚（未改动任何文件）"
                           % "、".join(running))
    ensure_tool_lock("restore")   # fix343：跨工具 lock
    chk = verify_backup(bak)
    if not chk["ok"]:
        raise ValueError("备份校验不通过，拒绝回滚：" + "；".join(chk["errors"]))
    _rp("校验备份通过：%s" % bak.name)
    locked = [p.name for p in (ACES, CHAR, LANG)
              if p.exists() and _exclusive_open_probe(p) is True]
    if locked:
        raise RuntimeError("目标容器被其他程序占用（独占打开失败）：%s —— 关闭占用程序后再回滚（未改动任何文件）"
                           % "、".join(locked))
    _rp("预检通过")
    containers = [(name, target) for name, target in
                  (("aces.vromfs.bin", ACES), ("char.vromfs.bin", CHAR),
                   ("lang.vromfs.bin", LANG)) if (bak / name).is_file()]
    man_src = bak / "client-build.json"
    cat_src = bak / "unit-catalog.json"
    has_man, has_cat = man_src.is_file(), cat_src.is_file()
    if not containers and not has_cat:
        # 只有清单的备份：只回滚清单而不回滚任何文件 = 必坏
        raise ValueError("备份里没有任何可恢复的文件（缺 aces/char/lang 与 unit-catalog.json），"
                         "只回滚 client-build.json 会把客户端留在不可启动状态，已拒绝")
    # fix343（5.3.5）：磁盘空间预检（备份容器 + 当前容器备份副本 + 余量），不足在写任何文件前拒绝
    try:
        _need_r = sum((bak / n).stat().st_size for n in ("aces.vromfs.bin", "char.vromfs.bin", "lang.vromfs.bin", "unit-catalog.json") if (bak / n).is_file())
        _need_r += sum(p.stat().st_size for p in (ACES, CHAR, LANG) if p.exists()) + 64 * 1024 * 1024
        ensure_disk_space(_need_r, "回滚")
    except RuntimeError:
        raise
    except Exception:
        pass
    # fix341（5.3）：严格恢复语义 —— 备份未包含的校验文件（gui/game/exe/base aces 等）若与
    # 备份清单记录的哈希不一致，默认不静默 adopt：抛 RestoreAdoptRequired 由前端列差异确认；
    # 显式 allow_adopt=True 才「保持现状并重算清单」。
    _pre_manifest = None
    if has_man:
        try:
            _pre_manifest = json.loads(man_src.read_text(encoding="utf-8-sig"))
        except Exception:
            _pre_manifest = None
    _adopt_diffs = _restore_adopt_diffs(_pre_manifest, [n for n, _ in containers])
    if _adopt_diffs and not allow_adopt:
        raise RestoreAdoptRequired(
            "恢复前发现 %d 个『备份未包含的校验文件』与备份清单不一致（当前磁盘 ≠ 备份时刻）；"
            "默认不静默采纳。请确认：保持现状并按实际文件重算清单（allowAdopt=true），或中止。" % len(_adopt_diffs),
            _adopt_diffs)
    if cancel_event is not None and cancel_event.is_set():
        raise InstallCancelled("用户取消回滚（尚未写文件）")
    _rp("备份当前状态…")
    catalog = GAME / "data/unit-catalog.json"
    safety = GAME / f"work/_before-restore-{time.strftime('%Y%m%d-%H%M%S')}"
    safety.mkdir(parents=True, exist_ok=True)
    # 注意：ACES 与 BASE_ACES 同名（aces.vromfs.bin），base 那份必须换个名存，
    # 否则两份互相覆盖，回滚时就还原不回去了。
    for p in (ACES, CHAR, LANG, MANIFEST):
        if p.exists():
            shutil.copy2(p, safety / p.name)
    if BASE_ACES.is_file():
        shutil.copy2(BASE_ACES, safety / "aces.base.vromfs.bin")
    if catalog.exists():
        shutil.copy2(catalog, safety / catalog.name)
    _rp("备份完成：%s" % safety.name)
    # fix341：回滚前安全备份也带 changes.json（action=restore/source），便于 UI 识别说明
    try:
        write_backup_changes(safety, [], tag="restore",
                             extra={"action": "restore", "source": bak.name,
                                    "count": 0, "changes": []})
    except Exception:
        pass
    note = ("已恢复 " + "、".join([n for n, _ in containers] +
                                  (["unit-catalog.json"] if has_cat else [])) +
            "；清单里其余项（gui/game/可执行文件等未恢复的文件）的哈希按磁盘实际文件重算")
    if chk.get("missing"):
        note += "；备份里没有这些文件，保持当前内容不覆盖：" + "、".join(chk["missing"])

    _rp("替换容器…")
    done, integ = [], None
    try:
        wd = work_dir("restore")
        for name, target in containers:
            stage_replace(target, bak / name)
            _rp("已恢复 %s" % name)
            if name == "aces.vromfs.bin" and BASE_ACES.parent.exists():
                # aces 回滚到 base 时也要写「洁净基准包」：备份里存的是 client aces
                # （含 Mod 运行时覆盖成员），直接写进 base 会再次污染 pinned base。
                base_tmp = wd / "restore.aces.base.next"
                dropped, _ = clean_container_to(bak / name, base_tmp, mode="base")
                stage_replace(BASE_ACES, base_tmp)
                if dropped:
                    note += "；base 洁净包已剔除 %d 个 Mod 覆盖/测试成员" % len(dropped)
            done.append(name)
        if has_cat:
            stage_replace(catalog, cat_src)
            done.append("unit-catalog.json")
        # 清单：以备份清单为底，但所有被校验文件的哈希按磁盘实际文件重算
        bak_manifest = None
        if has_man:
            try:
                bak_manifest = json.loads(man_src.read_text(encoding="utf-8-sig"))
            except Exception:
                bak_manifest = None
        new_m, recalc = _manifest_after_restore(
            bak_manifest, [n for n in done if n.endswith(".vromfs.bin")])
        tmp = MANIFEST.with_suffix(".tmp")
        tmp.write_text(json.dumps(new_m, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, MANIFEST)
        done.append("client-build.json")
        # 门禁：用内置 SHA-256（不依赖 PowerShell / 游戏自带脚本）整单校验
        _rp("清单已重算，完整性校验…")
        log = wd / "integrity.log"
        text = native_integrity_text(new_m)
        try:
            log.write_text(text, encoding="utf-8-sig")
        except Exception:
            pass
        integ = parse_integrity_log(text, new_m)
        integ["source"] = "native"
        integ["log"] = str(log)
        integ["text"] = text
        if not integ["ok"]:
            raise RuntimeError(integrity_error(integ))
    except Exception as e:
        restored_back = _restore_rollback(safety, catalog, catalog.exists())
        return {"ok": False, "rolledBack": True, "restored": done,
                "safety_backup": str(safety), "verify": chk, "integrity": integ,
                "note": note, "manifestRecalc": {},
                "error": "%s —— 已自动回滚整单（%s 已还原），客户端保持恢复前状态"
                         % (e, "、".join(restored_back) or "无")}
    _rp("回滚完成")
    return {"ok": bool(integ and integ["ok"]), "restored": done,
            "safety_backup": str(safety), "verify": chk, "integrity": integ,
            "note": note,
            "adopted": [d.get("key") for d in _adopt_diffs],
            "adoptDiffs": [{"key": d.get("key"), "file": d.get("file")} for d in _adopt_diffs],
            "manifestRecalc": {k: (v or "")[:12] + "…" for k, v in recalc.items()}}


def backups(limit=40):
    """列出 work/_before-* 备份（新的在前）。

    fix341：加 pinned / isRestore / sourceVersion / files / changes（changes.json 摘要）/
    changesSchema / toolVersion 等；旧字段（aces/size/has_*）保留兼容。
    """
    items = []
    for d in GAME.glob("work/_before-*"):
        if not d.is_dir():
            continue
        files = {p.name: p for p in d.iterdir() if p.is_file()}
        meta = {}
        try:
            if (d / "backup.json").is_file():
                meta = json.loads((d / "backup.json").read_text(encoding="utf-8-sig"))
                if not isinstance(meta, dict):
                    meta = {}
        except Exception:
            meta = {}
        man_ver = ""
        try:
            if (d / "client-build.json").is_file():
                man_ver = str(json.loads((d / "client-build.json").read_text(encoding="utf-8-sig")).get("clientVersion") or "")
        except Exception:
            pass
        chg = None
        try:
            if (d / "changes.json").is_file():
                chg = json.loads((d / "changes.json").read_text(encoding="utf-8-sig"))
        except Exception:
            chg = None
        is_restore = d.name.startswith("_before-restore-")
        items.append({"dir": str(d), "name": d.name,
                      "time": time.strftime("%Y-%m-%d %H:%M:%S",
                                            time.localtime(d.stat().st_mtime)),
                      "aces": files.get("aces.vromfs.bin").stat().st_size
                              if "aces.vromfs.bin" in files else 0,
                      "size": _dir_bytes(d),
                      "has_char": "char.vromfs.bin" in files,
                      "has_lang": "lang.vromfs.bin" in files,
                      "has_manifest": "client-build.json" in files,
                      "has_meta": "backup.json" in files,
                      "has_catalog": "unit-catalog.json" in files,
                      "pinned": backup_is_pinned(d),
                      "isRestore": is_restore,
                      "sourceVersion": str(meta.get("clientVersion") or man_ver or ""),
                      "toolVersion": str(meta.get("toolVersion") or (chg or {}).get("toolVersion") or "") if isinstance(chg, dict) else str(meta.get("toolVersion") or ""),
                      "files": sorted(files.keys()),
                      "hasChanges": isinstance(chg, dict),
                      "changesSchema": str((chg or {}).get("schema") or "") if isinstance(chg, dict) else "",
                      "changesCount": int((chg or {}).get("count") or len((chg or {}).get("changes") or [])) if isinstance(chg, dict) else 0,
                      "changes": ((chg or {}).get("changes") or []) if isinstance(chg, dict) else [],
                      "changesAction": str((chg or {}).get("action") or "") if isinstance(chg, dict) else "",
                      "changesSource": str((chg or {}).get("source") or "") if isinstance(chg, dict) else "",
                      "note": str(meta.get("note") or "")})
    items.sort(key=lambda x: x["time"], reverse=True)
    return items[:limit]


# ================================================================== fix342（5.3.7）：一键回原厂
# 注意：本函数只实现 + 在临时/假 game 目录自测；真实 F: 执行需用户/lead 明确确认。
FACTORY_RESET_CONFIRM = "RESET"
FACTORY_CONTAINERS = (("aces", "client/aces.vromfs.bin"), ("char", "client/char.vromfs.bin"),
                      ("lang", "client/lang.vromfs.bin"), ("gui", "client/gui.vromfs.bin"),
                      ("game", "client/game.vromfs.bin"))
FACTORY_BASELINE_CANDIDATES = {
    "aces": (("work/backups/aces-original.vromfs.bin", "原厂备份 aces-original（work/backups）", "true-original"),
             ("data/client-base/{ver}/aces.vromfs.bin", "client-base 洁净基准包（原厂+工具改动，非纯原版）", "clean-base")),
    "gui": (("work/backups/gui-original.vromfs.bin", "原厂备份 gui-original（work/backups）", "true-original"),),
    "game": (("work/backups/game-original.vromfs.bin", "原厂备份 game-original（work/backups）", "true-original"),),
    "char": (),
    "lang": (),
}


def factory_reset_plan():
    """只读预检：哪些容器有原厂基线 / 缺哪些 / 会还原什么、清什么、保留什么。"""
    try:
        m = _manifest()
    except Exception:
        m = {}
    ver = str(m.get("clientVersion") or "2.61.0.11")
    containers = []
    for name, rel in FACTORY_CONTAINERS:
        target = GAME / rel
        src = None; label = ""; kind = ""
        for cand, lab, kd in FACTORY_BASELINE_CANDIDATES.get(name, ()):
            p = GAME / cand.replace("{ver}", ver)
            if p.is_file():
                src, label, kind = p, lab, kd
                break
        c = {"name": name, "target": str(target), "exists": target.is_file(),
             "currentSize": target.stat().st_size if target.is_file() else 0,
             "baseline": str(src) if src else None, "baselineLabel": label or "（未找到基线）",
             "baselineKind": kind, "baselineSize": src.stat().st_size if src else 0,
             "available": bool(src)}
        if src:
            try:
                c["baselineSha256"] = _sha256_file(src)
            except Exception:
                c["baselineSha256"] = ""
        containers.append(c)
    avail = [c["name"] for c in containers if c["available"]]
    missing = [c["name"] for c in containers if not c["available"]]
    rb_cur = GAME / "tools/rebuild_mod_resources.py"
    rb_bak = GAME / "tools/rebuild_mod_resources.py.bak-wttool"
    patched = False; cur_txt = ""
    try:
        cur_txt = rb_cur.read_text(encoding="utf-8", errors="replace") if rb_cur.is_file() else ""
        patched = ("[WT-TOOL-ACESACL]" in cur_txt) or ("_repair_aces_acl" in cur_txt)
    except Exception:
        pass
    rb = {"script": str(rb_cur), "backup": str(rb_bak), "patched": patched,
          "restorable": rb_bak.is_file(),
          "willRestore": bool(rb_bak.is_file() and (patched or (rb_cur.is_file() and rb_bak.read_bytes() != rb_cur.read_bytes())))}
    mod = GAME / "Mod"
    dirs = []
    try:
        dirs = sorted([p.name for p in mod.iterdir() if p.is_dir()]) if mod.is_dir() else []
    except Exception:
        dirs = []
    noload = (mod / "noloadoutbr").is_dir()
    # 其它「可能由本工具创建」的 Mod 目录：含用户数据/无法确认归属 → 一律保留，只列出来
    maybe = [n for n in dirs if n in ("wt_cross_nation", "wt_newvehicles", "historical_br")]
    keep_dirs = [n for n in dirs if n != "noloadoutbr"]
    mc = mod / "config.json"
    enabled_off = False
    try:
        if mc.is_file():
            mcj = json.loads(mc.read_text(encoding="utf-8-sig"))
            en = mcj.get("enabled") if isinstance(mcj, dict) else None
            enabled_off = isinstance(en, dict) and ("noloadoutbr" in en)
    except Exception:
        pass
    state = {}
    for key, p in (("draftCurrent", WT_HOME / "data" / "drafts" / "current.json"),
                   ("fieldHistory", WT_HOME / "data" / "field-history.json"),
                   ("installHistory", WT_HOME / "data" / "install-history.json")):
        state[key] = {"path": str(p), "exists": p.is_file(), "size": p.stat().st_size if p.is_file() else 0}
    kept_user = ["_custom_weapons.json", "_change_country.json", "_cross_nation.json", "_ammo_unlocks.json",
                 "config.json", "Mod/*（除 noloadoutbr 外一律保留，含 wt_cross_nation/wt_newvehicles/historical_br/用户 Mod）",
                 "data/field-glossary.json 等工具数据", "data/ui_flags 等缓存"]
    warnings = []
    if missing:
        warnings.append("缺少纯原厂基线的容器（将保持现状，不假装已还原）：" + "、".join(missing))
    if "aces" in avail and next(c for c in containers if c["name"] == "aces").get("baselineKind") == "clean-base":
        warnings.append("aces 使用 client-base 洁净基准包（原厂+历史工具改动），不是纯原版；work/backups/aces-original.vromfs.bin 不存在")
    return {"ok": True, "confirm": FACTORY_RESET_CONFIRM, "version": ver,
            "containers": containers, "available": avail, "missing": missing,
            "rebuild": rb, "mod": {"dirs": dirs, "noloadoutbr": noload, "maybeToolOwnedKept": maybe,
                                   "keepDirs": keep_dirs, "configKeyNoloadoutbr": enabled_off},
            "state": state, "keptUserData": kept_user, "warnings": warnings,
            "canRun": bool(avail)}


def _factory_safety_backup(ver, containers, plan):
    """回原厂前把当前状态备份到 work/_before-factoryreset-<ts> 并 pin（永不自动清）。"""
    ts = time.strftime("%Y%m%d-%H%M%S")
    safety = GAME / f"work/_before-factoryreset-{ts}"
    i = 1
    while safety.exists():
        i += 1; safety = GAME / f"work/_before-factoryreset-{ts}-{i}"
    safety.mkdir(parents=True, exist_ok=True)
    files = {}
    for nm in ("aces.vromfs.bin", "char.vromfs.bin", "lang.vromfs.bin", "gui.vromfs.bin", "game.vromfs.bin"):
        p = GAME / "client" / nm
        if p.is_file():
            shutil.copy2(p, safety / nm); files[nm] = _sha256_file(p)
    if BASE_ACES.is_file():
        shutil.copy2(BASE_ACES, safety / "aces.base.vromfs.bin"); files["aces.base.vromfs.bin"] = _sha256_file(BASE_ACES)
    extra = ((MANIFEST, "client-build.json"), (GAME / "data" / "unit-catalog.json", "unit-catalog.json"),
             (GAME / "tools" / "rebuild_mod_resources.py", "rebuild_mod_resources.py"),
             (GAME / "Mod" / "config.json", "Mod_config.json"))
    for src, tag in extra:
        if src.is_file():
            shutil.copy2(src, safety / tag); files[tag] = _sha256_file(src)
    # fix342：Mod/noloadoutbr 目录也备份，失败回滚时能完整恢复
    try:
        _nl = GAME / "Mod" / "noloadoutbr"
        if _nl.is_dir():
            shutil.copytree(_nl, safety / "Mod_noloadoutbr")
    except Exception:
        pass
    meta = {"toolVersion": TOOL_VERSION, "tag": "factoryreset", "clientVersion": str(ver or ""),
            "when": time.strftime("%Y-%m-%d %H:%M:%S"), "game": str(GAME), "files": files,
            "note": "factory reset 自动安全备份（pinned，永不自动清理）",
            "factoryPlan": {"available": plan.get("available"), "missing": plan.get("missing"),
                            "modNoloadoutbr": (plan.get("mod") or {}).get("noloadoutbr")}}
    (safety / "backup.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    write_backup_changes(safety, [], tag="factory-reset",
                         extra={"action": "factory-reset", "count": 0, "changes": [],
                                "targets": plan.get("available"), "missing": plan.get("missing")})
    try:
        (safety / BACKUP_DF_PIN).write_text(time.strftime("%Y-%m-%d %H:%M:%S") + "\n", encoding="utf-8")
    except Exception:
        pass
    return safety


def factory_reset(apply=False, confirm="", allow_partial=True):
    """一键回原厂（5.3.7）。默认只返回 plan；apply=True 需 confirm='RESET'。

    规则（保守、不删用户 Mod/自制数据）：
    * 只恢复「找到纯原厂/洁净基线」的容器：work/backups/*-original（真实原厂备份）优先；
      aces 可回退 data/client-base/<ver>/aces.vromfs.bin（洁净基准包，注释会标明非纯原版）。
      char/lang 当前没有可用原厂基线 → 保持现状并在 skipped/missing 中明确列出（不篡改）。
    * 还原 tools/rebuild_mod_resources.py 补丁（← .bak-wttool，若存在）。
    * 移除本工具已知入口 Mod/noloadoutbr + Mod/config.json.enabled 里的 noloadoutbr 键；
      其它 Mod 目录（wt_cross_nation/wt_newvehicles/historical_br/用户 Mod）**保留**，仅列出。
    * 清空工具运行态：data/drafts/current.json、data/field-history.json、data/install-history.json，
      以及（handler 中）内存 pending / 缓存（draft_clear / boot）。
    * 用户数据（_custom_weapons.json/_change_country.json/_cross_nation.json/_ammo_unlocks.json/
      config.json/Mod 其余）一律保留。
    * 先备份当前状态到 work/_before-factoryreset-* 并 pin；失败/完整性不符 → 用安全备份整单回滚。
    * 同步执行（非 job）；未做取消/进度；真实 F: 只在用户/lead 明确确认后才可调用。
    """
    plan = factory_reset_plan()
    if not apply:
        return {"ok": True, "dryRun": True, **plan}
    if str(confirm) != FACTORY_RESET_CONFIRM:
        return {"ok": False, "code": "confirm_required",
                "error": "一键回原厂需要显式确认：传入 confirm='%s'（会改游戏容器；请先阅读预检清单）" % FACTORY_RESET_CONFIRM,
                "plan": plan}
    try:
        running = _running_game_images()
    except Exception:
        running = []
    if running:
        return {"ok": False, "error": "游戏/启动器还在运行：%s —— 完全退出后再回原厂（未改动任何文件）" % "、".join(running), "plan": plan}
    targets = [c for c in plan["containers"] if c.get("available")]
    if not targets:
        return {"ok": False, "error": "找不到任何可用的原厂基线（work/backups/*-original 或 data/client-base/<ver>/aces.vromfs.bin）；未改动任何文件", "plan": plan}
    if plan.get("missing") and not allow_partial:
        return {"ok": False, "code": "partial_not_allowed",
                "error": "缺少这些容器的原厂基线：%s（不允许部分回原厂）；未改动任何文件" % "、".join(plan["missing"]), "plan": plan}
    locked = []
    for c in targets:
        p = Path(c["target"])
        try:
            if p.exists() and _exclusive_open_probe(p) is True:
                locked.append(c["name"])
        except Exception:
            pass
    if locked:
        return {"ok": False, "error": "目标容器被其他程序占用：%s —— 关闭占用后再试（未改动任何文件）" % "、".join(locked), "plan": plan}
    try:
        ensure_tool_lock("factory-reset")
    except RuntimeError as _le:
        return {"ok": False, "error": str(_le), "plan": plan}
    try:
        _need_f = 64 * 1024 * 1024 + sum((Path(c["target"]).stat().st_size if Path(c["target"]).is_file() else 0) for c in plan["containers"])
        ensure_disk_space(_need_f, "一键回原厂")
    except RuntimeError as _de:
        return {"ok": False, "error": str(_de), "plan": plan}
    except Exception:
        pass
    safety = _factory_safety_backup(plan.get("version"), targets, plan)
    steps = []
    integ = None
    try:
        for c in targets:
            name = c["name"]; target = Path(c["target"]); src = Path(c["baseline"])
            stage_replace(target, src)
            steps.append("恢复 %s ← %s" % (name, c.get("baselineLabel") or src.name))
            if name == "aces" and BASE_ACES.parent.exists():
                try:
                    wd = work_dir("factoryreset")
                    bt = wd / "factory.aces.base.next"
                    dropped, _ = clean_container_to(src, bt, mode="base")
                    stage_replace(BASE_ACES, bt)
                    steps.append("同步 data/client-base 洁净 aces（剔除 %d 个 Mod 覆盖/测试成员）" % (len(dropped) if isinstance(dropped, list) else 0))
                except Exception as e:
                    steps.append("base aces 同步失败（继续）：%r" % (e,))
        # 重算清单（以当前清单为底，所有校验项按磁盘实际文件重算；base aces 也重算）
        m_now = _manifest()
        m2, recalc = _manifest_after_restore(m_now, [c["name"] + ".vromfs.bin" for c in targets if c["name"] in ("aces", "char", "lang")])
        tmp = MANIFEST.with_suffix(".tmp")
        tmp.write_text(json.dumps(m2, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, MANIFEST)
        steps.append("重算 client-build.json 哈希（%d 项）" % len(recalc or {}))
        # 还原 rebuild_mod_resources.py 补丁
        rb = plan.get("rebuild") or {}
        if rb.get("willRestore") and Path(rb["backup"]).is_file():
            stage_replace(Path(rb["script"]), Path(rb["backup"]))
            steps.append("还原 tools/rebuild_mod_resources.py 补丁（← .bak-wttool）")
        # 移除 noloadoutbr 入口 + config 键
        nl = GAME / "Mod" / "noloadoutbr"
        if nl.is_dir():
            shutil.rmtree(nl)
            steps.append("移除 Mod/noloadoutbr（本工具创建）")
        mc = GAME / "Mod" / "config.json"
        if mc.is_file():
            try:
                mcj = json.loads(mc.read_text(encoding="utf-8-sig"))
                if isinstance(mcj, dict) and isinstance(mcj.get("enabled"), dict) and "noloadoutbr" in mcj["enabled"]:
                    mcj["enabled"].pop("noloadoutbr", None)
                    mt = mc.with_suffix(".tmp")
                    mt.write_text(json.dumps(mcj, ensure_ascii=False, indent=2), encoding="utf-8")
                    os.replace(mt, mc)
                    steps.append("移除 Mod/config.json.enabled.noloadoutbr")
            except Exception as e:
                steps.append("清理 Mod/config.json noloadoutbr 键失败（继续）：%r" % (e,))
        # 完整性门禁（内置 SHA-256，全项按 m2 校验）
        txt = native_integrity_text(m2)
        integ = parse_integrity_log(txt, m2)
        integ["source"] = "native"
        if not integ.get("ok"):
            raise RuntimeError(integrity_error(integ))
        steps.append("完整性校验通过（%s 项）" % integ.get("ok_lines"))
    except Exception as e:
        # 回滚：把安全备份里的容器/清单/脚本/Mod config 原样写回
        restored = []
        try:
            for nm, tag in (("aces.vromfs.bin", "aces.vromfs.bin"), ("char.vromfs.bin", "char.vromfs.bin"),
                            ("lang.vromfs.bin", "lang.vromfs.bin"), ("gui.vromfs.bin", "gui.vromfs.bin"),
                            ("game.vromfs.bin", "game.vromfs.bin"), ("aces.base.vromfs.bin", None),
                            ("client-build.json", None), ("unit-catalog.json", None),
                            ("rebuild_mod_resources.py", None), ("Mod_config.json", None)):
                sp = safety / nm
                if not sp.is_file():
                    continue
                if nm == "aces.base.vromfs.bin":
                    stage_replace(BASE_ACES, sp)
                elif nm == "client-build.json":
                    stage_replace(MANIFEST, sp)
                elif nm == "unit-catalog.json":
                    stage_replace(GAME / "data" / "unit-catalog.json", sp)
                elif nm == "rebuild_mod_resources.py":
                    stage_replace(GAME / "tools" / "rebuild_mod_resources.py", sp)
                elif nm == "Mod_config.json":
                    stage_replace(GAME / "Mod" / "config.json", sp)
                else:
                    stage_replace(GAME / "client" / nm, sp)
                restored.append(nm)
            try:
                _nls = safety / "Mod_noloadoutbr"
                if _nls.is_dir():
                    _nlt = GAME / "Mod" / "noloadoutbr"
                    if _nlt.is_dir():
                        shutil.rmtree(_nlt)
                    shutil.copytree(_nls, _nlt)
                    restored.append("Mod/noloadoutbr")
            except Exception:
                pass
        except Exception as e2:
            restored.append("rollback-error:%r" % (e2,))
        return {"ok": False, "rolledBack": True, "steps": steps,
                "error": "回原厂失败，已用安全备份回滚：%s" % str(e)[:500],
                "restored": restored, "safety_backup": str(safety), "integrity": integ}
    # 成功：清工具运行态文件（用户数据不动）
    cleared = {}
    for key, p in (("draftCurrent", WT_HOME / "data" / "drafts" / "current.json"),
                   ("fieldHistory", WT_HOME / "data" / "field-history.json"),
                   ("installHistory", WT_HOME / "data" / "install-history.json")):
        try:
            if p.is_file():
                p.unlink()
            cleared[key] = True
        except Exception:
            cleared[key] = False
    steps.append("清空工具运行态：草稿 current.json / field-history.json / install-history.json")
    return {"ok": True, "dryRun": False, "applied": [c["name"] for c in targets],
            "skipped": plan.get("missing") or [], "steps": steps,
            "safety_backup": str(safety), "cleared": cleared,
            "integrity": {"ok": bool(integ and integ.get("ok")), "ok_lines": (integ or {}).get("ok_lines"),
                          "bad_lines": (integ or {}).get("bad_lines")},
            "keptUserData": plan.get("keptUserData") or [], "remainingModDirs": plan.get("mod", {}).get("keepDirs") or [],
            "manifestRecalc": {k: str(v)[:12] for k, v in (recalc or {}).items()}}


# ================================================================== fix343：跨工具 lock + 磁盘空间预检
TOOL_LOCK_NAME = ".wttool.lock"
TOOL_LOCK_STALE_SECONDS = 6 * 3600


def tool_lock_path():
    return Path(GAME) / TOOL_LOCK_NAME


def read_tool_lock():
    """读 <游戏根>/.wttool.lock；不存在/坏 JSON 返回 None。"""
    try:
        p = tool_lock_path()
        if not p.is_file():
            return None
        d = json.loads(p.read_text(encoding="utf-8-sig"))
        return d if isinstance(d, dict) else None
    except Exception:
        return None


def _tool_lock_stale(info):
    """过期：pid 已死 或 时间超过 TOOL_LOCK_STALE_SECONDS（或文件无有效 pid/ts）。"""
    try:
        pid = int(info.get("pid") or 0)
    except Exception:
        pid = 0
    try:
        ts = float(info.get("tsMs") or 0) / 1000.0
    except Exception:
        ts = 0.0
    if not pid:
        return True
    if not _pid_alive(pid):
        return True
    if ts and (time.time() - ts) > TOOL_LOCK_STALE_SECONDS:
        return True
    return False


def acquire_tool_lock(tool="WTModTool", purpose="", force_stale=True):
    """跨工具保护：在游戏根写 .wttool.lock {pid, tool, time, tsMs, purpose, host}。

    自己持有 → 刷新 timestamp 放行；其它工具持有且存活/未超时 → RuntimeError（含持有者信息）；
    pid 已死/超时（stale）→ 接管（默认 force_stale=True）。返回写入的 lock dict。
    """
    old = read_tool_lock()
    if old:
        try:
            opid = int(old.get("pid") or 0)
        except Exception:
            opid = 0
        if opid and opid != os.getpid():
            if _tool_lock_stale(old):
                try:
                    note("接管过期 .wttool.lock（pid=%s，tool=%s，time=%s）" % (opid, old.get("tool"), old.get("time")))
                except Exception:
                    pass
            elif not force_stale:
                return old
            else:
                raise RuntimeError(
                    "游戏目录被另一个工具实例占用（.%s）：tool=%s pid=%s time=%s purpose=%s；请先关闭另一个 WT 工具/等待其完成（未改动任何文件）"
                    % (TOOL_LOCK_NAME.lstrip("."), old.get("tool"), opid, old.get("time"), old.get("purpose") or "-"))
    now = time.time()
    info = {"pid": os.getpid(), "tool": str(tool or "WTModTool"), "time": time.strftime("%Y-%m-%d %H:%M:%S"),
            "tsMs": int(now * 1000), "started": (old or {}).get("started") if old and int(old.get("pid") or 0) == os.getpid() else time.strftime("%Y-%m-%d %H:%M:%S"),
            "purpose": str(purpose or "server"), "host": os.environ.get("COMPUTERNAME") or ""}
    try:
        p = tool_lock_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp.%d" % os.getpid())
        tmp.write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, p)
    except Exception as e:
        raise RuntimeError("写 .wttool.lock 失败：%r" % (e,))
    return info


def ensure_tool_lock(purpose=""):
    """安装/恢复/回滚入口调用：自己持有则刷新；其它存活持有者 → RuntimeError。"""
    return acquire_tool_lock(tool="WTModTool", purpose=purpose or "op")


def release_tool_lock():
    """释放 .wttool.lock（只删自己 pid 持有的；不是自己的不动）。返回是否删除。"""
    info = read_tool_lock()
    if not info:
        return False
    try:
        if int(info.get("pid") or 0) != os.getpid():
            return False
    except Exception:
        return False
    try:
        p = tool_lock_path()
        if p.is_file():
            p.unlink()
        return True
    except Exception:
        return False


def tool_lock_status():
    info = read_tool_lock()
    if not info:
        return {"held": False, "own": False, "stale": False, "path": str(tool_lock_path()), "info": None}
    try:
        own = int(info.get("pid") or 0) == os.getpid()
    except Exception:
        own = False
    return {"held": True, "own": own, "stale": _tool_lock_stale(info), "path": str(tool_lock_path()), "info": info}


def disk_free_bytes(path=None):
    try:
        return int(shutil.disk_usage(str(path or GAME)).free)
    except Exception:
        return None


def ensure_disk_space(required_bytes, label="", path=None):
    """fix343（5.3.5）：磁盘空间预检；不足 → RuntimeError（在写任何文件之前）。返回 {ok,required,free}。"""
    need = max(0, int(required_bytes or 0))
    free = disk_free_bytes(path)
    if free is None:
        return {"ok": True, "required": need, "free": None}
    if free < need:
        raise RuntimeError("磁盘空间不足（%s）：需要约 %.1f MB，可用 %.1f MB（还差 %.1f MB）—— 请清理磁盘/旧备份后再试（未改动任何文件）"
                           % (label or "操作", need / 1048576.0, free / 1048576.0, (need - free) / 1048576.0))
    return {"ok": True, "required": need, "free": free}


# ------------------------------------------------------------------ 旧接口兼容
class Session:
    """旧的整包会话（CLI 用）。新代码请用 Package + Installer。"""

    def __init__(self, container=ACES, work=None):
        self.container = Path(container)
        self.work = Path(work or work_dir("session"))
        self.tree = self.work / "tree"
        if self.tree.exists():
            shutil.rmtree(self.tree)
        self.tree.mkdir(parents=True, exist_ok=True)
        self.arch = None
        self.packed = None

    def __enter__(self):
        self.packed = BinFile(self.container)
        self.arch = VromfsFile(self.packed)
        for _ in self.arch.unpack_iter(path=self.tree):
            pass
        return self

    def __exit__(self, *a):
        try:
            self.arch.close()
        finally:
            self.packed.close()

    def load(self, rel):
        p = self.tree / rel
        if not p.exists():
            p2 = self.tree / rel.lower()
            p = p2 if p2.exists() else p
        if not p.exists():
            raise FileNotFoundError(f"{rel} 不在包里")
        return dec(p.read_bytes(), self.arch)

    def save(self, rel, tree):
        p = self.tree / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(enc(tree))

    def build(self):
        out = self.work / "next.bin"
        raw = io.BytesIO()
        VromfsFile.pack_into(self.tree, raw)
        size = raw.tell()
        raw.seek(0)
        with out.open("wb") as f:
            BinFile.pack_into(raw, f, PlatformType.PC, VERSION, True, True, size)
            with self.container.open("rb") as tr:
                tr.seek(-256, 2)
                f.write(tr.read(256))
        with BinFile(out) as bp, VromfsFile(bp) as ap:
            actual = {q.as_posix(): d.hex() for q, d in ap.digests_table().items()}
        wanted = {q.relative_to(self.tree).as_posix(): hashlib.sha1(q.read_bytes()).hexdigest()
                  for q in self.tree.rglob("*") if q.is_file()}
        if actual != wanted:
            diff = [k for k in set(actual) | set(wanted) if actual.get(k) != wanted.get(k)]
            raise RuntimeError(f"摘要不一致，拒绝装机：{diff[:8]}")
        return out

    def install(self, built=None, tag="tool"):
        built = Path(built or (self.work / "next.bin"))
        pkg = Package("aces" if self.container == ACES else
                      "char" if self.container == CHAR else "lang", self.container)
        pkg.open()
        inst = Installer([pkg], tag=tag)
        inst.report["no_edits_ok"] = True
        bak = inst._backup([pkg])
        # 走和网页版同一条事务化装机路径：清单最后替换，失败自动回滚
        inst._install([pkg], {pkg.key: built}, bak)
        return inst.report["sha"][pkg.key], bak


def read_tank(unit, aces=None):
    own = aces is None
    aces = aces or Package("aces", ACES).open()
    try:
        rel = f"gamedata/units/tankmodels/{unit}.blk"
        t = aces.load(rel)
        eng = first(first(t, "VehiclePhys"), "engine")
        w = first(first(t, "commonWeapons"), "Weapon")
        _, _, parts = armor_parts(t)
        return {
            "unit": unit,
            "horsePowers": num_plain(gv(eng, "horsePowers")),
            "maxRPM": num_plain(gv(eng, "maxRPM")),
            "speedYaw": num_plain(gv(w, "speedYaw")),
            "speedPitch": num_plain(gv(w, "speedPitch")),
            "parts": {f"{p['group']}/{p['name']}": {
                "thickness": p["thickness"], "quality": p["quality"],
                "class": p["class"], "max": p["max"], "hp": p["hp"]} for p in parts},
        }
    finally:
        if own:
            aces.close()


def set_tank_hp(pkg_or_sess, unit, hp, rpm=None):
    """改坦克马力（VehiclePhys/engine/horsePowers，实测生效）。"""
    rel = f"gamedata/units/tankmodels/{unit}.blk"
    t = pkg_or_sess.load(rel)
    eng = first(first(t, "VehiclePhys"), "engine")
    if eng is None:
        raise KeyError(f"{unit} 没有 VehiclePhys/engine")
    before = num_plain(gv(eng, "horsePowers"))
    set_float(eng, "horsePowers", hp)
    if rpm is not None:
        set_float(eng, "maxRPM", rpm)
    if isinstance(pkg_or_sess, Package):
        pkg_or_sess.put(rel, t)
    else:
        pkg_or_sess.save(rel, t)
    return before


# ------------------------------------------------------------------ CLI
def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 0
    cmd = argv[1]
    if cmd == "digest":
        with Session() as s:
            out = s.build()
            print("打包自检通过:", out, f"{out.stat().st_size/1024/1024:.2f} MB（未装机）")
        return 0
    if cmd == "read":
        print(json.dumps(read_tank(argv[2]), ensure_ascii=False, indent=2, default=str))
        return 0
    if cmd == "ammo":
        aces = Package("aces", ACES).open()
        try:
            unit = argv[2]
            rel = None
            for cand in (f"gamedata/units/tankmodels/{unit}.blk",
                         f"gamedata/flightmodels/{unit}.blk"):
                if aces.resolve(cand):
                    rel = cand
                    break
            t = aces.load(rel)
            out = []
            for w in weapons_of_unit(t, aces):
                grel = aces.resolve(w["blk"])
                gun = aces.load(grel) if grel else None
                out.append({"blk": w["blk"], "exists": bool(grel),
                            "belts": [{"id": b["id"], "bullets": len(b["bullets"]),
                                       "bulletsCartridge": b["bulletsCartridge"],
                                       "bulletCount_sum": b["bulletCount_sum"]}
                                      for b in (gun_belts(gun) if gun else [])]})
            print(json.dumps(out, ensure_ascii=False, indent=2, default=str))
        finally:
            aces.close()
        return 0
    if cmd == "hp":
        unit, hp = argv[2], float(argv[3])
        rpm = float(argv[4]) if len(argv) > 4 else None
        aces = Package("aces", ACES).open()
        before = set_tank_hp(aces, unit, hp, rpm)
        rep = Installer([aces], tag="hp").run()
        print(f"{unit}: horsePowers {before} -> {hp}  ok={rep['ok']} sha={rep['sha']} 备份={rep['backup']}")
        return 0 if rep["ok"] else 1
    if cmd == "backups":
        for b in backups():
            print(f"{b['time']}  {b['name']:42s}  aces={b['aces']/1048576:.1f}MB "
                  f"char={b['has_char']} lang={b['has_lang']}")
        return 0
    if cmd == "restore":
        rep = restore(argv[2])
        print(json.dumps({k: v for k, v in rep.items() if k != "integrity"},
                         ensure_ascii=False, indent=2))
        integ = rep.get("integrity") or {}
        print(f"完整性 [OK] {integ.get('ok_lines', '?')} 项 / 异常 {integ.get('bad_lines', '?')} 项")
        print((integ.get("text") or "")[-800:])
        return 0 if rep["ok"] else 1
    print("未知命令:", cmd)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))


# ------------------------------------------------------------------ fix336：挂点模板选择（武器类别 + 弹药族）
def weapon_aces_tree_loader(pkg_aces):
    """把 svc.pkg.aces 包成 loader(rel)->tree（读内存里已编辑的树；找不到返回 None）。"""
    def _load(_rel):
        try:
            _rr = pkg_aces.resolve(_rel)
            return pkg_aces.load(_rr) if _rr else None
        except Exception:
            return None
    return _load




def choose_weapon_template(presets, src_tree, src_blk, src_rel, trig, is_container, aces):
    """选新预设的模板：返回 (tmpl, tmpl_same_blk, src_icon)。

    优先级：同 blk 预设 → 按 (最内层弹药类别, 容器/单体一致, 弹药族, trigger, emitter 合适)
    逐项打分取最高；同分取先出现的预设。src_icon 来自被挂容器/弹药自身（非模板）。
    """
    _aces_tree = weapon_aces_tree_loader(aces)

    tmpl = None
    tmpl_same_blk = False
    for pr in presets:
        if not isinstance(pr, dict):
            continue
        for w in all_of(pr, "Weapon"):
            if isinstance(w, dict) and gvt(w, "blk") == src_blk:
                tmpl = pr
                tmpl_same_blk = True
                break
        if tmpl is not None:
            break

    def _leaf_of(_tree, _rel, _depth=0, _seen=None):
        """沿 container 的 blk 到最内层弹药：返回 (leaf_tree, leaf_rel, leaf_category)。"""
        _seen = set(_seen or ())
        try:
            _cat = weapon_category(_tree, _rel)
        except Exception:
            _cat = "other"
        if _cat == "container" and _depth < _WEAPON_TRIGGER_MAX_HOPS:
            _ref = (gvt(_tree, "blk") or "").strip()
            if _ref and _ref.replace("\\", "/").lower() not in _seen:
                _seen.add(_ref.replace("\\", "/").lower())
                _tt = _aces_tree(_ref)
                if _tt is not None:
                    return _leaf_of(_tt, _ref, _depth + 1, _seen)
        return _tree, _rel, _cat

    def _family(_rel):
        """弹药族 key：aim_120d → aim_120；agm_84h_slam_er → agm_84；spike_nlos → spike。"""
        try:
            _s = str(_rel or "").replace("\\", "/").rsplit("/", 1)[-1].lower()
            if _s.endswith(".blk"):
                _s = _s[:-4]
            _s = re.sub(
                r"^(?:us|usa|usn|usaf|ussr|ru|su|jp|jpn|ger|germ|uk|brit|fr|ita|se|cn|il|isr|aus|can|de|gb)_",
                "", _s)
            _m = re.search(r"([a-z]+)[_]?(\d+)", _s)
            return (_m.group(1) + "_" + str(int(_m.group(2)))) if _m else _s.split("_")[0]
        except Exception:
            return ""

    _src_leaf_tree, _src_leaf_rel, _src_leaf_cat = _leaf_of(src_tree, src_rel)
    _src_fam = _family(_src_leaf_rel)

    def _emit_fits(w):
        """按 trigger 判断 emitter 是否合适：导弹/炸弹→pylon/rail/launcher…；火箭→pod；油箱→drop_tank。"""
        em = (gvt(w, "emitter") or "").lower()
        if not em:
            return False
        if trig in ("aam", "atgm", "bombs", "guided bombs"):
            return ("pylon" in em or "rail" in em or "lgb" in em
                    or "launcher" in em or "rack" in em or "hardpoint" in em)
        if trig == "rockets":
            return "pod" in em
        if trig == "fuel tanks":
            return "drop_tank" in em
        return True

    if tmpl is None:
        _best, _best_score = None, None
        for _pr in presets:
            if not isinstance(_pr, dict):
                continue
            for _w in all_of(_pr, "Weapon"):
                if not isinstance(_w, dict):
                    continue
                _wb = (gvt(_w, "blk") or "").strip()
                if not _wb:
                    continue
                _wt = _aces_tree(_wb)
                if _wt is None:
                    continue
                try:
                    _w_iscont = (weapon_category(_wt, _wb) == "container")
                except Exception:
                    _w_iscont = False
                try:
                    _lrel, _lcat = _leaf_of(_wt, _wb)[1], _leaf_of(_wt, _wb)[2]
                except Exception:
                    _lrel, _lcat = _wb, "other"
                _lfam = _family(_lrel)
                _wtrig = (gvt(_w, "trigger") or "").strip()
                if not _wtrig:
                    try:
                        _wtrig = weapon_trigger(_wt, _wb, loader=_aces_tree)
                    except Exception:
                        _wtrig = ""
                _score = (
                    1 if _lcat == _src_leaf_cat else 0,
                    1 if _w_iscont == is_container else 0,
                    1 if (_src_fam and _lfam == _src_fam) else 0,
                    1 if _wtrig == trig else 0,
                    1 if _emit_fits(_w) else 0,
                )
                if _best_score is None or _score > _best_score:
                    _best, _best_score = _pr, _score
        tmpl = _best if _best is not None else presets[0]

    # fix336：新预设的 iconType 从被挂容器/弹药取（别沿用模板 AIM-9M 的图标）。
    # 同 blk 模板本身的 iconType 是原厂按预设精调的 → 保留；否则用源容器/弹药的 icon。
    _src_icon = ""
    try:
        _src_icon = gvt(src_tree, "iconType") or ""
        if not _src_icon:
            _icn = rocket_of(_src_leaf_tree) or first(_src_leaf_tree, "bomb")
            if isinstance(_icn, dict):
                _src_icon = gvt(_icn, "iconType") or ""
    except Exception:
        _src_icon = ""
    return tmpl, tmpl_same_blk, _src_icon
