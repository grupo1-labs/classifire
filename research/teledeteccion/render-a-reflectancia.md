# Del render a la reflectancia (R01)

R01. Investigación del 10 oct 2026. Prototipo y pruebas en [`research/prototipos/r1-render/`](../prototipos/r1-render/).

## En corto

- **Ninguna de las dos capas por defecto de Copernicus Browser es lineal ×2,5.** Lo dicen el evalscript de cada capa y los parámetros de los grafos openEO que usa la descarga, en el código fuente de Copernicus Browser:
  - True Color: script "L2A optimized".
  - SWIR: `HighlightCompressVisualizer(0, 0.4)` (aquí `hcv`). Es idéntico al lineal ×2,5 hasta ρ = 0,368 antes de cuantizar; el DN 235 abarca la rodilla. Por encima comprime hasta el recorte físico en 0,8, aunque el PNG alcanza DN 255 desde ρ ≈ 0,7894.
- **Las inversas de los cuatro renders están programadas y probadas.** En PNG, el error medio sin saturados frente a `bandas.tif` es de 0,0002–0,0009 de reflectancia, es decir, lo que da la cuantización a 8 bits. Incluyendo saturados, el MAE de B8A lineal llega a 0,0028.
- **El render importa sobre todo en el SWIR.** Con `hcv`, la regla de fuego del benchmark desde el PNG da IoU 0,78–0,97 frente a la misma regla sobre las bandas. Con el lineal ×2,5 que suponíamos, da 0,10–0,32, porque B12 y B8A se recortan en 0,4. El área quemada sale bien en los dos (IoU ≥ 0,91).
- **El JPEG es el gran riesgo, y es el formato por defecto de la descarga de Copernicus Browser.** Multiplica el error por 8–30 según la banda: el NBR pasa de 0,002 a 0,04 y la regla de fuego baja a IoU 0,44–0,82. El submuestreo de color 4:2:0 explica entre un tercio (NBR) y tres cuartos (fuego) del daño. El JPG real (calidad 92) pierde aún más: frente a su propio PNG, el fuego da IoU 0,38 (§7).
- **El render se estima con una heurística sobre las dos imágenes.** Se supone que B04 está en las dos, y el pico en DN 255 ayuda a separar el lineal de `hcv`. Sin suficientes píxeles claros devuelve `desconocido`. En 44 casos de prueba:
  - el SWIR acierta 44 de 44;
  - el True Color acierta 39 y devuelve `desconocido` en 5: los 4 casos sin B04 y un recorte sin suficientes píxeles claros. Ya no etiqueta ese recorte erróneamente como `hcv`.
  - Ningún caso tiene True Color `hcv`.
- **Confirmado con exportaciones reales (R12, §7).** El SWIR del 24 jul coincide con `hcv` (error máximo ≤ 3·10⁻⁸); B04 del True Color invertido coincide con el SWIR con p99 ≤ 3,4·10⁻⁸. Los PNG concuerdan con `round(x·255)` salvo diferencias de 1 DN y ya tienen el offset de −0,1 restado. Lo nuevo: por defecto no salen a la resolución nativa, sino a ~58–68 m/px.

## 1. Qué render aplica cada capa

| Capa (id en Copernicus Browser) | Render | Directa: ρ → v ∈ [0, 1] | Inversa: DN → ρ (y = DN/255) | Satura en | Δρ por nivel de 8 bits |
|---|---|---|---|---|---|
| **SWIR** (`6-SWIR`), también *False color*; y el True Color por defecto de EO Browser | `hcv` = `HighlightCompressVisualizer(0, 0.4)` | t = 2,5ρ; v = t si t ≤ 0,92; si no, v = 0,92 + (t − 0,92)·0,08/1,08; recorte a [0, 1] | ρ = 0,4·y si y ≤ 0,92; si no, ρ = 0,4·(0,92 + (y − 0,92)·13,5) | DN 255 ⇒ ρ ≥ ~0,7894 | 0,0016 en DN ≤ 234; 0,021 en DN 236–254; DN 235 cruza los dos tramos |
| **True Color** (`1_TRUE_COLOR`) | `cb_optimizado` = "Sentinel-2 L2A optimized" | `adj` (maxR = 3, midR = 0,13) → gamma 1,8 con gOff 0,01 → saturación ×1,2 (mezcla los canales) → recorte → sRGB | sRGB⁻¹ → x = m + (s − m)/1,2, con m la media de los tres canales → gamma⁻¹ → raíz pequeña de K·a² − (1 + y(2K − 1))·a + K·y = 0, con K = 0,13/3 → ρ = 3a | DN 255 a partir de ρ ≈ 2,4 (gris), o recorte de la mezcla (DN 0 o 255) en colores muy saturados | 0,0004 (ρ 0,01) · 0,0016 (0,1) · 0,0059 (0,3) · 0,018 (0,6) |
| *Highlight Optimized Natural Color* (`2_TONEMAPPED_NATURAL_COLOR`) | `hoc` | v = 2,9876031644·ρ si ρ ≤ 0,15; si no, ∛(0,6ρ) | ρ = y/2,9876 si y ≤ 0,448; si no, ρ = y³/0,6 | ρ ≥ 1,67 | 0,0013 hasta 0,15 · 0,0048 (0,2) · 0,0099 (0,6) |
| Ninguna por defecto: los scripts genéricos `swir-rgb` y `true_color` de custom-scripts | `lineal` ×2,5 | v = 2,5ρ, recorte | ρ = y/2,5 | DN 255 ⇒ ρ ≥ ~0,3992; recorte físico en 0,4 | 0,0016 |

