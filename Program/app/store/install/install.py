# -*- coding: utf-8 -*-
"""app/store/install/install.py —— A1 机械拆分（方法体逐字符未改）。"""

from ...core import (
    DEV, INTEG, MSG, Name, PORT, Path, ROOT, SYNC, W, _ACES_ACL_MARK, _DEVICE_WPCOST_KEY,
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
    """A1 子 mixin（install）：方法体逐字符未改。"""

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
        self._weapon_twin_groups = None   # 武器孪生整组关系（fix269；重开归档后按新归档重建）
        self._last_twins_skipped = []     # 最近一次镜像跳过的副本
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

    def _refresh_air_weapon_seekers(self, rels):
        """fix295：刷新游戏 data/air-weapon-seekers.json 的对应条目（改制导后分类/哈希不陈旧）。

        游戏侧该文件由 tools/build_air_weapon_seekers.py 从包内 rocketguns 生成：
          seeker：guidanceType=optical + opticalSeeker → 'ir'；radar + radarSeeker →
                  'arh'(active)/'sarh'；其它 = guidanceType；
          projectile：rocket.bulletName（缺省用文件名）；source：相对路径；
          sourceSha256：归档成员**原始字节**的 sha256（不是解码文本）。
        这里只改本次装机编辑过的 rocketguns/*.blk 对应条目（其它条目一律不动；不在清单里的
        新武器不新增），按**装机后**包内当前值重算；只在条目真的变了才写文件。
        写入前备份旧文件到 work/_backup_air-seekers/（失败不影响装机）。
        """
        import hashlib as _hl
        f = W.GAME / "data" / "air-weapon-seekers.json"
        out = {"file": str(f), "updated": [], "skipped": [], "changed": False}
        if not rels:
            out["note"] = "本次没有改动 rocketguns/*.blk，无需刷新"
            return out
        if not f.is_file():
            out["note"] = "该离线端没有 data/air-weapon-seekers.json，无需刷新"
            return out
        try:
            doc = json.loads(f.read_text(encoding="utf-8"))
            wp = doc.get("weapons") if isinstance(doc, dict) else None
            if not isinstance(wp, dict):
                raise KeyError("缺 weapons 段")
        except Exception as e:
            out["error"] = "读取 %s 失败：%r" % (f, e)
            return out
        for rel in (rels or []):
            rel = str(rel).lower()
            stem = rel.rsplit("/", 1)[-1]
            if stem.endswith(".blk"):
                stem = stem[:-4]
            key = "rocketguns_" + stem
            if key not in wp:
                out["skipped"].append(key)     # 自制/变体武器不在游戏清单里 → 不新增
                continue
            try:
                raw = self.aces.raw(rel)
                tree = self.aces.load(rel)
                rnode = W.rocket_of(tree)
                gd = W.first(rnode, "guidance") if isinstance(rnode, dict) else None
                if not isinstance(gd, dict):
                    out["skipped"].append(key + "（无 guidance）")
                    continue
                gt = str(W.gvt(rnode, "guidanceType") or "").strip()
                optical = W.first(gd, "opticalSeeker")
                radar = W.first(gd, "radarSeeker")
                if gt == "optical" and isinstance(optical, dict):
                    seeker = "ir"
                elif gt == "radar" and isinstance(radar, dict):
                    seeker = "arh" if bool(W.gv(radar, "active")) else "sarh"
                else:
                    seeker = gt
                old = wp.get(key) or {}
                new = {
                    "projectile": str(W.gvt(rnode, "bulletName") or stem),
                    "seeker": seeker,
                    "source": str(old.get("source") or ("gamedata/weapons/rocketguns/%s.blk" % stem)),
                    "sourceSha256": _hl.sha256(raw).hexdigest(),
                }
                if new != old:
                    wp[key] = new
                    out["updated"].append({key: {"seeker": seeker,
                                                 "sha": new["sourceSha256"][:12],
                                                 "oldSeeker": old.get("seeker"),
                                                 "oldSha": str(old.get("sourceSha256") or "")[:12]}})
            except Exception as e:
                out["skipped"].append("%s（err:%r）" % (key, e))
        if out["updated"]:
            try:
                bdir = W.GAME / "work" / "_backup_air-seekers"
                bdir.mkdir(parents=True, exist_ok=True)
                bfile = bdir / ("air-weapon-seekers.%s.json" % time.strftime("%Y%m%d-%H%M%S"))
                if not bfile.exists():
                    bfile.write_bytes(f.read_bytes())
            except Exception:
                pass
            try:
                f.write_text(json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                             encoding="utf-8")
                out["changed"] = True
            except Exception as e:
                out["error"] = "写 %s 失败：%r" % (f, e)
        return out

    def install(self, tag="webtool", cancel_event=None, on_progress=None, changes=None):
        _aces_before = None
        _t0 = time.time()
        # fix343：跨工具 lock（自己持有则刷新；别的活工具占着 → 拒绝）+ 磁盘空间预检
        W.ensure_tool_lock("install")
        try:
            _need = 32 * 1024 * 1024 + int(2.5 * sum(
                (p.container.stat().st_size if getattr(p, "container", None) is not None and p.container.exists() else 0)
                for p in self.packages if (p.edited or getattr(p, "dropped", None))))
            W.ensure_disk_space(_need, "安装")
        except RuntimeError:
            raise
        except Exception:
            pass
        # fix341（5.3）：本次安装 changes 摘要（写进备份 changes.json + data/install-history.json）
        try:
            _ch_raw = list(changes) if changes is not None else list(getattr(self, "_draft_changes", None) or [])
            _ch_sum = W.summarize_changes(_ch_raw)
        except Exception:
            _ch_raw, _ch_sum = [], []
        try:
            import hashlib as _hl0
            _ap0 = W.GAME / "client" / "aces.vromfs.bin"
            if _ap0.is_file():
                _aces_before = _hl0.sha256(_ap0.read_bytes()).hexdigest()
        except Exception:
            _aces_before = None
        # 并发保护：先抢锁再干活。抢不到 = 已有装机/回滚在跑 → 立刻返回明确错误，
        # 绝不并发跑两个 Installer.run()（否则 aces 与 manifest 摘要会不一致，客户端起不来）。
        if not self._op_lock.acquire(blocking=False):
            return {"ok": False, "error": "已有任务在跑（安装/回滚），请稍等再试"}
        self.busy = "安装中"
        self.progress = []
        pre_mounts = None
        dirty_files = 0
        # fix295：本次编辑过的 rocketguns/*.blk（装机后要按包内当前值刷新游戏
        # data/air-weapon-seekers.json 的对应条目：seeker 分类 + sourceSha256）
        _rg_edited = []
        try:
            for _p in self.packages:
                if getattr(_p, "key", "") == "aces":
                    for _rel in _p.dirty():
                        _low = str(_rel).lower()
                        if _low.startswith("gamedata/weapons/rocketguns/") and _low.endswith(".blk"):
                            _rg_edited.append(_low)
        except Exception:
            _rg_edited = []
        try:
            # fix290 B：用户改过的车（有每车原版快照的 unit）——安装时把顶层 Weapon 写进同枪
            # effects/commonWeapons/Weapon 快照（启用 smoke 等改装件时不再被旧快照盖；不同 blk=换炮不动）。
            # 本次已编辑的载具由 save.apply 同步覆盖；这里兜底那些历史编辑过、这次没再改的车。
            try:
                _eff_synced = []
                _seen_rel = set()
                _targets = []
                try:
                    _targets = [str(x.get("unit") or "") for x in W.baseline_list()]
                except Exception:
                    _targets = []
                for _u in _targets:
                    if not _u:
                        continue
                    try:
                        _k, _rel = self.unit_rel(_u)
                        if _k != "tank" or not _rel or _rel in _seen_rel:
                            continue
                        _seen_rel.add(_rel)
                        _t = self.aces.load(_rel)
                        _sy = DEV.sync_samegun_effects_weapon(_t, unit=_u, arch=self.aces.arch)
                        if _sy:
                            self.aces.put(_rel, _t)
                            _eff_synced.append({"unit": _u, "changes": _sy})
                    except Exception:
                        continue
                if _eff_synced:
                    self._last_eff_sync_install = _eff_synced
                    note("同枪 effects Weapon 快照已同步为顶层：%s"
                         % ", ".join(x["unit"] for x in _eff_synced[:8]))
                    for _x in _eff_synced:
                        note("  · %s：%s" % (_x["unit"], "；".join(_x["changes"][:4])))
            except Exception as _e:
                note("同枪 effects Weapon 快照同步失败：" + repr(_e))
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
            # fix365：装机前先抓「被改过的跨国副本」待回写字节 —— Installer.run() 成功后会把
            # pkg.edited 清空，装完再读 edited 永远是空的（旧实现回写 0 个 → 改副本装甲/参数没用）。
            _cross_pending = None
            try:
                _cross_pending = self._cross_pending_native()
            except Exception as _ce:
                _cross_pending = None
                note("跨国副本回写快照失败（不影响装机）：%r" % (_ce,))
            rep = {}
            for _attempt in (1, 2):
                def _prog(msg, **kw):
                    self.progress.append(msg)
                    if on_progress is not None:
                        try:
                            on_progress(msg)
                        except Exception:
                            pass
                inst = W.Installer(self.packages, tag=tag, progress=_prog,
                                   cancel_event=cancel_event, changes=_ch_raw)   # fix339：取消标志；fix341：changes.json
                rep = inst.run()
                self.progress = inst.report.get("steps", [])
                if rep.get("ok"):
                    if _attempt == 2:
                        rep["retried"] = True
                        note("安装首轮失败，自动重试后成功（瞬时占用/进程未退净）")
                    break
                if rep.get("cancelled"):
                    break      # fix339：用户取消（已回滚或未写）→ 不重试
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
                    _n_cross = self._cross_flush_native(_cross_pending)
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
            if rep.get("ok") and rep.get("reloaded") and getattr(self, "ready", False):
                # fix295：改制导/改武器后刷新游戏 data/air-weapon-seekers.json 的对应条目
                # （seeker 分类按包内当前 guidanceType/seeker 块重算、sourceSha256 按包内当前
                #  成员原始字节重算）——否则界面/弹药库仍按旧分类（如硫磺石转红外后仍显示 laser）。
                try:
                    _sk = self._refresh_air_weapon_seekers(_rg_edited)
                    rep["airSeekers"] = _sk
                    if _sk.get("updated"):
                        _k0 = _sk["updated"][0]
                        note("air-weapon-seekers.json 已刷新 %d 条（seeker/sourceSha256 按包内当前值）：%s"
                             % (len(_sk["updated"]),
                                ", ".join(list(_k0.keys())[:3]) if isinstance(_k0, dict) else ""))
                except Exception as _sk_e:
                    rep["airSeekers"] = {"error": repr(_sk_e)}
                    note("air-weapon-seekers.json 刷新失败（不影响装机）：%r" % (_sk_e,))
            if rep.get("ok"):
                # 权限已在 reopen 之前修过；这里只补「重建脚本补丁」（幂等）。
                try:
                    rep["acesAclPatch"] = self._ensure_aces_acl_patch()
                except Exception as _acl_exc:
                    rep["acesAclPatchError"] = repr(_acl_exc)
            # 安装后自检：归档 sha 是否变化 / pending 是否清空 / 新 mod 账本是否登记
            try:
                import hashlib as _hl1
                _ap1 = W.GAME / "client" / "aces.vromfs.bin"
                _aces_after = _hl1.sha256(_ap1.read_bytes()).hexdigest() if _ap1.is_file() else None
                _pending_after = len(getattr(getattr(self, "aces", None), "edited", {}) or {})
                _msc = rep.get("modSync") or {}
                _self = {
                    "acesBefore": (_aces_before or "")[:16],
                    "acesAfter": (_aces_after or "")[:16],
                    "acesSHAChanged": bool(_aces_before and _aces_after and _aces_before != _aces_after),
                    "pendingAfter": _pending_after,
                    "modCatalogAdded": sum(len(v) for v in (_msc.get("catalogAdded") or {}).values()),
                    "modProfileAdded": sum(len(v) for v in (_msc.get("profileAdded") or {}).values()),
                    "modCatalogError": _msc.get("catalogError"),
                }
                _warn = []
                if rep.get("ok") and dirty_units and not _self["acesSHAChanged"]:
                    _warn.append("装机返回成功但 aces.vromfs.bin 的 sha 没变化（改动可能没写进去）")
                if _pending_after:
                    _warn.append("装机后仍有 %d 个未安装改动（pending 未清空）" % _pending_after)
                if _self["modCatalogError"]:
                    _warn.append("改装件 catalog 同步失败：%s" % str(_self["modCatalogError"])[:120])
                _adopt = rep.get("adoptUntouched") or []
                if _adopt:
                    # fix336（3.5）：_adopt_untouched 不再静默——把差异清单带进装机 warnings
                    _warn.append("检测到未由本工具修改的文件与清单不一致，已按实际文件更新清单："
                                 + "、".join(str(d.get("rel") if isinstance(d, dict) else d)
                                               for d in _adopt))
                if _warn:
                    _self["warnings"] = _warn
                    for _w in _warn:
                        note("⚠ 安装自检：" + _w)
                rep["selfCheck"] = _self
            except Exception as _sce:
                rep["selfCheckError"] = repr(_sce)
            self.last_install = {**rep, "when": time.strftime("%Y-%m-%d %H:%M:%S")}
            try:
                _bk = self.last_install.get("backup")
                _ig = self.last_install.get("integrity") if isinstance(self.last_install.get("integrity"), dict) else {}
                W.record_install_history({
                    "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
                    "tag": str(tag or "webtool"), "ok": bool(self.last_install.get("ok")),
                    "cancelled": bool(self.last_install.get("cancelled")),
                    "backup": _bk or "", "backupName": (str(_bk).replace("\\", "/").rsplit("/", 1)[-1] if _bk else ""),
                    "sha": self.last_install.get("sha") or {},
                    "integrityOk": bool(_ig.get("ok")) if _ig else None,
                    "integrityLines": _ig.get("ok_lines") if _ig else None,
                    "changesCount": len(_ch_sum), "changes": _ch_sum,
                    "error": str(self.last_install.get("error") or "")[:500],
                    "durationSec": round(time.time() - _t0, 1),
                })
            except Exception:
                pass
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
            try:
                W.record_install_history({
                    "ts": time.strftime("%Y-%m-%d %H:%M:%S"), "tag": str(tag or "webtool"),
                    "ok": False, "cancelled": False, "backup": "", "backupName": "",
                    "sha": {}, "integrityOk": None, "integrityLines": None,
                    "changesCount": len(_ch_sum), "changes": _ch_sum,
                    "error": self.last_install["error"][-500:],
                    "durationSec": round(time.time() - _t0, 1),
                })
            except Exception:
                pass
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

    _INSTALL_PHASES = (
        (1, "保存改动", ("暂存", "保存改动")),
        (2, "校验资源", ("预检", "序列化", "digest", "校验")),
        (3, "重打包", ("重打包", "打包")),
        (4, "备份", ("备份",)),
        (5, "双写", ("双写",)),
        (6, "清单", ("清单",)),
        (7, "完整性", ("完整性", "integrity")),
    )

    def _install_stage_snapshot(self):
        """把安装器自由文本 steps 映射成固定 7 阶段（供前端进度弹窗）。"""
        msgs = [str(m) for m in (self.progress or [])]
        stage, label, detail = 0, "", ""
        for m in msgs:
            detail = m
            for i, name, kws in self._INSTALL_PHASES:
                if any(k in m for k in kws) and i > stage:
                    stage, label = i, name
        if not msgs and self.last_install:
            stage, label = (7, "完整性")
            detail = "上次安装：" + ("成功" if self.last_install.get("ok") else "失败")
        return {"stage": stage, "total": 7, "label": label, "detail": detail,
                "busy": bool(self.busy), "steps": len(msgs)}

    def _hist_result(self):
        try:
            from ...kinds import historical as _hist
            return dict(_hist.RESULT)
        except Exception:
            return {}

    def _hist_progress(self):
        try:
            from ...kinds import historical as _hist
            return dict(_hist.PROGRESS)
        except Exception:
            return {}

    def status(self):
        return {
            "ready": self.ready, "error": self.err, "port": PORT,
            "units": self._safe(lambda: len(self.units), 0), "meta": self.meta,
            "warmup": self._safe(lambda: dict(self.warmup), {}),
            "sync": self._safe(SYNC.snapshot, {}),   # 进度（前端轮询 /api/sync）
            "busy": self.busy, "progress": self.progress[-40:],
            "install": self._safe(self._install_stage_snapshot, {"stage": 0, "total": 7,
                                                                  "label": "", "detail": ""}),
            "hist": self._safe(self._hist_progress, {}),
            "histResult": self._safe(self._hist_result, {}),
            "dirty": self._safe(lambda: {p.key: p.dirty() for p in self.packages if p.edited}, {}),
            # fix338（4.3）：服务端草稿落盘摘要（exists/count/ts/version/orphan）。
            # orphan=True → 上次未安装草稿还没重放进当前内存，前端显示「恢复 / 丢弃」。
            "draft": self._safe(self.draft_info, {"exists": False, "count": 0, "ts": "",
                                                   "version": 0, "orphan": False}),
            # fix339（2.1）：装机 job 概要（active 优先，否则最近一条）；完整进度用 GET /api/jobs/<id>。
            "job": self._safe(self.job_summary, None),
            "lock": self._safe(W.tool_lock_status, {}),   # fix343：.wttool.lock 状态（held/own/stale/info）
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
