OUTPUT_ARCH(riscv)
ENTRY(_start)

SECTIONS
{
  /* ibex_top starts at boot_addr_i + 0x80; boot_addr_i is tied to zero. */
  . = 0x00000000;
  .boot_pad : { BYTE(0); . = . + 0x7f; }
  .text : ALIGN(4) { *(.text.init) *(.text .text.*) }
  .rodata : ALIGN(4) { *(.rodata .rodata.*) }
  .data : ALIGN(4) { *(.data .data.*) }
  .bss : ALIGN(4) { *(.bss .bss.*) *(COMMON) }
  /DISCARD/ : { *(.comment) *(.riscv.attributes) }
}
