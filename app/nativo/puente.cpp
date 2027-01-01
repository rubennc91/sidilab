// Une Renode (PS) con el VHDL verilado (PL), los Pmod virtuales y los instrumentos.
// generado.h lo escribe motor.py a partir del diagrama. La configuracion que no exige recompilar va en conf.txt.
#include <verilated.h>
#include "Vsistema.h"
#include "ila.h"
#include "pmods.h"
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <sys/stat.h>
// Con -DSOLO se compila sin Renode: un programa que mueve el reloj él solo (diseños en los que la PS no habla con la PL).
#ifndef SOLO
#include "src/renode_bus.h"
#include "src/buses/axilite.h"
static RenodeAgent* ag;
#endif
static Vsistema* t; static uint64_t cyc;
static const double VDD=3.3;
static FILE *fd,*fa,*fl; static unsigned prev=~0u; static uint8_t sin_irq=0;
struct Bus { uint64_t base; uint8_t *awvalid,*awready,*wvalid,*wready,*wstrb,*bvalid,*bready,*bresp,*arvalid,*arready,*rvalid,*rready,*rresp; uint16_t *awaddr,*araddr; uint32_t *wdata,*rdata; };   // direcciones de 16 bits: 64 KB por IP, como en el Address Editor
#define BUS(b,p) {b,&t->p##_awvalid,&t->p##_awready,&t->p##_wvalid,&t->p##_wready,&t->p##_wstrb,&t->p##_bvalid,&t->p##_bready,&t->p##_bresp,&t->p##_arvalid,&t->p##_arready,&t->p##_rvalid,&t->p##_rready,&t->p##_rresp,&t->p##_awaddr,&t->p##_araddr,&t->p##_wdata,&t->p##_rdata}
#include "generado.h"   // FCLK_HZ, MAPA(), DIGITALES(), IRQS, HAY_AD1, HAY_DA2, HAY_LEDS
static const double FCLK=FCLK_HZ;
static Bus mapa[16]; static int nbus;
// Forma de onda: 0 continua, 1 seno, 2 cuadrada, 3 rampa, 4 ruido. La interfaz usa las mismas formulas (web/instrumentos.js).
struct Canal { int forma; double f,a,o,d,ph; double v(double s) const { double x=f*s+ph/360; x-=std::floor(x);
  switch(forma){ case 1: return o+a*std::sin(2*M_PI*x); case 2: return o+(x<d?a:-a); case 3: return o+a*(x<d ? -1+2*x/d : 1-2*(x-d)/(1-d));
    case 4: { double h=std::sin(std::fmod(std::floor(s*1e6),1e5)*12.9898)*43758.5453; return o+a*(2*(h-std::floor(h))-1); } default: return o; } } };
// src: -1 al aire, 0/1 generador, 2/3 DA2. pin[]: que bit de DIGITALES() llega a CS, SCLK del AD1 y a SYNC, SCLK, DINA, DINB del DA2 (-1: nada)
// ent[]: que llega a cada entrada de la FPGA: 0 nada, 1-4 SW, 5-8 BTN, 10-11 D0 y D1 del AD1, 20-23 Pmod SWT, 24-27 Pmod BTN,
//   30-33 filas ROW4-ROW1 del KYPD, 34-37 A, B, BTN y SWT del ENC, 40 MISO del CLS, 44-45 SA y SB del HB5
static struct { int reb=0; Canal g[2]; int src[2]={-1,-1}; int sw=0; double btn[4][2]={}; int pin[6]={-1,-1,-1,-1,-1,-1}; int nent=0; int ent[256][2]={}; int psw=0; double pbtn[4][2]={};
  int kcol[4]={-1,-1,-1,-1}; double kyp[16][2]={}; double gir[3]={}; double ebtn[2]={}; int esw=0;
  int cls[3]={-1,-1,-1};
  int ole[7]={-1,-1,-1,-1,-1,-1,-1};
  int hb5[2]={-1,-1};   // HB5: DIR y EN   // OLED: CS, SDIN, SCLK, D/C, RES, VBATC y VDDC   // bits de DIGITALES() que llegan a SS, MOSI y SCK del CLS
  unsigned viv=0;   // botones sujetos en vivo: bits 0-3 BTN, 4-7 Pmod BTN, 8-23 teclas del KYPD, 24 BTN del ENC
  int real=0;       // errores y ruido medidos en la placa para el AD1 y el DA2 (Real, en pmods.h)
  int envd=0;       // detenciones del ENC giradas a mano en «Continuo» (acumuladas; negativo: antihorario)
} C;
static Ad7476a a0,a1; static Real r0{0x9E3779B97F4A7C15ULL}, r1{0xD1B54A32D192ED03ULL};
// ILA: cambios de cada sonda en ila.csv; transacciones AXI en axi.csv
static FILE *fi=nullptr,*fx=nullptr; static uint64_t ilap[NILA>0?NILA:1];
// Sesión continua: motor/sesion.py cambia interruptores y generador escribiendo vivo.txt entre tramos
static struct timespec vt{}; static void vivo();
static Dac121s101 da,db;
// Vigía de la trama SPI del AD1 y el DA2 (CS o SYNC a 0 y flancos de bajada de SCLK). Además de tramas, cortas y SCLK
// demasiado rápido: «seguidas», tramas que empiezan antes de tmin desde la anterior (AD7476A: 1 MSPS como mucho);
// «largas», tramas de más de 16 flancos; si CS sigue a 0 al terminar con más de 16 flancos (no sube entre tramas), y el
// ciclo de la primera y la última trama, para la frecuencia de muestreo.
struct Vigia { const char* n; double fmax,tmin; bool cs=1,ck=1; long ult=-1; int k=0; long tramas=0,cortas=0,rapidas=0,seguidas=0,largas=0; double fsclk=0; int64_t ini=-1,pri=-1;
  void step(bool ncs,bool nck){ if(cs&&!ncs){k=0;ult=-1;tramas++; if(ini>=0&&tmin>0&&(cyc-ini)<tmin*FCLK*0.999) seguidas++; ini=cyc; if(pri<0) pri=cyc;}
    if(!cs&&ck&&!nck){ k++; if(ult>=0){ double f=FCLK/(cyc-ult); if(f>fsclk) fsclk=f; if(f>fmax) rapidas++; } ult=cyc; }
    if(!cs&&ncs){ if(k<16) cortas++; else if(k>16) largas++; } cs=ncs; ck=nck; }
  void informe(FILE* f,long apagadas=0,int palabra=-1){ fprintf(f,"PROTO,%s,%ld,%ld,%ld,%.0f\nPROTOX,%s,%ld,%ld,%d,%lld,%lld,%ld,%d\n",n,tramas,cortas,rapidas,fsclk,
    n,seguidas,largas,(int)(!cs&&k>16),(long long)pri,(long long)ini,apagadas,palabra);} };
