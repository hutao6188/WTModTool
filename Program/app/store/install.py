# -*- coding: utf-8 -*-
"""Store 方法 mixin：install 域（38 个方法）。

只搬方法、不搬状态（ARCH-CONTRACT §3）：实例字段 / 类常量 / __init__ 留在 server.py 的
class Store。方法体里的 `self` 原样保留（含 staticmethod/classmethod 装饰器），
跨 mixin 调用走 MRO。

由 tools/split_backend.py 生成（阶段 C），勿手改。重新生成：
    python tools/split_backend.py --phase C --domain install
"""
from ..core import (
    INTEG, MSG, Name, PORT, Path, ROOT, SYNC, W, _ACES_ACL_MARK, _DEVICE_WPCOST_KEY,
    _DYN_BR_MARK, _LEGACY_MOD_ALIASES, _acl_readable, _archive_fp, _backup_once, _cache_load,
    _compile_check, _log_ja, _log_lang, _normalize_elec_entry, _patch_mechanics_key,
    _patch_rebuild_aces_acl, _patch_validate_loadout, _read_text_file, _try_fix_acl,
    _unpatch_mechanics_key, _unpatch_rebuild_aces_acl, _unpatch_validate_loadout,
    _write_bytes_atomic, _write_text_atomic, copy, is_junk_unit, json, note, re,
    repair_acl_files, shutil, subprocess, sys, threading, time, traceback,
    _blk_plain,
    _ci_key,
    _ci_merge,
)


