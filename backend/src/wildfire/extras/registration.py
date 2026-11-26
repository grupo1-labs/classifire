"""Situar en el mapa (extra `registration`, ADR 0009): el registro contra la biblioteca de referencia y,
si se acepta, el análisis otra vez con la georreferencia, por el camino normal.

Antes de volver a analizar, pone en la escena situada el agua permanente de JRC Global Surface Water, ya en su
cuadrícula (`extras/surface_water.py`): va con la biblioteca de referencia, con su mismo
permiso. Sin sus datos, todo sale igual y un aviso da el comando que los baja.

El paquete `wildfire.registration` (OpenCV y rasterio) se importa al usarlo, no al importar este módulo:
el camino del escenario 1 no paga su carga.
"""

import dataclasses
import io
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
import numpy.typing as npt
from PIL import Image

from wildfire.core.analysis import analyze
from wildfire.core.models import Analysis
from wildfire.core.scene import Georeference, OriginalImage, Scene
from wildfire.core.timing import Stopwatch
from wildfire.extras.base import Applied, ExtraContext, NotApplicable, Requirements

if TYPE_CHECKING:
    from wildfire.registration import LibraryEntry, LibraryNotPrepared

# Por debajo, SIFT no encuentra los 25 inliers que pide el registro (R07): no se intenta.
MIN_SIDE_PX = 100


class RegistrationExtra:
    """El extra. `entries` y `prepared_dir`: la biblioteca (por defecto, la lista configurada y su carpeta
    de siempre); las pruebas usan una pequeña."""

    name = "registration"
    requirements = Requirements(external_sources=("reference_library",))
    # Registro ≤ 5 s más un análisis completo ≤ 10 s ("Situar en el mapa").
    budget_s: float | None = 15.0

    def __init__(
        self,
        entries: Sequence["LibraryEntry"] | None = None,
        prepared_dir: Path | None = None,
        water_dir: Path | None = None,
    ) -> None:
        self.entries = entries
        self.prepared_dir = prepared_dir
        self.water_dir = water_dir  # el agua permanente; por defecto, `data/external/agua/`

    def _library_args(self) -> tuple[Sequence["LibraryEntry"], Path]:
        from wildfire.registration import PREPARED_DIR, library_entries

        entries = library_entries() if self.entries is None else self.entries
        return entries, PREPARED_DIR if self.prepared_dir is None else self.prepared_dir

    def check(self, scene: Scene) -> NotApplicable | None:
        """Barata: solo mira la escena y si existen los archivos preparados, sin cargarlos."""
        if scene.georeference is not None:
            return NotApplicable("la escena ya trae georreferencia")
        if min(scene.width, scene.height) < MIN_SIDE_PX:
            size = f"{scene.width} × {scene.height} px"
            return NotApplicable(f"la imagen es demasiado pequeña para situarla en el mapa ({size})")
        ready, _, not_prepared = self._prepared()
        if not_prepared is not None and not ready:
            return NotApplicable(not_prepared.reason, not_prepared.command)
        return None

    def _prepared(self) -> tuple[list["LibraryEntry"], Path, "LibraryNotPrepared | None"]:
        """Las entradas preparadas, en su orden, y lo que falta. Con la lista a medias (una zona añadida que
        en esta máquina aún no se ha preparado) se registra contra lo preparado: las de siempre se siguen
        situando."""
        from wildfire.registration import LibraryNotPrepared

        entries, folder = self._library_args()
        ready = [e for e in entries if (folder / e.file_name).exists()]
        missing = tuple(e.name for e in entries if e not in ready)
        return ready, folder, LibraryNotPrepared(missing) if missing else None

    def run(self, scene: Scene, analysis: Analysis, context: ExtraContext) -> Applied | NotApplicable:
        from wildfire.registration import LibraryNotPrepared, Rejection, load_library, register

        ready, folder, not_prepared = self._prepared()
        library = not_prepared if not_prepared is not None and not ready else load_library(ready, folder)
        if isinstance(library, LibraryNotPrepared):  # se borró entre la comprobación y ahora
            return NotApplicable(library.reason, library.command)
        result = register(_rgb(scene.true_color), _rgb(scene.swir), library, scene.swir_composite)
        if isinstance(result, Rejection):
            if not_prepared is not None:  # quizá la zona es de las que faltan
                return NotApplicable(f"{result.reason}; {not_prepared.reason}", not_prepared.command)
            return NotApplicable(result.reason)
        georeference = Georeference(
            crs=result.crs,
            transform=result.transform,
            source="registration",
            residual_m=result.residual_m,
            inliers=result.inliers,
            reference_scene=result.reference_scene,
        )
        located, notes = _with_permanent_water(
            dataclasses.replace(scene, georeference=georeference), self.water_dir
        )
        # El mismo camino que una escena que trae la georreferencia del archivo (ADR 0009). Sus tiempos no
        # cuentan en `timings`: van en los segundos del extra.
        again = analyze(
            located,
            analysis_id=analysis.id,
            images=analysis.images,
            stopwatch=Stopwatch(),
            main_fire_only=context.main_fire_only,
        )
        if notes:
            again = again.model_copy(update={"warnings": [*again.warnings, *notes]})
        return Applied(again, scene=located)


def _with_permanent_water(scene: Scene, folder: Path | None) -> tuple[Scene, list[str]]:
    """La escena situada con su agua permanente, o tal cual y el aviso de por qué no la tiene."""
    from wildfire.extras.surface_water import WATER_DIR, permanent_water

    found = permanent_water(scene, WATER_DIR if folder is None else folder)
    if isinstance(found, NotApplicable):
        return scene, [f"Sin el agua permanente de JRC Global Surface Water: {found.text}."]
    return dataclasses.replace(scene, permanent_water=found), []


def _rgb(image: OriginalImage) -> npt.NDArray[np.uint8]:
    """La imagen tal como llegó (la que enseña el visor), en RGB de 8 bits."""
    with Image.open(io.BytesIO(image.data)) as decoded:
        return np.asarray(decoded.convert("RGB"))
