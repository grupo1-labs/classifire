# R33 · «lagos»: las candidatas congeladas de R33 en la batería de embalses

**En corto (15 oct, 15:15).** Medido en el minipc con el arnés de R32, sin tocar nada congelado.

- **Las 7 congeladas pasan la puerta en «lagos».** En ninguno de los 60 casos con incendio pierden más del 1 %, en
  los dos modos y en los 5 formatos, con escala y sin ella (también oficial-10m, a 10 m y sin escala). La peor
  pérdida: `sam2-agua-oscura`, 0,12 %; `clasif_trozo_estricto`, 0,06 %; `clasif_vaso`, 0,93 %.
- **Con las baterías de antes, pasan cuatro.** `sam2-agua-oscura`, `sam2-agua-oscura-quitar60` y `sam2-agua` no
  fallan en ninguno de los 292 casos fuera de muestra, y `clasif_trozo_estricto` en ninguno de 244 (R16 fue su
  diseño). Las otras ya fallaban fuera de «lagos»: `clasif_trozo` en 6 de 244, `clasif_vaso_estricto` en 14 de 292
  y `clasif_vaso` en 45 de 292.
- **Orilla quitada en los incendios** (60 filas, modo «sola»):
  - `orilla_estricta`, tal como está en la app: 244,8 ha;
  - `sam2-agua-oscura`: 246,4 ha; sumada a la app, +136,0 ha;
  - `clasif_trozo_estricto`: 274,0 ha; sumada a la app, +170,2 ha.
- **Con render supuesto** (12 de las 60 filas), la app no quita nada. Ahí `sam2-agua-oscura` quita 75,6 ha y
  `clasif_trozo_estricto`, 68,4 ha.
- **En sequía** (40 filas), lo quitado:
  - la app: 701,2 ha;
  - `sam2-agua-oscura`: 997,7 ha (+456,1 sumada a la app);
  - `clasif_trozo_estricto`: 2.264,7 ha (+1.551,1).
- **Ninguna quita el vaso al descubierto.**
  - En sequía, F1 marca 13.495 ha a ≤ 60 m del vaso de GSW o de WorldCover y lejos del agua de hoy; 11.854 de
    ellas, en Cíjara.
  - De eso, la app quita el 0 %, `sam2-agua-oscura` el 0 % y `clasif_trozo_estricto` el 5 %.
  - Las candidatas actúan en la franja del agua de hoy. Allí `sam2-agua-oscura` quita el 44 % y
    `clasif_trozo_estricto` el 69 %, frente al 30 % de la app.
- **El control `sam2-agua` confirma que hace falta el filtro de B12.**
  - En Cíjara, a 20 m, su «agua» mide de 28.000 a 38.700 ha, y en las sequías quita 3.986 ha lejos de toda agua.
  - En «lagos» pasa la puerta: la peor pérdida es del 0,37 %, en Touvedo png-lineal a 20 m.
  - En ese caso pierde 23,2 ha de quemado; `sam2-agua-oscura`, 2,4.

Las tablas completas, caso a caso, están en [resultados/lagos-tablas.md](resultados/lagos-tablas.md). La orilla
partida en «agua de hoy» y «vaso» está en [resultados/lagos-vaso.md](resultados/lagos-vaso.md).

## Huellas, comprobadas antes de medir (14:43)

- **La batería.** `bateria.json` dice `"congelada": "2026-10-15 13:15"` y su archivo es de las 13:15:52. Su sha256,
  17f34fe2…, es el mismo en las dos máquinas. Al cargar, el arnés comprobó los 176 sha256 de sus archivos y no
  rechazó ninguno.
- **SAM 2** (CONGELADAS.md, 14:12). Los sha256 son los congelados en las dos máquinas:
  - `candidatas.py` 3b7178d9, `modelos/inferir.py` 63e1cf03 y `arnes.py` 2ca10377;
  - `r17-orillas/comun.py` 12fd1a14 y `reglas.py` 5100fffc;
  - en el minipc, los pesos: `model.safetensors` 48c14467 y sus tres config (860aff97, 6ebf229e y f8a68e86).
