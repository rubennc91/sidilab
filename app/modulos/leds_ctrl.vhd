-- Logica de los LEDs, interruptores y botones. COMPLETA LA ARQUITECTURA.
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity leds_ctrl is
  port (
    clk, rst_n : in  std_logic;
    salida     : in  std_logic_vector(31 downto 0);  -- lo que escribe el programa en 0x0
    entrada    : out std_logic_vector(31 downto 0);  -- lo que lee el programa en 0x4
    sw, btn    : in  std_logic_vector(3 downto 0);
    led        : out std_logic_vector(3 downto 0)
  );
end entity;

architecture rtl of leds_ctrl is
begin

  -- Lleva interruptores y botones a entrada y decide que muestran los LEDs.
  led     <= (others => '0');
  entrada <= (others => '0');

end architecture;
