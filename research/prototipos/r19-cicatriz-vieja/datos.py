"""R19: corre la cadena de F1 sobre cada caso y guarda, por píxel candidato, sus rasgos y su etiqueta.

Uso (desde backend/, para tener el paquete `wildfire` y las ayudas de aceptación):
    uv run python ../research/prototipos/r19-cicatriz-vieja/datos.py            # todos los casos
    uv run python ../research/prototipos/r19-cicatriz-vieja/datos.py 07-16      # los que contengan "07-16"
    uv run python ../research/prototipos/r19-cicatriz-vieja/datos.py --sin-escala png-lineal   # sin escala
    uv run python ../research/prototipos/r19-cicatriz-vieja/datos.py --reales   # exportaciones reales, sin escala

Escribe un .npz por caso en data/external/r19-cicatriz-vieja/pix/. Necesita la caché de EFFIS que baja
`cicatriz.effis()` de R05 (R05_CACHE=data/external/r19-cicatriz-vieja/effis) y los casos de
scripts/generar_casos.py en data/external/r19-cicatriz-vieja/casos/.

Etiquetas (`clase`):
    fresco   quemado de días: algún producto de EMSR900 (24 jul en adelante); el 16 jul, El Barraco 2026;
             en Tres Cantos, EFFIS 2025 que el 10 ago aún tenía vegetación (ardió el 11-12 ago).
    viejo    cicatriz de EFFIS 2018-2025 (Sierra Oeste) o 2018-2024 (Tres Cantos) lejos de EMS.
    semanas  Tres Cantos: EFFIS 2025 ya quemado el 10 ago (incendio de semanas antes).
    futuro   16 jul: dentro de lo que EMS verá quemado, aún sin arder.
    borde    a ≤ 100 m de EMS sin ser EMS: no se cuenta.
    otro     el resto: los falsos positivos que no son cicatriz (pasto, orillas, suelo...).
"""

import functools
import json
import sys
import warnings
from pathlib import Path

import numpy as np
import rasterio
import shapely
import shapely.geometry
from pyproj import Transformer
from rasterio.enums import Resampling
from rasterio.features import rasterize
from rasterio.warp import reproject
from scipy import ndimage as ndi

warnings.filterwarnings("ignore")
REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "backend"))
from tests.acceptance import r09_ref
from tests.acceptance.cases import EMSR900
from wildfire.core.detectors import REGISTRY, DetectionContext, check_requirements
from wildfire.inputs import InputFile, load

OUT = REPO / "data/external/r19-cicatriz-vieja"
CASOS = OUT / "casos"
EFFIS = OUT / "effis"
BARRACO = (40.4439, -4.6134)
BARRACO_M = 3000
CLASES = ("fresco", "viejo", "semanas", "futuro", "borde", "otro")
FORMATOS = (("png-lineal", "png", 20), ("cb-por-defecto", "png", 20), ("cb-por-defecto-jpg", "jpg", 20),
            ("cb-por-defecto-60m", "png", 60), ("cb-por-defecto-60m-jpg", "jpg", 60))
# Fechas: en muestra y fuera de muestra (como R05)
FECHAS = ("sierra-oeste-2026-07-16", "sierra-oeste-2026-07-24", "sierra-oeste-2026-07-26",
          "sierra-oeste-2026-07-29", "sierra-oeste-2026-08-02", "sierra-oeste-2026-08-08",
          "tres-cantos-2025-08-13", "tres-cantos-2025-08-15")
TC_PREVIA = REPO / "data/external/sentinel2/tres-cantos-2025/2025-08-10_S2A/bandas.tif"


def detectar(scene):
    dets = {}
    for d in REGISTRY:
        dets[d.kind] = check_requirements(d, scene) or d.detect(scene, DetectionContext(detections=dict(dets)))
    return dets


