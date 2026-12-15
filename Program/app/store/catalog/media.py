# -*- coding: utf-8 -*-
"""app/store/catalog/media.py —— R3b 机械拆分（方法体逐字符未改）。"""

from ...core import (
    AMMO_USER_RE, BC, BOMB_FLAG_CN, BOMB_FLAG_ORDER, CACHE_VER, COUNTRY_ORDER, ITEM_VER,
    LO_LIMITS, MEMBER_VER, N, Name, ROOT, SHOP_GROUP_ORDER, SYNC, TOOL_DIR, W, _archive_fp,
    _archive_readable, _bomb_category, _bomb_class, _cache_load, _cache_load_any, _cache_save,
    _disambiguate_unit_names, _gun_shell_records, _is_edited, _is_new_unit, _load_catalog,
    _parse_guns_parallel, _stat_sig, _unittag_country, _variants_sig, ammo_country,
    check_game_running, country_of, hashlib, is_junk_unit, is_placeholder_unit, json, note, os,
    re, ship_classify, time,
)


class MediaMixin:
    """R3b 子 mixin（方法为空壳，行为由 Store 的 MRO 决定）。"""

    def icon_bytes(self, name):
        """按 iconType/图标名取 gameuiskin 里的图标字节 → (bytes, mime) 或 None。

        武器图标是 AVIF（gameuiskin/<name>.avif），载具/通用图标是 SVG。惰性打开 atlases 容器。
        **取不到时返回 None**，由路由层换成统一占位图（用户要求：取不到的别留空白）。
        """
        name = (name or "").strip()
        if not name:
            return None
        for n in self._icon_name_candidates(name):
            got = self._icon_exact(n)
            if got is not None:
                return got
        return None

    def _icon_exact(self, name):
        """精确名取图（带 memo）。"""
        memo = self.__dict__.setdefault("_icon_memo", {})
        if name in memo:
            return memo[name]
        try:
            self.atlases.open()
        except Exception:
            return None
        for ext, mime in ((".avif", "image/avif"), (".svg", "image/svg+xml"),
                          (".png", "image/png"), (".jpg", "image/jpeg")):
            rel = f"gameuiskin/{name}{ext}"
            try:
                from pathlib import Path as _P
                _lp = _P(W.GAME) / "client" / "ui" / rel
                if _lp.is_file():
                    return (_lp.read_bytes(), mime)      # fix299：loose 优先
            except Exception:
                pass
            try:
                if self.atlases.resolve(rel):
                    got = (self.atlases.raw(rel), mime)
                    memo[name] = got
                    if len(memo) > 3000:
                        memo.clear()
                    return got
            except Exception:
                continue
        return None

    @staticmethod
    def _icon_name_candidates(name):
        """图标名候选序列：原样 → 去 gameuiskin/ 前缀与扩展名 → <name>_ico。

        游戏里同一个东西常有两种写法（`ap_tank` 与 `ap_tank.avif`、单位 id 与 `<id>_ico`），
        统一在这里归一，调用方只传原始名即可。
        """
        raw = str(name or "").strip().replace("\\", "/")
        if raw.lower().startswith("gameuiskin/"):
            raw = raw[len("gameuiskin/"):]
        out = [raw]
        for ext in (".avif", ".svg", ".png", ".jpg"):
            if raw.lower().endswith(ext):
                raw = raw[:-len(ext)]
                break
        if raw != out[0]:
            out.append(raw)
        if not raw.lower().endswith("_ico"):
            out.append(raw + "_ico")
        seen, uniq = set(), []
        for n in out:
            if n and n.lower() not in seen:
                seen.add(n.lower())
                uniq.append(n)
        return uniq

    def icon_category_icon(self, category, rack_category=""):
        """按武器类别（+挂架类型）给一个**图集里真实存在**的通用图标名。"""
        if rack_category:
            hit = self.ICON_BY_RACK_CATEGORY.get(str(rack_category or ""))
            if hit:
                return hit
        return self.ICON_BY_CATEGORY.get(str(category or ""), "weapon_icon")

    def icon_placeholder(self):
        """统一占位图 → (svg bytes, 'image/svg+xml')。"""
        return self._PLACEHOLDER_SVG.encode("utf-8"), "image/svg+xml"

    def unit_image_bytes(self, kind, uid):
        """科技树载具侧视图（512x256）：tex.vromfs.bin → {aircrafts|tanks|ships}/{uid}.avif。
        返回 (bytes, 'image/avif') 或 None。"""
        sub = {"air": "aircrafts", "helicopter": "aircrafts",
               "tank": "tanks", "ship": "ships"}.get(kind)
        if not sub or not uid:
            return None
        rel = f"{sub}/{uid}.avif"
        # fix299：loose 覆盖优先（与游戏一致）：client/ui/<rel> 存在就直接读（不缓存，换图立刻生效）
        try:
            from pathlib import Path as _P
            _lp = _P(W.GAME) / "client" / "ui" / rel
            if _lp.is_file():
                return (_lp.read_bytes(), "image/avif")
        except Exception:
            pass
        memo = self.__dict__.setdefault("_unitimg_memo", {})
        ck = sub + "|" + str(uid)
        if ck in memo:
            return memo[ck]
        try:
            self.tex.open()
        except Exception:
            return None
        try:
            if self.tex.resolve(rel):
                got = (self.tex.raw(rel), "image/avif")
                memo[ck] = got
                if len(memo) > 1200:
                    memo.clear()
                return got
        except Exception:
            pass
        # 跨国副本没有自己的侧视图 → 回退用母体的图（_cross_nation.json: id→unit）
        for it in self._cross_load():
            if it.get("id") == uid and it.get("unit"):
                rel2 = f"{sub}/{it['unit']}.avif"
                try:
                    if self.tex.resolve(rel2):
                        got = (self.tex.raw(rel2), "image/avif")
                        memo[ck] = got
                        if len(memo) > 1200:
                            memo.clear()
                        return got
                except Exception:
                    pass
                break
        return None

    def _flag_codes_all(self):
        """归档 images/flags/unit_tooltip/*.avif 里的全部国旗 code（只读 + 缓存）。

        返回小写 code（不含 country_ 前缀，如 "usa" / "germany_empire" / "russia"），
        按字母序排；主国家 10 面的判断在 flag_names() 里做。
        """
        with self.lock:
            if self._flag_all is not None:
                return self._flag_all
            codes = []
            try:
                pre = self.FLAG_DIR.lower()
                for p in self._images_pkg().paths():
                    low = p.lower()
                    if not low.startswith(pre) or not low.endswith(".avif"):
                        continue
                    stem = p[len(self.FLAG_DIR):-len(".avif")]
                    if stem.lower().startswith("country_"):
                        stem = stem[len("country_"):]
                    stem = stem.lower()
                    if self.FLAG_CODE_RE.match(stem):
                        codes.append(stem)
            except Exception as e:
                note(f"国旗目录扫描失败：{e!r}")
            self._flag_all = sorted(set(codes))
            return self._flag_all

    def flag_names(self):
        """全部可用国旗清单（只读）：[{code,file,en,cn,main,group}]。

        名字取自 lang/menu_options.csv 的 `country_<code>` 行（第 2 列英文 / 第 11 列中文，
        即游戏里国旗下面显示的国家名）；语言表缺行时按 FLAG_CN_EXTRA / code 补。
        主国家 10 面排最前，其余按中文名排。
        """
        if self._flag_list is not None:
            return self._flag_list
        names = {}
        try:
            import csv as _csv
            import io as _io
            raw = self.lang.raw("lang/menu_options.csv").decode("utf-8-sig", "replace")
            for row in _csv.reader(_io.StringIO(raw), delimiter=";"):
                if not row:
                    continue
                k = (row[0] or "").strip().strip('"')
                if not k.startswith("country"):
                    continue
                if k.startswith("country_"):
                    code = k[len("country_"):]
                elif k.startswith("country/"):
                    code = k.split("/", 1)[1]
                else:
                    continue
                en = (row[1] if len(row) > 1 else "").replace("\u200b", "").replace("\u200c", "").strip()
                cn = (row[10] if len(row) > 10 else "").replace("\u200b", "").replace("\u200c", "").strip()
                code = code.strip().lower()
                if code and self.FLAG_CODE_RE.match(code) and (en or cn):
                    names.setdefault(code, {"en": en, "cn": cn})
        except Exception as e:
            note(f"国旗名单读取语言表失败：{e!r}")
        out = []
        for code in self._flag_codes_all():
            hit = names.get(code) or {}
            en = self.FLAG_EN_EXTRA.get(code) or hit.get("en") or code.replace("_", " ").title()
            cn = self.FLAG_CN_EXTRA.get(code) or hit.get("cn") or en
            out.append({
                "code": code,
                "file": "country_%s.avif" % code,
                "en": en,
                "cn": cn,
                "main": code in self.FLAG_CODES,
                "group": "主国家" if code in self.FLAG_CODES else "子国家 / 历史国旗",
            })
        order = {c: i for i, c in enumerate(self.FLAG_CODES)}
        out.sort(key=lambda r: (0 if r["main"] else 1, order.get(r["code"], 99), r["cn"]))
        self._flag_list = out
        return out

    def flag_bytes(self, code):
        """国旗 code → (图片字节, mime) 或 (None, 原因)。只读。

        优先读游戏归档原图 images/flags/unit_tooltip/country_<code>.avif（512×256 AVIF，
        即游戏里 uid 悬浮提示的国旗）；归档读不到时退回导出过的 PNG（data/ui_flags/）。

        code 既可以是 10 个主国家（usa / germany / …），也可以是归档里任意一面
        子国家 / 历史国旗（germany_empire / russia / rok …，共 86 面，见 flag_names()）。
        """
        c = str(code or "").strip().lower()
        if c.startswith("country_"):
            c = c[len("country_"):]
        if not self.FLAG_CODE_RE.match(c):
            return None, "unknown flag: " + c
        if c not in self.FLAG_CODES and c not in self._flag_codes_all():
            return None, "unknown flag: " + c
        try:
            data = self._images_pkg().member_bytes(
                "images/flags/unit_tooltip/country_%s.avif" % c)
            if data:
                return data, "image/avif"
        except Exception as e:
            note(f"国旗读取失败（{c}）：{e!r}")
        if c in self.FLAG_CODES:
            f = ROOT.parent / "data" / "ui_flags" / ("country_%s.png" % c)
            try:
                if f.is_file():
                    return f.read_bytes(), "image/png"
            except Exception:
                pass
        return None, "no flag file: " + c

    def country_bg_bytes(self, code):
        """国家 code → (背景图字节, mime, 实际用的是哪一个) 或 (None, 原因, "")。只读。"""
        c = str(code or "").strip().lower()
        if c not in self.FLAG_CODES:
            return None, "unknown country: " + c, ""
        pkg = self._images_pkg()
        for tpl in self.COUNTRY_BG_MEMBERS:
            rel = tpl % c
            try:
                if not pkg.resolve(rel):
                    continue
                data = pkg.member_bytes(rel)
                if data:
                    return data, "image/avif", rel
            except Exception:
                continue
        # 归档里都没有 → 退回导出过的 PNG（data/ui_flags/banner_*.png）
        for name in ("banner_new_rank_%s.png" % c, "banner_first_battle_%s.png" % c):
            f = ROOT.parent / "data" / "ui_flags" / name
            try:
                if f.is_file():
                    return f.read_bytes(), "image/png", name
            except Exception:
                continue
        return None, "no country bg: " + c, ""

    def ammoicon_bytes(self, name, sub=""):
        """弹药 bulletType（如 ac_shell_tank / ap_ball_M2，可带 sub=ap）→ (图片字节, mime)。只读。

        解析顺序：精确 gameuiskin/<bulletType>.avif → 按子类型 <sub>_tank.avif → ac_shell_tank.avif。
        全部从游戏归档读，不写任何数据。
        """
        n = str(name or "").strip().lower().replace("-", "_")
        if n.startswith("gameuiskin/"):
            n = n[len("gameuiskin/"):]
        if n.endswith(".avif"):
            n = n[:-5]
        s = str(sub or "").strip().lower()
        memo = self.__dict__.setdefault("_ammoicon_memo", {})
        ck = n + "|" + s
        if ck in memo:
            return memo[ck]
        try:
            pkg = self._atlases_pkg()
            for rel in self._ammo_icon_candidates(n, s):
                try:
                    if not pkg.resolve(rel):
                        continue
                    data = pkg.member_bytes(rel)
                    if data:
                        memo[ck] = (data, "image/avif")
                        if len(memo) > 3000:
                            memo.clear()
                        return memo[ck]
                except Exception:
                    continue
        except Exception as e:
            note(f"弹药图标读取失败（{n}）：{e!r}")
        return None, "no ammo icon: " + n

    def _ammo_icon_candidates(self, n, sub):
        out = []
        if n and self.AMMO_ICON_RE.match(n):
            out.append("gameuiskin/%s.avif" % n)
            # 精确名不行：按 _ 前缀逐级退化（apcbc_solid_medium_caliber_tank → apcbc_tank …）
            parts = n.split("_")
            for i in range(len(parts) - 1, 0, -1):
                stem = "_".join(parts[:i])
                if stem in self.AMMO_SUB_ICON:
                    out.append("gameuiskin/%s.avif" % self.AMMO_SUB_ICON[stem])
        if sub and self.AMMO_ICON_RE.match(sub) and sub in self.AMMO_SUB_ICON:
            out.append("gameuiskin/%s.avif" % self.AMMO_SUB_ICON[sub])
        out.append(self.AMMO_ICON_FALLBACK)
        seen, uniq = set(), []
        for rel in out:
            if rel not in seen:
                seen.add(rel)
                uniq.append(rel)
        return uniq
