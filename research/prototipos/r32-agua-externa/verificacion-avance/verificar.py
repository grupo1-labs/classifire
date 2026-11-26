"""R32, verificación adversaria de gsw_quitar y osm_quitar con código propio (sin el arnés ni avance-r32).

Desde backend/:
  uv run python ../research/prototipos/r32-agua-externa/verificacion-avance/verificar.py caso <bateria> <id> <escala|sin> <sitio> [carpeta]
  uv run python ../research/prototipos/r32-agua-externa/verificacion-avance/verificar.py oficial <par> <sin|reg>

Lo propio: la zona (GSW max_extent == 1 por vecino más próximo; OSM sin humedales ni glaciares, regla del centro),
la guarda del fuego (distancia exacta en toda la rejilla, en la escala de la app), los ganchos, la unión con
orilla_estricta, los desplazamientos (16 direcciones a 40 m y N/S/E/O a 20 m) y la pérdida. Lo que se reutiliza:
la carga de la app (wildfire.inputs.load y los detectores), la cadena de F1 de R17 (comun.cadena) y orilla_estricta
de R31. La referencia: GeoJSON rasterizado aquí (batería «oficial»), capas.npz del examen (pares oficiales) o el
`real` de la caché del arnés (madrid, r16, nubladas), que es un dato de entrada, no la regla.
"""
import json
import math
import os
import sys
import time
from pathlib import Path

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.features import rasterize
from rasterio.transform import Affine
from rasterio.warp import reproject
from scipy import ndimage as ndi

AQUI = Path(__file__).resolve().parent
P = AQUI.parents[1]  # research/prototipos
REPO = P.parents[1]
sys.path[:0] = [str(P / "r17-orillas"), str(P / "r31-nubes-estrictas")]
import comun  # noqa: E402  R17: cadena, load, REGISTRY, r09_ref
import reglas_estrictas as S  # noqa: E402  R31: orilla_estricta

EXT = REPO / "data/external"
CACHE = EXT / "r32-agua/cache"
FUENTES = EXT / "r32-agua/fuentes"
SALIDA = AQUI / "resultados"
GUARDA_M = 500.0
DIRS16 = [(f"{a:g}", math.sin(math.radians(a)), math.cos(math.radians(a))) for a in np.arange(0, 360, 22.5)]


# ------------------------------------------------------------------ zonas, propias

def zona_gsw(tif, T, crs, forma):
    """(agua, cubierto): max_extent == 1 por vecino más próximo, y qué píxeles caen dentro del raster."""
    with rasterio.open(tif) as s:
        v = s.read(1)
        agua = (v == 1).astype(np.uint8)
        sT, scrs = s.transform, s.crs
    out, cub = np.zeros(forma, np.uint8), np.zeros(forma, np.uint8)
    reproject(agua, out, src_transform=sT, src_crs=scrs, dst_transform=T, dst_crs=crs, resampling=Resampling.nearest)
    reproject(np.ones_like(agua), cub, src_transform=sT, src_crs=scrs, dst_transform=T, dst_crs=crs,
              resampling=Resampling.nearest)
    return out > 0, cub > 0


_OSM = {}


def _osm_geoms(gj, crs):
    import shapely
    from pyproj import Transformer
    from shapely.geometry import shape
    if (gj, str(crs)) not in _OSM:
        to = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
        gs = []
        for f in json.loads(Path(gj).read_text())["features"]:
            c = (f.get("properties") or {}).get("fclass") or ""
            if c.startswith("wetland") or c == "glacier" or not f.get("geometry"):
                continue
            g = shape(f["geometry"])
            gs.append(shapely.transform(g, lambda xy: np.column_stack(to.transform(xy[:, 0], xy[:, 1]))))
        _OSM[(gj, str(crs))] = gs
    return _OSM[(gj, str(crs))]


def zona_osm(gj, T, crs, forma):
    gs = _osm_geoms(gj, crs)
    return rasterize(gs, out_shape=forma, transform=T, all_touched=False, dtype="uint8").astype(bool) if gs else \
        np.zeros(forma, bool)


