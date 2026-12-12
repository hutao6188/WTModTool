# -*- coding: utf-8 -*-
"""P2-5 回归：火控开关 & ECM/IRCM 注入→删除（v3.3.7 两个修复的自动化覆盖）。

覆盖玩家报过的两个「关了开不回来 / 关不掉」：
  1. 飞机火控计算机：off → on（s‌u-30SM2）
  2. 坦克 ECM/IRCM：注入 → 删除（tank）
再顺带验证设备块回读（iced ircm/fire_control/auto_track/radar）不丢。

全程只在内存里改（Store.apply），**不写盘、不装机**；跑完丢弃改动。
用法：python selftest_avionics.py
"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import server

fails = []


def check(name, cond, extra=""):
    print(("  PASS  " if cond else "  FAIL  ") + name + ("   " + str(extra) if extra else ""))
    if not cond:
        fails.append(name)


S = server.STORE
S.boot()
if not S.ready:
    print("服务未就绪：", S.err)
    sys.exit(2)

AIR = "su_30sm2"
TANK = "germ_pzkpfw_35t"


def apply_one(ch):
    rep = S.apply({"changes": [ch]})
    return rep["results"][0]


def cleanup():
    for rel in list(S.aces.edited):
        S.aces.edited.pop(rel, None)
        S.aces._trees.pop(rel, None)


print("=== 1) 飞机火控计算机：关 → 开（玩家报过「关了显示未选型号，开不回来」）===")
fc_on = S.avionics_page(AIR)["fireControl"]["equipped"]
if fc_on:
    r = apply_one({"kind": "avionics", "unit": AIR, "key": "fire_control", "on": False})
    check("关掉火控成功", bool(r.get("ok")), r.get("error"))
    check("关掉后 equipped=false", S.avionics_page(AIR)["fireControl"]["equipped"] is False, "")
    r = apply_one({"kind": "avionics", "unit": AIR, "key": "fire_control", "on": True})
    check("再打开成功（不是未选型号）", bool(r.get("ok")), r.get("error"))
    check("再打开后 equipped=true", S.avionics_page(AIR)["fireControl"]["equipped"] is True, "")
else:
    r = apply_one({"kind": "avionics", "unit": AIR, "key": "fire_control", "on": True})
    check("注入火控成功", bool(r.get("ok")), r.get("error"))
    check("注入后 equipped=true", S.avionics_page(AIR)["fireControl"]["equipped"] is True, "")
    r = apply_one({"kind": "avionics", "unit": AIR, "key": "fire_control", "on": False})
    check("删除火控成功", bool(r.get("ok")), r.get("error"))
    check("删除后 equipped=false", S.avionics_page(AIR)["fireControl"]["equipped"] is False, "")
cleanup()

print()
print("=== 2) ECM / IRCM：注入 → 删除 → 再注入（玩家报过「关不掉」）===")
# ECM/IRCM 是**航空航电**（走 avionics 的 counterMeasures），用飞机测。
for key in ("ecm", "ircm"):
    r = apply_one({"kind": "avionics", "unit": AIR, "key": key, "on": True, "params": None})
    check("%s 注入成功" % key, bool(r.get("ok")), str(r.get("error"))[:80])
    av = S.avionics_page(AIR)
    check("%s 注入后 equipped=true" % key, bool((av.get(key) or {}).get("equipped")), "")
    r = apply_one({"kind": "avionics", "unit": AIR, "key": key, "on": False})
    check("%s 删除成功" % key, bool(r.get("ok")), str(r.get("error"))[:80])
    av = S.avionics_page(AIR)
    check("%s 删除后 equipped=false" % key, not (av.get(key) or {}).get("equipped"), "")
    r = apply_one({"kind": "avionics", "unit": AIR, "key": key, "on": True, "params": None})
    check("%s 再注入成功（可反复开关）" % key, bool(r.get("ok")), str(r.get("error"))[:80])
    cleanup()

print("=== 3) 设备块回读：ircm / fire_control / auto_track / radar（ATF09 类 bug）===")
import devices as DEV
skipped = []
tested = []
for key in ("ircm", "fire_control", "auto_track", "radar"):
    r = apply_one({"kind": "devices", "unit": TANK, "key": key, "on": True})
    if not r.get("ok"):
        print("  （跳过 %s：%s）" % (key, str(r.get("error"))[:60]))
        skipped.append(key)
        cleanup()
        continue
    tested.append(key)
    kind, rel = S.unit_rel(TANK)
    t = S.aces.load(rel)
    check("%s 注入后 equipped 回读为 true" % key, bool(DEV.equipped(t, key)), DEV.detail(t, key))
    r = apply_one({"kind": "devices", "unit": TANK, "key": key, "on": False})
    t = S.aces.load(rel)
    check("%s 删除后 equipped 回读为 false" % key, not bool(DEV.equipped(t, key)), "")
    cleanup()
# 防"假绿"：4 个设备 key 全被跳过（数据/接口变了）时不能报通过
check("设备块回读：至少 1 个 key 真正测到（防全跳过假绿）",
      len(tested) > 0, "tested=%s skipped=%s" % (tested, skipped))

print()
print("RESULT:", "ALL PASS" if not fails else "FAILED: " + " / ".join(fails))
sys.exit(0 if not fails else 1)
