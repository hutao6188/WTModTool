# -*- coding: utf-8 -*-
"""schema 接线自测（task-16）：字段/参数的类型校验 + 越界夹紧 + 未声明放行。

两种模式：
  * 默认（本地纯函数）：直接测 app/schema 的 check_field / check_param / check_params；
  * --api-base http://127.0.0.1:88xx：额外走 /api/save 验"响应带 clamped"（需要实例已 ready）。

用法：python -B -X utf8 selftest_clamp.py [--api-base URL]
"""
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import app.schema as S  # noqa: E402

RESULTS = []


def ok(tag, msg=""):
    RESULTS.append(("PASS", tag, msg))


def fail(tag, msg):
    RESULTS.append(("FAIL", tag, msg))


# 12 个带 range+clamp 的字段：越界 → 夹紧到边界，且返回值就是夹紧值（"回读"在纯函数层等价）
FIELD_CASES = [
    ("damage_part_armor_thickness", 99999, 2000),
    ("damage_part_armor_quality", 99999, 10),
    ("damage_part_hp", 1e12, 1e9),
    ("damage_part_effective_thickness_max", 99999, 5000),
    ("weapon_shot_freq", 1e9, 100),
    ("weapon_reload_time", 1e9, 300),
    ("engine_horse_powers", 1e9, 100000),
    ("engine_max_rpm", 1e9, 20000),
    ("smoke_engine_radius", 1e6, 200),
    ("smoke_engine_effect_time", 1e6, 120),
    ("radar_weapon_targets_max", 1e6, 64),
    ("ammo_mod_req_modification", None, None),     # 占位：若该字段无 range 则跳过
]

PARAM_CASES = [
    ("air_simple", "maneuver", -999, 1),
    ("air_simple", "strongs" if False else "strength", 0.0001, 1),
    ("radar_simple", "searchRange", 999999, 1000),
    ("radar_simple", "scanPeriod", -1, 1),
    ("belt_mag", "bulletCount", 999999, 100000),
]


def check_fields():
    n = 0
    for fid, bad, want in FIELD_CASES:
        f = S.by_id(fid)
        if f is None or not (f.range and f.clamp):
            continue
        n += 1
        got, err, cl = S.check_field(fid, bad)
        if err:
            fail(fid, "越界应夹紧却报错：%s" % err)
            continue
        if abs(float(got) - float(want)) > 1e-9:
            fail(fid, "夹紧值不对：%r != %r" % (got, want))
            continue
        if not cl or cl.get("to") != got:
            fail(fid, "clamped 结构不对：%r" % (cl,))
            continue
        ok(fid, "越界 %r → 夹紧 %r" % (bad, got))
    # 未越界：值原样、无 clamped
    got, err, cl = S.check_field("damage_part_armor_thickness", 100)
    if err or cl or got != 100.0:
        fail("正常值不应变动", (got, err, cl))
    else:
        ok("正常值不变", "100 → 100")
    print("字段夹紧：%d 个带 range+clamp 的声明被验证" % n)


def check_params():
    for kind, name, bad, want in PARAM_CASES:
        got, err, cl = S.check_param(kind, name, bad)
        if err:
            fail("%s.%s" % (kind, name), "越界应夹紧却报错：%s" % err)
            continue
        if abs(float(got) - float(want)) > 1e-9:
            fail("%s.%s" % (kind, name), "夹紧值不对：%r != %r" % (got, want))
            continue
        if not cl or cl.get("param") != name or cl.get("to") != got:
            fail("%s.%s" % (kind, name), "clamped 结构不对：%r" % (cl,))
            continue
        ok("%s.%s" % (kind, name), "越界 %r → 夹紧 %r" % (bad, got))
    # 未声明的参数：放行（不能拒绝）
    got, err, cl = S.check_param("air_simple", "__undeclared__", 42)
    if err or cl or got != 42:
        fail("未声明参数应放行", (got, err, cl))
    else:
        ok("未声明参数放行", "air_simple.__undeclared__=42")
    # 类型不符：报错且含中文名
    got, err, cl = S.check_param("air_simple", "maneuver", "abc")
    if err and "机动性倍率" in err:
        ok("类型错误明确报错", err[:60])
    else:
        fail("类型错误应报错", (got, err, cl))
    # 批量：未声明键保留 + 声明键夹紧
    out, errs, cl = S.check_params("air_simple", {"maneuver": -999, "custom": 7})
    if errs or out.get("custom") != 7 or out.get("maneuver") != 1 or not cl:
        fail("check_params 批量", (out, errs, cl))
    else:
        ok("check_params 批量", "maneuver→1；custom 原样")


def check_field_for_path():
    for path in ("commonWeapons/Weapon{blk=x}/shotFreq",
                 "commonWeapons/Weapon{blk=x}/bullets"):
        f = S.field_for_path(path)
        if f is None:
            fail("field_for_path(%s)" % path, "没匹配到 FIELD")
        else:
            ok("field_for_path", "%s → %s" % (path, f.id))


def api_probe(base):
    def post(path, obj):
        req = urllib.request.Request(base + path, data=json.dumps(obj).encode(),
                                     method="POST", headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                return r.status, json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read().decode() or "{}")

    st, body = post("/api/save", {"changes": [
        {"kind": "air_simple", "unit": "me-262a-1a",
         "params": {"maneuver": 999, "stability": -999, "speed": 999, "strength": 0.0001}}]})
    cl = ((body.get("results") or [{}])[0] or {}).get("clamped")
    if st == 200 and cl:
        ok("HTTP air_simple clamped", json.dumps(cl, ensure_ascii=False)[:80])
    else:
        fail("HTTP air_simple clamped", "status=%s body=%s" % (st, json.dumps(body)[:160]))
    st, body = post("/api/save", {"changes": [
        {"kind": "radar_simple", "unit": "germ_flakpz_1a2_Gepard",
         "params": {"searchRange": 999999, "scanPeriod": -1, "sector": 99999,
                    "displayRange": -5, "targets": 9999}}]})
    cl = ((body.get("results") or [{}])[0] or {}).get("clamped")
    if st == 200 and cl:
        ok("HTTP radar_simple clamped", json.dumps(cl, ensure_ascii=False)[:80])
    else:
        fail("HTTP radar_simple clamped", "status=%s body=%s" % (st, json.dumps(body)[:160]))


def main(argv):
    base = None
    for i, a in enumerate(argv):
        if a == "--api-base" and i + 1 < len(argv):
            base = argv[i + 1]
    print("[selftest_clamp] schema 接线自测")
    check_fields()
    check_params()
    check_field_for_path()
    if base:
        api_probe(base.rstrip("/"))
    bad = [r for r in RESULTS if r[0] == "FAIL"]
    for lvl, tag, msg in RESULTS:
        print("  [%s] %-34s %s" % (lvl, tag, msg))
    print("汇总：通过 %d / 失败 %d" % (len(RESULTS) - len(bad), len(bad)))
    if bad:
        print("[selftest_clamp] 失败")
        return 1
    print("[selftest_clamp] 通过")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
