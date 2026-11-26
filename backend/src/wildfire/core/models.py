"""Contrato del análisis (`Analysis`): lo que devuelve la API y lo que se guarda en la carpeta.

Estos modelos son la fuente del contrato. El esquema OpenAPI sale de ellos y la web genera
sus tipos TypeScript a partir de ese esquema (ADR 0006). Un cambio incompatible sube
`SCHEMA_VERSION`, y `make types` regenera los tipos de la web.
"""

from datetime import date, time
from typing import Annotated, Literal, Self

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator

SCHEMA_VERSION = "1.9.0"

QualityStatus = Literal["known", "approximate", "missing"]
LayerKind = Literal["active_fire", "burned_area", "smoke"]
# Las capas de contexto (1.9.0): lo que no es el incendio y explica lo que no marcamos. La ciudad la rellena
# un extra.
ContextKind = Literal["water", "urban"]
Level = Literal["high", "nominal", "low"]
# `gap_filled` (1.1.0): el píxel lo añade el cierre de huecos del área quemada. `edge` y `under_smoke`
# siguen en la lista sin uso: el borde lo dibuja el borde difuso, y el SWIR atraviesa el humo.
Reason = Literal["clipped", "jpeg", "edge", "under_smoke", "growth_only", "gap_filled"]
Unit = Literal["px", "px2", "m", "ha"]
# El lado del que una cifra es un límite: "lower", un mínimo (≥); "upper", un máximo (≤).
Bound = Literal["lower", "upper"]
LayerStatus = Literal["ok", "not_applicable"]
# `failed` (1.2.0): el extra lanzó una excepción. No es `not_applicable`, que es esperado.
ExtraStatus = Literal["pending", "done", "not_applicable", "failed"]
# Las fuentes externas que se pueden permitir, una a una. Los extras añaden las suyas: los núcleos de
# población (`settlements`, 1.5.0) y la escena anterior de la zona (`previous_scene`, 1.6.0).
ExternalSource = Literal["reference_library", "ems", "basemap", "settlements", "previous_scene"]
# De dónde sale la georreferencia, en el orden en que gana (ADR 0009).
GeoreferenceSource = Literal["file", "declared", "registration"]
DateSource = Literal["declared", "file"]
# De dónde sale la hora de la imagen (1.4.0): de los metadatos, declarada o, si no, la de paso de Sentinel-2
# por la zona, que es aproximada.
TimeSource = Literal["file", "declared", "approximate"]

# Del nivel más fiable al menos fiable: el orden en que se dibujan y se listan.
LEVELS: tuple[Level, ...] = ("high", "nominal", "low")
# La intensidad relativa del fuego activo (1.3.0, R03): otra dimensión que el nivel, con su propio tipo para
# que no se mezclen. De la más intensa a la menos: el orden en que se dibujan y se listan.
IntensityClass = Literal["high", "medium", "low"]
INTENSITY_CLASSES: tuple[IntensityClass, ...] = ("high", "medium", "low")


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# --- Ficha de la entrada ---------------------------------------------------------


class QualityItem(Model):
    """Un dato de la entrada con su estado: conocido, aproximado o ausente."""

    status: QualityStatus
    value: str | None = Field(description="Lo que sabemos, en castellano (p. ej., 'PNG', '20 m/px')")
    note: str | None = Field(description="Por qué tiene ese estado")


class InputQuality(Model):
    size: QualityItem
    format: QualityItem
    render: QualityItem
    scale: QualityItem
    georeference: QualityItem


# --- Contornos (GeoJSON) ---------------------------------------------------------

Position = tuple[float, float]


class MultiPolygon(Model):
    type: Literal["MultiPolygon"] = "MultiPolygon"
    coordinates: list[list[list[Position]]]


class FeatureProperties(Model):
    level: Level
    reasons: list[Reason]


class Feature(Model):
    type: Literal["Feature"] = "Feature"
    geometry: MultiPolygon
    properties: FeatureProperties


class FeatureCollection(Model):
    type: Literal["FeatureCollection"] = "FeatureCollection"
    features: list[Feature]


class Contours(Model):
    """Uno o más polígonos por nivel, cada uno con sus motivos. `pixel` está siempre (x = columna,
    y = fila, origen arriba a la izquierda) y es la fuente del dibujo; `lonlat`, solo si hay
    georreferencia."""

    pixel: FeatureCollection
    lonlat: FeatureCollection | None


