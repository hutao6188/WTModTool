# -*- coding: utf-8 -*-
"""电子设备块注入 —— 直接改坦克/飞机 blk 里的设备块，绕过 modification 改装件依赖。

实测位置（dump cn_m1a2t / ussr_t_80u / germ_leopard_2a6 / f_16c_block_50 得到）：
  * gunStabilizer（双向稳定器）：commonWeapons/Weapon[主炮=trigger gunner0]/gunStabilizer
      —— 依赖主炮 Weapon 上的 stabilizerDmPart（= fire_control_system_dm + power_system_dm，
         这两个是 DamageParts/equipment_body_turret 下的内部件）。
  * 热成像：modifications/night_vision_system/effects/nightVision/{gunnerThermal,
      commanderViewThermal, driverThermal}，每个 = { resolution:ip2, noiseFactor:r }。
      分辨率实测：500×300（leopard2a6/t80u 炮手）→ 800×600（m1a2t）→ 1200×800/1600×1200。
  * 夜视：顶层 nightVision/{gunnerIr, commanderViewIr, driverIr}，每个 =
      { resolution:ip2, lightMult:r, ghosting:r, noiseFactor:r }，另有 nightVisionDmPart。
  * 激光测距：modifications/modern_tank_laser_rangefinder（ussr_t_80u 带完整 inline effects：
      rangefinderMounted/isLaser/rangefinderDmPart/distanceError…/sensors）。
  * 火控/供电：DamageParts/equipment_body_turret/{fire_control_system_dm, power_system_dm}
      = { hp:r, armorThrough:r }；power_system_dm 还被 t80u 的 autoloader 引用（绑动力）。
  * 弹道计算机（飞机）：没有 ballisticComputer/computer 块，是顶层布尔
      haveCCIPForGun / haveCCIPForBombs / haveCCIPForRocket / haveCCRPForBombs /
      haveCCRPForGun / gyroSight / laserDesignator（实测 f_16c_block_50 全 true）。

血泪规则：注入一律 copy.deepcopy 真实源块，只加/删块，不破坏其它结构；scalar 叶子
（分辨率 Int2、布尔）用 set_* 原地写。
"""
import copy
import json
from pathlib import Path

from blk.types import Name, Int2, Int, Float, Bool

import wtlib as W
from app import schema as _schema  # task-20：BLOCK 整块增删统一入口（app.schema 纯数据/纯函数）

# ------------------------------------------------------------------ 热成像分代（按分辨率 + 噪声）
# 分辨率越高 = 代越高；noiseFactor 越低越清晰。数值全部来自实测 dump，不硬造 gen 字段。
THERMAL_GENS = [
    {"label": "500×300（第1代）",   "w": 500,  "h": 300,  "noise": 0.05},
    {"label": "640×480（第2代）",   "w": 640,  "h": 480,  "noise": 0.045},
    {"label": "800×600（第3代）",   "w": 800,  "h": 600,  "noise": 0.04},
    {"label": "1200×800（第4代）",  "w": 1200, "h": 800,  "noise": 0.035},
    {"label": "1600×1200（第5代）", "w": 1600, "h": 1200, "noise": 0.03},
]

BALLISTIC_FLAGS = ("haveCCIPForGun", "haveCCIPForBombs", "haveCCIPForRocket",
                   "haveCCRPForBombs", "haveCCRPForGun", "gyroSight", "laserDesignator")

# 设备目录：(key, 显示名, 适用 kind, tooltip)
DEVICE_TANK = [
    ("stabilizer", "双向稳定器", "坦克主炮炮塔稳定（hasVertical/hasHorizontal + 速度上限 + 误差曲线）。"
     "依赖 stabilizerDmPart → fire_control_system_dm + power_system_dm（缺失会一并注入）。"),
    ("laser_rangefinder", "激光测距", "现代激光测距（isLaser + rangefinderDmPart + distanceError 误差曲线 + 传感器）。"
     "从 T-80U 深拷贝完整 inline effects。"),
    ("thermal", "热成像", "炮手/车长/驾驶员热成像观瞄（resolution/noiseFactor，可分代）。"
     "注入 modifications/night_vision_system 整块。"),
    ("night_vision", "夜视", "顶层 nightVision 块（gunnerIr/commanderViewIr/driverIr，lightMult/ghosting/noiseFactor）。"),
    ("power_system", "供电", "DamageParts/equipment_body_turret/power_system_dm（火控/供电内部件，被稳定器与自动装弹机引用）。"),
    ("ircm", "光电对抗（红外对抗）", "红外干扰机（IRCM）：发射红外干扰，破坏红外制导导弹的锁定（T-90A「窗帘」式）。"
     "从 T-90A 深拷贝 counterMeasures/counterMeasure/ircmProjector 块注入；缺 dmPart 的载具只补逻辑发光块。"),
    ("fire_control", "自动跟踪（火控系统）", "光电锁定后自动定引信、拉提前量的火控系统："
     "注入 稳定器 + 激光测距（光电锁定）+ 火控部件（fire_control_system_dm）。"
     "三者齐了游戏才认「锁定→自动解算」（数据里没有单独的 autoTrack 字段，是引擎读火控组合）。"),
    ("auto_track", "自动跟踪（车长瞄准）", "车长锁定目标后炮塔自动跟随：注入 commanderView（aimModeAvailable=true 车长瞄准）"
     "+ tank_crew/commander 的 role 加 tank_gunner + 激光测距 + 火控部件。"
     "WT 里老车没有 commanderView，所以车长锁不了目标——这是「车长瞄准」的数据前提。"),
    ("radar", "雷达（搜索/跟踪）", "防空车雷达：注入 sensors 块（搜索雷达 + 跟踪雷达）+ DamageParts/sensor 组"
     "（antenna_target_location_dm / antenna_target_tagging_dm 天线部件）+ 雷达动画字段"
     "（radarAnimVar / radarDeployTime / radarAntenaSpeed）。从 Gepard 深拷贝。"),
]
DEVICE_AIR = [
    ("ballistic_computer", "弹道计算机", "CCIP/CCRP 弹道解算 + 陀螺瞄准具 + 激光指示（顶层布尔标志）。"
     "实测飞机没有 ballisticComputer/computer 块。"),
]

DEVICE_NOTES = {
    "tank": ("实测：设备块直接写在载具 blk 里（commonWeapons/modifications/nightVision/DamageParts），"
             "不是 wpcost 改装件。勾选 = 从现代坦克（M1A2T/T-80U）深拷贝真实块注入；取消 = 删除该块。"
             "依赖的火控/供电部件若缺失会一并注入。"),
    "air": ("实测：飞机没有独立的 ballisticComputer/computer 块，弹道计算机就是顶层布尔 "
            "haveCCIPFor*/haveCCRPFor*/gyroSight/laserDesignator。勾选 = 全部置 true，取消 = 删除。"),
}


def _set_res(node, key, w, h):
    """写 ip2 分辨率（Int2，保持原类型）。"""
    node[Name.of(key)] = [Int2.of((int(w), int(h)))]


def main_weapon(tree):
    """主炮 Weapon（trigger=gunner0 的那个；找不到就取 commonWeapons 下第一个 Weapon）。"""
    cw = W.first(tree, "commonWeapons")
    if not isinstance(cw, dict):
        return None
    for w in W.all_of(cw, "Weapon"):
        if isinstance(w, dict) and W.gvt(w, "trigger") == "gunner0":
            return w
    w = W.first(cw, "Weapon")
    return w if isinstance(w, dict) else None


def dm_group(tree):
    """DamageParts/equipment_body_turret 组（火控/供电内部件的父块）。"""
    dmg = W.first(tree, "DamageParts")
    if not isinstance(dmg, dict):
        return None
    g = W.first(dmg, "equipment_body_turret")
    return g if isinstance(g, dict) else None


def power_group(tree):
    """DamageParts/power_block（发动机/传动块）——供电部件优先塞这里，和 engine_dm 同级。
    实测 T-34：power_block = {armorClass, hp, armorThickness, engine_dm{}, transmission_dm{}}。"""
    dmg = W.first(tree, "DamageParts")
    if not isinstance(dmg, dict):
        return None
    g = W.first(dmg, "power_block")
    return g if isinstance(g, dict) else None


def _ensure_fire_control(tree, src, added):
    """依赖：确保 fire_control_system_dm + fire_control_system_01_dm 存在。

    激光测距 effects 的 rangefinderDmPart 同时引用这两个部件（X 光里「火控系统」损毁
    会连带 LR/稳定器失效，就是靠这两个 dmPart 关联）。只注入 fire_control_system_dm
    不够——老车缺 fire_control_system_01_dm 时，激光测距关联不上火控系统。
    优先 equipment_body_turret（和 radio_station_dm / electronic_equipment_dm 同级，
    即「火控塞进电台那一组」）；没有该组就退回 power_block 或 hull。"""
    if "fire_control_system_dm" not in src:
        return added
    g = dm_group(tree) or power_group(tree)
    if g is None:
        dmg = W.first(tree, "DamageParts")
        if isinstance(dmg, dict):
            hull = W.first(dmg, "hull")
            if isinstance(hull, dict):
                g = hull
    if g is None:
        return added
    for key in ("fire_control_system_dm", "fire_control_system_01_dm"):
        if key not in src or src[key] is None:
            continue
        if W.first(g, key) is None:
            g[Name.of(key)] = [copy.deepcopy(src[key])]
            added.append(key)
    return added


def _ensure_stabilizer_deps(tree, src, added):
    """依赖：确保 fire_control_system_dm + power_system_dm 都存在。
    power_system_dm 优先塞 power_block（发动机块，和 engine_dm 同级），任一组已有就不重复加。"""
    _ensure_fire_control(tree, src, added)
    if "power_system_dm" not in src:
        return added
    g1 = power_group(tree)
    g2 = dm_group(tree)
    if (g1 is not None and W.first(g1, "power_system_dm") is not None) or \
       (g2 is not None and W.first(g2, "power_system_dm") is not None):
        return added
    g = g1 or g2
    if g is None:
        return added
    g[Name.of("power_system_dm")] = [copy.deepcopy(src["power_system_dm"])]
    added.append("power_system_dm")
    return added


# ------------------------------------------------------------------ 注入 / 删除
def _ensure_turret_drives(tree, w, added):
    """稳定器需要"瞄准驱动"：有驱动部件的车（drive_turret_v_dm/h_dm）在 turret 里显式引用，
    engine 才能驱动炮管稳定。缺引用时按 DamageParts 里已有的 drive 部件补上（不新建部件）。"""
    tur = W.first(w, "turret")
    if not isinstance(tur, dict):
        return
    dps = W.first(tree, "DamageParts")
    names = set()
    if isinstance(dps, dict):
        for gk in dps.keys():
            gn = W.first(dps, gk)
            if isinstance(gn, dict):
                for pk in gn.keys():
                    names.add(str(pk))
    pairs = (("verDriveDm", ("drive_turret_v_dm", "drive_turret_v_01_dm")),
             ("horDriveDm", ("drive_turret_h_dm", "drive_turret_h_01_dm")))
    for field, cands in pairs:
        if W.first(tur, field) is not None:
            continue
        for cn in cands:
            if cn in names:
                tur[Name.of(field)] = [W.Str(cn)]
                added.append("turret/" + field)
                break
    if W.first(tur, "shootingDmPart") is None and "fire_control_system_dm" in names:
        tur[Name.of("shootingDmPart")] = [W.Str("fire_control_system_dm")]
        added.append("turret/shootingDmPart")



_STAB_EFF_KEYS = ("trigger", "blk", "gunStabilizer")


def _stab_full_snapshot(w):
    """专用稳定器改装件的 effects Weapon **必须是目标顶层 Weapon 的完整快照**。
    实测（TB + 2179 个 effects Weapon 快照）effects 的 commonWeapons/Weapon 是**整块替换**：
    Gepard 的激光 effects/sensors 要把顶层所有传感器+激光都列上、烟雾弹 effects 要把整把武器
    所有字段都抄一份；缺的字段（如 targetMsl/AttackShellMaxRadius/turret 驱动）在游戏里会消失。
    旧版抄 M1A2T 整把武器 → 鼬鼠单发/备弹42/装填8s/仰角-10~20，且把顶层补的 AA 字段盖没 →
    hasTargetTrack()=false → 雷达/锁定没了（fix282）。"""
    snap = copy.deepcopy(w)
    if W.first(snap, "gunStabilizer") is None and W.first(w, "gunStabilizer") is not None:
        snap[Name.of("gunStabilizer")] = [copy.deepcopy(W.first(w, "gunStabilizer"))]
    return snap


def _stab_effects_polluted(tree):
    """专用稳定器改装件的 effects Weapon 是否与目标顶层 Weapon 不一致（旧污染/过期快照）。"""
    mods = W.first(tree, "modifications")
    m = W.first(mods, "tank_stabilizer_system_mod") if isinstance(mods, dict) else None
    eff = W.first(m, "effects") if isinstance(m, dict) else None
    cw = W.first(eff, "commonWeapons") if isinstance(eff, dict) else None
    w = main_weapon(tree)
    if not isinstance(cw, dict) or not isinstance(w, dict):
        return False
    ews = [ew for ew in (W.all_of(cw, "Weapon") or []) if isinstance(ew, dict)]
    if not ews:
        return False
    try:
        return W.flatten_tree(ews[0]) != W.flatten_tree(w)
    except Exception:
        return True


def _sync_weapon_keys_to_effects(tree, w, keys):
    """把顶层 Weapon 新增/改过的字段同步进各改装件 effects 的 Weapon 快照（换块语义：快照缺字段就丢失）。
    专用稳定器改装件直接整块重建快照；其它改装件（烟雾弹/激光等）只覆盖本次动到的 keys。"""
    out = []
    mods = W.first(tree, "modifications")
    if not isinstance(mods, dict) or not isinstance(w, dict):
        return out
    trig = str(W.gvt(w, "trigger") or "")
    blk = str(W.gvt(w, "blk") or "").lower()
    for mk in list(mods.keys()):
        m = W.first(mods, str(mk))
        eff = W.first(m, "effects") if isinstance(m, dict) else None
        cw = W.first(eff, "commonWeapons") if isinstance(eff, dict) else None
        if not isinstance(cw, dict):
            continue
        ews = [ew for ew in (W.all_of(cw, "Weapon") or []) if isinstance(ew, dict)]
        if not ews:
            continue
        if str(mk) == "tank_stabilizer_system_mod":
            cw[Name.of("Weapon")] = [_stab_full_snapshot(w)]
            out.append("同步稳定器快照")
            continue
        for ew in ews:
            etrig = str(W.gvt(ew, "trigger") or "")
            eblk = str(W.gvt(ew, "blk") or "").lower()
            if (trig and etrig and etrig != trig) or (blk and eblk and eblk != blk):
                continue
            for k in keys:
                v = W.first(w, k)
                if v is not None:
                    ew[Name.of(k)] = [copy.deepcopy(v)]
    return out


def _stabilizer_issues(tree):
    """已装稳定器但不完整：主炮 trigger 对应的 effects Weapon 快照缺 gunStabilizer。
    启用该改装件（如虎王的 tank_smoke_screen_system_mod）时 effects 的 Weapon 按 trigger 覆盖顶层 →
    稳定器被盖掉（git f18fc39 v3.9.4「同步 gunStabilizer 到 effects」）。全库 577 台带稳定器车统计：
    只有虎王命中（原生车 effects 快照都带 gunStabilizer）。"""
    out = []
    w = main_weapon(tree)
    if not isinstance(w, dict) or W.first(w, "gunStabilizer") is None:
        return out
    trig = str(W.gvt(w, "trigger") or "gunner0")
    blk = str(W.gvt(w, "blk") or "").lower()
    mods = W.first(tree, "modifications")
    if not isinstance(mods, dict):
        return out
    for mk in list(mods.keys()):
        m = W.first(mods, str(mk))
        eff = W.first(m, "effects") if isinstance(m, dict) else None
        cw = W.first(eff, "commonWeapons") if isinstance(eff, dict) else None
        for ew in (W.all_of(cw, "Weapon") or []) if isinstance(cw, dict) else []:
            if not isinstance(ew, dict):
                continue
            etrig = str(W.gvt(ew, "trigger") or "")
            eblk = str(W.gvt(ew, "blk") or "").lower()
            if etrig != trig:
                continue
            if blk and eblk and eblk != blk:
                continue
            if W.first(ew, "gunStabilizer") is None:
                out.append("effects/%s 的武器快照缺 gunStabilizer（启用该改装件时会盖掉稳定器）" % mk)
    return out


def _sync_stabilizer_to_effects(tree, w, added, remove=False, donor_weapon=None, create_mod=False):
    """把稳定器同步到 modifications/*/effects/commonWeapons/Weapon 的覆写副本。

    * 有 smoke 等 effects 副本的车：把 **donor effects 里的完整 gunStabilizer item** 复制进去；
    * **不写 `stabilizerDmPart` 到 effects**（打包器往返 Str→None 会拒绝安装），并顺手清掉旧版本误写的；
    * 没有任何 effects 副本时（老车），create_mod=True → 新建专用改装件
      `tank_stabilizer_system_mod`（装一个完整 Weapon 覆写，只含 gunStabilizer），
      安装时 sync_mods 会自动登记 catalog + profile（owned/enabled/research）。
    """
    mods = W.first(tree, "modifications")
    if not isinstance(mods, dict) or not isinstance(w, dict):
        return added
    gs = W.first(w, "gunStabilizer")
    tur = W.first(w, "turret")
    trig = str(W.gvt(w, "trigger") or "gunner0")
    blk = str(W.gvt(w, "blk") or "")
    dgs = W.first(donor_weapon, "gunStabilizer") if isinstance(donor_weapon, dict) else None
    src_gs = dgs if dgs is not None else gs
    hit = 0
    for mk in list(mods.keys()):
        m = W.first(mods, str(mk))
        eff = W.first(m, "effects") if isinstance(m, dict) else None
        cw = W.first(eff, "commonWeapons") if isinstance(eff, dict) else None
        if not isinstance(cw, dict):
            continue
        for ew in W.all_of(cw, "Weapon"):
            if not isinstance(ew, dict):
                continue
            etrig = str(W.gvt(ew, "trigger") or "")
            eblk = str(W.gvt(ew, "blk") or "").lower()
            if (trig and etrig and etrig != trig) or (blk and eblk and eblk != blk.lower()):
                continue
            hit += 1
            if remove:
                for f in ("gunStabilizer", "stabilizerDmPart"):
                    if ew.get(Name.of(f)) is not None:
                        del ew[Name.of(f)]
                        added.append("effects/%s/%s=删除" % (mk, f))
                continue
            if str(mk) == "tank_stabilizer_system_mod":
                # 专用稳定器改装件：整块快照 = 目标顶层 Weapon（含 AA/炮塔/上限/弹药），不再抄 M1A2T
                snap = _stab_full_snapshot(w)
                try:
                    same = W.flatten_tree(ew) == W.flatten_tree(snap)
                except Exception:
                    same = False
                if not same:
                    wl = list(cw.get(Name.of("Weapon")) or [])
                    wl = [snap if x is ew else x for x in wl]
                    cw[Name.of("Weapon")] = wl
                    added.append("effects/%s/Weapon=同步顶层整把武器快照(修单发/装填/仰角/AA字段)" % mk)
                continue
            # 清掉旧版本误写到 effects 的 stabilizerDmPart（skill：会让打包器拒绝）
            if ew.get(Name.of("stabilizerDmPart")) is not None:
                del ew[Name.of("stabilizerDmPart")]
                added.append("effects/%s/stabilizerDmPart=删除(旧误写)" % mk)
            if src_gs is not None and W.first(ew, "gunStabilizer") is None:
                ew[Name.of("gunStabilizer")] = [copy.deepcopy(src_gs)]
                added.append("effects/%s/gunStabilizer" % mk)
            etur = W.first(ew, "turret")
            if isinstance(tur, dict) and isinstance(etur, dict):
                for f in ("verDriveDm", "horDriveDm", "shootingDmPart"):
                    v = W.first(tur, f)
                    if v is not None and W.first(etur, f) is None:
                        etur[Name.of(f)] = [copy.deepcopy(v)]
                        added.append("effects/%s/turret/%s" % (mk, f))
    # 老车即便已有 smoke 等 effects 覆写副本，也照建专用「双向稳定器」改装件
    # （像激光测距仪一样是可勾选改装件），而不是只并进 smoke 副本里。
    if remove or not create_mod or src_gs is None:
        return added
    # ---- 没有任何 effects 副本：新建专用改装件（effects Weapon = 目标顶层整把武器完整快照）----
    wep = _stab_full_snapshot(w)
    modblock = W.mk_section({
        Name.of("tier"): [Int(3)],
        Name.of("effects"): [{
            Name.of("commonWeapons"): [{
                Name.of("Weapon"): [wep],
            }],
        }],
    })
    mods[Name.of("tank_stabilizer_system_mod")] = [modblock]
    added.append("modifications/tank_stabilizer_system_mod（新建 effects 载体）")
    return added


def _inj_stabilizer(tree, src, params):
    w = main_weapon(tree)
    if w is None:
        raise KeyError("该载具没有 commonWeapons/Weapon（主炮），不能装稳定器")
    added = []
    if W.first(w, "gunStabilizer") is None:
        w[Name.of("gunStabilizer")] = [copy.deepcopy(src["gunStabilizer"])]
        added.append("gunStabilizer")
    if w.get(Name.of("stabilizerDmPart")) is None:
        w[Name.of("stabilizerDmPart")] = copy.deepcopy(src["stabilizerDmPart"])
        added.append("stabilizerDmPart")
    _ensure_stabilizer_deps(tree, src, added)
    _ensure_turret_drives(tree, w, added)
    # 关键：effects 覆写副本要带完整 gunStabilizer（donor effects 原样）；没有副本就建专用改装件
    _sync_stabilizer_to_effects(tree, w, added,
                               donor_weapon=src.get("effects_weapon"), create_mod=True)
    return {"added": added}


def _rm_stabilizer(tree):
    w = main_weapon(tree)
    removed = []
    if w is not None and Name.of("gunStabilizer") in w:
        del w[Name.of("gunStabilizer")]
        removed.append("gunStabilizer")
    if w is not None and w.get(Name.of("stabilizerDmPart")) is not None:
        del w[Name.of("stabilizerDmPart")]
        removed.append("stabilizerDmPart")
    _sync_stabilizer_to_effects(tree, w, removed, remove=True)
    mods = W.first(tree, "modifications")
    if isinstance(mods, dict) and mods.get(Name.of("tank_stabilizer_system_mod")) is not None:
        del mods[Name.of("tank_stabilizer_system_mod")]
        removed.append("modifications/tank_stabilizer_system_mod")
    return {"removed": removed}


