-- axi_da2: periferico AXI4-Lite. Escribe en los dos canales del Pmod DA2.
-- La parte AXI ya esta hecha (plantilla de Vivado). Tu trabajo esta en el controlador que se instancia abajo.
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity axi_da2 is
  port (
    -- Conector Pmod DA2
    da2_sync : out std_logic;
    da2_dina : out std_logic;
    da2_dinb : out std_logic;
    da2_sclk : out std_logic;
    -- Bus AXI4-Lite
    s_axi_aclk    : in  std_logic;
    s_axi_aresetn : in  std_logic;
    s_axi_awaddr  : in  std_logic_vector(3 downto 0);
    s_axi_awvalid : in  std_logic;
    s_axi_awready : out std_logic;
    s_axi_wdata   : in  std_logic_vector(31 downto 0);
    s_axi_wstrb   : in  std_logic_vector(3 downto 0);
    s_axi_wvalid  : in  std_logic;
    s_axi_wready  : out std_logic;
    s_axi_bresp   : out std_logic_vector(1 downto 0);
    s_axi_bvalid  : out std_logic;
    s_axi_bready  : in  std_logic;
    s_axi_araddr  : in  std_logic_vector(3 downto 0);
    s_axi_arvalid : in  std_logic;
    s_axi_arready : out std_logic;
    s_axi_rdata   : out std_logic_vector(31 downto 0);
    s_axi_rresp   : out std_logic_vector(1 downto 0);
    s_axi_rvalid  : out std_logic;
    s_axi_rready  : in  std_logic
  );
end entity;

architecture rtl of axi_da2 is
  signal axi_awready, axi_wready, axi_bvalid, axi_arready, axi_rvalid, aw_en : std_logic;
  signal axi_awaddr, axi_araddr : std_logic_vector(3 downto 0);
  signal axi_rdata, reg_lectura : std_logic_vector(31 downto 0);
  signal escribe : std_logic;
  -- 0x0 DATOS   canal B en 27..16, canal A en 11..0; escribir lanza la transferencia
  -- 0x4 ESTADO  bit 0: ocupado
  signal datos : std_logic_vector(31 downto 0);
  signal inicio, fin, ocupado : std_logic;
begin

  ---------------------------------------------------------------- Controlador
  controlador : entity work.da2_ctrl
    port map (
      clk => s_axi_aclk, rst_n => s_axi_aresetn,
      inicio => inicio, fin => fin,
      dato_a => datos(11 downto 0), dato_b => datos(27 downto 16),
      sync => da2_sync, sclk => da2_sclk, dina => da2_dina, dinb => da2_dinb);

  ------------------------------------------------- Registros de este modulo
  registros : process (s_axi_aclk)
  begin
    if rising_edge(s_axi_aclk) then
      if s_axi_aresetn = '0' then
        datos <= (others => '0'); inicio <= '0'; ocupado <= '0';
      else
        inicio <= '0';
        if fin = '1' then ocupado <= '0'; end if;
        if escribe = '1' then
          case axi_awaddr(3 downto 2) is
            when "00" => datos <= s_axi_wdata; inicio <= '1'; ocupado <= '1';
            when others => null;
          end case;
        end if;
      end if;
    end if;
  end process;

  with axi_araddr(3 downto 2) select reg_lectura <=
    datos                           when "00",
    (0 => ocupado, others => '0')   when "01",
    (others => '0') when others;

  ------------------------------------------ AXI4-Lite (plantilla de Vivado)
  s_axi_awready <= axi_awready;
  s_axi_wready  <= axi_wready;
  s_axi_bresp   <= "00";
  s_axi_bvalid  <= axi_bvalid;
  s_axi_arready <= axi_arready;
  s_axi_rdata   <= axi_rdata;
  s_axi_rresp   <= "00";
  s_axi_rvalid  <= axi_rvalid;
  escribe <= axi_wready and s_axi_wvalid and axi_awready and s_axi_awvalid;

  escritura : process (s_axi_aclk)
  begin
    if rising_edge(s_axi_aclk) then
      if s_axi_aresetn = '0' then
        axi_awready <= '0'; axi_wready <= '0'; axi_bvalid <= '0'; aw_en <= '1';
        axi_awaddr  <= (others => '0');
      else
        if axi_awready = '0' and s_axi_awvalid = '1' and s_axi_wvalid = '1' and aw_en = '1' then
          axi_awready <= '1'; aw_en <= '0'; axi_awaddr <= s_axi_awaddr;
        elsif s_axi_bready = '1' and axi_bvalid = '1' then
          aw_en <= '1'; axi_awready <= '0';
        else
          axi_awready <= '0';
        end if;
        if axi_wready = '0' and s_axi_wvalid = '1' and s_axi_awvalid = '1' and aw_en = '1' then
          axi_wready <= '1';
        else
          axi_wready <= '0';
        end if;
        if escribe = '1' and axi_bvalid = '0' then
          axi_bvalid <= '1';
        elsif s_axi_bready = '1' and axi_bvalid = '1' then
          axi_bvalid <= '0';
        end if;
      end if;
    end if;
  end process;

  lectura : process (s_axi_aclk)
  begin
    if rising_edge(s_axi_aclk) then
      if s_axi_aresetn = '0' then
        axi_arready <= '0'; axi_rvalid <= '0';
        axi_araddr  <= (others => '0'); axi_rdata <= (others => '0');
      else
        if axi_arready = '0' and s_axi_arvalid = '1' then
          axi_arready <= '1'; axi_araddr <= s_axi_araddr;
        else
          axi_arready <= '0';
        end if;
        if axi_arready = '1' and s_axi_arvalid = '1' and axi_rvalid = '0' then
          axi_rvalid <= '1'; axi_rdata <= reg_lectura;
        elsif axi_rvalid = '1' and s_axi_rready = '1' then
          axi_rvalid <= '0';
        end if;
      end if;
    end if;
  end process;

end architecture;
