"""¿Se separa el quemado real junto al agua de la orilla falsa? Cuantiles de las bandas de lo marcado por la
cadena en la franja de 60 m del agua propia, por fecha: real (EMS) frente a no real (resto)."""
import json
import sys

import comun
import numpy as np
import reglas as R

res = {}
for fecha in sys.argv[1:]:
    c = comun.cargar(fecha, "png-lineal")
    q, et, b = comun.cadena(c.scene, c.fire, devolver_etapas=True)
    real, fp, wc = comun.verdad_cache(c)
    agua = R.agua_propia(b["B8A"], b["B12"], b["domain"], c.scale_m)
    zona = R.franja(agua, 60, c.scale_m) & q
    vis = (b["B02"] + b["B03"] + b["B04"]) / 3
    v = dict(B8A=b["B8A"], B12=b["B12"], suma=b["B8A"] + b["B12"], NBR=b["nbr"], B04=b["B04"], vis=vis,
             B12_B8A=b["B12"] / np.maximum(b["B8A"], 1e-3))
    res[fecha] = {}
    for nom, m in (("real", zona & real), ("no_real", zona & ~real)):
        res[fecha][nom] = {"ha": round(float(m.sum() * c.px_ha), 1)} | {
            k: [round(float(x), 3) for x in np.percentile(a[m], [10, 25, 50, 75, 90])] if m.any() else None
            for k, a in v.items()}
        print(fecha, nom, json.dumps(res[fecha][nom]))
    # cuánto de cada uno cae con suma < s
    for s in (0.2, 0.25, 0.3):
        print(f"   suma<{s}: real {float((zona & real & (v['suma'] < s)).sum() * c.px_ha):.1f} ha, "
              f"no real {float((zona & ~real & (v['suma'] < s)).sum() * c.px_ha):.1f} ha")
(comun.AQUI / "separar.json").write_text(json.dumps(res, indent=1))
