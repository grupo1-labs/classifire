"""API: el ciclo de los extras (ADR 0008), las fuentes externas permitidas y la fecha."""

import json
import threading
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from tests.helpers import png_pair
from tests.inputs import synthetic as syn
from wildfire import pipeline
from wildfire.api import app as api_app
from wildfire.api import create_app
from wildfire.core.analysis import analyze
from wildfire.core.models import AcquisitionDate, Analysis
from wildfire.core.scene import Georeference, Scene
from wildfire.core.timing import Stopwatch
from wildfire.extras import Applied, ExtraContext, NotApplicable, Requirements
from wildfire.pipeline import AnalysisOptions, analysis_id, parse_external_sources


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(results_dir=tmp_path))


@dataclass(frozen=True)
class Stamp:
    """Extra de prueba: deja un aviso con su nombre y lo que ve escrito en la carpeta al empezar."""

    name: str
    requirements: Requirements = field(default_factory=Requirements)
    budget_s: float | None = None
    missing: NotApplicable | None = None

    def check(self, scene: Scene) -> NotApplicable | None:
        return self.missing

    def run(self, scene: Scene, analysis: Analysis, context: ExtraContext) -> Applied:
        on_disk = json.loads((context.folder / "analysis.json").read_text(encoding="utf-8"))
        seen = ", ".join(f"{e['name']}={e['status']}" for e in on_disk["extras"])
        return Applied(
            analysis.model_copy(update={"warnings": [*analysis.warnings, f"{self.name} vio {seen}"]})
        )


@dataclass(frozen=True)
class Boom(Stamp):
    """Extra de prueba que lanza una excepción."""

    def run(self, scene: Scene, analysis: Analysis, context: ExtraContext) -> Applied:
        raise ValueError("se rompe a propósito")


@dataclass(frozen=True)
class Flaky(Stamp):
    """Extra de prueba que falla mientras `broken[0]`, como con la biblioteca a medio copiar."""

    broken: list[bool] = field(default_factory=lambda: [True])

    def run(self, scene: Scene, analysis: Analysis, context: ExtraContext) -> Applied:
        if self.broken[0]:
            raise OSError("la biblioteca está a medio copiar")
        return super().run(scene, analysis, context)


GEOREFERENCE = Georeference(
    crs="EPSG:32630",
    transform=(20, 0, 380000, 0, -20, 4480000),
    source="registration",
    residual_m=5.0,
    inliers=40,
    reference_scene="Sierra de prueba",
)


@dataclass(frozen=True)
class Locate(Stamp):
    """Extra de prueba que, como el registro, deja la escena con georreferencia para los siguientes y vuelve
    a analizarla con ella: así queda también en el análisis (ADR 0009)."""

    def run(self, scene: Scene, analysis: Analysis, context: ExtraContext) -> Applied:
        located = replace(scene, georeference=GEOREFERENCE)
        again = analyze(
            located,
            analysis_id=analysis.id,
            images=analysis.images,
            stopwatch=Stopwatch(),
            main_fire_only=context.main_fire_only,
        )
        return Applied(again, scene=located)


def post(client, tc: bytes, sw: bytes, **data):
    files = {"true_color": ("tc.png", tc, "image/png"), "swir": ("sw.png", sw, "image/png")}
    return client.post("/api/analyses", files=files, data=data)


def statuses(analysis: dict) -> dict[str, str]:
    return {e["name"]: e["status"] for e in analysis["extras"]}


def test_la_creacion_devuelve_el_basico_con_los_extras_pendientes_y_la_consulta_los_ve_terminados(
    client, monkeypatch
):
    monkeypatch.setattr(pipeline, "EXTRAS", (Stamp("primero"), Boom("roto"), Stamp("ultimo")))
    created = post(client, *png_pair()).json()
    assert statuses(created) == {"primero": "pending", "roto": "pending", "ultimo": "pending"}
    assert [e["seconds"] for e in created["extras"]] == [None, None, None]

    later = client.get(f"/api/analyses/{created['id']}").json()
    assert statuses(later) == {"primero": "done", "roto": "failed", "ultimo": "done"}
    roto = later["extras"][1]
    assert roto["reason"] == "ValueError: se rompe a propósito"
    assert all(e["seconds"] >= 0 for e in later["extras"])
    # El ejecutor reescribe el análisis tras cada extra: el último ya ve en disco cómo acabaron los otros.
    assert later["warnings"][-2:] == [
        "primero vio primero=pending, roto=pending, ultimo=pending",
        "ultimo vio primero=done, roto=failed, ultimo=pending",
    ]
    assert later["timings"] == created["timings"]  # siguen siendo los del resultado básico


