# Incendios de la Comunidad de Madrid y su borde, fuera de muestra (R25)

R25. Investigación de la noche del 14 al 15 oct 2026, sin nadie delante. [Prototipos y resultados](../prototipos/r25-madrid/).

## En corto

- **La muestra.** 8 incendios de 2019–2026 en Madrid, Toledo, Segovia y Guadalajara, ninguno usado para ajustar nada: 9 escenas con incendio o cicatriz reciente y 8 controles de antes. Aparte van 2 escenas del día siguiente al inicio, 2 controles del mismo día del inicio y 1 escena con nubes. En total, 22 escenas y 176 filas: 4 formatos × sin escala y con escala. Referencia: el perímetro de EFFIS y, en 3 escenas, la delineación de EMS de la misma adquisición (§1–§2).
- **La CLI es el núcleo.** En las 176 filas, los contornos de la CLI dan exactamente la máscara del núcleo: 0 píxeles distintos en fuego activo, área quemada y humo. La CLI tarda como mucho 2,5 s (§2).
- **El área quemada aguanta en la sierra y falla junto a pueblos y secano.** Con `png-lineal` a 20 m, IoU mediana 0,815, CE 10,5 % y OE 8,0 %. Zarzalejo 0,870, Vegas de Matute 0,861 y Brieva 0,905; Loeches 0,595 (CE 39 %) y Toledo 0,460 (CE 51 %) (§3).
- **Lo que sobra es otro que en Sierra Oeste.** A más de 40 m del borde sobran 2.552 ha en las escenas con incendio y 3.494 ha en los controles. Por tipo: pasto agostado 37 %, rastrojo de cereal 33 %, cascos urbanos con teja 20 % y orillas de embalse 4 %. Sin Toledo, el urbano es el primero, con el 39 % (§4).
- **Son trozos grandes y «posibles».** Por número, el 80–97 % de los trozos mide menos de 1 ha, como en Sierra Oeste. Por superficie, el 60–82 % está en trozos de 5 ha o más: pueblos enteros, laderas de pasto y parcelas segadas. Solo el 1–3 % es «probable» (§4).
- **Su firma: claro y con un NBR justo en el umbral.** Lo que sobra es el doble de claro que el quemado (brillo visible 0,11–0,16 frente a 0,066) y su NBR se queda en −0,11, frente a −0,28. La orilla es la excepción: oscura y la más parecida al quemado (§4.6).
- **Una regla candidata aguanta fuera de muestra.** `trozos_claros` quita los trozos claros: brillo visible mediano > 0,11 y NBR mediano > −0,2, sin fuego activo encima. En Madrid, su muestra de ajuste, quita el 69 % de lo que sobra con PNG lineal a 20 m (el 76 % en los controles) y pierde el 0,39 % del quemado acertado. En Sierra Oeste y Tres Cantos, donde no se ajustó, cumple el criterio del 1 % en las 56 filas: fuera de muestra pierde como mucho el 0,04 %. No quita los pueblos pegados al incendio ni lo que está bajo el humo, y con JPEG apenas actúa (§4.8).
- **Sin fuego activo, solo limpia la cercanía.** El filtro del carbón solo actúa si hay fuego activo. Con `png-lineal` solo hay fuego en una de las 22 escenas (Brieva el 21 jul, 8 px); con CB por defecto, además, en La Mierla (§4.7).
- **Sin escala se limpia más.** Con la escala supuesta de 60 m sobre imágenes de 20 m, lo que sobra baja un 65 % (de 2.552 a 881 ha), pero la OE sube 3 puntos (de 8,0 a 11,0 %) (§3).
- **Fuego activo: ningún fuego falso en PNG, pero un incendio intenso no se ve en render lineal.** En La Mierla el 21 jul, `png-lineal` no ve ninguna de las 82 llamas activas de EMS; `cb-por-defecto` ve 37. Confirma fuera de muestra lo que ya se había anotado en Sierra Oeste el 26 jul (2 de 22 en lineal). Dejar que el 255 siembre en lineal no lo arregla gratis (§5).
- **EFFIS es más grueso que EMS.** En Brieva, EFFIS tiene un 13 % más de área que EMS de la misma imagen (IoU 0,870); en La Mierla, un 18,5 % más, pero allí el incendio seguía creciendo (§6).
- **Para R27**: `bateria.py --regla ruta.py:funcion` pasa una regla por las 176 filas en unos 100 s y `resumen.py` aplica el criterio del 1 % (§8).

## 1. La muestra

Los incendios salen de la API REST de EFFIS (`burntareas/current`), filtrando las cinco provincias, 2016–2026 y más de 250 ha. Su WFS daba 503. Se eligieron por paisaje: urbano, secano, Guadarrama, ríos y embalses y un gran incendio de sierra. Quedan fuera Sierra Oeste 2026 (Navas del Rey, Navaluenga y El Barraco) y Tres Cantos 2025. Sus datos están en [incendios.json](../prototipos/r25-madrid/incendios.json).

| Incendio | Provincia | Inicio (EFFIS) | EFFIS ha | Paisaje | Escena | Control | Referencia |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Valmojado 2025 | Toledo | 17 jul 2025 | 3.247 | Secano y urbanizaciones (54 % agrícola) | 21 jul S2B | 16 jul S2C | EFFIS |
| Loeches 2024 | Madrid | 31 jul 2024 | 756 | Secano y urbano-industrial del Henares (64 % agrícola) | 5 ago S2B | 26 jul S2B | EFFIS |
| Zarzalejo 2020 | Madrid | 2 ago 2020 | 1.113 | Guadarrama sur: pinar, granito y pasto | 4 ago S2A | 25 jul S2A | EFFIS |
| Vegas de Matute 2026 | Segovia | 8 ago 2026 | 1.255 | Guadarrama norte: pasto, cultivo y pinar | 18 ago S2B | 5 ago S2A | EFFIS |
| Puentes Viejas 2026 | Madrid | 16 jul 2026 | 862 | Sierra Norte con embalses | 21 jul S2C | 3 jul S2A | EFFIS |
| La Mierla 2026 | Guadalajara | 16 jul 2026 | 33.022 | Sierra de Guadalajara, gran incendio | 21 jul S2C, **ardiendo** | 3 jul S2A | EMS EMSR898 AOI01 DEL M1 |
| Brieva / Pelayos del Arroyo 2026 | Segovia | 20 jul 2026 | 3.495 | Secano y dehesa (85 % agrícola) | 24 jul S2C; 23 jul S2A | 16 jul S2B | EFFIS; EMS EMSR900 AOI01 DEL M0 el 23 jul |
| Toledo 2019 | Toledo | 29 jun 2019 | 1.284 | Urbano, vega del Tajo y lomas de pasto | 1 jul S2A | 26 jun S2B | EFFIS |

