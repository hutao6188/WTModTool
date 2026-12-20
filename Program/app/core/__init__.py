# -*- coding: utf-8 -*-
"""app/core 包入口（R3a）：显式 re-export 原来的 app/core.py 全部名字。

保持 `from app.core import X` / `from ..core import X` 完全可用（namespace 只增不减）。
"""
from .paths import (  # noqa: F401
    AV, BC, BaseHTTPRequestHandler, Bool, DEV, Float, GAME_EXE_CANDIDATES, GAME_PROC_NAMES,
    INTEG, Int, LOGGER, LOG_DIR, LOG_FILE, MESH, MESH_CACHE_LIMIT, MSG, N, Name, PORT,
    PROGRAM_DIR, Path, ROOT, RotatingFileHandler, SYNC, Str, TOOL_DIR, ThreadingHTTPServer,
    UNIT_IMG_DIR, UP, W, _ACES_ACL_FUNC, _ACES_ACL_MARK, _APP_DIR, _DYN_BR_BLOCK, _DYN_BR_MARK,
    _FAVICON_SVG, _GAME_EXE_NAMES, _GRP_NAMES_CACHE, _SYNC_BG, _SyncState, _UPDATER_IMPORT_ERR,
    _aces_readable, _acl_readable, _acl_run, _backup_once, _bring_window_to_front,
    _collect_field_options, _compile_check, _game_exe_path, _game_running_pid, _in_bg_sync,
    _patch_mechanics_key, _patch_rebuild_aces_acl, _patch_validate_loadout, _pick_port,
    _proc_pid_by_name, _read_members, _try_fix_acl, _unpatch_mechanics_key,
    _unpatch_rebuild_aces_acl, _unpatch_validate_loadout, check_game_running,
    check_other_python, copy, gameloc, gzip, hashlib, json, logging, math, note, os, parse_qs,
    re, repair_acl_files, shutil, struct, subprocess, sys, threading, time, traceback, unquote,
    urlparse,
)
from .log import (  # noqa: F401
    API_DEBUG, ERRLOG, ERRLOG_MAX, _I18N_CACHE, _err_id, _i18n_tables, _log_ja, _log_lang,
    _wm_ja, _wm_lang, api_error_payload, log_exception, read_error_log_tail,
)
from .text import (  # noqa: F401
    _common_prefix_len, _fmt, _normalize_ammo_mod_entry, _normalize_elec_entry, _read_text_file,
    _write_bytes_atomic, _write_text_atomic,
    _ci_key,
    _ci_merge,
    GLOSSARY_FILE, DOMAINS, TIERS, REQUIRED, validate_glossary, load_glossary, find_entries,
)
from .cache import (  # noqa: F401
    CACHE_DIR, CACHE_VER, ITEM_VER, MEMBER_VER, _IMG_CACHE, _SERVER_SIG, _archive_fp,
    _archive_readable, _cache_drop, _cache_load, _cache_load_any, _cache_save, _is_edited,
    _server_code_sig, _stat_sig, _variants_sig,
)
from .blk import (  # noqa: F401
    BOMB_FLAG_CN, BOMB_FLAG_ORDER, _MISS, _ammo_key_from_blk, _bomb_category, _bomb_class,
    _bomb_node, _p_field, _p_file_delta, _p_leaves, _p_plain, _p_public_row, _p_rid, _p_same,
    _ship_blk_flags,
    _unwrap_blk,
    _blk_leaf_num,
    _blk_plain,
    _blk_text,
    _same_blk,
    _set_float_checked,
    _set_int_checked,
    _set_str_checked,
    _set_bool_checked,
)
from .units import (  # noqa: F401
    AMMO_COUNTRY_PREFIX, AMMO_COUNTRY_RE, AMMO_USER_RE, BRANCH_BY_CLASS, COUNTRY, COUNTRY_CN,
    COUNTRY_IDS, COUNTRY_ORDER, EXP_CLASS_CN, FIELD_RANGES, HIDDEN_BAD_PRE, HIDDEN_BAD_SUB,
    HIDDEN_PROP_KW, JUNK_UNIT_PREFIXES, JUNK_UNIT_SUBSTR, KIND_CN, NAVY_PREFIX, NEW_UNIT_DAYS,
    PLACEHOLDER_PREFIXES, REAL_COUNTRIES, SHIP_COASTAL_KW, SHIP_OCEAN_KW, SHOP_GROUP_ORDER,
    SUB_ID_HINTS, TYPE_CN, UNITTAG_TYPE_CN, _CATALOG, _MAX_NUM, _air_section,
    _disambiguate_unit_names, _is_new_unit, _load_catalog, _unittag_classify, _unittag_country,
    _unittag_ts, _validate_change, ammo_country, cls_of_type, country_of, find_unit_image,
    is_junk_unit, is_placeholder_unit, ship_classify, unit_is_submarine, wpcost_weapon_key,
)
from .catalog import (  # noqa: F401
    AIR_DOCS, BRM_MAX, BRM_MIN, BRM_MODES, BRM_SUBS, BR_WPC_FIELDS, CATALOG_FILE,
    COUNTRY_MANIFEST, CROSS_MANIFEST, ELECTRONICS, ELECTRONICS_NOTE, FIELD_DOCS, _CATALOG_ORIG,
    _DEVICE_WPCOST_KEY, _ELEC_KEYS, _LEGACY_MOD_ALIASES, _br_to_economic_rank, _catalog_br,
    _catalog_invalidate, _catalog_original, _cls_from_catalog, _wpcost_unit_node,
    _write_catalog_br, _write_catalog_copy, _write_store_pack, _write_wpcost_br,
)
from .guns import (  # noqa: F401
    LO_C, LO_DENSITY_STANDARD, LO_D_MAX_MM, LO_D_MIN_MM, LO_K, LO_LD_MAX, LO_LD_MIN, LO_LIMITS,
    LO_MATERIAL_CN, LO_MATERIAL_DENSITY, LO_MAX_WORKING_LENGTH, LO_SPEED_MAX, LO_SPEED_MIN,
    LO_WL_MAX, LO_WL_MIN, _WORKER_PKG, _gun_shell_records, _mp_parse_guns,
    _mp_scan_field_options, _mp_worker_init, _parse_guns_parallel, _parse_guns_serial,
    _pool_map, lo_penetration,
)
from .presets import (  # noqa: F401
    PRESET_BLK_PREFIX, PRESET_IMAGE, _PRESET_EMPTY_REL, _PRESET_NAME_RE, _PRESET_STRIP,
    _preset_ammo_masks, _preset_base_mask, _preset_blk_dir, _preset_default_group,
    _preset_empty_tree, _preset_entries, _preset_entry_by_name, _preset_groups,
    _preset_is_group, _preset_mask_of, _preset_new_sum_weapons, _preset_new_weapon,
    _preset_slot_valid, _preset_sum_weapons_template, _preset_validate_name,
    _preset_weapon_match, _preset_weapon_template, _preset_weapons,
)

from . import paths as _m_paths  # noqa: F401  (条件导出兜底)  
_APP_CORE_CONDITIONAL = {
    '_m_paths': ('RotatingFileHandler', '_gl', '_import_err', '_is_gamenotfound', '_lh', '_msg', '_tb', '_up_err', 'logging'),
}
for _mod_name, _names in _APP_CORE_CONDITIONAL.items():
    _mod = globals()[_mod_name]
    for _n in _names:
        try:
            globals()[_n] = getattr(_mod, _n)
        except AttributeError:      # 失败分支才有的名字，原本就没有
            pass

