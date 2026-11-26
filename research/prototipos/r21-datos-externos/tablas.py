"""R21: las tablas del entregable desde resultados.json (no mide nada).

Uso (desde la raíz del repo): python3 research/prototipos/r21-datos-externos/tablas.py
Termina con código 1 si alguna regla recomendada pierde más del 1 % del quemado de referencia fuera de muestra.
"""

import json
import sys
from pathlib import Path

RES = json.loads((Path(__file__).resolve().parent / "resultados.json").read_text())
FORMATOS = ("png-lineal", "cb-por-defecto", "jpg", "cb-por-defecto-60m")
ESCENAS = ("16jul", "24jul", "26jul", "29jul", "02ago", "08ago", "tc13ago")
RECOMENDADAS = ("cicatriz_effis_holgura_0m", "agua_gsw_10", "cicatriz_0m_y_gsw_10")
GRUPOS = {  # etiqueta del catálogo -> fuente que la nombra
    "cicatriz de un año anterior (EFFIS)": "EFFIS, años anteriores",
    "otro incendio de este año (EFFIS)": "EFFIS, otro incendio de este año",
    "perímetro EFFIS del propio incendio (fuera de la referencia)": "EFFIS, el propio incendio",
    "foco térmico de los 30 días previos": "Focos, 30 días previos",
    "foco térmico de un año anterior": "Focos, años anteriores",
    "agua (GSW ≥ 50 % de los meses)": "GSW, agua",
    "orilla o vaso de embalse (GSW 1-49 % de los meses)": "GSW, orilla",
}


def f1(x):
    return "—" if x is None else f"{x:,.1f}".replace(",", " ").replace(".", ",")


def f3(x):
    return "—" if x is None else f"{x:.3f}".replace(".", ",")


def catalogo(clave_cat="sobrante_por_etiqueta", formato="png-lineal", dominio=False):
    cols = [e for e in ESCENAS if e in RES and formato in RES[e] and (not dominio or "dominio" in RES[e][formato])]
    filas = list(GRUPOS.values()) + ["Sin nombre externo (WorldCover: pasto)", "Sin nombre externo (resto)"]
    tabla = {f: {} for f in filas}
    tot = {}
    for e in cols:
        r = RES[e][formato]
        cat = r["dominio"]["por_etiqueta"] if dominio else r[clave_cat]
        tot[e] = sum(cat.values())
        for k, v in cat.items():
            fila = GRUPOS.get(k) or ("Sin nombre externo (WorldCover: pasto)" if k.endswith(": pasto") else "Sin nombre externo (resto)")
            tabla[fila][e] = tabla[fila].get(e, 0) + v
    print("| Fuente (ha / %) | " + " | ".join(cols) + " |")
    print("| --- |" + " --- |" * len(cols))
    for f in filas:
        print(f"| {f} | " + " | ".join(f"{f1(tabla[f].get(e, 0))} / {round(100 * tabla[f].get(e, 0) / tot[e]) if tot[e] else 0}"
                                      for e in cols) + " |")
    print("| **Total** | " + " | ".join(f1(tot[e]) for e in cols) + " |")
    nombrado = {e: sum(tabla[f].get(e, 0) for f in GRUPOS.values()) for e in cols}
    print("| **Nombrado por alguna fuente, %** | " + " | ".join(
        str(round(100 * nombrado[e] / tot[e])) if tot[e] else "—" for e in cols) + " |")


