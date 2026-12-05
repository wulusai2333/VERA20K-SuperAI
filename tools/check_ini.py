# -*- coding: utf-8 -*-
"""Thin shell for the shared INI validator.

Run from the repository root:

    python tools/check_ini.py --fail-on error <target>
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ini_validator.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
