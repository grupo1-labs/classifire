"""Pruebas de rasterización y mallas R13–R09.

uv run --with pytest --with numpy --with rasterio --with shapely --with pyproj --with scipy pytest -q research/prototipos/r9-metricas
"""

import math
from types import SimpleNamespace

import numpy as np
import pytest
import rasterio
import shapely
from rasterio.transform import Affine

from reference import DATA, DOCUMENT, ROOT


@pytest.fixture
def synthetic(ref, monkeypatch):
    def make(transform=Affine(20, 0, 0, 0, -20, 60), shape=(3, 3), crs="EPSG:32630", **layers):
        whole = shapely.Polygon([transform * p for p in [(0, 0), (shape[1], 0), (shape[1], shape[0]), (0, shape[0])]])
        items = {"areaOfInterestA": ([whole], [{}]), "imageFootprintA": ([whole], [{"obj_type": "Image Footprint"}]),
                 "observedEventA": ([whole], [{}])}
        items.update({key: (gs, [{} for _ in gs]) for key, gs in layers.items()})
        monkeypatch.setattr(ref, "case_grid", lambda *a, **kw: (transform, rasterio.crs.CRS.from_string(crs), shape))
        monkeypatch.setattr(ref, "ems_layer", lambda p, layer: items.get(layer, ([], [])))
        # Solo la fixture sintética omite la reproyección; los datos locales se comprueban aparte.
        monkeypatch.setattr(ref, "Transformer", SimpleNamespace(from_crs=lambda *a, **kw: SimpleNamespace(transform=lambda x, y: (x, y))))
        return lambda valid=None: ref.ems_ground_truth(None, ["sintetico"], np.ones(shape, bool) if valid is None else valid)
    return make


@pytest.mark.parametrize("dtype,value", [(np.uint8, 1), (np.uint8, 255), (float, 1)])
def test_validez_numerica_no_se_usa_como_indices(synthetic, dtype, value):
    # R13-R09-H1: valid debe convertirse a bool antes de construir el dominio.
    compute = synthetic()
    valid = np.zeros((3, 3), dtype=dtype)
    valid[0, 0] = value
    t = compute(valid)
    assert t["domain"].dtype == bool
    assert t["a_ref_ha"] == pytest.approx(0.04)


@pytest.mark.parametrize("col,expected", [(1, 1), (3, 0)])
def test_llamas_en_borde_se_asignan_al_pixel_que_las_contiene(synthetic, col, expected):
    # R13-R09-H4: round usa redondeo par; floor distingue el borde interno y el exterior.
    compute = synthetic(observedEventP=[shapely.Point(col * 20, 50)])
    valid = np.zeros((3, 3), bool)
    valid[0, 1:] = True
    t = compute(valid)
    assert len(t["flames_px"]) == expected
    if expected:
        assert t["flames_px"].tolist() == [[0.0, 0.5]]


def test_malla_girada_conserva_area_y_paso_fino(synthetic):
    # R13-R09-H3: el área del píxel es el determinante, no abs(T.a*T.e).
    transform = Affine.translation(100, 100) * Affine.rotation(90) * Affine.scale(20, -20)
    t = synthetic(transform=transform)()
    assert t["px_m"] == pytest.approx(20)
    assert t["a_ref_ha"] == pytest.approx(0.36)


def test_malla_rectangular_conserva_ambas_escalas(synthetic):
    # R13-R09-H3: el recorte reescalado no tiene exactamente la misma escala en ambos ejes.
    t = synthetic(transform=Affine(20, 0, 0, 0, -10, 30))()
    assert t["px_size_m"] == (10, 20)


def test_paso_fino_no_supera_cinco_metros_en_el_eje_largo(synthetic):
    # R13-R09-H3: con 20×10 m, ceil(sqrt(200)/5)=3 dejaba pasos de 6,67 m.
    t = synthetic(shape=(1, 1), transform=Affine(20, 0, 0, 0, -10, 10),
                  observedEventA=[shapely.box(0, 0, 5, 10)])()
    assert t["a_ref_ha"] == pytest.approx(0.005)