- **Escenas.** Sentinel-2 L2A de Earth Search, a 20 m, con la caja de EFFIS más 3,4 km de margen. De cada fecha se queda la pasada con más dato y menos nube de SCL (`elegidas.json` en cada carpeta de datos). Todas tienen nube 0–1 % salvo Brieva el 23 jul (35 %, lejos del incendio).
- **Escenas aparte** (`aparte` en `incendios.json`), fuera de los agregados:
  - **Vegas de Matute el 13 ago**, con un 24 % de nubes de evolución y sus sombras sobre la cicatriz. Ahí la OE pasa del 55 %. Tampoco juzga las reglas.
  - **Valmojado el 18 jul 2025 y Brieva el 21 jul 2026**, el día siguiente al inicio, con el incendio quizá activo. EFFIS es el perímetro final, así que el área no se agrega; sí cuentan para el fuego activo y para el criterio de las reglas. Brieva el 21 jul se mide frente a la FEP de EMS de esa misma imagen (EMSR900 AOI01 FEP M0, con 1 llama activa).
  - **Loeches el 31 jul 2024 y La Mierla el 16 jul 2026**, el día del inicio. EFFIS data el inicio poco antes de la pasada (11:01 y 10:08 UTC; la pasada es a las 11:10), pero en la imagen no se ven ni fuego, ni humo ni quemado: son controles.
- **Sin escenas de 2022.** La colección `sentinel-2-c1-l2a` no devuelve nada para Toledo 2022 ni para Valdepeñas de la Sierra 2022. Toledo 2019 sustituye a Toledo 2022, en el mismo sitio.
- **Reservas** buscadas y no medidas: Cadalso de los Vidrios 2019, Valdepeñas de la Sierra 2022 y Colmenar Viejo 2024.

## 2. Cómo se ha medido

- **El análisis**, como el jueves: `wildfire.inputs.load` y los detectores del registro, con el incendio principal activado. Es lo que hace `analyze`. Además, la CLI de verdad (`wildfire analyze`, por `run_cli` de la aceptación). Sus contornos, rasterizados, dan la misma máscara que el núcleo en las 176 filas.
- **Formatos**: `png-lineal`, `cb-por-defecto` y `cb-por-defecto-jpg` a 20 m, y `cb-por-defecto-60m`, todos de `scripts/generar_casos.py`. Cada uno sin escala y con la suya (20 o 60 m/px).
- **Referencia**:
  - EFFIS: el perímetro del incendio, rasterizado a ≤ 5 m; un píxel es quemado si al menos la mitad cae dentro, como en r09_ref.
  - EMS: la verdad de `r09_ref.ems_ground_truth_on`, con su dominio.
- **Dominio.** Lo válido de la escena, sin lo que está a ≤ 100 m de otro incendio de EFFIS anterior a la escena. Eso es quemado real, pero de otro incendio. Con EMS, además, dentro de su dominio.
- **Métricas**: IoU, CE, OE y error de área de R09. Lo que sobra se separa en dos: a ≤ 40 m del borde de la referencia (ambiguo; a 60 m, el píxel vecino) y a más de 40 m.
- **Catálogo** de lo que sobra a más de 40 m, por trozo (8-vecindad): tamaño, nivel, clase mayoritaria de WorldCover 2021 y tipo. El tipo es:
  - «orilla de agua», si la mitad del trozo está a ≤ 100 m del agua de WorldCover;
  - «arderá después», si cae en un perímetro de EFFIS posterior a la escena;
  - si no, su clase de WorldCover.
- **Controles**: todo lo detectado es falso positivo, salvo lo que está junto a otro incendio de antes.
- **Fuego activo**: lo que cae lejos (a más de 100 m) de la referencia y, con EMS, las llamas activas de EMS que se ven a 40 m.

## 3. Área quemada frente a la referencia

`png-lineal`, con 20 m/px y sin escala. Fuente: resultados.json; todas las filas, con `resumen.py`.

| Escena | Ref. | Ref. ha | IoU 20 m | CE % | OE % | Error área % | Sobra >40 m ha | IoU sin escala | Sobra >40 m sin escala |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Valmojado, 21 jul 2025 | EFFIS | 3.092 | 0,852 | 12,2 | 3,3 | +10,3 | 374,5 | 0,892 | 79,5 |
| Loeches, 5 ago 2024 | EFFIS | 756 | 0,595 | 39,0 | 4,0 | +57,8 | 432,0 | 0,813 | 84,4 |
| Zarzalejo, 4 ago 2020 | EFFIS | 968 | 0,870 | 5,9 | 8,0 | −2,0 | 34,7 | 0,866 | 19,4 |
| Vegas de Matute, 18 ago 2026 | EFFIS | 1.255 | 0,861 | 10,5 | 4,2 | +7,3 | 106,8 | 0,892 | 26,2 |
| Puentes Viejas, 21 jul 2026 | EFFIS | 861 | 0,613 | 15,8 | 30,6 | −17,5 | 102,4 | 0,606 | 28,6 |
| La Mierla, 21 jul 2026 | EMS M1 | 25.530 | 0,730 | 6,2 | 23,4 | −17,2 | 244,3 | 0,707 | 176,0 |
| Brieva, 24 jul 2026 | EFFIS | 3.392 | 0,905 | 3,4 | 6,5 | −3,1 | 66,2 | 0,875 | 26,8 |
| Brieva, 23 jul 2026 | EMS M0 | 2.849 | 0,815 | 9,4 | 11,0 | +0,5 | 12,5 | 0,821 | 5,7 |
| Toledo, 1 jul 2019 | EFFIS | 1.283 | 0,460 | 51,4 | 10,8 | +83,8 | 1.179,1 | 0,616 | 434,1 |

Por formato y escala, en las 9 escenas con incendio:

