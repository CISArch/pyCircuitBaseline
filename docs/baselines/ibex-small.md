# Ibex-small 基线

状态：已实现并通过验证。本报告记录 pyCircuit 第一颗代表性 CPU 的可复现功能、
周期等价和性能基线，同时包含手写 C++ 与官方 lowRISC RTL 参考 lane。

## 范围与结论

该 baseline 是以 lowRISC Ibex commit
`7b5df75a041affe56e8c235260f98a09b3319008` 的 `small` 配置为锚点的独立
pyCircuit 实现。它覆盖受检查的 RV32IMC 与 machine-mode Zicsr 子集；同一份
dialect graph 同时生成 C++ 和 Verilog，并在体系结构 transfer observation 点证明
两端精确相等。

已完成的交付包括：

- 在任一 backend 前执行的 gate-first MLIR CPU contract verifier；
- 两级、顺序、单发射 core，以及 Ibex-simple 指令/数据接口；
- RV32I、RV32MFast、全部 26 种 RV32 Zca 基础形式和受检查的 Zicsr；
- 两个 generated backend 共用的确定性内存 adapter；
- 带 schema 的 retirement trace、严格周期比较和独立 M/CSR/Zca/perf verifier；
- 七个正反向裸机程序、完整 suite 与无 trace 重复性能流程；
- 独立手写 C++ cycle model 和固定版本的官方 RTL/Verilator 参考 lane。

这不是 lowRISC RTL 的翻译，也不声称与上游 Ibex 逐周期 lockstep。本文的“精确
等价”指同一 pyCircuit graph 生成的 C++、Verilog/Verilator 与独立手写模型在当前
冻结合同下的行为相等；官方 RTL 用于独立的体系结构交叉检查。

## Gate-first 机器合同

core 选择 `PYC-CPU-BASELINE-V1`。`pyc-check-cpu-contract` 位于 frontend contract
gate 之后、优化与 backend 选择之前，拒绝缺失或漂移的配置元数据、未知
commit schema/observation point、缺失端口或类型错误。九个正反向测试覆盖
PYC800、PYC801、PYC802、PYC803、PYC806、PYC807 与 PYC808。

冻结属性如下：

```text
pyc.cpu.baseline           = "ibex-small"
pyc.cpu.isa                = "rv32imc_zicsr"
pyc.cpu.microarch          = "2stage-inorder-single-issue"
pyc.cpu.commit_schema      = "LC-COMMIT-BUNDLE-V2"
pyc.cpu.commit_observation = "xfer"
pyc.cpu.instr_protocol     = "ibex-simple-v1"
pyc.cpu.data_protocol      = "ibex-simple-v1"
```

配置 JSON、所需总线端口和 retirement bundle 都由同一 pass 检查。retirement 在
XFER-OBS 采样；`LC-COMMIT-BUNDLE-V2` 包含 order、PC、instruction/length/next-PC、
validity-gated writeback、memory、trap 和 cycle count。

## 实现行为

### Core、取指与访存

- 32 个 RV32 GPR，`x0` 硬连为零；
- 至多一个 outstanding 的字对齐 instruction request；半字 PC 和跨字 32-bit
  instruction 会执行第二次取指；
- 至多一个 outstanding data transaction；地址、写数据和 byte enable 在 grant 前
  保持稳定；
- retirement 在 XFER-OBS 寄存；
- 支持 illegal instruction、instruction/data access error、misaligned
  load/store、ECALL、EBREAK 和建模 interrupt 输入的 trap。

共用测试内存会在接受请求后的一个模型周期返回 instruction/data response；两个
generated backend 和手写 lane 使用相同 responder。

### RV32MFast

八种 M operation 都在 dialect graph 中实现，时延冻结如下：

| 操作 | 执行周期 |
|---|---:|
| `MUL` | 3 |
| `MULH`、`MULHSU`、`MULHU` | 4 |
| 非零 `DIV*`、`REM*` | 37 |
| 除数为零的 `DIV*`、`REM*` | 2 |

除零和 `INT_MIN / -1` 都在 graph 中显式选择，避免由 C++ 或 SystemVerilog 宿主
边界行为定义体系结构结果。

