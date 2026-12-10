#include <cstdio>
#include <cstring>
#include "SocVn__p3a6a7e77.hpp"
using pyc::gen::SocVn__p3a6a7e77;

struct Exp { unsigned reg; unsigned long long val; const char* name; };

int main(int argc, char** argv) {
    const char* img = argc > 1 ? argv[1] : "/tmp/m64/aprog.img";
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
        {7, 1ull, "sc fail rd (std: nonzero=fail)"},
        {8, 100ull, "lr.d first"},
        {9, 0ull, "sc success rd (std: 0=success)"},
        {10, 100ull, "lr.d second"},
        {11, 0ull, "sc after re-lr (0=success)"},
        {12, 200ull, "amoadd rd"},
        {13, 400ull, "amoswap rd"},
        {14, 200ull, "amoxor rd"},
        {15, 0ull, "amoor rd"},
        {16, 200ull, "amoswap(-5) rd"},
        {17, 0xFFFFFFFFFFFFFFFBull, "amomin rd (-5)"},
        {18, 0xFFFFFFFFFFFFFFFBull, "amomax rd (-5)"},
        {19, 3ull, "amominu rd"},
        {20, 3ull, "amomaxu rd"},
        {21, 3ull, "amomaxu rd again"},
        {22, 3ull, "lr.d after amos"},
        {23, 0ull, "sc.d success (0=success)"},
        {24, 1ull, "amoswap.w rd"},
        {25, 1ull, "lr.w rd"},
        {31, 88ull, "end sentinel"},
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
    // also verify final memory word via dbg dmem window: word holding CPU 0x80008000 -> raw sel 0
    unsigned long long mem0 = dut.dbg_dmem_rdata.value();
    printf("dmem word0 = 0x%016llx (exp 0x1 after amoswap.w) %s\n", mem0, mem0 == 1 ? "OK" : "FAIL");
    if (mem0 != 1) bad++;
    printf("%s\n", bad == 0 ? "=== A EXTENSION PASS ===" : "=== A EXTENSION FAIL ===");
    return bad == 0 ? 0 : 1;
}
