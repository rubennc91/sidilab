#include "xparameters.h"
#include "xuartps_hw.h"
void outbyte(char c){ XUartPs_SendByte(STDOUT_BASEADDRESS, c); }
char inbyte(void){ return XUartPs_RecvByte(STDIN_BASEADDRESS); }
