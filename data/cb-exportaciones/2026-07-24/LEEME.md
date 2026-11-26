# Exportaciones reales de Copernicus Browser del 24 jul 2026

Son las imágenes que exportó R12 de Copernicus Browser: Sentinel-2 L2A del **24 de julio de 2026** sobre la Sierra Oeste de Madrid, con las capas por defecto True Color y SWIR. Sirven para la aceptación del escenario 1 con lo que de verdad exporta el navegador.

Las imágenes y los evalscripts son copias byte a byte de los originales de R12 (`data/external/cb-exportaciones/`, fuera de git).

## Qué hay

| Carpeta | Descarga | Tamaño | Píxel sobre el terreno, en el centro | Malla |
|---|---|---|---|---|
| `analitica-png/` | analítica en PNG, resolución por defecto (MEDIUM) | 1250 × 767 px | 68,6 × 68,4 m | EPSG:4326, exacta: sale del GeoTIFF de la misma descarga |
| `basica-png/` | básica en PNG | 1470 × 902 px | 58,3 × 58,2 m | EPSG:3857 en el zoom 11, estimada por registro |
| `basica-jpg/` | básica en JPG, la de por defecto (calidad 92, 4:2:0) | 1470 × 902 px | 58,3 × 58,1 m | la misma que `basica-png/` |

- Cada carpeta lleva `true_color.<ext>`, `swir.<ext>` y `caso.json`.
- `true_color_evalscript.js` y `swir_evalscript.js` son los evalscripts por defecto de las dos capas.
- Las tres cubren la misma zona, de unos 86 × 52 km: de −5,005 a −3,996 de longitud y de 40,138 a 40,611 de latitud.

## Al cargarlas

- **El offset de −0,1 ya viene restado** por Copernicus Browser (R12).
- **Los PNG son RGBA** con el alfa opaco: hay que quitar el canal alfa. Los JPG son RGB.
- **La básica es una captura del mapa** y lleva dibujado encima:
  - una barra superior de 36 filas (`barra_superior_filas`, medida como en R05); la fila 36 es su borde y sale un 2–5 % más oscura;
  - etiquetas de carreteras y pueblos, la escala, los créditos y el logo.

  La analítica no lleva nada encima.
- **El píxel de la básica no es cuadrado**: mide 76,436 m de ancho en Web Mercator (zoom 11) y un 0,11 % más de alto, porque el navegador pinta en 902 filas un visor de 903 filas del zoom 11.

## El `caso.json`

| Clave | Qué es |
|---|---|
| `formato`, `ganancia`, `true_color`, `swir` | Como en los casos generados (`cb-por-defecto`). |
| `resolucion_m` | Lado del píxel sobre el terreno en el centro (media geométrica de ancho y alto). |
| `calidad_jpeg` | Solo en el JPG, sacada de sus tablas de cuantización. |
| `fuente` | La descarga de la que sale la imagen. |
| `escena_equivalente` | La escena S2C del mismo día en `data/external/`. |
| `crs`, `transform` | La malla de la imagen en un CRS en metros: los 6 coeficientes de un `Affine` de rasterio (a, b, c, d, e, f), en la esquina del píxel. |
| `crs_nativo`, `transform_nativo` | La misma malla en el CRS original de la descarga. |
| `caja_crs84` | [oeste, sur, este, norte]. |
| `caja_origen` | De dónde sale la malla. |
| `caja_error_px` | Solo en la básica: error del registro en píxeles. `rms_bloques`/`max_bloques` (mediana del residuo en 40 bloques: ~0,05 y ~0,13 px) es el error de la caja; `rms_por_punto`/`max_por_punto` es el ruido de cada rasgo SIFT. |
| `barra_superior_filas` | Filas de la barra superior; 0 en la analítica. |

**Por qué no lleva `escena` ni `recorte_px_*`.** `case_grid` coloca la imagen como un recorte escalado de la escena UTM, alineado con sus ejes. Aquí no sirve: en esta zona los meridianos giran −0,97° respecto a UTM, y con solo traslación y escala el error llega a 14,6 px (con un afín completo en UTM, a 2,5 px). La clave se llama `escena_equivalente` a propósito: así `case_grid` falla con `KeyError` en vez de dar una malla equivocada sin avisar. Hay que enseñarle a leer `crs` y `transform`.

**El CRS en metros.** Es una equirectangular esférica (`+proj=eqc`) en la analítica y una Mercator esférica (`+proj=merc`, EPSG:3857 por cos(lat_ts)) en la básica, con `lat_ts` en el centro y `+nadgrids=@null`. Así la malla nativa pasa a ellas con un afín exacto (residuo < 1e-6 m), y `ems_ground_truth` las acepta: proyectadas, en metros y no EPSG:3857. Frente a los metros geodésicos, el error de escala es como mucho de 0,49 % (analítica) y 0,60 % (básica; una Mercator esférica no baja de 0,54 % aquí). En el AOI de EMS, el error de área queda entre −0,06 % y +0,33 %.

## Cómo se sacó y se comprobó

`construir.py` lo comprueba todo con `assert`:

- El PNG analítico es su GeoTIFF float32 pasado a 8 bits, y esa malla coincide con la escena S2C (UTM) a ≤ 0,073 px.
- La básica se registra contra la analítica de su capa (SIFT sin la barra, RANSAC y mínimos cuadrados, modelo Web Mercator sin giro). True Color y SWIR dan la misma malla (< 0,05 px), así que cada caso lleva una sola. Sus esquinas caen a ≤ 0,20 px de los límites de la analítica.
- **Frente a EMS** (AOI03_DEL_M0, área quemada): el desplazamiento de −6 a +6 px que mejor casa con un indicador de quemado de la SWIR (B12 frente a B8A) es (0, 0) en los tres casos, < 0,2 px a subpíxel en los PNG y (−0,24, −0,42) px en el JPG. La correlación en el pico es 0,54–0,56 (con ruido, < 0,01) y baja al menos 0,016 con la malla a 3 px o más.
- Con un `case_grid` que lea `crs` y `transform`, `ems_ground_truth` da 8241 ha de área quemada en la analítica y 8246 ha en las básicas.

## Regenerar

```bash
uv run data/cb-exportaciones/construir.py   # desde la raíz del repo, ~35 s
```

Necesita en `data/external/` las exportaciones de R12 (`cb-exportaciones/`, locales), la escena `sentinel2/sierra-oeste-2026/2026-07-24_S2C` y `ems-emsr900/` (`docs/preparacion.md` §4). Si falla una comprobación, termina con error y no escribe nada. No toca este `LEEME.md`.

## Atribución y licencia

Contains modified Copernicus Sentinel data 2026, processed with Copernicus Browser. Los datos Copernicus Sentinel son de acceso libre y se pueden reproducir, distribuir y modificar citando la fuente (Reglamento Delegado (UE) n.º 1159/2013).

Rótulos de la básica: © OpenStreetMap contributors. Son la capa `Labels` de Copernicus Browser, teselas `OSMCartoLabelsEN` de GISCO hechas con datos de OpenStreetMap (ODbL). No se ha comprobado aparte la licencia de las teselas de GISCO.
