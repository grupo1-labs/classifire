# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "rasterio>=1.4", "shapely>=2", "pyproj", "scipy", "pillow>=10"]
# ///
"""R05, familia fuego: falsos positivos del fuego activo (regla del benchmark, comun.fuego_benchmark).

Uso (desde la raíz del repo; unos minutos):
    uv run research/prototipos/r5-falsos-positivos/fuego.py
Autocomprobación sintética, catálogo de los dos eventos (también en la zona gris), filtros medidos con comun.medir a
20 m (bandas, png, jpg90) y a 60 m (png60, jpg60) y recuento de falsos positivos en toda la imagen de escenas sin el
gran incendio. Escribe resultados_fuego.json.
"""

import json
import math
import time
from datetime import date
from functools import cache
from types import SimpleNamespace

import numpy as np
from scipy import ndimage as ndi

from comun import (AQUI, ENTRADAS, ENTRADAS_60, EVENTOS, S2, SIN_INCENDIO, asignar, aux, componentes, contexto, escena,
                   escenarios, fuego_benchmark, fuera_de_ems, medir, nbr, previa, quemado_ems, reducir, verdad)

OCHO = np.ones((3, 3), bool)
HA = 0.04  # ha por píxel de 20 m
HOLGURA_DESTELLO_M = 40  # desplazamiento del destello entre bandas: 2 px a 20 m, 1 px a 60 m (entradas *60)
# Irradiancia solar equivalente de S2A (W m-2 µm-1), del ADF de calibración de ESA: pasa ρ a radiancia para el NHI
E_SOL = {"B8A": 955.32, "B11": 245.59, "B12": 85.25}
B8A_255 = 0.30  # ρ8A máxima de una semilla B12 = 255: ajustada el 24 jul (PNG), validada el 26 jul
# Escenas sin el gran incendio: se cuentan sus falsos positivos en toda la imagen y dan la persistencia del catálogo
TRANQUILAS = SIN_INCENDIO + ("tres-cantos-2025/2025-08-13_S2B", "tres-cantos-2025/2025-08-15_S2C")


def con(m, cond):
    """Componentes (8-vecindad) de m que tienen algún píxel en cond."""
    lab, _ = ndi.label(m, OCHO)
    return np.isin(lab, np.unique(lab[m & cond])) & m


def emite(b):
    """Exceso a 2,2 µm de una llama: ρ12 ≥ 1,4·ρ11 (HOTMAP). Lo que refleja el sol tiene ρ12 ≲ ρ11. Se mira por
    componente: en el núcleo de una llama intensa B12 satura (~1,53) y B11 sigue subiendo."""
    return b["B12"] >= 1.4 * b["B11"]


def especular(b):
    """ρ ≥ 1 en el visible: solo un reflejo especular pasa de 1. Una llama no llega salvo a más de ~1800 K o llenando
    el 85 % del píxel (Planck); en B8A sí: junto al frente del 24 jul hay ρ8A de 1,04–1,22 con el visible a 0,15."""
    return np.max([b[k] for k in ("B02", "B03", "B04")], axis=0) >= 1


def cerca_de(m, px=2):
    """m con px píxeles de holgura: un destello cae desplazado entre bandas, que no se toman a la vez."""
    return ndi.binary_dilation(m, OCHO, iterations=px) if px > 0 else m  # iterations=0 dilataría sin fin


def dias(a, b):
    """Días de la escena a a la escena b (nombres zona/AAAA-MM-DD_S2X)."""
    return (date.fromisoformat(b.split("/")[1][:10]) - date.fromisoformat(a.split("/")[1][:10])).days


def otra_fecha(nombre, fechas, minimo=3):
    """La fecha de `fechas` más cercana a la de `nombre` y a ≥ minimo días de ella, antes si empata."""
    return min((f for f in fechas if abs(dias(nombre, f)) >= minimo),
               key=lambda f: (abs(dias(nombre, f)), dias(nombre, f) > 0, f))


def fechas(zona):
    return sorted(f"{zona}/{p.parent.name}" for p in (S2 / zona).glob("*/bandas.tif"))


