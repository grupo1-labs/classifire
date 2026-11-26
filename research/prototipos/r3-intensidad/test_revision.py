"""Regresiones adversariales R15-R03; las rutas parten de este archivo."""

import json
import csv
import re
from pathlib import Path

import numpy as np
import pytest

import intensidad as it
from test_intensidad import MD, TAB

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[2]


def exigir_datos(escena):
    datos = RAIZ / "data/external"
    rutas = [datos / "sentinel2/sierra-oeste-2026" / escena / "bandas.tif"]
    rutas += [datos / "sentinel2-l1c/sierra-oeste-2026" / escena / nombre
              for nombre in ("l1c.tif", "saturados.tif", "metadatos.json")]
    if not all(ruta.exists() for ruta in rutas):
        pytest.skip(f"Faltan datos locales de {escena}")


@pytest.fixture(scope="module")
def cobertura_24jul():
    import analisis as an
    from scipy import ndimage as ndi
    carpeta = RAIZ / "data/external"
    exigir_datos("2026-07-24_S2C")
    an.L2A = carpeta / "sentinel2/sierra-oeste-2026"
    an.L1C = carpeta / "sentinel2-l1c/sierra-oeste-2026"
    d = an.leer("2026-07-24_S2C")
    fuego = an.regla_fuego_con_saturados(d["boa"]["B12"], d["boa"]["B8A"], d["sat"]["B12"]) & d["valido"]
    saturado = d["sat"]["B8A"] | d["sat"]["B11"] | d["sat"]["B12"]
    limpio = d["valido"] & ~ndi.binary_dilation(fuego | saturado, iterations=2) & (d["scl"] != 6)
    media, _, _ = it.fondo({"B12": d["toa"]["B12"]}, limpio)
    sin_fondo = fuego & ~np.isfinite(media["B12"])
    return int(fuego.sum()), int(sin_fondo.sum()), int((sin_fondo & d["sat"]["B12"]).sum())


def test_recuento_publicado_incluye_fuego_sin_fondo(cobertura_24jul):
    # R15-R03-H1: los 6033 píxeles sin fondo desaparecían del denominador del fuego.
    total, sin_fondo, saturados = cobertura_24jul
    assert (total, sin_fondo, saturados) == (21027, 6033, 3400)
    pasada = json.loads((AQUI / "resultados.json").read_text())["pasadas"][0]
    assert pasada["pixeles_fuego"] == total
    assert pasada["pixeles_sin_fondo"] == sin_fondo
    assert pasada["pixeles_con_fondo"] == total - sin_fondo


def test_constantes_planck_y_stefan_boltzmann_en_si():
    # R15-R03-control: las constantes se derivan de h, c y k exactas del SI.
    h, c, k = 6.62607015e-34, 299792458.0, 1.380649e-23
    assert it.C1 == pytest.approx(2 * h * c**2 * 1e24, rel=1e-9)
    assert it.C2 == pytest.approx(h * c / k * 1e6, rel=1e-9)
    assert it.SIGMA == pytest.approx(2 * np.pi**5 * k**4 / (15 * h**3 * c**2), rel=1e-9)


def test_inversion_admite_un_pixel_escalar():
    # R15-R03-H3: la asignación por máscara sobre un escalar lanzaba TypeError.
    t, p = it.invertir(0.01 * it.radiancia_banda(1000., MD["bandas"]["B11"]),
                       0.01 * it.radiancia_banda(1000., MD["bandas"]["B12"]), TAB)
    assert t == pytest.approx(1000., abs=0.5)
    assert p == pytest.approx(0.01, rel=2e-3)


def test_inversion_rechaza_fraccion_mayor_que_uno():
    # R15-R03-H3: un cociente admisible no basta si p·ε supera el área del píxel.
    t, p = it.invertir(np.array([2 * it.radiancia_banda(900., MD["bandas"]["B11"])]),
                       np.array([2 * it.radiancia_banda(900., MD["bandas"]["B12"])]), TAB)
    assert np.isnan(t).all() and np.isnan(p).all(), (t, p)


