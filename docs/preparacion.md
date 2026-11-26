# Anexo técnico

Complementa el [README](../README.md), que explica los escenarios y la arquitectura. Aquí va el detalle técnico: qué traen las dos imágenes, en qué formatos pueden llegar, cómo se hace el triaje, cómo se amplía la biblioteca de referencia y cómo se monta el kit sin conexión.

## 1. La clave técnica: dos imágenes = cinco bandas

Las dos imágenes juntas equivalen a 5 bandas cuantizadas a 8 bits:

| Imagen | Bandas | Canal |
|---|---|---|
| True Color | B04 · B03 · B02 | R · G · B |
| SWIR | B12 · B8A · B04 | R · G · B |

B04 aparece en ambas, lo que sirve para alinearlas y para comprobar que son coherentes.

**Del píxel a la reflectancia.** Con un render lineal ×2,5, `reflectancia ≈ valor / 255 / 2,5`, que satura en reflectancia 0,4.

⚠️ El **True Color por defecto de Copernicus Browser no es lineal**. Usa el script L2A optimizado: contraste con compresión de luces, gamma, saturación y sRGB (copiado en `research/teledeteccion/sentinel-2.md`). Hay que invertirlo antes de calcular nada (R01). La **SWIR por defecto tampoco es lineal**: es `HighlightCompressVisualizer(0, 0.4)`, igual al lineal ×2,5 hasta ρ = 0,368 y comprimida por encima, hasta llegar a 255 en ρ ≈ 0,79 (R01, comprobado con las exportaciones reales de R12). Los tres pares oficiales llegaron con estos dos renders (§2).

Con la reflectancia ya recuperada, se pueden aproximar índices reales directamente desde las dos imágenes:

- **NBR**: con los canales G (B8A) y R (B12) de la imagen SWIR.
- **Regla de fuego activo** del benchmark de 2026: semilla si `ρ12 ≥ 0,35 y ρ12/ρ8A ≥ 4`; candidato si `ρ12 ≥ 0,25 y ρ12/ρ8A ≥ 2`. Los focos más calientes quedan en R = 255 (desde ρ ≈ 0,79 en la SWIR por defecto y desde 0,4 con un render lineal ×2,5), pero se siguen detectando.

Detalle de índices y umbrales en [research/teledeteccion/deteccion-incendios.md](../research/teledeteccion/deteccion-incendios.md).

## 2. Variantes de formato

Son las formas en que pueden llegar las imágenes dentro de cada escenario del README. La última columna es el caso de `scripts/generar_casos.py` que la simula, con un `caso.json` de parámetros reales. Las baterías generadas en `data/external/casos/` (§4) son anteriores a los pares oficiales y las usan las pruebas lentas.

**Los pares oficiales.** Los tres (`data/reto/`, llegaron el 15 oct) son la misma variante: A9 en JPEG, con la escala que da el encuadre (A2).

- **Render.** La True Color es la L2A optimizada, y la SWIR, HighlightCompress. `wildfire triage` los detecta en los tres, y el B04 cuadra entre las dos imágenes.
- **Formato.** JPEG de 8 bits con croma 4:2:0, y las dos imágenes del mismo tamaño: 9930×6141 en Ávila-Madrid y 2500×1546 en Niebla y La Mierla. Lo simulan `cb-por-defecto-jpg` (a 20 m) y `cb-por-defecto-60m-jpg` (a 60 m).
- **Sin escala ni coordenadas.** La escala depende del encuadre. Según el registro, es de 12,35 m/px en Ávila-Madrid, 12,8 en Niebla y 24,3 en La Mierla. La escala supuesta es de 20 m/px: falla como mucho ×1,6. La de antes, de 60 m/px, fallaba de 2,5 a 5 veces.
- **Lo dibujado encima.** Solo en la True Color de La Mierla: el logo de Copernicus, abajo a la derecha (unos 125×45 px). La carga no lo marca como lo dibujado encima (comprobado el 15 oct).

Las demás variantes siguen en la tabla porque la organización puede evaluar con imágenes que no conocemos.

![Catálogo visual de las variantes](diagramas/anexo-formatos.png)

| Variante | Escenarios | Cómo reconocerla | Qué implica | Caso simulado |
|---|---|---|---|---|
| A1. PNG/JPG con render lineal, sin coordenadas | 1·2 | 8 bits, 3 canales, sin CRS | Trabajar en color o con la reflectancia aproximada. Las hectáreas necesitan escala | `png-lineal`, `jpg` |
| A9. True Color **por defecto de Copernicus Browser** (L2A optimizado): **la de los tres pares oficiales** | 1·2 | Contraste y saturación "bonitos", sombras levantadas | Invertir la cadena no lineal antes de calcular índices (R1) | `cb-por-defecto`, `cb-por-defecto-jpg`, `cb-por-defecto-60m`, `cb-por-defecto-60m-jpg`. El de 60 m reduce antes del render con medias de bloques de 3×3 (esquinas en múltiplos de 60 m en UTM), como la descarga real de Copernicus Browser (R12, R15) |
| A2. Recorte o zoom arbitrario | 1·2 | Tamaño "de pantalla", sin barra de escala | Escala desconocida: situar la imagen comparándola con nuestras escenas (esc. 2), pedir la escala o usar una barra de escala si la hay | `recorte-reescalado` |
| A3. Las dos imágenes con tamaños distintos | 1·2 | Dimensiones diferentes | Corregistrar usando B04, común a ambas | `tamanos-distintos` |
| A4. Render no lineal (Highlight Optimized u otro) | 1·2 | Aspecto lavado, histograma comprimido | Estimar la curva antes de aproximar reflectancia (HOC: `cbrt(0,6·ρ)` por encima de ρ = 0,15 y `2,9876·ρ` por debajo; ver `hoc` en `research/prototipos/r1-render/render.py`) | `true-color-hoc` |
| A5. Otra composición llamada "SWIR" | 1·2 | Vegetación azul = B12-B11-B8A; vegetación verde = B12-B8A-B4 o B12-B8-B4 | Identificar la composición por los colores del agua, la vegetación y lo quemado antes de aplicar umbrales | `swir-b12-b11-b8a`, `swir-b12-b8-b4` |
| A6. GeoTIFF de 8 bits con coordenadas | 1·2, con mapa | Tiene CRS y geotransformación | Escala y mapa directos, sin situar la imagen. Sigue siendo una imagen pintada: los índices siguen siendo aproximados | `geotiff-8bit` |
| A7. Bandas en bruto | 3·4 | uint16/float, más de 3 bandas | Índices reales (NBR, regla de fuego activo; NHI si es L1C) | `bandas` |
| A8. Elementos superpuestos (leyenda, logo, fecha, barra de escala) | todos | Inspección visual. En los pares oficiales, el logo de la True Color de La Mierla | Enmascararlos; aprovechar la barra de escala y la fecha | Sin caso: revisar a mano |

