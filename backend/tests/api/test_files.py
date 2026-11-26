"""Seam de API y CLI: además del par, una lista de archivos (las bandas en bruto), con la ventana y el offset.

La huella incluye todos los archivos y el papel de cada uno."""

import json

import pytest
from fastapi.testclient import TestClient

from tests.helpers import png_pair
from tests.inputs.test_bands import ALL, bands_tif, per_band, stack
from wildfire import cli
from wildfire.api import create_app
from wildfire.core.models import Analysis
from wildfire.inputs import InputFile
from wildfire.inputs.window import parse_window
from wildfire.pipeline import AnalysisOptions, analysis_id, files_id, read_analysis, resume_analysis


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(results_dir=tmp_path))


def post_files(client, files: list[InputFile], **data):
    uploads = [("files", (f.name, f.data, "image/tiff")) for f in files]
    return client.post("/api/analyses", files=uploads, data=data)


MULTIBAND = [InputFile("bandas.tif", bands_tif(stack(), ALL))]


def test_subir_las_bandas_da_un_analisis_medido_con_georreferencia(client):
    r = post_files(client, MULTIBAND)
    assert r.status_code == 200, r.text
    analysis = Analysis.model_validate(r.json())
    assert analysis.input_quality.render.value == "bandas originales"
    assert "generadas a partir de las bandas" in (analysis.input_quality.render.note or "")
    assert analysis.georeference is not None and analysis.georeference.source == "file"
    assert analysis.source.true_color_name == "bandas.tif"
    assert (analysis.grid.width, analysis.grid.height) == (60, 40)
    for image in (analysis.images.true_color, analysis.images.swir):
        assert client.get(f"/api/analyses/{analysis.id}/{image.path}").status_code == 200


def test_un_archivo_por_banda_tambien(client):
    r = post_files(client, per_band(stack()))
    assert r.status_code == 200, r.text


def test_la_ventana_y_el_offset_llegan_a_la_carga_y_cambian_la_huella(client):
    plain = post_files(client, MULTIBAND).json()
    windowed = post_files(client, MULTIBAND, window="px:0,0,20,10").json()
    assert (windowed["grid"]["width"], windowed["grid"]["height"]) == (20, 10)
    offset = post_files(client, MULTIBAND, reflectance_offset="-1000").json()
    assert len({plain["id"], windowed["id"], offset["id"]}) == 3


def test_la_huella_incluye_el_papel_de_cada_archivo():
    files = per_band(stack())
    b02, b03 = files[0], files[1]
    swapped = [InputFile(b03.name, b02.data), InputFile(b02.name, b03.data), *files[2:]]
    assert files_id(files, None) != files_id(swapped, None)
    # El par sigue dando la huella de siempre, la que calcula la web.
    tc, sw = png_pair()
    pair = [InputFile("tc.png", tc), InputFile("sw.png", sw)]
    assert files_id(pair, 20, AnalysisOptions()) == analysis_id(tc, sw, 20, AnalysisOptions())
    windowed = AnalysisOptions(window=parse_window("px:0,0,2,2"))
    assert files_id(files, None, windowed) != files_id(files, None)


@pytest.mark.parametrize(
    ("data", "detail"),
    [
        ({"window": "px:1,2"}, "Ventana no válida"),
        ({"reflectance_offset": "-1000", "with_pair": "1"}, "solo se aplica a las bandas"),
    ],
)
def test_lo_que_no_se_admite_da_422(client, data: dict[str, str], detail: str):
    if data.pop("with_pair", None):
        tc, sw = png_pair()
        files = {"true_color": ("tc.png", tc, "image/png"), "swir": ("sw.png", sw, "image/png")}
        r = client.post("/api/analyses", files=files, data=data)
    else:
        r = post_files(client, MULTIBAND, **data)
    assert r.status_code == 422
    assert detail in r.json()["detail"]


# La escala que se declara con las bandas, como con el par: fuera de 1–1000 m/px no se admite, aunque el
# archivo traiga su georreferencia.
@pytest.mark.parametrize("scale_m", ["0.5", "5000"])
def test_una_escala_fuera_de_rango_con_bandas_da_422_aunque_haya_georreferencia(client, scale_m: str):
    r = post_files(client, MULTIBAND, scale_m=scale_m)
    assert r.status_code == 422
    assert r.json()["detail"] == "Los metros por píxel deben ser un número entre 1 y 1000."


def test_el_par_y_las_bandas_a_la_vez_o_nada_da_422(client):
    tc, sw = png_pair()
    both = [("true_color", ("tc.png", tc, "image/png")), ("swir", ("sw.png", sw, "image/png"))]
    both.append(("files", ("bandas.tif", MULTIBAND[0].data, "image/tiff")))
    assert client.post("/api/analyses", files=both).status_code == 422
    only_tc = [("true_color", ("tc.png", tc, "image/png"))]
    assert client.post("/api/analyses", files=only_tc).status_code == 422


def test_un_analisis_de_bandas_se_rehace_con_lo_que_guardo(tmp_path):
    folder = tmp_path / "a"
    options = AnalysisOptions(reflectance_offset=-100)
    created = cli.run_analysis(per_band(stack()), None, folder, options=options)
    request = json.loads((folder / "request.json").read_text(encoding="utf-8"))
    assert [f["path"] for f in request["files"]][:2] == ["input_0.tif", "input_1.tif"]
    again = resume_analysis(folder)
    assert again.id == created.id
    assert read_analysis(folder) is not None


def test_la_cli_acepta_las_bandas_la_ventana_y_el_offset(tmp_path, capsys):
    paths = []
    for f in per_band(stack()):
        path = tmp_path / f.name
        path.write_bytes(f.data)
        paths.append(str(path))
    out = tmp_path / "out"
    argv = ["analyze", *paths, "-o", str(out), "--window", "px:0,0,30,20", "--reflectance-offset", "-1000"]
    assert cli.main(argv) == 0, capsys.readouterr().err
    analysis = read_analysis(out)
    assert analysis is not None
    assert (analysis.grid.width, analysis.grid.height) == (30, 20)
    assert cli.main(["analyze", paths[0], "-o", str(tmp_path / "x")]) == 2
    assert "Faltan las bandas" in capsys.readouterr().err
