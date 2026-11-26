"""Los intentos de una consulta contra cada zona de la biblioteca, con cuánto se solapa su caja con el
encuadre real: para separar los inliers de una zona equivocada de los de una zona que sí cubre parte.

Uso: cd backend && uv run python ../research/prototipos/r35-zonas-nuevas/intentos.py <id> [<id>…]
"""

import json
import sys

from shapely.geometry import box
from wildfire.registration.library import _load
from wildfire.registration.method import coarse, prepare_query

from comun import BATERIA, DATOS
from medir import cargar_consulta, zonas_biblioteca


def main() -> None:
    cajas = {z["zona"]: box(*z["caja"]) for z in json.loads((DATOS / "candidatas.json").read_text())}
    zonas = zonas_biblioteca()
    escenas = {z.nombre: _load(z.nombre, z.archivo) for z in zonas}
    for ident in sys.argv[1:]:
        tc, swir, verdad, _ = cargar_consulta(BATERIA / ident)
        manifiesto = json.loads((DATOS.parents[2] / "research/prototipos/r35-zonas-nuevas/bateria.json").read_text())
        consulta = next(c for c in manifiesto["consultas"] if c["id"] == ident)
        encuadre = box(*consulta["caja"])
        for nombre_imagen, imagen in (("swir", swir), ("true_color", tc)):
            q = prepare_query(imagen)
            for z in zonas:
                m = coarse(q, escenas[z.nombre].image(nombre_imagen).features)
                solape = encuadre.intersection(cajas[z.nombre]).area / encuadre.area
                if m.inliers >= 10 or solape > 0:
                    print(f"{ident} {nombre_imagen:10s} {z.nombre} inliers {m.inliers:5d} aceptada {m.accepted!s:5s} "
                          f"solape {solape:5.1%}")  # fmt: skip


if __name__ == "__main__":
    main()
