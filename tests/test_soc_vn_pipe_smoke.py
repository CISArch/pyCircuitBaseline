# soc_vn_pipe Dhrystone smoke - runs only when the built driver exists.
import os
import subprocess
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[1]
_OUT = _REPO / ".pycircuit_out" / "baselines" / "soc_vn_pipe"
_DRIVER = _OUT / "driver_vn_pipe_dhry"
_IMG = _OUT / "dhry" / "dhrystone64.img"


@pytest.fixture(scope="module")
def pipe_driver() -> Path:
    if _DRIVER.is_file() and os.access(_DRIVER, os.X_OK) and _IMG.is_file():
        return _DRIVER
    pytest.skip("soc_vn_pipe driver not built; run flows/scripts/run_soc_vn_pipe_dhry.sh")


def test_soc_vn_pipe_dhry_smoke(pipe_driver: Path) -> None:
    proc = subprocess.run([str(pipe_driver), str(_IMG), "3000000"],
                          capture_output=True, text=True, timeout=600)
    assert proc.returncode == 0, (
        f"exit={proc.returncode}\n{proc.stdout[-2000:]}\n{proc.stderr[-2000:]}"
    )
    assert "BENCHMARK COMPLETE" in proc.stdout
    assert "DHRYSTONE GLOBALS PASS" in proc.stdout
