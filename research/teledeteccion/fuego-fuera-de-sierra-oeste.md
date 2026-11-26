# El fuego activo fuera de Sierra Oeste (R28)

R16 midió que, con `png-lineal`, el fuego activo de F1 solo encuentra 9 de las 338 llamas de EMS de 7 incendios de fuera de Sierra Oeste. Esta investigación busca la causa y prueba un arreglo.

Términos que se usan aquí:

- **Llama de EMS**: un punto «Active Flames» (`observedEventP`) de la delineación de Copernicus EMS.
- **Fuego lejos de EMS**: el fuego a más de 100 m del quemado de EMS, como en la aceptación de F1.
- **Fuego inventado**: los píxeles de un trozo de fuego sin ningún píxel que emita en la reflectancia medida de la escena (ρ12 ≥ 1,4·ρ11, la prueba E3 de F1). Sirve de árbitro porque el escenario 1 no tiene B11.

## En corto

- **Falla el detector, no la referencia.** Las llamas de EMS salen de la misma imagen Sentinel-2 de la escena, y el 85 % emite a 2,2 µm en las bandas medidas. Lo que las pierde es el render lineal: recorta B12 a 0,4. La semilla lee ese 0,4 y exige entonces ρ8A ≤ 0,1, cuando la mediana de ρ8A en las llamas va de 0,15 a 0,23 (§2–§3).
- **Arreglo recomendado (`lin20h`).** Tiene dos piezas:
  1. En lineal, un B12 en 255 también siembra si ρ8A ≤ 0,20.
  2. Un trozo de fuego que solo existe por esa semilla se queda solo si el humo de F1 está a la distancia con la que el humo acepta su frente: 24 px de su malla de trabajo, unos 1,4 km a 20 m.
- **Lo que gana y lo que cuesta.**
  - Gana: fuera de Sierra Oeste encuentra 91 de 338 llamas sin escala y 94 con 20 m (hoy, 9). En Sierra Oeste, 17 de 31 (hoy, 10). Los controles y las trampas de R22 quedan como hoy: 0 px en los controles y 6 px en las trampas (hoy, 5).
  - Cuesta: en Sierra Oeste el área quemada cambia poco. El 24 jul `png-lineal` sin escala baja la IoU de 0,7547 a 0,7519, dentro de las reglas de regresión de F1, pero más cerca del umbral de aceptación de 0,75. Fuera de muestra no cambia nada (§5).
- **Sin la condición del humo no sirve.** La semilla sola inventa fuego:
  - unos 1.100–1.300 px en la termosolar de Guadix y decenas en Tarragona, Madrid y Sines (trampas de R22);
  - 233 px de pumita en el control de Tenerife;
  - 118 px en una cantera de Sierra Oeste el 26 jul.
  
  Ninguno de esos sitios emite (§4).
- **El formato sigue pesando más que el arreglo.** Con `cb-por-defecto`, el detector de hoy ya encuentra 129 de 338. El arreglo solo actúa cuando la SWIR llega en render lineal. La pregunta 2 de R16 (precalcular la demo con `cb-por-defecto`) sigue en pie.
- **Lo que no recupera nadie.** Unas 100 llamas de EMS no llegan a ρ12 = 0,4 en las bandas medidas: casi todo Castellón, la mitad de Tenerife y dos tercios de Huelva. No hay regla de 8 bits que las vea (§2).

## 1. La cifra de R16, desglosada

Se reprodujo con `medir_fuego.py`, que carga cada caso con `wildfire.inputs.load` y pasa el detector de F1, en la batería de R16. Da exactamente las cifras de R16: 9 de 338 en `png-lineal` y 129 en `cb-por-defecto`.

Cada celda dice: llamas de EMS halladas a 40 m / llamas · px de fuego lejos de EMS el día del incendio (px lejos en el control). Sin escala, el camino más probable del jueves:

