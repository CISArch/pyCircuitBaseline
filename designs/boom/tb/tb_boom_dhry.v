// tb_boom_dhry.v — BOOM Dhrystone testbench for the pyc-generated model.
// Preloads a 64-bit-word image into the 8-lane AXI4RAM, releases reset after 20
// cycles, halts on PC stability and prints VERDICT with the halt PC and tohost.
`timescale 1ns/1ps
module tb_Boom;
    reg clk = 0, reset = 1;
    wire [63:0] iomem_araddr;
    wire        iomem_arvalid;
    integer tick = 0, max_tick, stable_need;
    integer nwords = 0, i, ar_cnt = 0, stable_cnt = 0;
    reg [1023:0] imem_file;
    reg [63:0] prog [0:8191];
    reg [39:0] stable_pc = 0;
    integer commits = 0, idle = 0;

    wire [39:0] pc = dut.ldut.tile_prci_domain.element_reset_domain.boom_tile.core.rob.iocommit_uops_0__debug_pc;
    wire cm = dut.ldut.tile_prci_domain.element_reset_domain.boom_tile.core.rob.iocommit_valids_0_;
    wire ghead = dut.ldut.tile_prci_domain.element_reset_domain.boom_tile.core.rob.pyc_reg_15475;
    wire ftq = dut.ldut.tile_prci_domain.element_reset_domain.boom_tile.core.rob.iocommit_uops_0__ftq_idx;

    BoomTrimHarness dut (
        .clock(clk), .reset(reset),
        .pyc_clk(clk), .pyc_rst(reset),
        .iomem_araddr(iomem_araddr), .iomem_arvalid(iomem_arvalid)
    );

    always #5 clk = ~clk;
    initial begin repeat (20) @(posedge clk); #1; reset = 0; end

    task apply_preload;
        begin
            for (i = 0; i < nwords; i = i + 1) begin
                dut.mem.srams.AXI4RAM_mem_1.mem[i] = prog[i][7:0];
                dut.mem.srams.AXI4RAM_mem_2.mem[i] = prog[i][15:8];
                dut.mem.srams.AXI4RAM_mem_3.mem[i] = prog[i][23:16];
                dut.mem.srams.AXI4RAM_mem_4.mem[i] = prog[i][31:24];
                dut.mem.srams.AXI4RAM_mem_5.mem[i] = prog[i][39:32];
                dut.mem.srams.AXI4RAM_mem_6.mem[i] = prog[i][47:40];
                dut.mem.srams.AXI4RAM_mem_7.mem[i] = prog[i][55:48];
                dut.mem.srams.AXI4RAM_mem_8.mem[i] = prog[i][63:56];
            end
        end
    endtask

    initial begin
        if (!$value$plusargs("imem=%s", imem_file)) begin
            $display("ERROR: +imem=<hex> required"); $finish;
        end
        if (!$value$plusargs("cycles=%d", max_tick)) max_tick = 500000;
        if (!$value$plusargs("stable=%d", stable_need)) stable_need = 64;
        $readmemh(imem_file, prog);
        while (prog[nwords] !== 64'hx && nwords < 8191) nwords = nwords + 1;
        apply_preload;
    end

    initial begin
        #50; apply_preload;
    end

    initial begin
        #1;
        forever begin
            @(posedge clk); #1;
            tick = tick + 1;
            if (iomem_arvalid) ar_cnt = ar_cnt + 1;
            if (cm) begin
                if (pc == stable_pc) stable_cnt = stable_cnt + 1;
                else begin stable_pc = pc; stable_cnt = 0; end
                commits = commits + 1;
            end
            if (commits > 0 && stable_cnt >= stable_need) begin
                $display("VERDICT done=1 tick=%0d stable_pc=%h ar=%0d commits=%0d head=%0d ftq=%0d",
                         tick, stable_pc, ar_cnt, commits, ghead, ftq);
                $finish;
            end
            if (tick >= max_tick) begin
                $display("VERDICT done=0 tick=%0d stable_pc=%h ar=%0d commits=%0d head=%0d ftq=%0d", tick, stable_pc, ar_cnt, commits, ghead, ftq);
                $finish;
            end
        end
    end
endmodule

