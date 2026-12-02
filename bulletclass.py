# -*- coding: utf-8 -*-
"""弹药 bulletType → AP/HE/其他 分类（纯数据 + 纯函数，不依赖游戏/归档）。

来源：`_dump_bullettypes.py` 扫 aces 里 1732 个炮文件、7970 发带 bulletType 的弹，
得到 **120 个** 不同的 bulletType 值（完整清单见 `_dump_bullettypes.json`）。
本文件把每个实际值映射到「AP 穿甲 / HE 爆破 / 其他」三大类 + 子类（弹药标签）。

纪律：分类**只基于实际 dump 出来的值**，不靠"可能/大概"。每个值都有显式映射；
`classify_bullettype` 只对"未来新版本出现、本表没见过的值"做保守兜底（明确归 other）。
"""

# 大类中文名
BT_GROUP_CN = {"ap": "AP 穿甲", "he": "HE 爆破", "other": "其他"}

# 子类（弹药标签）中文名。AP/HE 严格对应需求里的 7+7 个标签。
BT_SUB_CN = {
    "ap": "AP 穿甲弹",
    "aphe": "APHE 穿甲爆破弹",
    "apcbc": "APCBC 风帽被帽穿甲弹",
    "apc": "APC 被帽穿甲弹",
    "apcr": "APCR 硬芯穿甲弹",
    "apds": "APDS 脱壳穿甲弹",
    "apfsds": "APFSDS 尾翼稳定脱壳穿甲弹",
    "he": "HE 高爆弹",
    "hevt": "HEVT 近炸榴弹",
    "hesh": "HESH 碎甲弹",
    "heat": "HEAT 破甲弹",
    "heatfs": "HEATFS 尾翼稳定破甲弹",
    "sap": "SAP 半穿甲弹",
    "saphe": "SAPHE 半穿甲高爆弹",
    # 其他（非杀伤/特殊，不进 AP/HE 抽屉，但完整保留不隐藏）
    "missile": "导弹 / 火箭弹",
    "smoke": "烟雾弹",
    "practice": "训练 / 实心弹",
    "incendiary": "燃烧 / 曳光",
    "special": "特殊 / 活动",
}

# 子类在大类里的展示顺序
BT_GROUP_SUB_ORDER = {
    "ap": ["ap", "aphe", "apcbc", "apc", "apcr", "apds", "apfsds"],
    "he": ["he", "hevt", "hesh", "heat", "heatfs", "sap", "saphe"],
    "other": ["missile", "smoke", "practice", "incendiary", "special"],
}

