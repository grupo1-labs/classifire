"""La batería de R22: pasa los sitios trampa por el análisis del jueves y cataloga lo que marca.

Por sitio, caso y escala: el fuego activo y el área quemada (ha, trozos, niveles, motivos) y, de los trozos
más grandes, dónde están, su clase de WorldCover 2021 y sus bandas medias. Con `--regla modulo:funcion`
aplica además una regla enchufable después de los detectores y cuenta lo que quita.

La regla es una función pura `regla(bandas, valido, escala_m, fuego, quemado) -> (fuego, quemado)`:
- `bandas`: dict de la reflectancia de la escena (B02, B03, B04, B8A, B12; B11 si hay bandas en bruto);
- `valido`: los píxeles con imagen; `escala_m`: la escala de los filtros (la declarada o 60 m supuesta);
- `fuego`, `quemado`: las máscaras de los detectores. Devuelve las dos máscaras filtradas.

Uso (desde backend/, con su entorno):
    uv run python ../research/prototipos/r22-trampas/bateria.py [--regla reglas:trozo_sin_carbon_semilla] [--sitios a,b]
        [--conjunto julio]
Escribe data/external/r22-trampas/bateria[.<conjunto>][.<regla>].json y research/prototipos/r22-trampas/bateria[…].csv.
"""
import argparse
import csv
import importlib
import json
import sys
import time
import warnings
from collections import Counter
from pathlib import Path

import numpy as np
import rasterio
from pyproj import Transformer
from rasterio.warp import Resampling, reproject
from scipy import ndimage as ndi

AQUI = Path(__file__).resolve().parent
REPO = AQUI.parents[2]
sys.path.insert(0, str(REPO / "backend"))
sys.path.insert(0, str(AQUI))
warnings.filterwarnings("ignore")

from sitios import SITIOS, bbox  # noqa: E402
from tests.acceptance import r09_ref  # noqa: E402
from wildfire.core.detectors import REGISTRY, DetectionContext, check_requirements  # noqa: E402
from wildfire.core.detectors.base import LEVEL_CODES  # noqa: E402
from wildfire.inputs import InputFile, load  # noqa: E402

DATOS = REPO / "data/external/r22-trampas"
# Caso y escalas declaradas: sin escala (el camino más probable del jueves) y con la real.
CASOS = {"png-lineal": (None, 20.0), "cb-por-defecto": (None, 20.0), "cb-por-defecto-jpg": (None, 20.0),
         "cb-por-defecto-60m": (None, 60.0), "cb-por-defecto-60m-jpg": (None, 60.0), "bandas": (20.0,)}
WC = {0: "sin dato", 10: "arbolado", 20: "matorral", 30: "pasto", 40: "cultivo", 50: "urbano", 60: "suelo desnudo",
      70: "nieve", 80: "agua", 90: "humedal", 95: "manglar", 100: "musgo"}
WC_URL = "/vsicurl/https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_{}_Map.tif"
NIVEL = {v: k for k, v in LEVEL_CODES.items()}
OCHO = np.ones((3, 3), bool)


def detectar(scene):
    dets = {}
    for d in REGISTRY:
        dets[d.kind] = check_requirements(d, scene) or d.detect(scene, DetectionContext(detections=dict(dets)))
    return dets


def worldcover(sitio, T, crs, shape):
    """WorldCover 2021 en la malla del caso, de la tesela de 3° de AWS (sin cuenta), con caché."""
    cache = DATOS / "worldcover" / f"{sitio}.tif"
    if not cache.exists():
        o, s, e, n = bbox(sitio)
        lat0, lon0 = int(np.floor(s / 3) * 3), int(np.floor(o / 3) * 3)
        tesela = f"{'N' if lat0 >= 0 else 'S'}{abs(lat0):02d}{'E' if lon0 >= 0 else 'W'}{abs(lon0):03d}"
        with rasterio.open(WC_URL.format(tesela)) as src:
            win = rasterio.windows.from_bounds(o, s, e, n, src.transform).round_offsets().round_lengths()
            arr = src.read(1, window=win)
            perfil = dict(driver="GTiff", width=arr.shape[1], height=arr.shape[0], count=1, dtype="uint8",
                          crs=src.crs, transform=src.window_transform(win), compress="deflate")
        cache.parent.mkdir(parents=True, exist_ok=True)
        with rasterio.open(cache, "w", **perfil) as dst:
            dst.write(arr, 1)
    out = np.zeros(shape, np.uint8)
    with rasterio.open(cache) as s:
        reproject(rasterio.band(s, 1), out, dst_transform=T, dst_crs=crs, resampling=Resampling.mode)
    return out


def resumen(mask, det, T, crs, wc, bandas, px_ha, n_trozos=12):
    """Lo marcado en una capa: ha, trozos, niveles, motivos y los trozos mayores."""
    lab, n = ndi.label(mask, OCHO)
    tam = np.bincount(lab.ravel())[1:]
    niveles = Counter(NIVEL.get(int(v), str(v)) for v in det.level[mask].tolist()) if mask.any() else Counter()
    motivos = {k: round(float((m & mask).sum() * px_ha), 2) for k, m in det.reason_masks.items() if (m & mask).any()}
    a_lonlat = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
    trozos = []
    for i in np.argsort(-tam)[:n_trozos]:
        r, c = np.nonzero(lab == i + 1)
        x, y = T * (c.mean() + 0.5, r.mean() + 0.5)
        lon, lat = a_lonlat.transform(x, y)
        clase = Counter(wc[r, c].tolist()).most_common(1)[0][0]
        trozos.append(dict(ha=round(float(tam[i] * px_ha), 2), px=int(tam[i]), lat=round(lat, 5), lon=round(lon, 5),
                           fila=int(r.mean()), col=int(c.mean()), worldcover=WC.get(clase, str(clase)),
                           alto=round(float(np.mean(det.level[r, c] == LEVEL_CODES["high"])), 2),
                           **{b: round(float(np.nanmean(v[r, c])), 3) for b, v in bandas.items()}))
    clases = Counter()
    for v, k in zip(*np.unique(wc[mask], return_counts=True)):
        clases[WC.get(int(v), str(v))] += round(float(k * px_ha), 2)
    return dict(ha=round(float(mask.sum() * px_ha), 2), px=int(mask.sum()), trozos_n=int(n),
                trozos_menos_1ha=int((tam * px_ha < 1).sum()), niveles=dict(niveles), motivos=motivos,
                worldcover=dict(clases.most_common()), mayores=trozos, avisos=list(det.warnings))


