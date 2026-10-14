# C model 性能分析

- 日期：2026 年 8 月 13 日
- 当前 profile 基线：`b157733996e4d48f0782cee97053efbdb6eab143`
- 主机：Intel Xeon Silver 4210，固定逻辑 CPU 18
- 环境：`pycircuit-llvm19:ssq-20260812`，host perf 5.4.291
- 正式证据目录：
  `.pycircuit_out/perf/c-model-gap/20260813-c-model-profile-final-r3/`

## 一句话结论

224×14R/8W 寄存器堆的 311× 差距和三颗 CPU 的 18–28× 差距并不矛盾。
前者同时具备两个极端条件：generated 侧把宽寄存器堆展开为每周期约 9.4 万条
宿主指令，而手写侧只做直接数组访问、约 414 条宿主指令；三颗 CPU generated
每周期约 1.5–1.6 万条宿主指令，手写周期模型还必须执行取指、解码、流水、
CSR、访存、退休等 783–1,110 条宿主指令。两侧成本同时向中间靠拢，最终把
局部 316.7× 缩小成整核 19.8–30.0×。

硬件计数器可以重构全部 wall-time 差距：

```text
speedup
= generated host instructions/model-cycle
  / handwritten host instructions/model-cycle
× generated host CPI / handwritten host CPI
× handwritten host frequency / generated host frequency
```

四个模型的计数重构误差均小于 0.16%，所以“工作量膨胀 + 较低 IPC”是实测
原因，而不是计时噪声或 testbench I/O。

## 先明确“手写模型”的可信边界

`designs/baselines` 下的三份手写 C++ 是可信的**冻结 workload 控制组**，但不应
称为完整官方 core 的“完美 C model”：

- 它们是 allocation-free、flat state、cycle-accurate 的独立实现，不链接
  pyCircuit runtime 或 generated code。
- 七个定向程序覆盖当前声明的 RV32I/M、Zca、Zicsr、访存和 trap 合同；generated
  C++、generated Verilator、手写 C++ 在 `LC-COMMIT-BUNDLE-V2` 的周期、顺序、
  PC、指令、写回、访存和 trap 上严格相等。
- 它们只对应仓库冻结的 common-ISA profile，不覆盖官方 Ibex/CV32E40P 的全部
  PMP、debug、interrupt、特权、安全和可选扩展配置。
- CV32E40P 手写控制组复用同一 RV32IMC engine，再增加 post-WB retirement
  observation；它不是 OpenHW RTL 的完整独立翻译。

因此这些模型足以回答“同一周期合同若由熟练工程师直接写 C++，可快多少”，
不能单独承担完整官方核 golden reference 的角色。官方 RTL/Verilator lane 仍是
独立上游锚点。

## 正式性能结果：三颗 core 主要看什么

### 指标口径

1. **generated C++ vs handwritten C++：首先看 cycles/s。** 两者周期数和退休流
   完全相同，cycles/s 直接隔离宿主实现效率；此时 instructions/s 的倍率相同。
2. **完成程序的用户价值看 retired instructions/s 或同 workload wall time。**
   它把模型执行效率和 guest CPI 都计入。
3. **official RTL 的周期合同不同，不能只比 cycles/s。** 应使用相同退休 workload
   的 instructions/s；否则会漏掉官方 core 更低 guest CPI 的收益。
4. 性能数字只有在完整退休等价 gate 通过后才有效。单纯跑得快、但周期或退休
   行为不同的模型不能进入 C-to-C ratio。

### 已发布的多轮结果

| baseline | guest CPI（generated/hand） | generated C++ | handwritten C++ | hand / generated | generated Verilator / C++ | official 同 workload / C++ |
|---|---:|---:|---:|---:|---:|---:|
| Ibex-small | 3.333 | 0.339 Mcycle/s；0.102 MIPS | 9.619 Mcycle/s；2.886 MIPS | **28.380×** | 2.549× | 6.939× |
| Ibex-maxperf | 3.111 | 0.301 Mcycle/s；0.0968 MIPS | 6.290 Mcycle/s；2.022 MIPS | **20.883×** | 3.514× | 7.861× |
| CV32E40P | 3.111 | 0.193 Mcycle/s；0.0620 MIPS | 3.459 Mcycle/s；1.112 MIPS | **17.942×** | 4.536× | 5.892× |

