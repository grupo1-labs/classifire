"""La distribución nula: cada consulta de la batería contra cada zona de la biblioteca, con las dos imágenes.

De cada pasada gruesa apunta los inliers, si la afín es plausible (la regla de hoy), la escala en m/px que
implica para la consulta (con la escena de referencia a 60 m), el giro, la parte de la imagen que cubren sus
inliers (envolvente convexa) y cuánto se solapa la caja de la zona con el encuadre real. Así se ve el margen
entre lo que da una zona equivocada y el umbral de 25 inliers.

Uso: cd backend && uv run python ../research/prototipos/r35-zonas-nuevas/nula.py
Escribe `data/external/r35/nula.csv` (todas) y `nula.csv` en este directorio (las de ≥ 10 inliers o con solape).
"""

import csv
import json

import cv2
import numpy as np
from shapely.geometry import MultiPoint, box
from wildfire.registration.library import _load
from wildfire.registration.method import coarse, plausible, prepare_query

from comun import BATERIA, DATOS, PROTOTIPO
from medir import cargar_consulta, zonas_biblioteca

REFERENCIA_M = 60.0


def main() -> None:
    cv2.setRNGSeed(0)
    cajas = {z["zona"]: box(*z["caja"]) for z in json.loads((DATOS / "candidatas.json").read_text())}
    zonas = zonas_biblioteca()
    escenas = {z.nombre: _load(z.nombre, z.archivo) for z in zonas}
    manifiesto = json.loads((PROTOTIPO / "bateria.json").read_text(encoding="utf-8"))
    # Primero las zonas sin incendio (ninguna zona las cubre: todo lo que den es de zonas equivocadas)
    consultas = sorted(manifiesto["consultas"], key=lambda c: c["tipo"] != "sin_incendio")
    campos = ["id", "tipo", "imagen", "zona", "solape", "inliers", "plausible", "aceptada", "escala_m", "ejes",
              "giro", "envolvente"]
    # Si se cortó, sigue donde iba: añade las consultas que faltan
    hechas = set()
    if (DATOS / "nula.csv").exists():
        hechas = {f["id"] for f in csv.DictReader((DATOS / "nula.csv").open(encoding="utf-8"))}
    modo = "a" if hechas else "w"
    todas = (DATOS / "nula.csv").open(modo, newline="", encoding="utf-8")
    filtradas = (PROTOTIPO / "nula.csv").open(modo, newline="", encoding="utf-8")
    w_todas, w_filtradas = csv.DictWriter(todas, fieldnames=campos), csv.DictWriter(filtradas, fieldnames=campos)
    if not hechas:
        w_todas.writeheader()
        w_filtradas.writeheader()
    for c in consultas:
        if c["id"] in hechas:
            continue
        filas = []
        tc, swir, verdad, _ = cargar_consulta(BATERIA / c["id"])
        alto, ancho = swir.shape[:2]
        encuadre = box(*c["caja"])
        for nombre_imagen, imagen in (("swir", swir), ("true_color", tc)):
            q = prepare_query(imagen)
            for z in zonas:
                m = coarse(q, escenas[z.nombre].image(nombre_imagen).features)
                fila = {"id": c["id"], "tipo": c["tipo"], "imagen": nombre_imagen, "zona": z.nombre,
                        "solape": round(encuadre.intersection(cajas[z.nombre]).area / encuadre.area, 3),
                        "inliers": m.inliers, "plausible": "", "aceptada": m.accepted, "escala_m": "",
                        "ejes": "", "giro": "", "envolvente": ""}  # fmt: skip
                if m.to_reference is not None:
                    a = m.to_reference[:2, :2]
                    sx, sy = np.linalg.norm(a[:, 0]), np.linalg.norm(a[:, 1])
                    fila.update({
                        "plausible": plausible(m.to_reference),
                        "escala_m": round(float((sx + sy) / 2 * REFERENCIA_M), 2),
                        "ejes": round(float(sx / sy), 2) if sy > 0 else "",
                        "giro": round(float(np.degrees(np.arctan2(a[1, 0], a[0, 0]))), 1),
                        "envolvente": round(MultiPoint(m.query_points).convex_hull.area / (ancho * alto), 4)
                        if len(m.query_points) >= 3 else 0,
                    })  # fmt: skip
                filas.append(fila)
        w_todas.writerows(filas)
        w_filtradas.writerows(fl for fl in filas if fl["inliers"] >= 10 or fl["solape"] > 0)
        todas.flush()
        filtradas.flush()
        print(c["id"], "hecho", flush=True)
    todas.close()
    filtradas.close()


if __name__ == "__main__":
    main()
