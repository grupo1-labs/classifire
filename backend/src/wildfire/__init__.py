"""wildfire: detecta y caracteriza un incendio a partir de dos imágenes Sentinel-2."""

import os

# Sin las páginas enormes de numpy (madvise), antes de que se importe numpy: con la memoria
# del equipo fragmentada, pedirlas paraba el análisis en la compactación del núcleo, y el resultado básico de
# Ávila-Madrid pasaba de unos 8 s a 26–47 s (16 oct). Si la variable ya viene puesta, manda ella.
os.environ.setdefault("NUMPY_MADVISE_HUGEPAGE", "0")