## 3. Qué incendio es y triaje detallado

Los tres pares oficiales llegaron el 15 oct ([`data/reto/`](../data/reto/LEEME.md)).

| Incendio | Qué tenemos |
|---|---|
| **Ávila-Madrid, 26 jul 2026**, el par oficial principal. Es el incendio de la Sierra Oeste (EMSR900) | 10 escenas de la Sierra Oeste, de la previa del 16 jul a la posterior del 8 ago, y los productos de Copernicus EMS (EMSR900) como verdad de referencia. Se sitúa en el mapa por registro contra «Sierra Oeste 16 jul»: 1456 inliers, residuo de 10,9 m y 12,35 m/px. Nuestras escenas cubren el 40 % de su huella, pero el 97 % del área quemada y del fuego activo cae dentro (§4) |
| **Niebla (Huelva), 8 ago 2026**. EMSR913: la delineación M0, del 8 ago a las 06:43 (3.296 ha), y la M1, del 9 ago a las 12:48 (6.458 ha) | Su escena de referencia: «Niebla 5 ago», de Earth Search a 60 m. Se sitúa con 1162 inliers, un residuo de 18,1 m y 12,79 m/px. También su EMS (EMSR913, en la capa de la web), sus núcleos y su fondo de mapa (§4) |
| **La Mierla (Guadalajara), 21 jul 2026**. EMSR898: la delineación M1, sobre la misma pasada de Sentinel-2 del 21 jul a las 10:56 (26.728 ha) | Lo mismo, con «La Mierla 6 jul»: 1608 inliers, 19,1 m y 24,29 m/px. Su EMS es EMSR898 |
| Una imagen nueva, de una zona que no conocemos | Si se saben el lugar y la fecha, se añade su zona a la biblioteca (~5 min, con red). Si no, ver R35. Mientras no se sitúe, el resultado es el del escenario 1: en píxeles, sobre la imagen, con la escala supuesta solo para los filtros |

**El comando del triaje** lee los dos archivos sin analizarlos, en menos de 2 s:

```bash
cd backend && uv run wildfire triage <true_color> <swir>
```

Dice el formato de cada archivo, la ficha de la entrada, el render con sus pruebas, si cuadra el B04, una pista de escala y el escenario probable:

- «Sin georreferencia: escenario 1 o 2»: un par PNG o JPG.
- «Con georreferencia: escenario 1 o 2, con mapa»: un par GeoTIFF de 3 bandas, de 8 bits (A6) o float32. Sigue siendo de imágenes pintadas.
- «Escenario 3: bandas en bruto»: las bandas en bruto (A7).

Si la puerta de entrada no lee los dos archivos como par, el informe acaba con su error, que dice por qué.

Con los tres pares oficiales (15 oct), el informe dice lo mismo en los tres:

- JPEG, RGB de 8 bits;
- True Color L2A optimizada y SWIR HighlightCompress, las dos «✔ detectado»;
- escala y georreferencia, «✖ falta»;
- el B04 cuadra;
- «Sin georreferencia: escenario 1 o 2». Como los mentores permitieron los datos externos, es el escenario 2 ([ADR 0011](adr/0011-el-escenario-2-es-el-objetivo.md)).

**Comprobaciones del triaje.** El comando hace la 1 y la 3. De la 2 solo dice si el tercer canal de la SWIR es el B04. La 4 se mira a mano.

1. **Formato.** Tipo de archivo, dimensiones, nº de bandas, tipo de dato y CRS. → A1–A7.
2. **Composición SWIR.** Color del agua (negro), de la vegetación (¿verde o azul?) y de lo quemado. → A5.
3. **Render.** Histograma y aspecto (¿lavado?). → A4.
4. **Incendio y fecha.** Metadatos y nombre de archivo; comparar con las miniaturas de nuestras escenas (embalses, ríos). En los pares oficiales, la fecha va en el nombre (`2026-07-26-00_00_2026-07-26-23_59_…`).

### Según lo que llegue: coordenadas y mapa

Qué hacer según la entrada, con los comandos y las pruebas que lo cubren. Los pares oficiales llegaron en JPEG, sin coordenadas ni escala, y con permiso para usar todos los datos externos; una imagen nueva puede llegar de otra forma.

- Los comandos de `wildfire` se ejecutan desde `backend/` (`cd backend && uv run wildfire …`), y los de `scripts/`, desde la raíz del repo.
- La columna «Cómo está cubierto» nombra las pruebas. Las de aceptación de los escenarios usan los casos generados de la Sierra Oeste; con los pares oficiales están `tests/acceptance/test_official_pair_budget.py` (el tiempo) y `tests/registration/test_register_real.py` (el registro).

