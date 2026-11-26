# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "rasterio>=1.4", "shapely>=2", "pyproj", "scipy", "pillow>=10",
#                 "opencv-python-headless>=4.10"]  # OpenCV solo para registro_r07 (comprobación de R07)
# ///
"""R05 sobre las exportaciones reales de Copernicus Browser del 24 jul (R12): detectores ingenuos, superposiciones de
la descarga básica y filtros de escenario 1 de las familias, en una malla UTM 30N del tamaño de píxel de cada
exportación.

Uso (desde la raíz del repo; unos 5 min):
    uv run research/prototipos/r5-falsos-positivos/exportacion_real.py
Escribe resultados_exportacion_real.json al lado. Desde otro módulo (necesita lo mismo que comun.py, sin OpenCV):
    from exportacion_real import medir_cadena_exportacion, superposicion_utm, rellenar_superposicion
    medir_cadena_exportacion(cadena_quemado, cadena_fuego)  # {par: métricas de comun.evaluar, con segundos}
Cada cadena recibe el contexto de un par (los campos de comun.contexto, en la malla UTM de la exportación) y devuelve
el detector nuevo entero; None deja el ingenuo. k es el píxel / 20 m y no es entero (3,42 y 2,91): lo que use
reducir(…, c.k) o datos de la malla nativa de 20 m (previa, aux, verdad) no corre aquí.
"""

import json
import math
import sys
import time
from functools import cache, lru_cache
from types import SimpleNamespace

import numpy as np
from PIL import Image
from pyproj import Transformer
from rasterio.crs import CRS
from rasterio.transform import Affine, array_bounds
from rasterio.warp import transform_bounds
from scipy import ndimage as ndi

from comun import (AQUI, DATOS, EVENTOS, GRANDE_HA, Malla, componentes, escena, escenario1, fuego_benchmark,
                   fuera_de_ems, quemado_ems, quemado_nbr, llamas_40m, r09_ref, render)

CB = DATOS / "cb-exportaciones"
EV = "24jul"
NOMBRE, PRODUCTOS = EVENTOS[EV]
UTM = CRS.from_epsg(32630)
# par -> (descarga, formato, origen de los píxeles). "real" son los archivos de R12; el resto, la escena del 24 jul
# simulada en la malla nativa de esa descarga: muestreada por vecino ("vecino") o tras una media de 3×3 px de 20 m
# ("media3", que reproduce la textura de la analítica; la de la básica se parece más a "vecino", ver textura()) y
# pasada por los renders de R01 y, si es jpg, por un JPEG de calidad 92 y 4:2:0 (el de Pillow por defecto; el real
# sale con esa calidad y ese submuestreo según R12).
PARES = {"analitica_png": ("analitica", "png", "real"), "basica_png": ("basica", "png", "real"),
         "basica_jpg": ("basica", "jpg", "real")}
SIMULADOS = {f"sim_{d}_{f}_{o}": (d, f, o) for d, f in (("analitica", "png"), ("basica", "png"), ("basica", "jpg"))
             for o in ("vecino", "media3")}
BARRA_FILAS = 36  # barra superior de la descarga básica (R12)


@cache
def malla_nativa(descarga):
    """Malla de la imagen tal como sale de Copernicus Browser. La analítica trae la de sus TIFF (EPSG:4326). La básica
    es la misma vista del mapa en EPSG:3857: la caja de la analítica en 1470 × 902 px (comprobado con el registro de
    R07 en __main__)."""
    import rasterio
    with rasterio.open(CB / "2026-07-24_b12_analitica_f32.tif") as s:
        T, crs, (h, w) = s.transform, s.crs, s.shape
    if descarga == "analitica":
        return Malla(T, crs, (h, w))
    W, H = Image.open(CB / "2026-07-24_swir_basica.png").size
    (x0, x1), (y1, y0) = Transformer.from_crs(crs, "EPSG:3857", always_xy=True).transform(
        [T.c, T.c + w * T.a], [T.f, T.f + h * T.e])
    return Malla(Affine((x1 - x0) / W, 0, x0, 0, -(y1 - y0) / H, y1), CRS.from_epsg(3857), (H, W))


@cache
def malla_utm(descarga):
    """Malla UTM 30N que cubre la exportación, con un píxel cuadrado de la misma área que el del centro de la imagen."""
    nat = malla_nativa(descarga)
    a = Transformer.from_crs(nat.crs, UTM, always_xy=True)
    h, w = nat.shape
    (x0, y0), (x1, y1), (x2, y2) = (a.transform(*(nat.T * p)) for p in ((w / 2, h / 2), (w / 2 + 1, h / 2),
                                                                         (w / 2, h / 2 + 1)))
    s = math.sqrt(abs((x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)))
    oeste, sur, este, norte = transform_bounds(nat.crs, UTM, *array_bounds(h, w, nat.T), densify_pts=101)
    return Malla(Affine(s, 0, oeste, 0, -s, norte), UTM, (math.ceil((norte - sur) / s), math.ceil((este - oeste) / s)))


