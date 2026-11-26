"""R26: R19 y R22 con la guarda de 500 m de `incremento.py`, solas y juntas (sin R18), en todas las baterías de
Sierra Oeste de la revisión. Son las únicas que aguantan las 56 filas de los incendios de R16 (`r16_guarda.py`).

Uso: cd backend && uv run python ../research/prototipos/r26-revision/guarda_sola.py [fechas…] [--formatos …]
"""

import argparse
import json

import comun
import incremento
import medir


def caso(fecha, formato):
    c = comun.cargar(fecha, formato)
    d = c.dets["burned_area"]
    fire = c.dets["active_fire"].mask
    base, level, e = d.mask, d.level, c.scene.filter_scale_m
    real, lejos, t = comun.verdad(c)
    ha = lambda m: round(float(m.sum()) * c.px_ha, 2)  # noqa: E731
    det = max(int((base & real).sum()), 1)
    reglas = medir.reglas_que_quitan(c, base, level)
    g = incremento.lejos_de_probable(base, level, fire, e, 500.0)
    q19, q22 = reglas["r19_viejos_018_027"]() & g, reglas["r22_sin_carbon_semilla_cerca"]() & g
    fila = {"fecha": fecha, "formato": formato, "grupo": comun.FECHAS[fecha][2]}
    for n, q in {"r19_guarda_500m": q19, "r22_guarda_500m": q22, "r19_r22_guarda_500m": q19 | q22}.items():
        fila[n] = {
            "real_pct": round(100 * float((q & real).sum()) / det, 3),
            "quitado_ha": ha(q),
            "lejos_ha": ha(q & lejos),
        }
        if t is not None:
            ref = t["burned"] & t["domain"]
            fila[n]["ems_dia_pct"] = round(100 * float((q & ref).sum()) / max(int((base & ref).sum()), 1), 3)
    return fila


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("fechas", nargs="*", default=list(comun.FECHAS))
    ap.add_argument("--formatos", default=",".join(comun.NORMALES + comun.JPEG_EXTRA))
    ap.add_argument("-o", default="guarda_sola.jsonl")
    a = ap.parse_args()
    for fecha in a.fechas:
        for formato in a.formatos.split(","):
            fila = caso(fecha, formato)
            with (comun.SALIDA / a.o).open("a") as f:
                f.write(json.dumps(fila, ensure_ascii=False) + "\n")
            print(json.dumps(fila, ensure_ascii=False), flush=True)
