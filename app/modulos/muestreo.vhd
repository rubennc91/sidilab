-- Temporizador de muestreo del Pmod AD1. COMPLETA LA ARQUITECTURA.
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity muestreo is
  port (
    clk, rst_n : in  std_logic;                     -- 50 MHz, reset sincrono a nivel bajo
    en         : in  std_logic;                     -- '1': muestreo en marcha (bit 0 de CTRL)
    periodo    : in  std_logic_vector(31 downto 0); -- ciclos de clk entre muestras (registro PERIODO)
    inicio     : out std_logic                      -- pulso de un ciclo cada periodo ciclos
  );
end entity;

architecture rtl of muestreo is
  -- Declara aqui tu contador
begin

  -- Funcionamiento:
  --  1. Con en = '0', el contador esta a cero e inicio a '0'.
  --  2. Con en = '1', cuenta ciclos de clk. Cuando lleva periodo ciclos, vuelve a cero
  --     y activa inicio durante un ciclo: fs = f(clk) / periodo.
  --  3. inicio es una salida registrada (sale de un proceso sincrono).

  -- Valor de reposo: sustituyelo por tu diseno
  inicio <= '0';

end architecture;
