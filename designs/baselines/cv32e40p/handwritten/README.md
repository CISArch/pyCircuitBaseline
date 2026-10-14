# 手写 CV32E40P profile C++ 模型

这里提供 CV32E40P 可执行公共 ISA contract 的高效 C++ 控制组。它不调用
pyCircuit runtime，不包含 generated C++，运行热路径不做 heap allocation、事件
队列或 graph-node 调度。

## 文件

- `cv32e40p_handwritten.hpp`：直接组合固定宽度 cycle state；复用经过 Ibex-small/
  maxperf 验证的独立手写 RV32IMC engine，并增加 CV32E40P profile 的 WB 后退休
  observation stage。
- `tb_handwritten.cpp`：将 model 接入三个自研 lane 共用的 memory/trace harness，
  backend identity 固定为 `handwritten-cpp`。

这里的复用是手写 C++ 源码层的公共 ISA 复用，不是对 pyCircuit graph 或 generated
artifact 的包装。该 model 对齐的是仓库冻结的 CV32E40P-profile cycle contract，
不是 OpenHW RTL 内部 pipeline 的 C++ 翻译，也不是完整 CV32E40P ISS。

## 验证

`run_cv32e40p_comparison.sh` 用七个程序将它与同 graph 的 generated C++ 和
generated Verilator 做完整 `LC-COMMIT-BUNDLE-V2` 精确比较，再分别运行 M、CSR、
Zca 和 performance verifier。正式 `perf_mix N=100000` 中，三个 model 均产生
2,800,031 cycles / 900,012 retirements，手写 C++ 中位吞吐为 3,458,553 cycles/s，
是 generated C++ 的 17.942 倍。

模型由流程固定使用以下参数编译：

```text
clang++ -std=c++17 -O2 -DNDEBUG -Wall -Wextra -Werror
```
