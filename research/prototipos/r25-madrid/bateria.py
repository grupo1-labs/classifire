"""La batería de R25: el análisis de hoy (escenario 1) en incendios de Madrid y su borde que no se usaron para
ajustar nada, frente a EFFIS o EMS, con una regla de limpieza enchufable para R27.

Por cada incendio de incendios.json, cada escena (con incendio y control de antes), cada formato de FORMATOS y
cada escala (sin escala y la del caso):

- carga y detectores como `analyze` (wildfire.inputs.load y REGISTRY, con `main_fire_only`); con `--cli`,
  además la CLI de verdad (`wildfire analyze`, como test_f1) y los píxeles en que sus contornos difieren;
- referencia: el perímetro de EFFIS del incendio (fracción ≥ 0,5 del píxel, como r09_ref) o, si la escena trae
  productos de EMS de la misma adquisición, la verdad de EMS de r09_ref en su dominio;
- dominio: lo válido de la escena, sin lo que está a ≤ 100 m de otro incendio de EFFIS anterior a la escena
  (quemado real, pero de otro incendio) y, con EMS, dentro de su dominio;
- métricas de R09 (IoU, CE, OE, error de área); lo que sobra a ≤ 40 m y a > 40 m del borde de la referencia;
  lo que falta, y bajo humo;
- catálogo de lo que sobra a > 40 m: por trozo, tamaño, nivel, clase de WorldCover y si es orilla de agua;
- fuego activo: lo que cae dentro de la referencia y lo que cae lejos (> 100 m).

Regla enchufable (`--regla ruta.py:funcion`): `funcion(scene, detections)` recibe la escena cargada
(wildfire.core.scene.Scene) y el dict de detecciones del núcleo ("active_fire", "burned_area", "smoke"), y
devuelve la nueva máscara de área quemada (ndarray bool con la forma de la escena) o un dict con
"burned_area" y/o "active_fire". La batería mide lo que cambia frente al análisis de hoy: ha de lo que sobra
quitadas y ha del quemado de la referencia perdidas, en % de lo que el análisis de hoy acierta (el criterio
del 1 % de R05). Ejemplo: `--regla ../research/prototipos/r25-madrid/regla_ejemplo.py:sin_trozos_posibles`.

Uso (desde backend/):
    uv run python ../research/prototipos/r25-madrid/bateria.py [--regla R] [--incendios id ...]
        [--formatos png-lineal ...] [--cli] [--miniaturas] [--salida ruta.json]
"""

import argparse
import importlib.util
import json
import math
import sys
import tempfile
import time
import warnings
from pathlib import Path

import numpy as np
import rasterio
from PIL import Image, ImageDraw
from pyproj import Transformer
from scipy import ndimage as ndi

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "backend"))
warnings.filterwarnings("ignore")

from comun import AQUI, CLASES_WC, DATOS, EMS_ACTIVACIONES, a_malla, effis_todos, fraccion, incendios  # noqa: E402
from tests.acceptance import r09_ref  # noqa: E402
from wildfire.core.detectors import LEVEL_CODES, REGISTRY, DetectionContext, check_requirements  # noqa: E402
from wildfire.inputs import InputFile, load  # noqa: E402

# Los formatos del encargo: nombre del caso de generar_casos.py, extensión y metros por píxel.
FORMATOS = (("png-lineal", "png", 20), ("cb-por-defecto", "png", 20), ("cb-por-defecto-jpg", "jpg", 20),
            ("cb-por-defecto-60m", "png", 60))
BORDE_M = 40  # lo que sobra o falta a ≤ 40 m del borde de la referencia es ambiguo (R09); a 60 m, el píxel vecino
AJENA_M = 100  # a ≤ 100 m de otro incendio: quemado real de otro (R05, «fuera de EMS»)
FUEGO_LEJOS_M = 100
ORILLA_M = 100  # un trozo es orilla si la mitad de sus píxeles está a ≤ 100 m del agua de WorldCover
EIGHT = np.ones((3, 3), bool)
MINIATURAS = AQUI / "miniaturas"
MINI_POR_ESCENA, MINI_LADO = 2, 128


