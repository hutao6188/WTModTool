# -*- coding: utf-8 -*-
"""Store 方法 mixin 包（阶段 C）。

class Store 本体仍在 server.py（类常量 + __init__ + kind 注册面），只把方法按域搬进
mixin；所以这里是空的入口文件，便于 `from app.store.paths import PathsMixin` 使用。
见 ARCH-CONTRACT §3：只搬方法，不搬状态。
"""
