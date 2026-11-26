# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "rasterio>=1.4", "shapely>=2", "pyproj", "scipy", "pillow>=10"]
# ///
"""R05, familia «cicatriz»: áreas quemadas de verdad que no son de este incendio. El fuego que ya ardía en la
previa (16 jul), las cicatrices de años anteriores (perímetros de EFFIS 2018-2025, entre ellas las de Navaluenga y
Las Navas del Marqués de 2025) y los quemados frescos ajenos.

Uso (desde la raíz del repo):
    uv run research/prototipos/r5-falsos-positivos/cicatriz.py            # autocomprobación, catálogo y filtros
    uv run research/prototipos/r5-falsos-positivos/cicatriz.py --rapido   # solo 24 jul con bandas, sin escribir
    uv run research/prototipos/r5-falsos-positivos/cicatriz.py --fechar   # fecha y delimita las cicatrices de 2025
Escribe resultados_cicatriz.json: el catálogo a 20 m y los filtros y su sensibilidad (umbral a ±20 %) a 20 y 60 m.
La primera vez baja la severidad de EFFIS 2018-2025 (~2 min) a una caché local ($R05_CACHE o el directorio
temporal); sin conexión, el catálogo sale sin esa etiqueta.
"""

import json
import os
import sys
import tempfile
import urllib.request
from functools import cache
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.warp import reproject, transform_bounds
from rasterio.windows import from_bounds
from pyproj import Transformer
from scipy import ndimage as ndi

from comun import (AQUI, ENTRADAS, ENTRADAS_60, EVENTOS, PREVIA, S2, asignar, aux, componentes, contexto, escena,
                   escenarios, fuego_benchmark, fuera_de_ems, medir, nbr, previa, quemado_ems, r09_ref, reducir, verdad)

EFFIS = "https://data.effis.emergency.copernicus.eu/effis/applications/data-and-services/severity_{}.tiff"
EFFIS_ANOS = range(2018, 2026)  # los que EFFIS publica en ráster (data-and-services): uno por año, 30 días tras cada fuego
CACHE = Path(os.environ.get("R05_CACHE") or Path(tempfile.gettempdir()) / "r05-cicatriz")
MIN_PX = 125  # 5 ha a 20 m: lo menor que cartografía EFFIS con Sentinel-2 (metodologia-operativa.md §1.3)
SIN_QUEMAR, MODERADO = 0.1, 0.27  # dNBR de Key y Benson (2006), los de EFFIS: < 0,1 sin quemar; ≥ 0,27 moderada
STAC = "https://earth-search.aws.element84.com/v1/search"
# Cicatrices de 2025, para fecharlas sin EFFIS: ventana de la malla y fechas de Sentinel-2 antes y después
CIC2025 = {"las_navas_8ago2025": ((slice(100, 450), slice(2500, 2800)), ("2025-08-01", "2025-08-08"), ("2025-08-20", "2025-09-10")),
           "navaluenga_18jul2025": ((slice(850, 1350), slice(800, 1350)), ("2025-07-08", "2025-07-17"), ("2025-07-25", "2025-08-06"))}


def brillo(b):
    return (b["B02"] + b["B03"] + b["B04"]) / 3


def bai(b):
    """BAI de Chuvieco et al. (2002): inversa de la distancia al punto del carbón (rojo 0,1; NIR 0,06)."""
    return 1 / np.maximum((0.1 - b["B04"]) ** 2 + (0.06 - b["B8A"]) ** 2, 1e-6)


def unidos(m, semillas):
    """Componentes de m que tocan alguna semilla."""
    lab, _, _ = componentes(m)
    return np.isin(lab, np.unique(lab[semillas & m]))


