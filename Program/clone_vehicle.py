# -*- coding: utf-8 -*-
"""克隆一台载具（新载具开发手册 §10 阶段 1：复制现有载具，共用模型/预设/dm 映射）。

默认 dry-run：只在内存里做改动并打印「将写入哪些成员 + 自检引用」，不碰磁盘/游戏。
加 --apply 才真正备份 + 装机（要求游戏已退出，工具会自动备份 vromfs 到 work/_before-*）。

用法：
    python clone_vehicle.py a5m4 my_fighter --name-cn "我的战斗机" --name-en "My Fighter"
    python clone_vehicle.py a5m4 my_fighter --apply
"""
import argparse
import copy
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wtlib as W


def find_in_shop(shop, unit):
    """返回 (nation, kind, range_node) —— unit 当前在科技树里的位置。"""
    for nation_k, cat in shop.items():
        nation = str(nation_k)
        cats = cat[0] if isinstance(cat, list) else cat
        for kind in ("aviation", "helicopters", "army"):
            kv = cats.get(W.Name.of(kind))
            if not kv:
                continue
            kv = kv[0] if isinstance(kv, list) else kv
            ranges = kv.get(W.Name.of("range"))
            if not ranges:
                continue
            ranges = list(ranges) if isinstance(ranges, (list, tuple)) else [ranges]
            for r in ranges:
                if W.Name.of(unit) in r:
                    return nation, kind, r
    return None


