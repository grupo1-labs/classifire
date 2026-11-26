# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "scikit-learn"]
# ///
"""R20: un modelo pequeño e interpretable por trozo (regresión logística y árbol corto), validado dejando
fuera cada escena (una fecha o Tres Cantos).

Etiqueta de aprendizaje, por trozo: 1 (quitar) si más de la mitad de sus píxeles son error lejos de todo
(`fp`); 0 (conservar) si más de la mitad son quemado de referencia (`q`); los demás no entrenan. El peso es
el área del trozo, para que el modelo cuide las hectáreas y no el recuento de trozos.

Uso: uv run research/prototipos/r20-pasto-seco/modelo.py
"""

import json
import sys
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier, export_text

sys.path.insert(0, str(Path(__file__).resolve().parent))
import comun

RASGOS_TODOS = ["frac_high", "nbr_mean", "nbr_p10", "nbr_std", "v_mean", "v_std", "b04_mean", "b8a_mean", "b12_mean",
                "ndvi_mean", "redblue_mean", "d_nbr", "d_v", "d_b8a", "d_b12", "d_ndvi", "char_frac", "dark_frac",
                "touches_fire", "gap_frac", "log_area", "log_dist_fire", "log_dist_main", "compact"]
# Sin valores absolutos de color, que dependen del render y de la compresión (R05 los descartó por píxel).
RASGOS_RELATIVOS = ["frac_high", "nbr_mean", "nbr_p10", "nbr_std", "d_nbr", "d_v", "d_b8a", "d_b12", "d_ndvi",
                    "char_frac", "touches_fire", "gap_frac", "log_area", "log_dist_fire", "log_dist_main", "compact"]
RASGOS = RASGOS_TODOS
PESO_MAX_PX = 250  # 10 ha a 20 m: los trozos enormes de quemado no deciden solos el modelo


def peso(t):
    return np.minimum(t["n_px"] * (t["escala_m"] / 20) ** 2, PESO_MAX_PX)


def matriz(t):
    t = dict(t)
    t["log_area"] = np.log10(t["area_ha"])
    t["log_dist_fire"] = np.log10(t["dist_fire_m"] + 20)
    t["log_dist_main"] = np.log10(t["dist_main_m"] + 20)
    X = np.column_stack([np.nan_to_num(t[k], nan=0.0) for k in RASGOS])
    return X


def etiqueta(t):
    n = t["n_px"]
    y = np.full(n.shape, -1)
    y[t["q_px"] >= 0.5 * n] = 0
    y[(t["fp_px"] >= 0.5 * n) & (t["fp_px"] > t["q_px"])] = 1
    return y


def umbral_seguro(p, t, res, entreno, max_pct=1.0):
    """La probabilidad mínima para quitar que, en las escenas de entreno, no pierde más de max_pct del quemado
    en ningún (escena, formato)."""
    for thr in np.round(np.arange(0.5, 1.0001, 0.01), 2):
        quitar = p >= thr
        med = comun.medir(t, {k: v for k, v in res.items() if k[0] in entreno}, quitar)
        if max(v["perdida_pct"] for v in med.values()) <= max_pct:
            return float(thr)
    return 1.01


def logo(t, res, hacer, nombre, puerta=None):
    """`puerta`: los trozos que el modelo puede quitar (los demás se conservan siempre)."""
    escenas = sorted({e for e, _ in res})
    X, y = matriz(t), etiqueta(t)
    puerta = np.ones(len(y), bool) if puerta is None else puerta
    y = np.where(puerta, y, -1)
    w = peso(t)
    p = np.zeros(len(y))
    thr = {}
    for e in escenas:
        tr = (t["escena"] != e) & (y >= 0)
        model = hacer().fit(X[tr], y[tr], **fit_kw(model_step(hacer), w[tr]))
        te = t["escena"] == e
        p[te] = model.predict_proba(X[te])[:, 1]
        ptr = model.predict_proba(X)[:, 1] * puerta
        thr[e] = umbral_seguro(ptr, t, res, [x for x in escenas if x != e])
        p[te] = np.where((p[te] >= thr[e]) & puerta[te], 1.0, 0.0)
    med = comun.medir(t, res, p >= 0.5)
    print(f"\n## {nombre}, dejando fuera cada escena (umbral seguro en las demás)")
    print(json.dumps(thr))
    print(comun.tabla_md(med))
    for grupo, escenas_g in (("muestra", comun.MUESTRA), ("fuera", comun.FUERA)):
        v = {k: x for k, x in med.items() if k[0] in escenas_g}
        peor = max(v, key=lambda k: v[k]["perdida_pct"])
        print(f"RESUMEN {nombre} | {grupo}: error quitado {sum(x['fp_quitado_ha'] for x in v.values()):.0f} de "
              f"{sum(x['fp_total_ha'] for x in v.values()):.0f} ha; peor pérdida {v[peor]['perdida_pct']:.2f} % "
              f"({'/'.join(peor)})")
    return med


def model_step(hacer):
    m = hacer()
    return m.steps[-1][0] if hasattr(m, "steps") else None


def fit_kw(step, w):
    return {f"{step}__sample_weight": w} if step else {"sample_weight": w}


def main():
    global RASGOS
    t, res = comun.leer()
    if "--relativos" in sys.argv:
        RASGOS = RASGOS_RELATIVOS
    puerta = None
    if "--puerta" in sys.argv:  # solo trozos enteros de «posible» y sin fuego encima
        puerta = (t["frac_high"] == 0) & (t["touches_fire"] == 0)
    X, y = matriz(t), etiqueta(t)
    ok = (y >= 0) & (puerta if puerta is not None else True)
    print(f"rasgos: {RASGOS}; puerta: {puerta is not None}")
    print(f"trozos: {len(y)}; quitar {np.sum(y == 1)}, conservar {np.sum(y == 0)}, sin entrenar {np.sum(~ok)}")
    lr = lambda: make_pipeline(StandardScaler(), LogisticRegression(C=0.3, max_iter=2000, class_weight="balanced"))
    logo(t, res, lr, "Regresión logística", puerta)
    for depth in (2, 3):
        tree = lambda d=depth: DecisionTreeClassifier(max_depth=d, min_samples_leaf=30, class_weight="balanced")
        logo(t, res, tree, f"Árbol de profundidad {depth}", puerta)
        full = tree().fit(X[ok], y[ok], sample_weight=peso(t)[ok])
        print(export_text(full, feature_names=RASGOS, show_weights=True))
    m = lr().fit(X[ok], y[ok], logisticregression__sample_weight=peso(t)[ok])
    coef = m.named_steps["logisticregression"].coef_[0]
    print("\n## Coeficientes de la logística (rasgos estandarizados)")
    for k, c in sorted(zip(RASGOS, coef), key=lambda x: -abs(x[1])):
        print(f"{k:>15} {c:+.2f}")


if __name__ == "__main__":
    main()
