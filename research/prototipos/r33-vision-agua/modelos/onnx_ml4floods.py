"""R33: ml4floods sin torch. Exporta la U-Net a ONNX (minipc, venv de R33) y la corre con onnxruntime (cualquier máquina).

Exportar (minipc, una vez; escribe data/external/r33-vision/pesos/ml4floods/<variante>/model.onnx, ~31 MB):
    cd ~/indra-challenge/backend && ../data/external/r33-vision/venv/bin/python \
        ../research/prototipos/r33-vision-agua/modelos/onnx_ml4floods.py exportar
Medir con onnxruntime, sin torch (p. ej. en el portátil, desde backend/; el .onnx se copia a la misma ruta):
    uv run --with onnxruntime python ../research/prototipos/r33-vision-agua/modelos/onnx_ml4floods.py medir \
        <carpeta_caso> [--variante WF2_unetv2_bgriswirs] [--lados 3864 1932 1288] [--hilos 8] [--grande 9930 6141]
`medir` lee el par como la app, infiere y da los segundos (solo el modelo: reducir, inferir y subir) y, con
--comparar <npz de humo>, la concordancia con la máscara de torch. Con --grande, reescala el caso por vecino a ese
tamaño (como `arnes.py tiempo`) para estimar el par oficial.
"""
import argparse
import json
import resource
import sys
import time
from pathlib import Path

import numpy as np

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import inferir as I  # noqa: E402


def _onnx(variante):
    return I.PESOS / "ml4floods" / variante / "model.onnx"


def exportar():
    import torch
    for v in ("WF2_unetv2_rgbi", "WF2_unetv2_bgriswirs"):
        net = I._carga_ml4floods(v)
        n = net.dconv_down1[0].weight.shape[1]
        torch.onnx.export(net, torch.zeros(1, n, 256, 256), _onnx(v), input_names=["x"], output_names=["y"],
                          dynamic_axes={"x": {2: "h", 3: "w"}, "y": {2: "h", 3: "w"}}, opset_version=17, dynamo=False)
        print(_onnx(v), _onnx(v).stat().st_size // 2**20, "MB")


def _por_teselas(sesion, x, tesela=1024, borde=32, multiplo=8):
    """Como inferir._por_teselas, con numpy y onnxruntime. x (C, alto, ancho) → (2, alto, ancho) con sigmoide."""
    _, h, w = x.shape
    paso = tesela - 2 * borde
    out = np.zeros((2, h, w), np.float32)
    for y0 in range(0, h, paso):
        for x0 in range(0, w, paso):
            ya, xa = max(y0 - borde, 0), max(x0 - borde, 0)
            yb, xb = min(y0 + paso + borde, h), min(x0 + paso + borde, w)
            t = x[:, ya:yb, xa:xb]
            th, tw = t.shape[1:]
            t = np.pad(t, ((0, 0), (0, (-th) % multiplo), (0, (-tw) % multiplo)), mode="reflect")
            r = sesion.run(None, {"x": t[None].astype(np.float32)})[0][0, :, :th, :tw]
            ye, xe = min(y0 + paso, h), min(x0 + paso, w)
            out[:, y0:ye, x0:xe] = r[:, y0 - ya:ye - ya, x0 - xa:xe - xa]
    return 1 / (1 + np.exp(-out))


def correr(sesion, modelo, bandas, valid, lado):
    """(probabilidad del agua en la rejilla, segundos, factor): reducir, normalizar, inferir y subir."""
    t = time.perf_counter()
    f = I._factor(valid.shape, lado)
    x, mapeo = I.apilar(bandas, modelo, True)
    x = I.reducir(np.where(valid, x, 0).astype(np.float32), f)
    nombres = [u.split("←")[0] for u in mapeo]
    media = np.array([I.NORM_ML4FLOODS[n][0] for n in nombres], np.float32)[:, None, None]
    desv = np.array([I.NORM_ML4FLOODS[n][1] for n in nombres], np.float32)[:, None, None]
    p = _por_teselas(sesion, (x * 10000 - media) / (desv + 1e-6))[1]
    prob = np.where(valid, I.subir(p, valid.shape), 0)
    return prob, round(time.perf_counter() - t, 2), f


def medir(carpeta, variante, lados, hilos, grande=None, comparar=None):
    import onnxruntime as ort
    o = ort.SessionOptions()
    o.intra_op_num_threads = hilos
    sesion = ort.InferenceSession(str(_onnx(variante)), o, providers=["CPUExecutionProvider"])
    modelo = variante.replace("WF2_unetv2_", "ml4floods-")
    bandas, valid, _ = I.bandas_de_caso(carpeta)
    if grande:
        import cv2
        gr = lambda a: cv2.resize(a, (grande[0], grande[1]), interpolation=cv2.INTER_NEAREST)  # noqa: E731
        bandas, valid = {k: gr(v) for k, v in bandas.items()}, gr(valid.astype(np.uint8)) > 0
    for lado in lados:
        prob, s, f = correr(sesion, modelo, bandas, valid, lado)
        fila = dict(motor="onnxruntime", variante=variante, carpeta=str(carpeta), forma=list(valid.shape), lado_max=lado,
                    factor=f, hilos=hilos, segundos=s, agua_px=int((prob > 0.5).sum()),
                    ram_max_gb=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 2**20, 2))
        if comparar:
            ref = np.load(comparar)["prob"].astype(np.float32) > 0.5
            a = prob > 0.5
            fila["iou_con_torch"] = round(float((a & ref).sum() / max((a | ref).sum(), 1)), 4)
        print(json.dumps(fila), flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="orden", required=True)
    sub.add_parser("exportar")
    p = sub.add_parser("medir")
    p.add_argument("carpeta")
    p.add_argument("--variante", default="WF2_unetv2_bgriswirs")
    p.add_argument("--lados", type=int, nargs="+", default=[3864, 1932, 1288])
    p.add_argument("--hilos", type=int, default=8)
    p.add_argument("--grande", type=int, nargs=2, metavar=("ANCHO", "ALTO"))
    p.add_argument("--comparar")
    a = ap.parse_args()
    if a.orden == "exportar":
        exportar()
    else:
        medir(a.carpeta, a.variante, a.lados, a.hilos, a.grande, a.comparar)


if __name__ == "__main__":
    main()
