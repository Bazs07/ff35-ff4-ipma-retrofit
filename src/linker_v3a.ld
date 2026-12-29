/* V3A (N1BT-14F397-AY) unified Mk3.5 firmware.
 * Code lives in the pure 40 00 flash cave, state in the collision-free 4 KB RAM hole. */
MEMORY
{
  ROM (rx)  : ORIGIN = 0x00180000, LENGTH = 0x0010FF00
  RAM (rw)  : ORIGIN = 0xFEBEE000, LENGTH = 0x1000
}
/* verified stock symbols (v850-elf C symbols carry a leading underscore) */
_stock_can_rx_common = 0x000596CE;
_stock_can_rx_ind    = 0x000597F4;
_stock_can_tx_hw     = 0x00058F62;
_stock_get_psw       = 0x00057870;
ENTRY(_rx_gate_c)
SECTIONS
{
  .text : { KEEP(*(.text.rx_gate_c)) KEEP(*(.text.tx_gate_c)) KEEP(*(.text.lca_v3a_step)) *(.text*) *(.rodata*) . = ALIGN(4); KEEP(*(.align_read)) . = ALIGN(4); } > ROM
  .gate_state (NOLOAD) : { *(.gate_state) } > RAM
  /DISCARD/ : { *(.data*) *(.bss*) *(.comment) *(.eh_frame*) }
}
