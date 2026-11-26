"""CLI `wildfire precompute`: deja los casos preparados listos para la web estática."""

import datetime
import json
import zlib
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from tests.helpers import png_bytes
from tests.inputs.test_geotiff_pair import geotiff
from wildfire import cli
from wildfire.core.models import Analysis, MapImage
from wildfire.pipeline import EXTERNAL_SOURCES, AnalysisOptions, analysis_id

REPO = Path(__file__).resolve().parents[3]
PUBLIC_RESULTS = REPO / "frontend" / "public" / "results"


@pytest.fixture(autouse=True)
def sin_par_oficial(tmp_path, monkeypatch):
    """Las pruebas no leen el par oficial de verdad (data/reto/)."""
    monkeypatch.setattr(cli, "RETO_DIR", tmp_path / "sin-reto")


def fake_case(tmp_path: Path, slug: str = "caso") -> cli.PreparedCase:
    folder = tmp_path / "casos" / slug
    folder.mkdir(parents=True)
    rng = np.random.default_rng(0)
    (folder / "true_color.png").write_bytes(png_bytes(rng.integers(1, 255, (30, 40, 3))))
    (folder / "swir.png").write_bytes(png_bytes(rng.integers(1, 255, (30, 40, 3))))
    return cli.PreparedCase(slug, "Caso", "Descripción", folder, 20.0)


def test_precompute_escribe_cada_caso_y_el_indice(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "PREPARED_CASES", (fake_case(tmp_path),))
    out = tmp_path / "results"
    assert cli.main(["precompute", "--out", str(out)]) == 0
    index = json.loads((out / "index.json").read_text(encoding="utf-8"))
    (entry,) = index["results"]
    analysis = Analysis.model_validate_json((out / entry["path"]).read_text(encoding="utf-8"))
    assert entry["id"] == analysis.id and entry["slug"] == "caso"
    for ref in (analysis.images.true_color, analysis.images.swir):
        assert ref.path.endswith(".jpg") and (out / "caso" / ref.path).exists()  # rutas relativas
        with Image.open(out / "caso" / ref.path) as image:
            assert image.format == "JPEG" and image.size == (ref.width, ref.height)
    assert analysis.scale_m == 20.0


def test_sin_los_datos_falla_con_un_mensaje_claro(tmp_path, monkeypatch, capsys):
    missing = cli.PreparedCase("x", "X", "", tmp_path / "no-existe", None)
    monkeypatch.setattr(cli, "PREPARED_CASES", (missing,))
    assert cli.main(["precompute", "--out", str(tmp_path / "results")]) == 2
    assert "preparacion.md" in capsys.readouterr().err


def test_las_imagenes_grandes_se_reducen_para_la_galeria(tmp_path):
    big = tmp_path / "big.png"
    big.write_bytes(png_bytes(np.zeros((1200, 3000, 3), np.uint8)))
    assert cli._gallery_image(big, tmp_path / "small.jpg") == (2048, 819)


def test_las_imagenes_del_mapa_se_reducen_para_la_galeria_y_siguen_transparentes_fuera(tmp_path, monkeypatch):
    """A tamaño real, las del 24 jul pesan 5,7 MB por análisis y no cabrían en git."""
    folder = tmp_path / "casos" / "geo"
    folder.mkdir(parents=True)
    rng = np.random.default_rng(2)
    for name in ("tc.tif", "sw.tif"):  # 2600 px de ancho: en EPSG:3857, algo más
        (folder / name).write_bytes(geotiff(rng.integers(1, 255, (40, 2600, 3), dtype=np.uint8)))
    case = cli.PreparedCase("geo", "Geo", "", folder, None, true_color="tc.tif", swir="sw.tif")
    monkeypatch.setattr(cli, "PREPARED_CASES", (case,))
    out = tmp_path / "results"
    assert cli.main(["precompute", "--out", str(out)]) == 0
    analysis = Analysis.model_validate_json((out / "geo" / "analysis.json").read_text(encoding="utf-8"))
    assert analysis.map_images is not None
    for ref in (analysis.map_images.true_color, analysis.map_images.swir):
        with Image.open(out / "geo" / ref.path) as image:
            assert image.format == "WEBP" and image.mode == "RGBA"
            assert image.width == 2048
            alpha = np.asarray(image)[..., 3]
        # La UTM girada deja esquinas fuera de la imagen: siguen transparentes, y la imagen, opaca.
        assert alpha.min() == 0 and alpha.max() == 255


