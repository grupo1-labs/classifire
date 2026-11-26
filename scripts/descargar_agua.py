# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "rasterio>=1.4"]
# ///
"""Descarga el agua de JRC Global Surface Water v1.4 de cada zona a data/external/agua/<zona>/occurrence.tif: el agua
permanente de la imagen situada, sin conexión.

La capa es `occurrence`: el porcentaje de los meses con agua de 1984 a 2021 de cada píxel de 30 m (0 nunca, 100 siempre,
255 sin dato). El backend toma por agua permanente lo que llega al 90 %.

Fuente: EC JRC/Google, Global Surface Water v1.4 (https://global-surface-water.appspot.com/download), en teselas COG de
10° en Google Cloud Storage, públicas y sin cuenta. Uso libre citando «Source: EC JRC/Google» y Pekel, J.-F., Cottam,
A., Gorelick, N. y Belward, A. S. (2016), High-resolution mapping of global surface water and its long-term changes,
Nature 540, 418-422. El script lo deja en las etiquetas del GeoTIFF.

Uso (desde la raíz del repo):
    uv run scripts/descargar_agua.py                                   # las zonas de data/external/sentinel2/
    uv run scripts/descargar_agua.py --bbox -4.937 40.13 -3.488 40.812 --zona otra  # otra caja: oeste sur este norte
    uv run --no-project --with pytest pytest -q scripts/test_descargar_agua.py  # sus pruebas

Por defecto, cada zona es una carpeta de data/external/sentinel2/ y su caja, la que cubre los `bbox_wgs84` de sus
escenas. A la caja se le suman 2 km por cada lado: la imagen situada puede salirse un poco de ella. Solo se lee la
ventana de la caja en las teselas remotas, no la tesela entera (unos MB por zona). Una zona cuyo occurrence.tif ya cubre
la caja no se vuelve a pedir. Necesita red una vez; después, nada.
"""

import argparse
import json
import math
import os
import sys
import time
from datetime import date
from pathlib import Path

DATOS = Path(__file__).resolve().parents[1] / "data" / "external"
ESCENAS = DATOS / "sentinel2"
SALIDA = DATOS / "agua"
ARCHIVO = "occurrence.tif"
# Las teselas de 10°: las pruebas cambian la base por la de un servidor falso.
BASE = "https://storage.googleapis.com/global-surface-water/downloads2021/occurrence"
FUENTE = "JRC Global Surface Water v1.4 (1984-2021), capa occurrence"
CITA = "Source: EC JRC/Google. Pekel et al. (2016), Nature 540, 418-422"
MARGEN_KM = 2
KM_POR_GRADO = 111.32  # de latitud, y de longitud en el ecuador


def caja_con_margen(caja, km=MARGEN_KM):
    """La caja (oeste, sur, este, norte) con `km` más por cada lado. En longitud, el grado se mide en el paralelo más
    alejado del ecuador, donde es más corto: así el margen nunca baja de `km`.

    >>> [round(v, 4) for v in caja_con_margen((-4.95, 40.15, -4.05, 40.6))]  # la Sierra Oeste
    [-4.9737, 40.132, -4.0263, 40.618]
    """
    oeste, sur, este, norte = caja
    dlat = km / KM_POR_GRADO
    dlon = km / (KM_POR_GRADO * math.cos(math.radians(max(abs(sur), abs(norte)))))
    return oeste - dlon, sur - dlat, este + dlon, norte + dlat


def teselas(caja):
    """Las teselas de 10° que toca la caja. Se nombran por su esquina noroeste: 10W_50N cubre de 10° O a 0° y de 40° N
    a 50° N.

    >>> teselas((-4.937, 40.13, -3.488, 40.812))  # Ávila-Madrid
    ['occurrence_10W_50Nv1_4_2021.tif']
    >>> teselas((-6.842, 37.399, -6.478, 37.578))  # Niebla
    ['occurrence_10W_40Nv1_4_2021.tif']
    >>> teselas((-0.5, 39.5, 0.5, 40.5))  # cruza el meridiano 0 y el paralelo 40
    ['occurrence_10W_40Nv1_4_2021.tif', 'occurrence_0E_40Nv1_4_2021.tif', 'occurrence_10W_50Nv1_4_2021.tif', 'occurrence_0E_50Nv1_4_2021.tif']
    """
    oeste, sur, este, norte = caja
    nombres = []
    for lat in range(math.floor(sur / 10) * 10 + 10, math.ceil(norte / 10) * 10 + 10, 10):
        if lat - 10 >= norte:
            continue
        for lon in range(math.floor(oeste / 10) * 10, math.ceil(este / 10) * 10, 10):
            ns = f"{abs(lat)}{'N' if lat >= 0 else 'S'}"
            eo = f"{abs(lon)}{'E' if lon >= 0 else 'W'}"
            nombres.append(f"occurrence_{eo}_{ns}v1_4_2021.tif")
    return nombres


