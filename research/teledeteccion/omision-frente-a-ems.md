# Lo que falta frente a EMS (R23)

R23. Investigación de la noche del 14 al 15 oct 2026, sin nadie delante. [Prototipo, pruebas y JSON](../prototipos/r23-omision/).

## En corto

- **Lo que falta es quemado de verdad, pero de severidad baja.** El 8 ago, el 89 % de lo que falta el 24 jul y el 95 % de lo que falta el 26 jul ha bajado su NBR en 0,1 o más desde el 16 jul. Fuera de EMS solo baja así el 1,8 % y el 0,7 %. Pero solo el 17–18 % llega a NBR < −0,1, nuestro umbral (§3).
- **Dónde falta**, con `png-lineal` a 20 m:
  - el 24 jul (940 ha): en el borde, 463 ha; arbolado con NBR ≥ 0 de una sola fecha, 236 ha; bajo el humo, 184 ha;
  - el 26 jul (1.452 ha): bajo el humo, 937 ha; en el borde, 493 ha;
  - el 23 jul, fuera de muestra (157 ha): en el borde, 128 ha (§2).
- **Con solo las dos imágenes se recupera poco, y sobre todo en el borde.** La mejor regla es `recuperar_borde`: añade por fuera del borde de los trozos de ≥ 30 ha el píxel que, según su NBR, está quemado en más de la mitad. Nunca quita nada (§4–§5).
- **Lo que gana `recuperar_borde`** (el 23 jul premia cualquier regla que añada; el coste lo miden las demás filas):
  - en muestra, +0,006 a +0,012 de IoU en las 8 filas (24 y 26 jul, 4 formatos), por debajo del ruido de 0,03 de R09;
  - el 23 jul, fuera de muestra con verdad de la misma adquisición, +0,037 a +0,039 en los 4 formatos: el PNG pasa de 0,717 a 0,754;
  - el 29 jul y el 2 y el 8 ago, un 2,5–2,9 % más del quemado de EMS, con ≤ 48 ha añadidas lejos de EMS por fila; en Tres Cantos, un 1,0–1,7 % más de EFFIS.
- **Lo que cuesta:**
  - el control del 16 jul crece un 2,9 % en PNG, un 4,6 % en JPEG y un 6,0 % a 60 m;
  - en PNG ya sobreestimamos el área el 24 y el 26 jul, y la regla empeora ese error 2–3 puntos (hasta +9,5 % el 26 jul); en JPEG y el 23 jul lo mejora;
  - tarda 0,35 s a 20 m sobre la escena entera del 24 jul (máquina compartida).
- **Se descartan:** la histéresis hacia fuera, el contraste local, rellenar huecos y el subpíxel que también quita. Este último pierde el 1,1–2,0 % del quemado de EMS fuera de muestra (§4).
- **El humo no se puede validar.** Crecer bajo el humo hasta 200 m gana +0,005 a +0,007 en PNG en muestra. Pero ninguna escena fuera de muestra tiene humo: ni el 23 jul ni las posteriores al 26 (§4).
- **Recomendación:** que R24 pase `recuperar_borde` por sus escenas nuevas antes de meterla en F1. Lo que añade va como «posible». El humo y el arbolado poco quemado necesitan la previa, es decir, el escenario 2 (§6).

## 1. Cómo se ha medido

- **El análisis** es el de F1 de hoy, como el jueves: `load` de las dos imágenes con la escala dada y los detectores del registro (fuego activo → área quemada → humo). Las reglas actúan sobre la máscara final del área quemada, con el cierre de 40 m incluido. Base común: [comun.py](../prototipos/r23-omision/comun.py).
- **Los casos** salen de `scripts/generar_casos.py` en `data/external/r23-casos/`. El 26 jul sale de la S2B, la adquisición de EMS, y no de la S2A de los casos antiguos.
- **Los formatos:**
  - `png-lineal` y `cb-por-defecto` (PNG), a 20 m;
  - `jpg`: el caso `cb-por-defecto-jpg`, a 20 m;
  - `60m`: el caso `cb-por-defecto-60m`, con medias de 3×3 a 60 m.
