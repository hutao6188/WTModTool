# -*- coding: utf-8 -*-
"""app/core/text.py —— 编码 / 文本 / 格式化（i18n 表、_fmt、原子写文本）。

由 tools 从 app/core.py 机械拆分（R3a），函数体逐字符未改；
不要手改本文件的 import 关系（见 app/core/__init__.py 的 re-export 顺序）。
"""
import sys, os, re, json, time, threading, traceback, subprocess, gzip, shutil, hashlib, copy, struct, math
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, unquote, parse_qs
from pathlib import Path
from .paths import (Name, W, PROGRAM_DIR)

def _normalize_elec_entry(e):
    """把深拷贝来的真实 modification 条目规整成「免费开关型」：
    删前置/联动/教程任务字段、经济字段清零、tier 压到 1（最底层免费层）。
    注意：很多老车的条目是空 DictSection（连 tier/value 都没有），游戏会当「无效改装件」
    显示但装配不了——所以这里无条件补字段（set_* 新建叶子是允许的）。"""
    if e is None:
        e = W.DictSection()   # 源条目/模板取不到时兜底成空块，避免 in 报 NoneType
    for k in ("reqModification", "prevModification", "weaponUpgrade1", "weaponUpgrade2", "weaponUpgrade3",
              "tutorialMission"):
        if Name.of(k) in e:
            del e[Name.of(k)]
    for k in ("value", "costGold", "openCostGold", "reqExp"):
        W.set_int(e, k, 0)
    W.set_int(e, "tier", 1)
    W.set_float(e, "repairCostCoef", 0.0)
    return e


def _normalize_ammo_mod_entry(e, fallback_max=None):
    """把深拷贝来的「弹种改装」条目规整成免费、无前置（方案 A：删 reqModification）。

    和电子设备的 _normalize_elec_entry 同一套思路，但弹种条目要保留
    ammoCount / maxCount / bulletsIconParam / validIfBought 这些「备弹与图标」字段：
      · 删 reqModification / prevModification / 升级链 / 教程任务（否则前置的
        *_ammo_pack 在本车不存在 = 游戏里锁定或不可用）；
      · 经济字段清零、tier 压到 0（免费层）；
      · ammoCount 缺省 1、maxCount 缺省用同车已有弹种（fallback_max）。
    """
    if e is None:
        e = W.DictSection()
    for k in ("reqModification", "prevModification", "weaponUpgrade1", "weaponUpgrade2",
              "weaponUpgrade3", "tutorialMission"):
        if Name.of(k) in e:
            del e[Name.of(k)]
    for k in ("value", "costGold", "openCostGold", "reqExp"):
        if Name.of(k) in e:
            W.set_int(e, k, 0)
    W.set_int(e, "tier", 0)
    if W.gv(e, "ammoCount") is None:
        W.set_int(e, "ammoCount", 1)
    if W.gv(e, "maxCount") is None:
        W.set_int(e, "maxCount", int(fallback_max or 0))
    if Name.of("validIfBought") in e:
        W.set_int(e, "validIfBought", 1)
    return e


def _fmt(x):
    """数值友好显示（整数不带小数点）。"""
    try:
        f = float(x)
        return str(int(f)) if abs(f - int(f)) < 1e-9 else ("%.4g" % f)
    except Exception:
        return str(x)


def _common_prefix_len(a, b):
    n = 0
    for x, y in zip(str(a), str(b)):
        if x != y:
            break
        n += 1
    return n


def _read_text_file(path):
    """读文本并保留 BOM / 换行风格，供打补丁后原样写回。"""
    raw = Path(path).read_bytes()
    bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw[3:].decode("utf-8") if bom else raw.decode("utf-8")
    return text, bom, ("\r\n" if "\r\n" in text else "\n")


