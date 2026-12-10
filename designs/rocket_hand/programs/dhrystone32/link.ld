OUTPUT_ARCH(riscv)
ENTRY(_start)

SECTIONS
{
  . = 0x00000000;
  .text : ALIGN(4) { *(.text.init) *(.text .text.*) }
  .rodata : ALIGN(4) { *(.rodata .rodata.*) }
  . = 0x00004000;
  .data : ALIGN(4) { *(.data .data.*) *(.sdata .sdata.*) }
  .bss : ALIGN(4) { *(.bss .bss.*) *(.sbss*) *(COMMON) }
  . = 0x00010000;
  . = ALIGN(16);
  __stack_bottom = .;
  . = 0x000F0000;
  __stack_top = .;
  /DISCARD/ : { *(.comment) *(.riscv.attributes) }
}
