"""Pruebas de las reglas de R21, sin datos: uv run --with pytest --with numpy --with scipy pytest <esta carpeta>."""

import numpy as np

import reglas as r


def test_cicatriz_vieja_se_quita_y_la_de_este_anio_la_protege():
    q = np.ones((3, 4), bool)
    anio_effis = np.array([[2021, 2021, 0, 2026], [2021, 2021, 0, 0], [0, 0, 0, 0]])
    este = np.zeros((3, 4), bool)
    este[1, 1] = True  # el principal vuelve a quemar la cicatriz de 2021
    queda, quita = r.cicatrices_anteriores(q, anio_effis, este, 2026)
    assert quita.sum() == 3 and not quita[1, 1] and not quita[0, 3]  # 2026 no es un año anterior
    assert (queda == q & ~quita).all()


def test_cicatriz_con_holgura_y_sin_quemado_no_quita_nada():
    anio_effis = np.zeros((5, 5), int)
    anio_effis[2, 2] = 2019
    _, quita = r.cicatrices_anteriores(np.ones((5, 5), bool), anio_effis, np.zeros((5, 5), bool), 2026, holgura_px=1)
    assert quita.sum() == 5  # el disco de radio 1
    _, quita = r.cicatrices_anteriores(np.zeros((5, 5), bool), anio_effis, np.zeros((5, 5), bool), 2026)
    assert not quita.any()


def test_agua_gsw_umbral_y_sin_dato():
    occ = np.array([[0, 1, 49, 50, 100, 255]])
    q = np.ones_like(occ, bool)
    assert r.agua_gsw(q, occ, 1)[1].tolist() == [[False, True, True, True, True, False]]
    assert r.agua_gsw(q, occ, 50)[1].tolist() == [[False, False, False, True, True, False]]


def test_por_componente_mayoria():
    m = np.array([[1, 1, 0, 1], [1, 0, 0, 1]], bool)
    zona = np.array([[1, 1, 0, 0], [0, 0, 0, 1]], bool)
    assert r.por_componente(m, zona).tolist() == [[True, True, False, True], [True, False, False, True]]
    assert not r.por_componente(np.zeros((2, 2), bool), zona[:, :2]).any()


def test_foco_cercano_ignora_los_de_fuera():
    m = r.foco_cercano((5, 5), [(2, 2), (40, 40), (-1, 0)], 1)
    assert m.sum() == 5 and m[2, 2]


def test_etiquetas_prioridad():
    occ = np.array([[10, 80, 10, 0]])
    anio = np.array([[2020, 2020, 0, 0]])
    ajeno = np.array([[True, False, False, False]])
    e = r.etiquetas((1, 4), ajeno, anio, 2026, None, None, occ)
    assert e.tolist() == [[r.OTRO_INCENDIO, r.CICATRIZ, r.ORILLA, r.SIN_NOMBRE]]
