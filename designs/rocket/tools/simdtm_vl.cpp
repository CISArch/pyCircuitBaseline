// Verilator DPI shim for rocket-chip SimDTM.v: fesvr dtm_t drives the debug
// module over DMI, the same path as the C++ driver's SimDTM ext module.
#include <fesvr/dtm.h>

#include <svdpi.h>

#include <cstdint>
#include <cstdlib>
#include <string>

namespace {

dtm_t *g_dtm = nullptr;
std::string g_elf;
char *g_argv[3];

void make_dtm() {
  const char *elf = std::getenv("SIMDTM_ELF");
  g_elf = elf ? elf : "";
  g_argv[0] = (char *)"simdtm";
  g_argv[1] = const_cast<char *>(g_elf.c_str());
  g_argv[2] = nullptr;
  g_dtm = new dtm_t(2, g_argv);
}

}  // namespace

extern "C" int debug_tick(
    svBit *debug_req_valid, svBit debug_req_ready,
    int *debug_req_bits_addr, int *debug_req_bits_op, int *debug_req_bits_data,
    svBit debug_resp_valid, svBit *debug_resp_ready,
    int debug_resp_bits_resp, int debug_resp_bits_data) {
  if (!g_dtm) make_dtm();
  dtm_t::resp resp_bits;
  resp_bits.resp = (uint32_t)debug_resp_bits_resp;
  resp_bits.data = (uint32_t)debug_resp_bits_data;
  g_dtm->tick(debug_req_ready != 0, debug_resp_valid != 0, resp_bits);
  *debug_resp_ready = (svBit)(g_dtm->resp_ready() ? 1 : 0);
  *debug_req_valid = (svBit)(g_dtm->req_valid() ? 1 : 0);
  *debug_req_bits_addr = (int)g_dtm->req_bits().addr;
  *debug_req_bits_op = (int)g_dtm->req_bits().op;
  *debug_req_bits_data = (int)g_dtm->req_bits().data;
  return g_dtm->done() ? (int)((g_dtm->exit_code() << 1) | 1) : 0;
}

extern "C" int simdtm_done(void) {
  return (g_dtm && g_dtm->done()) ? 1 : 0;
}

extern "C" int simdtm_exit_code(void) {
  return (g_dtm && g_dtm->done()) ? (int)g_dtm->exit_code() : -1;
}
