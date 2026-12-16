# -*- coding: utf-8 -*-
"""kind 域注册入口：显式 import 列表触发注册（顺序固定，勿手改）。

由 tools/split_backend.py 生成（阶段 B）。加新域 = 新增一个域文件 + 这里加一行。
"""
from . import ammo  # noqa: F401
from . import weapon  # noqa: F401
from . import armor  # noqa: F401
from . import engine  # noqa: F401
from . import aero  # noqa: F401
from . import electronics  # noqa: F401
from . import smoke  # noqa: F401
from . import loadout  # noqa: F401
from . import economy  # noqa: F401
from . import crossnation  # noqa: F401
from . import custom  # noqa: F401
from . import misc  # noqa: F401
from . import historical  # noqa: F401
from . import unitcard  # noqa: F401  fix299：资料卡图/文字
from . import modui  # noqa: F401  fix302：Mod 车资料卡 UI 图补齐
