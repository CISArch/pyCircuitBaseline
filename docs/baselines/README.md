# CPU baseline 文档

| 文档 | 内容 |
|---|---|
| [boom.md](boom.md) | boom（imported BOOM）管线、工具链裁定、已知坑与 Dhrystone 复现 |
| [pgo.md](../pgo.md) | 生成 C++ 模型的两阶段 GCC PGO 构建方法 |

ibex 系列（ibex_small / ibex_maxperf / cv32e40p）、rocketchip 的 soc_vn 设计与
rv32_benchmarks / XiangShan-pyc 已移除，其历史报告未保留。设计源码见 `designs/`，
生成的 trace、日志与二进制位于 `.pycircuit_out/`，可删除并重建。
