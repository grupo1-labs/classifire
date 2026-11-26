"""Casos adversariales R15: límites radiométricos, geométricos y circulares."""

import numpy as np
import pytest
from scipy import ndimage as ndi

from metodo import analizar_campos, analizar_rgb, estimar_pluma, media_circular, recta_despejada
from dinamica import correlacion_fase
from test_metodo import sintetica


@pytest.mark.parametrize("caso", ["constante", "no_finitos", "sin_muestra"])
def test_recta_respeta_el_ajuste_de_r05(caso):
    # R15-R06-H1: la defensa antigua evita las correcciones de R05 en casos degenerados.
    rojo = np.full((40, 40), 0.2)
    azul = np.tile(np.linspace(0.1, 0.5, 40), (40, 1))
    validos = np.ones(rojo.shape, bool)
    if caso == "no_finitos":
        rojo = np.tile(np.linspace(0.1, 0.5, 40), (40, 1))
        azul = 0.03 + 0.5 * rojo
        rojo[0, 0] = np.nan
        azul[4, 4] = np.inf
    elif caso == "sin_muestra":
        validos[:] = False
    a, m = recta_despejada({"B04": rojo, "B02": azul}, validos, paso=1)
    if caso == "sin_muestra":
        assert np.isnan(a) and m == 0
    elif caso == "constante":
        assert (a, m) == pytest.approx((np.percentile(azul, 20), 0))
    else:
        assert (a, m) == pytest.approx((0.03, 0.5), abs=0.01)


def test_el_cierre_no_devuelve_nubes_como_humo():
    # R15-R06-H2: el cierre rellena agujeros excluidos y devuelve nube dentro de humo.
    campo, fuego = sintetica(90)
    nubes = np.zeros(campo.shape, bool)
    nubes[149:152, 197:200] = True
    resultado = analizar_campos(campo, fuego, nubes, minimo=100)
    assert resultado["plumas"]
    assert not (resultado["mascara"] & nubes).any()


def test_un_no_finito_no_contamina_la_pluma():
    # R15-R06-H2: los huecos sin dato no deben entrar en pesos ni gradientes.
    campo, fuego = sintetica(90)
    campo[150, 198] = np.nan
    campo[149, 197] = np.inf
    resultado = analizar_campos(campo, fuego, np.zeros(campo.shape, bool), minimo=100)
    assert resultado["plumas"]
    assert not (resultado["mascara"] & ~np.isfinite(campo)).any()
    assert np.isfinite(resultado["consenso_grados"])
    assert np.isfinite(resultado["plumas"][0]["tensor_grados"])


@pytest.mark.parametrize("forma", [(101, 103), (103, 101), (102, 103), (103, 102)])
def test_la_mascara_restituye_los_bordes_del_recorte(forma):
    # R15-R06-H3: muestrear desde medio paso puede dejar una fila o columna sin ampliar.
    tc = np.full((*forma, 3), 80, dtype=np.uint8)
    swir = np.full_like(tc, 80)
    resultado = analizar_rgb(tc, swir, forzar_relativo=True, maximo=40)
    assert resultado["mascara_nativa"].shape == forma


def test_plumas_opuestas_no_inventan_un_consenso():
    # R15-R06-H4: una resultante nula no tiene dirección circular definida.
    angulo, resultante = media_circular([0, 180], [1, 1])
    assert resultante < 1e-12
    assert angulo is None


@pytest.mark.parametrize("valor", [0.0, 0.2])
def test_sin_textura_no_hay_desplazamiento(valor):
    # R15-R06-H5: una correlación plana no contiene un pico de movimiento.
    campo = np.full((40, 40), valor)
    assert correlacion_fase(campo, campo, maximo=12) == []


def test_tramos_sin_intervalo_no_dividen_por_cero():
    # R15-R06-H6: un mismo radio puede dejar vacíos los intervalos de percentiles.
    filas, columnas = np.indices((141, 141))
    mascara = ((filas - 70) ** 2 + (columnas - 70) ** 2 == 65 ** 2) & (columnas > 70)
    fuego = np.zeros_like(mascara)
    fuego[70, 70] = True
    pluma = estimar_pluma(mascara.astype(float), mascara, fuego)
    assert pluma is not None and np.isfinite(pluma["rumbo_grados"])
    assert pluma["rumbo_cerca_lejos_grados"] == [None, None]
    assert pluma["curvatura_grados"] is None


