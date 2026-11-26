"""Regresión de las cifras locales de R09; sin datos, se omite cada prueba.

uv run --with pytest --with numpy --with rasterio --with shapely --with pyproj --with scipy pytest -q research/prototipos/r9-metricas
"""

import json

import numpy as np
import pytest
import rasterio

from reference import DATA, DOCUMENT, ROOT
from reproducir import ceiling, evaluate, nbr


def case_or_skip(name):
    directory = DATA / "casos/sierra-oeste-2026-07-24" / name
    if not directory.exists() or not (DATA / "ems-emsr900/AOI03_DEL_M0").exists():
        pytest.skip("Sin casos y verdad EMS locales")
    return directory


@pytest.mark.parametrize("name,mean,c20,c40,recall", [
    ("bandas", 1.1403508771929824, 1, 1, 1),
    ("png-lineal", 7.357974079512351, 105/114, 1, 1),
    ("jpg", 7.796570570740421, 104/114, 1, 7/9),
    ("recorte-reescalado", 10.118652231705896, 71/78, 1, 8/9),
])
def test_tabla_local_y_distancias_corregidas(ref, monkeypatch, name, mean, c20, c40, recall):
    # R13-R09-H2/H3: las distancias exactas cambian medias y la exhaustividad del recorte.
    monkeypatch.chdir(ROOT)
    result, _, _ = evaluate(ref, case_or_skip(name), ["AOI03_DEL_M0"])
    assert result["front"]["mean_ref2pred_m"] == pytest.approx(mean, abs=1e-8)
    assert result["front"]["completeness"][20] == pytest.approx(c20)
    assert result["front"]["completeness"][40] == pytest.approx(c40)
    assert result["hotspots"][40]["recall"] == pytest.approx(recall)
    lines = DOCUMENT.read_text().splitlines()
    row = next(line for line in lines if line.startswith(f"| `{name}` | NBR"))
    actual = [result["area"][key] for key in ("iou", "dice", "ce", "oe", "area_err_pct")]
    expected = [float(cell.strip().replace(",", ".").replace("−", "-").replace("%", "")) for cell in row.split("|")[3:-1]]
    assert [round(x, 3) for x in actual[:4]] == expected[:4]
    assert round(actual[4], 1) == expected[4]
    row = next(line for line in lines if line.startswith(f"| `{name}` | ") and " / " in line)
    fields = [part.strip() for part in row.split("|")[1:-1]]
    assert fields[1] == f"{c20:.2f} / {c40:.2f}".replace(".", ",")
    assert fields[2] == f"{mean:.0f} m"


def test_iou_dnbr_techo_y_desfases_se_reproducen(ref, monkeypatch):
    # R13-R09-C5: confirma 0,845, el control 1/+1,5 %, el techo 0,97 y los desfases 0,93/0,89.
    directory = case_or_skip("bandas")
    prior = DATA / "sentinel2/sierra-oeste-2026/2026-07-16_S2A/bandas.tif"
    if not prior.exists():
        pytest.skip("Sin escena previa del 16 jul")
    monkeypatch.chdir(ROOT)
    result, truth, (r8, r12, valid) = evaluate(ref, directory, ["AOI03_DEL_M0"])
    assert result["domain_px"] == 883397 and result["front_px"] == 114
    assert truth["a_ref_ha"] == pytest.approx(8247.8125)
    assert result["fire_domain_px"] == 5852 and result["fire_px"] == 24047
    assert result["hotspots"]["n_ref"] == 9
    assert max(result["hotspots"]["dist_m"]) <= 10
    control = ceiling(ref, truth, directory)
    assert control["control"]["iou"] == 1
    assert control["control"]["area_err_pct"] == pytest.approx(1.5284961921721572)
    assert control["vector_unclipped_ha"] == pytest.approx(8255.738231827241)
    for shift, expected in ((0, 0.9722082805), (10, 0.9353150026), (20, 0.8914678602)):
        assert control["shifts_x_m"][str(shift)]["aggregate20_vs_vector5"] == pytest.approx(expected)
    with rasterio.open(prior) as src:
        a8, a12 = src.read((5, 7)).astype(np.float64) / 10000
    both = ref.ems_ground_truth(directory, ["AOI03_DEL_M0"], valid & (a12 != 0))
    assert ref.burned_area_metrics(nbr(a8, a12)-nbr(r8, r12) > 0.27, both)["iou"] == pytest.approx(0.8447262295007434)


def test_crs_de_los_vectores_locales_es_crs84():
    # R13-R09-C3: el CRS fijado por ems_layer coincide con las capas descargadas que usamos.
    directory = DATA / "ems-emsr900"
    if not directory.exists():
        pytest.skip("Sin vectores EMS locales")
    for product in ("AOI03_DEL_M0", "AOI02_DEL_M2", "AOI03_DEL_M2"):
        files = list((directory/product).glob("*.json"))
        if not files:
            pytest.skip(f"Sin capas locales de {product}")
        for path in files:
            content = json.loads(path.read_text())
            if "features" in content:
                assert content["crs"]["properties"]["name"].endswith("CRS84")
