"""R18: pasa la regla final (`regla.quitar_sueltos`) por casos reales. Comprueba que quita lo mismo que la
regla del evaluador sobre la tabla de `medir.py`, cronometra su coste y dice dónde caen los trozos de
incendios ajenos que quita.

Uso, desde backend/: uv run python ../research/prototipos/r18-trozos-sueltos/comprobar.py
"""

import json
import sys
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))

import evaluar  # noqa: E402
import medir  # noqa: E402
import numpy as np  # noqa: E402
from pyproj import Transformer  # noqa: E402
from regla import OCHO, quitar_sueltos  # noqa: E402
from scipy import ndimage as ndi  # noqa: E402

from tests.acceptance import r09_ref  # noqa: E402

CASOS = (
    ("24jul", "png-lineal", 20.0), ("24jul", "png-lineal", None), ("26jul", "png-lineal", 20.0),
    ("8ago", "png-lineal", 20.0), ("8ago", "cb-por-defecto-60m", 60.0), ("16jul", "cb-por-defecto-jpg", None),
    ("trescantos", "cb-por-defecto", 20.0),
)  # fmt: skip


REGLA = "union_>1000m_de_probable_o_posible_<1ha"


def main():
    salida = {}
    for fecha, formato, escala in CASOS:
        carpeta = medir.CASOS / medir.FECHAS[fecha][0] / formato
        scene, dets = medir.detectar(carpeta, escala)
        b, f = dets["burned_area"], dets["active_fire"]
        fuego = getattr(f, "mask", np.zeros_like(b.mask))
        tiempos = []
        for _ in range(3):
            t0 = time.perf_counter()
            r = quitar_sueltos(b.mask, b.level, fuego, scene.filter_scale_m)
            tiempos.append(time.perf_counter() - t0)
        nombre = f"{fecha}_{formato}_{'sin-escala' if escala is None else f'{escala:g}m'}"
        z = np.load(medir.SALIDA / f"{nombre}.npz")
        T, crs, _ = r09_ref.case_grid(carpeta)
        clases, _ = medir.verdad(fecha, carpeta, scene.valid)
        aj = clases["ajeno"] & r.quitado
        sitios = []
        if aj.any():
            lab, n = ndi.label(aj, OCHO)
            to = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
            for i, (cy, cx) in enumerate(ndi.center_of_mass(aj, lab, range(1, n + 1)), 1):
                px = int((lab == i).sum())
                if px * abs(T.a) ** 2 / 1e4 >= 1:
                    lon, lat = to.transform(*(T * (cx + 0.5, cy + 0.5)))
                    sitios.append({"lat": round(lat, 4), "lon": round(lon, 4), "ha": round(px * abs(T.a) ** 2 / 1e4, 1)})
        salida[nombre] = {
            "segundos_min": round(min(tiempos), 3),
            "px_quitados": int(r.quitado.sum()),
            "trozos": [r.trozos_antes, r.trozos_despues],
            "tabla_trozos_antes": int(z["px"].size),
            "tabla_px_quitados": int(z["px"][evaluar.REGLAS[REGLA](dict(z))].sum()),
            "ajenos_quitados_≥1ha": sitios,
        }
        print(nombre, salida[nombre], flush=True)
    (AQUI / "comprobacion.json").write_text(json.dumps(salida, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
