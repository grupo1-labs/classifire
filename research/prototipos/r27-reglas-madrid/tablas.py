"""Las tablas de R27 en Markdown y `resumen.json`, desde las filas de `medir.py`
(`data/external/r27-madrid/{madrid,sierra}.jsonl`).

Criterio de R05: una regla no puede quitar más del 1 % del quemado de la referencia que el análisis de hoy acierta
en ninguna fila fuera de muestra. Como R25, la escena con nubes (Vegas de Matute, 13 ago) no juzga la regla; las
demás escenas apartadas (el día siguiente al inicio y los controles del día del inicio) sí cuentan.

Uso: python3 research/prototipos/r27-reglas-madrid/tablas.py [--json] > tablas.md
"""

import json
import sys
from collections import defaultdict
from pathlib import Path
from statistics import median

AQUI = Path(__file__).resolve().parent
DATOS = AQUI.parents[2] / "data/external/r27-madrid"
CRITERIO_PCT = 1.0
FORMATOS = [
    ("png-lineal", None),
    ("png-lineal", 20.0),
    ("cb-por-defecto", None),
    ("cb-por-defecto", 20.0),
    ("cb-por-defecto-jpg", None),
    ("cb-por-defecto-jpg", 20.0),
    ("cb-por-defecto-60m", None),
    ("cb-por-defecto-60m", 60.0),
]
GRUPOS = ["Madrid con incendio", "Madrid controles", "Sierra en muestra", "Sierra fuera", "Tres Cantos"]
NOMBRES = {
    "R17": "R17 orilla_de_agua",
    "R18": "R18 quitar_sueltos",
    "R18p": "R18p (< 1 ha, = R16)",
    "R18l": "R18l (> 1 km de un probable)",
    "R19": "R19 trozos_viejos",
    "R20": "R20 trozo_debil",
    "R22": "R22 trozo_sin_carbon_semilla_cerca",
    "R23": "R23 recuperar_borde (añade)",
    "R25": "R25 trozos_claros (0,11)",
    "R25b": "R25 trozos_claros a 0,13",
}


def n(x, d=1):
    if x is None:
        return "—"
    return f"{x:,.{d}f}".replace(",", " ").replace(".", ",").replace(" ", ".")


def esc(e):
    return "sin escala" if e is None else f"{e:g} m"


def grupo(f):
    if f["incendio"] == "tres-cantos-2025":
        return "Tres Cantos"
    if f["incendio"] == "sierra-oeste-2026":
        return "Sierra en muestra" if f["muestra"] == "en muestra" else "Sierra fuera"
    return "Madrid con incendio" if f["papel"] == "incendio" else "Madrid controles"


def leer():
    filas = []
    for lista in ("madrid", "sierra"):
        ruta = DATOS / f"{lista}.jsonl"
        if ruta.exists():
            filas += [json.loads(x) for x in ruta.read_text().splitlines()]
    for f in filas:
        f["grupo"] = grupo(f)
    return filas


def juzga(f):
    return f.get("aparte") != "nubes"


def pct(v):
    return v["referencia_perdida_pct"] or 0.0


