"""¿Separa el afinado los emparejamientos buenos de los malos? Para cada intento de `nula.csv` con ≥ 8 inliers
en la pasada gruesa, se repite el grueso y se afina siempre (hoy solo se afina un grueso aceptado), y se
apunta qué da: inliers, si se acepta y la escala que implica.

Uso: cd backend && uv run python ../research/prototipos/r35-zonas-nuevas/verificar_afinado.py
Escribe `afinado.csv` en este directorio.
"""

import csv

import cv2
import numpy as np
from wildfire.registration.library import _load
from wildfire.registration.method import coarse, plausible, prepare_query

from comun import BATERIA, PROTOTIPO
from medir import cargar_consulta, zonas_biblioteca

REFERENCIA_M = 60.0


def refinar_siempre(query, reference, initial):
    """`method.refine` tal cual, pero devuelve el afinado aunque no se acepte (o None si no hay afín)."""
    from wildfire.registration.method import (
        _TO_INDEX, FINE_THRESHOLD_PX, QUERY_FEATURES, Match, _apply, _estimate, _match, _scale, extract, reduce,
    )

    small_to_ref = initial.to_reference @ _scale(query.factors)
    s = float(np.sqrt(abs(np.linalg.det(small_to_ref[:2, :2]))))
    ref_small, ref_factors = (
        reduce(reference, max(reference.shape) / s) if s > 1.5 else (reference, np.array([1.0, 1.0]))
    )
    m = _TO_INDEX @ np.linalg.inv(_scale(ref_factors)) @ small_to_ref @ np.linalg.inv(_TO_INDEX)
    size = (query.gray.shape[1], query.gray.shape[0])
    warped = cv2.warpPerspective(ref_small, m, size, flags=cv2.WARP_INVERSE_MAP | cv2.INTER_LINEAR)
    valid = cv2.warpPerspective(np.full_like(ref_small, 255), m, size, flags=cv2.WARP_INVERSE_MAP | cv2.INTER_NEAREST)
    image_pts, warped_pts = _match(query.features, extract(np.asarray(warped, np.uint8), QUERY_FEATURES))
    index = np.clip(warped_pts.astype(int), 0, [size[0] - 1, size[1] - 1])
    inside = valid[index[:, 1], index[:, 0]] > 0
    image_pts, warped_pts = image_pts[inside], warped_pts[inside]
    correction, inliers = _estimate(image_pts, warped_pts, FINE_THRESHOLD_PX)
    if correction is None:
        return None
    return Match(
        small_to_ref @ correction @ np.linalg.inv(_scale(query.factors)), int(inliers.sum()),
        image_pts[inliers] * query.factors, _apply(small_to_ref, warped_pts[inliers]),
    )


def escala(matriz) -> float:
    a = matriz[:2, :2]
    return float((np.linalg.norm(a[:, 0]) + np.linalg.norm(a[:, 1])) / 2 * REFERENCIA_M)


def main() -> None:
    cv2.setRNGSeed(0)
    filas = [f for f in csv.DictReader((PROTOTIPO / "nula.csv").open(encoding="utf-8")) if int(f["inliers"]) >= 8]
    zonas = {z.nombre: z for z in zonas_biblioteca()}
    escenas: dict = {}
    consultas: dict = {}
    salida = []
    for f in filas:
        if f["id"] not in consultas:
            tc, swir, _, _ = cargar_consulta(BATERIA / f["id"])
            consultas[f["id"]] = {"swir": prepare_query(swir), "true_color": prepare_query(tc)}
        if f["zona"] not in escenas:
            escenas[f["zona"]] = _load(f["zona"], zonas[f["zona"]].archivo)
        q = consultas[f["id"]][f["imagen"]]
        referencia = escenas[f["zona"]].image(f["imagen"])
        grueso = coarse(q, referencia.features)
        fila = {**f, "grueso": grueso.inliers, "grueso_aceptado": grueso.accepted, "fino": "", "fino_aceptado": "",
                "fino_plausible": "", "fino_escala_m": ""}  # fmt: skip
        if grueso.to_reference is not None:
            try:
                fino = refinar_siempre(q, referencia.gray, grueso)
                if fino is None:
                    fila["fino"] = 0
                else:
                    fila.update({
                        "fino": fino.inliers, "fino_aceptado": fino.accepted,
                        "fino_plausible": plausible(fino.to_reference),
                        "fino_escala_m": round(escala(fino.to_reference), 2),
                    })  # fmt: skip
            except (cv2.error, ValueError, np.linalg.LinAlgError) as e:
                fila["fino"] = f"error: {e.__class__.__name__}"
        salida.append(fila)
        print(f["id"], f["imagen"], f["zona"], f["solape"], grueso.inliers, fila["fino"], fila["fino_aceptado"], flush=True)
    with (PROTOTIPO / "afinado.csv").open("w", newline="", encoding="utf-8") as out:
        w = csv.DictWriter(out, fieldnames=list(salida[0]))
        w.writeheader()
        w.writerows(salida)


if __name__ == "__main__":
    main()
