# La batería de embalses de R32 y R33

La prueba fuera de muestra de las dos investigaciones: 6 incendios que llegan a un embalse (5 hasta la misma
orilla) y 4 embalses en sequía sin incendio. Los sitios se eligieron y se congelaron a las 12:40 del 15 oct, antes de
medir nada en ellos. **Los casos se congelaron a las 13:15 (`bateria.json`)**: 10 sitios y 50 casos, sin ejecutar la
cadena de detección.

- `bateria.json`: **la batería congelada**, con el formato de «lagos» (`../arnes/USO.md`) y el sha256 de sus 176
  archivos. El arnés la lee como `lagos`. Además de los campos del formato, cada sitio lleva `ventana_10m_lonlat` y
  `crs_10m`, la ventana del caso `oficial-10m`.
- `lagos.py`: baja, genera, comprueba y congela. Su docstring dice cómo se llama cada paso.
- `comprobacion.json`: lo que se comprobó caso a caso: la carga con y sin escala, el render que reconoce la app, la
  extensión, si el vaso, el contacto y el quemado caen dentro, y la SCL de cada escena.
- `lista-oficial.json`: la entrada de `../formato-oficial/generar.py` para los casos `oficial-10m`.
- `SITIOS.json`: los sitios elegidos. Por sitio: caja (lon/lat), fecha, items de STAC (`sentinel-2-c1-l2a`), nubes,
  vaso, referencia (EMS u EFFIS) y cercanía. Lleva las reservas.
- `ELECCION.md`: el porqué de cada sitio, las reservas y los descartados con su motivo.
- `CRITERIO.md`: el criterio, escrito antes de buscar, y sus enmiendas con hora.
- `buscar.py`: lo que se midió para elegir (EMS, EFFIS, GSW, STAC y SCL). Órdenes: `prueba`, `ems [códigos]`,
  `effis`, `escenas` y `sequia`. Se ejecuta desde `backend/` con `uv run python ../research/prototipos/r32-agua-externa/bateria/buscar.py <orden>`.
- `sitios.py`: escribe `SITIOS.json` a partir de lo medido y de la elección (`python3 .../sitios.py`).
- `candidatos_*.json`, `escenas.json` y `sequia.json`: lo medido para elegir.

## Datos: solo en el minipc

En `~/indra-challenge/data/external/r32-agua/lagos/` (1,7 GB):

| Carpeta | Qué hay |
|---|---|
| `referencias/<sitio>.geojson` | el quemado de referencia en EPSG:4326, solo los rasgos a ≤ ~20 km de la caja |
| `escenas/<sitio>/<fecha>_<SAT>/bandas.tif` | L2A a 20 m de la caja, en la UTM de su centro (B02 B03 B04 B08 B8A B11 B12 SCL, ×10000) |
| `casos/<sitio>/<fecha>_<SAT>/<formato>/` | los 14 formatos de `scripts/generar_casos.py`; la batería usa 4 |
| `oficial/escenas/…/bandas.tif` y `oficial/casos/…/oficial-10m/` | la ventana de 2500×1546 px a 10 m y su caso |
| `logs/` | los registros de cada paso |

La caché de EMS de la elección está en `~/indra-challenge/data/external/r32-bateria/`.

## Cómo medir

En el minipc, desde `backend/` (antes, `export PATH=$HOME/.local/bin:$PATH`):

```bash
uv run python ../research/prototipos/r32-agua-externa/arnes/arnes.py medir lagos <modulo.py> <salida.jsonl> --procesos 2
```

Son 100 especificaciones: 50 casos, cada uno con la escala de su formato y sin escala.

## Lo medido (13:15, en el minipc)

**50 de 50 casos pasan la comprobación.**

- Cargan con `wildfire.inputs.load` con escala y sin ella, con la forma de su malla.
- Con incendio, el vaso entero, el punto de contacto y quemado de la referencia caen dentro. En sequía, el centro del
  embalse.
- Ninguna ventana corta una batería usada, una zona oficial ni otro sitio de la batería.
- `arnes.casos_de("lagos")` comprueba la congelación y los 176 sha256, y da las 100 especificaciones.

