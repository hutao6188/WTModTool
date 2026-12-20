# -*- coding: utf-8 -*-
"""store 服务门面（R1a）：把 Store 的 82 个裸访问属性收成 8 个有名字的服务。

约束（lead 裁定）：**不许 misc 兜底、不许裸访问**；每个属性要么进一个具名服务方法，
要么（纯工具函数）下沉到 app/core 叶子层。`_kind_*` 是分发适配层，不算依赖面。

本文件只做**委托**（1:1 薄方法，透传 *args/**kwargs）；R1b 逐域改 kinds 时可再按
调用模式把薄方法合并（如 cross_load/cross_save/cross_find → cross()）。
"""

from ..core import _blk_leaf_num, _unwrap_blk  # R3b：纯函数已下沉到 app/core/blk.py


class PkgService:
    """包/成员读写（aces/char/lang 包、blk 解包与叶子数）。"""

    __slots__ = ("_store",)

    def __init__(self, store):
        self._store = store

    @property
    def aces(self):
        """原 store.aces。"""
        return self._store.aces


    def blk_leaf_num(self, *args, **kwargs):
        """原 store._blk_leaf_num(*args, **kwargs)。"""
        return _blk_leaf_num(*args, **kwargs)


    @property
    def char(self):
        """原 store.char。"""
        return self._store.char


    def unwrap_blk(self, *args, **kwargs):
        """原 store._unwrap_blk(*args, **kwargs)。"""
        return _unwrap_blk(*args, **kwargs)



class UnitService:
    """载具数据（unit blk 树、路径、wpcost 键、fm/发动机/传感器）。"""

    __slots__ = ("_store",)

    def __init__(self, store):
        self._store = store

    def effective_sensors(self, *args, **kwargs):
        """原 store._unit_effective_sensors(*args, **kwargs)。"""
        return self._store._unit_effective_sensors(*args, **kwargs)


    def engines(self, *args, **kwargs):
        """原 store._air_engines(*args, **kwargs)。"""
        return self._store._air_engines(*args, **kwargs)


    def fm_rel(self, *args, **kwargs):
        """原 store.air_fm_rel(*args, **kwargs)。"""
        return self._store.air_fm_rel(*args, **kwargs)


    def is_heli(self, *args, **kwargs):
        """原 store._unit_is_heli(*args, **kwargs)。"""
        return self._store._unit_is_heli(*args, **kwargs)


    def original_src(self, *args, **kwargs):
        """原 store._unit_original_src(*args, **kwargs)。"""
        return self._store._unit_original_src(*args, **kwargs)


    def rel(self, *args, **kwargs):
        """原 store.unit_rel(*args, **kwargs)。"""
        return self._store.unit_rel(*args, **kwargs)


    def transmission_theory(self, *args, **kwargs):
        """原 store._trans_theory(*args, **kwargs)。"""
        return self._store._trans_theory(*args, **kwargs)


    def tree(self, *args, **kwargs):
        """原 store._unit_tree(*args, **kwargs)。"""
        return self._store._unit_tree(*args, **kwargs)


    def wpcost_key(self, *args, **kwargs):
        """原 store.wpcost_key(*args, **kwargs)。"""
        return self._store.wpcost_key(*args, **kwargs)



