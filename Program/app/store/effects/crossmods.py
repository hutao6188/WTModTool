# -*- coding: utf-8 -*-
"""app/store/effects/crossmods.py —— A1 机械拆分（方法体逐字符未改）。"""

from ...core import (
    CATALOG_FILE, COUNTRY_CN, EXP_CLASS_CN, N, Name, PROGRAM_DIR, Path, REAL_COUNTRIES, W,
    _cache_drop, _catalog_invalidate, _catalog_original, _common_prefix_len, _load_catalog,
    _write_bytes_atomic, _write_catalog_copy, copy, json, note, os, re, ship_classify, shutil, time,
    wpcost_weapon_key,
)

class CrossModsMixin:
    """A1 子 mixin（crossmods）：方法体逐字符未改。"""

    def _cross_mod_native_map(self):
        """{副本 id(lower): (kind, 磁盘 Path)} —— 跨国外卡的独立单位 blk（Mod 包 native/ 下）。"""
        cached = getattr(self, "_cross_native_map", None)
        if cached is not None:
            return cached
        out = {}
        try:
            base = self._cross_mod_dir()
            doc = json.loads((base / "vehicles.json").read_text(encoding="utf-8-sig"))
            rows = doc.get("vehicles") if isinstance(doc, dict) else doc
            for r in (rows or []):
                if not isinstance(r, dict):
                    continue
                uid = str(r.get("id") or "").strip().lower()
                nf = str(r.get("nativeFile") or "").strip().replace("\\", "/").lstrip("/")
                if not uid or not nf:
                    continue
                p = base / nf
                if not p.is_file():
                    continue
                low = nf.lower()
                kind = "ship" if "/ships" in low else ("air" if "flightmodels" in low else "tank")
                out[uid] = (kind, p)
        except Exception:
            out = {}
        self._cross_native_map = out
        return out

    def _cross_mod_load(self):
        try:
            data = json.loads((self._cross_mod_dir() / "vehicles.json").read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except Exception:
            return []

    def _cross_mod_probe(self):
        """识别游戏 backend/mod_loader.py 的载具字段白名单版本。

        0.9.5+（新版）：allowed 里有 techTreeBeside（还有 economySource 等），没有 country/gold。
        0.9.5 （旧版）：allowed 里有 country/gold/shopAnchor（gold>0 → 高级载具栏、金币购买）。
        读不到 / 认不出 → 一律按 0.9.5 旧格式写，保证老版本用户不受影响。
        """
        path = W.GAME / "backend" / "mod_loader.py"
        info = {"path": str(path), "found": False, "schema": "old", "version": "0.9.5",
                "fields": list(self.MOD_FIELDS_095), "note": ""}
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except Exception:
            info["note"] = "没读到 backend/mod_loader.py，按 0.9.5 旧格式写"
            return info
        fields = ()
        for block in re.findall(r"allowed\s*=\s*\{([^}]*)\}", text):
            got = re.findall(r'"([A-Za-z][A-Za-z0-9_]*)"', block)
            if "base" in got and "nativeFile" in got:      # 只认载具白名单那个 allowed
                fields = tuple(got)
                break
        if not fields:
            info["note"] = "mod_loader.py 里没找到载具字段白名单，按 0.9.5 旧格式写"
            return info
        info.update(found=True, fields=fields)
        if "techTreeBeside" in fields:
            info.update(schema="new", version="0.9.5+",
                        note="mod_loader 载具白名单含 techTreeBeside（0.9.5+ 新 schema），按新格式写")
        elif "country" in fields or "gold" in fields:
            info.update(note="mod_loader 载具白名单含 country/gold（0.9.5 旧 schema），按旧格式写")
        else:
            info.update(version="0.9.5（无 country/gold）",
                        note="mod_loader 载具白名单既无 techTreeBeside 也无 country/gold，"
                             "只写两版都认的字段")
        return info

    def _cross_mod_allowed(self, info=None):
        info = info if info is not None else self._cross_mod_probe()
        return set(info.get("fields") or self.MOD_FIELDS_095)

    def _cross_mod_spec(self, ent):
        """任意一版 vehicles.json 条目 → 内部 spec（这样两版格式可以互相重渲染）。"""
        cat = _load_catalog()
        eid = str(ent.get("id") or "")
        base = str(ent.get("base") or "")
        native = str(ent.get("nativeFile") or "")
        country = str(ent.get("country") or "")
        base_entry = cat.get(base.lower()) or {}
        # 母体单位：新格式从 nativeFile 文件名反推；旧格式 base 本身就是母体
        src = native.rsplit("/", 1)[-1][:-4] if native else ""
        if not src:
            src = base
        src_entry = cat.get(src.lower()) or {}
        page = str(base_entry.get("shopGroup") or src_entry.get("shopGroup") or "")
        if not country:
            country = str(base_entry.get("country") or src_entry.get("country") or "")
        # 跨国副本的 country 必须=目标国：旧条目缺 country（或写成母体国）时，
        # 从 id 末尾的 _<目标国> 反推（如 ..._pantsyr_sm_sv_usa → usa）。
        _ms = re.findall(r"_(usa|germany|ussr|britain|japan|china|italy|france|sweden|israel|egypt)(?:_|$)", eid.lower())
        if _ms:
            country = "country_" + _ms[-1]   # 取最后一段并补 country_ 前缀（catalog/REAL_COUNTRIES 都是这个格式）
        try:
            gold = int(ent.get("gold") or 10000)
        except Exception:
            gold = 10000
        return {
            "id": eid, "display_name": str(ent.get("displayName") or eid)[:100],
            "src": src, "base": base, "country": country, "gold": gold, "page": page,
            "rank": src_entry.get("rank", base_entry.get("rank")),
            "cls": str(src_entry.get("class") or base_entry.get("class") or ""),
            "br": src_entry.get("battleRating", base_entry.get("battleRating")),
            "native": native,
            "silver": ent.get("silver", src_entry.get("silver", base_entry.get("silver"))),
            "research": ent.get("research", src_entry.get("research", base_entry.get("research"))),
            "techTreeBeside": str(ent.get("techTreeBeside") or ""),
            "exclusive_text": str(ent.get("exclusiveText") or ""),
            "new_release_badge": ent.get("newReleaseBadge") is True,
        }

    def _cross_mod_shell_host(self, page, country, rank, cls=""):
        """0.9.5+ 换壳母体：目标国 + 同商店页 + 等级最接近 + 同类目优先的现役（研发线）载具。

        返回 data/unit-catalog.json 里的**原始键**；找不到返回空串。
        """
        if not page or not country:
            return ""
        orig = _catalog_original()
        best, best_key = "", None
        for low, entry in _load_catalog().items():
            if str(entry.get("country") or "") != country:
                continue
            if str(entry.get("shopGroup") or "") != page:
                continue
            if entry.get("masterUnit") or entry.get("slaveUnits"):      # 分体载具不能当 base
                continue
            if str(entry.get("class") or "") == "exp_human":
                continue
            if entry.get("inShop") is False or entry.get("normalResearch") is False:
                continue
            score = 0
            if cls and str(entry.get("class") or "") == cls:
                score += 1000                                          # 同类目（坦克找坦克、防空找防空）
            try:
                score -= abs(int(entry.get("rank")) - int(rank)) * 100  # 等级越近越好
            except (TypeError, ValueError):
                pass
            order = entry.get("shopOrder")
            order = order if isinstance(order, int) else 999999
            key = (score, -order)                                      # 同分取科技树里更靠前的
            if best_key is None or key > best_key:
                best, best_key = low, key
        return orig.get(best, best) if best else ""

    def _cross_mod_anchor(self, base, page, country, rank, research_only=False,
                          avoid_base=False, cls=""):
        """techTreeFolderWith / economySource 的锚点：目标国 + 同商店页 + **同等级**的在售载具。

        树位（avoid_base=False）：优先母体自己（游戏自带的 M1 AGDS 就是
        `techTreeFolderWith: 自己的 base`）。
        经济（avoid_base=True）：优先**另一台**同等级研发车（照 ZBD100 的 economySource 写法），
        同类目（坦克抄坦克、防空抄防空）优先。
        没有同等级锚点返回空串（树位退回 previousUnit 研发线 / 经济退回硬写数值）。
        research_only=True 时只认研发线载具（economySource 的要求）。
        """
        cat = _load_catalog()
        base_low = str(base or "").lower()
        base_entry = cat.get(base_low) or {}
        country = str(base_entry.get("country") or country or "")
        page = str(base_entry.get("shopGroup") or page or "")
        try:
            rank = int(rank if rank is not None else base_entry.get("rank"))
        except (TypeError, ValueError):
            return ""

        def fits(entry):
            return (entry.get("rank") == rank
                    and (not research_only or entry.get("normalResearch") is not False))

        pool = self._cross_mod_pool(page, country)
        cands = [(low, entry) for low, entry in pool.items() if fits(entry)]
        cands.sort(key=lambda c: (0 if (cls and str(c[1].get("class") or "") == cls) else 1,
                                  c[1].get("shopOrder") if isinstance(c[1].get("shopOrder"), int)
                                  else 999999, c[0]))
        others = [low for low, _ in cands if low != base_low]
        base_ok = base_low in pool and fits(pool[base_low])
        if avoid_base:
            # 经济：先挑另一台**同类目**研发车；没有同类目的再退回母体自己；最后才是别的类目
            same_others = [low for low in others
                           if cls and str(pool[low].get("class") or "") == cls]
            rest = [low for low in others if low not in same_others]
            order = same_others + ([base_low] if base_ok else []) + rest
        else:
            order = ([base_low] if base_ok else []) + others
        if not order:
            return ""
        return _catalog_original().get(order[0], order[0])

    def _cross_mod_prev_unit(self, page, country, rank):
        """没有同等级锚点时退回研发线：previousUnit = 同页、等级不高于本项目的前置研发车。"""
        try:
            rank = int(rank)
        except (TypeError, ValueError):
            return ""
        pool = self._cross_mod_pool(page, country)
        cands = [(low, entry) for low, entry in pool.items()
                 if isinstance(entry.get("rank"), int) and entry["rank"] <= rank
                 and entry.get("normalResearch") is not False]
        if not cands:
            return ""
        cands.sort(key=lambda c: (-c[1]["rank"],
                                  -(c[1].get("shopOrder") if isinstance(c[1].get("shopOrder"), int)
                                    else 999999), c[0]))
        low = cands[0][0]
        return _catalog_original().get(low, low)

    def _cross_mod_pool(self, page, country):
        """目标国 + 同商店页的在售载具（{小写 id: catalog 条目}，排除分体与步兵单位）。"""
        out = {}
        if not page or not country:
            return out
        for low, entry in _load_catalog().items():
            if str(entry.get("country") or "") != country:
                continue
            if str(entry.get("shopGroup") or "") != page:
                continue
            if entry.get("masterUnit") or entry.get("slaveUnits"):
                continue
            if str(entry.get("class") or "") == "exp_human":
                continue
            if entry.get("inShop") is False:
                continue
            out[low] = entry
        return out

    def _cross_mod_relocate_native(self, old_rel, new_rel):
        """把旧路径（老的 units/）的单位 blk 原样搬到 native/，返回可用的相对路径。"""
        if not old_rel or not new_rel or old_rel == new_rel:
            return new_rel or old_rel
        d = self._cross_mod_dir()
        old_path, new_path = d / old_rel, d / new_rel
        try:
            if new_path.is_file():
                if old_path.is_file() and old_path.read_bytes() == new_path.read_bytes():
                    old_path.unlink()
                return new_rel
            if old_path.is_file():
                new_path.parent.mkdir(parents=True, exist_ok=True)
                old_path.replace(new_path)
                return new_rel
        except OSError:
            pass
        return old_rel

    def _cross_mod_materialize(self, src, page):
        """把 aces 归档里的母体单位 blk **逐字节**复制成模组 native/<id>.blk（二进制原样）。

        这是 0.9.5+ 换壳的关键：base 只提供国家/等级/经济/图标，模型/装甲/武器全来自这份 blk。
        返回模组内的相对路径；取不到返回空串。
        """
        src = str(src or "")
        folder = self.MOD_SRC_DIR.get(str(page or ""))
        if not src or not folder:
            return ""
        act = self.aces.resolve("%s/%s.blk" % (folder, src))
        if act is None:
            return ""
        raw = self.aces.member_bytes(act)
        rel = self._cross_mod_native_rel(src)
        if not rel:
            return ""
        path = self._cross_mod_dir() / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
        return rel

    def _cross_mod_as_spec(self, ent):
        """入参既可能是磁盘上的条目，也可能是内部 spec；统一成 spec。"""
        if isinstance(ent, dict) and "src" in ent and "display_name" in ent:
            spec = dict(ent)
            for key, default in (("base", ""), ("country", ""), ("gold", 10000),
                                 ("page", ""), ("rank", None), ("cls", ""), ("br", None),
                                 ("native", ""), ("silver", None), ("research", None),
                                 ("techTreeBeside", ""), ("exclusive_text", ""),
                                 ("new_release_badge", False)):
                spec.setdefault(key, default)
            return spec
        return self._cross_mod_spec(ent)

    @staticmethod
    def _cross_mod_country_cc(country):
        c = str(country or "").strip().lower()
        if c.startswith("country_"):
            c = c[len("country_"):]
        return "us" if c == "usa" else (c or "xx")

    def _cross_mod_alias_migrate(self):
        """把旧命名 `<src>_modbase` 的别名迁到 `<src>_<cc>_modbase`，并同步 vehicles.json 的 base。"""
        path = W.GAME / "data" / "unit-catalog.json"
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            units = data["units"]
        except Exception:
            return {"moved": 0}
        moved = {}
        import re as _re
        for uid in list(units.keys()):
            e = units.get(uid)
            if not isinstance(e, dict):
                continue
            if "modAliasFor" not in e:
                # 兼容手工/旧版建的老式别名 <src>_modbase：
                # 若 uid 已经是 <母体>_<cc>_modbase（母体在 catalog 里）则不动；否则按 country 迁。
                if not uid.endswith("_modbase"):
                    continue
                m = _re.match(r"^(.+)_([a-z]+)_modbase$", uid)
                if m and m.group(1) in units:
                    continue          # 已是新式命名
                src_old = uid[: -len("_modbase")]
                if src_old not in units:
                    continue          # 母体不在 catalog，别乱动
                new_uid = "%s_%s_modbase" % (src_old, self._cross_mod_country_cc(e.get("country")))
                if new_uid == uid:
                    continue
                units[new_uid] = e
                units.pop(uid, None)
                moved[uid] = new_uid
                continue
            if "modAliasFor" not in e:
                continue
            src = str(e.get("modAliasFor") or "")
            new_uid = "%s_%s_modbase" % (src, self._cross_mod_country_cc(e.get("country")))
            if uid == new_uid:
                continue
            units[new_uid] = e
            units.pop(uid, None)
            moved[uid] = new_uid
        if moved:
            path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            # vehicles.json 的 base 同步
            try:
                d = self._cross_mod_dir()
                vp = d / "vehicles.json"
                veh = json.loads(vp.read_text(encoding="utf-8"))
                hit = 0
                for v in veh:
                    b = str(v.get("base") or "")
                    if b in moved:
                        v["base"] = moved[b]
                        hit += 1
                if hit:
                    vp.write_text(json.dumps(veh, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                    self._cross_mod_mark([v.get("id") for v in veh], "跨国别名命名迁移")
                note("跨国复制：别名迁移 %d 个（vehicles 命中 %d）" % (len(moved), hit))
            except Exception:
                pass
        return {"moved": len(moved), "map": moved}

    def _cross_mod_ensure_alias(self, src, page, country, rank, anchor=""):
        """给飞机/直升机母体建一个「宿主别名」（catalog only），让 modregistry 跳过 wpcost/unittags 克隆。

        别名不写 wpcost/unittags、inShop=False：科技树/AI 都不会把它当可见载具；
        它只负责让 mod 的 base 通过 mod_loader 校验，从而 wpcost 用我们写进 char 的母体克隆。
        """
        src = str(src or "").strip().lower()
        if not src or page not in ("aviation", "helicopters"):
            return ""
        cc = self._cross_mod_country_cc(country)
        alias = "%s_%s_modbase" % (src, cc)
        path = W.GAME / "data" / "unit-catalog.json"
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            units = data["units"]
        except Exception as exc:
            note("跨国复制：读 unit-catalog.json 失败（别名跳过）：%r" % (exc,))
            return ""
        if alias in units:
            return alias
        base = units.get(src)
        if not isinstance(base, dict):
            return ""
        bak = path.with_suffix(".json.bak-wttool-alias")
        if not bak.exists():
            try:
                bak.write_bytes(path.read_bytes())
            except Exception:
                pass
        ent = copy.deepcopy(base)
        ent.update(country=str(country or base.get("country") or ""),
                   shopGroup=str(page), inShop=False, normalResearch=False,
                   masterUnit="", slaveUnits=[], gold=0, gift="", event="",
                   requiredUnlock="", starter=False, marketplaceItemdefId=0, bundleGroup="")
        if anchor:
            ent["previousUnit"] = str(anchor).lower()
        ent["modAliasFor"] = src          # 标记（backend 不读，仅本工具辨识）
        units[alias] = ent
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, path)
        note("跨国复制：catalog 别名已建 %s ← %s（%s/%s）" % (alias, src, country, page))
        return alias

    def _cross_mod_render(self, ent, info=None):
        """任意一版条目（或内部 spec）→ 目标版 mod_loader 认的字段集合（0.9.5 / 0.9.5+ 双向可转）。

        0.9.5+ 优先「母体当 base + country 覆盖」（本构建 mod_loader 两者都允许）：
          弹药/发动机传动改装、图标全部来自母体，避免换成"目标国宿主"后改装错配；
          若 mod_loader 不允许 country 才退回旧写法（宿主车 + nativeFile + 锚点）：
          * `rank` + `battleRating` 显式写（母体是别人的车，不能指望继承）；
          * 经济走 `economySource`（同国/同页/同等级的研发载具），拿不到才硬写 silver/research；
          * 树位走 `techTreeFolderWith`（同折叠组，M1 AGDS 挂 ADATS 那种），
            没有同等级锚点才退回 `previousUnit` 研发线（ZBD100 挂 ZBD04A 那种）；
          * 单位 blk 放 `native/` 子目录；可选 `exclusiveText` / `newReleaseBadge`。
        """
        info = info if info is not None else self._cross_mod_probe()
        allowed = self._cross_mod_allowed(info)
        spec = self._cross_mod_as_spec(ent)
        orig = _catalog_original()
        out = {"id": spec["id"], "displayName": spec["display_name"]}
        if info.get("schema") == "new":
            cat = _load_catalog()
            base = spec["base"]
            base_entry = cat.get(str(base).lower()) or {}
            # ★ 直接模式（本构建的 mod_loader 同时允许 base 与 country）：
            #   用「母体本人当 base + country 覆盖目标国」，
            #   这样 modregistry 的 wpcost/unittags 克隆都来自母体 →
            #   弹药（弹种/弹药改装）和发动机/传动改装与母体一致，
            #   不会再出现"移植后无炮弹 / 动力系统装不上"。
            if "country" in allowed and spec.get("country") in REAL_COUNTRIES and base:
                out["base"] = orig.get(str(base).lower(), str(base))
                out["country"] = spec["country"]
                page = str(base_entry.get("shopGroup") or spec["page"] or "")
                rank = spec.get("rank")
                if not (type(rank) is int and 1 <= rank <= 9):
                    rank = base_entry.get("rank")
                if type(rank) is int and 1 <= rank <= 9:
                    out["rank"] = rank
                br = spec.get("br")
                if type(br) in (int, float) and 1 <= br <= 15:
                    out["battleRating"] = float(br)
                gold = spec.get("gold")
                if type(gold) is int and 0 <= gold <= 1000000:
                    out["gold"] = gold
                for key in ("silver", "research"):
                    value = spec.get(key)
                    if type(value) is int and value >= 0:
                        out[key] = value
                src = str(spec["src"] or "")
                if src:
                    native = str(spec["native"] or "")
                    want = self._cross_mod_native_rel(src) if src else ""
                    if native and want:
                        native = self._cross_mod_relocate_native(native, want)
                    if not native:
                        native = self._cross_mod_materialize(src, page)
                    if not native:
                        raise ValueError("从归档复制母体 %s 的单位 blk 失败" % src)
                    out["nativeFile"] = native
                label = str(spec.get("exclusive_text") or "")
                if label:
                    out["exclusiveText"] = label
                if spec.get("new_release_badge") is True:
                    out["newReleaseBadge"] = True
                return {k: v for k, v in out.items() if k in allowed}

            if (not base or str(base_entry.get("country") or "") != spec["country"]
                    or str(base_entry.get("shopGroup") or "") != spec["page"]):
                base = self._cross_mod_shell_host(spec["page"], spec["country"],
                                                  spec["rank"], spec["cls"])
                if not base:
                    raise ValueError("目标国 %s 没有可当母体的 %s 载具"
                                     % (spec["country"], spec["page"]))
                base_entry = cat.get(str(base).lower()) or {}
            out["base"] = orig.get(str(base).lower(), str(base))
            page = str(base_entry.get("shopGroup") or spec["page"] or "")
            country = str(base_entry.get("country") or spec["country"] or "")
            # 1) 档位 / 分房：显式写死，避免跟母体走
            rank = spec.get("rank")
            if not (type(rank) is int and 1 <= rank <= 9):
                rank = base_entry.get("rank")
            if type(rank) is int and 1 <= rank <= 9:
                out["rank"] = rank
            br = spec.get("br")
            if type(br) in (int, float) and 1 <= br <= 15:
                out["battleRating"] = float(br)
            # 2) 单位 blk：母体自己的模型/装甲/武器，放 native/（全小写、二进制原样）
            src = str(spec["src"] or "")
            native = str(spec["native"] or "")
            want = self._cross_mod_native_rel(src) if src else ""
            if native and want:
                native = self._cross_mod_relocate_native(native, want)
            # 【飞机/直升机必须自带 nativeFile】原版这类单位的 blk 在
            # gamedata/flightmodels/<unit>.blk；而游戏 backend/mod_loader.py 的「继承 base」
            # 回退路径是 gamedata/units/flightmodels/<base>.blk（归档里没有这个目录）→ 一旦
            # 条目没写 nativeFile，mod_loader 直接抛「未找到基型原生单位文件」，
            # **整个 wt_cross_nation 包全部载具一起加载失败**（坦克/舰船的回退路径存在，所以只有
            # 飞机、直升机炸）。因此这两类即使是「本国复制」（src == base）也必须复制一份 blk。
            need_native = bool(src) and (str(base) == "" or src.lower() != str(base).lower()
                                         or page in ("aviation", "helicopters"))
            if not native and need_native:
                native = self._cross_mod_materialize(src, page)
                if not native:
                    raise ValueError("从归档复制母体 %s 的单位 blk 失败（0.9.5+ 换壳需要它）" % src)
            if native:
                out["nativeFile"] = native
            # 3) 经济：economySource 优先（同国/同页/同等级的**另一台**研发车），拿不到才写死数值
            econ = self._cross_mod_anchor(base, page, country, rank,
                                          research_only=True, avoid_base=True,
                                          cls=str(spec.get("cls") or ""))
            if econ:
                out["economySource"] = econ
            else:
                for key in ("silver", "research"):
                    value = spec.get(key)
                    if type(value) is int and value >= 0:
                        out[key] = value
            # 4) 树位：同折叠组（M1 AGDS 挂 ADATS）；没有同等级锚点才退回研发线
            anchor = self._cross_mod_anchor(base, page, country, rank)
            if anchor:
                out["techTreeFolderWith"] = anchor
            else:
                prev = self._cross_mod_prev_unit(page, country, rank)
                if prev:
                    out["previousUnit"] = prev
            # 5) 独占/作者声明、新载具角标
            label = str(spec.get("exclusive_text") or "")
            if label:
                out["exclusiveText"] = label
            if spec.get("new_release_badge") is True:
                out["newReleaseBadge"] = True
            # 飞机/直升机：base 写「宿主别名」，让客户端 modregistry 跳过 wpcost 克隆，
            # 直接用工具写进 char 的母体 wpcost（挂载/经济全继承母体）。
            if page in ("aviation", "helicopters") and src:
                alias = self._cross_mod_ensure_alias(
                    src, page, country, out.get("rank") or rank or 0,
                    out.get("techTreeFolderWith") or out.get("previousUnit") or "")
                if alias:
                    out["base"] = alias
        else:
            src = spec["src"]
            in_cat = str(src).lower() in _load_catalog()
            if in_cat:
                out["base"] = orig.get(str(src).lower(), str(src))
            elif spec["native"]:
                out["base"] = orig.get(str(spec["base"]).lower(), str(spec["base"]))
            else:
                raise ValueError("母体 %s 不在 catalog 且没有可用的单位 blk 副本" % src)
            if "country" in allowed and spec["country"]:
                out["country"] = spec["country"]
            premium = "gold" in allowed and "country" in allowed
            if premium:                       # 0.9.5：金鹰高级载具栏
                out["gold"] = spec["gold"]
            if spec["native"]:
                out["nativeFile"] = spec["native"]
            if not premium:                   # 没有 gold 的旧版：按研发载具写经济值
                for key in ("silver", "research"):
                    value = spec.get(key)
                    if type(value) is int and value >= 0:
                        out[key] = value
        return {k: v for k, v in out.items() if k in allowed}

    def _cross_mod_save(self, entries):
        """把条目集合按**探测到的 mod_loader 版本**写进 Mod/wt_cross_nation/。

        同时留一份 vehicles.095.json（0.9.5 旧白名单渲染），切回 0.9.5 时改回文件名即可。
        """
        info = self._cross_mod_probe()
        rendered, failed = [], []
        for e in entries:
            if not isinstance(e, dict):
                continue
            try:
                rendered.append(self._cross_mod_render(e, info))
            except Exception as exc:
                # 单条渲染失败（如找不到目标国宿主）不应让整包写失败/让移除回滚
                failed.append({"id": str(e.get("id") or ""), "error": str(exc)[:200]})
        if failed:
            self._cross_mod_last_failed = failed
            note("跨国副本：%d 条渲染失败，已跳过：%s"
                 % (len(failed), "; ".join(x["id"] for x in failed[:5])))
        # 写盘前最后一道闸：飞机/直升机条目必须带 nativeFile（见 _cross_mod_render 里的说明）。
        # 天然缺失说明母体 blk 取不到，宁可不写也不要写出「整包加载失败」的 vehicles.json。
        if info.get("schema") == "new":
            cat = _load_catalog()
            for ent in rendered:
                base_entry = cat.get(str(ent.get("base") or "").lower()) or {}
                if str(base_entry.get("shopGroup") or "") in ("aviation", "helicopters") \
                        and not ent.get("nativeFile"):
                    raise ValueError("飞机/直升机副本缺少 nativeFile（会让游戏整包加载失败）：%s"
                                     % ent.get("id"))
        d = self._cross_mod_dir()
        d.mkdir(parents=True, exist_ok=True)
        new = info.get("schema") == "new"
        # 0.9.5+ 白名单没有 country/gold/shopAnchor：混进去会让 mod_loader 直接报
        # 「未知载具字段」→ **整个 wt_cross_nation 包加载失败**（实测 2026-12-06 的
        # mod_wt_cross_nation_j_35_china 就是这么把整包弄挂的）。写盘前强校验：
        dropped_bad = []
        kept = []
        legacy_keys = ("shopAnchor",)   # country/gold 已由 allowed 白名单过滤，不能一律删
        for ent in rendered:
            if not isinstance(ent, dict):
                continue
            if new:
                for k in legacy_keys:
                    ent.pop(k, None)
            # nativeFile 存在性：两版都校验（0.9.5 的 mod_loader 同样会因为
            # nativeFile 指向的文件不存在而整包加载失败）。
            native = str(ent.get("nativeFile") or "")
            if native and not (d / native).is_file():
                dropped_bad.append((ent.get("id"), "nativeFile 不存在：" + native))
                continue
            kept.append(ent)
        rendered = kept
        if dropped_bad:
            note("跨国复制：丢弃 %d 个无效条目（否则整包加载失败）：%s"
                 % (len(dropped_bad), dropped_bad[:6]))
        self._cross_mod_save_dropped = dropped_bad
        mod_json = {
            "apiVersion": 1,
            "id": self.CROSS_MOD_ID,
            "name": "跨国复制（高级载具）",
            "version": "1.2.0",
            "description": ("把载具克隆到目标国科技树：base=目标国同型现役车（国家/等级/经济/图标），"
                            "nativeFile=母体单位 blk（原车模型/武器），rank/battleRating 显式，"
                            "economySource 抄同国同等级研发车经济，techTreeFolderWith 进同折叠组。"
                            "0.9.5+ 新 schema；0.9.5 请用 vehicles.095.json 覆盖 vehicles.json"
                            "（见 README.md）。" if new else
                            "把载具复制到目标国家的高级载具栏，金币购买，等级/面板沿用母体。"
                            "0.9.5 旧 schema；0.9.5+ 请删除 country/gold 或改用工具自动改写。"),
            "defaultEnabled": True,
            "vehicles": "vehicles.json",
        }
        (d / "mod.json").write_text(
            json.dumps(mod_json, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (d / "vehicles.json").write_text(
            json.dumps(rendered, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        legacy_note = ""
        try:                                   # 0.9.5 回退副本（从**已渲染**的条目转，路径/母体才一致）
            legacy = [self._cross_mod_render(e, {"schema": "old",
                                                 "fields": list(self.MOD_FIELDS_095)})
                      for e in rendered]
            (d / "vehicles.095.json").write_text(
                json.dumps(legacy, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        except Exception as exc:
            legacy_note = "；vehicles.095.json 生成失败：%s" % str(exc)[:120]
        note("跨国复制：mod_loader 探测 = %s，按%s写入 %d 条（%s）%s"
             % (info["version"], "0.9.5+ 新格式" if new else "0.9.5 旧格式", len(rendered),
                info["note"], legacy_note))
        if new:
            try:
                info["aliasMigrate"] = self._cross_mod_alias_migrate()
            except Exception as exc:
                info["aliasMigrate"] = {"error": repr(exc)}
            try:
                info["charSync"] = self._cross_mod_sync_char(rendered)
            except Exception as exc:
                info["charSync"] = {"ok": False, "error": repr(exc)}
            if not info["charSync"].get("ok", True):
                note("跨国复制：char 克隆同步失败（挂载可能继承宿主）：%s"
                     % str(info["charSync"].get("error"))[:200])
        # ---- fix266：cross ↔ 存档对账 ----
        _ids = [str(e.get("id")) for e in rendered if isinstance(e, dict) and e.get("id")]
        if not new:
            # 0.9.5 旧 schema（无 mod_loader）：游戏从 unit-catalog/shop 找车 → 必须写 catalog 别名
            _ca = {}
            for e in rendered:
                try:
                    _ca[str(e.get("id"))] = _write_catalog_copy(
                        str(e.get("base") or ""), str(e.get("id") or ""),
                        str(e.get("country") or ""), e.get("rank"))
                except Exception as exc:
                    _ca[str(e.get("id"))] = {"error": str(exc)[:120]}
            info["catalogAlias"] = _ca
        # 新 schema **不能**写 unit-catalog：mod_loader.install 对 name in catalog 直接抛
        # 「生成的模组载具注册表无效」→ 整包加载失败；catalog 由 vehicles.json 在启动时装入。
        try:
            _po = self._profile_ensure_owned(_ids)
            info["profileOwned"] = _po
            if isinstance(_po, dict) and _po.get("gameRunning"):
                note("跨国复制：游戏正在运行 → 跳过存档 owned 同步；退出游戏后重新保存/修复即可")
        except Exception as exc:
            info["profileOwned"] = {"ok": False, "error": repr(exc)}
        return info

    def _cross_mod_mark(self, ids, reason=""):
        """记下「Mod 目录改了哪些副本、还没被游戏重建消费」。失败不影响主流程。"""
        try:
            path = self._cross_mod_pending_path()
            path.parent.mkdir(parents=True, exist_ok=True)
            old = {}
            try:
                old = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                old = {}
            acc = set(str(x) for x in (old.get("ids") or []))
            acc.update(str(x) for x in (ids or []) if x)
            path.write_text(json.dumps({"at": time.time(), "ids": sorted(acc),
                                        "reason": str(reason or "")},
                                       ensure_ascii=False, indent=1), encoding="utf-8")
        except Exception as exc:
            note("跨国复制：写 Mod 待生效标记失败：%r" % (exc,))

    def _cross_mod_vid(self, base, country):
        name = "mod_%s_%s_%s" % (self.CROSS_MOD_ID, base, country.replace("country_", ""))
        return name.lower()[:48].rstrip("_")

    def _cross_mod_dup_vid(self, base, country, seq):
        """「复制载具」用的唯一 id：seq<=0 用基础 id，否则末尾追加 _1/_2…；
        拼接后总长不超过 48（超了截短 base 部分，国家/序号后缀保持完整）。"""
        if int(seq) <= 0:
            return self._cross_mod_vid(base, country)
        prefix = "mod_%s_" % self.CROSS_MOD_ID                 # 固定前缀（20 字符）
        cc = str(country).replace("country_", "")
        fixed = "_%s_%d" % (cc, int(seq))                      # 国家 + 序号，必须完整
        b = str(base).lower()[:max(1, 48 - len(prefix) - len(fixed))].rstrip("_")
        vid = (prefix + b + fixed).lower()
        while len(vid) > 48 and len(b) > 1:                    # 兜底再砍 base
            b = b[:-1]
            vid = (prefix + b + fixed).lower()
        return vid

    # ---- fix302：跨国/复制车 UI 图（资料卡大图/小图标/HUD 图标）随建随拷
    def _cross_mod_sync_ui(self, unit_ids):
        """给刚写入 Mod/wt_cross_nation 的副本补三张 loose UI 图（从母体拷；幂等）。

        fix366：原来只调 sync_mod_ui_images(unit_ids=ids) —— 它读的是 work/mod-runtime/registry.json，
        刚 add 出来的副本还不在 registry 里（要等游戏启动 / mod_loader.prepare 才写）→ want 过滤后
        units=0 → 一张图都不拷（玩家反馈：跨国 3485 改 编组/列表没有坦克小图）。
        现在再对每个 id 从 vehicles.json 取母体(src) 直接 copy_unit_ui_images。
        """
        try:
            from ...kinds.modui import sync_mod_ui_images, copy_unit_ui_images
            ids = [str(x) for x in (unit_ids or []) if x]
            try:
                out = sync_mod_ui_images(self, unit_ids=ids)
            except Exception as _e0:
                out = {"ok": True, "copied": [], "skipped": [], "warnings": ["registry 补齐失败：%r" % (_e0,)]}
            for k in ("copied", "skipped", "warnings"):
                if not isinstance(out.get(k), list):
                    out[k] = []
            ents = {}
            try:
                for e in (self._cross_mod_load() or []):
                    if isinstance(e, dict) and e.get("id"):
                        ents[str(e["id"]).lower()] = e
            except Exception:
                ents = {}
            for uid in ids:
                ent = ents.get(uid.lower())
                if not ent:
                    continue
                try:
                    spec = self._cross_mod_spec(ent)
                    src = str(spec.get("src") or ent.get("base") or "").strip()
                    if not src:
                        continue
                    rep = copy_unit_ui_images(uid, src)
                    out["copied"].extend(rep.get("copied") or [])
                    out["skipped"].extend(rep.get("skipped") or [])
                    out["warnings"].extend(rep.get("warnings") or [])
                except Exception as exc:
                    out["warnings"].append("%s UI 图拷贝失败：%r" % (uid, exc))
            out["copiedCount"] = len(out.get("copied") or [])
            return out
        except Exception as exc:
            note("跨国车 UI 图补齐失败（不影响复制）：%r" % (exc,))
            return {"ok": False, "error": repr(exc)[:160]}

    def _cross_mod_remove_ui(self, unit_ids):
        """移除副本时清掉它的 loose UI 图（先备份）。"""
        try:
            from ...kinds.modui import remove_unit_ui_images
            out = []
            for uid in (unit_ids or []):
                out.extend(remove_unit_ui_images(str(uid)))
            return out
        except Exception as exc:
            note("跨国车 UI 图清理失败（不影响移除）：%r" % (exc,))
            return []

