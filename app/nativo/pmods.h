// Modelos de Pmod AD1 y Pmod DA2 a nivel de pin, evaluados una vez por ciclo de reloj de la PL.
#pragma once
#include <cstdint>
#include <cmath>
// Opción «real» (instrumentos.real): errores medidos en una Zybo Z7-10 con el DA2 unido al AD1. La medida es de la cadena
// completa y no separa los dos convertidores: el error de cada código se pone en el DA2 y el ruido, en el AD1. Error en LSB
// (3,3 V / 4096) por canal: el A, con 17 códigos y 16 lecturas de cada uno; el B, con 5 códigos y una lectura (los extremos se
// mantienen). Entre puntos, recta. Ruido gaussiano de 0,2 LSB eficaces: el que mejor explica la dispersión de las lecturas.
struct Real { static constexpr double RUIDO=0.2;
  static double dac(int canal,int c){ static const double A[17]={3.5,4.2,2.9,4.5,0.9,1.1,0.7,0.3,1.9,0.9,-1.5,0,0.5,-0.7,-2.9,-1.5,-1.7};
    static const double B[7][2]={{0,1.5},{100,1.5},{700,-0.5},{1000,2.5},{2500,2.5},{3500,-5.5},{4095,-5.5}};
    if(!canal){ int i=c>>8; double f=(c-256*i)/(i<15?256.0:255.0); return A[i]+(A[i+1]-A[i])*f; }
    int i=0; while(i<5&&c>B[i+1][0]) i++; return B[i][1]+(B[i+1][1]-B[i][1])*(c-B[i][0])/(B[i+1][0]-B[i][0]); }
  uint64_t s; explicit Real(uint64_t semilla):s(semilla){}      // xorshift64*: la misma simulación da siempre las mismas lecturas
  double u(){ s^=s>>12; s^=s<<25; s^=s>>27; return ((s*0x2545F4914F6CDD1DULL)>>11)*0x1p-53; }
  double ruido(){ return RUIDO*std::sqrt(-2*std::log(1-u()))*std::cos(2*M_PI*u()); } };
// AD7476A: SDATA cambia un tiempo después de la bajada de SCLK. En una Zybo Z7-10 a 50 MHz se ve siempre un ciclo más tarde
// (entre 20 y 40 ns con el cable y las patillas; el fabricante da 40 ns como máximo): se toman 30 ns. «h» guarda los últimos valores.
struct Ad7476a { bool cs=1,sck=1; int k=16; uint16_t w=0; bool sd=0; uint32_t h=0;
  void step(bool ncs,bool nsck,double v,double vdd,double dt,Real* real=nullptr){ int n=(int)(30e-9/dt+1e-6); if(n>31) n=31;
    if(cs&&!ncs){ double c=v/vdd*4096.0+1e-6+(real?real->ruido():0); w=c<0?0:c>4095?4095:(uint16_t)c; k=0; }   // muestreo al bajar CS; 4 ceros + 12 bits
    else if(!ncs&&sck&&!nsck&&k<16) k++;
    if(ncs) k=16; h=h<<1|(k<16&&((w>>(15-k))&1)); sd=(h>>n)&1; cs=ncs; sck=nsck; } };
