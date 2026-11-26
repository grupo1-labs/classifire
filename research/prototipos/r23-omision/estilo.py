"""El borde del 26 jul por proveedor: AOI02 (e-GEOS, suavizado) frente a AOI03 (escalones de 10 m), con la misma
imagen y la misma máscara de F1. Lo que sobra y lo que falta en la franja de 40 m, y el IoU de cada uno.

uv run --project backend python -W ignore research/prototipos/r23-omision/estilo.py
"""

import json
import sys
from pathlib import Path

from scipy import ndimage as ndi

sys.path.insert(0, str(Path(__file__).parent))
import comun

res = {}
c = comun.caso("26jul", "png-lineal")
for producto in ("AOI02_DEL_M2", "AOI03_DEL_M2"):
    t = comun.r09_ref.ems_ground_truth(comun.carpeta("26jul", "png-lineal"), [producto], c.dominio)
    dom, ref, q = t["domain"], t["burned"], c.quemado
    franja = (ndi.distance_transform_edt(ref) * 20 <= 40) & ref | (ndi.distance_transform_edt(~ref) * 20 <= 40) & ~ref
    tp, fp, fn = (q & ref & dom).sum(), (q & ~ref & dom).sum(), (~q & ref & dom).sum()
    res[producto] = {"ref_ha": round(float(ref.sum() * c.ha), 1), "iou": round(float(tp / (tp + fp + fn)), 4),
                     "fp_ha": round(float(fp * c.ha), 1), "fn_ha": round(float(fn * c.ha), 1),
                     "fp_franja_ha": round(float((q & ~ref & dom & franja).sum() * c.ha), 1),
                     "fn_franja_ha": round(float((~q & ref & dom & franja).sum() * c.ha), 1),
                     "perimetro_km": round(float((ref & ~ndi.binary_erosion(ref)).sum() * 20 / 1000), 1)}
    print(producto, res[producto], flush=True)
(Path(__file__).parent / "estilo.json").write_text(json.dumps(res, indent=1))
