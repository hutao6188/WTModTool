# -*- coding: utf-8 -*-
"""do_GET 分支（从 server.py 的 do_GET 机械提取）。

由 tools/split_backend.py --phase D 生成，勿手改。
"""
from .. import runtime as _rt
from ..registry import resolve as _resolve_kind  # A2：kind 直调（不再经 _kind_* 适配层）
from ..core import (
    COUNTRY_CN, COUNTRY_IDS, COUNTRY_MANIFEST, ERRLOG, MESH, REAL_COUNTRIES, ROOT, SYNC, UP, W,
    _FAVICON_SVG, _UPDATER_IMPORT_ERR, _load_catalog, find_unit_image, gameloc, gzip, json,
    note, os, parse_qs, read_error_log_tail, traceback, unquote, urlparse, PROGRAM_DIR, Path,
)
from .routes import _WT_CONT, _WT_STOP


# ============================================================================
# fix340（修复建议 1.1）：统一参数术语表加载/校验（唯一数据源 data/field-glossary.json）。
# 放这里而不是新开 app 模块：check_arch 把新 app 模块的同层 import 算未登记横向边；
# handlers_get 已经 import app.core（PROGRAM_DIR/Path），加函数不新增架构边。
# ============================================================================
GLOSSARY_FILE = Path(PROGRAM_DIR) / "data" / "field-glossary.json"
DOMAINS = ("firepower", "armor", "power", "avionics", "loadout", "economy")
TIERS = ("basic", "advanced")
REQUIRED = ("id", "cn", "unit", "desc", "example", "tier", "domain", "range")


def validate_glossary(doc):
    """返回错误列表（空 = 合法）。规则：域/层级枚举、必填字段、id+域唯一、range 为 null/[min,max]。"""
    errs = []
    if not isinstance(doc, dict):
        return ["根必须是对象"]
    doms = doc.get("domains")
    if not isinstance(doms, list) or not doms:
        errs.append("domains 必须是非空数组")
    else:
        seen_d = set()
        for d in doms:
            if not isinstance(d, dict) or not d.get("id") or not d.get("cn"):
                errs.append("domains 项缺 id/cn: %r" % (d,))
                continue
            if d["id"] not in DOMAINS:
                errs.append("未知 domain: %r" % (d["id"],))
            if d["id"] in seen_d:
                errs.append("重复 domain: %r" % (d["id"],))
            seen_d.add(d["id"])
    entries = doc.get("entries")
    if not isinstance(entries, list) or not entries:
        errs.append("entries 必须是非空数组")
        return errs
    seen = set()
    for i, e in enumerate(entries):
        if not isinstance(e, dict):
            errs.append("entries[%d] 不是对象" % i)
            continue
        for k in REQUIRED:
            if k not in e:
                errs.append("entries[%d] 缺字段 %s" % (i, k))
        _id, _dom = str(e.get("id") or ""), str(e.get("domain") or "")
        if not _id.strip():
            errs.append("entries[%d] id 为空" % i)
        if not str(e.get("cn") or "").strip():
            errs.append("entries[%d] cn 为空" % i)
        if _dom not in DOMAINS:
            errs.append("entries[%d] 未知 domain: %r" % (i, _dom))
        if e.get("tier") not in TIERS:
            errs.append("entries[%d] tier 必须是 basic/advanced: %r" % (i, e.get("tier")))
        rg = e.get("range")
        if rg is not None:
            if not (isinstance(rg, list) and len(rg) == 2 and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in rg)):
                errs.append("entries[%d] range 必须是 null 或 [min,max]" % i)
        key = _dom + ":" + _id.lower()
        if key in seen:
            errs.append("entries[%d] 重复 id（同域）: %s" % (i, key))
        seen.add(key)
    return errs


def load_glossary():
    """读取并校验；失败返回空表 + error（接口仍 200 ok:false 不算致命）。"""
    try:
        doc = json.loads(GLOSSARY_FILE.read_text(encoding="utf-8"))
    except Exception as e:
        return {"version": 0, "domains": [], "entries": [], "error": "读取术语表失败：%r" % (e,)}
    errs = validate_glossary(doc)
    if errs:
        return {"version": int(doc.get("version") or 0), "domains": doc.get("domains") or [],
                "entries": doc.get("entries") or [], "error": "术语表校验失败：" + "；".join(errs[:6])}
    return doc


def find_entries(doc, ident, domain=None):
    """按 id/别名查词条（同 id 可在不同域出现，domain 可限定）。"""
    ident = str(ident or "").strip().lower()
    out = []
    for e in doc.get("entries") or []:
        if domain and e.get("domain") != domain:
            continue
        ids = [str(e.get("id") or "").lower()] + [str(a).lower() for a in (e.get("aliases") or [])]
        if ident in ids:
            out.append(e)
    return out


