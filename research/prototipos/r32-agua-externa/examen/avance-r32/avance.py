"""R32, avance del examen: las dos reglas congeladas (`gsw_quitar` y `osm_quitar`, ../../reglas/CONGELADAS.md) en los
tres pares oficiales, con la georreferencia y la escala del registro del examen temprano (../README.md) y sin escala.
Solo mide: no ajusta nada.

Uso, desde backend/:
    uv run python ../research/prototipos/r32-agua-externa/examen/avance-r32/avance.py bajar [par ...]  # minipc (internet)
    uv run python ../research/prototipos/r32-agua-externa/examen/avance-r32/avance.py medir <par>
    uv run python ../research/prototipos/r32-agua-externa/examen/avance-r32/avance.py tiempo [--reps 3]  # portátil

- Las fuentes (GSW max_extent y OSM) se leen de data/external/r32-agua/examen/avance-r32/fuentes/<par>/: fg.DESTINO se
  cambia solo en este proceso. Las de data/external/r32-agua/fuentes/oficial-* se bajaron con cajas que no cubren
  la huella del registro, y añadir carpetas allí cambiaría la carpeta que eligen otros agentes (`sitio=None`).
- La zona se rasteriza con la georreferencia DEL REGISTRO (`registro.json`), como haría la app.
- La referencia (EMS, agua conocida y SCL) es la `capas.npz` del examen temprano.
"""
import argparse
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np

AQUI = Path(__file__).resolve().parent
R32 = AQUI.parents[1]
sys.path[:0] = [str(AQUI.parent), str(R32 / "reglas")]
import examen as E  # noqa: E402  pone en el path R17 (comun) y R31 (reglas_estrictas)
import candidatas as C  # noqa: E402  las reglas congeladas, sin tocar

DATOS = E.DATOS / "avance-r32"
FUENTES_COMUNES = C.fg.DESTINO
C.fg.DESTINO = DATOS / "fuentes"
REGLAS = ("gsw_quitar", "osm_quitar")
FUENTE = {"gsw_quitar": "gsw_max_extent", "osm_quitar": "osm"}
SHA_CONGELADO = "1c7c5496f7eb81faf36648d4e314f7de7435cbd53892a737c5dc511603de8efd"
PUERTA_PCT = 1.0


def sha_ok():
    sha = hashlib.sha256((R32 / "reglas/candidatas.py").read_bytes()).hexdigest()
    return sha, sha == SHA_CONGELADO


def caso_de(par):
    from rasterio.transform import Affine
    reg = E.registro(par)
    return SimpleNamespace(crs=reg["crs"], T=Affine(*reg["transform"]), forma=tuple(reg["forma"]), sitio=par)


def huella(par):
    (o, n), _, (e, s), _ = E.registro(par)["esquinas_lonlat"]
    return [round(o - 0.005, 3), round(s - 0.005, 3), round(e + 0.005, 3), round(n + 0.005, 3)]


def cobertura(par):
    """La carpeta que elige `sitio=None` y cuánto cubre la rejilla del registro, con las fuentes comunes y con las mías."""
    caso, out = caso_de(par), {}
    for nombre, destino in (("comunes", FUENTES_COMUNES), ("avance", C.fg.DESTINO)):
        viejo, C.fg.DESTINO = C.fg.DESTINO, destino
        try:
            out[nombre] = {f: C.fg._sitio_para(f, caso.crs, caso.T, caso.forma) for f in FUENTE.values()}
        finally:
            C.fg.DESTINO = viejo
    return out


def cmd_bajar(pares):
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(3) as ex:  # en paralelo: un sitio por hilo
        for par, st in zip(pares, ex.map(lambda p: C.fg.descargar_sitio(p, huella(p), fuentes=tuple(FUENTE.values())), pares)):
            print(par, {k: {kk: v.get(kk) for kk in ("bytes", "segundos", "error", "poligonos")} for k, v in st.items()})
            print(par, "cobertura:", cobertura(par))


# ------------------------------------------------------------------ medir

def capas(par):
    propia = DATOS / par / "capas.npz"  # copia en el portátil de la del minipc (no se escribe en la carpeta del examen)
    return np.load(propia if propia.exists() else E.datos(par) / "capas.npz")


def _ha(m, px_ha):
    return round(float(m.sum() * px_ha), 2)


