"""R29: lo que R26 encontró después de fijar las variantes. El 23 jul (EMS de la misma imagen, que nadie usó) y
renders con otra ganancia (2,0 y 3,0 en vez de 2,5), con `evaluar.py`. Uso, desde backend/ en el minipc:
`uv run python ../research/prototipos/r29-revision-reglas/otros_casos.py <salida.jsonl>`."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402
from scipy import ndimage as ndi  # noqa: E402

import evaluar as E  # noqa: E402

EXT = E.REPO / "data/external"
CASOS = [(f"23jul {f}", EXT / "r23-casos/sierra-oeste-2026-07-23" / f, ["AOI01_DEL_M0", "AOI02_DEL_M0"])
         for f in ("png-lineal", "cb-por-defecto", "cb-por-defecto-jpg", "cb-por-defecto-60m")]
CASOS += [(f"24jul {g}", EXT / "r26-revision/casos/sierra-oeste-2026-07-24" / g, ["AOI03_DEL_M0"])
          for g in ("png-ganancia-2.0", "png-ganancia-3.0")]
CASOS += [(f"16jul {g}", EXT / "r26-revision/casos/sierra-oeste-2026-07-16" / g, None)
          for g in ("png-ganancia-2.0", "png-ganancia-3.0")]

with Path(sys.argv[1]).open("w") as fh:
    for nombre, carpeta, productos in CASOS:
        for escala in ((60.0 if "60m" in nombre else 20.0), None):
            scene, dets = E.escena_de(carpeta, escala)
            var = E.variantes(scene, dets)
            pxha = abs(E.r09_ref.case_grid(carpeta)[0].determinant) / 1e4
            if productos:
                t = E.r09_ref.ems_ground_truth(carpeta, productos, scene.valid)
                lejos = ndi.distance_transform_edt(~t["burned"]) > 2
                res = E.medir(var, pxha, real=t["burned"], sobra=t["domain"] & ~t["burned"] & lejos)
            else:  # el control: El Barraco son las manchas que tocan su fuego
                lab, _ = ndi.label(var["f1"], np.ones((3, 3)))
                ids = np.unique(lab[ndi.binary_dilation(dets["active_fire"].mask, iterations=3) & var["f1"]])
                res = E.medir(var, pxha, real=np.isin(lab, ids[ids > 0]))
            fila = dict(caso=nombre, escala=escala or "sin", variantes=res)
            fh.write(json.dumps(fila, ensure_ascii=False) + "\n")
            fh.flush()
            print(nombre, escala or "sin", {k: round(v.get("perdida_pct", 0), 2) for k, v in res.items()}, flush=True)
