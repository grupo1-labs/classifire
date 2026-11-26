"""R26: cada hallazgo de la revisión como una comprobación reproducible. Lee lo que dejan medir.py, r21_guarda.py y
diagnostico_23jul.py (en data/external/r26-revision/) y el resultados.json de R16. Una línea por hallazgo:
«CONFIRMADO» si el fallo sigue ahí, «NO SE REPRODUCE» si no. Sale con código 1 si alguno se confirma, para que un
arreglo futuro lo vuelva verde.

Uso: python3 research/prototipos/r26-revision/comprobar.py
"""

import json
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
REPO = AQUI.parents[2]
DATOS = REPO / "data/external/r26-revision"
CRITERIO = 1.0


def filas(*nombres):
    return [json.loads(linea) for n in nombres if (DATOS / n).exists() for linea in open(DATOS / n)]


def peor(fs, regla, cond=lambda f: True, campo="real_perdido_pct"):
    vs = [
        (f["reglas"][regla][campo], f"{f['fecha']} {f['formato']}")
        for f in fs
        if cond(f) and regla in f["reglas"] and campo in f["reglas"][regla]
    ]
    return max(vs) if vs else (float("nan"), "sin datos")


def r16_resultados():
    for base in (REPO, Path("~/noche/r16/wt")):
        p = base / "research/prototipos/r16-generalizacion/resultados.json"
        if p.exists():
            return json.loads(p.read_text())
    return []


hallazgos = []


def hallazgo(clave, texto, confirmado, evidencia):
    hallazgos.append(confirmado)
    print(f"{'CONFIRMADO     ' if confirmado else 'NO SE REPRODUCE'} {clave}: {texto}\n                {evidencia}")


fs = filas("a.jsonl", "b.jsonl", "jpeg-a.jsonl", "jpeg-b.jsonl", "s2b.jsonl")
render = filas("render.jsonl")
fuera = lambda f: f["grupo"] == "fuera"  # noqa: E731
nueva = lambda f: f["grupo"] == "nueva"  # noqa: E731

# T1. Cada regla cumple sola, la suma no
p, donde = peor(fs, "serie_r17_r19_r20_r22_r18", fuera)
solas = {
    r: peor(fs, r, fuera)[0]
    for r in (
        "r17_orilla_de_agua",
        "r18_sueltos",
        "r19_viejos_018_027",
        "r20_trozo_debil",
        "r22_sin_carbon_semilla_cerca",
    )
}
hallazgo(
    "T1-combinacion",
    "cada regla cumple el 1 % fuera de muestra, pero en serie no",
    p > CRITERIO and max(solas.values()) <= CRITERIO,
    f"serie: {p:.2f} % ({donde}); solas, peor: " + ", ".join(f"{k} {v:.2f} %" for k, v in solas.items()),
)

# T2. El 23 jul (verdad de la misma adquisición, sin usar) rompe reglas que «cumplen»
rotas = {
    r: peor(fs, r, nueva)
    for r in (
        "r16_pequenos_posibles",
        "r18_sueltos",
        "r20_trozo_debil",
        "r22_sin_carbon_semilla_cerca",
        "serie_r17_r19_r20_r22_r18",
    )
}
hallazgo(
    "T2-23jul",
    "el 23 jul, un incendio joven sin fuego activo, varias reglas pierden más del 1 %",
    any(v[0] > CRITERIO for v in rotas.values()),
    "; ".join(f"{k} {v[0]:.2f} % ({v[1]})" for k, v in rotas.items()),
)

