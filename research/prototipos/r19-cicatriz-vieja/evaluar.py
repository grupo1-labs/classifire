"""R19: mide reglas por trozo sobre el área quemada final de la cadena de F1, como R05.

Uso (desde backend/, después de `separar.py final`):
    uv run python ../research/prototipos/r19-cicatriz-vieja/evaluar.py
Escribe resultados_reglas.json en esta carpeta.

Por caso: ha de cicatriz vieja quitadas, ha de falso positivo quitadas (viejo, otro, futuro y semanas) y ha de
quemado de referencia perdidas (EMS en Sierra Oeste; en Tres Cantos, EFFIS 2025 que el 10 ago tenía vegetación),
en % del que la cadena ya ve. Ajuste en muestra (16, 24 y 26 jul), validación fuera de muestra (29 jul, 2 y 8 ago y
Tres Cantos) y dejando fuera una fecha cada vez.
"""

import json
import sys
from pathlib import Path

import numpy as np

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
from datos import OUT

MUESTRA = ("07-16", "07-24", "07-26")
CRITERIO = 1.0  # % máximo de quemado de referencia perdido
FORMATOS = ("png-lineal", "cb-por-defecto", "cb-por-defecto-jpg", "cb-por-defecto-60m")


def cargar():
    t = dict(np.load(OUT / "trozos_final.npz"))
    t["fecha"] = np.array([c.split("__")[0] for c in t["caso"]])
    t["formato"] = np.array([c.split("__")[1] for c in t["caso"]])
    t["ha_fp"] = t["ha_viejo"] + t["ha_otro"] + t["ha_futuro"] + t["ha_semanas"]
    t["nombres"], t["k"] = np.unique(t["caso"], return_inverse=True)
    return t


def en_muestra(fecha):
    return fecha.startswith("sierra") and fecha[-5:] in MUESTRA


def medir(t, quita):
    """Por caso, lo que quita la máscara de trozos `quita`."""
    n = len(t["nombres"])

    def s(k, m=None):
        return np.bincount(t["k"], weights=t[k] if m is None else t[k] * m, minlength=n)

    ref, perdido = s("ha_ems"), s("ha_ems", quita)
    cols = {"viejo_quitado_ha": s("ha_viejo", quita), "viejo_ha": s("ha_viejo"), "ajeno_quitado_ha": s("ha_ajeno", quita),
            "fp_quitado_ha": s("ha_fp", quita), "fp_ha": s("ha_fp"), "ref_perdido_ha": perdido,
            "ref_perdido_pct": np.divide(100 * perdido, ref, out=np.zeros(n), where=ref > 0)}
    return {c: {k: round(float(v[i]), 3 if k.endswith("pct") else 1) for k, v in cols.items()}
            for i, c in enumerate(t["nombres"])}


def peor(res, filtro):
    v = [r["ref_perdido_pct"] for c, r in res.items() if filtro(c)]
    return max(v) if v else 0.0


def suma(res, filtro, k):
    return round(sum(r[k] for c, r in res.items() if filtro(c)), 1)


REGLAS = {
    # nombre: (rasgo, sentido, umbrales); el trozo se quita si rasgo > u (sentido +1) o rasgo < u (−1)
    "nir_alto": ("B8A", +1, np.round(np.arange(0.15, 0.231, 0.005), 3)),
    "bai_bajo": ("bai_lin", -1, np.arange(40, 131, 5)),
    "brillo_alto": ("V", +1, np.round(np.arange(0.07, 0.121, 0.005), 3)),
    "nbr_marginal": ("nbr", +1, np.round(np.arange(-0.25, -0.149, 0.01), 3)),
    "rojo_alto": ("rojo", +1, np.round(np.arange(0.2, 0.36, 0.01), 3)),
    "swir_alto": ("B12", +1, np.round(np.arange(0.20, 0.321, 0.01), 3)),
    # la regla propuesta: NIR sin carbón y SWIR de suelo seco; el umbral de B8A, fijo a 0,16
    "nir_y_swir": ("B12", +1, np.round(np.arange(0.20, 0.321, 0.01), 3), lambda t: t["B8A"] > 0.16),
    "swir_y_nir": ("B8A", +1, np.round(np.arange(0.12, 0.221, 0.01), 3), lambda t: t["B12"] > 0.25),
}


