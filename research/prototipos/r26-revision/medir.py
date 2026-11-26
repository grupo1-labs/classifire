"""R26: todas las reglas de la noche, tal cual, con una sola vara. Por caso (fecha × formato) y regla:

- quitado (ha), real perdido (ha y % de lo real que marca la cadena), falso positivo seguro quitado (lejos de EMS);
- con verdad de la misma adquisición (23, 24 y 26 jul): EMS perdido en % del área de referencia (`a_ref`) e IoU;
- la combinación de las reglas que quitan, aplicadas en serie (R17 en la cadena, después R19, R20, R22 y R18).

Uso: cd backend && uv run python ../research/prototipos/r26-revision/medir.py [fechas…] [--formatos a,b] [-o x.jsonl]
Cada fila va a data/external/r26-revision/<salida> (JSONL), para no perder nada si se corta.
"""

import argparse
import json
import time

import comun
import numpy as np
import r16_reglas
import r18_regla
import r19_regla
import r20_regla
import r22_reglas
import r23_reglas

from tests.acceptance import r09_ref
from wildfire.core.detectors import burned_area as ba


def reglas_que_quitan(c, mask, level):
    """nombre → máscara de lo que quita, sobre (mask, level). La cadena de R17 va aparte (necesita la escena)."""
    s, fire = c.scene, c.dets["active_fire"].mask
    b = s.bands
    e = s.filter_scale_m
    return {
        "r16_pequenos_posibles": lambda: r16_reglas.trozos_pequenos_posibles(mask, level, e),
        "r18_sueltos": lambda: r18_regla.quitar_sueltos(mask, level, fire, e).quitado,
        "r19_viejos_018_027": lambda: r19_regla.trozos_viejos(mask, b["B8A"], b["B12"]),
        "r19_viejos_017_026": lambda: r19_regla.trozos_viejos(mask, b["B8A"], b["B12"], 0.17, 0.26),
        "r20_trozo_debil": lambda: r20_regla.trozo_debil(mask, fire, b)[1],
        "r22_sin_carbon_semilla_cerca": lambda: (
            mask & ~r22_reglas.trozo_sin_carbon_semilla_cerca(b, s.valid, e, fire, mask)[1]
        ),
    }


SERIE = ("r19_viejos_018_027", "r20_trozo_debil", "r22_sin_carbon_semilla_cerca", "r18_sueltos")