### Zca 与 Zicsr

decompressor 支持全部 RV32 Zca 基础形式，内部执行 RV32I expansion；retirement
保留原始零扩展 16-bit encoding，并以 `commit_len=2` 报告。Zcb、Zcmp、浮点、RV64
专用和保留 compressed encoding 均为 illegal。

全部六种 CSR command 已实现。可写状态为 `mstatus`、`mtvec`、`mscratch`、`mepc`
和 `mcause`；`cycle`、`time`、`instret` 及 RV32 高半部分是 core counter 的只读
投影。未知 CSR 或写只读 counter view 以 cause 2 trap。本 baseline 不包含完整
privileged architecture、interrupt enable/delegation、trap-vector redirection、PMP、
debug 或 security extension。

## 等价定义与测试程序

每个 trace 以 `LC-COMMIT-BUNDLE-V2` schema 开始。比较器要求 record count、最终
model cycle 和连续 retirement order 一致；逐条检查 cycle、PC、原始 instruction、
length、next-PC，以及由 validity bit 启用的 writeback、memory、trap 字段。失配时
写出有限窗口的 DFX context。

`verify_ibex_m.py`、`verify_ibex_csr.py`、`verify_ibex_zca.py` 与
`verify_ibex_perf.py` 分别独立重建 M、CSR、compressed instruction 和稳态 workload
语义，避免多个实现共享同一错误。focused comparator/verifier unit suite 为 14
passed。

最终 suite `20260812-ibex-small-final-suite` 的结果为：

| 程序 | 覆盖重点 | 退休数 | 最终周期 | 结果 |
|---|---|---:|---:|---|
| `rv32i_smoke` | ALU、控制流、load/store、call/return | 25 | 57 | 精确通过 |
| `rv32m_smoke` | 8 种 M 操作、除零、溢出、时延 | 50 | 334 | 精确通过 |
| `zicsr_smoke` | 6 种 CSR command、11 个 CSR 地址 | 48 | 99 | 精确通过 |
| `zicsr_illegal` | 写只读 `cycle` | 3 | 9 | cause 2，精确通过 |
| `zca_smoke` | 26 种 Zca、混合/跨字取指 | 79 | 201 | 精确通过 |
| `zca_illegal` | 保留 `c.addi4spn` | 3 | 9 | cause 2，精确通过 |
| `perf_mix`，`N=64` | ALU、branch、memory、M 稳态混合 | 588 | 1,949 | 精确通过 |

附加覆盖包括 14 个 M retirement、23 个合法 CSR 访问和 1 个非法写、55 个
compressed retirement、全部 26 种 Zca、15 个 cross-word case、26 个 high-half
case。`perf_mix` 公式固定为 `retirements = 9N + 12`、`cycles = 30N + 29`。

## 性能方法与结果

短 `N=64` run 保留 JSON trace 并先验证精确等价；性能 run 复用编译完成的
executable，使用 `N=20,000`、关闭 trace、每个 backend 五轮。计时排除 image load、
reset、code generation、compilation 与 process startup，但包含固定 prologue/epilogue；
每轮必须复现 600,029 cycles 和 180,012 retirements。

| Backend | 中位 cycles/s | 最小–最大 cycles/s | 中位 instructions/s |
|---|---:|---:|---:|
| generated C++ | 333,448 | 327,921–351,247 | 100,036 |
| generated Verilog via Verilator | 849,280 | 841,560–861,712 | 254,789 |

该 workload 上 Verilator 比 generated C++ 快 2.55×。release profile 的 pycc
总时间为 C++ 96 ms、Verilog 91 ms；峰值 RSS 为 59.7 MB、58.9 MB；共用 compile
统计为 2,899 module ops、81 registers / 1,935 bits、零 inferred memories 和
最大 combinational depth 92。

## 仓库 gate 与复现

最终 gate 在 Docker image `pycircuit-llvm19:ssq-20260812` 中完成：G1、G2、nightly
simulation 均通过。完整 pytest 曾出现三个仅由 host/container absolute CMake cache
path 引起的 stale-cache failure；移除这四个可重建 cache 后，对应节点全部通过，
没有 test assertion 或 generated model failure。