- **El clasificador** (CONGELADO.md: la v1 a las 14:13 y la v2 a las 14:24). También iguales en las dos máquinas:
  - `modelo.pkl` 761afe40, `rasgos.py` 3ecbd0f9, `candidatas.py` f81f7b16 y `candidatas_v2.py` 56601574;
  - `entrenar.py`, `muestras.py`, `sitios.py`, `gsw.py`, `sitios-entreno.json`, `parametros.json` y `diagnostico.py`.
- **Nada se había medido antes en «lagos».** De las 291 máscaras de SAM 2 que había en disco, ninguna era de
  «lagos». Las 50 de «lagos» se hicieron entre las 14:45:41 y las 14:56:17. Tampoco había JSONL de «lagos» en
  `reglas/` ni en `clasificador/`.
- **Aviso: los pesos del portátil no son los congelados.** Su `model.safetensors` ocupa 1.359.872 B (sha256
  9fd4fc8f…). No se usó, porque SAM 2 solo corre en el minipc.

## Cómo se midió

En el minipc, desde `backend/`, con el venv de R33 (torch 2.14.1+cpu, transformers 5.19.0 y scikit-learn 1.9.1):

```bash
V=../data/external/r33-vision/venv/bin/python; R=../research/prototipos/r33-vision-agua/reglas
C=../research/prototipos/r33-vision-agua/clasificador; A=../research/prototipos/r32-agua-externa/arnes/arnes.py
R33_HILOS=3 $V $A medir lagos $R/candidatas.py $R/resultados/lagos-sam2.jsonl --procesos 1 \
   --solo sam2-agua-oscura --solo sam2-agua-oscura-quitar60 --solo sam2-agua
R33_HILOS=3 $V $R/precalcular.py lagos            # las máscaras de SAM 2 en orden inverso, a la vez
OMP_NUM_THREADS=4 $V $A medir lagos $C/candidatas_v2.py $R/resultados/lagos-clasif-v2.jsonl --procesos 1
OMP_NUM_THREADS=4 $V $A medir lagos $C/candidatas.py $R/resultados/lagos-clasif-v1.jsonl --procesos 1
python3 $R/lagos.py > $R/resultados/lagos-tablas.md; python3 $R/lagos.py --global
OMP_NUM_THREADS=4 $V $R/mascaras.py guardar --procesos 2   # lo que quita cada una → data/external/r33-vision/mascaras/lagos/
$V $R/mascaras.py vaso > $R/resultados/lagos-vaso.md
$V $R/mascaras.py diagnostico <caso> <escala>
```

Tiempos: de las 14:45 a las 14:58, con 0 filas con error. «lagos» tiene 50 casos (10 sitios × 5 formatos) y cada
uno se mide con la escala de su formato y sin escala: 100 filas por candidata y modo. De ellas, 60 tienen incendio y
40 son de sequía.

## 1. La puerta en «lagos»

Fallos = casos con incendio que pierden más del 1 % del quemado de referencia que la base ya acierta.

| Candidata | «sola»: fallos, peor % (caso) | «sumada»: fallos, peor % |
|---|---|---|
| `sam2-agua-oscura` | 0 de 60; 0,12 (odelouca oficial-10m a 10 m) | 0 de 60; 0,06 |
| `sam2-agua-oscura-quitar60` | 0 de 60; 0,22 (odelouca oficial-10m a 10 m) | 0 de 60; 0,15 |
| `sam2-agua` (control) | 0 de 60; 0,37 (touvedo png-lineal a 20 m, render supuesto) | 0 de 60; 0,37 |
| `clasif_trozo_estricto` | 0 de 60; 0,06 (odelouca cb-por-defecto a 20 m) | 0 de 60; 0,06 |
| `clasif_trozo` | 0 de 60; 0,14 (odelouca png-lineal a 20 m) | 0 de 60; 0,14 |
| `clasif_vaso_estricto` | 0 de 60; 0,18 (almendra cb-por-defecto-60m a 60 m) | 0 de 60; 0,18 |
| `clasif_vaso` | 0 de 60; 0,93 (almendra cb-por-defecto-60m a 60 m) | 0 de 60; 0,93 |
| `orilla_estricta` (referencia del arnés, también con render supuesto) | 0 de 60; 0,37 (sil-a-rua png-lineal sin escala, render supuesto) | — |

