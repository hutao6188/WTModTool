# -*- coding: utf-8 -*-
"""app/store/effects/crossmods2.py —— A1 机械拆分（方法体逐字符未改）。"""

from ...core import (
    CATALOG_FILE, COUNTRY_CN, EXP_CLASS_CN, N, Name, PROGRAM_DIR, Path, REAL_COUNTRIES, W,
    _cache_drop, _catalog_invalidate, _catalog_original, _common_prefix_len, _load_catalog,
    _write_bytes_atomic, copy, json, note, os, re, ship_classify, shutil, time,
    wpcost_weapon_key,
)

class CrossMods2Mixin:
    """A1 子 mixin（crossmods2）：方法体逐字符未改。"""

    def _cross_mod_add(self, base, country, gold, display_name=""):
        """把母体 base 克隆到目标国科技树（写 Mod/wt_cross_nation/vehicles.json）。

        按 _cross_mod_probe 探测到的 mod_loader 版本写对应格式：
          0.9.5  ：base=母体 + country/gold（金币高级载具栏，沿用老行为）
          0.9.5+ ：base=目标国同型现役车 + nativeFile=native/<母体>.blk + rank/battleRating
                   + economySource（同国同等级研发车）+ techTreeFolderWith（同折叠组）
        base 不在 unit-catalog 里的「隐藏载具」也支持（放宽了原来的硬拒绝）：
        这类单位在游戏里没有 wpcost 条目，直接当 base 会让 mod_loader 整包报错、
        连带现有高级载具全部消失；所以改用
          base = 同型现役车（提供 wpcost/图标/rank/BR 模板）
          nativeFile = 该隐藏载具自己的 blk（模型/装甲/武器全用它）
        """
        cat = _load_catalog()
        key = str(base).lower()
        if country not in REAL_COUNTRIES:
            return {"ok": False, "error": "未知国家 %s" % country}
        try:
            gold = int(gold)
        except Exception:
            return {"ok": False, "error": "金币价必须是整数"}
        if not 0 <= gold <= 1000000:
            return {"ok": False, "error": "金币价必须在 0～1000000"}
        info = self._cross_mod_probe()
        if key not in cat:
            unit = next((u for u in (self.units or [])
                         if str(u.get("id") or "").lower() == key), None)
            if unit is None:
                return {"ok": False, "error": "catalog 和单位索引里都没有 %s" % base}
            reason = self._hidden_drop_reason(unit)
            if reason:
                return {"ok": False, "error": "%s 不适合：%s" % (base, reason)}
            entries = self._cross_mod_load()
            used = {str(e.get("id")) for e in entries if isinstance(e, dict)}
            rel = self._cross_mod_native_rel(key) or ("units/%s.blk" % key)
            if any(isinstance(e, dict) and e.get("nativeFile") in (rel, "units/%s.blk" % key)
                   for e in entries):
                return {"ok": False, "error": "已存在（nativeFile=%s）" % rel}
            spec, err = self._cross_mod_hidden_entry(unit, country, gold, display_name,
                                                    used, True)
            if err:
                return {"ok": False, "error": err}
            try:
                rendered = self._cross_mod_render(spec, info)
            except Exception as exc:
                return {"ok": False, "error": str(exc)[:200]}
            entries.append(rendered)
            self._cross_mod_save(entries)
            self._cross_mod_mark([rendered.get("id")], "跨国复制：新增隐藏载具")
            self._cross_mod_sync_ui([rendered.get("id")])
            return {"ok": True, "id": rendered.get("id"), "count": len(entries),
                    "modLoader": info["version"], "schema": info["schema"],
                    "host": rendered.get("base"),
                    "nativeFile": rendered.get("nativeFile", ""),
                    "note": "隐藏载具已按 %s 格式写入 Mod/wt_cross_nation（宿主 %s）；重启游戏后生效"
                            % (info["version"], rendered.get("base"))}
        entry = cat[key]
        if entry.get("masterUnit") or entry.get("slaveUnits"):
            return {"ok": False, "error": "%s 是分体载具，不能当母体" % base}
        if str(entry.get("class") or "") == "exp_human":
            return {"ok": False, "error": "%s 是步兵/飞行员单位，不能当载具" % base}
        vid = self._cross_mod_vid(base, country)
        entries = self._cross_mod_load()
        if any(e.get("id") == vid for e in entries):
            return {"ok": False, "error": "已存在 %s" % vid}
        if not display_name:
            display_name = (N.display(base) or base) if hasattr(N, "display") else base
        spec = {"id": vid, "display_name": str(display_name)[:100],
                "src": key, "base": key, "country": country, "gold": gold,
                "page": str(entry.get("shopGroup") or ""),
                "rank": entry.get("rank"), "cls": str(entry.get("class") or ""),
                "br": entry.get("battleRating"), "native": "",
                "silver": entry.get("silver"), "research": entry.get("research"),
                "techTreeBeside": "", "exclusive_text": self.CROSS_EXCLUSIVE_TEXT,
                "new_release_badge": True}
        try:
            rendered = self._cross_mod_render(spec, info)
        except Exception as exc:
            return {"ok": False, "error": str(exc)[:200]}
        entries.append(rendered)
        self._cross_mod_save(entries)
        self._cross_mod_mark([vid], "跨国复制：新增副本")
        self._cross_mod_sync_ui([vid])
        if info["schema"] == "new":
            fmt = ("0.9.5+ 换壳（base=%s / rank=%s / BR=%s / native=%s / economySource=%s / "
                   "techTreeFolderWith=%s）"
                   % (rendered.get("base"), rendered.get("rank", ""),
                      rendered.get("battleRating", ""), rendered.get("nativeFile", ""),
                      rendered.get("economySource", ""),
                      rendered.get("techTreeFolderWith", "")))
        else:
            fmt = ("0.9.5（country=%s / gold=%s 高级载具栏）"
                   % (rendered.get("country", ""), rendered.get("gold")))
        return {"ok": True, "id": vid, "count": len(entries), "modLoader": info["version"],
                "schema": info["schema"], "format": fmt,
                "note": "已按 %s 格式写入 Mod/wt_cross_nation；重启游戏后生效" % info["version"]}

    def _cross_mod_hosts(self, page):
        """某商店页（army/aviation/helicopters/ships/boats）可当经济宿主的现役车列表。"""
        cache = getattr(self, "_cross_host_cache", None)
        if cache is None:
            cache = self._cross_host_cache = {}
        if page in cache:
            return cache[page]
        cat = _load_catalog()
        orig = _catalog_original()
        out = []
        for low, entry in cat.items():
            if str(entry.get("shopGroup") or "") != page:
                continue
            if entry.get("masterUnit") or entry.get("slaveUnits"):
                continue
            if str(entry.get("class") or "") == "exp_human":
                continue
            out.append((orig.get(low, low), entry))
        cache[page] = out
        return out

    def _cross_mod_host_for(self, unit):
        """给隐藏载具挑宿主：同商店页 + 同国别优先 + id 最长公共前缀 + 同类目加分。"""
        kind = str(unit.get("kind") or "")
        if kind == "ship":
            pages = (["boats", "ships"] if unit.get("water") == "绿水" else ["ships", "boats"])
        elif kind == "air":
            pages = ["aviation"]
        elif kind == "tank":
            pages = ["army"]
        elif kind == "helicopter":
            pages = ["helicopters", "aviation"]
        else:
            return None
        uid = str(unit.get("id") or "").lower()
        cn = str(unit.get("country") or "")
        cls = str(unit.get("cls") or "")
        water = unit.get("water")
        best, best_score = None, None
        for page in pages:
            for base, entry in self._cross_mod_hosts(page):
                score = 0
                if COUNTRY_CN.get(str(entry.get("country") or "")) == cn:
                    score += 2000
                score += min(_common_prefix_len(uid, base.lower()), 40) * 10
                if kind == "ship":
                    hcls, hwater = ship_classify(base, entry, self.aces,
                                                 self._unittags().get(str(base).lower()))
                    if hcls and cls and hcls == cls:
                        score += 300
                    if hwater and water and hwater == water:
                        score += 100
                elif cls and EXP_CLASS_CN.get(str(entry.get("class") or "")) == cls:
                    score += 300
                if best_score is None or score > best_score:
                    best, best_score = (base, entry), score
        return best

    def _cross_mod_hidden_entry(self, unit, country, gold, display_name, used, materialize):
        """造一条隐藏载具 **spec**（base=同型宿主 + nativeFile=自己的 blk）。

        返回的是内部 spec，由 _cross_mod_render 按 mod_loader 版本渲染成条目。
        materialize=False 是 dry-run：只算不落盘（不写 blk、不写 vehicles.json）。
        """
        host = self._cross_mod_host_for(unit)
        if not host:
            return None, "没有同型宿主（catalog 里找不到可做经济模板的现役载具）"
        base, host_entry = host
        if country not in REAL_COUNTRIES:
            country = str(host_entry.get("country") or "")
        if country not in REAL_COUNTRIES:
            return None, "国别不在游戏 10 国里"
        uid = str(unit.get("id") or "")
        blk = str(unit.get("blk") or "")
        if not blk:
            return None, "单位索引里没有 blk 路径"
        if not self.aces.resolve(blk):
            return None, "aces 归档里找不到单位 blk"
        # 飞机/直升机的飞行模型是 fm/<单位>.blk（新格式用 fmFile 显式指；老格式靠单位名约定）。
        # mod 只能换单位 blk、不能附带 fm/*.blk，所以只接受带 fmFile 的飞机。
        if str(unit.get("kind") or "") in ("air", "helicopter"):
            fm = ""
            try:
                fm = str(W.gvt(self.aces.load(blk), "fmFile") or "")
            except Exception:
                fm = ""
            if not fm:
                return None, "飞机没有 fmFile（客户端会按 fm/<新id>.blk 找飞行模型，mod 不能附带）"
            if not self.aces.resolve("gamedata/flightmodels/" + fm):
                return None, "fmFile 指向的飞行模型不在归档里"
        # mod_loader 的 id 只允许 [a-z0-9_]（h-75a-7、b-25j-30 这类带 '-' 的必须转换）
        safe = re.sub(r"[^a-z0-9_]+", "_", uid.lower()).strip("_")
        if not safe or not safe[0].isalpha():
            return None, "id 无法转成合法的 mod 载具 id"
        seq = 0
        while True:
            vid = self._cross_mod_dup_vid(safe, country, seq)
            if vid not in used:
                break
            seq += 1
            if seq > 1000:
                return None, "生成唯一 id 失败"
        used.add(vid)
        rel = self._cross_mod_native_rel(uid) or ("units/%s.blk" % uid.lower())
        if materialize:
            try:
                raw = self.aces.member_bytes(blk)
            except Exception as exc:
                return None, "读取单位 blk 失败：%s" % str(exc)[:80]
            path = self._cross_mod_dir() / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
        if not display_name:
            display_name = str(unit.get("name") or uid)
        return {
            "id": vid, "display_name": str(display_name)[:100],
            "src": uid, "base": base, "country": country, "gold": gold,
            "page": str(host_entry.get("shopGroup") or ""),
            "rank": host_entry.get("rank"), "cls": str(host_entry.get("class") or ""),
            "br": host_entry.get("battleRating"), "native": rel,
            "silver": host_entry.get("silver"), "research": host_entry.get("research"),
            "techTreeBeside": "", "exclusive_text": self.CROSS_EXCLUSIVE_TEXT,
            "new_release_badge": True,
        }, ""

    def _cross_mod_add_hidden(self, include_props=False, write=False, gold=10000):
        """把「隐藏载具」（/api/units 里 shopGroup 为空）批量加进高级载具栏。

        dry-run（write=false）只统计；write=true 才写 blk + vehicles.json。
        """
        if not self.ready:
            return {"ok": False, "error": "正在打开归档，请稍候"}
        try:
            gold = 10000 if gold in (None, "") else int(gold)
        except Exception:
            return {"ok": False, "error": "金币价必须是整数"}
        if not 0 < gold <= 1000000:
            return {"ok": False, "error": "金币价必须在 1～1000000"}
        entries = self._cross_mod_load()
        used = {str(e.get("id")) for e in entries if isinstance(e, dict)}
        have = {str(e.get("nativeFile")) for e in entries if isinstance(e, dict)}
        hidden = [u for u in (self.units or []) if str(u.get("shopGroup") or "") == ""]
        added, kinds, dropped = [], [], {}
        for unit in hidden:
            reason = self._hidden_drop_reason(unit, include_props)
            if reason:
                dropped.setdefault(reason, []).append(unit["id"])
                continue
            rel = "units/%s.blk" % str(unit.get("id") or "").lower()
            if rel in have:
                dropped.setdefault("已加过（vehicles.json 里已有该 nativeFile）", []).append(unit["id"])
                continue
            ent, err = self._cross_mod_hidden_entry(unit, "", gold, "", used, bool(write))
            if err:
                dropped.setdefault(err, []).append(unit["id"])
                continue
            added.append(ent)
            kinds.append(str(unit.get("kind") or ""))
            have.add(rel)
        info = self._cross_mod_probe()
        rendered, render_errors = [], {}
        for spec in added:
            try:
                rendered.append(self._cross_mod_render(spec, info))
            except Exception as exc:
                render_errors.setdefault(str(exc)[:120], []).append(spec["src"])
        if write and rendered:
            current = self._cross_mod_load()          # 重新读，避免覆盖期间别人的改动
            known = {str(e.get("id")) for e in current if isinstance(e, dict)}
            current.extend([e for e in rendered if e["id"] not in known])
            self._cross_mod_save(current)
            self._cross_mod_mark([e.get("id") for e in rendered], "跨国复制：隐藏载具批量写入")
            self._cross_mod_sync_ui([e.get("id") for e in rendered])
            entries = current
        by_country, by_kind = {}, {}
        for ent, kind in zip(added, kinds):
            by_country[ent["country"]] = by_country.get(ent["country"], 0) + 1
            by_kind[kind] = by_kind.get(kind, 0) + 1
        for reason, ids in render_errors.items():
            dropped.setdefault(reason, []).extend(ids)
        return {
            "ok": True, "write": bool(write), "gold": gold,
            "modLoader": info["version"], "schema": info["schema"],
            "totalHidden": len(hidden), "wouldAdd": len(added),
            "added": len(rendered) if write else 0,
            "byCountry": by_country, "byKind": by_kind,
            "dropped": {r: len(ids) for r, ids in dropped.items()},
            "droppedSample": {r: ids[:8] for r, ids in dropped.items()},
            "sample": rendered[:5],
            "count": len(entries),
            "note": ("已按 %s 格式写入 Mod/wt_cross_nation/vehicles.json + units/*.blk；重启游戏后生效"
                     % info["version"] if write else "dry-run：没有改任何文件"),
        }

    def _cross_mod_duplicate(self, unit, count, gold):
        """把本国 unit 在本国高级载具栏复制 count 份（复用跨国复制的 mod 系统）。

        国家自动取 unit-catalog 的 country 字段（catalog 里是 country_xxx）；
        id 由 base + 国家生成，已被占用/重复时追加 _1、_2… 后缀，总长不超过 48。
        """
        key = str(unit or "").strip().lower()
        if not key:
            return {"ok": False, "error": "缺少 unit"}
        info = _load_catalog().get(key)
        if not isinstance(info, dict):
            return {"ok": False, "error": "catalog 里没有载具 %s" % unit}
        country = str(info.get("country") or "")
        if not country:
            return {"ok": False, "error": "载具 %s 在 catalog 里没有国家字段" % unit}
        if country not in REAL_COUNTRIES:
            return {"ok": False, "error": "未知国家 %s" % country}
        if info.get("masterUnit") or info.get("slaveUnits"):
            return {"ok": False, "error": "%s 是分体载具，不能复制" % unit}
        try:
            count = 1 if count in (None, "") else int(count)
        except Exception:
            return {"ok": False, "error": "复制数量必须是整数"}
        if not 1 <= count <= 10:
            return {"ok": False, "error": "复制数量必须在 1～10"}
        try:
            gold = 10000 if gold in (None, "") else int(gold)
        except Exception:
            return {"ok": False, "error": "金币价必须是整数"}
        if not 0 < gold <= 1000000:
            return {"ok": False, "error": "金币价必须在 1～1000000"}

        display_name = (N.display(unit) or key) if hasattr(N, "display") else key
        probe = self._cross_mod_probe()
        entries = self._cross_mod_load()
        used = {str(e.get("id")) for e in entries if isinstance(e, dict)}
        created, seq = [], 0
        while len(created) < count and seq <= 1000:
            vid = self._cross_mod_dup_vid(key, country, seq)
            seq += 1
            if vid in used:          # 基础 id 已存在（已复制过）：换下一个序号
                continue
            used.add(vid)
            try:
                entries.append(self._cross_mod_render({
                    "id": vid, "display_name": str(display_name)[:100],
                    "src": key, "base": key, "country": country, "gold": gold,
                    "page": str(info.get("shopGroup") or ""), "rank": info.get("rank"),
                    "cls": str(info.get("class") or ""), "br": info.get("battleRating"),
                    "native": "", "silver": info.get("silver"),
                    "research": info.get("research"), "techTreeBeside": "",
                    "exclusive_text": self.CROSS_EXCLUSIVE_TEXT,
                    "new_release_badge": True}, probe))
            except Exception as exc:
                return {"ok": False, "error": str(exc)[:200]}
            created.append(vid)
        if not created:
            return {"ok": False, "error": "没有可用的唯一 id（同名副本过多）"}
        self._cross_mod_save(entries)
        self._cross_mod_mark(created, "跨国复制：本国复制")
        self._cross_mod_sync_ui(created)
        return {"ok": True, "created": created, "country": country, "gold": gold,
                "modLoader": probe["version"], "schema": probe["schema"],
                "count": len(entries),
                "note": "已按 %s 格式写入 Mod/wt_cross_nation；重启游戏后生效" % probe["version"]}

    def _cross_mod_items(self):
        """Mod/wt_cross_nation/vehicles.json → 界面用的「自定义 / 跨国载具」列表（只读）。

        0.9.5 与 0.9.5+ 两种 schema 都先用 _cross_mod_spec 归一再取字段，界面不用关心版本。
        每条带：id / displayName / nameCn（母体官方名）/ unit（母体单位）/ country /
        countryCn / page / kind / rank / br / nativeFile / fileExists / img / icon。
        **不在游戏原版 shop.blk 里**，所以科技树只能单独一栏显示（见前端 tt-custom）。
        """
        out = []
        for ent in self._cross_mod_load():
            if not isinstance(ent, dict):
                continue
            try:
                spec = self._cross_mod_spec(ent)
            except Exception:
                spec = {}
            eid = str(ent.get("id") or spec.get("id") or "")
            if not eid:
                continue
            src = str(spec.get("src") or ent.get("base") or "")
            page = str(spec.get("page") or "")
            country = str(ent.get("country") or spec.get("country") or "")
            native = str(ent.get("nativeFile") or spec.get("native") or "")
            kind = self.PAGE_KIND.get(page, "")
            if not kind and src:
                hit = next((u for u in (self.units or [])
                            if str(u.get("id") or "").lower() == src.lower()), None)
                if hit:
                    kind = str(hit.get("kind") or "")
            name_cn = ""
            try:
                if hasattr(N, "display"):
                    name_cn = str(N.display(src) or "")
            except Exception:
                name_cn = ""
            item = dict(ent)                     # 原始条目字段保留（nativeFile 等）
            # 侧视图：母体有就直出；没有（如航母）就退回单位图标 —— 避免前端 404 + 空白
            img = ""
            try:
                if kind and src and self.unit_image_bytes(kind, src):
                    img = "/api/unitimg/%s/%s" % (kind, src)
            except Exception:
                img = ""
            item.update({
                "id": eid,
                "displayName": str(ent.get("displayName") or spec.get("display_name") or eid),
                "nameCn": name_cn, "unit": src, "country": country,
                "countryCn": COUNTRY_CN.get(country) or COUNTRY_CN.get("country_" + country, ""),
                "page": page, "kind": kind,
                "rank": spec.get("rank", ent.get("rank")),
                "battleRating": spec.get("br", ent.get("battleRating")),
                "nativeFile": native,
                "fileExists": bool(native) and (self._cross_mod_dir() / native).is_file(),
                # 跨国副本自己没有侧视图 → 用母体的；没有侧视图的单位用图标；都没有则占位图
                "img": img,
                "icon": ("%s_ico" % src) if src else "",
                "custom": True,
                "tag": "跨国/自定义",
            })
            out.append(item)
        return out

    def _cross_mod_purge_rows(self, vid):
        """防御性清理：把与副本 id 同名的 wpcost / shop / catalog 行删掉。

        0.9.5+ 的 Mod 方案本身**不写**这三处（游戏启动时由 mod_loader 临时建），所以正常
        情况这里什么都不做；但早期版本（0.9.5「写进 wpcost + shop」方案）或手工修补可能留下
        同名行，移除时一起清干净。wpcost/shop 是内存改动，需要随后「保存并安装」才落盘，
        返回值里的 needsInstall 就是提示这个的。
        """
        res = {"wpcost": False, "shop": 0, "catalog": False, "needsInstall": False}
        # 1) wpcost
        try:
            wc = self.char.load(W.WPC)
            hit = [k for k in list(wc.keys()) if str(k).lower() == str(vid).lower()]
            for k in hit:
                wc.pop(k, None)
            if hit:
                self.char.put(W.WPC, wc)
                res["wpcost"] = True
                res["needsInstall"] = True
        except Exception:
            pass
        # 2) shop.blk（任何国家/分支的 range 里）
        try:
            shop = self.char.load("config/shop.blk")
            hit = 0
            for cname in list(shop.keys()):
                cnode = W.first(shop, cname)
                if not isinstance(cnode, dict):
                    continue
                for br in list(cnode.keys()):
                    bnode = W.first(cnode, br)
                    blocks = W.first(bnode, "range") if isinstance(bnode, dict) else None
                    for blk in (blocks if isinstance(blocks, list) else [blocks]):
                        if not isinstance(blk, dict):
                            continue
                        for uk in [k for k in blk.keys() if str(k).lower() == str(vid).lower()]:
                            blk.pop(uk, None)
                            hit += 1
            if hit:
                self.char.put("config/shop.blk", shop)
                self._shop_tree = None
                _cache_drop("techtree")
                res["shop"] = hit
                res["needsInstall"] = True
        except Exception:
            pass
        # 3) data/unit-catalog.json（离线游戏的商店/科技树数据源）
        try:
            path = W.GAME / CATALOG_FILE
            raw = path.read_text(encoding="utf-8-sig")
            data = json.loads(raw)
            units = data.get("units") if isinstance(data, dict) else None
            if isinstance(units, dict):
                keys = [k for k in units.keys() if str(k).lower() == str(vid).lower()]
                if keys:
                    for k in keys:
                        units.pop(k, None)
                    newline = "\r\n" if "\r\n" in raw else "\n"
                    text = json.dumps(data, ensure_ascii=False, indent=2)
                    if newline != "\n":
                        text = text.replace("\n", newline)
                    if raw.endswith(newline):
                        text += newline
                    tmp = path.with_name(path.name + ".tmp")
                    tmp.write_text(text, encoding="utf-8")
                    os.replace(tmp, path)
                    res["catalog"] = True
                    _catalog_invalidate()
        except Exception:
            pass
        return res

    def _cross_mod_remove(self, vid):
        """移除一条自定义 / 跨国载具（**干净**：vehicles.json + 生成的 blk + 遗留 wpcost 行）。

        步骤：
          ① 从 Mod/wt_cross_nation/vehicles.json 删该条目，并按探测到的 mod_loader 版本重写
             （0.9.5+ 同时刷新 vehicles.095.json 回退副本；`_cross_mod_save` 已有逻辑不动）；
          ② 扫模组目录，删掉不再被其它条目引用的 .blk（自定义/隐藏载具的 native 副本）；
          ③ 若旧版清单 _cross_nation.json 里有同 id 记录（走 shop/wpcost 的老方案）→ 调
             cross_nation_remove 把 shop 行 / wpcost 行 / aces 文件一并撤掉（进内存，需装机）；
          ④ 防御性清 wpcost / shop / catalog 里同 id 的残留行（正常 0 条）。
        返回：{ok, count, removed, displayName, files(已删文件), wpcost, shop, catalog, needsInstall}
        """
        vid = str(vid or "").strip()
        if not vid:
            return {"ok": False, "error": "缺少 id"}
        entries = self._cross_mod_load()
        target = next((e for e in entries
                       if isinstance(e, dict) and str(e.get("id") or "") == vid), None)
        if target is None:
            return {"ok": False, "error": "Mod/wt_cross_nation/vehicles.json 里没有 id=%s" % vid}
        keep = [e for e in entries if not (isinstance(e, dict) and str(e.get("id") or "") == vid)]
        self._cross_mod_save(keep)                       # ①
        self._cross_mod_mark([vid], "跨国复制：移除副本")
        self._cross_mod_remove_ui([vid])                 # ①.5 fix302：清 loose UI 图
        files = self._cross_mod_prune_files(keep)        # ②
        legacy = None
        try:                                             # ③
            if self._cross_find(vid):
                legacy = self._apply_one("cross_nation_remove", {"id": vid})
        except Exception as e:
            legacy = {"error": str(e)[:160]}
        rows = self._cross_mod_purge_rows(vid)           # ④
        prof_clean = None
        try:                                             # ⑤ 清存档里的 owned/modifications/crew 引用（先备份）
            prof_clean = self._profile_remove_ids([vid])
        except Exception as e:
            prof_clean = {"ok": False, "error": repr(e)}
        note("跨国复制：移除 %s（剩余 %d 条；删 blk %s）"
             % (vid, len(keep), ", ".join(files) if files else "无"))
        return {"ok": True, "existed": True, "removed": vid, "count": len(keep),
                "displayName": str(target.get("displayName") or vid),
                "files": files, "legacy": legacy,
                "wpcost": rows["wpcost"], "shop": rows["shop"], "catalog": rows["catalog"],
                "profileClean": prof_clean,
                "needsInstall": bool(rows["needsInstall"]),
                "note": ("已从 Mod/wt_cross_nation/vehicles.json 删除，"
                         + ("并清理 %d 个生成的 blk 文件；" % len(files) if files else "没有需要清理的 blk；")
                         + ("发现遗留 wpcost/shop 行，已加入待安装改动，请点「保存并安装」。"
                            if rows["needsInstall"] else "重启游戏后生效。"))}
