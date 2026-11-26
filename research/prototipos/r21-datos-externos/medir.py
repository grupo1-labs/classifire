"""R21: cuánto del sobrante de la cadena de F1 nombra cada fuente externa guardada, y qué quitarían las reglas.

Para cada escena y formato: corre los detectores de F1 sobre el par de imágenes (como `wildfire analyze`), lleva
las capas de descargar.py a la malla del caso y mide, como R05:

- el sobrante: lo quemado a más de 100 m de toda área quemada o zona no analizada de EMSR900 (en Tres Cantos, del
  perímetro de EFFIS del incendio del 12 ago 2025), repartido por la etiqueta externa de cada píxel;
- el 24 y 26 jul, además, lo que sobra dentro del dominio de EMS de la misma adquisición, a más de 40 m de su borde;
- el fuego activo fuera de EMS y si lo nombra un foco térmico del mismo día;
- lo que quita cada regla de reglas.py: ha de sobrante quitadas y ha de quemado de la referencia perdidas
  (EMSR900 entero, de todas las fechas; en Tres Cantos, el perímetro de EFFIS de 2025, como R05).

Uso (desde la raíz del repo; un proceso pesado, ~1 min por caso; antes, descargar.py y los casos de r21-casos):
    cd backend && uv run python ../research/prototipos/r21-datos-externos/medir.py [clave_escena ...]
Escribe resultados.json junto a este archivo (añade o reemplaza las escenas medidas).
"""

import csv
import json
import math
import sys
import time
import warnings
from datetime import datetime, timedelta, timezone
from pathlib import Path

AQUI = Path(__file__).resolve().parent
REPO = AQUI.parents[2]
sys.path[:0] = [str(REPO / "backend"), str(AQUI)]
warnings.filterwarnings("ignore")

import numpy as np
import rasterio
import shapely
from pyproj import Transformer
from rasterio.enums import Resampling
from rasterio.features import rasterize
from rasterio.transform import Affine
from rasterio.warp import reproject
from scipy import ndimage as ndi
from shapely.geometry import shape as gshape

import reglas
from tests.acceptance import ems, r09_ref
from tests.acceptance.cases import EMS, EMSR900
from wildfire.core.detectors import REGISTRY, DetectionContext, check_requirements
from wildfire.inputs import InputFile, load

CASOS = REPO / "data/external/r21-casos"
EXT = REPO / "data/external/r21-datos-externos"
SALIDA = AQUI / "resultados.json"
# clave: (carpeta en r21-casos, fecha, zona, muestra, productos EMS de la misma adquisición)
ESCENAS = {
    "16jul": ("sierra-oeste-2026-2026-07-16_S2A", "2026-07-16", "sierra-oeste", "en muestra", ()),
    "24jul": ("sierra-oeste-2026-2026-07-24_S2C", "2026-07-24", "sierra-oeste", "en muestra", ("AOI03_DEL_M0",)),
    "26jul": ("sierra-oeste-2026-2026-07-26_S2B", "2026-07-26", "sierra-oeste", "en muestra",
              ("AOI02_DEL_M2", "AOI03_DEL_M2")),
    "29jul": ("sierra-oeste-2026-2026-07-29_S2B", "2026-07-29", "sierra-oeste", "fuera de muestra", ()),
    "02ago": ("sierra-oeste-2026-2026-08-02_S2A", "2026-08-02", "sierra-oeste", "fuera de muestra", ()),
    "08ago": ("sierra-oeste-2026-2026-08-08_S2B", "2026-08-08", "sierra-oeste", "fuera de muestra", ()),
    "tc13ago": ("tres-cantos-2025-2025-08-13_S2B", "2025-08-13", "tres-cantos", "fuera de muestra", ()),
}
FORMATOS = {"png-lineal": 20.0, "cb-por-defecto": 20.0, "jpg": 20.0, "cb-por-defecto-60m": 60.0}
# Las exportaciones reales de Copernicus Browser del 24 jul (en git): su malla y su escala salen de caso.json
EXPORTACIONES = REPO / "data/cb-exportaciones/2026-07-24"
ESCENAS["24jul-cb"] = ("", "2026-07-24", "sierra-oeste", "en muestra", ("AOI03_DEL_M0",))
FORMATOS_CB = ("analitica-png", "basica-png", "basica-jpg")
PASO_S2 = 11  # hora UTC aproximada de la pasada de Sentinel-2 en la zona
TRES_CANTOS_2025 = ("2025-08-11", "2025-08-13")  # inicio del perímetro de EFFIS del incendio de Tres Cantos
EMS_BORDE_M = 40
LEJOS_M = 100


