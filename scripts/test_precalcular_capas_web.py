"""Pruebas de scripts/precalcular_capas_web.py: la orden entera sobre un repo de mentira con un par sintético, en
metros alrededor de un punto de la Sierra Oeste. Se lanza con uv y las dependencias del bloque PEP 723 del script,
como la lanza el equipo.

    uv run --no-project --with pytest pytest -q scripts/test_precalcular_capas_web.py

La escena: el perímetro del incendio es un cuadrado de 2 km con la esquina suroeste en el origen, todo área quemada,
y el fuego activo, un cuadrado de 100 m pegado a su borde este, entre 900 y 1000 m de altura.
"""

import json
import math
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).with_name("precalcular_capas_web.py")
SLUG = "prueba-2026-07-26"
# Los metros, en grados alrededor de un punto de la Sierra Oeste, con la misma aproximación plana que el script
LON0, LAT0 = -4.5, 40.3
M_LAT = 1 / 111_320
M_LON = M_LAT / math.cos(math.radians(LAT0))


def punto(x, y):
    """El punto a (x, y) metros del origen, en lon/lat."""
    return [LON0 + x * M_LON, LAT0 + y * M_LAT]


def rectangulo(x0, y0, x1, y1):
    anillo = [punto(x0, y0), punto(x1, y0), punto(x1, y1), punto(x0, y1), punto(x0, y0)]
    return {"type": "Polygon", "coordinates": [anillo]}


