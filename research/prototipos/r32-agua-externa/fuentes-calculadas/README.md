# R32: fuentes de España y fuentes calculadas del vaso

Parte de R32. Aquí están las fuentes oficiales de España y de Portugal y el vaso calculado (del MDT y de Sentinel-2). Todas tienen la interfaz de las fuentes globales. Ninguna imagen oficial se ha usado para elegir ni para ajustar nada: de ellas solo se ha tomado la huella que da el registro del examen, para cubrirlas.

## En corto

- **Funcionan las cinco fuentes, sin cuenta y sin errores**, en 46 sitios: 230 de 230 preparaciones. Son los 32 sitios de las baterías, Tres Cantos, las 3 zonas oficiales y los 10 de la batería de embalses. Ver «Las fuentes».
- **El MITECO da el vaso y su cota.** Su Inventario de Presas y Embalses trae 3170 polígonos, y 1001 tienen la cota de máximo nivel normal (NMN). La APA da lo mismo para Portugal: polígono y NPA. Hay 13 albufeiras en 5 sitios, 3 de ellos de la batería de embalses.
- **El vaso del MDT acierta la cota.** La estimada por el borde del polígono se aleja de la del inventario 1,6 m de mediana. Se midió en los 35 embalses de ≥ 20 ha que traen cota: del p10 al p90, de −1,3 a +4,3 m; el peor, Sau, +6,5 m.
- **En el Burguillo, el 16 jul, el 99,9 % de lo que F1 marca junto al embalse cae dentro del vaso** sin margen. Ver [diagnostico.md](diagnostico.md).
- **El coste en el portátil sin carga**: `mascara` tarda 0,1–0,3 s por fuente a 3864×2564 y unos 0,5 s a 9930×6141. Todo lo preparado ocupa 8,8 MB (46 sitios × 5 fuentes).

## Qué hay

| Archivo | Qué es |
|---|---|
| `fuentes_calculadas.py` | Las cinco fuentes. Tiene `preparar(fuente, caja_lonlat, fecha, destino)`, `mascara(fuente, crs, transform, shape)`, `candidatas()` para el arnés y la línea de órdenes |
| `test_fuentes_calculadas.py` | 6 pruebas sin conexión: la rejilla, `mascara`, el umbral de Sentinel-2, el vaso del MDT y la lectura del GML del IGN |
| `sitios.json` | Las cajas lon/lat y la fecha más temprana de cada sitio de las baterías, sacadas de las rejillas de sus casos |
| `diagnostico.py`, `diagnostico.md`, `diagnostico.json`, `diagnostico-burguillo-*.png` | El Burguillo y San Juan: qué parte de lo que marca F1 junto al embalse cae dentro de cada vaso |
| `tiempos.json` | Lo que tarda `mascara` en el portátil, con un sitio y con todos |

## Las fuentes

Cada una se guarda en `data/external/r32-agua/fuentes/<sitio>/<fuente>.tif`, uint8, en la UTM del sitio. La caja lleva 2 km de margen.

| Fuente | Qué da | Acceso y licencia | Fecha | ¿Vaso lleno? |
|---|---|---|---|---|
| `miteco_embalse` | Los polígonos del Inventario de Presas y Embalses del MITECO, a 10 m | Sin cuenta, pero la descarga pide hoy un ALTCHA en el navegador (ver «Lo que falló»). Uso libre citando «© Ministerio para la Transición Ecológica y el Reto Demográfico» | 31 dic 2021, escala 1:25.000 | Casi. Trae la cota NMN en 1001 de 3170 embalses. El polígono mide de mediana el 78 % de su propia superficie a NMN (Burguillo, 97 %; San Juan, 96 %) |
| `apa_albufeira` | Las albufeiras de águas públicas de la APA (Portugal continental), a 10 m | Sin cuenta: ArcGIS REST de SNIAmb, `SNIAmb/Albufeiras_AguasPublicas`, en GeoJSON. El servicio pone «© APA» sin licencia; el catálogo de SNIAmb dice CC BY 4.0 (supuesto) | Sin fecha en el servicio | Sí: trae la NPA (nível de pleno armazenamento) |
| `ign_agua` | Las aguas estancadas del WFS INSPIRE de hidrografía del IGN (`hy-p:StandingWater`: embalses, lagos y lagunas), a 10 m | Sin cuenta; CC BY 4.0 scne.es. Responde con excepciones al azar: se reintenta | `beginLifespanVersion` 2018-09-19 | No lo dice. Su área en el Burguillo es como la del MITECO (917 frente a 915 ha a ≤ 200 m) |
| `mdt_vaso` | Lo conectado a cada embalse del MITECO o de la APA por debajo de su NMN o NPA, sobre Copernicus DEM GLO-30, a ≤ 500 m del polígono, a 10 m | Sin cuenta: COG en AWS. Copernicus DEM GLO-30, licencia gratuita de la ESA | MDT de 2011–2015 | Sí, por construcción |
| `s2_agua_max` | El agua de la temporada con Sentinel-2 L2A, a 20 m. Banda 1: en cuántas fechas hay agua. Banda 2: cuántas fechas se vieron sin nube | Sin cuenta: Earth Search, `sentinel-2-c1-l2a`. Licencia de Copernicus | Los 150 días antes de la fecha del sitio | Es el nivel lleno de este año. Agua: B8A < 0,08 y B12 < 0,07 en masas de ≥ 1 ha, o SCL = 6 |