static Vigia v1{"AD1",20e6,1e-6}, v2{"DA2",30e6,0};
// CLS: bytes recibidos, bytes cortados por SS y SCK más rápido de lo que admite (625 kHz, margen prudente)
static Cls cl; static FILE* fc=nullptr; static long cl_ult=-1,cl_rap=0; static double cl_f=0; static bool cl_ck=0; static const double CLS_FMAX=625e3;   // margen prudente: el ATmega48 admite hasta fosc/4 como esclavo, pero el firmware no está documentado
// OLED: la imagen se escribe en oled.csv como mucho cada 0,2 ms (una pantalla entera son 512 bytes)
static Oled ol; static FILE* fo=nullptr; static long ol_ult=-1,ol_rap=0; static uint64_t ol_esc=0; static double ol_f=0; static bool ol_ck=0,ol_vis=0,ol_pend=0; static const double OLED_FMAX=10e6;
static void oled_informe(FILE* f){ if(C.ole[0]>=0||C.ole[2]>=0) fprintf(f,"PROTO,OLED,%ld,%ld,%ld,%.0f\nOLEDX,%ld,%ld,%ld\n",ol.bytes,ol.cortos,ol_rap,ol_f,ol.sin_vdd,ol.mal_on,ol.nosim); }
static void oled_escribe(){ static char a[1100]; char e[1100]; ol.imagen(e,ol_vis); int b=ol_vis|ol.contraste<<1; static int ab=-1;
  if(b!=ab||strcmp(a,e)){ ab=b; strcpy(a,e); fprintf(fo,"%lu,%d,%s\n",(unsigned long)cyc,b,e); } ol_pend=0; ol_esc=cyc; }
// HB5 y motor: velocidad (rpm del eje de salida) y ángulo en motor.csv cada 0,1 ms si cambian
static Motor mo; static FILE* fm=nullptr;
static void hb5_informe(FILE* f){ if(C.hb5[0]>=0||C.hb5[1]>=0) fprintf(f,"HB5X,%ld\n",mo.dir_en); }
static void cls_informe(FILE* f){ if(C.cls[0]>=0||C.cls[2]>=0) fprintf(f,"PROTO,CLS,%ld,%ld,%ld,%.0f\n",cl.bytes,cl.cortos,cl_rap,cl_f); }
static double fuente(int s,double seg){ return s<0?0 : s<2?C.g[s].v(seg) : s==2?da.vc:db.vc; }
static bool patilla(int n,unsigned d,bool reposo){ return C.pin[n]<0 ? reposo : (d>>C.pin[n])&1; }
// Devuelve si ha cambiado alguna entrada: solo entonces hace falta volver a evaluar el modelo.
static unsigned dcur;   // salidas de la FPGA en este ciclo (para el teclado, que une filas y columnas)
// KYPD: una fila vale 1 (pull-up) salvo que una tecla pulsada la una a una columna que la FPGA pone a 0
static int fila(int r,double ms){ for(int c=0;c<4;c++){ const double* k=C.kyp[r*4+c]; if(((ms>=k[0]&&ms<k[1])||(C.viv>>(8+r*4+c)&1))&&C.kcol[c]>=0&&!((dcur>>C.kcol[c])&1)) return 0; } return 1; }
// ENC: «pasos» detenciones repartidas en el giro programado, más las giradas a mano en «Continuo» (enq, en cuartos de detención); cada una, 4 cambios en cuadratura (A cambia antes que B en sentido horario)
static long enq=0; static uint64_t enq_t=0;
static int fase(double ms){ double a=C.gir[0],b=C.gir[1]; int n=(int)C.gir[2]; long p=ms<a||b<=a?0:ms>=b?4L*n:(long)std::floor((ms-a)/(b-a)*4*std::abs(n))*(n<0?-1:1); p+=enq; return (int)(((p%4)+4)%4); }
// Rebotes de los botones de la placa (opción «rebotes»): durante 0,4 ms tras pulsar o soltar, el contacto cambia de
// forma pseudoaleatoria cada 20 µs, cada vez con más probabilidad de quedarse en el estado nuevo. El Pmod BTN no rebota: filtra.
static bool rebota(double ms,double t0,double t1){ bool on=ms>=t0&&ms<t1; if(!C.reb||t1<=t0) return on;
  const double R=0.4; for(int k=0;k<2;k++){ double e=k?t1:t0; if(ms>=e&&ms<e+R){ unsigned n=(unsigned)((ms-e)*50)+(unsigned)(e*977);
      double u=((n*2654435761u)>>12&1023)/1024.0; bool nuevo=!k; return u<(ms-e)/R?nuevo:!nuevo; } }
  return on; }
// Periféricos de la placa (Nexys 4): LEDs, display de 8 dígitos y UART por USB en pines de la PL. Índices de LEE() (generado.h).
static struct { int baud=115200, nbt=0; double bt[8][2]={}; int nled=0, led[32]={}, seg[16], utx=-1, vga[14], hdmi=0, acl[2][3]={{-1,-1,-1},{-1,-1,-1}}; double sens[3]={0,0,25}; int aud[2]={-1,-1}, mic[2]={-1,-1}, micsrc=-1, tmp[3]={-1,-1,-1}; } P;
// Botones de la placa: los 4 primeros en vivo son los bits 0-3 de C.viv (como en la Zybo); el resto, los bits 25-28
static bool boton(int i,double ms){ bool v=i<4?(C.viv>>i&1):(C.viv>>(21+i)&1); return rebota(ms,P.bt[i][0],P.bt[i][1])||v; }
// UART RX: lo que escribe el terminal, a P.baud baudios (8N1, LSB primero), en reposo a 1
struct Urx { uint64_t ini[512]; uint8_t b[512]; int n=0,cur=0; double bitc=1;
  void pon(uint64_t c,const uint8_t* x,int k){ if(cur>=n){ n=cur=0; } uint64_t t0=c; if(n){ uint64_t f=ini[n-1]+(uint64_t)(10*bitc); if(f>t0) t0=f; }
    for(int j=0;j<k&&n<512;j++){ ini[n]=t0+(uint64_t)(j*10*bitc); b[n++]=x[j]; } }
  int nivel(uint64_t c){ while(cur<n&&c>=ini[cur]+(uint64_t)(10*bitc)) cur++; if(cur>=n||c<ini[cur]) return 1; int k=(int)((c-ini[cur])/bitc); return k==0?0:k<=8?(b[cur]>>(k-1))&1:1; } } urx;
