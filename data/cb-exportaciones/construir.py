# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "pillow>=10", "rasterio>=1.4", "pyproj>=3.6", "shapely>=2", "opencv-python-headless>=4.10"]
# ///
"""Copia a git las exportaciones reales del 24 jul (R12) y escribe el caso.json de cada una.

    uv run data/cb-exportaciones/construir.py      # desde la raíz del repo; necesita data/external

Lee data/external/cb-exportaciones (R12), la escena S2C del 24 jul y el producto EMS AOI03_DEL_M0.
Las imágenes y los evalscripts se copian byte a byte. La malla de la analítica sale de su GeoTIFF
float32; la de la básica, de registrarla contra la analítica. Todas las comprobaciones son `assert`:
si una falla, el script termina con código distinto de 0 y no escribe nada.
"""

import io
import json
import math
import shutil
import time
from pathlib import Path

import cv2
import numpy as np
import rasterio
import shapely
from PIL import Image, JpegImagePlugin
from pyproj import CRS, Geod, Transformer
from rasterio.features import rasterize
from rasterio.transform import Affine

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[1]
ORIGEN = RAIZ / "data/external/cb-exportaciones"
ESCENA = "data/external/sentinel2/sierra-oeste-2026/2026-07-24_S2C"
EMS = RAIZ / "data/external/ems-emsr900/AOI03_DEL_M0"
FECHA = "2026-07-24"
DESTINO = AQUI / FECHA
CAPAS = ("true_color", "swir")
M_ZOOM0 = 156543.03392804097  # m/px de Web Mercator en el zoom 0, con teselas de 256 px
TEXTOS = {  # los mismos que en los casos generados cb-por-defecto
    "true_color": "B04-B03-B02 L2A optimized de Copernicus Browser",
    "swir": "B12-B8A-B04 HighlightCompressVisualizer(0, 0.4): lineal x2,5 hasta 0,368 y comprimido hasta 0,8",
}
GEOD = Geod(ellps="WGS84")


def leer_rgb(ruta):
    with Image.open(ruta) as im:
        return np.asarray(im.convert("RGB"))


def gris(rgb):
    """Gris con contraste local igualado (CLAHE), como en R07."""
    return cv2.createCLAHE(2.0, (8, 8)).apply(np.round(rgb.mean(-1)).astype(np.uint8))


SIFT = cv2.SIFT_create()


def rasgos(img):
    kp, desc = SIFT.detectAndCompute(img, None)
    return np.float64([k.pt for k in kp]) + 0.5, desc  # píxel continuo: el centro del (0, 0) es (0,5, 0,5)


def emparejar(rq, rr):
    """Parejas (consulta, referencia) con el test de ratio de Lowe; fuerza bruta para que sea determinista."""
    pares = cv2.BFMatcher(cv2.NORM_L2).knnMatch(rq[1], rr[1], k=2)
    buenos = [m for m, n in pares if m.distance < 0.8 * n.distance]
    return rq[0][[m.queryIdx for m in buenos]], rr[0][[m.trainIdx for m in buenos]]


def ajuste_separable(p, X, Y, umbral=1.5):
    """X = c + a·u, Y = f + e·v (sin giro, a y e libres), robusto con RANSAC. Residuo en píxeles de p."""
    rng = np.random.default_rng(0)
    mejor = np.zeros(len(p), bool)
    for _ in range(2000):
        i, j = rng.choice(len(p), 2, replace=False)
        if min(abs(p[i] - p[j])) < 50:
            continue
        ax, ay = np.polyfit(p[[i, j], 0], X[[i, j]], 1), np.polyfit(p[[i, j], 1], Y[[i, j]], 1)
        dentro = np.hypot((X - ax[1]) / ax[0] - p[:, 0], (Y - ay[1]) / ay[0] - p[:, 1]) < umbral
        if dentro.sum() > mejor.sum():
            mejor = dentro
    for _ in range(3):  # mínimos cuadrados sobre los inliers y vuelta a seleccionarlos
        ax, ay = np.polyfit(p[mejor, 0], X[mejor], 1), np.polyfit(p[mejor, 1], Y[mejor], 1)
        A = Affine(ax[0], 0, ax[1], 0, ay[0], ay[1])
        d = np.column_stack(~A * (X, Y)) - p
        mejor = np.hypot(*d.T) < umbral
    return A, mejor, d


