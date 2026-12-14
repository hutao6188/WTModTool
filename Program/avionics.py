# -*- coding: utf-8 -*-
"""飞机航电注入 —— 火控计算机（CCIP/CCRP 布尔）+ RWR 雷达告警 + 雷达。

实测定位（dump f_4e_event / nt_f_4e / f_16c_block_52_aesa / mig_29smt_9_19）：
  * 火控计算机（弹道计算机）= 顶层布尔，无独立块：
      haveCCIPForGun / haveCCIPForBombs / haveCCIPForRocket
      haveCCRPForBombs / haveCCRPForGun / gyroSight / laserDesignator
      （实测 f_16c_block_50 全 true；旧版漏了 laserDesignator，且误塞了
      havePointOfInterestDesignator / hasAimingPointsMemory / isBwOpticSight / ilsLCOSS）
  * RWR = 顶层 `rwrIndicator:t = "<型号名>"` + sensors 块里一条 `sensor { blk = <rwr blk> }`。
      RWR sensor 条目实测**只有 blk**（无 dmPart，全库 453 条一致）。
  * 雷达 = sensors 块里一条 `sensor { blk = <radar blk>, dmPart = "radar_dm" }`，
      其中 dmPart 指向 DamageParts 里的一个部件（f-4e/f-16c 放 `dural5/radar_dm`，
      mig-29 放 `dural5/radar1_dm`）。该部件只是 `{ hp:r = 35 }`（天线损伤模型）。
  * sensors 块的顶层键只有 `sensor`（重名列表）；现代机另带 `sensorsMode`（不动它）。

 传感器类型来自 gamedata/sensors/*.blk 顶层 `type` 字段（实测分布）：
      radar 453 / rwr 103 / mlws 29 / lws 20 / sonar 9 / lds 3。
 雷达子类型（相控阵/倒卡/脉冲多普勒/机械扫描）blk 里**没有显式字段**——WT 不存天线体制，
 由 `name` 字段（如 "Thales RBE2 AESA" 直接写明 AESA）+ 雷达型号常识标注得到；
 内容侧可用 transivers 子键辅助验证（mprf/hprf/lprf=脉冲多普勒体制，pulse/mti=经典脉冲体制）。

血泪规则：注入一律 copy.deepcopy 真实源块，只加/删块，不破坏其它结构；标量叶子
（布尔 rwrIndicator）用 set_bool/set_str 原地写。
"""
import copy

from blk.types import Name

import wtlib as W

SENSOR_DIR = "gamedata/sensors/"
F4E_UNIT = "f_4e_event"

# 弹道计算机 = 顶层布尔（实测：没有 ballisticComputer/computer 块）。
# 与 devices.BALLISTIC_FLAGS 完全一致：haveCCIPFor* + haveCCRPFor* + gyroSight + laserDesignator。
# 旧版还塞了 havePointOfInterestDesignator / hasAimingPointsMemory / isBwOpticSight / ilsLCOSS
# （那些不是弹道计算机），且漏了 laserDesignator —— 用户实测反馈的写入方式错误。
BALLISTIC_FLAGS = ("haveCCIPForGun", "haveCCIPForBombs", "haveCCIPForRocket",
                   "haveCCRPForBombs", "haveCCRPForGun", "gyroSight", "laserDesignator")

# ------------------------------------------------------------------ 雷达子类型
RADAR_CATEGORY_ORDER = ("aesa", "pesa", "pulse_doppler", "cassegrain", "mech", "other")
RADAR_CATEGORY_CN = {
    "aesa":          "相控阵 AESA（主动相控阵）",
    "pesa":          "相控阵 PESA（被动相控阵）",
    "pulse_doppler": "脉冲多普勒（机械扫描）",
    "cassegrain":    "倒置卡塞格伦（倒卡，苏系）",
    "mech":          "机械扫描（早期脉冲）",
    "other":         "其它 / 未标注",
}

