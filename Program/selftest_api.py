"""API 自测（HTTP）：读装甲 / 读弹药 / 批量改 / 弹种 / 弹夹 / lang / 新增弹种。

用法（先起 server.py）：
  F:\\WarThunderOffline\\runtime\\python\\python.exe selftest_api.py [--keep]
  --keep  不清理内存改动（默认测完 POST /api/reload 丢弃，不写盘不装机）
"""
import sys, os, json, urllib.request

BASE = "http://127.0.0.1:8850"
OUT = []
FAILS = []


def L(*a):
    s = " ".join(str(x) for x in a); OUT.append(s); print(s)


def check(name, cond, extra=""):
    """硬断言（历史教训：本脚本以前只打印不断言 → API 坏了也 exit 0 = 假绿）。"""
    print(("  [PASS] " if cond else "  [FAIL] ") + name
          + (("   " + str(extra)) if (extra and not cond) else ""))
    if not cond:
        FAILS.append(name)


def get(path):
    with urllib.request.urlopen(BASE + path, timeout=120) as r:
        return json.loads(r.read().decode("utf-8"))


def post(path, body):
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(BASE + path, data=data,
                                 headers={"Content-Type": "application/json; charset=utf-8"})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return json.loads(e.read().decode("utf-8"))


TIG = "germ_pzkpfw_vi_ausf_b_tiger_iih"
GEP = "germ_flakpz_1a2_Gepard"
KDA = "gamedata/weapons/groundmodels_weapons/35mm_oerlikon_kda_user_cannon.blk"

st = get("/api/status")
L(f"[status] ready={st['ready']} units={st['units']} version={st['version']} game={st['game']} py={st['python']}")
check("status.ready == true", st.get("ready") is True, st.get("ready"))
check("status.units > 3000", isinstance(st.get("units"), int) and st["units"] > 3000, st.get("units"))

units = get("/api/units")
kinds = {}
for u in units:
    kinds[u["kind"]] = kinds.get(u["kind"], 0) + 1
L(f"[units] {len(units)} 台 {kinds}")
check("units 列表长度与 status.units 一致", len(units) == st.get("units"),
      (len(units), st.get("units")))
check("units 记录含必要字段（id/name/kind）",
      all(isinstance(u.get("id"), str) and u.get("id") and isinstance(u.get("kind"), str)
          for u in units[:200]))

t = get("/api/tank/" + TIG)
L(f"[tank] {t['name']} parts={len(t['parts'])} groups={len(t['groups'])} "
  f"coreArmor={t['stats']['coreArmor']} zones={t['stats']['zones']} wpcost={t['wpcostKey']}")
check("tank 装甲板非空", len(t.get("parts") or []) > 0, len(t.get("parts") or []))
check("tank 分组非空", len(t.get("groups") or []) > 0, len(t.get("groups") or []))
rows = [p for p in t["parts"] if not p["internal"] and not p["nonArmor"]]
L(f"[tank] 默认过滤后可见 {len(rows)} 件；前 6 件：")
for p in rows[:6]:
    L(f"    [{p['zoneLabel']}] {p['group']}/{p['name']} thickness={p['thickness']} "
      f"quality={p['quality']} class={p['class']} max={p['max']} inheritedQ={p['inherited']['quality']}")

a = get("/api/ammo/" + GEP)
L(f"[ammo] {a['name']} weapons={len(a['weapons'])} wpcost={a['wpcostKey']}")
for w in a["weapons"]:
    L(f"    炮 {w['path']} 挂点×{len(w['mounts'])} stats={w['stats']}")
    for b in w["belts"]:
        L(f"      弹链 {b['id']:24s} kind={b['kind']:8s} 弹种={len(b['bullets'])} "
          f"ΣbulletCount={b['bulletCountSum']:4d} cart={b['bulletsCartridge']} mod={b['registered']}")

# ---------------- 写：装甲
r = post("/api/save", {"changes": [
    {"kind": "armor", "unit": TIG, "items": [
        {"group": "hull", "name": "body_front_dm", "thickness": 123, "quality": 33}]},
    {"kind": "armor_batch", "unit": TIG,
     "zones": {"front": 30, "side": 15, "top": 10, "bottom": 5},
     "skipNonArmor": True, "writeGroupDefaults": False},
]})
L(f"[save armor] ok={r['ok']} " + json.dumps(r["results"], ensure_ascii=False)[:220])
check("save armor ok", r.get("ok") is True, r.get("ok"))
t2 = get("/api/tank/" + TIG)
p = next(x for x in t2["parts"] if x["group"] == "hull" and x["name"] == "body_front_dm")
L(f"[验证] body_front_dm thickness={p['thickness']} quality={p['quality']}"
  f"（armor_batch 默认 field=armorQuality，把 front 的质量写成 30；厚度应保持上一步的 123）")
check("armor_batch 写质量生效（front quality 回读=30）", p["quality"] == 30, p["quality"])
check("armor_batch 未误改厚度（thickness 仍=123）", p["thickness"] == 123, p["thickness"])
# field=armorThickness 分支：批量写厚度
r = post("/api/save", {"changes": [
    {"kind": "armor_batch", "unit": TIG, "zones": {"front": 77},
     "skipNonArmor": True, "writeGroupDefaults": False, "field": "armorThickness"}]})
t3 = get("/api/tank/" + TIG)
p3 = next(x for x in t3["parts"] if x["group"] == "hull" and x["name"] == "body_front_dm")
check("armor_batch field=armorThickness 生效（front thickness 回读=77）",
      p3["thickness"] == 77, p3["thickness"])

