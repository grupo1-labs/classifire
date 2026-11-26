# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "rasterio>=1.4", "shapely>=2", "pyproj", "scipy", "pillow>=10",
#                 "opencv-python-headless>=4.10"]  # OpenCV solo para el registro de R07 (parte «tiempo»)
# ///
"""R05, robustez de las cadenas finales de cadena.py, que se importa y no se toca. Cuatro partes:
escala        la cadena 1 con el tamaño de píxel mal supuesto (60 m sobre 20 m y 20 m sobre 60 m) y con el que daría el
              lado largo de la imagen; qué pasos leen la escala y cómo se obtendría en el escenario 1.
casos         la cadena 1 sobre los casos de prueba (24 y 26 jul), leídos con su render (R01) y con la verdad de EMS en
              la malla de cada caso (metodologia-operativa.md §4); qué paso falla en cada uno.
sensibilidad  cada umbral de cada cadena a ×0,8 y ×1,2, uno cada vez y dentro de la cadena, en sus dos filas; al lado,
              lo que ya midieron las familias con el filtro solo (resultados_*.json).
tiempo        el escenario 2 de punta a punta: la cadena 2 más el registro de R07 (research/prototipos/r7-registro).

Uso (desde la raíz del repo; ~1 h con la máquina compartida):
    uv run research/prototipos/r5-falsos-positivos/robustez.py                 # las cuatro partes
    uv run research/prototipos/r5-falsos-positivos/robustez.py casos tiempo    # solo esas; el resto del JSON se queda
Escribe resultados_robustez.json junto a este archivo. La verdad de EMS y de los casos solo evalúa: ningún paso la ve.
"""

import json
import math
import os
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import rasterio
from PIL import Image
from pyproj import Transformer
from rasterio.transform import Affine
from scipy import ndimage as ndi

import cadena as K
import cicatriz
import comun
import exportacion_real as exportacion
import fuego
import oscuras
import suelo
import contexto as reglas  # la familia «contexto»; comun.contexto es otra cosa
from comun import (AQUI, DATOS, EVENTOS, PREVIA, S2, contexto, escena, evaluar, fuego_benchmark, fuera_de_ems, previa,
                   quemado_ems, quemado_nbr, r09_ref, render)

SALIDA = AQUI / "resultados_robustez.json"
CADENA = json.loads((AQUI / "resultados_cadena.json").read_text())  # la cadena tiene que dar lo mismo que ahí (assert)
FILAS = ("filtros_de_fp", "filtros_y_cierre")
FACTORES = (0.8, 1.2)
HAY_EXPORTACIONES = (exportacion.CB / "2026-07-24_swir_basica.png").exists()


def _fac(f):
    return f"×{f:g}".replace(".", ",")


def _guardar(res):
    SALIDA.write_text(json.dumps(res, indent=1, ensure_ascii=False))


@contextmanager
def _con(modulo, **valores):
    """Atributos de un módulo cambiados mientras dura el bloque: las familias leen sus umbrales al llamarse."""
    antes = {k: getattr(modulo, k) for k in valores}
    for k, v in valores.items():
        setattr(modulo, k, v)
    try:
        yield
    finally:
        for k, v in antes.items():
            setattr(modulo, k, v)


# ---------------------------------------------------------------- medir una cadena

_REFERENCIAS = {}  # clave de un caso -> su referencia en la malla del caso (referencia_caso)
_referencia_utm = exportacion.referencia
# exportacion_real.evaluar_en mide en la malla de exportacion_real.referencia(clave): con la clave de un caso, la suya
exportacion.referencia = lambda clave: _REFERENCIAS[clave] if clave in _REFERENCIAS else _referencia_utm(clave)


def _medida(r, ems_ha):
    out = {"quemado": {k: r["quemado"][k] for k in K.Q_CLAVES}, "quemado_ems_ha": round(ems_ha, 1)}
    return out | ({"fuego": {k: r["fuego"][k] for k in K.F_CLAVES}} if "fuego" in r else {})


def evaluador(c, clave=None):
    """Las métricas de cadena.medir para c: comun.evaluar con la verdad del evento o, con la clave de una exportación
    real o de un caso, exportacion_real.evaluar_en con la verdad en la malla de c. Sin fuego, solo el área quemada."""
    if clave is None:
        return lambda q, f=None: _medida(evaluar(c.clave, q, f, c.k), K._ems_ha(c, q))
    r = exportacion.referencia(clave)
    ha = r.t["px_m"] ** 2 / 1e4
    return lambda q, f=None: _medida(exportacion.evaluar_en(SimpleNamespace(descarga=clave), q, f),
                                     float((q & r.quemado_ems).sum() * ha))


def _aplicar(x, p, m):
    """El estado (el contexto con quemado y fuego) tras el paso p, que devolvió m: un paso de cadena.ejecutar."""
    nuevo = m & x.valid if p.get("sustituye") else getattr(x, p["aplica"]) & ~m
    return SimpleNamespace(**vars(x) | {p["aplica"]: nuevo})


def _seguir(x, pasos):
    for p in pasos:
        x = _aplicar(x, p, K.mascara_paso(x, p))
    return x


def _filas(xf, xq, evalua, fuego_cadena=None):
    """Las dos filas desde el estado antes del cierre (xf) y después (xq). El fuego, si es el de la cadena
    (fuego_cadena = (máscara, métricas)), no se vuelve a medir: el cierre solo toca el área quemada."""
    if fuego_cadena is not None and np.array_equal(xf.fuego, fuego_cadena[0]):
        a = evalua(xf.quemado) | {"fuego": fuego_cadena[1]}
    else:
        a = evalua(xf.quemado, xf.fuego)
    return {"filtros_de_fp": a, "filtros_y_cierre": evalua(xq.quemado) | {"fuego": a["fuego"]}}


def filas(c, cad, evalua):
    """Las dos filas de una cadena sobre c: filtros de FP y filtros + cierre (el cierre es su último paso)."""
    pasos = K.lista(cad)
    assert pasos[-1]["nombre"].startswith("cierre_"), cad
    K._precargar(c, pasos)
    xf = _seguir(c, pasos[:-1])
    return _filas(xf, _seguir(xf, pasos[-1:]), evalua)


def _igual(mio, suyo):
    """Una fila igual que en resultados_cadena.json: la cadena no ha cambiado y este arnés la reproduce."""
    assert mio["quemado"] == suyo["quemado"] and mio["fuego"] == suyo["fuego"], (mio, suyo)


def _linea(nombre, r):
    q, f = r["quemado"], r["fuego"]
    print(f"{nombre:52s} IoU {q['iou']:.4f} CE {q['ce']:.4f} OE {q['oe']:.4f} área {q['area_err_pct']:+6.1f} % FP "
          f"fuera {q['fp_fuera_ha']:7.1f} ha gris {q['gris_en_quemado_ems_ha']:6.0f} | llamas {f['llamas_40m']:>5s} "
          f"falso fuego {f['fp_fuera_px']}/{f['fp_fuera_componentes']}", flush=True)


# ---------------------------------------------------------------- 1. escala

def con_escala(c, px):
    """c creyendo que el píxel mide px m: la malla escalada (la cercanía, su ancla y el cierre leen c.T) y k = px / 20
    (la holgura del destello lee c.k). La verdad y las métricas siguen en la malla real."""
    return SimpleNamespace(**vars(c) | {"T": c.T * Affine.scale(px / abs(c.T.a)), "k": px / 20})


def efectivos(px_creido, px_real):
    """Lo que hace la cadena 1 en el terreno si cree que el píxel mide px_creido y mide px_real (del código)."""
    r = round(K.CIERRE_M / px_creido)
    h = math.ceil(fuego.HOLGURA_DESTELLO_M / px_creido - 1e-9)  # fuego.f_destello con k = px_creido / 20
    s = px_real / px_creido
    return {"cercania_km": round(reglas.LEJOS_M * s / 1000, 2), "ancla_trozo_min_ha": round(reglas.EVENTO_HA * s ** 2, 1),
            "cierre_px": r, "cierre_m": round(r * px_real, 1), "destello_px": h, "destello_m": round(h * px_real, 1)}


def ancho_zona_m(descarga="analitica"):
    """Ancho este-oeste en el terreno de la zona de R12 (la vista de las exportaciones reales del 24 jul): la fila central
    de la malla nativa de la descarga, en UTM 30N."""
    nat = exportacion.malla_nativa(descarga)
    h, w = nat.shape
    a = Transformer.from_crs(nat.crs, exportacion.UTM, always_xy=True)
    (x0, y0), (x1, y1) = (a.transform(*(nat.T * p)) for p in ((0, h / 2), (w, h / 2)))
    return math.hypot(x1 - x0, y1 - y0)


# Qué lee de la escala cada paso de las cadenas, del código de las familias y de cadena.py (lee_escala lo comprueba)
LEE_ESCALA = {
    "semilla_255_b8a": "nada: reflectancia (ρ8A ≤ 0,30)",
    "semilla_255_b8a_salvo_jpeg_grueso": "c.T: sin semilla con JPEG de píxel > 40 m (JPEG_GRUESO_M)",
    "destello": "c.k: holgura de 40 m = ceil(40 / (20·k)) px (fuego.HOLGURA_DESTELLO_M)",
    "b12_b11": "nada: reflectancia",
    "persistencia_swir": "nada en metros (1 px de holgura); c.k solo lleva la previa a la malla",
    "superposicion_rellenar": "nada: la barra va en filas y el margen es de 1 px",
    "nbr_indefinido": "nada: reflectancia",
    "agua_worldcover_y_nbr_indefinido": "nada; c.k solo lleva WorldCover a la malla",
    "cercania_evento": "c.T: 5 km de radio (LEJOS_M) y 30 ha de trozo del ancla (EVENTO_HA)",
    "roteta_sin_focos_sin_fuego": "nada; c.k solo lleva la previa a la malla",
    "componente_sin_carbon": "No lee escala: componentes y BAI en las bases E1/E3 y al heredarlo en E2/E4",
    "cierre_40m": "c.T: 40 m de radio = round(40 / píxel) px (CIERRE_M)",
}
FUERA_DE_LOS_PASOS = {
    "regla de fuego (comun.fuego_benchmark)": "no lee la escala: 2 pasos de crecimiento y criba de 2 px, en px (a 60 m son "
                                              "120 m y 0,72 ha)",
    "detector ingenuo (comun.quemado_nbr)": "no lee la escala: NBR por píxel",
    "áreas en ha, tolerancias de R09 en m (llamas y frentes a 40 m)": "sí: sin escala, en px (ADR 0004, "
                                                                      "metodologia-operativa.md §3.5)",
}


