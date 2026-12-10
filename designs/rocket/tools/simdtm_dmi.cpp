// SimDTM ext_module implementation backed by fesvr's dtm_t (pure DMI load).
#include "SimDTM.hpp"

#include <fesvr/dtm.h>

#include <cstdint>

namespace {

int g_argc = 0;
char **g_argv = nullptr;
SimDTMPreload g_preload = {};
dtm_t *g_dtm = nullptr;
unsigned long long g_done_cycle = 0;
long g_cycle = 0;

// Values driven after the next rising edge.
bool l_valid = false, l_ready = false;
unsigned l_addr = 0, l_op = 0, l_data = 0, l_exit = 0;

}  // namespace

void simdtm_start(int argc, char **argv, SimDTMPreload preload) {
  g_argc = argc;
  g_argv = argv;
  g_preload = preload;
}

int simdtm_exit_code() { return g_dtm && g_dtm->done() ? g_dtm->exit_code() : -1; }

unsigned long long simdtm_done_cycle() { return g_done_cycle; }

void SimDTM::tick_commit() {
  const bool high = clk.toBool();
  const bool rising = high && !last_clk;
  const bool falling = !high && last_clk;
  last_clk = high;
  if (rising) {
    debug_req_valid = pyc::cpp::Wire<1>(l_valid);
    debug_req_bits_addr = pyc::cpp::Wire<7>(l_addr);
    debug_req_bits_op = pyc::cpp::Wire<2>(l_op);
    debug_req_bits_data = pyc::cpp::Wire<32>(l_data);
    debug_resp_ready = pyc::cpp::Wire<1>(l_ready);
    exit = pyc::cpp::Wire<32>(l_exit);
    return;
  }
  if (!falling) return;
  ++g_cycle;
  if (reset.toBool()) return;
  if (!g_dtm) g_dtm = new dtm_t(g_argc, g_argv);
  dtm_t::resp rb;
  rb.resp = debug_resp_bits_resp.value();
  rb.data = debug_resp_bits_data.value();
  g_dtm->tick(debug_req_ready.toBool(), debug_resp_valid.toBool(), rb);
  if (!g_done_cycle && g_dtm->done()) g_done_cycle = (unsigned long long)g_cycle;
  const dtm_t::req r = g_dtm->req_bits();
  l_valid = g_dtm->req_valid();
  l_addr = r.addr;
  l_op = r.op;
  l_data = r.data;
  l_ready = g_dtm->resp_ready();
  l_exit = g_dtm->done() ? (g_dtm->exit_code() << 1 | 1) : 0;
}
