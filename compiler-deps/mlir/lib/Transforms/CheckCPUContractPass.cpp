#include "pyc/Transforms/Passes.h"

#include "pyc/Dialect/PYC/PYCTypes.h"

#include "mlir/Dialect/Func/IR/FuncOps.h"
#include "mlir/IR/BuiltinAttributes.h"
#include "mlir/IR/BuiltinOps.h"
#include "mlir/IR/BuiltinTypes.h"
#include "mlir/Pass/Pass.h"
#include "llvm/ADT/ArrayRef.h"
#include "llvm/ADT/STLExtras.h"
#include "llvm/ADT/StringMap.h"
#include "llvm/Support/JSON.h"
#include "llvm/Support/raw_ostream.h"

#include <cstdint>
#include <memory>
#include <string>

using namespace mlir;

namespace pyc {
namespace {

enum class CPUTypeKind { Clock, Reset, Integer };

struct CPUPortSpec {
  const char *name;
  CPUTypeKind kind;
  unsigned width;
};

enum class CPUConfigKind { IbexSmall, IbexMaxperf, CV32E40P };

struct CPUBaselineSpec {
  const char *baseline;
  const char *isa;
  const char *microarch;
  const char *instrProtocol;
  const char *dataProtocol;
  CPUConfigKind configKind;
};

static constexpr CPUBaselineSpec kBaselineSpecs[] = {
    {"ibex-small", "rv32imc_zicsr", "2stage-inorder-single-issue",
     "ibex-simple-v1", "ibex-simple-v1", CPUConfigKind::IbexSmall},
    {"ibex-maxperf", "rv32imc_zicsr", "3stage-inorder-single-issue",
     "ibex-simple-v1", "ibex-simple-v1", CPUConfigKind::IbexMaxperf},
    {"cv32e40p", "rv32imc_zicsr", "4stage-inorder-single-issue", "obi-v1",
     "obi-v1", CPUConfigKind::CV32E40P},
};

static constexpr CPUPortSpec kRequiredInputs[] = {
    {"clk", CPUTypeKind::Clock, 0},
    {"rst", CPUTypeKind::Reset, 0},
    {"boot_addr_i", CPUTypeKind::Integer, 32},
    {"fetch_enable_i", CPUTypeKind::Integer, 1},
    {"instr_gnt_i", CPUTypeKind::Integer, 1},
    {"instr_rvalid_i", CPUTypeKind::Integer, 1},
    {"instr_rdata_i", CPUTypeKind::Integer, 32},
    {"instr_err_i", CPUTypeKind::Integer, 1},
    {"data_gnt_i", CPUTypeKind::Integer, 1},
    {"data_rvalid_i", CPUTypeKind::Integer, 1},
    {"data_rdata_i", CPUTypeKind::Integer, 32},
    {"data_err_i", CPUTypeKind::Integer, 1},
    {"irq_software_i", CPUTypeKind::Integer, 1},
    {"irq_timer_i", CPUTypeKind::Integer, 1},
    {"irq_external_i", CPUTypeKind::Integer, 1},
};

static constexpr CPUPortSpec kRequiredResults[] = {
    {"instr_req_o", CPUTypeKind::Integer, 1},
    {"instr_addr_o", CPUTypeKind::Integer, 32},
    {"data_req_o", CPUTypeKind::Integer, 1},
    {"data_we_o", CPUTypeKind::Integer, 1},
    {"data_be_o", CPUTypeKind::Integer, 4},
    {"data_addr_o", CPUTypeKind::Integer, 32},
    {"data_wdata_o", CPUTypeKind::Integer, 32},
    {"commit_valid", CPUTypeKind::Integer, 1},
    {"commit_order", CPUTypeKind::Integer, 64},
    {"commit_pc", CPUTypeKind::Integer, 32},
    {"commit_insn", CPUTypeKind::Integer, 32},
    {"commit_len", CPUTypeKind::Integer, 3},
    {"commit_next_pc", CPUTypeKind::Integer, 32},
    {"wb_valid", CPUTypeKind::Integer, 1},
    {"wb_rd", CPUTypeKind::Integer, 5},
    {"wb_data", CPUTypeKind::Integer, 32},
    {"mem_valid", CPUTypeKind::Integer, 1},
    {"mem_is_store", CPUTypeKind::Integer, 1},
    {"mem_addr", CPUTypeKind::Integer, 32},
    {"mem_wdata", CPUTypeKind::Integer, 32},
    {"mem_rdata", CPUTypeKind::Integer, 32},
    {"mem_size", CPUTypeKind::Integer, 3},
    {"mem_rmask", CPUTypeKind::Integer, 4},
    {"mem_wmask", CPUTypeKind::Integer, 4},
    {"trap_valid", CPUTypeKind::Integer, 1},
    {"trap_cause", CPUTypeKind::Integer, 32},
    {"cycle_count", CPUTypeKind::Integer, 64},
};

static bool matchesType(Type type, const CPUPortSpec &spec) {
  switch (spec.kind) {
  case CPUTypeKind::Clock:
    return isa<pyc::ClockType>(type);
  case CPUTypeKind::Reset:
    return isa<pyc::ResetType>(type);
  case CPUTypeKind::Integer:
    if (auto integer = dyn_cast<IntegerType>(type))
      return integer.getWidth() == spec.width;
    return false;
  }
  return false;
}

static std::string expectedType(const CPUPortSpec &spec) {
  std::string value;
  llvm::raw_string_ostream os(value);
  switch (spec.kind) {
  case CPUTypeKind::Clock:
    os << "!pyc.clock";
    break;
  case CPUTypeKind::Reset:
    os << "!pyc.reset";
    break;
  case CPUTypeKind::Integer:
    os << "i" << spec.width;
    break;
  }
  return value;
}

class CheckCPUContractPass : public PassWrapper<CheckCPUContractPass, OperationPass<ModuleOp>> {
public:
  MLIR_DEFINE_EXPLICIT_INTERNAL_INLINE_TYPE_ID(CheckCPUContractPass)

