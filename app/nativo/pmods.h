// Modelos de Pmod AD1 y Pmod DA2 a nivel de pin, evaluados una vez por ciclo de reloj de la PL.
#pragma once
#include <cstdint>
#include <cmath>
struct Ad7476a { bool cs=1,sck=1; int k=16; uint16_t w=0; bool sd=0;
  void step(bool ncs,bool nsck,double v,double vdd=3.3){
    if(cs&&!ncs){ double c=v/vdd*4096.0+1e-6; w=c<0?0:c>4095?4095:(uint16_t)c; k=0; }   // muestreo al bajar CS; 4 ceros + 12 bits
    else if(!ncs&&sck&&!nsck&&k<16) k++;
    if(ncs) k=16; sd=k<16&&((w>>(15-k))&1); cs=ncs; sck=nsck; } };
struct Dac121s101 { bool sy=1,sck=1; int k=16; uint16_t sh=0; double v=0; long n=0;
  void step(bool nsy,bool nsck,bool din,double va=3.3){
    if(sy&&!nsy){k=0;sh=0;}
    else if(!nsy&&sck&&!nsck&&k<16){ sh=(uint16_t)(sh<<1|din); if(++k==16){ if(((sh>>12)&3)==0) v=(sh&0xfff)/4096.0*va; n++; } } // PD=00: funcionamiento normal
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