def test_un_extra_que_no_aplica_lo_dice_ya_en_la_creacion_con_su_motivo_y_su_comando(client, monkeypatch):
    missing = NotApplicable(
        "la biblioteca de referencia no está preparada", command="wildfire library prepare"
    )
    monkeypatch.setattr(pipeline, "EXTRAS", (Stamp("registro", missing=missing),))
    (extra,) = post(client, *png_pair()).json()["extras"]
    assert extra == {
        "name": "registro",
        "status": "not_applicable",
        "reason": "la biblioteca de referencia no está preparada. Para arreglarlo: wildfire library prepare",
        "seconds": None,
    }


def test_un_extra_que_necesita_una_fuente_externa_solo_se_ejecuta_si_esta_permitida(client, monkeypatch):
    monkeypatch.setattr(pipeline, "EXTRAS", (Stamp("ems", Requirements(external_sources=("ems",))),))
    (extra,) = post(client, *png_pair(seed=3)).json()["extras"]
    assert extra["status"] == "not_applicable"
    assert extra["reason"] == "necesita permiso para usar Copernicus EMS (datos externos)"
    created = post(client, *png_pair(seed=3), external_sources=["ems"]).json()
    assert statuses(created) == {"ems": "pending"}
    assert statuses(client.get(f"/api/analyses/{created['id']}").json()) == {"ems": "done"}


def test_los_extras_detras_de_uno_pendiente_esperan_a_la_escena_que_les_deja(client, monkeypatch):
    needs_geo = Stamp("mapa", Requirements(georeference=True))
    monkeypatch.setattr(pipeline, "EXTRAS", (needs_geo,))
    (extra,) = post(client, *png_pair(seed=4)).json()["extras"]
    assert (extra["status"], extra["reason"]) == ("not_applicable", "necesita georreferencia")

    monkeypatch.setattr(pipeline, "EXTRAS", (Locate("situar"), needs_geo))
    created = post(client, *png_pair(seed=5)).json()
    assert statuses(created) == {"situar": "pending", "mapa": "pending"}
    assert statuses(client.get(f"/api/analyses/{created['id']}").json()) == {"situar": "done", "mapa": "done"}


def test_un_extra_que_pasa_de_su_presupuesto_lo_avisa_y_queda_hecho(client, monkeypatch):
    monkeypatch.setattr(pipeline, "EXTRAS", (Stamp("lento", budget_s=0.0),))
    created = post(client, *png_pair(seed=6)).json()
    (extra,) = client.get(f"/api/analyses/{created['id']}").json()["extras"]
    assert extra["status"] == "done"
    assert extra["reason"].startswith("ha tardado ") and extra["reason"].endswith(
        "más que su presupuesto (0 s)"
    )


def interrupt(folder: Path, *names: str) -> None:
    """Deja en `pending` los extras del análisis guardado (todos, o los que se nombren), como si el
    servidor se hubiera reiniciado antes de terminarlos."""
    saved = pipeline.read_analysis(folder)
    assert saved is not None
    extras = [
        e.model_copy(update={"status": "pending", "reason": None, "seconds": None})
        if not names or e.name in names
        else e
        for e in saved.extras
    ]
    pipeline.write_analysis(folder, saved.model_copy(update={"extras": extras, "warnings": []}))


@pytest.mark.parametrize("route", ["/api/analyses/{id}", "/api/analyses/{id}/analysis.json"])
def test_tras_un_reinicio_los_extras_pendientes_se_relanzan_al_volver_a_pedirlos(
    tmp_path, monkeypatch, route
):
    monkeypatch.setattr(pipeline, "EXTRAS", (Stamp("primero"),))
    created = post(TestClient(create_app(results_dir=tmp_path)), *png_pair(seed=7)).json()
    interrupt(tmp_path / created["id"])

    restarted = TestClient(create_app(results_dir=tmp_path))  # sin ejecutor en marcha
    url = route.format(id=created["id"])
    assert statuses(restarted.get(url).json()) == {"primero": "pending"}  # lo que había, y lo relanza
    again = restarted.get(url).json()
    assert statuses(again) == {"primero": "done"}
    assert again["warnings"][-1] == "primero vio primero=pending"


