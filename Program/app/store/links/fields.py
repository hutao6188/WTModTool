# -*- coding: utf-8 -*-
"""app/store/links/fields.py —— A1 机械拆分（方法体逐字符未改）。"""

from ...core import (
    MESH, N, Name, PROGRAM_DIR, Path, SYNC, W, _archive_readable, _collect_field_options,
    _is_edited, _mp_scan_field_options, _pool_map, hashlib, json, note,
    _same_blk,
)

class FieldsMixin:
    """A1 子 mixin（fields）：方法体逐字符未改。"""

    def _validate_weapon_chain(self, unit, tree, weapon_rel, holders, unit_tree=None):
        """写盘前校验「武器链」：弹体存在 + 模型存在 + emitter 在模型节点里。

        链（任一层断 = 游戏丢弃整行，甚至整张挂载菜单打不开）：
          武器 blk → 弹药节点(bomb/rocket) → 弹体模型 mesh / bulletName → emitter(模型节点)

        拒绝写入的情形：
          * 武器树里既没有 bomb/rocket 也没有 container 引用（空武器）；
          * 炸弹/火箭 mesh 为空；container 的 blk 引用解不到真实弹药；
          * rocket 的 bulletName 指向不存在的弹体 blk；
          * 预设 Weapon 的 emitter 既不在模型节点名里、也不在该机现有预设的 emitter 集合里。
        """
        if not isinstance(tree, dict):
            raise KeyError(f"挂载失败：新武器 {weapon_rel} 不是合法 blk 树，已中止")
        # 弹药节点：直接用「已加载的树」解（此刻 weapon_rel 还没 put_new 进归档，不能 load(weapon_rel)），
        # 覆盖 bomb/rocket/torpedo/bullet[].rocket/container 引用/weaponPresets 预设文件 多种形态。
        node, atree = self._ammo_node_of_tree(tree)
        if not isinstance(node, dict):
            raise KeyError(
                f"挂载失败：{weapon_rel} 里解不出弹药节点（bomb/rocket/torpedo，container 也递归不到），"
                "游戏会把它当成空武器 → 已中止，未写入任何改动。")
        # 弹体模型：炸弹/火箭的 3D 资源名在武器根节点 mesh（容器看被引用弹药）
        mesh = (W.gvt(atree, "mesh") or "").strip() if isinstance(atree, dict) else ""
        if not mesh and not bool(W.gv(tree, "container")):
            raise KeyError(f"挂载失败：{weapon_rel} 缺 mesh（弹体模型名），"
                           "游戏里这一行会因弹体模型缺失被整行丢弃，已中止。")
        if mesh:
            names = self._grp_name_set()
            if names and mesh.lower() not in names:
                raise KeyError(
                    f"挂载失败：mesh={mesh} 在任何 .grp 模型包里都找不到"
                    "（弹体模型缺失 → 游戏整行丢弃挂载），已中止。")
        # 火箭/导弹的 bulletName 必须非空（游戏靠它认这发弹）；炸弹走 bulletType
        bn = (W.gvt(node, "bulletName") or "").strip()
        bt = (W.gvt(node, "bulletType") or "").strip()
        is_rocket = isinstance(W.rocket_of(tree), dict) if isinstance(tree, dict) else False
        if is_rocket and not bn and not bt:
            raise KeyError(f"挂载失败：{weapon_rel} 的 rocket 既没有 bulletName 也没有 bulletType，"
                           "游戏会 not found bullets，已中止。")
        # emitter：必须在模型节点里（或至少是该机现有预设用过的 emitter）
        existing = self._unit_emitters(unit_tree) if isinstance(unit_tree, dict) else set()
        nodes = self._model_node_names(unit)
        # seeker_optics（导引头视角修复）在同一轮 save 里还要用同一份模型节点表；
        # 模型解码不便宜，把刚算出的结果留给同轮 helper 复用（不参与任何判断）。
        try:
            self._last_model_nodes = (str(unit), nodes)
        except Exception:
            pass
        for pt in (holders or []):
            for w in W.all_of(pt, "Weapon"):
                if not isinstance(w, dict):
                    continue
                em = (W.gvt(w, "emitter") or "").strip()
                if not em:
                    raise KeyError(f"挂载失败：{unit} 的预设 Weapon 没有 emitter（模型挂点节点），已中止")
                low = em.lower()
                if nodes is not None and low in nodes:
                    continue
                if low in existing:
                    continue
                raise KeyError(
                    f"挂载失败：emitter={em} 不在 {unit} 的模型节点里（也不在该机任何现有预设里）。"
                    "这就是 J-35 那种「挂载菜单空白/整行丢弃」的根因，已中止，未写入任何改动。")
        return True

    def _align_wpcost_ammo_fields(self, ent, tree, node):
        """按新弹药的真实类别把 wpcost 条目里「串类别」的字段清掉，核弹补 yield。

        实测踩坑：给 Su-30SM2 挂核弹时，源条目回退到第一个 isWeaponForCustomSlot
        条目（KH-38MT），把 `atgmVisibilityType=infraRed` 抄进了炸弹行；预设的
        iconType 也照抄成 `missile_type_b_air_to_air`。核弹还缺 `totalNuclearYield`
        → 游戏按普通炸弹处理（但武器 iconType 是 bombs_heavy_nuke）。
        """
        if not isinstance(ent, dict) or not isinstance(node, dict):
            return ent
        bt = str(W.gvt(node, "bulletType") or "").lower()
        icon = str(W.gvt(node, "iconType") or "")
        is_aam = "aam" in bt
        is_atgm = "atgm" in bt
        is_bomb = "bomb" in bt
        drop = []
        if not is_aam:
            drop.append("aamGuidanceType")
        if not is_atgm:
            drop += ["atgmVisibilityType", "atgmVisibilityTypeInternal"]
        if not (is_bomb and "guided" in bt):
            drop.append("guidedBombVisibilityType")
        for k in drop:
            try:
                ent.pop(Name.of(k), None)
            except Exception:
                pass
        # 核弹：iconType=bombs_heavy_nuke 的武器必须在 wpcost 行里带 totalNuclearYield，
        # 否则 respawn/combat 的 isNuclearWeapon() 认不出它是核弹（按普通炸弹结算）。
        if icon == "bombs_heavy_nuke" or "nuke" in bt:
            y = W.num_plain(W.gv(node, "yield"))
            if y is None:
                y = W.num_plain(W.gv(node, "explosiveMass"))
                y = (float(y) / 1000.0) if y else None
            if y:
                yv = float(y)
                W.set_int(ent, "totalNuclearYield", max(1, int(round(yv))))
                # fix294：挂载时把核弹账本补齐——weaponDamage 按当量结算（每 kt 40000），
                # 不是母体弹的 explosiveMass×100；火箭核弹（无 bomb 块、rocket 走 rocketGun）
                # 的 weaponmask 按火箭类 32（母体 bulletType=smoke_tank 时 weapon_kind_of 判不出，
                # 会沿用回退条目的炸弹 mask=8 → 游戏按炸弹类解析）。
                # 只对「弹药行」生效（整机预设行带 sum_weapons，不改它的聚合统计）。
                if W.first(ent, "sum_weapons") is None:
                    try:
                        W.set_int(ent, "weaponDamage", int(round(yv * 40000.0)))
                        if W.first(tree, "bomb") is None and isinstance(W.rocket_of(tree), dict):
                            W.set_int(ent, "weaponmask", 0x20)
                        if W.first(tree, "container") is None:
                            W.set_int(ent, "totalBombCount", 1)
                    except Exception:
                        pass
        return ent
