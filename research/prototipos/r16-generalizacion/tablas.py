"""Tablas en Markdown de R16 a partir de los resultados de `medir.py` (uno o varios JSON, que se juntan).

Uso, desde la raíz del repo:
    python3 research/prototipos/r16-generalizacion/tablas.py resultados.json [más.json …] [--largo] > tablas.md
(--largo: también cada regla fila a fila. Los totales de las reglas son solo fuera de muestra.)
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from incendios import INCENDIOS  # noqa: E402

REAL = ("mismo incendio fuera del dominio", "quemado reciente que EMS no delimita", "cicatriz vieja (EFFIS)",
        "cicatriz de este año, ya en el control (EFFIS)", "cicatriz sin EFFIS, ya en el control (mayoría probable)")
DUDOSO = "quemado de EFFIS de este año, sin fecha (dudoso)"
ANTIGUO = {"cicatriz de este año anterior al control": DUDOSO}  # el nombre de la primera pasada


def tipo(k):
    return "real, ajeno" if k in REAL else "dudoso" if k == DUDOSO else "error nuestro"


def normalizar(filas):
    for x in filas:
        for z, cats in x["sobra"].items():
            x["sobra"][z] = {ANTIGUO.get(k, k): v for k, v in cats.items()}
        for t in x["trozos"]:
            t["explicacion"] = ANTIGUO.get(t["explicacion"], t["explicacion"])
    return filas


def n(x, d=1):
    if x is None:
        return "—"
    return f"{x:,.{d}f}".replace(",", " ").replace(".", ",").replace(" ", ".")


def esc(e):
    return "sin escala" if e is None else f"{e:g} m"


def partir(sobra):
    """(real, nuestro, dudoso) en ha de un diccionario explicación -> cifras."""
    real = sum(v["ha"] for k, v in sobra.items() if k in REAL)
    dudoso = sum(v["ha"] for k, v in sobra.items() if k == DUDOSO)
    return real, sum(v["ha"] for v in sobra.values()) - real - dudoso, dudoso


def main():
    filas = normalizar([x for p in sys.argv[1:] if p.endswith(".json") for x in json.loads(Path(p).read_text())])
    by = {(x["incendio"], x["dia"], x["caso"], x["escala"]): x for x in filas}
    meta = {f["id"]: f for f in INCENDIOS}
    ids = [f["id"] for f in INCENDIOS if any(k[0] == f["id"] for k in by)]

    print("### Por incendio (png-lineal, sin escala, como el jueves)\n")
    print("Sobrante: real, ajeno / error nuestro / dudoso, en ha. En el dominio de EMS, a más de 40 m de su borde; "
          "fuera del dominio, todo; en el control, todo lo marcado.\n")
    print("| Incendio | EMS | Fecha | Paisaje | EMS ha | IoU | CE | OE | Error de área | Sobra en el dominio "
          "| Sobra fuera del dominio | Control: marcado (real / nuestro / dudoso) |")
    print("|" + " --- |" * 12)
    tri = lambda s: " / ".join(n(v, 0) for v in partir(s))  # noqa: E731
    for i in ids:
        f, e, c = meta[i], by.get((i, "evento", "png-lineal", None)), by.get((i, "control", "png-lineal", None))
        if not e:
            continue
        pct = lambda v: "—" if v is None else f"{n(100 * v)} %"  # noqa: E731
        print(f"| {i} | {f['ems']} {'+'.join(f['productos'])} | {f['fecha']} | {f['paisaje']} | {n(e['a_ref_ha'], 0)} | "
              f"{n(e['iou'], 3)} | {pct(e['ce'])} | {pct(e['oe'])} | {n(e['area_err_pct'])} % | {tri(e['sobra']['dominio'])} | "
              f"{tri(e['sobra']['fuera'])} | {n(c['quemado_ha'], 0) + ' (' + tri(c['sobra']['todo']) + ')' if c else '—'} |")

    print("\n### Lo que falta: el quemado de EMS que no marcamos, por causa (png-lineal, sin escala; ha)\n")
    causas = next((list(by[k]["falta_desglose"]) for k in by if "falta_desglose" in by[k]), [])
    if causas:
        print("| Incendio | Falta (ha) | " + " | ".join(causas) + " |")
        print("|" + " --- |" * (len(causas) + 2))
        for i in ids:
            e = by.get((i, "evento", "png-lineal", None))
            if e and "falta_desglose" in e:
                print(f"| {i} | {n(e['falta_ha'], 0)} | " + " | ".join(n(e["falta_desglose"][k], 0) for k in causas) + " |")

    print("\n### Fuego activo: llamas de EMS halladas a 40 m y fuego a más de 100 m de lo quemado de EMS\n")
    fcasos = ("png-lineal", "cb-por-defecto", "cb-por-defecto-jpg", "cb-por-defecto-60m")
    print("| Incendio | Llamas de EMS | " + " | ".join(f"{c}: llamas halladas / px lejos (control)" for c in fcasos) + " |")
    print("|" + " --- |" * (len(fcasos) + 2))
    for i in ids:
        cel, nll = [], "—"
        for c in fcasos:
            e, ct = by.get((i, "evento", c, None)), by.get((i, "control", c, None))
            if not e:
                cel.append("—")
                continue
            nll = e["llamas_ems"] or "—"
            hall = "—" if not e["llamas_ems"] else str(round(e["recall_llamas_40m"] * e["llamas_ems"]))
            cel.append(f"{hall} / {e['fuego_lejos_ems_px']} ({ct['fuego_lejos_ems_px'] if ct else '—'})")
        print(f"| {i} | {nll} | " + " | ".join(cel) + " |")

    print("\n### IoU y error de área por formato y escala\n")
    casos = sorted({(k[2], k[3]) for k in by if k[1] == "evento"}, key=lambda x: (x[0], x[1] or 0))
    print("| Incendio | " + " | ".join(f"{c} {esc(s)}" for c, s in casos) + " |")
    print("|" + " --- |" * (len(casos) + 1))
    for i in ids:
        cel = []
        for c, s in casos:
            e = by.get((i, "evento", c, s))
            cel.append("—" if not e else f"{n(e['iou'], 2)} / {n(e['area_err_pct'], 0)} %")
        print(f"| {i} | " + " | ".join(cel) + " |")
    print("\n(IoU / error de área)\n")

    print("### Área marcada en el control, por formato y escala (ha; de ellas, error nuestro)\n")
    print("| Incendio | " + " | ".join(f"{c} {esc(s)}" for c, s in casos) + " |")
    print("|" + " --- |" * (len(casos) + 1))
    for i in ids:
        cel = []
        for c, s in casos:
            x = by.get((i, "control", c, s))
            cel.append("—" if not x else f"{n(x['quemado_ha'], 0)} ({n(partir(x['sobra']['todo'])[1], 0)})")
        print(f"| {i} | " + " | ".join(cel) + " |")

    print("\n### Catálogo de lo que sobra (png-lineal, sin escala), todos los incendios fuera de muestra\n")
    ids_fuera = [i for i in ids if not meta[i].get("en_muestra")]
    for dia, zonas in (("evento", ("dominio", "fuera")), ("control", ("todo",))):
        acc = defaultdict(lambda: defaultdict(float))
        tot = 0.0
        for i in ids_fuera:
            x = by.get((i, dia, "png-lineal", None))
            if not x:
                continue
            for z in zonas:
                for k, v in x["sobra"][z].items():
                    a = acc[k]
                    a["ha"] += v["ha"]
                    a["trozos"] += v["trozos"]
                    a["posible"] += v["px_posible"]
                    a["px"] += v["px"]
                    a["menos1"] += v["ha_trozos_menos_1ha"]
                    a[f"ha_{i}"] += v["ha"]
                    tot += v["ha"]
        titulo = {"evento": "Día de EMS, en el dominio a más de 40 m del borde y fuera del dominio",
                  "control": "Control (todo lo marcado)"}[dia]
        print(f"**{titulo}.** Total {n(tot, 0)} ha.\n")
        print("| Explicación | Tipo | ha | % | Trozos | % «posible» | ha en trozos < 1 ha | " +
              " | ".join(ids_fuera) + " |")
        print("|" + " --- |" * (7 + len(ids_fuera)))
        for k, a in sorted(acc.items(), key=lambda kv: -kv[1]["ha"]):
            print(f"| {k} | {tipo(k)} | {n(a['ha'], 0)} | {n(100 * a['ha'] / tot)} | "
                  f"{int(a['trozos'])} | {n(100 * a['posible'] / max(a['px'], 1), 0)} | {n(a['menos1'], 0)} | " +
                  " | ".join(n(a[f'ha_{i}'], 0) for i in ids_fuera) + " |")
        print()

    for x in filas:  # la primera pasada guardaba una sola regla en "regla"
        if "regla" in x:
            x.setdefault("reglas", {})["reglas:quitar_trozos_pequenos_posibles"] = x.pop("regla")
    nombres = sorted({k for x in filas for k in x.get("reglas", {})})
    largo = "--largo" in sys.argv
    compactos = [c for c in (("png-lineal", None), ("png-lineal", 20.0), ("cb-por-defecto", None),
                             ("cb-por-defecto-jpg", None), ("cb-por-defecto-60m", 60.0)) if c in casos]
    for nombre in nombres:
        print(f"### Regla `{nombre}`\n")
        tot = defaultdict(float)
        for i in ids:
            for c, s in casos:
                e, ct = by.get((i, "evento", c, s)), by.get((i, "control", c, s))
                if not e or nombre not in e.get("reglas", {}) or meta[i].get("en_muestra"):
                    continue
                r, rc = e["reglas"][nombre], (ct or {}).get("reglas", {}).get(nombre)
                tot["fp"] += r["fp_quitado_dominio_ha"] + r["fp_quitado_fuera_ha"]
                tot["ems"] += r["ems_perdido_ha"]
                tot["ems_total"] += e["a_ref_ha"]
                tot["ctl"] += rc["quitado_ha"] if rc else 0
                tot["filas"] += 1
                tot["max_pct"] = max(tot["max_pct"], r["ems_perdido_pct"])
        print(f"Fuera de muestra ({int(tot['filas'])} filas): quita {n(tot['fp'], 0)} ha de sobrante el día de EMS y "
              f"{n(tot['ctl'], 0)} ha en los controles; pierde {n(tot['ems'], 0)} ha de quemado de EMS "
              f"({n(100 * tot['ems'] / max(tot['ems_total'], 1), 2)} %; el peor caso, {n(tot['max_pct'], 2)} %).\n")
        print("Por celda: sobrante quitado el día de EMS (ha) / quemado de EMS perdido (%) / quitado en el control (ha).\n")
        print("| Incendio | " + " | ".join(f"{c} {esc(s)}" for c, s in compactos) + " |")
        print("|" + " --- |" * (len(compactos) + 1))
        for i in ids:
            cel = []
            for c, s in compactos:
                e, ct = by.get((i, "evento", c, s)), by.get((i, "control", c, s))
                if not e or nombre not in e.get("reglas", {}):
                    cel.append("—")
                    continue
                r, rc = e["reglas"][nombre], (ct or {}).get("reglas", {}).get(nombre)
                cel.append(f"{n(r['fp_quitado_dominio_ha'] + r['fp_quitado_fuera_ha'], 0)} / {n(r['ems_perdido_pct'], 2)} % / "
                           f"{n(rc['quitado_ha'], 0) if rc else '—'}")
            print(f"| {i}{' (en muestra)' if meta[i].get('en_muestra') else ''} | " + " | ".join(cel) + " |")
        print()
        if not largo:
            continue
        print("| Incendio | Caso | Escala | FP quitado en el dominio (ha) | FP quitado fuera (ha) | Quemado de EMS perdido (ha / %) "
              "| Llamas perdidas | IoU antes → después | Control: quitado (ha) |")
        print("|" + " --- |" * 9)
        for i in ids:
            for c, s in casos:
                e, ct = by.get((i, "evento", c, s)), by.get((i, "control", c, s))
                if not e or nombre not in e.get("reglas", {}):
                    continue
                r, rc = e["reglas"][nombre], (ct or {}).get("reglas", {}).get(nombre)
                print(f"| {i} | {c} | {esc(s)} | {n(r['fp_quitado_dominio_ha'], 0)} | {n(r['fp_quitado_fuera_ha'], 0)} | "
                      f"{n(r['ems_perdido_ha'], 1)} / {n(r['ems_perdido_pct'], 2)} % | {r['llamas_perdidas']} | "
                      f"{n(e['iou'], 3)} → {n(r['iou_tras'], 3)} | {n(rc['quitado_ha'], 0) if rc else '—'} |")
        print()

if __name__ == "__main__":
    main()
