# pyCircuitBaseline — 入口
#
# 依赖：pyCircuit 编译器工具链（外部）。通过 PYC_COMPILER_ROOT / PYCC 指向。
# 本库工具使用 zip(strict=True)，要求 Python >= 3.10。
#   make check          # 纯 Python 语法 + 工具自检（无需编译器）
#   make test           # pytest（纯 Python 部分）
#   make test-contract  # CPU 契约 verifier pytest（需 pycc）
#   make run            # 跑一颗 core 的生成/编译/对拍（需 PYC_COMPILER_ROOT）
#   make tools-help     # 列出所有 flows/tools/verify_* 与 summarize_*

# 自动挑选一个 >= 3.10 的 python（工具用了 zip(strict=True)）；可用 PY=... 覆盖。
# 探测顺序：python3.12 → python3.11 → python3.10 → 当前默认 python3。
PY := $(if $(PY),$(PY),$(shell cmd=python3.12; command -v $$cmd >/dev/null 2>&1 && echo $$cmd || { cmd=python3.11; command -v $$cmd >/dev/null 2>&1 && echo $$cmd || { cmd=python3.10; command -v $$cmd >/dev/null 2>&1 && echo $$cmd || echo python3; }; }))
PYC_COMPILER_ROOT ?=
PYC_IBEX_PROGRAM ?= rv32i_smoke
PWD := $(shell pwd)

.PHONY: all check check-submodules test test-contract run boom-dhry tools-help clean venv-test

all: check

# 断言 Python >= 3.10（工具用了 zip(strict=True)）
PY_VER := $(shell $(PY) -c 'import sys; print("%d.%d" % sys.version_info[:2])')
PY_MAJ := $(shell echo $(PY_VER) | cut -d. -f1)
PY_MIN := $(shell echo $(PY_VER) | cut -d. -f2)

# 纯 Python 语法 + 工具自检（不需要 pycc / pycircuit）
check:
	@test "$(PY_MAJ)" -gt 3 -o \( "$(PY_MAJ)" -eq 3 -a "$(PY_MIN)" -ge 10 \) || \
		{ echo "需要 Python >= 3.10（当前 $(PY_VER)）；用 PY=python3.12 重跑"; exit 1; }
	@echo "== [check] 编译所有 .py (python $(PY_VER)) =="
	@find . -name '*.py' -not -path './.git/*' -not -path './third_party/*' -print0 | xargs -0 $(PY) -m py_compile
	@echo "== [check] bash 语法 =="
	@for s in $$(find flows/scripts -name '*.sh'); do bash -n "$$s"; done
	@echo "== [check] 工具 --help 冒烟 =="
	@for t in flows/tools/*.py; do $(PY) "$$t" --help >/dev/null 2>&1 && echo "ok  $$t" || { echo "FAIL $$t"; exit 1; }; done
	@echo "== [check] 子模块一致性 + 环境 =="
	@$(PY) tools/check_submodules.py
	@echo "check: PASS"

# 只跑子模块/环境检查（make check 已包含）
check-submodules:
	@$(PY) tools/check_submodules.py

# pytest（纯 Python 部分；pycc 依赖用例自动 skip）
test:
	@test "$(PY_MAJ)" -gt 3 -o \( "$(PY_MAJ)" -eq 3 -a "$(PY_MIN)" -ge 10 \) || \
		{ echo "需要 Python >= 3.10（当前 $(PY_VER)）；用 PY=python3.12 重跑"; exit 1; }
	@$(PY) -c 'import pytest' 2>/dev/null || \
		{ echo "未安装 pytest（$(PY)）；可用 make venv-test 自动建 venv 装 pytest，或 pip install pytest"; exit 1; }
	@echo "== [test] pytest (python $(PY_VER)) =="
	$(PY) -m pytest -q $(PWD)/tests

# 用 venv 跑测试（不污染系统环境，用自动探测的 $(PY) >= 3.10）
venv-test:
	@$(PY) -c 'import sys; assert sys.version_info >= (3,10)' 2>/dev/null || \
		{ echo "没有可用的 Python >= 3.10；请先装 python3.12/3.11 或用 PY=<path> 指定"; exit 1; }
	@test -d .venv || $(PY) -m venv .venv
	@.venv/bin/pip install -q pytest 2>/dev/null || true
	.venv/bin/python -m pytest -q $(PWD)/tests

# CPU 契约 verifier pytest（需要 pycc 在 PYCC / PYC_COMPILER_ROOT）
test-contract:
	@test -n "$(PYCC)$(PYC_COMPILER_ROOT)" || { echo "set PYCC or PYC_COMPILER_ROOT"; exit 1; }
	PYCC=$(PYCC) $(PY) -m pytest -q $(PWD)/tests/test_cpu_contract_verifier.py

# 跑一颗 core 的生成/编译/对拍（默认 Ibex-small）
run:
	@test -n "$(PYC_COMPILER_ROOT)$(PYCC)" || { echo "set PYC_COMPILER_ROOT or PYCC"; exit 1; }
	PYC_COMPILER_ROOT=$(PYC_COMPILER_ROOT) PYCC=$(PYCC) PYC_IBEX_PROGRAM=$(PYC_IBEX_PROGRAM) \
		bash flows/scripts/run_ibex_small.sh

# BOOM（fir2pyc 导入的 MediumBoomTrim）Dhrystone 一条龙：fir→MLIR→C++→g++→run
# 工具链需 PYCC / FIR2PYC_ROOT，见 docs/baselines/boom.md
boom-dhry:
	bash flows/scripts/run_boom_dhry.sh

tools-help:
	@for t in flows/tools/*.py; do printf '%-50s ' "$$t"; $(PY) "$$t" --help 2>&1 | head -1; done

clean:
	find . -name '__pycache__' -type d -prune -exec rm -rf {} +
	rm -rf .pytest_cache .pycircuit_out .venv