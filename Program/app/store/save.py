# -*- coding: utf-8 -*-
"""Store 方法 mixin：save 域（5 个方法）。

只搬方法、不搬状态（ARCH-CONTRACT §3）：实例字段 / 类常量 / __init__ 留在 server.py 的
class Store。方法体里的 `self` 原样保留（含 staticmethod/classmethod 装饰器），
跨 mixin 调用走 MRO。

由 tools/split_backend.py 生成（阶段 C），勿手改。重新生成：
    python tools/split_backend.py --phase C --domain save
"""
import copy as _copy
import os as _os
import time as _time
from pathlib import Path as _Path
from .. import schema as _schema  # task-16：写入口 schema 校验（参数/字段）
from ..registry import resolve  # A2：_apply_one 直接查注册表（不再依赖 setattr 适配层）
from ..core import (
    CROSS_MANIFEST, DEV, MESH, PROGRAM_DIR, W, _cache_drop, _p_plain, _validate_change, json, note,
)

# fix342（5.3.2）：字段级历史环形文件（最近 50 批 / 2000 字段）
FIELD_HISTORY_FILE = PROGRAM_DIR / "data" / "field-history.json"
HISTORY_SCHEMA = "wtmodtool-field-history-v1"
HISTORY_KEEP_BATCHES = 50
HISTORY_KEEP_FIELDS = 2000


class SaveMixin:
    """save 域方法（机械搬运，语义未改）。"""

    def _cross_pending_native(self):
        """fix365：装机前抓「被工具改过的跨国副本」的待回写字节。

        旧实现 _cross_flush_native 在 Installer.run() **之后**才读 aces.edited —— 而 run() 成功后
        会 pkg.edited.clear() → 循环里 `act not in self.aces.edited` 永远成立 → 回写 0 个
        → 用户在工具里改副本（装甲/参数…）并在「保存并安装」后，游戏读的 Mod native 还是旧值
        （玩家反馈「改装甲数值也没用」）。另外 edited 里存的是**树**，member_bytes() 对树会退回
        归档旧字节（新成员还会 FileNotFound）→ 这里按 fast_repack 同一口径用 W.enc(树) 序列化。
        """
        out = {}
        for uid, (kind, path) in list((self._cross_mod_native_map() or {}).items()):
            sub = self.MOD_NATIVE_SUB.get(kind, "gamedata/units/tankmodels")
            act = self.aces.resolve("%s/%s.blk" % (sub, uid))
            if not act:
                continue
            t = self.aces.edited.get(act)
            if t is None:
                continue
            try:
                if isinstance(t, (bytes, bytearray)):
                    out[uid] = bytes(t)
                elif isinstance(t, str):
                    out[uid] = t.encode("utf-8")
                else:
                    out[uid] = W.enc(t)
            except Exception as _e:
                note("跨国副本回写序列化失败（%s）：%r" % (uid, _e))
        return out

    def _cross_flush_native(self, pending=None):
        """装机后：把**被工具改过**的副本 blk 写回 Mod 包 native 文件（游戏实际加载的就是这份）。

        fix365：pending = 装机前用 _cross_pending_native() 抓好的 {uid: bytes}；
        不传（旧调用）时退回读 aces.edited（仅在 edited 尚未清空时有效）。
        """
        n = 0
        if pending is None:
            pending = self._cross_pending_native()
        for uid, (kind, path) in list((self._cross_mod_native_map() or {}).items()):
            bs = pending.get(uid)
            if bs is None:
                continue
            try:
                path.write_bytes(bs)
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