def capa(kind, geometria, **resto):
    contornos = {"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {"level": "high"}, "geometry": geometria}]}
    return {"kind": kind, "status": "ok", "contours": {"lonlat": contornos}, **resto}


def analisis():
    """El análisis del par, con lo que lee el script. La huella, de 40 km de lado y centrada en el origen."""
    quemado = rectangulo(0, 0, 2000, 2000)
    return {
        "id": "a1b2c3",
        "acquisition_date": {"value": "2026-07-26", "time": {"utc": "10:56:00", "source": "approximate"}},
        "georeference": {"corners_lonlat": [punto(-20_000, 20_000), punto(20_000, 20_000), punto(20_000, -20_000), punto(-20_000, -20_000)]},
        "layers": [
            capa("burned_area", quemado, fire_perimeter={"lonlat": quemado}),
            capa("active_fire", rectangulo(2000, 900, 2100, 1000)),
        ],
    }


def via(highway, ref, name, *xy):
    return {"type": "Feature", "properties": {"highway": highway, "ref": ref, "name": name},
            "geometry": {"type": "LineString", "coordinates": [punto(x, y) for x, y in xy]}}


CARRETERAS = [
    # La M-501 en dos vías de OSM: cruza el perímetro por x = 0 y por x = 2000, a 700 m del fuego activo
    via("primary", "M-501", "Carretera de prueba", (-1000, 1700), (1500, 1700)),
    via("primary_link", "M-501", None, (1500, 1700), (3000, 1700)),
    # La AV-562 pasa a 300 m del fuego activo, sin entrar en el perímetro
    via("secondary", "AV-562", None, (2400, -1000), (2400, 3000)),
    # Una sin código ni nombre que lo atraviesa de sur a norte
    via("unclassified", None, None, (1000, -500), (1000, 2500)),
    # Y una lejos, a 3 km: no está afectada
    via("tertiary", "CL-1", None, (-1000, 5000), (3000, 5000)),
    # Otra vía con el código de la M-501, a 2,5 km al sur y sin tocar la M-501: no es su recorrido
    via("primary", "M-501", None, (-1000, -2500), (3000, -2500)),
    # La CV-9 atraviesa el área quemada de sur a norte en vías de 15 m, como un tramo de puentes y cruces en OSM
    *(via("tertiary", "CV-9", None, (500, y), (500, y + 15)) for y in range(-600, 2600, 15)),
    # Una calle con 30 m dentro del área quemada, lejos del fuego activo: no llega a recorrerla, no está afectada
    via("tertiary", None, "Calle de 30 m", (300, 300), (330, 300)),
]


@pytest.fixture
def repo(tmp_path):
    """Una copia del script en el scripts/ de un repo de mentira, con el par en la galería y las carreteras de su
    zona: lee su frontend/public/results/ y su data/external/ y escribe en su frontend/public/capas/."""
    raiz = tmp_path / "repo"
    (raiz / "scripts").mkdir(parents=True)
    shutil.copy(SCRIPT, raiz / "scripts")
    resultados = raiz / "frontend" / "public" / "results"
    (resultados / SLUG).mkdir(parents=True)
    (resultados / SLUG / "analysis.json").write_text(json.dumps(analisis()))
    entrada = {"slug": SLUG, "official": True, "path": f"{SLUG}/analysis.json"}
    (resultados / "index.json").write_text(json.dumps({"results": [entrada]}))
    zona = {"type": "FeatureCollection", "name": "prueba-2026", "bbox": [*punto(-10_000, -10_000), *punto(10_000, 10_000)],
            "source": {"attribution": "© colaboradores de OpenStreetMap", "license": "ODbL 1.0"}, "features": CARRETERAS}
    (raiz / "data" / "external" / "carreteras").mkdir(parents=True)
    (raiz / "data" / "external" / "carreteras" / "prueba-2026.geojson").write_text(json.dumps(zona))
    return raiz


def precalcular(raiz, *args, check=True):
    orden = ["uv", "run", "-q", str(raiz / "scripts" / SCRIPT.name), "--sin-red", *map(str, args)]
    return subprocess.run(orden, capture_output=True, text=True, timeout=300, check=check)


def leer(raiz, nombre):
    return json.loads((raiz / "frontend" / "public" / "capas" / SLUG / nombre).read_text())


def test_las_carreteras_afectadas_con_sus_estados_primero_las_del_fuego_activo(repo):
    precalcular(repo)
    c = leer(repo, "carreteras.json")
    assert c["attribution"] == "© colaboradores de OpenStreetMap (ODbL)"
    assert c["near_active_fire_m"] == 500
    assert c["analysis_id"] == "a1b2c3"
    av, m501, cv9 = c["roads"]  # la CL-1, a 3 km, no está
    assert cv9["ref"] == "CV-9" and cv9["burned_length_m"] == pytest.approx(2000, abs=20)

    assert av["ref"] == "AV-562" and av["road_class"] == "secondary"
    assert av["states"] == ["near_active_fire"]
    assert av["active_fire_distance_m"] == pytest.approx(300, abs=2)
    assert av["crossings"] == 0 and av["crossings_lonlat"] == []
    assert av["burned_length_m"] == 0

    # Las dos vías de la M-501, juntas, con la clase más alta y el nombre que trae una de ellas
    assert (m501["ref"], m501["name"], m501["road_class"]) == ("M-501", "Carretera de prueba", "primary")
    assert m501["states"] == ["crosses_fire_perimeter", "in_burned_area"]
    assert m501["crossings"] == 2
    assert sorted(m501["crossings_lonlat"]) == [pytest.approx(punto(0, 1700), abs=2e-5), pytest.approx(punto(2000, 1700), abs=2e-5)]
    assert m501["burned_length_m"] == pytest.approx(2000, abs=5)
    assert m501["active_fire_distance_m"] == pytest.approx(700, abs=2)

    # Los tramos sin código ni nombre no van en la lista: se cuentan aparte
    assert c["unnamed"] == {"segments": 1, "burned_length_m": pytest.approx(2000, abs=5)}


def test_una_carretera_sin_ningun_estado_no_esta_en_la_lista(repo):
    precalcular(repo)
    carreteras = leer(repo, "carreteras.json")["roads"]
    assert "Calle de 30 m" not in {r["name"] for r in carreteras}
    assert all(r["states"] for r in carreteras)


def extremos(geometria, eje):
    """Lo mínimo y lo máximo de una MultiLineString en el eje 0 (lon) o 1 (lat)."""
    assert geometria["type"] == "MultiLineString"
    valores = [p[eje] for linea in geometria["coordinates"] for p in linea]
    return min(valores), max(valores)


def test_de_cada_carretera_su_recorrido_lo_cortado_lo_que_esta_en_riesgo_y_su_escudo(repo):
    precalcular(repo)
    av, m501, cv9 = leer(repo, "carreteras.json")["roads"]
    # La M-501: entera en gris (las dos vías, de −1 km a 3 km), cortada justo donde recorre el área quemada (de 0 a
    # 2 km) y sin nada en riesgo: pasa a 700 m del fuego activo
    assert extremos(m501["course"], 0) == (pytest.approx(punto(-1000, 0)[0], abs=2e-5), pytest.approx(punto(3000, 0)[0], abs=2e-5))
    assert extremos(m501["cut"], 0) == (pytest.approx(punto(0, 0)[0], abs=2e-5), pytest.approx(punto(2000, 0)[0], abs=2e-5))
    assert extremos(m501["course"], 1)[0] == pytest.approx(punto(0, 1700)[1], abs=2e-5)  # sin la vía suelta del sur
    assert m501["at_risk"]["coordinates"] == []
    assert m501["geometry"] == m501["cut"]  # lo afectado: lo cortado y lo que está en riesgo
    # El escudo, en medio de su tramo afectado más largo, con sus dos vías unidas: de 0 a 2000 m
    assert m501["label_lonlat"] == pytest.approx(punto(1000, 1700), abs=2e-5)
    # La AV-562: nada cortado; en riesgo, lo que pasa a 500 m o menos del fuego activo (a 300 m de x, de y = 500 a 1400)
    assert av["cut"]["coordinates"] == []
    assert extremos(av["at_risk"], 1) == (pytest.approx(punto(0, 500)[1], abs=2e-5), pytest.approx(punto(0, 1400)[1], abs=2e-5))
    assert av["label_lonlat"] == pytest.approx(punto(2400, 950), abs=2e-5)
    # La CV-9, hecha de vías de 15 m: su recorrido y lo cortado, de una pieza, sin los huecos de las vías cortas
    assert len(cv9["course"]["coordinates"]) == 1
    assert extremos(cv9["course"], 1) == (pytest.approx(punto(0, -600)[1], abs=2e-5), pytest.approx(punto(0, 2610)[1], abs=2e-5))
    assert len(cv9["cut"]["coordinates"]) == 1
    assert extremos(cv9["cut"], 1) == (pytest.approx(punto(0, 0)[1], abs=2e-5), pytest.approx(punto(0, 2000)[1], abs=2e-5))


def test_sin_las_carreteras_de_la_zona_no_las_escribe_y_da_el_comando_que_las_baja(repo):
    shutil.rmtree(repo / "data" / "external" / "carreteras")
    resultado = precalcular(repo)
    assert not (repo / "frontend" / "public" / "capas" / SLUG / "carreteras.json").exists()
    assert "uv run scripts/descargar_carreteras.py --bbox" in resultado.stdout


# La malla del viento: de 0,2° y con 0,3° de margen alrededor de la huella (de 40,12 a 40,48 de latitud y de −4,74 a
# −4,26 de longitud)
LATS = [39.8, 40.0, 40.2, 40.4, 40.6, 40.8]
LONS = [-5.2, -5.0, -4.8, -4.6, -4.4, -4.2, -4.0, -3.8]
HORAS = [f"2026-07-26T{h:02d}:00" for h in range(24)]


def respuesta(variable, velocidad, direccion):
    """La respuesta de Open-Meteo de un punto: la velocidad (km/h) y de dónde sopla (grados), según la hora."""
    return {"hourly": {"time": HORAS, f"wind_speed_{variable}": [velocidad(t) for t in HORAS],
                       f"wind_direction_{variable}": [direccion] * len(HORAS)}}


def escribir_cache_del_viento(raiz):
    """La caché del viento del par, como la deja el script: a 10 m, del norte, a 10 km/h a las 10:00 y a 16 a las
    11:00 en la primera fila de la malla (la del sur), y el doble, el triple… en las siguientes; a 850 hPa, del oeste, a
    36 km/h."""
    suelo = [respuesta("10m", lambda t, k=i + 1: k * {"2026-07-26T10:00": 10, "2026-07-26T11:00": 16}.get(t, 0), 0)
             for i, _ in enumerate(LATS) for _ in LONS]
    alto = [respuesta("850hPa", lambda t: 36, 270) for _ in LATS for _ in LONS]
    cache = {"lats": LATS, "lons": LONS, "start_date": "2026-07-26", "end_date": "2026-07-26", "suelo": suelo, "alto": alto}
    (raiz / "data" / "external" / "viento").mkdir(parents=True)
    (raiz / "data" / "external" / "viento" / f"{SLUG}.json").write_text(json.dumps(cache))


def test_el_viento_a_la_hora_de_la_imagen_en_una_malla_alrededor_de_la_huella(repo):
    escribir_cache_del_viento(repo)
    precalcular(repo)
    v = leer(repo, "viento.json")
    assert (v["lats"], v["lons"], v["paso"]) == (LATS, LONS, 0.2)
    assert v["fuente"] == "ECMWF IFS (Open-Meteo)"
    assert v["utc"] == "10:56"
    # Hacia donde sopla, en km/h: el del norte va hacia el sur (v < 0), interpolado entre las 10:00 y las 11:00. Los
    # puntos, por filas de sur a norte y, en cada una, de oeste a este.
    assert v["suelo"]["u"] == [0] * 48
    assert v["suelo"]["v"] == [pytest.approx(-15.6 * (i + 1)) for i, _ in enumerate(LATS) for _ in LONS]
    assert v["alto"] == {"u": [36] * 48, "v": [0] * 48}


def test_sin_red_y_sin_la_cache_no_escribe_el_viento_y_lo_dice(repo):
    resultado = precalcular(repo)
    assert not (repo / "frontend" / "public" / "capas" / SLUG / "viento.json").exists()
    assert "sin red" in resultado.stdout


def test_sin_zona_de_propagacion_no_la_escribe_y_da_el_comando_que_la_baja_con_la_caja_del_incendio(repo):
    resultado = precalcular(repo)
    assert not (repo / "frontend" / "public" / "capas" / SLUG / "propagacion.json").exists()
    oeste, sur = punto(0, 0)
    este, norte = punto(2000, 2000)
    assert (f"uv run scripts/descargar_propagacion.py --bbox {oeste:.4f} {sur:.4f} {este:.4f} {norte:.4f} "
            f"--zona {SLUG} --fecha 2026-07-26") in resultado.stdout


def llegadas(nucleos):
    """La llegada del fuego a cada núcleo, con `llegada_al_nucleo` del script y las dependencias de su bloque PEP 723,
    en una malla de 10 × 10 celdas de 100 m en la que el fuego avanza hacia el este una celda por hora desde la columna
    0, y no llega a las filas de la 5 en adelante (sin combustible). Cada núcleo, por su (columna, fila) en la malla."""
    codigo = ("import json, sys; sys.path.insert(0, sys.argv[1]); import numpy as np; import precalcular_capas_web as p\n"
              "llegada = np.tile(np.arange(10) * 60.0, (10, 1)); llegada[5:] = np.inf\n"
              "print(json.dumps([p.llegada_al_nucleo(llegada, c, f) for c, f in json.loads(sys.argv[2])]))")
    orden = ["uv", "run", "-q", "--no-project", "--with", "numpy", "--with", "pillow", "--with", "shapely>=2", "python", "-c",
             codigo, str(SCRIPT.parent), json.dumps(nucleos)]
    return json.loads(subprocess.run(orden, capture_output=True, text=True, timeout=300, check=True).stdout)


def test_la_llegada_a_un_nucleo_es_la_mas_temprana_a_dos_celdas_de_su_punto():
    # A 550 m del frente, el fuego llega a 2 celdas de su punto en 3 h: su punto suele caer en suelo urbano, sin combustible
    assert llegadas([[5.5, 2.5]]) == [180]
    # Si ya ardía, 0; si la zona no llega a él, nunca
    assert llegadas([[0.5, 2.5], [5.5, 8.5]]) == [0, None]
    # Pegado a la zona, lo que tiene a 2 celdas dentro; más lejos, nada
    assert llegadas([[-1.5, 2.5], [-10, 2.5], [5.5, 30]]) == [0, None, None]


def test_deja_como_estan_los_dias_anteriores_precalculados_aparte(repo):
    tiempo = repo / "frontend" / "public" / "capas" / SLUG / "tiempo"
    tiempo.mkdir(parents=True)
    (tiempo / "tiempo.json").write_text('{"days": []}')
    precalcular(repo)
    assert sorted(p.name for p in tiempo.iterdir()) == ["tiempo.json"]
    assert (tiempo / "tiempo.json").read_text() == '{"days": []}'
