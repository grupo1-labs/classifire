"""Revisión R15: límites del método y contraste independiente con los datos de R02."""

import json
import math
from datetime import datetime
from pathlib import Path

import numpy as np
import pytest

import velocidad as V

RAIZ = Path(__file__).resolve().parents[3]
INFORME = RAIZ / "research/teledeteccion/velocidad-propagacion.md"
RESULTADOS = Path(__file__).with_name("resultados.json")


def datos_locales(monkeypatch):
    escenas = RAIZ / "data/external/sentinel2/sierra-oeste-2026"
    ems = RAIZ / "data/external/ems-emsr900"
    if not all((escenas / escena / "bandas.tif").exists() for escena in (V.T1, V.T2)):
        pytest.skip("Faltan las dos escenas locales")
    monkeypatch.setattr(V, "ESCENAS", escenas)
    monkeypatch.setattr(V, "EMS", ems)


def test_resumen_distingue_tramos_totales_y_tramos_mostrados():
    # R15-R02-H1: el resumen confunde los 10 tramos de la tabla con los 33 del bootstrap.
    resultado = json.loads(RESULTADOS.read_text())
    ataque = resultado["umbrales"]["0.5"]["vegetacion"]
    assert ataque["ajuste"]["tramos"] == 33
    assert len(ataque["tramos"]) == 10
    assert "594 puntos en 33 tramos" in INFORME.read_text()


def test_resumen_da_la_norma_del_corregistro():
    # R15-R02-H1: 0,06 px es dx; la distancia total es sqrt(dx²+dy²) = 0,072 px.
    registro = json.loads(RESULTADOS.read_text())["corregistro"]
    norma = math.hypot(registro["dx"], registro["dy"])
    assert norma == pytest.approx(0.072111, abs=1e-6)
    assert f"cuadran a {norma:.2f} px".replace(".", ",") in INFORME.read_text()


def test_descarta_un_cruce_fuera_del_limite_de_avance():
    # R15-R02-H2: el límite debe aplicarse al cruce exterior, no solo al inicio de la llama.
    primero = np.clip(0.5 - V.S, 0, 1)
    segundo = np.where((V.S > 10) & (V.S < 13.5), 1.0, 0.0)
    assert np.isnan(V.desplazamientos(primero[None], segundo[None], 0.5, delante=12)[0])


def test_normales_uint8_coinciden_con_la_mascara_booleana():
    # R15-R02-H3: ~uint8 complementa bits y destruye la distancia exterior de la máscara.
    filas, columnas = np.mgrid[:51, :51]
    mascara = (filas - 25) ** 2 + (columnas - 25) ** 2 <= 100
    esperadas = V.normales(mascara)
    for tipo in (np.uint8, np.int16):
        for obtenido, esperado in zip(V.normales(mascara.astype(tipo)), esperadas):
            np.testing.assert_allclose(obtenido, esperado)


def test_corregistro_sin_ventanas_no_inventa_un_desfase():
    # R15-R02-H4: sin ventanas válidas se devolvían NaN que contaminaban las velocidades.
    imagen = np.zeros((128, 128), np.float32)
    with pytest.raises(ValueError, match="ventanas"):
        V.corregistro(imagen, imagen, np.zeros_like(imagen, bool))


def test_un_objeto_a_menos_de_60_m_en_diagonal_no_es_aislado():
    # R15-R02-H5: dilatar con una cruz usa Manhattan, aunque la separación se da en metros euclídeos.
    anterior = np.zeros((12, 12), bool)
    siguiente = anterior.copy()
    anterior[4, 4] = siguiente[6, 6] = True
    assert V.objetos_aislados(siguiente, anterior, np.zeros((12, 12)), anterior) == []


