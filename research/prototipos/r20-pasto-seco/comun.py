"""R20: leer la tabla por trozo y medir una decisión por trozo como R05 (ha de FP quitadas, ha de quemado de
referencia perdidas y su % del quemado de referencia que veía el análisis)."""

import csv
import json
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[3]
TABLA = REPO / "data/external/r20-tabla"
MUESTRA = ("so-0716", "so-0724", "so-0726")
FUERA = ("so-0729", "so-0802", "so-0808", "tc-0813")
NUM = None  # columnas numéricas, se rellenan al leer


def leer(escenas=MUESTRA + FUERA):
    """Columnas → arrays (todas las escenas juntas) y resúmenes por (escena, formato)."""
    rows, res = [], {}
    for e in escenas:
        p = TABLA / f"{e}.csv"
        if not p.exists():
            continue
        with open(p) as fh:
            rows += list(csv.DictReader(fh))
        for s in json.loads((TABLA / f"{e}.resumen.json").read_text()):
            res[(s["escena"], s["formato"])] = s
    cols = {}
    for k in rows[0]:
        try:
            cols[k] = np.array([float(r[k]) for r in rows])
        except ValueError:
            cols[k] = np.array([r[k] for r in rows])
    return cols, res


def medir(t, res, quitar):
    """Por (escena, formato): lo que quita la decisión `quitar` (bool por trozo)."""
    out = {}
    for key, s in res.items():
        m = (t["escena"] == key[0]) & (t["formato"] == key[1])
        px_ha = s["px_ha"]
        qm = quitar & m
        fp = t["fp_px"][qm].sum() * px_ha
        q = t["q_px"][qm].sum() * px_ha
        aj = t["ajeno_px"][qm].sum() * px_ha
        tot = t["n_px"][qm].sum() * px_ha
        q_det = s["q_detectado_px"] * px_ha
        out[key] = {"fp_quitado_ha": fp, "fp_total_ha": s["fp_px"] * px_ha, "q_perdido_ha": q,
                    "q_detectado_ha": q_det, "perdida_pct": 100 * q / q_det if q_det else 0.0,
                    "ajeno_quitado_ha": aj, "quitado_ha": tot}
    return out


def peor_fuera(medida):
    """La mayor pérdida (%) fuera de muestra, en cualquier formato."""
    return max((v["perdida_pct"] for (e, _), v in medida.items() if e in FUERA), default=0.0)


def tabla_md(medida, formatos=None):
    lines = ["| Escena | Formato | FP quitado ha | FP total ha | Quemado perdido ha | Pérdida % | Ajeno quitado ha |",
             "| --- | --- | --- | --- | --- | --- | --- |"]
    for (e, f), v in sorted(medida.items()):
        if formatos and f not in formatos:
            continue
        lines.append(f"| {e} | {f} | {v['fp_quitado_ha']:.1f} | {v['fp_total_ha']:.1f} | {v['q_perdido_ha']:.1f} | "
                     f"{v['perdida_pct']:.2f} | {v['ajeno_quitado_ha']:.1f} |")
    return "\n".join(lines).replace(".", ",")
