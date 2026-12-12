# -*- coding: utf-8 -*-
"""kind 注册表：新功能 = 一个文件 + 一行注册。

接口见 ARCH-CONTRACT §2；重复注册直接抛错，宁可启动失败也不要静默覆盖。
`GROUPS` 由 `register_kind(groups=...)` 自动汇总，取代 server.py 里手写的 CHANGE_GROUPS。

R1 起新增 `NEEDS`：每个 kind 在 `@register_kind(needs=(...))` 里声明它要用哪些服务
（`pkg/unit/effects/ammo/preset/catalog/lang/log`）。`needs` 是**生成后固化**的唯一事实来源
（不是每次运行推导）：由 `tools/check_arch.py --interfaces` 双向校验——实际访问 ⊆ 声明，
声明里没被用到的服务 WARN（死声明要清）。
"""
KINDS: dict = {}          # kind 名 -> callable(store, ch)
GROUPS: dict = {}         # kind 名 -> (联动组, ...)
ALIAS: dict = {}          # 旧名 -> 新名
NEEDS: dict = {}          # kind 名 -> (服务名, ...)  R1 服务依赖声明

SERVICE_NAMES = ("pkg", "unit", "effects", "ammo", "preset", "catalog", "lang", "log")


def register_kind(name, groups=(), alias=(), needs=()):
    """把一个 kind 处理函数登记进注册表（装饰器）。"""
    bad = [n for n in needs if n not in SERVICE_NAMES]
    if bad:
        raise RuntimeError("kind %s 声明了未知服务 %r（可用：%s）"
                           % (name, bad, ", ".join(SERVICE_NAMES)))

    def deco(fn):
        if name in KINDS:
            raise RuntimeError(f"kind 重复注册: {name}")
        KINDS[name] = fn
        GROUPS[name] = tuple(groups)
        NEEDS[name] = tuple(needs)
        for a in alias:
            ALIAS[a] = name
        return fn
    return deco


def resolve(name):
    """返回 (真实 kind 名, callable)；未知返回 (None, None)。"""
    n = ALIAS.get(name, name)
    return n, KINDS.get(n)
