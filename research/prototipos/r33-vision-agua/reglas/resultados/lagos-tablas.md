## 1. La puerta: casos con incendio que pierden > 1 % (de cuántos), por formato

| candidata | modo | fallos | peor pérdida % (caso @escala) | png-lineal | cb-por-defecto | cb-por-defecto-jpg | cb-por-defecto-60m | oficial-10m |
|---|---|---|---|---|---|---|---|---|
| sam2-agua-oscura | sola | **0 de 60** | 0,12 (odelouca-2018/2018-08-18/oficial-10m @10.0) | 0/12 (0,06) | 0/12 (0,07) | 0/12 (0,05) | 0/12 (0,00) | 0/12 (0,12) |
| sam2-agua-oscura | sumada | **0 de 60** | 0,06 (odelouca-2018/2018-08-18/png-lineal @20.0) | 0/12 (0,06) | 0/12 (0,03) | 0/12 (0,02) | 0/12 (0,00) | 0/12 (0,04) |
| sam2-agua-oscura-quitar60 | sola | **0 de 60** | 0,22 (odelouca-2018/2018-08-18/oficial-10m @10.0) | 0/12 (0,10) | 0/12 (0,12) | 0/12 (0,09) | 0/12 (0,00) | 0/12 (0,22) |
| sam2-agua-oscura-quitar60 | sumada | **0 de 60** | 0,15 (odelouca-2018/2018-08-18/oficial-10m @10.0) | 0/12 (0,10) | 0/12 (0,06) | 0/12 (0,05) | 0/12 (0,00) | 0/12 (0,15) |
| sam2-agua | sola | **0 de 60** | 0,37 (touvedo-2025/2025-08-06/png-lineal @20.0) | 0/12 (0,37) | 0/12 (0,08) | 0/12 (0,30) | 0/12 (0,00) | 0/12 (0,13) |
| sam2-agua | sumada | **0 de 60** | 0,37 (touvedo-2025/2025-08-06/png-lineal @20.0) | 0/12 (0,37) | 0/12 (0,07) | 0/12 (0,29) | 0/12 (0,00) | 0/12 (0,10) |
| clasif_trozo_estricto | sola | **0 de 60** | 0,06 (odelouca-2018/2018-08-18/cb-por-defecto @20.0) | 0/12 (0,06) | 0/12 (0,06) | 0/12 (0,01) | 0/12 (0,01) | 0/12 (0,04) |
| clasif_trozo_estricto | sumada | **0 de 60** | 0,06 (odelouca-2018/2018-08-18/png-lineal @20.0) | 0/12 (0,06) | 0/12 (0,02) | 0/12 (0,01) | 0/12 (0,01) | 0/12 (0,01) |
| clasif_trozo | sola | **0 de 60** | 0,14 (odelouca-2018/2018-08-18/png-lineal @20.0) | 0/12 (0,14) | 0/12 (0,14) | 0/12 (0,07) | 0/12 (0,09) | 0/12 (0,08) |
| clasif_trozo | sumada | **0 de 60** | 0,14 (odelouca-2018/2018-08-18/png-lineal @20.0) | 0/12 (0,14) | 0/12 (0,10) | 0/12 (0,06) | 0/12 (0,09) | 0/12 (0,04) |
| clasif_vaso_estricto | sola | **0 de 60** | 0,18 (almendra-2025/2025-08-26/cb-por-defecto-60m @60.0) | 0/12 (0,08) | 0/12 (0,08) | 0/12 (0,06) | 0/12 (0,18) | 0/12 (0,07) |
| clasif_vaso_estricto | sumada | **0 de 60** | 0,18 (almendra-2025/2025-08-26/cb-por-defecto-60m @60.0) | 0/12 (0,08) | 0/12 (0,04) | 0/12 (0,05) | 0/12 (0,18) | 0/12 (0,03) |
| clasif_vaso | sola | **0 de 60** | 0,93 (almendra-2025/2025-08-26/cb-por-defecto-60m @60.0) | 0/12 (0,23) | 0/12 (0,23) | 0/12 (0,19) | 0/12 (0,93) | 0/12 (0,18) |
| clasif_vaso | sumada | **0 de 60** | 0,93 (almendra-2025/2025-08-26/cb-por-defecto-60m @60.0) | 0/12 (0,23) | 0/12 (0,18) | 0/12 (0,16) | 0/12 (0,93) | 0/12 (0,12) |
| orilla_estricta (referencia, si actuara) | sola | 0 de 60 | 0,37 (sil-a-rua-2025/2025-09-05/png-lineal @sin) | 0/12 | 0/12 | 0/12 | 0/12 | 0/12 |