// DAC121S101: la palabra es 2 bits sin uso, PD1 PD0 (bits 13-12) y 12 de dato. PD distinto de 00 apaga la salida: 01 la une
// a GND por 1 kΩ, 10 por 100 kΩ y 11 la deja en alta impedancia. La tensión «vc» se descarga entonces por la capacidad de la
// salida: unos 47 pF, medidos en una Zybo Z7-10 con el DA2 unido al AD1 (con 100 kΩ, 4,7 us). En alta impedancia solo hay
// fugas (del orden de 10 ms). «v» es la tensión que se guarda en las trazas: durante la descarga cambia a saltos de 10 mV.
// «apagadas» cuenta esas tramas y «palabra» guarda la última.
struct Dac121s101 { bool sy=1,sck=1; int k=16; uint16_t sh=0; double v=0,vc=0,q=1; long n=0,apagadas=0; int palabra=-1;
  void step(bool nsy,bool nsck,bool din,double dt,double va=3.3,int real=-1){   // real: canal (0 A, 1 B) cuyos errores se aplican, o -1
    if(q<1&&vc>0){ vc*=q; if(vc<0.0005) vc=0; if(vc==0||v-vc>=0.01) v=vc; }
    if(sy&&!nsy){k=0;sh=0;}
    else if(!nsy&&sck&&!nsck&&k<16){ sh=(uint16_t)(sh<<1|din); if(++k==16){ int pd=(sh>>12)&3;
      if(!pd){ q=1; int c=sh&0xfff; v=vc=(c+(real<0?0:Real::dac(real,c)))/4096.0*va; } else { q=std::exp(-dt/(pd==1?47e-9:pd==2?4.7e-6:10e-3)); apagadas++; palabra=sh; } n++; } }
    sy=nsy; sck=nsck; } };
// Pmod CLS: pantalla de 2 x 16 caracteres con un microcontrolador que recibe bytes por SPI (modo 0: MOSI se lee al
// subir SCK, primero el bit de más peso, con SS a 0) y órdenes de escape ESC [ <números> <letra>. Cada línea guarda
// 40 caracteres, como el controlador HD44780; se ven 16 a partir de «desplaza».
struct Cls { bool ss=1,sck=0; int k=0; uint8_t sh=0; long bytes=0,cortos=0;
  char m[2][40]; bool on=1,bl=1,w40=0; int cur=0,fila=0,col=0,desplaza=0,gf=0,gc=0;
  int esc=0; int par[4]={}; int np=0; bool hay=0; bool cambio=1; long nosim=0;
  Cls(){ borra(); }
  void borra(){ for(auto& f:m) for(char& c:f) c=' '; fila=col=desplaza=0; }
  void reinicia(){ borra(); on=bl=1; cur=0; w40=0; esc=0; }
  void escribe(uint8_t c){ m[fila][col]=(char)c; int lim=w40?40:16;
    if(++col>=lim){ col=0; fila^=1; } }
  void orden(char o){ int a=hay?par[0]:0;
    switch(o){
      case 'H': fila=(np>=1&&hay?par[0]:0)&1; col=np>=2?par[1]:0; if(col>39) col=39; break;
      case 'j': borra(); break;
      case 'K': for(int i=0;i<40;i++) if(a==2||(a==0&&i>=col)||(a==1&&i<=col)) m[fila][i]=' '; break;
      case 'N': for(int i=col;i<40&&i<col+a;i++) m[fila][i]=' '; break;
      case '@': desplaza=(desplaza+(hay?a:1))%40; break;
      case 'A': desplaza=((desplaza-(hay?a:1))%40+40)%40; break;
      case '*': reinicia(); break;
      case 'e': on=a&1; bl=(a>>1)&1; break;
      case 'c': cur=a<3?a:0; break;
      case 'h': w40=a==1; break;
      case 's': gf=fila; gc=col; break;
      case 'u': fila=gf; col=gc; break;
      default: nosim++; } }
  void byte(uint8_t c){ bytes++; cambio=1;
    if(esc==1){ esc=c=='['?2:0; if(!esc) escribe(c); return; }
    if(esc==2){ if(c>='0'&&c<='9'){ if(np==0) np=1; par[np-1]=par[np-1]*10+(c-'0'); hay=1; if(par[np-1]>999) par[np-1]=999; return; }
      if(c==';'){ if(np==0) np=1; if(np<4){ np++; par[np-1]=0; } return; }
      esc=0; orden((char)c); return; }
    if(c==0x1B){ esc=1; np=0; hay=0; for(int& p:par) p=0; return; }
    if(c>=0x20) escribe(c); }
  void step(bool nss,bool nsck,bool mosi){
    if(ss&&!nss){ k=0; sh=0; }
    else if(!nss&&!sck&&nsck){ sh=(uint8_t)(sh<<1|mosi); if(++k==8){ k=0; byte(sh); sh=0; } }
    if(!ss&&nss&&k) { cortos++; k=0; }
    ss=nss; sck=nsck; }
  // Lo que se ve: 16 + 16 caracteres en hexadecimal
  void estado(char* o){ static const char* H="0123456789abcdef"; for(int f=0;f<2;f++) for(int i=0;i<16;i++){ uint8_t c=(uint8_t)m[f][(i+desplaza)%40]; *o++=H[c>>4]; *o++=H[c&15]; } *o=0; }
  int banderas(){ int vc=((col-desplaza)%40+40)%40; return on|bl<<1|cur<<2|fila<<4|(vc<16?vc:63)<<5; } };