| Incendio | `png-lineal` hoy | `png-lineal` R28 (`lin20h`) | `png-lineal` solo semilla (`lin20`) | `jpg` lineal hoy | `cb-por-defecto` hoy | `bandas` hoy |
| --- | --- | --- | --- | --- | --- | --- |
| Huelva 2026 | 0/18 · 0 (0) | 0/18 · 0 (0) | 4/18 · 2 (2) | 0/18 · 0 (0) | 2/18 · 0 (0) | 2/18 · 0 (0) |
| Aragón 2026 | 0/32 · 0 (0) | 3/32 · 0 (0) | 26/32 · 7 (13) | 0/32 · 0 (0) | 22/32 · 0 (0) | 20/32 · 0 (0) |
| Castellón 2026 | 0/11 · 0 (0) | 0/11 · 0 (0) | 0/11 · 0 (0) | 0/11 · 371 (0) | 0/11 · 0 (0) | 0/11 · 0 (0) |
| Trancoso 2025 | 0/16 · 30 (0) | 7/16 · 348 (0) | 12/16 · 360 (2) | 0/16 · 45 (64) | 5/16 · 436 (0) | 5/16 · 425 (0) |
| Varnavas 2024 | 6/168 · 0 (0) | 70/168 · 2 (0) | 102/168 · 2 (0) | 1/168 · 0 (0) | 60/168 · 6 (0) | 57/168 · 0 (0) |
| Evros 2023 | 3/25 · 2 (0) | 9/25 · 86 (0) | 20/25 · 92 (0) | 2/25 · 0 (0) | 24/25 · 462 (0) | 24/25 · 552 (0) |
| Tenerife 2023 | 0/68 · 0 (0) | 2/68 · 0 (0) | 6/68 · 118 (233) | 4/68 · 90 (0) | 16/68 · 3 (3) | 17/68 · 4 (0) |
| **Fuera de Sierra Oeste** | **9/338 · 32 (0)** | **91/338 · 436 (0)** | **170/338 · 581 (250)** | **7/338 · 506 (64)** | **129/338 · 907 (3)** | **125/338 · 981 (0)** |
| Sierra Oeste 24 jul | 8/9 · 0 (0) | 9/9 · 7 (0) | 9/9 · 11 (18) | 7/9 · 0 (0) | 9/9 · 5 (0) | 9/9 · 0 (0) |
| Sierra Oeste 26 jul | 2/22 · 0 (0) | 8/22 · 2 (0) | 13/22 · 118 (18) | 2/22 · 0 (0) | 18/22 · 1 (0) | 18/22 · 1 (0) |

Ferreruela no tiene llamas de EMS. El JPEG lineal de Castellón y de Tenerife se detecta como hcv, así que el arreglo no actúa en ellos. Con 20 m dada, `lin20h` encuentra 94 de 338; el resto de cifras está en `resultados/tablas.md`.

- **En los demás formatos falla lo mismo, en menor grado.** `cb-por-defecto` encuentra 129 de 338, las bandas en bruto 125 y `cb-por-defecto-60m` 50. El JPEG pierde casi todo: 42 en `cb-por-defecto-jpg` y 7 en `jpg`.
- **Lo lejos de EMS de Trancoso y Evros es fuego de verdad.** Los 360 px de Trancoso y 77 de los 92 de Evros están en trozos que emiten, con ρ12 de hasta 1,5: son frentes fuera del polígono de EMS. Ya lo sospechaba R16. En cambio, lo lejos de Tenerife y de Sierra Oeste no emite (§4).

## 2. La referencia: misma imagen, y casi siempre con firma

**Hora e imagen.** Todas las llamas de EMS de los 7 incendios llevan `dmg_src_id` de la imagen Sentinel-2 del día de la escena: la tabla `source` de cada producto, con la misma fecha y una hora entre 08:56 y 11:52 UTC. Son de la misma adquisición que la escena con la que se mide, no de otra hora ni de otro satélite. Son fotointerpretación, salvo Varnavas, que es «semi-automatic extraction».