# --- Medidas ---------------------------------------------------------------------


class Measure(Model):
    """Una cifra con su unidad y su horquilla (`range`), su cota (`bound`) o las dos. Nunca un número suelto:
    sin ninguna de las dos, no valida."""

    value: float
    unit: Unit
    range: tuple[float, float] | None = Field(
        description="Mínimo y máximo al mover el borde 1 px hacia dentro y hacia fuera"
    )
    bound: Bound | None = Field(description="'lower': la cifra es un mínimo (≥); 'upper': un máximo (≤)")

    @model_validator(mode="after")
    def _not_loose(self) -> Self:
        if self.range is None and self.bound is None:
            raise ValueError("una medida sin horquilla ni cota es un número suelto")
        return self


class LevelArea(Model):
    """El área acumulada de un nivel: la de ese nivel y los más seguros, con la horquilla de esa máscara. La
    del nivel más bajo es la de la capa: los niveles no se suman."""

    level: Level
    area: Measure


class Component(Model):
    """Un trozo de la mancha (componente conexo, 8-vecindad)."""

    area: Measure
    centroid_px: Position = Field(description="Centro en píxeles (x, y)")
    centroid_lonlat: Position | None
    bbox_px: tuple[float, float, float, float] = Field(description="x0, y0, x1, y1 en píxeles")


class IntenseComponent(Component):
    """Un trozo de fuego activo entre los más intensos."""

    high_pixels: int | None = Field(
        description="Sus píxeles de clase alta (ρ ≥ 0,79: el 255 de la SWIR por defecto): por esto se "
        "ordenan. Nulo sin clases"
    )


class LayerMeasures(Model):
    area: Measure
    perimeter: Measure
    by_level: list[LevelArea]
    component_count: int
    components: list[Component] = Field(description="Los trozos más grandes, de mayor a menor")


# --- Intensidad relativa del fuego activo (1.3.0) ---------------------------------


class IntensityArea(Model):
    """El área acumulada de una clase: la de esa clase y las más intensas, con la horquilla de esa máscara,
    como `LevelArea`. La de la clase baja es la de la capa."""

    intensity: IntensityClass
    area: Measure


class Intensity(Model):
    """Intensidad relativa del fuego activo (R03 §6): tres clases por el B12 de la SWIR y los trozos más
    intensos. Ordena el fuego de la imagen; no es temperatura ni potencia (MW).

    Las clases van sin contornos: el panel solo enseña su área, y vectorizarlas costaba hasta 0,7 s con
    mucho fuego repartido."""

    method: str
    reason: str | None = Field(description="Por qué no hay clases, en castellano; nulo si las hay")
    by_class: list[IntensityArea] = Field(description="De la clase más intensa a la menos; vacío sin clases")
    most_intense: list[IntenseComponent] = Field(
        description="Hasta 5 trozos, por su número de píxeles de clase alta y, a igualdad, por tamaño. "
        "Sin clases, solo por tamaño"
    )


# --- Perímetro del incendio (1.8.0) ------------------------------------------------


class FirePerimeter(Model):
    """El perímetro del incendio: la línea que rodea el incendio principal, sin los trozos pequeños y con
    los huecos pequeños rellenos, salvo el agua. Es la que se dibuja y se mide; las hectáreas salen siempre
    del área quemada, no de lo que encierra."""

    pixel: MultiPolygon = Field(
        description="Las partes en píxeles de la imagen (x = columna, y = fila): su exterior y los huecos "
        "que quedan"
    )
    lonlat: MultiPolygon | None = Field(description="Lo mismo en lon/lat; nulo sin georreferencia")
    length: Measure = Field(
        description="Su longitud, en m (en px sin escala), con la horquilla de mover la línea 1 px hacia "
        "dentro y hacia fuera. Sin cota: la línea está definida, no es un borde natural"
    )
    parts: int = Field(description="Las partes que rodea: las de 50 ha o más")
    outside: Measure = Field(description="El área quemada que queda fuera de la línea, con su horquilla")
    method: str = Field(description="Cómo sale, en castellano: el cierre, los huecos y las partes")


# --- Capas de contexto (1.9.0) ------------------------------------------------------