def test_inversion_no_inventa_temperaturas_con_nan_o_infinito():
    # R15-R03-control: faltan dos radiancias positivas finitas para identificar T.
    t, p = it.invertir(np.array([np.nan, np.inf, 1., 0.]), np.array([1., np.inf, np.inf, 1.]), TAB)
    assert np.isnan(t).all() and np.isnan(p).all()


def test_clasificar_admite_mascaras_uint8():
    # R15-R03-H2: las máscaras enteras se interpretaban como índices, no como booleanos.
    a, b = np.array([10, .1, 10, .1, .1, 50]), np.array([30, 30, 99, 99, .1, 99])
    s11 = np.array([0, 0, 0, 0, 0, 1], dtype=np.uint8)
    s12 = np.array([0, 0, 1, 1, 0, 1], dtype=np.uint8)
    assert it.clasificar(a, b, np.ones(6), np.ones(6), s11, s12).tolist() == [1, 4, 2, 5, 0, 3]


def test_fondo_ignora_nan_y_no_contamina_vecinos_lejanos():
    # R15-R03-H2: un NaN marcado limpio envenenaba sumas de ventanas ajenas.
    x = np.full((30, 30), .2)
    x[10, 10] = np.nan
    media, sd, ventana = it.fondo({"B12": x}, np.ones(x.shape, bool))
    assert np.isfinite(media["B12"]).all(), np.isnan(media["B12"]).sum()
    assert np.allclose(media["B12"], .2)
    assert np.allclose(sd["B12"], 0., atol=1e-8)
    assert np.all(ventana == 7)


def test_fondo_mascara_255_equivale_a_booleana():
    # R15-R03-H2: 255 en una máscara no significa 255 vecinos en el denominador.
    x = np.full((9, 9), .2)
    media, _, _ = it.fondo({"B12": x}, np.full(x.shape, 255, np.uint8))
    assert np.allclose(media["B12"], .2)


def test_fondo_borde_no_inventa_vecinos_y_respeta_minimos():
    # R15-R03-control: en la esquina solo cuentan 16 vecinos reales de una ventana 7×7.
    x = np.arange(81.).reshape(9, 9)
    media, _, ventana = it.fondo({"B12": x}, np.ones(x.shape, bool), tamanos=(7,))
    assert media["B12"][0, 0] == pytest.approx(x[:4, :4].mean())
    _, _, insuficiente = it.fondo({"B12": x}, np.ones(x.shape, bool), tamanos=(7,), n_min=17)
    assert ventana[0, 0] == 7 and insuficiente[0, 0] == 0


def test_fondo_sin_vecinos_e_inversion_vacia_no_inventan_resultados():
    # R15-R03-control: las máscaras vacías producen fondo desconocido y ningún píxel invertido.
    x = np.ones((9, 9))
    media, sd, ventana = it.fondo({"B12": x}, np.zeros(x.shape, bool))
    assert np.isnan(media["B12"]).all() and np.isnan(sd["B12"]).all()
    assert not ventana.any()
    t, p = it.invertir(np.array([]), np.array([]), TAB)
    assert t.size == p.size == 0


@pytest.mark.parametrize("categoria,temperatura", [(2, 2200.), (3, 2000.)])
def test_cota_frp_no_supera_un_fuego_fisicamente_posible(categoria, temperatura):
    # R15-R03-H4: ni T=1500 K ni el extremo superior del cociente garantizaban una cota.
    import analisis as an
    fraccion = .001
    dl = {b: np.array([fraccion * it.radiancia_banda(temperatura, MD["bandas"][b])])
          for b in ("B11", "B12")}
    dl["B12"] *= .8
    if categoria == 3:
        dl["B11"] *= .9
    _, _, cota, _ = an.frp_por_categoria(np.array([categoria]), dl,
                                       {b: np.array([.01]) for b in dl}, TAB, (1., 1.), 1000.)
    real = it.frp(temperatura, fraccion)
    assert cota[0] <= real * (1 + 1e-6), (cota[0], real)