# 雷达型号常识标注（stem → 子类型）。依据：型号名 + name 字段（WT blk 不存天线体制）。
# 只覆盖「飞机机载雷达」，SAM/舰载/自行防空雷达不在此表（落到 other，且不进入注入下拉）。
_RADAR_STEM_CAT = {
    # —— AESA 主动相控阵 ——
    "fr_thales_rbe2": "aesa",                # Thales RBE2 AESA（name 直接写 AESA）
    "uk_captor_ecrs_1_pirate": "aesa",       # CAPTOR-E
    "uk_captor_ecrs_2_pirate": "aesa",
    "us_an_apg_79": "aesa",                  # AN/APG-79
    "us_an_apg_83": "aesa",                  # AN/APG-83 SABR
    "il_el_m_2052": "aesa",                  # EL/M-2052
    "jp_j_apg_1": "aesa",                    # J/APG-1（F-2）
    "jp_j_apg_2": "aesa",                    # J/APG-2
    "cn_klj_7": "aesa", "cn_klj_10a": "aesa", "cn_klj_j16": "aesa",
    "cn_jl_7a": "aesa", "cn_jl_10a": "aesa", "cn_jl_10ag": "aesa",
    # —— PESA 被动相控阵 ——
    "su_n_011m": "pesa", "su_n_011r": "pesa",   # N011M/N011R Bars
    "su_n_035e": "pesa",                        # N035 Irbis-E
    # —— 倒置卡塞格伦（倒卡，苏系为主） ——
    "su_n_019": "cassegrain", "su_n_019e": "cassegrain", "su_n_019me": "cassegrain",
    "su_n_001": "cassegrain", "su_n_001k": "cassegrain",
    "su_n_001ve": "cassegrain", "su_n_001vep": "cassegrain",
    "su_n_010": "cassegrain", "su_n_010a": "cassegrain",
    "su_n_010m": "cassegrain", "su_n_010m_ols_ue": "cassegrain",
    "su_n_025": "cassegrain",
    "su_sapphire_21": "cassegrain", "su_sapphire_23": "cassegrain",
    "su_sapphire_23e": "cassegrain", "su_sapphire_23ml": "cassegrain",
    "su_sapphire_23mla": "cassegrain", "su_sapphire_23mla_2": "cassegrain",
    "su_sapphire_25": "cassegrain", "su_rp_26m": "cassegrain",
    "su_kopio": "cassegrain", "su_kopio_25": "cassegrain",     # Kopyo（N019 系）
    "fr_cyrano": "cassegrain", "fr_cyrano_ii": "cassegrain",
    "fr_cyrano_iv": "cassegrain", "fr_cyrano_ivmr": "cassegrain",
    "fr_aida_2": "cassegrain", "fr_agave": "cassegrain",
    # —— 脉冲多普勒（机械扫描平面阵） ——
    "us_an_apg_63": "pulse_doppler", "us_an_apg_63_baz": "pulse_doppler",
    "us_an_apg_63_psp": "pulse_doppler", "us_an_apg_63_v_1": "pulse_doppler",
    "us_an_apg_63_v_3": "pulse_doppler",
    "us_an_apg_65": "pulse_doppler", "us_an_apg_65gy": "pulse_doppler",
    "us_an_apg_65q": "pulse_doppler",
    "us_an_apg_66": "pulse_doppler", "us_an_apg_66_v_1": "pulse_doppler",
    "us_an_apg_66_v_2": "pulse_doppler", "us_an_apg_66_v_2_hms": "pulse_doppler",
    "us_an_apg_66_v_3": "pulse_doppler", "us_an_apg_66_v_3_hms": "pulse_doppler",
    "us_an_apg_66h": "pulse_doppler", "us_an_apg_66s": "pulse_doppler",
    "us_an_apg_67": "pulse_doppler",
    "us_an_apg_68": "pulse_doppler", "us_an_apg_68_v_5": "pulse_doppler",
    "us_an_apg_68_v_7": "pulse_doppler", "us_an_apg_68_v_9": "pulse_doppler",
    "us_an_apg_69": "pulse_doppler",
    "us_an_apg_70": "pulse_doppler", "us_an_apg_70i": "pulse_doppler",
    "us_an_apg_73": "pulse_doppler", "us_an_apg_73_hms": "pulse_doppler",
    "us_an_apg_71": "pulse_doppler", "us_an_awg_9": "pulse_doppler",
    "us_an_awg_9_tiseo": "pulse_doppler",
    # 毫米波火控雷达（AH-64D 长弓）→ 多普勒 MTI，不是「早期脉冲」
    "us_an_apg_78": "pulse_doppler", "us_an_apg_78_v6": "pulse_doppler",
    # 海喷系列机载/舰载搜索雷达 → 多普勒 MTI，不是「早期脉冲」
    "uk_seaspray_7000e": "pulse_doppler", "uk_seaspray_7400e": "pulse_doppler",
    "us_an_apq_120": "pulse_doppler", "us_an_apq_159": "pulse_doppler",
    "us_an_apq_159_hms": "pulse_doppler", "us_an_apq_159_v": "pulse_doppler",
    "us_an_apq_169": "pulse_doppler",
    "uk_marconi_ai_mk24_stage_2g": "pulse_doppler",   # AI.24 Foxhunter
    "uk_marconi_ai_mk24_stage_3g": "pulse_doppler",
    "uk_marconi_ai_mk24w": "pulse_doppler", "uk_marconi_ai_mk24z": "pulse_doppler",
    "uk_ferranti_blue_fox": "pulse_doppler", "uk_ferranti_blue_vixen": "pulse_doppler",
    "uk_captor_m": "pulse_doppler", "uk_captor_m_pirate": "pulse_doppler",
    "fr_thales_rdy": "pulse_doppler", "fr_thales_rdy_2": "pulse_doppler",
    "fr_thomson-csf_rdi": "pulse_doppler", "fr_thomson-csf_rdm": "pulse_doppler",
    "it_grifo_346": "pulse_doppler",
    "jp_an_apg_66j": "pulse_doppler",
    "il_el_m_2001b": "pulse_doppler", "il_el_m_2032": "pulse_doppler",
    # —— 机械扫描（早期，非多普勒脉冲体制） ——
    "us_an_apg_26": "mech", "us_an_apg_30": "mech", "us_an_apg_30a": "mech",
    "us_an_apg_33": "mech", "us_an_apg_37": "mech", "us_an_apg_501": "mech",
    "us_an_apg_59": "mech", "us_an_apg_59_f_4j": "mech", "us_an_apg_59u": "mech",
    "us_an_apg_60": "mech", "us_an_apg_61": "mech",
    "us_an_apq_50": "mech", "us_an_apq_51": "mech", "us_an_apq_65": "mech",
    "us_an_apq_72": "mech", "us_an_apq_94": "mech", "us_an_apq_100": "mech",
    "us_an_apq_104": "mech", "us_an_apq_113": "mech",
    "us_an_aps_19": "mech", "us_an_aps_21": "mech", "us_an_aps_31": "mech",
    "us_an_aps_4": "mech", "us_an_aps_6": "mech", "us_an_aps_67": "mech",
    "us_an_asg_14": "mech", "us_an_asg_19": "mech",
    "us_nasarr": "mech", "us_mg_10": "mech", "us_ma_1": "mech", "us_md_1a": "mech",
    "uk_ai": "mech", "uk_ai_mk18": "mech", "uk_ai_mk_4": "mech",
    "de_fug_200": "mech", "de_fug_202": "mech", "de_fug_220": "mech",
    "uk_ari_5390": "mech", "uk_ari_5820": "mech", "uk_ari_5857": "mech",
    "fr_dr_vc_1a": "mech", "fr_rodeo_2": "mech",
}

