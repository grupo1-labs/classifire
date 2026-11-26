# Generalización: el análisis en incendios de otros sitios (R16)

R16. Investigación de la noche del 14 al 15 oct 2026. [Prototipo y resultados](../prototipos/r16-generalizacion/).

## En corto

- **El área quemada aguanta fuera de Sierra Oeste en 6 de 8 incendios.** Con `png-lineal` sin escala, como el jueves, el IoU va de 0,77 a 0,91 (Sierra Oeste, 24 jul: 0,755). El error de área solo queda dentro de ±10 % en 3 (Aragón, Ferreruela y Varnavas) (§2).
- **Los dos fallos son de omisión, no de falso positivo.** En Trancoso, el 67 % del quemado de EMS va bajo un humo tenue que ni SCL ni nuestro detector de humo marcan, y su NBR queda entre −0,1 y 0,1. En Tenerife, EMS dibuja una envolvente gruesa bajo humo y nubes, y no marcamos el 96 % (§3).
- **El falso positivo nuevo más grande es el pasto seco del sur a principios de verano.** En Huelva (9 jun), el control marca 1.893 ha sin incendio, casi 4 veces el control de Sierra Oeste (491 ha), y el 99 % es «posible». Con el umbral de NBR a −0,15 en vez de −0,1, Huelva baja a 31 ha y su IoU sube de 0,77 a 0,83 (§4–§5).
- **Tipos de falso positivo que no habíamos visto en Sierra Oeste:** un casco urbano compacto entero (56 ha de un pueblo, 140 ha en total en Castellón), suelo volcánico oscuro y cultivos sobre picón (Tenerife, de 196 a 359 ha), suelo rojo labrado y parcelas forestales sin cubierta (Huelva) (§4).
- **Mucho de lo que sobra es real pero ajeno:** cicatrices de EFFIS de años anteriores, una cicatriz de 2026 sin EFFIS que ya está en el control (155 ha en Castellón) y quemado del mismo día que EMS no delimita. En Varnavas, Trancoso y Evros, lo real ajeno pesa más que el error nuestro (§4).
- **No hay un umbral de NBR que valga para todos.** −0,15 es el mejor en Huelva, Ferreruela y Varnavas; 0 es el mejor en Evros y Trancoso, pero con él los controles marcan de 1.200 a 19.600 ha (§5).
- **El fuego activo generaliza mal en `png-lineal`.** Encuentra 9 de las 338 llamas de EMS, frente a 129 con el SWIR por defecto de Copernicus Browser. En Sierra Oeste, el 24 jul, encuentra 8 de 11 (§6).
- **Reglas medidas fuera de muestra.** Quitar los trozos «posibles» de menos de 1 ha cumple el criterio de R05 en todo (pérdida máxima 0,56 %) y quita 1.490 ha el día de EMS. La regla nueva de parcelas rectas también lo cumple, pero quita poco (394 ha).
- **Quitar todo trozo sin ningún píxel «probable»** (histéresis) quitaría 10.933 ha el día de EMS y 12.528 ha en los controles, pero **no cumple**: en Trancoso pierde hasta el 6,9 % del quemado de EMS, y en Castellón el 1,0–1,15 %. Conservar lo que queda a menos de 2 km de un píxel «probable» no lo arregla: Trancoso sigue perdiendo el 3,1 %. Las reglas que deciden solo por el nivel caen con el quemado leve bajo humo tenue (§7).
- **Para R24:** `medir.py` lo repite todo con un comando y acepta reglas enchufables. Sierra Oeste, medida igual, reproduce exactamente las líneas base de F1 (§2, §9).

## 1. Cómo se ha medido

**Incendios.** Ocho activaciones de Copernicus EMS Rapid Mapping de 2023 a 2026 cuya delineación (`DEL`, con `observedEventA`) sale de una imagen Sentinel-2 del mismo día que la nuestra. Se eligieron entre las 346 activaciones de EMSR560 a EMSR905 (lista en `data/external/r16-generalizacion/ems-lista/`). Paisajes distintos: llanura costera, secano, sierra mediterránea, meseta granítica, pinar periurbano, montaña baja y volcán; en España, Portugal y Grecia. Cada uno tiene un **control** sin fuego de 7 a 20 días antes, el menos nuboso (`buscar_fechas.py`).

| Id | Activación y producto | Imagen de EMS (UTC) | Nuestra escena | Control |
| --- | --- | --- | --- | --- |
| huelva-2026 | EMSR881 AOI01_DEL_M0 (Gibraleón) | 2026-06-09 11:06 | S2B 11:21 | 2026-05-27 |
| aragon-2026 | EMSR896 AOI01_DEL_M1 (Asín) | 2026-07-18 10:46 | S2C 10:59 | 2026-07-06 |
| castellon-2026 | EMSR905 AOI01_DEL_M4 (Artana) | 2026-07-30 10:47 | S2A 11:00 | 2026-07-23 |
| trancoso-2025 | EMSR831 AOI01_DEL_M0 (Trancoso) | 2025-08-11 11:21 | S2C 11:30 | 2025-08-03 |
| ferreruela-2025 | EMSR837 AOI06_DEL_M0 (Ferreruela) | 2025-08-16 11:21 | S2B 11:29 | 2025-07-31 |
| varnavas-2024 | EMSR746 AOI01_DEL_M0 (Varnavas) | 2024-08-12 09:05 | S2B 09:19 | 2024-08-02 |
| evros-2023 | EMSR686 AOI01_DEL_M0 (Aristino) | 2023-08-20 08:56 | S2A 09:09 | 2023-08-05 |
| tenerife-2023 | EMSR685 AOI01_DEL_M0 (Candelaria) | 2023-08-18 11:52 | S2A 11:53 | 2023-08-08 |

**Datos.** Las escenas se bajan de Earth Search con una copia de `scripts/descargar_escenas.py` que usa la UTM de cada zona (el original fija la 30N). Los casos se generan con `scripts/generar_casos.py`, y EMS solo con sus delineaciones. Las capas de apoyo son ESA WorldCover 2021 (AWS), la severidad de EFFIS 2018–2025 (un ráster por año, como R05), y el SCL y el NBR de las bandas de las dos escenas. Todo va en `data/external/r16-generalizacion/` (2,4 GB).

**Análisis.** Es la cadena de la CLI, sin tocarla: `load` y el registro de detectores con las opciones por defecto. En el `png-lineal` sin escala de cada incendio se comprobó que la CLI da exactamente la misma área quemada (8 de 8, y también en Sierra Oeste; de 0,4 a 7,4 s por análisis según la carga de la máquina compartida). Hay 4 casos (`png-lineal`, `cb-por-defecto`, `cb-por-defecto-jpg` y `cb-por-defecto-60m`). Cada uno se mide sin escala y con su escala (20 o 60 m), en el día de EMS y en el control: 128 análisis. Además se mide Sierra Oeste igual (24 y 26 jul, con el control del 16 jul), como referencia **en muestra**: 32 análisis más.

**Métricas.** Las de R09 (`r09_ref`): IoU, CE, OE y error de área en el dominio de EMS, y el recall de las llamas de EMS a 40 m. Las capas de EMS se simplifican a 2 m para rasterizarlas deprisa; en Aragón el OE cambia en 0,0001.

