# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "opencv-python-headless>=4.10", "rasterio>=1.4", "pillow>=10", "kornia>=0.8", "torch"]
# [tool.uv.sources]
# torch = { index = "pytorch-cpu" }
# [[tool.uv.index]]
# name = "pytorch-cpu"
# url = "https://download.pytorch.org/whl/cpu"
# explicit = true
# ///
"""Experimento de R07: georreferencia imágenes sin coordenadas contra escenas de otra fecha.

Uso (desde la raíz del repo):
    uv run research/prototipos/r7-registro/experimento.py [--datos data/external] [--rapido]

Consultas (todas de una fecha distinta a la de la referencia):
    - casos reales de data/external/casos: recorte-reescalado, jpg y cb-por-defecto-jpg
      del 16, 24 y 26 jul (la verdad sale de caso.json);
    - sintéticos, generados aquí desde bandas.tif del 24 y del 26 jul:
        cb-basica-3857     EPSG:3857 a ~27 m, render por defecto de Copernicus Browser,
                           barras de texto, escala y logo encima, JPEG dos veces
        cb-analitica-4326  EPSG:4326 a 0,00018° (15 × 20 m: píxel no cuadrado), render de CB, JPEG
        utm-10m-zoom       16 × 10 km a 10 m/px (escala 2× y un 4 % del área de la referencia)
        escena-60m         la escena entera a 60 m/px (escala 1/3)
    - negativas: Tres Cantos contra la Sierra Oeste (tienen que rechazarse).
Referencias: 16 jul (antes del fuego) y 8 ago (después), renders lineales de la escena.
Métodos: ORB, SIFT (referencia reducida a 1600 px o completa), DISK+LightGlue y LoFTR, y el
afinado (registrar_fino) de cada uno sobre el SIFT con referencia completa. Los dos aprendidos
tardan 4–11 s por par en CPU, así que solo se prueban en SWIR y contra una referencia.

Mide el error en metros sobre una rejilla de la consulta, el error de área, la tasa de éxito,
los falsos positivos y el tiempo en CPU. Detalle en resultados.json y resumen por la salida.
"""

import argparse
import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import rasterio
from PIL import Image
from rasterio.transform import from_origin
from rasterio.warp import Resampling, reproject, transform, transform_bounds

import registro as R

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
from generar_casos import TRUE_COLOR, SWIR, a_8bit, cb_optimizado, highlight_compress, leer_reflectancia, lineal  # noqa: E402

UTM = "EPSG:32630"
EXITO_M = 60  # error medio máximo para contar un registro como bueno (3 píxeles de 20 m)
REFERENCIAS = ["sierra-oeste-2026/2026-07-16_S2A", "sierra-oeste-2026/2026-08-08_S2B"]
CANALES = {"tc": ("true_color", "luz"), "swir": ("swir", "luz")}


def leer_rgb(ruta):
    return np.asarray(Image.open(ruta).convert("RGB"))


def jpeg(rgb, calidad):
    return cv2.imdecode(cv2.imencode(".jpg", rgb[..., ::-1], [cv2.IMWRITE_JPEG_QUALITY, calidad])[1], 1)[..., ::-1]


def a_utm(t, crs):
    """Función píxel continuo (u, v) de una rejilla (transform, crs) → (E, N) en UTM 30N."""
    def f(p):
        x, y = np.asarray(t * (p[:, 0], p[:, 1]))
        return np.c_[transform(crs, UTM, x, y)] if crs != UTM else np.c_[x, y]
    return f


# --- Consultas ---

def casos_reales(datos, fecha, escena_transform):
    carpeta = datos / "casos" / fecha
    for caso in ("recorte-reescalado", "jpg", "cb-por-defecto-jpg"):
        c = carpeta / caso
        meta = json.loads((c / "caso.json").read_text())
        img = {k: leer_rgb(next(c.glob(f"{k}.*"))) for k in ("true_color", "swir")}
        alto, ancho = img["true_color"].shape[:2]
        if "recorte_px_origen" in meta:
            (dx, dy), (w, h) = meta["recorte_px_origen"], meta["recorte_px_tamano"]
            t = escena_transform * rasterio.Affine(w / ancho, 0, dx, 0, h / alto, dy)
        else:
            t = escena_transform
        yield {"consulta": f"{fecha}/{caso}", "fecha": meta["escena"].split("/")[-1], **img, "verdad": a_utm(t, UTM)}