// Pmod OLED: panel de 128 x 32 con el controlador SSD1306 por SPI (SDIN se lee al subir SCLK, primero el bit de más
// peso; D/C se mira en el octavo bit: 0 comando, 1 dato). RES a 0 reinicia el controlador. VDDC y VBATC encienden
// con 0 la lógica y el panel. La imagen solo se ve con lógica, panel, bomba de carga (8D 14) y 0xAF.
struct Oled { bool cs=1,sck=0; int k=0; uint8_t sh=0; long bytes=0,cortos=0,sin_vdd=0,mal_on=0,nosim=0;
  uint8_t ram[8][128]={}; bool on=0,inv=0,todo=0,bomba=0,remap=0,com=0; int modo=2,pag=0,col=0,c0=0,c1=127,p0=0,p1=7,inicio=0,contraste=0x7F;
  int falta=0; uint8_t op=0; int arg[8]={}; int na=0; bool cambio=1;
  void reinicia(){ on=inv=todo=bomba=remap=com=0; modo=2; pag=col=0; c0=0; c1=127; p0=0; p1=7; inicio=0; contraste=0x7F; falta=0; cambio=1; }
  static int nargs(uint8_t c){ switch(c){ case 0x81: case 0x20: case 0x8D: case 0xD9: case 0xDA: case 0xA8: case 0xD3: case 0xD5: case 0xDB: return 1;
    case 0x21: case 0x22: case 0xA3: return 2; case 0x29: case 0x2A: return 5; case 0x26: case 0x27: return 6; default: return 0; } }
  void manda(uint8_t c,bool panel){   // comando con sus argumentos completos
    switch(c){
      case 0xAE: on=0; break; case 0xAF: on=1; if(!bomba||!panel) mal_on++; break;
      case 0xA4: todo=0; break; case 0xA5: todo=1; break; case 0xA6: inv=0; break; case 0xA7: inv=1; break;
      case 0xA0: remap=0; break; case 0xA1: remap=1; break; case 0xC0: com=0; break; case 0xC8: com=1; break;
      case 0x81: contraste=arg[0]; break; case 0x8D: bomba=(arg[0]&4)!=0; break;
      case 0x20: modo=arg[0]&3; break;
      case 0x21: c0=arg[0]&127; c1=arg[1]&127; col=c0; break;
      case 0x22: p0=arg[0]&7; p1=arg[1]&7; pag=p0; break;
      case 0x2E: case 0x2F: case 0xD9: case 0xDA: case 0xA8: case 0xD3: case 0xD5: case 0xDB: case 0xE3: case 0x26: case 0x27: case 0x29: case 0x2A: case 0xA3: break;
      default:
        if(c<0x10){ col=(col&0xF0)|c; } else if(c<0x20){ col=(col&0x0F)|((c&7)<<4); }
        else if(c>=0x40&&c<0x80){ inicio=c&63; } else if(c>=0xB0&&c<0xB8){ pag=c&7; } else nosim++; } }
  void dato(uint8_t v){ ram[pag][col]=v;
    if(modo==2){ col=(col+1)&127; }
    else if(modo==0){ if(col>=c1){ col=c0; pag=pag>=p1?p0:pag+1; } else col++; }
    else { if(pag>=p1){ pag=p0; col=col>=c1?c0:col+1; } else pag++; } }
  void byte(uint8_t v,bool dc,bool vdd,bool panel){ bytes++; cambio=1;
    if(!vdd){ sin_vdd++; return; }
    if(dc){ falta=0; dato(v); return; }
    if(falta){ arg[na++]=v; if(--falta==0) manda(op,panel); return; }
    op=v; na=0; falta=nargs(v); if(!falta) manda(v,panel); }
  void step(bool ncs,bool nsck,bool sdin,bool dc,bool vdd,bool panel){
    if(cs&&!ncs){ k=0; sh=0; }
    else if(!ncs&&!sck&&nsck){ sh=(uint8_t)(sh<<1|sdin); if(++k==8){ k=0; byte(sh,dc,vdd,panel); sh=0; } }
    if(!cs&&ncs&&k){ cortos++; k=0; }
    cs=ncs; sck=nsck; }
  // Imagen visible: 32 filas de 128 bits (16 bytes por fila, en hexadecimal). El panel va montado de forma que con
  // A1 y C8 (como en la secuencia de Digilent) la página 0 queda arriba y la columna 0 a la izquierda.
  bool visible(bool vdd,bool panel) const { return on&&bomba&&vdd&&panel; }
  void imagen(char* o,bool vis) const { static const char* H="0123456789abcdef";
    for(int y=0;y<32;y++){ int l=((com?y:31-y)+inicio)&63; for(int b=0;b<16;b++){ int v=0;
      for(int i=0;i<8;i++){ int x=b*8+i, s=remap?x:127-x; int p=vis&&(todo||(l<64&&((ram[l>>3][s]>>(l&7))&1))); if(vis&&inv&&!todo) p=!p; v=v<<1|p; }
      *o++=H[v>>4]; *o++=H[v&15]; } } *o=0; } };
