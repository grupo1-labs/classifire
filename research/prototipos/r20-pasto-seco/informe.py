"""R20: las tablas del entregable a partir de la tabla por trozo (data/external/r20-tabla) y de los JSON del
prototipo. No mide imágenes: solo cuenta. Escribe resultados.json junto al script e imprime las tablas.

Uso: uv run --with numpy python research/prototipos/r20-pasto-seco/informe.py
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import comun

WC = {10: "arbolado", 20: "matorral", 30: "pasto", 40: "cultivo", 50: "urbano", 60: "suelo desnudo", 80: "agua"}
# Los cuatro del encargo en la tabla por caso; los seis están en resultados.json.
FORMATOS = ("png-lineal", "cb-por-defecto", "jpg", "cb-por-defecto-60m")
REGLAS = {
    "trozo_debil": lambda t: t["nbr_p10"] > -0.16,
    "trozo_debil_-0,15": lambda t: t["nbr_p10"] > -0.15,
    "trozo_debil_-0,17": lambda t: t["nbr_p10"] > -0.17,
    "debil_o_nir_alto": lambda t: (t["nbr_p10"] > -0.16) | (t["b8a_mean"] > 0.22),
    "nir_alto_0,20": lambda t: t["b8a_mean"] > 0.2,
    "nir_alto_0,18": lambda t: t["b8a_mean"] > 0.18,
    "todo_posible": lambda t: t["frac_high"] == 0,
    "debil_y_lejos": lambda t: (t["frac_high"] == 0) & (t["nbr_p10"] > -0.18) & (t["dist_main_m"] > 500),
    "posible_lejos": lambda t: (t["frac_high"] == 0) & (t["dist_main_m"] > 500),
    "sin_carbon_frente_al_mayor": lambda t: t["char_frac"] <= 0.16,
}


def f(x, d=1):
    return f"{x:,.{d}f}".replace(",", " ").replace(".", ",").replace(" ", ".")


def resumen_regla(t, res, quitar):
    med = comun.medir(t, res, quitar & (t["touches_fire"] == 0))
    out = {}
    for nombre, grupo in (("muestra", comun.MUESTRA), ("fuera", comun.FUERA)):
        v = {k: x for k, x in med.items() if k[0] in grupo}
        peor = max(v, key=lambda k: v[k]["perdida_pct"])
        out[nombre] = {"fp_quitado_ha": sum(x["fp_quitado_ha"] for x in v.values()),
                       "fp_total_ha": sum(x["fp_total_ha"] for x in v.values()),
                       "q_perdido_ha": sum(x["q_perdido_ha"] for x in v.values()),
                       "ajeno_quitado_ha": sum(x["ajeno_quitado_ha"] for x in v.values()),
                       "peor_perdida_pct": v[peor]["perdida_pct"], "peor_caso": "/".join(peor)}
    return med, out


def main():
    t, res = comun.leer()
    resultados = {"reglas": {}, "por_caso": {}, "cobertura": {}}
    print("## Reglas (sumas sobre los 6 formatos; peor = el mayor % de pérdida de un caso)\n")
    print("| Regla | FP quitado muestra ha | Peor pérdida muestra % | FP quitado fuera ha | Peor pérdida fuera % | Caso peor fuera | Cumple |")
    print("| --- | --- | --- | --- | --- | --- | --- |")
    for nombre, regla in REGLAS.items():
        med, s = resumen_regla(t, res, regla(t))
        resultados["reglas"][nombre] = s
        resultados["por_caso"][nombre] = {"/".join(k): v for k, v in med.items()}
        m, o = s["muestra"], s["fuera"]
        print(f"| `{nombre}` | {f(m['fp_quitado_ha'],0)} de {f(m['fp_total_ha'],0)} | {f(m['peor_perdida_pct'],2)} | "
              f"{f(o['fp_quitado_ha'],0)} de {f(o['fp_total_ha'],0)} | {f(o['peor_perdida_pct'],2)} | {o['peor_caso']} | "
              f"{'sí' if o['peor_perdida_pct'] <= 1 else 'no'} |")

    print("\n## Trozo débil por caso\n")
    med = resultados["por_caso"]["trozo_debil"]
    print("| Escena | Formato | Error quitado ha | Error total ha | Quemado perdido ha | Pérdida % | Ajeno quitado ha |")
    print("| --- | --- | --- | --- | --- | --- | --- |")
    for e in comun.MUESTRA + comun.FUERA:
        for fo in FORMATOS:
            v = med.get(f"{e}/{fo}")
            if v:
                print(f"| {e} | {fo} | {f(v['fp_quitado_ha'])} | {f(v['fp_total_ha'])} | {f(v['q_perdido_ha'])} | "
                      f"{f(v['perdida_pct'],2)} | {f(v['ajeno_quitado_ha'])} |")

    print("\n## Qué quita el trozo débil, por cobertura de WorldCover 2021 (png-lineal, solo para entender)\n")
    sel = (t["nbr_p10"] > -0.16) & (t["touches_fire"] == 0) & (t["formato"] == "png-lineal")
    print("| Escena | " + " | ".join(WC.values()) + " |")
    print("| --- |" + " --- |" * len(WC))
    for e in comun.MUESTRA + comun.FUERA:
        m = t["escena"] == e
        fila, cob = [], {}
        for c, nombre in WC.items():
            tot = (t["fp_px"][m & (t["formato"] == "png-lineal") & (t["wc"] == c)]).sum() * 0.04
            q = (t["fp_px"][m & sel & (t["wc"] == c)]).sum() * 0.04
            cob[nombre] = {"error_total_ha": tot, "error_quitado_ha": q}
            fila.append(f"{f(q,0)} de {f(tot,0)}")
        resultados["cobertura"][e] = cob
        print(f"| {e} | " + " | ".join(fila) + " |")

    (HERE / "resultados.json").write_text(json.dumps(resultados, indent=1, ensure_ascii=False, default=float))


if __name__ == "__main__":
    main()