def renderizar(refl, cb):
    if cb:
        return a_8bit(cb_optimizado(refl, TRUE_COLOR)), a_8bit(highlight_compress(refl, SWIR))
    return a_8bit(lineal(refl, TRUE_COLOR)), a_8bit(lineal(refl, SWIR))


def deformar(rgb, src_t, dst_crs, dst_t, tam, remuestreo=Resampling.bilinear):
    out = np.zeros((3, tam[1], tam[0]), np.uint8)
    for i in range(3):
        reproject(rgb[..., i], out[i], src_transform=src_t, src_crs=UTM, dst_transform=dst_t, dst_crs=dst_crs,
                  resampling=remuestreo)
    return out.transpose(1, 2, 0).copy()


def superponer(rgb, fecha):
    """Lo que dibuja la descarga básica de Copernicus Browser: barra de título (4 % del alto), escala y logo."""
    rgb = rgb.copy()
    alto, ancho = rgb.shape[:2]
    barra = round(0.04 * alto)
    rgb[:barra] = 255
    cv2.putText(rgb, f"{fecha}, Sentinel-2 L2A, True color", (10, barra - 12), cv2.FONT_HERSHEY_SIMPLEX, 1.0,
                (30, 30, 30), 2, cv2.LINE_AA)
    cv2.rectangle(rgb, (20, alto - 50), (220, alto - 40), (255, 255, 255), -1)
    cv2.putText(rgb, "5 km", (90, alto - 55), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2, cv2.LINE_AA)
    cv2.rectangle(rgb, (ancho - 260, alto - 70), (ancho - 20, alto - 20), (0, 51, 153), -1)
    cv2.putText(rgb, "Copernicus", (ancho - 245, alto - 35), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 255), 2,
                cv2.LINE_AA)
    return rgb


