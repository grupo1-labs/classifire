# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "pillow>=10"]
# ///
"""El suelo sin humo para las vistas oblicuas de la presentación: un True Color en el que el humo y
sus sombras se sustituyen por el suelo que hay debajo.

    uv run pitch/scripts/sin_humo.py <true_color> <swir> <salida.jpg>

    uv run pitch/scripts/sin_humo.py data/external/sentinel2/sierra-oeste-2026/2026-07-26_S2A/true_color.png \\
        data/external/sentinel2/sierra-oeste-2026/2026-07-26_S2A/swir.png pitch/public/textures/escena-sin-humo.jpg
    uv run pitch/scripts/sin_humo.py pitch/public/textures/entorno-26jul.jpg \\
        pitch/public/textures/entorno-26jul-swir.jpg pitch/public/textures/entorno-26jul-sin-humo.jpg

Es la idea de color_sin_humo() de un prototipo anterior:
el SWIR (B12, B8A) atraviesa el humo, así que una regresión SWIR -> True Color ajustada en los píxeles
limpios predice el suelo bajo el humo. Cerca del humo se sustituye todo lo que se aparta de la
predicción como lo haría el humo:
- la neblina: más clara que lo predicho, y mucho más en azul que en rojo, que es como dispersan los
  aerosoles. Así se detecta también el humo fino sobre suelo oscuro, que la máscara de humo no ve;
- las sombras del humo: más oscuro que lo predicho, porque el SWIR tampoco ve las sombras (esa luz
  atraviesa el humo).
Los fuegos activos se pintan como suelo carbonizado.
Las máscaras son las de pitch/src/scene/smokeVolume.ts (smokeMask y fireMask).
"""
import sys

import numpy as np
from PIL import Image, ImageFilter


def leer(ruta):
    return np.asarray(Image.open(ruta).convert("RGB"), dtype="float32") / 255


def mascara_humo(tc):
    """smokeMask: gris (poco saturado) y algo claro."""
    v = tc.max(-1)
    s = (v - tc.min(-1)) / np.maximum(v, 1e-6)
    return np.clip((v - 0.26) / 0.14, 0, 1) * np.clip((0.3 - s) / 0.15, 0, 1)


def mascara_fuego(sw):
    """fireMask: rojo o amarillo muy brillante en el SWIR."""
    r, g, b = sw[..., 0], sw[..., 1], sw[..., 2]
    rojo = np.clip((r - 0.62) / 0.2, 0, 1) * np.clip((r - g - 0.18) / 0.15, 0, 1)
    amarillo = np.clip((r - 0.85) / 0.1, 0, 1) * np.clip((g - 0.55) / 0.2, 0, 1) * (b < 0.6)
    return np.maximum(rojo, amarillo)


def rasgos(sw):
    """Rasgos cúbicos de B12 y B8A (rojo y verde del SWIR). B04 (el azul) queda fuera: el humo lo dispersa."""
    r, g = (sw[..., i].reshape(-1) for i in range(2))
    return np.stack([np.ones_like(r), r, g, r * r, g * g, r * g, r ** 3, g ** 3, r * r * g, r * g * g], 1)


def desenfocar(mascara, radio):
    img = Image.fromarray((np.clip(mascara, 0, 1) * 255).astype("uint8"))
    return np.asarray(img.filter(ImageFilter.GaussianBlur(radio)), dtype="float32") / 255


