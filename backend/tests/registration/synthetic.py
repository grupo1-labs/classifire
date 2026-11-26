"""Escenas sintéticas para el registro: una textura con detalle a varias escalas y deformaciones conocidas.

Coordenadas continuas, como el transform de rasterio: el píxel (col, fila) cubre [col, col+1) ×
[fila, fila+1).
"""

import cv2
import numpy as np
from rasterio.transform import Affine, from_bounds
from rasterio.warp import Resampling, reproject, transform_bounds
from rasterio.warp import transform as reproject_points

from wildfire.registration import ReferenceScene, Registration, prepare_reference

Transform = tuple[float, float, float, float, float, float]
Georef = tuple[str, Transform]

UTM = "EPSG:32630"
# La referencia sintética: 20 m por píxel en la UTM 30N, en la Sierra Oeste
REFERENCE_TRANSFORM: Transform = (20.0, 0.0, 380_000.0, 0.0, -20.0, 4_480_000.0)
# Continuo → índice de OpenCV (centros enteros)
TO_INDEX = np.array([[1, 0, -0.5], [0, 1, -0.5], [0, 0, 1]])


def texture(height: int = 1000, width: int = 1400, seed: int = 0) -> np.ndarray:
    """Gris de 8 bits con detalle a varias escalas: SIFT encuentra rasgos en toda la imagen."""
    rng = np.random.default_rng(seed)
    img = sum(
        cv2.GaussianBlur(rng.normal(size=(height, width)).astype(np.float32), (0, 0), s) * s
        for s in (1.5, 4, 10, 25)
    )
    img = np.asarray(img, np.float32)
    return cv2.normalize(img, np.empty_like(img), 0, 255, cv2.NORM_MINMAX).astype(np.uint8)


def rgb(gray: np.ndarray) -> np.ndarray:
    return np.repeat(gray[..., None], 3, axis=-1)


def similarity(scale: float, degrees: float, dx: float, dy: float) -> np.ndarray:
    """Píxel continuo de la imagen → píxel continuo de la referencia: escala, giro y desplazamiento."""
    c, s = np.cos(np.radians(degrees)), np.sin(np.radians(degrees))
    return np.array([[scale * c, -scale * s, dx], [scale * s, scale * c, dy], [0, 0, 1]])


def warp(reference: np.ndarray, a: np.ndarray, width: int, height: int) -> np.ndarray:
    """La imagen q con q(p) = referencia(a·p), con p en coordenadas continuas."""
    m = TO_INDEX @ a @ np.linalg.inv(TO_INDEX)
    return cv2.warpPerspective(reference, m, (width, height), flags=cv2.WARP_INVERSE_MAP | cv2.INTER_CUBIC)


def truth(a: np.ndarray) -> Georef:
    """La georreferencia verdadera de una imagen hecha con `warp(…, a, …)` sobre la referencia sintética."""
    ra, rb, rc, rd, re, rf = REFERENCE_TRANSFORM
    t = np.array([[ra, rb, rc], [rd, re, rf], [0, 0, 1]]) @ a
    return UTM, (t[0, 0], t[0, 1], t[0, 2], t[1, 0], t[1, 1], t[1, 2])


def export(gray: np.ndarray, crs: str, width: int, height: int) -> tuple[np.ndarray, Georef]:
    """La referencia reproyectada a una rejilla regular en `crs` sobre su 80 % central, como una
    exportación de Copernicus Browser en EPSG:4326 o 3857. Devuelve la imagen y su georreferencia
    verdadera."""
    h, w = gray.shape
    ref = Affine(*REFERENCE_TRANSFORM)
    left, top = ref @ (0.1 * w, 0.1 * h)
    right, bottom = ref @ (0.9 * w, 0.9 * h)
    west, south, east, north = transform_bounds(UTM, crs, left, bottom, right, top)
    t = from_bounds(west, south, east, north, width, height)
    out = np.zeros((height, width), np.uint8)
    reproject(gray, out, src_transform=ref, src_crs=UTM, dst_transform=t, dst_crs=crs,
              resampling=Resampling.bilinear)  # fmt: skip
    return out, (crs, (t.a, t.b, t.c, t.d, t.e, t.f))


def reference(name: str, gray: np.ndarray) -> ReferenceScene:
    """Una escena de referencia con la misma textura en la True Color y en la SWIR."""
    return prepare_reference(name, rgb(gray), rgb(gray), UTM, REFERENCE_TRANSFORM)


def grid(width: int, height: int, samples: int) -> np.ndarray:
    """Una rejilla de `samples` × `samples` puntos sobre la imagen, del 2 % al 98 %."""
    u, v = np.meshgrid(*(np.linspace(0.02, 0.98, samples) * side for side in (width, height)))
    return np.c_[u.ravel(), v.ravel()]


def to_utm(crs: str, transform: Transform, points: np.ndarray) -> np.ndarray:
    a, b, c, d, e, f = transform
    x = a * points[:, 0] + b * points[:, 1] + c
    y = d * points[:, 0] + e * points[:, 1] + f
    if crs == UTM:
        return np.c_[x, y]
    moved = reproject_points(crs, UTM, x.tolist(), y.tolist())
    return np.c_[moved[0], moved[1]]


def error_m(result: Registration, true: Georef, width: int, height: int, samples: int = 9) -> np.ndarray:
    """Distancia en metros entre donde sitúa el registro cada punto de una rejilla de la imagen y donde
    está."""
    points = grid(width, height, samples)
    return np.linalg.norm(to_utm(result.crs, result.transform, points) - to_utm(*true, points), axis=1)