**Lo que sobra.** Hay tres zonas: en el dominio de EMS, lo marcado a más de 40 m de su borde; fuera del dominio, todo lo marcado; y en el control, todo lo marcado. Cada trozo (8-conexo) recibe la primera explicación que le encaja, en este orden:

1. Mismo incendio fuera del dominio: a ≤ 100 m de lo quemado de EMS.
2. Quemado reciente que EMS no delimita: dNBR del control al día ≥ 0,27 y NBR < 0,1, fuera de cultivos.
3. Cicatriz vieja: EFFIS de un año anterior.
4. Cicatriz de este año, ya en el control: EFFIS de este año, NBR bajo en el control y mayoría «probable».
5. Dudoso: EFFIS de este año sin esa señal. EFFIS no fecha el fuego dentro del año, así que puede ser lo que este incendio quemará después.
6. Agua y orillas: a ≤ 40 m de agua de SCL o de WorldCover.
7. Nube, sombra o humo de SCL.
8. Cicatriz sin EFFIS, ya en el control: mayoría «probable» y marcada también en el control.
9. Zona que arderá después: solo en el control, dentro del quemado futuro de EMS.
10. Cultivo con cambio fuerte.
11. Estable (también en el control) o cambio reciente, con la clase de WorldCover.

Las 1–4 y la 8 son **reales pero ajenas**; la 5 es **dudosa**; el resto es **error nuestro**. No es un mapa validado: es una explicación física por trozo, revisada a ojo con las miniaturas.

## 2. Cuánto acierta

Sobrante: real, ajeno / error nuestro / dudoso, en ha. En el dominio de EMS, a más de 40 m de su borde; fuera del dominio, todo; en el control, todo lo marcado.

| Incendio | EMS | Fecha | Paisaje | EMS ha | IoU | CE | OE | Error de área | Sobra en el dominio | Sobra fuera del dominio | Control: marcado (real / nuestro / dudoso) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| huelva-2026 | EMSR881 AOI01_DEL_M0 | 2026-06-09 | llanura costera: eucalipto, pinar y cultivos | 3.783 | 0,770 | 20,3 % | 4,2 % | 24,4 % | 6 / 518 / 0 | 21 / 702 / 0 | 1.893 (3 / 1.890 / 0) |
| aragon-2026 | EMSR896 AOI01_DEL_M1 | 2026-07-18 | secano cerealista y matorral (Cinco Villas) | 10.667 | 0,813 | 11,0 % | 9,6 % | 4,0 % | 60 / 78 / 0 | 86 / 0 / 0 | 157 (0 / 157 / 0) |
| castellon-2026 | EMSR905 AOI01_DEL_M4 | 2026-07-30 | sierra mediterránea costera: alcornoque, pinar y matorral | 7.159 | 0,792 | 4,5 % | 17,7 % | -12,9 % | 2 / 137 / 0 | 157 / 9 / 0 | 122 (0 / 122 / 0) |
| trancoso-2025 | EMSR831 AOI01_DEL_M0 | 2025-08-11 | meseta granítica: pinar, matorral y pasto (Portugal) | 8.218 | 0,314 | 12,9 % | 67,0 % | -62,0 % | 95 / 90 / 29 | 64 / 0 / 0 | 132 (0 / 68 / 64) |
| ferreruela-2025 | EMSR837 AOI06_DEL_M0 | 2025-08-16 | secano y matorral de la meseta (Zamora) | 6.130 | 0,913 | 5,7 % | 3,5 % | 3,5 % | 93 / 114 / 3 | 1 / 0 / 0 | 231 (120 / 111 / 0) |
| varnavas-2024 | EMSR746 AOI01_DEL_M0 | 2024-08-12 | pinar periurbano del Ática (Grecia) | 8.594 | 0,892 | 9,4 % | 1,8 % | 9,9 % | 205 / 50 / 3 | 14 / 69 / 0 | 154 (137 / 16 / 1) |
| evros-2023 | EMSR686 AOI01_DEL_M0 | 2023-08-20 | pinar y encinar de montaña baja, costa (Grecia) | 5.041 | 0,772 | 4,9 % | 19,6 % | -14,9 % | 90 / 17 / 6 | 0 / 9 / 0 | 15 (14 / 1 / 0) |
| tenerife-2023 | EMSR685 AOI01_DEL_M0 | 2023-08-18 | pinar canario sobre suelo volcánico, montaña | 5.874 | 0,039 | 20,8 % | 96,0 % | -95,0 % | 14 / 8 / 32 | 2 / 196 / 36 | 475 (14 / 359 / 102) |
| sierra-oeste-24jul | EMSR900 AOI03_DEL_M0 | 2026-07-24 | Sierra Oeste, EN MUESTRA: pinar, encinar, pasto y embalses | 8.248 | 0,755 | 12,6 % | 15,4 % | -1,7 % | 116 / 176 / 0 | 5.036 / 335 / 0 | 491 (338 / 153 / 0) |
| sierra-oeste-26jul | EMSR900 AOI02_DEL_M2+AOI03_DEL_M2 | 2026-07-26 | Sierra Oeste, EN MUESTRA (26 jul, S2B) | 17.506 | 0,808 | 8,8 % | 12,4 % | -0,5 % | 27 / 174 / 0 | 7 / 18 / 0 | 491 (338 / 153 / 0) |

**Por formato y escala** (IoU / error de área):

| Incendio | cb-por-defecto sin escala | cb-por-defecto 20 m | cb-por-defecto-60m sin escala | cb-por-defecto-60m 60 m | cb-por-defecto-jpg sin escala | cb-por-defecto-jpg 20 m | png-lineal sin escala | png-lineal 20 m |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| huelva-2026 | 0,83 / 15 % | 0,80 / 24 % | 0,72 / 35 % | 0,72 / 35 % | 0,82 / 10 % | 0,80 / 16 % | 0,77 / 24 % | 0,64 / 56 % |
| aragon-2026 | 0,81 / 4 % | 0,81 / 11 % | 0,83 / 9 % | 0,83 / 9 % | 0,80 / -2 % | 0,81 / 4 % | 0,81 / 4 % | 0,81 / 12 % |
| castellon-2026 | 0,79 / -13 % | 0,79 / -3 % | 0,79 / -10 % | 0,79 / -10 % | 0,75 / -21 % | 0,76 / -15 % | 0,79 / -13 % | 0,79 / -3 % |
| trancoso-2025 | 0,33 / -57 % | 0,39 / -49 % | 0,35 / -54 % | 0,35 / -54 % | 0,29 / -64 % | 0,32 / -60 % | 0,31 / -62 % | 0,36 / -55 % |
| ferreruela-2025 | 0,91 / 4 % | 0,89 / 9 % | 0,89 / 7 % | 0,89 / 7 % | 0,90 / 0 % | 0,90 / 4 % | 0,91 / 4 % | 0,90 / 8 % |
| varnavas-2024 | 0,89 / 10 % | 0,87 / 14 % | 0,86 / 15 % | 0,86 / 15 % | 0,89 / 9 % | 0,88 / 12 % | 0,89 / 10 % | 0,87 / 14 % |
| evros-2023 | 0,77 / -14 % | 0,81 / -6 % | 0,80 / -5 % | 0,80 / -5 % | 0,72 / -20 % | 0,76 / -14 % | 0,77 / -15 % | 0,82 / -7 % |
| tenerife-2023 | 0,06 / -93 % | 0,07 / -92 % | 0,07 / -92 % | 0,07 / -92 % | 0,06 / -94 % | 0,06 / -93 % | 0,04 / -95 % | 0,05 / -95 % |
| sierra-oeste-24jul | 0,76 / -1 % | 0,77 / 6 % | 0,77 / 4 % | 0,77 / 4 % | 0,73 / -7 % | 0,75 / -2 % | 0,75 / -2 % | 0,77 / 5 % |
| sierra-oeste-26jul | 0,81 / -1 % | 0,80 / 10 % | 0,80 / 4 % | 0,80 / 4 % | 0,77 / -9 % | 0,78 / -2 % | 0,81 / -1 % | 0,80 / 10 % |

