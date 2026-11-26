"""Comprueba que las filas de `medir.py` reproducen las de R25: la línea base (IoU, lo que sobra a > 40 m, lo
detectado) y la regla `trozos_claros` (lo quitado y lo perdido) caso a caso, con `resultados-trozos_claros*.json`
de `research/prototipos/r25-madrid/`.

Uso: python3 research/prototipos/r27-reglas-madrid/comprobar.py
"""

import json
from pathlib import Path

AQUI = Path(__file__).resolve().parent
DATOS = AQUI.parents[2] / "data/external/r27-madrid"
R25 = next(
    p
    for p in (AQUI.parent / "r25-madrid", Path("~/noche/r25/wt/research/prototipos/r25-madrid"))
    if (p / "resultados-trozos_claros.json").exists()
)


def main():
    malas, vistas = [], 0
    for lista, sufijo in (("madrid", ""), ("sierra", "-sierra")):
        ruta = DATOS / f"{lista}.jsonl"
        if not ruta.exists():
            continue
        suyas = {
            f["clave"]: f
            for f in json.loads((R25 / f"resultados-trozos_claros{sufijo}.json").read_text())["filas"]
        }
        for linea in ruta.read_text().splitlines():
            f = json.loads(linea)
            r = suyas.get(f["clave"])
            if r is None:
                continue
            vistas += 1
            pares = [
                ("iou", f["base"]["iou"], r["iou"]),
                ("sobra_lejos_ha", f["base"]["sobra_lejos_ha"], r["sobra_lejos_ha"]),
                ("detectado_ha", f["base"]["detectado_ha"], r["detectado_ha"]),
            ]
            pares += [
                (k, f["variantes"]["R25"][k], r["regla"][k])
                for k in (
                    "sobra_quitada_ha",
                    "referencia_perdida_ha",
                    "referencia_perdida_pct",
                    "fuera_del_dominio_quitada_ha",
                )
            ]
            malas += [(f["clave"], k, a, b) for k, a, b in pares if a != b]
    for m in malas:
        print("distinto:", *m)
    print(f"{vistas} casos comparados con R25; {len(malas)} cifras distintas.")


if __name__ == "__main__":
    main()