def resumen_mascara(m, ref, px_ha):
    return dict(marcado_ha=_ha(m, px_ha), acierta_ha=_ha(m & ref["real"], px_ha),
                en_agua_del_dia_ha=_ha(m & ref["conocida"] & ref["scl6"], px_ha),
                en_vaso_ha=_ha(m & ref["conocida"] & ~ref["scl6"], px_ha),
                cerca_agua_ha=_ha(m & ref["cerca"], px_ha),
                orilla_sobra_ha=_ha(m & ref["cerca"] & ref["sobra"], px_ha))


def frente_a(base, m, f1, ref, px_ha):
    """Lo que la regla quita a `base` (F1 en «sola», F1 + orilla_estricta en «sumada»)."""
    q = base & ~m
    perdido = (q & ref["real"]).sum()
    pct = perdido / max((base & ref["real"]).sum(), 1) * 100  # la puerta: del quemado que la base acierta
    return dict(perdida_pct=round(float(pct), 4), pasa=bool(pct <= PUERTA_PCT),
                perdida_pct_de_f1=round(float(perdido / max((f1 & ref["real"]).sum(), 1) * 100), 4),
                perdida_ha=_ha(q & ref["real"], px_ha), quitada_ha=_ha(q, px_ha), anadida_ha=_ha(m & ~base, px_ha),
                sobra_quitada_ha=_ha(q & ref["sobra"], px_ha),
                agua_u_orilla_quitada_ha=_ha(q & ref["cerca"], px_ha),  # en el agua conocida o a ≤ 60 m
                orilla_quitada_ha=_ha(q & ref["cerca"] & ref["sobra"], px_ha),  # el beneficio del criterio de R32
                quitada_en_agua_del_dia_ha=_ha(q & ref["conocida"] & ref["scl6"], px_ha),
                quitada_en_vaso_ha=_ha(q & ref["conocida"] & ~ref["scl6"], px_ha),
                quitada_lejos_del_agua_ha=_ha(q & ~ref["cerca"], px_ha),
                queda=resumen_mascara(m, ref, px_ha))


def nombres_osm(caso, lab, objs, ids):
    """El nombre de OSM más frecuente sobre cada masa de agua (polígonos con nombre del osm.geojson del par)."""
    import shapely
    from pyproj import Transformer
    from rasterio.features import rasterize
    from shapely.geometry import shape as gshape
    feats = [f for f in json.loads((C.fg.DESTINO / caso.sitio / "osm.geojson").read_text())["features"]
             if f["properties"].get("name")]
    to = Transformer.from_crs("EPSG:4326", caso.crs, always_xy=True)
    formas = [(shapely.transform(gshape(f["geometry"]), lambda xy: np.column_stack(to.transform(xy[:, 0], xy[:, 1]))), i + 1)
              for i, f in enumerate(feats)]
    r = rasterize(formas, caso.forma, transform=caso.T, dtype="int32", all_touched=True) if formas else None
    out = {}
    for i in ids:
        v = r[objs[i - 1]][lab[objs[i - 1]] == i] if r is not None else np.zeros(0, int)
        v = v[v > 0]
        out[i] = feats[int(np.bincount(v).argmax()) - 1]["properties"]["name"] if v.size else None
    return out


