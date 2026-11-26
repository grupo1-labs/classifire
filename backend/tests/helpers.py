"""Ayudas comunes de las pruebas: imágenes y escenas sintéticas diminutas."""

import io

import numpy as np
from PIL import Image

from wildfire.core.scene import OriginalImage, Scene

GAIN = 2.5


def png_bytes(rgb: np.ndarray, mode: str = "RGB") -> bytes:
    buf = io.BytesIO()
    Image.fromarray(rgb.astype(np.uint8), mode=mode).save(buf, format="PNG")
    return buf.getvalue()


def to_dn(reflectance: np.ndarray) -> np.ndarray:
    """Render lineal ×2,5 como el de los casos de prueba."""
    return (np.clip(reflectance * GAIN, 0, 1) * 255).round().astype(np.uint8)


def png_pair(h: int = 6, w: int = 8, seed: int = 0) -> tuple[bytes, bytes]:
    rng = np.random.default_rng(seed)
    tc = rng.integers(1, 255, (h, w, 3), dtype=np.uint8)
    sw = rng.integers(1, 255, (h, w, 3), dtype=np.uint8)
    return png_bytes(tc), png_bytes(sw)


def make_scene(
    bands: dict[str, np.ndarray],
    valid: np.ndarray | None = None,
    scale_m: float | None = None,
    clipped: dict[str, np.ndarray] | None = None,
) -> Scene:
    """Escena sintética: las bandas que se pasen, todas válidas salvo que se diga."""
    shape = next(iter(bands.values())).shape
    none = np.zeros(shape, bool)
    image = OriginalImage("x.png", "png", b"", shape[1], shape[0])
    return Scene(
        bands={k: np.asarray(v, np.float32) for k, v in bands.items()},
        valid=np.ones(shape, bool) if valid is None else valid,
        clipped={k: (clipped or {}).get(k, none) for k in bands},
        saturated={k: none for k in bands},
        radiometry="approximate",
        render="linear",
        georeference=None,
        scale_m=scale_m,
        true_color=image,
        swir=image,
    )