def lee_escala():
    """Qué pasos de las cadenas cambian si se cree que el píxel mide el triple: cada paso solo, sobre el ingenuo del 24 jul
    (jpg90 para los de «cinco», bandas para los que piden B11), con c.T ×3 y, en el destello, también con c.k ×3. Los
    pasos con previa o WorldCover usan c.k para llevarlos a la malla, así que ahí c.k no se cambia. Medido."""
    nombres = sorted({n for cad in K.CADENAS.values() for n in cad["fuego"] + cad["quemado"]})
    out = {}
    for entrada in ("jpg90", "bandas"):
        c = contexto("24jul", entrada)
        K._precargar(c, [K.PASOS[n] for n in nombres])
        for n in nombres:
            p = K.PASOS[n]
            if n in out or (entrada == "jpg90" and "bandas" in p["necesita"]):
                continue
            m = np.asarray(p["f"](c), bool)
            cambia = {"T_x3": SimpleNamespace(**vars(c) | {"T": c.T * Affine.scale(3)})}
            if n == "destello":
                cambia["k_x3"] = SimpleNamespace(**vars(c) | {"k": 3})
            out[n] = {"entrada": entrada, "lee": LEE_ESCALA[n], "px_que_marca": int(m.sum())} | {
                f"px_que_cambian_con_{k}": int((np.asarray(p["f"](x), bool) != m).sum()) for k, x in cambia.items()}
        contexto.cache_clear()
    K._vaciar()
    return out


def tabla_lado_largo(ancho):
    """El píxel que daría el lado largo (el ancho de la zona de R12 entre el lado largo en px) frente al real."""
    T, _, (h, w) = comun._malla(S2 / EVENTOS["24jul"][0])
    imagenes = {"escena a 20 m (png, jpg90)": (max(h, w), abs(T.a)),
                "escena a 60 m (png60, jpg60)": (max(len(range(1, h, 3)), len(range(1, w, 3))), 3 * abs(T.a))}
    if HAY_EXPORTACIONES:
        for d in ("analitica", "basica"):
            imagenes[f"exportación {d} real"] = (max(exportacion.malla_nativa(d).shape), exportacion.malla_utm(d).T.a)
    for nombre in ("recorte-reescalado", "tamanos-distintos"):
        for capa in ("swir", "true_color"):
            Tc, _, forma = r09_ref.case_grid(CARPETAS["24jul"] / nombre, capa)
            imagenes[f"caso {nombre}, {capa}"] = (max(forma), math.sqrt(abs(Tc.a * Tc.e)))
    return {k: {"lado_largo_px": L, "px_real_m": round(p, 3), "px_del_lado_largo_m": round(ancho / L, 3),
                "error_pct": round(100 * (ancho / L / p - 1), 1)} for k, (L, p) in imagenes.items()}


def escala(res):
    """La cadena 1 en los dos eventos con la escala correcta, con la mal supuesta (60 m sobre png y jpg90, que son de
    20 m; 20 m sobre png60 y jpg60) y con la del lado largo; las exportaciones reales con su píxel y con 20 m."""
    ancho = {d: round(ancho_zona_m(d), 1) for d in ("analitica", "basica")} if HAY_EXPORTACIONES else {}
    out = res["escala"] = {
        "como": "cadena.CADENAS[1] con con_escala(c, píxel supuesto): c.T escalado y c.k = píxel / 20. Las métricas, en la "
                "malla real (comun.evaluar, o exportacion_real.evaluar_en en las exportaciones). «en_el_terreno» sale del "
                "código (efectivos), no se mide. El lado largo supone que la imagen cubre la zona de R12 (la de las "
                "exportaciones reales): píxel = ancho de esa zona / lado largo.",
        "ancho_zona_r12_m": ancho, "cadena_1": {}, "exportacion_real": {}}
    ancho_m = ancho.get("analitica", 85_600.0)  # R12 da 86 km si no están las exportaciones
    for ev in EVENTOS:
        for entrada in K.CADENAS[1]["entradas"]:
            c = contexto(ev, entrada)
            px, evalua = abs(c.T.a), evaluador(c)
            r = {"px_real_m": px, "lado_largo_px": max(c.shape), "ingenuo": evalua(c.quemado, c.fuego)}
            _igual(r["ingenuo"], CADENA["cadenas"]["1"]["resultados"][ev][entrada]["ingenuo"])
            for nombre, px_c in (("correcta", px), ("mal_supuesta", 60.0 if c.k == 1 else 20.0),
                                 ("lado_largo", ancho_m / max(c.shape))):
                r[nombre] = filas(con_escala(c, px_c), K.CADENAS[1], evalua) | {
                    "px_supuesto_m": round(px_c, 2), "en_el_terreno": efectivos(px_c, px)}
                _linea(f"escala {ev} {entrada} {nombre} ({px_c:.1f} m)", r[nombre]["filtros_y_cierre"])
            for fila in FILAS:
                _igual(r["correcta"][fila], CADENA["cadenas"]["1"]["resultados"][ev][entrada][fila])
            for n in ("mal_supuesta", "lado_largo"):
                r[f"{n}_menos_correcta"] = {f: K.diferencia(r[n][f], r["correcta"][f]) for f in FILAS}
            out["cadena_1"].setdefault(ev, {})[entrada] = r
            contexto.cache_clear()
        K._vaciar()
        _guardar(res)
    for par in exportacion.PARES if HAY_EXPORTACIONES else ():
        c = exportacion.contexto_exportacion(par)
        px, evalua = abs(c.T.a), evaluador(c, c.descarga)
        r = {"px_real_m": round(px, 3), "lado_largo_px": max(exportacion.malla_nativa(c.descarga).shape)}
        for nombre, px_c in (("correcta", px), ("20m_supuestos", 20.0)):
            r[nombre] = filas(con_escala(c, px_c), K.CADENAS[1], evalua) | {
                "px_supuesto_m": round(px_c, 2), "en_el_terreno": efectivos(px_c, px)}
            _linea(f"escala {par} {nombre}", r[nombre]["filtros_y_cierre"])
        _igual(r["correcta"]["filtros_y_cierre"], CADENA["exportacion_real"]["escenario_1"][par])
        r["20m_supuestos_menos_correcta"] = {f: K.diferencia(r["20m_supuestos"][f], r["correcta"][f]) for f in FILAS}
        out["exportacion_real"][par] = r
    out["lee_escala"] = lee_escala()
    out["fuera_de_los_pasos"] = FUERA_DE_LOS_PASOS
    out["lado_largo"] = tabla_lado_largo(ancho_m)


# ---------------------------------------------------------------- 2. casos de prueba

CASOS = ("cb-por-defecto", "cb-por-defecto-jpg", "png-lineal", "recorte-reescalado", "tamanos-distintos",
         "true-color-hoc", "swir-b12-b11-b8a")  # el primero es el control de su fecha
CARPETAS = {"24jul": DATOS / "casos/sierra-oeste-2026-07-24", "26jul": DATOS / "casos/sierra-oeste-2026-07-26"}
LECTURAS = {
    "por_defecto": "render de cada imagen con render.detectar_render (si el True Color sale «desconocido», el de "
                   "Copernicus Browser, R01 §8) y sus inversas; canales del SWIR B12-B8A-B04 y todo B12 = 255 siembra, "
                   "como en comun.escenario1: lo que la cadena da por hecho",
    "r01": "lo mismo, pero el B12 = 255 solo siembra si el SWIR es hcv (R01 §8: en el lineal, 255 es ρ ≥ 0,4)",
    "bandas_del_caso": "lo de r01 con los canales del SWIR que dice caso.json (B12-B11-B8A): B8A del azul y B11 del verde",
}


def _imagen(d, nombre):
    ruta = next(r for ext in ("png", "jpg") if (r := d / f"{nombre}.{ext}").exists())
    return Image.open(ruta).convert("RGB"), ruta.suffix[1:]