def test_tambien_se_reducen_las_imagenes_del_mapa_de_los_extras(tmp_path, monkeypatch):
    """La de antes del área nueva, como las dos de la imagen: todas las de `MapImages`."""
    original = cli.run_analysis

    def with_previous(*args, **kwargs):
        analysis = original(*args, **kwargs)
        images = analysis.map_images
        assert images is not None
        big = np.zeros((40, 3000, 4), np.uint8)
        Image.fromarray(big, "RGBA").save(args[2] / "map_previous_true_color.webp")
        before = MapImage(
            path="map_previous_true_color.webp", corners_lonlat=images.true_color.corners_lonlat
        )
        update = {"map_images": images.model_copy(update={"previous_true_color": before})}
        return analysis.model_copy(update=update)

    folder = tmp_path / "casos" / "geo"
    folder.mkdir(parents=True)
    rng = np.random.default_rng(3)
    for name in ("tc.tif", "sw.tif"):
        (folder / name).write_bytes(geotiff(rng.integers(1, 255, (40, 60, 3), dtype=np.uint8)))
    case = cli.PreparedCase("geo", "Geo", "", folder, None, true_color="tc.tif", swir="sw.tif")
    monkeypatch.setattr(cli, "run_analysis", with_previous)
    monkeypatch.setattr(cli, "PREPARED_CASES", (case,))
    out = tmp_path / "results"
    assert cli.main(["precompute", "--out", str(out)]) == 0
    with Image.open(out / "geo" / "map_previous_true_color.webp") as image:
        assert image.width == cli.GALLERY_MAX_SIDE and image.mode == "RGBA"


def stored_size(path: Path) -> int:
    """Lo que pesa un archivo de la galería como lo guardan git y Vercel: el JSON, comprimido (git lo guarda
    con zlib, y Vercel lo sirve con gzip o brotli); las imágenes ya van comprimidas."""
    data = path.read_bytes()
    return len(zlib.compress(data)) if path.suffix == ".json" else len(data)


@pytest.mark.skipif(
    not (PUBLIC_RESULTS / "index.json").exists(), reason="aún no hay resultados precalculados"
)
def test_los_resultados_precalculados_en_git_cumplen_el_contrato_y_pesan_poco():
    entries = json.loads((PUBLIC_RESULTS / "index.json").read_text(encoding="utf-8"))["results"]
    assert entries, "el índice de la galería está vacío"
    analyses = {}
    for entry in entries:
        analysis = Analysis.model_validate_json((PUBLIC_RESULTS / entry["path"]).read_text(encoding="utf-8"))
        assert analysis.id == entry["id"]
        folder = (PUBLIC_RESULTS / entry["path"]).parent
        assert (folder / analysis.images.true_color.path).exists() and (
            folder / analysis.images.swir.path
        ).exists()
        if analysis.map_images:
            for ref in analysis.map_images.all():
                with Image.open(folder / ref.path) as image:
                    assert max(image.size) <= cli.GALLERY_MAX_SIDE, f"{ref.path} no está reducida"
        analyses[entry["slug"]] = analysis
    # El plan B del mapa: el par oficial principal, Ávila-Madrid, va el primero y en el mapa.
    main = entries[0]
    assert main["official"], f"el primero de la galería, {main['slug']}, no es un par oficial"
    assert analyses[main["slug"]].map_images, (
        f"{main['slug']}, el primero, no tiene mapa: ¿está preparada la biblioteca de referencia?"
    )
    # `precompute` no borra lo que deja de listar: una carpeta que no está en el índice sobra.
    listed = {(PUBLIC_RESULTS / entry["path"]).parent.name for entry in entries}
    assert {p.name for p in PUBLIC_RESULTS.iterdir() if p.is_dir()} == listed
    # 25 MB, con los JSON comprimidos: el de Ávila-Madrid pesa 22 MB sin comprimir.
    total = sum(stored_size(p) for p in PUBLIC_RESULTS.rglob("*") if p.is_file())
    assert total < 25e6, f"los resultados precalculados pesan {total / 1e6:.1f} MB como los guarda git"


