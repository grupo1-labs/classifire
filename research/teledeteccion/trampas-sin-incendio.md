# Trampas sin incendio (R22)

R22. Investigación de la noche del 14 al 15 oct 2026. [Prototipos, resultados y miniaturas](../prototipos/r22-trampas/).

**Trampa**: un sitio que, sin incendio, se parece a un fuego o a un área quemada en las dos imágenes del reto. En este documento, «s/e» quiere decir «sin escala declarada», el camino más probable del jueves.

## En corto

- **El fuego activo casi aguanta las trampas.** En las escenas de agosto, en 15 sitios y 6 formatos, `png-lineal` no marca ni un píxel de fuego. Con `cb-por-defecto` y con las bandas, solo sale **una antorcha real** de la refinería de Escombreras (6 px, 0,24 ha, 37,5700 N 0,9158 O; B12 = 1,4–1,5 con B11 = 0,7–0,8). Es calor de verdad, pero no un incendio. El JPEG inventa **0,1–0,5 ha** de fuego en nivel bajo en 7 sitios, y **6,2 ha (11 px en alto)** en la mina roja de Alquife (Guadix) (§3).
- **En julio**, la segunda escena por sitio añade dos casos.
  - Un **punto caliente en el centro de Madrid** (40,4121 N, 3,7035 O; 0,2–0,4 ha): lo ven PNG, `cb-por-defecto` y las bandas, y emite (B12 = 0,91 con B11 = 0,64). Sin confirmar.
  - La **mina de Alquife ya da fuego en PNG** (0,72 ha en `cb-por-defecto`, 2 px en alto): relaves que reflejan B12 ≈ B11 con el NIR muy bajo. La E3 los quita.
- **El área quemada no aguanta.** En sitios donde nada ha ardido marca de **12 a 2.449 ha** por sitio: **9.991 ha** en total en `png-lineal` a 20 m. Lo peor: Sanlúcar (2.290 ha de tierra arada), Madrid (1.997 ha de tejados), Sines (1.652), Riotinto (1.260, la mina) y Tarragona (905) (§2).
- **Por qué pasa.** Sin fuego activo, los filtros de R05 no tienen referencia. El carbón de R05 mide contra el fuego y, sin fuego, no quita nada. La cercanía toma como ancla el trozo mayor, que aquí es la propia trampa. Lo que sobra es casi todo «posible» (69–100 %) y en trozos pequeños (el 76–95 % de los trozos, de menos de 1 ha), como en el sondeo.
- **No engañan.** Las nubes y sus sombras, las salinas rosas, las orillas de Buendía, el agua de Cádiz y las termosolares de torre y de cilindros (Sanlúcar, Andasol) salen limpias.
- **Arreglo propuesto: `trozo_sin_carbon_semilla_cerca`.** Quita un trozo de área quemada si ni su décima parte más carbonizada llega a BAI 100. Si el trozo toca una semilla física de fuego, solo se queda lo que está a 500 m o menos de ella (§4).
  - En las trampas quita el **63–75 %** en todos los formatos, también con JPEG a 60 m. En julio, fuera de muestra para las trampas, quita el **70–79 %**.
  - En Sierra Oeste y Tres Cantos pierde como mucho el **0,53 %** del quemado de referencia fuera de muestra (2 ago, JPEG s/e; 0,44 % con JPEG a 60 m) y el 0,32 % en muestra. Cumple el criterio del 1 %.
  - Fuera de muestra quita **6.106 de las 7.069 ha** de FP que deja R05 (86 %). Sobre todo donde no hay fuego (2 y 8 ago, Tres Cantos) y con JPEG, donde el fuego que inventa el JPEG ya no protege trozos sin carbón.
  - Con el JPEG del 26 jul quita 253 ha de la cicatriz de Las Navas, que R05 §7 dejaba sin resolver. En los días con fuego y en PNG casi no cambia nada (≤ 0,04 % el 24 y el 26 jul).
  - Tiene que ir **después del cierre de 40 m**, sobre la máscara final. Dentro del detector y antes del cierre pierde hasta el 3,24 % (2 ago): la cicatriz aún está partida en trozos de baja severidad.
  - Tarda 0,39 s en la escena de 10 Mpx del 24 jul.
- **Lo que queda sin resolver**, unas 3.500 ha en las trampas: la mina de Riotinto, las tierras rojas aradas de Sanlúcar, la mina de Alquife, la roca oscura del Pirineo y el polo químico de Huelva. Son oscuros como el carbón, y con 5 bandas no se distinguen. Una previa (escenario 2) las resolvería: en Sanlúcar el NBR ya era el mismo 20 días antes (§5).

## 1. Cómo se midió

**Sitios.** 15 recuadros de unos 13 × 13 km. Cada uno se eligió por una trampa conocida. Las coordenadas están en [sitios.py](../prototipos/r22-trampas/sitios.py).

| Sitio | Trampa | Escena |
| --- | --- | --- |
| huelva-refineria | Refinería de La Rábida, antorchas, polo químico y balsas | 13 ago 2026, S2C |
| escombreras | Refinería y antorchas de Cartagena-Escombreras | 29 ago, S2A |
| tarragona | Refinería y polo petroquímico | 29 ago, S2A |
| sines | Refinería de Sines (Portugal) | 11 ago, S2B |
| solar-usagre | Fotovoltaica de Núñez de Balboa (Badajoz) | 13 ago, S2C |
| solar-sanlucar | Termosolares de torre PS10/PS20 y cilindros de Solnova | 28 ago, S2B |
| solar-guadix | Termosolares de cilindros de Andasol (y la mina de Alquife al lado) | 22 ago, S2A |
| almeria-invernaderos | Invernaderos del Campo de Dalías | 5 ago, S2B |
| riotinto | Minas a cielo abierto, suelos rojos y aguas ácidas | 28 ago, S2B |
| torrevieja | Salinas rosas de Torrevieja y La Mata | 2 ago, S2B |
| madrid | Ciudad: tejados, asfalto y vías | 30 ago, S2C |
| buendia | Embalse de Buendía a final de verano | 30 ago, S2C |
| cadiz | Bahía de Cádiz: agua, salinas y marismas | 5 ago, S2A |
| pirineo | Alta montaña (Maladeta): roca, nieve y sombras | 29 ago, S2A |
| nubes-iberico | Nubes de evolución (35 % de la tesela) y sus sombras | 20 ago, S2C |

