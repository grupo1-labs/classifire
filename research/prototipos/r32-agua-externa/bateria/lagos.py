# /// script
# requires-python = ">=3.11"
# dependencies = ["pystac-client>=0.8", "odc-stac>=0.3.10", "rasterio>=1.4", "pillow>=10", "shapely>=2",
#                 "pyproj>=3.6", "scipy>=1.11", "numpy"]
# ///
"""La batería de embalses («lagos») de R32 y R33: baja, genera, comprueba y congela los sitios de SITIOS.json.

No ejecuta la cadena de detección: solo catálogos, perímetros, la SCL y la carga de la app (wildfire.inputs.load).

Pasos, en el minipc, desde la raíz del repo (antes, export PATH=$HOME/.local/bin:$PATH). L = este script.
  1. uv run L referencias          DATOS/referencias/<sitio>.geojson (EPSG:4326): EMS observedEventA (de la caché de
                                   buscar.py o de su URL) o el perímetro de EFFIS, con los rasgos a ≤ ~20 km de la caja
  2. uv run L descargar [--procesos 2]
                                   DATOS/escenas/<sitio>/<fecha>_<SAT>/: bandas.tif a 20 m en la UTM de la caja, con
                                   los items exactos de SITIOS.json (procesar() de r16-generalizacion/descargar_escenas_utm.py)
  3. uv run L casos [--procesos 2] DATOS/casos/<sitio>/<fecha>_<SAT>/<formato>/ con scripts/generar_casos.py
  4. uv run L oficial [--procesos 2]
                                   «oficial-10m» con formato-oficial/generar.py (descargar y casos) en DATOS/oficial/,
                                   con la ventana de 2500×1546 px a 10 m centrada en la caja del sitio y, con
                                   incendio, movida lo justo para que el vaso y el contacto queden dentro (centro_ventana)
  5. cd backend && uv run python ../research/prototipos/r32-agua-externa/bateria/lagos.py comprobar
                                   comprobacion.json: cada caso carga con wildfire.inputs.load (con y sin escala), su
                                   render, y si el vaso, el contacto y el quemado caen dentro; I7 para las ventanas
  6. cd backend && uv run python ../research/.../lagos.py congelar [--congelada "2026-10-15 HH:MM"]
                                   bateria.json (formato de «lagos», USO.md del arnés) con los sha256; solo los casos
                                   que pasan el paso 5
  uv run L prueba                  comprobaciones con assert de lo que no necesita red
DATOS = data/external/r32-agua/lagos (solo en el minipc).
"""
import argparse
import hashlib
import importlib.util
import json
import math
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
REPO = AQUI.parents[3]
P = REPO / "research/prototipos"
DATOS = REPO / "data/external/r32-agua/lagos"
SITIOS = AQUI / "SITIOS.json"
LISTA_OFICIAL = AQUI / "lista-oficial.json"  # la entrada de formato-oficial/generar.py
COMPROBACION = AQUI / "comprobacion.json"
BATERIA = AQUI / "bateria.json"
GEN = P / "r32-agua-externa/formato-oficial/generar.py"
EMS_CACHE = REPO / "data/external/r32-bateria/ems"
FORMATOS20 = ("png-lineal", "cb-por-defecto", "cb-por-defecto-jpg", "cb-por-defecto-60m")
NUBE = (3, 8, 9, 10)  # SCL: sombra de nube, nube media, nube alta, cirro (como buscar.py)


def _modulo(nombre, ruta):
    spec = importlib.util.spec_from_file_location(nombre, ruta)
    m = importlib.util.module_from_spec(spec)
    sys.modules[nombre] = m
    spec.loader.exec_module(m)
    return m


def rel(p):
    return str(Path(p).resolve().relative_to(REPO))


def sitios():
    return json.loads(SITIOS.read_text())["sitios"]


def sat(s):
    return s["escena"]["satelite"].replace("sentinel-", "S").upper()