def fake_official(tmp_path: Path, **options: object) -> Path:
    """Una carpeta del reto con un par de nombres como los de Copernicus Browser y su archivo de opciones."""
    reto = tmp_path / "reto"
    reto.mkdir()
    rng = np.random.default_rng(1)
    for name in ("2026-07-24_Sentinel-2_L2A_True_color.png", "2026-07-24_Sentinel-2_L2A_SWIR.png"):
        (reto / name).write_bytes(png_bytes(rng.integers(1, 255, (30, 40, 3))))
    (reto / cli.OFFICIAL_OPTIONS_FILE).write_text(
        json.dumps(
            {
                "true_color": "2026-07-24_Sentinel-2_L2A_True_color.png",
                "swir": "2026-07-24_Sentinel-2_L2A_SWIR.png",
                **options,
            }
        ),
        encoding="utf-8",
    )
    return reto


def test_el_par_oficial_va_el_primero_marcado_y_con_sus_opciones(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "PREPARED_CASES", (fake_case(tmp_path),))
    reto = fake_official(
        tmp_path, scale_m=10, main_fire_only=False, external_sources=["all"], date="2026-07-24"
    )
    out = tmp_path / "results"
    assert cli.main(["precompute", "--out", str(out), "--reto", str(reto)]) == 0
    official, case = json.loads((out / "index.json").read_text(encoding="utf-8"))["results"]
    assert official["official"] is True and case["official"] is False
    assert official["slug"] == "par-oficial"
    assert official["options"] == {
        "scale_m": 10,
        "swir_composite": "B12-B8A-B04",
        "main_fire_only": False,
        "external_sources": ["reference_library", "ems", "basemap", "settlements", "previous_scene"],
        "date": "2026-07-24",
    }
    analysis = Analysis.model_validate_json((out / official["path"]).read_text(encoding="utf-8"))
    tc = (reto / "2026-07-24_Sentinel-2_L2A_True_color.png").read_bytes()
    sw = (reto / "2026-07-24_Sentinel-2_L2A_SWIR.png").read_bytes()
    options = AnalysisOptions(
        main_fire_only=False, external_sources=frozenset(EXTERNAL_SOURCES), date=datetime.date(2026, 7, 24)
    )
    # La huella es la del mismo par subido con esas opciones: el plan B lo encuentra.
    assert official["id"] == analysis.id == analysis_id(tc, sw, 10, options)
    assert analysis.scale_m == 10


def fake_reto(tmp_path: Path, *pairs: dict[str, object]) -> Path:
    """Una carpeta del reto como data/reto/: cada par en su subcarpeta (`folder`), con los nombres que pone
    Copernicus Browser y su fecha (`date`), y el archivo de opciones con la lista de los pares en su orden."""
    reto = tmp_path / "reto"
    rng = np.random.default_rng(1)
    listed = []
    for pair in pairs:
        given = dict(pair)
        folder, date = str(given.pop("folder")), str(given["date"])
        (reto / folder).mkdir(parents=True)
        names = {}
        for role, composite in (("true_color", "True_color"), ("swir", "SWIR")):
            names[role] = f"{folder}/{date}-00_00_{date}-23_59_Sentinel-2_L2A_{composite}.png"
            (reto / names[role]).write_bytes(png_bytes(rng.integers(1, 255, (30, 40, 3))))
        listed.append({**names, **given})
    (reto / cli.OFFICIAL_OPTIONS_FILE).write_text(json.dumps(listed), encoding="utf-8")
    return reto


