# Las orillas del agua como área quemada (R17)

R17. Investigación de la noche del 14 al 15 oct 2026, sin nadie delante. [Prototipo, pruebas y resultados](../prototipos/r17-orillas/).

## En corto

- **Por qué sale la orilla.** El agua de estos embalses ya tiene B12 ≥ B8A en L2A: su NBR está en −0,07, casi en el umbral, y solo la salva `nbr_indefinido`. En el borde, el píxel mezcla agua con lecho al descubierto: la suma pasa de 0,1 y el NBR queda cerca del umbral. Pasan entre el 5 y el 23 % de esos píxeles, sueltos, y el **cierre de 40 m los une en una línea** (añade el 25–50 %). Está en las bandas originales: el PNG no lo crea (§2.1).
- **Crece con el verano.** El Burguillo pasa de 46 ha marcadas el 16 jul a 140 ha el 8 ago: el embalse baja y deja más lecho (§2.2). Las orillas a 42 km pasan por un ancla de 68,6 ha que es un rastrojo, no fuego (§2.3).
- **Hay dos orillas falsas**: el margen mojado (oscuro, B8A + B12 < 0,25) y el lecho seco (claro, B04 > 0,15). El quemado real junto al agua tiene suma ≈ 0,33 y visible ≈ 0,07 (§2.1).
- **El agua de la propia imagen aguanta el humo** si se mira en el NIR y el SWIR (B8A < 0,08 y B12 < 0,07, ≥ 1 ha): inventa 2–10 ha de agua, frente a 2.600–10.900 ha del índice con el verde (§3.1).
- **Recomendación: `orilla_de_agua`** (§4). Junto al agua propia, y lejos del fuego activo, un píxel solo cuenta si parece carbón, un trozo que vive en la orilla no cuenta, y el cierre no rellena la orilla. Quita el **61 % de la orilla falsa en muestra y el 59 % fuera** (1.109 de 1.867 ha, en 4 entradas) y pierde como mucho el **0,13 %** del quemado real; añade 0,2–0,3 s.
- **Todas las reglas probadas cumplen el criterio del 1 %** (peor caso, 0,44 %): se elige por lo que quitan frente a lo que pierden (§3.3).

## 1. Cómo se ha medido

- **La cadena** es la de F1 de hoy (`backend/src/wildfire/core/detectors/burned_area.py`), copiada paso a paso en [comun.py](../prototipos/r17-orillas/comun.py) `cadena()` con tres ganchos: quitar píxeles antes de los trozos, quitar trozos y prohibir el cierre en una zona. Sin ganchos da **exactamente** lo mismo que la aplicación: `medir.py` lo comprueba con un `assert` en cada caso.
- **La carga** es la del jueves: `wildfire.inputs.load` sobre las dos imágenes, con escala (20 m, o 60 m en el caso de 60 m), y el fuego activo de `REGISTRY`.
- **Casos.** En muestra: 16, 24 y 26 jul (S2A). Fuera de muestra: 29 jul, 2 y 8 ago y Tres Cantos 13 ago 2025. Entradas: `png-lineal`, `cb-por-defecto`, `cb-por-defecto-jpg` (JPEG 90) y `cb-por-defecto-60m` (media 3×3, como la descarga real). Los que faltaban se generaron con `scripts/generar_casos.py` en `data/external/r17-casos/`.
- **Verdad.**
  - Sierra Oeste: **real** = quemado de cualquier producto de EMSR900 (regla del centro, como `comun.quemado_ems` de R05). **FP** = a más de 100 m de todo quemado o zona no analizada de EMSR900 (`tests/acceptance/ems.far_from_ems`). **Gris** = el resto: ni lo uno ni lo otro.
  - 16 jul, antes del gran incendio: **real** = los incendios conocidos (El Barraco 2026, que arde ese día, y las cicatrices de Las Navas 2025, Navaluenga 2025 y Navalacruz 2021, con los radios del sondeo); **FP** = todo lo demás.
  - Tres Cantos: **real** = EFFIS 2025 (ráster de severidad, descargado a `data/external/r17-effis/`); **FP** = a más de 100 m de él.
- **«Junto al agua»** (solo para medir, ninguna regla lo usa): a ≤ 60 m del agua de WorldCover 2021. Así se separa lo que una regla quita de orilla de lo que quita de otra cosa.
- **Criterio** (IDEA.md): una regla se recomienda solo si fuera de muestra pierde como mucho el **1 %** del quemado real que ve la cadena de hoy, en cada fecha y entrada.