Por formato (en `lagos-tablas.md` §1), ninguna pasa del 0,5 % salvo `clasif_vaso` a 60 m.

## 2. La puerta en todas las baterías (`lagos.py --global`, modo «sola»)

Fallos / casos (peor %). La columna del total suma las baterías fuera de muestra. Sierra es de diseño para todas,
y R16 lo es para la v2 del clasificador. «sumada» da los mismos fallos, salvo `clasif_vaso` en oficial (7 en vez
de 8).

| Candidata | r16 | madrid | nubladas | oficial | lagos | sierra (diseño) | total fuera de muestra |
|---|---|---|---|---|---|---|---|
| `sam2-agua-oscura` | 0/48 (0,02) | 0/96 (0,12) | 0/12 (0,11) | 0/76 (0,37) | 0/60 (0,12) | 0/36 (0,07) | **0 de 292** |
| `sam2-agua-oscura-quitar60` | 0/48 (0,24) | 0/96 (0,12) | 0/12 (0,15) | 0/76 (0,45) | 0/60 (0,22) | 0/36 (0,12) | **0 de 292** |
| `sam2-agua` | 0/48 (0,02) | 0/96 (0,19) | 0/12 (0,11) | 0/76 (0,30) | 0/60 (0,37) | 5/36 (2,22) | **0 de 292** |
| `clasif_trozo_estricto` | 0/48 (0,54) | 0/96 (0,74) | 0/12 (0,84) | 0/76 (0,27) | 0/60 (0,06) | 0/36 (0,60) | **0 de 244** |
| `clasif_trozo` | 2/48 (1,90) | 2/96 (1,75) | 4/12 (2,70) | 0/76 (0,52) | 0/60 (0,14) | 0/36 (0,86) | 6 de 244 |
| `clasif_vaso_estricto` | 6/48 (2,68) | 2/96 (3,70) | 4/12 (2,85) | 2/76 (1,12) | 0/60 (0,18) | 2/36 (1,07) | 14 de 292 |
| `clasif_vaso` | 12/48 (8,60) | 13/96 (17,08) | 12/12 (7,92) | 8/76 (3,22) | 0/60 (0,93) | 2/36 (2,27) | 45 de 292 |

## 3. El beneficio, frente a `orilla_estricta` en los mismos casos

Orilla = lo marcado a más de 100 m del quemado de referencia y a ≤ 60 m del agua de alguna fuente (SCL 6,
WorldCover 80 o GSW > 0). El clasificador se entrenó con GSW, así que se da también la orilla medida solo con la SCL.

- La «app» es `orilla_estricta` como actúa hoy: 0 con render supuesto.
- «Sola» es la candidata sobre F1.
- «Sumada» es lo que añade a la app.

| | incendios: orilla quitada ha («sola») | solo SCL | sumada | con render supuesto | quemado real perdido ha | sequía: quitada ha («sola») | sumada |
|---|---|---|---|---|---|---|---|
| `orilla_estricta`, en la app | 244,8 | 168,3 | — | 0 | 521,3 | 701,2 | — |
| `sam2-agua-oscura` | **246,4** | 221,5 | **+136,0** | 75,6 | 93,0 | **997,7** | **+456,1** |
| `sam2-agua-oscura-quitar60` | 358,3 | 311,7 | +244,8 | 107,8 | 156,2 | 1.077,1 | +530,0 |
| `sam2-agua` | 189,0 | 162,2 | +102,9 | 58,1 | 165,2 | 5.902,0 (orilla, 1.916,3) | +5.531,1 |
| `clasif_trozo_estricto` | **274,0** | 181,0 | **+170,2** | 68,4 | 57,0 | **2.264,7** | **+1.551,1** |
| `clasif_trozo` | 493,3 | 283,0 | +330,4 | 134,5 | 181,9 | 3.478,4 | +2.681,1 |
| `clasif_vaso_estricto` | 453,7 | 328,6 | +301,9 | 142,8 | 162,7 | 3.001,1 | +2.336,6 |
| `clasif_vaso` | 726,8 | 480,1 | +530,0 | 235,6 | 679,7 | 5.198,8 | +4.507,2 |

