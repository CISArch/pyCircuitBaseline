# 官方 lowRISC Ibex-small 效率参考

本目录保存将官方 lowRISC Ibex RTL 接入 pyCircuit Ibex-small 性能基线所需的
最小、可提交基础设施。官方仓库本身不会复制进 Git；一键流程会将其固定在：

```text
/home/ssq/workspace/pyCircuit/temp/ibex-official
```

固定版本和配置为：

```text
repository: https://github.com/lowRISC/ibex.git
commit:     7b5df75a041affe56e8c235260f98a09b3319008
config:     small
```

这与 [`ibex-small.md`](../../../../docs/baselines/ibex-small.md)
使用相同的官方锚点与机器合同。

## 文件职责

| 文件 | 作用 |
|---|---|
| [`ibex_official_perf_top.sv`](ibex_official_perf_top.sv) | 实例化官方 `ibex_top`，显式固定全部 `small` 参数，并暴露总线和 RVFI 退休信号 |
| [`ibex_official_perf.core`](ibex_official_perf.core) | FuseSoC/Verilator 构建描述；不启用官方指令 tracer |
| [`tb_official.cpp`](tb_official.cpp) | memory image、确定性一周期总线、RVFI trace、结果检查和无 trace 计时 harness |
| [`link.ld`](link.ld) | 将共享 `perf_mix` 放到官方 reset vector `0x80` |

官方 RTL 始终从固定 checkout 读取。这里的 wrapper 和 harness 是项目侧测试
基础设施，不修改官方源码，也不代表 lowRISC 对本 benchmark 的背书。

## 比较原则

共享 workload 是 [`perf_mix.S`](../programs/perf_mix.S)。短测试首先比较：

- 退休指令编码和顺序；
- PC/next-PC（扣除官方固定的 `0x80` reset-vector 偏移）；
- GPR 写回；
- load/store 地址、mask 和数据；
- 最终 EBREAK trap。

比较器是
[`verify_ibex_official_equivalence.py`](../../../../flows/tools/verify_ibex_official_equivalence.py)。
体系结构行为相同之后，长测试关闭所有 trace，交错运行：

1. pyCircuit generated C++；
2. pyCircuit generated Verilog via Verilator；
3. official Ibex RTL via Verilator。

三者每轮执行相同的 `9N+12` 次退休。官方 RTL 和 pyCircuit baseline 是不同
微架构，因此不要求周期一致；报告同时列出 cycles/s、instructions/s 和
cycles/instruction。

## 一键复现

先确保当前 pyCircuit baseline 的冻结产物存在，然后从仓库根目录运行：

```bash
PYC_GATE_RUN_ID=ibex-official-repro \
PYC_IBEX_OFFICIAL_ITERATIONS=20000 \
PYC_IBEX_OFFICIAL_REPEATS=9 \
PYC_IBEX_BENCH_CPU=0 \
  bash flows/scripts/run_ibex_official_comparison.sh
```

流程会自行：

- clone/fetch 并校验官方 commit；
- 在 `.pycircuit_out` 创建隔离的 FuseSoC 2.4.3 环境；
- 构建共享裸机镜像和官方 no-trace model；
- 执行 `N=64` 的跨实现退休比较；
- warm up 三个 executable；
- 轮转三者运行顺序并执行重复性能测试；
- 检查每轮周期/退休数并生成 JSON summary。

完整报告和冻结数据见
[`ibex-small.md`](../../../../docs/baselines/ibex-small.md)。

## 生成产物

最终证据目录为：

```text
.pycircuit_out/baselines/ibex-official/20260812-ibex-official-final/
```

主要文件包括：

- `summary.json`：等价性和性能总摘要；
- `equivalence_summary.json`：短 trace 的体系结构比较；
- `performance_summary.json`：九轮原始值、中位数、范围和比率；
- `perf_mix.official.jsonl`：官方 `N=64` RVFI 退休 trace；
- `environment.txt`：CPU、容器、Verilator 和工具链信息；
- `*_N.log`：每个 backend 每一轮的原始 `RESULT` 行。

所有 `.pycircuit_out` 和 `temp` 内容均为可重建产物，不提交到仓库。
