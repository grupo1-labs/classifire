"""R19: separabilidad de cicatriz vieja frente a quemado fresco, por píxel y por trozo.

Uso (desde backend/): uv run python ../research/prototipos/r19-cicatriz-vieja/separar.py [auc|pixel|final]
    auc    AUC por píxel de cada rasgo, viejo frente a fresco → resultados_auc.json
    pixel  la regla por píxel (B8A > u) → resultados_pixel.json
    final  la tabla de trozos del área quemada final → data/external/r19-cicatriz-vieja/trozos_final.npz
"""

import json
import sys
from pathlib import Path

import numpy as np

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
from datos import OUT
from previa import CLASES2 as CLASES
from rasgos import mediana_por_grupo, por_pixel, trozos

PIX = OUT / "pix"
MUESTRA = ("07-16", "07-24", "07-26")
FRESCO, VIEJO, SEMANAS, OTRO = (CLASES.index(k) for k in ("fresco", "viejo", "semanas", "otro"))


def casos(sin_escala=False):
    """Los casos con su .npz. Por defecto, los analizados con la escala dada; con sin_escala, solo los otros."""
    for p in sorted(PIX.glob("*.npz")):
        if p.stem.endswith(".previa") or ("@sin-escala" in p.stem) != sin_escala:
            continue
        fecha, formato = p.stem.split("__")
        yield fecha, formato, p


def cargar(p):
    d = dict(np.load(p))
    extra = p.with_name(f"{p.stem}.previa.npz")
    if extra.exists():  # previa.py: clase con «ajeno» (quemado nuevo fuera de EMS) y el dNBR de las bandas
        e = np.load(extra)
        d["clase"], d["dnbr_previa"] = e["clase2"], e["dnbr"]
    if "07-16" in p.stem:  # el 16 jul, lo que EMS verá quemado aún no ha ardido: la referencia es El Barraco
        d["ems"] = d["clase"] == FRESCO
    d["rasgos"] = por_pixel(d)
    return d