- **`orilla_estricta` pierde más quemado que las cuatro que pasan.** En la app pierde 521,3 ha de quemado real
  en los 60 casos (726,1 si actuara también con render supuesto; casi todo en Sil-A Rúa) y quita la misma orilla
  que `sam2-agua-oscura`, que pierde 93,0 ha.
- **Por sitio** (`lagos-tablas.md` §4). En los incendios, Odelouca da casi todo:
  - la app quita 175,1 ha, `sam2-agua-oscura` 206,1 y `clasif_trozo_estricto` 154,9;
  - en Almendra, `sam2-agua-oscura` solo quita 5,6 ha, frente a 44,7 de la app y 70,3 del clasificador.
- **En sequía, Cíjara da casi todo**: la app quita 683 ha, `sam2-agua-oscura` 961 y `clasif_trozo_estricto` 2.173.
  En La Viñuela y en Sau, ninguna de las cuatro que pasan la puerta quita más de 3,1 ha.
- **Caso a caso** (`lagos-tablas.md` §5), las dos que pasan en todo frente a la app.
  - Las dos quitan orilla con render supuesto, donde la app no quita nada. Por ejemplo, en Odelouca png-lineal a
    20 m, 31,2 y 33,7 ha.
  - En Sil-A Rúa, `orilla_estricta` pierde del 0,13 al 0,37 % del quemado (en png-lineal, solo si actuara). Allí
    las dos candidatas pierden ≤ 0,05 %.

## 4. Junto al agua de hoy o en el vaso (`mascaras.py vaso`, modo «sola»)

La orilla que marca F1 se parte en dos:
- **agua de hoy**: a ≤ 60 m de la SCL 6 de la escena;
- **solo vaso**: a ≤ 60 m de GSW > 0 o de WorldCover 80, pero no de la SCL.

| | F1 marca ha (agua de hoy / vaso) | app | `sam2-agua-oscura` | `clasif_trozo_estricto` | `sam2-agua` | `clasif_vaso` |
|---|---|---|---|---|---|---|
| incendios (60 filas) | 1.958 / 875 | 168 (9 %) / 76 (9 %) | 222 (11 %) / 25 (3 %) | 181 (9 %) / 93 (11 %) | 162 (8 %) / 27 (3 %) | 480 (25 %) / 247 (28 %) |
| sequía (40 filas) | 2.241 / 13.495 | 679 (30 %) / 22 (0 %) | 975 (44 %) / 22 (0 %) | 1.546 (69 %) / 691 (5 %) | 700 (31 %) / 1.216 (9 %) | 2.006 (90 %) / 2.333 (17 %) |

- **El vaso al descubierto es lo que más sobra.** Son 11.854 ha en Cíjara y 1.559 en Bornos. Ninguna candidata
  que pase la puerta lo quita: SAM 2 ve el agua de hoy, no el lecho seco.
- **En los incendios, casi toda la orilla de «agua de hoy» está en dos sitios**: Sil-A Rúa (983 ha) y Odelouca
  (873 ha). Nadie quita la de Sil-A Rúa (≤ 6 ha).
  - Sin mirar, supongo que no es orilla de verdad. Puede ser una confusión de la SCL (sombras del cañón o quemado
    oscuro llamados agua) o quemado fuera del perímetro de EMS.
  - Por eso los porcentajes de la fila de incendios son una cota baja.

## 5. Dónde está la peor pérdida (`mascaras.py diagnostico`)

- **`sam2-agua-oscura`, Odelouca oficial-10m a 10 m**: pierde 20,1 ha (0,115 %).
  - Son 79 trozos; el mayor, de 3,1 ha.
  - El 70 % está a ≤ 3 px del agua de SAM 2 (mediana, 2 px).
  - Es la ladera quemada que toca el agua y cae en la franja de 60 m. `orilla_estricta` pierde 16,3 ha en el mismo
    caso y del mismo modo.
- **`sam2-agua`, Touvedo png-lineal a 20 m**: pierde 23,2 ha (0,37 %).
  - El 95 % está a ≤ 3 px de su «agua», pero solo el 14 % cae dentro de ella.
  - Con el filtro (`sam2-agua-oscura`) pierde 2,4 ha: el 83 % dentro del agua y el 100 % a ≤ 3 px.
