# La batería «oficial»: el formato de los pares de Indra sobre escenas conocidas

Para R32 y R33. Cada escena ya conocida (Sierra Oeste, R16 y R25) se vuelve a hacer **como los pares oficiales**, y
así se mide si una candidata aguanta el formato real del reto.

## Qué hay

| Archivo | Qué es |
|---|---|
| `generar.py` | Todo el proceso, por pasos: `sitios`, `referencias`, `descargar`, `casos`, `comprobar` y `manifiesto` (su docstring dice cómo se llama cada uno) |
| `sitios.json` | La lista de escenas (la entrada): 20 escenas, de dónde sale cada referencia y qué satélite se usa |
| `casos.json` | **El manifiesto congelado** de la batería, con el formato de «lagos» y los sha256 de cada archivo |
| `comprobacion.json` | El render que reconoce la app en cada caso (`wildfire.inputs.load` y su triaje) |

## El formato «oficial-10m»

Leído de las cabeceras de `data/reto` (tamaño, tablas de cuantización y muestreo; los píxeles no se abrieron):
Niebla y La Mierla son JPEG de 2500×1546, calidad 90 (la True Color de La Mierla, 92) y croma 4:2:0.

- JPEG de 8 bits, calidad 90 y croma 4:2:0, 2500×1546 px a 10 m (25 × 15,5 km).
- B02, B03, B04 y B08 de 10 m. B8A, B11, B12 y SCL de 20 m, por vecino más próximo, que es el remuestreo por
  defecto de Sentinel Hub.
- True Color «L2A optimized» y SWIR B12-B8A-B04 con HighlightCompress. Son las funciones de
  `scripts/generar_casos.py` (`cb_optimizado`, `highlight_compress`, `a_8bit`, `guardar`), que no se ha editado.
- Para comparar, el mismo recorte a 20 m en `cb-por-defecto-jpg` (1250×773 px, JPEG 90 como `generar_casos.py`).
- **Medido**: la app reconoce el render como en los pares oficiales (True Color L2A optimizada y SWIR
  HighlightCompress, los dos «detectados», y el B04 cuadra). Lo dice `comprobacion.json`, caso a caso.

## Dónde están los datos

**Solo en el minipc**, en `~/indra-challenge/data/external/r32-agua/oficial/`:

- `referencias/<sitio>__<fecha>.geojson`: la referencia en EPSG:4326;
- `escenas/<sitio>/<fecha>_<SAT>/bandas.tif`: las bandas a 10 m (B02 B03 B04 B08 B8A B11 B12 SCL, ×10000), con su
  `metadatos.json` (ventana, productos y CRS);
- `casos/<sitio>/<fecha>_<SAT>/{oficial-10m,cb-por-defecto-jpg}/`: `true_color.jpg`, `swir.jpg` y `caso.json`;
- `logs/`.

Las referencias de R25 se hicieron en el portátil, que tiene `data/external/r25-madrid`, y también están en su
`data/external/r32-agua/oficial/referencias/`.

## Cómo se ejecuta

En el minipc, desde `~/indra-challenge` (con `export PATH=$HOME/.local/bin:$PATH`):

```bash
uv run research/prototipos/r32-agua-externa/formato-oficial/generar.py sitios
(cd backend && uv run python ../research/prototipos/r32-agua-externa/formato-oficial/generar.py referencias)
uv run research/prototipos/r32-agua-externa/formato-oficial/generar.py descargar --procesos 4
uv run research/prototipos/r32-agua-externa/formato-oficial/generar.py casos
(cd backend && uv run python ../research/prototipos/r32-agua-externa/formato-oficial/generar.py comprobar)
uv run research/prototipos/r32-agua-externa/formato-oficial/generar.py manifiesto --congelada "2026-10-15 HH:MM"
```

Lo que ya está hecho se salta (`--rehacer` lo repite), y `--solo sitio/fecha …` limita los pasos a esas escenas.

Para medir con el arnés, desde `backend/`: `uv run python ../research/prototipos/r32-agua-externa/arnes/arnes.py medir oficial <módulo.py> <salida.jsonl>`.
El arnés ya conoce esta batería por su nombre, «oficial», y comprueba la congelación y los sha256.

