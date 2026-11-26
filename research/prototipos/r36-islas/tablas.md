# R36: todas las tablas

Generadas con `python3 research/prototipos/r36-islas/tabla.py` de los JSON de `resultados/` (`main` en `3dea903c`, con la referencia corregida a las 18:37). Celdas de las propuestas: hectáreas de islas que da · sin quemar según EMS (el criterio congelado) · la parte que es isla de EMS · cobertura; ✗ si el criterio congelado falla (sin quemar o cobertura < 0,5).
## Resumen, oficiales

**Escala real**

| Caso | Quemado EMS (ha) | Islas EMS (ha, n.º) | Inciertas (ha) | App: quemado (ha) | Recall del quemado | Error vs. quemado | Error vs. perímetro EMS | Islas que deja sin marcar | Las de ≥ 10 ha | De lo que deja sin marcar dentro de EMS, es isla | Dentro de la línea (ha) | Islas sin marcar dentro de la línea (ha) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Ávila-Madrid | 17 540 | 1 539 (4372) | 0 | 15 016 | 0,77 | −14 % | −21 % | 58 % | 82 % | 18 % | 22 664 | 825 |
| La Mierla | 26 839 | 4 653 (3348) | 0 | 19 980 | 0,70 | −26 % | −37 % | 81 % | 90 % | 32 % | 24 367 | 1 412 |
| Niebla | 3 306 | 174 (587) | 198 | 2 840 | 0,68 | −14 % | −18 % | 76 % | 43 % | 11 % | 4 130 | 79 |

**Escala 20 m supuestos**

| Caso | Quemado EMS (ha) | Islas EMS (ha, n.º) | Inciertas (ha) | App: quemado (ha) | Recall del quemado | Error vs. quemado | Error vs. perímetro EMS | Islas que deja sin marcar | Las de ≥ 10 ha | De lo que deja sin marcar dentro de EMS, es isla | Dentro de la línea (ha) | Islas sin marcar dentro de la línea (ha) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Ávila-Madrid | 17 540 | 1 539 (4372) | 0 | 14 252 | 0,75 | −19 % | −25 % | 69 % | 87 % | 19 % | 21 579 | 876 |
| La Mierla | 26 839 | 4 653 (3348) | 0 | 19 980 | 0,70 | −26 % | −37 % | 81 % | 90 % | 32 % | 25 593 | 1 747 |
| Niebla | 3 306 | 174 (587) | 198 | 2 682 | 0,65 | −19 % | −23 % | 79 % | 44 % | 11 % | 3 528 | 49 |

**Escala 60 m supuestos (main)**

| Caso | Quemado EMS (ha) | Islas EMS (ha, n.º) | Inciertas (ha) | App: quemado (ha) | Recall del quemado | Error vs. quemado | Error vs. perímetro EMS | Islas que deja sin marcar | Las de ≥ 10 ha | De lo que deja sin marcar dentro de EMS, es isla | Dentro de la línea (ha) | Islas sin marcar dentro de la línea (ha) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Ávila-Madrid | 17 540 | 1 539 (4372) | 0 | 13 643 | 0,73 | −22 % | −28 % | 77 % | 90 % | 20 % | 20 276 | 833 |
| La Mierla | 26 839 | 4 653 (3348) | 0 | 18 698 | 0,67 | −30 % | −41 % | 88 % | 93 % | 32 % | 20 307 | 578 |
| Niebla | 3 306 | 174 (587) | 198 | 2 566 | 0,62 | −22 % | −26 % | 81 % | 44 % | 10 % | 2 697 | 6 |

## Resumen, fuera

**Escala real**

