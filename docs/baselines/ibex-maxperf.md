# Ibex-maxperf 基线

## Result

Ibex-maxperf 的 pyCircuit、官方 lowRISC RTL 和独立手写 C++ 三种实现已建立；
pyCircuit graph 同时生成 C++ 与 Verilog，因此实际性能矩阵含四个可执行模型。
正式 run ID 为 `20260812-ibex-maxperf-final`，原始证据位于：

```text
.pycircuit_out/baselines/ibex-maxperf-comparison/20260812-ibex-maxperf-final/
```

## 正确性证据

generated C++、generated Verilator 和 handwritten C++ 在七个程序上精确一致：

| program | retirements | final cycle | coverage |
|---|---:|---:|---|
| `rv32i_smoke` | 25 | 58 | ALU/control/load/store |
| `rv32m_smoke` | 50 | 327 | 8 M ops、除零、溢出、maxperf latency |
| `zicsr_smoke` | 48 | 100 | 6 CSR commands、11 CSR addresses |
| `zicsr_illegal` | 3 | 10 | read-only CSR illegal write |
| `zca_smoke` | 79 | 202 | 26 Zca forms、15 cross-word fetches |
| `zca_illegal` | 3 | 10 | reserved compressed encoding |
| `perf_mix N=64` | 588 | 1822 | 64 MUL、130 memory retirements |

比较字段包括 cycle/order、PC/insn/len/next-PC、writeback、memory、trap；所有
group 均按 validity gating。独立 M/CSR/Zca/perf verifier 在三个模型上全部通过。

官方 maxperf 对照也通过：相同 `perf_mix N=64` 的 588 条退休记录在归一化
`0x80` PC offset 后完全一致。官方 RTL 最终周期为 722；周期不同是两颗模型的
取指/流水实现不同，不属于体系结构漂移。

Ibex-small 回归 `20260812-ibex-small-after-maxperf-regression` 同时通过七程序三后端
精确比较，证明共享 profile 重构没有改变已经冻结的 small 周期合同。

## 性能

环境：`pycircuit-llvm19:ssq-20260812`、Clang 19.1.7、Verilator 5.020、
RISC-V GCC 13.2.0、Intel Xeon Silver 4210、logical CPU 0。`perf_mix N=20,000`，
每模型 warm-up 后轮转执行五次；每次公共三个模型均为 560,030 cycles / 180,012
retirements，官方为 220,018 cycles / 180,012 retirements。

| model | median cycles/s | range cycles/s | median instr/s | median time |
|---|---:|---:|---:|---:|
| generated C++ | 301,207 | 296,797–302,515 | 96,818 | 1.859 s |
| generated Verilator | 1,058,509 | 1,016,623–1,090,262 | 340,239 | 0.529 s |
| handwritten C++ | 6,290,221 | 5,752,607–7,180,955 | 2,021,883 | 0.089 s |
| official maxperf / Verilator | 930,173 | 879,414–942,931 | 761,039 | 0.237 s |

中位数结论：

- generated Verilator 对同一 graph 比 generated C++ 快 **3.514×**；
- handwritten C++ 在完全相同周期合同下比 generated C++ 快 **20.883×**；
- 官方 RTL 完成同一退休 workload 比 generated C++ 快 **7.861×**；
- 官方模型周期数仅为 pyCircuit 的 39.287%，因此同 workload 比较必须使用
  instructions/s，不能只看 cycles/s。

该结果再次确认“高效 C simulation”仍是 P0 性能问题，但不支持 1000× 的普遍
结论。手写 lane 的 timing window 约 0.09 s，五轮范围比 generated lane 更宽；
绝对峰值研究应增加 N，当前中位数足以建立回归基线。

## 限制

- pyCircuit/handwritten executable ISA scope 是 RV32I/M/Zca/checked Zicsr；官方
  named config 的 Zcb/Zcmp 尚未进入共同 conformance suite；
- interrupts 在 shared harness 固定为 0；没有随机 OBI wait-state/backpressure；
- 未覆盖 PMP、debug、安全配置、riscv-arch-test 和随机指令；
- 退休对照不是全状态形式证明。

## 复现

```bash
PYC_GATE_RUN_ID=ibex-maxperf-repro \
PYC_IBEX_MAXPERF_COMPARE_ITERATIONS=20000 \
PYC_IBEX_MAXPERF_COMPARE_REPEATS=5 \
PYC_IBEX_BENCH_CPU=0 \
  bash flows/scripts/run_ibex_maxperf_comparison.sh
```

## 合同与代码位置

核心入口是 `designs/baselines/ibex_maxperf/ibex_maxperf.py`；它特化共享
`ibex_small.py` 的 ISA 语义，而不是复制一份 decoder。generated C++/Verilog 的
harness 在 `tb/`，独立控制组在 `handwritten/`，官方 wrapper/RVFI harness 在
`official/`。上游固定为 lowRISC Ibex
`7b5df75a041affe56e8c235260f98a09b3319008` 的 `maxperf` 配置。

`pyc-check-cpu-contract` 在两个 emitter 前冻结：`ibex-maxperf`、
`rv32imc_zicsr`、三阶段单发射显式 WB、`ibex-simple-v1`、XFER-OBS 和
`LC-COMMIT-BUNDLE-V2`。官方 anchor 启用 single-cycle M、Branch Target ALU、
WritebackStage 与 Zca/Zcb/Zcmp；当前共同可执行 ISA 只声明 RV32I/M/Zca/checked
Zicsr，Zcb/Zcmp 尚未进入 conformance claim。

共享确定性 responder 下，low MUL 为 1 cycle、high MUL 为 2 cycles、非零
DIV/REM 为 37 cycles、除零为 2 cycles，并在 XFER retirement 前经过 WB。对于
`perf_mix(N)`，公共 generated/handwritten contract 为 `9N+12` retirements 和
`28N+30` cycles；official maxperf 为 `11N+18` cycles。官方比较仅归一化 PC
offset 后检查体系结构退休行为，不要求微架构周期相同。
