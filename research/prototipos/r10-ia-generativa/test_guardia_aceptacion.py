"""Aceptación de la guardia de cifras (la escribe quien revisa; no se edita).

Contrato: `verificar(respuesta, evidencias)` devuelve, en orden, las cifras de la respuesta tal y como
están escritas que no salen de ninguna evidencia (resultados de herramientas, ficha o pregunta).
Una cifra sale de la evidencia si es ese número redondeado a la precisión con la que se escribe,
con al menos dos cifras significativas cuando el redondeo se come ceros (15.500 vale por 15.495,04;
20.000, no). Formato español: el punto seguido de tres cifras separa miles (también un espacio) y la
coma es el decimal. No cuentan las cifras pegadas a una letra (B12, F1, Sentinel-2).
"""

import pytest
from guardia import verificar

EVIDENCIA = [
    "Área quemada: 15.495,04 ha (horquilla 9.586,28–23.988,2 ha) · 154,95 km².",
    "Perímetro: 3.304,5 km. Trozos: 10.374. Escala: 20 m/px. Tamaño: 3864×2564 px.",
    "Dirección del humo: hacia 135° ±30° (0° = arriba de la imagen). Umbral: NBR < −0,1.",
]


@pytest.mark.parametrize(
    "respuesta",
    [
        "El área quemada es de 15.495,04 ha, entre 9.586,28 y 23.988,2 ha.",
        "Unas 15.495 ha (9.586–23.988).",
        "Unas 15.500 ha, unos 155 km².",
        "La imagen mide 3864×2564 px, o 3.864 × 2.564 px.",
        "El humo va hacia 135° (±30°).",
        "El umbral es NBR < -0,1.",
        "Según la banda B12 de Sentinel-2 y la fase F1, el área es de 15.495 ha.",
        "Son 15 495 ha en total.",
        "No hay ninguna cifra en esta respuesta.",
        # Un rango con guion no vuelve negativa la segunda cifra.
        "Entre 9.586-23.988 ha.",
        # El redondeo de un 5 vale hacia los dos lados: 154,95 → 154,9 o 155,0.
        "Unos 154,9 km², o 155,0 km².",
    ],
)
def test_acepta_cifras_que_salen_de_la_evidencia(respuesta):
    assert verificar(respuesta, EVIDENCIA) == []


@pytest.mark.parametrize(
    ("respuesta", "inventadas"),
    [
        ("El área es de 15.945 ha.", ["15.945"]),
        ("Está quemado el 45 % de la imagen.", ["45"]),
        ("Unas 20.000 ha.", ["20.000"]),
        ("El humo va hacia 170°.", ["170"]),
        ("El perímetro es de 3,2 km y hay 10.374 trozos.", ["3,2"]),
        ("Avanza a 1,8 km/h hacia 135°; llegará en 6 h.", ["1,8", "6"]),
        # Pegada a la unidad sigue siendo una cifra: solo se salta si va detrás de una letra.
        ("Avanza a 2km/h y llegará en 6h.", ["2", "6"]),
        # El separador de miles es un espacio, no un salto de línea.
        ("Son 15\n495 ha.", ["15", "495"]),
    ],
)
def test_senala_las_cifras_inventadas_en_orden(respuesta, inventadas):
    assert verificar(respuesta, EVIDENCIA) == inventadas


def test_la_pregunta_cuenta_como_evidencia():
    pregunta = "¿Hay algo detectado a 500 m de la carretera?"
    assert verificar("A 500 m no hay nada detectado.", [*EVIDENCIA, pregunta]) == []
    assert verificar("A 500 m no hay nada detectado.", EVIDENCIA) == ["500"]
