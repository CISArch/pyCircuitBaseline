# BOOM Dhrystone smoke - runs only when the built simulator binary exists.
import os
import subprocess
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[1]
_OUT = _REPO / "designs" / "boom" / "out"
_IMG = _REPO / "designs" / "boom" / "programs" / "dhrystone.img"


@pytest.fixture(scope="module")
def boom_sim() -> Path:
    for name in ("boom_sim", "boom_probe"):
        candidate = _OUT / name
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return candidate
    pytest.skip("boom simulator not built; run flows/scripts/run_boom_dhry.sh")


def test_boom_dhry_smoke(boom_sim: Path) -> None:
    proc = subprocess.run([str(boom_sim), str(_IMG)], capture_output=True, text=True)
    assert proc.returncode == 0, (
        f"exit={proc.returncode}\n{proc.stdout[-2000:]}\n{proc.stderr[-2000:]}"
    )
