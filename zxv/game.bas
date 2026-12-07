10 REM MIT License, Copyright (c) 2025 Cronomantic
11 REM Una aventura de GAC convertida a BASIC por reGAC. Esta parte es la
12 REM misma en todas; la de cada aventura empieza en la linea 4500.
13 REM La memoria es poca: lo que cabe en un caracter va en una cadena.
14 REM Las variables de un FOR no se repiten entre procedimientos que se llaman.
20 RESTORE 4500: READ a$,g$,lc,ti,p$,lg,sc: LOAD a$ CODE 40000
30 POKE 23606,64: POKE 23607,155: POKE 23675,64: POKE 23676,159
50 DIM j$(256): FOR i=1 TO LEN p$: LET j$(CODE p$(i)+1)="1": NEXT i
60 READ ns: DIM s$(ns+1,16): DIM x(ns+1): FOR i=1 TO ns: READ u$: LET s$(i)=u$: LET x(i)=LEN u$: NEXT i
70 READ nv,ml: DIM v$(nv+1,ml): DIM c$(nv+1): DIM d$(nv+1): DIM y(5): FOR i=1 TO 5: READ y(i): NEXT i
80 FOR i=1 TO nv: READ u$,r: LET v$(i)=u$: LET c$(i)=CHR$ r: LET d$(i)=CHR$ LEN u$: NEXT i
90 READ no,mo: DIM o(mo+1): DIM h(mo+1): FOR i=1 TO mo+1: LET h(i)=-1: NEXT i
100 DIM u(no+1): FOR i=1 TO no: READ u(i),r,w: LET h(u(i)+1)=r: LET o(u(i)+1)=w: NEXT i
110 READ nr,ne,nb,mr: DIM p(nr+1): DIM a(nr+1): DIM b(nr+1): DIM r(mr+1): DIM i(2*nb+2): DIM e$(ne+1): DIM t(ne+1): LET e=0: LET k=0
130 FOR i=1 TO nr: READ c,w,f: LET p(i)=w: LET a(i)=e+1: LET b(i)=f: GO SUB 290: FOR y=1 TO f: LET e=e+1: READ r,t(e): LET e$(e)=CHR$ r: NEXT y: NEXT i
140 DIM q$(256): READ nm: FOR i=1 TO nm: READ r: LET q$(r+1)="1": NEXT i: READ nz
145 PROC laminas(41024): REM despues de los READ: lee su propia tabla con RESTORE
150 DIM m$(256): DIM n(129): LET m$(2)="1": LET mw=250: LET wt=0: LET gr=1: LET ov=0
160 LET vb=0: LET n1=0: LET n2=0: LET av=0: LET ol=0: LET l$="": LET lp=1: LET z$="": LET zp=1
170 IF ti=0 THEN LET ti=7
180 BORDER 0: INK 7: PAPER 0: BRIGHT 0: CLS
190 LET tt=16: LET cx=0: LET cy=16: LET ta=ti: LET nk=0: LET hs=0: LET am=0: LET hg=0: LET w$=""
200 IF lg THEN OPEN #4,"salida.txt" OUT
210 IF sc THEN OPEN #5,"ordenes.txt" IN
215 POKE 23659,0: REM las 24 filas son del programa; CLS, OPEN e INPUT lo devuelven a 2
220 PROC describe(lc): GO TO 300
225 REM GET, DROP, BRIN y FIND, con las negativas del original en su orden
230 DEF PROC coge(x)
231 LOCAL xi
232 LET xi=(x AND x>0 AND x<=mo)+1
233 IF h(xi)<0 THEN PROC niega(247): GO TO 238
234 IF o(xi)=255 THEN PROC niega(245): GO TO 238
235 IF o(xi)<>lc THEN PROC niega(247): GO TO 238
236 IF wt+h(xi)>=mw THEN PROC niega(248): GO TO 238
237 LET wt=wt+h(xi): LET o(xi)=255
238 END PROC
240 DEF PROC deja(x)
241 LOCAL xi
242 LET xi=(x AND x>0 AND x<=mo)+1
243 IF h(xi)<0 OR o(xi)<>255 THEN PROC niega(246): GO TO 245
244 LET o(xi)=lc: LET wt=wt-h(xi)
245 END PROC
250 DEF PROC trae(x)
251 LOCAL xi
252 LET xi=(x AND x>0 AND x<=mo)+1
253 IF h(xi)<0 THEN GO TO 257
254 IF o(xi)=255 THEN PROC niega(245): GO TO 257
255 IF o(xi)=0 THEN PROC niega(252): GO TO 257
256 LET o(xi)=lc
257 END PROC
260 DEF PROC encuentra(x)
261 LOCAL xi
262 LET xi=(x AND x>0 AND x<=mo)+1
263 IF h(xi)<0 OR o(xi)=255 THEN GO TO 266
264 IF o(xi)=0 THEN PROC niega(252): GO TO 266
265 LET lc=o(xi): PROC describe(lc)
266 END PROC
270 REM SWAP: cada uno va donde estaba el otro, si existen los dos
271 DEF PROC cambia(x,r)
272 LOCAL xi,ri,w
273 LET xi=(x AND x>0 AND x<=mo)+1: LET ri=(r AND r>0 AND r<=mo)+1
274 IF h(xi)<0 OR h(ri)<0 THEN GO TO 276
275 LET w=o(xi): LET o(xi)=o(ri): LET o(ri)=w
276 END PROC
280 REM Una sala por su numero: las de hasta mr en r(), las de numero mayor en i()
281 DEF PROC sitio(r)
282 LET ri=0: IF r>=0 AND r<=mr THEN LET ri=r(r+1): GO TO 285
283 FOR y=1 TO nb: IF i(2*y-1)=r THEN LET ri=i(2*y): LET y=nb
284 NEXT y
285 END PROC
290 IF c<=255 THEN LET r(c+1)=i: RETURN
291 LET k=k+1: LET i(2*k-1)=c: LET i(2*k)=i: RETURN
300 REM El turno: la tabla alta, se cuenta, se pregunta, las salidas, la de la sala y la baja
310 LET dn=0: LET it=0: PROC alta(0): IF ov THEN GO TO 450
320 IF n(127)<255 THEN LET n(127)=n(127)+1: GO TO 340
330 IF n(128)<255 THEN LET n(128)=n(128)+1: LET n(127)=0
340 IF lp<=LEN l$ THEN GO TO 360
350 PROC empieza: PROC di(240): PROC lee: IF ov THEN GO TO 450
355 IF l$="" THEN GO TO 340
360 PROC orden: IF o$="" THEN GO TO 340
370 PROC entiende
380 LET mv=0: PROC salida: IF mv THEN GO TO 310
390 LET dn=0: LET it=0: PROC local(0): LET an=it: IF ov THEN GO TO 450
400 IF dn THEN GO TO 310
410 LET dn=0: LET it=0: PROC baja(0): LET an=an OR it: IF ov THEN GO TO 450
420 IF dn OR an THEN GO TO 310
430 IF vb OR n1 THEN PROC di(241): GO TO 310
440 PROC di(242): GO TO 310
450 REM Se acabo: la puntuacion, si la aventura no dice que no
460 IF m$(4)<>"1" THEN PROC linea: PROC di(249): PROC numero(n(1)): PROC di(250): PROC numero(n(128)*256+n(127)): PROC di(255): PROC linea
470 IF lg THEN CLOSE #4: OPEN #4,"fin.txt" OUT: PRINT #4;"fin ";FREE: CLOSE #4
480 IF sc=0 THEN PAUSE 0
490 POKE 23606,0: POKE 23607,60: POKE 23675,88: POKE 23676,255: STOP
500 REM Una sala: su lamina, su descripcion y lo que hay en ella
510 DEF PROC describe(r)
520 LOCAL ri,hy
530 IF m$(2)<>"1" AND m$(3)<>"1" THEN PROC limpia: PROC di(251): GO TO 600
540 IF gr AND lg AND cx THEN PRINT #4: REM en salida.txt, la vuelta a la columna 0
541 IF gr THEN LET cx=0
550 PROC sitio(r): IF ri=0 THEN GO TO 600
560 IF p(ri)=0 AND gr THEN LET tt=0
570 IF p(ri)>0 AND gr THEN PROC ventana: PROC dibuja(p(ri))
580 GO SUB 5300+ri: PROC escribe
590 LET hy=0: FOR h=1 TO no: IF o(u(h)+1)=r THEN LET hy=1
592 NEXT h
594 IF hy THEN PROC di(253): PROC lista(r)
596 LET m$(1)="1"
600 END PROC
610 REM La ventana de texto vuelve debajo de la lamina
620 DEF PROC ventana
630 LET tt=16: IF cy<16 THEN LET cy=16: LET cx=0
640 END PROC
650 REM Lo que hay en una sala, con comas
660 DEF PROC lista(r)
670 LET hy=0: FOR e=1 TO no: IF o(u(e)+1)=r THEN PROC uno(u(e))
680 NEXT e
690 END PROC
700 DEF PROC uno(x)
710 IF hy THEN PROC pon(44)
720 LET hy=1: GO SUB 5600+x: LET t$=n$: PROC escribe
730 END PROC
740 REM LIST: y si no hay nada, la palabra de nada
750 DEF PROC listado(r)
760 PROC lista(r): IF hy=0 THEN GO SUB 5299: PROC escribe
770 END PROC
780 REM OBJ: el nombre de un objeto
790 DEF PROC nombre(x)
800 IF x>0 AND x<=mo THEN IF h(x+1)>=0 THEN GO SUB 5600+x: LET t$=n$: PROC escribe
810 END PROC
820 REM Las salidas: un verbo que nombra una de esta sala lleva por ella
830 DEF PROC salida
840 LOCAL ri
850 IF vb=0 THEN GO TO 880
860 PROC sitio(lc): IF ri=0 THEN GO TO 880
870 FOR a=a(ri) TO a(ri)+b(ri)-1: IF CODE e$(a)=vb THEN LET lc=t(a): PROC describe(lc): LET mv=1: LET a=ne+1
875 NEXT a
880 END PROC
890 REM CONN: a donde lleva una salida de aqui, o nada
900 DEF PROC conn(r)
910 LOCAL ri
920 LET cz=0: PROC sitio(lc): IF ri=0 THEN GO TO 940
930 FOR j=a(ri) TO a(ri)+b(ri)-1: IF CODE e$(j)=r THEN LET cz=t(j): LET j=ne+1
935 NEXT j
940 END PROC
950 REM Una negativa de GET, DROP, BRIN o FIND acaba la linea y el turno
960 DEF PROC niega(r)
970 PROC di(r): PROC linea: LET dn=1
980 END PROC
981 REM SAVE y LOAD: la partida, en la tarjeta, con el nombre de la aventura
982 DEF PROC graba
983 DIM x$(3+256+128+2*mo+2): LET x$(1)=CHR$ INT (lc/256): LET x$(2)=CHR$ (lc-256*INT (lc/256)): LET x$(3)=CHR$ mw: LET x$(4)=CHR$ wt: LET x$(5 TO 260)=m$
984 FOR f=1 TO 128: LET x$(260+f)=CHR$ n(f): NEXT f: FOR f=1 TO mo+1: LET x$(387+2*f)=CHR$ INT (o(f)/256): LET x$(388+2*f)=CHR$ (o(f)-256*INT (o(f)/256)): NEXT f: SAVE g$ DATA x$()
985 END PROC
986 DEF PROC carga
987 ON ERROR GO TO 990
988 LOAD g$ DATA x$(): LET lc=256*CODE x$(1)+CODE x$(2): LET mw=CODE x$(3): LET wt=CODE x$(4): LET m$=x$(5 TO 260): FOR f=1 TO 128: LET n(f)=CODE x$(260+f): NEXT f
989 FOR f=1 TO mo+1: LET o(f)=256*CODE x$(387+2*f)+CODE x$(388+2*f): NEXT f
990 ON ERROR GO TO 0
991 END PROC
992 REM DRAW: una lamina donde va la de la sala; con la 0 el texto se queda la pantalla
993 DEF PROC dibujo(r)
994 IF gr AND r THEN PROC ventana: PROC dibuja(r)
995 IF gr AND r=0 THEN LET tt=0
996 END PROC
3000 REM El texto, palabra a palabra, como el del original
3010 DEF PROC escribe
3020 FOR q=1 TO LEN t$: PROC letra(CODE t$(q)): NEXT q
3030 PROC acaba: LET ta=ti
3040 END PROC
3045 REM Un mensaje, si la aventura lo tiene
3050 DEF PROC di(r)
3060 IF r>=0 AND r<256 THEN IF q$(r+1)="1" THEN GO SUB 5000+r: PROC escribe
3070 END PROC
3080 REM Un numero: cada cifra es un texto, y la linea puede partirse entre ellas
3090 DEF PROC numero(r)
3100 LET r=r-65536*INT (r/65536): LET u$=STR$ r
3110 FOR v=1 TO LEN u$: PROC letra(CODE u$(v)): PROC acaba: NEXT v
3120 END PROC
3130 REM Una letra: la palabra se guarda hasta saber si cabe, y lo que la acaba tambien
3140 DEF PROC letra(c)
3150 IF nk THEN LET nk=0: PROC palabra(0): PROC sepfuera: LET ta=c-48: GO TO 3200
3160 IF c=1 THEN LET nk=1: GO TO 3200
3170 IF c=32 OR j$(c+1)="1" THEN PROC palabra(0): PROC vacia: LET hs=c: GO TO 3200
3180 IF LEN w$>=33 THEN PROC palabra(1)
3190 LET w$=w$+CHR$ c
3200 END PROC
3210 DEF PROC acaba
3220 LET nk=0: PROC palabra(0): PROC sepfuera
3230 END PROC
3240 REM La palabra sale; antes se mira si cabe, salvo el resto de una demasiado larga
3250 DEF PROC palabra(g)
3260 IF w$="" THEN GO TO 3320
3270 IF hg THEN GO TO 3300
3280 IF am=0 THEN PROC sepfuera
3290 IF cx+(hs<>0)+LEN w$>=32 AND cx<>0 THEN PROC linea
3300 PROC sepfuera: FOR z=1 TO LEN w$: PROC pon(CODE w$(z)): NEXT z
3310 LET w$="": LET hs=0: LET am=0
3320 LET hg=g
3330 END PROC
3340 REM Lo que acabo la palabra sale por fin, donde este la linea
3350 DEF PROC sepfuera
3360 IF hs THEN LET cc=hs: LET hs=0: LET am=1: PROC pon(cc)
3370 END PROC
3380 REM Ha llegado otro separador detras: el guardado sale, y en la penultima columna se lleva la linea
3390 DEF PROC vacia
3400 IF hs=0 THEN GO TO 3420
3410 PROC sepfuera: IF cx=31 THEN PROC linea
3420 END PROC
3430 REM Una letra en la pantalla, y su copia en salida.txt si se esta probando
3440 DEF PROC pon(c)
3450 PRINT AT cy,cx; INK ta-8*(ta>7); BRIGHT (ta>7); PAPER 0;CHR$ c;: IF lg THEN PRINT #4;CHR$ c;
3460 LET cx=cx+1: IF cx>=32 THEN PROC linea
3470 END PROC
3480 DEF PROC linea
3490 IF lg THEN PRINT #4
3500 LET cx=0: LET cy=cy+1: IF cy>23 THEN SCROLL LINE tt,23: LET cy=23
3510 END PROC
3520 DEF PROC empieza
3530 IF cx THEN PROC linea
3540 END PROC
3550 REM Una tecla: la que llega con LAST K, o la siguiente letra de ordenes.txt
3560 DEF PROC tecla
3570 IF sc THEN GO TO 3610
3580 POKE 23560,0
3590 LET k=PEEK 23560: IF k=0 THEN GO TO 3590
3600 BEEP .003,40: GO TO 3640
3610 IF zp>LEN z$ THEN PROC guion
3620 LET k=CODE z$(zp): LET zp=zp+1
3640 IF k>=97 AND k<=122 THEN LET k=k-32
3650 END PROC
3660 REM Al acabarse ordenes.txt se acaba la partida, como si nadie tecleara mas
3670 DEF PROC guion
3680 ON ERROR GO TO 3700
3690 INPUT #5;LINE z$: LET z$=z$+CHR$ 13: LET zp=1: POKE 23659,0: GO TO 3710
3700 LET z$=CHR$ 13: LET zp=1: LET ov=1
3710 ON ERROR GO TO 0
3720 END PROC
3730 REM La orden, tecleada en la ventana de texto
3740 DEF PROC lee
3750 LET l$=""
3760 PROC tecla
3770 IF k=13 THEN PROC linea: LET lp=1: GO TO 3810
3780 IF k=12 AND l$<>"" THEN LET l$=l$( TO LEN l$-1): PROC atras: GO TO 3760
3790 IF k>=32 AND k<=127 AND LEN l$<64 THEN LET l$=l$+CHR$ k: PROC pon(k)
3800 GO TO 3760
3810 POKE 23659,0
3815 END PROC
3820 DEF PROC atras
3830 IF cx THEN LET cx=cx-1: GO TO 3860
3840 IF cy=tt THEN GO TO 3870
3850 LET cy=cy-1: LET cx=31
3860 PRINT AT cy,cx; PAPER 0;" ";
3870 END PROC
3880 REM HOLD: n cincuentavos de segundo, o hasta una tecla
3890 DEF PROC espera(r)
3900 IF sc THEN GO TO 3940
3910 POKE 23560,0: LET f=TIME+INT (r*6/5)
3920 IF PEEK 23560=0 AND TIME<f THEN GO TO 3920
3940 END PROC
3950 REM QUIT: una tecla, y la N lo deja estar
3960 DEF PROC sales
3970 PROC di(244): PROC tecla: IF k<>78 THEN LET ov=1: LET dn=1
3980 END PROC
3981 REM SOUND: el ruido r de la aventura en el AY, un paso por frame: los pasos, en la linea 5900+r
3982 DEF PROC ruido(r)
3983 LOCAL w,f,p,m
3984 LET r=r-256*INT (r/256): IF r=0 OR r>nz THEN GO TO 3987
3985 RESTORE 5900+r: READ w,f: SOUND 7,w: WAIT
3986 FOR b=1 TO f: READ p,m: SOUND 0,p-256*INT (p/256);1,INT (p/256);6,m;8,15: WAIT: NEXT b: SOUND 8,0
3987 END PROC
4000 REM Las ordenes de la linea, una a una: las parten , . ; ! y las palabras que diga la aventura
4010 DEF PROC orden
4020 LOCAL st,wl,c
4030 LET st=lp: LET wl=0: LET o$=""
4040 IF lp>LEN l$ THEN GO TO 4100
4050 LET c=CODE l$(lp)
4060 IF c=44 OR c=46 OR c=59 OR c=33 THEN LET o$=l$(st TO lp-1): LET lp=lp+1: GO TO 4130
4070 IF c=32 OR j$(c+1)="1" THEN GO TO 4090
4080 LET wl=wl+1: LET lp=lp+1: GO TO 4040
4090 PROC parte: IF pw THEN LET o$=l$(st TO lp-1-wl): GO TO 4130
4095 LET wl=0: LET lp=lp+1: GO TO 4040
4100 PROC parte: LET o$=l$(st TO lp-1-wl*pw)
4130 END PROC
4140 REM La palabra que acaba de terminar, si es de las que parten una orden
4150 DEF PROC parte
4160 LET pw=0: IF wl=0 THEN GO TO 4190
4170 LET u$=l$(lp-wl TO lp-1): FOR s=1 TO ns: IF x(s)=wl THEN IF s$(s, TO wl)=u$ THEN LET pw=1
4180 NEXT s
4190 END PROC
4200 REM Una orden, palabra a palabra: el verbo, el adverbio y los nombres
4210 DEF PROC entiende
4220 LOCAL c,q0
4230 IF n2 THEN LET ol=n2: GO TO 4250
4240 IF n1 THEN LET ol=n1
4250 LET vb=0: LET n1=0: LET n2=0: LET av=0: LET q0=1
4260 IF q0>LEN o$ THEN GO TO 4320
4270 LET c=CODE o$(q0): IF c=32 OR j$(c+1)="1" THEN LET q0=q0+1: GO TO 4260
4280 LET ul=0
4290 IF q0+ul<=LEN o$ THEN LET c=CODE o$(q0+ul): IF c<>32 AND j$(c+1)<>"1" THEN LET ul=ul+1: GO TO 4290
4300 LET u$=o$(q0 TO q0+ul-1): LET q0=q0+ul: PROC prueba
4310 GO TO 4260
4320 END PROC
4330 REM El primer hueco libre se la queda: verbo, adverbio, nombre; un pronombre es el ultimo nombre
4340 DEF PROC prueba
4350 IF vb THEN GO TO 4370
4360 LET kd=1: PROC busca: IF fw THEN LET vb=fw: GO TO 4440
4370 IF av THEN GO TO 4390
4380 LET kd=3: PROC busca: IF fw THEN LET av=fw: GO TO 4440
4390 IF n2 THEN GO TO 4440
4400 LET kd=2: PROC busca: IF fw THEN GO TO 4430
4410 LET kd=4: PROC busca: IF fw=0 OR ol=0 THEN GO TO 4440
4420 LET fw=ol
4430 IF n1 THEN LET n2=fw: GO TO 4440
4435 LET n1=fw
4440 END PROC
4450 REM Basta el principio de una palabra: la primera de su clase que empiece asi
4460 DEF PROC busca
4470 LET fw=0: LET ul=LEN u$: IF ul=0 THEN GO TO 4490
4480 FOR f=y(kd) TO y(kd+1)-1: IF ul<=CODE d$(f) THEN IF v$(f, TO ul)=u$ THEN LET fw=CODE c$(f): LET f=nv+1
4485 NEXT f
4490 END PROC
4491 REM AND, OR y XOR bit a bit, en 16 bits, para lo que no es si o no
4492 DEF PROC bits(a,b,w)
4493 LET bz=0: LET mm=1: LET a=a-65536*INT (a/65536): LET b=b-65536*INT (b/65536)
4494 FOR g=1 TO 16: LET p1=a-2*INT (a/2): LET p2=b-2*INT (b/2): LET a=INT (a/2): LET b=INT (b/2)
4495 IF w=1 THEN LET bz=bz+mm*(p1 AND p2)
4496 IF w=2 THEN LET bz=bz+mm*(p1 OR p2)
4497 IF w=3 THEN LET bz=bz+mm*(p1<>p2)
4498 LET mm=mm*2: NEXT g
4499 END PROC