| Caso | Quemado EMS (ha) | Islas EMS (ha, n.º) | Inciertas (ha) | App: quemado (ha) | Recall del quemado | Error vs. quemado | Error vs. perímetro EMS | Islas que deja sin marcar | Las de ≥ 10 ha | De lo que deja sin marcar dentro de EMS, es isla | Dentro de la línea (ha) | Islas sin marcar dentro de la línea (ha) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Sierra Oeste 24 jul (PNG, 20 m) | 8 374 | 569 (1284) | 0 | 8 684 | 0,89 | +4 % | −3 % | 26 % | 21 % | 14 % | 10 461 | 130 |
| Fermoselle 1 ago (PNG, 20 m) | 971 | 130 (120) | 0 | 1 104 | 0,98 | +14 % | +0 % | 28 % | 36 % | 70 % | 1 191 | 33 |
| Los Gallardos (JPEG, 12 m) | 3 198 | 65 (152) | 76 | 3 609 | 0,96 | +13 % | +11 % | 47 % | — | 22 % | 4 025 | 30 |
| Los Gallardos (JPEG, 24 m) | 3 218 | 62 (97) | 73 | 3 626 | 0,96 | +13 % | +11 % | 33 % | — | 14 % | 3 972 | 20 |
| Nules (JPEG, 12 m) | 6 951 | 362 (878) | 0 | 4 850 | 0,66 | −30 % | −34 % | 80 % | 98 % | 11 % | 6 694 | 250 |
| Nules (JPEG, 24 m) | 7 297 | 346 (493) | 0 | 4 764 | 0,61 | −35 % | −38 % | 78 % | 96 % | 9 % | 5 901 | 193 |

**Escala 20 m supuestos**

| Caso | Quemado EMS (ha) | Islas EMS (ha, n.º) | Inciertas (ha) | App: quemado (ha) | Recall del quemado | Error vs. quemado | Error vs. perímetro EMS | Islas que deja sin marcar | Las de ≥ 10 ha | De lo que deja sin marcar dentro de EMS, es isla | Dentro de la línea (ha) | Islas sin marcar dentro de la línea (ha) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Sierra Oeste 24 jul (PNG, 20 m) | 8 374 | 569 (1284) | 0 | 8 684 | 0,89 | +4 % | −3 % | 26 % | 21 % | 14 % | 10 461 | 130 |
| Fermoselle 1 ago (PNG, 20 m) | 971 | 130 (120) | 0 | 1 104 | 0,98 | +14 % | +0 % | 28 % | 36 % | 70 % | 1 191 | 33 |
| Los Gallardos (JPEG, 12 m) | 3 198 | 65 (152) | 76 | 3 539 | 0,96 | +11 % | +8 % | 60 % | — | 22 % | 3 896 | 39 |
| Los Gallardos (JPEG, 24 m) | 3 218 | 62 (97) | 73 | 3 626 | 0,96 | +13 % | +11 % | 33 % | — | 14 % | 4 132 | 20 |
| Nules (JPEG, 12 m) | 6 951 | 362 (878) | 0 | 4 614 | 0,63 | −34 % | −37 % | 88 % | 98 % | 11 % | 5 978 | 243 |
| Nules (JPEG, 24 m) | 7 297 | 346 (493) | 0 | 4 764 | 0,61 | −35 % | −38 % | 78 % | 96 % | 9 % | 6 331 | 217 |

**Escala 60 m supuestos (main)**

| Caso | Quemado EMS (ha) | Islas EMS (ha, n.º) | Inciertas (ha) | App: quemado (ha) | Recall del quemado | Error vs. quemado | Error vs. perímetro EMS | Islas que deja sin marcar | Las de ≥ 10 ha | De lo que deja sin marcar dentro de EMS, es isla | Dentro de la línea (ha) | Islas sin marcar dentro de la línea (ha) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Sierra Oeste 24 jul (PNG, 20 m) | 8 374 | 569 (1284) | 0 | 8 105 | 0,85 | −3 % | −9 % | 38 % | 35 % | 14 % | 9 794 | 161 |
| Fermoselle 1 ago (PNG, 20 m) | 971 | 130 (120) | 0 | 1 058 | 0,98 | +9 % | −4 % | 46 % | 55 % | 73 % | 1 090 | 30 |
| Los Gallardos (JPEG, 12 m) | 3 198 | 65 (152) | 76 | 3 490 | 0,95 | +9 % | +7 % | 69 % | — | 22 % | 3 566 | 14 |
| Los Gallardos (JPEG, 24 m) | 3 218 | 62 (97) | 73 | 3 522 | 0,95 | +9 % | +7 % | 57 % | — | 17 % | 3 662 | 29 |
| Nules (JPEG, 12 m) | 6 951 | 362 (878) | 0 | 4 392 | 0,61 | −37 % | −40 % | 93 % | 98 % | 11 % | 4 539 | 38 |
| Nules (JPEG, 24 m) | 7 297 | 346 (493) | 0 | 4 447 | 0,58 | −39 % | −42 % | 89 % | 98 % | 9 % | 4 709 | 60 |