| Sitio | Referencia | Quemado en la caja de 20 m (ha) | Quemado en `oficial-10m` (ha) | Agua SCL caja / ventana (ha) | Nubes caja / ventana (%) |
|---|---|---|---|---|---|
| odelouca-2018 | EFFIS 14031 | 27.615 | 22.293 | 629 / 569 | 0 / 0 |
| sil-a-rua-2025 | EMSR837 AOI01 M9 | 28.386 | 14.412 | 655 / 275 | 0,12 / 0,01 |
| almendra-2025 | EMSR837 AOI17 M0 | 6.857 | 3.456 | 5.269 / 2.122 | 0,20 / 0,19 |
| tabua-2024 | EMSR760 AOI03 M1 | 4.789 | 2.668 | 1.187 / 522 | 0 / 0 |
| touvedo-2025 | EMSR824 AOI02 M6 | 6.944 | 6.941 | 663 / 596 | 0,37 / 0,08 |
| la-pena-2026 | EMSR921 AOI01 M1 | 13.858 | 10.487 | 155 / 153 | 0 / 0 |
| bornos-2023 | ninguna | | | 730 / 621 | 4,42 / 2,71 |
| vinuela-2023 | ninguna | | | 140 / 140 | 2,55 / 3,24 |
| cijara-2023 | ninguna | | | 1.564 / 1.432 | 1,93 / 1,00 |
| sau-2023 | ninguna | | | 418 / 416 | 0 / 0 |

**El render que reconoce la app.**

- `cb-por-defecto`, `cb-por-defecto-jpg` y `oficial-10m`: True Color `cb_optimized` y SWIR `hcv`, los dos
  «detected», en los 30 casos, con escala y sin ella.
- `cb-por-defecto-60m`: 7 de 10.
  - En odelouca y tabua, la SWIR `hcv` queda «assumed».
  - En vinuela, la SWIR se lee como `linear` «detected», que es un error.

  Se quedan en la batería: son casos difíciles del formato, no casos rotos.

**La ventana de 10 m sale de la caja** en touvedo (unos 2,6 km al este y al oeste) y en la-pena (unos 0,7 km). En las
demás, sale ≤ 0,3 km o nada. Una fuente externa bajada solo para `caja_lonlat` no cubre esas franjas: hay que usar
`caja_lonlat` ∪ `ventana_10m_lonlat`.

## Decidido (dime si lo cambio)

- La colección es `sentinel-2-c1-l2a` de Earth Search, la de `scripts/descargar_escenas.py`. Deja fuera 2017 y 2022,
  que no tienen escenas en C1 (medido).
- Ninguna caja corta a otra de la batería.
- La preferencia de I4 (vaso ≥ 10 % al descubierto) va antes que las hectáreas a ≤ 60 m. Por eso Baião queda de
  reserva y entra La Peña.
- En sequía, una por región y cuenca. Entran 4: Bornos, La Viñuela, Cíjara y Sau.
- Zonas oficiales: la caja de Ávila-Madrid con margen (−5,10 a −3,35 E, 39,95 a 41,00 N) y 30 km alrededor de La
  Mierla y de Niebla.
- El vaso es GSW `occurrence` de 1 a 100. Overpass (OSM) no respondía ni a las 11:40 ni a las 12:37.
- **20 m**: las bandas de la caja de `SITIOS.json`, con sus items exactos, en la UTM del centro de la caja.
  - Las baja `procesar()` de `r16-generalizacion/descargar_escenas_utm.py`.
  - Los casos los hace `scripts/generar_casos.py`. Ninguno de los dos se ha editado.
- **oficial-10m**: la ventana se centra en la caja.
  - Con incendio, se mueve lo justo para que el vaso (la caja de GSW) y el contacto quepan con 500 m de margen
    (`lagos.centro_ventana`).
  - Solo se mueve La Peña: con la caja centrada, el vaso salía cortado por el sur. Baja unos 2,6 km, y esa escena se
    volvió a bajar.
  - No se usa la regla de `formato-oficial`, que busca el máximo de quemado y de agua, porque no asegura que entre el
    vaso del contacto.
  - Se baja y se genera con `formato-oficial/generar.py` (pasos `descargar` y `casos`), sin editarlo. Su
    `comprobar` no se usa, porque escribe en la carpeta de ese script.
- **Referencias**:
  - EMS: el `observedEventA` del producto de `SITIOS.json`, sacado de la caché de `buscar.py`.
  - EFFIS: el polígono 14031 del WFS, con `buscar.effis`.
  - Solo entran los rasgos a ≤ ~20 km de la caja, para que pesen menos. Al rasterizar en un caso da lo mismo.
  - No llevan dominio de EMS ni exclusión de otros incendios, como la batería «oficial».
- **La comprobación** exige tres cosas:
  - que el caso cargue con y sin escala;
  - que el vaso, el contacto y el quemado (o el centro, en sequía) caigan dentro;
  - que no haya cortes.

  El render se apunta y no se exige: quitar los casos que la app confunde sesgaría la batería.
- **La hora de congelación** es la del paso `congelar` (13:15), después de comprobar los 50 casos. Antes no se midió
  nada en ella.
