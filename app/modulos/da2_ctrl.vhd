-- Controlador serie del Pmod DA2 (dos DAC121S101). COMPLETA LA ARQUITECTURA.
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity da2_ctrl is
  generic (SEMIPERIODO : positive := 2);            -- ciclos de clk por semiperiodo de sclk
  port (
    clk, rst_n     : in  std_logic;                 -- 50 MHz, reset sincrono a nivel bajo
    inicio         : in  std_logic;                 -- pulso de un ciclo: envia dato_a y dato_b
    fin            : out std_logic;                 -- pulso de un ciclo: transferencia terminada
    dato_a, dato_b : in  std_logic_vector(11 downto 0);
    sync, sclk     : out std_logic;
    dina, dinb     : out std_logic
  );
end entity;

architecture rtl of da2_ctrl is
  -- Declara aqui tus senales y los estados de la maquina
begin

  -- Protocolo:
  --  1. En reposo, sync y sclk a '1'.
  --  2. Al llegar inicio, baja sync y prepara la trama de 16 bits:
  --     "00" (sin uso) & "00" (funcionamiento normal) & dato de 12 bits, el mas significativo primero.
  --  3. El DAC lee dina y dinb en cada flanco de bajada de sclk: cambia el dato en el de subida.
  --  4. La salida se actualiza en el flanco de bajada numero 16. Si sync sube antes, la trama se pierde.
  --  5. Sube sync y activa fin durante un ciclo.

  -- Valores de reposo: sustituyelos por tu diseno
  sync <= '1';
  sclk <= '1';
  fin  <= '0';
  dina <= '0';
  dinb <= '0';

end architecture;
