// 裁剪版 MediumBOOM elaboration 配置。
//
// 目标：保留完整 MediumBOOM tile（WithNMediumBooms：fetchWidth=4、2 发射、
// TAGE-L BPD、FPU、64 项 ROB、80/64 物理寄存器、4 路 I$/D$），系统外围只留
// 取指与访存需要的部分：
//   - 无 MMIO / Slave AXI 端口、无外部中断（WithNExtTopInterrupts(0)）
//   - 无 BootROM / MaskROM / Debug
//   - 单一 implicit clock/reset：TestHarness 将 io_clocks 全接同一时钟
//   - 仅保留内存 AXI4 端口（BOOM 取指/访存的唯一通道）
//
// 这份配置决定 spec.json 记录的设计（FIRRTL 的 sha256）；改动任何一项都会得到
// 另一个设计，需要重新生成并重新验证。fir2pyc 与 pycc 不要求这些裁剪：Rocket
// 基准用未裁剪的 DefaultConfig 外围走同一条流程。
//
// tile 边界用 WithCoherentBusTopology（与 rocket-chip DefaultConfig 一致，
// 单核无 L2 时只含权限管理包装，不生成 InclusiveCache）。
package boomtrim

import org.chipsalliance.cde.config.Config

import freechips.rocketchip.subsystem.{HasTilesExternalResetVectorKey, InSubsystem, WithNExtTopInterrupts, WithNoMMIOPort, WithNoSlavePort}
import freechips.rocketchip.devices.debug.DebugModuleKey
import freechips.rocketchip.devices.tilelink.BootROMLocated
import freechips.rocketchip.system.BaseConfig

class MediumBoomTrimConfig extends Config(
  new boom.v4.common.WithNMediumBooms(1) ++
    new freechips.rocketchip.subsystem.WithCoherentBusTopology ++
    new WithNoMMIOPort ++
    new WithNoSlavePort ++
    new WithNExtTopInterrupts(0) ++
    // 裁掉默认 BootROM（BaseSubsystemConfig 默认挂 ./bootrom/bootrom.img）。
    // BootROM 是 tile reset vector 的唯一驱动源；裁掉后把 reset vector 改为
    // 顶层输入端口（每 tile 一个 UInt 输入），由仿真 TB 驱动。
    // 同时裁掉默认 Debug 模块（harness 不驱动它的 DMI/JTAG 端口）。
    new Config((site, here, up) => {
      case BootROMLocated(InSubsystem) => Nil
      case HasTilesExternalResetVectorKey => true
      case DebugModuleKey => None
    }) ++
    new BaseConfig
)
