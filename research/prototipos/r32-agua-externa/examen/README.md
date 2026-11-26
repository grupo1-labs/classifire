# R32, examen temprano en las imágenes oficiales

Mide, en los tres pares oficiales de `data/reto/`, lo ya congelado: **F1** (la app de hoy) y **F1 + `orilla_estricta`** (R31, congelada el 15 oct a las 07:50). Solo mide. Nada de aquí se usa para elegir ni para ajustar. Las cifras están en `TEMPRANO.md`.

**Examen final (15 oct, tarde): [`FINAL.md`](FINAL.md)**, con `final.py`. Mide las 9 candidatas congeladas de R32 y R33 en los tres pares, con la misma referencia y las mismas cifras que el examen temprano ([`TEMPRANO.md`](TEMPRANO.md)) y que el avance de R32 (`avance-r32/EXAMEN.md`).

## Examen final: `final.py`

| Archivo | Qué es |
|---|---|
| `final.py` | `huellas`, `medir <par> <sin\|reg>`, `recortes <par>`, `tiempo` y `tabla` (el docstring dice cómo se usa) |
| `final-<par>-<esc>.jsonl` | una fila por candidata y modo (`sola` sobre F1, `sumada` a F1 + OE), más la fila `(base)` con F1 y F1 + OE; las cifras de `avance-r32` (`frente_a`) |
| `final-huellas-<máquina>.json` | los sha256 de lo congelado, comprobados en cada máquina |
| `final-tiempos-debian.json` | lo que añade cada candidata a la cadena en el portátil (Ávila-Madrid, 9930 × 6141) |
| `<par>/final-masas@<esc>.json` | por masa de agua conocida y máscara: ha a ≤ 60 m, de ellas lejos de EMS, y sobre el agua |
| `<par>/final-recorte-*.png` | F1 \| F1 + OE \| + sam2-agua-oscura \| + clasif_trozo_estricto \| + gsw_quitar, en los sitios de `avance-r32` |

Se ejecuta en el **minipc** (el venv de R33 trae torch, transformers y scikit-learn), desde `backend/`:

```bash
V=../data/external/r33-vision/venv/bin/python; F=../research/prototipos/r32-agua-externa/examen/final.py
$V $F huellas && $V $F medir madrid-avila sin && $V $F medir madrid-avila reg && $V $F recortes madrid-avila
```

Las máscaras (`final@<esc>.npz`, empaquetadas con `np.packbits`), la máscara de SAM 2 de cada par (`sam2.npz`), los enlaces `true_color.jpg`/`swir.jpg` que pide SAM 2 y los registros están en `data/external/r32-agua/examen/final/` del **minipc**; en el portátil, solo `madrid-avila/sam2.npz` (para `tiempo`).

## Qué hay (examen temprano)

| Archivo | Qué es |
|---|---|
| `examen.py` | `cadena`, `registrar`, `capas`, `medir` y `zoom` de un par (el docstring dice cómo se usa) |
| `todo.sh` | los cinco pasos de un par, en orden, con su registro en `data/external/r32-agua/examen/logs/<par>.log` |
| `bajar_minipc.sh` | lo que baja de internet en el minipc: EMSR913 (Niebla), EMSR898 (La Mierla) y las L2A del mismo día con caja holgada |
| `<par>/registro.json` | la georreferencia del registro: `crs`, `transform` (afín de rasterio en la rejilla del par), `px_m`, residuo, inliers y la referencia usada |
| `<par>/cadena@<esc>-<máquina>.json` | píxeles marcados, si la cadena da lo mismo que la app y los tiempos (`esc` = `sin` o `reg`) |
| `<par>/medidas.json` | las cifras por escala (`sin`, `reg`), cadena (`f1`, `f1_oe`) y definición del agua (`union`, `conocida`): ha marcadas, cerca del agua, sobre el agua del día, en el vaso, pérdida y sobra quitada; y las 8 masas de agua con más área marcada cerca |
| `<par>/nombres.json` | caché de los nombres de OSM por punto (Overpass falló el 15 oct; queda el municipio de Nominatim) |
| `<par>/zoom<N>.png`, `<par>/zoom.json` | las 2 ventanas de 256 px con más falso positivo de agua, a resolución nativa (×2), sin escala: rojo = F1 que `orilla_estricta` deja; amarillo = lo que quita; cian = agua conocida; blanco = EMS |
| `<par>/recorte-masa<N>.png` | las 4 masas de agua con más área marcada cerca, sin escala: rojo = F1 que `orilla_estricta` deja; amarillo = lo que quita; borde cian = agua conocida; borde magenta = SCL 6 fuera de ella; borde blanco = EMS |

## Cómo se ejecuta

Desde la raíz del repo, en el minipc (lo pesado y las descargas) o en el portátil (los tiempos):

```bash
bash research/prototipos/r32-agua-externa/examen/bajar_minipc.sh          # una vez, en el minipc
bash research/prototipos/r32-agua-externa/examen/todo.sh <par>             # registrar cadena-sin cadena-reg capas medir
cd backend && uv run python ../research/prototipos/r32-agua-externa/examen/examen.py cadena madrid-avila --escala sin --reps 2
```

