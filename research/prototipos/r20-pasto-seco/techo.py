"""R20: el techo de una decisión por trozo. Reparte el error lejos de todo (`fp` de tabla.py) según dónde
está: en trozos donde es mayoría (lo único que una decisión por trozo puede quitar sin llevarse quemado), en
trozos de quemado de referencia, o mezclado; y cuánto lo añade el cierre de 40 m. Con tres segmentaciones:
la máscara final, la máscara antes del cierre y los trozos de solo «posible».

Uso, desde backend/: uv run python ../research/prototipos/r20-pasto-seco/techo.py
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
import rasgos
import tabla
from tests.acceptance import r09_ref
from wildfire.inputs import InputFile, load


def techo(escena, formato="png-lineal"):
    folder = tabla.CASOS / escena / formato
    ext = "jpg" if formato.endswith("jpg") else "png"
    scale = tabla.FORMATOS[formato]
    scene = load([InputFile(p.name, p.read_bytes()) for p in (folder / f"true_color.{ext}", folder / f"swir.{ext}")],
                 scale)
    ba = tabla.detect(scene)["burned_area"]
    T, crs, shape = r09_ref.case_grid(folder)
    q, fp, _ = tabla.etiquetas(escena, folder, scene, T, crs, shape)
    px_ha = scale**2 / 1e4
    gap = ba.reason_masks["gap_filled"]
    out = {"fp_ha": float((fp & ba.mask).sum() * px_ha), "fp_del_cierre_ha": float((fp & gap).sum() * px_ha),
           "fp_posible_ha": float((fp & ba.mask & (ba.level == 2)).sum() * px_ha)}
    for name, mk in (("final", ba.mask), ("sin_cierre", ba.mask & ~gap), ("solo_posible", ba.mask & (ba.level == 2))):
        lab, n = rasgos.label(mk)
        c = lambda m: np.bincount(lab[m & (lab > 0)], minlength=n + 1)[1:]
        N, F, Q = c(mk), c(fp), c(q)
        fm, qm = F >= 0.5 * N, Q >= 0.5 * N
        out[name] = {"trozos": int(n), "fp_ha": float(F.sum() * px_ha),
                     "fp_en_trozos_de_error_ha": float(F[fm].sum() * px_ha),
                     "quemado_en_trozos_de_error_ha": float(Q[fm].sum() * px_ha),
                     "fp_en_trozos_de_quemado_ha": float(F[qm].sum() * px_ha),
                     "fp_mezclado_ha": float(F[~fm & ~qm].sum() * px_ha)}
    print(escena, formato, json.dumps(out), flush=True)
    return out


if __name__ == "__main__":
    r = {f"{e}/{f}": techo(e, f) for e in ("so-0716", "so-0724", "so-0726") for f in ("png-lineal", "cb-por-defecto-60m")}
    (Path(__file__).resolve().parent / "techo.json").write_text(json.dumps(r, indent=1))
