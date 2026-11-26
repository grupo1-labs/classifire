"""R33 verificación adversaria: intenta romper `sam2-agua-oscura` (y mira `clasif_trozo_estricto` y orilla_estricta
en lo mismo) con perturbaciones sintéticas del par de 8 bits, hechas ANTES de ver cómo responden las reglas.

Perturbaciones (sobre las imágenes de 8 bits; la SWIR es B12-B8A-B04). Las regiones salen del caso sin tocar:
W = el agua de SAM 2; R = el quemado de referencia que F1 acierta, a > 500 m del fuego activo y a ≤ 300 m de W.
- control: el par vuelto a guardar (mismo formato: PNG o JPEG 90 4:2:0), sin cambios;
- ceniza: R muy oscuro (True Color × 0,45, SWIR × 0,40): la ceniza negra junto al agua (R29);
- humo: un velo sobre W y 1,5 km alrededor (True Color 45 % hacia (205, 205, 215); B04 30 % y B8A 10 % hacia 205);
- ceniza+humo: las dos;
- sombra: toda la tierra a ≤ 400 m de W en sombra (True Color × (0,30; 0,33; 0,45), SWIR × 0,30);
- swir07 / tc14: otra ganancia del render (SWIR × 0,7; True Color × 1,4);
- recorte600 / recorte300: una ventana de 600 o 300 px centrada en R.
Más duras, añadidas tras la primera tanda: ceniza-negra (R × 0,30 / 0,22, B12 < 0,05), ceniza-negra-1km (lo mismo
en todo el quemado acertado a ≤ 1 km de W) y sombra-quemada (la sombra solo sobre R).
Para cada una: F1 de la app sobre el par perturbado (la base), SAM 2 otra vez y las reglas; la pérdida es la del
quemado de referencia que esa base acierta (la puerta: ≤ 1 %).

Uso (MINIPC, desde backend/, venv de R33; los pares perturbados van a data/external/r33-vision/verificacion/romper/):
    V=../data/external/r33-vision/venv/bin/python
    $V ../research/prototipos/r33-vision-agua/verificacion/romper.py <bateria> <id> <escala|sin> [pert ...] >> salida.jsonl
"""
import json
import sys
import time
from pathlib import Path

import numpy as np
from scipy import ndimage as ndi

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import verif as V  # noqa: E402

SALIDA = V.EXT / "r33-vision/verificacion/romper"
R1KM = [None]
PERTURBACIONES = ("control", "ceniza", "humo", "ceniza+humo", "sombra", "swir07", "tc14", "recorte600", "recorte300")
# Añadidas después de la primera tanda (15:35), más duras: la ceniza negra (B12 < 0,05) junto al agua y lejos de ella
EXTRA = ("ceniza-negra", "ceniza-negra-1km", "sombra-quemada")


def _leer(q):
    from PIL import Image
    with Image.open(q) as im:
        return np.asarray(im.convert("RGB")).astype(np.float32)


def _guardar(arr, q):
    from PIL import Image
    im = Image.fromarray(np.clip(np.rint(arr), 0, 255).astype(np.uint8))
    if q.suffix == ".jpg":
        im.save(q, quality=90, subsampling=2)
    else:
        im.save(q)


def verdad(bateria, cid, escala, carpeta, entrada, forma, valid):
    """(T, real, sobra, cerca) en la rejilla del caso: propia en «lagos»/«oficial», de la caché del arnés si no."""
    if entrada is not None:
        T, crs = V.rejilla_de_bandas(V.REPO / entrada["bandas"], forma)
        real = V.referencia_propia(V.REPO / entrada["referencia"], T, crs, forma) & valid
        sobra = valid & (V.dist_m(real, T) > 100.0)
        z = V.cache_arnes(bateria, cid, escala)
        cs = [z[k] for k in z if k.startswith("cerca__")] if z is not None else [V.scl_agua_cerca(V.REPO / entrada["bandas"], T, crs, forma)]
        return T, real, sobra, np.logical_or.reduce(cs)
    from rasterio.transform import Affine
    z = V.cache_arnes(bateria, cid, escala)
    cs = [z[k] for k in z if k.startswith("cerca__")]
    return Affine(*z["T"].tolist()), z["real"], z["sobra"], np.logical_or.reduce(cs)


