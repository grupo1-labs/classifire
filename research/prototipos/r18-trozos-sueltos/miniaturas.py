"""R18: miniaturas de lo que quita la regla: un recorte de True Color con lo que se queda en naranja, lo
quitado en cian y el fuego activo en rojo. El recorte es la ventana de 900×600 px con más píxeles quitados.

Uso, desde backend/: uv run python ../research/prototipos/r18-trozos-sueltos/miniaturas.py
"""

import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))

import medir  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402
from regla import quitar_sueltos  # noqa: E402
from scipy import ndimage as ndi  # noqa: E402

CASOS = (("16jul", "png-lineal", 20.0), ("8ago", "png-lineal", 20.0), ("24jul", "png-lineal", 20.0))
ALTO, ANCHO = 600, 900


def contorno(m):
    return m & ~ndi.binary_erosion(m)


def main():
    for fecha, formato, escala in CASOS:
        carpeta = medir.CASOS / medir.FECHAS[fecha][0] / formato
        scene, dets = medir.detectar(carpeta, escala)
        b, f = dets["burned_area"], dets["active_fire"]
        fuego = getattr(f, "mask", np.zeros_like(b.mask))
        r = quitar_sueltos(b.mask, b.level, fuego, scene.filter_scale_m)
        dens = ndi.uniform_filter(r.quitado.astype(np.float32), (ALTO, ANCHO), mode="constant")
        cy, cx = np.unravel_index(np.argmax(dens), dens.shape)
        y0 = int(np.clip(cy - ALTO // 2, 0, dens.shape[0] - ALTO))
        x0 = int(np.clip(cx - ANCHO // 2, 0, dens.shape[1] - ANCHO))
        win = (slice(y0, y0 + ALTO), slice(x0, x0 + ANCHO))
        tc = np.asarray(Image.open(carpeta / "true_color.png").convert("RGB"))[win].astype(np.float32)
        img = tc * 0.6
        queda, quita = r.mask[win], r.quitado[win]
        img[queda] = 0.4 * img[queda] + 0.6 * np.array([255, 140, 0])
        img[ndi.binary_dilation(quita, iterations=1)] = (0, 230, 255)  # dilatado: que el trozo de 1 px se vea
        img[fuego[win]] = (255, 0, 0)
        img[contorno(queda)] = (255, 200, 0)
        out = AQUI / f"miniatura-{fecha}-{formato}.png"
        Image.fromarray(img.clip(0, 255).astype(np.uint8)).save(out, optimize=True)
        print(out.name, f"recorte ({y0}, {x0}); trozos {r.trozos_antes} → {r.trozos_despues}; "
              f"en el recorte {ndi.label(b.mask[win], np.ones((3, 3)))[1]} → {ndi.label(queda, np.ones((3, 3)))[1]}")


if __name__ == "__main__":
    main()
