# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "rasterio>=1.4", "shapely>=2", "pyproj", "scipy", "pillow>=10"]
# ///
"""R05, la zona gris del 24 jul puntuada: lo válido que no es dominio de EMS ni fuera_de_ems, que ninguna métrica
puntúa. Construye una verdad aproximada del 24 jul para esa zona con las escenas locales (16, 21, 23 y 24 jul) y los
productos de EMS, la calibra en el dominio, donde M0 es verdad de la misma adquisición, y puntúa con ella cada paso
de las cadenas finales de cadena.py (quitándolo y poniéndolo) y las cadenas enteras en sus entradas.

Uso (desde la raíz del repo; ~11 min con la máquina compartida):
    uv run research/prototipos/r5-falsos-positivos/zona_gris.py             # verdad, puntuación y resultados_zona_gris.json
    uv run research/prototipos/r5-falsos-positivos/zona_gris.py --verdad    # solo la verdad y su calibración, sin escribir
    uv run research/prototipos/r5-falsos-positivos/zona_gris.py --resumir   # rehace los resúmenes del JSON, sin medir
La verdad usa EMS, pero solo evalúa: ningún paso de las cadenas la ve. Importa cadena.py (sus pasos, cadenas y
envoltorios) sin tocarlo. El 26 jul no se puntúa: ver dia_26jul.
"""

import json
import sys
import time
from functools import cache
from types import SimpleNamespace

import numpy as np
import rasterio
from scipy import ndimage as ndi

import cadena  # las cadenas finales, sus pasos y los envoltorios de las familias
import comun
import fuego
import humo
from comun import (AQUI, DESFASE, EVENTOS, S2, contexto, escena, evaluar, fuera_de_ems, nbr, previa, quemado_ems,
                   r09_ref, reducir, verdad)

EV = "24jul"
NOMBRE = EVENTOS[EV][0]
# Las pasadas de las 11:10 UTC solo cubren el 44 % este (eventos-madrid.md). R07 (georreferenciacion.md §3) mide que
# el 21 y el 23 jul caen sobre la previa a 3,2 y 0,6 m, así que se llevan a la malla del 24 jul como ella (DESFASE).
ESTE = {"21jul": "sierra-oeste-2026/2026-07-21_S2C", "23jul": "sierra-oeste-2026/2026-07-23_S2A"}
NUBE = (3, 8, 9, 10)  # SCL: sombra de nube, nubes y cirros
OCHO = np.ones((3, 3), bool)
# Umbrales de dNBR de la literatura, comprobados en el dominio (calibracion.barrido): ≥ 0,27 severidad moderada-baja y
# < 0,1 «sin quemar» (Key y Benson 2006: los que da la guía IWG-SEM de EMS y adopta EFFIS). NBR < −0,1: el de R09.
DNBR_QUEMADO, DNBR_SIN, NBR_BAJO = 0.27, 0.10, -0.1
BORDE_PX = 1.5  # como comun.borde: a ≤ 1,5 px de lo quemado de EMS es resolución (EMS dibuja a 10 m)
# Productos de EMS con fecha (source_v1.dbf): AOI02_DEL_M0 sale del S2 del 23 jul (10:57 UTC), antes del 24 jul;
# AOI02_DEL_M1 (WorldView-3, 25 jul 11:09) y AOI03_DEL_M1 (SPOT, 25 jul 10:28), después.
EMS_ANTES, EMS_DESPUES = ("AOI02_DEL_M0",), ("AOI02_DEL_M1", "AOI03_DEL_M1")
# Una clase se da a un grupo si en el dominio es así de pura frente a M0 (calibracion); si no, va a dudoso
PUREZA = 0.9

# Clases de la verdad, en el orden en que se reparten (cada píxel a la primera que lo cubre), con su grupo: quemado
# (ardió entre el 16 y el 24 jul a las 11:20 UTC), fp (no ardió en ese intervalo) o dudoso. «Señal» es la de _senal
# entre la previa y el 24 jul o el 23 jul; «sin cambio», dNBR(16→24) < 0,1.
CLASES = [
    ("sin_previa", "dudoso", "ni el 16 jul ni el 21 jul (solo el este) tienen dato despejado: no hay dNBR"),
    ("previo_en_ems", "fp", "NBR < −0,1 ya en la previa y dentro de quemado_ems: El Barraco y las cicatrices que EMS "
                           "absorbe después. Es quemado de verdad, pero no de este incendio"),
    ("previo_fuera_de_ems", "fp", "NBR < −0,1 ya en la previa, fuera de quemado_ems: cicatrices, suelo y urbano"),
    ("borde_de_lo_quemado", "dudoso", "lo que sería quemado (las dos clases siguientes) pero toca, en 8-vecindad, algo "
                                      "sin señal o fuera de quemado_ems: el borde de 20 m, donde M0 y los productos "
                                      "posteriores no coinciden (su pureza, en calibracion)"),
    ("quemado_ems_23jul", "quemado", "AOI02_DEL_M0 lo da como quemado con el S2 del 23 jul (10:57 UTC)"),
    ("quemado_dnbr", "quemado", "en quemado_ems, con señal, y sin que M1 (25 jul) lo dé por analizado y sin quemar"),
    ("conflicto_25jul", "dudoso", "en quemado_ems, con señal, pero M1 (25 jul) lo analizó y lo da sin quemar"),
    ("borde_de_ems", "dudoso", "con señal, fuera de quemado_ems y a ≤ 1,5 px de él: resolución, como comun.borde (EMS "
                               "dibuja a 10 m)"),
    ("senal_lejos_de_ems", "dudoso", "con señal, fuera del quemado de EMS sin M0 y lejos de él; la calibración "
                                     "contra M0 no permite darlo por falso positivo"),
    ("nunca_quemado", "fp", "fuera de quemado_ems y sin señal"),
    ("quemado_despues", "fp", "en quemado_ems, sin señal y sin cambio el 24 jul fuera del humo denso y de su sombra, o "
                              "que M1 (25 jul) analizó y da sin quemar: ardió después"),
    ("cambio_moderado", "dudoso", "en quemado_ems, sin señal y con 0,1 ≤ dNBR < 0,27"),
    ("sin_cambio_bajo_humo", "dudoso", "en quemado_ems y sin cambio, pero bajo humo denso o su sombra el 24 jul, donde "
                                       "el humo puede esconder lo quemado; M1 no lo da sin quemar"),
]
NOMBRES = [n for n, _, _ in CLASES]
GRUPO = {n: g for n, g, _ in CLASES}
GRUPOS = ("quemado", "fp", "dudoso")
# Clases cuyo grupo no sale de la pureza en el dominio: sin previa no hay prueba, AOI02_DEL_M0 no cae en el dominio y
# el humo del dominio es el que EMS sí analizó (el denso de la zona gris es el que M0 dejó sin analizar).
# La unión de EMS excluye M0 tanto aquí como en la zona gris, para no filtrar la respuesta hacia las clases.
SIN_PUREZA = {"sin_previa", "quemado_ems_23jul", "sin_cambio_bajo_humo"}
# Pasos que señaló la crítica de completitud (las dos semillas son la misma semilla en las cadenas 1 y 2)
SENALADOS = ("cierre_40m", "cercania_evento", "suelo_claro_sin_fuego", "componente_sin_carbon",
             "roteta_sin_focos_sin_fuego", "semilla_255_b8a", "semilla_255_b8a_salvo_jpeg_grueso",
             # las versiones de suelo_claro, ahora alternativas de las cadenas 2 y 3, y el dNBR solo
             "dnbr_o_suelo_claro_sin_fuego", "suelo_claro_o_swir1_sin_fuego")
