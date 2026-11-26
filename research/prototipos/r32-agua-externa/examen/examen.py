"""R32, examen temprano: los tres pares oficiales (data/reto) con lo ya congelado, F1 (la app) y F1 + orilla_estricta
(R31, `ganchos_orilla_estricta` en `comun.cadena` de R17). Solo mide: no ajusta nada con estas imágenes.

Uso, desde backend/ (portátil o minipc):
    uv run python ../research/prototipos/r32-agua-externa/examen/examen.py cadena <par> [--escala sin|reg|<m>] [--reps N]
    uv run python ../research/prototipos/r32-agua-externa/examen/examen.py registrar <par>
    uv run python ../research/prototipos/r32-agua-externa/examen/examen.py capas <par>
    uv run python ../research/prototipos/r32-agua-externa/examen/examen.py medir <par>
    uv run python ../research/prototipos/r32-agua-externa/examen/examen.py zoom <par>

<par> = madrid-avila | la-mierla-guadalajara | niebla-huelva (las carpetas de data/reto).
- cadena: carga el par como la app (`wildfire.inputs.load`; «sin» = sin escala, como llega; «reg» = con la escala del
  registro), los detectores y la cadena de F1 sin y con orilla_estricta, con sus tiempos. Comprueba que la cadena sin
  ganchos da la máscara de la app. Máscaras: data/external/r32-agua/examen/<par>/mascaras@<esc>.npz.
- registrar: sitúa el par con `wildfire.registration` (el paquete de la app) contra cada L2A del mismo día de PARES,
  preparada en memoria (no toca data/external/reference_library). Escribe examen/<par>/registro.json.
- capas: el agua en la rejilla del par: SCL = 6 de las L2A del mismo día, WorldCover 80 y GSW > 0 (recortes de R21);
  y el quemado de referencia de EMS. data/external/r32-agua/examen/<par>/capas.npz.
- medir: las cifras (examen/<par>/medidas.json) y los recortes PNG de las peores masas de agua.
- zoom: los 2 peores sitios a resolución nativa (examen/<par>/zoom*.png y zoom.json).
"""
import argparse
import importlib.util
import json
import math
import sys
import time
import urllib.parse
import urllib.request
import warnings
from pathlib import Path

import numpy as np

warnings.filterwarnings("ignore")
AQUI = Path(__file__).resolve().parent
P = AQUI.parents[1]  # research/prototipos
REPO = P.parents[1]
sys.path[:0] = [str(P / "r17-orillas")]
import comun  # noqa: E402  R17: la cadena de F1 con ganchos (pone backend/src en el path)

sys.path[:0] = [str(P / "r31-nubes-estrictas")]
import reglas_estrictas as S  # noqa: E402  R31: orilla_estricta

EXT = REPO / "data/external"
DATOS = EXT / "r32-agua/examen"
RETO = REPO / "data/reto"
AGUA_M = 60.0  # cerca del agua: a ≤ 60 m (criterio de R32)
SOBRA_M = 100.0  # sobra: a más de 100 m del quemado de referencia (criterio de R32)
EMSR900 = EXT / "ems-emsr900"

