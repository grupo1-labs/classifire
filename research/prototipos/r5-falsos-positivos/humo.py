# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "rasterio>=1.4", "shapely>=2", "pyproj", "scipy", "pillow>=10"]
# ///
"""R05, familia «humo»: humo denso, nubes, cirros y sus sombras.

En estas escenas no hay nubes: lo que la SCL llama nube o cirro es la columna de humo sobre el fuego. El humo no crea
área quemada, la esconde (sube el NBR de lo quemado). La franja oscura del 24 jul junto al foco este es la sombra de
la pluma: baja más B8A que B12 e imita lo quemado, y dos tercios caen donde EMS no analizó.

identificar(c) etiqueta el catálogo con la SCL, la previa del 16 jul y el sol (no filtra). FILTROS son los filtros
para comun.medir, que también se miden a 60 m (filtros_60). La sombra de la pluma se estudia aparte (franja).

Uso (desde la raíz del repo; unos minutos, mide evento a evento para no llenar la memoria):
    uv run research/prototipos/r5-falsos-positivos/humo.py
Escribe resultados_humo.json junto a este archivo.
"""

import json
import math
import time
from functools import cache
from types import SimpleNamespace

import numpy as np
import rasterio
import shapely
from pyproj import Transformer
from rasterio.features import rasterize
from scipy import ndimage as ndi

import comun
from comun import (AQUI, DESFASE, EMS, ENTRADAS, ENTRADAS_60, EVENTOS, S2, asignar, aux, componentes, contexto, escena,
                   escenarios, fuera_de_ems, medir, nbr, previa, reducir, verdad)

FINAL = "sierra-oeste-2026/2026-08-08_S2B"  # la posterior completa (eventos-madrid.md)
SCL = {"nube": (8, 9), "cirro": (10,), "sombra_nube": (3,)}  # clases de la SCL de Sen2Cor
# Etiquetas con la previa. El humo añade luz dispersada, más en el azul que en el rojo (la dispersión cae con λ).
HUMO_DB02 = 0.03  # ΔB02 frente al 16 jul: sobre el p95 de |ΔB02| a más de 1 km del humo (0,013 y 0,026)
HUMO_DENSO_DB02 = 0.06
# Detector de humo de las cinco bandas: residuo azul inspirado en HOT, sin normalizar por sqrt(1+m²).
HOT_DENSO = 0.05  # sobre el p99 del HOT donde el azul no cambió frente al 16 jul (0,042 los dos días)
# La luz que atraviesa la pluma llega enrojecida: B02 por debajo de ENROJECIDO veces lo que la recta espera para su
# B04. 0,6 es el cociente de transmitancias azul/rojo de una pluma de τ(490) ≈ 1 con exponente de Ångström ≈ 2,
# y deja fuera el carbón, más azulado que la recta: en el 95 % de lo quemado detectado, B02/recta ≥ 1,21 el 24 jul
# y ≥ 0,98 el 26.
ENROJECIDO = 0.6
# Alturas de pluma: MISR las ve de unos cientos de metros a 5 km (Val Martin et al. 2010). El 24 jul el humo denso queda
# a una mediana de 760 m hacia el sol desde la sombra: h ≳ 1,6 km con el sol a 65°.
ALTURAS_M = (500, 5000)


def desplazar(a, df, dc):
    """a movida df filas (hacia el sur) y dc columnas (hacia el este); lo que entra por el borde es False."""
    out, (f, c) = np.zeros_like(a), a.shape
    if abs(df) >= f or abs(dc) >= c:
        return out
    out[max(df, 0):f + min(df, 0), max(dc, 0):c + min(dc, 0)] = \
        a[max(-df, 0):f + min(-df, 0), max(-dc, 0):c + min(-dc, 0)]
    return out


