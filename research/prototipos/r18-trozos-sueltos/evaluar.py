"""R18: prueba las reglas de trozos sueltos sobre las tablas por trozo de `medir.py`, sin volver a detectar.

Uso, desde backend/: uv run python ../research/prototipos/r18-trozos-sueltos/evaluar.py
Escribe resultados.json junto a este archivo e imprime las tablas del entregable.

Cada regla decide por trozo con lo mismo que tendría F1 (nivel, tamaño, fuego y distancias, nunca EMS). El
tamaño en ha usa la escala de los filtros (la dada o, sin escala, la supuesta de 60 m/px); las hectáreas que
se publican usan el píxel real del caso. La pérdida de quemado real va como fracción del real que la cadena
ve (R05: «del quemado de EMS que ve el ingenuo»).
"""

import json
from pathlib import Path

import numpy as np

AQUI = Path(__file__).resolve().parent
REPO = AQUI.parents[2]
DATOS = REPO / "data/external/r18-resultados"
MUESTRA = ("16jul", "24jul", "26jul")
FUERA = ("29jul", "2ago", "8ago", "trescantos")
CLASES = ("real", "borde", "ajeno", "error", "gris")


def cargar():
    filas = {}
    for p in sorted(DATOS.glob("*.npz")):
        fecha, formato, escala = p.stem.split("_")
        z = dict(np.load(p))
        filas[(fecha, formato, escala)] = z
    return filas


def _ha(z, t):
    return t * (float(z["px_m"]) ** 2) / 1e4


def _dist_m(z, d):
    return d * float(z["escala_filtros_m"])


# Las reglas: por trozo, True si sale. `z` es la tabla de un caso.
def r_hist(z):
    return (z["probables"] == 0) & ~z["toca_fuego"]


def r_tam(min_ha, solo_posible=True, por_px=False):
    def f(z):
        tam = z["px"] if por_px else z["px"] * float(z["escala_filtros_m"]) ** 2 / 1e4
        out = (tam < min_ha) & ~z["toca_fuego"]
        return out & (z["probables"] == 0) if solo_posible else out
    return f


def r_tam_dist(min_ha, max_dist_m):
    base = r_tam(min_ha)

    def f(z):
        return base(z) & (_dist_m(z, z["dist_probable_px"]) > max_dist_m)
    return f


def r_frac(min_ha, max_frac):
    """Pequeño y con poca proporción de «probable» (no solo cero)."""
    def f(z):
        tam = z["px"] * float(z["escala_filtros_m"]) ** 2 / 1e4
        return (tam < min_ha) & ~z["toca_fuego"] & (z["probables"] <= max_frac * z["px"])
    return f


def r_tam_lejos(min_ha, min_dist_mayor_m, solo_posible=True):
    """Pequeño y lejos del trozo mayor (el incendio principal)."""
    base = r_tam(min_ha, solo_posible)

    def f(z):
        return base(z) & (_dist_m(z, z["dist_mayor_px"]) > min_dist_mayor_m)
    return f


REGLAS = {"histeresis_nivel": r_hist}
for n in (0.25, 0.5, 1, 2, 5):
    REGLAS[f"posible_<{n:g}ha"] = r_tam(n)
    REGLAS[f"todo_<{n:g}ha"] = r_tam(n, solo_posible=False)
for n in (4, 9, 14, 25):
    REGLAS[f"posible_<{n}px"] = r_tam(n, por_px=True)
for n in (1, 2):
    for d in (100, 200, 500):
        REGLAS[f"posible_<{n:g}ha_y_>{d}m_de_probable"] = r_tam_dist(n, d)
    for d in (250, 500, 1000, 2000):
        REGLAS[f"posible_<{n:g}ha_y_>{d}m_del_mayor"] = r_tam_lejos(n, d)
        REGLAS[f"todo_<{n:g}ha_y_>{d}m_del_mayor"] = r_tam_lejos(n, d, solo_posible=False)
    for fr in (0.1, 0.25):
        REGLAS[f"<{n:g}ha_con_≤{fr:g}_probable"] = r_frac(n, fr)


def r_hist_lejos(max_dist_m, min_ha=np.inf):
    """Histéresis con holgura: todo «posible», sin fuego y a más de `max_dist_m` de un trozo con «probable»."""
    def f(z):
        tam = z["px"] * float(z["escala_filtros_m"]) ** 2 / 1e4
        return (r_hist(z) & (_dist_m(z, z["dist_probable_px"]) > max_dist_m) & (tam < min_ha))
    return f


for d in (300, 500, 750, 1000, 1500):
    REGLAS[f"histeresis_>{d}m_de_probable"] = r_hist_lejos(d)
    for n in (0.5, 1, 2, 5):
        REGLAS[f"posible_<{n:g}ha_y_>{d}m_de_probable"] = r_hist_lejos(d, n)


def r_union(*reglas):
    def f(z):
        out = np.zeros(z["px"].shape, bool)
        for r in reglas:
            out |= r(z)
        return out
    return f


def r_hist_lejos_guarda(max_dist_m):
    """Como `r_hist_lejos`, pero sin efecto si ningún trozo tiene «probable» (no hay ancla)."""
    base = r_hist_lejos(max_dist_m)

    def f(z):
        return base(z) if (z["probables"] > 0).any() else np.zeros(z["px"].shape, bool)
    return f


for d in (750, 1000, 1500):
    for n in (0.5, 1, 2):
        REGLAS[f"union_>{d}m_de_probable_o_posible_<{n:g}ha"] = r_union(r_hist_lejos_guarda(d), r_tam(n))
    REGLAS[f"union_>{d}m_de_probable_o_posible_<1ha_y_>300m"] = r_union(r_hist_lejos_guarda(d), r_hist_lejos(300, 1))


