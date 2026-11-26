"""R32, avance: las dos reglas congeladas con la georreferencia que daría la app, en Ávila-Madrid, en el portátil.

El examen situó el par contra la L2A del mismo día (26 jul), que la app no tiene. La app lo sitúa con el extra
`registration`, contra la biblioteca de referencia (Sierra Oeste 16 jul). Este script mide si eso cambia algo:

1. registra el par como el extra (la biblioteca preparada; 3 veces, mediana);
2. compara esa georreferencia con la del examen (`../examen/madrid-avila/registro.json`), en metros, en 25 puntos;
3. lee las dos zonas congeladas con las dos georreferencias y cuenta los píxeles distintos;
4. pasa la cadena de F1 a la escala que pondría la app, sin regla y con cada regla, y mide la pérdida (puerta del 1 %)
   y lo marcado sobre el agua y en la orilla lejos de EMS, con las referencias del examen (`capas.npz`);
5. los tiempos: leer la zona, calcular la guarda del fuego (lo que la regla añade de cálculo) y la cadena con y sin
   regla, 3 veces cada uno, con la carga antes y después.

Solo modo «sola»: `orilla_estricta` no está en la app. Desde backend/:
    uv run python ../research/prototipos/r32-agua-externa/avance/app_georref.py
No toca nada congelado: usa `candidatas.candidatas()` tal cual. `fg.DESTINO` apunta a las fuentes de la huella entera
del avance del examen solo en este proceso (las carpetas comunes cubren el 95 % de Ávila-Madrid).
"""
import json
import statistics
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from PIL import Image
from pyproj import Transformer
from rasterio.transform import Affine
from scipy import ndimage as ndi

AQUI = Path(__file__).resolve().parent
R32 = AQUI.parent
REPO = R32.parents[2]
sys.path[:0] = [str(R32 / "reglas"), str(R32 / "fuentes-globales"), str(R32 / "examen")]
import candidatas as C  # noqa: E402
import examen as E  # noqa: E402
import fuentes_globales as fg  # noqa: E402

from wildfire.core.scene import DEFAULT_SWIR_COMPOSITE  # noqa: E402
from wildfire.registration import Registration, load_library, register  # noqa: E402

PAR = "madrid-avila"
fg.DESTINO = REPO / "data/external/r32-agua/examen/avance-r32/fuentes"  # solo en este proceso
CAPAS = REPO / "data/external/r32-agua/examen/avance-r32/madrid-avila/capas.npz"
REGLAS = ("gsw_quitar", "osm_quitar")


def carga():
    return open("/proc/loadavg").read().split()[:3]


def mediana(f, n=3):
    ts, r = [], None
    for _ in range(n):
        t = time.perf_counter()
        r = f()
        ts.append(time.perf_counter() - t)
    return [round(x, 3) for x in ts], round(statistics.median(ts), 3), r


def a_utm(crs, T, cols, rows):
    """Píxeles (continuos) → metros de la UTM 30N, pasando por lon/lat."""
    x, y = Affine(*T) * (cols, rows)
    lon, lat = Transformer.from_crs(crs, "EPSG:4326", always_xy=True).transform(x, y)
    return np.array(Transformer.from_crs("EPSG:4326", "EPSG:32630", always_xy=True).transform(lon, lat))


out = dict(par=PAR, sha256_candidatas=__import__("hashlib").sha256((R32 / "reglas/candidatas.py").read_bytes()).hexdigest(),
           carga_inicio=carga())
assert out["sha256_candidatas"].startswith("1c7c5496"), "candidatas.py no es la congelada"

# 1. el registro de la app
Image.MAX_IMAGE_PIXELS = None
tc_path, sw_path = E.archivos(PAR)
tc, sw = (np.asarray(Image.open(p).convert("RGB")) for p in (tc_path, sw_path))
forma = sw.shape[:2]
biblio = load_library()
assert not hasattr(biblio, "reason"), f"la biblioteca no está preparada: {biblio}"
ts_reg, m_reg, r = mediana(lambda: register(tc, sw, biblio, DEFAULT_SWIR_COMPOSITE))
assert isinstance(r, Registration), f"la app no registra el par: {r}"
app = dict(crs=r.crs, transform=list(r.transform)[:6], residuo_m=round(r.residual_m, 2), inliers=r.inliers,
           referencia=r.reference_scene, imagen=r.image, segundos=ts_reg, mediana_s=m_reg)
px_x, px_y, esquinas = E.escala_en_tierra(r.crs, r.transform, forma)
app |= dict(px_m_x=round(px_x, 3), px_m_y=round(px_y, 3), px_m=round((px_x + px_y) / 2, 3),  # como Ground.scale_m
            esquinas_lonlat=esquinas)
out["registro_app"] = app
print(json.dumps(app), flush=True)