def zona_sombra(m, azimut, elevacion, px_m, alturas_m=ALTURAS_M, paso_m=80):
    """Dónde puede caer la sombra de m: m movida hacia el lado contrario al sol h/tan(elevación) para cada altura h
    de alturas_m, sin m (bajo la pluma no se ve el suelo). En celdas de ~paso_m basta: la sombra es tan ancha como la
    pluma. El paso va en metros para que a 60 m/px la celda no pase de 80 a 240 m."""
    paso = max(1, round(paso_m / px_m))
    f, c = m.shape
    ampliada = np.pad(m, ((0, -f % paso), (0, -c % paso)))
    g = ampliada.reshape(ampliada.shape[0] // paso, paso, ampliada.shape[1] // paso, paso).any(axis=(1, 3))
    a = math.radians(azimut + 180)
    d0, d1 = (h / math.tan(math.radians(elevacion)) / (px_m * paso) for h in alturas_m)
    z = np.zeros_like(g)
    for d in range(math.floor(d0), math.ceil(d1) + 1):
        z |= desplazar(g, round(-d * math.cos(a)), round(d * math.sin(a)))
    out = z.repeat(paso, 0).repeat(paso, 1)[:f, :c]
    return out & ~m


def distancia_hacia(m, objetivo, azimut, px_m, max_m=5000):
    """Para cada píxel de objetivo, metros hasta el primer píxel de m mirando hacia azimut (inf si no hay a max_m)."""
    a, dist = math.radians(azimut), np.full(m.shape, np.inf)
    for d in range(1, int(max_m / px_m) + 1):
        hay = objetivo & np.isinf(dist) & desplazar(m, round(d * math.cos(a)), round(-d * math.sin(a)))
        dist[hay] = d * px_m
    return dist[objetivo]


def recta_despejada(b, valid, paso=4):
    """Recta B02 = a + m·B04 de la superficie despejada (la «clear line» del HOT): percentil 20 de B02 en 24 tramos
    de B04. El humo solo añade azul, así que lo despejado es la parte baja de cada tramo; la mediana se va con la
    neblina que cubre media escena el 26 jul. Sin muestra devuelve NaN; con rojo constante,
    solo estima el intercepto p20 y deja pendiente cero, sin extrapolar una pendiente inexistente."""
    v = np.asarray(valid, bool)[::paso, ::paso]
    x, y = b["B04"][::paso, ::paso][v], b["B02"][::paso, ::paso][v]
    finitos = np.isfinite(x) & np.isfinite(y)
    x, y = x[finitos], y[finitos]
    if not x.size:
        return float("nan"), 0.0
    tramo = np.digitize(x, np.quantile(x, np.linspace(0.02, 0.98, 25)))
    puntos = [(np.median(x[tramo == i]), np.percentile(y[tramo == i], 20))
              for i in range(1, 25) if np.any(tramo == i)]
    if len({p[0] for p in puntos}) < 2:
        return float(np.percentile(y, 20)), 0.0
    xs, ys = zip(*puntos)
    m, a = np.polyfit(xs, ys, 1)
    return float(a), float(m)


def hot(b, valid):
    """Residuo azul vertical; el HOT ortogonal del artículo divide además por sqrt(1+m²)."""
    a, m = recta_despejada(b, valid)
    return b["B02"] - (a + m * b["B04"])


def humo_cinco(c):
    """Humo denso con las cinco bandas: residuo azul > HOT_DENSO (no HOT ortogonal)."""
    return hot(c.b, c.valid) > HOT_DENSO


def sombra_color(c):
    """Sombra de humo con las cinco bandas: azul por debajo de ENROJECIDO veces lo que espera la recta despejada."""
    a, m = recta_despejada(c.b, c.valid)
    return c.b["B02"] < ENROJECIDO * (a + m * c.b["B04"])


def _sol(c):
    return aux(c.zona).sol[c.escena.split("/")[1]]


def sombra_geometria(c):
    """sombra_color solo donde puede caer la sombra del humo denso, según el sol de la escena."""
    s = _sol(c)
    return sombra_color(c) & zona_sombra(humo_cinco(c), s["azimut"], s["elevacion"], abs(c.T.a))


def cocientes(b, p):
    """Cada banda frente a la previa: bajo una sombra de humo todas bajan, y más cuanto más corta es la onda."""
    return {k: b[k] / np.maximum(p[k], 0.005) for k in ("B02", "B04", "B8A", "B12")}


def oscurecido(b, p):
    """Cambio de sombra de humo frente a la previa: el azul pierde al menos un 40 %, el rojo pierde menos (×1,3) y el
    B8A también baja. Es la luz directa tras una pluma de τ(490) ≳ 0,5 con exponente de Ångström ≈ 2."""
    k = cocientes(b, p)
    return (k["B02"] < 0.6) & (k["B04"] > 1.3 * k["B02"]) & (k["B8A"] < 0.95)


def sombra_previa(c):
    """Con la previa: lo oscurecido como bajo una sombra de humo, con B12 sin la subida de lo quemado y un dNBR por
    debajo de 0,27, el límite de la severidad baja de Key y Benson (2006)."""
    p = {b: reducir(v, c.k) for b, v in previa(c.clave).r.items()}  # a 60 m, la previa en la malla del contexto
    return oscurecido(c.b, p) & (c.b["B12"] < p["B12"]) & (nbr(p) - nbr(c.b) < 0.27)


def _f(nombre, aplica, necesita, f):
    return dict(nombre=nombre, aplica=aplica, necesita=set(necesita), f=f)


FILTROS = [
    _f("scl_nubes", "quemado", {"bandas"}, lambda c: np.isin(c.scl, SCL["nube"] + SCL["cirro"])),
    _f("scl_sombra_nubes", "quemado", {"bandas"}, lambda c: np.isin(c.scl, SCL["sombra_nube"])),
    _f("humo_hot", "quemado", {"cinco"}, humo_cinco),
    _f("sombra_humo_color", "quemado", {"cinco"}, sombra_color),
    _f("sombra_humo_geometria", "quemado", {"cinco", "sol"}, sombra_geometria),
    _f("sombra_humo_previa", "quemado", {"cinco", "previa"}, sombra_previa),
    _f("scl_nubes_fuego", "fuego", {"bandas"}, lambda c: np.isin(c.scl, SCL["nube"] + SCL["cirro"])),
    _f("scl_sombra_nubes_fuego", "fuego", {"bandas"}, lambda c: np.isin(c.scl, SCL["sombra_nube"])),
    _f("humo_hot_fuego", "fuego", {"cinco"}, humo_cinco),
]


@cache
def _etiquetas(clave):
    """Etiquetas físicas de un evento con las bandas completas, la previa y el sol (las mismas para toda entrada)."""
    nombre = EVENTOS[clave][0]
    e, p = escena(nombre), previa(clave)
    v = e.valid & p.valid
    d02, d04 = e.r["B02"] - p.r["B02"], e.r["B04"] - p.r["B04"]
    azul = v & (d02 > d04 + 0.01)
    denso = azul & (d02 > HUMO_DENSO_DB02)
    s = aux(nombre.split("/")[0]).sol[nombre.split("/")[1]]
    sombra = zona_sombra(denso, s["azimut"], s["elevacion"], abs(e.T.a)) & v & oscurecido(e.r, p.r)
    return {n: np.isin(e.scl, x) for n, x in SCL.items()} | {"sombra_humo": sombra, "humo_denso": denso,
                                                             "humo": azul & (d02 > HUMO_DB02)}


def identificar(c):
    """Subtipos de la familia sobre la malla de c (en este orden los reparte comun.asignar). Sin evento, solo la SCL."""
    if c.clave in EVENTOS:
        return {n: reducir(m, c.k) for n, m in _etiquetas(c.clave).items()}
    return {n: reducir(np.isin(escena(c.escena).scl, x), c.k) for n, x in SCL.items()}


# Productos de EMSR900 con imagen hasta el 26 jul (eventos-madrid.md y metodologia-operativa.md §1.2)
HASTA_26JUL = ("AOI01_DEL_M0", "AOI02_DEL_M0", "AOI02_DEL_M1", "AOI02_DEL_M2", "AOI03_DEL_M0", "AOI03_DEL_M1",
               "AOI03_DEL_M2")


@cache
def sin_quemar(ev, despues=FINAL, productos=None):
    """Lo que aún no había ardido en la fecha `despues`: fuera del área quemada de EMSR900 (de `productos`, o de
    todos) y con dNBR < 0,1 entre el 16 jul y esa fecha, «no quemado» según Key y Benson (2006). Lo quemado solo
    crece, así que tampoco lo estaba en el evento: juzga la zona que EMS no juzga."""
    e = escena(EVENTOS[ev][0])
    fwd = Transformer.from_crs("OGC:CRS84", e.crs, always_xy=True)
    capas = sorted(EMS.glob("*/*_observedEventA_v1.json")) if productos is None else \
        [f for x in productos for f in sorted((EMS / x).glob("*_observedEventA_v1.json"))]
    gs = [shapely.geometry.shape(x["geometry"]) for f in capas for x in json.loads(f.read_text())["features"]
          if x.get("geometry")]
    gs = shapely.transform(np.array(gs, dtype=object), lambda xy: np.column_stack(fwd.transform(xy[:, 0], xy[:, 1])))
    ems = rasterize(list(gs), e.shape, transform=e.T, all_touched=True, dtype="uint8").astype(bool)
    with rasterio.open(S2 / despues / "bandas.tif") as s:
        d = {n: s.read(i).astype(np.float32) / 10000 for i, n in enumerate(s.descriptions, 1) if n in ("B8A", "B12")}
    tras, ok = nbr(d), (d["B8A"] > 0) & (d["B12"] > 0)
    dx, dy = DESFASE[ev]  # las otras fechas caen sobre la previa (R07): se mueven igual que ella
    if dx or dy:
        tras = ndi.shift(tras, (-dy, -dx), order=1, mode="nearest")
        ok = ndi.shift(ok.astype(np.uint8), (-dy, -dx), order=0).astype(bool)
    return e.valid & ok & ~ems & (nbr(previa(ev).r) - tras < 0.1)


def seguros(ev):
    """Lo que seguro no estaba quemado en el evento: nunca (8 ago) y, para el 24 jul, aún no el 26 jul."""
    out = {"nunca_quemado": sin_quemar(ev)}
    if ev == "24jul":
        out["sin_quemar_el_26jul"] = sin_quemar(ev, "sierra-oeste-2026/2026-07-26_S2A", HASTA_26JUL)
    return out


def _zonas(ev, valid):
    t = verdad(ev)
    fuera = fuera_de_ems(EVENTOS[ev][0])
    return t, t["domain"], t["burned"], fuera, valid & ~t["domain"] & ~fuera  # gris: no analizado o quemado otro día


def catalogo(ev, entrada):
    """Reparto entre los subtipos (comun.asignar) de lo detectado en cada zona, en ha, y del fuego, en px. Incluye lo
    que el humo esconde (TP y FN de EMS) y la zona gris, que EMS no juzga, con lo que no ardió nunca."""
    c = contexto(ev, entrada)
    t, dom, ref, fuera, gris = _zonas(ev, c.valid)
    tipos, q, f = identificar(c), c.quemado, c.fuego
    ha = t["px_m"] ** 2 / 1e4
    en_ha = lambda m: {k: round(v * ha, 1) for k, v in asignar(m, tipos).items()}  # noqa: E731
    lejos = ndi.distance_transform_edt(~ref) > 5  # a más de 100 m del quemado de EMS
    fl = np.round(t["flames_px"]).astype(int)
    return {"quemado_ha": {"fp_dominio": en_ha(q & dom & ~ref), "fp_fuera": en_ha(q & fuera),
                           "zona_gris": en_ha(q & gris)}
            | {f"zona_gris_{k}": en_ha(q & gris & m) for k, m in seguros(ev).items()}
            | {"tp_dominio": en_ha(q & ref), "fn_dominio": en_ha(~q & ref)},
            "fuego_px": {"todo": asignar(f, tipos), "fp_fuera": asignar(f & fuera, tipos),
                         "dominio_a_mas_de_100m_del_quemado": asignar(f & dom & lejos, tipos),
                         "zona_gris": asignar(f & gris, tipos)},
            "llamas_ems_bajo": {k: int(m[fl[:, 0], fl[:, 1]].sum()) for k, m in tipos.items()} | {"total": len(fl)}}


def solapes(ev):
    """Cuánto de cada clase de nube de la SCL es humo según la previa: en estas escenas no hay nubes de verdad."""
    tipos = _etiquetas(ev)
    humo = tipos["humo"] | tipos["humo_denso"]
    return {k: {"px": int(tipos[k].sum()), "en_humo": int((tipos[k] & humo).sum())} for k in SCL}


def efecto_nbr(ev):
    """Lo que el humo hace al NBR: en lo que no ardió nunca (frente al 16 jul) y en lo quemado de EMS, con y sin humo.
    Si el humo creara falsos positivos, cruzaría el umbral más de lo que no ardió bajo humo que sin él."""
    c, p, tipos = contexto(ev), previa(ev), _etiquetas(ev)
    humo, ref, nunca = tipos["humo"] | tipos["humo_denso"], verdad(ev)["burned"], sin_quemar(ev)
    dn, n = nbr(c.b) - nbr(p.r), nbr(c.b)
    pc = lambda x: [round(float(v), 3) for v in np.percentile(x, [10, 50, 90])]  # noqa: E731
    out = {}
    for nom, m in (("con_humo", humo), ("sin_humo", ~humo)):
        a, b = nunca & m, ref & m
        cruza = c.quemado & (nbr(p.r) >= -0.1)  # detectado hoy y no en la previa
        out[nom] = {"nunca_quemado_px": int(a.sum()), "nunca_quemado_dNBR_evento_menos_previa_p10_50_90": pc(dn[a]),
                    "nunca_quemado_que_cruza_el_umbral_pct": round(100 * float(cruza[a].mean()), 2),
                    "quemado_ems_px": int(b.sum()), "quemado_ems_nbr_p10_50_90": pc(n[b]),
                    "quemado_ems_detectado": round(float(c.quemado[b].mean()), 3)}
    return out


def franja(ev):
    """La sombra de la pluma: geometría frente al sol, estado en EMS y lo que sigue marcando dNBR > 0,27. El 24 jul es
    la franja oscura junto al foco este (con el espectro de unos puntos); el 26 jul hace de control."""
    nombre = EVENTOS[ev][0]
    e, p, c = escena(nombre), previa(ev), contexto(ev)
    t, dom, ref, fuera, gris = _zonas(ev, e.valid)
    ha = t["px_m"] ** 2 / 1e4
    # sombra solo por el espectro, sin la zona del sol, para no comprobar la geometría con ella misma
    espectral = e.valid & p.valid & oscurecido(e.r, p.r)
    lab, _, tam = componentes(espectral)
    grande = np.isin(lab, 1 + np.flatnonzero(tam >= 50))
    denso = _etiquetas(ev)["humo_denso"]
    s = aux(nombre.split("/")[0]).sol[nombre.split("/")[1]]
    # si es sombra, el humo denso que la proyecta está hacia el sol; el lado contrario y los laterales son el control
    geo = {}
    for nom, giro in (("hacia_el_sol", 0), ("contrario", 180), ("lateral_izquierdo", -90), ("lateral_derecho", 90)):
        d = distancia_hacia(denso[::2, ::2], grande[::2, ::2], s["azimut"] + giro, 2 * t["px_m"])
        geo[nom] = {"con_humo_a_5_km": round(float(np.isfinite(d).mean()), 3),
                    "mediana_m": float(np.median(d[np.isfinite(d)])) if np.isfinite(d).any() else None}
    sombra = _etiquetas(ev)["sombra_humo"]
    seg = seguros(ev)
    nunca = seg["nunca_quemado"]
    fwd = Transformer.from_crs(e.crs, "EPSG:4326", always_xy=True)
    puntos = {"sombra_sin_quemar_b": (1100, 3020), "sombra_sin_quemar_c": (960, 3170),
              "sombra_densa_quemada_despues": (1300, 2860), "sombra_sobre_quemado": (1220, 2900),
              "humo_denso": (1200, 3150), "quemado_bajo_humo_fino": (1400, 2500)} if ev == "24jul" else {}
    pts = {}
    for nom, (r, col) in puntos.items():
        sl = (slice(r - 3, r + 4), slice(col - 3, col + 4))
        lon, lat = fwd.transform(e.T.c + (col + 0.5) * e.T.a, e.T.f + (r + 0.5) * e.T.e)
        pts[nom] = {"lat": round(lat, 5), "lon": round(lon, 5), "fila_col": [r, col],
                    "evento": {b: round(float(np.median(e.r[b][sl])), 3) for b in comun.CINCO},
                    "previa": {b: round(float(np.median(p.r[b][sl])), 3) for b in comun.CINCO},
                    "nbr_evento": round(float(np.median(nbr(e.r)[sl])), 3),
                    "nbr_previa": round(float(np.median(nbr(p.r)[sl])), 3),
                    "scl": np.bincount(e.scl[sl].ravel(), minlength=12).tolist(),
                    "zona": "dominio" if dom[r, col] else "fuera" if fuera[r, col] else "gris",
                    "nunca_quemado": bool(nunca[r, col]), "etiqueta_sombra_humo": bool(sombra[r, col])}
    q, dnbr = c.quemado & sombra, nbr(p.r) - nbr(e.r)
    zonas = {"dominio_tp": q & ref, "dominio_fp": q & dom & ~ref, "fuera": q & fuera, "gris": q & gris} \
        | {f"gris_{k}": q & gris & m for k, m in seg.items()}
    return {"puntos": pts,
            "cocientes_con_la_previa_sombra_nunca_quemada": {b: round(float(np.median(x[espectral & nunca])), 2)
                                                             for b, x in cocientes(e.r, p.r).items()},
            "geometria": {"azimut_sol": round(s["azimut"], 1), "elevacion_sol": round(s["elevacion"], 1),
                          "sombra_espectral_en_grupos_de_50px": int(grande.sum()), "humo_denso_mirando": geo,
                          "altura_pluma_m": None if geo["hacia_el_sol"]["mediana_m"] is None else
                          round(geo["hacia_el_sol"]["mediana_m"] * math.tan(math.radians(s["elevacion"])))},
            "sombra_humo_px": {k: int(m.sum()) for k, m in (("total", sombra), ("dominio", sombra & dom),
                                                             ("fuera", sombra & fuera), ("gris", sombra & gris))}
            | {f"gris_{k}": int((sombra & gris & m).sum()) for k, m in seg.items()},
            "quemado_nbr_en_sombra_ha": {k: round(float(m.sum()) * ha, 1) for k, m in zonas.items()},
            "de_eso_con_dnbr_mayor_027_ha": {k: round(float((m & (dnbr > 0.27)).sum()) * ha, 1)
                                             for k, m in zonas.items()},
            "sombra_espectral_en_quemado_ems": round(float((grande & ref).sum() / grande.sum()), 3),
            # ref solo cubre el dominio: el 24 jul casi toda la sombra cae fuera de él, así que se dan también estas dos
            "sombra_espectral_en_quemado_ems_cualquier_fecha": round(float((grande & comun.quemado_ems(nombre)).sum()
                                                                           / grande.sum()), 3),
            "sombra_espectral_nunca_quemada": round(float((grande & nunca).sum() / grande.sum()), 3)}


def ejemplos(ev):
    """Un punto por subtipo y detector: el píxel más cercano al centro del mayor grupo de lo que EMS no da por bueno
    (área quemada en el dominio o fuera de EMS; fuego fuera del dominio o a más de 100 m de su quemado)."""
    c = contexto(ev)
    t, dom, ref, fuera, gris = _zonas(ev, c.valid)
    lejos = ndi.distance_transform_edt(~ref) > 5
    fwd = Transformer.from_crs(c.crs, "EPSG:4326", always_xy=True)
    out = []
    for k, m in identificar(c).items():
        for nom, det in (("quemado", c.quemado & ~ref & (dom | fuera)), ("fuego", c.fuego & ~(dom & ~lejos))):
            lab, n, tam = componentes(det & m)
            if not n:
                continue
            rc = np.argwhere(lab == 1 + np.argmax(tam))
            r, col = rc[np.argmin(((rc - rc.mean(0)) ** 2).sum(1))]
            lon, lat = fwd.transform(c.T.c + (col + 0.5) * c.T.a, c.T.f + (r + 0.5) * c.T.e)
            zona = "dominio" if dom[r, col] else "fuera" if fuera[r, col] else "gris"
            out.append({"subtipo": k, "detector": nom, "lat": round(lat, 5), "lon": round(lon, 5),
                        "px": int(tam.max()), "zona": zona})
    return out


def reparto(ev, entrada):
    """Lo que quita cada filtro, por zona: lo que comun.medir no ve (zona gris) y si era quemado de EMS o fuego real."""
    c = contexto(ev, entrada)
    t, dom, ref, fuera, gris = _zonas(ev, c.valid)
    seg, lejos = seguros(ev), ndi.distance_transform_edt(~ref) > 5
    out = {}
    for flt in FILTROS:
        if entrada != "bandas" and "bandas" in flt["necesita"]:
            continue
        quita = np.asarray(flt["f"](c), bool) & (c.quemado if flt["aplica"] == "quemado" else c.fuego)
        if flt["aplica"] == "quemado":
            out[flt["nombre"]] = {"tp_dominio": int((quita & ref).sum()), "fp_dominio": int((quita & dom & ~ref).sum()),
                                  "fuera": int((quita & fuera).sum()), "gris": int((quita & gris).sum())} \
                | {f"gris_{k}": int((quita & gris & m).sum()) for k, m in seg.items()}
        else:
            out[flt["nombre"]] = {"dominio_cerca_del_quemado": int((quita & dom & ~lejos).sum()),
                                  "dominio_a_mas_de_100m": int((quita & dom & lejos).sum()),
                                  "fuera": int((quita & fuera).sum()), "gris": int((quita & gris).sum())}
    return out


def ruido_azul(ev):
    """|ΔB02| frente al 16 jul a más de 1 km de todo humo: el cambio de azul entre fechas que no es humo."""
    e, p, t = escena(EVENTOS[ev][0]), previa(ev), _etiquetas(ev)
    lejos = e.valid & p.valid & (ndi.distance_transform_edt(~(t["humo"] | t["humo_denso"])) > 50)
    d = np.abs(e.r["B02"] - p.r["B02"])[lejos]
    return {"p50_95_99": [round(float(v), 4) for v in np.percentile(d, [50, 95, 99])], "px": int(lejos.sum())}


def calibracion(ev, entrada):
    """Umbrales sin EMS: la recta despejada y lo que marcan los detectores donde el azul no cambió (falsa alarma).
    Con las entradas a 60 m, las etiquetas de la previa se llevan a su malla."""
    c, p = contexto(ev, entrada), previa(ev)
    t, e = verdad(ev, c.k), escena(EVENTOS[ev][0])
    limpio = reducir(e.valid & p.valid & (np.abs(e.r["B02"] - p.r["B02"]) < 0.01), c.k)
    a, m = recta_despejada(c.b, c.valid)
    h = c.b["B02"] - (a + m * c.b["B04"])
    tp = c.quemado & t["burned"]
    et = identificar(c)
    hay_humo = et["humo"] | et["humo_denso"]
    pc = lambda x, q: [round(float(v), 4) for v in np.percentile(x, q)]  # noqa: E731
    return {"recta": {"a": round(a, 4), "m": round(m, 3)}, "hot_limpio_p50_99_999": pc(h[limpio], [50, 99, 99.9]),
            "humo_hot_en_limpio": round(float((h > HOT_DENSO)[limpio].mean()), 4),
            "humo_hot_recall_humo_denso": round(float((h > HOT_DENSO)[et["humo_denso"]].mean()), 3),
            "humo_hot_precision_humo": round(float(hay_humo[(h > HOT_DENSO) & c.valid].mean()), 3),
            "humo_hot_en_tp": round(float((h > HOT_DENSO)[tp].mean()), 3),
            "humo_hot_en_fuego": round(float((h > HOT_DENSO)[c.fuego].mean()), 3),
            "sombra_color_en_limpio": round(float(sombra_color(c)[limpio].mean()), 4),
            "sombra_color_en_tp": round(float(sombra_color(c)[tp].mean()), 4),
            "b02_sobre_recta_tp_p5": pc((c.b["B02"] / np.maximum(a + m * c.b["B04"], 1e-4))[tp], [5])[0]}


def _autocomprobacion():
    a = np.zeros((5, 5), bool)
    a[2, 2] = True
    assert desplazar(a, -1, 2)[1, 4] and desplazar(a, -1, 2).sum() == 1 and not desplazar(a, 3, 0).any()
    # sol al SE (135°) a 45°: una pluma a 1 km de altura da sombra 1 km al NO
    m = np.zeros((400, 400), bool)
    m[200:220, 200:220] = True
    z = zona_sombra(m, 135, 45, 10, alturas_m=(500, 1500), paso_m=20)
    d = round(1000 / 10 / math.sqrt(2))
    assert z[210 - d, 210 - d] and not z[210 + d, 210 + d] and not z[m].any(), "la sombra va al lado contrario al sol"
    o = np.zeros_like(m)
    o[139, 139] = True  # al NO de la pluma: mirando al SE la encuentra a 61·√2 px; mirando al NO, no
    assert 850 <= distancia_hacia(m, o, 135, 10)[0] <= 870 and np.isinf(distancia_hacia(m, o, 315, 10)[0])
    # recta despejada: B02 = 0,01 + 0,5·B04; un tercio con humo (más azul) no la mueve; el carbón (más azul que la
    # recta) no da sombra; la luz enrojecida (poco azul para su rojo) sí
    rng = np.random.default_rng(0)
    b04 = rng.uniform(0.02, 0.3, (300, 300)).astype(np.float32)
    b02 = 0.01 + 0.5 * b04
    b02[:100] += 0.08
    b = {"B04": b04, "B02": b02}
    ok = np.ones(b04.shape, bool)
    aa, mm = recta_despejada(b, ok)
    assert abs(aa - 0.01) < 0.002 and abs(mm - 0.5) < 0.01, (aa, mm)
    h = hot(b, ok)
    assert (h[:100] > HOT_DENSO).all() and (h[100:] < 0.005).all()
    b02 = b02.copy()
    b02[150, :3] = (0.01 + 0.5 * b04[150, :3]) * np.array([0.9, 1.3, 0.5])
    assert sombra_color(SimpleNamespace(b={"B04": b04, "B02": b02}, valid=ok))[150, :3].tolist() == [False, False, True]
    # bajo la sombra todo baja, más en el azul; el carbón baja más en el rojo que en el azul
    p = {k: np.full(3, 0.1, np.float32) for k in ("B02", "B04", "B8A", "B12")}
    x = {"B02": np.array([0.03, 0.05, 0.09]), "B04": np.array([0.06, 0.04, 0.1]),
         "B8A": np.array([0.08, 0.04, 0.09]), "B12": np.array([0.09, 0.12, 0.1])}
    assert oscurecido(x, p).tolist() == [True, False, False]
    assert escenarios({"cinco", "sol"}) == (2, 4) and escenarios({"bandas"}) == (3, 4)
    print("autocomprobación sintética OK")


if __name__ == "__main__":
    _autocomprobacion()
    out = {"constantes": {"HUMO_DB02": HUMO_DB02, "HUMO_DENSO_DB02": HUMO_DENSO_DB02, "HOT_DENSO": HOT_DENSO,
                          "ENROJECIDO": ENROJECIDO, "ALTURAS_M": ALTURAS_M},
           "calibracion": {}, "ruido_azul": {}, "catalogo": {}, "solapes_scl": {}, "efecto_nbr": {}, "ejemplos": {},
           "filtros": {}, "filtros_60": {}, "reparto_filtros": {}}
    for ev in EVENTOS:  # un evento cada vez y vaciando las cachés: las seis entradas a la vez no caben junto a otros
        t0 = time.perf_counter()
        previa(ev)  # aparte, para que el tiempo de sombra_humo_previa sea el del filtro y no el de leer la escena
        out.setdefault("carga_s", {})[ev] = {"previa_leer_y_alinear": round(time.perf_counter() - t0, 2)}
        out["filtros"] |= medir(FILTROS, claves=(ev,))
        out["calibracion"][ev] = {x: calibracion(ev, x) for x in ENTRADAS}
        out["catalogo"][ev] = {x: catalogo(ev, x) for x in ENTRADAS}
        out["reparto_filtros"][ev] = {x: reparto(ev, x) for x in ENTRADAS}
        out["solapes_scl"][ev], out["efecto_nbr"][ev], out["ejemplos"][ev] = solapes(ev), efecto_nbr(ev), ejemplos(ev)
        out["ruido_azul"][ev] = ruido_azul(ev)
        out.setdefault("franja", {})[ev] = franja(ev)
        # La descarga por defecto real (R12): 60 m/px y JPEG 92. Los filtros de bandas no aplican y medir() los salta
        out["filtros_60"] |= medir(FILTROS, claves=(ev,), entradas=ENTRADAS_60)
        out["calibracion"][ev] |= {x: calibracion(ev, x) for x in ENTRADAS_60}
        for f in (contexto, escena, comun.previa, _etiquetas, sin_quemar):
            f.cache_clear()
        (AQUI / "resultados_humo.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    for ev, por_entrada in [(ev, p) for s in ("filtros", "filtros_60") for ev, p in out[s].items()]:
        for x, res in por_entrada.items():
            for k, v in res.items():
                if "quemado" in v:
                    q = v["quemado"]
                    print(f"{ev} {x:6s} {k:24s} iou {q['iou']:.3f} sin_borde {q['iou_sin_borde']:.3f} ce {q['ce']:.3f} "
                          f"oe {q['oe']:.3f} área {q['area_err_pct']:+.1f} % fp_fuera {q['fp_fuera_ha']:7.1f} ha "
                          f"{q['fp_fuera_componentes']:5d} comp {v.get('segundos', 0):.2f} s")
                if "fuego" in v:
                    g = v["fuego"]
                    print(f"{ev} {x:6s} {k:24s} fuego {g['px']} px llamas {g['llamas_40m']} frente {g['frente_40m']} "
                          f"fp_fuera {g['fp_fuera_px']} px {v.get('segundos', 0):.2f} s")
    print("autocomprobación OK")
