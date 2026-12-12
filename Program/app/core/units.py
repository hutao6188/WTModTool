# -*- coding: utf-8 -*-
"""app/core/units.py —— 载具分类 / 国家 / 单位标签 / 舰船。

由 tools 从 app/core.py 机械拆分（R3a），函数体逐字符未改；
不要手改本文件的 import 关系（见 app/core/__init__.py 的 re-export 顺序）。
"""
import sys, os, re, json, time, threading, traceback, subprocess, gzip, shutil, hashlib, copy, struct, math
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, unquote, parse_qs
from pathlib import Path
from .paths import (UNIT_IMG_DIR, W)
from .text import (_fmt)
from .cache import (_IMG_CACHE)
from .blk import (_ship_blk_flags)

# ---- 全局数值校验：拒绝 NaN/Inf/超大值，防「改坏数据把游戏改崩」
_MAX_NUM = 1e8   # 绝对值上限（超过必然不是真实游戏数据，如装甲 1e20、马力 -1e9）


# P1-8：字段级区间。**只提醒、不拒绝**（超出区间照样写，只回 warn + 前端标黄），
# 避免「合法但夸张」的数值被拦成 bug 报告；NaN/Inf/1e8 仍然硬拒（见下面 chk）。
# 区间来源：本机归档实测分布（1384 坦克 + 3890 载具）× 合理倍率，覆盖高频字段。
FIELD_RANGES = {
    "armorThickness": (0.0, 1500.0, "装甲厚度（mm）"),
    "armorEffectiveThicknessMax": (0.0, 3000.0, "有效厚度上限（mm）"),
    "armorQuality": (0.05, 60.0, "装甲抗穿系数"),
    "armorThicknessMax": (0.0, 3000.0, "厚度上限（mm）"),
    "hp": (1.0, 4000.0, "结构 HP"),
    "mass": (0.01, 60000.0, "质量（kg）"),
    "massEnd": (0.01, 60000.0, "末段质量（kg）"),
    "horsePower": (50.0, 5000.0, "马力"),
    "maxRPM": (300.0, 12000.0, "最高转速（RPM）"),
    "maxSpeed": (10.0, 500.0, "极速（km/h）"),
    "speed": (0.0, 300.0, "速度（m/s）"),
    "elevationSpeed": (0.2, 60.0, "俯仰速度（度/秒）"),
    "azimuthSpeed": (0.2, 180.0, "方向机速度（度/秒）"),
    "reloadTime": (0.2, 180.0, "装填/换弹时间（秒）"),
    "shotFreq": (0.001, 6000.0, "射击频率（发/秒）"),
    "caliber": (0.001, 0.8, "口径（m）"),
    "startSpeed": (0.0, 4000.0, "初速（m/s）"),
    "endSpeed": (5.0, 4000.0, "末速（m/s）"),
    "maxDistance": (10.0, 80000.0, "最大距离（m）"),
    "bullets": (1.0, 8000.0, "弹药数"),
    "ammoCount": (1.0, 8000.0, "备弹数"),
    "maxCount": (1.0, 400.0, "备弹组上限"),
    "force": (0.0, 400000.0, "推力（N）"),
    "explosiveMass": (0.0, 2000.0, "装药质量（kg TNT 当量）"),
    "timeFire": (0.0, 120.0, "动力段时长（秒）"),
    "dragCx": (0.0, 5.0, "阻力系数（0 表示无阻力）"),
    "CxK": (0.0, 50.0, "阻力系数 K"),
    "armorPenetration": (0.0, 1500.0, "穿深（mm）"),
}