# 内容侧辅助：transivers 子键含这些 = 脉冲多普勒体制；含 pulse/mti = 经典脉冲体制。
_DOPPLER_TR = ("mprf", "hprf", "lprf")
_PULSE_TR = ("pulse", "mti")


def radar_category(stem, name=""):
    """雷达子类型：先查常识表，再按 name/stem 关键字，最后按 transivers 内容猜。"""
    s = str(stem).lower()
    n = (str(name) or "").lower()
    cat = _RADAR_STEM_CAT.get(s)
    if cat:
        return cat
    if "aesa" in n or "aesa" in s:
        return "aesa"
    if "pesa" in n or "pesa" in s or "phased" in s:
        return "pesa"
    if "cassegrain" in n or "cassegrain" in s or "inverse" in s:
        return "cassegrain"
    return None            # 让调用方用 transivers 内容兜底


def radar_category_by_content(tree, default="other"):
    """transivers 子键内容 → 子类型兜底（不查常识表）。"""
    tr = W.first(tree, "transivers")
    keys = [str(k).lower() for k in tr.keys()] if isinstance(tr, dict) else []
    if any(k.startswith(_DOPPLER_TR) or k in _DOPPLER_TR for k in keys):
        return "pulse_doppler"
    if any(k in _PULSE_TR for k in keys):
        return "mech"
    return default