def _inj_laser(tree, src, params):
    mods = W.first(tree, "modifications")
    if not isinstance(mods, dict):
        raise KeyError("该载具没有 modifications 块")
    added = []
    if W.first(mods, "modern_tank_laser_rangefinder") is None:
        mods[Name.of("modern_tank_laser_rangefinder")] = [copy.deepcopy(src["block"])]
        added.append("modern_tank_laser_rangefinder")
    # 硬激活「激光测距后自动修正瞄准（抬炮管）」：顶层 autoSightDistanceCorrection。
    # 实测只有 6 台现代车（Gepard/Leopard2A8/BMP-3F/Stingray/BTR-90）带这个布尔；
    # 老车没有 → 测距归测距、炮管不自动抬。补上这个布尔 = 强行开启弹道修正。
    if W.first(tree, "autoSightDistanceCorrection") is None:
        W.set_bool(tree, "autoSightDistanceCorrection", True)
        added.append("autoSightDistanceCorrection")
    _ensure_fire_control(tree, src, added)
    return {"added": added}


def _rm_laser(tree):
    mods = W.first(tree, "modifications")
    if isinstance(mods, dict) and Name.of("modern_tank_laser_rangefinder") in mods:
        del mods[Name.of("modern_tank_laser_rangefinder")]
        return {"removed": ["modern_tank_laser_rangefinder"]}
    return {"removed": []}


def _thermal_sub(tree):
    mods = W.first(tree, "modifications")
    nvs = W.first(mods, "night_vision_system") if isinstance(mods, dict) else None
    eff = W.first(nvs, "effects") if isinstance(nvs, dict) else None
    return W.first(eff, "nightVision") if isinstance(eff, dict) else None


def _set_thermal_gen(tree, gen):
    nv = _thermal_sub(tree)
    if not isinstance(nv, dict):
        return 0
    n = 0
    for k in nv.keys():
        sub = W.first(nv, k)
        if isinstance(sub, dict) and str(k).lower().endswith("thermal"):
            _set_res(sub, "resolution", gen["w"], gen["h"])
            W.set_float(sub, "noiseFactor", float(gen["noise"]))
            n += 1
    return n


def _inj_thermal(tree, src, params):
    mods = W.first(tree, "modifications")
    if not isinstance(mods, dict):
        raise KeyError("该载具没有 modifications 块")
    added = []
    if W.first(mods, "night_vision_system") is None:
        mods[Name.of("night_vision_system")] = [copy.deepcopy(src["block"])]
        added.append("night_vision_system")
    gen = params.get("gen") if isinstance(params, dict) else None
    if gen:
        n = _set_thermal_gen(tree, gen)
        if n:
            added.append(f"resolution→{gen['w']}×{gen['h']}（{n} 个热成像块）")
    return {"added": added}


def _rm_thermal(tree):
    mods = W.first(tree, "modifications")
    if isinstance(mods, dict) and Name.of("night_vision_system") in mods:
        del mods[Name.of("night_vision_system")]
        return {"removed": ["night_vision_system"]}
    return {"removed": []}


def _inj_night_vision(tree, src, params):
    added = []
    # task-20：整段 nightVision 注入走 schema.apply_block（键型 Name.of）
    if _schema.apply_block(tree, "night_vision_block", True, key_factory=Name.of,
                           create=lambda: [copy.deepcopy(src["block"])]):
        added.append("nightVision")
    _ensure_fire_control(tree, src, added)
    return {"added": added}


def _rm_night_vision(tree):
    # task-20：整段 nightVision 删除走 schema.apply_block
    if _schema.apply_block(tree, "night_vision_block", False, key_factory=Name.of):
        return {"removed": ["nightVision"]}
    return {"removed": []}


def _inj_power(tree, src, params):
    """供电部件：优先塞进 DamageParts/power_block（发动机块，和 engine_dm 同级），
    没有 power_block 才退回 equipment_body_turret。任一组已存在就不重复加。"""
    g1 = power_group(tree)
    g2 = dm_group(tree)
    if (g1 is not None and W.first(g1, "power_system_dm") is not None) or \
       (g2 is not None and W.first(g2, "power_system_dm") is not None):
        return {"added": []}
    g = g1 or g2
    if g is None:
        raise KeyError("该载具没有 DamageParts/power_block 或 equipment_body_turret，无法注入供电部件")
    g[Name.of("power_system_dm")] = [copy.deepcopy(src["block"])]
    return {"added": ["power_system_dm"]}


def _inj_ircm(tree, src, params):
    """注入光电对抗（红外干扰机 IRCM）：从 T-90A deepcopy counterMeasures 整块
    （counterMeasure → blk/tshu_1 + ircmProjector 发光/干扰参数）。"""
    block = src.get("block") if isinstance(src, dict) else None
    if not isinstance(block, dict):
        raise KeyError("找不到 IRCM 源块（T-90A counterMeasures）")
    if W.first(tree, "counterMeasures") is None:
        tree[Name.of("counterMeasures")] = [copy.deepcopy(block)]
        return {"added": ["counterMeasures"]}
    return {"added": []}


def _rm_ircm(tree):
    if Name.of("counterMeasures") in tree:
        del tree[Name.of("counterMeasures")]
        return {"removed": ["counterMeasures"]}
    return {"removed": []}


def _inj_fire_control(tree, src, params):
    """自动跟踪（火控系统）：注入 稳定器 + 激光测距（光电锁定）+ 火控部件。
    数据里没有单独的 autoTrack 字段——「锁定后自动定引信/拉提前量」是引擎读火控组合后自己解算的。"""
    added = []
    w = main_weapon(tree)
    if w is not None and W.first(w, "gunStabilizer") is None and isinstance(src.get("gunStabilizer"), dict):
        w[Name.of("gunStabilizer")] = [copy.deepcopy(src["gunStabilizer"])]
        added.append("gunStabilizer")
    mods = W.first(tree, "modifications")
    if isinstance(mods, dict) and W.first(mods, "modern_tank_laser_rangefinder") is None \
            and isinstance(src.get("laser_block"), dict):
        mods[Name.of("modern_tank_laser_rangefinder")] = [copy.deepcopy(src["laser_block"])]
        added.append("modern_tank_laser_rangefinder")
    _ensure_fire_control(tree, src, added)
    added += _ensure_stabilizer_dm(tree)
    return {"added": added}


def _rm_fire_control(tree):
    removed = []
    w = main_weapon(tree)
    if w is not None and Name.of("gunStabilizer") in w:
        del w[Name.of("gunStabilizer")]
        removed.append("gunStabilizer")
    mods = W.first(tree, "modifications")
    if isinstance(mods, dict) and Name.of("modern_tank_laser_rangefinder") in mods:
        del mods[Name.of("modern_tank_laser_rangefinder")]
        removed.append("modern_tank_laser_rangefinder")
    return {"removed": removed}


def _ensure_stabilizer_dm(tree):
    """给主炮的 gunStabilizer 补 stabilizerDmPart（指向火控部件）。

    母车实测：T-90A 的 `commonWeapons/Weapon/stabilizerDmPart = fire_control_system_dm`；
    旧注入只写 gunStabilizer、没有这个引用 → 稳定器没接到火控，自动跟踪不生效。
    """
    added = []
    w = main_weapon(tree)
    if not isinstance(w, dict) or not isinstance(W.first(w, "gunStabilizer"), dict):
        return added
    if (W.gvt(w, "stabilizerDmPart") or "").strip():
        return added
    g = dm_group(tree) or power_group(tree)
    name = None
    if isinstance(g, dict):
        for key in ("fire_control_system_dm", "fire_control_system_01_dm"):
            if W.first(g, key) is not None:
                name = key
                break
    if name is None:
        return added
    W.set_str(w, "stabilizerDmPart", name)
    added.append("stabilizerDmPart=" + name)
    return added


def _inj_auto_track(tree, src, params):
    """自动跟踪（车长瞄准）：commanderView(aimModeAvailable=true) + tank_crew/commander 的 role 加
    tank_gunner + 激光测距 + 火控部件。WT 里老车没有 commanderView，车长锁不了目标。"""
    added = []
    # 1) 车长瞄准块
    cv0 = W.first(tree, "commanderView")
    if not isinstance(cv0, dict) and isinstance(src.get("commanderView"), dict):
        tree[Name.of("commanderView")] = [copy.deepcopy(src["commanderView"])]
        added.append("commanderView(aimModeAvailable)")
    elif isinstance(cv0, dict) and not W.gv(cv0, "aimModeAvailable"):
        # 已有 commanderView 但车长瞄准没开 → 注入时补上；否则「已注入」但回读仍算未装（勾了关不掉）
        W.set_bool(cv0, "aimModeAvailable", True)
        added.append("commanderView(aimModeAvailable=true)")
    # 2) 车长能当炮手用（tank_crew/commander 的 role 含 tank_gunner）
    crew = W.first(tree, "tank_crew")
    if isinstance(crew, dict):
        cmdr = W.first(crew, "commander")
        if not isinstance(cmdr, dict):
            src_crew = src.get("tank_crew")
            src_cmdr = W.first(src_crew, "commander") if isinstance(src_crew, dict) else None
            if isinstance(src_cmdr, dict):
                # deepcopy 源 commander，把 dmPart 改成现有乘员的（避免指向不存在的部件）
                ncmdr = copy.deepcopy(src_cmdr)
                if W.first(tree, "crew") is not None:
                    pass
                crew[Name.of("commander")] = [ncmdr]
                added.append("tank_crew/commander")
                cmdr = W.first(crew, "commander")
        if isinstance(cmdr, dict):
            roles = [str(r) for r in (cmdr.get(Name.of("role")) or [])]
            if "tank_gunner" not in roles:
                cur = list(cmdr.get(Name.of("role")) or [])
                from blk.types import Str
                cmdr[Name.of("role")] = cur + [Str.of("tank_gunner")]
                added.append("commander/role=tank_gunner")
    # 3) 激光测距 + 火控部件（复用 fire_control 的源结构）
    r = _inj_laser(tree, src, params)
    added += r.get("added") or []
    # 4) 稳定器接到火控部件（缺这一步自动跟踪不工作）
    added += _ensure_stabilizer_dm(tree)
    return {"added": added}


def _rm_auto_track(tree):
    """关掉「车长瞄准」：aimModeAvailable=false + 撤掉注入时加的 tank_gunner 角色。

    旧版整块删 commanderView / 整个 commander 乘员：会把车本身的舱盖/乘员一起删掉（改坏车）。
    """
    removed = []
    cv = W.first(tree, "commanderView")
    if isinstance(cv, dict):
        if bool(W.gv(cv, "aimModeAvailable")):
            W.set_bool(cv, "aimModeAvailable", False)
            removed.append("aimModeAvailable=false")
        if len([k for k in cv.keys()]) <= 3:
            # 只有 aimModeAvailable/optics/zoom 这类注入最小集的空壳 → 删掉
            del tree[Name.of("commanderView")]
            removed.append("commanderView")
    crew = W.first(tree, "tank_crew")
    cmdr = W.first(crew, "commander") if isinstance(crew, dict) else None
    if isinstance(cmdr, dict):
        roles = cmdr.get(Name.of("role")) or []
        cur = [str(r) for r in roles]
        if "tank_gunner" in cur:
            cur.remove("tank_gunner")
            from blk.types import Str as _Str
            cmdr[Name.of("role")] = [_Str.of(x) for x in cur] if cur else []
            removed.append("commander/role-tank_gunner")
    r = _rm_laser(tree)
    removed += r.get("removed") or []
    return {"removed": removed}




def _adapt_radar_sensor(tree, sen):
    """把 donor 的 sensor 条目适配到目标车（关键：鼬鼠这类**无炮塔**小车）。

    * donor 的 sensor 带 turretIndex/designationTurretIndex → 目标没有 turret 块时
      这两个索引会让游戏找不到炮塔，雷达静默失效；改为 designationFromBody=true 并删索引。
    * dmPart / radarParkingAzimuth 等保留（目标已有对应部件）。
    """
    if not isinstance(sen, dict):
        return sen
    has_turret = isinstance(W.first(tree, "turret"), dict)
    if not has_turret:
        for f in ("turretIndex", "designationTurretIndex"):
            if sen.get(Name.of(f)) is not None:
                del sen[Name.of(f)]
        W.set_bool(sen, "designationFromBody", True)
    return sen


def _model_grp_raw(tree):
    """目标车模型 grp 的原始字节（用来找模型里真实存在的节点/命中部件）；失败返回 b""。"""
    try:
        model = W.gvt(tree, "model")
        if not model:
            return b""
        import grp as _GRP
        g = _GRP.open_unit(str(model), str(model))
        raw = None
        for attr in ("raw", "buf"):
            v = getattr(g, attr, None)
            if callable(v):
                try:
                    v = v()
                except Exception:
                    v = None
            if isinstance(v, (bytes, bytearray)):
                raw = bytes(v)
                break
        if raw is None and getattr(g, "path", None):
            try:
                raw = Path(g.path).read_bytes()
            except Exception:
                raw = None
        return raw or b""
    except Exception:
        return b""


def _model_nodes(tree):
    """模型 grp 里的节点名集合（小写）；查不到模型返回 None。"""
    raw = _model_grp_raw(tree)
    if not raw:
        return None
    try:
        import re as _re
        return {m.decode("ascii", "ignore").lower()
                for m in _re.findall(rb"[A-Za-z_][A-Za-z0-9_]{3,}", raw)}
    except Exception:
        return None


def _model_hitboxes(tree):
    """模型里真实存在的命中部件名（*_dm，去掉 _xray 变体）；None=查不到模型。"""
    nodes = _model_nodes(tree)
    if nodes is None:
        return None
    return {n for n in nodes if n.endswith("_dm") and not n.endswith("_xray")}


def _model_has_radar_anim(tree):
    """模型里有没有雷达天线/动画节点（radar_drive/radar_deploy*/antenna_target_location*）。
    None=查不到模型。没有这些节点却写 radarAnimVar/radarDeployTime，雷达停车状态会卡住，
    引擎不进入扫描（Wiesel 1A4 模型只有无线电天线 antenna_01/02，无 radar_drive）。"""
    nodes = _model_nodes(tree)
    if nodes is None:
        return None
    return any(n == "radar_drive" or n.startswith("radar_deploy")
               or n.startswith("antenna_target_location") for n in nodes)


# sensor.dmPart 的回退表：目标模型没有 donor 的天线命中部件时，挂到目标已有的光学/炮手部件上
# （Wiesel 1A4 没有 antenna_target_*_dm；Wiesel 2 的跟踪雷达本来就挂 optic_gun_dm）。
_RADAR_DM_FALLBACK = {
    "antenna_target_location_dm": ("optic_gun_dm", "optic_turret_dm", "optic_body_dm",
                                    "gunner_dm", "commander_dm", "body_front_dm"),
    "antenna_target_tagging_dm": ("optic_turret_dm", "optic_gun_dm", "optic_body_dm",
                                   "gunner_dm", "commander_dm", "body_front_dm"),
    "optic_gun_01_dm": ("optic_gun_dm", "optic_turret_dm", "optic_body_dm"),
}


def _fix_sensor_dmpart(sen, pool):
    """把 sensor.dmPart 列表里目标 DamageParts/模型都没有的部件换掉/删掉；返回 [(旧, 新或None)]。
    pool = DamageParts 部件名 ∪ 模型命中部件名（引擎按 DamageParts 解析 dmPart，模型 hitbox 只是候选池）。
    * 有回退候选（天线→目标的光学/炮手部件）就换；
    * 没有候选就删掉该条；全部删空时兜底挂一个目标真实存在的部件。"""
    if not isinstance(sen, dict) or not pool:
        return None
    vals = [str(x) for x in (sen.get(Name.of("dmPart")) or [])]
    if not vals:
        return None
    out = []
    changes = []
    for dm in vals:
        if dm in pool:
            if dm not in out:
                out.append(dm)
            continue
        rep = None
        for c in _RADAR_DM_FALLBACK.get(dm, ()):
            if c in pool:
                rep = c
                break
        if rep and rep not in out:
            out.append(rep)
        changes.append((dm, rep))
    if not changes:
        return None
    if not out:
        for c in ("optic_gun_dm", "optic_body_dm", "gunner_dm", "body_front_dm", "body_top_dm"):
            if c in pool:
                out = [c]
                break
        if not out:
            out = [sorted(pool)[0]]
    sen[Name.of("dmPart")] = [W.Str(x) for x in out]
    return changes


def _repair_radar_sensors(tree, pool, blks=None):
    """修复雷达 sensor.dmPart（pool = DamageParts ∪ 模型 hitbox）。
    blks=None：只修「全部雷达 sensor 的 dmPart 都悬空」的旧注入；
              原版个别悬空一条的车（sw_lvkv_90c）不动。
    blks=set：只修 blk 在这些里的条目（本次注入/自选源），不与目标原版条目混。"""
    fixes = []

    def _one(sens):
        radars = []
        for x in (W.all_of(sens, "sensor") or []):
            if isinstance(x, dict) and _is_radar_blk(W.gvt(x, "blk")):
                radars.append(x)
        if not radars:
            return
        bad = [x for x in radars
               if pool is not None and str(W.gvt(x, "dmPart") or "")
               and str(W.gvt(x, "dmPart")) not in pool]
        if blks is None:
            todo = bad if (bad and len(bad) >= len(radars)) else []
        else:
            todo = [x for x in bad
                    if str(W.gvt(x, "blk") or "").lower() in blks]
        for x in todo:
            r = _fix_sensor_dmpart(x, pool)
            if r:
                for old_dm, new_dm in r:
                    fixes.append({"blk": str(W.gvt(x, "blk")), "from": old_dm,
                                  "to": new_dm})

    sens = W.first(tree, "sensors")
    if isinstance(sens, dict):
        _one(sens)
    mods = W.first(tree, "modifications")
    if isinstance(mods, dict):
        for mk in list(mods.keys()):
            m = W.first(mods, mk)
            eff = W.first(m, "effects") if isinstance(m, dict) else None
            es = W.first(eff, "sensors") if isinstance(eff, dict) else None
            if isinstance(es, dict):
                _one(es)
    return fixes


def _clean_orphan_radar_dm_parts(tree, hb):
    """删掉 DamageParts/sensor 里模型中没有命中部件的天线部件（旧注入留下的孤儿）；
    组里只剩装甲/HP 标量时整组删掉（和 _rm_radar 一致）。返回删除数。"""
    if not hb:
        return 0
    dmg = W.first(tree, "DamageParts")
    g = W.first(dmg, "sensor") if isinstance(dmg, dict) else None
    if not isinstance(g, dict):
        return 0
    n = 0
    for pk in list(g.keys()):
        s = str(pk)
        if s.endswith("_dm") and s.lower() not in hb:
            del g[Name.of(s)]
            n += 1
    left = [str(k) for k in g.keys()
            if str(k) not in ("armorClass", "armorThickness", "hp")]
    if not left:
        del dmg[Name.of("sensor")]
        n += 1
    return n


def _radar_anim_sync(tree, src, has_anim, add=True):
    """雷达动画三字段：模型有雷达天线/动画节点才写；没有（且不是原生带 antiAirComplexMenu
    的车）就确保不残留——radarAnimVar 指向不存在的节点会让雷达停车状态卡住。
    has_anim: True/False/None(查不到模型)；add=False=只做清理不补字段（已有雷达的原生车）。"""
    out = []
    if not add or has_anim is False:
        return out
    fields = ("radarAnimVar", "radarDeployTime", "radarAntenaSpeed")
    for f in fields:
        if W.first(tree, f) is not None or src.get(f) is None:
            continue
        v = src[f]
        if isinstance(v, str):
            W.set_str(tree, f, v)
        else:
            W.set_float(tree, f, float(v))
        out.append(f)
    return out


def _strip_radar_parking(tree, has_anim):
    """无雷达天线动画节点的车：删掉 sensor 条目里的 radarParkingAzimuth。

    实测全库规律：写 radarParkingAzimuth=180 的原生雷达车（Gepard I/II、PRTL）**都配了**
    radarAnimVar+radarDeployTime+radarAntenaSpeed（且模型有雷达天线节点）；没有动画字段的
    原生雷达车要么不写 radarParkingAzimuth（Lvkv 90C/Chaparral/Tor/风暴者），要么写 0
    （Pantsir，且带 radarDeployTime=3）。Wiesel 模型没有 radar 天线节点、又不写动画三字段，
    却留了 180 → 天线一直停在停放位，搜索雷达永不扫描（fix277）。
    返回被删条目的 blk 列表。"""
    if has_anim is not False:
        return []
    out = []

    def _one(sens):
        for x in (W.all_of(sens, "sensor") or []):
            if not (isinstance(x, dict) and _is_radar_blk(W.gvt(x, "blk"))):
                continue
            v = W.gv(x, "radarParkingAzimuth")
            if v is None or float(v) == 0:
                continue      # 0 = 不用停放（Pantsir 原生就这样），不动
            W.set_float(x, "radarParkingAzimuth", 0.0)   # Pantsir 式：0 + 展开字段
            out.append(str(W.gvt(x, "blk")))

    sens = W.first(tree, "sensors")
    if isinstance(sens, dict):
        _one(sens)
    mods = W.first(tree, "modifications")
    if isinstance(mods, dict):
        for mk in list(mods.keys()):
            m = W.first(mods, mk)
            eff = W.first(m, "effects") if isinstance(m, dict) else None
            es = W.first(eff, "sensors") if isinstance(eff, dict) else None
            if isinstance(es, dict):
                _one(es)
    return out