def _validate_change(ch):
    """遍历一批改动里的所有数值字段：NaN/Inf/异常大值**硬拒**；字段级区间越界**只收 warn**。

    返回 warnings 列表（每条是给玩家看的一句话）。"""
    import math
    warns = []
    warn_fields = []

    def _warn(field, val, where):
        # 钢针字段有专用硬校验（_kind_dart_pen：范围 + L/D 组合），不走通用软提醒；
        # 否则会被通用 "speed 0~300" 之类的粗糙区间误报（钢针初速 1385~1980 m/s）。
        if str(ch.get("kind") or "") == "dart_pen":
            return
        spec = FIELD_RANGES.get(str(field))
        if not spec:
            return
        lo, hi, label = spec
        try:
            fv = float(val)
        except Exception:
            return
        if fv < lo or fv > hi:
            warns.append("%s 超出常见范围 %s~%s（当前 %s）——已写入，如游戏内异常请核对"
                         % (label, _fmt(lo), _fmt(hi), _fmt(fv)))
            if str(field) not in warn_fields:
                warn_fields.append(str(field))

    def chk(v, where):
        # 前端 collectChanges() 提交的数值大多是「字符串」（input.value），必须先按数字解析再校验，
        # 否则 "1e20" / "-5" 这类字符串会直接绕过校验进内存树。
        if isinstance(v, bool):
            return
        if isinstance(v, str):
            s = v.strip()
            if not s:
                return
            try:
                fv = float(s)
            except Exception:
                return          # 非数字字符串（blk 路径、布尔字面量等），跳过
            if math.isnan(fv) or math.isinf(fv):
                raise ValueError(f"{where} 不是有效数值（NaN/Inf）")
            if abs(fv) > _MAX_NUM:
                raise ValueError(f"{where} 数值过大（{v}），已拒绝写入，避免改崩游戏")
            _warn(where.rsplit(".", 1)[-1].split("[")[0], fv, where)
            return
        if not isinstance(v, (int, float)):
            return
        if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
            raise ValueError(f"{where} 不是有效数值（NaN/Inf）")
        if abs(v) > _MAX_NUM:
            raise ValueError(f"{where} 数值过大（{v}），已拒绝写入，避免改崩游戏")
        _warn(where.rsplit(".", 1)[-1].split("[")[0], v, where)
    for k, v in ch.items():
        if k in ("unit", "kind", "tag"):
            continue
        if isinstance(v, (list, tuple)):
            for i, x in enumerate(v):
                if isinstance(x, dict):
                    for kk, xv in x.items(): chk(xv, f"{k}[{i}].{kk}")
                else:
                    chk(x, f"{k}[{i}]")
        elif isinstance(v, dict):
            for kk, xv in v.items():
                if isinstance(xv, (list, tuple)):
                    for i, x2 in enumerate(xv): chk(x2, f"{k}.{kk}[{i}]")
                else:
                    chk(xv, f"{k}.{kk}")
        else:
            chk(v, k)
    return warns, warn_fields


def find_unit_image(uid):
    global _IMG_CACHE
    if _IMG_CACHE is None:
        _IMG_CACHE = {q.name.lower(): q for q in UNIT_IMG_DIR.glob("*.png")}
    key = uid.lower() + ".png"
    if key in _IMG_CACHE:
        return _IMG_CACHE[key]
    target = uid.lower().replace("_", "")
    for name, path in _IMG_CACHE.items():
        if target in name.replace("_", ""):
            return path
    return None


# ---------------------------------------------------------------- 跨国复制（改国籍）
# 载具类型 → 科技树分支
BRANCH_BY_CLASS = {
    "exp_fighter": "aviation", "exp_bomber": "aviation", "exp_assault": "aviation",
    "exp_hydroplane": "aviation", "exp_stormovik": "aviation",
    "exp_tank": "army", "exp_tank_destroyer": "army", "exp_heavy_tank": "army",
    "exp_SPAA": "army", "exp_SPG": "army",
    "exp_helicopter": "helicopters",
    "exp_cruiser": "ships", "exp_destroyer": "ships", "exp_battlecruiser": "ships",
    "exp_battleship": "ships", "exp_light_cruiser": "ships", "exp_heavy_cruiser": "ships",
    "exp_torpedo_boat": "boats", "exp_gun_boat": "boats", "exp_submarine": "boats",
}


