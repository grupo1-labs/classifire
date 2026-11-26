"""Regresiones de la revisión adversarial R15 de R08."""

from pathlib import Path

import numpy as np
import pytest

import pansharpening as ps
import comprobar_consulta as ca

AQUI = Path(__file__).resolve().parent


@pytest.mark.parametrize("nir,swir", [(-0.1, 0.5), (np.nan, 0.5), (np.inf, 0.5),
                                      (0.1, np.inf), (0.1, np.nan), (0.1, -0.1)])
@pytest.mark.parametrize("saturado", [False, True])
def test_regla_excluye_negativos_y_no_finitos_aunque_saturen(nir, swir, saturado):
    # R15-R08-H1: el cociente y la saturación aceptaban reflectancias inválidas.
    forma = (4, 4)
    assert not ps.regla_fuego(np.full(forma, swir), np.full(forma, nir),
                             np.full(forma, saturado)).any()


def test_regla_conserva_el_limite_de_nir_cero_y_mascara_255():
    # R15-R08-H1: NIR cero finito sigue siendo admisible y saturado es una máscara.
    forma = (4, 4)
    assert ps.regla_fuego(np.full(forma, 0.5), np.zeros(forma), np.zeros(forma, bool)).all()
    assert ps.regla_fuego(np.full(forma, 0.1), np.full(forma, 0.2),
                         np.full(forma, 255, np.uint8)).all()


@pytest.mark.parametrize("nir,swir", [(-0.1, 0.4), (0.1, -0.4), (0.0, 0.0),
                                      (np.inf, 0.4), (0.1, np.nan)])
def test_nbr_no_declara_quemado_con_reflectancias_invalidas(nir, swir):
    # R15-R08-H2: un NIR negativo de paso alto producía un NBR menor que −1.
    assert np.isnan(ps.nbr({"B8A": np.array([nir]), "B12": np.array([swir])})).all()


def test_nbr_no_recorta_el_denominador_positivo_pequeno():
    # R15-R08-H2: EPS alteraba el índice de reflectancias válidas pequeñas.
    assert ps.nbr({"B8A": np.array([1e-6]), "B12": np.array([3e-6])})[0] == pytest.approx(-0.5)


@pytest.mark.parametrize("todo_invalido", [False, True])
def test_nitidez_excluye_gradientes_no_finitos(todo_invalido):
    # R15-R08-H2: el NBR inválido no debe convertir toda la nitidez en NaN.
    capa = np.tile(np.arange(10, dtype=float) * 0.01, (10, 1))
    capa[3, 3] = np.nan
    if todo_invalido:
        capa[:] = np.nan
    resultado = ps.gradiente_medio(capa, np.ones(capa.shape, bool), 10)
    if todo_invalido:
        assert resultado is None
    else:
        assert resultado == pytest.approx(0.1)


@pytest.mark.parametrize("metodo", [ps.m_hpf, ps.m_hpfreg])
@pytest.mark.parametrize("caso", ["plana", "sin_limpios", "no_finitos", "mascara_255"])
def test_paso_alto_sin_ganancia_estimable_conserva_bilineal(metodo, caso):
    # R15-R08-H3: varianza cero, muestras inválidas y máscaras uint8 rompían la ganancia.
    generador = np.random.default_rng(28)
    pan = np.full((16, 16), 0.5) if caso == "plana" else generador.random((16, 16))
    bandas = {"B12": generador.random((8, 8))}
    limpio = np.zeros((8, 8), bool) if caso == "sin_limpios" else np.ones((8, 8), bool)
    if caso == "no_finitos":
        bandas["B12"][0, 0] = np.nan
        limpio[:] = False
        limpio[0, 0] = True
    if caso == "mascara_255":
        esperado = metodo(bandas, pan, limpio)["B12"]
        limpio = limpio.astype(np.uint8) * 255
    else:
        esperado = ps.bilineal(bandas["B12"])
    assert np.allclose(metodo(bandas, pan, limpio)["B12"], esperado, equal_nan=True)


def test_medidas_de_mascara_255_equivalen_a_booleanas():
    # R15-R08-H4: sumar una máscara 0/255 multiplicaba el área y desplazaba el contorno.
    mascara = np.zeros((20, 20), bool)
    mascara[5:15, 6:14] = True
    for clave, valor in ps.forma(mascara, 20).items():
        assert ps.forma(mascara.astype(np.uint8) * 255, 20)[clave] == pytest.approx(valor)


@pytest.mark.parametrize("predice", [False, True])
def test_comparar_con_referencia_vacia_devuelve_medidas_indefinidas(predice):
    # R15-R08-H4: una escena sin fuego dividía por cero al comparar máscaras.
    referencia = np.zeros((8, 8), bool)
    prediccion = np.full((8, 8), predice)
    resultado = ps.comparar_mascaras(prediccion, referencia, 20)
    assert resultado["iou"] == (0.0 if predice else None)
    assert all(resultado[c] is None for c in resultado if c.startswith("error_"))


