# -*- coding: utf-8 -*-
"""Compatibility shim for the old module name ``map_codec``.

The implementation and CLI moved to :mod:`terrain_codec` in this same
directory.  This module re-exports it so existing commands such as
``python tools/map_codec.py verify ...`` and old ``import map_codec`` callers
keep working; new code should import ``terrain_codec``.
"""
from __future__ import annotations

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from terrain_codec import *  # noqa: F401,F403,E402
from terrain_codec import main  # noqa: F401,E402

if __name__ == "__main__":
    raise SystemExit(main())
