"""R33 verificación adversaria: recalcula con código propio, sin el arnés de R32, lo que hacen las reglas congeladas
de SAM 2 (`sam2-agua-oscura`, la recomendada, y su control `sam2-agua`) y comprueba la regla identidad.

Qué es propio y qué no:
- propio: la zona (agua de SAM ∩ B12 < 0,05), los tres pasos de orilla_estricta con esa zona, la regla por trozo,
  las cifras (pérdida, quitado, orilla), la rejilla y la referencia de «lagos» y «oficial» (el GeoJSON rasterizado
  aquí, regla del centro) y la orilla medida solo con la SCL;
- del sistema medido: SAM 2 (`modelos/inferir._correr`, el modelo bajo prueba, sin caché: se infiere otra vez) y la
  cadena de F1 con ganchos de R17 (`comun.cadena`, la que fija el criterio). Su identidad se comprueba: sin ganchos
  da la máscara de la app, y con una zona vacía, 0 cambios;
- leído de la caché del arnés (data/external/r32-agua/cache/): la verdad de madrid, r16, nubladas y sierra (`real`,
  `sobra`, `cerca__*`), y la de todas para comparar.

Uso (MINIPC, desde backend/; el venv de R33 trae torch y transformers):
    V=../data/external/r33-vision/venv/bin/python
    $V ../research/prototipos/r33-vision-agua/verificacion/verif.py casos [--solo N ...] [--hilos 4] \
        > ../research/prototipos/r33-vision-agua/verificacion/resultados/recalculo.jsonl
    $V .../verif.py romper <bateria> <id> <escala|sin> <perturbación> [...]     (ver romper.py)
    $V .../verif.py prueba          (comprobaciones con assert de los pasos propios)
"""
import argparse
import hashlib
import json
import math
import os
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from scipy import ndimage as ndi

AQUI = Path(__file__).resolve().parent
P = AQUI.parents[1]  # research/prototipos
REPO = P.parents[1]
EXT = REPO / "data/external"
sys.path[:0] = [str(REPO / "backend/src"), str(P / "r17-orillas"), str(P / "r31-nubes-estrictas"),
                str(P / "r33-vision-agua/modelos")]
import comun  # noqa: E402  R17: la cadena con ganchos (la del criterio)
import inferir as I  # noqa: E402  R33: SAM 2, el modelo bajo prueba
import reglas_estrictas as S  # noqa: E402  R31: orilla_estricta (la base «sumada»)
from wildfire.inputs import InputFile, load  # noqa: E402

LADO = 1288  # el de la regla congelada (CONGELADAS.md)
OSCURA_B12 = 0.05
CACHE_ARNES = EXT / "r32-agua/cache"
MASCARAS_CONGELADAS = EXT / "r33-vision/mascaras/reglas"
JSON_BAT = {"lagos": P / "r32-agua-externa/bateria/bateria.json",
            "oficial": P / "r32-agua-externa/formato-oficial/casos.json"}

# Los casos que se recalculan: los peores de cada batería (sam2-agua-oscura y el control) y uno de cada formato.
CASOS = [
    ("lagos", "odelouca-2018/2018-08-18/oficial-10m", 10.0),  # el peor de «lagos» (0,115 %)
    ("lagos", "touvedo-2025/2025-08-06/png-lineal", 20.0),  # render supuesto; el peor del control (0,374 %)
    ("oficial", "aragon-2026/2026-07-18/oficial-10m", 10.0),  # el peor de «oficial» (0,367 %)
    ("madrid", "puentes-viejas-2026/2026-07-21/cb-por-defecto-60m", 60.0),  # el peor de Madrid (0,125 %)
    ("nubladas", "2026-08-20_S2C/png-lineal", 20.0),  # el peor de nubladas (0,112 %)
    ("sierra", "26jul/png-lineal", 20.0),  # diseño: el control falla (2,219 %) y la oscura no (0,059 %)
    ("r16", "varnavas-2024:evento/png-lineal", 20.0),  # el peor de r16 (0,021 %)
    ("lagos", "sil-a-rua-2025/2025-09-05/cb-por-defecto", None),  # sin escala; donde orilla_estricta pierde
]


# ------------------------------------------------------------------ dónde está cada caso (sin el arnés)

