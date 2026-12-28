// Minimal DPI stub for the rocket-chip SimDTM: keeps the debug transport idle.
#include "svdpi.h"

extern "C" int debug_tick(svBit *debug_req_valid, svBit debug_req_ready,
                          int *debug_req_bits_addr, int *debug_req_bits_op,
                          int *debug_req_bits_data, svBit debug_resp_valid,
                          svBit *debug_resp_ready, int debug_resp_bits_resp,
                          int debug_resp_bits_data) {
  (void)debug_req_ready; (void)debug_resp_valid; (void)debug_resp_bits_resp;
  (void)debug_resp_bits_data;
  *debug_req_valid = 0;
  *debug_req_bits_addr = 0;
  *debug_req_bits_op = 0;
  *debug_req_bits_data = 0;
  *debug_resp_ready = 0;
  return 0;
}
