"""Genera las imágenes de la batería (`bateria.json`) como las exporta Copernicus Browser, con su verdad.

Por consulta, en `data/external/r35/bateria/<id>/`:
- `<fecha>-00_00_<fecha>-23_59_Sentinel-2_L2A_True_color.jpg` y `…_SWIR.jpg`: el encuadre en EPSG:3857, el True
  Color «L2A optimized» y la SWIR «HighlightCompress» por defecto de Copernicus Browser (las fórmulas de
  `scripts/generar_casos.py`), en JPEG de calidad 90 con croma 4:2:0, como los pares oficiales;
- `verdad.json`: la afín del encuadre, su centro en lon/lat, la escala en el terreno en el centro (en la UTM
  local), la parte con nubes según el SCL (clases 8, 9 y 10) y sin dato, la fecha y el satélite.

Uso: cd backend && uv run --with odc-stac --with pystac-client python \
         ../research/prototipos/r35-zonas-nuevas/generar_bateria.py [id…] [--a-la-vez 2]
"""

import importlib.util
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from affine import Affine
from PIL import Image
from pyproj import Transformer

from comun import BATERIA, PROTOTIPO, RAIZ, buscar

_spec = importlib.util.spec_from_file_location("generar_casos", RAIZ / "scripts" / "generar_casos.py")
casos = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(casos)

BANDAS = {"red": "B04", "green": "B03", "blue": "B02", "nir08": "B8A", "swir22": "B12", "scl": "SCL"}
NUBES_SCL = (8, 9, 10)  # nube media, nube alta y cirro


def escala_en_el_terreno(lon: float, lat: float, a_mercator: Transformer, pixel: float) -> float:
    """Metros por píxel en el terreno en (lon, lat): un píxel de Mercator medido en la UTM local."""
    from wildfire.registration.method import utm_crs

    utm = Transformer.from_crs("EPSG:3857", utm_crs(lon, lat), always_xy=True)
    x, y = a_mercator.transform(lon, lat)
    (x0, x1), (y0, y1) = utm.transform([x, x + pixel], [y, y]), utm.transform([x, x], [y, y + pixel])
    return float((np.hypot(x0[1] - x0[0], x1[1] - x1[0]) + np.hypot(y0[1] - y0[0], y1[1] - y1[0])) / 2)


def generar(consulta: dict, lado: tuple[int, int]) -> str:
    import odc.stac
    from odc.geo.geobox import GeoBox

    carpeta = BATERIA / consulta["id"]
    if (carpeta / "verdad.json").exists():
        return f"{consulta['id']}: ya estaba"
    inicio = time.perf_counter()
    pasada = consulta["pasada"]
    items = [it for it in buscar(consulta["caja"], pasada["fecha"], pasada["fecha"])
             if it.properties["platform"] == pasada["satelite"]]  # fmt: skip
    ancho, alto = lado
    p = consulta["pixel_mercator"]
    cx, cy = consulta["centro_mercator"]
    afin = Affine(p, 0, cx - ancho * p / 2, 0, -p, cy + alto * p / 2)
    caja = GeoBox((alto, ancho), afin, "EPSG:3857")
    ds = odc.stac.load(items, bands=list(BANDAS), geobox=caja, groupby="solar_day",
                       resampling={"*": "bilinear", "scl": "nearest"}).isel(time=0)  # fmt: skip
    refl = {}
    for asset, banda in BANDAS.items():
        if banda == "SCL":
            continue
        info = items[0].assets[asset].extra_fields.get("raster:bands", [{}])[0]
        dn = ds[asset].values
        r = dn.astype("float32") * info.get("scale", 1e-4) + info.get("offset", -0.1)
        r[dn == 0] = np.nan
        refl[banda] = r
    scl = ds["scl"].values
    tc = casos.a_8bit(casos.cb_optimizado(refl, casos.TRUE_COLOR))
    swir = casos.a_8bit(casos.highlight_compress(refl, casos.SWIR))
    carpeta.mkdir(parents=True, exist_ok=True)
    fecha = pasada["fecha"]
    prefijo = f"{fecha}-00_00_{fecha}-23_59_Sentinel-2_L2A"
    for nombre, rgb in (("True_color", tc), ("SWIR", swir)):
        Image.fromarray(rgb).save(carpeta / f"{prefijo}_{nombre}.jpg", "JPEG", quality=90, subsampling=2)
    a_mercator = Transformer.from_crs("EPSG:4326", "EPSG:3857", always_xy=True)
    lon, lat = a_mercator.transform(cx, cy, direction="INVERSE")
    verdad = {
        "id": consulta["id"], "tipo": consulta["tipo"], "crs": "EPSG:3857", "transform": list(afin)[:6],
        "lado_px": [ancho, alto], "centro_lonlat": [lon, lat],
        "escala_m": escala_en_el_terreno(lon, lat, a_mercator, p),
        "nubes_scl": round(float(np.isin(scl, NUBES_SCL).mean()), 4),
        "sin_dato": round(float(np.isnan(refl["B12"]).mean()), 4),
        "fecha": fecha, "satelite": pasada["satelite"], "productos": [it.id for it in items],
        "segundos_descarga": round(time.perf_counter() - inicio, 1),
    }  # fmt: skip
    (carpeta / "verdad.json").write_text(json.dumps(verdad, indent=1), encoding="utf-8")
    return (f"{consulta['id']}: {verdad['segundos_descarga']} s, escala {verdad['escala_m']:.2f} m, "
            f"nubes {verdad['nubes_scl']:.1%}, sin dato {verdad['sin_dato']:.1%}")  # fmt: skip


def main() -> None:
    args = sys.argv[1:]
    a_la_vez = 2
    if "--a-la-vez" in args:
        i = args.index("--a-la-vez")
        a_la_vez = int(args[i + 1])
        del args[i : i + 2]
    manifiesto = json.loads((PROTOTIPO / "bateria.json").read_text(encoding="utf-8"))
    consultas = [c for c in manifiesto["consultas"] if not args or c["id"] in args]
    lado = tuple(manifiesto["lado_px"])

    def una(c: dict) -> str:
        try:
            return generar(c, lado)
        except Exception as e:  # una que falla no para las demás
            return f"{c['id']}: ERROR {e!r}"

    with ThreadPoolExecutor(a_la_vez) as pool:
        for linea in pool.map(una, consultas):
            print(linea, flush=True)


if __name__ == "__main__":
    main()