**Firma.** Por cada llama, `firma.py` toma el píxel de más B12 a 40 m o menos en `bandas.tif` (la reflectancia L2A medida). Cuenta llamas, fuera de Sierra Oeste: 341 puntos, de los que 338 caen en el dominio de EMS.

| Incendio | Llamas | ρ12 ≥ 0,4 | 255 en `png-lineal` | Semilla con bandas medidas | Semilla en lineal | Emiten (ρ12 ≥ 1,4·ρ11) | Mediana de ρ8A (con ρ12 ≥ 0,4) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Huelva | 18 | 6 | 6 | 2 | 0 | 9 | 0,21 |
| Aragón | 32 | 31 | 31 | 20 | 0 | 31 | 0,21 |
| Castellón | 11 | 1 | 1 | 0 | 0 | 9 | 0,23 |
| Trancoso | 19 | 15 | 15 | 5 | 0 | 18 | 0,15 |
| Varnavas | 168 | 136 | 138 | 55 | 4 | 150 | 0,19 |
| Evros | 25 | 25 | 25 | 24 | 3 | 25 | 0,22 |
| Tenerife | 68 | 29 | 29 | 16 | 0 | 48 | 0,23 |
| **Fuera de Sierra Oeste** | **341** | **243** | **245** | **122** | **7** | **290** | |
| Sierra Oeste 24 jul | 11 | 11 | 11 | 11 | 8 | 11 | 0,19 |
| Sierra Oeste 26 jul | 22 | 22 | 22 | 18 | 2 | 21 | 0,21 |

- **La referencia es buena en general.** El 85 % de las llamas emite, y el 71 % llega a ρ12 ≥ 0,4.
- **Hay llamas sin firma.** Unas 100 no llegan a ρ12 = 0,4: la mayoría de Castellón, Huelva y Tenerife. En Tenerife, 25 tienen ρ12 < 0,25: sin señal SWIR en 40 m, probablemente bajo humo denso o mal situadas. Ningún detector de 8 bits las verá.
- **Sierra Oeste es el caso fácil.** Sus llamas son más intensas (mediana de ρ12 ≈ 1,5) y la semilla de lineal ve 8 de 11 el 24 jul. Por eso F1 no vio el problema.

## 3. Por qué falla: el recorte del render lineal

El render lineal de la SWIR (`png-lineal`, B12 × 2,5) da 255 a todo ρ12 ≥ 0,4. Su inversa devuelve 0,4 a todo 255. La regla de F1 tiene dos caminos:

- **Semilla física** (ρ12 ≥ 0,35 y ρ12 ≥ 4·ρ8A). Con ρ12 leído como 0,4, el cociente exige ρ8A ≤ 0,1. Las llamas tienen ρ8A de 0,15 a 0,23: el cociente real es 3–8, pero el leído es 1,7–2,7.
- **Semilla del 255** (`semilla_255_b8a`, ρ8A ≤ 0,30). Está apagada a propósito en lineal, porque allí el 255 solo dice ρ12 ≥ 0,4, y eso lo alcanzan también suelos y tejados (R05).

Así, 245 de las 341 llamas están en 255 en `png-lineal`, y solo 7 siembran. Con `cb-por-defecto` (hcv) el 255 dice ρ12 ≥ 0,79 y la semilla del 255 funciona: 129 llamas. Es la hipótesis de R16, ahora aislada.

## 4. Arreglos probados

Se midieron con el detector de F1 real, cambiando solo su semilla durante la llamada (`medir_fuego.py`). Se probaron en la batería de R16, en Sierra Oeste y en las 15 trampas de R22, en julio y en agosto (`resultados/tablas.md`).

**4.1 La semilla del 255 en lineal, sola (`lin15`, `lin20`, `lin25`: tope de ρ8A).** Recupera llamas, pero inventa fuego en todas partes.

