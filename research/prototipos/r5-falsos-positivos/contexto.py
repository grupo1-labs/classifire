# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "rasterio>=1.4", "shapely>=2", "pyproj", "scipy", "pillow>=10"]
# ///
"""R05, familia contexto: bordes, tamaño y reglas de contexto. No es un tipo físico de falso positivo, sino un juego
de herramientas que actúa sobre todos: unidad mínima, apertura y cierre, crecimiento desde semillas (histéresis),
conexión y cercanía al fuego activo, y forma. Todas funcionan con los dos PNG (escenario 1).

Uso (desde la raíz del repo; 15–25 min con la máquina compartida, empieza por la autocomprobación sintética):
    uv run research/prototipos/r5-falsos-positivos/contexto.py
Escribe resultados_contexto.json al lado.
"""

import json
import sys
from types import SimpleNamespace

import numpy as np
from PIL import Image
from pyproj import Transformer
from rasterio.transform import Affine
from scipy import ndimage as ndi

from cicatriz import bai  # el BAI de Chuvieco et al. (2002), el de componente_sin_carbon
from comun import (AQUI, DATOS, ENTRADAS, ENTRADAS_60, EVENTOS, GRANDE_HA, GRANDE_PX, S2, asignar, componentes, contexto,
                   escena, escenarios, evaluar, fuera_de_ems, medir, nbr, quemado_nbr, llamas_40m, r09_ref, verdad)

OCHO = np.ones((3, 3), bool)
# Semilla de la histéresis: NBR < −0,3 es ρ12 > 1,86·ρ8A, lo que dan el carbón y la ceniza y casi ningún suelo.
# Sale de escenas sin el incendio (SIN_FUEGO: en ellas lo pasa ~0,1 % de los píxeles), no de EMS.
SEMILLA_NBR = -0.3
SIN_FUEGO = ("sierra-oeste-2026/2026-07-16_S2A", "sierra-oeste-2026/2026-07-16_S2B", "tres-cantos-2025/2025-08-10_S2A",
             "tres-cantos-2025/2025-08-10_S2B")
# Las distancias van en metros: 250 px son 5 km a 20 m, pero 15 km en la descarga por defecto a 60 m (png60, jpg60),
# donde la cercanía en px ya casi no poda. En el escenario 1 sin escala hay que estimar el píxel (R07, R12 §7).
CERCA_M = 40  # la tolerancia de llamas y frentes (metodologia-operativa.md §3.5): "toca el frente"
# 5 km: el menor radio que no sube la omisión el 26 jul (cicatriz de varios días; con 3 km sube 0,005), ajustado con
# EMS ese día. El 24 jul no lo discrimina: la omisión ya no cambia desde 3 km. Ver barridos_bandas y sensibilidad.
LEJOS_M = 5000
# Un trozo del evento que ancla la cercanía: un componente de ≥ 30 ha (lo menor que cartografía EFFIS con MODIS,
# metodologia-operativa.md §1.3) con carbón como el del mayor (la mitad de sus píxeles con BAI ≥ 0,3 × la mediana del
# mayor: el criterio de cicatriz.sin_carbon, con el mayor de referencia porque sin llamas no hay frente).
EVENTO_HA = 30
REL_CARBON = 0.3
FUEGO_MIN_PX = 4  # quita los grupos de 2–3 px, los más pequeños que deja la regla del benchmark
SUBTIPOS = {"quemado": ("borde", "pequeno", "grande_unido", "grande_aislado"), "fuego": ("fuego_pequeno", "fuego_grande")}


def pequenos(m, minimo=GRANDE_PX):
    """Componentes de m (8-vecindad) con menos de `minimo` px."""
    lab, _, tam = componentes(m)
    return np.r_[False, tam < minimo][lab]


def sin_semilla(m, semilla):
    """Componentes de m que no tocan ninguna semilla: lo que quita crecer desde las semillas dentro de m."""
    lab, n, _ = componentes(m)
    con = np.zeros(n + 1, bool)
    con[lab[semilla & m]] = True
    con[0] = False
    return m & ~con[lab]


