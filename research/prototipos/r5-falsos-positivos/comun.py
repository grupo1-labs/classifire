# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "rasterio>=1.4", "shapely>=2", "pyproj", "scipy", "pillow>=10"]
# ///
"""Base común de R05 (falsos positivos físicos): escenas, verdad de EMS, detectores ingenuos,
escenario 1 y evaluación. Cada familia de falsos positivos tiene su módulo, que importa este.

Uso (desde la raíz del repo):
    uv run research/prototipos/r5-falsos-positivos/comun.py     # autocomprobación y línea base

Reutiliza:
    r09_ref.py     métricas frente a EMS de R09, cargadas de
                   research/teledeteccion/metodologia-operativa.md §6
    ../r1-render/  renders por defecto de Copernicus Browser, sus inversas y la regla de fuego
                   del benchmark (R01)
"""

import json
import math
import sys
from collections import namedtuple
from functools import cache, lru_cache
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import rasterio
import shapely
from pyproj import Transformer
from rasterio.features import rasterize
from rasterio.transform import Affine
from scipy import ndimage as ndi

AQUI = Path(__file__).resolve().parent
sys.path[:0] = [str(AQUI), str(AQUI.parent / "r1-render")]
import r09_ref  # noqa: E402
import render  # noqa: E402
from diagnostico import jpeg, regla_fuego_con_saturados  # noqa: E402

DATOS = Path("data/external")
S2 = DATOS / "sentinel2"
EMS = r09_ref.EMS
AUX = DATOS / "auxiliares"  # MDT, usos del suelo y sol en la malla de cada zona: los descarga auxiliares.py

# Fechas con verdad de EMS de la misma adquisición (metodologia-operativa.md §1.2 y §2)
EVENTOS = {
    "24jul": ("sierra-oeste-2026/2026-07-24_S2C", ("AOI03_DEL_M0",)),
    "26jul": ("sierra-oeste-2026/2026-07-26_S2B", ("AOI02_DEL_M2", "AOI03_DEL_M2")),
}
PREVIA = "sierra-oeste-2026/2026-07-16_S2A"  # previa completa al incendio (eventos-madrid.md)
# (dx, dy) en px que hay que mover cada fecha para que caiga sobre PREVIA: desfase.py de R07, en B8A. El 26 jul S2B
# (3,9 m) no se corrige: la interpolación suaviza más de lo que alinea (lo comprueba la autocomprobación).
DESFASE = {"24jul": (0.12, -0.69), "26jul": (0.0, 0.0)}
# Escenas sin el gran incendio, para buscar falsos positivos de la regla de fuego en toda la imagen.
# Puede haber otros fuegos reales: el 16 jul S2A arden ~27 ha en 40,444 N 4,613 O.
SIN_INCENDIO = ("sierra-oeste-2026/2026-07-16_S2A", "sierra-oeste-2026/2026-07-16_S2B", "sierra-oeste-2026/2026-07-21_S2C",
                "sierra-oeste-2026/2026-08-08_S2B", "tres-cantos-2025/2025-08-10_S2A", "tres-cantos-2025/2025-08-10_S2B")
CINCO = ("B02", "B03", "B04", "B8A", "B12")  # las bandas que traen los dos PNG del escenario 1
GRANDE_HA = 0.56  # la unidad mínima que declara EMS (metodologia-operativa.md §3.5)
GRANDE_PX = 14  # GRANDE_HA a 20 m

Malla = namedtuple("Malla", "T crs shape")  # una malla sin archivo detrás, p. ej. la de una escena reducida
_malla_caso = r09_ref.case_grid


def _malla(d, image="swir"):
    """R09 sitúa la verdad en la malla de un caso. Una escena sin caso usa su malla nativa, y una Malla, la suya."""
    if isinstance(d, Malla):
        return d
    d = Path(d)
    if (d / "caso.json").exists():
        return _malla_caso(d, image)
    with rasterio.open(d / "bandas.tif") as s:
        return s.transform, s.crs, (s.height, s.width)