def casos_sinteticos(datos, escena):
    ruta = datos / "sentinel2" / escena / "bandas.tif"
    with rasterio.open(ruta) as src:
        src_t, (ancho0, alto0) = src.transform, (src.width, src.height)
    refl = leer_reflectancia(ruta)
    lin, cb = renderizar(refl, False), renderizar(refl, True)
    fecha = escena.split("/")[-1]

    def caso(nombre, crs, t, tam, renders, post=lambda x: x, remuestreo=Resampling.bilinear):
        tc, sw = (post(deformar(x, src_t, crs, t, tam, remuestreo)) for x in renders)
        return {"consulta": f"{fecha}/{nombre}", "fecha": fecha, "true_color": tc, "swir": sw, "verdad": a_utm(t, crs)}

    # Descarga básica: Web Mercator a ~35 m de 3857 (~27 m sobre el terreno), ventana de 1920 px de ancho
    izq, abajo, der, arriba = transform_bounds("EPSG:4326", "EPSG:3857", -4.80, 40.22, -4.20, 40.52)
    res = (der - izq) / 1920
    yield caso("cb-basica-3857", "EPSG:3857", from_origin(izq, arriba, res, res),
               (1920, round((arriba - abajo) / res)), cb, lambda x: jpeg(jpeg(superponer(x, fecha[:10]), 92), 90))
    # Analítica sintética a 20 m de Mercator en grados; la MEDIUM real de R12 tiene otra resolución.
    res = 20 / 111319.49
    yield caso("cb-analitica-4326", "EPSG:4326", from_origin(-4.74, 40.50, res, res),
               (round(0.43 / res), round(0.22 / res)), cb, lambda x: jpeg(x, 90))
    # Zoom a 10 m alrededor del foco este (pantano de San Juan)
    e, n = transform("EPSG:4326", UTM, [-4.33], [40.40])
    yield caso("utm-10m-zoom", UTM, from_origin(e[0] - 8000, n[0] + 5000, 10, 10), (1600, 1000), lin)
    # La escena entera a 60 m
    yield caso("escena-60m", UTM, src_t * rasterio.Affine.scale(3), (ancho0 // 3, alto0 // 3), lin,
               remuestreo=Resampling.average)


# --- Medida ---

def rejilla(ancho, alto, n=15):
    u, v = np.meshgrid(np.linspace(0.02, 0.98, n) * ancho, np.linspace(0.02, 0.98, n) * alto)
    return np.c_[u.ravel(), v.ravel()]


def area(poligono):
    x, y = poligono[:, 0], poligono[:, 1]
    return 0.5 * abs(np.dot(x, np.roll(y, 1)) - np.dot(y, np.roll(x, 1)))


def errores(prediccion, consulta):
    """Error medio y máximo (m) sobre una rejilla de la consulta y error del área de su huella (%)."""
    alto, ancho = consulta["true_color"].shape[:2]
    p = rejilla(ancho, alto)
    d = np.linalg.norm(prediccion(p) - consulta["verdad"](p), axis=1)
    esquinas = np.array([[0, 0], [ancho, 0], [ancho, alto], [0, alto]], float)
    error_area = area(prediccion(esquinas)) / area(consulta["verdad"](esquinas)) - 1
    return round(float(d.mean()), 1), round(float(d.max()), 1), round(100 * float(error_area), 2)


def medir(reg, consulta, ref_t):
    fila = {"aceptado": bool(reg.aceptado), "inliers": reg.inliers, "emparejados": reg.emparejados,
            "segundos": round(reg.segundos, 3), "residuo_px": round(float(reg.residuo_px), 3)}
    if reg.H is None:
        return {**fila, "error_medio_m": None, "error_max_m": None, "error_area_pct": None}
    G = np.array(ref_t).reshape(3, 3) @ reg.H
    fila["error_medio_m"], fila["error_max_m"], fila["error_area_pct"] = errores(lambda p: R.aplicar(G, p), consulta)
    if reg.aceptado:
        # Georreferencia final con el CRS que mejor explica los inliers (UTM, 3857 o 4326)
        crs, A, residuo = R.georreferenciar(reg, ref_t, UTM)
        prediccion = lambda p: np.c_[transform(crs, UTM, *(A * p.T))] if crs != UTM else np.c_[A * p.T]
        fila["crs"], fila["crs_residuo_m"] = crs, round(residuo, 1)
        fila["crs_error_medio_m"], fila["crs_error_max_m"], fila["crs_error_area_pct"] = errores(prediccion, consulta)
    return fila


# nombre: (método, lado de la referencia; None = LADO_TRABAJO). La referencia completa mide 3864 px.
CONFIGS = {"orb": ("orb", None), "sift": ("sift", None), "sift-ref-completa": ("sift", 10_000),
           "disk+lightglue": ("disk+lightglue", None), "loftr": ("loftr", None)}
GRUESO = "sift-ref-completa"  # registro grueso del que parte el afinado
APRENDIDOS = ("disk+lightglue", "loftr")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--datos", type=Path, default=Path("data/external"))
    p.add_argument("--rapido", action="store_true", help="solo SIFT y ORB, sin LightGlue ni LoFTR")
    p.add_argument("--salida", type=Path, default=Path(__file__).parent / "resultados.json")
    args = p.parse_args()

    configs = {k: v for k, v in CONFIGS.items() if not args.rapido or v[0] in ("orb", "sift")}
    metodos = {m: R.METODOS[m]() for m, _ in configs.values()}
    finos = [m for m in metodos if m != "orb"]

    t0 = time.perf_counter()
    refs = {}
    for escena in REFERENCIAS:
        carpeta = args.datos / "sentinel2" / escena
        with rasterio.open(carpeta / "bandas.tif") as src:
            refs[escena] = {"t": src.transform, "rgb": {k: leer_rgb(carpeta / f"{k}.png") for k in ("true_color", "swir")}}
    escena_t = refs[REFERENCIAS[0]]["t"]
    consultas = [c for f in ("sierra-oeste-2026-07-16", "sierra-oeste-2026-07-24", "sierra-oeste-2026-07-26")
                 for c in casos_reales(args.datos, f, escena_t)]
    consultas += [c for e in ("sierra-oeste-2026/2026-07-24_S2C", "sierra-oeste-2026/2026-07-26_S2A")
                  for c in casos_sinteticos(args.datos, e)]
    with rasterio.open(args.datos / "sentinel2/tres-cantos-2025/2025-08-13_S2B/bandas.tif") as src:
        negativas = [{**c, "negativa": True} for c in casos_reales(args.datos, "tres-cantos-2025-08-13", src.transform)]
    print(f"{len(consultas)} consultas y {len(negativas)} negativas preparadas en {time.perf_counter() - t0:.0f} s",
          file=sys.stderr)

    filas = []
    cache = {}  # rasgos de la referencia: se calculan una vez por escena, canal y configuración

    def rasgos(nombre, escena, canal):
        clave = (nombre, escena, canal)
        if clave not in cache:
            img, ch = CANALES[canal]
            r = R.gris(refs[escena]["rgb"][img], ch)
            m, lado_ref = configs[nombre]
            t = time.perf_counter()
            cache[clave] = (r, metodos[m].extraer(R.reducir(r, lado_ref or R.LADO_TRABAJO)[0], referencia=True),
                            time.perf_counter() - t)
        return cache[clave]

    for c in consultas + negativas:
        validas = [e for e in REFERENCIAS if not e.endswith(c["fecha"])]  # siempre contra otra fecha
        for escena in validas:
            for canal, (img, ch) in CANALES.items():
                q = R.gris(c[img], ch)
                base = {"consulta": c["consulta"], "negativa": c.get("negativa", False),
                        "referencia": escena.split("/")[-1], "canal": canal}
                # DISK+LightGlue y LoFTR tardan 4–11 s por par en CPU: solo en SWIR y contra una referencia
                todos = canal == "swir" and escena == validas[0]
                n0 = len(filas)
                for nombre, (m, lado_ref) in configs.items():
                    if m in APRENDIDOS and not todos:
                        continue
                    r, rr, _ = rasgos(nombre, escena, canal)
                    reg = R.registrar(metodos[m], q, r, rr, lado_ref=lado_ref)
                    filas.append({**base, "metodo": nombre, **medir(reg, c, refs[escena]["t"])})
                    # Coarse-to-fine: el registro grueso da la huella; se afina con cada método en la rejilla de la consulta
                    if nombre == GRUESO and reg.aceptado:
                        for fino in finos:
                            if fino in APRENDIDOS and not todos:
                                continue
                            reg_fino = R.registrar_fino(metodos[fino], q, r, reg)
                            filas.append({**base, "metodo": f"{GRUESO}→{fino}", **medir(reg_fino, c, refs[escena]["t"])})
                print(f"{c['consulta']:45s} {base['referencia']:15s} {canal:4s} " +
                      " ".join(f"{f['metodo']}={f['error_medio_m']}m/{f['segundos']:.1f}s" for f in filas[n0:]),
                      file=sys.stderr, flush=True)

    tiempos_ref = {f"{m}/{e.split('/')[-1]}/{c}": round(t, 2) for (m, e, c), (_, _, t) in cache.items()}
    args.salida.write_text(json.dumps({"filas": filas, "segundos_rasgos_referencia": tiempos_ref}, indent=1,
                                      ensure_ascii=False))
    resumir(filas)


def resumir(filas):
    print("| Método | Canal | Éxito | Rechazadas | Falsos positivos | Error medio, afín en píxeles (mediana / p90) | "
          "Error medio con CRS (mediana / p90 / máx.) | Error de área con CRS (p90 abs.) | Tiempo (mediana / máx.) "
          "| Negativas aceptadas |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    claves = sorted({(f["metodo"], f["canal"]) for f in filas}, key=lambda k: (k[0].count("→"), k[0], k[1]))
    for m, canal in claves:
        fs = [f for f in filas if f["metodo"] == m and f["canal"] == canal and not f["negativa"]]
        neg = [f for f in filas if f["metodo"] == m and f["canal"] == canal and f["negativa"]]
        ok = [f for f in fs if f["aceptado"] and f["crs_error_medio_m"] <= EXITO_M]
        fp = [f for f in fs if f["aceptado"] and f["crs_error_medio_m"] > EXITO_M]
        rech = [f for f in fs if not f["aceptado"]]
        e_px = np.array([f["error_medio_m"] for f in ok] or [np.nan])
        e_crs = np.array([f["crs_error_medio_m"] for f in ok] or [np.nan])
        e_area = np.array([abs(f["crs_error_area_pct"]) for f in ok] or [np.nan])
        t = [f["segundos"] for f in fs]
        print(f"| {m} | {canal} | {len(ok)}/{len(fs)} | {len(rech)} | {len(fp)} | "
              f"{np.median(e_px):.1f} / {np.percentile(e_px, 90):.1f} m | "
              f"{np.median(e_crs):.1f} / {np.percentile(e_crs, 90):.1f} / {e_crs.max():.1f} m | "
              f"{np.percentile(e_area, 90):.2f} % | {np.median(t):.2f} / {max(t):.2f} s | "
              f"{sum(f['aceptado'] for f in neg)}/{len(neg)} |")


if __name__ == "__main__":
    main()
