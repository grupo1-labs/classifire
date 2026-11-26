"""R34: perfil de `orilla_estricta` (R31) y de sus tres ganchos dentro de `comun.cadena` (R17) con un par oficial.

Uso, desde backend/:
    uv run python ../research/prototipos/r34-orilla-rapida/perfil.py [--par madrid-avila] [--escala sin|reg|<m>]

Carga el par como la app (`examen.escena` de R32), cronometra cada paso de `orilla_estricta` (los mismos cálculos, en
el mismo orden), la cadena sin ganchos, la cadena con los tres ganchos (cada gancho por separado) y pasa cProfile a la
cadena con ganchos. Escribe resultados/perfil-<par>@<esc>.json y resultados/perfil-<par>@<esc>.txt (cProfile).
"""
import argparse
import cProfile
import io
import json
import os
import pstats
import sys
import time
from pathlib import Path

import numpy as np
from scipy import ndimage as ndi

AQUI = Path(__file__).resolve().parent
P = AQUI.parent
sys.path[:0] = [str(P / "r32-agua-externa/examen")]
import examen as X  # noqa: E402  R32: carga los pares oficiales; pone en el path R17 (comun) y R31
import reglas_estrictas as S  # noqa: E402
import reglas_v2 as v2  # noqa: E402

import reglas as r17  # noqa: E402


def carga():
    return os.getloadavg()[0]


def pasos(b, t):
    """Los pasos de `orilla_estricta`, uno a uno y cronometrados en `t` (segundos). Devuelve la Orilla."""
    def marca(nombre, t0):
        t[nombre] = round(time.perf_counter() - t0, 3)
        return time.perf_counter()

    b02, b03, b04, b8a, b12, valid, fire, s = (b[k] for k in ("B02", "B03", "B04", "B8A", "B12", "domain", "fire",
                                                             "scale_m"))
    t0 = time.perf_counter()
    total = b8a + b12
    nbr = np.divide(b8a - b12, total, out=np.zeros_like(total, dtype=float), where=total > 0)
    cand = valid & (b8a < r17.AGUA_B8A) & (b12 < r17.AGUA_B12) & (nbr > v2.NBR_AGUA_MIN)
    t0 = marca("agua: NBR y umbrales", t0)
    lab, n = ndi.label(cand, np.ones((3, 3), bool))
    t0 = marca("agua: etiquetado", t0)
    grande = np.bincount(lab.ravel()) >= r17.AGUA_MIN_HA * 1e4 / s**2
    grande[0] = False
    agua = grande[lab]
    t0 = marca("agua: criba ≥ 1 ha", t0)
    nube0 = v2.nubes(b02, b03, b04, b8a, b12, valid) & (b02 >= S.NO_ROJIZA * b04)
    t0 = marca("nubes: firmas", t0)
    lab, n_nub = ndi.label(nube0, np.ones((3, 3), bool))
    t0 = marca("nubes: etiquetado", t0)
    if n_nub:
        g = np.bincount(lab.ravel()) >= S.NUBE_MIN_HA * 1e4 / s**2
        g[0] = False
        nube = g[lab]
    else:
        nube = nube0
    t0 = marca("nubes: criba ≥ 10 ha", t0)
    t["px_agua_antes"] = int(agua.sum())
    t["px_nube_estricta"] = int(nube.sum())
    if nube.any() and agua.any():
        agua = agua & ~(ndi.distance_transform_edt(~nube) * s <= 3000.0)
    t0 = marca("distancia a la nube (EDT)", t0)
    t["px_agua"] = int(agua.sum())
    if not agua.any():
        return None
    d_agua = ndi.distance_transform_edt(~agua)
    t0 = marca("distancia al agua (EDT)", t0)

    def franja(radio_m):
        r = round(radio_m / s)
        return ~agua & (d_agua <= r) if r >= 1 else np.zeros_like(agua)

    lejos = ndi.distance_transform_edt(~fire) * s > 500.0 if fire.any() else np.ones_like(agua)
    t0 = marca("distancia al fuego (EDT)", t0)
    pixel = franja(60.0) & lejos
    quitar = pixel & ((b8a + b12 < 0.25) | (b04 > 0.15))
    o = r17.Orilla(quitar=quitar, franja_trozo=franja(40.0) & lejos, no_cerrar=(franja(40.0) | agua) & lejos)
    marca("franjas y máscaras", t0)
    return o


def cronometrados(ganchos, t):
    def envolver(nombre, f):
        def g(*a):
            t0 = time.perf_counter()
            r = f(*a)
            t[nombre] = round(t.get(nombre, 0) + time.perf_counter() - t0, 3)
            return r
        return g
    return {k: envolver(k, f) for k, f in ganchos.items()}


def main():
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("--par", default="madrid-avila")
    a.add_argument("--escala", default="sin")
    a = a.parse_args()
    escala = None if a.escala == "sin" else X.registro(a.par)["px_m"] if a.escala == "reg" else float(a.escala)
    out = dict(par=a.par, escala=a.escala, carga_inicio=carga())
    scene, dets, t_carga, t_det = X.escena(a.par, escala)
    fire = X.mascara(dets.get("active_fire"), scene.valid.shape)
    out |= dict(forma=list(scene.valid.shape), filter_scale_m=scene.filter_scale_m, cargar_s=round(t_carga, 3),
                detectores_s=t_det, px_fuego=int(fire.sum()))

    t = time.perf_counter()
    f1 = X.comun.cadena(scene, fire)
    out["cadena_f1_s"] = round(time.perf_counter() - t, 3)

    _, _, b = X.comun.cadena(scene, fire, devolver_etapas=True)  # las bandas como las ven los ganchos
    out["pasos_s"] = {}
    t = time.perf_counter()
    o = pasos(b, out["pasos_s"])
    out["pasos_total_s"] = round(time.perf_counter() - t, 3)
    t = time.perf_counter()
    o2 = S.orilla_estricta(b["B02"], b["B03"], b["B04"], b["B8A"], b["B12"], b["domain"], b["fire"], b["scale_m"])
    out["orilla_sola_s"] = round(time.perf_counter() - t, 3)
    out["pasos_igual_orilla"] = all(np.array_equal(x, y) for x, y in zip(o, o2)) if o is not None else None
    del o, o2

    out["ganchos_s"] = {}
    t = time.perf_counter()
    oe = X.comun.cadena(scene, fire, **cronometrados(S.ganchos_orilla_estricta(), out["ganchos_s"]))
    out["cadena_oe_s"] = round(time.perf_counter() - t, 3)
    out["px_f1"], out["px_oe"] = int(f1.sum()), int(oe.sum())

    pr = cProfile.Profile()
    pr.enable()
    X.comun.cadena(scene, fire, **S.ganchos_orilla_estricta())
    pr.disable()
    s = io.StringIO()
    pstats.Stats(pr, stream=s).sort_stats("cumulative").print_stats(35)
    out["carga_fin"] = carga()
    nombre = f"perfil-{a.par}@{a.escala}"
    (AQUI / "resultados" / f"{nombre}.txt").write_text(s.getvalue())
    (AQUI / "resultados" / f"{nombre}.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print(json.dumps(out, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