def clone(src, new, name_cn, name_en, apply):
    assert new == new.lower(), "新 id 必须全小写（引擎按小写匹配文件）"
    aces = W.Package("aces", W.ACES)
    char = W.Package("char", W.CHAR)
    lang = W.Package("lang", W.LANG)
    for p in (aces, char, lang):
        p.open()
    W.refresh_rel_cache(aces)

    report = {"src": src, "new": new}

    # ---- 1) aces：主 blk + fm + performance 三件套（共用模型与 dm 映射，内部引用不动）
    added_aces = []
    for sub in ("", "fm/", "performance/"):
        rel = "gamedata/flightmodels/%s%s.blk" % (sub, src)
        if rel.lower() not in aces._lower:
            continue  # 没有 performance 文件也没关系
        tree = aces.load(rel)
        new_rel = "gamedata/flightmodels/%s%s.blk" % (sub, new)
        aces.put_new(new_rel, copy.deepcopy(tree))
        added_aces.append(new_rel)
    report["aces_new"] = added_aces

    # 自检：新主 blk 的 model/type/预设引用保持原样
    main_new = aces.load("gamedata/flightmodels/%s.blk" % new)
    report["model"] = W.gvt(main_new, "model")
    report["type"] = W.gvt(main_new, "type")
    wp = main_new.get(W.Name.of("weapon_presets"))
    wp = wp[0] if isinstance(wp, list) else wp
    report["presets"] = [W.gvt(p, "name") for p in W.all_of(wp, "preset")]

    # ---- 2) wpcost：复制 <src> 条目，清连锁解锁，reqExp=0（立即可研发）
    wpcost = char.load("config/wpcost.blk")
    if W.Name.of(new) in wpcost:
        raise RuntimeError("wpcost 里已有 %s" % new)
    src_entry = wpcost[W.Name.of(src)][0]
    entry = copy.deepcopy(src_entry)
    for k in list(entry.keys()):
        if str(k).startswith("needBuyToOpenNextInTier"):
            del entry[k]
    W.set_int(entry, "reqExp", 0)
    wpcost[W.Name.of(new)] = [entry]
    char.put("config/wpcost.blk", wpcost)
    report["wpcost_rank"] = W.gv(entry, "rank")
    report["wpcost_country"] = W.gvt(entry, "country")
    report["wpcost_class"] = W.gvt(entry, "unitClass")

    # ---- 3) shop：插到母本所在国家/类别的同一 rank 段里（排在母本之后）
    shop = char.load("config/shop.blk")
    hit = find_in_shop(shop, src)
    if hit is None:
        raise RuntimeError("shop 里找不到 %s" % src)
    nation, kind, target_range = hit
    src_shop_entry = target_range[W.Name.of(src)][0]
    target_range[W.Name.of(new)] = [copy.deepcopy(src_shop_entry)]
    char.put("config/shop.blk", shop)
    report["shop_at"] = "%s/%s" % (nation, kind)

    # ---- 3.5) unittags：单位标签表（含 visibleBaseTag/hangar_place/type/tags）。
    # 没有它，游戏原生 is_default_aircraft()/isVisibleInTechTree() 判不可见 → 科技树不显示。
    unittags = char.load("config/unittags.blk")
    if W.Name.of(new) not in unittags:
        if W.Name.of(src) not in unittags:
            raise RuntimeError("unittags.blk 里找不到 %s（母本缺标签，无法克隆）" % src)
        unittags[W.Name.of(new)] = [copy.deepcopy(unittags[W.Name.of(src)][0])]
        char.put("config/unittags.blk", unittags)
        report["unittags"] = "cloned"
    else:
        report["unittags"] = "exists"

    # ---- 4) lang：units.csv 的 <id>_shop/_0/_1/_2 四行
    rows, bom = W.lang_rows(lang, "lang/units.csv")
    lang_keys = []
    for suf in ("_shop", "_0", "_1", "_2"):
        nk = new + suf
        rows.append(W.lang_clone_row(rows, src + suf, nk, name_en, name_cn))
        lang_keys.append(nk)
    text = "\r\n".join(rows) + "\r\n"
    lang.put("lang/units.csv", (b"\xef\xbb\xbf" if bom else b"") + text.encode("utf-8"))
    report["lang_keys"] = lang_keys

    # ---- 报告
    print("=" * 70)
    print("克隆 %s -> %s" % (src, new))
    print("  aces 新增成员:")
    for p in added_aces:
        print("    + %s" % p)
    print("  模型引用 model=%r  type=%r" % (report["model"], report["type"]))
    print("  共用挂载预设:", report["presets"])
    print("  wpcost: rank=%s country=%s class=%s" % (
        report["wpcost_rank"], report["wpcost_country"], report["wpcost_class"]))
    print("  shop 位置:", report["shop_at"])
    print("  unittags:", report["unittags"])
    print("  lang 新增键:", lang_keys)
    print("  各容器待写入成员数: aces=%d char=%d lang=%d" % (
        len(aces.dirty()), len(char.dirty()), len(lang.dirty())))

    # 自检：三处都能解析到新 id
    ok = True
    for rel in added_aces:
        if aces.resolve(rel) is None:
            print("  [FAIL] aces 解析不到 %s" % rel)
            ok = False
    if W.Name.of(new) not in char.load("config/wpcost.blk"):
        print("  [FAIL] wpcost 没有 %s" % new)
        ok = False
    hit2 = find_in_shop(char.load("config/shop.blk"), new)
    if hit2 is None:
        print("  [FAIL] shop 没有 %s" % new)
        ok = False
    if W.Name.of(new) not in char.load("config/unittags.blk"):
        print("  [FAIL] unittags 没有 %s" % new)
        ok = False
    print("  自检:", "全部通过" if ok else "有问题")

    if not apply:
        print("\n[dry-run] 未装机。确认无误后加 --apply 真正写入游戏。")
        return report

    print("\n开始装机（自动备份 + 重打包 + 完整性校验）……")
    inst = W.Installer([aces, char, lang], tag="clone-%s" % new)
    rep = inst.run()
    print("装机 ok=%s" % rep["ok"])
    print("备份:", rep["backup"])
    print("sha:", rep["sha"])
    integ = rep.get("integrity")
    if integ:
        print("完整性: [OK]%d 异常%d" % (integ["ok_lines"], integ["bad_lines"]))
    if rep.get("error"):
        print("错误:", rep["error"])
    for s in rep["steps"]:
        print("  ·", s)
    return report


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("src", nargs="?", default="a5m4")
    ap.add_argument("new", nargs="?", default="my_fighter")
    ap.add_argument("--name-cn", default="我的战斗机")
    ap.add_argument("--name-en", default="My Fighter")
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    clone(a.src, a.new, a.name_cn, a.name_en, a.apply)
