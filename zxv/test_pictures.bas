10 REM MIT License, Copyright (c) 2025 Cronomantic
11 REM Cada lamina de graficos.bin: su tiempo en t.txt, su pagina en pN.bin
20 LOAD "graficos.bin" CODE 40000: PROC laminas(40000)
30 OPEN #4,"t.txt" OUT
40 FOR j=1 TO np
50 LET n=PEEK (base-2+4*j)+256*PEEK (base-1+4*j)
60 LET t=TIME: PROC dibuja(n): LET t=TIME-t
70 PRINT #4;n;" ";t
80 SAVE "p"+STR$ n CODE 536887296,16384
90 NEXT j
100 CLOSE #4
110 OPEN #4,"fin.txt" OUT: PRINT #4;"fin": CLOSE #4
120 STOP