def test_ventana_publicada_corrige_transmitancia():
    # R15-R03-H5: se mezclaba ruido TOA con Planck en superficie al dibujar la ventana.
    resultados = json.loads((AQUI / "resultados.json").read_text())
    for pasada in resultados["pasadas"]:
        ruta = RAIZ / "data/external/sentinel2-l1c/sierra-oeste-2026" / pasada["escena"] / "metadatos.json"
        if not ruta.exists():
            pytest.skip("Faltan los metadatos L1C locales")
        md = json.loads(ruta.read_text())
        ruido = pasada["sd_fondo_mediana_rho"]["B11"] * it.factor_radiancia(md, "B11")
        tau = pasada["transmitancia"]["B11"]["tau_subida"]
        esperado = 3 * ruido / (tau * it.radiancia_banda(1000., md["bandas"]["B11"]))
        assert pasada["ventana_dozier"]["p_min_p_max"]["1000"][0] == pytest.approx(esperado, rel=1e-6)


def test_ventana_no_impone_700_k_con_fondo_menos_ruidoso():
    # R15-R03-H5: el cierre a ~700 K es contextual, no una imposibilidad física universal.
    import analisis as an
    _, _, cruce = an.ventana_dozier(TAB, .01, 30.)
    assert cruce < 600
    resumen = (RAIZ / "research/teledeteccion/intensidad-fuego.md").read_text().split("## 1.")[0]
    assert "ruido mediano" in resumen


def test_resumen_l2a_coincide_con_la_tabla_y_los_resultados():
    # R15-R03-H6: el resumen decía +6–17 % aunque una pasada baja la FRP estimada.
    resultados = json.loads((AQUI / "resultados.json").read_text())
    cambios = []
    for pasada in resultados["pasadas"]:
        fila = next(x for x in pasada["l2a_frente_a_l1c"]["solo_l2a_con_saturacion_por_umbral"]
                    if x["umbral_rho"] == 1. and not x["dilatado_1px"])
        cambios.append(100 * (fila["estimada_MW"] / pasada["frp_total_MW"]["estimada"] - 1))
    assert min(cambios) < -2 and max(cambios) > 12
    texto = (RAIZ / "research/teledeteccion/intensidad-fuego.md").read_text().split("## 1.")[0]
    assert "−3 a +13 %" in texto, cambios


def test_exportacion_real_no_se_atribuye_a_slstr():
    # R15-R03-H7: el 0,92 de la exportación es contra FRP del propio S2, no contra SLSTR.
    resultados = json.loads((AQUI / "resultados.json").read_text())
    assert resultados["exportacion_real_24jul"]["grupos"]["spearman_frp_con_n_255"] == pytest.approx(.92, abs=.005)
    texto = (RAIZ / "research/teledeteccion/intensidad-fuego.md").read_text()
    recomendacion = texto.split("## 8. Recomendación")[1].split("## 9.")[0]
    assert re.search(r"0,92[^\n]*Sentinel-2", recomendacion), recomendacion.splitlines()[3]


def test_frp_externa_y_horas_se_reproducen_desde_csv():
    # R15-R03-control: los totales de MW y el desfase se contrastan con el CSV descargado.
    ruta = RAIZ / "data/external/frp-externa/pixeles.csv"
    if not ruta.exists():
        pytest.skip("Falta el CSV externo local")
    filas = list(csv.DictReader(ruta.open()))
    for dia, fuente, n, total in [("2026-07-24", "SLSTR S3B", 58, 10126.25447309602),
                                  ("2026-07-26", "SLSTR S3A", 57, 2682.610593337226),
                                  ("2026-07-24", "MTG-FCI", 55, 9945.93)]:
        seleccion = [f for f in filas if f["fuente"] == fuente and f["hora_utc"].startswith(dia)]
        assert len(seleccion) == n
        assert sum(float(f["frp_mw"]) for f in seleccion) == pytest.approx(total)
        horas = [f["hora_utc"][11:19] for f in seleccion]
        limites = {("2026-07-24", "SLSTR S3B"): ("10:56:17", "10:56:19"),
                   ("2026-07-26", "SLSTR S3A"): ("10:42:43", "10:42:48"),
                   ("2026-07-24", "MTG-FCI"): ("11:18:41", "11:18:41")}
        assert (min(horas), max(horas)) == limites[dia, fuente]


