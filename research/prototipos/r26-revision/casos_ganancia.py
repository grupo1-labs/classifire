"""R26: casos `png-lineal` con otra ganancia (2,0 y 3,0 en vez de 2,5), para ver si las reglas con umbrales absolutos
de reflectancia (R17, R19, R22) aguantan un render que no es el supuesto. La carga del jueves no sabe la ganancia:
supone 2,5, así que lee la reflectancia ×0,8 (con 2,0) o ×1,2 (con 3,0). El NBR casi no cambia (solo por la saturación
y el redondeo a 8 bits).

Uso (desde la raíz): uv run --with rasterio --with pillow python research/prototipos/r26-revision/casos_ganancia.py
"""

import json
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "scripts"))
import generar_casos as g  # noqa: E402

ESCENAS = {
    "sierra-oeste-2026-07-24": "data/external/sentinel2/sierra-oeste-2026/2026-07-24_S2C",
    "sierra-oeste-2026-08-08": "data/external/sentinel2/sierra-oeste-2026/2026-08-08_S2B",
    "sierra-oeste-2026-07-16": "data/external/sentinel2/sierra-oeste-2026/2026-07-16_S2A",
}
SALIDA = REPO / "data/external/r26-revision/casos"

for nombre, escena in ESCENAS.items():
    refl = g.leer_reflectancia(REPO / escena / "bandas.tif")
    for ganancia in (2.0, 3.0):
        carpeta = SALIDA / nombre / f"png-ganancia-{ganancia:.1f}"
        for capa, canales in (("true_color", g.TRUE_COLOR), ("swir", g.SWIR)):
            rgb = np.stack([refl[b] for b in canales], axis=-1) * ganancia
            g.guardar(carpeta, capa, g.a_8bit(rgb))
        (carpeta / "caso.json").write_text(
            json.dumps(
                {
                    "escena": escena,
                    "ganancia": ganancia,
                    "resolucion_m": 20,
                    "formato": "PNG",
                    "true_color": "B04-B03-B02 lineal",
                    "swir": "B12-B8A-B04 lineal",
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        print(carpeta, flush=True)