def is_eo_tracker(tree, stem="", name=""):
    """光电/自动跟踪器：游戏里 type=radar，但实为光电跟踪（不是雷达）。

    判定靠命名（实测 ir_tracker/tv_tracker/optic_tracker/auto_target_tracker 均带
    「tracker」，SAM 电视红外跟踪带 tv_ir_track）。注意：不能用 transivers==['track'] 判——
    大量火控/跟踪**雷达**（us_an_spg_51 / su_9s35 / us_an_mpq_53 等）也只有一个 track 收发器。"""
    s = (stem or "").lower()
    n = (name or "").lower()
    if "tracker" in s or "tracker" in n:
        return True
    if ("tv" in s and "track" in s) or ("ir" in s and "track" in s):
        return True
    return False


def is_esm_sensor(tree):
    """被动电子侦察（ESM/电子支援）：游戏里同样写 `type=radar`，但不是雷达，不能当雷达注入。

    判定（P0-4，实测 2.62 全库 23 个命中）：
      * 任一收发通道 `targetSignatureType = radarIntercept`（= 只收雷达信号），或
      * 所有通道**显式** `active=false` + 只有 `receiver`、没有 `transmitter`（纯接收机）。
    样本：`us_an_apg_81_esm`（F-35 的 ESM，与 APG-81 雷达同名不同文件）、`su_spo_150_esm`、
    `cn_rwr_esm`、`fr_as37_*_esm`、`su_kh_31p/58_*_esm`（反辐射导引头）、`us_harm_*_esm`。
    注意：光电跟踪器（`*_tracker*`）也满足第二条，但 build_meta 里先被 is_eo_tracker 接走；
    实测 459 个 type=radar 里第二条只命中那 7 个 tracker，不会误伤真雷达。
    """
    tr = W.first(tree, "transivers")
    if not isinstance(tr, dict):
        return False
    active_seen = False
    passive_seen = False
    active_some = False
    receiver_seen = False
    transmitter_seen = False
    for k in tr.keys():
        ch = W.first(tr, k)
        if not isinstance(ch, dict):
            continue
        ts = (W.gvt(ch, "targetSignatureType") or "").lower()
        if "radarintercept" in ts:
            return True
        a = W.gv(ch, "active")
        if a is not None:
            active_seen = True
            if bool(getattr(a, "value", a)):
                active_some = True
            else:
                passive_seen = True
        if isinstance(W.first(ch, "receiver"), dict):
            receiver_seen = True
        if isinstance(W.first(ch, "transmitter"), dict):
            transmitter_seen = True
    return (active_seen and passive_seen and not active_some
            and receiver_seen and not transmitter_seen)


# ------------------------------------------------------------------ 传感器目录（惰性，server 端缓存）
def build_meta(aces):
    """扫 gamedata/sensors/*.blk → {stem_lower: {"stem","type","name","band"}}。

    游戏里 `type=radar` 有两种名不副实的传感器，这里都重映射掉，避免出现在雷达注入下拉里：
      * 光电/自动跟踪器（ir_tracker/tv_tracker/auto_target_tracker…）→ `eo_tracker`
      * 被动电子侦察（*_esm，仅有接收机 / radarIntercept）→ `esm`（P0-4）
    """
    meta = {}
    for p in aces.paths():
        low = p.lower()
        if not (low.startswith(SENSOR_DIR) and low.endswith(".blk")):
            continue
        stem = p.rsplit("/", 1)[-1][:-4]
        try:
            t = aces.load(p)
        except Exception:
            continue
        ty = (W.gvt(t, "type") or "").lower()
        name = W.gvt(t, "name") or ""
        if ty == "radar" and is_eo_tracker(t, stem, name):
            ty = "eo_tracker"
        elif ty == "radar" and is_esm_sensor(t):
            ty = "esm"
        meta[stem.lower()] = {
            "stem": stem, "type": ty,
            "name": name, "band": W.num_plain(W.gv(t, "band")),
            "tree": t,
        }
    return meta


def _stem_of(blk):
    return (str(blk or "").replace("\\", "/").rsplit("/", 1)[-1])[:-4] if blk else ""


def air_radar_stems(aces):
    """飞机/直升机实际用到的 radar/rwr 传感器 stem 集合（作为注入下拉的候选）。"""
    stems = set()
    for p in aces.paths():
        low = p.lower()
        if not (low.startswith("gamedata/flightmodels/") and low.endswith(".blk")
                and low.count("/") == 2):
            continue
        try:
            t = aces.load(p)
        except Exception:
            continue
        sens = W.first(t, "sensors")
        if not isinstance(sens, dict):
            continue
        for s in W.all_of(sens, "sensor"):
            if not isinstance(s, dict):
                continue
            stems.add(_stem_of(W.gvt(s, "blk")).lower())
    return stems