**Escenas.** [elegir.py](../prototipos/r22-trampas/elegir.py) busca en Earth Search, para cada sitio, la escena L2A más despejada entre el 1 jul y el 15 sep de 2026 que lo cubre entero, y prefiere agosto, que es más seco. Para las nubes busca una con nubes. La elección queda en [eleccion.json](../prototipos/r22-trampas/eleccion.json). [descargar.sh](../prototipos/r22-trampas/descargar.sh) baja las escenas con `scripts/descargar_escenas.py --bbox` y genera los 14 casos con `scripts/generar_casos.py`. Todo va a `data/external/r22-trampas/`, unos 6 min.

**Sin incendio.** [effis.py](../prototipos/r22-trampas/effis.py) pide al WFS de EFFIS (`modis.ba.poly`) los incendios de cada recuadro. Ninguno ardía en la fecha de su escena. Lo más cercano:

- **Huelva**: dos incendios anteriores a la escena, Palos de la Frontera el 6 jul (7 ha) y Moguer el 2 ago (16 ha).
- **Usagre y Cádiz**: incendios posteriores, el 5 oct y el 9 sep.

**Calor real.** [calor.py](../prototipos/r22-trampas/calor.py) busca en las bandas medidas de cada escena los píxeles que emiten a 2,2 µm, con la prueba de HOTMAP que usa la cadena E3 (B12 ≥ 1,4·B11 y B12 ≥ 0,25), y los que pasan la semilla de R01. Solo Escombreras tiene semillas: 3 px en 37,5700 N 0,9158 O. La lista completa está en [calor.json](../prototipos/r22-trampas/calor.json). La prueba de B12/B11 sola también salta en bordes de nubes y de objetos brillantes: 63 px en la escena de nubes y 36 en Madrid. Por eso la E3 la combina con la semilla.

**Análisis.** [bateria.py](../prototipos/r22-trampas/bateria.py) carga cada caso con `wildfire.inputs.load` y pasa los detectores de `REGISTRY`, como `backend/tests/acceptance/test_f1.py` y con la cercanía activada (la opción por defecto). Corre 6 casos: `png-lineal`, `cb-por-defecto`, `cb-por-defecto-jpg`, `cb-por-defecto-60m`, `cb-por-defecto-60m-jpg` y `bandas`. Cada uno va sin escala y con su escala real; las bandas, solo a 20 m. La batería entera tarda menos de 1 min. Las ha se cuentan con el píxel real del suelo, aunque no se declare escala.

**Incendio de verdad.** [medir_sierra.py](../prototipos/r22-trampas/medir_sierra.py) mide como R05. Pasa cada regla por Sierra Oeste, en muestra (16, 24 y 26 jul) y fuera de muestra (29 jul y 2 y 8 ago), y por Tres Cantos (13 y 15 ago 2025, fuera de muestra). Usa `png-lineal`, `cb-por-defecto`, su JPEG y la versión a 60 m, cada uno sin escala y con la real. El JPEG a 60 m se mide aparte, con `--casos cb-por-defecto-60m-jpg`. La referencia, en [verdad.py](../prototipos/r22-trampas/verdad.py):

- **Sierra Oeste**: el quemado de EMSR900 de cualquier producto y fecha, como `comun.quemado_ems` de R05. Es falso positivo (FP) lo marcado a más de 100 m de todo quemado o zona no analizada de EMS, como `comun.fuera_de_ems`.
- **16 jul**: es anterior al gran incendio, así que el quemado real es El Barraco, que ardía ese día. Las cicatrices viejas (Las Navas y Navaluenga 2025, Navalacruz 2021) van a la zona gris.
- **Tres Cantos**: el perímetro de EFFIS del 12 ago 2025 (2.037 ha). Es FP lo marcado a más de 100 m de todo incendio de EFFIS.

Los casos de Sierra Oeste a 60 m y los de fuera de muestra no estaban en `data/external/casos/`. Se generaron con [casos_sierra.sh](../prototipos/r22-trampas/casos_sierra.sh). El quemado de EMS se rasteriza una sola vez en la malla nativa de 20 m, porque los polígonos ocupan 172 MB en WKB.

## 2. Catálogo: qué marca cada trampa

Salida de [tablas.py](../prototipos/r22-trampas/tablas.py) sobre la batería, sin ninguna regla nueva. «png» es `png-lineal`; «cb», `cb-por-defecto`; «cb-60m», su versión a 60 m, que da lo mismo sin escala que con ella.

**Área quemada** (ha / trozos):