def cmd_medir(par):
    from scipy import ndimage as ndi
    t0 = time.perf_counter()
    sha, ok = sha_ok()
    assert ok, f"candidatas.py cambió: {sha}"
    reg, caso = E.registro(par), caso_de(par)
    px_m, px_ha = reg["px_m"], reg["px_m_x"] * reg["px_m_y"] / 1e4
    c = capas(par)
    ref = dict(scl6=c["scl6"], conocida=c["wc80"] | c["gsw"], real=c["real"])
    ref["sobra"] = ndi.distance_transform_edt(~c["conocido"]) * px_m > E.SOBRA_M
    d, (iy, ix) = ndi.distance_transform_edt(~ref["conocida"], return_indices=True)
    ref["cerca"] = d * px_m <= E.AGUA_M
    lab, n_lab = ndi.label(ref["conocida"], np.ones((3, 3), bool))
    lab_cerca = np.where(ref["cerca"], lab[iy, ix], 0)
    del d, iy, ix
    zonas = {r: C.zona(r.split("_")[0], caso) for r in REGLAS}
    out = dict(par=par, sha256_candidatas=sha, px_m=px_m, px_ha=px_ha, cobertura=cobertura(par),
               zona_ha={r: _ha(z, px_ha) for r, z in zonas.items()},
               zona_sobre_ems_ha={r: _ha(z & ref["real"], px_ha) for r, z in zonas.items()},
               escalas={})
    por_masa, mascaras = {}, {}
    for esc in ("sin", "reg"):
        scene, dets, t_carga, t_det = E.escena(par, None if esc == "sin" else reg["px_m"])
        forma = scene.valid.shape
        fuego = E.mascara(dets.get("active_fire"), forma)
        temprano = np.load(E.datos(par) / f"mascaras@{esc}.npz")
        f1 = E.comun.cadena(scene, fuego)
        estricta = E.S.ganchos_orilla_estricta()  # una por escala: su memo calcula orilla_estricta una vez
        oe = E.comun.cadena(scene, fuego, **estricta)
        fila = dict(filter_scale_m=scene.filter_scale_m,
                    igual_temprano=dict(fuego=bool(np.array_equal(fuego, temprano["fuego"])),
                                        f1=bool(np.array_equal(f1, temprano["f1"])),
                                        oe=bool(np.array_equal(oe, temprano["oe"]))),
                    f1=resumen_mascara(f1, ref, px_ha), f1_oe=resumen_mascara(oe, ref, px_ha))
        ms = dict(f1=f1, f1_oe=oe)
        for r in REGLAS:
            g = C.candidatas()[r](caso)
            for modo, base, ganchos in (("sola", f1, g), ("sumada", oe, C.arnes.componer(g, estricta))):
                m = E.comun.cadena(scene, fuego, **ganchos)
                ms[f"{r}@{modo}"] = m
                fila[f"{r}@{modo}"] = frente_a(base, m, f1, ref, px_ha)
                print(par, esc, r, modo, {k: fila[f"{r}@{modo}"][k] for k in ("perdida_pct", "quitada_ha", "orilla_quitada_ha")},
                      flush=True)
        for k, m in ms.items():
            por_masa[(esc, k)] = (np.bincount(lab_cerca[m], minlength=n_lab + 1)[1:] * px_ha,
                                  np.bincount(lab_cerca[m & ref["sobra"]], minlength=n_lab + 1)[1:] * px_ha)
        out["escalas"][esc] = fila
        mascaras[esc] = ms
        np.savez_compressed(datos(par) / f"reglas@{esc}.npz", **{k.replace("@", "__"): v for k, v in ms.items()}, fuego=fuego)
    # Las masas de agua: las 8 con más F1 cerca (como el examen temprano) y las que alguna regla toca en ≥ 0,5 ha
    f1_cerca = np.max([por_masa[(e, "f1")][0] for e in ("sin", "reg")], axis=0)
    toca = np.max([por_masa[(e, "f1")][0] - por_masa[(e, f"{r}@sola")][0] for e in ("sin", "reg") for r in REGLAS], axis=0)
    ids = sorted({int(i) + 1 for i in np.argsort(-f1_cerca)[:8] if f1_cerca[i] > 0} | {int(i) + 1 for i in np.nonzero(toca >= 0.5)[0]},
                 key=lambda i: -f1_cerca[i - 1])
    objs = ndi.find_objects(lab)
    nombres = nombres_osm(caso, lab, objs, ids)
    temprano = {m["id"]: m["nombre"] for m in json.loads((AQUI.parent / par / "medidas.json").read_text())["masas"]}
    from pyproj import Transformer
    a_ll = Transformer.from_crs(caso.crs, "EPSG:4326", always_xy=True)
    masas = []
    for i in ids:
        sl = objs[i - 1]
        cy, cx = (sl[0].start + sl[0].stop) / 2, (sl[1].start + sl[1].stop) / 2
        lon, lat = a_ll.transform(*(caso.T * (cx, cy)))
        masa = dict(id=i, nombre_osm=nombres.get(i), nombre_temprano=temprano.get(i), lon=round(lon, 4), lat=round(lat, 4),
                    caja_px=[sl[1].start, sl[0].start, sl[1].stop, sl[0].stop],
                    agua_ha=_ha(lab[sl] == i, px_ha), en_gsw_ha=_ha((lab[sl] == i) & zonas["gsw_quitar"][sl], px_ha),
                    en_osm_ha=_ha((lab[sl] == i) & zonas["osm_quitar"][sl], px_ha))
        for (esc, k), (cerca_ha, sobra_ha) in por_masa.items():
            masa[f"{k}@{esc}"] = [round(float(cerca_ha[i - 1]), 2), round(float(sobra_ha[i - 1]), 2)]  # [≤ 60 m, y lejos de EMS]
        masas.append(masa)
    out["masas"] = masas
    out["nota_masas"] = "por masa y escala: [ha marcadas a ≤ 60 m del agua conocida, de ellas a más de 100 m de EMS]"
    if par == "niebla-huelva":  # lo visto a ojo: rectángulos oscuros de regadío hacia (1025, 583) y (1037, 597)
        out["a_ojo"] = {}
        for x, y in ((1025, 583), (1037, 597)):
            win = (slice(y - 15, y + 16), slice(x - 15, x + 16))
            out["a_ojo"][f"{x},{y}"] = dict(
                ventana_px=31, en_conocida_px=int(ref["conocida"][win].sum()), en_ems_px=int(ref["real"][win].sum()),
                gsw_px=int(zonas["gsw_quitar"][win].sum()), osm_px=int(zonas["osm_quitar"][win].sum()),
                **{f"{k}@{esc}_px": int(m[win].sum()) for esc, ms in mascaras.items() for k, m in ms.items()})
    out["segundos"] = round(time.perf_counter() - t0, 1)
    (AQUI / par).mkdir(exist_ok=True)
    (AQUI / par / "medidas.json").write_text(json.dumps(out, indent=1, ensure_ascii=False, default=float))
    print(json.dumps(out["escalas"], indent=1, ensure_ascii=False))
    cmd_recortes(par)


