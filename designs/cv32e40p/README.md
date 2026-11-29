# CV32E40P 基线

本目录是第一阶段第三颗 CPU baseline。它把 OpenHW CV32E40P 固定为一个可重复的
四模型实验：同一 pyCircuit graph 生成 C++ 与 Verilog、独立手写 C++ cycle
model，以及官方 SystemVerilog RTL 经 Verilator 编译的模型。

## 实现与文件

| 路径 | 作用 |
|---|---|
| `cv32e40p.py` | 将共享 RV32IMC 语义图固定为 `cv32e40p` profile，并导出独立 top |
| `../ibex_small/ibex_small.py` | pyCircuit 唯一语义源；CV profile 在这里定义 OBI 合同、WB、退休观察级和周期行为 |
| `tb/` | generated C++ 与 generated Verilog/Verilator 的 adapter |
| `handwritten/` | 不依赖 pyCircuit runtime/generated code 的 allocation-free 手写 C++ model |
| `official/` | 固定官方 RTL 的无侵入 wrapper、被动退休观察和 Verilator adapter |
| `flows/scripts/run_cv32e40p.sh` | 单程序、同 graph 双后端 gate |
| `flows/scripts/run_cv32e40p_comparison.sh` | 七程序三模型全字段等价、官方 RTL 对照和四模型性能矩阵 |

裸机程序、memory image 格式和 deterministic memory harness 与前两颗 core 共用，
位于 `designs/baselines/ibex_small/programs`、`tools` 和
`tb/ibex_harness.hpp`。

## 冻结范围

pyCircuit/handwritten executable profile 固定为：

- RV32I、RV32M、Zca 和 checked Zicsr；
- 四阶段、顺序、单发射，显式 WB 与 WB 后退休观察级；
- low `MUL` 一执行周期，`MULH*` 两执行周期，迭代 DIV/REM；
- `obi-v1` instruction/data protocol；
- `COREV_PULP=0`、`FPU=0`、`ZFINX=0`、`PULP_CLUSTER=0`、`PMP=0`；
- XFER-OBS `LC-COMMIT-BUNDLE-V2`。

这个 profile 是用于 codegen 性能与双后端语义回归的可执行公共 ISA cycle
contract，不是逐模块翻译官方 CV32E40P，也不宣称实现 XPULP、FPU、完整
privileged/debug/interrupt/PMP 行为。官方 lane 则直接使用未修改的 OpenHW
`cv32e40p_v1.8.3` RTL，提供独立设计与真实 RTL 规模的参考。

## 正确性边界

generated C++、generated Verilator 和 handwritten C++ 在七个定向程序上逐条
比较完整退休 bundle：cycle/order、PC、原始 instruction/length/next-PC、GPR
writeback、memory payload/mask 和 trap。

官方 v1.8.3 的可综合 RTL 没有可直接交给 Verilator 的完整 RVFI；上游 behavioral
RVFI 使用 dynamic queue、delay 和 `fork/join`。因此官方 lane 使用 RTL 自己标注
的 `minstret` event 做被动观察，严格检查相同镜像的 order、PC、instruction
length、全部 32-bit instruction、合法 compressed expansion、terminal EBREAK
和 memory signature。它不被表述成完整 WB/memory RVFI 等价。

## 复现

官方 checkout 必须位于 `temp/cv32e40p-official` 并精确固定到：

```text
tag:    cv32e40p_v1.8.3
commit: 360d272898d81806be3377193870dbf83a3ea79f
```

如果本地尚无 checkout：

```bash
git clone --branch cv32e40p_v1.8.3 \
  https://github.com/openhwgroup/cv32e40p.git \
  temp/cv32e40p-official
```

运行正式四模型流程：

```bash
PYC_GATE_RUN_ID=cv32e40p-repro \
PYC_CV32E40P_COMPARE_ITERATIONS=100000 \
PYC_CV32E40P_COMPARE_REPEATS=5 \
PYC_CV32E40P_SMOKE_ITERATIONS=64 \
PYC_CV32E40P_BENCH_CPU=25 \
  bash flows/scripts/run_cv32e40p_comparison.sh
```

完整合同和结果见
[`docs/baselines/cv32e40p.md`](../../../docs/baselines/cv32e40p.md)。