def test_los_pares_oficiales_van_los_primeros_en_su_orden_y_cada_uno_con_sus_opciones(tmp_path, monkeypatch):
    """Los tres del 15 oct: Ávila-Madrid, el principal, va el primero."""
    monkeypatch.setattr(cli, "PREPARED_CASES", (fake_case(tmp_path),))
    reto = fake_reto(
        tmp_path,
        {"slug": "avila-madrid", "folder": "madrid-avila", "date": "2026-07-26", "external_sources": ["all"]},
        {"slug": "niebla", "folder": "niebla-huelva", "date": "2026-08-08", "external_sources": ["all"]},
        {"slug": "la-mierla", "folder": "la-mierla", "date": "2026-07-21", "main_fire_only": False},
    )
    out = tmp_path / "results"
    assert cli.main(["precompute", "--out", str(out), "--reto", str(reto)]) == 0
    entries = json.loads((out / "index.json").read_text(encoding="utf-8"))["results"]
    assert [(e["slug"], e["official"]) for e in entries] == [
        ("avila-madrid", True),
        ("niebla", True),
        ("la-mierla", True),
        ("caso", False),
    ]
    assert [(e["options"]["date"], e["options"]["main_fire_only"]) for e in entries] == [
        ("2026-07-26", True),
        ("2026-08-08", True),
        ("2026-07-21", False),
        (None, True),
    ]
    # La huella de cada uno es la del mismo par subido con sus opciones: el plan B lo encuentra.
    mierla = reto / "la-mierla" / "2026-07-21-00_00_2026-07-21-23_59_Sentinel-2_L2A_"
    tc, sw = (Path(f"{mierla}{composite}.png").read_bytes() for composite in ("True_color", "SWIR"))
    options = AnalysisOptions(main_fire_only=False, date=datetime.date(2026, 7, 21))
    assert entries[2]["id"] == analysis_id(tc, sw, None, options)
    analysis = Analysis.model_validate_json((out / entries[2]["path"]).read_text(encoding="utf-8"))
    assert analysis.id == entries[2]["id"]


def test_un_par_sin_slug_lleva_el_de_su_puesto(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "PREPARED_CASES", ())
    reto = fake_reto(tmp_path, {"folder": "a", "date": "2026-07-26"}, {"folder": "b", "date": "2026-08-08"})
    out = tmp_path / "results"
    assert cli.main(["precompute", "--out", str(out), "--reto", str(reto)]) == 0
    entries = json.loads((out / "index.json").read_text(encoding="utf-8"))["results"]
    assert [e["slug"] for e in entries] == ["par-oficial", "par-oficial-2"]


# Cada resultado se guarda en la carpeta de su `slug`: con dos iguales, el segundo borraría el primero.
@pytest.mark.parametrize("repeated", ["niebla", "caso"])
def test_dos_resultados_con_el_mismo_slug_lo_dicen_y_no_guardan_nada(tmp_path, monkeypatch, capsys, repeated):
    monkeypatch.setattr(cli, "PREPARED_CASES", (fake_case(tmp_path),))
    reto = fake_reto(
        tmp_path,
        {"slug": "niebla", "folder": "a", "date": "2026-07-26"},
        {"slug": repeated, "folder": "b", "date": "2026-08-08"},
    )
    out = tmp_path / "results"
    assert cli.main(["precompute", "--out", str(out), "--reto", str(reto)]) == 2
    err = capsys.readouterr().err
    assert f"{repeated} está repetido" in err and "Traceback" not in err
    assert not out.exists() or not any(out.iterdir())


@pytest.mark.parametrize(
    ("wrong", "said"),
    [
        ({"escala": 20}, "par 2: no conozco escala"),
        ({"date": "08/08/2026"}, "par 2: Fecha no válida: 08/08/2026"),
        ({"external_sources": ["google"]}, "par 2: Fuente externa desconocida: google"),
    ],
)
def test_un_par_mal_escrito_dice_cual(tmp_path, monkeypatch, capsys, wrong, said):
    monkeypatch.setattr(cli, "PREPARED_CASES", ())
    reto = fake_reto(tmp_path, {"folder": "a", "date": "2026-07-26"}, {"folder": "b", "date": "2026-08-08"})
    listed = json.loads((reto / cli.OFFICIAL_OPTIONS_FILE).read_text(encoding="utf-8"))
    listed[1] |= wrong
    (reto / cli.OFFICIAL_OPTIONS_FILE).write_text(json.dumps(listed), encoding="utf-8")
    assert cli.main(["precompute", "--out", str(tmp_path / "results"), "--reto", str(reto)]) == 2
    err = capsys.readouterr().err
    assert said in err and "Traceback" not in err