`<par>` = `madrid-avila`, `la-mierla-guadalajara` o `niebla-huelva`.

## Cargar cada par con su georreferencia y su referencia (para el examen final)

```python
import sys; sys.path.insert(0, "research/prototipos/r32-agua-externa/examen")
import examen as E                          # pone en el path R17 (comun) y R31 (reglas_estrictas)
reg = E.registro(par)                       # crs, transform, forma, px_m
scene, dets, _, _ = E.escena(par, None)     # como la app, sin escala; con reg["px_m"], con la del registro
capas = np.load(E.datos(par) / "capas.npz") # scl6, wc80, gsw (y *_dato), real (EMS) y conocido, en la rejilla del par (minipc)
```

- La rejilla del par es la de su SWIR (las dos imágenes tienen el mismo tamaño). `transform` va en el orden de rasterio: `Affine(*reg["transform"])`.
- `real`: el quemado de referencia. `conocido`: `real` más otros productos que no cuentan como sobra. Ver `PARES` en `examen.py`.

| Par | L2A del mismo día (referencia del registro y SCL) | Quemado de referencia (`real`) | No cuenta como sobra (`conocido`) |
|---|---|---|---|
| `madrid-avila` | 26 jul, S2A y S2B: `data/external/r32-agua/examen/madrid-avila/sentinel2/` (minipc, caja holgada) o `data/external/sentinel2/sierra-oeste-2026/2026-07-26_S2*` (las dos máquinas) | EMSR900 AOI02_DEL_M2 + AOI03_DEL_M2 (S2B del 26 jul) | todos los productos de EMSR900 |
| `la-mierla-guadalajara` | 21 jul, S2C: `data/external/r32-agua/examen/la-mierla-guadalajara/sentinel2/` (minipc) o `data/external/r25-madrid/la-mierla-2026/sentinel2/2026-07-21_S2C` (portátil) | EMSR898 AOI01_DEL_M1 (S2 del 21 jul, 10:56) | y AOI02_DEL_M0 (Selas, S2 del 21 jul) |
| `niebla-huelva` | 8 ago, S2B: `data/external/r32-agua/examen/niebla-huelva/sentinel2/` (minipc). La S2A del 8 ago solo cubre el borde oeste y no registra | EMSR913 AOI01_DEL_M0 (Legion, 8 ago 06:43 UTC; S2 pasa a las 11:20) | y AOI01_DEL_M1 (Legion, 9 ago) |

## Dónde están los datos

- **Minipc** (`~/indra-challenge/data/external/r32-agua/examen/`): las L2A de caja holgada, EMSR913 y EMSR898, `worldcover.tif` y `gsw.tif` por par (recortes de R21, lon/lat), `capas.npz` y las máscaras `mascaras@{sin,reg}.npz`.
- **Portátil**: las máscaras de Ávila-Madrid (`data/external/r32-agua/examen/madrid-avila/mascaras@{sin,reg}.npz`, iguales píxel a píxel a las del minipc) y sus tiempos. `capas.npz` solo está en el minipc (rehacerla aquí pide bajar WorldCover y GSW: `examen.py capas <par>`).
- `registro.json` de Ávila-Madrid se hizo en el portátil contra `data/external/sentinel2/sierra-oeste-2026/2026-07-26_S2A`. Si se repite `registrar madrid-avila` en el minipc, prueba antes las L2A de caja holgada (mismo nombre de carpeta) y puede cambiar unos metros (≤ 2,9 m medidos).

## Decidido

- El agua se mide de dos maneras: «union» = SCL 6 (todas las L2A del día) ∪ WorldCover 80 ∪ GSW > 0, como pedía el encargo; y «conocida» = WorldCover 80 ∪ GSW > 0. La segunda es la que se lee, porque la SCL del día llama agua a parte de la cicatriz recién quemada (552 ha en Ávila-Madrid, 458 dentro de EMS). «Cerca del agua» = a ≤ 60 m, contando lo que cae dentro.
- Con «conocida», «agua del día» = con SCL 6 ese día y «vaso» = sin SCL 6 ese día.
- «Sobra» = a más de 100 m de `conocido`: lo que ardió en otra fecha de la misma activación u otro fuego del mismo día no cuenta como falso positivo.
- Las masas de agua son los componentes conexos (8 vecinos) del agua «conocida»; cada píxel marcado cerca del agua cuenta para la masa más cercana. El nombre sale de OSM (Overpass, en el agua más cercana a la mediana de lo marcado junto a ella); si Overpass no contesta, el municipio de Nominatim.
- El registro prueba cada L2A del día por separado y se queda con la aceptada con más inliers. La L2A es la de `scripts/descargar_escenas.py` (render lineal ×2,5), preparada en memoria con `prepare_reference`.
- Las medidas en ha usan el píxel del registro medido en la UTM de la huella.
- Lo pesado y las descargas, en el minipc; los tiempos, en el portátil. Las CPU no siempre dan resultados idénticos bit a bit (AVX2 frente a AVX-512), pero en Ávila-Madrid las dos máquinas dieron los mismos píxeles.
