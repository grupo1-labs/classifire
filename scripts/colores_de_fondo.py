# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "pillow>=10", "scipy"]
# ///
"""Los colores de fondo de la prueba de daltonismo (`frontend/src/viewer/styles.test.ts`): los
8 colores dominantes de cada imagen sobre la que pintamos los datos.

Uso (desde la raíz del repo):
    uv run scripts/colores_de_fondo.py

Las imágenes: la True Color y la SWIR de los tres pares oficiales (`data/reto/`), que son el fondo del visor y las
imágenes del reto en el mapa, y la ortofoto del mapa (`frontend/public/fondo/`, sus teselas de z13, solo los píxeles
opacos: el borde se funde a transparente). De cada una, MUESTRA píxeles al azar y k-medias en CIELAB con K grupos; el
color de cada grupo es la media de sus píxeles en sRGB. Con la misma semilla, el mismo resultado.

Escribe en la salida estándar las líneas para `BACKGROUNDS` de la prueba y, en comentario, qué parte de la imagen
ocupa cada color.
"""

from pathlib import Path

import numpy as np
from PIL import Image
from scipy.cluster.vq import kmeans2

RAIZ = Path(__file__).resolve().parent.parent
MUESTRA = 200_000
K = 8
SEMILLA = 0

SRGB_A_XYZ = np.array(
    [[0.4124564, 0.3575761, 0.1804375], [0.2126729, 0.7151522, 0.072175], [0.0193339, 0.119192, 0.9503041]]
)
BLANCO_D65 = np.array([0.95047, 1, 1.08883])

PARES = {
    "Ávila-Madrid": "madrid-avila/2026-07-26-00_00_2026-07-26-23_59_Sentinel-2_L2A",
    "Niebla": "niebla-huelva/2026-08-08-00_00_2026-08-08-23_59_Sentinel-2_L2A",
    "La Mierla": "la-mierla-guadalajara/2026-07-21-00_00_2026-07-21-23_59_Sentinel-2_L2A",
}


def a_lab(rgb: np.ndarray) -> np.ndarray:
    """sRGB de 8 bits a CIELAB con el blanco D65, como `toLab` de `frontend/src/viewer/colorVision.ts`."""
    c = rgb / 255
    lineal = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    t = lineal @ SRGB_A_XYZ.T / BLANCO_D65
    f = np.where(t > (6 / 29) ** 3, np.cbrt(t), t / (3 * (6 / 29) ** 2) + 4 / 29)
    return np.stack([116 * f[:, 1] - 16, 500 * (f[:, 0] - f[:, 1]), 200 * (f[:, 1] - f[:, 2])], axis=1)


def pixeles(imagen: Path) -> np.ndarray:
    with Image.open(imagen) as im:
        rgba = np.asarray(im.convert("RGBA")).reshape(-1, 4)
    return rgba[rgba[:, 3] == 255, :3]


def dominantes(rgb: np.ndarray, rng: np.random.Generator) -> list[tuple[list[int], float]]:
    """Los K colores dominantes, del que más ocupa al que menos, con la parte de la muestra que ocupa cada uno."""
    muestra = rgb[rng.choice(len(rgb), size=min(MUESTRA, len(rgb)), replace=False)].astype(float)
    _, grupo = kmeans2(a_lab(muestra), K, minit="++", seed=SEMILLA)
    colores = [
        (np.round(muestra[grupo == k].mean(axis=0)).astype(int).tolist(), float(np.mean(grupo == k))) for k in range(K)
    ]
    return sorted((c for c in colores if c[1] > 0), key=lambda c: -c[1])


def main() -> None:
    rng = np.random.default_rng(SEMILLA)
    imagenes = {
        f"{par}, {banda}": [RAIZ / "data/reto" / f"{base}_{sufijo}.jpg"]
        for par, base in PARES.items()
        for banda, sufijo in (("True Color", "True_color"), ("SWIR", "SWIR"))
    }
    imagenes["Ortofoto PNOA, z13"] = sorted((RAIZ / "frontend/public/fondo/13").glob("*/*.webp"))
    for nombre, archivos in imagenes.items():
        colores = dominantes(np.concatenate([pixeles(a) for a in archivos]), rng)
        print(f"  // {', '.join(f'{p:.0%}' for _, p in colores)}")
        print(f"  '{nombre}': [")
        for fila in (colores[:4], colores[4:]):
            print(f"    {', '.join(str(c) for c, _ in fila)},")
        print("  ],")


if __name__ == "__main__":
    main()