def indices(src, dst):
    """Vecino más próximo de dst en src (dos Malla): para cada píxel de dst, la fila y la columna del píxel de src que
    contiene su centro, y si cae dentro de src."""
    f, c = np.mgrid[0:dst.shape[0], 0:dst.shape[1]]
    x, y = dst.T * (c + 0.5, f + 0.5)
    if src.crs != dst.crs:
        x, y = Transformer.from_crs(dst.crs, src.crs, always_xy=True).transform(x, y)
    u, v = ~src.T * (x, y)
    i, j = np.floor(v).astype(np.int64), np.floor(u).astype(np.int64)
    dentro = (i >= 0) & (i < src.shape[0]) & (j >= 0) & (j < src.shape[1])
    return np.clip(i, 0, src.shape[0] - 1), np.clip(j, 0, src.shape[1] - 1), dentro


def malla_escena():
    e = escena(NOMBRE)
    return Malla(e.T, e.crs, e.shape)


def leer(descarga, formato):
    """True Color y SWIR de 8 bits de una exportación real, sin el canal alfa (opaco en toda la escena, R12)."""
    return tuple(np.asarray(Image.open(CB / f"2026-07-24_{capa}_{descarga}.{formato}").convert("RGB"))
                 for capa in ("true_color", "swir"))


def simular(descarga, formato, origen):
    """Las dos capas por defecto simuladas desde la escena del 24 jul en la malla nativa de la descarga, con
    comun.escenario1. Lo que cae fuera de la escena sale negro (sin dato)."""
    e = escena(NOMBRE)
    i, j, dentro = indices(malla_escena(), malla_nativa(descarga))
    suave = (lambda a: ndi.uniform_filter(a, 3)) if origen == "media3" else (lambda a: a)
    r = {b: suave(e.r[b])[i, j] for b in ("B02", "B03", "B04", "B8A", "B12")}
    _, x = escenario1(SimpleNamespace(r=r, valid=dentro & e.valid[i, j]), 92 if formato == "jpg" else None)
    return x.tc, x.swir


def cinco(tc, sw):
    """Las cinco bandas desde las dos imágenes de 8 bits con las inversas de R01, como comun.escenario1."""
    rtc, sat_tc = render.inv_cb_optimizado(tc)
    rsw, sat_sw = render.inv_hcv(sw)
    b = {"B04": rtc[..., 0], "B03": rtc[..., 1], "B02": rtc[..., 2], "B12": rsw[..., 0], "B8A": rsw[..., 1]}
    return ({k: v.astype(np.float32) for k, v in b.items()},
            SimpleNamespace(tc=tc, swir=sw, sat_tc=sat_tc, sat_swir=sat_sw, b12_255=sw[..., 0] == 255))


def imagenes(par):
    descarga, formato, origen = (PARES | SIMULADOS)[par]
    return leer(descarga, formato) if origen == "real" else simular(descarga, formato, origen)


@lru_cache(maxsize=3)
def contexto_exportacion(par):
    """Lo mismo que comun.contexto, para un par de PARES o de SIMULADOS en la malla UTM de su descarga (vecino más
    próximo desde su malla nativa). valid: lo que trae la imagen, también fuera de nuestra escena (como en el
    escenario 1); la evaluación se limita a nuestra escena. k = píxel / 20 m (no entero). extra trae además las dos
    imágenes en su malla nativa (tc_nativa, swir_nativa) y los índices de la malla UTM en ella (nativa: filas,
    columnas, dentro), para los filtros que trabajan sobre la imagen tal como llega."""
    descarga, formato, origen = (PARES | SIMULADOS)[par]
    nat, utm = malla_nativa(descarga), malla_utm(descarga)
    tc0, sw0 = imagenes(par)
    i, j, dentro = indices(nat, utm)
    valid = dentro & (tc0.any(-1) | sw0.any(-1))[i, j]
    tc, sw = tc0[i, j], sw0[i, j]
    tc[~valid], sw[~valid] = 0, 0
    b, extra = cinco(tc, sw)
    extra.tc_nativa, extra.swir_nativa, extra.nativa = tc0, sw0, (i, j, dentro)
    return SimpleNamespace(clave=EV, escena=NOMBRE, zona=NOMBRE.split("/")[0], entrada=par, descarga=descarga,
                           formato=formato, origen=origen, k=utm.T.a / 20, b=b, extra=extra, scl=None, valid=valid,
                           T=utm.T, crs=utm.crs, shape=utm.shape, quemado=quemado_nbr(b) & valid,
                           fuego=fuego_benchmark(b, extra.b12_255) & valid)