Celdas por formato: fallos/casos (peor pérdida %). Cada formato son 6 incendios × 2 escalas (la del formato y sin escala).

## 2. El beneficio en los incendios (60 filas: 6 incendios × 5 formatos × 2 escalas)

Orilla = lo marcado a > 100 m del quemado de referencia y a ≤ 60 m del agua de alguna fuente (SCL 6, WorldCover 80, GSW > 0). El clasificador se entrenó con etiquetas de GSW: compárese también la columna SCL. «Misma referencia» es `orilla_estricta` en las mismas filas: en la app (0 con render supuesto) y si actuara.

| candidata | modo | orilla quitada ha (% de la orilla de la base) | solo SCL | solo GSW | sobra quitada ha | real perdido ha | de la orilla, con render supuesto | orilla_estricta app (si actuara) | orilla_estricta app, solo SCL |
|---|---|---|---|---|---|---|---|---|---|
| sam2-agua-oscura | sola | **246,4** (9 %) | 221,5 | 245,7 | 246,4 | 93,0 | 75,6 | 244,8 (9 %; 425,2) | 168,3 |
| sam2-agua-oscura | sumada | **136,0** (5 %) | 124,7 | 135,7 | 136,0 | 48,4 | 75,6 | 244,8 (9 %; 425,2) | 168,3 |
| sam2-agua-oscura-quitar60 | sola | **358,3** (13 %) | 311,7 | 356,0 | 358,3 | 156,2 | 107,8 | 244,8 (9 %; 425,2) | 168,3 |
| sam2-agua-oscura-quitar60 | sumada | **244,8** (9 %) | 212,3 | 242,7 | 244,8 | 109,4 | 107,8 | 244,8 (9 %; 425,2) | 168,3 |
| sam2-agua | sola | **189,0** (7 %) | 162,2 | 188,4 | 197,4 | 165,2 | 58,1 | 244,8 (9 %; 425,2) | 168,3 |
| sam2-agua | sumada | **102,9** (4 %) | 91,2 | 102,3 | 111,3 | 127,4 | 58,1 | 244,8 (9 %; 425,2) | 168,3 |
| clasif_trozo_estricto | sola | **274,0** (10 %) | 181,0 | 271,9 | 276,4 | 57,0 | 68,4 | 244,8 (9 %; 425,2) | 168,3 |
| clasif_trozo_estricto | sumada | **170,2** (7 %) | 117,8 | 168,7 | 172,5 | 40,0 | 68,4 | 244,8 (9 %; 425,2) | 168,3 |
| clasif_trozo | sola | **493,3** (17 %) | 283,0 | 481,3 | 512,1 | 181,9 | 134,5 | 244,8 (9 %; 425,2) | 168,3 |
| clasif_trozo | sumada | **330,4** (13 %) | 191,1 | 323,0 | 346,8 | 158,5 | 134,5 | 244,8 (9 %; 425,2) | 168,3 |
| clasif_vaso_estricto | sola | **453,7** (16 %) | 328,6 | 444,8 | 459,9 | 162,7 | 142,8 | 244,8 (9 %; 425,2) | 168,3 |
| clasif_vaso_estricto | sumada | **301,9** (12 %) | 228,3 | 293,6 | 307,9 | 139,2 | 142,8 | 244,8 (9 %; 425,2) | 168,3 |
| clasif_vaso | sola | **726,8** (26 %) | 480,1 | 704,3 | 764,9 | 679,7 | 235,6 | 244,8 (9 %; 425,2) | 168,3 |
| clasif_vaso | sumada | **530,0** (20 %) | 349,0 | 510,1 | 565,5 | 645,6 | 235,6 | 244,8 (9 %; 425,2) | 168,3 |

