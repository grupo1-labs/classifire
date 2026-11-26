"""R32, verificación: GSW max_extent y OSM de la huella entera de un caso de batería, en MI carpeta (no en fuentes/,
para no cambiar la carpeta que eligen con sitio=None las medidas de otros agentes). Minipc, desde backend/:
  uv run python ../research/prototipos/r32-agua-externa/verificacion-avance/bajar_huella.py <bateria> <id> <esc> <nombre>"""
import sys
from pathlib import Path

import numpy as np
from rasterio.transform import Affine

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent / "fuentes-globales"))
import fuentes_globales as fg  # noqa: E402

bateria, cid, esc, nombre = sys.argv[1:5]
REPO = AQUI.parents[3]
z = np.load(REPO / "data/external/r32-agua/cache" / bateria / f"{cid.replace('/', '__').replace(':', '_')}@{esc}.npz")
T, crs, forma = Affine(*z["T"].tolist()), str(z["crs"]), tuple(int(x) for x in z["forma"])
o, s, e, n = fg._caja_de(crs, T, forma)
fg.DESTINO = REPO / "data/external/r32-agua/verificacion-avance/fuentes"  # solo en este proceso
print(fg.descargar_sitio(nombre, (o - 0.02, s - 0.02, e + 0.02, n + 0.02), fuentes=tuple(sys.argv[5:] or ("gsw_max_extent", "osm"))))
print("caja", (o, s, e, n), "->", fg.DESTINO / nombre)
