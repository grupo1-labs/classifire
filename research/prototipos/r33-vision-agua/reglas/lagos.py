"""R33 reglas: las tablas de la batería «lagos» para las candidatas congeladas de R33 (SAM 2 y el clasificador).

Uso (solo biblioteca estándar; donde estén los JSONL, normalmente el MINIPC, desde la raíz del repo):
    python3 research/prototipos/r33-vision-agua/reglas/lagos.py > research/prototipos/r33-vision-agua/reglas/resultados/lagos-tablas.md
    python3 research/prototipos/r33-vision-agua/reglas/lagos.py --prueba     # comprobaciones con assert
    python3 research/prototipos/r33-vision-agua/reglas/lagos.py --global     # la puerta en todas las baterías (también
        las de antes: resultados/*.jsonl de esta carpeta y ../clasificador/resultados/*.jsonl)

Lee de esta carpeta resultados/lagos-sam2.jsonl, lagos-clasif-v1.jsonl y lagos-clasif-v2.jsonl (salida de
`arnes.py medir lagos`) y la referencia del arnés de R32 (identidad y orilla_estricta en los mismos casos):
research/prototipos/r32-agua-externa/arnes/resultados/referencia-lagos.jsonl.

«orilla_estricta (app)» es lo que hace la app de hoy: con render supuesto no actúa, así que cuenta 0 ahí.
«orilla_estricta (si actuara)» es su fila «sola» tal cual, también con render supuesto.
"""
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

AQUI = Path(__file__).resolve().parent
REPO = AQUI.parents[3]
ARCHIVOS = [AQUI / "resultados" / f"lagos-{n}.jsonl" for n in ("sam2", "clasif-v2", "clasif-v1")]
REFERENCIA = REPO / "research/prototipos/r32-agua-externa/arnes/resultados/referencia-lagos.jsonl"
ORDEN = ["sam2-agua-oscura", "sam2-agua-oscura-quitar60", "sam2-agua", "clasif_trozo_estricto", "clasif_trozo",
         "clasif_vaso_estricto", "clasif_vaso"]
FORMATOS = ["png-lineal", "cb-por-defecto", "cb-por-defecto-jpg", "cb-por-defecto-60m", "oficial-10m"]
UMBRAL = 1.0


def leer(rutas):
    filas = []
    for r in rutas:
        if Path(r).exists():
            filas += [json.loads(x) for x in Path(r).read_text().splitlines() if x.strip()]
    return filas


def clave(f):
    return f["caso"], str(f["escala"])


def n1(x):
    return f"{x:.1f}".replace(".", ",")


def n2(x):
    return f"{x:.2f}".replace(".", ",")


def pct(a, b):
    return f"{a / b * 100:.0f} %" if b else "—"


def estricta_app(e):
    """La orilla que quita orilla_estricta en la app de hoy (0 con render supuesto)."""
    return 0.0 if e["render_supuesto"] else e["orilla_quitada_ha"]


