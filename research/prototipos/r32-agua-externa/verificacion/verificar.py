"""R32, verificación adversaria (15 oct, tarde) de las dos reglas congeladas (gsw_quitar y osm_quitar) con código
propio: sin el arnés, sin medir.py, sin avance.py ni final.py.

Lo propio: la rejilla del caso, la zona (GSW max_extent == 1 por vecino más próximo desde la carpeta que más cubre;
OSM sin humedales ni glaciares, regla del centro), la guarda de 500 m del fuego activo (distancia exacta en toda la
rejilla, en la escala de los filtros de la app), los ganchos, la unión con orilla_estricta, la referencia
rasterizada aquí, la pérdida, el beneficio y los desplazamientos (N direcciones, a 20 y 40 m).
Lo que se reutiliza: la carga y los detectores de la app (wildfire.inputs.load, REGISTRY), la cadena de F1 de R17
(comun.cadena) y orilla_estricta de R31. Y, solo para comparar, la regla congelada tal cual
(reglas/candidatas.py), sobre la misma escena.

Uso, desde backend/ (en el minipc, antes: export PATH=$HOME/.local/bin:$PATH):
  uv run python ../research/prototipos/r32-agua-externa/verificacion/verificar.py caso <lagos|oficial> <id> <escala|sin> [--dirs 36]
  uv run python .../verificar.py par <madrid-avila|la-mierla-guadalajara|niebla-huelva> <sin|reg> [--dirs 16] [--georref examen|app]
  uv run python .../verificar.py sierra <29jul|2ago> <formato> [--dirs 16]   (escenario 1 de verdad: el registro de la app)
Escribe resultados/<orden>__<...>.json (pequeño). Los datos: data/external/r32-agua/{fuentes,lagos,oficial,examen}.
"""
import argparse
import json
import math
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np

AQUI = Path(__file__).resolve().parent
R32 = AQUI.parent
P = R32.parent  # research/prototipos
REPO = P.parents[1]
EXT = REPO / "data/external"
FUENTES = EXT / "r32-agua/fuentes"
SALIDA = AQUI / "resultados"
GUARDA_M = 500.0
SOBRA_M = 100.0
ORILLA_M = 60.0
sys.path[:0] = [str(P / "r17-orillas"), str(P / "r31-nubes-estrictas")]
import comun  # noqa: E402  R17: la cadena de F1 con ganchos (pone backend/src en el path)
import reglas_estrictas as S  # noqa: E402  R31: orilla_estricta

import rasterio  # noqa: E402
from rasterio.enums import Resampling  # noqa: E402
from rasterio.features import rasterize  # noqa: E402
from rasterio.transform import Affine  # noqa: E402
from rasterio.warp import reproject  # noqa: E402
from scipy import ndimage as ndi  # noqa: E402

from wildfire.core.detectors import REGISTRY, DetectionContext, check_requirements  # noqa: E402
from wildfire.inputs import InputFile, load  # noqa: E402


# ------------------------------------------------------------------ la escena y la rejilla

def cargar(archivos, escala):
    """La escena como la ve la app y sus detecciones (en el orden de REGISTRY)."""
    t = time.perf_counter()
    scene = load([InputFile(q.name, q.read_bytes()) for q in archivos], escala)
    dets = {}
    for d in REGISTRY:
        dets[d.kind] = check_requirements(d, scene) or d.detect(scene, DetectionContext(detections=dict(dets)))
    forma = scene.valid.shape

    def masc(k):
        m = getattr(dets.get(k), "mask", None)
        return np.zeros(forma, bool) if m is None else np.asarray(m, bool)

    return scene, masc("active_fire"), masc("burned_area"), time.perf_counter() - t


def rejilla_de_caso(carpeta, bandas):
    """(T, crs, forma) de un caso generado: la del bandas.tif de origen, recortada y escalada al tamaño de la imagen."""
    from PIL import Image
    caso = json.loads((carpeta / "caso.json").read_text())
    with Image.open(next(carpeta.glob("swir.*"))) as im:
        w, h = im.size
    with rasterio.open(bandas) as s:
        T0, crs, W, H = s.transform, s.crs.to_string(), s.width, s.height
    ox, oy = caso.get("recorte_px_origen", (0, 0))
    cw, ch = caso.get("recorte_px_tamano", (W, H))
    return T0 * Affine.translation(ox, oy) * Affine.scale(cw / w, ch / h), crs, (h, w)


def lado_px_m(T, crs, forma):
    """El lado real del píxel en metros (en EPSG:4326, en el centro de la rejilla)."""
    if "4326" in str(crs):
        lat = (T * (forma[1] / 2, forma[0] / 2))[1]
        mx = math.hypot(T.a, T.d) * 111320 * math.cos(math.radians(lat))
        my = math.hypot(T.b, T.e) * 110574
        return math.sqrt(mx * my)
    return math.sqrt(abs(T.determinant))


