# R32: las fuentes globales del agua y del vaso

Lo que hay aquí descarga, sin cuenta, las fuentes globales del agua y del vaso de los embalses. Después da su máscara en la rejilla de cualquier escena, sin conexión. Trae también el diagnóstico en el Burguillo. Todo está medido el 15 oct 2026, entre las 12:20 y las 12:50.

**El vaso**: la zona que el embalse cubre lleno y deja al descubierto al bajar.
**La lámina**: el agua de un día o de un año.

## En corto

- **Funcionan 11 capas de 8 fuentes sin cuenta.** Están bajadas para los 49 sitios de todas las baterías (Sierra Oeste, Tres Cantos, R16, R22, Madrid, «lagos» y las 3 zonas oficiales aproximadas), sin ningún error. En total ocupan 121 MB en el minipc; Sierra Oeste, 9,6 MB, y la zona oficial de Ávila-Madrid, 29 MB.
- **Recogen el vaso** GSW `max_extent`, GSW `occurrence ≥ 1 %` (son la misma huella), GSW `recurrence` y los embalses de OSM, que se dibujan a nivel lleno.
  - HRL Water & Wetness 2018 lo recoge casi entero con su clase 2, «agua temporal» (2012–2018).
- **Solo dan la lámina** WorldCover (un año), GSW `seasonality` (solo 2021) y HydroLAKES, GDW y GeoDAR.
  - Las tres últimas usan, en el Burguillo, el mismo polígono de GRanD, que es la lámina de SRTM de febrero de 2000 (IoU 1,0).
  - En la batería «lagos», su área es la mediana del 55 % de la de GSW `max_extent`; en Cíjara, en sequía, WorldCover 2021 da el 59 % (`agua_por_sitio.json`).
- **En el Burguillo** ([diagnostico.md](diagnostico.md); Sierra Oeste es de diseño, así que esto no es la puerta):
  - F1 marca 22,1 ha de sobra a ≤ 1 km del vaso el 16 jul y 25,1 ha el 8 ago.
  - Dentro del vaso de GSW `max_extent` cae el 92 % y el 82 % sin margen, y el 100 % y el 94 % con 20 m.
  - En OSM cae el 100 % y el 98 %; en HRL (1, 2), el 100 % y el 94 %.
  - En las de lámina cae menos: un 42–43 % en GRanD/HydroLAKES y un 43–44 % en GSW `occurrence ≥ 50 %`.
  - WorldCover 2021 tapa aquí tanto como GSW (91 % y 82 %), porque su agua en la zona, 746 ha, es la del vaso de GSW, 743 ha: en 2021 el Burguillo estaba casi lleno. En Cíjara no pasa (ver arriba).
- **Lo que queda tras `orilla_estricta`** en la zona cae casi entero a ≤ 60 m del vaso:
  - el 16 jul quedan 12,8 ha, todas a ≤ 60 m de GSW `max_extent`;
  - el 8 ago quedan 7,1 ha: 6,8 ha a ≤ 60 m de GSW y todas a ≤ 60 m de OSM.
- **Quemado real que caería dentro** (el 8 ago, en todo el caso, de las 41 853 ha que F1 acierta), si se quitara todo lo de dentro:
  - GSW `max_extent`: 0,03 % sin margen y 0,37 % con 60 m;
  - OSM: 0,04 % y 0,76 %;
  - HRL: 0,04 % y 0,50 %;
  - la unión de todas: 0,07 % y 0,83 %.
  - El 16 jul, El Barraco no toca ninguna: 0 ha.
- **Coste en el portátil** (`tiempos.py`; la máscara más un margen de 60 m):
  - de 0,06 a 0,42 s a 3864 × 2564;
  - de 0,43 a 1,30 s a 9930 × 6141 (GSW, 1,01 s; OSM, 0,91 s).
  - El margen se calcula por manchas. Da el mismo resultado que la distancia en toda la rejilla y es 7 veces más rápido: 0,38 s frente a 2,68 s.

## Las fuentes

