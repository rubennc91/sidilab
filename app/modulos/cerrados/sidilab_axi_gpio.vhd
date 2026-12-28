-- sidilab_axi_gpio: sustituto de SiDiLab del AXI GPIO v2.0 de Xilinx, configurable como en Vivado. Lo usan los
-- proyectos importados de Vivado: cada axi_gpio del block design pasa a ser un envoltorio generado (con los puertos
-- y genéricos de esa instancia) que instancia esta entidad. Los alumnos no ven este fichero.
--   0x000 GPIO_DATA   canal 1: se leen las entradas (bits con TRI a 1) y lo escrito (bits con TRI a 0)
--   0x004 GPIO_TRI    canal 1: 1 = entrada, 0 = salida (fijo si el canal es solo de entradas o solo de salidas)
--   0x008 GPIO2_DATA  canal 2, igual (si DOBLE)
--   0x00C GPIO2_TRI   canal 2
--   0x11C GIER        bit 31: habilita la salida de interrupción
--   0x120 IP ISR      bit 0 / bit 1: alguna entrada del canal 1 / 2 ha cambiado; escribir 1 lo invierte (lo borra)
--   0x128 IP IER      bit 0 / bit 1: habilita la interrupción del canal 1 / 2
-- MODO: 0 = entradas y salidas según GPIO_TRI, 1 = solo entradas, 2 = solo salidas (C_ALL_INPUTS y C_ALL_OUTPUTS).
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity sidilab_axi_gpio is
  generic (
    ANCHO1 : integer := 32;
    MODO1  : integer := 0;
    DOUT1  : std_logic_vector(31 downto 0) := (others => '0');
    TRI1   : std_logic_vector(31 downto 0) := (others => '1');
    DOBLE  : boolean := false;
    ANCHO2 : integer := 32;
    MODO2  : integer := 0;
    DOUT2  : std_logic_vector(31 downto 0) := (others => '0');
    TRI2   : std_logic_vector(31 downto 0) := (others => '1');
    CON_IRQ : boolean := false
  );
  port (
    gpio_i1 : in  std_logic_vector(31 downto 0);
    gpio_o1 : out std_logic_vector(31 downto 0);
    gpio_t1 : out std_logic_vector(31 downto 0);
    gpio_i2 : in  std_logic_vector(31 downto 0);
    gpio_o2 : out std_logic_vector(31 downto 0);
    gpio_t2 : out std_logic_vector(31 downto 0);
    irq     : out std_logic;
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

architecture rtl of sidilab_axi_gpio is
  -- bits que existen en cada canal
  function mascara(ancho : integer) return std_logic_vector is
    variable m : std_logic_vector(31 downto 0) := (others => '0');
  begin
    for k in 0 to 31 loop
      if k < ancho then m(k) := '1'; end if;
    end loop;
    return m;
  end function;
  -- valor de GPIO_TRI al arrancar: todo entradas, todo salidas o el C_TRI_DEFAULT
  function tri_inicial(modo : integer; tri : std_logic_vector) return std_logic_vector is
  begin
    if modo = 1 then return x"FFFFFFFF"; elsif modo = 2 then return x"00000000"; else return tri; end if;
  end function;

  constant M1 : std_logic_vector(31 downto 0) := mascara(ANCHO1);
  constant M2 : std_logic_vector(31 downto 0) := mascara(ANCHO2);
  signal axi_awready, axi_wready, axi_bvalid, axi_arready, axi_rvalid, aw_en : std_logic;
  signal axi_awaddr, axi_araddr : std_logic_vector(8 downto 0);
  signal axi_rdata, reg_lectura : std_logic_vector(31 downto 0);
  signal escribe : std_logic;
  signal dato1, dato2, tri1r, tri2r : std_logic_vector(31 downto 0);
  signal a1, b1, c1, a2, b2, c2 : std_logic_vector(31 downto 0);   -- dos biestables de sincronización y el valor anterior
  signal gier : std_logic;
  signal ier, isr : std_logic_vector(1 downto 0);
  signal lee1, lee2 : std_logic_vector(31 downto 0);
begin
  gpio_o1 <= dato1 and M1;
  gpio_t1 <= tri1r or not M1;
  gpio_o2 <= dato2 and M2;
  gpio_t2 <= tri2r or not M2;
  irq <= gier and ((isr(1) and ier(1)) or (isr(0) and ier(0))) when CON_IRQ else '0';
  lee1 <= ((b1 and tri1r) or (dato1 and not tri1r)) and M1;
  lee2 <= ((b2 and tri2r) or (dato2 and not tri2r)) and M2 when DOBLE else (others => '0');

  registros : process (s_axi_aclk)
    variable cambia1, cambia2 : std_logic;
  begin
    if rising_edge(s_axi_aclk) then
      if s_axi_aresetn = '0' then
        dato1 <= DOUT1; dato2 <= DOUT2;
        tri1r <= tri_inicial(MODO1, TRI1); tri2r <= tri_inicial(MODO2, TRI2);
        a1 <= (others => '0'); b1 <= (others => '0'); c1 <= (others => '0');
        a2 <= (others => '0'); b2 <= (others => '0'); c2 <= (others => '0');
        gier <= '0'; ier <= "00"; isr <= "00";
      else
        a1 <= gpio_i1 and M1; b1 <= a1; c1 <= b1;
        a2 <= gpio_i2 and M2; b2 <= a2; c2 <= b2;
        cambia1 := '0'; cambia2 := '0';
        if b1 /= c1 and MODO1 /= 2 then cambia1 := '1'; end if;
        if b2 /= c2 and MODO2 /= 2 and DOBLE then cambia2 := '1'; end if;
        if escribe = '1' then
          case axi_awaddr is
            when "000000000" => dato1 <= s_axi_wdata;
            when "000000100" => if MODO1 = 0 then tri1r <= s_axi_wdata; end if;
            when "000001000" => if DOBLE then dato2 <= s_axi_wdata; end if;
            when "000001100" => if DOBLE and MODO2 = 0 then tri2r <= s_axi_wdata; end if;
            when "100011100" => gier <= s_axi_wdata(31);
            when "100101000" => ier <= s_axi_wdata(1 downto 0);
            when others => null;
          end case;
        end if;
        if escribe = '1' and axi_awaddr = "100100000" then
          isr(0) <= (isr(0) xor s_axi_wdata(0)) or cambia1;
          isr(1) <= (isr(1) xor s_axi_wdata(1)) or cambia2;
        else
          if cambia1 = '1' then isr(0) <= '1'; end if;
          if cambia2 = '1' then isr(1) <= '1'; end if;
        end if;
      end if;
    end if;
  end process;

  with axi_araddr select reg_lectura <=
    lee1                         when "000000000",
    tri1r and M1                 when "000000100",
    lee2                         when "000001000",
    tri2r and M2                 when "000001100",
    gier & "000" & x"0000000"    when "100011100",
    x"0000000" & "00" & isr      when "100100000",
    x"0000000" & "00" & ier      when "100101000",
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
