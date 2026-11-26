"""R33, clasificador: las muestras de entrenamiento (rasgos y etiqueta) de lo que marca la cadena de F1.

Para cada caso de entrenamiento se pasa la cadena (`comun.cadena`) con un gancho que solo mira: así los rasgos salen
de las MISMAS bandas y la misma máscara `q` (lo marcado antes de los trozos) que verá la candidata. Etiquetas:
  1 = orilla o vaso: q a ≤ 30 m del vaso de GSW (occurrence > 0 o max_extent) y a > 100 m del quemado de referencia;
  0 = quemado real (q dentro de la referencia, también junto al agua) o q a > 150 m del vaso;
  lo demás (30–150 m del vaso, o el anillo de 100 m de la referencia) no entra.
Casos: los sitios de sitios-entreno.json (oficial-10m a 10 m y cb-por-defecto-jpg a 20 m, sin escala) y Sierra Oeste
(diseño: la batería «sierra» del arnés, png-lineal y cb-por-defecto-jpg, sin escala). Nada de las baterías de prueba.

Uso, en el minipc, desde backend/ (con el venv de R33, que tiene scikit-learn):
  ../data/external/r33-vision/venv/bin/python ../research/prototipos/r33-vision-agua/clasificador/muestras.py [--procesos 3]
  → data/external/r33-vision/clasificador/muestras/<caso>.npz (X, y, tipo, d_agua) y muestras.jsonl (recuento)
"""
import argparse
import json
import sys
import traceback
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

AQUI = Path(__file__).resolve().parent
REPO = AQUI.parents[3]
P = REPO / "research/prototipos"
sys.path[:0] = [str(AQUI), str(P / "r32-agua-externa/arnes")]
DATOS = REPO / "data/external/r33-vision/clasificador"
MAX_POR_CLASE = 40000
POS_M, NEG_M, SOBRA_M = 30.0, 150.0, 100.0


def _arnes():
    import arnes
    return arnes


def _gsw(fuentes, T, crs, forma):
    """El vaso de GSW (occurrence > 0 o max_extent) en la rejilla del caso, por vecino más próximo."""
    import rasterio
    from rasterio.warp import Resampling, reproject
    vaso = np.zeros(forma, bool)
    for nombre in ("gsw_occurrence.tif", "gsw_max_extent.tif"):
        with rasterio.open(fuentes / nombre) as s:
            datos = (s.read(1, masked=True).filled(0) > 0).astype(np.uint8)
            out = np.zeros(forma, np.uint8)
            reproject(datos, out, src_transform=s.transform, src_crs=s.crs, dst_transform=T, dst_crs=crs,
                      resampling=Resampling.nearest)
        vaso |= out > 0
    return vaso


def casos():
    """[(id, grupo, tipo de fuente, datos)] de los casos de entrenamiento."""
    out = []
    for c in sorted((DATOS / "datos/casos").glob("*/*/*/caso.json")):
        carpeta = c.parent
        sitio = carpeta.parents[1].name
        out.append((f"{sitio}/{carpeta.parent.name}/{carpeta.name}", sitio, "nuevo", str(carpeta)))
    a = _arnes()
    for spec in a.casos_de("sierra"):
        if spec["escala"] is None and spec["formato"] in ("png-lineal", "cb-por-defecto-jpg"):
            out.append((f"sierra/{spec['id']}", "sierra-oeste", "sierra", spec))
    return out


def _capturar(scene, fuego):
    a = _arnes()
    visto = {}

    def mirar(b, q):
        visto["b"], visto["q"] = b, q.copy()
        return np.zeros_like(q)
    a.comun.cadena(scene, fuego, quitar_pixel=mirar)
    return visto["b"], visto["q"]


