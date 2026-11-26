# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow>=10"]
# ///
"""Las nubes de la portada: Blue Marble Clouds de la NASA a 8192 px (dominio público), recortadas a
la parte del globo que se ve desde la portada. El mapa entero a 8K ocuparía 128 MB de la gráfica.

    curl -sSO https://eoimages.gsfc.nasa.gov/images/imagerecords/57000/57747/cloud_combined_8192.tif
    uv run pitch/scripts/nubes.py <carpeta>/cloud_combined_8192.tif pitch/public/textures/nubes-8k.jpg

El recorte (longitud y latitud) es CLOUDS_AREA de pitch/src/scene/Clouds.tsx.
"""
import sys

from PIL import Image

OESTE, ESTE, SUR, NORTE = -95, 65, -40, 85

Image.MAX_IMAGE_PIXELS = None
entrada, salida = sys.argv[1], sys.argv[2]
mapa = Image.open(entrada).convert("L")
px = lambda lon: round((lon + 180) / 360 * mapa.width)  # noqa: E731
py = lambda lat: round((90 - lat) / 180 * mapa.height)  # noqa: E731
recorte = mapa.crop((px(OESTE), py(NORTE), px(ESTE), py(SUR)))
recorte.save(salida, quality=88)
print(f"recorte {recorte.size} de {mapa.size}: longitud {OESTE}..{ESTE}, latitud {SUR}..{NORTE}")
