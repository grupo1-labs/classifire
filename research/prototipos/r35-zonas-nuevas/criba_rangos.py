"""¿En qué puesto deja cada orden la primera zona buena? Por fecha, por la criba con distintos tamaños y por
el índice común de d0 (`research/teledeteccion/apoyo-hectareas.md`, rama `apoyo/hectareas`): un solo índice
FLANN con los rasgos SWIR de todas las zonas, donde cada emparejamiento que pasa el test de Lowe vota por su
zona. Se prueba con los 3.000 rasgos de la criba de cada zona y con todos los de su `.npz`.

Una zona es buena si su caja contiene el centro real de la consulta (las zonas se solapan: varias pueden
serlo). Las zonas sin incendio no tienen zona buena: de ellas cuenta lo que da la mejor zona equivocada.

Uso: cd backend && uv run python ../research/prototipos/r35-zonas-nuevas/criba_rangos.py
Escribe `criba_rangos.csv` en este directorio.
"""

import csv
import json
import time

import cv2
import numpy as np

import buscar_zona
from buscar_zona import criba, ordenar_por_fecha, preparar_criba
from comun import BATERIA, DATOS, PROTOTIPO
from medir import cargar_consulta, zonas_biblioteca
from shapely.geometry import Point, box
from wildfire.registration.library import _load
from wildfire.registration.method import RATIO_TEST, prepare_query

AJUSTES = [(1500, 3000), (3000, 6000)]  # rasgos de la consulta y de cada zona


def indice(descriptores: list) -> tuple:
    """Un índice FLANN con los descriptores de todas las zonas (los parámetros de la app) y de quién es cada uno."""
    todos = np.vstack(descriptores).astype(np.float32)
    dueno = np.repeat(np.arange(len(descriptores)), [len(d) for d in descriptores])
    flann = cv2.FlannBasedMatcher({"algorithm": 1, "trees": 4}, {"checks": 64})
    flann.add([todos])
    flann.train()
    return flann, dueno


def votar(flann, dueno, nombres: list[str], descriptores) -> list[tuple[str, int]]:
    """Cada emparejamiento que pasa el test de Lowe de la app vota por la zona de su vecino más cercano."""
    pares = flann.knnMatch(descriptores, k=2)
    buenos = [p[0].trainIdx for p in pares if len(p) == 2 and p[0].distance < RATIO_TEST * p[1].distance]
    votos = np.bincount(dueno[buenos], minlength=len(nombres))
    return sorted(zip(nombres, votos.tolist()), key=lambda par: -par[1])


def main() -> None:
    zonas = zonas_biblioteca()
    cajas = {z["zona"]: box(*z["caja"]) for z in json.loads((DATOS / "candidatas.json").read_text())}
    escenas = {z.nombre: _load(z.nombre, z.archivo) for z in zonas}
    rasgos = {}
    for consulta_n, ref_n in AJUSTES:
        buscar_zona.CRIBA_RASGOS_REFERENCIA = ref_n
        rasgos[(consulta_n, ref_n)] = {
            imagen: preparar_criba([z.nombre for z in zonas], [escenas[z.nombre].image(imagen).gray for z in zonas])
            for imagen in ("swir", "true_color")
        }
    indices = {}
    for nombre, descriptores in (
        ("indice_3000", list(rasgos[(1500, 3000)]["swir"].descriptores)),
        ("indice_todo", [escenas[z.nombre].swir.features.descriptors for z in zonas]),
    ):
        inicio = time.perf_counter()
        indices[nombre] = indice(descriptores)
        print(nombre, f"{sum(len(d) for d in descriptores)} rasgos, construido en {time.perf_counter() - inicio:.1f} s", flush=True)
    manifiesto = json.loads((PROTOTIPO / "bateria.json").read_text(encoding="utf-8"))
    filas = []
    for c in manifiesto["consultas"]:
        if not (BATERIA / c["id"] / "verdad.json").exists():
            continue
        tc, swir, verdad, fecha = cargar_consulta(BATERIA / c["id"])
        centro = Point(*verdad["centro_lonlat"])
        buena = lambda nombre: cajas[nombre].contains(centro)  # noqa: E731
        fila = {"id": c["id"], "tipo": c["tipo"], "nubes_scl": verdad["nubes_scl"],
                "zonas_buenas": sum(buena(z.nombre) for z in zonas),
                "rango_fecha": next((i + 1 for i, z in enumerate(ordenar_por_fecha(zonas, fecha)) if buena(z.nombre)), None)}  # fmt: skip
        for (consulta_n, ref_n), por_imagen in rasgos.items():
            buscar_zona.CRIBA_RASGOS_CONSULTA = consulta_n
            for imagen, datos in por_imagen.items():
                inicio = time.perf_counter()
                orden = criba(swir if imagen == "swir" else tc, datos)
                fila[f"seg_{imagen}_{consulta_n}"] = round(time.perf_counter() - inicio, 2)
                fila[f"rango_{imagen}_{consulta_n}"] = next((i + 1 for i, (n, _) in enumerate(orden) if buena(n)), None)
                fila[f"inliers_{imagen}_{consulta_n}"] = next((k for n, k in orden if buena(n)), 0)
                fila[f"mejor_mala_{imagen}_{consulta_n}"] = max((k for n, k in orden if not buena(n)), default=0)
        consulta = prepare_query(swir).features.descriptors  # la del registro: no cuesta un SIFT más
        for nombre, (flann, dueno) in indices.items():
            inicio = time.perf_counter()
            orden = votar(flann, dueno, [z.nombre for z in zonas], consulta)
            fila[f"seg_{nombre}"] = round(time.perf_counter() - inicio, 2)
            fila[f"rango_{nombre}"] = next((i + 1 for i, (n, _) in enumerate(orden) if buena(n)), None)
            fila[f"votos_{nombre}"] = next((k for n, k in orden if buena(n)), 0)
            fila[f"mejor_mala_{nombre}"] = max((k for n, k in orden if not buena(n)), default=0)
        filas.append(fila)
        print(fila, flush=True)
    with (PROTOTIPO / "criba_rangos.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0]))
        w.writeheader()
        w.writerows(filas)


if __name__ == "__main__":
    main()
