"""Pruebas de `mascara` con lo descargado de sierra-oeste-2026 (se saltan si no está en esta máquina).

Uso, desde backend/: uv run pytest ../research/prototipos/r32-agua-externa/fuentes-globales/test_fuentes_globales.py -q
"""
import sys
from pathlib import Path

import numpy as np
import pytest
from pyproj import Transformer
from rasterio.transform import Affine

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fuentes_globales as fg  # noqa: E402

SITIO = "sierra-oeste-2026"
pytestmark = pytest.mark.skipif(not (fg.DESTINO / SITIO / "globales.json").exists(), reason="sin las fuentes de Sierra Oeste")
AGUA, TIERRA = (-4.57, 40.425), (-4.60, 40.50)  # en el Burguillo, junto a la presa; monte al norte de El Barraco


def _rejilla():
    """20 m en UTM 30N alrededor del Burguillo."""
    x, y = Transformer.from_crs("EPSG:4326", "EPSG:32630", always_xy=True).transform(-4.60, 40.44)
    return "EPSG:32630", Affine(20, 0, round(x) - 8000, 0, -20, round(y) + 8000), (800, 800)


def _en(m, T, lonlat):
    x, y = Transformer.from_crs("EPSG:4326", "EPSG:32630", always_xy=True).transform(*lonlat)
    c, f = ~T * (x, y)
    return bool(m[int(f), int(c)])


@pytest.mark.parametrize("fuente", ["gsw_max_extent", "gsw_occurrence", "worldcover", "hrl_waw2018", "osm", "gdw", "geodar"])
def test_agua_en_el_embalse_y_no_en_el_monte(fuente):
    crs, T, forma = _rejilla()
    m = fg.mascara(fuente, crs, T, forma, sitio=SITIO)
    assert _en(m, T, AGUA) and not _en(m, T, TIERRA)


def test_el_margen_ensancha_sin_quitar():
    crs, T, forma = _rejilla()
    m0 = fg.mascara("gsw_max_extent", crs, T, forma, sitio=SITIO)
    m60 = fg.mascara("gsw_max_extent", crs, T, forma, sitio=SITIO, margen_m=60)
    assert (m60 | m0).sum() == m60.sum() and m60.sum() > m0.sum()


def test_vectores_y_raster_coinciden_y_geodar_se_reproyecta():
    """OSM y GSW dibujan el mismo embalse; GeoDAR (World Cylindrical Equal Area) cae donde GDW (lon/lat)."""
    crs, T, forma = _rejilla()
    gsw = fg.mascara("gsw_max_extent", crs, T, forma, sitio=SITIO)
    osm = fg.mascara("osm", crs, T, forma, sitio=SITIO)
    gdw, geodar = (fg.mascara(f, crs, T, forma, sitio=SITIO) for f in ("gdw", "geodar"))
    assert (gsw & osm).sum() / (gsw | osm).sum() > 0.5
    assert (gdw & geodar).sum() / max((gdw | geodar).sum(), 1) > 0.95


def test_sin_sitio_elige_la_carpeta_que_cubre():
    crs, T, forma = _rejilla()
    assert fg._sitio_para("gsw_max_extent", crs, T, forma)[1] > 0.999
    assert np.array_equal(fg.mascara("gsw_max_extent", crs, T, forma),
                          fg.mascara("gsw_max_extent", crs, T, forma, sitio=SITIO))


def test_ensanchar_por_trozos_es_la_distancia_exacta():
    from scipy import ndimage as ndi
    rng = np.random.default_rng(0)
    m = rng.random((300, 400)) > 0.999
    m[100:120, 50:90] = True
    T = Affine(10, 0, 0, 0, -20, 0)  # píxel no cuadrado: 10 m de ancho y 20 m de alto
    exacta = ndi.distance_transform_edt(~m, sampling=(20, 10)) <= 60
    assert np.array_equal(fg.ensanchar(m, 60, T), exacta)