SENALADOS += ("dnbr_bajo",)
FUENTES = {
    "previa": "16 jul S2A (comun.previa, alineada con R07: el 24 jul está 0,7 px al sur); donde está nublada (SCL 3, "
              "8, 9 y 10) o sin dato, el 21 jul S2C, que solo cubre el este",
    "24jul": "la escena del evento (bandas): NBR y dNBR desde la previa, y el humo denso y su sombra de "
             "humo._etiquetas (familia humo, con la previa)",
    "23jul": "23 jul S2A (solo el este; 23–58 % de nubes, quitadas con su SCL): la misma señal entre la previa y el 23 "
             "jul, porque lo quemado el 23 jul seguía quemado el 24",
    "ems_antes": "AOI02_DEL_M0 (S2 23 jul, 10:57 UTC): quemado antes del 24 jul",
    "ems_despues": "AOI02_DEL_M1 (WorldView-3, 25 jul) y AOI03_DEL_M1 (SPOT, 25 jul): lo que analizan y dan sin "
                   "quemar el 25 jul no estaba quemado el 24 (lo quemado solo crece)",
    "quemado_ems": "Unión de observedEventA de EMSR900 excluyendo AOI03_DEL_M0 (regla del centro); misma construcción "
                   "en dominio y zona gris. M0 solo se usa como respuesta para calibrar, nunca como entrada de las clases",
    "calibracion": "M0 (AOI03_DEL_M0, S2 24 jul) en su dominio: la verdad de la misma adquisición con la que se mide la "
                   "pureza de cada clase",
}
COMO = (
    "Zona gris: la de comun.evaluar (válido, sin el dominio de M0 ni fuera_de_ems), en la malla del 24 jul; a 60 m, su "
    "píxel central de cada 3×3 (reducir), como las entradas *60, con 0,36 ha por píxel. Cada máscara se reparte por "
    "clase y grupo de la verdad (quemado, fp, dudoso). Una diferencia de «antes» a «después» da lo quitado (estaba "
    "antes y ya no) y lo añadido, en ha, por grupo y por clase (por_clase: [quitado, añadido]); el fuego de la zona gris "
    "quitado y añadido en px, real (a ≤ 1 px de la regla con bandas) o falso; y la diferencia de las métricas del "
    "dominio y de fuera de EMS (cadena.diferencia, después − antes: IoU, CE, OE, FP fuera, llamas). Cadenas: sus dos "
    "filas frente al ingenuo y el cierre frente a la fila de los filtros. Cada paso, de «sin él» a «con él»: "
    "quitándolo de la fila de los filtros (la cadena sin el cierre, que tapa parte de lo que quitan) y de la cadena "
    "entera; poniéndolo en su sitio (tras los pasos anteriores; la suma de todos es el cambio de la cadena entera) y "
    "solo sobre el ingenuo (como lo midió su familia). Los pasos de fuego solo cambian el área quemada a través de los "
    "que miran el fuego (cercanía, componente_sin_carbon y los «_sin_fuego»): poniéndolos, su efecto en el área es 0.")


# ---------------------------------------------------------------- verdad aproximada

def _otra(nombre):
    """NBR de otra fecha en la malla del 24 jul y dónde vale (dato y sin nube en su SCL). Solo lee B8A, B12 y SCL."""
    with rasterio.open(S2 / nombre / "bandas.tif") as s:
        d = {n: s.read(i) for i, n in enumerate(s.descriptions, 1) if n in ("B8A", "B12", "SCL")}
    e = escena(NOMBRE)
    x = SimpleNamespace(nombre=nombre, r={b: d[b].astype(np.float32) / 10000 for b in ("B8A", "B12")}, scl=d["SCL"],
                        valid=(d["B8A"] > 0) & (d["B12"] > 0), T=e.T, crs=e.crs, shape=e.shape)
    x = comun._llevar(x, *DESFASE[EV])
    return nbr(x.r), x.valid & ~np.isin(x.scl, NUBE)


def _senal(pre, post, ok):
    """Señal de quemado entre dos fechas: dNBR ≥ 0,27, o NBR < −0,1 con dNBR ≥ 0,1."""
    d = pre - post
    return ok & ((d >= DNBR_QUEMADO) | ((post < NBR_BAJO) & (d >= DNBR_SIN)))


def _sin_m0(archivos):
    return [p for p in archivos if p.parent.name != "AOI03_DEL_M0"]


@cache
def quemado_ems_sin_m0():
    """La unión de comun._ems_raster con las mismas geometrías, malla y regla del centro, excluyendo M0.
    No cambia comun.EMS ni sus cachés: M0 solo queda en la referencia de calibracion()."""
    e = escena(NOMBRE)
    archivos = _sin_m0(sorted(comun.EMS.glob("*/*_observedEventA_v1.json")))
    assert archivos and all(p.parent.name != "AOI03_DEL_M0" for p in archivos)
    gs = [comun.shapely.geometry.shape(x["geometry"]) for p in archivos
          for x in json.loads(p.read_text())["features"] if x.get("geometry")]
    fwd = comun.Transformer.from_crs("OGC:CRS84", e.crs, always_xy=True)
    gs = comun.shapely.transform(np.array(gs, dtype=object),
                                lambda xy: np.column_stack(fwd.transform(xy[:, 0], xy[:, 1])))
    return comun.rasterize(list(gs), e.shape, transform=e.T, all_touched=False, dtype="uint8").astype(bool)


