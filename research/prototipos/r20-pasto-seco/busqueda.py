"""R20: búsqueda exhaustiva de reglas de hasta 3 condiciones por trozo, elegidas solo con las escenas de
muestra (16, 24 y 26 jul) y contrastadas fuera de muestra (29 jul, 2 y 8 ago y Tres Cantos).

Una regla quita un trozo si cumple todas sus condiciones y no tiene fuego activo encima. Se admite si en
muestra no pierde más del 0,5 % del quemado de referencia en ningún (escena, formato), la mitad del límite
del 1 %, para dejar margen; entre las admitidas gana la que más ha de error quita en muestra.

Uso: uv run --with numpy python research/prototipos/r20-pasto-seco/busqueda.py [--relativos]
"""

import itertools
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import comun

# (rasgo, sentido, umbrales): «<» quita por debajo, «>» quita por encima
CONDICIONES = [
    ("frac_high", "<=", (0.0, 0.05, 0.1)),
    ("area_ha", "<", (1, 2, 5, 10, 30)),
    ("d_nbr", "<", (0.06, 0.08, 0.10, 0.12, 0.15, 0.2)),
    ("nbr_p10", ">", (-0.22, -0.2, -0.18, -0.16, -0.14)),
    ("nbr_mean", ">", (-0.14, -0.12, -0.11)),
    ("char_frac", "<", (0.5, 0.8, 0.9)),
    ("d_v", ">", (-0.01, 0.0, 0.01)),
    ("d_ndvi", ">", (-0.08, -0.05, -0.03)),
    ("dist_main_m", ">", (500, 1000, 2000)),
    ("dist_fire_m", ">", (1000, 2000, 5000)),
    ("compact", ">", (0.2, 0.3, 0.5)),
    ("nbr_std", "<", (0.03, 0.05, 0.08)),
    ("v_mean", ">", (0.09, 0.10, 0.11, 0.12)),
    ("b8a_mean", ">", (0.18, 0.2, 0.22)),
]
ABSOLUTOS = {"v_mean", "b8a_mean"}  # dependen del render; fuera con --relativos
MAX_MUESTRA_PCT = 0.5


def mascaras(t, relativos):
    out = []
    for k, op, ths in CONDICIONES:
        if relativos and k in ABSOLUTOS:
            continue
        for th in ths:
            x = t[k]
            m = x <= th if op == "<=" else x < th if op == "<" else x > th
            out.append((f"{k} {op} {th}", m))
    return out


class Rapido:
    """Las cuentas de comun.medir por (escena, formato) con bincount: la búsqueda mide decenas de miles de reglas."""

    def __init__(self, t, res):
        keys = sorted(res)
        idx = {k: i for i, k in enumerate(keys)}
        # Los trozos de los casos que no están en `res` van a un grupo de más, que no se cuenta.
        self.g = np.array([idx.get((e, f), len(keys)) for e, f in zip(t["escena"], t["formato"])])
        px_ha = np.array([res[k]["px_ha"] for k in keys] + [0.0])
        self.fp = t["fp_px"] * px_ha[self.g]
        self.q = t["q_px"] * px_ha[self.g]
        self.qdet = np.array([res[k]["q_detectado_px"] * res[k]["px_ha"] for k in keys])
        self.muestra = np.array([k[0] in comun.MUESTRA for k in keys])
        self.libre = t["touches_fire"] == 0
        self.n = len(keys)

    def __call__(self, quitar):
        m = quitar & self.libre
        fp = np.bincount(self.g[m], weights=self.fp[m], minlength=self.n + 1)[: self.n]
        q = np.bincount(self.g[m], weights=self.q[m], minlength=self.n + 1)[: self.n]
        pct = np.divide(100 * q, self.qdet, out=np.zeros(self.n), where=self.qdet > 0)
        return {"fp_muestra_ha": fp[self.muestra].sum(), "peor_muestra_pct": pct[self.muestra].max(initial=0.0),
                "fp_fuera_ha": fp[~self.muestra].sum(), "peor_fuera_pct": pct[~self.muestra].max(initial=0.0)}