def ahora():
    return time.strftime("%H:%M:%S")


def detectar(escena):
    dets = {}
    for d in REGISTRY:
        dets[d.kind] = check_requirements(d, escena) or d.detect(escena, DetectionContext(detections=dict(dets)))
    return dets


def a_malla(geoms_crs84, crs):
    to = Transformer.from_crs("OGC:CRS84", crs, always_xy=True)
    return [shapely.transform(g, lambda xy: np.column_stack(to.transform(xy[:, 0], xy[:, 1]))) for g in geoms_crs84]


def fraccion(geoms, T, forma, k):
    """Fracción de cada píxel cubierta por las geometrías, rasterizando a 1/k del píxel."""
    if not geoms:
        return np.zeros(forma, np.float32)
    fino = rasterize(geoms, (forma[0] * k, forma[1] * k), transform=T * Affine.scale(1 / k), dtype="uint8")
    return fino.reshape(forma[0], k, forma[1], k).mean(axis=(1, 3), dtype=np.float32)


def k_de(T):
    return max(1, math.ceil(abs(T.a) / 5))


_ems_cache = {}


def verdad_ems(T, crs, forma):
    """Lo quemado en cualquier producto de EMSR900 (fracción ≥ 0,5) y lo que está lejos de todo él."""
    clave = (tuple(T), forma)
    disco = EXT / "cache" / f"ems_{abs(hash((tuple(round(x, 3) for x in T), forma))) % 10**10}.npz"
    if clave not in _ems_cache and disco.exists():
        z = np.load(disco)
        _ems_cache[clave] = (z["q"], z["lejos"])
    if clave not in _ems_cache:
        geoms = [gshape(f["geometry"]) for p in EMSR900 for path in sorted((EMS / p).glob("*_observedEventA_v1.json"))
                 for f in json.loads(path.read_text(encoding="utf-8"))["features"] if f.get("geometry")]
        q = fraccion(a_malla(geoms, crs), T, forma, k_de(T)) >= 0.5
        _ems_cache[clave] = (q, ems.far_from_ems(T, crs, forma))
        disco.parent.mkdir(exist_ok=True)
        np.savez_compressed(disco, q=q, lejos=_ems_cache[clave][1])
    return _ems_cache[clave]


def poligonos_effis(zona):
    """(geometría CRS84, inicio, fin, nombre, fuente) de los perímetros de EFFIS y de GWIS tiempo casi real."""
    out = []
    for archivo, fuente in (("effis_ba.geojson", "EFFIS"), ("gwis_nrt_ba.geojson", "GWIS NRT")):
        for f in json.loads((EXT / zona / archivo).read_text())["features"]:
            p = f["properties"]
            ini = datetime.fromisoformat(p.get("FIREDATE") or p["initialdate"]).replace(tzinfo=timezone.utc)
            fin = datetime.fromisoformat(p.get("FINALDATE") or p["finaldate"]).replace(tzinfo=timezone.utc)
            nombre = f"{p.get('COMMUNE') or 'sin municipio'} {ini:%Y-%m-%d} ({p.get('AREA_HA') or p.get('area')} ha, {fuente})"
            out.append((gshape(f["geometry"]), ini, fin, nombre, fuente))
    return out