La zona gris pesa aquí: el Burguillo y otros embalses quedan a menos de 100 m de algún producto de EMS, así que su orilla marcada no cuenta como FP «lejos de EMS». Por eso las tablas dan aparte la **orilla gris quitada** (gris y junto al agua).

## 2. El mecanismo

### 2.1 Perfiles a través de la orilla

Mediana por anillo de 20 m alrededor del agua de Sen2Cor (SCL = 6, solo para medir), 16 jul. Las bandas L2A originales y el PNG dan lo mismo a ±0,002: **no lo crea el PNG**. Fuente: [perfil.json](../prototipos/r17-orillas/perfil.json).

| Anillo (px de 20 m; − dentro del agua) | ha del anillo | B8A | B12 | B8A + B12 | NBR (bandas) | Pasa el NBR, % | NBR (PNG) | Marcado ha | Del cierre ha |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| −3 | 135 | 0,037 | 0,043 | 0,080 | −0,07 | 0,1 | −0,07 | 0,6 | 0,4 |
| −2 | 205 | 0,038 | 0,045 | 0,083 | −0,08 | 1,5 | −0,08 | 5,3 | 3,0 |
| −1 | 222 | 0,054 | 0,059 | 0,113 | −0,05 | 8,7 | −0,05 | 23,4 | 7,8 |
| +1 | 162 | 0,123 | 0,089 | 0,212 | +0,01 | 5,5 | +0,01 | 14,6 | 7,5 |
| +2 | 161 | 0,215 | 0,113 | 0,328 | +0,05 | 4,6 | +0,05 | 9,6 | 4,6 |
| +3 | 196 | 0,237 | 0,138 | 0,375 | +0,11 | 3,4 | +0,11 | 8,2 | 4,2 |
| +4 | 167 | 0,245 | 0,151 | 0,396 | +0,16 | 2,3 | +0,16 | 4,4 | 2,1 |
| +6 | 169 | 0,250 | 0,155 | 0,405 | +0,21 | 0,8 | +0,21 | 1,1 | 0,6 |

«Pasa el NBR»: NBR < −0,1 y B8A + B12 ≥ 0,1, el primer paso de la cadena. «Marcado»: lo que deja la cadena entera; «del cierre»: lo que añade el cierre de 40 m. El 24 y el 26 jul Sen2Cor llama «agua» a parte del carbón (como ya vio R05 con `agua_scl`), así que sus anillos mezclan orilla y quemado: el perfil de esas fechas está en el JSON pero no se usa para el mecanismo. El 29 jul y el 8 ago, sin humo, repiten el patrón del 16 jul con más marcado en tierra (+1 a +3: 26–59 ha por anillo).

Lo que pasa, en tres pasos:

1. **El agua de estos embalses ya tiene el NBR de un quemado.** En L2A, B12 ≥ B8A en el agua: NBR −0,07 el 16 jul, y entre −0,56 y +0,09 en las demás fechas (el 2 ago el agua es mucho más oscura, B8A 0,002). Solo la salva `nbr_indefinido`: B8A + B12 ≈ 0,08 < 0,1.
2. **El píxel del borde sube de suma y conserva el NBR.** El anillo de 20 m a cada lado del borde mezcla agua con lecho al descubierto, que tampoco tiene hoja verde. La suma pasa de 0,1 (0,11 el 16 jul por dentro; 0,21 por fuera) y el NBR queda cerca del umbral (medianas −0,05 y +0,01): pasa entre el 5 y el 23 % según la fecha.
3. **El cierre de 40 m une los sueltos en una línea.** Los píxeles que pasan van sueltos a lo largo de la orilla, a 1–3 px unos de otros. El cierre los une: añade entre el 25 y el 50 % de lo marcado junto al agua (columna «del cierre»). Por eso se ve el contorno.

Lo marcado no es una sola cosa. Junto al agua y fuera del quemado real hay dos poblaciones ([separar.json](../prototipos/r17-orillas/separar.json), lo marcado a ≤ 60 m del agua propia):

| Fecha | Real: ha | Real: B8A+B12 (p25–p75) | Real: visible (p25–p75) | No real: ha | No real: B8A+B12 (p25–p75) | No real: visible (p25–p75) |
| --- | --- | --- | --- | --- | --- | --- |
| 24 jul | 20,9 | 0,15–0,34 | 0,01–0,10 | 49,6 | 0,23–0,44 | 0,09–0,12 |
| 26 jul | 39,8 | 0,29–0,41 | 0,06–0,10 | 113,1 | 0,18–0,53 | 0,06–0,17 |
| 29 jul | 68,0 | 0,29–0,38 | 0,06–0,09 | 104,7 | 0,21–0,53 | 0,08–0,16 |
| 8 ago | 77,8 | 0,31–0,39 | 0,07–0,09 | 155,7 | 0,24–0,57 | 0,08–0,18 |

