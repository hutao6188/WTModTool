# -*- coding: utf-8 -*-
"""Store 方法 mixin：effects 域（50 个方法）。

只搬方法、不搬状态（ARCH-CONTRACT §3）：实例字段 / 类常量 / __init__ 留在 server.py 的
class Store。方法体里的 `self` 原样保留（含 staticmethod/classmethod 装饰器），
跨 mixin 调用走 MRO。

由 tools/split_backend.py 生成（阶段 C），勿手改。重新生成：
    python tools/split_backend.py --phase C --domain effects
"""
from ..core import (
    CATALOG_FILE, COUNTRY_CN, EXP_CLASS_CN, N, Name, PROGRAM_DIR, Path, REAL_COUNTRIES, W,
    _cache_drop, _catalog_invalidate, _catalog_original, _common_prefix_len, _load_catalog,
    _write_bytes_atomic, copy, json, note, os, re, ship_classify, shutil, time,
    wpcost_weapon_key,
)


class EffectsMixin:
    """effects 域方法（机械搬运，语义未改）。"""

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
        rendered = [self._cross_mod_render(e, info) for e in entries if isinstance(e, dict)]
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
        legacy_keys = ("country", "gold", "shopAnchor")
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
                "countryCn": COUNTRY_CN.get(country, ""),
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
        files = self._cross_mod_prune_files(keep)        # ②
        legacy = None
        try:                                             # ③
            if self._cross_find(vid):
                legacy = self._apply_one("cross_nation_remove", {"id": vid})
        except Exception as e:
            legacy = {"error": str(e)[:160]}
        rows = self._cross_mod_purge_rows(vid)           # ④
        note("跨国复制：移除 %s（剩余 %d 条；删 blk %s）"
             % (vid, len(keep), ", ".join(files) if files else "无"))
        return {"ok": True, "existed": True, "removed": vid, "count": len(keep),
                "displayName": str(target.get("displayName") or vid),
                "files": files, "legacy": legacy,
                "wpcost": rows["wpcost"], "shop": rows["shop"], "catalog": rows["catalog"],
                "needsInstall": bool(rows["needsInstall"]),
                "note": ("已从 Mod/wt_cross_nation/vehicles.json 删除，"
                         + ("并清理 %d 个生成的 blk 文件；" % len(files) if files else "没有需要清理的 blk；")
                         + ("发现遗留 wpcost/shop 行，已加入待安装改动，请点「保存并安装」。"
                            if rows["needsInstall"] else "重启游戏后生效。"))}

    def _mod_tree_fold(self):
        """读 Mod/*/vehicles.json，返回 {锚点(lower): [{id, rank}]} —— 把 Mod 载具按
        techTreeFolderWith / techTreeBeside / previousUnit 折进锚点车的折叠组。

        只读、只返回清单；真正挂 children 由 _build_techtree() 在内存 raw 上做（不写 char）。
        """
        fold = {}
        mods_dir = W.GAME / "Mod"
        if not mods_dir.is_dir():
            return fold
        for mdir in mods_dir.iterdir():
            vj = mdir / "vehicles.json"
            if not vj.is_file():
                continue
            try:
                data = json.loads(vj.read_text(encoding="utf-8-sig"))
            except Exception:
                continue
            if not isinstance(data, list):
                continue
            for it in data:
                if not isinstance(it, dict):
                    continue
                vid = it.get("id")
                anchor = (it.get("techTreeFolderWith") or it.get("techTreeBeside")
                          or it.get("previousUnit"))
                if not vid or not anchor:
                    continue
                try:
                    rank = int(it.get("rank") or 1)
                except (TypeError, ValueError):
                    rank = 1
                fold.setdefault(str(anchor).lower(), []).append(
                    {"id": str(vid), "rank": rank})
        return fold

    def _annotate_mod_mount_states(self, view):
        """给弹药目录里的「自制武器」条目补 mounted/mountState。

        目录整份落盘缓存（cache/ammo_catalog.json），旧缓存里没有这两个字段；而且挂载状态
        会随 wpcost 变化，所以每次从这里返回前都按当前挂载账本重新标注一遍（幂等）。
        """
        try:
            self._mod_weapon_mounts()
            known = self._mod_weapon_set()
        except Exception:
            return view

        def fix(it):
            if not isinstance(it, dict) or it.get("category") != "mod":
                return
            rel = str(it.get("blk") or "").lower()
            try:
                n = int(self._mod_mount_count_for(rel) or 0)
            except Exception:
                n = 0
            # 只标真正的自制武器 / 它们的挂载副本；原厂 *_user_cannon 之类不标
            if rel in known or n > 0:
                it["mounted"] = n
                it["mountState"] = (f"已挂载 {n} 个挂点" if n > 0
                                    else "未挂载（游戏内不可见）")

        def walk(g):
            if not isinstance(g, dict):
                return
            for c in (g.get("countries") or []):
                for it in (c.get("items") or []):
                    fix(it)
            for s in (g.get("subs") or []):
                walk(s)

        for g in (view.get("groups") or []):
            walk(g)
        return view

    def _mod_weapon_set(self):
        """玩家自制武器的工具侧清单（只用于网页分类，不写进任何游戏文件）。"""
        if getattr(self, "_mod_weapons", None) is None:
            try:
                p = PROGRAM_DIR / "_custom_weapons.json"
                raw = json.loads(p.read_text(encoding="utf-8"))
                self._mod_weapons = {
                    (str(x.get("rel")) if isinstance(x, dict) else str(x)).lower()
                    for x in raw
                }
            except Exception:
                self._mod_weapons = set()
        return self._mod_weapons

    def _mod_weapon_recipes(self):
        if not hasattr(self, "_mod_recipes"):
            try:
                p = PROGRAM_DIR / "_custom_weapons.json"
                raw = json.loads(p.read_text(encoding="utf-8"))
                self._mod_recipes = {r["rel"]: r for r in raw if isinstance(r, dict) and r.get("rel")}
            except Exception:
                self._mod_recipes = {}
        return self._mod_recipes

    def _mod_weapon_mounts(self):
        """自制武器 → 游戏内已挂载的挂点数（按 char/wpcost 挂载账本统计）。

        为什么需要它：`custom_weapon` 只把武器文件写进 aces 容器，**不写 wpcost**；
        游戏的挂载/弹药列表由 wpcost 驱动，所以「只生成不挂载」= 游戏里看不到。
        只有走挂载页「＋弹药」/ 自制武器对话框选挂点（`hardpoint_add_ammo`）才会在
        wpcost 里登记（挂载时还会先复制成 `<id>_mount` / `<id>_user…` 再登记）。

        统计口径（两个都算，避免漏）：
          * 弹药账目：新格式 custom_presets/slot[i]/<预设>/{ammoKey: 数量}、
            旧格式整机预设 sum_weapons/{ammoKey: 数量}；ammoKey 按 `_mount/_user/N…`
            后缀归到母体；
          * 旧格式整机预设**行名**：本工具新建的挂载预设行名默认就是 `<母体id>_user`
            或 `<id>_mount`（且这些行通常没有 sum_weapons），按行名前缀归到母体，每个行算 1 个挂点。
        返回 {武器 rel(小写): 挂点数}；0 = 未挂载（游戏内不可见）。
        """
        if getattr(self, "_mod_mounts", None) is not None:
            return self._mod_mounts
        recipes = self._mod_weapon_recipes()
        bases = {}      # wpcost 基键(小写) → 自制武器 rel(小写)
        ids = {}        # 自制武器 id(stem, 小写) → rel(小写)
        for rel in list(recipes.keys()):
            rel_l = rel.lower()
            stem = rel_l.rsplit("/", 1)[-1]
            if stem.endswith(".blk"):
                stem = stem[:-4]
            ids[stem] = rel_l
            try:
                b = wpcost_weapon_key(rel)
            except Exception:
                b = ""
            if b:
                bases[b.lower()] = rel_l

        def tail_ok(tail):
            return tail.startswith("_") or tail.isdigit()

        def owner_key(key):
            """wpcost 弹药键 → 母体自制武器（派生键 = 基键 + _mount/_user/N…）。"""
            k = str(key).lower()
            if not k:
                return None
            if k in bases:
                return bases[k]
            best, best_len = None, -1
            for b, arel in bases.items():
                if not k.startswith(b) or len(b) <= best_len:
                    continue
                if tail_ok(k[len(b):]):
                    best, best_len = arel, len(b)
            return best

        def owner_name(name):
            """旧格式整机预设行名 → 母体自制武器（行名 = <母体id>_user / <id>_mount …）。"""
            n = str(name).lower()
            if not n:
                return None
            if n in ids:
                return ids[n]
            best, best_len = None, -1
            for sid, arel in ids.items():
                if not n.startswith(sid) or len(sid) <= best_len:
                    continue
                if tail_ok(n[len(sid):]):
                    best, best_len = arel, len(sid)
            return best

        counts = {rel: 0 for rel in bases.values()}
        by_rel = {}          # 弹药键对应的武器文件（含派生副本）→ 挂点数，供弹药库条目上标状态
        try:
            wc = self.char.load(W.WPC)
        except Exception:
            self._mod_mounts = counts
            self._mod_mounts_by_rel = by_rel
            return counts

        def note_key(ak):
            """ammoKey → 武器文件 rel，记到 by_rel（副本卡片也要能显示「已挂载 N 个挂点」）。"""
            try:
                d, _sep, f = str(ak).lower().partition("_")
            except Exception:
                return ""
            if not d or not f:
                return ""
            wrel = "gamedata/weapons/%s/%s.blk" % (d, f)
            return wrel

        for unit in wc.keys():
            u = W.first(wc, unit)
            ws2 = W.first(u, "weapons") if isinstance(u, dict) else None
            if not isinstance(ws2, dict):
                continue
            cp = W.first(ws2, "custom_presets")      # 新格式：挂点预设 → ammoKey: 数量
            if isinstance(cp, dict):
                for slot in W.all_of(cp, "slot"):
                    if not isinstance(slot, dict):
                        continue
                    for pname in slot.keys():
                        if str(pname) == "index":
                            continue
                        sub = W.first(slot, pname)
                        if not isinstance(sub, dict):
                            continue
                        for ak in sub.keys():
                            arel = owner_key(ak)
                            if not arel:
                                continue
                            _c = int(W.num_plain(W.gv(sub, ak)) or 1)
                            counts[arel] += _c
                            _wrel = note_key(ak)
                            if _wrel:
                                by_rel[_wrel] = by_rel.get(_wrel, 0) + _c
            rows = [k for k in ws2.keys()]
            for k in rows:                           # 旧格式整机预设行
                e = W.first(ws2, k)
                if not isinstance(e, dict) or bool(W.gv(e, "isWeaponForCustomSlot")):
                    continue
                sw = W.first(e, "sum_weapons")
                matched = False
                if isinstance(sw, dict):
                    for ak in sw.keys():
                        arel = owner_key(ak)
                        if not arel:
                            continue
                        matched = True
                        _c = int(W.num_plain(W.gv(sw, ak)) or 1)
                        counts[arel] += _c
                        _wrel = note_key(ak)
                        if _wrel:
                            by_rel[_wrel] = by_rel.get(_wrel, 0) + _c
                if matched:
                    continue
                # 没有 sum_weapons（bf-109z/B-29 这类）→ 按行名归到母体，一行 = 一个挂点
                arel_n = owner_name(k)
                if arel_n:
                    counts[arel_n] += 1
        self._mod_mounts = counts
        self._mod_mounts_by_rel = by_rel
        return counts

    def _mod_mount_count_for(self, rel):
        """某武器文件（含挂载副本 `<id>_mount/_user…`）在游戏里已挂载的挂点数。"""
        rel_l = str(rel or "").lower()
        try:
            self._mod_weapon_mounts()
        except Exception:
            return 0
        by_rel = getattr(self, "_mod_mounts_by_rel", None) or {}
        if rel_l in by_rel:
            return int(by_rel.get(rel_l) or 0)
        counts = getattr(self, "_mod_mounts", None) or {}
        stem = rel_l.rsplit("/", 1)[-1]
        if stem.endswith(".blk"):
            stem = stem[:-4]
        best, best_len = 0, -1
        for base_rel, cnt in counts.items():
            b = base_rel.rsplit("/", 1)[-1]
            if b.endswith(".blk"):
                b = b[:-4]
            if stem == b:
                return int(cnt or 0)
            if stem.startswith(b) and len(b) > best_len:
                tail = stem[len(b):]
                if tail.startswith("_") or tail.isdigit():
                    best, best_len = int(cnt or 0), len(b)
        return int(best or 0)

    def slope_effect(self):
        """游戏 gamedata/damage_model/slope_effect.blk → JSON（只读）。

        {presets:{<preset>:[{x:<caliberToArmor>, points:[[表角, 厚度倍率M], …]}]}}
        表角是相对装甲表面的角度（0°=掠射、90°=垂直）；着角 = 90° − 表角。
        """
        if getattr(self, "_slope_eff", None) is not None:
            return self._slope_eff
        with self.lock:
            if getattr(self, "_slope_eff", None) is not None:
                return self._slope_eff
            rel = self.aces.resolve("gamedata/damage_model/slope_effect.blk")
            if not rel:
                self._slope_eff = {"ok": False, "presets": {}, "error": "归档里没有 slope_effect.blk"}
                return self._slope_eff
            tree = self.aces.load(rel)
            presets = {}
            for pname in tree.keys():
                sec = W.first(tree, str(pname))
                if not isinstance(sec, dict):
                    continue
                groups = []
                for gname in sec.keys():
                    g = W.first(sec, str(gname))
                    if not isinstance(g, dict):
                        continue
                    x = W.num_plain(W.gv(g, "caliberToArmor"))
                    pts = []
                    for k in g.keys():
                        if not str(k).startswith("slopeEffect"):
                            continue
                        pair = W.first(g, str(k))
                        try:
                            ang = float(pair[0])
                            m = float(pair[1])
                        except Exception:
                            continue
                        pts.append([ang, m])
                    if x is not None and pts:
                        groups.append({"x": float(x), "points": sorted(pts)})
                if groups:
                    presets[str(pname)] = sorted(groups, key=lambda z: z["x"])
            self._slope_eff = {"ok": True, "presets": presets}
            return self._slope_eff

    def _unit_effective_sensors(self, unit, ut):
        """按 effects 覆写解析「生效的 sensors/sensor/blk」；返回 (树副本, 重指向清单)。"""
        import copy as _copy
        changes = []
        tree = _copy.deepcopy(ut)
        sens = W.first(tree, "sensors")
        if not isinstance(sens, dict):
            return tree, changes
        for sn in W.all_of(sens, "sensor"):
            if not isinstance(sn, dict):
                continue
            b = str(W.gvt(sn, "blk") or "")
            if not b:
                continue
            eff = b
            for o in self.overrides_of(ut, unit, "sensors/sensor{blk=%s}/blk" % b):
                if o["enabled"] and isinstance(o["value"], str):
                    eff = o["value"]
            if eff and eff != b:
                W.set_str(sn, "blk", eff)
                changes.append({"from": b, "to": eff})
        return tree, changes

    def _tool_mods_of_unit(self, unit):
        """该车所有"改装件 id"：unit blk 的 modifications 键 ∪ char wpcost 的 modifications 键。"""
        out = set()
        try:
            rel, t = self._unit_tree(unit)
            m = W.first(t, "modifications")
            if isinstance(m, dict):
                out.update(str(k) for k in m.keys())
        except Exception:
            pass
        try:
            wc = self.char.load(W.WPC)
            wm = W.first(W.first(wc, self.wpcost_key(unit)), "modifications")
            if isinstance(wm, dict):
                out.update(str(k) for k in wm.keys())
        except Exception:
            pass
        return sorted(out)

    @staticmethod
    def _mod_num(node, key, dft=0):
        v = W.num_plain(W.gv(node, key)) if isinstance(node, dict) else None
        return v if isinstance(v, (int, float)) else dft

    def _iter_bullet_overrides(self, tree):
        """遍历 unit blk 的 modifications/*/effects/commonWeapons/Weapon[*]，产出 (mod, Weapon 节点)。

        实测（虎王 H）：`modifications/tank_smoke_screen_system_mod/effects/commonWeapons/Weapon[gunner0]`
        里是一份完整 Weapon 拷贝（bullets=70）；改装件启用后游戏会应用它 → 覆盖顶层 bullets。
        """
        mods = W.first(tree, "modifications")
        if not isinstance(mods, dict):
            return
        for mk in mods.keys():
            m = W.first(mods, str(mk))
            eff = W.first(m, "effects") if isinstance(m, dict) else None
            cw = W.first(eff, "commonWeapons") if isinstance(eff, dict) else None
            if not isinstance(cw, dict):
                continue
            for w in W.all_of(cw, "Weapon"):
                if isinstance(w, dict) and W.gv(w, "bullets") is not None:
                    yield str(mk), w

    def _bullet_override_info(self, tree):
        """[{mod, trigger, blk, bullets}]：改装件 effects 里对携弹量的覆写清单。"""
        rows = []
        for mod, w in self._iter_bullet_overrides(tree):
            rows.append({"mod": mod, "trigger": str(W.gvt(w, "trigger") or ""),
                         "blk": str(W.gvt(w, "blk") or ""),
                         "bullets": W.gv(w, "bullets")})
        return rows

    def _effects_entries(self, tree):
        """把 modifications/*/effects 展平成覆写条目：[{mod, path, node, field, kind}]。

        路径例：commonWeapons/Weapon{blk=...}/shotFreq、sensors/sensor{blk=...}/blk、
                nightVision/gunnerThermal/resolution、rangefinderMounted。
        """
        out = []
        mods = W.first(tree, "modifications")
        if not isinstance(mods, dict):
            return out

        def walk(mod, node, prefix):
            if not isinstance(node, dict):
                return
            for k in node.keys():
                name = str(k)
                path = prefix + "/" + name if prefix else name
                cands = W.all_of(node, name)
                dicts = [c for c in cands if isinstance(c, dict)]
                if dicts:
                    # 一条或多条同名 section（Weapon×N / sensor×N / 普通子块）
                    sels = self._EFFECT_SECTION_SEL.get(name, ())
                    multi = len(dicts) > 1 or bool(sels)
                    for i, item in enumerate(dicts):
                        if not multi:
                            walk(mod, item, path)
                            continue
                        sel = []
                        for sk in sels:
                            sv = W.gvt(item, sk)
                            if sv:
                                sel.append("%s=%s" % (sk, sv))
                        sub = path + ("{%s}" % ",".join(sel) if sel else "[%d]" % i)
                        walk(mod, item, sub)
                else:
                    out.append({"mod": mod, "path": path, "node": node,
                                "field": name, "value": W.gv(node, name)})

        for mk in mods.keys():
            m = W.first(mods, str(mk))
            eff = W.first(m, "effects") if isinstance(m, dict) else None
            if isinstance(eff, dict):
                walk(str(mk), eff, "")
        return out

    def write_with_effects(self, tree, path, value, drop=False, only_mods=None, must=True):
        """写载具 blk 顶层字段，并同步/删除 effects 里同路径的覆写。

        path 支持选择器：commonWeapons/Weapon{blk=...}/shotFreq、sensors/sensor{blk=...}/blk。
        返回写入明细列表。
        """
        segs = self._path_segments(path)
        out = []
        top_hits = self._walk_targets(tree, segs)
        if not top_hits and must:
            raise KeyError("写 %s 失败：载具 blk 里找不到该字段（字段名/选择器不匹配，"
                           "拒绝静默只写炮文件）" % path)
        for parent, field in top_hits:
            if drop:
                parent.pop(Name.of(field), None)
                out.append("top/%s=删除" % path)
            else:
                self._set_field(parent, field, value)
                out.append("top/%s=%r" % (path, value))
        for e in self._effects_entries(tree):
            if only_mods is not None and e["mod"] not in only_mods:
                continue
            if not self._entry_matches(e["path"], segs):
                continue
            if drop:
                if e["field"] in [str(k) for k in e["node"].keys()]:
                    e["node"].pop(Name.of(e["field"]), None)
                    out.append("effects/%s/%s=删除" % (e["mod"], e["path"]))
            else:
                self._set_field(e["node"], e["field"], value)
                out.append("effects/%s/%s=%r" % (e["mod"], e["path"], value))
        return out

    def effective(self, tree, unit, path):
        """生效值：顶层值 → 依次套用已启用改装件 effects 覆写后的结果。"""
        segs = self._path_segments(path)
        val = None
        for parent, field in self._walk_targets(tree, segs):
            val = W.gv(parent, field)
            break
        for o in self.overrides_of(tree, unit, path):
            if o["enabled"]:
                val = o["value"]
        return val

    def overrides_of(self, tree, unit, path):
        """该路径上的 effects 覆写清单：[{mod, value, enabled}]。"""
        segs = self._path_segments(path)
        enabled = self._enabled_mods_of(unit) if unit else None
        out = []
        for e in self._effects_entries(tree):
            if not self._entry_matches(e["path"], segs):
                continue
            out.append({"mod": e["mod"], "value": W.num_plain(e["value"]),
                        "enabled": (enabled is None or e["mod"] in enabled)})
        return out

    def _weapon_effect_values(self, tree, unit, wpn):
        """读侧：炮的「生效值」（顶层值套已启用 effects 覆写后）。"""
        if not isinstance(wpn, dict):
            return {}
        blk = str(W.gvt(wpn, "blk") or "")
        out = {}
        for f in ("speedYaw", "speedPitch", "bullets", "shotFreq", "fireConeAngle",
                  "accuracyGnd", "accuracyAir", "errTargetting"):
            try:
                out[f] = self.effective(tree, unit, "commonWeapons/Weapon{blk=%s}/%s" % (blk, f))
            except Exception:
                out[f] = None
        return out

    def _weapon_effect_overrides(self, tree, unit, wpn):
        """读侧：炮的 effects 覆写来源（按字段）。"""
        if not isinstance(wpn, dict):
            return {}
        blk = str(W.gvt(wpn, "blk") or "")
        out = {}
        for f in ("speedYaw", "speedPitch", "bullets", "shotFreq", "fireConeAngle",
                  "accuracyGnd", "accuracyAir", "errTargetting"):
            try:
                ov = self.overrides_of(tree, unit, "commonWeapons/Weapon{blk=%s}/%s" % (blk, f))
            except Exception:
                ov = []
            if ov:
                out[f] = ov
        return out

    def _enabled_mods_of(self, unit):
        """存档 profile 里该车已启用（enabled）的改装件集合；读不到返回 None。"""
        def _from_profile(prof):
            if not isinstance(prof, dict):
                return None
            mods = prof.get("modifications") or {}
            ent = None
            for k in mods.keys():
                if str(k).lower() == str(unit).lower():
                    ent = mods[k]
                    break
            if not isinstance(ent, dict):
                return set()
            return {str(x) for x in (ent.get("enabled") or [])}

        save = None
        try:
            save = self._game_save_dir()
        except Exception:
            save = None
        # ① 优先 sqlite 权威数据（带 mtime/size 缓存）
        try:
            if save is not None:
                db = save / "profile.sqlite3"
                if db.is_file():
                    st = db.stat()
                    ck = getattr(self, "_enabled_mods_cache", None)
                    if ck and ck.get("path") == str(db) and ck.get("mtime") == st.st_mtime \
                            and ck.get("size") == st.st_size:
                        prof = ck["prof"]
                    else:
                        import sqlite3
                        conn = sqlite3.connect(str(db))
                        try:
                            row = conn.execute("SELECT value FROM profile WHERE id=1").fetchone()
                        finally:
                            conn.close()
                        prof = json.loads(row[0]) if row else {}
                        self._enabled_mods_cache = {"path": str(db), "mtime": st.st_mtime,
                                                    "size": st.st_size, "prof": prof}
                    got = _from_profile(prof)
                    if got is not None:
                        return got
        except Exception:
            pass
        # ② 回退 profile.json 快照（sqlite 被游戏占用/权限不可读时）
        try:
            if save is not None:
                jp = save / "profile.json"
                if jp.is_file():
                    doc = json.loads(jp.read_bytes().decode("utf-8-sig"))
                    return _from_profile(doc.get("profile") or doc)
        except Exception:
            pass
        return None

    def _mod_enabled_now(self, mod_id):
        try:
            data = json.loads(self._mod_config_path().read_text(encoding="utf-8-sig"))
            return bool(((data.get("enabled") or {}) if isinstance(data, dict) else {}).get(mod_id))
        except Exception:
            return False

    def _set_mod_enabled(self, mod_id, on):
        """改 Mod/config.json 的 enabled（保留其它模组与格式无关字段）。"""
        path = self._mod_config_path()
        bak = path.with_name(path.name + ".bak-" + self.NOLOADOUTBR_BAK)
        if path.is_file() and not bak.exists():
            shutil.copy2(path, bak)          # 首次开关前留一份原样备份，关回时能原样还原格式
        data = {}
        if path.is_file():
            try:
                data = json.loads(path.read_text(encoding="utf-8-sig"))
            except Exception:
                data = {}
        if not isinstance(data, dict):
            data = {}
        enabled = data.get("enabled")
        if not isinstance(enabled, dict):
            enabled = {}
        data["enabled"] = enabled
        data.setdefault("apiVersion", 1)
        if on:
            enabled[mod_id] = True
        else:
            enabled.pop(mod_id, None)
        if not on and bak.is_file():         # 关回后与原始内容等价 → 直接还原原始字节（保住原格式）
            try:
                if json.loads(bak.read_text(encoding="utf-8-sig")) == data:
                    _write_bytes_atomic(path, bak.read_bytes())
                    return data
            except Exception:
                pass
        _write_bytes_atomic(path, (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        return data
