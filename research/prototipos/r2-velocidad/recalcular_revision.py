# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "scipy", "rasterio>=1.4", "pillow>=10"]
# ///
"""Recalcula solo el control de cicatriz afectado por R15-R02-H2.

    uv run research/prototipos/r2-velocidad/recalcular_revision.py
"""

import json
import time

import numpy as np
from scipy import ndimage as ndi

import velocidad as V


def principal():
    inicio = time.monotonic()
    ruta = V.AQUI / "resultados.json"
    resultado = json.loads(ruta.read_text())
    registro = resultado["corregistro"]
    primero, segundo = V.leer(V.T1), V.leer(V.T2)
    valido = primero["valido"] & segundo["valido"]
    lejos = ~ndi.binary_dilation(V.fuego(primero) | V.fuego(segundo), iterations=10) & valido
    avances, _ = V.control_cicatriz(primero, segundo, lejos, (registro["dy"], registro["dx"]))
    mediana = float(np.median(avances))
    resultado["control_cicatriz"] = dict(n=int(avances.size), mediana_px=mediana,
        p10_px=float(np.percentile(avances, 10)), p90_px=float(np.percentile(avances, 90)),
        mad_px=float(np.median(np.abs(avances - mediana))))
    ruta.write_text(json.dumps(resultado, indent=1, ensure_ascii=False))
    print(resultado["control_cicatriz"])
    print("Tiempo (s)", round(time.monotonic() - inicio, 2))


if __name__ == "__main__":
    principal()
