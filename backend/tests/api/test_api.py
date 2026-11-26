import functools
from dataclasses import dataclass, field

import pytest
from fastapi.testclient import TestClient

from tests.helpers import png_pair
from wildfire import pipeline
from wildfire.api import create_app
from wildfire.core.analysis import analyze
from wildfire.core.detectors import DetectionContext, NotApplicable, Requirements
from wildfire.core.models import SCHEMA_VERSION, Analysis, LayerKind
from wildfire.core.scene import Scene
from wildfire.pipeline import AnalysisOptions, analysis_id


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(results_dir=tmp_path))


@dataclass(frozen=True)
class Spy:
    """Detector de prueba: apunta la escena y el contexto que le llegan, y no detecta nada."""

    kind: LayerKind = "burned_area"
    name: str = "spy"
    requirements: Requirements = field(default_factory=Requirements)
    calls: list[tuple[Scene, DetectionContext]] = field(default_factory=list)

    def detect(self, scene: Scene, context: DetectionContext) -> NotApplicable:
        self.calls.append((scene, context))
        return NotApplicable("Solo apunta lo que recibe.")


def post(client, tc: bytes, sw: bytes, **data):
    files = {"true_color": ("tc.png", tc, "image/png"), "swir": ("sw.png", sw, "image/png")}
    return client.post("/api/analyses", files=files, data=data)


def test_subir_dos_png_devuelve_un_analisis_valido(client):
    r = post(client, *png_pair())
    assert r.status_code == 200, r.text
    analysis = Analysis.model_validate(r.json())
    assert analysis.source.true_color_name == "tc.png"


def test_el_get_del_mismo_id_devuelve_lo_mismo(client):
    created = post(client, *png_pair()).json()
    r = client.get(f"/api/analyses/{created['id']}")
    assert r.status_code == 200
    assert r.json() == created


def test_las_mismas_imagenes_dan_el_mismo_id(client):
    pair = png_pair(seed=1)
    assert post(client, *pair).json()["id"] == post(client, *pair).json()["id"]
    assert post(client, *pair).json()["id"] != post(client, *pair, scale_m="20").json()["id"]


def test_se_sirven_los_archivos_de_la_carpeta(client):
    tc, sw = png_pair()
    analysis = post(client, tc, sw).json()
    r = client.get(f"/api/analyses/{analysis['id']}/{analysis['images']['true_color']['path']}")
    assert r.status_code == 200 and r.content == tc
    assert client.get(f"/api/analyses/{analysis['id']}/analysis.json").json()["id"] == analysis["id"]
    assert client.get(f"/api/analyses/{analysis['id']}/..%2F..%2Fetc").status_code == 404


def test_la_consulta_de_analysis_json_sin_extras_pendientes_no_valida_el_analisis(client, monkeypatch):
    # La web lo consulta cada segundo mientras queden extras: validar 3–4 MB cuesta ~0,1 s cada vez.
    created = post(client, *png_pair(seed=3)).json()
    assert all(e["status"] != "pending" for e in created["extras"])
    validations: list[object] = []
    validate = Analysis.model_validate_json
    monkeypatch.setattr(
        Analysis, "model_validate_json", lambda data, **kw: validations.append(1) or validate(data, **kw)
    )
    r = client.get(f"/api/analyses/{created['id']}/analysis.json")
    assert r.status_code == 200 and r.json() == created
    assert validations == []


def test_con_la_web_compilada_los_precalculados_salen_de_donde_los_deja_precompute(tmp_path):
    # Así `make serve`, que no compila, enseña el plan B al día aunque `dist/` sea de antes.
    web, precomputed = tmp_path / "dist", tmp_path / "public" / "results"
    (web / "results").mkdir(parents=True)
    precomputed.mkdir(parents=True)
    (web / "index.html").write_text("<html>la web</html>", encoding="utf-8")
    (web / "results" / "index.json").write_text('{"de": "la compilación"}', encoding="utf-8")
    (precomputed / "index.json").write_text('{"de": "precompute"}', encoding="utf-8")
    client = TestClient(create_app(results_dir=tmp_path / "api", web_dir=web, precomputed_dir=precomputed))
    assert client.get("/results/index.json").json() == {"de": "precompute"}
    assert client.get("/").text == "<html>la web</html>"


def test_un_id_desconocido_da_404(client):
    assert client.get("/api/analyses/0123456789abcdef").status_code == 404
    assert client.get("/api/analyses/no-es-un-id").status_code == 404


def test_una_entrada_no_admitida_da_422_con_un_mensaje_en_castellano(client):
    _, sw = png_pair()
    r = post(client, b"esto no es una imagen", sw)
    assert r.status_code == 422
    assert "PNG" in r.json()["detail"]


def test_un_analisis_guardado_de_otra_version_del_contrato_se_recalcula(client, tmp_path):
    first = post(client, *png_pair(seed=7)).json()
    path = tmp_path / first["id"] / "analysis.json"
    current = f'"schema_version":"{SCHEMA_VERSION}"'
    assert current in path.read_text(encoding="utf-8")
    path.write_text(path.read_text(encoding="utf-8").replace(current, '"schema_version":"0.9"'))
    again = post(client, *png_pair(seed=7))
    assert again.status_code == 200 and again.json()["schema_version"] == SCHEMA_VERSION == "1.9.0"