// UART TX: decodifica lo que envía la FPGA, muestreando en el centro de cada bit; sin bit de parada a 1, error de trama
struct Utx { double bitc=1; int est=0,k=0,bits=0; uint64_t c0=0; bool ant=1; long bytes=0,errores=0;
  int step(uint64_t c,bool v){ int r=-1;
    if(!est){ if(ant&&!v){ est=1; c0=c; k=0; bits=0; } }
    else if(c>=c0+(uint64_t)((k+0.5)*bitc)){ if(k==0){ if(v) est=0; } else if(k<=8) bits|=v<<(k-1); else { est=0; if(v){ bytes++; r=bits; } else errores++; } k++; }
    ant=v; return r; } } utx;
// Teclado PS/2 (el USB de la Nexys llega a la FPGA como PS/2): el teclado da el reloj (12,5 kHz) y los datos;
// cada byte son 11 bits (0, 8 de datos con el de menos peso primero, paridad impar, 1). El dato cambia con el reloj
// a 1 y la FPGA lo lee en el flanco de bajada, a mitad de cada bit. En reposo, las dos líneas a 1.
struct Ps2 { uint64_t ini[512]; uint8_t b[512]; int n=0,cur=0; double bitc=1;
  void pon(uint64_t c,const uint8_t* x,int k){ if(cur>=n){ n=cur=0; } uint64_t t0=c; if(n){ uint64_t f=ini[n-1]+(uint64_t)(13*bitc); if(f>t0) t0=f; }
    for(int j=0;j<k&&n<512;j++){ ini[n]=t0+(uint64_t)(j*13*bitc); b[n++]=x[j]; } }
  int bit(uint64_t c,double& fr){ while(cur<n&&c>=ini[cur]+(uint64_t)(11*bitc)) cur++; if(cur>=n||c<ini[cur]) return -1; double q=(c-ini[cur])/bitc; int k=(int)q; fr=q-k;
    int par=1; for(int i=0;i<8;i++) par^=(b[cur]>>i)&1; return k==0?0:k<=8?(b[cur]>>(k-1))&1:k==9?par:1; }
  int reloj(uint64_t c){ double fr; int v=bit(c,fr); return v<0||fr<0.5; }
  int dato(uint64_t c){ double fr; int v=bit(c,fr); return v<0?1:v; } } ps2;
// Monitor VGA: reconstruye la imagen con HSYNC, VSYNC y RGB de 12 bits, con los tiempos de 640 x 480 a 60 Hz (pórticos
// traseros de 48 píxeles y 33 líneas). El píxel dura lo que mida la línea / 800, y se lee en su centro. La polaridad de
// cada sincronismo se deduce (el pulso es el nivel más corto). Cada fotograma va a vga_<n>.bin (640 x 480, 2 bytes por
// píxel, 0x0RGB) y una línea «n,ciclo» a vga.csv. Las medidas, a protocolo.txt.
// El fotograma es de 24 bits (3 bytes por píxel, R G B): la VGA de 12 bits se amplía (x17) y el HDMI va entero.
struct Vga { uint32_t fb[480][640]; uint64_t hcam=0,hfin=0,hlo=0,hhi=0,hini=0,hper=0,hpul=0; long linea=-1000000,lineas=0,vlo=0,vhi=0,vper=0,vpul=0,vlin=0;
  int lastx=-1,frames=0; bool hinv=false,vinv=false,prevh=1,prevv=1; double ppx=4;
  void step(uint64_t c,bool h,bool v,uint32_t rgb,FILE* idx){
    if(h!=prevh){ uint64_t d=c-hcam; hcam=c; if(prevh) hhi=d; else hlo=d; if(hlo&&hhi) hinv=hlo>hhi;
      if(prevh==hinv){ hfin=c; hpul=d; linea++; lastx=-1; vlin++; }          // acaba el pulso de HSYNC: empieza el pórtico trasero
      else { if(hini){ hper=c-hini; ppx=hper/800.0; } hini=c; }              // empieza el pulso: una línea entera desde el anterior
      prevh=h; }
    if(v!=prevv){ long d=vlin; vlin=0; if(prevv) vhi=d; else vlo=d; if(vlo&&vhi) vinv=vlo>vhi;
      if(prevv==vinv){ linea=-33; vpul=d; }                                   // acaba el pulso de VSYNC: 33 líneas de pórtico
      else { if(lineas>0) vuelca(c,idx); lineas=0; vper=vlo+vhi; }            // empieza el pulso: se guarda el fotograma
      prevv=v; }
    if(!hfin||linea<0||linea>=480) return;
    double rel=(c-hfin)/ppx-48; int x=(int)rel; if(rel<0||x>=640||x==lastx||rel-x<0.5) return;
    fb[linea][x]=rgb; lastx=x; if(x==639) lineas++; }
  void vuelca(uint64_t c,FILE* idx){ if(frames>=40) return; char n[64]; snprintf(n,64,"vga_%d.bin",frames); extern FILE* abre(const char*,const char*);
    static uint8_t px[480*640*3]; for(int i=0;i<480*640;i++){ uint32_t v=(&fb[0][0])[i]; px[3*i]=v>>16; px[3*i+1]=v>>8; px[3*i+2]=v; }
    if(FILE* f=abre(n,"wb")){ fwrite(px,1,sizeof px,f); fclose(f); fprintf(idx,"%d,%lu\n",frames,(unsigned long)c); fflush(idx); frames++; memset(fb,0,sizeof fb); } } };
static Vga* vga=nullptr;
// Monitor HDMI (rgb2dvi de Digilent): en cada flanco de subida de PixelClk lee vid_pData (R en 23:16, B en 15:8 y G en 7:0,
// como el IP), HSYNC, VSYNC y vid_pVDE. Coloca los píxeles con vid_pVDE, como un monitor DVI: la línea empieza al subir y
// acaba al bajar; un hueco sin vídeo de más de tres líneas empieza imagen nueva. Mide el reloj de píxel y los totales.
struct Hdmi { uint64_t ult=0,per=0,defin=0; long x=0,y=0,hcnt=0,htot=0,hact=0,vlin=0,vtot=0,vact=0; bool pde=0,phs=0,pvs=0,hecha=0,vde=0; int alto=0; bool pck=0;
  void step(uint64_t c,uint32_t dat,bool hs,bool vs,bool de,bool ck,Vga* m,FILE* idx){
    bool sube=ck&&!pck; if(ck&&pck){ if(++alto>64) sube=true; } else alto=0; pck=ck;     // PixelClk = reloj del sistema: cada ciclo es un píxel
    if(!sube) return;
    if(ult) per=c-ult; ult=c; hcnt++;
    if(hs&&!phs){ if(hcnt>1) htot=hcnt; hcnt=0; vlin++; } phs=hs;
    if(vs&&!pvs){ if(vlin>1) vtot=vlin; vlin=0; } pvs=vs;
    if(de){ vde=1;
      if(!pde){ x=0; if(defin&&per&&htot&&c-defin>(uint64_t)(3*htot*per)){ if(!hecha&&y>0) m->vuelca(c,idx); vact=y; y=0; hecha=0; } }
      if(x<640&&y<480) m->fb[y][x]=(dat&0xFF0000)|((dat&0xFF)<<8)|((dat>>8)&0xFF); x++; }
    else if(pde){ hact=x; y++; defin=c; if(y==480&&!hecha){ m->vuelca(c,idx); hecha=1; } }
    pde=de; } };
