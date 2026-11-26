# R26: revisión de la noche

Comprobaciones de [revision-de-la-noche.md](../../teledeteccion/revision-de-la-noche.md). Todo se ejecuta desde `backend/`
(`uv run python ../research/prototipos/r26-revision/<script>.py`), salvo `casos_ganancia.py`, `tabla.py` y
`comprobar.py`, que van desde la raíz. Los resultados van a `data/external/r26-revision/`.

- `comun.py`: carga como el jueves, la verdad (EMS, EFFIS, El Barraco) y la cadena de F1 con los ganchos de R17.
- `ajenas/`: copias literales de las reglas de R16–R23 y R25 (ver su README).
- `medir.py`: todas las reglas, solas, en serie y unidas, por fecha y formato. `tabla.py` lo resume.
- `casos_ganancia.py`: `png-lineal` con ganancia 2,0 y 3,0, para el render no supuesto.
- `diagnostico_23jul.py`: los trozos de quemado real que quitan R20 y R22 el 23 jul, con miniaturas.
- `incremento.py`: qué añaden R19, R20 y R22 sobre R18, enteras y con la guarda de 500 m o 1 km.
- `guarda_sola.py`: R19 y R22 con la guarda de 500 m, sin R18.
- `r16_guarda.py`: las reglas que quitan trozos, enteras y con guarda, en los 8 incendios de R16.
- `trampas_guarda.py`: R19 y R22, enteras y con la guarda, en las trampas sin incendio de R22.
- `r17_aragon.py`: la sombra de nube que R17 toma por agua en Aragón.
- `r21_guarda.py`: la guarda de R21 frente al quemado de EMS del día (`--regla`: la regla de R21 con ella).
- `r25.py` y `r25_humo.py`: `trozos_claros` de R25 en estas baterías, y el trozo casi todo bajo el humo.
- `tiempo.py`: lo que tardan las reglas, solas y en serie.
- `comprobar.py`: cada hallazgo como comprobación; sale con código 1 mientras alguno siga confirmado.
- `ruff.toml`: lo de `backend/pyproject.toml` con líneas de 120 y sin `ajenas/`.
