# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy", "pillow", "shapely>=2"]
# ///
"""Las capas de la maqueta del cliente final que el análisis aún no trae, precalculadas para cada par oficial de la
galería: las carreteras afectadas, el viento, la propagación potencial y los días anteriores. Las enseña la web
(frontend/src/capas/) sin tocar el contrato ni regenerar los análisis: es una excepción al registro de extras
(ADR 0008). Pasar cada una a su extra queda pendiente.

Uso (desde la raíz del repo; ~40 s los tres pares, casi todo la propagación):
    uv run scripts/precalcular_capas_web.py                    # los pares oficiales de frontend/public/results/
    uv run scripts/precalcular_capas_web.py --par <slug>…      # solo esos
    uv run scripts/precalcular_capas_web.py --sin-red          # el viento, solo de su caché
    uv run --no-project --with pytest pytest -q scripts/test_precalcular_capas_web.py  # sus pruebas

Escribe en frontend/public/capas/<slug>/ (en git), aparte de frontend/public/results/<slug>/, que `wildfire precompute`
borra al regenerarlo. Los tipos de cada archivo están en frontend/src/capas/types.ts.
    carreteras.json        las carreteras afectadas, agrupadas por código, con la cita de OSM (ODbL)
    viento.json            el viento a 10 m y a 850 hPa a la hora de la imagen, en una malla de 0,2° alrededor de la huella
    propagacion.json       la propagación potencial hasta +24 h desde la imagen (wildfire.spread), con las bandas
    propagacion-<h>h.png   de llegada hasta cada hora en imágenes
Lo que no se puede calcular (sin datos de la zona, sin red…) no se escribe, se dice con el comando que lo arregla y
deja como estaba lo de antes. Los días anteriores de Ávila-Madrid (tiempo/) se precalcularon una vez aparte, de un
análisis de las escenas previas de la Sierra Oeste que no está en el repositorio: este script no los toca.

Lo lee de los análisis de la galería (frontend/public/results/), de la capa de EMS de la web (frontend/public/ems/, el
contraste de la propagación) y de data/external/ (docs/preparacion.md §4): las carreteras de OpenStreetMap
(carreteras/, de scripts/descargar_carreteras.py) y las zonas de la propagación (propagacion/). En un worktree sin data/external/, el de la copia principal
del repositorio.
- La propagación necesita el entorno del backend: el script se lanza a sí mismo con `uv run --project backend` (en un
  worktree nuevo, primero `make setup`).
- El viento, con red una vez: Open-Meteo, a data/external/viento/<slug>.json (y el de las horas modeladas, a
  <slug>-propagacion.json); después, sin conexión.
"""

import argparse
import json
import math
import re
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import numpy as np
import shapely
from PIL import Image
from shapely import make_valid
from shapely.geometry import LineString, MultiLineString, Polygon, mapping, shape
from shapely.ops import unary_union

RAIZ = Path(__file__).resolve().parents[1]
RESULTADOS = RAIZ / "frontend" / "public" / "results"
CAPAS = RAIZ / "frontend" / "public" / "capas"

M_POR_GRADO = 111_320
# «Junto al fuego activo»: 500 m, como la maqueta. wildfire.roads usa 1 km; cuál queda se decide al pasar la
# capa a su extra.
JUNTO_AL_FUEGO_M = 500
ENTORNO_M = 3000  # el recorrido de una carretera afectada, en gris: hasta 3 km alrededor del perímetro del incendio
DENTRO_MIN_M = 50  # una vía «recorre el área quemada» desde estos metros dentro
CLASES = ("motorway", "trunk", "primary", "secondary", "tertiary", "unclassified")  # de más a menos importante
ESTADOS = ("near_active_fire", "crosses_fire_perimeter", "in_burned_area")  # en este orden
# La malla del viento: de 0,2° y no de 0,1° como la maqueta, porque Open-Meteo cuenta cada punto como una llamada y
# con 0,1° los tres pares pasaban de su límite por minuto (HTTP 429). El de 850 hPa es de 0,25° de todas formas.
MALLA_GRADOS = 0.2
MARGEN_GRADOS = 0.3
FUENTE_VIENTO = "ECMWF IFS (Open-Meteo)"
OPEN_METEO = (  # (clave, API, nivel, modelo)
    ("suelo", "https://archive-api.open-meteo.com/v1/archive", "10m", "ecmwf_ifs"),
    ("alto", "https://historical-forecast-api.open-meteo.com/v1/forecast", "850hPa", "ecmwf_ifs025"),
)
HORAS_MODELO = (3, 6, 12, 24)  # las de la propagación potencial desde la imagen
# 0–3, 3–6, 6–12 y 12–24 h, de la paleta YlOrRd de R04, como la maqueta
BANDAS_RGBA = ((189, 0, 38, 150), (240, 59, 32, 130), (253, 141, 60, 110), (254, 204, 92, 95))
RADIO_CELDAS = 2  # la llegada a un núcleo: el mínimo en 2 celdas alrededor de su punto
LADO_MAXIMO = 2048  # el de las imágenes del mapa de la galería (GALLERY_MAX_SIDE, en wildfire/cli.py)
FUENTE_VIENTO_ZONA = "ECMWF IFS (Open-Meteo); a 10 m, el de la zona de la propagación"
SIN_ZONA = 3  # el código de salida de `modelo()` sin zona de propagación
FALLOS: list[str] = []  # lo que ha fallado sin esperarlo: el script sigue con lo demás y acaba con error


