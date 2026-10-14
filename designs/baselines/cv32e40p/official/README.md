# 官方 OpenHW CV32E40P 参考模型

本目录不复制或修改上游 RTL。`run_cv32e40p_comparison.sh` 从
`temp/cv32e40p-official` 读取官方 manifest，并强制 checkout 同时满足：

```text
tag:    cv32e40p_v1.8.3
commit: 360d272898d81806be3377193870dbf83a3ea79f
```

上游使用 Solderpad Hardware License 0.51，并明确允许按 Apache-2.0 处理。上游
许可证和版权均保留在 checkout 中；本仓库只保存互操作 wrapper/harness。

## 文件与配置

- `cv32e40p_official_top.sv`：实例化未经修改的 `cv32e40p_top`，参数固定为
  `COREV_PULP=0`、`COREV_CLUSTER=0`、`FPU=0`、`ZFINX=0`、
  `NUM_MHPMCOUNTERS=1`；外部使用官方 OBI signals。
- `tb_official.cpp`：驱动相同 deterministic memory image，检查 signature/trap，
  输出 backend identity `official-cv32e40p-verilator`。

wrapper 只观察层次信号，不反馈或改变 core 行为。常规 instruction 使用官方
`id_stage_i.minstret` pulse；上游源码明确说明该 issued count 在 CSR 规则下对应
retired instruction count。EBREAK/illegal 由同一 validity-gated decode observation
补入终止记录。

## 为什么不直接使用上游 RVFI

v1.8.3 提供的 RVFI 位于 behavioral testbench，不是可综合 RTL interface；其中
含 SystemVerilog dynamic queue、`#delay` 和 `fork/join`，不能作为本次 Verilator
性能 reference 的可综合热路径。当前被动 wrapper 因此验证：

- 连续 retirement order；
- 精确 PC 与 instruction length；
- 所有未压缩 instruction 精确相同；
- 官方 compressed decoder 输出合法 32-bit expansion；
- terminal EBREAK cause、总 retirement count 与最终 memory signature；
- 固定 workload 的周期公式。

它不输出逐条 GPR writeback/memory payload，不能替代 generated C++、generated
Verilator、handwritten C++ 三者的完整 bundle gate。

Verilator 5.020 编译 frozen v1.8.3 时需要
`-Wno-PINMISSING -Wno-BLKANDNBLK -Wno-COMBDLY -Wno-fatal`。这些只处理已知上游
lint/行为建模兼容性；编译错误仍会失败，完整 build log 保存在每次 run 目录。