从仓库根目录执行：

```bash
# generated C++ / generated Verilator 的七程序 suite
PYC_GATE_RUN_ID=ibex-small-repro \
  bash flows/scripts/run_ibex_small_suite.sh

# 单个程序
PYC_GATE_RUN_ID=ibex-rv32m PYC_IBEX_PROGRAM=rv32m_smoke \
  bash flows/scripts/run_ibex_small.sh

# 仓库 gate
PYC_GATE_RUN_ID=ibex-g1 bash flows/scripts/run_examples.sh
PYC_GATE_RUN_ID=ibex-g2 bash flows/scripts/run_sims.sh
PYC_GATE_RUN_ID=ibex-nightly bash flows/scripts/run_sims_nightly.sh
python3 -m pytest -q
```

CPU 运行证据位于 `.pycircuit_out/baselines/ibex-small/<run-id>`，仓库 gate 日志位于
`docs/gates/logs/<run-id>`；两者都是可重建产物，不提交到 Git。

## 代码与参考模型

| 版本 | 项目代码 | 验证边界 |
|---|---|---|
| generated C++ / Verilog | `designs/baselines/ibex_small/ibex_small.py`、`tb/` | 同一 specialized dialect graph；七个 trace 在 cycle/full bundle 上精确一致。 |
| handwritten C++ | `handwritten/ibex_small_handwritten.hpp`、`handwritten/tb_handwritten.cpp` | 独立 flat、allocation-free state machine；与 generated trace 精确匹配。 |
| official RTL / Verilator | `official/` wrapper/harness；lowRISC `7b5df75a041affe56e8c235260f98a09b3319008`，`small` | RVFI 比较归一化官方 `0x80` reset-vector offset；检查 instruction、PC、writeback、memory 和 EBREAK，不比较 cycle。 |

官方 `small` anchor 启用 RV32I、32 GPR、RV32MFast 与 Zca；BranchTargetALU、
WritebackStage、cache、predictor、PMP、debug 和 secure mode 均关闭。pyCircuit
可执行合同是 RV32I/M/Zca 加受检查 Zicsr，不是 lowRISC RTL 的逐模块翻译。

九轮 `N=200,000` handwritten run 中，三个 cycle-exact model 都执行 6,000,029
cycles 和 1,800,012 retirements。中位吞吐为 generated C++ 0.339 Mcycle/s、
generated Verilator 0.864 Mcycle/s、handwritten C++ 9.619 Mcycle/s；比值分别为
2.549× 和 28.380×。独立 official `N=20,000` run 中，official 相对 generated
C++ 的 same-workload speedup 为 6.939×，其中约 2× 来自更低的 official guest CPI。

```bash
# cycle-exact generated C++ / Verilator / handwritten C++ 比较
PYC_GATE_RUN_ID=ibex-handwritten-repro \
PYC_IBEX_HANDWRITTEN_ITERATIONS=200000 \
PYC_IBEX_HANDWRITTEN_REPEATS=9 \
  bash flows/scripts/run_ibex_handwritten_comparison.sh

# 官方 checkout、RVFI 交叉检查与三路官方性能测试
PYC_GATE_RUN_ID=ibex-official-repro \
PYC_IBEX_OFFICIAL_ITERATIONS=20000 \
PYC_IBEX_OFFICIAL_REPEATS=9 \
  bash flows/scripts/run_ibex_official_comparison.sh
```

最后一条命令会固定/clone 上游 checkout，并创建隔离 FuseSoC 环境。

## 已知边界与后续优化

当前使用确定性单周期 grant/response；尚未覆盖随机 backpressure、完整 upstream
lockstep、PMP/debug/security、riscv-arch-test、随机指令和长应用 workload。性能只能
使用无 trace `perf_mix` 协议比较，不应外推到所有 graph，更不能据此声称普遍
1,000× 差距。

后续 C model 优化必须继续遵守 pyc4.0 的 gate-first 与双 backend 原则：语义放在
dialect/MLIR pass，而不是 C++ backend-only patch。优化应先通过七程序完整
retirement gate，再在相同 N/repeats 下比较 throughput。