def cmd_recortes(par):
    """Los PNG de antes y después, desde lo guardado por `medir` (medidas.json y reglas@<esc>.npz)."""
    m, caso, c = json.loads((AQUI / par / "medidas.json").read_text()), caso_de(par), capas(par)
    zonas = {r: C.zona(r.split("_")[0], caso) for r in REGLAS}
    mascaras = {}
    for esc in ("sin", "reg"):
        z = np.load(datos(par) / f"reglas@{esc}.npz")
        mascaras[esc] = {k.replace("__", "@"): z[k] for k in z.files if k != "fuego"}
    for viejo in (AQUI / par).glob("recorte-*.png"):
        viejo.unlink()
    for s in elegir_recortes(par, m["masas"], m):
        recorte(par, s, mascaras[s["esc"]], zonas, c["real"], c["wc80"] | c["gsw"])


def datos(par):
    d = DATOS / par
    d.mkdir(parents=True, exist_ok=True)
    return d


def cmd_queda(par, n=8):
    """Lo que queda marcado como agua tras cada regla, por masa de agua conocida: [sobre el agua, orilla a ≤ 60 m y a
    más de 100 m de EMS], en ha. Desde las máscaras guardadas por `medir`."""
    from pyproj import Transformer
    from scipy import ndimage as ndi
    reg, caso, c = E.registro(par), caso_de(par), capas(par)
    px_m, px_ha = reg["px_m"], reg["px_m_x"] * reg["px_m_y"] / 1e4
    conocida = c["wc80"] | c["gsw"]
    sobra = ndi.distance_transform_edt(~c["conocido"]) * px_m > E.SOBRA_M
    d, (iy, ix) = ndi.distance_transform_edt(~conocida, return_indices=True)
    cerca = d * px_m <= E.AGUA_M
    lab, n_lab = ndi.label(conocida, np.ones((3, 3), bool))
    lab_cerca = np.where(cerca, lab[iy, ix], 0)
    del d, iy, ix
    filas = {}
    for esc in ("sin", "reg"):
        z = np.load(datos(par) / f"reglas@{esc}.npz")
        for k in (k for k in z.files if k != "fuego"):
            m = z[k]
            filas[f"{k.replace('__', '@')}@{esc}"] = (np.bincount(lab[m & conocida], minlength=n_lab + 1)[1:] * px_ha,
                                                      np.bincount(lab_cerca[m & cerca & sobra], minlength=n_lab + 1)[1:] * px_ha)
    peor = np.max([a + o for k, (a, o) in filas.items() if k.startswith(("gsw", "osm"))], axis=0)
    ids = [int(i) + 1 for i in np.argsort(-peor)[:n] if peor[i] > 0]
    objs = ndi.find_objects(lab)
    nombres = nombres_osm(caso, lab, objs, ids)
    a_ll = Transformer.from_crs(caso.crs, "EPSG:4326", always_xy=True)
    out = []
    for i in ids:
        sl = objs[i - 1]
        lon, lat = a_ll.transform(*(caso.T * ((sl[1].start + sl[1].stop) / 2, (sl[0].start + sl[0].stop) / 2)))
        out.append(dict(id=i, nombre_osm=nombres[i], lat=round(lat, 4), lon=round(lon, 4), agua_ha=_ha(lab[sl] == i, px_ha),
                        caja_px=[sl[1].start, sl[0].start, sl[1].stop, sl[0].stop],
                        **{k: [round(float(a[i - 1]), 2), round(float(o[i - 1]), 2)] for k, (a, o) in filas.items()}))
        print(out[-1], flush=True)
    total = {k: [round(float(a.sum()), 2), round(float(o.sum()), 2)] for k, (a, o) in filas.items()}
    (AQUI / par / "queda.json").write_text(json.dumps(dict(nota="[ha sobre el agua conocida, ha de orilla lejos de EMS]",
                                                           total=total, masas=out), indent=1, ensure_ascii=False))


