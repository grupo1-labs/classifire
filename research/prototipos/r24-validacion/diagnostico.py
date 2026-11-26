"""R24: qué es el quemado de EMS que pierde una regla en los incendios de R16 donde no cumple. Para lo perdido
(quitado ∩ quemado de EMS) da su dNBR frente al control (capas de R16, `auxiliares.py`, escena de 20 m), su
WorldCover y su B8A/B12; y lo mismo para el quemado de EMS que la cadena sí conserva, como comparación.
Un dNBR ≥ 0,27 es quemado de severidad moderada o más (Key y Benson); < 0,1, sin cambio.

    cd backend && uv run python ../research/prototipos/r24-validacion/diagnostico.py incendio:caso:escala:variante …
Escribe research/prototipos/r24-validacion/diagnostico.json.
"""

import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import banco  # noqa: E402
import medir  # noqa: E402

from wildfire.inputs import InputFile, load  # noqa: E402

WC = {
    10: "arbolado",
    20: "matorral",
    30: "pasto",
    40: "cultivo",
    50: "urbano",
    60: "suelo desnudo",
    80: "agua",
}


def aux_en(f, T, shape):
    import rasterio

    I = medir._r16()
    aux = dict(np.load(I.DATOS / "aux" / f"{f['id']}.npz"))
    with rasterio.open(I.escena(f, "evento") / "bandas.tif") as s:
        Ts, H, W = s.transform, s.height, s.width
    rr, cc = np.mgrid[0 : shape[0], 0 : shape[1]]
    x, y = T * (cc + 0.5, rr + 0.5)
    c, r = ~Ts * (x, y)
    r, c = np.clip(r.astype(int), 0, H - 1), np.clip(c.astype(int), 0, W - 1)
    return {k: v[r, c] for k, v in aux.items()}


def describir(m, aux, bands, px_ha):
    if not m.any():
        return dict(ha=0)
    d = aux["nbr_ct"][m].astype(np.float32) - aux["nbr_ev"][m].astype(np.float32)
    wc = Counter(WC.get(int(v), str(v)) for v in aux["wc"][m].tolist())
    n = int(m.sum())
    return dict(
        ha=round(n * px_ha, 1),
        dnbr_mediana=round(float(np.median(d)), 3),
        dnbr_ge_027=round(float(np.mean(d >= 0.27)), 3),
        dnbr_lt_01=round(float(np.mean(d < 0.1)), 3),
        b8a=round(float(np.median(bands["B8A"][m])), 3),
        b12=round(float(np.median(bands["B12"][m])), 3),
        worldcover={k: round(v / n, 2) for k, v in wc.most_common(3)},
    )


def main():
    out = {}
    for arg in sys.argv[1:]:
        fid, caso, escala, variante = arg.split(":")
        escala = None if escala == "None" else float(escala)
        k = next(x for x in medir.casos_r16([fid], [caso]) if x["dia"] == "evento" and x["escala"] == escala)
        carpeta = Path(k["carpeta"])
        scene = load([InputFile(p.name, p.read_bytes()) for p in medir.archivos_de(carpeta)], escala)
        c, _ = banco.analizar(scene)
        r = medir.ref_r16(k, scene)
        T, _, shape = medir.r09_ref.case_grid(carpeta)
        px_ha = abs(T.a * T.e) / 1e4
        f = next(x for x in medir._r16().INCENDIOS if x["id"] == fid)
        aux = aux_en(f, T, shape)
        e = banco.secuencia(c, variante.split("+"))
        b, ref = c.base.mask, r["ref"]
        perdido = b & ~e.mask & ref
        out[arg] = dict(
            perdido=describir(perdido, aux, scene.bands, px_ha),
            conservado=describir(b & e.mask & ref, aux, scene.bands, px_ha),
            fp_quitado=describir(b & ~e.mask & r["fp"], aux, scene.bands, px_ha),
        )
        print(arg, json.dumps(out[arg], ensure_ascii=False), flush=True)
    (AQUI / "diagnostico.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
