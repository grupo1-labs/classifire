"""Cifras locales de R08; los experimentos largos quedan fuera de pytest."""

import ast
import json
from pathlib import Path

import numpy as np
import pytest
import rasterio
from rasterio.windows import from_bounds
from scipy.constants import h, c, k

from auditar_revision import DATOS, ESCENA, wald_independiente, seleccion_r03
import planck_b08 as pb
import pansharpening as ps

AQUI = Path(__file__).resolve().parent


def exigir(*rutas):
    for ruta in rutas:
        if not ruta.exists():
            pytest.skip(f"Faltan datos locales: {ruta}")


@pytest.fixture(scope="module")
def wald_local():
    for ruta in (DATOS / "sentinel2-10m" / ESCENA / "b10m.tif",
                 DATOS / "sentinel2-10m" / ESCENA / "b20m.tif",
                 DATOS / "sentinel2-l1c" / ESCENA / "saturados.tif"):
        if not ruta.exists():
            pytest.skip(f"Faltan datos locales: {ruta}")
    return wald_independiente()


@pytest.mark.parametrize("metodo", ["bilineal", "hpf_B04"])
def test_wald_publicado_coincide_con_recalculo_independiente_en_fuego(wald_local, metodo):
    # R15-R08-H5: el JSON atribuía al fuego el RMSE medido también sobre el fondo vecino.
    publicado = json.loads((AQUI / "resultados_pansharpening.json").read_text())["wald"]
    for banda in ("B11", "B12"):
        assert publicado["metodos"][metodo]["rmse_fuego"][banda] == pytest.approx(
            wald_local["metodos"][metodo]["rmse_fuego"][banda], abs=3e-7)


def test_wald_documenta_el_filtro_de_caja_y_su_limite():
    # R15-R08-H5: la degradación no utiliza la MTF/PSF del sensor.
    documento = (AQUI.parents[1] / "teledeteccion/superresolucion.md").read_text()
    seccion = documento.split("### 3.1", 1)[1].split("### 3.2", 1)[0]
    assert "media de 2×2" in seccion and "PSF" in seccion


def test_wald_no_niega_la_pequena_mejora_de_rmse_con_ganancia_con_signo():
    # R15-R08-H5: hpfreg_B08 sí reduce algo el RMSE aunque empeore la correlación del detalle.
    resultado = json.loads((AQUI / "resultados_pansharpening.json").read_text())["wald"]["metodos"]
    for banda in ("B11", "B12"):
        assert resultado["hpfreg_B08"]["rmse_fuego"][banda] < resultado["bilineal"]["rmse_fuego"][banda]
    documento = (AQUI.parents[1] / "teledeteccion/superresolucion.md").read_text()
    assert "ningún método mejora la interpolación bilineal" not in documento


def test_umbral_b08_del_resumen_declara_la_textura_mediana():
    # R15-R08-H10: el umbral 21 % usa la mediana; el P10 del fondo permite aproximadamente 9 %.
    resultado = json.loads((AQUI / "planck_b08.json").read_text())
    sigma = resultado["medido_10m"]["B08"]["sigma_fondo"]
    exceso = resultado["bandas"]["B08"]["drho_p1"]["1200"]
    assert 0.09 < 3 * sigma["P10"] / exceso < 0.10
    assert 0.20 < 3 * sigma["P50"] / exceso < 0.21
    documento = (AQUI.parents[1] / "teledeteccion/superresolucion.md").read_text()
    resumen = documento.split("## En corto", 1)[1].split("## 1.", 1)[0]
    assert "textura mediana" in resumen


def test_porcentajes_del_reflejo_se_redondean_desde_el_json():
    # R15-R08-H9: la reducción mínima era 36 %, no 37 %, y la máxima 51 %, no 50 %.
    datos = json.loads((AQUI / "comprobacion_consulta.json").read_text())["reflejo"]
    mejoras = [100 * (1 - datos[metodo]["por_banda"][banda]["rmse"]
                     / datos["vecinos"]["por_banda"][banda]["rmse"])
               for metodo in ("espectral", "hibrido") for banda in ("B11", "B12")]
    assert round(min(mejoras)) == 36 and round(max(mejoras)) == 51
    documento = (AQUI.parents[1] / "teledeteccion/superresolucion.md").read_text()
    assert "Así baja un 36–51 %" in documento
    assert "baja un 36–40 % con el predictor espectral y un 43–51 %" in documento


