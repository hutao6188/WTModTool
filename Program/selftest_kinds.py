# -*- coding: utf-8 -*-
"""kind 注册表自测：90 个 kind 的注册数 / 重复 / groups / 别名 / 分发文案。

为什么单独一个自测：阶段 B 把 90 个 `Store._kind_*` 搬成 `app/kinds/*.py` 里的
`@register_kind(...)` 函数后，最容易出的错是「漏注册 / 重复注册 / groups 抄错」。
这里用**冻结的原表**（重构前 server.py 的 CHANGE_GROUPS + _KIND_METHODS）逐项对账，
不依赖任何外部基线文件。

用法（Program 目录下）：
    python selftest_kinds.py            # 静态 + 动态（需要能 import server → 要能解析游戏目录）
    python selftest_kinds.py --static   # 只做静态检查（不 import server/wtlib，裸环境可跑）
退出码：0 通过 / 1 失败。
"""
import ast
import io
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
KINDS_DIR = HERE / "app" / "kinds"
# 服务名清单**只信 registry**（避免第二份副本随时间漂移——曾经多出一个已删除的 'log'）
sys.path.insert(0, str(HERE))
from app.registry import SERVICE_NAMES  # noqa: E402

# ---------------------------------------------------------------- 冻结的原表（禁止手改）
# 90 个 kind：原 Store._KIND_METHODS 的键（= 前端/接口里用的 kind 名）
EXPECTED_KINDS = (
     "air_aero", "air_autotune", "air_engine", "air_fuel", "air_material", "air_part",
     "air_simple", "air_tw", "ammo_count", "ammo_unlock", "ammo_variant_add",
     "ammo_variant_remove", "aps", "armor", "armor_batch", "armor_group", "armorclass_mix", "avionics",
     "ballistic_flag", "belt_mag", "belt_remove", "bomb", "br", "bulk_power", "bullet",
     "bullet_add", "bullet_mult", "bullet_remove", "change_country", "change_country_restore",
     "cm_kit", "container_dragcx", "countermeasure", "crew_repair", "cross_nation_copy",
     "cross_nation_fix_tree", "cross_nation_remove", "custom_weapon", "custom_weapon_remove",
     "dart_pen", "device_restore", "devices", "electronics", "engine", "era_armor_decor",
     "era_batch", "explosive_type", "guidance_convert", "gun_dispersion", "hardpoint_add_ammo",
     "hardpoint_remove_ammo", "hardpoint_replace", "hardpoint_set_emitter", "loadout_limit",
     "nest_rack", "new_belt", "new_bullet", "optics", "overheat", "payload",
     "preset_group_link", "preset_group_new", "preset_group_remove", "preset_group_set_ammo",
     "rack_set_ammo", "radar_field", "radar_simple", "ref_weapon_dragcx", "restore_vehicle",
     "revert_ammo_count", "revert_weapon", "rocket", "seeker", "seeker_detail",
     "sensors_restore", "smoke_cannon", "smoke_engine", "smoke_grenade", "stowage_ammo",
     "sum_weapons", "tech_tree_add", "tech_tree_remove", "transmission", "turret", "unset_leaf",
     "vehicle_bullets", "vehicle_economy", "weapon_mag", "weapon_pitch", "weapon_reload",
)

# 原 CHANGE_GROUPS（69 条；其余 20 个 kind 原本就没有联动组 → 期望 ()）
EXPECTED_GROUPS = {
    'air_aero': ('aero',),
    'air_autotune': ('aero', 'power'),
    'air_engine': ('power',),
    'air_fuel': ('aero',),
    'air_material': ('aero', 'armor'),
    'air_part': ('armor',),
    'air_simple': ('aero', 'power'),
    'air_tw': ('power',),
    'ammo_count': ('ammo',),
    'ammo_unlock': ('ammo',),
    'ammo_variant_add': ('ammo',),
    'ammo_variant_remove': ('ammo',),
    'aps': ('armor',),
    'armor': ('armor',),
    'armor_batch': ('armor',),
    'armor_group': ('armor',),
    'armorclass_mix': ('armor',),
    'avionics': ('radar',),
    'ballistic_flag': ('firecontrol',),
    'belt_mag': ('ammo',),
    'belt_remove': ('ammo',),
    'bomb': ('ammo',),
    'br': ('economy',),
    'bulk_power': ('power',),
    'bullet': ('ammo',),
    'bullet_add': ('ammo',),
    'bullet_remove': ('ammo',),
    'cm_kit': ('cm',),
    'countermeasure': ('cm',),
    'custom_weapon': ('ammo',),
    'custom_weapon_remove': ('ammo',),
    'device_restore': ('devices',),
    'devices': ('armor',),
    'electronics': ('devices',),
    'engine': ('power',),
    'era_armor_decor': ('armor',),
    'era_batch': ('armor',),
    'gun_dispersion': ('ammo', 'firecontrol'),
    'hardpoint_add_ammo': ('ammo',),
    'hardpoint_remove_ammo': ('ammo',),
    'hardpoint_replace': ('ammo',),
    'hardpoint_set_emitter': ('ammo',),
    'loadout_limit': ('ammo',),
    'nest_rack': ('ammo',),
    'new_belt': ('ammo',),
    'new_bullet': ('ammo',),
    'optics': ('optics',),
    'payload': ('ammo',),
    'preset_group_link': ('ammo',),
    'preset_group_new': ('ammo',),
    'preset_group_remove': ('ammo',),
    'preset_group_set_ammo': ('ammo',),
    'rack_set_ammo': ('ammo',),
    'radar_field': ('radar',),
    'radar_simple': ('radar',),
    'revert_ammo_count': ('ammo',),
    'rocket': ('ammo',),
    'seeker': ('ammo',),
    'smoke_cannon': ('cm',),
    'smoke_engine': ('cm',),
    'smoke_grenade': ('cm',),
    'stowage_ammo': ('ammo',),
    'sum_weapons': ('ammo',),
    'transmission': ('power',),
    'turret': ('firecontrol', 'ammo'),
    'vehicle_bullets': ('ammo',),
    'vehicle_economy': ('economy',),
    'weapon_mag': ('ammo',),
    'weapon_pitch': ('firecontrol',),
    'weapon_reload': ('ammo', 'firecontrol'),
}