def detectar(scene):
    """Los detectores en el orden del registro, como `wildfire.core.analysis.analyze`."""
    dets = {}
    for d in REGISTRY:
        r = check_requirements(d, scene) or d.detect(scene, DetectionContext(detections=dict(dets)))
        if hasattr(r, "mask"):
            dets[d.kind] = r
    return dets


def cargar_regla(texto):
    ruta, nombre = texto.rsplit(":", 1)
    spec = importlib.util.spec_from_file_location(Path(ruta).stem, ruta)
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(Path(ruta).resolve().parent))
    spec.loader.exec_module(mod)
    return getattr(mod, nombre)


def distancia_m(mascara, T):
    """Distancia en metros de cada píxel a la máscara (0 dentro)."""
    lados = (math.hypot(T.b, T.e), math.hypot(T.a, T.d))
    if not mascara.any():
        return np.full(mascara.shape, np.inf)
    return ndi.distance_transform_edt(~mascara, sampling=lados)


def muestrear(wc, T_wc, T, forma):
    """WorldCover (malla de la escena a 20 m) en el centro de cada píxel de la malla del caso."""
    filas, cols = np.mgrid[0:forma[0], 0:forma[1]] + 0.5
    x, y = T * (cols, filas)
    c, f = ~T_wc * (x, y)
    f, c = np.clip(np.floor(f).astype(int), 0, wc.shape[0] - 1), np.clip(np.floor(c).astype(int), 0, wc.shape[1] - 1)
    return wc[f, c]


def ha(n, px_ha):
    return round(float(n) * px_ha, 2)


def tipos(sobra, wc, agua_cerca, futuro):
    """Los trozos (8-vecindad) de `sobra`: etiquetas, tamaños, cuenta por clase de WorldCover, clase mayoritaria y
    tipo (arderá después, orilla de agua o la clase mayoritaria)."""
    lab, n = ndi.label(sobra, EIGHT)
    idx = lab[sobra]
    tam = np.bincount(idx, minlength=n + 1)[1:]
    orilla = np.bincount(idx, weights=agua_cerca[sobra], minlength=n + 1)[1:] >= 0.5 * tam
    fut = np.bincount(idx, weights=futuro[sobra], minlength=n + 1)[1:] >= 0.5 * tam
    clases = sorted(CLASES_WC)
    cuenta = np.stack([np.bincount(idx, weights=(wc[sobra] == c), minlength=n + 1)[1:] for c in clases])
    mayor = np.array(clases)[cuenta.argmax(0)] if n else np.zeros(0, int)
    tipo = np.where(fut, "arderá después (EFFIS)",
                    np.where(orilla, "orilla de agua", [CLASES_WC[c] for c in mayor]))
    return lab, idx, tam, cuenta, mayor, tipo