- **La verdad:**

  | Fecha | Uso | Verdad | Qué se mide |
  | --- | --- | --- | --- |
  | 24 y 26 jul | En muestra | EMS de la misma adquisición: `AOI03_DEL_M0`; `AOI02_DEL_M2` + `AOI03_DEL_M2` | IoU, CE y OE en el dominio de R09 |
  | 23 jul S2A | **Fuera de muestra**, con IoU | `AOI01_DEL_M0` + `AOI02_DEL_M0`, de la misma adquisición, nunca usados para ajustar ([metodologia-operativa.md §1.2](metodologia-operativa.md)) | IoU, CE y OE |
  | 29 jul, 2 y 8 ago | Fuera de muestra | Como R05: la unión de todo `observedEventA` de EMSR900. Lejos de EMS = a más de 100 m de toda área quemada o zona no analizada | Quemado de EMS que se gana y ha añadidas lejos de EMS |
  | Tres Cantos 13 ago 2025 | Fuera de muestra | EFFIS 2025; lejos = a más de 100 m | Igual |
  | 16 jul | Control | El incendio aún no ha empezado | Cuánto crece el área quemada |

- **El criterio de R05** (no perder más del 1 % del quemado de EMS fuera de muestra) solo afecta a las reglas que quitan. Las que solo añaden no pierden nada. A ellas se les pide lo contrario: ganar IoU en muestra y fuera, y no añadir mucho lejos de EMS ni en el control.
- **Ruido.** Diferencias de IoU < 0,03 son ruido según R09. Una regla que gana menos en muestra solo cuenta si gana siempre y no cuesta.

## 2. Dónde y por qué falta

Cada píxel de lo que falta (verdad de EMS sin marcar, en el dominio) va a la primera causa que cumple, en este orden. Las capas de diagnóstico (previa, relieve, WorldCover) solo sirven para repartir; ninguna regla las usa. [reparto.py](../prototipos/r23-omision/reparto.py), [reparto.json](../prototipos/r23-omision/reparto.json).

1. **Humo**: bajo la capa `smoke` de F1.
2. **Borde**: a ≤ 40 m del borde de EMS (a 60 m/px, un píxel).
3. **Cadena**: el NBR lo marcaba y la limpieza de F1 (carbón o cercanía) lo quitó.
4. **Oscuro**: NBR < −0,1 con B8A + B12 < 0,1.
5. **Sin cambio**: dNBR < 0,1 frente al 16 jul (isla sin quemar).
6. **Severidad baja**: NBR de la imagen entre −0,1 y 0.
7. **Sombra**: cos(i) < 0,6.
8. **Resto**: NBR ≥ 0 con dNBR ≥ 0,1, es decir, quemado que el NBR de una fecha no ve.

| Fecha | Formato | Falta ha | Humo | Borde | Cadena | Sin cambio | Severidad baja | Sombra | Resto | Sobra ha (en la franja de 40 m) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 24 jul | png-lineal | 940,2 | 184,2 | 463,3 | 4,6 | 1,5 | 46,4 | 4,5 | 235,6 | 1.250,4 (871,3) |
| 24 jul | cb-por-defecto | 912,9 | 184,8 | 442,4 | 0,2 | 1,5 | 45,3 | 4,5 | 234,2 | 1.265,9 (884,7) |
| 24 jul | jpg | 1.333,5 | 285,2 | 634,0 | 0,2 | 1,4 | 136,1 | 6,0 | 270,6 | 1.038,6 (757,4) |
| 24 jul | 60m | 999,7 | 204,8 | 427,3 | 0,0 | 0,0 | 91,4 | 5,4 | 270,7 | 1.153,4 (829,8) |
| 26 jul | png-lineal | 1.452,4 | 937,2 | 493,3 | 0,0 | 0,1 | 10,5 | 0,0 | 11,4 | 2.638,0 (2.308,9) |
| 26 jul | cb-por-defecto | 1.477,4 | 950,9 | 504,4 | 0,0 | 0,1 | 10,6 | 0,0 | 11,4 | 2.593,6 (2.281,2) |
| 26 jul | jpg | 2.738,8 | 1.391,7 | 1.261,9 | 0,0 | 0,1 | 65,6 | 0,0 | 19,5 | 1.698,8 (1.539,2) |
| 26 jul | 60m | 1.868,4 | 1.094,8 | 694,8 | 0,0 | 0,4 | 55,4 | 0,0 | 23,0 | 2.232,7 (1.906,9) |
| 23 jul | png-lineal | 156,6 | 0,0 | 128,3 | 0,0 | 0,1 | 23,1 | 0,0 | 5,1 | 47,6 (29,7) |
| 23 jul | jpg | 247,7 | 0,0 | 188,9 | 0,0 | 0,1 | 54,6 | 0,0 | 4,2 | 33,4 (12,6) |
| 23 jul | 60m | 202,7 | 0,0 | 151,9 | 0,0 | 0,4 | 43,2 | 0,0 | 7,2 | 22,3 (19,1) |

