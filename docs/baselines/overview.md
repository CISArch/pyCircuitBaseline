# CPU baseline 总览

模型选择计划的第一阶段已经形成三颗可执行 baseline：Ibex-small、
Ibex-maxperf、CV32E40P。每颗都有 pyCircuit generated C++、同 graph generated
Verilog/Verilator、独立手写 C++ 和 pinned official RTL/Verilator reference。

## 完成状态

| baseline | pyCircuit profile | handwritten | official anchor | directed correctness |
|---|---|---|---|---|
| Ibex-small | 2-stage / RV32IMC_Zicsr | 独立 flat state model | lowRISC `7b5df75...`, small | 7 programs, full bundle exact；official RVFI cross-check |
| Ibex-maxperf | 3-stage + WB / RV32IMC_Zicsr | 独立 maxperf cycle profile | lowRISC `7b5df75...`, maxperf | 7 programs, full bundle exact；official RVFI cross-check |
| CV32E40P | 4-stage + OBI / RV32IMC_Zicsr | 独立 common-ISA cycle profile | OpenHW v1.8.3 `360d272...` | 7 programs, full bundle exact；official control-flow/signature cross-check |

所有 pyCircuit profile 在 emit 前经过 `pyc-check-cpu-contract`，语义来自同一个
specialized dialect graph 并进入两个 backend；没有 backend-only CPU semantic
fix。当前最终 graph compile stats 为：

| profile | module ops | registers | register bits | max logic depth |
|---|---:|---:|---:|---:|
| Ibex-small | 2,922 | 81 | 1,935 | 92 |
| Ibex-maxperf | 2,700 | 100 | 2,279 | 93 |
| CV32E40P | 2,874 | 119 | 2,623 | 93 |

状态规模按 81/100/119 registers 递增，但 specialized lowering 后的 op count 并不
单调，不能单独当作复杂度指标。这些数字也不是官方 RTL gate/cell count；尤其
CV32E40P profile 是公共 ISA 性能 contract，不等同于完整 XPULP RTL 翻译。

## 效率结论

下表只比较每个 baseline 内部同一次 run 的 ratio。不同 baseline 的 N、绑核和
主机负载不同，不能将绝对 throughput 横向当成精确 scaling 曲线。

| baseline | handwritten / generated C++ | generated Verilator / generated C++ | official same-workload / generated C++ |
|---|---:|---:|---:|
| Ibex-small | **28.380×** | **2.549×** | **6.939×** |
| Ibex-maxperf | **20.883×** | **3.514×** | **7.861×** |
| CV32E40P | **17.942×** | **4.536×** | **5.892×** |

前两列的 model cycle/retirement 完全相同，因此隔离的是实现执行效率。official
lane 的周期合同不同，最后一列使用 instructions/s 表示完成相同退休 workload
的 wall-time speedup。

三颗 core 一致支持以下判断：generated C++ 尚未达到高效手写 C model 的水平，
应作为 P0 性能问题处理。可信复现范围是约 **18–28×**，不是 1,000×。下一阶段
性能优化应继续以三颗 baseline 的完整退休 gate 作为保护，并在 MLIR/dialect 层
引入 activity-aware scheduling、dead-cone/state 更新优化，禁止只给 C++ backend
打语义补丁。

各自的合同、代码位置、手写/官方对照、结果和复现命令均已合并进
[`ibex-small.md`](ibex-small.md)、[`ibex-maxperf.md`](ibex-maxperf.md) 与
[`cv32e40p.md`](cv32e40p.md)。局部寄存器堆的 311× 运行时测量、历史“1000×”
来源和三颗 core 的 host profile 见 [`c-model-profile.md`](c-model-profile.md)。

## CPU baseline 之前的项目状态

基点 `61b0b80` 的 Python unit tests、G1、G2 与 nightly simulation 均通过；当时
唯一的 `linx_cpu` 吞吐数字受进程启动主导，既没有 RV32 decode 也没有退休接口，
不能作为 CPU 性能基线。三颗 CPU workflow 因此显式构建裸机镜像、检查退休 bundle
并只在 trace-free 稳态窗口计时。
