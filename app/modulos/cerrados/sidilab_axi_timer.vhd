-- sidilab_axi_timer: temporizador de SiDiLab con el mapa de registros del AXI Timer de Xilinx (PG079), para que el
-- controlador xtmrctr funcione igual en SiDiLab y en la placa. Escrito desde cero a partir de la documentación.
--   0x00 TCSR0  0x04 TLR0  0x08 TCR0     temporizador 0
--   0x10 TCSR1  0x14 TLR1  0x18 TCR1     temporizador 1
-- TCSR: 0 MDT (1 = captura)   1 UDT (1 = cuenta atrás)   2 GENT (salida generateout)   3 CAPT (entrada capturetrig)
--       4 ARHT (recarga)      5 LOAD (copia TLR en TCR)  6 ENIT (interrupción)         7 ENT (en marcha)
--       8 TINT (ha vencido; se borra escribiendo 1)      9 PWMA   10 ENALL (los dos a la vez)   11 CASC (64 bits, solo TCSR0)
-- Periodo con recarga: (TLR + 2) ciclos hacia atrás y (máximo - TLR + 2) hacia delante; en cascada, 2 ciclos más.
-- Comparado en xsim con el IP axi_timer 2.0 de Vivado 2019.2, con los mismos estímulos: mismos registros y salidas.
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity sidilab_axi_timer is
  generic (
    ANCHO : integer := 32;          -- bits de los contadores (8, 16 o 32)
    DOS   : boolean := true;        -- con el temporizador 1
    CAP0_ALTO, CAP1_ALTO, GEN0_ALTO, GEN1_ALTO : boolean := true
  );
  port (
    capturetrig0, capturetrig1, freeze : in std_logic;
    generateout0, generateout1, pwm0, interrupt : out std_logic;
    s_axi_aclk    : in  std_logic;
    s_axi_aresetn : in  std_logic;
    s_axi_awaddr  : in  std_logic_vector(4 downto 0);
    s_axi_awvalid : in  std_logic;
    s_axi_awready : out std_logic;
    s_axi_wdata   : in  std_logic_vector(31 downto 0);
    s_axi_wstrb   : in  std_logic_vector(3 downto 0);
    s_axi_wvalid  : in  std_logic;
    s_axi_wready  : out std_logic;
    s_axi_bresp   : out std_logic_vector(1 downto 0);
    s_axi_bvalid  : out std_logic;
    s_axi_bready  : in  std_logic;
    s_axi_araddr  : in  std_logic_vector(4 downto 0);
    s_axi_arvalid : in  std_logic;
    s_axi_arready : out std_logic;
    s_axi_rdata   : out std_logic_vector(31 downto 0);
    s_axi_rresp   : out std_logic_vector(1 downto 0);
    s_axi_rvalid  : out std_logic;
    s_axi_rready  : in  std_logic
  );
end entity;

architecture rtl of sidilab_axi_timer is
  constant MDT : integer := 0; constant UDT : integer := 1; constant GENT : integer := 2; constant CAPT : integer := 3;
  constant ARHT : integer := 4; constant LOAD : integer := 5; constant ENIT : integer := 6; constant ENT : integer := 7;
  constant TINT : integer := 8; constant PWMA : integer := 9; constant ENALL : integer := 10; constant CASC : integer := 11;
  constant UNOS : unsigned(ANCHO - 1 downto 0) := (others => '1');
  constant CEROS : unsigned(ANCHO - 1 downto 0) := (others => '0');
  signal csr0, csr1 : std_logic_vector(11 downto 0);
  signal tlr0, tlr1, tcr0, tcr1 : unsigned(ANCHO - 1 downto 0);
  signal fin0, fin1 : std_logic;                       -- el contador acaba de dar la vuelta
  signal alto1, alto2 : std_logic;                     -- en cascada: ha dado la vuelta la parte alta
  signal parado0, parado1 : std_logic;                 -- sin recarga: ha vencido y espera a LOAD
  signal visto0, visto1 : std_logic;                   -- captura sin ARHT: hasta leer TLR no se guarda otra
  signal v0, v1 : std_logic;                           -- vencimiento, un ciclo después
  signal gen0, gen1, pwm, casca, modo_pwm : std_logic;
  signal c0, c1 : std_logic_vector(3 downto 0);        -- sincronización de las entradas de captura
  signal escribe, listo_w, axi_bvalid, axi_rvalid : std_logic;
  signal lee_tlr0, lee_tlr1 : std_logic;
  signal reg_lectura, axi_rdata : std_logic_vector(31 downto 0);

  function pol(x : std_logic; alto : boolean) return std_logic is
  begin
    if alto then return x; else return not x; end if;
  end function;
  function extiende(x : unsigned) return std_logic_vector is
  begin
    return std_logic_vector(resize(x, 32));
  end function;
