"""Junta los recuperar_*.json en las tablas del entregable (Markdown por la salida estándar) y en resumen.json.

uv run --project backend python research/prototipos/r23-omision/resumen.py
"""

import json
import sys
from pathlib import Path

AQUI = Path(__file__).parent
sys.path.insert(0, str(AQUI))
from comun import EN_MUESTRA, FORMATOS, FUERA


def cargar():
    res = {}
    for f in sorted(AQUI.glob("recuperar*_*.json")):  # todas las rondas
        for fecha, x in json.loads(f.read_text()).items():
            for formato, variantes in x.items():
                res.setdefault(fecha, {}).setdefault(formato, {}).update(variantes)
    return res


def coma(x, d=1):
    return f"{x:,.{d}f}".replace(",", " ").replace(".", ",")


def resumir(res):
    variantes = sorted({k for x in res.values() for y in x.values() for k in y if k != "base"})
    out = {}
    for n in variantes:
        def filas(fechas, n=n):
            return [(f, fm) for f in fechas for fm in FORMATOS if n in res.get(f, {}).get(fm, {})]
        dm = {f"{f}/{fm}": res[f][fm][n]["d_iou"] for f, fm in filas(EN_MUESTRA)}
        fuera = [res[f][fm][n] | {"fila": f"{f}/{fm}", "ref_base_ha": res[f][fm]["base"]["ref_ha"]}
                 for f, fm in filas(FUERA)]
        ctrl = [res[f][fm][n] for f, fm in filas(("16jul",))]
        d23 = [res["23jul"][fm][n]["d_iou"] for fm in FORMATOS if n in res.get("23jul", {}).get(fm, {})]
        quita_pct = [100 * x["quita_ref_ha"] / x["ref_base_ha"] for x in fuera if x["ref_base_ha"] > 0]
        out[n] = {
            "d_iou_medio": sum(dm.values()) / len(dm), "d_iou_min": min(dm.values()), "d_iou_max": max(dm.values()),
            "d_iou_png_lineal": {k: v for k, v in dm.items() if k.endswith("png-lineal")},
            "fuera_anade_ref_ha": sum(x["anade_ref_ha"] for x in fuera),
            "fuera_anade_fp_ha": sum(x["anade_fuera_ha"] for x in fuera),
            "fuera_anade_total_ha": sum(x["anade_ha"] for x in fuera),
            "fuera_quita_ref_pct_max": max(quita_pct) if quita_pct else 0.0,
            "d_iou_23jul_min": min(d23) if d23 else None, "d_iou_23jul_max": max(d23) if d23 else None,
            "control_anade_fp_ha": sum(x["anade_fuera_ha"] for x in ctrl),
            "control_anade_total_ha": sum(x["anade_ha"] for x in ctrl),
            "filas_fuera": len(fuera), "filas_muestra": len(dm),
        }
    return out


def tabla(out):
    print("| Regla | Muestra: ΔIoU medio (mín … máx), 8 filas | ΔIoU 24/26 jul png-lineal | 23 jul: ΔIoU (mín … máx) | "
          "Fuera: + ref ha | Fuera: + FP ha | Fuera: − ref % máx | Control 16 jul: + FP ha |")
    print("| --- | --- | --- | --- | --- | --- | --- | --- |")
    for n, x in sorted(out.items(), key=lambda kv: -kv[1]["d_iou_medio"]):
        png = " / ".join(f"{v:+.3f}".replace(".", ",").replace("-", "−") for v in x["d_iou_png_lineal"].values())
        d23 = (f"{x['d_iou_23jul_min']:+.3f} … {x['d_iou_23jul_max']:+.3f}" if x["d_iou_23jul_min"] is not None
               else "—")
        print(f"| `{n}` | {x['d_iou_medio']:+.4f} ({x['d_iou_min']:+.3f} … {x['d_iou_max']:+.3f}) | {png} | {d23} | "
              f"{coma(x['fuera_anade_ref_ha'])} | {coma(x['fuera_anade_fp_ha'])} | {coma(x['fuera_quita_ref_pct_max'], 2)} | "
              f"{coma(x['control_anade_fp_ha'])} |".replace("+0.", "+0,").replace("-0.", "−0,"))


if __name__ == "__main__":
    res = cargar()
    out = resumir(res)
    (AQUI / "resumen.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    tabla(out)
