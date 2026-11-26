# Velocidad del fuego con dos pasadas a 10 minutos (R02)

R02. Investigación del 10 oct 2026. Prototipo, pruebas y figuras en [`research/prototipos/r2-velocidad/`](../prototipos/r2-velocidad/).

**Pregunta.** ¿Se movieron los frentes entre las dos pasadas del 26 jul (S2B a las 11:10 y S2A a las 11:20 UTC) y, si es así, a qué velocidad?

## En corto

- **Es medible, y la respuesta es que a esa hora los frentes de la zona común casi no se movían.**
  - Entre las dos pasadas hay **614 s**.
  - El borde de ataque del fuego activo (594 puntos en 33 tramos; la tabla muestra los 10 con al menos 15 puntos) se desplazó una mediana de **−0,09 px [IC 95 % −0,30, +0,04] = −0,2 m/min**. Con el umbral más alto de B12 sale −0,01 px.
  - El avance medio del perímetro activo está **por debajo de ~1 m/min**: unos 10 m en 10 minutos, medio píxel de 20 m.
- **Lo que sí cambia en 10 minutos es poco y local**:
  - el frente largo al suroeste del embalse avanza +0,3 m/min [+0,06, +0,7];
  - un tramo se apaga (−2 m/min);
  - hay puntos sueltos de hasta +5 px (~100 m, ~10 m/min);
  - aparecen 11 grupos de fuego nuevos: 9 se reavivan dentro de lo ya quemado, 1 es un posible foco secundario en vegetación a 160 m del fuego más cercano y otro es dudoso.
- **El ruido no lo pone la geometría, sino el propio fuego.**
  - Las dos pasadas cuadran a 0,07 px (1,4 m) y los bordes estáticos de cicatriz se mueven 0,15 px (MAD).
  - El borde del fuego oscila ±1,1 px (p10–p90): S2A ve el fuego algo más débil (−30 % de píxeles saturados en B12), y eso mueve el borde 0,2–0,3 px sin que avance. Lo confirman los bordes que lindan con agua, que no pueden avanzar y "retroceden" 0,2–0,3 px.
  - **Límite de detección: ~0,3 px por tramo (~0,6 m/min) y ±1 px por punto (±2 m/min).**
- **Encaja con el día.**
  - Viento de 10 km/h del noroeste (Open-Meteo Best Match, 11 UTC). Los boletines de Castilla-La Mancha lo describen como "día de transición" con viento flojo del N.
  - Los bordes activos de la zona común miraban al NNE, NE y NO: con ese viento, serían flancos y colas. El rango de 0,06–0,6 m/min de Fernandes et al. (2002) corresponde a las colas de sus quemas experimentales en pinar.
  - Las carreras fueron en otras horas y en otra zona. Entre las delineaciones diarias de EMS, el perímetro avanzó hasta 6–13 km por día (4–9 m/min de media en 24 h). Del 26 al 27 jul, 9.300 de las 10.500 ha nuevas fueron en el oeste, fuera de la pasada de S2B.
- **Para el reto es un diferenciador, pero estrecho.**
  - Solo cabe en los escenarios 2 y 4, porque hace falta la segunda pasada, que es un dato público.
  - Solo existe cuando el fuego cae en la franja de solape de ~83 km entre S2B y S2A, un día de cada 10: el 26 jul sí y el 24 jul no.
  - Lo que se vende es el método y la lectura ("a las 13:10 hora peninsular este frente estaba parado"), no una cifra espectacular.
  - Funciona igual desde la SWIR por defecto de Copernicus Browser y cuesta ~3 s.
- **MTG-FCI (10 min, ~1–1,5 km)** ofrece FRP sin cuenta mediante el WMS de EUMETView (`mtg_fd:frp`, `GetFeatureInfo`); LSA SAF es otra vía con registro. Sirve para estudiar la actividad horaria, con cautela: R03 midió unas 4–6 veces menos FRP que SLSTR/VIIRS el 26 jul y avisó de huecos el 24 jul entre 12:40 y 15:30 UTC. Un píxel en 10 minutos son 100–150 m/min, demasiado para medir estos frentes lentos.

![Situación del 26 jul](../prototipos/r2-velocidad/figuras/situacion.jpg)

## 1. Las dos pasadas

**Por qué existen.** Desde marzo de 2025, Sentinel-2A hace una campaña extendida. Según la SentiWiki de ESA, va "36° away from Sentinel-2B, ensuring that Sentinel-2A and Sentinel-2B are acquiring neighbouring relative orbits, with a 10 minute time difference, generating a 'virtual' extended swath".

