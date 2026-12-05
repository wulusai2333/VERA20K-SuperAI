# -*- coding: utf-8 -*-
"""Compatibility shim for the old module name ``map_render``.

The implementation and CLI moved to :mod:`terrain_render` in this same
directory.  This module re-exports ``render_png`` / ``LAST_RENDER_INFO`` /
``main`` so existing commands such as
``python tools/map_render.py --src ...`` keep working; new code should import
``terrain_render``.
"""
from __future__ import annotations

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from terrain_render import *  # noqa: F401,F403,E402
from terrain_render import LAST_RENDER_INFO, main, render_png  # noqa: F401,E402

if __name__ == "__main__":
    raise SystemExit(main())
