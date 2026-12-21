# -*- coding: utf-8 -*-
"""kind 域：custom（3 个）—— 从 server.py 的 Store._kind_* 机械搬出。

由 tools/split_backend.py 生成（阶段 B），勿手改。重新生成：
    python tools/split_backend.py --phase B --domain custom
"""
from ..registry import register_kind
from ..services import for_kind
from ..core import (_set_float_checked, _set_int_checked, _set_str_checked, _set_bool_checked)  # task-16：字段写入过 schema 校验
from ..core import (
    DEV, Name, PROGRAM_DIR, Path, W, _ammo_key_from_blk, _cache_drop, json, note,
)
import gzip
import math
import shutil
import time


# ---------------------------------------------------------------- fix293：自制核弹（三阶段）
# 阶段二：模板必须是带完整核爆特效的游戏原版核弹（us_b61_5kt 的 bomb 块含
# nuclearExplosionFx=explosion_massive / yield / pressureDamage / near*Power / iconType）。
# 旧模板 us_b28_ang45 缺 nuclearExplosionFx → 只会普通爆炸（"伪核弹"）。
_NUKE_TEMPLATE = "gamedata/weapons/bombguns/us_b61_5kt.blk"
_NUKE_FX_FALLBACK = "gamedata/weapons/bombguns/su_rn_28_nt.blk"
# 核爆字段集：从模板 bomb 块复制进真正生效的弹体节点（炸弹=新 bomb 块；火箭/导弹=rocket 节点）
_NUKE_BOMB_FIELDS = (
    "nuclearExplosionFx", "createVolumetricCloud",
    "nearHitPower", "midHitPower", "farHitPower", "endHitPower",
    "nearArmorPower", "midArmorPower", "farArmorPower", "pressureDamage",
)
_NUKE_YIELD_MIN = 1.0
_NUKE_YIELD_MAX = 10000.0
_NUKE_YIELD_DEFAULT = 5.0
_NUKE_DAMAGE_PER_KT = 40000      # 挂载账本 weaponDamage = yield × 40000


def _nuke_template_node(aces):
    """取核弹模板的 bomb 块（us_b61_5kt）。

    缺 nuclearExplosionFx 时从 su_rn_28_nt 补齐；仍缺 → 抛错中止生成（不产出伪核弹）。
    返回深拷贝后的 bomb 节点。
    """
    rel = aces.resolve(_NUKE_TEMPLATE)
    if not rel:
        raise KeyError("找不到核弹模板 us_b61_5kt.blk（核爆特效源）")
    tb = W.first(aces.load(rel), "bomb")
    if not isinstance(tb, dict):
        raise KeyError("核弹模板 us_b61_5kt 缺少 bomb 块")
    nnode = W.copy.deepcopy(tb)
    if W.first(nnode, "nuclearExplosionFx") is None:
        frel = aces.resolve(_NUKE_FX_FALLBACK)
        fnode = W.first(aces.load(frel), "bomb") if frel else None
        nfx = W.first(fnode, "nuclearExplosionFx") if isinstance(fnode, dict) else None
        if nfx is not None:
            nnode[Name.of("nuclearExplosionFx")] = [W.copy.deepcopy(nfx)]
    if W.first(nnode, "nuclearExplosionFx") is None:
        raise KeyError("核弹模板缺少 nuclearExplosionFx（已尝试从 su_rn_28_nt 补齐）→ 已中止生成，"
                       "避免产出只会普通爆炸的伪核弹")
    return nnode


def _nuke_apply_to_node(node, tpl, yield_val=None):
    """把核爆字段写进「真正生效的弹体节点」（bomb 或 rocket），并写 yield。

    yield_val：用户填的 TNT 当量（kt）；None = 用模板原版（5 kt）。
    """
    for k in _NUKE_BOMB_FIELDS:
        v = W.first(tpl, k)
        if v is not None:
            node[Name.of(k)] = [W.copy.deepcopy(v)]
    if yield_val is not None:
        yv = float(yield_val)
    else:
        yv = W.num_plain(W.gv(tpl, "yield"))
        yv = float(yv) if yv is not None else _NUKE_YIELD_DEFAULT
    _set_float_checked(node, "yield", yv)
    return yv