| Formato | Escala | IoU mediana | CE % mediana | OE % mediana | Sobra >40 m ha (suma) | Controles ha (suma) | Fuego lejos px |
| --- | --- | --- | --- | --- | --- | --- | --- |
| png-lineal | 20 m | 0,815 | 10,5 | 8,0 | 2.552,4 | 3.494,4 | 0 |
| png-lineal | sin escala | 0,821 | 4,3 | 11,0 | 880,6 | 3.302,4 | 0 |
| cb-por-defecto | 20 m | 0,813 | 12,6 | 8,0 | 2.678,7 | 3.642,2 | 0 |
| cb-por-defecto | sin escala | 0,819 | 4,3 | 11,0 | 918,4 | 3.488,0 | 0 |
| cb-por-defecto-jpg | 20 m | 0,789 | 4,3 | 10,5 | 1.979,1 | 3.399,1 | 6 |
| cb-por-defecto-jpg | sin escala | 0,787 | 2,9 | 14,1 | 831,8 | 3.122,9 | 6 |
| cb-por-defecto-60m | 60 m o sin escala | 0,814 | 8,9 | 8,4 | 1.606,3 | 2.662,6 | 0 |

- **Lo que falta** tiene tres causas:
  - EFFIS cuenta como quemadas las islas sin quemar (§6);
  - en Puentes Viejas, 242 de las 264 ha que faltan son arbolado con un NBR de +0,12: fuego de suelo que no toca el dosel o un perímetro holgado de EFFIS;
  - en La Mierla, el humo: de las 6.049 ha que faltan, 2.758 están bajo el humo del incendio activo.
- **JPEG** sube la OE en las 9 escenas (de 0,2 a 8,6 puntos). Lo que sobra baja en 6 de ellas (Valmojado, de 374 a 20 ha) y sube en Loeches y en las dos de Brieva.
- **Sin escala**, la escala supuesta de 60 m convierte, en una imagen de 20 m:
  - la cercanía de 5 km en 1,7 km reales;
  - el trozo ancla de 30 ha con carbón en 3,3 ha.

  Limpia mucho más lejos del incendio, pero recorta quemado real: Brieva pierde 0,03 de IoU y Zarzalejo, 2 puntos de OE. En los controles aparecen más anclas pequeñas: La Mierla, el 3 jul, marca 473 ha sin escala y 159 con 20 m.
- **A 60 m** da lo mismo con escala que sin ella, porque los filtros ya suponen 60 m.

## 4. Qué sobra a más de 40 m

`png-lineal` a 20 m, escenas con incendio y controles. Fuente: `catalogo` de cada fila de resultados.json.

| Escena | Cultivo | Urbano | Pasto | Orilla | Arderá después | Otros | Total ha | Probable % | Trozos <1 ha % |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Valmojado (incendio) | 62,0 | 295,4 | 16,4 | 0,3 | 0,0 | 0,2 | 374,5 | 1,4 | 90,7 |
| Valmojado (control) | 1,6 | 99,8 | 0,8 | 0,0 | 1,3 | 0,4 | 104,0 | 0,2 | 90,1 |
| Loeches (incendio) | 168,6 | 240,6 | 15,3 | 0,0 | 0,0 | 7,7 | 432,0 | 1,0 | 82,2 |
| Loeches (control) | 63,2 | 91,6 | 0,6 | 0,0 | 0,0 | 0,0 | 155,4 | 0,9 | 84,5 |
| Zarzalejo (incendio) | 0,5 | 5,4 | 23,6 | 0,6 | 4,0 | 0,7 | 34,7 | 15,5 | 95,3 |
| Zarzalejo (control) | 0,0 | 0,2 | 11,5 | 0,0 | 0,0 | 0,0 | 11,6 | 0,0 | 88,9 |
| Vegas de Matute (incendio) | 50,2 | 20,0 | 34,6 | 1,2 | 0,0 | 0,8 | 106,8 | 0,4 | 93,0 |
| Vegas de Matute (control) | 48,5 | 1,0 | 1,2 | 0,0 | 0,0 | 0,0 | 50,7 | 0,0 | 80,8 |
| Puentes Viejas (incendio) | 0,0 | 4,5 | 17,9 | 79,9 | 0,0 | 0,1 | 102,4 | 8,8 | 93,3 |
| Puentes Viejas (control) | 0,0 | 3,6 | 45,7 | 43,9 | 0,0 | 0,0 | 93,2 | 5,9 | 92,3 |
| La Mierla (incendio) | 129,0 | 4,7 | 53,2 | 49,2 | 0,0 | 8,3 | 244,3 | 2,3 | 92,4 |
| La Mierla (control) | 0,0 | 0,6 | 6,8 | 7,2 | 144,6 | 0,0 | 159,2 | 0,5 | 87,3 |
| Brieva 24 jul (incendio) | 41,0 | 3,4 | 21,8 | 0,0 | 0,0 | 0,0 | 66,2 | 11,7 | 90,3 |
| Brieva 23 jul (incendio, EMS) | 4,9 | 0,3 | 4,0 | 0,0 | 0,0 | 3,2 | 12,5 | 0,0 | 97,3 |
| Brieva (control) | 0,0 | 0,5 | 19,8 | 0,0 | 4,2 | 0,0 | 24,5 | 34,6 | 92,2 |
| Toledo (incendio) | 538,2 | 168,9 | 380,8 | 8,7 | 82,0 | 0,6 | 1.179,1 | 2,4 | 82,1 |
| Toledo (control) | 879,2 | 281,2 | 1.588,5 | 40,4 | 102,0 | 4,4 | 2.895,8 | 0,6 | 81,7 |

En total, 6.047 ha: pasto 2.242 (37 %), cultivo 1.987 (33 %), urbano 1.222 (20 %), arderá después 338 (6 %) y orilla 231 (4 %). Sin Toledo son 1.972 ha: urbano 39 %, cultivo 29 %, pasto 14 %, orilla 9 % y arderá después 8 %.

**Tamaño y nivel**, con `png-lineal` a 20 m:

| | Ha | <1 ha | 1–5 ha | ≥5 ha | Probable | En trozos todo «posible» |
| --- | --- | --- | --- | --- | --- | --- |
| Escenas con incendio | 2.552 | 15 % | 18 % | 67 % | 2,6 % | 60 % |
| Controles | 3.494 | 7 % | 11 % | 82 % | 1,0 % | 71 % |
| Todo sin Toledo | 1.972 | 19 % | 21 % | 60 % | 2,7 % | 61 % |

