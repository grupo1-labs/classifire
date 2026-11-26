"""Las regresiones de la revisión R15-R04 que miran el modelo, tal cual las dejó R15.

Vienen de `research/prototipos/r4-propagacion/test_revision.py` y de `test_cifras_locales.py`. Las de la
siembra, del forzamiento por pasos y del viento las cubre `test_simulation.py` sobre la función de la app. Las
demás de R15 miran la calibración, la probabilidad o el texto de la investigación, que no se portan.
"""

import numpy as np
import pytest

from wildfire.spread import modelo

HUMEDAD = (0.04, 0.05, 0.06, 0.30, 0.75)


def test_tabla_de_una_zona_sin_combustible():
    # R15-R04-H4: una zona formada solo por agua no tiene modelos combustibles.
    tabla = modelo.tabla_rothermel([0], HUMEDAD)
    cero = np.zeros((3, 3))
    campos = modelo.frente(tabla, cero.astype(int), cero, cero, cero, cero, 0.4)
    assert np.isfinite(campos).all()
    assert not np.any(campos[0])
    assert all(not np.any(a) for a in modelo.intensidad(tabla, cero.astype(int), cero))


def test_combustible_completamente_seco_conserva_el_calor_de_ignicion():
    # R15-R04-H5: Q_ig vale 250 Btu/lb a humedad cero, no cero.
    seco = modelo.rothermel([1], 0, 0, 0, 0, 0)["r0"][0]
    limite = modelo.rothermel([1], 1e-10, 1e-10, 1e-10, 1e-10, 1e-10)["r0"][0]
    assert seco == pytest.approx(limite, rel=1e-7)
    assert seco > 0


def test_un_paso_sin_propagacion_no_cancela_los_siguientes():
    # R15-R04-H6: una hora con velocidad cero no extingue para siempre las semillas.
    forma = (5, 5)
    malla = modelo.Malla(np.zeros(forma), 100)
    llegada = np.full(forma, np.inf)
    llegada[2, 2] = 0
    cero = np.zeros(forma)

    def campos(t):
        return (np.full(forma, 0 if t < 60 else 2.0), cero, cero, cero, cero, cero)

    salida = modelo.propagar(malla, llegada, np.zeros(forma, bool), 150, campos, [60, 120])
    assert salida[2, 3] == pytest.approx(110)


@pytest.mark.parametrize("codigo", [4, 5, 7, 10])
def test_matorral_y_sotobosque_reciben_humedad_lenosa(codigo):
    # R15-R04-H9: la tabla 8a del USFS sitúa la carga viva de estos modelos en el leñoso.
    tabla = modelo.TABLA[codigo]
    assert tabla[6] == 0 and tabla[7] > 0
    seco = modelo.rothermel([codigo], 0.04, 0.05, 0.06, 0.30, 0.30)["r0"]
    humedo = modelo.rothermel([codigo], 0.04, 0.05, 0.06, 0.30, 0.75)["r0"]
    otra_herbacea = modelo.rothermel([codigo], 0.04, 0.05, 0.06, 0.90, 0.75)["r0"]
    assert humedo == pytest.approx(otra_herbacea)
    assert np.all(humedo < seco)


def test_la_memoria_conserva_la_posicion_en_una_arista_heterogenea():
    # R15-R04-H14: fracción del tiempo total de una arista no equivale a distancia recorrida.
    forma = (3, 5)
    malla = modelo.Malla(np.zeros(forma), 100)
    cerrado = np.ones(forma, bool)
    cerrado[1] = False
    llegada = np.full(forma, np.inf)
    llegada[1, 0] = 0
    cero = np.zeros(forma)

    def campos(t):
        velocidad = np.zeros(forma)
        velocidad[1] = 2 if t < 60 else 1
        velocidad[1, 0] = 1 if t < 60 else 2
        return velocidad, cero, cero, cero, cero, cero

    salida = modelo.propagar(malla, llegada, cerrado, 120, campos, [60])
    # Primeros 50 m a 1 m/min, otros 20 m a 2; tras el cambio quedan 30 m a 1.
    assert salida[1, 1] == pytest.approx(90, abs=1e-4)


def test_subdividir_el_tiempo_no_cambia_un_campo_heterogeneo_fijo():
    # R15-R04-H14: conservar posición por tramos mantiene la invariancia con condiciones constantes.
    forma = (25, 25)
    malla = modelo.Malla(np.zeros(forma), 100)
    filas, columnas = np.indices(forma)
    velocidad = 1 + ((filas + columnas) % 5).astype(float)
    cero = np.zeros(forma)

    def campos(t):
        return velocidad, cero, cero, cero, cero, cero

    inicial = np.full(forma, np.inf)
    inicial[12, 12] = 0
    cerrado = np.zeros(forma, bool)
    unico = modelo.propagar(malla, inicial, cerrado, 600, campos, [])
    horario = modelo.propagar(malla, inicial, cerrado, 600, campos, np.arange(60, 600, 60))
    finitas = np.isfinite(unico)
    assert np.array_equal(finitas, np.isfinite(horario))
    assert horario[finitas] == pytest.approx(unico[finitas], rel=1e-6, abs=1e-4)


@pytest.mark.parametrize("desde, este, norte", [(0, 0, -1), (90, -1, 0), (180, 0, 1), (270, 1, 0)])
def test_la_cabeza_va_hacia_donde_sopla_el_viento(desde, este, norte):
    # R15-R04-control: la dirección meteorológica dice de dónde viene el viento.
    tabla = modelo.tabla_rothermel([1], HUMEDAD)
    _, excentricidad, bx, by, *_ = modelo.frente(
        tabla, np.array([1]), np.array([20]), np.array([desde]), np.zeros(1), np.zeros(1), 0.4
    )
    assert bx[0] == pytest.approx(este * excentricidad[0], abs=1e-12)
    assert by[0] == pytest.approx(norte * excentricidad[0], abs=1e-12)


def test_byram_convierte_btu_pies_y_segundos_a_kw_y_metros():
    # R15-R04-H12: el código sí incluye los factores imperiales que faltaban en el texto.
    intensidad, llama = modelo.intensidad(
        {"ir": np.array([60.0]), "tres": np.array([2.0])}, np.array([0]), np.array([0.3048])
    )
    assert intensidad[0] == pytest.approx(2 * 1.05505585262 / 0.3048, rel=1e-4)
    assert llama[0] == pytest.approx(0.3048 * 0.45 * 2**0.46, rel=0.001)
