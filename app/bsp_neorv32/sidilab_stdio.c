/* SiDiLab: printf, puts y getchar de picolibc por la UART0 del NEORV32 (NEORV32 trae neorv32_newlib.c para newlib;
 * con picolibc se enlaza esto en su lugar). Si el programa no ha configurado la UART0, se configura a 115200 baudios. */
#include <stdio.h>
#include <neorv32.h>

static void sidilab_uart(void) {
  if ((NEORV32_UART0->CTRL & (1 << UART_CTRL_TX_EN)) == 0)
    neorv32_uart0_setup(115200, 0, 0);
}

static int sidilab_put(char c, FILE *f) {
  (void)f;
  sidilab_uart();
  if (c == '\n')
    neorv32_uart0_putc('\r');
  neorv32_uart0_putc(c);
  return (unsigned char)c;
}

static int sidilab_get(FILE *f) {
  (void)f;
  sidilab_uart();
  return (unsigned char)neorv32_uart0_getc();
}

static FILE sidilab_stdio = FDEV_SETUP_STREAM(sidilab_put, sidilab_get, NULL, _FDEV_SETUP_RW);
FILE *const stdin = &sidilab_stdio;
FILE *const stdout = &sidilab_stdio;
FILE *const stderr = &sidilab_stdio;