begin
  casca    <= csr0(CASC) when DOS else '0';
  modo_pwm <= csr0(PWMA) and csr1(PWMA) and csr0(GENT) and csr1(GENT) and not csr0(MDT) and not csr1(MDT) and not casca when DOS else '0';

  generateout0 <= pol(gen0, GEN0_ALTO);
  generateout1 <= pol(gen1, GEN1_ALTO);
  pwm0         <= pwm;
  interrupt    <= (csr0(TINT) and csr0(ENIT)) or (csr1(TINT) and csr1(ENIT));

  cuenta : process (s_axi_aclk)
    variable pulso0, pulso1, bajo, cap0, cap1, vuelta0, vuelta1 : std_logic;
    variable d : std_logic_vector(31 downto 0);
    variable n0, n1 : unsigned(ANCHO - 1 downto 0);
  begin
    if rising_edge(s_axi_aclk) then
      if s_axi_aresetn = '0' then
        csr0 <= (others => '0'); csr1 <= (others => '0'); tlr0 <= (others => '0'); tlr1 <= (others => '0');
        tcr0 <= (others => '0'); tcr1 <= (others => '0'); fin0 <= '0'; fin1 <= '0';
        gen0 <= '0'; gen1 <= '0'; pwm <= '0'; c0 <= "0000"; c1 <= "0000";
        alto1 <= '0'; alto2 <= '0'; parado0 <= '0'; parado1 <= '0'; visto0 <= '1'; visto1 <= '1'; v0 <= '0'; v1 <= '0';
      else
        d := s_axi_wdata;
        c0 <= c0(2 downto 0) & pol(capturetrig0, CAP0_ALTO);
        c1 <= c1(2 downto 0) & pol(capturetrig1, CAP1_ALTO);
        cap0 := c0(2) and not c0(3) and csr0(MDT) and csr0(CAPT) and csr0(ENT);
        cap1 := c1(2) and not c1(3) and csr1(MDT) and csr1(CAPT) and csr1(ENT) and not casca;
        bajo := fin0 and casca;                        -- la parte baja da la vuelta y arrastra a la alta
        if casca = '1' then pulso0 := alto2 and not csr0(MDT); else pulso0 := fin0 and not csr0(MDT); end if;
        pulso1 := fin1 and not csr1(MDT) and not casca;

        -- Escrituras del procesador
        if escribe = '1' then
          case s_axi_awaddr(4 downto 2) is
            when "000" =>
              csr0(7 downto 0) <= d(7 downto 0); csr0(11 downto 9) <= d(11 downto 9);
              if d(TINT) = '1' then csr0(TINT) <= '0'; end if;
              csr1(ENALL) <= d(ENALL);
              if d(ENALL) = '1' then csr0(ENT) <= '1'; csr1(ENT) <= '1'; end if;
            when "001" => tlr0 <= unsigned(d(ANCHO - 1 downto 0));
            when "100" =>
              csr1(7 downto 0) <= d(7 downto 0); csr1(10 downto 9) <= d(10 downto 9);
              if d(TINT) = '1' then csr1(TINT) <= '0'; end if;
              csr0(ENALL) <= d(ENALL);
              if d(ENALL) = '1' then csr0(ENT) <= '1'; csr1(ENT) <= '1'; end if;
            when "101" => tlr1 <= unsigned(d(ANCHO - 1 downto 0));
            when others => null;
          end case;
        end if;

        -- Contadores. Al dar la vuelta pasan un ciclo en ese valor (fin = 1) y después recargan, o se paran si no hay recarga.
        vuelta0 := '0'; vuelta1 := '0';
        if csr0(UDT) = '1' then n0 := tcr0 - 1; else n0 := tcr0 + 1; end if;
        if (csr0(UDT) = '1' and tcr0 = CEROS) or (csr0(UDT) = '0' and tcr0 = UNOS) then vuelta0 := '1'; end if;
        if (casca = '1' and csr0(UDT) = '1') or (casca = '0' and csr1(UDT) = '1') then
          n1 := tcr1 - 1; if tcr1 = CEROS then vuelta1 := '1'; end if;
        else
          n1 := tcr1 + 1; if tcr1 = UNOS then vuelta1 := '1'; end if;
        end if;

        if freeze = '0' then
          fin0 <= '0'; fin1 <= '0'; alto1 <= '0'; alto2 <= alto1;
          if csr0(LOAD) = '1' then
            tcr0 <= tlr0; parado0 <= '0'; alto2 <= '0';
          elsif csr0(ENT) = '1' and parado0 = '0' then
            if pulso0 = '1' and csr0(ARHT) = '1' then
              tcr0 <= tlr0;
            elsif pulso0 = '1' then
              parado0 <= '1';
            else
              tcr0 <= n0; fin0 <= vuelta0;
            end if;
          end if;
          if DOS then
            if csr1(LOAD) = '1' then
              tcr1 <= tlr1; parado1 <= '0';
            elsif casca = '1' then
              if pulso0 = '1' and csr0(ARHT) = '1' then tcr1 <= tlr1;
              elsif bajo = '1' then tcr1 <= n1; alto1 <= vuelta1; end if;
            elsif csr1(ENT) = '1' and modo_pwm = '1' then      -- en PWM lo recarga el temporizador 0
              if pulso0 = '1' then tcr1 <= tlr1; else tcr1 <= n1; fin1 <= vuelta1; end if;
            elsif csr1(ENT) = '1' and parado1 = '0' then
              if pulso1 = '1' and csr1(ARHT) = '1' then
                tcr1 <= tlr1;
              elsif pulso1 = '1' then
                parado1 <= '1';
              else
                tcr1 <= n1; fin1 <= vuelta1;
              end if;
            end if;
          end if;
        end if;

        -- Captura: TLR toma el valor del contador. Sin ARHT no se guarda otro hasta que se lee TLR.
        if lee_tlr0 = '1' then visto0 <= '1'; end if;
        if lee_tlr1 = '1' then visto1 <= '1'; end if;
        if cap0 = '1' and (csr0(ARHT) = '1' or visto0 = '1') then
          tlr0 <= tcr0; visto0 <= '0';
          if casca = '1' then tlr1 <= tcr1; end if;
        end if;
        if cap1 = '1' and (csr1(ARHT) = '1' or visto1 = '1') then tlr1 <= tcr1; visto1 <= '0'; end if;

        v0 <= pulso0; v1 <= pulso1;
        if v0 = '1' or cap0 = '1' then csr0(TINT) <= '1'; end if;
        if v1 = '1' or cap1 = '1' then csr1(TINT) <= '1'; end if;

        gen0 <= pulso0 and csr0(GENT);
        gen1 <= (pulso1 and csr1(GENT)) or (bajo and csr0(GENT) and not csr0(MDT));
        if csr1(PWMA) = '0' or casca = '1' then pwm <= '0';
        elsif v0 = '1' and modo_pwm = '1' then pwm <= '1';
        elsif v1 = '1' then pwm <= '0';
        end if;
        if not DOS then csr1 <= (others => '0'); tlr1 <= (others => '0'); csr0(11 downto 9) <= "000"; end if;
      end if;
    end if;
  end process;

  with s_axi_araddr(4 downto 2) select reg_lectura <=
    x"00000" & csr0  when "000",
    extiende(tlr0)   when "001",
    extiende(tcr0)   when "010",
    x"00000" & csr1  when "100",
    extiende(tlr1)   when "101",
    extiende(tcr1)   when "110",
    (others => '0')  when others;

  -- AXI4-Lite: una escritura cuando están la dirección y el dato, y una lectura cada vez
  escribe <= s_axi_awvalid and s_axi_wvalid and listo_w;
  s_axi_awready <= escribe;
  s_axi_wready  <= escribe;
  s_axi_bresp   <= "00";
  s_axi_bvalid  <= axi_bvalid;
  s_axi_arready <= s_axi_arvalid and not axi_rvalid;
  s_axi_rdata   <= axi_rdata;
  s_axi_rresp   <= "00";
  s_axi_rvalid  <= axi_rvalid;
  listo_w       <= not axi_bvalid;
  lee_tlr0      <= '1' when s_axi_arvalid = '1' and axi_rvalid = '0' and s_axi_araddr(4 downto 2) = "001" else '0';
  lee_tlr1      <= '1' when s_axi_arvalid = '1' and axi_rvalid = '0' and s_axi_araddr(4 downto 2) = "101" else '0';

  bus_axi : process (s_axi_aclk)
  begin
    if rising_edge(s_axi_aclk) then
      if s_axi_aresetn = '0' then
        axi_bvalid <= '0'; axi_rvalid <= '0'; axi_rdata <= (others => '0');
      else
        if escribe = '1' then axi_bvalid <= '1'; elsif s_axi_bready = '1' then axi_bvalid <= '0'; end if;
        if s_axi_arvalid = '1' and axi_rvalid = '0' then
          axi_rvalid <= '1'; axi_rdata <= reg_lectura;
        elsif s_axi_rready = '1' then
          axi_rvalid <= '0';
        end if;
      end if;
    end if;
  end process;
end architecture;
