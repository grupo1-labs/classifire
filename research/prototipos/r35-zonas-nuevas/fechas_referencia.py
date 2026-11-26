"""La pasada de referencia de cada zona candidata: la última de antes de su primer incendio que cubre toda
la caja con pocas nubes.

Regla: entre 60 y 2 días antes del primer incendio de la zona, la pasada (día y satélite) más reciente con
cobertura ≥ 99 % y nubes ≤ 5 %; si no hay, ≤ 15 %; si tampoco, la de más cobertura y menos nubes.

Uso: cd backend && uv run --with pystac-client python ../research/prototipos/r35-zonas-nuevas/fechas_referencia.py
Escribe `data/external/r35/referencias.json`.
"""

import json
from concurrent.futures import ThreadPoolExecutor

from comun import DATOS, buscar, mas_dias, pasadas, zonas


def elegir(zona: dict) -> dict:
    desde, hasta = mas_dias(zona["primera_fecha"], -60), mas_dias(zona["primera_fecha"], -2)
    candidatas = pasadas(buscar(zona["caja"], desde, hasta), zona["caja"])
    eleccion = None
    for tope in (5, 15):
        validas = [p for p in candidatas if p["cobertura"] >= 0.99 and p["nubes"] <= tope]
        if validas:
            eleccion = max(validas, key=lambda p: p["fecha"])
            break
    if eleccion is None and candidatas:
        eleccion = max(candidatas, key=lambda p: (round(p["cobertura"], 2), -p["nubes"]))
    return {"zona": zona["zona"], "caja": zona["caja"], "primera_fecha": zona["primera_fecha"],
            "referencia": eleccion, "pasadas_vistas": len(candidatas)}  # fmt: skip


def main() -> None:
    with ThreadPoolExecutor(8) as pool:
        elegidas = list(pool.map(elegir, zonas()))
    (DATOS / "referencias.json").write_text(json.dumps(elegidas, ensure_ascii=False, indent=1), encoding="utf-8")
    for e in elegidas:
        r = e["referencia"]
        print(e["zona"], e["primera_fecha"], "->", r and (r["fecha"], r["satelite"], r["cobertura"], r["nubes"]))


if __name__ == "__main__":
    main()