- **Sierra Oeste, medida con el mismo script**, da exactamente las líneas base de F1 (`tests/baselines/f1.json`): IoU 0,7547 y −1,73 % el 24 jul, y 491,0 ha en el control. La cadena de medida es la misma que la de la aceptación. El catálogo reparte ese control en 338 ha reales (Las Navas 2025 y El Barraco 2026) y 153 ha de error nuestro. El sondeo del 14 oct, a mano, dio 344 y 120–135 ha: las explicaciones automáticas cuadran.
- **Comparado con Sierra Oeste** (24 jul, `png-lineal` sin escala: IoU 0,755 y −1,7 %), seis incendios igualan o mejoran el IoU. Ferreruela (0,91) y Varnavas (0,89) son los mejores: frentes nítidos y sin humo.
- **Sin escala no es lo mismo que 20 m.** Sin escala, los filtros suponen 60 m/px (`filter_scale_m`): la cercanía al incendio principal y el cierre usan radios 3 veces más cortos en píxeles. En Huelva, con 20 m dados, el cierre añade 1.638 ha (frente a 638) y el IoU baja de 0,77 a 0,64. En Evros y Trancoso, los 20 m ayudan (IoU de 0,77 a 0,82).
- **`cb-por-defecto-60m` da lo mismo con o sin escala**, porque sin escala ya supone 60 m.

**Área marcada en el control** (ha; entre paréntesis, la parte que es error nuestro):

| Incendio | cb-por-defecto sin escala | cb-por-defecto 20 m | cb-por-defecto-60m sin escala | cb-por-defecto-60m 60 m | cb-por-defecto-jpg sin escala | cb-por-defecto-jpg 20 m | png-lineal sin escala | png-lineal 20 m |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| huelva-2026 | 1.984 (1.980) | 1.186 (1.186) | 413 (413) | 413 (413) | 1.099 (1.095) | 677 (677) | 1.893 (1.890) | 1.154 (1.154) |
| aragon-2026 | 247 (242) | 93 (93) | 64 (64) | 64 (64) | 126 (125) | 116 (115) | 157 (157) | 79 (79) |
| castellon-2026 | 122 (122) | 130 (130) | 128 (128) | 128 (128) | 109 (109) | 114 (114) | 122 (122) | 130 (130) |
| trancoso-2025 | 142 (73) | 65 (65) | 18 (18) | 18 (18) | 63 (48) | 44 (44) | 132 (68) | 56 (55) |
| ferreruela-2025 | 297 (131) | 158 (24) | 106 (7) | 106 (7) | 182 (105) | 102 (10) | 231 (111) | 157 (24) |
| varnavas-2024 | 161 (23) | 210 (72) | 152 (24) | 152 (24) | 132 (1) | 130 (3) | 154 (16) | 193 (55) |
| evros-2023 | 173 (132) | 103 (97) | 67 (65) | 67 (65) | 13 (13) | 20 (20) | 15 (1) | 19 (5) |
| tenerife-2023 | 481 (365) | 334 (320) | 169 (169) | 169 (169) | 349 (261) | 346 (271) | 475 (359) | 315 (301) |
| sierra-oeste-24jul | 500 (161) | 476 (132) | 645 (52) | 645 (52) | 1.489 (634) | 737 (112) | 491 (153) | 478 (134) |
| sierra-oeste-26jul | 500 (161) | 476 (132) | 645 (52) | 645 (52) | 1.489 (634) | 737 (112) | 491 (153) | 478 (134) |

El control de Sierra Oeste del 16 jul marcaba 491 ha con `png-lineal` sin escala (`tests/baselines/f1.json`). Fuera de Sierra Oeste el control va de 15 ha (Evros) a 1.893 ha (Huelva).

## 3. Lo que falta

| Incendio | Falta (ha) | bajo el humo que detectamos | nube o sombra (SCL) | NBR < -0.1: lo quitan los filtros | quemado leve: -0.1 ≤ NBR < 0,1 | sin señal: NBR ≥ 0,1 |
| --- | --- | --- | --- | --- | --- | --- |
| huelva-2026 | 167 | 0 | 0 | 0 | 152 | 14 |
| aragon-2026 | 1.052 | 34 | 323 | 59 | 473 | 163 |
| castellon-2026 | 1.283 | 3 | 0 | 0 | 970 | 311 |
| trancoso-2025 | 5.525 | 855 | 389 | 176 | 3.886 | 220 |
| ferreruela-2025 | 215 | 0 | 0 | 0 | 187 | 27 |
| varnavas-2024 | 152 | 22 | 1 | 1 | 107 | 21 |
| evros-2023 | 995 | 180 | 32 | 6 | 507 | 270 |
| tenerife-2023 | 5.646 | 1.917 | 2.270 | 28 | 583 | 849 |
| sierra-oeste-24jul | 1.287 | 278 | 7 | 24 | 522 | 456 |
| sierra-oeste-26jul | 2.250 | 1.344 | 1 | 3 | 843 | 59 |

- **Quemado leve, con NBR entre −0,1 y 0,1:** es la primera causa en 7 de 8 incendios. En Castellón son 970 ha dentro del perímetro de EMS; en la vista general salen como islas azules.
- **Trancoso:** el área quemada se ve en la SWIR, pero cubierta por un humo tenue. Ni SCL (lo deja como suelo) ni el detector de humo lo marcan. El humo sube el B8A y el NBR del quemado queda en −0,09 a 0,07 (percentiles 10–90). Ver `miniaturas/vista_trancoso-2025.jpg`.
- **Tenerife:** 4.187 de las 5.646 ha que faltan van bajo humo o nube. Además, EMS dibujó el M0 como una envolvente que incluye pinar con copa verde: 849 ha no tienen ninguna señal (NBR ≥ 0,1). Aquí EMS no sirve como verdad píxel a píxel.
- **Lo que quitan nuestros filtros** (NBR < −0,1 y sin marcar) es poco: como mucho 176 ha (Trancoso).

## 4. Lo que sobra: el catálogo

**Día de EMS, en el dominio a más de 40 m del borde y fuera del dominio.** Total 3.019 ha.

