"""Trozos de una máscara (componentes conexos, 8-vecindad) con su área y su posición."""

from dataclasses import dataclass
from typing import Self, cast

import numpy as np
import numpy.typing as npt
from scipy import ndimage as ndi  # pyright: ignore[reportMissingTypeStubs]

from wildfire.core.scene import BoolArray

EIGHT = np.ones((3, 3), bool)

Counts = npt.NDArray[np.intp]


@dataclass(frozen=True)
class ComponentStats:
    pixels: int
    centroid: tuple[float, float]  # (x, y) en píxeles, centro del píxel en c + 0,5
    bbox: tuple[float, float, float, float]  # x0, y0, x1, y1 (bordes de los píxeles)
    window: tuple[slice, slice]  # su caja más 1 px, en las filas y columnas de la máscara de entrada
    mask: BoolArray  # sus píxeles en `window`, sin los de otros trozos
    ranked_pixels: int | None = None  # con `rank_by`, sus píxeles de esa máscara


@dataclass(frozen=True)
class Components:
    """Los trozos de una máscara, etiquetados una vez: cuántos hay y, con `largest`, los más grandes o los que
    más píxeles tienen de otra máscara. Si `mask` es un recorte, `origin` es la columna y la fila de su
    esquina en la imagen, y las posiciones salen en la imagen."""

    count: int
    origin: tuple[int, int]
    labels: npt.NDArray[np.int32]
    pixels: Counts  # los píxeles con trozo (índices planos) y su etiqueta
    label: npt.NDArray[np.int32]
    sizes: Counts  # por etiqueta, de 0 (nada) a count
    sum_r: npt.NDArray[np.float64]
    sum_c: npt.NDArray[np.float64]
    box: tuple[Counts, Counts, Counts, Counts]  # primera y última fila, primera y última columna

    @classmethod
    def of(cls, mask: BoolArray, origin: tuple[int, int] = (0, 0)) -> Self:
        labels, count = cast(tuple[npt.NDArray[np.int32], int], ndi.label(mask, EIGHT))  # pyright: ignore[reportUnknownMemberType]
        # Las cuentas de cada trozo (por su etiqueta, de 1 a count), sin ordenar todos sus píxeles.
        flat = labels.ravel()
        pixels = np.flatnonzero(flat)
        label = flat[pixels]
        rows, cols = np.divmod(pixels, labels.shape[1])
        sizes = np.bincount(label, minlength=count + 1)
        sum_r = np.bincount(label, weights=rows, minlength=count + 1)
        sum_c = np.bincount(label, weights=cols, minlength=count + 1)
        r0, c0 = np.full(count + 1, labels.shape[0]), np.full(count + 1, labels.shape[1])
        r1, c1 = np.zeros(count + 1, np.intp), np.zeros(count + 1, np.intp)
        np.minimum.at(r0, label, rows)
        np.maximum.at(r1, label, rows)
        np.minimum.at(c0, label, cols)
        np.maximum.at(c1, label, cols)
        return cls(int(count), origin, labels, pixels, label, sizes, sum_r, sum_c, (r0, r1, c0, c1))

    def largest(self, limit: int, rank_by: BoolArray | None = None) -> list[ComponentStats]:
        """Los `limit` más grandes, de mayor a menor, cada uno con sus píxeles en su caja más 1 px, donde
        caben su erosión y su dilatación. A igualdad, en el orden de lectura: el de su primer píxel.

        Con `rank_by`, de la forma de la máscara, los `limit` con más píxeles suyos y, a igualdad, los más
        grandes (p. ej., los trozos de fuego por su número de 255)."""
        if self.count == 0:
            return []
        sizes = self.sizes
        ranked = (
            None
            if rank_by is None
            else np.bincount(self.label[rank_by.ravel()[self.pixels]], minlength=self.count + 1)
        )
        # `lexsort` ordena por la última clave y desempata con las anteriores; las dos, estables.
        order = (
            np.argsort(-sizes[1:], kind="stable") if ranked is None else np.lexsort((-sizes[1:], -ranked[1:]))
        )
        (r0, r1, c0, c1), (x0, y0) = self.box, self.origin
        result: list[ComponentStats] = []
        for i in order[:limit] + 1:
            top, left = max(int(r0[i]) - 1, 0), max(int(c0[i]) - 1, 0)
            window = (slice(top, int(r1[i]) + 2), slice(left, int(c1[i]) + 2))
            result.append(
                ComponentStats(
                    pixels=int(sizes[i]),
                    centroid=(
                        float(self.sum_c[i] / sizes[i] + 0.5 + x0),
                        float(self.sum_r[i] / sizes[i] + 0.5 + y0),
                    ),
                    bbox=(float(c0[i] + x0), float(r0[i] + y0), float(c1[i] + 1 + x0), float(r1[i] + 1 + y0)),
                    window=window,
                    mask=self.labels[window] == i,
                    ranked_pixels=None if ranked is None else int(ranked[i]),
                )
            )
        return result