Con JPEG, el ruido siembra píxeles «probables» sueltos: lo que sobra en trozos todo «posible» baja al 12–29 %. Una regla por nivel pierde fuerza con JPEG.

Miniaturas: miniaturas/, los dos trozos mayores de cada escena. A la izquierda va la True Color y a la derecha la SWIR; el borde de lo detectado, en amarillo, y el de la referencia, en cian.

### 4.1 Cascos urbanos con teja

En Valmojado (86 y 53 ha), Loeches (55 y 41 ha) y Toledo, el pueblo entero sale como área quemada «posible». Lo mismo pasa en los controles, antes del incendio. La teja cerámica refleja más en B12 que en B8A y el NBR cae justo bajo −0,1 (§4.6). La cercanía no lo quita, porque el pueblo está a menos de 5 km del incendio. El carbón tampoco, porque no hay fuego activo (§4.7). En Sierra Oeste pesaba poco (R05: 34 ha en el dominio del 24 jul), pero también pasa: según el mensaje M19 de r0zh (para R22), el 24 jul el centro de El Tiemblo y el de Navas del Rey salen como área quemada «posible», cuando EMS los deja fuera. En el borde de Madrid es el primer falso positivo sin Toledo.

Ejemplos: Valmojado y Loeches.

### 4.2 Secano: rastrojo de cereal

Las parcelas segadas, en beis claro en True Color y rosado en SWIR, salen enteras o a franjas. Lo hacen en Loeches (169 ha), Toledo (538 ha), La Mierla (129 ha) y Vegas de Matute (50 ha en el incendio y 49 ha en el control). Depende de la fecha de la siega: en La Mierla, el control del 3 jul marca 159 ha y el del 16 jul, con el incendio aún sin verse, 915 ha, la mayoría parcelas segadas entre medias. En La Mierla, una parcela de 99 ha dentro del incendio que EMS deja como isla sin quemar sale quemada. El rastrojo y la paja quemada se parecen en NBR, pero no en brillo.

### 4.3 Pasto agostado

Toledo es el caso extremo: en el control, laderas enteras de pasto y matorral ralo sobre suelo rojo suman 1.589 ha, con un trozo de 436 ha (miniatura). En Guadarrama pesa poco: 12–24 ha en Zarzalejo y 35 ha en Vegas de Matute. Es el mismo pasto que R05 y R20, pero en el sur de la región ocupa paisajes enteros, no trozos.

### 4.4 Ríos y embalses

La franja seca de la orilla del embalse de Puentes Viejas sale como una línea de área quemada a lo largo de toda la orilla: 80 ha en el incendio y 44 ha en el control (miniatura). En La Mierla son 49 ha, en las orillas de sus embalses. El río Tajo, en Toledo, da poco: 9 ha. Es el mecanismo de R17. Aquí la orilla es la única clase oscura (§4.6): una regla de brillo no la quita.

### 4.5 Lo «probable» que sobra: quemas pequeñas reales

Los trozos de mayor nivel que sobran suelen ser quemado real que EFFIS no tiene. En Brieva, un trozo de 11 ha, «probable» en un 72–76 %, está igual el 16 y el 24 jul (miniatura): es una quema anterior que EFFIS no recoge. En Zarzalejo, el quemado sigue al otro lado del perímetro de EFFIS (miniatura). Una parte de lo que sobra es error de la referencia, no nuestro.

En los controles, lo que el catálogo llama «arderá después» (La Mierla 145 ha y Toledo 102 ha) son sobre todo rastrojos y pastos que después quedaron dentro del perímetro del incendio (miniatura). No es quemado anterior: es el mismo falso positivo de §4.2 y §4.3.

### 4.6 La firma: qué separa lo que sobra del quemado

Medianas de la reflectancia L2A de las bandas (no del PNG), con `png-lineal` a 20 m, en las 17 escenas que no van aparte. Se usan hasta 20.000 píxeles por clase y escena. V es el brillo visible, media de B02, B03 y B04. Fuente: [resultados_firmas.json](../prototipos/r25-madrid/resultados_firmas.json), de `firmas.py`.

| Clase | px | B04 | B8A | B12 | NBR | NBR2 | V | nd(B04,B02) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Quemado acertado | 173.129 | 0,079 | 0,119 | 0,212 | −0,280 | −0,006 | 0,066 | 0,192 |
| Fondo sin quemar | 340.000 | 0,150 | 0,296 | 0,238 | +0,106 | 0,201 | 0,113 | 0,314 |
| Sobra: cultivo | 47.688 | 0,195 | 0,266 | 0,337 | −0,113 | 0,089 | 0,141 | 0,345 |
| Sobra: pasto | 36.350 | 0,160 | 0,242 | 0,300 | −0,110 | 0,122 | 0,119 | 0,319 |
| Sobra: urbano | 30.541 | 0,205 | 0,273 | 0,333 | −0,107 | 0,034 | 0,162 | 0,227 |
| Sobra: arderá después | 8.451 | 0,143 | 0,223 | 0,273 | −0,109 | 0,149 | 0,108 | 0,324 |
| Sobra: orilla de agua | 5.785 | 0,059 | 0,080 | 0,111 | −0,134 | 0,115 | 0,053 | 0,242 |

- **Cultivo, pasto, urbano y «arderá después»** tienen el NBR justo pasado el umbral (−0,11 frente a −0,28 del quemado), pero el doble de brillo visible y de B04. Las dos cosas se pueden medir con las dos imágenes del escenario 1.
- **Lo que separa sin ambigüedad** es NBR2 (B11 frente a B12), pero solo con bandas en bruto: el escenario 1 no tiene B11.
- **R05 ya probó brillo y rojo por píxel** (`suelo_claro_sin_fuego`) y lo descartó: fuera de muestra quitaba más del 1 % del quemado. Aquí el falso positivo va en trozos grandes y uniformes. Una decisión por trozo con la mediana de su brillo y de su NBR (la línea de R20) tiene más margen que una por píxel. R25 no la ajusta: la deja para R20 y R27.
- **La orilla es oscura y no tiene carbón** (B04 0,059 frente a 0,079; B8A 0,080 frente a 0,119). Hace falta la regla de agua de R17, no una de brillo.