def test_descarga_slstr_no_convierte_relleno_en_potencia(monkeypatch, tmp_path):
    # R15-R03-H8: h5py no enmascara _FillValue; un relleno finito se publicaba como FRP.
    import h5py
    import frp_externa as ext
    ruta = tmp_path / "S3A_prueba.nc"
    relleno = 9.969209968386869e36
    with h5py.File(ruta, "w") as f:
        f["latitude"] = [40.3, 40.3, 40.3]
        f["longitude"] = [-4.5, -4.5, -4.5]
        f["FRP_MWIR"] = [12., relleno, -999.]
        f["FRP_MWIR"].attrs["_FillValue"] = relleno
        f["time"] = [0, 0, 0]
    monkeypatch.setattr(ext, "json_de", lambda url: {"href": "https://ejemplo.test/datos", "assets": {"frp": {"href": "https://ejemplo.test/FRP_in.nc"}}})
    monkeypatch.setattr(ext.urllib.request, "urlretrieve", lambda url, destino: None)
    assert [p["frp_mw"] for p in ext.slstr("S3A_prueba", tmp_path)] == [12.]


def test_longitud_y_byram_del_26jul_son_reproducibles():
    # R15-R03-H11: faltaba una longitud reproducible para los 64 kW/m del 26 jul.
    exigir_datos("2026-07-26_S2A")
    import analisis as an
    from revision import DATOS, longitud_frente
    an.L2A, an.L1C = DATOS / "sentinel2/sierra-oeste-2026", DATOS / "sentinel2-l1c/sierra-oeste-2026"
    d = an.leer("2026-07-26_S2A")
    fuego = an.regla_fuego_con_saturados(d["boa"]["B12"], d["boa"]["B8A"], d["sat"]["B12"]) & d["valido"]
    longitud = longitud_frente(fuego)
    assert longitud == pytest.approx(38860.85712, abs=.01)
    intensidad = 2682.610593337226 * 1000 / longitud
    assert intensidad == pytest.approx(69.03117409)
    texto = (RAIZ / "research/teledeteccion/intensidad-fuego.md").read_text()
    assert "38,861 km" in texto and "69 kW/m" in texto


@pytest.fixture(scope="module")
def fila_24jul():
    exigir_datos("2026-07-24_S2C")
    if not (RAIZ / "data/external/frp-externa/pixeles.csv").exists():
        pytest.skip("Falta el CSV externo local")
    from revision import recalcular
    return recalcular("2026-07-24_S2C")


def test_sensibilidad_dos_sigma_aplica_dos_sigma_a_la_cota(fila_24jul):
    # R15-R03-H12: la sensibilidad clasificaba con 2σ pero seguía acotando T con 3σ.
    pasada = json.loads((AQUI / "resultados.json").read_text())["pasadas"][0]
    assert pasada["frp_total_MW"]["sensibilidad"]["k2_estimada"] == pytest.approx(fila_24jul["dos_sigma_estimada_MW"], abs=.01)


def test_intervalo_montecarlo_no_es_error_respecto_a_la_suma_sin_perturbar():
    # R15-R03-H13: la dispersión Montecarlo no es un ±2–4 % alrededor de la FRP sin perturbar.
    resultados = json.loads((AQUI / "resultados.json").read_text())
    for pasada in resultados["pasadas"]:
        frp = pasada["frp_total_MW"]
        assert frp["dozier_mc_independiente_p16_p50_p84"][0] > 1.04 * frp["dozier"]
    texto = (RAIZ / "research/teledeteccion/intensidad-fuego.md").read_text()
    assert "No están centrados en las sumas sin perturbar" in texto