class ContextLayer(Model):
    """Una capa de contexto: algo de la imagen que no es el incendio y explica lo que no marcamos, como el
    agua o la ciudad. Se dibuja con su trama; no cuenta en las medidas del incendio ni cambia sus capas."""

    kind: ContextKind
    method: str
    status: LayerStatus
    reason: str | None = Field(description="Motivo de 'not_applicable', en castellano")
    pixel: MultiPolygon | None = Field(
        description="Su contorno en píxeles de la imagen (x = columna, y = fila), como el de las capas; nulo "
        "si no aplica"
    )
    lonlat: MultiPolygon | None = Field(
        description="Lo mismo en lon/lat; nulo sin georreferencia o si no aplica"
    )
    area: Measure | None = Field(description="Su área, con su horquilla; nula si no aplica")
    warnings: list[str]


# --- Capas, extras y tiempos -----------------------------------------------------


class Layer(Model):
    id: str
    kind: LayerKind
    detector: str
    method: str
    status: LayerStatus
    reason: str | None = Field(description="Motivo de 'not_applicable', en castellano")
    contours: Contours | None
    measures: LayerMeasures | None
    warnings: list[str]
    # 1.3.0, con valor por defecto: un análisis 1.2.0 sigue siendo válido.
    intensity: Intensity | None = Field(
        default=None, description="La intensidad relativa: solo en el fuego activo que aplica"
    )
    # 1.8.0, lo mismo: un análisis 1.7.0 sigue siendo válido.
    fire_perimeter: FirePerimeter | None = Field(
        default=None,
        description="El perímetro del incendio: solo en el área quemada, y nulo sin ninguna parte de 50 ha "
        "o más",
    )


class Extra(Model):
    """Un resultado opcional que llega después del básico (ADR 0007 y 0008)."""

    name: str
    status: ExtraStatus
    reason: str | None = Field(
        description="Por qué no aplica o por qué ha fallado, en castellano. En uno hecho, nulo o el aviso "
        "de que pasó de su presupuesto"
    )
    # 1.2.0, con valor por defecto como todo lo nuevo de los modelos que ya existían.
    seconds: float | None = Field(default=None, description="Lo que tardó; nulo si no llegó a ejecutarse")


class Timings(Model):
    """Segundos de cada etapa del resultado básico y el total."""

    read: float
    scene: float
    detectors: float
    measures: float
    write: float
    total: float


# --- Dirección del humo ----------------------------------------------------------
# Los ángulos dicen hacia dónde va el humo (no de dónde viene): 0 = arriba, en sentido horario.
# Es el viento en altura, no el de superficie: no hay `wind_from_deg` a propósito (R06 #2).


def _bearing(value: object) -> object:
    """Lleva un ángulo a [0, 360). En coma flotante, `-1e-15 % 360` da 360.0, que también es 0."""
    if isinstance(value, int | float):
        value = value % 360
        return 0.0 if value >= 360 else value
    return value


# El que produce la dirección no tiene que normalizarla: el contrato la deja siempre en [0, 360).
Bearing = Annotated[float, BeforeValidator(_bearing)]


class Plume(Model):
    """Una pluma, con el frente activo del que sale. Centros en píxeles (x = columna, y = fila)."""

    toward_deg: Bearing = Field(ge=0, lt=360, description="Hacia dónde va su humo, en grados")
    uncertainty_deg: float = Field(ge=30, le=90, description="Mínimo 30°; no es un intervalo de confianza")
    source_px: Position = Field(description="Centro de su frente activo (x, y)")
    smoke_px: Position = Field(description="Centro de masas de su humo (x, y)")


class SmokeDirection(Model):
    """Dirección del humo: el consenso de las plumas (media circular ponderada) y cada pluma."""

    toward_deg: Bearing = Field(ge=0, lt=360, description="Hacia dónde va el humo, en grados")
    uncertainty_deg: float = Field(ge=30, le=90, description="Mínimo 30°; no es un intervalo de confianza")
    reference: Literal["image", "true_north"] = Field(
        description="'image': 0° es arriba de la imagen (escenario 1); 'true_north': 0° es el norte"
    )
    plumes: list[Plume]


# --- Análisis --------------------------------------------------------------------


class ImageRef(Model):
    path: str = Field(description="Ruta relativa a la carpeta del análisis")
    width: int
    height: int


class Images(Model):
    true_color: ImageRef
    swir: ImageRef


class Grid(Model):
    """La cuadrícula de la escena (la de la SWIR): el sistema de coordenadas de los contornos."""

    width: int
    height: int


class Source(Model):
    true_color_name: str
    swir_name: str
    input_variant: str | None


