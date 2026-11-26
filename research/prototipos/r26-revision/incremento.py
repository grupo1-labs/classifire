"""R26: qué añaden R19, R20 y R22 sobre R18, y si una guarda de cercanía al «probable» (la de 1 km de R18, aquí
también a 500 m) les quita el riesgo del 23 jul sin quitarles el beneficio.

Por caso: lo que cada regla quita y R18 no (real perdido y falso positivo seguro quitado), entero y solo en los
trozos lejos de todo trozo con «probable» (`lejos_de_probable`: todo «posible», sin fuego a 1 px y a más de
`d` m; es la parte «lejos» de `quitar_sueltos` de R18 con min_ha = 0).

Uso: cd backend && uv run python ../research/prototipos/r26-revision/incremento.py [fechas…] [-o x.jsonl]
"""

import argparse
import json

import comun
import medir
import numpy as np
import r18_regla


def lejos_de_probable(mask, level, fire, escala_m, d_m):
    etiquetas, fuera = r18_regla._sueltos_rapido(mask, level, fire, escala_m, 0.0, d_m)
    return np.isin(etiquetas, np.flatnonzero(fuera) + 1) if fuera.any() else np.zeros_like(mask)


def caso(fecha, formato):
    c = comun.cargar(fecha, formato)
    d = c.dets["burned_area"]
    fire = c.dets["active_fire"].mask
    base, level, e = d.mask, d.level, c.scene.filter_scale_m
    real, lejos, _ = comun.verdad(c)
    ha = lambda m: round(float(m.sum()) * c.px_ha, 2)  # noqa: E731
    det = max(int((base & real).sum()), 1)
    pct = lambda m: round(100 * float((m & real).sum()) / det, 3)  # noqa: E731
    reglas = medir.reglas_que_quitan(c, base, level)
    q18 = reglas["r18_sueltos"]()
    guardas = {d_m: lejos_de_probable(base, level, fire, e, d_m) for d_m in (500.0, 1000.0)}
    fila = {
        "fecha": fecha,
        "formato": formato,
        "grupo": comun.FECHAS[fecha][2],
        "r18": {"real_pct": pct(q18), "lejos_ha": ha(q18 & lejos)},
    }
    union = {k: q18.copy() for k in ("entera", 500.0, 1000.0)}
    for n in ("r19_viejos_018_027", "r20_trozo_debil", "r22_sin_carbon_semilla_cerca"):
        q = reglas[n]()
        extra = q & ~q18
        fila[n] = {"sobre_r18_real_pct": pct(extra), "sobre_r18_lejos_ha": ha(extra & lejos)}
        union["entera"] |= q
        for d_m, g in guardas.items():
            fila[n][f"guarda_{d_m:.0f}m_real_pct"] = pct(extra & g)
            fila[n][f"guarda_{d_m:.0f}m_lejos_ha"] = ha(extra & g & lejos)
            union[d_m] |= q & g
    fila["r18+r19+r20+r22"] = {str(k): {"real_pct": pct(v), "lejos_ha": ha(v & lejos)} for k, v in union.items()}
    return fila


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("fechas", nargs="*", default=list(comun.FECHAS))
    ap.add_argument("--formatos", default=",".join(comun.NORMALES))
    ap.add_argument("-o", default="incremento.jsonl")
    a = ap.parse_args()
    for fecha in a.fechas:
        for formato in a.formatos.split(","):
            fila = caso(fecha, formato)
            with (comun.SALIDA / a.o).open("a") as f:
                f.write(json.dumps(fila, ensure_ascii=False) + "\n")
            print(json.dumps(fila, ensure_ascii=False), flush=True)