def agregar(filas, var):
    """Las cifras de una variante en un conjunto de filas."""
    # la escena con nubes no juzga ni cuenta en las sumas (se informa aparte, en «Filas que pasan del 1 %»)
    vs = [(f, f["variantes"][var]) for f in filas if var in f["variantes"] and juzga(f)]
    juzgan = [(f, v) for f, v in vs if juzga(f) and f["papel"] == "incendio"]
    inc = [(f, v) for f, v in vs if f["papel"] == "incendio"]
    con = [(f, v) for f, v in vs if f["papel"] == "control"]
    acierto = sum(f["base"]["acierto_ha"] for f, _ in juzgan)
    perdido = sum(v["referencia_perdida_ha"] for _, v in juzgan)
    sobra_lejos = sum(f["base"]["sobra_lejos_ha"] for f, _ in inc)
    quitada_lejos = sum(v["sobra_lejos_quitada_ha"] for _, v in inc)
    det_con = sum(f["base"]["detectado_ha"] for f, _ in con)
    quit_con = sum(v["sobra_quitada_ha"] for _, v in con)
    diou = [
        v["iou"] - f["base"]["iou"] for f, v in inc if v["iou"] is not None and f["base"]["iou"] is not None
    ]
    malas = [f["clave"] for f, v in juzgan if pct(v) > CRITERIO_PCT]
    err = [
        (
            f["base"]["error_area_pct"],
            100 * (v["detectado_ha"] - f["base"]["referencia_ha"]) / f["base"]["referencia_ha"],
        )
        for f, v in inc
        if f["base"]["referencia_ha"]
    ]
    return {
        "filas": len(vs),
        "filas_criterio": len(juzgan),
        "peor_pct": round(max((pct(v) for _, v in juzgan), default=0.0), 3),
        "peor_fila": max(juzgan, key=lambda x: pct(x[1]))[0]["clave"] if juzgan else None,
        "filas_mas_1pct": malas,
        "perdido_ha": round(perdido, 1),
        "acierto_ha": round(acierto, 1),
        "perdido_pct_total": round(100 * perdido / acierto, 3) if acierto else None,
        "ganado_ha": round(sum(v["referencia_ganada_ha"] for _, v in juzgan), 1),
        "sobra_lejos_ha": round(sobra_lejos, 1),
        "sobra_lejos_quitada_ha": round(quitada_lejos, 1),
        "sobra_lejos_quitada_pct": round(100 * quitada_lejos / sobra_lejos, 1) if sobra_lejos else None,
        "sobra_anadida_ha": round(sum(v["sobra_anadida_ha"] for _, v in vs), 1),
        "controles_ha": round(det_con, 1),
        "controles_quitado_ha": round(quit_con, 1),
        "controles_quitado_pct": round(100 * quit_con / det_con, 1) if det_con else None,
        "fuera_dominio_ha": round(sum(f["base"]["fuera_del_dominio_ha"] for f, _ in vs), 1),
        "fuera_dominio_quitada_ha": round(sum(v["fuera_del_dominio_quitada_ha"] for _, v in vs), 1),
        "ajena_ha": round(sum(f["base"]["ajena_ha"] for f, _ in vs), 1),
        "ajena_quitada_ha": round(sum(v["ajena_quitada_ha"] for _, v in vs), 1),
        "trozos_antes": sum(f["base"]["trozos_n"] for f, _ in vs),
        "trozos_despues": sum(v["trozos"] for _, v in vs),
        "error_area_mediana_antes": round(median(a for a, _ in err), 1) if err else None,
        "error_area_mediana_despues": round(median(d for _, d in err), 1) if err else None,
        "diou_mediana": round(median(diou), 4) if diou else None,
        "diou_min": round(min(diou), 4) if diou else None,
    }


def variantes(filas):
    vistas = []
    for f in filas:
        for k in f["variantes"]:
            if k not in vistas:
                vistas.append(k)
    return vistas


def tabla(cab, filas):
    print("| " + " | ".join(cab) + " |")
    print("|" + " --- |" * len(cab))
    for f in filas:
        print("| " + " | ".join(str(x) for x in f) + " |")
    print()


