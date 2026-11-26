# Situar las imágenes en el mapa (R07)

R07. Investigación del 10 oct 2026; revisión local R13 del 11 oct. Prototipo y pruebas en [`research/prototipos/r7-registro/`](../prototipos/r7-registro/).

**Pregunta.** Si nos dan dos PNG sin coordenadas (escenario 2), ¿cómo los situamos en el mapa de forma rápida y robusta comparándolos con nuestras escenas Sentinel-2?

## En corto

- **Basta con SIFT de OpenCV, en dos pasadas, más un ajuste final en el CRS adecuado.**
  1. SIFT de la consulta contra los rasgos de la referencia a resolución completa, precalculados.
  2. Se afina con SIFT sobre la referencia deformada a la rejilla de la consulta.
  3. Una afín en el CRS candidato que mejor explica los inliers: UTM 30N, EPSG:3857 o EPSG:4326. El CRS de origen puede quedar indeterminado en recortes pequeños.
- **Resultados de ese método en la batería original**:
  - acierta 31 de 31 consultas en True Color y 31 de 31 en SWIR, sin ningún falso positivo;
  - rechaza las 6 negativas de Tres Cantos: como mucho 8 inliers, frente a más de 1100 en cualquier acierto;
  - **error medio de 3 m (mediana) y 16 m como máximo**, con un error de área ≤ 0,01 %;
  - **1,2–1,4 s por imagen** en CPU en la medición anterior, sin desglose guardado. R13 mide de nuevo las exportaciones reales y guarda cada etapa (§8).
- **En las escenas locales hay un desfase entre fechas.** La copia del 24 jul (S2C), la candidata a imagen del reto, está **14 m al sur** de la del 16 jul. La tabla del §3 mide las demás frente a esa misma referencia. El desfase también aparece en B8A nativa de 20 m y sin SIFT; no permite atribuir todo el error de registro a Sentinel-2.
- **Exportaciones reales de R12:** se sitúan las dos capas; analítica real: 17–18 m de error medio frente al 16 jul y 5–6 m frente al propio 24 jul. La analítica comparte la malla EPSG:4326 de su TIFF. La básica elige EPSG:3857; su error absoluto no se puede medir sin una malla independiente (§4.1).
- **La proyección pesa más que el emparejador en las consultas sintéticas.** Se prueban EPSG:3857 (básica) y EPSG:4326 (analítica).
  - Una afín en píxeles deja 70–120 m de error en los bordes.
  - Ajustada en el CRS correcto, deja 2 m; el CRS elegido coincide con el de origen en las 62 filas originales del método recomendado. Eso no garantiza identificarlo en otra huella (§4).
- **DISK+LightGlue y LoFTR no compensan aquí.**
  - Solos, fallan con el zoom ×2 y son menos precisos.
  - Como afinado, dan 8–12 m frente a 3 m de SIFT y tardan 6–7 veces más.
  - Necesitan torch (727 MB instalado) y 94 MB de pesos, que habría que precargar para la demo sin conexión.
- **ORB falla con el zoom ×2** (4 de 31 rechazadas por canal). True Color y SWIR aciertan igual, pero **el SWIR da 1,3–1,7 veces más inliers**, sobre todo con humo (×1,7 el 26 jul): va primero.

## 1. Qué se ha probado

**Consultas.** Cada una es una imagen sin coordenadas de una fecha distinta a la de la referencia. En total, 17 consultas, cada una en True Color y en SWIR.

