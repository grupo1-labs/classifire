"""R36: las islas sin quemar dentro del incendio, frente a Copernicus EMS, en los tres pares oficiales.

Uso, desde backend/:
  uv run python ../research/prototipos/r36-islas/islas.py medir <par> <escala>
  uv run python ../research/prototipos/r36-islas/islas.py recorte <par> <escala>

- <par>: madrid-avila, la-mierla-guadalajara o niebla-huelva (las carpetas de data/reto/).
- <escala>: `sin` (la supuesta de main, 60 m/px), `sin20` (la supuesta que se adoptó después, 20 m/px: se
  simula cambiando `scene.ASSUMED_SCALE_M`) o `reg` (la real, la del registro de R32).

La georreferencia de cada par es la del registro de R32 (`r32-agua-externa/examen/<par>/registro.json`). La
verdad, las delineaciones de EMS (`observedEventA`), como `r09_ref`: fracción a celdas de ≤ 5 m en el terreno
(k = lado del píxel / 5, hacia arriba) y dentro si es ≥ 0,5, solo en su dominio (AOI ∩ huella de la imagen − no
analizado).

Una isla es un hueco de los polígonos de área quemada de EMS, unidos antes, en vectorial; se lleva a la rejilla
como el quemado. Donde EMS es de antes de la imagen (Niebla, Los Gallardos y Nules), una isla cuenta solo si
tampoco está quemada en el producto siguiente, así que seguro que no ardía a la hora de la imagen; las que sí
arden después («inciertas») no cuentan ni como isla ni como perímetro.

Las hectáreas van siempre con el píxel real del registro (px_m_x × px_m_y), sea cual sea la escala del
análisis: se compara en el terreno.
"""

import json
import math
import sys
import time
from pathlib import Path

import numpy as np
import shapely
from rasterio.features import rasterize
from rasterio.transform import Affine
from scipy import ndimage as ndi
from shapely.geometry import shape

REPO = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(REPO / "backend"), str(REPO / "backend/src")]
import wildfire.core.scene as scene_module  # noqa: E402
from wildfire.core.detectors import LEVEL_CODES, REGISTRY, DetectionContext, check_requirements  # noqa: E402
from wildfire.core.detectors import burned_area as ba  # noqa: E402
from wildfire.core.measures.fire_perimeter import fire_perimeter  # noqa: E402
from wildfire.inputs import InputFile, load  # noqa: E402

AQUI = Path(__file__).resolve().parent
EXT = REPO / "data/external"
DATOS = EXT / "r36"  # las máscaras, fuera de git
EXAMEN = REPO / "research/prototipos/r32-agua-externa/examen"
CLASES = ((0, 1, "< 1 ha"), (1, 10, "1–10 ha"), (10, 50, "10–50 ha"), (50, float("inf"), "≥ 50 ha"))

PARES = {
    # EMS del 26 jul sobre la S2B; la imagen es del mismo día. Su zona analizada es la mitad este.
    "madrid-avila": dict(real=[("ems-emsr900", "AOI02_DEL_M2"), ("ems-emsr900", "AOI03_DEL_M2")], despues=[]),
    # EMS sobre la Sentinel-2 del 21 jul a las 10:56: la misma pasada que la imagen.
    "la-mierla-guadalajara": dict(real=[("ems-emsr898", "AOI01_DEL_M1")], despues=[]),
    # EMS del 8 ago a las 06:43 (Legion); la imagen, a las 11:20. M1 es del 9 ago.
    "niebla-huelva": dict(real=[("ems-emsr913", "AOI01_DEL_M0")], despues=[("ems-emsr913", "AOI01_DEL_M1")]),
}