Lo que se ve:

- **La cadena de F1 casi no quita quemado de EMS.** El carbón y la cercanía se llevan ≤ 4,6 ha. Sombra, agua y oscuro tampoco pesan.
- **El borde es la causa común a todas las fechas.** Es casi todo arbolado: 401 de 463 ha el 24 jul.
- **El 24 jul, el «resto» es casi todo un solo bloque de 242,5 ha de arbolado**, a 1,6 km del fuego activo y fuera del humo. Su NBR de la imagen es 0,29 (mediana), como el de un bosque sano, pero su dNBR es 0,23. Es un fuego de superficie o una copa chamuscada: el NBR de una fecha no lo ve.
- **El 26 jul, el humo tapa el 65 % de lo que falta.** Bajo el humo, lo que falta tiene NBR entre −0,1 y 0,2, igual en las bandas en bruto que en el PNG: no es cosa del render. Es suelo poco quemado, o el aerosol, que sube algo el NIR.
- **JPEG y 60 m** suben la severidad baja: la compresión y la media emborronan el NBR cerca del umbral.
- **Lo que sobra en la franja del 26 jul es de `AOI03_DEL_M2`, no del suavizado de e-GEOS.** Con la misma máscara, AOI02 (e-GEOS, suavizado) tiene 148 ha de sobra y 161 de falta en la franja, IoU 0,82. AOI03 M2 (GMV) tiene 2.160 de sobra y 876 de falta, IoU 0,80, con 1.718 km de perímetro: sus islas de 10 m no las ve nuestra malla de 20 m con el cierre de 40 m. [estilo.py](../prototipos/r23-omision/estilo.py), [estilo.json](../prototipos/r23-omision/estilo.json).

## 3. ¿Era quemado de verdad?

Lo que falta se mira en las bandas en bruto de tres fechas posteriores, ya sin humo (el incendio se estabilizó el 30 jul). Solo se cuentan los píxeles con dato en la fecha posterior y en la previa del 16 jul. Sin ese filtro, el 2 ago deja sin dato 771 de las 940 ha del 24 jul y el NBR 0 del vacío falsea el dNBR. [despues.py](../prototipos/r23-omision/despues.py), [despues.json](../prototipos/r23-omision/despues.json).

Frente al 8 ago, que cubre todo el incendio:

| Lo que falta el… | dNBR ≥ 0,1 | dNBR ≥ 0,27 | NBR < −0,1 el 8 ago |
| --- | --- | --- | --- |
| 24 jul, total (940 ha) | 89,0 % | 65,0 % | 17,3 % |
| — bajo el humo (184 ha) | 99,0 % | 94,7 % | 39,9 % |
| — en el borde (463 ha) | 85,3 % | 55,6 % | 13,0 % |
| — resto (236 ha) | 87,8 % | 56,2 % | 4,2 % |
| 26 jul, total (1.452 ha) | 95,3 % | 50,9 % | 18,2 % |
| — bajo el humo (937 ha) | 94,9 % | 55,0 % | 23,8 % |
| — en el borde (493 ha) | 95,7 % | 42,2 % | 8,2 % |
| Tasa base: fuera de EMS sin marcar, malla del 24 jul | 1,8 % | 0,1 % | 1,0 % |
| Tasa base: fuera de EMS sin marcar, malla del 26 jul | 0,7 % | 0,1 % | 1,1 % |

Con el 29 jul las cifras son parecidas (85,1 y 94,5 % con dNBR ≥ 0,1).

- **EMS acierta: lo que falta está quemado.** La sequía del verano no lo explica: fuera de EMS solo cambia así el 0,7–1,8 %.
- **Pero es de severidad baja o moderada**: una semana después, solo el 17–18 % pasa nuestro umbral de NBR < −0,1. Con una sola imagen, ese quemado se parece al pasto seco y al arbolado claro. Por eso bajar el umbral cuesta tanto (§4).
- **Lo que sobra tampoco es todo error.** Del 24 jul, el 66,5 % de lo que sobra en el dominio sale con dNBR ≥ 0,1 el 8 ago, y el 63,4 %, con NBR < −0,1. Puede ser quemado posterior a la imagen o quemado que EMS no cartografió. Esto es de las investigaciones de falsos positivos; aquí solo se apunta.

