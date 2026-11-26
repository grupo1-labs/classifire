"""Pruebas adversariales R13–R09 (sin red).

uv run --with pytest --with numpy --with rasterio --with shapely --with pyproj --with scipy pytest -q research/prototipos/r9-metricas
"""

import math

import numpy as np
import pytest


def truth(shape=(10, 10), px_m=20):
    zero = np.zeros(shape, bool)
    return dict(domain=~zero, burned=zero.copy(), front=zero.copy(),
                a_ref_ha=0.0, flames_px=np.empty((0, 2)), px_m=px_m)


@pytest.mark.parametrize("dtype,value", [(bool, 1), (np.uint8, 1), (np.uint8, 255), (float, 1)])
def test_area_acepta_mascaras_booleanas_y_numericas(ref, dtype, value):
    # R13-R09-H1: una máscara de dominio uint8 se interpretaba como índices de filas.
    t = truth((3, 4))
    t["domain"][-1] = False
    t["burned"][0, :2] = True
    t["a_ref_ha"] = 0.08
    pred = np.zeros((3, 4), bool)
    pred[0, 1:3] = True
    pred[-1] = True
    for key in ("domain", "burned"):
        t[key] = (t[key] * value).astype(dtype)
    m = ref.burned_area_metrics((pred * value).astype(dtype), t)
    assert (m["iou"], m["dice"], m["ce"], m["oe"]) == pytest.approx((1/3, 0.5, 0.5, 0.5))
    assert (m["a_pred_ha"], m["area_err_pct"]) == pytest.approx((0.08, 0))


def test_frentes_ignoran_la_referencia_fuera_del_dominio(ref):
    # R13-R09-H1: los frentes de referencia fuera del dominio también deben excluirse.
    t = truth((3, 3))
    t["domain"][0] = False
    t["front"][0, 0] = True
    assert ref.active_front_metrics(np.zeros((3, 3), bool), t)["n_ref"] == 0


@pytest.mark.parametrize("dtype", [bool, np.uint8, float])
def test_frentes_aceptan_referencia_numerica(ref, dtype):
    # R13-R09-H1: ~ref e indexar con ref exigen normalizar también la referencia.
    t = truth((3, 3))
    t["front"][0, 0] = True
    t["front"] = t["front"].astype(dtype)
    pred = np.zeros((3, 3), bool)
    pred[0, 1] = True
    assert ref.active_front_metrics(pred, t)["mean_ref2pred_m"] == pytest.approx(10)


def test_frente_mide_hasta_la_esquina_del_pixel(ref):
    # R13-R09-H2: descontar medio píxel a la distancia entre centros mide un disco.
    t = truth((3, 3))
    t["front"][0, 0] = True
    pred = np.zeros((3, 3), bool)
    pred[1, 1] = True
    m = ref.active_front_metrics(pred, t, taus=(15,))
    assert m["mean_ref2pred_m"] == pytest.approx(math.sqrt(200))
    assert m["completeness"][15] == 1


def test_frente_el_centro_mas_cercano_no_siempre_da_el_borde_mas_cercano(ref):
    # R13-R09-H2: el cuadrado (5,5) está más cerca que el cuadrado (0,7), aunque su centro no.
    t = truth((9, 9))
    t["front"][0, 0] = True
    pred = np.zeros((9, 9), bool)
    pred[0, 7] = pred[5, 5] = True
    assert ref.active_front_metrics(pred, t)["mean_ref2pred_m"] == pytest.approx(math.hypot(90, 90))


def test_frente_y_foco_en_el_mismo_centro_miden_lo_mismo(ref):
    # R13-R09-H2: las dos métricas prometen distancia al cuadrado del píxel.
    t = truth((3, 3))
    t["front"][0, 0] = True
    t["flames_px"] = np.array([[0.0, 0.0]])
    pred = np.zeros((3, 3), bool)
    pred[1, 1] = True
    assert ref.active_front_metrics(pred, t, (15,))["completeness"][15] == ref.hotspot_metrics(pred, t, (15,))[15]["recall"]


