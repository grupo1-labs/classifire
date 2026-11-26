"""Las zonas candidatas del camino A: los incendios de 2026 de España y Portugal de EFFIS (≥ 500 ha) y de
Copernicus EMS, agrupados por cercanía, con la caja de su escena de referencia.

Uso (desde la raíz del repo; red solo la primera vez, luego lee la caché):
    cd backend && uv run python ../research/prototipos/r35-zonas-nuevas/candidatas.py

Escribe en `data/external/r35/`:
    effis-2026-es-pt-500ha.json   las áreas quemadas de EFFIS (WFS `ms:modis.ba.poly.season`), tal cual
    ems-activaciones.json         la lista pública de activaciones de EMS, tal cual
    candidatas.json               una zona por grupo de incendios: sus incendios (fecha, área, centro), la
                                  caja de su escena (O, S, E, N) y su huso UTM

Una zona agrupa los incendios cuyos centros caen a ≤ 25 km de otro del grupo: una sola escena de antes
del primero sirve para todos. La caja cubre cada incendio con 15 km de margen y, como mínimo, 90 × 60 km
alrededor de su centro: lo que enseñaría un encuadre de 24 m/px (61 × 38 km) movido hacia un lado.
"""

import json
import math
import urllib.parse
import urllib.request
from pathlib import Path

import shapely
from shapely.geometry import box, shape

RAIZ = Path(__file__).resolve().parents[3]
DATOS = RAIZ / "data" / "external" / "r35"
EFFIS_WFS = "https://maps.effis.emergency.copernicus.eu/effis"
EMS_LISTA = "https://rapidmapping.emergency.copernicus.eu/backend/dashboard-api/public-activations-info/?limit=400"
AREA_MINIMA_HA = 500
RADIO_GRUPO_KM = 25
MARGEN_KM = 15
MEDIA_CAJA_KM = (45, 30)  # semiancho y semialto mínimos de la caja
KM_POR_GRADO = 111.32


def _bajar(url: str, destino: Path) -> dict:
    if not destino.exists():
        with urllib.request.urlopen(url, timeout=120) as r:
            destino.write_bytes(r.read())
    return json.loads(destino.read_text(encoding="utf-8"))


def effis() -> list[dict]:
    filtro = (
        '<Filter xmlns="http://www.opengis.net/ogc"><And>'
        "<PropertyIsGreaterThanOrEqualTo><PropertyName>AREA_HA</PropertyName>"
        f"<Literal>{AREA_MINIMA_HA}</Literal></PropertyIsGreaterThanOrEqualTo><Or>"
        "<PropertyIsEqualTo><PropertyName>COUNTRY</PropertyName><Literal>ES</Literal></PropertyIsEqualTo>"
        "<PropertyIsEqualTo><PropertyName>COUNTRY</PropertyName><Literal>PT</Literal></PropertyIsEqualTo>"
        "</Or></And></Filter>"
    )
    q = {"service": "WFS", "version": "1.1.0", "request": "GetFeature", "typeName": "ms:modis.ba.poly.season",
         "outputFormat": "geojson", "srsName": "EPSG:4326", "FILTER": filtro}  # fmt: skip
    datos = _bajar(f"{EFFIS_WFS}?{urllib.parse.urlencode(q)}", DATOS / "effis-2026-es-pt-500ha.json")
    incendios = []
    for f in datos["features"]:
        p, g = f["properties"], shape(f["geometry"])
        if not p["FIREDATE"].startswith("2026"):
            continue
        incendios.append({
            "id": f"effis-{p['id']}", "lugar": f"{p['COMMUNE']} ({p['PROVINCE']}, {p['COUNTRY']})",
            "fecha": p["FIREDATE"][:10], "area_ha": float(p["AREA_HA"]),
            "centro": [round(g.centroid.x, 4), round(g.centroid.y, 4)],
            "caja": [round(v, 4) for v in g.bounds], "ems": None,
        })  # fmt: skip
    return incendios


def ems() -> list[dict]:
    datos = _bajar(EMS_LISTA, DATOS / "ems-activaciones.json")
    activaciones = []
    for a in datos["results"]:
        if a["category"] != "Wildfire" or not {"Spain", "Portugal"} & set(a["countries"]):
            continue
        if not a["eventTime"].startswith("2026"):
            continue
        lon, lat = (float(v) for v in a["centroid"].removeprefix("POINT (").removesuffix(")").split())
        activaciones.append({"codigo": a["code"], "nombre": a["name"], "fecha": a["eventTime"][:10],
                             "centro": [round(lon, 4), round(lat, 4)]})  # fmt: skip
    return activaciones