def _radar_aa_fields(tree, src):
    """补 AA 炮的雷达目标跟踪配置：commonWeapons/Weapon 的 targetMsl + targetPriority。
    原生带雷达的 SPAA（Gepard/Wiesel2/PRTL/PGZ-88/M247…）都有；Wiesel 1A4 原版没有，
    缺了引擎 hasTargetTrack()=false → AA 面板没有「目标锁定」按钮、雷达不跟踪。
    （只增不删；_rm_radar 时若与 donor 相同再清掉。）"""
    out = []
    if not isinstance(src, dict):
        return out
    # fix287：AA 菜单/AA 武器字段只给防空车（SPAA / 已有 aac）；虎王/鼠式重坦加雷达不挂 AA 面板。
    # fix288 用户澄清：虎王这套雷达本来就不支持锁定（不是 bug）→ 保持原样，不为锁定改虎王。
    aa = _is_aa_unit(tree)
    am = src.get("aa_menu")
    if aa and isinstance(am, dict) and W.first(tree, "antiAirComplexMenu") is None:
        tree[Name.of("antiAirComplexMenu")] = [copy.deepcopy(am)]
        out.append("antiAirComplexMenu")
    # 身份/展开：Gepard I/II 与 Pantsir 都有 onRadarAs；Pantsir 用 radarAnimations、Gepard 用顶层三字段
    onr = src.get("onRadarAs")
    if onr and W.gvt(tree, "onRadarAs") is None:
        W.set_str(tree, "onRadarAs", str(onr)); out.append("onRadarAs")
    # P1（fix286）：模型无雷达节点 → 零 anim 形态（不写 radarDeployTime/radarAnimVar/radarAntenaSpeed）
    if _model_has_radar_anim(tree) is not False:
        if W.first(tree, "radarDeployTime") is None and src.get("radarDeployTime") is not None:
            W.set_float(tree, "radarDeployTime", float(src["radarDeployTime"])); out.append("radarDeployTime")
        for f in ("radarAnimVar", "radarAntenaSpeed"):
            if W.first(tree, f) is None and src.get(f) is not None:
                v = src[f]
                if isinstance(v, str): W.set_str(tree, f, v)
                else: W.set_float(tree, f, float(v))
                out.append(f)
    # 虎王式可用配方（旧三字段 + 原版天线 dmPart）不需要 radarAnimations/animatedBones
    if not aa:
        return out
    aw = src.get("aa_weapon")
    if not isinstance(aw, dict) or not aw:
        return out
    w = main_weapon(tree)
    if not isinstance(w, dict):
        return out
    wkeys = []
    for k in ("targetMsl", "targetPriority", "AttackShellMaxRadius", "forestallTime",
              "shellGroundRangeMax", "targetPriorityDefault", "targetPriorityMin"):
        v = aw.get(k)
        if v is None:
            continue
        if W.first(w, k) is None:
            w[Name.of(k)] = [copy.deepcopy(v)]
            out.append(k)
            wkeys.append(k)
    if wkeys:
        out += _sync_weapon_keys_to_effects(tree, w, wkeys)
    # 注：Wiesel2/Lvkv 原生无 animatedBones 也能用雷达；Wiesel 模型没有雷达天线节点，
    # 用无线电天线 antenna_01/02 顶替没有依据（A_radar.md）→ 不再补 animatedBones。
    return out


def _same_node(a, b):
    try:
        return W.flatten_tree(a) == W.flatten_tree(b)
    except Exception:
        return False


def _damage_part_names(tree):
    """DamageParts 里所有部件名。**引擎解析 sensor.dmPart 查的是 DamageParts，不是模型 hitbox**：
    虎王/鼠式注入的 antenna_target_location_dm 不在模型里照样被识别（stat 卡「系统」有搜索/跟踪雷达天线）。"""
    out = set()
    dmg = W.first(tree, "DamageParts")
    if not isinstance(dmg, dict):
        return out
    for gk in dmg.keys():
        g = W.first(dmg, gk)
        if isinstance(g, dict):
            for pk in g.keys():
                out.add(str(pk))
    return out


def _has_gepard_radar(tree):
    try:
        return any(str(W.gvt(x, "blk") or "").lower() in
                   ("gamedata/sensors/de_gepard_sr.blk", "gamedata/sensors/de_gepard_fr.blk")
                   for x in (W.all_of(W.first(tree, "sensors"), "sensor") or [])
                   if isinstance(x, dict))
    except Exception:
        return False


_GEPARD_RADAR_BLKS = ("gamedata/sensors/de_gepard_sr.blk", "gamedata/sensors/de_gepard_fr.blk")
_W2_RADAR_BLKS = ("gamedata/sensors/uk_thales_adad_search.blk", "gamedata/sensors/uk_thales_adad_track.blk")


def _has_w2_radar(tree):
    try:
        return any(str(W.gvt(x, "blk") or "").lower() in _W2_RADAR_BLKS
                   for x in (W.all_of(W.first(tree, "sensors"), "sensor") or [])
                   if isinstance(x, dict))
    except Exception:
        return False


def _restore_donor_dmparts(tree, src):
    """把已注入 GPS 雷达 sensor 条目的 dmPart 还原成 Gepard 原版（天线部件）。
    虎王/鼠式就是 antenna_target_location_dm/antenna_target_tagging_dm（不在模型、但在 DamageParts/sensor 里）
    被引擎识别；之前 fix275 改成 optic_gun_dm 反而偏离了能用的配方。"""
    out = []
    dm = {}
    for x in (W.all_of(src.get("sensors"), "sensor") or []):
        if isinstance(x, dict) and _is_radar_blk(W.gvt(x, "blk")):
            dm[str(W.gvt(x, "blk")).lower()] = [str(v) for v in (x.get(Name.of("dmPart")) or [])]
    sens = W.first(tree, "sensors")
    if not isinstance(sens, dict):
        return out
    for x in (W.all_of(sens, "sensor") or []):
        if not isinstance(x, dict):
            continue
        b = str(W.gvt(x, "blk") or "").lower()
        want = dm.get(b)
        if not want:
            continue
        cur = [str(v) for v in (x.get(Name.of("dmPart")) or [])]
        if cur != want:
            x[Name.of("dmPart")] = [W.Str(v) for v in want]
            out.append("%s: dmPart %s→%s" % (b.rsplit("/", 1)[-1], ",".join(cur) or "(无)", ",".join(want)))
        # 停放角也还原成 Gepard 原版（180）：虎王式可用配方就是 180 + 动画三字段
        dsen = None
        for y in (W.all_of(src.get("sensors"), "sensor") or []):
            if isinstance(y, dict) and str(W.gvt(y, "blk") or "").lower() == b:
                dsen = y
                break
        if isinstance(dsen, dict) and W.gv(dsen, "radarParkingAzimuth") is not None \
                and W.gv(x, "radarParkingAzimuth") is None:
            W.set_float(x, "radarParkingAzimuth", float(W.gv(dsen, "radarParkingAzimuth")))
            out.append("%s: 补 radarParkingAzimuth=%s" % (b.rsplit("/", 1)[-1],
                       W.num_plain(W.gv(dsen, "radarParkingAzimuth"))))
    return out


def _add_sensor_group(tree, src, added):
    """保留/补上 DamageParts/sensor（Gepard 原版有天线部件；不删模型里没有的条目——
    engine 的 DamageParts 是按块定义的，雷达 sensor 的 dmPart 在这块里能查到）。"""
    dmg = W.first(tree, "DamageParts")
    grp_src = src.get("sensor_group") if isinstance(src, dict) else None
    if not (isinstance(dmg, dict) and isinstance(grp_src, dict)):
        return
    g = W.first(dmg, "sensor")
    if not isinstance(g, dict):
        dmg[Name.of("sensor")] = [copy.deepcopy(grp_src)]
        added.append("DamageParts/sensor(antenna)")
        return
    n = 0
    for pk in grp_src.keys():
        pv = W.first(grp_src, pk)
        if not isinstance(pv, dict) or str(pk) in ("armorClass", "armorThickness", "hp"):
            continue
        if W.first(g, pk) is None:
            g[Name.of(pk)] = [copy.deepcopy(pv)]
            n += 1
    if n:
        added.append("antenna_dm×%d" % n)


def _is_aa_unit(tree):
    """是不是「防空雷达车」（有 antiAirComplexMenu / SPAA 类型）：只有它们才补 AA 菜单 + AA 武器字段。
    虎王/鼠式这类重坦加雷达不补 AA 菜单（旧注入本来也没有；给重坦挂 AA 菜单只会多出用不上的面板）。"""
    try:
        if W.first(tree, "antiAirComplexMenu") is not None:
            return True
        t = str(W.gvt(tree, "type") or "").lower()
        ec = str(W.gvt(tree, "expClass") or "").lower()
        return t == "typespaa" or ec == "exp_spaa"
    except Exception:
        return False


def _sensor_group_parts(tree):
    """DamageParts/sensor 组里的部件名（去掉 armor 标量）。"""
    dmg = W.first(tree, "DamageParts")
    g = W.first(dmg, "sensor") if isinstance(dmg, dict) else None
    if not isinstance(g, dict):
        return []
    return [str(k) for k in g.keys()
            if str(k).endswith("_dm") and not str(k).startswith("armor")]


def _ensure_radar_antenna_part(tree, added):
    """fix287 新方向：给雷达在模型里「找一个真实存在的天线命中部件」。

    依据（全库统计，D_model/A_radar）：68/68 台原生带搜索雷达的车，`DamageParts/sensor` 组里
    至少有一个部件真实存在于自己模型的 `_dm_skeleton`/`_collision`（Gepard/W2 的
    antenna_target_location_dm、Lvkv 的 location_dm、Falcon 的 tagging_dm…）；而工具注入的
    三台车（鼬鼠 1A4 / 虎王 / 鼠式）模型里一个 `antenna_target_*` 都没有 → 组里全是悬空名。
    Lvkv 反证：搜索 sensor 的 dmPart=tagging_dm 在模型里不存在、但组里 location_dm 存在，照扫；
    W2 的 dmPart 在组里。→ 引擎的雷达天线按「sensor 组里能落到模型上的部件」取。
    修法（纯 blk、不改模型、不动原生车）：模型没有雷达节点时，把目标自己一个真实存在且不关键的
    部件（优先 equipment_body_turret/radio_station_dm）从原组挪进 sensor 组当雷达天线。
    返回挪动的部件名或 None。"""
    hb = _model_hitboxes(tree)
    if not hb:
        return None
    parts = _sensor_group_parts(tree)
    if any(p.lower() in hb for p in parts):
        return None      # 组里已有真实部件（原生车/已修过）→ 不动
    dmg = W.first(tree, "DamageParts")
    eq = W.first(dmg, "equipment_body_turret") if isinstance(dmg, dict) else None
    cand = None
    if isinstance(eq, dict):
        eqparts = [str(k) for k in eq.keys() if str(k).endswith("_dm")]
        for c in ("radio_station_dm", "electronic_equipment_dm", "electronic_equipment_01_dm"):
            if c in eqparts and c.lower() in hb and len(eqparts) > 1:
                cand = c
                break
    if cand is None:
        return None
    g = W.first(dmg, "sensor")
    if not isinstance(g, dict):
        return None
    moved = copy.deepcopy(W.first(eq, cand))
    del eq[Name.of(cand)]
    # 放进 sensor 组：保持「armor 标量在前、部件在后」，把真实部件排在悬空天线名之前
    try:
        scalar_keys = [k for k in g.keys() if str(k) in ("armorClass", "armorThickness", "hp")]
        rest = [(k, W.first(g, k)) for k in g.keys() if str(k) not in ("armorClass", "armorThickness", "hp")]
        newg = {}
        for k in scalar_keys:
            newg[Name.of(str(k))] = [W.first(g, k)]
        newg[Name.of(cand)] = moved
        for k, v in rest:
            newg[Name.of(str(k))] = v
        # 保留原装甲标量值：用 mk_section 递归转换；部件已是真实块
        sec = W.mk_section(newg)
        dmg[Name.of("sensor")] = [sec]
    except Exception:
        try:
            g[Name.of(cand)] = moved
        except Exception:
            return None
    added.append("雷达天线=%s（从 equipment_body_turret 挪进 DamageParts/sensor；模型无 antenna_target_*）" % cand)
    return cand


def _radar_unrelocate(tree):
    """把 `_ensure_radar_antenna_part` 挪进 sensor 组的真实部件挪回 equipment_body_turret（卸载雷达时）。"""
    dmg = W.first(tree, "DamageParts")
    g = W.first(dmg, "sensor") if isinstance(dmg, dict) else None
    eq = W.first(dmg, "equipment_body_turret") if isinstance(dmg, dict) else None
    if not (isinstance(g, dict) and isinstance(eq, dict)):
        return []
    fix = []
    for pk in list(g.keys()):
        s = str(pk)
        if s.endswith("_dm") and not s.startswith("antenna_target_"):
            if W.first(eq, s) is None:
                eq[Name.of(s)] = [copy.deepcopy(W.first(g, pk))]
            del g[Name.of(s)]
            fix.append(s)
    return fix


def _radar_sensor_override_issues(tree):
    """启用的改装件 effects/sensors 会把顶层 sensors 盖掉（unit 没写 effects 时吃全局定义）。

    fix288 真因：鼬鼠 1A4 的 `modern_tank_laser_rangefinder` 只有 tier（unit 无 effects）→ 吃全局
    `effects/sensors=[LaserDesignatorSensor]`；用户存档默认启用激光测距 → 顶层的雷达 sensors 被盖掉。
    原生带激光雷达车（Gepard II/W2/Lvkv/Maus/虎王）都在 unit 的 effects/sensors 里列了雷达。"""
    out = []
    top = W.first(tree, "sensors")
    radars = {str(W.gvt(x, "blk") or "").lower()
              for x in (W.all_of(top, "sensor") or [])
              if isinstance(x, dict) and _is_radar_blk(W.gvt(x, "blk"))}
    if not radars:
        return out
    mods = W.first(tree, "modifications")
    if not isinstance(mods, dict):
        return out
    for mk in mods.keys():
        m = W.first(mods, str(mk))
        eff = W.first(m, "effects") if isinstance(m, dict) else None
        es = W.first(eff, "sensors") if isinstance(eff, dict) else None
        if not isinstance(es, dict):
            g = _global_mod_effects(str(mk))
            es = W.first(g, "sensors") if isinstance(g, dict) else None
        if not isinstance(es, dict):
            continue
        eblks = [str(W.gvt(x, "blk") or "").lower()
                 for x in (W.all_of(es, "sensor") or []) if isinstance(x, dict)]
        # fix290 A：只在「有效 sensors 里一个雷达都没有」时判遮盖（真丢雷达）；换雷达/换跟踪器
        # （Boxer 3105/Hunter/Harimau 的 laser_rangefinder_lws 把 BMP 自动跟踪器换成 Leclerc 的）
        # 仍含 type=radar → 是改装件换型，不算丢。
        if any(_is_radar_blk(b) for b in eblks):
            continue
        out.append("改装件 %s 的 effects/sensors 覆盖了顶层雷达（缺 %s）→ 重新勾选雷达修复"
                   "（会把雷达一起写进该改装件 effects/sensors）"
                   % (mk, "/".join(sorted(str(b).rsplit("/", 1)[-1] for b in radars)[:2])))
    return out


def _radar_issues(tree):
    """现有雷达为什么引擎不认（equipped/detail 用）。"""
    out = []
    hb = _model_hitboxes(tree)
    valid = set(hb or set()) | _damage_part_names(tree)
    # fix287：AA 车/非 AA 车都不再用「sensor.dmPart 是否在模型里」当判据（Lvkv 反证：搜索 dmPart 悬空
    # 照样能用）。真正的模型侧判据改成：DamageParts/sensor 组里**至少有一个**部件真实存在于模型
    # （68/68 原生搜索雷达车满足；工具注入的鼬鼠/虎王/鼠式一台都不满足）。
    _is_aa = W.first(tree, "antiAirComplexMenu") is not None
    _gep_radar = _has_gepard_radar(tree) or _has_w2_radar(tree)
    if _gep_radar and hb:
        gparts = _sensor_group_parts(tree)
        if not any(p.lower() in hb for p in gparts):
            out.append("DamageParts/sensor 组里没有模型里真实存在的天线命中部件（雷达没有可绑定的天线）"
                       "→ 重新勾选雷达修复（会把车上一个真实部件挪进 sensor 组当雷达天线）")
    # fix290 A：不限 Gepard/W2 源——所有带顶层雷达的车（FCS 单元 Type 81/Sky Sabre/Buk-M3 等）
    # 只要某改装件启用的 effects/sensors 会把顶层雷达盖掉 → 判未装、重勾触发 effects 合并修复。
    out += _radar_sensor_override_issues(tree)
    # 雷达源配置检查（fix285）：Wiesel 1A4 模型没有雷达天线节点；猎豹 de_gepard_sr 的 FSM 带
    # parkAntenna（依赖雷达天线展开动画）→ 换成 Wiesel 2 的 uk_thales_adad_search/track
    # （FSM 只有 main/search 与 main/lock/track，无 parkAntenna；Wiesel2 同底盘原生雷达）。
    _is_old_gep = _has_gepard_radar(tree)
    # P1（fix286）：AA 车且模型无雷达节点（如鼬鼠）→ 必须零 anim 形态（Lvkv/Falcon 原生可用形态）
    # fix290 A 顺带：只对工具注入源（Gepard/W2 系）判——原生跟踪器类（M163/Chaparral/Machbet）模型
    # 没有雷达节点但自带 radarAnimVar 等原生字段，不能误标「未装」（否则点重勾会把原生字段清掉）。
    if _is_aa and _gep_radar and _model_has_radar_anim(tree) is False:
        bad_anim = [f for f in ("radarAnimVar", "radarDeployTime", "radarAntenaSpeed")
                    if W.first(tree, f) is not None]
        for x in (W.all_of(W.first(tree, "sensors"), "sensor") or []):
            if isinstance(x, dict) and _is_radar_blk(W.gvt(x, "blk")) and W.gv(x, "radarParkingAzimuth") is not None:
                bad_anim.append("sensor.radarParkingAzimuth")
        if bad_anim:
            out.append("模型无雷达节点却还有 %s → 重新勾选雷达改零 anim 形态"
                       % "/".join(sorted(set(bad_anim))))
    if _is_old_gep and _is_aa and _model_has_radar_anim(tree) is False:
        out.append("旧猎豹雷达源带 parkAntenna（靠雷达天线展开动画），本车模型没有雷达节点 → 重新勾选雷达可换成 Wiesel 2 雷达源（无 parkAntenna/无展开动画）")
    elif _has_w2_radar(tree):
        _noanim = _model_has_radar_anim(tree) is False
        miss = []
        if not _noanim and W.first(tree, "radarAnimVar") is None:
            miss.append("radarAnimVar")
        if _is_aa_unit(tree) and W.first(tree, "antiAirComplexMenu") is None:
            miss.append("antiAirComplexMenu")
        if miss:
            out.append("Wiesel2 雷达配置不全（缺 %s）" % "/".join(miss))
    elif _is_old_gep:
        miss = []
        if W.first(tree, "radarDeployTime") is None:
            miss.append("radarDeployTime")
        if W.first(tree, "radarAnimVar") is None and W.first(tree, "radarAnimations") is None:
            miss.append("radarAnimVar/radarAnimations")
        if miss:
            out.append("Gepard 雷达配置不全（缺 %s）" % "/".join(miss))
    return out


_RADAR_CATALOG = None


def _radar_catalog():
    global _RADAR_CATALOG
    if _RADAR_CATALOG is not None:
        return _RADAR_CATALOG
    doc = {}
    try:
        from app.core import PROGRAM_DIR
        p = Path(PROGRAM_DIR) / "data" / "radar-sources.json"
        if p.is_file():
            doc = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        doc = {}
    _RADAR_CATALOG = (doc.get("sensors") if isinstance(doc, dict) else {}) or {}
    return _RADAR_CATALOG


def _radar_sensor_block(rec):
    """按源条目完整字段重建 sensor 条目（保留 turretIndex/designationTurretIndex/
    designationFromBody/radarParkingAzimuth/powerButtonIdx；不写 onRadarAs）。"""
    blk = str(rec.get("blk") or "")
    d = {Name.of("blk"): [W.Str(blk)]}
    dm = rec.get("dmPart") or []
    if dm:
        d[Name.of("dmPart")] = [W.Str(str(x)) for x in dm if x]
    flds = rec.get("fields") or {}
    for key, typ in (("turretIndex", "i"), ("designationTurretIndex", "i"),
                     ("designationFromBody", "b"), ("radarParkingAzimuth", "f"),
                     ("powerButtonIdx", "i")):
        v = flds.get(key)
        if v is None:
            if key == "turretIndex":
                v = rec.get("turretIndex")
            else:
                continue
        try:
            if typ == "i":
                d[Name.of(key)] = [Int(int(v))]
            elif typ == "f":
                d[Name.of(key)] = [Float(float(v))]
            else:
                d[Name.of(key)] = [W.Bool(bool(v))]
        except Exception:
            continue
    return W.mk_section(d)


def _is_radar_blk(b):
    """是不是雷达 sensor：优先查 catalog 的 isRadar（按 sensor blk type=='radar'）；
    查不到再退回文件名关键字（fix272）。"""
    b = str(b or "").strip()
    if not b:
        return False
    try:
        rec = _radar_catalog().get(b) or {}
        if rec.get("isRadar") is not None:
            return bool(rec.get("isRadar"))
    except Exception:
        pass
    bb = b.lower()
    return any(k in bb for k in ("radar", "_sr.", "_fr.", "search", "track"))

_GLOBAL_MODS_CACHE = None


def _global_mod_effects(mod_name):
    """全局改装件定义里的 effects（`char/config/modifications.blk` → modifications/<mod>/effects）。

    fix288 真因：unit 的 `modifications/<mod>` 只覆盖它自己写了的字段，其余吃全局定义。
    `modern_tank_laser_rangefinder` 的**全局** effects/sensors = [LaserDesignatorSensor]；
    鼬鼠 1A4 的 unit 块只有 `tier`（没有 effects）→ 一旦启用激光测距改装件（用户存档默认启用），
    生效的 effects.sensors 就把顶层 `sensors` 里的雷达盖掉 → 雷达全黑。原生带激光雷达车
    （Gepard II / W2 / Lvkv / Maus / 虎王）都在 unit 的 effects/sensors 里把雷达条目一起列上。"""
    global _GLOBAL_MODS_CACHE
    if _GLOBAL_MODS_CACHE is None:
        _GLOBAL_MODS_CACHE = {}
        try:
            P = W.Package("char", Path(W.GAME) / "client" / "char.vromfs.bin")
            P.open()
            t = P.load(P.resolve("config/modifications.blk"))
            _GLOBAL_MODS_CACHE = W.first(t, "modifications") or {}
        except Exception:
            _GLOBAL_MODS_CACHE = {}
    m = W.first(_GLOBAL_MODS_CACHE, str(mod_name)) if isinstance(_GLOBAL_MODS_CACHE, dict) else None
    return W.first(m, "effects") if isinstance(m, dict) else None


