# R35: situar en el mapa zonas que no conocemos

Prototipo de R35. El entregable, con las cifras, es [`research/teledeteccion/situar-zonas-nuevas.md`](../../teledeteccion/situar-zonas-nuevas.md). No es código de la aplicación: usa `wildfire.registration` sin cambiarlo.

Los datos van a `data/external/r35/` (fuera de git): las escenas de la biblioteca del camino A (1,98 GB), su preparación (503 MB) y la batería (94 MB). Necesitan red una vez: EFFIS, la API de EMS y Earth Search, sin cuenta.

## Pasos, desde la raíz del repo

| Paso | Comando | Tarda (15 oct, PC de casa) | Deja |
|---|---|---|---|
| 1. Zonas candidatas | `cd backend && uv run python ../research/prototipos/r35-zonas-nuevas/candidatas.py` | ~5 s | `candidatas.json`: 65 incendios en 54 zonas |
| 2. Pasada de referencia de cada zona | `cd backend && uv run --with pystac-client python ../research/prototipos/r35-zonas-nuevas/fechas_referencia.py` | ~50 s | `referencias.json` |
| 3. Bajar la biblioteca | `python3 research/prototipos/r35-zonas-nuevas/bajar_biblioteca.py --a-la-vez 3` | ~25 min (64,5 s por zona) | `sentinel2/<zona>/`, `descargas.csv` |
| 4. Prepararla | `cd backend && uv run python ../research/prototipos/r35-zonas-nuevas/preparar_biblioteca.py` | ~2 min | `reference_library/*.npz`, `preparacion.csv` |
| 5. La batería (ya congelada) | `bateria.py` la definió; no se vuelve a lanzar: `bateria.json` es el manifiesto | — | — |
| 6. Generar sus imágenes | `cd backend && uv run --with odc-stac --with pystac-client python ../research/prototipos/r35-zonas-nuevas/generar_bateria.py --a-la-vez 2` | ~20 min (53 s por consulta) | `bateria/<id>/`: los dos JPEG y `verdad.json` |
| 7. Medir las estrategias | `cd backend && uv run python ../research/prototipos/r35-zonas-nuevas/medir.py main fecha-5 fecha-8 criba-3 mixta-5 mixta-8` | ~40 min con el PC cargado | `resultados.csv` |
| 8. La distribución nula | `cd backend && uv run python ../research/prototipos/r35-zonas-nuevas/nula.py` | ~1 h | `nula.csv` |
| 9. Puestos de la zona buena | `cd backend && uv run python ../research/prototipos/r35-zonas-nuevas/criba_rangos.py` | ~10 min | `criba_rangos.csv` |
| 10. Tiempos por pieza | `cd backend && uv run python ../research/prototipos/r35-zonas-nuevas/tiempos.py` | ~10 min | `tiempos.json` |
| 11. Los pares oficiales | `cd backend && uv run python ../research/prototipos/r35-zonas-nuevas/medir_oficiales.py` | ~2 min | `oficiales.csv` |
| 12. Tablas | `python3 research/prototipos/r35-zonas-nuevas/resumen.py` | — | las tablas del entregable |
| 13. Propuesta para `library.toml` | `python3 research/prototipos/r35-zonas-nuevas/propuesta_biblioteca.py` | — | `biblioteca-propuesta.toml`, `bajar-biblioteca.sh` |

`medir_oficiales.py` compara con el registro de la sonda del triaje, que está en `~/.cache/triaje-15-oct/generalizacion/` del PC donde se midió: en otro equipo, cambia esa ruta.

## Archivos

- `comun.py`: rutas, la búsqueda en Earth Search y la cobertura de una pasada.
- `descargar_rapido.py`: `scripts/descargar_escenas.py` con `--satelite` (solo una pasada del día) y `--hilos` (lectura en paralelo, que no acelera: el cuello es el ancho de banda).
- `buscar_zona.py`: lo que cambiaría en `registration/`: el orden por fecha, la biblioteca perezosa y la criba. Sus pruebas, en `test_buscar_zona.py` (`cd backend && uv run pytest -q ../research/prototipos/r35-zonas-nuevas/test_buscar_zona.py`).
- `intentos.py`: los intentos de una consulta contra cada zona, con el solape de su caja.
