# -*- coding: utf-8 -*-
"""kind 域：armor（7 个）—— 从 server.py 的 Store._kind_* 机械搬出。

由 tools/split_backend.py 生成（阶段 B），勿手改。重新生成：
    python tools/split_backend.py --phase B --domain armor
"""
from ..registry import register_kind
from ..services import for_kind
from .. import schema as _schema  # task-20：BLOCK 整块增删统一入口
from ..core import (_set_float_checked, _set_int_checked, _set_str_checked, _set_bool_checked)  # task-16：字段写入过 schema 校验
from ..core import (
    Name, W,
)


@register_kind('armor', groups=('armor',), needs=('pkg', 'unit'))
def armor(store, ch):
    svc = for_kind(store, ('pkg', 'unit'), 'armor')
    rel, t = svc.unit.tree(ch["unit"])
    dmg = W.first(t, "DamageParts")
    n = 0
    for it in ch.get("items") or []:
        # P1-3：容器里的部件名带前缀（submodule/ex_armor_01_dm），按 "/" 逐级定位
        p = W.damage_part_node(dmg, it["group"], it["name"])
        # fix368：「装甲质量」不再写 armorQuality —— 实测这版游戏坦克装甲件不读它
        # （80 台/6092 块装甲：armorQuality 0 块；真正有的是 genericArmorQuality / cumulativeArmorQuality /
        #  armorEffectiveThicknessMax）。写这两条系数才是游戏算「等效装甲厚度」用的（KE 动能 / CE 化学能）。
        if it.get("quality") not in (None, ""):
            _qv = float(it["quality"])
            _set_float_checked(p, "genericArmorQuality", _qv)
            _set_float_checked(p, "cumulativeArmorQuality", _qv)
        for f, key in (("thickness", "armorThickness"),
                       ("max", "armorEffectiveThicknessMax"), ("hp", "hp"),
                       ("ke", "genericArmorQuality"), ("ce", "cumulativeArmorQuality"),
                       ("keEra", "kineticProtectionEquivalent"), ("ceEra", "cumulativeProtectionEquivalent")):
            if it.get(f) not in (None, ""):
                _set_float_checked(p, key, float(it[f]))
        if it.get("class"):
            _set_str_checked(p, "armorClass", it["class"])
        n += 1
    svc.pkg.aces.put(rel, t)
    return {"wrote": n, "blk": rel}


@register_kind('armor_group', groups=('armor',), needs=('pkg', 'unit'))
def armor_group(store, ch):
    svc = for_kind(store, ('pkg', 'unit'), 'armor_group')
    rel, t = svc.unit.tree(ch["unit"])
    dmg = W.first(t, "DamageParts")
    g = W.first(dmg, ch["group"])
    if not isinstance(g, dict):
        raise KeyError(f"分组不存在 {ch['group']}")
    # fix368：同 armor —— 「质量」写 genericArmorQuality + cumulativeArmorQuality（armorQuality 游戏不读）
    if ch.get("quality") not in (None, ""):
        _qv = float(ch["quality"])
        _set_float_checked(g, "genericArmorQuality", _qv)
        _set_float_checked(g, "cumulativeArmorQuality", _qv)
    for f, key in (("thickness", "armorThickness"),
                   ("max", "armorEffectiveThicknessMax"), ("hp", "hp"),
                   ("ke", "genericArmorQuality"), ("ce", "cumulativeArmorQuality"),
                   ("keEra", "kineticProtectionEquivalent"), ("ceEra", "cumulativeProtectionEquivalent")):
        if ch.get(f) not in (None, ""):
            _set_float_checked(g, key, float(ch[f]))
    if ch.get("class"):
        _set_str_checked(g, "armorClass", ch["class"])
    svc.pkg.aces.put(rel, t)
    return {"blk": rel}