// Pmod HB5 con motor: puente en H (DIR sentido, EN activa; con PWM en EN la tensión media es proporcional al ciclo de
// trabajo) y motor de continua con reductora y dos sensores Hall en cuadratura (SA, SB). Modelo de primer orden:
// la velocidad tiende a KW * tensión / VM con constante de tiempo TAU; con EN a 0 el motor gira libre y se frena solo.
// Cambiar DIR con EN a 1 puede cortocircuitar el puente en la placa real: se cuenta para avisar.
struct Motor { static constexpr double VM=12, KW=150, TAU=0.04, RED=19; static constexpr int PPR=3;
  double w=0, th=0; bool dir=0, en=0, primero=1; long dir_en=0;
  void step(bool ndir,bool nen,double dt){
    if(!primero&&ndir!=dir&&(en||nen)) dir_en++;
    primero=0; dir=ndir; en=nen;
    double obj=en?(dir?-KW:KW):0;   /* manual del HB5: DIR = 0 gira en sentido horario, DIR = 1 en antihorario */ w+=(obj-w)*dt/TAU; th+=w*dt; }
  // fase de los sensores: PPR ciclos de cuadratura por vuelta del eje del motor; en sentido horario (DIR = 0), SA cambia antes que SB
  int fase() const { long p=(long)std::floor(th*4*PPR); return (int)(((p%4)+4)%4); }
  bool sa() const { int f=fase(); return f==1||f==2; }
  bool sb() const { return fase()>=2; }
  double rpm() const { return w*60/RED; }               // eje de salida de la reductora; positivo en sentido horario
  double grados() const { double g=std::fmod(th/RED*360,360); return g<0?g+360:g; } };
