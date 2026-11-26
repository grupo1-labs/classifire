"""R32, diagnóstico en el Burguillo (Sierra Oeste es de diseño: se puede mirar).

De lo que marca F1 junto al Burguillo (el control del 16 jul y el 8 ago, png-lineal a 20 m), ¿qué parte cae dentro
del agua o del vaso de cada fuente global, con 0, 20, 40 y 60 m de margen? ¿Y qué parte del quemado real que F1
acierta (EMS el 8 ago; El Barraco el 16 jul, como el arnés) caería dentro, y se perdería si se quitara?

- F1: `comun.cadena(scene, fuego)` sobre `evaluar.escena_de(carpeta, 20)`; F1 + orilla_estricta, con sus ganchos.
- Verdades (real y sobra) y rejilla: las del arnés (`arnes._verdad`, `arnes._rejilla`).
- «Junto al Burguillo»: a ≤ 1 km de su vaso, la mancha mayor de GSW max_extent en la caja del embalse.

Uso, desde backend/ (en la máquina que tenga data/external/r32-agua/fuentes/sierra-oeste-2026):
    uv run python ../research/prototipos/r32-agua-externa/fuentes-globales/diagnostico.py
Escribe diagnostico.json y diagnostico.md en esta carpeta.
"""
import json
import math
import sys
import time
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
AQUI = Path(__file__).resolve().parent
sys.path[:0] = [str(AQUI), str(AQUI.parent / "arnes")]
import arnes  # noqa: E402  (de R32: casos de sierra, verdades y la cadena con ganchos de R17, R29 y R31)
import fuentes_globales as fg  # noqa: E402
import numpy as np  # noqa: E402
from pyproj import Transformer  # noqa: E402
from scipy import ndimage as ndi  # noqa: E402

SITIO = "sierra-oeste-2026"
CASOS = ("16jul/png-lineal", "8ago/png-lineal")
MARGENES = (0, 20, 40, 60)
CERCA_M = 1000.0
CAJA_BURGUILLO = (-4.72, 40.38, -4.50, 40.48)  # lon/lat: de Navaluenga a la presa
VARIANTES = [  # (etiqueta, fuente, umbral)
    ("GSW occurrence ≥ 1 %", "gsw_occurrence", dict(minimo=1)),
    ("GSW occurrence ≥ 10 %", "gsw_occurrence", dict(minimo=10)),
    ("GSW occurrence ≥ 50 %", "gsw_occurrence", dict(minimo=50)),
    ("GSW max_extent", "gsw_max_extent", {}),
    ("GSW recurrence ≥ 1 %", "gsw_recurrence", {}),
    ("GSW seasonality ≥ 1 mes", "gsw_seasonality", {}),
    ("WorldCover 2021 agua (80)", "worldcover", {}),
    ("WorldCover 2020 agua (80)", "worldcover2020", {}),
    ("HRL WAW 2018 agua (1, 2)", "hrl_waw2018", {}),
    ("HRL WAW 2018 agua permanente (1)", "hrl_waw2018", dict(clases=(1,))),
    ("OSM agua (todo)", "osm", {}),
    ("OSM solo embalses", "osm", dict(solo_embalses=True)),
    ("HydroLAKES", "hydrolakes", {}),
    ("Global Dam Watch", "gdw", {}),
    ("GeoDAR v1.1", "geodar", {}),
]


def _spec(cid):
    return next(s for s in arnes._sierra() if s["id"] == cid and s["escala"] == 20.0)


def _px(T):
    return math.hypot(T.b, T.e), math.hypot(T.a, T.d)


def burguillo(T, crs, forma):
    """La mancha mayor de GSW max_extent dentro de la caja del embalse, en la rejilla."""
    m = fg.mascara("gsw_max_extent", crs, T, forma, sitio=SITIO)
    lab, n = ndi.label(m, np.ones((3, 3), bool))
    o, s, e, n_ = CAJA_BURGUILLO
    xs, ys = Transformer.from_crs("EPSG:4326", crs, always_xy=True).transform([o, e], [s, n_])
    c0, f1 = ~T * (min(xs), min(ys))
    c1, f0 = ~T * (max(xs), max(ys))
    caja = lab[max(int(f0), 0):int(f1) + 1, max(int(c0), 0):int(c1) + 1]
    ids, cuenta = np.unique(caja[caja > 0], return_counts=True)
    return lab == ids[np.argmax(cuenta)]