`mascara` devuelve agua o vaso donde el valor es `> 0`. En `s2_agua_max` es `> 1`: agua en al menos 2 fechas.

**No probadas.**
- **SIOSE** y **BTN25 directa**: se bajan por provincia o por hoja MTN25 desde el Centro de Descargas del CNIG, con formulario. El WFS INSPIRE del IGN ya da las láminas de agua (`ES.SCNE.IGR-HI`).
- **El geoportal o el SIA del MITECO**: el inventario ya trae el polígono y la cota.

### Lo que cuesta

Lo medido el 15 oct en el minipc, con 4 procesos.

| Fuente | Preparar un sitio (mediana; el más lento) | Ocupa (los 50 sitios) | `mascara` en el portátil, un sitio: 3864×2564 / 9930×6141 |
|---|---|---|---|
| `miteco_embalse` | 2,4 s; 4,1 s | 0,9 MB | 0,33 s / 0,53 s |
| `apa_albufeira` | 0,1 s; 5,1 s | 0,7 MB (vacía fuera de Portugal) | 0,64 s a 9930×6141, con carga |
| `ign_agua` | 0,3 s; 8,9 s (Ávila-Madrid) | 1,0 MB | 0,30 s / 0,52 s |
| `mdt_vaso` | 8,1 s; 54 s | 0,9 MB | 0,30 s / 0,51 s |
| `s2_agua_max` | 37 s; 278 s (Ávila-Madrid, 24 fechas) | 5,3 MB | 0,09 s / 0,48 s |

- Los tiempos de `mascara` son de las 12:40, con el portátil sin carga (0,3). `tiempos.json` guarda la repetición de las 13:01, con carga 6,5 por otra sesión: de 0,13 a 2,2 s con un sitio.
- Con «todos los sitios» (sin nombre de sitio), `mascara` une los que tocan la rejilla y tarda unas 2 veces más.
- La copia nacional del MITECO ocupa 8 MB.

## Cómo se ejecuta

Desde `backend/`. Las preparaciones se hacen en el minipc, que tiene la red rápida.

```bash
P=../research/prototipos/r32-agua-externa/fuentes-calculadas/fuentes_calculadas.py
uv run --with pyshp python $P convertir-miteco <egis_embalse_geoetrs89.shp>   # una vez (ver «MITECO»)
uv run python $P sitios sierra nubladas r16 r22 madrid      # las cajas de las baterías que tiene esta máquina
uv run python $P preparar --bateria todas --procesos 4      # o sierra|nubladas|r16|r22|madrid|oficiales|lagos
uv run python $P preparar --sitio X --caja O S E N --fecha AAAA-MM-DD [--fuente mdt_vaso]
uv run python $P tiempo                                     # en el portátil
uv run pytest -q ../research/prototipos/r32-agua-externa/fuentes-calculadas/test_fuentes_calculadas.py
uv run python ../research/prototipos/r32-agua-externa/fuentes-calculadas/diagnostico.py
```

- `preparar` no rehace lo que ya existe, salvo con `--rehacer`, y apunta cada sitio en `fuentes/_preparar.jsonl`.
- `--bateria lagos` lee `../bateria/SITIOS.json` (`sitios`, con `id`, `caja` y `fecha`). Las reservas no traen caja: no se preparan.
- `--bateria oficiales` prepara Tres Cantos, que es de la biblioteca de referencia y no está en ninguna batería del arnés, y las tres zonas oficiales: `oficial-avila-madrid`, `oficial-niebla` y `oficial-la-mierla`. Sus cajas unen las del encargo con la huella del registro del examen (`../examen/<par>/registro.json`).

