"""Ibex-maxperf entrypoint specialized from the shared Ibex semantic graph.

The function clone keeps the large RV32IMC implementation in one source of
truth while giving the CLI an independent top symbol and a frozen maxperf JIT
parameter.  It is a Python-function clone only; both emitted backends still
consume one specialized pyc dialect graph.
"""

from __future__ import annotations

from types import FunctionType

from designs.baselines.ibex_small.ibex_small import build as _shared_build


build = FunctionType(
    _shared_build.__code__,
    _shared_build.__globals__,
    name="build",
    argdefs=_shared_build.__defaults__,
    closure=_shared_build.__closure__,
)
build.__kwdefaults__ = {"profile": "maxperf"}
build.__annotations__ = dict(_shared_build.__annotations__)
build.__dict__.update(_shared_build.__dict__)
build.__pycircuit_name__ = "ibex_maxperf"
build.__pycircuit_module_name__ = "ibex_maxperf"

__all__ = ["build"]