def test_sin_fuego_anterior_la_distancia_no_es_a_un_origen_ficticio():
    # R15-R02-H5: distance_transform_edt sin ceros mide hasta un fondo implícito, no hasta fuego.
    anterior = np.zeros((12, 12), bool)
    siguiente = anterior.copy()
    siguiente[6, 6] = True
    objetos = V.objetos_aislados(siguiente, anterior, np.zeros((12, 12)), anterior)
    assert len(objetos) == 1 and math.isinf(objetos[0]["dist_m"])


def test_un_subconjunto_ems_usa_sus_horas(monkeypatch, tmp_path):
    # R15-R02-H6: al seleccionar M2–M3 se usaban las horas de M0–M1.
    for indice, nombre in enumerate(("AOI03_DEL_M2", "AOI03_DEL_M3")):
        carpeta = tmp_path / nombre
        carpeta.mkdir()
        este = -4.499 + indice * 0.001
        geometria = {"type": "Polygon", "coordinates": [[[-4.5, 40.3], [este, 40.3],
                       [este, 40.301], [-4.5, 40.301], [-4.5, 40.3]]]}
        (carpeta / "prueba_observedEventA_v1.json").write_text(json.dumps({"features": [{"geometry": geometria}]}))
    monkeypatch.setattr(V, "EMS", tmp_path)
    resultado = V.crecimiento_ems(("AOI03_DEL_M2", "AOI03_DEL_M3"))[0]
    horas = (datetime.fromisoformat(V.HORAS_EMS[3]) - datetime.fromisoformat(V.HORAS_EMS[2])).total_seconds() / 3600
    assert resultado["horas"] == round(horas, 2)
    assert resultado["m_min_max"] == pytest.approx(resultado["dist_max_m"] / (horas * 60))


def test_mediana_e_intervalo_independientes_del_borde_real(monkeypatch):
    # R15-R02-H1: reproduce los 594 cruces y el bootstrap por 33 tramos, sin usar desplazamientos ni mediana_ic.
    datos_locales(monkeypatch)
    primero, segundo = V.leer(V.T1), V.leer(V.T2)
    guardado = json.loads(RESULTADOS.read_text())
    registro = guardado["corregistro"]
    valido = primero["valido"] & segundo["valido"]
    puntos, nr, nc, clases = V.puntos_frente(V.fuego(primero) & valido, primero, valido)
    perfiles = (V.muestrear(primero["B12"], puntos, nr, nc),
                V.muestrear(segundo["B12"], puntos, nr, nc, desfase=(registro["dy"], registro["dx"])))
    etiquetas = V.tramos(puntos, valido.shape)
    avances, grupos = [], []
    for indice in np.flatnonzero(clases == "vegetacion"):
        posiciones = []
        for paso, perfil in enumerate((perfiles[0][indice], perfiles[1][indice])):
            alto = perfil >= 0.5
            cruces = np.flatnonzero(alto[:-1] & ~alto[1:])
            comienzos = np.flatnonzero(alto & ~np.r_[False, alto[:-1]])
            if paso == 0:
                inicio = np.searchsorted(V.S, 0)
                anteriores = np.flatnonzero(alto[:inicio + 1])
                if not anteriores.size:
                    break
                candidato = cruces[cruces >= anteriores[-1]]
            else:
                inicio = np.searchsorted(V.S, posiciones[0] - 4)
                bandas = comienzos[comienzos >= inicio]
                if alto[inicio]:
                    comienzo = inicio
                elif bandas.size and V.S[bandas[0]] <= posiciones[0] + 12:
                    comienzo = bandas[0]
                else:
                    break
                candidato = cruces[cruces >= comienzo]
            if not candidato.size:
                break
            j = candidato[0]
            posicion = np.interp(0.5, [perfil[j + 1], perfil[j]], [V.S[j + 1], V.S[j]])
            if paso == 0 and abs(posicion) > 3:
                break
            posiciones.append(posicion)
        if len(posiciones) == 2 and -4 <= posiciones[1] - posiciones[0] <= 12:
            avances.append(posiciones[1] - posiciones[0])
            grupos.append(etiquetas[indice])
    avances, grupos = np.array(avances), np.array(grupos)
    assert len(avances) == 594
    assert np.unique(grupos).size == 33
    generador = np.random.default_rng(0)
    bloques = [avances[grupos == grupo] for grupo in np.unique(grupos)]
    replicas = [np.median(np.concatenate([bloques[i] for i in generador.integers(0, len(bloques), len(bloques))]))
                for _ in range(500)]
    esperado = guardado["umbrales"]["0.5"]["vegetacion"]
    assert np.median(avances) == pytest.approx(esperado["mediana_px"], abs=2e-7)
    np.testing.assert_allclose(np.percentile(replicas, [2.5, 97.5]), esperado["ic95_px"], atol=2e-7)
    assert esperado["mediana_m_min"] == pytest.approx(np.median(avances) * 20 * 60 / V.tiempos()["MGRS-30TUK"], abs=1e-6)
    assert V.tiempos()["MGRS-30TUK"] == pytest.approx(614.123)
    assert {tipo: int(np.sum(clases == tipo)) for tipo in np.unique(clases)} == {
        "vegetacion": 648, "agua": 36, "quemado": 1056, "otro": 269}
    for umbral in V.UMBRALES:
        medidos = V.desplazamientos(*perfiles, umbral)
        for tipo in ("vegetacion", "agua"):
            muestra = medidos[(clases == tipo) & np.isfinite(medidos)]
            referencia = guardado["umbrales"][str(umbral)][tipo]
            assert len(muestra) == referencia["n"]
            assert np.median(muestra) == pytest.approx(referencia["mediana_px"])
            np.testing.assert_allclose(np.percentile(muestra, [10, 90]),
                                       [referencia["p10_px"], referencia["p90_px"]])


