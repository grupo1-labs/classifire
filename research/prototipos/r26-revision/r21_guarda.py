"""R26 sobre R21: la «guarda» de `cicatrices_anteriores` es el perímetro FINAL de EFFIS del incendio de este año.

R21 elige los perímetros de 2026 por su FIREDATE (inicio) ≤ fecha de la imagen, pero su geometría es la que EFFIS
tenía en octubre, con el incendio ya apagado. Aquí se mide, en la malla de cada fecha con verdad de la misma
adquisición, cuánto de esa guarda estaba quemado ese día según EMS y cuánto ardió después.

Uso: cd backend && uv run python ../research/prototipos/r26-revision/r21_guarda.py
"""

import json
import sys
from datetime import UTC, datetime

import comun
import numpy as np
import shapely
from pyproj import Transformer
from rasterio.features import rasterize

EFFIS = comun.EXT / "r21-datos-externos/sierra-oeste/effis_ba.geojson"
HORA_S2 = 11  # UTC, aprox.


def _poligonos():
    return [
        f
        for n in ("effis_ba.geojson", "gwis_nrt_ba.geojson")
        for f in json.loads((EFFIS.parent / n).read_text())["features"]
    ]


def guarda(c, fecha):
    fwd = Transformer.from_crs("OGC:CRS84", c.crs, always_xy=True)
    gs = []
    for f in _poligonos():  # como `poligonos_effis` de R21: EFFIS y GWIS tiempo casi real
        p = f["properties"]
        ini = datetime.fromisoformat(p.get("FIREDATE") or p["initialdate"]).replace(tzinfo=UTC)
        if ini.year == fecha.year and ini <= fecha:
            g = shapely.geometry.shape(f["geometry"])
            gs.append(
                (
                    shapely.transform(g, lambda xy: np.column_stack(fwd.transform(xy[:, 0], xy[:, 1]))),
                    p.get("COMMUNE", "GWIS"),
                    p.get("AREA_HA") or p.get("area"),
                    p.get("FINALDATE") or p.get("finaldate"),
                )
            )
    m = rasterize([g for g, *_ in gs], c.shape, transform=c.T, dtype="uint8").astype(bool) if gs else None
    return m, [(n, a, fin) for _, n, a, fin in gs]


if __name__ == "__main__" and "--regla" not in sys.argv:
    out = {}
    for fecha, dia in (("23jul", 23), ("24jul", 24), ("26jul", 26)):
        c = comun.cargar(fecha, "png-lineal")
        real, lejos, t = comun.verdad(c)
        m, lista = guarda(c, datetime(2026, 7, dia, HORA_S2, tzinfo=UTC))
        dom = t["domain"]
        ha = lambda x, c=c: round(float(x.sum()) * c.px_ha, 1)  # noqa: E731
        fila = {
            "perimetros": lista,
            "guarda_ha_en_imagen": ha(m),
            "guarda_en_dominio_ha": ha(m & dom),
            "quemado_ems_mismo_dia_en_guarda_ha": ha(m & dom & t["burned"]),
            "guarda_sin_quemar_ese_dia_ha": ha(m & dom & ~t["burned"]),
            "guarda_quemada_despues_ha": ha(m & dom & ~t["burned"] & real),
            "ems_mismo_dia_fuera_de_guarda_ha": ha(dom & t["burned"] & ~m),
        }
        out[fecha] = fila
        print(fecha, json.dumps(fila, ensure_ascii=False), flush=True)
    (comun.SALIDA / "r21_guarda.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))


def cicatrices_previas(c, anio):
    """Como `anio_effis > 0 & < anio` de R21: los perímetros de EFFIS de años anteriores."""
    fwd = Transformer.from_crs("OGC:CRS84", c.crs, always_xy=True)
    gs = [
        shapely.transform(
            shapely.geometry.shape(f["geometry"]),
            lambda xy: np.column_stack(fwd.transform(xy[:, 0], xy[:, 1])),
        )
        for f in _poligonos()
        if datetime.fromisoformat(f["properties"].get("FIREDATE") or f["properties"]["initialdate"]).year < anio
    ]
    return rasterize(gs, c.shape, transform=c.T, dtype="uint8").astype(bool)


def regla_r21(fecha, dia):
    """`cicatrices_anteriores` de R21 (copia en ajenas/) con su guarda, en la malla del caso: lo que quita del quemado
    de EMS del mismo día."""
    import r21_reglas

    c = comun.cargar(fecha, "png-lineal")
    _, _, t = comun.verdad(c)
    m, _ = guarda(c, datetime(2026, 7, dia, HORA_S2, tzinfo=UTC))
    vieja = cicatrices_previas(c, 2026)
    anio_effis = np.where(vieja, 2025, 0)
    base = c.dets["burned_area"].mask
    _, quita = r21_reglas.cicatrices_anteriores(base, anio_effis, m, 2026)
    ref = t["burned"] & t["domain"]
    ha = lambda x: round(float(x.sum()) * c.px_ha, 1)  # noqa: E731
    return {
        "quitado_ha": ha(quita),
        "ems_dia_perdido_ha": ha(quita & ref),
        "ems_dia_perdido_pct_detectado": round(100 * float((quita & ref).sum()) / max(int((base & ref).sum()), 1), 2),
        "ems_dia_en_cicatriz_vieja_ha": ha(ref & vieja),
    }


if __name__ == "__main__" and "--regla" in sys.argv:
    res = {f: regla_r21(f, d) for f, d in (("23jul", 23), ("24jul", 24), ("26jul", 26))}
    print(json.dumps(res, ensure_ascii=False))
    (comun.SALIDA / "r21_regla.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
