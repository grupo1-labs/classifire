"""R28: ¿separa el entorno las semillas brillantes de las llamas de las de un suelo que llega a ρ12 = 0,4?

Con la reflectancia medida recortada a 0,4 (lo que ve el render lineal), toma los trozos (8-conexos) de la
semilla brillante (ρ12 ≥ 0,4 y ρ8A ≤ 0,20) y, por trozo, el B12 del anillo de 1 a 3 px a su alrededor
(mediana y percentil 25). Etiqueta cada trozo:
- llama: a 40 m o menos de una llama de EMS (día del incendio de R16 y Sierra Oeste);
- falso: en los controles de R16 y Sierra Oeste lejos de EMS, y en las trampas de R22;
- el resto, sin etiqueta.

Uso, desde backend/:  uv run python ../research/prototipos/r28-fuego/contraste.py
"""

import json
import sys
from pathlib import Path

import numpy as np
from pyproj import Transformer
from scipy import ndimage as ndi

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
from firma import llamas  # noqa: E402
from incendios import INCENDIOS, escena  # noqa: E402
from separa import REPO, ems_quemado, leer, lejos_de  # noqa: E402

OCHO = np.ones((3, 3), bool)


def anillos(b, valido):
    b12 = np.minimum(b["B12"], 0.4)
    s = valido & (b["B12"] >= 0.4) & (b["B8A"] <= 0.20)
    lab, n = ndi.label(s, OCHO)
    out = []
    for i, sl in enumerate(ndi.find_objects(lab), 1):
        sl2 = tuple(slice(max(x.start - 4, 0), x.stop + 4) for x in sl)
        t = lab[sl2] == i
        ring = ndi.binary_dilation(t, OCHO, 3) & ~ndi.binary_dilation(t, OCHO, 0 if False else 1) & valido[sl2]
        v = b12[sl2][ring]
        if not v.size:
            continue
        rr, cc = np.nonzero(t)
        out.append(dict(px=int(t.sum()), r=int(rr.mean()) + sl2[0].start, c=int(cc.mean()) + sl2[1].start,
                        mediana=float(np.median(v)), p25=float(np.percentile(v, 25)),
                        frac_alto=float(np.mean(v >= 0.35)), b8a_anillo=float(np.median(b["B8A"][sl2][ring]))))
    return out, lab


def main():
    res = []
    for f in INCENDIOS:
        for dia in ("evento", "control"):
            b, T, crs, valido = leer(escena(f, dia) / "bandas.tif")
            tr, lab = anillos(b, valido)
            lejos = lejos_de(ems_quemado(f, T, crs, valido.shape), T)
            cerca_llama = np.zeros(valido.shape, bool)
            if dia == "evento":
                to = Transformer.from_crs("OGC:CRS84", crs, always_xy=True)
                for lon, lat in llamas(f):
                    c, r = ~T * to.transform(lon, lat)
                    if 0 <= r < valido.shape[0] and 0 <= c < valido.shape[1]:
                        cerca_llama[int(r), int(c)] = True
                cerca_llama = ndi.binary_dilation(cerca_llama, np.ones((5, 5), bool))
            for i, t in enumerate(tr, 1):
                m = lab == i
                if (m & cerca_llama).any():
                    t["clase"] = "llama"
                elif dia == "control" and lejos[t["r"], t["c"]]:
                    t["clase"] = "falso"
                else:
                    t["clase"] = "otro"
                t["sitio"], t["dia"] = f["id"], dia
            res += tr
            print(f["id"], dia, len(tr), flush=True)
    for conjunto in ("casos", "casos-julio"):
        for c in sorted((REPO / "data/external/r22-trampas" / conjunto).glob("*/bandas/bandas.tif")):
            b, T, crs, valido = leer(c)
            tr, _ = anillos(b, valido)
            for t in tr:
                t.update(clase="falso", sitio=c.parents[1].name, dia=conjunto)
            res += tr
    (REPO / "data/external/r28-fuego/contraste.json").write_text(json.dumps(res))
    for clase in ("llama", "falso", "otro"):
        xs = [t for t in res if t["clase"] == clase]
        for k in ("mediana", "p25", "frac_alto", "px"):
            v = np.array([t[k] for t in xs])
            print(clase, len(xs), k, np.round(np.percentile(v, [5, 25, 50, 75, 95]), 3) if len(v) else "-")


if __name__ == "__main__":
    main()
