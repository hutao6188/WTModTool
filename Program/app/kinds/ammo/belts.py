# -*- coding: utf-8 -*-
"""app/kinds/ammo/belts.py —— A1 机械拆分（kind 函数体逐字符未改）。"""

from ...registry import register_kind
from ...services import for_kind
from ...core import (_set_int_checked, _set_bool_checked)  # task-16：字段写入过 schema 校验
from ...core import (
    LO_DENSITY_STANDARD, LO_D_MAX_MM, LO_D_MIN_MM, LO_LD_MAX, LO_LD_MIN, LO_MATERIAL_DENSITY,
    LO_SPEED_MAX, LO_SPEED_MIN, LO_WL_MAX, LO_WL_MIN, Name, W, _cache_drop,
    _normalize_ammo_mod_entry, note, re,
)


@register_kind('belt_mag', groups=('ammo',), needs=('ammo', 'catalog', 'effects', 'pkg'))
def belt_mag(store, ch):
    """弹夹长度（机枪/机炮都走这里，但**两类炮的容量字段不是同一个**）：

        * **有 bulletCount 的弹链**（机炮/火炮，如 155mm、GAU-8）：每发 `bulletCount` = 该弹位装几发，
          弹链容量 = 各发之和 → 写 `bulletCount`。
        * **没有 bulletCount 的弹链**（车载/航空机枪，如 7.62mm DT：子弹节点的 bulletCount 全是
          null）：引擎读的是 **炮/section 上的 `bulletsCartridge`**（一个弹匣/一条弹链装几发）。
          以前这里照样去写 `bulletCount`（**新建一个引擎不读的叶子**）→ 玩家把「弹巢容量」改到 300+，
          游戏里还是原来的 63/75 发（P1，网友反馈）。

        所以：**MG 型弹链把传入的 bulletCount 自动落到 bulletsCartridge**，并在返回里说明写了哪个字段
        （`field` / `note`），前端据此提示，避免"和改总备弹量一样白改"的错觉。
        孪生武器文件一起改。
        """
    svc = for_kind(store, ('ammo', 'catalog', 'effects', 'pkg'), 'belt_mag')
    rel, gun = svc.ammo.gun(ch["blk"])
    twins = svc.effects.twin_weapon_rels(rel)
    belt = svc.ammo.belt(gun, ch["belt"])
    bullets = belt["bullets"] or []
    mg_style = bool(bullets) and all(W.num_plain(W.gv(b, "bulletCount")) is None for b in bullets)
    wrote, field_written = [], None

    def _write_cartridge(node, val):
        _set_int_checked(node, "bulletsCartridge", int(float(val)))

    if ch.get("bulletCount") not in (None, ""):
        cnt = int(float(ch["bulletCount"]))
        if mg_style:
            # 机枪：容量在 gun（默认弹链）或 section 节点上
            _write_cartridge(belt["node"] if belt["kind"] == "section" else gun, cnt)
            field_written = "bulletsCartridge"
            wrote.append("bulletsCartridge=%d（机枪：弹匣/弹链长度）" % cnt)
        else:
            for bn in bullets:
                _set_int_checked(bn, "bulletCount", cnt)
            field_written = "bulletCount"
            wrote.append(f"bulletCount={ch['bulletCount']}×{len(bullets)}")
    if ch.get("bulletsCartridge") not in (None, ""):
        _write_cartridge(belt["node"] if belt["kind"] == "section" else gun,
                         ch["bulletsCartridge"])
        field_written = field_written or "bulletsCartridge"
        wrote.append(f"bulletsCartridge={ch['bulletsCartridge']}")
    if ch.get("bullets") not in (None, "") and ch.get("unit") is None:
        # 炮/枪顶层总备弹（不传 unit 时只改文件，不动载具携弹量）
        _set_int_checked(gun, "bullets", int(float(ch["bullets"])))
        wrote.append(f"bullets={ch['bullets']}")
    svc.pkg.aces.put(rel, gun)
    # ② 游戏内「这条弹链每种弹几发」读的是 wpcost 的 ammoCount/maxCount：
    #   只改炮文件的弹链弹数 → 进游戏看不到变化（用户报的"改完弹链不显示"）。
    #   前端带 unit + syncWpcost 时，把新数量同步进本车 wpcost 对应弹种条目。
    _wsync = None
    if ch.get("unit") and ch.get("syncWpcost") is not False:
        _cnt = ch.get("bulletCount")
        if _cnt in (None, ""):
            _cnt = ch.get("bulletsCartridge")
        if _cnt not in (None, ""):
            _wsync = svc.catalog.sync_belt_ammo_count(ch["unit"], belt["id"], int(float(_cnt)))
            if isinstance(_wsync, dict) and _wsync.get("ok"):
                wrote.append("wpcost ammoCount 已同步（%d 项）" % _wsync.get("updated", 0))

    def _mirror(t, _p):
        tb = next((b for b in W.gun_belts(t) if b["id"] == ch["belt"]), None)
        if tb is None:
            return None
        tbl = tb["bullets"] or []
        tmg = bool(tbl) and all(W.num_plain(W.gv(b, "bulletCount")) is None for b in tbl)
        if ch.get("bulletCount") not in (None, ""):
            if tmg:
                _set_int_checked(tb["node"] if tb["kind"] == "section" else t,
                          "bulletsCartridge", int(float(ch["bulletCount"])))
            else:
                for bn in tbl:
                    _set_int_checked(bn, "bulletCount", int(float(ch["bulletCount"])))
        if ch.get("bulletsCartridge") not in (None, ""):
            _set_int_checked(tb["node"] if tb["kind"] == "section" else t,
                      "bulletsCartridge", int(float(ch["bulletsCartridge"])))
        if ch.get("bullets") not in (None, "") and ch.get("unit") is None:
            _set_int_checked(t, "bullets", int(float(ch["bullets"])))
        return True

    tw = svc.effects.mirror_weapon_edit(twins, _mirror, None, "belt_mag")
    out = {"blk": rel, "belt": belt["id"], "wrote": wrote,
           "field": field_written, "mgStyle": mg_style}
    if mg_style and field_written == "bulletsCartridge":
        out["note"] = ("机枪没有单发 bulletCount：弹匣长度写在 bulletsCartridge 上"
                           "（总备弹在炮顶层 bullets / 载具 commonWeapons/Weapon/bullets）")
    if tw:
        out["twins"] = tw
    return out


