#include "xparameters.h"
#include "xil_printf.h"
#include "xil_io.h"
#include "xil_exception.h"
#include "xscugic.h"

/* Las direcciones y la interrupcion salen de tu diagrama (ver xparameters.h) */
#define AD1 XPAR_AXI_AD1_0_S_AXI_BASEADDR
#define DA2 XPAR_AXI_DA2_0_S_AXI_BASEADDR

static XScuGic gic;
static volatile u32 muestras;

/* Se ejecuta cada vez que axi_ad1 tiene un dato nuevo */
static void isr_ad1(void *ref)
{
    /* COMPLETA: lee el canal 0 en AD1 + 0x8 y escribelo en el DAC (DA2 + 0x0).
       Canal A en los bits 11..0 y canal B en los bits 27..16. */

    Xil_Out32(AD1 + 0xC, 1);              /* borra la interrupcion */
    muestras++;
}

static void configura_interrupcion(void)
{
    XScuGic_Config *cfg = XScuGic_LookupConfig(XPAR_SCUGIC_SINGLE_DEVICE_ID);
    XScuGic_CfgInitialize(&gic, cfg, cfg->CpuBaseAddress);
    Xil_ExceptionInit();
    Xil_ExceptionRegisterHandler(XIL_EXCEPTION_ID_INT,
        (Xil_ExceptionHandler)XScuGic_InterruptHandler, &gic);
    XScuGic_SetPriorityTriggerType(&gic, XPAR_FABRIC_AXI_AD1_0_IRQ_INTR, 0xA0, 0x1);
    XScuGic_Connect(&gic, XPAR_FABRIC_AXI_AD1_0_IRQ_INTR, isr_ad1, NULL);
    XScuGic_Enable(&gic, XPAR_FABRIC_AXI_AD1_0_IRQ_INTR);
    Xil_ExceptionEnable();
}

int main(void)
{
    xil_printf("Practica AD1 y DA2\r\n");
    configura_interrupcion();
    Xil_Out32(AD1 + 0x4, 500);            /* 500 ciclos a 50 MHz: 100 kS/s */
    Xil_Out32(AD1 + 0x0, 3);              /* muestreo e interrupcion en marcha */

    while (muestras < 100) ;
    xil_printf("100 muestras. Ultimo dato: 0x%08x\r\n", Xil_In32(AD1 + 0x8));
    while (1) ;
}
