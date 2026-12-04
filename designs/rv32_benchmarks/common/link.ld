OUTPUT_ARCH(riscv)
ENTRY(_start)

SECTIONS
{
  . = 0x00000000;
  .text : ALIGN(4) { *(.text.init) *(.text .text.*) }
  .rodata : ALIGN(4) { *(.rodata .rodata.*) *(.srodata*) }
  ASSERT(. <= 0x00010000, "text+rodata exceed 64 KiB")

  . = 0x00010000;
  .data : ALIGN(4) { *(.data .data.*) *(.sdata .sdata.*) }
  .bss : ALIGN(4) { *(.bss .bss.*) *(.sbss*) *(COMMON) }
  __data_end = .;
  ASSERT(__data_end <= 0x00080000, "data+bss exceed 448 KiB")

  . = 0x00080000;
  __stack_bottom = .;
  . = 0x000F0000;
  __stack_top = .;
  /DISCARD/ : { *(.comment) *(.riscv.attributes) }
}
