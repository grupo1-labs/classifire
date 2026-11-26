"""El fondo del cielo: Deep Star Maps 2020 de la NASA (SVS 4851, dominio público; Gaia DR2 e
Hipparcos-Tycho), con la Vía Láctea y las estrellas débiles, en un JPG para pitch/src/scene/Stars.tsx.

    curl -sSO https://svs.gsfc.nasa.gov/vis/a000000/a004800/a004851/starmap_2020_4k.exr   (en una carpeta aparte)
    blender -b --factory-startup --python pitch/scripts/cielo.py -- <carpeta>/starmap_2020_4k.exr pitch/public/textures/cielo-4k.jpg

El EXR es lineal; Blender lo guarda con la curva sRGB (transformación "Standard"), sin más realce.
Es equirrectangular en coordenadas celestes J2000: 0 h de ascensión recta en el centro, creciendo
hacia la izquierda, y el norte arriba.
"""
import sys

import bpy

entrada, salida = sys.argv[sys.argv.index("--") + 1:]
imagen = bpy.data.images.load(entrada)
escena = bpy.context.scene
escena.view_settings.view_transform = "Standard"
escena.render.image_settings.file_format = "JPEG"
escena.render.image_settings.quality = 88
imagen.save_render(salida, scene=escena)
print("guardado", salida, tuple(imagen.size))
