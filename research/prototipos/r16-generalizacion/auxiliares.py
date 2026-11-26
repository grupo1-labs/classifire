"""Capas auxiliares de cada incendio de R16, en la malla de su escena del día de EMS (20 m), para catalogar lo
que sobra: ESA WorldCover 2021 (AWS, abierto), el año del último quemado de EFFIS 2018-2025 (rásteres de
severidad, como cicatriz.py de R05) y, de las bandas de las dos escenas, SCL y NBR.

Uso, desde backend/: uv run python ../research/prototipos/r16-generalizacion/auxiliares.py [id …]
Escribe data/external/r16-generalizacion/aux/<id>.npz.
"""
import math
import sys
import warnings
from pathlib import Path

import numpy as np
import rasterio
from rasterio.warp import Resampling, reproject, transform_bounds
from rasterio.windows import from_bounds

sys.path.insert(0, str(Path(__file__).parent))
from incendios import INCENDIOS, escena  # noqa: E402

warnings.filterwarnings("ignore")
OUT = Path(__file__).resolve().parents[3] / "data/external/r16-generalizacion"
WC = "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_{}_Map.tif"
EFFIS = "https://data.effis.emergency.copernicus.eu/effis/applications/data-and-services/severity_{}.tiff"
EFFIS_ANOS = range(2018, 2026)
ENV = dict(GDAL_HTTP_MULTIRANGE="YES", GDAL_HTTP_MERGE_CONSECUTIVE_RANGES="YES", GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR")


def _ventana(url, caja, T, crs, shape, resampling):
    """Lee de un ráster remoto solo la ventana de la caja (lon/lat) y la lleva a la malla."""
    out = np.zeros(shape, np.uint8)
    with rasterio.Env(**ENV), rasterio.open("/vsicurl/" + url) as s:
        b = transform_bounds("EPSG:4326", s.crs, *caja)
        w = from_bounds(*b, s.transform).intersection(rasterio.windows.Window(0, 0, s.width, s.height))
        w = w.round_offsets().round_lengths()
        a = s.read(1, window=w)
        reproject(a, out, src_transform=s.window_transform(w), src_crs=s.crs, dst_transform=T, dst_crs=crs,
                  resampling=resampling, src_nodata=s.nodata, dst_nodata=0)
    return out


def worldcover(caja, T, crs, shape):
    out = np.zeros(shape, np.uint8)
    for lat in range(math.floor(caja[1] / 3) * 3, math.floor(caja[3] / 3) * 3 + 1, 3):
        for lon in range(math.floor(caja[0] / 3) * 3, math.floor(caja[2] / 3) * 3 + 1, 3):
            tesela = f"{'N' if lat >= 0 else 'S'}{abs(lat):02d}{'E' if lon >= 0 else 'W'}{abs(lon):03d}"
            parte = _ventana(WC.format(tesela), caja, T, crs, shape, Resampling.mode)
            out = np.where(out == 0, parte, out)
    return out


def effis(caja, T, crs, shape, hasta):
    """Año del último quemado de EFFIS hasta `hasta` incluido (0 = ninguno). EFFIS publica un ráster por año."""
    ano = np.zeros(shape, np.uint16)
    for y in EFFIS_ANOS:
        if y > hasta:
            break
        try:
            sev = _ventana(EFFIS.format(y), caja, T, crs, shape, Resampling.nearest)
        except rasterio.errors.RasterioIOError as err:
            print(f"  EFFIS {y} no disponible: {err}")
            continue
        ano[(sev > 0) & (sev < 255)] = y  # 255 y 0: sin dato
    return ano


def bandas(carpeta):
    with rasterio.open(carpeta / "bandas.tif") as s:
        d = {n: s.read(i + 1).astype(np.float32) / 1e4 for i, n in enumerate(s.descriptions)}
        return d, s.transform, s.crs, s.shape


def main(ids):
    for f in INCENDIOS:
        if ids and f["id"] not in ids:
            continue
        ev, T, crs, shape = bandas(escena(f, "evento"))
        ct, *_ = bandas(escena(f, "control"))
        caja = tuple(np.add(transform_bounds(crs, "EPSG:4326", T.c, T.f + T.e * shape[0], T.c + T.a * shape[1], T.f),
                            (-0.01, -0.01, 0.01, 0.01)))
        nbr = lambda d: (d["B8A"] - d["B12"]) / np.maximum(d["B8A"] + d["B12"], 1e-6)  # noqa: E731
        ano_evento = int(f["fecha"][:4])
        res = dict(wc=worldcover(caja, T, crs, shape), effis=effis(caja, T, crs, shape, ano_evento),
                   scl_ev=(ev["SCL"] * 1e4).round().astype(np.uint8), scl_ct=(ct["SCL"] * 1e4).round().astype(np.uint8),
                   nbr_ev=nbr(ev).astype(np.float16), nbr_ct=nbr(ct).astype(np.float16))
        (OUT / "aux").mkdir(parents=True, exist_ok=True)
        np.savez_compressed(OUT / "aux" / f"{f['id']}.npz", **res)
        cuenta = {int(k): int(v) for k, v in zip(*np.unique(res["effis"], return_counts=True))}
        print(f["id"], "wc clases", np.unique(res["wc"]).tolist(), "effis px por año", cuenta, flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