def radar_catalog(meta, air):
    """飞机机载雷达 → 按子类型分组（给注入下拉）。"""
    by_cat = {}
    for stem, m in meta.items():
        # 放开同类限制：列出全部机载/地面雷达 sensor（跨代/跨机型可选）
        if m["type"] != "radar":
            continue
        cat = radar_category(m["stem"], m["name"]) or \
            radar_category_by_content(m["tree"], "other")
        by_cat.setdefault(cat, []).append(m)
    groups = []
    for cat in RADAR_CATEGORY_ORDER:
        items = by_cat.get(cat)
        if not items:
            continue
        items.sort(key=lambda m: m["stem"].lower())
        groups.append({
            "id": cat, "cn": RADAR_CATEGORY_CN[cat], "count": len(items),
            "items": [{"stem": m["stem"], "name": m["name"] or m["stem"],
                       "blk": SENSOR_DIR + m["stem"] + ".blk"} for m in items],
        })
    return groups


def rwr_catalog(meta, air):
    """飞机 RWR → 型号列表（给注入下拉）。"""
    items = []
    for stem, m in meta.items():
        if m["type"] == "rwr" and stem in air:
            items.append(m)
    items.sort(key=lambda m: m["stem"].lower())
    return [{"stem": m["stem"], "name": m["name"] or m["stem"],
             "blk": SENSOR_DIR + m["stem"] + ".blk"} for m in items]


# ------------------------------------------------------------------ 读取当前航电状态
def _sensor_entries(tree):
    sens = W.first(tree, "sensors")
    return W.all_of(sens, "sensor") if isinstance(sens, dict) else []


def _entries_of_type(tree, meta, want):
    out = []
    for s in _sensor_entries(tree):
        if not isinstance(s, dict):
            continue
        stem = _stem_of(W.gvt(s, "blk")).lower()
        if meta.get(stem, {}).get("type") == want:
            out.append(s)
    return out


def current_radar(tree, meta):
    """当前雷达 sensor 条目（可能有多个，取第一个）+ 其信息。"""
    for s in _entries_of_type(tree, meta, "radar"):
        stem = _stem_of(W.gvt(s, "blk")).lower()
        m = meta.get(stem, {})
        cat = radar_category(m.get("stem"), m.get("name")) or \
            radar_category_by_content(m.get("tree"), "other")
        return {
            "stem": m.get("stem") or stem, "name": m.get("name") or stem,
            "blk": W.gvt(s, "blk"), "dmPart": W.gvt(s, "dmPart"),
            "category": cat, "categoryCn": RADAR_CATEGORY_CN.get(cat, cat),
        }
    return None


def current_rwr(tree, meta):
    for s in _entries_of_type(tree, meta, "rwr"):
        stem = _stem_of(W.gvt(s, "blk")).lower()
        m = meta.get(stem, {})
        out = {"stem": m.get("stem") or stem, "name": m.get("name") or stem,
               "blk": W.gvt(s, "blk")}
        t = m.get("tree")
        if isinstance(t, dict):
            out["range"] = W.num_plain(W.gv(t, "range"))
            out["trackedTargetsMax"] = W.num_plain(W.gv(t, "trackedTargetsMax"))
        return out
    return None


def current_eo_tracker(tree, meta):
    """当前光电/自动跟踪器 sensor 条目（type=eo_tracker，取第一个）。无则 None。"""
    for s in _entries_of_type(tree, meta, "eo_tracker"):
        stem = _stem_of(W.gvt(s, "blk")).lower()
        m = meta.get(stem, {})
        return {"stem": m.get("stem") or stem, "name": m.get("name") or stem,
                "blk": W.gvt(s, "blk"), "dmPart": W.gvt(s, "dmPart")}
    return None


def fire_control_flags(tree):
    on = [f for f in BALLISTIC_FLAGS if W.first(tree, f) is not None]
    return {f: (f in on) for f in BALLISTIC_FLAGS}