- Esos 36° son una décima de órbita: S2A pasa por la traza vecina por el oeste unos 10 minutos después que S2B.
- Las dos franjas solapan unos 83 km a 40° N, el 29 % de cada una. Lo que caiga ahí se ve dos veces el mismo día, una vez cada 10 días (derivación propia del agente investigador, coherente con ESA).
- En nuestra zona eso pasó el 16 y el 26 jul. El 24 jul, la candidata a imagen del reto, solo pasó S2C.

**Horas.** Son las `SENSING_TIME` de los gránulos (`MTD_TL.xml`). Las de `metadatos.json` están truncadas a milisegundos: difieren menos de 0,001 s de los XML en los ocho gránulos de las dos pasadas. En TUK el XML da Δt = 614,123145 s; el prototipo usa 614,123 s.

| Pasada | Hora en la tesela TUK (la de los frentes) | Vista sobre los frentes (cenit / acimut del satélite) | Cobertura del bbox |
|---|---|---|---|
| S2B | 11:10:10,996 UTC | 11,6° desde el ESE (111°) | 44 % este |
| S2A | 11:20:25,119 UTC | 5,5° desde el O (266°) | 100 % |

- **Δt = 614,1 s en TUK**, donde caen todos los frentes de la zona común. En las otras teselas es de 612,6–613,4 s.
- Como no conocemos la hora exacta de cada línea, la incertidumbre es de ±1 s, un 0,2 % de Δt. Es despreciable frente a la del desplazamiento.
- Los ángulos salen de las rejillas de B12 del gránulo, en el centro de los frentes. El sol está a 25–26° de cenit y 137–141° de acimut, así que S2B mira casi desde el lado del sol.
- **La "10:56" de EMS es el inicio del *datatake* de S2B** (`GS2B_20260726T105619`). Confirma que EMS delineó el 26 jul sobre S2B, como dedujo R09 por la huella.

## 2. Corregistro y paralaje

- **Las dos pasadas cuadran a 0,07 px.**
  - Medido con correlación de fase en 851 ventanas de 128 px lejos del fuego, con ventana de Hann: sin ella, el subpíxel se sesga hacia 0, como comprueba una prueba.
  - S2A está 0,06 px al oeste y 0,04 px al norte de S2B, 1,4 m en total, con una MAD de 0,02 px.
  - El desfase no depende de la columna, la fila, la cota ni el relieve: menos de 0,02 px por σ de cada una.
  - Con 13 ventanas (0,3 s) sale lo mismo ±0,02 px.
  - ESA especifica ≤ 0,3 px (2σ) entre fechas.
  - El método descuenta este desfase al muestrear S2A.
- **Lo que está por encima del suelo no queda corregistrado.**
  - Por la geometría de la tabla anterior, un objeto a altura h aparece en S2A desplazado 0,295·h hacia el este (0,287·h al E y 0,068·h al S) respecto a S2B.
  - Un humo a 2 km de altura se desplaza ~590 m (30 px): no sirve para corregistrar ni para medir el viento sin corregirlo (ver R06).
  - En las llamas, el término de orientación del ajuste (§4) es compatible con 0 a partir de B12 = 0,35, y como mucho de 0,3 px. Eso acota la altura efectiva de la emisión a ~20 m.
  - Con B12 = 0,25 sale +0,17 px [+0,03, +0,30] hacia el este, el sentido que predice el paralaje (~12 m de altura).

## 3. Método

1. **Fuego activo en cada pasada**, con la regla del benchmark sobre B12 y B8A (R01).
2. **Puntos del frente.** Son los píxeles del borde de la máscara de t1 (S2B), con la normal exterior de su distancia con signo suavizada (σ = 2 px). Se clasifican por lo que hay a 3–5 px por fuera:
   - **vegetación** (NBR > 0,05): borde de ataque, el que se mide;
   - **agua**: no puede avanzar, sirve de control;
   - **quemado**: borde de cola o interior, se descarta.
3. **Perfiles de B12** a lo largo de la normal, cada 0,25 px desde 6 px dentro hasta 15 px fuera, en t1 y t2, con interpolación bilineal.
4. **Borde = cruce del umbral T**, interpolado.
   - En t1, la franja más cercana al píxel de borde.
   - En t2, la primera franja que aparece recorriendo hacia fuera desde 4 px por detrás del borde de t1. Se descarta si su cruce exterior queda a más de 12 px por delante.
   - Así no se pierde una cabeza rápida cuya llama sea más estrecha que su avance. La primera versión la perdía; lo detecta una prueba.