def test_al_relanzar_cada_extra_encuentra_la_escena_que_le_dejaron_los_anteriores(tmp_path, monkeypatch):
    monkeypatch.setattr(
        pipeline, "EXTRAS", (Locate("situar"), Stamp("mapa", Requirements(georeference=True)))
    )
    created = post(TestClient(create_app(results_dir=tmp_path)), *png_pair(seed=13)).json()
    interrupt(tmp_path / created["id"], "mapa")  # se reinició con "situar" hecho y "mapa" sin hacer

    restarted = TestClient(create_app(results_dir=tmp_path))
    restarted.get(f"/api/analyses/{created['id']}")
    again = restarted.get(f"/api/analyses/{created['id']}").json()
    assert statuses(again) == {"situar": "done", "mapa": "done"}


def test_un_extra_cuya_comprobacion_falla_no_se_lleva_por_delante_el_resultado_basico(client, monkeypatch):
    @dataclass(frozen=True)
    class BrokenCheck(Stamp):
        def check(self, scene: Scene) -> NotApplicable | None:
            raise OSError("no se puede leer la biblioteca")

    monkeypatch.setattr(pipeline, "EXTRAS", (BrokenCheck("roto"), Stamp("siguiente")))
    r = post(client, *png_pair(seed=11))
    assert r.status_code == 200
    assert statuses(r.json()) == {"roto": "pending", "siguiente": "pending"}
    later = client.get(f"/api/analyses/{r.json()['id']}").json()
    assert statuses(later) == {"roto": "failed", "siguiente": "done"}
    assert later["extras"][0]["reason"] == "OSError: no se puede leer la biblioteca"


def test_mientras_se_reescribe_el_analisis_quien_lo_lee_nunca_lo_ve_a_medias(client, tmp_path):
    folder = tmp_path / post(client, *png_pair(seed=14)).json()["id"]
    saved = pipeline.read_analysis(folder)
    assert saved is not None
    stop, errors = threading.Event(), []

    def rewrite() -> None:  # dos escritores a la vez, como el ejecutor y una subida del mismo par
        try:
            while not stop.is_set():
                pipeline.write_analysis(folder, saved)
        except OSError as e:
            errors.append(e)

    writers = [threading.Thread(target=rewrite) for _ in range(2)]
    for writer in writers:
        writer.start()
    try:
        misses = sum(pipeline.read_analysis(folder) is None for _ in range(2000))
    finally:
        stop.set()
        for writer in writers:
            writer.join()
    assert (misses, errors) == (0, [])


def test_si_la_fecha_declarada_no_es_la_de_los_metadatos_gana_la_de_los_metadatos(client, monkeypatch):
    load = pipeline.load

    def with_file_date(*args, **kwargs) -> Scene:  # como una carga que lee la fecha de adquisición
        found = AcquisitionDate(value=date(2026, 7, 24), source="file")
        return replace(load(*args, **kwargs), acquisition_date=found)

    monkeypatch.setattr(pipeline, "load", with_file_date)
    analysis = post(client, *png_pair(seed=12), date="2026-07-16").json()
    # Sin la hora en los metadatos ni coordenadas, la de paso de Sentinel-2 por Madrid.
    assert analysis["acquisition_date"] == {
        "value": "2026-07-24",
        "source": "file",
        "time": {"utc": "11:15:00", "source": "approximate"},
    }
    # Entre los de la carga: el par aleatorio de prueba también trae el aviso del B04 que no cuadra.
    assert (
        "La fecha declarada (2026-07-16) no es la de los metadatos (2026-07-24): se usa la de los metadatos."
    ) in analysis["warnings"]
    same = post(client, *png_pair(seed=12), date="2026-07-24").json()
    assert same["acquisition_date"]["source"] == "file"
    assert not any("fecha declarada" in w for w in same["warnings"])


def test_subir_otra_vez_el_mismo_par_tambien_relanza_los_extras_pendientes(client, tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "EXTRAS", (Stamp("primero"),))
    created = post(client, *png_pair(seed=8)).json()
    interrupt(tmp_path / created["id"])
    assert statuses(post(client, *png_pair(seed=8)).json()) == {"primero": "pending"}
    assert statuses(client.get(f"/api/analyses/{created['id']}").json()) == {"primero": "done"}


