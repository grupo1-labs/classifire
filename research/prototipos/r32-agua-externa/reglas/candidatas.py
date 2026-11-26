"""R32, reglas: las fuentes externas del agua y del vaso como candidatas del arnés (../arnes/USO.md).

Cinco zonas, todas situadas solo con caso.T y caso.crs (georreferenciada = True):
  gsw    JRC Global Surface Water max_extent (1984-2021): el vaso, global
  osm    OSM (Geofabrik), agua sin humedales: los embalses dibujados llenos, global
  mdt    el vaso del MDT: Copernicus GLO-30 por debajo de la cota NMN o NPA (MITECO o APA): España y Portugal
  s2     el agua de ≥ 2 de hasta 24 escenas L2A de los 150 días anteriores: la lámina máxima de la temporada
  vaso   gsw ∪ osm ∪ mdt: el vaso completo
Dos formas de aplicar cada zona:
  <zona>_franja   los tres pasos de orilla_estricta con la zona como agua (arnes.ganchos_desde_zona)
  <zona>_quitar   quita lo marcado dentro de la zona (margen 0 m) a más de 500 m del fuego activo
                  (arnes.ganchos_quitar_en_zona, con ganchos_quitar_rapido: la misma máscara, sin las distancias en
                  toda la rejilla); «atenuar» se mide igual y se apunta aparte
Los datos, sin conexión, en data/external/r32-agua/fuentes/<sitio>/ (los bajan ../fuentes-globales y
../fuentes-calculadas).

Uso: uv run python ../research/prototipos/r32-agua-externa/arnes/arnes.py medir <bateria> \
         ../research/prototipos/r32-agua-externa/reglas/candidatas.py salida.jsonl [--solo gsw_quitar]
"""
import sys
from pathlib import Path

import numpy as np

AQUI = Path(__file__).resolve().parent
sys.path[:0] = [str(AQUI.parent / "arnes"), str(AQUI.parent / "fuentes-globales"), str(AQUI.parent / "fuentes-calculadas")]
import arnes  # noqa: E402
import fuentes_calculadas as fc  # noqa: E402
import fuentes_globales as fg  # noqa: E402

MARGEN_M = 0.0  # cada 20 m de margen duplica la referencia que cae dentro (diagnóstico de fuentes-calculadas)
LEJOS_FUEGO_M = 500.0
_MEMO = {}  # (zona, T, forma) → máscara: las candidatas y los desplazamientos de un caso comparten la lectura


def _calculada(nombre, caso):
    propia = fc.FUENTES / caso.sitio / f"{nombre}.tif"
    return fc.mascara(f"{caso.sitio}/{nombre}" if propia.exists() else nombre, caso.crs, caso.T, caso.forma)


LEER = {
    "gsw": lambda c: fg.mascara("gsw_max_extent", c.crs, c.T, c.forma),
    "osm": lambda c: fg.mascara("osm", c.crs, c.T, c.forma),
    "mdt": lambda c: _calculada("mdt_vaso", c),
    "s2": lambda c: _calculada("s2_agua_max", c),
}


def zona(nombre, caso):
    """La máscara bool (caso.forma) de la zona `nombre` en la rejilla del caso."""
    clave = (nombre, tuple(caso.T)[:6], tuple(caso.forma))
    if clave not in _MEMO:
        if len(_MEMO) > 64:
            _MEMO.clear()
        if nombre == "vaso":
            _MEMO[clave] = zona("gsw", caso) | zona("osm", caso) | zona("mdt", caso)
        else:
            _MEMO[clave] = np.asarray(LEER[nombre](caso), bool)
    return _MEMO[clave]


def ganchos_quitar_rapido(zona, caso, margen_m=MARGEN_M, lejos_fuego_m=LEJOS_FUEGO_M):
    """Lo mismo que arnes.ganchos_quitar_en_zona (la misma máscara: test_reglas.py), sin las dos distancias en toda la
    rejilla: con margen 0 la zona es la zona, y la guarda del fuego se calcula mancha a mancha (fg.ensanchar)."""
    from rasterio.transform import Affine
    zona = np.asarray(zona, bool)
    assert zona.shape == tuple(caso.forma), f"la zona mide {zona.shape} y el caso {caso.forma}"
    memo = {}

    def fuera(b):
        if "m" not in memo:
            esc = b["scale_m"]
            cerca = zona if margen_m <= 0 else fg.ensanchar(zona, margen_m, Affine.scale(esc, -esc))
            if cerca.any() and b["fire"].any():
                cerca = cerca & ~fg.ensanchar(b["fire"], lejos_fuego_m, Affine.scale(esc, -esc))
            memo["m"] = cerca
        return memo["m"]

    return dict(quitar_pixel=lambda b, q: fuera(b), no_cerrar=lambda b: fuera(b))


def _fabrica(nombre, forma):
    def f(caso):
        z = zona(nombre, caso)
        if forma == "franja":
            return {"zona": z}
        return ganchos_quitar_rapido(z, caso)  # = arnes.ganchos_quitar_en_zona(z, caso, MARGEN_M, LEJOS_FUEGO_M)
    f.georreferenciada = True
    f.__name__ = f"{nombre}_{forma}"
    f.zona_nombre, f.forma = nombre, forma  # para la cota de la pérdida desplazada de medir.py
    return f


def candidatas():
    return {f"{n}_{forma}": _fabrica(n, forma) for forma in ("quitar", "franja") for n in ("gsw", "osm", "mdt", "s2", "vaso")}