def test_el_par_oficial_json_del_reto_lista_los_tres_pares_con_la_fecha_de_su_nombre():
    """El de data/reto/, el que lee `make precompute`: Ávila-Madrid, el principal, el primero; los tres con
    datos externos y con la fecha del nombre de sus archivos, la que pone la web al subirlos."""
    cases = cli.official_cases(REPO / "data" / "reto")
    assert [case.slug for case in cases] == [
        "avila-madrid-2026-07-26",
        "niebla-2026-08-08",
        "la-mierla-2026-07-21",
    ]
    for case in cases:
        assert case.options.external_sources == frozenset(EXTERNAL_SOURCES) and case.scale_m is None
        for name in (case.true_color, case.swir):
            assert (case.folder / name).exists()
            assert Path(name).name.startswith(f"{case.options.date}-"), name


@pytest.mark.parametrize("written", ['"avila-madrid"', "[]", "[1, 2]"])
def test_un_archivo_que_no_es_una_lista_de_pares_lo_dice(tmp_path, monkeypatch, capsys, written):
    monkeypatch.setattr(cli, "PREPARED_CASES", ())
    reto = tmp_path / "reto"
    reto.mkdir()
    (reto / cli.OFFICIAL_OPTIONS_FILE).write_text(written, encoding="utf-8")
    assert cli.main(["precompute", "--out", str(tmp_path / "results"), "--reto", str(reto)]) == 2
    err = capsys.readouterr().err
    assert "una lista con un objeto JSON por par" in err and "Traceback" not in err


def test_un_slug_con_mayusculas_o_espacios_lo_dice(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "PREPARED_CASES", ())
    reto = fake_reto(tmp_path, {"slug": "Ávila Madrid", "folder": "a", "date": "2026-07-26"})
    assert cli.main(["precompute", "--out", str(tmp_path / "results"), "--reto", str(reto)]) == 2
    assert "slug debe ser minúsculas, cifras y guiones" in capsys.readouterr().err


def test_las_opciones_que_faltan_van_por_defecto(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "PREPARED_CASES", ())
    out = tmp_path / "results"
    assert cli.main(["precompute", "--out", str(out), "--reto", str(fake_official(tmp_path))]) == 0
    (official,) = json.loads((out / "index.json").read_text(encoding="utf-8"))["results"]
    assert official["options"] == {
        "scale_m": None,
        "swir_composite": "B12-B8A-B04",
        "main_fire_only": True,
        "external_sources": [],
        "date": None,
    }


def test_sin_par_oficial_el_indice_es_el_de_siempre(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "PREPARED_CASES", (fake_case(tmp_path),))
    out = tmp_path / "results"
    assert cli.main(["precompute", "--out", str(out), "--reto", str(tmp_path / "vacia")]) == 0
    (entry,) = json.loads((out / "index.json").read_text(encoding="utf-8"))["results"]
    assert entry["official"] is False


def test_un_archivo_de_opciones_con_un_nombre_que_no_esta_lo_dice(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "PREPARED_CASES", ())
    reto = fake_official(tmp_path)
    (reto / "2026-07-24_Sentinel-2_L2A_SWIR.png").unlink()
    assert cli.main(["precompute", "--out", str(tmp_path / "results"), "--reto", str(reto)]) == 2
    err = capsys.readouterr().err
    assert "2026-07-24_Sentinel-2_L2A_SWIR.png" in err and "Traceback" not in err


def test_una_opcion_que_no_conoce_lo_dice(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "PREPARED_CASES", ())
    reto = fake_official(tmp_path, escala=20)
    assert cli.main(["precompute", "--out", str(tmp_path / "results"), "--reto", str(reto)]) == 2
    assert "escala" in capsys.readouterr().err


def test_el_precalculo_guarda_lo_que_dejan_los_extras_menos_los_png_originales(tmp_path, monkeypatch):
    """Las imágenes del mapa, p. ej., llegan al plan B (api-4)."""
    original = cli.run_analysis

    def with_extra_file(*args, **kwargs):
        analysis = original(*args, **kwargs)
        (args[2] / "map_layer.png").write_bytes(b"x")
        return analysis

    monkeypatch.setattr(cli, "run_analysis", with_extra_file)
    monkeypatch.setattr(cli, "PREPARED_CASES", (fake_case(tmp_path),))
    out = tmp_path / "results"
    assert cli.main(["precompute", "--out", str(out), "--reto", str(tmp_path / "vacia")]) == 0
    files = {p.name for p in (out / "caso").iterdir()}
    assert "map_layer.png" in files
    assert not files & {"true_color.png", "swir.png", "request.json"}