def referencia(c):
    """Imagen de otra fecha en la malla de c: la previa de R07 en los eventos y, en las demás escenas, otra_fecha;
    en las entradas *60, reducida como la escena (comun.reducir).
    shortcut: fuera de los eventos no se corrige el desfase de R07 (≤ 0,7 px; lo cubre la dilatación de 1 px)."""
    p = previa(c.clave) if c.clave in EVENTOS else escena(otra_fecha(c.escena, fechas(c.zona)))
    k = getattr(c, "k", 1)
    return p if k == 1 else SimpleNamespace(r={b: reducir(v, k) for b, v in p.r.items()}, valid=reducir(p.valid, k))


# ---------------------------------------------------------------- filtros: f(c) -> lo que QUITAN del fuego

def f_semilla_255(c):
    """B12 = 255 solo dice ρ12 ≥ 0,79. Vale como semilla si ρ8A es la del fondo de una llama (≤ 0,30): un tejado o
    un suelo que llega a 0,79 en 2,2 µm también es claro en el infrarrojo cercano."""
    if c.extra is None:
        return np.zeros(c.shape, bool)
    return c.fuego & ~(fuego_benchmark(c.b, c.extra.b12_255 & (c.b["B8A"] <= B8A_255)) & c.valid)


def f_destello(c):
    """Quita componentes con un píxel especular (ρ ≥ 1) en una holgura cuadrada de ceil(40/m_por_px) px.
    Son 2 px a 20 m (56,6 m en diagonal), y 1 px a 60 m (84,9 m en diagonal); no es un radio euclídeo de 40 m."""
    px = math.ceil(HOLGURA_DESTELLO_M / (20 * getattr(c, "k", 1)) - 1e-9)
    return c.fuego & con(c.fuego, cerca_de(especular(c.b), px))


def f_contexto(c, anillo=3):
    """El fuego de un incendio toca área quemada: quita los componentes sin NBR < −0,1 a ≤ 3 px."""
    return c.fuego & ~con(c.fuego, ndi.binary_dilation(c.quemado & ~c.fuego, OCHO, iterations=anillo))


def f_tamano(c, minimo=3):
    """Quita los componentes de menos de 3 px (la regla ya quita los de 1 px)."""
    lab, _, tam = componentes(c.fuego)
    return c.fuego & np.isin(lab, 1 + np.flatnonzero(tam < minimo))


def f_b12_b11(c):
    """Escenario 3: quita los componentes sin ningún píxel emisor (ρ12 ≥ 1,4·ρ11)."""
    return c.fuego & ~con(c.fuego, emite(c.b))


def f_nhi(c):
    """NHI de Marchese et al. (2019), en radiancia: caliente si L12 > L11 o L11 > L8A. Quita los componentes fríos."""
    L = {k: c.b[k] * v for k, v in E_SOL.items()}
    return c.fuego & ~con(c.fuego, (L["B12"] > L["B11"]) | (L["B11"] > L["B8A"]))


def f_persistencia(c):
    """Escenarios 2 y 4: lo que ya brillaba en 2,2 µm en otra fecha (ρ12 ≥ 0,35, el umbral de semilla) no es este
    incendio. Por píxel y con 1 px de holgura para el desfase entre fechas."""
    p = referencia(c)
    return c.fuego & ndi.binary_dilation((p.r["B12"] >= 0.35) & p.valid)


def f_persistencia_fuego(c):
    """La idea de DAFI con una sola fecha: un foco que la regla ya veía en otra fecha (a ≤ 2 px) es fijo."""
    p = referencia(c)
    return c.fuego & ndi.binary_dilation(fuego_benchmark(p.r) & p.valid, iterations=2)


def f_urbano(c):
    """Escenarios 2 y 4: fuera lo que cae en suelo urbano de WorldCover 2021 (clase 50)."""
    return c.fuego & (reducir(aux(c.zona).worldcover, getattr(c, "k", 1)) == 50)


def _juntos(*fs):
    return lambda c: np.logical_or.reduce([f(c) for f in fs])