5. **Desplazamiento = borde(t2) − borde(t1)**, en px. Velocidad = px · 20 m / 614 s, es decir, **1 px = 1,95 m/min**.
6. **Agregación**:
   - mediana conjunta e IC 95 % remuestreando los 33 tramos enteros; los puntos vecinos no son independientes;
   - mediana por tramo, con IC 95 % remuestreando celdas de 5×5 px;
   - ajuste robusto (Huber) de `d = d0 + e·sin(az) + n·cos(az)`, con IC remuestreando tramos enteros. `d0` es el avance medio y `(e, n)` un desplazamiento rígido que depende de hacia dónde mira el frente (paralaje o corregistro).
7. **Varios umbrales, T = 0,25–1,0.** Un avance real da lo mismo en todos; un cambio de intensidad mueve más los umbrales bajos.

**Comprobado con datos sintéticos** (18 pruebas, `test_velocidad.py`):

- recupera avances radiales de 0, 0,5, 1,5 y 3 px con error < 0,15 px para T = 0,35–0,75;
- una traslación pura de 2 px va al término de orientación y no a `d0`;
- descuenta un desfase de corregistro conocido;
- recupera el avance de 5 px de una llama de 2 px de ancho.

## 4. Resultados del 26 jul, 11:10:11 → 11:20:25 UTC

**Fuego activo en la zona común**: 5.189 px en S2B y 4.861 en S2A, 4.133 en ambas (207 y 194 ha de píxeles). Puntos de borde: 648 de ataque, 36 contra agua, 1.056 contra lo quemado y 269 dudosos.

**Borde de ataque** (vegetación fuera), por umbral:

| B12 = T | Puntos | Mediana (px) [IC 95 %] | m/min | p10 … p90 (px) | Ajuste `d0` (px) [IC 95 %] | Ajuste, hacia el E (px) |
|---|---|---|---|---|---|---|
| 0,25 | 602 | −0,13 [−0,27, −0,03] | −0,26 | −0,89 … +0,97 | −0,11 [−0,28, +0,01] | +0,17 [+0,03, +0,30] |
| 0,35 | 634 | −0,12 [−0,31, +0,00] | −0,23 | −1,02 … +1,05 | −0,12 [−0,29, +0,00] | +0,12 [−0,07, +0,26] |
| **0,5** | **594** | **−0,09 [−0,30, +0,04]** | **−0,18** | −1,10 … +1,10 | −0,08 [−0,29, +0,02] | +0,14 [−0,11, +0,31] |
| 0,75 | 518 | −0,04 [−0,32, +0,08] | −0,07 | −1,34 … +1,21 | −0,04 [−0,26, +0,09] | +0,08 [−0,17, +0,27] |
| 1,0 | 447 | −0,01 [−0,24, +0,11] | −0,01 | −1,28 … +1,24 | −0,04 [−0,21, +0,17] | −0,01 [−0,26, +0,26] |

**Controles** (lo que mide el método donde no hay avance):

| Control | Puntos | Mediana (px) | Dispersión |
|---|---|---|---|
| Borde de fuego contra agua (orilla oeste del embalse), B12 = 0,5 | 34 | −0,33 [−0,49, −0,21] | p10 −0,71, p90 +0,50 |
| Ídem con B12 = 0,25 / 0,35 / 0,75 / 1,0 | 36 / 36 / 22 / 19 | −0,20 / −0,23 / −0,29 / −0,18 | |
| Bordes de cicatriz lejos del fuego (NBR = 0) | 8.098 | −0,14 | MAD 0,15; p10 −0,71, p90 +0,10 |

**Por tramos** (B12 = 0,5). La última columna es cuánto avanzó EMS desde ese tramo hasta el día siguiente: el máximo de la distancia de lo nuevo en la delineación del 27 jul 11:32 (WorldView-2) a la del 26 jul.

