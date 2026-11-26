"""Sensibilidad al umbral de NBR del área quemada (`THRESHOLD`, −0,1, ajustado en Sierra Oeste): se cambia la
constante en memoria (sin tocar backend/src) y se mide igual que `medir.py`.

Uso, desde backend/: uv run python ../research/prototipos/r16-generalizacion/umbral.py [-o umbral.json]
La tabla: python3 research/prototipos/r16-generalizacion/umbral.py --tabla umbral.json
"""
import argparse
import json
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import medir  # noqa: E402
from incendios import INCENDIOS  # noqa: E402
from wildfire.core.detectors import burned_area  # noqa: E402

UMBRALES = (-0.15, -0.1, -0.05, 0.0)


def tabla(filas):
    """La tabla en Markdown: por incendio y caso, IoU / OE / error de área y el área del control, por umbral."""
    from collections import defaultdict
    by = defaultdict(dict)
    for r in filas:
        by[(r["incendio"], r["caso"], r["dia"])][r["umbral"]] = r
    us = sorted({r["umbral"] for r in filas})
    print("| Incendio | Caso | " + " | ".join(f"NBR < {u:g}: IoU / OE / error / control (ha)" for u in us) + " |")
    print("|" + " --- |" * (len(us) + 2))
    for f in INCENDIOS:
        for caso in ("png-lineal", "cb-por-defecto"):
            ev, ct = by.get((f["id"], caso, "evento")), by.get((f["id"], caso, "control"))
            if not ev:
                continue
            cel = [f"{ev[u]['iou']:.2f} / {100 * ev[u]['oe']:.0f} % / {ev[u]['area_err_pct']:+.0f} % / {ct[u]['quemado_ha']:.0f}"
                   for u in us]
            print(f"| {f['id']} | {caso} | " + " | ".join(cel).replace(".", ",") + " |")


def main():
    if "--tabla" in sys.argv:
        tabla(json.loads(Path(sys.argv[-1]).read_text()))
        return
    p = argparse.ArgumentParser()
    p.add_argument("-o", "--salida", type=Path, default=AQUI / "umbral.json")
    p.add_argument("--casos", default="png-lineal,cb-por-defecto")
    a = p.parse_args()
    filas = []
    for u in UMBRALES:
        burned_area.THRESHOLD = u
        for f in INCENDIOS:
            for caso in a.casos.split(","):
                control = {}
                for dia in ("control", "evento"):
                    fila, b = medir.medir(f, dia, caso, None, [], False, control)
                    control[(f["id"], caso, None)] = b
                    r = {k: fila.get(k) for k in ("incendio", "dia", "caso", "iou", "ce", "oe", "area_err_pct",
                                                  "quemado_ha", "falta_ha")}
                    r["umbral"] = u
                    r["sobra"] = {z: {k: v["ha"] for k, v in c.items()} for z, c in fila["sobra"].items()}
                    filas.append(r)
                    print(u, f["id"], caso, dia, r["quemado_ha"], r["iou"], r["ce"], r["oe"], flush=True)
        a.salida.write_text(json.dumps(filas, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