@register_kind('armor_rematerial', groups=('armor',), needs=('pkg', 'unit'))
def armor_rematerial(store, ch):
    """把载具 DamageParts 的一个材质分组改名为目标材质（游戏按「分组名」读材质，不是 armorClass）。
    「蒙皮换材质」用：dural → steel_tank_armor 这类。merge=true 时并入同名目标组。
    payload: {unit, group:"dural", material:"steel_tank_armor", merge:true}"""
    svc = for_kind(store, ('pkg', 'unit'), 'armor_rematerial')
    rel, t = svc.unit.tree(ch["unit"])
    dmg = W.first(t, "DamageParts")
    src = str(ch.get("group") or "").strip()
    dst = str(ch.get("material") or "").strip()
    if not src or not dst:
        raise KeyError("需要 group 与 material")
    if not isinstance(dmg, dict) or W.first(dmg, src) is None:
        raise KeyError(f"分组不存在 {src}")
    if src == dst:
        return {"blk": rel, "from": src, "to": dst, "moved": 0}
    src_node = W.first(dmg, src)
    dst_node = W.first(dmg, dst)
    if dst_node is not None and not bool(ch.get("merge")):
        raise KeyError(f"目标组 {dst} 已存在（要并入请传 merge=true）")
    # 组级 armorClass 是历史误写（游戏不读），改名/并入时一并清掉
    if isinstance(src_node, dict):
        src_node.pop(Name.of("armorClass"), None)
    moved = 0
    if dst_node is None:
        dmg[Name.of(dst)] = src_node
        del dmg[Name.of(src)]
        moved = len(src_node.keys()) if isinstance(src_node, dict) else 1
    else:
        if not isinstance(src_node, dict) or not isinstance(dst_node, dict):
            raise KeyError(f"源组 {src} 或目标组 {dst} 不是分组")
        for k in list(src_node.keys()):
            if Name.of(k) in dst_node:
                raise KeyError(f"部件名冲突：{dst}/{k}")
            dst_node[Name.of(k)] = src_node[k]
            moved += 1
        del dmg[Name.of(src)]
    svc.pkg.aces.put(rel, t)
    return {"blk": rel, "from": src, "to": dst, "moved": moved}


@register_kind('armor_batch', groups=('armor',), needs=('pkg', 'unit'))
def armor_batch(store, ch):
    """按部位批量改装甲：front/side/top/bottom 四组数值。

    payload（见 docs/README.md 的接口清单）：
        {"kind":"armor_batch","unit":"...","zones":{"front":20,"side":12,"top":8,"bottom":4},
         "skipNonArmor":true,"writeGroupDefaults":false,"field":"armorQuality"}
    `field` 默认 armorQuality；填 "armorThickness" 则批量改厚度。
    只写 DamageParts 里的装甲叶子（与 armor / armor_group 同一层，不涉及改装件 effects 层）。

    历史说明：这个 kind 在 docs/README.md 里一直是公开接口，但某次补丁把实现体误写成了
    前一个方法 return 之后的死代码（没有 def 行），导致一直是「未知改动类型 armor_batch」。
    本次重构收尾按文档恢复。
    """
    svc = for_kind(store, ('pkg', 'unit'), 'armor_batch')
    rel, t = svc.unit.tree(ch["unit"])
    zones = {z: float(v) for z, v in (ch.get("zones") or {}).items() if v not in (None, "")}
    if not zones:
        raise KeyError("四组数值都空着")
    r = W.apply_armor_batch(t, zones,
                            skip_non_armor=bool(ch.get("skipNonArmor", True)),
                            write_group_defaults=bool(ch.get("writeGroupDefaults", False)),
                            field=ch.get("field") or "armorQuality")
    svc.pkg.aces.put(rel, t)
    return {"blk": rel, **r}


@register_kind('armorclass_mix', groups=('armor',), needs=('pkg',))
def armorclass_mix(store, ch):
    """复合材质（armorclasses.blk 里没有 armorThickness/armorThrough、只有成分比例的类，
        如 `c_dural3 = {dural:0.9, dural3:0.1}`）的成分比例可调。

        payload: {name:"c_dural3", mix:{"dural":"0.9","dural3":"0.1"}}
        ⚠ 等效厚度是**按这些比例合成的**：改比例会直接改变抗穿/等效换算（不是改显示值）。
        **全局生效**：所有用该复合材质的飞机/载具一起变。只写真实存在的成分键（不新建）。
        """
    svc = for_kind(store, ('pkg',), 'armorclass_mix')
    name = str(ch.get("name") or "").strip()
    if not name:
        raise KeyError("缺复合材质名")
    rel = svc.pkg.aces.resolve(W.AIR_ARMORCLASS)
    if not rel:
        raise KeyError(f"找不到 {W.AIR_ARMORCLASS}")
    ac = svc.pkg.aces.load(rel)
    node = W.first(ac, name)
    if not isinstance(node, dict):
        raise KeyError(f"材质库没有 {name}")
    wrote, skipped = [], []
    for comp, raw in (ch.get("mix") or {}).items():
        if raw in (None, ""):
            continue
        try:
            v = float(raw)
        except Exception:
            raise KeyError("%s.%s 不是有效数字：%s" % (name, comp, raw))
        if v <= 0 or v > 100:
            raise KeyError("%s.%s 超出合理范围 0~100：%s" % (name, comp, raw))
        if W.first(node, comp) is None:
            skipped.append(str(comp))      # 不新建成分键（会破坏等效合成）
            continue
        _set_float_checked(node, comp, v)
        wrote.append("%s=%s" % (comp, v))
    if not wrote:
        raise KeyError("没有可写的成分（成分键必须已存在：%s）" % ("、".join(skipped) or "mix 为空"))
    svc.pkg.aces.put(rel, ac)
    return {"blk": rel, "name": name, "wrote": wrote, "skipped": skipped, "global": True}