def redondea(geom: dict, n: int = 5) -> dict:
    """La geometría GeoJSON con n decimales (5 ≈ 1 m)."""
    def r(c):
        return [round(c[0], n), round(c[1], n)] if isinstance(c[0], (int, float)) else [r(x) for x in c]
    return {"type": geom["type"], "coordinates": r(geom["coordinates"])}


class Metros:
    """Lon/lat ↔ metros con la aproximación plana de la zona: basta para unas decenas de km."""

    def __init__(self, lat0: float):
        self.mx = M_POR_GRADO * math.cos(math.radians(lat0))

    def a(self, g):
        return shapely.transform(g, lambda c: c * [self.mx, M_POR_GRADO])

    def de(self, g):
        return shapely.transform(g, lambda c: c / [self.mx, M_POR_GRADO])


def poligonos(geom: dict) -> list[Polygon]:
    g = shape(geom)
    g = make_valid(g) if not g.is_valid else g
    return [p for p in getattr(g, "geoms", [g]) if isinstance(p, Polygon)]


def capa_de(a: dict, kind: str) -> dict | None:
    """La capa `kind` del análisis, si está bien."""
    return next((l for l in a["layers"] if l["kind"] == kind and l.get("status", "ok") == "ok"), None)


def contornos(capa: dict | None, niveles=("high", "nominal", "low")) -> list[Polygon]:
    """Los polígonos en lon/lat de los niveles `niveles` de la capa."""
    if not capa or not capa.get("contours"):
        return []
    return [p for f in capa["contours"]["lonlat"]["features"] if f["properties"]["level"] in niveles
            for p in poligonos(f["geometry"])]


def rango_clase(highway: str) -> int:
    return CLASES.index(highway) if highway in CLASES else len(CLASES)


def zona_de_carreteras(carpeta: Path, caja: tuple[float, float, float, float]) -> Path | None:
    """La primera zona de carreteras en `carpeta`, por nombre, cuya caja cubre `caja` (oeste, sur, este, norte), como
    `wildfire.roads.find_zone`. De cada archivo se lee solo su caja, que va arriba."""
    for ruta in sorted(carpeta.glob("*.geojson")):
        try:
            with ruta.open(encoding="utf-8") as f:
                hallada = re.search(r'"bbox"\s*:\s*\[([^\]]*)\]', f.read(4096))
            oeste, sur, este, norte = ([float(v) for v in hallada[1].split(",")] if hallada
                                       else json.loads(ruta.read_text(encoding="utf-8"))["bbox"])
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if oeste <= caja[0] and sur <= caja[1] and este >= caja[2] and norte >= caja[3]:
            return ruta
    return None


def lineas(g, minimo_m: float = 20) -> list[LineString]:
    """Las líneas de una geometría de shapely de más de `minimo_m` (la intersección puede dar puntos o colecciones)."""
    if g.is_empty:
        return []
    partes = getattr(g, "geoms", [g])
    return [t for p in partes for t in (lineas(p, minimo_m) if hasattr(p, "geoms") else [p])
            if isinstance(t, LineString) and t.length > minimo_m]


