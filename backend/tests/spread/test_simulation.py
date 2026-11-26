"""La propagación potencial desde el fuego activo (`wildfire.spread.simulate`) sobre zonas sintéticas, con
resultados que se saben de antemano: el círculo sin viento, la elipse con viento y el corredor de R15.

La velocidad esperada sale del modelo de R04 (`modelo.rothermel` y `modelo.frente`), que sus propias pruebas
comparan con pyretechnics; aquí se comprueba lo que le llega: la humedad, el viento, la k y las semillas.
"""

import json
import math

import numpy as np
import pytest

from tests.spread.zones import CRS, START, cell_lonlat, image_ground, write_zone
from wildfire.core.measures.ground import Box, Ground
from wildfire.spread import K_SENSITIVITY, K, find_zone, load_zone, modelo, potential_spread, simulate

# Humedad del combustible fino muerto a 30 °C (86 °F) y 20 % de HR, la de equilibrio de Simard (1968), que
# tras 59 h de meteorología constante ya ha alcanzado.
M1 = (2.22749 + 0.160107 * 20 - 0.01478 * 86) / 100


def one_pixel(row: int, col: int, shape: tuple[int, int] = (205, 205)) -> np.ndarray:
    fire = np.zeros(shape, bool)
    fire[row, col] = True
    return fire


def test_sin_viento_ni_pendiente_crece_en_circulo_a_la_velocidad_de_rothermel_por_k(tmp_path):
    zone = load_zone(write_zone(tmp_path / "llano"))
    # Un píxel de 20 m de fuego en la celda (20, 20) de la malla de 100 m de la zona
    spread = simulate(zone, image_ground(20.0), one_pixel(102, 102), START)
    r = modelo.rothermel([1], M1, M1, M1, 0.30, 0.75)["r0"][0] * K  # pasto, modelo 1 de Anderson
    assert r == pytest.approx(1.26, abs=0.01)  # m/min: un km en ~13 h
    for dy, dx in [(0, 10), (-10, 0), (7, 7), (0, -12), (12, 0), (-5, 9)]:
        assert spread.arrival_min[20 + dy, 20 + dx] == pytest.approx(100 * math.hypot(dy, dx) / r, rel=0.04)
    assert spread.arrival_min[20, 20] == 0
    assert np.isinf(spread.arrival_min[20, 40])  # a 2 km, más allá de las 24 h


def test_con_viento_la_cabeza_va_hacia_donde_sopla_aunque_la_direccion_cruce_el_norte(tmp_path):
    # R15-R04-control: los puntos del oeste dan viento de 350° y los del este de 10°; en medio, del norte (0°)
    # y no del sur, como saldría interpolando los ángulos: el fuego corre hacia el sur.
    zone = load_zone(write_zone(tmp_path / "norte", wind_speed=20.0, wind_from=[350.0, 10.0, 350.0, 10.0]))
    spread = simulate(zone, image_ground(20.0), one_pixel(102, 102), START)
    table = modelo.tabla_rothermel([1], (M1, M1, M1, 0.30, 0.75))
    speed = np.array([20.0 * math.cos(math.radians(10))])  # la media de los dos vectores
    r, e, *_ = modelo.frente(table, np.array([1]), speed, np.zeros(1), np.zeros(1), np.zeros(1), 0.4, K)
    head, back = 1000 / r[0], 500 * (1 + e[0]) / (r[0] * (1 - e[0]))  # la elipse desde el foco (Anderson)
    assert spread.arrival_min[30, 20] == pytest.approx(head, rel=0.06)  # 1 km al sur
    assert spread.arrival_min[15, 20] == pytest.approx(back, rel=0.06)  # 500 m al norte


