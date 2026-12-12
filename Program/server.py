"""WT 改模工具 —— 本地网页版服务端（端口 8850）。

启动（独立进程，不要占用终端）：
  Start-Process "<游戏目录>\\runtime\\python\\python.exe" -ArgumentList '"<工具目录>\\server.py"' -WindowStyle Hidden
然后浏览器打开 http://127.0.0.1:8850

设计要点
--------
* **启动秒开**：只打开三个 vromfs 容器（aces / char / lang），不整包解包。
  读某个成员时直接从归档里解压该成员 → 解码 blk → 进缓存（LRU）。
* **编辑只进内存**：所有改动挂在 `Package.edited` 上，点“安装”才整包解包、
  覆盖成员、重打包、digest 自检、备份、双写、改清单、跑七项完整性。
* **独立工作目录**：`<工具目录>\\.wttool-<tag>-<pid>-<时间戳>`，
  绝不用游戏的 `work/_bigmod`（别的脚本会把它删掉 → build 中途 FileNotFoundError）。
* **血泪规则**见 wtlib.py 顶部注释（原地改叶子 / deepcopy 新块 / bullet 是列表 …）。
"""
import sys, os, re, json, time, threading, traceback, subprocess, gzip, shutil, hashlib, copy, struct, math
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, unquote, parse_qs
from pathlib import Path

# ---------------------------------------------------------------- 日志编码兜底（必须在任何 print 之前）
# 载具名里可能出现 GBK 编不出来的字符（例如 ▀ U+2580、假名、西里尔…）。
# 只要 stdout 不是真控制台而是**管道/文件**（隐藏窗口重定向、cmd `> log`、Git Bash 管道、任务计划），
# print 就会抛 UnicodeEncodeError；而 boot 是在后台线程里跑的 → 线程直接终止 → ready 永远 false。
# 这里把两个标准流都改成 UTF-8 + replace：编不出来的字符变 ?，绝不再抛异常。
for _stream_name in ("stdout", "stderr"):
    _stream = getattr(sys, _stream_name, None)
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass                                  # 某些宿主（pythonw / 自定义重定向对象）没有 reconfigure

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
# [split_backend] 阶段 A：app.core 导入（自动生成，勿手改）
from app.core import (
    AIR_DOCS, AMMO_USER_RE, API_DEBUG, AV, BC, BOMB_FLAG_CN, BOMB_FLAG_ORDER, BRANCH_BY_CLASS,
    Bool, CACHE_VER, CATALOG_FILE, COUNTRY_CN, COUNTRY_IDS, COUNTRY_MANIFEST, COUNTRY_ORDER,
    CROSS_MANIFEST, DEV, ELECTRONICS, ELECTRONICS_NOTE, ERRLOG, EXP_CLASS_CN, FIELD_DOCS, Float,
    HIDDEN_BAD_PRE, HIDDEN_BAD_SUB, HIDDEN_PROP_KW, INTEG, ITEM_VER, Int, LO_DENSITY_STANDARD,
    LO_D_MAX_MM, LO_D_MIN_MM, LO_LD_MAX, LO_LD_MIN, LO_LIMITS, LO_MATERIAL_CN,
    LO_MATERIAL_DENSITY, LO_SPEED_MAX, LO_SPEED_MIN, LO_WL_MAX, LO_WL_MIN, MEMBER_VER, MESH,
    MSG, N, Name, PORT, PRESET_IMAGE, REAL_COUNTRIES, ROOT, SHOP_GROUP_ORDER, SYNC, TOOL_DIR,
    UP, W, _ACES_ACL_MARK, _DEVICE_WPCOST_KEY, _DYN_BR_MARK, _ELEC_KEYS, _FAVICON_SVG,
    _GRP_NAMES_CACHE, _LEGACY_MOD_ALIASES, _MISS, _PRESET_STRIP, _SYNC_BG, _UPDATER_IMPORT_ERR,
    _aces_readable, _acl_readable, _air_section, _ammo_key_from_blk, _archive_fp,
    _archive_readable, _backup_once, _bomb_category, _bomb_class, _bring_window_to_front,
    _cache_drop, _cache_load, _cache_load_any, _cache_save, _catalog_br, _catalog_invalidate,
    _catalog_original, _cls_from_catalog, _collect_field_options, _common_prefix_len,
    _compile_check, _disambiguate_unit_names, _game_exe_path, _game_running_pid,
    _gun_shell_records, _is_edited, _is_new_unit, _load_catalog, _log_ja, _log_lang,
    _mp_scan_field_options, _normalize_ammo_mod_entry, _normalize_elec_entry, _p_field,
    _p_file_delta, _p_leaves, _p_plain, _p_public_row, _p_rid, _p_same, _parse_guns_parallel,
    _patch_mechanics_key, _patch_rebuild_aces_acl, _patch_validate_loadout, _pool_map,
    _preset_ammo_masks, _preset_base_mask, _preset_blk_dir, _preset_default_group,
    _preset_empty_tree, _preset_entries, _preset_entry_by_name, _preset_is_group,
    _preset_mask_of, _preset_new_sum_weapons, _preset_new_weapon, _preset_slot_valid,
    _preset_validate_name, _preset_weapon_match, _preset_weapon_template, _preset_weapons,
    _read_text_file, _stat_sig, _try_fix_acl, _unittag_country, _unpatch_mechanics_key,
    _unpatch_rebuild_aces_acl, _unpatch_validate_loadout, _validate_change, _variants_sig,
    _wpcost_unit_node, _write_bytes_atomic, _write_catalog_br, _write_catalog_copy,
    _write_store_pack, _write_text_atomic, _write_wpcost_br, ammo_country, api_error_payload,
    check_game_running, cls_of_type, country_of, find_unit_image, gameloc, is_junk_unit,
    is_placeholder_unit, lo_penetration, note, read_error_log_tail, repair_acl_files,
    ship_classify, wpcost_weapon_key,
)
from app.store.misc import MiscMixin  # [split_backend] mixin（阶段 C）
from app.store.pending import PendingMixin  # [split_backend] mixin（阶段 C）
from app.store.install import InstallMixin  # [split_backend] mixin（阶段 C）
from app.store.save import SaveMixin  # [split_backend] mixin（阶段 C）
from app.store.catalog import CatalogMixin  # [split_backend] mixin（阶段 C）
from app.store.paths import PathsMixin  # [split_backend] mixin（阶段 C）
from app.store.effects import EffectsMixin  # [split_backend] mixin（阶段 C）
from app.store.links import LinksMixin  # [split_backend] mixin（阶段 C）
import app.kinds  # [split_backend] 触发 kind 注册（显式 import 在 app/kinds/__init__.py）
from app.registry import GROUPS, KINDS  # [split_backend] 迁移期：分发与联动组派生
# [split_backend] 兼容导出：保持 server.<名字> 可用（selftest 依赖，只增不减）
from app.core import (
    AMMO_COUNTRY_PREFIX, AMMO_COUNTRY_RE, BRM_MAX, BRM_MIN, BRM_MODES, BRM_SUBS, BR_WPC_FIELDS,
    CACHE_DIR, COUNTRY, ERRLOG_MAX, FIELD_RANGES, GAME_EXE_CANDIDATES, GAME_PROC_NAMES,
    JUNK_UNIT_PREFIXES, JUNK_UNIT_SUBSTR, KIND_CN, LOGGER, LOG_DIR, LOG_FILE, LO_C, LO_K,
    LO_MAX_WORKING_LENGTH, MESH_CACHE_LIMIT, NAVY_PREFIX, NEW_UNIT_DAYS, PLACEHOLDER_PREFIXES,
    PRESET_BLK_PREFIX, SHIP_COASTAL_KW, SHIP_OCEAN_KW, SUB_ID_HINTS, Str, TYPE_CN,
    UNITTAG_TYPE_CN, UNIT_IMG_DIR, _ACES_ACL_FUNC, _CATALOG, _CATALOG_ORIG, _DYN_BR_BLOCK,
    _GAME_EXE_NAMES, _I18N_CACHE, _IMG_CACHE, _MAX_NUM, _PRESET_EMPTY_REL, _PRESET_NAME_RE,
    _SERVER_SIG, _SyncState, _WORKER_PKG, _acl_run, _bomb_node, _br_to_economic_rank, _err_id,
    _fmt, _i18n_tables, _in_bg_sync, _mp_parse_guns, _mp_worker_init, _parse_guns_serial,
    _pick_port, _preset_groups, _preset_sum_weapons_template, _proc_pid_by_name, _read_members,
    _server_code_sig, _ship_blk_flags, _unittag_classify, _unittag_ts, _wm_ja, _wm_lang,
    check_other_python, log_exception, unit_is_submarine,
)
from app import runtime  # [split_backend] 运行期单例占位
import app.core as _app_core  # [split_backend] 条件导出的兜底来源
# [split_backend] 兼容导出：保持 server.<名字> 可用（selftest 依赖，只增不减）：只在成功分支绑定的名字，有则导出
for _compat_name in ('RotatingFileHandler', '_UPDATER_IMPORT_ERR', '_gl', '_import_err', '_is_gamenotfound', '_lh', '_msg', '_tb', '_up_err', 'logging'):
    try:
        globals()[_compat_name] = getattr(_app_core, _compat_name)
    except AttributeError:        # 失败分支才有的名字，原本就没有
        pass
del _compat_name