def focos(zona):
    with open(EXT / zona / "focos.csv") as f:
        return [(datetime.fromisoformat(r["hora_utc"]), float(r["lon"]), float(r["lat"]), r["fuente"])
                for r in csv.DictReader(f)]


def raster_externo(ruta, T, crs, forma, resampling, nodata):
    out = np.full(forma, nodata, np.uint8)
    with rasterio.open(ruta) as s:
        reproject(rasterio.band(s, 1), out, dst_transform=T, dst_crs=crs, resampling=resampling, dst_nodata=nodata)
    return out


def capas(zona, fecha, T, crs, forma, principal_ref):
    """Las capas externas en la malla. `principal_ref`: máscara del incendio principal según la referencia, solo
    para separar en el catálogo sus perímetros y focos de los ajenos (las reglas no la usan)."""
    imagen = fecha + timedelta(hours=PASO_S2)
    anio = fecha.year
    px_m = abs(T.a)
    polis = poligonos_effis(zona)
    previos = sorted((p for p in polis if p[1].year < anio), key=lambda p: p[1])
    anio_effis = np.zeros(forma, np.int16)
    if previos:
        anio_effis = rasterize([(g, p[1].year) for g, p in zip(a_malla([p[0] for p in previos], crs), previos)],
                               forma, transform=T, dtype="int16")
    este = [p for p in polis if p[1].year == anio and p[1] <= imagen]
    este_m = np.zeros(forma, bool)
    este_ajeno = np.zeros(forma, bool)
    este_principal = np.zeros(forma, bool)
    nombres_este = []
    for g, p in zip(a_malla([p[0] for p in este], crs), este):
        m = rasterize([g], forma, transform=T, dtype="uint8").astype(bool)
        if not m.any():
            continue
        este_m |= m
        es_principal = principal_ref[m].mean() >= 0.2
        (este_principal if es_principal else este_ajeno)[m] = True
        nombres_este.append((p[3], bool(es_principal), m))
    nombres_previos = [(p[3], g) for g, p in zip(a_malla([p[0] for p in previos], crs), previos)]

    to = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    inv = ~T
    lejos_principal = ndi.distance_transform_edt(~principal_ref) * px_m > 1000

    def px(lista):
        if not lista:
            return np.zeros((0, 2))
        x, y = to.transform([f[1] for f in lista], [f[2] for f in lista])
        c, r = inv * (np.array(x), np.array(y))
        return np.column_stack([r - 0.5, c - 0.5])

    def ajenos(p):  # los focos que no caen en el incendio principal (a más de 1 km de su referencia)
        ri = np.round(p).astype(int)
        ok = (ri[:, 0] >= 0) & (ri[:, 0] < forma[0]) & (ri[:, 1] >= 0) & (ri[:, 1] < forma[1])
        keep = np.zeros(len(p), bool)
        keep[ok] = lejos_principal[ri[ok, 0], ri[ok, 1]]
        return p[keep]

    fs = focos(zona)
    hoy = px([f for f in fs if abs((f[0] - imagen).total_seconds()) <= 12 * 3600])
    recientes = px([f for f in fs if imagen - timedelta(days=30) <= f[0] <= imagen + timedelta(hours=12)])
    anteriores = px([f for f in fs if f[0].year < anio])
    occ = raster_externo(EXT / zona / "gsw_occurrence.tif", T, crs, forma, Resampling.nearest, 255)
    wc = raster_externo(EXT / zona / "worldcover.tif", T, crs, forma, Resampling.mode, 0)
    return dict(
        anio=anio, anio_effis=anio_effis, este=este_m, este_ajeno=este_ajeno, este_principal=este_principal,
        nombres_este=nombres_este, nombres_previos=nombres_previos,
        foco_hoy=reglas.foco_cercano(forma, hoy, 1000 / px_m),
        foco_hoy_ajeno=reglas.foco_cercano(forma, ajenos(hoy), 1000 / px_m),
        foco_reciente_ajeno=reglas.foco_cercano(forma, ajenos(recientes), 500 / px_m),
        foco_anterior=reglas.foco_cercano(forma, anteriores, 500 / px_m),
        n_focos={"mismo_dia": len(hoy), "30_dias": len(recientes), "anios_anteriores": len(anteriores)},
        occ=occ, wc=wc)


