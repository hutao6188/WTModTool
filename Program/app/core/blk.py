# -*- coding: utf-8 -*-
"""app/core/blk.py —— blk 树通用 helper（与 Store 状态无关的纯函数）。

由 tools 从 app/core.py 机械拆分（R3a），函数体逐字符未改；
不要手改本文件的 import 关系（见 app/core/__init__.py 的 re-export 顺序）。
"""
import sys, os, re, json, time, threading, traceback, subprocess, gzip, shutil, hashlib, copy, struct, math
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, unquote, parse_qs
from pathlib import Path
from .. import schema as _schema  # task-16 字段校验
from .paths import (Bool, W, note)

def _ammo_key_from_blk(path):
    """武器 blk 路径 → wpcost 弹药 key（`<父目录小写>_<文件名小写>`）。

    前端综合图 / 展开视图的 ＋/－ 传的是 blk（gamedata/weapons/rocketguns/xxx.blk），
    后端 wpcost 的弹药 key 是 rocketguns_xxx —— 这里做一次换算，两边都能用。
    """
    p = str(path or "").replace("\\", "/").strip().lower()
    if not p:
        return ""
    parts = [x for x in p.split("/") if x]
    if len(parts) < 2 or not parts[-1].endswith(".blk"):
        return ""
    return parts[-2] + "_" + parts[-1][:-4]


def _ship_blk_flags(aces, unit):
    """unit blk → (type_lower, isSubmarine)；读不到返回 (None, None)。"""
    if aces is None:
        return None, None
    try:
        rel = aces.resolve("gamedata/units/ships/%s.blk" % unit)
        if not rel:
            return None, None
        t = aces.load(rel)
        return str(W.gvt(t, "type") or "").lower(), W.gv(t, "isSubmarine")
    except Exception:
        return None, None


# ------------------------------------------------------------------ 待改动明细的小工具
_MISS = object()


def _p_field(tokens):
    """tokens → 人看的段落/字段路径：Engine0/Power、WeaponSlots/WeaponSlot[2]/WeaponPreset[1]。"""
    parts = []
    for k, i, show in tokens or []:
        parts.append("%s[%d]" % (k, i) if show else str(k))
    return "/".join(parts)


def _p_rid(container, act, row):
    """一条改动的稳定 id（前端只传 id，服务端自己按缓存里的 tokens 定位）。"""
    return "%s|%s|%s" % (container, act, row.get("field") or "")


def _p_public_row(row):
    out = {k: v for k, v in row.items() if not k.startswith("_") and k != "tokens"}
    out["id"] = _p_rid(row.get("container"), row.get("path"), row)
    return out


def _p_plain(v):
    """blk 值 → JSON 可显示的普通值（Float/Int/Bool/Str/Name/Vector 全覆盖）。"""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float):
        f = float(v)
        return int(f) if f.is_integer() and abs(f) < 1e15 else round(f, 6)
    if isinstance(v, int):
        return int(v)
    if isinstance(v, (tuple, list)):
        return [_p_plain(x) for x in v]
    return str(v)


def _p_same(a, b):
    """两个 blk 值是否等价（Float 是 float 子类、Bool 是 int 子类、Vector 是 tuple）。"""
    if isinstance(a, dict) or isinstance(b, dict):
        return a is b
    if isinstance(a, bool) or isinstance(b, bool):
        return bool(a) == bool(b)
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return float(a) == float(b)
    if isinstance(a, (tuple, list)) or isinstance(b, (tuple, list)):
        if not (isinstance(a, (tuple, list)) and isinstance(b, (tuple, list))):
            return False
        return len(a) == len(b) and all(_p_same(x, y) for x, y in zip(a, b))
    return str(a) == str(b)


def _p_leaves(node, cap=20000):
    """段落里的标量叶子数（只用于「新增/删除段落（N 个字段）」的说明文字）。"""
    n = 0
    if isinstance(node, dict):
        for vals in node.values():
            for v in (vals if isinstance(vals, (list, tuple)) else [vals]):
                n += _p_leaves(v, cap) if isinstance(v, dict) else 1
                if n > cap:
                    return n
    return n