def _merge_radar_into_effects(tree, sens_src, remove=False):
    """把雷达 sensor 条目按 blk 去重合并进 modifications/*/effects/sensors。

    雷达与激光测距要**共存**：保留原有 LaserDesignatorSensor，只增/删雷达自己的条目。
    fix288：unit 的改装件如果**没写 effects/sensors**，会吃全局 definition 的 effects/sensors
    （如 modern_tank_laser_rangefinder → [LaserDesignatorSensor]）→ 启用时盖掉顶层雷达
    （鼬鼠 1A4 全黑真因）。这类改装件：把全局 effects 整块复制进 unit（或只补 sensors），
    再把雷达条目并进 sensors（等价于原生带激光雷达车的写法）。"""
    added = []
    donor = [copy.deepcopy(x) for x in (W.all_of(sens_src, "sensor") or []) if isinstance(x, dict)]
    if not donor:
        return added
    dblks = [str(W.gvt(x, "blk") or "").lower() for x in donor]
    mods = W.first(tree, "modifications")
    if not isinstance(mods, dict):
        return added
    for mk in list(mods.keys()):
        m = W.first(mods, str(mk))
        if not isinstance(m, dict):
            continue
        eff = W.first(m, "effects")
        sens = W.first(eff, "sensors") if isinstance(eff, dict) else None
        if not isinstance(sens, dict):
            if remove:
                continue
            g = _global_mod_effects(str(mk))
            gs = W.first(g, "sensors") if isinstance(g, dict) else None
            if not isinstance(gs, dict):
                continue
            try:
                if isinstance(eff, dict):
                    eff[Name.of("sensors")] = [copy.deepcopy(gs)]
                else:
                    m[Name.of("effects")] = [copy.deepcopy(g)]
            except Exception:
                continue
            eff = W.first(m, "effects")
            sens = W.first(eff, "sensors")
            added.append("effects/%s=复制全局effects(带sensors：启用时会盖顶层雷达)" % mk)
        cur = [x for x in (W.all_of(sens, "sensor") or []) if isinstance(x, dict)]
        if remove:
            keep = [x for x in cur if str(W.gvt(x, "blk") or "").lower() not in dblks]
            if len(keep) != len(cur):
                sens[Name.of("sensor")] = keep
                added.append("effects/%s/sensors=删除雷达条目" % mk)
        else:
            have = {str(W.gvt(x, "blk") or "").lower() for x in cur}
            new = [copy.deepcopy(x) for x, b in zip(donor, dblks) if b not in have]
            if new:
                sens[Name.of("sensor")] = new + cur   # 雷达条目排前面（与原生 W2/Gepard 一致）
                added.append("effects/%s/sensors+%d" % (mk, len(new)))
    return added

def sync_samegun_effects_weapon(tree, unit=None, arch=None):
    """fix290 B：把顶层 Weapon 写进「同 trigger + 同 blk」的改装件 effects/commonWeapons/Weapon 快照。

    背景（effects 覆写层）：改装件启用时 effects 的 Weapon 按 trigger 覆盖顶层。若快照是旧的
    （用户改过顶层），启用 smoke、附加装甲等改装件就会把顶层改动盖回去
    （虎王 smoke：bullets 70 vs 7000、缺 stabilizerDmPart、旧 limitsTable；鼠式 smoke 缺 stabilizerDmPart）。
    规则：**同 trigger + 同 blk** 才重建为顶层当前快照；不同 trigger/blk（换炮/换武器）= 有意改写，不动。
    传 unit+arch 时进一步只同步「顶层武器相对该车原版快照确实被改过」的 (trigger,blk) ——
    原厂数据本身不一致（顶层==原版）的原生车不动（例如 Gepard 1a2 的 smoke 旧快照）。
    返回写入说明列表。"""
    out = []
    mods = W.first(tree, "modifications")
    topcw = W.first(tree, "commonWeapons")
    if not isinstance(mods, dict) or not isinstance(topcw, dict):
        return out
    tws = [x for x in (W.all_of(topcw, "Weapon") or []) if isinstance(x, dict)]
    by = {}
    for x in tws:
        tr = str(W.gvt(x, "trigger") or "")
        bk = str(W.gvt(x, "blk") or "").lower()
        if tr and bk:
            by[(tr, bk)] = x
    if not by:
        return out
    edited = None     # None = 不知道原版 → 所有同枪都算；set = 只同步这些 (trigger,blk)
    if unit and arch is not None:
        try:
            raw = W.baseline_load(unit)
            if raw:
                bt = W.dec(raw, arch)
                bcw = W.first(bt, "commonWeapons")
                bws = [x for x in (W.all_of(bcw, "Weapon") or []) if isinstance(x, dict)] \
                    if isinstance(bcw, dict) else []
                bmap = {}
                for x in bws:
                    tr = str(W.gvt(x, "trigger") or "")
                    bk = str(W.gvt(x, "blk") or "").lower()
                    if tr and bk:
                        bmap[(tr, bk)] = W.flatten_tree(x)
                edited = set()
                for pair, tw in by.items():
                    try:
                        if bmap.get(pair) != W.flatten_tree(tw):
                            edited.add(pair)
                    except Exception:
                        edited.add(pair)
        except Exception:
            edited = None
    # 原版快照对比：只有「本车顶层武器被改过」才重建同枪快照（用户改过的车）；
    # 原厂数据本身不一致（顶层==原版，如 Gepard 1a2 的 smoke 旧快照）→ 不动原生车。
    # 一旦确认是本车被改过 → 该车所有「同 trigger+同 blk」的 effects Weapon 都重建为顶层快照
    # （不只是被改的那管；虎王还有 gunner3 的 barrelDP 旧值也一并写齐）。
    if edited is not None and not edited:
        return out
    for mk in list(mods.keys()):
        m = W.first(mods, str(mk))
        eff = W.first(m, "effects") if isinstance(m, dict) else None
        cw = W.first(eff, "commonWeapons") if isinstance(eff, dict) else None
        if not isinstance(cw, dict):
            continue
        ews = [x for x in (W.all_of(cw, "Weapon") or []) if isinstance(x, dict)]
        if not ews:
            continue
        newlist = []
        touched = False
        for ew in ews:
            tr = str(W.gvt(ew, "trigger") or "")
            bk = str(W.gvt(ew, "blk") or "").lower()
            tw = by.get((tr, bk))
            if tw is None:
                newlist.append(ew)      # 不同 trigger/blk：换炮/换武器，有意改写，不动
                continue
            try:
                same = W.flatten_tree(ew) == W.flatten_tree(tw)
            except Exception:
                same = False
            if same:
                newlist.append(ew)
                continue
            snap = copy.deepcopy(tw)
            newlist.append(snap)
            touched = True
            out.append("%s/effects/Weapon[%s]=顶层当前快照(%d 键)" % (mk, tr, len(snap.keys())))
        if touched:
            cw[Name.of("Weapon")] = newlist
    return out


def _strip_anim_fields(tree, added):
    """P1（fix286）：模型没有雷达天线/动画节点（无 radar_drive/radar_deploy/antenna_target_location）
    时，写 radarAnimVar/radarAntenaSpeed/radarDeployTime/radarParkingAzimuth 会让引擎去绑不存在的
    动画节点（Lvkv/Falcon 原生可用形态是完全没有 anim 字段）→ 清掉，做成零 anim 形态。"""
    n = 0
    for f in ("radarAnimVar", "radarDeployTime", "radarAntenaSpeed"):
        if Name.of(f) in tree:
            del tree[Name.of(f)]
            n += 1

    def _one(sens):
        nonlocal n
        if not isinstance(sens, dict):
            return
        for x in (W.all_of(sens, "sensor") or []):
            if isinstance(x, dict) and _is_radar_blk(W.gvt(x, "blk")) and W.gv(x, "radarParkingAzimuth") is not None:
                del x[Name.of("radarParkingAzimuth")]
                n += 1

    _one(W.first(tree, "sensors"))
    mods = W.first(tree, "modifications")
    if isinstance(mods, dict):
        for mk in list(mods.keys()):
            m = W.first(mods, str(mk))
            eff = W.first(m, "effects") if isinstance(m, dict) else None
            es = W.first(eff, "sensors") if isinstance(eff, dict) else None
            if isinstance(es, dict):
                _one(es)
    if n:
        added.append("清anim字段×%d（模型无雷达节点→零anim形态）" % n)


def _migrate_to_w2_radar(tree, src, added):
    """把已注入的猎豹雷达（de_gepard_sr/fr，FSM 带 parkAntenna）换成 Wiesel 2 的
    uk_thales_adad_search/track（无 parkAntenna；Wiesel2 同底盘原生雷达）。同步 W2 的
    radarAnimVar=radar_drive / radarAntenaSpeed=7200（删 radarDeployTime）、onRadarAs=sam、
    antiAirComplexMenu=W2；sensors 的 dmPart 随后由 _repair_radar_sensors 回退到模型已有的 optic 命中部件。"""
    new = [copy.deepcopy(x) for x in (W.all_of(src.get("sensors"), "sensor") or []) if isinstance(x, dict)]
    if not new:
        return

    def _swap(sens):
        if not isinstance(sens, dict):
            return
        keep = [x for x in (W.all_of(sens, "sensor") or [])
                if isinstance(x, dict) and not _is_radar_blk(W.gvt(x, "blk"))]
        sens[Name.of("sensor")] = keep + [copy.deepcopy(x) for x in new]

    _swap(W.first(tree, "sensors"))
    mods = W.first(tree, "modifications")
    if isinstance(mods, dict):
        for mk in list(mods.keys()):
            m = W.first(mods, str(mk))
            eff = W.first(m, "effects") if isinstance(m, dict) else None
            es = W.first(eff, "sensors") if isinstance(eff, dict) else None
            if isinstance(es, dict) and any(isinstance(x, dict) and _is_radar_blk(W.gvt(x, "blk"))
                                            for x in (W.all_of(es, "sensor") or [])):
                _swap(es)
    added.append("换雷达源→Wiesel2(%s)" % ",".join(str(W.gvt(x, "blk")).split("/")[-1] for x in new))
    if _model_has_radar_anim(tree) is False:
        # P1：鼬鼠无 animtree/雷达节点 → 零 anim 字段（对齐 Lvkv/Falcon 原生形态）
        _strip_anim_fields(tree, added)
    else:
        v = src.get("radarAnimVar")
        if v:
            W.set_str(tree, "radarAnimVar", str(v))
        v = src.get("radarAntenaSpeed")
        if v is not None:
            W.set_float(tree, "radarAntenaSpeed", float(v))
        if src.get("radarDeployTime") is None and Name.of("radarDeployTime") in tree:
            del tree[Name.of("radarDeployTime")]
            added.append("删radarDeployTime(无展开)")
    # fix291：onRadarAs / antiAirComplexMenu 只给防空车（SPAA / 已有 aac）；重坦（鼠式）迁 W2 源
    # 时不改 onRadarAs（保持原生 tracked）、不挂 AA 菜单/AA7（跟虎王一样）。
    if _is_aa_unit(tree):
        onr = src.get("onRadarAs")
        if onr and W.gvt(tree, "onRadarAs") != str(onr):
            W.set_str(tree, "onRadarAs", str(onr))
            added.append("onRadarAs")
        am = src.get("aa_menu")
        if isinstance(am, dict):
            tree[Name.of("antiAirComplexMenu")] = [copy.deepcopy(am)]
            added.append("antiAirComplexMenu=Wiesel2")


def _inj_radar(tree, src, params):
    """防空车雷达：sensors 块（搜索+跟踪雷达）+ DamageParts/sensor 组（天线部件）
    + 雷达动画字段（radarAnimVar/radarDeployTime/radarAntenaSpeed）
    + AA 炮目标跟踪配置（commonWeapons/Weapon 的 targetMsl/targetPriority）。

    2026-12-14 实测根因（Wiesel 1A4 依旧全黑，见 fix275）：
    * 引擎按 sensor.dmPart 把传感器挂到伤害部件；Wiesel 模型没有
      antenna_target_location_dm / antenna_target_tagging_dm → 两条雷达 sensor 不被创建
      → PPI 全黑、目标列表空、无锁定/扫描模式按钮（sensors 里明明有）。
      修：dmPart 不在模型命中部件里时回退到目标已有部件（optic_gun_dm/optic_turret_dm…），
      并清掉 DamageParts/sensor 里模型没有的孤儿天线部件。
    * radarAnimVar/radarDeployTime 指向不存在的雷达节点（Wiesel 无 radar_drive/radar_deploy）
      → 雷达停车状态卡住；模型没有 radar 动画节点且不是原生带 antiAirComplexMenu 的车 → 不写/清掉。
    * 原版没有 targetMsl/targetPriority → hasTargetTrack()=false（无目标锁定按钮/不跟踪）；
      从 Gepard 的 Weapon 复制这两个字段（只在缺失时）。
    已有雷达的车不追加 donor（避免多套 search/track），但仍执行上述修复。
    """
    added = []
    sens_src = src.get("sensors")
    if not isinstance(sens_src, dict):
        raise KeyError("找不到雷达源块（Gepard sensors）")
    hb = _model_hitboxes(tree)
    has_anim = _model_has_radar_anim(tree)
    _sel = (params or {}).get("sensors") or (params or {}).get("source") or []
    if isinstance(_sel, str):
        _sel = [_sel]
    if _sel:
        _cat = _radar_catalog()
        _cur = W.first(tree, "sensors")
        _new = []
        _seen = set()
        for _b in _sel:
            _rec = _cat.get(str(_b)) or {"blk": str(_b)}
            _blk = _radar_sensor_block(_rec)
            _key = str(W.gvt(_blk, "blk") or "").lower()
            if _key in _seen:
                continue
            _seen.add(_key)
            _new.append(_blk)
        # 单炮塔目标（如鼬鼠）：自选源（Falcon uk_type_a14d 等）的 turretIndex=1 归一到 0，
        # designationFromBody=true / designationTurretIndex=0（与 Wiesel2/Lvkv 源一致）
        try:
            _weps = [x for x in (W.all_of(W.first(tree, "commonWeapons"), "Weapon") or [])
                     if isinstance(x, dict)]
            if len(_weps) == 1:
                for _blk in _new:
                    _blk[Name.of("turretIndex")] = [Int(0)]
                    _blk[Name.of("designationTurretIndex")] = [Int(0)]
                    _blk[Name.of("designationFromBody")] = [Bool(True)]
        except Exception:
            pass
        if not isinstance(_cur, dict):
            tree[Name.of("sensors")] = [W.mk_section({Name.of("sensor"): _new})]
            added.append("sensors(自选×%d)" % len(_new))
        else:
            if (params or {}).get("replace"):
                _keep = [x for x in (W.all_of(_cur, "sensor") or [])
                         if isinstance(x, dict) and not _is_radar_blk(W.gvt(x, "blk"))]
                _cur[Name.of("sensor")] = _keep
                added.append("替换：移除原雷达 sensor")
            _have = {str(W.gvt(x, "blk") or "").lower()
                     for x in (W.all_of(_cur, "sensor") or []) if isinstance(x, dict)}
            _add = [x for x in _new if str(W.gvt(x, "blk") or "").lower() not in _have]
            _cur[Name.of("sensor")] = list(W.all_of(_cur, "sensor") or []) + _add
            added.append("sensors(自选+%d)" % len(_add))
        sens_src = W.mk_section({Name.of("sensor"): _new})
    cur0 = W.first(tree, "sensors")
    _existing = []
    if isinstance(cur0, dict):
        _existing = [str(W.gvt(x, "blk") or "") for x in (W.all_of(cur0, "sensor") or [])
                     if isinstance(x, dict)]
    _radarish = [b for b in _existing if _is_radar_blk(b)]
    if _radarish and not _sel:
        # 目标已有雷达：不追加 donor（多套 search/track 会让 C/R 标记错乱）；只修复旧注入
        _gep = _has_gepard_radar(tree)
        _is_aa = W.first(tree, "antiAirComplexMenu") is not None
        # fix290 A：任何带顶层雷达的车，只要「启用的改装件 effects/sensors 会把顶层雷达盖掉」
        # （FCS 单元 Type 81/Sky Sabre/Buk-M3、mod_zbd100 等）→ 本次修复要把雷达并进 effects。
        _override_pre = bool(_radar_sensor_override_issues(tree))
        # 换源（fix285）：模型没有雷达节点、当前还是猎豹雷达（带 parkAntenna）→ Wiesel2 雷达。
        # fix291：不再要求 AA 车——重坦（鼠式）同样是旧猎豹源 + 模型无雷达节点 → 也迁 W2
        # （Wiesel 已迁；Gepard I/II 原生有雷达节点不命中）。AA 菜单/onRadarAs 在迁移函数里按 AA 门控。
        _mig = bool(_gep and _model_has_radar_anim(tree) is False)
        if _mig:
            _migrate_to_w2_radar(tree, src, added)
        _p1 = False
        if has_anim is False:
            _nb = len(added)
            _strip_anim_fields(tree, added)
            _p1 = len(added) > _nb
        if _gep or _mig or _has_w2_radar(tree):
            _add_sensor_group(tree, src, added)
        # fix287：dmPart 合法池 = 模型命中部件 ∪ DamageParts（含 sensor 组的天线名）——Lvkv 反证
        # 悬空天线名可留（stat 卡要显示"搜索雷达天线"）；真正的模型门控交给 antenna 部件（下）。
        pool = set(hb or set()) | _damage_part_names(tree)
        if _gep or _mig or _has_w2_radar(tree):
            _blks = {str(W.gvt(x, "blk") or "").lower()
                     for x in (W.all_of(W.first(tree, "sensors"), "sensor") or [])
                     if isinstance(x, dict) and _is_radar_blk(W.gvt(x, "blk"))}
            fx = _repair_radar_sensors(tree, pool, _blks)
        else:
            fx = _repair_radar_sensors(tree, pool)
        added += ["修复sensor.dmPart:%s→%s" % (f["from"], f["to"] or "(删)") for f in fx]
        # 旧注入（Gepard 系传感器、缺身份/展开/动画/AA 配置）→ 整套补齐；原生雷达车（Falcon/Lvkv 等）不动
        _anim_out = _radar_anim_sync(tree, src, has_anim, add=bool(_gep and not _mig))
        added += _anim_out
        # fix287：sensor 组里没有模型里真实存在的部件（鼬鼠/虎王/鼠式）→ 挪一个真实部件当雷达天线
        _ant = None
        if _gep or _mig or _has_w2_radar(tree):
            _ant = _ensure_radar_antenna_part(tree, added)
        # fix288（鼬鼠全黑真因）：把当前雷达条目并进「启用时会盖顶层 sensors」的改装件 effects
        # （如 modern_tank_laser_rangefinder；unit 没写 effects 时吃全局定义）→ 用当前树里的雷达条目
        # （保留自选源），原生车已有雷达条目时是 no-op。
        _m_eff = []
        if _gep or _mig or _has_w2_radar(tree) or _override_pre:
            _cur_rad = [x for x in (W.all_of(W.first(tree, "sensors"), "sensor") or [])
                        if isinstance(x, dict) and _is_radar_blk(W.gvt(x, "blk"))]
            if _cur_rad:
                _m_eff = _merge_radar_into_effects(
                    tree, W.mk_section({Name.of("sensor"): _cur_rad}))
                added += _m_eff
        dirty = bool(fx) or bool(_anim_out) or _mig or _p1 or bool(_ant)
        if dirty:
            added += _radar_aa_fields(tree, src)
        added.append("目标已有雷达(%s)，跳过追加（修复已有条目）"
                     % ", ".join(_radarish[:3]))
        return {"added": added}
    cur = W.first(tree, "sensors")
    if not isinstance(cur, dict):
        _blk = copy.deepcopy(sens_src)
        tree[Name.of("sensors")] = [_blk]
        added.append("sensors")
    else:
        have = {str(W.gvt(x, "blk") or "").lower()
                for x in (W.all_of(cur, "sensor") or []) if isinstance(x, dict)}
        new_entries = [copy.deepcopy(x)
                       for x in (W.all_of(sens_src, "sensor") or [])
                       if isinstance(x, dict)
                       and str(W.gvt(x, "blk") or "").lower() not in have]
        if new_entries:
            cur[Name.of("sensor")] = list(cur.get(Name.of("sensor")) or []) + new_entries
            added.append("sensor×%d" % len(new_entries))
    added += _merge_radar_into_effects(tree, sens_src)   # 雷达与激光共存：同步 effects 覆写
    # 先把 DamageParts/sensor（天线部件）补上，再校验 dmPart（dmPart 池 = 模型 ∪ DamageParts）
    _add_sensor_group(tree, src, added)
    pool = set(hb or set()) | _damage_part_names(tree)
    _blks = {str(W.gvt(x, "blk") or "").lower()
             for x in (W.all_of(sens_src, "sensor") or []) if isinstance(x, dict)}
    fx = _repair_radar_sensors(tree, pool, _blks)
    added += ["修复sensor.dmPart:%s→%s" % (f["from"], f["to"] or "(删)") for f in fx]
    # fix287：模型没有 antenna_target_* 部件（鼬鼠/虎王/鼠式）→ 挪一个真实部件进 sensor 组当天线
    _ensure_radar_antenna_part(tree, added)
    if has_anim is False:
        _strip_anim_fields(tree, added)
    added += _radar_anim_sync(tree, src, has_anim)
    added += _radar_aa_fields(tree, src)
    return {"added": added}