def test_subir_otra_vez_el_mismo_par_relanza_los_extras_que_han_fallado(client, monkeypatch):
    flaky = Flaky("situar")
    monkeypatch.setattr(pipeline, "EXTRAS", (flaky, Stamp("mapa")))
    url = f"/api/analyses/{post(client, *png_pair(seed=15)).json()['id']}"
    assert statuses(client.get(url).json()) == {"situar": "failed", "mapa": "done"}

    flaky.broken[0] = False
    assert statuses(post(client, *png_pair(seed=15)).json()) == {"situar": "pending", "mapa": "pending"}
    assert statuses(client.get(url).json()) == {"situar": "done", "mapa": "done"}


def test_al_relanzar_los_extras_la_subida_los_deja_pendientes_en_disco_antes_de_responder(
    client, monkeypatch
):
    flaky = Flaky("situar")
    monkeypatch.setattr(pipeline, "EXTRAS", (flaky, Stamp("mapa")))
    url = f"/api/analyses/{post(client, *png_pair(seed=17)).json()['id']}/analysis.json"
    flaky.broken[0] = False
    # En el servidor de verdad, la web consulta antes de que empiece el ejecutor: si ahí no viera `pending`,
    # dejaría de consultar con lo de antes en pantalla. Aquí, el ejecutor no llega a empezar.
    monkeypatch.setattr(api_app, "resume_analysis", lambda folder: None)
    post(client, *png_pair(seed=17))
    assert statuses(client.get(url).json()) == {"situar": "pending", "mapa": "pending"}


def test_si_ya_no_se_puede_cargar_la_escena_guardada_la_subida_devuelve_lo_guardado(
    client, tmp_path, monkeypatch
):
    monkeypatch.setattr(pipeline, "EXTRAS", (Flaky("situar"),))
    created = post(client, *png_pair(seed=18)).json()
    saved = client.get(f"/api/analyses/{created['id']}").json()
    (tmp_path / created["id"] / "swir.png").unlink()  # p. ej., se borró a mano
    r = post(client, *png_pair(seed=18))
    assert r.status_code == 200 and r.json() == saved


def test_un_extra_que_sigue_sin_aplicar_no_se_relanza_al_subir_otra_vez_el_par(client, monkeypatch):
    library = Requirements(external_sources=("reference_library",))
    missing = NotApplicable(
        "la biblioteca de referencia no está preparada", command="wildfire library prepare"
    )
    monkeypatch.setattr(pipeline, "EXTRAS", (Stamp("situar", library, missing=missing), Stamp("mapa")))
    first = post(client, *png_pair(seed=16), external_sources=["all"]).json()
    assert statuses(first) == {"situar": "not_applicable", "mapa": "pending"}
    saved = client.get(f"/api/analyses/{first['id']}").json()
    # Lo guardado, tal cual: sin `pending`, la web no enseña «Situando en el mapa…» para nada.
    assert post(client, *png_pair(seed=16), external_sources=["all"]).json() == saved


def test_las_fuentes_externas_y_la_fecha_se_guardan_en_el_analisis(client):
    analysis = post(client, *png_pair(), external_sources=["all"], date="2026-07-24").json()
    assert analysis["external_sources"] == [
        "reference_library",
        "ems",
        "basemap",
        "settlements",
        "previous_scene",
    ]
    assert analysis["acquisition_date"] == {
        "value": "2026-07-24",
        "source": "declared",
        "time": {"utc": "11:15:00", "source": "approximate"},
    }
    default = post(client, *png_pair()).json()
    assert default["external_sources"] == [] and default["acquisition_date"] is None


def test_las_fuentes_externas_y_la_fecha_entran_en_la_huella(client):
    pair = png_pair(seed=9)

    def id_(**data) -> str:
        return post(client, *pair, **data).json()["id"]

    default = id_()
    assert id_(external_sources=["none"]) == default
    everything = id_(external_sources=["all"])
    assert everything != default
    # Sin importar el orden en que se pidan.
    assert id_(external_sources=["previous_scene", "settlements", "basemap", "ems", "reference_library"]) == (
        everything
    )
    assert id_(external_sources=["ems"]) not in {default, everything}
    assert id_(date="2026-07-24") not in {default, everything}
    assert id_(date="2026-07-24") != id_(date="2026-07-16")