def muestra(args):
    cid, grupo, fuente, dato = args
    from rasgos import rasgos
    from scipy import ndimage as ndi
    a = _arnes()
    try:
        if fuente == "sierra":
            caso, verdad, _ = a.preparar(dato)
            scene, fuego, T, crs, forma = caso.scene, caso.fuego, caso.T, caso.crs, caso.forma
            real, sobra = verdad["real"], verdad["sobra"]
            fuentes = a.FUENTES / "sierra-oeste-2026"
        else:
            carpeta = Path(dato)
            escena = REPO / json.loads((carpeta / "caso.json").read_text())["escena"]
            meta = json.loads((escena / "metadatos.json").read_text())
            scene, dets = a.E.escena_de(carpeta, None)
            fuego = dets["active_fire"].mask
            T, crs, forma = a._rejilla(dict(carpeta=str(carpeta), bandas=str(escena / "bandas.tif")))
            ref = meta["escena"].get("referencia")
            if ref:
                a.CACHE = DATOS / "cache"  # lo rasterizado de mis referencias, en mi carpeta
                real = a._referencia_de_rejilla(REPO / ref, T, crs, forma) & scene.valid
                sobra = scene.valid & (a.distancia_m(real, T) > SOBRA_M)
            else:
                real, sobra = None, scene.valid.copy()
            fuentes = DATOS / "fuentes" / grupo
        b, q = _capturar(scene, fuego)
        px_m = abs(T[0])
        vaso = _gsw(fuentes, T, crs, forma)
        d_vaso = ndi.distance_transform_edt(~vaso) * px_m if vaso.any() else np.full(forma, 1e9)
        pos = q & sobra & (d_vaso <= POS_M)
        neg_real = q & real if real is not None else np.zeros(forma, bool)
        neg_lejos = q & sobra & (d_vaso > NEG_M) & ~neg_real
        rng = np.random.default_rng(abs(hash(cid)) % 2**32)
        partes, ys, tipos = [], [], []
        for m, y, t in ((pos, 1, 1), (neg_real, 0, 2), (neg_lejos, 0, 0)):
            idx = np.flatnonzero(m)
            if len(idx) > MAX_POR_CLASE:
                idx = rng.choice(idx, MAX_POR_CLASE, replace=False)
            sel = np.zeros(forma, bool)
            sel.flat[idx] = True
            partes.append((sel, y, t))
        donde = partes[0][0] | partes[1][0] | partes[2][0]
        X = rasgos(b, q, donde)
        y = np.zeros(donde.sum(), np.int8)
        tipo = np.zeros(donde.sum(), np.int8)
        orden = np.flatnonzero(donde)
        for sel, yy, t in partes:
            k = np.isin(orden, np.flatnonzero(sel))
            y[k], tipo[k] = yy, t
        salida = DATOS / "muestras" / (cid.replace("/", "__").replace(":", "_") + ".npz")
        salida.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(salida, X=X, y=y, tipo=tipo, grupo=np.array(grupo), px_m=np.array(px_m))
        return dict(id=cid, grupo=grupo, px_m=round(px_m, 2), q_px=int(q.sum()), pos=int(pos.sum()),
                    real=int(neg_real.sum()), lejos=int(neg_lejos.sum()), vaso_px=int(vaso.sum()),
                    pos_ha=round(float(pos.sum() * px_m ** 2 / 1e4), 2), real_ha=round(float(neg_real.sum() * px_m ** 2 / 1e4), 2))
    except Exception as err:  # noqa: BLE001  un caso que falla no para los demás
        return dict(id=cid, error=f"{type(err).__name__}: {err}", traza=traceback.format_exc()[-800:])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--procesos", type=int, default=3)
    p.add_argument("--solo", nargs="*")
    args = p.parse_args()
    lista = [c for c in casos() if not args.solo or any(s in c[0] for s in args.solo)]
    print(len(lista), "casos", flush=True)
    with ProcessPoolExecutor(args.procesos) as ex, open(DATOS / "muestras.jsonl", "a") as f:
        for r in ex.map(muestra, lista):
            print(json.dumps(r, ensure_ascii=False)[:400], flush=True)
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
