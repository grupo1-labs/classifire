"""Contrastes de R15 con las entradas locales y las cifras publicadas; sin descargas."""

import json
import struct
from pathlib import Path

import numpy as np
import pytest
import rasterio
from scipy import ndimage as ndi

import calibrar as C
import modelo
import riesgo as R

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[2]
DATOS = RAIZ / "data/external/propagacion"


@pytest.fixture(scope="module")
def datos_locales():
    if not (DATOS / "perimetros.npz").exists():
        pytest.skip("No están los datos locales de propagación")
    with pytest.MonkeyPatch.context() as parche:
        parche.setattr(C, "D", DATOS)
        yield C.Datos()


def auc_independiente(puntuaciones, observaciones):
    """Cuenta pares ordenados y empates, sin rangos ni la implementación de riesgo.py."""
    positivos = puntuaciones[observaciones]
    negativos = np.sort(puntuaciones[~observaciones])
    menores = np.searchsorted(negativos, positivos, side="left")
    menores_o_iguales = np.searchsorted(negativos, positivos, side="right")
    return np.sum((menores + menores_o_iguales) / 2) / (len(positivos) * len(negativos))


def test_las_mallas_locales_comparten_crs_origen_y_resolucion():
    # R15-R04-control: relieve, cubierta, dosel y mosaico tienen la misma malla de 20 m.
    if not (DATOS / "mdt.tif").exists():
        pytest.skip("No están los ráster locales")
    referencia = None
    for nombre in ("mdt", "worldcover", "dosel", "combustible_mosaico_investigador"):
        with rasterio.open(DATOS / f"{nombre}.tif") as fuente:
            actual = (fuente.crs, fuente.shape, fuente.transform)
            referencia = actual if referencia is None else referencia
            assert actual == referencia
            assert fuente.crs.to_epsg() == 32630
            assert fuente.res == (20, 20)
            assert fuente.transform.b == fuente.transform.d == 0
    assert tuple(t // C.K for t in referencia[1]) == (512, 772)
    assert (referencia[2].c + C.RES / 2, referencia[2].f - C.RES / 2) == (333950, 4496150)


@pytest.mark.parametrize("nombre", ["ecmwf_ifs", "era5", "meteofrance_arome_france_hd"])
def test_el_viento_local_esta_en_utc_y_sin_huecos_horarios(nombre):
    # R15-R04-control: el índice de horas coincide con GMT, no con UTC+2.
    ruta = DATOS / f"meteo_{nombre}.json"
    if not ruta.exists():
        pytest.skip("No está el archivo meteorológico local")
    datos = json.loads(ruta.read_text())
    for punto in datos["puntos"]:
        assert punto["utc_offset_seconds"] == 0
        assert punto["hourly_units"]["wind_speed_10m"] == "km/h"
        horas = np.asarray(punto["hourly"]["time"], dtype="datetime64[m]")
        assert horas[0] == C.INICIO_METEO
        assert np.all(np.diff(horas) == np.timedelta64(1, "h"))
        for variable in ("wind_speed_10m", "wind_direction_10m", "temperature_2m", "relative_humidity_2m"):
            assert np.isfinite(np.asarray(punto["hourly"][variable], float)).all()


def test_las_horas_no_sentinel_coinciden_con_la_fuente_de_ems():
    # R15-R04-control: SPOT y WorldView llevan horas UTC explícitas, sin sumar dos horas.
    for intervalo in (C.INTERVALOS[i] for i in (0, 2, 3)):
        carpeta = RAIZ / "data/external/ems-emsr900" / intervalo["despues"]
        archivos = list(carpeta.glob("*source*.dbf"))
        if not archivos:
            pytest.skip("No están las tablas de fuentes de EMS")
        contenido = archivos[0].read_bytes()
        numero = struct.unpack("<I", contenido[4:8])[0]
        cabecera, longitud = struct.unpack("<HH", contenido[8:12])
        campos = [(contenido[i:i + 11].split(b"\0")[0].decode(), contenido[i + 16])
                  for i in range(32, cabecera - 1, 32) if contenido[i] != 13]
        fuentes = []
        for fila in range(numero):
            valores, inicio = {}, cabecera + fila * longitud + 1
            for nombre, ancho in campos:
                valores[nombre] = contenido[inicio:inicio + ancho].decode("latin-1").strip()
                inicio += ancho
            if valores["eventphase"] == "Post-event" and valores["source_nam"] != "Sentinel-2":
                fuentes.append(valores)
        assert len(fuentes) == 1
        dia, mes, ano = fuentes[0]["src_date"].split("/")
        assert f"{ano}-{mes}-{dia}{fuentes[0]['source_tm']}" == intervalo["t1"] + ":00Z"


def test_el_mfe_declara_los_huecos_que_el_codigo_rellena():
    # R15-R04-H13: tener cobertura no equivale a traer un modelo 1–13 en cada píxel.
    if not (DATOS / "mfe.npz").exists():
        pytest.skip("No está el MFE local")
    with np.load(DATOS / "mfe.npz") as entrada:
        codigos = entrada["id_modcomb"]
        ausentes = np.mean((codigos < 1) | (codigos > 13))
    assert ausentes == pytest.approx(0.3351864121)
    texto = (RAIZ / "research/teledeteccion/propagacion-y-riesgo.md").read_text()
    assert "33,5 %" in texto
    assert "modelo de combustible oficial en cada polígono" not in texto


def test_los_perimetros_acumulados_comparten_informacion_entre_intervalos(datos_locales):
    # R15-R04-H2: la referencia del 25 también entra en el inicio del entrenamiento 26→27.
    perimetros = datos_locales.perim
    assert not np.any(perimetros["AOI03_DEL_M1"] & ~perimetros["AOI03_DEL_M2"])
    assert not np.any(perimetros["AOI03_DEL_M2"] & ~perimetros["AOI03_DEL_M3"])
    texto = (RAIZ / "research/teledeteccion/propagacion-y-riesgo.md").read_text()
    assert "perímetros acumulados comparten información" in texto


def test_la_contribucion_de_s2a_se_cuantifica_con_los_perimetros_locales(datos_locales):
    # R15-R04-H2: completar la referencia con S2A cambia las etiquetas de tres intervalos.
    import auditar_revision as auditoria
    ruta = AQUI / "auditoria_revision.json"
    if not ruta.exists():
        pytest.skip("No está el contraste independiente de R15")
    resultado = json.loads(ruta.read_text())
    sin_s2a = auditoria.perimetros_sin_s2a()
    texto = (RAIZ / "research/teledeteccion/propagacion-y-riesgo.md").read_text()
    for intervalo, fila in zip(C.INTERVALOS, resultado["contribucion_s2a"]):
        antes, despues = intervalo["antes"], intervalo["despues"]
        zona = auditoria.soporte(datos_locales, intervalo)
        con = datos_locales.perim[despues] & ~datos_locales.perim[antes] & zona
        sin = sin_s2a[despues] & ~sin_s2a[antes] & zona
        anadidas = datos_locales.perim[antes] & ~sin_s2a[antes]
        assert fila["intervalo"] == intervalo["nombre"]
        assert anadidas.sum() == fila["ha_referencia_inicial_anadidas"]
        assert con.sum() == fila["ha_observadas_con_s2a"]
        assert sin.sum() == fila["ha_observadas_sin_s2a"]
        assert np.count_nonzero(con != sin) == fila["ha_etiquetas_distintas"]
        valores = [fila[c] for c in ("ha_observadas_sin_s2a", "ha_observadas_con_s2a", "ha_etiquetas_distintas")]
        celdas = " | ".join(f"{v:,}".replace(",", ".") for v in valores)
        assert f"| {intervalo['nombre']} | {celdas} |" in texto
    for variante in ("completo (MFE)", "distancia"):
        assert resultado["sin_completar_s2a"][variante] == resultado["fila_24_25"][variante]


@pytest.mark.parametrize("numero", [0, 1])
def test_auc_y_brier_salen_de_las_capas_guardadas(datos_locales, numero):
    # R15-R04-H2/H17: AUC por pares, empates de la cuadratura y Brier en el mismo dominio observable.
    resultados = json.loads((AQUI / "riesgo.json").read_text())
    caso = resultados["casos"][numero]
    intervalo = next(i for i in C.INTERVALOS if i["nombre"] == caso["intervalo"])
    nombre = "riesgo_" + caso["intervalo"].replace("→", "-") + ".npz"
    ruta = AQUI / "capas_revision" / nombre
    if not ruta.exists():
        ruta = DATOS / nombre
    if not ruta.exists():
        pytest.skip("No están las capas de riesgo locales")
    with np.load(ruta) as capas:
        p = capas["p_siguiente"]
        assert np.array_equal(p, np.rint(p * 216) / 216)
        distancia = ndi.distance_transform_edt(~datos_locales.perim[intervalo["antes"]]) * C.RES
        zona = C.zona_valida(datos_locales, intervalo) & ~datos_locales.perim[intervalo["antes"]] & (distancia <= 10000)
        observado = datos_locales.perim[intervalo["despues"]][zona]
        assert np.array_equal(zona, capas["zona"])
        assert zona.sum() == caso["celdas_evaluadas"]
        assert auc_independiente(p[zona], observado) == pytest.approx(caso["auc"]["probabilidad"])
        assert auc_independiente(-distancia[zona], observado) == pytest.approx(
            caso["auc"]["distancia al perímetro inicial"])
        assert np.mean((p[zona] - observado) ** 2) == pytest.approx(caso["brier"]["probabilista (27 miembros)"])
        base = observado.mean()
        assert base * (1 - base) == pytest.approx(caso["brier"]["climatologia"])


def test_la_fila_24_25_sale_de_conteos_sin_igualar_areas(datos_locales):
    # R15-R04-H1/H2: Jaccard, área y exhaustividad brutos salen de la máscara, sin área de oráculo.
    ruta = AQUI / "capas_revision/riesgo_24-25.npz"
    if not ruta.exists():
        pytest.skip("No están las capas recalculadas de R15")
    caso = json.loads((AQUI / "riesgo.json").read_text())["casos"][0]
    intervalo = C.INTERVALOS[0]
    zona = datos_locales.ems[intervalo["despues"] + "/aoi"].copy()
    for producto in (intervalo["antes"], intervalo["despues"]):
        zona &= datos_locales.ems[producto + "/huella"]
        zona &= ~datos_locales.ems.get(producto + "/no_analizado", np.zeros(zona.shape, bool))
    zona &= ~datos_locales.perim[intervalo["antes"]]
    observado = datos_locales.perim[intervalo["despues"]] & zona
    with np.load(ruta) as capas:
        predicho = (capas["llegada_h"] <= caso["horizonte_h"]) & zona
    aciertos = np.count_nonzero(predicho & observado)
    publicado = caso["pronostico"]
    assert aciertos / np.count_nonzero(predicho | observado) == pytest.approx(publicado["jaccard"])
    assert predicho.sum() / observado.sum() == pytest.approx(publicado["razon_area"])
    assert aciertos / observado.sum() == pytest.approx(publicado["recall"])


def test_las_cifras_principales_del_resumen_coinciden_con_el_recalculo():
    # R15-R04-H3/H9/H10/H14: el texto debe seguir las cifras después de corregir el cálculo.
    ruta = AQUI / "auditoria_revision.json"
    if not ruta.exists():
        pytest.skip("No está el contraste independiente de R15")
    resumen = (RAIZ / "research/teledeteccion/propagacion-y-riesgo.md").read_text().split("## En corto", 1)[1]
    resumen = resumen.split("## 1.", 1)[0]
    fila = json.loads(ruta.read_text())["fila_24_25"]
    completo = fila["completo (MFE)"]
    formato = lambda valor, decimales: f"{valor:.{decimales}f}".replace(".", ",")
    assert f"Jaccard {formato(completo['jaccard'], 2)}" in resumen
    assert f"alcanza el {formato(100 * completo['exhaustividad'], 0)} %" in resumen
    assert f"área a ×{formato(completo['razon_area'], 2)}" in resumen
    assert f"{formato(fila['cociente_jaccard'], 1)} veces" in resumen
    assert f"AUC {formato(fila['auc_probabilidad'], 2)}" in resumen
    assert f"frente a {formato(fila['auc_distancia'], 2)} de la distancia" in resumen


def test_la_tabla_de_forma_publicada_coincide_con_los_resultados():
    # R15-R04-H3/H9/H10/H14: cada cifra de forma y su k se contrastan con el JSON recalculado.
    res = json.loads((AQUI / "resultados.json").read_text())
    texto = (RAIZ / "research/teledeteccion/propagacion-y-riesgo.md").read_text().replace("**", "")
    columnas = [("24→25", "fuego"), ("26→27", "fuego"),
                *((i["nombre"], "perimetro") for i in C.INTERVALOS)]
    etiquetas = {"distancia": "Solo distancia (crecimiento isótropo)", "viento": "Viento (combustible uniforme, llano)",
                 "viento+pendiente": "Viento y pendiente", "completo (WorldCover)": "Completo con WorldCover",
                 "completo (MFE)": "Completo con el MFE"}
    for variante, etiqueta in etiquetas.items():
        linea = next(l for l in texto.splitlines() if l.startswith(f"| {etiqueta} |"))
        celdas = [c.strip() for c in linea.split("|")[2:-1]]
        for celda, (intervalo, modo) in zip(celdas, columnas):
            if not celda:
                continue
            fila = next(f for f in res["forma"] if f["intervalo"] == intervalo and f["modo"] == modo
                        and f["variante"] == variante and f["waf"] == 0.4 and f["n_vecinos"] == 16)
            esperado = f"{fila['jaccard']:.2f} ({fila['dist_media_m'] / 1000:.1f} km)".replace(".", ",")
            assert celda == esperado
    linea = next(l for l in texto.splitlines() if l.startswith("| k del completo, para igualar el área |"))
    for celda, (intervalo, modo) in zip(linea.split("|")[2:-1], columnas):
        fila = next(f for f in res["forma"] if f["intervalo"] == intervalo and f["modo"] == modo
                    and f["variante"] == "completo (MFE)" and f["waf"] == 0.4 and f["n_vecinos"] == 16)
        assert celda.strip() == f"{fila['k']:.2f}".replace(".", ",")


def test_la_dispersion_nula_de_k_se_declara_en_la_probabilidad():
    # R15-R04-H9/H14: los dos óptimos coinciden en la rejilla; 27 nodos repiten nueve trayectorias.
    res = json.loads((AQUI / "resultados.json").read_text())
    riesgo = json.loads((AQUI / "riesgo.json").read_text())
    assert R.sigma_lnk(res) == riesgo["sigma_lnk"] == 0
    combinaciones = {(float(g), float(v), float(np.exp(k * riesgo["sigma_lnk"])))
                     for g in R.NODOS for v in R.NODOS for k in R.NODOS}
    assert len(combinaciones) == 9
    texto = (RAIZ / "research/teledeteccion/propagacion-y-riesgo.md").read_text()
    assert "no incorpora variación de k" in texto


def test_la_tabla_de_riesgo_publicada_coincide_con_el_recalculo():
    # R15-R04-H18: 0,77482079 redondea a 0,77; se contrastan también las demás métricas recalculadas.
    casos = json.loads((AQUI / "riesgo.json").read_text())["casos"]
    texto = (RAIZ / "research/teledeteccion/propagacion-y-riesgo.md").read_text().replace("**", "")
    filas = {
        "k (del otro día con fuego)": (lambda c: c["k"], 2),
        "AUC de la probabilidad": (lambda c: c["auc"]["probabilidad"], 2),
        "AUC del tiempo de llegada": (lambda c: c["auc"]["tiempo de llegada"], 2),
        "AUC del tiempo de llegada isótropo": (lambda c: c["auc"]["tiempo de llegada, solo distancia"], 2),
        "AUC de la distancia al perímetro inicial": (lambda c: c["auc"]["distancia al perímetro inicial"], 2),
        "Brier de la probabilidad (27 miembros)": (lambda c: c["brier"]["probabilista (27 miembros)"], 3),
        "Brier del determinista": (lambda c: c["brier"]["determinista"], 3),
        "Brier del isótropo": (lambda c: c["brier"]["solo distancia"], 3),
        "Brier de la climatología (la fracción que ardió, en todas las celdas)": (lambda c: c["brier"]["climatologia"], 3),
    }
    for etiqueta, (valor, decimales) in filas.items():
        linea = next(l for l in texto.splitlines() if l.startswith(f"| {etiqueta} |"))
        publicado = [c.strip() for c in linea.split("|")[2:-1]]
        assert publicado == [f"{valor(c):.{decimales}f}".replace(".", ",") for c in casos]


def test_la_sensibilidad_distingue_los_protocolos_de_validacion():
    # R15-R04-H9/H14: el segundo parámetro mejora dejando uno fuera, pero no el protocolo de la app.
    res = json.loads((AQUI / "resultados.json").read_text())
    sensibilidad = json.loads((AQUI / "sensibilidad.json").read_text())
    contraste = sensibilidad["contraste"]
    for simple, doble in zip(contraste["un_parametro"], contraste["dos_parametros"]):
        assert simple["intervalo"] == doble["intervalo"]
        assert doble["jaccard"] > simple["jaccard"]
    assert contraste["app"][0]["delta"] == 0
    for fila in contraste["app"]:
        intervalo = next(i for i in C.INTERVALOS if i["nombre"] == fila["intervalo"])
        k = R.k_transferido(res, intervalo, "completo (MFE)")
        simple = next(f for f in R.filas_fuego(res, fila["intervalo"], "completo (MFE)") if f["k"] == k)
        assert fila["jaccard"] <= simple["jaccard"]
    referencia = {f["intervalo"]: f for f in res["forma"] if f["variante"] == "completo (MFE)"
                  and f["waf"] == 0.4 and f["n_vecinos"] == 16
                  and f["modo"] == ("fuego" if f["intervalo"] in ("24→25", "26→27") else "perimetro")}
    for fila in sensibilidad["mosaico"]["forma"]:
        assert fila["jaccard"] < referencia[fila["intervalo"]]["jaccard"]
    arome = next(iter(sensibilidad["viento"].values()))["forma"][0]
    assert arome["jaccard"] > referencia["24→25"]["jaccard"]


def test_k_excluido_no_depende_de_la_perdida_del_intervalo_evaluado():
    # R15-R04-control: dejar un intervalo fuera sí excluye sus filas de la pérdida de k.
    res = json.loads((AQUI / "resultados.json").read_text())
    for intervalo in C.INTERVALOS:
        entrenamiento = [i for i in C.INTERVALOS if i["nombre"] != intervalo["nombre"]]
        filas = [dict(f, jaccard=1, dist_media_m=0) if f["intervalo"] == intervalo["nombre"] else f
                 for f in res["barrido"]]
        assert C.elegir_k(filas, entrenamiento, "completo (MFE)") == C.elegir_k(
            res["barrido"], entrenamiento, "completo (MFE)")
    for fila in res["pronostico"]:
        assert fila["intervalo"] not in fila["entrenado_con"]
        if fila["esquema"] == "temporal":
            assert all(i < fila["intervalo"] for i in fila["entrenado_con"])


def test_interpolar_el_viento_cruza_el_norte_sin_invertirlo():
    # R15-R04-control: se interpolan componentes, no ángulos 350° y 10° como si dieran 180°.
    datos = C.Datos.__new__(C.Datos)
    angulos = np.radians([[350, 10]])
    datos.u, datos.v = -10 * np.sin(angulos), -10 * np.cos(angulos)
    datos._idx, datos._w = np.zeros((1, 1, 1), int), np.ones((1, 1, 1))
    velocidad, desde = datos.viento(0.5)
    assert velocidad.item() == pytest.approx(10 * np.cos(np.radians(10)))
    assert min(desde.item(), 360 - desde.item()) == pytest.approx(0, abs=1e-9)


@pytest.mark.parametrize("desde, este, norte", [(0, 0, -1), (90, -1, 0), (180, 0, 1), (270, 1, 0)])
def test_la_cabeza_va_hacia_donde_sopla_el_viento(desde, este, norte):
    # R15-R04-control: la dirección meteorológica dice de dónde viene el viento.
    tabla = modelo.tabla_rothermel([1], (0.04, 0.05, 0.06, 0.30, 0.75))
    _, excentricidad, bx, by, *_ = modelo.frente(tabla, np.array([1]), np.array([20]), np.array([desde]),
                                               np.zeros(1), np.zeros(1), 0.4)
    assert bx[0] == pytest.approx(este * excentricidad[0], abs=1e-12)
    assert by[0] == pytest.approx(norte * excentricidad[0], abs=1e-12)


def test_byram_convierte_btu_pies_y_segundos_a_kw_y_metros():
    # R15-R04-H12: el código sí incluye los factores imperiales que faltaban en el texto.
    intensidad, llama = modelo.intensidad({"ir": np.array([60.0]), "tres": np.array([2.0])},
                                         np.array([0]), np.array([0.3048]))
    assert intensidad[0] == pytest.approx(2 * 1.05505585262 / 0.3048, rel=1e-4)
    assert llama[0] == pytest.approx(0.3048 * 0.45 * 2**0.46, rel=0.001)


def test_auc_resuelve_los_empates_a_medias():
    # R15-R04-control: Mann–Whitney coincide con el conteo explícito incluso con empates.
    p = np.array([0, 0.5, 0.5, 1.0])
    y = np.array([False, True, False, True])
    assert R.auc(p, y, np.ones(4, bool)) == auc_independiente(p, y) == 0.875