## Para la batería de embalses («lagos»): generar también «oficial-10m»

Haz una lista con el formato de `sitios.json`: `escenas`, y en cada una `sitio`, `tipo`, `fecha`, `plataforma`
(`S2A`, `S2B`, `S2C` o `null`), `embalse`, `referencia` (GeoJSON EPSG:4326 o `null`), `tipo_referencia`,
`caja_lonlat` y `notas`. Después:

```bash
G=research/prototipos/r32-agua-externa/formato-oficial/generar.py
uv run $G descargar --sitios <tu lista.json> --datos data/external/r32-agua/<tu carpeta> --procesos 4
uv run $G casos --datos data/external/r32-agua/<tu carpeta>
(cd backend && uv run python ../$G comprobar --datos ../data/external/r32-agua/<tu carpeta> --salida <nombre.json>)
uv run $G manifiesto --sitios <tu lista.json> --datos data/external/r32-agua/<tu carpeta> \
    --salida <tu bateria.json> --congelada "2026-10-15 HH:MM"
```

- Sin referencia (sequía), la ventana se centra en `caja_lonlat`.
- Con referencia, se elige como abajo.
- Para que dos fechas compartan ventana, añade `"ventana_de": "sitio/fecha"`.
- El manifiesto sale con el formato de «lagos». Si ya tienes el tuyo, copia de él los casos `oficial-10m`.

## Decidido

- **Escenas** (20): Sierra Oeste de diseño, con el 26 jul (S2A, como R17 y el arnés), el 8 ago y el 16 jul de
  control; los 8 incendios de R16, el día del evento, en el satélite de R16; y las 9 escenas con incendio de R25 sin
  las «aparte» ni las reservas (Brieva da dos, el 23 y el 24 jul), en el satélite de R25.
- **Ventana**, elegida sin ejecutar ningún detector, solo con la referencia y la SCL. Entre las posiciones con
  ≤ 1 % sin dato:
  - las que dejan todo el quemado a ≥ 1 km del borde o, si no cabe, el 99 % del máximo que cabe;
  - de esas, la que más agua (SCL = 6) a ≤ 5 km del quemado encierra.

  En Sierra Oeste, además, el Burguillo entero: es el mayor cuerpo de agua a ≤ 10 km de El Barraco. Las tres
  fechas usan la ventana del 26 jul.

  Una primera regla, «≥ 90 % del quemado y la que más agua», cortaba hasta el 10 % de incendios que cabían enteros.
  Se cambió antes de generar ningún caso, y lo bajado con ella se borró.
- **Referencias**, las de cada batería de origen:
  - R16, EMS `observedEventA` de sus productos, simplificado a 2 m como R16;
  - R25, EFFIS o EMS como R25, sin la exclusión de R25 de lo que está a ≤ 100 m de otros incendios de EFFIS;
  - Sierra Oeste, todo EMSR900 como la batería «sierra» del arnés, recortado a la caja de Sierra Oeste y sin
    unir (unirlo tardaba más de 6 min; al rasterizar da lo mismo).

  El dominio de EMS (AOI y zonas no analizadas) no va: el formato no tiene campo para él.
- **16 jul**: `tipo` `sequia` y sin referencia. Allí El Barraco arde y no tiene referencia, así que el arnés lo
  cuenta como sobra.
- **Calidad JPEG 90** también para la True Color, aunque la de La Mierla es 92: 90 es la de Niebla y comprime algo
  más.
- **20 m para comparar**: un píxel de cada bloque de 2×2 de 10 m (`[1::2, 1::2]`). Las bandas de 20 m vuelven a su
  valor nativo, porque las esquinas de la ventana caen en múltiplos de 60 m.
- **CRS**: el de la tesela más repetida en la ventana, para no reproyectar.

## Lo medido (12:43, en el minipc)

- **20 escenas y 40 casos.** Cada caso se probó con y sin escala, y el arnés carga las 80 especificaciones.
  `arnes.casos_de` comprueba la congelación y los 159 sha256, y da escala 10 m a `oficial-10m` y 20 m a
  `cb-por-defecto-jpg`.
