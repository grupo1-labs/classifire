"""Regresiones de R15: geometría, tipos y evaluación sin redondeo previo."""

import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from rasterio.transform import Affine
from shapely.geometry import Point, box

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import comun
import contexto
import exportacion_real
import r09_ref


def verdad_sintetica():
    ceros = np.zeros((5, 5), bool)
    frente = ceros.copy()
    frente[1, 1] = True
    return dict(domain=~ceros, burned=ceros.copy(), front=frente, a_ref_ha=0.,
                px_m=20., flames_px=np.array([[1., 3.502]]))


def preparar_evaluadores(monkeypatch, verdad):
    ceros = np.zeros_like(verdad["domain"], bool)
    validos = ~ceros
    monkeypatch.setattr(comun, "verdad", lambda *a: verdad)
    monkeypatch.setattr(comun, "escena", lambda *a: SimpleNamespace(valid=validos))
    monkeypatch.setattr(comun, "fuera_de_ems", lambda *a, **k: ceros)
    monkeypatch.setattr(comun, "quemado_ems", lambda *a, **k: ceros)
    referencia = SimpleNamespace(t=verdad, valid=validos, fuera=ceros, gris=ceros,
                                 quemado_ems=ceros)
    monkeypatch.setattr(exportacion_real, "referencia", lambda *a: referencia)
    return {
        "comun": lambda **k: comun.evaluar("24jul", **k),
        "contexto": lambda **k: contexto.evaluar_en(verdad, ceros, **k),
        "exportacion_real": lambda **k: exportacion_real.evaluar_en(SimpleNamespace(descarga="prueba"), **k),
    }


def test_distancia_diagonal_al_cuadrado():
    # R15-R05-H1: descontar medio píxel a la distancia de centros falla en diagonal.
    verdad = verdad_sintetica()
    prediccion = np.zeros((5, 5), bool)
    prediccion[2, 2] = True
    assert r09_ref.active_front_metrics(prediccion, verdad)["mean_ref2pred_m"] == pytest.approx(np.sqrt(200))


def test_frente_reescalado_cruza_el_umbral_de_40_m():
    # R15-R05-H1: a 24,167 m, el desplazamiento (2,1) queda a 38,21 m del píxel, no a 41,96 m.
    verdad = verdad_sintetica()
    verdad['px_m'] = 24.167
    prediccion = np.zeros((5, 5), bool)
    prediccion[3, 2] = True
    medida = r09_ref.active_front_metrics(prediccion, verdad)
    assert medida['completeness'][40] == 1
    assert medida['mean_ref2pred_m'] == pytest.approx(np.sqrt(2.5) * 24.167)


@pytest.mark.parametrize("tipo", [np.uint8, bool])
def test_mascaras_de_referencia_son_booleanas(tipo):
    # R15-R05-H1: las máscaras uint8 deben filtrar píxeles, nunca actuar como índices enteros.
    verdad = verdad_sintetica()
    verdad["domain"][:, 0] = False
    verdad["burned"][1:3, 1:3] = True
    prediccion = verdad["burned"].copy()
    prediccion[0, 1] = True
    tipada = {k: v.astype(tipo) if k in ("domain", "burned", "front") else v for k, v in verdad.items()}
    assert r09_ref.burned_area_metrics(prediccion, tipada)["iou"] == pytest.approx(4 / 5)
    assert r09_ref.active_front_metrics(prediccion, tipada)["n_ref"] == 1


def preparar_malla(monkeypatch, crs="EPSG:32630"):
    forma = (3, 3)
    monkeypatch.setattr(r09_ref, "case_grid", lambda *a: (Affine(20, 0, 0, 0, -20, 60), crs, forma))
    monkeypatch.setattr(r09_ref.Transformer, "from_crs", lambda *a, **k: SimpleNamespace(transform=lambda x, y: (x, y)))
    def capa(producto, nombre):
        if nombre == "observedEventP":
            return [Point(20, 50)], [{}]
        if nombre in ("observedEventA", "areaOfInterestA", "imageFootprintA"):
            return [box(0, 0, 60, 60)], [{"obj_type": "Image Footprint"}]
        return [], []
    monkeypatch.setattr(r09_ref, "ems_layer", capa)
    return forma


@pytest.mark.parametrize("crs", ["EPSG:4326", "EPSG:3857"])
def test_rechaza_grados_y_web_mercator(monkeypatch, crs):
    # R15-R05-H1: una coordenada proyectada no garantiza metros sobre el terreno.
    forma = preparar_malla(monkeypatch, crs)
    with pytest.raises(ValueError, match="CRS métrico"):
        r09_ref.ems_ground_truth(None, ["prueba"], np.ones(forma, bool))


def test_llama_en_borde_pertenece_a_la_celda_que_empieza(monkeypatch):
    # R15-R05-H1: redondear 0,5 al par coloca el punto en la celda anterior.
    forma = preparar_malla(monkeypatch)
    valida = np.zeros(forma, bool)
    valida[:, 1] = True
    verdad = r09_ref.ems_ground_truth(None, ["prueba"], valida)
    assert len(verdad["flames_px"]) == 1


@pytest.mark.parametrize("evaluador", ["comun", "contexto", "exportacion_real"])
def test_llama_a_40_04_m_no_es_acierto(monkeypatch, evaluador):
    # R15-R05-H2: la presentación redondeada a 0,1 m no sirve para decidir el acierto a 40 m.
    verdad = verdad_sintetica()
    prediccion = np.zeros((5, 5), bool)
    prediccion[1, 1] = True
    assert r09_ref.hotspot_metrics(prediccion, verdad)["dist_m"] == [40.0]
    evaluar = preparar_evaluadores(monkeypatch, verdad)[evaluador]
    assert evaluar(fuego=prediccion)["fuego"]["llamas_40m"] == "0/1"


@pytest.mark.parametrize("evaluador", ["comun", "contexto", "exportacion_real"])
def test_referencia_uniforme_no_inventa_borde(monkeypatch, evaluador):
    # R15-R05-H3: la franja manual quitaba la esquina de una referencia uniforme.
    verdad = verdad_sintetica()
    verdad["burned"][:] = True
    verdad["a_ref_ha"] = 1.
    prediccion = verdad["burned"].copy()
    prediccion[0, 0] = False
    evaluar = preparar_evaluadores(monkeypatch, verdad)[evaluador]
    assert evaluar(quemado=prediccion)["quemado"]["iou_sin_borde"] == pytest.approx(24 / 25)


def test_r09_no_inventa_borde_en_referencia_uniforme():
    # R15-R05-H1: la implementación compartida incluye la corrección de sensibilidad de R13.
    verdad = verdad_sintetica()
    verdad["burned"][:] = True
    prediccion = verdad["burned"].copy()
    prediccion[0, 0] = False
    assert r09_ref.burned_area_metrics(prediccion, verdad, buffer_px=1)["iou"] == pytest.approx(24 / 25)


@pytest.mark.parametrize("evaluador", ["comun", "contexto", "exportacion_real"])
def test_sin_frentes_de_referencia_devuelve_metrica_indefinida(monkeypatch, evaluador):
    # R15-R05-H4: un recorte sin frentes EMS no debe fallar buscando completeness.
    verdad = verdad_sintetica()
    verdad["front"][:] = False
    evaluar = preparar_evaluadores(monkeypatch, verdad)[evaluador]
    assert np.isnan(evaluar(fuego=verdad["front"])["fuego"]["frente_40m"])