def desplazar(T, crs, forma, dx_m, dy_m):
    """La rejilla situada dx_m m más al este y dy_m m más al norte (en grados si el CRS es EPSG:4326)."""
    if "4326" in str(crs):
        lat = (T * (forma[1] / 2, forma[0] / 2))[1]
        return Affine.translation(dx_m / (111320 * math.cos(math.radians(lat))), dy_m / 110574) * T
    return Affine.translation(dx_m, dy_m) * T


# ------------------------------------------------------------------ las zonas, propias

def _cobertura(ruta, T, crs, forma):
    with rasterio.open(ruta) as s:
        uno = np.ones((s.height, s.width), np.uint8)
        out = np.zeros(forma, np.uint8)
        reproject(uno, out, src_transform=s.transform, src_crs=s.crs, dst_transform=T, dst_crs=crs,
                  resampling=Resampling.nearest, src_nodata=0, dst_nodata=0)
    return out > 0


def carpeta_que_mas_cubre(T, crs, forma, raiz=FUENTES, archivo="gsw_max_extent.tif"):
    """[(cobertura, carpeta)] de mayor a menor, entre las carpetas con ese archivo."""
    out = []
    for c in sorted(p for p in raiz.iterdir() if (p / archivo).exists()):
        cub = _cobertura(c / archivo, T, crs, forma).mean()
        if cub > 0:
            out.append((round(float(cub), 4), c))
    return sorted(out, key=lambda x: -x[0])


def zona_gsw(carpeta, T, crs, forma):
    """GSW max_extent == 1 en la rejilla, por vecino más próximo; fuera de la capa, sin agua (255 = sin dato)."""
    with rasterio.open(carpeta / "gsw_max_extent.tif") as s:
        v = s.read(1)
        src = (v == 1).astype(np.uint8)
        out = np.full(forma, 255, np.uint8)
        reproject(src, out, src_transform=s.transform, src_crs=s.crs, dst_transform=T, dst_crs=crs,
                  resampling=Resampling.nearest, src_nodata=255, dst_nodata=255)
    return out == 1


_GEOMS = {}


def zona_osm(carpeta, T, crs, forma):
    """Los polígonos de OSM sin humedales ni glaciares, rasterizados con la regla del centro del píxel."""
    import shapely
    from pyproj import Transformer
    from shapely.geometry import shape
    clave = (str(carpeta), str(crs))
    if clave not in _GEOMS:
        gs = []
        for f in json.loads((carpeta / "osm.geojson").read_text())["features"]:
            c = (f.get("properties") or {}).get("fclass") or ""
            if not f.get("geometry") or c.startswith("wetland") or c == "glacier":
                continue
            gs.append(shape(f["geometry"]))
        if "4326" not in str(crs):
            to = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
            gs = [shapely.transform(g, lambda xy: np.column_stack(to.transform(xy[:, 0], xy[:, 1]))) for g in gs]
        _GEOMS[clave] = gs
    gs = _GEOMS[clave]
    if not gs:
        return np.zeros(forma, bool)
    return rasterize(((g, 1) for g in gs), out_shape=forma, transform=T, fill=0, dtype="uint8").astype(bool)


ZONAS = {"gsw": zona_gsw, "osm": zona_osm}


# ------------------------------------------------------------------ los ganchos, propios

def quitable(zona, fuego, escala_m):
    """Lo de la zona a más de 500 m del fuego activo (distancia exacta en toda la rejilla, en la escala de la app)."""
    if not zona.any() or not fuego.any():
        return zona
    return zona & (ndi.distance_transform_edt(~fuego) * escala_m > GUARDA_M)


def ganchos_regla(q):
    return dict(quitar_pixel=lambda b, quem: q, no_cerrar=lambda b: q)


def unir(g1, g2):
    """Sale lo que quita cualquiera de los dos; no se cierra donde no deja cualquiera."""
    out = dict(g1)
    for k, b in g2.items():
        a = out.get(k)
        if a is None:
            out[k] = b
        elif k == "quitar_pixel":
            out[k] = lambda bb, qq, a=a, b=b: a(bb, qq) | b(bb, qq)
        elif k == "quitar_trozo":
            out[k] = lambda cc, bb, a=a, b=b: a(cc, bb) | b(cc, bb)
        else:
            out[k] = lambda bb, a=a, b=b: a(bb) | b(bb)
    return out


# ------------------------------------------------------------------ la referencia y las cifras, propias

def geoms_geojson(rutas):
    from shapely.geometry import shape
    gs = []
    for r in rutas:
        gs += [shape(f["geometry"]) for f in json.loads(Path(r).read_text())["features"] if f.get("geometry")]
    return gs


def rasterizar_4326(geoms, T, crs, forma):
    import shapely
    from pyproj import Transformer
    if not geoms:
        return np.zeros(forma, bool)
    if "4326" not in str(crs):
        to = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
        geoms = [shapely.transform(g, lambda xy: np.column_stack(to.transform(xy[:, 0], xy[:, 1]))) for g in geoms]
    return rasterize(((g, 1) for g in geoms), out_shape=forma, transform=T, fill=0, dtype="uint8").astype(bool)