| Sitio | png s/e | png | cb | cb-jpg s/e | cb-jpg | cb-60m | bandas | % posible (png 20 m) | % trozos < 1 ha | Clase principal (WorldCover) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| huelva-refineria | 253 / 191 | 324 / 254 | 374 / 287 | 65 / 68 | 377 / 276 | 219 / 81 | 358 / 273 | 97 | 82 | cultivo 36 %, urbano 34 % |
| escombreras | 261 / 292 | 301 / 176 | 364 / 239 | 189 / 150 | 212 / 183 | 189 / 40 | 360 / 235 | 97 | 88 | suelo desnudo 37 %, urbano 30 % |
| tarragona | 736 / 1314 | 905 / 786 | 930 / 782 | 375 / 412 | 533 / 555 | 410 / 172 | 921 / 780 | 98 | 85 | urbano 59 %, cultivo 20 % |
| sines | 1.283 / 1020 | 1.652 / 622 | 1.774 / 611 | 1.057 / 641 | 1.236 / 451 | 1.205 / 203 | 1.770 / 591 | 99 | 82 | pasto 40 %, cultivo 23 % |
| solar-usagre | 399 / 282 | 121 / 50 | 152 / 63 | 596 / 542 | 407 / 195 | 165 / 19 | 256 / 94 | 100 | 76 | cultivo 75 %, sin dato 19 % |
| solar-sanlucar | 1.838 / 630 | 2.290 / 544 | 2.449 / 538 | 1.335 / 262 | 1.452 / 265 | 1.899 / 170 | 2.418 / 530 | 96 | 77 | cultivo 69 %, urbano 13 % |
| solar-guadix | 271 / 48 | 331 / 125 | 332 / 125 | 259 / 29 | 289 / 43 | 319 / 25 | 331 / 122 | 69 | 89 | pasto 43 %, cultivo 26 % |
| almeria-invernaderos | 153 / 182 | 203 / 178 | 210 / 181 | 102 / 67 | 129 / 95 | 39 / 36 | 209 / 178 | 100 | 86 | pasto 69 %, urbano 19 % |
| riotinto | 909 / 634 | 1.260 / 629 | 1.278 / 624 | 663 / 314 | 842 / 360 | 867 / 129 | 1.274 / 619 | 95 | 87 | suelo desnudo 44 %, pasto 15 % |
| torrevieja | 118 / 313 | 117 / 199 | 124 / 202 | 290 / 547 | 301 / 239 | 56 / 29 | 119 / 193 | 98 | 87 | cultivo 32 %, urbano 25 % |
| madrid | 1.548 / 1752 | 1.997 / 854 | 2.011 / 862 | 865 / 728 | 1.004 / 490 | 1.012 / 174 | 2.010 / 860 | 99 | 89 | urbano 99 %, arbolado 1 % |
| buendia | 18 / 76 | 41 / 168 | 13 / 32 | 35 / 113 | 115 / 175 | 13 / 18 | 12 / 30 | 99 | 95 | cultivo 62 %, pasto 26 % |
| cadiz | 52 / 187 | 74 / 261 | 80 / 268 | 95 / 179 | 59 / 143 | 21 / 22 | 80 / 267 | 99 | 93 | urbano 55 %, agua 29 % |
| pirineo | 117 / 197 | 221 / 255 | 224 / 254 | 54 / 79 | 213 / 187 | 63 / 57 | 222 / 258 | 96 | 87 | suelo desnudo 93 %, pasto 4 % |
| nubes-iberico | 182 / 200 | 154 / 98 | 170 / 113 | 1.120 / 937 | 815 / 248 | 106 / 29 | 161 / 97 | 99 | 86 | urbano 79 %, cultivo 10 % |

**Qué es cada trampa.** Coordenadas del trozo mayor en `png-lineal` a 20 m, latitud N y longitud O salvo que se diga E. Las miniaturas tienen tres paneles: True Color, SWIR y lo marcado. En el tercero, el fuego va en rojo, el quemado probable en amarillo y el posible en naranja.

| Sitio | Qué se marca y por qué | Miniatura |
| --- | --- | --- |
| Huelva | 54 ha en el polo químico, junto a la refinería (37,1852 N, 6,9254 O): suelo industrial oscuro, con B04 = 0,11 y B8A = 0,12. Las dos cicatrices de EFFIS de 2026 **no se marcan**: su NBR mediano es −0,04/−0,06, una quema leve de pasto por encima del umbral. Es omisión, no FP. | huelva-refineria.png |
| Escombreras | 132 ha de suelo desnudo y escombreras de la sierra (37,5989 N, 0,8759 O) y 48 ha de la refinería. | escombreras.png |
| Tarragona | 133 ha de pasto seco junto al polo y 54 ha de naves y tejados (41,1634 N, 1,1700 E). | tarragona.png |
| Sines | Pasto y cultivo secos: 175 ha en 37,9653 N, 8,8505 O. La refinería apenas aporta. | sines.png |
| Usagre | Rastrojos claros (B04 = 0,23; B8A = 0,31). La fotovoltaica no se marca. | solar-usagre.png |
| Sanlúcar | 415 y 260 ha de **tierra roja arada** (37,4278 N, 6,2720 O). Con bandas de 8 y 18 ago, ese suelo ya tenía NBR −0,09/−0,20: no ardió. Las torres PS10/PS20 y los cilindros de Solnova **no se marcan**. | solar-sanlucar.png, torres, escena entera |
| Guadix | 276 ha en la **mina de hierro de Alquife** (37,1923 N, 3,1045 O): relaves rojos, el 34 % «probable». Andasol solo da unos píxeles sueltos. | escena entera |
| Almería | Pasto y matorral secos entre los invernaderos (36,8168 N, 2,8332 O). Los invernaderos no se marcan. | almeria-invernaderos.png |
| Riotinto | Casi toda la mina: 315 y 303 ha de cortas y escombreras (37,7054 N, 6,5881 O), oscuras (B8A = 0,14–0,18). | riotinto.png, escena entera |
| Torrevieja | El pueblo y los campos. Las lagunas rosas no se marcan. | torrevieja.png |
| Madrid | El centro de tejados de teja: 575 ha en 40,4190 N, 3,7032 O, todo posible. | madrid.png, escena entera |
| Buendía | Campos sueltos de 3–4 ha. Las orillas del embalse no se marcan a 20 m. | buendia.png |
| Cádiz | El fondo de una salina seca (10 ha, 36,4883 N, 6,1832 O) y tejados. No hubo brillo del sol en el agua el 5 ago. | cadiz.png |
| Pirineo | Bandas de **roca oscura** y canchales (42,6401 N, 0,6384 E). No son sombras: el sol está alto a finales de agosto. | pirineo.png, escena entera |
| Nubes | El pueblo (Teruel, 86 ha). **Ni las nubes ni sus sombras se marcan.** Con JPEG sin escala, los suelos claros de yesos y margas se llenan de motas: 1.120 ha. | nubes-iberico.png, JPEG entero |

