"""R15: cifras de las imágenes locales; se omiten si no está data/external."""
import json
import sys
from pathlib import Path

import numpy as np
import pytest

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[2]
sys.path.insert(0, str(AQUI))
import auditoria
import cadena
import comun
import fuego
import robustez


@pytest.fixture(scope='module')
def datos_locales():
    datos = RAIZ / 'data/external'
    necesarias = ['sentinel2/sierra-oeste-2026/2026-07-24_S2C/bandas.tif',
                  'sentinel2/sierra-oeste-2026/2026-07-26_S2B/bandas.tif', 'ems-emsr900']
    if not all((datos / p).exists() for p in necesarias):
        pytest.skip('No están las escenas y EMS de data/external')
    with pytest.MonkeyPatch.context() as cambio:
        cambio.chdir(RAIZ)
        rasterizar = comun._ems_raster
        rasteres = {}
        def raster_una_vez(nombre, capas, all_touched):
            escena = comun.escena(nombre)
            clave = (tuple(escena.T), str(escena.crs), escena.shape, tuple(capas), all_touched)
            if clave not in rasteres:
                rasteres[clave] = rasterizar(nombre, capas, all_touched)
            return rasteres[clave]
        # La unión de todos los productos EMS solo depende de la malla; las fechas conservan su propia validez.
        cambio.setattr(comun, '_ems_raster', raster_una_vez)
        yield
        cadena._vaciar()


@pytest.mark.parametrize('ev,esperado', [
    ('24jul', ((167040, 26360, 42307, 2931.2, '9/9'),
               (166885, 20488, 42462, 91.8, '9/9'), (186524, 31649, 22823, 141.4, '9/9'))),
    ('26jul', ((368138, 28835, 86470, 2773.1, '18/22'),
               (367478, 18267, 87130, 47.8, '18/22'), (417678, 65036, 36930, 61.2, '18/22'))),
])
def test_filas_png_y_llamas_recalculadas_sin_json(datos_locales, ev, esperado):
    # R15-R05-I8: recalcula píxeles, hectáreas y llamas del resumen sin confiar en los resultados guardados.
    c = comun.contexto(ev, 'png')
    q, cierre, f = auditoria.escenario1_independiente(c)
    for (quemado, fuego_), valores in zip(((c.quemado, c.fuego), (q, f), (cierre, f)), esperado):
        cuenta = auditoria.contar(c, quemado, fuego_)
        assert tuple(cuenta[k] for k in ('tp', 'fp', 'fn', 'fp_fuera_ha', 'llamas')) == valores
    # La implementación de la cadena debe producir exactamente las máscaras independientes.
    qc, fc, _ = cadena.ejecutar(c, cadena.lista(cadena.CADENAS[1]))
    assert np.array_equal(qc, cierre) and np.array_equal(fc, f)


def test_umbral_semilla_es_fragil_en_los_datos(datos_locales, monkeypatch):
    # R15-R05-I9: bajar 0,30 a 0,24 pierde llamas; subir a 0,36 aumenta el falso fuego medido.
    c = comun.contexto('26jul', 'png60')
    nominal = c.fuego & ~fuego.f_semilla_255(c)
    with monkeypatch.context() as cambio:
        cambio.setattr(fuego, 'B8A_255', .24)
        bajo = c.fuego & ~fuego.f_semilla_255(c)
    t = comun.verdad('26jul', 3)
    assert comun.r09_ref.hotspot_metrics(bajo, t)[40]['recall'] < comun.r09_ref.hotspot_metrics(nominal, t)[40]['recall']
    c = comun.contexto('24jul', 'png')
    fuera = comun.fuera_de_ems(c.escena, k=c.k)
    nominal = auditoria.fuego_independiente(c, .30)
    alto = auditoria.fuego_independiente(c, .36)
    assert int((alto & fuera).sum()) > int((nominal & fuera).sum()) + 10


def test_tablas_y_cifras_del_resumen_salen_de_los_resultados():
    # R15-R05-I10: traza resumen y tablas a las medidas; las pruebas de arriba contrastan el cálculo real.
    import tablas
    documento = RAIZ / 'research/teledeteccion/falsos-positivos.md'
    for bloque in tablas.generate_tables().values():
        assert bloque in documento.read_text()
    r = json.loads((AQUI / 'resultados_cadena.json').read_text())
    for ev, area, llamas in (('24jul', 91.8, '9/9'), ('26jul', 47.8, '18/22')):
        fila = r['cadenas']['1']['resultados'][ev]['png']['filtros_de_fp']
        assert fila['quemado']['fp_fuera_ha'] == area
        assert fila['fuego']['llamas_40m'] == llamas


def test_porcentajes_y_controles_del_resumen_se_recalculan():
    # R15-R05-I11: los porcentajes se derivan de hectáreas, y los seis controles se suman por escena.
    r = json.loads((AQUI / 'resultados_cadena.json').read_text())
    esperados = {'dominio': {'contexto': (49, 46), 'suelo': (35, 28), 'oscuras': (10, 21)},
                 'fuera': {'suelo': (72, 65), 'cicatriz': (27, 18)}}
    for zona, familias in esperados.items():
        for familia, esperado in familias.items():
            calculado = []
            for ev in ('24jul', '26jul'):
                cat = r['catalogo'][ev]['bandas']['quemado'][zona]
                area = sum(a for nombre, a in cat['ha'].items() if nombre.startswith(familia + '.'))
                calculado.append(round(100 * area / cat['total_ha']))
            assert tuple(calculado) == esperado
    totales = r['fuego_sin_incendio_total']
    assert len(totales['escenas']) == 6
    assert totales['png']['ingenuo']['px'] == 415
    assert totales['png']['escenario_1']['px'] == 22
    assert totales['bandas']['ingenuo']['px'] == 28
    for entrada in ('bandas', 'png', 'jpg90', 'png60', 'jpg60'):
        for cadena_, total in totales[entrada].items():
            assert sum(escena[entrada][cadena_]['px'] for escena in r['fuego_sin_incendio'].values()) == total['px']
    tiempos = json.loads((AQUI / 'resultados_robustez.json').read_text())['tiempo_escenario_2']['total']['24 jul png (20 m)']
    base = sum(tiempos[k] for k in ('leer_png_s', 'invertir_detectar_y_filtrar_s', 'previa_a_su_malla_s',
                                   'leer_previa_y_worldcover_s'))
    assert round(base + tiempos['r07_una_escena_s'], 2) == 7.83
    assert round(base + tiempos['r07_biblioteca_s'], 2) == 9.67
