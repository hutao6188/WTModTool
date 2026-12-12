# -*- coding: utf-8 -*-
"""kind 域：misc（2 个）—— 从 server.py 的 Store._kind_* 机械搬出。

由 tools/split_backend.py 生成（阶段 B），勿手改。重新生成：
    python tools/split_backend.py --phase B --domain misc
"""
from ..registry import register_kind
from ..services import for_kind
from ..core import (
    Name, W, json,
)


@register_kind('crew_repair', groups=(), needs=('catalog',))
def crew_repair(store, ch):
    """修复乘员经验/技能点越界（游戏后端对 earnedExperience 的硬上限是 10,000,000）。

        报错原文（游戏后端 backend/profile_progression.py 抛的，不是本工具）：
            "Earned crew research experience must be an integer between 0 and 10000000"
        触发条件：存档 profile.sqlite3 的 crewSkills 里 earnedExperience 累积到 ≥ 10,000,000，
        或该字段被写成浮点/负数；下一次战斗结算就会整单失败。
        本入口把乘员数值统一「取整 + clamp」后写回 sqlite3（revision+1）与 profile.json 快照。
        """
    svc = for_kind(store, ('catalog',), 'crew_repair')
    save_dir = svc.catalog.game_save_dir()
    if save_dir is None:
        raise KeyError("找不到 Save/<账号> 目录")
    db = save_dir / "profile.sqlite3"
    if not db.is_file():
        raise KeyError("找不到 profile.sqlite3")
    import sqlite3
    try:
        conn = sqlite3.connect(str(db))
    except Exception as e:
        raise KeyError("打开存档失败：%r" % (e,))
    new_rev = None
    prof = None
    try:
        row = conn.execute("SELECT revision,value FROM profile WHERE id=1").fetchone()
        if not row:
            raise KeyError("profile 表为空")
        rev, val = row
        prof = json.loads(val)
        changed = W.clamp_crew(prof)
        if not changed:
            return {"ok": True, "changed": [], "changedCount": 0, "revision": rev,
                    "note": "乘员数值都在合法区间，无需修复"}
        new_rev = int(rev or 0) + 1
        conn.execute("UPDATE profile SET revision=?,value=? WHERE id=1",
                     (new_rev, json.dumps(prof, ensure_ascii=False, separators=(",", ":"))))
        conn.commit()
    finally:
        try:
            conn.close()
        except Exception:
            pass
    # profile.json 只是快照：写失败不影响 sqlite 权威数据
    try:
        jp = save_dir / "profile.json"
        jp.write_text(json.dumps({"schemaVersion": prof.get("schemaVersion", 2),
                                  "revision": new_rev, "profile": prof},
                                 ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
    return {"ok": True, "changed": changed[:50], "changedCount": len(changed),
            "revision": new_rev, "saveDir": str(save_dir)}


@register_kind('unset_leaf', groups=(), needs=('ammo', 'effects', 'pkg'))
def unset_leaf(store, ch):
    """删除一个标量叶子（原地 pop）。只用于「工具写进去、原厂没有」的字段。

        payload: {kind:"unset_leaf", blk:"<炮文件>", path:"155mm_M107_HE/bullet/recoilMultiplier"}
        安全约束：路径逐段存在才删；任一段不是 dict 直接报错；只删单值标量，
        目标若是块节点或多值列表一律拒绝，避免误删整段。
        """
    svc = for_kind(store, ('ammo', 'effects', 'pkg'), 'unset_leaf')
    rel, gun = svc.ammo.gun(ch["blk"])
    twins = svc.effects.twin_weapon_rels(rel)
    segs = [s for s in str(ch.get("path") or "").replace("\\", "/").split("/") if s]
    if not segs:
        raise KeyError("unset_leaf 缺 path（斜杠分隔的成员内相对路径）")
    leaf = segs[-1]

    def _parent(tree):
        node = tree
        for s in segs[:-1]:
            nxt = W.first(node, s)
            if not isinstance(nxt, dict):
                return None
            node = nxt
        return node

    def _unset(tree):
        p = _parent(tree)
        if p is None:
            return None
        vals = p.get(Name.of(leaf))
        if vals is None:
            return None
        if not isinstance(vals, (list, tuple)):
            vals = [vals]
        if len(vals) > 1:
            raise KeyError("拒绝删除多值列表（会清空整段）：" + ch["path"])
        if vals and isinstance(vals[0], dict):
            raise KeyError("拒绝删除块节点（只能删标量叶子）：" + ch["path"])
        p.pop(Name.of(leaf), None)
        return True

    removed = _unset(gun)
    svc.pkg.aces.put(rel, gun)
    tw = svc.effects.mirror_weapon_edit(twins, _unset, None, "unset_leaf")
    out = {"blk": rel, "unset": ch["path"]}
    if removed is None:
        out["nochange"] = True
    if tw:
        out["twins"] = tw
    return out