- **El margen mojado**: oscuro, B8A + B12 < 0,25. Con 0,25, el 29 jul quita 31,5 ha de no real y 5,8 de real; el 8 ago, 40,6 y 4,4.
- **El lecho seco al descubierto**: claro, visible > 0,13 (el 75 % del no real llega a 0,16–0,18), con más SWIR que NIR como un suelo desnudo. El quemado real junto al agua tiene visible ≈ 0,07.
- El 24 jul el «real» junto al agua incluye píxeles de agua (visible 0,01) dentro de polígonos de EMS: no es carbón, pero cuenta como pérdida.

### 2.2 Por embalse y por fecha

Lo marcado a ≤ 60 m del agua de Sen2Cor, en `png-lineal` ([perfil.json](../prototipos/r17-orillas/perfil.json), `embalses`):

| Masa de agua (lat N, lon O) | 16 jul | 24 jul | 26 jul | 29 jul | 2 ago | 8 ago |
| --- | --- | --- | --- | --- | --- | --- |
| Burguillo (40,425; 4,580), ~570 ha de agua | 45,6 | 66,5 | 105,8 | 91,0 | sin agua SCL | 139,6 |
| Charca junto al Burguillo (40,447; 4,564) | 14,5 | 0,1 | 9,2 | 2,9 | sin agua SCL | 13,3 |
| Embalse en 40,385; 4,339, ~380 ha | 0,0 | 3,6 | 13,4 | 15,2 | 25,3 | 22,2 |

El Burguillo crece de 46 a 140 ha marcadas del 16 jul al 8 ago: el embalse baja en verano y deja más lecho al descubierto. El 2 ago el Sen2Cor no da agua en el Burguillo, así que el perfil no lo mide (la regla sí, con su propia agua). En las fechas fuera de muestra no hay fuego activo cerca (29 jul: 0,16 ha de fuego en toda la escena), así que ninguna cercanía al fuego lo protege. En Tres Cantos no se marca ninguna orilla.

### 2.3 Por qué siguen trozos a 42 km

La cercanía no deja pasar las orillas por estar cerca del fuego, sino por estar a ≤ 5 km de un **ancla**: un trozo de ≥ 30 ha con «carbón» como el trozo mayor ([lejanos.py](../prototipos/r17-orillas/lejanos.py), 16 jul `png-lineal`).

- El 16 jul el trozo mayor es la cicatriz de Las Navas 2025 (224 ha, sin fuego). Su BAI mediano es bajo, así que el «carbón como él» es fácil de cumplir.
- Hay seis anclas. Una es El Barraco (152 ha, con fuego); otra, un trozo de **68,6 ha en 40,158 N, 4,940 O**, el rastrojo que R05 llama «cultivo seco en la previa». Esa ancla deja pasar la charca de 40,154 N, 4,934 O, a 42 km del fuego.
- De las 52,5 ha de trozos que tocan la orilla antes del cierre, **51,3 ha** las ancla El Barraco (a 0,8–4,4 km) y **1,2 ha** el rastrojo. Las de 42 km son pocas; el problema de fondo es el ancla, que no es de esta investigación (es de R18, trozos sueltos, o de la cercanía).

## 3. Las reglas

### 3.1 El agua de la propia imagen, robusta al humo

`agua_propia` ([reglas.py](../prototipos/r17-orillas/reglas.py)): **B8A < 0,08 y B12 < 0,07, en masas de ≥ 1 ha**. No usa el verde.

- El humo sube el visible y algo el NIR, pero el SWIR atraviesa el humo y el carbón tiene B12 ≈ 0,15–0,25: no pasa.
- Frente al índice con B03 del sondeo ([agua_humo.json](../prototipos/r17-orillas/agua_humo.json), `png-lineal`):

| Fecha | Agua propia ha | De ella a > 100 m del agua de WorldCover | Índice B03/B8A > 0 a > 100 m de WorldCover |
| --- | --- | --- | --- |
| 24 jul (humo) | 1.122,1 | 4,6 | 2.661,9 |
| 26 jul (humo) | 1.386,9 | 1,7 | 10.519,8 |
| 29 jul | 1.680,3 | 2,6 | 47,7 |

Con `cb-por-defecto`, JPEG y 60 m, el 24 y el 26 jul, el agua propia a > 100 m de WorldCover se queda en 1,7–9,6 ha, y el índice con B03, en 2.623–10.852 ha.