@cache
def pruebas():
    """Lo que dice cada fuente de cada píxel del 24 jul, en su malla nativa. La previa es la de comun (16 jul S2A,
    alineada con R07) y, donde está nublada o sin dato, el 21 jul (solo el este)."""
    e, p = escena(NOMBRE), previa(EV)
    ok16 = p.valid & ~np.isin(p.scl, NUBE)
    n21, ok21 = _otra(ESTE["21jul"])
    n23, ok23 = _otra(ESTE["23jul"])
    pre = np.where(ok16, nbr(p.r), n21)
    ok_pre = (ok16 | ok21) & e.valid
    n24 = nbr(e.r)
    et = humo._etiquetas(EV)  # humo denso y su sombra el 24 jul, con la previa (familia humo)
    antes = r09_ref.ems_ground_truth(S2 / NOMBRE, list(EMS_ANTES), e.valid)["burned"]
    despues = [r09_ref.ems_ground_truth(S2 / NOMBRE, [x], e.valid) for x in EMS_DESPUES]
    qe = quemado_ems_sin_m0()
    p24, p23 = _senal(pre, n24, ok_pre), _senal(pre, n23, ok_pre & ok23)
    con = p24 | p23 | antes
    borde = (con & ~ndi.binary_erosion(con, OCHO, border_value=1)) | (qe & ~ndi.binary_erosion(qe, OCHO, border_value=1))
    return SimpleNamespace(
        ok_pre=ok_pre, previo=ok_pre & (pre < NBR_BAJO), qe=qe, cerca_qe=ndi.distance_transform_edt(~qe) <= BORDE_PX,
        borde=borde, p24=p24, p23=p23, sin_cambio=ok_pre & (pre - n24 < DNBR_SIN),
        humo=et["humo_denso"] | et["sombra_humo"], ems_23jul=antes,
        sin_quemar_25jul=np.logical_or.reduce([g["domain"] & ~g["burned"] for g in despues]),
        quemado_25jul=np.logical_or.reduce([g["burned"] for g in despues]),
        dnbr=np.where(ok_pre, pre - n24, np.nan).astype(np.float32), n24=n24, ok16=ok16, ok21=ok21)


def tipos(x):
    """Las clases de CLASES como máscaras sobre las pruebas x (se solapan; clases() las hace exclusivas en su orden)."""
    senal = x.p24 | x.p23
    quemado = x.ems_23jul | (x.qe & senal & ~x.sin_quemar_25jul)
    return {"sin_previa": ~x.ok_pre, "previo_en_ems": x.previo & x.qe, "previo_fuera_de_ems": x.previo,
            "borde_de_lo_quemado": quemado & x.borde,
            "quemado_ems_23jul": x.ems_23jul, "quemado_dnbr": x.qe & senal & ~x.sin_quemar_25jul,
            "conflicto_25jul": x.qe & senal, "borde_de_ems": senal & x.cerca_qe, "senal_lejos_de_ems": senal,
            "nunca_quemado": ~x.qe, "quemado_despues": (x.sin_cambio & ~x.humo) | x.sin_quemar_25jul,
            "cambio_moderado": ~x.sin_cambio, "sin_cambio_bajo_humo": np.ones_like(x.qe)}


def clases(zona, x=None):
    """Mapa uint8 con el código de su clase (1 + índice en CLASES) en los píxeles de zona y 0 fuera."""
    t, resto, out = tipos(pruebas() if x is None else x), np.asarray(zona, bool).copy(), np.zeros(zona.shape, np.uint8)
    assert list(t) == NOMBRES
    for i, n in enumerate(NOMBRES, 1):
        m = resto & t[n]
        out[m] = i
        resto &= ~m
    assert not resto.any(), "cada píxel de la zona tiene clase"
    return out


@cache
def zona_gris(k=1):
    """La zona gris de comun.evaluar en la malla del 24 jul reducida k veces: válido, sin dominio ni fuera_de_ems."""
    if k > 1:
        return reducir(zona_gris(), k)
    return escena(NOMBRE).valid & ~verdad(EV)["domain"] & ~fuera_de_ems(NOMBRE)


@cache
def verdad_gris(k=1):
    """Las clases de la zona gris; con k = 3, las del píxel central de cada 3×3, como las entradas *60."""
    return reducir(verdad_gris(), k) if k > 1 else clases(zona_gris())


@cache
def verdad_dominio(k=1):
    """Las clases en el dominio del 24 jul y M0 (k = 3: el píxel central de cada 3×3): para validar la verdad justo en
    los píxeles que cada paso toca dentro del dominio, donde M0 es verdad de la misma adquisición."""
    if k > 1:
        return tuple(reducir(a, k) for a in verdad_dominio())
    t = verdad(EV)
    return clases(t["domain"]), t["burned"]


@cache
def quemado_25jul(k=1):
    """Lo que M1 (AOI02_DEL_M1 y AOI03_DEL_M1, 25 jul) da como quemado."""
    return reducir(pruebas().quemado_25jul, k)


@cache
def fuego_real(k=1):
    """Fuego real: a ≤ 1 px de la regla con las bandas completas (lo que fuego.tipos no da como solo de 8 bits)."""
    return reducir(fuego_real(), k) if k > 1 else ndi.binary_dilation(fuego.fuego_bandas(NOMBRE))


def _ha(m, ha=0.04):
    return round(float(np.count_nonzero(m) * ha), 1)


def _por_clase(cl, m, ha):
    """Área de m por grupo y por clase (cl: mapa de clases, 0 fuera de la zona)."""
    n = np.bincount(cl[np.asarray(m, bool)], minlength=len(CLASES) + 1)[1:] * ha
    return {"grupo": {g: round(float(sum(v for x, v in zip(NOMBRES, n) if GRUPO[x] == g)), 1) for g in GRUPOS},
            "clase": {x: round(float(v), 1) for x, v in zip(NOMBRES, n) if v}}