def _par(carpeta):
    """(true color, swir) de una carpeta de caso o de un par oficial (nombres de Copernicus Browser)."""
    carpeta = Path(carpeta)
    for ext in ("jpg", "png"):
        if (carpeta / f"swir.{ext}").exists():
            return carpeta / f"true_color.{ext}", carpeta / f"swir.{ext}"
    tc = next(q for q in carpeta.iterdir() if "True_color" in q.name)
    sw = next(q for q in carpeta.iterdir() if "SWIR" in q.name)
    return tc, sw


def carpeta_de(bateria, cid):
    """(carpeta, entrada del JSON o None) de un caso."""
    if bateria in JSON_BAT:
        c = next(c for c in json.loads(JSON_BAT[bateria].read_text())["casos"] if c["id"] == cid)
        return REPO / c["carpeta"], c
    if bateria == "madrid":
        inc, fecha, formato = cid.split("/")
        return EXT / "r25-madrid" / inc / "casos" / fecha / formato, None
    if bateria == "nubladas":
        return EXT / "r30-guarda-nubes/casos" / cid, None
    if bateria == "sierra":
        fecha, formato = cid.split("/")
        entrada = {v: k for k, v in comun.ENTRADAS.items()}[formato]
        c = comun.carpeta(fecha, entrada)
        if not (c / "caso.json").exists():
            c = CACHE_ARNES / "r17-casos" / comun.ESCENAS[fecha][1].name / formato
        return c, None
    if bateria == "r16":
        sys.path.insert(0, str(P / "r16-generalizacion"))
        import incendios as inc  # R16
        fid, resto = cid.split(":")
        dia, formato = resto.split("/")
        f = next(x for x in inc.INCENDIOS if x["id"] == fid)
        return inc.casos(f, dia) / formato, None
    if bateria == "reto":
        return REPO / "data/reto" / cid, None
    raise ValueError(bateria)


def cache_arnes(bateria, cid, escala):
    f = CACHE_ARNES / bateria / f"{cid.replace('/', '__').replace(':', '_')}@{'sin' if escala is None else int(escala)}.npz"
    return dict(np.load(f, allow_pickle=False)) if f.exists() else None


# ------------------------------------------------------------------ la escena, F1 y SAM 2

def escena(carpeta, escala, tc=None, sw=None):
    """(scene, dets) como la app: el par leído con wildfire.inputs.load y los detectores en el orden del registro."""
    if tc is None:
        tc, sw = _par(carpeta)
    scene = load([InputFile(Path(q).name, Path(q).read_bytes()) for q in (tc, sw)], escala)
    dets = {}
    for d in comun.REGISTRY:
        dets[d.kind] = comun.check_requirements(d, scene) or d.detect(scene, comun.DetectionContext(detections=dict(dets)))
    return scene, dets


def rgb8_de(tc, forma):
    from PIL import Image
    with Image.open(tc) as im:
        im = im.convert("RGB")
        if im.size != (forma[1], forma[0]):
            im = im.resize((forma[1], forma[0]), Image.BILINEAR)
        return np.asarray(im)


def sam2_agua(scene, tc, hilos):
    """El agua de SAM 2 como la regla congelada (inferir._correr, lado ≤ 1288), sin caché. → (agua, info)."""
    b = {k: np.asarray(v, np.float32) for k, v in scene.bands.items()}
    valid = np.asarray(scene.valid)
    r = I._correr("sam2", b, valid, rgb8_de(tc, valid.shape), LADO, True, hilos)
    return r["agua"], dict(segundos=r["segundos"], factor=r["factor"], masas=len(r["extra"]["sam2"]))


def clave_congelada(carpeta, forma):
    """La clave de la máscara que guardó la regla congelada (candidatas._clave), para comparar."""
    carpeta = Path(carpeta).resolve()
    par = I._par(carpeta)
    firma = [str(carpeta), list(forma), LADO] + [[q.name, q.stat().st_size, q.stat().st_mtime_ns] for q in par]
    return hashlib.sha1(json.dumps(firma).encode()).hexdigest()[:20]


def mascara_congelada(carpeta, forma):
    try:
        f = MASCARAS_CONGELADAS / f"{clave_congelada(carpeta, forma)}.npz"
    except (StopIteration, FileNotFoundError):
        return None
    if not f.exists():
        return None
    z = np.load(f)
    return np.unpackbits(z["agua"])[:forma[0] * forma[1]].reshape(forma).astype(bool)


# ------------------------------------------------------------------ la regla, con código propio