## 4. Lo que se ha probado

Todas son funciones puras de [reglas.py](../prototipos/r23-omision/reglas.py), con pruebas sintéticas en [test_reglas.py](../prototipos/r23-omision/test_reglas.py). Solo miran las dos imágenes: el NBR, B8A + B12, el fuego activo, el humo y el dominio. Las distancias van en metros y se pasan a píxeles con la escala.

- **`histeresis_fuera`**: umbral de NBR más suave (−0,08 a 0) junto a lo marcado, hasta 40 m, 100 m o sin límite.
- **`crecer_bajo_humo`**: lo mismo, solo bajo el humo y conectado a lo marcado o al fuego activo.
- **`rellenar_huecos`**: los huecos interiores de lo marcado de hasta 0,5, 2, 10 o 50 ha.
- **`borde_subpixel`**: en el anillo de un píxel alrededor del borde, la fracción de quemado f = (NBR_sin − NBR) / (NBR_sin − NBR_quemado), con las medias locales (ventana de 60 o 100 m) del quemado y del sin quemar lejos del borde. Añade si f ≥ 0,5. En la variante `_quitar` también quita el píxel interior del borde con f < 0,5.
- **`contraste_local`**: lo que cae 0,1–0,2 por debajo del NBR medio del fondo sin quemar a 1 km, junto a lo marcado. Busca el bloque de arbolado poco quemado.
- **`en_trozos_grandes`**: cualquiera de las anteriores, solo alrededor de los trozos de ≥ 1, 10 o 30 ha.

Resumen de las rondas 1–3; la 4 está en §5 ([resumen.py](../prototipos/r23-omision/resumen.py), [resumen.json](../prototipos/r23-omision/resumen.json); cifras de cada fila en `recuperar*_*.json`). «Fuera» suma 20 filas: 23 y 29 jul, 2 y 8 ago y Tres Cantos, en 4 formatos. El control suma sus 4 formatos.

| Regla | Muestra: ΔIoU medio (mín … máx), 8 filas | ΔIoU 24/26 jul `png-lineal` | 23 jul: ΔIoU (mín … máx) | Fuera: + quemado de referencia ha | Fuera: + lejos de EMS ha | Fuera: − referencia, % máx | Control 16 jul: + lejos de EMS ha |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **`subpixel_r100_min30ha` = `recuperar_borde`** | **+0,0072 (+0,006 … +0,012)** | **+0,006 / +0,006** | **+0,037 … +0,039** | **10.964,2** | **180,4** | **0,00** | **87,1** |
| `subpixel_r100_min10ha` | +0,0075 (+0,006 … +0,012) | +0,006 / +0,006 | +0,036 … +0,042 | 11.544,0 | 282,7 | 0,00 | 95,3 |
| `subpixel_r100` (todos los trozos) | +0,0080 (+0,006 … +0,015) | +0,006 / +0,006 | +0,038 … +0,048 | 13.119,6 | 773,6 | 0,00 | 156,4 |
| `subpixel_r100_quitar` | +0,0086 (+0,005 … +0,013) | +0,005 / +0,010 | +0,033 … +0,044 | 13.119,6 | 773,6 | **1,99** | 156,4 |
| `subpixel_r60` | +0,0053 (+0,000 … +0,013) | +0,005 / +0,005 | +0,000 … +0,037 | 8.222,5 | 475,4 | 0,00 | 89,1 |
| `subpixel_r100_min30ha+humo_u+0,00_d200` | +0,0135 (+0,007 … +0,027) | +0,009 / +0,007 | +0,037 … +0,039 | 10.964,2 | 180,4 | 0,00 | 87,1 |
| `humo_u+0,00_d200` | +0,0103 (+0,005 … +0,021) | +0,005 / +0,007 | sin humo | 0,0 | 0,0 | 0,00 | 0,0 |
| `humo_u+0,05_d200` | +0,0125 (+0,006 … +0,023) | +0,009 / +0,006 | sin humo | 0,0 | 0,0 | 0,00 | 0,0 |
| `humo_u+0,05_dinf` | +0,0089 (−0,001 … +0,020) | +0,008 / −0,001 | sin humo | 0,0 | 0,0 | 0,00 | 0,0 |
| `histeresis_u−0,08_d40` | +0,0022 (−0,002 … +0,010) | −0,002 / +0,002 | +0,011 … +0,033 | 5.334,7 | 1.041,9 | 0,00 | 134,9 |
| `histeresis_u−0,05_d40` | +0,0038 (−0,006 … +0,022) | −0,006 / +0,005 | +0,030 … +0,082 | 14.214,8 | 2.952,9 | 0,00 | 355,5 |
| `histeresis_u−0,05_d40_min30ha` | +0,0056 (−0,002 … +0,017) | −0,002 / +0,005 | +0,036 … +0,061 | 11.100,2 | 379,0 | 0,00 | 120,6 |
| `histeresis_u+0,00_dinf` | −0,0277 (−0,049 … +0,005) | −0,049 / −0,027 | +0,051 … +0,136 | 34.914,0 | 23.375,6 | 0,00 | 2.949,8 |
| `huecos_2ha` | +0,0000 (−0,002 … +0,001) | +0,001 / −0,002 | +0,000 … +0,003 | 2.085,6 | 15,6 | 0,00 | 2,9 |
| `huecos_50ha` | −0,0042 (−0,023 … +0,013) | +0,007 / −0,022 | +0,000 … +0,017 | 14.522,8 | 81,8 | 0,00 | 21,2 |
| `contraste_d0,20_m100_min10ha` | −0,0013 (−0,010 … +0,008) | −0,010 / −0,002 | +0,074 … +0,097 | 17.640,4 | 464,2 | 0,00 | 294,8 |
| `contraste_d0,10_minf` | −0,1129 (−0,161 … −0,063) | −0,158 / −0,096 | −0,038 … +0,078 | 54.374,8 | 41.625,9 | 0,00 | 7.897,2 |