def catalogo(sobra, det, wc, agua_cerca, futuro, px_ha, T, crs, n_max=10):
    """Lo que sobra a > 40 m del borde, por trozo (8-vecindad): tamaño, nivel, WorldCover y orilla."""
    if not sobra.any():
        return {"trozos": 0, "ha": 0.0}, []
    lab, idx, tam, cuenta, mayor, tipo = tipos(sobra, wc, agua_cerca, futuro)
    n, clases = tam.size, sorted(CLASES_WC)
    prob = np.bincount(idx, weights=(det.level[sobra] == LEVEL_CODES["high"]), minlength=n + 1)[1:]
    cierre = det.reason_masks.get("gap_filled", np.zeros_like(sobra))[sobra]
    cierre_n = np.bincount(idx, weights=cierre, minlength=n + 1)[1:]
    tam_ha = tam * px_ha
    resumen = {
        "trozos": int(n), "ha": round(float(tam_ha.sum()), 2),
        "probable_pct": round(100 * prob.sum() / tam.sum(), 1),
        "cierre_pct": round(100 * cierre_n.sum() / tam.sum(), 1),
        "menos_de_1ha": {"trozos_pct": round(100 * float((tam_ha < 1).mean()), 1),
                         "ha": round(float(tam_ha[tam_ha < 1].sum()), 2)},
        "por_tamano_ha": {k: round(float(tam_ha[m].sum()), 2) for k, m in
                          (("<1", tam_ha < 1), ("1-5", (tam_ha >= 1) & (tam_ha < 5)), (">=5", tam_ha >= 5))},
        "por_tipo_ha": {t: round(float(tam_ha[tipo == t].sum()), 2) for t in sorted(set(tipo))},
        "por_worldcover_ha": {CLASES_WC[c]: round(float(cuenta[i].sum() * px_ha), 2)
                              for i, c in enumerate(clases) if cuenta[i].sum()},
        "todo_posible_ha": round(float(tam_ha[prob == 0].sum()), 2),
    }
    orden = np.argsort(-tam)[:n_max]
    centros = ndi.center_of_mass(sobra, lab, orden + 1)
    to = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
    trozos = []
    for i, (f, c) in zip(orden, centros, strict=True):
        lon, lat = to.transform(*(T * (c + 0.5, f + 0.5)))
        trozos.append({"ha": round(float(tam_ha[i]), 2), "probable_pct": round(100 * prob[i] / tam[i], 1),
                       "tipo": str(tipo[i]), "worldcover": CLASES_WC[int(mayor[i])],
                       "lat": round(lat, 5), "lon": round(lon, 5), "fila": round(f), "col": round(c)})
    return resumen, trozos


def fuego(mascara, v):
    """El fuego activo: lo que cae en la referencia, lo que cae lejos y, con EMS, las llamas que ve a 40 m."""
    ref, dominio = v["ref"], v["dominio"]
    lejos = mascara & dominio & (v["dist_ref"] > FUEGO_LEJOS_M)
    lab, n = ndi.label(lejos, EIGHT)
    out = {"px": int(mascara.sum()), "ha": ha(mascara.sum(), v["px_ha"]),
           "en_referencia_px": int((mascara & ref).sum()), "lejos_px": int(lejos.sum()), "lejos_trozos": int(n)}
    if v["ems_t"] is not None and len(v["ems_t"]["flames_px"]):
        h = r09_ref.hotspot_metrics(mascara, v["ems_t"], radii=(40,))
        out["llamas_ems"] = {"n": h["n_ref"], "vistas_40m": round(h[40]["recall"] * h["n_ref"])}
    return out


def medir(burned, det, smoke, v, n_max=10):
    """Las cifras de una máscara de área quemada frente a la referencia de la vista `v`."""
    ref, dom, px_ha = v["ref"], v["dominio"], v["px_ha"]
    pred = burned & dom
    sobra, falta = pred & ~ref, ref & ~burned
    m = r09_ref.burned_area_metrics(burned, {"domain": dom, "burned": ref, "a_ref_ha": v["a_ref_ha"],
                                             "px_m": v["px_m"]})
    lejos = sobra & ~v["borde"]
    resumen, trozos = catalogo(lejos, det, v["wc"], v["agua_cerca"], v["futuro"], px_ha, v["T"], v["crs"], n_max)
    return {
        "iou": round(m["iou"], 4) if ref.any() else None, "ce": round(m["ce"], 4) if pred.any() else None,
        "oe": round(m["oe"], 4) if ref.any() else None,
        "error_area_pct": round(m["area_err_pct"], 2) if v["a_ref_ha"] else None,
        "detectado_ha": ha(pred.sum(), px_ha), "referencia_ha": round(v["a_ref_ha"], 2),
        "acierto_ha": ha((pred & ref).sum(), px_ha),
        "sobra_ha": ha(sobra.sum(), px_ha), "sobra_borde_ha": ha((sobra & ~lejos).sum(), px_ha),
        "sobra_lejos_ha": ha(lejos.sum(), px_ha),
        "falta_ha": ha(falta.sum(), px_ha), "falta_bajo_humo_ha": ha((falta & smoke).sum(), px_ha),
        "fuera_del_dominio_ha": ha((burned & ~dom).sum(), px_ha),
        "catalogo": resumen, "trozos": trozos,
    }, lejos


