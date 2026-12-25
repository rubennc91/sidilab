-- Controlador serie del Pmod AD1 (dos AD7476A). COMPLETA LA ARQUITECTURA.
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity ad1_ctrl is
  generic (SEMIPERIODO : positive := 2);          -- ciclos de clk por semiperiodo de sclk
  port (
    clk, rst_n   : in  std_logic;                 -- 50 MHz, reset sincrono a nivel bajo
    inicio       : in  std_logic;                 -- pulso de un ciclo: empieza una conversion
    fin          : out std_logic;                 -- pulso de un ciclo: dato0 y dato1 son validos
    dato0, dato1 : out std_logic_vector(11 downto 0);
    cs, sclk     : out std_logic;
    d0, d1       : in  std_logic
  );
end entity;

architecture rtl of ad1_ctrl is
  -- Declara aqui tus senales y los estados de la maquina
begin

  -- Protocolo:
  --  1. En reposo, cs y sclk a '1'.
  --  2. Al llegar inicio, baja cs. El ADC muestrea en ese instante.
  --  3. Genera 16 pulsos de sclk. El ADC cambia d0 y d1 en cada flanco de bajada;
  --     captura cada bit justo en el flanco de bajada, antes de que cambie.
  --  4. Llegan 4 ceros y despues 12 bits, el mas significativo primero.
  --  5. Sube cs y activa fin durante un ciclo.

  -- Valores de reposo: sustituyelos por tu diseno
  cs    <= '1';
  sclk  <= '1';
  fin   <= '0';
  dato0 <= (others => '0');
  dato1 <= (others => '0');

end architecture;
