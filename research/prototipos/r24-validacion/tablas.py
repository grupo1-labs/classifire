"""R24: las tablas del entregable desde data/external/r24-validacion/*.jsonl.

    python3 tablas.py [--peores N] [--json resumen.json]

Por variante (cada regla sola, la secuencia acumulada y la completa sin cada una) y por batería:
- FP quitado: ha y % del FP que marca la cadena de hoy;
- quemado de referencia perdido: el peor caso y cuántos casos pasan del 1 %, en % de lo que la cadena ya detecta (el
  criterio de R05) y en % de toda la referencia (más laxo donde se detecta poco, como Trancoso o Tenerife);
- en las baterías con cicatrices de EFFIS (R16), lo quitado de ellas; en las que añaden, lo añadido.
"""

import argparse
import json
from collections import defaultdict
from pathlib import Path

DATOS = Path(__file__).resolve().parents[3] / "data/external/r24-validacion"
CRITERIO = 1.0


def filas():
    out = []
    for b in ("sierra", "r16", "trampas", "exportaciones"):
        f = DATOS / f"{b}.jsonl"
        if f.exists():
            out += [json.loads(x) for x in f.read_text().splitlines()]
    return out


def pct_det(x, n):
    """El quemado de la referencia perdido, en % del que la cadena de hoy ya detecta: el criterio de R05 (§4, «(b)»:
    el 1 % del quemado de EMS que ve el ingenuo)."""
    return x["v"][n]["ref_perdido_pct"]


def pct_ems(x, n):
    """El quemado de la referencia perdido, en % de toda la referencia (más laxo donde se detecta poco)."""
    return 100 * x["v"][n]["ref_perdido_ha"] / x["ref_ha"] if x.get("ref_ha") else 0.0


def grupo(x):
    """La batería con la que se juzga una fila."""
    if x["bateria"] == "sierra":
        return (
            "sierra-en"
            if x["muestra"] == "en"
            else ("tres-cantos" if x["id"].startswith("tc") else "sierra-fuera")
        )
    if x["bateria"] == "exportaciones":
        return "exportaciones-24jul"
    if x["bateria"] == "r16":
        return "r16-evento" if x["dia"] == "evento" else "r16-control"
    return "trampas"


def resumen(fs):
    nombres = list(fs[0]["v"])
    tab = {}
    for g in sorted({grupo(x) for x in fs}):
        gs = [x for x in fs if grupo(x) == g]
        for n in nombres:
            fp0 = sum(x["base_fp_ha"] for x in gs)
            d = dict(
                casos=len(gs),
                fp_base_ha=round(fp0, 1),
                fp_quitado_ha=round(sum(x["v"][n]["fp_quitado_ha"] for x in gs), 1),
                quitado_ha=round(sum(x["v"][n]["quitado_ha"] for x in gs), 1),
                anadido_ha=round(sum(x["v"][n]["anadido_ha"] for x in gs), 1),
                anadido_fp_ha=round(sum(x["v"][n]["anadido_fp_ha"] for x in gs), 1),
                trozos_base=sum(x["base_trozos"] for x in gs),
                trozos=sum(x["v"][n]["trozos"] for x in gs),
            )
            d["fp_quitado_pct"] = round(100 * d["fp_quitado_ha"] / fp0, 1) if fp0 else None
            con_ref = [x for x in gs if "ref_perdido_pct" in x["v"][n]]
            if con_ref:
                peor = max(con_ref, key=lambda x: pct_det(x, n))
                d["ref_perdido_ha"] = round(sum(x["v"][n]["ref_perdido_ha"] for x in con_ref), 1)
                d["anadido_ref_ha"] = round(sum(x["v"][n]["anadido_ref_ha"] for x in con_ref), 1)
                d["peor_pct"] = pct_det(peor, n)
                d["peor_caso"] = f"{peor['id']} {peor['dia']} {peor['caso']} {peor['escala']}"
                d["casos_sobre_1pct"] = sum(pct_det(x, n) > CRITERIO for x in con_ref)
                d["peor_pct_ems"] = round(max(pct_ems(x, n) for x in con_ref), 3)
                d["casos_sobre_1pct_ems"] = sum(pct_ems(x, n) > CRITERIO for x in con_ref)
            con_iou = [x for x in gs if x.get("base_iou") is not None and x["v"][n].get("iou") is not None]
            if con_iou:
                dif = [x["v"][n]["iou"] - x["base_iou"] for x in con_iou]
                d["iou_dif_media"], d["iou_dif_min"] = round(sum(dif) / len(dif), 4), round(min(dif), 4)
            if any("viejas_quitado_ha" in x["v"][n] for x in gs):
                d["viejas_base_ha"] = round(sum(x.get("base_viejas_ha", 0) for x in gs), 1)
                d["viejas_quitado_ha"] = round(sum(x["v"][n].get("viejas_quitado_ha", 0) for x in gs), 1)
            tab[(g, n)] = d
    return tab, nombres