def calibracion():
    """Las reglas de la verdad aplicadas en el dominio del 24 jul, donde M0 es verdad de la misma adquisición: qué
    parte de cada clase da M0 como quemada. Las entradas excluyen AOI03_DEL_M0 en el dominio y en la zona gris.
    Así M0 no participa en la construcción de la clase contra la que se compara. Y el
    barrido de los umbrales de dNBR dentro de quemado_ems, para ver que los de la literatura están en zona estable."""
    t, x = verdad(EV), pruebas()
    dom, m0 = t["domain"], t["burned"]
    cl = clases(dom)
    out = {"dominio_ha": _ha(dom), "m0_ha": _ha(m0), "por_clase": {}, "por_grupo": {}}
    for i, n in enumerate(NOMBRES, 1):
        m = cl == i
        if m.any():
            out["por_clase"][n] = {"ha": _ha(m), "frac_m0_quemado": round(float(m0[m].mean()), 6), "grupo": GRUPO[n],
                                   "sale_de_la_pureza": n not in SIN_PUREZA}
    for g in GRUPOS:
        m = np.isin(cl, [i for i, n in enumerate(NOMBRES, 1) if GRUPO[n] == g])
        out["por_grupo"][g] = {"ha": _ha(m), "frac_m0_quemado": round(float(m0[m].mean()), 3),
                               "frac_de_m0": round(float(m[m0].mean()), 3)}
    base, d, n24 = dom & x.qe & x.ok_pre & ~x.previo, x.dnbr, x.n24
    barrido = {}
    for a in (0.2, 0.27, 0.35):
        for b in (0.05, 0.1, 0.15):
            s = base & ((d >= a) | ((n24 < NBR_BAJO) & (d >= b)))
            barrido[f"quemado: dNBR ≥ {a} o NBR24 < −0,1 y dNBR ≥ {b}"] = {
                "precision_m0": round(float(m0[s].mean()), 3), "recall_m0": round(float(s[base & m0].mean()), 3)}
    for c_ in (0.05, 0.1, 0.15):
        s = base & (d < c_)
        barrido[f"sin cambio: dNBR < {c_}"] = {"frac_m0_quemado": round(float(m0[s].mean()), 4),
                                               "cubre_de_lo_que_no_es_m0": round(float(s[base & ~m0].mean()), 3)}
    out["barrido_en_quemado_ems"] = barrido
    out["regla"] = (f"Una clase va al grupo quemado si en el dominio al menos el {PUREZA:.0%} de su área es quemado de "
                    f"M0, y al grupo fp si lo es como mucho el {1 - PUREZA:.0%}; lo que queda entre las dos va a dudoso. "
                    "No sale de esa pureza el grupo de " + ", ".join(sorted(SIN_PUREZA)) + " (ver SIN_PUREZA).")
    return out


def comprobar_pureza(cal):
    """La autocomprobación de la verdad: cada clase que sale de la pureza está en el grupo que le toca."""
    for n, r in cal["por_clase"].items():
        if n in SIN_PUREZA:
            continue
        f = r["frac_m0_quemado"]
        toca = "quemado" if f >= PUREZA else "fp" if f <= 1 - PUREZA else "dudoso"
        assert toca == GRUPO[n], (n, f, GRUPO[n])


def validacion_gris():
    """En la zona gris, con lo que EMS fecha y la señal no usa: lo que AOI02_DEL_M0 da como quemado el 23 jul debería
    tener señal, y lo que M1 analizó y da sin quemar el 25 jul, no tenerla."""
    x, g = pruebas(), zona_gris()
    senal = x.p24 | x.p23
    a, s = g & x.ems_23jul & x.ok_pre & ~x.previo, g & x.sin_quemar_25jul & x.ok_pre & ~x.previo
    return {"ems_23jul_ha": _ha(a), "ems_23jul_con_senal_frac": round(float(senal[a].mean()), 3),
            "ems_23jul_con_senal_del_24jul_frac": round(float(x.p24[a].mean()), 3),
            "sin_quemar_25jul_ha": _ha(s), "sin_quemar_25jul_con_senal_frac": round(float(senal[s].mean()), 3),
            "sin_quemar_25jul_con_senal_en_quemado_ems_ha": _ha(s & senal & x.qe)}


def resumen_verdad():
    """La zona gris por clase, lo que el ingenuo (bandas) detecta en ella y de qué está hecho gris_en_quemado_ems, la
    cifra que se usaba como «quemado probable». Y la verdad a 60 m, que debe conservar las áreas."""
    x, g, cl = pruebas(), zona_gris(), verdad_gris()
    e = escena(NOMBRE)
    ing = comun.quemado_nbr(e.r) & e.valid
    previo = cl == 1 + NOMBRES.index("previo_en_ems")
    return {"zona_gris": {"ha": _ha(g)} | _por_clase(cl, g, 0.04),
            "zona_gris_a_60m": {"ha": _ha(zona_gris(3), 0.36)} | _por_clase(verdad_gris(3), zona_gris(3), 0.36),
            "ingenuo_bandas": {"ha": _ha(g & ing)} | _por_clase(cl, g & ing, 0.04),
            "gris_en_quemado_ems_del_ingenuo_bandas": {"ha": _ha(g & ing & x.qe)} | _por_clase(cl, g & ing & x.qe, 0.04),
            "previo_en_ems_del_ingenuo_con_dnbr_alto_ha": _ha(g & ing & previo & (x.dnbr >= DNBR_QUEMADO)),
            "senal_solo_del_23jul_en_quemado_ems_ha": _ha(g & x.p23 & ~x.p24 & x.qe),
            "previa_del_21jul_ha": _ha(g & ~x.ok16 & x.ok21)}


# ---------------------------------------------------------------- puntuación de las cadenas

def _dominio(c, q, f):
    """Lo que dicen las métricas del dominio y fuera de EMS (comun.evaluar, en la forma de cadena._compacto)."""
    return cadena._compacto(evaluar(EV, q, f, c.k))


def _fila(c, q, f, con_dominio=True):
    cl, g, ha, real = verdad_gris(c.k), zona_gris(c.k), abs(c.T.a) ** 2 / 1e4, fuego_real(c.k)
    out = {"gris": _por_clase(cl, q & g, ha), "fuego_gris_px": {"real": int((f & g & real).sum()),
                                                                 "falso": int((f & g & ~real).sum())}}
    return out | ({"dominio": _dominio(c, q, f)} if con_dominio else {})


