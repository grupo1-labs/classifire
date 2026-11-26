"""Regresiones con datos locales: recalculan la salida, no leen cifras esperadas del JSON."""

from pathlib import Path
import json
import numpy as np
import pytest
from PIL import Image
from metodo import analizar_rgb, diferencia, media_circular

AQUI = Path(__file__).resolve().parent
DATOS = AQUI.parents[2] / "data/external"


@pytest.fixture(autouse=True)
def exigir_datos_externos():
    if not (DATOS / "sentinel2").exists() or not (DATOS / "casos").exists():
        pytest.skip("Faltan las imágenes externas del catálogo")


@pytest.mark.parametrize("dia,sat", [(24, "S2C"), (26, "S2A")])
def test_consenso_frente_al_sondeo(dia, sat):
    carpeta = DATOS / f"sentinel2/sierra-oeste-2026/2026-07-{dia}_{sat}"
    tc = np.asarray(Image.open(carpeta / "true_color.png").convert("RGB"))
    sw = np.asarray(Image.open(carpeta / "swir.png").convert("RGB"))
    r = analizar_rgb(tc, sw)
    d = json.loads((AQUI / "datos/referencias.json").read_text())
    niveles = [n for n in d["radiosondeo"]["sondeos"][f"{dia}jul"]["niveles"] if n["presion_hpa"] in (850, 700)]
    desde, _ = media_circular([n["direccion_desde_grados"] for n in niveles], [n["velocidad_ms"] for n in niveles])
    # ±30°: comparación regional a 66–94 km, frente extenso y plumeo integrado.
    # La convergencia de cuadrícula varía ~0,2° en el área; -1° basta para esta prueba.
    assert len(r["plumas"]) == 2
    assert diferencia((r["consenso_grados"] + 180 - 1) % 360, desde) < 30
    assert r["mascara_nativa"].shape == tc.shape[:2]


@pytest.mark.parametrize(
    "nombre",
    [
        "sierra-oeste-2026/2026-07-16_S2A",
        "sierra-oeste-2026/2026-07-29_S2B",
        "sierra-oeste-2026/2026-08-08_S2B",
        "tres-cantos-2025/2025-08-13_S2B",
    ],
)
def test_controles_sin_pluma(nombre):
    carpeta = DATOS / "sentinel2" / nombre
    tc = np.asarray(Image.open(carpeta / "true_color.png").convert("RGB"))
    sw = np.asarray(Image.open(carpeta / "swir.png").convert("RGB"))
    r = analizar_rgb(tc, sw)
    assert r["estado"] == "sin pluma" and r["consenso_grados"] is None


@pytest.mark.parametrize("dia", [24, 26])
def test_swir_sin_rojo_visible(dia):
    carpeta = DATOS / f"casos/sierra-oeste-2026-07-{dia}/swir-b12-b11-b8a"
    tc = np.asarray(Image.open(carpeta / "true_color.png").convert("RGB"))
    sw = np.asarray(Image.open(carpeta / "swir.png").convert("RGB"))
    r = analizar_rgb(tc, sw, composicion="B12-B11-B8A")
    assert r["relativo"] and len(r["plumas"]) == 2
    # Detecta tanto la mezcla errónea de bandas como la fusión del modo relativo.
    assert diferencia(r["consenso_grados"], 59 if dia == 24 else 162) < 5


def test_nubes_reales_no_producen_direccion():
    carpeta = DATOS / "sentinel2/sierra-oeste-2026/2026-07-23_S2A"
    tc = np.asarray(Image.open(carpeta / "true_color.png").convert("RGB"))
    sw = np.asarray(Image.open(carpeta / "swir.png").convert("RGB"))
    r = analizar_rgb(tc, sw)
    assert r["estado"] == "sin pluma"
    assert r["nube"].sum() > 10000  # La ausencia de salida no basta: debe detectar nubes.
