"""Las carreteras afectadas (`wildfire.roads.affected_roads`) sobre geometría sintética con distancias
conocidas: la imagen es una cuadrícula de la UTM 30N con píxeles de 10 m, y las carreteras se dibujan en sus
píxeles."""

import math

import numpy as np
import pytest

from tests.roads.zones import GROUND, SHAPE, outline, square, to_pixels, way, write_zone
from wildfire.roads import NEAR_ACTIVE_FIRE_M, affected_roads, load_zone


def test_una_carretera_que_cruza_un_cuadrado_quemado_tiene_dos_cortes_y_su_recorrido_dentro(tmp_path):
    # Un incendio de 1 × 1 km (los píxeles 100–199) y una carretera que lo cruza de oeste a este por el centro
    zone = load_zone(
        write_zone(tmp_path / "zona.geojson", [way(7, "primary", [(50, 150.5), (250, 150.5)], "M-501")])
    )
    burned = square(100, 200, 100, 200)

    [road] = affected_roads(
        zone.roads,
        burned=burned,
        fire_perimeter=[outline(100, 100, 200, 200)],
        active_fire=[],
        ground=GROUND,
    )

    assert (road.ref, road.name, road.road_class, road.ways) == ("M-501", None, "primary", (7,))
    assert road.states == ("crosses_fire_perimeter", "in_burned_area")
    # Los cortes, de oeste a este, donde la carretera entra y sale del perímetro
    assert to_pixels(road.crossings_lonlat) == pytest.approx(np.array([[100, 150.5], [200, 150.5]]), abs=0.01)
    # 1 km dentro del área quemada; con el borde movido 1 px hacia dentro y hacia fuera, 980 y 1020 m
    assert road.burned_length.unit == "m"
    assert road.burned_length.value == pytest.approx(1000, abs=0.1)
    assert road.burned_length.range == pytest.approx((980, 1020), abs=0.1)
    assert road.active_fire_distance is None  # sin fuego activo


def test_pasa_junto_al_fuego_activo_la_que_esta_a_1_km_o_menos(tmp_path):
    # Un fuego de 200 × 200 m (los píxeles 140–159) y dos carreteras de norte a sur, frente a sus lados: una a
    # 999 m al este y otra a 1001 m al oeste
    zone = load_zone(
        write_zone(
            tmp_path / "zona.geojson",
            [
                way(11, "secondary", [(259.9, 145), (259.9, 155)], "AV-502"),
                way(12, "secondary", [(39.9, 145), (39.9, 155)], "M-512"),
            ],
        )
    )
    no_burned = np.zeros(SHAPE, bool)

    [road] = affected_roads(
        zone.roads,
        burned=no_burned,
        fire_perimeter=[],
        active_fire=[outline(140, 140, 160, 160)],
        ground=GROUND,
    )

    assert NEAR_ACTIVE_FIRE_M == 1000
    assert (road.ref, road.ways, road.states) == ("AV-502", (11,), ("near_active_fire",))
    assert road.active_fire_distance is not None
    assert road.active_fire_distance.value == pytest.approx(999, abs=0.01)
    assert road.active_fire_distance.range == pytest.approx(
        (989, 1009), abs=0.01
    )  # el borde movido 1 px (10 m)
    assert road.crossings_lonlat == []
    assert road.burned_length.value == 0


def test_por_un_hueco_del_area_quemada_ni_hay_cortes_ni_cuenta_como_recorrido_dentro(tmp_path):
    # El incendio de 1 × 1 km con un hueco sin quemar de 200 × 200 m en el centro (los píxeles 140–159). La
    # línea es su borde exterior, sin el hueco, y la carretera lo cruza por el centro
    zone = load_zone(
        write_zone(tmp_path / "zona.geojson", [way(7, "primary", [(50, 150.5), (250, 150.5)], "M-501")])
    )
    burned = square(100, 200, 100, 200) & ~square(140, 160, 140, 160)

    [road] = affected_roads(
        zone.roads,
        burned=burned,
        fire_perimeter=[outline(100, 100, 200, 200)],
        active_fire=[],
        ground=GROUND,
    )

    assert to_pixels(road.crossings_lonlat) == pytest.approx(np.array([[100, 150.5], [200, 150.5]]), abs=0.01)
    # 1 km menos los 200 m del hueco. Con el borde movido 1 px, el hueco también se mueve: 760 y 840 m
    assert road.burned_length.value == pytest.approx(800, abs=0.1)
    assert road.burned_length.range == pytest.approx((760, 840), abs=0.1)