def lejos_de(m, ancla, d_px):
    """Componentes de m sin ningún píxel a ≤ d_px de ancla. Sin ancla no se puede aplicar y no quita nada."""
    return sin_semilla(m, ndi.distance_transform_edt(~ancla) <= d_px) if ancla.any() else np.zeros_like(m)


def mayor(m):
    """El componente más grande de m."""
    lab, n, tam = componentes(m)
    return lab == 1 + int(np.argmax(tam)) if n else np.zeros_like(m)


def ancla_mayor(c):
    """El ancla de antes: el fuego activo más el mayor componente quemado. Sin llamas falla: el 8 ago la cicatriz sale
    en trozos a 1–23 km unos de otros y la cercanía se comía 13.196 de las 32.067 ha de AOI03_DEL_M4."""
    return c.fuego | mayor(c.quemado)


def ancla(c, ha=EVENTO_HA, rel=REL_CARBON):
    """El evento: el fuego activo, el mayor componente quemado y los trozos de ≥ ha con carbón (la mitad de sus píxeles
    con BAI ≥ rel × la mediana del mayor). Ninguno basta solo: el 26 jul la cuarta parte de lo quemado no toca el fuego,
    el 24 jul hay frentes lejos de la cicatriz mayor y sin llamas la cicatriz se trocea. El carbón deja fuera los pastos
    agostados grandes (mediana de BAI 32–60 frente a ≥ 99 en los trozos de la cicatriz), que anclarían su entorno."""
    lab, n, tam = componentes(c.quemado)
    if not n:
        return c.fuego.copy()
    may = lab == 1 + int(np.argmax(tam))
    b = bai(c.b)
    carbon = ndi.mean(b >= rel * np.median(b[may]), lab, np.arange(1, n + 1)) >= 0.5
    return c.fuego | may | np.r_[False, carbon & (tam >= ha * 1e4 / abs(c.T.a) ** 2)][lab]


def delgados(m, minimo=GRANDE_PX):
    """Componentes de ≥ minimo px sin un núcleo de 3×3 (≤ 2 px de ancho en todo su recorrido): carreteras, orillas,
    lindes. Los pequeños se dejan al filtro de tamaño para medir la forma aparte."""
    return sin_semilla(m, ndi.binary_erosion(m, OCHO)) & ~pequenos(m, minimo)


def fuego_aislado(c, minimo=GRANDE_PX):
    """Fuego cuyo componente de quemado ∪ fuego tiene menos de `minimo` px quemados que no son fuego: un frente
    real deja área quemada detrás; un tejado o una antorcha, no."""
    lab, n, _ = componentes(c.quemado | c.fuego)
    resto = np.bincount(lab[c.quemado & ~c.fuego], minlength=n + 1)
    return c.fuego & (resto[lab] < minimo)


def px(c, metros):
    """Una distancia en metros, en px de la malla de c (20 m con bandas, png y jpg90; 60 m con png60 y jpg60)."""
    return metros / abs(c.T.a)


def cercania(c, metros=LEJOS_M):
    """Lo que quita la cercanía al evento: los componentes quemados a más de `metros` del ancla."""
    return lejos_de(c.quemado, ancla(c), px(c, metros))


def histeresis(c, semilla=SEMILLA_NBR):
    """Lo que quita la histéresis: los componentes quemados sin ningún píxel de NBR < semilla."""
    return sin_semilla(c.quemado, nbr(c.b) < semilla)


def cierre(m, c):
    """m más su cierre de 3×3 (rellena huecos de 1–2 px: 60 m a 20 m y 180 m a 60 m), dentro de los válidos."""
    return (m | ndi.binary_closing(m, OCHO)) & c.valid


def cadena(c, semilla=SEMILLA_NBR, metros=LEJOS_M):
    """El detector nuevo entero: histéresis, cercanía y cierre de 3×3."""
    return cierre(c.quemado & ~histeresis(c, semilla) & ~cercania(c, metros), c)


def semillas(c):
    """Semillas de la regla del benchmark (y B12 = 255 en el escenario 1): su tamiz de 2 px quita las que van solas."""
    s = (c.b["B12"] >= 0.35) & (c.b["B12"] >= 4 * c.b["B8A"])
    return s | c.extra.b12_255 if c.extra is not None else s