@pytest.mark.parametrize("metric", ["active_front_metrics", "hotspot_metrics"])
def test_distancias_respetan_ambos_lados_del_pixel(ref, metric):
    # R13-R09-H3: el área equivalente no es la escala de cada eje en un píxel rectangular.
    t = truth((3, 3), math.sqrt(200))
    t["px_size_m"] = (10.0, 20.0)
    t["front"][0, 0] = True
    t["flames_px"] = np.array([[0.0, 0.0]])
    pred = np.zeros((3, 3), bool)
    pred[0, 1] = True
    if metric == "active_front_metrics":
        assert ref.active_front_metrics(pred, t)["mean_ref2pred_m"] == pytest.approx(10)
    else:
        assert ref.hotspot_metrics(pred, t)["dist_m"] == [10.0]


def test_formulas_area_y_casos_vacios(ref):
    # R13-R09-C1: los denominadores se comprueban con TP=2, FP=1 y FN=3.
    t = truth((3, 3))
    t["burned"].flat[:5] = True
    t["a_ref_ha"] = 0.2
    pred = np.zeros((3, 3), bool)
    pred.flat[[0, 1, 6]] = True
    m = ref.burned_area_metrics(pred, t)
    assert [m[k] for k in ("iou", "dice", "ce", "oe", "area_err_pct")] == pytest.approx([1/3, 0.5, 1/3, 3/5, -40])
    empty = ref.burned_area_metrics(np.zeros_like(pred), t)
    assert empty["iou"] == 0 and empty["oe"] == 1 and math.isnan(empty["ce"])
    t["burned"][:] = False
    t["a_ref_ha"] = 0
    empty = ref.burned_area_metrics(np.zeros_like(pred), t)
    assert all(math.isnan(empty[k]) for k in ("iou", "dice", "ce", "oe", "area_err_pct"))


def test_focos_recall_no_es_emparejamiento_uno_a_uno(ref):
    # R13-R09-C2: dos puntos pueden acertar el mismo componente sin elevar la precisión 1:1.
    t = truth((5, 5))
    t["flames_px"] = np.array([[1.0, 1.0], [1.0, 2.0]])
    fire = np.zeros((5, 5), bool)
    fire[1, 1:3] = fire[4, 4] = True
    m = ref.hotspot_metrics(fire, t, (0,))
    assert m[0] == dict(recall=1.0, precision_1to1=0.5, matched_1to1=1)


def test_focos_distancia_a_la_esquina_con_coordenada_subpixel(ref):
    # R13-R09-C2: el foco conserva su posición fraccional; no se redondea al centro.
    t = truth((3, 3))
    t["flames_px"] = np.array([[0.1, 0.2]])
    fire = np.zeros((3, 3), bool)
    fire[1, 1] = True
    m = ref.hotspot_metrics(fire, t, (9, 10))
    assert m["dist_m"] == [10.0]
    assert m[9]["recall"] == 0 and m[10]["recall"] == 1


def test_dominio_uint8_no_duplica_filas(ref):
    # R13-R09-H1: con 0/1 también falla; seleccionar la fila 1 oculta el único acierto.
    t = truth((2, 2))
    t["domain"] = t["domain"].astype(np.uint8)
    t["burned"][0, 0] = True
    t["a_ref_ha"] = 0.04
    assert ref.burned_area_metrics(t["burned"], t)["iou"] == 1


def test_focos_aceptan_dominio_float(ref):
    # R13-R09-H1: una máscara float 0/1 debe tener el mismo dominio que una bool.
    t = truth((2, 2))
    t["domain"] = t["domain"].astype(float)
    t["flames_px"] = np.array([[0.0, 0.0]])
    fire = np.zeros((2, 2), bool)
    fire[0, 0] = True
    assert ref.hotspot_metrics(fire, t)[20]["recall"] == 1