def _p_file_delta(old, new):
    """整文件改动：字节数 + 行增删（文本成员才有行数）。"""
    def as_bytes(x):
        if isinstance(x, (bytes, bytearray)):
            return bytes(x)
        return str(x).encode("utf-8")
    try:
        ob, nb = as_bytes(old), as_bytes(new)
    except Exception:
        return "已改动"
    note = "%d → %d 字节" % (len(ob), len(nb))
    try:
        ol = [x for x in ob.decode("utf-8").replace("\r\n", "\n").split("\n") if x.strip()]
        nl = [x for x in nb.decode("utf-8").replace("\r\n", "\n").split("\n") if x.strip()]
        if max(len(ol), len(nl)) > 200000:
            return note
        oc, nc = {}, {}
        for x in ol:
            oc[x] = oc.get(x, 0) + 1
        for x in nl:
            nc[x] = nc.get(x, 0) + 1
        add = sum(max(0, c - oc.get(k, 0)) for k, c in nc.items())
        rem = sum(max(0, c - nc.get(k, 0)) for k, c in oc.items())
        note += "，新增 %d 行 / 删除 %d 行" % (add, rem)
    except Exception:
        pass
    return note


# ------------------------------------------------------------------ 炸弹细分（铁炸弹 / 制导炸弹）
# 实测字段（扫 aces gamedata/weapons/bombguns/*.blk 477 份得出，不是猜的）：
#   bulletType      he_bomb / ke_bomb / heat_cluster_bomb / ''（集束弹在这里就写 heat_cluster_bomb）
#   guidanceType    '' / laser（激光） / optical（电视=optics） / sns（GPS/卫星）
#   guidance 块      laserSeeker / opticalSeeker / radarSeeker（有就是制导）
#   clusterMunition 集束弹（7 份）
#   isDepthCharge   深水炸弹（36 份；wtlib 按文件名把一部分归进「其他」，这里并回铁炸弹）
#   nuclearExplosionFx 核弹（5 份：cn_kb1_5kt / fr_an52_5kt_nt / su_rds4_5kt_nt / su_rn_28_nt / us_b61_5kt）
#   bombguns 目录里带 rocket 块 = 火箭助推炸弹（AASM/PGM/AGM-130 共 24 份）
BOMB_FLAG_CN = {"cluster": "集束弹", "rocket": "火箭助推", "nuke": "核弹", "depth": "深水炸弹"}


BOMB_FLAG_ORDER = ("cluster", "rocket", "nuke", "depth")


def _bomb_node(gun):
    """炸弹/制导炸弹的「真身」块：优先 bomb，其次 rocket（AASM/PGM 这类火箭助推炸弹）。"""
    b = W.first(gun, "bomb")
    if isinstance(b, dict):
        return b, "bomb"
    r = W.rocket_of(gun)
    if isinstance(r, dict):
        return r, "rocket"
    return None, ""


def _bomb_category(gun, rel, cat):
    """深水炸弹并入铁炸弹（wtlib 的 weapon_category 把它们归成 depth_charge/rocket/other）。

    注意：反潜深弹里有 5 条（bomb_de_375mm_erika 等）是 **rocket 节点** 不是 bomb 节点，
    按文件名会被归进「火箭」；这里按 isDepthCharge 字段统一并回炸弹。
    （2.61.0.65 起 wtlib 新增了 depth_charge 分类：舰船武器页/弹药卡片显示「深弹」，
      但玩家反馈过的「深水炸弹要能在炸弹目录里按深水炸弹筛出来」这条呈现方式不变，
      所以这里把 depth_charge 也并回 bomb。）
    """
    if cat in ("other", "rocket", "missile_agm", "depth_charge"):
        for node in (W.first(gun, "bomb"), W.rocket_of(gun)):
            if isinstance(node, dict) and bool(W.gv(node, "isDepthCharge")):
                return "bomb"
    return cat