def tablas(filas, ref):
    errores = [f for f in filas if "error" in f]
    filas = [f for f in filas if "error" not in f]
    est = {clave(f): f for f in ref if f.get("candidata") == "orilla_estricta" and f.get("modo") == "sola"}
    grupos = defaultdict(list)
    for f in filas:
        grupos[(f["candidata"], f["modo"])].append(f)
    cands = [c for c in ORDEN if any(k[0] == c for k in grupos)] + sorted({k[0] for k in grupos} - set(ORDEN))
    out = []

    # 1. La puerta
    out += ["## 1. La puerta: casos con incendio que pierden > 1 % (de cuántos), por formato", "",
            "| candidata | modo | fallos | peor pérdida % (caso @escala) | " + " | ".join(FORMATOS) + " |",
            "|---|---|---|---|" + "---|" * len(FORMATOS)]
    for c in cands:
        for modo in ("sola", "sumada"):
            fs = grupos.get((c, modo), [])
            inc = [f for f in fs if f.get("perdida_pct") is not None]
            if not inc:
                continue
            malos = [f for f in inc if f["perdida_pct"] > UMBRAL]
            peor = max(inc, key=lambda f: f["perdida_pct"])
            por_fmt = []
            for fmt in FORMATOS:
                i = [f for f in inc if f["formato"] == fmt]
                m = [f for f in i if f["perdida_pct"] > UMBRAL]
                por_fmt.append(f"{len(m)}/{len(i)} ({n2(max((f['perdida_pct'] for f in i), default=0))})")
            out.append(f"| {c} | {modo} | **{len(malos)} de {len(inc)}** | {n2(peor['perdida_pct'])} "
                       f"({peor['caso']} @{peor['escala']}) | " + " | ".join(por_fmt) + " |")
    e_inc = [f for f in est.values() if f.get("perdida_pct") is not None]
    if e_inc:
        pe = max(e_inc, key=lambda f: f["perdida_pct"])
        out.append(f"| orilla_estricta (referencia, si actuara) | sola | {sum(f['perdida_pct'] > UMBRAL for f in e_inc)} "
                   f"de {len(e_inc)} | {n2(pe['perdida_pct'])} ({pe['caso']} @{pe['escala']}) | " + " | ".join(
                       f"{sum(f['perdida_pct'] > UMBRAL for f in e_inc if f['formato'] == fmt)}/"
                       f"{sum(1 for f in e_inc if f['formato'] == fmt)}" for fmt in FORMATOS) + " |")
    out += ["", "Celdas por formato: fallos/casos (peor pérdida %). Cada formato son 6 incendios × 2 escalas (la del "
            "formato y sin escala).", ""]
    malos = [f for f in filas if (f.get("perdida_pct") or 0) > UMBRAL]
    if malos:
        out += ["Casos que pasan del 1 %:", ""]
        for f in sorted(malos, key=lambda f: (ORDEN.index(f["candidata"]) if f["candidata"] in ORDEN else 99,
                                              f["modo"], -f["perdida_pct"])):
            out.append(f"- {f['candidata']} · {f['modo']}: {f['caso']} @{f['escala']}"
                       f"{' (render supuesto)' if f['render_supuesto'] else ''}: {n2(f['perdida_pct'])} % "
                       f"({n1(f['real_perdido_ha'])} ha de quemado real)")
        out.append("")

    # 2. El beneficio en los incendios
    out += ["## 2. El beneficio en los incendios (60 filas: 6 incendios × 5 formatos × 2 escalas)", "",
            "Orilla = lo marcado a > 100 m del quemado de referencia y a ≤ 60 m del agua de alguna fuente (SCL 6, "
            "WorldCover 80, GSW > 0). El clasificador se entrenó con etiquetas de GSW: compárese también la columna SCL. "
            "«Misma referencia» es `orilla_estricta` en las mismas filas: en la app (0 con render supuesto) y si actuara.",
            "",
            "| candidata | modo | orilla quitada ha (% de la orilla de la base) | solo SCL | solo GSW | sobra quitada ha | "
            "real perdido ha | de la orilla, con render supuesto | orilla_estricta app (si actuara) | "
            "orilla_estricta app, solo SCL |",
            "|---|---|---|---|---|---|---|---|---|---|"]
    for c in cands:
        for modo in ("sola", "sumada"):
            con = [f for f in grupos.get((c, modo), []) if f["tipo"] == "incendio"]
            if not con:
                continue
            s = lambda k, fs=con: sum(f.get(k) or 0 for f in fs)  # noqa: E731
            pf = lambda t, fs=con: sum(f.get("orilla_por_fuente", {}).get(t, 0) for f in fs)  # noqa: E731
            e = [est[clave(f)] for f in con if clave(f) in est]
            out.append(f"| {c} | {modo} | **{n1(s('orilla_quitada_ha'))}** ({pct(s('orilla_quitada_ha'), s('orilla_base_ha'))}) "
                       f"| {n1(pf('scl'))} | {n1(pf('gsw'))} | "
                       f"{n1(s('sobra_quitada_ha'))} | {n1(s('real_perdido_ha'))} | "
                       f"{n1(sum(f['orilla_quitada_ha'] for f in con if f['render_supuesto']))} | "
                       f"{n1(sum(estricta_app(x) for x in e))} ({pct(sum(estricta_app(x) for x in e), sum(x['orilla_base_ha'] for x in e))}; "
                       f"{n1(sum(x['orilla_quitada_ha'] for x in e))}) | "
                       f"{n1(sum(0 if x['render_supuesto'] else x['orilla_por_fuente'].get('scl', 0) for x in e))} |")
    out += ["", "En «sumada» la base es F1 + `orilla_estricta` (F1 con render supuesto): es lo que la candidata añade a "
            "la app de hoy.", ""]

    # 3. Sequía
    out += ["## 3. El beneficio en sequía (40 filas: 4 embalses × 5 formatos × 2 escalas; todo lo marcado sobra)", "",
            "| candidata | modo | quitada ha | de ella orilla ha (% de la orilla de la base) | la base marca ha | "
            "orilla_estricta app (si actuara): quitada ha |",
            "|---|---|---|---|---|---|"]
    for c in cands:
        for modo in ("sola", "sumada"):
            sin = [f for f in grupos.get((c, modo), []) if f["tipo"] != "incendio"]
            if not sin:
                continue
            e = [est[clave(f)] for f in sin if clave(f) in est]
            out.append(f"| {c} | {modo} | **{n1(sum(f['quitada_ha'] for f in sin))}** | "
                       f"{n1(sum(f['orilla_quitada_ha'] for f in sin))} "
                       f"({pct(sum(f['orilla_quitada_ha'] for f in sin), sum(f['orilla_base_ha'] for f in sin))}) | "
                       f"{n1(sum(f['ha_base'] for f in sin))} | "
                       f"{n1(sum(0 if x['render_supuesto'] else x['quitada_ha'] for x in e))} "
                       f"({n1(sum(x['quitada_ha'] for x in e))}) |")
    out.append("")

    # 4. Por sitio (modo sola)
    out += ["## 4. Por sitio, modo «sola»: orilla quitada ha (incendios) o quitada ha (sequía), y peor pérdida %", "",
            "Suma de las 10 filas del sitio (5 formatos × 2 escalas).", "",
            "| sitio | tipo | orilla_estricta app | " + " | ".join(cands) + " |",
            "|---|---|---|" + "---|" * len(cands)]
    sitios = sorted({f["sitio"] for f in filas}, key=lambda s: (filas_tipo(filas, s) != "incendio", s))
    for s in sitios:
        tipo = filas_tipo(filas, s)
        k = "orilla_quitada_ha" if tipo == "incendio" else "quitada_ha"
        e = [x for x in est.values() if x["sitio"] == s]
        celdas = []
        for c in cands:
            fs = [f for f in grupos.get((c, "sola"), []) if f["sitio"] == s]
            peor = max((f.get("perdida_pct") or 0 for f in fs), default=0)
            celdas.append(f"{n1(sum(f[k] for f in fs))}" + (f" ({n2(peor)} %)" if tipo == "incendio" else ""))
        out.append(f"| {s} | {tipo} | {n1(sum(0 if x['render_supuesto'] else x[k] for x in e))} | "
                   + " | ".join(celdas) + " |")
    out.append("")

    # 5. Caso a caso, las recomendadas
    rec = [c for c in ("sam2-agua-oscura", "clasif_trozo_estricto") if (c, "sola") in grupos]
    if rec:
        out += ["## 5. Caso a caso, modo «sola»: las dos recomendadas frente a `orilla_estricta`", "",
                "Pérdida % (incendios) y orilla quitada ha (incendios) o quitada ha (sequía). RS = render supuesto: "
                "ahí `orilla_estricta` no actúa en la app (se da entre paréntesis lo que haría).", "",
                "| caso | escala | RS | F1 ha | orilla_estricta | " + " | ".join(rec) + " |",
                "|---|---|---|---|---|" + "---|" * len(rec)]
        idx = {c: {clave(f): f for f in grupos[(c, "sola")]} for c in rec}
        for k in sorted(set().union(*[set(v) for v in idx.values()]), key=lambda k: (k[0], k[1])):
            f0 = next(idx[c][k] for c in rec if k in idx[c])
            inc = f0["tipo"] == "incendio"
            m = "orilla_quitada_ha" if inc else "quitada_ha"
            e = est.get(k)
            if e is None:
                es = "—"
            else:
                es = (f"0 ({n1(e[m])})" if e["render_supuesto"] else n1(e[m])) + (
                    f" · {n2(e['perdida_pct'])} %" if inc else "")
            celdas = []
            for c in rec:
                f = idx[c].get(k)
                celdas.append("—" if f is None else n1(f[m]) + (f" · {n2(f['perdida_pct'])} %" if inc else ""))
            out.append(f"| {k[0]} | {k[1]} | {'sí' if f0['render_supuesto'] else ''} | {n1(f0['ha_base'])} | {es} | "
                       + " | ".join(celdas) + " |")
        out.append("")

    # 6. Tiempos y errores
    out += ["## 6. Segundos por fila (fábrica y ganchos; la inferencia de SAM 2 solo la primera vez de cada carpeta)", "",
            "| candidata | mediana s | máx s | filas | errores |", "|---|---|---|---|---|"]
    for c in cands:
        fs = grupos.get((c, "sola"), [])
        if fs:
            seg = [f["segundos"] for f in fs]
            out.append(f"| {c} | {n2(statistics.median(seg))} | {n2(max(seg))} | {len(fs)} | "
                       f"{sum(1 for e in errores if e.get('candidata') == c)} |")
    if errores:
        out += ["", f"{len(errores)} filas con error: " + "; ".join(
            f"{e['caso']} @{e['escala']} · {e.get('candidata', '?')}: {e['error']}" for e in errores[:10])]
    return "\n".join(out) + "\n"