def leer_caso(d, ev, lectura):
    """Un caso como lo leería el escenario 1 (LECTURAS), en la malla del SWIR: si el True Color mide distinto, se reduce
    con BOX, como experimento.leer_imagen de R01. Devuelve el contexto (los campos de comun.contexto) y lo leído."""
    caso = json.loads((d / "caso.json").read_text())
    tc, formato = _imagen(d, "true_color")
    sw, _ = _imagen(d, "swir")
    tamano_tc = tc.size
    if tc.size != sw.size:
        tc = tc.resize(sw.size, Image.BOX)
    tc, sw = np.asarray(tc), np.asarray(sw)
    r_tc, r_sw, det = render.detectar_render(tc, sw)
    rtc, sat_tc = render.RENDERS["cb_optimizado" if r_tc == "desconocido" else r_tc][1](tc)
    rsw, sat_sw = render.RENDERS[r_sw][1](sw)
    canales = caso["swir"].split()[0].split("-") if lectura == "bandas_del_caso" else ["B12", "B8A", "B04"]
    b = {"B04": rtc[..., 0], "B03": rtc[..., 1], "B02": rtc[..., 2]} | {
        n: rsw[..., i] for i, n in enumerate(canales) if n != "B04"}
    b = {k: v.astype(np.float32) for k, v in b.items()}
    del rtc, rsw
    valid = tc.any(-1) | sw.any(-1)
    b12_255 = (sw[..., 0] == 255) & (lectura == "por_defecto" or r_sw == "hcv")
    T, crs, shape = r09_ref.case_grid(d)
    nombre = str(Path(caso["escena"]).relative_to(S2))
    c = SimpleNamespace(clave=ev, escena=nombre, zona=nombre.split("/")[0], entrada=d.name, formato=formato,
                        k=abs(T.a) / 20, b=b, extra=SimpleNamespace(tc=tc, swir=sw, sat_tc=sat_tc, sat_swir=sat_sw,
                                                                    b12_255=b12_255),
                        scl=None, valid=valid, T=T, crs=crs, shape=shape, quemado=quemado_nbr(b) & valid,
                        fuego=fuego_benchmark(b, b12_255) & valid)
    fin = lambda x: round(x, 4) if x is not None and math.isfinite(x) else None  # noqa: E731
    info = {"escena": nombre, "lectura": LECTURAS[lectura],
            "render_del_caso": {"true_color": caso["true_color"], "swir": caso["swir"]},
            "render_detectado": {"true_color": r_tc, "swir": r_sw},
            "detectar_render": {"residuos": {k: fin(v) for k, v in det["residuos"].items()},
                                "picos_255": {k: fin(v) for k, v in det["picos_255"].items()}},
            "rho_de_b12_254,5": round(float(render.RENDERS[r_sw][1](np.full((1, 1, 3), 254.5))[0][0, 0, 0]), 3),
            "canales_swir": canales, "formato": formato, "px_m": round(abs(T.a), 3), "forma": list(shape),
            "tamano_true_color": list(tamano_tc)}
    return c, info


_VERDAD = {}  # (evento, malla) -> (valid, verdad) del último caso: los PNG de una fecha comparten valid y malla


def referencia_caso(d, c):
    """exportacion_real.referencia en la malla de un caso: la verdad de R09 con caso.json (metodologia-operativa.md §4) y
    fuera_de_ems y quemado_ems de la escena del caso llevados a su malla por vecino (contexto.muestrear)."""
    clave = (c.clave, tuple(c.T), c.shape)
    if clave in _VERDAD and np.array_equal(_VERDAD[clave][0], c.valid):
        t = _VERDAD[clave][1]
    else:
        t = r09_ref.ems_ground_truth(d, list(EVENTOS[c.clave][1]), c.valid)
        _VERDAD[clave] = (c.valid, t)
    e = escena(c.escena)
    if (tuple(c.T), c.shape) == (tuple(e.T), e.shape):
        llevar = lambda m: m  # noqa: E731
    else:
        llevar = lambda m: reglas.muestrear(m, e.T, c.T, c.shape)  # noqa: E731
    fuera = c.valid & llevar(fuera_de_ems(c.escena))
    return SimpleNamespace(t=t, valid=c.valid, fuera=fuera, quemado_ems=c.valid & llevar(quemado_ems(c.escena)),
                           gris=c.valid & ~t["domain"] & ~fuera)


def trazar(c, pasos, r):
    """Los pasos en orden, como cadena.ejecutar, con lo que quita y añade cada uno en las zonas de la evaluación (r, una
    referencia): área quemada en ha (total, FP fuera de EMS, TP del dominio, zona gris que EMS da como quemada) y fuego
    en px (total, fuera de EMS y en el dominio)."""
    x, out, ha = c, {}, r.t["px_m"] ** 2 / 1e4
    zq = {"total": c.valid, "fp_fuera": r.fuera, "tp": r.t["burned"], "gris_quemado_ems": r.gris & r.quemado_ems}
    zf = {"total": c.valid, "fuera": r.fuera, "dominio": r.t["domain"]}
    for p in pasos:
        antes = getattr(x, p["aplica"])
        x = _aplicar(x, p, np.asarray(p["f"](x), bool))
        quita, pone = antes & ~getattr(x, p["aplica"]), getattr(x, p["aplica"]) & ~antes
        if p["aplica"] == "quemado":
            out[p["nombre"]] = {f"quita_{z}_ha": round(float((quita & m).sum() * ha), 1) for z, m in zq.items()} | {
                "anade_total_ha": round(float(pone.sum() * ha), 1),
                "anade_tp_ha": round(float((pone & r.t["burned"]).sum() * ha), 1)}
        else:
            out[p["nombre"]] = {f"quita_{z}_px": int((quita & m).sum()) for z, m in zf.items()}
    return x, out


def diagnostico(c, r):
    """Lo que explica los fallos de un caso: hasta dónde llega el visible (el destello pide ρ ≥ 1), cuántos B12 = 255 hay,
    qué marcaría el filtro de superposiciones si la imagen trajera barra (compara el B04 de las dos capas con el render
    por defecto), la referencia de brillo de suelo_claro (la media de la escena) y el área de cada zona de evaluación."""
    tc, sw, v = c.extra.tc, c.extra.swir, c.valid
    vis = np.max([c.b[k] for k in ("B02", "B03", "B04")], axis=0)
    ha = r.t["px_m"] ** 2 / 1e4
    return {"rho_visible_max": round(float(vis[v].max()), 3), "px_especulares": int((v & (vis >= 1)).sum()),
            "b12_255_px": int((v & (sw[..., 0] == 255)).sum()),
            "b12_255_que_siembran_px": int((v & c.extra.b12_255).sum()),
            "barra_filas": int(exportacion.barra(tc, sw)),
            "superposicion_sin_barra_pct": round(100 * float((v & exportacion.superposicion(tc, sw, c.formato)).sum()
                                                             / v.sum()), 2),
            "incoherencia_b04_mediana": round(float(np.median(exportacion.incoherencia_b04(tc, sw)[0][v])), 4),
            "referencia_brillo": round(suelo.ref_brillo(suelo.brillo(c.b), v), 4),
            "zonas_ha": {"dominio": round(float(r.t["domain"].sum() * ha), 1),
                         "quemado_ems_del_evento": round(float(r.t["burned"].sum() * ha), 1),
                         "fuera_de_ems": round(float(r.fuera.sum() * ha), 1), "gris": round(float(r.gris.sum() * ha), 1)}}


def un_caso(d, c, info):
    """La cadena 1 sobre un caso leído: ingenuo, las dos filas, lo que hace cada paso y el diagnóstico. En el recorte,
    también con la escala que daría el lado largo."""
    clave = f"caso {c.clave} {d.name}"
    if clave not in _REFERENCIAS:
        _REFERENCIAS[clave] = referencia_caso(d, c)
    r = _REFERENCIAS[clave]
    assert np.array_equal(r.valid, c.valid), clave
    evalua, pasos = evaluador(c, clave), K.lista(K.CADENAS[1])
    xf, traza = trazar(c, pasos[:-1], r)
    xq, traza_cierre = trazar(xf, pasos[-1:], r)
    a = evalua(xf.quemado, xf.fuego)
    out = info | {"ingenuo": evalua(c.quemado, c.fuego), "filtros_de_fp": a,
                  "filtros_y_cierre": evalua(xq.quemado) | {"fuego": a["fuego"]}, "traza": traza | traza_cierre,
                  "diagnostico": diagnostico(c, r)}
    if d.name == "recorte-reescalado":
        px = ancho_zona_m() / max(c.shape) if HAY_EXPORTACIONES else 85_600.0 / max(c.shape)
        out["con_la_escala_del_lado_largo"] = filas(con_escala(c, px), K.CADENAS[1], evalua) | {
            "px_supuesto_m": round(px, 2), "en_el_terreno": efectivos(px, abs(c.T.a))}
    return out


OJO_26JUL = ("Los casos del 26 jul salen de 2026-07-26_S2A (11:20 UTC), no de la S2B (11:10 UTC) sobre la que EMS dibujó "
             "AOI02_DEL_M2 y AOI03_DEL_M2: la verdad es de otra adquisición, 10 min antes. El quemado apenas cambia; el "
             "fuego, sus llamas y sus frentes sí pueden moverse. Se comparan con su control (cb-por-defecto del 26 jul, "
             "también S2A), no con las cifras de la S2B de resultados_cadena.json. Además S2A cubre más zona que S2B "
             "(cobertura_26jul): lo que solo ve S2A queda fuera del dominio de EMS y cae en la zona gris.")


def cobertura():
    """La parte de la zona con dato (B12 > 0) en las dos escenas del 26 jul: S2A, la de los casos, y S2B, la de EMS. Lo
    que solo cubre S2A queda fuera del dominio de EMS y cae en la zona gris."""
    out = {}
    for nombre in ("sierra-oeste-2026/2026-07-26_S2A", EVENTOS["26jul"][0]):
        with rasterio.open(S2 / nombre / "bandas.tif") as s:
            v, ha = s.read(list(s.descriptions).index("B12") + 1) > 0, abs(s.transform.a) ** 2 / 1e4
        out[nombre] = {"con_dato_pct": round(100 * float(v.mean()), 1), "con_dato_ha": round(float(v.sum() * ha))}
    return out