// ADXL362 (acelerómetro de la Nexys 4 y del Pmod ACL2) por SPI en modo 0: MOSI se lee al subir SCLK y MISO cambia al
// bajar, primero el bit de más peso, con CS a 0. Órdenes 0x0A escribir, 0x0B leer y 0x0D leer la FIFO (aquí, vacía),
// seguidas de la dirección y de los datos, con dirección autoincrementada. Los datos solo se actualizan en modo medida
// (POWER_CTL = 2). FILTER_CTL[7:6] elige ±2, ±4 u ±8 g (1, 2 o 4 mg por unidad); XDATA es el dato de 12 bits >> 4 y
// XDATA_L/H el dato de 12 bits con el signo extendido a 16. INTMAP1/2[0] llevan DATA_READY a INT1/INT2 (bit 7: activo a 0).
struct Adxl362 { uint8_t r[64]={}; bool cs=1,sck=0; int k=0,fase=0; uint8_t sh=0,cmd=0,dir=0,sal=0; bool so=0;
  double ax=0,ay=0,az=1,temp=25; long bytes=0,cortos=0,sin_medir=0,raras=0,modo_mal=0,leidos_id=0;
  Adxl362(){ reinicia(); }
  void reinicia(){ for(auto& x:r) x=0; r[0]=0xAD; r[1]=0x1D; r[2]=0xF2; r[3]=0x01; r[0x0B]=0x40; r[0x2C]=0x13; }
  bool midiendo() const { return (r[0x2D]&3)==2; }
  void actualiza(){ if(!midiendo()) return; int rg=r[0x2C]>>6; double mg=rg==0?1:rg==1?2:4;
    double v[3]={ax,ay,az}; for(int i=0;i<3;i++){ long q=std::lround(v[i]*1000/mg); if(q>2047) q=2047; if(q<-2048) q=-2048; int16_t w=(int16_t)q;
      r[0x08+i]=(uint8_t)(w>>4); r[14+2*i]=(uint8_t)(w&0xFF); r[15+2*i]=(uint8_t)((w>>8)&0xFF); }
    int16_t t=(int16_t)std::lround((temp-25)/0.065+350); r[0x14]=(uint8_t)(t&0xFF); r[0x15]=(uint8_t)((t>>8)&0xFF); r[0x0B]|=1; }
  bool irq(int n) const { uint8_t m=r[n==1?0x2A:0x2B]; bool a=(m&1)&&midiendo()&&(r[0x0B]&1); return (m&0x80)?!a:a; }
  void byte(uint8_t b){ bytes++;
    if(fase==0){ cmd=b; fase=1; if(b!=0x0A&&b!=0x0B&&b!=0x0D) { raras++; fase=3; } else if(b==0x0D){ fase=2; sal=0; } return; }
    if(fase==1){ dir=b&0x3F; fase=2; if(cmd==0x0B){ if(dir<=3) leidos_id++; if(dir>=0x08&&dir<=0x15&&!midiendo()) sin_medir++; sal=r[dir]; } return; }
    if(fase==2){ if(cmd==0x0A){ if(dir==0x1F&&b==0x52) reinicia(); else if(dir>=0x1F&&dir<=0x2E) r[dir]=b; if(dir==0x2D) actualiza(); dir=(dir+1)&0x3F; }
      else if(cmd==0x0B){ dir=(dir+1)&0x3F; sal=r[dir]; } else sal=0; } }
  void step(bool ncs,bool nsck,bool mosi){
    if(cs&&!ncs){ k=0; sh=0; fase=0; sal=0; so=0; if(nsck) modo_mal++; }
    else if(!ncs){ if(!sck&&nsck){ sh=(uint8_t)(sh<<1|mosi); if(++k==8){ k=0; byte(sh); sh=0; } }
      else if(sck&&!nsck){ so=(fase==2&&cmd!=0x0A)?(sal>>(7-k))&1:0; } }
    if(!cs&&ncs&&k){ cortos++; k=0; }
    if(ncs) so=0;
    cs=ncs; sck=nsck; } };