Bajo el humo el agua propia ve menos agua (1.122 ha el 24 jul frente a 1.680 el 29 jul): el humo aclara el NIR del agua por encima de 0,08. Ese error es el bueno: donde no ve agua, la regla no quita nada.

### 3.2 Las candidatas

Todas se aplican dentro de la cadena de F1, en su sitio, y protegen el fuego activo: no actúan a ≤ 500 m de él. Radios redondeados a píxeles como el cierre de F1 (a 60 m/px, 20 m es 0 px y no hace nada; 40 y 60 m son 1 px).

| Nombre | Dónde actúa | Qué hace |
| --- | --- | --- |
| A_franja20/40/60 | Por píxel, antes de los trozos | Fuera todo lo que esté a ≤ 20/40/60 m del agua propia. |
| B_cierre_sin_orilla40 | En el cierre | El cierre de 40 m no puede añadir píxeles en el agua propia ni a ≤ 40 m de ella. |
| C_trozo_orilla40/60_50 | Por trozo | Fuera los trozos sin fuego activo con la mitad o más de sus píxeles a ≤ 40/60 m del agua propia: el anillo fino que sigue el agua. |
| D_indef025_40/60 | Por píxel | `nbr_indefinido` más alto solo junto al agua: a ≤ 40/60 m, el NBR no vale si B8A + B12 < 0,25 (el margen mojado). |
| E_oscura_o_clara60 | Por píxel | Como D a 60 m, y además fuera lo claro (media del visible > 0,13: el lecho seco al descubierto). |
| Combinaciones | | A40+B, D40+B, E60+B, C40+B, E60+C40 y E60+C40+B; U40 y U60 son E + C + B con un solo radio. |

### 3.3 Resultados

**Toda la orilla falsa de la línea base**, sumando las 4 entradas: 1.300,8 ha en muestra y 1.866,5 ha fuera de muestra. «Orilla falsa» = lo marcado que no es quemado real y está a ≤ 60 m del agua de WorldCover, lejos de EMS o en la zona gris. Fuente: [tabla.py](../prototipos/r17-orillas/tabla.py) sobre `resultados_*.json`, 28 casos (7 fechas × 4 entradas).

| Regla | Muestra: orilla falsa quitada ha | Muestra: real perdido ha | Muestra: peor % | Fuera: orilla falsa quitada ha | Fuera: otro FP quitado ha | Fuera: real perdido ha | Fuera: peor % (caso) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| U60 (E60 + C60 + B60) | 809,0 | 175,4 | 0,17 | 1.157,5 | 6,0 | 405,4 | 0,17 (2 ago, png-lineal) |
| **`orilla_de_agua`** (E60+C40+B con B04 > 0,15) | **788,7** | **141,4** | **0,13** | **1.108,7** | 5,1 | **312,0** | **0,12 (2 ago, png-lineal)** |
| E60+C40+B (media del visible > 0,13) | 784,4 | 141,6 | 0,13 | 1.107,8 | 4,4 | 309,5 | 0,12 (2 ago, png-lineal) |
| E60+C40+B con B04 > 0,13 | 804,6 | 149,2 | 0,14 | 1.141,0 | 5,1 | 329,7 | 0,13 (2 ago, png-lineal) |
| A40+B | 839,2 | 156,7 | 0,14 | 1.067,6 | 6,0 | 451,4 | 0,29 (2 ago, jpg) |
| A_franja60 | 816,9 | 207,5 | 0,20 | 1.024,5 | 11,3 | 643,9 | 0,44 (2 ago, jpg) |
| U40 (E40 + C40 + B40) | 762,3 | 127,6 | 0,10 | 996,3 | 4,0 | 292,0 | 0,12 (2 ago, png-lineal) |
| E60+B | 712,0 | 114,5 | 0,11 | 975,8 | 3,5 | 262,1 | 0,10 (2 ago, png-lineal) |
| E60+C40 | 689,6 | 111,9 | 0,11 | 896,4 | 4,1 | 233,8 | 0,09 (2 ago, png-lineal) |
| A_franja40 | 750,8 | 122,9 | 0,10 | 846,7 | 6,0 | 364,8 | 0,27 (2 ago, jpg) |
| D40+B | 686,4 | 101,3 | 0,09 | 795,2 | 1,6 | 229,1 | 0,10 (2 ago, png-lineal) |
| C40+B | 736,6 | 105,9 | 0,08 | 763,2 | 2,6 | 240,2 | 0,11 (2 ago, png-lineal) |
| E_oscura_o_clara60 | 550,0 | 79,2 | 0,08 | 645,4 | 3,2 | 176,0 | 0,07 (2 ago, png-lineal) |
| C_trozo_orilla60_50 | 698,4 | 102,7 | 0,09 | 541,6 | 5,2 | 210,9 | 0,12 (2 ago, png-lineal) |
| B_cierre_sin_orilla40 | 375,7 | 38,5 | 0,03 | 509,1 | 0,3 | 129,2 | 0,06 (2 ago, png-lineal) |
| A_franja20 | 510,0 | 55,8 | 0,06 | 481,7 | 1,4 | 153,6 | 0,14 (2 ago, jpg) |
| C_trozo_orilla40_50 | 647,5 | 84,9 | 0,07 | 481,2 | 2,3 | 152,3 | 0,07 (2 ago, png-lineal) |
| D_indef025_60 | 531,9 | 71,6 | 0,06 | 467,5 | 1,4 | 148,0 | 0,07 (2 ago, png-lineal) |
| D_indef025_40 | 524,2 | 61,5 | 0,05 | 463,7 | 1,3 | 145,1 | 0,07 (2 ago, png-lineal) |