def casos(res):
    """La cadena 1 sobre cada caso de CASOS de las dos fechas, con cada lectura que aplica (LECTURAS), frente al control
    de su fecha (cb-por-defecto, el render por defecto en PNG)."""
    out = res["casos"] = {
        "como": "Cada caso se lee con leer_caso (LECTURAS) y se mide con la verdad de EMS del evento llevada a su malla "
                "(r09_ref.ems_ground_truth con caso.json) y fuera_de_ems y quemado_ems de su escena. «traza» es lo que "
                "quita o añade cada paso de la cadena 1, en orden.",
        "lecturas": LECTURAS, "ojo_26jul": OJO_26JUL, "cobertura_26jul": cobertura(), "fechas": {}}
    for ev, carpeta in CARPETAS.items():
        control = None
        for nombre in CASOS:
            d = carpeta / nombre
            if not d.exists():
                continue
            c, info = leer_caso(d, ev, "por_defecto")
            lecturas = ["por_defecto"] + (["r01"] if info["render_detectado"]["swir"] != "hcv" else []) + (
                ["bandas_del_caso"] if nombre == "swir-b12-b11-b8a" else [])
            for lectura in lecturas:
                if lectura != "por_defecto":
                    c, info = leer_caso(d, ev, lectura)
                r = un_caso(d, c, info)
                control = control or r
                r["menos_control"] = {f: K.diferencia(r[f], control[f]) for f in ("ingenuo",) + FILAS}
                out["fechas"].setdefault(ev, {}).setdefault(nombre, {})[lectura] = r
                _linea(f"caso {ev} {nombre} {lectura}", r["filtros_y_cierre"])
                del c
            _REFERENCIAS.pop(f"caso {ev} {nombre}", None)
            _guardar(res)
        _VERDAD.clear()
        K._vaciar()
    # Los controles frente a las entradas de cadena.py. El del 24 jul en PNG es la entrada png: comun.escenario1 reproduce
    # el caso (comun.py: < 0,1 % de píxeles distintos). El 26 jul, la cadena es S2B y el caso, S2A.
    out["controles_menos_cadena"] = {
        f"{ev} {caso} − {ent}": {f: K.diferencia(out["fechas"][ev][caso]["por_defecto"][f],
                                                 CADENA["cadenas"]["1"]["resultados"][ev][ent][f]) for f in ("ingenuo",) + FILAS}
        for ev, caso, ent in (("24jul", "cb-por-defecto", "png"), ("24jul", "cb-por-defecto-jpg", "jpg90"),
                              ("26jul", "cb-por-defecto", "png"), ("26jul", "cb-por-defecto-jpg", "jpg90"))}
    _guardar(res)
    d = out["controles_menos_cadena"]["24jul cb-por-defecto − png"]
    assert all(abs(v["iou"]) < 0.002 for v in d.values()), d


# ---------------------------------------------------------------- 3. sensibilidad

def semilla(c, b8a=fuego.B8A_255, jpeg_m=None):
    """fuego.f_semilla_255 con otra ρ8A máxima; con jpeg_m, sin semilla con JPEG de píxel > jpeg_m (la de la cadena 2)."""
    if jpeg_m is not None and K.es_jpeg(c) and abs(c.T.a) > jpeg_m:
        return np.zeros(c.shape, bool)
    with _con(fuego, B8A_255=b8a):
        return fuego.f_semilla_255(c)


def destello(c, rho=1.0, holgura=fuego.HOLGURA_DESTELLO_M):
    """fuego.f_destello con otra ρ mínima en el visible (la de fuego.especular) y otra holgura en m."""
    especular = lambda b: np.max([b[k] for k in ("B02", "B03", "B04")], axis=0) >= rho  # noqa: E731
    with _con(fuego, especular=especular, HOLGURA_DESTELLO_M=holgura):
        return fuego.f_destello(c)


def b12_b11(c, cociente=1.4):
    """fuego.f_b12_b11 con otro cociente en fuego.emite."""
    with _con(fuego, emite=lambda b: b["B12"] >= cociente * b["B11"]):
        return fuego.f_b12_b11(c)


def persistencia(c, rho12=0.35):
    """fuego.f_persistencia con otro umbral: lo lleva escrito, así que su línea se repite aquí."""
    p = fuego.referencia(c)
    return c.fuego & ndi.binary_dilation((p.r["B12"] >= rho12) & p.valid)


def superposicion(c, salto=20, incoherencia=1.0, minimo_jpeg=5):
    """cadena.superposicion_quemado con otro salto de la barra, otra incoherencia del B04 (× UMBRAL_SUP) y otro componente
    mínimo con JPEG (exportacion_real.barra y UMBRAL_SUP, que exportacion_real lee al llamarse)."""
    u = {f: (a * incoherencia, b * incoherencia, minimo_jpeg if f == "jpg" else m)
         for f, (a, b, m) in exportacion.UMBRAL_SUP.items()}
    barra = exportacion.barra
    with _con(exportacion, UMBRAL_SUP=u, barra=lambda tc, sw, s=salto: barra(tc, sw, s)):
        return K.superposicion_quemado(c)


def agua(c, suma=oscuras.SUMA_MIN, paso="nbr_indefinido"):
    """nbr_indefinido o agua_worldcover_y_nbr_indefinido con otro SUMA_MIN (oscuras lo lee al llamarse)."""
    with _con(oscuras, SUMA_MIN=suma):
        return K.PASOS[paso]["f"](c)


def cercania(c, metros=reglas.LEJOS_M, ha=reglas.EVENTO_HA, rel=reglas.REL_CARBON):
    """contexto.cercania con otro radio y otra ancla (trozo mínimo y carbón)."""
    return reglas.lejos_de(c.quemado, reglas.ancla(c, ha, rel), reglas.px(c, metros))


def _suelo_claro(c, brillo=1.0, rojizo=suelo.AJUSTE["rojizo"], piso=suelo.CARBON_ROJO):
    """suelo.suelo_claro con la referencia de brillo × brillo, otro rojizo y otro suelo de la referencia."""
    with _con(suelo, AJUSTE=suelo.AJUSTE | {"rojizo": rojizo}, CARBON_ROJO=piso):
        return suelo.suelo_claro(c.b, c.valid, brillo * suelo.ref_brillo(suelo.brillo(c.b), c.valid))


SUELO = {"brillo": (1.0, "referencia de brillo (× la media de la escena)"),
         "rojizo": (suelo.AJUSTE["rojizo"], "rojizo: nd(B04, B02) mínimo"),
         "piso": (suelo.CARBON_ROJO, "suelo de la referencia de brillo (ρ)")}
SEMILLA = {"b8a": (fuego.B8A_255, "ρ8A máxima de un B12 = 255 para sembrar")}
SUMA = {"suma": (oscuras.SUMA_MIN, "B8A + B12 mínimo")}
# paso -> (f(c, **umbrales), {umbral: (nominal, qué es)}): cada umbral numérico de las cadenas finales. En su nominal,
# f es el paso (barrido lo comprueba). Las reglas de la mediana (la mitad de los píxeles) son estructurales y no entran.
PARAMETROS = {
    "semilla_255_b8a": (semilla, SEMILLA),
    "semilla_255_b8a_salvo_jpeg_grueso": (
        lambda c, b8a=fuego.B8A_255, jpeg_m=K.JPEG_GRUESO_M: semilla(c, b8a, jpeg_m),
        SEMILLA | {"jpeg_m": (K.JPEG_GRUESO_M, "píxel desde el que un JPEG va sin semilla (m)")}),
    "destello": (destello, {"rho": (1.0, "ρ mínima en B02, B03 o B04"),
                            "holgura": (fuego.HOLGURA_DESTELLO_M, "holgura (m)")}),
    "b12_b11": (b12_b11, {"cociente": (1.4, "ρ12 / ρ11 mínimo en algún píxel del componente")}),
    "persistencia_swir": (persistencia, {"rho12": (0.35, "ρ12 mínima en la previa")}),
    "superposicion_rellenar": (superposicion, {"salto": (20, "salto de la barra (niveles)"),
                                               "incoherencia": (1.0, "incoherencia del B04 (× 0,02 en PNG; × 0,06 y 0,5 "
                                                                     "en JPEG)"),
                                               "minimo_jpeg": (5, "componente mínimo con JPEG (px)")}),
    "nbr_indefinido": (agua, SUMA),
    "agua_worldcover_y_nbr_indefinido": (lambda c, suma=oscuras.SUMA_MIN: agua(c, suma, "agua_worldcover_y_nbr_indefinido"),
                                         SUMA),
    "cercania_evento": (cercania, {"metros": (reglas.LEJOS_M, "radio (m)"),
                                   "ha": (reglas.EVENTO_HA, "trozo mínimo del ancla (ha)"),
                                   "rel": (reglas.REL_CARBON, "carbón del ancla (× la mediana del BAI del mayor)")}),
    "suelo_claro_sin_fuego": (lambda c, **u: _suelo_claro(c, **u) & ~c.fuego, SUELO),
    "dnbr_bajo": (lambda c, dnbr=0.1: suelo.dnbr(c.b, suelo._p(c)) < dnbr,
                  {"dnbr": (0.1, "dNBR mínimo, sin suelo claro ni protección de fuego")}),
    "dnbr_o_suelo_claro_sin_fuego": (
        lambda c, dnbr=0.1, **u: ((suelo.dnbr(c.b, suelo._p(c)) < dnbr) | _suelo_claro(c, **u)) & ~c.fuego,
        {"dnbr": (0.1, "dNBR mínimo")} | SUELO),
    "suelo_claro_o_swir1_sin_fuego": (
        lambda c, b11=suelo.AJUSTE["swir1_alto"], **u: (_suelo_claro(c, **u) | (c.b["B11"] > b11)) & ~c.fuego,
        {"b11": (suelo.AJUSTE["swir1_alto"], "B11 máximo")} | SUELO),
    "roteta_sin_focos_sin_fuego": (lambda c, **f: suelo.roteta(c.b, suelo._p(c), c.valid, f) & ~c.fuego,
                                   {k: (1.0, f"{k} (× su umbral de Roteta et al. 2019)")
                                    for k in ("mirbi", "dmirbi", "nbr2", "dnbr2", "nir", "dnir")}),
    "componente_sin_carbon": (lambda c, rel=0.3: cicatriz.sin_carbon(c.quemado, c.fuego, c.b, rel),
                              {"rel": (0.3, "carbón (× la mediana del BAI del frente)")}),
    "cierre_40m": (lambda c, metros=K.CIERRE_M: K.cierre_m(c, metros), {"metros": (K.CIERRE_M, "radio (m)")}),
}