Q, F = dict(aplica="quemado", necesita={"cinco"}), dict(aplica="fuego", necesita={"cinco"})
FILTROS = [
    dict(Q, nombre="tamano_14px", f=lambda c: pequenos(c.quemado)),
    dict(Q, nombre="tamano_0,56ha", f=lambda c: pequenos(c.quemado, GRANDE_HA * 1e4 / abs(c.T.a) ** 2)),  # 1,6 px a 60 m
    dict(Q, nombre="apertura_3x3", f=lambda c: c.quemado & ~ndi.binary_opening(c.quemado, OCHO)),
    dict(Q, nombre="histeresis_nbr", f=histeresis),
    dict(Q, nombre="conexion_fuego", f=lambda c: lejos_de(c.quemado, c.fuego, px(c, CERCA_M))),
    dict(Q, nombre="cercania_evento", f=cercania),
    dict(Q, nombre="forma_delgada", f=lambda c: delgados(c.quemado)),
    dict(Q, nombre="histeresis_y_cercania", f=lambda c: histeresis(c) | cercania(c)),
    # sustituye=True: f da el detector nuevo entero (comun.medir), para lo que añade píxeles
    dict(Q, nombre="cierre_3x3", sustituye=True, f=lambda c: cierre(c.quemado, c)),
    dict(Q, nombre="apertura_y_cierre_3x3", sustituye=True, f=lambda c: cierre(ndi.binary_opening(c.quemado, OCHO), c)),
    dict(Q, nombre="cercania_y_cierre", sustituye=True, f=lambda c: cierre(c.quemado & ~cercania(c), c)),
    dict(Q, nombre="histeresis_cercania_y_cierre", sustituye=True, f=cadena),
    dict(F, nombre="fuego_tamano_4px", f=lambda c: pequenos(c.fuego, FUEGO_MIN_PX)),
    dict(F, nombre="fuego_sin_quemado", f=fuego_aislado),
    dict(F, nombre="fuego_lejos", f=lambda c: lejos_de(c.fuego, mayor(c.quemado), px(c, LEJOS_M))),
    dict(F, nombre="fuego_sin_minimo_2px", sustituye=True, f=lambda c: c.fuego | semillas(c) & c.valid),
]
# Los umbrales de los filtros recomendados a ±20 %, la cercanía en px como estaba (a 60 m, 250 px son 15 km) y con el
# ancla de antes (fuego ∪ mayor)
SENSIBILIDAD = [
    dict(Q, nombre="cercania_evento_4km", f=lambda c: cercania(c, 4000)),
    dict(Q, nombre="cercania_evento_6km", f=lambda c: cercania(c, 6000)),
    dict(Q, nombre="cercania_evento_250px", f=lambda c: lejos_de(c.quemado, ancla(c), 250)),
    dict(Q, nombre="cercania_evento_ancla_mayor", f=lambda c: lejos_de(c.quemado, ancla_mayor(c), px(c, LEJOS_M))),
    *(dict(Q, nombre=f"cercania_evento_ancla_{h}ha", f=lambda c, h=h: lejos_de(c.quemado, ancla(c, ha=h), px(c, LEJOS_M)))
      for h in (24, 36)),
    *(dict(Q, nombre=f"cercania_evento_carbon_{r:g}".replace(".", ","),
           f=lambda c, r=r: lejos_de(c.quemado, ancla(c, rel=r), px(c, LEJOS_M))) for r in (0.24, 0.36)),
    dict(Q, nombre="histeresis_nbr_-0.24", f=lambda c: histeresis(c, -0.24)),
    dict(Q, nombre="histeresis_nbr_-0.36", f=lambda c: histeresis(c, -0.36)),
    dict(Q, nombre="cadena_4km", sustituye=True, f=lambda c: cadena(c, metros=4000)),
    dict(Q, nombre="cadena_6km", sustituye=True, f=lambda c: cadena(c, metros=6000)),
    dict(Q, nombre="cadena_semilla_-0.24", sustituye=True, f=lambda c: cadena(c, -0.24)),
    dict(Q, nombre="cadena_semilla_-0.36", sustituye=True, f=lambda c: cadena(c, -0.36)),
    dict(Q, nombre="cadena_250px", sustituye=True,
         f=lambda c: cierre(c.quemado & ~histeresis(c) & ~lejos_de(c.quemado, ancla(c), 250), c)),
]