def carreteras(slug: str, a: dict, m: Metros, ext: Path) -> dict | None:
    """Las carreteras afectadas: las corta el perímetro del incendio, recorren el área quemada
    (alto y medio) o pasan a `JUNTO_AL_FUEGO_M` o menos del fuego activo. Agrupadas por código (o por nombre si no
    tienen); las que no tienen ninguno de los dos, solo contadas. Primero las que pasan junto al fuego activo, por
    distancia; después, por clase y por lo que recorren dentro. None si no hay perímetro del incendio o carreteras de
    la zona.

    De cada una, para el mapa: su recorrido hasta `ENTORNO_M` del perímetro (`course`, en gris), lo que recorre del área
    quemada (`cut`, cortada) y lo que pasa junto al fuego activo fuera de ella (`at_risk`, en riesgo). `geometry` es lo
    afectado, `cut` y `at_risk` juntos; una carretera sin nada afectado no va en la lista."""
    capa_quemado, capa_fuego = capa_de(a, "burned_area"), capa_de(a, "active_fire")
    if not capa_quemado or not capa_quemado.get("fire_perimeter"):
        print(f"{slug}: sin perímetro del incendio, sin carreteras afectadas")
        return None
    # En metros: el perímetro del incendio, su borde, el área quemada (alto y medio) y el fuego activo
    perimetro = unary_union([m.a(p) for p in poligonos(capa_quemado["fire_perimeter"]["lonlat"])])
    caja = m.de(perimetro).bounds
    ruta = zona_de_carreteras(ext / "carreteras", caja)
    if ruta is None:
        print(f"{slug}: sin las carreteras de la zona: uv run scripts/descargar_carreteras.py --bbox "
              f"{' '.join(f'{v:.4f}' for v in caja)} --zona {slug}")
        return None
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    borde = perimetro.boundary
    quemado = unary_union([m.a(p).simplify(6) for p in contornos(capa_quemado, ("high", "nominal"))])
    fuego = unary_union([m.a(p) for p in contornos(capa_fuego)])
    riesgo = fuego.buffer(JUNTO_AL_FUEGO_M).difference(quemado)
    entorno = perimetro.envelope.buffer(ENTORNO_M).envelope
    for g in (quemado, riesgo, entorno):
        shapely.prepare(g)
    # Las vías de OSM de cada carretera, juntas: OSM la parte en muchas (un puente, un cruce), algunas de pocos metros
    grupos: dict[str, dict] = {}
    for f in datos["features"]:
        props = f["properties"]
        g = m.a(shape(f["geometry"]))
        if not entorno.intersects(g):
            continue
        clave = props.get("ref") or props.get("name") or ""  # "": los tramos sin código ni nombre, juntos
        clase = (props.get("highway") or "").removesuffix("_link")
        grupo = grupos.setdefault(clave, {"ref": props.get("ref"), "name": None, "clase": clase, "vias": []})
        grupo["name"] = grupo["name"] or props.get("name")
        if rango_clase(clase) < rango_clase(grupo["clase"]):
            grupo["clase"] = clase
        grupo["vias"].append(g)

    def afectada(gr: dict) -> dict | None:
        """La carretera unida, recortada y medida; None si no tiene nada cortado ni en riesgo, o si no recorre
        `DENTRO_MIN_M` del área quemada: un tramo de `lineas` (20 m) puede quedarse corto de `DENTRO_MIN_M`. Se recorta después de unir sus
        vías: recortadas una a una, el mínimo de `lineas` se llevaba las vías cortas enteras y dejaba huecos."""
        red = shapely.line_merge(unary_union(gr["vias"]))
        cortada, en_riesgo = lineas(red.intersection(quemado)), lineas(red.intersection(riesgo))
        afectado = cortada + en_riesgo
        if not afectado:
            return None
        cortes = red.intersection(borde)
        puntos = [m.de(c.centroid) for c in getattr(cortes, "geoms", [cortes]) if not c.is_empty]
        dentro = sum(t.length for t in cortada)
        dist = None if fuego.is_empty else red.distance(fuego)
        estados = [e for e, si in zip(ESTADOS, (dist is not None and dist <= JUNTO_AL_FUEGO_M, bool(puntos),
                                                dentro >= DENTRO_MIN_M), strict=True) if si]
        if not estados:
            return None
        # El recorrido: lo que está unido a lo afectado, sin las vías del mismo nombre o código que no lo tocan
        tocado = MultiLineString(afectado).buffer(2)
        piezas = unary_union([t.buffer(1) for t in lineas(red.intersection(entorno), 0)])
        unido = unary_union([p for p in getattr(piezas, "geoms", [piezas]) if p.intersects(tocado)])
        return {"estados": estados, "cortes": puntos, "dentro": dentro, "dist": dist, "cortada": cortada,
                "en_riesgo": en_riesgo, "recorrido": lineas(red.intersection(entorno).intersection(unido))}

    sin_nombre = grupos.pop("", None)
    sin_nombre = sin_nombre and afectada(sin_nombre)

    def multi(tramos: list[LineString], tol: float) -> dict:
        if not tramos:
            return {"type": "MultiLineString", "coordinates": []}
        return redondea(mapping(m.de(MultiLineString([t.simplify(tol) for t in tramos]))))

    lista = []
    for gr in grupos.values():
        c = afectada(gr)
        if c is None:
            continue
        afectado = c["cortada"] + c["en_riesgo"]
        largo = max(afectado, key=lambda t: t.length)
        escudo = m.de(largo.interpolate(0.5, normalized=True))
        lista.append({
            "ref": gr["ref"], "name": gr["name"], "road_class": gr["clase"],
            "states": c["estados"],
            "crossings": len(c["cortes"]),
            "crossings_lonlat": [[round(p.x, 5), round(p.y, 5)] for p in c["cortes"][:40]],
            "burned_length_m": round(c["dentro"]),
            "active_fire_distance_m": None if c["dist"] is None else round(c["dist"]),
            "label_lonlat": [round(escudo.x, 5), round(escudo.y, 5)],
            "course": multi(c["recorrido"], 10),
            "cut": multi(c["cortada"], 5),
            "at_risk": multi(c["en_riesgo"], 5),
            "geometry": multi(afectado, 5),
        })
    junto = lambda r: "near_active_fire" in r["states"]  # noqa: E731
    lista.sort(key=lambda r: (not junto(r), r["active_fire_distance_m"] if junto(r) else 0, rango_clase(r["road_class"]),
                              -r["burned_length_m"]))
    fuente = datos.get("source") or {}
    return {
        "analysis_id": a["id"],
        "attribution": f"{fuente.get('attribution', '© colaboradores de OpenStreetMap')} (ODbL)",
        "near_active_fire_m": JUNTO_AL_FUEGO_M,
        "roads": lista,
        "unnamed": ({"segments": len(sin_nombre["cortada"] + sin_nombre["en_riesgo"]),
                     "burned_length_m": round(sin_nombre["dentro"])} if sin_nombre else None),
    }


