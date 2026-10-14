#!/usr/bin/env bash
set -euo pipefail

source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/lib.sh"
pyc_find_pycc

pyc_log "CPU contract verifier tests (pycc=${PYCC})"
test_python="${PYC_TEST_PYTHON:-python3}"
PYCC="${PYCC}" "${test_python}" -m pytest -q "${PYC_ROOT_DIR}/tests/test_cpu_contract_verifier.py"