### Con el arnés

```bash
uv run python ../research/prototipos/r32-agua-externa/arnes/arnes.py medir <bateria> \
    ../research/prototipos/r32-agua-externa/fuentes-calculadas/fuentes_calculadas.py <salida.jsonl> [--solo s2_agua_max_quitar]
```

`candidatas()` da 10 candidatas `georreferenciadas`, dos por fuente:
- **`<fuente>`** da `{"zona": …}`: la zona hace de agua en `orilla_estricta`, que limpia la franja de fuera.
- **`<fuente>_quitar`** usa `arnes.ganchos_quitar_en_zona(zona, caso, margen_m=0)`: quita todo lo marcado dentro de la zona, a más de 500 m del fuego activo.

Si existe `fuentes/<caso.sitio>/`, la candidata usa ese sitio; si no, une todos los que tocan la rejilla. Están congeladas desde las 12:51 del 15 oct, antes de medir nada en la batería de embalses: `sha256` de `fuentes_calculadas.py` = `dc91aa2ac919660c84319f4784e8d1e4eeb42361e74efa71d815f95db643aaf6`, el mismo en las dos máquinas.

## En qué máquina están los datos

- **minipc**: todo, en `~/indra-challenge/data/external/r32-agua/fuentes/`: 46 sitios × 5 fuentes. Con ellas van `mdt_vaso_cotas.json` (la cota de cada embalse) y `s2_agua_max.json` (las escenas usadas), y la copia del MITECO en `_descargas/miteco/embalses.geojson.gz`. Los registros, en `../logs/fc_*.log`.
- **Portátil**: lo mismo (se trajo entero, 8,8 MB) y el shapefile original del MITECO en `_descargas/miteco/`.

## Lo que falló

- **La descarga del MITECO** (`gis.miteco.gob.es/descargas/app/DescargaFichero?f=egis_embalse_geoetrs89.zip`) devuelve una página con un ALTCHA, una prueba de trabajo que resuelve el navegador. No se ha sorteado. Las rutas antiguas `…_tcm30-175729.zip` dan 404. Se usa el shapefile que bajó la primera ejecución a las 11:42 (actualización del 31 dic 2021).
- **El WFS INSPIRE de la APA** que da dados.gov.pt (`…/INSPIRE/LU_SupplementaryRegulation_AlbufeirasAguasPublicas/MapServer/WFSServer`) da 403. Se usa el REST de `SNIAmb/Albufeiras_AguasPublicas`.
- **El WFS del IGN** da a veces `Can not call next() after receiving END_DOCUMENT`. Se reintenta hasta 8 veces.

## Decidido (dime si lo cambio)

- **El MITECO, de la copia**: el shapefile de la primera ejecución, pasado a `embalses.geojson.gz` nacional (8 MB).
- **La cota del vaso del MDT.** Se usa la NMN del MITECO o la NPA de la APA. Si no la hay, o si se aleja más de 10 m de la del borde, se usa la mediana del MDT en el borde del polígono, cada 10 m (PIÉLAGO trae 880629,5).
- **Sin vaso del MDT** para los embalses de menos de 20 ha ni para las balsas. El MDT de 30 m no los resuelve, y una balsa queda por encima del terreno (BELCAIRE daba 132 ha de vaso para 20 ha de polígono).
- **El vaso del MDT, a ≤ 500 m del polígono.** Aguas abajo de la presa también hay cotas bajas.
- **La temporada de `s2_agua_max`**: los 150 días antes de la fecha más temprana del sitio, con escenas de ≤ 10 % de nubes y como mucho 24 fechas repartidas. Vale como agua lo que lo es en ≥ 2 fechas, para que una sombra suelta no cuente.
- **Las rejillas**: 10 m para los polígonos y el MDT, y 20 m para Sentinel-2. `mascara` toma el máximo por bloques y luego el vecino más próximo. Es ±1 píxel de la fuente, y 7 veces más rápido que `Resampling.max`.
- **Las candidatas `_quitar`, sin margen.** En el diagnóstico, 0 m ya cubre el 99,9 % de la orilla falsa del control. Cada 20 m de margen duplica la referencia que cae dentro.
- **Las zonas oficiales** unen la caja del encargo con la huella del registro del examen. La aproximada no cubría el oeste de Ávila-Madrid, el norte de Niebla ni los dos lados de La Mierla.
