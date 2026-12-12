# -*- coding: utf-8 -*-
"""app/store/links/groups.py —— A1 机械拆分（方法体逐字符未改）。"""

from ...core import (
    MESH, N, Name, PROGRAM_DIR, Path, SYNC, W, _archive_readable, _collect_field_options,
    _is_edited, _mp_scan_field_options, _pool_map, hashlib, json, note,
    _same_blk,
)

class GroupsMixin:
    """A1 子 mixin（groups）：方法体逐字符未改。"""

    def shop_groups(self):
        """组（折叠载具）显示名：lang.vromfs.bin → lang/units.csv 的 `shop/group/<组名>` 行。
        游戏 `getUnitGroupName()` 先查这个 key，查不到才用成员名拼接。"""
        if self._shop_groups is not None:
            return self._shop_groups
        res = {}
        try:
            self.lang.open()
            raw = self.lang.raw("lang/units.csv").decode("utf-8", "replace")
            import csv as _csv
            import io as _io
            for row in _csv.reader(_io.StringIO(raw), delimiter=";"):
                if not row:
                    continue
                k = row[0]
                if not k.startswith("shop/group/"):
                    continue
                name = ""
                if len(row) > 10 and row[10].strip():
                    name = row[10]
                elif len(row) > 1:
                    name = row[1]
                name = name.replace("\u200b", "").replace("\u200c", "").strip()
                if name:
                    res[k[len("shop/group/"):]] = name
        except Exception:
            pass
        self._shop_groups = res
        return res

    def weapon_names(self):
        """武器友好名表 {裸id_lower: 中文名}（lang 官方名，读一次后落盘 + 内存缓存）。"""
        if getattr(self, "_wn", None) is None:
            with self.lock:
                if getattr(self, "_wn", None) is None:
                    self._wn = self._cached_view(
                        "weaponnames", N.weapon_map, "武器名表", attr="_wn")
        return self._wn

    def bullet_field_options(self):
        """子弹「弹种 bulletType / 装药 explosiveType」下拉选项（真实枚举武器 blk）。

        实测扫描 gamedata/weapons/** 共 4651 个 .blk：
          * bulletType 120 种（ap/aphe/heat_tank/apds_fs_tank/aam/…）
          * explosiveType 70 种（tnt/rdx/comp_b/a_ix_2/petn/…）
        惰性枚举一次后缓存（首次冷启动约 37 秒，只发生在浏览器首次打开弹种下拉时）；
        现在整份结果落盘（cache/fieldoptions.json），之后秒开。
        """
        if self._bt is not None:
            return self._bt
        with self.lock:
            if self._bt is not None:
                return self._bt
            self._bt = self._cached_view(
                "fieldoptions", self._build_bullet_field_options, "弹种/装药下拉选项",
                attr="_bt")
            return self._bt

    def _build_bullet_field_options(self):
        paths = [p for p in self.aces.paths()
                 if p.lower().startswith("gamedata/weapons/") and p.lower().endswith(".blk")]
        SYNC.set(total=len(paths))
        bt, et = set(), set()
        edited = set(p for p in paths if _is_edited(self.aces, p))
        remote = [p for p in paths if p not in edited]
        if edited:
            # 内存里改过的成员子进程看不到，必须在主进程解析
            for rel in edited:
                try:
                    _collect_field_options(self.aces.load(rel), bt, et)
                except Exception:
                    pass
        done = 0

        def _prog(n):
            SYNC.set(done=min(len(paths), len(edited) + n))

        def _scan_local(rels):
            """主进程用已打开的内存映像扫（子进程打不开归档时的兜底）。"""
            for rel in rels:
                try:
                    _collect_field_options(self.aces.load(rel), bt, et)
                except Exception:
                    pass

        if remote and not _archive_readable():
            note("归档暂时读不了（游戏运行中？）→ 单进程用内存映像扫弹种/装药")
            _scan_local(remote)
            return {"bulletType": sorted(bt), "explosiveType": sorted(et)}
        for bts, ets in _pool_map(_mp_scan_field_options, remote, _prog):
            bt.update(bts)
            et.update(ets)
        if remote and not bt and not et:
            # 子进程一个都没成（归档被占用 / 进程池起不来）→ 主进程补，别把空结果落盘
            note("弹种扫描子进程全部失败 → 主进程补扫 %d 份" % len(remote))
            _scan_local(remote)
        return {"bulletType": sorted(bt), "explosiveType": sorted(et)}

    def touched_groups(self, changes):
        """changes → [{group, label, fields, stores, kinds}]（只列联动组，去重保序）。"""
        out = {}
        for ch in changes or []:
            if not isinstance(ch, dict):
                continue
            kind = str(ch.get("kind") or "")
            for g in self.CHANGE_GROUPS.get(kind, ()):
                meta = self.FIELD_LINKS.get(g) or {"cn": g, "fields": [], "stores": []}
                e = out.get(g)
                if e is None:
                    e = out[g] = {"group": g, "label": meta["cn"],
                                  "fields": list(meta["fields"]),
                                  "stores": list(meta["stores"]), "kinds": []}
                e["kinds"].append(kind)
        for e in out.values():
            e["kinds"] = sorted(set(e["kinds"]))
        return list(out.values())

    def _selector_match(self, cand, sel):
        for k, v in (sel or {}).items():
            got = W.gvt(cand, k)
            if k == "blk" or k.endswith("blk"):
                if not _same_blk(got, v):
                    return False
            elif str(got or "") != str(v):
                return False
        return True

    def _walk_targets(self, tree, segs):
        """按路径找顶层目标：返回 [(parent_node, field_name)]。"""
        results = []

        def step(node, i):
            if not isinstance(node, dict) or i >= len(segs):
                return
            name, sel = segs[i]
            if i == len(segs) - 1:
                if W.first(node, name) is not None:
                    results.append((node, name))
                return
            for cand in W.all_of(node, name):
                if isinstance(cand, dict) and self._selector_match(cand, sel):
                    step(cand, i + 1)

        step(tree, 0)
        return results

    def _set_field(self, parent, field, value):
        import copy as _copy
        if isinstance(value, bool):
            W.set_bool(parent, field, value)
        elif isinstance(value, int):
            W.set_int(parent, field, value)
        elif isinstance(value, float):
            W.set_float(parent, field, value)
        elif isinstance(value, str):
            W.set_str(parent, field, value)
        else:
            # blk 子树/Float2/Float4 等：按值对象整体写（limits / limitsTable / turret 骨头）
            parent[Name.of(field)] = [_copy.deepcopy(value)]