def a_utm(c, m):
    """Una máscara de la malla nativa de la imagen de c, en su malla UTM."""
    i, j, dentro = c.extra.nativa
    return dentro & m[i, j]


# ---------------------------------------------------------------- superposiciones de la descarga básica

OCHO = np.ones((3, 3), bool)
PIE_FILAS = 40  # escala, créditos y logo de Copernicus, abajo (R12)
RODILLA = render.HCV_RODILLA * 0.4  # ρ = 0,368: por encima, el SWIR comprime y su paso es de 0,021 por nivel
# Umbral de incoherencia del B04 (bajo la rodilla, sobre ella) y componente mínimo. PNG: la analítica no pasa de
# 0,015. JPG: de los probados, el menor con ≤ 0,1 % de falsas alarmas en la analítica pasada por el JPEG 92 de Pillow
# (0,06 %); marca el 69 % de las etiquetas del JPG real.
UMBRAL_SUP = {"png": (0.02, 0.02, 1), "jpg": (0.06, 0.5, 5)}


def barra(tc, sw, salto=20):
    """Filas de la barra superior, solo con las imágenes: el mayor salto de la mediana de luz por fila en el 10 % de
    arriba, si pasa de `salto` niveles (65–69 en la básica real, PNG y JPG; ≤ 2,3 en la analítica). 0 sin barra."""
    n = max(2, tc.shape[0] // 10)
    d = np.diff(np.median((tc[:n].astype(np.float32).mean(-1) + sw[:n].astype(np.float32).mean(-1)) / 2, axis=1))
    k = int(np.argmax(d))
    return k + 1 if d[k] > salto else 0


def incoherencia_b04(tc, sw):
    """|B04 del True Color − B04 del SWIR| y el mayor de los dos. Las dos capas traen B04: en un píxel de la imagen
    coinciden (en la analítica, ≤ 0,015), y en lo dibujado encima, que es igual en las dos capas, no."""
    b04_tc, b04_sw = render.inv_cb_optimizado(tc)[0][..., 0], render.inv_hcv(sw)[0][..., 2]
    return np.abs(b04_tc - b04_sw), np.maximum(b04_tc, b04_sw)


def superposicion(tc, sw, formato):
    """Filtro de escenario 1: lo dibujado encima de los píxeles (barra, etiquetas, escala, créditos), solo con las dos
    imágenes en su malla: la barra por filas y lo demás por incoherencia del B04, con 1 px de margen (antialias)."""
    u, u_alto, minimo = UMBRAL_SUP[formato]
    d, rho = incoherencia_b04(tc, sw)
    m = d > np.where(rho < RODILLA, u, u_alto)
    if minimo > 1:
        lab, _, tam = componentes(m)
        m = np.r_[False, tam >= minimo][lab]
    m = ndi.binary_dilation(m, OCHO)
    m[:barra(tc, sw)] = True
    return m


@cache
def superposicion_verdad():
    """Solo para catalogar, en la malla nativa de la básica: lo dibujado encima según el PNG (B04 incoherente > 0,02,
    con 1 px de margen) y la barra de R12 (36 filas). Vale para el PNG y el JPG, que son la misma vista. Tipos: barra,
    pie (escala, créditos y logo: lo de las 40 filas de abajo) y etiquetas (carreteras, pueblos, puntos kilométricos,
    iconos). No es una verdad independiente: es la misma física que el filtro, sin su umbral de JPEG."""
    tc, sw = leer("basica", "png")
    m = ndi.binary_dilation(incoherencia_b04(tc, sw)[0] > 0.02, OCHO)
    filas = np.broadcast_to(np.arange(m.shape[0])[:, None], m.shape)
    b = filas < BARRA_FILAS
    pie = m & ~b & (filas >= m.shape[0] - PIE_FILAS)
    return {"barra": b, "pie": pie, "etiquetas": m & ~b & ~pie}


def superposicion_utm(c):
    """superposicion() de las imágenes de c, calculada en su malla nativa y llevada a la UTM de c."""
    return a_utm(c, superposicion(c.extra.tc_nativa, c.extra.swir_nativa, c.formato))


def rellenar_superposicion(c, det=None):
    """El detector det (por defecto c.quemado) con cada píxel de superposición tomado del píxel sin superposición más
    cercano: devuelve lo quemado que tapa una etiqueta y quita lo que fabrica. La barra (2 km de alto) no se rellena:
    se quita."""
    tc, sw = c.extra.tc_nativa, c.extra.swir_nativa
    _, (fi, co) = ndi.distance_transform_edt(superposicion_utm(c), return_indices=True)
    barra_utm = a_utm(c, np.broadcast_to(np.arange(tc.shape[0])[:, None] < barra(tc, sw), tc.shape[:2]))
    return (c.quemado if det is None else det)[fi, co] & ~barra_utm


FILTROS_SUPERPOSICION = [
    dict(nombre="superposicion", aplica="quemado", necesita={"cinco"}, f=superposicion_utm),
    dict(nombre="superposicion_rellenar", aplica="quemado", necesita={"cinco"}, sustituye=True,
         f=rellenar_superposicion),
    dict(nombre="superposicion_fuego", aplica="fuego", necesita={"cinco"}, f=superposicion_utm),
]


def catalogo_superposiciones(par):
    """Falsos positivos (y lo quemado que se tapa) de los detectores ingenuos en cada tipo de superposición, en la
    parte de la malla UTM que cae en nuestra escena; y en un anillo de 4 px alrededor, por el rebote del JPEG."""
    c, r = contexto_exportacion(par), referencia("basica")
    t, ha = r.t, r.t["px_m"] ** 2 / 1e4
    tipos = {k: a_utm(c, m) & r.valid for k, m in superposicion_verdad().items()}
    toda = np.logical_or.reduce(list(tipos.values()))
    tipos["anillo_4px"] = ndi.binary_dilation(toda, OCHO, iterations=4) & ~toda & r.valid
    fp_dom, ref = t["domain"] & ~t["burned"], t["burned"]
    out = {}
    for k, m in tipos.items():
        out[k] = {"ha": round(float(m.sum() * ha), 1), "ha_dominio": round(float((m & t["domain"]).sum() * ha), 1),
                  "quemado_fp_fuera_ha": round(float((c.quemado & r.fuera & m).sum() * ha), 1),
                  "quemado_fp_dominio_ha": round(float((c.quemado & fp_dom & m).sum() * ha), 1),
                  "quemado_gris_ha": round(float((c.quemado & r.gris & m).sum() * ha), 1),
                  "quemado_ems_tapado_ha": round(float((ref & m).sum() * ha), 1),
                  "quemado_ems_tapado_sin_detectar_ha": round(float((ref & m & ~c.quemado).sum() * ha), 1),
                  "fuego_px": int((c.fuego & m).sum()), "fuego_fp_fuera_px": int((c.fuego & r.fuera & m).sum()),
                  "fuego_gris_px": int((c.fuego & r.gris & m).sum())}
    total = {"quemado_fp_fuera_ha": round(float((c.quemado & r.fuera).sum() * ha), 1),
             "quemado_fp_dominio_ha": round(float((c.quemado & fp_dom).sum() * ha), 1),
             "fuego_fp_fuera_px": int((c.fuego & r.fuera).sum())}
    return out | {"total_escena": total}


@cache
def referencia(descarga):
    """Solo para evaluar (ningún filtro la usa): verdad de EMS de R09 en la malla UTM de la descarga, la parte de la
    malla que cae en nuestra escena del 24 jul (valid), fuera_de_ems y quemado_ems de comun llevados por vecino."""
    utm, e = malla_utm(descarga), escena(NOMBRE)
    _, _, dentro = indices(malla_nativa(descarga), utm)
    i, j, en = indices(malla_escena(), utm)
    valid = dentro & en & e.valid[i, j]
    t = r09_ref.ems_ground_truth(utm, list(PRODUCTOS), valid)
    fuera = valid & fuera_de_ems(NOMBRE)[i, j]
    return SimpleNamespace(t=t, valid=valid, fuera=fuera, quemado_ems=valid & quemado_ems(NOMBRE)[i, j],
                           gris=valid & ~t["domain"] & ~fuera)


def evaluar_en(c, quemado=None, fuego=None):
    """comun.evaluar en la malla de un contexto de exportación, con las mismas claves. Solo cuenta nuestra escena."""
    r = referencia(c.descarga)
    t, valid, fuera, gris = r.t, r.valid, r.fuera, r.gris
    ha = t["px_m"] ** 2 / 1e4
    out = {}
    if quemado is not None:
        q = np.asarray(quemado, bool) & valid
        _, n, tam = componentes(q & fuera)
        out["quemado"] = {k: round(float(v), 4) for k, v in r09_ref.burned_area_metrics(q, t).items()} | {
            "iou_sin_borde": round(float(r09_ref.burned_area_metrics(q, t, buffer_px=1)["iou"]), 4),
            "fp_fuera_ha": round(float((q & fuera).sum() * ha), 1), "fp_fuera_componentes": int(n),
            "fp_fuera_ha_grandes": round(float(tam[tam >= math.ceil(GRANDE_HA / ha - 1e-9)].sum() * ha), 1),
            "gris_ha": round(float((q & gris).sum() * ha), 1),
            "gris_en_quemado_ems_ha": round(float((q & gris & r.quemado_ems).sum() * ha), 1)}
    if fuego is not None:
        f = np.asarray(fuego, bool) & valid
        h, a = r09_ref.hotspot_metrics(f, t), r09_ref.active_front_metrics(f, t)
        _, n, _ = componentes(f & fuera)
        out["fuego"] = {"px": int(f.sum()), "px_dominio": int((f & t["domain"]).sum()),
                        "llamas_40m": llamas_40m(h),
                        "frente_40m": round(float(a.get("completeness", {}).get(40, float("nan"))), 3),
                        "media_ems_a_nosotros_m": round(float(a.get("mean_ref2pred_m", float("nan"))), 1),
                        "fp_fuera_px": int((f & fuera).sum()), "fp_fuera_componentes": int(n),
                        "px_gris": int((f & gris).sum())}
    return out


def desfase(a, b, ok):
    """(filas, columnas) que hay que mover b para que caiga sobre a: correlación cruzada con ventana de Hann y el pico
    afinado evaluando la DFT inversa alrededor del máximo entero (Guizar-Sicairos et al. 2008), a 0,005 px. Sin
    blanquear el espectro: con la correlación de fase el pico se desvía hasta 0,1 px (probado en sintético)."""
    w = np.outer(np.hanning(a.shape[0]), np.hanning(a.shape[1]))
    a, b = (np.where(ok, x - x[ok].mean(), 0) * w for x in (a, b))
    F = np.fft.fft2(a) * np.conj(np.fft.fft2(b))
    p = np.array(np.unravel_index(np.argmax(np.fft.ifft2(F).real), F.shape), float)
    p = np.where(p > np.array(F.shape) / 2, p - F.shape, p)
    fy, fx = np.fft.fftfreq(F.shape[0]), np.fft.fftfreq(F.shape[1])
    for radio, paso in ((1.5, 0.05), (0.06, 0.005)):
        ys, xs = (c + np.arange(-radio, radio + paso / 2, paso) for c in p)
        R = (np.exp(2j * np.pi * np.outer(ys, fy)) @ F @ np.exp(2j * np.pi * np.outer(fx, xs))).real
        i, j = np.unravel_index(np.argmax(R), R.shape)
        p = np.array([ys[i], xs[j]])
    return float(p[0]), float(p[1])


def alineacion(c):
    """¿Cae la exportación donde la escena del 24 jul llevada a su malla UTM (vecino)? Desplazamiento del B8A por
    correlación de fase (m, +este y +norte), IoU del agua (B8A + B12 < 0,1) y parte del fuego (regla del benchmark,
    con bandas en la escena) de cada lado a ≤ 1 px del otro. Mismo cálculo con la escena movida 1 px, para escala."""
    e, utm = escena(NOMBRE), malla_utm(c.descarga)
    i, j, en = indices(malla_escena(), utm)
    ok = c.valid & en & e.valid[i, j]
    s = {b: e.r[b][i, j] for b in ("B8A", "B12")}
    dfil, dcol = desfase(c.b["B8A"], s["B8A"], ok)
    agua_c, agua_s = ((x["B8A"] + x["B12"] < 0.1) & ok for x in (c.b, s))
    fuego_c, fuego_s = c.fuego & ok, fuego_benchmark(s) & ok
    iou = lambda a, b: round(float((a & b).sum() / max((a | b).sum(), 1)), 3)  # noqa: E731
    cerca = lambda a, b: round(float((a & ndi.binary_dilation(b, np.ones((3, 3), bool))).sum() / max(a.sum(), 1)), 3)  # noqa: E731
    out = {"desfase_b8a_m": {"este": round(dcol * utm.T.a, 1), "norte": round(-dfil * utm.T.a, 1)}}
    for sufijo, mov in (("", 0), ("_escena_movida_1px", 1)):
        a, f = np.roll(agua_s, mov, 1), np.roll(fuego_s, mov, 1)
        out |= {"agua_iou" + sufijo: iou(agua_c, a),
                "fuego_a_1px" + sufijo: {"exportacion": cerca(fuego_c, f), "escena": cerca(f, fuego_c)}}
    return out | {"px_agua": [int(agua_c.sum()), int(agua_s.sum())],
                  "px_fuego": [int(fuego_c.sum()), int(fuego_s.sum())]}


def medir_exportacion(filtros, pares=tuple(PARES)):
    """comun.medir sobre las exportaciones: cada filtro solo frente a la línea base de cada par. Un filtro es el dict
    de las familias (f: contexto -> lo que QUITA, o el detector nuevo entero si sustituye=True)."""
    out = {}
    for par in pares:
        c = contexto_exportacion(par)
        res = out[par] = {"base": evaluar_en(c, c.quemado, c.fuego)}
        for flt in filtros:
            t0 = time.perf_counter()
            m = np.asarray(flt["f"](c), bool)
            dt = time.perf_counter() - t0
            det = c.quemado if flt["aplica"] == "quemado" else c.fuego
            nuevo = m & c.valid if flt.get("sustituye") else det & ~m
            res[flt["nombre"]] = evaluar_en(c, **{flt["aplica"]: nuevo}) | {
                "segundos": round(dt, 3), "px_quitados": int((det & ~nuevo).sum()),
                "px_anadidos": int((nuevo & ~det).sum())}
    return out


def medir_cadena_exportacion(cadena_quemado=None, cadena_fuego=None, pares=tuple(PARES)):
    """Métricas de una cadena sobre cada par real: cadena_quemado y cadena_fuego reciben el contexto del par (los
    mismos campos que comun.contexto) y devuelven el detector nuevo entero; None deja el ingenuo. Devuelve
    {par: métricas de evaluar_en, con los segundos de cada cadena}."""
    out = {}
    for par in pares:
        c, seg = contexto_exportacion(par), {}
        det = {}
        for nombre, cadena, base in (("quemado", cadena_quemado, c.quemado), ("fuego", cadena_fuego, c.fuego)):
            t0 = time.perf_counter()
            det[nombre] = base if cadena is None else np.asarray(cadena(c), bool) & c.valid
            seg[nombre] = round(time.perf_counter() - t0, 3)
        out[par] = evaluar_en(c, **det) | {"segundos": seg}
    return out


# ---------------------------------------------------------------- comprobaciones y filtros de las familias

# Filtros de escenario 1 (solo «cinco») que las familias recomiendan usar u opcionales
RECOMENDADOS = {"suelo_claro": ("suelo", "usar"), "nir_sobre_media": ("suelo", "opcional"),
                "componente_sin_carbon": ("cicatriz", "usar"), "lejos_del_frente_1km": ("cicatriz", "opcional"),
                "nbr_indefinido": ("oscuras", "usar"), "ndwi_03": ("oscuras", "opcional"),
                "cercania_evento": ("contexto", "usar"), "histeresis_nbr": ("contexto", "opcional"),
                "histeresis_y_cercania": ("contexto", "opcional"),
                "histeresis_cercania_y_cierre": ("contexto", "usar"), "cierre_3x3": ("contexto", "opcional"),
                "cercania_y_cierre": ("contexto", "opcional"), "fuego_sin_minimo_2px": ("contexto", "opcional"),
                "semilla_255_b8a": ("fuego", "usar"), "destello": ("fuego", "usar"), "combinado_e1": ("fuego", "usar")}


def filtros_familias():
    """Los filtros de RECOMENDADOS, tal cual los definen las familias. Leen c.b, c.valid, c.extra, c.T.a (el píxel en
    m) y c.k (no entero aquí), así que corren sin cambios en la malla UTM de las exportaciones."""
    import cicatriz
    import contexto as fam_contexto
    import fuego
    import oscuras
    import suelo
    todos = {f["nombre"]: f for m in (suelo, cicatriz, oscuras, fam_contexto, fuego) for f in m.FILTROS}
    out = [todos[n] | {"familia": fam, "recomendacion": rec} for n, (fam, rec) in RECOMENDADOS.items()]
    assert all(f["necesita"] == {"cinco"} for f in out), [f["nombre"] for f in out if f["necesita"] != {"cinco"}]
    return out


def textura(descarga):
    """¿Reduce Copernicus Browser por vecino más próximo, como dice su grafo openEO (R12)? ρ12 de la exportación real
    (PNG) frente a la escena simulada en su malla nativa por vecino y tras una media de 3×3 px de 20 m: correlación con
    la real, desviación típica, diferencia media con el vecino de la derecha y píxeles con ρ12 ≥ 0,35 (la semilla de
    la regla de fuego). Donde hay escena y, en la básica, no hay superposición."""
    sims = {o: simular(descarga, "png", o) for o in ("vecino", "media3")}
    ok = sims["vecino"][0].any(-1)
    if descarga == "basica":
        ok &= ~np.logical_or.reduce(list(superposicion_verdad().values()))
    b12 = {"real": cinco(*leer(descarga, "png"))[0]["B12"]} | {o: cinco(*s)[0]["B12"] for o, s in sims.items()}
    par = ok[:, 1:] & ok[:, :-1]
    return {k: {"r_con_real": round(float(np.corrcoef(v[ok], b12["real"][ok])[0, 1]), 4),
                "std": round(float(v[ok].std()), 4),
                "dif_con_vecino": round(float(np.abs(np.diff(v, axis=1))[par].mean()), 4),
                "px_b12_035": int((v[ok] >= 0.35).sum())} for k, v in b12.items()} | {"px": int(ok.sum())}


def registro_r07():
    """Comprobación de las mallas nativas con el registro de R07 (SIFT, afinado y CRS) contra el render SWIR de la
    escena del 24 jul: distancia en m entre las esquinas de la malla usada y las del registro, y CRS que elige."""
    sys.path.insert(0, str(AQUI.parent / "r7-registro"))
    import registro
    e = escena(NOMBRE)
    r = registro.gris(render.a_8bit(render.hcv(np.stack([e.r[b] for b in ("B12", "B8A", "B04")], -1))))
    sift = registro.sift()
    rasgos = sift.extraer(r, referencia=True)
    out = {}
    for descarga in ("analitica", "basica"):
        nat = malla_nativa(descarga)
        q = registro.gris(leer(descarga, "png")[1].astype(np.float32))
        grueso = registro.registrar(sift, q, r, rasgos, lado_ref=10_000)
        fino = registro.registrar_fino(sift, q, r, grueso)
        crs, T, residuo = registro.georreferenciar(fino, e.T, "EPSG:32630")
        h, w = nat.shape
        a = Transformer.from_crs(crs, UTM, always_xy=True)
        b = Transformer.from_crs(nat.crs, UTM, always_xy=True)
        d = [float(np.hypot(*np.subtract(a.transform(*(T * p)), b.transform(*(nat.T * p)))))
             for p in ((0, 0), (w, 0), (0, h), (w, h))]
        out[descarga] = {"crs_elegido": crs, "inliers": fino.inliers, "residuo_m": round(residuo, 1),
                         "esquinas_m": [round(x, 1) for x in d], "escala_registro": [round(T.a, 6), round(T.e, 6)],
                         "escala_malla": [round(nat.T.a, 6), round(nat.T.e, 6)]}
    return out


def _autocomprobacion():
    campo = ndi.gaussian_filter(np.random.default_rng(0).normal(size=(300, 400)), 1.5)
    for mov in ((2, -3), (1.7, -0.4), (0.25, 0.5)):
        b, a = campo[50:250, 50:350], ndi.shift(campo, mov, order=3, mode="wrap")[50:250, 50:350]
        d = desfase(a, b, np.ones(a.shape, bool))
        assert abs(d[0] - mov[0]) < 0.03 and abs(d[1] - mov[1]) < 0.03, (mov, d)
    m = Malla(Affine(20, 0, 1000, 0, -20, 5000), UTM, (4, 5))
    i, j, dentro = indices(m, m)
    assert dentro.all() and (i == np.arange(4)[:, None]).all() and (j == np.arange(5)).all()
    i, j, dentro = indices(m, Malla(m.T * Affine.translation(3, 0), UTM, (4, 5)))
    assert dentro[:, :2].all() and not dentro[:, 2:].any() and (j[:, :2] == [3, 4]).all()
    # barra oscura de 4 filas y un escudo de carretera pintado igual en las dos capas; B04 de las dos ≈ 0,079
    tc = np.full((60, 80, 3), 120, np.uint8)
    sw = np.stack([np.full((60, 80), v, np.uint8) for v in (90, 140, 50)], -1)
    assert incoherencia_b04(tc, sw)[0].max() < 0.02 and barra(tc, sw) == 0 and not superposicion(tc, sw, "png").any()
    tc[:4] //= 2
    sw[:4] //= 2
    tc[30:33, 40:50] = sw[30:33, 40:50] = (243, 227, 207)
    s = superposicion(tc, sw, "png")
    assert barra(tc, sw) == 4 and s[:4].all() and s[29:34, 39:51].all() and not s[10:28].any(), s.sum()
    assert s.sum() == 4 * 80 + 5 * 12, s.sum()


if __name__ == "__main__":
    _autocomprobacion()
    if not (CB / "2026-07-24_swir_basica.png").exists():
        sys.exit("autocomprobación OK (sin data/external/cb-exportaciones: solo la parte sintética)")
    t_ini = time.perf_counter()
    res = {"mallas": {}, "registro_r07": registro_r07()}
    print("registro R07:", json.dumps(res["registro_r07"]), flush=True)
    for descarga in ("analitica", "basica"):
        nat, utm = malla_nativa(descarga), malla_utm(descarga)
        i, j, dentro = indices(nat, utm)
        usados = np.unique(i[dentro] * nat.shape[1] + j[dentro]).size
        res["mallas"][descarga] = {"crs_nativo": str(nat.crs), "transformada_nativa": list(nat.T)[:6],
                                   "forma_nativa": list(nat.shape), "px_utm_m": round(utm.T.a, 3),
                                   "k": round(utm.T.a / 20, 3), "forma_utm": list(utm.shape),
                                   "px_nativos_repetidos": int(dentro.sum() - usados),
                                   "px_nativos_sin_usar": int(nat.shape[0] * nat.shape[1] - usados)}
    res["textura_b12"] = {d: textura(d) for d in ("analitica", "basica")}
    print("textura:", json.dumps(res["textura_b12"]), flush=True)

    base = json.loads((AQUI / "linea_base.json").read_text())[EV]
    res["alineacion"], res["ingenuos"] = {}, {"linea_base_png60": base["png60"], "linea_base_jpg60": base["jpg60"]}
    for par in PARES | SIMULADOS:
        c = contexto_exportacion(par)
        if par in PARES:
            res["alineacion"][par] = alineacion(c)
        res["ingenuos"][par] = evaluar_en(c, c.quemado, c.fuego)
        print(par, json.dumps(res["ingenuos"][par], ensure_ascii=False), flush=True)
    contexto_exportacion.cache_clear()

    v = superposicion_verdad()
    tc, sw = leer("basica", "png")
    opaco = (tc == sw).all(-1)
    toda = np.logical_or.reduce(list(v.values()))
    a_tc, a_sw = leer("analitica", "png")
    res["superposiciones"] = {
        "mascara_px": {k: int(m.sum()) for k, m in v.items()} | {
            "opacos_tc_igual_swir": int(opaco.sum()), "opacos_dentro": int((opaco & toda).sum()),
            "analitica_incoherente_002": int((incoherencia_b04(a_tc, a_sw)[0] > 0.02).sum())},
        **{par: catalogo_superposiciones(par) for par in ("basica_png", "basica_jpg")}}
    print("superposiciones:", json.dumps(res["superposiciones"], ensure_ascii=False), flush=True)
    # El filtro de escenario 1 frente a la máscara del PNG: cuánto de ella marca y cuánto marca fuera (a > 2 px)
    cerca = ndi.binary_dilation(toda, OCHO, iterations=2)
    res["filtro_superposiciones"] = {"frente_a_la_mascara": {}}
    for formato in ("png", "jpg"):
        s = superposicion(*leer("basica", formato), formato)
        res["filtro_superposiciones"]["frente_a_la_mascara"][formato] = {
            "px": int(s.sum()), "marca_de_la_mascara": round(float(s[toda].mean()), 3),
            "marca_de_las_etiquetas": round(float(s[v["etiquetas"]].mean()), 3),
            "fuera_a_mas_de_2px": int((s & ~cerca).sum())}
    res["filtro_superposiciones"]["analitica_png_px"] = int(superposicion(a_tc, a_sw, "png").sum())
    res["filtro_superposiciones"]["metricas"] = medir_exportacion(FILTROS_SUPERPOSICION)
    print("filtro superposiciones:", json.dumps(res["filtro_superposiciones"], ensure_ascii=False), flush=True)

    fam = filtros_familias()
    res["filtros_familias"] = {
        "recomendacion": {f["nombre"]: [f["familia"], f["recomendacion"], f["aplica"]] for f in fam},
        "real": medir_exportacion(fam), "tras_quitar_superposiciones": {}}
    # Lo mismo en la básica con las superposiciones ya quitadas de los dos detectores (filtro de escenario 1)
    for par in ("basica_png", "basica_jpg"):
        c = contexto_exportacion(par)
        sup = superposicion_utm(c)
        limpio = SimpleNamespace(**vars(c) | {"quemado": c.quemado & ~sup, "fuego": c.fuego & ~sup})
        r = res["filtros_familias"]["tras_quitar_superposiciones"][par] = {
            "base": evaluar_en(limpio, limpio.quemado, limpio.fuego)}
        for flt in fam:
            m, det = np.asarray(flt["f"](limpio), bool), getattr(limpio, flt["aplica"])
            r[flt["nombre"]] = evaluar_en(limpio, **{flt["aplica"]: m & c.valid if flt.get("sustituye") else det & ~m})
    contexto_exportacion.cache_clear()
    print("familias sobre las exportaciones hechas", flush=True)
    from comun import ENTRADAS_60, contexto, medir
    res["filtros_familias"]["simulado_60m"] = medir(fam, claves=(EV,), entradas=ENTRADAS_60)[EV]
    contexto.cache_clear()
    # La API para el integrador: sin cadenas da la línea base; con las del filtro de superposiciones, lo de medir
    sin_cadena = medir_cadena_exportacion()
    assert all({k: v for k, v in sin_cadena[p].items() if k != "segundos"} == res["ingenuos"][p] for p in PARES)
    con = medir_cadena_exportacion(rellenar_superposicion, lambda c: c.fuego & ~superposicion_utm(c))
    m = res["filtro_superposiciones"]["metricas"]
    assert all(con[p]["quemado"] == m[p]["superposicion_rellenar"]["quemado"]
               and con[p]["fuego"] == m[p]["superposicion_fuego"]["fuego"] for p in PARES)
    res["segundos_total"] = round(time.perf_counter() - t_ini, 1)
    (AQUI / "resultados_exportacion_real.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print("escrito", AQUI / "resultados_exportacion_real.json", res["segundos_total"], "s")
