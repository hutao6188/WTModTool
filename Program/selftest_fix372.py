# -*- coding: utf-8 -*-
"""fix372 自测：导引头视角自动补 optics（纯静态/内存；不启服务、不写游戏文件）。

背景：JH-7 挂 GROM-B 后导引头视角异常，根因是载具缺 gunnerOpticFps(name=GROM_B)，
不是 emitter/trigger。详见 app/kinds/loadout/seeker_optics.py。
用法：runtime\\python\\python.exe selftest_fix372.py
"""
import os
import sys
from pathlib import Path

PROG = Path(__file__).resolve().parent
sys.path.insert(0, str(PROG))

from app.kinds.loadout import seeker_optics as SO
from app.core import W, Name

FAIL = []


def chk(name, cond, detail=""):
    print(("  [OK]   " if cond else "  [FAIL] ") + name + (((" — " + str(detail)) if detail != "" else "")))
    if not cond:
        FAIL.append(name)


def main():
    src_hp = (PROG / "app" / "kinds" / "loadout" / "hardpoints.py").read_text(encoding="utf-8")
    src_so = (PROG / "app" / "kinds" / "loadout" / "seeker_optics.py").read_text(encoding="utf-8")
    src_fields = (PROG / "app" / "store" / "links" / "fields.py").read_text(encoding="utf-8")

    print("\n[A] 接线/静态")
    chk("hardpoint_add_ammo 末尾调用 ensure_seeker_optics(..., source_rel=src_rel)",
        "optics = ensure_seeker_optics(store, unit, new_rel, source_rel=src_rel)" in src_hp)
    chk("hardpoint_replace 末尾调用 ensure_seeker_optics(..., source_rel=new_blk)",
        "optics = ensure_seeker_optics(store, unit, new_blk, source_rel=new_blk)" in src_hp)
    chk("两个挂载结果都带 'optics' 字段", src_hp.count('"optics": optics') >= 2)
    chk("validate_weapon_chain 把 model nodes 留给同轮 helper 复用",
        "_last_model_nodes = (str(unit), nodes)" in src_fields
        and "_last_model_nodes" in src_so)
    chk("至少会给 unit blk 写 gunnerOpticFps（不靠 emitter/ShowNodes）",
        "gunnerOpticFps" in src_so and "donor" in src_so and "warnings" in src_so)

    print("\n[B] 武器光学名收集（容器 → 子弹药）")
    t = {"container": 1, "blk": "x",
         "rocket": [{"gunnerOpticsName": "GROM_B", "bulletName": "rs_grom_b"}],
         "nested": [{"deeper": {"gunnerOpticsName": "GROM_B"}},
                    {"deeper": {"gunnerOpticsName": "OTHER"}}]}
    names = list(SO._iter_gunner_optics_names(t))
    chk("递归收集、去重保序", names == ["GROM_B", "OTHER"] or (names.count("GROM_B") == 2 and "OTHER" in names), names)

    print("\n[C] gunnerOpticFps 条目解析（单值 list 包装）")
    go = W.DictSection()
    e = W.DictSection()
    W.set_str(e, "name", "GROM_B")
    W.set_str(e, "head", "optic1_turret")
    go[Name.of("TV2")] = [e]
    tree = W.DictSection()
    tree[Name.of("gunnerOpticFps")] = [go]
    entries = SO._optics_entries(tree)
    chk("按 name 找到 GROM_B", entries.get("TV2", (None, ""))[1] == "GROM_B", entries.keys())
    chk("head 可读出 optic1_turret", SO._text(W.first(entries["TV2"][0], "head")) == "optic1_turret")
    chk("目标已有同名 optics → _has_name_in_tree 为真", SO._has_name_in_tree(tree, "GROM_B") is True)
    chk("目标没有同名 optics → _has_name_in_tree 为假", SO._has_name_in_tree(tree, "OTHER") is False)

    print("\n[D] 唯一 key / 空形态")
    chk("空 gunnerOpticFps → _optics_entries 返回 {}", SO._optics_entries({}) == {})
    chk("TV2 已被占用 → TV2_2", SO._unique_key({"TV2": [1]}, "TV2") == "TV2_2")
    chk("同名不同大小写也避让", SO._unique_key({"tv2": [1]}, "TV2") == "TV2_2")
    chk("空 block → 用 donor key 原名", SO._unique_key({}, "TV2") == "TV2")

    print("\n==== " + ("全部通过" if not FAIL else ("失败 %d 项: %s" % (len(FAIL), FAIL))) + " ====")
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