| Fuente (clave) | Acceso sin cuenta | Licencia | Resolución | Fecha | Cobertura | Sierra Oeste / Ávila-Madrid | ¿Vaso o lámina? |
|---|---|---|---|---|---|---|---|
| JRC Global Surface Water v1.4: `gsw_occurrence`, `gsw_max_extent`, `gsw_recurrence`, `gsw_seasonality` | `storage.googleapis.com/global-surface-water/downloads2021/<capa>/<capa>_<lon>_<lat>v1_4_2021.tif` (teselas de 10°, leídas por ventana con `/vsicurl`). Sin clave | Copernicus / JRC: uso libre con cita | 0,00025° (~21 × 28 m a 40° N) | 1984–2021 | Global | 16–38 KB / 45–101 KB por capa | **Vaso**: `max_extent` = `occurrence` > 0 = `recurrence` > 0, todo lo mojado alguna vez. `occurrence ≥ 50 %` es la lámina habitual. `seasonality` es solo 2021 (lámina de un año) |
| GSW, histórico mensual y anual | El mismo cubo: `monthly2021/AAAA_MM/` y `yearly/yearlyClassification<AAAA>/`. Sin clave | La misma | La misma | 1984–2021 | Global | No se ha bajado | Una lámina por mes o por año: no hace falta, `max_extent` ya las resume |
| ESA WorldCover: `worldcover` (2021, v200) y `worldcover2020` (v100) | `esa-worldcover.s3.eu-central-1.amazonaws.com/<v>/<año>/map/…_Map.tif`. Sin clave | CC BY 4.0 | 10 m | 2021 y 2020 | Global | 4,0–4,5 MB / 11–13 MB | **Lámina de un año** (clase 80, agua permanente) |
| HRL Water & Wetness 2018 de CLMS: `hrl_waw2018` | `exportImage` del ImageServer público de la EEA, `image.discomap.eea.europa.eu/arcgis/rest/services/GioLandPublic/HRL_WaterWetness_2018/ImageServer`, en trozos de 4000 px en EPSG:3035. La descarga de land.copernicus.eu pide EU Login | Datos Copernicus: libres, con atribución | 10 m | 2012–2018 | EEA39 (con Canarias) | 0,2 MB / 1,0 MB | **Casi el vaso**: 1 = agua permanente y 2 = agua temporal, la franja que se secó en 2012–2018 |
| OSM: `osm` | Extracto diario de Geofabrik por región (`download.geofabrik.de/…-latest-free.shp.zip`, capa `gis_osm_water_a_free_1`). Overpass estaba saturado (502 y 504) | ODbL | Vector | 14 oct 2026 | Global, por regiones | 0,7 MB / 3,4 MB | **Vaso** en los embalses (`fclass = reservoir`, dibujados llenos). Trae también ríos y balsas. Los humedales se quitan por defecto |
| HydroLAKES v1.0: `hydrolakes` | `data.hydrosheds.org/file/hydrolakes/HydroLAKES_polys_v10_shp.zip` (820 MB). Sin clave | CC BY 4.0 | Vector | ~2000 (SWBD) | Global, lagos ≥ 10 ha | 23 KB / 61 KB | **Lámina** de febrero de 2000 en los embalses de GRanD |
| Global Dam Watch v1.0: `gdw` | figshare, doi 10.6084/m9.figshare.25988293 (`GDW_v1_0_shp.zip`, 70 MB). Sin clave | CC BY 4.0 | Vector | Varias (GRanD, etc.) | Global, 35 295 embalses | 39 KB / 79 KB | **Lámina**: en el Burguillo, el polígono de GRanD |
| GeoDAR v1.1: `geodar` | Zenodo, doi 10.5281/zenodo.6163413 (`GeoDAR_v10_v11.zip`, 62 MB). Sin clave. Viene en World Cylindrical Equal Area y se pasa a lon/lat | CC BY 4.0 | Vector | GRanD v1.3 o UCLA hacia 2015 | Global, 21 515 embalses | 41 KB / 109 KB | **Lámina**: en el Burguillo, el polígono de GRanD |
| Water Bodies de Copernicus Global Land (100 m y 300 m, mensual, v2 de 2020 en adelante) | **No se puede usar sin cuenta**: land.copernicus.eu pide EU Login y CDSE, cuenta. El manifiesto antiguo, `globalland.vito.be/download/manifest/…`, da `curl: (56) Recv failure: Connection reset by peer` desde las dos máquinas (12:30) | — | 100–300 m: demasiado gruesa para una franja de 20–60 m | — | — | — | — |
| GRanD v1.3 sola y OPERA DSWx-HLS (30 m, 2023 en adelante) | No se han usado: piden cuenta de SEDAC o de Earthdata. Los polígonos de GRanD ya vienen en GDW, GeoDAR y HydroLAKES | — | — | — | — | — | — |

## Cómo se usa

Desde `backend/`. `pyogrio` solo hace falta para recortar los shapefiles al descargar.

```bash
# descargar (minipc): todas las baterías, un sitio o una caja nueva
uv run --with pyogrio python ../research/prototipos/r32-agua-externa/fuentes-globales/fuentes_globales.py --bateria todas
uv run --with pyogrio python ../research/prototipos/r32-agua-externa/fuentes-globales/fuentes_globales.py --bateria lagos
uv run --with pyogrio python ../research/prototipos/r32-agua-externa/fuentes-globales/fuentes_globales.py --sitio otro --caja O S E N
uv run python ../research/prototipos/r32-agua-externa/fuentes-globales/fuentes_globales.py --resumen   # qué hay en esta máquina
# medir
uv run python ../research/prototipos/r32-agua-externa/fuentes-globales/diagnostico.py   # diagnostico.md (necesita r17-casos: minipc)
uv run python ../research/prototipos/r32-agua-externa/fuentes-globales/tiempos.py       # tiempos-<máquina>.json
uv run pytest ../research/prototipos/r32-agua-externa/fuentes-globales/test_fuentes_globales.py -q
```

