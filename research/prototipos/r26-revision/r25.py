"""R26 sobre R25: `trozos_claros` (copia literal en ajenas/) con la misma vara que las demás: sola, sobre la serie
de R17, R19, R20, R22 y R18, y con la guarda de 500 m de `incremento.py`. Su umbral de brillo (0,11) es absoluto,
así que también va por la batería de render.

Uso: cd backend && uv run python ../research/prototipos/r26-revision/r25.py [fechas…] [--formatos …] [-o x.jsonl]
"""

import argparse
import json

import comun
import incremento
import medir
import numpy as np
import r25_regla_trozos_claros as r25


def caso(fecha, formato):
    c = comun.cargar(fecha, formato)
    d = c.dets["burned_area"]
    fire = c.dets["active_fire"].mask
    base, level, e = d.mask, d.level, c.scene.filter_scale_m
    real, lejos, _ = comun.verdad(c)
    ha = lambda m: round(float(m.sum()) * c.px_ha, 2)  # noqa: E731
    det = max(int((base & real).sum()), 1)
    pct = lambda m: round(100 * float((m & real).sum()) / det, 3)  # noqa: E731
    q25 = base & ~r25.trozos_claros(c.scene, c.dets)
    reglas = medir.reglas_que_quitan(c, base, level)
    serie = np.logical_or.reduce([reglas[n]() for n in medir.SERIE])
    g500 = incremento.lejos_de_probable(base, level, fire, e, 500.0)
    fila = {"fecha": fecha, "formato": formato, "grupo": comun.FECHAS[fecha][2], "fuego_ha": ha(fire)}
    for nombre, q in {
        "r25_trozos_claros": q25,
        "r25_con_guarda_500m": q25 & g500,
        "r19_r20_r22_r18_mas_r25": serie | q25,
        "r19_r20_r22_r18": serie,
    }.items():
        fila[nombre] = {"quitado_ha": ha(q), "real_pct": pct(q), "real_ha": ha(q & real), "lejos_ha": ha(q & lejos)}
    return fila


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("fechas", nargs="*", default=list(comun.FECHAS))
    ap.add_argument("--formatos", default=",".join(comun.NORMALES))
    ap.add_argument("-o", default="r25.jsonl")
    a = ap.parse_args()
    for fecha in a.fechas:
        for formato in a.formatos.split(","):
            fila = caso(fecha, formato)
            with (comun.SALIDA / a.o).open("a") as f:
                f.write(json.dumps(fila, ensure_ascii=False) + "\n")
            print(json.dumps(fila, ensure_ascii=False), flush=True)
