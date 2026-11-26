# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "rasterio>=1.4", "pyproj", "shapely>=2", "scipy"]
# ///
"""R33, clasificador: baja GSW (occurrence y max_extent, JRC v1.4) de cada sitio de entrenamiento, para las
etiquetas del vaso. Usa `fuentes_globales.descargar` de R32 (COG remotos por ventana, sin cuenta).

Uso, en el minipc, desde la raíz del repo:
  uv run research/prototipos/r33-vision-agua/clasificador/gsw.py
  → data/external/r33-vision/clasificador/fuentes/<sitio>/gsw_occurrence.tif y gsw_max_extent.tif
La caja: la ventana de generar.py (sequía, centrada en el punto) o el perímetro de EMS, con margen holgado.
"""
import importlib.util
import json
import math
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
REPO = AQUI.parents[3]
DESTINO = REPO / "data/external/r33-vision/clasificador/fuentes"


def _modulo(nombre, ruta):
    spec = importlib.util.spec_from_file_location(nombre, ruta)
    m = importlib.util.module_from_spec(spec)
    sys.modules[nombre] = m
    spec.loader.exec_module(m)
    return m


def main():
    from shapely.geometry import shape
    fg = _modulo("fuentes_globales", REPO / "research/prototipos/r32-agua-externa/fuentes-globales/fuentes_globales.py")
    hechos = set()
    for e in json.loads((AQUI / "sitios-entreno.json").read_text())["escenas"]:
        if e["sitio"] in hechos:
            continue
        hechos.add(e["sitio"])
        if e.get("referencia"):
            b = [shape(x["geometry"]).bounds for x in json.loads((REPO / e["referencia"]).read_text())["features"]
                 if x.get("geometry")]
            c = (min(x[0] for x in b) - 0.25, min(x[1] for x in b) - 0.2, max(x[2] for x in b) + 0.25,
                 max(x[3] for x in b) + 0.2)
        else:
            o, s, e_, n = e["caja_lonlat"]
            lon, lat = (o + e_) / 2, (s + n) / 2
            dx, dy = 16 / (111.32 * math.cos(math.radians(lat))), 11 / 110.57
            c = (lon - dx, lat - dy, lon + dx, lat + dy)
        for fuente in ("gsw_occurrence", "gsw_max_extent"):
            if (DESTINO / e["sitio"] / fg.archivo(fuente)).exists():
                continue
            print(e["sitio"], fuente, fg.descargar(fuente, c, DESTINO / e["sitio"]), flush=True)


if __name__ == "__main__":
    main()
