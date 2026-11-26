"""Lo que comparten los scripts de R35: rutas, la búsqueda en Earth Search y la cobertura de una pasada."""

import json
import math
import time
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

import shapely
from shapely.geometry import box, shape

RAIZ = Path(__file__).resolve().parents[3]
DATOS = RAIZ / "data" / "external" / "r35"
ESCENAS = DATOS / "sentinel2"  # las escenas de referencia del camino A, como las deja descargar_escenas.py
BIBLIOTECA = DATOS / "reference_library"  # su preparación (.npz)
BATERIA = DATOS / "bateria"  # las imágenes de la batería, como las exporta Copernicus Browser
PROTOTIPO = Path(__file__).resolve().parent
STAC = "https://earth-search.aws.element84.com/v1"
COLECCION = "sentinel-2-c1-l2a"
KM_POR_GRADO = 111.32


def zonas() -> list[dict]:
    return json.loads((DATOS / "candidatas.json").read_text(encoding="utf-8"))


def dia(fecha: str) -> date:
    return date.fromisoformat(fecha[:10])


def mas_dias(fecha: str, dias: int) -> str:
    return (dia(fecha) + timedelta(days=dias)).isoformat()


def buscar(caja: list[float], desde: str, hasta: str, intentos: int = 4) -> list:
    """Los items de la colección que tocan la caja entre dos fechas (incluidas), con reintentos."""
    from pystac_client import Client

    for intento in range(intentos):
        try:
            catalogo = Client.open(STAC)
            return list(catalogo.search(collections=[COLECCION], bbox=caja, datetime=f"{desde}/{hasta}").items())
        except Exception:  # la red del aula se corta: se reintenta
            if intento == intentos - 1:
                raise
            time.sleep(5 * (intento + 1))
    return []


def pasadas(items: list, caja: list[float]) -> list[dict]:
    """Una entrada por día y satélite: la parte de la caja que cubre con datos y su nubosidad media."""
    region = box(*caja)
    grupos: dict[tuple[str, str], list] = defaultdict(list)
    for it in items:
        grupos[(it.datetime.date().isoformat(), it.properties["platform"])].append(it)
    salida = []
    for (fecha, satelite), grupo in grupos.items():
        huellas = [shape(it.geometry).intersection(region) for it in grupo]
        union = shapely.union_all(huellas)
        cobertura = union.area / region.area
        peso = sum(h.area for h in huellas) or 1.0
        nubes = sum(h.area * (it.properties.get("eo:cloud_cover") or 0) for h, it in zip(huellas, grupo)) / peso
        salida.append({"fecha": fecha, "satelite": satelite, "cobertura": round(cobertura, 4),
                       "nubes": round(nubes, 1), "teselas": sorted({it.properties.get("grid:code") for it in grupo}),
                       "hora": min(it.datetime for it in grupo).isoformat()[:19]})  # fmt: skip
    return sorted(salida, key=lambda p: (p["fecha"], p["satelite"]))


def caja_km(lon: float, lat: float, ancho_km: float, alto_km: float) -> list[float]:
    kx = KM_POR_GRADO * math.cos(math.radians(lat))
    return [lon - ancho_km / 2 / kx, lat - alto_km / 2 / KM_POR_GRADO,
            lon + ancho_km / 2 / kx, lat + alto_km / 2 / KM_POR_GRADO]  # fmt: skip


def carpeta_satelite(satelite: str) -> str:
    """El sufijo que usa descargar_escenas.py: sentinel-2b → S2B."""
    return satelite.replace("sentinel-", "S").upper()