**Por trozo se separan.** Con la reflectancia que ve el escenario 1 (la del PNG) y `png-lineal` a 20 m, se cuenta qué parte de cada clase cae en trozos detectados con un brillo visible mediano por encima de un umbral. Son 17 escenas y 33.167 ha de quemado acertado. Es una curva, no una regla (`por_trozo` en [resultados_firmas.json](../prototipos/r25-madrid/resultados_firmas.json)):

| Brillo mediano del trozo > | Quemado acertado en esos trozos | Lo que sobra en esos trozos |
| --- | --- | --- |
| 0,09 | 3,7 % | 72 % |
| 0,10 | 3,3 % | 68 % |
| 0,11 | 0,66 % | 58 % |
| 0,12 | 0,36 % | 55 % |

Con la condición de NBR mediano > −0,2, a 0,10 el quemado baja al 1,0 % y a 0,11, al 0,61 %. De ahí sale la regla de §4.8.

### 4.7 Sin fuego activo, el filtro del carbón no actúa

`componente_sin_carbon` quita los trozos con menos carbón que los que tienen fuego activo encima. Sin fuego activo no quita nada: lo dice el código (`_without_char` en `core/detectors/burned_area.py`) y R05 («sin frente no actúa»). Lo nuevo es cuánto pesa en Madrid. Con `png-lineal` solo hay fuego activo en una de las 22 escenas (Brieva el 21 jul, 8 px), y con CB por defecto, además, en La Mierla el 21 jul. Las demás son de después del incendio o de antes, o el render lineal no ve el fuego (§5). Solo limpian la cercanía y el umbral de suma. Por eso, en una imagen de cicatriz el pueblo, el rastrojo y el pasto a menos de 5 km del trozo mayor se quedan. Si la imagen del jueves es de cicatriz y no de incendio activo, la cadena de E1 pierde su mejor filtro.

### 4.8 Una regla candidata: quitar los trozos claros

[regla_trozos_claros.py](../prototipos/r25-madrid/regla_trozos_claros.py) (`trozos_claros`, con sus pruebas en `test_r25.py`) es una decisión por trozo con lo que ve el escenario 1. Un trozo de área quemada se va si cumple las tres condiciones:

- la mediana de su brillo visible pasa de 0,11;
- la mediana de su NBR no es de quemado fuerte (> −0,2);
- no toca el fuego activo.

Las medianas no cuentan los píxeles bajo el humo, y un trozo todo bajo humo se queda. No necesita escala ni georreferencia, y tarda 0,14 s en la escena mayor (2.564 × 3.864 px).

- **Origen de los umbrales.** 0,11 sale de la curva por trozo de §4.6, en Madrid. −0,2 es una cota sin ajustar entre el NBR mediano de lo que sobra (−0,11) y el del quemado (−0,28).
- **Cómo se ha medido.** Como R05 y la noche: Madrid es su muestra de ajuste; Sierra Oeste (16, 24 y 26 jul en muestra; 29 jul, 2 y 8 ago fuera) y Tres Cantos 2025 son su contraste. En las fechas posteriores, la referencia es la unión de todas las delineaciones de EMS, y en Tres Cantos, EFFIS. Se usa `bateria.py --lista incendios_sierra.json`. Sin las escenas apartadas:

| Batería | Formato | Escala | Sobra >40 m: antes → quitado (escenas con incendio) | Controles: antes → quitado | Fuera del dominio de EMS quitado | Quemado de la referencia perdido | Peor fila |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Madrid (ajuste) | png-lineal | 20 m | 2.552 → 1.772 (69 %) | 3.494 → 2.640 (76 %) | 46 | 128,4 ha de 33.167 (0,39 %) | 0,65 % |
| Madrid (ajuste) | png-lineal | sin escala | 881 → 396 (45 %) | 3.302 → 2.669 (81 %) | 33 | 50,6 ha de 31.545 (0,16 %) | 0,25 % |
| Madrid (ajuste) | cb-por-defecto | 20 m | 2.679 → 1.906 (71 %) | 3.642 → 2.770 (76 %) | 21 | 38,9 ha de 33.117 (0,12 %) | 0,19 % |
| Madrid (ajuste) | cb-por-defecto | sin escala | 918 → 441 (48 %) | 3.488 → 2.868 (82 %) | 27 | 41,0 ha de 31.514 (0,13 %) | 0,20 % |
| Madrid (ajuste) | cb-por-defecto-jpg | 20 m | 1.979 → 1.382 (70 %) | 3.399 → 3.112 (92 %) | 8 | 34,7 ha de 30.941 (0,11 %) | 0,18 % |
| Madrid (ajuste) | cb-por-defecto-jpg | sin escala | 832 → 401 (48 %) | 3.123 → 2.650 (85 %) | 12 | 188,9 ha de 29.747 (0,63 %) | 1,09 % |
| Madrid (ajuste) | cb-por-defecto-60m | 60 m | 1.606 → 1.041 (65 %) | 2.663 → 2.048 (77 %) | 7 | 32,4 ha de 32.503 (0,10 %) | 0,16 % |
| Sierra Oeste en muestra | png-lineal | 20 m | 574 → 8 (1 %) | 220 → 2 (1 %) | 15 | 3,8 ha de 21.156 (0,02 %) | 0,03 % |
| Sierra Oeste en muestra | png-lineal | sin escala | 399 → 6 (1 %) | 215 → 6 (3 %) | 13 | 28,0 ha de 20.089 (0,14 %) | 0,21 % |
| Sierra Oeste en muestra | cb-por-defecto | 20 m | 558 → 5 (1 %) | 218 → 2 (1 %) | 14 | 3,8 ha de 21.149 (0,02 %) | 0,03 % |
| Sierra Oeste en muestra | cb-por-defecto | sin escala | 398 → 4 (1 %) | 224 → 6 (3 %) | 13 | 26,3 ha de 20.091 (0,13 %) | 0,20 % |
| Sierra Oeste en muestra | cb-por-defecto-jpg | 20 m | 379 → 0 (0 %) | 197 → 48 (24 %) | 13 | 5,2 ha de 19.623 (0,03 %) | 0,04 % |
| Sierra Oeste en muestra | cb-por-defecto-jpg | sin escala | 300 → 3 (1 %) | 648 → 441 (68 %) | 315 | 12,9 ha de 18.789 (0,07 %) | 0,11 % |
| Sierra Oeste en muestra | cb-por-defecto-60m | 60 m | 568 → 6 (1 %) | 141 → 1 (1 %) | 9 | 11,2 ha de 20.510 (0,05 %) | 0,09 % |
| Fuera de muestra (29 jul, 2 y 8 ago, Tres Cantos) | png-lineal | 20 m | 2.343 → 463 (20 %) | — | 773 | 20,2 ha de 89.232 (0,02 %) | 0,04 % |
| Fuera de muestra (29 jul, 2 y 8 ago, Tres Cantos) | png-lineal | sin escala | 1.594 → 246 (15 %) | — | 93 | 13,9 ha de 82.503 (0,02 %) | 0,04 % |
| Fuera de muestra (29 jul, 2 y 8 ago, Tres Cantos) | cb-por-defecto | 20 m | 2.497 → 545 (22 %) | — | 869 | 20,1 ha de 89.412 (0,02 %) | 0,04 % |
| Fuera de muestra (29 jul, 2 y 8 ago, Tres Cantos) | cb-por-defecto | sin escala | 1.676 → 257 (15 %) | — | 127 | 13,8 ha de 82.651 (0,02 %) | 0,04 % |
| Fuera de muestra (29 jul, 2 y 8 ago, Tres Cantos) | cb-por-defecto-jpg | 20 m | 1.362 → 4 (0 %) | — | 4 | 0,1 ha de 79.802 (0,00 %) | 0,00 % |
| Fuera de muestra (29 jul, 2 y 8 ago, Tres Cantos) | cb-por-defecto-jpg | sin escala | 1.150 → 4 (0 %) | — | 0 | 3,4 ha de 75.640 (0,00 %) | 0,01 % |
| Fuera de muestra (29 jul, 2 y 8 ago, Tres Cantos) | cb-por-defecto-60m | 60 m | 1.843 → 236 (13 %) | — | 522 | 11,5 ha de 85.087 (0,01 %) | 0,03 % |