## 3. El fuego activo

**Fuego activo** (ha / trozos; niveles de R11 en px). Solo los sitios con algo marcado; los demás dan 0 en todo.

| Sitio | png s/e | png | cb | cb-jpg s/e | cb-jpg | cb-60m | bandas |
| --- | --- | --- | --- | --- | --- | --- | --- |
| escombreras | 0 | 0 | 0,24 / 1 (medio 2, bajo 4) | 0 | 0 | 0 | 0,24 / 1 (medio 3, alto 3) |
| tarragona | 0 | 0 | 0 | 0,20 / 2 (bajo 5) | 0,20 / 2 (bajo 5) | 0 | 0 |
| sines | 0 | 0 | 0 | 0,52 / 2 (bajo 13) | 0,52 / 2 (bajo 13) | 0 | 0 |
| solar-sanlucar | 0 | 0 | 0 | 0,24 / 1 (bajo 6) | 0,24 / 1 (bajo 6) | 0 | 0 |
| solar-guadix | 0 | 0 | 0 | 6,24 / 14 (bajo 145, alto 11) | 6,24 / 14 (bajo 145, alto 11) | 0 | 0 |
| almeria-invernaderos | 0 | 0 | 0 | 0,12 / 1 (bajo 3) | 0,12 / 1 (bajo 3) | 0 | 0 |
| riotinto | 0 | 0 | 0 | 0,44 / 1 (bajo 11) | 0,44 / 1 (bajo 11) | 0 | 0 |
| madrid | 0 | 0 | 0 | 0,12 / 1 (bajo 3) | 0,12 / 1 (bajo 3) | 0 | 0 |

- **La antorcha de Escombreras es fuego de verdad, no un incendio.**
  - Emite: B12 = 1,4–1,5 con B11 = 0,7–0,8 en las bandas.
  - La ven `cb-por-defecto`, por la semilla del 255 con B8A ≤ 0,30, y las bandas, por la semilla física.
  - No la ve `png-lineal`, porque el render lineal recorta el B12 en 0,4 y un 255 lineal no siembra.
  - Tampoco el JPEG, que emborrona 6 px, ni la versión a 60 m, que la diluye.
  - Miniatura: fuego-escombreras-antorcha.png.
  - En el resto de refinerías no hay ninguna semilla en las bandas. En Huelva no hay ni rastro de calor.
  - En Sines (37,9568 N, 8,8081 O, dentro de la refinería), Tarragona y Torrevieja hay 2–4 px por sitio con firma de emisión: B12 ≥ 1,4·B11, con B12 entre 0,6 y 1,26.
  - Esos píxeles también brillan en NIR y en el visible (B8A de 0,3 a 0,77; B04 hasta 0,86), así que B12/B8A no llega a 4 y no siembran: ningún formato los marca.
  - Pueden ser antorchas más débiles o reflejos con desfase entre bandas. No se confirmaron.
- **El JPEG fabrica fuego sobre relaves rojos.** En Alquife salen 14 trozos, 11 px de ellos en alto (miniatura: fuego-guadix-mina-jpeg.png). El rojo saturado del JPEG sube el B12 por encima de la semilla. En `cb-por-defecto` (PNG), el mismo sitio da 0. El resto del falso fuego del JPEG es de 3 a 13 px en nivel bajo, en tejados y suelos claros.
- **Se probó y se descarta un filtro de contraste** ([contraste_fuego.py](../prototipos/r22-trampas/contraste_fuego.py)): conservar un trozo de fuego solo si su B12 máximo destaca sobre un anillo de 2–6 px. No separa.
  - En las trampas JPEG, el B12 del fuego falso llega al tope de 0,8 y destaca 0,31–0,64 sobre su anillo.
  - En Sierra Oeste con `png-lineal`, el fuego real se recorta en 0,4 y destaca menos.
  - Un umbral de 0,15 quita 0 px de las trampas y 2.881 px de fuego real.
- **En julio** (segunda escena por sitio, [calor-julio.json](../prototipos/r22-trampas/calor-julio.json)):
  - **Madrid, 29 jul.** Un punto caliente en 40,4121 N, 3,7035 O, en pleno centro. Lo marcan `png-lineal` (0,20 ha, 2 px en alto), `cb-por-defecto` (0,44 ha) y las bandas (0,28 ha); la E3 lo conserva porque emite (B12 = 0,91 con B11 = 0,64 y B8A = 0,13). Puede ser un incendio urbano o una fuente industrial. No se pudo confirmar. Miniatura: fuego-madrid-julio.png.
  - **Alquife, 26 jul.** La mina da fuego ya en PNG: 0,72 ha en `cb-por-defecto`, con 2 px en alto. Los relaves tienen B12 = 0,62 con B11 = 0,60 y B8A = 0,15: reflejan, no emiten, pero pasan B12/B8A ≥ 4. Con JPEG son 8 ha, 21 px en alto; con las bandas, 0, porque la E3 exige emisión. Miniatura: fuego-guadix-julio-png.png.
  - **Escombreras, 10 jul.** La antorcha sale otra vez, pero solo con las bandas (0,20 ha).
  - El resto son 0,08–0,48 ha en nivel bajo con `cb-por-defecto` o JPEG (Huelva, Tarragona, Sanlúcar, Riotinto y Torrevieja).
- **Sin regla nueva para el fuego.** El falso fuego de las trampas es pequeño y casi todo en bajo, que R11 ya avisa con el nivel. La excepción es la mina roja: hasta 21 px en alto con JPEG y 2 con PNG. Solo la E3 (B11) la separa. Con 5 bandas, un filtro de rojez o de contraste no se pudo validar (el de contraste falla, arriba).

## 4. Arreglo propuesto: `trozo_sin_carbon_semilla_cerca`

