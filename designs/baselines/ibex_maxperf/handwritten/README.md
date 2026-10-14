# Ibex-maxperf 手写 C++ 模型

`ibex_maxperf_handwritten.hpp` 将独立 flat C++ 状态机固定为 maxperf profile；
实现主体是 `ibex_small_handwritten.hpp` 中的 `HandwrittenIbex<true>`。模板只共享
体系结构代码，不调用 generated runtime，也不读取 pyCircuit graph，因此仍是独立
C-to-C 性能控制组。

maxperf specialization 增加真实 WB state，改变 MUL/MULH 延迟，并把 GPR 写回和
`LC-COMMIT-BUNDLE-V2` 退休放在 WB transfer。模型无动态分配、无通用 Wire graph、
每个外部周期均执行一次，不跳过等待周期。

可信边界是：七个 directed program 上与 generated C++ 精确同周期/同退休；
M/CSR/Zca/perf 独立 verifier 全通过；`perf_mix N=64` 的 588 条退休记录又与官方
maxperf RVFI 在 PC 偏移归一化后完全一致。它不是形式证明，也不覆盖 Zcb/Zcmp、
PMP/debug/interrupt/backpressure。
