/*
 * The test payload is linked at the payload's virt_base: the bootloader
 * copies it to phys_base + 16 KiB and enters it with the MMU off, so only
 * PC-relative references may be used.
 */
ENTRY(_start)

SECTIONS
{
    . = DEFINED(VIRT_BASE) ? VIRT_BASE : 0xfffffff006000000;

    .text : ALIGN(16) {
        KEEP(*(.text.boot))
        *(.text .text.*)
    }
    .rodata : ALIGN(16) {
        *(.rodata .rodata.*)
    }
    .data : ALIGN(16) {
        *(.data .data.*)
    }
    .bss (NOLOAD) : ALIGN(16) {
        __bss_start = .;
        *(.bss .bss.*)
        *(COMMON)
        . = ALIGN(16);
        __bss_end = .;
    }

    /DISCARD/ : {
        *(.comment)
        *(.note*)
        *(.eh_frame*)
    }
}