PRINCIPAL_EFFIS = 99  # etiqueta solo del catálogo: perímetro de EFFIS de este año que es el propio incendio
NOMBRES = reglas.NOMBRES | {PRINCIPAL_EFFIS: "perímetro EFFIS del propio incendio (fuera de la referencia)"}
WC = {10: "arbolado", 20: "matorral", 30: "pasto", 40: "cultivo", 50: "urbano", 60: "suelo desnudo", 80: "agua",
      90: "humedal", 0: "sin dato"}


def catalogo(m, et, wc, ha):
    """ha por etiqueta externa en la máscara m; lo sin nombre, por clase de WorldCover."""
    out = {}
    for c in np.unique(et[m]):
        sel = m & (et == c)
        if c == reglas.SIN_NOMBRE:
            for w in np.unique(wc[sel]):
                out[f"sin nombre externo: {WC.get(int(w), int(w))}"] = round(float((sel & (wc == w)).sum() * ha), 1)
        else:
            out[NOMBRES[int(c)]] = round(float(sel.sum() * ha), 1)
    return dict(sorted(out.items(), key=lambda kv: -kv[1]))


def etiquetar(cp, forma):
    et = reglas.etiquetas(forma, cp["este_ajeno"], cp["anio_effis"], cp["anio"], cp["foco_reciente_ajeno"],
                          cp["foco_anterior"], cp["occ"])
    et[cp["este_principal"]] = PRINCIPAL_EFFIS
    return et


def medir_reglas(quemado, sobrante, fp_dom, verdad, cp, ha):
    """Lo que quita cada variante: sobrante, sobrante del dominio y quemado de la referencia (ha y % de lo que la
    cadena detecta de ella)."""
    det_ref = float((quemado & verdad).sum() * ha)
    px_m = math.sqrt(ha * 1e4)
    v = {}
    for h in (0, 40, 100):
        v[f"cicatriz_effis_holgura_{h}m"] = reglas.cicatrices_anteriores(quemado, cp["anio_effis"], cp["este"],
                                                                          cp["anio"], h / px_m)[1]
    vieja = (cp["anio_effis"] > 0) & (cp["anio_effis"] < cp["anio"]) & ~cp["este"]
    # Sin la guarda: como si EFFIS aún no hubiera cartografiado el incendio principal (el peor caso de la regla)
    v["cicatriz_effis_sin_guarda"] = reglas.cicatrices_anteriores(quemado, cp["anio_effis"], np.zeros_like(quemado),
                                                                   cp["anio"])[1]
    v["cicatriz_effis_por_componente"] = reglas.por_componente(quemado, vieja) & quemado
    for u in (1, 5, 10, 25, 50):
        v[f"agua_gsw_{u}"] = reglas.agua_gsw(quemado, cp["occ"], u)[1]
    v["agua_gsw_1_por_componente"] = reglas.por_componente(quemado, (cp["occ"] >= 1) & (cp["occ"] <= 100)) & quemado
    v["agua_worldcover_80"] = quemado & (cp["wc"] == 80)
    v["agua_gsw_10_fuera_de_worldcover_80"] = v["agua_gsw_10"] & (cp["wc"] != 80)  # lo que GSW añade a R05 (E2)
    v["urbano_worldcover_50"] = quemado & (cp["wc"] == 50)  # no es lo ajeno de R21: comparación para R05/R17
    v["cicatriz_0m_y_gsw_1"] = v["cicatriz_effis_holgura_0m"] | v["agua_gsw_1"]
    v["cicatriz_0m_y_gsw_10"] = v["cicatriz_effis_holgura_0m"] | v["agua_gsw_10"]
    out = {}
    for n, q in v.items():
        perd = float((q & verdad).sum() * ha)
        out[n] = {"quita_ha": round(float(q.sum() * ha), 1), "sobrante_quitado_ha": round(float((q & sobrante).sum() * ha), 1),
                  "sobrante_dominio_quitado_ha": round(float((q & fp_dom).sum() * ha), 1) if fp_dom is not None else None,
                  "referencia_perdida_ha": round(perd, 1),
                  "referencia_perdida_pct": round(100 * perd / det_ref, 3) if det_ref else None}
    return out