这些是原结论应继续引用的正式值：Ibex-small 为九轮，另两颗为五轮交错测量。
CV32E40P 正式运行时共享主机负载较高，因此绝对吞吐和跨 core 排序不应被解释
成精确 scaling 曲线；同一次 run 内的比率与功能计数仍有效。

official lane 为什么可获得 5.9–7.9× 同 workload 加速，也应分两层理解：

| baseline | official guest CPI | official cycles/s | official / generated C++ 每周期速度 | guest 周期数收益 |
|---|---:|---:|---:|---:|
| Ibex-small | 1.667 | 1.201 Mcycle/s | 3.470× | 2.000× 更少周期 |
| Ibex-maxperf | 1.222 | 0.930 Mcycle/s | 3.088× | 2.546× 更少周期 |
| CV32E40P | 1.333 | 0.487 Mcycle/s | 2.525× | 2.333× 更少周期 |

最后一列与每周期模型速度相乘，才是 official 完成相同退休 workload 的 wall-time
收益。它与手写 C model 的抽象层次不同，不能替代 C-to-C 控制组。

## 当前 HEAD 的硬件计数归因

### 方法

新增流程先重新编译当前三份手写控制组，然后执行：

- 寄存器堆 generated/handwritten 8,192 周期、229,376 个观察点差分；
- 三颗 core 的 `perf_mix N=64` generated/handwritten 完整退休 bundle 差分；
- CPU 18 上的非 multiplex `cycles/instructions/branches/branch-misses`；
- 独立 cache/TLB 计数；
- generated 模型 997 Hz 的 user-cycle 符号采样。

命令：

```bash
PYC_GATE_RUN_ID=20260813-c-model-profile-final-r3 \
PYC_C_MODEL_PROFILE_CPU=18 \
bash flows/scripts/run_c_model_profile.sh
```

为了让短手写模型也有足够计数，寄存器堆 generated/hand 分别运行 50 万/5000 万
模型周期，CPU generated/hand 分别运行 `perf_mix` 10 万/100 万迭代。所有结果按
模型周期归一化；这轮用于归因，不替代前述多轮正式 throughput。

### 每周期宿主工作量

| 模型 | generated host inst/cycle | hand host inst/cycle | 指令工作量比 | generated IPC | hand IPC | host CPI 惩罚 | 计数预测 | 本轮 wall ratio |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 224×14R/8W regfile | 94,068 | 413.61 | **227.432×** | 1.267 | 1.743 | 1.376× | 316.346× | **316.705×** |
| Ibex-small | 15,475 | 783.17 | **19.760×** | 1.794 | 2.746 | 1.531× | 29.930× | **29.976×** |
| Ibex-maxperf | 14,949 | 924.04 | **16.178×** | 1.837 | 2.594 | 1.412× | 22.834× | **22.858×** |
| CV32E40P | 16,189 | 1,110.29 | **14.581×** | 1.746 | 2.377 | 1.361× | 19.756× | **19.771×** |

频率校正因子为 0.989–1.011；不是倍率来源。预测/实测残差为
0.075%–0.156%。当前单轮 ratio 比历史多轮中位数略高，主要来自运行时共享主机
状态和当前 small/maxperf graph 的少量更新；结论的数量级没有变化。

### generated 时间花在哪里

| 模型 | combinational eval | tick_compute | tick_commit | harness / other |
|---|---:|---:|---:|---:|
| regfile | **85.47%** | 9.01% | 4.87% | 0.56% |
| Ibex-small | **68.75%** | 16.67% | 13.55% | 0.95% |
| Ibex-maxperf | **63.23%** | 20.61% | 15.21% | 0.95% |
| CV32E40P | **61.41%** | 21.32% | 16.29% | 0.91% |

`main`/harness 只有约 1%，所以 generated 慢不是由 memh、签名检查或结果输出造成。
CPU 状态从 81/100/119 个 register 增长时，`tick_compute + tick_commit` 从
30.22% 增长到 37.61%，说明逐 primitive 状态遍历已经是独立的 P0 热点。

### cache 画像

| 模型 | generated L1D loads/cycle | hand L1D loads/cycle | generated L1D misses/cycle | hand L1D misses/cycle | generated L1I misses/cycle | hand L1I misses/cycle |
|---|---:|---:|---:|---:|---:|---:|
| regfile | 20,713 | 111.84 | 5,485.55 | 1.496 | 8,068.58 | 0.0010 |
| Ibex-small | 3,733.56 | 212.31 | 10.25 | 0.0016 | 1,094.19 | 0.0044 |
| Ibex-maxperf | 4,132.76 | 267.39 | 13.29 | 0.0017 | 884.21 | 0.0060 |
| CV32E40P | 4,624.47 | 355.08 | 61.82 | 0.0025 | 1,178.31 | 0.0112 |

