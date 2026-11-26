"""Pruebas del modelo de R04: Rothermel contra pyretechnics y propagación contra soluciones analíticas.

    uv run --with pytest --with-requirements research/prototipos/r4-propagacion/modelo.py \\
        pytest research/prototipos/r4-propagacion
"""

import math

import numpy as np
import pytest

import modelo

# (modelo, viento a media llama m/min, pendiente tan, r0 m/min, r m/min, excentricidad, intensidad de Byram kW/m)
# con humedades 4/5/6 % (1/10/100 h), 30 % herbácea viva y 75 % leñosa viva; calculados con pyretechnics 2026.8.10
# (calc_surface_fire_behavior_max con límite de viento y elipse "behave"). Coinciden los 144 casos probados.
PYRETECHNICS = [
    (1, 0.0, 0.0, 1.59784, 1.59784, 0, 29.0103),
    (1, 400.0, 0.0, 1.59784, 115.696, 0.91375, 2100.57),
    (1, 0.0, 0.4, 1.59784, 12.1169, 0.621715, 219.994),
    (4, 0.0, 0.0, 3.18278, 3.18278, 0, 1995.52),
    (4, 400.0, 0.0, 3.18278, 263.327, 0.979343, 165099),
    (4, 0.0, 0.4, 3.18278, 17.4413, 0.524106, 10935.3),
    (7, 400.0, 0.0, 0.756135, 66.9296, 0.979343, 7385.19),
    (7, 0.0, 0.4, 0.756135, 4.47829, 0.499734, 494.146),
    (10, 400.0, 0.0, 0.541261, 25.7586, 0.979343, 7514.31),
    (10, 0.0, 0.4, 0.541261, 2.08549, 0.546928, 608.381),
    (102, 0.0, 0.0, 0.782847, 0.782847, 0, 35.4927),
    (102, 400.0, 0.0, 0.782847, 64.3896, 0.95453, 2919.29),
    (145, 400.0, 0.0, 0.913119, 85.8721, 0.979343, 28111),
    (145, 0.0, 0.4, 0.913119, 5.84426, 0.444928, 1913.17),
    (165, 400.0, 0.0, 0.382598, 12.776, 0.979343, 6817.43),
    (165, 0.0, 0.4, 0.382598, 1.42541, 0.509158, 760.615),
]
HUMEDAD = (0.04, 0.05, 0.06, 0.30, 0.75)


@pytest.mark.parametrize("m, u, tan, r0, r, ecc, ib", PYRETECHNICS)
def test_rothermel_como_pyretechnics(m, u, tan, r0, r, ecc, ib):
    # R15-R04-H9: se conserva el 30 % vivo de estos casos de pyretechnics, ahora en su categoría leñosa.
    humedad = (*HUMEDAD[:4], 0.30) if m in (4, 5, 7, 10) else HUMEDAD
    tabla = modelo.tabla_rothermel([m], humedad)
    cod = np.array([m])
    # viento del sur a media llama `u` (m/min): u10 en km/h con waf = 1; ladera que sube hacia el norte
    rr, ee, *_ = modelo.frente(tabla, cod, np.array([u * 60 / 1000 * 1.15]), np.array([180.0]), np.array([tan]),
                               np.array([0.0]), 1.0)
    ii, _ = modelo.intensidad(tabla, cod, rr)
    assert tabla["r0"][m] == pytest.approx(r0, rel=1e-3)
    assert rr[0] == pytest.approx(r, rel=1e-3)
    assert ee[0] == pytest.approx(ecc, abs=1e-3)
    assert ii[0] == pytest.approx(ib, rel=1e-3)


def test_sin_combustible_no_arde():
    tabla = modelo.tabla_rothermel([0, 1], HUMEDAD)
    r, *_ = modelo.frente(tabla, np.array([0, 1]), np.array([20.0, 20.0]), np.array([0.0, 0.0]),
                          np.zeros(2), np.zeros(2), 0.4)
    assert r[0] == 0 and r[1] > 0