@functools.cache
def _ems(T, crs, shape, capas, all_touched):
    to = Transformer.from_crs("OGC:CRS84", crs, always_xy=True)
    geoms = []
    for p in EMSR900:
        for capa in capas:
            gs = [shapely.geometry.shape(f["geometry"]) for path in sorted((r09_ref.EMS / p).glob(f"*_{capa}_v1.json"))
                  for f in json.loads(path.read_text(encoding="utf-8"))["features"] if f.get("geometry")]
            geoms += [shapely.transform(g, lambda xy: np.column_stack(to.transform(xy[:, 0], xy[:, 1]))) for g in gs]
    if not geoms:
        return np.zeros(shape, bool)
    return rasterize(geoms, shape, transform=T, all_touched=all_touched, dtype="uint8").astype(bool)


@functools.cache
def effis_ano(T, crs, shape, zona):
    ano = np.zeros(shape, np.uint16)
    for f in sorted((EFFIS / zona).glob("effis_*.tif")):
        y = int(f.stem.split("_")[1])
        with rasterio.open(f) as s:
            a = np.zeros(shape, np.uint8)
            reproject(s.read(1), a, src_transform=s.transform, src_crs=s.crs, dst_transform=T, dst_crs=crs,
                      resampling=Resampling.nearest)
        ano[a > 0] = y
    return ano


@functools.cache
def nbr_previa_tc(T, crs, shape):
    with rasterio.open(TC_PREVIA) as s:
        d = list(s.descriptions)
        out = []
        for b in ("B8A", "B12"):
            a = np.zeros(shape, np.float32)
            reproject(s.read(d.index(b) + 1).astype(np.float32), a, src_transform=s.transform, src_crs=s.crs,
                      dst_transform=T, dst_crs=crs, resampling=Resampling.average)
            out.append(a)
    n, s12 = out
    return np.divide(n - s12, n + s12, out=np.zeros_like(n), where=(n + s12) > 0)


@functools.cache
def _cerca_ems(T, crs, shape, px):
    return distancia_m(_ems(T, crs, shape, ("observedEventA", "notAnalysedA"), True), px) <= 100


def distancia_m(m, px):
    return ndi.distance_transform_edt(~m) * px


def etiquetas(fecha, T, crs, shape, px):
    zona = "tres-cantos-2025" if fecha.startswith("tres") else "sierra-oeste-2026"
    ano = effis_ano(T, crs, shape, zona).copy()
    clase = np.full(shape, CLASES.index("otro"), np.uint8)
    if zona == "sierra-oeste-2026":
        ems = _ems(T, crs, shape, ("observedEventA",), False)
        cerca = _cerca_ems(T, crs, shape, px)
        clase[cerca] = CLASES.index("borde")
        clase[(ano > 0) & ~cerca] = CLASES.index("viejo")
        if fecha.endswith("07-16"):
            x, y = Transformer.from_crs("EPSG:4326", crs, always_xy=True).transform(BARRACO[1], BARRACO[0])
            c, r = ~T * (x, y)
            rr, cc = np.ogrid[:shape[0], :shape[1]]
            barraco = np.hypot(rr - r, cc - c) * px <= BARRACO_M
            clase[ems] = CLASES.index("futuro")
            clase[barraco & (ano == 0)] = CLASES.index("fresco")
        else:
            clase[ems] = CLASES.index("fresco")
    else:
        ems = np.zeros(shape, bool)
        previa = nbr_previa_tc(T, crs, shape)
        clase[(ano > 0) & (ano < 2025)] = CLASES.index("viejo")
        clase[(ano == 2025) & (previa < -0.1)] = CLASES.index("semanas")
        clase[(ano == 2025) & (previa >= -0.1)] = CLASES.index("fresco")
        ems = clase == CLASES.index("fresco")  # la referencia de quemado en Tres Cantos, a falta de EMS
    return clase, ano, ems


SIN_ESCALA = "@sin-escala"  # sufijo del .npz cuando el análisis va sin escala, como lo más probable el jueves


# Las exportaciones reales de Copernicus Browser del 24 jul: van sin escala, como llegarían el jueves.
REALES = REPO / "data/cb-exportaciones/2026-07-24"


def carpeta(fecha, nombre):
    """La carpeta del caso: generado en CASOS o, si se llama real-*, una exportación real."""
    nombre = nombre.split("@")[0]
    return REALES / nombre.removeprefix("real-") if nombre.startswith("real-") else CASOS / fecha / nombre