**Qué hace.** Quita un trozo de área quemada (8-vecindad) cuando el cuantil 0,9 de su BAI es menor que 100.

- El BAI es el de Chuvieco, 1/((0,1−B04)² + (0,06−B8A)²): un BAI de 100 queda a 0,1 del punto del carbón en el plano rojo–NIR. En palabras: un trozo es una cicatriz si al menos su décima parte tiene carbón.
- De un trozo sin carbón que toca una **semilla física** de fuego, la de R01 (B12 ≥ 0,35 y B12 ≥ 4·B8A), se queda lo que está a **500 m o menos** de la semilla. El crecimiento y el 255 sin firma, que el JPEG fabrica, no protegen nada.
- No añade píxeles ni toca el fuego.
- Es una función pura en [reglas.py](../prototipos/r22-trampas/reglas.py), con 9 pruebas en [test_reglas.py](../prototipos/r22-trampas/test_reglas.py).
- `trozo_sin_carbon` es la misma regla, pero respeta entero cualquier trozo con fuego. Se usa para barrer el umbral.

**Por qué este rasgo.** [rasgos.py](../prototipos/r22-trampas/rasgos.py) compara, trozo a trozo, las trampas con los trozos que caen en EMS o en EFFIS (`png-lineal` a 20 m):

- Los grandes trozos reales tienen el cuantil 0,9 del BAI entre **318 y 773**.
- Las trampas grandes (≥ 20 ha) están entre **17 y 125**, salvo Riotinto (147–711), el Pirineo (345–601), parte de Escombreras (354), Tarragona (145–405), Sines (461–613) y el polo de Huelva (240–1.023). Varias quedan justo encima de 100: el trozo mayor de Sanlúcar, en 101; los de Tarragona, Guadix y Escombreras, en 110–122.
- La mediana del trozo es más frágil. El trozo grande del 2 ago tiene la mediana del B8A en 0,15 y la del BAI en 117: un umbral en la mediana (BAI < 120) borra el 88 % del quemado de ese día.
- El cuantil 0,9 solo mira la parte más oscura del trozo, que en una cicatriz siempre existe.

**Umbral.** Se barrió el BAI mínimo con `trozo_sin_carbon`:

| BAI mínimo | 70 | 85 | **100** | 120 | 150 |
| --- | --- | --- | --- | --- | --- |
| FP de las trampas quitado (png 20 m) | 45 % | 52 % | **65 %** | 80 % | 85 % |
| Peor pérdida fuera de muestra | 0,14 % | 0,27 % | **0,53 %** | 0,95 % | 3,09 % |
| Peor pérdida en muestra | 0,06 % | 0,32 % | **0,32 %** | 0,32 % | 0,73 % |

Se recomienda 100: cumple el 1 % con la mitad de margen. Con 120 se llega al borde, y entre 120 y 150 hay un precipicio (el 2 ago en JPEG pasa de 0,95 % a 3,09 %). Si R24 ve pérdidas en escenas nuevas, 85 es la alternativa prudente.

**La excepción del fuego.** Con `trozo_sin_carbon`, el JPEG del 2 y el 8 ago apenas cambia: se quitan 0–7 de 350–460 ha.

- El JPEG fabrica fuego esos días (126 y 33 px, cuando PNG da 0), y ese fuego cae encima del FP.
- El 8 ago, 330 de las 353 ha de FP están en trozos que tocan fuego. El mayor, de 326 ha, tiene el cuantil 0,9 del BAI en 71: sin carbón.
- Es el mismo patrón que R05 §7 vio en Las Navas, una cicatriz anclada por falso fuego.

Se probaron tres variantes de la excepción, con las mismas mediciones. «Madrid jul» es la escena de julio con el punto caliente (§3): 3.015 ha sin regla.

| Variante | FP quitado fuera de muestra | Peor pérdida fuera | Peor pérdida en muestra | 24 jul a 60 m | 26 jul `cb` s/e | Madrid jul (png 20 m) |
| --- | --- | --- | --- | --- | --- | --- |
| `trozo_sin_carbon`: cualquier fuego salva su trozo | 4.386 ha | 0,53 % | 0,32 % | 0,04 % | 0,04 % | — |
| `trozo_sin_carbon_sin_excepcion`: no hay excepción | 6.110 ha | 0,53 % | 0,32 % | 0,25 % | 0,26 % | 484 ha |
| `trozo_sin_carbon_semilla`: una semilla física salva su trozo | 6.106 ha | 0,53 % | 0,32 % | 0,06 % | 0,16 % | 1.234 ha |
| **`trozo_sin_carbon_semilla_cerca`**: una semilla salva 500 m a su alrededor | **6.106 ha** | **0,53 %** | **0,32 %** | 0,06 % | 0,17 % | **569 ha** |

- La excepción se acotó dos veces, y por la misma causa: un fuego encima de un trozo sin carbón no prueba que el trozo entero haya ardido. Primero, el fuego falso del JPEG salvaba 326 ha el 8 ago. Después, un punto caliente real en Madrid salvaba un trozo urbano de 750 ha.
- El diseño final lo dice así: la semilla prueba fuego solo cerca de ella. Las cifras del incendio son las de la semilla sin radio (diferencias ≤ 0,012 puntos, solo el 26 jul), y Madrid en julio queda como sin excepción.
- Es la recomendada.

**En las trampas** (ha de área quemada, suma de los 15 sitios):

| Regla | png s/e | png | cb s/e | cb | cb-jpg s/e | cb-jpg | cb-60m | bandas |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| (sin regla) | 8.137 | 9.991 | 8.949 | 10.484 | 7.100 | 7.986 | 6.580 | 10.500 |
| `trozo_sin_carbon` | 2.986 (−63 %) | 3.503 (−65 %) | 3.022 (−66 %) | 3.574 (−66 %) | 2.260 (−68 %) | 2.726 (−66 %) | 1.683 (−74 %) | 3.535 (−66 %) |
| `trozo_sin_carbon_semilla_cerca` | 2.986 (−63 %) | 3.503 (−65 %) | 3.022 (−66 %) | 3.574 (−66 %) | 2.095 (−70 %) | 2.539 (−68 %) | 1.683 (−74 %) | 3.535 (−66 %) |