def instante(a: dict) -> datetime:
    """La hora de la imagen, en UTC."""
    fecha = a["acquisition_date"]
    return datetime.fromisoformat(f"{fecha['value']}T{fecha['time']['utc']}").replace(tzinfo=UTC)


def malla_del_viento(esquinas: list[list[float]]) -> tuple[list[float], list[float]]:
    """Las latitudes y longitudes de la malla del viento: de `MALLA_GRADOS` y con `MARGEN_GRADOS` alrededor de la
    huella, de sur a norte y de oeste a este."""
    n = round(1 / MALLA_GRADOS)

    def eje(valores):
        return [round(x / n, 1) for x in range(math.floor((min(valores) - MARGEN_GRADOS) * n),
                                               math.ceil((max(valores) + MARGEN_GRADOS) * n) + 1)]
    return eje([c[1] for c in esquinas]), eje([c[0] for c in esquinas])


def pide_json(url: str):
    pedido = urllib.request.Request(url, headers={"User-Agent": "indra-challenge/1.0 (III Malackathon)"})
    for intento in range(4):  # si Open-Meteo corta por exceso de llamadas, espera a que pase el minuto
        try:
            return json.load(urllib.request.urlopen(pedido, timeout=120))
        except urllib.error.HTTPError as e:
            if e.code != 429 or intento == 3:
                raise
            print("Open-Meteo: demasiadas llamadas; espero 65 s")
            time.sleep(65)


def baja_viento(lats: list[float], lons: list[float], desde: date, hasta: date, cache: Path, red: bool,
                niveles: tuple[str, ...] = ("suelo", "alto")) -> dict | None:
    """Las series horarias de Open-Meteo de cada punto de la malla en `niveles` (de `OPEN_METEO`), del día `desde` al
    `hasta` (en UTC): de la caché, si es de esta malla y estas fechas; si no, de la red, y se guardan en ella. None sin
    red ni caché."""
    clave = {"lats": lats, "lons": lons, "start_date": desde.isoformat(), "end_date": hasta.isoformat()}
    if cache.exists():
        guardado = json.loads(cache.read_text(encoding="utf-8"))
        if {k: guardado.get(k) for k in clave} == clave:
            return guardado
    if not red:
        return None
    puntos = [(la, lo) for la in lats for lo in lons]
    datos = {**clave, **{nombre: [] for nombre in niveles}}
    for nombre, base, nivel, modelo in (o for o in OPEN_METEO if o[0] in niveles):
        for i in range(0, len(puntos), 100):
            lote = puntos[i:i + 100]
            r = pide_json(f"{base}?latitude={','.join(str(la) for la, _ in lote)}"
                          f"&longitude={','.join(str(lo) for _, lo in lote)}&start_date={desde}&end_date={hasta}"
                          f"&hourly=wind_speed_{nivel},wind_direction_{nivel}&models={modelo}&wind_speed_unit=kmh&timezone=GMT")
            datos[nombre] += r if isinstance(r, list) else [r]
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(datos), encoding="utf-8")
    return datos


def hacia(velocidad, desde_grados):
    """El viento como (u, v), hacia donde sopla: u al este y v al norte, en las unidades de `velocidad`. Con números o
    con arrays de numpy."""
    r = np.radians(desde_grados)
    return -velocidad * np.sin(r), -velocidad * np.cos(r)


