"""Biblioteca de referencia: las escenas de referencia, preparadas antes del análisis.

La lista ordenada está en `library.toml`, versionada en git. La preparación (el gris con CLAHE y 40.000
rasgos SIFT de cada render, ~20 MB por escena) se guarda fuera de git, junto a los datos descargados.
"""

import os
import tomllib
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np
import numpy.typing as npt
import rasterio

from wildfire.registration.method import REFERENCE_FEATURES, Features, Gray, Transform, extract, gray

ImageName = Literal["swir", "true_color"]
IMAGES: tuple[ImageName, ...] = ("swir", "true_color")

REPO_ROOT = Path(__file__).resolve().parents[4]
CONFIG = Path(__file__).with_name("library.toml")
SCENES_DIR = REPO_ROOT / "data" / "external" / "sentinel2"
PREPARED_DIR = REPO_ROOT / "data" / "external" / "reference_library"
PREPARE_COMMAND = "wildfire library prepare"


@dataclass(frozen=True)
class LibraryEntry:
    """Una escena de la lista: su nombre (el de la ficha), su zona, su fecha, su carpeta en `SCENES_DIR` y los
    metros por píxel a los que se bajó (20, los de `descargar_escenas.py` por defecto, si no se dice)."""

    name: str
    zone: str
    date: str
    scene: str
    resolution_m: int = 20

    @property
    def file_name(self) -> str:
        return self.scene.replace("/", "_") + ".npz"


class MissingScene(FileNotFoundError):
    """Falta la escena de origen de una entrada: hay que bajarla antes de preparar la biblioteca."""


@dataclass(frozen=True)
class LibraryNotPrepared:
    """Faltan escenas por preparar: el registro no aplica hasta que se ejecute `command`."""

    missing: tuple[str, ...]
    command: str = PREPARE_COMMAND

    @property
    def reason(self) -> str:
        verb = "falta" if len(self.missing) == 1 else "faltan"
        return f"la biblioteca de referencia no está preparada ({verb} {', '.join(self.missing)})"


@dataclass(frozen=True)
class PreparedImage:
    """Una imagen de una escena de referencia: su gris con CLAHE a resolución completa y sus rasgos SIFT."""

    gray: Gray
    features: Features


@dataclass(frozen=True)
class ReferenceScene:
    """Una escena de referencia preparada: su nombre, su georreferencia y sus dos renders."""

    name: str
    crs: str
    transform: Transform
    swir: PreparedImage
    true_color: PreparedImage

    def image(self, name: ImageName) -> PreparedImage:
        return self.swir if name == "swir" else self.true_color


def _prepare_image(image: npt.NDArray[np.uint8]) -> PreparedImage:
    g = gray(image)
    return PreparedImage(g, extract(g, REFERENCE_FEATURES))


def prepare_reference(
    name: str,
    true_color: npt.NDArray[np.uint8],
    swir: npt.NDArray[np.uint8],
    crs: str,
    transform: Transform,
) -> ReferenceScene:
    """Prepara en memoria una escena de referencia a partir de sus renders lineales y su georreferencia."""
    return ReferenceScene(name, crs, transform, _prepare_image(swir), _prepare_image(true_color))


def library_entries() -> tuple[LibraryEntry, ...]:
    """La lista configurada, en su orden."""
    data = tomllib.loads(CONFIG.read_text(encoding="utf-8"))
    return tuple(LibraryEntry(**scene) for scene in data["scene"])


def prepare_library(
    entries: Sequence[LibraryEntry] | None = None,
    scenes_dir: Path = SCENES_DIR,
    out_dir: Path = PREPARED_DIR,
) -> tuple[Path, ...]:
    """Prepara cada escena de la lista y la guarda en `out_dir`; devuelve los archivos escritos.

    Lee los renders lineales que deja `descargar_escenas.py` (`true_color.tif` y `swir.tif`, con su
    georreferencia). Si falta una escena, lanza `MissingScene` con el comando que la baja.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for entry in library_entries() if entries is None else entries:
        path = out_dir / entry.file_name
        _save(_read_scene(entry, scenes_dir / entry.scene), path)
        written.append(path)
    return tuple(written)


def load_library(
    entries: Sequence[LibraryEntry] | None = None,
    out_dir: Path = PREPARED_DIR,
) -> tuple[ReferenceScene, ...] | LibraryNotPrepared:
    """Las escenas preparadas, en el orden de la lista, o lo que falta por preparar."""
    entries = library_entries() if entries is None else entries
    missing = tuple(e.name for e in entries if not (out_dir / e.file_name).exists())
    if missing:
        return LibraryNotPrepared(missing)
    return tuple(_load(e.name, out_dir / e.file_name) for e in entries)


def _read_scene(entry: LibraryEntry, folder: Path) -> ReferenceScene:
    files = {name: folder / f"{name}.tif" for name in IMAGES}
    if not all(path.exists() for path in files.values()):
        raise MissingScene(
            f"falta la escena de {entry.name} en {folder}. Bájala desde la raíz del repo:\n"
            f"uv run scripts/descargar_escenas.py data/external/sentinel2/{entry.scene.split('/')[0]} "
            f"{entry.date} --zona {entry.zone} --resolucion {entry.resolution_m}"
        )
    images: dict[str, npt.NDArray[np.uint8]] = {}
    for name, path in files.items():
        with rasterio.open(path) as src:
            images[name] = np.moveaxis(src.read(), 0, -1)
    with rasterio.open(files["swir"]) as src:
        crs, (a, b, c, d, e, f) = src.crs.to_string(), tuple(src.transform)[:6]
    return prepare_reference(entry.name, images["true_color"], images["swir"], crs, (a, b, c, d, e, f))


def _save(scene: ReferenceScene, path: Path) -> None:
    arrays: dict[str, Any] = {
        "crs": np.array(scene.crs),
        "transform": np.array(scene.transform, np.float64),
    }
    for name in IMAGES:
        image = scene.image(name)
        arrays[f"{name}_gray"] = image.gray
        arrays[f"{name}_points"] = image.features.points
        # SIFT da descriptores enteros de 0 a 255: en uint8 no se pierde nada y ocupan la cuarta parte
        arrays[f"{name}_descriptors"] = image.features.descriptors.astype(np.uint8)
    # Escritura atómica: nunca queda un archivo a medias
    partial = path.with_name(f".{path.stem}.partial.npz")
    np.savez_compressed(partial, **arrays)
    os.replace(partial, path)


def _load(name: str, path: Path) -> ReferenceScene:
    with np.load(path, allow_pickle=False) as data:
        images = {
            image: PreparedImage(
                data[f"{image}_gray"],
                Features(data[f"{image}_points"], data[f"{image}_descriptors"].astype(np.float32)),
            )
            for image in IMAGES
        }
        a, b, c, d, e, f = (float(v) for v in data["transform"])
        return ReferenceScene(
            name, str(data["crs"]), (a, b, c, d, e, f), images["swir"], images["true_color"]
        )
