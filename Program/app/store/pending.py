# -*- coding: utf-8 -*-
"""Store 方法 mixin：pending 域（12 个方法）。

只搬方法、不搬状态（ARCH-CONTRACT §3）：实例字段 / 类常量 / __init__ 留在 server.py 的
class Store。方法体里的 `self` 原样保留（含 staticmethod/classmethod 装饰器），
跨 mixin 调用走 MRO。

由 tools/split_backend.py 生成（阶段 C），勿手改。重新生成：
    python tools/split_backend.py --phase C --domain pending
"""
from ..core import (
    MESH, N, Name, Path, W, _MISS, _cache_drop, _p_field, _p_file_delta, _p_leaves, _p_plain,
    _p_public_row, _p_rid, _p_same, json, note,
)


class PendingMixin:
    """pending 域方法（机械搬运，语义未改）。"""

    # ---------------------------------------------------------------- Mod 改动的「待生效」标记
    # Mod/ 目录的改动不经过 aces/char 内存包，所以以前跨国复制后 /api/pending 是空的、
    # 「保存并安装」永远是灰的，玩家以为没保存。这里给 Mod 改动单独记一个标记：
    # 游戏下次启动时 prepare_mods + rebuild_mod_resources 会写 data/client-build.json 和
    # work/mod-runtime/registry.json —— 这两个文件比标记新，就说明改动已经被消费，标记作废。
    def _cross_mod_pending_path(self):
        return Path(W.WT_HOME) / "work" / "mod-pending.json"

    def mods_pending_state(self):
        """Mod 改动是否还没生效（= 游戏还没重建资源）。给 /api/status、/api/pending 用。"""
        state = {"pending": False, "count": 0, "ids": [], "at": None,
                 "reason": "", "bakedAt": None, "value": 0}
        try:
            path = self._cross_mod_pending_path()
            if not path.is_file():
                return state
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return state
        try:
            at = float(data.get("at") or 0)
        except (TypeError, ValueError):
            at = 0.0
        baked = 0.0
        for rel in ("data/client-build.json", "work/mod-runtime/registry.json"):
            try:
                baked = max(baked, (Path(W.GAME) / rel).stat().st_mtime)
            except Exception:
                pass
        ids = [str(x) for x in (data.get("ids") or [])]
        state.update(at=at or None, ids=ids, count=len(ids),
                     reason=str(data.get("reason") or ""), bakedAt=baked or None)
        if baked >= at and at > 0:          # 游戏已经重建过 → 改动已生效，标记作废
            try:
                path.unlink()
            except Exception:
                pass
            return state
        # value：给前端「已改 N 项」用的计数值（至少 1，方便按钮亮）
        state.update(pending=True, value=max(1, len(ids)))
        return state

    # ---------------- 一键还原（载具本体 → 底包原版初始值）
    def _restore_source_defs(self):
        """「一键还原」的数据源候选（按可信度排序）：[(label, Path)]。

        ① **原版备份** `work/backups/aces-original.vromfs.bin` —— 唯一没被工具双写过的原版；
        ② `client-base`（同版本，但装机时会被**双写**进工具改动，可能已是"改过的值"，
           见 DEF-102）→ 只在 ① 里没有该载具时兜底。
        """
        out = []
        orig = getattr(W, "ORIGINAL_ACES", None)
        if orig:
            out.append(("原版备份", orig))
        if W.BASE_ACES:
            out.append(("client-base", W.BASE_ACES))
        return out

    def _tree_diff_count(self, old_tree, new_tree):
        """old_tree → new_tree 逐字段差多少条（与 /api/pending 的 _diff_section 同一口径：
        标量字段逐条、整段新增/删除只算 1 条）。"""
        rows = []

        def add(op, tokens, **k):
            rows.append(op)

        self._diff_section(old_tree, new_tree, [], add, 0, rows)
        return len(rows)

    # ---------------- 写：一批改动
    def _snapshot_units_before_edit(self, changes):
        """**编辑前先记原数据**（task-10）：对本次要改的载具，若还没有原版快照，
        就用"它此刻的归档字节"存一份到 `<GAME>/work/original-baseline/<ver>/<unit>.blk`。

        时机很关键：必须在 `_apply_one` 之前读归档（之后内存树已被改，但归档仍是编辑前状态）。
        只写一次、写后只读，永不参与装机双写 → 之后「还原」优先读它，不依赖会被污染的
        client-base、也不依赖旧版本的 aces-original。

        只对**载具级**改动做（弹链/武器等改的是共享炮文件，不按载具存快照）。
        返回 [{"unit","created","path","sha256"}] 供 /api/save 回显。
        """
        out = []
        units = []
        # 「还原」不是编辑：不能因为 restore_vehicle 带了 unit 就把它**当前（可能是被污染的）**状态
        # 当成"原版"存下来 —— 否则一次误操作就把坏值固化成"原版基线"。同理，纯查询/安装类 kind 也跳过。
        SKIP_KINDS = {"restore_vehicle", "device_restore", "revert_weapon", "revert_ammo_count"}
        for ch in changes or []:
            if str(ch.get("kind") or "") in SKIP_KINDS:
                continue
            u = str(ch.get("unit") or "").strip()
            if u and u not in units:
                units.append(u)
        for u in units:
            try:
                if W.baseline_has(u):
                    continue
                _kind, rel = self.unit_rel(u)
                if not rel:
                    continue
                with self.aces.lock:
                    raw = self.aces.raw(rel)
                r = W.baseline_save(u, raw)
                if r.get("ok"):
                    out.append({"unit": u, "created": bool(r.get("created")),
                                "path": r.get("path"), "sha256": r.get("sha256")})
            except Exception as e:
                note("原版快照失败（%s）：%r" % (u, e))
        return out

    def _pending_file_label(self, pkg, act):
        """成员路径 → 玩家看得懂的文件名（载具名 / 武器名 / 全局表名）。"""
        low = act.lower()
        stem = low.rsplit("/", 1)[-1]
        if stem.endswith(".blk"):
            stem = stem[:-4]
        by_id, by_blk = self._unit_index()
        u = by_blk.get(low)
        if u:
            return str(u.get("name") or u.get("id") or stem)
        if pkg.key == "char":
            if low == W.WPC.lower():
                return "改装 / 经济成本表（全载具）"
            if low == "config/shop.blk":
                return "科技树商店"
            if low == W.MODS.lower():
                return "改装件效果表"
            return "char/" + act
        if pkg.key == "lang":
            return "语言表 " + stem
        if "/weapons/" in low:
            return "兵器 " + (N.weapon_cn(stem) or stem)
        if "/flightmodels/" in low:
            u = by_id.get(stem.lower())
            if u:
                return str(u.get("name") or stem) + " · 气动模型"
            return "飞行模型 " + stem
        if "/damage_model/" in low or "explosive" in low:
            return "全局表 " + stem
        u = by_id.get(stem.lower())
        if u:
            return str(u.get("name") or stem)
        return act.rsplit("/", 1)[-1]

    def _pending_ctx(self, tokens):
        """从字段路径里再找一层「所属载具」：wpcost 顶层键就是 unit 键；shop.blk 里单位 id 在深层。"""
        by_id, _ = self._unit_index()
        for k, _i, _s in reversed(tokens or []):
            u = by_id.get(str(k).lower())
            if u:
                return str(u.get("name") or u.get("id") or k)
        return ""

    def _pending_file_rows(self, pkg, act, tree):
        """一个内存成员的逐字段明细 → (rows, truncated)。"""
        label = self._pending_file_label(pkg, act)
        rows, truncated = [], False

        def add(op, tokens, old=None, new=None, old_node=None, okey=None, ekey=None):
            rows.append({
                "op": op, "container": pkg.key, "path": act,
                "field": _p_field(tokens), "tokens": list(tokens),
                "label": label, "ctx": self._pending_ctx(tokens),
                "old": old, "new": new,
                "_old_node": old_node, "_okey": okey, "_ekey": ekey,
            })

        # 1) 非 blk 成员（lang/*.csv 这类 bytes/str）：整文件一条
        if not isinstance(tree, dict):
            try:
                orig = pkg.raw(act)
            except Exception:
                orig = b""
            add("file", [], old="文件", new=_p_file_delta(orig, tree), old_node=orig)
            return rows, False

        # 2) blk 树：先取归档里的原树
        # 注意：必须和 Package.load() 一样在包锁里做 raw+dec —— arch.dctx（zstd 解压上下文）
        # 不是线程安全的，并发解码会偶发失败（开机 _warm_meta 线程还在读 blk 时特别容易撞）。
        try:
            with pkg.lock:
                orig = W.dec(pkg.raw(act), pkg.arch)
        except Exception as e:
            if self._is_new_member(pkg, act):
                add("newfile", [], old=None,
                    new="新增文件（%d 个字段）" % _p_leaves(tree))
            else:
                add("opaque", [], old=None,
                    new="无法读取原文件（%r），只能整文件撤销" % (e,))
            return rows, False
        if not isinstance(orig, dict):
            add("file", [], old="文件", new=_p_file_delta(orig, tree), old_node=orig)
            return rows, False

        truncated = self._diff_section(orig, tree, [], add, 0, rows)
        return rows, truncated

    def _diff_section(self, o_sec, e_sec, tokens, add, depth, rows):
        """递归比较两个段落，只把不同的字段写进 add()。返回是否因条数上限被截断。"""
        for ekey, e_vals in e_sec.items():
            if len(rows) >= self._PENDING_CAP:
                return True
            k = str(ekey)
            e_list = list(e_vals) if isinstance(e_vals, (list, tuple)) else [e_vals]
            o_vals = o_sec.get(k, _MISS)
            if o_vals is _MISS:
                o_list, okey = [], None
            else:
                o_list = list(o_vals) if isinstance(o_vals, (list, tuple)) else [o_vals]
                okey = next((kk for kk in o_sec.keys() if str(kk) == k), None)
            show = max(len(o_list), len(e_list)) > 1
            for i, ev in enumerate(e_list):
                tok = (k, i, show)
                tk = tokens + [tok]
                if i < len(o_list):
                    ov = o_list[i]
                    if isinstance(ov, dict) and isinstance(ev, dict):
                        if depth > 200:
                            continue
                        if self._diff_section(ov, ev, tk, add, depth + 1, rows):
                            return True
                        continue
                    if isinstance(ov, dict) or isinstance(ev, dict):
                        add("changed", tk, old=_p_plain(ov), new=_p_plain(ev),
                            old_node=ov, okey=okey, ekey=ekey)
                    elif not _p_same(ov, ev):
                        add("changed", tk, old=_p_plain(ov), new=_p_plain(ev),
                            old_node=ov, okey=okey, ekey=ekey)
                else:
                    if isinstance(ev, dict):
                        add("addsec", tk, old=None,
                            new="新增段落（%d 个字段）" % _p_leaves(ev), ekey=ekey)
                    else:
                        add("added", tk, old=None, new=_p_plain(ev), ekey=ekey)
                if len(rows) >= self._PENDING_CAP:
                    return True
            for i in range(len(e_list), len(o_list)):
                ov = o_list[i]
                tok = (k, i, show)
                if isinstance(ov, dict):
                    add("delsec", tokens + [tok], old="删除段落（%d 个字段）" % _p_leaves(ov),
                        new=None, old_node=ov, okey=okey)
                else:
                    add("removed", tokens + [tok], old=_p_plain(ov), new=None,
                        old_node=ov, okey=okey)
                if len(rows) >= self._PENDING_CAP:
                    return True
        return False

    def pending(self):
        """GET /api/pending：本次所有待写入的内存改动（逐字段）。"""
        with self._pending_lock:
            rows, files, truncated = [], 0, False
            for pkg in self.packages:
                for act, tree in list(pkg.edited.items()):
                    key = (pkg.key, act.lower())
                    cache = self._pending_cache.get(key)
                    if cache is None or cache.get("tree") is not tree:
                        fres, trunc = self._pending_file_rows(pkg, act, tree)
                        cache = {"rows": fres, "truncated": trunc, "tree": tree}
                        self._pending_cache[key] = cache
                    if cache["rows"]:
                        files += 1
                    truncated = truncated or cache["truncated"]
                    for r in cache["rows"]:
                        rows.append(_p_public_row(r))
                # 纯删除（已装盘成员）：也列进待改动，否则前端看不到、计数为 0
                for act in sorted(getattr(pkg, "dropped", ()) or ()):
                    if not act or any(act.lower() == str(a).lower() for a in pkg.edited):
                        continue
                    files += 1
                    rows.append(_p_public_row({
                        "container": pkg.key, "path": act, "field": "", "op": "delete",
                        "before": "成员已装盘", "after": "安装时从容器剔除",
                        "note": "纯删除：安装后文件从容器里移除"}))
            mods = self.mods_pending_state()
            return {"ok": True, "count": len(rows) + (mods.get("value") or 0),
                    "files": files + (1 if mods.get("pending") else 0),
                    "truncated": truncated, "rows": rows, "mods": mods,
                    "dirty": {p.key: p.dirty() for p in self.packages if p.edited}}

    def revert_pending(self, rid):
        """POST /api/pending action=revert：撤销一条改动（只动内存，不碰游戏文件）。"""
        with self._pending_lock:
            self.pending()      # 保证缓存是最新的（前端一般是先 GET 再点撤销）
            target = None
            for pkg in self.packages:
                for act in list(pkg.edited.keys()):
                    cache = self._pending_cache.get((pkg.key, act.lower()))
                    if not cache:
                        continue
                    for row in cache["rows"]:
                        if _p_rid(pkg.key, act, row) == rid:
                            target = (pkg, act, row)
                            break
                    if target:
                        break
                if target:
                    break
            if target is None:
                raise KeyError("这条改动已经不存在（可能已被撤销或安装）")
            pkg, act, row = target
            op = row["op"]
            if op == "delete":
                pkg.dropped.discard(str(act).lower())
                try:
                    pkg.close()
                    pkg.open()
                except Exception:
                    pass
            elif op == "newfile":
                pkg.remove_new(act)
            elif op in ("file", "opaque"):
                pkg.edited.pop(act, None)
                pkg._trees.pop(act, None)
            else:
                tree = pkg.edited.get(act)
                if not isinstance(tree, dict):
                    raise KeyError("该改动所在文件已不是 blk 树，只能整文件撤销")
                self._revert_row(tree, row)
                pkg._trees[act] = tree
            # 明细里的每一条改动是互不重叠的（新增/删除段落不展开子字段），撤销一条 = 从缓存里
            # 删掉这一条；删空了说明这个文件已和归档原样完全一致 → 从 dirty 里消失（load 会重读原树）。
            # 这里刻意不重新解码原文件：wpcost.blk 这类大表解一次要 5s，单条撤销不该再等一次。
            key = (pkg.key, act.lower())
            cache = self._pending_cache.get(key) or {"rows": [], "truncated": False}
            cache["rows"] = [r for r in cache["rows"] if _p_rid(pkg.key, act, r) != rid]
            left = cache["rows"]
            if left:
                self._pending_cache[key] = cache
            else:
                self._pending_cache.pop(key, None)
                pkg.edited.pop(act, None)
                pkg._trees.pop(act, None)
            # 数据缓存失效（与 apply() 一致：当量和挂载/装甲视图都要重建）
            self._ammo_cat = None
            self._ammo_lib = None
            _cache_drop("ammo_library", "ammo_catalog")
            if pkg.key == "aces":
                MESH.clear()
            note("已撤销 1 处内存改动：" + (row["field"] or row["label"]))
            count = sum(len(c["rows"]) for c in self._pending_cache.values())
            return {"ok": True, "id": rid, "count": count,
                    "fileCleared": not left, "file": act, "container": pkg.key,
                    "dirty": {p.key: p.dirty() for p in self.packages if p.edited}}

    def _revert_row(self, tree, row):
        """把明细里这一条改动写回原值（定位用 row['tokens']，不信任前端传来的路径）。"""
        tokens = row.get("tokens") or []
        if not tokens:
            raise KeyError("无法定位改动字段")
        cur = tree
        for k, i, _show in tokens[:-1]:
            vals = cur.get(k)
            if not isinstance(vals, (list, tuple)) or i >= len(vals) \
                    or not isinstance(vals[i], dict):
                raise KeyError("字段路径已变化（%s），请重新打开预览再试" % row["field"])
            cur = vals[i]
        k, i, _show = tokens[-1]
        vals = cur.get(k)
        old = row.get("_old_node")
        op = row["op"]
        if op == "changed":
            if not isinstance(vals, (list, tuple)) or i >= len(vals):
                raise KeyError("字段位置已变化（%s）" % row["field"])
            vals[i] = old
        elif op in ("added", "addsec"):
            if not isinstance(vals, (list, tuple)) or i >= len(vals):
                raise KeyError("字段位置已变化（%s）" % row["field"])
            del vals[i]
            if not vals:
                del cur[row.get("_ekey") or k]
        elif op in ("removed", "delsec"):
            if isinstance(vals, (list, tuple)):
                vals.insert(i, old)
            else:
                cur[row.get("_okey") or Name.of(k)] = [old]
        else:
            raise KeyError("不支持的撤销类型：%s" % op)
