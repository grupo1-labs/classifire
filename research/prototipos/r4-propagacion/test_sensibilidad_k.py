"""Contrasta la sensibilidad de la cifra transferida a la resolución de la rejilla de k."""

import json
from pathlib import Path

import numpy as np
import pytest


AQUI = Path(__file__).resolve().parent
ENTREGABLE = AQUI.parents[2] / "research/teledeteccion/propagacion-y-riesgo.md"


def leer_sensibilidad():
    return json.loads((AQUI / "auditoria_revision.json").read_text())["sensibilidad_k"]


def perdida_independiente(fila):
    return 1 - fila["jaccard"] + 0.25 * min(fila["dist_media_m"] / 1000, 1)


def test_el_resumen_declara_el_casi_empate_de_la_rejilla_gruesa():
    # R15-R04-H20: dos pérdidas casi iguales transfieren áreas de ×0,86 y ×1,90 al 24→25.
    resultados = json.loads((AQUI / "resultados.json").read_text())
    filas = [f for f in resultados["barrido"] if f["variante"] == "completo (MFE)" and f["modo"] == "fuego"
             and f["waf"] == 0.4 and f["n_vecinos"] == 16 and f["k"] in (0.5477, 0.8888)]
    entrenamiento = sorted((f for f in filas if f["intervalo"] == "26→27"), key=lambda f: f["k"])
    diferencia = perdida_independiente(entrenamiento[0]) - perdida_independiente(entrenamiento[1])
    assert 0 < diferencia < 0.014
    assert entrenamiento[1]["k"] / entrenamiento[0]["k"] > 1.62
    prueba = sorted((f for f in filas if f["intervalo"] == "24→25"), key=lambda f: f["k"])
    rango = "–".join(f"{f['razon_area']:.2f}".replace(".", ",") for f in prueba)
    resumen = ENTREGABLE.read_text().split("## En corto", 1)[1].split("## 1.", 1)[0]
    assert rango in resumen
    assert "rejilla gruesa" in resumen and "casi empate" in resumen


def test_la_rejilla_fina_cubre_solo_los_dos_dias_con_fuego():
    # R15-R04-H20: la sensibilidad cubre 0,34–1,44, sin el corte por exceso de área del barrido original.
    sensibilidad = leer_sensibilidad()
    valores = np.asarray(sensibilidad["rejilla"])
    assert valores[0] == 0.34 and valores[-1] == 1.44
    assert np.all(np.diff(valores) > 0)
    assert np.max(valores[1:] / valores[:-1]) <= 1.1 + 1e-12
    assert set(sensibilidad["filas"]) == {"24→25", "26→27"}
    assert sensibilidad["protocolo"] == dict(variante="completo (MFE)", modo="fuego", waf=0.4, n_vecinos=16)
    for filas in sensibilidad["filas"].values():
        assert [f["k"] for f in filas] == list(valores)
        for fila in filas:
            assert np.isfinite([fila[c] for c in ("perdida", "jaccard", "razon_area", "recall", "dist_media_m")]).all()
            assert fila["perdida"] == pytest.approx(perdida_independiente(fila))


def test_los_optimos_y_la_dispersion_fina_salen_de_sus_perdidas():
    # R15-R04-H20: cada óptimo usa su día; el k transferido usa el otro y sigma tiene ddof=1.
    sensibilidad = leer_sensibilidad()
    optimos = {}
    for nombre, filas in sensibilidad["filas"].items():
        optimos[nombre] = min(filas, key=perdida_independiente)
        assert sensibilidad["optimos"][nombre] == optimos[nombre]
    esperado = abs(np.log(optimos["24→25"]["k"] / optimos["26→27"]["k"])) / np.sqrt(2)
    assert sensibilidad["sigma_lnk"] == pytest.approx(esperado)
    for nombre, transferido in sensibilidad["transferidos"].items():
        otro = next(n for n in optimos if n != nombre)
        assert transferido["entrenado_con"] == otro
        assert transferido["k"] == optimos[otro]["k"]
        fila = next(f for f in sensibilidad["filas"][nombre] if f["k"] == transferido["k"])
        assert all(transferido[c] == valor for c, valor in fila.items())


def test_el_texto_distingue_el_resultado_fino_del_protocolo_publicado():
    # R15-R04-H20: resumen, transferencia y recomendación deben mostrar la sensibilidad y su dispersión.
    sensibilidad = leer_sensibilidad()
    transferido = sensibilidad["transferidos"]["24→25"]
    texto = ENTREGABLE.read_text()
    secciones = [texto.split("## En corto", 1)[1].split("## 1.", 1)[0],
                 texto.split("### 3.3", 1)[1].split("### 3.4", 1)[0],
                 texto.split("## 6.", 1)[1].split("## 7.", 1)[0]]
    for seccion in secciones:
        assert "rejilla fina" in seccion
        for campo, decimales in (("k", 4), ("jaccard", 2), ("razon_area", 2)):
            assert f"{transferido[campo]:.{decimales}f}".replace(".", ",") in seccion
    assert f"σ(log k) = {sensibilidad['sigma_lnk']:.3f}".replace(".", ",") in texto
    assert "sensibilidad_k_revision.py" in texto
