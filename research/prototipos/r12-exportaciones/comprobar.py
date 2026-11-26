# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "rasterio>=1.4", "pillow>=10", "scipy"]
# ///
"""Comprueba las exportaciones de Copernicus Browser del 24 jul 2026 (R12).

Uso (desde la raíz del repo):
    uv run research/prototipos/r12-exportaciones/comprobar.py \
        data/external/cb-exportaciones data/external/sentinel2/sierra-oeste-2026

Falla con un assert si las exportaciones no son las esperadas: la malla, la fecha, los
renders de R01, el paso a 8 bits o el offset. Además mide el JPEG de la descarga básica,
la detección del render de R01 sobre los pares reales y la barra superior.
"""

import sys
import warnings
from pathlib import Path

import numpy as np
import rasterio
from PIL import Image, JpegImagePlugin
from rasterio.transform import array_bounds
from rasterio.warp import Resampling, reproject, transform_bounds
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "r1-render"))
import render  # noqa: E402
from experimento import NBR_QUEMADO, nbr, regla_fuego  # noqa: E402

warnings.filterwarnings("ignore", category=rasterio.errors.NotGeoreferencedWarning)

BBOX = (-4.95, 40.15, -4.05, 40.60)  # zona sierra-oeste de scripts/descargar_escenas.py
ESCENA = "2026-07-24_S2C"
# Tabla de luminancia del estándar JPEG (anexo K), la que IJG escala según la calidad
IJG = np.array([16, 11, 10, 16, 24, 40, 51, 61, 12, 12, 14, 19, 26, 58, 60, 55, 14, 13, 16, 24, 40, 57, 69, 56,
                14, 17, 22, 29, 51, 87, 80, 62, 18, 22, 37, 56, 68, 109, 103, 77, 24, 35, 55, 64, 81, 104, 113, 92,
                49, 64, 78, 87, 103, 121, 120, 101, 72, 92, 95, 98, 112, 100, 103, 99])


def leer_tif(carpeta, nombre):
    with rasterio.open(carpeta / f"2026-07-24_{nombre}") as src:
        return src.read().astype("float64"), src.profile


def leer_rgb(carpeta, nombre):
    return np.asarray(Image.open(carpeta / f"2026-07-24_{nombre}").convert("RGB"))


def iou(a, b):
    a, b = np.asarray(a, dtype=bool), np.asarray(b, dtype=bool)
    union = (a | b).sum()
    return (a & b).sum() / union if union else float("nan")


def fuego_y_nbr(swir8):
    refl = render.inv_hcv(swir8)[0]
    return regla_fuego(refl[..., 0], refl[..., 1]), nbr(refl[..., 1], refl[..., 0])


def a_malla(ruta, perfil):
    """B12 (reflectancia) y SCL de bandas.tif en la malla de la exportación, por vecino más próximo."""
    salida = {}
    with rasterio.open(ruta) as src:
        for banda in ("B12", "SCL"):
            dst = np.zeros((perfil["height"], perfil["width"]), "uint16")
            reproject(src.read(src.descriptions.index(banda) + 1), dst, src_transform=src.transform,
                      src_crs=src.crs, src_nodata=0, dst_transform=perfil["transform"], dst_crs=perfil["crs"],
                      dst_nodata=0, resampling=Resampling.nearest)
            salida[banda] = dst
    # bandas.tif guarda la reflectancia ya sin el offset de −0,1, multiplicada por 10000
    return salida["B12"] / 10000, salida["SCL"]


