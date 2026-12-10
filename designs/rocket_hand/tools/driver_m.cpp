#include <cstdio>
#include <cstdlib>
#include <cstring>
#include "SocVn__p3a6a7e77.hpp"
using pyc::gen::SocVn__p3a6a7e77;

struct Exp { unsigned reg; unsigned long long val; const char* name; };

int main(int argc, char** argv) {
    const char* img = argc > 1 ? argv[1] : "/tmp/m64/mprog.img";
    FILE* f = fopen(img, "rb");
    if (!f) { printf("no image %s\n", img); return 2; }
    static unsigned char bytes[65536];
    size_t n = fread(bytes, 1, 65536, f);
    fclose(f);
    printf("image %zu bytes (%zu insns)\n", n, n / 4);
    SocVn__p3a6a7e77 dut;
    dut.clk = pyc::cpp::Wire<1>(0);
    dut.rst = pyc::cpp::Wire<1>(1);
    dut.dbg_mode = pyc::cpp::Wire<1>(1);
    dut.dbg_ld_valid = pyc::cpp::Wire<1>(0);
    dut.dbg_ld_addr = pyc::cpp::Wire<16>(0);
    dut.dbg_ld_data = pyc::cpp::Wire<64>(0);
    dut.dbg_ld_strb = pyc::cpp::Wire<8>(0);
    dut.dbg_probe_addr = pyc::cpp::Wire<5>(0);
    dut.dbg_dmem_sel = pyc::cpp::Wire<4>(0);
    dut.eval();
    auto cycle = [&]() {
        dut.eval();
        dut.clk = pyc::cpp::Wire<1>(1);
        dut.tick_sample();
        dut.tick_commit();
        dut.eval();
        dut.clk = pyc::cpp::Wire<1>(0);
        dut.tick_sample();
        dut.tick_commit();
        dut.eval();
    };
    for (int i = 0; i < 4; i++) cycle();
    dut.rst = pyc::cpp::Wire<1>(0);
    dut.eval();
    cycle();
    for (size_t off = 0; off < n; off += 8) {
        unsigned long long w = 0;
        for (int i = 7; i >= 0; i--) {
            unsigned char byte = (off + (size_t)i < n) ? bytes[off + i] : 0u;
            w = (w << 8) | byte;
        }
        dut.dbg_ld_valid = pyc::cpp::Wire<1>(1);
        dut.dbg_ld_addr = pyc::cpp::Wire<16>((unsigned)(off & 0xFFFF));
        dut.dbg_ld_data = pyc::cpp::Wire<64>(w);
        dut.dbg_ld_strb = pyc::cpp::Wire<8>(0xFF);
        cycle();
    }
    dut.dbg_ld_valid = pyc::cpp::Wire<1>(0);
    cycle();
    printf("load done\n");
    dut.dbg_mode = pyc::cpp::Wire<1>(0);
    dut.eval();
    cycle();
    for (int c = 0; c < 200; c++) cycle();
    printf("final pc=0x%010llx insn=%08x (expect self-loop)\n",
           dut.dbg_commit_pc.value(), dut.dbg_commit_insn.value());
    dut.dbg_mode = pyc::cpp::Wire<1>(1);
    dut.eval();
    static const Exp exps[] = {
        {10, 0xFFFFFFFFFFFFFFEBull, "mul(7,-3)"},
        {11, 0xFFFFFFFFFFFFFFFFull, "mulh(7,-3)"},
        {12, 6ull, "mulhu(7,2^64-3)"},
        {13, 6ull, "mulhsu(7,2^64-3)"},
        {14, 0xFFFFFFFFFFFFFFFEull, "div(7,-3)"},
        {15, 1ull, "rem(7,-3)"},
        {16, 0ull, "divu(7,2^64-3)"},
        {17, 7ull, "remu(7,2^64-3)"},
        {20, 0x8000000000000000ull, "div overflow"},
        {21, 0ull, "rem overflow"},
        {22, 0xFFFFFFFFFFFFFFFFull, "div /0"},
        {23, 7ull, "rem /0"},
        {24, 0xFFFFFFFFFFFFFFFFull, "divu /0"},
        {25, 7ull, "remu /0"},
        {26, 0xFFFFFFFFFFFFFFEBull, "mulw(7,-3)"},
        {27, 0xFFFFFFFFFFFFFFFEull, "divw(7,-3)"},
        {28, 1ull, "remw(7,-3)"},
        {29, 0x24924924ull, "divuw((2^32-3)/7)"},
        {30, 1ull, "remuw"},
        {31, 77ull, "end sentinel"},
    };
    int bad = 0;
    for (const Exp& e : exps) {
        dut.dbg_probe_addr = pyc::cpp::Wire<5>(e.reg);
        dut.eval();
        unsigned long long got = dut.dbg_probe_val.value();
        bool ok = got == e.val;
        if (!ok) bad++;
        printf("x%-2u %-18s = 0x%016llx %s (exp 0x%016llx)\n", e.reg, e.name, got,
               ok ? "OK" : "FAIL", e.val);
    }
    printf("%s\n", bad == 0 ? "=== M EXTENSION PASS ===" : "=== M EXTENSION FAIL ===");
    return bad == 0 ? 0 : 1;
}