COUNTRY = (("germ_", "德国"), ("ussr_", "苏联"), ("us_", "美国"), ("uk_", "英国"),
           ("jp_", "日本"), ("cn_", "中国"), ("it_", "意大利"), ("fr_", "法国"),
           ("sw_", "瑞典"), ("il_", "以色列"),
           # 舰船海军前缀（实测 uss_/ijn_/hms_/ital_ 出现在舰船 ID 里，见分析报告）
           ("uss_", "美国"), ("ijn_", "日本"), ("hms_", "英国"), ("ital_", "意大利"))


# 无歧义海军前缀，优先于 catalog（catalog 里部分舰船国别写错，如 ijn_cv_hiryu → country_germany）
NAVY_PREFIX = (("uss_", "美国"), ("ijn_", "日本"), ("hms_", "英国"), ("ital_", "意大利"))


# ------------------------------------------------------------------ 弹药国别（全局弹药管理视图）
# 弹药文件名前缀 → 国别。实测 aces gamedata/weapons/{bombguns,rocketguns,torpedoes}/*.blk：
#   us_=美国 / de_=德国 / su_=苏联（火箭炸弹几乎全用 su_，不是 ussr_）/ uk_=英国 / jp_=日本 /
#   cn_=中国 / it_=意大利 / fr_=法国 / sw_·swd_·sws_=瑞典 / il_·is_=以色列。
# 只映射无歧义的主流前缀，其余归「其他国家」（不瞎编）。
AMMO_COUNTRY_PREFIX = (
    ("de", "德国"), ("germ", "德国"),
    ("su", "苏联"), ("ussr", "苏联"),
    ("us", "美国"),
    ("uk", "英国"),
    ("jp", "日本"),
    ("cn", "中国"),
    ("it", "意大利"),
    ("fr", "法国"),
    ("sw", "瑞典"), ("swd", "瑞典"), ("sws", "瑞典"),
    ("il", "以色列"), ("is", "以色列"),
)


AMMO_COUNTRY_RE = re.compile(r"^([a-z]{2,4})_")


# wpcost weapons 键 → 弹药 stem：rocketguns_/bombguns_/torpedoes_ 前缀 + 文件名
AMMO_USER_RE = re.compile(r"^(rocketguns|bombguns|torpedoes)_(.+)$")


def wpcost_weapon_key(blk_rel):
    """武器 blk 相对路径 → wpcost weapons 里的键名。

    与客户端 getWpcostWeaponNameFromBlkPath 完全一致：整段路径小写、去掉 .blk，
    取「倒数第二段目录名 + '_' + 文件名」。游戏凭这个约定把 wpcost 条目和 aces 的
    Weapon.blk 对应起来，写错 = 这件弹药在游戏里「没有定义」（挂载不生效）。
    例：gamedata/weapons/rocketguns/us_aim7e2.blk → rocketguns_us_aim7e2
    """
    low = str(blk_rel or "").lower()
    if low.endswith(".blk"):
        low = low[:-4]
    parts = low.split("/")
    return f"{parts[-2]}_{parts[-1]}" if len(parts) > 1 else parts[0]


def ammo_country(stem):
    """弹药文件名（不带目录/.blk）→ 国别。前缀形如 us_xxx / swd_xxx；或 bomb_<cc>_xxx
    （实测 bomb_de_375mm_erika / bomb_it_bas / bomb_uk_hedgehog 把国别嵌在 bomb_ 后）。

    特例：中国的霹雳系列（PL）在游戏数据里一部分用 cn_ 前缀、一部分被误用 su_ 前缀
    （su_pl2 / su_pl5b / su_pl5c / su_pl5e2 / su_pl7 / su_pl8 / su_pl9），
    但它们都是中国「霹雳」导弹，这里强制归中国。"""
    low = str(stem or "").lower()
    # 霹雳（PL）系列一律中国：cn_pl* 与误用 su_pl* 前缀的都要归中国
    if re.match(r"^(cn|su)_pl", low):
        return "中国"
    m = AMMO_COUNTRY_RE.match(low)
    if m:
        cc = m.group(1)
        for pre, cn in AMMO_COUNTRY_PREFIX:
            if cc == pre:
                return cn
    m = re.match(r"^bomb_([a-z]{2,4})_", low)
    if m:
        for pre, cn in AMMO_COUNTRY_PREFIX:
            if m.group(1) == pre:
                return cn
    return "其他国家"


