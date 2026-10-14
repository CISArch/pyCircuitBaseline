"""CV32E40P entrypoint specialized from the shared RV32IMC semantic graph.

The specialization has its own four-stage/OBI contract and independent top
symbol.  Generated C++ and Verilog therefore consume one identical dialect
graph even though the shared decoder keeps the common baseline ISA source
auditable across the three first-stage cores.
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
build.__kwdefaults__ = {"profile": "cv32e40p"}
build.__annotations__ = dict(_shared_build.__annotations__)
build.__dict__.update(_shared_build.__dict__)
build.__pycircuit_name__ = "cv32e40p"
build.__pycircuit_module_name__ = "cv32e40p"

__all__ = ["build"]