# T3. Render no supuesto: ganancia distinta de 2,5, otra SWIR, otro True Color, recorte
if render:
    rs = {
        r: peor(render, r)
        for r in (
            "r17_orilla_de_agua",
            "r19_viejos_018_027",
            "r20_trozo_debil",
            "r22_sin_carbon_semilla_cerca",
            "r18_sueltos",
            "serie_r17_r19_r20_r22_r18",
        )
    }
    hallazgo(
        "T3-render-perdida",
        "con un render que la carga no supone, la serie pierde más del 1 %",
        rs["serie_r17_r19_r20_r22_r18"][0] > CRITERIO,
        "; ".join(f"{k} {v[0]:.2f} % ({v[1]})" for k, v in rs.items()),
    )

    def quitado(fs_, fecha, formato, regla):
        f = next((f for f in fs_ if f["fecha"] == fecha and f["formato"] == formato), None)
        return f["reglas"][regla]["quitado_ha"] if f else float("nan")

    mudas = {
        r: (quitado(fs, fecha, "png-lineal", r), quitado(render, fecha, "gan-2.0", r))
        for r, fecha in (("r19_viejos_018_027", "16jul"), ("r22_sin_carbon_semilla_cerca", "16jul"))
    }
    hallazgo(
        "T3-render-mudas",
        "con ganancia 2,0 en vez de 2,5, R19 y R22 dejan de quitar casi nada",
        all(g < 0.1 * n for n, g in mudas.values()),
        "; ".join(f"{k}: {n:.0f} ha con 2,5 → {g:.0f} ha con 2,0" for k, (n, g) in mudas.items()),
    )

# R16. El denominador: % del quemado de EMS total, no del que ve la cadena (R05 §4 (b))
peores = []
for f in r16_resultados():
    if f["dia"] != "evento" or f.get("oe") is None:
        continue
    v = f["reglas"].get("reglas:quitar_trozos_pequenos_posibles")
    if v and "ems_perdido_pct" in v and f["oe"] < 1:
        peores.append(
            (
                v["ems_perdido_pct"] / (1 - f["oe"]),
                v["ems_perdido_pct"],
                f"{f['incendio']} {f['caso']} {f['escala']}",
            )
        )
if peores:
    q, p, donde = max(peores)
    hallazgo(
        "R16-denominador",
        "`quitar_trozos_pequenos_posibles` «cumple» solo con el denominador del EMS total",
        q > CRITERIO and p <= CRITERIO,
        f"{p:.2f} % del EMS total = {q:.2f} % de lo que ve la cadena ({donde})",
    )

# R21. La guarda es el perímetro final
g = DATOS / "r21_guarda.json"
if g.exists():
    d = json.loads(g.read_text())["24jul"]
    razon = d["guarda_en_dominio_ha"] / max(d["quemado_ems_mismo_dia_en_guarda_ha"], 1e-9)
    hallazgo(
        "R21-guarda-futura",
        "la guarda del 24 jul es el perímetro final de EFFIS: mayor que lo quemado ese día",
        razon > 1.5,
        f"guarda en el dominio {d['guarda_en_dominio_ha']:.0f} ha; quemado de EMS ese día dentro "
        f"{d['quemado_ems_mismo_dia_en_guarda_ha']:.0f} ha (×{razon:.1f}); "
        f"ardió después {d['guarda_quemada_despues_ha']:.0f} ha",
    )

# R17. La regla «solo quita», pero la cadena con sus ganchos también añade
an = max(
    ((f["reglas"]["r17_orilla_de_agua"].get("anadido_ha", 0), f"{f['fecha']} {f['formato']}") for f in fs),
    default=(0, ""),
)
hallazgo(
    "R17-anade",
    "con la orilla quitada, la cadena de F1 recupera trozos que antes quitaba",
    an[0] > 0,
    f"máximo añadido {an[0]:.1f} ha ({an[1]})",
)

# R23. La línea base de F1 no deja empeorar el error de área más de 1 punto
p23 = [
    (f["reglas"]["r23_recuperar_borde"]["anadido_ha"] / f["base_ha"] * 100, f"{f['fecha']} {f['formato']}")
    for f in fs
    if f["grupo"] in ("muestra", "control")
]
mx = max(p23) if p23 else (0, "")
hallazgo(
    "R23-area",
    "`recuperar_borde` sube el área más de 1 punto en muestra o en el control",
    mx[0] > 1,
    f"máximo +{mx[0]:.1f} % del área ({mx[1]})",
)