@register_kind('belt_remove', groups=('ammo',), needs=('ammo', 'effects', 'pkg'))
def belt_remove(store, ch):
    """删除一条**具名 section 弹链**（炮文件顶层 key）。v3.8.2 之前只有 new_belt、没有删。

        护栏（与 bullet_remove 同一套思路）：
          * `<default>` 是顶层 `bullet` 列表的虚拟 id，删它 = 清空主弹种 → 直接拒；
          * 原厂弹链默认不删：炮文件多车共用，删一条所有用这门炮的车都会少一条；
            只允许删工具造的 `*_user` 名字，或显式 `allowBuiltin=true`；
          * wpcost 里的登记**不在这里动**（删它属于「改装表」操作，走 ammo_unlock off / 移除此炮弹），
            返回里给一句 note 提示。
        payload: {blk, belt, allowBuiltin?(bool)}
        """
    svc = for_kind(store, ('ammo', 'effects', 'pkg'), 'belt_remove')
    rel, gun = svc.ammo.gun(ch["blk"])
    name = str(ch.get("belt") or "").strip()
    if not name or name == "<default>":
        raise KeyError("不能删除 <default> 弹链（它只是炮文件顶层 bullet 列表）")
    belt = svc.ammo.belt(gun, name)
    if belt.get("kind") != "section":
        raise KeyError("只能删除具名 section 弹链：%s" % name)
    low = name.lower()
    tool_made = bool(re.search(r"_user\d*$", low)) or "_user_" in low
    if not tool_made and not ch.get("allowBuiltin"):
        raise ValueError(
            "「%s」看起来是原厂弹链，默认不允许删除（炮文件多车共用，删了所有同炮的车都会少这条）。"
                "只删本工具建的 *_user 弹链；确实要删原厂弹链请显式传 allowBuiltin=true。" % name)
    gun.pop(Name.of(name), None)
    svc.pkg.aces.put(rel, gun)

    def _mirror(t, _p):
        if W.first(t, name) is None:
            return None
        t.pop(Name.of(name), None)
        return True

    tw = svc.effects.mirror_weapon_edit(svc.effects.twin_weapon_rels(rel), _mirror, None, "belt_remove")
    out = {"blk": rel, "belt": name, "removed": True,
           "note": "已从炮文件删掉这条弹链；wpcost 里的登记仍在（要清掉请到弹药页用「移除此炮弹」）"}
    if tw:
        out["twins"] = tw
    return out