# Fuera de muestra, congelados a las 18:05 (CONGELADO.md): la escala real es la de la escena, 20 m/px.
FUERA = {
    "fermoselle-2026-08-01": dict(
        carpeta=EXT / "sentinel2/ensayo-fermoselle-2026/2026-08-01_S2B", real=[("ems-emsr908", "AOI01_GRA_M0")],
        despues=[]),
    "sierra-oeste-2026-07-24": dict(
        carpeta=EXT / "casos/sierra-oeste-2026-07-24/png-lineal", real=[("ems-emsr900", "AOI03_DEL_M0")],
        despues=[]),
}
# Congelados a las 18:12 (CONGELADO.md): JPEG de la batería de R35, con su encuadre verdadero en EPSG:3857.
for _id, _real, _despues in (
    ("effis-561098", ("ems-emsr892", "AOI01_DEL_M0"), ("ems-emsr892", "AOI01_DEL_M1")),
    ("effis-570518", ("ems-emsr905", "AOI01_DEL_M2"), ("ems-emsr905", "AOI01_DEL_M3")),
):
    for _esc in ("12m", "24m"):
        FUERA[f"{_id}-{_esc}"] = dict(carpeta=EXT / f"r35/bateria/{_id}-{_esc}", real=[_real], despues=[_despues], r35=True)


S2 = EXT / "sentinel2"
PREVIAS = {  # la L2A anterior al incendio que hay en este PC (P4)
    "madrid-avila": S2 / "sierra-oeste-2026/2026-07-16_S2A",
    "sierra-oeste-2026-07-24": S2 / "sierra-oeste-2026/2026-07-16_S2A",
    "la-mierla-guadalajara": S2 / "la-mierla-2026/2026-07-06_S2B",
    "niebla-huelva": S2 / "niebla-2026/2026-08-05_S2A",
    "fermoselle-2026-08-01": S2 / "fermoselle-2026/2026-07-27_S2C",
}


def nbr_previo(carpeta, T, forma):
    """El NBR de la L2A previa en la rejilla del caso (bilineal) y dónde vale: con dato y sin nubes, sombras ni
    nieve en su SCL (vecino más cercano). Las bandas: B02, B03, B04, B08, B8A, B11, B12 y SCL, ×10000."""
    import rasterio
    from rasterio.warp import Resampling, reproject

    with rasterio.open(carpeta / "bandas.tif") as src:
        b8a, b12, scl = (np.zeros(forma, np.float32) for _ in range(3))
        for i, dst, how in ((5, b8a, Resampling.bilinear), (7, b12, Resampling.bilinear), (8, scl, Resampling.nearest)):
            reproject(rasterio.band(src, i), dst, dst_transform=Affine(*T), dst_crs=CRS, resampling=how,
                      dst_nodata=0)
    total = b8a + b12
    nbr = np.divide(b8a - b12, total, out=np.zeros_like(total), where=total > 0)
    ok = (total > 0) & ~np.isin(scl, (0, 1, 3, 8, 9, 10, 11))
    return nbr, ok


def registro(par):
    return json.loads((EXAMEN / par / "registro.json").read_text())


def archivos(par):
    if par in FUERA:
        d = FUERA[par]["carpeta"]
        if FUERA[par].get("r35"):
            return next(d.glob("*True_color.jpg")), next(d.glob("*SWIR.jpg"))
        return d / "true_color.png", d / "swir.png"
    d = REPO / "data/reto" / par
    return next(d.glob("*True_color.jpg")), next(d.glob("*SWIR.jpg"))


def rejilla(par):
    """(transform, crs, forma, lado real del píxel en m): la del registro en los oficiales y la de la escena en
    los de fuera (un caso sin recorte: la de sus bandas, escalada al tamaño del PNG)."""
    if par in PARES:
        reg = registro(par)
        return reg["transform"], reg["crs"], tuple(reg["forma"]), (reg["px_m_x"], reg["px_m_y"])
    import rasterio
    from PIL import Image
    d = FUERA[par]["carpeta"]
    if FUERA[par].get("r35"):
        v = json.loads((d / "verdad.json").read_text())
        return tuple(v["transform"]), v["crs"], (v["lado_px"][1], v["lado_px"][0]), (v["escala_m"], v["escala_m"])
    caso = d / "caso.json"
    fuente = REPO / json.loads(caso.read_text())["escena"] / "bandas.tif" if caso.exists() else d / "swir.tif"
    with rasterio.open(fuente) as s:
        T, crs, W, H = s.transform, s.crs.to_string(), s.width, s.height
    w, h = Image.open(d / "swir.png").size
    T = T * Affine.scale(W / w, H / h)
    return tuple(T)[:6], crs, (h, w), (abs(T.a), abs(T.e))