def escena20(s):
    return DATOS / "escenas" / s["id"] / f"{s['fecha']}_{sat(s)}"


def escena10(s):
    return DATOS / "oficial" / "escenas" / s["id"] / f"{s['fecha']}_{sat(s)}"


def referencia(s):
    return DATOS / "referencias" / f"{s['id']}.geojson" if s["tipo"] == "incendio" else None


def tipo_referencia(s):
    if s["tipo"] != "incendio":
        return "ninguna"
    return "effis" if s["referencia"].get("effis_id") else "ems"


def escala_de(formato):
    """La del sufijo «-60m» o «-10m»; si no lo lleva, 20 m (como arnes._escalas)."""
    for sufijo, m in (("-60m", 60.0), ("-10m", 10.0)):
        if formato.endswith(sufijo):
            return m
    return 20.0


def casos_de(s):
    """[(formato, carpeta del caso, bandas.tif)] del sitio."""
    out = [(f, DATOS / "casos" / s["id"] / escena20(s).name / f, escena20(s) / "bandas.tif") for f in FORMATOS20]
    out.append(("oficial-10m", DATOS / "oficial" / "casos" / s["id"] / escena10(s).name / "oficial-10m",
                escena10(s) / "bandas.tif"))
    return out


# ------------------------------------------------------------------ 1. referencias

def _caja_ampliada(caja, km=20):
    lat = (caja[1] + caja[3]) / 2
    dx, dy = km / (111.32 * math.cos(math.radians(lat))), km / 110.574
    return (caja[0] - dx, caja[1] - dy, caja[2] + dx, caja[3] + dy)


def cmd_referencias(args):
    from shapely.geometry import box, mapping, shape
    buscar = _modulo("buscar", AQUI / "buscar.py")
    for s in sitios():
        destino = referencia(s)
        if destino is None or (destino.exists() and not args.rehacer):
            continue
        r, caja = s["referencia"], s["caja"]
        zona = box(*_caja_ampliada(caja))  # lo que puede tocar un caso: la caja y la ventana de 10 m centrada en ella
        if r.get("effis_id"):
            elegidos = [f for f in buscar.effis(caja) if str(f["id"]) == str(r["effis_id"])]
            feats = [dict(type="Feature", geometry=mapping(f["geom"]),
                          properties=dict(fuente="EFFIS ms:modis.ba.poly", id=f["id"], inicio=f["fecha"], fin=f["final"],
                                          area_ha=f["ha"], municipio=f["municipio"])) for f in elegidos]
            origen = f"EFFIS ms:modis.ba.poly id {r['effis_id']} (WFS de R21, buscar.effis)"
        else:
            nombre = r["json"].rsplit("/", 1)[1]
            gj = json.loads(buscar.leer(r["json"], EMS_CACHE / nombre))
            feats = [f for f in gj["features"] if f.get("geometry") and shape(f["geometry"]).intersects(zona)]
            origen = f"{r['activacion']} {r['producto']} observedEventA ({nombre})"
        if not feats:
            raise SystemExit(f"{s['id']}: la referencia no tiene rasgos cerca de la caja")
        g = [shape(f["geometry"]) for f in feats]
        assert any(x.intersects(box(*caja)) for x in g), f"{s['id']}: la referencia no toca la caja (¿lat, lon?)"
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(json.dumps(dict(type="FeatureCollection", name=f"{s['id']} {origen}", features=feats)))
        print(f"{s['id']}: {len(feats)} rasgos de {origen} -> {rel(destino)} ({destino.stat().st_size / 1e6:.1f} MB)",
              flush=True)


# ------------------------------------------------------------------ 2. bandas a 20 m

