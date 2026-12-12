# -*- coding: utf-8 -*-
"""kind 注册表：新功能 = 一个文件 + 一行注册。

接口见 ARCH-CONTRACT §2；重复注册直接抛错，宁可启动失败也不要静默覆盖。
`GROUPS` 由 `register_kind(groups=...)` 自动汇总，取代 server.py 里手写的 CHANGE_GROUPS。
"""
KINDS: dict = {}          # kind 名 -> callable(store, ch)
GROUPS: dict = {}         # kind 名 -> (联动组, ...)
ALIAS: dict = {}          # 旧名 -> 新名


def register_kind(name, groups=(), alias=()):
    """把一个 kind 处理函数登记进注册表（装饰器）。"""
    def deco(fn):
        if name in KINDS:
            raise RuntimeError(f"kind 重复注册: {name}")
        KINDS[name] = fn
        GROUPS[name] = tuple(groups)
        for a in alias:
            ALIAS[a] = name
        return fn
    return deco


def resolve(name):
    """返回 (真实 kind 名, callable)；未知返回 (None, None)。"""
    n = ALIAS.get(name, name)
    return n, KINDS.get(n)
