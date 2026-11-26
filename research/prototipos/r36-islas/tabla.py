"""Las tablas de `research/teledeteccion/islas-sin-quemar.md`, de los JSON de `resultados/`.

Uso: python3 research/prototipos/r36-islas/tabla.py
"""

import json
from pathlib import Path

R = Path(__file__).resolve().parent / "resultados"
OFICIALES = ("madrid-avila", "la-mierla-guadalajara", "niebla-huelva")
NOMBRE = {
    "madrid-avila": "Ávila-Madrid",
    "la-mierla-guadalajara": "La Mierla",
    "niebla-huelva": "Niebla",
    "sierra-oeste-2026-07-24": "Sierra Oeste 24 jul (PNG, 20 m)",
    "fermoselle-2026-08-01": "Fermoselle 1 ago (PNG, 20 m)",
    "effis-561098-12m": "Los Gallardos (JPEG, 12 m)",
    "effis-561098-24m": "Los Gallardos (JPEG, 24 m)",
    "effis-570518-12m": "Nules (JPEG, 12 m)",
    "effis-570518-24m": "Nules (JPEG, 24 m)",
}
FUERA = tuple(k for k in NOMBRE if k not in OFICIALES)
# Fuera de muestra para cada propuesta (CONGELADO.md): Fermoselle se vio antes de congelar P3, y P4 no tiene
# ningún caso sin ver.
FUERA_DE = {"P1": FUERA, "P2": FUERA, "P3": tuple(c for c in FUERA if not c.startswith("fermoselle")), "P4": ()}
ESCALAS = {"reg": "real", "sin20": "20 m supuestos", "sin": "60 m supuestos (main)"}


def leer(caso, esc):
    f = R / f"{caso}@{esc}.json"
    return json.loads(f.read_text()) if f.exists() else None


def n(x, d=0):
    if x is None:
        return "—"
    s = f"{x:,.{d}f}".replace(",", " ").replace(".", ",")
    return s


def pct(x, signo=False):
    if x is None:
        return "—"
    return (f"{x:+.0f} %" if signo else f"{x:.0f} %").replace("-", "−")


def frac(x):
    return "—" if x is None else f"{100 * x:.0f} %"


def grandes(r):
    """La parte del área de las islas de 10 ha o más que la app deja sin marcar."""
    cl = [v for k, v in r["islas"]["por_clase"].items() if k in ("10–50 ha", "≥ 50 ha")]
    total = sum(v["ha"] for v in cl)
    return sum(v["sin_marcar_ha"] for v in cl) / total if total else None