static Hdmi* hdmi=nullptr;
// Acelerómetros ADXL362: [0] el de la Nexys 4, [1] el Pmod ACL2. CS, SCLK y MOSI son índices de LEE(); la inclinación
// (grados) da la gravedad en cada eje. SCLK se mide entre flancos de subida con CS a 0.
static Adxl362 acl[2]; static bool hay_acl[2]; static long acl_rap[2]; static double acl_f[2]; static int64_t acl_ult[2]={-1,-1}; static bool acl_ck[2];
static void acl_g(){ const double r=M_PI/180; double x=P.sens[0]*r,y=P.sens[1]*r; for(auto& a:acl){ a.ax=std::sin(x); a.ay=std::sin(y); a.az=std::cos(x)*std::cos(y); a.temp=P.sens[2]; } }
// Audio de la Nexys 4: AUD_PWM pasa por un filtro paso bajo de 4.º orden (Butterworth, unos 15 kHz) hecho con dos filtros
// de variable de estado; AUD_SD a 0 apaga el amplificador. La salida se guarda a 48 kHz en audio.csv (ciclo, voltios).
struct Audio { double f,l1=0,b1=0,l2=0,b2=0; const double d1=1/0.5412,d2=1/1.3066; uint64_t per,sig; long n=0,on=0,tot=0,flancos=0; bool pp=0; double vmin=9,vmax=-1;
  Audio(){ f=2*std::sin(M_PI*15000/FCLK); per=(uint64_t)std::llround(FCLK/48000); sig=per; }
  void step(uint64_t c,bool pw,bool sd,FILE* fo){ double x=pw?3.3:0; l1+=f*b1; double h1=x-l1-d1*b1; b1+=f*h1; l2+=f*b2; double h2=l1-l2-d2*b2; b2+=f*h2;
    tot++; if(sd) on++; if(pw!=pp){ flancos++; pp=pw; }
    if(c>=sig){ sig+=per; double v=sd?l2:0; if(fo) fprintf(fo,"%lu,%.4f\n",(unsigned long)c,v); n++; if(v<vmin) vmin=v; if(v>vmax) vmax=v; } } };
// Micrófono MEMS (ADMP421) de la Nexys 4: salida PDM de un modulador sigma-delta de 2.º orden al ritmo de MIC_CLK. Con LRSEL a 0 el
// dato cambia al bajar el reloj (vale al subir); con LRSEL a 1, al revés. Oye el generador elegido (parte alterna, 1,65 V = fondo de escala).
struct Mic { bool ck=0,dat=0; double i1=0,i2=0; long fl=0; uint64_t ult=0; double fmin=1e12,fmax=0;
  void bit(double x){ if(x>0.9) x=0.9; if(x<-0.9) x=-0.9; double y=dat?1:-1; i1+=x-y; i2+=i1-y; dat=i2>=0; }
  void step(uint64_t c,bool nck,bool lr,double x){
    if(nck&&!ck){ fl++; if(ult){ double fr=FCLK/(double)(c-ult); if(fr<fmin) fmin=fr; if(fr>fmax) fmax=fr; } ult=c; if(lr) bit(x); }
    if(!nck&&ck&&!lr) bit(x);
    ck=nck; } };
// Sensor de temperatura ADT7420 (Nexys 4): SCL y SDA son niveles de la línea (LEE); tmp[2] es el pin inout de SDA, del que tira el sensor
static Adt7420* adt=nullptr; static bool adt_suelta=1,adt_ck=1; static int64_t adt_ult=-1; static double adt_f=0; static long adt_rap=0;
static Audio* aud=nullptr; static Mic* mic=nullptr; static FILE* fau=nullptr;
static void acl_informe(FILE* f){ for(int i=0;i<2;i++) if(hay_acl[i]){ const Adxl362& a=acl[i];
  fprintf(f,"ACL,%s,%ld,%ld,%ld,%.0f,%ld,%ld,%ld,%ld,%d\n",i?"ACL2":"ACL",a.bytes,a.cortos,acl_rap[i],acl_f[i],a.sin_medir,a.raras,a.modo_mal,a.leidos_id,(int)a.midiendo()); } }
static FILE *fled=nullptr,*f7=nullptr,*fu=nullptr,*fv=nullptr; static bool hay_leds,hay_seg,hay_utx,hay_vga; static unsigned led_pr=~0u;
static void uart_informe(FILE* f){ if(hay_utx) fprintf(f,"UARTX,%ld,%ld,%d\n",utx.bytes,utx.errores,P.baud);
  if(hdmi) fprintf(f,"HDMI,%d,%lu,%ld,%ld,%ld,%ld,%d\n",vga->frames,(unsigned long)hdmi->per,hdmi->htot,hdmi->hact,hdmi->vtot,hdmi->vact?hdmi->vact:hdmi->y,(int)hdmi->vde);
  acl_informe(f);
  if(adt) fprintf(f,"ADT,%ld,%ld,%ld,%ld,%ld,%d,%ld,%.0f,%d\n",adt->starts,adt->stops,adt->bytes,adt->nack,adt->leidas,adt->mala,adt_rap,adt_f,P.tmp[2]);
  if(aud) fprintf(f,"AUDIO,%ld,%ld,%ld,%ld,%.3f,%.3f\n",aud->n,aud->on,aud->tot,aud->flancos,aud->n?aud->vmin:0,aud->n?aud->vmax:0);
  if(mic) fprintf(f,"MIC,%ld,%.0f,%.0f,%d\n",mic->fl,mic->fl>1?mic->fmin:0,mic->fmax,P.micsrc);
  if(!hdmi&&hay_vga) fprintf(f,"VGA,%d,%lu,%lu,%ld,%ld,%d,%d\n",vga->frames,(unsigned long)vga->hper,(unsigned long)vga->hpul,vga->vper,vga->vpul,(int)vga->hinv,(int)vga->vinv); }