@register_kind('new_belt', groups=('ammo',), needs=('ammo', 'effects', 'pkg'))
def new_belt(store, ch):
    """新建一条弹链：复制源弹链的 section，按指定顺序重建 bullet 列表。

        payload: {blk, name, source?, order:[{bullet:<bulletType或bulletName>, count:N}], isBulletBelt?}
        弹链的本质就是「按顺序发射预定的单发炮弹」，所以只需复制弹种节点、改 bulletCount。
        """
    svc = for_kind(store, ('ammo', 'effects', 'pkg'), 'new_belt')
    rel, gun = svc.ammo.gun(ch["blk"])
    name = str(ch.get("name") or "").strip()
    if not name:
        raise KeyError("缺弹链名")
    # 工具建的弹链统一带 _user 后缀：① 前端删除按钮只对 *_user 弹链显示；
    # ② belt_remove 只允许删工具建的弹链（共享炮文件被多车共用，原厂弹链不能乱删）。
    # 用户没写后缀时自动补，并在返回体里标 autoSuffix（前端提示实际名字）。
    _auto_suffix = False
    if not re.search(r"_user\d*$", name.lower()):
        name = name + "_user"
        _auto_suffix = True
    belts = W.gun_belts(gun)
    if not belts:
        raise KeyError("这把炮没有弹链")
    src_belt = next((b for b in belts if b["id"] == ch.get("source")), None)
    # <default> 是顶层 bullet 的虚拟弹链，没有同名 section 可复制；一律回退到第一条具名 section。
    if src_belt is None or src_belt.get("kind") == "default":
        src_belt = next((b for b in belts if b.get("kind") == "section"), None)
    if src_belt is None:
        raise KeyError("这把炮没有具名 section 可作为源弹链（<default> 只是顶层 bullet，不能直接复制）")
    snode = src_belt.get("node")
    if not isinstance(snode, dict):
        raise KeyError(f"找不到源弹链 {src_belt['id']}")
    by_type = {}
    for b in belts:
        for bn in b["bullets"]:
            if not isinstance(bn, dict):
                continue
            for kk in (W.gvt(bn, "bulletName"), W.gvt(bn, "bulletType")):
                if kk:
                    by_type.setdefault(str(kk), bn)
    out = []
    for item in (ch.get("order") or []):
        key = str(item.get("bullet") or "")
        cnt = int(item.get("count") or 1)
        src_bullet = by_type.get(key)
        if src_bullet is None:
            continue
        bn = W.copy.deepcopy(src_bullet)
        _set_int_checked(bn, "bulletCount", max(1, cnt))
        out.append(bn)
    if not out:
        raise KeyError("没有可用的弹种（order 里的 bullet 必须匹配已有弹种）")
    newnode = W.copy.deepcopy(snode)
    try:
        newnode[Name.of("bullet")] = out
    except Exception:
        snode_keys = list(newnode.keys())
        raise KeyError(f"弹链结构异常（{snode_keys}）")
    gun[Name.of(name)] = [newnode]
    if ch.get("isBulletBelt") is not None:
        _set_bool_checked(gun, "isBulletBelt", bool(ch["isBulletBelt"]))
    svc.pkg.aces.put(rel, gun)
    # 登记进本车 wpcost：没有这条登记，游戏里这条弹链的弹种**解析不到**
    # （表现就是装完机进游戏看到「滚木」/占位图标）。前端一直传 register/label，以前后端没读。
    _wreg = None
    if ch.get("register") is not False and ch.get("unit"):
        try:
            _src_mod = str(src_belt.get("id") or "")
            if not _src_mod:
                _src_mod = next((str(W.gvt(bn, "bulletName") or "") for bn in out
                                 if W.gvt(bn, "bulletName")), "")
            _wreg = svc.ammo.register_ammo(ch["unit"], _src_mod, name,
                                        str(ch.get("label") or name), None, 0)
        except Exception as _re:
            _wreg = {"ok": False, "error": str(_re)[:200]}

    def _mirror(t, _p):
        if W.first(t, name) is not None:
            return None
        tbelts = W.gun_belts(t)
        if not tbelts:
            return None
        tsrc = next((b for b in tbelts if b["id"] == src_belt["id"]), None)
        if tsrc is None or tsrc.get("kind") == "default":
            tsrc = next((b for b in tbelts if b.get("kind") == "section"), None)
        if tsrc is None:
            return None
        tsnode = tsrc.get("node")
        if not isinstance(tsnode, dict):
            return None
        tby = {}
        for b in tbelts:
            for bn in b["bullets"]:
                if not isinstance(bn, dict):
                    continue
                for kk in (W.gvt(bn, "bulletName"), W.gvt(bn, "bulletType")):
                    if kk:
                        tby.setdefault(str(kk), bn)
        tput = []
        for item in (ch.get("order") or []):
            sb = tby.get(str(item.get("bullet") or ""))
            if sb is None:
                continue
            nb2 = W.copy.deepcopy(sb)
            _set_int_checked(nb2, "bulletCount", max(1, int(item.get("count") or 1)))
            tput.append(nb2)
        if not tput:
            return None
        tnode = W.copy.deepcopy(tsnode)
        tnode[Name.of("bullet")] = tput
        t[Name.of(name)] = [tnode]
        if ch.get("isBulletBelt") is not None:
            _set_bool_checked(t, "isBulletBelt", bool(ch["isBulletBelt"]))
        return True

    tw = svc.effects.mirror_weapon_edit(svc.effects.twin_weapon_rels(rel), _mirror, None, "new_belt")
    _out = {"blk": rel, "name": name, "bullets": len(out), "source": src_belt["id"],
            "autoSuffix": _auto_suffix, "twins": tw}
    if _wreg is not None:
        _out["wpcostRegister"] = _wreg
    return _out
    # 登记进游戏改装表（否则游戏里看不到这条弹链）
    reg, warn = None, None
    want_reg = ch.get("register")
    if want_reg is None:
        want_reg = bool(ch.get("unit"))
    if want_reg and ch.get("unit"):
        try:
            reg = svc.ammo.register_ammo(ch["unit"], src_belt["id"], name,
                                      ch.get("label") or name)
        except Exception as e:
            warn = ("弹链已写进炮文件，但没能登记进游戏改装表（%s）—— 游戏内可能看不到这条弹链；"
                        "可到「弹药」页用「弹种解锁」手动加入。" % (e,))
    elif not want_reg:
        warn = "弹链只写进了炮文件，没有登记 wpcost —— 游戏内弹药列表里不会出现它。"
    out = {"blk": rel, "belt": name, "bullets": len(out),
           "order": [str(i.get("bullet")) for i in (ch.get("order") or [])]}
    if tw:
        out["twins"] = tw
    if reg:
        out["register"] = reg
    if warn:
        out["warning"] = warn
    return out




