# CPU baseline 模型选择

本文对 pyCircuit CPU 性能 baseline 候选模型进行简要比较。这六个设计构成了一条从“微控制器级顺序核”到“高性能宽发射乱序核”的复杂度阶梯：

```text
Ibex-small → Ibex-maxperf → CV32E40P → Rocket → BOOM → XiangShan Kunminghu-v2
```

## 微架构对比

| CPU | ISA / 位宽 | 流水线 | 执行顺序 | 发射能力 | 缓存层级 | MMU / Linux | 主要特点 |
|---|---|---:|---|---|---|---|---|
| **Ibex-small** | RV32IMC | **2 级** | 顺序执行、顺序提交 | 单发射 | 命名配置无 I$，无 D$；直接连接存储器接口 | 无 MMU；面向裸机/RTOS | 3-cycle 乘法器、无分支预测，结构最简单，适合作为第一颗 CPU baseline |
| **Ibex-maxperf** | RV32IMC | **3 级** | 顺序执行、顺序提交 | 单发射 | 同样无 I$/D$ | 无 MMU；面向裸机/RTOS | 增加 WB 级、单周期乘法器、Branch Target ALU；适合与 small 做受控对比 |
| **CV32E40P** | RV32IM[F/Zfinx]C + XPULP | **4 级** | 顺序执行、顺序提交 | 单发射 | 无内置 cache；有取指 prefetch buffer，可外接 cache | 无 MMU；面向嵌入式/RTOS | 独立 SystemVerilog 实现，hazard、forwarding、异常和 LSU 更完整 |
| **Rocket** | 典型 RV64GC，也可配 RV32 | **5 级** | 顺序执行、顺序提交 | 单发射 | Tile 内 L1 I$ + D$；SoC 可配共享 L2 | 有 MMU；可启动 Linux | 分支预测、TLB/PTW、非阻塞 D$、TileLink，进入应用处理器复杂度 |
| **BOOM** | RV64GCB | 概念上 **10 级**，实现中约 **7 个合并阶段** | **乱序执行、顺序提交** | 多发射、参数化；建议从 Medium 的 2-wide decode 开始 | L1 I$ + D$；通过 Chipyard 配 L2 | 有 MMU；可启动 Linux、运行 SPEC | Rename、ROB、Issue Queue、LSQ、复杂旁路和唤醒网络 |
| **XiangShan Kunminghu-v2** | RV64，含 Vector 1.0 等扩展 | **13 级** | **乱序执行、顺序提交** | 宽发射：6-wide decode/rename、8-wide commit，多执行端口 | 典型 L1 I/D 64–128 KiB；L2 512 KiB–1 MiB；系统可含 L3 2–16 MiB | Sv39/Sv48、虚拟化；完整 Linux | 160-entry ROB、向量、复杂预测器与预取器，是最终规模压力测试 |

结构数据来自官方配置和文档：