# R25. Un trozo casi todo bajo el humo se decide por sus pocos píxeles libres
h = DATOS / "r25_humo-26jul-png-sin-escala.json"
if h.exists():
    d = json.loads(h.read_text())
    peor_trozo = max(d["trozos"], key=lambda x: x["ems_dia_ha"], default=None)
    hallazgo(
        "R25-humo",
        "`trozos_claros` quita un trozo de quemado real casi todo bajo el humo, por sus píxeles libres",
        d["ems_dia_perdido_pct_detectado"] > CRITERIO
        and peor_trozo is not None
        and peor_trozo["libres_de_humo_px"] < 0.05 * peor_trozo["px"],
        f"26 jul S2A sin escala: pierde el {d['ems_dia_perdido_pct_detectado']:.2f} % del EMS del día; el trozo mayor, "
        f"{peor_trozo['ha'] if peor_trozo else 0} ha, se decide con "
        f"{peor_trozo['libres_de_humo_px'] if peor_trozo else 0} px",
    )

# 26 jul. Los casos de R17, R18, R19 y R22 (y los de data/external/casos) son de la pasada S2A; EMS usó la S2B
s2a = REPO / "data/external/r18-casos/sierra-oeste-2026-07-26/png-lineal/caso.json"
if s2a.exists():
    escena = json.loads(s2a.read_text())["escena"]
    iou = {f["fecha"]: f.get("iou") for f in filas("b.jsonl", "s2b.jsonl") if f["formato"] == "png-lineal"}
    hallazgo(
        "26jul-pasada",
        "la «verdad de la misma adquisición» del 26 jul se mide sobre la pasada S2A, y EMS usó la S2B",
        escena.endswith("_S2A"),
        f"casos de R18: {escena.rsplit('/', 1)[-1]}; IoU png-lineal S2A {iou.get('26jul')} "
        f"frente a S2B {iou.get('26jul-S2B')}",
    )

# T7. Un incendio de quemado leve (Trancoso, R16) rompe las reglas que quitan trozos «posibles» lejos del «probable»
r16g = filas("r16g-con-r17.jsonl")
if r16g:
    tr = [f for f in r16g if f["id"] == "trancoso-2025"]
    rotas = {n: max(f[n]["pct"] for f in tr) for n in ("r18", "r20", "r25", "r20_guarda_500m", "r25_guarda_500m")}
    sanas = {n: max(f[n]["pct"] for f in r16g) for n in ("r19_guarda_500m", "r22_guarda_500m")}
    hallazgo(
        "T7-quemado-leve",
        "en Trancoso, R18, R20 y R25 (también con la guarda de 500 m) pierden más del 1 %",
        all(v > CRITERIO for v in rotas.values()),
        "; ".join(f"{k} {v:.2f} %" for k, v in rotas.items())
        + " | aguantan las 56 filas: "
        + "; ".join(f"{k} {v:.2f} %" for k, v in sanas.items()),
    )

# R17. El «agua propia» incluye la sombra de una nube sobre el quemado (Aragón, R16)
a17 = DATOS / "r17_aragon.json"
if a17.exists():
    d = json.loads(a17.read_text())
    peor_r17 = max((f["r17"]["pct"] for f in r16g if f["id"] == "aragon-2026"), default=float("nan"))
    hallazgo(
        "R17-sombra",
        "en Aragón el agua propia de R17 (sombras de nube y ceniza) cae dentro de EMS y pierde quemado real",
        d["agua_dentro_de_ems_ha"] > 10 and peor_r17 > CRITERIO,
        f"agua propia dentro de EMS {d['agua_dentro_de_ems_ha']} ha (B8A {d['b8a_mediana_agua_en_ems']}, "
        f"B12 {d['b12_mediana_agua_en_ems']}); quitado dentro de EMS {d['quitado_en_ems_ha']} ha; "
        f"peor pérdida en Aragón {peor_r17:.2f} %",
    )

sys.exit(1 if any(hallazgos) else 0)