def error_caja(p, d, forma, n=(8, 5)):
    """Error de la caja: mediana del residuo en bloques de 8 × 5. Quita el ruido de cada rasgo y deja lo sistemático."""
    bx = np.minimum((p[:, 0] / forma[1] * n[0]).astype(int), n[0] - 1)
    by = np.minimum((p[:, 1] / forma[0] * n[1]).astype(int), n[1] - 1)
    med = [np.median(d[(bx == i) & (by == j)], axis=0) for i in range(n[0]) for j in range(n[1])
           if np.count_nonzero((bx == i) & (by == j)) >= 20]
    norma = np.hypot(*np.array(med).T)
    return float(np.sqrt(np.mean(norma**2))), float(norma.max()), len(med)


def barra(tc, sw, salto=20):
    """Filas de la barra superior, como en R05 (exportacion_real.barra): el mayor salto de la mediana
    de luz por fila en el 10 % de arriba, si pasa de `salto` niveles. 0 sin barra."""
    n = max(2, tc.shape[0] // 10)
    d = np.diff(np.median((tc[:n].astype(np.float32).mean(-1) + sw[:n].astype(np.float32).mean(-1)) / 2, axis=1))
    k = int(np.argmax(d))
    return k + 1 if d[k] > salto else 0


def esquinas(w, h):
    return np.array([(0, 0), (w, 0), (0, h), (w, h)], float)


def malla_metrica(crs_nativo, T, w, h):
    """CRS métrico en el que la malla es exactamente afín, y su transform.

    4326 → equirectangular esférica; 3857 → Mercator esférica (= EPSG:3857 · cos lat_ts). Las dos usan la
    latitud geodésica tal cual (+nadgrids=@null), así que son lineales en los ejes de la malla nativa.
    """
    lon, lat = Transformer.from_crs(crs_nativo, "OGC:CRS84", always_xy=True).transform(*(T * (w / 2, h / 2)))
    proj = "eqc" if crs_nativo == "EPSG:4326" else "merc"
    crs = (f"+proj={proj} +a=6378137 +b=6378137 +lat_ts={lat:.4f} +lon_0=0 +x_0=0 +y_0=0 +units=m "
           "+nadgrids=@null +no_defs")
    a_metrico = Transformer.from_crs(crs_nativo, crs, always_xy=True)
    (x0, x1), (y0, y1) = a_metrico.transform(*(T * (np.array([0, w]), np.array([0, h]))))
    M = Affine((x1 - x0) / w, 0, x0, 0, (y1 - y0) / h, y0)
    # (1) de la malla nativa a la métrica es afín: residuo < 1e-6 m en una rejilla de 11 × 11 (con las esquinas)
    u, v = (g.ravel() for g in np.meshgrid(np.linspace(0, w, 11), np.linspace(0, h, 11)))
    residuo = np.hypot(*(np.array(a_metrico.transform(*(T * (u, v)))) - np.array(M * (u, v))))
    assert residuo.max() < 1e-6, (crs, residuo.max())
    # (2) lo que exige ems_ground_truth: proyectado, no EPSG:3857, ejes en metros
    c = CRS.from_user_input(crs)
    assert c.is_projected and c.to_epsg() != 3857, crs
    assert all(e.unit_name == "metre" and e.unit_conversion_factor == 1 for e in c.axis_info[:2]), crs
    # (3) escala frente a metros geodésicos, en 9 × 9 centros de píxel, en x y en y
    u, v = (g.ravel() for g in np.meshgrid(np.linspace(0.5, w - 1.5, 9), np.linspace(0.5, h - 1.5, 9)))
    a_ll = Transformer.from_crs(crs, "OGC:CRS84", always_xy=True)
    ll = a_ll.transform(*(M * (u, v)))
    dx = GEOD.inv(*ll, *a_ll.transform(*(M * (u + 1, v))))[2]
    dy = GEOD.inv(*ll, *a_ll.transform(*(M * (u, v + 1))))[2]
    error_escala = max(np.abs(abs(M.a) / dx - 1).max(), np.abs(abs(M.e) / dy - 1).max())
    # metros reales del píxel central (media geométrica de ancho y alto)
    centro = a_ll.transform(*(M * (w / 2, h / 2)))
    lado = math.sqrt(GEOD.inv(*centro, *a_ll.transform(*(M * (w / 2 + 1, h / 2))))[2]
                     * GEOD.inv(*centro, *a_ll.transform(*(M * (w / 2, h / 2 + 1))))[2])
    return crs, M, float(error_escala), lado


def caja_crs84(crs_nativo, T, w, h):
    lon, lat = Transformer.from_crs(crs_nativo, "OGC:CRS84", always_xy=True).transform(*(T * esquinas(w, h).T))
    return [round(min(lon), 6), round(min(lat), 6), round(max(lon), 6), round(max(lat), 6)]


def coma(x, n):
    return f"{x:.{n}f}".replace(".", ",")


def coeficientes(T):
    return [T.a, T.b, T.c, T.d, T.e, T.f]


def capa_ems(nombre):
    (ruta,) = EMS.glob(f"*_{nombre}_v1.json")
    return [shapely.geometry.shape(f["geometry"]) for f in json.loads(ruta.read_text())["features"]]


QUEMADO, AOI = capa_ems("observedEventA"), shapely.union_all(capa_ems("areaOfInterestA"))


def a_crs(geoms, crs):
    t = Transformer.from_crs("OGC:CRS84", crs, always_xy=True)
    return [shapely.transform(g, lambda xy: np.column_stack(t.transform(xy[:, 0], xy[:, 1]))) for g in geoms]


def desplazamiento_ems(T, crs, swir, barra, R=6, k=4):
    """Desplazamiento entero (dx, dy) ∈ [-R, R]² de la malla, T·traslación(dx, dy), que mejor casa el área
    quemada de EMS con un indicador de quemado de la propia SWIR. Devuelve el pico entero, el subpíxel, la
    correlación en el pico y su contraste: cuánto baja la correlación con la malla movida 3 px o más del pico."""
    h, w = swir.shape[:2]
    quemado = a_crs(QUEMADO, crs)
    # Fracción quemada por píxel (supermuestreo k × k) en un lienzo con R píxeles de margen
    fino = rasterize(quemado, ((h + 2 * R) * k, (w + 2 * R) * k), transform=T * Affine.translation(-R, -R)
                     * Affine.scale(1 / k), dtype="uint8")
    frac = fino.reshape(h + 2 * R, k, w + 2 * R, k).mean(axis=(1, 3))
    # Indicador: B12 alto frente a B8A (rojo frente a verde en la SWIR)
    r, g = swir[..., 0].astype(float), swir[..., 1].astype(float)
    indicador = (r - g) / (r + g + 1)
    # Dominio: caja del AOI con 8 px de margen, sin la barra superior y sin etiquetas (píxeles claros y su halo)
    x0, y0, x1, y1 = a_crs([AOI], crs)[0].bounds
    (c0, c1), (f1, f0) = ~T * (np.array([x0, x1]), np.array([y0, y1]))
    dominio = np.zeros((h, w), bool)
    dominio[max(int(f0) - 8, barra + 2):int(f1) + 9, max(int(c0) - 8, 0):int(c1) + 9] = True
    dominio &= ~cv2.dilate((swir.min(-1) > 150).astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
    i = indicador[dominio]
    puntos = np.full((2 * R + 1, 2 * R + 1), np.nan)
    for dy in range(-R, R + 1):
        for dx in range(-R, R + 1):
            puntos[dy + R, dx + R] = np.corrcoef(i, frac[R + dy:R + dy + h, R + dx:R + dx + w][dominio])[0, 1]
    fy, fx = np.unravel_index(np.nanargmax(puntos), puntos.shape)
    pico = (int(fx - R), int(fy - R))
    yy, xx = np.mgrid[:2 * R + 1, :2 * R + 1]
    contraste = float(puntos.max() - puntos[np.maximum(abs(yy - fy), abs(xx - fx)) >= 3].max())
    if fx in (0, 2 * R) or fy in (0, 2 * R):  # en el borde de la ventana no hay parábola
        return pico, pico, float(puntos.max()), contraste

    def vertice(a, b, c):  # de la parábola que pasa por tres puntos seguidos
        return 0.5 * (a - c) / (a - 2 * b + c)

    sub = (pico[0] + vertice(*puntos[fy, fx - 1:fx + 2]), pico[1] + vertice(*puntos[fy - 1:fy + 2, fx]))
    return pico, sub, float(puntos.max()), contraste


def comprobar_ems(caso, swir, barra):
    """Con la malla del caso, el pico cae a ≤ 1 px de (0, 0), con correlación clara y un pico que se distingue de
    la malla movida 3 px. La sensibilidad se mide con el contraste y no moviendo la malla (o la imagen) 3 px: la
    búsqueda es por traslaciones, así que el pico se movería −3 px con cualquier imagen, también con ruido."""
    T, crs = Affine(*caso["transform"]), caso["crs"]
    pico, sub, corr, contraste = desplazamiento_ems(T, crs, swir, barra)
    # Con los datos reales: r 0,54–0,56 y contraste 0,016–0,036. Con una SWIR de ruido: r < 0,01, contraste ≤ 0,002
    # (y el pico cae a ≤ 1 px en 2 de 60 pruebas).
    assert corr > 0.3, corr
    assert contraste > 0.01, contraste
    assert max(abs(pico[0]), abs(pico[1])) <= 1, pico
    return pico, sub, corr, contraste


def calidad_jpeg(ruta):
    """Calidad IJG cuyas tablas de cuantización coinciden con las del archivo, y su submuestreo de croma."""
    with Image.open(ruta) as im:
        tablas, muestreo = {k: list(v) for k, v in im.quantization.items()}, JpegImagePlugin.get_sampling(im)
    for q in range(50, 101):
        b = io.BytesIO()
        Image.new("RGB", (16, 16)).save(b, "JPEG", quality=q)
        with Image.open(b) as prueba:
            if {k: list(v) for k, v in prueba.quantization.items()} == tablas:
                return q, {2: "4:2:0", 1: "4:2:2", 0: "4:4:4"}.get(muestreo, str(muestreo))
    return None, muestreo


def principal():
    t0 = time.perf_counter()
    cv2.setNumThreads(2)
    descargas = ("analitica.png", "basica.png", "basica.jpg")
    origen = {(c, d): ORIGEN / f"{FECHA}_{c}_{d}" for c in CAPAS for d in descargas}
    for ruta in origen.values():
        assert ruta.exists(), f"falta {ruta}: es una exportación local, no versionada"
    for (_, d), ruta in origen.items():  # los PNG son RGBA con el alfa opaco; el JPG, RGB
        with Image.open(ruta) as im:
            assert im.mode == ("RGB" if d.endswith(".jpg") else "RGBA"), (ruta, im.mode)
            assert im.mode == "RGB" or np.asarray(im)[..., 3].min() == 255, ruta

    # --- Analítica: malla exacta del GeoTIFF float32 de la misma descarga ---
    mallas, img_ana = {}, {c: leer_rgb(origen[c, "analitica.png"]) for c in CAPAS}
    tc, sw = img_ana.values()
    assert barra(tc, tc) == barra(sw, sw) == barra(tc, sw) == 0  # la analítica no lleva barra (R05: salto ≤ 2,3)
    for c in CAPAS:
        with rasterio.open(ORIGEN / f"{FECHA}_{c}_analitica_f32.tif") as s:
            T, crs_tif, (h, w), valores = s.transform, s.crs.to_string(), s.shape, s.read()
        png = img_ana[c]
        assert crs_tif == "EPSG:4326" and png.shape == (h, w, 3), (crs_tif, png.shape)
        # el PNG es el TIFF pasado a 8 bits: comparte malla píxel a píxel (R12)
        dif = np.abs(png.astype(int) - np.round(np.clip(valores, 0, 1) * 255).transpose(1, 2, 0))
        assert dif.max() <= 1 and np.mean(dif == 0) > 0.999, (c, dif.max(), np.mean(dif == 0))
        mallas[c] = T
    assert mallas["true_color"] == mallas["swir"]
    T_ana, (h_a, w_a) = mallas["swir"], (h, w)

    # Comprobación independiente de la malla de la analítica: contra la escena S2C (UTM, de Earth Search)
    with rasterio.open(RAIZ / ESCENA / "bandas.tif") as s:
        T_esc = s.transform
    esc = gris(leer_rgb(RAIZ / ESCENA / "swir.png"))
    esc_red = cv2.resize(esc, (esc.shape[1] // 3, esc.shape[0] // 3), interpolation=cv2.INTER_AREA)
    f_esc = np.array([esc.shape[1] / esc_red.shape[1], esc.shape[0] / esc_red.shape[0]])
    ana = {c: rasgos(gris(img_ana[c])) for c in CAPAS}
    pq, pr = emparejar(ana["swir"], rasgos(esc_red))
    lon, lat = Transformer.from_crs("EPSG:32630", "EPSG:4326", always_xy=True).transform(
        *(T_esc * (pr * f_esc).T))
    T_esc_ana, inl, _ = ajuste_separable(pq, np.asarray(lon), np.asarray(lat), umbral=2.0)
    e = esquinas(w_a, h_a)
    dif_ana = np.hypot(*(np.column_stack(~T_ana * (T_esc_ana * e.T)) - e).T).max()
    assert dif_ana < 0.2, dif_ana
    print(f"analítica frente a la escena S2C: {inl.sum()} inliers, malla del TIFF a ≤ {dif_ana:.3f} px en las esquinas")

    casos = {}
    crs_m, M, err_escala, lado = malla_metrica("EPSG:4326", T_ana, w_a, h_a)
    assert err_escala < 0.005, err_escala
    print(f"analitica-png: {crs_m}\n  escala ≤ {100 * err_escala:.2f} % frente a la geodésica; píxel {lado:.2f} m")
    casos["analitica-png"] = {
        "escena_equivalente": ESCENA,
        "fuente": f"Copernicus Browser, Sentinel-2 L2A del {FECHA}: descarga analítica en PNG, resolución por "
                  "defecto (MEDIUM, 1250 × 767 px, EPSG:4326)",
        "formato": "PNG",
        "ganancia": 2.5,
        **TEXTOS,
        "resolucion_m": round(lado, 1),
        "crs": crs_m,
        "transform": coeficientes(M),
        "crs_nativo": "EPSG:4326",
        "transform_nativo": coeficientes(T_ana),
        "caja_crs84": caja_crs84("EPSG:4326", T_ana, w_a, h_a),
        "caja_origen": f"exacta, del GeoTIFF float32 de la misma descarga ({FECHA}_<capa>_analitica_f32.tif); "
                       f"la escena S2C la confirma a ≤ {coma(dif_ana, 3)} px",
        "barra_superior_filas": 0,
    }

    # --- Básica: malla estimada registrándola contra la analítica, por imagen ---
    a_3857 = Transformer.from_crs("EPSG:4326", "EPSG:3857", always_xy=True)
    salida_basica = {}
    for d in ("basica.png", "basica.jpg"):
        nombre = "basica-" + d.split(".")[1]
        img = {c: leer_rgb(origen[c, d]) for c in CAPAS}
        h_b, w_b = img["swir"].shape[:2]
        tc, sw = img.values()
        barras = {barra(tc, tc), barra(sw, sw), barra(tc, sw)}
        assert len(barras) == 1 and 0 not in barras, barras
        (n_barra,) = barras
        datos, por_capa, motivo = {}, {}, None
        for c in CAPAS:
            pb, pa = emparejar(rasgos(gris(img[c])), ana[c])
            fuera = pb[:, 1] > n_barra + 2  # sin la barra superior; las etiquetas las quita el RANSAC
            pb, pa = pb[fuera], pa[fuera]
            X, Y = (np.asarray(z) for z in a_3857.transform(*(T_ana * pa.T)))
            A, inl, dres = ajuste_separable(pb, X, Y)
            rms_caja, max_caja, bloques = error_caja(pb[inl], dres[inl], (h_b, w_b))
            rms_punto = float(np.sqrt(np.mean(np.sum(dres[inl] ** 2, 1))))
            zoom = math.log2(M_ZOOM0 / A.a)
            print(f"{nombre}/{c}: {inl.sum()}/{len(pb)} inliers; caja rms {rms_caja:.3f} máx {max_caja:.3f} px "
                  f"({bloques} bloques); por punto rms {rms_punto:.3f} px; sx {A.a:.4f} sy {-A.e:.4f} "
                  f"(sy/sx − 1 = {-A.e / A.a - 1:+.5f}); zoom {zoom:.5f}")
            datos[c], por_capa[c] = (pb[inl], X[inl], Y[inl]), A
            if rms_caja > 0.5 or max_caja > 1:
                motivo = (f"el registro de {c} contra la analítica deja {coma(rms_caja, 2)} px rms y "
                          f"{coma(max_caja, 2)} px máx")
            elif abs(zoom - round(zoom)) > 0.01:
                motivo = f"el ancho del píxel de {c} no es un zoom entero de Web Mercator (zoom {coma(zoom, 3)})"
        e = esquinas(w_b, h_b)
        dif_capas = np.hypot(*(np.column_stack(~por_capa["swir"] * (por_capa["true_color"] * e.T)) - e).T).max()
        print(f"{nombre}: True Color y SWIR difieren ≤ {dif_capas:.3f} px en las esquinas; barra {n_barra} filas")
        if dif_capas > 0.5:
            motivo = f"las mallas de True Color y SWIR difieren {coma(dif_capas, 2)} px: no comparten caja"
        caso = {
            "escena_equivalente": ESCENA,
            "fuente": f"Copernicus Browser, Sentinel-2 L2A del {FECHA}: descarga básica en {d[-3:].upper()} "
                      f"(la vista del mapa web, {w_b} × {h_b} px, con rótulos)",
            "formato": "PNG" if d.endswith(".png") else "JPEG",
            "ganancia": 2.5,
            **TEXTOS,
        }
        if d.endswith(".jpg"):
            q, muestreo = calidad_jpeg(origen["swir", d])
            assert (q, muestreo) == calidad_jpeg(origen["true_color", d]) == (92, "4:2:0"), (q, muestreo)
        if motivo:
            caso.update(sin_caja=motivo, barra_superior_filas=n_barra)
        else:
            pb, X, Y = (np.concatenate(z) for z in zip(*datos.values(), strict=True))
            A, inl, dres = ajuste_separable(pb, X, Y)  # una sola malla con los rasgos de las dos capas
            rms_caja, max_caja, _ = error_caja(pb[inl], dres[inl], (h_b, w_b))
            norma_punto = np.hypot(*dres[inl].T)
            rms_punto, max_punto = float(np.sqrt(np.mean(norma_punto**2))), float(norma_punto.max())
            crs_m, M, err_escala, lado = malla_metrica("EPSG:3857", A, w_b, h_b)
            # Un Mercator esférico isótropo no baja de ~0,54 % aquí: el elipsoide lo hace 0,39 % anisótropo y
            # cos(lat) varía ±0,35 % en los 52 km N-S de la imagen (ver LEEME.md).
            assert err_escala < 0.0065, err_escala
            zoom = math.log2(M_ZOOM0 / A.a)
            # Los límites de la analítica (los del visor del mapa) deben caer en las esquinas de la básica
            lim_3857 = a_3857.transform(*(T_ana * esquinas(w_a, h_a).T))
            dif_limites = np.hypot(*(np.column_stack(~A * lim_3857) - esquinas(w_b, h_b)).T).max()
            assert dif_limites < 0.5, dif_limites
            px_zoom = M_ZOOM0 / 2 ** round(zoom)
            alto_visor = np.ptp(lim_3857[1]) / px_zoom
            # El píxel no es cuadrado porque la básica pinta en h_b filas un visor de `alto_visor` filas del zoom
            assert abs(A.a / px_zoom - 1) < 1e-4 and abs(-A.e / px_zoom * h_b / alto_visor - 1) < 1e-4, (A, alto_visor)
            print(f"{nombre}: los límites de la analítica caen a ≤ {dif_limites:.3f} px de las esquinas; miden "
                  f"{np.ptp(lim_3857[0]) / px_zoom:.3f} × {alto_visor:.3f} px del zoom {round(zoom)}")
            print(f"{nombre}: común {inl.sum()} inliers, caja rms {rms_caja:.3f} máx {max_caja:.3f} px; "
                  f"zoom {zoom:.5f}; sy/sx − 1 = {-A.e / A.a - 1:+.5f}\n  {crs_m}\n  escala ≤ "
                  f"{100 * err_escala:.2f} % frente a la geodésica; píxel {lado:.2f} m")
            caso.update(
                resolucion_m=round(lado, 1),
                crs=crs_m,
                transform=coeficientes(M),
                crs_nativo="EPSG:3857",
                transform_nativo=coeficientes(A),
                caja_crs84=caja_crs84("EPSG:3857", A, w_b, h_b),
                caja_origen=(
                    "estimada por registro con la analítica: SIFT entre cada imagen y la analítica de su capa, "
                    "modelo X3857 = c + a·u, Y3857 = f + e·v (sin giro) ajustado con RANSAC (umbral 1,5 px) y "
                    f"mínimos cuadrados, y una sola malla con las dos capas; zoom {coma(zoom, 4)} del mapa web. "
                    f"Sus esquinas coinciden a ≤ {coma(dif_limites, 3)} px con los límites de la analítica"),
                caja_error_px={"rms_bloques": round(rms_caja, 3), "max_bloques": round(max_caja, 3),
                               "rms_por_punto": round(rms_punto, 3), "max_por_punto": round(max_punto, 3)},
                barra_superior_filas=n_barra,
            )
        if d.endswith(".jpg"):
            caso["calidad_jpeg"] = q
        casos[nombre] = caso
        salida_basica[nombre] = img["swir"], n_barra

    # --- Comprobación independiente: el área quemada de EMS cae donde la SWIR ve quemado ---
    ems = {"analitica-png": (leer_rgb(origen["swir", "analitica.png"]), 0), **salida_basica}
    for nombre, caso in casos.items():
        if "transform" not in caso:
            print(f"{nombre}: sin caja: {caso['sin_caja']}")
            continue
        pico, sub, corr, contraste = comprobar_ems(caso, *ems[nombre])
        print(f"{nombre}: EMS frente a la SWIR: pico en {pico} px (subpíxel {sub[0]:+.2f}, {sub[1]:+.2f}; "
              f"r = {corr:.3f}); con la malla a ≥ 3 px del pico, r baja ≥ {contraste:.3f}")

    # --- Escritura: solo si todo lo anterior ha pasado ---
    for nombre, caso in casos.items():
        carpeta = DESTINO / nombre
        carpeta.mkdir(parents=True, exist_ok=True)
        d = {"analitica-png": "analitica.png", "basica-png": "basica.png", "basica-jpg": "basica.jpg"}[nombre]
        for c in CAPAS:
            shutil.copyfile(origen[c, d], carpeta / f"{c}.{d[-3:]}")
        (carpeta / "caso.json").write_text(json.dumps(caso, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for c in CAPAS:
        shutil.copyfile(ORIGEN / f"{FECHA}_{c}_evalscript.js", DESTINO / f"{c}_evalscript.js")
    print(f"escrito {DESTINO.relative_to(RAIZ)} en {time.perf_counter() - t0:.1f} s")


if __name__ == "__main__":
    principal()
