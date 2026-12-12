# -*- coding: utf-8 -*-
"""WT 改模工具后端应用包。

**本文件必须保持「纯 docstring、不 import 任何东西」（lead 定的硬约定）**：
`import app.schema` 要能在没有游戏目录的环境里成功（schema 自检会检查 sys.modules 里
不许出现 server / wtlib）；这里一旦 import app.core，core 会连带 import wtlib → 解析游戏
目录 → 自检 FAIL。需要「一次 import 全部 kind」的聚合导入放 ``app/kinds/__init__.py``
（只有显式 import kinds 时才付出代价），**不要**放这里。

server.py 逐步拆到这里（见 ARCH-CONTRACT §1）：

* core.py      模块级导入 / 常量 / helper / 单例（阶段 A）
* runtime.py   运行期单例占位，避免循环 import
* registry.py  kind 注册表（阶段 B）
* kinds/       kind 域（阶段 B）
* store/       Store 方法 mixin（阶段 C）
"""
