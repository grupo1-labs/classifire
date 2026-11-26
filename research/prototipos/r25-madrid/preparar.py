"""Prepara los datos de R25 en data/external/r25-madrid/<incendio>/: las escenas de incendios.json (con
scripts/descargar_escenas.py y la caja del incendio), la mejor pasada de cada fecha, sus casos (con
scripts/generar_casos.py) y WorldCover 2021 en la malla de las escenas. Lo que ya existe no se repite.

Uso (desde backend/, que trae rasterio y pyproj):
    uv run python ../research/prototipos/r25-madrid/preparar.py [id ...]
Antes, una vez, las áreas quemadas de EFFIS de las cinco provincias (la API REST de EFFIS; su WFS da 503):
    for p in Madrid Ávila Toledo Guadalajara Segovia; do curl -sS -G \
      https://api.effis.emergency.copernicus.eu/rest/2/burntareas/current/ --data-urlencode country=ES \
      --data-urlencode "province=$p" --data-urlencode limit=2000 -o data/external/r25-madrid/effis/effis-$p.json; done
y los productos de EMSR898: uv run scripts/descargar_ems.py EMSR898 data/external/r25-madrid/ems-emsr898
"""

import json
import math
import subprocess
import sys

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.vrt import WarpedVRT
from rasterio.warp import transform_bounds

from comun import DATOS, REPO, WORLDCOVER, caja, incendios


def pasadas(carpeta, fecha):
    return sorted(p for p in carpeta.glob(f"{fecha}_*") if (p / "bandas.tif").exists())


def calidad(escena):
    """(fracción con dato, fracción de nube SCL 8–10) de la escena."""
    with rasterio.open(escena / "bandas.tif") as s:
        scl = s.read(s.count)
    con_dato = scl > 0
    return float(con_dato.mean()), float(np.isin(scl, (8, 9, 10)).sum() / max(con_dato.sum(), 1))


def worldcover(escena, salida):
    with rasterio.open(escena / "bandas.tif") as s:
        perfil = dict(driver="GTiff", crs=s.crs, transform=s.transform, width=s.width, height=s.height, count=1,
                      compress="deflate")
        o, so, e, n = transform_bounds(s.crs, "EPSG:4326", *s.bounds)
    out = np.zeros((perfil["height"], perfil["width"]), np.uint8)
    for la in range(math.floor(so / 3) * 3, math.ceil(n / 3) * 3, 3):
        for lo in range(math.floor(o / 3) * 3, math.ceil(e / 3) * 3, 3):
            url = WORLDCOVER.format(ns="N", lat=la, ew="W" if lo < 0 else "E", lon=abs(lo))
            with rasterio.open("/vsicurl/" + url) as src, WarpedVRT(
                    src, crs=perfil["crs"], transform=perfil["transform"], width=perfil["width"],
                    height=perfil["height"], resampling=Resampling.mode, nodata=0) as vrt:
                a = vrt.read(1)
            out = np.where(a > 0, a, out)
    with rasterio.open(salida, "w", **perfil, dtype="uint8", nodata=0) as d:
        d.write(out, 1)
    assert (out > 0).mean() > 0.99, f"falta WorldCover en {salida}"


def preparar(inc):
    base = DATOS / inc["id"]
    s2 = base / "sentinel2"
    fechas = [e["fecha"] for e in inc["escenas"]]
    faltan = [f for f in fechas if not pasadas(s2, f)]
    if faltan:
        o, s, e, n = caja(inc)
        subprocess.run(["uv", "run", "-q", "scripts/descargar_escenas.py", str(s2.relative_to(REPO)), *faltan, "--bbox",
                        str(o), str(s), str(e), str(n)], cwd=REPO, check=True)
    elegidas = {}
    for f in fechas:
        q = {p.name: calidad(p) for p in pasadas(s2, f)}
        mejor = max(q, key=lambda k: (round(q[k][0], 2), -q[k][1]))
        elegidas[f] = {"pasada": mejor, "con_dato": round(q[mejor][0], 4), "nubes_scl": round(q[mejor][1], 4),
                       "descartadas": {k: v for k, v in q.items() if k != mejor}}
        casos = base / "casos" / f
        if not (casos / "cb-por-defecto-60m" / "caso.json").exists():
            subprocess.run(["uv", "run", "-q", "scripts/generar_casos.py", str((s2 / mejor).relative_to(REPO)),
                            str(casos.relative_to(REPO))],
                           cwd=REPO, check=True)
    (base / "elegidas.json").write_text(json.dumps(elegidas, indent=1, ensure_ascii=False))
    if not (base / "worldcover.tif").exists():
        worldcover(s2 / elegidas[fechas[0]]["pasada"], base / "worldcover.tif")
    print(inc["id"], json.dumps({f: (v["pasada"], v["con_dato"], v["nubes_scl"]) for f, v in elegidas.items()}),
          flush=True)


if __name__ == "__main__":
    pedidos = set(sys.argv[1:])
    for inc in incendios():
        if not pedidos or inc["id"] in pedidos:
            preparar(inc)