def main():
    filas = leer()
    vars_ = variantes(filas)
    por_grupo = defaultdict(list)
    for f in filas:
        por_grupo[f["grupo"]].append(f)
    resumen = {g: {v: agregar(por_grupo[g], v) for v in vars_} for g in GRUPOS if por_grupo[g]}
    resumen["_por_formato"] = {}
    resumen["_por_incendio"] = {}
    madrid = por_grupo["Madrid con incendio"] + por_grupo["Madrid controles"]
    for fmt, e in FORMATOS:
        sel = [f for f in madrid if f["formato"] == fmt and f["escala_m"] == e]
        resumen["_por_formato"][f"{fmt} {esc(e)}"] = {v: agregar(sel, v) for v in vars_}
    for inc in sorted({f["incendio"] for f in filas}):
        sel = [f for f in filas if f["incendio"] == inc and f["papel"] == "incendio"]
        if sel:
            resumen["_por_incendio"][inc] = {v: agregar(sel, v) for v in vars_}
    if "--json" in sys.argv:
        (AQUI / "resumen.json").write_text(json.dumps(resumen, ensure_ascii=False, separators=(",", ":")))

    print(f"Filas: {len(filas)} ({', '.join(f'{g} {len(por_grupo[g])}' for g in GRUPOS)}).\n")
    print("### Cada regla y combinación, por batería\n")
    print(
        "Peor fila: % del quemado acertado que pierde (filas que pasan del 1 %). Sobra > 40 m: lo quitado en las "
        "escenas con incendio. Controles: lo quitado de todo lo marcado.\n"
    )
    for g in GRUPOS:
        if g not in resumen:
            continue
        print(f"**{g}**\n")
        r = resumen[g]
        tabla(
            [
                "Variante",
                "Peor fila %",
                "> 1 %",
                "Perdido ha (de acertado)",
                "Sobra > 40 m quitada",
                "Controles quitado",
                "Fuera del dominio quitado ha (ajeno)",
                "Añadido fuera de la ref. ha",
                "Trozos antes → después",
                "ΔIoU mediana (mín.)",
            ],
            [
                [
                    NOMBRES.get(v, v),
                    n(a["peor_pct"], 2),
                    len(a["filas_mas_1pct"]),
                    f"{n(a['perdido_ha'])} de {n(a['acierto_ha'], 0)}" if a["acierto_ha"] else "—",
                    f"{n(a['sobra_lejos_quitada_ha'], 0)} de {n(a['sobra_lejos_ha'], 0)} ({n(a['sobra_lejos_quitada_pct'], 0)} %)"
                    if a["sobra_lejos_ha"]
                    else "—",
                    f"{n(a['controles_quitado_ha'], 0)} de {n(a['controles_ha'], 0)} ({n(a['controles_quitado_pct'], 0)} %)"
                    if a["controles_ha"]
                    else "—",
                    f"{n(a['fuera_dominio_quitada_ha'], 0)} de {n(a['fuera_dominio_ha'], 0)} ({n(a['ajena_quitada_ha'], 0)})",
                    n(a["sobra_anadida_ha"], 0),
                    f"{a['trozos_antes']} → {a['trozos_despues']}",
                    f"{n(a['diou_mediana'], 3)} ({n(a['diou_min'], 3)})",
                ]
                for v, a in r.items()
            ],
        )

    print("### Madrid con `png-lineal` a 20 m, en hectáreas de una sola pasada\n")
    sel = [f for f in madrid if f["formato"] == "png-lineal" and f["escala_m"] == 20.0 and juzga(f)]
    filas_p = []
    for v in vars_:
        a = agregar(sel, v)
        filas_p.append(
            [
                NOMBRES.get(v, v),
                f"{n(a['sobra_lejos_ha'], 0)} → {n(a['sobra_lejos_ha'] - a['sobra_lejos_quitada_ha'], 0)}",
                f"{n(a['controles_ha'], 0)} → {n(a['controles_ha'] - a['controles_quitado_ha'], 0)}",
                f"{n(a['perdido_ha'])} ({n(a['perdido_pct_total'], 2)} %)",
                f"{n(a['sobra_anadida_ha'], 0)} / {n(a['ganado_ha'], 0)}",
                f"{n(a['error_area_mediana_antes'])} → {n(a['error_area_mediana_despues'])}",
                f"{a['trozos_antes']} → {a['trozos_despues']}",
            ]
        )
    tabla(
        [
            "Variante",
            "Sobra > 40 m con incendio, ha",
            "Controles, ha",
            "Quemado acertado perdido, ha",
            "Añadido fuera / dentro de la ref., ha",
            "Error de área % (mediana)",
            "Trozos",
        ],
        filas_p,
    )
    print("Por escena con incendio (`png-lineal`, 20 m): IoU y error de área %.\n")
    claves = ["R19+R22", "R19+R22+R23", "R19+R22+R18p", "R17"]
    filas_e = []
    for f in [
        f
        for f in madrid
        if f["formato"] == "png-lineal" and f["escala_m"] == 20.0 and f["papel"] == "incendio"
    ]:
        r = f["base"]["referencia_ha"]
        celdas = [f"{n(f['base']['iou'], 3)} / {n(f['base']['error_area_pct'], 0)}"]
        for k in claves:
            v = f["variantes"][k]
            celdas.append(f"{n(v['iou'], 3)} / {n(100 * (v['detectado_ha'] - r) / r, 0)}")
        filas_e.append(
            [
                f["clave"].rsplit("/", 1)[0] + (f" ({f['aparte']})" if f.get("aparte") else ""),
                f["referencia"][:3],
                n(r, 0),
                *celdas,
            ]
        )
    tabla(["Escena", "Ref.", "Ref. ha", "Hoy", *claves], filas_e)

    print("### Madrid, peor fila por formato y escala (% del quemado acertado perdido)\n")
    pf = resumen["_por_formato"]
    tabla(
        ["Variante", *pf.keys()],
        [[NOMBRES.get(v, v), *[n(pf[k][v]["peor_pct"], 2) for k in pf]] for v in vars_],
    )
    print("### Madrid, lo quitado por formato y escala (sobra > 40 m con incendio + controles, ha)\n")
    tabla(
        ["Variante", *pf.keys()],
        [
            [
                NOMBRES.get(v, v),
                *[n(pf[k][v]["sobra_lejos_quitada_ha"] + pf[k][v]["controles_quitado_ha"], 0) for k in pf],
            ]
            for v in vars_
        ],
    )

    print("### Peor fila por incendio (escenas con incendio, % del quemado acertado perdido)\n")
    pi = resumen["_por_incendio"]
    tabla(
        ["Variante", *pi.keys()],
        [[NOMBRES.get(v, v), *[n(pi[k][v]["peor_pct"], 2) for k in pi]] for v in vars_],
    )

    print("### Filas que pasan del 1 %\n")
    for g in GRUPOS:
        for v, a in resumen.get(g, {}).items():
            if a["filas_mas_1pct"]:
                peores = sorted(
                    (
                        (f["clave"], pct(f["variantes"][v]))
                        for f in por_grupo[g]
                        if f["clave"] in a["filas_mas_1pct"]
                    ),
                    key=lambda x: -x[1],
                )
                print(f"- {g}, {v}: " + "; ".join(f"{c} {n(p, 2)} %" for c, p in peores))
    print()

    print(
        "### Lo que quita a más de 40 m en Madrid, por clase de WorldCover (escenas con incendio y controles, ha)\n"
    )
    clases = ["pasto", "cultivo", "urbano", "matorral", "arbolado", "suelo desnudo", "agua", "humedal"]
    filas_t = []
    for v in vars_:
        tot = defaultdict(float)
        orilla = 0.0
        for f in madrid:
            if not juzga(f):
                continue
            for c, h in f["variantes"][v]["sobra_lejos_quitada_por_wc"].items():
                tot[c] += h
            orilla += f["variantes"][v]["sobra_lejos_quitada_orilla_ha"]
        filas_t.append([NOMBRES.get(v, v), *[n(tot[c], 0) for c in clases], n(orilla, 0)])
    base = defaultdict(float)
    for f in madrid:
        if juzga(f):
            for c, h in f["base"]["catalogo"].get("por_worldcover_ha", {}).items():
                base[c] += h
    tabla(
        ["Variante", *clases, "a ≤ 100 m de agua"],
        [["Lo que sobra hoy", *[n(base[c], 0) for c in clases], "—"], *filas_t],
    )

    for sufijo, titulo in (
        ("sensibilidad", "Sensibilidad de R19 y R22 (umbrales movidos; no es un reajuste)"),
        ("jpeg", "Los otros dos JPEG: `jpg` (render lineal, calidad 85) y `cb-por-defecto-60m-jpg`"),
    ):
        extra = []
        for lista in ("madrid", "sierra"):
            ruta = DATOS / f"{lista}-{sufijo}.jsonl"
            if ruta.exists():
                extra += [json.loads(x) for x in ruta.read_text().splitlines()]
        if not extra:
            continue
        for f in extra:
            f["grupo"] = grupo(f)
        print(f"### {titulo}\n")
        print("Peor fila % (filas > 1 %) / sobra > 40 m y controles quitados (ha).\n")
        gs = [g for g in GRUPOS if any(f["grupo"] == g for f in extra)]
        filas_s = []
        for v in variantes(extra):
            celdas = []
            for g in gs:
                a = agregar([f for f in extra if f["grupo"] == g], v)
                celdas.append(
                    f"{n(a['peor_pct'], 2)} ({len(a['filas_mas_1pct'])}) / "
                    f"{n(a['sobra_lejos_quitada_ha'] + a['controles_quitado_ha'], 0)}"
                )
            filas_s.append([NOMBRES.get(v, v), *celdas])
        tabla(["Variante", *gs], filas_s)
        for v in variantes(extra):
            malas = [
                f["clave"]
                for g in gs
                for f in extra
                if f["grupo"] == g
                and juzga(f)
                and f["papel"] == "incendio"
                and pct(f["variantes"][v]) > CRITERIO_PCT
            ]
            if malas:
                print(f"- {v}: " + "; ".join(malas))
        print()
        if "--json" in sys.argv:
            resumen[f"_{sufijo}"] = {
                g: {v: agregar([f for f in extra if f["grupo"] == g], v) for v in variantes(extra)}
                for g in gs
            }
            (AQUI / "resumen.json").write_text(json.dumps(resumen, ensure_ascii=False, separators=(",", ":")))

    print("### Tiempo por regla sola (s, mediana y máximo por caso)\n")
    tiempos = defaultdict(list)
    for f in filas:
        for k, s in f.get("tiempos_s", {}).items():
            tiempos[(k, "Sierra/Tres Cantos" if f["grupo"] in GRUPOS[2:] else "Madrid")].append(s)
    tabla(
        ["Regla", "Madrid", "Sierra Oeste y Tres Cantos (escena entera)"],
        [
            [
                k,
                *[
                    f"{n(median(tiempos[(k, b)]), 2)} / {n(max(tiempos[(k, b)]), 2)}"
                    if tiempos[(k, b)]
                    else "—"
                    for b in ("Madrid", "Sierra/Tres Cantos")
                ],
            ]
            for k in dict.fromkeys(k for k, _ in tiempos)
        ],
    )
    print(f"Cadena copiada igual a F1 en {sum(f['cadena_igual_a_f1'] for f in filas)} de {len(filas)} casos.")


if __name__ == "__main__":
    main()