FILTROS = [
    dict(nombre="semilla_255_b8a", aplica="fuego", necesita={"cinco"}, f=f_semilla_255),
    dict(nombre="destello", aplica="fuego", necesita={"cinco"}, f=f_destello),
    dict(nombre="contexto_quemado", aplica="fuego", necesita={"cinco"}, f=f_contexto),
    dict(nombre="tamano_3px", aplica="fuego", necesita={"cinco"}, f=f_tamano),
    dict(nombre="b12_b11", aplica="fuego", necesita={"bandas"}, f=f_b12_b11),
    dict(nombre="nhi", aplica="fuego", necesita={"bandas"}, f=f_nhi),
    dict(nombre="persistencia_swir", aplica="fuego", necesita={"cinco", "previa"}, f=f_persistencia),
    dict(nombre="persistencia_fuego", aplica="fuego", necesita={"cinco", "previa"}, f=f_persistencia_fuego),
    dict(nombre="urbano_worldcover", aplica="fuego", necesita={"cinco", "worldcover"}, f=f_urbano),
    dict(nombre="combinado_e1", aplica="fuego", necesita={"cinco"}, f=_juntos(f_semilla_255, f_destello)),
    dict(nombre="combinado_e3", aplica="fuego", necesita={"bandas"}, f=_juntos(f_b12_b11, f_destello)),
    dict(nombre="combinado_e2_e4", aplica="fuego", necesita={"cinco", "previa"},
         f=_juntos(f_semilla_255, f_destello, f_persistencia)),
    dict(nombre="combinado_e4", aplica="fuego", necesita={"bandas", "previa"},
         f=_juntos(f_b12_b11, f_destello, f_persistencia)),
]


# ---------------------------------------------------------------- catálogo

@cache
def fuego_bandas(nombre):
    """Regla del benchmark con las bandas de otra escena, sin dejar la escena entera en la caché de comun."""
    e = escena.__wrapped__(nombre)
    return fuego_benchmark(e.r) & e.valid


def tipos(fuego, r, b12_255, fijo, valid):
    """Subtipo de cada píxel de `fuego`, en el orden en que los reparte comun.asignar, a partir de las bandas
    completas r de la escena, sus B12 = 255 (escenario 1) y `fijo` (la regla lo ve en otras fechas)."""
    fb = fuego_benchmark(r) & valid
    # con bandas, también B8A ≥ 1 sin su pareja de 10 m (B08): en una llama ρ08/ρ8A ≈ 0,8; en un destello, no
    destello = especular(r) | ((r["B8A"] >= 1) & (r["B08"] < 0.4 * r["B8A"]))
    solo_8bit = fuego & ~ndi.binary_dilation(fb)  # lo crea el paso a 8 bits: la regla con bandas no lo ve
    vis = (r["B02"] + r["B03"] + r["B04"]) / 3
    frio = fuego & ~con(fuego, emite(r))
    libre = (~fuego).astype(np.float32)  # lo quemado alrededor, sin contar el propio fuego (13 x 13 = ±120 m)
    rodeado = ndi.uniform_filter((nbr(r) < -0.1) * libre, 13) >= 0.8 * ndi.uniform_filter(libre, 13)
    return {
        "semilla_255": solo_8bit & con(fuego, b12_255 & (r["B12"] >= 0.79)),  # 255 sobre algo que pasa de 0,79
        "artefacto_8bit": solo_8bit,  # el resto: rebote del JPEG o redondeo
        "destello_especular": fuego & con(fuego, cerca_de(destello)),
        "paneles_solares": frio & con(fuego, (vis < 0.12) & (r["B02"] > r["B04"]) & (r["B8A"] < 0.25)
                                      & (r["B11"] >= 0.35)),
        "superficie_clara": frio,
        "foco_persistente": fuego & fijo,
        "dentro_quemado": fuego & rodeado,
        "otro_fuego_real": fuego & ndi.binary_dilation(fb),
    }


def identificar(c):
    """Subtipos del fuego de c para el catálogo (solo etiqueta). Mira las bandas completas de la escena, también
    para PNG y JPEG, y la regla con bandas en las fechas tranquilas de la zona a ≥ 3 días."""
    otras = [o for o in TRANQUILAS if o.startswith(c.zona) and abs(dias(c.escena, o)) >= 3]
    # fijo: la regla lo ve a ≤ 2 px en dos o más de esas fechas (con una bastaría un fuego real de otro día)
    fijo = np.sum([ndi.binary_dilation(fuego_bandas(o), iterations=2) for o in otras] + [np.zeros(c.shape)], 0) >= 2
    b12_255 = np.zeros(c.shape, bool) if c.extra is None else c.extra.b12_255
    return tipos(c.fuego, escena(c.escena).r, b12_255, fijo, c.valid)