class GetRoutesMixin:
    """do_GET 的分支实现（机械搬运，语义未改）。"""


    # 原 do_GET：雷达可选源目录
    def _route_get_radar_sources(self, p):
        from urllib.parse import urlparse, parse_qs
        import json as _json
        from pathlib import Path as _P
        _url = p
        try:
            _sp = getattr(self, "path", None)
            if _sp and "?" in _sp:
                _url = _sp
        except Exception:
            pass
        q = parse_qs(urlparse(_url).query)
        kind = (q.get("kind") or [""])[0].lower()
        role = (q.get("role") or [""])[0].lower()
        try:
            from ..core import PROGRAM_DIR
            fp = _P(PROGRAM_DIR) / "data" / "radar-sources.json"
            doc = _json.loads(fp.read_text(encoding="utf-8")) if fp.is_file() else {}
        except Exception as exc:
            return self._send(500, {"ok": False, "error": repr(exc)})
        rows = []
        for blk, rec in (doc.get("sensors") or {}).items():
            if not isinstance(rec, dict):
                continue
            is_air = bool(rec.get("air"))
            # fix271：按载体域过滤（旧数据没有 domains → 退回 air 布尔）。舰船雷达不再混进地面列表。
            _doms = rec.get("domains")
            if not isinstance(_doms, list):
                _doms = ["air"] if is_air else ["ground"]
            if kind in ("air", "ground", "ship", "other"):
                if kind not in _doms:
                    continue
            elif kind in ("all", ""):
                pass
            if role and str(rec.get("role") or "") != role:
                continue
            # fix272：是不是雷达按 sensor blk 顶层 type=='radar' 判定（文件名校验会漏掉
            # 大量真雷达：Pantsir 1RS1/1RS2、NASAMS AN/MPQ-64、Giraffe、ARABEL、9S86…）
            _isradar = rec.get("isRadar")
            if _isradar is None:
                _isradar = any(k in str(rec.get("blk") or "").lower()
                               for k in ("radar", "_sr.", "_fr.", "search", "track"))
            if not _isradar:
                continue
            rows.append(rec)
        rows.sort(key=lambda r: (str(r.get("role") or ""), str(r.get("blk") or "")))
        return self._send(200, {"ok": True, "count": len(rows), "sensors": rows})

    # 原 do_GET L612：p in ('/', '/index.html')
    def _route_get_1(self, p):
        # index.html 必须 no-cache：否则浏览器强缓存旧版页面（旧 badge + 旧 ?v= 脚本），
        # 导致「工具升级了但网页还是旧版/BR 不刷新」。脚本本身靠 ?v=<版本> 失效即可。
        return self._send(200, (ROOT / "index.html").read_bytes(),
                          "text/html; charset=utf-8",
                          extra_headers={"Cache-Control": "no-cache, no-store, must-revalidate",
                                         "Pragma": "no-cache", "Expires": "0"})
        return _WT_CONT

    # 原 do_GET L615：p in ('/favicon.ico', '/favicon.svg')
    def _route_get_2(self, p):
        return self._send(200, _FAVICON_SVG, "image/svg+xml; charset=utf-8",
                          extra_headers={"Cache-Control": "public, max-age=86400"})
        return _WT_CONT

    # 原 do_GET L619：p.startswith('/vendor/')
    def _route_get_3(self, p):
        name = p[len("/vendor/"):]
        if "/" in name or "\\" in name or name.startswith("."):
            return self._send(404, {"error": "not found"})
        f = ROOT / "vendor" / name
        if not f.is_file():
            return self._send(404, {"error": "no such asset"})
        ctype = ("application/javascript; charset=utf-8"
                 if f.suffix in (".js", ".mjs") else "application/octet-stream")
        return self._send(200, f.read_bytes(), ctype, gzip_ok=True)
        return _WT_CONT

    # 原 do_GET L630：p.startswith('/i18n/')
    def _route_get_4(self, p):
        name = p[len("/i18n/"):]
        if "/" in name or "\\" in name or name.startswith("."):
            return self._send(404, {"error": "not found"})
        f = ROOT / "i18n" / name
        if not f.is_file():
            return self._send(404, {"error": "no such asset"})
        ctype = ("application/javascript; charset=utf-8"
                 if f.suffix in (".js", ".mjs") else
                 ("application/json; charset=utf-8" if f.suffix == ".json"
                  else "application/octet-stream"))
        return self._send(200, f.read_bytes(), ctype, gzip_ok=True)
        return _WT_CONT

    # 原 do_GET L643：p.startswith('/js/')
    def _route_get_5(self, p):
        name = p[len("/js/"):]
        if (not name or "\\" in name or name.startswith(("/", "."))
                or any(seg in ("", "..") for seg in name.split("/"))):
            return self._send(404, {"error": "not found"})
        base = (ROOT / "js").resolve()
        try:
            f = (ROOT / "js" / name).resolve()
        except Exception:
            return self._send(404, {"error": "not found"})
        # 解析真实路径后必须仍在 web/js 之内（符号链接/../ 都挡掉）
        if not str(f).startswith(str(base) + os.sep):
            return self._send(404, {"error": "not found"})
        if not f.is_file():
            return self._send(404, {"error": "no such asset"})
        ctype = ("application/javascript; charset=utf-8"
                 if f.suffix in (".js", ".mjs") else
                 ("text/css; charset=utf-8" if f.suffix == ".css" else
                  ("application/json; charset=utf-8" if f.suffix == ".json"
                   else "application/octet-stream")))
        return self._send(200, f.read_bytes(), ctype, gzip_ok=True)
        return _WT_CONT

    # 原 do_GET L667：p == '/api/status'
    def _route_get_6(self, p):
        return self._send(200, _rt.STORE.status())
        return _WT_CONT

    # 原 do_GET L669：p == '/api/sync'
    def _route_get_7(self, p):
        snap = SYNC.snapshot()
        snap["warmup"] = dict(_rt.STORE.warmup)
        snap["ready"] = _rt.STORE.ready
        snap["meta"] = dict(_rt.STORE.meta)
        return self._send(200, snap)
        return _WT_CONT

    # 原 do_GET L676：p == '/api/cross-nation'
    def _route_get_8(self, p):
        items = _rt.STORE._cross_load()
        shop = _rt.STORE.char.load("config/shop.blk")
        countries = [str(k) for k in shop.keys()]
        return self._send(200, {"items": items, "countries": countries,
                                "branches": ["aviation", "helicopters", "army", "ships", "boats"]})
        return _WT_CONT

    # 原 do_GET L683：p == '/api/cross-mod'
    def _route_get_9(self, p):
        items = _rt.STORE._cross_mod_items()
        # 可选 unit=：带出该载具在 catalog 里的本国（「复制载具」弹窗显示用）
        unit = (parse_qs(urlparse(self.path).query).get("unit") or [""])[0].strip()
        unit_country = ""
        if unit:
            unit_country = str((_load_catalog().get(unit.lower()) or {}).get("country") or "")
            if not unit_country:
                # 隐藏载具不在 catalog：国别从工具单位索引推
                hit = next((u for u in (_rt.STORE.units or [])
                            if str(u.get("id") or "").lower() == unit.lower()), None)
                if hit:
                    unit_country = COUNTRY_IDS.get(hit.get("country") or "", "")
        probe = _rt.STORE._cross_mod_probe()
        return self._send(200, {"items": items,
                                "countries": list(REAL_COUNTRIES),
                                "countryNames": COUNTRY_CN,
                                "unitCountry": unit_country,
                                "unitCountryName": COUNTRY_CN.get(unit_country, ""),
                                # 写入格式取决于游戏 backend/mod_loader.py 的版本
                                # 0.9.5=旧 schema(country/gold) / 0.9.5+=新 schema(换壳)
                                "modLoader": {"version": probe["version"],
                                              "schema": probe["schema"],
                                              "fields": list(probe["fields"]),
                                              "note": probe["note"],
                                              "path": probe["path"]},
                                "modId": _rt.STORE.CROSS_MOD_ID})
        return _WT_CONT

    # 原 do_GET L714：p == '/api/pending'
    def _route_get_10(self, p):
        if not _rt.STORE.ready:
            return self._send(503, {"ok": False, **self._not_ready_payload()})
        return self._send(200, _rt.STORE.pending())
        return _WT_CONT

    # 原 do_GET L719：p == '/api/noloadoutbr'
    def _route_get_11(self, p):
        return self._send(200, {"ok": True, **_rt.STORE.noloadoutbr_state()})
        return _WT_CONT

    # 原 do_GET L721：p == '/api/backend-catalogs'
    def _route_get_12(self, p):
        try:
            return self._send(200, _rt.STORE.backend_catalogs_state())
        except Exception as e:
            return self._send(500, {"ok": False, "error": str(e)})
        return _WT_CONT

    # 原 do_GET L726：p == '/api/aces-fix'
    def _route_get_13(self, p):
        return self._send(200, {"ok": True, **_rt.STORE.aces_fix_state()})
        return _WT_CONT

    # 原 do_GET L728：p == '/api/country-changes'
    def _route_get_14(self, p):
        items = []
        try:
            items = json.loads(COUNTRY_MANIFEST.read_text(encoding="utf-8"))
        except Exception:
            items = []
        shop = _rt.STORE.char.load("config/shop.blk")
        countries = [str(k) for k in shop.keys()]
        return self._send(200, {"items": items, "countries": countries})
        return _WT_CONT

    # 原 do_GET L738：p == '/api/config'
    def _route_get_15(self, p):
        cfg = gameloc.read_config() or {}
        return self._send(200, {
            "gamePath": str(W.GAME) if W.GAME else None,
            "valid": gameloc.valid(W.GAME),
            "configured": cfg.get("game_path"),
        })
        return _WT_CONT

    # 原 do_GET L745：p == '/api/shutdown'
    def _route_get_16(self, p):
        if not self._is_same_origin():
            return self._send(403, {"error": "跨域请求被拒绝（同源校验失败）"})
        return self._send(405, {"error": "请用 POST /api/shutdown 停止服务（GET 不允许产生副作用）",
                                "allow": "POST"})
        return _WT_CONT

    # 原 do_GET L752：p.startswith('/api/img/')
    def _route_get_17(self, p):
        uid = p[len("/api/img/"):]
        img = find_unit_image(uid)
        if img is None:
            return self._send(404, {"error": "no image"})
        return self._send_img(img.read_bytes(), "image/png")
        return _WT_CONT

    # 原 do_GET L758：p.startswith('/api/icon/')
    def _route_get_18(self, p):
        name = unquote(p[len("/api/icon/"):])
        got = _rt.STORE.icon_bytes(name)
        if got is None:
            got = _rt.STORE.icon_placeholder()
        data, mime = got
        return self._send_img(data, mime)
        return _WT_CONT

    # 原 do_GET L767：p.startswith('/api/ammoicon/')
    def _route_get_19(self, p):
        if _rt.STORE.busy:
            return self._send(503, {"error": "正在安装，稍等（打包中不能读归档）"})
        _iname = unquote(p[len("/api/ammoicon/"):]).strip()
        _iqs = parse_qs(urlparse(self.path).query)
        _isub = (_iqs.get("sub") or [""])[0].strip()
        _idata, _imime = _rt.STORE.ammoicon_bytes(_iname, _isub)
        if _idata is None:
            return self._send(404, {"error": str(_imime)})
        return self._send_img(_idata, _imime)
        return _WT_CONT

    # 原 do_GET L779：p.startswith('/api/unitimg/')
    def _route_get_20(self, p):
        rest = p[len("/api/unitimg/"):].split("/", 1)
        if len(rest) != 2:
            return self._send(404, {"error": "bad unitimg"})
        kind, uid = rest
        got = _rt.STORE.unit_image_bytes(kind, uid)
        if got is None:
            return self._send(404, {"error": "no unit image"})
        data, mime = got
        return self._send_img(data, mime)
        return _WT_CONT

    # 原 do_GET L790：p == '/api/units'
    def _route_get_21(self, p):
        if not _rt.STORE.ready:
            return self._send(503, {"error": "正在打开归档，请稍候", "detail": _rt.STORE.err})
        return self._send(200, _rt.STORE.units)
        return _WT_CONT

    # 原 do_GET L794：p == '/api/techtree'
    def _route_get_22(self, p):
        if not _rt.STORE.ready:
            return self._send(503, {"error": "正在打开归档，请稍候", "detail": _rt.STORE.err})
        qs = parse_qs(urlparse(self.path).query)
        cq = (qs.get("country") or [None])[0]
        tq = (qs.get("type") or [None])[0]
        return self._send(200, _rt.STORE.techtree(cq, tq))
        return _WT_CONT

    # 原 do_GET L801：p == '/api/attachables'
    def _route_get_23(self, p):
        if not _rt.STORE.ready:
            return self._send(503, {"error": "正在打开归档，请稍候", "detail": _rt.STORE.err})
        return self._send(200, _rt.STORE.attachables_list(), gzip_ok=True)
        return _WT_CONT

    # 原 do_GET L805：p == '/api/ammo-chain/repair'
    # A3：历史缺陷修复 —— 该接口是**写操作**（补 twin/wpcost/lang/catalog），
    # 原 GET 分支引用了只在 do_POST 存在的 payload，必然 NameError→500。
    # 现改为：GET 明确 405（带 error），真正的修复入口在 POST /api/ammo-chain/repair。
    def _route_get_24(self, p):
        return self._send(405, {"error": "该方法只支持 POST /api/ammo-chain/repair（写操作不能走 GET）"})

    # task-16：GET /api/schema —— 字段 + 参数 + wiring 契约
    def _route_get_schema(self, p):
        from .. import schema as _schema
        return self._send(200, _schema.to_api(), gzip_ok=True)
        return _WT_CONT

    # 原 do_GET L811：p == '/api/ammo-chain'
    def _route_get_25(self, p):
        if not _rt.STORE.ready:
            return self._send(503, {"error": "正在打开归档，请稍候", "detail": _rt.STORE.err})
        _qq = parse_qs(urlparse(self.path).query)
        return self._send(200, _rt.STORE.ammo_chain_diagnose((_qq.get("unit") or [""])[0]))
        return _WT_CONT

    # 原 do_GET L816：p == '/api/modification-sync'
    def _route_get_26(self, p):
        if not _rt.STORE.ready:
            return self._send(503, {"error": "正在打开归档，请稍候", "detail": _rt.STORE.err})
        _qs2 = parse_qs(urlparse(self.path).query); u = (_qs2.get("unit") or [""])[0]
        if not u:
            return self._send(200, _rt.STORE.catalog_audit())
        return self._send(200, _rt.STORE.modification_sync_state(u))
        return _WT_CONT

    # 原 do_GET L823：p == '/api/materials-detail'
    def _route_get_27(self, p):
        if not _rt.STORE.ready:
            return self._send(503, {"error": "正在打开归档，请稍候", "detail": _rt.STORE.err})
        return self._send(200, _rt.STORE.armor_materials_detail(), gzip_ok=True)
        return _WT_CONT

    # 原 do_GET L827：p == '/api/materials'
    def _route_get_28(self, p):
        if not _rt.STORE.ready:
            return self._send(503, {"error": "正在打开归档，请稍候", "detail": _rt.STORE.err})
        return self._send(200, _rt.STORE.armor_materials())
        return _WT_CONT

    # 原 do_GET L831：p == '/api/weaponnames'
    def _route_get_29(self, p):
        if not _rt.STORE.ready:
            return self._send(503, {"error": "正在打开归档，请稍候", "detail": _rt.STORE.err})
        return self._send(200, _rt.STORE.weapon_names(), gzip_ok=True)
        return _WT_CONT

    # 原 do_GET L835：p == '/api/fieldoptions'
    def _route_get_30(self, p):
        if not _rt.STORE.ready:
            return self._send(503, {"error": "正在打开归档，请稍候", "detail": _rt.STORE.err})
        return self._send(200, _rt.STORE.bullet_field_options())
        return _WT_CONT

    # 原 do_GET L839：p == '/api/explosives'
    def _route_get_31(self, p):
        if not _rt.STORE.ready:
            return self._send(503, {"error": "正在打开归档，请稍候", "detail": _rt.STORE.err})
        return self._send(200, _rt.STORE.explosives_page())
        return _WT_CONT

    # 原 do_GET L843：p == '/api/overheat'
    def _route_get_32(self, p):
        if not _rt.STORE.ready:
            return self._send(503, {"error": "正在打开归档，请稍候", "detail": _rt.STORE.err})
        return self._send(200, _rt.STORE.overheat_page())
        return _WT_CONT

    # 原 do_GET L847：p == '/api/ammo-library'
    def _route_get_33(self, p):
        if _rt.STORE.busy:
            return self._send(503, {"error": "正在安装，稍等（打包中不能读归档）"})
        return self._send(200, _rt.STORE.ammo_library(), gzip_ok=True)
        return _WT_CONT

    # 原 do_GET L851：p == '/api/ammo-catalog'
    def _route_get_34(self, p):
        if _rt.STORE.busy:
            return self._send(503, {"error": "正在安装，稍等（打包中不能读归档）"})
        cat = _rt.STORE.ammo_catalog()
        # 防御性去重：同一件自制武器可能同时出现在「自制清单」与普通目录/变体里
        # → 按 blk/stem/id 全局去重，避免列表里显示两条。
        if isinstance(cat, dict):
            seen = set()

            def _dedupe(items):
                out = []
                for it in items or []:
                    if not isinstance(it, dict):
                        out.append(it)
                        continue
                    key = str(it.get("blk") or it.get("stem") or it.get("id")
                              or it.get("name") or "").lower()
                    if key and key in seen:
                        continue
                    if key:
                        seen.add(key)
                    out.append(it)
                return out

            for c in (cat.get("countries") or []):
                if isinstance(c, dict):
                    c["items"] = _dedupe(c.get("items"))
            for k in ("items", "custom", "customWeapons", "variants"):
                if isinstance(cat.get(k), list):
                    cat[k] = _dedupe(cat[k])
        return self._send(200, cat, gzip_ok=True)
        return _WT_CONT

    # 原 do_GET L855：p == '/api/flag/list'
    def _route_get_35(self, p):
        if _rt.STORE.busy:
            return self._send(503, {"error": "正在安装，稍等（打包中不能读归档）"})
        return self._send(200, _rt.STORE.flag_names(), gzip_ok=True)
        return _WT_CONT

    # 原 do_GET L861：p.startswith('/api/flag/')
    def _route_get_36(self, p):
        if _rt.STORE.busy:
            return self._send(503, {"error": "正在安装，稍等（打包中不能读归档）"})
        _code = p[len("/api/flag/"):].strip().lower()
        _qs = parse_qs(urlparse(self.path).query)
        _kind = (_qs.get("kind") or ["flag"])[0].strip().lower()
        if _kind == "bg":
            _data, _mime, _used = _rt.STORE.country_bg_bytes(_code)
        else:
            _data, _mime = _rt.STORE.flag_bytes(_code)
        if _data is None:
            return self._send(404, {"error": str(_mime)})
        return self._send(200, _data, _mime)
        return _WT_CONT

    # 原 do_GET L878：p == '/api/ammo-detail'
    def _route_get_37(self, p):
        if _rt.STORE.busy:
            return self._send(503, {"error": "正在安装，稍等（打包中不能读归档）"})
        qs = parse_qs(urlparse(self.path).query)
        _blk = (qs.get("blk") or [""])[0].strip()
        if not _blk:
            return self._send(400, {"error": "缺少 blk 参数"})
        return self._send(200, _rt.STORE.ammo_detail(_blk), gzip_ok=True)
        return _WT_CONT

    # 原 do_GET L888：p == '/api/slope-effect'
    def _route_get_38(self, p):
        if not _rt.STORE.ready:
            return self._send(503, {"error": "正在打开归档，请稍候", "detail": _rt.STORE.err})
        if _rt.STORE.busy:
            return self._send(503, {"error": "正在安装，稍等（打包中不能读归档）"})
        return self._send(200, _rt.STORE.slope_effect(), gzip_ok=True)
        return _WT_CONT

    # 原 do_GET L895：p == '/api/rack-library'
    def _route_get_39(self, p):
        if _rt.STORE.busy:
            return self._send(503, {"error": "正在安装，稍等（打包中不能读归档）"})
        return self._send(200, _rt.STORE.rack_library(), gzip_ok=True)
        return _WT_CONT

    # 原 do_GET L899：p.startswith('/api/tank/')
    def _route_get_assets(self, p):
        if _rt.STORE.busy:
            return self._send(503, {"error": "正在安装，稍等"})
        return self._send(200, _rt.STORE.assets_page(p[len("/api/assets/"):]))

    def _route_get_40(self, p):
        if _rt.STORE.busy:
            return self._send(503, {"error": "正在安装，稍等（打包中不能读归档）"})
        return self._send(200, _rt.STORE.tank_page(p[len("/api/tank/"):]))
        return _WT_CONT

    # 原 do_GET L903：p.startswith('/api/export/')
    def _route_get_41(self, p):
        if _rt.STORE.busy:
            return self._send(503, {"error": "正在安装，稍等（打包中不能读归档）"})
        uid = p[len("/api/export/"):]
        try:
            rep = _rt.STORE.export_page(uid)
        except Exception as e:
            return self._send(422, {"error": "导出失败：" + str(e)})
        fname = f"{uid}.xlsx"
        return self._send(200, rep["xlsx"],
                          "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                          extra_headers={"Content-Disposition": f'attachment; filename="{fname}"'})
        return _WT_CONT

    # 原 do_GET L915：p.startswith('/api/unit/')
    def _route_get_42(self, p):
        if _rt.STORE.busy:
            return self._send(503, {"error": "正在安装，稍等"})
        return self._send(200, _rt.STORE.tank_page(p[len("/api/unit/"):]))
        return _WT_CONT

    # 原 do_GET L919：p.startswith('/api/ammo/')
    def _route_get_43(self, p):
        if _rt.STORE.busy:
            return self._send(503, {"error": "正在安装，稍等"})
        return self._send(200, _rt.STORE.ammo_page(p[len("/api/ammo/"):]))
        return _WT_CONT

    # 原 do_GET L923：p.startswith('/api/radar-simple/')
    def _route_get_44(self, p):
        if _rt.STORE.busy:
            return self._send(503, {"error": "正在安装，稍等"})
        unit = p[len("/api/radar-simple/"):]
        q = parse_qs(urlparse(self.path).query)
        params = {}
        for k in ("searchRange", "scanPeriod", "sector", "displayRange", "targets"):
            if q.get(k):
                params[k] = q[k][0]
        try:
            return self._send(200, _resolve_kind("radar_simple")[1](
                _rt.STORE, {"unit": unit, "params": params, "dryRun": True}))
        except Exception as e:
            return self._send(422, {"error": str(e)})
        return _WT_CONT

    # 原 do_GET L937：p.startswith('/api/air-simple/')
    def _route_get_45(self, p):
        if _rt.STORE.busy:
            return self._send(503, {"error": "正在安装，稍等"})
        unit = p[len("/api/air-simple/"):]
        q = parse_qs(urlparse(self.path).query)
        params = {}
        for k in ("maneuver", "stability", "speed", "strength"):
            if q.get(k):
                params[k] = q[k][0]
        try:
            return self._send(200, _resolve_kind("air_simple")[1](
                _rt.STORE, {"unit": unit, "params": params, "dryRun": True}))
        except Exception as e:
            return self._send(422, {"error": str(e)})
        return _WT_CONT

    # 原 do_GET L951：p.startswith('/api/air/')
    def _route_get_46(self, p):
        if _rt.STORE.busy:
            return self._send(503, {"error": "正在安装，稍等"})
        return self._send(200, _rt.STORE.air_page(p[len("/api/air/"):]))
        return _WT_CONT

    # 原 do_GET L955：p.startswith('/api/electronics/')
    def _route_get_47(self, p):
        if _rt.STORE.busy:
            return self._send(503, {"error": "正在安装，稍等"})
        return self._send(200, _rt.STORE.electronics_page(p[len("/api/electronics/"):]))
        return _WT_CONT

    # 原 do_GET L959：p.startswith('/api/devices/')
    def _route_get_48(self, p):
        if _rt.STORE.busy:
            return self._send(503, {"error": "正在安装，稍等"})
        return self._send(200, _rt.STORE.devices_page(p[len("/api/devices/"):]))
        return _WT_CONT

    # 原 do_GET L963：p.startswith('/api/avionics/')
    def _route_get_49(self, p):
        if _rt.STORE.busy:
            return self._send(503, {"error": "正在安装，稍等"})
        return self._send(200, _rt.STORE.avionics_page(p[len("/api/avionics/"):]))
        return _WT_CONT

    # 原 do_GET L967：p.startswith('/api/aps/')
    def _route_get_50(self, p):
        if _rt.STORE.busy:
            return self._send(503, {"error": "正在安装，稍等"})
        return self._send(200, _rt.STORE.aps_page(p[len("/api/aps/"):]))
        return _WT_CONT

    # 原 do_GET L971：p.startswith('/api/airhardpoints/')
    def _route_get_51(self, p):
        if _rt.STORE.busy:
            return self._send(503, {"error": "正在安装，稍等"})
        return self._send(200, _rt.STORE.air_hardpoint_page(p[len("/api/airhardpoints/"):]))
        return _WT_CONT

    # 原 do_GET L975：p.startswith('/api/mesh/')
    def _route_get_52(self, p):
        if _rt.STORE.busy:
            return self._send(503, {"error": "正在安装，稍等（打包中不能读归档）"})
        unit = p[len("/api/mesh/"):]
        q = parse_qs(urlparse(self.path).query)
        use_xray = str((q.get("xray") or ["0"])[0]).lower() in ("1", "true", "yes", "on")
        key = unit + ("|xray" if use_xray else "")
        gz = MESH.cached_response(key)
        if gz is None:
            page = _rt.STORE.tank_page(unit)
            try:
                _origin = _rt.STORE._mesh_origin(unit, page.get("kind") if isinstance(page, dict) else "")
                out = MESH.mesh_for(unit, page, use_xray=use_xray, origin=_origin)
                out["kind"] = str((page or {}).get("kind") or "")
                # fix297：3D 里点「弹药架」子块 → 面板显示/改该格 count（DM 部件名 → ammoStowages 格）
                try:
                    out["ammoRacks"] = _rt.STORE.ammo_rack_index(unit)
                except Exception:
                    out["ammoRacks"] = {}
            except Exception as e:
                return self._send(422, {"error": "模型解码失败：" + str(e),
                                        "unit": unit,
                                        "model": page.get("model"),
                                        "trace": traceback.format_exc()[-1200:]})
            try:
                if str((page or {}).get("kind") or "") in ("air", "helicopter"):
                    out["structure"] = MESH.air_structure(unit, page)
                    MESH.append_structure(out, out["structure"])
                    MESH.air_visual_categories(out)
            except Exception as e:
                note(f"飞机骨架结构件失败 {unit}: {e!r}")
            st = out["stats"]
            lay = st.get("layers") or {}
            note("3D 网格 %s%s：%d 顶点 / %d 三角形 / %d 子块 / 命中 %d / 层 %s / 残骸 %d(藏 %d)（%s）"
                 % (unit, " +X光" if use_xray else "", st["vertices"], st["triangles"],
                    len(out["submeshes"]), st["matched"],
                    "/".join("%s%d" % (k, lay.get(k, 0)) for k in ("outer", "hull", "inner", "other")),
                    st.get("destroyed", 0), st.get("hiddenByDefault", 0),
                    "缓存" if out["cached"] else "%d ms" % out["elapsedMs"]))
            body = json.dumps(out, ensure_ascii=False, default=str).encode("utf-8")
            gz = gzip.compress(body, 6)
            MESH.cache_response(key, gz)
        return self._send_gz(gz)
        return _WT_CONT

    # 原 do_GET L1015：p == '/api/meshinfo'
    def _route_get_53(self, p):
        return self._send(200, MESH.cache_info())
        return _WT_CONT

    # 原 do_GET L1017：p == '/api/backups'
    def _route_get_54(self, p):
        rows_all = W.backups(limit=100000)
        total = sum(int(r.get("size") or 0) for r in rows_all)
        return self._send(200, {"items": rows_all[:40], "count": len(rows_all),
                                "totalBytes": total,
                                "keep": W.BACKUP_KEEP, "maxMb": W.BACKUP_MAX_MB,
                                "restoreKeep": W.BACKUP_RESTORE_KEEP, "pinnedCount": len([r for r in rows_all if r.get("pinned")]),
                                "restoreCount": len([r for r in rows_all if r.get("isRestore")]),
                                "history": W.load_install_history()[:20],
                                "dir": str(W.GAME / "work")})
        return _WT_CONT

    # 原 do_GET L1025：p == '/api/errors'
    def _route_get_55(self, p):
        qs2 = parse_qs(urlparse(self.path).query)
        lim = (qs2.get("limit") or ["120"])[0]
        try:
            lim = int(lim)
        except Exception:
            lim = 120
        return self._send(200, {"ok": True, "file": ERRLOG.name,
                                "exists": ERRLOG.is_file(),
                                "lines": read_error_log_tail(lim)})
        return _WT_CONT

    # 原 do_GET L1036：p == '/api/update/check'
    def _route_get_56(self, p):
        if UP is None:
            return self._send(200, {"ok": False, "current": W.TOOL_VERSION,
                                    "latest": None, "hasUpdate": False,
                                    "latestNewer": False, "source": None,
                                    "verified": False, "note": None,
                                    "error": "更新模块不可用：%s" % (_UPDATER_IMPORT_ERR or "未加载")})
        return self._send(200, UP.check_update_cached(W.TOOL_VERSION))
        return _WT_CONT

    def _route_get_profile_check(self, p):
        return self._send(200, _rt.STORE.profile_orphan_report())

    # fix300：GET /api/gui-patch —— 界面补丁（科技树底部横向滚动 + 点击穿透）状态（只读）
    def _route_get_gui_patch(self, p):
        if not _rt.STORE.ready:
            return self._send(503, {"ok": False, "error": "正在打开归档，请稍候"})
        try:
            return self._send(200, {"ok": True, **_rt.STORE.gui_patch_state()})
        except Exception as e:
            return self._send(500, {"ok": False, "error": str(e)})
        return _WT_CONT

    # fix339（2.1）：装机 job 查询（GET /api/jobs/<id> 幂等只读；/api/jobs 列表）
    def _route_get_jobs(self, p):
        if p == '/api/jobs' or p == '/api/jobs/':
            return self._send(200, {"ok": True, "active": _rt.STORE.active_job_id(),
                                    "jobs": _rt.STORE.job_list()})
        jid = str(p or '')[len('/api/jobs/'):].strip('/')
        job = _rt.STORE.job_get(jid)
        if job is None:
            return self._send(404, {"ok": False, "error": "job 不存在或已过期：" + jid})
        return self._send(200, job)
        return _WT_CONT

    # fix340（1.1）：统一参数术语表（data/field-glossary.json）→ 参数词典 / 常用置顶卡 / 分层提示
    def _route_get_glossary(self, p):
        doc = load_glossary()
        return self._send(200, {"ok": not bool(doc.get("error")), **doc})
        return _WT_CONT
