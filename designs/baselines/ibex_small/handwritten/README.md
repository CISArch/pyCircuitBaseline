# Ibex-small 手写 C++ 性能参考模型

本目录保存一个独立手写、周期精确、无动态分配的 Ibex-small C++ model。它的
用途不是成为 pyCircuit 的第三个产品后端，而是作为性能控制组，回答一个更窄且
可验证的问题：在完全相同的 CPU 周期合同、总线 responder、退休 workload 和
计时边界下，直接编写的 C/C++ model 能比当前 generated C++ 快多少。

最终答案是 **28.380×**。完整方法和九轮数据见
[`ibex-small.md`](../../../../docs/baselines/ibex-small.md)。

## 文件职责

| 文件 | 作用 |
|---|---|
| [`ibex_small_handwritten.hpp`](ibex_small_handwritten.hpp) | 936 行 flat C++17 状态机；实现冻结的 RV32I、RV32MFast、Zca、Zicsr、总线、trap 和 `LC-COMMIT-BUNDLE-V2` 周期语义 |
| [`tb_handwritten.cpp`](tb_handwritten.cpp) | 32 行 adapter；把手写 model 接到三后端共用的 [`ibex_harness.hpp`](../tb/ibex_harness.hpp) |

配套基础设施位于：

| 文件 | 作用 |
|---|---|
| [`run_ibex_handwritten_comparison.sh`](../../../../flows/scripts/run_ibex_handwritten_comparison.sh) | 构建测试程序和手写 model，执行三后端等价、独立 verifier、warm-up 和交错重复性能测试 |
| [`verify_cpu_equivalence.py`](../../../../flows/tools/verify_cpu_equivalence.py) | 要求 trace backend 身份正确，并逐条比较周期与退休 bundle |
| [`summarize_ibex_handwritten_performance.py`](../../../../flows/tools/summarize_ibex_handwritten_performance.py) | 拒绝 backend 冒充、周期/退休数漂移、缺失 trial 和无效计时，再计算中位数、范围和比率 |
| [`test_ibex_handwritten_performance.py`](../../../../tests/test_ibex_handwritten_performance.py) | 性能结果 gate 的正负单元测试 |

## 为什么它是有效控制组

- model 不依赖 pyCircuit graph runtime，也不是 generated C++ 的修改副本；核心
  状态使用固定宽度标量和 `std::array`，运行中不分配内存；
- 三个 backend 使用同一 `perf_mix.memh`、同一内存/总线 responder、同一
  `steady_clock` 计时范围和同一终止/signature 检查；
- 手写 model 不跳过 idle、取指、LSU 或 M-extension 等待周期；性能长测中三者
  每轮都执行 6,000,029 个模型周期并退休 1,800,012 条指令；
- 七个正负程序先要求 generated C++、generated Verilator 和 handwritten C++
  的退休周期、PC、原始指令、写回、访存和 trap 完全一致；
- M、CSR、Zca 和 `perf_mix` verifier 独立重建预期行为，避免只靠三个实现彼此
  相等；`perf_mix N=64` 还直接与固定 lowRISC Ibex `small` 的 588 条 RVFI
  退休记录一致。

这里的“可信”仍然不是全 ISA 形式化证明。模型只覆盖当前冻结 baseline 的能力；
共享 harness 将三路 interrupt 固定为 0，响应延迟固定为一周期，也尚未运行
riscv-arch-test、随机指令或随机 backpressure。它足以支撑当前受控性能结论，
不应被宣传成完整 Ibex ISS 或官方 lowRISC C model。

## 一键复现

先确保 pyCircuit Ibex-small 的 generated C++ 和 generated Verilator 冻结产物
存在；若不存在，先运行 `flows/scripts/run_ibex_small_suite.sh`。然后从仓库根
目录执行：

```bash
PYC_GATE_RUN_ID=ibex-handwritten-repro \
PYC_IBEX_HANDWRITTEN_ITERATIONS=200000 \
PYC_IBEX_HANDWRITTEN_REPEATS=9 \
PYC_IBEX_BENCH_CPU=0 \
  bash flows/scripts/run_ibex_handwritten_comparison.sh
```

脚本默认使用冻结镜像 `pycircuit-llvm19:ssq-20260812`，并在该容器内构建裸机
镜像和手写 executable。若 generated 产物来自其他 run，可设置：

```bash
PYC_IBEX_HANDWRITTEN_PYC_RUN_DIR=/absolute/path/to/generated-run
```

正式证据目录为：

```text
.pycircuit_out/baselines/ibex-handwritten/
  20260812-ibex-handwritten-final-r2/
    summary.json
    performance_summary.json
    environment.txt
    executable_sha256.txt
    *.generated-cpp.jsonl
    *.generated-verilator.jsonl
    *.handwritten-cpp.jsonl
    *_1.log ... *_9.log
```

`.pycircuit_out` 是可重建产物，不纳入 Git。