def pasos_zona(zona, b):
    """Los tres pasos de orilla_estricta con `zona` como agua (CONGELADAS.md, «Pasos de la zona»):
    franja de 60 m: fuera si B8A + B12 < 0,25 o B04 > 0,15; trozos sin fuego con ≥ la mitad en la franja de 40 m;
    el cierre no añade en la franja de 40 m ni en la zona; todo a > 500 m del fuego activo. Metros en la escala de los
    filtros de la app (b["scale_m"]). → (quitar, franja_trozo, no_cerrar)."""
    vacio = np.zeros(zona.shape, bool)
    if not zona.any():
        return vacio, vacio, vacio
    esc = b["scale_m"]
    d = ndi.distance_transform_edt(~zona)

    def franja(m):
        r = round(m / esc)
        return (~zona & (d <= r)) if r >= 1 else vacio

    fuego = b["fire"]
    lejos = (ndi.distance_transform_edt(~fuego) * esc > 500.0) if fuego.any() else ~vacio
    quitar = franja(60.0) & lejos & ((b["B8A"] + b["B12"] < 0.25) | (b["B04"] > 0.15))
    return quitar, franja(40.0) & lejos, (franja(40.0) | zona) & lejos


def ganchos_propios(zona):
    memo = {}

    def p(b):
        if "p" not in memo:
            memo["p"] = pasos_zona(zona, b)
        return memo["p"]

    def trozo(comps, b):
        en = p(b)[1].ravel()[comps.pixels]  # por píxel quemado: ¿en la franja de 40 m?
        dentro = np.bincount(comps.label[en], minlength=comps.sizes.size)
        return ~comps.on_fire & (dentro >= 0.5 * comps.sizes)

    return dict(quitar_pixel=lambda b, q: p(b)[0], quitar_trozo=trozo, no_cerrar=lambda b: p(b)[2])


def unir(g1, g2):
    return {k: (lambda *a, f=g1[k], g=g2[k]: f(*a) | g(*a)) for k in g1}


def aplicar(scene, fuego, zona, sumada, supuesto):
    g = ganchos_propios(zona)
    if sumada and not supuesto:  # Orilla_estricta no actúa con render supuesto
        g = unir(g, S.ganchos_orilla_estricta())
    return comun.cadena(scene, fuego, **g)


# ------------------------------------------------------------------ la verdad propia de «lagos» y «oficial»

def rejilla_de_bandas(bandas_tif, forma):
    import rasterio
    from rasterio.transform import Affine
    with rasterio.open(bandas_tif) as s:
        return s.transform * Affine.scale(s.width / forma[1], s.height / forma[0]), s.crs


def dist_m(m, T):
    if not m.any():
        return np.full(m.shape, np.inf)
    return ndi.distance_transform_edt(~m, sampling=(math.hypot(T.b, T.e), math.hypot(T.a, T.d)))


def referencia_propia(ruta, T, crs, forma):
    from rasterio.features import rasterize
    from rasterio.warp import transform_geom
    gj = json.loads(Path(ruta).read_text())
    feats = gj["features"] if "features" in gj else [gj]
    geoms = [transform_geom("EPSG:4326", crs, f["geometry"]) for f in feats if f.get("geometry")]
    return rasterize([(g, 1) for g in geoms], out_shape=forma, transform=T, fill=0, all_touched=False).astype(bool)


def scl_agua_cerca(bandas_tif, T, crs, forma):
    """A ≤ 60 m del agua de la SCL (clase 6), llevada a la rejilla con el máximo."""
    import rasterio
    from rasterio.warp import Resampling, reproject
    with rasterio.open(bandas_tif) as s:
        i = list(s.descriptions).index("SCL") + 1 if "SCL" in s.descriptions else s.count
        agua = (s.read(i) == 6).astype(np.uint8)
        out = np.zeros(forma, np.uint8)
        reproject(agua, out, src_transform=s.transform, src_crs=s.crs, dst_transform=T, dst_crs=crs,
                  resampling=Resampling.max)
    return dist_m(out > 0, T) <= 60.0


# ------------------------------------------------------------------ las cifras

def cifras(base, m, real, sobra, cerca, px_ha):
    q = base & ~m
    r = dict(quitada_ha=q.sum() * px_ha, anadida_ha=(m & ~base).sum() * px_ha,
             orilla_quitada_ha=(q & sobra & cerca).sum() * px_ha if cerca is not None else None)
    if real is not None:
        r["real_perdido_ha"] = (q & real).sum() * px_ha
        r["perdida_pct"] = (q & real).sum() / max((base & real).sum(), 1) * 100
    return {k: (None if v is None else round(float(v), 3)) for k, v in r.items()}