def no_descrito(ev):
    """Píxeles del dominio que EMS no describe como fuego: a más de 40 m de sus frentes y llamas y a más de 100 m
    del borde de su área quemada, por dentro o por fuera (el fuego activo de EMS va en ese borde)."""
    t = verdad(ev)
    q = t["burned"]
    borde = np.where(q, ndi.distance_transform_edt(q), ndi.distance_transform_edt(~q)) <= 5
    pts = np.zeros(q.shape, bool)
    rc = np.round(t["flames_px"]).astype(int)
    pts[rc[:, 0], rc[:, 1]] = True
    cerca = ndi.distance_transform_edt(~(t["front"] | pts)) <= 2
    return t["domain"] & ~borde & ~cerca


def en_ha(px):
    return {k: round(v * HA, 2) for k, v in px.items()}


def catalogo(c, dominio=None, gris=None):
    """Subtipos en ha fuera de EMS, en el dominio que EMS no describe y en la zona gris de comun.evaluar (ni dominio
    ni fuera_de_ems: ninguna métrica la puntúa)."""
    tipos = identificar(c)
    out = {"fuera_de_ems": en_ha(asignar(c.fuego & fuera_de_ems(c.escena), tipos))}
    if dominio is not None:
        out["dominio_no_descrito"] = en_ha(asignar(c.fuego & dominio, tipos))
    if gris is not None:
        out["zona_gris"] = en_ha(asignar(c.fuego & gris, tipos))
    return out


def fp_escena(c, fuera):
    """Falsos positivos de una escena sin el gran incendio (fuera de EMS): base y tras cada filtro."""
    _, n, _ = componentes(c.fuego & fuera)
    out = {"base": {"px": int((c.fuego & fuera).sum()), "componentes": int(n)}}
    for flt in FILTROS:
        if c.entrada != "bandas" and "bandas" in flt["necesita"]:
            continue
        t0 = time.perf_counter()
        queda = c.fuego & ~np.asarray(flt["f"](c), bool) & fuera
        _, n, _ = componentes(queda)
        out[flt["nombre"]] = {"px": int(queda.sum()), "componentes": int(n),
                              "segundos": round(time.perf_counter() - t0, 3)}
    return out


def cronometrar(c, veces=3):
    """Mediana de `veces` llamadas de cada filtro sobre una escena entera: la medida única de medir sale ruidosa
    con la máquina compartida."""
    out = {}
    for flt in FILTROS:
        if c.entrada != "bandas" and "bandas" in flt["necesita"]:
            continue
        ts = []
        for _ in range(veces):
            t0 = time.perf_counter()
            flt["f"](c)
            ts.append(time.perf_counter() - t0)
        out[flt["nombre"]] = round(float(np.median(ts)), 3)
    return out