| Si… | Qué hacer | Coste | Cómo está cubierto |
|---|---|---|---|
| **Se permiten datos externos** (en el reto, todos) | `--external all` o, en la web, el interruptor «Datos externos»; `par-oficial.json` lleva `["all"]`. Sin la opción no se usa ninguno: `none` es el valor por defecto | Ninguno | Pruebas de la API y aceptación del 2 |
| **Llega un par JPEG** (los pares oficiales) | `wildfire triage tc.jpg sw.jpg` y luego, con Ávila-Madrid, `wildfire analyze tc.jpg sw.jpg --external all --date 2026-07-26 -o out/`: la carga del escenario 1 y el registro con la biblioteca | Ninguno | Aceptación del 1 y del 2 |
| Una imagen nueva llega en GeoTIFF de 8 bits o float32 | Nada: `wildfire analyze tc.tif sw.tif -o out/` lee la georreferencia del archivo | Ninguno | Lectura y aceptación del 3 |
| Llegan bandas en bruto | Nada: `wildfire analyze bandas.tif -o out/` (cadena E3; ver §4) | Ninguno | Lectura y aceptación del 3 |
| Llega un `.SAFE` o su `.zip` | A mano: se pasan sus JP2 como bandas, con `--reflectance-offset -1000` (§4, «Si llegan las bandas en bruto») | ~15 min | Procedimiento escrito |
| Un formato inesperado | Una carga nueva detrás de la puerta (`backend/src/wildfire/inputs/dispatch.py`). Hasta entonces, la puerta dice por qué no la lee | ~1 h | Error claro de la puerta |
| La entrada es enorme, en GeoTIFF o en bandas | `--window px:x0,y0,x1,y1` o `--window lonlat:lon0,lat0,lon1,lat1` | Ninguno | Lectura |
| **La imagen es grande**: Ávila-Madrid mide 9930×6141 (JPEG: no hay ventana) | El 15 oct, su resultado básico tardaba 11,5 s en el portátil del ponente ([ADR 0007](adr/0007-presupuesto-del-resultado-basico.md)). Con la medida por franjas de filas, 6,4 s en un portátil Ryzen 5 5600H (26 nov) | — | `backend/tests/acceptance/test_official_pair_budget.py` lo comprueba a tamaño real (falla si pasa de 10 s), y `make preflight` también mide este par |
| **Niebla y La Mierla, en la biblioteca** | Nada, si el portátil tiene preparadas sus escenas: `make preflight` lo dice. Si no, se bajan y se preparan ([§4, «Poner al día un portátil»](#poner-al-día-un-portátil)). Para una zona que no conocemos, [Añadir una zona a la biblioteca](#añadir-una-zona-a-la-biblioteca) o R35 | ~4 min | `tests/registration/test_register_real.py`: los tres pares oficiales, cada uno en su escena |
| La biblioteca no está preparada, o solo en parte | `wildfire library prepare`. Sin ninguna escena preparada, el análisis sale con «registration: no aplica: la biblioteca de referencia no está preparada (falta …)». Con parte, se sitúa contra lo preparado, y si no reconoce la zona, el motivo dice también lo que falta | ~1 min | API (`tests/api/test_registration_extra.py`) |
| **El incendio tiene otra activación de EMS**: Niebla, EMSR913, y La Mierla, EMSR898 | Su capa (`frontend/public/ems/`) va en git: la usa el contraste de la propagación. Los datos, para comparar: `uv run scripts/descargar_ems.py EMSR898 data/external/ems-emsr898`, y lo mismo con EMSR913. `uv run scripts/exportar_ems_web.py`, sin argumentos, rehace la capa con las tres activaciones | ~2 min (rehacer la capa, ~10 min más) | Pruebas del script (`scripts/test_exportar_ems_web.py`) |
| **No hay caja ni coordenadas** | El registro con la biblioteca. La CLI no tiene opción para declarar la caja a mano | — | Registro |
| **No hay escala** | Con el registro, la escala sale de la georreferencia. Sin él, las medidas van en píxeles, y los filtros usan la escala supuesta de 20 m/px, que en los tres pares falla como mucho ×1,6. Si alguien la da, `--scale-m` o el campo «Metros por píxel»; avisa si no cuadra con la georreferencia | Ninguno | Núcleo (el 5 %) |
| **La fecha va en el nombre del archivo** | `--date 2026-07-26` (Ávila-Madrid) o el campo «Fecha de la imagen»: sale en la ficha y el selector de EMS empieza en ella. `par-oficial.json` la lleva | Ninguno | Web (selector) |
| Una imagen nueva trae otra composición SWIR | Nada: se registra con la True Color | Ninguno | Registro |
| No hay internet | Nada: el fondo sale del PMTiles local (`data/external/fondo/pnoa.pmtiles`). `make preflight` comprueba que está | Ninguno | Web (respaldo) |
| Piden otro formato de entrega | [Pasar el GeoJSON a KML o a shapefile](#pasar-el-geojson-a-kml-o-a-shapefile) | ~5 min | Procedimiento escrito |
| **Se enseñan los pares oficiales sin analizar en directo** (plan B) | `make precompute` los pone en la galería con las opciones de `par-oficial.json` ([`data/reto/LEEME.md`](../data/reto/LEEME.md)). El tope de 25 MB cuenta los JSON comprimidos, como los guarda git: el `analysis.json` de Ávila-Madrid pesa 22 MB sin comprimir | — | `tests/cli/test_precompute.py`: el tope de 25 MB y que algún resultado traiga mapa, no que sea el oficial |

La galería (`frontend/public/results/`) trae los tres pares oficiales, con Ávila-Madrid el primero, y detrás «Sierra Oeste, 24 jul 2026», que abre la presentación. En la galería, las imágenes del mapa van a 2048 px como mucho y en WebP de calidad 80, para que quepa en git.

#### Añadir una zona a la biblioteca

Para situar en el mapa una imagen de una zona que no está en la biblioteca. La biblioteca tiene, por este orden, la Sierra Oeste (16 jul y 8 ago), que sitúa Ávila-Madrid; Tres Cantos (10 ago), de los casos de prueba; y La Mierla (6 jul) y Niebla (5 ago), que sitúan sus pares oficiales. Unos 5 min, con red.

1. **Poner la caja de la zona en `ZONAS` de `scripts/descargar_escenas.py`** (oeste, sur, este y norte, con margen alrededor de la imagen). A otro portátil que no tenga la escena, `wildfire library prepare` le da el comando que la baja, y ese comando la pide con `--zona`. Una prueba rápida (`tests/registration/test_library.py`) comprueba antes de subir que cada zona de la lista está en `ZONAS`.
2. **Bajar una escena de la zona**, mejor de antes del incendio y sin nubes (unos 2 min):

   ```bash
   uv run scripts/descargar_escenas.py data/external/sentinel2/<zona>-<año> <AAAA-MM-DD> --zona <zona>
   ```

   Deja una carpeta por fecha y satélite, `<AAAA-MM-DD>_<satélite>`. Si un día salen dos pasadas, se elige la que cubre la zona entera. Por defecto baja a 20 m; La Mierla y Niebla están a 60 m, con `--resolucion 60`, como en la sonda del triaje (abajo).
3. **Añadirla al final de `backend/src/wildfire/registration/library.toml`**: la Sierra Oeste 16 jul tiene que seguir la primera (el porqué, en el propio archivo).

   ```toml
   [[scene]]
   name = "<Zona> <día> <mes>"
   zone = "<zona>"
   date = "<AAAA-MM-DD>"
   scene = "<zona>-<año>/<AAAA-MM-DD>_<satélite>"
   resolution_m = 60  # solo si se bajó con --resolucion; sin la línea, 20
   ```

4. **Prepararla** (unos segundos): `cd backend && uv run wildfire library prepare --only "<Zona> <día> <mes>"`.
5. **Analizar con la biblioteca**: `uv run wildfire analyze tc.jpg sw.jpg --external reference_library -o out/`. La salida dice `registration: hecho`, y en `out/analysis.json`, `georeference.reference_scene` es el nombre de la escena. La API lee la lista en cada análisis: no hace falta reiniciar `make demo`.
6. **Subir `library.toml` y `descargar_escenas.py` al repositorio**, para que la tengan los demás. La preparación va fuera de git: cada portátil repite los pasos 2 y 4. `make preflight` le dice a cada uno que le faltan escenas por preparar.

**Ensayado el 14 oct** con Guadarrama, una zona que no estaba (`--bbox -4.10 40.68 -3.90 40.80`). La referencia fue la pasada S2A del 10 ago de 2025, y la imagen que nos darían, la S2C del 15 ago:

- la descarga de las tres pasadas (dos del 10 ago y una del 15), 2 min 4 s;
- la preparación, 1,3 s (3 MB);
- el análisis del 15 ago, 3,9 s: el registro, 2,7 s, contra «Guadarrama 10 ago», con 5437 inliers y un residuo de 3,1 m. Sus esquinas caen en la caja pedida.

La escena del ensayo no se quedó en la biblioteca.

**Probado el 15 oct con Niebla y La Mierla**, con el código de `main` y cada escena preparada fuera de `library.toml`. La sonda está en [`research/prototipos/triaje-15-oct/generalizacion/`](../research/prototipos/triaje-15-oct/generalizacion/) (`registrar.py` y `registros.csv`).

| Par | Escena de referencia (Earth Search, 60 m) | Inliers | Residuo | Escala | Caja de la imagen (lon; lat) |
|---|---|---|---|---|---|
| La Mierla | S2B del 6 jul | 1623 | 19,4 m | 24,3 m/px | −3,4205 … −2,6961; 40,9252 … 41,2628 |
| Niebla | S2A del 5 ago | 1160 | 17,8 m | 12,8 m/px | −6,8413 … −6,4790; 37,3996 … 37,5774 |

- Las escenas se bajaron con `--resolucion 60` y `--bbox -3.75 40.70 -2.40 41.50` (La Mierla, 114×89 km) o `--bbox -7.15 37.20 -6.15 37.80` (Niebla, 91×70 km). Cada fecha tardó 64–80 s, sin credenciales, y cada escena preparada pesa ~10–14 MB.
- El 6 jul de La Mierla trae dos pasadas; el registro usó la S2B.
- Cada registro tarda menos de 1 s.
- Ahora están al final de `library.toml`, y las preparadas son idénticas, byte a byte, a las de la sonda. Con la biblioteca entera, `wildfire analyze --external all` sitúa La Mierla contra «La Mierla 6 jul», con 1608 inliers, 19,1 m de residuo y 24,29 m/px, y Niebla contra «Niebla 5 ago», con 1162, 18,1 m y 12,79 m/px. La prueba lenta `tests/registration/test_register_real.py` lo comprueba con los tres pares.

#### Pasar el GeoJSON a KML o a shapefile

El GeoJSON es el que baja el botón «Descargar GeoJSON» de la pestaña «Mapa» (`incendio-<id>.geojson`). Este comando lo convierte en menos de 1 s, sin QGIS ni GDAL instalados:

```bash
uv run --no-project --with geopandas python - incendio-<id>.geojson <<'EOF'
import sys
from pathlib import Path

import geopandas as gpd

src = Path(sys.argv[1])
g = gpd.read_file(src)
g["reasons"] = g["reasons"].map(lambda r: None if r is None else ", ".join(r))  # un shapefile no admite listas
g.to_file(src.with_suffix(".kml"), driver="KML")
for kind, part in g.groupby(g.geom_type):  # un shapefile, un solo tipo de geometría
    part.to_file(src.with_name(f"{src.stem}-{kind.lower()}.shp"))
EOF
```

- **Lo que deja**, junto al GeoJSON:
  - `incendio-<id>.kml`;
  - dos shapefiles, porque un shapefile admite un solo tipo de geometría: `incendio-<id>-multipolygon.shp`, con las capas por nivel, e `incendio-<id>-point.shp`, con los trozos. Cada uno lleva sus `.dbf`, `.shx`, `.prj` y `.cpg`.
- **La primera vez baja geopandas** de PyPI. Con geopandas ya en la caché de uv, `uv run --offline …` funciona sin red.
- **Los avisos son normales**: en el shapefile, `area_min_ha` y `area_max_ha` pasan a `area_min_h` y `area_max_h` (10 letras como mucho), y `reasons` va como texto separado por comas. El KML conserva los nombres.
- **Lo que no viaja**: el miembro `analysis` de la colección (el id, la fecha y la georreferencia).
- **Las cifras buenas son `area_ha` y su horquilla**, no el área de la geometría:
  - en el ensayo (abajo), 3 de los 108 polígonos no son válidos;
  - el KML los deja igual, pero un shapefile no guarda qué agujero va en qué anillo y, al leerlo, el área de la geometría cambia hasta un 0,2 %;
  - si el SIG que lo recibe pide geometrías válidas, en QGIS se reparan con «Corregir geometrías» y el método «Estructura» («Web»). Cambia el área de la geometría hasta un 1 %.
- **Con QGIS**, sin el comando: se abre el GeoJSON, «Exportar → Guardar objetos como…» y el formato KML o ESRI Shapefile.

**Ensayado el 14 oct** con el GeoJSON de un caso de prueba, «Sierra Oeste, 24 jul 2026, en el mapa», bajado de la URL pública: 108 features y 1,1 MB.

- La conversión, en 0,7 s y con `--offline`, dio un KML de 1,5 MB con 108 features y los shapefiles con 6 y 102.
- Leídos de vuelta, todos van en EPSG:4326. Las áreas de la geometría del KML son las del GeoJSON. En el shapefile, dos de los seis polígonos se desvían un 0,09 % y un 0,22 %.

## 4. Kit sin conexión

`data/external/` no está en git: cada equipo necesita su copia local. Se regenera así, desde la raíz del repo (unos 35 min y ~9,2 GB):

```bash
uv run scripts/descargar_escenas.py data/external/sentinel2/sierra-oeste-2026 2026-07-16 2026-07-21 2026-07-23 2026-07-24 2026-07-26 2026-07-29 2026-08-02 2026-08-08
uv run scripts/descargar_escenas.py data/external/sentinel2/tres-cantos-2025 2025-08-10 2025-08-13 2025-08-15 --zona tres-cantos  # casos de prueba
uv run scripts/descargar_escenas.py data/external/sentinel2/la-mierla-2026 2026-07-06 --zona la-mierla --resolucion 60
uv run scripts/descargar_escenas.py data/external/sentinel2/niebla-2026 2026-08-05 --zona niebla --resolucion 60
uv run scripts/descargar_fondo.py
uv run scripts/descargar_relieve.py
uv run scripts/descargar_ems.py EMSR900 data/external/ems-emsr900
uv run scripts/descargar_ems.py EMSR898 data/external/ems-emsr898
uv run scripts/descargar_ems.py EMSR913 data/external/ems-emsr913
uv run scripts/descargar_nucleos.py
uv run scripts/descargar_ciudades.py --bbox -4.937 40.130 -3.488 40.812 --zona madrid-avila  # la ciudad de cada par oficial, con la caja de su imagen
uv run scripts/descargar_ciudades.py --bbox -6.842 37.399 -6.478 37.578 --zona niebla-huelva
uv run scripts/descargar_ciudades.py --bbox -3.421 40.925 -2.696 41.263 --zona la-mierla-guadalajara
(cd backend && uv run wildfire library prepare)
uv run scripts/descargar_propagacion.py --bbox -6.7207 37.4489 -6.6103 37.5327 --zona niebla-2026 --fecha 2026-08-08 --combustible worldcover  # la propagación de Niebla, con la caja de su incendio
uv run scripts/descargar_propagacion.py --bbox -3.4205 40.9252 -2.6961 41.5500 --zona la-mierla-2026 --fecha 2026-07-21 --combustible worldcover  # la de La Mierla, con la de su imagen alargada al norte: con la del incendio, el fuego modelado salía de la zona
uv run scripts/precalcular_capas_web.py  # las capas precalculadas de la web, con lo de arriba y el entorno del backend
uv run scripts/generar_casos.py data/external/sentinel2/sierra-oeste-2026/2026-07-16_S2A data/external/casos/sierra-oeste-2026-07-16  # casos de prueba
uv run scripts/generar_casos.py data/external/sentinel2/sierra-oeste-2026/2026-07-24_S2C data/external/casos/sierra-oeste-2026-07-24  # casos de prueba
uv run scripts/generar_casos.py data/external/sentinel2/sierra-oeste-2026/2026-07-26_S2A data/external/casos/sierra-oeste-2026-07-26  # casos de prueba
uv run scripts/generar_casos.py data/external/sentinel2/sierra-oeste-2026/2026-07-26_S2B data/external/casos/sierra-oeste-2026-07-26_S2B  # casos de prueba
uv run scripts/generar_casos.py data/external/sentinel2/tres-cantos-2025/2025-08-13_S2B data/external/casos/tres-cantos-2025-08-13  # casos de prueba
```

**Las líneas marcadas «casos de prueba»** bajan y generan los casos anteriores a los pares oficiales: Tres Cantos y las cinco baterías de `data/external/casos/`. Hacen falta para:

- `make check-full`: sus pruebas lentas usan esos casos;
- `make precompute`: la galería trae «Sierra Oeste, 24 jul 2026»;
- `wildfire library prepare`: la biblioteca lista «Tres Cantos 10 ago», y el comando se para en la primera escena que falta.

La receta genera 14 casos por batería, 70 en las cinco, y cada batería tarda ~40 s en un portátil. Baja las 10 escenas de la Sierra Oeste (8 fechas; dos pasadas los días 16 y 26 jul), las 4 de Tres Cantos (3 fechas; dos pasadas el 10 ago), las 3 de La Mierla y Niebla (dos pasadas el 6 jul en La Mierla) y los productos EMS de EMSR900, EMSR898 y EMSR913. En total ocupa ~9,2 GB: escenas de la Sierra Oeste 1,5 GB, de Tres Cantos 0,1 GB y de La Mierla y Niebla 0,13 GB; fondo de mapa 0,36 GB, con su caché; relieve 1,4 GB, con sus cachés; EMS 3,7 GB (EMSR900 1,6 GB, EMSR898 0,7 GB y EMSR913 1,4 GB); biblioteca de referencia 87 MB, y casos ~1,9 GB. Los casos de prueba ocupan ~2 GB.

La capa de EMS de la web (`frontend/public/ems/`) ya va en git. `uv run scripts/exportar_ems_web.py`, sin argumentos, la rehace con las tres activaciones (~10 min el 15 oct, con el equipo cargado; EMSR900 sola, ~1 min). Si falta una activación o un producto que EMS publicó, no toca la capa y da el comando que lo baja.

**Niebla y La Mierla** (con el equipo muy cargado):

- sus escenas de referencia bajan en 2 min 4 s (La Mierla, dos pasadas, 89 MB) y 1 min 1 s (Niebla, 39 MB), y se preparan en 4,3 s (14 MB) y 1,4 s (10 MB);
- su EMS baja en 39 s (EMSR898, 0,7 GB) y 1 min 10 s (EMSR913, 1,4 GB);
- los núcleos y el fondo de mapa siguen a las escenas: con ellas en `data/external/sentinel2/`, `descargar_nucleos.py` baja sus núcleos en menos de 1 s (839 de La Mierla y 251 de Niebla), y `descargar_fondo.py`, sus 7328 teselas en 5 min.

Para un portátil que ya tenía el kit, [Poner al día un portátil](#poner-al-día-un-portátil), al final de esta sección.

**El fondo de mapa** es la ortofoto PNOA del WMTS del IGN a z14, en las zonas de las escenas de `data/external/sentinel2/` (por eso va después de bajarlas) con 13 km de orla, que se disuelve en sus últimos 10 km. Por debajo de z14, el propio servicio sirve otra imagen (Sentinel-2) de otros colores, así que los zooms 0–13 se construyen reduciendo z14. Son 10.332 teselas en las cuatro zonas: las 3004 de la Sierra Oeste y Tres Cantos, y las 7328 de La Mierla y Niebla, que bajaron en 5 min a ~24 por segundo con 4 peticiones a la vez (15 oct). Construirlo tarda 1,5–2 min. El PMTiles va de z0 a z14 y ocupa 200 MB; su caché de teselas, otros 162 MB, y hay que conservarla para volver a construirlo. Por encima de z14, el mapa amplía z14 (unos 7 m por píxel). El comando deja también z9–13 de la Sierra Oeste en `frontend/public/fondo/` (en git, 7,4 MB) para la URL pública. Si el IGN da algún error suelto (un 502 de una tesela), el comando lo dice al final; se relanza y pide solo las que faltan. `uv run scripts/descargar_fondo.py --comprobar` abre el PMTiles y pide una tesela de cada zona a z10 y a z14. Para cubrir una zona nueva, se baja su escena y se relanza.

**Ávila-Madrid frente a EMS.** El par oficial es de la pasada S2A del 26 jul (11:20 UTC); EMS delineó sobre la S2B. Sus costuras son bordes de tesela MGRS de esa misma pasada S2A, no dos pasadas, y no tocan el incendio ni el registro. Dentro de lo que EMS analizó (la mitad este de la imagen), da IoU 0,71, lo mismo que nuestra escena S2A de esa pasada. En [R09](../research/teledeteccion/metodologia-operativa.md), §1, el NBR da IoU 0,70 con S2A y 0,76 con S2B.

**Cobertura de Ávila-Madrid.** La imagen es más grande que la zona de nuestros datos. Nuestras escenas cubren el 40 % de su huella; el fondo, el 62 %, y la propagación, el 43 %. Pero el 97 % del área quemada y del fuego activo cae dentro. Un script que baje datos para el incendio debe usar su caja, no la de la imagen.

Con la resolución por defecto, `bandas.tif` está entero a 20 m. Sus B02, B03, B04 y B08 son la media de 2×2 de las de 10 m (la vista general del COG), no el vecino más próximo. Para trabajar a 10 m, las nativas del 24 jul se bajan, solo en la ventana del fuego, con `uv run research/prototipos/r8-superresolucion/descargar_10m.py` (~5 min y 150 MB, a `data/external/sentinel2-10m/`). Ver R08.

**Si llegan las bandas en bruto** (A7, escenario 3), `wildfire analyze` y el formulario de la web las aceptan como lista de archivos en vez del par:

- **Un GeoTIFF multibanda** como nuestro `bandas.tif`: cada banda se reconoce por su descripción (B02 … B12, SCL). `uv run wildfire analyze bandas.tif -o out/`.
- **Un `.SAFE` de L2A** (o su `.zip`, descomprimido a mano): no se carga entero. Se pasan los JP2 de `GRANULE/*/IMG_DATA/`, uno por banda, que se reconocen por el nombre (`T30TVK_20260724T105629_B04_10m.jp2`):
  - de `R10m/`: B02, B03, B04 y B08. La True Color se enseña a 10 m y el análisis las promedia a 20 m;
  - de `R20m/`: B8A, B11, B12 y SCL. No hay que pasar también las B02–B04 de `R20m/`: una banda repetida se rechaza.
  - Hacen falta al menos B02, B03, B04, B8A y B12; las de 60 m (`R60m/`) no se admiten.
- **El offset de L2A.** Desde el baseline 04.00 (productos desde el 25 ene 2022), los DN del `.SAFE` llevan +1000: se analiza con `--reflectance-offset -1000`. El baseline está en el nombre del producto (`…_N0510_…` es la 05.10) y en `MTD_MSIL2A.xml` (`BOA_ADD_OFFSET`). Nuestros `bandas.tif` y las COG de Earth Search ya lo traen restado: offset 0, el de por defecto. Sin él, un `.SAFE` daría reflectancias 0,1 más altas y la cadena E3 se equivocaría sin avisar. En la web no hay campo para el offset: un `.SAFE` se analiza por la CLI (o por la API, con `reflectance_offset`).
- **Si es enorme** (una tesela entera son 5490 × 5490 px a 20 m), `--window px:x0,y0,x1,y1` (columnas y filas de la rejilla de 20 m) o `--window lonlat:lon0,lat0,lon1,lat1` lee solo esa caja. El presupuesto de 10 s se mide sobre la ventana. `bandas.tif` entero del 24 jul (3864 × 2564 px) da el resultado básico en ~3,5 s.

**El kit se comprueba con `make preflight`** (el chequeo previo): dice en verde o en rojo si el portátil tiene todo para la demo sin red, con el comando que arregla cada rojo, y mide el tiempo del análisis y los FPS de la presentación.

| Recurso | Estado | Ubicación |
|---|---|---|
| Escenas Sentinel-2 de la Sierra Oeste 2026 (10). Las del 16 jul y el 8 ago están en la biblioteca de referencia; la del 16 jul sitúa Ávila-Madrid | ✅ | `data/external/sentinel2/sierra-oeste-2026/` |
| Escenas Sentinel-2 de Tres Cantos 2025 (10, 13 y 15 ago) | ✅, casos de prueba | `data/external/sentinel2/tres-cantos-2025/` |
| Escenas de referencia de La Mierla (6 jul, dos pasadas) y Niebla (5 ago), de antes del fuego, a 60 m | ✅ (89 y 39 MB) | `data/external/sentinel2/la-mierla-2026/` y `niebla-2026/` |
| Biblioteca de referencia preparada: «Sierra Oeste 16 jul», «Sierra Oeste 8 ago», «Tres Cantos 10 ago», «La Mierla 6 jul» y «Niebla 5 ago» | ✅ `cd backend && uv run wildfire library prepare` (87 MB) | `data/external/reference_library/` |
| Casos de formato (14 por batería): Sierra Oeste 16 jul (control sin incendio), 24 jul, 26 jul (S2A y S2B), Tres Cantos 13 ago | ✅, casos de prueba | `data/external/casos/` |
| Copernicus EMS EMSR898 (La Mierla) y EMSR913 (Niebla), sus verdades de referencia | ✅ (0,7 y 1,4 GB). Su capa, en git | `data/external/ems-emsr898/` y `data/external/ems-emsr913/` |
| Copernicus EMS EMSR900, el mismo incendio que Ávila-Madrid: delineaciones (área quemada, frentes y llamas activas) sobre Sentinel-2 del 23, 24 y 26 jul y alta resolución del 25–28 jul; daños de 6 zonas | ✅ (AOI03 DEL M5, del 29 jul, no existe: EMS no lo produjo, «no change of situation detected») | `data/external/ems-emsr900/` |
| Fondo de mapa de alta resolución: la ortofoto PNOA del IGN (CC-BY 4.0) de la Sierra Oeste, Tres Cantos, La Mierla y Niebla a z14, con los zooms de debajo construidos reduciéndola, en un PMTiles | ✅ `uv run scripts/descargar_fondo.py` (~8 min, 200 MB; se puede cortar y relanzar) | `data/external/fondo/pnoa.pmtiles` (caché en `data/external/fondo/teselas/`) |
| Datos de la propagación potencial (R04): el combustible del Mapa Forestal de España (o, si su WFS no responde, el plan B de R04 con WorldCover y la altura del dosel de ETH), el relieve GLO-30 y el viento horario de Open-Meteo, en la malla de 100 m de cada zona de las escenas | ✅ `uv run scripts/descargar_propagacion.py` (se puede cortar y relanzar). Con el plan B, `--combustible worldcover`: 8 s, 2,5 MB la Sierra Oeste y 0,3 MB Tres Cantos. Con el MFE, sin medir aún: su WFS daba 503 la noche del 14 al 15 oct, y el 16 oct cortaba la descarga. Niebla y La Mierla, con el plan B y las cajas de los comandos de arriba (16 oct: 3 y 33 s, 0,4 y 2,9 MB). En la web llega precalculada (ADR 0008) | `data/external/propagacion/<zona>/` (con el MFE, su caché en `mfe.jsonl.gz`) |
| Relieve de la vista 3D: el Copernicus DEM (un modelo de superficie, con árboles y edificios) en teselas Terrarium, en un PMTiles. De detalle, el GLO-30 de z10 a z12, 50 km alrededor de las escenas; amplio, el GLO-90 de z0 a z9, en la Península, Baleares y el Estrecho y 150 km alrededor de cada zona, para que el relieve siga hasta el horizonte | ✅ `uv run scripts/descargar_relieve.py` (~1 min con red; se puede cortar y relanzar). Con las cuatro zonas (Sierra Oeste, Tres Cantos, La Mierla y Niebla), 3129 teselas y 170 MB, de ellos 25 MB el relieve amplio (15 oct, en 49 s; con solo las dos primeras, 81 MB). `--comprobar` abre el PMTiles y da la altura del centro de cada zona y la del relieve amplio 100 km al norte | `data/external/relieve/relieve.pmtiles` (cachés en `data/external/relieve/glo30/`, 0,8 GB con las cuatro zonas, y `glo90/`, 0,4 GB) |
| Núcleos de población (IGN, «IGR Poblaciones») de las zonas de las escenas, para los núcleos cercanos | ✅ `uv run scripts/descargar_nucleos.py`: las cuatro zonas (La Mierla, 839 núcleos; Niebla, 251) | `data/external/nucleos/<zona>.geojson` |
| Carreteras de OpenStreetMap sin conexión, para las carreteras afectadas | ✅ `uv run scripts/descargar_carreteras.py`: las zonas de las escenas, como los núcleos, o una caja con `--bbox` y `--zona` | `data/external/carreteras/<zona>.geojson` |
| Las capas precalculadas de la web para los pares oficiales: las carreteras afectadas, el viento, la propagación potencial y los días anteriores de Ávila-Madrid, fuera del análisis (ADR 0008) | ✅ `uv run scripts/precalcular_capas_web.py` (~45 s los tres pares; 2,9 MB, de ellos 1,8 MB los días anteriores). Con las carreteras, las zonas de la propagación y la capa de EMS de la web; los días anteriores se precalcularon una vez aparte y el script no los regenera; el viento, de Open-Meteo con red una vez, y la propagación, con el entorno del backend. Si se regeneran los precalculados de la galería, se vuelve a pasar: las carreteras, el viento y la propagación llevan el `analysis_id` del análisis del que salen | `frontend/public/capas/<slug>/`, en el repo (la caché del viento, en `data/external/viento/`) |
| Contornos de la ciudad de OpenStreetMap (`landuse` residential, industrial, commercial y retail) de la caja de cada par oficial, para la capa de contexto «ciudad». Con la caja de la imagen, no la del incendio: la ciudad se dibuja en toda la imagen, también Madrid, al este de Ávila-Madrid | ✅ `uv run scripts/descargar_ciudades.py --bbox … --zona …`, los tres comandos de arriba (el 15 oct, Ávila-Madrid, 10.566 polígonos y 6,7 MB en 74 s; La Mierla, 321, y Niebla, 32). Sin argumentos, las zonas de las escenas, como los núcleos. Si falta la zona de una imagen, la ficha de extras da el comando con su caja | `data/external/ciudades/<zona>.geojson` |
| Viento horario (Open-Meteo, histórico sin clave) | ✅ ECMWF IFS de cada zona, de dos días antes de sus escenas a dos días después (`descargar_propagacion.py`). R04 bajó también ERA5 y AROME | `data/external/propagacion/<zona>/meteo.json` |

### Poner al día un portátil

Un portátil con un kit anterior a la entrada de Niebla y La Mierla en la biblioteca sitúa Ávila-Madrid, pero no esos dos: el registro se hace contra las escenas preparadas y, si no reconoce la zona, el motivo dice cuáles faltan. `make preflight` lo marca en rojo («2 de 5 escenas sin preparar»). Se arregla así, desde la raíz del repo (~4 min con red, 24 MB preparados):

```bash
uv run scripts/descargar_escenas.py data/external/sentinel2/la-mierla-2026 2026-07-06 --zona la-mierla --resolucion 60
uv run scripts/descargar_escenas.py data/external/sentinel2/niebla-2026 2026-08-05 --zona niebla --resolucion 60
(cd backend && uv run wildfire library prepare --only "La Mierla 6 jul" && uv run wildfire library prepare --only "Niebla 5 ago")
uv run scripts/descargar_nucleos.py   # sus núcleos cercanos (~1 s)
uv run scripts/descargar_ciudades.py --bbox -4.937 40.130 -3.488 40.812 --zona madrid-avila   # la ciudad de los tres pares oficiales (~3 min)
uv run scripts/descargar_ciudades.py --bbox -6.842 37.399 -6.478 37.578 --zona niebla-huelva
uv run scripts/descargar_ciudades.py --bbox -3.421 40.925 -2.696 41.263 --zona la-mierla-guadalajara
uv run scripts/descargar_fondo.py     # su fondo sin conexión (~8 min; el PMTiles pasa de 62 a 200 MB)
```

**El relieve amplio.** Un PMTiles anterior al relieve amplio se rehace con `uv run scripts/descargar_relieve.py` (~1 min con red; baja el GLO-90 de la Península, 0,4 GB, y el GLO-30 de las zonas que falten). Con el de antes, el 3D funciona: islas de relieve sobre un suelo plano. Primero se actualiza la web y luego el PMTiles: la web de antes no sabe ampliar las teselas que el PMTiles nuevo ya no trae lejos de las escenas, y dejaría pozos a 0 m.

- **Sin red**, se copian de un portátil al día:
  - para situarlos, los dos `.npz` de `data/external/reference_library/`: `la-mierla-2026_2026-07-06_S2B.npz` y `niebla-2026_2026-08-05_S2A.npz`;
  - para sus núcleos cercanos, `data/external/nucleos/la-mierla-2026.geojson` y `niebla-2026.geojson`;
  - para la ciudad de los tres pares, la carpeta `data/external/ciudades/` (7 MB);
  - para su fondo, `data/external/fondo/pnoa.pmtiles` entero;
  - para el relieve, `data/external/relieve/relieve.pmtiles` entero;
  - para el área nueva (su escena anterior), las carpetas `data/external/sentinel2/la-mierla-2026/` y `niebla-2026/` (128 MB).
- **Para comparar con EMS**, además: `uv run scripts/descargar_ems.py EMSR898 data/external/ems-emsr898` y lo mismo con EMSR913.