def test_planck_y_conversion_radiometrica_con_constantes_si():
    # R15-R08-C2: integración SRF independiente y conversión de metros a micras.
    md = json.loads((AQUI / "srf_2026-07-24_S2C.json").read_text())
    resultado = json.loads((AQUI / "planck_b08.json").read_text())
    assert md["bandas"]["B08"]["E0"] == 1037.17
    assert md["U"] == 0.968472605905769
    assert md["sol_cenit"] == 24.6714628561953
    for banda in pb.BANDAS:
        datos = md["bandas"][banda]
        inicio, fin, paso = datos["srf_nm"]
        onda = np.arange(inicio, fin + paso / 2, paso) * 1e-9
        pesos = np.asarray(datos["srf"])
        factor = datos["E0"] * md["U"] * np.cos(np.deg2rad(md["sol_cenit"])) / np.pi
        assert resultado["bandas"][banda]["k_W_m2_sr_um"] == pytest.approx(factor)
        for temperatura in (1000, 1100, 1200, 1300):
            radiancia = 2 * h * c**2 / onda**5 / np.expm1(h * c / (onda * k * temperatura)) * 1e-6
            exceso = 0.9 * np.average(radiancia, weights=pesos) / factor
            assert resultado["bandas"][banda]["drho_p1"][str(temperatura)] == pytest.approx(exceso, rel=1e-8)


def test_textura_planck_se_reproduce_con_el_fondo_actual():
    # R15-R08-C3: las correcciones de fondo en R03 no alteran las cifras locales de Planck.
    exigir(DATOS / "sentinel2" / ESCENA / "bandas.tif", DATOS / "sentinel2-l1c" / ESCENA / "saturados.tif",
           DATOS / "sentinel2-10m" / ESCENA / "b10m.tif")
    with pytest.MonkeyPatch.context() as parche:
        parche.setattr(pb, "L2A", DATOS / "sentinel2" / ESCENA)
        parche.setattr(pb, "L1C", DATOS / "sentinel2-l1c" / ESCENA)
        parche.setattr(pb, "D10", DATOS / "sentinel2-10m" / ESCENA)
        n20, n10, a20, a10 = pb.medir()
    guardado = json.loads((AQUI / "planck_b08.json").read_text())
    assert n20 == 21027 and n10 == 84108
    for medido, clave in ((a20, "medido_20m"), (a10, "medido_10m")):
        for banda, valores in medido.items():
            for nombre, valor in valores.items():
                assert valor == pytest.approx(guardado[clave][banda][nombre])
    dr = guardado["bandas"]["B08"]["drho_p1"]
    assert 3 * a10["B08"]["sigma_fondo"]["P50"] / dr["1200"] == pytest.approx(0.2056, abs=1e-4)
    assert 3 * a10["B08"]["sigma_fondo"]["P50"] / dr["1300"] == pytest.approx(0.0690, abs=1e-4)