def separar(tc, sw):
    """El True Color separado en suelo sin humo, opacidad del humo (alfa) y color del humo.

    El modelo es una capa de humo sobre el suelo: tc = (1 - alfa) * suelo + alfa * color. El suelo bajo
    el humo lo predice el SWIR. La opacidad se despeja suponiendo un color de humo denso (el del humo
    más denso de la imagen) y, donde el humo es lo bastante opaco, el color sale de despejar el modelo:
    así, el humo fino queda azulado y el denso, beis. Las sombras del humo no son humo (alfa 0): las
    pone la presentación. Arrays 0–1, float32; alfa y color, solo donde hay humo cerca.
    """
    humo, fuego = mascara_humo(tc), mascara_fuego(sw)
    x, y = rasgos(sw), tc.reshape(-1, 3)
    limpio = ((humo < 0.03) & (fuego < 0.05) & (sw.max(-1) > 0.02)).reshape(-1)
    idx = np.flatnonzero(limpio)
    idx = np.random.default_rng(0).choice(idx, min(300_000, idx.size), replace=False)
    coef, *_ = np.linalg.lstsq(x[idx], y[idx], rcond=None)
    pred = np.clip(x @ coef, 0, 1).reshape(tc.shape)
    print(f"regresión SWIR -> True Color: error medio {np.abs(pred.reshape(-1, 3)[idx] - y[idx]).mean():.3f} en {idx.size} píxeles limpios")

    # cerca del humo (a 1/250 del ancho de la imagen: unos 300 m en la escena), la neblina y las
    # sombras; el humo detectado, siempre
    cerca = desenfocar(humo > 0.05, radio=max(3, round(tc.shape[1] / 250))) > 0.03
    d = tc - pred
    luz = lambda a: a @ np.array([0.2126, 0.7152, 0.0722], "float32")  # noqa: E731
    neblina = np.clip((d[..., 2] - 0.03) / 0.08, 0, 1) * np.clip((d[..., 2] - d[..., 0]) / 0.03, 0, 1)
    sombra = np.clip((-luz(d) - 0.04) / 0.08, 0, 1)
    m = np.maximum(np.clip(humo * 4, 0, 1), np.maximum(neblina, sombra) * cerca)
    m = desenfocar(m, radio=1.5)[..., None]
    suelo = tc * (1 - m) + pred * m
    # la zona activa es suelo carbonizado (la regresión la saca salmón: el SWIR satura ahí)
    f = np.clip(fuego * 1.5, 0, 1)[..., None]
    suelo = np.clip(suelo * (1 - f) + np.array([0.09, 0.07, 0.055], "float32") * f, 0, 1)
    print(f"humo sustituido en el {100 * (m > 0.5).mean():.1f} % de los píxeles")

    # el humo: dónde hay (sin las sombras) y su color denso, el del humo más denso de la imagen
    hay_humo = desenfocar(np.maximum(np.clip(humo * 4, 0, 1), neblina * cerca), radio=1.5)
    denso = humo > 0.9
    color_denso = np.median(tc[denso], axis=0) if denso.sum() > 1000 else np.array([0.5, 0.49, 0.46], "float32")
    hacia = color_denso - pred
    alfa = np.einsum("ijk,ijk->ij", d, hacia) / np.maximum(np.einsum("ijk,ijk->ij", hacia, hacia), 1e-3)
    alfa = np.clip(alfa, 0, 0.97) * hay_humo * (1 - np.clip(fuego * 1.5, 0, 1))
    a = alfa[..., None]
    despejado = np.clip((tc - (1 - a) * pred) / np.maximum(a, 0.05), 0, 1)
    peso = np.clip((alfa - 0.1) / 0.25, 0, 1)[..., None]
    color = color_denso * (1 - peso) + despejado * peso
    color = np.stack([desenfocar(color[..., i], radio=1) for i in range(3)], axis=-1)
    print(f"humo: color denso {np.round(color_denso, 3)}, alfa > 0,2 en el {100 * (alfa > 0.2).mean():.1f} % de los píxeles")
    return suelo, alfa, color


def quitar_humo(tc, sw):
    """El suelo sin humo ni sus sombras, a partir del True Color y del SWIR (arrays 0–1, float32)."""
    return separar(tc, sw)[0]


def main():
    tc, sw, salida = leer(sys.argv[1]), leer(sys.argv[2]), sys.argv[3]
    suelo = quitar_humo(tc, sw)
    Image.fromarray((suelo * 255).round().astype("uint8")).save(salida, quality=88)
    print(salida)


if __name__ == "__main__":
    main()