def test_cada_paso_horario_usa_el_viento_de_su_centro_tambien_el_primero_parcial(tmp_path):
    # R15-R04-H3: un corredor de pasto entre dos filas sin combustible y viento del oeste que arrecia 1,5 km/h
    # cada hora desde las 11:00 UTC del 24 jul. Con la imagen a las 11:20, el primer paso va de 11:20 a 12:00
    # y usa el viento de las 11:40; los demás, de hora en punto a hora en punto, el de la media hora.
    fuel = np.zeros((3, 60), np.uint8)
    fuel[1] = 1
    zone = load_zone(
        write_zone(
            tmp_path / "corredor",
            shape=(3, 60),
            fuel=fuel,
            wind_speed=lambda h: 1.5 * max(h - 59, 0),
            wind_from=270.0,
        )
    )
    fire = np.zeros((15, 300), bool)
    fire[7, 2] = True  # en la celda (1, 0)
    spread = simulate(zone, image_ground(20.0), fire, START)
    table = modelo.tabla_rothermel([1], (M1, M1, M1, 0.30, 0.75))

    def head(speed: float) -> float:
        r, *_ = modelo.frente(
            table, np.array([1]), np.array([speed]), np.array([270.0]), np.zeros(1), np.zeros(1), 0.4, K
        )
        return float(r[0])

    # El avance paso a paso desde el centro de la celda de la semilla: cuándo llega a cada celda del corredor
    expected: dict[int, float] = {}
    done, t, x = 0.0, 0.0, 0.0
    steps = [(0.0, 40.0), *((40.0 + 60 * i, 100.0 + 60 * i) for i in range(23)), (1420.0, 1440.0)]
    for begin, end in steps:
        center_h = 11 + 20 / 60 + (begin + end) / 2 / 60  # horas desde las 00:00 del 24 jul
        r = head(1.5 * (center_h - 11))
        while x + r * (end - t) >= 100 * (len(expected) + 1):
            t += (100 * (len(expected) + 1) - x) / r
            x = 100.0 * (len(expected) + 1)
            expected[len(expected) + 1] = t
        x, t = x + r * (end - t), end
        done = end
    assert done == 1440 and len(expected) > 5
    for cell, minutes in expected.items():
        if cell < 60 and minutes <= 1440:
            assert spread.arrival_min[1, cell] == pytest.approx(minutes, rel=1e-6), cell


def test_las_semillas_llegan_desde_una_imagen_en_lon_lat_por_el_centro_de_cada_pixel(tmp_path):
    zone = load_zone(write_zone(tmp_path / "lonlat"))
    # Una imagen en EPSG:4326, de píxeles de 0,0005° (~42 × 56 m), con el centro del píxel (10, 10) en el de
    # la celda (20, 20) de la zona
    lon, lat = cell_lonlat(20, 20)
    step = 0.0005
    ground = Ground(
        "EPSG:4326",
        (step, 0.0, lon - 10.5 * step, 0.0, -step, lat + 10.5 * step),
        CRS,
        (42.0, 56.0),
        42.0 * 56.0,
    )
    spread = simulate(zone, ground, one_pixel(10, 10, (21, 21)), START)
    assert np.argwhere(spread.arrival_min == 0).tolist() == [[20, 20]]


def test_lo_ya_quemado_no_vuelve_a_arder_si_cubre_la_mitad_de_la_celda_y_las_semillas_mandan(tmp_path):
    zone = load_zone(write_zone(tmp_path / "quemado"))
    burned = np.zeros((205, 205), bool)
    # Las celdas de las filas 15 a 25 y las columnas 23 a 25, enteras: un muro al este
    burned[75:130, 115:130] = True
    burned[100:105, 75:77] = True  # 10 de los 25 píxeles de la celda (20, 15): el 40 %, no la cierra
    burned[100:105, 100:105] = True  # la celda de la semilla, (20, 20): manda el fuego
    spread = simulate(zone, image_ground(20.0), one_pixel(102, 102), START, burned=burned)
    assert spread.arrival_min[20, 20] == 0
    assert np.isinf(spread.arrival_min[15:26, 23:26]).all()
    assert np.isfinite(spread.arrival_min[20, 15])
    # Al este se llega rodeando el muro: más tarde que a la misma distancia al oeste, pero dentro del día
    assert 1.5 * spread.arrival_min[20, 12] < spread.arrival_min[20, 28] < 1440