TYPE_CN = {
    "typeLightTank": "轻型坦克", "typeMediumTank": "中型坦克", "typeHeavyTank": "重型坦克",
    "typeTankDestroyer": "坦克歼击车", "typeSPAA": "自行防空炮", "typeSPG": "自行火炮",
    "typeFloatingTank": "轻型坦克", "typeLightTank_special": "轻型坦克",
    "typeFighter": "战斗机", "typeBomber": "轰炸机", "typeAttack": "攻击机",
    "typeAssault": "重型攻击机", "typeStormovik": "攻击机", "typeHydroplane": "水上飞机",
    "typeTransport": "运输机", "typeHelicopter": "直升机", "typeBoat": "快艇",
    "typeBattleship": "战列舰", "typeCruiser": "巡洋舰", "typeDestroyer": "驱逐舰",
    "typeTorpedoBoat": "鱼雷艇", "typeSubmarine": "潜艇", "typeGunBoat": "炮艇",
    "typeFrigate": "护卫舰", "typeBarge": "驳船", "typeHeavyBoat": "重型快艇",
    # 实测舰船 blk type 字段还出现了下面这些（见分析报告）
    "typeShip": "舰船", "typeTorpedoGunBoat": "鱼雷炮艇", "typeSubmarineChaser": "猎潜艇",
    "typeMinelayer": "布雷舰", "typeNavalFerryBarge": "登陆驳船",
}


KIND_CN = {"tank": "陆战", "air": "空战", "ship": "海军", "human": "飞行员"}


COUNTRY_ORDER = ["德国", "苏联", "美国", "英国", "日本", "中国", "意大利", "法国",
                 "瑞典", "以色列", "其他国家"]


# unit-catalog.json 的 shopGroup → 科技树分支顺序（空战 → 直升机 → 陆战 → 海军远洋 → 海军绿水 → 其它）。
SHOP_GROUP_ORDER = {"aviation": 0, "helicopters": 1, "army": 2, "ships": 3, "boats": 4, "": 9}


# unit-catalog.json 权威国别（覆盖 3471 台可玩载具，含全部飞机/直升机/舰船/坦克）。
# country_britain 与 country_uk 是同一个英国的两种写法（实测都出现）。
COUNTRY_CN = {
    "country_usa": "美国", "country_germany": "德国", "country_ussr": "苏联",
    "country_britain": "英国", "country_uk": "英国", "country_japan": "日本",
    "country_france": "法国", "country_italy": "意大利", "country_china": "中国",
    "country_sweden": "瑞典", "country_israel": "以色列",
}


# 游戏 shop.blk 里真实存在的 10 个国家（country_uk 只是 COUNTRY_CN 里的别名，不是真国家）。
REAL_COUNTRIES = (
    "country_usa", "country_germany", "country_ussr", "country_britain",
    "country_japan", "country_china", "country_italy", "country_france",
    "country_sweden", "country_israel",
)


# 工具单位索引里的 country 是中文 → country_xxx（country_uk 是别名，排除）。
COUNTRY_IDS = {cn: cid for cid, cn in COUNTRY_CN.items() if cid != "country_uk"}


# ---------------------------------------------------------------- 隐藏载具（无 shopGroup）
# 过滤规则（用户指定）：id 含这些片段 / 这些前缀的不要。
HIDDEN_BAD_SUB = ("_ai", "_test", "skeleton", "_tutorial", "at_gun", "metaparts")


HIDDEN_BAD_PRE = ("1x_", "2x_", "3x_", "4x_")


# 466 台隐藏单位里混着大量「不是载具」的场景道具（残骸/浮标/渔船/火车车厢/假目标…），
# 默认不放进高级栏（可以用 includeProps=true 关掉这层过滤）。
HIDDEN_PROP_KW = ("debris", "buoy", "fishboat", "cargo_ship", "railway", "destroyed",
                  "dummy", "shooting_range", "giftbox", "float_barrel", "barge",
                  "landing_craft", "tram", "locomotive", "wagon", "boom", "_wreck",
                  "space_rocket", "launcher_vertical", "leichter_ladungstrager")