def medir(fecha, formato):
    t0 = time.time()
    c = comun.cargar(fecha, formato)
    d = c.dets["burned_area"]
    fire = c.dets["active_fire"].mask
    base, level = d.mask, d.level
    assert (comun.cadena(c.scene, fire) == base).all(), "la cadena copiada no da lo de la aplicación"
    real, lejos, t = comun.verdad(c)
    dom, ref, a_ref = (None, None, None) if t is None else (t["domain"], t["burned"], t["a_ref_ha"])
    ha = lambda m: round(float(m.sum()) * c.px_ha, 2)  # noqa: E731
    fila = {
        "fecha": fecha,
        "formato": formato,
        "grupo": comun.FECHAS[fecha][2],
        "escala": c.scene.scale_m,
        "filtro_m": c.scene.filter_scale_m,
        "base_ha": ha(base),
        "real_ha": ha(base & real),
        "lejos_ha": ha(base & lejos),
        "fuego_ha": ha(fire),
        "a_ref_ha": a_ref,
        "reglas": {},
    }
    if dom is not None:
        fila["iou"] = round(r09_ref.burned_area_metrics(base, t)["iou"], 4)

    def anota(nombre, quita, anade=None):
        r = {
            "quitado_ha": ha(quita),
            "real_perdido_ha": ha(quita & real),
            "real_perdido_pct": round(100 * float((quita & real).sum()) / max(int((base & real).sum()), 1), 3),
            "lejos_quitado_ha": ha(quita & lejos),
            "gris_quitado_ha": ha(quita & ~real & ~lejos),
        }
        if anade is not None:
            r |= {
                "anadido_ha": ha(anade),
                "anadido_real_ha": ha(anade & real),
                "anadido_lejos_ha": ha(anade & lejos),
            }
        if dom is not None:
            nuevo = (base & ~quita) | (anade if anade is not None else False)
            r["ems_dia_perdido_ha"] = ha(quita & ref & dom)
            r["ems_dia_perdido_pct_aref"] = round(100 * float((quita & ref & dom).sum()) * c.px_ha / a_ref, 3)
            r["iou"] = round(r09_ref.burned_area_metrics(nuevo, t)["iou"], 4)
        fila["reglas"][nombre] = r
        return quita

    quitas = {}
    for nombre, f in reglas_que_quitan(c, base, level).items():
        quitas[nombre] = anota(nombre, f())
    q17 = comun.cadena(c.scene, fire, **comun.ganchos_r17())
    # Puede añadir: al quitar la orilla cambian el trozo mayor y el carbón de referencia de la cadena
    quitas["r17_orilla_de_agua"] = anota("r17_orilla_de_agua", base & ~q17, q17 & ~base)
    # R23 añade: sobre la máscara final, como recomienda (después del cierre)
    domain, (_, b8a, b12) = ba._fill_overlay(c.scene)
    suma = b8a + b12
    nbr = np.divide(b8a - b12, suma, out=np.zeros_like(suma), where=suma > 0)
    q23 = r23_reglas.recuperar_borde(base, nbr, suma, domain, c.scene.filter_scale_m)
    anota("r23_recuperar_borde", np.zeros_like(base), q23 & ~base)
    # En serie: R17 dentro de la cadena y después, sobre lo que queda, R19, R20, R22 y R18
    m, lv = q17.copy(), np.where(q17, level, 0).astype(level.dtype)
    for nombre in SERIE:
        quita = reglas_que_quitan(c, m, lv)[nombre]()
        m &= ~quita
        lv = np.where(m, lv, 0).astype(lv.dtype)
    anota("serie_r17_r19_r20_r22_r18", base & ~m, m & ~base)
    anota("union_independiente", np.logical_or.reduce([quitas[k] for k in ("r17_orilla_de_agua", *SERIE)]))
    fila["s"] = round(time.time() - t0, 1)
    return fila


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("fechas", nargs="*", default=list(comun.FECHAS))
    ap.add_argument("--formatos", default=",".join(comun.NORMALES))
    ap.add_argument("-o", default="medir.jsonl")
    a = ap.parse_args()
    comun.SALIDA.mkdir(parents=True, exist_ok=True)
    out = comun.SALIDA / a.o
    for fecha in a.fechas:
        for formato in a.formatos.split(","):
            fila = medir(fecha, formato)
            with out.open("a") as f:
                f.write(json.dumps(fila, ensure_ascii=False) + "\n")
            r = fila["reglas"]
            print(
                f"{fecha:6} {formato:15} base {fila['base_ha']:9.1f} real {fila['real_ha']:9.1f} "
                f"lejos {fila['lejos_ha']:8.1f} ({fila['s']} s)",
                flush=True,
            )
            for n, v in r.items():
                extra = f" ems_dia {v['ems_dia_perdido_pct_aref']:.2f} % iou {v['iou']}" if "iou" in v else ""
                print(
                    f"   {n:30} −{v['quitado_ha']:8.1f} real −{v['real_perdido_ha']:7.1f} "
                    f"({v['real_perdido_pct']:.2f} %) lejos −{v['lejos_quitado_ha']:7.1f}{extra}"
                    + (
                        f" +{v['anadido_ha']:.1f} (real {v['anadido_real_ha']:.1f}, lejos {v['anadido_lejos_ha']:.1f})"
                        if "anadido_ha" in v
                        else ""
                    ),
                    flush=True,
                )