- **Evidencia.**
  - La configuración en caché de la instancia S2 L2A preseleccionada ([`configuration.json`](https://github.com/eu-cdse/copernicus-browser/blob/4ee897e7103490f8f443cd82ffa1b3b8230dc240/src/assets/cache/configuration.json), v1.58.0, `lastUpdated` 2026-09-10). Las cuatro capas son idénticas en las ocho versiones comprobadas entre v1.21.5 (sep 2025) y v1.58.0.
  - El [README de custom-scripts](https://github.com/sentinel-hub/custom-scripts/blob/main/sentinel-2/true_color/README.md) dice lo mismo del True Color.
  - El script `hoc` de Copernicus Browser no es el de custom-scripts: este último es ∛(0,6ρ) puro, sin tramo lineal.
  - Una exportación real (R12, §7) comprueba el SWIR rojo con error máximo ≤ 3·10⁻⁸ y la coherencia de B04 entre las dos capas con p99 ≤ 3,4·10⁻⁸.
- **`hcv`.**
  - La documentación oficial ([Sentinel Hub](https://docs.sentinel-hub.com/api/latest/evalscript/functions/#highlightcompressvisualizer)) da la forma y siete puntos de control. El código del motor no es público.
  - Las constantes (rodilla 0,92, `clipPoint` 2) salen de una [copia de terceros](https://github.com/jonasViehweger/change-detection/blob/main/evalscripts/utils/eval_utils.js) que reproduce los siete puntos. La prueba `test_hcv_reproduce_los_ejemplos_de_la_documentacion` los comprueba.
  - Los grafos openEO en caché confirman los parámetros: `highlight_compression` con `maxInput 0.4` y `clipInput 0.8`, y `true_color` con `maxR 3`, `midR 0.13`, `sat 1.2`, `gamma 1.8` y `gOff 0.01`.
- **El nivel L1C cambia el True Color**: sat 1,3, gamma 2,3 y resta de Rayleigh. El SWIR es el mismo. Si el jueves las imágenes fueran L1C, habría que añadir esa inversa.

## 2. Cómo pasa a 8 bits la exportación

- **Process API** (evalscript, `sampleType` AUTO): DN = round(255·clamp(v, 0, 1)). Está [documentado](https://docs.sentinel-hub.com/api/latest/evalscript/v3/) el factor 255 y el recorte; el redondeo se deduce de la [FAQ](https://www.sentinel-hub.com/faq/how-are-values-calculated-within-sentinel-hub-and-how-are-they-returned-output) (0,25 → 64). Nuestros casos de prueba usan esa misma fórmula.
- **La descarga PNG/JPG/WebP de Copernicus Browser no pasa por el evalscript.** Cuando la imagen mide hasta 2500 px, va por openEO ([`openEOHelpers.js`](https://github.com/eu-cdse/copernicus-browser/blob/4ee897e7103490f8f443cd82ffa1b3b8230dc240/src/api/openEO/openEOHelpers.js), `window.useOpenEO = true`, activo al 100 % desde v1.21.2, el 10 sep 2025; en jul–ago 2025, solo en el 10–75 % de las descargas, al azar).
  - Los procesos `true_color` y `highlight_compression` del backend tienen los mismos parámetros. El backend describe `highlight_compression` como la función de `HighlightCompressVisualizer`, pero su código y su paso a 8 bits no son públicos.
  - Los grafos no devuelven `dataMask`, pero los PNG reales traen canal alfa (RGBA), opaco en toda la escena (R12). Como la escena no tiene huecos, no sabemos si el alfa marca los píxeles sin dato.
- **TIFF de 8 bits (analítica) de una capa visualizada**: el Browser multiplica por **256**, no por 255, y recorta. Para invertirlo, hay que dividir entre 256. Con bandas en bruto, el factor es 255.
- **Valores por defecto del diálogo de descarga** ([`ImageDownload.jsx`](https://github.com/eu-cdse/copernicus-browser/blob/4ee897e7103490f8f443cd82ffa1b3b8230dc240/src/Controls/ImgDownload/ImageDownload.jsx#L119-L147)):
  - **Básica**: **JPG**.
    - Con *captions*: barra superior del 4 % de la altura con título y fecha, barra de escala, crédito y logo de Copernicus.
    - Con *map overlays*: nombres de lugares.
    - **Todo se dibuja encima de los píxeles.** Proyección EPSG:3857 y tamaño de la ventana del mapa, así que hay remuestreo. En R12 salió a 1470 × 902 px, justo la resolución del zoom 11 de Web Mercator: 76,4 m/px de Mercator, unos 58 m sobre el terreno.
    - El JPEG lo recodifica el navegador con su calidad por defecto: doble compresión. Según sus tablas de cuantización, el JPG real sale con calidad 92 y submuestreo 4:2:0 (R12).
  - **Analítica**: JPG, EPSG:4326, resolución MEDIUM (20 m de Web Mercator, unos 15 m sobre el terreno en Madrid, con un tope de 2500 px antes de dividir) y sin superposiciones (el logo está desactivado). Requiere iniciar sesión. **Los ~15 m solo valen para zonas de menos de ~19 km de ancho.** El código parte del tamaño a 10 m de Web Mercator, el límite de S2 L2A, y recorta el lado largo a 2500 px ([`getImageDimensionFromBoundsWithCap`](https://github.com/eu-cdse/copernicus-browser/blob/4ee897e7103490f8f443cd82ffa1b3b8230dc240/src/Controls/ImgDownload/ImageDownload.utils.js#L156-L208)). Después divide entre 4 (LOW), 2 (MEDIUM) o 1 (HIGH) ([`RESOLUTION_DIVISORS`](https://github.com/eu-cdse/copernicus-browser/blob/4ee897e7103490f8f443cd82ffa1b3b8230dc240/src/Controls/ImgDownload/consts.ts#L93-L98)). Con la zona de R12, de 86 km de ancho:
    - **MEDIUM**, la opción por defecto: 1250 × 767 px, ~68 m/px. Es lo que marcaba el diálogo y lo que salió.
    - **HIGH**: 2500 × 1535 px, ~34 m/px. **LOW**: 625 × 383 px, ~137 m/px. Deducido del código, sin probar.
    - **CUSTOM** pide los m/px (10 × 10 por defecto) y da error si la imagen pasa de 2500 px.
  - **Efectos** (gain, gamma, rangos RGB): por defecto neutros, y entonces no se aplica nada.
- **Offset −0,1 (baseline 04.00): Copernicus Browser lo resta.** Medido en R12 (§7):
  - el B12 en bruto exportado coincide con nuestras `bandas.tif`, que ya lo restan: la mediana de la diferencia es +0,0004 y, sobre el agua, da 0,0404 frente a 0,0402;
  - la descarga básica también lo resta: sus medias por canal están a menos de 5 DN de las de la analítica, y sin restarlo el azul del SWIR (B04) subiría ~64 DN.

  Antes de R12 solo estaba documentado para la Process API (`harmonizeValues = true` por defecto, que además recorta los negativos a 0) y se deducía del [foro de Sentinel Hub](https://web.archive.org/web/2024/https://forum.sentinel-hub.com/t/sentinel-2-processing-baseline-changes-and-harmonizevalues/4635) (2021–2022). Un hilo del foro de CDSE (5417, ago 2026) apuntaba a que en el visor no se restaba.

## 3. Las inversas y cómo se han probado

- **Código**: [`render.py`](../prototipos/r1-render/render.py).
  - `RENDERS` asocia cada render a su par (directa, inversa).
  - Cada inversa devuelve la reflectancia y una máscara de píxeles saturados: 0 o 255 en cualquier canal, en los cuatro renders. Los negativos también se recortan al pasar a 8 bits.
  - La máscara es conservadora: los extremos pueden venir del redondeo, sin recorte físico. En `cb_optimizado`, un canal recortado invalida la inversión conjunta de los tres; sus estimaciones ya no son cotas independientes.
- **Pruebas**: [`test_render.py`](../prototipos/r1-render/test_render.py), [`test_revision.py`](../prototipos/r1-render/test_revision.py) y [`test_fuentes_locales.py`](../prototipos/r1-render/test_fuentes_locales.py). La revisión R13 añade bordes, tipos, máscaras vacías y contraste con datos reales; estos últimos se omiten si faltan en la máquina. Ejecutar con `uv run --with numpy --with pytest --with rasterio --with pillow --with scipy pytest research/prototipos/r1-render`; el comando anterior, solo con numpy y pytest, ya no basta.
  - `cb_optimizado` reproduce, con un error menor de 1e-12, una transcripción línea a línea del script JS.
  - `hcv` reproduce los 7 ejemplos de la documentación.
  - Directa → inversa sin cuantizar devuelve la reflectancia exacta (1e-9) en los cuatro renders, fuera de los píxeles recortados.
  - La cuantización lineal queda acotada a medio escalón.
  - La detección acierta las 8 combinaciones True Color × SWIR en una escena sintética.
- **Casos de prueba**: [`scripts/generar_casos.py`](../../scripts/generar_casos.py) añade estas variantes:
  - `true-color-cb-optimizado`;
  - **`cb-por-defecto`**: las dos capas por defecto de Copernicus Browser, el caso más probable el jueves;
  - `cb-por-defecto-jpg`, en JPEG con calidad 90.

  Además, `true-color-hoc` pasa a la versión de Copernicus Browser.

## 4. Errores medidos frente a `bandas.tif`

**Datos.**
- Escenas Sentinel-2 L2A a 20 m: 9,9 Mpx válidos en las de la Sierra Oeste (3864 × 2564) y 1,3 Mpx en Tres Cantos (1278 × 1009).
- Las tres escenas de partida: 24 jul y 26 jul de 2026 (Sierra Oeste, con incendio activo) y 13 ago de 2025 (Tres Cantos, ya sin fuego activo).
- Como control, el 16 jul de 2026, antes del incendio de la Sierra Oeste. Aun así, la regla de fuego ve 695 px en el recuadro, que no se han revisado (otros focos o falsos positivos; es cosa de R05).

**Reproducir.**
```bash
uv run scripts/generar_casos.py data/external/sentinel2/sierra-oeste-2026/2026-07-16_S2A data/external/casos/sierra-oeste-2026-07-16
uv run research/prototipos/r1-render/experimento.py data/external/casos/sierra-oeste-2026-07-16 \
    data/external/casos/sierra-oeste-2026-07-24 data/external/casos/sierra-oeste-2026-07-26 data/external/casos/tres-cantos-2025-08-13
```
El detalle queda en [`resultados.json`](../prototipos/r1-render/resultados.json).

Cada celda da el MAE sin saturados, el p99 del error absoluto sobre todos los válidos y el % de píxeles en 255 de esa banda. Las escenas van en este orden: 16 jul · 24 jul · 26 jul · 13 ago. El MAE excluye píxeles con algún canal en 0 o 255; en `cb_optimizado`, los ceros son casi siempre B02. `resultados.json` guarda además el porcentaje conjunto de extremos en cualquiera de los tres canales.

| Render | Banda | 16 jul | 24 jul | 26 jul | 13 ago |
|---|---|---|---|---|---|
| TC `cb_optimizado` PNG | B04 | 0,0005 / 0,0020 / 0 | 0,0005 / 0,0020 / 0 | 0,0005 / 0,0019 / 0 | 0,0006 / 0,0021 / 0 |
| | B03 | 0,0004 / 0,0013 / 0 | 0,0004 / 0,0014 / 0 | 0,0005 / 0,0017 / 0 | 0,0004 / 0,0013 / 0 |
| | B02 | 0,0002 / 0,0009 / 0 | 0,0003 / 0,0011 / 0 | 0,0004 / 0,0030 / 0 | 0,0003 / 0,0010 / 0 |
| TC `hoc` PNG | B04 | 0,0006 / 0,0025 / 0 | 0,0006 / 0,0025 / 0 | 0,0007 / 0,0025 / 0 | 0,0008 / 0,0026 / 0 |
| TC `lineal` PNG | B04 (B03 y B02 dan el mismo MAE y p99) | 0,0004 / 0,0008 / 0,27 | 0,0004 / 0,0008 / 0,12 | 0,0004 / 0,0008 / 0,07 | 0,0004 / 0,0008 / 0,13 |
| TC `cb_optimizado` JPG 90 | B04 | 0,0071 / 0,033 / 0 | 0,0066 / 0,031 / 0 | 0,0061 / 0,028 / 0 | 0,0074 / 0,033 / 0 |
| **SWIR `hcv` PNG** | B12 | 0,0005 / 0,0049 / 0,00 | 0,0005 / 0,0051 / 0,13 | 0,0005 / 0,0031 / 0,05 | 0,0005 / 0,0047 / 0,01 |
| | B8A | 0,0009 / 0,0094 / 0,01 | 0,0009 / 0,0093 / 0 | 0,0008 / 0,0089 / 0 | 0,0008 / 0,0090 / 0 |
| | B04 | 0,0004 / 0,0008 / 0,01 | 0,0004 / 0,0008 / 0 | 0,0004 / 0,0008 / 0 | 0,0004 / 0,0008 / 0 |
| SWIR `lineal` PNG | B12 | 0,0004 / 0,0014 / 1,04 | 0,0004 / 0,0010 / 1,03 | 0,0004 / 0,0008 / 0,76 | 0,0004 / 0,0008 / 0,78 |
| | B8A | 0,0004 / **0,070** / **5,65** | 0,0004 / 0,062 / 5,07 | 0,0004 / 0,052 / 3,80 | 0,0004 / 0,046 / 4,12 |
| SWIR `hcv` JPG 90 | B12 | 0,011 / 0,047 / 0,01 | 0,011 / 0,049 / 0,06 | 0,011 / 0,046 / 0,01 | 0,010 / 0,047 / 0,02 |
| | B8A | 0,013 / **0,141** / 0,05 | 0,012 / 0,143 / 0,05 | 0,010 / 0,111 / 0,02 | 0,010 / 0,108 / 0,02 |

- **En PNG sin recorte, el error procede de la cuantización**: medio escalón de la tabla del §1 en píxeles grises, salvo el intervalo que cruza la rodilla de `hcv` (DN 235).
  - En `cb_optimizado`, con colores intensos, el canal oscuro llega a 2–4 veces su medio escalón, porque la inversa de la saturación le pasa parte de la cuantización de los canales claros.
  - El True Color `cb_optimizado` es más fino que el lineal en los oscuros, a costa de los claros.
  - En `hcv`, el p99 de B8A (0,009) sale de la vegetación con NIR > 0,37, que cae en el tramo comprimido de 0,021 por nivel.
- **El SWIR lineal recorta B8A en el 3,8–5,7 % de los píxeles**: vegetación densa con NIR ≥ 0,4. También recorta B12 en el ~1 %: suelos claros y fuego.
- **El JPEG multiplica el error por 8–30** según la banda.

## 5. Índices desde el PNG frente a las bandas

- **Reglas usadas.**
  - Regla de fuego activo del benchmark (arXiv 2609.16199): semilla `ρ12 ≥ 0,35 y ρ12/ρ8A ≥ 4`, candidato `ρ12 ≥ 0,25 y ≥ 2`, crecimiento de 2 pasos y grupos de al menos 2 px. Nuestra implementación crece con vecindad de 4 y agrupa con vecindad de 8; no se ha contrastado con el código del benchmark. Las dos máscaras usan la misma regla, así que la comparación es coherente.
  - Máscara de quemado simple: `NBR(B8A, B12) < −0,25`, el umbral del script de Pierre Markuse.
  - El NBR usa flotantes y devuelve `NaN` con denominador cero, reflectancias negativas o no finitas; esos píxeles no entran en sus errores ni en quemado. La regla de fuego excluye negativos y no finitos. Con NIR exactamente cero conserva el límite positivo del cociente (+∞): es una decisión del prototipo, no evidencia independiente de fuego. Un NIR positivo muy pequeño se divide sin añadir un épsilon.
- **La referencia** es la misma regla aplicada a `bandas.tif`, no la verdad de campo de EMS. Lo que se mide es lo que pierde el PNG, no si la regla acierta.

Cada celda da el MAE del NBR, el IoU del fuego (píxeles en bandas → en PNG) y el IoU del área quemada (error de área).

| Caso | 16 jul (antes del incendio) | 24 jul | 26 jul | 13 ago |
|---|---|---|---|---|
| **`cb-por-defecto`** (PNG) | 0,0018 · **0,97** (695→677) · 0,96 (−1,0 %) | 0,0019 · **0,92** (20 935→19 301) · 0,99 (−0,2 %) | 0,0018 · **0,78** (8782→6897) · 0,99 (−0,1 %) | 0,0017 · sin fuego (0→0) · 0,99 (−0,2 %) |
| `cb-por-defecto-jpg` (JPG 90) | 0,043 · 0,82 · 0,42 (+7,6 %) | 0,042 · 0,64 · 0,77 (−5,6 %) | 0,041 · 0,44 · 0,80 (−6,8 %) | 0,034 · sin fuego · 0,78 (−3,5 %) |
| `png-lineal` (SWIR lineal) | 0,0035 · 0,32 (695→221) · 0,91 (−5,6 %) | 0,0038 · 0,19 (20 935→3886) · 0,97 (−1,7 %) | 0,0032 · 0,10 (8782→922) · 0,99 (−0,7 %) | 0,0027 · sin fuego · 0,98 (−1,3 %) |
| `jpg` (lineal, JPG 85) | 0,044 · 0,18 · 0,49 | 0,044 · 0,13 · 0,76 | 0,044 · 0,07 · 0,78 | 0,035 · sin fuego · 0,78 |

**De dónde sale cada pérdida.** Se reproduce con:
```bash
uv run research/prototipos/r1-render/diagnostico.py data/external/sentinel2/sierra-oeste-2026/2026-07-16_S2A \
    data/external/sentinel2/sierra-oeste-2026/2026-07-24_S2C data/external/sentinel2/sierra-oeste-2026/2026-07-26_S2A \
    data/external/sentinel2/tres-cantos-2025/2025-08-13_S2B
```

| Variante (IoU del fuego) | 16 jul | 24 jul | 26 jul | 13 ago |
|---|---|---|---|---|
| Bandas con techo 0,4, sin cuantizar (lo que deja el lineal) | 0,32 | 0,19 | 0,11 | — |
| Bandas con techo 0,8, sin cuantizar (lo que deja `hcv`) | 0,98 | 0,92 | 0,78 | — |
| PNG `hcv` (techo + cuantización) | 0,97 | 0,92 | 0,78 | — |
| PNG `hcv`, contando B12 = 255 como semilla | 0,78 (+206 px) | **0,98** | **0,96** | 0 px → 87 px falsos |
| JPEG 90 con 4:2:0 (lo habitual) | 0,82 | 0,64 | 0,44 | — |
| JPEG 90 sin submuestreo (4:4:4) | 0,89 | 0,83 | 0,70 | 0 px → 17 px |
| JPEG 95 sin submuestreo (4:4:4) | 0,94 | 0,86 | 0,73 | 0 px → 11 px |

- **La mayor parte de la pérdida del PNG viene de la saturación.**
  - Con lineal, el techo 0,4 da valores próximos a los del PNG, pero no idénticos.
  - Con `hcv`, el techo 0,8 da 0,784 frente a 0,779 del PNG: la cuantización cuesta ~0,005.
  - Dos tercios de los píxeles que se pierden son llama intensa con B12 ≥ 0,79. Se quedan en 0,8 y su cociente con B8A (0,24–0,28 de mediana en esos píxeles) baja de 4.
  - El tercio restante tiene B12 < 0,79. Cae porque crecía desde esas semillas.
  - El 24 jul, el experimento da 19 301 px y el diagnóstico 19 298 px para el mismo PNG. La diferencia viene de que `generar_casos.py` trabaja en float32 y el diagnóstico en float64: en los empates de redondeo, el 0,09 % de los píxeles cambia 1 DN.
- **Contar el B12 saturado como semilla recupera casi todo el fuego** el 24 y el 26 jul. A cambio, añade 206 px el 16 jul (el IoU baja de 0,97 a 0,78) y 87 px en Tres Cantos, donde la regla sobre las bandas no ve fuego. Es una decisión para F1 y R05.
- **En el JPEG, el submuestreo de color 4:2:0 explica el 47–76 % de la pérdida en la regla de fuego y el ~37 % del error del NBR.** Las reglas son cocientes entre canales y el submuestreo los mezcla entre píxeles vecinos. El resto es la compresión DCT. En Tres Cantos, quitar el submuestreo añade incluso 11–17 px falsos.

## 6. Detección automática del render

`render.detectar_render(tc, swir)` devuelve el render del True Color, el del SWIR y el detalle (residuos y picos).

1. **True Color**: invierte el canal rojo con cada hipótesis (`lineal`, `hoc`, `cb_optimizado`) y lo compara con B04, que es el canal azul del SWIR.
   - Bajo la rodilla (DN < 235), B04 vale DN/255·0,4 tanto en lineal como en `hcv`.
   - Gana la hipótesis con la menor mediana de |Δρ|. Si ninguna baja de 0,02, devuelve `desconocido`. Ocurre en los cuatro casos completos B12-B11-B8A probados; un residuo bajo no demuestra que el SWIR lleve B04.
2. **Lineal frente a `hcv`** (en el SWIR, y en el True Color si salió lineal): `pico_255` divide los píxeles en 255 entre los de 236–254, en el canal con más píxeles en ese tramo.
   - En lineal, el cociente sale alto, porque 255 recoge todo lo que pasa de 0,4 y 236–254 solo ρ 0,39–0,40.
   - En `hcv` sale casi 0, porque 236–254 cubre ρ 0,39–0,78 y 255 solo ρ ≥ 0,79.
   - Umbral 0,1. Con menos de 1000 píxeles en 236–255, o con un único nivel claro, devuelve `desconocido`. Un recorte uniforme, blanco o gris, tampoco distingue los renders. Elegir después `hcv` por ser el preset habitual es una suposición. Las dos inversas empiezan a diferir en DN 235, que no entra en ese histograma.
   - El pico se calcula sobre la imagen entera, porque el mínimo de 1000 es absoluto. Los residuos del punto 1 se calculan sobre una muestra de ~1 Mpx.

   Valores de `pico_255` en las 14 escenas descargadas, renderizadas en PNG nativo, y en los casos de prueba:

   | | Lineal | `hcv` |
   |---|---|---|
   | SWIR | 0,91–2,3 (0,36 en JPEG) | ≤ 0,016 (el 23 jul, con un 38 % de nubes) |
   | True Color | 0,55–8,0 (0,18 reescalado) | ≤ 0,18 (el 23 jul, con nubes) |

   En el SWIR, el margen es amplio. **En el True Color no lo hay**: con nubes, un `hcv` puede salir lineal, y un lineal reescalado puede salir `hcv`. Solo cambia la inversa de los píxeles más claros (ρ > 0,37: nubes, humo denso), así que no afecta al fuego.

**Resultado en los casos de prueba** (4 escenas × 11 casos con True Color y SWIR):
- **SWIR: 44 de 44.**
- **True Color**: identifica 39 y devuelve `desconocido` en 5: los 4 `swir-b12-b11-b8a` y el recorte sin muestra suficiente.
- **Ningún caso tiene True Color `hcv`**, así que esa rama solo está probada en la escena sintética y en la tabla de picos de arriba.
- **Margen de los residuos.** La hipótesis correcta da 0–0,0085. La siguiente:
  - con True Color `cb_optimizado`: ≥ 0,10;
  - con lineal: ≥ 0,015, frente a `hoc`. El margen más estrecho es el JPEG lineal (0,0078 frente a 0,018).
- **El antiguo fallo** era `recorte-reescalado` del 26 jul: menos de 1000 píxeles en 236–255 por canal hacían elegir `hcv` en vez de lineal. Ahora devuelve `desconocido`; imponer `hcv` seguiría invirtiendo mal los píxeles con DN ≥ 235. No cambia el SWIR ni la regla de fuego.
- **Coste** en una escena de 3864 × 2564: la detección tarda 0,8 s; las inversas, 1,6 s (`cb_optimizado`) y 0,5–0,65 s (`hcv`). Medido con la máquina ocupada por otras tareas.
- **Respaldo débil.** Si el SWIR no trae B04, la mediana del True Color separa `cb_optimizado` (122–143) del resto (45–85). No distingue lineal de `hoc`.

## 7. Contraste con exportaciones reales

**Hecho en R12** el 10 oct 2026. Se exportó la escena del 24 jul con las dos capas por defecto: la descarga básica en JPG y en PNG, la analítica en PNG y en TIFF float32, y el B12 en bruto en TIFF float32. Los archivos están en `data/external/cb-exportaciones/`, fuera de git.

**Reproducir.**
```bash
uv run research/prototipos/r12-exportaciones/comprobar.py data/external/cb-exportaciones \
    data/external/sentinel2/sierra-oeste-2026
```
Tarda unos 7 s. Sus `assert` fallan si deja de cumplirse algo de lo confirmado.

Tras R13, `nbr` devuelve `NaN` donde no está definido. R12 aún debe filtrar esos valores antes de promediar el JPG (§7); mientras tanto imprime `nan` en ese dato. La prueba `test_jpg_real_conserva_sus_cifras_al_excluir_nbr_indefinidos` reproduce las cifras siguientes con la muestra finita.

**Confirmado.**
- **Las comprobaciones radiométricas disponibles respaldan los renders del §1.**
  - `render.hcv(B12 en bruto)` reproduce el canal rojo del SWIR float32 con un error ≤ 3·10⁻⁸, también en el tramo comprimido y en el corte de ρ = 0,8.
  - `render.inv_cb_optimizado` sobre el True Color float32 da el B04 del SWIR con un p99 de 3,4·10⁻⁸ como cota (medido: 3,3426·10⁻⁸). Es una comprobación de B04, no de las otras dos bandas del True Color.
- **Paso a 8 bits**: `round(x·255)`, la fórmula de nuestros casos. Coincide en el 99,97 % (SWIR) y el 99,999 % (True Color) de los valores; el resto difiere en 1 DN.
- **El offset ya viene restado** (§2).
- **Un B12 en 255 es ρ ≥ 0,79**: 1065 px en 255 frente a 1064 px con ρ ≥ 0,79.
- **`detectar_render` acierta en los tres pares reales** (analítica PNG, básica PNG y básica JPG): `cb_optimizado` + `hcv`. En el JPG, con menos margen: residuo 0,012 (umbral 0,02) y `pico_255` del SWIR 0,067 (umbral 0,1).
- **La descarga básica** lleva dibujadas encima una barra superior de 36 de 902 filas (4,0 %), las etiquetas de carreteras y pueblos, la escala y los créditos.

**Nuevo.**
- **La resolución por defecto no es la nativa.** Con la zona entera en pantalla, la analítica sale a 1250 × 767 px (~68 m/px, EPSG:4326) y la básica a 1470 × 902 px (~58 m/px).
  - El grafo declara `downsampling: NEAREST`, pero no demuestra vecino más próximo sobre los 20 m nativos. En la B12 float32, R15 mide r = 0,9417 con ese vecino, 0,9696 con una media móvil 3×3 y 0,9905 con medias de bloques 3×3 alineados con la tesela (839.902 px; mejora de r frente al vecino: IC 95 % [0,0452, 0,0528], bootstrap espacial de bloques de 32×32 px; con 16×16 se mantiene). La vista general real de 40 m del COG da r = 0,9501 en su zona común. Los datos favorecen una reducción previa parecida a bloques de 60 m; no identifican el algoritmo ni la representación que leyó el servidor. Se reproduce con [`reduccion.py`](../prototipos/r12-exportaciones/reduccion.py), con `--cog` para incluir esa vista general.
  - El BILINEAR solo entra al exportar por debajo de 20 m/px, y eso sigue sin medir.
  - Las dos cifras siguen reglas del código (§2). La analítica por defecto mide 1250 px de lado largo en cuanto la zona pasa de ~19 km de ancho, y la básica sale a la resolución del zoom del mapa.
- **El JPG real pierde más que el simulado.** Sale con calidad 92 y 4:2:0. Frente al PNG de la misma vista, con las etiquetas en los dos:
  - error medio de 9 DN en el SWIR y de 4 DN en el True Color;
  - NBR con MAE 0,07 (p99 0,32);
  - quemado con IoU 0,57 y fuego con IoU 0,38.

  La simulación del §5 daba en el fuego 0,44–0,82 frente a las bandas, a 20 m y con calidad 90. Pasar a PNG, en cambio, apenas cuesta: el fuego del PNG frente al del float32 da IoU 0,99.
- **Los PNG traen canal alfa**, opaco en toda la escena.
- **En esta escena, el agua no baja de ρ ≈ 0,04.** El percentil 0,1 del B12 es 0,0365 con el offset ya restado. La comprobación que proponía el §8 (ρ < 0,02) habría saltado sin motivo; ya está corregida.

**Sigue abierto.**
- Una sola escena y un solo encuadre. Falta probar LOW, HIGH y otro zoom (las cifras del §2 salen del código), una escena con huecos (¿marca el alfa los píxeles sin dato?) y el TIFF de 8 bits (el factor 256 del §2).
- No se exportaron B8A ni B04 en bruto: el canal verde del SWIR no está comprobado, y el True Color solo por coherencia con el SWIR.
- La fecha y el offset se comparan con nuestras bandas de Earth Search, remuestreadas por vecino más próximo a ~68 m: r = 0,94 con el 24 jul y ≤ 0,80 con las otras 9 escenas.

## 8. Recomendación para F1 (carga de PNG)

1. **Supón por defecto lo de Copernicus Browser**: True Color `cb_optimizado` y SWIR `hcv`. Invierte con `render.inv_cb_optimizado` y `render.inv_hcv` antes de cualquier umbral. **Nunca apliques umbrales sobre los DN.**
2. **Al cargar, ejecuta `detectar_render` sobre las dos imágenes enteras (0,8 s).**
   - Antes, lleva el True Color a la malla del SWIR, como hace `experimento.leer_imagen` con `forma=`. Si miden distinto, lanza un error.
   - **SWIR**: si propone lineal (pico > 0,1), úsalo y regístralo como hipótesis. El margen observado depende de las escenas y del encuadre.
   - **True Color**: cambia el valor por defecto si los residuos dan otra familia (`hoc` o lineal/`hcv`). Entre lineal y `hcv` no te fíes de la detección: solo afecta a nubes y humo denso.
   - Si cualquiera de los dos da `desconocido`, conserva el preset supuesto para esa capa y avisa en la interfaz. No lo registres como render detectado.
3. **Trata el 255 como cota, no como valor.**
   - En `hcv`, un B12 en 255 significa ρ ≥ 0,79. Hay que marcarlo, no medirlo.
   - En el lineal, 255 es ρ ≥ 0,3992 aproximadamente por el redondeo; el recorte físico empieza en 0,4. En la práctica, la regla de fuego pierde gran parte de los píxeles.
   - El DN 0 también es una cota de recorte o cuantización. En `cb_optimizado`, si un canal llega a 0 o 255, considera poco fiable el píxel completo.
4. **Enmascara lo que no es imagen**:
   - si hay canal alfa, quítalo al cargar y úsalo como máscara cuando tenga ceros (en la exportación real es opaco en toda la escena);
   - sin canal alfa, el negro puro (0, 0, 0) es ambiguo: puede ser sin dato o un píxel válido oscuro cuantizado a cero. Se puede excluir del análisis por falta de información radiométrica, sin afirmar que es un hueco;
   - si es la descarga básica: la barra superior (4 % de la altura, medida en R12), la escala, el crédito y el logo de abajo, y las etiquetas.
5. **El offset ya viene restado** (R12, §2). No lo vuelvas a restar por un percentil alto. En la exportación completa, el percentil 0,1 del B12 invertido da 0,033–0,036, pero en su recorte superior izquierdo de 64 × 64 px da 0,0941 con el offset ya restado. Superar 0,07 depende también del terreno y del encuadre. Solo corrige un offset si lo establecen los metadatos o una referencia independiente.
6. **Si llega en JPG**, presenta las métricas con su incertidumbre (con el JPG real, NBR ±0,07). Prioriza el área quemada (IoU 0,57 frente a su PNG) sobre el fuego activo (0,38), y muestra el fuego como de baja confianza. Mitigar el JPEG es trabajo aparte.
7. **No supongas 20 m/px.** La exportación por defecto sale a ~58–68 m/px (§7) y depende del encuadre (§2). Para dar áreas en hectáreas hace falta la escala real (R07, situar las imágenes en el mapa). Una pista: si el lado largo mide 625, 1250 o 2500 px, probablemente es una descarga analítica a la que se aplicó el tope (LOW, MEDIUM o HIGH).

## 9. Qué es fiable desde los dos PNG

| Magnitud | PNG por defecto de Copernicus Browser | JPG por defecto | Notas |
|---|---|---|---|
| Reflectancia B02, B03, B04 | ✅ ±0,0005 | ⚠️ ±0,005 (p99 0,03) | B04 sale dos veces: sirve de control cruzado |
| B12, B8A hasta 0,3678 (DN ≤ 234) | ✅ ±0,0004 (máximo 0,0008) | ⚠️ ±0,01 (p99 de B8A 0,14) | Fuera del recorte inferior |
| B12, B8A desde ~0,36784 hasta ~0,79 (DN 235–254) | ⚠️ paso de 0,021 | ⚠️ | DN 235 cruza la rodilla: abarca ~0,36784–0,38706 y se estima como 0,37647 |
| B12 ≥ 0,79 | ❌ solo la cota | ❌ | Sin gradación de intensidad en la llama más fuerte (afecta a R03) |
| NBR (B8A, B12) | ✅ MAE 0,002 | ⚠️ MAE 0,04 | |
| Área quemada (NBR < −0,25) | ✅ IoU 0,96–0,99, área ±1 % | ⚠️ IoU 0,42–0,80, área ±8 % | |
| Fuego activo (regla del benchmark) | ✅/⚠️ IoU 0,78–0,97; pierde la llama intensa | ❌ IoU 0,44–0,82 | Mejora contando B12 = 255 como semilla (§5) |
| B11, B08, bordes rojos (B05–B07) | ❌ no vienen en los PNG | ❌ | Fuera del escenario 1: NHI, BAIS2 y la regla B11 + B12 > 1 de Markuse |
| dNBR / severidad | ❌ hace falta una imagen previa | ❌ | Escenario 2 |

Las cifras del JPG son de la simulación (calidad 90, a 20 m). El JPG real de la descarga básica pierde más frente a su propio PNG: NBR con MAE 0,07, quemado con IoU 0,57 y fuego con IoU 0,38 (§7).

## 10. Límites

- Solo hay una exportación real, de una escena y un encuadre (§7). El código de `hcv` es una copia no oficial, pero reproduce esa exportación con un error ≤ 3·10⁻⁸.
- **Los casos los renderizamos nosotros** desde Earth Search L2A, a 20 m y con remuestreo *nearest*. No reproducen el remuestreo, la proyección ni las superposiciones de la descarga real.
- Las tablas de los §4 y §5 usan un JPEG simulado con Pillow (libjpeg). El JPG real pierde más (§7).
- La "verdad" de fuego y quemado es la regla sobre las bandas, no EMS.
- **Solo hay dos escenas con fuego activo** (24 y 26 jul). La regla de fuego viene de un benchmark de California.
- Los casos de `generar_casos.py` se generan en float32: ±1 DN en el 0,1 % de los píxeles respecto al cálculo en float64.
