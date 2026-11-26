"""Regresiones adversariales de R13; los datos externos son opcionales."""

import json
import re
from pathlib import Path

import numpy as np
import pytest

import render

RAIZ = Path(__file__).resolve().parents[3]
ENTREGABLE = RAIZ / "research/teledeteccion/render-a-reflectancia.md"
DATOS = RAIZ / "data/external"


def archivo_local(ruta_relativa):
    ruta = DATOS / ruta_relativa
    if not ruta.exists():
        pytest.skip(f"No está el dato local: {ruta}")
    return ruta


@pytest.mark.parametrize("nombre", render.RENDERS)
def test_marca_el_recorte_inferior_de_todas_las_inversas(nombre):
    # R13-R01-H1: el DN 0 también puede proceder de reflectancia negativa recortada.
    directa, inversa = render.RENDERS[nombre]
    original = np.array([[-0.02, 0.10, 0.10]])
    estimada, saturados = inversa(render.a_8bit(directa(original)))
    assert np.max(np.abs(estimada - original)) > 0.01
    assert saturados.tolist() == [True]


def test_el_negro_no_demuestra_ausencia_de_datos():
    # R13-R01-H1: un píxel válido oscuro también se cuantiza a (0, 0, 0).
    assert not render.a_8bit(render.lineal(np.full((1, 3), 0.0001))).any()
    texto = ENTREGABLE.read_text()
    assert "sin canal alfa, el negro puro (0, 0, 0) es sin dato" not in texto


def test_marca_el_blanco_recortado_del_cb_antes_de_cuantizar():
    # R13-R01-H1: sRGB(1) queda una ULP por debajo de 1 en float64 y ocultaba el recorte.
    valores = render.cb_optimizado(np.full((1, 3), 3.5)) * 255
    assert render.inv_cb_optimizado(valores)[1].tolist() == [True]


@pytest.mark.parametrize("valor", [-0.01, np.nan, np.inf])
@pytest.mark.parametrize("con_saturados", [False, True])
def test_el_fuego_excluye_nir_negativo_o_no_finito(valor, con_saturados):
    # R13-R01-H2: un cociente indefinido no puede convertirse en una semilla infinita.
    from experimento import regla_fuego
    from diagnostico import regla_fuego_con_saturados

    r12, r8a = np.full((2, 2), 0.5), np.full((2, 2), valor)
    if con_saturados:
        mascara = regla_fuego_con_saturados(r12, r8a, np.ones((2, 2), bool))
    else:
        mascara = regla_fuego(r12, r8a)
    assert not mascara.any()


@pytest.mark.parametrize("con_saturados", [False, True])
def test_el_fuego_admite_enteros_sin_desbordar(con_saturados):
    # R13-R01-H2: el búfer del cociente debe ser flotante, aunque la entrada sea entera.
    from experimento import regla_fuego
    from diagnostico import regla_fuego_con_saturados

    r12, r8a = np.ones((2, 2), dtype="uint8"), np.zeros((2, 2), dtype="uint8")
    with np.errstate(all="raise"):
        mascara = (regla_fuego_con_saturados(r12, r8a, np.zeros((2, 2), bool))
                if con_saturados else regla_fuego(r12, r8a))
    assert mascara.all()


def test_nbr_entero_conserva_el_signo_y_la_invariancia_de_escala():
    # R13-R01-H3: restar uint8 desborda y dividir hacia un entero lanza una excepción.
    from experimento import nbr

    r8a, r12 = np.array([1, 2], dtype="uint8"), np.array([2, 1], dtype="uint8")
    np.testing.assert_allclose(nbr(r8a, r12), [-1 / 3, 1 / 3])
    np.testing.assert_allclose(nbr(r8a, r12), nbr(r8a / 10000, r12 / 10000))


def test_nbr_indefinido_no_se_convierte_en_cero_ni_en_quemado():
    # R13-R01-H3: sin denominador o con reflectancia negativa no hay un NBR utilizable.
    from experimento import nbr

    resultado = nbr(np.array([0., -0.01, np.nan]), np.array([0., 0.3, 0.2]))
    assert np.isnan(resultado).all()
    assert not (resultado < -0.25).any()


