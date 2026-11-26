"""Los tres pares oficiales, aparte y al final: ¿los sitúa la biblioteca del camino A, y dónde?

Su referencia de comparación no es una verdad independiente: es el registro contra la mejor escena que
tenemos de cada zona. Ávila-Madrid, contra «Sierra Oeste 16 jul» de `main` (a 20 m); Niebla y La Mierla,
contra las escenas a 60 m de la sonda del triaje (`registro-*.json`, en la caché de la sonda).

Uso: cd backend && uv run python ../research/prototipos/r35-zonas-nuevas/medir_oficiales.py
Escribe `oficiales.csv` en este directorio.
"""

import csv
import json
import time
from datetime import date
from pathlib import Path

import numpy as np
from PIL import Image
from wildfire.registration import Registration, load_library, register
from wildfire.registration.library import _load

from buscar_zona import criba, ordenar_por_fecha, preparar_criba
from comun import PROTOTIPO, RAIZ
from medir import errores, zonas_biblioteca

RETO = RAIZ / "data" / "reto"
SONDA = Path.home() / ".cache" / "triaje-15-oct" / "generalizacion"
PARES = {
    "madrid-avila": None,  # contra la biblioteca de main
    "niebla-huelva": SONDA / "registro-niebla-huelva-Niebla_5_ago_S2A_60m.json",
    "la-mierla-guadalajara": SONDA / "registro-la-mierla-guadalajara-La_Mierla_6_jul_S2B_60m.json",
}


def main() -> None:
    zonas = zonas_biblioteca()
    escenas = {z.nombre: _load(z.nombre, z.archivo) for z in zonas}
    rasgos = preparar_criba([z.nombre for z in zonas], [escenas[z.nombre].swir.gray for z in zonas])
    filas = []
    for carpeta, sonda in PARES.items():
        tc_f = next((RETO / carpeta).glob("*True_color.jpg"))
        leer = lambda f: np.asarray(Image.open(f).convert("RGB"))  # noqa: E731
        tc, swir = leer(tc_f), leer(next((RETO / carpeta).glob("*SWIR.jpg")))
        alto, ancho = swir.shape[:2]
        if sonda is None:
            main_lib = load_library()
            ref = register(tc, swir, main_lib)
            assert isinstance(ref, Registration), ref
            verdad = {"crs": ref.crs, "transform": ref.transform, "lado_px": [ancho, alto],
                      "fuente": f"main: {ref.reference_scene}, {ref.inliers} inliers, residuo {ref.residual_m:.1f} m"}  # fmt: skip
        else:
            s = json.loads(sonda.read_text())
            verdad = {"crs": s["crs"], "transform": s["transform"], "lado_px": [ancho, alto],
                      "fuente": f"sonda: {s['referencia']}, {s['inliers']} inliers, residuo {s['residuo_m']} m"}  # fmt: skip
        fecha = date.fromisoformat(tc_f.name[:10])
        por_fecha = ordenar_por_fecha(zonas, fecha)
        inicio = time.perf_counter()
        cribadas = criba(swir, rasgos)
        segundos_criba = time.perf_counter() - inicio
        for estrategia, lista in (
            ("fecha-8", [z.nombre for z in por_fecha[:8]]),
            ("criba-3", [n for n, _ in cribadas[:3]]),
        ):
            r = register(tc, swir, [escenas[n] for n in lista])
            fila = {"par": carpeta, "estrategia": estrategia, "aceptada": isinstance(r, Registration),
                    "zona": getattr(r, "reference_scene", ""), "imagen": getattr(r, "image", ""),
                    "inliers": getattr(r, "inliers", getattr(r, "best_inliers", 0)),
                    "residuo_m": round(getattr(r, "residual_m", float("nan")), 1), "intentos": len(r.attempts),
                    "segundos_registro": round(r.seconds, 2),
                    "segundos_criba": round(segundos_criba, 2) if estrategia == "criba-3" else "",
                    "dif_centro_m": "", "dif_escala_pct": "", "referencia": verdad["fuente"]}  # fmt: skip
            if isinstance(r, Registration):
                centro, escala = errores(r, verdad)
                fila["dif_centro_m"], fila["dif_escala_pct"] = round(centro, 1), round(100 * escala, 3)
            filas.append(fila)
            print(fila, flush=True)
    with (PROTOTIPO / "oficiales.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0]))
        w.writeheader()
        w.writerows(filas)


if __name__ == "__main__":
    main()
