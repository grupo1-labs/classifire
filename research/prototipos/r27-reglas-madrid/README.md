# R27: las reglas de la noche en los incendios de Madrid

El entregable es [reglas-en-madrid.md](../../teledeteccion/reglas-en-madrid.md). Aquí están el código y los resultados.

| Archivo | Qué hace |
| --- | --- |
| `banco.py` | Copia del banco de R24 (`r24-validacion/banco.py`): la cadena de F1 con los ganchos de R17, un adaptador por regla, las combinaciones y la sensibilidad. Carga las reglas de sus prototipos originales (`r17-orillas/reglas.py`…) y añade `trozos_claros` de R25. |
| `medir.py` | Pasa todas las variantes por la batería de R25 (`r25-madrid/bateria.py`: carga, referencia, dominio y `comparar`). Una línea JSON por caso en `data/external/r27-madrid/`. |
| `tablas.py` | `tablas.md` y `resumen.json`: el criterio del 1 % por batería, formato, escala e incendio, lo quitado por clase de WorldCover y los tiempos. |
| `comprobar.py` | Las filas reproducen las de R25, caso a caso (línea base y `trozos_claros`). |
| `diagnostico.py`, `diagnostico.json` | R17 con nubes y en Brieva con JPEG, lo que R19 + R22 quitan fuera del dominio de EMS y lo que queda tras R19 + R22. |
| `sondeo-14oct/sondeo.py`, `sondeo_reglas.py` | El sondeo del 14 oct (copia de `/tmp/fp-sondeo/sondeo.py`, solo cambia la ruta del repo) y su repetición con R19 + R22 y R17 + R19 + R22. |
| `test_banco.py` | La cadena copiada da lo mismo que F1, los adaptadores no añaden ni quitan de más y el de R25 da lo mismo que su sesión. |

Desde `backend/`:

```bash
uv run python ../research/prototipos/r27-reglas-madrid/medir.py --lista madrid           # 176 casos, ~5 min
uv run python ../research/prototipos/r27-reglas-madrid/medir.py --lista sierra           # 56 casos, ~45 min
uv run python ../research/prototipos/r27-reglas-madrid/medir.py --lista madrid --sensibilidad
uv run python ../research/prototipos/r27-reglas-madrid/medir.py --lista sierra --sensibilidad
uv run python ../research/prototipos/r27-reglas-madrid/medir.py --lista madrid --formatos jpg cb-por-defecto-60m-jpg --sufijo jpeg
uv run python ../research/prototipos/r27-reglas-madrid/medir.py --lista sierra --formatos jpg cb-por-defecto-60m-jpg --sufijo jpeg
uv run python ../research/prototipos/r27-reglas-madrid/sondeo_reglas.py
uv run python ../research/prototipos/r27-reglas-madrid/diagnostico.py
uv run --with pytest pytest ../research/prototipos/r27-reglas-madrid/test_banco.py -q
cd .. && python3 research/prototipos/r27-reglas-madrid/comprobar.py
python3 research/prototipos/r27-reglas-madrid/tablas.py --json > research/prototipos/r27-reglas-madrid/tablas.md
```

Necesita `research/prototipos/r25-madrid/` (si aún no está en el repo, `banco.py` lo busca en `~/noche/r25/wt/`) y los datos de R25 en `data/external/r25-madrid/`.