def _rm_radar(tree, aces=None, src=None):
    """只撤掉**雷达类** sensor 与天线部件；别的传感器（车长周视/激光/自动跟踪）保留。

    旧版整块删 `sensors`：在「本来就有别的传感器」的车上会把它们一起删掉（改坏车）。
    """
    removed = []
    # 本次注入的是哪几台雷达（src 里 Gepard 的 sensor 条目 blk）
    donor = set()
    try:
        src_sens = None
        if isinstance(src, dict):
            if "sensors" in src:                      # 传的是 radar 那一份 src
                src_sens = src.get("sensors")
            elif isinstance(src.get("radar"), dict):  # 传的是整份 source_pieces
                src_sens = src["radar"].get("sensors")
        for s in (W.all_of(src_sens, "sensor") or []):
            if isinstance(s, dict):
                b = str(W.gvt(s, "blk") or "").lower()
                if b:
                    donor.add(b)
    except Exception:
        donor = set()
    donor |= set(_GEPARD_RADAR_BLKS) | set(_W2_RADAR_BLKS)
    try:
        src_radar_sens = None
        if isinstance(src, dict):
            src_radar_sens = src.get("sensors") if "sensors" in src else (src.get("radar") or {}).get("sensors")
        if isinstance(src_radar_sens, dict):
            removed += _merge_radar_into_effects(tree, src_radar_sens, remove=True)
    except Exception:
        pass
    rs_all = _radar_entries(tree, aces)
    _rm_all = _model_has_radar_anim(tree) is False
    rs = [e for e in rs_all if _rm_all or (not donor) or e["blk"].lower() in donor]
    sens = W.first(tree, "sensors")
    if rs and isinstance(sens, dict):
        drop = {id(e["entry"]) for e in rs}
        keep = [s for s in (W.all_of(sens, "sensor") or [])
                if not (isinstance(s, dict) and id(s) in drop)]
        if keep:
            sens[Name.of("sensor")] = keep
            removed.append("radar_sensor×%d" % len(rs))
        elif Name.of("sensors") in tree:
            del tree[Name.of("sensors")]
            removed.append("sensors")
    dmg = W.first(tree, "DamageParts")
    if isinstance(dmg, dict):
        try:
            moved = _radar_unrelocate(tree)   # fix287：挪进来当雷达天线的真实部件 → 挪回 equipment_body_turret
            if moved:
                removed.append("部件归位:" + ",".join(moved))
        except Exception:
            pass
        g = W.first(dmg, "sensor")
        if isinstance(g, dict):
            n = 0
            for pk in ("antenna_target_location_dm", "antenna_target_tagging_dm"):
                if W.first(g, pk) is not None:
                    del g[Name.of(pk)]
                    n += 1
            if n:
                removed.append("antenna_dm×%d" % n)
            # 组里只剩装甲/HP 这几个标量 → 是注入时新建的空组，清掉
            left = [str(k) for k in g.keys()
                    if str(k) not in ("armorClass", "armorThickness", "hp")]
            if not left:
                del dmg[Name.of("sensor")]
                removed.append("DamageParts/sensor")
    for f in ("radarAnimVar", "radarDeployTime", "radarAntenaSpeed"):
        if Name.of(f) in tree:
            del tree[Name.of(f)]
            removed.append(f)
    # 注入时补的 AA 目标跟踪配置：与 donor 完全相同才删（不动原版自带的值）
    try:
        _rsrc = src.get("radar") if isinstance(src, dict) and isinstance(src.get("radar"), dict) else (src if isinstance(src, dict) else {})
        aw = _rsrc.get("aa_weapon")
        if isinstance(aw, dict) and aw:
            w = main_weapon(tree)
            if isinstance(w, dict):
                for k, v in aw.items():
                    cur = W.first(w, k)
                    if cur is not None and _same_node(cur, v):
                        del w[Name.of(k)]
                        removed.append(k)
        am = _rsrc.get("aa_menu")
        am_old = _rsrc.get("aa_menu_old")
        cur = W.first(tree, "antiAirComplexMenu")
        if cur is not None and ((isinstance(am, dict) and _same_node(cur, am))
                                or (isinstance(am_old, dict) and _same_node(cur, am_old))):
            del tree[Name.of("antiAirComplexMenu")]
            removed.append("antiAirComplexMenu")
        onr = _rsrc.get("onRadarAs")
        if onr and W.gvt(tree, "onRadarAs") == str(onr):
            del tree[Name.of("onRadarAs")]
            removed.append("onRadarAs")
        ra = _rsrc.get("radar_animations")
        if isinstance(ra, dict):
            cur = W.first(tree, "radarAnimations")
            if cur is not None and _same_node(cur, ra):
                del tree[Name.of("radarAnimations")]
                removed.append("radarAnimations")
        ab = _rsrc.get("anim_bones")
        if isinstance(ab, dict):
            cw = W.first(tree, "commonWeapons")
            cur = W.first(cw, "animatedBones") if isinstance(cw, dict) else None
            if cur is not None:
                nodes = [str(x) for x in (cur.get(Name.of("node")) or [])]
                adaptive = bool(nodes) and all(
                    n.lower().startswith("antenna") and "target" not in n.lower()
                    for n in nodes)
                if _same_node(cur, ab) or adaptive:
                    del cw[Name.of("animatedBones")]
                    removed.append("animatedBones")
    except Exception:
        pass
    return {"removed": removed}


def _rm_power(tree):
    removed = []
    for g in (power_group(tree), dm_group(tree)):
        if g is not None and Name.of("power_system_dm") in g:
            del g[Name.of("power_system_dm")]
            removed.append("power_system_dm")
    return {"removed": removed}


def _inj_ballistic(tree, src, params):
    added = []
    for f in BALLISTIC_FLAGS:
        if W.first(tree, f) is None:
            W.set_bool(tree, f, True)
            added.append(f)
    return {"added": added}


def _rm_ballistic(tree):
    removed = []
    for f in BALLISTIC_FLAGS:
        if Name.of(f) in tree:
            del tree[Name.of(f)]
            removed.append(f)
    return {"removed": removed}



# ===================== 气动「简易模式」：4 个滑块 → 多字段联动 =====================
_AIR_SIMPLE_DEFAULTS = {"maneuver": 100.0, "stability": 100.0, "speed": 1.0, "strength": 1.0}


def _walk_leaves(node, path="", depth=0, out=None):
    """遍历 blk 树的所有标量叶子：[(path, node, key)]。"""
    out = [] if out is None else out
    if not isinstance(node, dict) or depth > 8:
        return out
    for k in node.keys():
        key = str(k)
        sub = W.first(node, key)
        p = path + key
        if isinstance(sub, dict):
            # 只下钻"结构块"（Aerodynamics/Focus/Areas/EngineType*/Polar 等），不解字典值
            _walk_leaves(sub, p + "/", depth + 1, out)
        else:
            out.append((p, node, key))
    return out


def _leaf_get(node, key):
    v = W.first(node, key)
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, tuple):
        return tuple(float(x) for x in v)
    return None


def _clamp(x, lo, hi):
    return max(lo, min(hi, x))



def _scale_signed(wrote, tree, pred, factor, limit, dry_run, scope="fm"):
    """保留符号的乘性缩放：|v| 不超过 limit；不把 0/负值强行改成正值。"""
    for path, node, key in _walk_leaves(tree):
        if not pred(path, key):
            continue
        cur = _leaf_get(node, key)
        if cur is None or isinstance(cur, tuple):
            continue
        if cur == 0:
            continue
        new = cur * factor
        if abs(new) > limit:
            new = limit * (1 if new > 0 else -1)
        wrote.append({"field": scope + ":" + path, "scope": scope, "old": round(cur, 6),
                      "new": round(new, 6), "clamped": abs(new) >= limit - 1e-9})
        if not dry_run:
            W.set_float(node, key, new)



def _radar_ent(unit_tree, aces):
    """找这台车实际装的雷达（blk + tree）。"""
    ent = _radar_entry_with_fields(unit_tree, aces)
    if ent is None:
        for e in _radar_entries(unit_tree, aces):
            if e.get("tree") is not None:
                ent = e
                break
    return ent


def _blk_walk(node, path="", depth=0, out=None):
    out = [] if out is None else out
    if not isinstance(node, dict) or depth > 8:
        return out
    for k in node.keys():
        key = str(k)
        sub = W.first(node, key)
        p = path + key
        if isinstance(sub, dict):
            _blk_walk(sub, p + "/", depth + 1, out)
        else:
            out.append((p, node, key))
    return out


def apply_radar_simple(unit_tree, aces, params, dry_run=False):
    """雷达简易模式：5 个倍率 → 传感器 blk 多字段联动（字段存在才写，逐字段 clamp）。"""
    ent = _radar_ent(unit_tree, aces)
    if ent is None or ent.get("tree") is None:
        raise KeyError("该载具没有可读的雷达传感器 blk（没装雷达或数据缺失）")
    tree = ent["tree"]
    blk = ent["blk"]
    p = {"searchRange": 1.0, "scanPeriod": 1.0, "sector": 1.0, "displayRange": 1.0}
    raw = dict(params or {})
    for k in ("searchRange", "scanPeriod", "sector", "displayRange"):
        if raw.get(k) not in (None, ""):
            p[k] = float(raw[k])
    p["searchRange"] = _clamp(p["searchRange"], 0.2, 5.0)
    p["scanPeriod"] = _clamp(p["scanPeriod"], 0.2, 5.0)
    p["sector"] = _clamp(p["sector"], 0.3, 3.0)
    p["displayRange"] = _clamp(p["displayRange"], 0.2, 5.0)
    targets = raw.get("targets")
    wrote, skipped = [], []

    def is_search_mode(path):
        low = path.lower()
        return ("scanpatterns/" in low) and ("search" in low or "bvrlocksearch" in low)

    for path, node, key in _blk_walk(tree):
        low = path.lower()
        kl = key.lower()
        cur = _leaf_get(node, key)
        if cur is None and not isinstance(W.first(node, key), tuple):
            continue
        new = None
        how = ""
        if low.startswith("transivers/") and kl in ("range", "rangemax"):
            if isinstance(cur, tuple):
                continue
            lo, hi = (3000.0, 500000.0) if kl == "rangemax" else (100.0, 500000.0)
            new = _clamp(cur * p["searchRange"], lo, hi); how = "×%.2f" % p["searchRange"]
        elif is_search_mode(path) and kl == "period":
            if isinstance(cur, tuple):
                continue
            new = _clamp(cur * p["scanPeriod"], 0.1, 15.0); how = "×%.2f" % p["scanPeriod"]
        elif is_search_mode(path) and kl == "azimuthlimits" and isinstance(W.first(node, key), tuple):
            a, b = W.first(node, key)
            c = (float(a) + float(b)) / 2.0
            half = (float(b) - float(a)) / 2.0 * p["sector"]
            half = _clamp(abs(half), 1.0, 90.0)
            new = [c - half, c + half]; how = "半宽×%.2f" % p["sector"]
        elif low.startswith("scoperangesets/") and kl.startswith("range"):
            if isinstance(cur, tuple):
                continue
            new = _clamp(cur * p["displayRange"], 1000.0, 500000.0); how = "×%.2f" % p["displayRange"]
        elif kl == "weapontargetsmax" and "/" not in path:
            if isinstance(cur, tuple):
                continue
            if targets in (None, ""):
                continue
            new = float(_clamp(round(float(targets)), 1, 64)); how = "=%.0f" % new
        else:
            continue
        if new is None:
            continue
        if isinstance(new, list):
            wrote.append({"field": path, "old": [round(float(a), 3), round(float(b), 3)],
                          "new": [round(v, 3) for v in new], "clamped": False, "how": how})
            if not dry_run:
                W.set_vec2(node, key, new[0], new[1])
        else:
            old_v = round(float(cur), 4)
            entry = {"field": path, "old": old_v, "new": round(float(new), 4),
                     "clamped": abs(float(new) - float(cur)) < 1e-9, "how": how}
            wrote.append(entry)
            if not dry_run:
                W.set_float(node, key, float(new))
    return {"ok": True, "blk": blk, "sensor": blk.rsplit("/", 1)[-1][:-4],
            "shared": True, "params": p, "targets": (None if targets in (None, "") else int(_clamp(round(float(targets)), 1, 64))),
            "tree": tree, "wrote": wrote, "skipped": skipped,
            "counts": {"wrote": len(wrote), "skipped": len(skipped)}}


def apply_air_simple(fm, unit_tree, params, dry_run=False):
    """气动简易模式：机动性/稳定性/极速/机体强度 → 多字段联动（存在才写，逐字段 clamp）。

    返回 {"wrote": [{field, scope, old, new, clamped}], "skipped": [...], "counts": {...}}
    """
    p = dict(_AIR_SIMPLE_DEFAULTS)
    p.update({k: float(v) for k, v in (params or {}).items() if v not in (None, "")})
    p["maneuver"] = _clamp(p["maneuver"], 0.0, 200.0)
    p["stability"] = _clamp(p["stability"], 0.0, 200.0)
    p["speed"] = _clamp(p["speed"], 0.3, 3.0)
    p["strength"] = _clamp(p["strength"], 0.1, 10.0)

    t_man = (p["maneuver"] - 100.0) / 100.0      # -1..1
    t_stab = (p["stability"] - 100.0) / 100.0
    f_speed = p["speed"]
    g_str = p["strength"]
    wrote, skipped = [], []

    def emit(path, node, key, new, old):
        clamped = (old is not None and abs(new - old) < 1e-9)
        entry = {"field": path, "scope": "fm", "old": old, "new": new, "clamped": clamped}
        if not dry_run:
            W.set_float(node, key, new)
        wrote.append(entry)

    def scale_paths(pred, factor, lo=None, hi=None, add=None, scope="fm", tree=None):
        tree = fm if tree is None else tree
        for path, node, key in _walk_leaves(tree):
            if not pred(path, key):
                continue
            cur = _leaf_get(node, key)
            if cur is None or isinstance(cur, tuple):
                if isinstance(cur, tuple) and add is not None:
                    new = tuple(_clamp(v + add, lo if lo is not None else -1e9,
                                       hi if hi is not None else 1e9) for v in cur)
                    if not dry_run:
                        W.set_vec2(node, key, new[0], new[1])
                    wrote.append({"field": scope + ":" + path, "scope": scope,
                                  "old": list(cur), "new": list(new), "clamped": False})
                    continue
                skipped.append({"field": path, "reason": "非标量/无值"})
                continue
            new = cur * factor if add is None else cur + add
            if lo is not None or hi is not None:
                new = _clamp(new, lo if lo is not None else -1e12, hi if hi is not None else 1e12)
            entry = {"field": scope + ":" + path, "scope": scope, "old": round(cur, 6),
                     "new": round(new, 6), "clamped": (lo is not None and new <= lo + 1e-9) or
                                                    (hi is not None and new >= hi - 1e-9)}
            if not dry_run:
                W.set_float(node, key, new)
            wrote.append(entry)

    # ---- 机动性 ----
    # 极速的阻力影响先算进来，与机动性的减阻合并成一次写（避免同一字段预览两行）
    drag_speed_mul = max(0.5, 1.0 / (f_speed ** 1.2))
    man_mul = 1.0 + 0.45 * t_man
    drag_mul = (1.0 - 0.22 * t_man) * drag_speed_mul
    # Cl0：只放大已有的正值（蒙皮/尾翼的 0 不去抬它）
    _scale_signed(wrote, fm, lambda p_, k: k == "Cl0", man_mul, 2.0, dry_run)
    # ClCritHigh/Low：保留符号（ClCritLow 允许负值），幅值上限 2.8
    _scale_signed(wrote, fm, lambda p_, k: k in ("ClCritHigh", "ClCritLow"),
                  1.0 + 0.35 * t_man, 2.8, dry_run)
    if t_man:
        scale_paths(lambda p_, k: k in ("alphaCritHigh", "alphaCritLow"), 1.0,
                    lo=8.0, hi=28.0, add=5.0 * t_man)
    scale_paths(lambda p_, k: k == "CdMin", drag_mul, lo=0.006, hi=1.0)
    scale_paths(lambda p_, k: k == "AfterCritParabAngle", 1.0 - 0.10 * t_man, lo=0.5, hi=2.0)
    scale_paths(lambda p_, k: k == "OswaldsEfficiencyNumber", 1.0 + 0.25 * t_man, lo=0.4, hi=1.2)
    # 操纵面面积 / 舵效 / 灵敏度 / 最大偏角（存在才写）
    scale_paths(lambda p_, k: p_.endswith("/Areas/Aileron") or p_.endswith("/Areas/Elevator")
                or p_.endswith("/Areas/Rudder"), 1.0 + 0.30 * t_man, lo=0.5, hi=2.0)
    scale_paths(lambda p_, k: k in ("AileronEffectiveSpeed", "RudderEffectiveSpeed",
                                    "ElevatorsEffectiveSpeed"), 1.0 + 0.25 * t_man, lo=0.3, hi=2.5)
    scale_paths(lambda p_, k: k in ("AileronSens", "RudderSens", "ElevatorSens"),
                1.0 + 0.25 * t_man, lo=0.3, hi=2.5)
    scale_paths(lambda p_, k: k in ("AileronPowerLoss", "RudderPowerLoss", "ElevatorPowerLoss"),
                1.0 - 0.20 * t_man, lo=0.3, hi=2.5)
    if t_man:
        scale_paths(lambda p_, k: k in ("AileronAngles", "ElevatorAngles", "RudderAngles"),
                    1.0, lo=0.0, hi=60.0, add=2.0 * t_man)

    # ---- 稳定性 ----
    stab_mul = 1.0 + 0.12 * t_stab
    area_stab = 1.0 + 0.15 * t_stab
    scale_paths(lambda p_, k: p_.startswith("Focus/") or "/Focus/" in p_, stab_mul, lo=0.05, hi=100.0)
    scale_paths(lambda p_, k: p_.endswith("/Areas/Stabilizer") or p_.endswith("/Areas/Keel"),
                area_stab, lo=0.2, hi=5.0)

    # ---- 极速 ----
    thrust_mul = min(3.0, f_speed ** 1.6)
    power_mul = min(2.5, f_speed ** 1.3)
    if f_speed != 1.0:
        _scale_signed(wrote, fm, lambda p_, k: k in ("Thrust", "ThrustMax0"), thrust_mul, 1e9, dry_run)
        _scale_signed(wrote, fm, lambda p_, k: k == "Power", power_mul, 1e9, dry_run)
        scale_paths(lambda p_, k: k in ("MaxSpeedNearGround", "MaxSpeedAtAltitude", "VneControl"),
                    f_speed, lo=50.0, hi=2000.0)
        # VNE（结构限制）：最多放 1.5×
        for path, node, key in _walk_leaves(fm):
            if key == "VNE":
                cur = _leaf_get(node, key)
                if cur is None:
                    continue
                new = _clamp(cur * min(1.5, f_speed), cur, cur * 1.5)
                wrote.append({"field": "fm:" + path, "scope": "fm", "old": round(cur, 4),
                              "new": round(new, 4), "clamped": new >= cur * 1.5 - 1e-9})
                if not dry_run:
                    W.set_float(node, key, new)

    # ---- 机体强度（部件 hp + 结构过载 + 起落架限速）----
    if g_str != 1.0:
        dps = W.first(unit_tree, "DamageParts")
        n_hp = 0
        if isinstance(dps, dict):
            for gk in dps.keys():
                gn = W.first(dps, gk)
                if not isinstance(gn, dict):
                    continue
                for pk in gn.keys():
                    pn = W.first(gn, pk)
                    if not isinstance(pn, dict):
                        continue
                    cur = _leaf_get(pn, "hp")
                    if cur is None:
                        continue
                    new = max(1.0, round(cur * g_str, 4))
                    wrote.append({"field": "unit:DamageParts/%s/%s/hp" % (str(gk), str(pk)),
                                  "scope": "unit", "old": cur, "new": new, "clamped": new <= 1.0})
                    if not dry_run:
                        W.set_float(pn, "hp", new)
                    n_hp += 1
        # 结构过载（Float2）
        for path, node, key in _walk_leaves(fm):
            if key == "CritOverload":
                cur = _leaf_get(node, key)
                if isinstance(cur, tuple):
                    new = tuple(_clamp(v * g_str, -1e9, 1e9) for v in cur)
                    wrote.append({"field": "fm:" + path, "scope": "fm", "old": list(cur),
                                  "new": [round(v, 2) for v in new], "clamped": False})
                    if not dry_run:
                        W.set_vec2(node, key, new[0], new[1])
        # 起落架/襟翼限速：最多 2×
        for path, node, key in _walk_leaves(fm):
            if key in ("GearDestructionIndSpeed", "AirbrakeDestructionIndSpeed"):
                cur = _leaf_get(node, key)
                if cur is None or cur < 0:
                    continue
                new = _clamp(cur * min(2.0, g_str), cur, cur * 2.0)
                wrote.append({"field": "fm:" + path, "scope": "fm", "old": round(cur, 3),
                              "new": round(new, 3), "clamped": new >= cur * 2 - 1e-9})
                if not dry_run:
                    W.set_float(node, key, new)
        # 柔性翼（新方言）
        for path, node, key in _walk_leaves(fm):
            if key in ("wingOverloadCoeff", "wingStrainLimitDown"):
                cur = _leaf_get(node, key)
                if cur is None:
                    continue
                new = _clamp(cur * min(2.0, g_str), 0.05, 10.0)
                wrote.append({"field": "fm:" + path, "scope": "fm", "old": round(cur, 4),
                              "new": round(new, 4), "clamped": False})
                if not dry_run:
                    W.set_float(node, key, new)

    return {"ok": True, "params": p, "wrote": wrote, "skipped": skipped[:40],
            "counts": {"wrote": len(wrote), "skipped": len(skipped)}}


# ------------------------------------------------------------------ 目录 / 报告
_INJECT = {
    "stabilizer": _inj_stabilizer, "laser_rangefinder": _inj_laser, "thermal": _inj_thermal,
    "night_vision": _inj_night_vision, "power_system": _inj_power,
    "ballistic_computer": _inj_ballistic, "ircm": _inj_ircm,
    "fire_control": _inj_fire_control, "auto_track": _inj_auto_track,
    "radar": _inj_radar,
}
_REMOVE = {
    "stabilizer": _rm_stabilizer, "laser_rangefinder": _rm_laser, "thermal": _rm_thermal,
    "night_vision": _rm_night_vision, "power_system": _rm_power,
    "ballistic_computer": _rm_ballistic, "ircm": _rm_ircm,
    "fire_control": _rm_fire_control, "auto_track": _rm_auto_track,
    "radar": _rm_radar,
}
_ALL_KEYS = set(_INJECT)


def devices_for(kind):
    if kind == "air":
        return DEVICE_AIR
    if kind == "tank":
        return DEVICE_TANK
    return []


def equipped(tree, key, aces=None):
    if key == "stabilizer":
        w = main_weapon(tree)
        if w is None or W.first(w, "gunStabilizer") is None:
            return False
        return not _stab_effects_polluted(tree) and not _stabilizer_issues(tree)
    if key == "laser_rangefinder":
        mods = W.first(tree, "modifications")
        return isinstance(mods, dict) and W.first(mods, "modern_tank_laser_rangefinder") is not None
    if key == "thermal":
        return isinstance(_thermal_sub(tree), dict)
    if key == "night_vision":
        return W.first(tree, "nightVision") is not None
    if key == "power_system":
        # 注入落点：优先 DamageParts/power_block，其次 equipment_body_turret —— 回读必须两处都看，
        # 否则「power_block 里已有」的车会显示未装、而注入又因已存在而跳过（勾选状态与实际不符）。
        for g in (power_group(tree), dm_group(tree)):
            if isinstance(g, dict) and W.first(g, "power_system_dm") is not None:
                return True
        return False
    if key == "ballistic_computer":
        # **必须看值不能只看"存在"**：大量飞机 blk 原版就带着 haveCCIPForGun:false 这类布尔，
        # 只判 `W.first(...) is not None` 会把「有字段但值是 false」的螺旋桨机（如 I-16 24型）
        # 误报成「已开弹道计算机」→ 电子模块页默认勾选、玩家以为改装已生效（P1 反馈）。
        return any(bool(W.num_plain(W.first(tree, f))) for f in BALLISTIC_FLAGS)
    if key == "ircm":
        # 光电对抗 = 顶层 counterMeasures（_inj_ircm/_rm_ircm 就是加/删这一块）
        return W.first(tree, "counterMeasures") is not None
    if key == "fire_control":
        # 火控组合 = 稳定器 + 激光测距（+ 火控内部件）。_rm_fire_control 删的是
        # gunStabilizer 与 modern_tank_laser_rangefinder，所以按这两样回读。
        w = main_weapon(tree)
        mods = W.first(tree, "modifications")
        has_stab = w is not None and W.first(w, "gunStabilizer") is not None
        has_laser = isinstance(mods, dict) and \
            W.first(mods, "modern_tank_laser_rangefinder") is not None
        g = dm_group(tree) or power_group(tree)
        has_fc = isinstance(g, dict) and W.first(g, "fire_control_system_dm") is not None
        return bool(has_laser and (has_stab or has_fc))
    if key == "auto_track":
        # 车长瞄准 = commanderView 且 aimModeAvailable；个别老车注入时只加到
        # tank_crew/commander 的 role（没有 commanderView 可注入），回读也要认，
        # 否则「注入成功但复选框永远不勾」→ 关不掉。
        cv = W.first(tree, "commanderView")
        if isinstance(cv, dict) and bool(W.gv(cv, "aimModeAvailable")):
            return True
        crew = W.first(tree, "tank_crew")
        cmdr = W.first(crew, "commander") if isinstance(crew, dict) else None
        if isinstance(cmdr, dict):
            roles = [str(r) for r in (cmdr.get(Name.of("role")) or [])]
            return "tank_gunner" in roles
        return False
    if key == "radar":
        # 防空车雷达 = sensors 里**真的有一条 type=radar** 的 sensor。
        # 旧判定只看「有没有 sensors 块」，很多车本来就有车长周视/激光传感器 →
        # 永远显示已装、注入也被跳过（玩家报的「雷达装载不生效」）。
        rs = _search_radar_entries(tree, aces)
        if not rs:
            return False
        # 有雷达 sensor ≠ 引擎会用：dmPart 不在模型/动画字段无节点 → 视为未装，让用户重新勾选触发修复
        return not _radar_issues(tree)
    return False


