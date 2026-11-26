"""¿El agua propia inventa agua? Por fecha y entrada: ha de agua propia, cuánta cae lejos (> 100 m) del agua de
WorldCover, cuánta bajo el humo detectado y cuánta dentro del quemado de EMS. Con humo, el índice B03/B8A del
sondeo marcaba 4456 ha de agua falsa el 24 jul; aquí se mide también para comparar."""
import json
import sys

import comun
import numpy as np
import reglas as R
from scipy import ndimage as ndi

res = {}
for fecha in sys.argv[1].split(","):
    for entrada in sys.argv[2].split(","):
        c = comun.cargar(fecha, entrada)
        real, fp, wc = comun.verdad_cache(c)
        b = c.scene.bands
        agua = R.agua_propia(b["B8A"], b["B12"], c.scene.valid, c.scale_m)
        ndwi = (b["B03"] - b["B8A"]) / np.maximum(b["B03"] + b["B8A"], 1e-6)
        ndwi_agua = (ndwi > 0) & c.scene.valid
        lejos = ndi.distance_transform_edt(~wc) * c.scale_m > 100
        ha = lambda m: round(float(m.sum() * c.px_ha), 1)  # noqa: E731
        r = {"agua_propia_ha": ha(agua), "lejos_de_worldcover_ha": ha(agua & lejos),
             "bajo_humo_ha": ha(agua & c.smoke), "en_quemado_ems_ha": ha(agua & real),
             "en_quemado_ems_lejos_de_wc_ha": ha(agua & real & lejos),
             "worldcover_agua_ha": ha(wc), "ndwi_b03_lejos_de_wc_ha": ha(ndwi_agua & lejos)}
        res.setdefault(fecha, {})[entrada] = r
        print(fecha, entrada, r, flush=True)
f = comun.AQUI / "agua_humo.json"
old = json.loads(f.read_text()) if f.exists() else {}
for k, v in res.items():
    old.setdefault(k, {}).update(v)
f.write_text(json.dumps(old, indent=1))