| Tope de ρ8A | Llamas fuera de Sierra Oeste | Controles de R16 + Sierra Oeste (px lejos) | Trampas de R22 (px) |
| --- | --- | --- | --- |
| hoy | 9/338 | 0 | 5 |
| 0,15 | 86/338 | 43 | 771 |
| 0,20 | 170/338 | 268 | 2.548 |
| 0,25 | 210/338 | 678 | 3.627 |

Lo inventado tiene una firma común: ρ12 ≈ ρ11 ≈ 0,40–0,45, ρ8A ≈ 0,15–0,19 y ρ04 ≈ 0,10–0,15. No emite. Son superficies que llegan al tope del lineal con poco infrarrojo cercano:

- la termosolar de Guadix, unos 1.100–1.300 px;
- naves y polígonos de Tarragona, Madrid, Sines y Torrevieja;
- la pumita del sur de Tenerife;
- una cantera al norte de Sierra Oeste (40,54 N, 4,34 O).

Con 5 bandas de 8 bits no se separan de una llama de ρ12 = 0,45:

- en B04/B8A se solapan (las llamas tienen una mediana de 0,74; esas superficies, 0,6–0,8);
- en el contraste con el anillo de alrededor también (`contraste.py`). La mediana de B12 del anillo es 0,25 en las llamas y 0,28 en lo falso.

**4.2 La semilla brillante en cualquier render (`u20`: ρ12 ≥ 0,40 y ρ8A ≤ 0,20).** En hcv y en las bandas sube las llamas de `cb-por-defecto` de 129 a 198. Pero la termosolar de Guadix sale igual, y en `cb-por-defecto` tiene humo propio para el detector de humo: con la condición del humo deja 797 px en julio. **Se descarta.**

**4.3 La condición del humo.** Una llama echa humo; una termosolar, una nave o la pumita, no. F1 ya detecta el humo (`smoke`) con su propio frente (el de R06), sin leer el fuego activo, y solo lo acepta si es una pluma de al menos 1.000 px de trabajo con frente cerca. Barrido del radio con `radio.py`: los trozos nuevos necesitan humo a R km o menos, con tope 0,20, sin escala.

| R | Llamas fuera de Sierra Oeste | Llamas en Sierra Oeste | Controles (px lejos) | Trampas (px) | Inventado en R16 / Sierra Oeste (px) |
| --- | --- | --- | --- | --- | --- |
| hoy | 9/338 | 10/31 | 0 | 5 | 0 / 13 |
| 1,5 km | 100/338 | 17/31 | 0 | 6 | 31 / 44 |
| 3 km | 125/338 | 20/31 | 0 | 12 | 111 / 47 |
| 5 km | 142/338 | 21/31 | 0 | 14 | 142 / 57 |
| 8 km | 151/338 | 22/31 | 0 | 14 | 150 / 59 |
| toda la escena | 166/338 | 22/31 | 0 | 14 | 160 / 179 |

- **Hasta 1,5 km** no se inventa casi nada. Lo inventado (31 + 44 px) son trozos junto a un incendio; pueden ser llamas débiles que no pasan la prueba de la B11.
- **Desde 3 km** entra la pumita de Tenerife, que está a 2–5 km de la pluma: entre 87 y 118 px.
- **Con toda la escena** entra además la cantera de Sierra Oeste el 26 jul: 118 px.
- **Aragón se pierde por el radio.** Allí la pluma detectada queda a 8–13 km de las llamas (la mediana de la distancia es de 421 px), así que solo se recupera con un radio grande.
- **Con tope 0,25** se ganan llamas (130 de 338 a 1,5 km), pero se inventa 4 veces más: 163 + 131 px (`resultados/radio_0.25.json`).

**Decidido (dime si lo cambio):**

- tope 0,20;
- el radio, como el humo de F1 asocia su frente: `ASSOCIATION_PX` = 24 px de su malla de trabajo. Con 20 m dada son 72 px (1,44 km). Sin escala, el paso de la malla sale del tamaño de la imagen: 24–72 px según la escena. Es la variante `lin20h`.

