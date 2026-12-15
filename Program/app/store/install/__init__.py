# -*- coding: utf-8 -*-
"""app/store/install 包（A1）：组合子 mixin，类名保持 InstallMixin 不变。"""

from .install import InstallMixin  # noqa: F401
from .sync import SyncMixin  # noqa: F401
from .backend import BackendMixin  # noqa: F401
from .acl import AclMixin  # noqa: F401
from .noloadoutbr import NoloadoutbrMixin  # noqa: F401
from .guipatch import GuiPatchMixin  # noqa: F401  fix300：GUI 界面补丁


class InstallMixin(InstallMixin, SyncMixin, BackendMixin, AclMixin, NoloadoutbrMixin, GuiPatchMixin):
    """A1 组合（MRO 顺序 = 文件顺序）。"""