# ---------------------------------------------------------------- 同名占位单位
# `nt_*`（核雷霆活动机）与 `ucav_*`（无人机 / 各国连杀变体）是**真实单位**，
# 但它们的显示名与正式单位完全一样：索引里会并排出现两个 "A-10A"
# （a_10a_early / nt_a_10a_early），玩家几乎一定点错。
# 处理：保留全部单位（不丢可编辑对象），只给同国别同类型的"非首选"那条加 (unit_id)。
PLACEHOLDER_PREFIXES = ("nt_", "ucav_")


# 视觉残骸/装饰物：不是可编辑载具，出现在列表里点开必然 404（玩家反馈「点开就报错」）。
# debris_preset_*（沉船残骸）、ships_debris_*、fishboat*（渔船装饰）、buoy*（浮标）、giftbox（礼盒）。
# 场景道具前缀（2.62 起 unit 目录里混进了铁路车厢/有轨电车/AI 岸基发射车/运输卡车）：
# 它们也在 gamedata/units/tankmodels/，但没有 shop 条目、没有 wpcost，被当成「载具」列出来
# 玩家点开只有一堆结构件、没有武器。这里按前缀先滤掉一批（P0-5）。
JUNK_UNIT_PREFIXES = ("debris_preset_", "ships_debris_", "fishboat", "buoy", "mooring_buoy",
                      "giftbox", "germ_railway_", "ussr_railway_", "ussr_ural_")


# 不带国家前缀的道具命名（us_ai_coastal_asm_* / ussr_ai_tbm_* 等）→ 用「包含」判定。
# railway / freight_car 也走包含：除了 germ_/ussr_ 前缀，还有 us_railway_*、
# railway_covered_bcna / railway_wam_4_locomotive（无国家前缀）、ussr_freight_car_1926_a。
# 这 34 台全是 exp_zero 的铁路车辆/车厢（数据见 work/_devprobe/p0_scan.log），
# 唯独 germ_panzerzug_* 不在此列（装甲列车，有乘员+75mm 炮+改装，按隐藏载具保留）。
JUNK_UNIT_SUBSTR = ("_ai_coastal_asm_", "_ai_tbm_", "railway", "freight_car")


def is_placeholder_unit(uid):
    return str(uid or "").lower().startswith(PLACEHOLDER_PREFIXES)


def is_junk_unit(uid):
    low = str(uid or "").lower()
    return low.startswith(JUNK_UNIT_PREFIXES) or any(s in low for s in JUNK_UNIT_SUBSTR)


def _disambiguate_unit_names(units):
    """同名条目去重：同一国家 + 同一类型的显示名重复时，给非首选条目加 (unit_id)。

    首选（不加后缀）= 不带占位前缀 → 有科技树分组 → id 最短的那条（通常就是正式单位）。
    返回改名的条目描述列表（供日志/自测）。
    """
    groups = {}
    for u in units:
        groups.setdefault((u.get("country") or "", u.get("kind") or "",
                           u.get("name") or ""), []).append(u)
    renamed = []
    for key, group in groups.items():
        if len(group) < 2:
            continue
        group.sort(key=lambda u: (
            is_placeholder_unit(u.get("id")),
            0 if u.get("shopGroup") else 1,
            len(str(u.get("id") or "")), str(u.get("id") or "")))
        for u in group[1:]:
            old = u["name"]
            u["name"] = "%s (%s)" % (old, u["id"])
            renamed.append("%s → %s" % (old, u["name"]))
    return renamed


# unit-catalog.json 的 class 字段 → 中文（舰船/飞机兜底用；坦克仍用 blk type 更细）。
EXP_CLASS_CN = {
    "exp_fighter": "战斗机", "exp_bomber": "轰炸机", "exp_assault": "攻击机",
    "exp_helicopter": "直升机", "exp_tank": "坦克", "exp_heavy_tank": "重型坦克",
    "exp_tank_destroyer": "坦克歼击车", "exp_SPAA": "自行防空炮",
    "exp_cruiser": "巡洋舰", "exp_destroyer": "驱逐舰", "exp_torpedo_boat": "鱼雷艇",
    "exp_gun_boat": "炮艇", "exp_submarine_chaser": "猎潜艇", "exp_torpedo_gun_boat": "鱼雷炮艇",
    "exp_naval_ferry_barge": "登陆驳船", "exp_human": "乘员",
}


