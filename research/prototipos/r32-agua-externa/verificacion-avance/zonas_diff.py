"""R32, verificación: dónde no coinciden GSW max_extent y OSM en un par oficial (un embalse que una tiene y la otra
no) y cuánto quemado de referencia cae en cada parte. Desde backend/:
  uv run python ../research/prototipos/r32-agua-externa/verificacion-avance/zonas_diff.py <par>"""
import json
import sys
from pathlib import Path

import numpy as np
from rasterio.transform import Affine
from scipy import ndimage as ndi

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import verificar as V  # noqa: E402

par = sys.argv[1]
reg = json.loads((AQUI.parent / "examen" / par / "registro.json").read_text())
T, crs, forma = Affine(*reg["transform"]), reg["crs"], tuple(reg["forma"])
fu = V.EXT / f"r32-agua/examen/avance-r32/fuentes/{par}"
capas = V.EXT / f"r32-agua/examen/avance-r32/{par}/capas.npz"
capas = capas if capas.exists() else V.EXT / f"r32-agua/examen/{par}/capas.npz"
real = np.load(capas)["real"]
g = V.zona_gsw(fu / "gsw_max_extent.tif", T, crs, forma)[0]
o = V.zona_osm(fu / "osm.geojson", T, crs, forma)
ha = reg["px_m"] ** 2 / 1e4
out = dict(par=par)
for nombre, m in (("ambas", g & o), ("solo_gsw", g & ~o), ("solo_osm", o & ~g)):
    lab, n = ndi.label(m, np.ones((3, 3), bool))
    tam = np.bincount(lab.ravel())[1:] * ha if n else np.array([0.0])
    out[nombre] = dict(ha=round(float(m.sum() * ha), 1), manchas=int(n), mayor_ha=round(float(tam.max()), 1),
                       manchas_mayores_5ha=int((tam >= 5).sum()), real_ha=round(float((m & real).sum() * ha), 2))
print(json.dumps(out))
(AQUI / "resultados" / f"zonas-diff-{par}.json").write_text(json.dumps(out, indent=1))
