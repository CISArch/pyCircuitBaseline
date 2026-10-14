"""Standalone entrypoint for the native 224x14R/8W XiangShan register file.

The implementation remains in :mod:`regfile`; this shim only exposes the
historical component as the ``build`` symbol expected by ``pycircuit.cli``.
Keeping the entrypoint separate avoids changing the native design while making
its generated C++ model reproducible in performance investigations.
"""

from __future__ import annotations

import sys
from pathlib import Path

_THIS_DIR = Path(__file__).resolve().parent
if str(_THIS_DIR) not in sys.path:
    sys.path.insert(0, str(_THIS_DIR))

from regfile import regfile as build  # noqa: E402,F401