@pytest.mark.parametrize("crs", ["EPSG:4326", "EPSG:3857", "EPSG:2263"])
def test_malla_no_da_metros_para_grados_mercator_o_pies(synthetic, crs):
    # R13-R09-H3: px_m no puede ser grados, metros Mercator sin corregir o pies.
    with pytest.raises(ValueError, match="CRS|metros|métrica"):
        synthetic(crs=crs)()


def test_malla_oblicua_no_se_trata_como_rectangular(synthetic):
    # R13-R09-H3: una cizalla fuerte exige otra geometría para medir distancias.
    with pytest.raises(ValueError, match="ortogonal|rectangular"):
        synthetic(transform=Affine(20, 5, 0, 0, -20, 60))()


@pytest.mark.parametrize("case", ["analitica_r12", "ajuste_con_ruido", "cizalla_fuerte"])
def test_tolerancia_angular_acepta_ajustes_y_rechaza_cizalla(synthetic, case):
    # R13-R09-H3: los ajustes por mínimos cuadrados introducen cizallas pequeñas que no justifican rechazar la malla.
    def fit(pixels, coordinates):
        coefficients = np.linalg.lstsq(np.c_[pixels, np.ones(len(pixels))], coordinates, rcond=None)[0]
        return Affine(coefficients[0, 0], coefficients[1, 0], coefficients[2, 0],
                      coefficients[0, 1], coefficients[1, 1], coefficients[2, 1])

    if case == "analitica_r12":
        from pyproj import Transformer
        path = DATA / "cb-exportaciones/2026-07-24_swir_analitica_f32.tif"
        if not path.exists():
            pytest.skip("Sin exportación local de R12")
        with rasterio.open(path) as src:
            transform, width, height, crs = src.transform, src.width, src.height, src.crs
        u, v = np.meshgrid(np.linspace(0, width, 40), np.linspace(0, height, 25))
        pixels = np.c_[u.ravel(), v.ravel()]
        lon, lat = transform * (pixels[:, 0], pixels[:, 1])
        x, y = Transformer.from_crs(crs, "EPSG:32630", always_xy=True).transform(lon, lat)
        transform = fit(pixels, np.c_[x, y])
    elif case == "ajuste_con_ruido":
        rng = np.random.default_rng(0)
        pixels = rng.uniform([0, 0], [3864, 2564], (2000, 2))
        coordinates = np.c_[350000 + 20 * pixels[:, 0], 4500000 - 20 * pixels[:, 1]]
        transform = fit(pixels, coordinates + rng.normal(0, 0.3 * 20, (2000, 2)))
    else:
        transform = Affine(20, 20 * 0.1, 0, 0, -20 * math.sqrt(1 - 0.1**2), 60)

    sizes = (math.hypot(transform.b, transform.e), math.hypot(transform.a, transform.d))
    axis_cos = (transform.a * transform.b + transform.d * transform.e) / math.prod(sizes)
    if case == "cizalla_fuerte":
        assert axis_cos == pytest.approx(0.1)
        with pytest.raises(ValueError, match="ortogonal|rectangular"):
            synthetic(transform=transform)()
    else:
        assert 1e-9 < abs(axis_cos) < 1e-3
        truth = synthetic(transform=transform)()
        assert truth["domain"].all()
        assert truth["px_size_m"] == pytest.approx(sizes)
        assert truth["a_ref_ha"] == pytest.approx(9 * abs(transform.determinant) / 10000)


def test_fraccion_quemada_y_area_no_son_la_mascara_binaria(synthetic):
    # R13-R09-C3: media celda quemada da 0,02 ha vectoriales y 0,04 ha de detección.
    t = synthetic(shape=(1, 1), transform=Affine(20, 0, 0, 0, -20, 20),
                  observedEventA=[shapely.box(0, 0, 10, 20)])()
    assert t["burned"].tolist() == [[True]]
    assert t["a_ref_ha"] == pytest.approx(0.02)