def test_diagnostico_excluye_nbr_indefinidos_del_promedio(monkeypatch, capsys):
    # R13-R01-H3: el diagnóstico debe adaptar su reducción al NBR indefinido (NaN).
    import diagnostico

    valores = np.array([[.0001, .1], [.1, .1]])
    bandas = {nombre: valores for nombre in ("B12", "B8A", "B04")}
    monkeypatch.setattr(diagnostico, "leer_bandas", lambda ruta: (bandas, np.ones((2, 2), bool)))
    monkeypatch.setattr(diagnostico.sys, "argv", [str(Path(__file__)), "escena_sintetica"])
    diagnostico.main()
    assert "nan" not in capsys.readouterr().out


@pytest.mark.parametrize("validos", [False, True])
def test_errores_admite_una_muestra_vacia_o_toda_saturada(validos):
    # R13-R01-H4: percentil([]) rompe los recortes sin píxeles válidos o sin no saturados.
    from experimento import errores, a_json

    rgb = np.ones((2, 2, 3))
    resultado = errores(rgb, rgb, np.ones((2, 2), bool), np.full((2, 2), validos))
    assert resultado[0]["mae_sin_saturados"] is None
    assert resultado[0]["p99_sin_saturados"] is None
    assert resultado[0]["mae"] == (0 if validos else None)
    json.dumps(a_json(resultado), allow_nan=False)


def test_comparar_mascaras_cuenta_pixeles_y_no_niveles_de_gris():
    # R13-R01-H4: las máscaras uint8 0/255 deben contar píxeles como las booleanas.
    from experimento import comparar_mascaras

    png = np.array([[255, 0], [0, 255]], dtype="uint8")
    bandas = np.array([[255, 255], [0, 0]], dtype="uint8")
    obtenido = comparar_mascaras(png, bandas, np.full((2, 2), 255, dtype="uint8"))
    esperado = comparar_mascaras(png != 0, bandas != 0, np.ones((2, 2), bool))
    assert obtenido == esperado


def test_json_sin_muestras_usa_null_en_lugar_de_infinity():
    # R13-R01-H4: los residuos sin muestra se guardaban como Infinity, fuera del JSON estándar.
    from experimento import a_json

    assert json.dumps(a_json({"residuo": np.inf, "media": np.nan}), allow_nan=False)


@pytest.mark.parametrize("valor_bandas", [0, 1000])
def test_experimento_sin_muestra_util_se_imprime_y_serializa(tmp_path, valor_bandas, capsys):
    # R13-R01-H4: un recorte negro debe producir métricas ausentes, no abortar el informe.
    import rasterio
    from PIL import Image
    from experimento import RENDERS_CASO, experimento, a_json, imprimir, escalones

    escena, casos = tmp_path / "escena", tmp_path / "casos"
    escena.mkdir()
    with rasterio.open(escena / "bandas.tif", "w", driver="GTiff", width=2, height=2,
                       count=5, dtype="uint16", crs="EPSG:32630",
                       transform=rasterio.transform.from_origin(300000, 4500000, 20, 20)) as destino:
        for i, nombre in enumerate(("B02", "B03", "B04", "B8A", "B12"), 1):
            destino.write(np.full((2, 2), valor_bandas, dtype="uint16"), i)
            destino.set_band_description(i, nombre)
    for caso in RENDERS_CASO:
        carpeta = casos / caso
        carpeta.mkdir(parents=True)
        (carpeta / "caso.json").write_text(json.dumps({"escena": str(escena)}))
        for nombre in ("true_color", "swir"):
            Image.fromarray(np.zeros((2, 2, 3), dtype="uint8")).save(carpeta / f"{nombre}.png")
    resultado = a_json(experimento(casos))
    assert resultado["casos"]["png-lineal"]["nbr"]["mae"] is None
    json.dumps(resultado, allow_nan=False)
    imprimir([resultado], a_json(escalones()))
    assert "—" in capsys.readouterr().out


def test_el_texto_no_atribuye_toda_la_perdida_a_saturacion():
    # R13-R01-H6: el control sin cuantizar y el PNG lineal no dan exactamente el mismo IoU.
    resultados = json.loads((Path(__file__).parent / "resultados.json").read_text())
    escena = resultados["escenas"][2]
    assert escena["bandas_con_techo_0_4"]["fuego"]["iou"] != escena["casos"]["png-lineal"]["fuego"]["iou"]
    texto = ENTREGABLE.read_text()
    assert "Toda la pérdida del PNG es saturación, no cuantización" not in texto