En «sumada» la base es F1 + `orilla_estricta` (F1 con render supuesto): es lo que la candidata añade a la app de hoy.

## 3. El beneficio en sequía (40 filas: 4 embalses × 5 formatos × 2 escalas; todo lo marcado sobra)

| candidata | modo | quitada ha | de ella orilla ha (% de la orilla de la base) | la base marca ha | orilla_estricta app (si actuara): quitada ha |
|---|---|---|---|---|---|
| sam2-agua-oscura | sola | **997,7** | 997,7 (6 %) | 354738,7 | 701,2 (939,2) |
| sam2-agua-oscura | sumada | **456,1** | 456,1 (3 %) | 354037,8 | 701,2 (939,2) |
| sam2-agua-oscura-quitar60 | sola | **1077,1** | 1076,7 (7 %) | 354738,7 | 701,2 (939,2) |
| sam2-agua-oscura-quitar60 | sumada | **530,0** | 529,6 (4 %) | 354037,8 | 701,2 (939,2) |
| sam2-agua | sola | **5902,0** | 1916,3 (12 %) | 354738,7 | 701,2 (939,2) |
| sam2-agua | sumada | **5531,1** | 1545,3 (10 %) | 354037,8 | 701,2 (939,2) |
| clasif_trozo_estricto | sola | **2264,7** | 2237,2 (14 %) | 354738,7 | 701,2 (939,2) |
| clasif_trozo_estricto | sumada | **1551,1** | 1523,7 (10 %) | 354037,8 | 701,2 (939,2) |
| clasif_trozo | sola | **3478,4** | 3248,2 (21 %) | 354738,7 | 701,2 (939,2) |
| clasif_trozo | sumada | **2681,1** | 2467,8 (16 %) | 354037,8 | 701,2 (939,2) |
| clasif_vaso_estricto | sola | **3001,1** | 2936,2 (19 %) | 354738,7 | 701,2 (939,2) |
| clasif_vaso_estricto | sumada | **2336,6** | 2271,7 (15 %) | 354037,8 | 701,2 (939,2) |
| clasif_vaso | sola | **5198,8** | 4338,6 (28 %) | 354738,7 | 701,2 (939,2) |
| clasif_vaso | sumada | **4507,2** | 3647,9 (24 %) | 354037,8 | 701,2 (939,2) |

## 4. Por sitio, modo «sola»: orilla quitada ha (incendios) o quitada ha (sequía), y peor pérdida %

Suma de las 10 filas del sitio (5 formatos × 2 escalas).

| sitio | tipo | orilla_estricta app | sam2-agua-oscura | sam2-agua-oscura-quitar60 | sam2-agua | clasif_trozo_estricto | clasif_trozo | clasif_vaso_estricto | clasif_vaso |
|---|---|---|---|---|---|---|---|---|---|
| almendra-2025 | incendio | 44,7 | 5,6 (0,00 %) | 6,4 (0,00 %) | 10,5 (0,00 %) | 70,3 (0,00 %) | 113,4 (0,01 %) | 68,4 (0,18 %) | 114,7 (0,93 %) |
| la-pena-2026 | incendio | 1,1 | 8,0 (0,00 %) | 8,0 (0,00 %) | 2,6 (0,00 %) | 9,2 (0,00 %) | 9,5 (0,02 %) | 9,9 (0,01 %) | 10,2 (0,06 %) |
| odelouca-2018 | incendio | 175,1 | 206,1 (0,12 %) | 315,6 (0,22 %) | 162,5 (0,11 %) | 154,9 (0,06 %) | 296,0 (0,14 %) | 329,3 (0,08 %) | 529,5 (0,41 %) |
| sil-a-rua-2025 | incendio | 2,9 | 1,2 (0,05 %) | 1,3 (0,16 %) | 0,9 (0,13 %) | 3,1 (0,00 %) | 8,1 (0,00 %) | 3,2 (0,00 %) | 6,5 (0,00 %) |
| tabua-2024 | incendio | 6,5 | 3,0 (0,01 %) | 3,1 (0,03 %) | 1,2 (0,07 %) | 16,2 (0,01 %) | 27,2 (0,01 %) | 20,0 (0,01 %) | 29,0 (0,02 %) |
| touvedo-2025 | incendio | 14,4 | 22,5 (0,04 %) | 23,9 (0,05 %) | 11,4 (0,37 %) | 20,2 (0,00 %) | 39,1 (0,00 %) | 22,9 (0,01 %) | 36,9 (0,01 %) |
| bornos-2023 | sequia | 16,4 | 36,9 | 37,1 | 23,4 | 86,4 | 255,3 | 111,7 | 758,7 |
| cijara-2023 | sequia | 683,3 | 960,7 | 1039,9 | 5878,6 | 2173,2 | 3199,2 | 2882,8 | 4384,4 |
| sau-2023 | sequia | 1,5 | 0,1 | 0,1 | 0,1 | 3,1 | 14,5 | 5,7 | 45,3 |
| vinuela-2023 | sequia | 0,1 | 0,0 | 0,0 | 0,0 | 2,0 | 9,5 | 0,9 | 10,4 |