def _bajar20(s):
    from pystac_client import Client
    de = _modulo("descargar_escenas_utm", P / "r16-generalizacion/descargar_escenas_utm.py")
    items = list(Client.open(de.STAC).search(collections=[de.COLECCION], ids=s["escena"]["items"]).items())
    if sorted(it.id for it in items) != sorted(s["escena"]["items"]):
        raise RuntimeError(f"faltan items en STAC: {sorted(set(s['escena']['items']) - {it.id for it in items})}")
    for intento in range(3):
        try:
            de.procesar(items, escena20(s), tuple(s["caja"]), 20)
            return f"{s['id']} -> {rel(escena20(s))}"
        except Exception as err:  # noqa: BLE001  la red: se reintenta dos veces
            if intento == 2:
                raise
            print(f"{s['id']}: reintento ({err})", flush=True)


def cmd_descargar(args):
    pendientes = [s for s in sitios() if args.rehacer or not (escena20(s) / "metadatos.json").exists()]
    with ProcessPoolExecutor(args.procesos) as ex:
        for s, fu in [(s, ex.submit(_bajar20, s)) for s in pendientes]:
            try:
                print(fu.result(), flush=True)
            except Exception as err:  # noqa: BLE001  un sitio que falla no para los demás
                print(f"FALLA {s['id']}: {type(err).__name__}: {err}", flush=True)


# ------------------------------------------------------------------ 3. casos a 20 y 60 m

def cmd_casos(args):
    def uno(s):
        salida = DATOS / "casos" / s["id"] / escena20(s).name
        if not args.rehacer and all((salida / f / "caso.json").exists() for f in FORMATOS20):
            return f"{s['id']}: ya estaba"
        r = subprocess.run(["uv", "run", "-q", "scripts/generar_casos.py", rel(escena20(s)), rel(salida)], cwd=REPO,
                           capture_output=True, text=True)
        return f"{s['id']}: {r.stdout.strip() or r.stderr.strip()[-500:]}"

    hechas = [s for s in sitios() if (escena20(s) / "metadatos.json").exists()]
    with ThreadPoolExecutor(args.procesos) as ex:
        for linea in ex.map(uno, hechas):
            print(linea, flush=True)


# ------------------------------------------------------------------ 4. oficial-10m

def centro_ventana(s, ancho_m=25000, alto_m=15460, margen_m=500):
    """(lon, lat) del centro de la ventana de 10 m: el de la caja y, con incendio, movido lo justo para que el vaso
    (la caja de GSW) y el contacto queden dentro con ≥ 500 m de margen (en La Peña, la caja centrada cortaba el vaso)."""
    o, s_, e, n = s["caja"]
    cx, cy = (o + e) / 2, (s_ + n) / 2
    if s["tipo"] != "incendio":
        return cx, cy
    hx = (ancho_m / 2 - margen_m) / (111320 * math.cos(math.radians(cy)))
    hy = (alto_m / 2 - margen_m) / 110574
    vo, vs, ve, vn = s["vaso"]["caja"]
    px, py = s["cercania"]["contacto"]
    lo, la, hi, ha = min(vo, px), min(vs, py), max(ve, px), max(vn, py)
    return min(max(cx, hi - hx), lo + hx), min(max(cy, ha - hy), la + hy)


def cmd_oficial(args):
    escenas = []
    for s in sitios():
        o, s_, e, n = s["caja"]
        dx, dy = (c - c0 for c, c0 in zip(centro_ventana(s), ((o + e) / 2, (s_ + n) / 2)))
        escenas.append(dict(sitio=s["id"], tipo=s["tipo"], fecha=s["fecha"], plataforma=sat(s), embalse=s["embalse"],
                            referencia=None, tipo_referencia=tipo_referencia(s),
                            caja_lonlat=[o + dx, s_ + dy, e + dx, n + dy],
                            notas="caja_lonlat es la caja del sitio, desplazada como dice lagos.centro_ventana (solo "
                                  "La Peña se mueve). Sin referencia para generar.py, que así centra la ventana en ella; "
                                  "la referencia la pone lagos.py en bateria.json."))
    LISTA_OFICIAL.write_text(json.dumps(dict(escenas=escenas), indent=1, ensure_ascii=False))
    datos = str(DATOS / "oficial")
    for paso in (["descargar", "--procesos", str(args.procesos)], ["casos"]):
        subprocess.run(["uv", "run", "-q", str(GEN), *paso, "--sitios", str(LISTA_OFICIAL), "--datos", datos], cwd=REPO,
                       check=True)