- **Todas cumplen el criterio con margen**: el peor caso fuera de muestra es 0,44 % (A_franja60, 2 ago JPEG).
- **Casi no tocan otra cosa**: fuera de la orilla quitan como mucho 11 ha de otros FP en 16 casos.
- **El «real perdido» es pesimista.** Una quinta parte cae dentro del agua de WorldCover (29,4 de 141,4 ha en muestra y 54,4 de 312,0 fuera, para `orilla_de_agua`): son polígonos de EMS que cubren el embalse, no carbón. El resto es la franja de transición entre el agua y la vegetación quemada, donde EMS dibuja a 10 m.
- **Frontera.** Ordenadas por lo que quitan fuera de muestra, cada paso a la siguiente cuesta más quemado real por ha de orilla quitada. U60 quita 49 ha más que `orilla_de_agua` a cambio de 93 ha de quemado real; U40 quita 112 ha menos y solo ahorra 20 ha.

**`orilla_de_agua` por fecha y entrada.** «Orilla falsa» como arriba; «otro» es el FP quitado que no está junto al agua.

| Fecha | Entrada | Orilla falsa ha | Quitada ha | Quitada % | Otro quitado ha | Real perdido ha | Real perdido % |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 16 jul | png-lineal | 96,2 | 84,7 | 88 | 0,0 | 0,0 | 0,00 |
| 16 jul | cb-por-defecto | 94,2 | 83,2 | 88 | 0,0 | 0,0 | 0,00 |
| 16 jul | jpg | 62,4 | 45,7 | 73 | 0,0 | 0,0 | 0,00 |
| 16 jul | 60m | 51,8 | 28,4 | 55 | 0,0 | 0,0 | 0,00 |
| 24 jul | png-lineal | 90,0 | 37,7 | 42 | 0,8 | 17,9 | 0,13 |
| 24 jul | cb-por-defecto | 89,0 | 32,4 | 36 | 0,8 | 16,4 | 0,12 |
| 24 jul | jpg | 76,6 | 29,6 | 39 | 1,0 | 13,7 | 0,11 |
| 24 jul | 60m | 74,9 | 23,8 | 32 | 0,4 | 12,6 | 0,10 |
| 26 jul | png-lineal | 200,0 | 141,5 | 71 | 1,7 | 26,3 | 0,08 |
| 26 jul | cb-por-defecto | 202,8 | 136,8 | 67 | 0,9 | 24,3 | 0,07 |
| 26 jul | jpg | 120,4 | 75,8 | 63 | 0,5 | 14,1 | 0,05 |
| 26 jul | 60m | 142,6 | 69,1 | 48 | 0,0 | 16,2 | 0,05 |
| 29 jul | png-lineal | 178,0 | 120,2 | 68 | 0,2 | 35,2 | 0,09 |
| 29 jul | cb-por-defecto | 185,1 | 123,4 | 67 | 2,1 | 37,6 | 0,09 |
| 29 jul | jpg | 173,7 | 103,6 | 60 | 0,1 | 20,7 | 0,06 |
| 29 jul | 60m | 138,6 | 56,2 | 41 | 0,4 | 18,7 | 0,05 |
| 2 ago | png-lineal | 47,7 | 32,7 | 68 | 0,1 | 24,4 | 0,12 |
| 2 ago | cb-por-defecto | 49,3 | 32,7 | 66 | 0,1 | 24,4 | 0,12 |
| 2 ago | jpg | 25,9 | 16,6 | 64 | 0,8 | 17,7 | 0,10 |
| 2 ago | 60m | 46,1 | 20,9 | 45 | 0,0 | 18,7 | 0,10 |
| 8 ago | png-lineal | 276,4 | 184,0 | 67 | 0,4 | 38,2 | 0,09 |
| 8 ago | cb-por-defecto | 291,4 | 182,2 | 63 | 0,4 | 37,3 | 0,09 |
| 8 ago | jpg | 190,3 | 114,0 | 60 | 0,1 | 16,7 | 0,04 |
| 8 ago | 60m | 260,6 | 121,7 | 47 | 0,4 | 22,3 | 0,06 |
| Tres Cantos 13 ago | png-lineal | 1,4 | 0,1 | — | 0,0 | 0,0 | 0,00 |
| Tres Cantos 13 ago | cb-por-defecto | 1,8 | 0,5 | — | 0,0 | 0,0 | 0,00 |
| Tres Cantos 13 ago | jpg | 0,0 | 0,0 | — | 0,0 | 0,0 | 0,00 |
| Tres Cantos 13 ago | 60m | 0,0 | 0,0 | — | 0,0 | 0,0 | 0,00 |

