# -*- coding: utf-8 -*-
"""对外服务聚合（R1a）：kinds 从这里拿服务，不直接摸 store 的实现细节。

用法（R1b 起）：
    from ..services import for_kind
    @register_kind("x", groups=(), needs=("unit", "ammo"))
    def x(store, ch):
        svc = for_kind(store, ("unit", "ammo"), "x")
        rel, tree = svc.unit.tree(ch["unit"])

未在 needs 里声明的服务，访问时立即 RuntimeError（含 kind 名 + 该补哪一项），
绝不退化成 AttributeError。
"""

from .store.services import (
    PkgService, UnitService, EffectsService, AmmoService, PresetService, CatalogService,
    LangService, )

SERVICE_NAMES = ('pkg', 'unit', 'effects', 'ammo', 'preset', 'catalog', 'lang')


class Services:
    """8 个服务的聚合门面（按 kind 的 needs 构造，每次分发一个实例，开销可忽略）。"""

    __slots__ = ("_kind", "_needs") + SERVICE_NAMES

    def __init__(self, store, needs=(), kind="?"):
        object.__setattr__(self, "_kind", kind)
        object.__setattr__(self, "_needs", tuple(needs))
        for name in SERVICE_NAMES:
            if name in needs:
                object.__setattr__(self, name,
                                 globals()[name.title() + "Service"](store))

    def __copy__(self):
        # 服务门面是无状态视图（只持有 store 引用与 needs），复制语义就是"同一个视图"。
        # 不这样写的话，默认复制协议会去读未构造的 __slots__（如 unit），
        # 从而误触 __getattr__ 的门禁报错（会让第三方库里的 copy/deepcopy 变成谜之失败）。
        return self

    def __deepcopy__(self, memo=None):
        return self

    def __getattr__(self, name):
        # 只有声明过的服务会被构造出来；访问未声明的服务 → 明确报错（不是 AttributeError）
        if name in ("_kind", "_needs"):
            return object.__getattribute__(self, name)
        # 双下划线名字属于 Python 协议探测（copy/deepcopy/pickle/hasattr 等），
        # 必须抛 AttributeError，否则会把「不支持该协议」变成 RuntimeError，误导上层。
        if name.startswith("__") and name.endswith("__"):
            raise AttributeError(name)
        kind = object.__getattribute__(self, "_kind")
        needs = object.__getattribute__(self, "_needs")
        if name in SERVICE_NAMES:
            raise RuntimeError(
                "kind %s 访问了未声明的服务 %r；请在它的 "
                "@register_kind(needs=(...)) 里补上 %r（当前 needs=%r）。"
                % (kind, name, name, list(needs)))
        raise RuntimeError(
            "kind %s 访问了不存在的服务 %r（可用服务：%s）。"
            % (kind, name, ", ".join(SERVICE_NAMES)))


def for_kind(store, needs, kind):
    """按 needs 构造服务集合；访问未声明服务会给出带 kind 名的 RuntimeError。"""
    return Services(store, needs, kind)