def main():
    carpeta, escenas = Path(sys.argv[1]), Path(sys.argv[2])
    b12, perfil = leer_tif(carpeta, "b12_analitica_f32.tif")
    b12 = b12[0]
    sw, perfil_sw = leer_tif(carpeta, "swir_analitica_f32.tif")
    tc, perfil_tc = leer_tif(carpeta, "true_color_analitica_f32.tif")
    sw, tc = sw.transpose(1, 2, 0), tc.transpose(1, 2, 0)
    sw8, tc8 = leer_rgb(carpeta, "swir_analitica.png"), leer_rgb(carpeta, "true_color_analitica.png")

    print("## Malla de la descarga analítica")
    for p in (perfil_sw, perfil_tc):
        assert p["dtype"] == "float32" and p["crs"] == perfil["crs"] and p["transform"] == perfil["transform"]
    assert perfil["dtype"] == "float32" and sw8.shape[:2] == tc8.shape[:2] == b12.shape
    oeste, sur, este, norte = transform_bounds(perfil["crs"], "EPSG:4326", *array_bounds(*b12.shape, perfil["transform"]))
    assert oeste <= BBOX[0] and sur <= BBOX[1] and este >= BBOX[2] and norte >= BBOX[3], "no cubre la zona"
    m_px = (perfil["transform"].a * 111320 * np.cos(np.radians((sur + norte) / 2)), -perfil["transform"].e * 110574)
    print(f"{perfil['crs']}, {b12.shape[1]} x {b12.shape[0]} px, ({oeste:.3f}, {sur:.3f}, {este:.3f}, {norte:.3f}), "
          f"~{m_px[0]:.0f} x {m_px[1]:.0f} m/px")

    print("\n## Renders de R01 frente a los f32 (misma malla)")
    err_hcv = np.abs(sw[..., 0] - render.hcv(b12)).max()
    print(f"SWIR rojo vs render.hcv(B12 en bruto): error máx {err_hcv:.1e}")
    # B04 está en los dos: canal azul del SWIR (lineal bajo la rodilla) y, a través de la inversa, del True Color
    ok = (sw[..., 2] < render.HCV_RODILLA) & (tc > 0).all(-1) & (tc < 1).all(-1)
    err_tc = np.abs(render.inv_cb_optimizado(tc * 255)[0][..., 0] - sw[..., 2] * 0.4)[ok]
    print(f"B04 de render.inv_cb_optimizado(True Color) vs B04 del SWIR: p99 {np.percentile(err_tc, 99):.1e}")
    assert err_hcv < 1e-6 and np.percentile(err_tc, 99) < 1e-6
    for nombre, f, v8 in (("SWIR", sw, sw8), ("True Color", tc, tc8)):
        exacto = (np.round(f * 255) == v8).mean()
        print(f"PNG {nombre} = round(f32 · 255): {100 * exacto:.3f} % exacto, dif. máx {np.abs(np.round(f * 255) - v8).max():.0f}")
        assert exacto > 0.999
    print(f"B12 en 255 en el PNG: {(sw8[..., 0] == 255).sum()} px; B12 en bruto ≥ 0,79: {(b12 >= 0.79).sum()} px")
    fuego8, nbr8 = fuego_y_nbr(sw8)
    fuego_f, nbr_f = fuego_y_nbr(sw * 255)
    d = np.abs(nbr8 - nbr_f)
    d = d[np.isfinite(d)]
    print(f"Solo la cuantización (PNG vs f32): fuego IoU {iou(fuego8, fuego_f):.2f}, NBR MAE {d.mean():.4f}, p99 {np.percentile(d, 99):.4f}")

    print("\n## Fecha y offset: B12 en bruto frente a bandas.tif de cada fecha")
    correlacion = {}
    for escena in sorted(escenas.iterdir()):
        nuestra, scl = a_malla(escena / "bandas.tif", perfil)
        v = nuestra > 0
        dif = np.median((b12 - nuestra)[v])
        correlacion[escena.name] = np.corrcoef(b12[v], nuestra[v])[0, 1]
        print(f"{escena.name}: r = {correlacion[escena.name]:.3f}, mediana(CB − nuestra) = {dif:+.4f}")
        if escena.name == ESCENA:
            offset = dif
            agua = ndimage.binary_erosion(scl == 6, iterations=2)
            print(f"   agua (SCL 6, erosionada 2 px, {agua.sum()} px): B12 CB {np.median(b12[agua]):.4f}, "
                  f"nuestra {np.median(nuestra[agua]):.4f}")
    assert max(correlacion, key=correlacion.get) == ESCENA
    assert abs(offset) < 0.01, "sin restar el offset saldría ~+0,1"
    print(f"Percentil 0,1 del B12 en bruto: {np.percentile(b12, 0.1):.4f}")

    print("\n## Descarga básica: JPG frente a PNG (misma vista)")
    for capa in ("true_color", "swir"):
        jpg = Image.open(carpeta / f"2026-07-24_{capa}_basica.jpg")
        escala = 100 * sum(jpg.quantization[0]) / IJG.sum()  # la suma no depende del orden de la tabla
        calidad = (200 - escala) / 2 if escala <= 100 else 5000 / escala
        submuestreo = {0: "4:4:4", 1: "4:2:2", 2: "4:2:0"}.get(JpegImagePlugin.get_sampling(jpg), "?")
        j, p = np.asarray(jpg.convert("RGB")), leer_rgb(carpeta, f"{capa}_basica.png")
        e = np.abs(j.astype(float) - p)
        print(f"{capa}: calidad ≈ {calidad:.0f}, {submuestreo}; error MAE {e.mean():.1f}, p99 {np.percentile(e, 99):.0f}")
        if capa == "swir":
            (fuego_j, nbr_j), (fuego_p, nbr_p) = fuego_y_nbr(j), fuego_y_nbr(p)
            d = np.abs(nbr_j - nbr_p)
            d = d[np.isfinite(d)]
            print(f"   NBR MAE {d.mean():.3f}, p99 {np.percentile(d, 99):.2f}; fuego IoU {iou(fuego_j, fuego_p):.2f} "
                  f"({fuego_j.sum()} vs {fuego_p.sum()} px); quemado IoU {iou(nbr_j < NBR_QUEMADO, nbr_p < NBR_QUEMADO):.2f}")
        filas = np.median(np.asarray(Image.fromarray(p).convert("L"))[:60].astype(float), axis=1)
        barra = int(np.argmax(np.diff(filas))) + 1
        print(f"   barra superior: {barra} de {p.shape[0]} filas ({100 * barra / p.shape[0]:.1f} %)")

    print("\n## render.detectar_render sobre los pares reales")
    for sufijo in ("analitica.png", "basica.png", "basica.jpg"):
        r_tc, r_sw, det = render.detectar_render(leer_rgb(carpeta, f"true_color_{sufijo}"), leer_rgb(carpeta, f"swir_{sufijo}"))
        print(f"{sufijo}: {r_tc} + {r_sw}; residuo cb_optimizado {det['residuos']['cb_optimizado']:.4f} (umbral 0,02), "
              f"pico_255 SWIR {det['picos_255']['swir']:.3f} (umbral 0,1)")
        assert (r_tc, r_sw) == ("cb_optimizado", "hcv")


if __name__ == "__main__":
    main()
