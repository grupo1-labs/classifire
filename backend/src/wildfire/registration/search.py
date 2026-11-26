"""El registro de una escena contra la biblioteca: qué imagen, en qué orden y qué se devuelve."""

import time
from collections.abc import Sequence
from dataclasses import dataclass

import cv2
import numpy as np
import numpy.typing as npt

from wildfire.core.scene import DEFAULT_SWIR_COMPOSITE
from wildfire.registration.library import ImageName, ReferenceScene
from wildfire.registration.method import (
    MIN_INLIERS,
    Transform,
    coarse,
    fit_georeference,
    prepare_query,
    refine,
)


@dataclass(frozen=True)
class Attempt:
    """Una pasada gruesa de una imagen contra una escena de referencia."""

    reference_scene: str
    image: ImageName
    inliers: int
    accepted: bool


@dataclass(frozen=True)
class Registration:
    """La georreferencia que da el registro, en la rejilla de la escena (la de la SWIR).

    `transform` es la afín en el orden de rasterio (a, b, c, d, e, f) de píxeles continuos a `crs`.
    `residual_m` es el RMS de los inliers en metros de la UTM: no es una cota del error absoluto, y `crs` es
    el que mejor ajusta, no necesariamente el de origen.
    """

    crs: str
    transform: Transform
    residual_m: float
    inliers: int
    reference_scene: str
    image: ImageName
    seconds: float
    attempts: tuple[Attempt, ...]


@dataclass(frozen=True)
class Rejection:
    """Ninguna escena de la biblioteca acepta la imagen: no la reconoce o no cuadra con el norte arriba."""

    best_candidate: str | None
    best_inliers: int
    seconds: float
    attempts: tuple[Attempt, ...]

    @property
    def reason(self) -> str:
        if self.best_candidate is None:
            return "no reconozco la zona (la biblioteca de referencia está vacía)"
        if self.best_inliers >= MIN_INLIERS:  # emparejó bien, pero la geometría no es la de una exportación
            return (
                f"la imagen cuadra con {self.best_candidate} ({self.best_inliers} inliers), pero no con el "
                "norte arriba: está girada, en espejo o deformada"
            )
        return (
            f"no reconozco la zona (mejor candidata: {self.best_candidate}, con {self.best_inliers} inliers)"
        )


def register(
    true_color: npt.NDArray[np.uint8],
    swir: npt.NDArray[np.uint8],
    library: Sequence[ReferenceScene],
    swir_composite: str = DEFAULT_SWIR_COMPOSITE,
) -> Registration | Rejection:
    """Sitúa la escena comparando sus imágenes (RGB de 8 bits, en memoria) con la biblioteca, en su orden.

    Primero la SWIR, que da más inliers y aguanta mejor el humo; si no se acepta contra ninguna escena, la
    True Color. Con otra composición SWIR, directamente la True Color. Se para en la primera escena aceptada.
    """
    start = time.perf_counter()
    cv2.setRNGSeed(0)  # FLANN y MAGSAC: el mismo resultado cada vez
    images: list[tuple[ImageName, npt.NDArray[np.uint8]]] = [("true_color", true_color)]
    if swir_composite == DEFAULT_SWIR_COMPOSITE:
        images.insert(0, ("swir", swir))
    attempts: list[Attempt] = []
    for name, image in images:
        query = prepare_query(image)
        for scene in library:
            reference = scene.image(name)
            match = coarse(query, reference.features)
            attempts.append(Attempt(scene.name, name, match.inliers, match.accepted))
            if not match.accepted:
                continue
            fine = refine(query, reference.gray, match)
            fit = fit_georeference(fine, scene.crs, scene.transform)
            return Registration(
                fit.crs, _to_swir_grid(fit.transform, image, swir), fit.residual_m, fine.inliers, scene.name,
                name, time.perf_counter() - start, tuple(attempts),
            )  # fmt: skip
    best = max(attempts, key=lambda a: a.inliers, default=None)
    return Rejection(
        best.reference_scene if best else None, best.inliers if best else 0,
        time.perf_counter() - start, tuple(attempts),
    )  # fmt: skip


def _to_swir_grid(
    transform: Transform, image: npt.NDArray[np.uint8], swir: npt.NDArray[np.uint8]
) -> Transform:
    """La afín de la imagen registrada, pasada a la rejilla de la SWIR por la razón de tamaños."""
    sx, sy = image.shape[1] / swir.shape[1], image.shape[0] / swir.shape[0]
    a, b, c, d, e, f = transform
    return (a * sx, b * sy, c, d * sx, e * sy, f)
