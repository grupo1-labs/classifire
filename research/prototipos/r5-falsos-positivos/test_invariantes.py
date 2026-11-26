"""R15: invariantes de la propuesta de F0 y de los cambios c5767b0/96182be."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from rasterio.transform import Affine

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import cadena
import cicatriz
import comun
import contexto
import fuego
import humo
import oscuras
import robustez
import suelo
import zona_gris


def contexto_sintetico():
    generador = np.random.default_rng(15)
    forma = (64, 64)
    bandas = {b: generador.uniform(.05, .3, forma).astype('float32') for b in
              ('B02', 'B03', 'B04', 'B08', 'B8A', 'B11', 'B12')}
    bandas['B12'][25:30, 25:30] = .9
    bandas['B8A'][25:30, 25:30] = .15
    sat = bandas['B12'] >= .79
    validos = np.ones(forma, bool)
    rgb = np.full(forma + (3,), 100, np.uint8)
    nombre = comun.EVENTOS['24jul'][0]
    return SimpleNamespace(b=bandas, r=bandas, valid=validos, shape=forma, k=1,
                           T=Affine(20, 0, 0, 0, -20, 1280), crs='EPSG:32630', clave='24jul', escena=nombre,
                           nombre=nombre, zona='sierra-oeste-2026', entrada='png', scl=np.full(forma, 4, np.uint8),
                           extra=SimpleNamespace(b12_255=sat, tc=rgb, swir=rgb),
                           quemado=comun.quemado_nbr(bandas), fuego=comun.fuego_benchmark(bandas, sat))


def test_ningun_filtro_ni_cadena_lee_ems(monkeypatch):
    # R15-R05-I1: EMS solo evalúa; se prohíbe su lectura durante todos los filtros y cadenas.
    c = contexto_sintetico()
    def prohibido(*a, **k):
        pytest.fail('Un filtro ha intentado leer la verdad de EMS')
    auxiliares = SimpleNamespace(mdt=np.zeros(c.shape), worldcover=np.full(c.shape, 10),
                                 sol={c.escena.split('/')[1]: {'azimut': 135, 'elevacion': 65}})
    modulos = (comun, fuego, suelo, cicatriz, oscuras, humo, contexto, cadena)
    for modulo in modulos:
        for nombre in ('verdad', 'quemado_ems', 'fuera_de_ems', '_ems_raster', 'borde', 'sin_quemar', 'seguros'):
            if hasattr(modulo, nombre):
                monkeypatch.setattr(modulo, nombre, prohibido)
        for nombre in ('escena', 'previa'):
            if hasattr(modulo, nombre):
                monkeypatch.setattr(modulo, nombre, lambda *a: c)
        if hasattr(modulo, 'aux'):
            monkeypatch.setattr(modulo, 'aux', lambda *a: auxiliares)
    monkeypatch.setattr(comun.r09_ref, 'ems_layer', prohibido)
    monkeypatch.setattr(comun.r09_ref, 'ems_ground_truth', prohibido)
    for modulo in (fuego, suelo, cicatriz, oscuras, humo, contexto):
        for paso in modulo.FILTROS:
            resultado = paso['f'](c)
            assert resultado.shape == c.shape, (modulo.__name__, paso['nombre'])
    for cad in cadena.CADENAS.values():
        q, f, _ = cadena.ejecutar(c, cadena.lista(cad))
        assert q.dtype == f.dtype == bool
    oscuras._sombra.cache_clear()


@pytest.mark.parametrize('b8a,conserva', [(.29, True), (.30, True), (.31, False)])
def test_semilla_saturada_respeta_el_umbral_b8a(b8a, conserva):
    # R15-R05-I2: saturar B12 no basta para sembrar sobre un tejado claro en B8A.
    c = contexto_sintetico()
    for b in c.b.values():
        b[:] = .1
    c.b['B12'][25:27, 25:27] = .79
    c.b['B8A'][25:27, 25:27] = b8a
    c.extra.b12_255[:] = False
    c.extra.b12_255[25:27, 25:27] = True
    c.fuego = comun.fuego_benchmark(c.b, c.extra.b12_255)
    assert (c.fuego & ~fuego.f_semilla_255(c)).any() == conserva


def test_destello_quita_el_componente_y_conserva_otro():
    # R15-R05-I3: el destello elimina el componente alcanzado, sin borrar fuego independiente.
    c = contexto_sintetico()
    c.fuego[:] = False
    c.fuego[20:23, 20:23] = True
    c.fuego[45:48, 45:48] = True
    c.b['B02'][18, 18] = 1
    quitado = fuego.f_destello(c)
    assert quitado[20:23, 20:23].all() and not quitado[45:48, 45:48].any()


def test_pureza_se_aplica_antes_de_agregar_y_admite_ausencia():
    # R15-R05-I4: regresión de c5767b0; media de purezas y extremos de área no se pueden mezclar.
    filas = [{'quemado': {'quitado': a}, 'validacion_en_el_dominio': {'quitado': {'quemado': {'frac_m0': p}}}}
             for a, p in ((10, .9), (20, .2), (10, None), (0, None))]
    assert [zona_gris.corregir_por_caso(f, 'quitado') for f in filas] == [9., 4., None, 0.]
    assert zona_gris._rango([zona_gris.corregir_por_caso(f, 'quitado') for f in filas[:2]]) == [4., 9.]


def test_m0_se_excluye_solo_de_las_entradas_de_clasificacion():
    # R15-R05-I5: regresión de c5767b0; M0 no puede ser entrada y respuesta de calibración.
    rutas = [Path(p) / 'capa.json' for p in ('AOI03_DEL_M0', 'AOI03_DEL_M1', 'AOI02_DEL_M0')]
    assert zona_gris._sin_m0(rutas) == rutas[1:]
    assert zona_gris.GRUPO['senal_lejos_de_ems'] == 'dudoso'


def test_criterio_de_bases_y_piezas_y_autocomprobaciones():
    # R15-R05-I6: las dos pasadas anteriores quedan cubiertas por regresiones ejecutables.
    cadena._autocomprobacion()
    robustez._autocomprobacion()
    zona_gris._autocomprobacion()
    cadena.comprobar_criterio(json.loads((AQUI / 'resultados_cadena.json').read_text()))


def test_escala_supuesta_no_cambia_la_malla_de_evaluacion():
    # R15-R05-I7: el error de escala pertenece al filtro, no debe mover la verdad.
    c = contexto_sintetico()
    escalado = robustez.con_escala(c, 60)
    assert c.T.a == 20 and escalado.T.a == 60 and escalado.k == 3
    assert escalado.valid is c.valid and escalado.fuego is c.fuego
    assert robustez.efectivos(20, 60)['cercania_km'] == 15


def test_descripcion_del_destello_declara_holgura_cuadrada():
    # R15-R05-H7: la diagonal alcanza 56,6 m a 20 m/px; «a ≤40 m» sin matiz era falso.
    c = contexto_sintetico()
    c.fuego[:] = False
    c.fuego[20, 20] = True
    c.b['B02'][18, 18] = 1
    assert fuego.f_destello(c)[20, 20]
    assert np.hypot(2, 2) * 20 > 40
    assert 'cuadrada' in fuego.f_destello.__doc__


def test_un_por_ciento_de_aciertos_acota_el_aumento_de_omision():
    # R15-R05-H9: quitar el 1 % de los aciertos no equivale a un punto de OE salvo con recall inicial del 100 %.
    referencia, aciertos, retirados = 1000, 800, 8
    assert retirados / aciertos == .01
    assert 100 * retirados / referencia == .8
    assert 'como máximo 1 punto de OE' in cadena.CRITERIO