@pytest.mark.parametrize("nivel", [0, 64, 249, 255])
def test_detector_no_inventa_evidencia_en_un_recorte_pequeno(nivel):
    # R13-R01-H5: sin los 1000 píxeles claros exigidos no se puede elegir lineal frente a hcv.
    rgb = np.full((20, 20, 3), nivel, dtype="uint8")
    tc, swir, _ = render.detectar_render(rgb, rgb)
    assert (tc, swir) == ("desconocido", "desconocido")


def test_detector_no_confunde_un_recorte_hcv_totalmente_blanco_con_lineal():
    # R13-R01-H5: 1600 píxeles en 255 no distinguen hcv saturado de lineal saturado.
    rgb = render.a_8bit(render.hcv(np.full((40, 40, 3), .9)))
    assert render.detectar_render(rgb, rgb)[:2] == ("desconocido", "desconocido")


def test_detector_no_confunde_un_recorte_lineal_uniforme_con_hcv():
    # R13-R01-H5: repetir DN 249 1600 veces tampoco distingue los dos renders.
    rgb = render.a_8bit(render.lineal(np.full((40, 40, 3), .39)))
    assert render.detectar_render(rgb, rgb)[:2] == ("desconocido", "desconocido")


def test_detector_se_abstiene_en_el_recorte_real_que_antes_fallaba():
    # R13-R01-H5: el recorte del 26 jul es lineal pero la falta de muestra lo etiquetaba hcv.
    from PIL import Image

    carpeta = "casos/sierra-oeste-2026-07-26/recorte-reescalado/"
    tc = np.asarray(Image.open(archivo_local(carpeta + "true_color.png")).convert("RGB"))
    sw = np.asarray(Image.open(archivo_local(carpeta + "swir.png")).convert("RGB"))
    assert render.detectar_render(tc, sw)[:2] == ("desconocido", "lineal")


def test_el_mae_del_resumen_especifica_la_muestra_que_lo_sostiene():
    # R13-R01-H6: el rango 0,0002–0,0009 solo sale al excluir los saturados.
    resumen = ENTREGABLE.read_text().split("## 1.")[0]
    afirmacion = next(linea for linea in resumen.splitlines() if "error medio" in linea)
    cota = float(re.search(r"0,0002–(0,\d+)", afirmacion)[1].replace(",", "."))
    clave = "mae_sin_saturados" if "sin saturados" in afirmacion else "mae"
    resultados = json.loads((Path(__file__).parent / "resultados.json").read_text())
    errores = [caso[imagen][str(canal)][clave]
              for escena in resultados["escenas"] for nombre, caso in escena["casos"].items()
              if "jpg" not in nombre for imagen in ("tc", "swir") for canal in range(3)]
    assert max(errores) <= cota + 0.00005, f"MAE máximo {max(errores):.6f} con {clave}"


def test_tabla_de_errores_coincide_con_resultados_a_su_precision():
    # R13-R01-H6: cada MAE, p99 y porcentaje del §4 debe salir del JSON, con su redondeo.
    resultados = json.loads((Path(__file__).parent / "resultados.json").read_text())
    correspondencias = {"TC `cb_optimizado` PNG": ("cb-por-defecto", "tc"),
                "TC `hoc` PNG": ("true-color-hoc", "tc"), "TC `lineal` PNG": ("png-lineal", "tc"),
                "TC `cb_optimizado` JPG 90": ("cb-por-defecto-jpg", "tc"),
                "SWIR `hcv` PNG": ("cb-por-defecto", "swir"),
                "SWIR `lineal` PNG": ("png-lineal", "swir"),
                "SWIR `hcv` JPG 90": ("cb-por-defecto-jpg", "swir")}
    tabla = ENTREGABLE.read_text().split("## 4.")[1].split("## 5.")[0]
    diferencias = []
    comprobados = 0
    for linea in tabla.splitlines():
        if not linea.startswith("| ") or " / " not in linea:
            continue
        celdas = [valor.strip().replace("**", "") for valor in linea.strip("|").split("|")]
        if celdas[0]:
            caso, imagen = correspondencias[celdas[0]]
        banda = re.match(r"B\w+", celdas[1])[0]
        canal = (("B04", "B03", "B02") if imagen == "tc" else ("B12", "B8A", "B04")).index(banda)
        for escena, celda in zip(resultados["escenas"], celdas[2:]):
            valores = escena["casos"][caso]
            obtenido = [valores[imagen][str(canal)]["mae_sin_saturados"], valores[imagen][str(canal)]["p99"],
                      valores["pct_255"][imagen][canal]]
            for mostrado, medido in zip(celda.split(" / "), obtenido):
                numero = float(mostrado.replace(",", "."))
                decimales = len(mostrado.split(",")[1]) if "," in mostrado else 0
                if abs(numero - medido) > .5 * 10 ** -decimales + .0000005:
                    diferencias.append(f"{caso}/{imagen}/{banda}: {mostrado} frente a {medido}")
                comprobados += 1
    assert comprobados == 156
    assert not diferencias, "\n".join(diferencias)