def identificar(c):
    """Subtipos del catálogo en la malla de c. Solo etiqueta: el borde y la unión con lo quemado de verdad salen de EMS.
    borde: a ≤ 1,5 px del quemado de EMS (resolución: EMS dibuja a 10 m y nosotros a 20 m); pequeno: componente del
    detector de < 14 px (0,56 ha, la unidad mínima de EMS); grande_unido: componente grande que también tiene área
    quemada de EMS; grande_aislado: el resto. En el fuego, componentes de 2–3 px frente a los de ≥ 4 px."""
    ref = verdad(c.clave)["burned"] if c.clave in EVENTOS else np.zeros(c.shape, bool)
    lab, n, tam = componentes(c.quemado)
    con_ref = np.zeros(n + 1, bool)
    con_ref[lab[c.quemado & ref]] = True
    con_ref[0] = False
    grande = np.r_[False, tam >= GRANDE_PX][lab]
    flab, _, ftam = componentes(c.fuego)
    return {"borde": ~ref & (ndi.distance_transform_edt(~ref) <= 1.5) if ref.any() else np.zeros(c.shape, bool),
            "pequeno": c.quemado & ~grande, "grande_unido": grande & con_ref[lab], "grande_aislado": grande & ~con_ref[lab],
            "fuego_pequeno": np.r_[False, ftam < FUEGO_MIN_PX][flab], "fuego_grande": np.r_[False, ftam >= FUEGO_MIN_PX][flab]}


def catalogo(claves=tuple(EVENTOS), entradas=("bandas", "png", "jpg90")):
    """Reparte en ha los falsos positivos de cada evento y entrada entre los subtipos, dentro del dominio de EMS y fuera
    de EMS. En el fuego, los del dominio son los que caen a > 100 m del quemado de EMS (un frente toca lo quemado)."""
    out = {}
    for ev in claves:
        t = verdad(ev)
        fuera, ha, ref = fuera_de_ems(EVENTOS[ev][0]), t["px_m"] ** 2 / 1e4, t["burned"]
        lejos_ref = ndi.distance_transform_edt(~ref) > 5
        borde_dentro = ref & (ndi.distance_transform_edt(ref) <= 1.5)
        for entrada in entradas:
            c = contexto(ev, entrada)
            tipos = identificar(c)
            fp = {"quemado": {"dominio": c.quemado & t["domain"] & ~ref, "fuera": c.quemado & fuera},
                  "fuego": {"dominio": c.fuego & t["domain"] & lejos_ref, "fuera": c.fuego & fuera}}
            r = {det: {zona: {k: round(v * ha, 2) for k, v in asignar(m, {s: tipos[s] for s in SUBTIPOS[det]}).items()}
                       for zona, m in zonas.items()} for det, zonas in fp.items()}
            fn = ~c.quemado & t["domain"] & ref  # para comparar: si el borde fuera sesgo y no resolución, no cuadraría
            r["fn_dominio"] = {"borde": round(float((fn & borde_dentro).sum() * ha), 1), "total": round(float(fn.sum() * ha), 1)}
            out.setdefault(ev, {})[entrada] = r
    return out


def ejemplos(ev="24jul", n=2):
    """Centro (lat, lon) de los mayores falsos positivos de cada subtipo, para mirarlos en el mapa: el borde y lo unido
    dentro del dominio de EMS, el resto fuera de EMS. El fuego sale del PNG, porque con las bandas no hay fuera de EMS."""
    t, fuera, out = verdad(ev), fuera_de_ems(EVENTOS[ev][0]), {}
    dominio = t["domain"] & ~t["burned"]
    for entrada, det in (("bandas", "quemado"), ("png", "fuego")):
        c = contexto(ev, entrada)
        a_geo = Transformer.from_crs(c.crs, "EPSG:4326", always_xy=True)
        tipos = identificar(c)
        for s in SUBTIPOS[det]:
            lab, k, tam = componentes(getattr(c, det) & tipos[s] & (dominio if s in ("borde", "grande_unido") else fuera))
            ids = 1 + np.argsort(tam)[::-1][:n]
            centros = ndi.center_of_mass(lab > 0, lab, ids) if k else []
            out[s] = [dict(zip(("lon", "lat"), np.round(a_geo.transform(*(c.T * (cc + 0.5, f + 0.5))), 4).tolist()),
                           px=int(tam[i - 1]), entrada=entrada) for (f, cc), i in zip(centros, ids)]
    return out