def medir_regla(z, fuera):
    m = {c: float(_ha(z, z[f"c_{c}"][fuera].sum())) for c in CLASES}
    m["ems_cualquiera"] = float(_ha(z, z["c_ems_cualquiera"][fuera].sum()))
    base = {c: float(_ha(z, z[f"c_{c}"].sum())) for c in CLASES + ("ems_cualquiera",)}
    clase = np.argmax(np.stack([z[f"c_{c}"] for c in CLASES]), axis=0)
    es_error = clase == CLASES.index("error")
    return {
        "quita_ha": m,
        "base_ha": base,
        "quita_real_pct": 100 * m["real"] / base["real"] if base["real"] else 0.0,
        "quita_ems_cualquiera_pct": 100 * m["ems_cualquiera"] / base["ems_cualquiera"] if base["ems_cualquiera"] else 0.0,
        "quita_error_pct": 100 * m["error"] / base["error"] if base["error"] else 0.0,
        "trozos_antes": int(z["px"].size),
        "trozos_despues": int(z["px"].size - fuera.sum()),
        "trozos_error_antes": int(es_error.sum()),
        "trozos_error_despues": int((es_error & ~fuera).sum()),
        "trozos_real_quitados": int((fuera & (clase == 0)).sum()),
    }


def describir(z):
    """Pregunta 1 de R18: los trozos por nivel, tamaño y verdad (clase mayoritaria)."""
    clase = np.argmax(np.stack([z[f"c_{c}"] for c in CLASES]), axis=0)
    ha = z["px"] * float(z["px_m"]) ** 2 / 1e4
    tam = np.digitize(ha, [0.25, 1, 5])
    nombres_tam = ("<0,25 ha", "0,25–1 ha", "1–5 ha", "≥5 ha")
    out = {}
    for nivel, sel in (("todo_posible", z["probables"] == 0), ("con_probable", z["probables"] > 0)):
        for i, nt in enumerate(nombres_tam):
            for j, c in enumerate(CLASES):
                k = sel & (tam == i) & (clase == j)
                if k.any():
                    out.setdefault(nivel, {}).setdefault(nt, {})[c] = {
                        "trozos": int(k.sum()), "ha": round(float(ha[k].sum()), 1),
                        "con_fuego": int((k & z["toca_fuego"]).sum())}
    return out


# Las que el entregable comenta caso a caso; del resto, resultados.json guarda solo el resumen.
DETALLE = ("histeresis_nivel", "posible_<1ha", "histeresis_>1000m_de_probable",
           "union_>1000m_de_probable_o_posible_<1ha", "union_>1000m_de_probable_o_posible_<1ha_y_>300m")


def resumir(por_caso, fechas, sin_escala):
    rows = [v for k, v in por_caso.items() if k.split("_")[0] in fechas and k.endswith("sin-escala") == sin_escala]
    suma = lambda f: sum(f(v) for v in rows)  # noqa: E731
    return {
        "error_quitado_ha": round(suma(lambda v: v["quita_ha"]["error"]), 1),
        "error_base_ha": round(suma(lambda v: v["base_ha"]["error"]), 1),
        "real_quitado_ha": round(suma(lambda v: v["quita_ha"]["real"]), 1),
        "real_base_ha": round(suma(lambda v: v["base_ha"]["real"]), 1),
        "real_quitado_pct_max": round(max(v["quita_real_pct"] for v in rows), 3),
        "trozos": [suma(lambda v: v["trozos_antes"]), suma(lambda v: v["trozos_despues"])],
        "trozos_error": [suma(lambda v: v["trozos_error_antes"]), suma(lambda v: v["trozos_error_despues"])],
    }


def main():
    filas = cargar()
    res = {"reglas": {}, "descripcion": {}}
    for clave, z in filas.items():
        if clave[1] == "png-lineal":
            res["descripcion"]["_".join(clave)] = describir(z)
    for nombre, regla in REGLAS.items():
        por_caso = {"_".join(k): medir_regla(z, regla(z)) for k, z in filas.items()}
        fuera = [v for k, v in por_caso.items() if k.split("_")[0] in FUERA]
        muestra = [v for k, v in por_caso.items() if k.split("_")[0] in MUESTRA]
        peor = max(fuera, key=lambda v: v["quita_real_pct"]) if fuera else None
        peor_k = next(k for k, v in por_caso.items() if v is peor) if peor else None
        res["reglas"][nombre] = {
            "resumen": {f"{g}_{'sin' if se else 'con'}_escala": resumir(por_caso, fechas, se)
                        for g, fechas in (("muestra", MUESTRA), ("fuera", FUERA)) for se in (False, True)},
            "peor_fuera": {"caso": peor_k, "quita_real_pct": peor["quita_real_pct"] if peor else None},
            "cumple_1pct_fuera": all(v["quita_real_pct"] <= 1.0 for v in fuera),
            "muestra_error_quitado_ha": round(sum(v["quita_ha"]["error"] for v in muestra), 1),
            "muestra_real_quitado_ha": round(sum(v["quita_ha"]["real"] for v in muestra), 1),
        }
        if nombre in DETALLE:
            res["reglas"][nombre]["por_caso"] = por_caso
    (AQUI / "resultados.json").write_text(json.dumps(res, ensure_ascii=False, separators=(",", ":")))
    return res, filas


if __name__ == "__main__":
    res, filas = main()
    print(f"{len(filas)} casos")
    for n, r in res["reglas"].items():
        print(f"{n:38s} cumple={r['cumple_1pct_fuera']!s:5s} peor fuera {r['peor_fuera']['quita_real_pct'] or 0:.2f} % "
              f"({r['peor_fuera']['caso']}); muestra: error −{r['muestra_error_quitado_ha']} ha, real −{r['muestra_real_quitado_ha']} ha")