def _write_preset_bullets(t, want_blk, want_trig, n):
    """飞机机炮备弹：写 WeaponSlots/*/WeaponSlot/*/WeaponPreset/*/Weapon[目标炮].bullets。

    游戏真正读的是挂载预设里的 Weapon 实例（每个预设一份），不是 commonWeapons。
    只改 blk/trigger 匹配的目标炮，避免误伤 bullets=1 的干扰弹/吊舱。
    返回写入次数。
    """
    ws = W.first(t, "WeaponSlots")
    if not isinstance(ws, dict):
        return 0
    want_stem = want_blk.rsplit("/", 1)[-1].lower()
    if want_stem.endswith(".blk"):
        want_stem = want_stem[:-4]
    cnt = 0
    for slot in W.all_of(ws, "WeaponSlot"):
        if not isinstance(slot, dict):
            continue
        for pr in W.all_of(slot, "WeaponPreset"):
            if not isinstance(pr, dict):
                continue
            for w in W.all_of(pr, "Weapon"):
                if not isinstance(w, dict) or W.gv(w, "bullets") is None:
                    continue
                wb = str(W.gvt(w, "blk") or "").replace("\\", "/").lower()
                stem = wb.rsplit("/", 1)[-1]
                if stem.endswith(".blk"):
                    stem = stem[:-4]
                trig = str(W.gvt(w, "trigger") or "")
                if want_blk:
                    if not (stem == want_stem or want_stem in stem or stem in want_stem):
                        continue
                elif want_trig and trig != want_trig:
                    continue
                W.set_int(w, "bullets", int(n))
                cnt += 1
    return cnt


# ---------------------------------------------------------------- fix297：弹药架（ammoStowages）同步
# 游戏侧（gamecommon/unit/ammo_stowage_loading.das / ammo_stowage_setup.das / ammo_stowage.das）实测：
#   * 装填/发射从「弹药架格子」取弹：游戏初始化时把 Weapon 的弹药（fullBullets = blk `bullets`）往
#     ammoStowages 各格按「格容量 = 该格 count」填，填满后多出来的**直接丢弃**
#     （`logwarn("failed to distribute ammo slots, excess=...")`）；格子空了就不给装填。
#     → 实际可用弹数 = min(bullets, 弹药架总容量)；只改 bullets = HUD 变多、打一会儿就停装填。
#   * 一个 ammoStowages/<stow>/ 下同组（shells / charges）可以有**多个 block**（如 M1A2：3 块
#     18+6+18=42 = 42 发；虎王 H：22×10+36+12）；每个 block 的 dict 子节点才是格子，
#     firstStage/autoLoad/index/… 是 block 级标记，不能当格。
#   * 格子 `count` 是**容量**；没写 count（缺省=0）的格子是「弹性格」，余弹会摊进去。
#   * 容量应当 == 绑定到该架的所有炮的 bullets 之和（`num_ammos[trigger] += weapon.fullBullets`；
#     同 trigger 多门炮要相加，如舰船多炮塔共用一个弹架）。
# 所以这里：改完 bullets 后，把匹配弹架的 shells/charges 各格 count 重新分配（q,r=divmod），
# 合计 == 该架绑定炮的 bullets 之和；保留块级标记与格数、不删格；改装件 effects 里若覆写
# ammoStowages/<stow>/<group>/<slot>/count（LAV-AD / TOG-2 / BMP-1×2 / Type-86 实测有）也同步成同值。
_STOWAGE_GROUP_SKIP = (
    "firstStage", "index", "autoLoad", "autoloader", "fireEvent", "explosionEvent",
    "wreckedPartId", "entityMunition", "damageEffect", "reloadTimeMult",
    "fireParamsPreset", "ammoLoadedInGun", "dstrElevatorDisablesShooting", "weaponTrigger",
    "fatalFire", "fatalExplosion",
)


def _raw_blocks(node, name):
    """node 下同名块（值可能是 list：同一 stowage 同组可多个 block）→ list[dict]。"""
    if not isinstance(node, dict):
        return []
    for k in node.keys():
        if str(k) == name:
            raw = node.get(k)
            if isinstance(raw, list):
                return [x for x in raw if isinstance(x, dict)]
            if isinstance(raw, dict):
                return [raw]
            return []
    return []


def _weapon_trigger_list(node):
    """节点上的 weaponTrigger（blk 里是字符串列表；容错单个字符串）→ list[str]。"""
    out = []
    if not isinstance(node, dict):
        return out
    for k in node.keys():
        if str(k) != "weaponTrigger":
            continue
        raw = node.get(k)
        vals = raw if isinstance(raw, list) else [raw]
        for x in vals:
            v = getattr(x, "value", x)
            s = str(v or "").strip() if not isinstance(v, str) else v.strip()
            if s:
                out.append(s)
    return out


def _sync_stowage_effects(t, stow, group, new_vals):
    """改装件 effects 覆写了 ammoStowages/<stow>/<group>/<slot>/count 的，同步成顶层新值。

    同 block 序号 + 同名格匹配（effects 里多块结构与顶层一一对应：LAV-AD ammo2 两块、
    BMP-1/Type-86 ammo2 两块等）；只改「覆写了 count」的格，其它 effects 字段不动。
    """
    mods = W.first(t, "modifications")
    if not isinstance(mods, dict):
        return 0
    by_block = {}
    for bi, name, newc, _old in new_vals:
        by_block.setdefault(bi, {})[name] = int(newc)
    n = 0
    for mk in mods.keys():
        m = W.first(mods, str(mk))
        eff = W.first(m, "effects") if isinstance(m, dict) else None
        east = W.first(eff, "ammoStowages") if isinstance(eff, dict) else None
        if not isinstance(east, dict):
            continue
        esv = W.first(east, stow)
        if not isinstance(esv, dict):
            continue
        for bi, eblk in enumerate(_raw_blocks(esv, group)):
            want = by_block.get(bi)
            if not want:
                continue
            for pk in eblk.keys():
                nm = str(pk)
                node = W.first(eblk, nm)
                if not isinstance(node, dict) or nm not in want:
                    continue
                if W.first(node, "count") is None:
                    continue          # 只同步覆写了 count 的格
                c = want[nm]
                if W.num_plain(W.gv(node, "count")) != c:
                    _set_int_checked(node, "count", c)
                    n += 1
    return n