**Fuera de muestra para las trampas: julio.** El umbral se fijó mirando las escenas de agosto, así que se bajó una segunda escena por sitio, del 3 al 29 jul de 2026 ([eleccion-julio.json](../prototipos/r22-trampas/eleccion-julio.json); ninguna con incendio en EFFIS). Ha de área quemada, suma de los 15 sitios:

| Regla | png s/e | png | cb s/e | cb | cb-jpg s/e | cb-jpg | cb-60m | cb-60m-jpg | bandas |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| (sin regla) | 5.845 | 7.243 | 7.231 | 8.960 | 5.707 | 6.725 | 5.792 | 3.755 | 8.656 |
| `trozo_sin_carbon_semilla_cerca` | 1.690 (−71 %) | 2.149 (−70 %) | 1.780 (−75 %) | 2.338 (−74 %) | 1.424 (−75 %) | 1.439 (−79 %) | 1.299 (−78 %) | 1.061 (−72 %) | 2.214 (−74 %) |

- En julio, Madrid marca 3.015 ha y Sanlúcar 1.297. Riotinto (536 → 353 ha) y Guadix (423 → 359) vuelven a ser lo que queda.
- La batería de julio está en [bateria.julio.csv](../prototipos/r22-trampas/bateria.julio.csv) y [bateria.julio.trozo_sin_carbon_semilla_cerca.csv](../prototipos/r22-trampas/bateria.julio.trozo_sin_carbon_semilla_cerca.csv).

Por sitio, en agosto, con `png-lineal` a 20 m (antes → después, en ha; igual con todas las variantes, porque en PNG ninguna trampa de agosto tiene fuego):

- Bajan a casi nada: Usagre 121 → 0, nubes 154 → 3, Buendía 41 → 3, Almería 203 → 8, Torrevieja 117 → 26 y Cádiz 74 → 30.
- Bajan mucho, pero queda algo: Madrid 1.997 → 234, Sines 1.652 → 192, Tarragona 905 → 379 y Sanlúcar 2.290 → 768.
- Apenas bajan: Riotinto 1.260 → 869, Escombreras 301 → 205, Huelva 324 → 290, Guadix 331 → 284 y Pirineo 221 → 212.

Antes y después, en la escena entera:

- Madrid: antes y después.
- Sanlúcar: antes y después.
- Riotinto: antes y después.

**En el incendio**, con `trozo_sin_carbon_semilla_cerca`. La referencia es EMS en Sierra Oeste y EFFIS en Tres Cantos (§1). El fuego activo se da en px del caso.

| Fecha | `png` 20 m: fuego px / quemado ha | FP lejos de EMS → quitado (ha) | Referencia perdida | `cb-jpg` s/e: fuego px | FP → quitado (ha) | Referencia perdida |
| --- | --- | --- | --- | --- | --- | --- |
| 16 jul (en muestra) | 221 / 478 | 71 → 47 | 0,4 ha (0,26 %) | 618 | 645 → 610 | 0,1 ha (0,09 %) |
| 24 jul (en muestra) | 3.886 / 14.439 | 136 → 1 | 4,5 ha (0,03 %) | 16.630 | 83 → 0 | 8,7 ha (0,07 %) |
| 26 jul (en muestra) | 922 / 35.127 | 46 → 0 | 2,1 ha (0,01 %) | 4.758 | 371 → 256 | 43,5 ha (0,15 %) |
| 29 jul (fuera) | 4 / 44.094 | 15 → 0 | 0 | 40 | 71 → 42 | 2,0 ha (0,01 %) |
| 2 ago (fuera) | 0 / 22.180 | 198 → 174 | 35,6 ha (0,18 %) | 126 | 447 → 436 | 90,9 ha (0,53 %) |
| 8 ago (fuera) | 0 / 46.252 | 804 → 739 | 49,0 ha (0,12 %) | 33 | 362 → 318 | 48,7 ha (0,14 %) |
| Tres Cantos 13 ago (fuera) | 0 / 2.175 | 246 → 216 | 0 | 12 | 52 → 47 | 0 |
| Tres Cantos 15 ago (fuera) | 0 / 2.029 | 121 → 73 | 0,2 ha (0,01 %) | 20 | 9 → 0 | 0,4 ha (0,02 %) |

Totales, en los 4 formatos y las 2 escalas:

- **Fuera de muestra** se quitan **6.106 de 7.069 ha** de FP (86 %) y se pierden 1.130 de 808.663 ha de quemado de referencia (0,14 %). El peor caso es el 2 ago en JPEG sin escala: **0,53 %** (91 ha).
- **En muestra** se quitan 2.090 de 3.820 ha de FP (55 %). El peor caso es el 16 jul en `cb-por-defecto` sin escala, 0,32 %.
- Las tablas completas están en [sierra.trozo_sin_carbon_semilla_cerca.csv](../prototipos/r22-trampas/sierra.trozo_sin_carbon_semilla_cerca.csv), [sierra.trozo_sin_carbon_sin_excepcion+trozo_sin_carbon_semilla.csv](../prototipos/r22-trampas/sierra.trozo_sin_carbon_sin_excepcion+trozo_sin_carbon_semilla.csv), [sierra.6reglas.csv](../prototipos/r22-trampas/sierra.6reglas.csv) y [sierra.trozo_sin_carbon_85+trozo_sin_carbon_120+identidad.csv](../prototipos/r22-trampas/sierra.trozo_sin_carbon_85+trozo_sin_carbon_120+identidad.csv). La línea base sin regla es `identidad`.