def auc(x, y):
    """AUC de Mann-Whitney: probabilidad de que un viejo (y=1) tenga x mayor que un fresco (y=0)."""
    ok = np.isfinite(x)
    x, y = x[ok], y[ok]
    n1, n0 = y.sum(), (~y).sum()
    if n1 == 0 or n0 == 0:
        return float("nan")
    r = np.argsort(np.argsort(x, kind="stable")).astype(np.float64) + 1
    return float((r[y].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def submuestra(m, n, rng):
    i = np.flatnonzero(m)
    return i if i.size <= n else rng.choice(i, n, replace=False)


def tabla_auc():
    rng = np.random.default_rng(0)
    res = {}
    for fecha, formato, p in casos():
        d = cargar(p)
        cand = np.ones_like(d["final"])
        for pob, m in (("candidato", cand), ("final", d["final"])):
            iv = submuestra(m & (d["clase"] == VIEJO), 50000, rng)
            if fecha.startswith("tres"):
                iv = np.concatenate([iv, submuestra(m & (d["clase"] == SEMANAS), 50000, rng)])
            jf = submuestra(m & (d["clase"] == FRESCO), 50000, rng)
            y = np.r_[np.ones(iv.size, bool), np.zeros(jf.size, bool)]
            idx = np.r_[iv, jf]
            fila = {"n_viejo": int(iv.size), "n_fresco": int(jf.size)}
            for k, v in d["rasgos"].items():
                fila[k] = round(auc(v[idx], y), 3)
                fila[f"med_viejo_{k}"] = round(float(np.nanmedian(v[iv])), 4) if iv.size else None
                fila[f"med_fresco_{k}"] = round(float(np.nanmedian(v[jf])), 4) if jf.size else None
            res[f"{fecha}__{formato}__{pob}"] = fila
            print(fecha, formato, pob, {k: fila[k] for k in ("n_viejo", "n_fresco", "V", "B8A", "B12", "nbr", "bai",
                                                               "rojo", "swir_vis", "dV", "dnbr", "tex") if k in fila})
    (AQUI / "resultados_auc.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))


def curva_pixel(umbrales=(0.16, 0.18, 0.20, 0.22, 0.25, 0.30)):
    """La regla por píxel (B8A > u sobre el área quemada final): % de la referencia perdido y viejo quitado."""
    res = {}
    for fecha, formato, p in casos():
        d = cargar(p)
        m = d["final"]
        ha = float(d["px"]) ** 2 / 1e4
        b8a, cl, ems = d["rasgos"]["B8A"][m], d["clase"][m], d["ems"][m]
        fila = {}
        for u in umbrales:
            q = b8a > u
            fila[str(u)] = {"ref_perdido_pct": round(100 * float((q & ems).sum()) / max(int(ems.sum()), 1), 3),
                            "viejo_quitado_ha": round(float((q & (cl == VIEJO)).sum() * ha), 1),
                            "viejo_ha": round(float((cl == VIEJO).sum() * ha), 1)}
        res[f"{fecha}__{formato}"] = fila
        print(fecha, formato, {u: (v["ref_perdido_pct"], v["viejo_quitado_ha"], v["viejo_ha"]) for u, v in fila.items()},
              flush=True)
    (AQUI / "resultados_pixel.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))


def tabla_trozos(poblacion="final"):
    """Por caso, los trozos de la máscara (final de la cadena o candidato) con sus medianas, su fuego y sus ha
    por clase. Se guarda en data/external/r19-cicatriz-vieja/trozos_<poblacion>.npz para iterar reglas."""
    filas = []
    for fecha, formato, p in casos():
        d = cargar(p)
        m = d["final"] if poblacion == "final" else np.ones_like(d["final"])
        H, W = (int(x) for x in d["shape"])
        img = np.zeros((H, W), bool)
        img[d["r"][m], d["c"][m]] = True
        lab, n = trozos(img)
        g = lab[d["r"][m], d["c"][m]] - 1
        ha = float(d["px"]) ** 2 / 1e4
        t = {k: mediana_por_grupo(g, v[m], n) for k, v in d["rasgos"].items()
             if k in ("V", "B04", "B8A", "B12", "nbr", "ndvi", "bai", "rojo", "swir_vis", "nir_vis", "dV", "dnbr",
                      "dB8A", "dB12", "tex")}
        t["p_prob"] = np.bincount(g, weights=(d["level"][m] == 3).astype(float), minlength=n) / np.maximum(
            np.bincount(g, minlength=n), 1)
        t["ha"] = np.bincount(g, minlength=n) * ha
        t["n_fuego"] = np.bincount(g, weights=d["fire"][m].astype(float), minlength=n)
        t["fuego"] = t["n_fuego"] > 0
        B = 10 ** d["rasgos"]["bai"][m]
        t["bai_lin"] = mediana_por_grupo(g, B, n)
        ardiendo = t["fuego"][g]
        t["ref_bai"] = np.full(n, np.median(B[ardiendo]) if ardiendo.any() else np.nan)
        mayor = g == np.argmax(t["n_fuego"])  # el trozo con más fuego activo
        t["ref_bai_mayor"] = np.full(n, np.median(B[mayor]) if ardiendo.any() else np.nan)
        t["p_char"] = np.bincount(g, weights=(B >= 0.3 * t["ref_bai"][0]).astype(float), minlength=n) / np.maximum(
            np.bincount(g, minlength=n), 1)
        for i, k in enumerate(CLASES):
            t[f"ha_{k}"] = np.bincount(g, weights=(d["clase"][m] == i).astype(float), minlength=n) * ha
        t["ha_ems"] = np.bincount(g, weights=d["ems"][m].astype(float), minlength=n) * ha
        t["caso"] = np.full(n, f"{fecha}__{formato}")
        filas.append(t)
        print(fecha, formato, n, "trozos", flush=True)
    out = {k: np.concatenate([f[k] for f in filas]) for k in filas[0]}
    np.savez_compressed(OUT / f"trozos_{poblacion}.npz", **out)


if __name__ == "__main__":
    que = sys.argv[1] if len(sys.argv) > 1 else "auc"
    if que == "auc":
        tabla_auc()
    elif que == "pixel":
        curva_pixel()
    else:
        tabla_trozos(que)