  StringRef getArgument() const override { return "pyc-check-cpu-contract"; }
  StringRef getDescription() const override {
    return "Verify opt-in CPU baseline metadata, memory buses, and XFER retire bundle";
  }

  void runOnOperation() override {
    bool ok = true;

    getOperation().walk([&](func::FuncOp func) {
      auto contract = func->getAttrOfType<StringAttr>("pyc.cpu.contract");
      if (!contract)
        return;

      if (contract.getValue() != "PYC-CPU-BASELINE-V1") {
        func.emitError() << "[PYC800] unsupported `pyc.cpu.contract`: `" << contract.getValue()
                         << "` (expected `PYC-CPU-BASELINE-V1`)";
        ok = false;
        return;
      }

      auto requireString = [&](StringRef name) -> StringAttr {
        auto attr = func->getAttrOfType<StringAttr>(name);
        if (!attr || attr.getValue().empty()) {
          func.emitError() << "[PYC801] missing or empty required CPU string attr `" << name << "`";
          ok = false;
          return {};
        }
        return attr;
      };

      auto requireExactString = [&](StringRef name, StringRef expected) -> StringAttr {
        auto attr = requireString(name);
        if (attr && attr.getValue() != expected) {
          func.emitError() << "[PYC802] invalid CPU attr `" << name << "`: got `" << attr.getValue()
                           << "`, expected `" << expected << "`";
          ok = false;
        }
        return attr;
      };

      auto baselineAttr = requireString("pyc.cpu.baseline");
      const CPUBaselineSpec *baselineSpec = nullptr;
      if (baselineAttr) {
        for (const auto &candidate : kBaselineSpecs) {
          if (baselineAttr.getValue() == candidate.baseline) {
            baselineSpec = &candidate;
            break;
          }
        }
        if (!baselineSpec) {
          func.emitError() << "[PYC805] unsupported CPU baseline profile `"
                           << baselineAttr.getValue()
                           << "` (expected ibex-small, ibex-maxperf, or cv32e40p)";
          ok = false;
        }
      }

      if (baselineSpec) {
        (void)requireExactString("pyc.cpu.isa", baselineSpec->isa);
        (void)requireExactString("pyc.cpu.microarch", baselineSpec->microarch);
      } else {
        (void)requireString("pyc.cpu.isa");
        (void)requireString("pyc.cpu.microarch");
      }
      (void)requireExactString("pyc.cpu.commit_schema", "LC-COMMIT-BUNDLE-V2");
      (void)requireExactString("pyc.cpu.commit_observation", "xfer");
      if (baselineSpec) {
        (void)requireExactString("pyc.cpu.instr_protocol", baselineSpec->instrProtocol);
        (void)requireExactString("pyc.cpu.data_protocol", baselineSpec->dataProtocol);
      } else {
        (void)requireString("pyc.cpu.instr_protocol");
        (void)requireString("pyc.cpu.data_protocol");
      }

      auto configAttr = requireString("pyc.cpu.config");
      if (configAttr) {
        auto parsed = llvm::json::parse(configAttr.getValue());
        if (!parsed) {
          func.emitError() << "[PYC806] `pyc.cpu.config` is not valid JSON";
          ok = false;
        } else if (auto *obj = parsed->getAsObject()) {
          auto requireBool = [&](StringRef field, bool expected) {
            auto value = obj->getBoolean(field);
            if (!value.has_value() || *value != expected) {
              func.emitError() << "[PYC807] CPU config field `" << field << "` must be "
                               << (expected ? "true" : "false");
              ok = false;
            }
          };
          auto requireSymbol = [&](StringRef field, StringRef expected) {
            auto value = obj->getString(field);
            if (!value.has_value() || *value != expected) {
              func.emitError() << "[PYC807] CPU config field `" << field << "` must be `" << expected
                               << "`";
              ok = false;
            }
          };

          if (baselineSpec) {
            switch (baselineSpec->configKind) {
            case CPUConfigKind::IbexSmall:
            case CPUConfigKind::IbexMaxperf:
              requireBool("branch_predictor", false);
              requireBool("branch_target_alu",
                          baselineSpec->configKind == CPUConfigKind::IbexMaxperf);
              requireBool("debug_trigger", false);
              requireBool("icache", false);
              requireBool("pmp", false);
              requireBool("rv32e", false);
              requireSymbol("rv32m",
                            baselineSpec->configKind == CPUConfigKind::IbexMaxperf
                                ? "single-cycle"
                                : "fast");
              requireSymbol("rv32zc",
                            baselineSpec->configKind == CPUConfigKind::IbexMaxperf
                                ? "zca_zcb_zcmp"
                                : "zca");
              requireBool("secure", false);
              requireBool("writeback_stage",
                          baselineSpec->configKind == CPUConfigKind::IbexMaxperf);
              break;
            case CPUConfigKind::CV32E40P:
              requireBool("corev_pulp", false);
              requireBool("fpu", false);
              requireBool("pmp", false);
              requireBool("pulp_cluster", false);
              requireBool("rv32c", true);
              requireSymbol("rv32m", "single-cycle-mul");
              requireBool("zfinx", false);
              break;
            }
          }
        } else {
          func.emitError() << "[PYC806] `pyc.cpu.config` must encode a JSON object";
          ok = false;
        }
      }

      auto argNames = func->getAttrOfType<ArrayAttr>("arg_names");
      auto resultNames = func->getAttrOfType<ArrayAttr>("result_names");
      if (!argNames || !resultNames || argNames.size() != func.getNumArguments() ||
          resultNames.size() != func.getNumResults()) {
        // The frontend-contract pass owns the detailed diagnostic. Do not
        // dereference malformed name arrays here.
        return;
      }

      llvm::StringMap<Type> inputs;
      llvm::StringMap<Type> results;
      for (auto [index, rawName] : llvm::enumerate(argNames)) {
        if (auto name = dyn_cast<StringAttr>(rawName))
          inputs.try_emplace(name.getValue(), func.getArgumentTypes()[index]);
      }
      for (auto [index, rawName] : llvm::enumerate(resultNames)) {
        if (auto name = dyn_cast<StringAttr>(rawName))
          results.try_emplace(name.getValue(), func.getResultTypes()[index]);
      }

      auto checkPorts = [&](ArrayRef<CPUPortSpec> specs, llvm::StringMap<Type> &ports, StringRef direction) {
        for (const CPUPortSpec &spec : specs) {
          auto found = ports.find(spec.name);
          if (found == ports.end()) {
            func.emitError() << "[PYC803] missing required CPU " << direction << " port `" << spec.name << "`";
            ok = false;
            continue;
          }
          if (!matchesType(found->second, spec)) {
            auto diag = func.emitError();
            diag << "[PYC808] CPU " << direction << " port `" << spec.name << "` has type " << found->second
                 << ", expected " << expectedType(spec);
            ok = false;
          }
        }
      };

      checkPorts(kRequiredInputs, inputs, "input");
      checkPorts(kRequiredResults, results, "result");
    });

    if (!ok)
      signalPassFailure();
  }
};

} // namespace

std::unique_ptr<::mlir::Pass> createCheckCPUContractPass() {
  return std::make_unique<CheckCPUContractPass>();
}

static PassRegistration<CheckCPUContractPass> pass;

} // namespace pyc