# 舰船 ID 关键字 → (中文类别, 水域)。顺序即优先级。
# 大舰（远洋）：战列舰/航母/巡洋舰/驱逐舰/护卫舰。catalog 把战列舰也归 exp_cruiser，
# 所以用 ID 里的 battleship/_bb_ 细分出「战列舰」。
SHIP_OCEAN_KW = (
    ("battleship", "战列舰"), ("_bb_", "战列舰"),
    ("aircraftcarrier", "航空母舰"), ("_cv_", "航空母舰"), ("_cvl_", "轻型航空母舰"),
    ("cruiser", "巡洋舰"), ("_ca_", "巡洋舰"), ("_cl_", "巡洋舰"),
    ("leander", "巡洋舰"), ("brooklyn", "巡洋舰"),
    ("destroyer", "驱逐舰"), ("_dd_", "驱逐舰"),
    ("frigate", "护卫舰"),
)


# 小艇（绿水）：鱼雷艇/炮艇/巡逻艇/猎潜艇/扫雷舰/登陆艇/布雷舰/潜艇/快艇。
SHIP_COASTAL_KW = (
    ("torpedo_gun_boat", "鱼雷炮艇"), ("torpedo_boat", "鱼雷艇"),
    ("gun_boat", "炮艇"), ("submarine_chaser", "猎潜艇"),
    ("minelayer", "布雷舰"), ("minesweeper", "扫雷舰"),
    ("patrol", "巡逻艇"), ("submarine", "潜艇"), ("_sub_", "潜艇"),
    ("_pt_", "鱼雷艇"), ("_tb_", "鱼雷艇"), ("mtb", "鱼雷艇"), ("mpk", "猎潜艇"),
    ("lcvp", "登陆艇"), ("lst", "登陆舰"), ("landing", "登陆艇"),
    ("hydrofoil", "快艇"), ("brander", "火攻船"),
)


_CATALOG = None


def _load_catalog():
    """懒加载 data/unit-catalog.json → {id_lower: {country, class, rankType, shopGroup}}。"""
    global _CATALOG
    if _CATALOG is None:
        try:
            uc = json.loads((W.GAME / "data/unit-catalog.json")
                            .read_text(encoding="utf-8-sig"))
            _CATALOG = {str(k).lower(): v for k, v in (uc.get("units") or {}).items()
                        if isinstance(v, dict)}
        except Exception:
            _CATALOG = {}
    return _CATALOG


def country_of(uid):
    """载具国别：无歧义海军前缀优先（catalog 部分舰船国别写错），其次 unit-catalog 权威国别，
    再其次 ID 前缀（坦克/舰船），再其次其他国家。"""
    low = uid.lower()
    # 无歧义海军前缀（USS/IJN/HMS/Ital）优先于 catalog——catalog 里 ijn_cv_hiryu 被错写成 country_germany
    for pre, cn in NAVY_PREFIX:
        if low.startswith(pre):
            return cn
    cat = _load_catalog().get(low)
    if cat:
        cn = COUNTRY_CN.get(str(cat.get("country")))
        if cn:
            return cn
    for pre, cn in COUNTRY:
        if low.startswith(pre):
            return cn
    return "其他国家"


def cls_of_type(ty):
    ty = str(ty or "")
    if ty in TYPE_CN:
        return TYPE_CN[ty]
    return ty[4:] if ty.startswith("type") else "其他"


