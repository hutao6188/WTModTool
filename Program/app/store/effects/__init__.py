# -*- coding: utf-8 -*-
"""app/store/effects 包（A1）：组合子 mixin，类名保持 EffectsMixin 不变。"""

from .read import ReadMixin  # noqa: F401
from .write import WriteMixin  # noqa: F401
from .mods import ModsMixin  # noqa: F401
from .crossmods import CrossModsMixin  # noqa: F401
from .crossmods2 import CrossMods2Mixin  # noqa: F401


class EffectsMixin(ReadMixin, WriteMixin, ModsMixin, CrossModsMixin, CrossMods2Mixin):
    """A1 组合（MRO 顺序 = 文件顺序）。"""
