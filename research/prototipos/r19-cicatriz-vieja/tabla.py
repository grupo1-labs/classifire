"""R19: tablas en Markdown para cicatriz-vieja.md a partir de resultados_regla.json y resultados_reglas.json.

Uso (desde esta carpeta): python3 tabla.py
"""

import json
from pathlib import Path

AQUI = Path(__file__).resolve().parent
FORMATO = {"real-analitica-png": "Real analítica PNG", "real-basica-png": "Real básica PNG",
           "real-basica-jpg": "Real básica JPEG", "png-lineal": "PNG", "cb-por-defecto": "CB PNG", "cb-por-defecto-jpg": "CB JPEG",
           "cb-por-defecto-60m": "CB 60 m", "cb-por-defecto-60m-jpg": "CB 60 m JPEG"}


def ha(x):
    return f"{x:,.0f}".replace(",", ".")


def pct(x):
    return f"{x:.2f}".replace(".", ",")


def por_caso(nombre="resultados_regla.json"):
    r = json.loads((AQUI / nombre).read_text())
    print("| Fecha | Entrada | Muestra | Final ha | Vieja quitada / total ha | FP quitado / total ha | "
          "Ajeno fresco quitado ha | Referencia perdida ha (%) | s |")
    print("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for c, f in r.items():
        fecha, formato = c.split("__")
        fecha = ("TC " if fecha.startswith("tres") else "") + fecha[-5:]
        formato = formato.split("@")[0]
        v = f["por_clase"]["viejo"]
        print(f"| {fecha} | {FORMATO.get(formato, formato)} | {'sí' if f['muestra'] else 'no'} | {ha(f['final_ha'])} | "
              f"{ha(v[0])} / {ha(v[1])} | {ha(f['fp_quitado_ha'])} / {ha(f['fp_ha'])} | "
              f"{ha(f['por_clase']['ajeno'][0])} | {ha(f['ref_perdido_ha'])} ({pct(f['ref_perdido_pct'])}) | "
              f"{pct(f['segundos'])} |")


def resumen():
    r = json.loads((AQUI / "resultados_reglas.json").read_text())["propuesta_b8a_y_b12"]
    print("| Ajuste → validación | Umbrales B8A / B12 | Peor % perdido | Vieja quitada / total ha | FP quitado ha | "
          "Ajeno fresco quitado ha |")
    print("| --- | --- | --- | --- | --- | --- |")
    filas = [("Muestra → muestra", r["en_muestra"]), ("Muestra → fuera de muestra", r["fuera_de_muestra"]),
             ("Sierra Oeste → Tres Cantos", r["sin_tres_cantos"])]
    filas += [(f"Sin {f[-5:] if f.startswith('sierra') else 'TC ' + f[-5:]} → {f[-5:]}", v)
              for f, v in r["dejando_fuera"].items()]
    for n, v in filas:
        u = v["umbrales"]
        print(f"| {n} | {pct(u['B8A'])} / {pct(u['B12'])} | {pct(v['peor_pct'])} | {ha(v['viejo_quitado_ha'])} / "
              f"{ha(v['viejo_ha'])} | {ha(v['fp_quitado_ha'])} | {ha(v['ajeno_quitado_ha'])} |")


def totales(nombre):
    r = json.loads((AQUI / nombre).read_text())
    for lado, en in (("muestra", True), ("fuera", False)):
        f = [v for v in r.values() if v["muestra"] == en]
        print(f"{nombre} {lado}: peor {pct(max(v['ref_perdido_pct'] for v in f))} %, vieja "
              f"{ha(sum(v['por_clase']['viejo'][0] for v in f))} / {ha(sum(v['por_clase']['viejo'][1] for v in f))}, "
              f"FP {ha(sum(v['fp_quitado_ha'] for v in f))} / {ha(sum(v['fp_ha'] for v in f))}, ajeno "
              f"{ha(sum(v['por_clase']['ajeno'][0] for v in f))}, ref perdida {ha(sum(v['ref_perdido_ha'] for v in f))} ha")


if __name__ == "__main__":
    por_caso()
    print()
    resumen()
    print()
    totales("resultados_regla.json")
    totales("resultados_regla_final.json")
    print()
    por_caso("resultados_regla_sin_escala.json")
