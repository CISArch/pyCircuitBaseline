OUTPUT_ARCH( "riscv" )
ENTRY(_start)

SECTIONS
{
  . = 0x80000000;
  .text.init : { *(.text.init) }
  . = 0x80002000;
  .text : { *(.text) }
  . = 0x80008000;
  .tohost : { *(.tohost) }
  . = 0x80009000;
  .data : { *(.data) *(.rodata*) }
  . = 0x8000A000;
  .bss : { *(.bss) *(.sbss*) *(COMMON) }
  _end = .;
}