| Explicación | Tipo | ha | % | Trozos | % «posible» | ha en trozos < 1 ha | huelva-2026 | aragon-2026 | castellon-2026 | trancoso-2025 | ferreruela-2025 | varnavas-2024 | evros-2023 | tenerife-2023 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| estable (también en el control): pasto | error nuestro | 879 | 29,1 | 666 | 98 | 105 | 789 | 0 | 0 | 0 | 0 | 0 | 0 | 91 |
| quemado reciente que EMS no delimita | real, ajeno | 349 | 11,5 | 517 | 77 | 76 | 22 | 61 | 4 | 123 | 1 | 45 | 90 | 2 |
| cambio reciente: pasto | error nuestro | 301 | 10,0 | 858 | 99 | 108 | 172 | 30 | 1 | 54 | 9 | 21 | 10 | 4 |
| cambio reciente: urbano | error nuestro | 270 | 8,9 | 356 | 97 | 49 | 41 | 1 | 140 | 3 | 9 | 75 | 0 | 1 |
| cambio reciente: cultivo | error nuestro | 185 | 6,1 | 324 | 99 | 50 | 44 | 17 | 0 | 26 | 94 | 1 | 3 | 1 |
| cicatriz sin EFFIS, ya en el control (mayoría probable) | real, ajeno | 167 | 5,5 | 6 | 30 | 0 | 0 | 0 | 155 | 0 | 0 | 0 | 0 | 12 |
| cicatriz vieja (EFFIS) | real, ajeno | 160 | 5,3 | 153 | 88 | 23 | 5 | 3 | 0 | 0 | 93 | 59 | 0 | 0 |
| estable (también en el control): cultivo | error nuestro | 137 | 4,5 | 116 | 100 | 24 | 51 | 5 | 0 | 0 | 0 | 0 | 0 | 82 |
| mismo incendio fuera del dominio | real, ajeno | 119 | 3,9 | 332 | 86 | 53 | 0 | 82 | 0 | 37 | 0 | 0 | 0 | 0 |
| cicatriz de este año, ya en el control (EFFIS) | real, ajeno | 117 | 3,9 | 2 | 25 | 0 | 0 | 0 | 0 | 0 | 0 | 115 | 0 | 2 |
| quemado de EFFIS de este año, sin fecha (dudoso) | dudoso | 109 | 3,6 | 151 | 91 | 26 | 0 | 0 | 0 | 29 | 3 | 3 | 6 | 68 |
| agua y orillas | error nuestro | 56 | 1,9 | 238 | 93 | 28 | 52 | 0 | 2 | 0 | 0 | 1 | 0 | 0 |
| cambio reciente: matorral | error nuestro | 47 | 1,6 | 165 | 100 | 21 | 29 | 1 | 0 | 0 | 2 | 16 | 0 | 0 |
| cultivo con cambio fuerte (¿cosecha o quema de rastrojo?) | error nuestro | 29 | 1,0 | 74 | 86 | 14 | 0 | 18 | 0 | 1 | 0 | 1 | 9 | 0 |
| estable (también en el control): matorral | error nuestro | 26 | 0,9 | 48 | 98 | 7 | 21 | 0 | 0 | 0 | 0 | 0 | 0 | 5 |
| cambio reciente: arbolado | error nuestro | 19 | 0,6 | 64 | 99 | 7 | 7 | 0 | 2 | 6 | 0 | 2 | 0 | 0 |
| estable (también en el control): suelo desnudo | error nuestro | 18 | 0,6 | 16 | 91 | 3 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | 13 |
| estable (también en el control): urbano | error nuestro | 15 | 0,5 | 39 | 95 | 6 | 7 | 0 | 0 | 0 | 0 | 0 | 0 | 7 |
| nube, sombra o humo (SCL) | error nuestro | 10 | 0,3 | 25 | 78 | 5 | 0 | 6 | 0 | 0 | 0 | 0 | 4 | 0 |
| cambio reciente: suelo desnudo | error nuestro | 3 | 0,1 | 30 | 99 | 3 | 1 | 0 | 1 | 0 | 0 | 1 | 0 | 0 |
| estable (también en el control): arbolado | error nuestro | 2 | 0,1 | 6 | 97 | 1 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

**Control (todo lo marcado).** Total 3.178 ha.

| Explicación | Tipo | ha | % | Trozos | % «posible» | ha en trozos < 1 ha | huelva-2026 | aragon-2026 | castellon-2026 | trancoso-2025 | ferreruela-2025 | varnavas-2024 | evros-2023 | tenerife-2023 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| superficie: pasto | error nuestro | 1.614 | 50,8 | 2145 | 99 | 304 | 1.384 | 11 | 0 | 27 | 27 | 0 | 0 | 165 |
| superficie: cultivo | error nuestro | 506 | 15,9 | 598 | 100 | 88 | 210 | 106 | 0 | 5 | 62 | 0 | 1 | 122 |
| superficie: matorral | error nuestro | 184 | 5,8 | 203 | 100 | 25 | 42 | 0 | 122 | 0 | 0 | 0 | 0 | 21 |
| zona que arderá después | error nuestro | 183 | 5,7 | 324 | 100 | 45 | 168 | 14 | 0 | 0 | 0 | 0 | 0 | 0 |
| quemado de EFFIS de este año, sin fecha (dudoso) | dudoso | 166 | 5,2 | 249 | 87 | 38 | 0 | 0 | 0 | 64 | 0 | 1 | 0 | 102 |
| cicatriz vieja (EFFIS) | real, ajeno | 135 | 4,3 | 111 | 95 | 20 | 3 | 0 | 0 | 0 | 120 | 12 | 0 | 0 |
| cicatriz de este año, ya en el control (EFFIS) | real, ajeno | 125 | 3,9 | 1 | 27 | 0 | 0 | 0 | 0 | 0 | 0 | 125 | 0 | 0 |
| superficie: urbano | error nuestro | 122 | 3,8 | 302 | 98 | 42 | 12 | 24 | 0 | 36 | 22 | 15 | 0 | 14 |
| agua y orillas | error nuestro | 66 | 2,1 | 266 | 95 | 32 | 57 | 1 | 0 | 0 | 0 | 0 | 0 | 7 |
| superficie: suelo desnudo | error nuestro | 38 | 1,2 | 51 | 87 | 5 | 7 | 0 | 0 | 0 | 0 | 0 | 0 | 31 |
| cicatriz sin EFFIS, ya en el control (mayoría probable) | real, ajeno | 29 | 0,9 | 11 | 48 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 14 | 14 |
| superficie: arbolado | error nuestro | 10 | 0,3 | 27 | 99 | 4 | 9 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

**En resumen** (`png-lineal` sin escala, los 8 incendios):

| Zona | Real, ajeno | Dudoso | Error nuestro | «Posible» en lo real / en el error | Área del error en trozos de < 1 ha |
| --- | --- | --- | --- | --- | --- |
| Día de EMS | 911 ha | 109 ha | 1.998 ha | 65 % / 98 % | 22 % |
| Control | 289 ha | 166 ha | 2.723 ha | 61 % / 99 % | 20 % |

- **El nivel separa bien, como en Sierra Oeste.** El error nuestro es «posible» en el 98–99 % de su área, y lo real ajeno solo en el 61–65 %.
- **El tamaño separa menos que en el sondeo.** Allí el 88–92 % de los trozos sobrantes medían menos de 1 ha (contados por trozos). Aquí esos trozos suman solo el 20–22 % del área del error: el pasto de Huelva y Tenerife va en trozos grandes.