def test_control_de_cicatriz_no_conserva_cruces_fuera_de_rango(monkeypatch):
    # R15-R02-H2: seis cruces de cicatriz excedían el límite; el control válido queda en 8.098.
    from scipy import ndimage as ndi
    datos_locales(monkeypatch)
    primero, segundo = V.leer(V.T1), V.leer(V.T2)
    guardado = json.loads(RESULTADOS.read_text())
    registro = guardado["corregistro"]
    valido = primero["valido"] & segundo["valido"]
    lejos = ~ndi.binary_dilation(V.fuego(primero) | V.fuego(segundo), iterations=10) & valido
    avances, _ = V.control_cicatriz(primero, segundo, lejos, (registro["dy"], registro["dx"]))
    assert len(avances) == guardado["control_cicatriz"]["n"] == 8098
    assert np.median(avances) == pytest.approx(guardado["control_cicatriz"]["mediana_px"])
    assert np.max(avances) <= 12 and np.min(avances) >= -4


def test_bootstrap_conserva_juntos_los_puntos_de_un_tramo():
    # R15-R02-H1: duplicar todos los puntos de cada bloque no debe estrechar artificialmente el intervalo.
    valores, grupos = np.array([-1., 0., 0.2, 2.]), np.arange(4)
    mediana, intervalo = V.mediana_ic(valores, grupos)
    repetida, intervalo_repetido = V.mediana_ic(np.repeat(valores, 20), np.repeat(grupos, 20))
    assert repetida == mediana
    assert intervalo_repetido == intervalo


