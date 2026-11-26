# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "rasterio>=1.4", "shapely>=2", "pyproj", "scipy", "pillow>=10"]
# ///
"""R11: ¿dónde se concentra el error y sirve la puntuación para graduarlo en la interfaz?

Uso (desde la raíz del repo):
    uv run research/prototipos/r11-incertidumbre/medir.py      # escribe resultados.json junto a este archivo

Mide, con los detectores ingenuos de R05 y la verdad de EMS de R09:
    A. Área quemada: qué parte de los errores (FP + FN en el dominio de EMS) cae a ≤ n px del perímetro que
       dibujamos, y cuánto del área detectada ocupa esa banda. Justifica la banda de borde del visor.
    B. Área quemada: pureza (fracción que EMS da como quemada) por tramos de NBR. Dice si la puntuación ordena.
    C. Fuego activo: qué parte de cada nivel (semilla, crecimiento, B12 en 255) cae fuera de EMS, en las fechas del
       incendio y en las escenas de control sin él. Dice si semilla/crecimiento sirve como nivel de confianza.
    D. Coste: lo que añaden la banda y los niveles al camino del análisis (ADR 0007).
    E. Las cifras de ejemplo de la leyenda (24 jul, PNG): hectáreas por nivel y horquilla del área quemada.
"""

import json
import sys
import time
from pathlib import Path

import numpy as np
from scipy import ndimage as ndi

AQUI = Path(__file__).resolve().parent
sys.path[:0] = [str(AQUI.parent / "r5-falsos-positivos"), str(AQUI.parent / "r1-render")]
import comun  # noqa: E402
from experimento import _cociente_fuego  # noqa: E402

ENTRADAS = ("bandas", "png", "jpg90")
BANDAS_PX = (1, 2, 3)
# Tramos de NBR del área quemada: el umbral del detector ingenuo es −0,1 (R09)
TRAMOS_NBR = ((-1.0, -0.4), (-0.4, -0.25), (-0.25, -0.1))


def distancia_al_perimetro(m):
    """Distancia en px de cada píxel al borde de la máscara m, por dentro y por fuera."""
    return np.where(m, ndi.distance_transform_edt(m), ndi.distance_transform_edt(~m))


def banda_de_borde(c, t):
    q, dom, ref = c.quemado, t["domain"], t["burned"]
    err = (q ^ ref) & dom
    d = distancia_al_perimetro(q)
    pred = q & dom
    out = {"errores_px": int(err.sum()), "fp_px": int((q & ~ref & dom).sum()), "fn_px": int((~q & ref & dom).sum())}
    for n in BANDAS_PX:
        banda = d <= n
        out[f"<= {n} px"] = {"errores_en_banda": round(float((err & banda).sum() / err.sum()), 3),
                             "fp_en_banda": round(float((q & ~ref & dom & banda).sum() / max(out["fp_px"], 1)), 3),
                             "fn_en_banda": round(float((~q & ref & dom & banda).sum() / max(out["fn_px"], 1)), 3),
                             "detectado_en_banda": round(float((pred & banda).sum() / pred.sum()), 3)}
    return out


def pureza_por_tramo(c, t):
    v = comun.nbr(c.b)
    dom, ref = t["domain"], t["burned"]
    out = {}
    for lo, hi in TRAMOS_NBR:
        m = c.quemado & dom & (v >= lo) & (v < hi)
        out[f"[{lo}, {hi})"] = {"px": int(m.sum()),
                                "pureza": round(float((m & ref).sum() / m.sum()), 3) if m.any() else None}
    return out


def niveles_de_fuego(c):
    """Parte la máscara de fuego de R01 en semilla física, B12 en 255 y crecimiento (candidato añadido)."""
    r12, r8a = c.b["B12"], c.b["B8A"]
    q, validos = _cociente_fuego(r12, r8a)
    b255 = np.zeros(r12.shape, bool) if c.extra is None else c.extra.b12_255
    semilla = (r12 >= 0.35) & (q >= 4) & validos
    f = c.fuego
    return {"semilla": f & semilla, "b12_255": f & b255 & ~semilla, "crecimiento": f & ~semilla & ~b255}


def fuego_fuera(c, fuera, dominio=None):
    out = {}
    for nivel, m in niveles_de_fuego(c).items():
        fila = {"px": int(m.sum()), "fuera_de_ems_px": int((m & fuera).sum())}
        if dominio is not None:
            fila["en_dominio_px"] = int((m & dominio).sum())
        out[nivel] = fila
    return out


def banda_morfologica(m, n=1):
    """La misma banda de ≤ n px que distancia_al_perimetro(m) <= n, con dilatación y erosión en 8-vecindad
    (distancia de tablero, un poco más ancha en diagonal). Es lo que usaría la base: no hace falta la distancia."""
    e = np.ones((3, 3), bool)
    return ndi.binary_dilation(m, e, iterations=n) & ~ndi.binary_erosion(m, e, iterations=n, border_value=1)


