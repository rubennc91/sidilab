/* Programa del procesador RISC-V NEORV32 (C bare-metal, como en Vitis pero con la biblioteca de NEORV32).
 *   neorv32.h:  GPIO (16 salidas gpio_o y 16 entradas gpio_i), UART0, temporizador (CLINT)...
 *   stdio.h:    printf, puts y getchar van por la UART0 (el terminal del banco, 115200 baudios)
 *   xbus.h:     direcciones de tus periféricos Wishbone, como las pones en el diagrama (XBUS)
 */
#include <stdio.h>
#include <stdint.h>
#include <neorv32.h>
#include "xbus.h"

int main(void) {
  neorv32_uart0_setup(115200, 0, 0);
  printf("Hola desde el NEORV32\n");
  while (1) {
    uint32_t sw = neorv32_gpio_port_get();   /* las entradas gpio_i */
    neorv32_gpio_port_set(sw);               /* a las salidas gpio_o */
  }
}