| Tramo (fila, col) | Zona | Puntos | Mira hacia | Mediana (px) [IC 95 %] | m/min | Máx (px) | Hasta el 27 jul |
|---|---|---|---|---|---|---|---|
| (1207, 2374) | C | 134 | NNE (25°) | +0,16 [+0,03, +0,38] | **+0,3** | +5,0 | 0,16 km (4 ha) |
| (1016, 2581) | A | 103 | NE (40°) | −0,01 [−0,54, +0,31] | 0,0 | +2,4 | 2,1 km (6 ha) |
| (1146, 2473) | C | 64 | E (88°) | −0,26 [−0,45, −0,01] | −0,5 | +1,7 | 0 |
| (1565, 2502) | D | 34 | NNO (339°) | −0,03 [−0,26, +0,39] | −0,1 | +1,4 | 1,5 km (89 ha) |
| (1059, 2612) | A | 24 | SE (146°) | −0,05 [−1,40, +0,99] | −0,1 | +3,7 | 2,1 km (6 ha) |
| (975, 2483) | A | 22 | NO (323°) | −0,46 [−0,79, +0,01] | −0,9 | +1,2 | 0 |
| (1227, 2639) | B | 21 | SSO (211°) | +0,27 [−0,24, +0,87] | +0,5 | +2,2 | 0,04 km (2 ha) |
| (1580, 2524) | D | 21 | NE (53°) | −0,14 [−0,28, +0,00] | −0,3 | +0,5 | 1,5 km (71 ha) |
| (1162, 2683) | B | 18 | NE (43°) | +0,34 [−0,10, +0,55] | +0,7 | +1,7 | 0,75 km (49 ha) |
| (1068, 2367) | junto a C | 16 | NO (308°) | −1,05 [−1,50, −0,67] | **−2,1** | −0,4 | 0 |

**Grupos de fuego que aparecen o desaparecen.** En S2A aparecen 11 grupos sin fuego de S2B a menos de 60 m, y desaparecen 12.

- 9 de los nuevos están dentro del perímetro de las 11:10, sobre lo ya quemado (NBR −0,07 a −0,35): son reavivaciones. Cuatro de ellos están a 4–15 km del frente, en cicatrices de días anteriores.
- 1 está en vegetación sin quemar (NBR +0,07): 5 px a 160 m del fuego más cercano, junto a la orilla norte del embalse. Es un **posible foco secundario** prendido en esos 10 minutos.
- 1 está en un mosaico humeante medio quemado, a 330 m, y es dudoso.

**Frentes superpuestos** (contornos de B12 = 0,5; azul S2B, naranja S2A):

| | |
|---|---|
| ![A](../prototipos/r2-velocidad/figuras/frente_A.png) | ![B](../prototipos/r2-velocidad/figuras/frente_B.png) |
| ![C](../prototipos/r2-velocidad/figuras/frente_C.png) | ![D](../prototipos/r2-velocidad/figuras/frente_D.png) |

### Cómo leerlo

1. **No hay avance medible en conjunto.** `d0` está entre −0,12 y −0,04 px según el umbral, con IC que incluyen o rozan el 0. El límite superior del IC es de +0,17 px como mucho, unos 0,3 m/min.
2. **El sesgo negativo no es un retroceso.** Los bordes contra el agua, que no pueden moverse, dan −0,2 a −0,3 px, el mismo orden que el borde de ataque. Si se descuenta ese sesgo umbral a umbral, el avance medio queda en +0,07 a +0,25 px: **0,1–0,5 m/min, por debajo de ~1 m/min con cualquier lectura**.
3. **El ruido es el fuego, no la geometría.** Los bordes estáticos de cicatriz se mueven 0,15 px (MAD). El borde del fuego se mueve ±1,1 px (p10–p90), siete veces más, y de forma simétrica. En 10 minutos unas llamas se avivan y otras se apagan.
4. **Lo único claramente vivo** es el frente largo al suroeste del embalse (C), con +0,16 px. Es un flanco: mira al NNE con viento del NO. El tramo (1068, 2367) se apaga.
5. **Casi todos los bordes activos miran al N, NE o NO**: flancos y colas respecto al viento del NO, que empuja hacia el SE. El único tramo que mira a sotavento (SE, 24 puntos) da −0,1 m/min con un IC muy ancho (de −2,7 a +1,9 m/min): no se puede decir si avanzaba.

## 5. Por qué S2A ve el fuego más débil

- En los 16 grupos de fuego mayores de la zona común, los píxeles con B12 > 1,5 (saturados) pasan de 852 en S2B a 600 en S2A (−30 %). La suma de B12 baja un 9 % y los píxeles de fuego un 6 %.
- Pasa en casi todos los grupos a la vez. Por eso no parece un cambio real del fuego en 10 minutos, aunque no lo podemos descartar.
- **La candidata principal es la geometría de vista**: S2B mira a 11,6° desde el lado del sol y S2A a 5,5° desde el contrario.
  - Las llamas tienen altura, y una vista más oblicua ve más superficie de llama.
  - El mismo efecto direccional aparece en el suelo. Con la SWIR lineal ×2,5, B12 satura (ρ ≥ 0,4) en 106.359 px de S2B y solo en 24.728 de S2A, casi todos suelo claro.