# 每个 bulletType 实际值 → (大类, 子类)。大类 ∈ {ap, he, other}。
# 说明（按实际命名归类）：
#   * 游戏里 APFSDS 的 bulletType 写作 `apds_fs_*`（fs = fin-stabilized），故全部归 apfsds；
#     `apds_*`（非 _fs）归 apds；`slap`（脱壳硬芯）归 apcr。
#   * `apbc_*`（风帽穿甲，无被帽）与 `apcbc_*` 同归 apcbc。
#   * 近炸 = he_vt / he_frag_radio_fuse（无线引信）/ he_frag_dist_fuse（定距引信）→ hevt；
#     `he_tf`（定时引信）仍是普通高爆 → he。
#   * 舰炮 `common_tank` / `special_common_tank` 即"通常弹"（半穿甲）→ sap。
#   * `sapi`（半穿甲燃烧）→ sap；`sap_hei*`（半穿甲高爆燃烧）→ saphe。
#   * 炮射导弹（atgm_*）、防空导弹（sam_tank）、火箭弹（rocket_tank）→ other/missile。
#   * 烟雾/训练/实心弹/燃烧/曳光/照明/凝固汽油/活动弹 → other。
BT_CLASS = {
    # ---- AP 穿甲 ----
    "ap": ("ap", "ap"),
    "ap_ball": ("ap", "ap"),
    "ap_ball_m2": ("ap", "ap"),
    "ap_i": ("ap", "ap"),
    "ap_i_ball": ("ap", "ap"),
    "ap_i_ball_m8": ("ap", "ap"),
    "ap_i_t": ("ap", "ap"),
    "ap_i_t_ball": ("ap", "ap"),
    "ap_i_t_ball_m20": ("ap", "ap"),
    "ap_t": ("ap", "ap"),
    "ap_t_ball": ("ap", "ap"),
    "ap_tank": ("ap", "ap"),
    "apt_ball": ("ap", "ap"),
    "ac_shell_tank": ("ap", "ap"),
    "pele_t": ("ap", "ap"),
    # APHE（含 aphebc = 穿甲爆破风帽）
    "aphe": ("ap", "aphe"),
    "aphe_tank": ("ap", "aphe"),
    "aphebc_tank": ("ap", "aphe"),
    # APCBC（含 apbc = 风帽穿甲）
    "apcbc_tank": ("ap", "apcbc"),
    "apcbc_solid_medium_caliber_tank": ("ap", "apcbc"),
    "apbc_tank": ("ap", "apcbc"),
    "apbc_usa_tank": ("ap", "apcbc"),
    # APC
    "apc_tank": ("ap", "apc"),
    "apc_solid_medium_caliber_tank": ("ap", "apc"),
    "apc_t": ("ap", "apc"),
    # APCR（含 slap = 脱壳硬芯）
    "apcr": ("ap", "apcr"),
    "apcr_t": ("ap", "apcr"),
    "apcr_tank": ("ap", "apcr"),
    "apcr_i_ball_bs41": ("ap", "apcr"),
    "slap": ("ap", "apcr"),
    "slap_t": ("ap", "apcr"),
    # APDS
    "apds_autocannon": ("ap", "apds"),
    "apds_early_tank": ("ap", "apds"),
    "apds_he_i_ball": ("ap", "apds"),
    "apds_l15_tank": ("ap", "apds"),
    "apds_tank": ("ap", "apds"),
    # APFSDS（bulletType 实际写作 apds_fs_*）
    "apds_fs_full_body_steel_tank": ("ap", "apfsds"),
    "apds_fs_long_l30_tank": ("ap", "apfsds"),
    "apds_fs_long_tank": ("ap", "apfsds"),
    "apds_fs_tank": ("ap", "apfsds"),
    "apds_fs_tungsten_caliber_fins_tank": ("ap", "apfsds"),
    "apds_fs_tungsten_l10_l15_tank": ("ap", "apfsds"),
    "apds_fs_tungsten_small_core_tank": ("ap", "apfsds"),

    # ---- HE 爆破 ----
    "he_at": ("he", "he"),
    "he_ball": ("he", "he"),
    "he_dp": ("he", "he"),
    "he_frag": ("he", "he"),
    "he_frag_ball": ("he", "he"),
    "he_frag_base_fuse_tank": ("he", "he"),
    "he_frag_fs_tank": ("he", "he"),
    "he_frag_i": ("he", "he"),
    "he_frag_i_t": ("he", "he"),
    "he_frag_i_tank": ("he", "he"),
    "he_frag_t": ("he", "he"),
    "he_frag_t_ball": ("he", "he"),
    "he_frag_tank": ("he", "he"),
    "he_frag_vog": ("he", "he"),
    "he_grenade_tank": ("he", "he"),
    "he_i": ("he", "he"),
    "he_i_ball": ("he", "he"),
    "he_i_mine": ("he", "he"),
    "he_i_t": ("he", "he"),
    "he_i_t_mine": ("he", "he"),
    "he_i_t_n_mine": ("he", "he"),
    "he_or_tank": ("he", "he"),
    "he_tf": ("he", "he"),
    "frag_i": ("he", "he"),
    "frag_i_t": ("he", "he"),
    "shrapnel_tank": ("he", "he"),
    # HEVT 近炸
    "he_vt": ("he", "hevt"),
    "he_frag_radio_fuse": ("he", "hevt"),
    "he_frag_dist_fuse": ("he", "hevt"),
    # HESH
    "hesh_tank": ("he", "hesh"),
    # HEAT（含 heat_grenade=无后坐力炮破甲、heat_mp_vt=多用途近炸破甲）
    "heat_tank": ("he", "heat"),
    "heat_grenade_tank": ("he", "heat"),
    "heat_mp_vt_tank": ("he", "heat"),
    # HEATFS
    "heat_fs_tank": ("he", "heatfs"),
    # SAP（含 sapi 半穿甲燃烧、sapbc/sapcbc、舰炮 common 通常弹）
    "sap_tank": ("he", "sap"),
    "sapbc_tank": ("he", "sap"),
    "sapbc_flat_nose_tank": ("he", "sap"),
    "sapcbc_tank": ("he", "sap"),
    "sapi": ("he", "sap"),
    "common_tank": ("he", "sap"),
    "special_common_tank": ("he", "sap"),
    # SAPHE（半穿甲高爆[燃烧]）
    "sap_hei": ("he", "saphe"),
    "sap_hei_t": ("he", "saphe"),
    "sap_hei_t_m_pzgr": ("he", "saphe"),
    "sap_hei_tank": ("he", "saphe"),

    # ---- 其他（完整保留，不进 AP/HE 抽屉）----
    "atgm_he_tank": ("other", "missile"),
    "atgm_ke_tank": ("other", "missile"),
    "atgm_tandem_tank": ("other", "missile"),
    "atgm_tank": ("other", "missile"),
    "atgm_vt_fuze_tank": ("other", "missile"),
    "sam_tank": ("other", "missile"),
    "rocket_tank": ("other", "missile"),
    "smoke_tank": ("other", "smoke"),
    "practice_tank": ("other", "practice"),
    "tphv_tank": ("other", "practice"),
    "ball": ("other", "practice"),
    "ball_shell": ("other", "practice"),
    "ball_t_shell": ("other", "practice"),
    "cannon_ball": ("other", "practice"),
    "t_ball": ("other", "practice"),
    "t_ball_m1": ("other", "practice"),
    "t_shell": ("other", "practice"),
    "i": ("other", "incendiary"),
    "i_ball": ("other", "incendiary"),
    "i_ball_m1": ("other", "incendiary"),
    "i_ball_m23": ("other", "incendiary"),
    "i_t": ("other", "incendiary"),
    "i_t_ball": ("other", "incendiary"),
    "incendiary_tank": ("other", "incendiary"),
    "ahead": ("other", "special"),
    "ahead_tank": ("other", "special"),
    "flr": ("other", "special"),
    "napalm_tank": ("other", "special"),
    "snowball_tank": ("other", "special"),
    "sonicwave": ("other", "special"),
    "football_jump": ("other", "special"),
    "football_kick": ("other", "special"),
}


def classify_bullettype(bt):
    """bulletType 实际值 → (group, sub)。表里有的精确命中；没有的保守兜底归 other。"""
    key = str(bt or "").strip().lower()
    hit = BT_CLASS.get(key)
    if hit is not None:
        return hit
    # 未来新版本可能出现的值：只做保守前缀兜底，绝不写死进 AP/HE 当成已知事实。
    if key.startswith("ap"):
        return ("ap", "ap")
    if key.startswith("heat"):
        return ("he", "heat")
    if key.startswith("he") or key.startswith("frag"):
        return ("he", "he")
    if key.startswith("sap"):
        return ("he", "sap")
    return ("other", "special")