@register_kind('era_batch', groups=('armor',), needs=('pkg', 'unit'))
def era_batch(store, ch):
    """批量调整 ERA 爆反：**只写 `armorThickness`（实际防护来源）**。

        实测（exp7_t）：T-90A 首上 thickness 20→200 ⇒ 抗破 400→~2000、抗穿 300→650；
        而 `kineticProtectionEquivalent`/`cumulativeProtectionEquivalent` 只影响 X-ray 显示，
        用户明确不要显示值 ⇒ **不再写、也不换算 KE/CE**（旧 ke/ce 参数忽略并在返回里标注废弃）。
        参数：{unit, groups[], thickness}（hp/stopChance/shatters 仍保留为可选的高级字段）。
        """
    svc = for_kind(store, ('pkg', 'unit'), 'era_batch')
    rel, t = svc.unit.tree(ch["unit"])
    dmg = W.first(t, "DamageParts")
    wrote = []
    thickness = {}
    for gname in (ch.get("groups") or []):
        g = W.first(dmg, gname)
        if not isinstance(g, dict):
            continue
        if ch.get("thickness") not in (None, ""):
            try:
                v = float(ch["thickness"])
            except Exception:
                raise KeyError("thickness 不是有效数字：%s" % ch.get("thickness"))
            if v < 0:
                raise KeyError("thickness 不能为负")
            _set_float_checked(g, "armorThickness", v)
            wrote.append(f"{gname}/armorThickness")
            thickness[gname] = v
        for f, key in (("hp", "hp"), ("stopChance", "stopChanceOnDeadPart")):
            if ch.get(f) not in (None, ""):
                try:
                    hv = float(ch[f])
                except Exception:
                    raise KeyError("%s 不是有效数字：%s" % (key, ch[f]))
                if hv < 0:
                    raise KeyError("%s 不能为负" % key)
                if W.first(g, key) is not None:
                    _set_float_checked(g, key, hv)
                    wrote.append(f"{gname}/{key}")
        if ch.get("shatters") is not None and W.first(g, "createSecondaryShatters") is not None:
            _set_bool_checked(g, "createSecondaryShatters", bool(ch["shatters"]))
            wrote.append(f"{gname}/createSecondaryShatters")
    if not wrote:
        raise KeyError("没有可写的 ERA 组（厚度/hp/停止概率/二次破片 至少填一项）")
    svc.pkg.aces.put(rel, t)
    out = {"blk": rel, "wrote": wrote, "thickness": thickness,
           "note": "实际防护由 armorThickness（厚度）决定；KE/CE 显示值已废弃，不再写入。"}
    if ch.get("ke") not in (None, "") or ch.get("ce") not in (None, ""):
        out["deprecated"] = ["ke", "ce"]
        out["deprecatedNote"] = ("KE/CE（kineticProtectionEquivalent/cumulativeProtectionEquivalent）"
                                     "只影响 X-ray 显示、不影响实际防护，已忽略。")
    return out


