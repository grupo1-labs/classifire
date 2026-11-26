"""R33: el agua (y, si el modelo lo da, el vaso) con modelos de visión, desde lo que da el escenario 1.

Lo que recibe el modelo: el par de 8 bits (True Color B04-B03-B02 y SWIR B12-B8A-B04), leído como la app
(`wildfire.inputs.load` → `scene.bands`, reflectancia), o el `bandas.tif` del caso para comparar. El mapeo de
bandas de cada modelo está en MAPEO; lo que el par no trae se sustituye (SUSTITUTOS) y se dice.

Se ejecuta en el MINIPC con el venv de R33 (torch CPU), nunca con el de backend, desde backend/:

    cd ~/indra-challenge/backend
    V=../data/external/r33-vision/venv/bin/python
    $V ../research/prototipos/r33-vision-agua/modelos/inferir.py <modelo> <carpeta_caso> [--lado-max 4000] [--hilos 8] [--salida x.npz]
    $V ../research/prototipos/r33-vision-agua/modelos/inferir.py <modelo> --bandas <bandas.tif> [--sustituir]

Modelos: ml4floods-rgbi, ml4floods-bgriswirs, omniwatermask (base), omniwatermask-nano, sam2 (las semillas de sam2 salen de una regla de
agua oscura en B8A y B12 sobre el propio par). Pesos en data/external/r33-vision/pesos (minipc).

Desde Python:
    inferir(modelo, carpeta_caso, lado_max=4000)   -> dict(prob, agua, vaso, segundos, factor, mapeo)
    inferir_bandas(modelo, bandas_tif, lado_max=4000, sustituir=False) -> lo mismo desde el GeoTIFF
    inferir_ventanas(modelo, bandas, valid, f1)    -> ml4floods a resolución completa solo en las teselas de 256 px
                                                      donde F1 marca algo junto a agua oscura (teselas_junto)
`prob` es la probabilidad del agua en la rejilla del caso (float32); `agua` = prob > 0,5; `vaso` es None salvo en
sam2 (la mayor de sus tres máscaras que cubre la semilla sin pasar de 4 veces el agua: el candidato a embalse con su vaso).
`lado_max`: se infiere con el lado mayor ≤ lado_max (reducción entera por área) y la probabilidad se sube bilineal.
"""
import argparse
import math
import sys
import time
from pathlib import Path

import numpy as np

AQUI = Path(__file__).resolve().parent
REPO = AQUI.parents[3]
sys.path.insert(0, str(REPO / "backend/src"))
PESOS = REPO / "data/external/r33-vision/pesos"

# Lo que pide cada modelo, en su orden. El par trae B02, B03, B04, B8A y B12.
MAPEO = {
    "ml4floods-rgbi": ("B02", "B03", "B04", "B08"),
    "ml4floods-bgriswirs": ("B02", "B03", "B04", "B08", "B11", "B12"),
    "omniwatermask": ("B04", "B03", "B02", "B08"),
    "omniwatermask-nano": ("B04", "B03", "B02", "B08"),
    "sam2": ("TrueColor-8bit",),
}
# B8A por B08: razonable (los dos son el NIR). B12 por B11: supuesto (los dos son SWIR y el agua es oscura en
# ambos, pero el suelo y la vegetación no): se mide comparando con el bandas.tif, que trae los dos.
SUSTITUTOS = {"B08": "B8A", "B11": "B12"}

# SENTINEL2_NORMALIZATION de ml4floods (ml4floods/data/worldfloods/configs.py): media y desviación de la
# reflectancia TOA (L1C) x 10000 de WorldFloods. Nuestras bandas son BOA (L2A) des-renderizadas: otro supuesto.
NORM_ML4FLOODS = {"B02": (3758.07467509, 2794.09579088), "B03": (3238.08247208, 2549.4940614),
                  "B04": (3418.90147615, 2811.78109878), "B08": (3981.96268494, 2500.47885249),
                  "B11": (2391.66101119, 1500.02533014), "B12": (1790.32497137, 1241.9817628)}

_MODELOS = {}


