"""El área nueva desde la escena anterior (extra `new_burned_area`): lo que ha ardido entre la escena
Sentinel-2 anterior de la zona y la imagen, lo que entonces no se vio y hacia dónde ha crecido. Deja además la
True Color de la escena anterior como imagen del mapa: el «Antes» de Comparar.

- La escena anterior es la más reciente de un día anterior al de la imagen, de las que deja
  `scripts/descargar_escenas.py` en `data/external/sentinel2/<zona>/<fecha>_<satélite>/bandas.tif`: después,
  sin conexión. A igual día, la de hora más tardía. Es de la zona si su caja cubre al menos la mitad de la de
  la imagen, y sirve si trae sus bandas y su SCL.
- Se lleva a la cuadrícula de la imagen (cada píxel, la media de lo que cae en él) y le pasa nuestro detector
  de área quemada como a la imagen: con su fuego activo de ancla y la cercanía del análisis. Lo que veía
  quemado se resta del área quemada que dibuja el análisis.
- Lo que no veía quemado y su SCL da sin dato (o fuera de su pasada) o bajo nubes va aparte, «sin ver
  entonces»: puede ser nuevo o no. Sobre un incendio la SCL toma el humo por nube y el fuego por cirro; lo
  que el detector ve quemado debajo sí se vio, porque la SWIR atraviesa el humo.
- Hacia dónde ha crecido va del centro de lo que ya estaba quemado al del área nueva, en el incendio (un
  trozo del área quemada de ahora) con más área nueva de los que ya ardían.

rasterio se importa al usarlo, como en el resto del camino con georreferencia.
"""

import datetime
import math
from dataclasses import dataclass, replace
from pathlib import Path
from typing import cast

import numpy as np
import numpy.typing as npt
from scipy import ndimage as ndi  # pyright: ignore[reportMissingTypeStubs]

from wildfire.core.detectors import REGISTRY as DETECTORS
from wildfire.core.detectors import Detection, DetectionContext, check_requirements
from wildfire.core.detectors.burned_area import ANCHOR_MIN_HA
from wildfire.core.measures import area_measure, area_range, measure
from wildfire.core.measures.components import EIGHT
from wildfire.core.measures.ground import LONLAT, Box, Ground, bearings, footprint, ground_of
from wildfire.core.models import (
    AcquisitionDate,
    Analysis,
    LayerKind,
    Measure,
    NewAreaDirection,
    NewBurnedArea,
    PreviousScene,
    Unseen,
)
from wildfire.core.scene import BoolArray, FloatArray, Georeference, OriginalImage, Scene
from wildfire.extras.base import (
    Applied,
    ExtraContext,
    NotApplicable,
    Requirements,
    download_zone,
    layer_levels,
)
from wildfire.extras.map_images import write_map_image
from wildfire.inputs.acquisition import acquisition_date
from wildfire.inputs.bands import REFLECTANCE_SCALE, REQUIRED, SCL, identify
from wildfire.inputs.render import render_cb_optimized

SCENES_DIR = Path(__file__).resolve().parents[4] / "data" / "external" / "sentinel2"
SCENE_FILE = "bandas.tif"
# Las que leen los detectores: las del par y la B11, con la que van por la cadena E3 de unas bandas medidas.
READ_BANDS = (*REQUIRED, "B11")
# Una escena es de la zona si su caja cubre al menos esto de la de la imagen: la de una zona vecina que apenas
# la toca, no. La del 23 jul en la Sierra Oeste sí, aunque solo traiga dato en su mitad este.
MIN_COVER = 0.5
# Las clases de la SCL de Sentinel-2 L2A: sin dato, saturado o defectuoso; y sombra de nube, nube de
# probabilidad media y alta, y cirro.
NO_DATA_CLASSES = (0, 1)
CLOUD_CLASSES = (3, 8, 9, 10)
# El fuego activo hace de ancla al área quemada (`DetectionContext.detections`).
DETECTED: tuple[LayerKind, ...] = ("active_fire", "burned_area")
# Un incendio ya ardía si lo que ya estaba quemado en él pasa de `ANCHOR_MIN_HA` (30 ha, lo menor que
# cartografía EFFIS, como el ancla del detector) y es al menos esta parte de lo que se compara: si no, casi
# todo es nuevo.
OLD_MIN_SHARE = 0.05
# Si los dos centros quedan a menos de esta parte del radio de lo nuevo, ha crecido hacia todos lados.
RADIAL_SHARE = 0.25
DOWNLOAD_DAYS = 5  # los días antes de la imagen que baja el comando: Sentinel-2 pasa cada 2 o 3 días
MAP_FILE = "map_previous_true_color.webp"
NO_DATE = "necesita la fecha de la imagen"
NO_SCENE = "falta una escena Sentinel-2 anterior de la zona"
NO_BURNED_AREA = "necesita el área quemada de la imagen, que no aplica"
METHOD = (
    "Nuestro detector de área quemada, como en la imagen, sobre la escena anterior llevada a la cuadrícula "
    "de la imagen (cada píxel, la media de lo que cae en él). El área nueva es el área quemada de la imagen "
    "menos lo que la escena anterior veía quemado. Lo que entonces no se vio, sin dato o bajo nubes según su "
    "SCL, va aparte."
)