Fuente: `tabla_regla.py`, que lee `resultados-trozos_claros.json` y `resultados-trozos_claros-sierra.json`.

- **Cumple el criterio en las 56 filas de Sierra Oeste y Tres Cantos.** Fuera de muestra pierde como mucho el 0,04 % del quemado de EMS que el análisis acierta; en muestra, el 0,21 %. En Madrid solo una fila pasa del 1 %: La Mierla con JPEG sin escala, con un 1,09 %.
- **En Sierra Oeste en muestra apenas actúa** (1 % de lo que sobra). Allí lo que sobra es sobre todo pasto y orillas, y va en el mismo trozo que el incendio: 161 de 274 ha el 24 jul y 223 de 300 ha el 26 jul. Lo demás va en trozos de brillo mediano bajo. Fuera de muestra quita el 20 % en el dominio de EMS y 773 ha fuera de él. En Tres Cantos quita 217 de 260 ha.
- **Lo que no arregla:**
  - un pueblo pegado al quemado forma un solo trozo con el incendio. El 24 jul, El Tiemblo está en el trozo del incendio, de 214.516 px, y se queda; Navas del Rey está bajo el humo;
  - las orillas, que son oscuras (§4.4);
  - con JPEG apenas actúa fuera de muestra (de 1.362 ha quita 4): lo que sobra es menos, y el fuego falso del JPEG cae sobre los trozos claros y los protege. En Tres Cantos, el único trozo claro grande (1.224 px, brillo 0,132) tiene fuego encima.
- **Sensibilidad a ±20 % del umbral de brillo**, como R05, con `png-lineal` (con y sin escala, controles incluidos; «quitado» suma lo que sobra en el dominio y fuera de él). Fuente: `tabla_regla.py`, con `trozos_claros_menos_20` y `trozos_claros_mas_20`:

  | Umbral de brillo | Madrid: quitado / perdido (peor fila) | Sierra Oeste en muestra | Fuera de muestra (29 jul, 2 y 8 ago, Tres Cantos) |
  | --- | --- | --- | --- |
  | 0,088 (−20 %) | 11.886 / 1.008 ha (3,20 %) | 417 / 75 ha (0,42 %) | 1.851 / 172 ha (0,23 %) |
  | 0,11 | 9.440 / 179 ha (0,65 %) | 53 / 32 ha (0,21 %) | 1.609 / 34 ha (0,04 %) |
  | 0,132 (+20 %) | 7.677 / 20 ha (0,12 %) | 19 / 12 ha (0,08 %) | 1.016 / 7 ha (0,01 %) |

  Fuera de muestra cumple con los tres. Por abajo es frágil: a 0,088, La Mierla ya pierde el 3,2 %. Con 0,132 se pierde 9 veces menos en Madrid y se quita un 19 % menos.
- **Para R27 y F1**: es candidata, no está en la cadena. Encaja después del cierre en `core/detectors/burned_area.py`. R27 la puede pasar con las reglas de la noche, y F1 decidiría con R24 y R27 delante.

## 5. Fuego activo

- **Fuego falso.** Ni un píxel de fuego lejos de la referencia ni en los controles con `png-lineal`, `cb-por-defecto` ni a 60 m, en las 22 escenas y con las dos escalas. Con JPEG:
  - 4 px en Valmojado y 2 en Loeches, a más de 100 m del perímetro;
  - 3 px en el control de Toledo y 3 en el de Loeches del día del inicio;
  - sobre la cicatriz ya apagada, 32 px en Brieva el 23 jul (EMS no ve llamas ese día), 12 en Vegas de Matute y 8 en Valmojado, que no salen en PNG.
- **El día siguiente al inicio.** En Valmojado el 18 jul no hay fuego en ningún formato. En Brieva el 21 jul, `png-lineal` marca 8 px y `cb-por-defecto` 20, y los dos ven la única llama activa de la FEP de EMS. Con JPEG (11 px) y a 60 m (2 px) no la ven.
- **Fuego real que no se ve.** La Mierla, el 21 jul a las 10:56 UTC, seguía ardiendo. EMS dibuja 22 frentes y 105 llamas activas, 82 de ellas en su dominio. Con las bandas hay 2.106 px con B12 ≥ 0,35 y B12/B8A ≥ 4, con B12 de hasta 1,54. Lo que ve cada formato, a 40 m de las llamas de EMS:

  | Formato | Fuego px | Llamas de EMS vistas a 40 m |
  | --- | --- | --- |
  | png-lineal | 0 | 0 de 82 |
  | cb-por-defecto | 3.604 | 37 de 82 |
  | cb-por-defecto-jpg | 1.947 | 12 de 82 |
  | cb-por-defecto-60m | 438 | 21 de 83 |