def caso(fecha, nombre, ext, res, sin_escala=False):
    folder = carpeta(fecha, nombre)
    files = [folder / f"true_color.{ext}", folder / f"swir.{ext}"]
    scene = load([InputFile(p.name, p.read_bytes()) for p in files], None if sin_escala else float(res))
    dets = detectar(scene)
    final = dets["burned_area"].mask
    level = dets["burned_area"].level
    fire = dets["active_fire"].mask
    smoke = dets["smoke"].mask if hasattr(dets["smoke"], "mask") else np.zeros_like(final)
    T, crs, shape = r09_ref.case_grid(folder)
    crs = str(crs)
    px = float(np.sqrt(abs(T.determinant)))
    clase, ano, ems = etiquetas(fecha, T, crs, shape, px)
    b = {k: scene.bands[k].astype(np.float32) for k in ("B02", "B03", "B04", "B8A", "B12")}
    tot = b["B8A"] + b["B12"]
    nbr = np.divide(b["B8A"] - b["B12"], tot, out=np.zeros_like(tot), where=tot > 0)
    cand = scene.valid & (nbr < -0.1) & (tot >= 0.1)  # el NBR de F0 antes de la cadena
    sel = cand | final
    r, c = np.nonzero(sel)
    np.savez_compressed(
        OUT / "pix" / f"{fecha}__{nombre}{SIN_ESCALA if sin_escala else ''}.npz",
        r=r.astype(np.int16), c=c.astype(np.int16), shape=np.array(shape), px=px,
        **{k: v[r, c].astype(np.float16) for k, v in b.items()},
        final=final[r, c], level=level[r, c], fire=fire[r, c], smoke=smoke[r, c],
        clase=clase[r, c], ano=ano[r, c], ems=ems[r, c],
        ems_final_px=int((ems & final).sum()), ems_px=int(ems.sum()),
        # para el contraste con el entorno: brillo y NBR medios de lo no candidato en 25 x 25 px
        **contexto(b, nbr, cand, scene.valid, r, c, px),
    )
    ha = px * px / 1e4
    print(f"{fecha} {nombre}{SIN_ESCALA if sin_escala else ''}: final {final.sum() * ha:.0f} ha;",
          {k: round(float(((clase == i) & final).sum() * ha), 1) for i, k in enumerate(CLASES)}, flush=True)


def contexto(b, nbr, cand, valid, r, c, px):
    """Media del entorno de cada píxel sin contar lo candidato: ventana de ~500 m."""
    w = max(3, int(round(500 / px)) | 1)
    fondo = (valid & ~cand).astype(np.float32)
    n = ndi.uniform_filter(fondo, w)
    V = (b["B02"] + b["B03"] + b["B04"]) / 3
    out = {}
    for k, a in (("V", V), ("nbr", nbr), ("B8A", b["B8A"]), ("B12", b["B12"])):
        m = ndi.uniform_filter(np.where(fondo > 0, a, 0).astype(np.float32), w)
        out[f"ent_{k}"] = np.divide(m, n, out=np.full_like(m, np.nan), where=n > 0.05)[r, c].astype(np.float16)
    # textura: desviación del brillo en 3 x 3
    m1 = ndi.uniform_filter(V, 3)
    m2 = ndi.uniform_filter(V * V, 3)
    out["tex_V"] = np.sqrt(np.maximum(m2 - m1 * m1, 0))[r, c].astype(np.float16)
    return out


if __name__ == "__main__":
    (OUT / "pix").mkdir(parents=True, exist_ok=True)
    if "--reales" in sys.argv:
        for nombre, ext in (("analitica-png", "png"), ("basica-png", "png"), ("basica-jpg", "jpg")):
            caso("sierra-oeste-2026-07-24", f"real-{nombre}", ext, None, sin_escala=True)
        sys.exit()
    sin_escala = "--sin-escala" in sys.argv
    args = [a for a in sys.argv[1:] if a != "--sin-escala"]
    filtro = args[0] if args else ""
    for fecha in FECHAS:
        for nombre, ext, res in FORMATOS:
            if filtro and filtro not in f"{fecha}__{nombre}":
                continue
            if not (CASOS / fecha / nombre).exists():
                print("falta", fecha, nombre)
                continue
            caso(fecha, nombre, ext, res, sin_escala)