def _sync_ammo_stowages(svc, t, triggers):
    """改「总弹量」后把匹配弹药架的 shells/charges 各格 count 重新分配（合计 = 绑定的炮的 bullets 之和）。

    返回 {"items": [...], "warnings": [...]}；没有匹配的弹药架（如机枪/飞机）返回空。
    """
    out = {"items": [], "warnings": []}
    trig_set = {str(x) for x in (triggers or []) if str(x)}
    if not trig_set:
        return out
    ast = W.first(t, "ammoStowages")
    if not isinstance(ast, dict):
        return out
    cw = W.first(t, "commonWeapons")
    wb = {}
    if isinstance(cw, dict):
        for w in W.all_of(cw, "Weapon"):
            if not isinstance(w, dict):
                continue
            trg = str(W.gvt(w, "trigger") or "")
            bv = W.num_plain(W.gv(w, "bullets"))
            if trg and isinstance(bv, (int, float)) and not isinstance(bv, bool):
                wb[trg] = wb.get(trg, 0) + int(bv)
    for sk in ast.keys():
        sv = W.first(ast, str(sk))
        if not isinstance(sv, dict):
            continue
        st_trigs = _weapon_trigger_list(sv)
        cl_trigs = []
        for gt in ("shells", "charges"):
            for blk in _raw_blocks(sv, gt):
                cl_trigs += _weapon_trigger_list(blk)
        bound = st_trigs or cl_trigs
        if not (set(bound) & trig_set) and not (set(cl_trigs) & trig_set):
            continue
        total = sum(wb.get(x, 0) for x in bound)
        if total <= 0:
            continue
        item = {"stow": str(sk), "triggers": bound, "bullets": int(total)}
        changed = False
        for gt in ("shells", "charges"):
            blks = _raw_blocks(sv, gt)
            if not blks:
                continue
            slots = []
            for bi, blk in enumerate(blks):
                for pk in blk.keys():
                    nm = str(pk)
                    if nm in _STOWAGE_GROUP_SKIP:
                        continue
                    node = W.first(blk, nm)
                    if isinstance(node, dict):
                        slots.append((bi, nm, node))
            n = len(slots)
            if n == 0:
                continue
            q, r = divmod(int(total), n)
            new_vals = []
            oldsum = 0
            for idx, (bi, nm, node) in enumerate(slots):
                newc = q + (1 if idx < r else 0)
                oldc = W.num_plain(W.gv(node, "count"))
                if isinstance(oldc, (int, float)) and not isinstance(oldc, bool):
                    oldsum += int(oldc)
                new_vals.append((bi, nm, newc, oldc))
                if oldc is None or int(oldc) != newc:
                    _set_int_checked(node, "count", newc)
                    changed = True
            info = {"slots": n, "blocks": len(blks), "oldSum": int(oldsum), "newSum": int(total)}
            try:
                eff_n = _sync_stowage_effects(t, str(sk), gt, new_vals)
                if eff_n:
                    info["effectsSynced"] = eff_n
                    changed = True
            except Exception as _ee:
                out["warnings"].append(
                    "弹药架 %s/%s 的改装件 effects 覆写同步失败（启用改装件时仍可能按旧值）：%r"
                    % (str(sk), gt, _ee))
            item[gt] = info
        out["items"].append(item)
        out["changed"] = bool(out.get("changed") or changed)
    return out


@register_kind('stowage_sync', groups=('ammo',), needs=('effects', 'pkg', 'unit'))
def stowage_sync(store, ch):
    """按「总弹量（bullets）」把本车弹药架各格 count 重分配（= vehicle_bullets 的弹药架同步半边）。

    fix297：给 3D 视图「弹药架」面板的「按总弹量同步本车弹药架」按钮用，也用于对齐旧存档
    （如鼠式 680 vs 68、虎王 H 7000 vs 268 这类只改过 bullets 的车）。
    payload: {unit, trigger?}；trigger 缺省 = commonWeapons 里所有带 bullets 的炮（同 vehicle_bullets 口径）。
    不修改 bullets 本身；已一致时不写盘（changed=False）。
    """
    svc = for_kind(store, ('effects', 'pkg', 'unit'), 'stowage_sync')
    unit = str(ch.get("unit") or "").strip()
    if not unit:
        raise KeyError("缺 unit")
    rel, t = svc.unit.tree(unit)
    cw = W.first(t, "commonWeapons")
    if not isinstance(cw, dict):
        raise KeyError("该载具没有 commonWeapons（不是地面载具？）")
    if ch.get("trigger"):
        trigs = [str(ch.get("trigger"))]
    else:
        trigs = []
        for w in W.all_of(cw, "Weapon"):
            if not isinstance(w, dict):
                continue
            trg = str(W.gvt(w, "trigger") or "")
            bv = W.num_plain(W.gv(w, "bullets"))
            if trg and isinstance(bv, (int, float)) and not isinstance(bv, bool) and trg not in trigs:
                trigs.append(trg)
    res = _sync_ammo_stowages(svc, t, trigs)
    changed = bool(res.get("changed"))
    if changed:
        svc.pkg.aces.put(rel, t)
    return {"unit": unit, "blk": rel, "triggers": trigs, "stowage": res,
            "changed": changed, "warnings": res.get("warnings") or []}