def mascara(t, regla, u, sin_fuego=False):
    rasgo, sentido, _, *extra = REGLAS[regla]
    q = t[rasgo] > u if sentido > 0 else t[rasgo] < u
    q &= np.isfinite(t[rasgo])
    if extra:
        q &= extra[0](t)
    return q & ~t["fuego"] if sin_fuego else q


def ajustar(t, regla, filtro, sin_fuego=False):
    """El umbral que más FP quita en las fechas de `filtro` sin perder más del CRITERIO en ninguna."""
    mejor = None
    for u in REGLAS[regla][2]:
        res = medir(t, mascara(t, regla, u, sin_fuego))
        if peor(res, filtro) <= CRITERIO:
            fp = suma(res, filtro, "fp_quitado_ha")
            if mejor is None or fp > mejor[1]:
                mejor = (float(u), fp)
    return None if mejor is None else mejor[0]


def curva(t, regla, sin_fuego=False):
    """Para cada umbral: peor pérdida dentro y fuera de muestra (y su caso) y lo quitado."""
    dentro = lambda c: en_muestra(c.split("__")[0])
    filas = []
    for u in REGLAS[regla][2]:
        res = medir(t, mascara(t, regla, u, sin_fuego))
        peor_fuera = max((r["ref_perdido_pct"], c) for c, r in res.items() if not dentro(c))
        filas.append({"umbral": float(u), "peor_pct_muestra": peor(res, dentro), "peor_pct_fuera": peor_fuera[0],
                      "peor_caso_fuera": peor_fuera[1],
                      **{f"{k}_{lado}": suma(res, f, k) for k in ("viejo_quitado_ha", "viejo_ha", "fp_quitado_ha",
                                                                  "ajeno_quitado_ha", "ref_perdido_ha")
                         for lado, f in (("muestra", dentro), ("fuera", lambda c: not dentro(c)))}})
    return filas


def cuantil(v, w, p):
    """Cuantil p de v ponderado por w (ha)."""
    ok = (w > 0) & np.isfinite(v)
    o = np.argsort(v[ok])
    cw = np.cumsum(w[ok][o]) / w[ok].sum()
    return float(v[ok][o][min(np.searchsorted(cw, p), ok.sum() - 1)])


def umbrales_medios(t, sel):
    """La regla de dos rasgos sin mirar la validación: cada umbral, a medio camino entre el p99 del quemado de
    referencia y la mediana de la cicatriz vieja (por ha, en los trozos de `sel`), redondeado a 0,01."""
    out = {}
    for k in ("B8A", "B12"):
        fresco = cuantil(t[k][sel], t["ha_ems"][sel], 0.99)
        viejo = cuantil(t[k][sel], t["ha_viejo"][sel], 0.5)
        out[k] = round((fresco + viejo) / 2, 2)
    return out


def regla_propuesta(t):
    """Ajuste en muestra, validación fuera, y dejando fuera cada fecha y Tres Cantos entero."""
    fechas = sorted(set(t["fecha"]))
    muestra = np.array([en_muestra(f) for f in t["fecha"]])

    def evaluar_en(u, filtro):
        res = medir(t, (t["B8A"] > u["B8A"]) & (t["B12"] > u["B12"]))
        return {"umbrales": u, "peor_pct": peor(res, filtro), **{k: suma(res, filtro, k) for k in (
            "viejo_quitado_ha", "viejo_ha", "fp_quitado_ha", "fp_ha", "ajeno_quitado_ha", "ref_perdido_ha")},
                "casos": {c: r for c, r in res.items() if filtro(c)}}

    u = umbrales_medios(t, muestra)
    out = {"en_muestra": evaluar_en(u, lambda c: en_muestra(c.split("__")[0])),
           "fuera_de_muestra": evaluar_en(u, lambda c: not en_muestra(c.split("__")[0]))}
    out["sin_tres_cantos"] = evaluar_en(umbrales_medios(t, np.char.startswith(t["fecha"].astype(str), "sierra")),
                                        lambda c: c.startswith("tres"))
    out["dejando_fuera"] = {f: evaluar_en(umbrales_medios(t, t["fecha"] != f), lambda c, f=f: c.startswith(f))
                            for f in fechas}
    for f, r in out["dejando_fuera"].items():
        r.pop("casos")
    return out