def test_dominio_resta_zona_no_analizada_y_validez(synthetic):
    # R13-R09-C3: lo no analizado y el nodata quedan fuera antes de medir áreas.
    compute = synthetic(notAnalysedA=[shapely.box(20, 0, 40, 60)])
    valid = np.ones((3, 3), bool)
    valid[0] = False
    t = compute(valid)
    assert t["domain"].tolist() == [[False]*3, [True, False, True], [True, False, True]]
    assert t["a_ref_ha"] == pytest.approx(0.16)


def test_sin_quemado_ni_frente_ni_llamas_es_una_verdad_vacia(synthetic):
    # R13-R09-C3: un producto sin eventos debe seguir teniendo dominio evaluable.
    t = synthetic(observedEventA=[])()
    assert t["domain"].all() and not t["burned"].any()
    assert t["a_ref_ha"] == 0 and not t["front"].any() and len(t["flames_px"]) == 0


def test_exportaciones_reales_son_geograficas_y_el_texto_lo_recoge():
    # R13-R09-H5: R12 ya permite resolver la duda sobre Web Mercator con datos locales.
    files = list((DATA / "cb-exportaciones").glob("2026-07-24_*_analitica_f32.tif"))
    if not files:
        pytest.skip("Sin exportaciones locales de R12")
    assert len(files) == 3
    for path in files:
        with rasterio.open(path) as src:
            assert src.crs.to_epsg() == 4326
            assert (src.width, src.height) == (1250, 767)
            assert (src.transform.a, -src.transform.e) == pytest.approx((0.000807495, 0.000615853), abs=1e-9)
    basic = [p for p in (DATA / "cb-exportaciones").glob("2026-07-24_*_basica.*") if p.suffix in (".png", ".jpg")]
    assert len(basic) == 4
    for path in basic:
        with rasterio.open(path) as src:
            assert src.crs is None and (src.width, src.height) == (1470, 902)
    text = DOCUMENT.read_text()
    for section in (text.split("## 4.")[1].split("## 5.")[0], text.split("## 7.")[1]):
        assert "EPSG:4326" in section, "El riesgo sigue sin confirmar aunque R12 aporta EPSG:4326"


def test_exportacion_real_no_se_mide_como_si_los_grados_fueran_metros(ref, monkeypatch):
    # R13-R09-H3: la malla real de R12 entra sin error en el código anterior y devuelve grados como px_m.
    path = DATA / "cb-exportaciones/2026-07-24_swir_analitica_f32.tif"
    if not path.exists():
        pytest.skip("Sin exportación local de R12")
    with rasterio.open(path) as src:
        grid = src.transform, src.crs, src.shape
    monkeypatch.setattr(ref, "case_grid", lambda *a, **kw: grid)
    with pytest.raises(ValueError, match="CRS|metros|métrica"):
        ref.ems_ground_truth(None, ["AOI03_DEL_M0"], np.ones(grid[2], bool))


@pytest.mark.parametrize("case,image", [("bandas", "swir"), ("recorte-reescalado", "swir"),
                                      ("tamanos-distintos", "true_color"), ("geotiff-8bit", "swir")])
def test_malla_real_traslada_antes_de_escalar_y_usa_tamano_real(ref, monkeypatch, case, image):
    # R13-R09-C4: la traslación está en píxeles de origen y la escala usa el ancho y alto reales.
    import json
    directory = DATA / "casos/sierra-oeste-2026-07-24" / case
    if not directory.exists():
        pytest.skip("Sin casos locales")
    monkeypatch.chdir(ROOT)
    meta = json.loads((directory / "caso.json").read_text())
    with rasterio.open(ROOT / meta["escena"] / "bandas.tif") as src:
        transform, size = src.transform, (src.width, src.height)
    actual, crs, (h, w) = ref.case_grid(directory, image)
    ox, oy = meta.get("recorte_px_origen", (0, 0))
    cw, ch = meta.get("recorte_px_tamano", size)
    assert actual * (0, 0) == pytest.approx(transform * (ox, oy))
    assert actual * (w, h) == pytest.approx(transform * (ox+cw, oy+ch))
    assert crs.to_epsg() == 32630
    if case == "recorte-reescalado":
        assert (w, h) == (1920, 1274)
        assert not math.isclose(abs(actual.e), meta["resolucion_m"], abs_tol=1e-4)