def detail(tree, key, aces=None):
    if key == "stabilizer":
        w = main_weapon(tree)
        gs = W.first(w, "gunStabilizer") if w is not None else None
        if not isinstance(gs, dict):
            return "未装"
        if _stab_effects_polluted(tree):
            return "已装但 effects 覆写带了整把武器参数（会变单发/弹药数）→ 重新勾选稳定器可修复"
        _si = _stabilizer_issues(tree)
        if _si:
            return "已装但不完整 → 重新勾选稳定器修复：" + "；".join(_si[:2])
        v = "垂直" if W.gv(gs, "hasVertical") else "无垂直"
        h = "水平" if W.gv(gs, "hasHorizontal") else "无水平"
        return f"{v}/{h}，限速 {W.num_plain(W.gv(gs, 'verticalSpeedLimitKPH'))}/{W.num_plain(W.gv(gs, 'horizontalSpeedLimitKPH'))} km/h"
    if key == "thermal":
        nv = _thermal_sub(tree)
        gt = W.first(nv, "gunnerThermal") if isinstance(nv, dict) else None
        if not isinstance(gt, dict):
            return "未装"
        res = W.vec2_list(W.first(gt, "resolution")) or [0, 0]
        return f"炮手 {res[0]}×{res[1]}，noise={W.num_plain(W.gv(gt, 'noiseFactor'))}"
    if key == "night_vision":
        nv = W.first(tree, "nightVision")
        if not isinstance(nv, dict):
            return "未装"
        subs = [str(k) for k in nv.keys() if isinstance(W.first(nv, k), dict)]
        return "已装：" + "、".join(subs) if subs else "已装（空）"
    if key == "laser_rangefinder":
        mods = W.first(tree, "modifications")
        lr = W.first(mods, "modern_tank_laser_rangefinder") if isinstance(mods, dict) else None
        if not isinstance(lr, dict):
            return "未装"
        return "已装 tier=%s%s" % (W.num_plain(W.gv(lr, "tier")),
                                   "（含 inline effects）" if W.first(lr, "effects") else "")
    if key == "power_system":
        g = dm_group(tree)
        ps = W.first(g, "power_system_dm") if g is not None else None
        return "未装" if not isinstance(ps, dict) else f"hp={W.num_plain(W.gv(ps,'hp'))} armorThrough={W.num_plain(W.gv(ps,'armorThrough'))}"
    if key == "ballistic_computer":
        on = [f for f in BALLISTIC_FLAGS if bool(W.num_plain(W.first(tree, f)))]
        if on:
            return "已开：" + "、".join(on)
        present = [f for f in BALLISTIC_FLAGS if W.first(tree, f) is not None]
        if present:
            return "未装（原版留了 %d 个 false 标志，本工具按「未装」处理）" % len(present)
        return "未装"
    if key == "ircm":
        cm = W.first(tree, "counterMeasures")
        if not isinstance(cm, dict):
            return "未装"
        names = [str(k) for k in cm.keys() if isinstance(W.first(cm, k), dict)]
        return "已装：counterMeasures" + ("（" + "、".join(names) + "）" if names else "")
    if key == "fire_control":
        w = main_weapon(tree)
        mods = W.first(tree, "modifications")
        has_stab = w is not None and W.first(w, "gunStabilizer") is not None
        has_laser = isinstance(mods, dict) and \
            W.first(mods, "modern_tank_laser_rangefinder") is not None
        if not (has_stab or has_laser):
            return "未装"
        return "已开：" + "、".join([n for n, ok in
                                    (("稳定器", has_stab), ("激光测距", has_laser)) if ok])
    if key == "auto_track":
        cv = W.first(tree, "commanderView")
        if not isinstance(cv, dict):
            return "未装"
        return "已装：车长瞄准" + ("（aimModeAvailable）" if W.gv(cv, "aimModeAvailable") else "")
    if key == "radar":
        rs = _search_radar_entries(tree, aces)
        if not rs:
            return "未装"
        iss = _radar_issues(tree)
        if iss:
            return "已注入但引擎不认（重新勾选一次雷达可修复）：" + "；".join(iss[:2])
        names = []
        for ent in rs:
            nm = ""
            try:
                nm = W.gvt(ent.get("tree"), "name") or ""
            except Exception:
                nm = ""
            names.append(nm or ent.get("blk", "").rsplit("/", 1)[-1][:-4])
        return "已装：%d 个雷达（%s）" % (len(rs), "、".join(names))
    return ""


def report(tree, kind, aces=None, unit=None):
    """给 /api/devices 的清单：每个设备的 equipped/detail + 热成像分代选项 + 雷达可编辑字段。"""
    if kind == "tank":
        cat, devs = "设备块（坦克）", DEVICE_TANK
    elif kind in ("air", "helicopter"):
        cat, devs = "设备块（飞机）", DEVICE_AIR
    else:
        devs = []
    items = []
    for key, label, tip in devs:
        eq = equipped(tree, key, aces)
        rec = _ledger_get(unit, key) if unit else None
        src = "tool" if (rec and rec.get("added_paths") is not None) else \
              ("native" if eq else None)
        it = {"key": key, "label": label, "tooltip": tip, "equipped": eq,
              "source": src, "canRestore": bool(rec and rec.get("snap")),
              "detail": detail(tree, key, aces)}
        if key == "radar" and aces is not None:
            it["fields"] = radar_fields(tree, aces)
        if key == "thermal":
            it["gens"] = THERMAL_GENS
            nv = _thermal_sub(tree)
            gt = W.first(nv, "gunnerThermal") if isinstance(nv, dict) else None
            if isinstance(gt, dict):
                res = W.vec2_list(W.first(gt, "resolution")) or [0, 0]
                it["cur"] = {"w": res[0], "h": res[1],
                             "noise": W.num_plain(W.gv(gt, "noiseFactor"))}
        items.append(it)
    return [{"category": cat, "items": items}] if items else []


# ---------------------------------------------------------------- 设备注入台账（P1-4）
# 目的：注入时记下「到底加了哪些字段」，取消勾选时只删自己加的；原厂设备不删原厂数据。
import base64
import json
import os
import pathlib
import time


def _ledger_dir():
    d = pathlib.Path(W.WT_HOME) / "work" / "_devices_ledger"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _ledger_path(unit):
    safe = "".join(ch if (ch.isalnum() or ch in "._-") else "_" for ch in str(unit))
    return _ledger_dir() / (safe + ".json")


def _ledger_load(unit):
    try:
        return json.loads(_ledger_path(unit).read_text(encoding="utf-8"))
    except Exception:
        return {}


def _ledger_save(unit, data):
    p = _ledger_path(unit)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)


def _ledger_get(unit, key):
    return _ledger_load(unit).get(str(key))


def _ledger_set(unit, key, rec):
    d = _ledger_load(unit)
    d[str(key)] = rec
    _ledger_save(unit, d)


def _ledger_del(unit, key):
    d = _ledger_load(unit)
    if str(key) in d:
        d.pop(str(key), None)
        _ledger_save(unit, d)


def _sig(x):
    """节点/标量的稳定指纹：blk 树用序列化字节，标量用 (类型, 值) 的 repr。"""
    try:
        if isinstance(x, dict):
            return b64(W.enc(x))
    except Exception:
        pass
    try:
        return repr((type(x).__name__, x.value if hasattr(x, "value") else x))
    except Exception:
        return repr(type(x).__name__)


def b64(raw):
    if isinstance(raw, bytes):
        return base64.b64encode(raw).decode()
    return None


def _get_raw(node, key):
    """取「整值」：blk 里很多字段是列表（role/substitute/…），W.first 只会返回第一个元素，
    diff/移除必须拿到整个列表才不会漏掉新增元素。"""
    try:
        return node[Name.of(str(key))]
    except Exception:
        try:
            return W.first(node, str(key))
        except Exception:
            return None


def _diff_paths(before, after, path=None, out=None):
    """返回 before → after 的逐字段差异（added / added_elem / set），路径用 key 列表。"""
    if path is None:
        path = []
    if out is None:
        out = []
    if isinstance(before, dict) and isinstance(after, dict):
        bkeys = {str(k) for k in before.keys()}
        for k in after.keys():
            kk = str(k)
            if kk not in bkeys:
                out.append({"p": path + [kk], "a": "added"})
            else:
                _diff_paths(_get_raw(before, kk), _get_raw(after, kk), path + [kk], out)
        return out
    if isinstance(before, list) and isinstance(after, list):
        for i in range(len(after)):
            if i >= len(before):
                out.append({"p": path + [i], "a": "added_elem", "sig": _sig(after[i])})
            else:
                _diff_paths(before[i], after[i], path + [i], out)
        return out
    if _sig(before) != _sig(after):
        out.append({"p": path, "a": "set", "sig": _sig(before),
                    "t": type(before).__name__,
                    "v": _plain(before)})
    return out


def _plain(x):
    try:
        if hasattr(x, "value"):
            return x.value
        return str(x)
    except Exception:
        return str(x)


def _walk_parent(tree, path):
    cur = tree
    for part in path[:-1]:
        if isinstance(cur, dict):
            cur = _get_raw(cur, str(part))
        elif isinstance(cur, list) and isinstance(part, int) and 0 <= part < len(cur):
            cur = cur[part]
        else:
            return None
        if cur is None:
            return None
    return cur, path[-1]


def _restore_leaf(parent, key, rec):
    v = rec.get("v")
    typ = rec.get("t") or ""
    try:
        if typ in ("Bool", "bool"):
            W.set_bool(parent, key, bool(v))
        elif typ in ("Int", "int"):
            W.set_int(parent, key, int(v))
        elif typ in ("Float", "float"):
            W.set_float(parent, key, float(v))
        elif typ in ("Str", "str", "Name"):
            W.set_str(parent, key, str(v))
        else:
            W.set_str(parent, key, str(v))
        return True
    except Exception:
        return False


def _remove_by_paths(tree, recs):
    removed = []
    for rec in sorted(recs or [], key=lambda r: len(r.get("p") or []), reverse=True):
        pp = _walk_parent(tree, rec.get("p") or [])
        if not pp:
            continue
        parent, last = pp
        act = rec.get("a")
        try:
            if act == "added" and isinstance(parent, dict):
                if _get_raw(parent, str(last)) is not None:
                    del parent[Name.of(str(last))]
                    removed.append(".".join(str(x) for x in rec["p"]))
            elif act == "added_elem" and isinstance(parent, list):
                if isinstance(last, int) and 0 <= last < len(parent):
                    if rec.get("sig") in (None, _sig(parent[last])):
                        del parent[last]
                        removed.append(".".join(str(x) for x in rec["p"]))
                    else:
                        hit = [i for i, el in enumerate(parent) if _sig(el) == rec.get("sig")]
                        if hit:
                            del parent[hit[0]]
                            removed.append(".".join(str(x) for x in rec["p"]))
            elif act == "set" and isinstance(parent, dict):
                if _restore_leaf(parent, str(last), rec):
                    removed.append(".".join(str(x) for x in rec["p"]))
        except Exception:
            continue
    return removed


def _snap_tree(tree):
    try:
        return b64(W.enc(tree))
    except Exception:
        return None


def _parse_snap(snap_b64):
    raw = base64.b64decode(snap_b64 or "")
    return W.parse_fat_blk(raw)


def _residual_cleanup(tree, snap_b64):
    """旧版「整车 vs 注入前快照」兜底清理（**已废弃，不要再用**）。

    fix287 事故：取消勾选/恢复原厂某台设备时，它与「该设备注入前的整车快照」比对，把快照之后
    新增的**所有**字段都删掉——虎王 15:34 取消勾选稳定器（该快照来自 12-11，早于 IRCM/自动跟踪/
    夜视/热成像/激光/雷达/APS 的注入）→ 这些设备连同用户改动一起被抹掉。现在统一走
    `_scoped_residual()`（只动该设备自己的路径范围）。保留函数只为兼容旧调用/脚本。"""
    if not snap_b64:
        return -1
    try:
        orig = _parse_snap(snap_b64)
    except Exception:
        return -1
    extra = [r for r in _diff_paths(orig, tree) if r.get("a") in ("added", "added_elem")]
    if extra:
        _remove_by_paths(tree, extra)
    try:
        return 0 if _sig(orig) == _sig(tree) else len(_diff_paths(orig, tree))
    except Exception:
        return -1


# 设备自己的「路径范围」：只有没有精确 added_paths 的旧台账/原厂快照兜底时才用；
# 有 added_paths 时按精确路径删。范围之外的字段（别的设备/用户改动）一律不碰。
_AA_WEAPON_FIELDS = ("targetMsl", "targetPriority", "AttackShellMaxRadius", "forestallTime",
                     "shellGroundRangeMax", "targetPriorityDefault", "targetPriorityMin")


def _path_in_scope(key, p):
    """路径 p（_diff_paths 的 p 列表）是否属于设备 key 的注入范围。"""
    s = [str(x) for x in (p or [])]
    if not s:
        return False
    top = s[0]

    def _weapon_tail(mods_allowed=False):
        for i in range(len(s) - 2):
            if s[i] == "commonWeapons" and s[i + 1] == "Weapon" and \
                    s[i + 2] in ("gunStabilizer", "stabilizerDmPart", "turret"):
                return True
        return False

    if key == "ircm":
        return top == "counterMeasures"
    if key == "power_system":
        return top == "DamageParts" and s[-1] in ("power_system_dm", "power_system_01_dm")
    if key == "thermal":
        return top == "modifications" and len(s) >= 2 and s[1] == "night_vision_system"
    if key == "night_vision":
        return top == "nightVision"
    if key == "stabilizer":
        if top == "modifications" and len(s) >= 2 and s[1] == "tank_stabilizer_system_mod":
            return True
        return _weapon_tail()
    if key in ("laser_rangefinder", "fire_control", "auto_track"):
        if top == "modifications" and len(s) >= 2 and s[1] in (
                "modern_tank_laser_rangefinder", "night_vision_system", "tank_stabilizer_system_mod"):
            return True
        if top == "autoSightDistanceCorrection":
            return True
        if _weapon_tail():
            return True
        if top == "DamageParts" and s[-1] in ("fire_control_system_dm", "fire_control_system_01_dm"):
            return True
        if key == "auto_track" and top in ("commanderView", "tank_crew"):
            return True
        return False
    if key == "radar":
        if top in ("sensors", "radarAnimVar", "radarDeployTime", "radarAntenaSpeed",
                   "radarAnimations", "onRadarAs", "antiAirComplexMenu"):
            return True
        if top == "DamageParts" and len(s) >= 2 and s[1] == "sensor":
            return True
        if top == "commonWeapons":
            if len(s) >= 2 and s[1] == "animatedBones":
                return True
            for i in range(len(s) - 2):
                if s[i] == "Weapon" and s[i + 1] in _AA_WEAPON_FIELDS:
                    return True
        if top == "modifications" and "effects" in s and "sensors" in s:
            return True
        return False
    return False


def _scoped_residual(tree, snap_b64, key):
    """只在该设备自己的路径范围内，把「快照之后多出来/被改过」的字段恢复回快照值。
    绝不碰范围之外的字段（别的设备/用户改动）——fix287 修复整车回退事故。返回恢复路径数。"""
    if not snap_b64:
        return 0
    try:
        orig = _parse_snap(snap_b64)
        diff = _diff_paths(orig, tree)
    except Exception:
        return 0
    todo = [r for r in diff
            if r.get("a") in ("added", "added_elem", "set")
            and _path_in_scope(key, r.get("p") or [])]
    if not todo:
        return 0
    try:
        return len(_remove_by_paths(tree, todo))
    except Exception:
        return 0


def clear_ledger(unit):
    """一键还原整车后清掉该车全部设备台账（整车已回底包，旧 added_paths/快照不再有效）。"""
    try:
        d = _ledger_load(unit)
        n = len(d)
        if n:
            _ledger_save(unit, {})
        return n
    except Exception:
        return 0


def restore_device(tree, key, rec=None):
    """「恢复原厂」单个设备：只撤销/恢复**该设备范围内**的字段，不用整车快照覆盖整台车。

    fix287：旧实现 `pkg.aces.put(rel, snap_tree)` 把整棵树换成该设备注入前的历史快照 →
    恢复稳定器会把这台车之后注入的所有设备（虎王 IRCM/自动跟踪/夜视/热成像/激光/雷达/APS）
    和用户改动一起抹掉（15:34 用户现场）。现在：
      * 有 added_paths → 按精确路径撤销 + 本设备范围内残留恢复；
      * 无 added_paths（原厂/旧版本台账）→ 只在设备范围内把快照值写回。"""
    rec = rec or {}
    added = rec.get("added_paths")
    snap_b64 = rec.get("snap")
    removed = []
    if key == "radar":
        try:
            _radar_unrelocate(tree)   # 先归位天线部件（移动操作），再按路径删
        except Exception:
            pass
    if isinstance(added, list) and added:
        removed = _remove_by_paths(tree, added)
    residual = _scoped_residual(tree, snap_b64, key)
    if not removed and not residual and not (isinstance(added, list) and added):
        # 无 added_paths：按范围从快照写回（added/set 都走 _remove_by_paths）
        if snap_b64:
            try:
                orig = _parse_snap(snap_b64)
                todo = [r for r in _diff_paths(orig, tree)
                        if r.get("a") in ("added", "added_elem", "set")
                        and _path_in_scope(key, r.get("p") or [])]
                removed = _remove_by_paths(tree, todo)
            except Exception:
                removed = []
    return {"removed": removed, "residual": residual, "byLedger": bool(added),
            "restoredFromSnapshot": False}


def _heal_polluted_stab(tree):
    """旧版稳定器 effects 把整把 M1A2T 武器盖到目标车上（单发/备弹42/装填8s/仰角-10~20，
    还盖掉顶层 AA 字段/炮塔参数/弹药）→ 任意设备重新勾选时同步成目标顶层 Weapon 的完整快照。"""
    try:
        if not _stab_effects_polluted(tree):
            return []
        w = main_weapon(tree)
        if not isinstance(w, dict) or W.first(w, "gunStabilizer") is None:
            return []
        mods = W.first(tree, "modifications")
        m = W.first(mods, "tank_stabilizer_system_mod")
        eff = W.first(m, "effects")
        cw = W.first(eff, "commonWeapons")
        cw[Name.of("Weapon")] = [_stab_full_snapshot(w)]
        return ["修复旧稳定器覆写:effects/tank_stabilizer_system_mod/Weapon=同步顶层整把武器快照"]
    except Exception:
        return []


def _heal_incomplete_stab(tree, src):
    """旧注入稳定器不完整（如虎王 effects 快照缺 gunStabilizer）：任意设备重新勾选时顺手补齐
    （调 `_inj_stabilizer`：补 turret 驱动引用 + 把 gunStabilizer/turret 同步进 effects 快照）。"""
    try:
        if not _stabilizer_issues(tree):
            return []
        piece = src.get("stabilizer") if isinstance(src, dict) else None
        if not isinstance(piece, dict):
            return []
        out = []
        r = _inj_stabilizer(tree, piece, {})
        out += ["补稳定器:" + x for x in (r.get("added") or [])]
        return out
    except Exception:
        return []


