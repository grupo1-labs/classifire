"""API: subir otra vez un par ya analizado, con el registro de verdad y una biblioteca de prueba.

La web sigue viendo lo guardado hasta que haya algo mejor: la subida solo relanza lo que puede acabar de otra
forma, sin rehacer el resultado básico ni volver a situar en el mapa.
"""

from dataclasses import dataclass, field
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.api.test_registration_extra import QUERY, post
from tests.registration.synthetic import texture
from tests.registration.test_library import SIERRA, write_scene
from wildfire import pipeline
from wildfire.api import app as api_app
from wildfire.api import create_app
from wildfire.core.models import Analysis
from wildfire.core.scene import Georeference, Scene
from wildfire.extras import (
    Applied,
    ExtraContext,
    MapImagesExtra,
    NewBurnedAreaExtra,
    NotApplicable,
    RegistrationExtra,
    Requirements,
)
from wildfire.registration import prepare_library

ALL = {"external_sources": ["all"], "date": "2026-07-24"}
NEEDS_PREVIOUS_SCENE = Requirements(external_sources=("previous_scene",), georeference=True)
NO_PREVIOUS_SCENE = "falta una escena Sentinel-2 anterior de la zona"


@pytest.fixture(scope="module")
def prepared(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("biblioteca")
    write_scene(root / "sentinel2" / SIERRA.scene, texture())
    prepare_library([SIERRA], root / "sentinel2", root / "preparada")
    return root / "preparada"


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(results_dir=tmp_path / "resultados"))


@pytest.fixture
def written(monkeypatch) -> list[Analysis]:
    """Cada análisis que se escribe en disco, en orden: lo que la web puede ver al consultarlo. Con
    TestClient, el segundo plano acaba antes de que vuelva la subida: una consulta no vería lo de en medio."""
    seen: list[Analysis] = []
    write = pipeline.write_analysis

    def spy(folder: Path, analysis: Analysis) -> None:
        seen.append(analysis)
        write(folder, analysis)

    monkeypatch.setattr(pipeline, "write_analysis", spy)
    monkeypatch.setattr(api_app, "write_analysis", spy)
    return seen


@dataclass(frozen=True)
class Previous:
    """Extra de prueba que, como el área nueva, necesita la escena anterior y la georreferencia: no aplica
    mientras no se baje la escena de su caja (`downloaded[0]`). Apunta la georreferencia con la que se
    ejecuta."""

    name: str = "antes"
    requirements: Requirements = NEEDS_PREVIOUS_SCENE
    budget_s: float | None = None
    downloaded: list[bool] = field(default_factory=lambda: [False])
    unreadable: list[bool] = field(default_factory=lambda: [False])
    ran_with: list[Georeference | None] = field(default_factory=list)

    def check(self, scene: Scene) -> NotApplicable | None:
        if self.unreadable[0]:
            raise OSError("no se puede leer la escena anterior")
        return None if self.downloaded[0] else NotApplicable(NO_PREVIOUS_SCENE)

    def run(self, scene: Scene, analysis: Analysis, context: ExtraContext) -> Applied:
        self.ran_with.append(scene.georeference)
        return Applied(analysis)


def extra(analysis: dict, name: str) -> dict:
    return next(e for e in analysis["extras"] if e["name"] == name)


def statuses(analysis: dict) -> dict[str, str]:
    return {e["name"]: e["status"] for e in analysis["extras"]}


def test_subir_otra_vez_un_par_situado_en_el_mapa_no_lo_quita_si_al_area_nueva_le_sigue_faltando_la_escena(
    client, monkeypatch, prepared, tmp_path, written
):
    # Como Ávila-Madrid en la demo: situado en el mapa y sin la escena anterior de su caja para el área nueva.
    extras = (
        RegistrationExtra(entries=[SIERRA], prepared_dir=prepared),
        MapImagesExtra(),
        NewBurnedAreaExtra(folder=tmp_path / "sin-escenas"),
    )
    monkeypatch.setattr(pipeline, "EXTRAS", extras)
    url = f"/api/analyses/{post(client, QUERY, **ALL).json()['id']}"
    saved = client.get(url).json()
    assert saved["georeference"]["source"] == "registration"
    new_area = extra(saved, "new_burned_area")
    assert new_area["status"] == "not_applicable"
    assert new_area["reason"].startswith(f"{NO_PREVIOUS_SCENE}. Para arreglarlo: ")

    written.clear()
    # La subida no trae la escena anterior: nada puede acabar de otra forma, y devuelve lo guardado tal cual.
    assert post(client, QUERY, **ALL).json() == saved
    assert written == []  # ni se reescribe: la web sigue viendo lo guardado
    assert client.get(url).json() == saved


