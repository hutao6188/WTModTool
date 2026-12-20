# -*- coding: utf-8 -*-
"""fix340 自测：统一术语表（field-glossary.json / app.glossary / GET /api/glossary）+ 1.2 三域分层静态 + i18n。

纯静态/内存，不需要 Store.boot、不写 F:、不启 HTTP。
用法：runtime\\python\\python.exe selftest_fix340.py
"""
import sys, os, json
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from app.webapi import handlers_get as gl
from app.webapi.handlers_get import GetRoutesMixin
from app.webapi import routes as _routes

PROG = Path(__file__).resolve().parent
FAIL = []
def chk(name, cond, detail=""):
    print(("  [OK]   " if cond else "  [FAIL] ") + name + ((" — " + str(detail)) if detail not in ("", None) else ""))
    if not cond:
        FAIL.append(name)

class FakeH:
    def __init__(self): self.last = None
    def _send(self, code, obj, *a, **k):
        self.last = (int(code), obj); return self.last

def main():
    print("\n[A] 术语表数据 / 校验器")
    doc = json.loads((PROG / "data" / "field-glossary.json").read_text(encoding="utf-8"))
    errs = gl.validate_glossary(doc)
    chk("validate_glossary 无错误", errs == [], errs[:4])
    chk("schema/version 存在；6 个 domain", doc.get("schema") == "wtmodtool-field-glossary-v1" and [d["id"] for d in doc.get("domains", [])] == list(gl.DOMAINS), [d["id"] for d in doc.get("domains", [])])
    E = doc.get("entries", [])
    chk("词条数 >= 60（实际 %d）；basic/advanced 都有" % len(E),
        len(E) >= 60 and any(e["tier"] == "basic" for e in E) and any(e["tier"] == "advanced" for e in E),
        {"basic": sum(1 for e in E if e["tier"] == "basic"), "advanced": sum(1 for e in E if e["tier"] == "advanced")})
    for d in ("firepower", "armor", "power"):
        n = sum(1 for e in E if e["domain"] == d); c = sum(1 for e in E if e["domain"] == d and e.get("common"))
        chk("域 %s 有词条 >=8 且 common>0（词条 %d / common %d）" % (d, n, c), n >= 8 and c > 0)
    bad = [e["id"] for e in E if not (str(e.get("cn") or "").strip() and str(e.get("desc") or "").strip() and str(e.get("example") or "").strip())]
    chk("所有词条 cn/desc/example 非空、range 合法（null 或 [min,max]）", not bad and all(e.get("range") is None or (isinstance(e["range"], list) and len(e["range"]) == 2) for e in E), bad[:5])
    ids = [e["domain"] + ":" + e["id"] for e in E]
    chk("同域 id 唯一（跨域允许同名，如 firepower:mass / power:mass）", len(ids) == len(set(ids)) and "firepower:mass" in ids and "power:mass" in ids)
    req = {"firepower": ["explosiveMass", "explosiveType", "armorPower", "damage", "speed", "shotFreq", "reloadTime", "bullets", "loadFactorMax", "maxDistance", "rangeMax", "CxK", "dragCx", "timeFire", "force"],
           "armor": ["armorThickness", "armorQuality", "armorClass", "hp", "ke", "ce", "DamageParts"],
           "power": ["horsePowers", "maxRPM", "maxFwdSpeed", "maxRevSpeed", "driveGearRadius", "mainGearRatio", "sideGearRatio", "thrustMax0", "EmptyMass", "power"]}
    miss = [d + ":" + k for d, ks in req.items() for k in ks if not gl.find_entries(doc, k, d)]
    chk("文档示例/三域核心字段已登记（explosiveMass…force / armorThickness… / horsePowers…）", not miss, miss)
    chk("别名可查：armor 的 thickness→armorThickness、quality→armorQuality、class→armorClass", [e["id"] for e in gl.find_entries(doc, "thickness", "armor")] == ["armorThickness"] and [e["id"] for e in gl.find_entries(doc, "class", "armor")] == ["armorClass"])
    chk("load_glossary 返回无 error", not gl.load_glossary().get("error"))

    print("\n[B] GET /api/glossary（handler 级）")
    h = FakeH()
    code, rep = GetRoutesMixin._route_get_glossary(h, "/api/glossary")
    chk("GET /api/glossary → 200 ok=True、entries/domains/version 全量", code == 200 and rep.get("ok") is True and len(rep.get("entries") or []) == len(E) and len(rep.get("domains") or []) == 6 and rep.get("version") == doc.get("version"), (code, rep.get("ok"), len(rep.get("entries") or [])))
    gm = any(fn(None, "/api/glossary") and nm == "_route_get_glossary" for fn, nm in _routes._GET_ROUTES)
    chk("GET 路由表含 /api/glossary → _route_get_glossary", gm)
    chk("返回对象可直接 JSON 序列化（前端 fetch 用）", len(json.dumps(rep, ensure_ascii=False)) > 1000)

    print("\n[C] 1.2 三域分层静态 / 1.3 常用置顶钩子")
    src = lambda rel: (PROG / rel).read_text(encoding="utf-8")
    mainj = src("web/js/main.js"); glj = src("web/js/shared/glossary.js"); idx = src("web/index.html")
    chk("main.js import glossary.js；index 含 btnGlossary 菜单按钮", "glossary.js" in mainj and 'id="btnGlossary"' in idx and "参数词典" in idx)
    chk("glossary.js：参数词典 open/close、常用卡（常用参数（置顶））、收藏 localStorage、最近修改、待安装、按域检索",
        all(s in glj for s in ("export async function openGlossary", "export function closeGlossary", "glossaryCommonCard", "wt_glossary_favs", "wt_glossary_recent", "ui.text.11188", "ui.text.11189", "ui.text.11178")) and "data-gc-jump" in glj and "data-glossary-open" in glj)
    chk("glossary.js：未登记/暂无说明文案键存在（ui.text.11190）", "ui.text.11190" in glj)
    mu = src("web/js/shared-classic/ammo-utils.js"); am = src("web/js/pages/ammo.js"); pw = src("web/js/pages/power.js"); ae = src("web/js/pages/air-engine.js"); ar = src("web/js/pages/armor.js")
    chk("火力/弹药：导弹编辑器 基础参数 header + 高级折叠 + 风险提示 + 词典按钮；破片/命中/德马尔折叠带风险提示",
        all(s in mu for s in ("ui.text.11206", "ui.text.11207", "ui.text.11208", 'data-glossary-open="firepower"'))
        and all(s in am for s in ("ui.text.11206", "ui.text.11207", "ui.text.11209", 'data-glossary-open="firepower"')))
    chk("火力：ROCKET_FLDS 分层调整（explosiveMass/timeFire/force 归高级或基础正确）",
        "['explosiveMass','装药 explosiveMass','kg',0]" in src("web/js/legacy/03-app-main.js")
        and "['timeFire','动力段时长 timeFire','s',1]" in src("web/js/legacy/03-app-main.js")
        and "['force','推力 force','N',1]" in src("web/js/legacy/03-app-main.js")
        and "['loadFactorMax','可承受过载 loadFactorMax','G',0]" in src("web/js/legacy/03-app-main.js"))
    chk("动力：坦克动力页 基础参数 header + 高级折叠(射界/炮镜/传动/反算)含 </details> 风险提示；飞机发动机高级默认折叠",
        all(s in pw for s in ("ui.text.11206", "ui.text.11207", "ui.text.11210", 'data-glossary-open="power"', "</details>"))
        and ("<details class=\"fold\"><summary>${esc(I18N.t('ui.text.11207'))} · 发动机 / 质量" in ae) and "ui.text.11205" in ae and 'data-glossary-open="power"' in ae and "<details class=\"fold\" open><summary>${esc(I18N.t('ui.text.11207'))}" not in ae)
    chk("装甲：基础/高级说明条 + 词典按钮（现有厚度/质量/材质/HP 列保留）",
        all(s in ar for s in ("ui.text.11206", "ui.text.11207", 'data-glossary-open="armor"', "armorThickness", "armorQuality", "armorClass")))
    chk("三域 common 词条：firepower 8+、armor 4、power 4（马力/极速/推力/质量）",
        sum(1 for e in E if e["domain"] == "firepower" and e.get("common")) >= 8
        and [e["id"] for e in E if e["domain"] == "armor" and e.get("common")] == ["armorThickness", "armorQuality", "armorClass", "hp"]
        and [e["id"] for e in E if e["domain"] == "power" and e.get("common")] == ["horsePowers", "maxFwdSpeed", "thrustMax0", "EmptyMass"])

    print("\n[D] i18n 六语：11177–11211")
    ks = ["ui.text.%d" % n for n in range(11177, 11212)]
    ok = True; det = []
    for lg in ("zh", "zh-TW", "en", "ja", "ru", "ko"):
        d = json.loads((PROG / ("web/i18n/%s.json" % lg)).read_text(encoding="utf-8"))
        dj = (PROG / ("web/i18n/data-%s.js" % lg)).read_text(encoding="utf-8")
        miss = [k for k in ks if not str(d.get(k) or "").strip() or k not in dj]
        if miss: ok = False; det.append((lg, miss[:4]))
    chk("六语 JSON + data-*.js 都含 11177–11211（35 键，非空）", ok, det)

    print("\n==== " + ("全部通过" if not FAIL else ("失败 %d 项: %s" % (len(FAIL), FAIL))) + " ====")
    return 0 if not FAIL else 1

if __name__ == "__main__":
    sys.exit(main())
