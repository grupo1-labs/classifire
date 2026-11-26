"""R33, clasificador: entrena el modelo por píxel (HistGradientBoosting de scikit-learn), lo valida dejando cada sitio
fuera y elige el umbral. No mira ninguna batería de prueba: solo las muestras de muestras.py.

Uso, en el minipc, desde backend/ (venv de R33):
  ../data/external/r33-vision/venv/bin/python ../research/prototipos/r33-vision-agua/clasificador/entrenar.py validar
      → resultados/validacion.json: por sitio dejado fuera y umbral, la parte de la orilla que quita y la del
        quemado real que quitaría (en las muestras)
  ... entrenar.py final [--umbral U] [--d-max-px D]
      → data/external/r33-vision/clasificador/modelo.pkl (todas las muestras) y resultados/parametros.json (umbral,
        rasgos, sha256 del modelo)

Regla del umbral (fijada antes de validar): el menor umbral de UMBRALES con el que, dejando cada sitio fuera, ningún
sitio con incendio pierde más del 0,5 % de sus muestras de quemado real (la mitad de la puerta del 1 %, de margen).
"""
import argparse
import hashlib
import json
import pickle
import sys
import time
from pathlib import Path

import numpy as np

AQUI = Path(__file__).resolve().parent
REPO = AQUI.parents[3]
sys.path.insert(0, str(AQUI))
from rasgos import NOMBRES  # noqa: E402

DATOS = REPO / "data/external/r33-vision/clasificador"
RES = AQUI / "resultados"
UMBRALES = (0.5, 0.6, 0.7, 0.8, 0.85, 0.9, 0.93, 0.95, 0.97, 0.98, 0.99)
PERDIDA_MAX = 0.5  # % de las muestras de quemado real de un sitio con incendio
D_IDX = NOMBRES.index("d_agua")


def cargar():
    Xs, ys, ts, gs = [], [], [], []
    for f in sorted((DATOS / "muestras").glob("*.npz")):
        z = np.load(f)
        if len(z["y"]) == 0:
            continue
        Xs.append(z["X"]); ys.append(z["y"]); ts.append(z["tipo"]); gs.append(np.full(len(z["y"]), str(z["grupo"])))
    return np.concatenate(Xs), np.concatenate(ys), np.concatenate(ts), np.concatenate(gs)


def modelo():
    from sklearn.ensemble import HistGradientBoostingClassifier
    return HistGradientBoostingClassifier(max_iter=150, learning_rate=0.1, max_leaf_nodes=31, min_samples_leaf=200,
                                          l2_regularization=1.0, class_weight="balanced", random_state=0)


def pesos(y, g):
    """Cada sitio pesa lo mismo (si no, los sitios con más muestras mandan)."""
    w = np.ones(len(y))
    for s in np.unique(g):
        k = g == s
        w[k] = 1.0 / k.sum()
    return w * len(y) / w.sum()


def validar(args):
    X, y, t, g = cargar()
    sitios = sorted(np.unique(g))
    print(len(y), "muestras;", {s: [int(((g == s) & (t == k)).sum()) for k in (1, 2, 0)] for s in sitios}, flush=True)
    d = np.expm1(X[:, D_IDX])
    print("d_agua (px) de la orilla: cuantiles 50/90/99:", np.percentile(d[y == 1], [50, 90, 99]).round(1).tolist())
    out = {"umbrales": list(UMBRALES), "sitios": {}}
    for s in sitios:
        k = g == s
        t0 = time.perf_counter()
        m = modelo().fit(X[~k], y[~k], sample_weight=pesos(y[~k], g[~k]))
        p = m.predict_proba(X[k])[:, 1]
        r = {"orilla_n": int((t[k] == 1).sum()), "real_n": int((t[k] == 2).sum()), "lejos_n": int((t[k] == 0).sum()),
             "segundos": round(time.perf_counter() - t0, 1)}
        for u in UMBRALES:
            q = p >= u
            r[str(u)] = {"orilla_quitada_pct": round(float(q[t[k] == 1].mean() * 100), 2) if r["orilla_n"] else None,
                         "real_quitado_pct": round(float(q[t[k] == 2].mean() * 100), 3) if r["real_n"] else None,
                         "lejos_quitado_pct": round(float(q[t[k] == 0].mean() * 100), 3) if r["lejos_n"] else None}
        out["sitios"][s] = r
        print(s, json.dumps({u: r[str(u)] for u in (0.5, 0.8, 0.9, 0.95)}), flush=True)
    elegido = None
    for u in UMBRALES:
        if all(r[str(u)]["real_quitado_pct"] is None or r[str(u)]["real_quitado_pct"] <= PERDIDA_MAX
               for r in out["sitios"].values()):
            elegido = u
            break
    out["umbral_elegido"] = elegido
    out["regla"] = f"el menor umbral con ≤ {PERDIDA_MAX} % del quemado real quitado en cada sitio dejado fuera"
    RES.mkdir(exist_ok=True)
    (RES / "validacion.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print("umbral elegido:", elegido)


def final(args):
    X, y, t, g = cargar()
    t0 = time.perf_counter()
    m = modelo().fit(X, y, sample_weight=pesos(y, g))
    ruta = DATOS / "modelo.pkl"
    ruta.write_bytes(pickle.dumps(m))
    sha = hashlib.sha256(ruta.read_bytes()).hexdigest()
    umbral = args.umbral if args.umbral is not None else json.loads((RES / "validacion.json").read_text())["umbral_elegido"]
    par = {"modelo": str(ruta.relative_to(REPO)), "sha256": sha, "bytes": ruta.stat().st_size, "umbral": umbral,
           "d_max_px": args.d_max_px, "rasgos": NOMBRES, "muestras": int(len(y)), "sitios": sorted(np.unique(g).tolist()),
           "entrenado_s": round(time.perf_counter() - t0, 1), "sklearn": __import__("sklearn").__version__,
           "hiperparametros": {k: v for k, v in m.get_params().items() if k in
                               ("max_iter", "learning_rate", "max_leaf_nodes", "min_samples_leaf", "l2_regularization",
                                "class_weight")}}
    (RES / "parametros.json").write_text(json.dumps(par, indent=1, ensure_ascii=False))
    print(json.dumps(par, ensure_ascii=False)[:600])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("paso", choices=("validar", "final"))
    p.add_argument("--umbral", type=float)
    p.add_argument("--d-max-px", type=float, default=None)
    args = p.parse_args()
    {"validar": validar, "final": final}[args.paso](args)


if __name__ == "__main__":
    main()