def test_el_estudio_no_necesita_pytest_para_calcular():
    # R15-R06-H7: el comando documentado falla al importar una función desde las pruebas.
    from pathlib import Path
    import subprocess
    import sys

    carpeta = Path(__file__).resolve().parent
    codigo = (
        "import sys; sys.modules['pytest'] = None; "
        "import estudio; estudio.sinteticas_y_cuentas()"
    )
    proceso = subprocess.run([sys.executable, "-c", codigo], cwd=carpeta, capture_output=True, text=True)
    assert proceso.returncode == 0, proceso.stderr


def test_el_cono_documenta_que_se_compara_con_el_vector():
    # R15-R06-H8: el máximo entre todos los pares no es el cono calculado del 26 oeste.
    from pathlib import Path
    import json

    carpeta = Path(__file__).resolve().parent
    resultados = json.loads((carpeta / "resultados.json").read_text())
    pluma = resultados["escenas"]["26jul"]["plumas"][0]
    distancia = lambda a, b: abs((a - b + 180) % 360 - 180)
    entre_ejes = distancia(pluma["pca_grados"], pluma["tensor_grados"])
    assert entre_ejes > 120 and pluma["incertidumbre_grados"] < 80
    texto = (carpeta.parents[1] / "teledeteccion/humo-y-viento.md").read_text()
    assert "respecto al vector frente–centro" in texto
    assert "el mayor desacuerdo circular entre los tres estimadores" not in texto


def test_subventanas_sin_picos_rechazan_la_velocidad(monkeypatch):
    # R15-R06-H5: una ventana sin textura no puede contar como pico coincidente.
    import json
    import dinamica

    llamadas = 0

    def picos_parciales(*args, **kwargs):
        nonlocal llamadas
        llamadas += 1
        return [{"dx_px": 10, "dy_px": 20, "pico": 0.1}] if llamadas <= 27 else []

    monkeypatch.setattr(dinamica, "correlacion_fase", picos_parciales)
    monkeypatch.setattr(dinamica.ndi, "gaussian_filter", lambda campo, *a, **k: campo)
    campo = np.ones((1500, 1100), np.float32)
    actual = {"B02": campo * 0.3, "B12": campo * 0.2, "HOT": campo * 0.15}
    previa = {"B02": campo * 0.1, "B12": campo * 0.2, "HOT": campo * 0.01}
    resultado, validacion = dinamica.medir_par(actual, actual, previa)
    assert not validacion["aceptado"]
    assert validacion["primero_coincidente"] == 0
    json.dumps(validacion, allow_nan=False)


@pytest.mark.parametrize("desplazamiento,altura", [((0, 0), 0), ((28.7, 6.8), 2000)])
def test_viento_en_calma_no_tiene_rumbo(desplazamiento, altura):
    # R15-R06-H4: el vector nulo, también tras restar paralaje, no define un rumbo.
    from metodo import velocidad_corregida

    velocidad = velocidad_corregida(desplazamiento, altura)
    assert velocidad["kmh"] == pytest.approx(0, abs=1e-12)
    assert velocidad["rumbo_grados"] is None


@pytest.mark.parametrize("tipo", [np.uint8, np.uint16])
def test_diferencia_no_desborda_con_enteros_sin_signo(tipo):
    # R15-R06-H11: restar ángulos sin convertir enteros sin signo desborda antes del módulo.
    from metodo import diferencia

    assert diferencia(tipo(10), tipo(200)) == 170


@pytest.mark.parametrize("tipo", [np.uint8, np.uint16])
def test_rumbo_no_invierte_el_sur_con_enteros_sin_signo(tipo):
    # R15-R06-H11: negar una fila sin signo la convierte en positiva y confunde sur con norte.
    from metodo import rumbo

    assert rumbo(tipo(0), tipo(1)) == 180