# ------------------------------------------------------------------ 5. comprobar

def _scl(bandas):
    import numpy as np
    import rasterio
    with rasterio.open(bandas) as src:
        scl = src.read(src.count)
        px_ha = abs(src.transform.a * src.transform.e) / 1e4
        crs = src.crs.to_string()
    return dict(crs=crs, nubes_pct=round(float(np.isin(scl, NUBE).mean() * 100), 2),
                sin_dato_pct=round(float((scl == 0).mean() * 100), 2),
                agua_scl_ha=round(float((scl == 6).sum() * px_ha), 1))


def _extension_lonlat(T, crs, forma):
    from pyproj import Transformer
    h, w = forma
    return [round(v, 5) for v in Transformer.from_crs(crs, "EPSG:4326", always_xy=True).transform_bounds(
        T.c, T.f + h * T.e, T.c + w * T.a, T.f)]


def _comprobar_caso(s, formato, carpeta, bandas, r09_ref, load, InputFile, triage):
    from pyproj import Transformer
    from rasterio.features import rasterize
    from shapely.geometry import shape
    from shapely.ops import transform as stransform
    fila = dict(id=f"{s['id']}/{s['fecha']}/{formato}", sitio=s["id"], tipo=s["tipo"], formato=formato,
                carpeta=rel(carpeta), bandas=rel(bandas))
    ext = "jpg" if (carpeta / "swir.jpg").exists() else "png"
    imagenes = [carpeta / f"true_color.{ext}", carpeta / f"swir.{ext}"]
    archivos = [InputFile(q.name, q.read_bytes()) for q in imagenes]
    T, crs, forma = r09_ref.case_grid(carpeta)
    fila.update(forma=list(forma), px_m=round(math.hypot(T.a, T.d), 3), crs=str(crs),
                extension_lonlat=_extension_lonlat(T, str(crs), forma))
    for escala in (escala_de(formato), None):
        scene = load(archivos, escala)  # como evaluar.escena_de, sin los detectores
        fila[f"carga@{int(escala) if escala else 'sin'}"] = dict(
            forma=list(scene.valid.shape), escala_filtros_m=scene.filter_scale_m,
            valido_pct=round(float(scene.valid.mean() * 100), 2),
            true_color=[scene.true_color_render.name, scene.true_color_render.status],
            swir=[scene.swir_render.name, scene.swir_render.status])
    rep = triage(*archivos)
    fila["triaje"] = dict(renders=[rep.renders.true_color.name, rep.renders.swir.name] if rep.renders else None,
                          b04_cuadra=rep.b04_matches, avisos=list(rep.warnings))
    a_px = Transformer.from_crs("EPSG:4326", crs, always_xy=True)

    def dentro(lon, lat):
        c, r = ~T * a_px.transform(lon, lat)
        return bool(0 <= c < forma[1] and 0 <= r < forma[0])

    if s["tipo"] == "incendio":
        o, so, e, n = s["vaso"]["caja"]
        fila["vaso_entero_dentro"] = all(dentro(x, y) for x in (o, e) for y in (so, n))
        fila["contacto_dentro"] = dentro(*s["cercania"]["contacto"])
        gj = json.loads(referencia(s).read_text())
        geoms = [stransform(lambda x, y, z=None: a_px.transform(x, y), shape(f["geometry"])) for f in gj["features"]]
        q = rasterize(geoms, out_shape=tuple(forma), transform=T, dtype="uint8").astype(bool)
        fila["quemado_dentro_ha"] = round(float(q.sum()) * abs(T.determinant) / 1e4, 1)
        fila["ok_dentro"] = fila["vaso_entero_dentro"] and fila["contacto_dentro"] and fila["quemado_dentro_ha"] > 0
    else:
        caja = s["caja"]
        fila["centro_dentro"] = dentro((caja[0] + caja[2]) / 2, (caja[1] + caja[3]) / 2)
        fila["ok_dentro"] = fila["centro_dentro"]
    cargas = [v for k, v in fila.items() if k.startswith("carga@")]
    fila["ok_carga"] = all(c["forma"] == list(forma) for c in cargas)
    # el render que reconoce la app se apunta y no se exige: quitar los casos que confunde sesgaría la batería
    fila["como_cb_por_defecto"] = all(c["true_color"] == ["cb_optimized", "detected"] and c["swir"] == ["hcv", "detected"]
                                      for c in cargas)
    fila["ok"] = fila["ok_dentro"] and fila["ok_carga"]
    return fila