## Clases

**Escala real**: islas que deja sin marcar, por tamaño, y quién marca el resto (ha)

| Caso | Tamaño | Islas (n.º) | Islas (ha) | Sin marcar | Marca el cierre | Marca «posible» o «bajo» | Marca «probable» | Sin marcar pero dentro de la línea (ha) |
|---|---|---|---|---|---|---|---|---|
| Ávila-Madrid | < 1 ha | 4125 | 522 | 32 % | 170 | 172 | 11 | 147 |
| Ávila-Madrid | 1–10 ha | 227 | 572 | 64 % | 112 | 90 | 6 | 349 |
| Ávila-Madrid | 10–50 ha | 19 | 389 | 83 % | 34 | 32 | 1 | 288 |
| Ávila-Madrid | ≥ 50 ha | 1 | 56 | 73 % | 5 | 10 | 0 | 41 |
| La Mierla | < 1 ha | 3044 | 540 | 40 % | 156 | 161 | 4 | 121 |
| La Mierla | 1–10 ha | 261 | 719 | 73 % | 143 | 52 | 0 | 401 |
| La Mierla | 10–50 ha | 30 | 579 | 86 % | 61 | 22 | 0 | 416 |
| La Mierla | ≥ 50 ha | 13 | 2 815 | 90 % | 75 | 186 | 11 | 474 |
| Niebla | < 1 ha | 553 | 57 | 82 % | 4 | 6 | 0 | 29 |
| Niebla | 1–10 ha | 32 | 85 | 85 % | 5 | 7 | 1 | 42 |
| Niebla | 10–50 ha | 2 | 32 | 43 % | 2 | 12 | 4 | 8 |
| Sierra Oeste 24 jul (PNG, 20 m) | < 1 ha | 1198 | 191 | 18 % | 49 | 101 | 7 | 26 |
| Sierra Oeste 24 jul (PNG, 20 m) | 1–10 ha | 78 | 211 | 37 % | 41 | 89 | 2 | 68 |
| Sierra Oeste 24 jul (PNG, 20 m) | 10–50 ha | 8 | 167 | 21 % | 48 | 82 | 1 | 36 |
| Fermoselle 1 ago (PNG, 20 m) | < 1 ha | 104 | 15 | 9 % | 6 | 8 | 0 | 1 |
| Fermoselle 1 ago (PNG, 20 m) | 1–10 ha | 12 | 27 | 15 % | 10 | 13 | 0 | 1 |
| Fermoselle 1 ago (PNG, 20 m) | 10–50 ha | 4 | 88 | 36 % | 29 | 27 | 0 | 31 |
| Los Gallardos (JPEG, 12 m) | < 1 ha | 142 | 27 | 27 % | 9 | 10 | 1 | 7 |
| Los Gallardos (JPEG, 12 m) | 1–10 ha | 10 | 38 | 60 % | 7 | 8 | 0 | 23 |
| Los Gallardos (JPEG, 24 m) | < 1 ha | 87 | 24 | 17 % | 7 | 11 | 1 | 4 |
| Los Gallardos (JPEG, 24 m) | 1–10 ha | 10 | 38 | 43 % | 12 | 9 | 0 | 16 |
| Nules (JPEG, 12 m) | < 1 ha | 811 | 113 | 53 % | 38 | 14 | 0 | 42 |
| Nules (JPEG, 12 m) | 1–10 ha | 64 | 183 | 90 % | 14 | 4 | 0 | 144 |
| Nules (JPEG, 12 m) | 10–50 ha | 3 | 66 | 97 % | 0 | 1 | 0 | 64 |
| Nules (JPEG, 24 m) | < 1 ha | 424 | 98 | 50 % | 30 | 18 | 0 | 24 |
| Nules (JPEG, 24 m) | 1–10 ha | 66 | 182 | 86 % | 20 | 5 | 0 | 123 |
| Nules (JPEG, 24 m) | 10–50 ha | 3 | 66 | 96 % | 2 | 1 | 0 | 46 |