def medir(clave, formato):
    carpeta, fecha_s, zona, muestra, productos = ESCENAS[clave]
    caso = EXPORTACIONES / formato if clave == "24jul-cb" else CASOS / carpeta / formato
    escala = json.loads((caso / "caso.json").read_text())["resolucion_m"] if clave == "24jul-cb" else FORMATOS[formato]
    t0 = time.time()
    archivos = [next(caso.glob("true_color.*")), next(caso.glob("swir.*"))]
    escena = load([InputFile(p.name, p.read_bytes()) for p in archivos], escala)
    dets = detectar(escena)
    t_det = time.time() - t0
    quemado, fuego = dets["burned_area"].mask, dets["active_fire"].mask
    T, crs, forma = r09_ref.case_grid(caso)
    crs = str(crs)
    ha = abs(T.a * T.e) / 1e4
    px_m = abs(T.a)
    fecha = datetime.fromisoformat(fecha_s).replace(tzinfo=timezone.utc)
    if zona == "tres-cantos":  # la referencia de R05: el perímetro de EFFIS del incendio de 2025
        g = [p[0] for p in poligonos_effis(zona) if p[4] == "EFFIS" and TRES_CANTOS_2025[0] <= f"{p[1]:%Y-%m-%d}" <= TRES_CANTOS_2025[1]]
        verdad = fraccion(a_malla(g, crs), T, forma, k_de(T)) >= 0.5
        lejos = ndi.distance_transform_edt(~verdad) * px_m > LEJOS_M
    else:
        verdad, lejos = verdad_ems(T, crs, forma)
    verdad = verdad & escena.valid
    principal = verdad_ems(T, crs, forma)[0] if zona == "sierra-oeste" else verdad
    if clave == "16jul":  # antes del incendio: no hay principal ni quemado de referencia; todo lo marcado sobra
        verdad = principal = np.zeros(forma, bool)
        lejos = escena.valid.copy()
    cp = capas(zona, fecha, T, crs, forma, principal)
    et = etiquetar(cp, forma)
    sobrante = quemado & lejos
    r = {"muestra": muestra, "escala_m": escala, "segundos_deteccion": round(t_det, 1),
         "quemado_ha": round(float(quemado.sum() * ha), 1), "fuego_ha": round(float(fuego.sum() * ha), 1),
         "referencia_detectada_ha": round(float((quemado & verdad).sum() * ha), 1),
         "sobrante_ha": round(float(sobrante.sum() * ha), 1), "focos": cp["n_focos"]}
    r["sobrante_por_etiqueta"] = catalogo(sobrante, et, cp["wc"], ha)
    # Por componente: cada trozo del sobrante toma la etiqueta externa (no «sin nombre») de la mayoría de sus píxeles
    lab, n = ndi.label(sobrante, structure=np.ones((3, 3), bool))
    et_comp = np.zeros_like(et)
    if n:
        for c in [int(x) for x in np.unique(et[sobrante]) if x != reglas.SIN_NOMBRE]:
            frac = ndi.mean((et == c).astype(float), lab, np.arange(1, n + 1))
            sel = np.concatenate([[False], frac >= 0.5])[lab]
            et_comp[sel] = c
    r["sobrante_por_etiqueta_por_componente"] = catalogo(sobrante, et_comp, cp["wc"], ha)
    r["sobrante_trozos"] = int(n)
    # Nombres: qué perímetros de EFFIS tocan el sobrante
    r["perimetros_en_el_sobrante_ha"] = {}
    for nombre, es_p, m in cp["nombres_este"]:
        x = float((sobrante & m).sum() * ha)
        if x >= 1:
            r["perimetros_en_el_sobrante_ha"][nombre + (" [principal]" if es_p else " [otro incendio]")] = round(x, 1)
    if formato == "png-lineal":
        for nombre, g in cp["nombres_previos"]:
            m = rasterize([g], forma, transform=T, dtype="uint8").astype(bool)
            x = float((sobrante & m).sum() * ha)
            if x >= 1:
                r["perimetros_en_el_sobrante_ha"][nombre + " [cicatriz]"] = round(x, 1)
    r["perimetros_en_el_sobrante_ha"] = dict(sorted(r["perimetros_en_el_sobrante_ha"].items(), key=lambda kv: -kv[1]))
    fp_dom = None
    if productos:
        t = r09_ref.ems_ground_truth(caso, list(productos), escena.valid)
        dom, ref = t["domain"], t["burned"]
        borde = ndi.distance_transform_edt(~ref) * px_m <= EMS_BORDE_M
        fp_dom = quemado & dom & ~ref & ~borde
        r["dominio"] = {"productos": list(productos), "sobrante_lejos_del_borde_ha": round(float(fp_dom.sum() * ha), 1),
                        "sobrante_en_el_borde_ha": round(float((quemado & dom & ~ref & borde).sum() * ha), 1),
                        "por_etiqueta": catalogo(fp_dom, et, cp["wc"], ha)}
    # Fuego activo fuera de la referencia: ¿lo nombra un foco del mismo día o un perímetro de este año?
    fuego_fuera = fuego & lejos
    r["fuego_fuera"] = {"ha": round(float(fuego_fuera.sum() * ha), 2),
                        "con_foco_mismo_dia_a_1km_ha": round(float((fuego_fuera & cp["foco_hoy"]).sum() * ha), 2),
                        "en_perimetro_effis_de_este_anio_ha": round(float((fuego_fuera & cp["este"]).sum() * ha), 2),
                        "sin_nombre_ha": round(float((fuego_fuera & ~cp["foco_hoy"] & ~cp["este"]).sum() * ha), 2)}
    r["fuego_total_con_foco_mismo_dia_a_1km_pct"] = (round(100 * float((fuego & cp["foco_hoy"]).sum() / fuego.sum()), 1)
                                                     if fuego.any() else None)
    r["reglas"] = medir_reglas(quemado, sobrante, fp_dom, verdad, cp, ha)
    r["segundos_total"] = round(time.time() - t0, 1)
    return r


def main():
    claves = sys.argv[1:] or [c for c in ESCENAS if c != "24jul-cb"]
    res = json.loads(SALIDA.read_text()) if SALIDA.exists() else {}
    for clave in claves:
        for formato in FORMATOS_CB if clave == "24jul-cb" else FORMATOS:
            if clave != "24jul-cb" and not (CASOS / ESCENAS[clave][0] / formato).exists():
                print(ahora(), clave, formato, "sin caso", flush=True)
                continue
            r = medir(clave, formato)
            res.setdefault(clave, {})[formato] = r
            SALIDA.write_text(json.dumps(res, indent=1, ensure_ascii=False))
            print(ahora(), clave, formato, json.dumps({k: r[k] for k in ("quemado_ha", "sobrante_ha", "segundos_total")}),
                  json.dumps(r["sobrante_por_etiqueta"], ensure_ascii=False)[:400], flush=True)


if __name__ == "__main__":
    main()
