# -*- coding: utf-8 -*-
"""Store 方法 mixin：paths 域（22 个方法）。

只搬方法、不搬状态（ARCH-CONTRACT §3）：实例字段 / 类常量 / __init__ 留在 server.py 的
class Store。方法体里的 `self` 原样保留（含 staticmethod/classmethod 装饰器），
跨 mixin 调用走 MRO。

由 tools/split_backend.py 生成（阶段 C），勿手改。重新生成：
    python tools/split_backend.py --phase C --domain paths
"""
from ..core import (
    Path, TOOL_DIR, W, json, note, re,
)


class PathsMixin:
    """paths 域方法（机械搬运，语义未改）。"""

    # ---------------- 查询工具
    def unit_rel(self, unit):
        # 本地 MOD 载具（P2）：units 索引里 blk="pkg_local:<rel>" → 直接返回该 rel
        try:
            u = (self._unit_index()[0] or {}).get(str(unit or "").lower())
            _blk = str((u or {}).get("blk") or "")
            if _blk.startswith("pkg_local:"):
                return (u.get("kind") or "tank"), _blk
        except Exception:
            pass
        for rel, kind in ((f"gamedata/units/tankmodels/{unit}.blk", "tank"),
                          (f"gamedata/units/ships/{unit}.blk", "ship"),
                          (f"gamedata/flightmodels/{unit}.blk", "air"),
                          (f"gamedata/units/humans/{unit}.blk", "human")):
            act = self.aces.resolve(rel)
            if act:
                return kind, act
        # 跨国/自定义副本：独立 blk 由 `_cross_mod_materialize()` 写在 **Mod 包内**
        # （`Mod/wt_cross_nation/native/<id>.blk`），不在 aces → 以前这里返回 None，
        # 前端 `data-cross-card` 就回退到 `it.unit`（母体 id），点副本 = 打开母体，
        # 改什么都写到原国籍那台车。现在把它**按需载入 aces 作为独立成员**：
        # 点击/修改/还原都针对副本自己的 blk，母体不受影响。
        try:
            hit = self._cross_own_rel(unit)
        except Exception as _e:
            note("跨国副本解析失败（%s）：%r" % (unit, _e))
            hit = None
        if hit:
            return hit
        return None, None

    def _cross_own_rel(self, unit):
        """副本 id → (kind, aces rel)；首次调用把 Mod native blk 载入 aces（幂等）。"""
        uid = str(unit or "").strip().lower()
        hit = (self._cross_mod_native_map() or {}).get(uid)
        if not hit:
            return None
        kind, path = hit
        sub = self.MOD_NATIVE_SUB.get(kind, "gamedata/units/tankmodels")
        rel = "%s/%s.blk" % (sub, uid)
        act = self.aces.resolve(rel)
        if act:
            return kind, act
        tree = W.dec(path.read_bytes(), self.aces.arch)
        if tree is None:
            return None
        self.aces.put_new(rel, tree)
        note("跨国副本已按独立载具载入：%s → %s（之后改它不会动母体）" % (uid, rel))
        return kind, rel

    # ---------------- 飞行模型（气动 / 发动机 / 油量）成员路径
    def _air_fmfile(self, unit):
        """unit blk 顶层 fmFile 字段：该机气动模型的**权威**路径（相对 gamedata/flightmodels/）。"""
        kind, rel = self.unit_rel(unit)
        if kind != "air" or not rel:
            return None
        try:
            t = self.aces.load(rel)
        except Exception as e:
            note(f"读 {rel} 的 fmFile 失败：{e!r}")
            return None
        v = W.first(t, "fmFile")
        v = getattr(v, "value", v)
        return str(v) if v else None

    def air_fm_rel(self, unit):
        """该机真实存在的气动模型成员路径 → (rel, 试过的候选列表)。

        旧代码直接拼 `gamedata/flightmodels/fm/<unit>.blk`，但本构建里
        unit id 和 fm 文件名并不一致：a_10a_early 的 fmFile 是
        `fm/a-10a_early.blk`（连字符），写死拼字符串必然 404 —— A-10 全家、
        AH-64 系列、A-7E 等（本构建里按 unit id 拼路径有 517 架找不到）。
        查找顺序：fmFile（权威）→ fm/<unit>.blk → <unit>.blk（有些机只有根目录那份）。
        每个候选都要求「目标像飞行模型」（有引擎键），否则继续下一个——脏 fmFile
        （指向 weaponPresets/weapons 等）即使能 resolve 也不算命中。
        """
        tried = []
        fmf = self._air_fmfile(unit)
        if fmf:
            cand = fmf.replace("\\", "/").lstrip("/")
            if not cand.lower().startswith("gamedata/flightmodels/"):
                cand = "gamedata/flightmodels/" + cand
            tried.append(cand)
            hit = self.aces.find(cand)
            if hit and self._fm_has_engine(hit):
                return hit, tried
            if not cand.lower().endswith(".blk"):
                cand2 = cand + ".blk"       # fmFile 偶尔不写扩展名
                tried.append(cand2)
                hit = self.aces.find(cand2)
                if hit and self._fm_has_engine(hit):
                    return hit, tried
        for cand in W.air_fm_candidates(unit):
            tried.append(cand)
            hit = self.aces.find(cand)
            if hit and self._fm_has_engine(hit):
                return hit, tried
        return None, tried

    def _cross_mod_dir(self):
        return W.GAME / "Mod" / self.CROSS_MOD_ID

    def _cross_mod_native_rel(self, src):
        """母体单位 → 模组内 native/<id>.blk（全小写；新增成员路径大小写敏感）。"""
        safe = re.sub(r"[^a-z0-9_]+", "_", str(src or "").lower()).strip("_")
        return ("native/%s.blk" % safe) if safe else ""

    def _cross_mod_prune_files(self, keep):
        """删掉模组目录里不再被任何条目引用的 .blk（生成的 native/units 副本）。

        vehicles.json / vehicles.095.json / mod.json / README.md 不一概处理，只清 .blk。
        返回被删列表（相对路径）。删完顺手清空目录，避免留下空 native/。
        """
        d = self._cross_mod_dir()
        if not d.is_dir():
            return []
        used = set()
        for e in keep:
            if not isinstance(e, dict):
                continue
            for key in ("nativeFile",):
                v = str(e.get(key) or "")
                if v:
                    used.add(v.replace("\\", "/").lstrip("/").lower())
        removed = []
        try:
            for p in sorted(d.rglob("*.blk")):
                rel = p.relative_to(d).as_posix()
                if rel.lower() in used:
                    continue
                try:
                    p.unlink()
                    removed.append(rel)
                except OSError:
                    pass
            # 空目录清理（native/ units/ 这些由工具生成）
            for sub in ("native", "units"):
                q = d / sub
                if q.is_dir():
                    try:
                        next(q.iterdir())
                    except StopIteration:
                        q.rmdir()
                    except OSError:
                        pass
        except Exception:
            pass
        return removed

    def _gun_paths(self):
        """弹药库要扫的炮文件路径（纯路径过滤，不 load）。

        历史坑：`/cannon` 子串会把 gamedata/damage_model/projectile_types/cannon_ball.blk
        也收进来（弹道参数定义，里面没有弹链），光它一份解析就要 1.1s → 直接排除伤害模型目录。
        """
        out = []
        for p in self.aces.paths():
            low = p.lower()
            if not low.endswith(".blk"):
                continue
            if low.startswith("gamedata/damage_model/"):
                continue
            if ("/groundmodels_weapons/" in low or "/navalmodels_weapons/" in low
                    or "/ground_models_weapons/" in low or "/naval_models_weapons/" in low
                    or "/cannon" in low or "/guns/" in low
                    or low.startswith("gamedata/weapons/gun")):
                out.append(p)
        return out

    def _images_pkg(self):
        """惰性打开 client/ui/images.vromfs.bin（国旗等 UI 图片，只读，不进 packages 列表）。"""
        with self.lock:
            if self._images is None:
                self._images = W.Package("images", W.GAME / "client/ui/images.vromfs.bin")
                self._images.open()
            return self._images

    def _atlases_pkg(self):
        if self._atlases is None:
            self._atlases = W.Package("atlases", W.GAME / "client/ui/atlases.vromfs.bin")
            self._atlases.open()
        return self._atlases

    def _ammo_unlocks_path(self):
        return TOOL_DIR / "_ammo_unlocks.json"

    def _load_ammo_unlocks(self):
        """本工具加过的弹种记账：{unit: [modKey, ...]}（只允许移除这里记过的）。"""
        try:
            p = self._ammo_unlocks_path()
            if p.exists():
                d = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(d, dict):
                    return {str(k): [str(x) for x in (v or [])] for k, v in d.items()}
        except Exception:
            pass
        return {}

    def _unit_tree(self, unit):
        kind, rel = self.unit_rel(unit)
        if not rel:
            raise KeyError(f"找不到载具 {unit}")
        return rel, self.aces.load(rel)

    def _base_aces_pkg(self):
        """底包 aces（读「原版载具 blk」用）：优先原版备份，其次 client-base。

        惰性打开 + 缓存；boot/装机后由 boot() 重置。文件缺失时返回 None，
        此时该载具视为「无原版可还原」（与「mod 新增载具」一样，前端统一按不可还原处理）。
        """
        if getattr(self, "_base_aces", None) is None:
            srcs = self._restore_pkgs_all()
            if not srcs:
                return None
            label, path, pkg = srcs[0]
            self._base_aces = pkg
            self._base_aces_src = (str(path), label, W.archive_version(path))
            if label != "原版备份":
                note("还原底包：原版备份不可用，退回 %s（注意这份可能已被工具写入过）" % label)
        return self._base_aces

    def _unit_original_rel(self, unit, rel=None):
        """该载具在还原数据源里的 blk 路径；查不到返回 None（= mod 新增载具，无原版）。"""
        src = self._unit_original_src(unit, rel)
        return src[3] if src else None

    def _is_new_member(self, pkg, rel):
        """rel 是不是 put_new 登记的新成员（只有新成员能 remove_new，删原厂成员会坏归档）。"""
        rel = str(rel or "").replace("\\", "/").lstrip("/")
        key = "_orig_paths_" + getattr(pkg, "key", "pkg")
        if not hasattr(self, key):
            try:
                setattr(self, key, {str(i.path).replace("\\", "/") for i in pkg.arch.info_map.values()})
            except Exception:
                setattr(self, key, set())
        return rel not in getattr(self, key)

    def _tool_data_dir(self):
        """后端数据目录（默认 <game>/data；可用环境变量 WT_DATA_DIR 覆盖，便于测试/多客户端）。"""
        import os as _os
        d = _os.environ.get("WT_DATA_DIR")
        return Path(d) if d else (W.GAME / "data")

    def _game_save_dir(self):
        """当前活动账号的存档目录（data/active-save.txt 指向 Save/<账号>）。

        注意：这个文件是**启动器**写的，编码可能是 UTF-8 也可能是 GBK（本机实测有 GBK），
        直接按 UTF-8 读会变成乱码 → 找不到 Save/<账号> → 误判"没有 profile.sqlite3"。
        依次尝试 utf-8-sig / gbk / utf-16，最后兜底选 Save 下最近修改的 profile.sqlite3 目录。
        """
        import os as _os
        _ov = _os.environ.get("WT_SAVE_DIR")
        if _ov:
            _d = Path(_ov)
            if _d.is_dir():
                return _d
        raw = b""
        try:
            raw = (self._tool_data_dir() / "active-save.txt").read_bytes()
        except Exception:
            raw = b""
        names = []
        for enc in ("utf-8-sig", "gbk", "utf-16"):
            try:
                t = raw.decode(enc).strip().strip("\x00")
            except Exception:
                continue
            if t and t not in names:
                names.append(t)
        for name in names:
            d = W.GAME / "Save" / name
            if d.is_dir():
                return d
        # 兜底：Save 下最近修改的 profile.sqlite3（多账号时仍能工作）
        best = None
        try:
            for d in (W.GAME / "Save").iterdir():
                db = d / "profile.sqlite3"
                if db.is_file():
                    mt = db.stat().st_mtime
                    if best is None or mt > best[1]:
                        best = (d, mt)
        except Exception:
            best = None
        return best[0] if best else None

    @staticmethod
    def _split_path(path):
        """按 / 分段，但保留 {...} 内的 /（blk 路径里带斜杠）。"""
        parts, buf, depth = [], [], 0
        for ch in str(path or ""):
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth = max(0, depth - 1)
            if ch == "/" and depth == 0:
                parts.append("".join(buf)); buf = []
            else:
                buf.append(ch)
        if buf:
            parts.append("".join(buf))
        return [p.strip() for p in parts if p.strip()]

    @classmethod
    def _path_segments(cls, path):
        segs = []
        for part in cls._split_path(path):
            if not part:
                continue
            if "{" in part and part.endswith("}"):
                name, inner = part.split("{", 1)
                inner = inner[:-1]
                sel = {}
                for kv in inner.split(","):
                    if "=" in kv:
                        k, v = kv.split("=", 1)
                        sel[k.strip()] = v.strip()
                segs.append((name.strip(), sel))
            else:
                segs.append((part, {}))
        return segs

    def _mod_config_path(self):
        return Path(W.GAME) / "Mod" / "config.json"

    def _aces_files(self):
        files = [Path(W.ACES)]
        try:
            files += sorted((Path(W.GAME) / "data" / "client-base").glob("*/aces.vromfs.bin"))
        except Exception:
            pass
        return files