**Miniaturas.** True Color y SWIR (`png-lineal`) del mayor trozo de cada explicación, con su caja en amarillo. Hay 31 miniaturas de trozos y 8 vistas generales, en miniaturas/; qué es cada una está en [miniaturas.json](../prototipos/r16-generalizacion/miniaturas.json). En las vistas generales, el amarillo es el borde de EMS, el rojo lo que sobra, el azul lo que falta y el blanco el fuego activo.

| Miniatura | Qué es | ha |
| --- | --- | --- |
| huelva-2026_evento_00 | Parcela forestal rectangular sin cubierta, con filas oscuras (¿corta a hecho o repoblación de eucalipto?). Ya está en el control. WorldCover: pasto. | 91 |
| huelva-2026_control_01 | Pasto y dehesa agostados en mayo. Es el grueso de las 1.384 ha del control. | 75 |
| huelva-2026_control_02 | Suelo rojo labrado. | 36 |
| castellon-2026_evento_08 | Cicatriz alargada sin EFFIS, ya en el control; el 71 % es «probable». Real y ajena (¿incendio de 2026 anterior?). | 155 |
| castellon-2026_evento_09 | Un casco urbano entero dentro del dominio de EMS. | 56 |
| varnavas-2024_evento_19 | Cicatriz de 2024 anterior al control (EFFIS 2024, mayoría «probable»). Real y ajena. | 115 |
| varnavas-2024_evento_20 | Borde de un pueblo con vegetación quemada (dNBR 0,16), fuera del dominio. Seguramente es quemado real: el catálogo lo cuenta como urbano. | 56 |
| tenerife-2023_evento_27 | Cultivos en bancales sobre suelo volcánico oscuro. Ya están en el control. | 46 |
| tenerife-2023_evento_30 | Ladera volcánica oscura con pasto ralo. | 13 |
| trancoso-2025_evento_11 | Quemado del mismo día que EMS no delimita (dNBR 0,41). Real. | 85 |
| evros-2023_evento_23 | Frente activo junto al humo, fuera de la delineación de EMS (dNBR 0,75). Real. | 18 |
| ferreruela-2025_control_15 | Cicatriz de la Sierra de la Culebra (EFFIS 2022). Real y ajena. | 44 |

**Qué es nuevo frente a Sierra Oeste** (R05 §2 y el sondeo del 14 oct):

| Tipo | Dónde | Cuánto (png-lineal sin escala) | Nuevo | Nota |
| --- | --- | --- | --- | --- |
| Pasto y dehesa agostados a principios de verano | Huelva | 1.384 ha en el control y 961 ha el día de EMS | Sí, por tamaño | En Sierra Oeste el pasto eran 271 ha. En el sur, en junio, ya está agostado y su NBR cae entre −0,15 y −0,1. |
| Casco urbano compacto | Castellón (y algo en Huelva y Varnavas) | 140 ha; el mayor trozo, un pueblo entero de 56 ha | Sí | En Sierra Oeste, «urbano» eran trozos sueltos (33 ha en el dominio el 24 jul, R05). |
| Suelo volcánico oscuro y cultivo sobre picón | Tenerife | 196 ha fuera del dominio y 359 ha en el control | Sí | Superficie estable. No lo explica ninguna capa de R05. |
| Suelo rojo labrado; parcela forestal sin cubierta | Huelva | Los mayores trozos, 36 + 91 ha | Sí | Las parcelas son rectas: de ahí la regla de §7. |
| Humo tenue sobre quemado (omisión) | Trancoso, Evros | 855 + 180 ha bajo humo detectado, y gran parte de las 3.886 ha leves de Trancoso | Sí, como omisión | No lo marca SCL ni nuestro detector de humo. |
| Cicatriz del mismo año, anterior al control | Castellón, Varnavas | 155 + 115 ha | No (R05 tenía Las Navas 2025) | Real y ajena. EFFIS no tiene 2026, así que la de Castellón no tiene etiqueta externa. |
| Quemado del mismo día fuera de la delineación de EMS | Trancoso, Evros, Varnavas, Aragón | 349 ha | No | Real. EMS delinea con retraso o deja frentes fuera. |
| Orillas | Huelva | 52 ha | No | Lo de R17. |

## 5. El umbral de NBR no generaliza

El área quemada empieza en `NBR < −0,1` (`THRESHOLD`, ajustado en Sierra Oeste). Para ver cuánto depende de él, se cambió la constante en memoria, sin tocar `backend/src` (`umbral.py`). Valores: IoU / OE / error de área del día de EMS / ha marcadas en el control.

| Incendio | Caso | NBR < -0.15: IoU / OE / error / control (ha) | NBR < -0.1: IoU / OE / error / control (ha) | NBR < -0.05: IoU / OE / error / control (ha) | NBR < 0: IoU / OE / error / control (ha) |
| --- | --- | --- | --- | --- | --- |
| huelva-2026 | png-lineal | 0,83 / 11 % / +1 % / 31 | 0,77 / 4 % / +24 % / 1893 | 0,44 / 2 % / +130 % / 8973 | 0,29 / 1 % / +250 % / 19411 |
| huelva-2026 | cb-por-defecto | 0,83 / 11 % / +0 % / 31 | 0,83 / 4 % / +15 % / 1984 | 0,62 / 2 % / +62 % / 9225 | 0,29 / 1 % / +248 % / 19603 |
| aragon-2026 | png-lineal | 0,79 / 15 % / -5 % / 8 | 0,81 / 10 % / +4 % / 157 | 0,81 / 7 % / +11 % / 783 | 0,79 / 5 % / +19 % / 2218 |
| aragon-2026 | cb-por-defecto | 0,79 / 15 % / -5 % / 9 | 0,81 / 10 % / +4 % / 247 | 0,81 / 7 % / +11 % / 888 | 0,80 / 5 % / +16 % / 2225 |
| castellon-2026 | png-lineal | 0,74 / 26 % / -24 % / 87 | 0,79 / 18 % / -13 % / 122 | 0,80 / 12 % / -0 % / 146 | 0,79 / 8 % / +11 % / 2073 |
| castellon-2026 | cb-por-defecto | 0,74 / 26 % / -24 % / 87 | 0,79 / 18 % / -13 % / 122 | 0,80 / 12 % / -0 % / 146 | 0,79 / 8 % / +11 % / 2112 |
| trancoso-2025 | png-lineal | 0,14 / 85 % / -81 % / 8 | 0,31 / 67 % / -62 % / 132 | 0,51 / 40 % / -21 % / 2666 | 0,59 / 19 % / +21 % / 11268 |
| trancoso-2025 | cb-por-defecto | 0,14 / 85 % / -81 % / 10 | 0,33 / 64 % / -57 % / 142 | 0,51 / 40 % / -23 % / 2885 | 0,61 / 19 % / +15 % / 11555 |
| ferreruela-2025 | png-lineal | 0,92 / 7 % / -4 % / 49 | 0,91 / 3 % / +4 % / 231 | 0,85 / 2 % / +14 % / 1986 | 0,74 / 1 % / +34 % / 6423 |
| ferreruela-2025 | cb-por-defecto | 0,92 / 7 % / -4 % / 59 | 0,91 / 3 % / +4 % / 297 | 0,85 / 2 % / +15 % / 2180 | 0,74 / 1 % / +34 % / 6446 |
| varnavas-2024 | png-lineal | 0,90 / 3 % / +5 % / 132 | 0,89 / 2 % / +10 % / 154 | 0,87 / 1 % / +14 % / 480 | 0,83 / 0 % / +21 % / 1233 |
| varnavas-2024 | cb-por-defecto | 0,90 / 3 % / +6 % / 138 | 0,89 / 2 % / +10 % / 161 | 0,87 / 1 % / +15 % / 509 | 0,83 / 0 % / +22 % / 1255 |
| evros-2023 | png-lineal | 0,72 / 26 % / -23 % / 12 | 0,77 / 20 % / -15 % / 15 | 0,81 / 14 % / -8 % / 746 | 0,84 / 10 % / -2 % / 3375 |
| evros-2023 | cb-por-defecto | 0,71 / 26 % / -22 % / 12 | 0,77 / 20 % / -14 % / 173 | 0,81 / 14 % / -8 % / 821 | 0,84 / 10 % / -2 % / 3390 |
| tenerife-2023 | png-lineal | 0,03 / 97 % / -96 % / 208 | 0,04 / 96 % / -95 % / 475 | 0,08 / 92 % / -90 % / 1132 | 0,11 / 88 % / -82 % / 2869 |
| tenerife-2023 | cb-por-defecto | 0,05 / 95 % / -94 % / 212 | 0,06 / 94 % / -93 % / 481 | 0,08 / 92 % / -89 % / 1151 | 0,11 / 88 % / -81 % / 2865 |