def report(tree, meta):
    fc = fire_control_flags(tree)
    radar = current_radar(tree, meta)
    rwr = current_rwr(tree, meta)
    eot = current_eo_tracker(tree, meta)
    return {
        "fireControl": {"equipped": any(fc.values()), "flags": fc,
                        "count": sum(1 for v in fc.values() if v)},
        "radar": radar,
        "eoTracker": eot,
        "rwr": {"equipped": rwr is not None or W.gvt(tree, "rwrIndicator") is not None,
                "current": rwr, "rwrIndicator": W.gvt(tree, "rwrIndicator")},
    }


# ------------------------------------------------------------------ 源块（f-4e 真实节点，深拷贝素材）
def source_pieces(aces):
    f4 = aces.load(aces.resolve("gamedata/flightmodels/" + F4E_UNIT + ".blk"))
    sens = W.first(f4, "sensors")
    radar_entry = rwr_entry = None
    for s in W.all_of(sens, "sensor"):
        if not isinstance(s, dict):
            continue
        stem = _stem_of(W.gvt(s, "blk")).lower()
        if radar_entry is None and stem == "us_an_apq_120":
            radar_entry = s
        elif rwr_entry is None and stem == "us_an_alr_46_v3":
            rwr_entry = s
    dmg = W.first(f4, "DamageParts")
    radar_dm_part = None
    if isinstance(dmg, dict):
        for gk in dmg.keys():
            g = W.first(dmg, gk)
            if not isinstance(g, dict):
                continue
            for pk in g.keys():
                if str(pk).lower() in ("radar_dm", "radar1_dm", "radar2_dm"):
                    radar_dm_part = (gk, pk, g)
                    break
            if radar_dm_part:
                break
    return {"sensors": sens, "radar_entry": radar_entry, "rwr_entry": rwr_entry,
            "radar_dm_part": radar_dm_part}


# ------------------------------------------------------------------ 注入 / 删除
def _ensure_sensors(tree, src):
    sens = W.first(tree, "sensors")
    if isinstance(sens, dict):
        return sens
    # 血泪规则：新建块必须 deepcopy 真实块。f-4e 的 sensors 块里自带 sensor 列表，
    # 复制后把 sensor 列表清成要注入的那一条，保持块非空、结构真实。
    if not isinstance(src, dict) or not isinstance(W.first(src, "sensors"), dict):
        raise KeyError("没有 sensors 源块可复制")
    node = copy.deepcopy(W.first(src, "sensors"))
    node[Name.of("sensor")] = []
    tree[Name.of("sensors")] = [node]
    return node


def _append_sensor(tree, src, entry):
    sens = _ensure_sensors(tree, src)
    cur = list(sens.get(Name.of("sensor")) or [])
    sens[Name.of("sensor")] = cur + [entry]


def _remove_sensors_of_type(tree, meta, want, only_blk=None, max_count=None):
    """删掉 type==want 的传感器；**不再无脑全删**。

    * only_blk 给定：只删 blk 完全相同的（换型时精确替换旧雷达）；
    * max_count 给定：最多删前 N 个（一架机有两部雷达时只换其中一部，保留另一部）；
    * 都不给：兼容旧行为（删全部同类型）。
    """
    sens = W.first(tree, "sensors")
    if not isinstance(sens, dict):
        return 0
    cur = list(sens.get(Name.of("sensor")) or [])
    keep = []
    removed = 0
    want_blk = str(only_blk or "").replace("\\", "/").lower()
    for s in cur:
        blk = str(W.gvt(s, "blk") if isinstance(s, dict) else "").replace("\\", "/")
        stem = _stem_of(blk).lower()
        hit = isinstance(s, dict) and meta.get(stem, {}).get("type") == want
        if hit and want_blk:
            hit = blk.lower() == want_blk
        if hit and max_count is not None and removed >= int(max_count):
            hit = False
        if hit:
            removed += 1
        else:
            keep.append(s)
    if removed:
        sens[Name.of("sensor")] = keep
    return removed