def cmd_comprobar(args):
    from shapely.geometry import box
    sys.path.insert(0, str(REPO / "backend"))
    from tests.acceptance import r09_ref
    from wildfire.inputs import InputFile, load
    from wildfire.inputs.triage import triage
    buscar = _modulo("buscar", AQUI / "buscar.py")
    filas, escenas = [], {}
    for s in sitios():
        for formato, carpeta, bandas in casos_de(s):
            if not (carpeta / "caso.json").exists():
                filas.append(dict(id=f"{s['id']}/{s['fecha']}/{formato}", sitio=s["id"], ok=False, error="sin caso"))
                continue
            try:
                fila = _comprobar_caso(s, formato, carpeta, bandas, r09_ref, load, InputFile, triage)
            except Exception as err:  # noqa: BLE001  un caso que falla se apunta y no entra
                fila = dict(id=f"{s['id']}/{s['fecha']}/{formato}", sitio=s["id"], ok=False,
                            error=f"{type(err).__name__}: {err}")
            if rel(bandas) not in escenas and bandas.exists():
                escenas[rel(bandas)] = _scl(bandas)
            filas.append(fila)
            print(json.dumps({k: fila.get(k) for k in ("id", "ok", "forma", "quemado_dentro_ha", "error")},
                             ensure_ascii=False), flush=True)
    # I7 y S5 también para las ventanas de 10 m (pueden salir de la caja) y ninguna corta a otro sitio de la batería
    cajas = {}
    for f in filas:
        if f.get("extension_lonlat"):
            cajas.setdefault(f["sitio"], []).append(f["extension_lonlat"])
    cortes = {}
    for sitio, lista in cajas.items():
        propios = {tuple(c) for c in lista}
        otros = [(o, c) for o, l in cajas.items() if o != sitio for c in l]
        cortes[sitio] = sorted({n for c in propios for n in buscar.cortes(c)} |
                               {f"lagos {o}" for c in propios for o, d in otros if box(*c).intersects(box(*d))})
    for f in filas:
        if cortes.get(f["sitio"]):
            f["ok"], f["cortes"] = False, cortes[f["sitio"]]
    COMPROBACION.write_text(json.dumps(dict(hecha=datetime.now().strftime("%Y-%m-%d %H:%M"), escenas=escenas,
                                            cortes=cortes, casos=filas), indent=1, ensure_ascii=False))
    print(f"{sum(f['ok'] for f in filas)}/{len(filas)} casos pasan -> {rel(COMPROBACION)}")


# ------------------------------------------------------------------ 6. congelar

def _sha256(ruta):
    h = hashlib.sha256()
    with open(ruta, "rb") as fh:
        for trozo in iter(lambda: fh.read(1 << 20), b""):
            h.update(trozo)
    return h.hexdigest()