def coste(c):
    def mediana(f, reps=5):
        ts = []
        for _ in range(reps):
            t0 = time.perf_counter()
            f()
            ts.append(time.perf_counter() - t0)
        return round(float(np.median(ts)), 3)

    return {"forma": list(c.shape),
            "distancia_s": mediana(lambda: distancia_al_perimetro(c.quemado)),
            "banda_morfologica_1px_s": mediana(lambda: banda_morfologica(c.quemado, 1)),
            "niveles_fuego_s": mediana(lambda: niveles_de_fuego(c))}


def ejemplo_interfaz(c):
    """Las cifras que enseñaría la leyenda con el detector ingenuo en toda la imagen: hectáreas por nivel de fuego y
    área quemada con su horquilla de ±1 px (erosión y dilatación 3 × 3)."""
    ha = 20 * 20 / 1e4
    e = np.ones((3, 3), bool)

    def horquilla(q):
        return {"ha": round(float(q.sum() * ha)),
                "horquilla_ha": [round(float(ndi.binary_erosion(q, e, border_value=1).sum() * ha)),
                                 round(float(ndi.binary_dilation(q, e).sum() * ha))]}

    # Limpieza mínima para que el borde sea el del incendio y no el del ruido: cierre de 40 m (5 × 5 a 20 m, como el
    # cierre de R05) y fuera los grupos por debajo de la unidad mínima de EMS (GRANDE_PX, 0,56 ha)
    limpio = ndi.binary_closing(c.quemado, np.ones((5, 5), bool)) & c.valid
    _, _, tam = comun.componentes(limpio)
    lab, _ = ndi.label(limpio, np.ones((3, 3), bool))
    limpio = np.isin(lab, 1 + np.flatnonzero(tam >= comun.GRANDE_PX))
    return {"fuego_ha": {n: round(float(m.sum() * ha), 1) for n, m in niveles_de_fuego(c).items()},
            "quemado_ingenuo": horquilla(c.quemado), "quemado_limpio": horquilla(limpio)}


def main():
    if "--rapido" in sys.argv:  # repite D y E sin las 4 min del resto
        archivo = AQUI / "resultados.json"
        res = json.loads(archivo.read_text())
        c = comun.contexto("24jul", "png")
        res["D_coste"], res["E_ejemplo_24jul_png"] = coste(c), ejemplo_interfaz(c)
        archivo.write_text(json.dumps(res, indent=1, ensure_ascii=False))
        print(res["D_coste"], res["E_ejemplo_24jul_png"])
        return
    res ={"A_banda_de_borde": {}, "B_pureza_nbr": {}, "C_fuego_niveles": {"incendio": {}, "control": {}}}
    for ev in comun.EVENTOS:
        t = comun.verdad(ev)
        nombre = comun.EVENTOS[ev][0]
        fuera = comun.fuera_de_ems(nombre)
        for entrada in ENTRADAS:
            c = comun.contexto(ev, entrada)
            clave = f"{ev}/{entrada}"
            res["A_banda_de_borde"][clave] = banda_de_borde(c, t)
            res["B_pureza_nbr"][clave] = pureza_por_tramo(c, t)
            res["C_fuego_niveles"]["incendio"][clave] = fuego_fuera(c, fuera, t["domain"])
            if ev == "24jul" and entrada == "png":
                res["D_coste"], res["E_ejemplo_24jul_png"] = coste(c), ejemplo_interfaz(c)
            print(clave, "ok", flush=True)
    for nombre in comun.SIN_INCENDIO:
        fuera = comun.fuera_de_ems(nombre)
        for entrada in ENTRADAS:
            c = comun.contexto(nombre, entrada)
            res["C_fuego_niveles"]["control"][f"{nombre}/{entrada}"] = fuego_fuera(c, fuera)
        print(nombre, "ok", flush=True)
    # Totales de control por nivel y entrada: todo fuego fuera de EMS en esas escenas es candidato a falso
    tot = {}
    for clave, filas in res["C_fuego_niveles"]["control"].items():
        entrada = clave.rsplit("/", 1)[1]
        for nivel, fila in filas.items():
            a = tot.setdefault(entrada, {}).setdefault(nivel, {"px": 0, "fuera_de_ems_px": 0})
            a["px"] += fila["px"]
            a["fuera_de_ems_px"] += fila["fuera_de_ems_px"]
    res["C_fuego_niveles"]["control_totales"] = tot
    (AQUI / "resultados.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print(json.dumps({k: v for k, v in res.items() if k != "C_fuego_niveles"} |
                     {"C_incendio": res["C_fuego_niveles"]["incendio"], "C_control": tot}, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