def por_incendio(fs, n):
    """En R16 (día de EMS): el peor % perdido por incendio para la variante n."""
    out = defaultdict(float)
    for x in fs:
        if grupo(x) == "r16-evento":
            out[x["id"]] = max(out[x["id"]], pct_det(x, n))
    return dict(out)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--json", type=Path)
    p.add_argument("--sin", nargs="*", default=[], help="ids que no entran (p. ej. tenerife-2023)")
    p.add_argument("--incendios", action="store_true")
    p.add_argument("--formatos", nargs="*", default=[], help="variantes para la tabla por batería y formato")
    a = p.parse_args()
    fs = [x for x in filas() if x["id"] not in a.sin]
    tab, nombres = resumen(fs)
    grupos = sorted({g for g, _ in tab})
    print(f"{len(fs)} casos: " + ", ".join(f"{g} {tab[(g, nombres[0])]['casos']}" for g in grupos))
    for g in grupos:
        print(f"\n## {g}")
        print(
            "| variante | FP quitado (ha) | % del FP | perdido (ha) | peor % (caso) | casos > 1 % | peor % de toda la referencia (casos > 1 %) | añadido (ha) | añadido FP | cicatrices EFFIS quitadas | trozos | ΔIoU media (mín) |"
        )
        print("|---|---|---|---|---|---|---|---|---|---|---|---|")
        for n in nombres:
            d = tab[(g, n)]
            print(
                f"| {n} | {d['fp_quitado_ha']:.0f} de {d['fp_base_ha']:.0f} | {d['fp_quitado_pct']} | "
                f"{d.get('ref_perdido_ha', '—')} | {d.get('peor_pct', '—')} ({d.get('peor_caso', '')}) | "
                f"{d.get('casos_sobre_1pct', '—')} | {d.get('peor_pct_ems', '—')} ({d.get('casos_sobre_1pct_ems', '—')}) | {d['anadido_ha']:.0f} | {d['anadido_fp_ha']:.0f} | "
                f"{d.get('viejas_quitado_ha', '—')} de {d.get('viejas_base_ha', '—')} | {d['trozos_base']}→{d['trozos']} | {d.get('iou_dif_media', '—')} ({d.get('iou_dif_min', '—')}) |"
            )
    if a.incendios:
        print("\n## R16, peor % perdido por incendio")
        ids = sorted({x["id"] for x in fs if grupo(x) == "r16-evento"})
        print("| variante | " + " | ".join(ids) + " |")
        print("|---" * (len(ids) + 1) + "|")
        for n in nombres:
            pi = por_incendio(fs, n)
            print(f"| {n} | " + " | ".join(f"{pi.get(i, 0):.2f}" for i in ids) + " |")
    for n in a.formatos:
        print(f"\n## {n}: peor % perdido (de lo detectado) por batería y formato (sin escala / con escala)")
        con = [x for x in fs if "ref_perdido_ha" in x["v"][n]]
        cs = sorted({x["caso"] for x in con})
        print("| batería | " + " | ".join(cs) + " |")
        print("|---" * (len(cs) + 1) + "|")
        for g in sorted({grupo(x) for x in con}):
            celdas = []
            for c in cs:
                par = [
                    max(
                        (
                            pct_det(x, n)
                            for x in con
                            if grupo(x) == g and x["caso"] == c and (x["escala"] is None) == sin
                        ),
                        default=None,
                    )
                    for sin in (True, False)
                ]
                celdas.append(" / ".join("—" if v is None else f"{v:.2f}" for v in par))
            print(f"| {g} | " + " | ".join(celdas) + " |")
    if a.json:
        a.json.write_text(
            json.dumps({f"{g}|{n}": d for (g, n), d in tab.items()}, indent=1, ensure_ascii=False)
        )


if __name__ == "__main__":
    main()