def evaluar_en(t, fuera, quemado=None, fuego=None):
    """evaluar() de comun en otra malla (la de un caso o una escena reducida), con las mismas claves."""
    ha, out = t["px_m"] ** 2 / 1e4, {}
    if quemado is not None:
        _, n, _ = componentes(quemado & fuera)
        out["quemado"] = {k: round(float(v), 4) for k, v in r09_ref.burned_area_metrics(quemado, t).items()} | {
            "iou_sin_borde": round(float(r09_ref.burned_area_metrics(quemado, t, buffer_px=1)["iou"]), 4),
            "fp_fuera_ha": round(float((quemado & fuera).sum() * ha), 1), "fp_fuera_componentes": int(n)}
    if fuego is not None:
        h, a = r09_ref.hotspot_metrics(fuego, t), r09_ref.active_front_metrics(fuego, t)
        _, n, _ = componentes(fuego & fuera)
        out["fuego"] = {"px": int(fuego.sum()), "llamas_40m": llamas_40m(h),
                        "frente_40m": round(float(a.get("completeness", {}).get(40, float("nan"))), 3), "fp_fuera_px": int((fuego & fuera).sum()),
                        "fp_fuera_componentes": int(n)}
    return out


def muestrear(m, T, T2, shape):
    """Máscara m (malla T) en la malla T2 por vecino más próximo, mirando el centro de cada píxel de T2."""
    A = ~T * T2
    f = np.floor(A.e * (np.arange(shape[0]) + 0.5) + A.f).astype(int)
    c = np.floor(A.a * (np.arange(shape[1]) + 0.5) + A.c).astype(int)
    ok = (f >= 0) & (f < m.shape[0]), (c >= 0) & (c < m.shape[1])
    return m[np.clip(f, 0, m.shape[0] - 1)][:, np.clip(c, 0, m.shape[1] - 1)] & ok[0][:, None] & ok[1][None, :]


def _png_lineal(caso):
    """NBR < −0,1 desde el SWIR lineal ×2,5 de un caso de prueba, y sus píxeles con dato."""
    sw = np.asarray(Image.open(caso / "swir.png").convert("RGB"))
    valid = sw.any(axis=-1)
    return quemado_nbr({"B12": sw[..., 0] / 255 / 2.5, "B8A": sw[..., 1] / 255 / 2.5}) & valid, valid


def _tamanos(q, umbrales, evalua):
    """Métricas del área quemada sin los componentes de menos de cada umbral (px), y los px que quita."""
    return {k: evalua(q & ~quita)["quemado"] | {"px_quitados": int((q & quita).sum())}
            for k, quita in {k: pequenos(q, u) for k, u in umbrales.items()}.items()}


def escala():
    """Qué pasa con la unidad mínima en px si el píxel no mide 20 m: el caso recorte-reescalado (24,2 m) y el True Color
    de tamanos-distintos (10 m). La descarga por defecto a 60 m (png60, jpg60) está en filtros, medida con comun."""
    out, casos = {}, DATOS / "casos/sierra-oeste-2026-07-24"
    nombre, productos = EVENTOS["24jul"]
    e, fuera = escena(nombre), fuera_de_ems(nombre)
    # recorte-reescalado: PNG lineal ×2,5 recortado y reescalado a 1920×1274 (24,167 m/px)
    q, valid = _png_lineal(casos / "recorte-reescalado")
    T, _, shape = r09_ref.case_grid(casos / "recorte-reescalado")
    t, fu = r09_ref.ems_ground_truth(casos / "recorte-reescalado", list(productos), valid), muestrear(fuera, e.T, T, shape)
    out["24jul_recorte_reescalado_24m"] = _tamanos(q, {"sin_filtro": 0, "14px": GRANDE_PX, "0,56ha": 0.56 / (t["px_m"] ** 2 / 1e4)},
                                                   lambda m: evaluar_en(t, fu, m))
    # tamanos-distintos: SWIR a 20 m y True Color a 10 m. Contar 14 px en la malla del True Color son 3,5 px del SWIR
    q, _ = _png_lineal(casos / "tamanos-distintos")
    px_tc = (Image.open(casos / "tamanos-distintos/true_color.png").size[0] / e.shape[1]) ** 2  # px de 10 m por px de 20 m
    out["24jul_tamanos_distintos"] = _tamanos(q, {"sin_filtro": 0, "14px_swir_20m": GRANDE_PX, "14px_tc_10m": GRANDE_PX / px_tc},
                                              lambda m: evaluar("24jul", quemado=m))
    return out