def filas_de(path, bateria, cid, escala, candidatas=("sam2-agua-oscura", "sam2-agua")):
    """Las filas del JSONL de R33 para comparar."""
    esc = "sin" if escala is None else escala
    out = {}
    for r in path:
        if not r.exists():
            continue
        for x in r.open():
            f = json.loads(x)
            if (f.get("bateria") == bateria and f.get("caso") == cid and f.get("escala") == esc
                    and f.get("candidata") in candidatas and "error" not in f):
                out[(f["candidata"], f["modo"])] = f
    return out


def resultados_r33(bateria):
    R = P / "r33-vision-agua/reglas/resultados"
    if bateria == "lagos":
        return [R / "lagos-sam2.jsonl"]
    return [R / f"{bateria}-oscura.jsonl", R / f"{bateria}.jsonl"]


def recalcular(bateria, cid, escala, hilos=4):
    t0 = time.perf_counter()
    carpeta, entrada = carpeta_de(bateria, cid)
    tc, sw = _par(carpeta)
    scene, dets = escena(carpeta, escala)
    f1, fuego = dets["burned_area"].mask, dets["active_fire"].mask
    forma = f1.shape
    supuesto = bool(scene.true_color_render_assumed or scene.swir_render_assumed)
    z = cache_arnes(bateria, cid, escala)
    out = dict(bateria=bateria, caso=cid, escala=escala or "sin", forma=list(forma), render_supuesto=supuesto,
               filter_scale_m=scene.filter_scale_m)
    # la identidad
    sin_ganchos = comun.cadena(scene, fuego)
    vacia = aplicar(scene, fuego, np.zeros(forma, bool), False, supuesto)
    out["identidad"] = dict(cadena_sin_ganchos_vs_app_px=int((sin_ganchos ^ f1).sum()),
                            zona_vacia_vs_app_px=int((vacia ^ f1).sum()),
                            f1_vs_cache_arnes_px=None if z is None else int((z["f1"] ^ f1).sum()),
                            fuego_vs_cache_arnes_px=None if z is None else int((z["fuego"] ^ fuego).sum()))
    # la verdad: propia en «lagos» y «oficial»; de la caché del arnés en el resto
    if entrada is not None:
        T, crs = rejilla_de_bandas(REPO / entrada["bandas"], forma)
        real = referencia_propia(REPO / entrada["referencia"], T, crs, forma) & scene.valid if entrada.get("referencia") else None
        sobra = scene.valid & (dist_m(real, T) > 100.0) if real is not None else scene.valid.copy()
        cerca_scl = scl_agua_cerca(REPO / entrada["bandas"], T, crs, forma)
        px_ha = abs(T.determinant) / 1e4
        if z is not None:
            out["verdad_vs_cache_arnes"] = dict(
                real_px_propio=int(real.sum()) if real is not None else None,
                real_px_arnes=int(z["real"].sum()) if "real" in z else None,
                real_xor_px=int((real ^ z["real"]).sum()) if real is not None and "real" in z else None,
                sobra_xor_px=int((sobra ^ z["sobra"]).sum()),
                cerca_scl_xor_px=int((cerca_scl ^ z["cerca__scl"]).sum()) if "cerca__scl" in z else None,
                T_igual=bool(np.allclose(np.array(T[:6]), z["T"], atol=1e-6)))
    else:
        from rasterio.transform import Affine
        T = Affine(*z["T"].tolist())
        real, sobra = z.get("real"), z["sobra"]
        cerca_scl = z.get("cerca__scl")
        px_ha = abs(T.determinant) / 1e4
    cerca_todas = None
    if z is not None:
        cs = [z[k] for k in z if k.startswith("cerca__")]
        cerca_todas = np.logical_or.reduce(cs) if cs else np.zeros(forma, bool)
    # SAM 2, otra vez, y la máscara que guardó la regla congelada
    agua, info = sam2_agua(scene, tc, hilos)
    cong = mascara_congelada(carpeta, forma)
    out["sam2"] = dict(info, agua_px=int(agua.sum()),
                       vs_congelada_xor_px=None if cong is None else int((agua ^ cong).sum()),
                       congelada_px=None if cong is None else int(cong.sum()))
    b12 = np.asarray(scene.bands["B12"], np.float32)
    zonas = {"sam2-agua-oscura": agua & (b12 < OSCURA_B12), "sam2-agua": agua}
    f1e = f1 if supuesto else comun.cadena(scene, fuego, **S.ganchos_orilla_estricta())
    if z is not None:
        out["identidad"]["f1e_vs_cache_arnes_px"] = int((z["f1e"] ^ f1e).sum())
    previas = filas_de(resultados_r33(bateria), bateria, cid, escala)
    out["filas"] = []
    for nombre, zona in zonas.items():
        for modo, base in (("sola", f1), ("sumada", f1e)):
            m = aplicar(scene, fuego, zona, modo == "sumada", supuesto)
            mio = cifras(base, m, real, sobra, cerca_todas, px_ha)
            mio["orilla_scl_ha"] = round(float((base & ~m & sobra & cerca_scl).sum() * px_ha), 3) if cerca_scl is not None else None
            mio["zona_ha"] = round(float(zona.sum() * px_ha), 3)
            r33 = previas.get((nombre, modo), {})
            out["filas"].append(dict(candidata=nombre, modo=modo, mio=mio, r33={k: r33.get(k) for k in (
                "quitada_ha", "anadida_ha", "orilla_quitada_ha", "real_perdido_ha", "perdida_pct", "zona_ha")} | {
                "orilla_scl_ha": (r33.get("orilla_por_fuente") or {}).get("scl")}))
    out["segundos"] = round(time.perf_counter() - t0, 1)
    return out