@register_kind('era_armor_decor', groups=('armor',), needs=('lang', 'pkg'))
def era_armor_decor(store, ch):
    """装饰品爆反装甲化（路 A）：复制一个装饰品 blk，把它的 DamageParts 换成**真 ERA 字段**
        （armorClass=ERA_K_V + KE/CE + 等效厚度上限 + genericDamageMult + hp + stopChance），
        再登记进 char:config/attachable.blk（可贴/可买）与 lang:unlocks_attachables.csv（显示名）。

        为什么路 A 可行：装饰品的 DamageParts 本来就是**真伤害部件**（官方 489/489 个 attachable
        都带 armorClass+armorThickness），只是没带 ERA 专属字段；ERA 的防护就是同一层节点上的
        kineticProtectionEquivalent / cumulativeProtectionEquivalent / *EffectiveThicknessMax。

        8 槽上限说明（不在本 kind 里改）：客户端 `decoratorbasetype.nut` 的
        ATTACHABLES.getMaxSlots() = native get_max_num_attachables_slots()，引擎里**没有**
        set_allowed_attachables_count（只有 decals 有），所以脚本/数据层改不动 8。
        本 kind 用 `multi` 提供替代：**一次贴 = N 块爆反**（同一 attachable 里复制 N 份
        DamageParts 部件），8 槽 × N 即可等效突破。
        """
    svc = for_kind(store, ('lang', 'pkg'), 'era_armor_decor')
    unit = str(ch.get("unit") or "")  # 仅用于日志，attachable 是全局的
    src_id = str(ch.get("srcId") or "decor_era_kontakt_1").strip()
    new_id = str(ch.get("newId") or "decor_era_kontakt_1_armor").strip().lower()
    if not new_id or "/" in new_id:
        raise KeyError("newId 非法")
    try:
        ke = float(ch.get("ke") if ch.get("ke") not in (None, "") else 120)
        ce = float(ch.get("ce") if ch.get("ce") not in (None, "") else 450)
        hp = float(ch.get("hp") if ch.get("hp") not in (None, "") else 250)
        mass = float(ch.get("mass") if ch.get("mass") not in (None, "") else 45)
        limit = int(float(ch.get("limit") if ch.get("limit") not in (None, "") else 30))
        multi = int(float(ch.get("multi") if ch.get("multi") not in (None, "") else 1))
    except Exception as e:
        raise KeyError("数值字段非法：%s" % e)
    if multi < 1 or multi > 64:
        raise KeyError("multi 需在 1~64")
    label = str(ch.get("label") or "ERA Kontakt-1 (armored)")

    # ---- ① aces：复制装饰品 blk，换 DamageParts 为 ERA 规格 ----
    src_rel = svc.pkg.aces.resolve("gamedata/attachables/%s.blk" % src_id)
    if not src_rel:
        raise KeyError("母体装饰品不存在：%s" % src_id)
    tree = W.copy.deepcopy(svc.pkg.aces.load(src_rel))
    dp = W.first(tree, "DamageParts")
    if not isinstance(dp, dict):
        raise KeyError("母体没有 DamageParts：%s" % src_id)
    body = W.first(dp, "body")
    if not isinstance(body, dict):
        # 没有 body 就借一个（deepcopy 真实节点，绝不能裸 {}）
        raise KeyError("母体 DamageParts 没有 body 节点")
    # ERA 规格（数值与真爆反 T-90A era_hull_front 对齐：armorClass/KE/CE/厚度/hp/倍率/停止概率）
    _set_str_checked(body, "armorClass", "ERA_K_V")
    _set_float_checked(body, "kineticProtectionEquivalent", ke)
    _set_float_checked(body, "cumulativeProtectionEquivalent", ce)
    _set_float_checked(body, "genericEffectiveThicknessMax", max(ke * 1.08, 130.0))
    _set_float_checked(body, "cumulativeEffectiveThicknessMax", max(ce, 450.0))
    _set_float_checked(body, "armorThickness", 20.0)
    _set_float_checked(body, "genericDamageMult", 3.0)
    _set_float_checked(body, "hp", hp)
    _set_float_checked(body, "stopChanceOnDeadPart", 0.0)
    _set_bool_checked(body, "createSecondaryShatters", False)
    _set_float_checked(tree, "mass", mass)
    # multi：一次贴 = N 块（复制 body 部件，绕开 8 槽上限）
    if multi > 1:
        base_parts = [str(k) for k in dp.keys()]
        for n in range(2, multi + 1):
            try:
                dp[Name.of("body_%d" % n)] = [W.copy.deepcopy(body)]
            except Exception:
                pass
        # DamageEffects 也要覆盖新增部件（onKill cut=1 → 打掉消失）
        de = W.first(tree, "DamageEffects")
        if isinstance(de, dict):
            tmpl = W.first(de, "part")
            if isinstance(tmpl, dict):
                for n in range(2, multi + 1):
                    try:
                        de[Name.of("part_%d" % n)] = [W.copy.deepcopy(tmpl)]
                        nd = W.first(de, "part_%d" % n)
                        _set_str_checked(nd, "name", "body_%d" % n)
                    except Exception:
                        pass
    new_rel = "gamedata/attachables/%s.blk" % new_id
    svc.pkg.aces.put_new(new_rel, tree)

    # ---- ② char：登记进 attachable.blk（可买可贴：costGold=0、去掉 hideUntilUnlocked） ----
    ab = svc.pkg.char.load("config/attachable.blk")
    entry = W.first(ab, src_id)
    node = W.copy.deepcopy(entry) if isinstance(entry, dict) else W.DictSection()
    _set_str_checked(node, "category", "other")
    _set_int_checked(node, "costGold", 0)
    _set_int_checked(node, "limit", max(1, limit))
    _set_str_checked(node, "unitType", "tank")
    try:
        node.pop(Name.of("hideUntilUnlocked"), None)
    except Exception:
        pass
    try:
        node.pop(Name.of("unlock"), None)
    except Exception:
        pass
    ab[Name.of(new_id)] = [node]
    svc.pkg.char.put("config/attachable.blk", ab)

    # ---- ③ lang：显示名（否则界面显示 key） ----
    # 装饰品名字在 lang/unlocks_attachables.csv，键是 `attachables/<id>`（**裸键，不带
    # modification/ 前缀**）。lang_add_key 走的是 modification/weaponry 模式，套不上这里，
    # 所以直接克隆母体那行、换键名和中文列。
    langr = None
    try:
        rows, bom = W.lang_rows(svc.lang.package, "lang/unlocks_attachables.csv")
        src_key = "attachables/" + src_id
        new_key = "attachables/" + new_id
        import csv as _csv
        idx = None
        for i, ln in enumerate(rows):
            k = ln.split(";")[0].strip().strip('"')
            if k == src_key:
                idx = i
                break
        if idx is None:
            langr = {"error": "母体 %s 在 unlocks_attachables.csv 里没有名字行" % src_key}
        else:
            cells = next(_csv.reader([rows[idx]], delimiter=";", quotechar='"'))
            # 列顺序（实测表头）：ID,English,French,Italian,German,Spanish,Russian,Polish,Czech,
            # Turkish,Chinese,Japanese,Portuguese,Ukrainian,Serbian,Hungarian,Korean,Belarusian,Croatian…
            if len(cells) > 2:
                cells = list(cells)
                cells[0] = new_key
                cells[1] = label              # English
                if len(cells) > 10:
                    cells[10] = label         # Chinese
                if len(cells) > 11:
                    cells[11] = label         # Japanese
                import io as _io
                buf = _io.StringIO()
                _csv.writer(buf, delimiter=";", quotechar='"', lineterminator="").writerow(cells)
                rows.append(buf.getvalue())
                data = ("\r\n".join(rows) + "\r\n").encode("utf-8")
                if bom:
                    data = b"\xef\xbb\xbf" + data
                svc.lang.package.put("lang/unlocks_attachables.csv", data)
                langr = {"file": "lang/unlocks_attachables.csv", "keys": [new_key]}
            else:
                langr = {"error": "母体名字行格式异常（列太少）"}
    except Exception as e:
        langr = {"error": str(e)[:160]}

    return {"ok": True, "unit": unit, "srcId": src_id, "newId": new_id,
            "acesRel": new_rel, "multi": multi,
            "fields": {"armorClass": "ERA_K_V", "ke": ke, "ce": ce, "hp": hp,
                       "mass": mass, "limit": limit, "label": label},
            "lang": langr,
            "slotLimitNote": ("装饰品槽位上限 8 在客户端 native "
                                  "get_max_num_attachables_slots() 里，脚本/数据层改不动；"
                                  "本工具用 multi=%d 让「一次贴=%d 块爆反」绕开它。" % (multi, multi)),
            "install": {"aces": new_rel, "char": "config/attachable.blk",
                        "lang": (langr or {}).get("file") if isinstance(langr, dict) else "lang/unlocks_attachables.csv"}}