def proyectar(geoms, crs):
    if crs in ("EPSG:4326", "OGC:CRS84"):
        return geoms
    from pyproj import Transformer
    tr = Transformer.from_crs("OGC:CRS84", crs, always_xy=True)
    return [shapely.transform(g, lambda xy: np.column_stack(tr.transform(xy[:, 0], xy[:, 1]))) for g in geoms]


CRS = "EPSG:4326"  # el de la rejilla del caso que se mide; `cmd_medir` lo cambia


def capa(base, prod, layer):
    f = next((EXT / base / prod).glob(f"*_{layer}_v1.json"), None)
    feats = [x for x in json.loads(f.read_text())["features"] if x.get("geometry")] if f else []
    return proyectar([shape(x["geometry"]) for x in feats], CRS), [x["properties"] for x in feats]


def dominio(productos, T, forma):
    """AOI ∩ huella de la imagen − no analizado, como `r09_ref.ems_ground_truth_on`, en la rejilla del par."""
    doms = []
    for base, prod in productos:
        fp, props = capa(base, prod, "imageFootprintA")
        img = [g for g, q in zip(fp, props) if q.get("obj_type") == "Image Footprint"]
        na = capa(base, prod, "notAnalysedA")[0] + [g for g, q in zip(fp, props) if q.get("obj_type") != "Image Footprint"]
        d = shapely.union_all(capa(base, prod, "areaOfInterestA")[0])
        if img:
            d = d.intersection(shapely.intersection_all(img))
        if na:
            d = d.difference(shapely.union_all(na))
        doms.append(d)
    return rasterize(doms, forma, transform=Affine(*T), dtype="uint8").astype(bool)


def quemado(productos, T, forma, dom, k):
    """El quemado de EMS en la rejilla del caso (`fraccion`)."""
    return fraccion([g for base, prod in productos for g in capa(base, prod, "observedEventA")[0]], T, forma, dom, k)


def islas_ems(productos, T, forma, dom, k):
    """Las islas de EMS: los huecos de sus polígonos de área quemada, unidos antes (dos polígonos que se tocan
    también encierran un hueco), en vectorial y llevados a la rejilla como el quemado. Así una isla no depende de
    que un pasillo de un píxel la una al exterior en el ráster."""
    union = shapely.union_all([g for base, prod in productos for g in capa(base, prod, "observedEventA")[0]])
    polys = [union] if union.geom_type == "Polygon" else list(getattr(union, "geoms", []))
    huecos = [shapely.Polygon(r) for p in polys if p.geom_type == "Polygon" for r in p.interiors]
    return fraccion(huecos, T, forma, dom, k)


def fraccion(geoms, T, forma, dom, k):
    """Unas geometrías en la rejilla del caso como `r09_ref`: la fracción a 1/k de píxel (k = lado / 5 m, hacia
    arriba), y dentro si es ≥ 0,5, en el dominio."""
    out = np.zeros(forma, bool)
    if not geoms or not dom.any():
        return out
    rows, cols = np.nonzero(dom)
    r0, r1, c0, c1 = rows.min(), rows.max() + 1, cols.min(), cols.max() + 1
    t = Affine(*T) * Affine.translation(c0, r0) * Affine.scale(1 / k)
    fine = rasterize(geoms, ((r1 - r0) * k, (c1 - c0) * k), transform=t, dtype="uint8")
    out[r0:r1, c0:c1] = fine.reshape(r1 - r0, k, c1 - c0, k).mean(axis=(1, 3)) >= 0.5
    return out & dom