# Por par: la fecha, las L2A del mismo día (la primera que exista de cada nombre), la caja holgada (o, s, e, n) y EMS.
# `real` = el quemado de referencia; `conocido` = otros productos que no cuentan como sobra (otras fechas u otro fuego).
PARES = {
    "madrid-avila": dict(
        fecha="2026-07-26", caja=(-5.0, 40.05, -3.3, 41.0),
        l2a=["madrid-avila/sentinel2/2026-07-26_S2B", "madrid-avila/sentinel2/2026-07-26_S2A",
             EXT / "sentinel2/sierra-oeste-2026/2026-07-26_S2B", EXT / "sentinel2/sierra-oeste-2026/2026-07-26_S2A"],
        real=[(EMSR900, "AOI02_DEL_M2"), (EMSR900, "AOI03_DEL_M2")],  # el 26 jul sobre S2B (docs/preparacion.md)
        conocido=[(EMSR900, p.name) for p in sorted(EMSR900.glob("AOI*"))]),  # cualquier fecha, como R17
    "la-mierla-guadalajara": dict(
        fecha="2026-07-21", caja=(-3.6, 40.75, -2.45, 41.45),
        l2a=["la-mierla-guadalajara/sentinel2/2026-07-21_S2C", EXT / "r25-madrid/la-mierla-2026/sentinel2/2026-07-21_S2C"],
        real=[("la-mierla-guadalajara/ems-emsr898", "AOI01_DEL_M1")],  # Sentinel-2 del 21 jul, 10:56
        conocido=[("la-mierla-guadalajara/ems-emsr898", "AOI02_DEL_M0")]),  # Selas, Sentinel-2 del 21 jul
    "niebla-huelva": dict(
        fecha="2026-08-08", caja=(-7.15, 37.1, -6.2, 37.85),
        l2a=["niebla-huelva/sentinel2/2026-08-08_S2A", "niebla-huelva/sentinel2/2026-08-08_S2B",
             "niebla-huelva/sentinel2/2026-08-08_S2C"],
        real=[("niebla-huelva/ems-emsr913", "AOI01_DEL_M0")],  # Legion del 8 ago, 06:43 UTC (S2 pasa hacia las 11)
        conocido=[("niebla-huelva/ems-emsr913", "AOI01_DEL_M1")]),  # Legion del 9 ago: lo que ardió después no sobra
}


def ruta(p):
    p = Path(p)
    return p if p.is_absolute() else DATOS / p


def archivos(par):
    carpeta = RETO / par
    return next(carpeta.glob("*True_color.jpg")), next(carpeta.glob("*SWIR.jpg"))


def salida(par):
    d = AQUI / par
    d.mkdir(parents=True, exist_ok=True)
    return d


def datos(par):
    d = DATOS / par
    d.mkdir(parents=True, exist_ok=True)
    return d


def registro(par):
    return json.loads((AQUI / par / "registro.json").read_text())


def mascara(det, forma):
    m = getattr(det, "mask", None)
    return np.zeros(forma, bool) if m is None else np.asarray(m, bool)


# ------------------------------------------------------------------ 1. la cadena, como la app

def escena(par, escala):
    tc, sw = archivos(par)
    t = time.perf_counter()
    scene = comun.load([comun.InputFile(p.name, p.read_bytes()) for p in (tc, sw)], escala)
    t_carga = time.perf_counter() - t
    dets, t_det = {}, {}
    for d in comun.REGISTRY:
        t = time.perf_counter()
        dets[d.kind] = comun.check_requirements(d, scene) or d.detect(scene, comun.DetectionContext(detections=dict(dets)))
        t_det[d.kind] = round(time.perf_counter() - t, 3)
    return scene, dets, t_carga, t_det


def cmd_cadena(par, esc, reps=1):
    escala = None if esc == "sin" else registro(par)["px_m"] if esc == "reg" else float(esc)
    scene, dets, t_carga, t_det = escena(par, escala)
    forma = scene.valid.shape
    fuego, app = mascara(dets.get("active_fire"), forma), mascara(dets.get("burned_area"), forma)
    tiempos = dict(carga=round(t_carga, 3), detectores=t_det, f1=[], f1_oe=[], orilla_sola=[])
    for _ in range(reps):
        t = time.perf_counter()
        f1 = comun.cadena(scene, fuego)
        tiempos["f1"].append(round(time.perf_counter() - t, 3))
        t = time.perf_counter()
        oe = comun.cadena(scene, fuego, **S.ganchos_orilla_estricta())
        tiempos["f1_oe"].append(round(time.perf_counter() - t, 3))
        domain, (b04, b8a, b12) = comun.ba._fill_overlay(scene)
        t = time.perf_counter()
        S.orilla_estricta(scene.bands["B02"], scene.bands["B03"], b04, b8a, b12, domain, fuego, scene.filter_scale_m)
        tiempos["orilla_sola"].append(round(time.perf_counter() - t, 3))
    info = dict(par=par, escala=esc, scale_m=scene.scale_m, filter_scale_m=scene.filter_scale_m, forma=list(forma),
                render_tc_supuesto=bool(scene.true_color_render_assumed),
                render_swir_supuesto=bool(scene.swir_render_assumed),
                igual_app=bool(np.array_equal(f1, app)), px_f1=int(f1.sum()), px_oe=int(oe.sum()),
                px_fuego=int(fuego.sum()), tiempos=tiempos)
    humo = mascara(dets.get("smoke"), forma)
    np.savez_compressed(datos(par) / f"mascaras@{esc}.npz", f1=f1, oe=oe, fuego=fuego, humo=humo, valid=scene.valid)
    (salida(par) / f"cadena@{esc}-{_maquina()}.json").write_text(json.dumps(info, indent=1))
    print(json.dumps(info, indent=1))
    assert info["igual_app"], "la cadena sin ganchos no da la máscara de la app"