class HistoryMixin:
    """fix342（5.3.2）：字段级变更历史 + 单条/上一批撤销（与 pending/apply 共用内存树）。

    - 记录时机：/api/save 成功 apply 之后（handler 调 history_record_apply）；用 pending 的内部行
      （tokens/_old_node）与 _hist_seen 对比，只把本次**新出现/值变化**的字段记入 history；
      旧→新值来自 pending 行（_p_plain）。
    - 文件：<Program>/data/field-history.json（schema wtmodtool-field-history-v1）：
      {schema,version,nextId,nextBatch,entries:[{id,batchId,ts,kind,unit,ctx,target,container,path,
       label,field,op,old,new,tokens,undone}]}；环形：最多 50 批 / 2000 字段（从最旧删）。
    - 撤销：history_undo(id|ids|last|batchId) → 把字段写回 old（仅 op='changed' 标量/数组字段；
      结构类 added/removed/addsec/delsec/file 请用待改动预览整文件撤销）。冲突保护：当前值 != 记录 new
      → 拒绝（force 才覆盖）。撤销只改内存 pending，不改 F:；之后需正常「保存并安装」。
    """

    def history_file(self):
        return FIELD_HISTORY_FILE

    def _hist_empty(self):
        return {"schema": HISTORY_SCHEMA, "version": 1, "nextId": 0, "nextBatch": 0, "entries": []}

    def _hist_load(self):
        try:
            d = json.loads(self.history_file().read_text(encoding="utf-8-sig"))
            if isinstance(d, dict) and isinstance(d.get("entries"), list):
                d.setdefault("schema", HISTORY_SCHEMA); d.setdefault("version", 1)
                d.setdefault("nextId", 0); d.setdefault("nextBatch", 0)
                return d
        except Exception:
            pass
        return self._hist_empty()

    def _hist_write(self, d):
        p = self.history_file()
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            tmp = p.with_suffix(".tmp")
            tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
            _os.replace(tmp, p)
        except Exception as e:
            try:
                note("写字段历史失败：%r" % (e,))
            except Exception:
                pass

    def _hist_prune(self, d):
        es = d.get("entries") or []
        order = []
        for e in es:
            b = e.get("batchId")
            if b not in order:
                order.append(b)
        if len(order) > HISTORY_KEEP_BATCHES:
            keep = set(order[-HISTORY_KEEP_BATCHES:])
            es = [e for e in es if e.get("batchId") in keep]
        if len(es) > HISTORY_KEEP_FIELDS:
            es = es[-HISTORY_KEEP_FIELDS:]
        d["entries"] = es

    def history_list(self, unit=None, since=None, limit=200):
        d = self._hist_load()
        items = list(reversed(d.get("entries") or []))
        if unit:
            u = str(unit).strip().lower()
            def _hit(e):
                t = e.get("target") if isinstance(e.get("target"), dict) else {}
                hay = " ".join(str(x or "") for x in (
                    e.get("unit"), e.get("ctx"), e.get("kind"), e.get("label"), e.get("path"),
                    e.get("field"), t.get("unit"), t.get("units"), t.get("blk"), t.get("preset"), t.get("slotIndex")))
                return u in hay.lower()
            items = [e for e in items if _hit(e)]
        if since:
            try:
                sn = float(since)
                items = [e for e in items if int(e.get("tsMs") or 0) >= int(sn * 1000)]
            except Exception:
                ss = str(since)
                items = [e for e in items if str(e.get("ts") or "") >= ss]
        try:
            lim = max(1, min(2000, int(limit)))
        except Exception:
            lim = 200
        return {"ok": True, "schema": d.get("schema") or HISTORY_SCHEMA, "total": len(d.get("entries") or []),
                "matched": len(items), "items": items[:lim],
                "batches": len(set(e.get("batchId") for e in (d.get("entries") or []))),
                "keepBatches": HISTORY_KEEP_BATCHES, "keepFields": HISTORY_KEEP_FIELDS}

    @staticmethod
    def _hist_vkey(v):
        try:
            return json.dumps(v, ensure_ascii=False, sort_keys=True)
        except Exception:
            return repr(v)

    def _hist_collect_pending_rows(self):
        """确保 pending 明细缓存是最新的，返回 [(pkg, act, internal_row)]。"""
        try:
            self.pending()
        except Exception:
            pass
        out = []
        for pkg in self.packages:
            for act in list(pkg.edited.keys()):
                cache = self._pending_cache.get((pkg.key, act.lower()))
                if not cache:
                    continue
                for row in (cache.get("rows") or []):
                    out.append((pkg, act, row))
        return out

    def history_reset_seen(self):
        try:
            self._hist_seen = {}
        except Exception:
            pass

    def _hist_refresh_seen(self):
        seen = {}
        for pkg, act, row in self._hist_collect_pending_rows():
            key = "%s|%s|%s" % (pkg.key, str(act).lower(), row.get("field") or "")
            seen[key] = self._hist_vkey(row.get("new"))
        self._hist_seen = seen

    def history_record_apply(self, payload=None):
        """apply 成功后调用：把本次新出现/值变化的待改动字段记入字段历史。返回 {ok, recorded,...}。"""
        try:
            if getattr(self, "_hist_recording", False):
                return {"ok": True, "recorded": 0}
            self._hist_recording = True
            rows = self._hist_collect_pending_rows()
            seen = getattr(self, "_hist_seen", None)
            if not isinstance(seen, dict):
                seen = {}
                self._hist_seen = seen
            cur_keys = set()
            new = []
            for pkg, act, row in rows:
                key = "%s|%s|%s" % (pkg.key, str(act).lower(), row.get("field") or "")
                cur_keys.add(key)
                vk = self._hist_vkey(row.get("new"))
                if seen.get(key) != vk:
                    new.append((key, pkg, act, row, vk, seen.get(key)))
            for k in list(seen.keys()):
                if k not in cur_keys:
                    seen.pop(k, None)
            if not new:
                return {"ok": True, "recorded": 0}
            d = self._hist_load()
            es = d.setdefault("entries", [])
            d["nextId"] = int(d.get("nextId") or 0)
            d["nextBatch"] = int(d.get("nextBatch") or 0)
            changes = [c for c in ((payload or {}).get("changes") or []) if isinstance(c, dict)]
            kinds, units, tgt = [], [], {}
            for c in changes:
                k = str(c.get("kind") or "")
                if k and k not in kinds:
                    kinds.append(k)
                u = str(c.get("unit") or "").strip()
                if u and u not in units:
                    units.append(u)
                for tk in ("blk", "slotIndex", "preset", "belt", "group", "name", "mod", "material"):
                    if tk in c and c[tk] not in (None, "") and tk not in tgt:
                        try:
                            tgt[tk] = _p_plain(c[tk])
                        except Exception:
                            tgt[tk] = str(c[tk])[:120]
            d["nextBatch"] += 1
            bid = "b%d" % d["nextBatch"]
            ts = _time.strftime("%Y-%m-%d %H:%M:%S")
            tsms = int(_time.time() * 1000)
            ids = []
            for key, pkg, act, row, vk, prev_vk in new:
                d["nextId"] += 1
                eid = "h%d" % d["nextId"]
                # old = 上一次记到的值（多步 A→B 时 old=iconA）；首次出现才用 pending 行的基线原值
                old_val = row.get("old")
                if prev_vk is not None:
                    try:
                        old_val = json.loads(prev_vk)
                    except Exception:
                        old_val = row.get("old")
                unit = str(row.get("ctx") or (units[0] if len(units) == 1 else "") or "")
                t = {"unit": unit, "units": units[:8], "container": pkg.key, "path": act}
                t.update(tgt)
                e = {"id": eid, "batchId": bid, "ts": ts, "tsMs": tsms,
                     "kind": ";".join(kinds)[:160] or "save",
                     "unit": unit, "ctx": str(row.get("ctx") or ""), "target": t,
                     "container": pkg.key, "path": act,
                     "label": str(row.get("label") or ""),
                     "field": str(row.get("field") or ""), "op": str(row.get("op") or "changed"),
                     "old": old_val, "new": row.get("new"),
                     "tokens": row.get("tokens") or [], "undone": False}
                es.append(e)
                ids.append(eid)
            self._hist_prune(d)
            self._hist_write(d)
            for key, pkg, act, row, vk, prev_vk in new:
                seen[key] = vk
            return {"ok": True, "recorded": len(new), "batchId": bid, "ids": ids}
        except Exception as e:
            try:
                note("记录字段历史失败：%r" % (e,))
            except Exception:
                pass
            return {"ok": False, "error": str(e)}
        finally:
            self._hist_recording = False

    def _hist_coerce(self, node, old):
        """把历史里的旧普通值（_p_plain）按当前节点类型还原为可写回的类型值。"""
        if old is None:
            raise ValueError("旧值为空（结构类变更不支持字段级撤销）")
        t = type(node)
        try:
            if isinstance(node, bool):
                return t(bool(int(old)))
            if isinstance(node, (int, float)):
                if hasattr(t, "of"):
                    return t.of(old)
                return t(old)
            if isinstance(node, str):
                if hasattr(t, "of"):
                    return t.of(str(old))
                return t(old)
            if isinstance(node, tuple):
                val = tuple(old) if isinstance(old, (list, tuple)) else old
                if hasattr(t, "of"):
                    return t.of(val)
                return t(val)
            if isinstance(node, list):
                return list(old) if isinstance(old, (list, tuple)) else old
            if hasattr(t, "of"):
                return t.of(old)
            return t(old)
        except Exception as ex:
            raise ValueError("旧值类型无法还原（%s）：%r" % (t.__name__, ex))

    def _hist_undo_entry(self, e, force=False):
        container, act = e.get("container"), e.get("path")
        pkg = next((p for p in self.packages if p.key == container), None)
        if pkg is None:
            raise ValueError("找不到容器：%s" % container)
        tree = pkg.edited.get(act)
        if not isinstance(tree, dict):
            raise ValueError("该字段所在文件已不在待改动中（可能已安装或已整文件撤销）")
        tokens = e.get("tokens") or []
        if not tokens:
            raise ValueError("该记录没有字段定位 tokens，无法撤销")
        cur = tree
        for k, i, _show in tokens[:-1]:
            vals = cur.get(k)
            if not isinstance(vals, (list, tuple)) or i >= len(vals) or not isinstance(vals[i], dict):
                raise ValueError("字段路径已变化（%s），请重新保存后再试" % e.get("field"))
            cur = vals[i]
        k, i, _show = tokens[-1]
        vals = cur.get(k)
        if not isinstance(vals, (list, tuple)) or i >= len(vals):
            raise ValueError("字段位置已变化（%s）" % e.get("field"))
        cur_plain = _p_plain(vals[i])
        if (not force) and self._hist_vkey(cur_plain) != self._hist_vkey(e.get("new")):
            raise ValueError("当前值已被后续修改（当前 %r，该记录写为 %r）；请先撤销更新的记录" % (cur_plain, e.get("new")))
        vals[i] = self._hist_coerce(vals[i], e.get("old"))
        try:
            pkg._trees[act] = tree
        except Exception:
            pass
        try:
            self._ammo_cat = None; self._ammo_lib = None
            _cache_drop("ammo_library", "ammo_catalog")
            if pkg.key == "aces":
                MESH.clear()
            self._pending_cache.clear()
        except Exception:
            pass
        try:
            note("字段历史撤销：%s %s → %r" % (e.get("label") or act, e.get("field"), e.get("old")))
        except Exception:
            pass

    def history_undo(self, ident=None, ids=None, last=False, batch_id=None, force=False):
        """撤销历史：id / ids / last（最近一批）/ batchId。只改内存 pending，需正常安装。"""
        try:
            d = self._hist_load()
            es = d.get("entries") or []
            byid = {e.get("id"): e for e in es}
            targets = []
            if last:
                live = [e for e in es if not e.get("undone")]
                if not live:
                    return {"ok": False, "error": "没有可撤销的历史记录"}
                bid = live[-1].get("batchId")
                targets = [e for e in es if e.get("batchId") == bid and not e.get("undone")]
            elif batch_id:
                targets = [e for e in es if e.get("batchId") == batch_id and not e.get("undone")]
            elif ids:
                targets = [byid[i] for i in ids if i in byid]
            elif ident:
                targets = [byid[ident]] if ident in byid else []
            else:
                return {"ok": False, "error": "缺少 id / ids / last / batchId"}
            if not targets:
                return {"ok": False, "error": "历史记录不存在（或已清除）"}
            def _num(e):
                try:
                    return int(str(e.get("id") or "h0")[1:])
                except Exception:
                    return 0
            targets.sort(key=_num, reverse=True)      # 新的先撤
            undone, failed = [], []
            for e in targets:
                try:
                    if e.get("undone"):
                        raise ValueError("该记录已撤销")
                    if e.get("op") != "changed":
                        raise ValueError("仅支持字段修改(changed)记录撤销；新增/删除/结构类请在「待改动预览」里整文件撤销")
                    self._hist_undo_entry(e, force=bool(force))
                    undone.append({"id": e.get("id"), "field": e.get("field"), "old": e.get("old"), "new": e.get("new"), "label": e.get("label")})
                    e["undone"] = True
                    e["undoneTs"] = _time.strftime("%Y-%m-%d %H:%M:%S")
                except Exception as ex:
                    failed.append({"id": e.get("id"), "field": e.get("field"), "error": str(ex)})
            if undone:
                self._hist_write(d)
            try:
                self._hist_refresh_seen()
            except Exception:
                pass
            try:
                pend = self.pending()
                pcount = pend.get("count"); dirty = pend.get("dirty") or {}
            except Exception:
                pcount, dirty = None, {}
            out = {"ok": bool(undone) and not failed, "undone": undone, "failed": failed,
                   "pendingCount": pcount, "dirty": dirty,
                   "history": self.history_list(limit=200)}
            if failed and not undone:
                out["error"] = failed[0].get("error") or "撤销失败"
            elif failed:
                out["error"] = "部分撤销失败：" + (failed[0].get("error") or "")
            return out
        except Exception as ex:
            return {"ok": False, "error": str(ex)}