## Propuestas

**Escala real**

| Caso | Islas EMS (ha) | P1: ha · sin quemar · isla de EMS · cobertura | P2 | P3 | P4 | P3: quemado acertado perdido | P4: quemado acertado perdido |
|---|---|---|---|---|---|---|---|
| Ávila-Madrid | 1 539 | 8 852 · 63 % · 10 % · 57 % ✓ | 2 560 · 88 % · 12 % · 21 % ✗ | 2 578 · 88 % · 13 % · 21 % ✗ | 3 171 · 90 % · 8 % · 16 % ✗ | 0,02 % | 0,47 % |
| La Mierla | 4 653 | 7 054 · 56 % · 46 % · 70 % ✓ | 2 989 · 82 % · 68 % · 44 % ✗ | 3 050 · 82 % · 68 % · 45 % ✗ | 3 132 · 78 % · 67 % · 45 % ✗ | 0,07 % | 0,99 % |
| Niebla | 174 | 1 458 · 40 % · 7 % · 61 % ✗ | 292 · 66 % · 15 % · 24 % ✗ | 293 · 66 % · 15 % · 24 % ✗ | 132 · 79 % · 25 % · 19 % ✗ | 0,01 % | 0,37 % |
| Sierra Oeste 24 jul (PNG, 20 m) | 569 | 2 052 · 68 % · 6 % · 23 % ✗ | 879 · 72 % · 8 % · 12 % ✗ | 1 003 · 68 % · 9 % · 16 % ✗ | 1 199 · 98 % · 15 % · 31 % ✗ | 0,96 % | 0,19 % |
| Fermoselle 1 ago (PNG, 20 m) | 130 | 97 · 95 % · 34 % · 25 % ✗ | 27 · 98 % · 33 % · 7 % ✗ | 33 · 94 % · 42 % · 10 % ✗ | 160 · 99 % · 42 % · 52 % ✓ | 0,13 % | 0,16 % |
| Los Gallardos (JPEG, 12 m) | 65 | 508 · 86 % · 6 % · 46 % ✗ | 6 · 96 % · 7 % · 1 % ✗ | 6 · 96 % · 8 % · 1 % ✗ | — | 0,00 % | — |
| Los Gallardos (JPEG, 24 m) | 62 | 441 · 86 % · 5 % · 33 % ✗ | 4 · 100 % · 0 % · 0 % ✗ | 4 · 100 % · 0 % · 0 % ✗ | — | 0,00 % | — |
| Nules (JPEG, 12 m) | 362 | 1 968 · 48 % · 13 % · 70 % ✗ | 677 · 72 % · 24 % · 45 % ✗ | 684 · 72 % · 24 % · 46 % ✗ | — | 0,04 % | — |
| Nules (JPEG, 24 m) | 346 | 1 402 · 45 % · 14 % · 56 % ✗ | 310 · 78 % · 33 % · 29 % ✗ | 315 · 78 % · 33 % · 30 % ✗ | — | 0,02 % | — |

Fuera de muestra, a esta escala: P1 falla en 6 de 6; P2 falla en 6 de 6; P3 falla en 5 de 5. P4 no tiene casos sin ver.

**Escala 20 m supuestos**