def _write_bytes_atomic(path, data):
    path = Path(path)
    tmp = path.with_name(path.name + ".wt-tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)
    return path


def _write_text_atomic(path, text, bom=False, newline="\n"):
    text = text.replace("\r\n", "\n")
    if newline == "\r\n":
        text = text.replace("\n", "\r\n")
    data = text.encode("utf-8")
    if bom:
        data = b"\xef\xbb\xbf" + data
    return _write_bytes_atomic(path, data)

# ---------------------------------------------------------------- R3b：从 store/misc.py 下沉的纯函数（不碰 Store 状态）
def _ci_key(d, name):
    """在 dict 里按大小写不敏感找已有 key（返回原始大小写的 key），没有返回 None。"""
    if not isinstance(d, dict) or not name:
        return None
    low = str(name).lower()
    for k in d.keys():
        if str(k).lower() == low:
            return str(k)
    return None

def _ci_merge(d, keep):
    """把 d 里与 keep 仅大小写不同的重复 key 合并进 keep（保留 keep 原始大小写）。

    * 值都是 dict（catalog units / profile modifications）→ 浅合并子 dict；
      modules/owned/enabled 列表做并集，research 取较大值。
    返回被删掉的重复 key 列表。
    """
    if not isinstance(d, dict) or not keep:
        return []
    low = str(keep).lower()
    dups = [str(k) for k in d.keys() if str(k).lower() == low and str(k) != keep]
    if not dups:
        return []
    target = dict(d.get(keep) or {}) if not isinstance(d.get(keep), dict) else d[keep]
    d[keep] = target
    for dup in dups:
        src = d.get(dup)
        del d[dup]
        if not isinstance(src, dict):
            continue
        for k2, v2 in src.items():
            kk = str(k2)
            cur = target.get(kk)
            if cur is None:
                target[kk] = v2
            elif isinstance(cur, dict) and isinstance(v2, dict):
                for k3, v3 in v2.items():
                    if str(k3) not in cur:
                        cur[k3] = v3
            elif isinstance(cur, list) and isinstance(v2, list):
                for item in v2:
                    if item not in cur:
                        cur.append(item)
    return dups


# ============================================================================
# fix340（修复建议 1.1）：统一参数术语表加载/校验（唯一数据源 data/field-glossary.json）。
# 放这里而不是新开 app 模块：check_arch 把新 app 模块的同层 import 算未登记横向边；
# handlers_get 已经 import app.core（PROGRAM_DIR/Path），加函数不新增架构边。
# ============================================================================
GLOSSARY_FILE = Path(PROGRAM_DIR) / "data" / "field-glossary.json"
DOMAINS = ("firepower", "armor", "power", "avionics", "loadout", "economy")
TIERS = ("basic", "advanced")
REQUIRED = ("id", "cn", "unit", "desc", "example", "tier", "domain", "range")


def validate_glossary(doc):
    """返回错误列表（空 = 合法）。规则：域/层级枚举、必填字段、id+域唯一、range 为 null/[min,max]。"""
    errs = []
    if not isinstance(doc, dict):
        return ["根必须是对象"]
    doms = doc.get("domains")
    if not isinstance(doms, list) or not doms:
        errs.append("domains 必须是非空数组")
    else:
        seen_d = set()
        for d in doms:
            if not isinstance(d, dict) or not d.get("id") or not d.get("cn"):
                errs.append("domains 项缺 id/cn: %r" % (d,))
                continue
            if d["id"] not in DOMAINS:
                errs.append("未知 domain: %r" % (d["id"],))
            if d["id"] in seen_d:
                errs.append("重复 domain: %r" % (d["id"],))
            seen_d.add(d["id"])
    entries = doc.get("entries")
    if not isinstance(entries, list) or not entries:
        errs.append("entries 必须是非空数组")
        return errs
    seen = set()
    for i, e in enumerate(entries):
        if not isinstance(e, dict):
            errs.append("entries[%d] 不是对象" % i)
            continue
        for k in REQUIRED:
            if k not in e:
                errs.append("entries[%d] 缺字段 %s" % (i, k))
        _id, _dom = str(e.get("id") or ""), str(e.get("domain") or "")
        if not _id.strip():
            errs.append("entries[%d] id 为空" % i)
        if not str(e.get("cn") or "").strip():
            errs.append("entries[%d] cn 为空" % i)
        if _dom not in DOMAINS:
            errs.append("entries[%d] 未知 domain: %r" % (i, _dom))
        if e.get("tier") not in TIERS:
            errs.append("entries[%d] tier 必须是 basic/advanced: %r" % (i, e.get("tier")))
        rg = e.get("range")
        if rg is not None:
            if not (isinstance(rg, list) and len(rg) == 2 and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in rg)):
                errs.append("entries[%d] range 必须是 null 或 [min,max]" % i)
        key = _dom + ":" + _id.lower()
        if key in seen:
            errs.append("entries[%d] 重复 id（同域）: %s" % (i, key))
        seen.add(key)
    return errs


def load_glossary():
    """读取并校验；失败返回空表 + error（接口仍 200 ok:false 不算致命）。"""
    try:
        doc = json.loads(GLOSSARY_FILE.read_text(encoding="utf-8"))
    except Exception as e:
        return {"version": 0, "domains": [], "entries": [], "error": "读取术语表失败：%r" % (e,)}
    errs = validate_glossary(doc)
    if errs:
        return {"version": int(doc.get("version") or 0), "domains": doc.get("domains") or [],
                "entries": doc.get("entries") or [], "error": "术语表校验失败：" + "；".join(errs[:6])}
    return doc


def find_entries(doc, ident, domain=None):
    """按 id/别名查词条（同 id 可在不同域出现，domain 可限定）。"""
    ident = str(ident or "").strip().lower()
    out = []
    for e in doc.get("entries") or []:
        if domain and e.get("domain") != domain:
            continue
        ids = [str(e.get("id") or "").lower()] + [str(a).lower() for a in (e.get("aliases") or [])]
        if ident in ids:
            out.append(e)
    return out