Por familia:

- **El 23 jul premia cualquier cosa que añada.** Ese día falta mucho (OE 23 % en PNG) y sobra poco (CE 8 %), casi todo en el borde de un incendio pequeño. El contraste local, que en muestra pierde, allí gana +0,07 a +0,10. El 23 jul confirma dónde se gana, pero el coste lo miden el 24 y el 26 jul, el control y lo añadido lejos de EMS.
- **Histéresis hacia fuera: descartar.** El 24 jul siempre baja el IoU en PNG. Es el pasto seco junto al quemado: con NBR entre −0,1 y 0 hay 26.000 ha fuera de EMS sin marcar, frente a 46 ha de lo que falta fuera del humo y del borde. Fuera de muestra gana mucho quemado, pero añade 1.000–23.000 ha lejos de EMS.
- **Bajo el humo: no se puede validar.** En muestra gana algo (+0,005 a +0,021) con poco añadido lejos de EMS si se limita a 200 m. El 26 jul, lo añadido en el dominio es casi tanto como lo ganado (328 frente a 402 ha). Ninguna escena fuera de muestra tiene humo detectado. Añadirlo encima del subpíxel no cambia el 23 jul.
- **Rellenar huecos: descartar.** Los huecos de ≤ 2 ha casi no aportan. Los grandes son, el 26 jul, islas que EMS deja fuera (−0,022 de IoU).
- **Contraste local: descartar.** En muestra añade de 2 a 8 veces más sobra que quemado y baja el IoU en casi todas las filas. El fondo de 1 km mezcla bosque y pasto.
- **Subpíxel que también quita: descartar.** Gana algo más en muestra, pero quita el 1,1–2,0 % del quemado de EMS fuera de muestra en las 20 filas: incumple el criterio de R05.
- **Subpíxel que solo añade: la mejor.** Es la única que gana en las 8 filas de muestra y en las 4 del 23 jul. Limitarla a los trozos de ≥ 30 ha apenas cambia la ganancia y divide por 4 lo añadido lejos de EMS (774 → 180 ha) y casi a la mitad el crecimiento del control (156 → 87 ha).

## 5. La regla que se propone: `recuperar_borde`

```python
from reglas import recuperar_borde  # research/prototipos/r23-omision/reglas.py
nueva = recuperar_borde(quemado, nbr, suma, dominio, escala_m)  # quemado | lo añadido
```