def test_las_isocronas_son_anillos_en_lon_lat_cada_hora_alrededor_de_lo_alcanzado(tmp_path):
    from pyproj import Geod

    zone = load_zone(write_zone(tmp_path / "isocronas"))
    spread = simulate(zone, image_ground(20.0), one_pixel(102, 102), START)
    isochrones = spread.isochrones()
    assert [i.hour for i in isochrones] == list(range(1, 25))
    r = modelo.rothermel([1], M1, M1, M1, 0.30, 0.75)["r0"][0] * K
    lon0, lat0 = cell_lonlat(20, 20)
    (ring,) = isochrones[11].rings  # 12 h: un solo anillo, cerrado
    assert ring.shape[1] == 2 and (ring[0] == ring[-1]).all()
    _, _, distances = Geod(ellps="WGS84").inv(np.full(len(ring), lon0), np.full(len(ring), lat0), *ring.T)
    radius = r * 720  # ~900 m; el borde de lo alcanzado, a media celda de los centros
    assert np.abs(distances - radius).max() < 0.04 * radius + 75
    # Las celdas alcanzadas en 12 h, sin la de la semilla: ~π·9² ha
    assert spread.new_area_ha(12) == pytest.approx(math.pi * (radius / 100) ** 2, rel=0.12)
    assert spread.new_area_ha(12) < spread.new_area_ha(24)


def test_la_isocrona_rodea_tambien_lo_ya_quemado_que_toca_al_fuego_y_no_lo_quemado_suelto(tmp_path):
    zone = load_zone(write_zone(tmp_path / "rodea"))
    burned = np.zeros((205, 205), bool)
    burned[90:115, 70:100] = True  # un bloque quemado de 5 × 6 celdas pegado al oeste de la semilla
    burned[10:20, 10:20] = True  # y un trozo quemado suelto, lejos, en la esquina noroeste
    spread = simulate(zone, image_ground(20.0), one_pixel(102, 102), START, burned=burned)
    (ring,) = spread.isochrones([1])[0].rings  # un solo anillo, alrededor del bloque y de la semilla
    lon, lat = ring.T
    block_lon, block_lat = cell_lonlat(20, 14)
    assert lon.min() < block_lon < lon.max() and lat.min() < block_lat < lat.max()  # el bloque queda dentro
    assert lon.min() > cell_lonlat(3, 3)[0]  # y el trozo suelto, fuera


def test_sin_fuego_activo_no_llega_a_ninguna_parte(tmp_path):
    # R15-R04-H16: sin semillas no hay hora inicial finita en la que consultar la meteorología.
    zone = load_zone(write_zone(tmp_path / "sin-fuego", wind_speed=20.0))
    spread = simulate(zone, image_ground(20.0), np.zeros((205, 205), bool), START)
    assert np.isinf(spread.arrival_min).all()
    assert spread.new_area_ha(24) == 0
    assert all(not isochrone.rings for isochrone in spread.isochrones())


@pytest.mark.parametrize("weather_hours", [80, 120], ids=["acaba antes de las 24 h", "sin las 48 h de antes"])
def test_si_la_meteorologia_no_cubre_la_propagacion_lo_dice(tmp_path, weather_hours):
    zone = load_zone(write_zone(tmp_path / "corta", hours=weather_hours))
    start = START if weather_hours == 80 else START.replace(day=23)  # el 23 a las 11:20: solo 35 h antes
    with pytest.raises(ValueError, match="no cubre 24 h"):
        simulate(zone, image_ground(20.0), one_pixel(102, 102), start)


def test_la_sensibilidad_repite_la_propagacion_con_las_dos_k_de_r04(tmp_path):
    zone = load_zone(write_zone(tmp_path / "sensibilidad"))
    spread = potential_spread(zone, image_ground(20.0), one_pixel(102, 102), START)
    assert (spread.central.k, spread.low.k, spread.high.k) == (0.8017, 0.5477, 0.8888) == (K, *K_SENSITIVITY)
    # Con condiciones constantes, la llegada va como 1/k
    for run in (spread.low, spread.high):
        assert run.arrival_min[20, 26] == pytest.approx(
            spread.central.arrival_min[20, 26] * K / run.k, rel=1e-6
        )
    assert spread.low.new_area_ha(24) < spread.central.new_area_ha(24) < spread.high.new_area_ha(24)


