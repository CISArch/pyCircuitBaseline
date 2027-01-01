# designs/boom — 上游 TestHarness 加 BOOM 核

本目录**不是手写设计**。BOOM 的 pyCircuit 设计由 [`fir2pyc`](../../flows/fir2pyc)
从 rocket-chip 上游的 `TestHarness` 生成：

```
designs/boom/riscv-boom（BOOM 源码，git submodule）+ designs/boom/scala（配置）
        │  flows/scripts/build_boom_fir.sh（rocket-chip 检出 + scalac + ElaborateMain）
        ▼
TestHarness.fir（去掉 printf / assert，sha256 见 spec.json）
        │  flows/scripts/build_rocket.sh（ROCKET_FIR / ROCKET_SPEC 指向本设计）
        ▼
启动地址改为 0x80000000 → fir2pyc emit → pyc-opt 检查 → pycc → C++ / Verilog → Rocket 基准的驱动与测试平台
```

## 设计

顶层是 rocket-chip 上游的 `freechips.rocketchip.system.TestHarness`，配置是
[`MediumBoomConfig`](scala/MediumBoomConfig.scala)：`WithNMediumBooms(1) ++
WithCoherentBusTopology ++ BaseConfig`，即 Rocket 基准的 `DefaultConfig` 把 Rocket 核
换成一个 MediumBOOM 核，系统外围（调试模块、BootROM、时钟中断、MMIO 与从端口）
与 Rocket 基准相同。

`designs/boom/scala/ElaborateMain.scala` 是独立的 elaborate 入口，与
`freechips.rocketchip.diplomacy.Main` 逻辑相同，但不依赖 mill 的 `mainargs`。

这份配置决定 `spec.json` 记录的设计（FIRRTL 的 sha256）；改动任何一项都会得到另一个
设计，需要重新生成并重新验证。

## 流程

BOOM 基准复用 Rocket 基准的整条流程，只多一个入口脚本：

- `flows/scripts/run_boom_bench_case.sh --bench <name> [--with-chisel]` 设置
  `ROCKET_FIR`（本设计的 FIRRTL，首次使用时由 `build_boom_fir.sh` 生成）、
  `ROCKET_SPEC`（本目录的 `spec.json`）、`ROCKET_OUT` 与 `BENCH_CASE_DIR`（产物
  放在 `.pycircuit_out/boom/` 下，与 Rocket 基准的缓存分开），然后运行
  `flows/scripts/run_rocket_bench_case.sh`。
- 模型、驱动、镜像和参考后端都是 Rocket 基准的那一套：启动地址由 BootROM 的
  `0x10040` 改到 `0x80000000`，镜像直接写入 AXI4RAM，停机地址上的小程序向 MMIO
  写入标志，各后端读同一个字判定结束；`--with-chisel` 追加 firtool/Verilator 参考
  后端。

## 契约

- `spec.json`：本设计的生成契约——上游 BOOM 与 rocket-chip 的固定提交、顶层与
  配置类、工具链版本、期望的 `.fir` 指纹与外部模块清单。`build_boom_fir.sh` 与
  `build_rocket.sh` 按它校验，不一致必须显式失败，不得静默降级。
- 生成产物（`.fir` / `.mlir` / C++ / Verilog）**不入库**；只有配置与指纹入库。
- 本目录**禁止手写设计模块与测试平台**：BOOM 的设计只能由 fir2pyc 从上述 FIRRTL
  生成，基准只能通过 Rocket 基准的流程运行。

## 入口

```bash
export PYC_COMPILER_ROOT=/path/to/pyCircuit
export FIRTOOL=/path/to/firtool-1.62.0/bin/firtool
export RISCV_GCC=riscv64-unknown-elf-gcc
export ROCKET_CHIP_DIR=/path/to/rocket-chip   # 可选：已有的检出，默认克隆到 .pycircuit_out/boom/rocket-chip

make boom-fir                                   # 设计源码 → .pycircuit_out/boom/fir/TestHarness.fir（需 JDK 17 与 mill）
make boom-bench BENCH=coremark                 # 一个基准，三个后端
```

`BOOM_FIR` 可指定现成的 FIRRTL 文件，跳过生成。详细说明与验证记录见
[`docs/baselines/boom.md`](../../docs/baselines/boom.md)。
