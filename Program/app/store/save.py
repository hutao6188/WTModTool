# -*- coding: utf-8 -*-
"""Store 方法 mixin：save 域（5 个方法）。

只搬方法、不搬状态（ARCH-CONTRACT §3）：实例字段 / 类常量 / __init__ 留在 server.py 的
class Store。方法体里的 `self` 原样保留（含 staticmethod/classmethod 装饰器），
跨 mixin 调用走 MRO。

由 tools/split_backend.py 生成（阶段 C），勿手改。重新生成：
    python tools/split_backend.py --phase C --domain save
"""
import copy as _copy
from .. import schema as _schema  # task-16：写入口 schema 校验（参数/字段）
from ..registry import resolve  # A2：_apply_one 直接查注册表（不再依赖 setattr 适配层）
from ..core import (
    CROSS_MANIFEST, DEV, MESH, _cache_drop, _validate_change, json, note,
)


class SaveMixin:
    """save 域方法（机械搬运，语义未改）。"""

    def _cross_flush_native(self):
        """装机后：把**被工具改过**的副本 blk 写回 Mod 包 native 文件（游戏实际加载的就是这份）。"""
        n = 0
        for uid, (kind, path) in list((self._cross_mod_native_map() or {}).items()):
            sub = self.MOD_NATIVE_SUB.get(kind, "gamedata/units/tankmodels")
            act = self.aces.resolve("%s/%s.blk" % (sub, uid))
            if not act or act not in self.aces.edited:
                continue
            try:
                path.write_bytes(self.aces.member_bytes(act))
                n += 1
            except Exception as _e:
                note("跨国副本回写失败（%s）：%r" % (uid, _e))
        self._cross_native_map = None
        return n

    def _cross_save(self, items):
        CROSS_MANIFEST.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")

    def _save_ammo_unlocks(self, d):
        try:
            p = self._ammo_unlocks_path()
            p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        except Exception as e:
            note(f"写 _ammo_unlocks.json 失败: {e!r}")

    def apply(self, payload):
        # 兜底：旧缓存前端可能仍把未改动字段以 None/空串提交 → 直接剔除，避免
        # 「engine.horsePowers 期望数值（float），实际 None」这类假错误。
        try:
            for _ch in (payload or {}).get("changes") or []:
                if not isinstance(_ch, dict):
                    continue
                for _k in list(_ch.keys()):
                    if _ch[_k] is None:
                        _ch.pop(_k, None)
                _f = _ch.get("fields")
                if isinstance(_f, dict):
                    for _k in list(_f.keys()):
                        if _f[_k] is None or _f[_k] == "":
                            _f.pop(_k, None)
        except Exception:
            pass
        # 统一编辑入口：任何保存都让 tank_page 缓存失效
        self._edit_epoch = int(getattr(self, "_edit_epoch", 0)) + 1
        try:
            (getattr(self, "_tank_cache", None) or {}).clear()
            (getattr(self, "_tank_page_cache", None) or {}).clear()
        except Exception:
            pass
        results = []
        applied = []                    # fix338：成功应用的 changes（草稿落盘/恢复用）
        warns_all = []                  # P1-8：字段级区间提醒（不拒绝写入，前端标黄/提示）
        fields_all = []
        # task-10：先把"原数据"存好（只写一次），再动内存树
        snap = self._snapshot_units_before_edit(payload.get("changes") or [])
        with self._pending_lock:        # 与「待改动明细」互斥：明细不会读到改到一半的树
            for ch in payload.get("changes") or []:
                k = ch.get("kind")
                try:
                    warns, warn_fields = _validate_change(ch)   # 越界只收 warn（不拒绝）
                    # task-16：参数契约在写入口统一校验（未声明的参数放行；声明过且 clamp 的夹紧）
                    _ch, _serrs, _sclamped = _schema.check_change(k, ch)
                    if _serrs:
                        results.append({"kind": k, "ok": False, "error": "; ".join(_serrs)})
                        continue
                    ch = _ch
                    self._schema_clamped = list(_sclamped)
                    _schema.RECORD.clear()
                    self._schema_clamped_extra = []
                    r = self._apply_one(k, ch)
                    applied.append(_copy.deepcopy(ch))
                    row = {"kind": k, "ok": True, **(r or {})}
                    _clamped_all = list(_sclamped) + [
                        c for c in ((getattr(self, "_schema_clamped_extra", ()) or [])
                                  + list(_schema.RECORD)) if c not in _sclamped]
                    if _clamped_all:
                        row["clamped"] = _clamped_all
                    if warns:
                        row["warnings"] = warns
                        row["warnFields"] = warn_fields
                        warns_all.extend(warns)
                        fields_all.extend(warn_fields)
                    results.append(row)
                except Exception as e:
                    results.append({"kind": k, "ok": False, "error": str(e)})
            self._pending_cache.clear()     # 内存树变了 → 待改动明细缓存全部作废（下次打开面板重算）
        self._last_applied_changes = applied   # fix338：/api/save 成功应用后的「实际生效 changes」
        self._mod_mounts = None         # 挂载/删挂载会改 wpcost → 自制武器「已挂载」状态作废
        if self.aces.edited:
            self._ammo_cat = None   # aces 有改动 → 弹药管理视图缓存作废（当量等已变）
            self._slope_eff = None  # aces 有改动 → 斜穿表缓存作废（虽然一般不会改它）
            self._ammo_lib = None   # 同样作废弹药库（新增/自制武器要立刻出现在「+弹药」里）
            # 磁盘缓存也要删：归档指纹没变（改动还在内存），不删就会读回旧结果
            _cache_drop("ammo_library", "ammo_catalog")
            MESH.clear()            # 3D 网格几何缓存 + 响应字节缓存作废（装甲/模型已变）
        # fix290 B（用户「关于覆盖的，一并写入」）：用户改过的车——把顶层 Weapon 写进「同 trigger+同 blk」
        # 的改装件 effects/commonWeapons/Weapon 快照。否则启用 smoke/保护改装件时旧快照会把顶层改动盖回去
        # （虎王 smoke：bullets 70 vs 7000、缺 stabilizerDmPart、旧 limitsTable）。不同 blk=换炮不动。
        # 还原类改动（restore_vehicle/device_restore/…）不触发同步（别把还原后的原厂车改掉）。
        _NO_SYNC = {"restore_vehicle", "device_restore", "revert_weapon", "revert_ammo_count"}
        _sync_units = []
        for ch in (payload.get("changes") or []):
            u = str(ch.get("unit") or "")
            if u and str(ch.get("kind") or "") not in _NO_SYNC and u not in _sync_units:
                _sync_units.append(u)
        _eff_synced = []
        for _u in _sync_units:
            try:
                _k, _rel = self.unit_rel(_u)
                if _k == "tank" and _rel:
                    _t = self.aces.load(_rel)
                    _sy = DEV.sync_samegun_effects_weapon(_t, unit=_u, arch=self.aces.arch)
                    if _sy:
                        self.aces.put(_rel, _t)
                        _eff_synced.append({"unit": _u, "changes": _sy})
            except Exception as _e:
                note("同枪 effects 快照同步失败（%s）：%r" % (_u, _e))
        # P0：工具注入的改装件（电子模块/设备块/新建件）必须同步到后端两套账本，
        # 否则游戏里"能看到但灰的装不上"（激光测距/夜视仪/测试装甲都中过这个坑）。
        _mod_units = sorted({str(ch.get("unit") or "") for ch in (payload.get("changes") or [])
                             if str(ch.get("unit") or "")})
        if _mod_units:
            try:
                _ms = self._sync_tool_modifications(_mod_units)
                self._last_mod_sync = _ms
            except Exception as _e:
                self._last_mod_sync = {"error": repr(_e)}
        if _eff_synced:
            self._last_eff_sync = _eff_synced
        out = {"ok": all(r["ok"] for r in results), "results": results,
               "dirty": {p.key: p.dirty() for p in self.packages if p.edited}}
        if getattr(self, "_last_mod_sync", None):
            out["modSync"] = self._last_mod_sync
        if snap:
            out["baselineSnapshots"] = snap   # task-10：本次编辑前新存的原版快照（供前端/日志留痕）
        if _eff_synced:
            out["effSync"] = _eff_synced      # fix290 B：同枪 effects Weapon 快照已同步为顶层
        if warns_all:
            out["warnings"] = warns_all      # P1-8：整批提示（前端 toast + 标黄）
            out["warnFields"] = sorted(set(fields_all))
        return out

    def _apply_one(self, kind, ch):
        """按 kind 分发到注册表里的处理函数（A2：不再依赖 _kind_* 的 setattr 挂回）。"""
        _name, _fn = resolve(kind)
        if _fn is None:
            raise KeyError(f"未知改动类型 {kind}")
        return _fn(self, ch)