**JPEG a 60 m** (`cb-por-defecto-60m-jpg`, la descarga básica real de Copernicus Browser), medido aparte en [sierra.trozo_sin_carbon_semilla_cerca.cb-por-defecto-60m-jpg.csv](../prototipos/r22-trampas/sierra.trozo_sin_carbon_semilla_cerca.cb-por-defecto-60m-jpg.csv) (la línea base, en [sierra.trozo_sin_carbon_semilla+identidad.cb-por-defecto-60m-jpg.csv](../prototipos/r22-trampas/sierra.trozo_sin_carbon_semilla+identidad.cb-por-defecto-60m-jpg.csv)):

- En el incendio, el peor caso fuera de muestra es el 2 ago: 0,44 % (73 ha). Fuera de muestra se quitan 272 de 316 ha de FP. El 16 jul quita 291 de 403 ha, sin perder nada de El Barraco.
- En las trampas, sin fuego en ningún sitio, pasa de 4.779 a 1.213 ha (−75 %).

**Bandas en bruto** (cadena E3, escenarios 2 y 3), en [sierra.trozo_sin_carbon_semilla_cerca+identidad.bandas.csv](../prototipos/r22-trampas/sierra.trozo_sin_carbon_semilla_cerca+identidad.bandas.csv):

- En el incendio, el peor caso fuera de muestra es el 2 ago: 0,18 % (36 ha). En muestra, el 16 jul: 0,28 %.
- Fuera de muestra se quitan 1.256 de 1.441 ha de FP. En los días con fuego (24 y 26 jul), solo 2–3 ha.
- En las trampas: 10.500 → 3.535 ha (−66 %) en agosto y 8.656 → 2.214 (−74 %) en julio.

Dos efectos que no se ven en la tabla:

- **El 26 jul con JPEG**, de las 256 ha de FP quitadas, **253 son la cicatriz de Las Navas 2025** (40,568 N, 4,343 O), la que R05 §7 dejaba sin resolver (394,8 ha con `jpg90`).
- **El 16 jul** también quita 46–58 ha de la zona gris con `png-lineal` y `cb-por-defecto`, y 248 ha con su JPEG sin escala. Son las cicatrices viejas de Las Navas, Navaluenga y Navalacruz, que R05 cuenta como FP («cicatriz en EFFIS»).

**Reglas probadas y descartadas** (mismas mediciones, en [sierra.6reglas.csv](../prototipos/r22-trampas/sierra.6reglas.csv)):

| Regla | Qué hace | Trampas quitado (png 20 m) | Peor pérdida fuera de muestra | Veredicto |
| --- | --- | --- | --- | --- |
| `trozo_sin_nucleo` | Quita los trozos con menos del 10 % de píxeles probables (NBR < −0,25): la histéresis de R05, pero por fracción del trozo | 87 % | 4,96 % (8 ago, JPEG s/e) | Descartar: borra quemado de baja severidad, como ya vio R05 |
| `sin_fuego_sin_nucleo` | La anterior, solo si la escena no tiene fuego | 87 % (igual: en PNG ninguna trampa tiene fuego) | 4,15 % | Descartar |
| `sin_fuego_sin_carbon` | `trozo_sin_carbon`, solo si la escena no tiene fuego | 65 % (igual) | 0,42 % | Descartar: una sola antorcha o un píxel de JPEG la apagan, y no gana nada |
| `trozo_sin_carbon_150` | BAI mínimo 150 | 85 % | 3,09 % | Descartar: pasa el precipicio |
| `trozo_sin_carbon_70` / `_85` / `_120` | Otros umbrales | 45 / 52 / 80 % | 0,14 / 0,27 / 0,95 % | Alternativas (tabla del umbral) |
| Contraste del fuego (§3) | Quita fuego sin contraste con su anillo | 0 px de trampas con 0,15 | — | Descartar: no separa |

**Cómo entraría en F1: después del cierre, no antes.** Se midió también la regla dentro del detector, junto a `componente_sin_carbon` y antes de la cercanía y del cierre de 40 m ([integrada.py](../prototipos/r22-trampas/integrada.py)). Para medirla, sustituye `burned_area._without_char` mientras corre; sin el paso añadido reproduce la línea base píxel a píxel. Los resultados están en [sierra.regla_integrada.csv](../prototipos/r22-trampas/sierra.regla_integrada.csv).

| Dónde va el paso | Trampas quitado (png 20 m) | Peor pérdida fuera de muestra | Peor pérdida en muestra |
| --- | --- | --- | --- |
| Antes del cierre, junto a `componente_sin_carbon` | 71 % | **3,24 %** (2 ago, `cb` 20 m, 653 ha); 8 ago 1,44 %; a 60 m, 2,63 % | 1,08 % (16 jul, `cb` 20 m) |
| **Después del cierre**, sobre la máscara final (el prototipo) | 65 % | **0,53 %** | 0,32 % |

- **Por qué.** Antes del cierre, la cicatriz está partida en muchos trozos. Los de baja severidad, sin carbón, se quitan aunque sean parte del incendio. El cierre de 40 m los une al trozo grande, y entonces la décima parte con carbón del trozo los salva.
- **Por eso el paso va al final de `BurnedArea.detect`**: los trozos de `closed` en 8-vecindad, su BAI, y la semilla de fuego.
  - La semilla es la máscara de nivel alto del fuego activo (`LEVEL_CODES["high"]`): `physical_seed`, que hoy no sale del detector de fuego, pero sí su nivel.
  - Lo que añade el cierre (`gap_filled`) va con su trozo.
- **Coste.** Etiquetar `closed` y calcular el cuantil por trozo costó 0,39 s en la escena de 10 Mpx del 24 jul (prototipo en numpy, sin optimizar).

## 5. Lo que queda sin resolver

