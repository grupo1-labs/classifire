"""Registro: sitúa en el mapa una imagen sin coordenadas comparándola con la biblioteca de referencia.

Fuera del núcleo, que no lo importa: solo este paquete carga OpenCV y rasterio, así que el camino del
escenario 1 no paga su carga. Método y medidas en R07 (`research/teledeteccion/georreferenciacion.md`).

    library = load_library()                 # o LibraryNotPrepared, con el motivo y el comando
    result = register(true_color, swir, library, scene.swir_composite)   # Registration o Rejection
"""

from wildfire.registration.library import (
    PREPARE_COMMAND,
    PREPARED_DIR,
    SCENES_DIR,
    ImageName,
    LibraryEntry,
    LibraryNotPrepared,
    MissingScene,
    PreparedImage,
    ReferenceScene,
    library_entries,
    load_library,
    prepare_library,
    prepare_reference,
)
from wildfire.registration.search import Attempt, Registration, Rejection, register

__all__ = [
    "PREPARED_DIR",
    "PREPARE_COMMAND",
    "SCENES_DIR",
    "Attempt",
    "ImageName",
    "LibraryEntry",
    "LibraryNotPrepared",
    "MissingScene",
    "PreparedImage",
    "ReferenceScene",
    "Registration",
    "Rejection",
    "library_entries",
    "load_library",
    "prepare_library",
    "prepare_reference",
    "register",
]
