/* Renode rechaza los tipos de disparo 0b01 (nivel) y 0b11 (flanco) que usa la Zynq en los SPI del GIC.
   Se enlaza con --wrap para traducirlos a 0b00 y 0b10 sin tocar ni el C del alumno ni el BSP. */
#include "xscugic.h"
void __real_XScuGic_SetPriorityTriggerType(XScuGic *g, u32 id, u8 pri, u8 trg);
void __wrap_XScuGic_SetPriorityTriggerType(XScuGic *g, u32 id, u8 pri, u8 trg) { __real_XScuGic_SetPriorityTriggerType(g, id, pri, trg & 0x2); }