def test_viento_y_pendiente_se_suman_en_el_plano_de_la_ladera():
    """Efectos perpendiculares φw = 4 y φs = 3 dan φe = 5, no 7 (ejemplo del modelo), y la dirección de máxima
    propagación es la del vector suma: se comprueba con un modelo real, viento transversal a la ladera."""
    tabla = modelo.tabla_rothermel([2], HUMEDAD)
    cod = np.array([2])
    # ladera que sube hacia el norte (tan 0,5) y viento del oeste: transversal; sin límite de viento para aislarlo
    r, e, bx, by, gx, gy = modelo.frente(tabla, cod, np.array([25.0]), np.array([270.0]), np.array([0.5]),
                                         np.array([0.0]), 0.4, limite_viento=False)
    rw, *_ = modelo.frente(tabla, cod, np.array([25.0]), np.array([270.0]), np.zeros(1), np.zeros(1), 0.4,
                           limite_viento=False)
    rs, *_ = modelo.frente(tabla, cod, np.zeros(1), np.zeros(1), np.array([0.5]), np.zeros(1), 0.4,
                           limite_viento=False)
    r0 = tabla["r0"][2]
    phiw, phis = rw[0] / r0 - 1, rs[0] / r0 - 1  # el viento transversal no cambia de módulo al subir al plano
    assert r[0] / r0 - 1 == pytest.approx(math.hypot(phiw, phis), rel=1e-6)
    assert gx[0] == pytest.approx(0) and gy[0] == pytest.approx(0.5)
    assert bx[0] > 0 and by[0] > 0  # entre el este (viento) y el norte (cuesta arriba)


def test_humedad_muerta_tiende_al_equilibrio():
    m = modelo.humedad_muerta(np.full(48, 30.0), np.full(48, 15.0))
    emc = (2.22749 + 0.160107 * 15 - 0.01478 * 86) / 100  # Simard (1968) a 86 °F y 15 %
    assert m[-1, 0] == pytest.approx(emc, abs=1e-4)
    assert m[-1, 1] == pytest.approx(emc + (0.08 - emc) * np.exp(-4.8), abs=1e-4)
    assert m[-1, 2] == pytest.approx(emc + (0.10 - emc) * np.exp(-0.48), abs=1e-4)


def test_cruce_de_las_aristas():
    assert modelo.cruce(1, 2) == ([(0, 0, 0.25), (0, 1, 0.25), (1, 1, 0.25), (1, 2, 0.25)], [])
    assert modelo.cruce(1, 1) == ([(0, 0, 0.5), (1, 1, 0.5)], [((1, 0), (0, 1))])
    tramos, lados = modelo.cruce(-3, 1)
    assert sum(f for *_, f in tramos) == pytest.approx(1) and len(lados) == 1
    assert [len(modelo.vecinos(n)) for n in (8, 16, 32)] == [8, 16, 32]


# ---------- propagación ----------

def uniforme(malla, cod, u10=0.0, desde=180.0, waf=0.4, k=1.0, humedad=HUMEDAD):
    tabla = modelo.tabla_rothermel(np.unique(cod), humedad)
    campos = modelo.frente(tabla, cod, np.full(cod.shape, u10), np.full(cod.shape, desde), malla.pendiente,
                           malla.subida, waf, k)
    return (lambda t: campos), campos


def elipse_fija(forma, r, e, acimut_cabeza, g=(0.0, 0.0)):
    """Campos de una elipse uniforme dada en llano o en una ladera de gradiente g (este, norte), con la cabeza
    cuesta arriba si hay ladera o hacia `acimut_cabeza` (grados desde el norte) si no."""
    gx, gy = g
    s = math.hypot(gx, gy)
    if s > 0:  # cabeza cuesta arriba: b = e·Mᵀd = e·√(1+s²)·u
        bx, by = e * math.sqrt(1 + s * s) * gx / s, e * math.sqrt(1 + s * s) * gy / s
    else:
        bx, by = e * math.sin(math.radians(acimut_cabeza)), e * math.cos(math.radians(acimut_cabeza))
    return tuple(np.full(forma, x, float) for x in (r, e, bx, by, gx, gy))


def semilla(ny, nx, y, x):
    a = np.full((ny, nx), np.inf)
    a[y, x] = 0.0
    return a


@pytest.mark.parametrize("n_vecinos, tol", [(16, 0.04), (32, 0.02)])
def test_sin_viento_ni_pendiente_crece_en_circulo(n_vecinos, tol):
    n, res = 121, 10.0
    malla = modelo.Malla(np.zeros((n, n)), res, n_vecinos)
    cod = np.ones((n, n), int)
    campos, (r, *_) = uniforme(malla, cod)
    a = modelo.propagar(malla, semilla(n, n, 60, 60), np.zeros((n, n), bool), 60 * res / r[0, 0], campos, [])
    for dy, dx in [(-50, 0), (0, 50), (35, 35), (-46, 19), (20, -46), (-25, -43)]:
        esperado = res * np.hypot(dy, dx) / r[0, 0]
        assert a[60 + dy, 60 + dx] == pytest.approx(esperado, rel=tol), (dy, dx)


