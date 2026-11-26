"""Regresiones de la revisión adversarial R15-R04."""

import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

import calibrar as C
import modelo
import riesgo as R

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[2]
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


def test_una_siembra_vacia_no_consulta_meteorologia_en_infinito(monkeypatch):
    # R15-R04-H16: sin píxeles de fuego no hay hora inicial finita que consultar.
    datos = datos_minimos()
    datos.malla = modelo.Malla(np.zeros((3, 3)), 100)
    datos.humedad_muerta = np.zeros((200, 3))
    datos.humedad = lambda hora: C.Datos.humedad(datos, hora)
    monkeypatch.setattr(C, "siembra", lambda *args: (np.zeros((3, 3), bool), np.zeros((3, 3), bool)))
    llegada, _ = C.simular(datos, C.INTERVALOS[0], 1)
    assert np.isinf(llegada).all()


def test_k_transferido_excluye_el_intervalo_por_su_nombre():
    # R15-R04-H7: copiar el diccionario del intervalo no debe convertirlo en entrenamiento.
    intervalos = [i for i in C.INTERVALOS if i["fuego"]]
    res = {"barrido": [dict(intervalo=iv["nombre"], variante="completo (MFE)", modo="fuego",
                            n_vecinos=16, waf=C.WAF, dist_media_m=1.0, jaccard=0.5, k=k)
                       for iv, k in zip(intervalos, (0.4, 0.8))]}
    for intervalo in intervalos:
        assert R.k_transferido(res, dict(intervalo), "completo (MFE)") == R.k_transferido(
            res, intervalo, "completo (MFE)")


@pytest.mark.parametrize("metrica", [R.brier, R.auc])
def test_metricas_aceptan_mascara_uint8_como_mascara(metrica):
    # R15-R04-H8: uint8 se interpretaba como índices de filas en Brier y AUC.
    p = np.array([[0.9, 0.8], [0.4, 0.2]])
    y = np.array([[1, 0], [1, 0]])
    zona = np.array([[True, False], [True, True]])
    assert metrica(p, y, zona.astype(np.uint8)) == pytest.approx(metrica(p, y, zona))


def datos_minimos():
    forma = (3, 3)
    cero = np.zeros(forma)
    combustible = np.ones(forma, int)
    return SimpleNamespace(cod=combustible, combustibles={"mfe": combustible}, cache={},
                           malla=SimpleNamespace(pendiente=cero, subida=cero),
                           humedad=lambda hora: HUMEDAD, viento=lambda hora: (cero, cero))


def test_forzamiento_en_el_centro_de_los_pasos_parciales(monkeypatch):
    # R15-R04-H3: sumar siempre media hora lee más allá del centro del paso parcial.
    datos = datos_minimos()
    intervalo = dict(C.INTERVALOS[0], t0="2026-07-24T11:20", t1="2026-07-24T12:10")
    horas = []
    datos.humedad = lambda hora: (horas.append(hora) or HUMEDAD)
    monkeypatch.setattr(C, "siembra", lambda *args: (np.ones((3, 3), bool), np.zeros((3, 3), bool)))

    def propagar(malla, llegada, cerrado, fin, campos, pasos):
        for tiempo in [0, *(p for p in pasos if 0 < p < fin)]:
            campos(tiempo)
        return llegada

    monkeypatch.setattr(modelo, "propagar", propagar)
    C.simular(datos, intervalo, 1)
    assert horas == pytest.approx([C.horas("2026-07-24T11:40"), C.horas("2026-07-24T12:05")])


def test_llama_usa_el_mismo_paso_utc_que_la_propagacion():
    # R15-R04-H3: las horas de llama se agrupaban desde la siembra, no por horas UTC.
    datos = datos_minimos()
    intervalo = dict(C.INTERVALOS[0], t0="2026-07-24T11:20", t1="2026-07-24T12:10")
    horas = []
    datos.humedad = lambda hora: (horas.append(hora) or HUMEDAD)
    R.llama_a_la_llegada(datos, intervalo, 1, np.full((3, 3), 45.0))
    assert horas == pytest.approx([C.horas("2026-07-24T12:05")])


def test_el_resumen_distingue_jaccard_de_exhaustividad():
    # R15-R04-H1: Jaccard no es la fracción del área observada que se acertó.
    res = json.loads((AQUI / "riesgo.json").read_text())
    caso = res["casos"][0]["pronostico"]
    texto = (RAIZ / "research/teledeteccion/propagacion-y-riesgo.md").read_text()
    assert caso["recall"] > caso["jaccard"]
    assert "pronostica el 27 % del área nueva" not in texto
    assert "acierta el 27 % del área nueva" not in texto


def test_la_probabilidad_declara_la_dispersion_ajustada_con_el_dia_evaluado():
    # R15-R04-H2: sigma(log k) se ajusta con ambos días, incluido el evaluado.
    res = json.loads((AQUI / "resultados.json").read_text())
    copia = json.loads(json.dumps(res))
    for fila in copia["barrido"]:
        if fila["intervalo"] == "24→25" and fila["k"] == C.K_REJILLA[0]:
            fila.update(jaccard=1.0, dist_media_m=0.0)
    assert R.sigma_lnk(copia) != pytest.approx(R.sigma_lnk(res))
    texto = (RAIZ / "research/teledeteccion/propagacion-y-riesgo.md").read_text()
    assert "incluye el día evaluado" in texto
    assert "no es una validación independiente" in texto