# 2. la georreferencia de la app frente a la del examen, en 25 puntos de la imagen
ex = E.registro(PAR)
h, w = forma
cols, rows = (a.ravel() for a in np.meshgrid(np.linspace(0, w, 5), np.linspace(0, h, 5)))
d = np.linalg.norm(a_utm(r.crs, r.transform, cols, rows) - a_utm(ex["crs"], ex["transform"], cols, rows), axis=0)
out["app_frente_a_examen_m"] = dict(mediana=round(float(np.median(d)), 1), p90=round(float(np.percentile(d, 90)), 1),
                                    max=round(float(d.max()), 1), centro=round(float(d[12]), 1),
                                    px_m_examen=ex["px_m"], residuo_examen_m=ex["residuo_m"])
print(json.dumps(out["app_frente_a_examen_m"]), flush=True)

# 3. las zonas con las dos georreferencias
caso_app = SimpleNamespace(crs=r.crs, T=Affine(*r.transform), forma=forma, sitio=PAR)
caso_ex = SimpleNamespace(crs=ex["crs"], T=Affine(*ex["transform"]), forma=forma, sitio=PAR)
zonas = {}
for regla in REGLAS:
    nombre = regla.split("_")[0]
    za, ze = C.zona(nombre, caso_app), C.zona(nombre, caso_ex)
    zonas[regla] = za
    out.setdefault("zonas", {})[regla] = dict(px_app=int(za.sum()), px_examen=int(ze.sum()),
                                              px_distintos=int((za ^ ze).sum()),
                                              distintos_pct_de_la_zona=round(float((za ^ ze).sum() / max(ze.sum(), 1) * 100), 1))
print(json.dumps(out["zonas"]), flush=True)

# 4. la cadena a la escala de la app (la que pone `analyze` con georreferencia: la del suelo), sin regla y con cada una
del tc, sw
t = time.perf_counter()
scene, dets, _, _ = E.escena(PAR, app["px_m"])
out["carga_par_y_detectores_s"] = round(time.perf_counter() - t, 2)
fuego = np.asarray(dets["active_fire"].mask, bool)
caso_app.scene, caso_app.fuego = scene, fuego
fab = C.candidatas()
c = np.load(CAPAS)
real, conocido, conocida = c["real"], c["conocido"], c["wc80"] | c["gsw"]
px_ha = px_x * px_y / 1e4
cerca = ndi.distance_transform_edt(~conocida, sampling=(px_y, px_x)) <= E.AGUA_M
sobra = ndi.distance_transform_edt(~conocido, sampling=(px_y, px_x)) > E.SOBRA_M
del c


def ha(m):
    return round(float(m.sum() * px_ha), 2)


out["carga_antes_tiempos"] = carga()
ts_f1, m_f1, f1 = mediana(lambda: E.comun.cadena(scene, fuego))
app_mask = np.asarray(dets["burned_area"].mask, bool)
out["f1"] = dict(igual_app=bool((f1 == app_mask).all()), marcado_ha=ha(f1), acierta_ha=ha(f1 & real),
                 sobre_agua_conocida_ha=ha(f1 & conocida), orilla_lejos_ems_ha=ha(f1 & cerca & sobra),
                 cadena_s=ts_f1, cadena_mediana_s=m_f1)
print("f1", json.dumps(out["f1"]), flush=True)
b = dict(scale_m=scene.filter_scale_m, fire=fuego)
for regla in REGLAS:
    def leer(regla=regla):
        C._MEMO.clear()
        return fab[regla](caso_app)
    ts_leer, m_leer, _ = mediana(leer)  # la zona queda en C._MEMO para lo siguiente
    ts_guarda, m_guarda, _ = mediana(lambda regla=regla: fab[regla](caso_app)["no_cerrar"](b))  # ganchos nuevos: sin memo
    ts_cad, m_cad, m = mediana(lambda regla=regla: E.comun.cadena(scene, fuego, **fab[regla](caso_app)))
    perdido = (f1 & real & ~m).sum()
    out[regla] = dict(
        perdida_pct=round(float(perdido / max((f1 & real).sum(), 1) * 100), 4), perdida_ha=ha(f1 & real & ~m),
        quitada_ha=ha(f1 & ~m), anadida_ha=ha(m & ~f1), anadida_lejos_ems_ha=ha(m & ~f1 & sobra),
        queda_sobre_agua_conocida_ha=ha(m & conocida), queda_orilla_lejos_ems_ha=ha(m & cerca & sobra),
        leer_zona_s=ts_leer, leer_zona_mediana_s=m_leer, guarda_s=ts_guarda, guarda_mediana_s=m_guarda,
        cadena_s=ts_cad, cadena_mediana_s=m_cad, aplicar_mediana_s=round(m_cad - m_f1, 3))
    print(regla, json.dumps(out[regla]), flush=True)
out["carga_despues"] = carga()
out["escala_filtros_m"] = scene.filter_scale_m
(AQUI / "app-georref.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
print("escrito", AQUI / "app-georref.json")
