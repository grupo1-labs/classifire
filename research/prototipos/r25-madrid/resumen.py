"""Tablas en Markdown de un JSON de bateria.py: por fila, por formato y escala, el catálogo de lo que sobra y,
si la batería corrió con una regla, el criterio del 1 % de R05 por fila.

Uso: python3 research/prototipos/r25-madrid/resumen.py [research/prototipos/r25-madrid/resultados.json]
"""

import json
import sys
from collections import defaultdict
from pathlib import Path
from statistics import median

AQUI = Path(__file__).resolve().parent
CRITERIO_PCT = 1.0


def n(x, d=1):
    if x is None:
        return "—"
    return f"{x:,.{d}f}".replace(",", " ").replace(".", ",").replace(" ", ".")


def escala(f):
    return "sin escala" if f["escala_m"] is None else f"{f['escala_m']:g} m"


def tabla(cab, filas):
    print("| " + " | ".join(cab) + " |")
    print("|" + " --- |" * len(cab))
    for f in filas:
        print("| " + " | ".join(f) + " |")
    print()


def main():
    ruta = Path(sys.argv[1]) if len(sys.argv) > 1 else AQUI / "resultados.json"
    d = json.loads(ruta.read_text())
    filas = d["filas"]
    incendio = [f for f in filas if f["papel"] == "incendio" and not f.get("aparte")]
    control = [f for f in filas if f["papel"] == "control" and not f.get("aparte")]

    print("### Por incendio, frente a la referencia\n")
    tabla(["Fila", "Ref.", "Ref. ha", "IoU", "CE %", "OE %", "Error área %", "Sobra ≤40 m ha", "Sobra >40 m ha",
           "Falta ha", "Fuego lejos px", "s"],
          [[f["clave"] + (f" ({f['aparte']})" if f.get("aparte") else ""), f["referencia"], n(f["referencia_ha"], 0), n(f["iou"], 3), n(f["ce"] and 100 * f["ce"]),
            n(f["oe"] and 100 * f["oe"]), n(f["error_area_pct"]), n(f["sobra_borde_ha"]), n(f["sobra_lejos_ha"]),
            n(f["falta_ha"]), str(f["fuego"]["lejos_px"]), n(f["segundos_carga_y_detectores"], 2)]
           for f in filas if f["papel"] == "incendio"])

    print("### Fuego activo (filas con fuego o con llamas de EMS)\n")
    tabla(["Fila", "Fuego px", "En la referencia px", "Lejos px (trozos)", "Llamas de EMS a 40 m"],
          [[f["clave"] + (f" ({f['aparte']})" if f.get("aparte") else ""), str(f["fuego"]["px"]),
            str(f["fuego"]["en_referencia_px"]), f"{f['fuego']['lejos_px']} ({f['fuego']['lejos_trozos']})",
            f"{f['fuego']['llamas_ems']['vistas_40m']} de {f['fuego']['llamas_ems']['n']}" if "llamas_ems" in f["fuego"] else "—"]
           for f in filas if f["fuego"]["px"] or "llamas_ems" in f["fuego"]])

    print("### Controles de antes del incendio\n")
    tabla(["Fila", "Detectado ha", "Trozos", "Probable %", "<1 ha (trozos %)", "Fuego px"],
          [[f["clave"] + (f" ({f['aparte']})" if f.get("aparte") else ""), n(f["detectado_ha"]),
            str(f["catalogo"].get("trozos", 0)),
            n(f["catalogo"].get("probable_pct")), n(f["catalogo"].get("menos_de_1ha", {}).get("trozos_pct")),
            str(f["fuego"]["px"])] for f in filas if f["papel"] == "control"])

    print("### Por formato y escala (escenas con incendio, sin las de `aparte`)\n")
    grupos = defaultdict(list)
    for f in incendio:
        grupos[(f["formato"], escala(f))].append(f)
    tabla(["Formato", "Escala", "Filas", "IoU mediana", "CE % mediana", "OE % mediana", "Sobra >40 m ha (suma)",
           "Controles ha (suma)", "Fuego lejos px (suma)"],
          [[k[0], k[1], str(len(g)), n(median(f["iou"] for f in g if f["iou"] is not None), 3),
            n(median(100 * f["ce"] for f in g if f["ce"] is not None)),
            n(median(100 * f["oe"] for f in g if f["oe"] is not None)),
            n(sum(f["sobra_lejos_ha"] for f in g)),
            n(sum(c["detectado_ha"] for c in control if (c["formato"], escala(c)) == k)),
            str(sum(f["fuego"]["lejos_px"] for f in g))] for k, g in sorted(grupos.items())])

    print("### Qué sobra a más de 40 m (ha), por tipo; png-lineal a 20 m\n")
    sel = [f for f in filas if f["formato"] == "png-lineal" and f["escala_m"] == 20 and not f.get("aparte")]
    tipos = sorted({t for f in sel for t in f["catalogo"].get("por_tipo_ha", {})})
    tabla(["Fila", *tipos, "Total", "Probable %", "Trozos <1 ha %"],
          [[f["clave"].rsplit("/", 1)[0] + f" ({f['papel']})",
            *[n(f["catalogo"].get("por_tipo_ha", {}).get(t, 0)) for t in tipos], n(f["catalogo"].get("ha", 0)),
            n(f["catalogo"].get("probable_pct")), n(f["catalogo"].get("menos_de_1ha", {}).get("trozos_pct"))]
           for f in sel])
    tot = defaultdict(float)
    for f in sel:
        for t, v in f["catalogo"].get("por_tipo_ha", {}).items():
            tot[t] += v
    total = sum(tot.values())
    print("Suma: " + "; ".join(f"{t} {n(v)} ha ({n(100 * v / total)} %)" for t, v in sorted(tot.items(), key=lambda x: -x[1])))
    print()

    if d.get("effis_frente_a_ems"):
        print("### EFFIS frente a EMS de la misma adquisición (dominio de EMS)\n")
        tabla(["Escena", "EMS ha", "EFFIS ha", "IoU", "EFFIS fuera de EMS ha", "EMS fuera de EFFIS ha"],
              [[k, n(v["ems_ha"]), n(v["effis_ha"]), n(v["iou"], 3), n(v["effis_fuera_de_ems_ha"]),
                n(v["ems_fuera_de_effis_ha"])] for k, v in d["effis_frente_a_ems"].items()])

    if d.get("regla"):
        print(f"### Regla {d['regla']}\n")
        con = [f for f in filas if "regla" in f]
        criterio = [f for f in con if f.get("aparte") != "nubes"]  # la escena con nubes no juzga la regla
        pct = lambda f: f["regla"]["referencia_perdida_pct"] or 0.0  # noqa: E731
        grupos = defaultdict(list)
        for f in criterio:
            grupos[(f.get("muestra") or "—", f["formato"], escala(f))].append(f)
        tabla(["Muestra", "Formato", "Escala", "Sobra quitada ha (incendio)", "…a >40 m ha", "Quitado en controles ha",
               "Fuera del dominio quitado ha", "Sobra añadida ha", "Ref. perdida ha", "Peor fila: ref. perdida %", "Filas que no cumplen el 1 %"],
              [[k[0], k[1], k[2], n(sum(f["regla"]["sobra_quitada_ha"] for f in g if f["papel"] == "incendio")),
                n(sum(f["regla"]["sobra_lejos_quitada_ha"] for f in g if f["papel"] == "incendio")),
                n(sum(f["regla"]["sobra_quitada_ha"] for f in g if f["papel"] == "control")),
                n(sum(f["regla"]["fuera_del_dominio_quitada_ha"] for f in g)),
                n(sum(f["regla"]["sobra_anadida_ha"] for f in g)), n(sum(f["regla"]["referencia_perdida_ha"] for f in g)),
                n(max(pct(f) for f in g), 2), str(sum(pct(f) > CRITERIO_PCT for f in g))]
               for k, g in sorted(grupos.items())])
        malas = [f for f in criterio if pct(f) > CRITERIO_PCT]
        if malas:
            tabla(["Fila que no cumple", "Ref. perdida ha", "Ref. perdida %"],
                  [[f["clave"], n(f["regla"]["referencia_perdida_ha"]), n(pct(f), 2)] for f in malas])
        con_fuego = [f for f in con if "fuego" in f["regla"]]
        if con_fuego:
            llamas = lambda x: (f"{x['llamas_ems']['vistas_40m']} de {x['llamas_ems']['n']}"  # noqa: E731
                                if "llamas_ems" in x else "—")
            tabla(["Fila", "Fuego px: hoy → regla", "Lejos px: hoy → regla", "Llamas de EMS: hoy → regla"],
                  [[f["clave"], f"{f['fuego']['px']} → {f['regla']['fuego']['px']}",
                    f"{f['fuego']['lejos_px']} → {f['regla']['fuego']['lejos_px']}",
                    f"{llamas(f['fuego'])} → {llamas(f['regla']['fuego'])}"]
                   for f in con_fuego if f["fuego"]["px"] or f["regla"]["fuego"]["px"] or "llamas_ems" in f["fuego"]])
        nubes = [f for f in con if f.get("aparte") == "nubes"]
        quitado = sum(f["regla"]["sobra_quitada_ha"] for f in criterio)
        control_q = sum(f["regla"]["sobra_quitada_ha"] for f in criterio if f["papel"] == "control")
        print(f"Sin la escena con nubes: quita {n(quitado)} ha de lo que sobra ({n(control_q)} en los controles) y "
              f"pierde {n(sum(f['regla']['referencia_perdida_ha'] for f in criterio))} ha de referencia. "
              + (f"No cumple el 1 % en {len(malas)} de {len(criterio)} filas." if malas
                 else f"Cumple el 1 % en las {len(criterio)} filas.")
              + (f" Con nubes (aparte): peor fila {n(max(pct(f) for f in nubes), 2)} %." if nubes else ""))
        fuera = [f for f in criterio if f.get("muestra") == "fuera de muestra"]
        if fuera:
            malas_fuera = [f["clave"] for f in fuera if pct(f) > CRITERIO_PCT]
            print(f"Fuera de muestra: peor fila {n(max(pct(f) for f in fuera), 2)} %; "
                  + (f"no cumplen {len(malas_fuera)} de {len(fuera)}." if malas_fuera else f"cumplen las {len(fuera)}."))


if __name__ == "__main__":
    main()
