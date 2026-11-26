"""Paso 1 de R23: reparte lo que falta frente a EMS (FN) por causa, el 24 y el 26 jul (y el 23 jul, fuera de
muestra).

Las causas van en este orden y son exclusivas (cada píxel, la primera que cumple):

1. humo: bajo la capa `smoke` de F1;
2. borde: a ≤ 40 m del borde de EMS (dentro de lo quemado de EMS; a 60 m/px, un píxel);
3. cadena: el NBR lo marcaba (< −0,1 con B8A + B12 ≥ 0,1) y lo quitó la limpieza (carbón o cercanía);
4. oscuro: NBR < −0,1 pero B8A + B12 < 0,1 (`nbr_indefinido`);
5. sin cambio: dNBR < 0,1 con las bandas en bruto (isla sin quemar o vegetación que EMS mete en el perímetro);
6. poca severidad: NBR entre −0,1 y 0;
7. sombra: cos(i) < 0,6 (ladera poco iluminada);
8. resto: NBR ≥ 0 con dNBR ≥ 0,1 (quemado que el NBR de una sola fecha no ve).

Además, sin exclusión: hueco interior de nuestra máscara y a ≤ 40 m de lo que marcamos.

Uso: uv run --project backend python -W ignore research/prototipos/r23-omision/reparto.py
Escribe reparto.json junto al script.
"""

import json
import sys
from pathlib import Path

import numpy as np
from scipy import ndimage as ndi

sys.path.insert(0, str(Path(__file__).parent))
import comun

AQUI = Path(__file__).parent
CAUSAS = ("humo", "borde", "cadena", "oscuro", "sin_cambio", "poca_severidad", "sombra", "resto")


def franja_m(c):
    """La franja del borde: 40 m, y al menos un píxel (a 60 m/px, 60 m)."""
    return max(40.0, c.escala_m)


def causas(c, v, dn, ci):
    """Máscaras exclusivas de cada causa dentro de la omisión."""
    fn = v.ref & ~c.quemado & v.dominio
    borde = ndi.distance_transform_edt(v.ref) * c.escala_m <= franja_m(c)
    crudo = c.dominio & (c.nbr < -0.1) & (c.suma >= 0.1)
    reglas = {
        "humo": c.humo,
        "borde": borde,
        "cadena": crudo,
        "oscuro": (c.nbr < -0.1) & (c.suma < 0.1),
        "sin_cambio": dn < 0.1,
        "poca_severidad": c.nbr < 0,
        "sombra": ci < 0.6,
        "resto": np.ones_like(fn),
    }
    quedan, out = fn.copy(), {}
    for k in CAUSAS:
        out[k] = quedan & reglas[k]
        quedan &= ~out[k]
    return fn, out, reglas


def una(fecha, formato):
    c, v = comun.caso(fecha, formato), comun.verdad(fecha, formato)
    dn, _ = comun.dnbr(fecha, formato)
    ci = comun.cos_i(fecha, formato)
    fn, out, reglas = causas(c, v, dn, ci)
    ha = c.ha
    hueco = ndi.binary_fill_holes(c.quemado) & ~c.quemado
    cerca = ndi.distance_transform_edt(~c.quemado) * c.escala_m <= franja_m(c)
    fp = c.quemado & v.dominio & ~v.ref
    borde_ems = ndi.distance_transform_edt(~v.ref) * c.escala_m <= franja_m(c)
    r = {"fn_ha": round(float(fn.sum() * ha), 1),
         "fp_ha": round(float(fp.sum() * ha), 1),
         "fp_franja_40m_ha": round(float((fp & borde_ems).sum() * ha), 1),
         "por_causa_ha": {k: round(float(m.sum() * ha), 1) for k, m in out.items()},
         "sin_exclusion_ha": {k: round(float((fn & reglas[k]).sum() * ha), 1) for k in CAUSAS[:-1]}
         | {"hueco_interior": round(float((fn & hueco).sum() * ha), 1),
            "a_40m_de_lo_marcado": round(float((fn & cerca).sum() * ha), 1)}}
    # Cómo es lo que falta: NBR de la imagen y de las bandas, y tamaño de los trozos.
    lab, n = ndi.label(fn, np.ones((3, 3)))
    tam = np.bincount(lab.ravel())[1:] * ha
    r["trozos"] = {"n": int(n), "menos_1ha_pct_area": round(float(tam[tam < 1].sum() / max(tam.sum(), 1e-9) * 100), 1),
                   "mayores_ha": [round(float(x), 1) for x in sorted(tam)[::-1][:5]]}
    q = np.percentile(c.nbr[fn], [10, 25, 50, 75, 90]) if fn.any() else []
    r["nbr_imagen_percentiles_10_25_50_75_90"] = [round(float(x), 3) for x in q]
    # Histograma de NBR de la imagen en lo que falta, fuera del humo y de la franja (lo recuperable con un umbral)
    lejos = fn & ~c.humo & ~reglas["borde"]
    bins = [-1, -0.1, -0.05, 0, 0.05, 0.1, 0.2, 1]
    h, _ = np.histogram(c.nbr[lejos], bins)
    r["nbr_fuera_humo_y_borde_ha"] = {f"{bins[i]}..{bins[i + 1]}": round(float(h[i] * ha), 1) for i in range(len(h))}
    # Lo mismo para lo de fuera de EMS sin marcar: cuánto pasto hay en esos tramos (el coste de bajar el umbral)
    nofp = v.fuera & ~c.quemado
    h2, _ = np.histogram(c.nbr[nofp], bins)
    r["nbr_fuera_de_ems_sin_marcar_ha"] = {f"{bins[i]}..{bins[i + 1]}": round(float(h2[i] * ha), 1)
                                           for i in range(len(h2))}
    # Por WorldCover, lo que falta en «resto», «poca severidad» y «sin cambio»
    wc = comun.worldcover(fecha, formato)
    nombres = {10: "arbolado", 20: "matorral", 30: "pasto", 40: "cultivo", 50: "urbano", 60: "suelo", 80: "agua"}
    for k in ("sin_cambio", "poca_severidad", "resto", "borde"):
        cl, cnt = np.unique(wc[out[k]], return_counts=True)
        r.setdefault("worldcover_ha", {})[k] = {nombres.get(int(a), str(a)): round(float(b * ha), 1)
                                               for a, b in zip(cl, cnt)}
    return r


def main(fechas):
    salida = AQUI / "reparto.json"
    res = json.loads(salida.read_text()) if salida.exists() else {}
    for fecha in fechas:
        for formato in comun.FORMATOS:
            res.setdefault(fecha, {})[formato] = r = una(fecha, formato)
            print(fecha, formato, json.dumps({k: r[k] for k in ("fn_ha", "por_causa_ha")}, ensure_ascii=False),
                  flush=True)
        comun.pide_memoria()
        salida.write_text(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1:] or ["24jul", "26jul", "23jul"])