# ------------------------------------------------------------------ entradas

def _par(carpeta):
    ext = "jpg" if (carpeta / "swir.jpg").exists() else "png"
    return carpeta / f"true_color.{ext}", carpeta / f"swir.{ext}"


def bandas_de_caso(carpeta, escala=None):
    """(bandas, válido, rgb8) del par como lo lee la app. rgb8: la True Color tal cual, en la rejilla de la escena."""
    from PIL import Image
    from wildfire.inputs import InputFile, load
    tc, sw = _par(Path(carpeta))
    scene = load([InputFile(q.name, q.read_bytes()) for q in (tc, sw)], escala)
    b = {k: np.asarray(v, np.float32) for k, v in scene.bands.items()}
    valid = np.asarray(scene.valid)
    with Image.open(tc) as im:
        im = im.convert("RGB")
        if im.size != (valid.shape[1], valid.shape[0]):
            im = im.resize((valid.shape[1], valid.shape[0]), Image.BILINEAR)
        rgb8 = np.asarray(im)
    return b, valid, rgb8


def bandas_de_tif(ruta):
    """(bandas, válido, rgb8) del bandas.tif (BOA x10000, 0 = sin dato). rgb8: B04-B03-B02 con ganancia 2,5."""
    import rasterio
    with rasterio.open(ruta) as s:
        arr, nombres = s.read(), s.descriptions
    b = {n: arr[i].astype(np.float32) / 10000 for i, n in enumerate(nombres) if n and n != "SCL"}
    valid = arr[0] > 0
    rgb8 = (np.clip(np.stack([b["B04"], b["B03"], b["B02"]], -1) * 2.5, 0, 1) * 255).astype(np.uint8)
    return b, valid, rgb8


def apilar(bandas, modelo, sustituir=True):
    """(C, alto, ancho) float32 en el orden de MAPEO[modelo] y el mapeo usado (lo sustituido, con «←»)."""
    capas, usado = [], []
    for n in MAPEO[modelo]:
        if n in bandas and not (sustituir and n in SUSTITUTOS):
            capas.append(bandas[n])
            usado.append(n)
        else:
            capas.append(bandas[SUSTITUTOS[n]])
            usado.append(f"{n}←{SUSTITUTOS[n]}")
    return np.stack(capas).astype(np.float32), usado


# ------------------------------------------------------------------ reducir y subir

def _factor(forma, lado_max):
    return max(1, math.ceil(max(forma) / lado_max))


def reducir(x, f):
    """x (C, alto, ancho) o (alto, ancho, C) uint8 → reducido por área en un factor entero f."""
    import cv2
    if f == 1:
        return x
    if x.ndim == 3 and x.shape[0] <= 8:
        return np.stack([reducir(c, f) for c in x])
    h, w = x.shape[:2]
    return cv2.resize(x, (max(1, round(w / f)), max(1, round(h / f))), interpolation=cv2.INTER_AREA)


def subir(p, forma):
    import cv2
    if p.shape == tuple(forma):
        return p
    return cv2.resize(p, (forma[1], forma[0]), interpolation=cv2.INTER_LINEAR)


# ------------------------------------------------------------------ ml4floods (UNet v2 multioutput, WorldFloods v2)

def _unet(n_canales):
    import torch
    from torch import nn

    def doble(i, o):
        return nn.Sequential(nn.Conv2d(i, o, 3, padding=1), nn.ReLU(inplace=True),
                             nn.Conv2d(o, o, 3, padding=1), nn.ReLU(inplace=True))

    class UNet(nn.Module):  # ml4floods/models/architectures/unets.py, UNet
        def __init__(self):
            super().__init__()
            self.dconv_down1, self.dconv_down2 = doble(n_canales, 64), doble(64, 128)
            self.dconv_down3, self.dconv_down4 = doble(128, 256), doble(256, 512)
            self.maxpool = nn.MaxPool2d(2)
            self.dconv_up3, self.dconv_up2, self.dconv_up1 = doble(768, 256), doble(384, 128), doble(192, 64)
            self.conv_last = nn.Conv2d(64, 2, 1)

        def forward(self, x):
            up = lambda t: nn.functional.interpolate(t, scale_factor=2, mode="bilinear", align_corners=True)  # noqa: E731
            c1 = self.dconv_down1(x)
            c2 = self.dconv_down2(self.maxpool(c1))
            c3 = self.dconv_down3(self.maxpool(c2))
            x = self.dconv_down4(self.maxpool(c3))
            x = self.dconv_up3(torch.cat([up(x), c3], 1))
            x = self.dconv_up2(torch.cat([up(x), c2], 1))
            x = self.dconv_up1(torch.cat([up(x), c1], 1))
            return self.conv_last(x)

    return UNet()


