-- axi_ad1: periferico AXI4-Lite. Lee los dos canales del Pmod AD1.
-- La parte AXI ya esta hecha (plantilla de Vivado). Tu trabajo esta en el controlador que se instancia abajo.
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity axi_ad1 is
  port (
    -- Conector Pmod AD1
    ad1_cs   : out std_logic;
    ad1_d0   : in  std_logic;
    ad1_d1   : in  std_logic;
    ad1_sclk : out std_logic;
    -- Interrupcion hacia la PS
    irq      : out std_logic;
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

architecture rtl of axi_ad1 is
  signal axi_awready, axi_wready, axi_bvalid, axi_arready, axi_rvalid, aw_en : std_logic;
  signal axi_awaddr, axi_araddr : std_logic_vector(3 downto 0);
  signal axi_rdata, reg_lectura : std_logic_vector(31 downto 0);
  signal escribe : std_logic;
  -- 0x0 CTRL     bit 0: muestreo en marcha, bit 1: habilita la interrupcion
  -- 0x4 PERIODO  ciclos de reloj entre muestras (500 = 100 kS/s a 50 MHz)
  -- 0x8 DATOS    canal 1 en 27..16, canal 0 en 11..0
  -- 0xC ESTADO   bit 0: dato nuevo; escribir cualquier valor lo borra
  signal ctrl, periodo : std_logic_vector(31 downto 0);
  signal cuenta        : unsigned(31 downto 0);
  signal inicio, fin, nuevo : std_logic;
  signal dato0, dato1, reg0, reg1 : std_logic_vector(11 downto 0);
begin

  ---------------------------------------------------------------- Controlador
  controlador : entity work.ad1_ctrl
    port map (
      clk => s_axi_aclk, rst_n => s_axi_aresetn,
      inicio => inicio, fin => fin, dato0 => dato0, dato1 => dato1,
      cs => ad1_cs, sclk => ad1_sclk, d0 => ad1_d0, d1 => ad1_d1);

  ------------------------------------------------- Registros de este modulo
  registros : process (s_axi_aclk)
  begin
    if rising_edge(s_axi_aclk) then
      if s_axi_aresetn = '0' then
        ctrl <= (others => '0'); periodo <= std_logic_vector(to_unsigned(500, 32));
        cuenta <= (others => '0'); inicio <= '0'; nuevo <= '0';
        reg0 <= (others => '0'); reg1 <= (others => '0');
      else
        inicio <= '0';
        if ctrl(0) = '0' then
          cuenta <= (others => '0');
        elsif cuenta + 1 >= unsigned(periodo) then
          cuenta <= (others => '0'); inicio <= '1';
        else
          cuenta <= cuenta + 1;
        end if;
        if escribe = '1' then
          case axi_awaddr(3 downto 2) is
            when "00" => ctrl    <= s_axi_wdata;
            when "01" => periodo <= s_axi_wdata;
            when "11" => nuevo   <= '0';
            when others => null;
          end case;
        end if;
        if fin = '1' then
          reg0 <= dato0; reg1 <= dato1; nuevo <= '1';
        end if;
      end if;
    end if;
  end process;

  with axi_araddr(3 downto 2) select reg_lectura <=
    ctrl                            when "00",
    periodo                         when "01",
    "0000" & reg1 & "0000" & reg0   when "10",
    (0 => nuevo, others => '0')     when "11",
    (others => '0') when others;

  irq <= nuevo and ctrl(1);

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