| Caso | Islas EMS (ha) | P1: ha · sin quemar · isla de EMS · cobertura | P2 | P3 | P4 | P3: quemado acertado perdido | P4: quemado acertado perdido |
|---|---|---|---|---|---|---|---|
| Ávila-Madrid | 1 539 | 8 407 · 62 % · 11 % · 60 % ✓ | 2 101 · 91 % · 13 % · 18 % ✗ | 2 102 · 91 % · 13 % · 18 % ✗ | 2 739 · 91 % · 8 % · 14 % ✗ | 0,00 % | 0,41 % |
| La Mierla | 4 653 | 8 450 · 55 % · 39 % · 71 % ✓ | 3 785 · 79 % · 55 % · 45 % ✗ | 3 846 · 79 % · 56 % · 46 % ✗ | 3 331 · 78 % · 64 % · 45 % ✗ | 0,07 % | 1,00 % |
| Niebla | 174 | 1 437 · 36 % · 7 % · 55 % ✗ | 259 · 63 % · 15 % · 23 % ✗ | 259 · 63 % · 15 % · 23 % ✗ | 91 · 72 % · 34 % · 17 % ✗ | 0,00 % | 0,32 % |
| Sierra Oeste 24 jul (PNG, 20 m) | 569 | 2 052 · 68 % · 6 % · 23 % ✗ | 879 · 72 % · 8 % · 12 % ✗ | 1 003 · 68 % · 9 % · 16 % ✗ | 1 199 · 98 % · 15 % · 31 % ✗ | 0,96 % | 0,19 % |
| Fermoselle 1 ago (PNG, 20 m) | 130 | 97 · 95 % · 34 % · 25 % ✗ | 27 · 98 % · 33 % · 7 % ✗ | 33 · 94 % · 42 % · 10 % ✗ | 160 · 99 % · 42 % · 52 % ✓ | 0,13 % | 0,16 % |
| Los Gallardos (JPEG, 12 m) | 65 | 498 · 81 % · 8 % · 60 % ✓ | 5 · 98 % · 9 % · 1 % ✗ | 5 · 98 % · 9 % · 1 % ✗ | — | 0,00 % | — |
| Los Gallardos (JPEG, 24 m) | 62 | 506 · 87 % · 4 % · 33 % ✗ | 4 · 100 % · 0 % · 0 % ✗ | 4 · 100 % · 0 % · 0 % ✗ | — | 0,00 % | — |
| Nules (JPEG, 12 m) | 362 | 1 524 · 46 % · 16 % · 67 % ✗ | 352 · 81 % · 38 % · 37 % ✗ | 353 · 81 % · 38 % · 37 % ✗ | — | 0,00 % | — |
| Nules (JPEG, 24 m) | 346 | 1 681 · 46 % · 13 % · 63 % ✗ | 429 · 75 % · 28 % · 35 % ✗ | 434 · 75 % · 28 % · 36 % ✗ | — | 0,02 % | — |

Fuera de muestra, a esta escala: P1 falla en 5 de 6; P2 falla en 6 de 6; P3 falla en 5 de 5. P4 no tiene casos sin ver.

**Escala 60 m supuestos (main)**