def test_las_vias_de_una_misma_ref_son_una_carretera_y_la_que_esta_fuera_de_todo_no_sale(tmp_path):
    # La M-501 llega en dos vías que cruzan el incendio por dos sitios, una de ellas con nombre. Otras dos
    # vías sin `ref` se juntan por su nombre; un enlace sin ninguno de los dos va solo. Y una carretera lejos
    # de todo.
    zone = load_zone(
        write_zone(
            tmp_path / "zona.geojson",
            [
                way(7, "primary", [(50, 120.5), (250, 120.5)], "M-501"),
                way(
                    8,
                    "primary",
                    [(50, 180.5), (150, 180.5), (250, 180.5)],
                    "M-501",
                    "Carretera de los Pantanos",
                ),
                way(9, "tertiary", [(120.5, 50), (120.5, 150)], name="Camino de Pelayos"),
                way(10, "tertiary", [(120.5, 150), (120.5, 250)], name="Camino de Pelayos"),
                way(13, "primary_link", [(180.5, 150), (180.5, 250)]),
                way(14, "motorway", [(10, 10), (290, 10)], "A-5"),
            ],
        )
    )
    burned = square(100, 200, 100, 200)

    roads = affected_roads(
        zone.roads,
        burned=burned,
        fire_perimeter=[outline(100, 100, 200, 200)],
        active_fire=[],
        ground=GROUND,
    )

    assert [(r.ref, r.name, r.road_class, r.ways) for r in roads] == [
        ("M-501", "Carretera de los Pantanos", "primary", (7, 8)),
        (None, None, "primary_link", (13,)),
        (None, "Camino de Pelayos", "tertiary", (9, 10)),
    ]
    pantanos, link, camino = roads
    assert len(pantanos.crossings_lonlat) == 4
    assert pantanos.burned_length.value == pytest.approx(2000, abs=0.1)
    assert to_pixels(link.crossings_lonlat) == pytest.approx(
        np.array([[180.5, 200]]), abs=0.01
    )  # entra desde dentro
    assert link.burned_length.value == pytest.approx(500, abs=0.1)
    # El camino cruza en dos vías: entra en la primera y sale en la segunda
    assert to_pixels(camino.crossings_lonlat) == pytest.approx(
        np.array([[120.5, 100], [120.5, 200]]), abs=0.01
    )
    assert camino.burned_length.value == pytest.approx(1000, abs=0.1)


def test_donde_la_carretera_sale_de_la_imagen_no_hay_corte(tmp_path):
    # El área quemada llega al borde este de la imagen (los píxeles 250–299), y la carretera sigue fuera
    zone = load_zone(
        write_zone(tmp_path / "zona.geojson", [way(7, "primary", [(200, 150.5), (350, 150.5)], "M-501")])
    )
    burned = square(100, 200, 250, 300)

    [road] = affected_roads(
        zone.roads,
        burned=burned,
        fire_perimeter=[outline(250, 100, 300, 200)],
        active_fire=[],
        ground=GROUND,
    )

    assert to_pixels(road.crossings_lonlat) == pytest.approx(np.array([[250, 150.5]]), abs=0.01)
    # Hacia dentro, el borde de la imagen no erosiona: 490 m, y no 480
    assert road.burned_length.value == pytest.approx(500, abs=0.1)
    assert road.burned_length.range == pytest.approx((490, 510), abs=0.1)


def test_primero_las_que_pasan_junto_al_fuego_activo_de_la_mas_proxima_a_la_mas_lejana_y_despues_por_clase(
    tmp_path,
):
    # Un fuego de 100 × 100 m (los píxeles 145–154 de alto y 260–269 de ancho) al este de un incendio de
    # 1 × 1 km (100–199)
    zone = load_zone(
        write_zone(
            tmp_path / "zona.geojson",
            [
                way(
                    1, "tertiary", [(50, 110.5), (150, 110.5)], "M-512"
                ),  # entra en el incendio, a más de 1 km
                way(2, "motorway", [(50, 190.5), (150, 190.5)], "A-5"),  # entra en el incendio, a más de 1 km
                way(3, "secondary", [(190.5, 50), (190.5, 250)], "AV-502"),  # cruza el incendio, a 695 m
                way(
                    4, "unclassified", [(230.5, 140), (230.5, 160)], name="Camino del Monte"
                ),  # fuera, a 295 m
            ],
        )
    )
    burned = square(100, 200, 100, 200)

    roads = affected_roads(
        zone.roads,
        burned=burned,
        fire_perimeter=[outline(100, 100, 200, 200)],
        active_fire=[outline(260, 145, 270, 155)],
        ground=GROUND,
    )

    assert [r.ref or r.name for r in roads] == ["Camino del Monte", "AV-502", "A-5", "M-512"]
    distances = [r.active_fire_distance.value for r in roads if r.active_fire_distance is not None]
    assert distances[:2] == pytest.approx([295, 695], abs=0.01)
    assert min(distances[2:]) > 1000
    assert [r.states for r in roads] == [
        ("near_active_fire",),
        ("crosses_fire_perimeter", "in_burned_area", "near_active_fire"),
        ("crosses_fire_perimeter", "in_burned_area"),
        ("crosses_fire_perimeter", "in_burned_area"),
    ]


def test_los_cortes_son_los_de_la_linea_aunque_vaya_en_diagonal(tmp_path):
    # Un perímetro con un lado en diagonal, de pendiente 0,3 (como los de la malla de trabajo
    # del perímetro del incendio): una carretera lo cruza en un punto exacto, y otra va paralela a 0,2 px
    # por fuera, sin tocarlo. Rasterizado, el lado sería una escalera que la segunda cruzaría una y otra vez.
    def edge(x: float) -> float:
        return 100 + 0.3 * (x - 100)

    outside = 0.2 * math.hypot(1, 0.3)
    zone = load_zone(
        write_zone(
            tmp_path / "zona.geojson",
            [
                way(1, "secondary", [(153.7, 90), (153.7, 150)], "AV-502"),
                way(2, "tertiary", [(110, edge(110) - outside), (190, edge(190) - outside)], "M-512"),
            ],
        )
    )
    line = [[np.array([[100, 100], [200, 130], [200, 200], [100, 200], [100, 100]], np.float64)]]

    [road] = affected_roads(
        zone.roads,
        burned=np.zeros(SHAPE, bool),
        fire_perimeter=line,
        active_fire=[],
        ground=GROUND,
    )

    assert (road.ref, road.states) == ("AV-502", ("crosses_fire_perimeter",))
    assert to_pixels(road.crossings_lonlat) == pytest.approx(np.array([[153.7, edge(153.7)]]), abs=1e-3)