def campo(series: list[dict], nivel: str, t: datetime) -> dict:
    """El viento de cada punto a la hora `t`, interpolado entre las dos horas enteras que la rodean."""
    h0 = t.replace(minute=0, second=0, microsecond=0)
    h1 = h0 + timedelta(hours=1)
    peso = (t - h0).total_seconds() / 3600
    horas = series[0]["hourly"]["time"]
    i0, i1 = (horas.index(h.strftime("%Y-%m-%dT%H:%M")) for h in (h0, h1))
    u, v = [], []
    for punto in series:
        serie = punto["hourly"]
        (u0, v0), (u1, v1) = (hacia(serie[f"wind_speed_{nivel}"][i] or 0.0, serie[f"wind_direction_{nivel}"][i] or 0.0)
                              for i in (i0, i1))
        u.append(round(float(u0 * (1 - peso) + u1 * peso), 1))
        v.append(round(float(v0 * (1 - peso) + v1 * peso), 1))
    return {"u": u, "v": v}


def viento(slug: str, a: dict, ext: Path, red: bool) -> dict | None:
    """El viento a la hora de la imagen en la malla de alrededor de la huella, en km/h hacia donde sopla (u al este, v
    al norte), como la maqueta y R04:
    - a 10 m (`suelo`), ECMWF IFS 9 km de la API de archivo de Open-Meteo: el que empuja el fuego;
    - a 850 hPa (`alto`), unos 1.500 m, ECMWF IFS 0,25° de su API de «historical forecast»: el que lleva el humo."""
    t = instante(a)
    lats, lons = malla_del_viento(a["georeference"]["corners_lonlat"])
    cache = ext / "viento" / f"{slug}.json"
    series = baja_viento(lats, lons, t.date(), (t + timedelta(hours=1)).date(), cache, red)
    if series is None:
        print(f"{slug}: sin red y sin la caché del viento ({cache}): sin viento")
        return None
    return {"analysis_id": a["id"], "lats": lats, "lons": lons, "paso": MALLA_GRADOS, "fuente": FUENTE_VIENTO,
            "utc": t.strftime("%H:%M"), "suelo": campo(series["suelo"], "10m", t), "alto": campo(series["alto"], "850hPa", t)}


def productos_ems_del_dia_siguiente(a: dict, caja: tuple[float, float, float, float]) -> list[Path]:
    """Las delineaciones de Copernicus EMS de la web (frontend/public/ems/) del día siguiente a la imagen que cortan
    `caja`: el contraste de la propagación potencial."""
    indice = RAIZ / "frontend" / "public" / "ems" / "index.json"
    if not indice.exists():
        return []
    siguiente = (date.fromisoformat(a["acquisition_date"]["value"]) + timedelta(days=1)).isoformat()
    return [indice.parent / q["path"] for q in json.loads(indice.read_text(encoding="utf-8"))["products"]
            if q["date"] == siguiente and "_DEL_" in q["id"] and not (q["bbox"][0] > caja[2] or q["bbox"][2] < caja[0]
                                                                     or q["bbox"][1] > caja[3] or q["bbox"][3] < caja[1])]


def limita(imagen):
    """La imagen con su lado mayor en `LADO_MAXIMO` px como mucho, como las del mapa de la galería; por el vecino
    más próximo, que no mezcla las bandas."""
    if max(imagen.size) <= LADO_MAXIMO:
        return imagen
    k = LADO_MAXIMO / max(imagen.size)
    return imagen.resize((round(imagen.width * k), round(imagen.height * k)), Image.Resampling.NEAREST)