// ADT7420 (sensor de temperatura de la Nexys 4) por I²C en la dirección 0x4B. Mira los niveles de SCL y SDA en cada ciclo y
// contesta tirando de SDA a 0 (pull: colector abierto). Registros: 0x00-0x01 temperatura (13 bits, 0,0625 °C, en los bits 15-3;
// con CONFIG[7] = 1, 16 bits de 0,0078125 °C), 0x02 estado, 0x03 configuración, 0x04-0x0A umbrales, 0x0B identificador (0xCB) y
// 0x2F reinicio. El primer byte escrito tras la dirección es el puntero; al leer, el puntero avanza con cada byte.
struct Adt7420 { uint8_t r[0x30]={}; bool scl=1,sda=1,pull=0; int fase=0,nb=0; uint8_t sh=0,ptr=0,sal=0; bool rw=0,primero=0;
  double temp=25; long starts=0,bytes=0,nack=0,leidas=0,stops=0; int mala=-1;
  enum { LIBRE, DIR, ACKD, ESCR, ACKE, LEER, ACKM, ESPERA };
  Adt7420(){ reinicia(); }
  void reinicia(){ for(auto& x:r) x=0; r[4]=0x20; r[6]=0x05; r[8]=0x49; r[9]=0x80; r[0x0A]=0x05; r[0x0B]=0xCB; actualiza(); }
  void actualiza(){ int16_t w; if(r[3]&0x80){ long q=std::lround(temp/0.0078125); if(q>32767) q=32767; if(q<-32768) q=-32768; w=(int16_t)q; }
    else { long q=std::lround(temp/0.0625); if(q>4095) q=4095; if(q<-4096) q=-4096; w=(int16_t)(q*8); }
    r[0]=(uint8_t)((w>>8)&0xFF); r[1]=(uint8_t)(w&0xFF); r[2]=0x00; }
  void dato(){ sal=r[ptr<0x30?ptr:0]; if(ptr<=1) leidas++; }
  void step(bool nscl,bool nsda){
    if(scl&&nscl&&sda&&!nsda){ starts++; fase=DIR; nb=0; sh=0; pull=0; }                // START (o START repetido)
    else if(scl&&nscl&&!sda&&nsda){ if(fase!=LIBRE) stops++; fase=LIBRE; pull=0; }   // STOP
    else if(!scl&&nscl){                                                              // SCL sube: se lee SDA
      if(fase==DIR||fase==ESCR){ sh=(uint8_t)(sh<<1|nsda); nb++; }
      else if(fase==ACKM){ if(nsda) fase=ESPERA; } }                                  // NACK del maestro: fin de la lectura
    else if(scl&&!nscl){                                                              // SCL baja: el sensor cambia SDA
      if((fase==DIR||fase==ESCR)&&nb==8){ bytes++;
        if(fase==DIR){ int a=sh>>1; rw=sh&1; if(a==0x4B){ pull=1; fase=ACKD; } else { nack++; mala=a; fase=ESPERA; pull=0; } }
        else { if(primero){ ptr=sh&0x3F; primero=0; if(ptr==0x2F) reinicia(); } else { if(ptr>=3&&ptr<=0x0A){ r[ptr]=sh; if(ptr==3) actualiza(); } ptr=(ptr+1)&0x3F; }
          pull=1; fase=ACKE; } }
      else if(fase==ACKD){ pull=0; nb=0; sh=0; if(rw){ dato(); fase=LEER; pull=!((sal>>7)&1); } else { fase=ESCR; primero=1; } }
      else if(fase==ACKE){ pull=0; nb=0; sh=0; fase=ESCR; }
      else if(fase==LEER){ nb++; if(nb<8) pull=!((sal>>(7-nb))&1); else { pull=0; bytes++; fase=ACKM; } }
      else if(fase==ACKM){ ptr=(ptr+1)&0x3F; dato(); nb=0; fase=LEER; pull=!((sal>>7)&1); }
      else if(fase==ESPERA) pull=0; }
    scl=nscl; sda=nsda; } };