# ------------------------------------------------------------------ diagnóstico: ¿qué quita que no es orilla ni quemado?

def diag(bateria, cid, escala, hilos=4):
    """De lo que quita sam2-agua-oscura (sola): cuánto es orilla, quemado de referencia y «resto» (ni lo uno ni lo
    otro: a ≤ 100 m de la referencia sin estar en ella, o lejos del agua de toda fuente), y cuánto de la zona está a
    > 60 m del agua de la SCL (es decir, no es agua para la SCL)."""
    from rasterio.transform import Affine
    carpeta, _ = carpeta_de(bateria, cid)
    tc, _ = _par(carpeta)
    scene, dets = escena(carpeta, escala)
    f1, fuego = dets["burned_area"].mask, dets["active_fire"].mask
    z = cache_arnes(bateria, cid, escala)
    T = Affine(*z["T"].tolist())
    px_ha = abs(T.determinant) / 1e4
    cerca = np.logical_or.reduce([z[k] for k in z if k.startswith("cerca__")])
    real, sobra = z.get("real"), z["sobra"]
    agua = mascara_congelada(carpeta, f1.shape)
    if agua is None:
        agua = sam2_agua(scene, tc, hilos)[0]
    b12 = np.asarray(scene.bands["B12"], np.float32)
    zona = agua & (b12 < OSCURA_B12)
    m = aplicar(scene, fuego, zona, False, False)
    q = f1 & ~m
    ha = lambda x: round(float(x.sum() * px_ha), 2)  # noqa: E731
    resto = q & ~(sobra & cerca) & ~(real if real is not None else False)
    d_zona = ndi.distance_transform_edt(~zona) if zona.any() else np.full(zona.shape, np.inf)
    zscl = z.get("cerca__scl")
    fuera = zona & ~zscl if zscl is not None else np.zeros_like(zona)  # la zona que la SCL no ve como agua (> 60 m)
    b = {k: np.asarray(scene.bands[k], np.float32) for k in ("B03", "B8A", "B12")}
    ndwi = (b["B03"] - b["B8A"]) / np.maximum(b["B03"] + b["B8A"], 1e-6)
    zona_fuera = dict(ha=ha(fuera), en_referencia_ha=ha(fuera & real) if real is not None else None,
                      en_f1_o_a_1px=ha(fuera & ndi.binary_dilation(f1)),
                      b12_mediana=round(float(np.median(b["B12"][fuera])), 3) if fuera.any() else None,
                      ndwi_mediana=round(float(np.median(ndwi[fuera])), 3) if fuera.any() else None)
    return dict(bateria=bateria, caso=cid, escala=escala or "sin", zona_fuera_del_agua_scl=zona_fuera,
                quitada_ha=ha(q), orilla_ha=ha(q & sobra & cerca),
                real_ha=ha(q & real) if real is not None else None, resto_ha=ha(resto),
                resto_a_100m_de_la_referencia_ha=ha(resto & ~sobra), resto_lejos_de_toda_agua_ha=ha(resto & ~cerca),
                zona_ha=ha(zona), zona_lejos_del_agua_scl_ha=ha(zona & ~zscl) if zscl is not None else None,
                zona_en_f1_ha=ha(zona & f1), quitada_a_px_de_la_zona={str(k): ha(q & (d_zona > k - 1) & (d_zona <= k))
                                                                      for k in (1, 2, 3, 5, 10)},
                quitada_a_mas_de_10px_ha=ha(q & (d_zona > 10)))