def perturbar(nombre, tc, sw, W, R, d_agua_m, valid):
    """(tc, sw, ventana o None) perturbados. tc, sw: float32 (alto, ancho, 3) en 0–255."""
    tc, sw = tc.copy(), sw.copy()
    if nombre in ("ceniza", "ceniza+humo"):
        tc[R] *= 0.45
        sw[R] *= 0.40
    if nombre == "ceniza-negra":
        tc[R] *= 0.30
        sw[R] *= 0.22
    if nombre == "ceniza-negra-1km":  # todo el quemado que F1 acierta a ≤ 1 km del agua y lejos del fuego
        R1 = R1KM[0]
        tc[R1] *= 0.30
        sw[R1] *= 0.22
    if nombre == "sombra-quemada":
        tc[R] *= np.array([0.30, 0.33, 0.45], np.float32)
        sw[R] *= 0.30
    if nombre in ("humo", "ceniza+humo"):
        H = d_agua_m <= 1500.0
        tc[H] = tc[H] * 0.55 + 0.45 * np.array([205, 205, 215], np.float32)
        sw[H, 2] = sw[H, 2] * 0.7 + 0.3 * 205
        sw[H, 1] = sw[H, 1] * 0.9 + 0.1 * 205
    if nombre == "sombra":
        L = (d_agua_m > 0) & (d_agua_m <= 400.0) & ~W & valid
        tc[L] *= np.array([0.30, 0.33, 0.45], np.float32)
        sw[L] *= 0.30
    if nombre == "swir07":
        sw *= 0.7
    if nombre == "tc14":
        tc *= 1.4
    ventana = None
    if nombre.startswith("recorte"):
        lado = int(nombre[7:])
        cy, cx = (int(np.median(i)) for i in np.nonzero(R)) if R.any() else (tc.shape[0] // 2, tc.shape[1] // 2)
        y0 = int(np.clip(cy - lado // 2, 0, max(tc.shape[0] - lado, 0)))
        x0 = int(np.clip(cx - lado // 2, 0, max(tc.shape[1] - lado, 0)))
        ventana = (slice(y0, y0 + lado), slice(x0, x0 + lado))
        tc, sw = tc[ventana], sw[ventana]
    return np.clip(tc, 0, 255), np.clip(sw, 0, 255), ventana


def evaluar(bateria, cid, escala, perts, hilos=4):
    carpeta, entrada = V.carpeta_de(bateria, cid)
    tc0, sw0 = V._par(carpeta)
    scene0, dets0 = V.escena(carpeta, escala)
    f1_0, fuego0 = dets0["burned_area"].mask, dets0["active_fire"].mask
    forma, valid = f1_0.shape, np.asarray(scene0.valid)
    T, real, sobra, cerca = verdad(bateria, cid, escala, carpeta, entrada, forma, valid)
    agua0 = V.mascara_congelada(carpeta, forma)
    if agua0 is None:
        agua0 = V.sam2_agua(scene0, tc0, hilos)[0]
    d_agua_m = V.dist_m(agua0, T)
    esc = scene0.filter_scale_m
    lejos = (ndi.distance_transform_edt(~fuego0) * esc > 500.0) if fuego0.any() else np.ones(forma, bool)
    R = real & f1_0 & lejos & (d_agua_m > 0) & (d_agua_m <= 300.0)
    R1KM[0] = real & f1_0 & lejos & (d_agua_m > 0) & (d_agua_m <= 1000.0)
    px_ha = abs(T.determinant) / 1e4
    tc8, sw8 = _leer(tc0), _leer(sw0)
    if tc8.shape[:2] != forma or sw8.shape[:2] != forma:
        raise ValueError(f"el par no mide como la escena: {tc8.shape} {sw8.shape} {forma}")
    for p in perts:
        t0 = time.perf_counter()
        tc, sw, ventana = perturbar(p, tc8, sw8, agua0, R, d_agua_m, valid)
        dst = SALIDA / bateria / cid.replace("/", "__").replace(":", "_") / f"{p}@{'sin' if escala is None else int(escala)}"
        dst.mkdir(parents=True, exist_ok=True)
        qtc, qsw = dst / f"true_color{tc0.suffix}", dst / f"swir{sw0.suffix}"
        _guardar(tc, qtc)
        _guardar(sw, qsw)
        sc, dets = V.escena(dst, escala, qtc, qsw)
        f1, fuego = dets["burned_area"].mask, dets["active_fire"].mask
        rl, sb, ce = (real, sobra, cerca) if ventana is None else (real[ventana], sobra[ventana], cerca[ventana])
        supuesto = bool(sc.true_color_render_assumed or sc.swir_render_assumed)
        agua, info = V.sam2_agua(sc, qtc, hilos)
        zona = agua & (np.asarray(sc.bands["B12"], np.float32) < V.OSCURA_B12)
        f1e = f1 if supuesto else V.comun.cadena(sc, fuego, **V.S.ganchos_orilla_estricta())
        fila = dict(bateria=bateria, caso=cid, escala=escala or "sin", perturbacion=p, forma=list(f1.shape),
                    render_supuesto=supuesto, render=dict(tc=str(getattr(sc, "true_color_render", "")),
                                                          swir=str(getattr(sc, "swir_render", ""))),
                    R_ha=round(float(R.sum() * px_ha), 2), f1_ha=round(float(f1.sum() * px_ha), 2),
                    f1_acierta_ha=round(float((f1 & rl).sum() * px_ha), 2), sam2=dict(info, agua_px=int(agua.sum()),
                                                                                       zona_px=int(zona.sum())))
        res = {}
        for modo, base in (("sola", f1), ("sumada", f1e)):
            m = V.aplicar(sc, fuego, zona, modo == "sumada", supuesto)
            res[f"sam2-agua-oscura/{modo}"] = V.cifras(base, m, rl, sb, ce, px_ha)
        res["orilla_estricta"] = V.cifras(f1, f1e, rl, sb, ce, px_ha) if not supuesto else None
        try:
            import candidatas_v2 as C2  # R33 clasificador v2 (necesita scikit-learn)
            m = V.comun.cadena(sc, fuego, **C2._fabrica("umbral_estricto")(None))
            res["clasif_trozo_estricto/sola"] = V.cifras(f1, m, rl, sb, ce, px_ha)
        except ImportError as e:
            res["clasif_trozo_estricto/sola"] = f"sin medir: {e}"
        fila["reglas"] = res
        fila["segundos"] = round(time.perf_counter() - t0, 1)
        print(json.dumps(fila, ensure_ascii=False), flush=True)


def main():
    sys.path.insert(0, str(V.P / "r33-vision-agua/clasificador"))
    a = sys.argv[1:]
    if len(a) < 3:
        raise SystemExit(__doc__)
    bateria, cid, escala = a[0], a[1], (None if a[2] == "sin" else float(a[2]))
    evaluar(bateria, cid, escala, a[3:] or PERTURBACIONES)


if __name__ == "__main__":
    main()