# ================================================================ 会话存储
class Store(PathsMixin, EffectsMixin, LinksMixin, SaveMixin, InstallMixin, CatalogMixin, PendingMixin, MiscMixin):
    def __init__(self):
        self.aces = W.Package("aces", W.ACES)
        self.char = W.Package("char", W.CHAR)
        self.lang = W.Package("lang", W.LANG)
        self.atlases = W.Package("atlases", W.GAME / "client/ui/atlases.vromfs.bin")
        self.tex = W.Package("tex", W.GAME / "client/ui/tex.vromfs.bin")
        self.packages = [self.aces, self.char, self.lang]
        self.ready = False
        self.err = None
        self.units = []
        self._meta = {}
        self._wc = {}             # wpcost 小写键 → 实际键
        self.meta = {"done": 0, "total": 0, "running": False}
        self.busy = None          # 正在跑的长任务（只是给人看的状态标记，**不是锁**）
        # 装机/回滚互斥锁：busy 只是状态标记，两个并发 /api/install 会同时跑 Installer.run()，
        # 同时解包+替换 aces/char 与清单 → 容器和 client-build.json 摘要对不上 → 客户端起不来。
        # 用非阻塞锁把「并发装机」变成明确报错（P0-1）。
        self._op_lock = threading.Lock()
        # boot 失败时这些属性可能还没赋值——/api/status 必须永远可用（前端靠它判断未就绪原因）
        self.integrity_ok = True
        self.integrity_msg = ""
        self.progress = []
        self.last_install = None
        self._mats = None         # 装甲材质名缓存（/api/materials）
        self._bt = None           # bulletType/explosiveType 取值缓存（/api/fieldoptions）
        self._ammo_lib = None     # 全局弹药库缓存（/api/ammo-library，按 bulletType 分类）
        self._rack_lib = None     # 挂架库缓存（/api/rack-library，containers/*.blk 分类）
        self._ammo_cat = None     # 全局弹药管理视图缓存（/api/ammo-catalog，按 weapon_category 分类）
        self._slope_eff = None    # 游戏 slope_effect.blk 表缓存（对比器转正模型用）
        self._mod_mounts = None   # 自制武器 → 游戏内已挂载挂点数（按 wpcost 账本统计；None=未算）
        self._shop_tree = None    # 科技树真身（char.vromfs.bin/config/shop.blk 解析结果）
        self._shop_groups = None  # 组显示名（lang/units.csv → shop/group/*）
        self._ammo_variants = {}  # 子弹药变体：父弹药 blk(lower) -> [变体 blk, ...]（内存态）
        self._ammo_users = {}     # 弹药 stem(lower) -> {使用该弹药的载具 wpcost 键 lower}（按载具国别归弹药国别）
        self._proj_cache = {}     # bulletType -> 角度预设名（projectile_types，弹药对比器只读展示用）
        self._images = None       # client/ui/images.vromfs.bin（国家国旗等 UI 图片，惰性打开，只读）
        self._atlases = None      # client/ui/atlases.vromfs.bin（游戏 UI 图集 gameuiskin，弹药图标在这里）
        self._flag_all = None     # 归档里全部国旗 code 缓存（86 面主国家 + 子国家 / 历史国旗）
        self._flag_list = None    # /api/flag/list 缓存（code / en / cn / main / group）
        self._elec_sources = None # 电子设备键 → 该键在某台真实载具 wpcost 里的源单位
        self._elec_template = None# 无 wpcost 源（RWR）时用的免费开关模板（deepcopy 真实条目而来）
        self._ammo_defs_cache = None  # 弹种改装映射：beltId → [modKey]、modKey → 定义（config/modifications.blk）
        self._ammo_donors = None      # 弹种 modKey → 装了它的第一台真实载具（深拷贝源）
        self._dev_sources = None  # 设备块注入的 deepcopy 源块（devices.source_pieces）
        self._avionics_meta = None  # 航电传感器目录 {stem: {type,name,band,tree}}（avionics.build_meta）
        self._avionics_src = None   # 航电 deepcopy 源块（avionics.source_pieces）
        self._avionics_air = None   # 飞机实际用到的雷达/RWR stem 集合
        self._air_cm_meta = None    # 飞机 ECM/IRCM kit 目录 {stem: {type,name}}（gamedata/counterMeasures/*.blk）
        self._aps_donors = None     # APS 母体源块 {donor: {tree, aps, dmg_parts}}（深拷贝素材）
        self._guidance_donors = None  # 制导结构母体 {gt: guidance 块 dict}（改制导方式整体换结构用）
        self.warmup = {}            # 后台预热任务状态：{key: "running"|"done"|"failed"}（给前端读取进程条）
        self.lock = threading.RLock()
        self._aces_acl_last = None  # 最近一次 aces 权限自动修复结果（设置页展示）
        # 待改动明细（/api/pending）：按「文件」缓存的逐字段 diff 结果。
        # {(容器, 成员路径): {"rows": [...]}}；apply/install/reload/restore 后整体失效，
        # 单条撤销后只重算被撤销的那一个文件（大文件如 wpcost.blk 解一次要 5s，不能全清）。
        self._pending_cache = {}
        self._pending_lock = threading.RLock()   # 只保护「明细/撤销」，不与长时间构建（弹药库等）互相卡住
        self._unit_by_id = None     # unit id(lower) → unit dict（明细里标「所属载具」用）
        self._unit_by_blk = None    # 载具 blk 路径(lower) → unit dict
        self._utt = None            # char/config/unittags.blk 索引（图鉴类别/国别/发布日）
        self._base_aces = None      # 底包 aces（读「原版载具 blk」用；惰性打开，优先原版备份）
        self._base_aces_src = None  # (路径, 来源标签, 归档版本) —— 本次用的是哪一份还原数据源
        self._restore_pkgs = None   # 全部还原数据源 [(label, Path, Package)]（惰性打开）


    # ---------------- 跨国/自定义副本：独立 blk（Mod 包 native/ → aces 按需载入）
    MOD_NATIVE_SUB = {"tank": "gamedata/units/tankmodels",
                      "ship": "gamedata/units/ships",
                      "air": "gamedata/flightmodels"}


    # ---- 统一占位图（取不到图标时用：一个中性的「武器/挂架」剪影，绝不空白）
    # 内联 SVG，不依赖归档，任何名字都能返回 200 → 前端 <img> 不会破图。
    _PLACEHOLDER_SVG = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
        '<rect x="2" y="2" width="60" height="60" rx="10" fill="#2b3442" '
        'stroke="#5b6b82" stroke-width="2"/>'
        '<path d="M14 38 L26 38 L32 26 L38 38 L50 38" fill="none" stroke="#8fa3bf" '
        'stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>'
        '<circle cx="32" cy="46" r="4" fill="none" stroke="#8fa3bf" stroke-width="2.4"/>'
        '<text x="32" y="18" font-size="9" text-anchor="middle" fill="#8fa3bf" '
        'font-family="sans-serif">?</text></svg>')
    # 武器类别 → 通用图标（都取自游戏图集 gameuiskin/*.avif，不是自己画的）
    ICON_BY_CATEGORY = {
        "missile_aam": "air_to_air_missile",
        "missile_agm": "agm_missile",
        "missile_atgm": "air_to_air_missile_atgm",
        "missile": "weap_missile",
        "rocket": "rockets",
        "bomb": "bombs_middle",
        "guided_bomb": "guided_bomb_middle_jdam",
        "torpedo": "weap_torpedo",
        "drop_tank": "weap_bomb",
        "targeting_pod": "weap_pod",
        "gunpod": "gunpods",
        "countermeasure_pod": "countermeasures",
        "countermeasure": "countermeasures",
        "cannon": "gun",
        "gun": "machine_gun",
        "container": "weap_pod",
        "mod": "weapon_icon",
        "other": "weapon_icon",
    }
    # 挂架类型（container 文件名规律）→ 通用图标：火箭巢/挂架/吊舱一眼能分
    ICON_BY_RACK_CATEGORY = {
        "mer": "weap_pod", "ter": "weap_pod", "aero3b": "weap_pod",
        "rocket_pod_6": "rockets", "rocket_pod_7": "rockets",
        "other": "pilon_block_rocket",
    }


    # ------------------------------------------------------------ 跨国复制（mod 系统版）
    # 走游戏自带的 Mod/<id>/vehicles.json：条目字段由 backend/mod_loader.py 校验。工具只写
    # 这个明文 JSON，游戏下次启动时自己跑 prepare_mods + rebuild 生效，不碰 shop/wpcost/catalog。
    #
    # 两版 mod_loader 的载具字段白名单不同，写入前先探测（_cross_mod_probe）：
    #   0.9.5  ：allowed 含 country/gold/shopAnchor → 国家由清单覆盖，gold>0 = 高级载具栏。
    #   0.9.5+ ：allowed 含 techTreeBeside… 且没有 country/gold → 国家/等级/类型/经济全部继承
    #            base。所以跨国副本必须「换壳」：
    #              base          = 目标国同型现役载具（提供国家/等级/经济/图标模板）
    #              nativeFile    = 母体自己的单位 blk（模型/装甲/武器仍是原车，逐字节复制）
    #              techTreeBeside= 目标国同型同等级的在售载具（决定树位/前置）
    CROSS_MOD_ID = "wt_cross_nation"

    MOD_FIELDS_COMMON = ("id", "base", "displayName", "silver", "research", "battleRating",
                         "rank", "nativeFile")
    MOD_FIELDS_095 = MOD_FIELDS_COMMON + ("country", "gold", "shopAnchor")
    MOD_FIELDS_095PLUS = MOD_FIELDS_COMMON + (
        "extraModules", "removeModules", "moduleEconomy", "techTreeBeside", "techTreeFolderWith",
        "exclusiveText", "previousUnit", "newReleaseBadge", "addModifications",
        "bulletsIconParams", "economySource")
    # 商店页 → aces 归档里「母体单位 blk」所在目录（模组 overlay 的目标目录另由 mod_loader 决定）
    MOD_SRC_DIR = {"army": "gamedata/units/tankmodels", "aviation": "gamedata/flightmodels",
                   "helicopters": "gamedata/flightmodels", "ships": "gamedata/units/ships",
                   "boats": "gamedata/units/ships"}
    # 0.9.5+ 条目里的独占/作者声明（exclusiveText 1～120 可打印字符）
    CROSS_EXCLUSIVE_TEXT = "「跨国复制 · 爱发电-无名氏制作」"


    # 商店页 → 科技树 kind（侧视图 / 页签用）
    PAGE_KIND = {"army": "tank", "aviation": "air", "helicopters": "helicopter",
                 "ships": "ship", "boats": "ship"}


    # ---------------- 全局弹药管理视图（按 weapon_category 分类 + 当量 + 国别）
    # 大类顺序固定：炸弹 → 制导炸弹 → 空空导弹 → 空地导弹 → 反坦克导弹 → 火箭 → 鱼雷 → 吊舱（瞄准/航炮/干扰物）→ 干扰物 → 其他。
    AMMO_CATEGORY_ORDER = ("bomb", "guided_bomb", "missile_aam", "missile_agm", "missile_atgm",
                           "rocket", "torpedo",
                           "targeting_pod", "gunpod", "countermeasure_pod",
                           "countermeasure")


    # ---------------- 国家国旗（对比器「选国家」卡片 / 科技树背景旗，严格只读）
    # 10 个可玩国家：code 与前端 COUNTRY_CN（country_<code>）一致。
    FLAG_CODES = ("usa", "germany", "ussr", "britain", "japan", "china",
                  "italy", "france", "sweden", "israel")
    # 归档里国旗的目录（10 主国旗 + 76 面子国家 / 历史国旗，共 86 面）
    FLAG_DIR = "images/flags/unit_tooltip/"
    FLAG_CODE_RE = re.compile(r"^[a-z0-9_]+$")
    # 语言表覆盖不到的名字，手工补（只用于「设置 → 科技树背景旗」显示，不参与任何写入）：
    #   · 10 主国家：menu.csv 里只有 `mainmenu/rank/country_<c>`（中文是「xx空军等级」），
    #     而 menu_options.csv 没有裸 country_<c> 行，所以这里按游戏内的国家名补；
    #   · egypt / ukraine / italy_modern / iraq_1963_1991 / somali(a) / sky_pirates /
    #     arachis_*(活动旗) 在语言表里没有国旗行，按旗子含义补中文；
    #   · 同名不同旗（现代版 / 海军旗 / 早期·晚期）加括号消歧，否则选择器里两格一模一样。
    FLAG_CN_EXTRA = {
        "usa": "美国", "germany": "德国", "ussr": "苏联", "britain": "英国",
        "japan": "日本", "china": "中国", "italy": "意大利", "france": "法国",
        "sweden": "瑞典", "israel": "以色列",
        "usa_modern": "美国（现代）", "germany_modern": "德国（现代）",
        "canada_modern": "加拿大（现代）", "hungary_modern": "匈牙利（现代）",
        "south_africa_modern": "南非（现代）", "italy_modern": "意大利（现代）",
        "greece_early": "希腊（早期）", "greece_modern": "希腊（现代）",
        "republic_china": "中华民国",
        "germany_empire_navy": "德意志帝国海军旗",
        "russia_empire_navy": "俄罗斯帝国海军旗",
        "britain_empire_navy": "大不列颠帝国海军旗",
        "south_vietnam_navy": "越南共和国海军旗",
        "egypt": "埃及", "ukraine": "乌克兰",
        "iraq_1963_1991": "伊拉克（1963–1991）",
        "somali": "索马里（旧拼写）", "somalia": "索马里",
        "sky_pirates": "天空海盗（活动）",
        "arachis_bull": "阿拉奇斯 · 公牛（活动）",
        "arachis_hawk": "阿拉奇斯 · 雄鹰（活动）",
    }
    FLAG_EN_EXTRA = {
        "usa": "USA", "germany": "Germany", "ussr": "USSR", "britain": "Britain",
        "japan": "Japan", "china": "China", "italy": "Italy", "france": "France",
        "sweden": "Sweden", "israel": "Israel",
    }


    # 国家卡片上半部分的主视觉（方案1）：官方「新等级」宣传横幅 800×400。
    # 10 国齐全；缺的依次退 first_battle_<c>（800×600）→ country_<c>_controls_help（教程图）。
    COUNTRY_BG_MEMBERS = ("images/new_rank_%s.avif", "images/first_battle_%s.avif",
                          "images/country_%s_controls_help.avif")


    # ---- 弹药图标：游戏 UI 图集 atlases.vromfs.bin → gameuiskin/<bulletType>.avif
    # 游戏里弹药列表（武器 / 弹药面板、X-Ray 装填）用的就是这套图标：
    #   炮弹：ac_shell_tank / ap_tank / aphe_tank / apcbc_tank / apcr_tank / apds_tank /
    #         apdsfs_tank / he_frag_tank / heat_tank / hesh_tank / sap_tank / practice_tank …
    # 归档实测：atlases.vromfs.bin（49.3 MB）里 gameuiskin/ 共 7113 个文件，其中
    #   gameuiskin/*_tank.avif 37 个（坦克 / 舰炮炮弹图标），另有 bullet_* 等 HUD 小图标。
    # 弹药库 127 个 bulletType 里 29 个能精确命中（如 ac_shell_tank、ap_tank）；
    # 其余（多为航炮 / 机枪弹，如 ap_ball_M2）按弹种子类型映射到 <sub>_tank，再退 ac_shell_tank。
    AMMO_ICON_RE = re.compile(r"^[a-z0-9_]{1,80}$")
    AMMO_SUB_ICON = {
        "ap": "ap_tank", "aphe": "aphe_tank", "aphebc": "aphebc_tank",
        "apc": "apc_tank", "apcbc": "apcbc_tank", "apbc": "apbc_tank",
        "apcr": "apcr_tank", "apds": "apds_tank", "apds_fs": "apdsfs_tank", "apfsds": "apdsfs_tank",
        "he": "he_frag_tank", "heat": "heat_tank", "hesh": "hesh_tank",
        "sap": "sap_tank", "saphe": "sap_tank", "sapbc": "sapbc_tank",
        "practice": "practice_tank", "smoke": "smoke_tank", "rocket": "rocket_tank",
        "missile": "rocket_tank", "shrapnel": "shrapnel_tank",
        "incendiary": "he_frag_tank", "special": "ac_shell_tank",
    }
    AMMO_ICON_FALLBACK = "gameuiskin/ac_shell_tank.avif"


    G = 9.80665                      # 重力加速度（N = kg × G），推重比用


    # P1-1：kind → 方法名 注册表（按原 _apply_one 里的顺序登记；未知 kind 仍报同一个错）
    _KIND_METHODS = {k: "_kind_" + k for k in KINDS}
    # ---------------------------------------------------------------- 字段联动组（第二批）
    # 用途：/api/save 成功后把「本次动到哪些联动组」返回给前端（touched），
    # 前端 afterSave() 据此重取/重渲染对应面板，避免"改了 A，B 处显示还是旧值"。
    # 组内 fields 是给人看的字段名；stores 说明同一数据分布在哪些存储，
    # 供第二批 C 步（双存储语义提示）与后续"同步写"使用。
    FIELD_LINKS = {
        "ammo": {"cn": "弹药/携弹量",
                 "fields": ["bullets", "ammoCount", "maxCount", "bulletCount", "belts", "bulletType"],
                 "stores": ["unit blk commonWeapons/Weapon/bullets（游戏内实际携弹）",
                            "weapon blk bullet（弹种参数）",
                            "char wpcost modifications/*/ammoCount|maxCount（补给口径）"]},
        "cm": {"cn": "干扰弹/反制",
               "fields": ["bullets", "bulletsCluster", "shotFreq", "mass", "dragCx", "reloadTime"],
               "stores": ["gamedata/counterMeasures/<kit>.blk（全局共享）",
                          "unit blk WeaponSlots/WeaponPreset/bullets（挂载配额，只读）"]},
        "armor": {"cn": "装甲/结构件",
                  "fields": ["armorThickness", "armorQuality", "armorEffectiveThicknessMax",
                             "hp", "armorClass", "genericDamageMult", "fireProtectionHp"],
                  "stores": ["unit blk DamageParts（装甲页）", "3D 侧栏同字段", "有效抗穿显示"]},
        "radar": {"cn": "雷达",
                  "fields": ["range", "rangeMax", "period", "azimuthLimits", "elevationLimits",
                             "weaponTargetsMax", "scopeRangeSets", "power", "rcs"],
                  "stores": ["gamedata/sensors/<radar>.blk（全局共享）", "航电雷达面板/简易模式"]},
        "aero": {"cn": "气动",
                 "fields": ["Cl0", "CdMin", "Oswalds", "alphaCrit", "Areas", "Focus",
                            "EffectiveSpeed", "Angles"],
                 "stores": ["flightmodels/<unit>.blk", "气动详细页/简易滑块"]},
        "power": {"cn": "动力",
                  "fields": ["Thrust", "ThrustMax", "ThrustMax0", "Power", "Mass", "MaxRPM"],
                  "stores": ["unit blk commonWeapons(推力) + VehiclePhys(质量)",
                             "flightmodels fm EngineTypeN/Main", "动力页/推重比卡"]},
        "firecontrol": {"cn": "火控/炮塔",
                        "fields": ["speedYaw", "speedPitch", "limits", "limitsTable",
                                   "recoilOffset", "recoilTimes", "ballistic_flag"],
                        "stores": ["unit blk commonWeapons/Weapon",
                                   "modifications/*/effects（改装件覆写，已同步）"]},
        "optics": {"cn": "炮镜/热成像",
                   "fields": ["zoomOutFov", "zoomInFov", "resolution", "noiseFactor", "lightMult"],
                   "stores": ["unit blk cockpit/commanderView", "nightVision/*（effects 覆写已同步）"]},
        "economy": {"cn": "经济/BR",
                    "fields": ["battleRating", "economicRank", "silver", "research", "reqExp"],
                    "stores": ["data/unit-catalog.json", "char wpcost economicRank/reqExp"]},
        "devices": {"cn": "电子设备块",
                    "fields": ["sensors", "rangefinderMounted", "isLaser", "nightVision",
                               "sensors/sensor/blk"],
                    "stores": ["unit blk modifications/*/effects（设备块）",
                               "gamedata/sensors/<radar>.blk（全局共享）"]},
    }
    # kind → 联动组：哪些 change kind 会影响哪个组
    CHANGE_GROUPS = {k: GROUPS[k] for k in GROUPS if GROUPS[k]}


    _AUX_WEAPON_RE = r"(machinegun|dummy|smoke|_mg\b|mg_)"


    # ---------------- 改装件 → 后端两套账本（P0）
    # backend/modifications.py sync_units() L305/317 直接取 DATA[unit]['fullModsIncluded']，
    # 缺它 → KeyError → 登录服务崩（本地登录服务响应失败）。available() 还要求
    # tierRequiredPurchases / modules 存在。所有写 catalog 的地方都必须补齐这三样。
    _CATALOG_UNIT_DEFAULTS = ("modules", "tierRequiredPurchases", "fullModsIncluded")
    _CATALOG_UNIT_DEFAULT_VALUES = {"modules": {}, "tierRequiredPurchases": {},
                                    "fullModsIncluded": False}


    _unpollute_lock = None

    def _unpollute_guard(self):
        """进程内互斥：同一时刻只允许一个 unpollute（避免全量/单台互相覆盖）。"""
        import threading
        if Store._unpollute_lock is None:
            Store._unpollute_lock = threading.Lock()
        return Store._unpollute_lock


    # ---------------- effects 覆写通用引擎（fix150/fix151）----------------
    # 载具 blk 的 modifications/<mod>/effects 里常有整段 commonWeapons/sensors/
    # nightVision 拷贝；游戏在改装件启用后会用它们覆盖顶层值（虎王 bullets/shotFreq
    # 被 smoke 快照覆盖、雷达被 laser effects 的 sensors 覆盖都是这一类）。
    # 这里统一：建索引 → 读生效值 → 写顶层时同步/删除 effects 覆写。

    # 这些 section 是「多条同名条目」，索引时用选择器区分（blk / trigger / index）
    _EFFECT_SECTION_SEL = {"Weapon": ("blk", "trigger"), "sensor": ("blk",)}


    # ================================================================ 便捷开关：解除「挂载超过权重」限制
    # 思路来自玩家反馈（mod 机制开关），但补丁实现是重写的、按特征行/AST 定位：
    #   backend/mod_loader.py            MECHANICS 里增加 allowOverBattleRatingLoadout: (0, 1)
    #   backend/dynamic_battle_ratings.py  validate_loadout() 开头按机制开关放行
    #   Mod/noloadoutbr/{mod.json,rules.json} + Mod/config.json 启用
    # 默认关闭；关闭时反向移除补丁 + 删模组 + 撤 config（不整文件覆盖、不动其它 mod）。
    NO_LOADOUT_BR_ID = "noloadoutbr"
    NOLOADOUTBR_KEY = "allowOverBattleRatingLoadout"
    NOLOADOUTBR_VALUE = "(0, 1)"
    NOLOADOUTBR_BAK = "wttool"


    # ================================================================ aces 权限自动修复
    # 主方案：把 _repair_aces_acl 补丁注入游戏自己的 tools/rebuild_mod_resources.py
    #        （游戏以管理员重建资源后，重建脚本自己把权限修回普通用户可读 → 一劳永逸）；
    # 兜底：工具启动/装机时现场修复两份 aces（只碰 aces 文件，不动其它文件）。
    ACES_ACL_BAK = "wttool"


    # ================================================================ 待改动明细（预览 / 撤销）
    """玩家要「预览本次所有改动 + 单条删除」。

    wtlib 的编辑模型是「整棵树进内存」（`Package.edited[成员] = blk 树`），没有逐字段的修改
    流水；100 多个写点逐个补记既不可靠也容易漏。所以明细改为「归档原树 vs 内存树」按字段
    递归比较：
      * 只列出真正不同的标量字段（段落/字段路径 + 原值 → 新值）；
      * 整段新增/删除只记 1 条，不把新段落展开成几十行；
      * 新增成员（put_new）、非 blk 成员（lang/*.csv 这类 bytes）各记 1 条文件级改动。
    撤销 = 把原树里的那个节点写回内存树；该文件改回原样后自动从 dirty 里消失。
    结果按「文件」缓存：apply/install/reload/restore 后整体失效，单条撤销后只重算那一个文件
    （wpcost.blk 这类大文件解一次约 5s，不能每次都全量重算）。
    """
    _PENDING_CAP = 2000       # 单个文件最多列多少条（超出截断并提示）