def propagacion(slug: str, a: dict, ext: Path, carpeta: Path, red: bool) -> dict | None:
    """La propagación potencial desde el par: la calcula `modelo()` en el entorno del backend, y aquí van a imágenes sus
    bandas de llegada, acumuladas hasta cada hora modelada, y a cada hora, su viento a 850 hPa. None sin zona de
    propagación que cubra el incendio, sin el viento o si el cálculo falla (queda en `FALLOS`)."""
    capa_quemado = capa_de(a, "burned_area")
    if not capa_quemado or not capa_quemado.get("fire_perimeter"):
        return None
    caja = shapely.bounds(shape(capa_quemado["fire_perimeter"]["lonlat"])).tolist()
    zonas = ext / "propagacion"
    descarga = (f"uv run scripts/descargar_propagacion.py --bbox {' '.join(f'{v:.4f}' for v in caja)} --zona {slug} "
                f"--fecha {a['acquisition_date']['value']}")
    if not any(zonas.glob("*/zona.json")):
        print(f"{slug}: sin zona de propagación: {descarga}")
        return None
    with tempfile.TemporaryDirectory() as tmp:
        crudo = Path(tmp) / "propagacion.json"
        orden = ["uv", "run", "-q", "--project", str(RAIZ / "backend"), "python", str(Path(__file__).resolve()),
                 "--modelo", str(RESULTADOS / slug / "analysis.json"), str(crudo), "--zonas", str(zonas),
                 "--ems", *map(str, productos_ems_del_dia_siguiente(a, caja))]
        r = subprocess.run(orden, capture_output=True, text=True)
        if r.returncode == SIN_ZONA:
            print(f"{slug}: sin zona de propagación que cubra el incendio: {descarga}")
            return None
        if r.returncode != 0:
            print(f"{slug}: la propagación ha fallado; queda la de antes:\n{r.stderr.strip()}")
            FALLOS.append(f"la propagación de {slug}")
            return None
        d = json.loads(crudo.read_text(encoding="utf-8"))
    print(f"{slug}: {r.stdout.strip()}")
    bandas = np.asarray(d.pop("bands"), np.uint8)
    esquinas = d.pop("corners_lonlat")
    carpeta.mkdir(parents=True, exist_ok=True)
    imagenes = {}
    for h in HORAS_MODELO:
        rgba = np.zeros((*bandas.shape, 4), np.uint8)
        for i, (desde, color) in enumerate(zip((0, *HORAS_MODELO), BANDAS_RGBA, strict=False), start=1):
            if desde < h:
                rgba[bandas == i] = color
        imagenes[str(h)] = f"propagacion-{h}h.png"
        limita(Image.fromarray(rgba, "RGBA")).save(carpeta / imagenes[str(h)], optimize=True)
    # El de 850 hPa de cada hora modelada, en la misma malla que el de 10 m de la zona: la malla de un paso va entera
    w = d.pop("wind")
    t = instante(a)
    cache = ext / "viento" / f"{slug}-propagacion.json"
    alto = baja_viento(w["lats"], w["lons"], t.date(), (t + timedelta(hours=HORAS_MODELO[-1] + 1)).date(), cache, red,
                       niveles=("alto",))
    if alto is None:
        print(f"{slug}: sin red y sin la caché del viento de la zona ({cache}): queda la propagación de antes")
        return None
    paso = round(w["lons"][1] - w["lons"][0], 4)
    viento_h = {h: {"lats": w["lats"], "lons": w["lons"], "paso": paso, "fuente": FUENTE_VIENTO_ZONA, "utc": x["utc"],
                    "suelo": x["suelo"], "alto": campo(alto["alto"], "850hPa", t + timedelta(hours=int(h)))}
                for h, x in w["hours"].items()}
    return {"analysis_id": a["id"], **d, "bands": {"corners_lonlat": esquinas, "images": imagenes}, "wind": viento_h}


def llegada_al_nucleo(llegada: np.ndarray, columna: float, fila: float) -> int | None:
    """Los minutos desde la imagen hasta que el fuego llega a un núcleo con su punto en (`columna`, `fila`) de la malla
    de la zona: el mínimo en `RADIO_CELDAS` celdas alrededor, porque su punto suele caer en una celda urbana, sin
    combustible, a la que el fuego no llega. 0 si ya ardía; None si no llega o si cae fuera de la zona."""
    c, f = math.floor(columna), math.floor(fila)
    filas, cols = llegada.shape
    if not (-RADIO_CELDAS <= f < filas + RADIO_CELDAS and -RADIO_CELDAS <= c < cols + RADIO_CELDAS):
        return None
    minimo = float(llegada[max(0, f - RADIO_CELDAS):f + RADIO_CELDAS + 1, max(0, c - RADIO_CELDAS):c + RADIO_CELDAS + 1].min())
    return round(minimo) if math.isfinite(minimo) else None


