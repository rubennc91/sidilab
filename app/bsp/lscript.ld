ENTRY(_vector_table)
_STACK_SIZE = 0x4000; _HEAP_SIZE = 0x4000;
MEMORY { ddr : ORIGIN = 0x100000, LENGTH = 0x3FF00000 }
SECTIONS {
 .text : { KEEP(*(.vectors)) *(.boot) *(.text .text.*) *(.gnu.linkonce.t.*) } > ddr
 .init : { KEEP(*(.init)) } > ddr
 .fini : { KEEP(*(.fini)) } > ddr
 .rodata : { *(.rodata .rodata.*) } > ddr
 .ARM.extab : { *(.ARM.extab*) } > ddr
 .ARM.exidx : { __exidx_start = .; *(.ARM.exidx*) __exidx_end = .; } > ddr
 .init_array : { __preinit_array_start = .; KEEP(*(.preinit_array)) __preinit_array_end = .; __init_array_start = .; KEEP(*(.init_array*)) __init_array_end = .; __fini_array_start = .; KEEP(*(.fini_array*)) __fini_array_end = .; } > ddr
 .data : ALIGN(8) { *(.data .data.*) } > ddr
 .mmu_tbl ALIGN(16384) : { *(.mmu_tbl) } > ddr
 .sbss : ALIGN(8) { __sbss_start = .; *(.sbss*) __sbss_end = .; } > ddr
 .bss (NOLOAD) : ALIGN(8) { __bss_start = .; __bss_start__ = .; *(.bss .bss.*) *(COMMON) . = ALIGN(8); __bss_end = .; __bss_end__ = .; } > ddr
 .heap (NOLOAD) : ALIGN(16) { _heap = .; HeapBase = .; _heap_start = .; . += _HEAP_SIZE; _heap_end = .; HeapLimit = .; } > ddr
 .stack (NOLOAD) : ALIGN(16) { _stack_end = .; . += _STACK_SIZE; __stack = .; _stack = __stack;
   . += 8192; . = ALIGN(16); __irq_stack = .; . += 1024; . = ALIGN(16); __supervisor_stack = .; . += 1024; . = ALIGN(16); __abort_stack = .; . += 1024; . = ALIGN(16); __fiq_stack = .; . += 1024; . = ALIGN(16); __undef_stack = .; } > ddr
 _end = .; }