def apply_one(tree, key, on, params, src, aces=None, unit=None):
    """注入（on=True）/删除（on=False）一个设备块。src 是 source_pieces() 全量 dict。

    P1-4：注入时记台账（快照 + 逐字段 diff），移除时只撤销自己加的东西；
    原厂设备（无台账）**不删**，只存快照供「恢复原厂」。
    """
    if key not in _ALL_KEYS:
        raise KeyError(f"{key} 不在设备块清单里")
    uid = str(unit or (params or {}).get("unit") or "")
    piece = src.get(key) if isinstance(src, dict) else src
    if on:
        _healed = _heal_polluted_stab(tree)
        try:
            _healed += _heal_incomplete_stab(tree, src)
        except Exception:
            pass
        snap = _snap_tree(tree)
        old_rec = _ledger_get(uid, key) if uid else None
        fn = _INJECT[key]
        r = fn(tree, piece, params or {})
        if _healed:
            r.setdefault("added", []).extend(_healed)
        added_paths = _diff_paths(_parse_snap(snap), tree) if snap else []
        # fix287：重复勾选（设备已装）时快照会变成「已装之后」的状态、本次 diff 只剩新增 →
        # 取消勾选/恢复原厂会漏删。与旧台账合并：保留最早快照 + added_paths 并集。
        if isinstance(old_rec, dict) and old_rec.get("mode") == "tool" and \
                isinstance(old_rec.get("added_paths"), list):
            seen = {tuple(str(x) for x in (x2.get("p") or [])) for x2 in added_paths}
            for x2 in old_rec["added_paths"]:
                kk = tuple(str(x) for x in (x2.get("p") or []))
                if kk not in seen:
                    added_paths.append(x2)
                    seen.add(kk)
            if old_rec.get("snap") and snap:
                snap = old_rec["snap"]
        rec = {"mode": "tool", "when": time.strftime("%Y-%m-%d %H:%M:%S"),
               "snap": snap, "added_paths": added_paths}
        if uid:
            _ledger_set(uid, key, rec)
        r["state"] = "on"
        r["source"] = "tool"
        r["ledger"] = {"added": len(rec["added_paths"]), "canRestore": bool(snap)}
        return r
    if not equipped(tree, key, aces):
        # 本来就没装：取消勾选是空操作，不写台账/不动数据
        return {"removed": [], "state": "off", "note": "本来就没装，无需删除"}
    rec = _ledger_get(uid, key) if uid else None
    if rec and rec.get("added_paths") is not None:
        # fix287：雷达天线部件是「从 equipment_body_turret 挪进 sensor 组」的移动 →
        # 先挪回原组，再按 added_paths 删，否则直接把挪过去的部件删没了。
        if key == "radar":
            try:
                _radar_unrelocate(tree)
            except Exception:
                pass
        removed = _remove_by_paths(tree, rec["added_paths"])
        # fix287：原来这里做「整车 vs 注入前快照」的 residual cleanup → 会把快照之后加的
        # 别的设备（虎王 ircm/auto_track/nightVision/laser/thermal/radar/APS）连同用户改动
        # 一起删掉（15:34 取消勾选稳定器 → 虎王整车被打回底包）。改成只清理本设备范围内的残留。
        residual = _scoped_residual(tree, rec.get("snap"), key)
        if key == "radar":
            # 旧台账（如鼬鼠 15:34 重复勾选后 added_paths=[]）可能漏记整块雷达 →
            # 无节点车的雷达本来就是工具注入的，直接走专用移除器清干净。
            try:
                if _model_has_radar_anim(tree) is False and _search_radar_entries(tree, aces):
                    rr = _rm_radar(tree, aces, piece)
                    removed = list(removed or []) + list(rr.get("removed") or [])
            except Exception:
                pass
        if uid:
            _ledger_del(uid, key)
        out = {"removed": removed, "state": "off", "byLedger": True,
               "residual": residual, "restoredFromSnapshot": False}
        if not removed:
            # 台账在、但路径已不存在（例如还原/手动清过）→ 明确告知，不要假装删了
            out["warn"] = True
            out["note"] = "台账里的路径已不存在（可能已还原/被清过），已清理台账；本体没有可删除内容"
        return out
    # 双稳：工具建的改动件/无台账也必须能移除（用户实测「勾了拿不下来、也没提示」）
    if key == "stabilizer":
        mods = W.first(tree, "modifications")
        has_tool_mod = isinstance(mods, dict) and W.first(mods, "tank_stabilizer_system_mod") is not None
        if has_tool_mod or not equipped(tree, key, aces):
            r = _rm_stabilizer(tree)
            r["forced"] = True
            r["state"] = "off"
            r["note"] = "无台账/旧版本注入：已按方法直接移除双稳（含工具改装件）"
            return r
        r = _rm_stabilizer(tree)
        r["forced"] = True
        r["state"] = "off"
        return r
    # 原厂 / 旧版本注入（没有台账）：一律不删，先存快照（之后可「恢复原厂」）
    snap = _snap_tree(tree)
    if uid and snap:
        _ledger_set(uid, key, {"mode": "native", "when": time.strftime("%Y-%m-%d %H:%M:%S"),
                               "snap": snap, "added_paths": None})
    return {"removed": [], "state": "native", "byLedger": False, "warn": True,
            "note": "该设备是原厂配置（本工具没有注入台账）：取消勾选不会删除原厂数据；"
                    "需要恢复原厂请点「恢复原厂」"}


def restore_snapshot(unit, key):
    """把「恢复原厂」快照返回成 (tree, 信息)；没有快照 → KeyError。"""
    rec = _ledger_get(unit, key)
    if not rec or not rec.get("snap"):
        raise KeyError("没有该设备的原厂快照（只有本工具注入过/移除过的设备才有）")
    cp = _parse_snap(rec["snap"])
    return cp, {"unit": str(unit), "key": str(key), "mode": rec.get("mode"),
                "when": rec.get("when")}



# ---------------------------------------------------------------- 雷达参数（可编辑）
# 雷达真正生效的参数在**引用的 sensor blk**（gamedata/sensors/*.blk）里，不在载具 blk。
# 这是全局共享文件（所有用同一雷达的车一起变）——UI 上会明确提示。
RADAR_EDIT_FIELDS = (
    ("transivers/search/range", "搜索距离（m）", "float"),
    ("transivers/search/rangeMax", "最大搜索距离（m）", "float"),
    ("transivers/search/power", "发射功率", "float"),
    ("transivers/search/band", "频段（整数）", "int"),
    ("scanPatterns/search/period", "扫描周期（秒，越小转得越快）", "float"),
    ("scanPatterns/search/barHeight", "条带高度（度）", "float"),
    ("scanPatterns/search/barsCount", "条数", "int"),
    ("scanPatterns/search/centerElevation", "中心仰角（度）", "float"),
    ("scopeRangeSets/search/range1", "距离档 1（m）", "float"),
    ("scopeRangeSets/search/range2", "距离档 2（m）", "float"),
    ("signals/search/distance/minValue", "最小测距（m）", "float"),
    ("signals/search/distance/maxValue", "最大测距（m）", "float"),
    ("signals/search/dopplerSpeed/maxValue", "最大多普勒速度（m/s）", "float"),
    ("signals/search/groundClutter", "地面杂波过滤", "bool"),
)


def _split_idx(part):
    """把路径段拆成 (键名, 下标或 None)：`band[3]` → ("band", 3)，`transivers` → ("transivers", None)。

    下标只用于「一个键下真有多个元素」的列表（如 band[8] / targetTypeId[94]）；
    blk 里「列表包一个 dict」的单元素包装由 W.first() 自动解包，路径里不带 [0]。
    """
    i = part.rfind("[")
    if i > 0 and part.endswith("]"):
        try:
            return part[:i], int(part[i + 1:-1])
        except ValueError:
            return part, None
    return part, None


def _leaf_kind(node):
    """按叶子原始类型决定写法：Bool→bool / Int→int / 其它→float。

    写错类型会把 blk 的类型标记一起改掉（Int 写成 Float），引擎按 i 读时可能出错，
    所以自动枚举出来的字段按原类型写回。
    """
    tn = type(node).__name__
    if tn == "Bool":
        return "bool"
    if tn == "Int":
        return "int"
    return "float"


def _path_walk(node, parts):
    """按路径段数组走树（支持 `key[i]` 下标）；走不到就返回 None。"""
    cur = node
    for part in parts:
        if not isinstance(cur, dict):
            return None
        key, idx = _split_idx(part)
        if idx is None:
            cur = W.first(cur, key)
        else:
            vals = W.all_of(cur, key)
            cur = vals[idx] if -len(vals) <= idx < len(vals) else None
    return cur


def _blk_path_get(node, path):
    return _path_walk(node, path.split("/"))


def _blk_path_set(node, path, value, kind):
    """按原类型写叶子（只改已存在的字段）；返回 (before, after) 或 None。

    支持 `key[i]`：一个键下多个元素时按下标原地改（band[3] 这种 Int 列表）。
    """
    parts = path.split("/")
    parent = _path_walk(node, parts[:-1])
    if not isinstance(parent, dict):
        return None
    key, idx = _split_idx(parts[-1])
    if idx is None:
        cur = W.first(parent, key)
        if cur is None:
            return None
        before = getattr(cur, "value", cur)
        try:
            if kind == "int":
                W.set_int(parent, key, int(round(float(value))))
            elif kind == "bool":
                W.set_bool(parent, key, bool(value))
            else:
                W.set_float(parent, key, float(value))
        except Exception:
            return None
        after = getattr(W.first(parent, key), "value", W.first(parent, key))
        return before, after
    lst = parent.get(Name.of(key))
    if not isinstance(lst, (list, tuple)) or not (-len(lst) <= idx < len(lst)):
        return None
    leaf = lst[idx]
    if isinstance(leaf, (dict, list, tuple)):
        return None
    before = getattr(leaf, "value", leaf)
    try:
        if kind == "int":
            lst[idx] = Int(int(round(float(value))))
        elif kind == "bool":
            lst[idx] = Bool(bool(value))
        else:
            lst[idx] = Float(float(value))
    except Exception:
        return None
    after = getattr(lst[idx], "value", lst[idx])
    return before, after


def _radar_entries(tree, aces=None):
    """列出该车 sensors 里所有 type=radar 的条目 → [{entry, blk, rel, tree}]。"""
    out = []
    sens = W.first(tree, "sensors")
    if not isinstance(sens, dict):
        return out
    for s in (W.all_of(sens, "sensor") or []):
        if not isinstance(s, dict):
            continue
        blk = str(W.gvt(s, "blk") or "")
        if not blk:
            continue
        rel = aces.resolve(blk) if aces is not None else None
        st = None
        if rel:
            try:
                st = aces.load(rel)
            except Exception:
                st = None
        if st is not None:
            is_radar = str(W.gvt(st, "type") or "").lower() == "radar"
        else:
            low = blk.lower()
            is_radar = ("radar" in low or "gepard" in low or "sr.blk" in low)
        if is_radar:
            out.append({"entry": s, "blk": blk, "rel": rel, "tree": st})
    return out


def _radar_entry_with_fields(tree, aces):
    """挑一条「真的有这些参数」的雷达 sensor（合并车可能先有自动跟踪雷达，它没有搜索参数）。"""
    for ent in _radar_entries(tree, aces):
        if ent.get("tree") is None:
            continue
        for path, _label, _kind in RADAR_EDIT_FIELDS:
            if _blk_path_get(ent["tree"], path) is not None:
                return ent
    return None


def _search_radar_entries(tree, aces=None):
    """有搜索通道的雷达——即「可搜索/可跟踪的防空雷达」。

    实测 181 台坦克有 radar-type 传感器，其中 111 台只有车长自动跟踪雷达
    （fr_leclerc_auto_target_tracker / su_bmp_auto_target_tracker，transivers 只有 `track`），
    不能当成「装了防空雷达」，否则这些车永远显示已装、注入被跳过。
    fix290：搜索雷达的 transivers 有两种写法——`search`（Gepard/W2/常规防空）与 `common`
    （Type 81 TA / Giraffe AMB / 9S18M3 等 FCS 雷达、以及 ZSU-23-4/37-2 的 Gun Dish）→ 两种都算；
    只认 `track` 的自动跟踪器仍排除。
    """
    out = []
    for ent in _radar_entries(tree, aces):
        st = ent.get("tree")
        has = False
        if st is not None:
            tr = W.first(st, "transivers")
            has = isinstance(tr, dict) and (W.first(tr, "search") is not None
                                            or W.first(tr, "common") is not None)
        else:
            low = ent.get("blk", "").lower()
            has = ("search" in low) or ("gepard" in low) or ("_sr" in low)
        if has:
            out.append(ent)
    return out


def _radar_entry_for_blk(aces, blk):
    """按「指定的那本雷达」建条目（航电页要列的是这台飞机实际装的那本雷达，
    不是同车 sensors 里顺手排在前面的 ESM/自动跟踪器）。"""
    if aces is None or not blk:
        return None
    try:
        rel = aces.resolve(blk)
        if rel is None:
            return None
        t = aces.load(rel)
    except Exception:
        return None
    if not isinstance(t, dict):
        return None
    return {"entry": None, "blk": rel, "rel": rel, "tree": t}


# ---------------------------------------------------------------- 雷达字段友好标签（五语）
# 为什么需要：sensor blk 里的字段是引擎的英文物理名/路径（transivers/mprf/sideLobesSensitivity），
# 玩家看不懂。界面按「中文标签（主）+ 原始路径（副）」显示，未收录的字段回退原始 key
# （绝不吞字段）。分组按路径第一段（transivers/signals/scanPatterns/fsms…），不同雷达类型
# （脉冲/多普勒/PESA/AESA/火控/搜索）只是叶子多少不同，同一套标签通用。
RADAR_SEGMENTS = {
    "transivers": {"zh": "收发机", "en": "Transceivers", "ja": "送受信機", "ru": "Приёмопередатчики", "ko": "송수신기"},
    "transiver": {"zh": "收发机", "en": "Transceiver", "ja": "送受信機", "ru": "Приёмопередатчик", "ko": "송수신기"},
    "mprf": {"zh": "中重频", "en": "MPRF", "ja": "中PRF", "ru": "СЧПИ", "ko": "중PRF"},
    "hprf": {"zh": "高重频", "en": "HPRF", "ja": "高PRF", "ru": "ВЧПИ", "ko": "고PRF"},
    "lprf": {"zh": "低重频", "en": "LPRF", "ja": "低PRF", "ru": "НЧПИ", "ko": "저PRF"},
    "gtm": {"zh": "地面目标模式", "en": "GTM", "ja": "地上目標モード", "ru": "Режим GTM", "ko": "지상 표적 모드"},
    "search": {"zh": "搜索", "en": "Search", "ja": "搜索", "ru": "Поиск", "ko": "탐색"},
    "track": {"zh": "跟踪", "en": "Track", "ja": "追尾", "ru": "Сопровождение", "ko": "추적"},
    "tws": {"zh": "边扫边跟 TWS", "en": "TWS", "ja": "TWS", "ru": "TWS", "ko": "TWS"},
    "acm": {"zh": "近距格斗 ACM", "en": "ACM", "ja": "ACM", "ru": "ACM", "ko": "ACM"},
    "irst": {"zh": "红外搜索跟踪 IRST", "en": "IRST", "ja": "IRST", "ru": "IRST", "ko": "IRST"},
    "signals": {"zh": "信号", "en": "Signals", "ja": "信号", "ru": "Сигналы", "ko": "신호"},
    "signal": {"zh": "信号", "en": "Signal", "ja": "信号", "ru": "Сигнал", "ko": "신호"},
    "scanPatterns": {"zh": "扫描方式", "en": "Scan patterns", "ja": "走査パターン", "ru": "Режимы сканирования", "ko": "주사 패턴"},
    "fsms": {"zh": "状态机", "en": "FSM", "ja": "状態遷移", "ru": "Автоматы", "ko": "상태 머신"},
    "antenna": {"zh": "天线", "en": "Antenna", "ja": "アンテナ", "ru": "Антенна", "ko": "안테나"},
    "distance": {"zh": "距离", "en": "Range", "ja": "距離", "ru": "Дальность", "ko": "거리"},
    "dopplerSpeed": {"zh": "多普勒速度", "en": "Doppler speed", "ja": "ドップラー速度", "ru": "Доплер. скорость", "ko": "도플러 속도"},
    "top": {"zh": "通用", "en": "General", "ja": "共通", "ru": "Общее", "ko": "일반"},
}