# ------------------------------------------------------------------ un modelo de la etapa 1 (p. ej. ml4floods-bgriswirs)

def modelo_caso(modelo, bateria, cid, escala, hilos=4):
    """La zona = el agua del modelo (inferir.inferir, lado ≤ 1288, como modelos/candidatas.py) con la regla y las
    cifras propias; la verdad, de la caché del arnés. Compara con modelos/resultados/arnes-<bateria>.jsonl."""
    from rasterio.transform import Affine
    carpeta, _ = carpeta_de(bateria, cid)
    scene, dets = escena(carpeta, escala)
    f1, fuego = dets["burned_area"].mask, dets["active_fire"].mask
    supuesto = bool(scene.true_color_render_assumed or scene.swir_render_assumed)
    z = cache_arnes(bateria, cid, escala)
    T = Affine(*z["T"].tolist())
    px_ha = abs(T.determinant) / 1e4
    cerca = np.logical_or.reduce([z[k] for k in z if k.startswith("cerca__")])
    r = I.inferir(modelo, carpeta, lado_max=LADO, hilos=hilos)
    m = aplicar(scene, fuego, r["agua"], False, supuesto)
    previa = None
    for x in (P / f"r33-vision-agua/modelos/resultados/arnes-{bateria}.jsonl").open():
        f = json.loads(x)
        if (f.get("caso"), f.get("escala"), f.get("candidata"), f.get("modo")) == (cid, escala or "sin", modelo, "sola"):
            previa = {k: f.get(k) for k in ("quitada_ha", "orilla_quitada_ha", "real_perdido_ha", "perdida_pct", "zona_ha")}
    mio = cifras(f1, m, z.get("real"), z["sobra"], cerca, px_ha)
    mio["zona_ha"] = round(float(r["agua"].sum() * px_ha), 3)
    return dict(modelo=modelo, bateria=bateria, caso=cid, escala=escala or "sin", segundos=r["segundos"],
                mapeo=r["mapeo"], mio=mio, r33=previa)


# ------------------------------------------------------------------ el clasificador v2 (clasif_trozo_estricto)

CASOS_CLASIF = [
    ("nubladas", "2026-08-23_S2C/cb-por-defecto-60m", 60.0),  # el peor fuera de muestra (0,839 %)
    ("madrid", "vegas-de-matute-2026/2026-08-13/cb-por-defecto-60m", 60.0),  # 0,74 %
    ("r16", "aragon-2026:evento/cb-por-defecto-60m", 60.0),  # 0,535 % (r16 fue su diseño)
    ("oficial", "aragon-2026/2026-07-18/cb-por-defecto-jpg", 20.0),  # 0,269 %
    ("lagos", "odelouca-2018/2018-08-18/cb-por-defecto", 20.0),  # el peor de «lagos» (0,057 %)
    ("sierra", "2ago/cb-por-defecto-60m", 60.0),  # diseño (0,605 %)
]


