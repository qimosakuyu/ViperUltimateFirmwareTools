SECTIONS {
  . = 0x00041080;
  .text : {
    *(.text.overlay)
    *(.text.replay)
    *(.text*)
    *(.rodata*)
  }
  /DISCARD/ : { *(.ARM.*) *(.comment) *(.note*) }
}
