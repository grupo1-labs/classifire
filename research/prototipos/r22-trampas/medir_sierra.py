"""Lo que cambia una regla enchufable en el incendio de verdad, como mide R05: ha de falso positivo quitadas y ha de
quemado de referencia perdidas, en muestra (16, 24 y 26 jul) y fuera de muestra (29 jul, 2 y 8 ago y Tres Cantos
13 y 15 ago 2025), en png-lineal, cb-por-defecto, su JPEG y a 60 m, sin escala y con la real.

- Referencia en Sierra Oeste: el quemado de EMSR900 de cualquier producto y fecha. FP: lo marcado a más de 100 m de
  todo quemado o zona no analizada de EMS (`verdad.lejos_de_ems`). El 16 jul es previo: el quemado de EMS aún no
  existe, así que no hay quemado que perder salvo las cicatrices (se cuentan aparte, `real_16jul`).
- Tres Cantos: el perímetro de EFFIS del 12 ago 2025; FP, lo marcado a más de 100 m de todo incendio de EFFIS.

Uso (desde backend/): uv run python ../research/prototipos/r22-trampas/medir_sierra.py reglas:sin_fuego_sin_nucleo
Escribe data/external/r22-trampas/sierra.<regla>.json y research/prototipos/r22-trampas/sierra.<regla>.csv.
"""
import argparse
import csv
import importlib
import json
import sys
from functools import cache
from pathlib import Path

import numpy as np
from pyproj import Transformer

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bateria as b  # noqa: E402
import verdad  # noqa: E402
from wildfire.inputs import InputFile, load  # noqa: E402

CASOS = {"png-lineal": (None, 20.0), "cb-por-defecto": (None, 20.0), "cb-por-defecto-jpg": (None, 20.0),
         "cb-por-defecto-60m": (None, 60.0)}
EXTRA = {"cb-por-defecto-60m-jpg": (None, 60.0), "bandas": (20.0,)}  # la descarga básica real a 60 m en JPEG y las bandas en bruto
# El 16 jul, el quemado real del día es El Barraco, que ardía (R05 §2): centro y radio en m. Las cicatrices de
# años anteriores (Las Navas y Navaluenga 2025, Navalacruz 2021) son incendios ajenos: ni real ni FP, zona gris.
REAL_16JUL = [((40.4439, -4.6134), 1200)]
AJENAS_16JUL = [((40.5635, -4.3404), 1500), ((40.54318, -4.33997), 1500), ((40.57231, -4.34481), 1500),
                ((40.4313, -4.7264), 2500), ((40.5026, -4.8346), 2500)]


@cache
def referencia(caso_dir):
    c = Path(caso_dir)
    nombre = c.parent.name
    if "tres-cantos" in nombre:
        return verdad.effis_tc(c), verdad.lejos_de_effis_tc(c)
    if nombre.endswith("07-16"):
        T, crs, shp = b.r09_ref.case_grid(c)
        to = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
        yy, xx = np.mgrid[0:shp[0], 0:shp[1]]
        def circulos(lista):
            m = np.zeros(shp, bool)
            for (lat, lon), rad in lista:
                x, y = ~T * to.transform(lon, lat)
                m |= np.hypot(xx - x, yy - y) * abs(T.a) <= rad
            return m
        real, ajenas = circulos(REAL_16JUL), circulos(AJENAS_16JUL)
        return real, verdad.lejos_de_ems(c) & ~real & ~ajenas
    return verdad.ems_cualquiera(c), verdad.lejos_de_ems(c)


def medir(fecha, carpeta, caso, escala, reglas):
    c = carpeta / caso
    if not c.exists():  # data/external/casos/ no trae el de 60 m: casos_sierra.sh lo genera en casos-so/
        c = verdad.CASOS_SO / verdad.NOMBRE_SO[fecha] / caso
    sc = load([InputFile(p.name, p.read_bytes()) for p in b.archivos_de(c)], escala)
    d = b.detectar(sc)
    fuego, quemado = d["active_fire"].mask, d["burned_area"].mask
    ref, lejos = referencia(str(c))
    T = b.r09_ref.case_grid(c)[0]
    ha = abs(T.a * T.e) / 1e4
    filas = []
    for nombre, regla in reglas.items():
        if getattr(regla, "necesita_escena", False):  # p. ej. integrada.regla_integrada
            f2, q2 = regla(sc, d)
        else:
            f2, q2 = regla(sc.bands, sc.valid, sc.filter_scale_m, fuego.copy(), quemado.copy())
        filas.append(_fila(nombre, fecha, caso, escala, fuego, quemado, f2, q2, ref, lejos, ha))
    return filas


def _fila(nombre, fecha, caso, escala, fuego, quemado, f2, q2, ref, lejos, ha):
    quitado = quemado & ~q2
    tp = quemado & ref
    return dict(regla=nombre, fecha=fecha, muestra="en" if fecha in verdad.EN_MUESTRA else "fuera", caso=caso, escala=escala,
                fuego_px=int(fuego.sum()), quemado_ha=round(float(quemado.sum() * ha), 1),
                ref_detectado_ha=round(float(tp.sum() * ha), 1), ref_perdido_ha=round(float((tp & ~q2).sum() * ha), 2),
                ref_perdido_pct=round(float((tp & ~q2).sum() / max(tp.sum(), 1) * 100), 3),
                fp_ha=round(float((quemado & lejos).sum() * ha), 1), fp_quitado_ha=round(float((quitado & lejos).sum() * ha), 1),
                gris_quitado_ha=round(float((quitado & ~lejos & ~ref).sum() * ha), 1),
                fuego_quitado_px=int((fuego & ~f2).sum()))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("reglas", help="modulo:funcion[,funcion…]")
    p.add_argument("--fechas", help="lista separada por comas")
    p.add_argument("--casos", help="casos separados por comas, con las escalas de EXTRA o CASOS (todos los de CASOS por defecto)")
    a = p.parse_args()
    mod, fns = a.reglas.split(":")
    reglas = {fn: getattr(importlib.import_module(mod), fn) for fn in fns.split(",")}
    fn = "+".join(reglas) if len(reglas) <= 3 else f"{len(reglas)}reglas"
    if a.casos:
        fn += "." + "+".join(a.casos.split(","))
    todas = {**verdad.SIERRA, **verdad.TRES_CANTOS}
    fechas = a.fechas.split(",") if a.fechas else list(todas)
    filas = []
    for fecha in fechas:
        casos = {c: {**CASOS, **EXTRA}[c] for c in a.casos.split(",")} if a.casos else CASOS
        for caso, escalas in casos.items():
            for escala in escalas:
                for f in medir(fecha, todas[fecha], caso, escala, reglas):
                    filas.append(f)
                    print(" ".join(f"{k}={v}" for k, v in f.items()), flush=True)
    (b.DATOS / f"sierra.{fn}.json").write_text(json.dumps(filas, indent=1))
    with open(Path(__file__).parent / f"sierra.{fn}.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(filas[0]))
        w.writeheader()
        w.writerows(filas)
    for nombre in reglas:
        fuera = [f for f in filas if f["muestra"] == "fuera" and f["regla"] == nombre]
        if not fuera:
            continue
        peor = max(fuera, key=lambda f: f["ref_perdido_pct"])
        print(f"{nombre}: PEOR FUERA DE MUESTRA: {peor['fecha']} {peor['caso']} {peor['escala']}: {peor['ref_perdido_pct']} % "
              f"({peor['ref_perdido_ha']} ha); FP quitado fuera de muestra {sum(f['fp_quitado_ha'] for f in fuera):.0f} ha")


if __name__ == "__main__":
    main()