# Los umbrales de suelo quedan aparte como alternativas; el barrido principal solo mide las cadenas recomendadas.
PARAMETROS_ALTERNATIVAS = {n: PARAMETROS.pop(n) for n in (
    "suelo_claro_sin_fuego", "dnbr_o_suelo_claro_sin_fuego", "suelo_claro_o_swir1_sin_fuego", "dnbr_bajo")}


def barrido(c, pasos, evalua, parametros=PARAMETROS):
    """La cadena (pasos, con el cierre al final) con cada umbral de parametros a ×0,8 y ×1,2, uno cada vez, en sus dos
    filas. Lo anterior al paso que cambia no cambia, así que se calcula una vez; si el paso da la misma máscara, el
    resultado es el de la cadena y no se vuelve a medir."""
    estados, mascaras, x = [], [], c
    for p in pasos:
        m = K.mascara_paso(x, p)
        if p["nombre"] in parametros:  # la versión con parámetros, en su nominal, es el paso
            assert np.array_equal(K.mascara_paso(x, p, parametros[p["nombre"]][0]), m), p["nombre"]
        estados.append(x)
        mascaras.append(m)
        x = _aplicar(x, p, m)
    base = _filas(estados[-1], x, evalua)
    fuego_cadena = (estados[-1].fuego, base["filtros_de_fp"]["fuego"])
    out = {"cadena": base, "umbrales": {}}
    for i, p in enumerate(pasos):
        f, umbrales = parametros.get(p["nombre"], (None, {}))
        for u, (nominal, que) in umbrales.items():
            r = out["umbrales"].setdefault(p["nombre"], {})[u] = {"que": que, "nominal": nominal}
            for fac in FACTORES:
                v = round(nominal * fac, 6)
                m = K.mascara_paso(estados[i], p, f, **{u: v})
                if np.array_equal(m, mascaras[i]):
                    r[_fac(fac)] = {"valor": v, "igual_que_la_cadena": True}
                    continue
                y = _aplicar(estados[i], p, m)
                xf = _seguir(y, pasos[i + 1:-1]) if i < len(pasos) - 1 else estados[-1]
                xq = _seguir(xf, pasos[-1:]) if i < len(pasos) - 1 else y
                fl = _filas(xf, xq, evalua, fuego_cadena)
                r[_fac(fac)] = {"valor": v, "igual_que_la_cadena": False} | fl | {
                    "menos_cadena": {k: K.diferencia(fl[k], base[k]) for k in FILAS}}
    return out


# Lo que ya midieron las familias, con el filtro solo sobre el ingenuo: (paso, umbral de PARAMETROS, archivo, bloque de
# las variantes, claves ×0,8 y ×1,2, bloques del nominal, filtro medido)
FAMILIAS = [
    ("nbr_indefinido", "suma", "oscuras", "sensibilidad", ("nbr_indefinido_0.08", "nbr_indefinido_0.12"),
     ("medidas", "medidas_60m"), "nbr_indefinido"),
    ("agua_worldcover_y_nbr_indefinido", "suma", "oscuras", "sensibilidad", ("nbr_indefinido_0.08", "nbr_indefinido_0.12"),
     ("medidas", "medidas_60m"), "nbr_indefinido"),
    ("cercania_evento", "metros", "contexto", "filtros", ("cercania_evento_4km", "cercania_evento_6km"), ("filtros",),
     "cercania_evento"),
    ("cercania_evento", "ha", "contexto", "filtros", ("cercania_evento_ancla_24ha", "cercania_evento_ancla_36ha"),
     ("filtros",), "cercania_evento"),
    ("cercania_evento", "rel", "contexto", "filtros", ("cercania_evento_carbon_0,24", "cercania_evento_carbon_0,36"),
     ("filtros",), "cercania_evento"),
    *((paso, "brillo", "suelo", "sensibilidad_20pct", ("suelo_claro·brillo×0.8", "suelo_claro·brillo×1.2"), ("filtros",),
       "suelo_claro") for paso in ("suelo_claro_sin_fuego", "dnbr_o_suelo_claro_sin_fuego",
                                   "suelo_claro_o_swir1_sin_fuego")),
    *((paso, "rojizo", "suelo", "sensibilidad_20pct", ("suelo_claro·rojizo×0.8", "suelo_claro·rojizo×1.2"), ("filtros",),
       "suelo_claro") for paso in ("suelo_claro_sin_fuego", "dnbr_o_suelo_claro_sin_fuego",
                                   "suelo_claro_o_swir1_sin_fuego")),
    ("dnbr_o_suelo_claro_sin_fuego", "dnbr", "suelo", "sensibilidad_20pct",
     ("dnbr_o_suelo_claro·dnbr×0.8", "dnbr_o_suelo_claro·dnbr×1.2"), ("filtros",), "dnbr_o_suelo_claro"),
    ("dnbr_bajo", "dnbr", "suelo", "sensibilidad_20pct",
     ("dnbr_bajo×0.8", "dnbr_bajo×1.2"), ("filtros",), "dnbr_bajo"),
    ("suelo_claro_o_swir1_sin_fuego", "b11", "suelo", "sensibilidad_20pct",
     ("suelo_claro_o_swir1·swir1×0.8", "suelo_claro_o_swir1·swir1×1.2"), ("filtros",), "suelo_claro_o_swir1"),
    *(("roteta_sin_focos_sin_fuego", k, "suelo", "sensibilidad_20pct", (f"roteta_sin_focos·{k}×0.8",
                                                                         f"roteta_sin_focos·{k}×1.2"),
       ("filtros",), "roteta_sin_focos") for k in ("mirbi", "dmirbi", "nbr2", "dnbr2", "nir", "dnir")),
    ("componente_sin_carbon", "rel", "cicatriz", "sensibilidad", ("componente_sin_carbon_0,24", "componente_sin_carbon_0,36"),
     ("filtros",), "componente_sin_carbon"),
]


def familias_solo():
    """FAMILIAS leídas de los resultados_*.json: IoU, CE, OE y FP fuera del filtro solo con su umbral nominal y a ×0,8 y
    ×1,2, y lo que cambian frente al nominal. Se midieron con comun.medir (el filtro solo sobre el ingenuo)."""
    leidos, out = {}, {}
    m = lambda x: {k: x["quemado"][k] for k in ("iou", "ce", "oe", "fp_fuera_ha")}  # noqa: E731
    for paso, u, archivo, bloque, claves, bloques_nominal, nominal in FAMILIAS:
        d = leidos.setdefault(archivo, json.loads((AQUI / f"resultados_{archivo}.json").read_text()))
        fila = out.setdefault(paso, {})[u] = {"archivo": f"resultados_{archivo}.json", "filtro_medido": nominal,
                                              "claves": list(claves), "resultados": {}}
        for ev, por in d[bloque].items():
            for ent, r in por.items():
                if claves[0] not in r:
                    continue
                nom = next(d[b][ev][ent][nominal] for b in bloques_nominal
                           if nominal in d.get(b, {}).get(ev, {}).get(ent, {}))
                x = {"nominal": m(nom)} | {_fac(f): m(r[k]) for f, k in zip(FACTORES, claves, strict=True)}
                for f in FACTORES:
                    x[f"{_fac(f)}_menos_nominal"] = {k: round(x[_fac(f)][k] - x["nominal"][k], 4) for k in x["nominal"]}
                fila["resultados"].setdefault(ev, {})[ent] = x
    return out


REGLA = ("«frágil» si en alguna entrada y alguna de las dos filas la IoU cambia 0,03 o más (R09), la OE sube más de 1 punto "
         "(el criterio de la cadena) o se pierde una llama; si no, «más FP» si el FP fuera o el falso fuego fuera suben "
         "más del 50 % y más de 10 ha o 10 px sobre los de la cadena; si no, «robusto». Mejorar no cuenta.")
GRAVES = ("IoU", "OE", "llamas")


def _rompe(d, base):
    """Las condiciones de REGLA que cumple el cambio d frente a la fila base de la cadena."""
    q, f = base["quemado"], base["fuego"]
    return [n for n, si in (("IoU", abs(d["iou"]) >= 0.03), ("OE", 100 * d["oe"] > 1), ("llamas", d["llamas"] < 0),
                            ("FP fuera", d["fp_fuera_ha"] > max(10, 0.5 * q["fp_fuera_ha"])),
                            ("falso fuego", d["fuego_fp_fuera_px"] > max(10, 0.5 * f["fp_fuera_px"]))) if si]


DELTAS = {"iou": ("iou", 1, 4), "oe_puntos": ("oe", 100, 2), "ce_puntos": ("ce", 100, 2), "area_puntos": ("area_err_pct", 1, 1),
          "fp_fuera_ha": ("fp_fuera_ha", 1, 1), "gris_en_quemado_ems_ha": ("gris_en_quemado_ems_ha", 1, 1),
          "llamas": ("llamas", 1, 0), "frente_40m": ("frente_40m", 1, 3),
          "falso_fuego_fuera_px": ("fuego_fp_fuera_px", 1, 0)}