- **Por qué.** En render lineal el tope es ρ = 0,4 y, por diseño, el B12 en 255 no siembra (`semilla_255_b8a` solo actúa con la compresión de luces de CB). Una semilla necesita entonces B12 ≥ 0,35 y B12/B8A ≥ 4, es decir, B8A < 0,1. En La Mierla, los 2.106 px de llama de las bandas tienen un B8A de 0,16 a 0,28 (percentiles 10 y 90) y ninguno baja de 0,1: con B12 saturado en 0,4, el cociente se queda entre 1,4 y 2,5.
- **En Sierra Oeste ya se sabía; La Mierla lo confirma fuera de muestra.** La línea base ya lo anotaba: el 26 jul, con la SWIR lineal, se ven 2 de 22 llamas de EMS, porque un 255 ya no siembra; con la compresión de luces, 18 de 22. Aquí sale igual: 1 de 22 con S2A y 2 de 22 con S2B en `png-lineal`, y 16 y 18 de 22 con `cb-por-defecto`. La aceptación de F1 solo exige el recall el 24 jul, y ese día sí funciona (8 de 9): el B8A mediano bajo el fuego detectado es 0,097, el del carbón.
- **Sembrar con el 255 en lineal no es gratis.** Se midió en `png-lineal` contando solo semillas, sin crecimiento ni destello ([semilla_lineal.py](../prototipos/r25-madrid/semilla_lineal.py), [resultados_semilla_lineal.json](../prototipos/r25-madrid/resultados_semilla_lineal.json)):

  | Variante | La Mierla, llamas de EMS | Sierra Oeste 26 jul | px lejos, R25 | px lejos, Sierra Oeste en muestra | px lejos, fuera de muestra (29 jul, 2 y 8 ago, Tres Cantos) |
  | --- | --- | --- | --- | --- | --- |
  | Hoy | 0 de 82 | 2 de 22 | 0 | — | — |
  | 255 con B8A ≤ 0,30 | 55 de 82 | 20 de 22 | 2.818 | 6.855 | 6.565 |
  | Lo mismo, solo junto a NBR < −0,25 (≥ 3 px en un anillo de 2 px) | 21 de 82 | 10 de 22 | 209 | 1.500 | 643 |

  «px lejos, R25» suma las 22 escenas de R25. «Lejos» quiere decir a más de 40 m de la referencia de R25 o a más de 100 m de todo EMSR900 en Sierra Oeste. En Sierra Oeste incluye fuego real fuera de EMS, como El Barraco el 16 jul. Los tejados, los suelos claros y las cicatrices claras saturan B12 igual que una llama. Ninguna variante está lista: la pregunta va a `## Comments`.

## 6. EFFIS frente a EMS

En el dominio de EMS y en la malla de la escena de la misma adquisición:

| Escena | EMS ha | EFFIS ha | IoU | EFFIS fuera de EMS ha | EMS fuera de EFFIS ha |
| --- | --- | --- | --- | --- | --- |
| Brieva, 23 jul (EMS DEL M0) | 2.914,5 | 3.297,8 | 0,870 | 407,7 | 24,4 |
| La Mierla, 21 jul (EMS DEL M1) | 25.884,9 | 30.680,7 | 0,822 | 5.157,1 | 361,3 |

- **EFFIS es más grueso.** Rodea el incendio con un perímetro continuo y cuenta como quemadas las islas que EMS deja fuera: parcelas, vaguadas verdes y caminos. En Brieva, que el 23 jul ya estaba casi apagado, EFFIS tiene un 13 % más de área. En La Mierla, un 18,5 % más, pero el incendio siguió creciendo después del 21 jul y las dos cosas no se pueden separar.
- **Consecuencia.** Frente a EFFIS, la OE sale inflada y la CE, a la baja. Brieva da IoU 0,905 frente a EFFIS el 24 jul y 0,815 frente a EMS el 23 jul: las islas pesan más que el día de diferencia. Las cifras frente a EFFIS no se comparan con las de R05 frente a EMS.

## 7. Qué significa para el jueves

- **Si el incendio del jueves es Sierra Oeste**, esta muestra no cambia sus cifras. Avisa de lo que puede salir alrededor: pueblos, rastrojos y orillas de embalse, todo «posible».
- **Si es otro incendio de la región**, lo más probable es que salgan:
  - pueblos con teja enteros;
  - parcelas de rastrojo;
  - en el sur (Toledo), laderas enteras de pasto.

  La demo debería decir «posible» con claridad. El área puede inflarse un 10–84 % si hay un pueblo o secano a menos de 5 km (Valmojado, Loeches y Toledo, §3). La regla `trozos_claros` (§4.8) quitaría la mayor parte, salvo con JPEG.
- **Con la SWIR en render lineal y un incendio intenso sobre vegetación**, el fuego activo puede salir vacío. Lo primero del jueves es confirmar el render de la SWIR. Con el render por defecto de Copernicus Browser se ve buena parte: 37 de 82 llamas en La Mierla y 16–18 de 22 en Sierra Oeste el 26 jul.
- **Sin escala** se limpia más lejos del incendio y se pierde algo de quemado real; con 20 m/px sobra tres veces más (§3). Es un efecto de la escala supuesta de 60 m, no un ajuste: si los mentores dan la escala, el área sale más completa y más sucia.

## 8. Cómo repetirlo y la regla enchufable para R27

Todo se ejecuta desde `backend/`, que trae rasterio, pyproj y el paquete `wildfire`. Los datos van a `data/external/r25-madrid/` (3,0 GB con los casos).

