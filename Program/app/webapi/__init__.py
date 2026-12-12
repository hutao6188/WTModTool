# -*- coding: utf-8 -*-
"""Web 入口层（阶段 D）：Handler 的 GET/POST 路由表与处理函数。

* routes.py         有序路由表 + 统一分发 ``_dispatch``
* handlers_get.py   do_GET 的分支（GetRoutesMixin）
* handlers_post.py  do_POST 的分支（PostRoutesMixin）

分发语义与原 server.py 的 ``if`` 链**完全一致**：按源码顺序求值，命中即执行；
分支体正常 ``return`` 就返回；分支体自然结束（fall through）则继续求值后面的分支；
全都不命中时回到 server.py 里的 404 兜底。新增路由 = 表里加一行 + handlers_*.py 加一个方法。
"""
