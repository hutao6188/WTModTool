# -*- coding: utf-8 -*-
"""P1-2 回归：序列化往返校验（fixture 测试）。

规则 #2：裸 `{}`（空节）在序列化时会被静默丢弃（内存回读正常、digest 自检也过），
所以装机前必须「序列化 → 重新解析 → 逐路径比对」。这里验证：
  1. 真实载具/武器 blk 往返无损（0 处差异）
  2. 空节（DictSection()）会被检查出来，且指出路径
  3. 手工小树（标量/字符串/嵌套列表/多值类型）往返无损

用法：python selftest_roundtrip.py     （不需要服务、不写任何游戏文件）
"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wtlib as W
from blk.types import Name, Str, Float, DictSection

fails = []


def check(name, cond, extra=""):
    print(("  PASS  " if cond else "  FAIL  ") + name + ("   " + str(extra) if extra else ""))
    if not cond:
        fails.append(name)


def t_roundtrip(name, tree):
    raw = W.enc(tree)
    diffs = W.roundtrip_diffs(tree, raw)
    check(name, diffs == [], ("差异 " + repr(diffs[:3])) if diffs else "")


print("=== 1) 真实 blk 往返无损 ===")
pkg = W.Package("aces", W.ACES)
pkg.open()
loaded = 0
for rel in ("gamedata/units/tankmodels/germ_pzkpfw_35t.blk",
            "gamedata/units/tankmodels/ussr_t_80u.blk",
            "gamedata/weapons/rocketguns/us_hydra_70_m247.blk"):
    r = pkg.resolve(rel)
    if not r:
        print("  跳过（不存在）：", rel)
        continue
    tree = pkg.load(r)
    loaded += 1
    t_roundtrip("往返无损：" + rel.rsplit("/", 1)[-1], tree)
# 防"假绿"：3 个真实样本全跳过（归档/路径变了）时不能报通过
check("至少载入 1 个真实 blk 样本（防全跳过假绿）", loaded > 0, "loaded=%d" % loaded)

print()
print("=== 2) 检查器能检出「打包后丢了内容」===")
# 说明：当前 blk-tool 版本里，空 DictSection 会被保留；真正会「静默丢弃」的是
# **普通 dict 节点**（规则 #2），而它现在会直接抛 AttributeError（不是静默）。
# 所以这里验证检查器本身：拿「多一个字段的树」和「少一个字段的序列化字节」比，
# 必须报出差异并指出路径 —— 这才是装机前拒装的闸门。
rel = pkg.resolve("gamedata/units/tankmodels/germ_pzkpfw_35t.blk")
tree = pkg.load(rel)
base_raw = W.enc(tree)
extra = W.copy.deepcopy(tree)
extra[W.Name.of("__selftest_extra_field__")] = [W.Float.of(123.0)]
diffs = W.roundtrip_diffs(extra, base_raw)
check("多出来的字段被检出", bool(diffs), "%d 处差异" % len(diffs))
check("差异里指出了路径", any("__selftest_extra_field__" in d[0] for d in diffs),
      repr([d[0] for d in diffs[:3]]))
check("正常字段不误报",
      not any(d[0].startswith("/hull") or d[0].startswith("/commonWeapons") for d in diffs),
      repr([d[0] for d in diffs[:3]]))

print()
print("=== 3) 手工小树：标量 / 字符串 / 嵌套列表 / 多值类型 ===")
small = DictSection({
    Name.of("hp"): [Float.of(1200.5)],
    Name.of("name"): [Str.of("自测")],
    Name.of("list"): [DictSection({Name.of("a"): [Float.of(1.0)], Name.of("b"): [Float.of(2.0)]}),
                      DictSection({Name.of("a"): [Float.of(3.0)], Name.of("b"): [Float.of(4.0)]})],
    Name.of("vec"): [W.Float3.of((1.5, 2.5, 3.5))],
})
t_roundtrip("手工小树往返无损", small)

print()
pkg.close()
print("RESULT:", "ALL PASS" if not fails else "FAILED: " + " / ".join(fails))
sys.exit(0 if not fails else 1)