@register_kind('custom_weapon', groups=('ammo',), needs=('ammo', 'catalog', 'effects', 'lang', 'pkg', 'unit'))
def custom_weapon(store, ch):
    """自制武器：以现有武器为母体，复制出一件新武器并可改装药 / 核弹参数。

        payload: {blk: 母体武器, newId, mode: "conv"|"nuke",
                  fields: {explosiveType, explosiveMass, dragCx, mass, length, yield}}
        常规模式：只改本体的参数；核弹模式（fix293 三阶段）：
          * 母体不限炸弹：炸弹 / 火箭弹 / 导弹（rocketGun 的 rocket 节点）都可以；复合挂架容器、热焰弹/干扰弹/烟幕/榴弹/分配器仍不能；
          * 模板 = us_b61_5kt 的 bomb 块（含 nuclearExplosionFx=explosion_massive 等）；缺则从 su_rn_28_nt 补齐，仍缺中止；
          * 炸弹母体：整块换核弹 bomb + 按母体外形参数（mass/caliber/length/dragCx）覆盖；
          * 火箭/导弹母体：核爆字段直接写进真正生效的 rocket 节点（保留 bulletName/guidance/autopilot/timeFire/force），
            加 explosionEffect/explosionFx=explosion_massive、explosionPatchRadius/rendinstDamageRadius=1500，不再附加 bomb 块；
          * 装药质量/图标在原子弹模式锁定（不写 explosiveType/explosiveMass/iconType，图标强制 bombs_heavy_nuke）；
          * fields["yield"] = TNT 当量（kt，1~10000，留空=原版 5 kt），校验后写入 yield；
          * wpcost 挂载账本写 totalNuclearYield / weaponDamage(=yield×40000) / totalBombCount。
        阻力系数 dragCx 两种模式共用，都能改。
        """
    svc = for_kind(store, ('ammo', 'catalog', 'effects', 'lang', 'pkg', 'unit'), 'custom_weapon')
    src_rel = svc.pkg.aces.resolve(ch["blk"])
    if not src_rel:
        raise KeyError(f"母体武器不存在：{ch.get('blk')}")
    # 热焰弹/干扰弹/烟幕不能当母体（做成核弹不合理）
    _bad = ("flare", "chaff", "counter", "cm_", "ir_flare", "smoke", "grenade", "dispenser")
    if any(b in src_rel.lower() for b in _bad):
        raise KeyError("热焰弹/干扰弹/烟幕类不能作为自制武器母体")
    # 必须整棵树深拷贝：aces.load 返回的是缓存对象，直接改会把母体武器也改掉
    tree = W.copy.deepcopy(svc.pkg.aces.load(src_rel))
    new_id = str(ch.get("newId") or "").strip()
    if not new_id:
        raise KeyError("缺 newId")
    # 防御：newId 唯一性（aces 文件 / 自制配方清单 / 全局弹药目录）
    for _dir in ("bombguns", "rocketguns", "containers"):
        if svc.pkg.aces.resolve("gamedata/weapons/%s/%s.blk" % (_dir, new_id)):
            raise KeyError("自制武器 id 已存在（aces 里已有 %s/%s.blk），请换个新 id" % (_dir, new_id))
    try:
        _recs = json.loads((PROGRAM_DIR / "_custom_weapons.json").read_text(encoding="utf-8"))
    except Exception:
        _recs = []
    if any(isinstance(r, dict) and str(r.get("id") or "").lower() == new_id.lower() for r in _recs):
        raise KeyError("自制武器 id 已存在（配方清单里已有 %s），请换个新 id" % new_id)
    chain_warn = None
    if "_user_user" in new_id.lower():
        chain_warn = ("这个 id 是在一件自制武器上又自制出来的链式名（%s）。能生成，"
                          "但建议起个短一点的独立 id，否则列表里会堆出 xxx_user_user2_user 这种难分辨的名字。"
                      % new_id)
    mode = str(ch.get("mode") or "conv")
    fields = ch.get("fields") or {}
    # ---- 母体是复合挂架（container）→ 复制整个容器，做成「自制挂架」 ----
    # 容器自己没有 bomb/rocket 块（装药在它引用的那枚弹上），所以这里只改三样：
    #   引用哪枚弹（refBlk → tree.blk） / 一次挂几发（bullets） / 挂架自身阻力（dragCx）。
    # 以前母体选挂架时会被换成「里面那枚弹」，结果拿到的是单发弹而不是挂架。
    is_container = bool(W.gv(tree, "container")) or bool(ch.get("isContainer"))
    # 配方要记住「这个容器引用哪枚弹 / 一次挂几发」，重启时 _restore_custom_weapons
    # 才能原样重建；以前不存这两项 → 重启后容器还在，但引用弹和发数被打回母体的值。
    _ref_used = ""
    _bullets_used = None
    if is_container:
        if mode == "nuke":
            raise KeyError("复合挂架母体不能做成原子弹：挂架本身没有装药，核爆参数要套在弹上")
        _ref = str(ch.get("refBlk") or "").strip()
        if _ref:
            _rrel = svc.pkg.aces.resolve(_ref)
            if not _rrel:
                raise KeyError("要引用的弹药不存在：%s" % _ref)
            _set_str_checked(tree, "blk", _rrel)
        _b = ch.get("bullets")
        if _b not in (None, ""):
            try:
                _set_int_checked(tree, "bullets", int(float(_b)))
            except Exception:
                pass
        if fields.get("dragCx") not in (None, ""):
            try:
                _set_float_checked(tree, "dragCx", float(fields["dragCx"]))
            except Exception:
                pass
        # 记下「实际生效」的引用弹 / 发数（含没传、沿用母体的情形），供配方持久化重建用
        _ref_used = str(W.gvt(tree, "blk") or "")
        _bullets_used = W.num_plain(W.gv(tree, "bullets"))
        # 下面那些「改装药参数」的写法对容器无效 —— 给个一次性 dict 兜住，
        # 免得每处都要判空（写进这个 dict 不会影响 tree）。
        node = {}
    else:
        node = W.first(tree, "bomb")
        if not isinstance(node, dict):
            r = W.rocket_of(tree)
            node = r if isinstance(r, dict) else None
        if not isinstance(node, dict):
            raise KeyError("母体武器没有 bomb/rocket 块，不能改装药参数")

    _nuke_yield = None      # 用户填的 TNT 当量（kt）；None=用模板原版 5 kt
    _nuke_tpl = None
    if mode == "nuke":
        # ---- 阶段三：TNT 当量校验（先校验：非法直接中文报错，什么都不写）----
        _yraw = fields.get("yield")
        if _yraw not in (None, ""):
            try:
                _y = float(str(_yraw).strip())
            except Exception:
                raise KeyError("TNT 当量必须是数字（单位 kt）")
            if not math.isfinite(_y):
                raise KeyError("TNT 当量必须是数字（单位 kt）")
            if _y < _NUKE_YIELD_MIN or _y > _NUKE_YIELD_MAX:
                raise KeyError("TNT 当量需在 1～10000 kt 之间，避免生成游戏无法结算的核弹")
            _nuke_yield = _y
        # ---- 阶段二：带完整 nuclearExplosionFx 的核弹模板（缺则补齐，仍缺中止）----
        _nuke_tpl = _nuke_template_node(svc.pkg.aces)
        is_rocket = isinstance(W.rocket_of(tree), dict) and W.first(tree, "bomb") is None
        if is_rocket:
            # 阶段一/二：火箭/导弹母体保留飞行/制导结构（bulletName/guidance/autopilot/timeFire/force…），
            # 把核爆字段直接写进真正生效的 rocket 节点；不再附加 bomb 块（挂 bomb 不会被读取）。
            node = W.rocket_of(tree)
            _nuke_apply_to_node(node, _nuke_tpl, _nuke_yield)
            _set_str_checked(node, "explosionEffect", "explosion_massive")
            _set_str_checked(node, "explosionFx", "explosion_massive")
            _set_float_checked(node, "explosionPatchRadius", 1500.0)
            _set_float_checked(node, "rendinstDamageRadius", 1500.0)
        else:
            # 炸弹母体：bomb 节点整块换成核弹模板，并按母体外形参数（质量/口径/长度/阻力）覆盖
            _mn = node
            nnode = W.copy.deepcopy(_nuke_tpl)
            for k_src, k_dst in (("mass", "mass"), ("caliber", "caliber"),
                                 ("length", "length"), ("dragCx", "dragCx")):
                v = W.gv(_mn, k_src)
                if W.num_plain(v) is not None:
                    _set_float_checked(nnode, k_dst, float(W.num_plain(v)))
            tree[Name.of("bomb")] = [nnode]
            node = nnode
            _nuke_apply_to_node(node, _nuke_tpl, _nuke_yield)

    # 通用字段（原子弹模式锁定装药质量/装药，不写 explosiveType/explosiveMass，避免覆盖核爆模板）
    if mode != "nuke" and fields.get("explosiveType"):
        _set_str_checked(node, "explosiveType", str(fields["explosiveType"]))
    if mode != "nuke" and fields.get("iconType"):
        _set_str_checked(node, "iconType", str(fields["iconType"]))
    for f_key in ("explosiveMass", "dragCx", "mass", "length", "caliber"):
        if f_key == "explosiveMass" and mode == "nuke":
            continue
        if fields.get(f_key) not in (None, ""):
            _set_float_checked(node, f_key, float(fields[f_key]))
    # 破片/杀伤参数（常规弹常用）
    for f_key in ("hitPowerMult", "explodeTreshold"):
        if fields.get(f_key) not in (None, ""):
            _set_float_checked(node, f_key, float(fields[f_key]))
    if mode == "nuke":
        # 图标锁定：原子弹模式强制核弹图标（前端 cw_icon 在原子弹模式禁用）
        _set_str_checked(node, "iconType", "bombs_heavy_nuke")

    if is_container:
        # 容器放在和母体同一个目录（weapons/containers/），别硬塞进 bombguns
        new_rel = src_rel.rsplit("/", 1)[0] + "/" + new_id + ".blk"
    else:
        sub = "bombguns" if "bombguns" in src_rel else ("rocketguns" if "rocketguns" in src_rel else "bombguns")
        new_rel = "gamedata/weapons/%s/%s.blk" % (sub, new_id)
    # 写前校验武器链：弹体节点 / mesh / bulletName 必须能对上（核弹也要过这一关）
    # 容器母体只改了 blk / bullets / dragCx，武器链还是母体原样 → 不再跑弹体校验器。
    if not is_container:
        svc.catalog.validate_weapon_chain(str(ch.get("unit") or ""), tree, new_rel, [], None)
    svc.pkg.aces.put_new(new_rel, tree)
    # 归类标记只存在工具侧清单里，绝不写进武器文件（避免影响游戏导入）
    try:
        svc.catalog.mark_custom_weapon(new_rel, {"rel": new_rel, "id": new_id,
                                           "parent": src_rel, "mode": mode,
                                           "label": str(ch.get("label") or ch.get("displayName") or "").strip()[:60],
                                           "fields": fields,
                                           # 挂架配方：重启后要能原样重建（复制谁 + 引用哪枚弹 + 几发）
                                           "isContainer": bool(is_container),
                                           "refBlk": _ref_used,
                                           "bullets": _bullets_used})
    except Exception:
        pass
    # ---- P2：把新武器登记进 wpcost（否则「＋」/预设编组找不到它，游戏里也挂不上）。
    # 只在给了 unit 时登记（前端会传当前载具）；失败不影响生成。
    try:
        wkey = svc.unit.wpcost_key(str(ch.get("unit") or ""))
        if wkey:
            wc = svc.pkg.char.load(W.WPC)
            u = W.first(wc, wkey)
            ws2 = W.first(u, "weapons") if isinstance(u, dict) else None
            if isinstance(ws2, dict):
                new_key = _ammo_key_from_blk(new_rel) or str(new_id)
                if W.first(ws2, new_key) is None:
                    src_entry = None
                    src_key = _ammo_key_from_blk(src_rel)
                    if src_key:
                        e = W.first(ws2, src_key)
                        if isinstance(e, dict):
                            src_entry = e
                    if not isinstance(src_entry, dict):
                        for k in ws2.keys():
                            e = W.first(ws2, k)
                            if isinstance(e, dict) and bool(W.gv(e, "isWeaponForCustomSlot")):
                                src_entry = e
                                break
                    if isinstance(src_entry, dict):
                        ent = W.copy.deepcopy(src_entry)
                        _set_bool_checked(ent, "isWeaponForCustomSlot", True)
                        if mode == "nuke":
                            # 阶段二/三：挂载账本（wpcost 行）写核弹三件套——游戏 respawn/combat 的
                            # isNuclearWeapon()/伤害结算读它们：totalNuclearYield=当量(kt)、
                            # weaponDamage=每 kt 40000、totalBombCount=1
                            _ny_led = W.num_plain(W.gv(node, "yield"))
                            _ny_led = (float(_ny_led) if _ny_led is not None
                                       else (_nuke_yield if _nuke_yield is not None
                                             else _NUKE_YIELD_DEFAULT))
                            _set_float_checked(ent, "totalNuclearYield", float(_ny_led))
                            _set_int_checked(ent, "weaponDamage",
                                             int(round(float(_ny_led) * _NUKE_DAMAGE_PER_KT)))
                            _set_int_checked(ent, "totalBombCount", 1)
                            # 火箭/导弹核弹：母体 bulletType 可能是 smoke_tank 等非常规值，
                            # weapon_kind_of 判不出类别 → 会沿用回退条目的炸弹/ATGM mask；
                            # 按火箭类（0x20，与原生火箭条目一致）写
                            if W.first(tree, "bomb") is None and isinstance(W.rocket_of(tree), dict):
                                _set_int_checked(ent, "weaponmask", 0x20)
                        try:
                            node2, _ = svc.ammo.mount_ammo_node(new_rel)
                            mask, bt = svc.ammo.weapon_kind_of(node2)
                            if mask:
                                _set_int_checked(ent, "weaponmask", int(mask))
                            if "aam" in bt and W.gvt(ent, "aamGuidanceType") is None:
                                _set_str_checked(ent, "aamGuidanceType", "default")
                        except Exception:
                            pass
                        ws2[Name.of(new_key)] = [ent]
                        svc.pkg.char.put(W.WPC, wc)
    except Exception as _e:
        note("自制武器登记 wpcost 失败（不影响生成）：%r" % (_e,))
    # ---- 显示名（用户要求：文件名/内部 id 与「游戏内显示名」分离）----
    # 以前游戏里显示的是 lang 里 `weapons/<wpcost键>` 的名字，自制武器没登记 → 只能看到
    # 一串文件名/空名。这里把玩家填的「显示名」登记进 lang/units_weaponry.csv（复制母体同类
    # 条目的列结构再改 ID+译文，即 W.lang_add_key 的既有做法，lang 哈希随装机一起更新）。
    # **文件名 / id 完全不变**（挂载、配方、wpcost 引用都靠它）。
    _disp = str(ch.get("label") or ch.get("displayName") or "").strip()[:60]
    _lang_info = None
    if _disp:
        try:
            _src_lang_id = _ammo_key_from_blk(src_rel) or ""
            _new_lang_id = _ammo_key_from_blk(new_rel) or new_id
            # 优先用**母体自己的 lang 行**当模板（这样「描述/短名」等列从母体继承，语义正确）；
            # 母体键可能写成 wpcost 键（bombguns_xxx）或裸文件名（xxx）两种形态，逐个试，
            # 命中再写（避免 lang_add_key 的 fallback 借到不相干条目、写出牛头不对马嘴的描述）。
            _stem = src_rel.rsplit("/", 1)[-1][:-4]
            _cand = [c for c in (_src_lang_id, _stem) if c]
            _tpl_src = None
            for _c in _cand:
                try:
                    for _rel, _pat in W.LANG_PATTERNS:
                        _rows, _bom = W.lang_rows(svc.lang.package, _rel)
                        _k = _pat.format(id=_c)
                        if W.lang_find(_rows, _k) >= 0 or W.lang_find(_rows, _k + "/short") >= 0:
                            _tpl_src = _c
                            break
                except Exception:
                    pass
                if _tpl_src:
                    break
            _lang_info = W.lang_add_key(
                svc.lang.package, _tpl_src or _src_lang_id or _new_lang_id, _new_lang_id,
                label_cn=_disp, prefer="weaponry")
        except Exception as _le:
            note("自制武器登记显示名失败（不影响生成）：%r" % (_le,))
    try:
        _cache_drop("ammo_library", "ammo_catalog")   # 新建后列表要能立刻出现
    except Exception:
        pass
    svc.ammo.invalidate_ammo_cat()     # 内存目录视图也必须重算（否则仍返回旧列表，看不到新武器）
    svc.ammo.invalidate_ammo_lib()
    _mounted = 0
    try:
        _mounted = int(svc.effects.mod_weapon_mounts().get(new_rel.lower(), 0) or 0)
    except Exception:
        _mounted = 0
    _out = {"newRel": new_rel, "newId": new_id, "mode": mode,
            "displayName": _disp or None,
            "lang": _lang_info,
            "parent": src_rel,
            "iconType": W.gvt(node, "iconType"),
            "hasPressure": isinstance(W.first(node, "pressureDamage"), dict),
            # 只写进 aces 容器 ≠ 游戏里能挂：没挂载时给明确引导
            "mounted": _mounted,
            "mountState": (f"已挂载 {_mounted} 个挂点" if _mounted > 0
                           else "未挂载（游戏内不可见）"),
            "note": ("已写入容器（aces），但还没挂到任何挂点 → 游戏内看不到。"
                         "请到「挂载」页用「＋ 弹药」把它加到某个挂点，再点「保存并安装」。"
                     if _mounted <= 0 else
                     "已写入容器，并且已经挂到 %d 个挂点（游戏内可见）。" % _mounted)}
    if mode == "nuke":
        # fix293：核弹模式回显当量与账本折算（供前端/接口确认；常规模式不加这些键）
        _ny_out = W.num_plain(W.gv(node, "yield"))
        _ny_out = float(_ny_out) if _ny_out is not None else _NUKE_YIELD_DEFAULT
        _out["nuclearYield"] = _ny_out
        _out["weaponDamage"] = int(round(_ny_out * _NUKE_DAMAGE_PER_KT))
    if chain_warn:
        _out["warning"] = chain_warn
    return _out