def test_un_analisis_guardado_por_otra_version_del_codigo_se_recalcula(client, tmp_path, monkeypatch):
    # P. ej., el detector de fuego ha cambiado: las mismas imágenes con las mismas opciones dan la misma
    # huella, pero la caché no puede servir lo que calculó el detector de antes.
    first = post(client, *png_pair(seed=8)).json()
    path = tmp_path / first["id"] / "analysis.json"
    saved = Analysis.model_validate_json(path.read_text(encoding="utf-8"))
    path.write_text(saved.model_copy(update={"warnings": ["guardado"]}).model_dump_json(), encoding="utf-8")
    assert post(client, *png_pair(seed=8)).json()["warnings"] == ["guardado"]  # mismo código: caché
    monkeypatch.setattr(pipeline, "CODE_VERSION", "otro código")
    again = post(client, *png_pair(seed=8)).json()
    assert again["id"] == first["id"] and again["warnings"] != ["guardado"]
    assert client.get(f"/api/analyses/{first['id']}").json()["warnings"] == again["warnings"]


def test_sin_escala_la_respuesta_trae_la_escala_supuesta_y_sin_pluma_ninguna_direccion(client):
    analysis = post(client, *png_pair()).json()
    assert analysis["assumed_scale_m"] == 20
    assert analysis["smoke_direction"] is None
    assert post(client, *png_pair(), scale_m="20").json()["assumed_scale_m"] is None


# La escala, de 1 a 1000 m/px: fuera de ahí, la API dice lo mismo que la carga, la CLI y la web. El rango sale
# en el OpenAPI, y de ahí lo lee la web.
@pytest.mark.parametrize("scale_m", ["0.5", "5000", "nan"])
def test_una_escala_fuera_de_1_a_1000_m_da_422_con_el_texto_de_la_carga(client, scale_m: str):
    r = post(client, *png_pair(), scale_m=scale_m)
    assert r.status_code == 422
    assert r.json()["detail"] == "Los metros por píxel deben ser un número entre 1 y 1000."


@pytest.mark.parametrize("scale_m", ["1", "1000"])
def test_los_extremos_de_la_escala_se_admiten(client, scale_m: str):
    r = post(client, *png_pair(), scale_m=scale_m)
    assert r.status_code == 200, r.text
    assert r.json()["scale_m"] == float(scale_m)


def test_el_openapi_publica_el_rango_de_la_escala(client):
    body = client.get("/openapi.json").json()["components"]["schemas"]["Body_create_analysis"]
    scale = body["properties"]["scale_m"]
    assert (scale["minimum"], scale["maximum"]) == (1, 1000)


def test_las_mismas_imagenes_con_otras_opciones_dan_otro_analisis(client):
    pair = png_pair(seed=2)
    default = post(client, *pair).json()["id"]
    explicit = post(client, *pair, swir_composite="B12-B8A-B04", main_fire_only="true").json()["id"]
    all_burned = post(client, *pair, main_fire_only="false").json()["id"]
    assert explicit == default
    assert all_burned != default


def test_la_composicion_y_la_cercania_llegan_hasta_los_detectores(client, monkeypatch):
    spy = Spy()
    monkeypatch.setattr(pipeline, "analyze", functools.partial(analyze, detectors=(spy,)))
    # Como cuando el 15 admita otra composición: la declarada tiene que llegar a la escena.
    monkeypatch.setattr(pipeline, "SWIR_COMPOSITES", ("B12-B8A-B04", "B12-B11-B8A"))
    r = post(client, *png_pair(), swir_composite="B12-B11-B8A", main_fire_only="false")
    assert r.status_code == 200, r.text
    ((scene, context),) = spy.calls
    assert scene.swir_composite == "B12-B11-B8A"
    assert context.main_fire_only is False


def test_con_las_opciones_por_defecto_la_huella_es_la_que_calcula_la_web():
    # Los mismos valores que comprueba frontend/src/data/analysisId.test.ts (plan B sin API).
    assert analysis_id(b"abc", b"defg", None) == "7ca97de704c0c8c5"
    assert analysis_id(b"abc", b"defg", 20, AnalysisOptions()) == "7b13608d8ecfd01b"
    assert analysis_id(b"abc", b"defg", 20.5) == "3a6f102d4bb2545b"
    assert analysis_id(b"abc", b"defg", 20, AnalysisOptions(main_fire_only=False)) != "7b13608d8ecfd01b"


def test_una_composicion_swir_desconocida_da_422_y_dice_que_no_se_admite_todavia(client):
    r = post(client, *png_pair(), swir_composite="B12-B11-B8A")
    assert r.status_code == 422
    assert "no admitida todavía" in r.json()["detail"]
    assert "B12-B8A-B04" in r.json()["detail"]


def test_la_hora_declarada_va_en_utc_con_la_fecha_y_sin_ella_da_422(client):
    analysis = post(client, *png_pair(), date="2026-07-24", time="11:20").json()
    assert analysis["acquisition_date"] == {
        "value": "2026-07-24",
        "source": "declared",
        "time": {"utc": "11:20:00", "source": "declared"},
    }
    r = post(client, *png_pair(), time="11:20")
    assert r.status_code == 422 and "con la fecha" in r.json()["detail"]
    r = post(client, *png_pair(), date="2026-07-24", time="13h20")
    assert r.status_code == 422 and "HH:MM" in r.json()["detail"]