@register_kind('air_part', groups=('armor',), needs=('pkg', 'unit'))
def air_part(store, ch):
    """飞机 DamageParts 部件级：hp / genericDamageMult / fireProtectionHp。
        只改该机自己的 blk（gamedata/flightmodels/<unit>.blk）。"""
    svc = for_kind(store, ('pkg', 'unit'), 'air_part')
    rel, t = svc.unit.tree(ch["unit"])
    dmg = W.first(t, "DamageParts")
    g = W.first(dmg, ch["group"])
    if not isinstance(g, dict):
        raise KeyError(f"分组不存在 {ch['group']}")
    p = W.first(g, ch["name"])
    if not isinstance(p, dict):
        raise KeyError(f"部件不存在 {ch['group']}/{ch['name']}")
    wrote = []
    for f in W.AIR_PART_FIELDS:
        if ch.get(f) not in (None, ""):
            _set_float_checked(p, f, float(ch[f]))
            wrote.append(f)
    # 装甲类（字符串）：翼梁/钢索等结构件在某些机型上带 armorClass 覆盖
    if ch.get("armorClass") not in (None, ""):
        _set_str_checked(p, "armorClass", str(ch["armorClass"]))
        wrote.append("armorClass")
    svc.pkg.aces.put(rel, t)
    return {"blk": rel, "wrote": wrote}