def test_distancia_de_frentes_contra_rectangulos_independientes(ref):
    # R13-R09-H2: oráculo geométrico exhaustivo, incluidos bordes, diagonales y píxeles rectangulares.
    from shapely import Point, box, union_all
    rng = np.random.default_rng(900)
    for sizes in ((20, 20), (10, 24)):
        for _ in range(12):
            t = truth((6, 7), math.sqrt(math.prod(sizes)))
            t["px_size_m"] = sizes
            t["front"] = rng.random((6, 7)) < 0.2
            pred = rng.random((6, 7)) < 0.2
            t["front"][0, 0] = pred[-1, -1] = True
            def distances(a, b):
                target = union_all([box((c-.5)*sizes[1], (r-.5)*sizes[0],
                                        (c+.5)*sizes[1], (r+.5)*sizes[0]) for r, c in np.argwhere(b)])
                return np.array([Point(c*sizes[1], r*sizes[0]).distance(target) for r, c in np.argwhere(a)])
            dr, dp = distances(t["front"], pred), distances(pred, t["front"])
            m = ref.active_front_metrics(pred, t)
            assert m["mean_ref2pred_m"] == pytest.approx(dr.mean())
            assert m["p95_ref2pred_m"] == pytest.approx(np.percentile(dr, 95))
            assert m["indicative"]["mean_pred2ref_m"] == pytest.approx(dp.mean())
            assert m["indicative"]["asd_m"] == pytest.approx((dr.sum()+dp.sum())/(len(dr)+len(dp)))
            assert m["completeness"] == {tau: np.mean(dr <= tau) for tau in (20, 40, 60, 100)}


def test_hungaro_maximiza_los_aciertos_a_radios_operativos(ref):
    # R13-R09-C2: contrasta 1e9 con todas las asignaciones posibles de un caso pequeño.
    import itertools
    rng = np.random.default_rng(13)
    for _ in range(15):
        t = truth((8, 8))
        t["flames_px"] = rng.uniform(-0.49, 7.49, (3, 2))
        fire = np.zeros((8, 8), bool)
        pixels = np.array([[0, 0], [0, 7], [7, 0], [7, 7]])
        fire[pixels[:, 0], pixels[:, 1]] = True
        delta = np.maximum(np.abs(pixels[:, None]-t["flames_px"]) - 0.5, 0) * 20
        distances = np.linalg.norm(delta, axis=2)
        result = ref.hotspot_metrics(fire, t)
        for radius in (20, 40, 60, 100):
            best = max(sum(distances[p, j] <= radius for j, p in enumerate(assignment))
                       for assignment in itertools.permutations(range(4), 3))
            assert result[radius]["matched_1to1"] == best
            assert result[radius]["recall"] == np.mean(distances.min(axis=0) <= radius)


def test_franja_de_sensibilidad_no_inventa_bordes_en_referencia_vacia(ref):
    # R13-R09-H6: EDT sobre todo-True inventa un cero fuera de la matriz y oculta una falsa alarma.
    t = truth((4, 4))
    pred = np.zeros((4, 4), bool)
    pred[0, 0] = True
    m = ref.burned_area_metrics(pred, t, buffer_px=1)
    assert m["iou"] == 0 and m["ce"] == 1


def test_franja_en_referencia_llena_no_depende_de_la_esquina(ref):
    # R13-R09-H6: sin borde interior, EDT no debe perdonar solo la omisión de la esquina superior.
    t = truth((4, 4))
    t["burned"][:] = True
    t["a_ref_ha"] = 16 * 0.04
    scores = []
    for position in ((0, 0), (3, 3)):
        pred = t["burned"].copy()
        pred[position] = False
        scores.append(ref.burned_area_metrics(pred, t, buffer_px=1)["iou"])
    assert scores == [15/16, 15/16]


def test_franja_de_sensibilidad_excluye_los_dos_lados_del_borde(ref):
    # R13-R09-C1: los errores en ambos lados desaparecen en la métrica de sensibilidad.
    t = truth((7, 7))
    t["burned"][2:5, 2:5] = True
    t["a_ref_ha"] = 9 * 0.04
    pred = t["burned"].copy()
    pred[2, 3] = False
    pred[1, 3] = True
    assert ref.burned_area_metrics(pred, t)["iou"] < 1
    assert ref.burned_area_metrics(pred, t, buffer_px=1)["iou"] == 1


def test_autocomprobacion_del_bloque_sigue_pasando(monkeypatch, capsys):
    # R13-R09-C6: conserva la prueba horizontal de 2,5 m y ejecuta la parte local si existe.
    from reference import DOCUMENT, ROOT, source
    monkeypatch.chdir(ROOT)
    exec(compile(source(), str(DOCUMENT), "exec"), {"__name__": "__main__", "__file__": str(DOCUMENT)})
    assert "autocomprobación OK" in capsys.readouterr().out