def test_con_todas_las_fuentes_y_la_fecha_la_huella_es_la_que_calcula_la_web():
    # Los mismos valores que comprueba frontend/src/upload/external.test.ts: así el plan B encuentra el
    # precalculado que se hizo con `--external all` y la fecha.
    everything = parse_external_sources(["all"])
    on_24_jul = date(2026, 7, 24)
    assert analysis_id(b"abc", b"defg", 20, AnalysisOptions(external_sources=everything, date=on_24_jul)) == (
        "d2151db297224a6d"
    )
    assert (
        analysis_id(b"abc", b"defg", 20, AnalysisOptions(external_sources=everything)) == "83a53bfccef734c6"
    )
    assert analysis_id(b"abc", b"defg", None, AnalysisOptions(date=on_24_jul)) == "40966d31fa168fff"


def test_una_fuente_externa_desconocida_da_422_con_las_que_se_admiten(client):
    r = post(client, *png_pair(), external_sources=["ems", "google"])
    assert r.status_code == 422
    assert r.json()["detail"] == (
        "Fuente externa desconocida: google. Se admiten reference_library, ems, basemap, settlements, "
        "previous_scene, all y none."
    )


@pytest.mark.parametrize(
    ("swir", "reason"),
    [
        # 400 Mpx en la cabecera: Pillow ni la abre.
        (
            syn.png_claiming(20000, 20000),
            "La SWIR (sw.png) pasa del tope de 64 millones de píxeles por imagen",
        ),
        (syn.png_with_empty_gama(), "La SWIR (sw.png) no se puede leer: no es una imagen válida"),
        # Pillow ni sabe abrirlo: la puerta no lo reconoce.
        (syn.psd_claiming_too_much(), "No sé cargar 1 PNG y 1 archivo de formato desconocido"),
    ],
    ids=["enorme", "roto", "irreconocible"],
)
def test_una_imagen_rara_da_422_con_su_motivo_y_no_un_500(client, swir: bytes, reason: str):
    tc, _ = png_pair()
    r = post(client, tc, swir)
    assert r.status_code == 422
    detail: str = r.json()["detail"]
    assert detail.startswith(f"{reason}. Se admiten ")


def test_un_par_todo_negro_da_422_y_no_un_analisis_vacio(client):
    black = syn.encode(np.zeros((6, 8, 3), np.uint8))
    r = post(client, black, black)
    assert r.status_code == 422
    assert r.json()["detail"] == (
        "No hay píxeles con datos: en cada píxel, la True Color o la SWIR es negro de relleno, transparente "
        "o sin dato."
    )


def test_una_escala_absurda_da_422_y_no_un_500(client):
    r = post(client, *png_pair(), scale_m="1e160")  # el área (px · escala²) desbordaba
    assert r.status_code == 422
    assert r.json()["detail"] == "Los metros por píxel deben ser un número entre 1 y 1000."


@pytest.mark.parametrize("text", ["24/07/2026", "2026-7-24", "2026-02-30", "20260724"])
def test_una_fecha_que_no_es_aaaa_mm_dd_da_422(client, text):
    r = post(client, *png_pair(), date=text)
    assert r.status_code == 422
    assert "AAAA-MM-DD" in r.json()["detail"]


def test_los_extras_de_f2_que_no_aplican_lo_dicen_en_la_creacion(client):
    # El par de prueba mide 8 × 6 px: así no depende de si la biblioteca está preparada en esta máquina.
    analysis = post(client, *png_pair(seed=10), external_sources=["all"]).json()
    small = "la imagen es demasiado pequeña para situarla en el mapa (8 × 6 px)"
    assert [(e["name"], e["status"], e["reason"]) for e in analysis["extras"]] == [
        ("registration", "not_applicable", small),
        ("map_images", "not_applicable", "necesita georreferencia"),
        ("nearby", "not_applicable", "necesita georreferencia"),
        ("new_burned_area", "not_applicable", "necesita georreferencia"),
        ("smoke_free", "not_applicable", "necesita georreferencia"),
        ("urban", "not_applicable", "necesita la imagen situada en el mapa"),
    ]
    without = post(client, *png_pair(seed=10)).json()["extras"][0]
    assert without["reason"] == "necesita permiso para usar la biblioteca de referencia (datos externos)"