def delta(c, antes, despues, con_dominio=True):
    """Lo que hace pasar de `antes` a `despues` ((quemado, fuego) y, si se pide, sus métricas) en la zona gris:
    quitado (estaba antes y ya no) y añadido, por grupo y por clase; el fuego quitado y añadido de la zona gris, real
    y falso; y la diferencia de las métricas del dominio (cadena.diferencia: despues − antes)."""
    (qa, fa, ma), (qb, fb, mb) = antes, despues
    cl, g, ha, real = verdad_gris(c.k), zona_gris(c.k), abs(c.T.a) ** 2 / 1e4, fuego_real(c.k)
    quita, anade = _por_clase(cl, qa & ~qb & g, ha), _por_clase(cl, qb & ~qa & g, ha)
    out = {g_: {"quitado": quita["grupo"][g_], "anadido": anade["grupo"][g_]} for g_ in GRUPOS}
    out["por_clase"] = {n: [quita["clase"].get(n, 0.0), anade["clase"].get(n, 0.0)] for n in NOMBRES
                        if n in quita["clase"] or n in anade["clase"]}
    out["fuego_gris_px"] = {"real_quitado": int((fa & ~fb & g & real).sum()), "falso_quitado": int((fa & ~fb & g & ~real).sum()),
                            "real_anadido": int((fb & ~fa & g & real).sum()), "falso_anadido": int((fb & ~fa & g & ~real).sum())}
    # la verdad en los píxeles que el cambio toca dentro del dominio (frente a M0) y, de lo quemado que quita en la zona
    # gris, la parte que M1 (25 jul) da como quemada
    cd, m0 = verdad_dominio(c.k)
    for k, m in (("quitado", qa & ~qb & (cd > 0)), ("anadido", qb & ~qa & (cd > 0))):
        for g_ in GRUPOS:
            x = m & np.isin(cd, [i for i, n in enumerate(NOMBRES, 1) if GRUPO[n] == g_])
            out.setdefault("validacion_en_el_dominio", {}).setdefault(k, {})[g_] = {
                "ha": round(float(x.sum() * ha), 1), "frac_m0": round(float(m0[x].mean()), 3) if x.any() else None}
    q = qa & ~qb & g & np.isin(cl, [i for i, n in enumerate(NOMBRES, 1) if GRUPO[n] == "quemado"])
    out["quemado_quitado_que_m1_da_quemado_frac"] = round(float(quemado_25jul(c.k)[q].mean()), 3) if q.any() else None
    if con_dominio and ma is not None and mb is not None:
        d = cadena.diferencia(mb, ma)
        out["dominio"] = {k: d[k] for k in ("iou", "ce", "oe", "area_err_pct", "fp_fuera_ha", "gris_en_quemado_ems_ha",
                                            "llamas", "frente_40m", "fuego_fp_fuera_px")}
    return out


def _correr(c, cad, con_dominio=True):
    """(quemado, fuego, métricas) de una cadena (o lista de pasos) sobre c."""
    pasos = cad if isinstance(cad, list) else cadena.lista(cad)
    q, f, _ = cadena.ejecutar(c, pasos)
    return q, f, (_dominio(c, q, f) if con_dominio else None)


def puntuar(c, cad, solo_pasos=None):
    """Una cadena en una entrada: sus dos filas frente al ingenuo y cada paso quitándolo (en la fila de los filtros y
    en la cadena entera) y poniéndolo (en su sitio, tras los anteriores, y solo sobre el ingenuo). Todo con sus
    diferencias en el dominio, salvo «en su sitio», que solo reparte en pasos el cambio de la cadena.
    solo_pasos permite medir el paso adicional de una alternativa sin duplicar las ablaciones compartidas."""
    cadena._precargar(c, cadena.lista(cad))
    ing = (c.quemado, c.fuego, _dominio(c, c.quemado, c.fuego))
    filtros, entera = _correr(c, cadena.sin_cierre(cad)), _correr(c, cad)
    out = {"filas": {"ingenuo": _fila(c, *ing[:2]), "filtros_de_fp": _fila(c, *filtros[:2]),
                     "filtros_y_cierre": _fila(c, *entera[:2])},
           "cadena": {"filtros_de_fp_menos_ingenuo": delta(c, ing, filtros),
                      "cierre_menos_filtros_de_fp": delta(c, filtros, entera),
                      "filtros_y_cierre_menos_ingenuo": delta(c, ing, entera)}, "pasos": {}}
    orden = cadena.lista(cad)
    previo = (c.quemado, c.fuego, None)
    for i, p in enumerate(orden):
        n = p["nombre"]
        if solo_pasos is not None and n not in solo_pasos:
            continue
        if solo_pasos is not None:
            previo = _correr(c, orden[:i], con_dominio=False)
        r = out["pasos"][n] = {"aplica": p["aplica"], "familia": p.get("familia")}
        if not n.startswith("cierre_"):
            r["quitandolo_en_la_fila_de_filtros"] = delta(c, _correr(c, cadena.sin_cierre(cadena.sin_paso(cad, n))), filtros)
        sin_el = filtros if n.startswith("cierre_") else _correr(c, cadena.sin_paso(cad, n))  # sin el cierre: la fila
        r["quitandolo_en_la_cadena_entera"] = delta(c, sin_el, entera)
        hasta = _correr(c, orden[:i + 1], con_dominio=False)
        r["poniendolo_en_su_sitio"] = delta(c, previo, hasta, con_dominio=False)
        previo = hasta
        r["solo_sobre_el_ingenuo"] = delta(c, ing, _correr(c, [p]))
    # «en su sitio» suma el cambio de la cadena entera (comprobación de la descomposición; cada cifra va redondeada)
    for g_ in GRUPOS if solo_pasos is None else ():
        neto = sum(r["poniendolo_en_su_sitio"][g_]["anadido"] - r["poniendolo_en_su_sitio"][g_]["quitado"]
                   for r in out["pasos"].values())
        total = out["cadena"]["filtros_y_cierre_menos_ingenuo"][g_]
        assert abs(neto - (total["anadido"] - total["quitado"])) < 0.05 * max(1, abs(neto)) + 1, (g_, neto, total)
    return out


def puntuacion(res):
    for entrada in cadena.TODAS:
        c = contexto(EV, entrada)
        for esc, cad in cadena.CADENAS.items():
            if entrada not in cad["entradas"]:
                continue
            t0 = time.perf_counter()
            r = res["puntuacion"].setdefault(str(esc), {})[entrada] = puntuar(c, cad)
            r["segundos"] = round(time.perf_counter() - t0, 1)
            d = r["cadena"]
            print(f"escenario {esc} {entrada:6s} " + " | ".join(
                f"{fila}: " + ", ".join(f"{g_} −{d[fila][g_]['quitado']:.0f}/+{d[fila][g_]['anadido']:.0f}" for g_ in GRUPOS)
                for fila in ("filtros_de_fp_menos_ingenuo", "cierre_menos_filtros_de_fp")) + f" ({r['segundos']} s)",
                flush=True)
            _guardar(res)
        for nombre in ("1+suelo_claro_sin_fuego", "2+dnbr_o_suelo_claro_sin_fuego",
                       "3+suelo_claro_o_swir1_sin_fuego", "2+dnbr_bajo"):
            esc, cad = cadena.ALTERNATIVAS[nombre]
            if entrada not in cad["entradas"]:
                continue
            paso = nombre.split("+", 1)[1]
            a = res.setdefault("puntuacion_alternativas", {}).setdefault(
                nombre, {"escenario": esc, "paso": paso, "resultados": {}})
            a["resultados"][entrada] = puntuar(c, cad, solo_pasos={paso})
            print(f"alternativa {nombre} {entrada} medida (solo su paso adicional)", flush=True)
            _guardar(res)
        contexto.cache_clear()


# ---------------------------------------------------------------- resúmenes

def _rango(xs, nd=1):
    xs = [x for x in xs if x is not None]
    return [round(min(xs), nd), round(max(xs), nd)] if xs else None