r09_ref.case_grid = _malla


def reducir(a, k=3):
    """Vecino más próximo a k veces el píxel, como la descarga por defecto de Copernicus Browser (R12: ~60 m/px con
    NEAREST). El píxel reducido (i, j) es el (k·i + k//2, k·j + k//2) nativo, así que su malla es T · escala(k)."""
    assert k % 2 == 1, "con k par el píxel elegido no es el centro de T · escala(k): queda medio píxel nativo corrido"
    return a if k == 1 else a[k // 2::k, k // 2::k]


@lru_cache(maxsize=4)  # ~290 MB por escena
def escena(nombre):
    """Reflectancia (float32) de bandas.tif, SCL, píxeles válidos, malla y CRS de una escena."""
    with rasterio.open(S2 / nombre / "bandas.tif") as s:
        d = {n: s.read(i) for i, n in enumerate(s.descriptions, 1)}
        T, crs = s.transform, s.crs
    r = {b: d[b].astype(np.float32) / 10000 for b in d if b != "SCL"}
    return SimpleNamespace(nombre=nombre, r=r, scl=d["SCL"], valid=np.all([d[b] > 0 for b in CINCO], axis=0),
                           T=T, crs=crs, shape=d["SCL"].shape)


@cache
def verdad(ev, k=1):
    """Verdad de EMS de R09 (dominio, quemado, frentes y llamas) en la malla de la escena del evento, o en esa malla
    reducida k veces (R09 la rasteriza a ≤ 5 m y agrega, así que vale para cualquier tamaño de píxel)."""
    nombre, productos = EVENTOS[ev]
    e = escena(nombre)
    destino = S2 / nombre if k == 1 else Malla(e.T * Affine.scale(k), e.crs, reducir(e.valid, k).shape)
    return r09_ref.ems_ground_truth(destino, list(productos), reducir(e.valid, k))


def _llevar(p, dx, dy):
    """Escena p desplazada para que caiga sobre una fecha que se mueve (dx, dy) px para caer sobre p (bilineal)."""
    if dx == dy == 0:
        return p
    mover = lambda a, orden=1: ndi.shift(a, (-dy, -dx), order=orden, mode="nearest")  # noqa: E731
    return SimpleNamespace(nombre=p.nombre, r={b: mover(v) for b, v in p.r.items()}, scl=mover(p.scl, 0),
                           valid=mover(p.valid.astype(np.float32)) > 0.999, T=p.T, crs=p.crs, shape=p.shape)


@cache
def previa(ev):
    """PREVIA en la malla de la fecha del evento: R07 midió que el 24 jul está 0,7 px al sur del resto."""
    return _llevar(escena(PREVIA), *DESFASE[ev])


def _ems_raster(nombre, capas, all_touched):
    """Unión de las capas de EMSR900 dadas, de todos los productos y fechas, en la malla de la escena."""
    e = escena(nombre)
    fwd = Transformer.from_crs("OGC:CRS84", e.crs, always_xy=True)
    archivos = [f for capa in capas for f in sorted(EMS.glob(f"*/*_{capa}_v1.json"))]
    gs = [shapely.geometry.shape(x["geometry"]) for f in archivos for x in json.loads(f.read_text())["features"]
          if x.get("geometry")]  # AOI05_GRA_M1 trae 5 áreas quemadas sin geometría
    gs = shapely.transform(np.array(gs, dtype=object), lambda xy: np.column_stack(fwd.transform(xy[:, 0], xy[:, 1])))
    return rasterize(list(gs), e.shape, transform=e.T, all_touched=all_touched, dtype="uint8").astype(bool)


@cache
def fuera_de_ems(nombre, margen_px=5, k=1):
    """Píxeles válidos a más de margen_px (100 m) de toda área quemada o zona no analizada de EMSR900, de cualquier
    producto y fecha. El área quemada solo crece, así que lo que se detecte ahí no es de este incendio. Al revés no
    vale: los incendios ajenos que EMS absorbe después (El Barraco, en AOI03_DEL_M1–M4) quedan fuera de esta zona y del
    dominio, en la zona gris de evaluar()."""
    if k > 1:
        return reducir(fuera_de_ems(nombre, margen_px), k)
    ems = _ems_raster(nombre, ("observedEventA", "notAnalysedA"), all_touched=True)
    return escena(nombre).valid & (ndi.distance_transform_edt(~ems) > margen_px)


@cache
def quemado_ems(nombre, k=1):
    """Píxeles que algún producto de EMSR900 da como quemados, de cualquier fecha (regla del centro)."""
    return reducir(quemado_ems(nombre), k) if k > 1 else _ems_raster(nombre, ("observedEventA",), all_touched=False)


@cache
def borde(ev, k=1):
    """Franja de ≤ 1,5 px por fuera del quemado de EMS del evento: FP de resolución, no físicos (EMS dibuja a 10 m)."""
    ref = verdad(ev, k)["burned"]
    return ~ref & (ndi.distance_transform_edt(~ref) <= 1.5)


def nd(a, b):
    """Índice normalizado (a − b) / (a + b); 0 donde no está definido."""
    return np.divide(a - b, a + b, out=np.zeros_like(a), where=(a + b) > 0)


def nbr(r):
    return nd(r["B8A"], r["B12"])


def quemado_nbr(r, umbral=-0.1):
    """Detector ingenuo de área quemada de R09: NBR(B8A, B12) < −0,1 en una sola fecha."""
    return nbr(r) < umbral


def fuego_benchmark(r, b12_saturado=None):
    """Regla de fuego activo del benchmark (arXiv 2609.16199) tal como la implementa R01. En el escenario 1, un B12
    en 255 (ρ12 ≥ 0,79) cuenta como semilla, la mejora de R01 (render-a-reflectancia.md §5)."""
    sat = np.zeros(r["B12"].shape, bool) if b12_saturado is None else b12_saturado
    return regla_fuego_con_saturados(r["B12"], r["B8A"], sat)


def escenario1(e, calidad_jpeg=None):
    """Las cinco bandas que se recuperan de las dos capas por defecto de Copernicus Browser (True Color "L2A
    optimized" y SWIR HighlightCompressVisualizer) con las inversas de R01. calidad_jpeg=90 simula su descarga
    por defecto. Devuelve (bandas, extra); extra trae las imágenes uint8, sus saturados y el B12 en 255."""
    tc = render.a_8bit(render.cb_optimizado(np.stack([e.r[b] for b in ("B04", "B03", "B02")], -1)))
    sw = render.a_8bit(render.hcv(np.stack([e.r[b] for b in ("B12", "B8A", "B04")], -1)))
    tc[~e.valid], sw[~e.valid] = 0, 0  # sin dato en negro, como en los casos de prueba
    if calidad_jpeg:
        tc, sw = jpeg(tc, quality=calidad_jpeg), jpeg(sw, quality=calidad_jpeg)
    rtc, sat_tc = render.inv_cb_optimizado(tc)
    rsw, sat_sw = render.inv_hcv(sw)
    bandas = {"B04": rtc[..., 0], "B03": rtc[..., 1], "B02": rtc[..., 2], "B12": rsw[..., 0], "B8A": rsw[..., 1]}
    return ({b: v.astype(np.float32) for b, v in bandas.items()},
            SimpleNamespace(tc=tc, swir=sw, sat_tc=sat_tc, sat_swir=sat_sw, b12_255=sw[..., 0] == 255))


def componentes(m):
    """Componentes conexos en 8-vecindad: (etiquetas, número, tamaño en px de cada uno)."""
    lab, n = ndi.label(m, np.ones((3, 3), bool))
    return lab, n, np.bincount(lab.ravel(), minlength=n + 1)[1:]


def asignar(m, tipos):
    """Reparte los píxeles de m entre tipos (nombre -> máscara), cada píxel al primero que lo cubre, en orden."""
    resto, out = np.asarray(m, bool).copy(), {}
    for nombre, t in tipos.items():
        out[nombre] = int((resto & t).sum())
        resto &= ~t
    out["sin_explicar"] = int(resto.sum())
    return out


def llamas_40m(metricas):
    """Recuento desde el recall exacto de R09; dist_m solo sirve para mostrar distancias."""
    total = metricas["n_ref"]
    aciertos = round(metricas.get(40, {}).get("recall", 0) * total)
    return f"{aciertos}/{total}"


def evaluar(ev, quemado=None, fuego=None, k=1):
    """Métricas de R09 en el dominio de EMS y falsos positivos en toda la imagen (fuera_de_ems) para un evento.
    Las máscaras van en la malla de la escena del evento, o en esa malla reducida k veces (entradas *60).
    Zona gris: lo válido que no es dominio ni fuera_de_ems (humo sin analizar, márgenes, otras AOI e incendios que EMS
    absorbió después). Ninguna métrica la puntúa, así que se da lo que queda en ella y cuánto cae en algo que algún
    producto de EMS da como quemado: si un filtro se lo come, puede estar quitando quemado real."""
    nombre, _ = EVENTOS[ev]
    t, valid, fuera = verdad(ev, k), reducir(escena(nombre).valid, k), fuera_de_ems(nombre, k=k)
    ha = t["px_m"] ** 2 / 1e4
    gris = valid & ~t["domain"] & ~fuera
    out = {}
    if quemado is not None:
        q = np.asarray(quemado, bool) & valid
        _, n, tam = componentes(q & fuera)
        out["quemado"] = {k: round(float(v), 4) for k, v in r09_ref.burned_area_metrics(q, t).items()} | {
            "iou_sin_borde": round(float(r09_ref.burned_area_metrics(q, t, buffer_px=1)["iou"]), 4),
            "fp_fuera_ha": round(float((q & fuera).sum() * ha), 1), "fp_fuera_componentes": int(n),
            "fp_fuera_ha_grandes": round(float(tam[tam >= math.ceil(GRANDE_HA / ha - 1e-9)].sum() * ha), 1),
            "gris_ha": round(float((q & gris).sum() * ha), 1),
            "gris_en_quemado_ems_ha": round(float((q & gris & quemado_ems(nombre, k)).sum() * ha), 1)}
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


ENTRADAS = ("bandas", "png", "jpg90")  # bandas.tif (escenarios 3 y 4) o las dos capas por defecto (1 y 2)
# La descarga por defecto real (R12): ~60 m/px por vecino más próximo, y su JPEG sale con calidad 92 y 4:2:0
ENTRADAS_60 = ("png60", "jpg60")
_CALIDAD = {"bandas": None, "png": None, "jpg90": 90, "png60": None, "jpg60": 92}


@lru_cache(maxsize=3)  # cada entrada aproximada son ~260 MB
def contexto(clave, entrada="bandas"):
    """Lo que un filtro puede mirar de un evento (clave de EVENTOS) o de una escena (su nombre) con una entrada.
    bandas: las 7 bandas y la SCL. png y jpg90: solo las cinco bandas aproximadas, sin SCL. png60 y jpg60: lo mismo a
    60 m (k = 3): los datos de la malla nativa (previa, aux, verdad) se llevan a la del contexto con reducir(a, c.k).
    Trae ya calculados los detectores ingenuos: quemado (NBR < −0,1) y fuego (regla del benchmark)."""
    nombre = EVENTOS[clave][0] if clave in EVENTOS else clave
    e, k = escena(nombre), 3 if entrada in ENTRADAS_60 else 1
    if k > 1:
        e = SimpleNamespace(**vars(e) | dict(r={b: reducir(v, k) for b, v in e.r.items()}, scl=reducir(e.scl, k),
                                             valid=reducir(e.valid, k), T=e.T * Affine.scale(k),
                                             shape=reducir(e.valid, k).shape))
    if entrada == "bandas":
        b, extra, scl = e.r, None, e.scl
    else:
        (b, extra), scl = escenario1(e, _CALIDAD[entrada]), None
    return SimpleNamespace(clave=clave, escena=nombre, zona=nombre.split("/")[0], entrada=entrada, k=k, b=b,
                           extra=extra, scl=scl, valid=e.valid, T=e.T, crs=e.crs, shape=e.shape,
                           quemado=quemado_nbr(b) & e.valid,
                           fuego=fuego_benchmark(b, None if extra is None else extra.b12_255) & e.valid)


@cache
def aux(zona):
    """Datos públicos de una zona en su malla (los descarga auxiliares.py): MDT en m, clase de WorldCover 2021 y
    sol de cada escena ({escena: {azimut, elevacion}} en grados)."""
    with rasterio.open(AUX / zona / "mdt.tif") as s:
        mdt = s.read(1)
    with rasterio.open(AUX / zona / "worldcover.tif") as s:
        wc = s.read(1)
    return SimpleNamespace(mdt=mdt, worldcover=wc, sol=json.loads((AUX / zona / "sol.json").read_text()))


EXTERNOS = {"previa", "mdt", "worldcover", "sol"}  # datos públicos: solo escenarios 2 y 4


def escenarios(necesita):
    """En qué escenarios del README funciona un filtro según lo que necesita: 'cinco' (las cinco bandas de los PNG),
    'bandas' (B08, B11 o SCL, que solo traen los datos completos) o datos públicos (EXTERNOS)."""
    completos = "bandas" in necesita
    if set(necesita) & EXTERNOS:
        return (4,) if completos else (2, 4)
    return (3, 4) if completos else (1, 2, 3, 4)


def medir(filtros, claves=tuple(EVENTOS), entradas=ENTRADAS):
    """Cada filtro solo, frente a la línea base, con las métricas de evaluar() y su tiempo en una escena entera.
    Un filtro es dict(nombre, aplica='quemado'|'fuego', necesita={...}, f=contexto -> máscara de lo que QUITA).
    Con sustituye=True, f devuelve el detector nuevo entero (puede añadir píxeles, como un cierre o una corrección).
    La previa y los datos públicos se cargan antes de cronometrar: su lectura no es del filtro."""
    import time
    out = {}
    for ev in claves:
        for entrada in entradas:
            c = contexto(ev, entrada)
            res = out.setdefault(ev, {}).setdefault(entrada, {"base": evaluar(ev, c.quemado, c.fuego, c.k)})
            for flt in filtros:
                if entrada != "bandas" and "bandas" in flt["necesita"]:
                    continue
                if "previa" in flt["necesita"]:
                    previa(ev)
                if set(flt["necesita"]) & {"mdt", "worldcover", "sol"}:
                    aux(c.zona)
                t0 = time.perf_counter()
                m = np.asarray(flt["f"](c), bool)
                dt = time.perf_counter() - t0
                det = c.quemado if flt["aplica"] == "quemado" else c.fuego
                nuevo = m & c.valid if flt.get("sustituye") else det & ~m
                res[flt["nombre"]] = evaluar(ev, **{flt["aplica"]: nuevo}, k=c.k) | {
                    "segundos": round(dt, 3), "px_quitados": int((det & ~nuevo).sum()),
                    "px_anadidos": int((nuevo & ~det).sum())}
    return out


def linea_base():
    """Detectores ingenuos con bandas (escenarios 3 y 4) y desde las capas por defecto (escenario 1, PNG y JPEG)."""
    return {ev: {entrada: evaluar(ev, (c := contexto(ev, entrada)).quemado, c.fuego) for entrada in ENTRADAS}
            for ev in EVENTOS}


if __name__ == "__main__":
    z = np.zeros((6, 6), bool)
    a, b = z.copy(), z.copy()
    a[1:3, 1:3], b[2:5, 2:5] = True, True
    assert asignar(a | b, {"a": a, "b": b}) == {"a": 4, "b": 8, "sin_explicar": 0}
    assert asignar(a, {"b": b})["sin_explicar"] == 3
    assert componentes(a | b)[1] == 1 and componentes(a)[2].tolist() == [4]
    assert nd(np.array([3.0, 0.0]), np.array([1.0, 0.0])).tolist() == [0.5, 0.0]
    assert escenarios({"cinco"}) == (1, 2, 3, 4) and escenarios({"cinco", "mdt"}) == (2, 4)
    assert escenarios({"bandas"}) == (3, 4) and escenarios({"bandas", "previa"}) == (4,)
    if not (S2 / PREVIA).exists():
        sys.exit("autocomprobación OK (sin data/external: solo la parte sintética)")

    # El escenario 1 en memoria reproduce el caso cb-por-defecto de R01 (scripts/generar_casos.py)
    from PIL import Image
    _, x = escenario1(escena(EVENTOS["24jul"][0]))
    caso = DATOS / "casos/sierra-oeste-2026-07-24/cb-por-defecto"
    for img, mio in (("true_color", x.tc), ("swir", x.swir)):
        distinto = np.mean(np.asarray(Image.open(caso / f"{img}.png").convert("RGB")) != mio)
        assert distinto < 1e-3, (img, distinto)

    # El desfase de R07 está bien aplicado: la previa movida con el signo correcto se parece más a la fecha del
    # evento que movida con el contrario (las dos pasan por la misma interpolación). En el 26 jul S2B no compensa.
    for ev, (nombre, _) in EVENTOS.items():
        (dx, dy), e, cruda = DESFASE[ev], escena(nombre), escena(PREVIA)
        d = dict(bien=_llevar(cruda, dx, dy), mal=_llevar(cruda, -dx, -dy), cruda=cruda) if dx or dy else \
            dict(bien=cruda, mal=_llevar(cruda, 0.19, -0.06), cruda=cruda)  # 26 jul: sin corregir frente a corregir
        ok = e.valid & np.logical_and.reduce([p.valid for p in d.values()]) \
            & ~ndi.binary_dilation(verdad(ev)["burned"], iterations=3)
        c = {k: float(np.corrcoef(e.r["B8A"][ok], p.r["B8A"][ok])[0, 1]) for k, p in d.items()}
        assert c["bien"] > c["mal"], (ev, c)
        print(f"{ev}: correlación de B8A con la previa " + ", ".join(f"{k} {v:.4f}" for k, v in c.items()))

    base = linea_base()
    assert abs(base["24jul"]["bandas"]["quemado"]["iou"] - 0.709) < 0.002  # metodologia-operativa.md §5
    assert abs(base["26jul"]["bandas"]["quemado"]["iou"] - 0.761) < 0.002
    nada = dict(nombre="nada", aplica="quemado", necesita={"cinco"}, f=lambda c: np.zeros(c.shape, bool))
    todo = dict(nombre="todo", aplica="fuego", necesita={"cinco"}, f=lambda c: np.ones(c.shape, bool))
    igual = dict(nombre="igual", aplica="quemado", necesita={"cinco"}, sustituye=True, f=lambda c: c.quemado)
    m = medir([nada, todo, igual], claves=("24jul",), entradas=("bandas",))["24jul"]["bandas"]
    assert m["nada"]["quemado"] == m["base"]["quemado"] == m["igual"]["quemado"] and m["nada"]["px_quitados"] == 0
    assert m["todo"]["fuego"]["px"] == 0 and m["todo"]["fuego"]["llamas_40m"] == "0/9"
    # A 60 m (k = 3) la verdad conserva el área de EMS y la línea base se puede comparar con la de 20 m
    for ev in EVENTOS:
        assert abs(verdad(ev, 3)["a_ref_ha"] / verdad(ev)["a_ref_ha"] - 1) < 0.01, ev
    for ev in EVENTOS:
        for entrada in ENTRADAS_60:
            c = contexto(ev, entrada)
            base[ev][entrada] = evaluar(ev, c.quemado, c.fuego, c.k)
    contexto.cache_clear()
    (AQUI / "linea_base.json").write_text(json.dumps(base, indent=1, ensure_ascii=False))
    print(json.dumps(base, indent=1, ensure_ascii=False))
    print("autocomprobación OK")
