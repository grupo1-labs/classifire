# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow>=10"]
# ///
"""Las miniaturas de «¿Por qué fiarse?» (pitch/src/Trust.tsx), bloque «No se confunde»: recortes del
par oficial de Ávila-Madrid (data/reto/madrid-avila/), tal cual, sin retocar el color.

    uv run pitch/scripts/fiarse.py

Escribe en pitch/public/fiarse/:
    agua-swir.jpg     un embalse dentro del área quemada: en el SWIR el agua sale
                      negra, y no cuenta como quemada aunque la rodee el granate;
    ciudad-swir.jpg   el centro de Madrid: en el SWIR sale rojiza, como lo quemado, y no lo es;
    humo-tc.jpg       el frente del fuego occidental bajo su humo, en True Color: solo humo;
    humo-swir.jpg     el mismo recorte en SWIR: el suelo, lo quemado y el fuego activo, debajo.

Los recortes van en píxeles de la imagen oficial (9930 × 6141) y son de 3:2, como la capa los enseña.
"""

from pathlib import Path

from PIL import Image

REPO = Path(__file__).resolve().parents[2]
PAR = REPO / "data/reto/madrid-avila"
PREFIJO = "2026-07-26-00_00_2026-07-26-23_59_Sentinel-2_L2A_"
SALIDA = REPO / "pitch/public/fiarse"

# (izquierda, arriba, derecha, abajo), en píxeles de la imagen oficial
AGUA = (1950, 3180, 2850, 3780)
CIUDAD = (8040, 3060, 8940, 3660)
HUMO = (1350, 3900, 2400, 4600)

# a 600 px de ancho: la capa las pinta a unos 280 px a 1920, así que aguantan la pantalla escalada
ANCHO = 600

RECORTES = {
    "agua-swir.jpg": ("SWIR", AGUA),
    "ciudad-swir.jpg": ("SWIR", CIUDAD),
    "humo-tc.jpg": ("True_color", HUMO),
    "humo-swir.jpg": ("SWIR", HUMO),
}


def main() -> None:
    Image.MAX_IMAGE_PIXELS = None
    SALIDA.mkdir(parents=True, exist_ok=True)
    imagenes: dict[str, Image.Image] = {}
    for nombre, (banda, caja) in RECORTES.items():
        if banda not in imagenes:
            imagenes[banda] = Image.open(PAR / f"{PREFIJO}{banda}.jpg").convert("RGB")
        recorte = imagenes[banda].crop(caja)
        alto = round(ANCHO * recorte.height / recorte.width)
        recorte.resize((ANCHO, alto), Image.Resampling.LANCZOS).save(SALIDA / nombre, quality=88)
        print(f"{nombre}: {banda}, {caja}")


if __name__ == "__main__":
    main()