- [Ibex 配置](https://ibex-core.readthedocs.io/en/latest/02_user/configuration.html)
- [CV32E40P 流水线](https://docs.openhwgroup.org/projects/cv32e40p-user-manual/en/cv32e40p_v1.8.0/pipeline.html)
- [Rocket 技术报告](https://people.eecs.berkeley.edu/~krste/papers/EECS-2016-17.pdf)
- [BOOM 流水线](https://docs.boom-core.org/en/latest/sections/intro-overview/boom-pipeline.html)
- [香山 V2 典型配置](https://docs.xiangshan.cc/projects/user-guide/en/kunminghu-v2/typical-configuration/)

## 开源生态、年代与热度

以下数据截至 2026-08-12。GitHub Star 和 Fork 数量为当日近似值；Ibex-small 和 Ibex-maxperf 共用同一个仓库。

| CPU | 上游实现形式 | 开源许可证 | 项目年代 | 当前活跃状态 | GitHub 热度 | 接入 pyCircuit 难度 |
|---|---|---|---|---|---:|---|
| **Ibex-small** | 原生 SystemVerilog | Apache-2.0 | Ibex 仓库约 2017 年起；前身 Zero-riscy | **活跃**，2026 年仍持续开发 | 约 **2.0k stars / 784 forks** | 低 |
| **Ibex-maxperf** | 与 small 同一套 SystemVerilog | Apache-2.0 | 同上 | **活跃** | 与 small 共享热度 | 低；可复用大部分 small 工作 |
| **CV32E40P** | 原生 SystemVerilog | Solderpad 0.51，可按 Apache-2.0 使用 | RI5CY 约 2016 年；2020 年转 OpenHW | **稳定维护型**；v1.8.3 RTL 已冻结 | 约 **1.3k stars / 546 forks** | 低—中 |
| **Rocket** | Chisel 生成 RTL | BSD/Apache 等组件混合 | 经典技术报告发表于 2016 年 | **活跃且成熟**；有双周开发会议 | 约 **3.8k stars / 1.3k forks** | 高 |
| **BOOM** | Chisel 生成 RTL；依赖 Chipyard | BSD-3-Clause / Apache-2.0 | 当前 SonicBOOM/BOOMv3 约 2020 年 | **活跃研究项目**，官方仍称 WIP | 约 **2.2k stars / 522 forks** | 很高 |
| **XiangShan-v2** | Chisel 生成 RTL | 木兰宽松许可证 v2 | 项目始于 2020 年；Kunminghu 为第三代 | v2 **维护中但非主开发线**；v3 是活跃开发线 | 项目约 **7.2k stars / 934 forks** | 极高 |

热度和维护状态参考各项目官方仓库：

- [Ibex](https://github.com/lowRISC/ibex)
- [CV32E40P](https://github.com/openhwgroup/cv32e40p)
- [Rocket Chip](https://github.com/chipsalliance/rocket-chip)
- [BOOM](https://github.com/riscv-boom/riscv-boom)
- [XiangShan](https://github.com/OpenXiangShan/XiangShan)

香山官方明确建议研究和下游应用优先使用稳定的 `kunminghu-v2`，而 `kunminghu-v3` 仍在快速演进。

## Baseline 建立顺序

### 1. Ibex-small → Ibex-maxperf

两者来自相同源码、使用相同基础 ISA，并且都没有启用缓存，主要差异集中在流水线深度和执行单元：

- Ibex-small 为 2 级流水线，使用 3-cycle 乘法器。
- Ibex-maxperf 增加 Writeback Stage、单周期乘法器和 Branch Target ALU。

这一组是最干净的受控变量实验，可用于观察流水线寄存器、旁路路径和组合逻辑规模变化如何影响生成 C model 的执行效率。

### 2. Ibex-maxperf → CV32E40P

两者仍属于小型顺序单发射核，但 CV32E40P 是独立设计，具备四级流水线和更完整的 hazard、forwarding、异常、中断及 LSU 行为。加入它可以检查优化是否真正具有通用性，而不是只针对 Ibex 的结构或编码模式生效。

### 3. CV32E40P → Rocket

Rocket 首次引入应用处理器级结构，包括：

- 分支预测；
- MMU、TLB 和 Page Table Walker；
- L1 指令缓存和数据缓存；
- TileLink 互连；
- Linux 启动能力。

这一阶段主要检验 simulator 在缓存状态机、地址转换、总线协议和更大模块层次下的扩展性。

### 4. Rocket → BOOM

Rocket 和 BOOM 可以共享较多 Rocket Chip/Chipyard 基础设施，因此这一阶段能相对集中地引入乱序执行带来的复杂度：

- Register Rename；
- Reorder Buffer；
- 多个 Issue Queue；
- Load/Store Queue；
- 多发射和多执行端口；
- 复杂的旁路、唤醒和选择逻辑。

建议先使用 Medium BOOM 的 2-wide decode 配置，不要一开始选择最大配置。

### 5. BOOM → XiangShan Kunminghu-v2

XiangShan Kunminghu-v2 进一步扩大前端宽度、ROB、物理寄存器、Issue Queue、执行端口和缓存层次，同时加入向量执行、复杂分支预测和预取器。它适合作为最终规模和低活动率场景的压力测试，而不适合作为早期移植对象。

## 总结

推荐顺序可以概括为：

```text
无缓存顺序核
  → 完整嵌入式顺序核
  → 带缓存和 MMU 的顺序核
  → 参数化乱序核
  → 高性能宽发射乱序核
```

对应具体模型：

1. 第一颗 CPU baseline：**Ibex-small**。
2. 第一阶段：**Ibex-small + Ibex-maxperf + CV32E40P**。
3. 后续阶段：**Rocket → BOOM → XiangShan Kunminghu-v2**。

该顺序不仅体现代码规模从小到大，还逐步增加流水线深度、缓存和 MMU、乱序调度、多发射、向量以及更复杂的存储层次，适合用于定位 pyCircuit 生成 C model 的性能瓶颈随微架构复杂度增长的变化规律。