- **−0,15** es el mejor en Huelva (IoU 0,83 y el control de 1.893 a 31 ha), Ferreruela y Varnavas. Pierde quemado leve en Castellón (OE del 26 %), Evros y Trancoso.
- **0** es el mejor en Evros (0,84) y Trancoso (0,61), pero los controles marcan de 1.200 a 19.600 ha.
- **El pasto de Huelva es un problema de margen**, no de forma: está justo entre −0,15 y −0,1.
- **Un umbral fijo no sirve para los dos tipos de paisaje.** Hace falta otra señal: una que se adapte a la escena o que decida por trozo (lo que estudian R20 y R23).

## 6. Fuego activo

| Incendio | Llamas de EMS | png-lineal: llamas halladas / px lejos (control) | cb-por-defecto: llamas halladas / px lejos (control) | cb-por-defecto-jpg: llamas halladas / px lejos (control) | cb-por-defecto-60m: llamas halladas / px lejos (control) |
| --- | --- | --- | --- | --- | --- |
| huelva-2026 | 18 | 0 / 0 (0) | 2 / 0 (0) | 0 / 0 (3) | 0 / 0 (0) |
| aragon-2026 | 32 | 0 / 0 (0) | 22 / 0 (0) | 11 / 0 (0) | 9 / 0 (0) |
| castellon-2026 | 11 | 0 / 0 (0) | 0 / 0 (0) | 0 / 18 (0) | 0 / 0 (0) |
| trancoso-2025 | 16 | 0 / 30 (0) | 5 / 436 (0) | 3 / 338 (0) | 2 / 62 (0) |
| ferreruela-2025 | — | — / 0 (0) | — / 0 (0) | — / 0 (0) | — / 0 (0) |
| varnavas-2024 | 168 | 6 / 0 (0) | 60 / 6 (0) | 11 / 12 (4) | 16 / 0 (0) |
| evros-2023 | 25 | 3 / 2 (0) | 24 / 462 (0) | 14 / 301 (0) | 18 / 66 (0) |
| tenerife-2023 | 68 | 0 / 0 (0) | 16 / 3 (3) | 3 / 0 (11) | 5 / 0 (0) |
| sierra-oeste-24jul | 11 | 8 / 2031 (221) | 9 / 15333 (696) | 9 / 12803 (618) | 11 / 1932 (87) |
| sierra-oeste-26jul | 22 | 2 / 0 (0) | 18 / 9 (6) | 8 / 113 (9) | 10 / 0 (0) |

- **`png-lineal` no ve el fuego aquí.** Halla 9 de 338 llamas de EMS. Con el SWIR por defecto de Copernicus Browser (`cb-por-defecto`), 129. En Sierra Oeste halla 8 de 11 el 24 jul, y 2 de 22 el 26 jul. En las llamas de EMS de Varnavas, el canal rojo de la SWIR lineal (B12 × 2,5) está a 255 en casi todas, igual que la cicatriz fresca de alrededor: el render lineal satura a 0,4 de reflectancia y el fuego deja de distinguirse. Es una hipótesis: no se aisló la regla de fuego.
- **En Sierra Oeste, «lejos de EMS»** solo mira el producto de ese día. El 24 jul arde también Villa del Prado (AOI02 de EMSR900), fuera de AOI03, y en el control del 16 jul los 221 px son El Barraco, que ardía (R05). Esa cifra no es falso fuego.
- **El fuego lejos de EMS** (más de 100 m de su quemado) en Evros y Trancoso, con `cb-por-defecto`, son frentes activos en el borde de nuestro quemado, fuera del polígono de EMS. Es plausible que sea real, pero no se comprobó con FIRMS (pide clave).
- **En los controles** aparece fuego lejos de EMS en 3 de 8: de 3 a 11 px, casi todo con JPEG (Tenerife también con `cb-por-defecto`, 3 px).

## 7. Reglas de limpieza, fuera de muestra

Ninguna regla se ajustó con estas escenas. Los totales son solo de los 8 incendios fuera de muestra; Sierra Oeste sale en las tablas como referencia. El criterio es el de R05: perder como mucho el 1 % del quemado de EMS.

**`quitar_parcelas_rectas`**

Fuera de muestra (64 filas): quita 394 ha de sobrante el día de EMS y 358 ha en los controles; pierde 159 ha de quemado de EMS (0,04 %; el peor caso, 0,21 %).

Por celda: sobrante quitado el día de EMS (ha) / quemado de EMS perdido (%) / quitado en el control (ha).