generated 的 LLC miss 仍很低：regfile 为 0.0129/model-cycle，三颗 CPU 均低于
0.0021/model-cycle。因此主要问题不是 DRAM，而是巨大的动态指令量、L1/L2 数据
工作集和生成代码的 I-cache footprint。cache event 是 Xeon 4210 的 PMU 口径，
适合本机归因，不应直接作为跨微架构性能 gate。

## 311× 到底从哪里来

### 1. 算法复杂度已经在 graph 中固化

寄存器堆 generated 每次 `comb()` 固定包含：

- 4,928 个地址 equality；
- 4,942 个 mux；
- 每模型周期两次完整组合求值，即 19,740 个 EQ+MUX 动作；
- 两个边沿都遍历 224 个 state primitive 做 compute/commit。

手写模型的读是 `state[address]`，当前行为匹配模型的写只有一个有效 lane，复杂度
接近 O(read ports + writes)。generated 则是 O(entries × (read ports + write
ports))。这先形成 227.432× 的**真实宿主指令量**差距，再由低 IPC 放大为 316.7×。

前一报告给出的 897× 是“高层动作数”静态估算，不是等成本宿主指令；硬件计数
说明 311×/316× 是怎样从该静态结构落到真实 CPU 上的。

### 2. CPU generated 每周期本身小约 6×

| graph | module ops | registers/bits | EQ+MUX 源码调用 | profile executable `.text` |
|---|---:|---:|---:|---:|
| regfile | — | 224 / 14,336 | 9,870 | 319,901 B |
| Ibex-small | 2,922 | 81 / 1,935 | 599 | 211,962 B |
| Ibex-maxperf | 2,700 | 100 / 2,279 | 509 | 217,530 B |
| CV32E40P | 2,874 | 119 / 2,623 | 545 | 235,786 B |

静态 EQ+MUX 数不能覆盖 CPU 的算术、extract/concat、CSR 和状态操作，但它解释了
宽寄存器堆为何是病理极值。运行时 generated 成本也从 regfile 的 94,068 条宿主
指令/model-cycle 降到 CPU 的约 15–16K，约小 5.8–6.3×。
表中 `.text` 包含各自的 benchmark/harness，只用于说明生成模型的代码 footprint，
不用于推导倍率；倍率归因使用的是前述按模型周期归一化的硬件计数。

### 3. CPU 手写分母反而大约 2–2.7×

寄存器堆手写周期只有直接数组读写和 checksum，约 414 条宿主指令。CPU 手写
模型每周期还必须完成请求/响应、压缩指令拼接、完整 decode、GPR、ALU/M、CSR、
memory handshake、流水状态和退休 bundle，因此为：

- Ibex-small：783 条/model-cycle；
- Ibex-maxperf：924 条/model-cycle；
- CV32E40P：1,110 条/model-cycle。

相对 regfile 分别增加 1.89×、2.23×、2.68×。generated 分子缩小约 6×，手写
分母扩大约 2–2.7×，二者相乘，正好解释局部/整核倍率相差 10.565×、13.855×、
16.018×。

### 4. 手写 core 之间为什么也不同

- Ibex-small 每模型周期手写工作量最低，没有额外 WB retirement stage，所以
  cycles/s 和 C-to-C ratio 都最高。
- Ibex-maxperf 增加 WB state、maxperf 数据通路和单周期乘法相关处理，手写每周期
  宿主指令比 small 多约 18%；guest CPI 从 3.333 降到 3.111，但不足以完全抵消
  每周期成本。
- CV32E40P 再增加 post-WB observation 和整份退休 payload 搬运，手写每周期宿主
  指令比 maxperf 多约 20%；generated 侧也增加到 119 个状态，但只比 maxperf 多
  约 8% 宿主指令，因此 hand/generated ratio 进一步下降。

这解释的是当前冻结 cycle model 的成本，不是三颗官方 RTL 的面积、IPC 或完整
微架构优劣。

## generated C++ 的具体 P0 原因

1. **门级展开缺少高层数组语义。** GPR/大寄存器堆被 equality+MUX 扫描替代直接
   索引，产生 O(entries×ports) 工作量。