def cmd_congelar(args):
    comp = json.loads(COMPROBACION.read_text())
    filas = {f["id"]: f for f in comp["casos"]}
    criterio = json.loads(SITIOS.read_text())["criterio"]
    sitios_out, casos, sha, descartes = [], [], {}, []
    for s in sitios():
        propios = [(fmt, c, b) for fmt, c, b in casos_de(s) if filas.get(f"{s['id']}/{s['fecha']}/{fmt}", {}).get("ok")]
        malos = [dict(formato=fmt, error=filas.get(f"{s['id']}/{s['fecha']}/{fmt}", {}).get("error", "no pasa"))
                 for fmt, _, _ in casos_de(s) if not filas.get(f"{s['id']}/{s['fecha']}/{fmt}", {}).get("ok")]
        if malos:  # un sitio a medias no entra: mejor pocos sitios buenos
            descartes.append(dict(sitio=s["id"], casos_que_fallan=malos))
            continue
        ref = referencia(s)
        e20, e10 = comp["escenas"][rel(escena20(s) / "bandas.tif")], comp["escenas"][rel(escena10(s) / "bandas.tif")]
        f10 = filas[f"{s['id']}/{s['fecha']}/oficial-10m"]
        dentro = {fmt: filas[f"{s['id']}/{s['fecha']}/{fmt}"].get("quemado_dentro_ha") for fmt, _, _ in propios}
        notas = (f"{s['nombre']}. Escena {', '.join(s['escena']['items'])} ({s['escena']['coleccion']}). "
                 f"SCL a 20 m en la caja: nubes {e20['nubes_pct']} %, sin dato {e20['sin_dato_pct']} %, agua "
                 f"{e20['agua_scl_ha']} ha. Formatos de 20 y 60 m sobre la caja (scripts/generar_casos.py, {e20['crs']}); "
                 f"oficial-10m sobre una ventana de 2500×1546 px a 10 m centrada en la caja (con incendio, movida lo justo para "
                 f"que el vaso y el contacto quepan con 500 m de margen; {e10['crs']}, "
                 f"{f10['extension_lonlat']}; nubes {e10['nubes_pct']} %, sin dato {e10['sin_dato_pct']} %, agua "
                 f"{e10['agua_scl_ha']} ha) con formato-oficial/generar.py.")
        if s["tipo"] == "incendio":
            notas += (f" Vaso (GSW 1-100, ≥ 25 ha): {s['vaso']['ha']} ha en {s['vaso']['caja']}, "
                      f"{s['vaso']['al_descubierto_pct']} % al descubierto; contacto {s['cercania']['contacto']}, "
                      f"{s['cercania']['ha_a_60m']} ha quemadas a ≤ 60 m. Quemado de la referencia dentro de cada caso "
                      f"(ha): {dentro}. Referencia: {s['referencia']['fuente']} "
                      f"{s['referencia'].get('activacion') or ''} {s['referencia'].get('producto') or ''} "
                      f"{s['referencia'].get('effis_id') or ''}, recortada a los rasgos a ≤ ~20 km de la caja.")
        else:
            notas += f" Vaso: {s['vaso']['ha']} ha, {s['vaso']['al_descubierto_pct']} % al descubierto. {s['referencia']['fuente']}."
        sitios_out.append(dict(sitio=s["id"], tipo=s["tipo"], embalse=s["embalse"], caja_lonlat=s["caja"],
                               crs=e20["crs"], fecha=s["fecha"], referencia=rel(ref) if ref else None,
                               tipo_referencia=tipo_referencia(s), notas=notas,
                               ventana_10m_lonlat=f10["extension_lonlat"], crs_10m=e10["crs"]))
        if ref:
            sha[rel(ref)] = _sha256(ref)
        for fmt, carpeta, bandas in propios:
            casos.append(dict(id=f"{s['id']}/{s['fecha']}/{fmt}", sitio=s["id"], tipo=s["tipo"], fecha=s["fecha"],
                              formato=fmt, carpeta=rel(carpeta), bandas=rel(bandas),
                              referencia=rel(ref) if ref else None, tipo_referencia=tipo_referencia(s)))
            sha.setdefault(rel(bandas), _sha256(bandas))
            for q in sorted(carpeta.iterdir()):
                sha[rel(q)] = _sha256(q)
    manifiesto = dict(
        congelada=args.congelada or datetime.now().strftime("%Y-%m-%d %H:%M"),
        criterio_de_seleccion=(
            "Batería de embalses («lagos») de R32 y R33, elegida en SITIOS.json (congelado a las 12:40 del 15 oct) "
            "sin ejecutar la cadena de detección: " + criterio + " Casos: png-lineal, cb-por-defecto, "
            "cb-por-defecto-jpg y cb-por-defecto-60m de scripts/generar_casos.py sobre la caja (bandas L2A a 20 m en la "
            "UTM del centro de la caja, con los items de SITIOS.json), y oficial-10m de formato-oficial/generar.py "
            "(JPEG 90, croma 4:2:0, 2500×1546 px a 10 m, True Color L2A optimized y SWIR HighlightCompress) sobre una "
            "ventana centrada en la caja (con incendio, movida lo justo para que el vaso y el contacto quepan con 500 m "
            "de margen). Entran los casos que cargan con wildfire.inputs.load con y sin escala, con el vaso, el contacto "
            "y quemado de la referencia dentro, y sin cortar baterías usadas, "
            "zonas oficiales ni otro sitio de la batería (lagos.py comprobar). La escala no va en el caso: se mide sin "
            "escala (la app supone 60 m) y con la del formato."),
        sitios=sitios_out, casos=casos, sha256=sha, descartados=descartes)
    BATERIA.write_text(json.dumps(manifiesto, indent=1, ensure_ascii=False))
    print(f"{len(sitios_out)} sitios, {len(casos)} casos, {len(sha)} archivos con sha256, {len(descartes)} descartados "
          f"-> {rel(BATERIA)} (congelada {manifiesto['congelada']})")