def _carga_ml4floods(variante):
    import torch
    sd = torch.load(PESOS / "ml4floods" / variante / "model.pt", map_location="cpu", weights_only=True)
    net = _unet(sd["network.dconv_down1.0.weight"].shape[1])
    net.load_state_dict({k.removeprefix("network."): v for k, v in sd.items()})
    return net.eval()


def _por_teselas(fn, x, tesela=1024, borde=32, multiplo=8):
    """Aplica fn (1, C, h, w) → (1, K, h, w) por teselas con borde; devuelve (K, alto, ancho)."""
    import torch
    _, h, w = x.shape
    paso = tesela - 2 * borde
    out = None
    for y0 in range(0, h, paso):
        for x0 in range(0, w, paso):
            ya, xa = max(y0 - borde, 0), max(x0 - borde, 0)
            yb, xb = min(y0 + paso + borde, h), min(x0 + paso + borde, w)
            t = torch.from_numpy(np.ascontiguousarray(x[:, ya:yb, xa:xb]))[None]
            th, tw = t.shape[2:]
            ph, pw = (-th) % multiplo, (-tw) % multiplo
            if ph or pw:
                t = torch.nn.functional.pad(t, (0, pw, 0, ph), mode="reflect")
            with torch.no_grad():
                r = fn(t)[0, :, :th, :tw].numpy()
            if out is None:
                out = np.zeros((r.shape[0], h, w), np.float32)
            ye, xe = min(y0 + paso, h), min(x0 + paso, w)
            out[:, y0:ye, x0:xe] = r[:, y0 - ya:ye - ya, x0 - xa:xe - xa]
    return out


def _ml4floods(variante, x, mapeo_usado):
    import torch
    if variante not in _MODELOS:
        _MODELOS[variante] = _carga_ml4floods(variante)
    net = _MODELOS[variante]
    nombres = [u.split("←")[0] for u in mapeo_usado]
    media = np.array([NORM_ML4FLOODS[n][0] for n in nombres], np.float32)[:, None, None]
    desv = np.array([NORM_ML4FLOODS[n][1] for n in nombres], np.float32)[:, None, None]
    xn = (x * 10000 - media) / (desv + 1e-6)
    out = _por_teselas(lambda t: torch.sigmoid(net(t)), xn)
    return out[1], dict(nubes=out[0])  # salida 0: nube/claro; salida 1: agua/tierra


# ------------------------------------------------------------------ OmniWaterMask (solo el modelo: sin OSM ni vectores)

# Dos pesos de NickWright/OmniWaterMask: el «base» de OWM 0.6 (fastai, 531 MB) y el «nano» de la rama principal
# (modelo v2, smp, 74 MB), que es el que OWM usa por defecto desde 0.7.
OWM = {"omniwatermask": ("PM_model_1.5.38_s1s2_water_flair_convnextv2_base_PT.pth_weights.pth", "convnextv2_base", "fastai"),
       "omniwatermask-nano": ("PM_model_2.3.4_7ds_smp_convnextv2_nano_PT_state.safetensors", "tu-convnextv2_nano", "smp")}


