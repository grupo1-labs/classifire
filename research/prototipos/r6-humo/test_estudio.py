"""Comprobaciones de las métricas auxiliares, sin consultar datos externos."""

import numpy as np

from estudio import recortar_rachas, riesgo_borde_nube


def test_distancia_a_nube_en_metros():
    nubes = np.zeros((11, 11), dtype=bool)
    nubes[5, 5] = True
    candidatos = np.zeros_like(nubes)
    candidatos[5, 6] = True
    candidatos[5, 10] = True
    candidatos[0, 0] = True
    r = riesgo_borde_nube(candidatos, nubes, pixel_m=200)
    assert r["candidatos_totales"] == 3
    assert r["candidatos_cerca"] == 2  # Incluye exactamente 1000 m; excluye la diagonal lejana.
    assert r["candidatos_lejos"] == 1


def test_sin_nubes_no_hay_borde():
    candidatos = np.ones((5, 5), dtype=bool)
    r = riesgo_borde_nube(candidatos, np.zeros_like(candidatos), pixel_m=60)
    assert r["candidatos_cerca"] == 0
    assert r["fraccion_cerca"] == 0


def test_rachas_horas_y_variables():
    horas = [f"2026-07-24T{hora:02d}:00" for hora in range(9, 20)]
    respuesta = {
        "hourly_units": {"wind_gusts_10m": "km/h", "wind_direction_10m": "°"},
        "hourly": {
            "time": ["2026-07-23T11:00", *horas],
            "wind_gusts_10m": [99, *range(9, 20)],
            "wind_speed_10m": [1] * 12,
            "wind_direction_10m": [225] * 12,
        },
    }
    filas = recortar_rachas(respuesta)
    assert len(filas) == 8
    assert filas[0] == {"hora_utc": "2026-07-24T11:00", "racha_kmh": 11, "desde_grados": 225}
    assert filas[-1]["hora_utc"] == "2026-07-24T18:00"
    assert filas[-1]["racha_kmh"] == 18
