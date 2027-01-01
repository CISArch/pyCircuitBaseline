package boomtrim

import org.chipsalliance.cde.config.Config

import boom.v4.common.WithNMediumBooms
import freechips.rocketchip.subsystem.WithCoherentBusTopology
import freechips.rocketchip.system.BaseConfig

// A MediumBOOM tile in the upstream default system, elaborated by the upstream
// TestHarness like the Rocket baseline.
class MediumBoomConfig extends Config(
  new WithNMediumBooms(1) ++ new WithCoherentBusTopology ++ new BaseConfig
)