def barridos(claves=tuple(EVENTOS), entrada="bandas"):
    """Curvas de los umbrales: tamaño mínimo, semilla de NBR y distancia al ancla (fuego activo ∪ mayor componente)."""
    claves_metricas = ("iou", "ce", "oe", "iou_sin_borde", "area_err_pct", "fp_fuera_ha", "fp_fuera_componentes")
    out = {}
    for ev in claves:
        c = contexto(ev, entrada)
        q, n, d = c.quemado, nbr(c.b), ndi.distance_transform_edt(~ancla(c))
        curvas = {"tamano_px": {m: pequenos(q, m) for m in (4, 9, 14, 25, 50, 125)},
                  "semilla_nbr": {s: sin_semilla(q, n < s) for s in (-0.15, -0.2, -0.25, -0.3, -0.35, -0.4, -0.5)},
                  "distancia_ancla_px": {k: sin_semilla(q, d <= k) for k in (2, 25, 50, 100, 150, 250, 500)}}
        for nombre, curva in curvas.items():
            for k, quita in curva.items():
                m = evaluar(ev, quemado=q & ~quita)["quemado"]
                out.setdefault(ev, {}).setdefault(nombre, {})[str(k)] = {x: m[x] for x in claves_metricas} | {
                    "px_quitados": int((q & quita).sum())}
    return out


def semilla_sin_fuego():
    """Percentiles del NBR (bandas) en escenas sin el incendio: el origen de SEMILLA_NBR, sin mirar EMS."""
    out = {}
    for nombre in SIN_FUEGO:
        e = escena(nombre)
        n = nbr(e.r)[e.valid]
        out[nombre] = {"p0.1": round(float(np.percentile(n, 0.1)), 3), "p1": round(float(np.percentile(n, 1)), 3),
                       "frac_bajo_semilla": round(float(np.mean(n < SEMILLA_NBR)), 5)}
    escena.cache_clear()
    return out


