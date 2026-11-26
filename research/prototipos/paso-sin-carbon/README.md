# Sondas del paso sin carbón

Miden lo que quita `trozo_sin_carbon_semilla_cerca` de R22 (el paso nuevo del área quemada, tras el cierre) con la
propia app: la cadena de `main` con el paso y sin él. No son código de la aplicación. Las cifras no se
guardaron aquí: se rehacen con estas sondas.

Desde `backend/`, con `data/external/` a mano:

| Sonda | Qué mide |
|---|---|
| `pares.sh` | Los tres pares oficiales situados por el registro, con el paso y sin él (`sin_paso.py`), y `medir.py` en los dos caminos. Escribe en `$OUT` (por defecto, `/tmp/paso-sin-carbon`). |
| `medir.py PAR ANALYSIS_JSON EMS [registro]` | En un par oficial, lo que quita el paso, lo que pierde dentro del quemado de EMS (de cualquier fecha) y lo que quita a más de 100 m de EMS. Con `registro`, a la escala que midió el registro; si no, sin escala. |
| `guarda.py PAR ANALYSIS_JSON EMS [registro]` | Lo mismo, con la regla entera y con la guarda de R26 (solo trozos todo posibles, sin fuego a 1 px y a más de 500 m de todo probable). |
| `fuera.py CASOS…` | El 1 % en los casos de Sierra Oeste, frente al quemado de EMSR900 de cualquier fecha: `png-lineal`, `cb-por-defecto`, su JPEG y a 60 m, sin escala y con la real. |
| `sin_paso.py` | La CLI de `wildfire` con el paso apagado. |

Los casos fuera de muestra se generan desde la raíz del repo, unos 3 min cada uno:

```bash
for e in 2026-07-29_S2B 2026-08-02_S2A 2026-08-08_S2B; do
  uv run -q scripts/generar_casos.py data/external/sentinel2/sierra-oeste-2026/$e /tmp/paso-sin-carbon/casos/$e
done
cd backend && PYTHONPATH=. uv run python ../research/prototipos/paso-sin-carbon/fuera.py /tmp/paso-sin-carbon/casos/* \
  ../data/external/casos/sierra-oeste-2026-07-24 ../data/external/casos/sierra-oeste-2026-07-26_S2B
```

`medir.py`, `guarda.py` y `fuera.py` necesitan `PYTHONPATH=.` (usan `tests.acceptance`).