def tabla_resumen(casos, esc):
    print(f"\n**Escala {ESCALAS[esc]}**\n")
    print("| Caso | Quemado EMS (ha) | Islas EMS (ha, n.º) | Inciertas (ha) | App: quemado (ha) | Recall del quemado | Error vs. quemado | Error vs. perímetro EMS | Islas que deja sin marcar | Las de ≥ 10 ha | De lo que deja sin marcar dentro de EMS, es isla | Dentro de la línea (ha) | Islas sin marcar dentro de la línea (ha) |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for c in casos:
        r = leer(c, esc)
        if r is None:
            continue
        e, a, i = r["ems"], r["app"], r["islas"]
        en_linea = sum(v["sin_marcar_dentro_linea_ha"] for v in i["por_clase"].values())
        print(f"| {NOMBRE[c]} | {n(e['quemado_ha'])} | {n(e['islas_ha'])} ({e['islas_n']}) | {n(e.get('inciertas_ha', 0))} | "
              f"{n(a['quemado_ha'])} | {n(a['recall_quemado'], 2)} | "
              f"{pct(a['error_vs_ems_quemado_pct'], True)} | {pct(a['error_vs_ems_perimetro_pct'], True)} | "
              f"{frac(i['recall'])} | {frac(grandes(r))} | {frac(i['precision'])} | {n(a['dentro_linea_ha'])} | {n(en_linea)} |")


def tabla_clases(casos, esc):
    print(f"\n**Escala {ESCALAS[esc]}**: islas que deja sin marcar, por tamaño, y quién marca el resto (ha)\n")
    print("| Caso | Tamaño | Islas (n.º) | Islas (ha) | Sin marcar | Marca el cierre | Marca «posible» o «bajo» | Marca «probable» | Sin marcar pero dentro de la línea (ha) |")
    print("|---|---|---|---|---|---|---|---|---|")
    for c in casos:
        r = leer(c, esc)
        if r is None:
            continue
        for k, v in r["islas"]["por_clase"].items():
            if not v["n"]:
                continue
            m = v["marcado_por"]
            print(f"| {NOMBRE[c]} | {k} | {v['n']} | {n(v['ha'])} | {frac(v['recall'])} | {n(m['cierre'])} | "
                  f"{n(m['posible'] + m['suelto'])} | {n(m['probable'])} | {n(v['sin_marcar_dentro_linea_ha'])} |")


def falla(q):
    """El criterio congelado: menos de la mitad sin quemar según EMS, o menos de la mitad de sus islas."""
    return (q["precision"] or 0) < 0.5 or (q["cobertura"] or 0) < 0.5


def tabla_propuestas(casos, esc):
    print(f"\n**Escala {ESCALAS[esc]}**\n")
    print("| Caso | Islas EMS (ha) | P1: ha · sin quemar · isla de EMS · cobertura | P2 | P3 | P4 | P3: quemado acertado perdido | P4: quemado acertado perdido |")
    print("|---|---|---|---|---|---|---|---|")
    for c in casos:
        r = leer(c, esc)
        if r is None:
            continue
        p = r["propuestas"]

        def celda(k):
            if k not in p:
                return "—"
            q = p[k]
            return (f"{n(q['islas_ha'])} · {frac(q['precision'])} · {frac(q.get('precision_isla'))} · "
                    f"{frac(q['cobertura'])}{' ✗' if falla(q) else ' ✓'}")

        p4 = p.get("P4", {}).get("pierde_acierto_pct")
        print(f"| {NOMBRE[c]} | {n(r['ems']['islas_ha'])} | {celda('P1')} | {celda('P2')} | {celda('P3')} | "
              f"{celda('P4')} | {n(p['P3']['pierde_acierto_pct'], 2)} % | {'—' if p4 is None else n(p4, 2) + ' %'} |")
    cuentas = []
    for k, sel in FUERA_DE.items():
        rs = [leer(c, esc) for c in sel]
        rs = [r for r in rs if r is not None and k in r["propuestas"]]
        if rs:
            cuentas.append(f"{k} falla en {sum(falla(r['propuestas'][k]) for r in rs)} de {len(rs)}")
    print(f"\nFuera de muestra, a esta escala: {'; '.join(cuentas)}. P4 no tiene casos sin ver.")


def tabla_p4(casos, esc):
    print(f"\n**P4, escala {ESCALAS[esc]}**: lo que hace en la máscara\n")
    print("| Caso | Escena previa | Quita (ha) | Error vs. quemado EMS: app → P4 | Islas sin marcar: app → P4 | Quemado acertado perdido |")
    print("|---|---|---|---|---|---|")
    for c in casos:
        r = leer(c, esc)
        if r is None or "P4" not in r["propuestas"]:
            continue
        q = r["propuestas"]["P4"]
        print(f"| {NOMBRE[c]} | `{q['previa'].split('/')[-2]}/{q['previa'].split('/')[-1]}` | {n(q['quita_ha'])} | "
              f"{pct(r['app']['error_vs_ems_quemado_pct'], True)} → {pct(q['error_vs_ems_quemado_pct'], True)} | "
              f"{frac(r['islas']['recall'])} → {frac(q['recall_islas'])} | {n(q['pierde_acierto_pct'], 2)} % |")


if __name__ == "__main__":
    print("## Resumen, oficiales")
    for esc in ESCALAS:
        tabla_resumen(OFICIALES, esc)
    print("\n## Resumen, fuera")
    for esc in ESCALAS:
        tabla_resumen(FUERA, esc)
    print("\n## Clases")
    tabla_clases(OFICIALES + FUERA, "reg")
    print("\n## Propuestas")
    for esc in ESCALAS:
        tabla_propuestas(OFICIALES + FUERA, esc)
    print("\n## P4")
    for esc in ("reg", "sin"):
        tabla_p4(OFICIALES + FUERA, esc)
