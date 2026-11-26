"""Las zonas de carreteras bajadas (`wildfire.roads.find_zone` y `load_zone`): cuál sirve para una caja y qué
se lee de ellas."""

import importlib.util
from pathlib import Path

from tests.roads.zones import way, write_zone
from wildfire.core.measures.ground import Box
from wildfire.roads import CLASSES, MARGIN_M, NEAR_ACTIVE_FIRE_M, find_zone, load_zone, with_margin

SIERRA = Box(-4.95, 40.15, -4.05, 40.6)
# La caja que deja `uv run scripts/descargar_carreteras.py --bbox -4.95 40.15 -4.05 40.6`: con 2 km más
SIERRA_BAJADA = [-4.973662, 40.132034, -4.026338, 40.617966]


def test_sirve_la_primera_zona_por_nombre_que_cubre_la_caja_del_incendio_con_el_margen_del_script(tmp_path):
    write_zone(tmp_path / "b-sierra-oeste.geojson", [], bbox=SIERRA_BAJADA)
    write_zone(tmp_path / "c-sierra-grande.geojson", [], bbox=[-5.5, 39.5, -3.5, 41.0])
    write_zone(tmp_path / "a-tres-cantos.geojson", [], bbox=[-3.84, 40.52, -3.5, 40.74])
    (tmp_path / "0-cortada.geojson").write_text(
        '{"type": "FeatureCollection", "bbox": [-6, 39, -3, 42], "featu'
    )

    zone = find_zone(tmp_path, with_margin(SIERRA))

    assert zone is not None and zone.name == "b-sierra-oeste"
    assert find_zone(tmp_path, with_margin(SIERRA, 2_100)).name == "c-sierra-grande"  # type: ignore[union-attr]
    assert find_zone(tmp_path, Box(-1.0, 38.0, -0.9, 38.1)) is None
    assert find_zone(tmp_path / "no-existe", SIERRA) is None


def test_la_zona_trae_sus_carreteras_y_la_cita_de_openstreetmap_con_su_licencia(tmp_path):
    zone = load_zone(
        write_zone(
            tmp_path / "zona.geojson",
            [
                way(7, "primary", [(0, 0), (1, 1)], "M-501"),
                way(8, "primary", [(1, 1), (2, 2)], "M-501", "Carretera de los Pantanos"),
                way(9, "tertiary", [(3, 3), (4, 4)], name="Camino de Pelayos"),
                way(13, "primary_link", [(5, 5), (6, 6)]),
            ],
        )
    )

    assert zone.attribution == "© colaboradores de OpenStreetMap (ODbL 1.0)"
    assert [(road.ref, road.name, [w.id for w in road.ways]) for road in zone.roads] == [
        ("M-501", "Carretera de los Pantanos", [7, 8]),
        (None, "Camino de Pelayos", [9]),
        (None, None, [13]),
    ]


def test_una_carretera_con_ref_se_llama_como_la_mayor_parte_de_su_recorrido(tmp_path):
    # La M-501 cruza un pueblo en tres vías cortas con el nombre de la calle y sigue en una larga, la de la
    # carretera: el nombre más repetido sería el de la calle
    zone = load_zone(
        write_zone(
            tmp_path / "zona.geojson",
            [
                way(1, "primary", [(0, 0), (5, 0)], "M-501", "Calle Real"),
                way(2, "primary", [(5, 0), (10, 0)], "M-501", "Calle Real"),
                way(3, "primary", [(10, 0), (15, 0)], "M-501", "Calle Real"),
                way(4, "primary", [(15, 0), (200, 0)], "M-501", "Carretera de los Pantanos"),
            ],
        )
    )

    [road] = zone.roads
    assert (road.ref, road.name, [w.id for w in road.ways]) == (
        "M-501",
        "Carretera de los Pantanos",
        [1, 2, 3, 4],
    )


def test_las_clases_y_el_margen_son_los_que_baja_el_script():
    # La zona trae las clases que pide el script, y su margen cubre lo que cuenta como junto al fuego activo
    path = Path(__file__).resolve().parents[3] / "scripts" / "descargar_carreteras.py"
    spec = importlib.util.spec_from_file_location("descargar_carreteras", path)
    assert spec is not None and spec.loader is not None
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)

    assert tuple(script.CLASES) == CLASSES
    assert script.MARGEN_KM * 1000 == MARGIN_M
    assert MARGIN_M >= NEAR_ACTIVE_FIRE_M