def clasif_caso(bateria, cid, escala):
    """clasif_trozo_estricto (congelado, `candidatas_v2`) con la cadena y las cifras propias; la verdad, de la caché del
    arnés (en «lagos» y «oficial» coincide píxel a píxel con la propia: recalculo.jsonl). También mira si la
    predicción cambia con 1 u 8 hilos de OpenMP (threadpoolctl)."""
    sys.path.insert(0, str(P / "r33-vision-agua/clasificador"))
    import candidatas_v2 as C2
    from rasterio.transform import Affine
    from threadpoolctl import threadpool_limits
    carpeta, _ = carpeta_de(bateria, cid)
    scene, dets = escena(carpeta, escala)
    f1, fuego = dets["burned_area"].mask, dets["active_fire"].mask
    supuesto = bool(scene.true_color_render_assumed or scene.swir_render_assumed)
    z = cache_arnes(bateria, cid, escala)
    T = Affine(*z["T"].tolist())
    px_ha = abs(T.determinant) / 1e4
    cerca = np.logical_or.reduce([z[k] for k in z if k.startswith("cerca__")])
    f1e = f1 if supuesto else comun.cadena(scene, fuego, **S.ganchos_orilla_estricta())
    out = dict(bateria=bateria, caso=cid, escala=escala or "sin", render_supuesto=supuesto,
               f1_vs_cache_arnes_px=int((z["f1"] ^ f1).sum()), filas=[])
    ruta = (P / "r33-vision-agua/reglas/resultados/lagos-clasif-v2.jsonl" if bateria == "lagos"
            else P / f"r33-vision-agua/clasificador/resultados/v2-{bateria}.jsonl")
    previas = {}
    for x in ruta.open():
        r = json.loads(x)
        if r.get("caso") == cid and r.get("escala") == (escala or "sin") and r.get("candidata") == "clasif_trozo_estricto":
            previas[r["modo"]] = {k: r.get(k) for k in ("quitada_ha", "orilla_quitada_ha", "real_perdido_ha", "perdida_pct")}
    for modo, base in (("sola", f1), ("sumada", f1e)):
        g = C2._fabrica("umbral_estricto")(None)
        if modo == "sumada" and not supuesto:
            g = unir(g, S.ganchos_orilla_estricta())
        t = time.perf_counter()
        m = comun.cadena(scene, fuego, **g)
        mio = cifras(base, m, z.get("real"), z["sobra"], cerca, px_ha)
        mio["segundos"] = round(time.perf_counter() - t, 1)
        out["filas"].append(dict(modo=modo, mio=mio, r33=previas.get(modo)))
    # ¿depende de los hilos? La máscara «orilla o vaso» del modelo con 1 y con 8 hilos
    _, _, b = comun.cadena(scene, fuego, devolver_etapas=True)
    par = C2.v1.parametros()
    q = b["domain"] & (b["nbr"] < comun.THRESHOLD) & ((b["B8A"] + b["B12"]) >= comun.ba.UNDEFINED_SUM)
    mascaras = {}
    for h in (1, 8):
        with threadpool_limits(h):
            mascaras[h] = C2.v1.mascara_vaso(b, q, par["umbral_estricto"])
    out["hilos_1_vs_8_xor_px"] = int((mascaras[1] ^ mascaras[8]).sum())
    out["mascara_px"] = int(mascaras[1].sum())
    return out


# ------------------------------------------------------------------ los pares oficiales (solo lo congelado)

EXAMEN = P / "r32-agua-externa/examen"


def oficial(par, esc, hilos=4):
    """Un par de data/reto con la regla congelada, sin escala o con la del registro del examen: las semillas, el agua
    y la zona de SAM 2, lo que quita (sola y sumada) y a qué distancia de la zona está lo que F1 marca junto a ella.
    Solo mide lo congelado; no elige ni ajusta nada (la regla de data/reto)."""
    reg = json.loads((EXAMEN / par / "registro.json").read_text())
    px_ha = reg["px_m_x"] * reg["px_m_y"] / 1e4
    escala = None if esc == "sin" else reg["px_m"]
    carpeta = REPO / "data/reto" / par
    tc, _ = _par(carpeta)
    scene, dets = escena(carpeta, escala)
    f1, fuego = dets["burned_area"].mask, dets["active_fire"].mask
    supuesto = bool(scene.true_color_render_assumed or scene.swir_render_assumed)
    b = {k: np.asarray(v, np.float32) for k, v in scene.bands.items()}
    valid = np.asarray(scene.valid)
    f = I._factor(valid.shape, LADO)
    sem = I.semillas_agua(b, valid, f)
    lab, n = ndi.label(sem)
    tam = np.sort(np.bincount(lab.ravel())[1:])[::-1] if n else np.array([], int)
    agua, info = sam2_agua(scene, tc, hilos)
    zona = agua & (b["B12"] < OSCURA_B12)
    f1e = f1 if supuesto else comun.cadena(scene, fuego, **S.ganchos_orilla_estricta())
    d = ndi.distance_transform_edt(~zona) if zona.any() else np.full(zona.shape, np.inf)
    cerca = f1 & ~zona & (d <= 10)
    hist = {str(k): int(((d[cerca] > k - 1) & (d[cerca] <= k)).sum()) for k in range(1, 11)}
    filas = {}
    previas = {}
    ruta = EXAMEN / f"final-{par}-{esc}.jsonl"
    for x in ruta.open():
        r = json.loads(x)
        if r.get("candidata") == "sam2-agua-oscura":
            previas[r["modo"]] = dict(quitada_ha=r["quitada_ha"], zona_ha=r.get("zona_ha"), masas=r["sam2"]["masas"])
    for modo, base in (("sola", f1), ("sumada", f1e)):
        m = aplicar(scene, fuego, zona, modo == "sumada", supuesto)
        filas[modo] = dict(mio=dict(quitada_ha=round(float((base & ~m).sum() * px_ha), 2),
                                    anadida_ha=round(float((m & ~base).sum() * px_ha), 2),
                                    zona_ha=round(float(zona.sum() * px_ha), 2), masas=info["masas"]),
                           examen=previas.get(modo))
    return dict(par=par, escala=esc, filter_scale_m=scene.filter_scale_m, render_supuesto=supuesto, factor=f,
                semillas_px_reducidos=int(sem.sum()), semillas_masas=int(n), semillas_mayores_px=tam[:12].tolist(),
                sam2=info, agua_px=int(agua.sum()), zona_px=int(zona.sum()), f1_px=int(f1.sum()),
                f1_a_10px_de_la_zona_por_distancia_px=hist, franja60_px=round(60 / scene.filter_scale_m),
                filas=filas)