def test_comparar_foco_aislado_no_divide_por_esqueleto_cero():
    # R15-R08-H4: un foco de un píxel tiene área, pero su esqueleto no tiene enlaces.
    mascara = np.zeros((8, 8), bool)
    mascara[3, 3] = True
    resultado = ps.comparar_mascaras(mascara, mascara, 20)
    assert resultado["iou"] == 1
    assert resultado["error_esqueleto_pct"] is None


def test_wald_mide_el_fuego_separado_de_su_entorno(monkeypatch):
    # R15-R08-H5: rmse_fuego mezclaba el fuego con dos dilataciones de fondo.
    mascara = np.zeros((32, 32), bool)
    mascara[12:20, 12:20] = True
    bandas = {"B8A": np.full((32, 32), 0.1, np.float32),
              "B11": np.where(mascara, 0.8, 0.2).astype(np.float32),
              "B12": np.where(mascara, 0.9, 0.2).astype(np.float32)}
    pan = ps.vecino(np.random.default_rng(28).uniform(0.1, 0.3, (32, 32)).astype(np.float32))
    datos = dict(b20=bandas, b10={"B04": pan, "B08": pan}, sat=np.zeros_like(mascara),
                 scl=np.full((32, 32), 4), valido20=np.ones_like(mascara))
    monkeypatch.setattr(ps, "METODOS", {"bilineal": (ps.m_bilineal, "B04")})
    obtenido = ps.wald(datos)["metodos"]["bilineal"]["rmse_fuego"]["B12"]
    error = ps.bilineal(ps.bajar(bandas["B12"])) - bandas["B12"]
    esperado = np.sqrt(np.mean(error[mascara] ** 2))
    assert obtenido == pytest.approx(esperado)


def test_correlacion_perfecta_no_garantiza_amplitud_correcta():
    # R15-R08-H5: sCC = 1 también admite detalle multiplicado por tres.
    referencia = np.arange(25, dtype=float).reshape(5, 5)**2
    prediccion = 3 * referencia + 7
    assert ps.scc(prediccion, referencia, np.ones((5, 5), bool)) == pytest.approx(1)
    assert np.sqrt(np.mean((prediccion - referencia)**2)) > 100
    documento = (AQUI.parents[1] / "teledeteccion/superresolucion.md").read_text()
    assert "1 significa que el detalle añadido es el verdadero" not in documento


def test_el_contorno_de_una_franja_no_es_longitud_del_frente():
    # R15-R08-H6: el contorno cuenta ambos lados de una franja de fuego.
    mascara = np.zeros((12, 110), bool)
    mascara[5:7, 5:105] = True  # Frente recto de 2000 m y franja de 40 m de ancho.
    perimetro = ps.perimetro_suave(mascara, 20)
    assert perimetro > 3900
    documento = (AQUI.parents[1] / "teledeteccion/superresolucion.md").read_text()
    assert '5. **Para dar "km de frente"**, el contorno simplificado' not in documento


@pytest.mark.parametrize("caso", ["mascara_255", "no_finitos", "sin_muestras"])
def test_predictor_ignora_entrenamiento_invalido_y_se_abstiene_sin_muestras(caso):
    # R15-R08-H8: el ajuste aceptaba NaN y máscaras 0/255, y fallaba sin muestras.
    generador = np.random.default_rng(28)
    xs = generador.normal(size=(40, 40, 4)).astype(np.float32)
    ys = (0.1 + xs[..., :1] * 2).astype(np.float32)
    entrena = np.ones((40, 40), bool)
    evalua = np.zeros((40, 40), bool)
    evalua[30:, 30:] = True
    entrena[evalua] = False
    if caso == "mascara_255":
        entrena = entrena.astype(np.uint8) * 255
        evalua = evalua.astype(np.uint8) * 255
    elif caso == "no_finitos":
        xs[0, 0] = np.nan
        ys[2, 2] = np.inf
    else:
        entrena[:] = False
    predicha, _ = ca.predecir(xs, ys, entrena, evalua)
    if caso == "sin_muestras":
        assert np.isnan(predicha).all()
    else:
        seleccion = evalua.astype(bool)
        assert np.isfinite(predicha[seleccion]).all()
        assert np.sqrt(np.mean((predicha[seleccion] - ys[seleccion])**2)) < 0.01


def test_validacion_del_reflejo_no_entrena_en_los_pixeles_retenidos(monkeypatch):
    # R15-R08-C1: el fuego simulado y su margen quedan fuera del ajuste y del fondo.
    generador = np.random.default_rng(28)
    xs = generador.normal(size=(40, 40, 4)).astype(np.float32)
    ys = (0.1 + xs[..., :1]).astype(np.float32)
    retenido = np.zeros((40, 40), bool)
    retenido[10:20, 10:20] = True
    entrena = ~ps.ndi.binary_dilation(retenido, iterations=2)
    base, _ = ca.predecir(xs, ys, entrena, retenido)
    adulterado = ys.copy()
    adulterado[retenido] += 1000
    cambio, _ = ca.predecir(xs, adulterado, entrena, retenido)
    assert np.array_equal(base, cambio, equal_nan=True)