class EffectsService:
    """改装件 effects 覆写层（读写 effects + 孪生武器镜像 + 改装件挂载）。"""

    __slots__ = ("_store",)

    def __init__(self, store):
        self._store = store

    def align_wpcost_ammo_fields(self, *args, **kwargs):
        """原 store._align_wpcost_ammo_fields(*args, **kwargs)。"""
        return self._store._align_wpcost_ammo_fields(*args, **kwargs)


    def mirror_weapon_edit(self, *args, **kwargs):
        """原 store._mirror_weapon_edit(*args, **kwargs)。"""
        return self._store._mirror_weapon_edit(*args, **kwargs)

    @property
    def last_twins_skipped(self):
        """上一次镜像时被跳过的副本 [{rel, reason}]（fix269）。"""
        return getattr(self._store, "_last_twins_skipped", None) or []


    @property
    def mod_mounts(self):
        """原 store._mod_mounts（数据属性；只读视图，清缓存请用 invalidate_*）。"""
        return self._store._mod_mounts


    def mod_weapon_mounts(self, *args, **kwargs):
        """原 store._mod_weapon_mounts(*args, **kwargs)。"""
        return self._store._mod_weapon_mounts(*args, **kwargs)


    def mod_weapon_recipes(self, *args, **kwargs):
        """原 store._mod_weapon_recipes(*args, **kwargs)。"""
        return self._store._mod_weapon_recipes(*args, **kwargs)


    def mod_weapon_set(self, *args, **kwargs):
        """原 store._mod_weapon_set(*args, **kwargs)。"""
        return self._store._mod_weapon_set(*args, **kwargs)


    def twin_weapon_rels(self, *args, **kwargs):
        """原 store._twin_weapon_rels(*args, **kwargs)。"""
        return self._store._twin_weapon_rels(*args, **kwargs)


    def write_with_effects(self, *args, **kwargs):
        """原 store.write_with_effects(*args, **kwargs)。"""
        return self._store.write_with_effects(*args, **kwargs)

    def set_container_bullets(self, *args, **kwargs):
        """fix336：容器备弹数统一写（bullets + amountPerTier + wpcost 账目 + _default 孪生）。"""
        return self._store._set_container_bullets(*args, **kwargs)



    def invalidate_mod_mounts(self):
        """清缓存：等价于重构前的 `self._mod_mounts = None`（写的是 store 内部缓存，不是门面）。"""
        self._store._mod_mounts = None


class AmmoService:
    """弹药/武器链（gun/belt/bullet、弹药库、待发/挂架、解锁）。"""

    __slots__ = ("_store",)

    def __init__(self, store):
        self._store = store

    @property
    def ammo_cat(self):
        """原 store._ammo_cat（数据属性；只读视图，清缓存请用 invalidate_*）。"""
        return self._store._ammo_cat


    def ammo_def_map(self, *args, **kwargs):
        """原 store._ammo_def_map(*args, **kwargs)。"""
        return self._store._ammo_def_map(*args, **kwargs)


    def ammo_donor_map(self, *args, **kwargs):
        """原 store._ammo_donor_map(*args, **kwargs)。"""
        return self._store._ammo_donor_map(*args, **kwargs)


    def ammo_fallback_max(self, *args, **kwargs):
        """原 store._ammo_fallback_max(*args, **kwargs)。"""
        return self._store._ammo_fallback_max(*args, **kwargs)


    @property
    def ammo_lib(self):
        """原 store._ammo_lib（数据属性；只读视图，清缓存请用 invalidate_*）。"""
        return self._store._ammo_lib


    @property
    def ammo_variants(self):
        """原 store._ammo_variants（数据属性；只读视图，清缓存请用 invalidate_*）。"""
        return self._store._ammo_variants


    def belt(self, *args, **kwargs):
        """原 store._belt(*args, **kwargs)。"""
        return self._store._belt(*args, **kwargs)


    def belt_bullets_of(self, *args, **kwargs):
        """原 store._belt_bullets_of(*args, **kwargs)。"""
        return self._store._belt_bullets_of(*args, **kwargs)


    def dart_active(self, *args, **kwargs):
        """原 store._dart_active(*args, **kwargs)。"""
        return self._store._dart_active(*args, **kwargs)


    def dart_inactive_msg(self, *args, **kwargs):
        """原 store._dart_inactive_msg(*args, **kwargs)。"""
        return self._store._dart_inactive_msg(*args, **kwargs)


    def dart_info(self, *args, **kwargs):
        """原 store._dart_info(*args, **kwargs)。"""
        return self._store._dart_info(*args, **kwargs)


    def gun(self, *args, **kwargs):
        """原 store._gun(*args, **kwargs)。"""
        return self._store._gun(*args, **kwargs)


    def mount_ammo_node(self, *args, **kwargs):
        """原 store._mount_ammo_node(*args, **kwargs)。"""
        return self._store._mount_ammo_node(*args, **kwargs)


    def old_mount_weapon(self, *args, **kwargs):
        """原 store._old_mount_weapon(*args, **kwargs)。"""
        return self._store._old_mount_weapon(*args, **kwargs)


    def register_ammo(self, *args, **kwargs):
        """原 store._register_ammo(*args, **kwargs)。"""
        return self._store._register_ammo(*args, **kwargs)


    def slot_mount_weapon(self, *args, **kwargs):
        """原 store._slot_mount_weapon(*args, **kwargs)。"""
        return self._store._slot_mount_weapon(*args, **kwargs)


    def weapon_kind_of(self, *args, **kwargs):
        """原 store._weapon_kind_of(*args, **kwargs)。"""
        return self._store._weapon_kind_of(*args, **kwargs)



    def invalidate_ammo_cat(self):
        """清缓存：等价于重构前的 `self._ammo_cat = None`（写的是 store 内部缓存，不是门面）。"""
        self._store._ammo_cat = None


    def invalidate_ammo_lib(self):
        """清缓存：等价于重构前的 `self._ammo_lib = None`（写的是 store 内部缓存，不是门面）。"""
        self._store._ammo_lib = None