En una candidata del arnés (`../arnes/USO.md`):

```python
import fuentes_globales as fg   # con esta carpeta en sys.path

def gsw_vaso(caso):
    return {"zona": fg.mascara("gsw_max_extent", caso.crs, caso.T, caso.forma, sitio=caso.sitio)}
gsw_vaso.georreferenciada = True
```

- `mascara(fuente, crs, transform, shape, sitio=None, margen_m=0, remuestreo="nearest", solo_embalses=False, **umbral)` devuelve una máscara bool.
- `umbral`: `minimo=` (en % en `gsw_occurrence` y `gsw_recurrence`; en meses en `gsw_seasonality`) o `clases=` (WorldCover, `(80,)`; HRL, `(1, 2)`).
- `sitio=None` busca la carpeta descargada que más cubre la rejilla y avisa si no la cubre entera.
- `fg.ensanchar(m, metros, transform)` da el margen exacto por manchas.

## Dónde están los datos

- **Minipc**, todo: `data/external/r32-agua/fuentes/<sitio>/<fuente>.tif|.geojson`, con el índice `globales.json` (URL, hora, bytes, clases).
  - Los zips y los extractos de Geofabrik están en `data/external/r32-agua/crudo/`.
  - Los registros están en `crudo/descargas-globales*.log`.
- **Portátil**: solo `sierra-oeste-2026`, `tres-cantos-2025`, `oficial-avila-madrid`, `oficial-niebla` y `oficial-la-mierla`, copiados del minipc. Sirven para los tiempos y el examen.
- Los nombres de sitio son los de `caso.sitio` del arnés. Las zonas oficiales y Tres Cantos llevan los de `fuentes-calculadas`.
- Las cajas están en [sitios.json](sitios.json); las de «lagos», en `../bateria/SITIOS.json`.

## Decidido (dime si lo cambio)

- **Nombres de archivo.** `gsw_occurrence.tif`, `gsw_max_extent.tif` y `worldcover.tif` (2021) son los que busca el arnés para la verdad «cerca del agua».
  - Por eso, al bajarlos (en el minipc, de 12:26 a 12:58), la verdad de los sitios de R16, R22, Madrid y «lagos» pasó a incluir GSW y WorldCover, y la caché del arnés se recalcula una vez (cambia su firma).
  - Las referencias del minipc de r22 (hasta las 12:24), madrid (hasta las 12:23) y r16 (12:25–12:30) se midieron con la verdad de antes; la de nubladas (12:25–12:37) mezcla las dos. Hay que repetirlas. La de sierra se relanzó a las 12:51, ya con la nueva.
  - **La verdad depende de la máquina.** El minipc tiene GSW y WorldCover de los 49 sitios y el portátil, solo de 5. Hay que medir las candidatas y sus referencias en la misma máquina.
- **El índice se llama `globales.json`**, no `fuentes.json`, para no pisar a los demás agentes, que escriben en las mismas carpetas.
- **Un archivo ya bajado no se reescribe** (salvo con `--rehacer`), porque el arnés firma las fuentes por su fecha de cambio. Cada archivo se escribe de golpe, con un nombre temporal.
- **Las cajas llevan 0,02° más por cada lado**, porque la rejilla de un caso puede salirse un poco de su caja.
- **OSM sale de Geofabrik y no de Overpass**: con un User-Agent, Overpass daba 502 «at capacity» y 504.
  - España va por comunidades, porque el shapefile del país es de 2021.
  - Los humedales (`wetland*`) y los glaciares no cuentan como agua.
- **Remuestreo**: el vecino más cercano en los ráster y la regla del centro del píxel en los polígonos. `remuestreo="max"` da la opción conservadora.
- **«Junto al Burguillo»**: a ≤ 1 km de la mayor mancha de GSW `max_extent` en la caja (−4,72, 40,38, −4,50, 40,48), de 741 ha. La verdad (real y sobra) es la del arnés: el 16 jul, El Barraco cuenta como real.
- **No se ha bajado** el histórico mensual ni anual de GSW, porque `max_extent` ya lo resume.

## Fallos encontrados (no son de este código)

- En el portátil, `data/external/r32-agua/cache/r17-casos/2026-08-08_S2B/png-lineal/true_color.png` está truncado: pesa 7,4 MB y debería pesar unos 20. `escena_de` falla con «image file is truncated».
  - Es la copia del arnés para las máquinas sin `r17-casos`. Por eso el diagnóstico se ejecutó en el minipc.