# ---------------- 写：弹药
r = post("/api/save", {"changes": [
    {"kind": "bullet", "blk": KDA, "belt": "35mm_kda_HE", "index": 0,
     "fields": {"explosiveMass": 0.5, "mass": 0.6, "bulletCount": 200},
     "shatter": {"countPortion": 4.5, "useRealShatters": True,
                 "segments": [{"countPortion": 0.2, "penetrationScale": 1.5},
                              {"countPortion": 0.7, "radiusScale": 1.2}]},
     "hitpower": [["HitPower0m", [2, 400]]],
     "kinetic": {"demarrePenetrationK": 0.99}},
    {"kind": "belt_mag", "blk": KDA, "belt": "35mm_kda_HE", "bulletCount": 200,
     "bulletsCartridge": 800},
    {"kind": "ammo_count", "unit": GEP, "mod": "35mm_kda_HE", "ammoCount": 800, "maxCount": 10},
]})
L(f"[save ammo] ok={r['ok']} " + json.dumps(r["results"], ensure_ascii=False)[:260])
check("save ammo ok", r.get("ok") is True, r.get("ok"))
a2 = get("/api/ammo/" + GEP)
b = next(x for x in a2["weapons"][0]["belts"] if x["id"] == "35mm_kda_HE")
bl = b["bullets"][0]
L(f"[验证] 35mm_kda_HE ΣbulletCount={b['bulletCountSum']} cart={b['bulletsCartridge']} "
  f"ammoCount={b['mod']['ammoCount']} | #0 expl={bl['explosiveMass']} mass={bl['mass']} "
  f"bcount={bl['bulletCount']} cp={bl['shatter']['countPortion']} uRS={bl['shatter']['useRealShatters']} "
  f"seg0={bl['shatter']['segments'][0]['countPortion']}/{bl['shatter']['segments'][0]['penetrationScale']} "
  f"hp0={bl['hitpower'][0]} kinK={bl['kinetic'].get('demarrePenetrationK')}")
check("bullet 写入回读 explosiveMass=0.5", bl.get("explosiveMass") == 0.5, bl.get("explosiveMass"))
check("bullet 写入回读 mass=0.6", bl.get("mass") == 0.6, bl.get("mass"))
check("bullet 写入回读 bulletCount=200", bl.get("bulletCount") == 200, bl.get("bulletCount"))
check("belt_mag 写入回读 ΣbulletCount>0", (b.get("bulletCountSum") or 0) > 0, b.get("bulletCountSum"))

# ---------------- 写：新增弹种
r = post("/api/save", {"changes": [
    {"kind": "new_bullet", "blk": KDA, "unit": GEP, "source": "35mm_kda_HE",
     "newId": "35mm_kda_HE_user", "label": "35mm 自定义榴弹", "short": "自定HE",
     "bulletCount": 120, "addToBelt": "35mm_kda_APDS"}]})
L("[new_bullet section] " + json.dumps(r["results"], ensure_ascii=False)[:400])
check("new_bullet(section) 全部 ok",
      all(x.get("ok") for x in (r.get("results") or [])), r.get("results"))
r = post("/api/save", {"changes": [
    {"kind": "new_bullet", "blk": "gamedata/weapons/cannonMK108.blk", "unit": "me-262a-1a",
     "source": "mk_108_fighter_universal", "fromIndex": 0, "newId": "30mm_he_user",
     "label": "自定 30mm 榴弹", "short": "自定30", "bulletCount": 90}]})
L("[new_bullet bullet] " + json.dumps(r["results"], ensure_ascii=False)[:400])
check("new_bullet(bullet) 全部 ok",
      all(x.get("ok") for x in (r.get("results") or [])), r.get("results"))

a3 = get("/api/ammo/" + GEP)
nb = next((x for x in a3["weapons"][0]["belts"] if x["id"] == "35mm_kda_HE_user"), None)
if nb:
    L(f"[验证] 新弹链 35mm_kda_HE_user 弹种={len(nb['bullets'])} ΣbulletCount={nb['bulletCountSum']}")
check("新弹链 35mm_kda_HE_user 存在（回读）", nb is not None)
apds = next(x for x in a3["weapons"][0]["belts"] if x["id"] == "35mm_kda_APDS")
L(f"[验证] APDS 弹链现在 {len(apds['bullets'])} 发：" +
  ", ".join(f"#{x['i']}:{x['bulletName'] or x['bulletType']}({x['bulletCount']})" for x in apds["bullets"]))
check("APDS 弹链非空", len(apds.get("bullets") or []) > 0)
mk = get("/api/ammo/me-262a-1a")
mt = next((x for x in mk["weapons"] if "mk108" in (x["path"] or "").lower()), None)
check("me-262 mk108 武器条目存在", mt is not None)
if mt:
    bt = next((x for x in mt["belts"] if x["id"] == "mk_108_fighter_universal"), mt["belts"][0])
    L(f"[验证] me-262 mk108 弹链 {bt['id']} 共 {len(bt['bullets'])} 发：" +
      ", ".join(f"#{x['i']}:{x['bulletName'] or x['bulletType']}" for x in bt["bullets"]))

st = get("/api/status")
L("[dirty] " + json.dumps(st["dirty"], ensure_ascii=False))
check("改动已进入内存 dirty", bool(st.get("dirty")), st.get("dirty"))

if "--keep" not in sys.argv:
    rel = post("/api/reload", {})
    L("[reload] " + json.dumps(rel, ensure_ascii=False))
    check("reload 复位成功", rel.get("ok") is True, rel)

log_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "selftest_api.txt")
with open(log_path, "w", encoding="utf-8") as f:
    f.write("\n".join(OUT))
print("DONE ->", log_path)
print("RESULT:", "ALL PASS" if not FAILS else ("FAILED %d: %s" % (len(FAILS), " / ".join(FAILS))))
sys.exit(0 if not FAILS else 1)