def modelo(ruta: Path, salida: Path, zonas: Path, ems: list[Path]) -> None:
    """La propagación potencial desde el par, con `wildfire.spread`, como propagacion.py de la maqueta del
    cliente final: las isocronas de 3, 6, 12 y 24 h, las bandas de llegada en la malla de 100 m de la zona, el área
    nueva con la k de R04 y su sensibilidad, la llegada a cada núcleo cercano, el viento a 10 m de la zona (el mismo
    que usa el modelo) a cada hora modelada y el contraste con Copernicus EMS del día siguiente. Necesita el entorno del
    backend: `uv run --project backend python scripts/precalcular_capas_web.py --modelo …`, que lanza `propagacion()`.
    Sale con `SIN_ZONA` si ninguna zona de `zonas` cubre el perímetro del incendio y su día."""
    from types import SimpleNamespace

    import rasterio
    from pyproj import Transformer
    from rasterio.features import rasterize

    from wildfire.core.measures.ground import Box, ground_of
    from wildfire.core.models import Analysis
    from wildfire.extras.base import layer_levels
    from wildfire.spread import find_zone, potential_spread

    a = Analysis.model_validate_json(ruta.read_text(encoding="utf-8"))
    alto, ancho = a.grid.height, a.grid.width
    fuego = layer_levels(a, "active_fire", (alto, ancho)) > 0
    quemado = layer_levels(a, "burned_area", (alto, ancho)) > 0
    ground = ground_of(SimpleNamespace(georeference=a.georeference, width=ancho, height=alto))
    inicio = datetime.combine(a.acquisition_date.value, a.acquisition_date.time.utc, tzinfo=UTC)
    # La zona, con la caja del perímetro del incendio: la de la imagen de Ávila-Madrid llega hasta Barajas
    perimetro = next(l for l in a.layers if l.kind == "burned_area").fire_perimeter
    zona = find_zone(zonas, Box(*shape(perimetro.lonlat.model_dump()).bounds), inicio)
    if zona is None:
        raise SystemExit(SIN_ZONA)
    t = time.perf_counter()
    ps = potential_spread(zona, ground, fuego, inicio, burned=quemado)
    segundos = time.perf_counter() - t
    llegada = ps.central.arrival_min
    filas, cols = llegada.shape

    bandas = np.zeros(llegada.shape, np.uint8)
    for i, (h0, h1) in enumerate(zip((0, *HORAS_MODELO), HORAS_MODELO, strict=False), start=1):
        bandas[(llegada > h0 * 60) & (llegada <= h1 * 60)] = i
    esquinas = [[round(float(v), 6) for v in zona.ground.lonlat(np.array([[x, y]], float))[0]]
                for x, y in ((0, 0), (cols, 0), (cols, filas), (0, filas))]

    # La llegada a cada núcleo cercano, desde su punto en la malla de la zona
    a_zona = Transformer.from_crs("OGC:CRS84", zona.crs, always_xy=True)
    inv = ~rasterio.Affine(*zona.transform)
    nucleos = [{"name": n.name, "lonlat": [round(v, 5) for v in n.lonlat],
                "arrival_min": llegada_al_nucleo(llegada, *(inv * a_zona.transform(*n.lonlat)))}
               for n in (a.nearby.settlements if a.nearby else [])]

    # El viento a 10 m de la zona a cada hora modelada, interpolado por componentes entre las dos horas que la rodean:
    # el mismo que usa el modelo (`_wind`, en wildfire/spread/simulation.py)
    w = zona.weather
    u_zona, v_zona = hacia(w.wind_speed, w.wind_from)
    horas = {}
    for h in HORAS_MODELO:
        cuando = inicio + timedelta(hours=h)
        x = (cuando - w.start).total_seconds() / 3600
        i = min(math.floor(x), u_zona.shape[1] - 2)
        peso = x - i
        horas[str(h)] = {"utc": cuando.strftime("%H:%M"), "suelo": {
            "u": np.round(u_zona[:, i] * (1 - peso) + u_zona[:, i + 1] * peso, 1).tolist(),
            "v": np.round(v_zona[:, i] * (1 - peso) + v_zona[:, i + 1] * peso, 1).tolist()}}

    # El contraste con EMS del día siguiente: el área nueva que delineó, dentro de la caja de sus delineaciones
    contraste = None
    geoms = [shape(f["geometry"]) for p in ems for f in json.loads(p.read_text(encoding="utf-8"))["features"]
             if f["properties"]["kind"] == "burned_area"]
    if geoms:
        def en_zona(geom):
            return shapely.transform(geom, lambda xy: np.column_stack(a_zona.transform(xy[:, 0], xy[:, 1])))

        def raster(geom):
            return rasterize([en_zona(geom)], llegada.shape, transform=rasterio.Affine(*zona.transform)).astype(bool)

        obs = raster(shapely.unary_union(geoms))
        caja = raster(shapely.unary_union(geoms).envelope)
        ya = ps.central.burned | (llegada == 0)
        nuevo, modelado = obs & ~ya & caja, (llegada > 0) & (llegada <= HORAS_MODELO[-1] * 60) & caja
        acierto, ha = int((nuevo & modelado).sum()), zona.res_m**2 / 1e4
        contraste = {"products": [p.stem for p in ems], "ems_new_ha": round(nuevo.sum() * ha),
                     "model_ha": round(modelado.sum() * ha), "recall": round(acierto / max(1, nuevo.sum()), 3),
                     "precision": round(acierto / max(1, modelado.sum()), 3),
                     "jaccard": round(acierto / max(1, (nuevo | modelado).sum()), 3)}

    salida.write_text(json.dumps({
        "zone": zona.name, "fuel_source": zona.fuel_source, "attribution": zona.attribution,
        "start_utc": inicio.isoformat(), "seconds": round(segundos, 1), "hours": list(HORAS_MODELO),
        "k": {"low": ps.low.k, "central": ps.central.k, "high": ps.high.k}, "reaches_edge": ps.central.reaches_edge,
        "new_area_ha": {str(h): {"low": round(ps.low.new_area_ha(h)), "central": round(ps.central.new_area_ha(h)),
                                 "high": round(ps.high.new_area_ha(h))} for h in HORAS_MODELO},
        "isochrones": {"type": "FeatureCollection", "features": [
            {"type": "Feature", "properties": {"hours": iso.hour}, "geometry": {
                "type": "MultiLineString", "coordinates": [[[round(float(x), 5), round(float(y), 5)] for x, y in r] for r in iso.rings]}}
            for iso in ps.central.isochrones(HORAS_MODELO)]},
        "bands": bandas.tolist(), "corners_lonlat": esquinas, "settlements": nucleos, "ems_contrast": contraste,
        "wind": {"lats": w.lats.tolist(), "lons": w.lons.tolist(), "hours": horas},
    }), encoding="utf-8")
    alcanzados = sum(1 for n in nucleos if n["arrival_min"] and n["arrival_min"] <= HORAS_MODELO[-1] * 60)
    print(f"propagación potencial: {segundos:.1f} s, zona {zona.name} ({zona.fuel_source}), +24 h "
          f"{ps.central.new_area_ha(24):,.0f} ha; {alcanzados} de {len(nucleos)} núcleos alcanzados en 24 h"
          + (f"; frente a EMS del día siguiente, Jaccard {contraste['jaccard']:.2f}" if contraste else ""))