def escena(par, esc):
    """La escena y las detecciones como la app (el registro de detectores, en orden)."""
    scale = (registro(par)["px_m"] if par in PARES else rejilla(par)[3][0]) if esc == "reg" else None
    scene_module.ASSUMED_SCALE_M = 20.0 if esc == "sin20" else 60.0
    tc, sw = archivos(par)
    scene = load([InputFile(p.name, p.read_bytes()) for p in (tc, sw)], scale)
    dets = {}
    for d in REGISTRY:
        dets[d.kind] = check_requirements(d, scene) or d.detect(scene, DetectionContext(detections=dict(dets)))
    return scene, dets


def linea(det, scene):
    """Lo que encierra el perímetro del incendio de la app, en píxeles (regla del centro, como la web)."""
    fp = fire_perimeter(det.mask, scene)
    if fp is None:
        return np.zeros(det.mask.shape, bool)
    g = shape({"type": "MultiPolygon", "coordinates": fp.pixel.model_dump()["coordinates"]})
    return rasterize([g], det.mask.shape, dtype="uint8").astype(bool)


def cmd_medir(par, esc):
    global CRS
    t0 = time.perf_counter()
    T, CRS, forma, (px_x, px_y) = rejilla(par)
    px_ha = px_x * px_y / 1e4
    cfg = PARES.get(par) or FUERA[par]
    k = math.ceil(max(px_x, px_y) / 5)  # como `r09_ref`: celdas de ≤ 5 m en el terreno
    dom = dominio(cfg["real"], T, forma)
    B = quemado(cfg["real"], T, forma, dom, k)
    islas = islas_ems(cfg["real"], T, forma, dom, k) & ~B
    inciertas = np.zeros(forma, bool)  # huecos que arden en el producto siguiente: ni isla ni quemado seguro
    if cfg["despues"]:
        inciertas = islas & quemado(cfg["despues"], T, forma, dominio(cfg["despues"], T, forma), k)
        islas &= ~inciertas
    F = B | islas  # el perímetro exterior de EMS, con las islas dentro y sin las inciertas
    t_ems = time.perf_counter() - t0

    scene, dets = escena(par, esc)
    det = dets["burned_area"]
    app, level = det.mask, det.level
    gap = det.reason_masks["gap_filled"]
    valid = scene.valid
    domain, (b04, b8a, b12) = ba._fill_overlay(scene)
    total = b8a + b12
    nbr = np.divide(b8a - b12, total, out=np.zeros_like(total), where=total > 0)
    raw = domain & (nbr < ba.THRESHOLD) & (total >= ba.UNDEFINED_SUM)  # el NBR, antes de quitar trozos
    t1 = time.perf_counter()
    dentro = linea(det, scene)
    t_linea = time.perf_counter() - t1
    dom &= valid
    B &= valid
    F &= valid
    islas &= valid

    # La causa de cada píxel de isla marcado: el cierre, o su nivel (probable, posible o suelto).
    causa = np.zeros(forma, np.uint8)  # 0 sin marcar
    causa[app & (level == LEVEL_CODES["nominal"])] = 2  # posible (NBR entre −0,25 y −0,1)
    causa[app & (level == LEVEL_CODES["high"])] = 1  # probable (NBR < −0,25)
    causa[app & (level == LEVEL_CODES["low"])] = 3  # suelto (posible, pasado a bajo)
    causa[gap] = 4  # lo añade el cierre de 40 m
    lab, n = ndi.label(islas, np.ones((3, 3), bool))
    area = np.bincount(lab.ravel(), minlength=n + 1) * px_ha
    por_clase = {}
    for lo, hi, nombre in CLASES:
        sel = (area >= lo) & (area < hi)
        sel[0] = False
        m = sel[lab]
        c = np.bincount(causa[m], minlength=5) * px_ha
        libre = m & ~app
        por_clase[nombre] = dict(
            n=int(sel.sum()),
            ha=round(float(m.sum() * px_ha), 1),
            sin_marcar_ha=round(float(libre.sum() * px_ha), 1),
            recall=round(float(libre.sum() / m.sum()), 3) if m.any() else None,
            marcado_por=dict(probable=round(c[1], 1), posible=round(c[2], 1), suelto=round(c[3], 1), cierre=round(c[4], 1)),
            nbr_crudo_ha=round(float((m & raw).sum() * px_ha), 1),  # bajo −0,1 antes de los filtros
            sin_marcar_dentro_linea_ha=round(float((libre & dentro).sum() * px_ha), 1),
            # Una isla «encontrada»: al menos la mitad de su área sin marcar.
            encontradas=int(((np.bincount(lab[libre], minlength=n + 1) >= 0.5 * np.bincount(lab.ravel(), minlength=n + 1)) & sel).sum()),
        )
    ha = lambda m: round(float(m.sum() * px_ha), 1)  # noqa: E731
    acierta = app & B

    def puntua(m):
        """Las islas que da una propuesta (`m`, ya en el dominio) frente a EMS. `precision`, el criterio
        congelado: la parte sin quemar según EMS. `precision_isla`, más estricta: la parte que es isla de EMS
        (dentro de su perímetro)."""
        return dict(
            islas_ha=ha(m),
            precision=round(float((m & ~B).sum() / m.sum()), 3) if m.any() else None,
            precision_isla=round(float((m & islas).sum() / m.sum()), 3) if m.any() else None,
            cobertura=round(float((m & islas).sum() / islas.sum()), 3) if islas.any() else None,
            vs_ems_islas_pct=round(100 * (ha(m) - ha(islas)) / ha(islas), 1) if islas.any() else None,
        )

    def efecto(mascara):
        """Lo que hace en el área quemada una propuesta que cambia la máscara de la app."""
        return dict(
            recall_islas=round(float((islas & ~mascara).sum() / islas.sum()), 3) if islas.any() else None,
            quemado_ha=ha(mascara & dom),
            error_vs_ems_quemado_pct=round(100 * (ha(mascara & dom) - ha(B)) / ha(B), 1),
            pierde_acierto_pct=round(100 * float((acierta & ~mascara).sum() / acierta.sum()), 2),
            quita_ha=ha((app & ~mascara) & dom),
        )

    # P1: las islas de la app, lo que encierra la línea con todos sus huecos rellenos y la máscara no marca.
    # P2: de ellas, las de vegetación sana (NBR ≥ +0,1, el espejo del −0,1 de F0).
    lleno = ndi.binary_fill_holes(dentro)
    p1 = lleno & ~app & valid
    p2 = p1 & (nbr >= -ba.THRESHOLD)
    min_px = 1e4 / scene.filter_scale_m**2  # 1 ha con la escala que conoce la app
    propuestas = {}
    for nombre, m in (("P1", p1), ("P2", p2)):
        lab_p, n_p = ndi.label(m, np.ones((3, 3), bool))
        grandes = int((np.bincount(lab_p.ravel(), minlength=n_p + 1)[1:] >= min_px).sum())
        propuestas[nombre] = dict(puntua(m & dom), islas_n_1ha=grandes)
    # P3 (congelada a las 18:07): el cierre no añade lo verde. Las islas, como P2 sobre esa máscara; la línea no
    # se rehace: es la de la app.
    app3 = app & ~(gap & (nbr >= -ba.THRESHOLD))
    m3 = lleno & ~app3 & valid & (nbr >= -ba.THRESHOLD) & dom
    # P4 (congelada a las 18:10): lo que no cambió frente a una L2A anterior al incendio (dNBR < 0,1).
    previa = PREVIAS.get(par)
    if previa is not None:
        pre_nbr, pre_ok = nbr_previo(previa, T, forma)
        isl4 = lleno & valid & pre_ok & (pre_nbr - nbr < 0.1)
        app4 = app & ~isl4
        propuestas["P4"] = dict(
            puntua(isl4 & dom), **efecto(app4), previa=str(previa.relative_to(REPO)),
            sin_previa_dentro_pct=round(100 * float((lleno & valid & ~pre_ok).sum() / max(1, (lleno & valid).sum())), 1),
        )
    propuestas["P3"] = dict(puntua(m3), **efecto(app3))
    nuestra_libre = F & ~app  # lo que dejamos sin marcar dentro del perímetro de EMS
    huecos_linea = dentro & ~app & dom  # nuestras islas: dentro de la línea y sin marcar
    res = dict(
        par=par, escala=esc, scale_m=scene.scale_m, filter_scale_m=scene.filter_scale_m, px_ha=px_ha,
        ems=dict(quemado_ha=ha(B), perimetro_ha=ha(F), islas_ha=ha(islas), islas_n=int(n),
                 inciertas_ha=ha(inciertas & valid), k=k),
        app=dict(
            quemado_ha=ha(app & dom),
            dentro_linea_ha=ha(dentro & dom),
            huecos_linea_ha=ha(huecos_linea),
            error_vs_ems_quemado_pct=round(100 * (ha(app & dom) - ha(B)) / ha(B), 1),
            error_vs_ems_perimetro_pct=round(100 * (ha(app & dom) - ha(F)) / ha(F), 1),
            linea_vs_ems_perimetro_pct=round(100 * (ha(dentro & dom) - ha(F)) / ha(F), 1),
            linea_vs_ems_quemado_pct=round(100 * (ha(dentro & dom) - ha(B)) / ha(B), 1),
            recall_quemado=round(float((app & B).sum() / B.sum()), 3),
            precision_quemado=round(float((app & B).sum() / (app & dom).sum()), 3),
        ),
        islas=dict(
            recall=round(float((islas & ~app).sum() / islas.sum()), 3),
            # De lo que dejamos sin marcar dentro del perímetro de EMS, cuánto es isla según EMS.
            precision=round(float((nuestra_libre & islas).sum() / nuestra_libre.sum()), 3) if nuestra_libre.any() else None,
            sin_marcar_dentro_perimetro_ems_ha=ha(nuestra_libre),
            # De nuestras islas (dentro de nuestra línea), cuánto está sin quemar según EMS.
            precision_huecos_linea=round(float((huecos_linea & ~B).sum() / huecos_linea.sum()), 3) if huecos_linea.any() else None,
            por_clase=por_clase,
        ),
        propuestas=propuestas,
        tiempos=dict(ems_s=round(t_ems, 1), linea_s=round(t_linea, 2), total_s=round(time.perf_counter() - t0, 1)),
    )
    DATOS.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(DATOS / f"{par}@{esc}.npz", B=np.packbits(B), F=np.packbits(F), islas=np.packbits(islas),
                        app=np.packbits(app), gap=np.packbits(gap), dentro=np.packbits(dentro), dom=np.packbits(dom),
                        level=level, forma=np.array(forma))
    (AQUI / "resultados").mkdir(exist_ok=True)
    (AQUI / "resultados" / f"{par}@{esc}.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print(json.dumps(res, indent=1, ensure_ascii=False))


def cmd_recorte(par, esc, lado=(420, 280), ancho=520):
    """Tres paneles de la ventana con más mezcla de quemado y de islas de EMS: la True Color; EMS (quemado en
    rojo, islas en verde); y la app (quemado en rojo, lo que añade el cierre en amarillo, la línea del
    perímetro en blanco y el borde de las islas de EMS en verde). Va a `recortes/<par>@<esc>.jpg`."""
    from PIL import Image, ImageDraw, ImageFont

    z = np.load(DATOS / f"{par}@{esc}.npz")
    forma = tuple(z["forma"])
    m = {k: np.unpackbits(z[k])[: forma[0] * forma[1]].reshape(forma).astype(bool)
         for k in ("B", "islas", "app", "gap", "dentro", "dom")}
    w, h = lado if forma[1] <= 4000 else (lado[0] * 2, lado[1] * 2)
    # La ventana: la que maximiza (densidad de islas) × (densidad de quemado), dentro del dominio de EMS.
    paso = 8
    sub = lambda a: a[::paso, ::paso].astype(np.float32)  # noqa: E731
    f = lambda a: ndi.uniform_filter(sub(a), (h // paso, w // paso), mode="constant")  # noqa: E731
    score = f(m["islas"]) * f(m["B"]) * (f(m["dom"]) > 0.95)
    cy, cx = np.unravel_index(np.argmax(score), score.shape)
    r0 = int(np.clip(cy * paso - h // 2, 0, forma[0] - h))
    c0 = int(np.clip(cx * paso - w // 2, 0, forma[1] - w))
    win = (slice(r0, r0 + h), slice(c0, c0 + w))
    tc = np.asarray(Image.open(archivos(par)[0]).convert("RGB"))[win].astype(np.float32)

    def pinta(base, mask, color, alpha):
        base[mask] = (1 - alpha) * base[mask] + alpha * np.array(color, np.float32)

    def borde(mask):
        return mask & ~ndi.binary_erosion(mask, np.ones((3, 3), bool))

    ems = tc.copy()
    pinta(ems, m["B"][win], (200, 30, 30), 0.6)
    pinta(ems, m["islas"][win], (40, 210, 90), 0.8)
    app = tc.copy()
    pinta(app, m["app"][win] & ~m["gap"][win], (200, 30, 30), 0.6)
    pinta(app, m["gap"][win], (255, 210, 0), 0.85)
    pinta(app, borde(m["islas"][win]), (40, 210, 90), 1.0)
    pinta(app, borde(ndi.binary_fill_holes(m["dentro"][win])), (255, 255, 255), 1.0)
    try:
        fuente = ImageFont.truetype("/usr/share/fonts/TTF/DejaVuSans-Bold.ttf", 15)
    except OSError:
        fuente = ImageFont.load_default()
    paneles = []
    for img, texto in ((tc, "True Color"), (ems, "EMS: quemado (rojo), islas (verde)"),
                       (app, "App: quemado (rojo), cierre (amarillo), línea (blanco)")):
        im = Image.fromarray(img.clip(0, 255).astype(np.uint8)).resize((ancho, round(ancho * h / w)), Image.LANCZOS)
        d = ImageDraw.Draw(im)
        x0, y0, x1, y1 = d.textbbox((6, 4), texto, font=fuente)
        d.rectangle((x0 - 4, y0 - 3, x1 + 4, y1 + 3), fill=(0, 0, 0))
        d.text((6, 4), texto, fill=(255, 255, 255), font=fuente)
        paneles.append(im)
    out = Image.new("RGB", (ancho * 3 + 8, paneles[0].height), (255, 255, 255))
    for i, im in enumerate(paneles):
        out.paste(im, (i * (ancho + 4), 0))
    (AQUI / "recortes").mkdir(exist_ok=True)
    ruta = AQUI / "recortes" / f"{par}@{esc}.jpg"
    out.save(ruta, quality=85)
    info = dict(par=par, escala=esc, ventana_px=[c0, r0, c0 + w, r0 + h],
                islas_ems_px=int(m["islas"][win].sum()), kb=round(ruta.stat().st_size / 1024))
    print(json.dumps(info, ensure_ascii=False))


def main():
    cmd, par, esc = sys.argv[1:4]
    {"medir": cmd_medir, "recorte": cmd_recorte}[cmd](par, esc)


if __name__ == "__main__":
    main()