def cobertura_caja(caja, T, crs, forma):
    """Fracción de la rejilla (centros de píxel, muestreados) dentro de la caja lon/lat (O, S, E, N)."""
    from pyproj import Transformer
    h, w = forma
    f, c = np.mgrid[0:h:max(h // 200, 1), 0:w:max(w // 200, 1)]
    x, y = T * (c + 0.5, f + 0.5)
    lon, lat = Transformer.from_crs(crs, "EPSG:4326", always_xy=True).transform(x, y)
    o, s, e, n = caja
    return float(((lon >= o) & (lon <= e) & (lat >= s) & (lat <= n)).mean())


# ------------------------------------------------------------------ ganchos, propios

def lejos_fuego(fire, esc, metros=GUARDA_M):
    return ndi.distance_transform_edt(~fire) * esc > metros if fire.any() else np.ones(fire.shape, bool)


def ganchos(zona, guarda=True):
    memo = {}

    def fuera(b):
        if "m" not in memo:
            memo["m"] = zona & lejos_fuego(b["fire"], b["scale_m"]) if guarda else zona.copy()
        return memo["m"]

    return dict(quitar_pixel=lambda b, q: fuera(b), no_cerrar=lambda b: fuera(b))


def union(g1, g2):
    out = {}
    for k in ("quitar_pixel", "quitar_trozo", "no_cerrar"):
        a, b = g1.get(k), g2.get(k)
        out[k] = (lambda *x, a=a, b=b: a(*x) | b(*x)) if a and b else (a or b)
    return {k: v for k, v in out.items() if v is not None}


def identidad():
    return dict(quitar_pixel=lambda b, q: np.zeros_like(q), no_cerrar=lambda b: np.zeros(b["domain"].shape, bool))


# ------------------------------------------------------------------ medir

def perdida(base, m, real):
    acierta = (base & real).sum()
    return round(float((base & real & ~m).sum() / max(acierta, 1) * 100), 4)


def mover(T, crs, dx_m, dy_m):
    """T con la rejilla movida dx_m al este y dy_m al norte (en grados si el CRS es geográfico)."""
    from pyproj import CRS
    if CRS.from_user_input(crs).is_geographic:
        lat = (T * (0, 0))[1]
        return Affine.translation(dx_m / (111320 * math.cos(math.radians(lat))), dy_m / 110540) * T
    return Affine.translation(dx_m, dy_m) * T


def medir(nombre, scene, dets, T, crs, forma, real, fuentes, px_ha, desplazar=True, sumada=True, benef=None):
    fire = np.asarray(dets["active_fire"].mask, bool)
    app = np.asarray(dets["burned_area"].mask, bool)
    t = time.perf_counter()
    f1 = comun.cadena(scene, fire)
    t_f1 = time.perf_counter() - t
    ident = comun.cadena(scene, fire, **identidad())
    real = real & scene.valid if real is not None else None
    r = dict(caso=nombre, forma=list(forma), escala_app=scene.filter_scale_m, px_ha=px_ha,
             f1_igual_app=bool((f1 == app).all()), identidad_cambios=int((ident != f1).sum()),
             f1_ha=round(float(f1.sum() * px_ha), 2), t_f1=round(t_f1, 2),
             real_ha=round(float(real.sum() * px_ha), 2) if real is not None else None, reglas={})
    oe = S.ganchos_orilla_estricta() if sumada else None
    f1e = comun.cadena(scene, fire, **oe) if sumada else None
    near = ~lejos_fuego(fire, scene.filter_scale_m)
    for regla, (tipo, ruta) in fuentes.items():
        leer = zona_gsw if tipo == "gsw" else zona_osm
        t = time.perf_counter()
        z = leer(ruta, T, crs, forma)
        z = z[0] if isinstance(z, tuple) else z
        t_z = time.perf_counter() - t
        t = time.perf_counter()
        m = comun.cadena(scene, fire, **ganchos(z))
        t_r = time.perf_counter() - t
        d = dict(zona_ha=round(float(z.sum() * px_ha), 1), t_zona=round(t_z, 2), t_cadena=round(t_r, 2),
                 quitada_ha=round(float((f1 & ~m).sum() * px_ha), 2), anadida_ha=round(float((m & ~f1).sum() * px_ha), 2))
        if benef is not None:  # el beneficio como el examen: orilla lejos de EMS y agua conocida marcada
            cerca, sobra, conocida = benef["cerca"], benef["sobra"], benef["conocida"]
            d["orilla_lejos_ems_ha"] = [round(float((x & cerca & sobra).sum() * px_ha), 1) for x in (f1, m)]
            d["sobre_agua_conocida_ha"] = [round(float((x & conocida).sum() * px_ha), 1) for x in (f1, m)]
            d["anadida_lejos_ems_ha"] = round(float((m & ~f1 & sobra).sum() * px_ha), 2)
        if real is not None:
            d["perdida_sola"] = perdida(f1, m, real)
            # adversario: el quemado real dentro de la zona y lo que solo protege la guarda del fuego
            d["real_en_zona_ha"] = round(float((real & z).sum() * px_ha), 2)
            d["real_f1_en_zona_ha"] = round(float((real & f1 & z).sum() * px_ha), 2)
            d["real_f1_en_zona_protegido_por_guarda_ha"] = round(float((real & f1 & z & near).sum() * px_ha), 2)
            # adversario: un incendio de ribera (solo el quemado a ≤ 200 m reales de la zona): qué parte se pierde
            px_m = math.sqrt(px_ha * 1e4)
            rib = real & f1 & (ndi.distance_transform_edt(~z) * px_m <= 200 if z.any() else np.zeros_like(z))
            d["ribera200_real_f1_ha"] = round(float(rib.sum() * px_ha), 2)
            d["ribera200_perdida_pct"] = round(float((rib & ~m).sum() / max(rib.sum(), 1) * 100), 2)
            m0 = comun.cadena(scene, fire, **ganchos(z, guarda=False))
            d["perdida_sin_guarda"] = perdida(f1, m0, real)
            if sumada:
                ms = comun.cadena(scene, fire, **union(ganchos(z), oe))
                d["perdida_sumada"] = perdida(f1e, ms, real)
            if desplazar:
                pd = {}
                for et, sx, sy in (DIRS16 if not os.environ.get("VERIF_RAPIDO") else [x for x in DIRS16 if x[0] in ("0", "90", "180", "270")]):
                    for dist in (40,) if et not in ("0", "90", "180", "270") else (20, 40):
                        Tm = mover(T, crs, dist * sx, dist * sy)
                        zm = leer(ruta, Tm, crs, forma)
                        zm = zm[0] if isinstance(zm, tuple) else zm
                        pd[f"{et}@{dist}"] = perdida(f1, comun.cadena(scene, fire, **ganchos(zm)), real)
                peor = max(pd, key=pd.get)
                d["desplazado"] = pd
                d["peor"] = [peor, pd[peor]]
                d["n_cardinal_40"] = {k: pd[f"{k}@40"] for k in ("0", "90", "180", "270")}
                # más allá del criterio: 40 m + 40 m en diagonal (56,6 m), hacia la peor
                a = float(peor.split("@")[0])
                Tm = mover(T, crs, 56.57 * math.sin(math.radians(a)), 56.57 * math.cos(math.radians(a)))
                zm = leer(ruta, Tm, crs, forma)
                zm = zm[0] if isinstance(zm, tuple) else zm
                d["peor_a_56m"] = perdida(f1, comun.cadena(scene, fire, **ganchos(zm)), real)
                if sumada:
                    et, dist = peor.split("@")
                    a = float(et)
                    Tm = mover(T, crs, float(dist) * math.sin(math.radians(a)), float(dist) * math.cos(math.radians(a)))
                    zm = leer(ruta, Tm, crs, forma)
                    zm = zm[0] if isinstance(zm, tuple) else zm
                    d["peor_sumada"] = perdida(f1e, comun.cadena(scene, fire, **union(ganchos(zm), oe)), real)
        r["reglas"][regla] = d
        print(json.dumps({regla: {k: v for k, v in d.items() if k != "desplazado"}}), flush=True)
    return r


# ------------------------------------------------------------------ casos de batería

def escena(carpeta, escala):
    ext = "jpg" if (carpeta / "swir.jpg").exists() else "png"
    scene = comun.load([comun.InputFile(q.name, q.read_bytes()) for q in (carpeta / f"true_color.{ext}",
                                                                           carpeta / f"swir.{ext}")], escala)
    dets = {}
    for d in comun.REGISTRY:
        dets[d.kind] = comun.check_requirements(d, scene) or d.detect(scene, comun.DetectionContext(detections=dict(dets)))
    return scene, dets


def caso_bateria(bateria, cid, esc, carpeta=None):
    escala = None if esc == "sin" else float(esc)
    cache = CACHE / bateria / f"{cid.replace('/', '__').replace(':', '_')}@{esc if esc == 'sin' else int(float(esc))}.npz"
    z = dict(np.load(cache, allow_pickle=False))
    json_caso = None
    if bateria == "oficial":
        b = json.loads((P / "r32-agua-externa/formato-oficial/casos.json").read_text())
        json_caso = next(c for c in b["casos"] if c["id"] == cid)
        carpeta, sitio = REPO / json_caso["carpeta"], json_caso["sitio"]
    else:
        carpeta, sitio = Path(carpeta) if carpeta else None, None
    if carpeta is None:
        raise SystemExit("falta la carpeta del caso")
    T, crs, forma = Affine(*z["T"].tolist()), str(z["crs"]), tuple(int(x) for x in z["forma"])
    scene, dets = escena(carpeta, escala)
    real = z["real"]
    extra = {}
    if json_caso:  # la referencia, rasterizada aquí (regla del centro) y comparada con la de la caché
        from pyproj import Transformer
        import shapely
        from shapely.geometry import shape
        gj = json.loads((REPO / json_caso["referencia"]).read_text())
        feats = gj["features"] if "features" in gj else [gj]
        to = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
        gs = [shapely.transform(shape(f["geometry"]), lambda xy: np.column_stack(to.transform(xy[:, 0], xy[:, 1])))
              for f in feats if f.get("geometry")]
        mio = rasterize(gs, out_shape=forma, transform=T, dtype="uint8").astype(bool) & scene.valid
        extra["referencia_mia_vs_cache_px_distintos"] = int((mio != real).sum())
        real = mio
    return carpeta, sitio, scene, dets, T, crs, forma, real, extra


def main():
    orden = sys.argv[1]
    SALIDA.mkdir(exist_ok=True)
    if orden == "caso":
        bateria, cid, esc, sitio = sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5]
        carpeta, _, scene, dets, T, crs, forma, real, extra = caso_bateria(bateria, cid, esc, (sys.argv[6:] or [None])[0])
        fu = Path(sitio) if Path(sitio).is_absolute() else FUENTES / sitio  # absoluta: fuentes bajadas aquí
        fuentes = {"gsw_quitar": ("gsw", fu / "gsw_max_extent.tif"), "osm_quitar": ("osm", fu / "osm.geojson")}
        caja = json.loads((fu / "globales.json").read_text())["caja"]
        extra["cobertura_fuente"] = cobertura_caja(caja, T, crs, forma)
        px_ha = abs(T.determinant) / 1e4
        r = medir(f"{bateria}:{cid}@{esc}", scene, dets, T, crs, forma, real, fuentes, px_ha)
        r.update(extra)
        # comprobación cruzada: la zona del código congelado (fg.mascara, sitio=None) frente a la mía
        sys.path.insert(0, str(P / "r32-agua-externa/fuentes-globales"))
        import fuentes_globales as fg
        for regla, (tipo, ruta) in fuentes.items():
            mia = zona_gsw(ruta, T, crs, forma)[0] if tipo == "gsw" else zona_osm(ruta, T, crs, forma)
            congelada = np.asarray(fg.mascara("gsw_max_extent" if tipo == "gsw" else "osm", crs, T, forma), bool)
            r["reglas"][regla]["zona_congelada_vs_mia_px_distintos"] = int((mia != congelada).sum())
            r["reglas"][regla]["sitio_congelado"] = fg._sitio_para("gsw_max_extent" if tipo == "gsw" else "osm", crs, T, forma)
        nombre = f"{bateria}__{cid.replace('/', '__').replace(':', '_')}@{esc}{'-huella' if Path(sitio).is_absolute() else ''}.json"
    elif orden == "oficial":
        par, esc = sys.argv[2], sys.argv[3]
        sys.path.insert(0, str(P / "r32-agua-externa/examen"))
        import examen as E
        reg = E.registro(par)
        T, crs, forma = Affine(*reg["transform"]), reg["crs"], tuple(reg["forma"])
        scene, dets, _, _ = E.escena(par, None if esc == "sin" else reg["px_m"])
        capas = EXT / f"r32-agua/examen/avance-r32/{par}/capas.npz"
        capas = capas if capas.exists() else E.datos(par) / "capas.npz"
        cz = np.load(capas)
        real = cz["real"]
        samp = (reg.get("px_m_y", reg["px_m"]), reg.get("px_m_x", reg["px_m"]))
        conocida = cz["wc80"] | cz["gsw"]  # el agua «conocida» del examen: WorldCover 80 ∪ GSW > 0
        benef = dict(conocida=conocida, cerca=ndi.distance_transform_edt(~conocida, sampling=samp) <= 60,
                     sobra=ndi.distance_transform_edt(~cz["conocido"], sampling=samp) > 100)
        fu = EXT / f"r32-agua/examen/avance-r32/fuentes/{par}"
        fuentes = {"gsw_quitar": ("gsw", fu / "gsw_max_extent.tif"), "osm_quitar": ("osm", fu / "osm.geojson")}
        px_ha = reg["px_m"] ** 2 / 1e4
        r = medir(f"oficial-par:{par}@{esc}", scene, dets, T, crs, forma, real, fuentes, px_ha,
                  sumada=(sys.argv[4:] != ["sin-oe"]), benef=benef)
        # las fuentes comunes (fuentes/oficial-*) y la huella del registro
        r["cobertura_fuentes_comunes"] = {d.name: cobertura_caja(json.loads((d / "globales.json").read_text())["caja"], T, crs, forma)
                                          for d in FUENTES.glob("oficial-*") if (d / "globales.json").exists()}
        r["cobertura_fuente_avance"] = cobertura_caja(json.loads((fu / "globales.json").read_text())["caja"], T, crs, forma)
        nombre = f"oficial-par__{par}@{esc}.json"
    else:
        raise SystemExit(__doc__)
    (SALIDA / nombre).write_text(json.dumps(r, indent=1, ensure_ascii=False))
    print("guardado", SALIDA / nombre)


if __name__ == "__main__":
    main()