def reglas(nombres):
    print("| Regla | Escena | Muestra | Formato | Sobrante ha | Quita del sobrante ha | Sobrante del dominio ha | "
          "Quita del dominio ha | Referencia detectada ha | Pierde ha | Pierde % |")
    print("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    peor = {}
    for n in nombres:
        for e in ESCENAS:
            for fm in FORMATOS:
                r = RES.get(e, {}).get(fm)
                if not r:
                    continue
                x = r["reglas"][n]
                dom = r.get("dominio", {}).get("sobrante_lejos_del_borde_ha")
                print(f"| `{n}` | {e} | {r['muestra']} | {fm} | {f1(r['sobrante_ha'])} | {f1(x['sobrante_quitado_ha'])} | "
                      f"{f1(dom)} | {f1(x['sobrante_dominio_quitado_ha'])} | {f1(r['referencia_detectada_ha'])} | "
                      f"{f1(x['referencia_perdida_ha'])} | {f3(x['referencia_perdida_pct'])} |")
                if r["muestra"] == "fuera de muestra" and x["referencia_perdida_pct"] is not None:
                    peor[n] = max(peor.get(n, 0), x["referencia_perdida_pct"])
    return peor


def resumen():
    """Una fila por regla: sobrante quitado y pérdida máxima, en muestra y fuera, sumando los formatos."""
    nombres = list(next(iter(next(iter(RES.values())).values()))["reglas"])
    print("| Regla | Quita del sobrante en muestra ha (suma de escenas, rango de formatos) | Quita del dominio 24/26 jul ha | "
          "Quita del sobrante fuera de muestra ha | Peor pérdida fuera de muestra % | Peor pérdida en muestra % |")
    print("| --- | --- | --- | --- | --- | --- |")
    for n in nombres:
        acc = {}
        for fm in FORMATOS:
            a = {"in": 0, "dom": 0, "out": 0, "pin": 0, "pout": 0}
            for e in ESCENAS:
                r = RES.get(e, {}).get(fm)
                if not r:
                    continue
                x = r["reglas"][n]
                k = "in" if r["muestra"] == "en muestra" else "out"
                a[k] += x["sobrante_quitado_ha"]
                a["dom"] += x["sobrante_dominio_quitado_ha"] or 0
                a["p" + k] = max(a["p" + k], x["referencia_perdida_pct"] or 0)
            acc[fm] = a
        rng = lambda k: f"{f1(min(a[k] for a in acc.values()))}–{f1(max(a[k] for a in acc.values()))}"
        print(f"| `{n}` | {rng('in')} | {rng('dom')} | {rng('out')} | {f3(max(a['pout'] for a in acc.values()))} | "
              f"{f3(max(a['pin'] for a in acc.values()))} |")


def fuego():
    print("| Escena | Formato | Fuego ha | Fuego fuera de la referencia ha | …con foco del mismo día a ≤ 1 km | "
          "…en perímetro EFFIS de este año | Fuego total con foco del mismo día, % |")
    print("| --- | --- | --- | --- | --- | --- | --- |")
    for e in ESCENAS:
        for fm in FORMATOS:
            r = RES.get(e, {}).get(fm)
            if r:
                x = r["fuego_fuera"]
                print(f"| {e} | {fm} | {f1(r['fuego_ha'])} | {f1(x['ha'])} | {f1(x['con_foco_mismo_dia_a_1km_ha'])} | "
                      f"{f1(x['en_perimetro_effis_de_este_anio_ha'])} | {f1(r['fuego_total_con_foco_mismo_dia_a_1km_pct'])} |")


def exportaciones():
    """Las exportaciones reales de Copernicus Browser del 24 jul (malla y escala de su caso.json)."""
    if "24jul-cb" not in RES:
        return
    print("| Exportación | Escala m | Sobrante ha | Nombrado % | Dominio lejos del borde ha | Regla | Quita del sobrante ha | "
          "Quita del dominio ha | Pierde ha | Pierde % |")
    print("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for fm, r in RES["24jul-cb"].items():
        tot = sum(r["sobrante_por_etiqueta"].values())
        nom = sum(v for k, v in r["sobrante_por_etiqueta"].items() if not k.startswith("sin nombre"))
        for n in RECOMENDADAS + ("cicatriz_effis_sin_guarda",):
            x = r["reglas"][n]
            print(f"| {fm} | {f1(r['escala_m'])} | {f1(r['sobrante_ha'])} | {round(100 * nom / tot) if tot else '—'} | "
                  f"{f1(r['dominio']['sobrante_lejos_del_borde_ha'])} | `{n}` | {f1(x['sobrante_quitado_ha'])} | "
                  f"{f1(x['sobrante_dominio_quitado_ha'])} | {f1(x['referencia_perdida_ha'])} | {f3(x['referencia_perdida_pct'])} |")


if __name__ == "__main__":
    for fm in FORMATOS:
        print(f"\n### Sobrante fuera de la referencia por fuente, {fm}\n")
        catalogo(formato=fm)
    print("\n### Sobrante dentro del dominio de EMS (24 y 26 jul), a más de 40 m del borde, png-lineal\n")
    catalogo(formato="png-lineal", dominio=True)
    print("\n### Por componente, png-lineal\n")
    catalogo("sobrante_por_etiqueta_por_componente")
    print("\n### Resumen de reglas\n")
    resumen()
    print("\n### Reglas recomendadas, detalle\n")
    peor = reglas(RECOMENDADAS)
    print("\n### Exportaciones reales del 24 jul\n")
    exportaciones()
    print("\n### Fuego activo\n")
    fuego()
    malas = {n: p for n, p in peor.items() if p > 1}
    print("\nPeor pérdida fuera de muestra:", peor)
    sys.exit(1 if malas else 0)