def corregir_por_caso(fila, accion):
    """Transfiere la pureza del dominio de este caso, antes de agregar. Sin muestra no inventa una pureza."""
    area = fila["quemado"][accion]
    pureza = fila["validacion_en_el_dominio"][accion]["quemado"]["frac_m0"]
    return 0.0 if area == 0 else (round(area * pureza, 1) if pureza is not None else None)


MODOS = ("quitandolo_en_la_fila_de_filtros", "quitandolo_en_la_cadena_entera", "poniendolo_en_su_sitio",
         "solo_sobre_el_ingenuo")


def _rangos(filas):
    out = {f"{g_}_{k}_ha": _rango([x[g_][k] for x in filas]) for g_ in GRUPOS for k in ("quitado", "anadido")}
    out |= {f"fuego_gris_{k}_px": _rango([x["fuego_gris_px"][k] for x in filas], 0)
            for k in ("real_quitado", "falso_quitado")}
    con = [x["dominio"] for x in filas if x.get("dominio")]
    out |= ({f"dominio_{k}": _rango([d[k] for d in con], 4 if k in ("iou", "ce", "oe") else 1)
             for k in ("iou", "ce", "oe", "fp_fuera_ha", "llamas")} if con else {})
    # la verdad validada en el dominio sobre lo que el paso quita: parte de M0 en lo que llama quemado y en lo que llama fp
    for k in ("quitado", "anadido"):
        out[f"quemado_{k}_corregido_por_la_pureza_ha"] = _rango([corregir_por_caso(x, k) for x in filas])
        out[f"quemado_{k}_casos_sin_pureza"] = sum(corregir_por_caso(x, k) is None for x in filas)
        out[f"dominio_{k}_quemado_pureza_rango"] = _rango(
            [x["validacion_en_el_dominio"][k]["quemado"]["frac_m0"] for x in filas], 3)
        for g_ in ("quemado", "fp"):
            v = [x["validacion_en_el_dominio"][k][g_] for x in filas]
            tot = sum(y["ha"] for y in v)
            out[f"dominio_{k}_{g_}_ha"] = round(tot, 1)
            out[f"dominio_{k}_{g_}_frac_m0"] = (round(sum(y["ha"] * y["frac_m0"] for y in v if y["frac_m0"] is not None)
                                                      / tot, 3) if tot else None)
    m1 = [x["quemado_quitado_que_m1_da_quemado_frac"] for x in filas]
    return out | {"quemado_quitado_que_m1_da_quemado_frac": _rango(m1, 3)}


def resumen_pasos(res):
    """Para cada paso de las cadenas finales y cada modo de MODOS, el rango entre escenarios y entradas de lo que
    quita y añade en la zona gris por grupo y de lo que cambia en el dominio y fuera de EMS, con las filas."""
    out = {}
    casos = [(esc, por, None) for esc, por in res["puntuacion"].items()]
    casos += [(a["escenario"], a["resultados"], nombre)
              for nombre, a in res.get("puntuacion_alternativas", {}).items()]
    for esc, por, alternativa in casos:
        for entrada, r in por.items():
            for n, p in r["pasos"].items():
                for modo in MODOS:
                    if modo in p:
                        x = p[modo]
                        out.setdefault(n, {}).setdefault(modo, {"filas": []})["filas"].append(
                            {"escenario": int(esc), "entrada": entrada, "alternativa": alternativa}
                            | {g_: x[g_] for g_ in GRUPOS}
                            | {k: x.get(k) for k in ("fuego_gris_px", "dominio", "validacion_en_el_dominio",
                                                     "quemado_quitado_que_m1_da_quemado_frac", "por_clase")})
    for n, por in out.items():
        for modo, o in por.items():
            o["rangos"] = _rangos(o["filas"])
    return out


def resumen_cadenas(res):
    """Las dos filas de cada cadena frente al ingenuo, en la zona gris y en el dominio."""
    out = []
    for esc, por in res["puntuacion"].items():
        for entrada, r in por.items():
            fila = {"escenario": int(esc), "entrada": entrada}
            for k in ("filtros_de_fp_menos_ingenuo", "cierre_menos_filtros_de_fp", "filtros_y_cierre_menos_ingenuo"):
                d = r["cadena"][k]
                fila[k] = {g_: d[g_] for g_ in GRUPOS} | {"dominio": d["dominio"]}
            fila["ingenuo_gris"] = r["filas"]["ingenuo"]["gris"]["grupo"]
            fila["filtros_y_cierre_gris"] = r["filas"]["filtros_y_cierre"]["gris"]["grupo"]
            out.append(fila)
    return out


def dia_26jul():
    """¿Tiene sentido puntuar la zona gris del 26 jul? Lo que mide en resultados_cadena.json (misma cadena): lo que
    el ingenuo y las cadenas dejan en ella y lo más que la cambia un paso (ablación de cadena.py)."""
    r = json.loads((AQUI / "resultados_cadena.json").read_text())
    filas, pasos = [], []
    for esc, cad in r["cadenas"].items():
        for entrada, x in cad["resultados"].get("26jul", {}).items():
            filas.append({k: x[k]["quemado"]["gris_ha"] for k in ("ingenuo", "filtros_de_fp", "filtros_y_cierre")})
        for n, por in cad["ablacion"].items():
            for entrada, x in por.get("26jul", {}).items():
                pasos.append(abs(x["sin_el_paso_menos_cadena"]["gris_ha"]))
    return {"ingenuo_gris_ha": _rango([f["ingenuo"] for f in filas]),
            "filtros_de_fp_gris_ha": _rango([f["filtros_de_fp"] for f in filas]),
            "filtros_y_cierre_gris_ha": _rango([f["filtros_y_cierre"] for f in filas]),
            "lo_mas_que_un_paso_cambia_la_zona_gris_ha": round(max(pasos), 1),
            "tiene_sentido": max(pasos) >= 5}


def _modo(n):
    """Cómo se juzga un paso: el cierre, de la fila de los filtros a la cadena entera; el resto, quitándolo de la fila
    de los filtros (el cierre tapa parte de lo que quitan)."""
    return "quitandolo_en_la_cadena_entera" if n.startswith("cierre_") else "quitandolo_en_la_fila_de_filtros"