def zonas_de_las_escenas():
    """Cada carpeta de data/external/sentinel2/ con la caja que cubre las de sus escenas."""
    cajas = {}
    for meta in ESCENAS.glob("*/*/metadatos.json"):
        caja = json.loads(meta.read_text())["bbox_wgs84"]
        cajas.setdefault(meta.parent.parent.name, []).append(caja)
    if not cajas:
        raise SystemExit(f"No hay escenas en {ESCENAS}: bájalas antes (docs/preparacion.md §4) o usa --bbox y --zona.")
    return {zona: tuple(f(v) for f, v in zip((min, min, max, max), zip(*lista))) for zona, lista in cajas.items()}


def cubre(ruta, caja):
    """Si el GeoTIFF de una zona ya bajada cubre la caja; uno que no se lee no cubre nada."""
    import rasterio
    from rasterio.warp import transform_bounds

    try:
        with rasterio.open(ruta) as fuente:
            oeste, sur, este, norte = transform_bounds(fuente.crs, "EPSG:4326", *fuente.bounds, densify_pts=21)
    except (OSError, rasterio.errors.RasterioError):
        return False
    return oeste <= caja[0] and sur <= caja[1] and este >= caja[2] and norte >= caja[3]


def recortar(caja, ruta):
    """El mosaico de las teselas que toca la caja, recortado a ella en su malla lon/lat (alineada a la de las
    teselas), con la fuente y la cita en sus etiquetas. Se escribe con otro nombre y se cambia de golpe: una descarga
    cortada no deja un GeoTIFF a medias."""
    import rasterio
    from rasterio.merge import merge

    urls = [f"{BASE}/{nombre}" for nombre in teselas(caja)]
    fuentes = [rasterio.open(url if url.startswith("/") else f"/vsicurl/{url}") for url in urls]
    try:
        datos, afin = merge(fuentes, bounds=caja, res=fuentes[0].res, nodata=255, target_aligned_pixels=True)
        perfil = fuentes[0].profile | {
            "driver": "GTiff", "height": datos.shape[1], "width": datos.shape[2], "transform": afin, "nodata": 255,
            "compress": "deflate", "tiled": True, "blockxsize": 512, "blockysize": 512,
        }
    finally:
        for fuente in fuentes:
            fuente.close()
    ruta.parent.mkdir(parents=True, exist_ok=True)
    borrador = ruta.with_name(f".{ruta.name}.{os.getpid()}.tmp")
    with rasterio.open(borrador, "w", **perfil) as destino:
        destino.write(datos)
        destino.update_tags(SOURCE=FUENTE, ATTRIBUTION=CITA, URL=" ".join(urls), DOWNLOADED=date.today().isoformat())
    os.replace(borrador, ruta)
    return datos.shape[1:]


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--bbox", type=float, nargs=4, metavar=("OESTE", "SUR", "ESTE", "NORTE"), help="otra caja, en grados")
    p.add_argument("--zona", help="el nombre de la zona de --bbox (su carpeta en data/external/agua/)")
    args = p.parse_args(argv)
    if (args.bbox is None) != (args.zona is None):
        p.error("--bbox y --zona van juntos: la caja y el nombre de su carpeta")
    zonas = {args.zona: tuple(args.bbox)} if args.bbox else zonas_de_las_escenas()
    for zona, caja in sorted(zonas.items()):
        caja = caja_con_margen(caja)
        ruta = SALIDA / zona / ARCHIVO
        if cubre(ruta, caja):
            print(f"{zona}: ya está ({ruta.relative_to(DATOS.parent.parent)})")
            continue
        inicio = time.perf_counter()
        try:
            alto, ancho = recortar(caja, ruta)
        except Exception as error:  # noqa: BLE001  la red o GDAL: se dice qué zona y se sigue con las demás
            print(f"{zona}: no se ha podido bajar ({type(error).__name__}: {error})", file=sys.stderr)
            continue
        megas = ruta.stat().st_size / 1e6
        print(f"{zona}: {ancho} × {alto} px, {megas:.1f} MB en {time.perf_counter() - inicio:.0f} s")


if __name__ == "__main__":
    main()