def main():
    relativos = "--relativos" in sys.argv
    t, res = comun.leer()
    conds = mascaras(t, relativos)
    evaluar = Rapido(t, res)
    # Precorte: lo que una condición sola deja pasar en la puerta, para no medir conjunciones vacías.
    resultados = []
    for r in (1, 2, 3):
        for combo in itertools.combinations(range(len(conds)), r):
            nombres = [conds[i][0] for i in combo]
            if len({n.split()[0] for n in nombres}) < r:
                continue  # dos umbrales del mismo rasgo
            quitar = np.logical_and.reduce([conds[i][1] for i in combo])
            if not quitar.any():
                continue
            s = evaluar(quitar)
            if s["peor_muestra_pct"] <= MAX_MUESTRA_PCT:
                resultados.append((s["fp_muestra_ha"], " ∧ ".join(nombres), s))
    resultados.sort(key=lambda x: -x[0])
    print(f"admitidas en muestra: {len(resultados)}")
    print("| Regla | FP quitado muestra ha | Peor pérdida muestra % | FP quitado fuera ha | Peor pérdida fuera % |")
    print("| --- | --- | --- | --- | --- |")
    for _, nombre, s in resultados[:40]:
        print(f"| {nombre} | {s['fp_muestra_ha']:.0f} | {s['peor_muestra_pct']:.2f} | {s['fp_fuera_ha']:.0f} | "
              f"{s['peor_fuera_pct']:.2f} |")
    out = Path(__file__).resolve().parent / f"busqueda{'_relativos' if relativos else ''}.json"
    out.write_text(json.dumps([{"regla": n, **{k: round(v, 3) for k, v in s.items()}} for _, n, s in resultados[:200]],
                              indent=1, ensure_ascii=False))


if __name__ == "__main__" and "--logo" not in sys.argv:
    main()


def logo(relativos=False, max_condiciones=3):
    """Valida el procedimiento: para cada escena, elige la mejor regla con las demás (≤ 0,5 % de pérdida en cada
    caso de entreno) y la mide en la que quedó fuera."""
    t, res = comun.leer()
    conds = mascaras(t, relativos)
    escenas = sorted({e for e, _ in res})
    combos = []
    for r in range(1, max_condiciones + 1):
        for combo in itertools.combinations(range(len(conds)), r):
            if len({conds[i][0].split()[0] for i in combo}) == r:
                combos.append(combo)
    out = {}
    for e in escenas:
        tr = Rapido(t, {k: v for k, v in res.items() if k[0] != e})
        te = Rapido(t, {k: v for k, v in res.items() if k[0] == e})
        tr.muestra[:] = True  # todas las de entreno cuentan como «muestra»
        te.muestra[:] = False
        best = None
        for combo in combos:
            quitar = np.logical_and.reduce([conds[i][1] for i in combo])
            s = tr(quitar)
            if s["peor_muestra_pct"] <= MAX_MUESTRA_PCT and (best is None or s["fp_muestra_ha"] > best[0]):
                best = (s["fp_muestra_ha"], combo, quitar)
        s = te(best[2])
        out[e] = {"regla": " ∧ ".join(conds[i][0] for i in best[1]), "fp_quitado_ha": round(s["fp_fuera_ha"], 1),
                  "peor_perdida_pct": round(s["peor_fuera_pct"], 3)}
        print(e, json.dumps(out[e], ensure_ascii=False), flush=True)
    return out


if __name__ == "__main__" and "--logo" in sys.argv:
    n = int(sys.argv[sys.argv.index("--max") + 1]) if "--max" in sys.argv else 3
    r = logo("--relativos" in sys.argv, n)
    rel = "_relativos" if "--relativos" in sys.argv else ""
    (Path(__file__).resolve().parent / f"busqueda_logo{rel}_{n}.json").write_text(json.dumps(r, indent=1, ensure_ascii=False))