# ------------------------------------------------------------------ prueba

def cmd_prueba(args):
    assert escala_de("oficial-10m") == 10 and escala_de("cb-por-defecto-60m") == 60 and escala_de("png-lineal") == 20
    ss = sitios()
    assert len({s["id"] for s in ss}) == len(ss) == 10
    assert {tipo_referencia(s) for s in ss} == {"ems", "effis", "ninguna"}
    o, s_, e, n = _caja_ampliada((-8.64, 37.17, -8.327, 37.428))
    assert abs((-8.64 - o) * 111.32 * math.cos(math.radians(37.299)) - 20) < 0.01 and abs((s_ - 37.17) * 110.574 + 20) < 0.01
    assert all(len(casos_de(s)) == 5 for s in ss)
    pena = next(s for s in ss if s["id"] == "la-pena-2026")
    cx, cy = centro_ventana(pena)  # la caja centrada cortaba el vaso por el sur: baja hasta que cabe con 500 m
    assert cy < (pena["caja"][1] + pena["caja"][3]) / 2 and cy - 7730 / 110574 <= pena["vaso"]["caja"][1] - 500 / 110574 + 1e-9
    assert all(centro_ventana(s) == ((s["caja"][0] + s["caja"][2]) / 2, (s["caja"][1] + s["caja"][3]) / 2)
               for s in ss if s["tipo"] == "sequia")
    print("prueba: ok")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("paso", choices=["referencias", "descargar", "casos", "oficial", "comprobar", "congelar", "prueba"])
    p.add_argument("--procesos", type=int, default=2)
    p.add_argument("--rehacer", action="store_true")
    p.add_argument("--congelada", help="AAAA-MM-DD HH:MM (por defecto, ahora)")
    args = p.parse_args()
    globals()[f"cmd_{args.paso}"](args)


if __name__ == "__main__":
    main()
