1000 REM MIT License, Copyright (c) 2025 Cronomantic
1001 REM Las laminas de GAC, en el BASIC de ZX-V tal como es
1002 REM PROC laminas(dir): la seccion de graficos esta en dir
1003 REM PROC dibuja(n): borra la lamina y dibuja la n
1010 DEF PROC laminas(b)
1020 LET base=b: LET np=PEEK base+256*PEEK (base+1): LET mx=0
1030 REM g(): donde esta cada lamina de hasta la mx, la mayor por debajo de 256; las otras se buscan en el indice
1035 FOR i=1 TO np: LET n=PEEK (base-2+4*i)+256*PEEK (base-1+4*i): IF n<256 AND n>mx THEN LET mx=n
1036 NEXT i
1040 DIM g(mx+1): FOR i=1 TO np: LET n=PEEK (base-2+4*i)+256*PEEK (base-1+4*i): IF n<=mx THEN LET g(n+1)=PEEK (base+4*i)+256*PEEK (base+1+4*i)+1
1050 NEXT i
1060 DIM w(128): FOR i=0 TO 127: LET w(i+1)=16384+INT (i/64)*2048+(i-INT (i/8)*8)*256+(INT (i/8)-INT (i/64)*8)*32: NEXT i
1070 DIM c(8): DIM e(8): RESTORE 1090: FOR i=1 TO 8: READ c(i): NEXT i: FOR i=1 TO 8: READ e(i): NEXT i
1072 REM i$: los ceros de un byte por la derecha; k$: los bits que ocupa; un caracter cada uno
1073 REM f(): potencias de dos, doblando: 2^i no da exacto
1074 DIM i$(256): DIM k$(256): DIM f(9): LET f(1)=1: FOR i=1 TO 8: LET f(i+1)=f(i)*2: NEXT i
1076 LET i$(1)=CHR$ 0: LET k$(1)=CHR$ 0: FOR i=1 TO 255: LET k$(i+1)=CHR$ (CODE k$(INT (i/2)+1)+1): IF i-2*INT (i/2)=1 THEN LET i$(i+1)=CHR$ 0 ELSE LET i$(i+1)=CHR$ (CODE i$(i/2+1)+1)
1078 NEXT i
1080 END PROC
1090 DATA 251,237,213,181,142,98,50,0,50,98,142,181,213,237,251,255
1100 DEF PROC dibuja(n)
1110 PROC limpia
1120 LET bo=-1: LET gi=0: LET gp=7: LET gb=0: LET ci=0: LET cp=7: LET cb=0
1130 PROC lamina(n,0)
1140 END PROC
1150 REM La zona de la lamina, como queda al empezar una
1160 DEF PROC limpia
1170 FOR i=0 TO 15: PRINT AT i,0; INK 0; PAPER 7; BRIGHT 0; FLASH 0; INVERSE 0; OVER 0;"                                ";: NEXT i
1180 END PROC
1200 DEF PROC lamina(id,dp)
1210 LOCAL o,p,q,op
1220 IF dp<=8 THEN
1230 LET o=-1: IF id<=mx THEN LET o=g(id+1)-1: GO TO 1240
1235 FOR i=1 TO np: IF PEEK (base-2+4*i)+256*PEEK (base-1+4*i)=id THEN LET o=PEEK (base+4*i)+256*PEEK (base+1+4*i): LET i=np
1236 NEXT i
1240 IF o>=0 THEN
1250 LET p=base+o: LET q=p+2+PEEK p+256*PEEK (p+1): LET p=p+2
1260 WHILE p<q
1270 LET op=PEEK p: LET x1=PEEK (p+1)
1280 SELECT CASE op
1290 CASE 1: LET p=p+2: IF x1<>bo THEN LET bo=x1: BORDER x1-8*INT (x1/8)
1300 CASE 2: LET y1=PEEK (p+2): LET p=p+3: IF y1>=48 AND y1<=175 THEN PROC punto(x1,y1)
1310 CASE 3: LET y1=PEEK (p+2): LET x2=PEEK (p+3): LET y2=PEEK (p+4): LET p=p+5: PROC elipse(x1,y1,x2,y2)
1320 CASE 4 TO 6: LET y1=PEEK (p+2): LET p=p+3: PROC rellena(x1,y1,op-3)
1330 CASE 7: LET y1=PEEK (p+2): LET p=p+3: PROC lamina(x1+256*y1,dp+1)
1340 CASE 8: LET y1=PEEK (p+2): LET x2=PEEK (p+3): LET y2=PEEK (p+4): LET p=p+5: PROC caja(x1,y1,x2,y2)
1350 CASE 9: LET y1=PEEK (p+2): LET x2=PEEK (p+3): LET y2=PEEK (p+4): LET p=p+5: PROC recta(x1,y1,x2,y2)
1360 CASE 16: LET p=p+2: LET gi=x1: PROC colores
1370 CASE 17: LET p=p+2: LET gp=x1: PROC colores
1380 CASE 18: LET p=p+2: LET gb=x1: PROC colores
1390 CASE 19: LET p=p+2
1400 CASE 20: LET p=p+3
1410 CASE ELSE: LET p=q
1420 END SELECT
1430 WEND
1440 END IF
1450 END IF
1460 END PROC
1500 REM El color en curso: 8 deja el que habia, 9 es el contraste
1510 DEF PROC colores
1520 IF gb<8 THEN LET cb=(gb<>0)
1530 IF gp<8 THEN LET cp=gp
1540 IF gi<8 THEN LET ci=gi
1550 IF gi=9 THEN LET ci=7*(cp<4)
1560 END PROC
1600 REM Lo que se sale de la lamina se lleva a su borde
1610 DEF PROC punto(x,y)
1620 IF x<0 THEN LET x=0
1630 IF x>255 THEN LET x=255
1640 IF y<48 THEN LET y=48
1650 IF y>175 THEN LET y=175
1660 PLOT INK ci; PAPER cp; BRIGHT cb; x,y
1670 END PROC
1700 REM DRAW es la recta de la ROM del Spectrum, que es la de GAC
1710 DEF PROC recta(xa,ya,xb,yb)
1720 IF xa<0 THEN LET xa=0
1730 IF xa>255 THEN LET xa=255
1740 IF xb<0 THEN LET xb=0
1750 IF xb>255 THEN LET xb=255
1760 IF ya<48 THEN LET ya=48
1770 IF ya>175 THEN LET ya=175
1780 IF yb<48 THEN LET yb=48
1790 IF yb>175 THEN LET yb=175
1800 PLOT INK ci; PAPER cp; BRIGHT cb; xa,ya: DRAW INK ci; PAPER cp; BRIGHT cb; xb-xa,yb-ya
1810 END PROC
1900 DEF PROC caja(xa,ya,xb,yb)
1910 PROC recta(xa,ya,xb,ya): PROC recta(xb,ya,xb,yb): PROC recta(xb,yb,xa,yb): PROC recta(xa,yb,xa,ya)
1920 END PROC
2000 REM El centro y lo que dista el otro punto: 32 rectas, de la tabla de GAC
2010 DEF PROC elipse(cx,cy,xb,yb)
2020 LOCAL rx,ry,px,py,nx,ny,sa,sd
2030 LET rx=ABS (xb-cx): LET ry=ABS (yb-cy)
2040 IF rx=0 AND ry=0 THEN
2050 PROC punto(cx,cy)
2060 ELSE
2070 FOR u=1 TO 4
2080 LET sa=1-2*(u>2): LET sd=1-2*(u=2 OR u=4)
2090 LET px=cx+sa*rx: LET py=cy
2100 FOR k=1 TO 8
2110 LET nx=cx+sa*INT (rx*c(k)/256): LET ny=cy-sd*INT (ry*e(k)/256)
2120 IF nx<>px OR ny<>py THEN PROC recta(px,py,nx,ny)
2130 LET px=nx: LET py=ny
2140 NEXT k
2150 NEXT u
2160 END IF
2170 END PROC
2200 REM No es una inundacion: sube y baja por la columna de la semilla
2210 DEF PROC rellena(x,y,m)
2220 LOCAL yy,go
2230 IF y>=48 AND y<=175 THEN
2240 IF NOT POINT (x,y) THEN
2250 LET yy=y: LET go=1
2260 WHILE go
2270 PROC tramo(x,yy,m)
2280 LET yy=yy+1
2290 IF yy>175 THEN LET go=0 ELSE IF POINT (x,yy) THEN LET go=0
2300 WEND
2310 LET yy=y-1
2320 WHILE yy>=48 AND NOT POINT (x,yy)
2330 PROC tramo(x,yy,m)
2340 LET yy=yy-1
2350 WEND
2360 END IF
2370 END IF
2380 END PROC
2400 REM Una fila: sus extremos con PEEK y las tablas i$ y k$, y un DRAW
2410 DEF PROC tramo(x,y,m)
2420 LOCAL ra,l,rr,xb,p,v,lv,rv,bi,k0
2430 LET ra=w(176-y): LET xb=INT (x/8): LET p=x-8*xb: LET v=PEEK (ra+xb)
2440 LET lv=INT (v/f(9-p))
2450 IF lv>0 THEN
2460 LET l=x-CODE i$(lv+1)
2470 ELSE
2480 LET bi=xb
2490 WHILE bi>0 AND PEEK (ra+bi-1)=0: LET bi=bi-1: WEND
2500 IF bi=0 THEN LET l=0 ELSE LET l=8*bi-CODE i$(PEEK (ra+bi-1)+1)
2510 END IF
2520 LET rv=v-INT (v/f(8-p))*f(8-p)
2530 IF rv>0 THEN
2540 LET rr=x+7-p-CODE k$(rv+1)
2550 ELSE
2560 LET bi=xb+1
2570 WHILE bi<32 AND PEEK (ra+bi)=0: LET bi=bi+1: WEND
2580 IF bi=32 THEN LET rr=255 ELSE LET rr=8*bi+7-CODE k$(PEEK (ra+bi)+1)
2590 END IF
2660 IF m=1 THEN PLOT INK ci; PAPER cp; BRIGHT cb; l,y: DRAW INK ci; PAPER cp; BRIGHT cb; rr-l,0
2670 IF m>1 THEN PLOT INK ci; PAPER cp; BRIGHT cb; INVERSE 1; l,y: DRAW INK ci; PAPER cp; BRIGHT cb; INVERSE 1; rr-l,0
2680 IF m=3 THEN LET k0=l+(l+y)-2*INT ((l+y)/2): FOR k=k0 TO rr STEP 2: PLOT INK ci; PAPER cp; BRIGHT cb; k,y: NEXT k
2690 END PROC