def medir_caso(cid):
    spec = _spec(cid)
    carpeta = Path(spec["carpeta"])
    t = time.perf_counter()
    scene, dets = arnes.E.escena_de(carpeta, 20.0)
    fuego = dets["active_fire"].mask
    f1 = arnes.comun.cadena(scene, fuego)
    f1e = arnes.comun.cadena(scene, fuego, **arnes.S.ganchos_orilla_estricta())
    T, crs, forma = arnes._rejilla(spec)
    real, sobra = arnes._verdad(spec, scene, T, crs, forma, f1, fuego)
    s_cadena = time.perf_counter() - t
    pxha = abs(T.determinant) / 1e4
    vaso_b = burguillo(T, crs, forma)
    zona = ndi.distance_transform_edt(~vaso_b, sampling=_px(T)) <= CERCA_M
    ha = lambda m: round(float(m.sum() * pxha), 2)  # noqa: E731
    base = dict(caso=cid, carpeta=str(carpeta), forma=list(forma), segundos_cadena=round(s_cadena, 1),
                burguillo_vaso_ha=ha(vaso_b), zona_ha=ha(zona), f1_zona_ha=ha(f1 & zona),
                sobra_zona_ha=ha(f1 & zona & sobra), real_zona_ha=ha(f1 & zona & real),
                real_caso_ha=ha(f1 & real), f1e_sobra_zona_ha=ha(f1e & zona & sobra),
                estricta_quita_sobra_zona_ha=ha(f1 & ~f1e & zona & sobra))
    filas, union = [], np.zeros(forma, bool)
    for etiqueta, fuente, umbral in VARIANTES + [("Cualquiera de las anteriores", None, {})]:
        t = time.perf_counter()
        if fuente is None:
            m0 = union
        else:
            try:
                m0 = fg.mascara(fuente, crs, T, forma, sitio=SITIO, **umbral)
            except Exception as err:  # noqa: BLE001  una fuente que falta queda en la tabla con su error
                filas.append(dict(variante=etiqueta, error=f"{type(err).__name__}: {err}"[:200]))
                continue
            union |= m0
        s_masc = time.perf_counter() - t
        d = ndi.distance_transform_edt(~m0, sampling=_px(T)) if m0.any() else np.full(forma, np.inf)
        fila = dict(variante=etiqueta, fuente=fuente, umbral=umbral, segundos_mascara=round(s_masc, 2),
                    agua_ha=ha(m0), agua_zona_ha=ha(m0 & zona), por_margen={})
        for mg in MARGENES:
            dentro = d <= mg
            sz = f1 & zona & sobra
            fila["por_margen"][mg] = dict(
                sobra_dentro_ha=ha(sz & dentro), sobra_dentro_pct=round(100 * float((sz & dentro).sum()) / max(sz.sum(), 1), 1),
                sobra_tras_estricta_dentro_ha=ha(f1e & zona & sobra & dentro),
                real_zona_dentro_ha=ha(f1 & zona & real & dentro),
                real_caso_dentro_ha=ha(f1 & real & dentro),
                perdida_caso_pct=round(100 * float((f1 & real & dentro).sum()) / max((f1 & real).sum(), 1), 3))
        filas.append(fila)
    return dict(base, variantes=filas)


def _celda(p, clave_ha, clave_pct=None):
    return f"{p[clave_ha]:.1f}" + (f" ({p[clave_pct]:.0f} %)" if clave_pct else "")


def tabla(r):
    b = r
    lineas = [f"### {r['caso']} (a 20 m)", "",
              f"- Vaso del Burguillo (GSW max_extent): {b['burguillo_vaso_ha']} ha. Zona a ≤ 1 km: {b['zona_ha']} ha.",
              f"- F1 marca en la zona {b['f1_zona_ha']} ha: **{b['sobra_zona_ha']} ha de sobra** (a > 100 m del "
              f"quemado de referencia) y {b['real_zona_ha']} ha de quemado real. En todo el caso, F1 acierta "
              f"{b['real_caso_ha']} ha de quemado real.",
              f"- orilla_estricta ya quita {b['estricta_quita_sobra_zona_ha']} ha de esa sobra; quedan "
              f"{b['f1e_sobra_zona_ha']} ha.", "",
              "Sobra de F1 en la zona que cae dentro de la fuente, ha (% de la sobra de la zona), con 0 / 20 / 40 / 60 m "
              "de margen; después, la que cae dentro y orilla_estricta no quita; y el quemado real de F1 que cae dentro "
              "en todo el caso, ha (% del que F1 acierta: la pérdida si se quitara todo lo de dentro).", "",
              "| fuente | agua en la zona ha | sobra dentro: 0 m | 20 m | 40 m | 60 m | tras orilla_estricta, 60 m "
              "| real dentro: 0 m | 20 m | 40 m | 60 m |",
              "|---|---|---|---|---|---|---|---|---|---|---|"]
    for f in r["variantes"]:
        if "error" in f:
            lineas.append(f"| {f['variante']} | {f['error']} |" + " |" * 9)
            continue
        pm = f["por_margen"]
        sob = [_celda(pm[m], "sobra_dentro_ha", "sobra_dentro_pct") for m in MARGENES]
        rea = [f"{pm[m]['real_caso_dentro_ha']:.1f} ({pm[m]['perdida_caso_pct']:.2f} %)" for m in MARGENES]
        lineas.append(f"| {f['variante']} | {f['agua_zona_ha']:.0f} | " + " | ".join(sob)
                      + f" | {pm[60]['sobra_tras_estricta_dentro_ha']:.1f} | " + " | ".join(rea) + " |")
    return "\n".join(lineas)


def main():
    res = [medir_caso(c) for c in CASOS]
    (AQUI / "diagnostico.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    tiempos = {f["variante"]: f.get("segundos_mascara") for f in res[0]["variantes"]}
    texto = ["# Diagnóstico en el Burguillo: qué marca F1 dentro del agua o el vaso de cada fuente global", "",
             "Generado por `diagnostico.py` (medido). Sierra Oeste es de diseño: esto no es una prueba de la puerta, "
             "solo dice qué fuente tapa la orilla falsa y cuánto quemado real tocaría.", ""]
    texto += [tabla(r) + "\n" for r in res]
    texto += ["Segundos de `mascara()` por fuente en la rejilla de 20 m del 16 jul (portátil o minipc, según dónde "
              "se ejecute): " + ", ".join(f"{k} {v}" for k, v in tiempos.items() if v is not None) + "."]
    (AQUI / "diagnostico.md").write_text("\n".join(texto) + "\n")
    print("\n".join(texto))


if __name__ == "__main__":
    main()