def main():
    t = cargar()
    dentro = lambda c: en_muestra(c.split("__")[0])
    fuera = lambda c: not dentro(c)
    fechas = sorted(set(t["fecha"]))
    salida = {}
    for regla in REGLAS:
        for sin_fuego in (False, True):
            nombre = regla + ("_sin_fuego" if sin_fuego else "")
            u = ajustar(t, regla, dentro, sin_fuego)
            fila = {"umbral_en_muestra": u}
            if u is not None:
                res = medir(t, mascara(t, regla, u, sin_fuego))
                fila.update(
                    peor_pct_muestra=peor(res, dentro), peor_pct_fuera=peor(res, fuera),
                    viejo_quitado_muestra=suma(res, dentro, "viejo_quitado_ha"), viejo_muestra=suma(res, dentro, "viejo_ha"),
                    viejo_quitado_fuera=suma(res, fuera, "viejo_quitado_ha"), viejo_fuera=suma(res, fuera, "viejo_ha"),
                    fp_quitado_muestra=suma(res, dentro, "fp_quitado_ha"), fp_quitado_fuera=suma(res, fuera, "fp_quitado_ha"),
                    cumple=peor(res, fuera) <= CRITERIO,
                )
            # dejando fuera una fecha: el umbral se ajusta con las demás y se mide en ella
            lodo = {}
            for f in fechas:
                uf = ajustar(t, regla, lambda c, f=f: not c.startswith(f), sin_fuego)
                if uf is None:
                    lodo[f] = None
                    continue
                r = medir(t, mascara(t, regla, uf, sin_fuego))
                lodo[f] = {"umbral": uf, "peor_pct": peor(r, lambda c, f=f: c.startswith(f)),
                           "viejo_quitado_ha": suma(r, lambda c, f=f: c.startswith(f), "viejo_quitado_ha"),
                           "viejo_ha": suma(r, lambda c, f=f: c.startswith(f), "viejo_ha"),
                           "fp_quitado_ha": suma(r, lambda c, f=f: c.startswith(f), "fp_quitado_ha")}
            fila["dejando_fuera_una_fecha"] = lodo
            fila["curva"] = curva(t, regla, sin_fuego)
            salida[nombre] = fila
            print(f"{nombre:24s} u={u} " + ("" if u is None else
                  f"muestra peor {fila['peor_pct_muestra']:.2f}% viejo {fila['viejo_quitado_muestra']}/{fila['viejo_muestra']} "
                  f"fp {fila['fp_quitado_muestra']} | fuera peor {fila['peor_pct_fuera']:.2f}% viejo "
                  f"{fila['viejo_quitado_fuera']}/{fila['viejo_fuera']} fp {fila['fp_quitado_fuera']}"))
            print("    LODO:", {f[-5:] if f.startswith("sierra") else "TC" + f[-2:]:
                                (None if v is None else (v["umbral"], v["peor_pct"], v["viejo_quitado_ha"], v["viejo_ha"]))
                                for f, v in lodo.items()})
    salida["propuesta_b8a_y_b12"] = rp = regla_propuesta(t)
    print("propuesta:", {k: (v["umbrales"], v["peor_pct"], v["viejo_quitado_ha"], v["viejo_ha"], v["fp_quitado_ha"])
                         for k, v in rp.items() if k != "dejando_fuera"})
    print("  dejando fuera:", {f: (v["umbrales"]["B8A"], v["umbrales"]["B12"], v["peor_pct"], v["viejo_quitado_ha"],
                                   v["viejo_ha"]) for f, v in rp["dejando_fuera"].items()})
    (AQUI / "resultados_reglas.json").write_text(json.dumps(salida, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