- **Consecuencia para R02**: el borde se mueve 0,2–0,3 px hacia dentro sin que el fuego retroceda. Por eso los umbrales altos (0,5–1,0) dan medidas más limpias que el 0,25.
- **Consecuencia para R03** (intensidad): comparar la potencia del fuego entre dos pasadas de distinta geometría tiene un sesgo de este orden.

## 6. Contraste con la literatura, con EMS y con el día

**Viento.** Open-Meteo Best Match (selección por defecto de la API), en el punto de malla 40,39° N, 4,31° O:

| Día y hora (UTC) | Viento a 10 m | Rachas | T / HR |
|---|---|---|---|
| 24 jul, 11–16 | 17–24 km/h del SO (222–227°) | 40–53 km/h | 30–31 °C / 13–16 % |
| 25 jul, 9–15 | 15–18 km/h del NO (311–330°) | 38–41 km/h | 22–26 °C / 28–45 % |
| **26 jul, 11** | **10 km/h del NO (323°)** | 29 km/h | 27 °C / 26 % |

**Valores de referencia** (recopilados por el agente investigador; el 23 y el 26 jul de CLM los he comprobado en el PDF):

| Fuente | Velocidad | Condiciones |
|---|---|---|
| Regla del 10 % (Cruz y Alexander, 2019) | ROS ≈ 0,10·U10. A 10 km/h serían ~17 m/min | Carreras de 1–3 h de incendios intensos. **Sobrestima mucho con viento < 30 km/h y humedad del combustible fino > 7,5 % (MAPE 122 %)** |
| *Pinus pinaster*, quemas experimentales (Fernandes et al., 2002) | Cabeza 0,25–13,9; **cola 0,06–0,6**; cabeza/cola ≈ 15 | 94 parcelas, viento a 1,7 m de 1–23 km/h |
| Matorral, incendios (Anderson et al., 2015) | 5–100 (media 29) | 32 incendios de Australia, Nueva Zelanda y Portugal |
| Grandes incendios de Portugal 2015–2021 (Benali et al., 2023) | Mediana 5,7, media 12,4, máximo 148 | Medias entre polígonos separados ~3 h |
| Carreras máximas en España (Duane et al., 2024) | 26–144 | Isocronas por GPS; Cortes de Pallás 2012: 66 |
| **Este incendio: Almorox, 22 jul** (boletín UNAP de CLM, 23 jul) | **Vp máx 45 m/min** | Viento WSW, interfaz urbano-forestal, focos secundarios masivos |
| Este incendio: Burgohondo, 23 jul (prensa, EFE) | 3 km en 40 min ≈ 75 m/min | Rachas de 50 km/h; sin comprobar en la fuente original |
| Boletín UNAP de CLM, 26 jul | — | "Día de transición", "vientos flojos de procedencia N" (región CLM) |

**Evolución diaria de EMS** (AOI03, La Atalaya). Las horas son las de la imagen de cada delineación. El avance es la distancia de lo nuevo a lo anterior:

| Intervalo | Horas | Área nueva | Avance máx. (p95) | Media en el intervalo |
|---|---|---|---|---|
| 24 jul 11:20 (S2C) → 25 jul 10:28 (SPOT) | 23,1 | 11.625 ha | 12,7 km (9,2) | 9,2 m/min (6,7) |
| 25 jul 10:28 → 26 jul 11:10 (S2B) | 24,7 | 7.946 ha | 6,3 km (4,3) | 4,3 m/min (2,9) |
| 26 jul 11:10 → 27 jul 11:32 (WorldView-2) | 24,4 | 10.503 ha | 7,7 km (6,0) | 5,3 m/min (4,1) |
| 27 jul 11:32 → 28 jul 10:54 (SPOT) | 23,4 | 11.557 ha | 7,3 km (2,0) | 5,2 m/min (1,4) |

**Lectura conjunta.**

