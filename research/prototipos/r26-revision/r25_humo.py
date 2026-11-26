"""R26 sobre R25: `trozos_claros` decide un trozo casi todo bajo el humo por sus pocos píxeles libres.

El 26 jul (pasada S2A, `png-lineal` sin escala) quita un trozo de 170 ha que está entero dentro del quemado de EMS
del día. Su mediana de brillo sale de los píxeles sin humo, que son unos pocos del borde. Guarda, por trozo quitado
que toca EMS, sus píxeles, los libres de humo, el brillo y el NBR medianos y el quemado de EMS perdido.

Uso: cd backend && uv run python ../research/prototipos/r26-revision/r25_humo.py [fecha formato]
"""

import json
import sys

import comun
import numpy as np
import r25_regla_trozos_claros as r25
from scipy import ndimage as ndi

fecha, formato = sys.argv[1:3] if len(sys.argv) > 2 else ("26jul", "png-sin-escala")
c = comun.cargar(fecha, formato)
d = c.dets["burned_area"]
base, smoke = d.mask, c.dets["smoke"].mask
_, _, t = comun.verdad(c)
ref = t["burned"] & t["domain"]
q = base & ~r25.trozos_claros(c.scene, c.dets)
b = c.scene.bands
brillo = (b["B02"] + b["B03"] + b["B04"]) / 3
s = b["B8A"] + b["B12"]
nbr = np.divide(b["B8A"] - b["B12"], s, out=np.zeros_like(s), where=s > 0)
lab, _ = ndi.label(base, np.ones((3, 3), bool))
trozos = []
for k in np.unique(lab[q & ref]):
    tr = lab == k
    libre = tr & ~smoke
    trozos.append(
        {
            "px": int(tr.sum()),
            "ha": round(float(tr.sum()) * c.px_ha, 1),
            "libres_de_humo_px": int(libre.sum()),
            "ems_dia_ha": round(float((tr & ref).sum()) * c.px_ha, 1),
            "brillo_mediano_libre": round(float(np.median(brillo[libre])), 3),
            "nbr_mediano_libre": round(float(np.median(nbr[libre])), 3),
        }
    )
trozos.sort(key=lambda x: -x["ems_dia_ha"])
res = {
    "fecha": fecha,
    "formato": formato,
    "ems_dia_perdido_pct_detectado": round(100 * float((q & ref).sum()) / max(int((base & ref).sum()), 1), 3),
    "trozos": trozos,
}
print(json.dumps(res, ensure_ascii=False))
(comun.SALIDA / f"r25_humo-{fecha}-{formato}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