# [split_backend] 迁移期适配：已搬到 app/kinds/* 的 kind 挂回 Store
# 让 Store._KIND_METHODS 分发与 kind 互调（_kind_nest_rack → 兄弟 kind）零改动。
for _split_kind_name, _split_kind_fn in list(KINDS.items()):
    if not hasattr(Store, "_kind_" + _split_kind_name):
        setattr(Store, "_kind_" + _split_kind_name, _split_kind_fn)


STORE = Store()
runtime.STORE = STORE  # [split_backend] 运行期单例注入 之后 core/kinds/store 用 runtime.STORE 访问


# ================================================================ HTTP
class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    # 可 gzip 的响应类型（JSON / HTML / JS / CSS / 纯文本）。图片等二进制自己走 _send_img。
    _GZIP_TYPES = ("application/json", "text/html", "text/plain",
                   "application/javascript", "text/javascript", "text/css",
                   "image/svg+xml", "application/xml", "text/xml")

    def _send(self, code, body, ctype="application/json; charset=utf-8", gzip_ok=False, extra_headers=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False, default=str).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        # 禁止浏览器缓存：改完/回滚后刷新一定是新状态（之前会拿旧 JSON 显示旧树）。
        # P2-2：这里只发**一个** Cache-Control（以前下面又补了一个 no-store，浏览器收到两个头）。
        # 调用方通过 extra_headers 显式给了 Cache-Control（如 favicon）时，就不要再塞默认值。
        _has_cc = any(str(k).lower() == "cache-control" for k in (extra_headers or {}))
        if not _has_cc:
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
            self.send_header("Pragma", "no-cache")
            self.send_header("Expires", "0")
        for k, v in (extra_headers or {}).items():
            self.send_header(k, v)
        # P2-1：默认给文本类响应 gzip（index.html 655 KB、vendor JS、大的 JSON 目录）。
        # 阈值 1024 字节，太小的响应压缩反而更慢；客户端不支持就照旧明文。
        enc = False
        want_gzip = gzip_ok or str(ctype).split(";")[0].strip().lower() in self._GZIP_TYPES
        if want_gzip and len(body) > 1024 and "gzip" in (self.headers.get("Accept-Encoding") or "").lower():
            body = gzip.compress(body, 6)
            enc = True
        self.send_header("Content-Length", str(len(body)))
        if enc:
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Vary", "Accept-Encoding")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError, OSError):
            # 浏览器刷新/跳转会掐断连接，这是正常现象，静默即可，别刷屏 traceback
            pass

    def _send_img(self, data, mime, etag=None):
        """图片字节（图标/侧视图/科技树背景旗）：带 ETag + 长缓存。

        这些图都来自**只读归档图集**（atlases/tex/images.vromfs.bin），装机不会改它们；
        以前统一发 no-store，浏览器每切一次弹药/科技树视图都要重新请求上千个图标，
        页面迟迟不 "load"，截图/首屏都被拖慢。这里改成 public,max-age 一天 + ETag，
        浏览器第二次直接用缓存或 304，不再重新下载、也不再占服务端连接。
        """
        if etag is None and data:
            etag = '"' + hashlib.sha1(data).hexdigest()[:20] + '"'
        inm = (self.headers.get("If-None-Match") or "").strip()
        if etag and inm and (etag in inm or inm == "*"):
            self.send_response(304)
            self.send_header("ETag", etag)
            self.send_header("Cache-Control", "public, max-age=86400")
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "public, max-age=86400")
        if etag:
            self.send_header("ETag", etag)
        self.end_headers()
        self.wfile.write(data)

    def _send_gz(self, gz_bytes, ctype="application/json; charset=utf-8"):
        """发送已经 gzip 压缩好的字节（响应字节缓存用，避免重复 json 序列化 + gzip）。"""
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(gz_bytes)))
        self.send_header("Content-Encoding", "gzip")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(gz_bytes)

    # ---------------- 安全：同源 / Content-Type / 内部错误
    # 本工具是本地 HTTP 服务，**任何网页都能对 127.0.0.1 发跨域 POST**（CORS 不拦"发出"，
    # 只是拦"读回结果"；而我们的接口有副作用）。所以写接口必须校验来源：
    #   * Sec-Fetch-Site 存在且不是 same-origin / same-site / none → 拒绝（浏览器一定会带）；
    #   * Origin 存在时必须是本机回环（127.0.0.1 / localhost / [::1]，端口不限——端口会换）；
    #   * 没有 Origin = curl / 本地脚本 / 老浏览器 → 放行（不挡自己的自动化脚本）。
    _LOOPBACK_ORIGIN = re.compile(r"^https?://(127\.0\.0\.1|localhost|\[::1\])(:\d+)?$", re.I)

    def _is_same_origin(self):
        site = (self.headers.get("Sec-Fetch-Site") or "").strip().lower()
        if site and site not in ("same-origin", "same-site", "none"):
            return False
        origin = (self.headers.get("Origin") or "").strip()
        if not origin:
            return True                    # curl / 脚本调用：没有 Origin，放行
        if origin.lower() == "null":
            return False                   # file:// / 沙箱页面
        return bool(self._LOOPBACK_ORIGIN.match(origin))

    def _wants_debug(self):
        try:
            qs = parse_qs(urlparse(self.path).query)
            if (qs.get("debug") or [""])[0].strip() in ("1", "true", "yes"):
                return True
        except Exception:
            pass
        if API_DEBUG:
            return True
        return (self.headers.get("X-Debug") or "").strip() in ("1", "true")

    def _internal_error(self, e):
        return self._send(500, api_error_payload(e, where=self.path, debug=self._wants_debug()))

    # 服务未就绪时放行的接口（不影响启动排障；其它 /api/ 读接口统一 503 结构化说明）
    _NOT_READY_ALLOW = ("/api/status", "/api/sync", "/api/config",
                        "/api/errors", "/api/backups")

    def _not_ready_payload(self):
        """把「未就绪」细分成 booting / acl_denied / boot_failed，附人话说明和下一步。"""
        err = str(STORE.err or "")
        low = err.lower()
        if not err.strip():
            reason = "booting"
            msg = "服务正在启动/重建索引（首次启动通常 10~60 秒）"
            action = "等待启动完成；页面会自动恢复，无需反复刷新"
        elif ("permission" in low or "errno 13" in low or "access is denied" in low
              or "拒绝访问" in err or "eacces" in low):
            reason = "acl_denied"
            msg = "游戏容器文件当前用户读不了（aces/char/lang 权限问题），不是某个机型坏了"
            action = "点下面的「修复权限」按钮；或右键「修复aces权限.cmd」→ 以管理员身份运行，然后重启工具"
        else:
            reason = "boot_failed"
            msg = "服务启动失败（归档读取/解析异常）"
            action = "查看工具目录 logs\\server.log 与 _server_errors.log；必要时点「修复权限」"
        detail = ""
        if err:
            lines = [x.strip() for x in err.strip().splitlines() if x.strip()]
            detail = lines[-1][:300] if lines else err[:300]
        return {"error": "服务未就绪", "reason": reason,
                "message": msg, "action": action, "detail": detail}

    # ---------------- GET
    def do_GET(self):
        p = unquote(urlparse(self.path).path)
        # P0：未经就绪的 /api/ 读接口统一返回结构化 503（别让玩家把环境问题误判成"某机型坏了"）
        if p.startswith("/api/") and not STORE.ready and p not in self._NOT_READY_ALLOW:
            return self._send(503, self._not_ready_payload())
        try:
            if p in ("/", "/index.html"):
                return self._send(200, (ROOT / "index.html").read_bytes(),
                                  "text/html; charset=utf-8")
            if p in ("/favicon.ico", "/favicon.svg"):
                # P2-12：内联 SVG，别再 404（控制台每条页都报错）
                return self._send(200, _FAVICON_SVG, "image/svg+xml; charset=utf-8",
                                  extra_headers={"Cache-Control": "public, max-age=86400"})
            if p.startswith("/vendor/"):
                # three.js 与 3D 视图脚本（本地文件，离线可用；白名单防目录穿越）
                name = p[len("/vendor/"):]
                if "/" in name or "\\" in name or name.startswith("."):
                    return self._send(404, {"error": "not found"})
                f = ROOT / "vendor" / name
                if not f.is_file():
                    return self._send(404, {"error": "no such asset"})
                ctype = ("application/javascript; charset=utf-8"
                         if f.suffix in (".js", ".mjs") else "application/octet-stream")
                return self._send(200, f.read_bytes(), ctype, gzip_ok=True)
            if p.startswith("/i18n/"):
                # 多语言资源（data-zh.js / data-ja.js / i18n.js）：只读白名单，防目录穿越
                name = p[len("/i18n/"):]
                if "/" in name or "\\" in name or name.startswith("."):
                    return self._send(404, {"error": "not found"})
                f = ROOT / "i18n" / name
                if not f.is_file():
                    return self._send(404, {"error": "no such asset"})
                ctype = ("application/javascript; charset=utf-8"
                         if f.suffix in (".js", ".mjs") else
                         ("application/json; charset=utf-8" if f.suffix == ".json"
                          else "application/octet-stream"))
                return self._send(200, f.read_bytes(), ctype, gzip_ok=True)
            if p.startswith("/js/"):
                # 前端模块脚本（web/js/**）：只读白名单，防目录穿越。
                # 重构后 index.html 是壳，脚本按 /js/legacy/*.js、/js/shared/*.js 外置加载。
                # 与 /vendor/、/i18n/ 不同，这里允许一层以上的子目录（legacy/shared/pages/modules）。
                name = p[len("/js/"):]
                if (not name or "\\" in name or name.startswith(("/", "."))
                        or any(seg in ("", "..") for seg in name.split("/"))):
                    return self._send(404, {"error": "not found"})
                base = (ROOT / "js").resolve()
                try:
                    f = (ROOT / "js" / name).resolve()
                except Exception:
                    return self._send(404, {"error": "not found"})
                # 解析真实路径后必须仍在 web/js 之内（符号链接/../ 都挡掉）
                if not str(f).startswith(str(base) + os.sep):
                    return self._send(404, {"error": "not found"})
                if not f.is_file():
                    return self._send(404, {"error": "no such asset"})
                ctype = ("application/javascript; charset=utf-8"
                         if f.suffix in (".js", ".mjs") else
                         ("text/css; charset=utf-8" if f.suffix == ".css" else
                          ("application/json; charset=utf-8" if f.suffix == ".json"
                           else "application/octet-stream")))
                return self._send(200, f.read_bytes(), ctype, gzip_ok=True)
            if p == "/api/status":
                return self._send(200, STORE.status())
            if p == "/api/sync":
                # 轻量进度接口：前端在长接口（>400ms）期间轮询它，显示「正在同步数据中… N%」
                snap = SYNC.snapshot()
                snap["warmup"] = dict(STORE.warmup)
                snap["ready"] = STORE.ready
                snap["meta"] = dict(STORE.meta)
                return self._send(200, snap)
            if p == "/api/cross-nation":
                # 跨国复制：已复制列表 + 可选国家/分支
                items = STORE._cross_load()
                shop = STORE.char.load("config/shop.blk")
                countries = [str(k) for k in shop.keys()]
                return self._send(200, {"items": items, "countries": countries,
                                        "branches": ["aviation", "helicopters", "army", "ships", "boats"]})
            if p == "/api/cross-mod":
                # 跨国复制（mod 系统版）：Mod/wt_cross_nation/vehicles.json 的列表 + 国家。
                # items 由 _cross_mod_items 归一（0.9.5 / 0.9.5+ 双 schema），并补界面用的
                # 派生字段（unit=母体、country=目标国、kind/page/rank/BR/img/icon）。
                # 这些副本**不在游戏原版 shop.blk** 里，科技树视图靠 items 单独一栏展示 + 移除。
                items = STORE._cross_mod_items()
                # 可选 unit=：带出该载具在 catalog 里的本国（「复制载具」弹窗显示用）
                unit = (parse_qs(urlparse(self.path).query).get("unit") or [""])[0].strip()
                unit_country = ""
                if unit:
                    unit_country = str((_load_catalog().get(unit.lower()) or {}).get("country") or "")
                    if not unit_country:
                        # 隐藏载具不在 catalog：国别从工具单位索引推
                        hit = next((u for u in (STORE.units or [])
                                    if str(u.get("id") or "").lower() == unit.lower()), None)
                        if hit:
                            unit_country = COUNTRY_IDS.get(hit.get("country") or "", "")
                probe = STORE._cross_mod_probe()
                return self._send(200, {"items": items,
                                        "countries": list(REAL_COUNTRIES),
                                        "countryNames": COUNTRY_CN,
                                        "unitCountry": unit_country,
                                        "unitCountryName": COUNTRY_CN.get(unit_country, ""),
                                        # 写入格式取决于游戏 backend/mod_loader.py 的版本
                                        # 0.9.5=旧 schema(country/gold) / 0.9.5+=新 schema(换壳)
                                        "modLoader": {"version": probe["version"],
                                                      "schema": probe["schema"],
                                                      "fields": list(probe["fields"]),
                                                      "note": probe["note"],
                                                      "path": probe["path"]},
                                        "modId": STORE.CROSS_MOD_ID})
            if p == "/api/pending":
                # 待改动明细（只读）：本次进内存、尚未安装的逐字段改动（预览面板数据源）
                if not STORE.ready:
                    return self._send(503, {"ok": False, **self._not_ready_payload()})
                return self._send(200, STORE.pending())
            if p == "/api/noloadoutbr":
                return self._send(200, {"ok": True, **STORE.noloadoutbr_state()})
            if p == "/api/backend-catalogs":
                try:
                    return self._send(200, STORE.backend_catalogs_state())
                except Exception as e:
                    return self._send(500, {"ok": False, "error": str(e)})
            if p == "/api/aces-fix":
                return self._send(200, {"ok": True, **STORE.aces_fix_state()})
            if p == "/api/country-changes":
                # 改国籍清单（只动 wpcost.country，不碰科技树）
                items = []
                try:
                    items = json.loads(COUNTRY_MANIFEST.read_text(encoding="utf-8"))
                except Exception:
                    items = []
                shop = STORE.char.load("config/shop.blk")
                countries = [str(k) for k in shop.keys()]
                return self._send(200, {"items": items, "countries": countries})
            if p == "/api/config":
                cfg = gameloc.read_config() or {}
                return self._send(200, {
                    "gamePath": str(W.GAME) if W.GAME else None,
                    "valid": gameloc.valid(W.GAME),
                    "configured": cfg.get("game_path"),
                })
            if p == "/api/shutdown":
                # GET 不该有副作用：以前 GET /api/shutdown 能直接结束进程（一张 <img> 就能关掉工具）。
                # 现在只接受 POST（见 do_POST），GET 明确 405，并顺带做同源校验。
                if not self._is_same_origin():
                    return self._send(403, {"error": "跨域请求被拒绝（同源校验失败）"})
                return self._send(405, {"error": "请用 POST /api/shutdown 停止服务（GET 不允许产生副作用）",
                                        "allow": "POST"})
            if p.startswith("/api/img/"):
                uid = p[len("/api/img/"):]
                img = find_unit_image(uid)
                if img is None:
                    return self._send(404, {"error": "no image"})
                return self._send_img(img.read_bytes(), "image/png")
            if p.startswith("/api/icon/"):
                # 武器/挂架/吊舱/单位图标。<name> 可以是 iconType、文件基名、单位 id（会再试 <id>_ico）。
                # 归档里没有的 → 返回统一占位图（200），前端 <img> 永远不会空白/破图。
                name = unquote(p[len("/api/icon/"):])
                got = STORE.icon_bytes(name)
                if got is None:
                    got = STORE.icon_placeholder()
                data, mime = got
                return self._send_img(data, mime)
            if p.startswith("/api/ammoicon/"):
                # 只读：弹药图标（游戏原版 UI 图集 client/ui/atlases.vromfs.bin → gameuiskin/<bulletType>.avif）
                # <name> = bulletType（如 ac_shell_tank / ap_ball_M2），?sub=ap 供退化映射用。
                if STORE.busy:
                    return self._send(503, {"error": "正在安装，稍等（打包中不能读归档）"})
                _iname = unquote(p[len("/api/ammoicon/"):]).strip()
                _iqs = parse_qs(urlparse(self.path).query)
                _isub = (_iqs.get("sub") or [""])[0].strip()
                _idata, _imime = STORE.ammoicon_bytes(_iname, _isub)
                if _idata is None:
                    return self._send(404, {"error": str(_imime)})
                return self._send_img(_idata, _imime)
            if p.startswith("/api/unitimg/"):
                # /api/unitimg/<kind>/<uid>  → 科技树侧视图 AVIF
                rest = p[len("/api/unitimg/"):].split("/", 1)
                if len(rest) != 2:
                    return self._send(404, {"error": "bad unitimg"})
                kind, uid = rest
                got = STORE.unit_image_bytes(kind, uid)
                if got is None:
                    return self._send(404, {"error": "no unit image"})
                data, mime = got
                return self._send_img(data, mime)
            if p == "/api/units":
                if not STORE.ready:
                    return self._send(503, {"error": "正在打开归档，请稍候", "detail": STORE.err})
                return self._send(200, STORE.units)
            if p == "/api/techtree":
                if not STORE.ready:
                    return self._send(503, {"error": "正在打开归档，请稍候", "detail": STORE.err})
                qs = parse_qs(urlparse(self.path).query)
                cq = (qs.get("country") or [None])[0]
                tq = (qs.get("type") or [None])[0]
                return self._send(200, STORE.techtree(cq, tq))
            if p == "/api/attachables":
                if not STORE.ready:
                    return self._send(503, {"error": "正在打开归档，请稍候", "detail": STORE.err})
                return self._send(200, STORE.attachables_list(), gzip_ok=True)
            if p == "/api/ammo-chain/repair":
                if not STORE.ready:
                    return self._send(503, {"ok": False, "error": "正在打开归档，请稍候"})
                return self._send(200, STORE.ammo_chain_repair(
                    str(payload.get("unit") or ""), payload.get("blk"),
                    payload.get("bulletName")))
            if p == "/api/ammo-chain":
                if not STORE.ready:
                    return self._send(503, {"error": "正在打开归档，请稍候", "detail": STORE.err})
                _qq = parse_qs(urlparse(self.path).query)
                return self._send(200, STORE.ammo_chain_diagnose((_qq.get("unit") or [""])[0]))
            if p == "/api/modification-sync":
                if not STORE.ready:
                    return self._send(503, {"error": "正在打开归档，请稍候", "detail": STORE.err})
                _qs2 = parse_qs(urlparse(self.path).query); u = (_qs2.get("unit") or [""])[0]
                if not u:
                    return self._send(200, STORE.catalog_audit())
                return self._send(200, STORE.modification_sync_state(u))
            if p == "/api/materials-detail":
                if not STORE.ready:
                    return self._send(503, {"error": "正在打开归档，请稍候", "detail": STORE.err})
                return self._send(200, STORE.armor_materials_detail(), gzip_ok=True)
            if p == "/api/materials":
                if not STORE.ready:
                    return self._send(503, {"error": "正在打开归档，请稍候", "detail": STORE.err})
                return self._send(200, STORE.armor_materials())
            if p == "/api/weaponnames":
                if not STORE.ready:
                    return self._send(503, {"error": "正在打开归档，请稍候", "detail": STORE.err})
                return self._send(200, STORE.weapon_names(), gzip_ok=True)
            if p == "/api/fieldoptions":
                if not STORE.ready:
                    return self._send(503, {"error": "正在打开归档，请稍候", "detail": STORE.err})
                return self._send(200, STORE.bullet_field_options())
            if p == "/api/explosives":
                if not STORE.ready:
                    return self._send(503, {"error": "正在打开归档，请稍候", "detail": STORE.err})
                return self._send(200, STORE.explosives_page())
            if p == "/api/overheat":
                if not STORE.ready:
                    return self._send(503, {"error": "正在打开归档，请稍候", "detail": STORE.err})
                return self._send(200, STORE.overheat_page())
            if p == "/api/ammo-library":
                if STORE.busy:
                    return self._send(503, {"error": "正在安装，稍等（打包中不能读归档）"})
                return self._send(200, STORE.ammo_library(), gzip_ok=True)
            if p == "/api/ammo-catalog":
                if STORE.busy:
                    return self._send(503, {"error": "正在安装，稍等（打包中不能读归档）"})
                return self._send(200, STORE.ammo_catalog(), gzip_ok=True)
            if p == "/api/flag/list":
                # 只读：全部可用国旗清单（86 面 = 10 主国家 + 76 面子国家 / 历史国旗）。
                # 名称来自 lang/menu_options.csv 的 country_<code> 行；供「设置 → 科技树背景旗」选择器用。
                if STORE.busy:
                    return self._send(503, {"error": "正在安装，稍等（打包中不能读归档）"})
                return self._send(200, STORE.flag_names(), gzip_ok=True)
            if p.startswith("/api/flag/"):
                # 只读：国旗图（科技树背景旗 / 对比器「选国家」卡片）。读游戏归档原图，绝不写任何数据。
                # <code> 可为 10 主国家（usa/germany/…）或归档里任意子国家 / 历史国旗（germany_empire/russia/…）。
                # ?kind=bg → 国卡上半部分主视觉（官方 new_rank_<c> 800×400 横幅，缺的依次退回
                #             first_battle_<c> / country_<c>_controls_help；仅对 10 主国家可用）
                if STORE.busy:
                    return self._send(503, {"error": "正在安装，稍等（打包中不能读归档）"})
                _code = p[len("/api/flag/"):].strip().lower()
                _qs = parse_qs(urlparse(self.path).query)
                _kind = (_qs.get("kind") or ["flag"])[0].strip().lower()
                if _kind == "bg":
                    _data, _mime, _used = STORE.country_bg_bytes(_code)
                else:
                    _data, _mime = STORE.flag_bytes(_code)
                if _data is None:
                    return self._send(404, {"error": str(_mime)})
                return self._send(200, _data, _mime)
            if p == "/api/ammo-detail":
                # 只读：单份武器 blk 的完整明细（「弹药 / 弹道对比器」用）。
                # 这里只 LOAD 归档 + 返回 JSON，绝不写 aces、不产生 change kind。
                if STORE.busy:
                    return self._send(503, {"error": "正在安装，稍等（打包中不能读归档）"})
                qs = parse_qs(urlparse(self.path).query)
                _blk = (qs.get("blk") or [""])[0].strip()
                if not _blk:
                    return self._send(400, {"error": "缺少 blk 参数"})
                return self._send(200, STORE.ammo_detail(_blk), gzip_ok=True)
            if p == "/api/slope-effect":
                # 只读：游戏 slope_effect.blk（对比器「转正」模型用）
                if not STORE.ready:
                    return self._send(503, {"error": "正在打开归档，请稍候", "detail": STORE.err})
                if STORE.busy:
                    return self._send(503, {"error": "正在安装，稍等（打包中不能读归档）"})
                return self._send(200, STORE.slope_effect(), gzip_ok=True)
            if p == "/api/rack-library":
                if STORE.busy:
                    return self._send(503, {"error": "正在安装，稍等（打包中不能读归档）"})
                return self._send(200, STORE.rack_library(), gzip_ok=True)
            if p.startswith("/api/tank/"):
                if STORE.busy:
                    return self._send(503, {"error": "正在安装，稍等（打包中不能读归档）"})
                return self._send(200, STORE.tank_page(p[len("/api/tank/"):]))
            if p.startswith("/api/export/"):
                if STORE.busy:
                    return self._send(503, {"error": "正在安装，稍等（打包中不能读归档）"})
                uid = p[len("/api/export/"):]
                try:
                    rep = STORE.export_page(uid)
                except Exception as e:
                    return self._send(422, {"error": "导出失败：" + str(e)})
                fname = f"{uid}.xlsx"
                return self._send(200, rep["xlsx"],
                                  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                  extra_headers={"Content-Disposition": f'attachment; filename="{fname}"'})
            if p.startswith("/api/unit/"):        # 兼容旧地址
                if STORE.busy:
                    return self._send(503, {"error": "正在安装，稍等"})
                return self._send(200, STORE.tank_page(p[len("/api/unit/"):]))
            if p.startswith("/api/ammo/"):
                if STORE.busy:
                    return self._send(503, {"error": "正在安装，稍等"})
                return self._send(200, STORE.ammo_page(p[len("/api/ammo/"):]))
            if p.startswith("/api/radar-simple/"):
                if STORE.busy:
                    return self._send(503, {"error": "正在安装，稍等"})
                unit = p[len("/api/radar-simple/"):]
                q = parse_qs(urlparse(self.path).query)
                params = {}
                for k in ("searchRange", "scanPeriod", "sector", "displayRange", "targets"):
                    if q.get(k):
                        params[k] = q[k][0]
                try:
                    return self._send(200, STORE._kind_radar_simple(
                        {"unit": unit, "params": params, "dryRun": True}))
                except Exception as e:
                    return self._send(422, {"error": str(e)})
            if p.startswith("/api/air-simple/"):
                if STORE.busy:
                    return self._send(503, {"error": "正在安装，稍等"})
                unit = p[len("/api/air-simple/"):]
                q = parse_qs(urlparse(self.path).query)
                params = {}
                for k in ("maneuver", "stability", "speed", "strength"):
                    if q.get(k):
                        params[k] = q[k][0]
                try:
                    return self._send(200, STORE._kind_air_simple(
                        {"unit": unit, "params": params, "dryRun": True}))
                except Exception as e:
                    return self._send(422, {"error": str(e)})
            if p.startswith("/api/air/"):
                if STORE.busy:
                    return self._send(503, {"error": "正在安装，稍等"})
                return self._send(200, STORE.air_page(p[len("/api/air/"):]))
            if p.startswith("/api/electronics/"):
                if STORE.busy:
                    return self._send(503, {"error": "正在安装，稍等"})
                return self._send(200, STORE.electronics_page(p[len("/api/electronics/"):]))
            if p.startswith("/api/devices/"):
                if STORE.busy:
                    return self._send(503, {"error": "正在安装，稍等"})
                return self._send(200, STORE.devices_page(p[len("/api/devices/"):]))
            if p.startswith("/api/avionics/"):
                if STORE.busy:
                    return self._send(503, {"error": "正在安装，稍等"})
                return self._send(200, STORE.avionics_page(p[len("/api/avionics/"):]))
            if p.startswith("/api/aps/"):
                if STORE.busy:
                    return self._send(503, {"error": "正在安装，稍等"})
                return self._send(200, STORE.aps_page(p[len("/api/aps/"):]))
            if p.startswith("/api/airhardpoints/"):
                if STORE.busy:
                    return self._send(503, {"error": "正在安装，稍等"})
                return self._send(200, STORE.air_hardpoint_page(p[len("/api/airhardpoints/"):]))
            if p.startswith("/api/mesh/"):
                # 按需解码这一台载具的 3D 网格（几何 LRU 4 份 + 响应字节缓存 16 份）
                #   /api/mesh/<unit>          伤害模型 + 车身底图
                #   /api/mesh/<unit>?xray=1   再加 X 光模型（内部模块 / 发动机）
                if STORE.busy:
                    return self._send(503, {"error": "正在安装，稍等（打包中不能读归档）"})
                unit = p[len("/api/mesh/"):]
                q = parse_qs(urlparse(self.path).query)
                use_xray = str((q.get("xray") or ["0"])[0]).lower() in ("1", "true", "yes", "on")
                key = unit + ("|xray" if use_xray else "")
                gz = MESH.cached_response(key)
                if gz is None:
                    page = STORE.tank_page(unit)
                    try:
                        _origin = STORE._mesh_origin(unit, page.get("kind") if isinstance(page, dict) else "")
                        out = MESH.mesh_for(unit, page, use_xray=use_xray, origin=_origin)
                    except Exception as e:
                        return self._send(422, {"error": "模型解码失败：" + str(e),
                                                "unit": unit,
                                                "model": page.get("model"),
                                                "trace": traceback.format_exc()[-1200:]})
                    try:
                        if str((page or {}).get("kind") or "") in ("air", "helicopter"):
                            out["structure"] = MESH.air_structure(unit, page)
                            MESH.append_structure(out, out["structure"])
                            MESH.air_visual_categories(out)
                    except Exception as e:
                        note(f"飞机骨架结构件失败 {unit}: {e!r}")
                    st = out["stats"]
                    lay = st.get("layers") or {}
                    note("3D 网格 %s%s：%d 顶点 / %d 三角形 / %d 子块 / 命中 %d / 层 %s / 残骸 %d(藏 %d)（%s）"
                         % (unit, " +X光" if use_xray else "", st["vertices"], st["triangles"],
                            len(out["submeshes"]), st["matched"],
                            "/".join("%s%d" % (k, lay.get(k, 0)) for k in ("outer", "hull", "inner", "other")),
                            st.get("destroyed", 0), st.get("hiddenByDefault", 0),
                            "缓存" if out["cached"] else "%d ms" % out["elapsedMs"]))
                    body = json.dumps(out, ensure_ascii=False, default=str).encode("utf-8")
                    gz = gzip.compress(body, 6)
                    MESH.cache_response(key, gz)
                return self._send_gz(gz)
            if p == "/api/meshinfo":
                return self._send(200, MESH.cache_info())
            if p == "/api/backups":
                # 总量要按「全部备份」算，不能被展示条数（40）截断
                rows_all = W.backups(limit=100000)
                total = sum(int(r.get("size") or 0) for r in rows_all)
                return self._send(200, {"items": rows_all[:40], "count": len(rows_all),
                                        "totalBytes": total,
                                        "keep": W.BACKUP_KEEP, "maxMb": W.BACKUP_MAX_MB,
                                        "dir": str(W.GAME / "work")})
            if p == "/api/errors":
                # 只读：最近若干行内部错误日志（「设置 → 查看错误日志」用）
                qs2 = parse_qs(urlparse(self.path).query)
                lim = (qs2.get("limit") or ["120"])[0]
                try:
                    lim = int(lim)
                except Exception:
                    lim = 120
                return self._send(200, {"ok": True, "file": ERRLOG.name,
                                        "exists": ERRLOG.is_file(),
                                        "lines": read_error_log_tail(lim)})
            if p == "/api/update/check":
                # 便捷更新：只读检查 GitHub 最新版本号，和本地 TOOL_VERSION 比（带 60s 内存缓存）
                if UP is None:
                    return self._send(200, {"ok": False, "current": W.TOOL_VERSION,
                                            "latest": None, "hasUpdate": False,
                                            "latestNewer": False, "source": None,
                                            "verified": False, "note": None,
                                            "error": "更新模块不可用：%s" % (_UPDATER_IMPORT_ERR or "未加载")})
                return self._send(200, UP.check_update_cached(W.TOOL_VERSION))
            return self._send(404, {"error": "not found"})
        except KeyError as e:
            return self._send(404, {"error": str(e)})
        except Exception as e:
            return self._internal_error(e)

    # ---------------- POST
    def do_POST(self):
        # ---- CSRF 防护：写接口只接受「同源页面」或「没有 Origin 的本地脚本/curl」
        # 跨域网页能用 text/plain 发"简单请求"绕过 CORS 预检，所以两道都要查：
        if not self._is_same_origin():
            return self._send(403, {"error": "跨域写入被拒绝（同源校验失败：Origin / Sec-Fetch-Site 不是本机页面）"})
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ctype != "application/json":
            return self._send(415, {"error": "Content-Type 必须是 application/json（拒绝 text/plain 等简单请求）"})
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except Exception:
            n = 0
        if n > 64 * 1024 * 1024:
            return self._send(413, {"error": "请求体过大"})
        raw = self.rfile.read(n).decode("utf-8", "replace") if n else "{}"
        try:
            payload = json.loads(raw or "{}")
        except Exception:
            return self._send(400, {"error": "bad json"})
        p = urlparse(self.path).path
        try:
            if p == "/api/fix_acl":
                """修复 aces/char/lang 权限；顺手尝试重开归档（P0-4 的「修权限 / 重开归档」入口）。"""
                acl = {}
                try:
                    acl = self._repair_aces_acl_now() if hasattr(self, "_repair_aces_acl_now") else {}
                except Exception as e:
                    acl = {"error": repr(e)}
                reloaded = None
                reopen_err = None
                if not STORE.ready:
                    try:
                        STORE._reopen_after_install()
                        reloaded = True
                    except Exception as e:
                        reloaded = False
                        reopen_err = repr(e)
                return self._send(200, {"ok": bool(STORE.ready), "acl": acl,
                                        "reloaded": reloaded, "reopenError": reopen_err,
                                        "ready": STORE.ready,
                                        "msg": ("已修复权限并重开归档" if STORE.ready
                                                else "权限已尝试修复，但归档仍打不开（见 reopenError）")})
            if p == "/api/launch_game":
                """一键启动游戏：已运行 → 切前台；未运行 → 检查 aces 可读性 → 启动 exe。
                四种情况分别返回 state: already_running / launched / acl_need_fix / no_exe。
                """
                pid, img = _game_running_pid()
                if pid:
                    front = _bring_window_to_front(pid)
                    return self._send(200, {"ok": True, "state": "already_running",
                                            "pid": pid, "image": img, "front": front,
                                            "msg": "游戏已经在运行（%s，pid %s），已尝试切到前台" % (img, pid)})
                if not _aces_readable():
                    fix = _try_fix_acl()
                    if not _aces_readable():
                        return self._send(200, {"ok": False, "state": "acl_need_fix",
                                                "error": "aces.vromfs.bin 当前用户读不了，游戏启动会报资源错误",
                                                "fix": fix,
                                                "hint": "请用管理员运行工具目录下的「修复aces权限.cmd」，再点启动游戏"})
                exe = _game_exe_path()
                if exe is None:
                    return self._send(200, {"ok": False, "state": "no_exe",
                                            "error": "游戏目录里找不到 WarThunderOffline.exe / aces.exe",
                                            "game": str(W.GAME)})
                try:
                    proc = subprocess.Popen([str(exe)], cwd=str(Path(W.GAME)),
                                            creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
                except OSError as e:
                    # 实测：WarThunderOffline.exe 的清单是 requireAdministrator，非管理员直接拉起会
                    # WinError 740（"请求的操作需要提升"）→ 改用 UAC 提权启动（玩家点「是」即可）。
                    if getattr(e, "winerror", None) == 740:
                        try:
                            ps = ("Start-Process -FilePath '%s' -WorkingDirectory '%s' -Verb RunAs"
                                  % (str(exe).replace("'", "''"), str(Path(W.GAME)).replace("'", "''")))
                            r2 = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                                                 "-Command", ps], capture_output=True, timeout=60,
                                                encoding="utf-8", errors="replace")
                            if r2.returncode == 0:
                                note("启动游戏（UAC 提权）：" + str(exe))
                                return self._send(200, {"ok": True, "state": "launched",
                                                        "elevated": True, "pid": None,
                                                        "exe": str(exe), "game": str(W.GAME),
                                                        "msg": "已请求管理员权限启动游戏（请在 UAC 弹窗点「是」）"})
                        except Exception:
                            pass
                        return self._send(200, {"ok": False, "state": "launch_failed",
                                                "error": "游戏需要管理员权限，提权启动也被取消/失败",
                                                "hint": "右键工具「以管理员身份运行」后，再点「启动游戏」",
                                                "exe": str(exe)})
                    return self._send(200, {"ok": False, "state": "launch_failed",
                                            "error": "启动失败：%s" % e, "exe": str(exe)})
                note("启动游戏：" + str(exe) + "（pid " + str(proc.pid) + "）")
                return self._send(200, {"ok": True, "state": "launched",
                                        "pid": proc.pid, "exe": str(exe), "game": str(W.GAME),
                                        "msg": "已启动游戏"})
            if p == "/api/shutdown":
                # 网页里的「停止」按钮：结束本工具进程（延迟退出，先让响应发出去）。
                # 只允许 POST（GET 在 do_GET 里返回 405）——GET 不该产生副作用。
                def _shutdown():
                    time.sleep(0.4)
                    os._exit(0)
                threading.Thread(target=_shutdown, daemon=True).start()
                return self._send(200, {"ok": True, "msg": "正在停止 WT 改模工具…"})
            if p == "/api/config":
                ok, msg = gameloc.set_game(payload.get("gamePath"))
                return self._send(200, {"ok": ok, "message": msg,
                                        "restartRequired": True if ok else False})
            if p == "/api/pending":
                # 待改动明细的「撤销」：只动内存（Package.edited），不写任何游戏文件。
                if not STORE.ready:
                    return self._send(503, {"ok": False, **self._not_ready_payload()})
                if STORE.busy:
                    return self._send(409, {"error": "任务进行中：" + STORE.busy})
                action = payload.get("action") or "revert"
                if action == "revert":
                    rid = str(payload.get("id") or "")
                    if not rid:
                        return self._send(400, {"error": "缺少 id"})
                    try:
                        return self._send(200, STORE.revert_pending(rid))
                    except KeyError as e:
                        return self._send(404, {"error": str(e)})
                return self._send(400, {"error": "unknown action"})
            if p == "/api/save":
                if not STORE.ready:
                    return self._send(503, {"ok": False, **self._not_ready_payload()})
                if not STORE.integrity_ok:
                    return self._send(403, {"error": "文件已损坏：" + STORE.integrity_msg})
                # 双保险（P0-1）：装机/回滚进行中不接受新改动——apply 会改内存树，
                # 而装机正在用它打包，边装边改会产出「容器与清单不一致」的坏档。
                if STORE.busy:
                    return self._send(409, {"error": "任务进行中：" + STORE.busy + "，请等它结束"})
                rep = STORE.apply(payload)
                try:
                    rep["touched"] = STORE.touched_groups(payload.get("changes") or [])
                except Exception:
                    rep["touched"] = []
                if payload.get("install") and rep["ok"]:
                    if any(pk.edited for pk in STORE.packages):
                        rep["install"] = STORE.install(payload.get("tag") or "webtool")
                    else:
                        # 只有直接改明文 JSON 的改动（如分房权重 BR）：已直接落盘，无需打包安装
                        mods = STORE.mods_pending_state()
                        if mods.get("pending"):
                            rep["install"] = {
                                "ok": True, "direct": True, "modsOnly": True, "mods": mods,
                                "note": ("Mod/ 目录（跨国/自定义副本）已写入，本次没有需要打包的容器改动；"
                                         "完全退出游戏再启动，游戏会自动 prepare_mods + 重建资源。")}
                        else:
                            rep["install"] = {"ok": True, "direct": True,
                                              "note": "权重等字段已直接写入 unit-catalog.json，无需打包安装"}
                rep["mods"] = STORE.mods_pending_state()
                return self._send(200, rep)
            if p == "/api/install":
                if not STORE.ready:
                    return self._send(503, {"ok": False, **self._not_ready_payload()})
                if not STORE.integrity_ok:
                    return self._send(403, {"error": "文件已损坏：" + STORE.integrity_msg})
                if STORE.busy:
                    return self._send(409, {"error": "已有任务在跑：" + STORE.busy})
                if not any(pk.edited for pk in STORE.packages):
                    mods = STORE.mods_pending_state()
                    if mods.get("pending"):
                        # 只有 Mod/ 目录改动：不经过 aces/char，游戏启动时自己重建；不能当错误。
                        return self._send(200, {"ok": True, "modsOnly": True, "mods": mods,
                                                "note": ("跨国/自定义副本已写进 Mod/ 目录，"
                                                         "无需安装；完全退出游戏再启动即可自动生效。")})
                    return self._send(400, {"error": "没有待写入的改动"})
                rep = STORE.install(payload.get("tag") or "webtool")
                rep["mods"] = STORE.mods_pending_state()
                return self._send(200, rep)
            if p == "/api/restore":
                if STORE.busy:
                    return self._send(409, {"error": "任务进行中"})
                try:
                    rep = W.restore(payload.get("dir") or "")
                except FileNotFoundError as e:
                    return self._send(404, {"error": "备份目录不存在：%s" % e})
                except ValueError as e:
                    # 备份校验不通过（版本不符 / 摘要不符 / 缺校验信息）——拒绝回滚，别写坏客户端
                    return self._send(422, {"error": str(e)})
                if rep.get("rolledBack"):
                    # 恢复过程/恢复后校验失败 → restore() 已自动回滚整单，客户端保持恢复前状态
                    note("恢复失败，已自动回滚整单：" + str(rep.get("error") or "")[:300]
                         + " ← " + (payload.get("dir") or ""))
                else:
                    note(("回滚成功 " if rep["ok"] else "回滚后完整性异常 ")
                         + (payload.get("dir") or "")
                         + (("（" + rep["note"] + "）") if rep.get("note") else ""))
                for pk in STORE.packages:
                    pk.close()
                    pk.edited.clear()
                    pk._trees.clear()
                STORE.ready = False
                STORE.boot()
                return self._send(200, rep)
            if p == "/api/backups/cleanup":
                # P1-3：清理旧备份（保留最近 N 份 + 总量上限），避免 work/_before-* 无限膨胀
                if STORE.busy:
                    return self._send(409, {"error": "任务进行中"})
                keep = payload.get("keep")
                max_mb = payload.get("maxMb")
                pr = W.prune_backups(keep=keep, max_mb=max_mb)
                note("清理旧备份：删除 %d 份，释放 %.1f MB，剩余 %d 份 / %.1f MB"
                     % (len(pr["removed"]), pr["freedBytes"] / 1048576.0,
                        pr["kept"], pr["totalBytes"] / 1048576.0))
                return self._send(200, {"ok": True, **pr})
            if p == "/api/reload":
                # 丢弃内存改动，重新打开归档（改了别的工具后刷新用）
                if STORE.busy:
                    return self._send(409, {"error": "任务进行中"})
                for pk in STORE.packages:
                    pk.close()
                    pk.edited.clear()
                    pk._trees.clear()
                STORE.ready = False
                STORE.boot()
                return self._send(200, {"ok": True})
            if p == "/api/cross-mod":
                action = payload.get("action")
                if action == "add":
                    rep = STORE._cross_mod_add(
                        payload.get("base") or "", payload.get("country") or "",
                        payload.get("gold"), payload.get("displayName") or "")
                    return self._send(200, rep)
                if action == "remove":
                    rep = STORE._cross_mod_remove(payload.get("id") or "")
                    return self._send(200, rep)
                if action == "duplicate":
                    # 复制载具：在本国高级载具栏复制 N 份
                    rep = STORE._cross_mod_duplicate(
                        payload.get("unit") or "", payload.get("count"),
                        payload.get("gold"))
                    return self._send(200, rep)
                if action == "hidden-batch":
                    # 隐藏载具（无 shopGroup）批量进高级栏；默认 dry-run
                    rep = STORE._cross_mod_add_hidden(
                        include_props=bool(payload.get("includeProps")),
                        write=bool(payload.get("write")),
                        gold=payload.get("gold"))
                    return self._send(200, rep)
                return self._send(400, {"error": "unknown action"})
            if p == "/api/modification-sync/unpollute":
                if not STORE.ready:
                    return self._send(503, {"ok": False, "error": "正在打开归档，请稍候"})
                _u = str(payload.get("unit") or "")
                try:
                    _off = int(payload.get("offset") or 0)
                    _lim = int(payload.get("limit") or 0)
                except Exception:
                    _off, _lim = 0, 0
                if _u:
                    return self._send(200, STORE.modification_unpollute([_u]))
                return self._send(200, STORE.modification_unpollute(None, _off, _lim))
            if p == "/api/modification-sync/repair-all":
                if not STORE.ready:
                    return self._send(503, {"ok": False, "error": "正在打开归档，请稍候"})
                try:
                    _off = int(payload.get("offset") or 0)
                    _lim = int(payload.get("limit") or 0)
                except Exception:
                    _off, _lim = 0, 0
                return self._send(200, STORE.modification_repair_all(_off, _lim))
            if p == "/api/modification-sync/catalog-repair":
                if not STORE.ready:
                    return self._send(503, {"ok": False, "error": "正在打开归档，请稍候"})
                return self._send(200, STORE.catalog_repair())
            if p == "/api/modification-sync/repair":
                if not STORE.ready:
                    return self._send(503, {"ok": False, "error": "正在打开归档，请稍候"})
                u = str(payload.get("unit") or "")
                if not u:
                    return self._send(400, {"ok": False, "error": "缺 unit"})
                return self._send(200, {"ok": True, **STORE._sync_tool_modifications([u])})
            if p == "/api/backend-catalogs/repair":
                if not STORE.ready:
                    return self._send(503, {"ok": False, **self._not_ready_payload()})
                if STORE.busy:
                    return self._send(409, {"error": "任务进行中：" + STORE.busy})
                try:
                    return self._send(200, STORE.backend_catalogs_repair())
                except Exception as e:
                    return self._send(500, {"ok": False, "error": str(e)})
            if p == "/api/noloadoutbr":
                # 便捷开关：解除「挂载超过权重」限制（写游戏 backend 补丁 + Mod/noloadoutbr + config）
                if STORE.busy:
                    return self._send(409, {"error": "已有任务在跑：" + STORE.busy})
                on = payload.get("on")
                if type(on) is not bool:
                    return self._send(400, {"error": "缺少 on: true/false"})
                rep = STORE.noloadoutbr_set(on)
                return self._send(200, rep)
            if p == "/api/aces-fix":
                # aces 权限：apply=注入重建脚本补丁 / restore=还原 / repair=立即修当前两份 aces
                if STORE.busy:
                    return self._send(409, {"error": "已有任务在跑：" + STORE.busy})
                rep = STORE.aces_fix_action(payload.get("action") or "repair")
                return self._send(200, rep)
            if p == "/api/update/apply":
                # 便捷更新：一键自更新（备份 → 替换 → 校验 → 失败回滚）。
                # dryRun=true 只下载+解压+出替换清单，不动本地文件（预览用）。
                if UP is None:
                    return self._send(200, {"ok": False,
                                            "error": "更新模块不可用：%s" % (_UPDATER_IMPORT_ERR or "未加载")})
                if STORE.busy:
                    return self._send(409, {"error": "任务进行中：" + STORE.busy + "，请等它结束"})
                dry_run = bool(payload.get("dryRun"))
                try:
                    rep = UP.apply_update(W.TOOL_VERSION, dry_run=dry_run)
                    if rep.get("ok") and not rep.get("dryRun"):
                        note("便捷更新：%s（备份 %s，替换 %d 个文件）"
                             % (rep.get("message") or "成功", rep.get("backupDir") or "?",
                                len(rep.get("replaced") or [])))
                    return self._send(200, rep)
                except Exception as e:
                    return self._internal_error(e)
            return self._send(404, {"error": "not found"})
        except KeyError as e:
            return self._send(404, {"error": str(e)})
        except Exception as e:
            return self._internal_error(e)


