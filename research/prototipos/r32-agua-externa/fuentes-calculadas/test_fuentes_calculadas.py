"""Pruebas de fuentes_calculadas.py sin conexión. Desde backend/:
    uv run pytest -q ../research/prototipos/r32-agua-externa/fuentes-calculadas/test_fuentes_calculadas.py
"""
import sys
from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import Affine
from shapely.geometry import box

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fuentes_calculadas as fc  # noqa: E402

CAJA = (-4.60, 40.40, -4.55, 40.44)


def test_la_rejilla_del_sitio_cubre_la_caja_con_margen():
    crs, T, (h, w) = fc.rejilla_sitio(CAJA, 10.0)
    assert crs == "EPSG:32630"
    o, s, e, n = fc.transform_bounds(crs, "EPSG:4326", T.c, T.f + T.e * h, T.c + T.a * w, T.f)
    assert o < CAJA[0] and s < CAJA[1] and e > CAJA[2] and n > CAJA[3]


def test_mascara_lee_un_sitio_y_conserva_un_pixel_al_bajar_de_resolucion(tmp_path, monkeypatch):
    monkeypatch.setattr(fc, "FUENTES", tmp_path)
    crs, T, forma = fc.rejilla_sitio(CAJA, 10.0)
    datos = np.zeros(forma, np.uint8)
    datos[101, 203] = 1  # un solo píxel de 10 m
    fc._guardar(tmp_path / "x" / "mdt_vaso.tif", datos, crs, T)
    # la misma rejilla: exacto
    assert np.array_equal(fc.mascara("x/mdt_vaso", crs, T, forma), datos.astype(bool))
    # a 20 m sigue saliendo (máximo por bloques), en el píxel que lo contiene
    T20 = Affine(20.0, 0, T.c, 0, -20.0, T.f)
    m = fc.mascara("mdt_vaso", crs, T20, (forma[0] // 2, forma[1] // 2))
    assert m.sum() >= 1 and m[50:52, 101:103].any()
    # una rejilla lejos no lo toca
    assert not fc.mascara("mdt_vaso", crs, Affine(10, 0, T.c + 1e6, 0, -10, T.f), (50, 50)).any()


def test_s2_agua_max_exige_dos_fechas(tmp_path, monkeypatch):
    monkeypatch.setattr(fc, "FUENTES", tmp_path)
    crs, T, forma = fc.rejilla_sitio(CAJA, 20.0)
    cuenta = np.zeros(forma, np.uint8)
    cuenta[10, 10], cuenta[20, 20] = 1, 2
    fc._guardar(tmp_path / "x" / "s2_agua_max.tif", [cuenta, cuenta], crs, T)
    m = fc.mascara("x/s2_agua_max", crs, T, forma)
    assert not m[10, 10] and m[20, 20] and m.sum() == 1


def test_el_vaso_del_mdt_sigue_la_cota_no_salta_a_otro_valle_y_descarta_cotas_imposibles(monkeypatch):
    crs, T, forma = fc.rejilla_sitio(CAJA, 10.0)
    h, w = forma
    f, c = np.mgrid[0:h, 0:w]
    radio = np.hypot(f - h / 2, c - w / 2)
    dem = (600 + 0.5 * radio).astype(np.float32)  # un cuenco: 600 m en el centro, medio metro por píxel
    dem[:, :40] = 500  # un valle bajo, lejos del embalse
    x, y = T * (w / 2, h / 2)
    lon, lat = fc.Transformer.from_crs(crs, "EPSG:4326", always_xy=True).transform(x, y)
    poli = box(lon - 0.004, lat - 0.003, lon + 0.004, lat + 0.003)  # unos 34 px de semilado: borde a ~617 m

    def vaso_con(cota):
        monkeypatch.setattr(fc, "embalses_miteco", lambda caja: [(poli, {"NOMBRE": "PRUEBA", "NMN_COTA": cota,
                                                                         "TIPO_EMBAL": "Embalse de presa"})])
        return fc.vaso_mdt(CAJA, crs, T, forma, dem=dem)

    vaso, cotas = vaso_con(620.0)  # la del inventario, cerca de la del borde: se usa
    assert cotas[0]["cota"] == 620.0
    assert vaso[radio < 39].all() and not vaso[radio > 41].any() and not vaso[:, :40].any()
    vaso, cotas = vaso_con(880629.5)  # imposible (PIÉLAGO): se usa la del borde
    assert abs(cotas[0]["cota"] - cotas[0]["cota_borde"]) < 1e-6 and 612 < cotas[0]["cota"] < 622
    assert not vaso[radio > 45].any()


def test_el_gml_del_ign_se_lee_en_lat_lon():
    xml = (b'<hy-p:StandingWater gml:id="a"><gn:text>Embalse X</gn:text><hy-p:localType>'
           b'<gmd:LocalisedCharacterString>Embalse</gmd:LocalisedCharacterString></hy-p:localType>'
           b'<gml:Polygon gml:id="p"><gml:exterior><gml:LinearRing><gml:posList>'
           b'40.0 -4.0 40.0 -3.9 40.1 -3.9 40.1 -4.0 40.0 -4.0</gml:posList></gml:LinearRing></gml:exterior>'
           b'</gml:Polygon></hy-p:StandingWater>')
    (tipo, nombre, g), = fc._gml_poligonos(xml)
    assert tipo == "Embalse" and nombre == "Embalse X"
    assert g.bounds == (-4.0, 40.0, -3.9, 40.1)


def test_guardar_escribe_varias_bandas(tmp_path):
    crs, T, forma = fc.rejilla_sitio(CAJA, 20.0)
    r = fc._guardar(tmp_path / "a.tif", [np.ones(forma), np.zeros(forma)], crs, T, fecha="2026-07-16")
    with rasterio.open(r) as s:
        assert s.count == 2 and s.read(1).all() and not s.read(2).any() and s.tags()["fecha"] == '"2026-07-16"'