// Display: segmentos y ánodos activos a 0. Cada dígito muestra el dibujo que ha durado más mientras su ánodo estaba a 0
// (ventanas de 1 ms); se apaga si su ánodo no baja en 50 ms. seg7.csv se escribe como mucho cada 0,2 ms.
static int s7_lat[8],s7_cur[8],s7_pr[8]={-1,-1,-1,-1,-1,-1,-1,-1}; static long s7_run[8],s7_best[8]; static uint64_t s7_ult[8],s7_ven[8],s7_esc=0; static bool s7_act[8];
static void seg7(){ int s=0; for(int j=0;j<8;j++) if(P.seg[j]>=0&&!LEE(P.seg[j])) s|=1<<j;
  for(int i=0;i<8;i++){ bool a=P.seg[8+i]>=0&&!LEE(P.seg[8+i]); if(!a){ s7_act[i]=0; continue; }
    if(!s7_act[i]||cyc-s7_ven[i]>(uint64_t)(FCLK*1e-3)){ s7_act[i]=1; s7_ven[i]=cyc; s7_best[i]=0; s7_cur[i]=-1; }
    if(s!=s7_cur[i]){ s7_cur[i]=s; s7_run[i]=0; } if(++s7_run[i]>s7_best[i]){ s7_best[i]=s7_run[i]; s7_lat[i]=s; } s7_ult[i]=cyc; } }
static void seg7_escribe(bool forzar){ int e[8]; bool cam=false; for(int i=0;i<8;i++){ e[i]=s7_ult[i]&&cyc-s7_ult[i]<(uint64_t)(FCLK*0.05)?s7_lat[i]:0; cam|=e[i]!=s7_pr[i]; }
  if(cam&&(forzar||cyc-s7_esc>=(uint64_t)(FCLK*2e-4))){ fprintf(f7,"%lu",(unsigned long)cyc); for(int i=0;i<8;i++){ s7_pr[i]=e[i]; fprintf(f7,",%d",e[i]); } fprintf(f7,"\n"); s7_esc=cyc; } }
// Salidas de los Pmod SWT (20-23), BTN (24-27) y ENC (34-37), las lea o no la FPGA
static int pmodv(int o,double ms){ if(o>=20&&o<=23) return (C.psw>>(o-20))&1; if(o>=24&&o<=27) return (ms>=C.pbtn[o-24][0]&&ms<C.pbtn[o-24][1])||(C.viv>>(o-20)&1);
  if(o==34){ int f=fase(ms); return f==0||f==3; } if(o==35) return fase(ms)<=1; if(o==36) return (ms>=C.ebtn[0]&&ms<C.ebtn[1])||(C.viv>>24&1); return C.esw; }
// pmods.csv: «ciclo,máscara» con bits 0-3 SW1-SW4 del Pmod SWT, 4-7 BTN0-BTN3 del Pmod BTN y 8-11 A, B, BTN y SWT del ENC (para el osciloscopio)
static FILE* fpm=nullptr; static unsigned pm_pr=~0u;
static int entv[256]; static bool entradas(double s){ double ms=s*1e3; bool cambia=false;
  for(int i=0;i<C.nent;i++){ int o=C.ent[i][1],v=0; if(o>=1&&o<=4) v=(C.sw>>(o-1))&1; else if(o>=5&&o<=8) v=rebota(ms,C.btn[o-5][0],C.btn[o-5][1])||(C.viv>>(o-5)&1); else if(o==10) v=a0.sd; else if(o==11) v=a1.sd; else if((o>=20&&o<=27)||(o>=34&&o<=37)) v=pmodv(o,ms); else if(o>=30&&o<=33) v=fila(33-o,ms);
    else if(o==40) v=0; else if(o==44) v=mo.sa(); else if(o==45) v=mo.sb();
    else if(o>=100&&o<116) v=(C.sw>>(o-100))&1; else if(o>=120&&o<128) v=boton(o-120,ms); else if(o>=140&&o<148) v=!boton(o-140,ms); else if(o==160) v=urx.nivel(cyc); else if(o==161) v=ps2.reloj(cyc); else if(o==162) v=ps2.dato(cyc); else if(o==163) v=acl[0].so; else if(o==164) v=acl[0].irq(1); else if(o==165) v=acl[0].irq(2); else if(o==166) v=mic&&mic->dat; else if(o==48) v=acl[1].so; else if(o==50) v=acl[1].irq(2); else if(o==51) v=acl[1].irq(1); if(v!=entv[i]){ entv[i]=v; cambia=true; } ENTRADA(C.ent[i][0],v); } return cambia; }