def test_busca_la_primera_zona_que_cubre_el_fuego_y_las_horas(tmp_path):
    write_zone(tmp_path / "a-corta", hours=80)  # cubre el sitio, pero su meteorología acaba antes
    write_zone(tmp_path / "b-buena")
    write_zone(tmp_path / "c-tambien")
    (tmp_path / "d-a-medias").mkdir()  # una descarga cortada, sin zona.json
    zone = load_zone(tmp_path / "b-buena")
    west, south, east, north = zone.box
    inside = Box(west + 0.01, south + 0.01, east - 0.01, north - 0.01)
    found = find_zone(tmp_path, inside, START)
    assert found is not None and found.name == "b-buena"
    assert find_zone(tmp_path, Box(west - 0.1, south, east, north), START) is None  # sale de la zona
    assert find_zone(tmp_path / "no-existe", inside, START) is None


def test_la_humedad_del_combustible_arranca_dos_dias_antes_de_la_imagen_por_mucho_que_se_haya_bajado(
    tmp_path,
):
    # Como R04: la humedad del muerto de 1, 10 y 100 h parte de un valor fijo a las 00:00 UTC de dos días
    # antes de la imagen (el 22 jul para la del 24). Lo de antes no cuenta: una zona con 8 días más de
    # meteorología, muy húmedos, da lo mismo. La hojarasca con matorral (modelo 10) tiene combustible de 100
    # h, el más lento.
    def humidity(h: int) -> float:
        return 95.0 if h < 0 else 20.0

    common = {"fuel": 10, "wind_speed": 15.0, "wind_from": 270.0}
    short = load_zone(write_zone(tmp_path / "corta", **common))
    long = load_zone(
        write_zone(tmp_path / "larga", hours=120 + 192, start_offset_h=-192, humidity=humidity, **common)
    )
    a = simulate(short, image_ground(20.0), one_pixel(102, 102), START)
    b = simulate(long, image_ground(20.0), one_pixel(102, 102), START)
    reached = np.isfinite(a.arrival_min)
    assert reached.sum() > 20 and np.array_equal(reached, np.isfinite(b.arrival_min))
    assert b.arrival_min[reached] == pytest.approx(a.arrival_min[reached], rel=1e-6)


def test_la_zona_dice_de_donde_sale_su_combustible_segun_el_propio_combustible(tmp_path):
    # El script apunta la fuente en combustible.tif (y en zona.json, que se reescribe después): manda la del
    # combustible, que se sustituye de golpe con él. Sin nada, es el del MFE.
    plan_b = write_zone(tmp_path / "plan-b", fuel_source="worldcover")
    meta = json.loads((plan_b / "zona.json").read_text())
    (plan_b / "zona.json").write_text(json.dumps({**meta, "fuel": "mfe"}))  # aún sin reescribir
    assert load_zone(plan_b).fuel_source == "worldcover"
    assert load_zone(write_zone(tmp_path / "mfe")).fuel_source == "mfe"
    with pytest.raises(ValueError, match="combustible"):
        load_zone(write_zone(tmp_path / "rara", fuel_source="otro"))


def test_dice_si_el_fuego_llega_al_borde_de_la_zona_y_se_corta(tmp_path):
    # En la zona de 41 × 41 celdas, el círculo de 24 h (~1,8 km) no llega al borde; en una de 15 × 15, sí
    wide = load_zone(write_zone(tmp_path / "ancha"))
    assert not simulate(wide, image_ground(20.0), one_pixel(102, 102), START).reaches_edge
    narrow = load_zone(write_zone(tmp_path / "estrecha", shape=(15, 15)))
    assert simulate(narrow, image_ground(20.0), one_pixel(37, 37, (75, 75)), START).reaches_edge