class Georeference(Model):
    """Dónde está la imagen: el CRS, la afín y de dónde salen (ADR 0009)."""

    source: GeoreferenceSource
    crs: str
    transform: tuple[float, float, float, float, float, float] = Field(
        description="La afín en el orden de rasterio (a, b, c, d, e, f), de píxeles de la cuadrícula a `crs`"
    )
    corners_lonlat: tuple[Position, Position, Position, Position] = Field(
        description="Las cuatro esquinas de la imagen: sup. izq., sup. der., inf. der. e inf. izq."
    )
    residual_m: float | None = Field(
        description="Solo con 'registration': el RMS de los inliers en metros. No es el error absoluto"
    )
    inliers: int | None = Field(description="Solo con 'registration'")
    reference_scene: str | None = Field(description="Solo con 'registration': la escena de referencia")


class AcquisitionTime(Model):
    """La hora de la imagen (1.4.0), con su origen, que puede no ser el de la fecha: con un par en PNG y la
    fecha declarada, es la de paso de Sentinel-2 por la zona."""

    utc: time = Field(description="La hora UTC de la toma")
    source: TimeSource = Field(
        description="'file': de los metadatos; 'declared': la declarada; 'approximate': la de paso de "
        "Sentinel-2 por la zona, redondeada al cuarto de hora"
    )


class AcquisitionDate(Model):
    """La fecha de la imagen: declarada por quien la sube o leída de los metadatos de adquisición."""

    value: date
    source: DateSource
    # 1.4.0, con valor por defecto: un análisis 1.3.0 sigue siendo válido.
    time: AcquisitionTime | None = Field(default=None, description="Su hora; nula si no se sabe")


class MapImage(Model):
    path: str = Field(description="Ruta relativa a la carpeta del análisis; la imagen va en EPSG:3857")
    corners_lonlat: tuple[Position, Position, Position, Position] = Field(
        description="Sus cuatro esquinas, en el orden de la fuente `image` de MapLibre: "
        "sup. izq., sup. der., inf. der. e inf. izq."
    )


class MapImages(Model):
    """Las imágenes reproyectadas para el mapa, con sus esquinas en lon/lat: las dos de la imagen y las que
    añaden otros extras."""

    true_color: MapImage
    swir: MapImage
    # 1.6.0, con valor por defecto: un análisis 1.5.0 sigue siendo válido.
    previous_true_color: MapImage | None = Field(
        default=None,
        description="La True Color de la escena anterior en la cuadrícula de la imagen: el «Antes» de "
        "Comparar. Nula hasta que la prepara el extra del área nueva",
    )
    # 1.7.0, con valor por defecto: un análisis 1.6.0 sigue siendo válido.
    smoke_free: MapImage | None = Field(
        default=None,
        description="La imagen sin humo: la True Color con el suelo de debajo del humo reconstruido desde el "
        "SWIR. Reconstruida, no es una foto, y nunca se analiza. Nula hasta que la prepara su extra",
    )

    def all(self) -> list[MapImage]:
        """Todas las que hay: las dos de la imagen y las de los extras."""
        return [
            image for name in type(self).model_fields if isinstance(image := getattr(self, name), MapImage)
        ]


# --- Qué hay cerca del frente activo (1.5.0) ---------------------------------------


class NearbySettlement(Model):
    """Un núcleo cercano: un núcleo de población a ≤ 10 km del frente activo. Su distancia y su rumbo salen
    del punto más próximo del frente: son un dato de la imagen, no una predicción."""

    name: str
    lonlat: Position = Field(description="Su punto, el que da la fuente")
    distance: Measure = Field(
        description="Del punto más próximo del frente activo al suyo, en m, con la horquilla de mover el "
        "frente 1 px"
    )
    bearing_deg: Bearing = Field(
        ge=0,
        lt=360,
        description="Hacia dónde queda desde ese punto del frente: 0 = norte geográfico, en grados",
    )
    front_lonlat: Position = Field(description="El punto más próximo del frente activo")
    population: int | None = Field(
        description="Sus habitantes según la fuente, aproximados; nulo si no los da"
    )
    population_year: int | None = Field(description="El año de esos habitantes")
    in_burned_area: bool = Field(description="Si su punto cae dentro del área quemada")