def conclusiones(res):
    """Para cada paso señalado por la crítica, lo que quita o añade de quemado real en la zona gris, frente a lo que
    quita de FP en ella y fuera de EMS y a lo que cambia en el dominio (OE, CE, llamas). Todas las cifras salen de
    resumen_pasos; los textos usan el formato de cadena (_n, _r)."""
    n_, r_ = cadena._n, cadena._r
    out = {}
    for n in SENALADOS:
        if n not in res["resumen_pasos"]:
            continue
        modo = _modo(n)
        f = res["resumen_pasos"][n][modo]["filas"]
        rg = res["resumen_pasos"][n][modo]["rangos"]
        peor = max(f, key=lambda x: x["quemado"]["quitado"])
        mas = max(f, key=lambda x: x["quemado"]["anadido"])
        pct = lambda x, g_: 100 * x[g_]["quitado"] / max(sum(x[k]["quitado"] for k in GRUPOS), 1e-9)  # noqa: E731
        q_max, a_max = peor["quemado"]["quitado"], mas["quemado"]["anadido"]
        veredicto = ("añade quemado real" if a_max > q_max else "quita quemado real" if q_max >= 1 else
                     "no quita quemado real (< 1 ha)")
        dom = lambda k, f_=1, nd=1: r_(_rango([f_ * x["dominio"][k] for x in f if x["dominio"]], nd), nd, True)  # noqa: E731
        texto = (
            f"{n} ({'de la fila de los filtros a la cadena entera' if n.startswith('cierre_') else 'quitándolo de la fila de los filtros'}"
            f", {len(f)} casos de escenario y entrada). En la zona gris quita {r_(rg['quemado_quitado_ha'])} ha de quemado "
            f"real y añade {r_(rg['quemado_anadido_ha'])}; de FP quita {r_(rg['fp_quitado_ha'])} y añade "
            f"{r_(rg['fp_anadido_ha'])}; de lo dudoso quita {r_(rg['dudoso_quitado_ha'])} y añade "
            f"{r_(rg['dudoso_anadido_ha'])}. Fuera de EMS el FP cambia {dom('fp_fuera_ha')} ha; en el dominio la OE "
            f"{dom('oe', 100, 2)} puntos, la CE {dom('ce', 100, 2)} y las llamas {dom('llamas', 1, 0)}")
        if q_max > 0:
            texto += (f". El caso que más quemado real quita es el escenario {peor['escenario']} con {peor['entrada']}: "
                      f"{n_(q_max)} ha ({n_(pct(peor, 'quemado'), 0)} % de lo que quita en la zona gris)")
        if a_max > 0:
            texto += (f"{'; el' if q_max > 0 else '. El'} que más añade, el escenario {mas['escenario']} con "
                      f"{mas['entrada']}: {n_(a_max)} ha")
        k = "anadido" if n.startswith("cierre_") else "quitado"  # el cierre solo añade
        vq, vf = rg[f"dominio_{k}_quemado_frac_m0"], rg[f"dominio_{k}_fp_frac_m0"]
        if vq is not None or vf is not None:  # la verdad comprobada en lo que el mismo paso toca dentro del dominio
            texto += (f". Dentro del dominio, de lo que {'añade' if k == 'anadido' else 'quita'}, M0 da quemado el "
                      + (f"{n_(100 * vq, 0)} % de lo que la verdad llama quemado ({n_(rg[f'dominio_{k}_quemado_ha'])} ha)"
                         if vq is not None else "— de lo que la verdad llama quemado (nada)")
                      + (f" y el {n_(100 * vf, 0)} % de lo que llama fp ({n_(rg[f'dominio_{k}_fp_ha'])} ha)"
                         if vf is not None else ""))
        corregido = rg[f"quemado_{k}_corregido_por_la_pureza_ha"]
        if corregido is not None:
            texto += (f". Corrigiendo cada caso con su propia pureza antes de calcular el rango, el quemado que "
                      f"{'añade' if k == 'anadido' else 'quita'} en la zona gris "
                      f"sería {r_(corregido)} ha")
        if rg["quemado_quitado_que_m1_da_quemado_frac"]:
            texto += (f"; M1 (25 jul) da quemado {r_([100 * v for v in rg['quemado_quitado_que_m1_da_quemado_frac']], 0)}"
                      " % del quemado real que quita en la zona gris (el resto cae fuera de lo que M1 analizó)")
        j = 1 if k == "anadido" else 0  # las clases que más toca, sumadas entre casos
        suma = {}
        for x in f:
            for c_, v in x["por_clase"].items():
                suma[c_] = suma.get(c_, 0.0) + v[j]
        top = sorted(((v, c_) for c_, v in suma.items() if v > 0), reverse=True)[:4]
        texto += (f". Lo que más {'añade' if j else 'quita'}, sumado entre casos: "
                  + ", ".join(f"{c_} ({GRUPO[c_]}) {n_(v)} ha" for v, c_ in top)) if top else ""
        out[n] = {"veredicto": veredicto, "alternativa": all(x.get("alternativa") for x in f),
                  "modo": modo, "quemado_quitado_ha": rg["quemado_quitado_ha"],
                  "quemado_anadido_ha": rg["quemado_anadido_ha"], "fp_quitado_ha": rg["fp_quitado_ha"],
                  "fp_anadido_ha": rg["fp_anadido_ha"], "dudoso_quitado_ha": rg["dudoso_quitado_ha"],
                  "dudoso_anadido_ha": rg["dudoso_anadido_ha"],
                  "verdad_en_el_dominio": {"sobre": k, "quemado_frac_m0": vq, "fp_frac_m0": vf},
                  f"quemado_{k}_corregido_por_la_pureza_ha": corregido,
                  "pureza_por_caso_rango": rg[f"dominio_{k}_quemado_pureza_rango"],
                  "casos_sin_pureza": rg[f"quemado_{k}_casos_sin_pureza"],
                  "correccion_por_caso": [{"escenario": x["escenario"], "entrada": x["entrada"],
                                           "quemado_ha": x["quemado"][k],
                                           "pureza": x["validacion_en_el_dominio"][k]["quemado"]["frac_m0"],
                                           "quemado_corregido_ha": corregir_por_caso(x, k)} for x in f],
                  "quemado_quitado_que_m1_da_quemado_frac": rg["quemado_quitado_que_m1_da_quemado_frac"],
                  "texto": texto + "."}
    return out