- **`clasif_vaso`, Almendra cb-por-defecto-60m a 60 m**: pierde 62,6 ha (0,93 %).
  - Son 23 trozos; el mayor, de 39,6 ha.
  - Ninguno está junto al agua (mediana, 26 px, unos 1,5 km), y el 93 % lo llama «orilla o vaso» el modelo.
  - Es el fallo ya conocido de la v1: por píxel, el quemado se parece al vaso. La v2 por trozo pierde 0 ha aquí.
- **`clasif_trozo_estricto`, Odelouca cb-por-defecto a 20 m**: pierde 12,6 ha (0,06 %).
  - Son 27 trozos.
  - El 74 % está a ≤ 3 px del agua.
- **`orilla_estricta`, si actuara con render supuesto (Sil-A Rúa png-lineal, sin escala)**: pierde 95,2 ha (0,37 %).
  - Son 533 trozos, lejos del agua de SAM 2 (mediana, 339 px).
  - Es su regla de agua propia sobre un render que no es el suyo. Por eso la app no la aplica ahí.

## 6. El coste (minipc, cargado con 4 procesos)

- **SAM 2**, una inferencia por carpeta, con 3 hilos:
  - mediana de 19,4 s y máximo de 72,0 s, con 12 masas (`resultados/lagos-inferencias.jsonl`, 50 máscaras);
  - por formato, la mediana va de 11,6 s (506 × 506 px, 60 m) a 29,3 s (2500 × 1546 px, oficial-10m);
  - cuesta por masa de agua, como en las otras baterías.
- **Las reglas de SAM 2 con la máscara en disco**: mediana de 0,12 s por fila.
- **El clasificador**: mediana de 1,6 s por fila (la fábrica y los ganchos) y máximo de 12,9 s.
- **En el portátil, nada medido**: no tiene torch, y sus pesos no son los congelados.

## Decidido (dime si lo cambio)

- **Se miden las 7 congeladas**, también las 3 del clasificador que ya fallaban fuera de «lagos»: cuesta poco y
  completa la tabla. No se ha arreglado ninguna.
- **SAM 2**: un proceso del arnés y `precalcular.py` en orden inverso, con el mismo cerrojo de la máscara que
  `candidatas.sam2`.
- **El clasificador**, con `OMP_NUM_THREADS=4`, para no pasar de 16 hilos en el minipc. Supongo, sin comprobarlo
  bit a bit, que la predicción no depende del número de hilos.
- **La «app»** es `orilla_estricta` con 0 donde hay render supuesto. Entre paréntesis va lo que haría si
  actuara: es la fila «sola» de `referencia-lagos.jsonl`.
- **La partición «agua de hoy / vaso»** se definió después de ver los resultados. Parte la métrica congelada (la
  orilla) y no es una puerta ni elige candidata.
- **`resultados/r22.jsonl`** se trajo del minipc: está completo, con 1.080 filas, y el del portátil era parcial
  (156). Lo quitado en r22, modo «sola»: `sam2-agua-oscura` 447,1 ha (441,8 de orilla) y `sam2-agua` 982,0 ha.
- **Las máscaras de lo que quita cada una** (`mascaras.py guardar`) se guardan en bits en el minipc:
  `data/external/r33-vision/mascaras/lagos/`, 100 archivos, 6,1 MB. Las de SAM 2 están donde las deja
  `candidatas.sam2`. No hay figuras.

## Propuestas: nuevas y sin prueba fuera de muestra

- **El vaso al descubierto** pide otra fuente. Con la imagen situada en el mapa, el vaso de GSW (R32); sin
  coordenadas, un modelo entrenado para el lecho seco. El clasificador lo intenta y solo quita el 5 % con el umbral
  que pasa la puerta.
- **Unir `sam2-agua-oscura` y `clasif_trozo_estricto`.** Cada una pasa la puerta sola y quitan cosas distintas: en
  los incendios, una más agua de hoy y la otra más vaso. La unión no está medida en ninguna batería; antes de
  usarla, haría falta una batería nueva.