def _omniwatermask(x, modelo="omniwatermask"):
    import torch
    from omnicloudmask import predict_from_array
    from omnicloudmask.model_utils import load_model_from_weights
    if modelo not in _MODELOS:
        archivo, nombre, libreria = OWM[modelo]
        _MODELOS[modelo] = load_model_from_weights(
            model_name=nombre, model_library=libreria, weights_path=PESOS / "omniwatermask" / archivo,
            device=torch.device("cpu"), dtype=torch.float32, in_chans=4, n_out=2)
    x = np.where(x > 0, x, 1e-4).astype(np.float32)  # 0 es «sin dato» para OWM: lo válido nunca vale 0
    lado = min(1000, *x.shape[1:]) // 32 * 32
    conf = predict_from_array(x, patch_size=lado, patch_overlap=min(300, lado // 3), batch_size=1,
                              inference_device="cpu", mosaic_device="cpu", inference_dtype=torch.float32,
                              export_confidence=True, softmax_output=True, no_data_value=0,
                              custom_models=[_MODELOS[modelo]], pred_classes=2)
    return np.asarray(conf[1], np.float32), {}


# ------------------------------------------------------------------ SAM 2 (hiera tiny) con semillas en el agua propia

def semillas_agua(bandas, valid, f):
    """Agua segura y oscura para sembrar SAM: NDWI(B03, B8A) > 0,2 y B12 < 0,05, erosionada 1 px (rejilla reducida)."""
    from scipy import ndimage as ndi
    b03, b8a, b12 = (reducir(bandas[n], f) for n in ("B03", "B8A", "B12"))
    ndwi = (b03 - b8a) / np.maximum(b03 + b8a, 1e-6)
    m = (ndwi > 0.2) & (b12 < 0.05) & (reducir(valid.astype(np.uint8), f) > 0)
    return ndi.binary_erosion(m, iterations=1)


def _sam2(rgb8, semillas, k_max=12, min_px=30, ventana_min=256):
    """Por cada masa de agua sembrada (las k_max mayores): recorte en torno, 3 puntos dentro, 3 máscaras.

    Devuelve (agua: la de mayor puntuación; vaso: la mayor que cubre ≥ 80 % de la semilla sin pasar de 4 veces el
    agua), unidas en la rejilla reducida.
    """
    import torch
    from scipy import ndimage as ndi
    from transformers import Sam2Model, Sam2Processor
    if "sam2" not in _MODELOS:
        r = PESOS / "sam2.1-hiera-tiny"
        _MODELOS["sam2"] = (Sam2Processor.from_pretrained(r), Sam2Model.from_pretrained(r).eval())
    proc, net = _MODELOS["sam2"]
    h, w = semillas.shape
    agua, vaso = np.zeros((h, w), bool), np.zeros((h, w), bool)
    lab, n = ndi.label(semillas)
    if n == 0:
        return agua, vaso, []
    tam = ndi.sum_labels(np.ones_like(lab), lab, np.arange(1, n + 1))
    orden = [i + 1 for i in np.argsort(-tam) if tam[i] >= min_px][:k_max]
    objs = ndi.find_objects(lab)
    info = []
    for i in orden:
        sl = objs[i - 1]
        y0, y1, x0, x1 = sl[0].start, sl[0].stop, sl[1].start, sl[1].stop
        lado = max(y1 - y0, x1 - x0, ventana_min // 2) * 2  # el doble de la masa: deja ver el vaso alrededor
        cy, cx = (y0 + y1) // 2, (x0 + x1) // 2
        ya, yb = max(cy - lado // 2, 0), min(cy + lado // 2, h)
        xa, xb = max(cx - lado // 2, 0), min(cx + lado // 2, w)
        comp = lab[ya:yb, xa:xb] == i
        dist = ndi.distance_transform_edt(comp)
        pts = []
        for _ in range(3):  # 3 puntos interiores separados: el máximo de la distancia, quitando alrededor
            py, px = np.unravel_index(np.argmax(dist), dist.shape)
            if dist[py, px] <= 0:
                break
            pts.append([float(px), float(py)])
            yy, xx = np.ogrid[:dist.shape[0], :dist.shape[1]]
            dist[(yy - py) ** 2 + (xx - px) ** 2 <= (max(dist.shape) / 6) ** 2] = 0
        crop = rgb8[ya:yb, xa:xb]
        ent = proc(images=crop, input_points=[[pts]], input_labels=[[[1] * len(pts)]], return_tensors="pt")
        with torch.no_grad():
            o = net(**{k: v for k, v in ent.items() if k != "original_sizes"}, multimask_output=True)
        masks = proc.post_process_masks(o.pred_masks, ent["original_sizes"])[0][0].numpy().astype(bool)  # (3, h, w)
        sc = o.iou_scores[0, 0].numpy()
        mejor = int(np.argmax(sc))
        # el vaso: la mayor de las que cubren ≥ 80 % de la semilla sin pasar de 4 veces el agua (si no, sale el recorte)
        tope = 4 * max(int(masks[mejor].sum()), int(comp.sum()))
        cand = [j for j in range(3) if (masks[j] & comp).sum() >= 0.8 * comp.sum() and masks[j].sum() <= tope]
        mayor = max(cand, key=lambda j: masks[j].sum()) if cand else mejor
        agua[ya:yb, xa:xb] |= masks[mejor]
        vaso[ya:yb, xa:xb] |= masks[mayor]
        info.append(dict(semilla_px=int(tam[i - 1]), puntuaciones=[round(float(s), 3) for s in sc],
                         px=[int(m.sum()) for m in masks], mejor=mejor, mayor=mayor))
    return agua, vaso, info


# ------------------------------------------------------------------ la puerta común

def _correr(modelo, bandas, valid, rgb8, lado_max, sustituir, hilos):
    import torch
    torch.set_num_threads(hilos)
    forma = valid.shape
    f = _factor(forma, lado_max)
    t0 = time.perf_counter()
    extra, vaso = {}, None
    if modelo == "sam2":
        sem = semillas_agua(bandas, valid, f)
        a, v, info = _sam2(reducir(rgb8, f), sem)
        prob, vaso = subir(a.astype(np.float32), forma), subir(v.astype(np.float32), forma) > 0.5
        mapeo, extra = list(MAPEO[modelo]), dict(sam2=info)
    else:
        x, mapeo = apilar(bandas, modelo, sustituir)
        x = reducir(np.where(valid, x, 0).astype(np.float32), f)
        if modelo.startswith("ml4floods"):
            p, extra = _ml4floods(modelo.replace("ml4floods-", "WF2_unetv2_"), x, mapeo)
        elif modelo.startswith("omniwatermask"):
            p, extra = _omniwatermask(x, modelo)
        else:
            raise ValueError(f"modelo desconocido: {modelo} (hay {', '.join(MAPEO)})")
        prob = subir(p, forma)
        extra = {k: subir(v, forma) for k, v in extra.items()}
    prob = np.where(valid, prob, 0).astype(np.float32)
    return dict(prob=prob, agua=prob > 0.5, vaso=vaso, segundos=round(time.perf_counter() - t0, 2), factor=f,
                mapeo=mapeo, extra=extra)


def teselas_junto(f1, bandas, valid, tesela=256, cerca_px=3):
    """(ny, nx) bool: las teselas con algún píxel de F1 a ≤ cerca_px de agua oscura (NDWI(B03, B8A) > 0 y B12 < 0,05)."""
    from scipy import ndimage as ndi
    b03, b8a, b12 = bandas["B03"], bandas["B8A"], bandas["B12"]
    oscura = ((b03 - b8a) / np.maximum(b03 + b8a, 1e-6) > 0) & (b12 < 0.05) & valid
    marca = f1 & (ndi.distance_transform_edt(~oscura) <= cerca_px)
    h, w = marca.shape
    ny, nx = -(-h // tesela), -(-w // tesela)
    pad = np.zeros((ny * tesela, nx * tesela), bool)
    pad[:h, :w] = marca
    return pad.reshape(ny, tesela, nx, tesela).any(axis=(1, 3))


def inferir_ventanas(modelo, bandas, valid, f1, tesela=256, borde=32, hilos=8):
    """ml4floods a resolución completa, solo en las teselas donde F1 marca algo junto a agua oscura (fuera, prob 0).

    Es lo que haría el producto: el modelo después de F1 y solo donde puede haber orilla falsa.
    """
    import torch
    assert modelo.startswith("ml4floods"), "las ventanas son solo para ml4floods"
    torch.set_num_threads(hilos)
    t0 = time.perf_counter()
    variante = modelo.replace("ml4floods-", "WF2_unetv2_")
    if variante not in _MODELOS:
        _MODELOS[variante] = _carga_ml4floods(variante)
    net = _MODELOS[variante]
    sel = teselas_junto(f1, bandas, valid, tesela)
    x, mapeo = apilar(bandas, modelo, True)
    nombres = [u.split("←")[0] for u in mapeo]
    media = np.array([NORM_ML4FLOODS[n][0] for n in nombres], np.float32)[:, None, None]
    desv = np.array([NORM_ML4FLOODS[n][1] for n in nombres], np.float32)[:, None, None]
    h, w = valid.shape
    prob = np.zeros((h, w), np.float32)
    for ty, tx in zip(*np.nonzero(sel)):
        y0, x0 = ty * tesela, tx * tesela
        ya, xa, yb, xb = max(y0 - borde, 0), max(x0 - borde, 0), min(y0 + tesela + borde, h), min(x0 + tesela + borde, w)
        t = np.where(valid[ya:yb, xa:xb], x[:, ya:yb, xa:xb], 0) * 10000
        t = torch.from_numpy(((t - media) / (desv + 1e-6)).astype(np.float32))[None]
        th, tw = t.shape[2:]
        t = torch.nn.functional.pad(t, (0, (-tw) % 8, 0, (-th) % 8), mode="reflect")
        with torch.no_grad():
            p = torch.sigmoid(net(t))[0, 1, :th, :tw].numpy()
        ye, xe = min(y0 + tesela, h), min(x0 + tesela, w)
        prob[y0:ye, x0:xe] = p[y0 - ya:ye - ya, x0 - xa:xe - xa]
    prob = np.where(valid, prob, 0).astype(np.float32)
    return dict(prob=prob, agua=prob > 0.5, vaso=None, segundos=round(time.perf_counter() - t0, 2), factor=1,
                mapeo=mapeo, teselas=int(sel.sum()), de=int(sel.size), extra={})


def inferir(modelo, carpeta_caso, lado_max=4000, hilos=8, escala=None):
    """El agua del modelo en la rejilla del caso, desde el par de 8 bits leído como la app."""
    bandas, valid, rgb8 = bandas_de_caso(carpeta_caso, escala)
    return _correr(modelo, bandas, valid, rgb8, lado_max, True, hilos)


def inferir_bandas(modelo, bandas_tif, lado_max=4000, hilos=8, sustituir=False):
    """Lo mismo desde el bandas.tif: con B08 y B11 reales (sustituir=False) o con las mismas sustituciones."""
    bandas, valid, rgb8 = bandas_de_tif(bandas_tif)
    return _correr(modelo, bandas, valid, rgb8, lado_max, sustituir, hilos)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("modelo", choices=list(MAPEO))
    ap.add_argument("carpeta", nargs="?")
    ap.add_argument("--bandas")
    ap.add_argument("--sustituir", action="store_true")
    ap.add_argument("--lado-max", type=int, default=4000)
    ap.add_argument("--hilos", type=int, default=8)
    ap.add_argument("--salida")
    a = ap.parse_args()
    r = (inferir_bandas(a.modelo, a.bandas, a.lado_max, a.hilos, a.sustituir) if a.bandas
         else inferir(a.modelo, a.carpeta, a.lado_max, a.hilos))
    print(f"{a.modelo}: {r['segundos']} s, factor {r['factor']}, mapeo {r['mapeo']}, agua {int(r['agua'].sum())} px"
          + ("" if r["vaso"] is None else f", vaso {int(r['vaso'].sum())} px"))
    if a.salida:
        np.savez_compressed(a.salida, prob=r["prob"].astype(np.float16), agua=r["agua"],
                            **({} if r["vaso"] is None else {"vaso": r["vaso"]}))


if __name__ == "__main__":
    main()
