"""El agua de la propia imagen, una capa de contexto.

La regla del «agua propia» de R31 (`agua_v2` de R29, sobre la de R17): B8A < 0,08, B12 < 0,07 y NBR > −0,2,
porque la ceniza negra no es agua, en masas de 1 ha o más (8-vecindad) con la escala de los filtros. Con un
cambio: donde B8A < 0,015, el NBR no se mira. En los JPEG oficiales, el agua más oscura tiene el NIR casi en
0 (B8A 0–0,011) y el SWIR en su suelo (B12 0,02–0,04), así que su NBR, de −0,5 a −1, es ruido: sin el cambio,
el Burguillo salía a medias en Ávila-Madrid. La ceniza negra de Aragón, por la que se puso la guarda, da B8A
0,027.

Dentro del agua, la guarda del NBR también es ruido: el agua medio oscura del Burguillo da B8A 0,016–0,03,
B12 0,025–0,05 y NBR de −0,37 a −0,2. Con ella, el agua de Ávila-Madrid salía con 1.129 huecos y con bahías.
Por eso, después de las masas:
1. **Las bahías**: los trozos de lo oscuro que no es agua (B8A < 0,08, B12 < 0,07 y
   B8A + B12 < 0,1, donde el NBR no significa nada, como en el área quemada) con la mitad o más de su borde en
   el agua, salen como agua. En Ávila-Madrid suman 136 ha: el Burguillo, San Juan y un embalse en Y. Una
   franja fina de ceniza negra en la orilla, con la mitad o más de su borde en el agua, saldría también: es
   un riesgo aceptado. Con más de la mitad en tierra, no.
2. **Los huecos**: lo que el agua rodea, salvo las islas y lo que el área quemada puede
   marcar como probable.
   - Una isla es un hueco con 1 ha o más de lo que no es agua oscura: válido y con B8A + B12 ≥ 0,1. Un
     islote menor se rellena: la capa no dibuja nada de menos de 1 ha, ni agua ni islas. Una nube fina sobre
     el agua, de 1 ha o más, queda como una isla.
   - Lo que no tiene dato se rellena: dentro del agua, es el agua más negra, que la True Color da en
     (0, 0, 0).
Ninguno de los dos pisa lo que el área quemada puede marcar como probable: las bahías son de B8A + B12 < 0,1,
y los huecos lo dejan fuera.

Es contexto: no lee lo que detectan las capas del incendio ni cambia nada suyo.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import cast

import numpy as np
import numpy.typing as npt
from scipy import ndimage as ndi  # pyright: ignore[reportMissingTypeStubs]
from scipy.sparse import coo_matrix  # pyright: ignore[reportMissingTypeStubs]
from scipy.sparse.csgraph import connected_components  # pyright: ignore[reportMissingTypeStubs, reportUnknownVariableType]

from wildfire.core.detectors.active_fire import SWIR_RENDER_ASSUMED_WARNING
from wildfire.core.detectors.base import Requirements
from wildfire.core.detectors.burned_area import UNDEFINED_SUM
from wildfire.core.detectors.nbr import PROBABLE
from wildfire.core.models import ContextKind
from wildfire.core.scene import BoolArray, Scene

Labels = npt.NDArray[np.int32]
Indices = npt.NDArray[np.intp]
Box = tuple[slice, slice]  # filas y columnas de la imagen

MAX_B8A = 0.08  # el agua de los embalses: B8A ≈ 0,04–0,05 en su interior (R17)
MAX_B12 = 0.07  # B12 ≈ 0,04–0,05 en el agua; el carbón de El Barraco, 0,24 (R17)
MIN_NBR = -0.2  # la ceniza negra da −0,34 y el agua de Sierra Oeste, −0,07 (R29)
# Por debajo, el NIR está casi en 0 y el NBR es ruido: el agua negra de los JPEG oficiales da B8A 0–0,011 y
# NBR de −0,5 a −1; la ceniza negra de Aragón, B8A 0,027 (R29).
NOISY_NBR_B8A = 0.015
MIN_HA = 1.0  # una masa de agua de al menos 1 ha: no una mancha oscura suelta (R17)
EIGHT = np.ones((3, 3), np.bool_)
FOUR = cast(BoolArray, ndi.generate_binary_structure(2, 1))  # pyright: ignore[reportUnknownMemberType]
# Los huecos se buscan en la caja de cada masa con este margen: una bahía que une dos masas puede cerrar un
# hueco fuera de la caja de cada una. Con 8 px salen los mismos que en la imagen entera en los cuatro
# resultados precalculados; sin margen, en Ávila-Madrid se escapaba 1 px.
HOLE_MARGIN_PX = 8
METHOD = (
    "El agua de la propia imagen (R31): B8A < 0,08, B12 < 0,07 y NBR > −0,2, porque la ceniza negra no es "
    "agua, salvo donde B8A < 0,015: ahí el NIR está casi en 0 y el NBR es ruido. En masas de 1 ha o más. "
    "Lo oscuro que tiene la mitad o más de su borde en el agua también es agua, y sus huecos se rellenan "
    "salvo las islas de 1 ha o más y lo que puede ser área quemada probable. Es contexto: no cuenta en las "
    "medidas del incendio."
)
PERMANENT_METHOD = (
    "Con la imagen situada, suma el agua permanente de JRC Global Surface Water (agua el 90 % de los meses o "
    "más, de 1984 a 2021; Source: EC JRC/Google), donde hay imagen: el área quemada no la marca."
)


@dataclass(frozen=True)
class ContextDetection:
    """Dónde está algo del contexto: su máscara, cómo sale y sus avisos, en castellano."""

    mask: BoolArray
    method: str
    warnings: Sequence[str] = ()


@dataclass(frozen=True)
class Water:
    kind: ContextKind = "water"
    requirements: Requirements = field(default_factory=lambda: Requirements(bands=("B8A", "B12")))

    def detect(self, scene: Scene) -> ContextDetection:
        """Las cuentas de las bandas van solo en los píxeles con el NIR oscuro, por su índice plano: en
        Ávila-Madrid son el 1 %. Las masas salen de `ndimage.label` en la imagen entera, que crece poco con el
        agua: 0,15 s en Ávila-Madrid y 0,6 s si un 10 % de esa imagen fuera mar. Unir los píxeles de la lista
        con sus vecinos, como el fuego activo del área quemada, tardaba ahí 3,6 s y 1,7 GB. Las bahías y los
        huecos suman 0,1 s en Ávila-Madrid, casi todo de `find_objects`."""
        b8a = scene.bands["B8A"]
        pixels = np.flatnonzero(b8a < MAX_B8A)
        nir, swir = b8a.ravel()[pixels], scene.bands["B12"].ravel()[pixels]
        total = nir + swir
        nbr = np.divide(nir - swir, total, out=np.zeros_like(total), where=total > 0)
        dark = scene.valid.ravel()[pixels] & (swir < MAX_B12)
        water = pixels[dark & ((nbr > MIN_NBR) | (nir < NOISY_NBR_B8A))]
        method = METHOD
        if scene.permanent_water is not None:  # con la imagen situada: antes de las masas, que lo juntan todo
            water = np.union1d(water, np.flatnonzero(scene.permanent_water & scene.has_image))
            method = f"{METHOD} {PERMANENT_METHOD}"
        mask = np.zeros(b8a.shape, np.bool_)
        mask.ravel()[water] = True
        labels, _ = cast(tuple[Labels, int], ndi.label(mask, EIGHT))  # pyright: ignore[reportUnknownMemberType]
        mass = labels.ravel()[water]
        min_px = MIN_HA * 1e4 / scene.filter_scale_m**2
        sizes = np.bincount(mass)
        mask.ravel()[water[sizes[mass] < min_px]] = False
        boxes = _boxes(labels, np.flatnonzero(sizes >= min_px), HOLE_MARGIN_PX)
        _fill_bays(mask, pixels[dark & (total < UNDEFINED_SUM) & ~mask.ravel()[pixels]])
        for box in boxes:
            _fill_holes(mask, box, scene, min_px)
        warnings = [SWIR_RENDER_ASSUMED_WARNING] if scene.swir_render_assumed else []
        return ContextDetection(mask=mask, method=method, warnings=warnings)


def _boxes(labels: Labels, masses: Indices, margin: int) -> list[Box]:
    """La caja de cada masa (`ndimage.find_objects`, que recorre la imagen una vez), más `margin` px por cada
    lado sin salir de la imagen."""
    height, width = labels.shape
    found = cast(list[Box], ndi.find_objects(labels))  # pyright: ignore[reportUnknownMemberType]
    boxes: list[Box] = []
    for k in map(int, masses):
        rows, cols = found[k - 1]
        boxes.append(
            (
                slice(max(int(rows.start) - margin, 0), min(int(rows.stop) + margin, height)),
                slice(max(int(cols.start) - margin, 0), min(int(cols.stop) + margin, width)),
            )
        )
    return boxes


def _fill_bays(mask: BoolArray, dark: Indices) -> None:
    """Rellena en `mask` las bahías: los trozos (4-vecindad, como el fondo de las masas) de lo oscuro que no
    es agua (`dark`, por su índice plano y en orden) con la mitad o más de su borde en el agua. El borde son
    los lados de sus píxeles que dan fuera del trozo, también al borde de la imagen, que no es agua.

    Los trozos salen de unir cada píxel de la lista con sus vecinos de la lista, sin recorrer la imagen, como
    `_fire_components` del área quemada: lo oscuro que no es agua son pocos píxeles (18.098 en Ávila-Madrid),
    y `ndimage.label` en la imagen entera tardaba 0,13 s."""
    height, width = mask.shape
    n = dark.size
    if not n:
        return
    # Qué vecinos de cada píxel son también de la lista: el de la derecha va justo detrás, y el de debajo,
    # `width` más allá.
    right, left, up = np.zeros(n, np.bool_), np.zeros(n, np.bool_), np.zeros(n, np.bool_)
    right[:-1] = (dark[1:] == dark[:-1] + 1) & (dark[:-1] % width != width - 1)
    left[1:] = right[:-1]
    below = np.minimum(cast(Indices, np.searchsorted(dark, dark + width)), n - 1)
    down = dark[below] == dark + width
    up[below[down]] = True
    first, second = np.flatnonzero(right), np.flatnonzero(down)
    i, j = np.concatenate((first, second)), np.concatenate((first + 1, below[second]))
    graph = coo_matrix((np.ones(i.size, np.bool_), (i, j)), shape=(n, n))
    own = cast(Labels, connected_components(graph, directed=False)[1])  # pyright: ignore[reportUnknownArgumentType]
    count = int(own.max()) + 1
    rows, cols = np.divmod(dark, width)
    water = mask.ravel()
    border, wet = np.zeros(count, np.intp), np.zeros(count, np.intp)
    sides = (
        (-width, up, rows > 0),
        (width, down, rows < height - 1),
        (-1, left, cols > 0),
        (1, right, cols < width - 1),
    )
    for step, linked, inside in sides:
        out = ~linked  # el lado da fuera del trozo
        border += np.bincount(own[out], minlength=count)
        wetted = out & inside
        wetted[wetted] = water[dark[wetted] + step]
        wet += np.bincount(own[wetted], minlength=count)
    mask.ravel()[dark[2 * wet[own] >= border[own]]] = True


def _fill_holes(mask: BoolArray, box: Box, scene: Scene, min_px: float) -> None:
    """Rellena en `mask` los huecos que caen en la caja `box`, salvo las islas y lo que el área quemada puede
    marcar como probable.

    Un hueco es lo que no es agua y el agua rodea: en la caja, lo que no toca su borde, en 4-vecindad porque
    las masas van en 8, como los anillos de su contorno."""
    background, count = cast(
        tuple[Labels, int],
        ndi.label(~mask[box], FOUR),  # pyright: ignore[reportUnknownMemberType]
    )
    enclosed = np.ones(count + 1, np.bool_)
    enclosed[0] = False
    enclosed[np.concatenate((background[0], background[-1], background[:, 0], background[:, -1]))] = False
    if not enclosed.any():
        return
    r, c = np.nonzero(enclosed[background])
    which = background[r, c]  # el hueco de cada píxel
    hole = (r + int(box[0].start)) * mask.shape[1] + c + int(box[1].start)  # por su índice plano en la imagen
    nir, swir = scene.bands["B8A"].ravel()[hole], scene.bands["B12"].ravel()[hole]
    # Lo que no es agua oscura: válido y con B8A + B12 ≥ 0,1, donde el NBR significa algo (como en el área
    # quemada). Una hectárea o más hace una isla.
    lit = scene.valid.ravel()[hole] & (nir + swir >= UNDEFINED_SUM)
    island = np.bincount(which[lit], minlength=count + 1) >= min_px
    mask.ravel()[hole[~island[which] & ~_may_be_probable(scene, hole)]] = True


def _may_be_probable(scene: Scene, pixels: Indices) -> BoolArray:
    """De los píxeles (por su índice plano), los que el área quemada puede marcar como probables: los válidos
    con NBR < −0,25 y B8A + B12 ≥ 0,1, y lo dibujado encima, que toma las bandas del píxel sin dibujo más
    cercano."""
    nir, swir = scene.bands["B8A"].ravel()[pixels], scene.bands["B12"].ravel()[pixels]
    total = nir + swir
    nbr = np.divide(nir - swir, total, out=np.zeros_like(total), where=total > 0)
    probable = scene.valid.ravel()[pixels] & (total >= UNDEFINED_SUM) & (nbr < PROBABLE)
    return probable if scene.overlay is None else probable | scene.overlay.ravel()[pixels]