static bool hay_ad1, hay_da2, hay_cls, hay_oled, hay_hb5;   // los modelos de los Pmod solo se calculan si les llega alguna señal
static void ev(){ t->eval();
  if(t->zl_clk&&t->zl_rst_n){ cyc++; double s=cyc/FCLK; unsigned d=DIGITALES(); dcur=d;
    if(hay_da2){ bool sy=patilla(2,d,1),ck=patilla(3,d,1); da.step(sy,ck,patilla(4,d,0),1/FCLK,VDD,C.real?0:-1); db.step(sy,ck,patilla(5,d,0),1/FCLK,VDD,C.real?1:-1); v2.step(sy,ck); }
    if(hay_ad1){ bool cs=patilla(0,d,1),ck=patilla(1,d,1); a0.step(cs,ck,fuente(C.src[0],s),VDD,1/FCLK,C.real?&r0:nullptr); a1.step(cs,ck,fuente(C.src[1],s),VDD,1/FCLK,C.real?&r1:nullptr); v1.step(cs,ck); }
    if(hay_cls){ bool ss=C.cls[0]<0?1:(d>>C.cls[0])&1, ck=C.cls[2]<0?0:(d>>C.cls[2])&1;
      if(!ss&&!cl_ck&&ck){ if(cl_ult>=0){ double f=FCLK/(cyc-cl_ult); if(f>cl_f) cl_f=f; if(f>CLS_FMAX) cl_rap++; } cl_ult=cyc; } if(ss) cl_ult=-1; cl_ck=ck;
      cl.step(ss,ck,C.cls[1]<0?0:(d>>C.cls[1])&1);
      if(cl.cambio){ cl.cambio=0; static char a[80]; static int ab=-1; char e[80]; cl.estado(e); int b=cl.banderas(); if(b!=ab||strcmp(a,e)){ ab=b; strcpy(a,e); fprintf(fc,"%lu,%d,%s\n",(unsigned long)cyc,b,e); } } }
    if(hay_oled){ auto P=[&](int i,bool r){ return C.ole[i]<0?r:(bool)((d>>C.ole[i])&1); };
      bool cs=P(0,1),ck=P(2,0),vdd=!P(6,1),pan=!P(5,1);
      if(!cs&&!ol_ck&&ck){ if(ol_ult>=0){ double f=FCLK/(cyc-ol_ult); if(f>ol_f) ol_f=f; if(f>OLED_FMAX) ol_rap++; } ol_ult=cyc; } if(cs) ol_ult=-1; ol_ck=ck;
      if(!P(4,1)) ol.reinicia(); else ol.step(cs,ck,P(1,0),P(3,0),vdd,pan);
      bool vis=ol.visible(vdd,pan); if(vis!=ol_vis){ ol_vis=vis; ol.cambio=1; }
      if(ol.cambio){ ol.cambio=0; ol_pend=1; }
      if(ol_pend&&(ol_esc==0||cyc-ol_esc>=(uint64_t)(FCLK*2e-4))) oled_escribe(); }
    if(hay_hb5){ mo.step(C.hb5[0]<0?0:(d>>C.hb5[0])&1, C.hb5[1]<0?0:(d>>C.hb5[1])&1, 1/FCLK);
      static uint64_t paso=(uint64_t)(FCLK*1e-4); static int r0=1<<30,g0=-1;
      if(cyc%paso==0||cyc==1){ int r=(int)std::lround(mo.rpm()*10),g=(int)std::lround(mo.grados()*10)%3600; if(r!=r0||g!=g0){ r0=r; g0=g; fprintf(fm,"%lu,%d,%d\n",(unsigned long)cyc,r,g); } } }
    if(hay_leds){ unsigned m=0; for(int j=0;j<P.nled;j++) if(P.led[j]>=0&&LEE(P.led[j])) m|=1u<<j; if(m!=led_pr){ led_pr=m; fprintf(fled,"%lu,%u\n",(unsigned long)cyc,m); } }
    if(hay_seg){ seg7(); if((cyc&63)==0) seg7_escribe(false); }
    if(hay_utx){ int c=utx.step(cyc,LEE(P.utx)); if(c>=0) fprintf(fu,"%d,%.9f\n",c,cyc/FCLK); }
    if(hay_vga){ unsigned rgb=0; for(int j=0;j<12;j++) if(P.vga[j]>=0&&LEE(P.vga[j])) rgb|=1u<<(j<4?8+j:j<8?j:j-8); /* 0x0RGB: rojo arriba, azul abajo */ vga->step(cyc,P.vga[12]<0||LEE(P.vga[12]),P.vga[13]<0||LEE(P.vga[13]),(rgb>>8&15)*0x110000u+(rgb>>4&15)*0x1100u+(rgb&15)*0x11u,fv); }
    for(int i=0;i<2;i++) if(hay_acl[i]){ const int* q=P.acl[i]; bool cs=q[0]<0||LEE(q[0]),ck=q[1]>=0&&LEE(q[1]);
      if(!cs&&!acl_ck[i]&&ck){ if(acl_ult[i]>=0){ double f=FCLK/(cyc-acl_ult[i]); if(f>acl_f[i]) acl_f[i]=f; if(f>8.2e6) acl_rap[i]++; } acl_ult[i]=cyc; } if(cs) acl_ult[i]=-1; acl_ck[i]=ck;
      acl[i].step(cs,ck,q[2]>=0&&LEE(q[2])); if((cyc&1023)==0) acl[i].actualiza(); }
    if(adt){ bool ck=P.tmp[0]<0||LEE(P.tmp[0]); adt->step(ck,P.tmp[1]<0||LEE(P.tmp[1]));
      if(ck&&!adt_ck){ if(adt_ult>=0){ double f=FCLK/(double)(cyc-adt_ult); if(f>adt_f) adt_f=f; if(f>408e3) adt_rap++; } adt_ult=cyc; } adt_ck=ck;
      if(adt->fase==Adt7420::LIBRE) adt_ult=-1;
      bool su=!adt->pull; if(su!=adt_suelta){ adt_suelta=su; TIRA(P.tmp[2],su); t->eval(); } }
    if(aud) aud->step(cyc,P.aud[0]>=0&&LEE(P.aud[0]),P.aud[1]<0||LEE(P.aud[1]),fau);
    if(mic){ double x=0; if(P.micsrc==0||P.micsrc==1) x=(C.g[P.micsrc].v(s)-C.g[P.micsrc].o)/1.65; mic->step(cyc,LEE(P.mic[0]),P.mic[1]>=0&&LEE(P.mic[1]),x); }
#if HAY_HDMI
    if(hdmi){ uint32_t dat; bool hs,vs,de,ck; HDMI_V(t,dat,hs,vs,de,ck); hdmi->step(cyc,dat,hs,vs,de,ck,vga,fv); }
#endif
    if(enq!=4L*C.envd&&cyc-enq_t>=(uint64_t)(FCLK*5e-5)){ enq+=enq<4L*C.envd?1:-1; enq_t=cyc; }
    { double ms=s*1e3; unsigned m=0; for(int o=20;o<=27;o++) m|=(unsigned)pmodv(o,ms)<<(o-20); for(int o=34;o<=37;o++) m|=(unsigned)pmodv(o,ms)<<(o-26);
      if(m!=pm_pr){ pm_pr=m; fprintf(fpm,"%lu,%u\n",(unsigned long)cyc,m); } }
    if(entradas(s)) t->eval();
    d=DIGITALES()|(unsigned)a0.sd<<NDIG|(unsigned)a1.sd<<(NDIG+1); if(d!=prev){ prev=d; fprintf(fd,"%lu,%u\n",(unsigned long)cyc,d); }
    static double pa=-1,pb=-1; if(da.v!=pa||db.v!=pb){ pa=da.v; pb=db.v; fprintf(fa,"%lu,%.5f,%.5f\n",(unsigned long)cyc,pa,pb); }
    for(int k=0;k<NILA;k++){ uint64_t v=ILA_V(t,k); if(v!=ilap[k]||cyc==1){ ilap[k]=v; fprintf(fi,"%lu,%d,%llx\n",(unsigned long)cyc,k,(unsigned long long)v); } }
    if((cyc&255)==0){ fflush(fpm); fflush(fd); fflush(fa); fflush(fi); fflush(fx); if(fc) fflush(fc); if(fo) fflush(fo); if(fm) fflush(fm); if(fled) fflush(fled); if(f7) fflush(f7); if(fu) fflush(fu); if(fau) fflush(fau); }
    if(cyc%2500==0){ vivo(); rewind(fl); v1.informe(fl); v2.informe(fl,da.apagadas+db.apagadas,da.palabra>=0?da.palabra:db.palabra); cls_informe(fl); oled_informe(fl); hb5_informe(fl); uart_informe(fl); fprintf(fl,"CICLOS,%lu\n",(unsigned long)cyc); fflush(fl); } }
#ifndef SOLO
  if(ag) ag->handleInterrupts();
#endif
  }
