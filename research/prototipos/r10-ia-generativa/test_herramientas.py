"""Pruebas de las herramientas sobre analisis_completo.json (el análisis sintético 1.1.0)."""

import json
from pathlib import Path

import pytest
from herramientas import HERRAMIENTAS, ejecutar

AQUI = Path(__file__).resolve().parent


@pytest.fixture
def completo() -> dict:
    return json.loads((AQUI / "analisis_completo.json").read_text())


def test_esquema_de_las_herramientas():
    nombres = {h["function"]["name"] for h in HERRAMIENTAS}
    assert nombres == {"resumen", "medidas", "trozos_mayores", "que_hay_en", "distancia_a",
                       "direccion_humo"}
    for h in HERRAMIENTAS:
        assert h["type"] == "function"
        assert h["function"]["description"]
        assert h["function"]["parameters"]["type"] == "object"


def test_resumen(completo):
    texto = ejecutar("resumen", {}, completo)
    assert "r10-sintetico-completo" in texto
    assert "200×150 px" in texto
    assert "calculada" in texto
    assert "pendiente" in texto


def test_medidas_fuego_activo(completo):
    texto = ejecutar("medidas", {"capa": "active_fire"}, completo)
    assert "10,6 ha" in texto
    assert "horquilla 8,4–12,9" in texto
    assert "≥ 2,6 ha" in texto
    assert "Trozos: 3." in texto
    assert "suma de los bordes de 3 trozos" in texto


def test_medidas_quemada(completo):
    texto = ejecutar("medidas", {"capa": "burned_area"}, completo)
    assert "32,5 ha" in texto
    assert "probable" in texto
    assert "posible" in texto
    assert "Avisos" in texto


def test_medidas_capa_desconocida(completo):
    assert "No disponible" in ejecutar("medidas", {"capa": "nope"}, completo)


def test_medidas_capa_pendiente(completo):
    a = json.loads(json.dumps(completo))
    a["layers"][0]["status"] = "not_applicable"
    a["layers"][0]["reason"] = "Pendiente de F1."
    assert "Pendiente de F1." in ejecutar("medidas", {"capa": "active_fire"}, a)


def test_trozos_limita_a_10_y_ordena(completo):
    texto = ejecutar("trozos_mayores", {"capa": "burned_area", "n": 99}, completo)
    assert "1) 24,0 ha" in texto
    assert "2) 8,0 ha" in texto
    assert "3) 0,50 ha" in texto
    assert "4)" not in texto
    assert "° N, " in texto


def test_que_hay_en_fuego_alto(completo):
    texto = ejecutar("que_hay_en", {"x": 50, "y": 40}, completo)
    assert "fuego activo nivel alto" in texto


def test_que_hay_en_nada(completo):
    texto = ejecutar("que_hay_en", {"x": 150, "y": 100}, completo)
    assert "ninguna detección" in texto


def test_que_hay_en_bajo_con_razones(completo):
    texto = ejecutar("que_hay_en", {"x": 50, "y": 60}, completo)
    assert "nivel bajo" in texto
    assert "clipped" in texto


def test_distancia_al_fuego(completo):
    texto = ejecutar("distancia_a", {"x": 85, "y": 40, "capa": "active_fire"}, completo)
    assert "5,0 px (50 m)" in texto
    assert "270°" in texto


def test_distancia_al_quemado(completo):
    texto = ejecutar("distancia_a", {"x": 150, "y": 100, "capa": "burned_area"}, completo)
    assert "10,0 px (100 m)" in texto
    assert "180°" in texto


def test_distancia_desde_un_pixel_dentro_de_la_capa(completo):
    # El píxel (50, 40) está dentro del fuego activo: se dice el nivel y no se da una distancia
    # al borde como si estuviera fuera.
    texto = ejecutar("distancia_a", {"x": 50, "y": 40, "capa": "active_fire"}, completo)
    assert "está dentro de active_fire, nivel alto" in texto
    assert "px" not in texto


def test_direccion_del_humo(completo):
    texto = ejecutar("direccion_humo", {}, completo)
    assert "120°" in texto
    assert "±35°" in texto
    assert "norte verdadero" in texto
    assert "Pluma 1" in texto
    assert "Pluma 2" in texto


def test_herramienta_desconocida(completo):
    texto = ejecutar("no_existe", {}, completo)
    assert "No disponible" in texto


def test_argumentos_incorrectos_no_rompen(completo):
    assert "No disponible" in ejecutar("que_hay_en", {"x": "abc", "y": 1}, completo)
    assert "No disponible" in ejecutar("distancia_a", {}, completo)