- **40/40 con el render de los oficiales**: True Color `cb_optimized` y SWIR `hcv`, los dos `detected`, con el B04
  cuadrando y sin avisos (`comprobacion.json`).
- **40/40 con la malla esperada** (`r09_ref.case_grid`): 10 m y 2500×1546, o 20 m y 1250×773.
- **Los JPEG pesan como los oficiales**: los nuestros, de 1,1 a 1,3 MB; los de Niebla y La Mierla, de 0,9 a 1,45 MB.
- **Datos en el minipc**: escenas 662 MB, referencias 299 MB y casos 58 MB. Las dos referencias de Sierra Oeste
  ocupan 146 MB cada una.

| Sitio | Escena | Referencia | Quemado en la ventana (ha) | Quemado total (ha) | Agua SCL a ≤ 5 km (ha) | Sin dato (%) |
|---|---|---|---|---|---|---|
| sierra-oeste-2026 | 2026-07-26_S2A | EMS (EMSR900) | 20289 | 52758 | 662 (Burguillo entero, 572 ha) | 0 |
| sierra-oeste-2026 | 2026-07-16_S2A, 2026-08-08_S2B | ninguna / EMS | la ventana del 26 jul | | | 0 |
| huelva-2026 | 2026-06-09_S2B | EMS | 3699 | 3782 | 324 | 0 |
| aragon-2026 | 2026-07-18_S2C | EMS | 10227 | 10687 | 7 | 0 |
| castellon-2026 | 2026-07-30_S2A | EMS | 7157 | 7157 | 3 | 0 |
| trancoso-2025 | 2025-08-11_S2C | EMS | 7087 | 8233 | 66 | 0 |
| ferreruela-2025 | 2025-08-16_S2B | EMS | 6082 | 6132 | 0 | 0 |
| varnavas-2024 | 2024-08-12_S2B | EMS | 6099 | 8591 | 1825 | 0 |
| evros-2023 | 2023-08-20_S2A | EMS | 5043 | 5043 | 1186 | 1,0 |
| tenerife-2023 | 2023-08-18_S2A | EMS | 5874 | 5874 | 454 | 0 |
| valmojado-2025 | 2025-07-21_S2B | EFFIS | 3245 | 3245 | 0 | 0 |
| loeches-2024 | 2024-08-05_S2B | EFFIS | 756 | 756 | 12 | 0 |
| zarzalejo-2020 | 2020-08-04_S2A | EFFIS | 1112 | 1112 | 0 | 0 |
| vegas-de-matute-2026 | 2026-08-18_S2B | EFFIS | 1255 | 1255 | 8 | 0 |
| puentes-viejas-2026 | 2026-07-21_S2C | EFFIS | 860 | 860 | 329 | 0 |
| la-mierla-2026 | 2026-07-21_S2C | EMS (EMSR898) | 15035 | 26719 | 67 | 0 |
| brieva-2026 | 2026-07-23_S2A | EMS (EMSR900 AOI01) | 2977 | 2977 | 0 | 0 |
| brieva-2026 | 2026-07-24_S2C | EFFIS | 3493 | 3493 | 0 | 0 |
| toledo-2019 | 2019-07-01_S2A | EFFIS | 1282 | 1282 | 45 | 0 |

«Quemado» es la referencia rasterizada a 20 m sobre la caja que se bajó para elegir la ventana. Siete escenas casi
no tienen agua cerca del fuego: sirven para la puerta (lo que se pierde), no para el beneficio. Los embalses están
en Sierra Oeste, Puentes Viejas, Huelva, Toledo y las costas de Varnavas, Evros y Tenerife.

- **La Mierla**: es la misma escena que el par oficial de desarrollo, pero hecha por nosotros. La imagen oficial no
  se ha abierto.
- **Sierra Oeste 26 jul**: va en S2A, como R17 y la batería «sierra» del arnés. La S2B, sobre la que delineó EMS,
  no llega al Burguillo: con ella la ventana se iba al este, y se rehizo.
- **Lo que no se hizo**: el dominio de EMS y la exclusión de otros incendios de EFFIS no van en la referencia. Las
  imágenes de `data/reto` no se abrieron. No se ha ejecutado ningún detector sobre esta batería.