#ifndef SOLO
struct Maestro : AxiLite {
  Bus* busca(uint64_t& a){ for(int i=0;i<nbus;i++) if((a&~0xFFFFull)==mapa[i].base){ a&=0xFFFF; return &mapa[i]; } return nullptr; }
  void espera(uint8_t* s,const char* m){ int n=0; while(!*s){ tick(true,1); if(++n>2000) throw m; } }
  void write(int w,uint64_t a,uint64_t v) override { uint64_t a0=a; Bus* b=busca(a); if(!b) throw "SIN_IP";
    *b->wstrb=(1<<w)-1; *b->awaddr=a; *b->wdata=(uint32_t)v; *b->awvalid=1; *b->wvalid=1; t->eval(); int n=0;
    // eval: el ready puede depender de valid sin registrar. Dirección y dato se pueden aceptar en ciclos distintos.
    while(*b->awvalid||*b->wvalid){ bool aw=*b->awvalid&&*b->awready,wd=*b->wvalid&&*b->wready; tick(true,1); if(aw) *b->awvalid=0; if(wd) *b->wvalid=0; if(++n>2000) throw "AXI_ESCRITURA"; }
    *b->wstrb=0; *b->bready=1; t->eval(); espera(b->bvalid,"AXI_ESCRITURA"); tick(true,1); *b->bready=0;
    fprintf(fx,"%lu,W,%llx,%llx\n",(unsigned long)cyc,(unsigned long long)a0,(unsigned long long)(uint32_t)v); }
  uint64_t read(int,uint64_t a) override { uint64_t a0=a; Bus* b=busca(a); if(!b) throw "SIN_IP";
    *b->araddr=a; *b->arvalid=1; t->eval(); espera(b->arready,"AXI_LECTURA"); tick(true,1); *b->arvalid=0; *b->rready=1; t->eval();
    espera(b->rvalid,"AXI_LECTURA"); uint64_t r=*b->rdata; tick(true,1); *b->rready=0;
    fprintf(fx,"%lu,R,%llx,%llx\n",(unsigned long)cyc,(unsigned long long)a0,(unsigned long long)(uint32_t)r); return r; } };
#endif
FILE* abre(const char* n,const char* m){ char p[1024]; snprintf(p,1024,"%s/%s",getenv("SALIDA"),n); return fopen(p,m); }
static void vivo(){ char p[1024]; snprintf(p,1024,"%s/vivo.txt",getenv("SALIDA")); struct stat st; if(stat(p,&st)) return;
  if(st.st_mtim.tv_sec==vt.tv_sec&&st.st_mtim.tv_nsec==vt.tv_nsec) return; vt=st.st_mtim; FILE* f=fopen(p,"r"); if(!f) return;
  int sw,b[4]; Canal g[2]; bool ok=fscanf(f,"%d %d %d %d %d",&sw,b,b+1,b+2,b+3)==5; for(auto& x:g) ok&=fscanf(f,"%d %lf %lf %lf %lf %lf",&x.forma,&x.f,&x.a,&x.o,&x.d,&x.ph)==6; int psw,esw; unsigned vm; bool hp=fscanf(f,"%d",&psw)==1, he=hp&&fscanf(f,"%d",&esw)==1, hv=he&&fscanf(f,"%u",&vm)==1; double s3[3]; bool hs=hv&&fscanf(f,"%lf %lf %lf",s3,s3+1,s3+2)==3; int ms_=-1; bool hm=hs&&fscanf(f,"%d",&ms_)==1; int ed=0; bool hg=hm&&fscanf(f,"%d",&ed)==1; int re_=0; bool hr=hg&&fscanf(f,"%d",&re_)==1; fclose(f);
  if(ok&&hs){ for(int i=0;i<3;i++) P.sens[i]=s3[i]; acl_g(); if(adt&&adt->temp!=P.sens[2]){ adt->temp=P.sens[2]; adt->actualiza(); } } if(ok&&hm&&ms_>=-1&&ms_<=1) P.micsrc=ms_;
  if(ok){ C.sw=sw&0xFFFF; C.g[0]=g[0]; C.g[1]=g[1]; if(hp) C.psw=psw&15; if(he) C.esw=esw&1; C.viv=hv?vm:0; if(hg&&ed>-100000&&ed<100000) C.envd=ed; if(hr) C.real=re_&1; } }