def distancia_km(a: list[float], b: list[float]) -> float:
    lat = math.radians((a[1] + b[1]) / 2)
    return math.hypot((a[0] - b[0]) * math.cos(lat), a[1] - b[1]) * KM_POR_GRADO


def caja_de_escena(incendios: list[dict]) -> list[float]:
    """La unión de las cajas de cada incendio: la suya con margen y, como mínimo, la de 90 × 60 km."""
    cajas = []
    for f in incendios:
        lon, lat = f["centro"]
        kx = KM_POR_GRADO * math.cos(math.radians(lat))
        o, s, e, n = f["caja"]
        mx, my = MARGEN_KM / kx, MARGEN_KM / KM_POR_GRADO
        cajas.append(box(
            min(o - mx, lon - MEDIA_CAJA_KM[0] / kx), min(s - my, lat - MEDIA_CAJA_KM[1] / KM_POR_GRADO),
            max(e + mx, lon + MEDIA_CAJA_KM[0] / kx), max(n + my, lat + MEDIA_CAJA_KM[1] / KM_POR_GRADO),
        ))  # fmt: skip
    o, s, e, n = shapely.union_all(cajas).bounds
    return [round(o, 3), round(s, 3), round(e, 3), round(n, 3)]


def agrupar(incendios: list[dict]) -> list[list[dict]]:
    """Grupos por cercanía (enlace simple a ≤ RADIO_GRUPO_KM), en el orden de su primer incendio."""
    grupos: list[list[dict]] = []
    for f in sorted(incendios, key=lambda f: f["fecha"]):
        cerca = [g for g in grupos if any(distancia_km(f["centro"], h["centro"]) <= RADIO_GRUPO_KM for h in g)]
        nuevo = [f] + [h for g in cerca for h in g]
        grupos = [g for g in grupos if g not in cerca] + [sorted(nuevo, key=lambda h: h["fecha"])]
    return sorted(grupos, key=lambda g: g[0]["fecha"])


def huso_utm(lon: float, lat: float) -> str:
    return f"EPSG:{(32600 if lat >= 0 else 32700) + int((lon + 180) // 6) % 60 + 1}"


def main() -> None:
    DATOS.mkdir(parents=True, exist_ok=True)
    incendios = effis()
    activaciones = ems()
    for a in activaciones:  # cada activación, a su incendio de EFFIS más cercano (≤ 25 km y ±10 días)
        cerca = [f for f in incendios if distancia_km(f["centro"], a["centro"]) <= RADIO_GRUPO_KM
                 and abs((_dia(f["fecha"]) - _dia(a["fecha"]))) <= 10]  # fmt: skip
        if cerca:
            min(cerca, key=lambda f: distancia_km(f["centro"], a["centro"]))["ems"] = a["codigo"]
        else:  # sin área quemada de ≥ 500 ha en EFFIS: entra con su centro
            lon, lat = a["centro"]
            incendios.append({"id": a["codigo"].lower(), "lugar": a["nombre"], "fecha": a["fecha"],
                              "area_ha": None, "centro": a["centro"], "caja": [lon, lat, lon, lat],
                              "ems": a["codigo"]})  # fmt: skip
    zonas = []
    for i, grupo in enumerate(agrupar(incendios), 1):
        caja = caja_de_escena(grupo)
        centro = [(caja[0] + caja[2]) / 2, (caja[1] + caja[3]) / 2]
        zonas.append({
            "zona": f"z{i:02d}", "incendios": grupo, "caja": caja, "crs_local": huso_utm(*centro),
            "primera_fecha": grupo[0]["fecha"],
        })  # fmt: skip
    (DATOS / "candidatas.json").write_text(json.dumps(zonas, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(incendios)} incendios ({sum(1 for f in incendios if f['ems'])} con EMS) en {len(zonas)} zonas")
    for z in zonas:
        o, s, e, n = z["caja"]
        kx = KM_POR_GRADO * math.cos(math.radians((s + n) / 2))
        nombres = "; ".join(f"{f['lugar']} {f['fecha'][5:]}{' ' + f['ems'] if f['ems'] else ''}" for f in z["incendios"])
        print(f"{z['zona']} {z['crs_local']} {(e - o) * kx:5.0f}×{(n - s) * KM_POR_GRADO:3.0f} km  {nombres}")


def _dia(fecha: str) -> int:
    from datetime import date

    return date.fromisoformat(fecha).toordinal()


if __name__ == "__main__":
    main()