def archivos_de(carpeta):
    """Las dos imágenes del caso, o el GeoTIFF de las bandas en bruto."""
    if (carpeta / "bandas.tif").exists():
        return [carpeta / "bandas.tif"]
    return [next(carpeta.glob("true_color.*")), next(carpeta.glob("swir.*"))]


def un_caso(sitio, caso, escala, regla=None, conjunto=""):
    carpeta = DATOS / f"casos{conjunto}" / sitio / caso
    archivos = archivos_de(carpeta)
    t0 = time.perf_counter()
    scene = load([InputFile(p.name, p.read_bytes()) for p in archivos], escala)
    dets = detectar(scene)
    seg = time.perf_counter() - t0
    T, crs, shape = r09_ref.case_grid(carpeta)
    px_ha = abs(T.a * T.e) / 1e4  # el píxel real del suelo, aunque no se declare escala
    wc = worldcover(sitio, T, crs, shape)
    bandas = {b: scene.bands[b] for b in ("B02", "B03", "B04", "B8A", "B12") if b in scene.bands}
    fuego, quemado = dets["active_fire"].mask, dets["burned_area"].mask
    fila = dict(sitio=sitio, caso=caso, escala=escala, segundos=round(seg, 2),
                fuego=resumen(fuego, dets["active_fire"], T, crs, wc, bandas, px_ha),
                quemado=resumen(quemado, dets["burned_area"], T, crs, wc, bandas, px_ha))
    if regla is not None:
        if getattr(regla, "necesita_escena", False):  # p. ej. integrada.regla_integrada
            f2, q2 = regla(scene, dets)
        else:
            f2, q2 = regla(scene.bands, scene.valid, scene.filter_scale_m, fuego.copy(), quemado.copy())
        fila["regla"] = dict(fuego_quitado_ha=round(float((fuego & ~f2).sum() * px_ha), 2),
                             quemado_quitado_ha=round(float((quemado & ~q2).sum() * px_ha), 2),
                             fuego_ha=round(float(f2.sum() * px_ha), 2), quemado_ha=round(float(q2.sum() * px_ha), 2))
    return fila


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--regla", help="modulo:funcion, con el módulo en este directorio")
    p.add_argument("--sitios", help="lista separada por comas (todos por defecto)")
    p.add_argument("--conjunto", default="", help="p. ej. julio: la segunda escena por sitio (casos-julio/)")
    a = p.parse_args()
    regla = None
    if a.regla:
        mod, fn = a.regla.split(":")
        regla = getattr(importlib.import_module(mod), fn)
    sitios = a.sitios.split(",") if a.sitios else list(SITIOS)
    filas = []
    for sitio in sitios:
        for caso, escalas in CASOS.items():
            for escala in escalas:
                f = un_caso(sitio, caso, escala, regla, f"-{a.conjunto}" if a.conjunto else "")
                filas.append(f)
                extra = f" | regla quita fuego {f['regla']['fuego_quitado_ha']} ha, quemado {f['regla']['quemado_quitado_ha']} ha" if regla else ""
                print(f"{sitio:22s} {caso:20s} {str(escala):5s} fuego {f['fuego']['ha']:7.2f} ha/{f['fuego']['trozos_n']:3d}"
                      f"  quemado {f['quemado']['ha']:8.1f} ha/{f['quemado']['trozos_n']:4d}  {f['segundos']} s{extra}", flush=True)
    sufijo = (f".{a.conjunto}" if a.conjunto else "") + (f".{a.regla.split(':')[1]}" if a.regla else "")
    (DATOS / f"bateria{sufijo}.json").write_text(json.dumps(filas, ensure_ascii=False, indent=1))
    with open(AQUI / f"bateria{sufijo}.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["sitio", "caso", "escala_m", "fuego_ha", "fuego_trozos", "fuego_alto_px", "quemado_ha",
                    "quemado_trozos", "quemado_trozos_menos_1ha", "quemado_probable_px", "quemado_posible_px"]
                   + (["regla_fuego_quitado_ha", "regla_quemado_quitado_ha"] if regla else []))
        for f in filas:
            w.writerow([f["sitio"], f["caso"], f["escala"] or "", f["fuego"]["ha"], f["fuego"]["trozos_n"],
                        f["fuego"]["niveles"].get("high", 0), f["quemado"]["ha"], f["quemado"]["trozos_n"],
                        f["quemado"]["trozos_menos_1ha"], f["quemado"]["niveles"].get("high", 0),
                        f["quemado"]["niveles"].get("nominal", 0)]
                       + ([f["regla"]["fuego_quitado_ha"], f["regla"]["quemado_quitado_ha"]] if regla else []))


if __name__ == "__main__":
    main()