def tabla_sensibilidad(s, familias):
    """Una fila por cadena, paso y umbral: en cada factor y fila, el rango de lo que cambia frente a la cadena sobre todas
    sus entradas (las que no cambian cuentan 0), cuántas no cambian, el veredicto de REGLA y lo de la familia."""
    tabla = []
    for esc, por in sorted(s["cadenas"].items()):
        orden = [n for n in K.CADENAS[int(esc)]["fuego"] + K.CADENAS[int(esc)]["quemado"]]
        for paso in orden:
            for u, (nominal, que) in PARAMETROS[paso][1].items():
                fila = {"escenario": int(esc), "paso": paso, "umbral": u, "que": que, "nominal": nominal}
                rompe = []
                for fac in FACTORES:
                    k = _fac(fac)
                    x = fila[k] = {"valor": round(nominal * fac, 6), "entradas_sin_cambio": [], "entradas_con_cambio": []}
                    ds = {fl: [] for fl in FILAS}
                    for ctx, b in por.items():
                        v = b["umbrales"][paso][u][k]
                        x["entradas_sin_cambio" if v["igual_que_la_cadena"] else "entradas_con_cambio"].append(ctx)
                        for fl in FILAS:
                            d = None if v["igual_que_la_cadena"] else v["menos_cadena"][fl]
                            ds[fl].append(d)
                            if d is not None:
                                rompe += [f"{n}: {ctx}, {k}, {fl}" for n in _rompe(d, b["cadena"][fl])]
                    for fl in FILAS:
                        x[fl] = {n: K._rango([0 if d is None else e * d[clave] for d in ds[fl]], nd)
                                 for n, (clave, e, nd) in DELTAS.items()}
                graves = [x for x in rompe if x.split(":")[0] in GRAVES]
                fila["veredicto"] = "frágil" if graves else "más FP" if rompe else "robusto"
                fila["por_que"] = graves + [x for x in rompe if x not in graves]
                if u in familias.get(paso, {}):
                    fam = familias[paso][u]
                    fila["familia_solo"] = {"archivo": fam["archivo"], "filtro_medido": fam["filtro_medido"]} | {
                        _fac(f): {n: K._rango([e * r[f"{_fac(f)}_menos_nominal"][n] for por_e in fam["resultados"].values()
                                               for r in por_e.values()], nd)
                                  for n, e, nd in (("iou", 1, 4), ("oe", 100, 2), ("ce", 100, 2), ("fp_fuera_ha", 1, 1))}
                        for f in FACTORES}
                else:
                    fila["familia_solo"] = "no está en los resultados_*.json de las familias"
                tabla.append(fila)
    return tabla


def sensibilidad(res):
    """barrido de cada cadena en cada evento y entrada y, para las cadenas 1 y 2, en las exportaciones reales."""
    out = res["sensibilidad"] = {
        "como": "Cada umbral de PARAMETROS a ×0,8 y ×1,2, uno cada vez, dentro de su cadena (barrido): las dos filas y lo "
                "que cambian frente a la cadena. «igual_que_la_cadena»: el paso devuelve la misma máscara (p. ej. un "
                "radio que redondea al mismo número de px), así que todo da lo mismo. Contextos: los dos eventos con las "
                "entradas de cada cadena y, en las cadenas 1 y 2, las tres exportaciones reales del 24 jul.",
        "regla": REGLA, "cadenas": {}}
    for ev in EVENTOS:
        for entrada in K.TODAS:
            escs = [e for e, cad in K.CADENAS.items() if entrada in cad["entradas"]]
            c = contexto(ev, entrada)
            for esc in escs:
                pasos = K.lista(K.CADENAS[esc])
                K._precargar(c, pasos)
                b = barrido(c, pasos, evaluador(c))
                for fila in FILAS:
                    _igual(b["cadena"][fila], CADENA["cadenas"][str(esc)]["resultados"][ev][entrada][fila])
                out["cadenas"].setdefault(str(esc), {})[f"{ev} {entrada}"] = b
                print(f"sensibilidad escenario {esc} {ev} {entrada} hecha", flush=True)
            contexto.cache_clear()
            _guardar(res)
        K._vaciar()
    for par in exportacion.PARES if HAY_EXPORTACIONES else ():
        c = exportacion.contexto_exportacion(par)
        for esc in (1, 2):
            pasos = K.lista(K.CADENAS[esc])
            K._precargar(c, pasos)
            b = barrido(c, pasos, evaluador(c, c.descarga))
            _igual(b["cadena"]["filtros_y_cierre"], CADENA["exportacion_real"][f"escenario_{esc}"][par])
            out["cadenas"][str(esc)][f"exportación {par}"] = b
            print(f"sensibilidad escenario {esc} {par} hecha", flush=True)
        _guardar(res)
    out["familias"] = familias_solo()  # la tabla sale en resumenes()
    out["alternativas_suelo_familia"] = {n: out["familias"][n] for n in PARAMETROS_ALTERNATIVAS}


# ---------------------------------------------------------------- 4. tiempo del escenario 2

BIBLIOTECA = (PREVIA, "sierra-oeste-2026/2026-08-08_S2B", "tres-cantos-2025/2025-08-10_S2A")  # R07 §8


def px_suelo(crs, T, shape):
    """Lado en el terreno (UTM 30N) del píxel cuadrado de la misma área que el del centro de la malla, en m."""
    a = Transformer.from_crs(crs, exportacion.UTM, always_xy=True)
    h, w = shape
    (x0, y0), (x1, y1), (x2, y2) = (a.transform(*(T * p)) for p in ((w / 2, h / 2), (w / 2 + 1, h / 2),
                                                                     (w / 2, h / 2 + 1)))
    return math.sqrt(abs((x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)))


def registro_r07(consultas):
    """El registro de R07 (registro.py, la receta de georreferenciacion.md §8) de la SWIR del reto contra cada escena de
    BIBLIOTECA: el píxel en el terreno que da frente al real, el error de sus esquinas y lo que tarda (mediana de 3: gris
    y grueso; afinado y CRS si el grueso se acepta). Los rasgos de cada referencia se calculan una vez y aparte (R07:
    antes del Día 1). consultas: {nombre: (SWIR uint8, Malla real)}."""
    sys.path.insert(0, str(AQUI.parent / "r7-registro"))
    import registro
    sift, refs, out = registro.sift(), {}, {"rasgos_de_referencia_s": {}, "consultas": {}}
    for nombre in BIBLIOTECA:
        e = escena.__wrapped__(nombre)
        g = registro.gris(render.a_8bit(render.lineal(np.stack([e.r[b] for b in ("B12", "B8A", "B04")], -1))))
        t0 = time.perf_counter()
        refs[nombre] = (g, sift.extraer(g, referencia=True), e.T, e.crs.to_string())
        out["rasgos_de_referencia_s"][nombre] = round(time.perf_counter() - t0, 2)
        del e
    for n, (sw, malla) in consultas.items():
        real = px_suelo(malla.crs, malla.T, malla.shape)
        x = out["consultas"][n] = {"px_real_m": round(real, 3), "forma": list(malla.shape), "por_referencia": {}}
        for nombre, (g, rasgos, T, crs) in refs.items():
            tiempos = []
            for _ in range(3):
                t0 = time.perf_counter()
                q = registro.gris(sw.astype(np.float32))
                grueso = registro.registrar(sift, q, g, rasgos, lado_ref=10_000)
                t1 = time.perf_counter()
                geo = None
                if grueso.aceptado:
                    fino = registro.registrar_fino(sift, q, g, grueso)
                    geo = registro.georreferenciar(fino, T, crs)
                tiempos.append((t1 - t0, time.perf_counter() - t1))
            r = x["por_referencia"][nombre] = {
                "aceptado": bool(grueso.aceptado), "inliers_grueso": int(grueso.inliers),
                "gris_y_grueso_s": round(float(np.median([t[0] for t in tiempos])), 2),
                "afinado_y_crs_s": round(float(np.median([t[1] for t in tiempos])), 2)}
            if geo is not None:
                crs_e, T_e, residuo = geo
                h, w = malla.shape
                a, b = (Transformer.from_crs(cr, exportacion.UTM, always_xy=True) for cr in (crs_e, malla.crs))
                esquinas = [float(np.hypot(*np.subtract(a.transform(*(T_e * p)), b.transform(*(malla.T * p)))))
                            for p in ((0, 0), (w, 0), (0, h), (w, h))]
                est = px_suelo(crs_e, T_e, malla.shape)
                r |= {"inliers_afinado": int(fino.inliers), "crs": crs_e, "residuo_m": round(residuo, 1),
                      "px_estimado_m": round(est, 3), "error_escala_pct": round(100 * (est / real - 1), 3),
                      "error_esquinas_m": [round(v, 1) for v in esquinas]}
            print("R07", n, nombre, json.dumps(r, ensure_ascii=False), flush=True)
    return out


def _total(cron, carga, r07, leer_png, previa_a_su_malla):
    """El escenario 2 de punta a punta en una entrada: leer los dos PNG, R07 (contra la previa, o contra toda la
    BIBLIOTECA: el grueso con cada escena y el afinado con las aceptadas), invertir R01, detectores, filtros de la
    cadena 2, leer la previa y WorldCover y llevar la previa a la malla de la imagen."""
    pr = r07["por_referencia"]
    una = pr[PREVIA]["gris_y_grueso_s"] + pr[PREVIA]["afinado_y_crs_s"]
    todas = sum(v["gris_y_grueso_s"] + (v["afinado_y_crs_s"] if v["aceptado"] else 0) for v in pr.values())
    analisis = cron["inversion_r01_s"] + cron["detector_s"] + cron["filtros_s"]
    lectura_previa = carga["leer_previa_s"] + carga["leer_aux_s"]
    fijo = leer_png + analisis + previa_a_su_malla
    totales = {"total_en_frio_una_escena_s": round(fijo + lectura_previa + una, 2),
               "total_en_frio_biblioteca_s": round(fijo + lectura_previa + todas, 2),
               "total_con_previa_ya_leida_una_escena_s": round(fijo + una, 2),
               "total_con_previa_ya_leida_biblioteca_s": round(fijo + todas, 2)}
    return {"leer_png_s": leer_png, "invertir_detectar_y_filtrar_s": round(analisis, 2),
            "previa_a_su_malla_s": previa_a_su_malla, "leer_previa_y_worldcover_s": round(lectura_previa, 2),
            "r07_una_escena_s": round(una, 2), "r07_biblioteca_s": round(todas, 2)} | totales | {
        "cabe_en_10_s": {k: v <= 10 for k, v in totales.items()}}