def _ensure_radar_dm(tree, src):
    """确保 DamageParts 里有一个 radar_dm 部件（供 sensor dmPart 引用）。
    返回 (dmPart名, 是否新建)。已有雷达部件则沿用其名；没有则 deepcopy f-4e 的 radar_dm
    部件塞进一个已存在的组（优先 dural5/dural）。"""
    dmg = W.first(tree, "DamageParts")
    if not isinstance(dmg, dict):
        return None, False
    # 已有雷达部件 → 沿用
    for gk in dmg.keys():
        g = W.first(dmg, gk)
        if not isinstance(g, dict):
            continue
        for pk in g.keys():
            if str(pk).lower() in ("radar_dm", "radar1_dm", "radar2_dm"):
                return str(pk), False
    # 没有 → deepcopy 源部件
    if not src or not src.get("radar_dm_part"):
        return None, False
    gk, pk, gsrc = src["radar_dm_part"]
    part = copy.deepcopy(W.first(gsrc, pk))
    if not isinstance(part, dict):
        return None, False
    # 挑一个组：优先 dural5 / dural，否则第一个组
    groups = [str(k) for k in dmg.keys() if isinstance(W.first(dmg, k), dict)]
    target = next((g for g in ("dural5", "dural") if g in groups), groups[0] if groups else None)
    if target is None:
        return None, False
    gnode = W.first(dmg, target)
    gnode[Name.of(pk)] = [part]
    return str(pk), True


def _rm_radar_dm(tree):
    """只删**已无传感器引用**的雷达部件（避免删掉另一部雷达还引用的 radar_dm）。"""
    dmg = W.first(tree, "DamageParts")
    if not isinstance(dmg, dict):
        return 0
    used = set()
    sens = W.first(tree, "sensors")
    for s in (W.all_of(sens, "sensor") or []):
        if isinstance(s, dict):
            for d in (W.all_of(s, "dmPart") or []):
                used.add(str(W.gv(s, "dmPart")))
            dv = W.gv(s, "dmPart")
            if isinstance(dv, str):
                used.add(dv)
    removed = 0
    for gk in dmg.keys():
        g = W.first(dmg, gk)
        if not isinstance(g, dict):
            continue
        for pk in list(g.keys()):
            name = str(pk).lower()
            if name in ("radar_dm", "radar1_dm", "radar2_dm") and str(pk) not in used:
                del g[Name.of(pk)]
                removed += 1
    return removed


def _inj_fire_control(tree, src, params, meta, aces=None):
    added = [f for f in BALLISTIC_FLAGS if W.first(tree, f) is None]
    for f in added:
        W.set_bool(tree, f, True)
    return {"added": added}


def _rm_fire_control(tree, meta):
    removed = [f for f in BALLISTIC_FLAGS if Name.of(f) in tree]
    for f in removed:
        del tree[Name.of(f)]
    return {"removed": removed}


def _inj_rwr(tree, src, params, meta, aces=None):
    stem = (params or {}).get("stem")
    if not stem:
        raise KeyError("RWR 未选型号（stem）")
    m = meta.get(str(stem).lower())
    if not m or m["type"] != "rwr":
        raise KeyError(f"不是 RWR 传感器：{stem}")
    if src.get("rwr_entry") is None:
        raise KeyError("没有 RWR sensor 源条目可 deepcopy")
    entry = copy.deepcopy(src["rwr_entry"])
    blk = SENSOR_DIR + m["stem"] + ".blk"
    # 自定义参数（频段 band / 距离 range / 威胁上限 trackedTargetsMax 等）→ 复制 sensor 文件改参数
    extra = {k: v for k, v in (params or {}).items()
             if k not in ("stem",) and v not in (None, "", [])}
    if extra and aces is not None:
        blk = _clone_sensor_with_params(aces, blk, extra)
    W.set_str(entry, "blk", blk)
    added = []
    _remove_sensors_of_type(tree, meta, "rwr")   # 同类替换：先删旧 rwr sensor
    if W.gvt(tree, "rwrIndicator") is None:
        W.set_str(tree, "rwrIndicator", m["name"] or m["stem"])
        added.append("rwrIndicator=" + (m["name"] or m["stem"]))
    _append_sensor(tree, src, entry)
    added.append("sensor=" + m["stem"])
    return {"added": added}


def _clone_sensor_with_params(aces, blk, params):
    """复制 RWR sensor 文件到 <stem>_user.blk 并改参数（band 频段列表 / range 距离 /
    trackedTargetsMax 威胁上限 / 若干布尔），返回新 blk。只改叶子（血泪规则）。"""
    rel = aces.resolve(blk)
    if not rel:
        return blk
    stem = rel.rsplit("/", 1)[-1][:-4]
    new_rel = rel.rsplit("/", 1)[0] + "/" + stem + "_user.blk"
    existing = aces.resolve(new_rel)
    tree = copy.deepcopy(aces.load(existing or rel))
    bands = params.get("band")
    if isinstance(bands, list):
        bandset = set(int(b) for b in bands)
        for i in range(10):
            key = "band%d" % i
            if W.first(tree, key) is not None:
                W.set_bool(tree, key, i in bandset)
    if params.get("range") not in (None, ""):
        W.set_float(tree, "range", float(params["range"]))
    if params.get("trackedTargetsMax") not in (None, ""):
        W.set_int(tree, "trackedTargetsMax", int(float(params["trackedTargetsMax"])))
    for k in ("detectTracking", "detectLaunch", "friendFoeId",
              "priorityTargetSelection", "targetRangeFinder", "targetTracking"):
        if params.get(k) not in (None, ""):
            W.set_bool(tree, k, bool(params[k]))
    if existing:
        aces.put(existing, tree)
    else:
        aces.put_new(new_rel, tree)
    return new_rel