def _bomb_class(gun, rel, cat):
    """炸弹条目 → (bombClass, bombFlags)。

    bombClass: "iron"（铁炸弹/自由落体）/ "guided"（制导炸弹）/ ""（不是炸弹）。
    判定沿用 wtlib.weapon_category 已算好的 cat（bomb ↔ guided_bomb），不另立一套标准；
    flags 只是「可选的更细标签」，不改变铁/制导的两分。
    """
    if cat not in ("bomb", "guided_bomb"):
        return "", []
    node, which = _bomb_node(gun)
    cls = "guided" if cat == "guided_bomb" else "iron"
    if node is None:
        return cls, []
    low = (rel or "").lower()
    flags = []
    bt = (W.gvt(node, "bulletType") or "").lower()
    if bt == "heat_cluster_bomb" or W.first(node, "clusterMunition") is not None:
        flags.append("cluster")
    if "/bombguns/" in low and isinstance(W.rocket_of(gun), dict):
        flags.append("rocket")
    if W.first(node, "nuclearExplosionFx") is not None:
        flags.append("nuke")
    if bool(W.gv(node, "isDepthCharge")) or bool(W.gv(W.rocket_of(gun) or {}, "isDepthCharge")):
        flags.append("depth")
    return cls, flags

# ---------------------------------------------------------------- R3b：从 store/misc.py 下沉的纯函数（不碰 Store 状态）
def _unwrap_blk(n):
    """把 blk 的「列表包一个 dict」解成 dict（如 EngineType0: [ {Main: [...] } ]）。

    blk 里每个节点的值都是列表：`{'EngineType0': [ {...} ]}`。W.first() 只解一层，
    遇到嵌套/多层包装（或调用方直接拿到列表）时 isinstance(x, dict) 会判 False，
    整段写入被跳过 —— 统一用这个解包，不是 dict 一律返回 None 让调用方 continue。
    """
    while isinstance(n, (list, tuple)) and len(n) == 1:
        n = n[0]
    return n if isinstance(n, dict) else None

def _blk_leaf_num(v):
    """取 blk 标量叶子的数值：兼容「值统一是 [Float]」的列表包装。

    已经是 dict / 多层列表 / p2 向量 / 字符串时返回 None（交给调用方继续递归），
    只有能确定是单个数值叶子才返回数字。
    """
    if isinstance(v, (list, tuple)):
        if len(v) != 1:
            return None
        v = v[0]
    if isinstance(v, (dict, list, tuple)):
        return None
    x = W.num_plain(v)
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return None
    return x

def _blk_plain(value):
    """blk 树 → JSON 形态（与 tools/build_dynamic_battle_ratings.py 的 plain() 一致）：
    单值取标量、同名多值取列表、Bool→bool、标量取 .value。"""
    if isinstance(value, dict):
        out = {}
        for name, vals in value.items():
            if isinstance(vals, (list, tuple)):
                out[str(name)] = (_blk_plain(vals[0]) if len(vals) == 1
                                  else [_blk_plain(v) for v in vals])
            else:
                out[str(name)] = _blk_plain(vals)
        return out
    if isinstance(value, Bool):          # Bool 是 int 子类：必须转成真正的 bool，否则 JSON 会写成 1/0
        return bool(value)
    if isinstance(value, bool):
        return value
    if isinstance(value, tuple):
        return [_blk_plain(v) for v in value]
    return getattr(value, "value", value)

def _blk_text(value):
    v = getattr(value, "value", value)
    return "" if v is None else str(v)

def _same_blk(a, b):
    return str(a or "").replace("\\", "/").rstrip("/").lower() == \
           str(b or "").replace("\\", "/").rstrip("/").lower()

# ---------------------------------------------------------------- task-16：带 schema 校验的字段写入
def _schema_fid(name):
    """blk 字段名 → schema FIELD.id（按 path 末段唯一匹配；找不到返回 None）。"""
    return _schema.field_id_for_name(str(name))


def _schema_check(value, name):
    if value is None:
        raise ValueError("字段 %s 不能为空（收到 None）；若要保持原值，请勿提交该字段" % (name,))
    fid = _schema_fid(name)
    if not fid:
        return value                      # 未声明：放行（不能给现有调用加隐形白名单）
    v, err, cl = _schema.check_field(fid, value)
    if err:
        raise ValueError(err)
    if cl:
        _schema.RECORD.append(cl)
    return v


def _set_float_checked(parent, name, value):
    return W.set_float(parent, name, _schema_check(value, name))


def _set_int_checked(parent, name, value):
    return W.set_int(parent, name, _schema_check(value, name))


def _set_str_checked(parent, name, value):
    return W.set_str(parent, name, _schema_check(value, name))


def _set_bool_checked(parent, name, value):
    return W.set_bool(parent, name, _schema_check(value, name))
