/* Linker script for Viper Ultimate (007B/007A, nRF52840 + S140) Tail-Flash XIP Wired Late-Read Engine */
MEMORY
{
    TAIL_FLASH (rx) : ORIGIN = 0x00042000, LENGTH = 0x00001000
}

SECTIONS
{
    .text 0x00042000 : {
        KEEP(*(.text.entry))
        *(.text*)
        *(.rodata*)
        . = ALIGN(4);
    } > TAIL_FLASH

    /DISCARD/ : {
        *(.ARM.exidx*)
        *(.ARM.attributes*)
        *(.comment*)
    }
}