def autocomprobacion():
    z = np.zeros((12, 12), bool)
    a, b = z.copy(), z.copy()
    a[1:3, 1:3], b[6:9, 6:9] = True, True
    assert (con(a | b, b) == b).all() and not con(a | b, z).any()
    uno = np.ones((12, 12), np.float32)
    banda = lambda v: uno * v  # noqa: E731
    r = {"B02": banda(0.05), "B03": banda(0.05), "B04": banda(0.05), "B08": banda(0.2), "B8A": banda(0.2),
         "B11": banda(0.2), "B12": banda(0.1)}
    r["B12"][a], r["B11"][a] = 0.9, 0.3  # llama: B12 ≫ B11
    r["B12"][b], r["B11"][b] = 0.9, 0.85  # refleja: B12 ≈ B11
    r["B04"][7, 7] = 1.2  # un destello
    c = SimpleNamespace(b=r, fuego=a | b, quemado=z.copy(), shape=z.shape, extra=None, valid=~z)
    assert (f_b12_b11(c) == b).all() and (f_destello(c) == b).all() and not f_semilla_255(c).any()
    r["B04"][7, 7], r["B04"][1, 4] = 0.05, 1.2  # el destello, ahora a 2 px de a y fuera del componente
    assert (f_destello(c) == a).all()
    c.k = 3  # a 60 m la holgura de 40 m es 1 px: 2 px son 120 m
    assert not f_destello(c).any() and (cerca_de(a, 0) == a).all()
    del c.k
    r["B04"][1, 4] = 0.05
    assert (f_tamano(c, 5) == a).all() and (f_contexto(c) == (a | b)).all()
    c.quemado[4, 1] = True  # quemado a 2 px de a
    assert (f_contexto(c) == b).all()
    # semilla 255: un píxel saturado con ρ8A alta no siembra; con ρ8A de fondo de llama sí
    s = z.copy()
    s[1:3, 1:3] = True
    r2 = dict(r, B12=np.where(s, 0.79, 0.1).astype(np.float32), B8A=np.where(s, 0.5, 0.2).astype(np.float32))
    c2 = SimpleNamespace(b=r2, fuego=fuego_benchmark(r2, s), shape=z.shape, extra=SimpleNamespace(b12_255=s), valid=~z)
    assert c2.fuego[s].all() and (f_semilla_255(c2) == s).all()
    c2.b = dict(r2, B8A=np.where(s, 0.25, 0.2).astype(np.float32))
    assert not f_semilla_255(c2).any()
    # catálogo: un componente de 4 px de cada subtipo en una malla de vegetación
    n = 64
    v = lambda x: np.full((n, n), x, np.float32)  # noqa: E731
    r = {"B02": v(0.04), "B03": v(0.06), "B04": v(0.04), "B08": v(0.30), "B8A": v(0.30), "B11": v(0.20), "B12": v(0.10)}
    sitio = {k: (slice(4 + 12 * (i % 4), 6 + 12 * (i % 4)), slice(8 + 30 * (i // 4), 10 + 30 * (i // 4)))
             for i, k in enumerate(("semilla_255", "artefacto_8bit", "destello_especular", "paneles_solares",
                                    "foco_persistente", "dentro_quemado", "otro_fuego_real"))}
    pon = lambda k, **x: [r[b].__setitem__(sitio[k], val) for b, val in x.items()]  # noqa: E731
    pon("semilla_255", B12=0.9, B11=0.7, B8A=0.5)  # tejado claro: satura en el PNG, la regla con bandas no lo ve
    pon("artefacto_8bit", B12=0.45, B11=0.5, B8A=0.3)  # rebote del JPEG
    pon("destello_especular", B12=1.2, B11=1.1, B8A=0.25, B04=1.3)
    pon("paneles_solares", B02=0.10, B03=0.09, B04=0.05, B8A=0.13, B11=0.55, B12=0.56)
    for k in ("foco_persistente", "dentro_quemado", "otro_fuego_real"):
        pon(k, B12=0.9, B11=0.3, B8A=0.15)
    y, x = sitio["dentro_quemado"]
    alrededor = (slice(y.start - 7, y.stop + 7), slice(x.start - 7, x.stop + 7))
    r["B8A"][alrededor], r["B12"][alrededor] = 0.08, 0.25  # quemado alrededor
    pon("dentro_quemado", B12=0.9, B11=0.3, B8A=0.15)
    fuego, fijo, s255 = np.zeros((n, n), bool), np.zeros((n, n), bool), np.zeros((n, n), bool)
    for k, sl in sitio.items():
        fuego[sl] = True
    fijo[sitio["foco_persistente"]] = True
    s255[sitio["semilla_255"]] = s255[sitio["artefacto_8bit"]] = True
    reparto = asignar(fuego, tipos(fuego, r, s255, fijo, np.ones((n, n), bool)))
    assert reparto == {k: (4 if k in sitio else 0) for k in reparto}, reparto
    fs = ["z/2025-08-10_S2A", "z/2025-08-10_S2B", "z/2025-08-13_S2B", "z/2025-08-15_S2C"]
    assert otra_fecha(fs[0], fs) == fs[2] and otra_fecha(fs[3], fs) == fs[0] and otra_fecha(fs[2], fs) == fs[0]
    assert escenarios({"cinco"}) == (1, 2, 3, 4) and escenarios({"bandas"}) == (3, 4)
    print("autocomprobación sintética OK")


if __name__ == "__main__":
    autocomprobacion()
    res = {"catalogo": {}, "filtros": {}, "escenas_sin_incendio": {}}
    for ev in EVENTOS:
        dom, t = no_descrito(ev), verdad(ev)
        for entrada in ENTRADAS:
            c = contexto(ev, entrada)
            gris = c.valid & ~t["domain"] & ~fuera_de_ems(c.escena)
            res["catalogo"].setdefault(ev, {})[entrada] = catalogo(c, dom, gris) | {
                "px_fuego": int(c.fuego.sum()), "px_dominio": int((c.fuego & t["domain"]).sum()),
                "px_dominio_no_descrito": int((c.fuego & dom).sum()), "px_zona_gris": int((c.fuego & gris).sum())}
            print(ev, entrada, json.dumps(res["catalogo"][ev][entrada], ensure_ascii=False), flush=True)
    res["filtros"] = medir(FILTROS, entradas=ENTRADAS + ENTRADAS_60)
    for ev, porentrada in res["filtros"].items():
        nombre, dom20 = EVENTOS[ev][0], no_descrito(ev)
        for entrada, m in porentrada.items():
            c = contexto(ev, entrada)
            dom = reducir(dom20, c.k)  # a 60 m, la máscara de 20 m en los centros de la malla reducida
            # zona gris que algún producto de EMS da como quemada: el fuego que un filtro quite ahí es casi seguro real
            gq = c.valid & ~verdad(ev, c.k)["domain"] & ~fuera_de_ems(nombre, k=c.k) & quemado_ems(nombre, c.k)
            for flt in [dict(nombre="base", f=lambda c: np.zeros(c.shape, bool))] + FILTROS:
                if flt["nombre"] in m:  # el fuego del dominio que EMS no describe y el de la zona gris quemada
                    queda = c.fuego & ~np.asarray(flt["f"](c), bool)
                    m[flt["nombre"]]["fuego"] |= {"px_no_descrito": int((queda & dom).sum()),
                                                  "px_gris_en_quemado_ems": int((queda & gq).sum())}
            for k, v in m.items():
                print(ev, entrada, k, json.dumps(v.get("fuego"), ensure_ascii=False), v.get("segundos", ""), flush=True)
    # los filtros recomendados no pierden llamas de EMS a 20 m (cifras de la línea base). A 60 m no se afirma: en el
    # jpg60 del 24 jul la semilla estricta pierde una de las 5 llamas que ve la regla (queda en resultados_fuego.json)
    for ev, llamas in (("24jul", "9/9"), ("26jul", "18/22")):
        for entrada, nombre in (("png", "combinado_e1"), ("png", "combinado_e2_e4"), ("bandas", "combinado_e3"),
                                ("bandas", "combinado_e4")):
            assert res["filtros"][ev][entrada][nombre]["fuego"]["llamas_40m"] == llamas, (ev, entrada, nombre)
    res["segundos_mediana"] = {e: cronometrar(contexto("24jul", e)) for e in ("bandas", "png", "png60", "jpg60")}
    print("segundos (mediana de 3, 24 jul):", res["segundos_mediana"], flush=True)
    contexto.cache_clear(), escena.cache_clear()
    for nombre in TRANQUILAS:
        for entrada in ENTRADAS + ENTRADAS_60:
            c = contexto(nombre, entrada)
            cat = catalogo(c) if c.k == 1 else {}  # identificar etiqueta con las bandas a 20 m
            res["escenas_sin_incendio"].setdefault(nombre, {})[entrada] = cat | {
                "filtros": fp_escena(c, fuera_de_ems(nombre, k=c.k))}
            print(nombre, entrada, json.dumps(res["escenas_sin_incendio"][nombre][entrada], ensure_ascii=False),
                  flush=True)
            contexto.cache_clear()
        escena.cache_clear(), fuera_de_ems.cache_clear()
    res["escenarios"] = {f["nombre"]: escenarios(f["necesita"]) for f in FILTROS}
    (AQUI / "resultados_fuego.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print("escrito", AQUI / "resultados_fuego.json")