def test_fila_24jul_y_potencia_omitida_con_calculo_independiente(fila_24jul):
    # R15-R03-H1/H4: se reproducen desde los TIFF tanto la fila corregida como el diagnóstico del hueco.
    fila = fila_24jul
    resultados = json.loads((AQUI / "resultados.json").read_text())
    pasada = resultados["pasadas"][0]
    assert fila["dozier_MW"] == pytest.approx(pasada["frp_total_MW"]["dozier"], abs=1e-3)
    assert fila["estimada_MW"] == pytest.approx(pasada["frp_total_MW"]["estimada"], abs=1e-3)
    assert fila["minima_MW"] == pytest.approx(pasada["frp_total_MW"]["cota_minima"], abs=1e-3)
    assert fila["FRP_omitida_supuesto_MW"] == pytest.approx(1796.18, abs=.01)
    assert fila["FRP_omitida_saturados_B12_supuesto_MW"] == pytest.approx(1621.23, abs=.01)
    assert fila["externo"]["SLSTR S3B"]["n_celdas"] == 36
    assert fila["externo"]["SLSTR S3B"]["spearman"] == pytest.approx(.81143832)
    assert fila["externo"]["SLSTR S3B"]["IC95_spearman_pares"] == pytest.approx([.65483606, .89605917])
    assert fila["limpios_por_SCL"]["8"] > 0  # La máscara de fondo admite píxeles clasificados como nube.


def test_area_de_pixel_y_srf_reales():
    # R15-R03-control: 400 m², SRF normalizada y cociente estrictamente monótono en las tres plataformas.
    import rasterio
    for escena in ("2026-07-24_S2C", "2026-07-26_S2B", "2026-07-26_S2A"):
        carpeta = RAIZ / "data/external/sentinel2-l1c/sierra-oeste-2026" / escena
        if not (carpeta / "l1c.tif").exists():
            pytest.skip("Faltan datos L1C locales")
        with rasterio.open(carpeta / "l1c.tif") as src:
            assert src.crs.is_projected
            assert abs(src.transform.a * src.transform.e - src.transform.b * src.transform.d) == it.AREA_PX
        md = json.loads((carpeta / "metadatos.json").read_text())
        tabla = it.tabla(md)
        assert np.all(np.diff(tabla["R"]) < 0)
        for banda in ("B11", "B12"):
            srf = md["bandas"][banda]
            ini, fin, paso = srf["srf_nm"]
            longitudes = np.arange(ini, fin + paso/2, paso) * 1e-9
            h, c, k = 6.62607015e-34, 299792458., 1.380649e-23
            espectro = 2*h*c**2 / longitudes**5 / np.expm1(h*c/(k*longitudes*1000.)) * 1e-6
            esperado = np.average(espectro, weights=srf["srf"])
            assert it.radiancia_banda(1000., srf) == pytest.approx(esperado, rel=1e-8)


def test_sensibilidad_de_una_banda_no_linealiza_un_cambio_de_cien_k():
    # R15-R03-H14: ±10 % en T no implica un cambio simétrico de 40–50 % en FRP.
    cambios = []
    for escena in ("2026-07-24_S2C", "2026-07-26_S2B", "2026-07-26_S2A"):
        ruta = RAIZ / "data/external/sentinel2-l1c/sierra-oeste-2026" / escena / "metadatos.json"
        if not ruta.exists():
            pytest.skip("Faltan los metadatos L1C locales")
        md = json.loads(ruta.read_text())
        radiancia = it.radiancia_banda(np.array([900., 1000., 1100.]), md["bandas"]["B11"])
        coeficiente = np.array([900., 1000., 1100.])**4 / radiancia
        cambios.append((100 * (coeficiente[[0, 2]] / coeficiente[1] - 1)).tolist())
    assert all(75 < bajada < 80 and -36 < subida < -34 for bajada, subida in cambios)
    texto = (RAIZ / "research/teledeteccion/intensidad-fuego.md").read_text()
    assert "∓40–50 %" not in texto, cambios
    assert "900 y 1100 K" in texto