| Incendio | png-lineal sin escala | png-lineal 20 m | cb-por-defecto sin escala | cb-por-defecto-jpg sin escala | cb-por-defecto-60m 60 m |
| --- | --- | --- | --- | --- | --- |
| huelva-2026 | 37 / 0,00 % / 65 | 0 / 0,00 % / 0 | 17 / 0,01 % / 68 | 13 / 0,01 % / 38 | 70 / 0,14 % / 27 |
| aragon-2026 | 4 / 0,01 % / 5 | 1 / 0,00 % / 0 | 3 / 0,01 % / 7 | 2 / 0,03 % / 3 | 3 / 0,04 % / 1 |
| castellon-2026 | 5 / 0,10 % / 0 | 2 / 0,01 % / 0 | 5 / 0,10 % / 0 | 5 / 0,07 % / 0 | 15 / 0,10 % / 0 |
| trancoso-2025 | 1 / 0,14 % / 5 | 0 / 0,00 % / 0 | 3 / 0,15 % / 5 | 2 / 0,12 % / 3 | 11 / 0,21 % / 1 |
| ferreruela-2025 | 3 / 0,01 % / 3 | 0 / 0,00 % / 0 | 3 / 0,01 % / 4 | 4 / 0,01 % / 2 | 20 / 0,03 % / 8 |
| varnavas-2024 | 2 / 0,00 % / 1 | 0 / 0,00 % / 0 | 2 / 0,00 % / 2 | 1 / 0,01 % / 0 | 2 / 0,00 % / 1 |
| evros-2023 | 0 / 0,06 % / 0 | 0 / 0,00 % / 0 | 0 / 0,06 % / 3 | 0 / 0,02 % / 0 | 0 / 0,04 % / 12 |
| tenerife-2023 | 5 / 0,02 % / 9 | 0 / 0,00 % / 0 | 6 / 0,02 % / 10 | 4 / 0,03 % / 6 | 6 / 0,01 % / 8 |
| sierra-oeste-24jul (en muestra) | 11 / 0,04 % / 8 | 1 / 0,01 % / 1 | 11 / 0,04 % / 9 | 9 / 0,02 % / 23 | 20 / 0,04 % / 8 |
| sierra-oeste-26jul (en muestra) | 8 / 0,07 % / 8 | 0 / 0,00 % / 1 | 7 / 0,07 % / 9 | 2 / 0,10 % / 23 | 10 / 0,08 % / 8 |

**`quitar_trozos_pequenos_posibles`**

Fuera de muestra (64 filas): quita 1.490 ha de sobrante el día de EMS y 999 ha en los controles; pierde 420 ha de quemado de EMS (0,09 %; el peor caso, 0,56 %).

Por celda: sobrante quitado el día de EMS (ha) / quemado de EMS perdido (%) / quitado en el control (ha).

| Incendio | png-lineal sin escala | png-lineal 20 m | cb-por-defecto sin escala | cb-por-defecto-jpg sin escala | cb-por-defecto-60m 60 m |
| --- | --- | --- | --- | --- | --- |
| huelva-2026 | 49 / 0,01 % / 86 | 235 / 0,01 % / 105 | 26 / 0,01 % / 88 | 10 / 0,01 % / 25 | 127 / 0,05 % / 35 |
| aragon-2026 | 5 / 0,02 % / 4 | 26 / 0,04 % / 11 | 3 / 0,02 % / 7 | 3 / 0,02 % / 4 | 9 / 0,05 % / 5 |
| castellon-2026 | 6 / 0,09 % / 0 | 61 / 0,28 % / 1 | 6 / 0,09 % / 0 | 6 / 0,03 % / 0 | 26 / 0,19 % / 0 |
| trancoso-2025 | 1 / 0,15 % / 8 | 4 / 0,45 % / 16 | 4 / 0,17 % / 8 | 1 / 0,06 % / 2 | 13 / 0,34 % / 6 |
| ferreruela-2025 | 4 / 0,01 % / 4 | 60 / 0,01 % / 19 | 4 / 0,01 % / 5 | 1 / 0,01 % / 2 | 27 / 0,01 % / 11 |
| varnavas-2024 | 2 / 0,00 % / 2 | 20 / 0,00 % / 17 | 2 / 0,00 % / 2 | 1 / 0,00 % / 0 | 6 / 0,00 % / 1 |
| evros-2023 | 1 / 0,03 % / 0 | 2 / 0,05 % / 5 | 1 / 0,03 % / 5 | 0 / 0,02 % / 0 | 0 / 0,06 % / 8 |
| tenerife-2023 | 6 / 0,02 % / 12 | 8 / 0,05 % / 27 | 7 / 0,03 % / 13 | 1 / 0,00 % / 2 | 10 / 0,06 % / 12 |
| sierra-oeste-24jul (en muestra) | 15 / 0,05 % / 12 | 43 / 0,14 % / 33 | 15 / 0,05 % / 13 | 4 / 0,01 % / 11 | 22 / 0,06 % / 13 |
| sierra-oeste-26jul (en muestra) | 13 / 0,09 % / 12 | 41 / 0,13 % / 33 | 12 / 0,09 % / 13 | 2 / 0,04 % / 11 | 17 / 0,15 % / 13 |

**`quitar_trozos_sin_probable`**

Fuera de muestra (64 filas): quita 10.933 ha de sobrante el día de EMS y 12.528 ha en los controles; pierde 4.847 ha de quemado de EMS (1,09 %; el peor caso, 6,90 %).

Por celda: sobrante quitado el día de EMS (ha) / quemado de EMS perdido (%) / quitado en el control (ha).

| Incendio | png-lineal sin escala | png-lineal 20 m | cb-por-defecto sin escala | cb-por-defecto-jpg sin escala | cb-por-defecto-60m 60 m |
| --- | --- | --- | --- | --- | --- |
| huelva-2026 | 940 / 0,27 % / 1.746 | 1.621 / 0,09 % / 1.049 | 343 / 0,28 % / 1.827 | 204 / 0,37 % / 619 | 1.297 / 0,35 % / 412 |
| aragon-2026 | 23 / 0,19 % / 153 | 57 / 0,13 % / 78 | 18 / 0,19 % / 238 | 9 / 0,27 % / 18 | 14 / 0,20 % / 63 |
| castellon-2026 | 81 / 1,02 % / 122 | 224 / 0,45 % / 130 | 73 / 1,02 % / 122 | 29 / 1,15 % / 109 | 195 / 1,08 % / 128 |
| trancoso-2025 | 33 / 4,89 % / 101 | 43 / 4,89 % / 33 | 83 / 5,78 % / 108 | 106 / 6,90 % / 21 | 235 / 5,86 % / 18 |
| ferreruela-2025 | 140 / 0,04 % / 230 | 390 / 0,01 % / 155 | 151 / 0,04 % / 284 | 45 / 0,09 % / 61 | 271 / 0,09 % / 106 |
| varnavas-2024 | 16 / 0,01 % / 12 | 42 / 0,00 % / 44 | 17 / 0,01 % / 10 | 9 / 0,01 % / 1 | 6 / 0,00 % / 23 |
| evros-2023 | 1 / 0,34 % / 1 | 2 / 0,05 % / 5 | 1 / 0,34 % / 151 | 10 / 0,63 % / 0 | 13 / 0,29 % / 67 |
| tenerife-2023 | 130 / 0,33 % / 218 | 8 / 0,17 % / 224 | 133 / 0,40 % / 221 | 92 / 0,23 % / 153 | 33 / 0,38 % / 141 |
| sierra-oeste-24jul (en muestra) | 232 / 0,32 % / 87 | 250 / 0,18 % / 63 | 233 / 0,33 % / 95 | 150 / 0,48 % / 652 | 242 / 0,16 % / 30 |
| sierra-oeste-26jul (en muestra) | 34 / 0,53 % / 87 | 73 / 0,21 % / 63 | 26 / 0,52 % / 95 | 9 / 0,92 % / 652 | 66 / 0,53 % / 30 |