_TRASH_DIR = PROGRAM_DIR / "work" / "_custom_weapon_trash"


def _trash_save(rel, recipe, raw_blk):
    """删除前把配方 + 武器文件存进回收站；返回目录路径。

    fix296：同一秒批量删多条（如 nest_cleanup 清 39 个旧套娃容器）不能共用同一目录——
    否则 recipe.json 互相覆盖、只剩最后一条能恢复。按时间戳取唯一目录（同秒追加 _2/_3…）；
    文件名不再重复加 .blk（旧实现 `xxx.blk.blk`）。
    """
    ts = time.strftime("%Y%m%d-%H%M%S")
    d = _TRASH_DIR / ts
    _n = 2
    while d.exists():
        d = _TRASH_DIR / ("%s_%d" % (ts, _n))
        _n += 1
    d.mkdir(parents=True, exist_ok=True)
    meta = {"rel": rel, "recipe": recipe, "when": ts}
    (d / "recipe.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    if raw_blk:
        name = rel.rsplit("/", 1)[-1]
        if name.lower().endswith(".blk"):
            name = name[:-4]
        (d / (name + ".blk")).write_bytes(raw_blk)
    return str(d)


def _trash_list():
    if not _TRASH_DIR.is_dir():
        return []
    out = []
    for d in sorted(_TRASH_DIR.iterdir(), reverse=True):
        rp = d / "recipe.json"
        if not rp.is_file():
            continue
        try:
            meta = json.loads(rp.read_text(encoding="utf-8"))
        except Exception:
            continue
        blk = [p.name for p in d.glob("*.blk")]
        out.append({"dir": str(d), "when": d.name, "rel": meta.get("rel"),
                    "id": (meta.get("recipe") or {}).get("id"), "blkFiles": blk})
    return out


@register_kind('custom_weapon_trash_list', groups=(), needs=())
def custom_weapon_trash_list(store, ch):
    return {"items": _trash_list()[:50], "dir": str(_TRASH_DIR)}


@register_kind('custom_weapon_restore', groups=('ammo',), needs=('ammo', 'catalog', 'effects', 'pkg'))
def custom_weapon_restore(store, ch):
    """从回收站恢复一件自制武器（配方 + aces 文件），默认恢复最近一次删除。"""
    svc = for_kind(store, ('ammo', 'catalog', 'effects', 'pkg'), 'custom_weapon_restore')
    which = str(ch.get("dir") or "").strip()
    items = _trash_list()
    if not items:
        raise KeyError("回收站为空（没有可恢复的自制武器）")
    rec = next((x for x in items if which and x["dir"] == which), None) or items[0]
    d = Path(rec["dir"])
    meta = json.loads((d / "recipe.json").read_text(encoding="utf-8"))
    rel = str(meta.get("rel") or "")
    recipe = meta.get("recipe") or {}
    if not rel:
        raise KeyError("回收站记录缺 rel")
    blks = list(d.glob("*.blk"))
    if blks:
        raw = blks[0].read_bytes()
        svc.pkg.aces.put_new(rel, W.dec(raw, svc.pkg.aces.arch))
    try:
        svc.catalog.mark_custom_weapon(rel, recipe)
    except Exception:
        pass
    # 删掉回收站记录（避免重复恢复）
    try:
        shutil.rmtree(d)
    except Exception:
        pass
    try:
        _cache_drop("ammo_library", "ammo_catalog")
        svc.ammo.invalidate_ammo_cat(); svc.ammo.invalidate_ammo_lib()
    except Exception:
        pass
    return {"ok": True, "restored": rel, "from": rec["when"],
            "note": "已从回收站恢复 %s（挂在机体上的预设需重新挂）" % rel}


@register_kind('custom_weapon_remove', groups=('ammo',), needs=('ammo', 'effects', 'pkg'))
def custom_weapon_remove(store, ch):
    """删除一件自制武器：清配方 + aces 文件 + 挂载账本（已挂载的挂点会一并卸掉）。

        与 `_kind_custom_weapon` 反向：生成写了 aces 文件 + `_custom_weapons.json` 配方，
        删除就把这两处清掉；若它还挂在挂点上，再走一次卸挂载（wpcost + 机体预设）。
        """
    svc = for_kind(store, ('ammo', 'effects', 'pkg'), 'custom_weapon_remove')
    raw = str(ch.get("rel") or ch.get("blk") or "").strip()
    if not raw:
        raise KeyError("缺 rel（自制武器的 blk 路径）")
    recipes = svc.effects.mod_weapon_recipes()
    # rel 归一：前端可能传 ① 归档成员路径 ② wpcost 键（bombguns_xxx）③ 裸文件名。
    # 以前只按「小写成员路径」精确匹配配方 → 传键/文件名时**配方删不掉**，
    # 重启后 _restore_custom_weapons 又照着配方把武器建回来 = 「删了还在 / 多冒一个」。
    rel = raw.replace("\\", "/").lstrip("/").lower()
    matched_by = "rel"
    if rel not in recipes:
        cands = []
        try:
            r2 = svc.pkg.aces.resolve(raw)
            if r2:
                cands.append(str(r2).replace("\\", "/").lstrip("/").lower())
        except Exception:
            pass
        cands += [rel, rel + ".blk"]
        stem = rel.rsplit("/", 1)[-1]
        if stem.endswith(".blk"):
            stem = stem[:-4]
        for k in list(recipes.keys()):
            rid = str((recipes[k] or {}).get("id") or "").lower()
            if not rid:
                continue
            _base = k.rsplit("/", 1)[-1][:-4]
            # 传进来的可能是 wpcost 键（bombguns_xxx）/目录前缀形式，用「后缀匹配」兜底
            if (rid == stem or _base == stem
                    or stem.endswith("_" + rid) or stem.endswith("_" + _base)
                    or _base.endswith("_" + stem)):
                cands.append(k)
        for c in cands:
            if c in recipes:
                rel = c
                matched_by = "id/alias"
                break
    had_recipe = rel in recipes
    # ---- 回收站：删除前存配方 + 武器文件（支持撤销）
    trash_dir = None
    try:
        _raw = svc.pkg.aces.raw(rel) if svc.pkg.aces.find(rel) else None
    except Exception:
        _raw = None
    try:
        trash_dir = _trash_save(rel, recipes.get(rel) or {}, _raw)
    except Exception as _te:
        note("回收站保存失败（继续删除）：%r" % (_te,))
    # ---- unmountAll：先卸掉所有引用它的挂载（机体预设 + wpcost custom 条目）
    unmounted = []
    if ch.get("unmountAll"):
        key = _ammo_key_from_blk(rel)
        units = []
        try:
            wc = svc.pkg.char.load(W.WPC)
            for uk in wc.keys():
                u = W.first(wc, uk)
                cps = W.first(u, "custom_presets") if isinstance(u, dict) else None
                if isinstance(cps, dict):
                    for pn in cps.keys():
                        ammo = W.first(cps, str(pn))
                        if isinstance(ammo, dict) and (key and key in [str(k) for k in ammo.keys()]):
                            units.append(str(uk)); break
        except Exception:
            pass
        for u in units:
            try:
                from .loadout.hardpoints import hardpoint_remove_ammo
                r = hardpoint_remove_ammo(store, {"unit": u, "blk": rel})
                unmounted.append({"unit": u, "removed": (r or {}).get("removed")})
            except Exception as _ue:
                unmounted.append({"unit": u, "error": repr(_ue)})
    if had_recipe:
        recipes.pop(rel, None)
    try:
        p = PROGRAM_DIR / "_custom_weapons.json"
        p.write_text(json.dumps(list(recipes.values()), ensure_ascii=False, indent=1),
                     encoding="utf-8")
    except Exception:
        pass
    try:
        svc.effects.mod_weapon_set().discard(rel)
    except Exception:
        pass
    svc.effects.invalidate_mod_mounts()
    removed_blk = False
    try:
        if svc.pkg.aces.find(rel):
            svc.pkg.aces.remove_new(rel)      # put_new 登记的新成员才能 remove_new
            removed_blk = True
    except Exception:
        pass
    mounts = 0
    try:
        mounts = int(svc.effects.mod_weapon_mounts().get(rel, 0) or 0)
    except Exception:
        mounts = 0
    # 删除后必须让弹药库/弹药目录的磁盘缓存失效：改动只在内存（归档指纹没变），
    # 不清就会读回「删除前」的列表 → 界面上删了还在。
    try:
        _cache_drop("ammo_library", "ammo_catalog")
    except Exception:
        pass
    # 内存缓存也要显式作废：删除后 aces.edited 可能已经空了，
    # apply() 末尾的 `if self.aces.edited:` 不再成立 → _ammo_cat 不清就会继续返回旧目录
    # （用户看到的「删了还在显示」）。
    svc.ammo.invalidate_ammo_cat()
    svc.ammo.invalidate_ammo_lib()
    return {"rel": rel, "matchedBy": matched_by,
            "hadRecipe": had_recipe, "blkRemoved": removed_blk,
            "mounts": mounts, "unmounted": unmounted, "trash": trash_dir,
            "note": ("已删除配方 + 容器文件。" if mounts <= 0 else
                     "配方 + 容器文件已删，但它还挂在 %d 个挂点上——"
                         "请到「挂载」页卸掉这些挂载后再「保存并安装」。" % mounts)}


# ---------------------------------------------------------------- 原版性能表（查表还原）
_ORIG_SPEC = None


def _orig_spec_doc():
    """懒加载 data/original-vehicle-spec.json.gz（随工具分发、由 tools/extract_original_spec.py 生成）。"""
    global _ORIG_SPEC
    if _ORIG_SPEC is not None:
        return _ORIG_SPEC
    doc = {}
    try:
        path = Path(PROGRAM_DIR) / "data" / "original-vehicle-spec.json.gz"
        if path.is_file():
            with gzip.open(path, "rt", encoding="utf-8") as f:
                doc = json.load(f)
    except Exception as exc:
        note("原版性能表读取失败（%s）：%r" % ("data/original-vehicle-spec.json.gz", exc))
        doc = {}
    _ORIG_SPEC = doc if isinstance(doc, dict) else {}
    return _ORIG_SPEC


def _orig_spec_entry(unit):
    doc = _orig_spec_doc()
    units = doc.get("units") if isinstance(doc, dict) else None
    if not isinstance(units, dict):
        return None
    ent = units.get(unit)
    if ent is None:
        low = str(unit).lower()
        for k, v in units.items():
            if str(k).lower() == low:
                ent = v
                break
    return ent if isinstance(ent, dict) else None


@register_kind('restore_vehicle', groups=(), needs=('catalog', 'pkg', 'unit'))
def restore_vehicle(store, ch):
    """一键还原：把该载具「本体数据」（单位 blk）还原成**原版**初始值。

        数据源（task-10 定稿，逐级兜底、每级都有明确说明）：
          ① **每车原版快照** `work/original-baseline/<clientVersion>/<unit>.blk`
             —— 首次编辑该车前自动存的原版字节，同版本、逐字节原样，**只读、不参与装机双写**；
          ② `work/backups/aces-original.vromfs.bin`（通常旧版本 → 逐字段合并，保留新版本字段）；
          ③ `data/client-base/<ver>/aces.vromfs.bin`（同版本，但**含工具改动**，只能兜底并给警告）。
        三个源都没有 → 明确报「该载具无原版可还原」（mod 新增载具属于这种）。

        两种还原方式（按数据源与当前客户端的版本是否一致决定）：
          * **同版本**（client-base，或原版备份恰好同版本）→ 整棵 blk 替换，最彻底；
          * **跨版本**（原版备份通常是较早版本）→ 用 `W.restore_values_from()` **逐字段**把
            原值合并进来，**保留**当前版本新增的字段/部件（整包替换会把 2.61 新增的
            stopSignalLights/油箱部件等抹掉 → 载具结构损坏）。

        只动 aces.vromfs.bin 里的单位 blk（gamedata/units/*/*.blk、gamedata/flightmodels/*.blk），
        不含经济（char/wpcost.blk）、语言（lang）、目录（unit-catalog.json）。
        实现 = 直接写回 self.aces.edited[rel]；逐字段 diff 由 /api/pending 自动生成，落地仍走 /api/install。
        mod 新增载具（两个源里都没有对应 blk）→ 报「无原版可还原」，前端据此把按钮置灰。
        """
    svc = for_kind(store, ('catalog', 'pkg', 'unit'), 'restore_vehicle')
    unit = str(ch.get("unit") or "").strip()
    if not unit:
        raise KeyError("缺少 unit")
    _kind, rel = svc.unit.rel(unit)
    if not rel:
        raise KeyError(f"找不到载具 {unit}（tankmodels / ships / flightmodels / humans 都没有）")
    # 与「当前 client 归档」比，而不是与内存里的 edited 比：还原要覆盖掉所有未安装改动。
    with svc.pkg.aces.lock:
        cur = W.dec(svc.pkg.aces.raw(rel), svc.pkg.aces.arch)
    target, source, cross, added = None, None, False, 0
    # ① 每车原版快照（同版本、逐字节原样）——最可靠，优先
    # ⓪ 原版性能表（随工具分发、带 sha 校验）：按表里的 blkPath 从原版 aces 取原文解码
    _spec = _orig_spec_entry(unit)
    snap_raw = None
    # fix364：表条目的 blkPath 不是本车 unit blk 本体时不能用（见 extract_original_spec 的 stem 撞名 bug：
    # 飞机被 performance/<u>.blk 或 fm/<u>.blk 覆盖了）。以前会拿错文件的树写进 unit blk → 整台车结构损坏。
    if isinstance(_spec, dict) and _spec.get("blkPath") and str(_spec.get("blkPath")).lower() != str(rel).lower():
        note("原版性能表条目 blkPath 不是本车 unit blk 本体（表 %s / 实际 %s）→ 跳过查表还原，改用快照/备份"
             % (_spec.get("blkPath"), rel))
        _spec = None
    if isinstance(_spec, dict) and _spec.get("blkPath") and _spec.get("rawSha256"):
        try:
            import hashlib as _hl
            # 先比「建表基线」与当前 BASE_ACES 整包 sha：不一致 = client-base 已被重建/换版本，
            # rawSha 绑定旧基线，改用下一级数据源（原版快照/备份）并明确警告，不静默忽略。
            _doc = _orig_spec_doc()
            _tbase = str((((_doc.get("source") or {}).get("aces") or {}).get("sha256") or ""))
            _bp0 = Path(W.BASE_ACES)
            _bsha = _hl.sha256(_bp0.read_bytes()).hexdigest() if _bp0.is_file() else ""
            if _tbase and _bsha and _tbase != _bsha:
                note("原版性能表基线构建已变化（表 %s… / 当前 base %s…）：跳过表 rawSha 校验，"
                     "改用原版快照/备份还原（%s）" % (_tbase[:12], _bsha[:12], unit))
                raise ValueError("baseline-changed")
            _bp = W.Package("aces", W.BASE_ACES)
            _bp.open()
            try:
                _raw = _bp.raw(_spec["blkPath"])
                _sha = _hl.sha256(_raw).hexdigest() if isinstance(_raw, bytes) else ""
                if _sha != _spec["rawSha256"]:
                    raise ValueError("基线 sha 不匹配（表 %s… / 实际 %s…）"
                                     % (_spec["rawSha256"][:12], _sha[:12]))
                target = W.dec(_raw, _bp.arch)
            finally:
                _bp.close()
            source = "原版性能表"
        except Exception as _se:
            note("原版性能表还原失败（%s）：%r —— 改用下一级数据源" % (unit, _se))
            target = None
    if target is None:
        snap_raw = W.baseline_load(unit)
    if snap_raw:
        try:
            # fix364：zstd dctx 非线程安全 —— 解码必须持包锁（后台预热线程同时用同一个 dctx；
            # 不持锁时实测 30 次里 23 次 ComposeError → 快照白存，退化成跨版本合并）。
            with svc.pkg.aces.lock:
                target = W.dec(snap_raw, svc.pkg.aces.arch)
            source = "每车原版快照"
        except Exception as e:
            note("原版快照解不开（%s）：%r —— 改用下一级数据源" % (W.baseline_path(unit), e))
            target = None
    if target is None:
        # ② 原版备份（aces-original，通常旧版本 → 逐字段合并）/ ③ client-base（同版本但含工具改动）
        src = svc.unit.original_src(unit, rel)
        if src is None:
            raise KeyError(
                "该载具无原版可还原：①每车快照 %s 不存在；②原版备份 %s 里没有 %s；"
                    "③client-base %s 里也没有。mod 新增载具属于这种（原版本就没有它），无需还原。"
                % (W.baseline_path(unit), getattr(W, "ORIGINAL_ACES", "—"), rel, W.BASE_ACES))
        label, src_path, base, orig_rel = src
        orig = base.load(orig_rel)
        source = label
        same_ver = (W.archive_version(src_path) == "%d.%d.%d.%d" % tuple(W.VERSION))
        if same_ver:
            target = orig                      # 同版本：整棵替换
        else:
            target = W.copy.deepcopy(cur)      # 跨版本：复制当前树后按字段覆盖原值
            st = W.restore_values_from(target, orig)
            added = int(st.get("added") or 0)
            cross = True
    note_txt = None
    if source == "client-base":
        note_txt = ("注意：这份 client-base 是「原厂 + 工具改动」的资源包，可能不含真正的原版值"
                        "（DEF-102）——建议先给该车补一份原版快照（编辑任意字段即可自动生成）")
    # 经济：表里有原始 wpcost 值就一并写回（需安装）
    _eco_ok = 0
    try:
        _eco = (_spec or {}).get("economy") if isinstance(_spec, dict) else None
        if isinstance(_eco, dict) and _eco:
            _wc = svc.pkg.char.load(W.WPC)
            _wkey = svc.unit.wpcost_key(unit) or unit
            _wu = W.first(_wc, _wkey)
            if isinstance(_wu, dict):
                for _f, _v in _eco.items():
                    try:
                        if isinstance(_v, bool):
                            _set_bool_checked(_wu, _f, _v)
                        elif isinstance(_v, int):
                            _set_int_checked(_wu, _f, _v)
                        elif isinstance(_v, float):
                            _set_float_checked(_wu, _f, _v)
                        else:
                            continue
                        _eco_ok += 1
                    except Exception:
                        continue
                if _eco_ok:
                    svc.pkg.char.put(W.WPC, _wc)
    except Exception as _ee:
        note("原版经济写回失败（%s）：%r" % (unit, _ee))
    n = svc.catalog.tree_diff_count(cur, target)
    if n == 0:
        # 已安装归档 == 原版，但内存里可能还有「未安装改动」（pending/edited）。
        # 用户点还原 = 丢弃该车本体全部改动（含未安装的）——必须显式报告 pendingCleared，
        # 不能静默 pop 后只说「已是原版」（用户实测「还原没反应/功能消失」就是这个）。
        _pend = None
        try:
            _ed = svc.pkg.aces.edited
            _pend = _ed.get(rel)
            if _pend is None:
                for _k, _v in _ed.items():
                    if str(_k).lower() == str(rel).lower():
                        _pend = _v
                        break
        except Exception:
            _pend = None
        _pc = 0
        try:
            _pd = store.pending() or {}
            for _row in (_pd.get("rows") or []):
                if (str(_row.get("container") or "").lower() == "aces"
                        and str(_row.get("path") or "").lower() == str(rel).lower()):
                    _pc += 1
        except Exception:
            _pc = 0
        if _pc == 0 and _pend is not None:
            _pc = 1   # pending 树存在但拿不到逐条明细：至少报告“有未安装改动被丢弃”
        svc.pkg.aces.edited.pop(rel, None)
        svc.pkg.aces._trees.pop(rel, None)
        _note = ("该载具本体已是原版；已丢弃 %d 处未安装改动" % _pc) if _pc else "该载具已是原版，无需还原"
        _led = 0
        try:
            _led = DEV.clear_ledger(unit)   # fix287：整车已回底包 → 设备台账失效，清掉
        except Exception:
            _led = 0
        out = {"restored": False, "count": 0, "blk": rel, "source": source,
               "crossVersion": cross, "note": _note,
               "pendingCleared": _pc, "economyRestored": _eco_ok,
               "deviceLedgersCleared": _led}
        if note_txt:
            out["warnings"] = [note_txt]
        return out
    svc.pkg.aces.put(rel, target)
    # fix287：一键还原后整车设备注入也没了 → 清掉该车设备台账（否则旧 added_paths/快照悬空，
    # 下次取消勾选/恢复原厂会按过期路径误操作）。重新勾选设备会重建台账。
    _led = 0
    try:
        _led = DEV.clear_ledger(unit)
    except Exception:
        _led = 0
    out = {"restored": True, "count": n, "blk": rel, "source": source,
           "crossVersion": cross, "added": added, "economyRestored": _eco_ok,
           "deviceLedgersCleared": _led}
    if note_txt:
        out["warnings"] = [note_txt]
    return out
