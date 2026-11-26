# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "rasterio>=1.4", "shapely>=2.0"]
# ///
"""El análisis que pinta la escena de la presentación: el del par oficial principal (Ávila-Madrid, 26 jul),
el mismo que abre la app de detrás, llevado a la cuadrícula de la escena (UTM 30N a 20 m: la de la descarga de
Sentinel-2 del 26 jul, 3864 × 2564 px). Así, al fundirse con la app, las capas son las mismas.

    uv run pitch/scripts/analisis.py

Lee frontend/public/results/avila-madrid-2026-07-26/analysis.json y escribe pitch/public/analisis-26jul.json:
cada capa con sus contornos por nivel en píxeles de la escena (desde los de lon/lat, simplificados a medio
píxel y recortados a la escena) y sus medidas, la línea del perímetro del incendio del área quemada, y la
dirección del humo con sus frentes en píxeles de la escena.
Las medidas son las del análisis, de toda la imagen oficial: las mismas cifras que la app.
"""
import json
from pathlib import Path

import numpy as np
from rasterio.warp import transform
from shapely import MultiPolygon, Polygon, box, make_valid
from shapely.geometry import mapping, shape

REPO = Path(__file__).resolve().parents[2]
ORIGEN = REPO / "frontend/public/results/avila-madrid-2026-07-26/analysis.json"
SALIDA = REPO / "pitch/public/analisis-26jul.json"

# La cuadrícula de la escena (GRID de pitch/src/scene/emsComparison.ts): la de
# data/external/sentinel2/sierra-oeste-2026/2026-07-26_S2A/swir.tif
CRS = "EPSG:32630"
OESTE, NORTE, PIXEL = 333_900.0, 4_496_200.0, 20.0
ANCHO, ALTO = 3864, 2564
MARGEN = 40  # px: lo que se deja fuera de la escena, para que el borde de una capa no se vea cortado
TOLERANCIA = 0.5  # px de la escena (10 m): la escena pinta sus capas a media resolución, a 40 m
DECIMALES = 2


def a_escena(lon, lat):
    """Puntos de lon/lat (WGS 84) a píxeles de la escena (x a la derecha, y hacia abajo)."""
    este, norte = transform("EPSG:4326", CRS, list(lon), list(lat))
    return (np.asarray(este) - OESTE) / PIXEL, (NORTE - np.asarray(norte)) / PIXEL


def geometria_a_escena(geometria):
    """Un Polygon o MultiPolygon de lon/lat (GeoJSON) en píxeles de la escena, simplificado y recortado."""
    def anillo(coords):
        arr = np.asarray(coords, dtype="float64")
        x, y = a_escena(arr[:, 0], arr[:, 1])
        return np.column_stack([x, y])

    poligonos = geometria["coordinates"] if geometria["type"] == "MultiPolygon" else [geometria["coordinates"]]
    partes = [Polygon(anillo(p[0]), [anillo(h) for h in p[1:]]) for p in poligonos if len(p[0]) >= 4]
    if not partes:
        return None
    escena = box(-MARGEN, -MARGEN, ANCHO + MARGEN, ALTO + MARGEN)
    g = make_valid(MultiPolygon(partes)).simplify(TOLERANCIA, preserve_topology=True).intersection(escena)
    g = MultiPolygon([p for p in getattr(g, "geoms", [g]) if isinstance(p, Polygon) and not p.is_empty])
    if g.is_empty:
        return None
    coords = mapping(g)["coordinates"]
    return [[[[round(x, DECIMALES), round(y, DECIMALES)] for x, y in r] for r in p] for p in coords]


def pixel_oficial_a_escena(afin, punto):
    """Un punto en píxeles de la imagen oficial a píxeles de la escena, por su georreferencia (afín a lon/lat)."""
    a, b, c, d, e, f = afin
    col, fila = punto
    x, y = a_escena([a * col + b * fila + c], [d * col + e * fila + f])
    return [round(float(x[0]), DECIMALES), round(float(y[0]), DECIMALES)]


def main():
    analisis = json.loads(ORIGEN.read_text())
    afin = analisis["georeference"]["transform"]
    capas = []
    for capa in analisis["layers"]:
        lonlat = (capa.get("contours") or {}).get("lonlat")
        features = []
        for feature in (lonlat or {}).get("features", []):
            coords = geometria_a_escena(feature["geometry"])
            if coords:
                features.append({"type": "Feature", "properties": {"level": feature["properties"]["level"]},
                                 "geometry": {"type": "MultiPolygon", "coordinates": coords}})
        nueva = {"kind": capa["kind"], "status": capa.get("status"),
                 "contours": {"pixel": {"type": "FeatureCollection", "features": features}} if lonlat else None,
                 "measures": capa.get("measures")}
        # la línea del perímetro del incendio, la que traza el Visor encima del área quemada
        perimetro = (capa.get("fire_perimeter") or {}).get("lonlat")
        coords = geometria_a_escena(perimetro) if perimetro else None
        if coords:
            fp = capa["fire_perimeter"]
            nueva["fire_perimeter"] = {"pixel": {"type": "MultiPolygon", "coordinates": coords},
                                       "length": fp.get("length"), "parts": fp.get("parts")}
            print(f"{capa['kind']}: perímetro del incendio, {sum(len(r) for p in coords for r in p)} puntos")
        capas.append(nueva)
        puntos = sum(len(r) for f in features for p in f["geometry"]["coordinates"] for r in p)
        print(f"{capa['kind']}: {len(features)} niveles, {puntos} puntos")

    humo = analisis.get("smoke_direction")
    if humo:
        humo = {**humo, "plumes": [{**p, "source_px": pixel_oficial_a_escena(afin, p["source_px"]),
                                    "smoke_px": pixel_oficial_a_escena(afin, p["smoke_px"])} for p in humo["plumes"]]}
        print("frentes del humo en la escena:", [p["source_px"] for p in humo["plumes"]])

    # el id del análisis: pitch/src/scene/analysisFile.test.ts lo compara con el del precalculado, para avisar si se
    # vuelve a precalcular y no se pasa este script
    salida = {"id": analisis["id"], "source": str(ORIGEN.relative_to(REPO)), "grid": {"width": ANCHO, "height": ALTO},
              "layers": capas, "smoke_direction": humo}
    SALIDA.write_text(json.dumps(salida, ensure_ascii=False, separators=(",", ":")))
    print(f"{SALIDA.relative_to(REPO)}: {SALIDA.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