- **Qué hace.** Alrededor de cada trozo de área quemada de ≥ 30 ha mira el anillo de un píxel por fuera. En una ventana de 100 m calcula el NBR medio del quemado (sin su borde) y el del sin quemar (sin su borde). Añade el píxel si su NBR está más cerca del quemado que del sin quemar (f ≥ 0,5): es la regla del centro que R09 usa para la verdad. Nunca quita nada.
- **Por qué funciona.** El píxel de 20 m del borde es mixto, y el umbral fijo de −0,1 lo deja fuera aunque esté quemado en más de la mitad. EMS dibuja a 10 m, y R09 cuenta el píxel si su mitad es quemada. La regla compara el píxel con su vecindad, así que vale igual en pinar y en pasto.
- **Cómo encaja en F1.** Va después del cierre de 40 m de `burned_area`, y lo que añade es «posible», como el cierre. Entra en la horquilla que ya da F1 (el borde un píxel hacia fuera): la regla elige cuáles de esos píxeles cuentan.
- **Constantes** (`BORDE_RADIO_M = 100`, `BORDE_FRACCION = 0,5`, `BORDE_TROZO_MIN_HA = 30`):
  - el radio se eligió entre 60 y 100 m mirando el 24 y el 26 jul;
  - los 30 ha, entre 1, 10 y 30, son los del ancla de la cercanía de F1;
  - la fracción no se ajustó;
  - el 23 jul y las fechas fuera de muestra no se miraron para elegir nada.
- **Sin escala**, la regla usa la escala que supone F1. En `recorte-reescalado` (24,2 m/px reales, F1 supone 60) gana +0,007 el 24 jul, +0,006 el 26 jul y +0,032 el 23 jul, sin quitar nada y con ≤ 6 ha añadidas lejos de EMS. [sin_escala.py](../prototipos/r23-omision/sin_escala.py), [sin_escala.json](../prototipos/r23-omision/sin_escala.json).

Por fila, en muestra y en el 23 jul:

| Fecha | Formato | IoU | CE % | OE % | + quemado de EMS ha | + sobra en el dominio ha | + lejos de EMS ha |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 24 jul | png-lineal | 0,772 → 0,778 | 14,4 → 14,9 | 11,2 → 10,0 | 104,8 | 65,8 | 3,6 |
| 24 jul | cb-por-defecto | 0,774 → 0,780 | 14,5 → 14,9 | 10,9 → 9,6 | 106,0 | 62,7 | 3,6 |
| 24 jul | jpg | 0,748 → 0,757 | 12,9 → 13,2 | 15,9 → 14,4 | 130,0 | 56,6 | 0,8 |
| 24 jul | 60m | 0,774 → 0,782 | 13,5 → 14,0 | 11,9 → 10,4 | 128,9 | 67,7 | 0,0 |
| 26 jul | png-lineal | 0,803 → 0,809 | 13,6 → 14,5 | 8,0 → 6,3 | 306,4 | 237,5 | 0,3 |
| 26 jul | cb-por-defecto | 0,804 → 0,809 | 13,5 → 14,3 | 8,1 → 6,5 | 303,0 | 228,9 | 0,4 |
| 26 jul | jpg | 0,777 → 0,788 | 9,9 → 10,5 | 15,1 → 13,1 | 356,8 | 158,6 | 25,1 |
| 26 jul | 60m | 0,797 → 0,802 | 12,2 → 13,2 | 10,4 → 8,6 | 332,6 | 272,5 | 0,0 |
| **23 jul** | png-lineal | **0,717 → 0,754** | 8,4 → 9,2 | 23,3 → 18,4 | 33,1 | 7,9 | 0,0 |
| **23 jul** | cb-por-defecto | **0,711 → 0,748** | 9,4 → 10,1 | 23,3 → 18,4 | 33,1 | 7,9 | 0,0 |
| **23 jul** | jpg | **0,602 → 0,640** | 7,3 → 7,5 | 36,8 → 32,5 | 29,1 | 3,6 | 0,0 |
| **23 jul** | 60m | **0,675 → 0,715** | 4,6 → 5,8 | 30,2 → 25,2 | 33,5 | 8,6 | 0,0 |

Fuera de muestra sin verdad de la misma adquisición, y control:

| Fecha | Formatos | + quemado de la referencia | + lejos de la referencia ha | + zona gris ha | Área total |
| --- | --- | --- | --- | --- | --- |
| 29 jul | 4 | +2,5 … +2,9 % (1.042–1.125 ha) | 0,0–0,4 | 178–277 | +2,9 … +3,3 % |
| 2 ago | 4 | +2,7 … +2,9 % (514–554 ha) | 0,4–24,2 | 97–190 | +3,2 … +3,5 % |
| 8 ago | 4 | +2,6 … +2,8 % (961–1.133 ha) | 16,6–48,4 | 169–353 | +2,9 … +3,3 % |
| Tres Cantos (EFFIS) | 4 | +1,0 … +1,7 % (20–31 ha) | 4,1–8,6 | 9–18 | +1,7 … +2,8 % |
| Control 16 jul | png-lineal / cb / jpg / 60m | 1,9 / 1,9 / 3,1 / 2,9 ha | 11,3 / 11,3 / 30,6 / 33,8 | 0,5–1,8 | +2,9 / +2,9 / +4,6 / +6,0 % |