def test_la_cota_fina_del_hcv_no_incluye_el_dn_235():
    # R13-R01-H7: ρ=0,368 cae en DN 235 y su error excede el máximo 0,0008 del §9.
    texto = ENTREGABLE.read_text()
    fila = next(linea for linea in texto.splitlines() if "B12, B8A hasta" in linea)
    limite = float(re.search(r"hasta (0,\d+)", fila)[1].replace(",", "."))
    rho = np.linspace(0.36, limite, 10001)
    error = np.abs(render.inv_hcv(render.a_8bit(render.hcv(rho)))[0] - rho)
    assert error.max() <= 0.0008, f"Error máximo {error.max():.6f} hasta ρ={limite}"


def test_la_cota_del_dn_255_lineal_incluye_el_redondeo():
    # R13-R01-H7: DN 255 comienza por debajo de 0,4 debido al redondeo.
    recomendacion = ENTREGABLE.read_text().split("## 8.")[1].split("## 9.")[0]
    afirmacion = next(linea for linea in recomendacion.splitlines() if "En el lineal, 255" in linea)
    cota = float(re.search(r"ρ ≥ (0,\d+)", afirmacion)[1].replace(",", "."))
    rho = 0.3993
    assert render.a_8bit(render.lineal(np.array(rho))) == 255
    assert rho >= cota, f"DN 255 con ρ={rho} < cota {cota}"


@pytest.fixture(scope="module")
def exportaciones():
    import rasterio

    valores = {}
    for nombre in ("true_color", "swir", "b12"):
        with rasterio.open(archivo_local(f"cb-exportaciones/2026-07-24_{nombre}_analitica_f32.tif")) as origen:
            valores[nombre] = origen.read().astype("float64").transpose(1, 2, 0)
    return valores


def test_el_p99_real_del_true_color_cabe_en_la_cota_publicada(exportaciones):
    # R13-R01-H8: el p99 medido es 3,3·10⁻⁸, superior a los 3·10⁻⁸ publicados.
    tc, sw = exportaciones["true_color"], exportaciones["swir"]
    validos = (sw[..., 2] < render.HCV_RODILLA) & (tc > 0).all(-1) & (tc < 1).all(-1)
    error = np.abs(render.inv_cb_optimizado(tc * 255)[0][..., 0] - sw[..., 2] * 0.4)[validos]
    texto = ENTREGABLE.read_text()
    afirmacion = next(linea for linea in texto.splitlines() if "p99 de" in linea and "float32" in linea)
    cota = float(re.search(r"p99 de ([\d,]+)·10⁻⁸", afirmacion)[1].replace(",", ".")) * 1e-8
    assert np.percentile(error, 99) <= cota, f"p99 = {np.percentile(error, 99):.9g}"


def test_un_recorte_claro_no_justifica_restar_otro_offset(exportaciones):
    # R13-R01-H9: el recorte superior izquierdo supera 0,07 aunque ya tiene el offset restado.
    recorte = exportaciones["b12"][:64, :64, 0]
    reconstruida = render.inv_hcv(render.a_8bit(render.hcv(recorte)))[0]
    assert np.percentile(reconstruida, 0.1) > 0.07
    recomendacion = ENTREGABLE.read_text().split("## 8.")[1].split("## 9.")[0]
    assert "avisa en la interfaz y resta 0,1" not in recomendacion, (
        f"La alarma restaría otra vez 0,1: p0,1 del recorte = {np.percentile(reconstruida, 0.1):.6f}")