def _maquina():
    import socket
    return socket.gethostname()


# ------------------------------------------------------------------ 2. situar en el mapa

def l2a_existentes(par):
    vistas, out = set(), []
    for p in PARES[par]["l2a"]:
        p = ruta(p)
        if p.name not in vistas and (p / "swir.tif").exists() and (p / "true_color.tif").exists():
            vistas.add(p.name)
            out.append(p)
    return out


def leer_render(carpeta):
    import rasterio
    imgs = {}
    for n in ("true_color", "swir"):
        with rasterio.open(carpeta / f"{n}.tif") as s:
            imgs[n] = np.moveaxis(s.read(), 0, -1)[..., :3]
            crs, T = s.crs.to_string(), tuple(s.transform)[:6]
    return imgs, crs, T


def escala_en_tierra(crs, T, forma):
    """Lado del píxel en metros de la UTM de la huella (x, y) y las esquinas en lon/lat."""
    from pyproj import Transformer
    from wildfire.registration.method import utm_crs
    a, b, c, d, e, f = T
    h, w = forma
    a_ll = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
    cx, cy = w / 2, h / 2
    lon, lat = a_ll.transform(a * cx + b * cy + c, d * cx + e * cy + f)
    a_utm = Transformer.from_crs(crs, utm_crs(lon, lat), always_xy=True)

    def utm(x, y):
        return np.array(a_utm.transform(a * x + b * y + c, d * x + e * y + f))

    px_x = np.linalg.norm(utm(cx + 100, cy) - utm(cx, cy)) / 100
    px_y = np.linalg.norm(utm(cx, cy + 100) - utm(cx, cy)) / 100
    esquinas = [a_ll.transform(a * x + b * y + c, d * x + e * y + f) for x, y in ((0, 0), (w, 0), (w, h), (0, h))]
    return float(px_x), float(px_y), [[round(lo, 5), round(la, 5)] for lo, la in esquinas]


def cmd_registrar(par):
    from PIL import Image
    from wildfire.registration import Registration, prepare_reference, register
    Image.MAX_IMAGE_PIXELS = None
    tc, sw = (np.asarray(Image.open(p).convert("RGB")) for p in archivos(par))
    forma = sw.shape[:2]
    intentos = []
    for carpeta in l2a_existentes(par):
        imgs, crs, T = leer_render(carpeta)
        t = time.perf_counter()
        ref = prepare_reference(carpeta.name, imgs["true_color"], imgs["swir"], crs, T)
        t_prep = time.perf_counter() - t
        r = register(tc, sw, [ref], "B12-B8A-B04")
        fila = dict(referencia=str(carpeta.relative_to(REPO)), preparar_s=round(t_prep, 1), segundos=round(r.seconds, 1),
                    intentos=[dict(imagen=a.image, inliers=a.inliers, aceptado=a.accepted) for a in r.attempts])
        if isinstance(r, Registration):
            px_x, px_y, esquinas = escala_en_tierra(r.crs, r.transform, forma)
            fila |= dict(aceptado=True, crs=r.crs, transform=list(r.transform), residuo_m=round(r.residual_m, 2),
                         inliers=r.inliers, imagen=r.image, px_m_x=round(px_x, 3), px_m_y=round(px_y, 3),
                         px_m=round(math.sqrt(px_x * px_y), 3), esquinas_lonlat=esquinas)
        else:
            fila |= dict(aceptado=False, motivo=r.reason)
        print(json.dumps(fila))
        intentos.append(fila)
    buenos = [f for f in intentos if f["aceptado"]]
    out = dict(par=par, forma=list(forma), intentos=intentos)
    if buenos:
        mejor = max(buenos, key=lambda f: f["inliers"])
        out |= {k: mejor[k] for k in ("crs", "transform", "residuo_m", "inliers", "px_m", "px_m_x", "px_m_y",
                                      "esquinas_lonlat", "referencia")}
    (salida(par) / "registro.json").write_text(json.dumps(out, indent=1))
    print("aceptado:", bool(buenos), out.get("px_m"), out.get("residuo_m"))