@dataclass(frozen=True)
class _Downloaded:
    """Una escena bajada: su archivo, su nombre (`<zona>/<fecha>_<satélite>`), su fecha y su caja."""

    path: Path
    name: str
    acquisition: AcquisitionDate
    box: Box


@dataclass(frozen=True)
class _OnGrid:
    """La escena anterior en la cuadrícula de la imagen: la reflectancia de sus bandas, dónde tenía dato y
    dónde su SCL da nubes."""

    bands: dict[str, FloatArray]
    data: BoolArray
    cloud: BoolArray


class NewBurnedAreaExtra:
    """El extra. `folder`: dónde están las escenas bajadas (por defecto, `data/external/sentinel2/`); las
    pruebas usan otra."""

    name = "new_burned_area"
    requirements = Requirements(external_sources=("previous_scene",), georeference=True)
    budget_s: float | None = 10.0

    def __init__(self, folder: Path | None = None) -> None:
        self.folder = SCENES_DIR if folder is None else folder

    def check(self, scene: Scene) -> NotApplicable | None:
        """La fecha de la imagen y una escena anterior de su zona: solo lee las cabeceras."""
        found = self._find(scene)
        return found if isinstance(found, NotApplicable) else None

    def _find(self, scene: Scene) -> _Downloaded | NotApplicable:
        """La escena anterior de la imagen, o por qué no la hay."""
        ground = ground_of(scene)
        if ground is None:  # lo comprueba `check_extra`; aquí, para el tipo
            return NotApplicable("necesita georreferencia")
        if scene.acquisition_date is None:
            return NotApplicable(NO_DATE)
        day, box = scene.acquisition_date.value, footprint(scene, ground)
        found = _latest_before(self.folder, box, day)
        return NotApplicable(NO_SCENE, _download_command(box, day)) if found is None else found

    def run(self, scene: Scene, analysis: Analysis, context: ExtraContext) -> Applied | NotApplicable:
        found = self._find(scene)
        if isinstance(found, NotApplicable):
            return found
        ground, geo = ground_of(scene), scene.georeference
        if ground is None or geo is None:  # lo comprueba `_find`; aquí, para el tipo
            return NotApplicable("necesita georreferencia")
        if not any(layer.kind == "burned_area" and layer.status == "ok" for layer in analysis.layers):
            return NotApplicable(NO_BURNED_AREA)
        # Con la escala de la georreferencia, como el análisis (`core.analysis.analyze`).
        scene = replace(scene, scale_m=ground.scale_m)
        shape = (scene.height, scene.width)
        then = _on_grid(found.path, geo, shape)
        levels = layer_levels(analysis, "burned_area", shape)
        burned = levels > 0
        burned_then = _burned(_scene_of(then, scene), context.main_fire_only)
        old, missed = burned & burned_then, burned & ~burned_then
        new = missed & then.data & ~then.cloud
        no_data, cloud = missed & ~then.data, missed & then.data & then.cloud
        new_layer = measure(_detection(new, levels), scene)
        unseen_layer = measure(_detection(no_data | cloud, levels), scene)
        new_burned_area = NewBurnedArea(
            previous_scene=PreviousScene(name=found.name, acquisition_date=found.acquisition),
            method=METHOD,
            contours=new_layer.contours,
            measures=new_layer.measures,
            unseen=Unseen(
                contours=unseen_layer.contours,
                area=unseen_layer.measures.area,
                no_data_area=_area(no_data, scene, ground),
                cloud_area=_area(cloud, scene, ground),
            ),
            direction=_direction(burned, old, new, ground),
        )
        map_images = analysis.map_images
        if map_images is not None:  # sin las imágenes del mapa, no hay dónde enseñar la de antes
            rgb = render_cb_optimized(np.stack([then.bands[b] for b in ("B04", "B03", "B02")]))
            image = write_map_image(
                rgb.transpose(1, 2, 0), then.data, geo, (scene.width, scene.height), context.folder / MAP_FILE
            )
            map_images = map_images.model_copy(update={"previous_true_color": image})
        update = {"new_burned_area": new_burned_area, "map_images": map_images}
        return Applied(analysis.model_copy(update=update))


