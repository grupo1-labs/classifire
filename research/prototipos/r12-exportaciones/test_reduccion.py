"""R15-R12-H2: reducción real de B12, con incertidumbre espacial y sin llamadas de red en pytest."""

import json
from pathlib import Path

import numpy as np
import pytest

import reduccion as R

RAIZ = Path(__file__).resolve().parents[3]


@pytest.fixture(scope="module")
def experimento_local():
    rutas = (R.DATOS / "cb-exportaciones/2026-07-24_b12_analitica_f32.tif",
             R.DATOS / "sentinel2/sierra-oeste-2026/2026-07-24_S2C/bandas.tif")
    if not all(ruta.exists() for ruta in rutas):
        pytest.skip("Faltan B12 float32 o las bandas nativas de 20 m")
    real, predicciones, valida, informacion = R.preparar()
    return informacion, {str(lado): R.comparar(real, predicciones, valida, lado) for lado in (16, 32)}


def test_el_texto_no_identifica_nearest_del_grafo_con_el_muestreo_nativo():
    # R15-R12-H2: el grafo no indica si NEAREST lee píxeles nativos o una representación ya reducida.
    texto = (RAIZ / "research/teledeteccion/render-a-reflectancia.md").read_text()
    assert "no demuestra vecino más próximo sobre los 20 m nativos" in texto


def test_b12_float32_favorece_media_3_con_incertidumbre_espacial(experimento_local):
    # R15-R12-H2: compara varios filtros en la misma muestra; 16/32 px evitan tratar los píxeles como independientes.
    informacion, resultados = experimento_local
    assert informacion["vistas_locales"] == []
    for resultado in resultados.values():
        assert resultado["pixeles"] == 839902
        metodos = resultado["metodos"]
        assert metodos["vecino_20m"]["r"]["valor"] == pytest.approx(.941690, abs=1e-6)
        assert metodos["media_movil_3"]["r"]["valor"] == pytest.approx(.969606, abs=1e-6)
        assert metodos["bloque_3"]["r"]["valor"] == pytest.approx(.990548, abs=1e-6)
        assert metodos["bloque_3"]["ganancia_r_frente_vecino_ic95"][0] > .04
        assert metodos["media_movil_3"]["ganancia_r_frente_vecino_ic95"][0] > .02
        assert metodos["bloque_3"]["mae"]["valor"] < .003
        assert metodos["vecino_20m"]["mae"]["valor"] > .017
        assert set(metodos) == {"vecino_20m", "bloque_2", "bloque_3", "bloque_4", "media_movil_3", "media_area", "bilineal"}


def test_las_cifras_guardadas_se_reproducen(experimento_local):
    # R15-R12-H2: el JSON es un resultado reproducible, no una evidencia anterior congelada.
    informacion, resultados = experimento_local
    guardado = json.loads(Path(R.__file__).with_name("resultados_reduccion.json").read_text())
    assert guardado["informacion"] == informacion
    for lado, resultado in resultados.items():
        esperado = guardado["incertidumbre"][lado]
        assert resultado["bloques"] == esperado["bloques"]
        for nombre, metricas in resultado["metodos"].items():
            for metrica in ("r", "mae", "rmse"):
                assert metricas[metrica]["valor"] == pytest.approx(esperado["metodos"][nombre][metrica]["valor"], abs=1e-8)
                np.testing.assert_allclose(metricas[metrica]["ic95"], esperado["metodos"][nombre][metrica]["ic95"], atol=1e-8)


def test_bootstrap_por_bloques_coincide_con_un_calculo_directo():
    # R15-R12-H2: valida las sumas de momentos y el remuestreo pareado frente a expandir los bloques.
    real = np.arange(64, dtype=float).reshape(8, 8) / 64
    predicha = real ** 2 + .03 * np.sin(real * 30)
    resultado = R.comparar(real, {"vecino_20m": predicha, "identico": predicha}, np.ones_like(real, bool), lado=4, replicas=60)
    bloques = [(slice(f, f + 4), slice(c, c + 4)) for f in (0, 4) for c in (0, 4)]
    generador = np.random.default_rng(15)
    replicas = []
    for indices in generador.integers(0, 4, (60, 4)):
        x = np.concatenate([predicha[bloques[i]].ravel() for i in indices])
        y = np.concatenate([real[bloques[i]].ravel() for i in indices])
        replicas.append(np.corrcoef(x, y)[0, 1])
    np.testing.assert_allclose(resultado["metodos"]["vecino_20m"]["r"]["ic95"], np.percentile(replicas, [2.5, 97.5]))
    assert resultado["metodos"]["identico"]["ganancia_r_frente_vecino_ic95"] == [0., 0.]
