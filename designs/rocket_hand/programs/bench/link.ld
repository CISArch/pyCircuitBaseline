OUTPUT_ARCH(riscv)
ENTRY(_start)
SECTIONS {
 . = 0x80000000;
 .text : { *(.text.init) *(.text*) }
 ASSERT(. <= 0x80007D00, "bench text exceeds 0x7D00 budget")
 .halt_fail 0x80007E00 : { *(.halt_fail) }
 .halt_ok 0x80007F00 : { *(.halt_ok) }
 . = 0x80008000;
 .data : { *(.rodata*) *(.sdata*) *(.data*) }
 .bss : { *(.sbss*) *(.bss*) *(COMMON) }
 ASSERT(. <= 0x8000EE00, "bench data+bss exceeds 0x6E00 budget")
 __stack_top = 0x8000FE00;
}