@register_kind('aps', groups=('armor',), needs=('catalog', 'pkg', 'unit'))
def aps(store, ch):
    """坦克主动防御系统（APS）：
        on=true 且目标车无 ActiveProtectionSystem 块 → 从母体（arena/trophy）深拷贝整套
        ActiveProtectionSystem + DamageParts 的 aps_shields/sensors/launchers；
        已有则只改 fields（顶层标量 + 各 module 标量）；on=false 删除整个块。
        边界：dmPart/launcherDmPart/mountNode/emitter 指向目标车 .grp 骨架骨骼，
        本工具只改 blk，不动 3D 模型，所以给没骨骼的车加 APS 视觉/命中未必完整。"""
    svc = for_kind(store, ('catalog', 'pkg', 'unit'), 'aps')
    rel, t = svc.unit.tree(ch["unit"])
    on = bool(ch.get("on"))
    donor = str(ch.get("donor") or "arena")
    if on:
        if not isinstance(W.first(t, "ActiveProtectionSystem"), dict):
            if donor not in ("arena", "trophy"):
                raise KeyError("需要指定 donor=arena 或 trophy（从哪个母体复制）")
            wrote = svc.catalog.aps_copy(t, donor)
        else:
            wrote = []
        fields = ch.get("fields") or {}
        if fields:
            wrote += W.set_aps(t, fields)
        if not wrote and W.first(t, "ActiveProtectionSystem") is None:
            raise KeyError("没有可写的 APS 字段")
        svc.pkg.aces.put(rel, t)
        return {"blk": rel, "wrote": wrote}
    # task-20：APS 整块 + DamageParts 的 APS 三组删除都走 schema.apply_block（键型 Name.of）
    removed = _schema.apply_block(t, "active_protection_system", False, key_factory=Name.of)
    if _schema.apply_block(t, "damage_parts_aps_groups", False, key_factory=Name.of):
        removed = True
    if removed:
        svc.pkg.aces.put(rel, t)
    return {"blk": rel, "state": "off"}


@register_kind('damage_effect', groups=('armor',), needs=('pkg', 'unit'))
def damage_effect(store, ch):
    """飞机/直升机受击/击毁强制切断（DamageEffects 的 cut / 跨部件 *_dm）。

    payload: {unit, part, op, mode?, index?, damage?, cut?, targets?, target?, factor?}
      op='set'            改一条规则：damage / cut / targets（targets 值为 null = 清掉该目标键）
      op='delete'         删一条规则
      op='delete_target'  删一条规则的某个跨部件目标键
      op='add'            给 (part, mode) 追加一条新规则
      op='silence'        关闭本部件强制切断（本部件 cut / 本部件目标 / 其它部件指向本部件 → 0）
      op='raise'          阈值 ×factor（本部件规则 + 指向本部件的规则；无阈值规则不参与）
    只改指定字段/目标键，flame/smoke/leak/fire/expl/nothing/damageType 等其它字段原样保留；
    hp 是 DamageParts 的字段（走 air_part），与 cut 相互独立。"""
    svc = for_kind(store, ('pkg', 'unit'), 'damage_effect')
    rel, t = svc.unit.tree(ch["unit"])
    res = W.damage_effect_edit(t, ch)
    if res.get("changed"):
        svc.pkg.aces.put(rel, t)
    return {"blk": rel, **res}
