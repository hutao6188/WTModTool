# -*- coding: utf-8 -*-
"""app/store/links 包（A1）：组合子 mixin，类名保持 LinksMixin 不变。"""

from .groups import GroupsMixin  # noqa: F401
from .weapons import WeaponsMixin  # noqa: F401
from .mounts import MountsMixin  # noqa: F401
from .fields import FieldsMixin  # noqa: F401


class LinksMixin(GroupsMixin, WeaponsMixin, MountsMixin, FieldsMixin):
    """A1 组合（MRO 顺序 = 文件顺序）。"""