def test_bandas_de_10m_agregadas_coinciden_con_el_mosaico():
    # R15-R08-H5: la cabecera de la descarga aún decía vecino pese a medir medias de 2×2.
    mosaico = DATOS / "sentinel2" / ESCENA / "bandas.tif"
    nativas = DATOS / "sentinel2-10m" / ESCENA / "b10m.tif"
    exigir(mosaico, nativas)
    with rasterio.open(nativas) as fina, rasterio.open(mosaico) as gruesa:
        ventana = from_bounds(*fina.bounds, gruesa.transform).round_offsets().round_lengths()
        sur = slice(int((fina.bounds.top - 4490220) // 20 + 1), None)
        for nombre in ("B02", "B03", "B04", "B08"):
            original = fina.read(fina.descriptions.index(nombre) + 1).astype(np.float32)
            media = original.reshape(fina.height // 2, 2, fina.width // 2, 2).mean(axis=(1, 3))
            referencia = gruesa.read(gruesa.descriptions.index(nombre) + 1, window=ventana).astype(float)
            assert np.percentile(np.abs(media - referencia)[sur], 99) <= 1.25
            assert np.percentile(np.abs(original[::2, ::2] - referencia)[sur], 99) > 10
    cabecera = ast.get_docstring(ast.parse((AQUI / "descargar_10m.py").read_text()))
    assert "con vecino más próximo" not in cabecera


def test_base_ems_y_esqueleto_se_reproducen_en_las_dos_mallas(monkeypatch):
    # R15-R08-H11: los 94,3 km eran de otra máscara; repetir la misma da 103,1 km (+57 %).
    exigir(DATOS / "sentinel2-10m" / ESCENA / "b10m.tif", DATOS / "sentinel2-10m" / ESCENA / "b20m.tif",
           DATOS / "sentinel2-l1c" / ESCENA / "saturados.tif", DATOS / "ems-emsr900/AOI03_DEL_M0")
    monkeypatch.setattr(ps, "D10", DATOS / "sentinel2-10m" / ESCENA)
    monkeypatch.setattr(ps, "SATURADOS", DATOS / "sentinel2-l1c" / ESCENA / "saturados.tif")
    monkeypatch.setattr(ps.r09_ref, "case_grid", ps.r09_ref.case_grid)
    datos = ps.leer()
    guardado = json.loads((AQUI / "resultados_pansharpening.json").read_text())["escala_real"]
    fuego20 = ps.regla_fuego(datos["b20"]["B12"], datos["b20"]["B8A"], datos["sat"]) & datos["valido20"]
    quemado20 = (ps.nbr(datos["b20"]) < ps.NBR_QUEMADO) & datos["valido20"]
    for escala, fuego, quemado in ((20, fuego20, quemado20), (10, ps.vecino(fuego20), ps.vecino(quemado20))):
        verdad = ps.verdad_ems(datos[f"t{escala}"], datos["crs"], datos[f"valido{escala}"])
        referencia = guardado["base_20m"][f"ems_a_{escala}m"]["quemado"]
        assert ps.r09_ref.burned_area_metrics(quemado, verdad) == pytest.approx(referencia)
        assert fuego[verdad["front"]].all()
        puntos = np.floor(verdad["flames_px"] + 0.5).astype(int)
        # Dos puntos quedan fuera del dominio rasterizado a 20 m; a 10 m entran los once.
        assert len(puntos) == (9 if escala == 20 else 11)
        assert fuego[puntos[:, 0], puntos[:, 1]].all()
    esqueleto20 = ps.longitud_esqueleto(fuego20, 20)
    esqueleto10 = ps.longitud_esqueleto(ps.vecino(fuego20), 10)
    assert esqueleto20 / 1000 == pytest.approx(65.6, abs=0.05)
    assert esqueleto10 / 1000 == pytest.approx(103.1, abs=0.05)
    assert round(100 * (esqueleto10 / esqueleto20 - 1)) == 57
    repetida = ps.forma(ps.vecino(fuego20), 10)
    assert repetida == pytest.approx(guardado["base_20m"]["fuego_repetido_a_10m"])
    documento = (AQUI.parents[1] / "teledeteccion/superresolucion.md").read_text()
    assert "103,1 km (+57 %)" in documento and "151,3 km (+19 %)" in documento


def test_parejas_y_cobertura_de_r03_siguen_reproduciendo_el_resumen(monkeypatch):
    # R15-R08-C6: la inversión y el fondo revisados de R03 mantienen las parejas y la visibilidad.
    import comprobar_consulta as ca
    exigir(DATOS / "sentinel2" / ESCENA / "bandas.tif", DATOS / "sentinel2-l1c" / ESCENA / "l1c.tif",
           DATOS / "sentinel2-l1c" / ESCENA / "saturados.tif", DATOS / "sentinel2-l1c" / ESCENA / "metadatos.json",
           DATOS / "sentinel2-10m" / ESCENA / "b10m.tif")
    monkeypatch.setattr(ca.an, "L2A", DATOS / "sentinel2/sierra-oeste-2026")
    monkeypatch.setattr(ca.an, "L1C", DATOS / "sentinel2-l1c/sierra-oeste-2026")
    monkeypatch.setattr(ps, "D10", DATOS / "sentinel2-10m" / ESCENA)
    seleccion = seleccion_r03()
    assert {clave: seleccion[clave] for clave in seleccion if clave != "temperatura_visibles_min_max_K"} == {
        "fuego_total": 21027, "con_fondo": 14994, "sin_fondo": 6033, "sin_fondo_saturado_b12": 3400,
        "parejas_validas": 1501, "visibles_concentradas": 12, "visibles_repartidas": 0, "visibles_instrumento": 312}
    assert seleccion["temperatura_visibles_min_max_K"] == pytest.approx([2000.27, 2439.61], abs=0.01)
