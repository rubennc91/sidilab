## Pines de la Zybo Z7-10. Cada linea une un puerto de tu diseno con un pin de la FPGA.
## Si enchufas un Pmod en otro conector, cambia aqui sus pines.

## Pmod AD1 en JC, fila superior (pines 1 a 4)
set_property -dict { PACKAGE_PIN V15  IOSTANDARD LVCMOS33 } [get_ports { ad1_cs }];
set_property -dict { PACKAGE_PIN W15  IOSTANDARD LVCMOS33 } [get_ports { ad1_d0 }];
set_property -dict { PACKAGE_PIN T11  IOSTANDARD LVCMOS33 } [get_ports { ad1_d1 }];
set_property -dict { PACKAGE_PIN T10  IOSTANDARD LVCMOS33 } [get_ports { ad1_sclk }];

## Pmod DA2 en JD, fila superior (pines 1 a 4)
set_property -dict { PACKAGE_PIN T14  IOSTANDARD LVCMOS33 } [get_ports { da2_sync }];
set_property -dict { PACKAGE_PIN T15  IOSTANDARD LVCMOS33 } [get_ports { da2_dina }];
set_property -dict { PACKAGE_PIN P14  IOSTANDARD LVCMOS33 } [get_ports { da2_dinb }];
set_property -dict { PACKAGE_PIN R14  IOSTANDARD LVCMOS33 } [get_ports { da2_sclk }];

## Interruptores, botones y LEDs: quita el # si usas axi_leds
#set_property -dict { PACKAGE_PIN G15  IOSTANDARD LVCMOS33 } [get_ports { sw[0] }];
#set_property -dict { PACKAGE_PIN P15  IOSTANDARD LVCMOS33 } [get_ports { sw[1] }];
#set_property -dict { PACKAGE_PIN W13  IOSTANDARD LVCMOS33 } [get_ports { sw[2] }];
#set_property -dict { PACKAGE_PIN T16  IOSTANDARD LVCMOS33 } [get_ports { sw[3] }];
#set_property -dict { PACKAGE_PIN K18  IOSTANDARD LVCMOS33 } [get_ports { btn[0] }];
#set_property -dict { PACKAGE_PIN P16  IOSTANDARD LVCMOS33 } [get_ports { btn[1] }];
#set_property -dict { PACKAGE_PIN K19  IOSTANDARD LVCMOS33 } [get_ports { btn[2] }];
#set_property -dict { PACKAGE_PIN Y16  IOSTANDARD LVCMOS33 } [get_ports { btn[3] }];
#set_property -dict { PACKAGE_PIN M14  IOSTANDARD LVCMOS33 } [get_ports { led[0] }];
#set_property -dict { PACKAGE_PIN M15  IOSTANDARD LVCMOS33 } [get_ports { led[1] }];
#set_property -dict { PACKAGE_PIN G14  IOSTANDARD LVCMOS33 } [get_ports { led[2] }];
#set_property -dict { PACKAGE_PIN D18  IOSTANDARD LVCMOS33 } [get_ports { led[3] }];

## LED RGB LD6 (rojo, verde, azul): V16, F17, M17

## Conectores Pmod:       pin 1  pin 2  pin 3  pin 4 | pin 7  pin 8  pin 9  pin 10
## JA (analogico, XADC)    N15    L14    K16    K14  | N16    L15    J16    J14 
## JC                      V15    W15    T11    T10  | W14    Y14    T12    U12 
## JD                      T14    T15    P14    R14  | U14    U15    V17    V18 
## JE                      V12    W16    J15    H15  | V13    U17    T17    Y17 
## JF esta unido a la PS (MIO): no se puede usar desde la PL