def cerca_agua(fuentes, T, crs, forma, px_m):
    """{fuente: a ≤ 60 m de su agua}: SCL = 6 de la escena, WorldCover = 80, GSW occurrence > 0 (vecino más próximo)."""
    out = {}
    for tipo, ruta in fuentes:
        with rasterio.open(ruta) as s:
            if tipo == "scl":
                banda = (list(s.descriptions).index("SCL") + 1) if "SCL" in s.descriptions else s.count
                datos = (s.read(banda) == 6).astype(np.uint8)
            elif tipo == "worldcover":
                datos = (s.read(1) == 80).astype(np.uint8)
            else:
                datos = (s.read(1) > 0).astype(np.uint8) if s.nodata is None else \
                    ((s.read(1) > 0) & (s.read(1) != s.nodata)).astype(np.uint8)
            m = np.zeros(forma, np.uint8)
            reproject(datos, m, src_transform=s.transform, src_crs=s.crs, dst_transform=T, dst_crs=crs,
                      resampling=Resampling.nearest)
        out[tipo] = (ndi.distance_transform_edt(m == 0) * px_m <= ORILLA_M) if m.any() else np.zeros(forma, bool)
    return out


def cifras(base, m, real, sobra, cerca, px_ha):
    quit = base & ~m
    r = dict(ha_base=base.sum() * px_ha, ha=m.sum() * px_ha, quitada_ha=quit.sum() * px_ha,
             anadida_ha=(m & ~base).sum() * px_ha, sobra_quitada_ha=(quit & sobra).sum() * px_ha)
    if cerca:
        todas = np.logical_or.reduce(list(cerca.values()))
        r["orilla_base_ha"] = (base & sobra & todas).sum() * px_ha
        r["orilla_quitada_ha"] = (quit & sobra & todas).sum() * px_ha
        r["orilla_por_fuente"] = {k: round(float((quit & sobra & c).sum() * px_ha), 3) for k, c in cerca.items()}
    if real is not None:
        acierta = base & real
        r["real_perdido_ha"] = (acierta & ~m).sum() * px_ha
        r["perdida_pct"] = 100.0 * (acierta & ~m).sum() / max(acierta.sum(), 1)
        r["acierta_ha"] = acierta.sum() * px_ha
    return {k: (round(float(v), 4) if not isinstance(v, dict) else v) for k, v in r.items()}


# ------------------------------------------------------------------ el núcleo: una escena, las dos reglas

def medir(scene, fuego, f1_app, T, crs, forma, real, sobra, cerca, carpetas, dirs=36, radios=(20.0, 40.0),
          congelada=True, fg_destino=None, extra=None):
    """Todas las cifras de una escena. `carpetas`: {zona: carpeta de fuentes elegida}."""
    out = dict(forma=list(forma), crs=str(crs), escala_filtros_m=float(scene.filter_scale_m),
               render_supuesto=bool(scene.true_color_render_assumed or scene.swir_render_assumed),
               carpetas={k: str(v.relative_to(REPO)) for k, v in carpetas.items()})
    px_m = lado_px_m(T, crs, forma)
    px_ha = px_m * px_m / 1e4
    out["px_m"] = round(px_m, 3)
    esc = scene.filter_scale_m
    t = time.perf_counter()
    f1 = comun.cadena(scene, fuego)
    out["cadena_s"] = round(time.perf_counter() - t, 2)
    nada = np.zeros(forma, bool)
    ident = comun.cadena(scene, fuego, **ganchos_regla(nada))
    out["identidad"] = dict(cadena_vs_app_px=int((f1 != f1_app).sum()), identidad_vs_f1_px=int((ident != f1).sum()))
    supuesto = out["render_supuesto"]
    g_oe = S.ganchos_orilla_estricta()
    f1e = f1.copy() if supuesto else comun.cadena(scene, fuego, **g_oe)
    bases = {"sola": f1, "sumada": f1e}
    if real is not None:
        out["referencia_ha"] = round(float(real.sum() * px_ha), 2)
        out["f1_acierta_ha"] = round(float((f1 & real).sum() * px_ha), 2)
    out["oe_vs_f1"] = cifras(f1, f1e, real, sobra, cerca, px_ha)
    out["reglas"] = {}
    for nombre, fz in ZONAS.items():
        if nombre not in carpetas:
            continue
        t = time.perf_counter()
        z = fz(carpetas[nombre], T, crs, forma)
        t_zona = time.perf_counter() - t
        q = quitable(z, fuego, esc)
        fila = dict(zona_ha=round(float(z.sum() * px_ha), 2), quitable_ha=round(float(q.sum() * px_ha), 2),
                    zona_s=round(t_zona, 2),
                    guarda_protege_ha=round(float((z & ~q).sum() * px_ha), 3))
        if real is not None:
            fila["referencia_en_zona_ha"] = round(float((real & z).sum() * px_ha), 3)
            fila["referencia_en_zona_pct"] = round(float(100 * (real & z).sum() / max(real.sum(), 1)), 4)
            # cota local: si el incendio fuera solo lo quemado a ≤ 1 km de la zona
            if z.any():
                cerca1k = ndi.distance_transform_edt(~z) * px_m <= 1000
                ac = f1 & real & cerca1k
                fila["local_1km"] = dict(acierta_ha=round(float(ac.sum() * px_ha), 2))
        for modo, base in bases.items():
            g = ganchos_regla(q)
            if modo == "sumada" and not supuesto:
                g = unir(g_oe, g)
            m = comun.cadena(scene, fuego, **g)
            c = cifras(base, m, real, sobra, cerca, px_ha)
            if real is not None and z.any():
                ac = base & real & (ndi.distance_transform_edt(~z) * px_m <= 1000)
                c["perdida_local_1km_pct"] = round(float(100 * (ac & ~m).sum() / max(ac.sum(), 1)), 3)
            fila[modo] = c
            fila[modo + "_mascara"] = m  # se quita antes de guardar
        # la regla congelada tal cual, sobre la misma escena, para comparar las máscaras
        if congelada:
            fila["congelada"] = comparar_congelada(nombre, scene, fuego, T, crs, forma, z, q, fila, g_oe, supuesto,
                                                   fg_destino)
        # desplazamientos: solo con referencia (la puerta)
        if real is not None and dirs:
            fila["desplazado"] = desplazados(scene, fuego, T, crs, forma, fz, carpetas[nombre], bases, real, px_ha,
                                             g_oe, supuesto, dirs, radios)
        for modo in bases:
            fila.pop(modo + "_mascara", None)
        out["reglas"][nombre] = fila
    if extra:
        out.update(extra)
    return out