def _fail(problems, msg):
    problems.append(msg)


def collect_static():
    """静态扫描 app/kinds/*.py 的 @register_kind 装饰器（不需要游戏目录）。"""
    found = []          # [(kind, groups, 文件名)]
    # 必须递归：ammo / loadout 已从单文件拆成包（app/kinds/ammo/*.py），
    # 只 glob("*.py") 会漏掉 38 个 kind（曾导致本自检误报"漏注册"）。
    for path in sorted(KINDS_DIR.rglob("*.py")):
        if path.name == "__init__.py":
            continue
        if path.name == "__init__.py":
            continue
        tree = ast.parse(io.open(str(path), encoding="utf-8").read(), filename=str(path))
        for node in tree.body:
            if not isinstance(node, ast.FunctionDef):
                continue
            for deco in node.decorator_list:
                if not (isinstance(deco, ast.Call) and isinstance(deco.func, ast.Name)
                        and deco.func.id == "register_kind"):
                    continue
                if not deco.args or not isinstance(deco.args[0], ast.Constant):
                    raise SystemExit("%s:%s @register_kind 第 1 个参数必须是字符串字面量"
                                     % (path.name, deco.lineno))
                kind = deco.args[0].value
                grp = ()
                need = ()
                for kw in deco.keywords:
                    if kw.arg == "groups":
                        grp = tuple(ast.literal_eval(kw.value))
                    elif kw.arg == "needs":
                        need = tuple(ast.literal_eval(kw.value))
                used_svc = set()
                for n in ast.walk(node):
                    if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Attribute) \
                            and isinstance(n.value.value, ast.Name) \
                            and n.value.value.id == "svc":
                        used_svc.add(n.value.attr)
                found.append((kind, grp, path.name, node.name, need, used_svc))
    return found


def check_static(problems):
    found = collect_static()
    names = [f[0] for f in found]
    print('  静态：app/kinds/*.py 里 @register_kind %d 个' % len(found))
    dup = sorted({n for n in names if names.count(n) > 1})
    if dup:
        _fail(problems, "重复注册：%s" % dup)
    missing = sorted(set(EXPECTED_KINDS) - set(names))
    extra = sorted(set(names) - set(EXPECTED_KINDS))
    if missing:
        _fail(problems, "漏注册 %d 个：%s" % (len(missing), missing))
    if extra:
        _fail(problems, "多出未知 kind：%s" % extra)
    for kind, grp, fname, fnname, need, used_svc in found:
        if not isinstance(grp, tuple) or any(not isinstance(g, str) for g in grp):
            _fail(problems, "%s 的 groups 不是 tuple[str]：%r" % (kind, grp))
            continue
        if grp != EXPECTED_GROUPS.get(kind, ()):
            _fail(problems, "%s 的 groups 与原 CHANGE_GROUPS 不一致：%r != %r"
                  % (kind, grp, EXPECTED_GROUPS.get(kind, ())))
        if fnname != kind:
            _fail(problems, "%s 的函数名不是 kind 名（%s），注册器按名字查不到会有歧义"
                  % (kind, fnname))
        # R1：needs 双向校验（声明 ⊆ 合法服务；实际访问 ⊆ 声明；死声明 WARN）
        if not isinstance(need, tuple) or any(not isinstance(s, str) for s in need):
            _fail(problems, "%s 的 needs 不是 tuple[str]：%r" % (kind, need))
            continue
        bad_svc = [s for s in need if s not in SERVICE_NAMES]
        if bad_svc:
            _fail(problems, "%s 的 needs 含未知服务：%s" % (kind, bad_svc))
        undeclared = sorted(used_svc - set(need))
        if undeclared:
            _fail(problems, "%s 访问了未声明的服务 %s（needs=%s）"
                  % (kind, undeclared, list(need)))
        dead = sorted(set(need) - used_svc)
        if dead:
            print("  [WARN] %s：needs 里声明但没用到：%s（清理死声明）" % (kind, dead))
    return found