2. **全 cone、低 activity 求值。** generated 每周期围绕状态边沿执行两次完整
   comb；无论当前指令是否使用 divider、CSR、memory 等路径，静态图仍计算大部分
   cone。手写模型用控制流跳过 inactive 路径，并在 posedge 直接组成所需输出。
3. **逐 primitive 状态调度。** 每个时钟边沿都对所有 `pyc_reg` 调用
   `tick_compute/tick_commit`；手写模型使用 flat `State`，falling edge 是 no-op，
   只更新真正变化的字段。
4. **代码与数据局部性差。** 大量 `Wire<N>` 临时值、分片 eval 函数和 scalar state
   使 I-cache/L1D 压力远大于手写数组/结构体。
5. **不是 harness 或磁盘 I/O。** `--no-trace` 下 generated 的 `main` 采样仅约 1%。

## 优化优先级与性能 gate

必须继续遵守 gate-first 和双后端同语义原则，不能仅在 C++ emitter 中把某个
MUX pattern 偷换成数组：

1. 在 dialect/MLIR 层定义并验证 state-array/regfile 的读写、地址范围、r0、同址
   多写优先级和 tick/commit 语义；C++ 与 Verilog 共同消费该语义。
2. 加入共享的 activity-aware、dead-cone、CSE/DCE 和 conditional state-update
   pass，避免对 inactive cone 和 hold state 做动态工作。
3. 对两阶段调度做 edge/observation specialization：保留 pyc4.0 的周期语义，但
   只重新计算 post-edge 可观察输出依赖的 cone，falling edge 不遍历无关状态。
4. 让状态存储和窄位运算更紧凑，减少 heap-owned primitive、指针追踪、`Wire`
   materialization 和超大直线代码 footprint。
5. 每次优化至少同时守住：
   - G2 周期/完整退休 bundle 双后端等价；
   - host instructions/model-cycle；
   - generated cycles/s 与 retired instructions/s；
   - generated Verilator/C++ ratio；
   - 本机辅助的 L1I/L1D profile。

首要目标不是直接承诺 1,000×，而是先把 CPU 的 15–16K host inst/model-cycle 和
30–38% 状态调度热点降到接近手写控制组，同时确保三个 core 的完整行为 gate
持续通过。

## 寄存器堆结果的额外限制

本轮 regfile 手写模型仍有意匹配当前 generated C++ 的实际“仅 write lane 7
生效”行为。原生 Verilog 的多驱动 next-net 与 C++ 不等价；因此 316.7× 只能作为
C-to-C 病理结构诊断，不能升级为正确的双后端正式 baseline。修复该语义必须先在
dialect/verifier 中定义多写规则，再同时修复两后端。

## 历史基线与“1000×”来源

CPU baseline 前的基点是 `61b0b80`：Python unit tests、G1、G2 和 nightly
simulation 均通过，但当时的 `linx_cpu` 吞吐数字受进程启动主导，不执行 RV32
decode 或 retirement，不能作为性能 oracle。

“约 1000×”最早只出现在该基点提交的两份文字简报中，没有配套手写模型、原始
timing log 或比较脚本。其可追溯的静态来源是 XiangShan-pyc 224×14R/8W
寄存器堆：一次组合求值有 4,928 个地址比较和 4,942 个 MUX；把每周期两次求值
除以历史简化的 14R+8W 数组动作，得到 `897.273×` 的高层工作量估算。

后续可审计的五轮运行在相同激励、周期边界和 checksum 下测得 generated C++
39,302 cycles/s、手写 C++ 12,231,151 cycles/s，即 **311.213×** 中位差距
（保守 276.532×）。该局部样例当前只匹配 generated C++ 的实际单写口行为，且
与 Verilog 存在多写口语义分歧；它是病理结构诊断，不是双后端正确整核 baseline。
因此可引用的结论是：三颗完整 CPU gate 证明约 18–28×，局部寄存器堆证明 311×
运行时差距和约 897× 静态压缩空间；两者均不证明普遍整核 1,000×。

## 新增文件

| 文件 | 作用 |
|---|---|
| `flows/scripts/run_c_model_profile.sh` | 正确性门、Docker 隔离、host perf attach、cache 与热点的一键流程 |
| `flows/tools/summarize_c_model_profile.py` | 模型身份/时间/计数校验和速度差分解 |
| `tests/test_c_model_profile.py` | 正向分解、cache/hotspot 解析及身份/计数负向测试 |
| 本报告 | 区分正式倍率、当前归因值和可信边界 |