class PresetService:
    """预设/商店树上下文。"""

    __slots__ = ("_store",)

    def __init__(self, store):
        self._store = store

    def air_ctx(self, *args, **kwargs):
        """原 store._preset_air_ctx(*args, **kwargs)。"""
        return self._store._preset_air_ctx(*args, **kwargs)


    def ctx(self, *args, **kwargs):
        """原 store._preset_ctx(*args, **kwargs)。"""
        return self._store._preset_ctx(*args, **kwargs)


    @property
    def shop_tree(self):
        """原 store._shop_tree（数据属性；只读视图，清缓存请用 invalidate_*）。"""
        return self._store._shop_tree



    def invalidate_shop_tree(self):
        """清缓存：等价于重构前的 `self._shop_tree = None`（写的是 store 内部缓存，不是门面）。"""
        self._store._shop_tree = None


class CatalogService:
    """目录/科技树/图标/后端同步/还原源（含跨国清单、设备源、自检）。"""

    __slots__ = ("_store",)

    def __init__(self, store):
        self._store = store

    def add_to_range(self, *args, **kwargs):
        """原 store._add_to_range(*args, **kwargs)。"""
        return self._store._add_to_range(*args, **kwargs)


    def air_cm_catalog(self, *args, **kwargs):
        """原 store._air_cm_catalog(*args, **kwargs)。"""
        return self._store._air_cm_catalog(*args, **kwargs)


    def air_cm_inject(self, *args, **kwargs):
        """原 store._air_cm_inject(*args, **kwargs)。"""
        return self._store._air_cm_inject(*args, **kwargs)


    def air_perf(self, *args, **kwargs):
        """原 store._air_perf(*args, **kwargs)。"""
        return self._store._air_perf(*args, **kwargs)


    def aps_copy(self, *args, **kwargs):
        """原 store._aps_copy(*args, **kwargs)。"""
        return self._store._aps_copy(*args, **kwargs)


    @property
    def aux_weapon_re(self):
        """原 store._AUX_WEAPON_RE（数据属性；只读视图，清缓存请用 invalidate_*）。"""
        return self._store._AUX_WEAPON_RE


    @property
    def avionics_meta(self):
        """原 store._avionics_meta（数据属性；只读视图，清缓存请用 invalidate_*）。"""
        return self._store._avionics_meta


    @property
    def avionics_src(self):
        """原 store._avionics_src（数据属性；只读视图，清缓存请用 invalidate_*）。"""
        return self._store._avionics_src


    def bulk_power_targets(self, *args, **kwargs):
        """原 store._bulk_power_targets(*args, **kwargs)。"""
        return self._store._bulk_power_targets(*args, **kwargs)


    def clone_weapon_blk(self, *args, **kwargs):
        """原 store._clone_weapon_blk(*args, **kwargs)。"""
        return self._store._clone_weapon_blk(*args, **kwargs)


    def cross_find(self, *args, **kwargs):
        """原 store._cross_find(*args, **kwargs)。"""
        return self._store._cross_find(*args, **kwargs)


    def cross_load(self, *args, **kwargs):
        """原 store._cross_load(*args, **kwargs)。"""
        return self._store._cross_load(*args, **kwargs)


    def cross_save(self, *args, **kwargs):
        """原 store._cross_save(*args, **kwargs)。"""
        return self._store._cross_save(*args, **kwargs)


    @property
    def dev_sources(self):
        """原 store._dev_sources（数据属性；只读视图，清缓存请用 invalidate_*）。"""
        return self._store._dev_sources


    def effective(self, *args, **kwargs):
        """原 store.effective(*args, **kwargs)。"""
        return self._store.effective(*args, **kwargs)


    @property
    def elec_sources(self):
        """原 store._elec_sources（数据属性；只读视图，清缓存请用 invalidate_*）。"""
        return self._store._elec_sources


    @property
    def elec_template(self):
        """原 store._elec_template（数据属性；只读视图，清缓存请用 invalidate_*）。"""
        return self._store._elec_template


    def ensure_avionics(self, *args, **kwargs):
        """原 store._ensure_avionics(*args, **kwargs)。"""
        return self._store._ensure_avionics(*args, **kwargs)


    def ensure_dev_sources(self, *args, **kwargs):
        """原 store._ensure_dev_sources(*args, **kwargs)。"""
        return self._store._ensure_dev_sources(*args, **kwargs)


    def ensure_elec_sources(self, *args, **kwargs):
        """原 store._ensure_elec_sources(*args, **kwargs)。"""
        return self._store._ensure_elec_sources(*args, **kwargs)


    def ensure_guidance_donors(self, *args, **kwargs):
        """原 store._ensure_guidance_donors(*args, **kwargs)。"""
        return self._store._ensure_guidance_donors(*args, **kwargs)


    def game_save_dir(self, *args, **kwargs):
        """原 store._game_save_dir(*args, **kwargs)。"""
        return self._store._game_save_dir(*args, **kwargs)


    @property
    def guidance_donors(self):
        """原 store._guidance_donors（数据属性；只读视图，清缓存请用 invalidate_*）。"""
        return self._store._guidance_donors


    def is_new_member(self, *args, **kwargs):
        """原 store._is_new_member(*args, **kwargs)。"""
        return self._store._is_new_member(*args, **kwargs)


    def load_ammo_unlocks(self, *args, **kwargs):
        """原 store._load_ammo_unlocks(*args, **kwargs)。"""
        return self._store._load_ammo_unlocks(*args, **kwargs)


    def mark_custom_weapon(self, *args, **kwargs):
        """原 store._mark_custom_weapon(*args, **kwargs)。"""
        return self._store._mark_custom_weapon(*args, **kwargs)


    def mount_row_selftest(self, *args, **kwargs):
        """原 store._mount_row_selftest(*args, **kwargs)。"""
        return self._store._mount_row_selftest(*args, **kwargs)


    def mount_selftest(self, *args, **kwargs):
        """原 store._mount_selftest(*args, **kwargs)。"""
        return self._store._mount_selftest(*args, **kwargs)


    def save_ammo_unlocks(self, *args, **kwargs):
        """原 store._save_ammo_unlocks(*args, **kwargs)。"""
        return self._store._save_ammo_unlocks(*args, **kwargs)


    def sync_belt_ammo_count(self, *args, **kwargs):
        """原 store._sync_belt_ammo_count(*args, **kwargs)。"""
        return self._store._sync_belt_ammo_count(*args, **kwargs)


    def sync_wpcost_device(self, *args, **kwargs):
        """原 store._sync_wpcost_device(*args, **kwargs)。"""
        return self._store._sync_wpcost_device(*args, **kwargs)


    def tree_diff_count(self, *args, **kwargs):
        """原 store._tree_diff_count(*args, **kwargs)。"""
        return self._store._tree_diff_count(*args, **kwargs)


    @property
    def units(self):
        """原 store.units。"""
        return self._store.units


    def validate_weapon_chain(self, *args, **kwargs):
        """原 store._validate_weapon_chain(*args, **kwargs)。"""
        return self._store._validate_weapon_chain(*args, **kwargs)


    def weapon_detail(self, *args, **kwargs):
        """原 store._weapon_detail(*args, **kwargs)。"""
        return self._store._weapon_detail(*args, **kwargs)



class LangService:
    """本地化（lang 包；写语言键也走它，避免空壳服务）。"""

    __slots__ = ("_store",)

    def __init__(self, store):
        self._store = store

    @property
    def package(self):
        """原 store.lang。"""
        return self._store.lang