- **El 16 jul**, el control, quita el 88 % de la orilla en `png-lineal` sin tocar El Barraco ni las cicatrices. «—»: menos de 5 ha de orilla, sin porcentaje.
- **El 24 jul** quita solo el 32–42 %: el fuego activo protege la orilla a ≤ 500 m y el humo aclara el agua, que deja de verse como agua (§3.1).
- **Por entrada**, sin el 24 jul ni Tres Cantos: `png-lineal` y `cb-por-defecto` quitan el 63–88 %, JPEG el 60–73 % y 60 m el 41–55 %. A 60 m la franja es de 1 px y el píxel mezcla más orilla con tierra.
- **Tres Cantos** casi no tiene orilla marcada: la regla no hace nada, y no pierde nada.

**El humo y la prueba de «claro».** El humo sube el visible, así que el «claro» podría quitar carbón bajo el humo. Medido con la media del visible > 0,13 y la capa `smoke` de la propia imagen ([humo_claro.json](../prototipos/r17-orillas/humo_claro.json)): bajo el humo detectado, `orilla_de_agua` quita 0,8 ha el 24 jul y 3,2 ha el 26 jul. Sin «claro», el 24 jul quitaría 6,3 ha menos de orilla falsa y 4,4 ha menos de quemado de EMS. Es la fecha con peor relación, y aun así cumple.

**Tiempo** ([tiempo.json](../prototipos/r17-orillas/tiempo.json), mínimo de 5 pasadas, con otras 7 sesiones en la máquina): la cadena entera tarda 0,44–0,96 s a 20 m y 0,06 s a 60 m; `orilla_de_agua` añade **0,19–0,31 s** a 20 m y **0,01 s** a 60 m (dos tandas de medida). La primera versión, con dilataciones y distancias sobre la imagen entera, añadía 1,2 s; la final solo trabaja sobre los píxeles de agua y de su franja.

**Figuras** (magenta: contorno de lo que marca la cadena de hoy; cian: lo que quita `orilla_de_agua`; amarillo: fuego activo). El Burguillo, 40,43 N 4,59 O:

| 16 jul, control | 24 jul, con humo | 8 ago, tras el incendio |
| --- | --- | --- |
| ![16 jul](../prototipos/r17-orillas/figuras/16jul-orilla_de_agua-swir.png) | ![24 jul](../prototipos/r17-orillas/figuras/24jul-orilla_de_agua-true_color.png) | ![8 ago](../prototipos/r17-orillas/figuras/8ago-orilla_de_agua-swir.png) |

El 8 ago, lo que se quita es la banda clara del lecho al descubierto entre el agua y la vegetación quemada: no puede arder. El 24 jul se ven trozos cian en la orilla sur, ya quemada, entre humo: una parte es quemado real que la regla pierde (17,9 ha ese día en toda la escena, el 0,13 %).

## 4. Recomendación: `orilla_de_agua`

**Regla.** La orilla del agua propia es zona dudosa, salvo a ≤ 500 m del fuego activo. Allí:

