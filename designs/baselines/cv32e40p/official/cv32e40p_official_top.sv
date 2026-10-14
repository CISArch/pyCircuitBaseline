// Observation wrapper for unmodified OpenHW CV32E40P v1.8.3 RTL.
//
// The upstream performance-counter event is explicitly documented as the
// retired-instruction pulse.  Registering that event together with ID-stage
// PC/instruction creates a Verilator-friendly retirement stream without
// editing or forking the frozen official sources.  EBREAK is added as a
// validity-gated terminal trap because upstream intentionally excludes it
// from minstret.
module cv32e40p_official_top (
    input  logic        clk_i,
    input  logic        rst_ni,
    input  logic [31:0] boot_addr_i,
    input  logic        fetch_enable_i,
    output logic        instr_req_o,
    input  logic        instr_gnt_i,
    input  logic        instr_rvalid_i,
    output logic [31:0] instr_addr_o,
    input  logic [31:0] instr_rdata_i,
    output logic        data_req_o,
    input  logic        data_gnt_i,
    input  logic        data_rvalid_i,
    output logic        data_we_o,
    output logic [3:0]  data_be_o,
    output logic [31:0] data_addr_o,
    output logic [31:0] data_wdata_o,
    input  logic [31:0] data_rdata_i,
    output logic        commit_valid_o,
    output logic [63:0] commit_order_o,
    output logic [31:0] commit_pc_o,
    output logic [31:0] commit_insn_o,
    output logic [2:0]  commit_len_o,
    output logic        trap_valid_o,
    output logic [31:0] trap_cause_o,
    output logic [63:0] cycle_count_o
);
  logic        irq_ack;
  logic [4:0]  irq_id;
  logic        debug_havereset;
  logic        debug_running;
  logic        debug_halted;
  logic        core_sleep;

  cv32e40p_top #(
      .COREV_PULP(0),
      .COREV_CLUSTER(0),
      .FPU(0),
      .FPU_ADDMUL_LAT(0),
      .FPU_OTHERS_LAT(0),
      .ZFINX(0),
      .NUM_MHPMCOUNTERS(1)
  ) dut (
      .clk_i(clk_i),
      .rst_ni(rst_ni),
      .pulp_clock_en_i(1'b1),
      .scan_cg_en_i(1'b0),
      .boot_addr_i(boot_addr_i),
      .mtvec_addr_i(32'h0000_0100),
      .dm_halt_addr_i(32'h0000_0200),
      .hart_id_i(32'b0),
      .dm_exception_addr_i(32'h0000_0204),
      .instr_req_o(instr_req_o),
      .instr_gnt_i(instr_gnt_i),
      .instr_rvalid_i(instr_rvalid_i),
      .instr_addr_o(instr_addr_o),
      .instr_rdata_i(instr_rdata_i),
      .data_req_o(data_req_o),
      .data_gnt_i(data_gnt_i),
      .data_rvalid_i(data_rvalid_i),
      .data_we_o(data_we_o),
      .data_be_o(data_be_o),
      .data_addr_o(data_addr_o),
      .data_wdata_o(data_wdata_o),
      .data_rdata_i(data_rdata_i),
      .irq_i(32'b0),
      .irq_ack_o(irq_ack),
      .irq_id_o(irq_id),
      .debug_req_i(1'b0),
      .debug_havereset_o(debug_havereset),
      .debug_running_o(debug_running),
      .debug_halted_o(debug_halted),
      .fetch_enable_i(fetch_enable_i),
      .core_sleep_o(core_sleep)
  );

  wire retire_regular = dut.core_i.id_stage_i.minstret;
  wire retire_ebreak = dut.core_i.id_stage_i.id_valid_o &&
                       dut.core_i.id_stage_i.is_decoding_o &&
                       dut.core_i.id_stage_i.ebrk_insn_dec;
  wire retire_illegal = dut.core_i.id_stage_i.id_valid_o &&
                        dut.core_i.id_stage_i.is_decoding_o &&
                        dut.core_i.id_stage_i.illegal_insn_dec;
  wire retire_event = retire_regular || retire_ebreak || retire_illegal;

  always_ff @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      commit_valid_o <= 1'b0;
      commit_order_o <= 64'b0;
      commit_pc_o <= 32'b0;
      commit_insn_o <= 32'b0;
      commit_len_o <= 3'b0;
      trap_valid_o <= 1'b0;
      trap_cause_o <= 32'b0;
      cycle_count_o <= 64'b0;
    end else begin
      commit_valid_o <= retire_event;
      trap_valid_o <= retire_ebreak || retire_illegal;
      cycle_count_o <= cycle_count_o + 64'd1;
      if (retire_event) begin
        commit_order_o <= commit_order_o + 64'd1;
        commit_pc_o <= dut.core_i.pc_id;
        commit_insn_o <= dut.core_i.instr_rdata_id;
        commit_len_o <= dut.core_i.is_compressed_id ? 3'd2 : 3'd4;
        trap_cause_o <= retire_ebreak ? 32'd3 : (retire_illegal ? 32'd2 : 32'd0);
      end
    end
  end
endmodule
