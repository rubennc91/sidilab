-- axi_gpio: GPIO cerrado de ZyboLab (los alumnos no ven este fichero). Mismo mapa de registros que el AXI GPIO
-- de Xilinx configurado con dos canales: canal 1 de 8 salidas y canal 2 de 8 entradas, con interrupción.
--   0x000 GPIO_DATA   canal 1 (salidas): se escribe y se lee lo escrito
--   0x004 GPIO_TRI    canal 1: siempre 0 (todas salidas); las escrituras se ignoran
--   0x008 GPIO2_DATA  canal 2 (entradas): valor de las entradas, sincronizado con dos biestables
--   0x00C GPIO2_TRI   canal 2: siempre 0xFF (todas entradas)
--   0x11C GIER        bit 31: habilita la salida de interrupción
--   0x120 IP ISR      bit 1: alguna entrada del canal 2 ha cambiado; escribir 1 lo invierte (lo borra)
--   0x128 IP IER      bit 1: habilita la interrupción del canal 2 (el bit 0, canal 1, no hace nada: son salidas)
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity axi_gpio is
  port (
    gpio_o : out std_logic_vector(7 downto 0);
    gpio_i : in  std_logic_vector(7 downto 0);
    irq    : out std_logic;
    s_axi_aclk    : in  std_logic;
    s_axi_aresetn : in  std_logic;
    s_axi_awaddr  : in  std_logic_vector(8 downto 0);
    s_axi_awvalid : in  std_logic;
    s_axi_awready : out std_logic;
    s_axi_wdata   : in  std_logic_vector(31 downto 0);
    s_axi_wstrb   : in  std_logic_vector(3 downto 0);
    s_axi_wvalid  : in  std_logic;
    s_axi_wready  : out std_logic;
    s_axi_bresp   : out std_logic_vector(1 downto 0);
    s_axi_bvalid  : out std_logic;
    s_axi_bready  : in  std_logic;
    s_axi_araddr  : in  std_logic_vector(8 downto 0);
    s_axi_arvalid : in  std_logic;
    s_axi_arready : out std_logic;
    s_axi_rdata   : out std_logic_vector(31 downto 0);
    s_axi_rresp   : out std_logic_vector(1 downto 0);
    s_axi_rvalid  : out std_logic;
    s_axi_rready  : in  std_logic
  );
end entity;

architecture rtl of axi_gpio is
  signal axi_awready, axi_wready, axi_bvalid, axi_arready, axi_rvalid, aw_en : std_logic;
  signal axi_awaddr, axi_araddr : std_logic_vector(8 downto 0);
  signal axi_rdata, reg_lectura : std_logic_vector(31 downto 0);
  signal escribe : std_logic;
  signal dato1 : std_logic_vector(7 downto 0);
  signal s1, s2, ant : std_logic_vector(7 downto 0);
  signal gier : std_logic;
  signal ier, isr : std_logic_vector(1 downto 0);
begin
  gpio_o <= dato1;
  irq <= gier and ((isr(1) and ier(1)) or (isr(0) and ier(0)));

  registros : process (s_axi_aclk)
    variable cambia : std_logic;
  begin
    if rising_edge(s_axi_aclk) then
      if s_axi_aresetn = '0' then
        dato1 <= (others => '0'); s1 <= (others => '0'); s2 <= (others => '0'); ant <= (others => '0');
        gier <= '0'; ier <= "00"; isr <= "00";
      else
        s1 <= gpio_i; s2 <= s1; ant <= s2;
        cambia := '0';
        if s2 /= ant then cambia := '1'; end if;
        if escribe = '1' then
          case axi_awaddr is
            when "000000000" => dato1 <= s_axi_wdata(7 downto 0);
            when "100011100" => gier <= s_axi_wdata(31);
            when "100101000" => ier <= s_axi_wdata(1 downto 0);
            when others => null;
          end case;
        end if;
        if escribe = '1' and axi_awaddr = "100100000" then
          isr(0) <= isr(0) xor s_axi_wdata(0);
          isr(1) <= (isr(1) xor s_axi_wdata(1)) or cambia;
        elsif cambia = '1' then
          isr(1) <= '1';
        end if;
      end if;
    end if;
  end process;

  with axi_araddr select reg_lectura <=
    x"000000" & dato1 when "000000000",
    x"00000000"       when "000000100",
    x"000000" & s2    when "000001000",
    x"000000FF"       when "000001100",
    gier & "000" & x"0000000" when "100011100",
    x"0000000" & "00" & isr when "100100000",
    x"0000000" & "00" & ier when "100101000",
    (others => '0') when others;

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