def tiempo(res):
    """El tiempo del escenario 2: la cadena 2 cronometrada como en cadena.py (mediana de 3, 24 jul), la lectura en frío
    (cadena.carga_s) y el registro de R07, en esta máquina."""
    out = res["tiempo_escenario_2"] = {
        "como": "cadena.cronometrar (mediana de 3) y cadena.carga_s, más registro_r07. Máquina compartida, no un "
                "portátil.", "maquina": {"nucleos": os.cpu_count(), "carga_media_1min_al_empezar": os.getloadavg()[0]}}
    out["carga_s"] = K.carga_s()
    cron, consultas = {}, {}
    out["cadena_2"] = cron
    for entrada in ("png", "png60"):
        c = contexto("24jul", entrada)
        cron[entrada] = K.cronometrar(c, K.lista(K.CADENAS[2]))
        consultas[f"24 jul {entrada}"] = (c.extra.swir, comun.Malla(c.T, c.crs, c.shape))
        contexto.cache_clear()
    K._vaciar()
    if HAY_EXPORTACIONES:
        t0 = time.perf_counter()
        exportacion.leer("basica", "png")
        leer = round(time.perf_counter() - t0, 2)
        c = exportacion.contexto_exportacion("basica_png")
        cron["basica_png"] = K.cronometrar(c, K.lista(K.CADENAS[2])) | {"leer_png_s": leer}
        t0 = time.perf_counter()  # la previa y WorldCover en la malla de la básica, por vecino (los envoltorios de cadena)
        i, j, en = exportacion.indices(exportacion.malla_escena(), exportacion.malla_utm("basica"))
        _ = {b: np.where(en, v[i, j], 0) for b, v in previa("24jul").r.items()}, np.where(
            en, comun.aux("sierra-oeste-2026").worldcover[i, j], 0)
        cron["basica_png"]["previa_a_su_malla_s"] = round(time.perf_counter() - t0, 2)
        consultas["básica real (PNG)"] = (exportacion.leer("basica", "png")[1], exportacion.malla_nativa("basica"))
        consultas["analítica real (PNG)"] = (exportacion.leer("analitica", "png")[1], exportacion.malla_nativa("analitica"))
        K._vaciar()
    out["r07"] = registro_r07(consultas)
    out["maquina"]["carga_media_1min_al_acabar"] = os.getloadavg()[0]
    out["total"] = {"24 jul png (20 m)": _total(cron["png"], out["carga_s"], out["r07"]["consultas"]["24 jul png"],
                                                out["carga_s"]["leer_png_s"], out["carga_s"]["alinear_previa_s"])}
    if HAY_EXPORTACIONES:
        x = cron["basica_png"]
        out["total"]["básica real (PNG, ~58 m)"] = _total(x, out["carga_s"], out["r07"]["consultas"]["básica real (PNG)"],
                                                         x["leer_png_s"], x["previa_a_su_malla_s"])


# ---------------------------------------------------------------- resúmenes (sus cifras salen de res)

def _rangos(ds):
    """Rangos de una lista de diferencias de cadena.diferencia, con la OE, la CE y el área en puntos."""
    return {n: K._rango([e * d[clave] for d in ds], nd) for n, (clave, e, nd) in DELTAS.items()}


def resumen_escala(e):
    grupos = {"60 m supuestos sobre 20 m (png, jpg90)": [("mal_supuesta", ev, ent) for ev in EVENTOS for ent in ("png", "jpg90")],
              "20 m supuestos sobre 60 m (png60, jpg60)": [("mal_supuesta", ev, ent) for ev in EVENTOS
                                                            for ent in ("png60", "jpg60")],
              "píxel del lado largo (ver lado_largo)": [("lado_largo", ev, ent) for ev in EVENTOS
                                                        for ent in K.CADENAS[1]["entradas"]]}
    out = {"menos_correcta": {g: {fl: _rangos([e["cadena_1"][ev][ent][f"{n}_menos_correcta"][fl] for n, ev, ent in xs])
                                  for fl in FILAS} for g, xs in grupos.items()}}
    if e.get("exportacion_real"):
        out["menos_correcta"]["20 m supuestos sobre las exportaciones reales"] = {
            fl: _rangos([r["20m_supuestos_menos_correcta"][fl] for r in e["exportacion_real"].values()]) for fl in FILAS}
    out["tabla"] = [{"evento": ev, "entrada": ent} | {n: {"px_supuesto_m": r[n]["px_supuesto_m"],
                                                           "en_el_terreno": r[n]["en_el_terreno"]}
                                                       | {fl: K._fila(r[n][fl]) for fl in FILAS}
                                                       for n in ("correcta", "mal_supuesta", "lado_largo")}
                    for ev, por in e["cadena_1"].items() for ent, r in por.items()]
    # del código (LEE_ESCALA); al lado, lo que cambia cada paso solo con la escala ×3 en el 24 jul (lee_escala)
    cambia = lambda x: {k: v for k, v in x.items() if k.startswith("px_")}  # noqa: E731
    out["necesitan_escala"] = {n: {"lee": x["lee"]} | cambia(x) for n, x in sorted(e["lee_escala"].items())
                               if x["lee"].startswith(("c.T", "c.k:"))}
    out["no_la_necesitan"] = {n: {"lee": x["lee"]} | cambia(x) for n, x in sorted(e["lee_escala"].items())
                              if n not in out["necesitan_escala"]}
    return out


def _fallos(r, k):
    """Los pasos que fallan en un caso r frente a su control k, con las cifras de su traza y su diagnóstico."""
    d, dk, tr, tk, rd = r["diagnostico"], k["diagnostico"], r["traza"], k["traza"], r["render_detectado"]
    out = []
    if (rd["true_color"], rd["swir"]) != ("cb_optimizado", "hcv"):
        out.append(f"render: detectar_render da True Color {rd['true_color']} y SWIR {rd['swir']} (el caso: "
                   f"{r['render_del_caso']['true_color']}; {r['render_del_caso']['swir']})")
    if d["rho_visible_max"] < 1:
        out.append(f"destello: el visible llega a ρ = {K._n(d['rho_visible_max'], 3)} y el paso pide ρ ≥ 1, así que no "
                   f"puede saltar: quita {tr['destello']['quita_total_px']} px de fuego (el control, "
                   f"{tk['destello']['quita_total_px']})")
    if rd["swir"] != "hcv":
        out.append(f"semilla de 255: con el SWIR {rd['swir']}, B12 = 255 es ρ ≥ {K._n(r['rho_de_b12_254,5'], 2)} y no "
                   f"≥ 0,79: {K._n(d['b12_255_px'], 0)} px en 255 ({K._n(dk['b12_255_px'], 0)} en el control), de "
                   f"ellos {K._n(d['b12_255_que_siembran_px'], 0)} siembran; falso fuego fuera tras la cadena "
                   f"{K._n(r['filtros_de_fp']['fuego']['fp_fuera_px'], 0)} px (control "
                   f"{K._n(k['filtros_de_fp']['fuego']['fp_fuera_px'], 0)}), "
                   f"llamas {r['filtros_de_fp']['fuego']['llamas_40m']} (control {k['filtros_de_fp']['fuego']['llamas_40m']})")
    if d["superposicion_sin_barra_pct"] > 1:
        out.append(f"superposiciones: el filtro compara el B04 de las dos capas con el render por defecto; aquí marcaría el "
                   f"{K._n(d['superposicion_sin_barra_pct'], 1)} % de la imagen si trajera barra (control "
                   f"{K._n(dk['superposicion_sin_barra_pct'], 1)} %; mediana de la incoherencia "
                   f"{K._n(d['incoherencia_b04_mediana'], 3)} frente a {K._n(dk['incoherencia_b04_mediana'], 3)})")
    if "suelo_claro_sin_fuego" in tr and (abs(d["referencia_brillo"] / dk["referencia_brillo"] - 1) > 0.05 or
            abs(tr["suelo_claro_sin_fuego"]["quita_tp_ha"] - tk["suelo_claro_sin_fuego"]["quita_tp_ha"]) > 20):
        out.append(f"suelo_claro: referencia de brillo {K._n(d['referencia_brillo'], 4)} (control "
                   f"{K._n(dk['referencia_brillo'], 4)}); quita {K._n(tr['suelo_claro_sin_fuego']['quita_tp_ha'])} ha de "
                   f"TP y {K._n(tr['suelo_claro_sin_fuego']['quita_fp_fuera_ha'])} de FP fuera (control "
                   f"{K._n(tk['suelo_claro_sin_fuego']['quita_tp_ha'])} y "
                   f"{K._n(tk['suelo_claro_sin_fuego']['quita_fp_fuera_ha'])})")
    if d["zonas_ha"]["fuera_de_ems"] < 0.9 * dk["zonas_ha"]["fuera_de_ems"]:
        out.append(f"encuadre: fuera de EMS mide {K._n(d['zonas_ha']['fuera_de_ems'], 0)} ha (control "
                   f"{K._n(dk['zonas_ha']['fuera_de_ems'], 0)}): el FP fuera baja por construcción; la cercanía quita "
                   f"{K._n(tr['cercania_evento']['quita_fp_fuera_ha'])} ha de FP (control "
                   f"{K._n(tk['cercania_evento']['quita_fp_fuera_ha'])})")
    return out


def resumen_casos(cs):
    tabla = []
    for ev, por in cs["fechas"].items():
        control = por["cb-por-defecto"]["por_defecto"]
        for nombre, lecturas in por.items():
            for lectura, r in lecturas.items():
                tabla.append({"evento": ev, "caso": nombre, "lectura": lectura}
                             | {f: K._fila(r[f]) for f in ("ingenuo",) + FILAS}
                             | {"fallos": _fallos(r, control) if nombre != "cb-por-defecto" else []})
    return {"tabla": tabla}