def already_running():
    """端口上已经有本工具的服务？有就直接退出，避免第二个实例抢端口
    （Windows 上 SO_REUSEADDR 允许重复绑定，抢了端口会出现"两个服务轮 answering"的怪象）。

    **必须解析 JSON 看 ready 的真值**：以前用 `b'"ready"' in body` 匹配的是键名，
    boot 死掉（ready:false）的僵尸进程也被当成「已在运行」→ 用户重启无门，只能手动杀进程（P0-4）。
    僵尸进程判定为「没在运行」→ 正常起第二个实例；不过端口已被占会 bind 失败，
    所以下面再兜一层：端口被占且对方不是本工具（ready 不为 true）时，提示用户手动处理并退出。
    """
    import urllib.request
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/status", timeout=2) as f:
            raw = f.read(262144)
    except Exception:
        return False
    try:
        st = json.loads(raw.decode("utf-8", "replace") or "{}")
    except Exception:
        return False
    return st.get("ready") is True


def main():
    if already_running():
        print(f"端口 {PORT} 上已有一个 WT 改模工具在跑，本进程退出（直接开浏览器即可）。")
        note(f"端口 {PORT} 已被占用：已有本工具实例在跑（ready=true），本进程退出")
        return
    note(f"服务启动 http://127.0.0.1:{PORT}  （工作根 {W.WT_HOME}）")
    def _boot_retry():
        # 启动期 boot 也带重试：游戏正在重建资源时会短暂锁 aces.vromfs.bin，
        # 单次 boot 失败就永久报「启动失败」会让徽标卡死；重试间隙清 err → 徽标显示「读取游戏数据…」。
        for attempt in (1, 2, 3):
            STORE.boot()
            if STORE.ready:
                return
            if attempt < 3:
                STORE.err = None
                time.sleep(1.0)
        if not STORE.ready:
            note("启动失败：重试 3 次后仍未就绪")
    threading.Thread(target=_boot_retry, daemon=True).start()
    def _refresh_proc():
        # 后台线程刷新进程状态：把 tasklist 子进程从 /api/status 的同步路径里挪出来，
        # 保证 /api/status 恒快（不会被游戏重建资源时的慢 tasklist 拖超时 → 徽标横跳）。
        while True:
            try:
                STORE._proc_cache = (time.time(), W.proc_running("aces.exe"))
                STORE._python_cache = (time.time(), W.python_running())
            except Exception:
                pass
            time.sleep(5.0)
    threading.Thread(target=_refresh_proc, daemon=True).start()
    try:
        class _QuietServer(ThreadingHTTPServer):
            def handle_error(self, request, client_address):
                exc = sys.exc_info()[1] if sys else None
                if isinstance(exc, (ConnectionResetError, ConnectionAbortedError, BrokenPipeError)):
                    return   # 浏览器掐断连接是正常现象，静默，不刷 traceback
                super().handle_error(request, client_address)
        srv = _QuietServer(("127.0.0.1", PORT), Handler)
    except OSError as e:
        # 端口被占但 /api/status 不是 ready（多半是 boot 挂掉的僵尸进程，见 P0-4）：
        # 以前这里直接抛 traceback 退出，玩家看到闪退、又不知道谁占着端口。
        print(f"启动失败：端口 {PORT} 已被占用（{e}）。\n"
              f"可能是上一个工具进程没退干净（隐藏窗口）。请先运行「停止.bat」，"
              f"或到任务管理器结束占用该端口的 python.exe，再重新启动。")
        note(f"启动失败：端口 {PORT} 被占用 {e}")
        return
    srv.daemon_threads = True
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