| Caso | Islas EMS (ha) | P1: ha · sin quemar · isla de EMS · cobertura | P2 | P3 | P4 | P3: quemado acertado perdido | P4: quemado acertado perdido |
|---|---|---|---|---|---|---|---|
| Ávila-Madrid | 1 539 | 8 195 · 60 % · 12 % · 65 % ✓ | 1 780 · 91 % · 14 % · 16 % ✗ | 1 780 · 91 % · 14 % · 16 % ✗ | 2 329 · 90 % · 9 % · 14 % ✗ | 0,00 % | 0,36 % |
| La Mierla | 4 653 | 4 081 · 50 % · 46 % · 40 % ✗ | 1 034 · 84 % · 80 % · 18 % ✗ | 1 035 · 84 % · 80 % · 18 % ✗ | 1 313 · 78 % · 70 % · 20 % ✗ | 0,00 % | 0,75 % |
| Niebla | 174 | 332 · 35 % · 7 % · 13 % ✗ | 14 · 55 % · 12 % · 1 % ✗ | 14 · 55 % · 12 % · 1 % ✗ | 49 · 80 % · 55 % · 15 % ✗ | 0,00 % | 0,26 % |
| Sierra Oeste 24 jul (PNG, 20 m) | 569 | 1 827 · 54 % · 10 % · 32 % ✗ | 526 · 60 % · 15 % · 14 % ✗ | 549 · 59 % · 15 % · 14 % ✗ | 807 · 97 % · 22 % · 30 % ✗ | 0,20 % | 0,15 % |
| Fermoselle 1 ago (PNG, 20 m) | 130 | 67 · 88 % · 84 % · 43 % ✗ | 14 · 94 % · 93 % · 10 % ✗ | 15 · 91 % · 90 % · 11 % ✗ | 99 · 98 % · 69 % · 52 % ✓ | 0,06 % | 0,15 % |
| Los Gallardos (JPEG, 12 m) | 65 | 160 · 65 % · 20 % · 50 % ✗ | 1 · 94 % · 79 % · 1 % ✗ | 1 · 94 % · 79 % · 1 % ✗ | — | 0,00 % | — |
| Los Gallardos (JPEG, 24 m) | 62 | 183 · 68 % · 17 % · 51 % ✓ | 0 · — · — · 0 % ✗ | 0 · — · — · 0 % ✗ | — | 0,00 % | — |
| Nules (JPEG, 12 m) | 362 | 602 · 26 % · 23 % · 38 % ✗ | 80 · 78 % · 78 % · 17 % ✗ | 80 · 78 % · 78 % · 17 % ✗ | — | 0,00 % | — |
| Nules (JPEG, 24 m) | 346 | 646 · 30 % · 20 % · 38 % ✗ | 70 · 80 % · 74 % · 15 % ✗ | 70 · 80 % · 74 % · 15 % ✗ | — | 0,00 % | — |

Fuera de muestra, a esta escala: P1 falla en 5 de 6; P2 falla en 6 de 6; P3 falla en 5 de 5. P4 no tiene casos sin ver.

## P4

**P4, escala real**: lo que hace en la máscara

| Caso | Escena previa | Quita (ha) | Error vs. quemado EMS: app → P4 | Islas sin marcar: app → P4 | Quemado acertado perdido |
|---|---|---|---|---|---|
| Ávila-Madrid | `sierra-oeste-2026/2026-07-16_S2A` | 230 | −14 % → −16 % | 58 % → 62 % | 0,47 % |
| La Mierla | `la-mierla-2026/2026-07-06_S2B` | 429 | −26 % → −27 % | 81 % → 85 % | 0,99 % |
| Niebla | `niebla-2026/2026-08-05_S2A` | 42 | −14 % → −15 % | 76 % → 87 % | 0,37 % |
| Sierra Oeste 24 jul (PNG, 20 m) | `sierra-oeste-2026/2026-07-16_S2A` | 401 | +4 % → −1 % | 26 % → 49 % | 0,19 % |
| Fermoselle 1 ago (PNG, 20 m) | `fermoselle-2026/2026-07-27_S2C` | 84 | +14 % → +5 % | 28 % → 61 % | 0,16 % |

**P4, escala 60 m supuestos (main)**: lo que hace en la máscara

| Caso | Escena previa | Quita (ha) | Error vs. quemado EMS: app → P4 | Islas sin marcar: app → P4 | Quemado acertado perdido |
|---|---|---|---|---|---|
| Ávila-Madrid | `sierra-oeste-2026/2026-07-16_S2A` | 118 | −22 % → −23 % | 77 % → 78 % | 0,36 % |
| La Mierla | `la-mierla-2026/2026-07-06_S2B` | 302 | −30 % → −32 % | 88 % → 91 % | 0,75 % |
| Niebla | `niebla-2026/2026-08-05_S2A` | 29 | −22 % → −23 % | 81 % → 90 % | 0,26 % |
| Sierra Oeste 24 jul (PNG, 20 m) | `sierra-oeste-2026/2026-07-16_S2A` | 305 | −3 % → −7 % | 38 % → 56 % | 0,15 % |
| Fermoselle 1 ago (PNG, 20 m) | `fermoselle-2026/2026-07-27_S2C` | 58 | +9 % → +3 % | 46 % → 68 % | 0,15 % |