# ------------------------------------------------------------------ prueba

def prueba():
    """Los pasos propios en un caso sintético: lo de la franja sale, lo de lejos se queda, el fuego protege."""
    n = 60
    zona = np.zeros((n, n), bool)
    zona[:, :10] = True
    fuego = np.zeros((n, n), bool)
    b = dict(scale_m=20.0, fire=fuego, B8A=np.full((n, n), 0.05, np.float32), B12=np.full((n, n), 0.05, np.float32),
             B04=np.full((n, n), 0.05, np.float32))
    quitar, ftrozo, nocerrar = pasos_zona(zona, b)
    assert quitar[:, 10:13].all() and not quitar[:, 14:].any() and not quitar[:, :10].any()  # 60 m = 3 px
    assert ftrozo[:, 10:12].all() and not ftrozo[:, 13:].any()  # 40 m = 2 px
    assert nocerrar[:, :12].all()
    fuego[:, 15] = True  # a ≤ 500 m (25 px) de toda la franja: la protege entera
    assert not pasos_zona(zona, b)[0].any()
    assert not pasos_zona(np.zeros((n, n), bool), b)[0].any()
    print("prueba: bien")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("casos")
    c.add_argument("--solo", type=int, nargs="*")
    c.add_argument("--hilos", type=int, default=4)
    sub.add_parser("prueba")
    o = sub.add_parser("oficial")
    o.add_argument("pares", nargs="*", default=["la-mierla-guadalajara", "niebla-huelva", "madrid-avila"])
    o.add_argument("--hilos", type=int, default=4)
    k = sub.add_parser("clasif")
    k.add_argument("--solo", type=int, nargs="*")
    mo = sub.add_parser("modelo")
    mo.add_argument("modelo")
    mo.add_argument("bateria")
    mo.add_argument("caso")
    mo.add_argument("escala")
    di = sub.add_parser("diag")
    di.add_argument("bateria")
    di.add_argument("caso")
    di.add_argument("escala")
    a = ap.parse_args()
    if a.cmd == "diag":
        esc = None if a.escala == "sin" else float(a.escala)
        print(json.dumps(diag(a.bateria, a.caso, esc), ensure_ascii=False), flush=True)
        return
    if a.cmd == "modelo":
        esc = None if a.escala == "sin" else float(a.escala)
        print(json.dumps(modelo_caso(a.modelo, a.bateria, a.caso, esc), ensure_ascii=False), flush=True)
        return
    if a.cmd == "clasif":
        for i, (bat, cid, esc) in enumerate(CASOS_CLASIF):
            if a.solo and i not in a.solo:
                continue
            print(json.dumps(clasif_caso(bat, cid, esc), ensure_ascii=False), flush=True)
        return
    if a.cmd == "prueba":
        prueba()
        return
    if a.cmd == "oficial":
        for par in a.pares:
            for esc in ("sin", "reg"):
                print(json.dumps(oficial(par, esc, a.hilos), ensure_ascii=False), flush=True)
        return
    for i, (bat, cid, esc) in enumerate(CASOS):
        if a.solo and i not in a.solo:
            continue
        try:
            r = recalcular(bat, cid, esc, a.hilos)
        except Exception as e:  # noqa: BLE001  un caso que falla queda en la salida
            import traceback
            r = dict(bateria=bat, caso=cid, escala=esc or "sin", error=f"{type(e).__name__}: {e}",
                     traza=traceback.format_exc()[-1500:])
        print(json.dumps(r, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