def puerta_global():
    """La puerta de las 7 congeladas en todas las baterías con incendio: fallos/casos (peor pérdida %), por modo."""
    rutas = sorted((AQUI / "resultados").glob("*.jsonl")) + sorted((AQUI.parent / "clasificador/resultados").glob("*.jsonl"))
    g = defaultdict(list)
    for f in leer(rutas):
        if "error" not in f and f.get("candidata") in ORDEN and f.get("perdida_pct") is not None:
            g[(f["candidata"], f["modo"], f["bateria"])].append(f["perdida_pct"])
    bats = ["r16", "madrid", "nubladas", "oficial", "lagos", "sierra"]
    out = ["| candidata | modo | " + " | ".join(bats) + " | total fuera de muestra |", "|---|---|" + "---|" * (len(bats) + 1)]
    for c in ORDEN:
        for modo in ("sola", "sumada"):
            celdas, malos, n = [], 0, 0
            for b in bats:
                v = g.get((c, modo, b), [])
                m = sum(x > UMBRAL for x in v)
                celdas.append(f"{m}/{len(v)} ({n2(max(v))})" if v else "—")
                if b != "sierra" and not (b == "r16" and c.startswith("clasif_trozo")):
                    malos, n = malos + m, n + len(v)
            out.append(f"| {c} | {modo} | " + " | ".join(celdas) + f" | **{malos} de {n}** |")
    return "\n".join(out) + "\n"