def _rm_rwr(tree, meta):
    removed = []
    if Name.of("rwrIndicator") in tree:
        del tree[Name.of("rwrIndicator")]
        removed.append("rwrIndicator")
    n = _remove_sensors_of_type(tree, meta, "rwr")
    if n:
        removed.append(f"sensor×{n}")
    return {"removed": removed}


def _inj_radar(tree, src, params, meta, aces=None):
    stem = (params or {}).get("stem")
    if not stem:
        raise KeyError("雷达未选型号（stem）")
    m = meta.get(str(stem).lower())
    if not m or m["type"] != "radar":
        raise KeyError(f"不是雷达传感器：{stem}")
    if src.get("radar_entry") is None:
        raise KeyError("没有雷达 sensor 源条目可 deepcopy")
    # 换型前确认目标雷达文件真的在归档里（避免换成一个不存在的 sensor 引用 → 游戏里雷达全废）
    if aces is not None:
        want = SENSOR_DIR + m["stem"] + ".blk"
        if not aces.resolve(want):
            raise KeyError("目标雷达文件不存在：%s（该型号不在 client 归档里）" % want)
    entry = copy.deepcopy(src["radar_entry"])
    W.set_str(entry, "blk", SENSOR_DIR + m["stem"] + ".blk")
    # 一架机可能有两部雷达（搜索+跟踪）：只替换第一部，别吞掉另一部（P1-5）
    _remove_sensors_of_type(tree, meta, "radar", max_count=1)
    dm_part, dm_added = _ensure_radar_dm(tree, src)
    if dm_part:
        W.set_str(entry, "dmPart", dm_part)
    _append_sensor(tree, src, entry)
    added = ["sensor=" + m["stem"]]
    if dm_added:
        added.append("DamageParts/" + dm_part)
    return {"added": added, "dmPart": dm_part}


def _rm_radar(tree, meta, params=None):
    stem = (params or {}).get("stem")
    want_blk = (SENSOR_DIR + str(stem) + ".blk") if stem else None
    n = _remove_sensors_of_type(tree, meta, "radar", only_blk=want_blk)
    m = _rm_radar_dm(tree)
    return {"removed": ([f"sensor×{n}"] if n else []) + ([f"DamageParts radar_dm×{m}"] if m else [])}


_INJECT = {"fire_control": _inj_fire_control, "rwr": _inj_rwr, "radar": _inj_radar}
_REMOVE = {"fire_control": _rm_fire_control, "rwr": _rm_rwr, "radar": _rm_radar}
_KEYS = set(_INJECT)

AVIONICS_NOTE = (
    "实测：火控计算机=顶层 CCIP/CCRP 布尔；RWR=顶层 rwrIndicator 字符串 + sensors 里一条 "
    "rwr sensor；雷达=sensors 里一条 radar sensor（dmPart 指向 DamageParts 的 radar_dm 部件，"
    "缺则一并 deepcopy 注入）。勾选 = 深拷贝 f-4e 真实条目注入；取消 = 删除该条目/字段。"
    "雷达子类型（相控阵/倒卡/脉冲多普勒）来自雷达型号常识标注（WT blk 不存天线体制），"
    "传感器大类（radar/rwr）来自 blk 顶层 type 字段实测。"
)


def apply_one(tree, key, on, params, meta, src, aces=None):
    if key not in _KEYS:
        raise KeyError(f"{key} 不在航电清单里")
    if on:
        fn = _INJECT[key]
        r = fn(tree, src, params or {}, meta, aces)
        r["state"] = "on"
        return r
    try:
        r = _REMOVE[key](tree, meta, params or {})
    except TypeError:
        r = _REMOVE[key](tree, meta)
    r["state"] = "off"
    return r
