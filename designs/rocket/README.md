# designs/rocket — fir2pyc 生成入口（占位）

本目录**不是手写设计**。自本阶段起，rocketchip 的 pyCircuit 设计由
[`fir2pyc`](../../third_party/fir2pyc) 从
[`third_party/rocketchip`](../../third_party/rocketchip) 生成：

```
third_party/rocketchip  (Chisel → FIRRTL 3.3.0 生成入口, git submodule)
        │  make fir
        ▼
TestHarness.fir   sha256 b5b2d03f…（见 spec.json）
        │  python3 -m src.fir2pyc.cli emit --top TestHarness
        ▼
pyc textual MLIR → pycc → C++ / Verilog
```

**当前状态（P2，结构改造）**：本目录只有 `README.md` 与 `spec.json`，
**不含任何实现**。真正的生成器（`build_rocket.sh`、bench 变体、firtool 参数落地）
属于 **P3**，届时才接入 fir2pyc。

**本期构建仍走 `designs/rocket_hand/`**——那是从 pyCircuit 分离出来的手写
实现（单周期 RV64IMA+Zicsr），`flows/scripts/*.sh` 全部指向它，
`make check` / `run_soc_vn_case.sh` 等入口行为不变。

## 契约

- `spec.json`：本设计的生成契约——顶层名、变体（`bench` / `dtm`）、
  fir2pyc 参数、extmodule 处置清单、期望 `.fir` 指纹。P3 的生成脚本按它执行，
  不一致必须显式失败，不得静默降级。
- 生成产物（`.fir` / `.mlir` / C++ / Verilog）**不入库**；
  只有 spec 与指纹入库。
- 本目录**禁止手写设计模块**：手写实现只存在于 `designs/rocket_hand/`。

## 不要做的事

- 不要在本目录添加 `__init__.py` 或任何 `*.py` 设计模块——P3 生成时按需写入，
  当前留空是有意的（`import rocket` 不解析到旧实现）。
- 不要把 `flows/scripts/*.sh` 的路径提前改成 `designs/rocket`。
