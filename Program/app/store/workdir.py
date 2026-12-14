# -*- coding: utf-8 -*-
"""app/store/workdir.py —— R3b 机械拆分（方法体逐字符未改）。"""

from ..core import (
    AIR_DOCS, AV, Bool, CROSS_MANIFEST, DEV, ELECTRONICS, ELECTRONICS_NOTE, FIELD_DOCS,
    HIDDEN_BAD_PRE, HIDDEN_BAD_SUB, HIDDEN_PROP_KW, LO_DENSITY_STANDARD, LO_D_MAX_MM,
    LO_D_MIN_MM, LO_LD_MAX, LO_LD_MIN, LO_MATERIAL_CN, LO_SPEED_MAX, LO_SPEED_MIN, LO_WL_MAX,
    LO_WL_MIN, MESH, Name, Path, SYNC, W, _ELEC_KEYS, _GRP_NAMES_CACHE, _SYNC_BG, _air_section,
    _archive_fp, _cache_load, _cache_load_any, _cache_save, _catalog_br, _cls_from_catalog,
    _normalize_elec_entry, _preset_weapons, _wpcost_unit_node, cls_of_type, find_unit_image,
    json, lo_penetration, note, struct, threading, time,
    _same_blk,
    _ci_key,
)


class WorkdirMixin:
    """R3b 子 mixin（方法为空壳，行为由 Store 的 MRO 决定）。"""

    def _add_to_range(self, shop, country, branch, unit, rank=None, premium=False):
        """把 unit 放进某国某分支的 range。

        premium=True 时放进**独立的高级载具块**（range 变成 list 的第二项，
        节点带 reqAir:""），主研发线一条不动，避免把科技树排版弄乱。
        """
        cnode = W.first(shop, country)
        if not isinstance(cnode, dict):
            raise KeyError(f"shop.blk 没有 {country}")
        bnode = W.first(cnode, branch)
        if not isinstance(bnode, dict):
            bnode = {}
            cnode[Name.of(branch)] = [bnode]
        rng = W.first(bnode, "range")
        if rng is None:
            rng = {}
            bnode[Name.of("range")] = [rng]
        blocks = rng if isinstance(rng, list) else [rng]
        target = blocks[0] if blocks else {}
        if premium:
            # 找已有的高级块（所有节点都带 reqAir 且为空）
            prem_blk = None
            for blk in blocks[1:]:
                if isinstance(blk, dict) and blk:
                    prem_blk = blk
                    break
            if prem_blk is None:
                prem_blk = {}
                if isinstance(rng, list):
                    rng.append(prem_blk)
                else:
                    bnode[Name.of("range")] = [rng, prem_blk]
            target = prem_blk
        # 模板：同块第一条
        tmpl = None
        for k0 in list(target.keys()):
            v0 = W.first(target, k0)
            if isinstance(v0, dict):
                tmpl = v0
                break
        nv = W.copy.deepcopy(tmpl) if isinstance(tmpl, dict) else {}
        W.set_int(nv, "rank", int(float(rank)) if rank not in (None, "") else 1)
        if premium:
            W.set_str(nv, "reqAir", "")
        target[Name.of(unit)] = [nv]
        return {"block": "premium" if premium else "main", "rank": rank}

    def _stale_serve(self, name, fp, builder, label, extra=None, attr=None):
        """stale-while-revalidate 的「先给旧值 + 后台重建」半边。

        指纹对不上（装机/回滚/工具更新/游戏更新）时**不再**让玩家干等重建：
          1. 立刻返回上一次成功落盘的结果（`_cache_load_any`，毫秒级）；
          2. 后台线程按新指纹重建并落盘；
          3. 重建期间若指纹又变了（玩家又装了一次 / 游戏更新）→ **丢弃本次结果**，
             绝不用过期数据覆盖缓存；
          4. `attr` 给内存缓存属性名：重建成功后把它置 None，下一次请求就会重新读盘
             拿到新值（同一会话里也能在后台建完后自动变新）。
        返回 True 表示已接手（调用方应直接返回旧值）；重复请求不会重复建。
        """
        if builder is None:
            return False
        lock = getattr(self, "_reval_lock", None)
        if lock is None:
            lock = self._reval_lock = threading.RLock()
        with lock:
            busy = getattr(self, "_revalidating", None)
            if busy is None:
                busy = self._revalidating = set()
            if name in busy:
                return True                     # 已有同视图在后台重建
            busy.add(name)

        def _bg():
            _SYNC_BG.on = True
            _t0 = time.time()
            try:
                # 前台还有别的构建在跑（用户正在正常等待的那个）→ 先让路，别抢归档锁
                while SYNC.running:
                    time.sleep(0.2)
                val = builder()
                now = _archive_fp(extra)
                if now != fp:
                    note("%s：后台重建期间归档/代码又变了，本次结果丢弃（下次请求再建）" % label)
                    return
                # 内存里还有未装机的改动时不落盘（否则会把临时态固化成缓存）
                if not (getattr(self.aces, "edited", None)
                        or getattr(self.char, "edited", None)):
                    _cache_save(name, fp, val)
                if attr:
                    setattr(self, attr, None)   # 下次请求重新读盘 → 自动用上新值
                note("%s：后台重建完成，用时 %.1fs（下次读取即为最新）"
                     % (label, time.time() - _t0))
            except Exception as e:
                note("%s：后台重建失败（沿用旧缓存，不影响使用）：%r" % (label, e))
            finally:
                _SYNC_BG.on = False
                with lock:
                    busy.discard(name)

        try:
            threading.Thread(target=_bg, daemon=True).start()
        except Exception as e:
            with lock:
                busy.discard(name)
            note("%s：后台重建线程创建失败（改为前台构建）：%r" % (label, e))
            return False
        return True

    def _cached_view(self, name, builder, label, extra=None, stale_ok=True, attr=None,
                     fresh_when_edited=False):
        """只读视图的统一缓存入口（/api/ammo-catalog、rack-library、units …）。

        * 命中：直接读 `cache/<name>.json`（实测 5~20ms）→ 秒开，不解析归档；
        * 指纹不匹配但**有旧缓存**：立刻返回旧值 + 后台按新指纹重建（stale-while-revalidate）；
          玩家装机后重新打开界面不再卡 60~70 秒，只是先看到上一次的数据，后台建完自动更新；
        * 完全没有缓存（首次运行）：前台构建（可用 SYNC 报进度），完成后原子落盘；
        * `attr`：内存缓存属性名（如 "_ammo_cat"），后台重建成功后置 None 让下次读盘取新值；
        * `fresh_when_edited`：`aces/char` 有**未装机内存改动**时，不能用磁盘/旧快照缓存
          （旧值会让玩家以为改动没生效）；此时直接前台重建、本次不落盘。
        """
        fp = _archive_fp(extra)
        _edited = bool(getattr(self.aces, "edited", None) or getattr(self.char, "edited", None))
        _force_fresh = bool(fresh_when_edited and _edited)
        if not _force_fresh:
            hit = _cache_load(name, fp)
            if hit is not None:
                return hit
            if stale_ok:
                old = _cache_load_any(name)
                if old is not None:
                    if self._stale_serve(name, fp, builder, label, extra, attr):
                        return old
        SYNC.begin(name, label, 0)
        try:
            val = builder()
        finally:
            SYNC.finish(label + "已同步")
        # P1-9：有未装机的内存改动时不落盘（同上，避免把临时态固化成缓存）
        if not _edited:
            _cache_save(name, fp, val)
        return val

    def _entry_matches(self, entry_path, target_segs):
        """entry 路径是否命中目标路径（目标的选择器必须是 entry 的子集）。"""
        esegs = self._path_segments(entry_path)
        if len(esegs) != len(target_segs):
            return False
        for (en, esel), (tn, tsel) in zip(esegs, target_segs):
            if en != tn:
                return False
            for k, v in (tsel or {}).items():
                ev = esel.get(k)
                if ev is None:
                    return False
                if k == "blk" or k.endswith("blk"):
                    if not _same_blk(ev, v):
                        return False
                elif str(ev) != str(v):
                    return False
        return True

    @staticmethod
    def _state_payload(state, ok, **extra):
        out = dict(state or {})
        out.pop("ok", None)
        out["ok"] = bool(ok)
        out.update(extra)
        return out

    @staticmethod
    def _safe(fn, default=None):
        """status 里的可选字段：boot 失败/未完成时降级，绝不让 /api/status 500。"""
        try:
            return fn()
        except Exception:
            return default

    def _cached_proc_running(self):
        # 只读后台线程刷新好的缓存，绝不在 /api/status 里同步起 tasklist 子进程
        # （游戏重建资源时 tasklist 可能几秒~几十秒才返回 → /api/status 被拖超时 → 徽标「读取游戏数据」跳）
        c = getattr(self, "_proc_cache", None)
        return c[1] if c else None

    def _cached_python_running(self):
        c = getattr(self, "_python_cache", None)
        return c[1] if c else 0

    def modification_unpollute(self, units=None, offset=0, limit=0):
        """清理历史误标：把"自带件"从 profile 的 owned/enabled/research 移除（恢复可研发/购买）。

        - `units` 为 None → 遍历 profile.modifications 的所有车；给列表则只处理这些（会规范大小写）；
        - **单事务批量写**：只 connect/读/写各一次，revision 只 +1（不再每台 bump）；
        - 并发保护：同一时刻只允许一个 unpollute 在跑，否则返回 busy；
        - 支持 offset/limit 分批（大存档），返回 nextOffset。
        """
        import re as _re, sqlite3
        lock = self._unpollute_guard()
        if not lock.acquire(blocking=False):
            return {"ok": False, "busy": True, "error": "另一个 unpollute 正在执行，请稍后再试"}
        try:
            save_dir = self._game_save_dir()
            if save_dir is None or not (save_dir / "profile.sqlite3").is_file():
                return {"ok": False, "error": "找不到 profile.sqlite3"}
            try:
                cat = json.loads((self._tool_data_dir() / "modification-catalog.json").read_text(
                    encoding="utf-8-sig"))
            except Exception as e:
                return {"ok": False, "error": "读 catalog 失败：%r" % (e,)}
            units_cat = cat.get("units") or {}
            tool_made = lambda m: (_re.search(r"_user\d*$", str(m).lower()) is not None
                                   or _re.search(r"_user\d*_", str(m).lower()) is not None)
            try:
                conn = sqlite3.connect(str(save_dir / "profile.sqlite3"))
                row = conn.execute("SELECT revision,value FROM profile WHERE id=1").fetchone()
                if not row:
                    conn.close()
                    return {"ok": False, "error": "profile 表为空"}
                rev, val = row
                prof = json.loads(val)
            except Exception as e:
                return {"ok": False, "error": "读存档失败：%r" % (e,)}
            mroot = prof.setdefault("modifications", {})
            if units is None:
                targets = sorted([str(k) for k in mroot.keys()], key=lambda x: x.lower())
            else:
                targets = [self._canon_unit(u) for u in units]
            total = len(targets)
            off = max(0, int(offset or 0))
            lim = max(0, int(limit or 0))
            batch = targets[off:] if not lim else targets[off:off + lim]
            errors = []
            removed_total = 0
            changed_units = []
            removed_detail = {}
            for u in batch:
                try:
                    key = _ci_key(units_cat, u) or u
                    mods_def = ((units_cat.get(key) or {}).get("modules") or {})
                    stock = {str(m) for m in mods_def.keys() if not tool_made(m)}
                    pkey = _ci_key(mroot, key) or key
                    st = mroot.get(pkey)
                    if not isinstance(st, dict):
                        continue
                    removed = {"owned": [], "enabled": [], "research": []}
                    for m in list(st.get("owned") or []):
                        if str(m) in stock and not tool_made(m):
                            removed["owned"].append(str(m))
                    for m in list(st.get("enabled") or []):
                        if str(m) in stock and not tool_made(m):
                            removed["enabled"].append(str(m))
                    for m in list((st.get("research") or {}).keys()):
                        if str(m) in stock and not tool_made(m):
                            removed["research"].append(str(m))
                    if not any(removed.values()):
                        continue
                    for m in removed["owned"]:
                        try: st["owned"].remove(m)
                        except ValueError: pass
                    for m in removed["enabled"]:
                        try: st["enabled"].remove(m)
                        except ValueError: pass
                    for m in removed["research"]:
                        (st.get("research") or {}).pop(m, None)
                    if not isinstance(st.get("owned"), list):
                        st["owned"] = []
                    n = sum(len(v) for v in removed.values())
                    removed_total += n
                    changed_units.append(pkey)
                    removed_detail[pkey] = {k: len(v) for k, v in removed.items() if v}
                except Exception as e:
                    errors.append("%s: %r" % (u, e))
            new_rev = int(rev or 0) + (1 if removed_total else 0)
            if removed_total:
                try:
                    conn.execute("UPDATE profile SET revision=?,value=? WHERE id=1",
                                 (new_rev, json.dumps(prof, ensure_ascii=False,
                                                      separators=(",", ":"))))
                    conn.commit()
                except Exception as e:
                    conn.close()
                    return {"ok": False, "error": "写存档失败（已回滚，未提交）：%r" % (e,),
                            "removedWouldBe": removed_total}
            conn.close()
            if removed_total:
                jp = save_dir / "profile.json"
                try:
                    jp.write_text(json.dumps({"schemaVersion": prof.get("schemaVersion", 2),
                                              "revision": new_rev, "profile": prof},
                                             ensure_ascii=False), encoding="utf-8")
                except Exception:
                    pass
            next_off = (off + len(batch)) if (lim and off + len(batch) < total) else None
            return {"ok": True, "unitsScanned": len(batch), "unitsTotal": total,
                    "unitsChanged": len(changed_units), "removedTotal": removed_total,
                    "revision": new_rev, "offset": off, "nextOffset": next_off,
                    "changedUnits": changed_units[:200],
                    "removed": dict(list(removed_detail.items())[:100]),
                    "errors": errors}
        finally:
            lock.release()

    def modification_unpollute_all(self):
        """全量 unpollute（单事务、秒级）：等价于 modification_unpollute(None)。"""
        return self.modification_unpollute(None, 0, 0)