def test_viento_da_la_elipse_desde_el_foco():
    n, res = 161, 10.0
    malla = modelo.Malla(np.zeros((n, n)), res)
    cod = np.full((n, n), 2)
    campos, (r, e, bx, by, *_) = uniforme(malla, cod, u10=25.0, desde=180.0)  # del sur: avanza hacia el norte
    rh, ee = r[0, 0], e[0, 0]
    assert bx[0, 0] == pytest.approx(0.0, abs=1e-9) and by[0, 0] == pytest.approx(ee)
    y0, x0 = 140, 80
    puntos = {0: (-120, 0), 180: (15, 0), 90: (0, 30), 270: (0, -30), 45: (-40, 40)}
    esperado = {psi: res * np.hypot(dy, dx) * (1 - ee * np.cos(np.radians(psi))) / (rh * (1 - ee))
                for psi, (dy, dx) in puntos.items()}
    a = modelo.propagar(malla, semilla(n, n, y0, x0), np.zeros((n, n), bool), 1.3 * max(esperado.values()),
                        campos, [])
    for psi, (dy, dx) in puntos.items():
        assert a[y0 + dy, x0 + dx] == pytest.approx(esperado[psi], rel=0.06), psi


def test_pendiente_acelera_cuesta_arriba():
    n, res, tan = 141, 10.0, 0.4
    z = tan * res * (n - 1 - np.arange(n))[:, None] * np.ones((1, n))  # sube hacia el norte
    malla = modelo.Malla(z, res)
    cod = np.ones((n, n), int)
    campos, (r, e, bx, by, gx, gy) = uniforme(malla, cod)
    rh, ee = r[70, 70], e[70, 70]
    assert bx[70, 70] == pytest.approx(0.0, abs=1e-6) and gy[70, 70] == pytest.approx(tan)
    superficie = np.sqrt(1 + tan**2)  # se recorre el terreno, no su proyección
    arriba, abajo = 60 * res * superficie / rh, 20 * res * superficie / (rh * (1 - ee) / (1 + ee))
    a = modelo.propagar(malla, semilla(n, n, 70, 70), np.zeros((n, n), bool), 1.3 * max(arriba, abajo), campos, [])
    assert a[10, 70] == pytest.approx(arriba, rel=0.03)
    assert a[90, 70] == pytest.approx(abajo, rel=0.05)


def test_direccion_oblicua_en_ladera_como_deriva_el_modelo():
    """Ladera del 100 % que sube hacia el este, elipse sobre el terreno con R = 20 m/min y L = 2 (cabeza cuesta
    arriba): 1.000 m horizontales hacia el noreste tardan 133,876 min. Combinar en horizontal y corregir solo la
    longitud daba 177,177 min (caso sintético del modelo de IA consultado; el noreste es una dirección del grafo, sin sesgo)."""
    n, res = 91, 10.0
    x = np.arange(n) * res
    malla = modelo.Malla(np.tile(x, (n, 1)), res)
    campos = elipse_fija((n, n), 20.0, math.sqrt(3) / 2, 0.0, g=(1.0, 0.0))
    a = modelo.propagar(malla, semilla(n, n, 85, 5), np.zeros((n, n), bool), 1e4, lambda t: campos, [])
    d = res * math.hypot(80, 80)
    assert a[5, 85] == pytest.approx(133.876 * d / 1000, rel=1e-4)


@pytest.mark.parametrize("n_vecinos, hueco_deg", [(16, math.degrees(math.atan(1 / 2))),
                                                  (32, math.degrees(math.atan(1 / 3)))])
def test_sesgo_angular_de_la_vecindad_coincide_con_la_formula(n_vecinos, hueco_deg):
    """Elipse con L = 1,6 (la típica del 24 jul por la tarde) y la cabeza en mitad del mayor hueco entre direcciones
    del grafo, junto al este. El exceso de tiempo medido coincide con la fórmula del modelo,
    (cos(θ−θ_medio)/cos(Δ/2) − 1)/(1 − e·cos(θ−θ_cabeza)): ~12,5 % con 16 vecinos y ~6 % con 32."""
    n, res, lb = 121, 10.0, 1.6
    e = math.sqrt(1 - 1 / lb**2)
    medio = hueco_deg / 2  # grados al norte del este
    malla = modelo.Malla(np.zeros((n, n)), res, n_vecinos)
    campos = elipse_fija((n, n), 20.0, e, 90 - medio)
    y0, x0 = 100, 5
    dx = 110
    dy = -round(dx * math.tan(math.radians(medio)))
    a = modelo.propagar(malla, semilla(n, n, y0, x0), np.zeros((n, n), bool), 1e4, lambda t: campos, [])
    th = math.degrees(math.atan2(-dy, dx))
    largo = res * math.hypot(dx, dy)
    exacto = largo * (1 - e * math.cos(math.radians(th - medio))) / (20.0 * (1 - e))
    formula = (math.cos(math.radians(th - medio)) / math.cos(math.radians(medio)) - 1) / \
        (1 - e * math.cos(math.radians(th - medio)))
    assert a[y0 + dy, x0 + dx] / exacto - 1 == pytest.approx(formula, abs=0.005)


