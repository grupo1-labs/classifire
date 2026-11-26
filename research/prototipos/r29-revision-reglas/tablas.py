"""R29: las tablas del entregable, desde `resultados/` (sin datos de imagen; repetible).

`resultados/` lo llenan `evaluar.py` (sierra.jsonl, r16.jsonl, r22.jsonl, en el minipc) y la batería de R25 con
`reglas_madrid.py` (madrid-<regla>.json, compactado por `compactar_madrid`). Uso: `python3 tablas.py`.
Criterio de R29 (fijado el 15 oct a las 03:15): en cada caso con incendio, perder como mucho el 1 % del quemado de
referencia que la app ya acertaba; se cuentan los casos que fallan, no la media.
"""
import json
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RES = AQUI / "resultados"
NOMBRES = {"r17": "R17 original", "v2": "orilla_v2", "r18": "R18 original", "peq": "sueltos_pequenos",
           "r17+r18": "R17 + R18", "v2+peq": "orilla_v2 + sueltos_pequenos"}
MADRID = {"r17_original": "r17", "orilla_v2": "v2", "r18_original": "r18", "sueltos_pequenos": "peq",
          "v2_y_pequenos": "v2+peq"}
# Las que recomienda R24, con su banco, solo en Madrid (R24 no tenía Madrid).
MADRID_R24 = {"r22_carbon": "R22 trozo_sin_carbon_semilla_cerca", "r19_viejos": "R19 trozos_viejos",
              "r23_borde": "R23 recuperar_borde (añade)", "r24_recomendada": "R22 → R19 → R23",
              "v2_y_r24": "orilla_v2 y después R22 → R19 → R23",
              "orilla_v2_nubes": "orilla_v2 con la guarda de nubes (después)"}


def compactar_madrid(origen):
    """Las filas de la batería de R25 sin sus catálogos de trozos: lo que usan las tablas."""
    for regla in [*MADRID, *MADRID_R24, "identidad"]:
        f = Path(origen) / f"{regla}.json"
        if not f.exists():
            continue
        filas = [{k: x[k] for k in ("clave", "incendio", "fecha", "papel", "aparte", "formato", "escala_m",
                                    "referencia", "sobra_lejos_ha", "regla")} for x in json.loads(f.read_text())["filas"]]
        (RES / f"madrid-{regla}.json").write_text(json.dumps(filas, ensure_ascii=False, indent=0))


def leer_jsonl(nombre):
    return [json.loads(x) for x in (RES / nombre).read_text().splitlines() if x.strip()]


def ha(x):
    """Miles con espacio, sin decimales: 13 054."""
    return f"{x:_.0f}".replace("_", " ")


def dec(x, n=2):
    """Coma decimal, como el resto del repo: 0,29."""
    return f"{x:.{n}f}".replace(".", ",")


def escala_txt(e):
    return "sin escala" if e == "sin" else f"{e:g} m"


def fila_tabla(nombre, casos, malos, peor, quitado, total, anadido):
    return (f"| {nombre} | {len(malos)} de {casos} | {dec(peor[0])} % ({peor[1]}) | {ha(quitado)} de {ha(total)} ha "
            f"| {dec(anadido, 1)} ha |")


def tabla_evaluar(nombre, filas, solo_incendio):
    print(f"\n### {nombre}\n\n| Variante | Casos > 1 % | Peor caso | Sobrante quitado | Añadido |\n|---|---|---|---|---|")
    inc = [f for f in filas if solo_incendio(f)]
    for v, txt in NOMBRES.items():
        malos = [f for f in inc if f["variantes"][v]["perdida_pct"] > 1]
        peor = max(inc, key=lambda f: f["variantes"][v]["perdida_pct"])
        print(fila_tabla(txt, len(inc), malos, (peor["variantes"][v]["perdida_pct"],
                                                  f"{peor['caso'].split(':')[0]}, {peor['formato']}, {escala_txt(peor['escala'])}"),
                         sum(f["variantes"][v]["sobra_quitada_ha"] for f in inc),
                         sum(f["variantes"]["f1"]["sobra_f1_ha"] for f in inc),
                         sum(f["variantes"][v]["anade_ha"] for f in filas)))
    return inc


def main():
    if len(sys.argv) > 2 and sys.argv[1] == "--compactar-madrid":
        compactar_madrid(sys.argv[2])
        return
    sierra = leer_jsonl("sierra.jsonl")
    tabla_evaluar("Sierra Oeste (ya vista; sin el control del 16 jul)", sierra, lambda f: f["caso"] != "16jul")
    print("\nEl control del 16 jul va aparte: `control_barraco.py` (resultados/control-barraco.txt).")
    r16 = leer_jsonl("r16.jsonl")
    tabla_evaluar("Los 8 incendios de R16", r16, lambda f: f["caso"].endswith(":evento"))
    r22 = leer_jsonl("r22.jsonl")
    print("\n### Las 15 trampas de R22, sin incendio (todo lo marcado sobra)\n\n| Variante | Quita | Añade |\n|---|---|---|")
    total = sum(f["variantes"]["f1"]["ha"] for f in r22)
    for v, txt in NOMBRES.items():
        q = total - sum(f["variantes"][v]["ha"] for f in r22)
        print(f"| {txt} | {ha(q)} de {ha(total)} ha ({dec(q / total * 100, 1)} %) | {dec(sum(f['variantes'][v]['anade_ha'] for f in r22), 1)} ha |")
    print("\n### Madrid (R25): los datos que nadie había visto\n\n| Variante | Casos > 1 % | Peor caso | Sobrante a > 40 m quitado (incendios) | Sobrante añadido (todas las filas) |\n|---|---|---|---|---|")
    for regla, nombre in [*((r, NOMBRES[v]) for r, v in MADRID.items()), *MADRID_R24.items()]:
        f = RES / f"madrid-{regla}.json"
        if not f.exists():
            continue
        filas = json.loads(f.read_text())
        inc = [x for x in filas if x["papel"] == "incendio" and not x.get("aparte")]
        pct = lambda x: x["regla"]["referencia_perdida_pct"] or 0
        malos = [x for x in inc if pct(x) > 1]
        peor = max(inc, key=pct)
        print(fila_tabla(nombre, len(inc), malos, (pct(peor), peor["clave"]),
                         sum(x["regla"]["sobra_lejos_quitada_ha"] for x in inc), sum(x["sobra_lejos_ha"] for x in inc),
                         sum(x["regla"]["sobra_anadida_ha"] for x in filas)))
    print("\nEn Madrid, lo que cada una quita en los controles (sin incendio): "
          + "; ".join(f"{nombre} {ha(sum(x['regla']['sobra_quitada_ha'] for x in json.loads((RES / f'madrid-{r}.json').read_text()) if x['papel'] == 'control' and not x.get('aparte')))} ha"
                      for r, nombre in [*((r, NOMBRES[v]) for r, v in MADRID.items()), *MADRID_R24.items()]
                      if (RES / f"madrid-{r}.json").exists()))
    ident = RES / "madrid-identidad.json"
    if ident.exists():
        filas = json.loads(ident.read_text())
        cambios = sum(1 for x in filas if any(x["regla"][k] for k in ("sobra_quitada_ha", "referencia_perdida_ha",
                                                                        "sobra_anadida_ha", "fuera_del_dominio_quitada_ha")))
        print(f"\nIdentidad (la cadena de R17 sin ganchos) en Madrid: {cambios} filas con cambios de {len(filas)}.")


if __name__ == "__main__":
    main()