RADAR_FIELD_L10N = {
    # 核心 / 数据链（item 4：可改的「同时接战/数据链数量」）
    "weaponTargetsMax": {"zh": "数据链：同时引导上限", "en": "Datalink: max guided targets", "ja": "データリンク：同時誘導上限", "ru": "Даталинк: лимит одноврем. наведения", "ko": "데이터링크: 동시 유도 상한"},
    "launchedMissilesPredictedPositionsMax": {"zh": "数据链：同时预测弹位上限", "en": "Datalink: max predicted missile slots", "ja": "データリンク：同時予測弾位上限", "ru": "Даталинк: лимит прогноз. позиций ракет", "ko": "데이터링크: 동시 예측 탄 위치 상한"},
    # 收发机通用
    "power": {"zh": "发射功率", "en": "Transmit power", "ja": "送信出力", "ru": "Мощность излучения", "ko": "송신 출력"},
    "band": {"zh": "频段", "en": "Band", "ja": "周波数帯", "ru": "Диапазон", "ko": "주파수 대역"},
    "rcs": {"zh": "目标 RCS", "en": "Target RCS", "ja": "目標RCS", "ru": "ЭПР цели", "ko": "표적 RCS"},
    "range": {"zh": "作用距离", "en": "Range", "ja": "探知距離", "ru": "Дальность", "ko": "탐지 거리"},
    "rangeMax": {"zh": "最大距离", "en": "Max range", "ja": "最大距離", "ru": "Макс. дальность", "ko": "최대 거리"},
    "rangeMin": {"zh": "最小距离", "en": "Min range", "ja": "最小距離", "ru": "Мин. дальность", "ko": "최소 거리"},
    "sideLobesAttenuation": {"zh": "旁瓣抑制", "en": "Side-lobe attenuation", "ja": "サイドローブ減衰", "ru": "Подавление бок. лепестков", "ko": "사이드로브 감쇠"},
    "sideLobesSensitivity": {"zh": "旁瓣灵敏度", "en": "Side-lobe sensitivity", "ja": "サイドローブ感度", "ru": "Чувствит. бок. лепестков", "ko": "사이드로브 감도"},
    "angleHalfSens": {"zh": "半功率角（天线波束宽）", "en": "Half-power beam width", "ja": "半値角（ビーム幅）", "ru": "Ширина луча", "ko": "반전력 빔 폭"},
    "antennaAngleHalfSens": {"zh": "天线半波束角", "en": "Antenna half-beam angle", "ja": "アンテナ半ビーム角", "ru": "Полуугол луча", "ko": "안테나 반빔 각"},
    "elevation": {"zh": "天线俯仰", "en": "Antenna elevation", "ja": "アンテナ俯仰", "ru": "Угол места антенны", "ko": "안테나 상하각"},
    "azimuth": {"zh": "天线方位", "en": "Antenna azimuth", "ja": "アンテナ方位", "ru": "Азимут антенны", "ko": "안테나 방위"},
    "azimuthLimits": {"zh": "方位范围", "en": "Azimuth limits", "ja": "方位範囲", "ru": "Пределы азимута", "ko": "방위 범위"},
    "elevationLimits": {"zh": "俯仰范围", "en": "Elevation limits", "ja": "俯仰範囲", "ru": "Пределы угла места", "ko": "상하각 범위"},
    "width": {"zh": "宽度/门宽", "en": "Width", "ja": "幅", "ru": "Ширина", "ko": "폭"},
    "minValue": {"zh": "最小值", "en": "Min value", "ja": "最小値", "ru": "Мин. значение", "ko": "최솟값"},
    "maxValue": {"zh": "最大值", "en": "Max value", "ja": "最大値", "ru": "Макс. значение", "ko": "최댓값"},
    "angularAccuracy": {"zh": "角度精度", "en": "Angular accuracy", "ja": "角度精度", "ru": "Угловая точность", "ko": "각도 정밀도"},
    "distanceAccuracy": {"zh": "测距精度", "en": "Range accuracy", "ja": "測距精度", "ru": "Точность дальности", "ko": "거리 정밀도"},
    "track": {"zh": "可跟踪", "en": "Can track", "ja": "追尾可", "ru": "Сопровождение", "ko": "추적 가능"},
    "targetId": {"zh": "目标识别", "en": "Target ID", "ja": "目標識別", "ru": "Опознавание цели", "ko": "표적 식별"},
    "friendFoeId": {"zh": "敌我识别", "en": "IFF", "ja": "敵味方識別", "ru": "Свой-чужой", "ko": "아군 적군 식별"},
    "groundClutter": {"zh": "地面杂波", "en": "Ground clutter", "ja": "地面クラッタ", "ru": "Отражения от земли", "ko": "지면 클러터"},
    "aircraftAsTarget": {"zh": "以飞机为目标", "en": "Aircraft as targets", "ja": "航空機を目標", "ru": "Цели-самолёты", "ko": "항공기 표적"},
    "groundVehiclesAsTarget": {"zh": "以地面车辆为目标", "en": "Ground vehicles as targets", "ja": "地上車両を目標", "ru": "Цели-наземная техника", "ko": "지상 차량 표적"},
    "shipsAsTarget": {"zh": "以舰船为目标", "en": "Ships as targets", "ja": "艦船を目標", "ru": "Цели-корабли", "ko": "함정 표적"},
    "detectWeapon": {"zh": "探测弹药", "en": "Detect weapons", "ja": "弾薬を探知", "ru": "Обнаружение боеприпасов", "ko": "탄약 탐지"},
    "rangeFinder": {"zh": "测距", "en": "Rangefinder", "ja": "測距", "ru": "Дальномер", "ko": "거리측정"},
    "dopplerSpeedFinder": {"zh": "多普勒测速", "en": "Doppler speed finding", "ja": "ドップラー測速", "ru": "Доплер. измерение скорости", "ko": "도플러 속도 측정"},
    "absDopplerSpeed": {"zh": "绝对多普勒速度", "en": "Absolute Doppler speed", "ja": "絶対ドップラー速度", "ru": "Абс. доплер. скорость", "ko": "절대 도플러 속도"},
    "mainBeamDopplerSpeed": {"zh": "主波束多普勒速度", "en": "Main-beam Doppler speed", "ja": "主ビームドップラー速度", "ru": "Доплер по главному лучу", "ko": "주빔 도플러 속도"},
    "mainBeamNotchWidth": {"zh": "主波束缺口宽度", "en": "Main-beam notch width", "ja": "主ビームノッチ幅", "ru": "Ширина провала главного луча", "ko": "주빔 노치 폭"},
    "mainBeamNotchMaxElevation": {"zh": "主波束缺口最大俯仰", "en": "Main-beam notch max elevation", "ja": "主ビームノッチ最大仰角", "ru": "Макс. угол провала", "ko": "주빔 노치 최대 상하각"},
    "dynamicRange": {"zh": "动态范围", "en": "Dynamic range", "ja": "ダイナミックレンジ", "ru": "Динамический диапазон", "ko": "다이내믹 레인지"},
    "targetRadiusMin": {"zh": "目标最小半径", "en": "Min target radius", "ja": "目標最小半径", "ru": "Мин. радиус цели", "ko": "표적 최소 반경"},
    "type": {"zh": "类型", "en": "Type", "ja": "種類", "ru": "Тип", "ko": "유형"},
    "hmd": {"zh": "头盔瞄准联动", "en": "HMD slaving", "ja": "HMD連動", "ru": "Привязка к HMD", "ko": "HMD 연동"},
    "scanPattern": {"zh": "扫描模式", "en": "Scan pattern", "ja": "走査パターン", "ru": "Режим сканирования", "ko": "주사 패턴"},
    "scanPeriod": {"zh": "扫描周期", "en": "Scan period", "ja": "走査周期", "ru": "Период сканирования", "ko": "주사 주기"},
    "scanSector": {"zh": "扫描扇区", "en": "Scan sector", "ja": "走査セクター", "ru": "Сектор сканирования", "ko": "주사 섹터"},
    "alpha": {"zh": "滤波 α", "en": "Filter alpha", "ja": "フィルタα", "ru": "Фильтр α", "ko": "필터 α"},
    "betta": {"zh": "滤波 β", "en": "Filter beta", "ja": "フィルタβ", "ru": "Фильтр β", "ko": "필터 β"},
    "rateLim": {"zh": "速率限幅", "en": "Rate limit", "ja": "レート制限", "ru": "Ограничение скорости", "ko": "변화율 제한"},
    "rateLimTimeOut": {"zh": "速率限幅超时", "en": "Rate limit timeout", "ja": "レート制限タイムアウト", "ru": "Тайм-аут ограничения", "ko": "변화율 제한 시간 초과"},
    "inertialTimeMax": {"zh": "惯性外推时长", "en": "Max inertial extrapolation", "ja": "慣性外挿時間", "ru": "Макс. инерц. экстраполяция", "ko": "관성 외삽 시간"},
    "accelLim": {"zh": "加速度限幅", "en": "Acceleration limit", "ja": "加速度制限", "ru": "Ограничение ускорения", "ko": "가속도 제한"},
    "accelLimTimeOut": {"zh": "加速度限幅超时", "en": "Acceleration limit timeout", "ja": "加速度制限タイムアウト", "ru": "Тайм-аут ограничения ускор.", "ko": "가속도 제한 시간 초과"},
    "limit": {"zh": "数量上限", "en": "Limit", "ja": "上限数", "ru": "Предел", "ko": "상한"},
    "timeOut": {"zh": "超时", "en": "Timeout", "ja": "タイムアウト", "ru": "Тайм-аут", "ko": "시간 초과"},
    "rangeMult": {"zh": "距离倍率", "en": "Range multiplier", "ja": "距離倍率", "ru": "Множитель дальности", "ko": "거리 배율"},
    "showMissileLaunchZone": {"zh": "显示导弹发射区", "en": "Show missile launch zone", "ja": "ミサイル発射域を表示", "ru": "Показывать зону пуска", "ko": "미사일 발사 구역 표시"},
    "showMissileDgftLaunchZone": {"zh": "显示格斗发射区", "en": "Show dogfight launch zone", "ja": "格闘戦発射域を表示", "ru": "Показывать зону ближнего боя", "ko": "근접전 발사 구역 표시"},
    "showMissileAimLead": {"zh": "显示导弹提前量", "en": "Show missile aim lead", "ja": "ミサイル先導量を表示", "ru": "Показывать упреждение ракеты", "ko": "미사일 조준 선행량 표시"},
}
# 第二批（task: 打包前收口）——按检查员《批次2-用户反馈复核》的 Top90 叶子名清单补齐，
# 目标是让 CAPTOR-M 这类 316 字段的雷达「80%+ 字段有中文名」。未收录的仍回退原始 key。
RADAR_FIELD_L10N.update({
    "period": {"zh": "扫描周期(s)", "en": "Scan period (s)", "ja": "走査周期(秒)", "ru": "Период сканирования (с)", "ko": "주사 주기(초)"},
    "barHeight": {"zh": "条带高度(度)", "en": "Bar height (deg)", "ja": "バー高さ(度)", "ru": "Высота строки (град)", "ko": "바 높이(도)"},
    "barsCount": {"zh": "条带数", "en": "Bar count", "ja": "バー数", "ru": "Число строк", "ko": "바 수"},
    "rollStabLimit": {"zh": "横滚稳定限制", "en": "Roll stab. limit", "ja": "ロール安定限界", "ru": "Предел стаб. по крену", "ko": "롤 안정 한계"},
    "pitchStabLimit": {"zh": "俯仰稳定限制", "en": "Pitch stab. limit", "ja": "ピッチ安定限界", "ru": "Предел стаб. по тангажу", "ko": "피치 안정 한계"},
    "yawStabLimit": {"zh": "偏航稳定限制", "en": "Yaw stab. limit", "ja": "ヨー安定限界", "ru": "Предел стаб. по рысканию", "ko": "요 안정 한계"},
    "pos": {"zh": "位置", "en": "Position", "ja": "位置", "ru": "Позиция", "ko": "위치"},
    "value": {"zh": "数值", "en": "Value", "ja": "値", "ru": "Значение", "ko": "값"},
    "num": {"zh": "数量", "en": "Number", "ja": "数量", "ru": "Количество", "ko": "수량"},
    "signalWidthMin": {"zh": "最小信号宽度", "en": "Min signal width", "ja": "最小信号幅", "ru": "Мин. ширина сигнала", "ko": "최소 신호 폭"},
    "azimuthWidth": {"zh": "方位角宽(度)", "en": "Azimuth width (deg)", "ja": "方位幅(度)", "ru": "Ширина по азимуту (град)", "ko": "방위 폭(도)"},
    "elevationWidth": {"zh": "俯仰角宽(度)", "en": "Elevation width (deg)", "ja": "仰角幅(度)", "ru": "Ширина по углу места (град)", "ko": "상하각 폭(도)"},
    "widthRange": {"zh": "宽度范围", "en": "Width range", "ja": "幅の範囲", "ru": "Диапазон ширины", "ko": "폭 범위"},
    "sensorIndex": {"zh": "传感器索引", "en": "Sensor index", "ja": "センサ索引", "ru": "Индекс сенсора", "ko": "센서 인덱스"},
    "dirRateLim": {"zh": "角速度限制", "en": "Angular rate limit", "ja": "角速度制限", "ru": "Предел угл. скорости", "ko": "각속도 제한"},
    "centerElevation": {"zh": "中心仰角(度)", "en": "Center elevation (deg)", "ja": "中心仰角(度)", "ru": "Центр. угол места (град)", "ko": "중심 상하각(도)"},
    "pauseMax": {"zh": "最大停顿", "en": "Max pause", "ja": "最大休止", "ru": "Макс. пауза", "ko": "최대 휴지"},
    "distanceWidth": {"zh": "距离波门宽度", "en": "Range gate width", "ja": "距離ゲート幅", "ru": "Ширина строба дальности", "ko": "거리 게이트 폭"},
    "distanceRelWidthMin": {"zh": "相对距离波门下限", "en": "Min relative range gate", "ja": "相対距離ゲート下限", "ru": "Мин. относит. строб дальности", "ko": "상대 거리 게이트 하한"},
    "posGateMaxTime": {"zh": "位置波门最长时间", "en": "Position gate max time", "ja": "位置ゲート最大時間", "ru": "Макс. время строба позиции", "ko": "위치 게이트 최대 시간"},
    "dopplerSpeedGateMaxTime": {"zh": "多普勒波门最长时间", "en": "Doppler gate max time", "ja": "ドップラーゲート最大時間", "ru": "Макс. время доплер. строба", "ko": "도플러 게이트 최대 시간"},
    "posGateRangeInitial": {"zh": "位置波门初始距离", "en": "Position gate initial range", "ja": "位置ゲート初期距離", "ru": "Нач. дальность строба позиции", "ko": "위치 게이트 초기 거리"},
    "pulseWidth": {"zh": "脉宽(s)", "en": "Pulse width (s)", "ja": "パルス幅(秒)", "ru": "Ширина импульса (с)", "ko": "펄스 폭(초)"},
    "prf": {"zh": "脉冲重复频率 PRF", "en": "PRF", "ja": "PRF", "ru": "ЧПИ (PRF)", "ko": "PRF"},
    "pulsePower": {"zh": "脉冲功率", "en": "Pulse power", "ja": "パルス出力", "ru": "Импульсная мощность", "ko": "펄스 출력"},
    "timeMin": {"zh": "最短时间", "en": "Min time", "ja": "最小時間", "ru": "Мин. время", "ko": "최소 시간"},
    "matchSector": {"zh": "匹配扇区", "en": "Match sector", "ja": "一致セクター", "ru": "Сектор совпадения", "ko": "일치 섹터"},
    "txSidelobes": {"zh": "发射副瓣", "en": "Tx side lobes", "ja": "送信サイドローブ", "ru": "Бок. лепестки передачи", "ko": "송신 사이드로브"},
    "signalHoldTime": {"zh": "信号保持时间", "en": "Signal hold time", "ja": "信号保持時間", "ru": "Время удержания сигнала", "ko": "신호 유지 시간"},
    "targetHoldTime": {"zh": "目标保持时间", "en": "Target hold time", "ja": "目標保持時間", "ru": "Время удержания цели", "ko": "표적 유지 시간"},
    "newTargetHoldTime": {"zh": "新目标保持时间", "en": "New target hold time", "ja": "新目標保持時間", "ru": "Время удержания новой цели", "ko": "신규 표적 유지 시간"},
    "dopplerSpeedWidth": {"zh": "多普勒速度宽度", "en": "Doppler speed width", "ja": "ドップラー速度幅", "ru": "Ширина доплер. скорости", "ko": "도플러 속도 폭"},
    "dopplerSpeedRelWidthMin": {"zh": "相对多普勒下限", "en": "Min relative Doppler", "ja": "相対ドップラー下限", "ru": "Мин. относит. доплер", "ko": "상대 도플러 하한"},
    "priority": {"zh": "优先级", "en": "Priority", "ja": "優先度", "ru": "Приоритет", "ko": "우선순위"},
    "maxUnambiguousValue": {"zh": "最大无模糊值", "en": "Max unambiguous value", "ja": "最大非曖昧値", "ru": "Макс. однозначное значение", "ko": "최대 모호성 없는 값"},
    "dt": {"zh": "时间步长", "en": "Time step", "ja": "時間ステップ", "ru": "Шаг времени", "ko": "시간 간격"},
    "limTimeOut": {"zh": "限制超时", "en": "Limit timeout", "ja": "制限タイムアウト", "ru": "Тайм-аут ограничения", "ko": "제한 시간 초과"},
    "closureRateMin": {"zh": "最小接近率", "en": "Min closure rate", "ja": "最小接近率", "ru": "Мин. скорость сближения", "ko": "최소 접근률"},
    "angularRateMax": {"zh": "最大角速度", "en": "Max angular rate", "ja": "最大角速度", "ru": "Макс. угл. скорость", "ko": "최대 각속도"},
    "emission": {"zh": "辐射状态", "en": "Emission", "ja": "放射状態", "ru": "Излучение", "ko": "방사 상태"},
    "trackedTargetsMax": {"zh": "同时跟踪目标数", "en": "Max tracked targets", "ja": "同時追尾数", "ru": "Макс. сопровождаемых целей", "ko": "동시 추적 표적 수"},
})
for _i in range(1, 8):
    RADAR_FIELD_L10N["range%d" % _i] = {
        "zh": "距离档 %d(m)" % _i, "en": "Range step %d (m)" % _i,
        "ja": "距離段 %d(m)" % _i, "ru": "Дальность %d (м)" % _i,
        "ko": "거리 단계 %d(m)" % _i,
    }


# 数据链/同时接战类字段（item 4：界面上单独成组、给「可改」入口）
RADAR_DATALINK_FIELDS = (
    "weaponTargetsMax",
    "launchedMissilesPredictedPositionsMax",
)


def radar_l10n_for(path):
    """字段路径 → 五语标签 dict（未收录 → None，界面回退原始 key）。"""
    segs = [s for s in str(path or "").split("/") if s]
    if not segs:
        return None
    return RADAR_FIELD_L10N.get(segs[-1])


def radar_group_of(path):
    """字段路径 → 分组 id（第一个非 list 段；顶层字段 → 'top'）+ 五语分组名。"""
    segs = [s for s in str(path or "").split("/") if s]
    gid = segs[0] if len(segs) > 1 else "top"
    lab = RADAR_SEGMENTS.get(gid) or {"zh": gid, "en": gid, "ja": gid, "ru": gid, "ko": gid}
    return gid, lab


def _l10n_join(seg_l10n, leaf_l10n, raw_leaf):
    """拼「分组·字段」五语标签；缺的用原始 key 兜底。"""
    out = {}
    for lang in ("zh", "en", "ja", "ru", "ko"):
        seg = (seg_l10n or {}).get(lang) or ""
        leaf = (leaf_l10n or {}).get(lang) or raw_leaf
        out[lang] = (seg + " · " + leaf) if seg else leaf
    return out


def radar_fields(tree, aces, blk=None):
    """雷达可编辑参数（读 sensor blk 的当前值）；没装雷达 → []。

    blk 给定时直接读那一本传感器文件（航电页按实际雷达列字段）；不给就按登记表挑
    一条「真有这些参数」的雷达。两者都落空时兜底取第一条读得到树的雷达 ——
    全字段可调（自动枚举）本来就要求「只要 blk 能读到就列出数值叶子」。
    """
    ent = _radar_entry_for_blk(aces, blk) if blk else None
    if ent is None:
        ent = _radar_entry_with_fields(tree, aces)
    if ent is None:
        for _e in _radar_entries(tree, aces):
            if _e.get("tree") is not None:
                ent = _e
                break
    if ent is None or ent.get("tree") is None:
        return []
    out = []

    def _item(path, kind, value, sensor, auto=False):
        """统一文案字段：label（五语主标签）/ raw（原始路径，副）/ group（分组）+ curated（数据链）。"""
        leaf = [s for s in str(path).split("/") if s][-1] if path else ""
        l10n = radar_l10n_for(path)
        gid, gl10n = radar_group_of(path)
        labels = _l10n_join(gl10n, l10n, leaf)
        it = {"id": path, "raw": path, "kind": kind, "value": value, "sensor": sensor,
              "label": labels["zh"], "labels": labels,
              "group": gid, "groupLabel": gl10n.get("zh"), "groupLabels": gl10n}
        if l10n:
            it["labelKnown"] = True
        if leaf in RADAR_DATALINK_FIELDS:
            it["curated"] = "datalink"
        if auto:
            it["auto"] = True
        return it

    for path, label, kind in RADAR_EDIT_FIELDS:
        node = _blk_path_get(ent["tree"], path)
        if node is None:
            continue
        out.append(_item(path, kind, getattr(node, "value", node),
                         ent["blk"].rsplit("/", 1)[-1][:-4]))
    # —— 全字段可调：把登记表之外的所有数值叶子也列出来（transivers.*.power / antenna.* 等）——
    seen = {f["id"] for f in out}
    sensor = ent["blk"].rsplit("/", 1)[-1][:-4]

    def _walk(node, path=""):
        """递归枚举数值叶子。路径拼法必须和 _blk_path_get/_blk_path_set 一致：

        * dict → 加一级 `键`；
        * 列表 → 只有**多个元素**才带下标 `[i]`（band[3] / targetTypeId[7]）；
          单元素列表是 blk 的「列表包一个值」包装（transivers: [dict]、power: [Float]），
          W.first() 会自动解包，路径里**不能再带 [0]**，否则读/写都找不到节点。
        """
        if isinstance(node, list):
            if len(node) == 1:
                _walk(node[0], path)
            else:
                for i, v in enumerate(node):
                    _walk(v, path + ("[%d]" % i))
        elif isinstance(node, dict):
            for k in node.keys():
                _walk(node[k], path + ("/" if path else "") + str(getattr(k, "value", k)))
        else:
            tn = type(node).__name__
            if tn == "Bool":      # 布尔不是「数值叶子」，不列（按数值写会把 Bool 改成 Float）
                return
            v = getattr(node, "value", node)
            if isinstance(v, (int, float)) and path and path not in seen:
                seen.add(path)
                out.append(_item(path, _leaf_kind(node), v, sensor, auto=True))
    try:
        _walk(ent["tree"])
    except Exception:
        pass
    return out


def set_radar_field(tree, aces, field_id, value):
    """改雷达 sensor blk 的某个参数（全局共享文件）。返回 {blk, sensor, field, before, after}。"""
    entries = _radar_entries(tree, aces)
    if not entries:
        raise KeyError("该车没有雷达（或传感器文件读不到），无法改雷达参数")
    reg = dict((pid, k) for pid, _lbl, k in RADAR_EDIT_FIELDS)
    kind = reg.get(str(field_id))
    if kind is None:
        kind = "float"      # 登记表之外默认按 float；下面按叶子原类型再纠正一次
    # 在「真有这个字段」的那条雷达上改（别写进没有该字段的自动跟踪雷达）
    for ent in entries:
        if ent.get("rel") is None or ent.get("tree") is None:
            continue
        node = _blk_path_get(ent["tree"], field_id)
        if node is None:
            continue
        _k = kind if str(field_id) in reg else _leaf_kind(node)   # 自动枚举的字段：按原类型写
        r = _blk_path_set(ent["tree"], field_id, value, _k)
        if r is None:
            continue
        return {"blk": ent["rel"], "sensor": ent["blk"].rsplit("/", 1)[-1][:-4],
                "field": field_id, "before": r[0], "after": r[1], "global": True}
    raise KeyError(f"没有雷达包含该字段：{field_id}")

# ------------------------------------------------------------------ 源块提取（真实现代载具，深拷贝素材）
def source_pieces(aces):
    """从现代坦克/飞机里取出可注入的真实源块（每个 key 一个 dict）。"""
    m1 = aces.load(aces.resolve("gamedata/units/tankmodels/cn_m1a2t.blk"))
    t80 = aces.load(aces.resolve("gamedata/units/tankmodels/ussr_t_80u.blk"))
    try:
        t90 = aces.load(aces.resolve("gamedata/units/tankmodels/ussr_t_90a.blk"))
    except Exception:
        t90 = None
    try:
        gepard = aces.load(aces.resolve("gamedata/units/tankmodels/germ_flakpz_1a2_gepard.blk"))
    except Exception:
        gepard = None
    try:
        pantsir = aces.load(aces.resolve("gamedata/units/tankmodels/ussr_pantsyr_s1.blk"))
    except Exception:
        pantsir = None
    try:
        w2 = aces.load(aces.resolve("gamedata/units/tankmodels/germ_wiesel_2_adwc.blk"))
    except Exception:
        w2 = None
    w2_dmg = W.first(w2, "DamageParts") if isinstance(w2, dict) else None
    w2_aa_menu = None
    try:
        if isinstance(w2, dict):
            w2_aa_menu = W.first(w2, "antiAirComplexMenu")
    except Exception:
        w2_aa_menu = None
    gepard_dmg = W.first(gepard, "DamageParts") if isinstance(gepard, dict) else None
    gepard_wep = None
    gepard_aa_menu = None
    try:
        if isinstance(gepard, dict):
            gepard_wep = W.first(W.first(gepard, "commonWeapons"), "Weapon")
            gepard_aa_menu = W.first(gepard, "antiAirComplexMenu")
    except Exception:
        gepard_wep = None
    m1w = main_weapon(m1)
    m1g = dm_group(m1)
    t80g = dm_group(t80)
    m1mods = W.first(m1, "modifications")
    t80mods = W.first(t80, "modifications")

    def _eff_stab_weapon(unit):
        """donor 的 modifications/*/effects/commonWeapons/Weapon[gunner0] 完整覆盖块。"""
        try:
            mods = W.first(unit, "modifications")
            if not isinstance(mods, dict):
                return None
            for mk in mods.keys():
                m = W.first(mods, str(mk))
                eff = W.first(m, "effects") if isinstance(m, dict) else None
                cw = W.first(eff, "commonWeapons") if isinstance(eff, dict) else None
                for ew in W.all_of(cw, "Weapon"):
                    if isinstance(ew, dict) and W.gvt(ew, "trigger") == "gunner0" \
                            and W.first(ew, "gunStabilizer") is not None:
                        return ew
        except Exception:
            return None
        return None

    try:
        ztz = aces.load(aces.resolve("gamedata/units/tankmodels/cn_ztz_99a.blk"))
    except Exception:
        ztz = None
    donor_stab_w = _eff_stab_weapon(m1) or _eff_stab_weapon(ztz)
    return {
        "stabilizer": {
            "gunStabilizer": W.first(m1w, "gunStabilizer"),
            "stabilizerDmPart": m1w.get(Name.of("stabilizerDmPart")),
            "effects_weapon": donor_stab_w,
            "fire_control_system_dm": W.first(m1g, "fire_control_system_dm"),
            "power_system_dm": W.first(m1g, "power_system_dm"),
        },
        "laser_rangefinder": {
            "block": W.first(t80mods, "modern_tank_laser_rangefinder"),
            "fire_control_system_dm": W.first(t80g, "fire_control_system_dm"),
            "fire_control_system_01_dm": W.first(t80g, "fire_control_system_01_dm"),
        },
        "thermal": {
            "block": W.first(m1mods, "night_vision_system"),
        },
        "night_vision": {
            "block": W.first(t80, "nightVision"),
            "fire_control_system_dm": W.first(t80g, "fire_control_system_dm"),
        },
        "power_system": {
            "block": W.first(m1g, "power_system_dm"),
        },
        "ircm": {
            "block": W.first(t90, "counterMeasures") if isinstance(t90, dict) else None,
        },
        "fire_control": {
            "gunStabilizer": W.first(m1w, "gunStabilizer"),
            "laser_block": W.first(t80mods, "modern_tank_laser_rangefinder"),
            "fire_control_system_dm": W.first(t80g, "fire_control_system_dm"),
            "fire_control_system_01_dm": W.first(t80g, "fire_control_system_01_dm"),
        },
        "auto_track": {
            "commanderView": W.first(t90, "commanderView") if isinstance(t90, dict) else None,
            "block": W.first(t80mods, "modern_tank_laser_rangefinder"),
            "fire_control_system_dm": W.first(t80g, "fire_control_system_dm"),
            "fire_control_system_01_dm": W.first(t80g, "fire_control_system_01_dm"),
            "tank_crew": W.first(t90, "tank_crew") if isinstance(t90, dict) else None,
        },
        "radar": {
            # fix285：雷达源换 Wiesel 2 ADWC 的 uk_thales_adad_search/track（FSM 无 parkAntenna；
            # 猎豹 de_gepard_sr 带 parkAntenna→靠雷达天线展开动画，Wiesel 1A4 模型没有雷达节点）。
            "sensors": W.first(w2, "sensors") if isinstance(w2, dict) else None,
            "onRadarAs": W.gvt(w2, "onRadarAs") if isinstance(w2, dict) else "sam",
            "sensor_group": W.first(w2_dmg, "sensor") if isinstance(w2_dmg, dict) else None,
            "aa_weapon": ({k: copy.deepcopy(W.first(gepard_wep, k))
                           for k in ("targetMsl", "targetPriority", "AttackShellMaxRadius",
                                     "forestallTime", "shellGroundRangeMax",
                                     "targetPriorityDefault", "targetPriorityMin")
                           if isinstance(gepard_wep, dict) and W.first(gepard_wep, k) is not None}
                          if isinstance(gepard_wep, dict) else {}),
            "aa_menu": copy.deepcopy(w2_aa_menu) if isinstance(w2_aa_menu, dict) else None,
            "aa_menu_old": copy.deepcopy(gepard_aa_menu) if isinstance(gepard_aa_menu, dict) else None,
            "anim_bones": None,
            "radar_animations": None,
            "radarAnimVar": W.gvt(w2, "radarAnimVar") if isinstance(w2, dict) else None,
            "radarDeployTime": W.gv(w2, "radarDeployTime") if isinstance(w2, dict) else None,
            "radarAntenaSpeed": W.gv(w2, "radarAntenaSpeed") if isinstance(w2, dict) else None,
        },
        "ballistic_computer": {},
    }