@pytest.mark.parametrize("n_vecinos", [16, 32])
@pytest.mark.parametrize("forma", ["recta", "diagonal"])
def test_una_barrera_de_una_celda_no_se_salta(forma, n_vecinos):
    n, res = 81, 10.0
    malla = modelo.Malla(np.zeros((n, n)), res, n_vecinos)
    cod = np.ones((n, n), int)
    filas, cols = np.indices((n, n))
    barrera = (cols == 50) if forma == "recta" else (filas + cols == 100)
    cod[barrera] = modelo.NO_COMBUSTIBLE
    campos, _ = uniforme(malla, cod, u10=30.0, desde=270.0)  # empuja hacia el este, contra la barrera
    a = modelo.propagar(malla, semilla(n, n, 40, 30), np.zeros((n, n), bool), 1e5, campos, [])
    detras = (cols > 50) if forma == "recta" else (filas + cols > 100)
    assert np.isfinite(a[~barrera & ~detras]).all()
    assert not np.isfinite(a[detras]).any()


def test_los_pasos_no_frenan_un_fuego_lento():
    n, res = 41, 100.0
    malla = modelo.Malla(np.zeros((n, n)), res)
    cod = np.full((n, n), 8)  # hojarasca: ~0,06 m/min con esta humedad, más de un día por celda de 100 m
    campos, (r, *_) = uniforme(malla, cod, humedad=(0.10, 0.11, 0.12, 0.6, 1.0))
    t_celda = res / r[0, 0]
    assert t_celda > 120
    fin = 12 * t_celda
    unico = modelo.propagar(malla, semilla(n, n, 20, 20), np.zeros((n, n), bool), fin, campos, [])
    horario = modelo.propagar(malla, semilla(n, n, 20, 20), np.zeros((n, n), bool), fin, campos,
                              np.arange(60, fin, 60))
    hecho = np.isfinite(unico) & (unico < fin - t_celda)
    assert np.isfinite(horario[hecho]).all()
    assert np.abs(horario[hecho] - unico[hecho]).max() < 1e-6 * fin


@pytest.mark.parametrize("antes, despues", [(1.0, 2.0), (1.0, 0.5), (1.0, 1.0), (0.3, 3.0)])
def test_el_cambio_de_condiciones_conserva_el_avance_dentro_de_la_celda(antes, despues):
    """Corredor de celdas de 100 m (las filas de arriba y abajo no arden); la velocidad cambia a los 60 min. Lo
    recorrido antes del cambio cuenta: llegada a 100 m = 60 + (100 − 60·antes)/después si no llegó antes
    (caso propuesto por el modelo de IA consultado: la versión anterior daba 60 y 200 min en vez de 80 y 140)."""
    res, n = 100.0, 8
    malla = modelo.Malla(np.zeros((3, n)), res)
    arde = np.zeros((3, n), bool)
    arde[1] = True
    cero = np.zeros((3, n))

    def campos(t):
        return np.where(arde, antes if t < 60 else despues, 0.0), cero, cero, cero, cero, cero

    a0 = np.full((3, n), np.inf)
    a0[1, 0] = 0.0
    a = modelo.propagar(malla, a0, ~arde, 2000, campos, np.arange(60, 2000, 60))
    hecho = 60 * antes  # metros recorridos al cambiar
    exacto = [res * c / antes if res * c <= hecho else 60 + (res * c - hecho) / despues for c in range(1, 4)]
    assert a[1, 1:4] == pytest.approx(exacto, rel=1e-6)


def test_celdas_quemadas_bloquean_y_semillas_parten_del_borde():
    n, res = 61, 10.0
    malla = modelo.Malla(np.zeros((n, n)), res)
    cod = np.ones((n, n), int)
    campos, _ = uniforme(malla, cod)
    cerrado = np.zeros((n, n), bool)
    cerrado[20:41, 20:41] = True  # ya quemado: no arde de nuevo ni deja pasar
    a0 = np.full((n, n), np.inf)
    a0[30, 41] = 0.0  # una sola semilla en el borde este del quemado
    a = modelo.propagar(malla, a0, cerrado, 1e5, campos, [])
    assert not np.isfinite(a[cerrado]).any()
    assert a[30, 18] > a[30, 50]  # al oeste se llega rodeando lo quemado