def filas_tipo(filas, sitio):
    return next(f["tipo"] for f in filas if f["sitio"] == sitio)


def prueba():
    base = dict(bateria="lagos", sitio="s", fecha="f", tipo="incendio", aparte=None, render_supuesto=False,
                ha_base=10.0, orilla_base_ha=2.0, quitada_ha=1.0, anadida_ha=0.0, sobra_quitada_ha=1.0, orilla_quitada_ha=1.0,
                orilla_por_fuente={"scl": 1.0, "gsw": 0.5}, real_perdido_ha=0.0, segundos=0.1)
    filas = [dict(base, caso="s/f/png-lineal", formato="png-lineal", escala="sin", candidata="sam2-agua-oscura",
                  modo="sola", perdida_pct=2.0, real_perdido_ha=0.2),
             dict(base, caso="s/f/png-lineal", formato="png-lineal", escala="sin", candidata="sam2-agua-oscura",
                  modo="sumada", perdida_pct=0.5),
             dict(base, caso="s/f/png-lineal", formato="png-lineal", escala="sin", candidata="x", error="E: e")]
    ref = [dict(base, caso="s/f/png-lineal", formato="png-lineal", escala="sin", candidata="orilla_estricta",
                modo="sola", perdida_pct=0.0, render_supuesto=True, orilla_quitada_ha=3.0)]
    t = tablas(filas, ref)
    assert "| sam2-agua-oscura | sola | **1 de 1** | 2,00 (s/f/png-lineal @sin)" in t, t
    assert "| sam2-agua-oscura | sumada | **0 de 1** |" in t, t
    assert "| 0,0 (0 %; 3,0) |" in t, t  # orilla_estricta no actúa con render supuesto en la app
    assert "1 filas con error" in t, t
    assert estricta_app(dict(render_supuesto=True, orilla_quitada_ha=5.0)) == 0.0
    print("prueba: bien")


if __name__ == "__main__":
    if "--prueba" in sys.argv:
        prueba()
    elif "--global" in sys.argv:
        print(puerta_global(), end="")
    else:
        print(tablas(leer(ARCHIVOS), leer([REFERENCIA])), end="")