def check_dynamic(problems):
    """运行时校验：import server（会触发 app.kinds 注册）+ 注册表/分发文案。"""
    sys.path.insert(0, str(HERE))
    import server                                     # noqa: F401
    from app.registry import KINDS, GROUPS, ALIAS, resolve
    print('  动态：KINDS=%d GROUPS=%d ALIAS=%d' % (len(KINDS), len(GROUPS), len(ALIAS)))
    if len(KINDS) != 90:
        _fail(problems, "注册数不是 90：%d" % len(KINDS))
    if sorted(KINDS) != list(EXPECTED_KINDS):
        _fail(problems, "注册的 kind 集合与原表不一致：缺 %s / 多 %s"
              % (sorted(set(EXPECTED_KINDS) - set(KINDS)), sorted(set(KINDS) - set(EXPECTED_KINDS))))
    for k, grp in GROUPS.items():
        if tuple(grp) != EXPECTED_GROUPS.get(k, ()):
            _fail(problems, "GROUPS[%s]=%r，原表 %r" % (k, grp, EXPECTED_GROUPS.get(k, ())))
    for a, target in ALIAS.items():
        if target not in KINDS:
            _fail(problems, "别名 %s -> %s 指向未注册的 kind" % (a, target))
    n, fn = resolve('__definitely_not_a_kind__')
    if n is None or fn is not None:
        _fail(problems, "resolve(未知) 应返回 (None, None)，实际 (%r, %r)" % (n, fn))
    # 分发：未知 kind 的错误文案必须与重构前一致
    store = server.STORE
    try:
        store._apply_one("__definitely_not_a_kind__", {})
    except KeyError as e:
        msg = str(e)
        if '未知改动类型' not in msg:
            _fail(problems, "未知 kind 的报错文案变了：%s" % msg)
        else:
            print("  分发文案 OK：%s" % msg)
    else:
        _fail(problems, "未知 kind 没有报错（_apply_one 静默通过了）")
    # A2：`_kind_*` 的 setattr 适配层已删，不再要求 Store 上有方法；
    # 只要求 registry 能对每个 kind 解析出可调用处理函数（内部统一走 _apply_one → resolve）
    bad_resolve = [k for k in EXPECTED_KINDS if not callable(resolve(k)[1])]
    if bad_resolve:
        _fail(problems, "registry 里解析不到这些 kind 的处理函数：%s" % bad_resolve)
    print("  registry 直调：%d 个 kind 全部可 resolve（不再依赖 Store._kind_*）" % len(EXPECTED_KINDS))
    # _KIND_METHODS 若已派生，必须与 KINDS 一致
    km = getattr(server.Store, '_KIND_METHODS', None)
    if isinstance(km, dict) and km:
        want = {k: '_kind_' + k for k in KINDS}
        if km != want:
            _fail(problems, "Store._KIND_METHODS 与 KINDS 不一致（派生逻辑坏了）")
        else:
            print("  _KIND_METHODS 已从注册表派生：%d 条" % len(km))
    # R1：NEEDS 注册表 + 运行期门禁（未声明服务 → RuntimeError，含 kind 名）
    from app.registry import NEEDS
    from app.services import for_kind
    print("  NEEDS：%d 个 kind 有声明" % len(NEEDS))
    if len(NEEDS) != 90:
        _fail(problems, "NEEDS 不是 90 个：%d" % len(NEEDS))
    bad_need = sorted({s for ns in NEEDS.values() for s in ns if s not in SERVICE_NAMES})
    if bad_need:
        _fail(problems, "NEEDS 里出现未知服务：%s" % bad_need)
    try:
        for_kind(store, (), "selftest_kind").pkg
    except RuntimeError as e:
        msg = str(e)
        if "selftest_kind" in msg and "pkg" in msg:
            print("  服务门禁文案 OK：%s" % msg[:90])
        else:
            _fail(problems, "未声明服务的报错缺 kind/服务名：%s" % msg)
    except Exception as e:
        _fail(problems, "未声明服务应抛 RuntimeError，实际 %r" % (e,))
    else:
        _fail(problems, "未声明服务没有报错（门禁失效）")


def main(argv):
    problems = []
    static_only = "--static" in argv
    print("[selftest_kinds] %s" % ("静态模式" if static_only else "静态 + 动态"))
    check_static(problems)
    if problems:
        print(chr(10).join('  [FAIL] ' + p for p in problems))
        print("[selftest_kinds] 失败（静态）")
        return 1
    if not static_only:
        try:
            check_dynamic(problems)
        except Exception as e:
            _fail(problems, "动态检查抛异常：%r（若没有游戏目录，用 --static）" % (e,))
    if problems:
        print(chr(10).join('  [FAIL] ' + p for p in problems))
        print("[selftest_kinds] 失败：%d 项" % len(problems))
        return 1
    print('[selftest_kinds] 通过：90 个 kind 注册/groups/分发文案全部正确')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