- El 26 jul a las 11:10–11:20 UTC (13:10–13:20 hora peninsular), lo que ardía en la zona común eran flancos y colas: bordes que miran al NNE, NE y NO con viento del NO.
- Su velocidad medida (< 1 m/min) cae en el rango de los fuegos de cola en pinar (0,06–0,6 m/min) y muy por debajo de una cabeza.
- La regla del 10 % (~17 m/min) no aplica: no había cabezas activas en esa zona, y con 10 km/h de viento la propia regla sobrestima.
- Las carreras del incendio fueron de decenas de m/min (45 m/min en Almorox el 22 jul). Las medias diarias de EMS (4–9 m/min en 24 h) son una cota inferior de esas carreras, que se concentran en las horas de la tarde.
- Del 26 al 27 jul, 9.292 de las 10.515 ha nuevas fueron en el oeste, que la pasada de S2B no cubre. En la zona común, los tramos del sur (D) avanzaron ~1,5 km después de las 11:20; otros tramos ya no se movieron.
- La medida a 10 minutos y la diaria cuentan, por tanto, lo mismo: el frente medido estaba quieto a mediodía y la carrera llegó después y en otra zona.

**Trabajos previos.**

- No hemos encontrado ninguna velocidad publicada a partir de un par Sentinel-2A/2B a 10 minutos.
- Lo más cercano es Ruecker et al. (2021), con Sentinel-2 + VIIRS separados horas. Usa vectores normales al frente y reporta cuantiles; en sabana da medias de 4 m/min y hasta 17.
- También el TIR aerotransportado a 5–10 minutos (Stow et al., 2014 y 2019: medianas de 8–11 m/min en California, según sus resúmenes).
- Johnston et al. (2018) muestran que el método de medida cambia mucho la velocidad, y que ignorar la dirección de avance da errores grandes. Por eso medimos a lo largo de la normal y separamos ataque, cola y agua.

## 7. MTG-FCI: la serie del 23 al 30 jul

- **No sirve para los 10 minutos.** FCI ve España a ~1 × 1,5 km cada 10 minutos: un píxel en 10 minutos son 100–150 m/min. Sirve para la curva de crecimiento a escala horaria, la hora de las carreras y la potencia radiativa (FRP).
- **FCI-FireDyn** (arXiv 2510.26677, Paugam et al., 2025) reconstruye tiempos de llegada y vectores de velocidad a 175 m cada 2 min desde FCI. Solo se ha publicado para tres incendios (Aveiro 2024, Varnavas 2024, Ribaute 2025), sin código ni datos descargables: solo un visor web en UPC-CERTEC. **No incluye este incendio.**
- **LSA SAF MTG FRP-PIXEL** (LSA-509): en demostración desde el 1 oct 2025, con reproceso desde el 1 ene 2025.
  - Contenido: 10 minutos, lista de píxeles de fuego con FRP, latitud y longitud corregidas de paralaje y **hora de adquisición por píxel**.
  - Requiere un registro gratuito en `datalsasaf.lsasvcs.ipma.pt`; el índice de ficheros es público.
  - Para el 23–30 jul hay 1.130 de 1.152 ficheros (2 GB). Falta el 23 jul de 14:40 a 17:40 UTC, justo la carrera de Burgohondo. **El 26 jul está completo: 144 ficheros, comprobado en el índice.**