```bash
# 1. Áreas quemadas de EFFIS (la API REST; el WFS daba 503) y EMSR898, una vez, desde la raíz del repo
for p in Madrid Ávila Toledo Guadalajara Segovia; do curl -sS -G \
  https://api.effis.emergency.copernicus.eu/rest/2/burntareas/current/ --data-urlencode country=ES \
  --data-urlencode "province=$p" --data-urlencode limit=2000 -o data/external/r25-madrid/effis/effis-$p.json; done
uv run scripts/descargar_ems.py EMSR898 data/external/r25-madrid/ems-emsr898
# 2. Escenas, casos y WorldCover (~10 min; buscar_escenas.py lista las fechas posibles)
cd backend
uv run python ../research/prototipos/r25-madrid/preparar.py
# 3. La batería: 176 filas en ~100 s; con --cli, ~3 min
uv run python ../research/prototipos/r25-madrid/bateria.py --cli --miniaturas
python3 ../research/prototipos/r25-madrid/resumen.py ../research/prototipos/r25-madrid/resultados.json
# 4. Los sondeos
uv run python ../research/prototipos/r25-madrid/firmas.py
uv run python ../research/prototipos/r25-madrid/semilla_lineal.py
uv run pytest ../research/prototipos/r25-madrid/test_r25.py
# 5. La regla candidata en Madrid (~100 s) y como R05 en Sierra Oeste y Tres Cantos (~16 min), y su tabla
uv run python ../research/prototipos/r25-madrid/bateria.py --regla ../research/prototipos/r25-madrid/regla_trozos_claros.py:trozos_claros
uv run python ../research/prototipos/r25-madrid/bateria.py --regla ../research/prototipos/r25-madrid/regla_trozos_claros.py:trozos_claros \
  --lista ../research/prototipos/r25-madrid/incendios_sierra.json
python3 ../research/prototipos/r25-madrid/tabla_regla.py
```

**La regla enchufable.**

- **Firma.** `bateria.py --regla ruta.py:funcion` importa `funcion(scene, detections)`:
  - `scene` es la escena cargada (`wildfire.core.scene.Scene`, con `bands`, `valid` y `filter_scale_m`);
  - `detections`, el dict de detecciones del núcleo: `active_fire`, `burned_area` y `smoke`, cada una con `mask`, `level` y `reason_masks`.

  Devuelve la nueva máscara de área quemada (ndarray bool) o un dict con `burned_area` y/o `active_fire`. Una regla que actúa dentro de la cadena (antes del cierre o de la cercanía) puede recalcular desde `scene.bands`. Se aplica sobre el resultado de hoy y se mide lo que cambia.
- **Qué mide**, por fila:
  - lo que sobra quitado, total y a más de 40 m;
  - lo que sobra añadido;
  - el quemado de la referencia perdido, en ha y en % de lo que el análisis de hoy acierta, que es el criterio del 1 % de R05;
  - lo quitado en los controles.
- **Salida.** Escribe `resultados-<funcion>.json`. `resumen.py` lo agrupa por formato y escala y lista las filas que no cumplen. La escena con nubes no juzga la regla.
- **Opciones.** `--incendios` y `--formatos` acotan la batería. La regla corre en el entorno de `backend/`; si necesita otro paquete (p. ej. scikit-learn), `uv run --with scikit-learn python …`.
- **Fuera de muestra, como R05**: `--lista incendios_sierra.json` pasa la misma regla por Sierra Oeste (16, 24 y 26 jul en muestra; 29 jul, 2 y 8 ago fuera) y Tres Cantos 2025, frente a EMS o EFFIS. Son 56 filas en unos 16 min, y escribe `resultados-<funcion>-sierra.json`. `resumen.py` separa el criterio en muestra y fuera de muestra.
- **Ejemplo**: [regla_ejemplo.py](../prototipos/r25-madrid/regla_ejemplo.py), con `sin_trozos_posibles`. Quita los trozos todo «posible» de menos de 1 ha sin fuego encima: es la idea de R18, sin ajustar y **no propuesta**. Sirve para comprobar el enchufe: en las 168 filas sin nubes quita 2.743 ha de lo que sobra, 1.479 de ellas en los controles, y pierde 306 ha de referencia. Ninguna fila pasa del 1 %; la peor pierde el 0,61 %. Con `png-lineal` a 20 m, en las 9 escenas con incendio, quita 296 de 2.552 ha (12 %): en Madrid, el falso positivo va en trozos grandes y una regla de tamaño no llega.

## 9. Límites

- **La referencia no es EMS en 7 de 9 escenas.** EFFIS es más grueso (§6) y no tiene los incendios pequeños: parte de lo que sobra es quemado real (§4.5). Sus fechas de inicio de 2019 son aproximadas.
- **Escenas de cicatriz.** Solo La Mierla (21 jul) y, apenas, Brieva (21 jul) ardían en su escena. El fuego activo y el filtro del carbón casi no se han probado en Madrid.
- **Dominio.** La caja con margen fija el dominio: CE e IoU dependen de cuánto paisaje entra alrededor. Las hectáreas de lo que sobra se comparan mejor que la CE.
- **Tipos.** El tipo de cada trozo sale de WorldCover 2021 y de su clase mayoritaria: no es una fotointerpretación. Se miraron a ojo 12 de las 34 miniaturas y la vista entera de 9 escenas.
- **Sin escenas de 2022.** Faltan los incendios de 2022 de la región por la colección de Earth Search.
- **Las variantes de la semilla del 255** solo cuentan semillas, sin crecimiento ni destello.
- **La regla `trozos_claros`** tiene su umbral de brillo elegido mirando Madrid, así que en Madrid no está validada. Su contraste es Sierra Oeste y Tres Cantos, con R05; no se ha probado con las escenas nuevas de R16 y R22.
- **Tiempo de análisis.** Se midió en el portátil compartido de noche, con otras sesiones. El tiempo de la CLI es el de `run_cli` dentro del proceso.

## Fuentes

- EFFIS, API REST de áreas quemadas: `https://api.effis.emergency.copernicus.eu/rest/2/burntareas/current/` (consultada el 15 oct 2026).
- Copernicus EMS Rapid Mapping: EMSR898 (La Mierla) y EMSR900 (AOI01 Brieva), con `scripts/descargar_ems.py`.
- Sentinel-2 L2A, colección `sentinel-2-c1-l2a` de Earth Search (AWS), con `scripts/descargar_escenas.py`.
- ESA WorldCover 2021 v200 (la misma ruta que R05, `auxiliares.py`).
- [R05, falsos positivos](falsos-positivos.md), [R09, metodología](metodologia-operativa.md) y [eventos de Madrid](eventos-madrid.md).