class InstallMixin:
    """install 域方法（机械搬运，语义未改）。"""

    # ---------------- 启动
    def boot(self):
        t0 = time.time()
        # 自检链起点：先清掉上一轮的失败态，否则一次失败后 err 会残留，
        # 下一次成功 ready=True 但仍带着旧 err → 前端「就绪/失败」反复横跳。
        self.err = None
        self.errTrace = None
        self.ready = False
        self._step_error = None
        self._ammo_lib = None     # 重开归档后弹药库缓存作废
        self._rack_lib = None     # 挂架库缓存作废
        self._ammo_cat = None     # 弹药管理视图缓存作废
        self._slope_eff = None    # 斜穿/转正表缓存作废（重开归档后要重读）
        self._bt = None           # 弹种/装药下拉选项缓存作废（P1-9：以前漏了这个）
        self._ammo_defs_cache = None   # 弹种定义映射（belt2keys/key2def）作废
        self._ammo_donors = None       # 弹种母车映射作废
        self._mod_weapons = None       # 自制武器清单作废
        self._wsize_idx = None         # 孪生武器「同大小」索引作废（归档已换新）
        self._mod_mounts = None   # 自制武器挂载状态缓存作废（重开归档后要按新 wpcost 重算）
        self._ammo_variants = {}  # 子弹药变体关系重置（重开归档后内存里的变体已不在）
        self._ammo_users = {}     # 弹药使用者反向索引重置
        self._images = None       # 国旗用的 images.vromfs.bin 句柄重开（只读）
        self._atlases = None      # 弹药图标用的 atlases.vromfs.bin 句柄重开（只读）
        self._flag_all = None     # 国旗 code 缓存作废（重开归档后重新扫）
        self._flag_list = None    # 国旗名单缓存作废
        # 待改动明细缓存 + 载具索引：重开归档后内存树已不是同一批对象，必须全部作废
        with self._pending_lock:
            self._pending_cache = {}
        self._unit_by_id = None
        self._unit_by_blk = None
        self._utt = None          # unittags 索引随 char 重开作废
        self._base_aces = None    # 底包归档句柄随重开作废（装机后 client-base 可能已换新）
        self._base_aces_src = None
        self._restore_pkgs = None # 还原数据源句柄随重开作废（原版备份/ client-base 都可能换新）
        # 免费声明防篡改自检：水印被删/被改 → 进入“文件已损坏”状态
        self.integrity_ok, self.integrity_msg = INTEG.check_html_file(ROOT / "index.html")
        if not self.integrity_ok:
            note("完整性自检失败：" + self.integrity_msg)
        # 一劳永逸：把 aces 权限自愈补丁注入游戏的重建脚本（幂等，失败只记日志不影响启动）
        try:
            _acl_patch_rep = self._ensure_aces_acl_patch()
            if _acl_patch_rep.get("changed"):
                note("aces 权限补丁已注入（游戏重建资源后会自动恢复普通用户可读）")
        except Exception as _acl_patch_exc:
            note("aces 权限补丁注入失败（不影响本次启动）：%r" % (_acl_patch_exc,))
        try:
            self._noloadoutbr_selfcheck()
        except Exception as _nlb_exc:
            note("挂载权重开关自检失败（不影响本次启动）：%r" % (_nlb_exc,))
        try:
            self._open_packages_with_acl_fix()
            W.refresh_rel_cache(self.aces)
            self._index_units()
            # 载具分类（cls/kind）上次已经算全过 → 直接读缓存，开机不再逐台解 3889 份 blk
            # （那一步实测要 ~69s 的后台 CPU，还会跟弹药库构建抢归档锁）
            _units_hit = _cache_load("units", _archive_fp())
            _units_warm_needed = True
            _cached_units = (_units_hit.get("units")
                             if isinstance(_units_hit, dict) and isinstance(_units_hit.get("units"), list)
                             else None)
            if _cached_units is not None:
                # 旧缓存里可能还有残骸/装饰物条目（点开 404）→ 过滤后再比对长度
                _cached_units = [u for u in _cached_units
                                 if not is_junk_unit((u or {}).get("id"))]
                if (isinstance(_units_hit, dict) and _units_hit.get("complete")
                        and len(_cached_units) == len(self.units)):
                    self.units = _cached_units
                    self.meta["total"] = len(self.units)
                    self.meta["done"] = len(self.units)
                    _units_warm_needed = False
            self._index_wpcost()
            self.ready = True
            note(f"就绪：{len(self.units)} 台载具 / {len(self.units)} 条索引，用时 {time.time()-t0:.1f}s")
            # P0 防御：catalog 条目缺 fullModsIncluded 会让后端 sync_units() KeyError → 登录崩。
            try:
                _audit = self.catalog_audit()
                if _audit.get("broken"):
                    _rep = self.catalog_repair()
                    note("改装目录自检：发现 %d 个载具条目缺必需字段，已自动补齐 %d 个"
                         % (_audit.get("broken"), _rep.get("fixedUnits", 0)))
            except Exception as _ce:
                note("改装目录自检失败（不影响启动）：%r" % (_ce,))
            try:
                self._restore_custom_weapons()
            except Exception:
                pass
            try:
                self._repair_legacy_mounts()
            except Exception:
                pass
            if _units_warm_needed:
                # 跨指纹复用：装机/回滚后 `units` 缓存指纹对不上，但**载具 id 基本没变**
                # （只是 aces.vromfs.bin 被重写）。按 id 把上一份的 cls/kind 搬过来，
                # 后台 _warm_meta 就只剩新增/未分类的少数几台要真解析 —— 实测 101s → ~0s。
                try:
                    _reused = self._reuse_units_classification()
                except Exception as _re_exc:
                    _reused = 0
                    note("载具分类沿用旧缓存失败（不影响启动）：%r" % (_re_exc,))
                threading.Thread(target=self._warm_meta, daemon=True).start()
                if _reused:
                    note("载具分类沿用旧缓存 %d 台，只补算新增（剩余 %d 台）"
                         % (_reused, len(self.units) - _reused))
            else:
                note("载具分类命中缓存（跳过逐台解析 %d 台，省约 1 分钟后台 CPU）" % len(self.units))
            # 重活（弹药库 195s / 挂架库 / 弹种选项 / 航电目录 …）不再开机预跑：
            # 六个线程同时啃 aces 会把 CPU 打满、锁争用导致整个界面「卡住」。
            # 改成首次真正用到时按需构建（有磁盘缓存，第二次秒开）。
        except Exception as _boot_exc:
            _tb = traceback.format_exc()
            self.errTrace = _tb
            _name = type(_boot_exc).__name__
            _msg = str(_boot_exc)
            _acl = (isinstance(_boot_exc, PermissionError)
                    or "Permission" in _name or "Permission denied" in _msg
                    or "Errno 13" in _tb or "拒绝访问" in _msg
                    or "资源包被系统权限锁住" in _msg)
            if _acl:
                # 人话错误：/api/status 的 _not_ready_payload 会据此判 acl_denied 并给按钮
                _cpath = ""
                try:
                    _cpath = str(W.ACES)
                except Exception:
                    _cpath = ""
                self.err = ("资源包权限不足（Permission denied%s）：当前用户读不了游戏容器。"
                            "请完全退出游戏后点页面上的「修复权限」，或右键工具目录的"
                            "「修复aces权限.cmd」→ 以管理员身份运行，再重启本工具。"
                            "\n原始错误：%s" % (("：" + _cpath) if _cpath else "",
                                                 _msg.splitlines()[0][:300] if _msg else ""))
                note("启动失败（权限）：" + (_msg.splitlines()[0][:200] if _msg else _name))
            else:
                self.err = _tb
                note("启动失败：" + _tb.splitlines()[-1])

    def _cross_mod_sync_char(self, entries):
        """把母体的 wpcost/unittags 克隆进 char（别名宿主的前提），走正式安装落盘。"""
        pairs = []
        for ent in entries or []:
            if not isinstance(ent, dict):
                continue
            base = str(ent.get("base") or "")
            if not base.endswith("_modbase"):
                continue
            m = re.match(r"^(.+?)_([a-z]+)_modbase$", base)
            mother = m.group(1) if m else base[: -len("_modbase")]
            pairs.append((str(ent.get("id")), mother))
        if not pairs:
            return {"ok": True, "count": 0}
        try:
            wc = self.char.load(W.WPC)
            ut = self.char.load("config/unittags.blk")
            written = 0
            for mod_id, mother in pairs:
                src = W.first(wc, mother)
                if src is None:
                    continue
                wc[W.Name.of(mod_id)] = [copy.deepcopy(src)]
                usrc = W.first(ut, mother)
                if usrc is not None:
                    ublk = copy.deepcopy(usrc)
                    for f in ("country", "operatorCountry"):
                        if W.first(ublk, f) is not None:
                            W.set_str(ublk, f, "country_usa")
                    ut[W.Name.of(mod_id)] = [ublk]
                written += 1
            if not written:
                return {"ok": True, "count": 0}
            self.char.put(W.WPC, wc)
            self.char.put("config/unittags.blk", ut)
            # lang：给「母体预设名」补 weapons/<preset> 行（复制武器真实语言行），
            # 否则挂载下拉会显示 f_15ia_r73_default 这种内部 id。
            lang_added = 0
            for mod_id, mother in pairs:
                try:
                    blk_rel = W.unit_rel(mod_id, "air") or ("gamedata/flightmodels/%s.blk" % mod_id)
                    if not blk_rel:
                        continue
                    t = self.aces.load(blk_rel)
                    presets = W.all_of(W.first(t, "weapon_presets"), "preset") or []
                    for pr in presets:
                        pname = str(W.gvt(pr, "name") or "")
                        pblk = str(W.gvt(pr, "blk") or "")
                        if not pname or not pblk:
                            continue
                        try:
                            pt = self.aces.load(pblk)
                        except Exception:
                            continue
                        weapons = W.all_of(pt, "Weapon") if isinstance(pt, dict) else []
                        src_id = ""
                        # 新格式：preset 只有 slot/preset 名，真正的武器 blk 在单位 blk 的
                        # WeaponSlots/WeaponSlot[index]/WeaponPreset[name]/Weapon/blk。
                        slots = W.all_of(W.first(t, "WeaponSlots"), "WeaponSlot") or []
                        slot_map = {}
                        for s in slots:
                            try:
                                slot_map[self._cross_int(W.first(s, "index"))] = s
                            except Exception:
                                pass
                        for wp in weapons or []:
                            b = str(W.gvt(wp, "blk") or "")
                            if b and "dummy" not in b.lower():
                                src_id = b.rsplit("/", 1)[-1].rsplit(".", 1)[0]
                                break
                            try:
                                slot = slot_map.get(self._cross_int(W.first(wp, "slot")))
                            except Exception:
                                slot = None
                            want = str(W.gvt(wp, "preset") or "")
                            if slot is None or not want:
                                continue
                            for sp in W.all_of(slot, "WeaponPreset") or []:
                                if str(W.gvt(sp, "name")) != want:
                                    continue
                                for ww in W.all_of(sp, "Weapon") or []:
                                    b2 = str(W.gvt(ww, "blk") or "")
                                    if b2 and "dummy" not in b2.lower():
                                        src_id = b2.rsplit("/", 1)[-1].rsplit(".", 1)[0]
                                        break
                                break
                            if src_id:
                                break
                        if not src_id:
                            # 兜底：wpcost 里母体预设条目自带 sum_weapons（武器名→数量），
                            # 直接拿第一个武器名去复制语言行，覆盖所有预设。
                            try:
                                mnode = W.first(wc, mother)
                                wentry = W.first(W.first(mnode, "weapons"), pname) \
                                    if isinstance(mnode, dict) else None
                                sw = W.first(wentry, "sum_weapons") if isinstance(wentry, dict) else None
                                if isinstance(sw, dict):
                                    for k in sw.keys():
                                        src_id = str(k)
                                        break
                            except Exception:
                                src_id = ""
                        if not src_id:
                            continue
                        try:
                            r = W.lang_add_key(self.lang, src_id, pname, prefer="weaponry")
                            lang_added += len(r.get("keys") or [])
                        except Exception:
                            continue
                except Exception:
                    continue
            rep = self.install("crossair-alias")
            return {"ok": bool(rep.get("ok")), "count": written,
                    "langKeys": lang_added, "error": rep.get("error")}
        except Exception as exc:
            return {"ok": False, "count": 0, "error": repr(exc)}

    def _warm(self, key, label, fn):
        """跑一个后台预热任务并记录状态到 self.warmup（给前端读取进程条用）。"""
        self.warmup[key] = "running"
        try:
            fn()
            self.warmup[key] = "done"
            note(f"{label}已就绪")
        except Exception as e:
            self.warmup[key] = "failed"
            note(f"{label}预热失败：{e!r}")

    def _sync_wpcost_device(self, unit, key, on):
        """设备块注入时同步 wpcost 解锁/上锁——否则游戏里改装件不存在，块效果无效。
        只处理有对应 wpcost 改装件的设备（激光测距/热成像/夜视）；稳定器/供电/弹道计算机
        不是 wpcost 改装件，返回 None。"""
        wpkey = _DEVICE_WPCOST_KEY.get(key)
        if not wpkey:
            return None
        wkey = self.wpcost_key(unit)
        if not wkey:
            return {"error": "wpcost 里没有这台载具"}
        wc = self.char.load(W.WPC)
        u = W.first(wc, wkey)
        m = W.first(u, "modifications")
        if not isinstance(m, dict):
            return {"error": "wpcost 无 modifications"}
        exists = W.first(m, wpkey) is not None
        if on:
            if exists:
                # 条目已存在但可能是旧代码注入的坏条目（tier=2 / tutorialMission），
                # 重新 normalize 一遍，保证「免费 tier1 无前置」能直接装配。
                node = W.first(m, wpkey)
                _normalize_elec_entry(node)
                self.char.put(W.WPC, wc)
                return {"state": "renormalized", "key": wpkey}
            self._ensure_elec_sources()
            src_unit = self._elec_sources.get(wpkey)
            if src_unit:
                src_mods = W.first(W.first(wc, src_unit), "modifications")
                node = W.copy.deepcopy(W.first(src_mods, wpkey))
            else:
                node = W.copy.deepcopy(self._elec_template)
            _normalize_elec_entry(node)
            m[Name.of(wpkey)] = [node]
            self.char.put(W.WPC, wc)
            return {"state": "on", "key": wpkey}
        if not exists:
            return {"state": "already_off", "key": wpkey}
        del m[Name.of(wpkey)]
        self.char.put(W.WPC, wc)
        return {"state": "off", "key": wpkey}

    def _restore_pkgs_all(self):
        """把所有还原数据源都打开（惰性 + 缓存）：[(label, Path, Package)]。"""
        if getattr(self, "_restore_pkgs", None) is None:
            self._restore_pkgs = []
            for label, path in self._restore_source_defs():
                try:
                    if not path.is_file():
                        continue
                    pkg = W.Package("base_aces:" + label, path)
                    pkg.open()
                except Exception as e:
                    note("打开还原数据源失败（%s → %s）：%r" % (label, path, e))
                    continue
                self._restore_pkgs.append((label, path, pkg))
        return self._restore_pkgs

    def _repair_legacy_mounts(self):
        """开机修复旧版工具写坏的挂载行（幂等，改的是内存，用户安装后落盘）：

        1) 免费整机预设行里多余的 maxCount/validIfBought 去掉（否则对局拒绝出击）；
        2) 删掉工具命名风格（_user/_fix/_v2 结尾）但载具里已无同名预设的「孤儿行」。
        """
        try:
            wc = self.char.load(W.WPC)
        except Exception:
            return 0
        bad_shape = orphan = 0
        for unit in list(wc.keys()):
            u = W.first(wc, unit)
            ws2 = W.first(u, "weapons") if isinstance(u, dict) else None
            if not isinstance(ws2, dict):
                continue
            # 1) 坏形态：免费行带 maxCount+validIfBought（全库只有工具造的那几条）
            for k in list(ws2.keys()):
                e = W.first(ws2, k)
                if not isinstance(e, dict) or bool(W.gv(e, "isWeaponForCustomSlot")):
                    continue
                if W.gv(e, "maxCount") is None or W.gv(e, "validIfBought") is None:
                    continue
                if (W.num_plain(W.gv(e, "value")) or 0) > 0:
                    continue
                if (W.gvt(e, "reqModification") or "").strip():
                    continue
                for bad in ("maxCount", "validIfBought"):
                    try:
                        e.pop(Name.of(bad), None)
                    except Exception:
                        pass
                bad_shape += 1
            # 2) 孤儿行：wpcost 有键但载具里没有同名预设（只清工具命名风格的，原厂行不动）
            # 先按名字筛候选，没候选的载具不加载机体 blk（否则开机要解 1600+ 份 blk，太慢）
            cand = [str(k) for k in ws2.keys()
                    if re.search(r"(_user\d*|_fix|_v2)$", str(k), re.I)
                    and isinstance(W.first(ws2, k), dict)
                    and not bool(W.gv(W.first(ws2, k), "isWeaponForCustomSlot"))]
            if not cand:
                continue
            try:
                _kind, rel = self.unit_rel(str(unit))
            except Exception:
                rel = None
            if not rel:
                continue
            try:
                tree = self.aces.load(rel)
            except Exception:
                continue
            names = set()
            for p in W.all_of(W.first(tree, "weapon_presets"), "preset"):
                if isinstance(p, dict):
                    names.add(str(W.gvt(p, "name") or ""))
            for slot in W.all_of(W.first(tree, "WeaponSlots"), "WeaponSlot"):
                if not isinstance(slot, dict):
                    continue
                for pr in W.all_of(slot, "WeaponPreset"):
                    if isinstance(pr, dict):
                        names.add(str(W.gvt(pr, "name") or ""))
            cp = W.first(ws2, "custom_presets")
            if isinstance(cp, dict):
                for slot in W.all_of(cp, "slot"):
                    if isinstance(slot, dict):
                        for k2 in slot.keys():
                            if str(k2) != "index":
                                names.add(str(k2))
            for k in list(ws2.keys()):
                e = W.first(ws2, k)
                if not isinstance(e, dict) or bool(W.gv(e, "isWeaponForCustomSlot")):
                    continue
                name = str(k)
                if name in names or name == "custom_presets":
                    continue
                if not re.search(r"(_user\d*|_fix|_v2)$", name, re.I):
                    continue
                ws2.pop(Name.of(name), None)
                orphan += 1
        if bad_shape or orphan:
            self.char.put(W.WPC, wc)
            try:
                note(f"修复旧版挂载行：坏形态 {bad_shape} 条 / 孤儿行 {orphan} 条"
                     "（点「安装」后落盘；修好后对局可直接出击）")
            except Exception:
                pass
        return bad_shape + orphan

    def catalog_repair(self):
        """补齐 catalog 全部 unit 的必需字段（幂等）。"""
        path = self._tool_data_dir() / "modification-catalog.json"
        try:
            cat = json.loads(path.read_text(encoding="utf-8-sig"))
        except Exception as e:
            return {"ok": False, "error": "读 modification-catalog.json 失败：%r" % (e,)}
        fixed = {}
        for u, node in (cat.get("units") or {}).items():
            f = self._ensure_catalog_unit(node)
            if f:
                fixed[str(u)] = f
        if fixed:
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(cat, ensure_ascii=False, indent=2), encoding="utf-8")
            tmp.replace(path)
        return {"ok": True, "fixedUnits": len(fixed), "items": dict(list(fixed.items())[:100])}

    def modification_sync_state(self, unit=None):
        """诊断：这台车的改装件在"后端 catalog / 存档研究-拥有"里缺哪些（只读）。"""
        units = [unit] if unit else []
        if not units:
            return {"error": "需要 unit 参数"}
        u = self._canon_unit(units[0])
        try:
            cat = json.loads((self._tool_data_dir() / "modification-catalog.json").read_text(
                encoding="utf-8-sig"))
        except Exception as e:
            return {"error": "读 modification-catalog.json 失败：%r" % (e,)}
        node = (((cat.get("units") or {}).get(u) or {}).get("modules") or {})
        mods = self._tool_mods_of_unit(u)
        missing = [m for m in mods if m not in node]
        prof = {}
        prof_root = {}
        save_dir = self._game_save_dir()
        if save_dir is not None and (save_dir / "profile.sqlite3").is_file():
            try:
                import sqlite3
                conn = sqlite3.connect(str(save_dir / "profile.sqlite3"))
                try:
                    row = conn.execute("SELECT value FROM profile WHERE id=1").fetchone()
                    if row:
                        p = json.loads(row[0])
                        prof_root = p
                        prof = (p.get("modifications") or {}).get(u) or {}
                finally:
                    conn.close()
            except Exception as e:
                prof = {"error": repr(e)}
        # 大小写重复检测（登录失败/修复无效的根源）
        _dup_units = []
        try:
            _ut = cat.get("units") or {}
            _seen = {}
            for k in _ut.keys():
                _seen.setdefault(str(k).lower(), []).append(str(k))
            _dup_units = [v for v in _seen.values() if len(v) > 1]
        except Exception:
            _dup_units = []
        _dup_prof_units = []
        try:
            _mp = (prof_root.get("modifications") or {})
            _seen2 = {}
            for k in _mp.keys():
                _seen2.setdefault(str(k).lower(), []).append(str(k))
            _dup_prof_units = [v for v in _seen2.values() if len(v) > 1]
        except Exception:
            _dup_prof_units = []
        return {"unit": u, "mods": mods, "catalog": sorted(node.keys()),
                "duplicateCatalogKeys": _dup_units,
                "duplicateProfileKeys": _dup_prof_units,
                "missingInCatalog": missing,
                "profile": {"owned": prof.get("owned") or [], "enabled": prof.get("enabled") or [],
                            "research": prof.get("research") or {}},
                "saveDir": str(save_dir) if save_dir else None}

    def _sync_tool_modifications(self, units):
        """把工具加过的改装件同步进：① data/modification-catalog.json
        ② Save/<账号>/profile.sqlite3（owned/enabled/research，revision+1）③ profile.json 快照。
        返回 {unit: {"catalogAdded": [...], "profileAdded": [...]}, "revision": N}
        """
        g = W.GAME
        cat_path = self._tool_data_dir() / "modification-catalog.json"
        if not cat_path.is_file():
            return {"note": "没有 data/modification-catalog.json（非离线版？）"}
        try:
            cat = json.loads(cat_path.read_text(encoding="utf-8-sig"))
        except Exception as e:
            return {"error": "读 modification-catalog.json 失败：%r" % (e,)}
        # 全局定义（modClass/tier）与 wpcost 经济字段：用于生成 catalog 条目
        mk_blk = None
        try:
            mb = self.char.load("config/modifications.blk")
            mk_blk = W.first(mb, "modifications") or mb
        except Exception:
            mk_blk = {}
        wc = None
        try:
            wc = self.char.load(W.WPC)
        except Exception:
            wc = None

        save_dir = self._game_save_dir()
        db_path = (save_dir / "profile.sqlite3") if save_dir else None
        json_path = (save_dir / "profile.json") if save_dir else None
        conn = None
        prof = None
        revision = None
        if db_path is not None and db_path.is_file():
            try:
                import sqlite3
                conn = sqlite3.connect(str(db_path))
                row = conn.execute("SELECT revision,value FROM profile WHERE id=1").fetchone()
                if row:
                    revision, value = row
                    prof = json.loads(value)
                    try:
                        _crew_fixed = W.clamp_crew(prof)
                        if _crew_fixed:
                            prof_changed_by_clamp = True
                    except Exception:
                        prof_changed_by_clamp = False
            except Exception:
                if conn:
                    try:
                        conn.close()
                    except Exception:
                        pass
                conn = None
                prof = None

        added, prof_added = {}, {}
        _alias_all = {}
        _cat_changed = False
        try:
            for u in units:
                u = self._canon_unit(u)
                mods = self._tool_mods_of_unit(u)
                if not mods:
                    # 没有改装件的车（含跨过/新导入、工具读不到 unit blk 的载具）也保证
                    # catalog 有条目 + 必需字段，否则后端 DATA[unit] 缺失/字段不全。
                    _units_cat0 = cat.setdefault("units", {})
                    _k0 = _ci_key(_units_cat0, u) or u
                    if _ci_merge(_units_cat0, _k0):
                        _cat_changed = True
                    _n0 = _units_cat0.setdefault(_k0, {})
                    if self._ensure_catalog_unit(_n0):
                        _cat_changed = True
                        added.setdefault(u, [])  # 记为"已处理"，便于统计
                    continue
                # 母体专用 id → 真实 id（见 _LEGACY_MOD_ALIASES）；同时把 wpcost 里的旧条目迁掉
                _unit_mods = set()
                try:
                    _rel2, _t2 = self._unit_tree(u)
                    _um2 = W.first(_t2, "modifications")
                    if isinstance(_um2, dict):
                        _unit_mods = {str(k).lower() for k in _um2.keys()}
                except Exception:
                    _unit_mods = set()
                _migrated = []
                for _old in list(mods):
                    _new = _LEGACY_MOD_ALIASES.get(_old)
                    if _new and str(_old).lower() not in _unit_mods and str(_new).lower() in _unit_mods:
                        mods = [m for m in mods if m != _old]
                        if _new not in mods:
                            mods.append(_new)
                        _migrated.append((_old, _new))
                if _migrated:
                    _alias_all[u] = [{"from": a, "to": b} for a, b in _migrated]
                    try:
                        wc2 = self.char.load(W.WPC)
                        wm2 = W.first(W.first(wc2, self.wpcost_key(u)), "modifications")
                        if isinstance(wm2, dict):
                            for _old, _new in _migrated:
                                if W.first(wm2, _old) is not None and W.first(wm2, _new) is not None:
                                    del wm2[Name.of(_old)]
                            self.char.put(W.WPC, wc2)
                    except Exception:
                        pass
                    out_migrated = _migrated
                _units_cat = cat.setdefault("units", {})
                _ukeep = _ci_key(_units_cat, u) or u
                _dup_cat = _ci_merge(_units_cat, _ukeep)
                if _dup_cat:
                    _cat_changed = True
                    _alias_all.setdefault(u, [])
                    _alias_all[u].append({"mergedCatalogKeys": _dup_cat, "kept": _ukeep})
                _unode = _units_cat.setdefault(_ukeep, {})
                _fixed_fields = self._ensure_catalog_unit(_unode)
                if _fixed_fields:
                    _cat_changed = True
                node = _unode.setdefault("modules", {})
                _node_low = {str(k).lower() for k in node.keys()}
                wm = {}
                try:
                    wm = W.first(W.first(wc, self.wpcost_key(u)), "modifications") or {}
                except Exception:
                    wm = {}
                for mod in mods:
                    import re as _re2
                    _tool_made = _re2.search(r"_user\d*$", str(mod).lower()) is not None \
                        or _re2.search(r"_user\d*_", str(mod).lower()) is not None
                    # ★自带件（catalog 已有、且不是工具加的 *_user）完全跳过：
                    #   fix63/67 曾对每个 mod 都写 profile owned/enabled/research=1 →
                    #   自带研发弹被标成"已拥有"，游戏里不显示购买（且库存 0）→ 玩家报"全是 0、买不了"。
                    if str(mod).lower() in _node_low and not _tool_made:
                        continue
                    # ① catalog 缺就补（后端 available() 靠它判"能不能装"）
                    if str(mod).lower() not in _node_low:
                        d = W.first(mk_blk, mod) if isinstance(mk_blk, dict) else None
                        w = W.first(wm, mod) if isinstance(wm, dict) else None
                        cls = W.gvt(d, "modClass") if isinstance(d, dict) else ""
                        tier = int(self._mod_num(d, "tier", 1) or 1)
                        # 弹药（wpcost 里有 ammoCount/bulletsIconParam）在 catalog 里必须是 tier=0
                        # 且带 value/maxCount/ammoCount —— 后端 _supply_limit 只对 tier==0 生成补给，
                        # _supply_quote 还要求 price>0，否则游戏里就是「0 发、买不了」。
                        _is_ammo = isinstance(w, dict) and (
                            W.gv(w, "ammoCount") is not None
                            or W.gv(w, "bulletsIconParam") is not None)
                        entry = {"isHidden": False,
                                 "modClass": (cls or ("ammo" if _is_ammo else "protection")),
                                 "tier": (0 if _is_ammo else max(1, tier)),
                                 "repairCostCoef": float(self._mod_num(w, "repairCostCoef", 0.05) or 0.05),
                                 "reqExp": 0, "value": 0, "costGold": 0, "openCostGold": 0}
                        if _is_ammo:
                            for _f in ("ammoCount", "maxCount", "bulletsIconParam"):
                                _v = W.gv(w, _f)
                                if _v is not None:
                                    try:
                                        entry[_f] = int(W.num_plain(_v) or 0)
                                    except Exception:
                                        pass
                            _val = W.gv(w, "value")
                            try:
                                entry["value"] = int(W.num_plain(_val) or 0) if _val is not None else 10
                            except Exception:
                                entry["value"] = 10
                            if not entry["value"]:
                                entry["value"] = 10
                            entry.setdefault("ammoCount", 1)
                            entry.setdefault("maxCount", 60)
                            entry["validIfBought"] = True
                        node[mod] = entry
                        _node_low.add(str(mod).lower())
                        added.setdefault(u, []).append(mod)
                    # ② 存档：无论 catalog 是否已有，都确保"已研究/已拥有/已启用"
                    if prof is not None:
                        _mods_root = prof.setdefault("modifications", {})
                        _pkeep = _ci_key(_mods_root, u) or u
                        _dup_prof = _ci_merge(_mods_root, _pkeep)
                        if _dup_prof:
                            _alias_all.setdefault(u, [])
                            _alias_all[u].append({"mergedProfileKeys": _dup_prof, "kept": _pkeep})
                        st = _mods_root.setdefault(_pkeep, {"owned": [], "enabled": [], "research": {},
                                                            "target": "", "excess": 0})
                        for k in ("owned", "enabled"):
                            lst = st.setdefault(k, [])
                            if mod not in lst:
                                lst.append(mod)
                        rs = st.setdefault("research", {})
                        rs[mod] = max(int(rs.get(mod, 0) or 0), 1)
                        prof_added.setdefault(u, []).append(mod)
        finally:
            pass

        out = {"catalogAdded": added, "profileAdded": prof_added, "revision": revision}
        try:
            out["aliasesMigrated"] = _alias_all
        except Exception:
            pass
        if any(added.values()) or _cat_changed:
            try:
                tmp = cat_path.with_suffix(".tmp")
                tmp.write_text(json.dumps(cat, ensure_ascii=False, indent=2), encoding="utf-8")
                tmp.replace(cat_path)
                out["catalogWritten"] = True
            except Exception as e:
                out["catalogError"] = repr(e)
        if conn is not None and prof is not None and any(prof_added.values()):
            try:
                new_rev = int(revision or 0) + 1
                conn.execute("UPDATE profile SET revision=?,value=? WHERE id=1",
                             (new_rev, json.dumps(prof, ensure_ascii=False, separators=(",", ":"))))
                conn.commit()
                out["revision"] = new_rev
                out["profileWritten"] = True
                if json_path is not None:
                    try:
                        snap = {"schemaVersion": prof.get("schemaVersion", 2),
                                "revision": new_rev, "profile": prof}
                        json_path.write_text(json.dumps(snap, ensure_ascii=False),
                                             encoding="utf-8")
                        out["snapshotWritten"] = True
                    except Exception as e:
                        out["snapshotError"] = repr(e)
            except Exception as e:
                out["profileError"] = repr(e)
        elif conn is None and save_dir is not None:
            out["note"] = "存档目录里没有可读的 profile.sqlite3（只同步了 catalog）"
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
        return out

    def modification_repair_all(self, offset=0, limit=0):
        """一键全量修复：把 profile 里所有载具的"工具改装件账本"批量同步一次。

        覆盖历史遗留（fix63 之前加过改装件、但没同步过后端账本的车）。
        候选 = profile.sqlite3 的 ownedUnits ∪ modifications 的 key（含大小写变体，去重后
        交给 _sync_tool_modifications 统一做：别名迁移 + 大小写合并 + catalog 补字段 +
        owned/enabled/research 写入，**单个 sqlite 事务**）。
        支持 offset/limit 分批（几千台一次也行，但给了分批能力）。
        """
        save_dir = self._game_save_dir()
        db_path = (save_dir / "profile.sqlite3") if save_dir else None
        if db_path is None or not db_path.is_file():
            return {"ok": False, "error": "找不到 profile.sqlite3", "saveDir": str(save_dir)}
        units = set()
        try:
            import sqlite3
            conn = sqlite3.connect(str(db_path))
            try:
                row = conn.execute("SELECT value FROM profile WHERE id=1").fetchone()
            finally:
                conn.close()
            prof = json.loads(row[0]) if row else {}
            for u in (prof.get("ownedUnits") or []):
                units.add(str(u))
            for u in ((prof.get("modifications") or {}).keys()):
                units.add(str(u))
        except Exception as e:
            return {"ok": False, "error": "读存档失败：%r" % (e,)}
        ordered = sorted(units, key=lambda x: x.lower())
        total = len(ordered)
        off = max(0, int(offset or 0))
        lim = max(0, int(limit or 0))
        batch = ordered[off:] if not lim else ordered[off:off + lim]
        if not batch:
            return {"ok": True, "unitsScanned": 0, "unitsTotal": total, "unitsChanged": 0,
                    "offset": off, "nextOffset": None, "errors": []}
        try:
            res = self._sync_tool_modifications(batch)
        except Exception as e:
            return {"ok": False, "error": repr(e), "unitsScanned": 0, "unitsTotal": total}
        changed = set((res.get("catalogAdded") or {}).keys()) | set((res.get("profileAdded") or {}).keys())
        errors = []
        for k in ("catalogError", "profileError", "snapshotError", "error"):
            if res.get(k):
                errors.append("%s: %s" % (k, res[k]))
        next_off = None
        if lim and off + len(batch) < total:
            next_off = off + len(batch)
        return {"ok": True,
                "unitsScanned": len(batch), "unitsTotal": total,
                "unitsChanged": len(changed),
                "changedUnits": sorted(changed)[:200],
                "catalogAdded": sum(len(v) for v in (res.get("catalogAdded") or {}).values()),
                "profileAdded": sum(len(v) for v in (res.get("profileAdded") or {}).values()),
                "aliasesMigrated": res.get("aliasesMigrated") or {},
                "revision": res.get("revision"),
                "offset": off, "nextOffset": next_off,
                "errors": errors}

    def _sync_bullet_overrides(self, tree, want_blk, want_trig, triggers, n, drop=False):
        """把改装件 effects 里匹配的 Weapon.bullets 改成 n（或 drop=True 删除该字段）。"""
        triggers = {str(t or "").lower() for t in (triggers or [])}
        out = []
        for mod, w in self._iter_bullet_overrides(tree):
            wb = str(W.gvt(w, "blk") or "").replace("\\", "/").lower()
            trig = str(W.gvt(w, "trigger") or "")
            if want_blk:
                matched = wb == want_blk
            else:
                matched = (not want_trig or trig == want_trig) or (trig.lower() in triggers)
            if not matched:
                continue
            try:
                if drop:
                    w.pop(Name.of("bullets"), None)
                    out.append("modifications/%s/effects/.../Weapon[%s]/bullets=删除覆写" % (mod, trig or wb))
                else:
                    W.set_int(w, "bullets", n)
                    out.append("modifications/%s/effects/.../Weapon[%s]/bullets=%d" % (mod, trig or wb, n))
            except Exception as e:
                out.append("modifications/%s/... 同步失败：%r" % (mod, e))
        return out

    def _sync_belt_ammo_count(self, unit, belt_id, count):
        """把「这条弹链每种弹能带几发」同步到本车 wpcost（游戏内弹药列表/携弹数读的是这里）。

        游戏里弹药行 = char:wpcost/<本车>/modifications/<弹种改装键>，显示/可用数量用
        `ammoCount`（每次购买/装填发数）与 `maxCount`（补给上限）。只改炮文件的弹链弹数
        **不会**改这里 → 用户会看到「改完弹链游戏里没变化」。
        """
        try:
            wkey = self.wpcost_key(unit)
            if not wkey:
                return {"ok": False, "error": "本车不在 wpcost"}
            dmap = self._ammo_def_map()
            keys = [str(x) for x in (dmap["belt2keys"].get(str(belt_id)) or [])]
            if not keys:
                keys = [str(belt_id)]
            wc = self.char.load(W.WPC)
            u = W.first(wc, wkey)
            mods = W.first(u, "modifications")
            if not isinstance(mods, dict):
                return {"ok": False, "error": "本车 wpcost 没有 modifications"}
            n = 0
            for k in keys:
                e = W.first(mods, k)
                if not isinstance(e, dict):
                    continue
                W.set_int(e, "ammoCount", int(count))
                mc = W.num_plain(W.gv(e, "maxCount"))
                if mc is not None and int(count) > mc:
                    W.set_int(e, "maxCount", int(count))
                n += 1
            if n:
                self.char.put(W.WPC, wc)
            return {"ok": bool(n), "wpcostKey": wkey, "keys": keys[:8], "updated": n}
        except Exception as e:
            return {"ok": False, "error": str(e)[:200]}

    def ammo_chain_repair(self, unit, blk=None, bullet_name=None):
        """修复"局内看不到自制弹"：按 ammo_chain_diagnose 的 5 环把缺的补上。

        能补：孪生炮文件镜像 / 本车 wpcost 登记 / lang 名称 / 后端 catalog（走 _sync_tool_modifications）。
        不能补：炮文件里根本没有这发弹（aces 被覆盖/没装机）→ 返回 needReadd，让玩家重新加弹+保存并安装。
        """
        import re as _re
        bullet_name = str(bullet_name or "").strip()
        if not bullet_name:
            return {"ok": False, "error": "缺 bulletName"}
        rel, t = self._unit_tree(unit)
        # 找目标炮文件：优先传入 blk，否则从载具武器里找含这发弹（或同名 section）的炮
        target_rel = self.aces.resolve(blk) if blk else None
        gun_rels = []
        try:
            cw = W.first(t, "commonWeapons")
            for w in (W.all_of(cw, "Weapon") if isinstance(cw, dict) else []):
                b = W.gvt(w, "blk")
                r = self.aces.resolve(str(b)) if b else None
                if r:
                    gun_rels.append(r)
        except Exception:
            pass
        if target_rel is None:
            for gr in gun_rels:
                try:
                    gt = self.aces.load(gr)
                except Exception:
                    continue
                if any(str(W.gvt(b, "bulletName") or "") == bullet_name
                       for belt in W.gun_belts(gt) for b in belt["bullets"]
                       if isinstance(b, dict)):
                    target_rel = gr
                    break
        if target_rel is None:
            return {"ok": False, "needReadd": True,
                    "note": "载具的炮文件里找不到这发弹（多半是 aces 被覆盖/没装机）→ 请重新加弹并「保存并安装」"}
        gun = self.aces.load(target_rel)
        found = None
        for belt in W.gun_belts(gun):
            for b in belt["bullets"]:
                if isinstance(b, dict) and str(W.gvt(b, "bulletName") or "") == bullet_name:
                    found = (belt, b)
                    break
            if found:
                break
        if found is None:
            return {"ok": False, "needReadd": True, "blk": target_rel,
                    "note": "炮文件里没有这发弹（aces 被覆盖/没装机）→ 请重新加弹并「保存并安装」"}
        belt, bn = found
        rep = {"ok": True, "blk": target_rel, "belt": belt["id"], "bulletName": bullet_name,
               "fixed": []}
        node = W.copy.deepcopy(bn)

        # ① 孪生炮文件镜像（缺则补到同 id 弹链；没有同名 section 就补一个只含这发弹的 section）
        try:
            twins = self._twin_weapon_rels(target_rel) or []

            def _mirror(tt, _p):
                tb = next((x for x in W.gun_belts(tt) if x["id"] == belt["id"]), None)
                if tb is not None:
                    if any(isinstance(b, dict) and str(W.gvt(b, "bulletName") or "") == bullet_name
                           for b in tb["bullets"]):
                        return None
                    if tb["kind"] == "default":
                        return None        # 不往共享顶层 bullet 追加（同上）
                    cur = list(tb["node"].get(Name.of("bullet")) or [])
                    tb["node"][Name.of("bullet")] = cur + [W.copy.deepcopy(node)]
                    return True
                if belt["kind"] == "section":
                    sec = W.DictSection()
                    sec[Name.of("bullet")] = [W.copy.deepcopy(node)]
                    tt[Name.of(belt["id"])] = [sec]
                    return True
                return None

            twr = self._mirror_weapon_edit(twins, _mirror, None, "ammo_chain_repair")
            if twr:
                rep["fixed"].append("twins")
                rep["twins"] = twr
        except Exception as e:
            rep.setdefault("errors", []).append("twins: %r" % (e,))

        # ② 本车 wpcost 登记
        try:
            wc = self.char.load(W.WPC)
            wm = W.first(W.first(wc, self.wpcost_key(unit)), "modifications")
            if isinstance(wm, dict) and W.first(wm, bullet_name) is None:
                _base = _re.sub(r"_user\d*$", "", bullet_name)
                _src_mod = belt["id"] if belt["kind"] == "section" else _base
                _r = self._register_ammo(unit, _src_mod, bullet_name,
                                         bullet_name, None, 0)
                rep["fixed"].append("wpcost")
                rep["wpcost"] = _r
        except Exception as e:
            rep.setdefault("errors", []).append("wpcost: %r" % (e,))

        # ③ lang 名称
        try:
            _base = _re.sub(r"_user\d*$", "", bullet_name)
            rows, _bom = W.lang_rows(self.lang, "lang/units_weaponry.csv")
            if not any(bullet_name in ln for ln in rows):
                lr = W.lang_add_key(self.lang, _base, bullet_name, label_cn=bullet_name,
                                    short_cn=bullet_name, prefer="weaponry")
                rep["fixed"].append("lang")
                rep["lang"] = lr
        except Exception as e:
            rep.setdefault("errors", []).append("lang: %r" % (e,))

        # ④ 后端 catalog + profile（写 wpcost 后同步）
        try:
            rep["modSync"] = self._sync_tool_modifications([unit])
            rep["fixed"].append("catalog/profile")
        except Exception as e:
            rep.setdefault("errors", []).append("catalog: %r" % (e,))

        rep["note"] = ("已补：" + "、".join(rep["fixed"]) +
                       "。请「保存并安装到游戏」后进游戏看弹药列表；若仍看不到，用 "
                       "GET /api/ammo-chain?unit= 再查一次 missing。")
        return rep

    def _backend_sync_payload(self, wpcost_tree=None, units=None):
        """算出后端两个 JSON 的新内容（不落盘）。

        units: 只同步这些载具（装机时传本次改动的载具 id 集合）；None = 全量（自检/修复用）。
        返回 {ok, skipped, ent, cat, entChanged, catChanged, shaChanged, note}

        注意：respawn-support-catalog.json 是从 datamine 快照生成的，和当前 char 可能本来就
        有一批陈旧差异（实测 1148 台）。装机时按「本次改到的载具」定向同步，避免把无关的
        陈旧单位一起改写。
        """
        ent_path = W.GAME / "data/weapon-entitlements.json"
        cat_path = W.GAME / "data/respawn-support-catalog.json"
        if not ent_path.is_file() or not cat_path.is_file():
            return {"ok": False, "skipped": True,
                    "note": "该离线端没有 data/weapon-entitlements.json / respawn-support-catalog.json，无需同步"}
        try:
            ent = json.loads(ent_path.read_text(encoding="utf-8"))
            cat = json.loads(cat_path.read_text(encoding="utf-8"))
        except Exception as e:
            return {"ok": False, "error": "读取后端 JSON 失败：%s" % e}
        try:
            tree = wpcost_tree if wpcost_tree is not None else self.char.load(W.WPC)
        except Exception as e:
            return {"ok": False, "error": "读取 wpcost 失败：%s" % e}
        ent_units = ent.setdefault("units", {})
        cat_units = cat.setdefault("units", {})
        ent_changed = cat_changed = 0
        pool = list(tree.keys()) if units is None else [Name.of(str(u)) for u in units]
        for unit in pool:
            uid = str(unit)
            ut = W.first(tree, uid)
            if not isinstance(ut, dict):
                continue
            rules = self._entitlement_rules(ut)
            if rules is not None and uid in ent_units:
                cur = ent_units[uid] if isinstance(ent_units[uid], dict) else {}
                if (cur.get("moveType") != rules["moveType"] or cur.get("presets") != rules["presets"]
                        or cur.get("slots") != rules["slots"]):
                    cur.update(rules)          # 保留 requiredModDefinitions 等派生字段
                    ent_units[uid] = cur
                    ent_changed += 1
            if uid in cat_units:
                u = cat_units[uid] if isinstance(cat_units[uid], dict) else {}
                wb = W.first(ut, "weapons")
                changed = False
                if isinstance(wb, dict):
                    new_weapons = _blk_plain(wb)
                    if u.get("weapons") != new_weapons:
                        u["weapons"] = new_weapons
                        changed = True
                mods = W.first(ut, "modifications")
                cost_mods = {}
                if isinstance(mods, dict):
                    for k in mods.keys():
                        e = W.first(mods, k)
                        if isinstance(e, dict) and W.gv(e, "spawnCostMul") is not None:
                            cost_mods[str(k)] = {"spawnCostMul": W.num_plain(W.gv(e, "spawnCostMul"))}
                if cost_mods and u.get("modifications") != cost_mods:
                    u["modifications"] = cost_mods
                    changed = True
                dbp = W.first(ut, "defaultBeltParam")
                if isinstance(dbp, dict):
                    ndbp = _blk_plain(dbp)
                    if u.get("defaultBeltParam") != ndbp:
                        u["defaultBeltParam"] = ndbp
                        changed = True
                if changed:
                    cat_units[uid] = u
                    cat_changed += 1
        # entitlements 记录 char.vromfs.bin 的 sha256；装机后要更新
        sha_changed = False
        try:
            import hashlib as _hl
            _h = _hl.sha256()
            with open(W.CHAR, "rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    _h.update(chunk)
            _sha = _h.hexdigest()
            if ent.get("economySHA256") != _sha:
                ent["economySHA256"] = _sha
                sha_changed = True
        except Exception:
            pass
        return {"ok": True, "skipped": False, "ent": ent, "cat": cat,
                "entChanged": ent_changed, "catChanged": cat_changed, "shaChanged": sha_changed,
                "note": "已同步后端挂载校验数据（weapon-entitlements / respawn-support-catalog）；"
                        "后端有进程内缓存，需完全退出离线端再重开才生效"}

    def backend_catalogs_state(self):
        """后端挂载校验数据诊断（只读）：找「有自制武器但清单里没有」的单位。"""
        ent_p = W.GAME / "data/weapon-entitlements.json"
        cat_p = W.GAME / "data/respawn-support-catalog.json"
        out = {"ok": True, "entPath": str(ent_p), "catPath": str(cat_p),
               "exists": bool(ent_p.is_file() and cat_p.is_file()),
               "units": [], "missing": 0, "pendingEdits": bool(self.char.edited)}
        if not out["exists"]:
            out["note"] = "该离线端没有这两份后端清单，无需同步"
            return out
        try:
            ent = json.loads(ent_p.read_text(encoding="utf-8"))
            cat = json.loads(cat_p.read_text(encoding="utf-8"))
        except Exception as e:
            out["ok"] = False
            out["error"] = "读取后端清单失败：%s" % e
            return out
        ent_u = ent.get("units") or {}
        cat_u = cat.get("units") or {}
        custom_units = self._units_with_custom_weapons()
        keys_by_unit = self._custom_weapon_keys_by_unit()
        for uid in sorted(custom_units):
            ukey = [k for k in ent_u.keys() if k.lower() == str(uid).lower()]
            e_presets = set((ent_u[ukey[0]].get("presets") or {}).keys()) if ukey else set()
            ckey = [k for k in cat_u.keys() if k.lower() == str(uid).lower()]
            c_weapons = set((cat_u[ckey[0]].get("weapons") or {}).keys()) if ckey else set()
            want = keys_by_unit.get(uid) or []
            miss = [k for k in want if k not in c_weapons]
            row = {"unit": uid, "customWeapons": len(want),
                   "inEntitlements": bool(ukey), "inCatalog": bool(ckey),
                   "missingInCatalog": len(miss), "missingSample": miss[:5]}
            if miss or not ckey:
                out["missing"] += 1
            out["units"].append(row)
        out["note"] = ("有 %d 台车带自制武器（共 %d 件）；其中 %d 台的后端 respawn 清单缺条目 → "
                       "陆战（地面战）可能选不到/出生被判「无效挂载预设」。"
                       "点「修复后端挂载清单」或重新装机一次即可补上"
                       % (len(out["units"]), sum(len(v) for v in keys_by_unit.values()), out["missing"]))
        return out
        return out

    def backend_catalogs_repair(self):
        """修复：把「所有带自制武器的单位」重新同步进两份后端清单（需先装机落盘）。"""
        if self.char.edited:
            return {"ok": False, "error": "还有未安装的改动：请先点「保存并安装到游戏」，再修复后端清单"}
        units = self._units_with_custom_weapons()
        if not units:
            return {"ok": True, "entitlementUnits": 0, "catalogUnits": 0,
                    "note": "没有找到自制武器条目（无需修复）"}
        return self._sync_backend_catalogs(units=units)

    def _sync_backend_catalogs(self, wpcost_tree=None, write=True, paths=None, units=None):
        """装机后同步后端两个挂载校验 JSON。paths 仅供测试；units=本次改动的载具集合。"""
        p = self._backend_sync_payload(wpcost_tree, units=units)
        if not p.get("ok"):
            return {"ok": False, "skipped": bool(p.get("skipped")),
                    "error": p.get("error"), "note": p.get("note")}
        ent_changed, cat_changed, sha_changed = p["entChanged"], p["catChanged"], p["shaChanged"]
        if not (ent_changed or cat_changed or sha_changed):
            return {"ok": True, "skipped": False, "entitlementUnits": 0, "catalogUnits": 0,
                    "note": "后端挂载校验数据已是最新（无需改动）"}
        if write:
            ent_path, cat_path = (paths or (W.GAME / "data/weapon-entitlements.json",
                                            W.GAME / "data/respawn-support-catalog.json"))
            try:
                # 只写真正变了的文件：catalog 是排序紧凑编码，没必要为 sha 变化整体重写
                if ent_changed or sha_changed:
                    Path(ent_path).write_text(
                        json.dumps(p["ent"], ensure_ascii=False, separators=(",", ":")) + "\n",
                        encoding="utf-8")
                if cat_changed:
                    Path(cat_path).write_text(
                        json.dumps(p["cat"], ensure_ascii=False, sort_keys=True,
                                   separators=(",", ":")) + "\n",
                        encoding="utf-8", newline="\n")
            except Exception as e:
                return {"ok": False, "error": "写后端 JSON 失败：%s" % e,
                        "entitlementUnits": ent_changed, "catalogUnits": cat_changed}
        return {"ok": True, "skipped": False, "entitlementUnits": ent_changed,
                "catalogUnits": cat_changed, "shaChanged": sha_changed, "note": p["note"]}

    # ---------------- 安装
    def install(self, tag="webtool"):
        # 并发保护：先抢锁再干活。抢不到 = 已有装机/回滚在跑 → 立刻返回明确错误，
        # 绝不并发跑两个 Installer.run()（否则 aces 与 manifest 摘要会不一致，客户端起不来）。
        if not self._op_lock.acquire(blocking=False):
            return {"ok": False, "error": "已有任务在跑（安装/回滚），请稍等再试"}
        self.busy = "安装中"
        self.progress = []
        pre_mounts = None
        dirty_files = 0
        try:
            # 装机前先从内存账本统计「自制武器挂载状态」（Installer.run() 之后内存树会被清空）
            dirty_units = set()
            try:
                pre_mounts = self._mod_weapon_mounts()
                dirty_files = sum(len(p.dirty()) for p in self.packages)
                # 本次改到哪些载具（挂载会同时改「机体 blk + wpcost」）→ 只同步它们的后端数据
                for _p in self.packages:
                    for _rel in _p.dirty():
                        _low = str(_rel).lower()
                        for _pref in ("gamedata/flightmodels/", "gamedata/units/tankmodels/",
                                      "gamedata/units/ships/", "gamedata/units/humans/"):
                            if _low.startswith(_pref) and _low.endswith(".blk") \
                                    and "weaponpresets" not in _low:
                                dirty_units.add(_low.rsplit("/", 1)[-1][:-4])
                # 关键（陆历「自定义武器不可用」）：很久前做的自制武器，那台车这次没被改动，
                # 但它可能**从来没进过**后端的 weapon-entitlements / respawn-support-catalog 清单
                # → 空战能选（走机体 weapon_presets），陆战出生时被后端判「无效挂载预设」。
                # 这些单位一并纳入本次后端同步（数量个位数~几十台）。
                dirty_units |= self._units_with_custom_weapons()
            except Exception:
                pre_mounts, dirty_files = None, 0
            # 装机首轮失败自动重试一次：常见瞬时原因（游戏进程刚退出仍被判"在运行"、
            # Windows 上容器/清单被短暂占用、ACL 生效延迟）。失败时 Installer 不会清
            # edited（wtlib Installer.run 只在成功时 clear），所以重试是幂等安全的。
            _TRANSIENT = ("还在运行", "占用", "被锁", "Permission", "WinError 5", "WinError 32",
                          "拒绝访问", "AccessDenied", "sharing violation", "cannot access",
                          "另一个程序正在使用")
            rep = {}
            for _attempt in (1, 2):
                inst = W.Installer(self.packages, tag=tag,
                                   progress=lambda msg, **kw: self.progress.append(msg))
                rep = inst.run()
                self.progress = inst.report.get("steps", [])
                if rep.get("ok"):
                    if _attempt == 2:
                        rep["retried"] = True
                        note("安装首轮失败，自动重试后成功（瞬时占用/进程未退净）")
                    break
                _err = str(rep.get("error") or "")
                if _attempt == 2 or not any(t in _err for t in _TRANSIENT):
                    break
                note("安装失败（疑似瞬时原因），1.5 秒后自动重试一次：" + _err.splitlines()[0][:160])
                time.sleep(1.5)
            # 安装完成提示必须区分两类结果：写进容器 ≠ 游戏里能挂
            if rep.get("ok"):
                ms = {"containerFiles": dirty_files,
                      "containerNote": f"已写入容器：{dirty_files} 个改动文件（aces/char）"}
                if isinstance(pre_mounts, dict) and pre_mounts:
                    mounted_n = sum(1 for n in pre_mounts.values() if n > 0)
                    total_n = len(pre_mounts)
                    points = sum(pre_mounts.values())
                    ms.update({"weapons": total_n, "mountedWeapons": mounted_n,
                               "unmountedWeapons": total_n - mounted_n,
                               "mountedPoints": points})
                    _mn = f"玩家自制武器：已挂载 {mounted_n}/{total_n} 件（共 {points} 个挂点）"
                    if total_n - mounted_n > 0:
                        _mn += (f"，另有 {total_n - mounted_n} 件未挂载（游戏内不可见；"
                                "到「挂载」页用「＋ 弹药」挂上）")
                    ms["mountNote"] = _mn
                rep["mountSummary"] = ms
                self._mod_mounts = None   # 装机后按新归档重算
                note(ms["containerNote"] + ("；" + ms["mountNote"] if ms.get("mountNote") else ""))
            if rep.get("ok"):
                # 跨国/自定义副本：工具改的是 aces 里的独立成员，游戏读的是 Mod 包 native blk
                # → 装机后把这批**被改过**的副本写回 Mod 包，否则游戏里看到的还是旧值。
                try:
                    _n_cross = self._cross_flush_native()
                    if _n_cross:
                        note("跨国副本已回写 %d 个 Mod native blk" % _n_cross)
                except Exception as _e:
                    note("跨国副本回写失败（不影响装机）：%r" % (_e,))
            if rep.get("ok"):
                # WOP 后端还读 data/weapon-entitlements.json + data/respawn-support-catalog.json：
                # 不同步 → 机库能选但出生报「无效的载具挂载预设 / Unknown spawn weapon preset」。
                try:
                    ds = self._sync_backend_catalogs(units=dirty_units)
                except Exception as _e:
                    ds = {"ok": False, "error": str(_e)}
                rep["dataSync"] = ds
                if ds.get("note"):
                    note(ds["note"])
                # P0：把本次改动载具身上的"工具注入改装件"同步到后端两套账本
                # （catalog + profile.sqlite3），否则游戏里改装件灰着装不上。
                try:
                    _ms2 = self._sync_tool_modifications(sorted(dirty_units))
                    rep["modSync"] = _ms2
                    _added = sum(len(v) for v in (_ms2.get("profileAdded") or {}).values())
                    if _added:
                        note("后端改装账本已同步：%d 个改装件（catalog/存档研究·拥有）" % _added)
                except Exception as _e:
                    rep["modSync"] = {"error": repr(_e)}
                    note("后端改装账本同步失败（不影响装机）：%r" % (_e,))
                if ds.get("ok") and (ds.get("entitlementUnits") or ds.get("catalogUnits")):
                    note("  后端数据：weapon-entitlements 更新 %s 个单位 / respawn-support-catalog 更新 %s 个单位"
                         % (ds.get("entitlementUnits"), ds.get("catalogUnits")))
            if rep.get("ok"):
                # 装机成功后磁盘归档已换新，但服务端内存里可能还是装机前的旧归档/缓存
                # → 紧接着的 /api/ammo、/api/tank 仍会返回旧值，玩家会误判「改了没生效」。
                # 这里立刻重开归档，让读接口拿到装进游戏的新数据（不必手动 /api/reload）。
                # P0-4：先修 ACL，再重开归档。旧顺序是先 reopen（新 aces 可能暂时读不了）→
                # boot 直接失败 → ready=False / 改动被清 → 之后修好 ACL 也不会再打开。
                try:
                    rep["acesAcl"] = self._repair_aces_acl_now()
                    note("装机后 aces 权限检查/修复：%s"
                         % json.dumps(rep["acesAcl"], ensure_ascii=False)[:240])
                except Exception as _acl_exc:
                    rep["acesAclError"] = repr(_acl_exc)
                try:
                    self._reopen_after_install()
                    rep["reloaded"] = True
                    note("已重开归档：后续读接口直接返回装机后的新数据")
                except Exception as _e:
                    rep["reloaded"] = False
                    rep["reloadError"] = repr(_e)
                    rep["reopenFailed"] = True
                    note("⚠ 装机成功但重开归档失败（已保留未安装改动；请点「修复权限」或重新打开工具）：%r" % (_e,))
            if rep.get("ok"):
                # 权限已在 reopen 之前修过；这里只补「重建脚本补丁」（幂等）。
                try:
                    rep["acesAclPatch"] = self._ensure_aces_acl_patch()
                except Exception as _acl_exc:
                    rep["acesAclPatchError"] = repr(_acl_exc)
            self.last_install = {**rep, "when": time.strftime("%Y-%m-%d %H:%M:%S")}
            note(("安装成功" if rep["ok"] else "安装失败") + f"：{rep.get('error') or ''}")
            for k, v in (rep.get("sha") or {}).items():
                note(f"  {k} sha256 = {v[:16]}…")
            if rep.get("backup"):
                note(f"  备份 = {rep['backup']}")
            if rep.get("integrity"):
                note(f"  完整性 [OK] {rep['integrity']['ok_lines']} 项 / 异常 {rep['integrity']['bad_lines']} 项")
            return rep
        except Exception:
            self.last_install = {"ok": False, "error": traceback.format_exc(),
                                 "when": time.strftime("%Y-%m-%d %H:%M:%S")}
            note("安装异常：" + self.last_install["error"].splitlines()[-1])
            return self.last_install
        finally:
            self.busy = None
            try:
                self._op_lock.release()
            except Exception:
                pass
            with self._pending_lock:
                self._pending_cache.clear()   # Installer.run() 会清空 edited，明细缓存同步作废

    def _backend_file(self, name):
        return Path(W.GAME) / "backend" / name

    def _noloadoutbr_files(self):
        return (self._backend_file("mod_loader.py"),
                self._backend_file("dynamic_battle_ratings.py"))

    def _noloadoutbr_dir(self):
        return Path(W.GAME) / "Mod" / self.NO_LOADOUT_BR_ID

    def noloadoutbr_state(self):
        """开关状态：后端两处补丁 / 模组文件 / config 启用 / 是否完全生效。"""
        state = {"modId": self.NO_LOADOUT_BR_ID, "active": False,
                 "backendModLoader": False, "backendDynamicBR": False,
                 "modFiles": False, "enabled": False, "externalPatch": False,
                 "backup": [], "error": "",
                 "note": "改动后需要完全退出游戏再启动才生效（后端在游戏进程里运行）。"}
        try:
            ml, br = self._noloadoutbr_files()
            ml_text = _read_text_file(ml)[0] if ml.is_file() else ""
            br_text = _read_text_file(br)[0] if br.is_file() else ""
            state["backendModLoader"] = self.NOLOADOUTBR_KEY in ml_text
            state["backendDynamicBR"] = _DYN_BR_MARK in br_text
            state["backup"] = [str(p) for p in (
                ml.with_name(ml.name + ".bak-" + self.NOLOADOUTBR_BAK),
                br.with_name(br.name + ".bak-" + self.NOLOADOUTBR_BAK)) if p.is_file()]
            d = self._noloadoutbr_dir()
            state["modFiles"] = (d / "mod.json").is_file() and (d / "rules.json").is_file()
            state["enabled"] = self._mod_enabled_now(self.NO_LOADOUT_BR_ID)
            state["active"] = bool(state["backendModLoader"] and state["backendDynamicBR"]
                                   and state["modFiles"] and state["enabled"])
            state["externalPatch"] = bool((state["backendModLoader"] or state["backendDynamicBR"])
                                          and not state["backup"])
        except Exception as exc:
            state["error"] = str(exc)[:200]
        return state

    def _apply_noloadoutbr_backend(self):
        """给游戏 backend 打两处补丁（先编译校验、再备份、最后原子写）。"""
        changed = []
        ml, br = self._noloadoutbr_files()
        for path in (ml, br):
            if not path.is_file():
                raise ValueError("找不到 %s（游戏目录设置不对？）" % path)
        text, bom, nl = _read_text_file(ml)
        new, ch = _patch_mechanics_key(text, self.NOLOADOUTBR_KEY, self.NOLOADOUTBR_VALUE)
        if ch:
            _compile_check(new, ml)
            _backup_once(ml, self.NOLOADOUTBR_BAK)
            _write_text_atomic(ml, new, bom, nl)
            changed.append(ml.name)
        text, bom, nl = _read_text_file(br)
        new, ch = _patch_validate_loadout(text)
        if ch:
            _compile_check(new, br)
            _backup_once(br, self.NOLOADOUTBR_BAK)
            _write_text_atomic(br, new, bom, nl)
            changed.append(br.name)
        return changed

    def _restore_noloadoutbr_backend(self):
        """反向移除补丁：优先按补丁片段移除；移除结果与备份一致才整文件还原。"""
        changed = []
        ml, br = self._noloadoutbr_files()
        specs = ((ml, lambda t: _unpatch_mechanics_key(t, self.NOLOADOUTBR_KEY, self.NOLOADOUTBR_VALUE),
                  self.NOLOADOUTBR_KEY),
                 (br, _unpatch_validate_loadout, _DYN_BR_MARK))
        for path, unpatch, marker in specs:
            if not path.is_file():
                continue
            text, bom, nl = _read_text_file(path)
            if marker not in text:
                continue
            new = unpatch(text)
            if new == text:
                continue
            bak = path.with_name(path.name + ".bak-" + self.NOLOADOUTBR_BAK)
            if bak.is_file():
                bak_text = _read_text_file(bak)[0]
                if new.strip() == bak_text.strip():      # 期间没人改过游戏文件 → 直接还原原始字节
                    _write_bytes_atomic(path, bak.read_bytes())
                    changed.append(path.name + "（还原 .bak）")
                    continue
            _compile_check(new, path)
            _write_text_atomic(path, new, bom, nl)
            changed.append(path.name + "（只移除补丁片段）")
        return changed

    def _write_noloadoutbr_mod(self):
        d = self._noloadoutbr_dir()
        d.mkdir(parents=True, exist_ok=True)
        mod = {
            "apiVersion": 1,
            "id": self.NO_LOADOUT_BR_ID,
            "name": "解除挂载权重限制",
            "version": "1.0.0",
            "description": ("允许任意武器/挂载无视动态权重步骤出战，不再提示"
                            "「所选挂载超过该载具在本场对局锁定的权重」。"
                            "由 WT 改模工具开关生成，关闭开关即删除本模组。"),
            "defaultEnabled": True,
            "mechanics": "rules.json",
        }
        _write_bytes_atomic(d / "mod.json",
                            (json.dumps(mod, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        _write_bytes_atomic(d / "rules.json",
                            (json.dumps({self.NOLOADOUTBR_KEY: 1}, ensure_ascii=False, indent=2)
                             + "\n").encode("utf-8"))
        return d

    def _remove_noloadoutbr_mod(self):
        d = self._noloadoutbr_dir()
        if d.is_dir() and d.name == self.NO_LOADOUT_BR_ID:
            shutil.rmtree(d, ignore_errors=True)
        return not d.exists()

    def _verify_noloadoutbr(self, mode):
        """用游戏自己的 backend 实测：包能编译 + validate_loadout 的放行/拦截行为。"""
        mode = "on" if str(mode) == "on" else "off"
        game_py = Path(W.GAME) / "runtime" / "python" / "python.exe"
        python = str(game_py) if game_py.is_file() else sys.executable
        script = r'''
import json, sys
from pathlib import Path
proj = Path(__GAME__)
sys.path.insert(0, str(proj / "backend"))
import mod_loader, dynamic_battle_ratings
catalog = json.loads((proj / "data/unit-catalog.json").read_text(encoding="utf-8-sig"))["units"]
doc, rows, files = mod_loader.compile_packages(proj, catalog)
row = next((r for r in rows if r["id"] == "noloadoutbr"), None)
out = {"compileError": (row or {}).get("error", "missing"), "mechanics": doc.get("mechanics", {})}
unit = preset = None
for name, rules in dynamic_battle_ratings.DATA.items():
    for pname, steps in (rules.get("presets") or {}).items():
        if steps and pname:
            unit, preset = name, pname
            break
    if unit:
        break
out["probe"] = [unit, preset]
if unit:
    frozen = {"mrankDeltaByUnit": {unit: 0}}
    loadout = {"weapon": preset, "custom": {}, "customSlots": []}
    try:
        dynamic_battle_ratings.validate_loadout(
            {"modRules": {"allowOverBattleRatingLoadout": 1}, "modeRules": frozen}, unit, loadout)
        out["allowPass"] = True
    except Exception as exc:
        out["allowPass"] = False
        out["allowError"] = str(exc)[:80]
    try:
        dynamic_battle_ratings.validate_loadout(
            {"modRules": {}, "modeRules": frozen}, unit, loadout)
        out["offPass"] = True
    except Exception as exc:
        out["offPass"] = False
        out["offError"] = str(exc)[:80]
print("WTVERIFY:" + json.dumps(out, ensure_ascii=False))
'''.replace("__GAME__", json.dumps(str(W.GAME)))
        try:
            proc = subprocess.run([python, "-X", "utf8", "-c", script], cwd=str(W.GAME),
                                  capture_output=True, text=True, encoding="utf-8",
                                  errors="replace", timeout=240,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except Exception as exc:
            return {"ok": False, "mode": mode, "detail": "校验进程启动失败：%r" % (exc,)}
        payload = None
        for line in (proc.stdout or "").splitlines():
            if line.startswith("WTVERIFY:"):
                try:
                    payload = json.loads(line[len("WTVERIFY:"):])
                except Exception:
                    payload = None
        if payload is None:
            return {"ok": False, "mode": mode,
                    "detail": "校验无有效输出：%s" % ((proc.stderr or proc.stdout or "")[-300:])}
        mech = payload.get("mechanics") or {}
        probe = payload.get("probe") or [None, None]
        if mode == "on":
            ok = (payload.get("compileError") == ""
                  and mech.get(self.NOLOADOUTBR_KEY) == 1
                  and (payload.get("allowPass") is True or not probe[0]))
        else:
            ok = (payload.get("compileError") == "missing"
                  and payload.get("allowPass") is False
                  and (payload.get("offPass") is False or not probe[0]))
        return {"ok": bool(ok), "mode": mode, "detail": payload}

    def noloadoutbr_set(self, on):
        """打开/关闭「解除挂载权重限制」：三处一起改、失败自动回滚、改完实测。"""
        if not isinstance(on, bool):
            raise ValueError("on 必须是 true/false")
        if on:
            try:
                changed = self._apply_noloadoutbr_backend()
                self._write_noloadoutbr_mod()
                self._set_mod_enabled(self.NO_LOADOUT_BR_ID, True)
            except Exception as exc:
                try:
                    self._restore_noloadoutbr_backend()
                    self._remove_noloadoutbr_mod()
                    self._set_mod_enabled(self.NO_LOADOUT_BR_ID, False)
                except Exception:
                    pass
                return self._state_payload(self.noloadoutbr_state(), False,
                                           error="开启失败，已自动回滚：%s" % str(exc)[:240])
            verify = self._verify_noloadoutbr("on")
            if not verify.get("ok"):
                try:
                    self._restore_noloadoutbr_backend()
                    self._remove_noloadoutbr_mod()
                    self._set_mod_enabled(self.NO_LOADOUT_BR_ID, False)
                except Exception:
                    pass
                return self._state_payload(self.noloadoutbr_state(), False,
                                           error="开启后实测未通过，已自动回滚", verify=verify)
            note("已开启「解除挂载权重限制」：backend 两处补丁 + Mod/%s + config 启用；需重启游戏生效"
                 % self.NO_LOADOUT_BR_ID)
            return self._state_payload(self.noloadoutbr_state(), True, on=True, changed=changed,
                                       verify=verify,
                                       note="已开启：挂载不再受动态权重限制。完全退出游戏再启动后生效。")
        try:
            changed = self._restore_noloadoutbr_backend()
            self._remove_noloadoutbr_mod()
            self._set_mod_enabled(self.NO_LOADOUT_BR_ID, False)
        except Exception as exc:
            return self._state_payload(self.noloadoutbr_state(), False,
                                       error="关闭/还原失败：%s" % str(exc)[:240])
        verify = self._verify_noloadoutbr("off")
        if verify.get("ok"):
            note("已关闭「解除挂载权重限制」：backend 补丁已还原、Mod/%s 已删除、config 已撤销"
                 % self.NO_LOADOUT_BR_ID)
        else:
            note("关闭「解除挂载权重限制」后实测异常：%s"
                 % json.dumps(verify.get("detail"), ensure_ascii=False)[:300])
        return self._state_payload(self.noloadoutbr_state(), True, on=False, changed=changed,
                                   verify=verify,
                                   note=("已关闭并还原：恢复原版「所选挂载超过该载具在本场对局锁定的权重」校验。"
                                         "完全退出游戏再启动后生效。"))

    def _rebuild_script(self):
        return Path(W.GAME) / "tools" / "rebuild_mod_resources.py"

    def aces_fix_state(self):
        state = {"patched": False, "backup": "", "aces": {},
                 "lastRepair": getattr(self, "_aces_acl_last", None), "error": ""}
        try:
            path = self._rebuild_script()
            if path.is_file():
                state["patched"] = _ACES_ACL_MARK in _read_text_file(path)[0]
                bak = path.with_name(path.name + ".bak-" + self.ACES_ACL_BAK)
                state["backup"] = str(bak) if bak.is_file() else ""
            else:
                state["error"] = "找不到 tools/rebuild_mod_resources.py"
        except Exception as exc:
            state["error"] = str(exc)[:200]
        state["aces"] = {str(p): ("readable" if _acl_readable(p) else "denied")
                         for p in self._aces_files() if p.is_file()}
        return state

    def _ensure_aces_acl_patch(self):
        path = self._rebuild_script()
        if not path.is_file():
            return {"ok": False, "error": "找不到 tools/rebuild_mod_resources.py"}
        text, bom, nl = _read_text_file(path)
        if _ACES_ACL_MARK in text:
            return {"ok": True, "changed": False}
        new, ch = _patch_rebuild_aces_acl(text)
        if not ch:
            return {"ok": True, "changed": False}
        _compile_check(new, path)
        _backup_once(path, self.ACES_ACL_BAK)
        _write_text_atomic(path, new, bom, nl)
        note("已给 tools/rebuild_mod_resources.py 注入 aces 权限自愈补丁"
             "（以后游戏重建资源不会再弄丢权限）")
        return {"ok": True, "changed": True}

    def _restore_aces_acl_patch(self):
        path = self._rebuild_script()
        if not path.is_file():
            return {"ok": False, "error": "找不到 tools/rebuild_mod_resources.py"}
        text, bom, nl = _read_text_file(path)
        if _ACES_ACL_MARK not in text:
            return {"ok": True, "changed": False, "note": "重建脚本本来就没有本工具的补丁"}
        new = _unpatch_rebuild_aces_acl(text)
        if new == text:
            return {"ok": False, "error": "找到补丁标记但无法按特征行移除，未改动文件"}
        bak = path.with_name(path.name + ".bak-" + self.ACES_ACL_BAK)
        if bak.is_file():
            bak_text = _read_text_file(bak)[0]
            if new.strip() == bak_text.strip():
                _write_bytes_atomic(path, bak.read_bytes())
                return {"ok": True, "changed": True, "note": "已从 .bak 还原重建脚本"}
        _compile_check(new, path)
        _write_text_atomic(path, new, bom, nl)
        return {"ok": True, "changed": True,
                "note": "已按补丁片段移除（游戏脚本被更新过，未用旧备份覆盖）"}

    def _repair_aces_acl_now(self):
        res = repair_acl_files(self._aces_files())
        self._aces_acl_last = {"at": time.strftime("%Y-%m-%d %H:%M:%S"), "result": res}
        return res

    def _open_packages_with_acl_fix(self):
        """打开归档；权限被锁死时逐级自救（普通权限也能起来）：

        ① Python 侧 icacls/takeown（`_repair_aces_acl_now`，**需要管理员权限**）；
        ② 修不动 → 回退 **UAC 提权脚本** `fix_aces_acl.ps1`（`_try_fix_acl`，会自己弹 UAC）；
        ③ 仍失败 → 抛**人话**错误（不再把原始 PermissionError 堆栈丢给启动流程）。

        背景：管理员启动过游戏/被管理员重建过的 aces.vromfs.bin，普通用户会读不了；
        旧实现只做 ①，普通权限下 takeown/icacls 本身就会失败 → 再 open 仍报错 → 整个工具崩。
        """

        def _attempt():
            for p in self.packages:
                p.open()

        try:
            _attempt()
            return
        except Exception as exc:
            if "Permission" not in (type(exc).__name__ + str(exc))                     and "拒绝访问" not in str(exc):
                raise
            note("检测到资源包权限问题（%s），先尝试 Python 侧修复…" % type(exc).__name__)
            # ① Python 侧（需管理员）
            try:
                res = self._repair_aces_acl_now()
                note("aces 权限自动修复（Python）：%s"
                     % json.dumps(res, ensure_ascii=False)[:300])
            except Exception as exc2:
                note("aces 权限自动修复（Python）失败：%r" % (exc2,))
            try:
                _attempt()
                return
            except Exception:
                pass
            # ② 回退 UAC 提权脚本（会请求管理员）
            try:
                uac = _try_fix_acl()
                note("aces 权限回退 UAC 提权修复：%s"
                     % json.dumps(uac, ensure_ascii=False)[:300])
            except Exception as exc3:
                note("aces 权限回退 UAC 修复失败：%r" % (exc3,))
            try:
                _attempt()
                return
            except Exception:
                pass
            # ③ 仍失败：人话错误（不带原始堆栈），交给 boot 的 acl_denied 分支展示
            _c = ""
            try:
                _c = str(self.packages[0].container) if self.packages else ""
            except Exception:
                _c = ""
            raise RuntimeError(
                "资源包被系统权限锁住，当前用户读不了（Permission denied%s）。\n"
                "处理办法：完全退出游戏后 ① 点页面上的「修复权限」重试；"
                "② 或右键工具目录的「修复aces权限.cmd」→ 以管理员身份运行；"
                "③ 若刚才用管理员启动过游戏，用普通权限重开一次游戏即可。"
                % (("：" + _c) if _c else ""))

    def aces_fix_action(self, action):
        action = str(action or "repair")
        if action == "repair":
            res = self._repair_aces_acl_now()
            note("手动修复 aces 权限：%s" % json.dumps(res, ensure_ascii=False)[:300])
            ok = all(v in ("readable", "granted", "reset", "missing") for v in res.values())
            return self._state_payload(self.aces_fix_state(), ok, action=action, result=res)
        if action == "apply":
            rep = self._ensure_aces_acl_patch()
            return self._state_payload(self.aces_fix_state(), bool(rep.get("ok")),
                                       action=action, result=rep)
        if action == "restore":
            rep = self._restore_aces_acl_patch()
            return self._state_payload(self.aces_fix_state(), bool(rep.get("ok")),
                                       action=action, result=rep)
        raise ValueError("未知 action：%s" % action)

    def _noloadoutbr_selfcheck(self):
        """启动自检：游戏升级可能覆盖 backend 文件。

        若 Mod/noloadoutbr 还在、但 backend 补丁没了（典型：游戏更新把 mod_loader.py
        / dynamic_battle_ratings.py 换回原版），整包会报「未知或越界的机制参数」。
        这里自动把两处补丁补回（幂等），并重新确认 config 启用。
        """
        state = self.noloadoutbr_state()
        if state.get("modFiles") and not (state.get("backendModLoader")
                                          and state.get("backendDynamicBR")):
            changed = self._apply_noloadoutbr_backend()
            self._set_mod_enabled(self.NO_LOADOUT_BR_ID, True)
            note("检测到挂载权重模组存在但 backend 补丁缺失（可能被游戏更新覆盖），"
                 "已自动补回：%s" % (", ".join(changed) or "无需改动"))
            return {"repaired": True, "changed": changed}
        return {"repaired": False}

    def _reopen_after_install(self):
        """装机成功后重开归档：让下一次读接口立刻看到「装进游戏」的新数据。

        P0-4 修复：
        * **不再先清 edited**（旧实现先 close+清空+ready=False 再 boot，boot 失败就把用户改动
          一起丢掉，界面还 503 —— 审计窗口里真发生过）；
        * 失败**重试一次**（新写的 client aces 可能刚写完 ACL 还没生效/被杀软短暂占用）；
        * 仍失败 → 恢复全部内存改动、保持 ready=False、错误写进 report，交给前端提示
          「修权限 / 重开归档」，绝不静默清空。
        """
        saved = {}
        for pk in self.packages:
            try:
                saved[pk.key] = dict(pk.edited)
            except Exception:
                saved[pk.key] = {}
        for pk in self.packages:
            try:
                pk.close()
            except Exception:
                pass
        self.ready = False
        last_err = None
        for attempt in (1, 2):
            try:
                self.boot()
                if self.ready:
                    break
                last_err = RuntimeError(self.err or "boot() 后仍未就绪")
            except Exception as e:
                last_err = e
            self._step_error = repr(last_err)
            if attempt == 1:
                # 重试间隙清掉 err：否则这 0.8s 里 /api/status 会把徽标误报成「启动失败」，
                # 而实际上还在重试，下一次可能就成功了 → 徽标「就绪/启动失败」反复横跳。
                self.err = None
                time.sleep(0.8)
        if not self.ready:
            # 恢复用户改动（boot 失败时 Package.edited 可能被 boot 流程动过，这里以快照为准）
            for pk in self.packages:
                try:
                    pk.edited.clear()
                    pk.edited.update(saved.get(pk.key) or {})
                except Exception:
                    pass
            raise RuntimeError("重开归档失败（已保留 %d 个文件的未安装改动）：%r"
                              % (len(saved), last_err))
        # 成功后才清空改动与树缓存
        for pk in self.packages:
            try:
                pk.edited.clear()
                pk._trees.clear()
            except Exception:
                pass

    def status(self):
        return {
            "ready": self.ready, "error": self.err, "port": PORT,
            "units": self._safe(lambda: len(self.units), 0), "meta": self.meta,
            "warmup": self._safe(lambda: dict(self.warmup), {}),
            "sync": self._safe(SYNC.snapshot, {}),   # 进度（前端轮询 /api/sync）
            "busy": self.busy, "progress": self.progress[-40:],
            "dirty": self._safe(lambda: {p.key: p.dirty() for p in self.packages if p.edited}, {}),
            # Mod/ 目录（跨国/自定义副本）的待生效状态：不经过 aces/char 内存包，
            # 但玩家要能看到「已改、还没生效」，并让「保存并安装」按钮亮起来。
            "mods": self._safe(self.mods_pending_state, {}),
            "lastInstall": self.last_install,
            "log": MSG[-40:],
            "logJa": self._safe(lambda: [_log_ja(m) for m in MSG[-40:]], []),
            "logLangs": self._safe(lambda: {lg: [_log_lang(m, lg) for m in MSG[-40:]]
                                    for lg in ("ja", "en", "ru", "ko")}, {}),
            # 跨国复制写 vehicles.json 时的目标格式（由游戏 backend/mod_loader.py 白名单决定）
            "modLoader": self._safe(self._cross_mod_probe, {}),
            # 便捷开关：解除「挂载超过权重」限制 / aces 权限自动修复（设置页用）
            "noloadoutbr": self._safe(self.noloadoutbr_state, {}),
            "acesFix": self._safe(self.aces_fix_state, {}),
            "game": self._safe(self._cached_proc_running, None),
            "python": self._safe(self._cached_python_running, 0),
            "work": self._safe(lambda: str(W.WT_HOME), ""),
            "version": self._safe(lambda: ".".join(map(str, W.VERSION)), ""),
            "toolVersion": W.TOOL_VERSION,
            "gamePath": self._safe(lambda: str(W.GAME) if W.GAME else None, None),
            "integrity": {"ok": self._safe(lambda: self.integrity_ok, True),
                          "msg": self._safe(lambda: self.integrity_msg, "")},
        }
