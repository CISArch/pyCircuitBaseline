# Ibex-small 基线

本目录包含 pyc4.0 的第一颗代表性 CPU baseline。机器可检查合同、上游配置锚点、
实现布局、命令、gate 结果和性能证据统一见 `docs/baselines/ibex-small.md`。官方
lowRISC 对照基础设施位于 `official/`；周期精确的手写 C++ 控制组位于
`handwritten/`。

`ibex_small.py` 是体系结构和周期语义的唯一来源。generated C++ 与 Verilog model
公开相同的 Ibex-simple instruction/data port 和 `LC-COMMIT-BUNDLE-V2` retirement
bundle；memory、image loading 与 trace comparison 由外部 verifier 策略负责。

体系结构实现覆盖 RV32I、RV32MFast、Zca 和受检查的 Zicsr 子集，包括全部
multiply/divide operation、Ibex-small 3/4/37/2-cycle 执行时延、全部 Zca 基础
encoding、half-word/cross-word fetch、六种 CSR command、可写 machine state 及只读
cycle/time/instret view。steady-state workload、suite orchestration、正式性能证据、
official RTL lane 和 handwritten control lane 均已完成。

单个定向 image 使用 `flows/scripts/run_ibex_small.sh`。完整的功能、负向、等价和
重复性能 baseline 使用：

```bash
PYC_GATE_RUN_ID=<run-id> bash flows/scripts/run_ibex_small_suite.sh
```

suite 默认先执行 `N=64` exact-trace check，再对每个 backend 执行五轮、每轮
20,000 iteration 的无 trace `perf_mix`。可通过 `PYC_IBEX_SUITE_PERF_ITERATIONS`
和 `PYC_IBEX_SUITE_PERF_REPEATS` 覆盖。

generated C++ / generated Verilator / handwritten C++ 三后端比较使用：

```bash
PYC_GATE_RUN_ID=<run-id> \
PYC_IBEX_HANDWRITTEN_ITERATIONS=200000 \
PYC_IBEX_HANDWRITTEN_REPEATS=9 \
PYC_IBEX_BENCH_CPU=0 \
  bash flows/scripts/run_ibex_handwritten_comparison.sh
```
