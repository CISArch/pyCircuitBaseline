# designs/rocket — fir2pyc 生成入口

本目录**不是手写设计**。rocketchip 的 pyCircuit 设计由
[`fir2pyc`](../../third_party/fir2pyc) 从
[`third_party/rocketchip`](../../third_party/rocketchip) 生成：

```
third_party/rocketchip  (Chisel → FIRRTL 3.3.0 生成入口, git submodule)
        │  scripts/elaborate.sh
        ▼
TestHarness.fir   sha256 b5b2d03f…（见 spec.json）
        │  python3.11 -m fir2pyc.cli emit --top TestHarness
        ▼
pyc textual MLIR → pyc-opt 检查 → pycc → C++ / Verilog
```

**当前状态（P3，生成流水线已落地）**：`flows/scripts/build_rocket.sh` 按
`spec.json` 生成 `bench` / `dtm` 两变体，产物写在
`.pycircuit_out/rocket/<variant>/`（不入库）。每一步按
`.fir` sha256 + 变体 + 工具链版本缓存，命中即跳过；`.fir` 指纹不符直接报错。

- `bench`：`--stub-extmodules` 把 SimDTM/EICG/plusarg 全部桩化为常量
  （fir2pyc 会把 clock 输出直通到 clock 输入，门控保持常开）。BootROM 在
  0x10040 是 wfi 等待路径（正常由 DTM 置 PC），因此把 reset vector 重定向到
  0x80000000（在已验证的 `.fir` 副本上替换，fir2pyc 的
  `--rewrite-literal` 无法词法化带 `@[source]` 注解的行）。镜像可直接从
  AXI4RAM 启动。配套 direct-load 驱动：`tools/driver_bench.cpp`；判停在两个
  halt 地址上安装一段桩，向**非缓存 MMIO**（0x60000100）写 sentinel 1/2，
  C++ 与 Verilator 读同一个字、在同一个 posedge 判停。
- `dtm`：SimDTM 保留为 `pyc.ext_module`（输出注册化），由 `tools/simdtm_dmi.cpp`
  用 fesvr 的 `dtm_t` 实现；reset vector 保持 0x10040，PC 由 fesvr 经 DMI 设置。
  驱动 `tools/driver_dtm.cpp` 走纯 DMI 装载（preload 传 `{nullptr,nullptr}`），
  入口 `flows/scripts/run_rocket_dtm_dhrystone.sh`（需 `PYC_FESVR_INC` 与
  `PYC_FESVR_LIBDIR`）。

`designs/rocket_hand/` 是从 pyCircuit 分离出来的手写实现（单周期
RV64IMA+Zicsr），保留作对照与既有 `flows/scripts/*.sh` 入口。

## 契约

- `spec.json`：本设计的生成契约——顶层名、变体（`bench` / `dtm`）、
  fir2pyc 参数、extmodule 处置清单、期望 `.fir` 指纹。`build_rocket.sh`
  按它执行，不一致必须显式失败，不得静默降级。
- 生成产物（`.fir` / `.mlir` / C++ / Verilog）**不入库**；
  只有 spec 与指纹入库。
- 本目录**禁止手写设计模块**：手写实现只存在于 `designs/rocket_hand/`。

## 入口

```bash
export PYC_COMPILER_ROOT=/path/to/pyCircuit-dev
export PYC_TOOLCHAIN_ROOT=$PYC_COMPILER_ROOT/.pycircuit_out/toolchain/install
export PYCC=$PYC_TOOLCHAIN_ROOT/bin/pycc
export PYC_OPT=$PYC_TOOLCHAIN_ROOT/bin/pyc-opt
export FIRTOOL=/path/to/firtool-1.62.0/bin/firtool

flows/scripts/build_rocket.sh --variant bench
flows/scripts/build_rocket.sh --variant dtm

# 五条 RV64 bench：C++ 与 Verilator 都由存储器 sentinel 判停
flows/scripts/run_rocket_bench_case.sh --bench median

# Dhrystone 走 dtm/DMI 路径（结果块与 mcycle/minstret 经 HTIF 收尾）
PYC_FESVR_INC=<riscv-local/include> PYC_FESVR_LIBDIR=<dir with libfesvr.a> \
  flows/scripts/run_rocket_dtm_dhrystone.sh <dhrystone.elf>
```

Verilator 侧用 `--public-flat-rw` 的层次名直接读写存储器，不加设计端口：
`TestHarness__DOT__AXI4RAM_rst_i1_mem_{1..8}__DOT__mem`（数据 RAM）与
`TestHarness__DOT__AXI4RAM_1_rst_i1_mem_{1..8}__DOT__mem`（MMIO）。

`ROCKETCHIP_DIR` 可指向已存在的 rocket-chip checkout 以跳过 clone
（默认 `third_party/rocketchip/.work/rocket-chip`）。