def test_cifras_diarias_ems_y_superficie_fuera_de_s2b():
    # R15-R02-C1: reproduce M0–M4 sin union_all ni crecimiento_ems, y separa la malla EMS de la de Sentinel-2.
    import rasterio
    import shapely
    from pyproj import Transformer
    from rasterio.features import rasterize
    from rasterio.transform import from_origin
    from scipy import ndimage as ndi

    carpeta = RAIZ / "data/external/ems-emsr900"
    rutas = [next((carpeta / f"AOI03_DEL_M{i}").glob("*observedEventA_v1.json"), None) for i in range(5)]
    banda = RAIZ / f"data/external/sentinel2/sierra-oeste-2026/{V.T1}/bandas.tif"
    if any(ruta is None for ruta in rutas) or not banda.exists():
        pytest.skip("Faltan AOI03 M0–M4 o la escena S2B")
    proyeccion = Transformer.from_crs("OGC:CRS84", "EPSG:32630", always_xy=True)
    capas = [shapely.transform(shapely.from_geojson(ruta.read_text()),
             lambda xy: np.column_stack(proyeccion.transform(xy[:, 0], xy[:, 1]))) for ruta in rutas]
    limites = np.array([capa.bounds for capa in capas])
    oeste, sur = limites[:, :2].min(axis=0)
    este, norte = limites[:, 2:].max(axis=0)
    transformacion = from_origin(math.floor(oeste) - 100, math.ceil(norte) + 100, 20, 20)
    forma = (int((norte - sur) / 20) + 10, int((este - oeste) / 20) + 10)
    mascaras = [rasterize([capa], forma, transform=transformacion, dtype="uint8").astype(bool) for capa in capas]
    guardados = json.loads(RESULTADOS.read_text())["ems"]
    for indice, esperado in enumerate(guardados):
        nuevo = mascaras[indice + 1] & ~mascaras[indice]
        distancias = ndi.distance_transform_edt(~mascaras[indice])[nuevo] * 20
        horas = (datetime.fromisoformat(V.HORAS_EMS[indice + 1]) -
                 datetime.fromisoformat(V.HORAS_EMS[indice])).total_seconds() / 3600
        assert nuevo.sum() * .04 == pytest.approx(esperado["ha_nuevas"])
        assert distancias.max() == pytest.approx(esperado["dist_max_m"])
        assert np.percentile(distancias, 95) == pytest.approx(esperado["dist_p95_m"])
        assert distancias.max() / (horas * 60) == pytest.approx(esperado["m_min_max"])
    with rasterio.open(banda) as imagen:
        valido = imagen.read(imagen.descriptions.index("B12") + 1) > 0
        m2, m3 = [rasterize([capa], imagen.shape, transform=imagen.transform, dtype="uint8").astype(bool)
                  for capa in capas[2:4]]
    nuevas = m3 & ~m2
    assert nuevas.sum() * .04 == pytest.approx(10515.04, abs=.04)
    assert (nuevas & ~valido).sum() * .04 == pytest.approx(9292.16, abs=.04)


def test_objetos_y_resumen_del_fuego_real(monkeypatch):
    # R15-R02-H5: el criterio euclídeo conserva 11 focos nuevos, 12 apagados y el candidato a 160 m.
    from scipy import ndimage as ndi
    datos_locales(monkeypatch)
    primero, segundo = V.leer(V.T1), V.leer(V.T2)
    valido = primero["valido"] & segundo["valido"]
    f1, f2 = V.fuego(primero) & valido, V.fuego(segundo) & valido
    assert [f1.sum(), f2.sum(), (f1 & f2).sum()] == [5189, 4861, 4133]
    assert valido.mean() == pytest.approx(.44, abs=.01)
    saturados = [np.sum((datos["B12"] > 1.5) & valido) for datos in (primero, segundo)]
    assert 1 - saturados[1] / saturados[0] == pytest.approx(.30, abs=.03)
    indice = V.nbr(primero)
    perimetro = ndi.binary_fill_holes(ndi.binary_closing((indice < -.1) | f1, iterations=3)) & valido
    nuevos = V.objetos_aislados(f2, f1, indice, perimetro)
    apagados = V.objetos_aislados(f1, f2, indice, perimetro)
    assert len(nuevos) == 11 and len(apagados) == 12
    assert sum(objeto["dentro_perimetro"] for objeto in nuevos) == 9
    candidato = next(objeto for objeto in nuevos if objeto["fila"] == 1069)
    assert candidato["dist_m"] == 160 and candidato["px"] == 5
    assert candidato["nbr_t1"] == pytest.approx(.07, abs=.005)