| Consulta | Fechas | Qué simula | Escala (px de la consulta por px de la referencia) | CRS |
|---|---|---|---|---|
| `recorte-reescalado` | 16, 24 y 26 jul | Recorte central del 60 % reescalado a 1920 px (caso de `data/external/casos`) | 0,83 (24,2 m/px) | UTM 30N |
| `jpg` | 16, 24 y 26 jul | La escena entera en JPEG calidad 85 | 1 | UTM 30N |
| `cb-por-defecto-jpg` | 16, 24 y 26 jul | Renders por defecto de Copernicus Browser (True Color "L2A optimized", SWIR `hcv`), JPEG 90 | 1 | UTM 30N |
| `cb-basica-3857` | 24 y 26 jul | **Descarga básica** de Copernicus Browser: Web Mercator, ventana de 1920 px (35 m de 3857, unos 27 m sobre el terreno), renders por defecto, barra de título, escala y logo dibujados encima, JPEG dos veces | ~0,75 | EPSG:3857 |
| `cb-analitica-4326` | 24 y 26 jul | **Analítica sintética**: EPSG:4326 a 0,00018° (15 × 20 m: píxel no cuadrado), renders por defecto, JPEG 90. No reproduce la resolución MEDIUM de R12, de unos 68 m | ~1,3 × 1 | EPSG:4326 |
| `utm-10m-zoom` | 24 y 26 jul | Zoom de 16 × 10 km a 10 m/px junto al pantano de San Juan: un 4 % del área de la referencia | 2 | UTM 30N |
| `escena-60m` | 24 y 26 jul | La escena entera a 60 m/px | 1/3 | UTM 30N |
| Negativas | 13 ago 2025 | Los tres primeros casos de **Tres Cantos** contra la Sierra Oeste: tienen que rechazarse | — | — |