# ---------------------------------------------------------------- 图鉴数据 unittags（P0-1 / P0-2）
# char/config/unittags.blk：每台一张卡（2.61 就有，3604 条；以前工具完全没用过）
#   "f_35a" { "type":t="aircraft"  "hangar_place":t="aircraft"
#             "operatorCountry":t="country_usa_modern"  "releaseDate":t="2026-12-15 00:00:00"
#             "tags" { country_usa air type_fighter type_jet_fighter … }
#             "Shop" { maxSpeed / climbSpeed / turnTime … } }
# 价值：**新载具还没进 catalog 时，这里照样有类别标签和发布日**，用来
#   1) 补舰船类别（P0-2：PCE-842 / Mark VI / Marder / TK-1003 都不在 catalog、id 也没关键词）
#   2) 补国别（文件名前缀和 catalog 都查不到时，用 operatorCountry / country_* 标签）
#   3) 标「新载具」（releaseDate 距今 ≤ NEW_UNIT_DAYS 天，含未来日期）
# 顺序 = 优先级：先具体船型，最后才是泛化的 type_boat。
UNITTAG_TYPE_CN = (
    ("type_submarine", "潜艇", "ship"),
    ("type_submarine_chaser", "猎潜艇", "boat"),
    ("type_aircraft_carrier", "航空母舰", "ship"),
    ("type_battleship", "战列舰", "ship"),
    ("type_battlecruiser", "战列巡洋舰", "ship"),
    ("type_heavy_cruiser", "重巡洋舰", "ship"),
    ("type_light_cruiser", "轻巡洋舰", "ship"),
    ("type_cruiser", "巡洋舰", "ship"),
    ("type_destroyer", "驱逐舰", "ship"),
    ("type_frigate", "护卫舰", "ship"),
    ("type_torpedo_gun_boat", "鱼雷炮艇", "boat"),
    ("type_torpedo_boat", "鱼雷艇", "boat"),
    ("type_gun_boat", "炮艇", "boat"),
    ("type_minesweeper", "扫雷舰", "boat"),
    ("type_minelayer", "布雷舰", "boat"),
    ("type_landing_craft", "登陆艇", "boat"),
    ("type_heavy_boat", "重型快艇", "boat"),
    ("type_boat", "快艇", "boat"),
)


NEW_UNIT_DAYS = 60            # 发布日在此天数内（含未来）→ 列表里标「新」


def _unittag_classify(utt):
    """unittags 一条 → (中文类别, 水域) 或 None。只给 ship_classify 兜底用。"""
    if not isinstance(utt, dict):
        return None
    low = {str(t).lower() for t in (utt.get("tags") or ())}
    for tag, cn, water in UNITTAG_TYPE_CN:
        if tag in low:
            return cn, water
    return None


def _unittag_country(utt):
    """unittags 一条 → 中文国别 或 None（operatorCountry 优先，其次 country_* 标签）。"""
    if not isinstance(utt, dict):
        return None
    cands = [utt.get("operator") or ""] + list(utt.get("tags") or ())
    for raw in cands:
        low = str(raw or "").lower()
        if not low:
            continue
        for cid, cn in COUNTRY_CN.items():
            if low == cid or low.startswith(cid + "_"):
                return cn
    return None


def _unittag_ts(s):
    try:
        return time.mktime(time.strptime(str(s or "")[:19], "%Y-%m-%d %H:%M:%S"))
    except Exception:
        return None


def _is_new_unit(utt):
    """发布日在最近 NEW_UNIT_DAYS 天内（含未来日期，dev 会提前放数据）→ 标「新」。"""
    ts = _unittag_ts((utt or {}).get("releaseDate"))
    if ts is None:
        return False
    return ts >= time.time() - NEW_UNIT_DAYS * 86400


# ---------------------------------------------------------------- 潜艇判定（P0-1）
# 权威标记在 unit blk 里：`subclass=warShip` + `type=typeSubmarine` / `isSubmarine=true`
# （实测 germ_sub_type_7 / germ_sub_type_21 / us_sub_tang 全有）。
# **不能只看 catalog**：catalog 把 germ_sub_type_7 的 class 写成 exp_destroyer，旧逻辑
# 「先查 catalog → EXP_CLASS_CN[exp_destroyer]」把整条潜艇线判成「驱逐舰」。
# **也不能只看 ID**：us_*_sub_chaser（猎潜艇）这类 id 含 sub 但不是潜艇。
# 性能：给 700+ 艘船每台解一次 blk 会让开机的载具索引多花十几秒（Package 归档锁 ~16ms/次），
# 所以先用 ID 里的 "sub" 收窄候选（WT 现有潜艇 id 都含 sub），再读 blk 复核；
# blk 读不到时退回 ID 判定（不比旧逻辑差）。
SUB_ID_HINTS = ("sub",)


