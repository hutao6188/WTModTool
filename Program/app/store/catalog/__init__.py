# -*- coding: utf-8 -*-
"""app/store/catalog 包（R3b）：组合 4 个子 mixin，名字保持 CatalogMixin 不变。"""

from .units import UnitsMixin  # noqa: F401
from .techtree import TechtreeMixin  # noqa: F401
from .ammo_lib import AmmoLibMixin  # noqa: F401
from .ammo_catalog import AmmoCatalogMixin  # noqa: F401
from .media import MediaMixin  # noqa: F401


class CatalogMixin(UnitsMixin, TechtreeMixin, AmmoLibMixin, AmmoCatalogMixin, MediaMixin):
    """目录/科技树/弹药库/媒体 的组合（MRO 顺序 = 文件顺序）。"""