# El mismo vector que comprueba frontend/src/upload/external.test.ts: la web calcula la huella con todas las
# opciones que cambian la del backend, así que el plan B encuentra el par oficial (web-5).
def test_la_huella_con_todas_las_opciones_es_la_de_la_web():
    options = AnalysisOptions(
        main_fire_only=False, external_sources=frozenset(EXTERNAL_SOURCES), date=datetime.date(2026, 7, 24)
    )
    assert analysis_id(b"abc", b"defg", 20, options) == "bb8f831177ee0078"
    # Solo se admite una composición: se fuerza otra para fijar cómo entra en la huella.
    other = AnalysisOptions()
    object.__setattr__(other, "swir_composite", "B12-B11-B04")
    assert analysis_id(b"abc", b"defg", None, other) == "d4fd9d5a76fc5525"


@pytest.mark.parametrize(
    ("options", "said"),
    [
        ({"scale_m": "veinte"}, "scale_m"),
        ({"scale_m": True}, "scale_m"),
        ({"external_sources": 3}, "external_sources"),
        ({"external_sources": ["ems", 3]}, "external_sources"),
        ({"date": 20260724}, "date"),
        ({"date": "24/07/2026"}, "24/07/2026"),
        ({"swir_composite": 5}, "swir_composite"),
        ({"main_fire_only": "no"}, "main_fire_only"),
    ],
)
def test_un_valor_mal_escrito_lo_dice_en_una_linea(tmp_path, monkeypatch, capsys, options, said):
    monkeypatch.setattr(cli, "PREPARED_CASES", ())
    reto = fake_official(tmp_path, **options)
    assert cli.main(["precompute", "--out", str(tmp_path / "results"), "--reto", str(reto)]) == 2
    err = capsys.readouterr().err
    assert said in err and "Traceback" not in err


# La escala del par oficial pasa por la regla de la carga, de 1 a 1000 m/px, y lo dice con el mismo texto que
# todas las entradas.
@pytest.mark.parametrize("scale_m", [0, 0.5, 5000])
def test_una_escala_fuera_de_1_a_1000_m_en_el_par_oficial_lo_dice_con_el_texto_de_la_carga(
    tmp_path, monkeypatch, capsys, scale_m: float
):
    monkeypatch.setattr(cli, "PREPARED_CASES", ())
    reto = fake_official(tmp_path, scale_m=scale_m)
    out = tmp_path / "results"
    assert cli.main(["precompute", "--out", str(out), "--reto", str(reto)]) == 2
    err = capsys.readouterr().err.strip()
    assert err == "par-oficial: Los metros por píxel deben ser un número entre 1 y 1000."
    assert not (out / cli.OFFICIAL_SLUG).exists()


@pytest.mark.parametrize("scale_m", [1, 1000])
def test_los_extremos_de_la_escala_se_admiten_en_el_par_oficial(tmp_path, monkeypatch, scale_m: int):
    monkeypatch.setattr(cli, "PREPARED_CASES", ())
    out, reto = tmp_path / "results", fake_official(tmp_path, scale_m=scale_m)
    assert cli.main(["precompute", "--out", str(out), "--reto", str(reto)]) == 0
    (official,) = json.loads((out / "index.json").read_text(encoding="utf-8"))["results"]
    assert official["options"]["scale_m"] == scale_m


def test_null_es_como_no_escribir_la_opcion(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "PREPARED_CASES", ())
    reto = fake_official(tmp_path, scale_m=None, main_fire_only=None, external_sources=None, date=None)
    out = tmp_path / "results"
    assert cli.main(["precompute", "--out", str(out), "--reto", str(reto)]) == 0
    (official,) = json.loads((out / "index.json").read_text(encoding="utf-8"))["results"]
    assert official["options"]["main_fire_only"] is True and official["options"]["external_sources"] == []