La zona gris (a ≤ 100 m de EMS sin ser referencia) no se puede juzgar sin verdad de la misma fecha. Si toda fuera sobra, la regla añade 2,7–5,9 ha de referencia por cada ha de sobra en la Sierra Oeste y 1,1–1,9 en Tres Cantos. En muestra, con verdad exacta, añade 1,2–2,3 ha de quemado de EMS por cada ha de sobra; el 23 jul, 3,9–8,1.

**Antes del cierre, en su lugar o después** (ronda 4, `recuperar4_*.json`). El error de área sale de CE y OE: (1 − OE)/(1 − CE) − 1.

| Variante | ΔIoU 24 jul png / 26 jul png | ΔIoU 23 jul (4 formatos) | Error de área 24 / 26 jul png | Fuera: + quemado de EMS | Control png: área |
| --- | --- | --- | --- | --- | --- |
| F1 de hoy (con el cierre) | — | — | +3,7 / +6,5 % | — | 478 ha |
| Sin el cierre | −0,048 / −0,026 | −0,058 … −0,138 | −10,9 / −15,1 % | −7 … −16 % | −16,2 % |
| La regla en vez del cierre | −0,039 / −0,014 | −0,013 … −0,100 | −8,7 / −12,9 % | −6 … −15 % | −13,1 % |
| La regla antes del cierre | +0,003 / +0,002 | +0,013 … +0,046 | +5,2 / +8,0 % | +0,7 … +1,9 % | +2,8 % |
| **La regla después del cierre** | **+0,006 / +0,006** | **+0,037 … +0,039** | **+5,7 / +9,5 %** | **+1,0 … +2,9 %** | **+2,9 %** |

- El cierre de 40 m de F1 es imprescindible: sin él se pierde mucho más de lo que la regla recupera.
- Antes del cierre, la regla da la mitad de ganancia y la mitad de coste en error de área. Después da más IoU. Si el equipo prefiere no tocar el error de área, «antes del cierre» es el término medio.
- «Después del cierre» reproduce `subpixel_r100_min30ha` de las rondas 2 y 3 cifra a cifra.

**Tiempo** ([tiempo.py](../prototipos/r23-omision/tiempo.py), [tiempo.json](../prototipos/r23-omision/tiempo.json)): el mínimo de 5 pasadas sobre la escena del 24 jul es 0,35 s a 20 m (9,9 Mpx) y 0,03 s a 60 m. Se mide en el minipc compartido, con otras 7 sesiones. La regla solo calcula en la caja de los trozos grandes. Sobre la escena entera tardaba 1,15 s; `tiempo.py` comprueba que los dos dan lo mismo.

**Aceptación de F1** (`backend/tests/acceptance/test_f1.py` y `cases.py`):

- El control crece menos del 10 % que tolera `CONTROL_GROWTH` en las 4 entradas.
- **El error de área empeora en PNG.** Contado en píxeles del dominio, pasa de +3,7 a +5,7 % el 24 jul y de +6,5 a +9,5 % el 26 jul en `png-lineal`. A 60 m, de +1,8 a +4,2 % y de +2,0 a +5,4 %. En JPEG mejora: de −3,5 a −1,3 % y de −5,7 a −2,9 %. El 23 jul mejora 5–6 puntos en todos los formatos.
- Eso choca con dos comprobaciones: el ±10 % de la aceptación (`AREA_ERR_MAX`), al que el 26 jul en PNG se queda muy cerca, y la línea base de F1, que no deja empeorar el error de área más de 1 punto (`AREA_ERR_WORSE`). Meter la regla obliga a regenerar la línea base y a aceptar ese empeoramiento.
- Falta pasar `make check-full` con la regla dentro.

## 6. Recomendación