def test_el_horizonte_de_tres_a_seis_horas_no_se_declara_validado():
    # R15-R04-H2: los perímetros diarios no validan las llegadas de las primeras 3–6 horas.
    res = json.loads((AQUI / "riesgo.json").read_text())
    assert all(20 < caso["horizonte_h"] < 26 for caso in res["casos"])
    texto = (RAIZ / "research/teledeteccion/propagacion-y-riesgo.md").read_text()
    assert "solo se ha contrastado al horizonte diario de EMS" in texto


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


def test_fiabilidad_acepta_mascara_uint8():
    # R15-R04-H8: la tabla de fiabilidad también debe tratar uint8 como selección booleana.
    p = np.array([[0.9, 0.8], [0.4, 0.2]])
    y = np.array([[1, 0], [1, 0]])
    zona = np.array([[True, False], [True, True]])
    assert R.fiabilidad(p, y, zona.astype(np.uint8)) == R.fiabilidad(p, y, zona)


def test_la_cuadratura_no_rompe_empates_por_redondeo(monkeypatch, tmp_path):
    # R15-R04-H17: dos sumas de peso 26/216 deben empatar en AUC, aunque sumen miembros distintos.
    patrones = np.array([
        [0, 1, 1, 0, 0, 1, 0, 1, 1, 0, 0, 1, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 1, 0, 0, 0],
        [0, 0, 1, 0, 1, 1, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0],
    ], bool)
    intervalo = dict(nombre="prueba", antes="antes", despues="despues", fuego=("imagen",))
    datos = SimpleNamespace(cache={}, perim={"antes": np.zeros((1, 2), bool),
                                            "despues": np.array([[True, False]])})

    def simular(datos, intervalo, k, variante="completo (MFE)", giro=0, fvel=1):
        indices = [int(np.argmin(abs(R.NODOS - valor)))
                   for valor in (giro / R.SIGMA_GIRO, np.log(fvel) / R.SIGMA_LNV, np.log(k))]
        miembro = indices[0] * 9 + indices[1] * 3 + indices[2]
        return np.where(patrones[:, miembro][None, :], 0, np.inf), 60

    (tmp_path / "resultados.json").write_text("{}")
    monkeypatch.setattr(R, "AQUI", tmp_path)
    monkeypatch.setattr(R, "k_transferido", lambda *args: 1.0)
    monkeypatch.setattr(R, "sigma_lnk", lambda res: 1.0)
    monkeypatch.setattr(R, "llama_a_la_llegada", lambda *args: np.zeros((1, 2)))
    monkeypatch.setattr(C, "INTERVALOS", [intervalo])
    monkeypatch.setattr(C, "Datos", lambda: datos)
    monkeypatch.setattr(C, "simular", simular)
    monkeypatch.setattr(C, "metricas", lambda *args: {})
    monkeypatch.setattr(C, "zona_valida", lambda *args: np.ones((1, 2), bool))
    R.main(tmp_path)
    resultado = json.loads((tmp_path / "riesgo.json").read_text())["casos"][0]
    assert resultado["auc"]["probabilidad"] == pytest.approx(0.5)


def test_la_siembra_no_antecede_a_la_imagen_que_la_aporta():
    # R15-R04-H10: la S2A usada el 26 se observa a las 11:20, diez minutos después de S2B.
    carpeta = RAIZ / "data/external/sentinel2/sierra-oeste-2026"
    ruta = carpeta / "2026-07-26_S2A/metadatos.json"
    if not ruta.exists():
        pytest.skip("No están los metadatos locales de Sentinel-2")
    metadatos = json.loads(ruta.read_text())
    ultima = max(np.datetime64(p["hora_utc"][:16]) for p in metadatos["productos"])
    assert np.datetime64(C.INTERVALOS[2]["t0"]) >= ultima
    assert C.INTERVALOS[1]["t1"] == C.INTERVALOS[2]["t0"]


def test_la_cota_angular_cubre_una_elipse_de_dos_coma_uno():
    # R15-R04-H11: para L=2,1 la fórmula citada da 22,84 %, no una cota del 13 %.
    semihueco = np.arctan(0.5) / 2
    excentricidad = np.sqrt(1 - 1 / 2.1**2)
    exceso = (1 / np.cos(semihueco) - 1) / (1 - excentricidad)
    assert 0.22 < exceso < 0.23
    texto = (RAIZ / "research/teledeteccion/propagacion-y-riesgo.md").read_text()
    assert "hasta un 6–13 %" not in texto
    assert "23 %" in texto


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
    campos = lambda t: (velocidad, cero, cero, cero, cero, cero)
    inicial = np.full(forma, np.inf)
    inicial[12, 12] = 0
    cerrado = np.zeros(forma, bool)
    unico = modelo.propagar(malla, inicial, cerrado, 600, campos, [])
    horario = modelo.propagar(malla, inicial, cerrado, 600, campos, np.arange(60, 600, 60))
    finitas = np.isfinite(unico)
    assert np.array_equal(finitas, np.isfinite(horario))
    assert horario[finitas] == pytest.approx(unico[finitas], rel=1e-6, abs=1e-4)