# ---------------------------------------------------------------- fix298：WOP 离线弹药库存上限同步
# WOP 离线后端（game/backend/modifications.py::prepare_ammunition）部署时会按 loadout 补买弹药：
#   needed = Σ ceil(count / ammoCount)；missing = needed - held；apply(purchase, count=missing)
#   → if held + count > maxCount: raise ValueError('Ammunition storage limit exceeded')
# maxCount 来自 WOP 的 data/modification-catalog.json（由原生 wpcost 烘焙；原厂 ≈ 3×该炮携弹量，
# 如鼠式 128mm TS/APCBC maxCount=204 = 3×68；ISU-152 APHEBC/HEAT 60 = 3×20）。
# 用工具把「总弹量」改大后，旧 maxCount 没跟着涨 → 部署时补买超过上限 → 客户端弹
# 「无法出战：Ammunition storage limit exceeded」。这里按「新/旧 bullets」比例，把同口径
# （模块名 `<口径>mm` 前缀，如 128mm_ger_TS）且 maxCount>0 的模块上限上调（只升不降），
# 并同步 work/datamine/.../wpcost.blkx（+sourceSha256，防 WOP 重建回退）。失败只警告不拦写入。


def _wop_game_root():
    """WOP 离线游戏目录（测试可 monkeypatch）。"""
    return getattr(W, "GAME", None)


def _caliber_of(name):
    m = re.match(r"(\d+)(?:[_\.](\d+))?mm", str(name or "").lower())
    if not m:
        return None
    return m.group(1) + (("." + m.group(2)) if m.group(2) else "")