static void arranca(){
  for(int& x:P.seg) x=-1; for(int& x:P.vga) x=-1;
  fpm=abre("pmods.csv","w"); fd=abre("digital.csv","w"); fa=abre("analogico.csv","w"); fl=abre("protocolo.txt","w"); fi=abre("ila.csv","w"); fx=abre("axi.csv","w");
  if(FILE* c=abre("conf.txt","r")){ bool ok=true; auto I=[&](int& x){ ok&=fscanf(c,"%d",&x)==1; }; auto D=[&](double& x){ ok&=fscanf(c,"%lf",&x)==1; };
    for(auto& g:C.g){ I(g.forma); D(g.f); D(g.a); D(g.o); D(g.d); D(g.ph); } I(C.src[0]); I(C.src[1]); I(C.sw); for(auto& b:C.btn){ D(b[0]); D(b[1]); } for(int& p:C.pin) I(p);
    I(C.nent); if(C.nent>256) C.nent=256; if(C.nent<0) C.nent=0; for(int i=0;i<C.nent;i++){ I(C.ent[i][0]); I(C.ent[i][1]); } I(C.psw); for(auto& b:C.pbtn){ D(b[0]); D(b[1]); } for(int& x:C.kcol) I(x); for(auto& k:C.kyp){ D(k[0]); D(k[1]); } for(double& x:C.gir) D(x); D(C.ebtn[0]); D(C.ebtn[1]); I(C.esw); for(int& x:C.cls) I(x); for(int& x:C.ole) I(x); for(int& x:C.hb5) I(x); if(!ok) fprintf(stderr,"conf.txt incompleto\n"); if(fscanf(c,"%d",&C.reb)!=1) C.reb=0;
    // placa: baudios, botones (inicio y fin en ms), LEDs, display (A-G, punto, AN0-AN7) y UART TX, como índices de LEE()
    auto J=[&](int& x){ return fscanf(c,"%d",&x)==1; };
    if(J(P.baud)&&J(P.nbt)){ if(P.nbt>8||P.nbt<0) P.nbt=0; for(int i=0;i<P.nbt;i++) if(fscanf(c,"%lf %lf",&P.bt[i][0],&P.bt[i][1])!=2) break;
      if(J(P.nled)){ if(P.nled>32||P.nled<0) P.nled=0; for(int i=0;i<P.nled;i++) J(P.led[i]); } for(int& x:P.seg) J(x); J(P.utx); for(int& x:P.vga) if(!J(x)) break; J(P.hdmi); for(auto& a:P.acl) for(int& x:a) J(x); for(double& x:P.sens) if(fscanf(c,"%lf",&x)!=1) break; for(int& x:P.aud) J(x); for(int& x:P.mic) J(x); J(P.micsrc); for(int& x:P.tmp) J(x); if(!J(C.real)) C.real=0; }
    fclose(c); }
  for(int& x:entv) x=-1; hay_ad1=C.pin[0]>=0||C.pin[1]>=0; hay_da2=C.pin[2]>=0||C.pin[3]>=0||C.pin[4]>=0||C.pin[5]>=0;
  hay_cls=C.cls[0]>=0||C.cls[2]>=0; if(hay_cls) fc=abre("cls.csv","w");
  hay_oled=C.ole[0]>=0||C.ole[2]>=0; if(hay_oled) fo=abre("oled.csv","w");
  hay_hb5=C.hb5[0]>=0||C.hb5[1]>=0; if(hay_hb5) fm=abre("motor.csv","w");
  if(P.baud<300) P.baud=115200; urx.bitc=utx.bitc=FCLK/P.baud; ps2.bitc=FCLK/12500;
  hay_vga=P.vga[12]>=0&&P.vga[13]>=0; if(hay_vga){ vga=new Vga(); vga->ppx=FCLK/25e6; fv=abre("vga.csv","w"); }
#if HAY_HDMI
  if(P.hdmi&&!hay_vga){ vga=new Vga(); hdmi=new Hdmi(); fv=abre("vga.csv","w"); }
#endif
  for(int i=0;i<2;i++) hay_acl[i]=P.acl[i][0]>=0||P.acl[i][1]>=0; acl_g();
  if(P.tmp[1]>=0){ adt=new Adt7420(); adt->temp=P.sens[2]; adt->actualiza(); }
  if(P.aud[0]>=0){ aud=new Audio(); fau=abre("audio.csv","w"); } if(P.mic[0]>=0) mic=new Mic();
  hay_leds=false; for(int j=0;j<P.nled;j++) hay_leds|=P.led[j]>=0; if(hay_leds) fled=abre("leds.csv","w");
  hay_seg=false; for(int i=8;i<16;i++) hay_seg|=P.seg[i]>=0; if(hay_seg) f7=abre("seg7.csv","w");
  hay_utx=P.utx>=0; if(hay_utx) fu=abre("uart_t.txt","w");
  t=new Vsistema; BIDIR_INI(); entradas(0); MAPA(); }
#ifndef SOLO
RenodeAgent* Init(){ arranca();
  static uint8_t d8[8]; static uint64_t d64[4]; auto* b=new Maestro; b->clk=&t->zl_clk; b->rst=&t->zl_rst_n;
  b->awvalid=d8; b->awready=d8; b->wstrb=d8; b->wvalid=d8; b->wready=d8; b->bresp=d8; b->bvalid=d8; b->bready=d8; b->arvalid=d8; b->arready=d8; b->rresp=d8; b->rvalid=d8; b->rready=d8;
  b->awaddr=d64; b->wdata=d64+1; b->araddr=d64+2; b->rdata=d64+3; b->evaluateModel=&ev;
  auto* a=new RenodeAgent; a->addBus(b); a->connectNative(); IRQS(a); ag=a; return a; }
#endif
#ifdef SOLO
// Órdenes por la entrada estándar: «run <ciclos> <fichero>» avanza y escribe en el fichero el tiempo simulado (como la marca de Renode); «quit» termina.
static void vuelca(){ if(ol_pend) oled_escribe(); if(hay_seg) seg7_escribe(true); if(fled) fflush(fled); if(f7) fflush(f7); if(fu) fflush(fu); if(fo) fflush(fo); if(fm) fflush(fm); fflush(fpm); fflush(fd); fflush(fa); fflush(fi); fflush(fx); if(fc) fflush(fc); rewind(fl); v1.informe(fl); v2.informe(fl,da.apagadas+db.apagadas,da.palabra>=0?da.palabra:db.palabra); cls_informe(fl); oled_informe(fl); hb5_informe(fl); uart_informe(fl); fprintf(fl,"CICLOS,%lu\n",(unsigned long)cyc); fflush(fl); }
static void ciclo(){ t->zl_clk=1; ev(); t->zl_clk=0; ev(); }
int main(){ arranca();
  t->zl_rst_n=0; ciclo(); ciclo(); t->zl_rst_n=1; ciclo();      // como AxiLite::reset de Renode
  char l[4096], m[4000]; unsigned long long n; uint64_t meta=cyc;
  while(fgets(l,sizeof l,stdin)){
    if(sscanf(l,"run %llu %3999s",&n,m)==2){ vivo(); meta+=n; while(cyc<meta) ciclo(); vuelca();
      char tmp[4100]; snprintf(tmp,sizeof tmp,"%s.tmp",m); if(FILE* f=fopen(tmp,"w")){ fprintf(f,"%.9f",cyc/FCLK); fclose(f); rename(tmp,m); } }
    else if(sscanf(l,"rx %llu %3999s",&n,m)==2){ uint8_t b[512]; int k=0; for(char* q=m;q[0]&&q[1]&&k<512;q+=2){ unsigned v; if(sscanf(q,"%2x",&v)!=1) break; b[k++]=(uint8_t)v; } urx.pon(cyc+n,b,k); }   // texto del terminal: «rx <ciclos desde ahora> <hex>»
    else if(sscanf(l,"ps2 %llu %3999s",&n,m)==2){ uint8_t b[512]; int k=0; for(char* q=m;q[0]&&q[1]&&k<512;q+=2){ unsigned v; if(sscanf(q,"%2x",&v)!=1) break; b[k++]=(uint8_t)v; } ps2.pon(cyc+n,b,k); }   // teclado: «ps2 <ciclos desde ahora> <hex>» (códigos del set 2)
    else if(!strncmp(l,"quit",4)) break; }
  vuelca(); t->final(); return 0; }
#endif
