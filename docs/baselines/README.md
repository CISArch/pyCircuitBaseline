# CPU baseline 文档

本目录只保留入口、总览、各 core 报告和一份 C model 性能分析。每份 core
报告同时包含机器合同、实现边界、正确性、参考模型、性能与复现命令；生成的
trace、日志和二进制始终位于 `.pycircuit_out/`，可删除并重建。

| 文档 | 内容 |
|---|---|
| [overview.md](overview.md) | 三颗 core 的完成状态、共同 gate 与横向结论 |
| [ibex-small.md](ibex-small.md) | Ibex-small 合同、实现、手写/官方对照、结果与复现 |
| [ibex-maxperf.md](ibex-maxperf.md) | Ibex-maxperf 合同、四模型结果与复现 |
| [cv32e40p.md](cv32e40p.md) | CV32E40P 合同、四模型结果与复现 |
| [rocketchip.md](rocketchip.md) | rocketchip 合同、实现、riscv-tests 合规与 Dhrystone 结果与复现 |
| [boom.md](boom.md) | boom（imported BOOM）管线、工具链裁定、已知坑与 Dhrystone 复现 |
| [c-model-profile.md](c-model-profile.md) | 原生寄存器堆、三颗 core 的性能归因与优化方向 |

设计源码和就地运行入口在 `designs/<core>/`；rocketchip 的
合规/基准复现入口见 `flows/scripts/run_soc_vn_*.sh`；boom 的
一条龙入口见 `flows/scripts/run_boom_dhry.sh`。