1. **`recuperar_borde` va a R24**, que la pase por sus escenas nuevas. Si allí gana IoU sin hacer crecer el control más de un 10 %, puede entrar en la cadena de F1 después del cierre, con nivel «posible». Pero en PNG empeora 2–3 puntos el error de área, que ya es positivo. Es una decisión de qué se prefiere, IoU o área, y va en el ticket (Comments, 1).
2. **El humo no se toca en el área quemada.** Lo que falta bajo el humo es real (el 95–99 % se ve quemado después), pero con dos imágenes no se distingue del suelo sin quemar bajo el mismo humo. F1 ya lo enseña como zona potencialmente oculta. Si el equipo quiere cifrarlo, lo honrado es un aviso del tipo «bajo el humo puede haber más quemado», no sumarlo (Comments, 2).
3. **El arbolado poco quemado necesita la previa.** El bloque de 242,5 ha del 24 jul tiene NBR 0,29 y dNBR 0,23: el dNBR de E2 lo ve y una sola imagen no. Es trabajo del escenario 2, no de esta regla.
4. **El borde de EMS tiene un suelo.** En la franja de 40 m siempre sobrará y faltará algo: EMS dibuja a 10 m y con islas, y nosotros a 20 m con un cierre de 40 m. El 26 jul, el 88 % de lo que sobra está en esa franja.

## 7. Cómo reproducirlo

Desde la raíz del repo, con el entorno del backend. Como mucho dos procesos pesados a la vez (2–3 GB cada uno):

```bash
D=data/external/r23-casos
for e in sierra-oeste-2026/2026-07-16_S2A sierra-oeste-2026/2026-07-23_S2A sierra-oeste-2026/2026-07-24_S2C \
         sierra-oeste-2026/2026-07-26_S2B sierra-oeste-2026/2026-07-29_S2B sierra-oeste-2026/2026-08-02_S2A \
         sierra-oeste-2026/2026-08-08_S2B tres-cantos-2025/2025-08-13_S2B; do
  z=$(dirname $e); f=$(basename $e | cut -c1-10)   # sierra-oeste-2026/2026-07-24_S2C → sierra-oeste-2026-07-24
  uv run scripts/generar_casos.py data/external/sentinel2/$e $D/${z%-*}-$f
done
P="uv run --project backend python -W ignore research/prototipos/r23-omision"
uv run --project backend python -m pytest research/prototipos/r23-omision/test_reglas.py -q   # 11 pruebas, sin datos
$P/reparto.py                       # §2, reparto.json (~10 min)
$P/despues.py                       # §3, despues.json (~10 min)
$P/estilo.py                        # §2, estilo.json
for r in 1 2 3 4; do
  $P/recuperar.py --ronda $r 24jul 26jul 16jul
  $P/recuperar.py --ronda $r 23jul
  $P/recuperar.py --ronda $r 29jul 02ago 08ago trescantos
done                                # §4, recuperar*_*.json (~20–40 min por ronda en máquina compartida)
$P/tiempo.py                        # §5, tiempo.json
$P/sin_escala.py                    # §5, sin_escala.json
uv run --project backend python research/prototipos/r23-omision/resumen.py   # tablas de §4
```

- La primera vez baja la ventana de EFFIS 2025 de Tres Cantos a `data/external/r23-effis/` (73 kB).
- La primera fecha de cada proceso tarda más: proyecta los 340 MB de EMSR900 una vez por malla.
- La noche del 15 oct, el 23 jul se corrió aparte (`recuperar_23jul.json`, `recuperar2_23jul.json`, `recuperar3_23jul.json`); la ronda 4, en `recuperar4_*.json`. `resumen.py` junta todas las rondas.

## 8. Límites

- **Un solo incendio con verdad de la misma adquisición en tres fechas.** El 23 jul es fuera de muestra de verdad, pero es el mismo incendio y el mismo sensor.
- **Fuera de muestra sin IoU.** El 29 jul y el 2 y el 8 ago usan la unión de EMS, que mezcla fechas. La ganancia es «quemado de EMS que se suma», y la zona gris queda sin juzgar.
- **El humo no tiene ni una escena fuera de muestra.** La regla del humo queda sin validar, no descartada por datos.
- **Tiempos** medidos en el minipc compartido, no en el portátil del reto.
- **La regla no está en el código de F1** ni pasada por `make check-full`: solo en el prototipo, con sus pruebas.
- **El reparto por causa es jerárquico.** Cambiar el orden mueve ha entre humo y borde. `reparto.json` trae también las cifras sin exclusión (`sin_exclusion_ha`).
- **Las comprobaciones de §3 usan las bandas en bruto** de otras fechas y WorldCover solo para explicar. No valen para el escenario 1, y ninguna regla las usa.