def unit_is_submarine(unit, aces=None):
    """该舰是不是潜艇 → True / False / None（None=没证据，交回原 catalog/关键字逻辑）。

    结果缓存在「归档句柄」上（`aces._sub_flags`）：装机/回滚后 Package 重开，缓存自然失效，
    不会把旧容器的结论留在内存里。
    """
    low = str(unit or "").lower()
    if not low or not any(h in low for h in SUB_ID_HINTS):
        return None
    cache = getattr(aces, "_sub_flags", None)
    if isinstance(cache, dict) and low in cache:
        return cache[low]
    ty, issub = _ship_blk_flags(aces, low)
    if ty is not None:
        verdict = ty == "typesubmarine" or bool(issub)
    else:
        verdict = "sub" in low      # blk 读不到：ID 兜底
    if aces is not None and not isinstance(cache, dict):
        try:
            aces._sub_flags = cache = {}
        except Exception:
            cache = None
    if isinstance(cache, dict):
        cache[low] = verdict
    return verdict


def ship_classify(uid, cat=None, aces=None, unittags=None):
    """舰船 → (中文类别, 水域)。水域：远洋/绿水/None（道具无水域）。

    catalog 的 rankType（Ship/Boat）是权威水域；老格式舰（不在 catalog）靠 ID 关键字。
    **潜艇单独判**（unit_is_submarine：blk 的 type=typeSubmarine / isSubmarine=true 优先），
    因为 catalog 的 class 对潜艇是错的（exp_destroyer）；水域沿用原逻辑，不动树位置。
    **最后兜底走 unittags 的类别标签**（2.62：PCE-842 / Mark VI / Marder / TK-1003 这类新舰
    不在 catalog、id 也没有 gun_boat/destroyer 关键词，以前一律显示「其他」）。
    """
    low = uid.lower()
    if cat is None:
        cat = _load_catalog().get(low)
    is_sub = unit_is_submarine(uid, aces)
    if cat:
        rt = str(cat.get("rankType"))
        if rt == "Ship":
            if is_sub:
                return "潜艇", "远洋"
            for kw, cn in SHIP_OCEAN_KW:
                if kw in low:
                    return cn, "远洋"
            return EXP_CLASS_CN.get(str(cat.get("class")), "舰船"), "远洋"
        if rt == "Boat":
            if is_sub:
                return "潜艇", "绿水"
            for kw, cn in SHIP_COASTAL_KW:
                if kw in low:
                    return cn, "绿水"
            return EXP_CLASS_CN.get(str(cat.get("class")), "快艇"), "绿水"
    # 不在 catalog（老格式舰 / 道具）：ID 关键字
    for kw, cn in SHIP_OCEAN_KW:
        if kw in low:
            return ("潜艇" if is_sub else cn), "远洋"
    for kw, cn in SHIP_COASTAL_KW:
        if kw in low:
            return ("潜艇" if is_sub else cn), "绿水"
    # 兜底：unittags 的类别标签（新舰）
    hit = _unittag_classify(unittags)
    if hit:
        return hit
    if is_sub:
        return "潜艇", None
    return "其他", None


def _air_section(name):
    """飞机材质组分到页签分区：armor（装甲/防护）/ skin（蒙皮/结构）/ other。"""
    n = str(name).lower()
    if n.startswith(("armor", "steel", "glass", "protected", "kevlar", "boron",
                     "graphite", "ceramic", "composite", "titan", "aramid", "alum")):
        return "armor"
    if n.startswith(("dural", "c_dural", "c_wood", "c_percal", "wood", "percal")):
        return "skin"
    return "other"