def comparar(base, nueva, v):
    """Lo que cambia la regla: lo que sobra quitado y el quemado de la referencia perdido."""
    ref, dom, px_ha = v["ref"], v["dominio"], v["px_ha"]
    sobra_b, sobra_n = base & dom & ~ref, nueva & dom & ~ref
    lejos = ~v["borde"]
    acierto = base & dom & ref
    perdido = acierto & ~nueva
    return {
        "sobra_quitada_ha": ha((sobra_b & ~nueva).sum(), px_ha),
        "sobra_lejos_quitada_ha": ha((sobra_b & ~nueva & lejos).sum(), px_ha),
        "sobra_anadida_ha": ha((sobra_n & ~base).sum(), px_ha),
        "referencia_perdida_ha": ha(perdido.sum(), px_ha),
        "referencia_ganada_ha": ha((nueva & dom & ref & ~base).sum(), px_ha),
        "referencia_perdida_pct": round(100 * perdido.sum() / acierto.sum(), 3) if acierto.any() else None,
        "fuera_del_dominio_quitada_ha": ha((base & ~dom & ~nueva).sum(), px_ha),
    }


def vista(inc, esc, carpeta, scene_valid):
    """Referencia, dominio y capas auxiliares en la malla del caso."""
    T, crs, forma = r09_ref.case_grid(carpeta)
    crs = str(crs)
    px_m = math.sqrt(abs(T.determinant))
    px_ha = px_m ** 2 / 1e4
    fecha = esc["fecha"]
    todos = effis_todos()
    propios = [a["geom"] for a in todos if a["id"] in inc["effis"]]
    antes = [a["geom"] for a in todos if a["id"] not in inc["effis"] and a["firedate"][:10] < fecha]
    despues = [a["geom"] for a in todos if a["id"] not in inc["effis"] and a["firedate"][:10] >= fecha]
    ajena = distancia_m(a_malla(antes, T, crs, forma, True), T) <= AJENA_M
    frac = fraccion(propios, T, crs, forma)
    control = esc["papel"] == "control"
    dominio = scene_valid & ~ajena
    fuente, ems_t = "EFFIS", None
    if control:
        ref = np.zeros(forma, bool)
        a_ref = 0.0
        futuro = (frac > 0) | a_malla(despues, T, crs, forma, True)
    else:
        ref = (frac >= 0.5) & dominio
        a_ref = float(frac[dominio].sum()) * px_ha
        futuro = a_malla(despues, T, crs, forma, True)
        if esc.get("ems"):
            r09_ref.EMS = EMS_ACTIVACIONES[inc["ems_activacion"]]
            t = r09_ref.ems_ground_truth_on((T, crs, forma), esc["ems"], dominio)
            dominio, ref, a_ref, fuente = t["domain"], t["burned"], t["a_ref_ha"], "EMS " + "+".join(esc["ems"])
            ems_t = t
    with rasterio.open(DATOS / inc["id"] / "worldcover.tif") as s:
        wc = muestrear(s.read(1), s.transform, T, forma)
    return {"T": T, "crs": crs, "forma": forma, "px_m": px_m, "px_ha": px_ha, "ref": ref, "dominio": dominio,
            "a_ref_ha": a_ref, "fuente": fuente, "frac_effis": frac, "ajena": ajena, "futuro": futuro & ~ref,
            "wc": wc, "agua_cerca": distancia_m(wc == 80, T) <= ORILLA_M,
            "dist_ref": distancia_m(ref, T), "ems_t": ems_t,
            "borde": distancia_m(ref, T) <= max(BORDE_M, px_m)}