def _autocomprobacion():
    z = np.zeros((12, 12), bool)
    m = z.copy()
    m[1:5, 1:5] = True  # 16 px: grande con núcleo
    m[8, 1:10] = True  # línea de 9 px
    m[10, 10] = True  # 1 px
    assert pequenos(m).sum() == 10 and pequenos(m, 2).sum() == 1
    s = z.copy()
    s[2, 2] = True
    assert (sin_semilla(m, s) == (m & ~(np.arange(12)[:, None] < 6))).all()  # solo sobrevive el bloque con semilla
    assert lejos_de(m, z, 3).sum() == 0  # sin ancla no se quita nada
    a = z.copy()
    a[10, 11] = True
    assert lejos_de(m, a, 1).sum() == 25 and lejos_de(m, a, 20).sum() == 0
    assert mayor(m).sum() == 16 and not mayor(z).any()
    larga, bloque = z.copy(), z.copy()
    larga[6:8, :], bloque[1:5, 1:5] = True, True  # 24 px de 2 px de ancho, delgada; el bloque de 4×4 tiene núcleo
    assert delgados(larga | bloque).sum() == 24
    T = Affine(20, 0, 0, 0, -20, 240)
    oscuro = {"B04": np.full(z.shape, 0.05, np.float32), "B8A": np.full(z.shape, 0.05, np.float32)}  # carbón
    c = SimpleNamespace(quemado=m, fuego=z.copy(), b=oscuro, T=T)
    c.fuego[1:3, 1:3] = True  # fuego sobre un bloque con 12 px quemados que no son fuego
    c.fuego[10, 10] = True  # fuego solo
    assert fuego_aislado(c).sum() == 5 and fuego_aislado(c, 12).sum() == 1
    # a 20 m ningún componente llega a EVENTO_HA: el ancla es el fuego más el mayor, como la de antes
    assert (ancla(c) == c.fuego | bloque).all() and (ancla_mayor(c) == ancla(c)).all()
    assert ancla(SimpleNamespace(quemado=m, fuego=z, b=oscuro, T=T)).sum() == 16
    assert not ancla(SimpleNamespace(quemado=z, fuego=z, b=oscuro, T=T)).any()  # sin quemado ni fuego, sin ancla
    # el mayor, más los trozos de ≥ EVENTO_HA con carbón; uno igual de grande sin carbón (pasto claro) no ancla
    g = np.zeros((40, 40), bool)
    g[1:11, 1:11], g[20:28, 1:9], g[20:28, 20:28], g[35:38, 35:38] = True, True, True, True  # 100, 64, 64 y 9 px
    b = {k: np.full(g.shape, 0.05, np.float32) for k in ("B04", "B8A")}
    b["B04"][20:28, 20:28], b["B8A"][20:28, 20:28] = 0.25, 0.30  # BAI 12,5 frente a 385 del carbón
    lado = float(np.sqrt(EVENTO_HA * 1e4 / 50))  # 50 px son EVENTO_HA
    c3 = SimpleNamespace(quemado=g, fuego=np.zeros_like(g), b=b, T=Affine(lado, 0, 0, 0, -lado, 0))
    esperado = np.zeros_like(g)
    esperado[1:11, 1:11], esperado[20:28, 1:9] = True, True
    assert (ancla(c3) == esperado).all() and ancla_mayor(c3).sum() == 100
    assert lejos_de(g, ancla(c3), 1).sum() == 64 + 9 and lejos_de(g, ancla_mayor(c3), 1).sum() == 64 * 2 + 9
    assert (muestrear(m, T, T * Affine.scale(3), (4, 4)) == m[1::3, 1::3]).all()  # = comun.reducir(m, 3)
    corrida = muestrear(m, T, T * Affine.translation(4, 0), (12, 12))
    assert (corrida[:, :8] == m[:, 4:]).all() and not corrida[:, 8:].any()  # fuera de la malla: falso
    assert px(SimpleNamespace(T=T), LEJOS_M) == 250 and px(SimpleNamespace(T=T * Affine.scale(3)), 6000) == 100
    h = z.copy()
    h[1:6, 1:6], h[3, 3] = True, False  # bloque de 5×5 con un hueco de 1 px
    assert cierre(h, SimpleNamespace(valid=~z)).sum() == 25 and not cierre(h, SimpleNamespace(valid=z)).any()


if __name__ == "__main__":
    _autocomprobacion()
    if not (S2 / EVENTOS["24jul"][0]).exists():
        sys.exit("autocomprobación OK (sin data/external: solo la parte sintética)")
    res = {"semilla_sin_fuego": semilla_sin_fuego()}
    print(json.dumps(res["semilla_sin_fuego"], ensure_ascii=False), flush=True)
    res["catalogo_ha"] = catalogo()
    res["ejemplos"] = {ev: ejemplos(ev) for ev in EVENTOS}
    print("catálogo hecho", flush=True)
    res["filtros"] = {}
    for ev in EVENTOS:  # un evento cada vez, vaciando las cachés al cambiar de evento
        res["filtros"][ev] = medir(FILTROS + SENSIBILIDAD, claves=(ev,), entradas=ENTRADAS + ENTRADAS_60)[ev]
        escena.cache_clear()
        contexto.cache_clear()
        print(ev, "filtros medidos", flush=True)
    res["barridos_bandas"] = barridos()
    print("barridos hechos", flush=True)
    res["escala"] = escala()
    res["escenarios"] = {f["nombre"]: list(escenarios(f["necesita"])) for f in FILTROS + SENSIBILIDAD}
    (AQUI / "resultados_contexto.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print("escrito", AQUI / "resultados_contexto.json")