def _latest_before(folder: Path, box: Box, day: datetime.date) -> _Downloaded | None:
    """La escena de la zona de `box` más reciente de un día anterior a `day`; a igual día, la de hora más
    tardía."""
    before = [s for s in _downloaded(folder) if s.acquisition.value < day and _covers(s.box, box)]

    def recency(s: _Downloaded) -> tuple[datetime.date, datetime.time, str]:
        time = s.acquisition.time
        return s.acquisition.value, datetime.time() if time is None else time.utc, s.name

    return max(before, key=recency, default=None)


def _downloaded(folder: Path) -> list[_Downloaded]:
    """Las escenas bajadas que sirven, con su fecha de adquisición (de sus metadatos) y su caja: las que se
    pueden leer y traen sus bandas y su SCL, sin la que no se sabe lo que no vio."""
    import rasterio
    from rasterio.errors import RasterioIOError
    from rasterio.warp import transform_bounds  # pyright: ignore[reportUnknownVariableType]

    found: list[_Downloaded] = []
    for path in sorted(folder.glob(f"*/*/{SCENE_FILE}")):
        try:
            with rasterio.open(path) as src:
                names = identify(path.name, src.descriptions)
                acquisition = acquisition_date(src.tags())
                if isinstance(names, str) or not {*REQUIRED, SCL} <= set(names):
                    continue
                if acquisition is None or src.crs is None:
                    continue
                west, south, east, north = transform_bounds(src.crs, LONLAT, *src.bounds)
        except RasterioIOError:
            continue
        name = path.parent.relative_to(folder).as_posix()
        found.append(_Downloaded(path, name, acquisition, Box(west, south, east, north)))
    return found


def _covers(scene: Box, image: Box) -> bool:
    """Si la caja de la escena cubre al menos `MIN_COVER` de la de la imagen: es de su zona."""
    width = min(scene.east, image.east) - max(scene.west, image.west)
    height = min(scene.north, image.north) - max(scene.south, image.south)
    shared = max(width, 0.0) * max(height, 0.0)
    return shared >= MIN_COVER * (image.east - image.west) * (image.north - image.south)


def _on_grid(path: Path, geo: Georeference, shape: tuple[int, int]) -> _OnGrid:
    """La escena en la cuadrícula de la imagen. Cada banda, la media de sus píxeles con dato que caen en cada
    píxel; con dato y bajo nubes, los píxeles cubiertos al menos a medias. Trae sus bandas y su SCL
    (`_downloaded`)."""
    import rasterio
    from rasterio.transform import Affine
    from rasterio.warp import Resampling
    from rasterio.warp import reproject as warp  # pyright: ignore[reportUnknownVariableType]

    with rasterio.open(path) as src:
        names = identify(path.name, src.descriptions)
        assert not isinstance(names, str)  # lo comprueba `_downloaded`
        read = [name for name in names if name in (*READ_BANDS, SCL)]
        dn = src.read([names.index(name) + 1 for name in read])
        source = {"src_transform": src.transform, "src_crs": src.crs}
    bands = dict(zip(read, dn, strict=True))
    scl = bands.pop(SCL)
    no_data = np.logical_or.reduce([band == 0 for band in bands.values()]) | np.isin(scl, NO_DATA_CLASSES)
    cloud = np.isin(scl, CLOUD_CLASSES) & ~no_data
    stack = np.stack(list(bands.values()))
    stack[:, no_data] = 0
    target = {"dst_transform": Affine(*geo.transform), "dst_crs": geo.crs, "resampling": Resampling.average}
    reflectance = np.zeros((len(bands), *shape), np.float32)
    warp(stack, reflectance, src_nodata=0, dst_nodata=0, **source, **target)
    fraction = np.zeros((2, *shape), np.float32)  # fuera de la escena, 0: sin dato
    warp(np.stack([~no_data, cloud]).astype(np.float32), fraction, **source, **target)
    data = fraction[0] >= 0.5
    reflectance /= REFLECTANCE_SCALE
    return _OnGrid(dict(zip(bands, reflectance, strict=True)), data, data & (fraction[1] >= 0.5))