- **Las sintéticas** se generan en `experimento.py` desde `bandas.tif` del 24 y del 26 jul, con las fórmulas de render de `scripts/generar_casos.py` y la reproyección de rasterio (bilineal). Las cifras de la exportación de Copernicus Browser (3857 en la básica, 4326 y MEDIUM en la analítica, superposiciones) salen de [render-a-reflectancia.md §2](render-a-reflectancia.md#2-cómo-pasa-a-8-bits-la-exportación).
- **Referencias**: los renders lineales (`true_color.png` y `swir.png`) del **16 jul** (S2A, antes del fuego) y del **8 ago** (S2B, después), 3864 × 2564 px a 20 m. Nunca se empareja una consulta con su misma fecha.
- **Verdad**: para cada píxel de la consulta sabemos sus coordenadas UTM. En los casos reales sale de `caso.json` (origen y tamaño del recorte), y en los sintéticos, de su rejilla y su CRS.
- **Métricas**:
  - error medio y máximo, en metros de UTM 30N, sobre una rejilla de 15 × 15 puntos que cubre la consulta;
  - error del área de su huella, que es lo que afecta a las hectáreas;
  - **éxito**: registro aceptado y error medio ≤ 60 m (3 píxeles de la referencia);
  - **falso positivo**: aceptado con error medio > 60 m, el fallo peligroso;
  - tiempo de CPU de la consulta, en un portátil de 8 hilos. Los rasgos de la referencia no cuentan, porque se calculan una vez antes del Día 1.
- **Cuándo se acepta un registro**: al menos 25 inliers y una transformación plausible para una imagen de satélite exportada, es decir, sin espejo, con un giro menor de 15° y una relación entre las escalas de los ejes entre 0,4 y 2,5.

## 2. Resultados por método

`experimento.py`, 16 min en CPU. Cada fila agrupa todas las consultas de ese canal contra las dos referencias, salvo la de su misma fecha: 31 consultas por canal y 6 negativas. DISK+LightGlue y LoFTR tardan 4–11 s por par, así que solo se prueban en SWIR y contra una referencia: 17 consultas y 3 negativas (marcados con \*). El error se mide tras el ajuste por CRS del §4.

| Método | Canal | Éxito | Falsos positivos | Error medio: mediana / p90 / máx. | Tiempo por consulta: mediana / máx. | Negativas aceptadas |
|---|---|---|---|---|---|---|
| ORB | TC | 27/31 | 0 | 8,6 / 19,1 / 38,3 m | 0,25 / 0,28 s | 0/6 |
| ORB | SWIR | 27/31 | 0 | 8,7 / 17,5 / 32,7 m | 0,25 / 0,33 s | 0/6 |
| SIFT, referencia reducida a 1600 px | TC | 31/31 | 0 | 11,0 / 14,8 / 18,2 m | 0,54 / 0,60 s | 0/6 |
| SIFT, referencia reducida a 1600 px | SWIR | 31/31 | 0 | 10,4 / 15,2 / 18,2 m | 0,57 / 0,68 s | 0/6 |
| SIFT, referencia completa | TC | 31/31 | 0 | 12,0 / 22,9 / 27,1 m | 0,57 / 0,68 s | 0/6 |
| SIFT, referencia completa | SWIR | 31/31 | 0 | 12,0 / 23,2 / 27,1 m | 0,56 / 0,64 s | 0/6 |
| DISK + LightGlue\* | SWIR | 15/17 | 0 | 8,7 / 20,1 / 24,0 m | 3,79 / 5,96 s | 0/3 |
| LoFTR\* | SWIR | 15/17 | 0 | 10,5 / 26,8 / 28,8 m | 7,53 / 7,97 s | 0/3 |
| **SIFT completa → afinado SIFT** | TC | **31/31** | 0 | **2,9 / 15,1 / 15,9 m** | 1,09 / 1,48 s | — |
| **SIFT completa → afinado SIFT** | SWIR | **31/31** | 0 | **3,0 / 15,5 / 16,1 m** | 1,10 / 1,19 s | — |
| SIFT completa → afinado DISK + LightGlue\* | SWIR | 17/17 | 0 | 12,0 / 23,3 / 28,9 m | 6,53 / 9,73 s | — |
| SIFT completa → afinado LoFTR\* | SWIR | 17/17 | 0 | 7,8 / 17,6 / 19,1 m | 8,12 / 9,75 s | — |

- **Todas las rechazadas son el zoom a 10 m** (`utm-10m-zoom`). Ningún método da un falso positivo ni acepta una negativa: las negativas tienen como mucho 8 inliers, y el acierto con menos inliers tiene 44 (SIFT solo) o 1137 (con afinado). El mínimo de 25 deja margen por los dos lados.
- **Las medianas de ORB y DISK están infladas a su favor.** En `jpg` y `cb-por-defecto-jpg`, consulta y referencia comparten rejilla, y estos detectores devuelven píxeles enteros: los dos puntos caen en el mismo píxel y la transformación sale idéntica, 0,0 m. Es un artefacto de la prueba. Con un recorte o un cambio de escala son peores que SIFT (tabla siguiente).
- **El afinado es lo que da la precisión.** El SIFT grueso con referencia completa empareja a escalas distintas: la consulta, reducida a 1600 px, contra la referencia a 3864 px. Lo más probable es que la pirámide de escalas del detector deje ahí un sesgo de ~0,5 px; en la textura sintética de las pruebas, SIFT se desvía 0,3–0,4 px con escala 2,5. Al afinar, consulta y referencia están a la misma escala y el error baja de 12 a 3 m. El máximo de 16 m es el desfase del 24 jul (§3).

Mismo subconjunto para todos (SWIR, una referencia por consulta): aciertos y error medio por tipo de consulta.

| Consulta | SIFT completa | DISK + LightGlue | LoFTR | → afinado SIFT | → afinado DISK + LightGlue | → afinado LoFTR |
|---|---|---|---|---|---|---|
| `recorte-reescalado` | 3/3 · 8,0 m | 3/3 · 17,2 m | 3/3 · 25,1 m | 3/3 · **5,9 m** | 3/3 · 7,9 m | 3/3 · 6,8 m |
| `jpg` | 3/3 · 14,4 m | 3/3 · 0,0 m (artefacto) | 3/3 · 2,9 m | 3/3 · 6,2 m | 3/3 · 14,3 m | 3/3 · 10,2 m |
| `cb-por-defecto-jpg` | 3/3 · 14,3 m | 3/3 · 0,0 m (artefacto) | 3/3 · 2,9 m | 3/3 · 6,2 m | 3/3 · 14,2 m | 3/3 · 10,2 m |
| `cb-basica-3857` | 2/2 · 10,6 m | 2/2 · 13,8 m | 2/2 · 13,6 m | 2/2 · **8,1 m** | 2/2 · 15,9 m | 2/2 · 10,7 m |
| `cb-analitica-4326` | 2/2 · 10,2 m | 2/2 · 19,6 m | 2/2 · 22,2 m | 2/2 · **8,6 m** | 2/2 · 17,6 m | 2/2 · 9,2 m |
| `utm-10m-zoom` | 2/2 · 8,5 m | **0/2** | **0/2** | 2/2 · **7,8 m** | 2/2 · 8,6 m | 2/2 · 8,1 m |
| `escena-60m` | 2/2 · 19,5 m | 2/2 · 11,4 m | 2/2 · 14,4 m | 2/2 · **7,7 m** | 2/2 · 19,3 m | 2/2 · 13,2 m |

Las medias mezclan las tres fechas: una de cada dos o tres consultas es del 24 jul y suma sus 14 m de desfase.

## 3. Desfase observado entre las escenas locales

Las escenas de la Sierra Oeste comparten rejilla (EPSG:32630, mismo origen y 20 m), pero no cuadran al píxel entre fechas. Medido con SIFT a resolución completa, con decenas de miles de inliers por par ([`desfase.py`](../prototipos/r7-registro/desfase.py)), frente al 16 jul (S2A):

| Fecha | Desfase en B8A (20 m nativos) | En B04 (10 m remuestreados) |
|---|---|---|
| 16 jul S2B | 4,3 m | 3,2 m |
| 21 jul S2C | 3,2 m | 3,2 m |
| 23 jul S2A | 0,6 m | 0,3 m |
| **24 jul S2C** | **14,0 m** (0,69 px hacia el sur) | **14,3 m** (0,71 px) |
| 26 jul S2A | 1,5 m | 1,4 m |
| 26 jul S2B | 3,9 m | 2,1 m |
| 29 jul S2B | 1,7 m | 1,6 m |
| 2 ago S2A | 3,7 m | 1,8 m |
| 8 ago S2B | 1,7 m | 1,9 m |

- **La copia del 24 jul está desplazada unos 14 m hacia el sur respecto al 16 jul.** Las otras difieren entre 0,3 y 4,3 m frente al 16 jul; esto no mide todas las parejas. El 21 jul, también S2C, cuadra a 3 m. R13 reproduce 14,0 m en B8A y 14,3 m en B04. Una correlación de fase independiente sobre tres recortes estables también encuentra la corrección hacia el norte. El remuestreo de la banda B04 de 10 m no explica por sí solo el desfase de B8A.
- **Consecuencia para R07**: el desfase contribuye al error de SIFT afinado frente a otra fecha. La verdad usada es la rejilla de la escena de origen, no puntos de control en el terreno. No sabemos cuál de las fechas está mejor geolocalizada, ni podemos separar la geolocalización del producto y el procesado de nuestras copias. Las exportaciones reales conservan 5–6 m de error incluso frente al propio 24 jul (§4.1).
- **Consecuencia para otras fases**: cualquier comparación píxel a píxel entre el 24 jul y otra fecha, como el dNBR 16 → 24 jul o la evolución del incendio, hereda 0,7 px de desfase en los bordes. Conviene corregistrar primero con este mismo método, que tarda unos segundos por fecha.
- **La precisión propia del método** se ve en las consultas del 26 jul, cuya escena cuadra a 1,4 m con las dos referencias: tras el afinado, entre 0,5 y 2,1 m de error medio, una décima de píxel o menos.

## 4. La proyección de la exportación importa más que el emparejador

Las consultas sintéticas de Copernicus Browser se generaron en **EPSG:3857** (básica) y **EPSG:4326** (analítica). Sobre los 50 km de la escena, ninguna de las dos es afín respecto a UTM: la escala de Mercator cambia con la latitud y la cuadrícula UTM gira ~1° respecto al norte geográfico en esta longitud. La comprobación con exportaciones reales está en §4.1.

| Consulta (SIFT, afinada) | Afín en píxeles: error medio / máx. | Afín en el CRS elegido: error medio / máx. | CRS elegido |
|---|---|---|---|
| 26 jul `cb-basica-3857` | 23–25 / 72–73 m | **1,5 / 1,9–2,3 m** | EPSG:3857 ✔ |
| 26 jul `cb-analitica-4326` | 12–13 / 37–48 m | **2,1 / 2,9–3,3 m** | EPSG:4326 ✔ |
| 24 jul `cb-basica-3857` | 30–31 / 93–99 m | 15 / 15–16 m (el suelo del §3) | EPSG:3857 ✔ |
| 24 jul `cb-analitica-4326` | 20 / 40–50 m | 15–16 / 16–17 m (el suelo del §3) | EPSG:4326 ✔ |

- **La solución cuesta unas líneas** (`registro.georreferenciar`). Con los inliers del registro, se ajusta por mínimos cuadrados una afín de los píxeles de la consulta a cada CRS candidato (UTM 30N, 3857, 4326), con un recorte de atípicos, y se queda la de menor residuo. Todos los residuos se comparan en metros de UTM 30N, también cuando la referencia esté en grados o en Mercator. El residuo mide el ajuste a los inliers, no el error absoluto en el mapa.
- **Elige un modelo de ajuste.** Con SIFT, referencia completa y afinado, coincide con el CRS real en las 62 filas originales: 16 de 16 en las sintéticas (3857 o 4326) y 46 de 46 en el resto (UTM).
  - Necesita inliers precisos: la diferencia entre CRS son decenas de metros en los bordes. Con ORB acierta 8 de 16 sintéticas, y con el afinado DISK + LightGlue, 1 de 4. Si se equivoca de CRS, el error máximo sube a 20–90 m.
  - Con una huella pequeña los modelos pueden ser indistinguibles: R13 genera una huella UTM de 2 × 1,2 km con ruido de 1 m y se elige 4326. Los residuos son 1,3972 m (UTM), 1,3965 m (3857) y 1,3964 m (4326); aun eligiendo otro CRS, el error máximo es 0,50 m dentro de esa huella. No se debe presentar como una identificación segura del CRS de origen ni extrapolar esa precisión fuera de la huella.
- **El resultado es exactamente lo que llevaría un GeoTIFF**: un CRS y un `Affine` de rasterio. F2 puede guardar la PNG como GeoTIFF o pasar sus cuatro esquinas a una fuente `image` de MapLibre, que es exacta si el CRS es 3857.
- Esto coincide con [arXiv 2604.10217](https://arxiv.org/abs/2604.10217), que evalúa 24 emparejadores preentrenados en registro SAR-óptico: las decisiones de protocolo (modelo geométrico, teselado, filtrado de inliers) cambian el error hasta 33 veces para un mismo emparejador, más que cambiar de emparejador.

### 4.1. Exportaciones reales de R12 (revisión R13)

Los PNG analíticos True Color y SWIR tienen 1250 × 767 px y comparten malla con sus TIFF float32 en EPSG:4326: `round(clip(TIFF, 0, 1) × 255)` coincide en el 99,9994 % y el 99,9690 % de los valores, respectivamente; el resto difiere en 1 DN. La resolución es 0,000807495° × 0,000615853°, unos **68,56 × 68,37 m** en el centro. No son los 15 × 20 m de la consulta sintética.

`revision.py` mide el error frente a esa malla en los mismos 225 puntos UTM del experimento. Usa SIFT completo y afinado, con el render lineal de cada referencia y semilla 0:

| PNG real | Referencia | CRS elegido | Inliers afinados | Error medio / máximo | Residuo del ajuste |
|---|---|---|---|---|---|
| Analítica TC | 16 jul | EPSG:4326 | 2043 | 17,2 / 18,4 m | 24,9 m |
| Analítica SWIR | 16 jul | EPSG:4326 | 2561 | 17,3 / 17,7 m | 23,3 m |
| Analítica TC | 24 jul | EPSG:4326 | 2768 | 5,7 / 6,5 m | 24,3 m |
| Analítica SWIR | 24 jul | EPSG:4326 | 3251 | 4,9 / 6,8 m | 22,6 m |
| Básica TC | 16 jul / 24 jul | EPSG:3857 | 1486 / 2014 | Sin verdad independiente | 23,7 / 23,8 m |
| Básica SWIR | 16 jul / 24 jul | EPSG:3857 | 2021 / 2457 | Sin verdad independiente | 21,2 / 20,2 m |

La básica mide 1470 × 902 px. Que elija Mercator apoya esa proyección, pero no demuestra su malla exacta. La analítica real también cubre más que nuestra referencia: el error de su tabla incluye la extrapolación en ese margen. El residuo de los puntos emparejados y el error frente a una malla conocida son medidas distintas; no se deben intercambiar en la interfaz.

## 5. Escala y área cubierta: la referencia, a resolución completa

Cuando la consulta cubre poca área, como el zoom de 16 × 10 km a 10 m, reducir la referencia a 1600 px deja pocos rasgos en esa zona.

| SIFT con la referencia… | Rasgos de la referencia | Zoom a 10 m: inliers | Aceptadas | Tiempo por consulta |
|---|---|---|---|---|
| reducida a 1600 px, 8000 rasgos (primera prueba) | 8000 | 4–44 | 4 de 8 | 0,6 s |
| reducida a 1600 px, hasta 40.000 rasgos | los que salgan | 44–251 | 8 de 8 | 0,6 s |
| **completa (3864 px), 40.000 rasgos, FLANN** | 40.000 | **108–418** | 8 de 8 | 0,6 s |
| completa, sin límite (fuerza bruta) | ~200.000 | 450–1700 | 8 de 8 | 20–26 s |

- **Se recomienda la referencia completa**: con 44 inliers el margen sobre el mínimo de 25 es corto, y con la referencia completa el peor caso tiene 108.
- Los rasgos de la referencia se calculan una vez, en 1–1,7 s por imagen, y se pueden guardar. Con FLANN, emparejar contra 40.000 cuesta lo mismo que contra 8000 por fuerza bruta.
- SIFT aguanta las escalas probadas (de 1/3 a 2). ORB, DISK + LightGlue y LoFTR no aguantan el zoom de escala 2 frente a la referencia reducida.

## 6. Canal y referencia

**Canal.** Se empareja en gris (media de los tres canales) con CLAHE, para que renders distintos se parezcan. El True Color "L2A optimized" contra la referencia lineal acierta igual que el lineal.

| Inliers (mediana) | SIFT grueso, TC | SIFT grueso, SWIR | Con afinado, TC | Con afinado, SWIR |
|---|---|---|---|---|
| Consultas del 16 jul (sin fuego) | 2877 | 4234 | 3209 | 4237 |
| Del 24 jul (plumas hacia el NE) | 2272 | 2852 | 3163 | 3946 |
| Del 26 jul (gran pluma al sur) | 1270 | **2214** | 2131 | **3470** |

- El error es el mismo en los dos canales. El SWIR da más inliers siempre, y sobre todo con humo, porque B12 y B8A lo atraviesan y B04 pesa solo un tercio.
- **SWIR primero y True Color de respaldo.** Si la imagen "SWIR" del reto fuera otra composición (B12-B11-B8A o B12-B8-B4, variantes de `casos/`), no se parecería a nuestra referencia B12-B8A-B04: o se renderiza la referencia con esa misma composición desde `bandas.tif`, o se usa el True Color. No está probado.
- Probar solo con B8A (el canal verde del SWIR) no mejoró nada en el modo rápido.

**Referencia.** El 16 jul (antes del fuego) y el 8 ago (después) rinden igual.

| Afinado SIFT, mediana | Contra el 16 jul | Contra el 8 ago |
|---|---|---|
| Consultas del 24 jul | 14,4 m · 3886 inliers | 15,4 m · 3004 inliers |
| Consultas del 26 jul | 1,3 m · 2023 inliers | 1,8 m · 2912 inliers |

- Las diferencias de error son la geolocalización relativa de cada referencia (§3). La de inliers sigue al paisaje: el 26 jul ya tiene la gran cicatriz, que se parece más al 8 ago.
- **Recomendación: el 16 jul como principal**, porque también es la previa del dNBR y cubre toda la zona, **y el 8 ago de respaldo** si la primera se rechaza.

## 7. Emparejadores aprendidos: DISK + LightGlue y LoFTR

Con kornia 0.8.3 y torch 2.14 en CPU: DISK (pesos `depth`) con LightGlue, y LoFTR `outdoor`.

- **Solos, fallan donde importa.** No son invariantes a la escala: los dos rechazan el zoom ×2, y en CPU trabajan con imágenes reducidas (DISK a 1024 px, LoFTR a 840 px). Con un recorte reescalado dan 17–25 m frente a 8 m de SIFT.
- **Como afinado, no superan a SIFT**: 12 m de mediana con DISK + LightGlue y 7,8 m con LoFTR, frente a 3 m de SIFT. Además tardan 6,5–8 s frente a 1,1 s.
- **Por qué DISK no afina.** DISK, como ORB, devuelve posiciones en píxeles enteros, sin refinado subpíxel. Tras el registro grueso, lo que queda por corregir es menos de un píxel de su rejilla: los puntos caen en el mismo píxel en las dos imágenes, la corrección sale nula y se queda el error del grueso. Por lo mismo, da 0,0 m cuando consulta y referencia comparten rejilla. LoFTR sí refina por debajo del píxel, pero a 840 px.
- **Coste para la demo sin conexión**: torch ocupa 727 MB instalado, frente a 72 MB de OpenCV, y los pesos son 94 MB más (`~/.cache/torch/hub/checkpoints`), que habría que precargar. SIFT no necesita nada de eso.
- **Dónde sí tendrían sentido**: con modalidades distintas (SAR frente a óptico) o con apariencias muy diferentes. Es lo que evalúa arXiv 2604.10217, donde RoMa y XoFTR quedan en ~3 px de error. Nuestro caso, el mismo sensor y el norte arriba, es el terreno de SIFT.

## 8. Recomendación para F2

**Método** (`registro.py`, listo para portar):

1. **Antes del Día 1, por cada escena de la biblioteca** (Sierra Oeste 16 jul y 8 ago; Tres Cantos): gris con CLAHE del render SWIR lineal y del True Color, y `sift().extraer(img, referencia=True)` a resolución completa, con 40.000 rasgos. Son 1–1,7 s por imagen; se calculan al arrancar o se guardan en `.npz` (~20 MB por imagen).
2. **Con la imagen del reto** (la SWIR; el True Color de respaldo), por cada escena de la biblioteca:
   - `registrar(sift(), q, r, rasgos, lado_ref=10_000)`: el grueso.
   - Si `aceptado`, `registrar_fino(sift(), q, r, grueso)`.
   - Se queda la escena con más inliers. Si ninguna se acepta: "no reconozco la zona", y se sigue sin coordenadas, como en el escenario 1.
3. `georreferenciar(fino, transform_ref, "EPSG:32630")` devuelve `(crs, Affine, residuo_m)`. Es la georreferencia de la PNG, igual que la de un GeoTIFF.
4. **La True Color y la SWIR** del reto vienen del mismo encuadre en Copernicus Browser. Si miden lo mismo, comparten georreferencia. Si no (variante `tamanos-distintos`), se escala la afín por la razón de tamaños, o se registran las dos.

**Qué entrega a F2:**

- **Mapa**: la PNG como GeoTIFF con `(crs, Affine)`, o sus cuatro esquinas en lon/lat para una fuente `image` de MapLibre. Si el CRS es 3857, las esquinas son exactas.
- **Hectáreas**: se transforman a UTM 30N los polígonos detectados (en píxeles → `Affine` → CRS → UTM) y se mide ahí. En 3857 no se mide directamente: allí el área sale inflada por 1/cos²(lat), ×1,7 en Madrid.
- **Confianza para la interfaz**: los inliers, el residuo en metros de UTM 30N y el CRS elegido por el ajuste. El residuo no es una cota del error absoluto, y el CRS de origen puede quedar indeterminado. Los 15–16 m de la batería original no son una garantía: en la analítica real se miden 17–18 m frente al 16 jul (§4.1).

**Presupuesto**: la medición anterior anunciaba 1,2–1,4 s por imagen y escena, pero no guardó un desglose reproducible. En R13, `revision.py` mide **1,69–2,62 s por PNG real**, con la referencia preparada, dos hilos de OpenCV y la máquina compartida. Incluye lectura, gris con CLAHE, grueso, afinado y elección de CRS; excluye la preparación de la referencia (**4,06–4,62 s**, lectura y rasgos incluidos), la carga de dependencias y la evaluación contra la verdad. `Registro.segundos` solo acumula grueso y afinado. Los tiempos de cada etapa quedan en `resultados.json` → `revision_r13`; para el presupuesto de 10 s hay que preparar la biblioteca antes del análisis.

**Fuera de R07, pero sale de aquí**: corregistrar las fechas entre sí antes de comparar píxel a píxel (dNBR, evolución). `desfase.py` hace esa medida, y el 24 jul necesita corregir 0,7 px.

## 9. Cómo reproducirlo

Desde la raíz del repo, con `data/external/` regenerado (ver `docs/preparacion.md` §4):

```bash
# Pruebas: convenciones de medio píxel de los 4 métodos, afinado, rechazo y elección de CRS
uv run --with pytest --with-requirements research/prototipos/r7-registro/registro.py pytest research/prototipos/r7-registro
# Experimento completo (~16 min en CPU; --rapido: solo SIFT y ORB, ~3 min)
uv run research/prototipos/r7-registro/experimento.py
# Desfase entre fechas (§3)
uv run research/prototipos/r7-registro/desfase.py data/external/sentinel2/sierra-oeste-2026 2026-07-16_S2A
# Revisión R13: exportaciones reales, tiempos por etapa, CRS ambiguo y contraste del desfase
uv run research/prototipos/r7-registro/revision.py
```

`experimento.py` deja el detalle por consulta en [`resultados.json`](../prototipos/r7-registro/resultados.json) y la tabla del §2 por la salida estándar. La primera ejecución descarga torch para CPU y los pesos de DISK, LightGlue y LoFTR (94 MB en `~/.cache/torch`); SIFT y ORB solo necesitan OpenCV.

`revision.py` añade `revision_r13` a `resultados.json`, conserva las filas originales y tarda **58,26 s**. Las pruebas con datos locales se omiten si faltan sus archivos.

## 10. Límites

- **Las tablas originales usan exportaciones sintéticas.** R13 añade los PNG reales de R12 (§4.1), de una sola fecha y encuadre; no se ha repetido la comparativa de emparejadores con ellos ni se ha evaluado aquí el JPG real.
- **La verdad es la rejilla de la escena de origen.** La geolocalización absoluta de Sentinel-2 no se ha comprobado, porque no tenemos puntos de control en el terreno. Entre fechas difiere hasta 14 m (§3).
- **Una sola zona y dos fechas con fuego.** Tres Cantos solo se ha usado como negativa, no como referencia que tenga que acertar. Sin nubes: todas las escenas probadas están casi despejadas.
- **Solo la composición SWIR B12-B8A-B04.** Con otra composición llamada SWIR (B12-B11-B8A, B12-B8-B4) no se ha probado el registro. El True Color sirve de respaldo (§6).
- **R12 cubre un margen fuera de la referencia.** La analítica queda comprobada contra su TIFF en ese encuadre; no garantiza otros solapes. Fuera de los inliers la afín extrapola.
- **Sesgo subpíxel de los detectores**: con escala 2,5 entre consulta y referencia, SIFT, ORB y DISK se desvían 0,2–0,7 px (4–13 m a 20 m/px) en la textura sintética de las pruebas. El afinado lo evita, porque empareja a la misma escala. Es irrelevante frente al §3.
- **RoMa y Efficient LoFTR no se han probado.** RoMa es denso sobre DINOv2 y arXiv 2604.10217 le mide ~5 s por par, diez veces más que XoFTR (sin decir el hardware en el resumen); en CPU probablemente no cabría en el presupuesto de 10 s.