# ------------------------------------------------------------------ 3. el agua y la referencia en la rejilla del par

def _r21():
    spec = importlib.util.spec_from_file_location("r21_descargar", P / "r21-datos-externos/descargar.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _a_rejilla(src_path, banda, T, crs, forma, relleno=0):
    """Lleva una banda a la rejilla del par (vecino más cercano). `relleno` marca «sin dato»: GDAL cambia a
    relleno+1 los píxeles válidos que valen `relleno`, así que para GSW (0 = tierra seca) va 255."""
    import rasterio
    from rasterio.transform import Affine
    from rasterio.warp import Resampling, reproject
    out = np.full(forma, relleno, np.uint8)
    with rasterio.open(src_path) as s:
        reproject(rasterio.band(s, banda), out, dst_transform=Affine(*T), dst_crs=crs,
                  src_nodata=s.nodata if s.nodata is not None else relleno, dst_nodata=relleno,
                  resampling=Resampling.nearest)
    return out


def ems_geoms(lista):
    from shapely.geometry import shape as gshape
    geoms = []
    for base, prod in lista:
        for f in sorted((ruta(base) / prod).glob("*_observedEventA_v1.json")):
            geoms += [gshape(x["geometry"]) for x in json.loads(f.read_text())["features"] if x.get("geometry")]
    return geoms


def ems_en_rejilla(lista, T, crs, forma):
    from rasterio.features import rasterize
    from rasterio.transform import Affine
    geoms = ems_geoms(lista)
    if not geoms:
        return np.zeros(forma, bool)
    return rasterize(comun._proyectar(geoms, crs), forma, transform=Affine(*T), dtype="uint8").astype(bool)


def cmd_capas(par):
    cfg, reg = PARES[par], registro(par)
    T, crs, forma = reg["transform"], reg["crs"], tuple(reg["forma"])
    d = datos(par)
    r21 = _r21()
    caja = cfg["caja"]
    for nombre, urls in (("worldcover", r21.teselas_worldcover(caja)), ("gsw", r21.teselas_gsw(caja))):
        f = d / f"{nombre}.tif"
        if not f.exists():
            t = time.perf_counter()
            r21.recortar(urls, caja, f)
            print(nombre, f"{time.perf_counter() - t:.0f} s")
    wc = _a_rejilla(d / "worldcover.tif", 1, T, crs, forma)
    gsw = _a_rejilla(d / "gsw.tif", 1, T, crs, forma, relleno=255)
    scl6 = np.zeros(forma, bool)
    scl_dato = np.zeros(forma, bool)
    for carpeta in l2a_existentes(par):  # todas las pasadas del día: agua en cualquiera
        scl = _a_rejilla(carpeta / "bandas.tif", 8, T, crs, forma)
        scl6 |= scl == 6
        scl_dato |= scl > 0
    capas = dict(scl6=scl6, scl_dato=scl_dato, wc80=wc == 80, wc_dato=wc > 0, gsw=(gsw > 0) & (gsw <= 100),
                 gsw_dato=gsw != 255,
                 real=ems_en_rejilla(cfg["real"], T, crs, forma),
                 conocido=ems_en_rejilla(cfg["real"] + cfg["conocido"], T, crs, forma))
    for k in ("scl6", "wc80", "gsw"):  # el 15 oct, GDAL dejó la GSW entera como agua (relleno = 0): que no vuelva
        assert capas[k].mean() < 0.5, f"{k}: más de la mitad de la rejilla es agua; revisa el relleno de _a_rejilla"
    np.savez_compressed(d / "capas.npz", **capas)
    print({k: int(v.sum()) for k, v in capas.items()})


# ------------------------------------------------------------------ 4. medir

OVERPASS = ("https://maps.mail.ru/osm/tools/overpass/api/interpreter", "https://overpass-api.de/api/interpreter")


def nombre_osm(lon, lat, radio_m=800):
    """El nombre de OSM (Overpass) de la masa de agua más cercana al punto o, si no hay, del río o arroyo más
    cercano. None si no hay nombre o no contesta ningún servidor (el 15 oct, overpass-api.de daba 502)."""
    q = (f'[out:json][timeout:20];(nwr(around:{radio_m},{lat},{lon})["natural"="water"]["name"];'
         f'nwr(around:{radio_m},{lat},{lon})["landuse"="reservoir"]["name"];'
         f'way(around:{radio_m},{lat},{lon})["waterway"]["name"];);out tags center;')
    for url in OVERPASS:
        try:
            req = urllib.request.Request(url, data=urllib.parse.urlencode({"data": q}).encode(),
                                         headers={"User-Agent": "malackathon-r32-examen"})
            els = json.loads(urllib.request.urlopen(req, timeout=15).read())["elements"]
        except Exception as err:  # noqa: BLE001  Overpass a veces no contesta: se prueba el siguiente
            print("overpass:", url, err)
            continue
        if not els:
            return None

        def clave(el):
            c = el.get("center") or {}
            return ("waterway" in el.get("tags", {}), math.hypot(c.get("lon", 1e3) - lon, c.get("lat", 1e3) - lat))

        return min(els, key=clave)["tags"]["name"]
    try:  # sin Overpass, al menos el municipio (Nominatim, una petición por segundo)
        time.sleep(1.1)
        url = f"https://nominatim.openstreetmap.org/reverse?format=jsonv2&zoom=10&lat={lat}&lon={lon}"
        r = json.loads(urllib.request.urlopen(urllib.request.Request(
            url, headers={"User-Agent": "malackathon-r32-examen"}), timeout=20).read())
        return f"sin nombre en OSM; municipio: {r['name']}" if r.get("name") else None
    except Exception as err:  # noqa: BLE001
        print("nominatim:", err)
        return None


def _cifras(m, real, agua, cerca, sobra, px_ha, scl6=None):
    ha = m.sum() * px_ha
    r = dict(marcado_ha=ha, acierta_ha=(m & real).sum() * px_ha,
             recall_pct=(m & real).sum() / max(real.sum(), 1) * 100,
             cerca_agua_ha=(m & cerca).sum() * px_ha, cerca_agua_pct=(m & cerca).sum() * px_ha / max(ha, 1e-9) * 100,
             en_agua_ha=(m & agua).sum() * px_ha,
             orilla_sobra_ha=(m & cerca & sobra).sum() * px_ha,  # el falso positivo del criterio de R32
             sobra_ha=(m & sobra).sum() * px_ha)
    if scl6 is not None:  # el agua del día (SCL = 6 sobre agua conocida) y el vaso (agua conocida, hoy seca)
        r |= dict(en_agua_del_dia_ha=(m & agua & scl6).sum() * px_ha, en_vaso_ha=(m & agua & ~scl6).sum() * px_ha)
    return {k: round(float(v), 2) for k, v in r.items()}


def cmd_medir(par, n_peores=4):
    """Dos definiciones del agua: «union» = SCL 6 ∪ WorldCover 80 ∪ GSW > 0 (la del encargo) y «conocida» =
    WorldCover 80 ∪ GSW > 0. Se dan las dos porque la SCL del día llama agua a parte de la cicatriz recién
    quemada (en Ávila-Madrid, 552 ha de SCL 6 fuera de GSW y WorldCover, 458 dentro de EMS). Las masas de agua
    se cuentan con «conocida»."""
    from pyproj import Transformer
    from scipy import ndimage as ndi
    reg = registro(par)
    T, crs, forma, px_m = reg["transform"], reg["crs"], tuple(reg["forma"]), reg["px_m"]
    px_ha = reg["px_m_x"] * reg["px_m_y"] / 1e4
    c = np.load(datos(par) / "capas.npz")
    scl6, conocida = c["scl6"], c["wc80"] | c["gsw"]
    union = scl6 | conocida
    real, conocido = c["real"], c["conocido"]
    sobra = ndi.distance_transform_edt(~conocido) * px_m > SOBRA_M
    cerca_union = ndi.distance_transform_edt(~union) * px_m <= AGUA_M
    d_agua, (iy, ix) = ndi.distance_transform_edt(~conocida, return_indices=True)
    cerca = d_agua * px_m <= AGUA_M
    lab, n_lab = ndi.label(conocida, np.ones((3, 3), bool))
    lab_cerca = np.where(cerca, lab[iy, ix], 0)
    del iy, ix, d_agua
    solo_scl = scl6 & ~conocida
    out = dict(par=par, px_m=px_m, px_ha=px_ha, registro=dict(residuo_m=reg["residuo_m"], inliers=reg["inliers"],
                                                              referencia=reg["referencia"]),
               agua_ha={k: round(float(v), 1) for k, v in dict(
                   scl6=scl6.sum() * px_ha, wc80=c["wc80"].sum() * px_ha, gsw=c["gsw"].sum() * px_ha,
                   union=union.sum() * px_ha, conocida=conocida.sum() * px_ha,
                   agua_del_dia=(scl6 & conocida).sum() * px_ha, vaso=(conocida & ~scl6).sum() * px_ha,
                   scl6_fuera_de_conocida=solo_scl.sum() * px_ha,
                   scl6_fuera_de_conocida_en_ems=(solo_scl & real).sum() * px_ha).items()},
               cobertura=dict(scl=float(c["scl_dato"].mean()), wc=float(c["wc_dato"].mean()),
                              gsw=float(c["gsw_dato"].mean())),
               real_ha=round(float(real.sum() * px_ha), 1), escalas={})
    por_masa = {}
    marcado = np.zeros(forma, bool)
    for esc in ("sin", "reg"):
        f = datos(par) / f"mascaras@{esc}.npz"
        if not f.exists():
            continue
        z = np.load(f)
        f1, oe = z["f1"], z["oe"]
        marcado |= f1
        fila = {}
        for nombre, m in (("f1", f1), ("f1_oe", oe)):
            fila[nombre] = dict(union=_cifras(m, real, union, cerca_union, sobra, px_ha),
                                conocida=_cifras(m, real, conocida, cerca, sobra, px_ha, scl6))
            por_masa[(esc, nombre)] = np.bincount(lab_cerca[m], minlength=n_lab + 1)[1:] * px_ha
        acierta = (f1 & real).sum()
        fila["oe_frente_a_f1"] = {k: round(float(v), 3) for k, v in dict(
            perdida_pct=(f1 & ~oe & real).sum() / max(acierta, 1) * 100,
            perdida_ha=(f1 & ~oe & real).sum() * px_ha,
            sobra_quitada_ha=(f1 & ~oe & sobra).sum() * px_ha,
            orilla_quitada_ha_union=(f1 & ~oe & sobra & cerca_union).sum() * px_ha,
            orilla_quitada_ha_conocida=(f1 & ~oe & sobra & cerca).sum() * px_ha,
            quitada_ha=(f1 & ~oe).sum() * px_ha, anadida_ha=(oe & ~f1).sum() * px_ha).items()}
        out["escalas"][esc] = fila
    # Las masas de agua conocida con más área marcada cerca (F1, cualquier escala), con su nombre de OSM
    peor = np.max([v for (e, n), v in por_masa.items() if n == "f1"], axis=0)
    orden = [i for i in np.argsort(-peor) if peor[i] > 0][:8]
    a_ll = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
    a, b, c0, d, e, f = T
    objs = ndi.find_objects(lab)
    cache_f = salida(par) / "nombres.json"
    cache = json.loads(cache_f.read_text()) if cache_f.exists() else {}
    masas = []
    for i in orden:
        sl = objs[i]
        x0, x1, y0, y1 = sl[1].start, sl[1].stop, sl[0].start, sl[0].stop
        ys, xs = np.nonzero((lab_cerca == i + 1) & marcado)  # el punto: la mediana de lo marcado junto a ella
        px, py = (float(np.median(xs)) + 0.5, float(np.median(ys)) + 0.5) if len(xs) else ((x0 + x1) / 2, (y0 + y1) / 2)
        clon, clat = a_ll.transform(a * px + b * py + c0, d * px + e * py + f)
        wy, wx = np.nonzero(lab[sl] == i + 1)  # el nombre se busca en el agua más cercana a ese punto
        k = np.argmin((wx + x0 - px) ** 2 + (wy + y0 - py) ** 2)
        qx, qy = wx[k] + x0 + 0.5, wy[k] + y0 + 0.5
        qlon, qlat = a_ll.transform(a * qx + b * qy + c0, d * qx + e * qy + f)
        clave = f"{qlon:.4f},{qlat:.4f}"
        if not cache.get(clave) or cache[clave].startswith("sin nombre"):
            cache[clave] = nombre_osm(qlon, qlat) or "sin nombre en OSM"
            cache_f.write_text(json.dumps(cache, indent=1, ensure_ascii=False))
        masa = dict(id=int(i + 1), nombre=cache[clave], lon=round(clon, 4), lat=round(clat, 4),
                    punto_px=[int(px), int(py)], agua_ha=round(float((lab[sl] == i + 1).sum() * px_ha), 1),
                    agua_del_dia_ha=round(float(((lab[sl] == i + 1) & scl6[sl]).sum() * px_ha), 1),
                    caja_px=[x0, y0, x1, y1])
        for (esc, nom), v in por_masa.items():
            masa[f"{nom}@{esc}_ha"] = round(float(v[i]), 1)
        masas.append(masa)
        print(masa)
    out["masas"] = masas
    (salida(par) / "medidas.json").write_text(json.dumps(out, indent=1, ensure_ascii=False, default=float))
    for viejo in salida(par).glob("recorte-masa*.png"):
        viejo.unlink()
    recortes(par, masas[:n_peores], lab, conocida, real, scl6)
    print(json.dumps(out["escalas"], indent=1))


def recortes(par, masas, lab, agua, real, scl6, lado=640, max_kb=300):
    """PNG de las peores masas: True Color, F1 que orilla_estricta deja (rojo), lo que quita (amarillo), agua
    conocida (borde cian), SCL 6 fuera de ella (borde magenta) y EMS (borde blanco). Máscaras sin escala, como
    llega el par."""
    from PIL import Image
    from scipy import ndimage as ndi
    Image.MAX_IMAGE_PIXELS = None
    tc = Image.open(archivos(par)[0]).convert("RGB")
    z = np.load(datos(par) / "mascaras@sin.npz")
    f1, oe = z["f1"], z["oe"]
    for m in masas:
        x0, y0, x1, y1 = m["caja_px"]
        cx, cy = m["punto_px"]  # centrado en lo marcado junto a esta masa
        r = max(min(max(x1 - x0, y1 - y0) // 2 + 40, 700), 200)
        X0, Y0 = max(cx - r, 0), max(cy - r, 0)
        X1, Y1 = min(cx + r, f1.shape[1]), min(cy + r, f1.shape[0])
        img = np.asarray(tc.crop((X0, Y0, X1, Y1))).astype(np.float32)
        win = (slice(Y0, Y1), slice(X0, X1))
        k_f1, k_oe = f1[win], oe[win]
        img[k_oe] = 0.45 * img[k_oe] + 0.55 * np.array([255, 30, 30])
        quit_ = k_f1 & ~k_oe
        img[quit_] = 0.4 * img[quit_] + 0.6 * np.array([255, 230, 0])
        for capa, color in ((agua[win], (0, 230, 255)), ((scl6 & ~agua)[win], (255, 0, 255)),
                            (real[win], (255, 255, 255))):
            borde = capa & ~ndi.binary_erosion(capa)
            img[borde] = color
        im = Image.fromarray(img.clip(0, 255).astype(np.uint8))
        im.thumbnail((lado, lado))
        f = salida(par) / f"recorte-masa{m['id']}.png"
        while True:
            im.quantize(colors=128).save(f, optimize=True)
            if f.stat().st_size <= max_kb * 1024 or im.width < 200:
                break
            im.thumbnail((int(im.width * 0.8), int(im.height * 0.8)))
        print(f, f.stat().st_size // 1024, "KB")


def cmd_zoom(par, lado=256, n=2):
    """Los `n` peores sitios a resolución nativa: ventanas de `lado` px con más falso positivo de agua sin escala
    (marcado sobre el agua del día, o a ≤ 60 m del agua conocida y a más de 100 m de EMS). PNG ampliado ×2."""
    from PIL import Image
    from scipy import ndimage as ndi
    Image.MAX_IMAGE_PIXELS = None
    reg = registro(par)
    px_m, px_ha = reg["px_m"], reg["px_m_x"] * reg["px_m_y"] / 1e4
    c = np.load(datos(par) / "capas.npz")
    conocida, real = c["wc80"] | c["gsw"], c["real"]
    z = np.load(datos(par) / "mascaras@sin.npz")
    f1, oe = z["f1"], z["oe"]
    sobra = ndi.distance_transform_edt(~c["conocido"]) * px_m > SOBRA_M
    cerca = ndi.distance_transform_edt(~conocida) * px_m <= AGUA_M
    fp = f1 & ((conocida & c["scl6"]) | (cerca & sobra))
    densidad = ndi.uniform_filter(fp.astype(np.float32), lado)
    tc = Image.open(archivos(par)[0]).convert("RGB")
    sitios = []
    for k in range(n):
        y, x = np.unravel_index(np.argmax(densidad), densidad.shape)
        if densidad[y, x] <= 0:
            break
        Y0 = min(max(y - lado // 2, 0), f1.shape[0] - lado)  # la ventana, entera dentro de la imagen
        X0 = min(max(x - lado // 2, 0), f1.shape[1] - lado)
        win = (slice(Y0, Y0 + lado), slice(X0, X0 + lado))
        img = np.asarray(tc.crop((X0, Y0, X0 + lado, Y0 + lado))).astype(np.float32)
        k_oe, quit_ = oe[win], f1[win] & ~oe[win]
        img[k_oe] = 0.5 * img[k_oe] + 0.5 * np.array([255, 30, 30])
        img[quit_] = 0.4 * img[quit_] + 0.6 * np.array([255, 230, 0])
        for capa, color in ((conocida[win], (0, 230, 255)), (real[win], (255, 255, 255))):
            img[capa & ~ndi.binary_erosion(capa)] = color
        f = salida(par) / f"zoom{k + 1}.png"
        Image.fromarray(img.clip(0, 255).astype(np.uint8)).resize((lado * 2, lado * 2), Image.NEAREST) \
            .quantize(colors=128).save(f, optimize=True)
        sitios.append(dict(png=f.name, ventana_px=[int(X0), int(Y0), lado], fp_ha=round(float(fp[win].sum() * px_ha), 2),
                           f1_ha=round(float(f1[win].sum() * px_ha), 2), quita_oe_ha=round(float(quit_.sum() * px_ha), 2)))
        densidad[max(y - lado, 0):y + lado, max(x - lado, 0):x + lado] = 0  # el siguiente, en otro sitio
        print(sitios[-1], f.stat().st_size // 1024, "KB")
    (salida(par) / "zoom.json").write_text(json.dumps(sitios, indent=1))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("orden", choices=("cadena", "registrar", "capas", "medir", "zoom"))
    ap.add_argument("par", choices=sorted(PARES))
    ap.add_argument("--escala", default="sin")
    ap.add_argument("--reps", type=int, default=1)
    a = ap.parse_args()
    if a.orden == "cadena":
        cmd_cadena(a.par, a.escala, a.reps)
    elif a.orden == "registrar":
        cmd_registrar(a.par)
    elif a.orden == "capas":
        cmd_capas(a.par)
    elif a.orden == "zoom":
        cmd_zoom(a.par)
    else:
        cmd_medir(a.par)


if __name__ == "__main__":
    main()