1. **Un píxel solo cuenta si parece carbón.** A ≤ 60 m del agua, fuera lo oscuro (B8A + B12 < 0,25: el margen mojado) y lo claro (B04 > 0,15: el lecho seco). Va junto a `nbr_indefinido`, antes de los trozos. Con la media de B02, B03 y B04 > 0,13 da lo mismo (§3.3), pero B04 es la única visible que `_fill_overlay` rellena bajo los rótulos.
2. **Un trozo que vive en la orilla no cuenta.** Fuera los trozos sin fuego activo con la mitad o más de sus píxeles a ≤ 40 m del agua. Va junto a `componente_sin_carbon`.
3. **El cierre no rellena la orilla.** El cierre de 40 m no añade píxeles en el agua ni a ≤ 40 m de ella.

Agua propia: B8A < 0,08 y B12 < 0,07, en masas de ≥ 1 ha. Los radios se redondean a píxeles como el cierre de F1; sin escala, como F1, se suponen 20 m/px.

Un ejemplo, la orilla norte del Burguillo el 16 jul (figura de §3.3): los píxeles sueltos con B8A 0,055 y B12 0,077 (suma 0,13) salen por oscuros; los trozos alargados que siguen el agua salen por vivir en la franja; y el cierre ya no los une en una línea. El Barraco, a 0,8 km y con fuego, no se toca.

**Por qué esta y no otra.**

- Quita el 59 % de la orilla falsa fuera de muestra (1.108,7 de 1.866,5 ha; en muestra, el 61 %) sin pasar del 0,13 % de pérdida en ningún caso. Las que quitan más (U60, A40+B) pierden mucho más quemado real por ha quitada (§3.3).
- Ataca las tres causas del mecanismo (§2.1): el píxel del borde (1), los trozos que sobreviven sueltos (2) y el cierre que los une (3). Las tres comparten la misma franja del agua propia, que se calcula una vez.
- Solo usa las dos imágenes y aguanta el humo: el agua propia no inventa agua bajo el humo (§3.1).
- Cuesta 0,2–0,3 s a 20 m.

**Código.** [reglas.py](../prototipos/r17-orillas/reglas.py), `orilla_de_agua(b04, b8a, b12, valid, fire, scale_m)` → `Orilla(quitar, franja_trozo, no_cerrar)`, más `trozos_de_orilla(label, sizes, en_franja, on_fire)` para el paso 2. Es una función pura de numpy y scipy. Pruebas: [test_reglas.py](../prototipos/r17-orillas/test_reglas.py) (13, sintéticas) y [test_cadena.py](../prototipos/r17-orillas/test_cadena.py) (con datos: la cadena con ganchos = la de la aplicación, y la función única = sus tres piezas medidas, en 16 jul, 24 jul y 8 ago a 60 m). La versión rápida da además lo mismo que las piezas en los 28 casos (`resultados_*_b04.json`, `orilla_media_013`).

**Para pasarla a `core/detectors/burned_area.py`** (un cambio en F1):

- En `detect`, tras `_fill_overlay`: `orilla = orilla_de_agua(b04, b8a, b12, domain, fire, scene.filter_scale_m)` con las bandas rellenas.
- `burned &= ~orilla.quitar`; en `keep`, `&= ~trozos_de_orilla(...)` con `orilla.franja_trozo` en la lista de píxeles; y en `_close`, `closed &= ~(orilla.no_cerrar & ~burned)`.
- El fuego activo ya llega en `context.detections`. Añadir un motivo a `reason_masks` (p. ej., `water_shore`) con lo que quita, para la interfaz.
- Cambia la línea base de F1 (`f1.json`): menos área quemada y menos CE en las fechas con embalse.

**Decidido (dime si lo cambio).**

- La verdad «junto al agua» para medir es WorldCover ≤ 60 m; ninguna regla la usa.
- La orilla falsa incluye la zona gris junto al agua: el Burguillo queda a < 100 m de EMS y si no, no contaría.
- 500 m de protección alrededor del fuego activo, sin barrer el valor: el 16 jul El Barraco está a 0,8 km de la orilla y no se pierde nada.
- Recomiendo E60+C40+B y no U60 ni A40+B, por la relación entre lo quitado y lo perdido, aunque todas cumplen el 1 %.
- El «claro» con B04 > 0,15 y no con la media del visible: da lo mismo y B04 es la que F1 rellena.

## 5. Lo que queda sin resolver

