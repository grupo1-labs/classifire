"""Las tablas de research/teledeteccion/trampas-sin-incendio.md, desde los JSON de la batería y de medir_sierra.

Uso (desde la raíz): python3 research/prototipos/r22-trampas/tablas.py [regla[,regla…]] [sierra.<…>.json] [--julio]
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

D = Path("data/external/r22-trampas")
sys.path.insert(0, str(Path(__file__).parent))
from sitios import SITIOS  # noqa: E402

CORTO = {"png-lineal": "png", "cb-por-defecto": "cb", "cb-por-defecto-jpg": "cb-jpg", "cb-por-defecto-60m": "cb-60m",
         "cb-por-defecto-60m-jpg": "cb-60m-jpg", "bandas": "bandas"}
NIVEL = {"high": "alto", "nominal": "medio", "low": "bajo"}  # los del fuego activo (R11)


def n(x, d=1):
    return f"{x:,.{d}f}".replace(",", " ").replace(".", ",").replace(" ", ".")


def catalogo():
    F = json.load(open(D / "bateria.json"))
    por = defaultdict(dict)
    for f in F:
        por[f["sitio"]][(f["caso"], f["escala"])] = f
    cols = [("png-lineal", None), ("png-lineal", 20.0), ("cb-por-defecto", 20.0), ("cb-por-defecto-jpg", None),
            ("cb-por-defecto-jpg", 20.0), ("cb-por-defecto-60m", 60.0), ("bandas", 20.0)]
    cab = [f"{CORTO[c]}{'' if e else ' s/e'}" for c, e in cols]
    print("Área quemada (ha / trozos):\n")
    print("| Sitio | " + " | ".join(cab) + " | % posible (png 20 m) | % trozos < 1 ha | Clase principal (WorldCover) |")
    print("| --- " * (len(cols) + 4) + "|")
    for s in SITIOS:
        g = por[s]
        q = g[("png-lineal", 20.0)]["quemado"]
        niv = q["niveles"]  # en el área quemada, high = probable y nominal = posible
        tot = sum(niv.values()) or 1
        clase = ", ".join(f"{k} {n(v / q['ha'] * 100, 0)} %" for k, v in list(q["worldcover"].items())[:2]) if q["ha"] else "—"
        print(f"| {s} | " + " | ".join(f"{n(g[k]['quemado']['ha'], 0)} / {g[k]['quemado']['trozos_n']}" for k in cols)
              + f" | {n(niv.get('nominal', 0) / tot * 100, 0)} | {n(q['trozos_menos_1ha'] / max(q['trozos_n'], 1) * 100, 0)} | {clase} |")
    print("\nFuego activo (ha / trozos; niveles):\n")
    print("| Sitio | " + " | ".join(cab) + " |")
    print("| --- " * (len(cols) + 1) + "|")
    for s in SITIOS:
        g = por[s]
        celdas = []
        for k in cols:
            fu = g[k]["fuego"]
            niv = ", ".join(f"{NIVEL.get(a, a)} {b}" for a, b in fu["niveles"].items())
            celdas.append(f"{n(fu['ha'], 2)} / {fu['trozos_n']}" + (f" ({niv} px)" if fu["ha"] else ""))
        if any(g[k]["fuego"]["ha"] for k in cols):
            print(f"| {s} | " + " | ".join(celdas) + " |")


def regla_trampas(nombres, conjunto=""):
    print("\nLo que quita cada regla en los sitios trampa (ha de área quemada, suma de los 15 sitios):\n")
    cols = [("png-lineal", None), ("png-lineal", 20.0), ("cb-por-defecto", None), ("cb-por-defecto", 20.0),
            ("cb-por-defecto-jpg", None), ("cb-por-defecto-jpg", 20.0), ("cb-por-defecto-60m", 60.0),
            ("cb-por-defecto-60m-jpg", 60.0), ("bandas", 20.0)]
    hay = {(f["caso"], f["escala"]) for f in json.load(open(D / f"bateria{conjunto}.{nombres[0]}.json"))}
    cols = [k for k in cols if k in hay]  # los lotes antiguos no traen el JPEG a 60 m
    print("| Regla | " + " | ".join(f"{CORTO[c]}{'' if e else ' s/e'}" for c, e in cols) + " |")
    print("| --- " * (len(cols) + 1) + "|")
    base = None
    for r in nombres:
        F = json.load(open(D / f"bateria{conjunto}.{r}.json"))
        t = defaultdict(lambda: [0.0, 0.0])
        for f in F:
            t[(f["caso"], f["escala"])][0] += f["quemado"]["ha"]
            t[(f["caso"], f["escala"])][1] += f["regla"]["quemado_ha"]
        if base is None:
            print("| (sin regla) | " + " | ".join(n(t[k][0], 0) for k in cols) + " |")
            base = t
        print(f"| `{r}` | " + " | ".join(f"{n(t[k][1], 0)} (−{n((1 - t[k][1] / t[k][0]) * 100, 0)} %)" for k in cols) + " |")


def regla_por_sitio(r):
    F = json.load(open(D / f"bateria.{r}.json"))
    print(f"\nPor sitio con `{r}`, png-lineal a 20 m (ha antes → después):\n")
    print("| Sitio | Antes | Después |")
    print("| --- | --- | --- |")
    for f in F:
        if f["caso"] == "png-lineal" and f["escala"] == 20.0:
            print(f"| {f['sitio']} | {n(f['quemado']['ha'], 0)} | {n(f['regla']['quemado_ha'], 0)} |")


def sierra(archivo):
    F = json.load(open(D / archivo))
    reglas = list(dict.fromkeys(f["regla"] for f in F))
    print("\nEn el incendio (ha de FP quitadas / % del quemado de referencia perdido; s/e = sin escala):\n")
    claves = list(dict.fromkeys((f["fecha"], f["muestra"]) for f in F))
    for r in reglas:
        print(f"\n`{r}`:\n")
        cols = list(dict.fromkeys((f["caso"], f["escala"]) for f in F))
        print("| Fecha | " + " | ".join(f"{CORTO[c]}{'' if e else ' s/e'}" for c, e in cols) + " |")
        print("| --- " * (len(cols) + 1) + "|")
        for fecha, muestra in claves:
            g = {(f["caso"], f["escala"]): f for f in F if f["regla"] == r and f["fecha"] == fecha}
            print(f"| {fecha} ({muestra}) | " + " | ".join(
                f"{n(g[k]['fp_quitado_ha'], 0)} / {n(g[k]['ref_perdido_pct'], 2)} %" if k in g else "—" for k in cols) + " |")
        fuera = [f for f in F if f["regla"] == r and f["muestra"] == "fuera"]
        peor = max(fuera, key=lambda f: f["ref_perdido_pct"])
        print(f"\nPeor fuera de muestra: {peor['fecha']} {peor['caso']} {peor['escala'] or 's/e'}, "
              f"{n(peor['ref_perdido_pct'], 2)} % ({n(peor['ref_perdido_ha'], 1)} ha).")


if __name__ == "__main__":
    julio = "--julio" in sys.argv
    args = [a for a in sys.argv[1:] if a != "--julio"]
    nombres = args[0].split(",") if args else ["trozo_sin_carbon_semilla_cerca"]
    catalogo()
    regla_trampas(nombres, ".julio" if julio else "")
    for r in nombres:
        regla_por_sitio(r)
    if len(args) > 1:
        sierra(args[1])