def _sync_wop_ammo_supply(unit, changed, game_dir=None):
    """改「总弹量」后同步 WOP 的弹药库存上限（data/modification-catalog.json 的 ammo maxCount）。

    changed: [(weapon_blk, old_bullets, new_bullets), ...]（只处理 new>old 且 old>0 的）
    返回 {"file":路径|None, "updated":[{"module","old","new"}], "warnings":[...], "note":...}
    """
    import hashlib
    import json
    import math
    import time
    from pathlib import Path
    out = {"file": None, "updated": [], "warnings": []}
    chg = [(str(b), ob, nb) for (b, ob, nb) in (changed or [])
           if isinstance(ob, (int, float)) and isinstance(nb, (int, float))
           and not isinstance(ob, bool) and not isinstance(nb, bool) and ob > 0 and nb > ob]
    if not chg or not unit:
        return out
    root = game_dir if game_dir is not None else _wop_game_root()
    if not root:
        out["note"] = "找不到游戏目录，跳过 WOP 弹药库存上限同步"
        return out
    root = Path(root)
    catp = root / "data" / "modification-catalog.json"
    if not catp.is_file():
        out["note"] = "该离线端没有 data/modification-catalog.json，无需同步"
        return out
    wpcp = root / "work" / "datamine" / "char.vromfs.bin_u" / "config" / "wpcost.blkx"
    ratio = {}
    for blk, ob, nb in chg:
        cal = _caliber_of(str(blk).rsplit("/", 1)[-1])   # 传进来的可能是完整 blk 路径（gamedata/weapons/.../128mm_xxx.blk）
        if cal is None:
            continue
        ratio.setdefault(cal, (ob, nb))
    if not ratio:
        return out
    try:
        cat = json.loads(catp.read_text(encoding="utf-8"))
        units = cat.get("units") if isinstance(cat, dict) else None
        if not isinstance(units, dict):
            out["warnings"].append("data/modification-catalog.json 缺 units 段，跳过弹药库存上限同步")
            return out
        key = next((k for k in units if str(k).lower() == str(unit).lower()), None)
        if key is None:
            out["note"] = "该单位不在 WOP 弹药库存清单（modification-catalog.json），跳过"
            return out
        wpc = None
        if wpcp.is_file():
            try:
                wpc = json.loads(wpcp.read_text(encoding="utf-8"))
            except Exception:
                wpc = None
        mods = units[key].get("modules", {}) if isinstance(units[key], dict) else {}
        if not isinstance(mods, dict):
            return out
        updates = []
        wpc_dirty = False
        for mn, m in mods.items():
            if not isinstance(m, dict):
                continue
            mx = m.get("maxCount")
            if not isinstance(mx, int) or isinstance(mx, bool) or mx <= 0:
                continue
            mc = _caliber_of(mn)
            if mc is None or mc not in ratio:
                continue
            ob, nb = ratio[mc]
            new_max = max(mx, int(math.ceil(mx * nb / ob)))
            if new_max != mx:
                m["maxCount"] = new_max
                updates.append({"module": str(mn), "old": mx, "new": new_max})
                if isinstance(wpc, dict) and isinstance(wpc.get(key), dict):
                    wmd = wpc[key].get("modifications")
                    if isinstance(wmd, dict) and isinstance(wmd.get(mn), dict) and "maxCount" in wmd[mn]:
                        wmd[mn]["maxCount"] = new_max
                        wpc_dirty = True
        if not updates:
            out["note"] = "该车同口径弹药模块的 maxCount 已够（无需上调）"
            return out
        ts = time.strftime("%Y%m%d-%H%M%S")
        bdir = root / "work" / "_backup_ammocap"
        bdir.mkdir(parents=True, exist_ok=True)
        try:
            (bdir / ("modification-catalog.%s.json" % ts)).write_text(catp.read_text(encoding="utf-8"), encoding="utf-8")
            if wpc_dirty and wpcp.is_file():
                (bdir / ("wpcost.%s.blkx" % ts)).write_text(wpcp.read_text(encoding="utf-8"), encoding="utf-8")
        except Exception:
            pass
        if wpc_dirty and wpcp.is_file():
            wpcp.write_text(json.dumps(wpc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            try:
                cat["sourceSha256"] = hashlib.sha256(wpcp.read_bytes()).hexdigest()
            except Exception:
                pass
        catp.write_text(json.dumps(cat, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        out["file"] = str(catp)
        out["updated"] = updates
        return out
    except Exception as e:
        out["warnings"].append("同步 WOP 弹药库存上限失败：%r" % (e,))
        return out


@register_kind('vehicle_bullets', groups=('ammo',), needs=('effects', 'pkg', 'unit'))
def vehicle_bullets(store, ch):
    r"""坦克/舰船「总弹量（携弹量）」：写载具 blk `commonWeapons/Weapon[*]/bullets`。

        游戏读载具 blk 的 bullets；但 `modifications/*/effects/commonWeapons/Weapon[*]/bullets`
        （如虎王 tank_smoke_screen_system_mod=70）会在改装件启用时覆盖它。
        这里走通用引擎：写顶层 + 同步所有命中的 effects 覆写（dropOverrides=True 时删除覆写）。

        fix297：**同时同步 ammoStowages 各格 count**（见上方 `_sync_ammo_stowages`）。
        游戏装填只认弹药架格子（容量 = 各格 count 之和；多出来的 bullets 开场就丢弃）——
        旧实现只写 bullets → HUD/属性卡显示 90、弹药架还是 20 格 ×1 → 打完 20/50 发就不装填。
        现在 shells 与 charges 各自合计都重分配到新 bullets；保留 firstStage/autoLoad/index 等
        标记与格数（不删格）；改装件 effects 里覆写格 count 的一并同步。
        fix298：同时同步 WOP 离线后端的弹药库存上限（data/modification-catalog.json 的 ammo maxCount，
        按新/旧 bullets 比例上调同口径模块；并同步 work/datamine/.../wpcost.blkx）→ 否则部署时报
        「无法出战：Ammunition storage limit exceeded」。
        """
    svc = for_kind(store, ('effects', 'pkg', 'unit'), 'vehicle_bullets')
    if ch.get("bullets") in (None, ""):
        raise KeyError("缺 bullets（总弹量）")
    n = int(float(ch["bullets"]))
    if n < 1 or n > 100000:
        raise KeyError("总弹量不合法（1~100000）：%s" % (ch["bullets"],))
    want_blk = str(ch.get("blk") or "").replace("\\", "/").lower()
    want_trig = str(ch.get("trigger") or "")
    rel, t = svc.unit.tree(ch["unit"])
    cw = W.first(t, "commonWeapons")
    if not isinstance(cw, dict):
        raise KeyError("该载具没有 commonWeapons（不是坦克/舰船？飞机请用「武器挂载」页的携弹量）")
    targets = []
    for w in W.all_of(cw, "Weapon"):
        if not isinstance(w, dict) or W.gv(w, "bullets") is None:
            continue
        wb = str(W.gvt(w, "blk") or "").replace("\\", "/").lower()
        trig = str(W.gvt(w, "trigger") or "")
        if want_blk:
            if wb != want_blk:
                continue
        elif want_trig and trig != want_trig:
            continue
        targets.append((wb, trig))
    preset_hits = 0
    if not targets:
        # 飞机：真正生效的是挂载预设里的 Weapon.bullets（每预设一份）
        preset_hits = _write_preset_bullets(t, want_blk, want_trig, n)
        if not preset_hits:
            raise KeyError("commonWeapons/挂载预设里都没有匹配的 Weapon 条目（blk=%s trigger=%s）"
                           % (ch.get("blk") or "-", want_trig or "-"))
    drop = bool(ch.get("dropOverrides"))
    old_bullets = {}
    if targets:
        for w in W.all_of(cw, "Weapon"):
            if not isinstance(w, dict) or W.gv(w, "bullets") is None:
                continue
            _wb0 = str(W.gvt(w, "blk") or "").replace("\\", "/").lower()
            _tr0 = str(W.gvt(w, "trigger") or "")
            _b0 = W.num_plain(W.gv(w, "bullets"))
            if isinstance(_b0, (int, float)) and not isinstance(_b0, bool):
                old_bullets[(_wb0, _tr0)] = int(_b0)
    wrote, triggers = [], []
    for wb, trig in targets:
        path = "commonWeapons/Weapon{blk=%s}/bullets" % wb
        wrote += svc.effects.write_with_effects(t, path, n, drop=drop)
        triggers.append(trig or wb)
    if targets:
        preset_hits = _write_preset_bullets(t, want_blk, want_trig, n)
    # fix297：同步 ammoStowages 各格 count（游戏装填只认弹药架；只改 bullets = HUD 多、实际少）
    stow_sync = None
    if targets:
        try:
            stow_sync = _sync_ammo_stowages(svc, t, [trig for _wb, trig in targets])
        except Exception as _se:
            note("弹药架格数同步失败（请手动用「待发弹药」栏调整）：%r" % (_se,))
            stow_sync = {"items": [], "warnings": [
                "自动同步弹药架格数失败（游戏里可能仍按旧弹药架容量装填，请用「待发弹药」栏手动调整）：%r"
                % (_se,)]}
    svc.pkg.aces.put(rel, t)
    # fix298：同步 WOP 离线后端的弹药库存上限（否则部署时补买超过 maxCount → Ammunition storage limit exceeded）
    wop_supply = None
    if targets:
        try:
            _chg = [(wb, old_bullets.get((wb, trig)), n) for wb, trig in targets
                    if old_bullets.get((wb, trig)) is not None and old_bullets.get((wb, trig)) != n]
            wop_supply = _sync_wop_ammo_supply(ch.get("unit"), _chg)
        except Exception as _we:
            note("WOP 弹药库存上限同步失败（不影响写入）：%r" % (_we,))
            wop_supply = {"updated": [], "warnings": [
                "WOP 弹药库存上限（data/modification-catalog.json 的 maxCount）同步失败：%r；"
                "若部署时报 Ammunition storage limit exceeded，请手动调大同口径弹药模块 maxCount" % (_we,)]}
    # P2-2 反向互校：总携弹 < 首发弹架总数 → 战局会按 bullets 截断
    warnings = list((stow_sync or {}).get("warnings") or []) + list((wop_supply or {}).get("warnings") or [])
    st = W.first(t, "ammoStowages")
    if isinstance(st, dict):
        for sk in st.keys():
            sv = W.first(st, str(sk))
            trig = W.gvt(sv, "weaponTrigger")
            if trig and want_trig and trig != want_trig:
                continue
            grp = W.first(sv, "shells")
            if isinstance(grp, dict) and W.gv(grp, "firstStage"):
                ready = sum(int(W.gv(W.first(grp, str(pk)), "count") or 0)
                            for pk in grp.keys()
                            if str(pk) not in ("firstStage", "index", "autoLoad",
                                               "autoloader", "fireEvent",
                                               "explosionEvent", "wreckedPartId")
                            and isinstance(W.first(grp, str(pk)), dict))
                if ready > n:
                    warnings.append("首发弹架 %d 发 > 新总弹量 %d：战局按总弹量封顶，"
                                        "可同时把「待发弹药数」降到 ≤ %d" % (ready, n, n))
    out = {"blk": rel, "bullets": n, "mounts": len(targets), "presetMounts": preset_hits,
           "triggers": triggers, "wrote": wrote,
           "overridesSynced": [x for x in wrote if x.startswith("effects/")],
           "dropOverrides": drop}
    if stow_sync is not None:
        out["stowage"] = stow_sync
    if wop_supply is not None:
        out["wopAmmoSupply"] = wop_supply
    if warnings:
        out["warnings"] = warnings
    return out


@register_kind('ammo_count', groups=('ammo',), needs=('ammo', 'pkg', 'unit'))
def ammo_count(store, ch):
    """char:wpcost 的 ammoCount / maxCount —— 决定“带多少发”。"""
    svc = for_kind(store, ('ammo', 'pkg', 'unit'), 'ammo_count')
    wkey = svc.unit.wpcost_key(ch["unit"]) or ch.get("wpcostKey")
    if not wkey:
        raise KeyError("wpcost 里没有这台载具")
    want = str(ch.get("mod") or "")
    wc = svc.pkg.char.load(W.WPC)
    u = W.first(wc, wkey)
    m = W.first(u, "modifications")
    e, used = None, None
    if isinstance(m, dict):
        # 弹链 id ≠ 改装键名（T-34 家族 28 台 / 67 条受影响）→ 先用 belt2keys 反查真实 modKey，
        # 再按 effects.additiveBulletMod 回指兜底。
        cands = [want] + [str(x) for x in
                          (svc.ammo.ammo_def_map()["belt2keys"].get(want) or [])]
        for k in cands:
            node = W.first(m, k) if k else None
            if isinstance(node, dict):
                e, used = node, k
                break
        if e is None:
            for k in m.keys():
                node = W.first(m, k)
                eff = W.first(node, "effects") if isinstance(node, dict) else None
                if isinstance(eff, dict) and \
                        str(W.gvt(eff, "additiveBulletMod") or "") == want:
                    e, used = node, str(k)
                    break
    if not isinstance(e, dict):
        raise KeyError(f"wpcost/{wkey}/modifications 里没有 {want}")
    if ch.get("ammoCount") not in (None, ""):
        _set_int_checked(e, "ammoCount", int(float(ch["ammoCount"])))
    if ch.get("maxCount") not in (None, ""):
        _set_int_checked(e, "maxCount", int(float(ch["maxCount"])))
    svc.pkg.char.put(W.WPC, wc)
    return {"wpcost": wkey, "mod": used, "requested": want}