def miniatura(carpeta, ext, burned, ref, trozo, nombre):
    tc, sw = (np.asarray(Image.open(carpeta / f"{n}.{ext}").convert("RGB")) for n in ("true_color", "swir"))
    h, w = burned.shape
    f0 = int(np.clip(trozo["fila"] - MINI_LADO // 2, 0, max(h - MINI_LADO, 0)))
    c0 = int(np.clip(trozo["col"] - MINI_LADO // 2, 0, max(w - MINI_LADO, 0)))
    sl = (slice(f0, f0 + MINI_LADO), slice(c0, c0 + MINI_LADO))
    borde_det = burned[sl] & ~ndi.binary_erosion(burned[sl], EIGHT)
    borde_ref = ref[sl] & ~ndi.binary_erosion(ref[sl], EIGHT)
    paneles = []
    for img in (tc, sw):
        p = img[sl].copy()
        p[borde_ref] = (0, 255, 255)
        p[borde_det] = (255, 255, 0)
        paneles.append(p)
    im = Image.fromarray(np.concatenate(paneles, axis=1)).resize((MINI_LADO * 4, MINI_LADO * 2), Image.NEAREST)
    ImageDraw.Draw(im).text((3, 2), f"{trozo['ha']} ha, {trozo['tipo']}, probable {trozo['probable_pct']} %",
                            fill=(255, 255, 255))
    MINIATURAS.mkdir(exist_ok=True)
    im.save(MINIATURAS / nombre, optimize=True)


def comparar_effis_ems(inc, esc, carpeta, scene_valid):
    """EFFIS frente a EMS de la misma adquisición, en el dominio de EMS: cuánto más grueso es EFFIS."""
    v = vista(inc, esc, carpeta, scene_valid)
    effis = (v["frac_effis"] >= 0.5) & v["dominio"]
    ems = v["ref"]
    inter, union = (effis & ems).sum(), (effis | ems).sum()
    return {"ems_ha": ha(ems.sum(), v["px_ha"]), "effis_ha": ha(effis.sum(), v["px_ha"]),
            "iou": round(inter / union, 4) if union else None,
            "effis_fuera_de_ems_ha": ha((effis & ~ems).sum(), v["px_ha"]),
            "ems_fuera_de_effis_ha": ha((ems & ~effis).sum(), v["px_ha"])}


def correr_cli(carpeta, ext, escala, dets):
    from tests.acceptance.cases import Case, layer_mask, run_cli  # importa pytest: solo con --cli

    caso = Case(carpeta.name, carpeta, ext)
    with tempfile.TemporaryDirectory() as tmp:
        t0 = time.perf_counter()
        analysis = run_cli(caso, Path(tmp), escala)
        segundos = time.perf_counter() - t0
    difiere = {k: int((layer_mask(analysis, k) != dets[k].mask).sum()) for k in dets}
    return {"segundos": round(segundos, 2), "px_distintos_del_nucleo": difiere}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--regla", help="ruta.py:funcion")
    p.add_argument("--incendios", nargs="*")
    p.add_argument("--formatos", nargs="*", default=[f[0] for f in FORMATOS])
    p.add_argument("--cli", action="store_true", help="correr también la CLI y comparar sus contornos")
    p.add_argument("--miniaturas", action="store_true")
    p.add_argument("--salida", type=Path)
    p.add_argument("--lista", type=Path, default=AQUI / "incendios.json",
                   help="incendios y escenas; incendios_sierra.json mide Sierra Oeste y Tres Cantos como R05")
    a = p.parse_args()
    regla = cargar_regla(a.regla) if a.regla else None
    sufijo = "" if a.lista.name == "incendios.json" else "-" + a.lista.stem.removeprefix("incendios_")
    salida = a.salida or AQUI / ("resultados" + ("" if regla is None else f"-{a.regla.rsplit(':', 1)[1]}") + sufijo + ".json")
    filas, extras = [], {}
    for inc in incendios(lista=a.lista):
        if a.incendios and inc["id"] not in a.incendios:
            continue
        for esc in inc["escenas"]:
            casos = DATOS / inc["id"] / "casos" / esc["fecha"]
            if not casos.exists():
                print(f"falta {casos}: corre preparar.py", flush=True)
                continue
            for nombre, ext, res in FORMATOS:
                if nombre not in a.formatos:
                    continue
                carpeta = casos / nombre
                for escala in (None, float(res)):
                    t0 = time.perf_counter()
                    scene = load([InputFile(f.name, f.read_bytes())
                                  for f in (carpeta / f"true_color.{ext}", carpeta / f"swir.{ext}")], escala)
                    dets = detectar(scene)
                    segundos = time.perf_counter() - t0
                    v = vista(inc, esc, carpeta, scene.valid)
                    burned, fire = dets["burned_area"].mask, dets["active_fire"].mask
                    smoke = dets["smoke"].mask if "smoke" in dets else np.zeros_like(burned)
                    clave = f"{inc['id']}/{esc['fecha']}/{nombre}@{'sin-escala' if escala is None else f'{escala:g}m'}"
                    cifras, _ = medir(burned, dets["burned_area"], smoke, v, 10 if nombre == "png-lineal" else 3)
                    fila = {"clave": clave, "incendio": inc["id"], "fecha": esc["fecha"], "papel": esc["papel"],
                            "aparte": esc.get("aparte"), "muestra": esc.get("muestra"),
                            "formato": nombre, "escala_m": escala, "referencia": v["fuente"],
                            "segundos_carga_y_detectores": round(segundos, 2), **cifras,
                            "fuego": fuego(fire, v),
                            "avisos": list(dets["burned_area"].warnings)}
                    if a.cli:
                        fila["cli"] = correr_cli(carpeta, ext, escala, dets)
                    if regla is not None:
                        nueva = regla(scene, dets)
                        nueva = nueva if isinstance(nueva, dict) else {"burned_area": nueva}
                        nb = np.asarray(nueva.get("burned_area", burned), bool)
                        fila["regla"] = comparar(burned, nb, v)
                        if "active_fire" in nueva:
                            nf = np.asarray(nueva["active_fire"], bool)
                            fila["regla"]["fuego"] = fuego(nf, v)
                    if a.miniaturas and nombre == "png-lineal" and escala == res and regla is None and not esc.get("aparte"):
                        for i, t in enumerate(cifras["trozos"][:MINI_POR_ESCENA]):
                            n = f"{inc['id']}_{esc['fecha']}{'_ems' if esc.get('ems') else ''}_{i + 1}.png"
                            miniatura(carpeta, ext, burned, v["ref"], t, n)
                            t["miniatura"] = f"miniaturas/{n}"
                    if esc.get("ems") and nombre == "png-lineal" and escala == res:
                        extras[f"{inc['id']}/{esc['fecha']}"] = comparar_effis_ems(inc, esc, carpeta, scene.valid)
                    filas.append(fila)
                    c = fila["catalogo"]
                    print(f"{clave}: {fila['referencia']} IoU {fila['iou']} CE {fila['ce']} OE {fila['oe']} "
                          f"sobra lejos {fila['sobra_lejos_ha']} ha ({c.get('trozos', 0)} trozos) "
                          f"fuego {fila['fuego']['px']} px, lejos {fila['fuego']['lejos_px']} px"
                          + (f", llamas EMS {fila['fuego']['llamas_ems']['vistas_40m']}/{fila['fuego']['llamas_ems']['n']}"
                             if "llamas_ems" in fila["fuego"] else "")
                          + (f" | regla quita {fila['regla']['sobra_quitada_ha']} ha, pierde "
                             f"{fila['regla']['referencia_perdida_pct']} %" if regla else ""), flush=True)
    salida.write_text(json.dumps({"filas": filas, "effis_frente_a_ems": extras,
                                  "regla": a.regla, "formatos": a.formatos}, indent=1, ensure_ascii=False))
    print(f"escrito {salida}")


if __name__ == "__main__":
    main()
