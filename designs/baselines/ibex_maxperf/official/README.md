# 官方 lowRISC Ibex-maxperf 测试通道

本目录仅保存项目侧 wrapper/harness；上游源码位于 `temp/ibex-official`，固定 commit
`7b5df75a041affe56e8c235260f98a09b3319008`，不纳入仓库提交。

`ibex_official_maxperf_top.sv` 使用官方 named config 的关键参数：
`RV32MSingleCycle`、`RV32ZcaZcbZcmp`、`BranchTargetALU=1`、
`WritebackStage=1`，并关闭 cache/PMP/debug/security/predictor。RVFI harness 使用
与 pyCircuit lane 相同的一周期确定性 memory policy，但官方程序链接到 `0x80`，
比较器会归一化 PC。

官方 lane 与 pyCircuit lane比较体系结构退休行为，不要求微架构周期相同。完整流程：

```bash
bash flows/scripts/run_ibex_maxperf_comparison.sh
```