No inventa en las trampas y no necesita un número nuevo. El precio es Aragón.

## 5. Lo que mueve en el resto del análisis

El área quemada de F1 usa el fuego activo de ancla (la cercanía al incendio principal y «sin carbón»). Se midió con la cadena entera en `medir_cadena.py` y en `medir_fuera.py`:

- **Sierra Oeste, en muestra** (`png-lineal`):

  | Día | Escala | IoU (hoy → R28) | Error de área (hoy → R28) |
  | --- | --- | --- | --- |
  | 24 jul | sin escala | 0,7547 → 0,7519 | −1,73 → −1,26 % |
  | 24 jul | 20 m | 0,7724 → 0,7688 | 5,29 → 5,87 % |
  | 26 jul | sin escala | 0,8078 → 0,8072 | — |
  | 26 jul | 20 m | 0,8030 → 0,8019 | — |

  Todo cumple las reglas de regresión de F1 (la IoU baja como mucho 0,01 y el error de área empeora como mucho 1 punto). Habrá que rehacer la línea base `f1.json`. El 0,7519 queda a 0,002 del umbral de aceptación de 0,75.
- **Sierra Oeste, fuera de muestra** (29 jul y 2 y 8 ago) **y Tres Cantos** (13 ago 2025). No cambia ni un píxel de fuego ni de área quemada: 0,00 % de quemado de EMS perdido. Esos días no hay semillas nuevas cerca de humo.
- **Controles de R16 y de Sierra Oeste, y trampas de R22.** El área quemada es la misma, hectárea a hectárea.
- **Fuera de Sierra Oeste, el día del incendio.**
  - Mejora: Trancoso (IoU de 0,314 a 0,333), Tenerife (de 0,039 a 0,058) y Aragón (de 0,8128 a 0,8134 sin escala y de 0,8089 a 0,8123 con 20 m). En Aragón, `lin20h` deja nuevas anclas de fuego aunque apenas recupere llamas.
  - El resto no cambia más de 0,001.
- **Exportaciones reales de Copernicus Browser** (`analitica-png`, `basica-png`, `basica-jpg`, en la aceptación de F1). Son hcv, así que no cambian.
- **`png-lineal` a 60 m.** Este caso no estaba en ninguna batería. `lineal60.py` lo genera con medias de bloques de 3×3, como `cb-por-defecto-60m`.
  - Hoy encuentra 14 de 338 llamas, y `lin20h`, 35 de las 270 de los incendios donde la SWIR se detecta como lineal. En Sierra Oeste, de 7 a 12 de 33.
  - No hay fuego nuevo lejos de EMS en los controles ni en las trampas.
  - El 16 jul salen 65 px más, pero todos junto a EMS: es El Barraco, que ardía (R05).
  - Aparte: en Tenerife y en 3 trampas (Escombreras, Riotinto y la termosolar de Guadix), el lineal a 60 m se detecta como hcv. Entonces el 255 de hcv siembra, y salen 12, 38 y 151 px de fuego inventado ya con el detector de hoy. Es un fallo de la detección del render, no de este arreglo.
- **Tiempo.** El fuego con la condición del humo tarda como mucho 0,51 s en la escena de Sierra Oeste de 10 Mpx. Eso incluye el humo y una segunda pasada del detector. Integrado, con el humo ya calculado, es menos: el `ndi.label` de los trozos y un `maximum_filter`.

## 6. Recomendación para F1

