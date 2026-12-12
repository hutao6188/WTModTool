# -*- coding: utf-8 -*-
"""运行期单例占位：core / kinds / store 通过 ``runtime.STORE`` 访问全局 Store。

为什么不在 core 里直接写 STORE：`STORE = Store()` 必须留在 server.py（Store 与
Handler 也在那儿），core 反过来 import server 会循环。所以 server.py 装配好后注入：

    runtime.STORE = STORE

访问一律用 ``runtime.STORE``；**禁止** ``from ..runtime import STORE``（值会过期，
永远是 None）。
"""
STORE = None   # 由 server.py 在 STORE = Store() 之后注入