- **EUMETSAT, "Active Fire Monitoring" de MTG** (`EO:EUM:DAT:0682`, desde el 3 jul 2025): clase y probabilidad de fuego sin FRP, 1.151 productos (~1,2 GB) del 23 al 30 jul. Sirve para cubrir el hueco del 23 jul. Se descarga con cuenta y `eumdac`.
- **Vía sin cuenta, comprobada en R15**: el WMS de [EUMETView](https://view.eumetsat.int/geoserver/wms) admite `GetFeatureInfo` sobre `mtg_fd:frp`, con `TIME` cada 10 min. Para el bbox del incendio devolvió 11 detecciones y 725,46 MW el 26 jul a las 11:18:41 UTC (barrido nominal 11:10); el 24 jul, 55 y 9.945,93 MW. Se puede precalcular la serie con `research/prototipos/r3-intensidad/frp_externa.py`, sin registro ni descargar L1c.
- **Advertencias de R03**: el 26 jul, MTG da unas 4–6 veces menos FRP que SLSTR y VIIRS; no debe tratarse como referencia intercambiable. R03 encontró franjas ausentes el 24 jul de 12:40 a 15:30 UTC. En la revisión, esas consultas devolvieron un error WMS; a las 13:10 la respuesta dice «No nearest match found on mtg_fd:frp for time dimension». Eso no demuestra ausencia de fuego. Hay que conservar los huecos y comprobar las horas de adquisición, no rellenarlos con cero. El registro en LSA SAF queda como alternativa, no como requisito.

## 8. Qué significa para el reto

- **Escenarios 2 y 4.** La imagen del reto es una sola fecha. Para medir velocidad hace falta la otra pasada, que es un dato público.
- **Cuándo hay par.** Solo si la imagen del reto es de un día con S2B (traza este, ~11:10) y S2A (traza oeste, ~11:20) y el fuego cae en la franja común de ~83 km.
  - Si la imagen es la del 24 jul (S2C a las 11:20, la candidata), ese día no hay par. Solo cabe la velocidad media entre días (EMS o Sentinel-2 del 24 al 26 jul) o MTG-FCI.
- **Desde PNG.** Si la segunda pasada se descarga como la SWIR por defecto de Copernicus Browser (`HighlightCompressVisualizer`, R01), la medida sale igual que con bandas: −0,08 px [−0,29, +0,03] frente a −0,09 con B12 = 0,5. Está simulado con el render de R01, sin JPEG.
  - **No vale una SWIR lineal ×2,5** como los `swir.png` de nuestras escenas. Satura en ρ = 0,4, y la regla de R01, que toma el 255 como semilla, marca 105.140 px de fuego en S2B frente a 5.189.
  - Si los datos públicos se permiten, lo más sencillo es bajar las bandas de las dos pasadas del STAC.
- **Coste.** Fuego en las dos pasadas, 0,8 s; frente, perfiles y desplazamiento, 1,8 s (2.009 puntos); corregistro con 13 ventanas, 0,3 s. **~3 s por par sin contar la lectura de las bandas**, medido en un portátil de 8 núcleos con otras sesiones corriendo. El corregistro con 851 ventanas, el del experimento, tarda 15–20 s y no aporta nada a la medida.
- **Cómo enseñarlo.**
  - Los dos contornos superpuestos y una etiqueta por tramo ("parado", "+0,3 m/min ± 0,3"), con su incertidumbre.
  - Nunca una cifra única sin intervalo.
  - Y el contexto: viento, hora y avance diario de EMS.
  - El mensaje honesto: "a las 13:10 este frente estaba detenido; la carrera vino por la tarde y por el oeste".

## 9. Cómo reproducirlo

Desde la raíz del repo, con `data/external/` regenerado (ver `docs/preparacion.md` §4):

```bash
# Pruebas sintéticas (~30 s)
uv run --with pytest --with-requirements research/prototipos/r2-velocidad/velocidad.py \
    pytest research/prototipos/r2-velocidad
# Experimento completo: horas, corregistro, desplazamientos, controles, PNG y EMS (~2-5 min)
uv run research/prototipos/r2-velocidad/velocidad.py
# Figuras (usa el corregistro de resultados.json)
uv run research/prototipos/r2-velocidad/figura.py
```

El control de cicatriz corregido en R15 se recalcula por separado con `uv run research/prototipos/r2-velocidad/recalcular_revision.py`.

El contraste de tiempos XML, paralaje y dos barridos de FRP se reproduce con `uv run research/prototipos/r2-velocidad/comprobar_fuentes.py` (requiere red).

`velocidad.py` deja el detalle en [`resultados.json`](../prototipos/r2-velocidad/resultados.json). El viento es de la API de archivo de Open-Meteo, con su modelo por defecto Best Match (`archive-api.open-meteo.com/v1/archive?latitude=40.36&longitude=-4.37&start_date=2026-07-24&end_date=2026-07-26&hourly=wind_speed_10m,wind_direction_10m,wind_gusts_10m,temperature_2m,relative_humidity_2m`).

## 10. Límites

- **Una sola pareja y solo el 44 % este del incendio.** El oeste (Ávila), donde estuvo el grueso del avance del 26 al 27 jul, no tiene segunda pasada. No hemos visto una cabeza activa en el par: el método está probado con cabezas sintéticas, no con una real.
- **El sesgo de intensidad no está corregido, solo acotado.** Lo medimos con los bordes contra agua (34 puntos en un solo sitio) y con varios umbrales. Con una cabeza rápida (> 5 m/min, > 2,5 px) sería irrelevante; con fuegos lentos es del orden de la señal.
- **La causa de que S2A vea el fuego más débil no está comprobada.**
- **El avance hasta el día siguiente es sensible a polígonos sueltos.** EMS cambia de sensor entre fechas (Sentinel-2, SPOT, WorldView). Los máximos de 2,1 km con 6 ha nuevas pueden ser franjas finas o diferencias de delineación, no carreras.
- **El viento es de Open-Meteo Best Match**, que combina modelos y usa una malla de unos 9 km en esta consulta; no es una estación ni viento local. No se fijó ERA5: con `models=era5`, el 26 jul a las 11 UTC se obtienen 2,7 km/h del NE (58°), frente a 10,4 km/h del NO (323°) en Best Match. La lectura como flancos y colas depende del viento elegido.
- **El posible foco secundario** se basa en 5 píxeles y en un NBR de +0,07. Puede ser también una isla sin quemar que se enciende.
- **La SWIR por defecto de Copernicus Browser está simulada**, sin JPEG, reproyección ni remuestreo de la descarga real. R01 mide que el JPEG degrada la regla de fuego (IoU 0,44–0,82).
- **MTG-FCI: se han consultado dos barridos por el WMS anónimo**, no la serie completa ni los ficheros LSA SAF. Los recuentos de su archivo proceden de la investigación original; no garantizan que cada barrido de EUMETView tenga datos utilizables.

## Fuentes

- ESA SentiWiki, misión Sentinel-2: campaña extendida de S2A, especificaciones de geolocalización y corregistro. https://sentiwiki.copernicus.eu/web/s2-mission
- Metadatos de los gránulos L2A (`metadata.xml` = `MTD_TL.xml`) en Earth Search, p. ej. https://e84-earth-search-sentinel-data.s3.us-west-2.amazonaws.com/sentinel-2-c1-l2a/30/T/UK/2026/7/S2B_T30TUK_20260726T110336_L2A/metadata.xml
- Copernicus EMS, EMSR900: delineaciones AOI03 M0–M4 y tabla `source` de cada producto (`data/external/ems-emsr900/`).
- Junta de Castilla-La Mancha, UNAP, Boletín de riesgo por incendio forestal, 23 y 26 jul 2026. https://infocam.castillalamancha.es/sites/default/files/2026-07/20260723_Boletin_UNAP.pdf y `.../20260726_Boletin_UNAP.pdf`
- Open-Meteo, API de archivo y selección de modelos (Best Match por defecto). https://open-meteo.com/en/docs/historical-weather-api
- Cruz, M. G. y Alexander, M. E. (2019). The 10% wind speed rule of thumb for estimating a wildfire's forward rate of spread in forests and shrublands. *Annals of Forest Science* 76:44. doi:10.1007/s13595-019-0829-8
- Fernandes, P. M., Botelho, H. S. y Loureiro, C. (2002). Models for the sustained ignition and behaviour of low-to-moderately intense fires in maritime pine stands. En Viegas (ed.), *Forest Fire Research & Wildland Fire Safety*, Millpress.
- Anderson, W. R. et al. (2015). A generic, empirical-based model for predicting rate of fire spread in shrublands. *International Journal of Wildland Fire* 24:443. doi:10.1071/WF14130
- Benali, A. et al. (2023). A fire spread database for Portuguese wildfires (2015–2021). *Earth System Science Data* 15:3791. doi:10.5194/essd-15-3791-2023
- Duane, A. et al. (2024). *Journal of Environmental Informatics* 44:87. doi:10.3808/jei.202400526
- Ruecker, G. et al. (2021). *Fire* 4:65. doi:10.3390/fire4040065
- Johnston, J. M. et al. (2018). Flame-front rate of spread estimates for moderate scale experimental fires are strongly influenced by measurement approach. *Fire* 1:16. doi:10.3390/fire1010016
- Stow, D. et al. (2014). *Remote Sensing Letters* 5:803. doi:10.1080/2150704X.2014.967882; Stow, D. et al. (2019). *International Journal of Remote Sensing* 40:4876. doi:10.1080/01431161.2019.1574995
- Paugam, R. et al. (2025). FCI-FireDyn. arXiv:2510.26677. https://arxiv.org/abs/2510.26677
- LSA SAF, MTG Fire Radiative Power (LSA-509), productos y archivo. https://lsa-saf.eumetsat.int/en/data/products/fire-products/ y https://datalsasaf.lsasvcs.ipma.pt/PRODUCTS/MTG/MTFRPPixel/NATIVE/
- EUMETSAT, Active Fire Monitoring – MTG – 0 degree (`EO:EUM:DAT:0682`). https://api.eumetsat.int/data/browse/1.0.0/collections/EO:EUM:DAT:0682