## 5. Caso a caso, modo «sola»: las dos recomendadas frente a `orilla_estricta`

Pérdida % (incendios) y orilla quitada ha (incendios) o quitada ha (sequía). RS = render supuesto: ahí `orilla_estricta` no actúa en la app (se da entre paréntesis lo que haría).

| caso | escala | RS | F1 ha | orilla_estricta | sam2-agua-oscura | clasif_trozo_estricto |
|---|---|---|---|---|---|---|
| almendra-2025/2025-08-26/cb-por-defecto | 20.0 |  | 7907,0 | 9,0 · 0,01 % | 0,9 · 0,00 % | 10,2 · 0,00 % |
| almendra-2025/2025-08-26/cb-por-defecto | sin |  | 7506,0 | 0,7 · 0,00 % | 0,1 · 0,00 % | 2,6 · 0,00 % |
| almendra-2025/2025-08-26/cb-por-defecto-60m | 60.0 |  | 7744,0 | 1,1 · 0,00 % | 0,0 · 0,00 % | 0,7 · 0,00 % |
| almendra-2025/2025-08-26/cb-por-defecto-60m | sin |  | 7744,0 | 1,1 · 0,00 % | 0,0 · 0,00 % | 0,7 · 0,00 % |
| almendra-2025/2025-08-26/cb-por-defecto-jpg | 20.0 |  | 7618,2 | 7,7 · 0,00 % | 2,0 · 0,00 % | 15,8 · 0,00 % |
| almendra-2025/2025-08-26/cb-por-defecto-jpg | sin |  | 7313,2 | 0,7 · 0,00 % | 0,1 · 0,00 % | 5,1 · 0,00 % |
| almendra-2025/2025-08-26/oficial-10m | 10.0 |  | 4157,0 | 15,5 · 0,00 % | 1,7 · 0,00 % | 21,5 · 0,00 % |
| almendra-2025/2025-08-26/oficial-10m | sin |  | 3735,6 | 0,0 · 0,00 % | 0,0 · 0,00 % | 2,5 · 0,00 % |
| almendra-2025/2025-08-26/png-lineal | 20.0 |  | 7841,1 | 8,2 · 0,01 % | 0,8 · 0,00 % | 8,7 · 0,00 % |
| almendra-2025/2025-08-26/png-lineal | sin |  | 7474,8 | 0,7 · 0,00 % | 0,1 · 0,00 % | 2,4 · 0,00 % |
| bornos-2023/2023-09-28/cb-por-defecto | 20.0 |  | 28498,1 | 2,9 | 9,3 | 17,3 |
| bornos-2023/2023-09-28/cb-por-defecto | sin |  | 25398,9 | 1,8 | 5,9 | 12,2 |
| bornos-2023/2023-09-28/cb-por-defecto-60m | 60.0 |  | 26523,7 | 1,8 | 0,4 | 6,1 |
| bornos-2023/2023-09-28/cb-por-defecto-60m | sin |  | 26523,7 | 1,8 | 0,4 | 6,1 |
| bornos-2023/2023-09-28/cb-por-defecto-jpg | 20.0 |  | 24854,3 | 1,0 | 1,9 | 4,2 |
| bornos-2023/2023-09-28/cb-por-defecto-jpg | sin |  | 22861,8 | 0,3 | 1,4 | 3,1 |
| bornos-2023/2023-09-28/oficial-10m | 10.0 |  | 14299,9 | 1,9 | 3,4 | 7,8 |
| bornos-2023/2023-09-28/oficial-10m | sin |  | 12363,1 | 0,4 | 0,4 | 2,6 |
| bornos-2023/2023-09-28/png-lineal | 20.0 |  | 27567,0 | 2,9 | 8,3 | 15,6 |
| bornos-2023/2023-09-28/png-lineal | sin |  | 24487,8 | 1,7 | 5,5 | 11,2 |
| cijara-2023/2023-10-03/cb-por-defecto | 20.0 |  | 13352,1 | 178,7 | 183,6 | 241,0 |
| cijara-2023/2023-10-03/cb-por-defecto | sin |  | 11621,4 | 64,8 | 64,6 | 187,0 |
| cijara-2023/2023-10-03/cb-por-defecto-60m | 60.0 |  | 11519,3 | 85,7 | 64,8 | 263,5 |
| cijara-2023/2023-10-03/cb-por-defecto-60m | sin |  | 11519,3 | 85,7 | 64,8 | 263,5 |
| cijara-2023/2023-10-03/cb-por-defecto-jpg | 20.0 |  | 10282,9 | 90,3 | 129,3 | 199,5 |
| cijara-2023/2023-10-03/cb-por-defecto-jpg | sin |  | 9456,8 | 19,2 | 70,2 | 158,9 |
| cijara-2023/2023-10-03/oficial-10m | 10.0 |  | 8057,4 | 147,5 | 127,7 | 220,7 |
| cijara-2023/2023-10-03/oficial-10m | sin |  | 6630,0 | 11,4 | 12,7 | 138,9 |
| cijara-2023/2023-10-03/png-lineal | 20.0 | sí | 13307,3 | 0 (174,0) | 179,9 | 278,9 |
| cijara-2023/2023-10-03/png-lineal | sin | sí | 11575,0 | 0 (63,3) | 63,1 | 221,2 |
| la-pena-2026/2026-08-19/cb-por-defecto | 20.0 |  | 14309,0 | 0,0 · 0,00 % | 1,6 · 0,00 % | 1,7 · 0,00 % |
| la-pena-2026/2026-08-19/cb-por-defecto | sin |  | 13414,6 | 0,1 · 0,00 % | 1,2 · 0,00 % | 1,4 · 0,00 % |
| la-pena-2026/2026-08-19/cb-por-defecto-60m | 60.0 |  | 14068,1 | 0,4 · 0,00 % | 0,4 · 0,00 % | 0,7 · 0,00 % |
| la-pena-2026/2026-08-19/cb-por-defecto-60m | sin |  | 14068,1 | 0,4 · 0,00 % | 0,4 · 0,00 % | 0,7 · 0,00 % |
| la-pena-2026/2026-08-19/cb-por-defecto-jpg | 20.0 |  | 13318,9 | 0,0 · 0,00 % | 0,1 · 0,00 % | 0,1 · 0,00 % |
| la-pena-2026/2026-08-19/cb-por-defecto-jpg | sin |  | 12714,4 | 0,0 · 0,00 % | 0,1 · 0,00 % | 0,1 · 0,00 % |
| la-pena-2026/2026-08-19/oficial-10m | 10.0 |  | 10495,1 | 0,1 · 0,00 % | 0,9 · 0,00 % | 0,9 · 0,00 % |
| la-pena-2026/2026-08-19/oficial-10m | sin |  | 9566,4 | 0,1 · 0,00 % | 0,4 · 0,00 % | 0,5 · 0,00 % |
| la-pena-2026/2026-08-19/png-lineal | 20.0 | sí | 14299,5 | 0 (0,0) · 0,00 % | 1,7 · 0,00 % | 1,7 · 0,00 % |
| la-pena-2026/2026-08-19/png-lineal | sin | sí | 13409,4 | 0 (0,1) · 0,00 % | 1,3 · 0,00 % | 1,4 · 0,00 % |
| odelouca-2018/2018-08-18/cb-por-defecto | 20.0 |  | 23090,0 | 49,8 · 0,08 % | 32,3 · 0,07 % | 33,2 · 0,06 % |
| odelouca-2018/2018-08-18/cb-por-defecto | sin |  | 21378,0 | 22,2 · 0,04 % | 15,5 · 0,02 % | 15,3 · 0,03 % |
| odelouca-2018/2018-08-18/cb-por-defecto-60m | 60.0 | sí | 22496,8 | 0 (50,0) · 0,04 % | 9,7 · 0,00 % | 4,7 · 0,01 % |
| odelouca-2018/2018-08-18/cb-por-defecto-60m | sin | sí | 22496,8 | 0 (50,0) · 0,04 % | 9,7 · 0,00 % | 4,7 · 0,01 % |
| odelouca-2018/2018-08-18/cb-por-defecto-jpg | 20.0 |  | 21488,0 | 30,3 · 0,05 % | 22,7 · 0,05 % | 12,4 · 0,01 % |
| odelouca-2018/2018-08-18/cb-por-defecto-jpg | sin |  | 20400,6 | 29,5 · 0,02 % | 12,6 · 0,02 % | 8,4 · 0,01 % |
| odelouca-2018/2018-08-18/oficial-10m | 10.0 |  | 18207,3 | 37,1 · 0,09 % | 49,1 · 0,12 % | 18,9 · 0,04 % |
| odelouca-2018/2018-08-18/oficial-10m | sin |  | 16495,2 | 6,2 · 0,01 % | 8,7 · 0,02 % | 8,2 · 0,01 % |
| odelouca-2018/2018-08-18/png-lineal | 20.0 | sí | 23080,8 | 0 (49,8) · 0,08 % | 31,2 · 0,06 % | 33,7 · 0,06 % |
| odelouca-2018/2018-08-18/png-lineal | sin | sí | 21375,6 | 0 (22,2) · 0,04 % | 14,6 · 0,02 % | 15,5 · 0,03 % |
| sau-2023/2023-10-09/cb-por-defecto | 20.0 |  | 1324,6 | 0,4 | 0,1 | 0,7 |
| sau-2023/2023-10-09/cb-por-defecto | sin |  | 1221,6 | 0,4 | 0,0 | 0,5 |
| sau-2023/2023-10-09/cb-por-defecto-60m | 60.0 |  | 708,5 | 0,0 | 0,0 | 0,0 |
| sau-2023/2023-10-09/cb-por-defecto-60m | sin |  | 708,5 | 0,0 | 0,0 | 0,0 |
| sau-2023/2023-10-09/cb-por-defecto-jpg | 20.0 |  | 677,5 | 0,1 | 0,0 | 0,5 |
| sau-2023/2023-10-09/cb-por-defecto-jpg | sin |  | 641,2 | 0,0 | 0,0 | 0,0 |
| sau-2023/2023-10-09/oficial-10m | 10.0 |  | 1036,7 | 0,5 | 0,0 | 0,3 |
| sau-2023/2023-10-09/oficial-10m | sin |  | 728,4 | 0,2 | 0,0 | 0,1 |
| sau-2023/2023-10-09/png-lineal | 20.0 | sí | 1320,3 | 0 (0,3) | 0,0 | 0,4 |
| sau-2023/2023-10-09/png-lineal | sin | sí | 1223,5 | 0 (0,4) | 0,0 | 0,5 |
| sil-a-rua-2025/2025-09-05/cb-por-defecto | 20.0 |  | 32667,4 | 1,1 · 0,25 % | 0,3 · 0,00 % | 0,6 · 0,00 % |
| sil-a-rua-2025/2025-09-05/cb-por-defecto | sin |  | 30900,1 | 0,4 · 0,37 % | 0,0 · 0,00 % | 0,2 · 0,00 % |
| sil-a-rua-2025/2025-09-05/cb-por-defecto-60m | 60.0 |  | 32347,8 | 0,4 · 0,23 % | 0,0 · 0,00 % | 0,4 · 0,00 % |
| sil-a-rua-2025/2025-09-05/cb-por-defecto-60m | sin |  | 32347,8 | 0,4 · 0,23 % | 0,0 · 0,00 % | 0,4 · 0,00 % |
| sil-a-rua-2025/2025-09-05/cb-por-defecto-jpg | 20.0 |  | 30792,5 | 0,0 · 0,13 % | 0,0 · 0,00 % | 0,2 · 0,00 % |
| sil-a-rua-2025/2025-09-05/cb-por-defecto-jpg | sin |  | 29500,3 | 0,2 · 0,32 % | 0,0 · 0,00 % | 0,2 · 0,00 % |
| sil-a-rua-2025/2025-09-05/oficial-10m | 10.0 |  | 13437,3 | 0,3 · 0,14 % | 0,2 · 0,05 % | 0,2 · 0,00 % |
| sil-a-rua-2025/2025-09-05/oficial-10m | sin |  | 11932,4 | 0,1 · 0,28 % | 0,0 · 0,00 % | 0,1 · 0,00 % |
| sil-a-rua-2025/2025-09-05/png-lineal | 20.0 | sí | 32986,2 | 0 (1,3) · 0,25 % | 0,6 · 0,00 % | 0,8 · 0,00 % |
| sil-a-rua-2025/2025-09-05/png-lineal | sin | sí | 31059,5 | 0 (0,4) · 0,37 % | 0,0 · 0,00 % | 0,2 · 0,00 % |
| tabua-2024/2024-09-30/cb-por-defecto | 20.0 |  | 6964,0 | 0,6 · 0,00 % | 0,1 · 0,00 % | 3,4 · 0,00 % |
| tabua-2024/2024-09-30/cb-por-defecto | sin |  | 5590,3 | 1,4 · 0,05 % | 0,0 · 0,00 % | 1,2 · 0,00 % |
| tabua-2024/2024-09-30/cb-por-defecto-60m | 60.0 | sí | 5613,8 | 0 (0,0) · 0,00 % | 0,0 · 0,00 % | 0,0 · 0,00 % |
| tabua-2024/2024-09-30/cb-por-defecto-60m | sin | sí | 5613,8 | 0 (0,0) · 0,00 % | 0,0 · 0,00 % | 0,0 · 0,00 % |
| tabua-2024/2024-09-30/cb-por-defecto-jpg | 20.0 |  | 4714,2 | 0,2 · 0,00 % | 0,0 · 0,00 % | 0,4 · 0,00 % |
| tabua-2024/2024-09-30/cb-por-defecto-jpg | sin |  | 4307,8 | 0,7 · 0,05 % | 0,0 · 0,00 % | 0,2 · 0,00 % |
| tabua-2024/2024-09-30/oficial-10m | 10.0 |  | 3475,6 | 1,5 · 0,01 % | 2,3 · 0,01 % | 5,8 · 0,01 % |
| tabua-2024/2024-09-30/oficial-10m | sin |  | 2490,2 | 0,3 · 0,05 % | 0,5 · 0,00 % | 0,7 · 0,00 % |
| tabua-2024/2024-09-30/png-lineal | 20.0 |  | 6950,8 | 0,6 · 0,00 % | 0,1 · 0,00 % | 3,4 · 0,00 % |
| tabua-2024/2024-09-30/png-lineal | sin |  | 5583,2 | 1,4 · 0,05 % | 0,0 · 0,00 % | 1,1 · 0,00 % |
| touvedo-2025/2025-08-06/cb-por-defecto | 20.0 |  | 6484,2 | 4,6 · 0,02 % | 4,9 · 0,04 % | 3,8 · 0,00 % |
| touvedo-2025/2025-08-06/cb-por-defecto | sin |  | 6117,8 | 2,0 · 0,00 % | 2,4 · 0,00 % | 1,9 · 0,00 % |
| touvedo-2025/2025-08-06/cb-por-defecto-60m | 60.0 |  | 6395,8 | 0,0 · 0,04 % | 0,0 · 0,00 % | 0,0 · 0,00 % |
| touvedo-2025/2025-08-06/cb-por-defecto-60m | sin |  | 6395,8 | 0,0 · 0,04 % | 0,0 · 0,00 % | 0,0 · 0,00 % |
| touvedo-2025/2025-08-06/cb-por-defecto-jpg | 20.0 |  | 6062,6 | 3,4 · 0,03 % | 2,8 · 0,04 % | 4,8 · 0,00 % |
| touvedo-2025/2025-08-06/cb-por-defecto-jpg | sin |  | 5734,0 | 0,6 · 0,02 % | 0,1 · 0,01 % | 0,1 · 0,00 % |
| touvedo-2025/2025-08-06/oficial-10m | 10.0 |  | 6266,1 | 3,4 · 0,03 % | 4,6 · 0,04 % | 3,2 · 0,00 % |
| touvedo-2025/2025-08-06/oficial-10m | sin |  | 5717,0 | 0,5 · 0,01 % | 0,8 · 0,00 % | 0,6 · 0,00 % |
| touvedo-2025/2025-08-06/png-lineal | 20.0 | sí | 6484,2 | 0 (4,6) · 0,02 % | 4,4 · 0,04 % | 3,8 · 0,00 % |
| touvedo-2025/2025-08-06/png-lineal | sin | sí | 6117,8 | 0 (2,0) · 0,00 % | 2,4 · 0,00 % | 1,9 · 0,00 % |
| vinuela-2023/2023-10-15/cb-por-defecto | 20.0 |  | 612,9 | 0,0 | 0,0 | 0,0 |
| vinuela-2023/2023-10-15/cb-por-defecto | sin |  | 647,6 | 0,0 | 0,0 | 0,0 |
| vinuela-2023/2023-10-15/cb-por-defecto-60m | 60.0 |  | 455,0 | 0,0 | 0,0 | 0,0 |
| vinuela-2023/2023-10-15/cb-por-defecto-60m | sin |  | 455,0 | 0,0 | 0,0 | 0,0 |
| vinuela-2023/2023-10-15/cb-por-defecto-jpg | 20.0 |  | 418,1 | 0,0 | 0,0 | 1,3 |
| vinuela-2023/2023-10-15/cb-por-defecto-jpg | sin |  | 426,0 | 0,0 | 0,0 | 0,7 |
| vinuela-2023/2023-10-15/oficial-10m | 10.0 |  | 45,1 | 0,0 | 0,0 | 0,0 |
| vinuela-2023/2023-10-15/oficial-10m | sin |  | 129,6 | 0,0 | 0,0 | 0,0 |
| vinuela-2023/2023-10-15/png-lineal | 20.0 |  | 613,0 | 0,0 | 0,0 | 0,0 |
| vinuela-2023/2023-10-15/png-lineal | sin |  | 645,6 | 0,0 | 0,0 | 0,0 |

## 6. Segundos por fila (fábrica y ganchos; la inferencia de SAM 2 solo la primera vez de cada carpeta)

| candidata | mediana s | máx s | filas | errores |
|---|---|---|---|---|
| sam2-agua-oscura | 0,12 | 0,68 | 100 | 0 |
| sam2-agua-oscura-quitar60 | 0,11 | 0,63 | 100 | 0 |
| sam2-agua | 0,14 | 72,30 | 100 | 0 |
| clasif_trozo_estricto | 1,68 | 12,92 | 100 | 0 |
| clasif_trozo | 1,61 | 11,54 | 100 | 0 |
| clasif_vaso_estricto | 1,61 | 12,75 | 100 | 0 |
| clasif_vaso | 1,68 | 10,60 | 100 | 0 |