def comparar_congelada(nombre, scene, fuego, T, crs, forma, z, q, fila, g_oe, supuesto, fg_destino):
    """La fábrica congelada (candidatas.py) sobre esta escena: zona y máscara final frente a las propias."""
    sys.path.insert(0, str(R32 / "reglas"))
    import candidatas as C  # noqa: E402
    if fg_destino is not None:
        C.fg.DESTINO = fg_destino  # solo en este proceso, como el examen (huella entera)
    caso = SimpleNamespace(crs=str(crs), T=T, forma=tuple(forma), sitio=None)
    zc = C.zona(nombre, caso)
    fab = C.candidatas()[f"{nombre}_quitar"]
    g = fab(caso)
    out = dict(zona_px_distintos=int((zc != z).sum()), zona_px=int(z.sum()))
    for modo in ("sola", "sumada"):
        gg = unir(g_oe, g) if (modo == "sumada" and not supuesto) else g
        m = comun.cadena(scene, fuego, **gg)
        out[f"{modo}_px_distintos"] = int((m != fila[modo + "_mascara"]).sum())
    return out


def desplazados(scene, fuego, T, crs, forma, fz, carpeta, bases, real, px_ha, g_oe, supuesto, dirs, radios):
    """La pérdida con la rejilla de la zona desplazada r m en `dirs` direcciones (0° = norte, sentido horario)."""
    esc = scene.filter_scale_m
    memo = {}
    filas = []
    for r in radios:
        n = dirs if r >= max(radios) else max(8, dirs // 2)
        for i in range(n):
            ang = 360.0 * i / n
            dx, dy = r * math.sin(math.radians(ang)), r * math.cos(math.radians(ang))
            Td = desplazar(T, crs, forma, dx, dy)
            z = fz(carpeta, Td, crs, forma)
            q = quitable(z, fuego, esc)
            clave = np.packbits(q).tobytes()
            if clave not in memo:
                memo[clave] = {}
                for modo, base in bases.items():
                    g = ganchos_regla(q)
                    if modo == "sumada" and not supuesto:
                        g = unir(g_oe, g)
                    m = comun.cadena(scene, fuego, **g)
                    ac = base & real
                    memo[clave][modo] = round(float(100 * (ac & ~m).sum() / max(ac.sum(), 1)), 4)
            filas.append(dict(r=r, ang=round(ang, 1), **memo[clave]))
    peor = {}
    for modo in bases:
        for r in radios:
            fr = [f for f in filas if f["r"] == r]
            w = max(fr, key=lambda f: f[modo])
            peor[f"{modo}@{int(r)}"] = dict(perdida_pct=w[modo], ang=w["ang"])
            card = [f for f in fr if f["ang"] in (0.0, 90.0, 180.0, 270.0)]
            if card:
                wc = max(card, key=lambda f: f[modo])
                peor[f"{modo}@{int(r)}_cardinales"] = dict(perdida_pct=wc[modo], ang=wc["ang"])
    return dict(peor=peor, mascaras_distintas=len(memo), n=len(filas), filas=filas)


# ------------------------------------------------------------------ órdenes

def _guardar(nombre, out):
    SALIDA.mkdir(parents=True, exist_ok=True)
    f = SALIDA / f"{nombre}.json"
    f.write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print("escrito", f.relative_to(REPO))


BATERIAS = {"lagos": R32 / "bateria/bateria.json", "oficial": R32 / "formato-oficial/casos.json"}


def cmd_caso(bateria, cid, escala_txt, dirs):
    b = json.loads(BATERIAS[bateria].read_text())
    spec = next(c for c in b["casos"] if c["id"] == cid)
    carpeta, bandas = REPO / spec["carpeta"], REPO / spec["bandas"]
    escala = None if escala_txt == "sin" else float(escala_txt)
    ext = "jpg" if (carpeta / "swir.jpg").exists() else "png"
    scene, fuego, f1_app, t_carga = cargar([carpeta / f"true_color.{ext}", carpeta / f"swir.{ext}"], escala)
    T, crs, forma = rejilla_de_caso(carpeta, bandas)
    assert tuple(scene.valid.shape) == tuple(forma), (scene.valid.shape, forma)
    px_m = lado_px_m(T, crs, forma)
    real = None
    sobra = scene.valid.copy()
    if spec["tipo"] == "incendio" and spec.get("referencia"):
        real = rasterizar_4326(geoms_geojson([REPO / spec["referencia"]]), T, crs, forma) & scene.valid
        sobra = scene.valid & (ndi.distance_transform_edt(~real) * px_m > SOBRA_M)
    fuentes = [("scl", bandas)]
    for tipo, archivo in (("worldcover", "worldcover.tif"), ("gsw", "gsw_occurrence.tif")):
        if (FUENTES / spec["sitio"] / archivo).exists():
            fuentes.append((tipo, FUENTES / spec["sitio"] / archivo))
    cerca = cerca_agua(fuentes, T, crs, forma, px_m)
    cob = carpeta_que_mas_cubre(T, crs, forma)
    carpetas = {"gsw": cob[0][1], "osm": cob[0][1]}
    out = medir(scene, fuego, f1_app, T, crs, forma, real, sobra, cerca, carpetas, dirs=dirs,
                extra=dict(bateria=bateria, caso=cid, escala=escala_txt, carga_s=round(t_carga, 2),
                           cobertura=[(c, str(p.relative_to(REPO))) for c, p in cob[:3]],
                           fuentes_cerca=[t for t, _ in fuentes]))
    _guardar(f"caso__{bateria}__{cid.replace('/', '__').replace(':', '_')}@{escala_txt}", out)
    return out


PARES = {
    "madrid-avila": dict(real=[("ems-emsr900", "AOI02_DEL_M2"), ("ems-emsr900", "AOI03_DEL_M2")],
                         conocido="ems-emsr900/AOI*"),
    "la-mierla-guadalajara": dict(real=[("r32-agua/examen/la-mierla-guadalajara/ems-emsr898", "AOI01_DEL_M1")],
                                  conocido="r32-agua/examen/la-mierla-guadalajara/ems-emsr898/AOI02_DEL_M0"),
    "niebla-huelva": dict(real=[("r32-agua/examen/niebla-huelva/ems-emsr913", "AOI01_DEL_M0")],
                          conocido="r32-agua/examen/niebla-huelva/ems-emsr913/AOI01_DEL_M1"),
}


def archivos_par(par):
    d = REPO / "data/reto" / par
    return [next(d.glob("*True_color.jpg")), next(d.glob("*SWIR.jpg"))]


def georref_app(par_o_archivos):
    """El registro de la app contra la biblioteca de referencia preparada (como el extra de situar en el mapa)."""
    from PIL import Image
    from wildfire.registration import Registration, load_library, register
    Image.MAX_IMAGE_PIXELS = None
    tc_p, sw_p = archivos_par(par_o_archivos) if isinstance(par_o_archivos, str) else par_o_archivos
    tc = np.asarray(Image.open(tc_p).convert("RGB"))
    sw = np.asarray(Image.open(sw_p).convert("RGB"))
    lib = load_library()
    t = time.perf_counter()
    r = register(tc, sw, lib)
    seg = time.perf_counter() - t
    intentos = [dict(escena=a.reference_scene, imagen=a.image, inliers=a.inliers, aceptado=a.accepted)
                for a in r.attempts]
    if isinstance(r, Registration):
        return dict(aceptado=True, crs=r.crs, transform=list(r.transform)[:6], residuo_m=r.residual_m,
                    inliers=r.inliers, escena=r.reference_scene, segundos=round(seg, 2), intentos=intentos)
    return dict(aceptado=False, motivo=r.reason, segundos=round(seg, 2), intentos=intentos)


def cmd_par(par, esc, dirs, georref):
    reg = json.loads((R32 / "examen" / par / "registro.json").read_text())
    T_ex, crs = Affine(*reg["transform"][:6]), reg["crs"]
    extra = dict(par=par, escala=esc, georref=georref, registro_examen=dict(px_m=reg["px_m"], residuo_m=reg["residuo_m"]))
    T_zona = T_ex
    if georref == "app":
        app = georref_app(par)
        extra["registro_app"] = app
        if not app["aceptado"]:
            extra["nota"] = "la app no sitúa el par: la regla no actúa (sale F1 tal cual)"
            _guardar(f"par__{par}@{esc}__app", extra)
            return extra
        assert app["crs"] == crs, (app["crs"], crs)
        T_zona = Affine(*app["transform"])
    escala = None if esc == "sin" else float(reg["px_m"])
    scene, fuego, f1_app, t_carga = cargar(archivos_par(par), escala)
    forma = tuple(scene.valid.shape)
    assert forma == tuple(reg["forma"]), (forma, reg["forma"])
    px_m = lado_px_m(T_ex, crs, forma)
    cfg = PARES[par]
    real_g = []
    for base, prod in cfg["real"]:
        real_g += geoms_geojson(sorted((EXT / base / prod).glob("*_observedEventA_v1.json")))
    real = rasterizar_4326(real_g, T_ex, crs, forma) & scene.valid
    if par == "madrid-avila":  # shortcut: los 324 MB de EMSR900 tardan minutos; «sobra» solo cuenta para el beneficio
        conocido = real.copy()
        extra["nota_sobra"] = "sobra = a más de 100 m de los dos productos del 26 jul (no de todo EMSR900)"
    else:
        con_g = geoms_geojson(sorted(f for d in EXT.glob(cfg["conocido"]) for f in d.glob("*_observedEventA_v1.json")))
        conocido = rasterizar_4326(con_g, T_ex, crs, forma) | real
    sobra = scene.valid & (ndi.distance_transform_edt(~conocido) * px_m > SOBRA_M)
    raiz = EXT / "r32-agua/examen/avance-r32/fuentes"
    if not (raiz / par).exists():  # en el minipc falta la de Niebla: copia de la del portátil (116 KB)
        raiz = EXT / "r32-agua/verificacion/fuentes"
    carpetas = {"gsw": raiz / par, "osm": raiz / par}
    cub = float(_cobertura(raiz / par / "gsw_max_extent.tif", T_zona, crs, forma).mean())
    extra |= dict(carga_s=round(t_carga, 2), cobertura_gsw=round(cub, 4))
    # la zona se sitúa con T_zona (examen o app); la referencia, con la del examen (la mejor verdad que hay)
    out = medir(scene, fuego, f1_app, T_zona, crs, forma, real, sobra, {}, carpetas, dirs=dirs, fg_destino=raiz,
                extra=extra)
    if georref == "app":
        out["dif_georref_m"] = dif_georref(T_ex, T_zona, crs, forma)
    _guardar(f"par__{par}@{esc}__{georref}", out)
    return out


def dif_georref(Ta, Tb, crs, forma, n=5):
    """Distancia en m entre las dos georreferencias en n×n puntos de la imagen."""
    from pyproj import Geod
    g = Geod(ellps="WGS84")
    from pyproj import Transformer
    to = None if "4326" in str(crs) else Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
    ds = []
    for fy in np.linspace(0, forma[0], n):
        for fx in np.linspace(0, forma[1], n):
            (xa, ya), (xb, yb) = Ta * (fx, fy), Tb * (fx, fy)
            if to is not None:
                xa, ya = to.transform(xa, ya)
                xb, yb = to.transform(xb, yb)
            ds.append(g.inv(xa, ya, xb, yb)[2])
    return dict(mediana_m=round(float(np.median(ds)), 2), max_m=round(float(np.max(ds)), 2))


SIERRA = {"29jul": ("2026-07-29_S2B", "29jul-png-lineal.npz"), "2ago": ("2026-08-02_S2A", "2ago-png-lineal.npz")}


def cmd_sierra(fecha, formato, dirs, app_json=None):
    """Escenario 1 de verdad en la Sierra Oeste: la zona situada con el registro de la app (contra la biblioteca:
    16 jul y 8 ago), la referencia (EMSR900, caché de R17) en la rejilla verdadera. Con `app_json` (la salida de
    `registro`, hecha en el portátil, que tiene la biblioteca), usa ese registro en vez de repetirlo."""
    esc_dir, ref_npz = SIERRA[fecha]
    carpeta = EXT / "r32-agua/cache/r17-casos" / esc_dir / formato
    if not carpeta.exists():
        carpeta = EXT / "r17-casos" / esc_dir / formato
    bandas = EXT / "sentinel2/sierra-oeste-2026" / esc_dir / "bandas.tif"
    T, crs, forma = rejilla_de_caso(carpeta, bandas)
    ext = "jpg" if (carpeta / "swir.jpg").exists() else "png"
    arch = [carpeta / f"true_color.{ext}", carpeta / f"swir.{ext}"]
    if app_json:
        app = next(r for r in json.loads(Path(app_json).read_text())
                   if r["carpeta"].rstrip("/").endswith(f"{esc_dir}/{formato}"))
    else:
        app = georref_app(arch)
    extra = dict(sierra=fecha, formato=formato, registro_app=app)
    if not app["aceptado"]:
        _guardar(f"sierra__{fecha}__{formato}__app", extra)
        return extra
    from pyproj import Transformer
    # la georreferencia de la app viene en EPSG:4326 (o la que dé): la llevo al CRS de la rejilla verdadera
    Ta = Affine(*app["transform"])
    extra["dif_georref_m"] = dif_georref_cruzado(T, crs, Ta, app["crs"], forma)
    escala = 60.0 if "60m" in formato else 20.0
    scene, fuego, f1_app, t_carga = cargar(arch, escala)
    z = np.load(EXT / "r17-cache" / ref_npz)
    real, fp = z["real"], z["fp"]
    assert real.shape == tuple(forma), (real.shape, forma)
    real = real & scene.valid
    px_m = lado_px_m(T, crs, forma)
    # zona propia con la georreferencia de la app: rasterizo en su CRS y rejilla (son la misma imagen)
    out = {}
    raiz = FUENTES / "sierra-oeste-2026"
    for nombre, fz in ZONAS.items():
        out[nombre] = {}
        for etiqueta, (TT, cc) in {"verdad": (T, crs), "app": (Ta, app["crs"])}.items():
            zz = fz(raiz, TT, cc, forma)
            q = quitable(zz, fuego, scene.filter_scale_m)
            m = comun.cadena(scene, fuego, **ganchos_regla(q))
            f1 = comun.cadena(scene, fuego)
            out[nombre][etiqueta] = cifras(f1, m, real, fp & scene.valid, {}, px_m * px_m / 1e4)
        zv, za = fz(raiz, T, crs, forma), fz(raiz, Ta, app["crs"], forma)
        out[nombre]["zona_px_distintos"] = int((zv != za).sum())
        out[nombre]["zona_px"] = int(zv.sum())
    extra["reglas"] = out
    extra["identidad_px"] = int((comun.cadena(scene, fuego) != f1_app).sum())
    _guardar(f"sierra__{fecha}__{formato}__app", extra)
    return extra


def dif_georref_cruzado(T, crs, Ta, crs_a, forma, n=5):
    from pyproj import Geod, Transformer
    g = Geod(ellps="WGS84")
    t1 = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
    t2 = None if "4326" in str(crs_a) else Transformer.from_crs(crs_a, "EPSG:4326", always_xy=True)
    ds = []
    for fy in np.linspace(0, forma[0], n):
        for fx in np.linspace(0, forma[1], n):
            xa, ya = t1.transform(*(T * (fx, fy)))
            xb, yb = Ta * (fx, fy)
            if t2 is not None:
                xb, yb = t2.transform(xb, yb)
            ds.append(g.inv(xa, ya, xb, yb)[2])
    return dict(mediana_m=round(float(np.median(ds)), 2), max_m=round(float(np.max(ds)), 2))


def cmd_registro(carpetas):
    """¿Sitúa la app (contra la biblioteca de referencia) cada par? Para imágenes fuera de la biblioteca."""
    filas = []
    for c in carpetas:
        c = Path(c)
        if c.name in PARES:
            arch = archivos_par(c.name)
        else:
            ext = "jpg" if (c / "swir.jpg").exists() else "png"
            arch = [c / f"true_color.{ext}", c / f"swir.{ext}"]
        r = georref_app(arch)
        r["carpeta"] = str(c)
        if r["aceptado"] and (c / "caso.json").exists():
            caso = json.loads((c / "caso.json").read_text())
            b = REPO / caso["escena"] / "bandas.tif" if "escena" in caso else None
            if b is not None and b.exists():
                T, crs, forma = rejilla_de_caso(c, b)
                r["dif_georref_m"] = dif_georref_cruzado(T, crs, Affine(*r["transform"]), r["crs"], forma)
        print(json.dumps({k: v for k, v in r.items() if k != "intentos"}, ensure_ascii=False))
        filas.append(r)
    nombre = "registro__" + "__".join(Path(c).name if Path(c).name in PARES else
                                      "_".join(Path(c).parts[-3:]) for c in carpetas)[:150]
    _guardar(nombre, filas)


def cmd_nublada(escena, formato, escala_txt, dirs):
    """Un caso nublado de R31 (data/external/r30-guarda-nubes/casos/<escena>/<formato>; nubes y humo sobre la
    Sierra Oeste): referencia = cualquier producto de EMSR900 (regla del centro, la de R17), rasterizada aquí."""
    carpeta = EXT / "r30-guarda-nubes/casos" / escena / formato
    caso = json.loads((carpeta / "caso.json").read_text())
    bandas = REPO / caso["escena"] / "bandas.tif"
    escala = None if escala_txt == "sin" else float(escala_txt)
    ext = "jpg" if (carpeta / "swir.jpg").exists() else "png"
    scene, fuego, f1_app, t_carga = cargar([carpeta / f"true_color.{ext}", carpeta / f"swir.{ext}"], escala)
    T, crs, forma = rejilla_de_caso(carpeta, bandas)
    px_m = lado_px_m(T, crs, forma)
    real = rasterizar_4326(list(comun._ems_quemado_geoms()), T, crs, forma) & scene.valid
    sobra = scene.valid & (ndi.distance_transform_edt(~real) * px_m > SOBRA_M)
    fuentes = [("scl", bandas)] + [(t, FUENTES / "sierra-oeste-2026" / a) for t, a in
                                   (("worldcover", "worldcover.tif"), ("gsw", "gsw_occurrence.tif"))]
    cerca = cerca_agua(fuentes, T, crs, forma, px_m)
    carpetas = {"gsw": FUENTES / "sierra-oeste-2026", "osm": FUENTES / "sierra-oeste-2026"}
    with rasterio.open(bandas) as s:  # cuánto del agua (SCL 6) y de la escena tapan las nubes (SCL 8, 9, 10)
        banda = (list(s.descriptions).index("SCL") + 1) if "SCL" in s.descriptions else s.count
        scl = s.read(banda)
    nubes = dict(nubes_pct=round(float(np.isin(scl, (8, 9, 10)).mean() * 100), 2))
    out = medir(scene, fuego, f1_app, T, crs, forma, real, sobra, cerca, carpetas, dirs=dirs,
                extra=dict(bateria="nubladas", caso=f"{escena}/{formato}", escala=escala_txt, carga_s=round(t_carga, 2),
                           **nubes))
    _guardar(f"caso__nubladas__{escena}__{formato}@{escala_txt}", out)


def cmd_barrido(bateria, cid, escala_txt, regla, r, desde, hasta, paso):
    """La pérdida (modo «sola») con la zona desplazada r m en ángulos finos [desde, hasta] (0° = norte)."""
    b = json.loads(BATERIAS[bateria].read_text())
    spec = next(c for c in b["casos"] if c["id"] == cid)
    carpeta, bandas = REPO / spec["carpeta"], REPO / spec["bandas"]
    escala = None if escala_txt == "sin" else float(escala_txt)
    ext = "jpg" if (carpeta / "swir.jpg").exists() else "png"
    scene, fuego, _, _ = cargar([carpeta / f"true_color.{ext}", carpeta / f"swir.{ext}"], escala)
    T, crs, forma = rejilla_de_caso(carpeta, bandas)
    real = rasterizar_4326(geoms_geojson([REPO / spec["referencia"]]), T, crs, forma) & scene.valid
    f1 = comun.cadena(scene, fuego)
    ac = f1 & real
    carpeta_z = carpeta_que_mas_cubre(T, crs, forma)[0][1]
    filas = []
    for ang in np.arange(desde, hasta + 1e-9, paso):
        dx, dy = r * math.sin(math.radians(ang)), r * math.cos(math.radians(ang))
        q = quitable(ZONAS[regla](carpeta_z, desplazar(T, crs, forma, dx, dy), crs, forma), fuego, scene.filter_scale_m)
        m = comun.cadena(scene, fuego, **ganchos_regla(q))
        filas.append(dict(ang=round(float(ang), 2), perdida_pct=round(float(100 * (ac & ~m).sum() / ac.sum()), 4)))
        print(filas[-1], flush=True)
    peor = max(filas, key=lambda f: f["perdida_pct"])
    out = dict(bateria=bateria, caso=cid, escala=escala_txt, regla=regla, r=r, peor=peor,
               sobre_1=sum(f["perdida_pct"] > 1 for f in filas), filas=filas)
    _guardar(f"barrido__{bateria}__{cid.replace('/', '__')}@{escala_txt}__{regla}{int(r)}", out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="orden", required=True)
    a = sub.add_parser("nublada")
    a.add_argument("escena")
    a.add_argument("formato")
    a.add_argument("escala")
    a.add_argument("--dirs", type=int, default=16)
    a = sub.add_parser("barrido")
    a.add_argument("bateria", choices=tuple(BATERIAS))
    a.add_argument("id")
    a.add_argument("escala")
    a.add_argument("regla", choices=tuple(ZONAS))
    a.add_argument("--r", type=float, default=40.0)
    a.add_argument("--desde", type=float, default=320.0)
    a.add_argument("--hasta", type=float, default=360.0)
    a.add_argument("--paso", type=float, default=0.5)
    a = sub.add_parser("registro")
    a.add_argument("carpetas", nargs="+")
    a = sub.add_parser("caso")
    a.add_argument("bateria", choices=tuple(BATERIAS))
    a.add_argument("id")
    a.add_argument("escala")
    a.add_argument("--dirs", type=int, default=36)
    a = sub.add_parser("par")
    a.add_argument("par", choices=tuple(PARES))
    a.add_argument("esc", choices=("sin", "reg"))
    a.add_argument("--dirs", type=int, default=16)
    a.add_argument("--georref", choices=("examen", "app"), default="examen")
    a = sub.add_parser("sierra")
    a.add_argument("fecha", choices=tuple(SIERRA))
    a.add_argument("formato")
    a.add_argument("--dirs", type=int, default=0)
    a.add_argument("--app-json")
    x = ap.parse_args()
    if x.orden == "nublada":
        cmd_nublada(x.escena, x.formato, x.escala, x.dirs)
    elif x.orden == "barrido":
        cmd_barrido(x.bateria, x.id, x.escala, x.regla, x.r, x.desde, x.hasta, x.paso)
    elif x.orden == "registro":
        cmd_registro(x.carpetas)
    elif x.orden == "caso":
        cmd_caso(x.bateria, x.id, x.escala, x.dirs)
    elif x.orden == "par":
        cmd_par(x.par, x.esc, x.dirs, x.georref)
    else:
        cmd_sierra(x.fecha, x.formato, x.dirs, x.app_json)


if __name__ == "__main__":
    main()