| Problema | Medida y siguiente paso |
| --- | --- |
| Anclas que no son fuego | El 16 jul un rastrojo de 68,6 ha (40,158 N, 4,940 O) ancla la cercanía y deja pasar orillas a 42 km (1,2 ha). Es de R18 o de la cercanía: anclar solo con fuego activo o con un trozo de carbón real. |
| Orilla que queda | Fuera de muestra quedan 758 ha de orilla falsa (41 %). Sobre todo a 60 m, en JPEG y junto al fuego el 24 jul. No se probó un radio por entrada. |
| Ríos | El agua propia pide masas de ≥ 1 ha: un río estrecho (< 20 m) no se ve como agua a 20 m. No se midió la orilla de los ríos aparte; no apareció entre las masas con más marcado (§2.2). |
| Otras entradas | No medidas: bandas en bruto (E3), `recorte-reescalado` sin escala, `true-color-hoc` y las SWIR con otras composiciones. |
| Escenas nuevas | La validación independiente la hace R24 en las escenas de R16 y R22. |

## 6. Cómo reproducirlo

Desde `backend/` (usa su entorno de uv). Los datos van fuera de git, en `data/external/r17-*`.

```bash
# los casos que faltan (desde la raíz del repo; ~1 min por escena)
for e in sierra-oeste-2026/2026-07-29_S2B sierra-oeste-2026/2026-08-02_S2A sierra-oeste-2026/2026-08-08_S2B \
         sierra-oeste-2026/2026-07-16_S2A sierra-oeste-2026/2026-07-24_S2C sierra-oeste-2026/2026-07-26_S2A \
         tres-cantos-2025/2025-08-13_S2B; do
  uv run scripts/generar_casos.py data/external/sentinel2/$e data/external/r17-casos/$(basename $e)
done
cd backend
uv run --with pytest pytest -q ../research/prototipos/r17-orillas/test_reglas.py   # las reglas puras
uv run python ../research/prototipos/r17-orillas/perfil.py                          # §2.1 y §2.2
uv run python ../research/prototipos/r17-orillas/separar.py 24jul 26jul 29jul 8ago   # §2.1, poblaciones
uv run python ../research/prototipos/r17-orillas/lejanos.py 16jul png-lineal        # §2.3
uv run python ../research/prototipos/r17-orillas/agua_humo.py 24jul,26jul,29jul png-lineal   # §3.1
uv run python ../research/prototipos/r17-orillas/medir.py 16jul 24jul 26jul --salida resultados_muestra.json
uv run python ../research/prototipos/r17-orillas/medir.py 29jul 2ago 8ago tc13ago --salida resultados_fuera.json
uv run python ../research/prototipos/r17-orillas/medir.py 16jul 24jul 26jul --reglas U40,U60,E60+C40+B --salida resultados_muestra_u.json
uv run python ../research/prototipos/r17-orillas/medir.py 29jul 2ago 8ago tc13ago --reglas U40,U60,E60+C40+B --salida resultados_fuera_u.json
uv run python ../research/prototipos/r17-orillas/medir.py 16jul 24jul 26jul --reglas orilla_de_agua,orilla_B04_013,orilla_media_013 --salida resultados_muestra_b04.json
uv run python ../research/prototipos/r17-orillas/medir.py 29jul 2ago 8ago tc13ago --reglas orilla_de_agua,orilla_B04_013,orilla_media_013 --salida resultados_fuera_b04.json
uv run python ../research/prototipos/r17-orillas/tabla.py                           # §3.3
uv run python ../research/prototipos/r17-orillas/humo_claro.py 24jul:png-lineal 26jul:png-lineal 29jul:png-lineal 8ago:png-lineal
uv run python ../research/prototipos/r17-orillas/tiempo.py 24jul:png-lineal 8ago:png-lineal 8ago:60m
uv run python ../research/prototipos/r17-orillas/figuras.py 16jul 40.432 -4.585 orilla_de_agua   # y 24jul, 8ago
```

- EFFIS 2025 de Tres Cantos: `comun.effis_tc` lee `data/external/r17-effis/effis_2025_tc.tif`, una ventana del ráster de severidad de EFFIS (`severity_2025.tiff`) recortada a la escena con 0,02° de margen, como `cicatriz.effis` de R05.
- La primera vez, la verdad de EMS de cada malla tarda 1–2 min; se guarda en `data/external/r17-cache/`.
- Partió del sondeo del 14 oct: sus `agua.py`, `agua2.py` y `perfil.py` están copiados sin cambios en [sondeo-14oct/](../prototipos/r17-orillas/sondeo-14oct/) (apuntan a rutas del minipc). `perfil.py`, `separar.py` y `lejanos.py` son su versión ampliada.
- Los `resultados_*.json` se escribieron en varias tandas (las reglas se fueron añadiendo); `tabla.py` los junta. En `resultados_*_b04.json`, `orilla_media_013` es la primera versión de la regla (media del visible > 0,13), que da lo mismo que `E60+C40+B`.