def copia_principal(ruta: Path) -> Path:
    """La ruta del repo o, si no está, la de la copia principal: en un worktree, lo generado fuera de git está allí."""
    if ruta.exists():
        return ruta
    comun = subprocess.run(["git", "-C", str(RAIZ), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                           capture_output=True, text=True)
    return Path(comun.stdout.strip()).parent / ruta.relative_to(RAIZ) if comun.returncode == 0 else ruta


def escribe(ruta: Path, datos: dict) -> int:
    """Escribe el JSON compacto y da su peso en bytes."""
    ruta.parent.mkdir(parents=True, exist_ok=True)
    texto = json.dumps(datos, ensure_ascii=False, separators=(",", ":"))
    ruta.write_text(texto, encoding="utf-8")
    return len(texto.encode())


def precalcula(slug: str, ext: Path, red: bool) -> None:
    a = json.loads((RESULTADOS / slug / "analysis.json").read_text(encoding="utf-8"))
    if not a.get("georeference"):
        print(f"{slug}: sin situar en el mapa, sin capas")
        return
    esquinas = a["georeference"]["corners_lonlat"]
    m = Metros(sum(c[1] for c in esquinas) / 4)
    salida = CAPAS / slug
    c = carreteras(slug, a, m, ext)
    if c is not None:
        peso = escribe(salida / "carreteras.json", c)
        print(f"{slug}: {len(c['roads'])} carreteras afectadas ({peso / 1e3:.0f} kB)")
    v = viento(slug, a, ext, red)
    if v is not None:
        peso = escribe(salida / "viento.json", v)
        print(f"{slug}: viento en {len(v['lats'])}×{len(v['lons'])} puntos ({peso / 1e3:.0f} kB)")
    pr = propagacion(slug, a, ext, salida, red)
    if pr is not None:
        peso = escribe(salida / "propagacion.json", pr)
        peso += sum((salida / nombre).stat().st_size for nombre in pr["bands"]["images"].values())
        print(f"{slug}: propagación potencial hasta +{HORAS_MODELO[-1]} h ({peso / 1e3:.0f} kB con sus imágenes)")


def pares_oficiales() -> list[str]:
    indice = json.loads((RESULTADOS / "index.json").read_text(encoding="utf-8"))
    return [r["slug"] for r in indice["results"] if r.get("official")]


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--par", nargs="+", metavar="SLUG", help="solo estos pares de la galería")
    p.add_argument("--sin-red", action="store_true", help="sin red: el viento, solo de su caché")
    # El paso de la propagación que necesita el entorno del backend: lo lanza propagacion()
    p.add_argument("--modelo", nargs=2, type=Path, metavar=("ANALISIS", "SALIDA"), help=argparse.SUPPRESS)
    p.add_argument("--zonas", type=Path, help=argparse.SUPPRESS)
    p.add_argument("--ems", nargs="*", type=Path, default=[], help=argparse.SUPPRESS)
    args = p.parse_args(argv)
    if args.modelo:
        modelo(*args.modelo, args.zonas, args.ems)
        return
    ext = copia_principal(RAIZ / "data" / "external")
    for slug in args.par or pares_oficiales():
        precalcula(slug, ext, red=not args.sin_red)
    if FALLOS:
        raise SystemExit(f"Ha fallado {', '.join(FALLOS)}: el resto está escrito.")


if __name__ == "__main__":
    main()