- **`quitar_trozos_pequenos_posibles`** (la regla obvia del sondeo; la estudia R18). En total quita 1.490 ha el día de EMS y 999 ha en los controles, y pierde 420 ha de EMS: el 0,09 %, y en el peor caso el 0,56 % (Trancoso, JPEG a 20 m). **Cumple** en las 64 filas. Rinde mucho más con escala que sin ella: sin escala supone 60 m, y a 60 m casi ningún trozo baja de 1 ha.
- **`quitar_parcelas_rectas`** (nueva). Quita los trozos sin ningún píxel «probable», de al menos 0,5 ha, que llenan al menos el 88 % de su rectángulo girado. En total quita 394 ha el día de EMS y 358 ha en los controles, y pierde el 0,04 % (peor caso: 0,21 %). **Cumple, pero aporta poco**: la parcela de Huelva va pegada a otros trozos y deja de ser un rectángulo. No la recomiendo para F1. Queda como función pura, con pruebas, por si R24 quiere combinarla.
- **`quitar_trozos_sin_probable`** (histéresis: semilla en «probable», crecimiento por «posible», sin límite de tamaño). Es la regla que sugiere el resumen de §4. Quita 10.933 ha el día de EMS y 12.528 ha en los controles: casi todo el pasto de Huelva (1.746 de 1.893 ha del control) y el de Ferreruela y Tenerife. Pero pierde el 1,09 % del quemado de EMS en total, y en el peor caso el 6,90 % (Trancoso, JPEG). En Castellón pierde del 1,0 al 1,15 % sin escala. **No cumple.**
- **`quitar_trozos_lejos_de_probable`** (lo mismo, pero conserva los trozos «posibles» a menos de D metros de un píxel «probable»). Se probó en los tres incendios extremos (`experimento_distancia.py`, `png-lineal`):

| Incendio | Escala | D = 250 m | 500 m | 1.000 m | 2.000 m |
| --- | --- | --- | --- | --- | --- |
| trancoso-2025 | sin escala | 475 ha / 4,89 % | 465 / 4,77 % | 408 / 4,29 % | 287 / 3,14 % |
| trancoso-2025 | 20 m | 448 / 4,61 % | 377 / 4,06 % | 180 / 1,98 % | 94 / 1,01 % |
| castellon-2026 | sin escala | 156 / 1,00 % | 120 / 0,60 % | 71 / 0,10 % | 48 / 0,01 % |
| huelva-2026 | sin escala | 950 / 0,27 % | 892 / 0,09 % | 773 / 0,08 % | 538 / 0,00 % |
| huelva-2026, control | sin escala | 1.745 ha | 1.712 | 1.589 | 1.461 |

  (Quitado el día de EMS / quemado de EMS perdido.) Trancoso no baja del 1 % ni a 2 km: su quemado bajo humo tenue ocupa kilómetros sin un solo píxel «probable». En Huelva, a 2 km, aún quitaría 1.461 ha del control sin perder nada. **El nivel separa lo nuestro de lo real (§4), pero una regla que decida solo por el nivel cae con el quemado leve bajo humo.** Para R20 y R24: Trancoso es el caso que hay que pasar.
- **Qué ataca cada una** (`por_explicacion` de cada regla en `resultados.json`): sobre todo pasto, cultivo y urbano. Las de tamaño y forma no tocan lo real ajeno grande (cicatrices, quemado reciente).

## 8. Qué significa para el jueves

1. **Si la imagen es de otro paisaje, el área quemada probablemente funciona** (IoU de 0,77 a 0,91 en 6 de 8). El riesgo está en el error de área: ±15 % es lo normal, no la excepción.
2. **Humo tenue y quemado leve son la mayor fuente de error fuera de Sierra Oeste**, y no se ven en las métricas de Sierra Oeste. En la demo hay que decirlo como límite («bajo humo, el área quemada se queda corta»).
3. **Con pasto agostado en el sur o a principios de verano, sobran cientos de hectáreas «posibles».** Mostrar el nivel «posible» atenuado o con su propia leyenda ayuda sin perder quemado real; ningún filtro por nivel lo consigue (§7).
4. **Para el fuego activo, `png-lineal` es mal formato.** Si podemos elegir, pedir el SWIR por defecto de Copernicus Browser.
5. **Lo que el jurado verá como «falso positivo» es a menudo real:** cicatrices de otros incendios. El catálogo de §4 sirve para contestar en la ronda de preguntas.

## 9. Cómo reproducirlo

Desde la raíz del repo (unos 30 min la primera vez; las escenas ocupan 2,4 GB):

```sh
P=research/prototipos/r16-generalizacion
uv run $P/buscar_fechas.py                       # solo consulta: fechas y nubosidad
sh $P/descargar_todo.sh                          # escenas (día de EMS y control)
python3 $P/descargar_ems_del.py data/external/r16-generalizacion/ems
sh $P/generar_todos.sh                           # casos de formato
cd backend
uv run python ../$P/auxiliares.py                # WorldCover, EFFIS, SCL y NBR
uv run python ../$P/medir.py --cli --regla reglas:quitar_trozos_pequenos_posibles,reglas:quitar_parcelas_rectas,reglas:quitar_trozos_sin_probable \
    -o ../$P/resultados.json                     # 160 análisis con Sierra Oeste; unos 15 min en dos procesos (--incendios)
uv run python ../$P/vista_general.py
uv run python ../$P/umbral.py -o ../$P/umbral.json
uv run python ../$P/experimento_distancia.py trancoso-2025 castellon-2026 huelva-2026
uv run pytest ../$P/test_reglas.py
cd .. && python3 $P/tablas.py $P/resultados.json && python3 $P/umbral.py --tabla $P/umbral.json
backend/.venv/bin/python $P/miniaturas.py $P/resultados.json 4
```

**Para enchufar una regla (R24):** una función `regla(scene, detections) -> {"burned_area": máscara a quitar, "active_fire": máscara a quitar}`, en un módulo importable desde `backend/` o desde el prototipo. Se pasa con `--regla modulo:funcion[,modulo:funcion…]`. Cada fila del JSON trae, por regla:

- el sobrante quitado, en el dominio y fuera;
- el quemado de EMS perdido, en ha y en %;
- las llamas perdidas;
- IoU, CE y OE después de la regla;
- lo quitado en el control;
- y `por_explicacion`, lo quitado por tipo del catálogo.

`tablas.py` la resume.

## 10. Límites

- **EMS como verdad.** En Tenerife, y en parte en Trancoso, EMS es una envolvente gruesa bajo humo: el OE de esos dos mide tanto a EMS como a nosotros.
- **Las explicaciones son heurísticas por trozo** (EFFIS, dNBR del control, WorldCover, SCL). No hay verdad de campo. El borde de un pueblo quemado de Varnavas sale como «urbano» aunque seguramente es quemado real. EFFIS no tiene 2026, así que las cicatrices de 2026 solo se reconocen si ya están en el control.
- **Solo un día por incendio**, con el producto `DEL` de la misma adquisición. No hay incendios de Italia ni de Francia, ni de escenas de invierno.
- **Fuego activo:** sin FIRMS no se comprobó el fuego lejos de EMS. La hipótesis de la saturación de `png-lineal` no se aisló dentro de la regla de fuego.
- **Sierra Oeste, con este script, solo el 24 y el 26 jul** (en muestra). Los días de fuera de muestra de R05 (29 jul, 2 y 8 ago y Tres Cantos 2025) no se pasaron: sus reglas ya se miden allí con los scripts de R05.
- **El umbral se cambió en memoria**, para medir la sensibilidad. No es una propuesta de cambio de código.