1. **Un cambio en F1** (toca backend/src/wildfire/core/detectors/active_fire.py`, `__init__.py` del registro y la línea base `f1.json`):
   - en `_fire`, con la SWIR en lineal, la semilla del 255 con ρ8A ≤ 0,20 (`fuego.semilla_255`);
   - los trozos que solo existen por ella se quitan si no hay humo de F1 a `ASSOCIATION_PX` px de su malla (`fuego.con_humo`).

   Para eso el humo tiene que ir antes que el fuego en el registro. El humo no lee el fuego activo, así que se puede reordenar; hay que comprobar que nada dependa del orden de las capas.
2. **El nivel no cambia.** Esos píxeles salen como hoy:
   - la semilla, «bajo» (`clipped`);
   - su crecimiento, «medio» (`growth_only`).

   Es lo que dice R11 del 255 sin firma física.
3. **Las pruebas.** Las de `test_fuego.py` y un caso de aceptación lento con un incendio de fuera de Sierra Oeste en `png-lineal`, por ejemplo Varnavas (de 6 a 70 de 168), como informe sin umbral. Encaja con la pregunta 3 de R16.
4. **El formato manda más.** Si el jueves elegimos el formato, `cb-por-defecto` ve más que cualquier arreglo de lineal: 129 llamas frente a 91. El arreglo sirve para cuando Indra entregue la SWIR en render lineal.

## 7. Límites

- **El árbitro del fuego inventado es la B11 medida**, no una verdad de campo. Unas 50 llamas de EMS tampoco pasan esa prueba. Sin clave de FIRMS no se pudo contrastar el fuego lejos de EMS de Trancoso y Evros; solo que emite.
- **La condición del humo depende del detector de humo de F1.** Si este falla (Aragón: pluma lejos; Huelva: sin humo detectado), el arreglo no recupera nada. Si ve humo donde no lo hay, deja pasar trozos: Riotinto en agosto, 8 px con radio de 5 km o más.
- **El radio sin escala no son metros.** Va con la malla del humo, de 24 a 72 px según el tamaño de la imagen. Con 20 m dada, Tenerife deja 41 px de pumita a menos de 1,44 km de su pluma; sin escala, 0.
- **Muestra.** Un día por incendio, 7 incendios con llamas y 15 sitios trampa en dos fechas. El tope y el radio se eligieron mirando todos ellos: no hay muestra independiente. Varnavas pesa la mitad de las llamas.
- **No se probó:**
  - el JPEG lineal a fondo: inventa ya hoy, y en Castellón y Tenerife se detecta como hcv;
  - el arreglo integrado en `active_fire.py`: se midió como cambio en memoria del detector, más un filtro de trozos.

## 8. Cómo reproducirlo

Todo va desde `backend/`. Los datos de R16 (`data/external/r16-generalizacion/`) y de R22 (`data/external/r22-trampas/`) se leen tal cual. Los casos de Sierra Oeste fuera de muestra son los de R23 (`data/external/r23-casos/`). Las salidas grandes van a `data/external/r28-fuego/`.

```bash
uv run python ../research/prototipos/r28-fuego/firma.py           # firma de las llamas (firma.csv)
uv run python ../research/prototipos/r28-fuego/separa.py          # tope de B8A en las bandas (resultados/separa.json)
uv run python ../research/prototipos/r28-fuego/medir_fuego.py     # base y lin15/20/25 en R16 y R22
uv run python ../research/prototipos/r28-fuego/medir_fuego.py --variantes lin20h,lin25h,u20h,u25h \
    -o ../data/external/r28-fuego/medir_humo_r16.json --grupos r16   # y con --grupos r22
uv run python ../research/prototipos/r28-fuego/radio.py 0.20      # barrido del radio del humo
uv run python ../research/prototipos/r28-fuego/medir_cadena.py    # área quemada con la cadena entera
uv run python ../research/prototipos/r28-fuego/medir_fuera.py     # Sierra Oeste fuera de muestra y Tres Cantos
uv run python ../research/prototipos/r28-fuego/lineal60.py        # png-lineal a 60 m (genera los casos)
uv run python ../research/prototipos/r28-fuego/trozos.py <caso> lin20 [incendio]   # firma de lo lejos de EMS
python3 ../research/prototipos/r28-fuego/tablas.py > ../research/prototipos/r28-fuego/resultados/tablas.md
uv run pytest ../research/prototipos/r28-fuego/test_fuego.py
```