| Problema | Medida y recomendación |
| --- | --- |
| **Minas y tierras rojas oscuras** | Riotinto deja 869 ha, Alquife 284 y Sanlúcar 768 tras la regla. Son oscuras en rojo y NIR, como el carbón, y con 5 bandas no se separan: la rojez nd(B04,B02) de las cicatrices de Tres Cantos (0,32) es como la de la mina. Con previa (escenario 2), el dNBR de R05 las quitaría: en Sanlúcar el NBR era −0,09/−0,20 el 8 y el 18 ago, igual que el 28. |
| **Roca oscura de alta montaña** | El Pirineo deja 212 de 221 ha. Sin MDT ni previa, no hay una regla barata. Las sombras topográficas no aparecen a finales de agosto; con el sol bajo de octubre podrían salir, y no se probó. |
| **Polo industrial de Huelva** | 290 ha de suelo industrial oscuro, con el cuantil 0,9 del BAI en 1.023. Igual que las minas. |
| **Quemas leves de pasto** | Las dos cicatrices de 2026 de EFFIS en Huelva (7 y 16 ha) no se marcan, con NBR −0,04/−0,06. Es omisión del detector, no de esta regla. |
| **Mina roja** | Fuego en alto en Alquife: 11–21 px con JPEG y 2 px con PNG (julio). Solo la E3 lo quita. No hay regla para E1: se apunta como caso conocido, junto a R05 §7 («fuego inventado por JPEG»). |
| **Antorchas y puntos calientes** | Son fuego de verdad: Escombreras en las dos fechas y, sin confirmar, el centro de Madrid el 29 jul. La aplicación las enseña como fuego activo, sin área quemada alrededor. Cómo presentarlas es una pregunta de producto. |
| **Una escena sin incendio** | Incluso con la regla, Madrid deja 234 ha de «área quemada» y la aplicación dibuja un «incendio principal». Qué debe decir la aplicación cuando no hay fuego es una pregunta de producto: va en `## Comments`. |

## 6. Cómo repetirlo (para R24)

Desde la raíz del repo, salvo lo que dice «desde backend/»:

```bash
# 1. Escenas y casos de los sitios trampa (~6 min cada conjunto), los incendios de EFFIS y el calor real
research/prototipos/r22-trampas/descargar.sh
research/prototipos/r22-trampas/descargar.sh julio
python3 research/prototipos/r22-trampas/effis.py
(cd backend && uv run python ../research/prototipos/r22-trampas/calor.py)
# 2. Casos de Sierra Oeste a 60 m y fuera de muestra (~8 min)
research/prototipos/r22-trampas/casos_sierra.sh
# 3. La batería de trampas, sin regla y con una regla enchufable (~50 s cada una; desde backend/)
uv run python ../research/prototipos/r22-trampas/bateria.py
uv run python ../research/prototipos/r22-trampas/bateria.py --regla reglas:trozo_sin_carbon_semilla_cerca
uv run python ../research/prototipos/r22-trampas/bateria.py --conjunto julio --regla reglas:trozo_sin_carbon_semilla_cerca  # tras descargar.sh julio
# 4. La misma regla en el incendio (~25 min para 3 reglas; desde backend/)
uv run python ../research/prototipos/r22-trampas/medir_sierra.py reglas:trozo_sin_carbon_semilla_cerca,identidad
# 5. Pruebas de las reglas y tablas (desde la raíz)
(cd backend && uv run pytest ../research/prototipos/r22-trampas/test_reglas.py -q)
python3 research/prototipos/r22-trampas/tablas.py trozo_sin_carbon_semilla_cerca "sierra.trozo_sin_carbon_semilla_cerca+identidad.json"
```

- **Una regla nueva** es una función de un módulo de `research/prototipos/r22-trampas/` con la firma `regla(bandas, valido, escala_m, fuego, quemado) -> (fuego, quemado)`. Se le pasa a `--regla modulo:funcion`. Para las de otro prototipo, basta un módulo que las importe. Una regla con el atributo `necesita_escena = True` recibe en cambio `(escena, detecciones)`, como `integrada.regla_integrada`, que vuelve a pasar el detector con un paso añadido.
- **Las miniaturas** se rehacen con [catalogo.sh](../prototipos/r22-trampas/catalogo.sh), desde `backend/`.

## 7. Límites

- **Dos escenas por sitio** (julio y agosto), en un solo verano. No hay antorchas encendidas salvo en Escombreras, ni brillo del sol en el agua, ni sombras largas: para eso harían falta otras estaciones.
- **La verdad de las trampas es «no ardió»**, comprobada con EFFIS. EFFIS no cartografía quemas agrícolas pequeñas. En Sanlúcar se comprobó con dos fechas anteriores; en los demás sitios, no.
- **Tarragona** usa la escena de S2A del 29 ago. Ese día pasaron S2A y S2B; elegir.py eligió la de S2B, pero descargar.sh baja las dos y genera los casos de la primera carpeta.
- **Los 60 m** son la versión del caso con medias de 3×3, como la descarga de Copernicus Browser, no una descarga real. El JPEG a 60 m (`cb-por-defecto-60m-jpg`) se midió con la regla recomendada y con la integrada; el catálogo de §2 no lo incluye (está en [bateria.csv](../prototipos/r22-trampas/bateria.csv)).
- **En Sierra Oeste, la referencia** es el quemado de EMS de cualquier fecha. Lo detectado antes de que EMS lo dibuje cuenta como acierto, y la pérdida se calcula sobre lo detectado. El trozo de quemado de EMS que el detector ya no veía no entra.
- **La regla no está integrada en el detector**, que es de F1: se midió como filtro sobre la máscara final, y su versión antes del cierre no cumple (§4). La versión integrada se midió con la excepción de la semilla sin radio.
- **El punto caliente de Madrid** (29 jul) no se pudo confirmar: no hay acceso a noticias de esa fecha.
- **El umbral de 100 y la excepción de la semilla** salen de mirar las trampas de agosto y del barrido en Sierra Oeste, incluidas las fechas de fuera de muestra. Julio solo es independiente en las trampas, y el radio de 500 m se eligió después de verlo. No es una validación independiente: eso es R24.