class Nearby(Model):
    """Qué hay cerca del frente activo: los núcleos cercanos, del más próximo al más lejano."""

    radius_m: float = Field(description="Hasta dónde se mira desde el frente activo, en m")
    attribution: str = Field(description="La cita de la fuente de los núcleos y de sus habitantes")
    settlements: list[NearbySettlement]


# --- El área nueva desde la escena anterior (1.6.0) ---------------------------------


class PreviousScene(Model):
    """La escena anterior de la zona: la Sentinel-2 más reciente de antes del día de la imagen, de las bajadas
    a data/external/sentinel2/."""

    name: str = Field(
        description="Su carpeta en data/external/sentinel2/, p. ej., 'sierra-oeste-2026/2026-07-23_S2A'"
    )
    acquisition_date: AcquisitionDate = Field(description="Su fecha y su hora, de sus metadatos")


class Unseen(Model):
    """Lo que la escena anterior no vio dentro del área quemada de ahora, y no veía quemado: puede ser nuevo o
    no. Cada parte, por su SCL: sin dato (fuera de su pasada, sin dato o defectuoso) o bajo nubes (nube, su
    sombra o cirro; sobre un incendio, a menudo humo)."""

    contours: Contours
    area: Measure
    no_data_area: Measure = Field(description="La parte sin dato entonces")
    cloud_area: Measure = Field(description="La parte bajo nubes entonces")


class NewAreaDirection(Model):
    """Hacia dónde ha crecido el incendio que ya ardía con más área nueva: del centro de lo que ya estaba
    quemado en él al de lo nuevo. Así no se mezclan los centros de dos incendios."""

    toward_deg: Bearing = Field(ge=0, lt=360, description="Hacia dónde: 0 = norte geográfico, en grados")
    from_lonlat: Position = Field(
        description="El centro de lo que ya estaba quemado entonces en ese incendio"
    )
    to_lonlat: Position = Field(description="El centro de su área nueva")


class NewBurnedArea(Model):
    """El área nueva: lo que ha ardido entre la escena anterior y la imagen. Nuestro detector de área quemada
    pasa por la escena anterior en la cuadrícula de la imagen, y lo que veía quemado se resta del área quemada
    de la imagen. Sus contornos y sus medidas son los de una capa, con los niveles del área quemada."""

    previous_scene: PreviousScene
    method: str
    contours: Contours
    measures: LayerMeasures
    unseen: Unseen
    direction: NewAreaDirection | None = Field(
        description="Nula sin un incendio que ya ardiera (≥ 30 ha y ≥ 5 % de lo que se compara en él) y "
        "haya crecido, o si ha crecido hacia todos lados"
    )


class Analysis(Model):
    schema_version: str
    id: str
    source: Source
    grid: Grid
    scale_m: float | None
    images: Images
    input_quality: InputQuality
    layers: list[Layer]
    timings: Timings
    extras: list[Extra]
    warnings: list[str]
    # 1.1.0: los campos nuevos llevan valor por defecto, así que un análisis 1.0.0 sigue siendo válido.
    assumed_scale_m: float | None = Field(
        default=None,
        description="Escala supuesta (m/px) solo para los filtros, si nadie dio la escala. "
        "Nunca convierte las medidas, que siguen en píxeles. Nula si hay escala",
    )
    smoke_direction: SmokeDirection | None = Field(
        default=None, description="Hacia dónde va el humo, con sus plumas. Nula si no hay pluma clara"
    )
    # 1.2.0: lo mismo, todo con valor por defecto.
    georeference: Georeference | None = Field(default=None, description="Nula sin georreferencia")
    external_sources: list[ExternalSource] = Field(
        default_factory=list[ExternalSource], description="Las fuentes externas permitidas"
    )
    acquisition_date: AcquisitionDate | None = Field(default=None, description="Nula si nadie la sabe")
    map_images: MapImages | None = Field(default=None, description="Nula hasta que la prepara su extra")
    # 1.5.0: lo mismo, con valor por defecto.
    nearby: Nearby | None = Field(default=None, description="Nula hasta que la prepara su extra")
    # 1.6.0: lo mismo.
    new_burned_area: NewBurnedArea | None = Field(
        default=None, description="Nula hasta que la prepara su extra"
    )
    # 1.9.0: lo mismo. Van aparte de `layers`, que son las del incendio.
    context_layers: list[ContextLayer] = Field(
        default_factory=list[ContextLayer],
        description="Las capas de contexto, una por tipo: se dibujan con su trama y no cuentan en las "
        "medidas del incendio",
    )
