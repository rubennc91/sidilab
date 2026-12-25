/* init_platform y cleanup_platform, como en la plantilla «Hello World» de Vitis.
   Va en la biblioteca del BSP: si el alumno sube su propio platform.c, se usa el suyo. */
#include "xil_cache.h"
#include "platform.h"

void init_platform()
{
    /* La UART ya la deja configurada ZyboLab (en la placa lo hace ps7_init). */
    Xil_ICacheEnable();
    Xil_DCacheEnable();
}

void cleanup_platform()
{
    Xil_DCacheDisable();
    Xil_ICacheDisable();
}