DESPLAZAMIENTOS = [(f"{d}{m}", sx * m, sy * m) for m in (20, 40) for d, sx, sy in (("N", 0, 1), ("S", 0, -1), ("E", 1, 0), ("O", -1, 0))]


def cmd_desplazar(par):
    """La puerta con la zona desplazada 20 y 40 m al N, S, E y O sobre la georreferencia del registro (criterio de R32),
    como hace el arnés con `desplazado`, pero en grados: la rejilla del registro está en EPSG:4326."""
    import math
    from rasterio.transform import Affine
    from scipy import ndimage as ndi
    reg, caso0, c = E.registro(par), caso_de(par), capas(par)
    assert caso0.crs == "EPSG:4326", caso0.crs
    px_m, px_ha = reg["px_m"], reg["px_m_x"] * reg["px_m_y"] / 1e4
    real, conocida = c["real"], c["wc80"] | c["gsw"]
    orilla = (ndi.distance_transform_edt(~conocida) * px_m <= E.AGUA_M) & (ndi.distance_transform_edt(~c["conocido"]) * px_m > E.SOBRA_M)
    lat = caso0.T.f + caso0.T.e * caso0.forma[0] / 2
    m_lon, m_lat = 111320.0 * math.cos(math.radians(lat)), 110540.0  # metros por grado (basta para 20 y 40 m)
    out = dict(par=par, filas={})
    for esc in ("sin", "reg"):
        scene, dets, _, _ = E.escena(par, None if esc == "sin" else reg["px_m"])
        fuego = E.mascara(dets.get("active_fire"), scene.valid.shape)
        f1 = E.comun.cadena(scene, fuego)
        estricta = E.S.ganchos_orilla_estricta()
        oe = E.comun.cadena(scene, fuego, **estricta)
        for et, dx, dy in DESPLAZAMIENTOS:
            caso = SimpleNamespace(crs=caso0.crs, T=Affine.translation(dx / m_lon, dy / m_lat) * caso0.T, forma=caso0.forma, sitio=par)
            for r in REGLAS:
                g = C.candidatas()[r](caso)
                for modo, base, ganchos in (("sola", f1, g), ("sumada", oe, C.arnes.componer(g, estricta))):
                    q = base & ~E.comun.cadena(scene, fuego, **ganchos)
                    pct = float((q & real).sum() / max((base & real).sum(), 1) * 100)
                    out["filas"].setdefault(f"{esc}/{r}@{modo}", {})[et] = dict(perdida_pct=round(pct, 4),
                                                                                orilla_quitada_ha=_ha(q & orilla, px_ha))
            print(par, esc, et, {k: v[et] for k, v in out["filas"].items() if k.startswith(esc)}, flush=True)
    out["peor"] = {k: max(v.items(), key=lambda kv: kv[1]["perdida_pct"]) for k, v in out["filas"].items()}
    (AQUI / par / "desplazado.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print(json.dumps(out["peor"], ensure_ascii=False))


# ------------------------------------------------------------------ recortes

def elegir_recortes(par, masas, out, n=3):
    """Las `n` masas con más orilla lejos de EMS (antes de las reglas, en su peor escala), el Burguillo y lo visto a ojo."""
    def peor(m):
        return max((m[f"f1@{e}"][1], e) for e in ("sin", "reg"))
    sitios = []
    if par == "madrid-avila":
        burg = max(masas, key=lambda m: m["agua_ha"] if 40.38 < m["lat"] < 40.46 and -4.65 < m["lon"] < -4.5 else -1)
        for e in ("sin", "reg"):
            sitios.append(dict(nombre=f"burguillo-masa{burg['id']}", esc=e, caja_px=burg["caja_px"]))
    for m in sorted(masas, key=lambda m: -peor(m)[0])[:n]:
        sitios.append(dict(nombre=f"masa{m['id']}", esc=peor(m)[1], caja_px=m["caja_px"]))
    if par == "madrid-avila":  # a ojo: el embalse del noroeste y dos del norte
        for m in masas:
            if m["lat"] > 40.5 and peor(m)[0] > 0:
                sitios.append(dict(nombre=f"masa{m['id']}", esc=peor(m)[1], caja_px=m["caja_px"]))
    if par == "niebla-huelva":
        for e in ("sin", "reg"):
            sitios.append(dict(nombre="balsas", esc=e, caja_px=[985, 545, 1075, 635]))
    vistos, unicos = set(), []
    for s in sitios:
        if (tuple(s["caja_px"]), s["esc"]) not in vistos:
            vistos.add((tuple(s["caja_px"]), s["esc"]))
            unicos.append(s)
    return unicos


def recorte(par, sitio, ms, zonas, real, agua, panel=420, max_kb=290):
    """Tres paneles: F1 (antes) | F1 + gsw_quitar | F1 + osm_quitar (modo sola). Rojo = marcado que queda, amarillo =
    lo que la regla quita, borde cian = la zona de la regla, borde azul = agua conocida, borde blanco = EMS."""
    from PIL import Image
    from scipy import ndimage as ndi
    Image.MAX_IMAGE_PIXELS = None
    x0, y0, x1, y1 = sitio["caja_px"]
    H, W = ms["f1"].shape
    r = max(min(max(x1 - x0, y1 - y0) // 2 + 40, 700), 60)
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    X0, Y0, X1, Y1 = max(cx - r, 0), max(cy - r, 0), min(cx + r, W), min(cy + r, H)
    win = (slice(Y0, Y1), slice(X0, X1))
    tc = np.asarray(Image.open(E.archivos(par)[0]).convert("RGB").crop((X0, Y0, X1, Y1))).astype(np.float32)

    def borde(m):
        return m & ~ndi.binary_erosion(m)

    paneles = []
    for k, zona in (("f1", None), ("gsw_quitar@sola", "gsw_quitar"), ("osm_quitar@sola", "osm_quitar")):
        img = tc.copy()
        queda, quita = ms[k][win], ms["f1"][win] & ~ms[k][win]
        img[queda] = 0.45 * img[queda] + 0.55 * np.array([255, 30, 30])
        img[borde(agua[win])] = (40, 90, 255)
        if zona:
            img[borde(zonas[zona][win])] = (0, 230, 255)
        img[borde(real[win])] = (255, 255, 255)
        img[quita] = (255, 230, 0)  # encima de los bordes: lo quitado suele ser la orilla misma
        im = Image.fromarray(img.clip(0, 255).astype(np.uint8))
        if max(im.size) < panel:  # sitios pequeños: ampliados por vecino más próximo
            f = panel // max(im.size)
            im = im.resize((im.width * f, im.height * f), Image.NEAREST)
        im.thumbnail((panel, panel))
        paneles.append(im)
    lienzo = Image.new("RGB", (sum(p.width for p in paneles) + 8 * 2, max(p.height for p in paneles)), (0, 0, 0))
    x = 0
    for p in paneles:
        lienzo.paste(p, (x, 0))
        x += p.width + 8
    f = AQUI / par / f"recorte-{sitio['nombre']}@{sitio['esc']}.png"
    colores = [255, 230, 0, 0, 230, 255, 40, 90, 255, 255, 255, 255]  # los de la leyenda, siempre en la paleta
    while True:
        pal = Image.new("P", (1, 1))
        pal.putpalette(lienzo.quantize(colors=252, dither=Image.Dither.NONE).getpalette()[:252 * 3] + colores)
        lienzo.quantize(palette=pal, dither=Image.Dither.NONE).save(f, optimize=True)
        if f.stat().st_size <= max_kb * 1024 or lienzo.width < 400:
            break
        lienzo = lienzo.resize((int(lienzo.width * 0.8), int(lienzo.height * 0.8)), Image.NEAREST)
    sitio |= dict(png=f.name, kb=f.stat().st_size // 1024, ventana_px=[X0, Y0, X1, Y1])
    print("recorte", sitio, flush=True)


# ------------------------------------------------------------------ tiempo (portátil)

def _crono(f, reps):
    ts = []
    for _ in range(reps):
        t = time.perf_counter()
        r = f()
        ts.append(round(time.perf_counter() - t, 3))
    return dict(s=ts, mediana=float(np.median(ts))), r


def cmd_tiempo(par="madrid-avila", reps=3):
    """Leer la zona guardada (la fuente del sitio, o la máscara ya en la rejilla) y aplicarla en la cadena."""
    uptime = lambda: subprocess.run(["uptime"], capture_output=True, text=True).stdout.strip()  # noqa: E731
    caso = caso_de(par)
    out = dict(par=par, forma=list(caso.forma), maquina=E._maquina(), uptime_antes=uptime(), zonas={}, cadena={})
    for r in REGLAS:
        def leer():
            C._MEMO.clear()
            return C.zona(r.split("_")[0], caso)
        t_fuente, z = _crono(leer, reps)
        f = datos(par) / f"zona-{r}.npz"
        np.savez_compressed(f, z=np.packbits(z))
        t_npz, z2 = _crono(lambda: np.unpackbits(np.load(f)["z"])[:z.size].reshape(z.shape).astype(bool), reps)
        assert np.array_equal(z, z2)
        fuente = C.fg.DESTINO / par / C.fg.archivo(FUENTE[r])
        out["zonas"][r] = dict(leer_fuente=t_fuente, leer_npz_en_rejilla=t_npz, bytes_fuente=fuente.stat().st_size,
                               bytes_npz_en_rejilla=f.stat().st_size)
        print(r, out["zonas"][r], flush=True)
    reg = E.registro(par)
    for esc in ("sin", "reg"):
        t = time.perf_counter()
        scene, dets, t_carga, t_det = E.escena(par, None if esc == "sin" else reg["px_m"])
        fuego = E.mascara(dets.get("active_fire"), scene.valid.shape)
        fila = dict(carga_y_detectores_s=round(time.perf_counter() - t, 2), carga_s=round(t_carga, 2), detectores_s=t_det)
        fila["f1"], f1 = _crono(lambda: E.comun.cadena(scene, fuego), reps)
        for r in REGLAS:
            C.zona(r.split("_")[0], caso)  # la zona ya leída: aquí solo se aplica
            fila[r], m = _crono(lambda: E.comun.cadena(scene, fuego, **C.candidatas()[r](caso)), reps)
            fila[r]["aplicar_mediana"] = round(fila[r]["mediana"] - fila["f1"]["mediana"], 3)
        out["cadena"][esc] = fila
        print(esc, fila, flush=True)
    out["uptime_despues"] = uptime()
    (AQUI / "tiempos.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print(json.dumps(out, indent=1, ensure_ascii=False))


def _n(x, d=1):
    return f"{x:,.{d}f}".replace(",", " ").replace(".", ",").replace(" ", ".")


def cmd_tabla(pares):
    """Las tablas de EXAMEN.md desde <par>/medidas.json."""
    print("| Par | Escala | Regla | Modo | Pérdida (puerta ≤ 1 %) | Quita (ha) | Agua u orilla quitada (ha) | Orilla lejos de EMS quitada (ha) | Quitada lejos del agua (ha) | Queda: sobre agua del día / vaso / orilla lejos de EMS (ha) |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for par in pares:
        m = json.loads((AQUI / par / "medidas.json").read_text())
        for esc in ("sin", "reg"):
            f = m["escalas"][esc]
            for base, nombre in (("f1", "F1"), ("f1_oe", "F1 + OE")):
                q = f[base]
                print(f"| {par} | {esc} | {nombre} (base) | | | | | | | {_n(q['en_agua_del_dia_ha'])} / {_n(q['en_vaso_ha'])} / {_n(q['orilla_sobra_ha'])} |")
            for r in REGLAS:
                for modo in ("sola", "sumada"):
                    x = f[f"{r}@{modo}"]
                    q = x["queda"]
                    print(f"| {par} | {esc} | {r} | {modo} | {'sí' if x['pasa'] else '**NO**'} ({_n(x['perdida_pct'], 3)} %) | "
                          f"{_n(x['quitada_ha'])} | {_n(x['agua_u_orilla_quitada_ha'])} | {_n(x['orilla_quitada_ha'])} | "
                          f"{_n(x['quitada_lejos_del_agua_ha'])} | {_n(q['en_agua_del_dia_ha'])} / {_n(q['en_vaso_ha'])} / {_n(q['orilla_sobra_ha'])} |")
    print()
    print("| Par | Masa (nombre OSM; lat, lon) | Agua (ha) | Escala | F1 ≤ 60 m (lejos de EMS) | + gsw sola | + osm sola | F1 + OE | + gsw sumada | + osm sumada |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for par in pares:
        m = json.loads((AQUI / par / "medidas.json").read_text())
        for x in m["masas"]:
            for esc in ("sin", "reg"):
                v = [x[f"{k}@{esc}"] for k in ("f1", "gsw_quitar@sola", "osm_quitar@sola", "f1_oe", "gsw_quitar@sumada",
                                               "osm_quitar@sumada")]
                if not any(a for a, _ in v):
                    continue
                nombre = x["nombre_osm"] or (x["nombre_temprano"] or "sin nombre").replace("sin nombre en OSM; municipio: ", "mun. ")
                print(f"| {par} | {x['id']} {nombre} ({x['lat']}, {x['lon']}) | {_n(x['agua_ha'])} | {esc} | "
                      + " | ".join(f"{_n(a)} ({_n(b)})" for a, b in v) + " |")
    print()
    for par in pares:  # lo que queda: [sobre el agua conocida, orilla lejos de EMS]
        t = json.loads((AQUI / par / "queda.json").read_text())["total"]
        for esc in ("sin", "reg"):
            print(f"| {par} | {esc} | " + " | ".join(
                "{} / {}".format(*(_n(x) for x in t[f"{k}@{esc}"])) for k in (
                    "f1", "gsw_quitar@sola", "osm_quitar@sola", "f1_oe", "gsw_quitar@sumada", "osm_quitar@sumada")) + " |")
    print()
    for par in pares:  # la peor pérdida con la zona desplazada 20 y 40 m
        f = AQUI / par / "desplazado.json"
        if f.exists():
            peor = json.loads(f.read_text())["peor"]
            for esc in ("sin", "reg"):
                print(f"| {par} | {esc} | " + " | ".join(
                    "{} % ({})".format(_n(peor[f"{esc}/{k}"][1]["perdida_pct"], 3), peor[f"{esc}/{k}"][0])
                    for k in ("gsw_quitar@sola", "gsw_quitar@sumada", "osm_quitar@sola", "osm_quitar@sumada")) + " |")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("orden", choices=("bajar", "medir", "tiempo", "cobertura", "tabla", "recortes", "queda", "desplazar"))
    ap.add_argument("pares", nargs="*")
    ap.add_argument("--reps", type=int, default=3)
    a = ap.parse_args()
    pares = a.pares or sorted(E.PARES)
    if a.orden == "bajar":
        cmd_bajar(pares)
    elif a.orden == "cobertura":
        for p in pares:
            print(p, cobertura(p))
    elif a.orden == "medir":
        for p in pares:
            cmd_medir(p)
    elif a.orden == "tabla":
        cmd_tabla(pares)
    elif a.orden == "desplazar":
        for p in pares:
            cmd_desplazar(p)
    elif a.orden == "queda":
        for p in pares:
            cmd_queda(p)
    elif a.orden == "recortes":
        for p in pares:
            cmd_recortes(p)
    else:
        cmd_tiempo(reps=a.reps)


if __name__ == "__main__":
    main()