def conclusion_cadenas(res):
    """Las cadenas enteras en la zona gris: lo que quita la fila de los filtros y lo que añade el cierre, por grupo, con
    la pureza de la verdad en lo que tocan dentro del dominio."""
    n_, r_ = cadena._n, cadena._r
    f = res["resumen_cadenas"]
    out = {}
    for fila, k in (("filtros_de_fp_menos_ingenuo", "quitado"), ("cierre_menos_filtros_de_fp", "anadido")):
        rg = {g_: _rango([x[fila][g_][k] for x in f]) for g_ in GRUPOS}
        pur = {}
        for g_ in ("quemado", "fp"):
            v = [res["puntuacion"][str(x["escenario"])][x["entrada"]]["cadena"][fila]["validacion_en_el_dominio"][k][g_]
                 for x in f]
            tot = sum(y["ha"] for y in v)
            pur[g_] = round(sum(y["ha"] * y["frac_m0"] for y in v if y["frac_m0"] is not None) / tot, 3) if tot else None
        casos = []
        for x in f:
            row = res["puntuacion"][str(x["escenario"])][x["entrada"]]["cadena"][fila]
            casos.append({"escenario": x["escenario"], "entrada": x["entrada"],
                          "quemado_corregido_ha": corregir_por_caso(row, k),
                          "pureza": row["validacion_en_el_dominio"][k]["quemado"]["frac_m0"]})
        out[fila] = {g_: rg[g_] for g_ in GRUPOS} | {"pureza_en_el_dominio": pur,
                    "quemado_corregido_por_caso_ha": _rango([x["quemado_corregido_ha"] for x in casos]),
                    "correccion_por_caso": casos}
    a, b = out["filtros_de_fp_menos_ingenuo"], out["cierre_menos_filtros_de_fp"]
    out["texto"] = (
        f"En los {len(f)} casos de escenario y entrada, la fila de los filtros quita de la zona gris {r_(a['quemado'])} ha "
        f"clasificadas como quemado, {r_(a['fp'])} ha de FP y {r_(a['dudoso'])} ha dudosas; el cierre añade {r_(b['quemado'])} ha "
        f"clasificadas como quemado, {r_(b['fp'])} ha de FP y {r_(b['dudoso'])} ha dudosas. Dentro del dominio, M0 da quemado el "
        f"{n_(100 * a['pureza_en_el_dominio']['quemado'], 0)} % de lo que los filtros quitan y la verdad llama quemado, "
        f"y el {n_(100 * b['pureza_en_el_dominio']['quemado'], 0)} % de lo que el cierre añade y la verdad llama "
        "quemado. Esas purezas agregadas son descriptivas; la estimación corregida está en "
        "quemado_corregido_por_caso_ha y aplica primero la pureza de cada caso.")
    return out


def _guardar(res):
    (AQUI / "resultados_zona_gris.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))


def resumir(res):
    """Los resúmenes, que solo leen res: se pueden rehacer desde el JSON (--resumir) sin volver a medir."""
    res["resumen_pasos"] = resumen_pasos(res)
    res["resumen_cadenas"] = resumen_cadenas(res)
    res["conclusiones"] = conclusiones(res)
    res["conclusion_cadenas"] = conclusion_cadenas(res)
    res["dia_26jul"] = dia_26jul()


# ---------------------------------------------------------------- autocomprobación

def _autocomprobacion():
    """Sintética: el reparto en clases sigue su orden y cubre la zona; delta() cuenta quitado y añadido por grupo."""
    z = np.zeros((4, 5), bool)

    def uno(*ij):
        m = z.copy()
        m[tuple(np.array(ij).T)] = True
        return m

    x = SimpleNamespace(ok_pre=~uno((0, 0)), previo=uno((0, 1)),
                        qe=uno((0, 1), (1, 0), (1, 1), (1, 2), (1, 3), (1, 4), (3, 3)), borde=uno((3, 3)),
                        cerca_qe=uno((2, 0)), p24=uno((1, 0), (1, 1), (2, 0), (2, 1), (3, 3)), p23=z.copy(),
                        sin_cambio=uno((1, 3), (1, 4), (3, 0)), humo=uno((1, 4)), ems_23jul=uno((3, 4)),
                        sin_quemar_25jul=uno((1, 1)))
    cl = clases(np.ones_like(z), x)
    nombre = lambda i, j: NOMBRES[cl[i, j] - 1]  # noqa: E731
    assert nombre(0, 0) == "sin_previa" and nombre(0, 1) == "previo_en_ems" and nombre(3, 4) == "quemado_ems_23jul"
    assert nombre(1, 0) == "quemado_dnbr" and nombre(1, 1) == "conflicto_25jul" and nombre(2, 0) == "borde_de_ems"
    assert nombre(2, 1) == "senal_lejos_de_ems" and nombre(3, 0) == "nunca_quemado" and nombre(1, 3) == "quemado_despues"
    assert nombre(1, 2) == "cambio_moderado" and nombre(1, 4) == "sin_cambio_bajo_humo" and (cl > 0).all()
    assert nombre(3, 3) == "borde_de_lo_quemado"
    assert _por_clase(cl, uno((1, 0), (1, 1)), 1.0)["grupo"] == {"quemado": 1.0, "fp": 0.0, "dudoso": 1.0}
    from pathlib import Path
    paths = [Path("AOI03_DEL_M0/a.json"), Path("AOI02_DEL_M0/b.json"), Path("AOI03_DEL_M1/c.json")]
    assert _sin_m0(paths) == paths[1:]  # solo se excluye el producto de la respuesta
    filas = [{"quemado": {"quitado": a}, "validacion_en_el_dominio": {"quitado": {"quemado": {"frac_m0": p}}}}
             for a, p in ((10, 0.9), (20, 0.2))]
    assert _rango([corregir_por_caso(x, "quitado") for x in filas]) == [4.0, 9.0]
    assert GRUPO["senal_lejos_de_ems"] == "dudoso"
    print("autocomprobación sintética OK", flush=True)


if __name__ == "__main__":
    _autocomprobacion()
    if "--resumir" in sys.argv:  # rehace los resúmenes del JSON ya escrito, sin medir
        res = json.loads((AQUI / "resultados_zona_gris.json").read_text())
        resumir(res)
        _guardar(res)
        print(json.dumps(res["conclusiones"], indent=1, ensure_ascii=False))
        sys.exit(0)
    if not (S2 / NOMBRE).exists():
        sys.exit("autocomprobación OK (sin data/external: solo la parte sintética)")
    t_ini = time.perf_counter()
    cal = calibracion()
    comprobar_pureza(cal)
    res = {"descripcion": __doc__.split("\n\n")[0], "clases": [{"clase": n, "grupo": g, "que_es": q} for n, g, q in CLASES],
           "verdad": {"fuentes": FUENTES, "calibracion_en_el_dominio": cal, "validacion_en_la_zona_gris": validacion_gris(),
                      "resumen": resumen_verdad(), "segundos": round(time.perf_counter() - t_ini, 1)}}
    print(json.dumps(res["verdad"], indent=1, ensure_ascii=False), flush=True)
    if "--verdad" in sys.argv:
        sys.exit(0)
    res["como_se_puntua"] = COMO
    res["puntuacion"] = {}
    puntuacion(res)
    resumir(res)
    res["segundos_total"] = round(time.perf_counter() - t_ini, 1)
    _guardar(res)
    print("escrito", AQUI / "resultados_zona_gris.json", res["segundos_total"], "s")
    print("autocomprobación OK")