def _scene_of(then: _OnGrid, scene: Scene) -> Scene:
    """La escena anterior para los detectores, en la cuadrícula de la imagen: válido lo que tenía dato,
    también bajo nubes. Sus imágenes no se enseñan."""
    blank = OriginalImage("escena anterior", "tiff", b"", scene.width, scene.height)
    return Scene(
        bands=then.bands,
        valid=then.data,
        clipped={},
        saturated={},
        radiometry="measured",
        render=None,
        georeference=scene.georeference,
        scale_m=scene.scale_m,
        true_color=blank,
        swir=blank,
    )


def _burned(scene: Scene, main_fire_only: bool) -> BoolArray:
    """Lo que nuestro detector de área quemada ve quemado, con el fuego activo de ancla y la opción del
    análisis."""
    detections: dict[LayerKind, Detection] = {}
    for detector in (d for d in DETECTORS if d.kind in DETECTED):
        context = DetectionContext(main_fire_only=main_fire_only, detections=dict(detections))
        result = check_requirements(detector, scene) or detector.detect(scene, context)
        if isinstance(result, Detection):
            detections[detector.kind] = result
    found = detections.get("burned_area")
    return np.zeros(scene.valid.shape, np.bool_) if found is None else found.mask


def _detection(mask: BoolArray, levels: np.ndarray) -> Detection:
    """La máscara con los niveles del área quemada, para medirla como una capa."""
    return Detection(
        mask=mask, level=np.where(mask, levels, 0).astype(np.uint8), method=METHOD, warn_fragmented=False
    )


def _area(mask: BoolArray, scene: Scene, ground: Ground) -> Measure:
    return area_measure(int(np.count_nonzero(mask)), ground.pixel_area_m2, area_range(mask, scene.has_image))


def _centroid(mask: BoolArray) -> tuple[float, float]:
    """El centro de los píxeles (x, y), con el de cada píxel en c + 0,5."""
    rows, cols = np.nonzero(mask)
    return float(cols.mean()) + 0.5, float(rows.mean()) + 0.5


def _direction(burned: BoolArray, old: BoolArray, new: BoolArray, ground: Ground) -> NewAreaDirection | None:
    """Hacia dónde ha crecido el incendio que ya ardía con más área nueva: del centro de lo que ya estaba
    quemado en él al de lo nuevo. Un incendio es un trozo del área quemada de ahora (8-vecindad), y ya ardía
    si lo que ya estaba quemado en él pasa de `ANCHOR_MIN_HA` y es al menos el `OLD_MIN_SHARE` de lo que se
    compara. Nula sin un incendio así o si ha crecido hacia todos lados."""
    labels, count = cast(tuple[npt.NDArray[np.int32], int], ndi.label(burned, EIGHT))  # pyright: ignore[reportUnknownMemberType]
    old_by, new_by = (np.bincount(labels[mask], minlength=count + 1) for mask in (old, new))
    min_old = ANCHOR_MIN_HA * 1e4 / ground.pixel_area_m2
    burning = (new_by > 0) & (old_by >= min_old) & (old_by >= OLD_MIN_SHARE * (old_by + new_by))
    if not burning.any():
        return None
    chosen = int(np.argmax(np.where(burning, new_by, 0)))
    fire = labels == chosen
    centers = np.array([_centroid(old & fire), _centroid(new & fire)])
    shift = float(np.hypot(*np.diff(ground.utm_xy(centers), axis=0)[0]))
    if shift < RADIAL_SHARE * math.sqrt(int(new_by[chosen]) * ground.pixel_area_m2 / math.pi):
        return None
    start, end = ground.lonlat(centers)
    return NewAreaDirection(
        toward_deg=float(bearings(start[None], end[None])[0]),
        from_lonlat=(float(start[0]), float(start[1])),
        to_lonlat=(float(end[0]), float(end[1])),
    )


def _download_command(box: Box, day: datetime.date) -> str:
    """El comando que baja las escenas de los días antes de la imagen, con su caja, en una zona por su
    centro."""
    bbox, zone = download_zone(box)
    days = " ".join((day - datetime.timedelta(days=n)).isoformat() for n in range(DOWNLOAD_DAYS, 0, -1))
    return f"uv run scripts/descargar_escenas.py data/external/sentinel2/{zone} {days} --bbox {bbox}"