def lejos_del_frente(quemado, fuego, d_px, k=4):
    """Componentes quemados que no llegan a d_px del quemado unido al fuego activo (el frente y lo que ha quemado
    detrás de él). Por componentes y no por píxeles: un quemado grande que se acerca al frente se queda entero.
    Sin fuego activo sobre lo quemado no hay frente al que medir y no quita nada."""
    lab, _, _ = componentes(quemado)
    frente = np.isin(lab, np.unique(lab[fuego & quemado]))
    if not frente.any():
        return np.zeros_like(quemado)
    # shortcut: distancia entre celdas de k px (error < k·√2 px); con _celda(), 113 m a 20 m y exacta a 60 m
    H, W = frente.shape
    g = np.pad(frente, ((0, -H % k), (0, -W % k)))
    g = g.reshape(g.shape[0] // k, k, g.shape[1] // k, k).any((1, 3))
    cerca = np.repeat(np.repeat(ndi.distance_transform_edt(~g) * k <= d_px, k, 0), k, 1)[:H, :W]
    return quemado & ~np.isin(lab, np.unique(lab[cerca & quemado]))


def sin_carbon(quemado, fuego, b, rel=0.3):
    """Componentes no unidos al frente con menos carbón que él: su mediana de BAI no llega a rel veces la del
    quemado unido al fuego activo de la misma imagen. Se calibra con la propia imagen, sin umbral absoluto."""
    lab, n, _ = componentes(quemado)
    frente = np.isin(lab, np.unique(lab[fuego & quemado]))
    if not frente.any():
        return np.zeros_like(quemado)
    B = bai(b)
    viejo = ndi.mean(B >= rel * np.median(B[frente]), lab, np.arange(1, n + 1)) < 0.5  # mediana bajo el umbral
    return np.isin(lab, 1 + np.flatnonzero(viejo)) & ~frente


def ajenos_previos(p):
    """Lo ya quemado en la previa unido a un fuego activo de la previa: un incendio anterior al evento."""
    return unidos((nbr(p.r) < -0.1) & p.valid, fuego_benchmark(p.r) & p.valid)


def perdida_vegetal(q0, wc):
    """Arbolado o matorral en 2021 (WorldCover) que ya parecía quemado en la previa, en manchas de ≥ 5 ha."""
    lab, _, tam = componentes(q0 & np.isin(wc, (10, 20)))
    return np.isin(lab, 1 + np.flatnonzero(tam >= MIN_PX))


@cache
def effis(zona):
    """Año del último quemado de EFFIS 2018-2025 en la malla de la zona (0 = ninguno). Baja una vez la ventana de
    cada año (el ráster va en tiras de una fila: GDAL solo lee las de la ventana) y la guarda en CACHE."""
    with rasterio.open(sorted((S2 / zona).glob("*/bandas.tif"))[0]) as s:  # las escenas de una zona comparten malla
        T, crs, shape = s.transform, s.crs, s.shape
        caja = np.add(transform_bounds(crs, "EPSG:4326", *s.bounds), (-0.02, -0.02, 0.02, 0.02))
    ano = np.zeros(shape, np.uint16)
    for y in EFFIS_ANOS:
        f = CACHE / zona / f"effis_{y}.tif"
        if not f.exists():
            try:
                with rasterio.Env(GDAL_HTTP_MULTIRANGE="YES", GDAL_HTTP_MERGE_CONSECUTIVE_RANGES="YES"), \
                        rasterio.open("/vsicurl/" + EFFIS.format(y)) as s:
                    w = from_bounds(*caja, s.transform).round_offsets().round_lengths()
                    a, Tw, crs_w = s.read(1, window=w), s.window_transform(w), s.crs
            except rasterio.errors.RasterioIOError as err:
                print(f"EFFIS {y} no disponible, sin esa etiqueta: {err}")
                continue
            f.parent.mkdir(parents=True, exist_ok=True)
            parte = f.with_suffix(".part")  # una descarga cortada no se queda como buena
            with rasterio.open(parte, "w", driver="GTiff", crs=crs_w, transform=Tw, width=a.shape[1],
                               height=a.shape[0], count=1, dtype=a.dtype, nodata=0, compress="deflate") as d:
                d.write(a, 1)
            parte.rename(f)
        with rasterio.open(f) as s:
            a = np.zeros(shape, np.uint8)
            reproject(s.read(1), a, src_transform=s.transform, src_crs=s.crs, dst_transform=T, dst_crs=crs,
                      resampling=Resampling.max)
        ano[a > 0] = y
    return ano


def _previa(c):
    """La previa en la malla de c: alineada con el evento (R07) o PREVIA, y reducida como c en las entradas a 60 m."""
    p = previa(c.clave) if c.clave in EVENTOS else escena(PREVIA)
    if c.k == 1:
        return p
    return SimpleNamespace(r={b: reducir(v, c.k) for b, v in p.r.items()}, scl=reducir(p.scl, c.k),
                           valid=reducir(p.valid, c.k))


def _celda(c):
    """Celda de lejos_del_frente en px de la malla de c: ~80 m (4 px a 20 m; 1 px, distancia exacta, a 60 m, donde
    4 px serían 240 m y el error llegaría a ±340 m sobre 1 km)."""
    return max(1, round(80 / abs(c.T.a)))


def umbral_suelo(p, q0, wc, huella):
    """Brillo visible desde el que una cicatriz ya no se distingue del suelo desnudo: el cuartil inferior de los
    cultivos y suelos desnudos de WorldCover que ya parecían quemados en la previa, fuera de toda huella."""
    return float(np.percentile(brillo(p.r)[q0 & np.isin(wc, (40, 60)) & ~huella], 25))


def identificar(c):
    """Subtipos de la familia en la malla de c, en el orden de prioridad de asignar(). Solo etiqueta: usa la previa,
    WorldCover y EFFIS. Las cicatrices necesitan una huella (EFFIS o pérdida de vegetación desde 2021) y parecer ya
    quemadas en la previa; las tan claras como el suelo desnudo son de la familia «suelo» y van aparte."""
    p = _previa(c)
    q0, wc, vis0 = (nbr(p.r) < -0.1) & p.valid, aux(c.zona).worldcover, brillo(p.r)
    aj, ef, perd = ajenos_previos(p), effis(c.zona) > 0, perdida_vegetal(q0, wc)
    vieja = (ef | perd) & q0 & ~aj & (wc != 80)
    suelo = vis0 >= umbral_suelo(p, q0, wc, ef | perd)
    nube = np.isin(p.scl, (3, 8, 9, 10))  # sombra de nube, nubes y cirros en la previa: ahí el dNBR no vale
    return {"ajeno_previa": aj, "cicatriz_effis": vieja & ef & ~suelo, "cicatriz_sin_effis": vieja & ~ef & ~suelo,
            "cicatriz_como_suelo": vieja & suelo,
            # el carbón oscurece; la cosecha o el suelo que se seca aclaran
            "fresco_posterior": p.valid & ~nube & (wc != 80) & (nbr(p.r) - nbr(c.b) >= MODERADO) & (brillo(c.b) < vis0)}


def _dnbr(c):
    p = _previa(c)
    return p.valid, nbr(p.r) - nbr(c.b)


FILTROS = [
    dict(nombre="previa_ya_quemada", aplica="quemado", necesita={"cinco", "previa"},
         f=lambda c: (p := _previa(c)).valid & (nbr(p.r) < -0.1)),
    dict(nombre="dnbr<0,1", aplica="quemado", necesita={"cinco", "previa"},
         f=lambda c: (v := _dnbr(c))[0] & (v[1] < SIN_QUEMAR)),
    dict(nombre="dnbr<0,27", aplica="quemado", necesita={"cinco", "previa"},
         f=lambda c: (v := _dnbr(c))[0] & (v[1] < MODERADO)),
    # distancias en metros: en el escenario 1, sin escala, hay que suponer el píxel (~60 m en la descarga por defecto)
    dict(nombre="lejos_del_frente_1km", aplica="quemado", necesita={"cinco"},
         f=lambda c: lejos_del_frente(c.quemado, c.fuego, 1000 / abs(c.T.a), _celda(c))),
    dict(nombre="lejos_del_frente_2km", aplica="quemado", necesita={"cinco"},
         f=lambda c: lejos_del_frente(c.quemado, c.fuego, 2000 / abs(c.T.a), _celda(c))),
    dict(nombre="bai<30", aplica="quemado", necesita={"cinco"}, f=lambda c: bai(c.b) < 30),
    dict(nombre="bai<80", aplica="quemado", necesita={"cinco"}, f=lambda c: bai(c.b) < 80),
    dict(nombre="componente_sin_carbon", aplica="quemado", necesita={"cinco"},
         f=lambda c: sin_carbon(c.quemado, c.fuego, c.b)),
    # lejos del frente solo no basta: quita también focos del mismo episodio sin llama visible; con carbón, se quedan
    dict(nombre="lejos_1km_y_sin_carbon", aplica="quemado", necesita={"cinco"},
         f=lambda c: lejos_del_frente(c.quemado, c.fuego, 1000 / abs(c.T.a), _celda(c))
         & sin_carbon(c.quemado, c.fuego, c.b)),
]
# Sensibilidad: los recomendados con su umbral un 20 % por debajo y por encima. Solo se miden, sin catálogo.
SENSIBILIDAD = [
    *(dict(nombre=f"dnbr<{x:g}".replace(".", ","), aplica="quemado", necesita={"cinco", "previa"},
           f=lambda c, x=x: (v := _dnbr(c))[0] & (v[1] < x)) for x in (0.08, 0.12)),
    *(dict(nombre=f"previa_ya_quemada<{y:g}".replace(".", ","), aplica="quemado", necesita={"cinco", "previa"},
           f=lambda c, y=y: (p := _previa(c)).valid & (nbr(p.r) < y)) for y in (-0.08, -0.12)),
    *(dict(nombre=f"componente_sin_carbon_{r:g}".replace(".", ","), aplica="quemado", necesita={"cinco"},
           f=lambda c, r=r: sin_carbon(c.quemado, c.fuego, c.b, r)) for r in (0.24, 0.36)),
    *(dict(nombre=f"lejos_del_frente_{d}m", aplica="quemado", necesita={"cinco"},
           f=lambda c, d=d: lejos_del_frente(c.quemado, c.fuego, d / abs(c.T.a), _celda(c))) for d in (800, 1200)),
]


def ejemplos(c, m, n=2):
    """Centro (lat, lon) y área de los n mayores componentes de m, para ir a mirarlos."""
    lab, _, tam = componentes(m)
    ids = 1 + np.argsort(tam)[::-1][:n]
    inv = Transformer.from_crs(c.crs, "EPSG:4326", always_xy=True)
    return [dict(zip(("lon", "lat"), np.round(inv.transform(*(c.T * (x + 0.5, y + 0.5))), 4).tolist()), ha=round(tam[i - 1] * 0.04, 1))
            for i, (y, x) in zip(ids, ndi.center_of_mass(m, lab, ids))]


def catalogo(ev, entrada):
    """FP del área quemada (y del fuego fuera de EMS) repartidos entre los subtipos, en ha, por zona: dominio de EMS,
    fuera de EMS, «limbo» (ni dominio ni fuera: la zona gris de evaluar(), que no entra en IoU ni en fp_fuera) y la
    parte del limbo que algún producto de EMS da como quemada (su gris_en_quemado_ems)."""
    c, t = contexto(ev, entrada), verdad(ev)
    fu, ha = fuera_de_ems(c.escena), t["px_m"] ** 2 / 1e4
    tipos = identificar(c)
    zonas = {"dominio": c.quemado & t["domain"] & ~t["burned"], "fuera": c.quemado & fu,
             "limbo": c.quemado & ~t["domain"] & ~fu}
    zonas["limbo_en_quemado_ems"] = zonas["limbo"] & quemado_ems(c.escena)
    out = {z: {k: round(v * ha, 1) for k, v in asignar(m, tipos).items()} | {"total": round(float(m.sum() * ha), 1)}
           for z, m in zonas.items()}
    out["ejemplos"] = {z: {k: ejemplos(c, m & tp) for k, tp in tipos.items() if (m & tp).any()} for z, m in zonas.items()}
    quitado = {}
    for flt in FILTROS:
        q = np.asarray(flt["f"](c), bool)
        quitado[flt["nombre"]] = {z: {k: round(float((m & tp & q).sum() * ha), 1) for k, tp in tipos.items()}
                                  for z, m in zonas.items()}
    return out | {"fuego_fuera_px": asignar(c.fuego & fu, tipos)}, quitado


def sondeos():
    """Datos de contexto de los subtipos: el fuego del 16 jul (dónde cae y qué productos de EMS lo incluyen) y las
    cicatrices de EFFIS por año (ha en la escena y cuánto sale quemado cada fecha)."""
    import shapely
    p = escena(PREVIA)
    f16 = fuego_benchmark(p.r) & p.valid
    rr, cc = np.nonzero(f16)
    lon, lat = Transformer.from_crs(p.crs, "EPSG:4326", always_xy=True).transform(*(p.T * (cc.mean() + .5, rr.mean() + .5)))
    punto = shapely.Point(lon, lat)
    capas = sorted(r09_ref.EMS.glob("*/*_observedEventA_v1.json"))
    out = {"fuego_previa": {"px_fuego": int(f16.sum()), "lat": round(lat, 4), "lon": round(lon, 4),
                            "quemado_previa_ha": round(float(ajenos_previos(p).sum() * 0.04), 1),
                            "ems_que_lo_incluyen": sorted({f.parent.name for f in capas for x in json.loads(f.read_text())[
                                "features"] if x.get("geometry") and shapely.geometry.shape(x["geometry"]).contains(punto)})}}
    for ev in EVENTOS:
        c = contexto(ev, "bandas")
        m = c.quemado & unidos(c.quemado, ajenos_previos(previa(ev)))
        d = (ndi.distance_transform_edt(~unidos(c.quemado, c.fuego))[m] * abs(c.T.a)).min() if m.any() else None
        out["fuego_previa"][ev] = {"quemado_ha": round(float(m.sum() * 0.04), 1),
                                   "distancia_al_frente_m": None if d is None else round(float(d))}  # 26 jul S2B no lo cubre
    ano, q0 = effis(p.nombre.split("/")[0]), (nbr(p.r) < -0.1) & p.valid
    wc = aux(p.nombre.split("/")[0]).worldcover
    out["umbral_suelo_brillo"] = round(umbral_suelo(p, q0, wc, (ano > 0) | perdida_vegetal(q0, wc)), 3)
    out["effis"] = {}
    for y in EFFIS_ANOS:
        m = (ano == y) & p.valid
        if m.any():
            out["effis"][y] = {"ha": round(float(m.sum() * 0.04)), "nbr<-0,1_previa_ha": round(float((m & q0).sum() * 0.04)),
                               **{f"nbr<-0,1_{ev}_ha": round(float((m & contexto(ev).quemado).sum() * 0.04)) for ev in EVENTOS},
                               **{f"quemado_ems_{ev}_ha": round(float((m & verdad(ev)["burned"]).sum() * 0.04)) for ev in EVENTOS},
                               "manchas": ejemplos(p, m, 3)}
    return out


def _s2(v, desde, hasta):
    """Bandas de la escena Sentinel-2 L2A (Earth Search) menos nubosa entre dos fechas en la ventana v (filas,
    columnas) de la malla de la previa, con su máscara sin nubes. La primera que tenga ≥ 95 % de la ventana limpia."""
    p = escena(PREVIA)
    (x0, y1), (x1, y0) = p.T * (v[1].start, v[0].start), p.T * (v[1].stop, v[0].stop)
    q = {"collections": ["sentinel-2-c1-l2a"], "bbox": list(transform_bounds(p.crs, "EPSG:4326", x0, y0, x1, y1)),
         "datetime": f"{desde}T00:00:00Z/{hasta}T23:59:59Z", "limit": 50}
    req = urllib.request.Request(STAC, json.dumps(q).encode(), {"Content-Type": "application/json"})
    for it in sorted(json.load(urllib.request.urlopen(req, timeout=60))["features"],
                     key=lambda i: i["properties"]["eo:cloud_cover"]):
        if not str(it["properties"].get("proj:code", it["properties"].get("proj:epsg"))).endswith("32630"):
            continue  # misma zona UTM que la malla: la ventana cae en píxeles enteros
        b = {}
        for a, n in (("blue", "B02"), ("green", "B03"), ("red", "B04"), ("nir08", "B8A"), ("swir22", "B12"), ("scl", "SCL")):
            with rasterio.open("/vsicurl/" + it["assets"][a]["href"]) as s:
                x = s.read(1, window=from_bounds(x0, y0, x1, y1, s.transform), boundless=True, fill_value=0,
                           out_shape=(v[0].stop - v[0].start, v[1].stop - v[1].start)).astype(np.float32)
            rb = it["assets"][a].get("raster:bands", [{}])[0]
            b[n] = x if n == "SCL" else x * rb.get("scale", 1e-4) + rb.get("offset", -0.1)
        limpio = np.isin(b["SCL"], (4, 5, 6, 7))
        if limpio.mean() > 0.95:
            return it["id"], b, limpio
    raise LookupError(f"sin escena limpia entre {desde} y {hasta}")


def fechar():
    """Las dos cicatrices de 2025, con Sentinel-2 de Earth Search y sin EFFIS: la serie que fecha la de Las Navas (la
    mancha rojiza del 21 jul) y, para las dos, su huella con el dNBR de 2025 (≥ 0,27, manchas de ≥ 5 ha), cuánto
    coincide con EFFIS 2025 y cuánto de su FP del 24 jul reconoce identificar()."""
    p = escena(PREVIA)
    v = CIC2025["las_navas_8ago2025"][0]
    lab, _, tam = componentes(((nbr(p.r) < -0.1) & p.valid)[v])
    mancha = np.isin(lab, 1 + np.flatnonzero(tam >= MIN_PX))
    anillo = ndi.binary_dilation(mancha, iterations=15) & ~ndi.binary_dilation(mancha, iterations=3)
    print(f"Las Navas: mancha de la previa {mancha.sum() * 0.04:.0f} ha; serie (mediana en la mancha | NBR del anillo)")
    for f in ("2025-07-28", "2025-08-08", "2025-08-10", "2025-09-17", "2026-02-26", "2026-07-03"):
        i, b, ok = _s2(v, f, f)
        m = mancha & ok
        print(f"  {f} {i}: NBR {np.median(nbr(b)[m]):+.2f} | anillo {np.median(nbr(b)[anillo & ok]):+.2f} | B8A "
              f"{np.median(b['B8A'][m]):.3f} B12 {np.median(b['B12'][m]):.3f} brillo {np.median(brillo(b)[m]):.3f}")
    c = contexto("24jul")
    tipos, fu = identificar(c), fuera_de_ems(c.escena)
    for nombre, (v, pre, post) in CIC2025.items():
        (_, b0, ok0), (_, b1, ok1) = _s2(v, *pre), _s2(v, *post)
        lab, _, tam = componentes(ok0 & ok1 & (nbr(b0) - nbr(b1) >= MODERADO))
        huella = np.zeros(p.shape, bool)
        huella[v] = np.isin(lab, 1 + np.flatnonzero(tam >= MIN_PX))
        fp = c.quemado & huella & fu
        print(f"{nombre}: huella {huella.sum() * 0.04:.0f} ha ({np.mean(effis(c.zona)[huella] == 2025):.0%} en EFFIS 2025);"
              f" NBR < −0,1 en la previa {(huella & (nbr(p.r) < -0.1)).sum() * 0.04:.0f}"
              f" ha; FP fuera de EMS el 24 jul {fp.sum() * 0.04:.0f} ha, de ellas "
              + ", ".join(f"{k} {n * 0.04:.1f}" for k, n in asignar(fp, tipos).items() if n))


if __name__ == "__main__":
    # Autocomprobación sintética
    z = np.zeros((40, 40), bool)
    a, b_, f = z.copy(), z.copy(), z.copy()
    a[5:10, 5:10], b_[30:35, 30:35], f[6, 6] = True, True, True
    assert (unidos(a | b_, f) == a).all() and not unidos(a | b_, z).any()
    assert abs(bai({"B04": np.array([0.1]), "B8A": np.array([0.16])})[0] - 100) < 1e-6
    lejos = lejos_del_frente(a | b_, f, 20)  # b_ está a ~28 px del frente a
    assert (lejos == b_).all() and not lejos_del_frente(a | b_, f, 40).any() and not lejos_del_frente(a | b_, z, 1).any()
    assert (lejos_del_frente(a | b_, f, 20, 1) == b_).all()  # celda de 1 px: la distancia exacta
    assert [_celda(SimpleNamespace(T=SimpleNamespace(a=px))) for px in (20.0, 60.0, -60.0)] == [4, 1, 1]
    carbon = {"B04": np.where(a, 0.1, 0.2), "B8A": np.where(a, 0.06, 0.25)}  # a es carbón; b_, suelo
    assert (sin_carbon(a | b_, f, carbon) == b_).all() and not sin_carbon(a | b_, z, carbon).any()
    q0 = a | b_
    wc = np.where(a, 10, 40)
    assert not perdida_vegetal(q0, wc).any()  # 25 px de arbolado < 5 ha
    grande = z.copy()
    grande[:, :20] = True
    assert perdida_vegetal(grande, np.full(z.shape, 20)).sum() == 800
    if "--fechar" in sys.argv:
        sys.exit(fechar())
    if not (S2 / PREVIA).exists():
        sys.exit("autocomprobación OK (sin data/external: solo la parte sintética)")

    rapido = "--rapido" in sys.argv
    claves, entradas = (("24jul",), ("bandas",)) if rapido else (tuple(EVENTOS), ENTRADAS)
    e60 = () if rapido else ENTRADAS_60  # los filtros también a 60 m, la descarga por defecto (R12)
    res = {"filtros_meta": {f["nombre"]: {"aplica": f["aplica"], "necesita": sorted(f["necesita"]),
                                          "escenarios": escenarios(f["necesita"])} for f in FILTROS},
           "catalogo": {}, "quitado_por_subtipo": {}, "filtros": {}, "sensibilidad": {}}
    sens = {f["nombre"] for f in SENSIBILIDAD}
    for ev in claves:
        for entrada in entradas:
            cat, quitado = catalogo(ev, entrada)
            res["catalogo"].setdefault(ev, {})[entrada] = cat
            res["quitado_por_subtipo"].setdefault(ev, {})[entrada] = quitado
            print(ev, entrada, json.dumps(cat, ensure_ascii=False))
        m = medir(FILTROS + SENSIBILIDAD, claves=(ev,), entradas=entradas + e60)[ev]  # una pasada por entrada
        res["filtros"][ev] = {e: {n: v for n, v in r.items() if n not in sens} for e, r in m.items()}
        res["sensibilidad"][ev] = {e: {n: v for n, v in r.items() if n in sens} for e, r in m.items()}
        contexto.cache_clear()  # libera las bandas aproximadas del evento antes del siguiente
    res["sondeos"] = sondeos()
    texto = json.dumps(res, indent=1, ensure_ascii=False)
    if rapido:
        print(texto)
    else:
        (AQUI / "resultados_cicatriz.json").write_text(texto)
        print(texto)
    print("OK")
