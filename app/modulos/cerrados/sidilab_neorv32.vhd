-- sidilab_neorv32: el procesador RISC-V NEORV32 (https://github.com/stnolting/neorv32, licencia BSD-3-Clause,
-- Copyright (c) NEORV32 contributors, Copyright (c) Stephan Nolting) con la configuración fija del bloque
-- «Procesador RISC-V (NEORV32)» de SiDiLab. Los alumnos no ven este fichero: el servidor lo añade al compilar.
--   rv32imc + Zicsr + Zifencei + Zicntr, arranca del programa de la IMEM (BOOT_MODE_SELECT 2)
--   IMEM 32 KB en 0x00000000, DMEM 16 KB en 0x80000000
--   CLINT (mtime), UART0, 16 GPIO y el bus externo XBUS (Wishbone) para los periféricos del alumno
library ieee;
use ieee.std_logic_1164.all;
library neorv32;
use neorv32.neorv32_package.all;

entity sidilab_neorv32 is
  generic (FRECUENCIA : natural := 100_000_000);
  port (
    clk        : in  std_logic;
    rstn       : in  std_logic;
    gpio_o     : out std_logic_vector(15 downto 0);
    gpio_i     : in  std_logic_vector(15 downto 0);
    uart0_txd  : out std_logic;
    uart0_rxd  : in  std_logic;
    xbus_adr   : out std_logic_vector(31 downto 0);
    xbus_dat_o : out std_logic_vector(31 downto 0);
    xbus_dat_i : in  std_logic_vector(31 downto 0);
    xbus_we    : out std_logic;
    xbus_sel   : out std_logic_vector(3 downto 0);
    xbus_stb   : out std_logic;
    xbus_cyc   : out std_logic;
    xbus_ack   : in  std_logic;
    xbus_err   : in  std_logic
  );
end entity;

architecture rtl of sidilab_neorv32 is
  signal go : std_ulogic_vector(31 downto 0);
  signal gi : std_ulogic_vector(31 downto 0);
  signal adr, dato_o : std_ulogic_vector(31 downto 0);
  signal sel : std_ulogic_vector(3 downto 0);
  signal we, stb, cyc, txd : std_ulogic;
begin
  gi <= x"0000" & std_ulogic_vector(gpio_i);
  cpu : neorv32_top
    generic map (
      CLOCK_FREQUENCY  => FRECUENCIA,
      BOOT_MODE_SELECT => 2,
      RISCV_ISA_C      => true,
      RISCV_ISA_M      => true,
      RISCV_ISA_Zicntr => true,
      IMEM_EN          => true,
      IMEM_SIZE        => 32 * 1024,
      DMEM_EN          => true,
      DMEM_SIZE        => 16 * 1024,
      IO_CLINT_EN      => true,
      IO_UART0_EN      => true,
      IO_GPIO_NUM      => 16,
      XBUS_EN          => true,
      XBUS_TIMEOUT     => 255)
    port map (
      clk_i       => clk,
      rstn_i      => rstn,
      gpio_o      => go,
      gpio_i      => gi,
      uart0_txd_o => txd,
      uart0_rxd_i => uart0_rxd,
      xbus_adr_o  => adr,
      xbus_dat_o  => dato_o,
      xbus_we_o   => we,
      xbus_sel_o  => sel,
      xbus_stb_o  => stb,
      xbus_cyc_o  => cyc,
      xbus_dat_i  => std_ulogic_vector(xbus_dat_i),
      xbus_ack_i  => xbus_ack,
      xbus_err_i  => xbus_err);
  gpio_o     <= std_logic_vector(go(15 downto 0));
  uart0_txd  <= txd;
  xbus_adr   <= std_logic_vector(adr);
  xbus_dat_o <= std_logic_vector(dato_o);
  xbus_we    <= we;
  xbus_sel   <= std_logic_vector(sel);
  xbus_stb   <= stb;
  xbus_cyc   <= cyc;
end architecture;