def resumen_sensibilidad(s):
    t = s["tabla"]
    nombre = lambda x: f"escenario {x['escenario']}, {x['paso']}, {x['umbral']}"  # noqa: E731
    porque = lambda x: f"{nombre(x)} ({x['que']}): " + "; ".join(x["por_que"][:6]) + (  # noqa: E731
        f" y {len(x['por_que']) - 6} más" if len(x["por_que"]) > 6 else "")
    return {"frágiles": [porque(x) for x in t if x["veredicto"] == "frágil"],
            "más_fp": [porque(x) for x in t if x["veredicto"] == "más FP"],
            "robustos": [nombre(x) for x in t if x["veredicto"] == "robusto"],
            "sin_cambio_en_ninguna_entrada": [nombre(x) for x in t
                                              if not any(x[_fac(f)]["entradas_con_cambio"] for f in FACTORES)]}


MENTORES = ("No se puede medir aquí. Si los mentores dan la caja de la imagen o sus m/px, la escala es exacta. Si solo dicen "
            "que es la descarga por defecto de Copernicus Browser, el lado largo la da si la zona es la misma que la de "
            "R12 (ver lado_largo): según R12, la analítica MEDIUM mide 1250 px de lado largo en cuanto la zona pasa de "
            "~19 km, y la básica sale con la ventana del navegador a la resolución del zoom del mapa.")


def resumenes(res):
    if "escala" in res:
        res["escala"]["resumen"] = resumen_escala(res["escala"]) | {"mentores": MENTORES}
        if "tiempo_escenario_2" in res:  # la escala que da R07 (escenario 2), contra la previa
            res["escala"]["resumen"]["r07"] = {
                n: {"px_real_m": x["px_real_m"]} | {k: x["por_referencia"][PREVIA].get(k) for k in
                                                    ("aceptado", "crs", "px_estimado_m", "error_escala_pct",
                                                     "error_esquinas_m")}
                for n, x in res["tiempo_escenario_2"]["r07"]["consultas"].items()}
    if "casos" in res:
        res["casos"]["resumen"] = resumen_casos(res["casos"])
    if "sensibilidad" in res:
        s = res["sensibilidad"]
        s["tabla"] = tabla_sensibilidad(s, s["familias"])
        s["resumen"] = resumen_sensibilidad(s)


# ---------------------------------------------------------------- autocomprobación

def _evalua_prueba(q, f=None):
    """Una métrica de juguete con las claves de cadena.diferencia: cuenta píxeles."""
    n = int(q.sum())
    out = {"quemado": dict.fromkeys(("iou", "oe", "ce", "iou_sin_borde", "area_err_pct", "fp_fuera_ha", "gris_ha",
                                     "gris_en_quemado_ems_ha", "fp_fuera_componentes"), n), "quemado_ems_ha": n}
    return out | ({"fuego": {"llamas_40m": f"{int(f.sum())}/9", "frente_40m": 0.0, "fp_fuera_px": int(f.sum()),
                             "fp_fuera_componentes": 0}} if f is not None else {})


def _autocomprobacion():
    # lo que hace la cadena 1 en el terreno con el píxel mal supuesto (del código)
    assert efectivos(20, 20) == {"cercania_km": 5.0, "ancla_trozo_min_ha": 30.0, "cierre_px": 2, "cierre_m": 40.0,
                                 "destello_px": 2, "destello_m": 40.0}
    assert efectivos(60, 20) == {"cercania_km": 1.67, "ancla_trozo_min_ha": 3.3, "cierre_px": 1, "cierre_m": 20.0,
                                 "destello_px": 1, "destello_m": 20.0}
    assert efectivos(20, 60) == {"cercania_km": 15.0, "ancla_trozo_min_ha": 270.0, "cierre_px": 2, "cierre_m": 120.0,
                                 "destello_px": 2, "destello_m": 120.0}
    c0 = SimpleNamespace(T=Affine(20, 0, 0, 0, -20, 0), k=1)
    c1 = con_escala(c0, 60)
    assert (c1.T.a, c1.T.e, c1.k, c0.T.a, c0.k) == (60, -60, 3, 20, 1)
    assert con_escala(SimpleNamespace(T=Affine(60, 0, 0, 0, -60, 0), k=3), 20).k == 1
    # _seguir y trazar dan lo mismo que cadena.ejecutar (quitar y sustituir), y trazar cuenta lo que quita cada paso
    z = np.zeros((8, 8), bool)
    x = {"x": np.arange(64, dtype=float).reshape(8, 8) / 64}
    c = SimpleNamespace(quemado=x["x"] > 0.2, fuego=x["x"] > 0.9, valid=~z, b=x, shape=z.shape)
    quita_f = lambda c, u=0.95: c.fuego & (c.b["x"] < u)  # noqa: E731
    quita_q = lambda c, u=0.5: c.quemado & (c.b["x"] < u) & ~c.fuego  # noqa: E731
    cierra = lambda c, n=1: ndi.binary_dilation(c.quemado, iterations=max(1, round(n))) & c.valid  # noqa: E731
    pasos = [dict(nombre="f1", aplica="fuego", f=quita_f), dict(nombre="q1", aplica="quemado", f=quita_q),
             dict(nombre="cierre_t", aplica="quemado", sustituye=True, f=cierra)]
    q, f, _ = K.ejecutar(c, pasos)
    y = _seguir(c, pasos)
    assert (y.quemado == q).all() and (y.fuego == f).all() and c.quemado.sum() == 51
    zonas = SimpleNamespace(t={"px_m": 100.0, "burned": x["x"] > 0.4, "domain": ~z}, fuera=x["x"] < 0.3, gris=z,
                            quemado_ems=z)
    yt, traza = trazar(c, pasos, zonas)
    assert (yt.quemado == q).all() and traza["f1"]["quita_total_px"] == int((c.fuego & (x["x"] < 0.95)).sum())
    assert traza["q1"]["quita_total_ha"] == round(float((c.quemado & (x["x"] < 0.5) & ~f).sum()), 1)
    # barrido: cada variante da lo mismo que la cadena entera con ese umbral, y una máscara igual se reconoce
    params = {"f1": (quita_f, {"u": (0.95, "")}), "q1": (quita_q, {"u": (0.5, "")}), "cierre_t": (cierra, {"n": (1, "")})}
    b = barrido(c, pasos, _evalua_prueba, params)
    assert b["cadena"] == _filas(_seguir(c, pasos[:-1]), y, _evalua_prueba)
    for i, p in enumerate(pasos):
        g, us = params[p["nombre"]]
        for u in us:
            for fac in FACTORES:
                v = b["umbrales"][p["nombre"]][u][_fac(fac)]
                otra = [p | {"f": lambda c, v=v["valor"], g=g, u=u: g(c, **{u: v})} if j == i else q_
                        for j, q_ in enumerate(pasos)]
                directa = _filas(_seguir(c, otra[:-1]), _seguir(_seguir(c, otra[:-1]), otra[-1:]), _evalua_prueba)
                assert v["igual_que_la_cadena"] or all(v[k] == directa[k] for k in FILAS), (p["nombre"], fac)
                assert not v["igual_que_la_cadena"] or directa == b["cadena"], (p["nombre"], fac)
    assert b["umbrales"]["cierre_t"]["n"][_fac(0.8)]["igual_que_la_cadena"]  # 0,8 y 1,2 px redondean a 1
    assert not b["umbrales"]["q1"]["u"][_fac(1.2)]["igual_que_la_cadena"]
    # la regla de fragilidad
    base = {"quemado": {"fp_fuera_ha": 100.0}, "fuego": {"fp_fuera_px": 4}}
    d0 = {"iou": 0.01, "oe": 0.005, "llamas": 0, "fp_fuera_ha": 40.0, "fuego_fp_fuera_px": 9}
    assert _rompe(d0, base) == [] and _rompe(d0 | {"oe": 0.011, "llamas": -1}, base) == ["OE", "llamas"]
    assert _rompe(d0 | {"iou": -0.03, "fp_fuera_ha": 51.0, "fuego_fp_fuera_px": 11}, base) == ["IoU", "FP fuera",
                                                                                                 "falso fuego"]
    # cada paso de las cadenas tiene sus umbrales y lo que lee de la escala
    usados = {n for cad in K.CADENAS.values() for n in cad["fuego"] + cad["quemado"]}
    assert usados == set(PARAMETROS) == set(LEE_ESCALA), (usados ^ set(PARAMETROS), usados ^ set(LEE_ESCALA))
    parametros = PARAMETROS | PARAMETROS_ALTERNATIVAS
    assert all(p in parametros and u in parametros[p][1] for p, u, *_ in FAMILIAS)
    print("autocomprobación sintética OK", flush=True)


PARTES = {"escala": escala, "casos": casos, "sensibilidad": sensibilidad, "tiempo": tiempo,
          "cobertura": lambda res: res["casos"].update(cobertura_26jul=cobertura(), ojo_26jul=OJO_26JUL),  # sin los casos
          "resumen": lambda res: None}  # «resumen»: solo vuelve a calcular los resúmenes con lo ya medido

if __name__ == "__main__":
    _autocomprobacion()
    if not (S2 / PREVIA).exists():
        sys.exit("autocomprobación OK (sin data/external: solo la parte sintética)")
    partes = [p for p in sys.argv[1:] if p in PARTES] or list(PARTES)
    res = json.loads(SALIDA.read_text()) if SALIDA.exists() else {}
    res |= {"descripcion": __doc__.split("\n\n")[0], "segundos": res.get("segundos", {})}
    for p in partes:
        t0 = time.perf_counter()
        PARTES[p](res)
        res["segundos"][p] = round(time.perf_counter() - t0, 1)
        resumenes(res)
        _guardar(res)
        print(f"parte {p}: {res['segundos'][p]} s", flush=True)
    print("escrito", SALIDA)
    print("autocomprobación OK")