def test_si_se_baja_la_escena_anterior_entre_dos_subidas_la_segunda_la_usa_sin_volver_a_situar_en_el_mapa(
    client, monkeypatch, prepared, written
):
    previous = Previous()
    extras = (RegistrationExtra(entries=[SIERRA], prepared_dir=prepared), MapImagesExtra(), previous)
    monkeypatch.setattr(pipeline, "EXTRAS", extras)
    url = f"/api/analyses/{post(client, QUERY, **ALL).json()['id']}"
    saved = client.get(url).json()
    assert statuses(saved) == {"registration": "done", "map_images": "done", "antes": "not_applicable"}

    previous.downloaded[0] = True  # lo que deja `scripts/descargar_escenas.py`
    written.clear()
    again = post(client, QUERY, **ALL).json()
    assert statuses(again) == {"registration": "done", "map_images": "done", "antes": "pending"}
    assert again["georeference"] == saved["georeference"]
    later = client.get(url).json()
    assert statuses(later) == {"registration": "done", "map_images": "done", "antes": "done"}
    # Con la georreferencia guardada: el registro no se repite, y sus segundos son los de la primera subida.
    assert extra(later, "registration") == extra(saved, "registration")
    assert later["georeference"] == saved["georeference"]
    (geo,) = previous.ran_with
    assert geo is not None and list(geo.transform) == saved["georeference"]["transform"]
    assert [a for a in written if a.georeference is None] == []


def test_si_la_comprobacion_de_un_extra_falla_al_subir_otra_vez_el_par_la_subida_no_da_un_500(
    client, monkeypatch
):
    previous = Previous(requirements=Requirements(external_sources=("previous_scene",)))
    monkeypatch.setattr(pipeline, "EXTRAS", (previous,))
    url = f"/api/analyses/{post(client, QUERY, **ALL).json()['id']}"
    assert statuses(client.get(url).json()) == {"antes": "not_applicable"}

    previous.unreadable[0] = True
    r = post(client, QUERY, **ALL)
    assert r.status_code == 200
    assert statuses(r.json()) == {"antes": "pending"}
    # La vuelve a mirar el ejecutor, que lo deja fallado con el motivo, como en el resultado básico.
    later = extra(client.get(url).json(), "antes")
    assert (later["status"], later["reason"]) == ("failed", "OSError: no se puede leer la escena anterior")


def test_tras_no_reconozco_la_zona_la_subida_relanza_el_registro_sin_rehacer_el_resultado_basico(
    client, monkeypatch, prepared, written
):
    # Una biblioteca sin esa zona (aquí, sin ninguna); añadirla es ponerla en la lista y prepararla.
    without_zone = (RegistrationExtra(entries=[], prepared_dir=prepared), MapImagesExtra())
    monkeypatch.setattr(pipeline, "EXTRAS", without_zone)
    url = f"/api/analyses/{post(client, QUERY, external_sources=['reference_library']).json()['id']}"
    rejected = client.get(url).json()
    assert extra(rejected, "registration")["reason"].startswith("no reconozco la zona (")
    assert extra(rejected, "map_images")["reason"] == "necesita georreferencia"

    extras = (RegistrationExtra(entries=[SIERRA], prepared_dir=prepared), MapImagesExtra())
    monkeypatch.setattr(pipeline, "EXTRAS", extras)
    written.clear()
    again = post(client, QUERY, external_sources=["reference_library"]).json()
    # Lo que espera a la georreferencia se mira en su turno.
    assert statuses(again) == {"registration": "pending", "map_images": "pending"}
    later = client.get(url).json()
    assert later["georeference"]["reference_scene"] == "Sierra sintética"
    assert statuses(later) == {"registration": "done", "map_images": "done"}
    # Mientras tanto, la web ve lo que había, con el registro pendiente, hasta que llega el mapa.
    before = {key: value for key, value in rejected.items() if key != "extras"}
    assert [a.model_dump(mode="json", exclude={"extras"}) for a in written if a.georeference is None] == [
        before
    ]
    assert later["timings"] == rejected["timings"]


def test_tras_un_reinicio_terminar_los_extras_pendientes_no_quita_el_mapa(
    tmp_path, monkeypatch, prepared, written
):
    extras = (RegistrationExtra(entries=[SIERRA], prepared_dir=prepared), MapImagesExtra())
    monkeypatch.setattr(pipeline, "EXTRAS", extras)
    results = tmp_path / "resultados"
    id_ = post(TestClient(create_app(results_dir=results)), QUERY, external_sources=["all"]).json()["id"]
    saved = pipeline.read_analysis(results / id_)
    assert saved is not None and saved.georeference is not None
    # El servidor se reinició con el mapa ya situado y sus imágenes sin hacer.
    interrupted = [
        e.model_copy(update={"status": "pending", "reason": None, "seconds": None})
        if e.name == "map_images"
        else e
        for e in saved.extras
    ]
    interrupted_saved = saved.model_copy(update={"extras": interrupted, "map_images": None})
    pipeline.write_analysis(results / id_, interrupted_saved)

    written.clear()
    restarted = TestClient(create_app(results_dir=results))  # sin ejecutor en marcha
    url = f"/api/analyses/{id_}"
    assert restarted.get(url).json()["georeference"] is not None  # lo que había, y lo relanza
    later = restarted.get(url).json()
    assert statuses(later) == {"registration": "done", "map_images": "done"}
    assert later["map_images"] is not None
    assert extra(later, "registration") == saved.extras[0].model_dump(mode="json")  # no se repite
    assert [a for a in written if a.georeference is None] == []
