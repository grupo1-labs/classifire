"""Humo, zona potencialmente oculta y dirección del humo.

Porta `analizar_rgb` de R06 (research/prototipos/r6-humo/metodo.py) sobre la escena ya invertida:

- humo candidato: residuo azul (B02 frente a la recta despejada de B04) > 0,05, fuera de las firmas de nube
  (agua y hielo) y de lo que no es imagen;
- trozos de ≥ 1000 píxeles de trabajo sin contar el agua del suelo (B8A + B12 < 0,1, la de `nbr_indefinido`),
  con al menos 3 píxeles de frente activo y fuego activo de nivel alto a ≤ 24 px;
- todo en una malla de trabajo: con escala, declarada o de la georreferencia, el paso es
  `max(1, round(60 / escala))`, para acercarse a 60 m por píxel; sin ella, el lado largo ≤ 1500 px. La máscara
  vuelve al tamaño de la escena por vecino próximo, sin ganar detalle.

Por pluma, la dirección es el vector del centro de su frente al centro de masas de su humo, ponderado por el
residuo azul. La incertidumbre es el mayor desacuerdo de la PCA y del tensor de estructura con ese vector,
entre 30° y 90°: sensibilidad geométrica, no un intervalo de confianza. Los ángulos van respecto a la imagen
(0 = arriba, sentido horario), porque en el escenario 1 no hay norte.

El consenso es la media circular de las plumas ponderada por su peso. No hay dirección común si se anula o si
la dispersión circular entre plumas, √(−2 ln R), pasa del techo de 90°: resultante R < 0,29. Su
incertidumbre es la mayor de sus plumas y nunca menor que esa dispersión.

Diferencias con R06: no hay modo relativo, porque la carga mantiene el render por defecto y el humo sale
provisional; lo que no es imagen no es humo; la regla de los 250 DN del frente va en reflectancia,
solo con la SWIR lineal (con hcv cae dentro de la otra regla); con escala, el paso de la malla sale de ella
(R06 lo sacaba solo del tamaño, con el lado largo ≤ 1300 px, y la descarga básica iba a 116 m); un trozo sin
dirección (sin viento, el humo se queda sobre su frente) también es humo: se pinta y cuenta para el aviso; y
el agua y lo que no sale de un fuego no son humo (f1/42). R06 se ajustó tierra adentro: en Nules, sin escala,
el agua turbia de la costa pasaba el residuo azul, y unos tejados brillantes del puerto, el frente; en la
batería de R35, también un embalse turbio junto a su fuego. El frente sigue siendo el de R06, que da la
dirección. El fuego activo del registro solo dice si de verdad arde: el de nivel alto, porque un B12 recortado
sin firma física, de nivel bajo, también puede ser una nube.
"""

import math
from dataclasses import dataclass, field
from typing import cast

import numpy as np
import numpy.typing as npt
from scipy import ndimage as ndi  # pyright: ignore[reportMissingTypeStubs]

from wildfire.core.detectors.base import LEVEL_CODES, Detection, DetectionContext, NotApplicable, Requirements
from wildfire.core.detectors.burned_area import UNDEFINED_SUM
from wildfire.core.models import LayerKind, Plume, SmokeDirection
from wildfire.core.scene import BoolArray, FloatArray, Scene

IntArray = npt.NDArray[np.intp]

# La malla de trabajo. Con escala, unos 60 m, la de R06 con la imagen a 20 m. Sin ella, el
# lado largo: paso 1 en las exportaciones de Copernicus Browser (1250–1470 px) y paso 3 a 3864 px.
WORK_CELL_M = 60.0
WORK_MAX_SIDE = 1500

# Parámetros de R06 (`resultados.json`, "parametros"): exploratorios, ajustados con el 24 y el 26 jul.
BLUE_RESIDUAL = 0.05
MIN_COMPONENT_PX = 1000  # píxeles de trabajo sin el agua: unos 3,6 km² a 60 m
ASSOCIATION_PX = 24  # el frente tiene que estar a ≤ 24 píxeles de trabajo del trozo
MIN_FRONT_PX = 3
MIN_PLUME_SHARE = 0.05  # entran en el consenso las plumas que pesan ≥ 5 % de la mayor
UNCERTAINTY_DEG = (30.0, 90.0)  # suelo y techo
# La resultante con la que la dispersión circular √(−2 ln R) llega al techo de 90°: 0,29.
MIN_RESULTANT = math.exp(-((math.pi / 2) ** 2) / 2)
HIDDEN_LIMIT = 0.05  # R11: la zona potencialmente oculta que merece aviso, sin medir

# 250 DN del render lineal ×2,5, con el corte entre 249 y 250 para no depender del redondeo de float32.
LINEAR_DN_250 = 249.5 / 255 / 2.5

METHOD = (
    "Residuo azul > 0,05 (B02 frente a la recta despejada de B04) fuera de las firmas de nube, con la imagen "
    "reducida hasta unos 60 m por píxel (sin escala, hasta 1500 px de lado), en trozos de ≥ 1000 de esos "
    "píxeles, sin contar el agua (B8A + B12 < 0,1), junto a un frente activo con fuego de nivel alto (R06). "
    "La dirección va del centro del frente al centro de masas del humo, respecto a la imagen."
)
NO_PLUME = "Sin pluma clara"
DIVERGENT_PLUMES = "Plumas en direcciones distintas: sin dirección común"
PROVISIONAL = "Humo provisional: revisar el render"
HIDDEN_WARNING = "El humo tapa parte de la imagen: el área quemada puede estar incompleta"


@dataclass(frozen=True)
class Smoke:
    name: str = "blue-residual"
    kind: LayerKind = "smoke"
    requirements: Requirements = field(
        default_factory=lambda: Requirements(bands=("B02", "B03", "B04", "B8A", "B12"))
    )

    def detect(self, scene: Scene, context: DetectionContext) -> Detection | NotApplicable:
        # El frente emisor es el de R06, no el fuego activo del registro (`context.detections`): así se
        # validaron sus umbrales y su dirección. El fuego activo dice de qué trozos sale humo (f1/42).
        step, rows, cols = _work_grid(scene)
        grid = np.ix_(rows, cols)
        b = {name: scene.bands[name][grid] for name in self.requirements.bands}
        linear_swir = scene.swir_render is not None and scene.swir_render.name == "linear"
        high_fire = _high_fire_cells(context.detections.get("active_fire"), step, (rows.size, cols.size))
        work_mask, estimates = _plumes(b, scene.valid[grid], high_fire, linear_swir=linear_swir)

        mask = _to_scene(work_mask, step, scene) & scene.valid  # lo que no es imagen no se puede tapar
        level = np.where(mask, LEVEL_CODES["nominal"], 0).astype(np.uint8)  # medio: la web lo raya en gris
        direction, warnings = _direction(estimates, rows, cols)
        # El humo y el destello del fuego dependen de la inversa de la True Color: sin su render detectado, el
        # humo es provisional (R06) y el fuego avisa de que el destello puede fallar.
        if scene.true_color_render_assumed:
            warnings.insert(0, PROVISIONAL)
        if np.count_nonzero(mask) > HIDDEN_LIMIT * np.count_nonzero(scene.valid):  # del área analizada
            warnings.append(HIDDEN_WARNING)
        return Detection(mask=mask, level=level, method=METHOD, warnings=warnings, smoke_direction=direction)


@dataclass(frozen=True)
class _Estimate:
    """Una pluma en la malla de trabajo (x = columna, y = fila; el píxel j tiene su centro en j)."""

    toward_deg: float
    uncertainty_deg: float
    source: tuple[float, float]  # centro de su frente
    center: tuple[float, float]  # centro de masas de su humo
    weight: float  # suma del residuo azul: peso geométrico, no masa de humo


def _work_grid(scene: Scene) -> tuple[int, IntArray, IntArray]:
    """Paso y filas y columnas de muestra: el centro de cada bloque, también el del último bloque parcial."""
    if scene.scale_m is None:
        step = math.ceil(max(scene.height, scene.width) / WORK_MAX_SIDE)
    else:
        step = round(WORK_CELL_M / scene.scale_m)
    step = max(1, step)
    rows, cols = (np.minimum(np.arange(0, n, step) + step // 2, n - 1) for n in (scene.height, scene.width))
    return step, rows, cols


def _to_scene(work_mask: BoolArray, step: int, scene: Scene) -> BoolArray:
    """Cada píxel de trabajo cubre su bloque de `step` × `step` píxeles de la escena.

    Por índices, y no repitiendo la malla: así solo se reserva la escena, por grande que sea el paso.
    """
    return work_mask[np.arange(scene.height) // step][:, np.arange(scene.width) // step]


def _clear_line(b04: FloatArray, b02: FloatArray, valid: BoolArray) -> tuple[float, float]:
    """Recta B02 = a + m·B04 del suelo despejado (R05): percentil 20 de B02 en 24 tramos de B04.

    El humo solo añade azul, así que lo despejado es la parte baja de cada tramo. Con uno de cada 4 × 4
    píxeles basta. Sin muestra no hay recta (NaN); con el rojo constante, solo el intercepto.
    """
    sample = valid[::4, ::4]
    x, y = b04[::4, ::4][sample], b02[::4, ::4][sample]
    finite = np.isfinite(x) & np.isfinite(y)
    x, y = x[finite], y[finite]
    if not x.size:
        return math.nan, 0.0
    bins = np.digitize(x, np.quantile(x, np.linspace(0.02, 0.98, 25)))
    points = [
        (float(np.median(x[bins == i])), float(np.percentile(y[bins == i], 20)))
        for i in range(1, 25)
        if np.any(bins == i)
    ]
    if len({p[0] for p in points}) < 2:
        return float(np.percentile(y, 20)), 0.0
    m, a = np.polyfit([p[0] for p in points], [p[1] for p in points], 1)
    return float(a), float(m)


def _high_fire_cells(fire: Detection | None, step: int, shape: tuple[int, int]) -> BoolArray:
    """Las celdas de la malla de trabajo con algún píxel de fuego activo de nivel alto, la semilla física: lo
    seguro, como el ancla del incendio principal. Sin la capa de fuego activo, ninguna.

    Por el índice plano de los píxeles de fuego, que son pocos: con `np.nonzero` sobre la imagen entera,
    Ávila-Madrid tardaba 0,1 s; así, 6 ms."""
    cells = np.zeros(shape, np.bool_)
    if fire is not None:
        pixels = np.flatnonzero(fire.mask)
        pixels = pixels[fire.level.ravel()[pixels] == LEVEL_CODES["high"]]
        r, c = np.divmod(pixels, fire.mask.shape[1])
        cells[r // step, c // step] = True
    return cells


def _plumes(
    b: dict[str, FloatArray], valid: BoolArray, high_fire: BoolArray, *, linear_swir: bool
) -> tuple[BoolArray, list[_Estimate]]:
    """Máscara de humo y plumas en la malla de trabajo (`clasificar`, `fuego_activo` y `analizar_campos`)."""
    b02, b03, b04, b8a, b12 = (b[n] for n in ("B02", "B03", "B04", "B8A", "B12"))
    a, m = _clear_line(b04, b02, valid)
    residual = (b02 - (a + m * b04)).astype(np.float32, copy=False)

    visible = np.minimum(np.minimum(b04, b03), b02)
    water_cloud = (visible > 0.23) & (b12 > 0.26) & (b8a > 0.3)
    ice_cloud = (visible > 0.32) & (b8a > 0.34) & (b12 < 0.7 * b8a)
    # Lo que no es imagen (relleno, barra y etiquetas) tampoco es humo, aunque sea azul.
    allowed = valid & np.isfinite(residual) & ~(water_cloud | ice_cloud)

    # El frente emisor de R06, un ancla conservadora: la saturación sola no demuestra fuego.
    front = (b12 >= 0.35) & (b12 > 2 * b8a) & (b12 > 1.7 * b04)
    if linear_swir:
        # R06 admite además el rojo SWIR a ≥ 250 DN: el recorte del lineal (ρ ≥ 0,4) esconde el cociente.
        # Con hcv, 250 DN es ρ ≥ 0,69 y esa regla ya cae dentro de la primera.
        front |= (b12 >= LINEAR_DN_250) & (b12 > 1.7 * b8a) & (b04 < 0.23)
    front &= valid

    seed = (residual > BLUE_RESIDUAL) & allowed
    opened = cast(BoolArray, ndi.binary_opening(seed, iterations=1))  # pyright: ignore[reportUnknownMemberType]
    closed = cast(BoolArray, ndi.binary_closing(opened, iterations=3)) & allowed  # pyright: ignore[reportUnknownMemberType]
    labels, count = cast(tuple[IntArray, int], ndi.label(closed))  # pyright: ignore[reportUnknownMemberType]
    # El tamaño no cuenta el agua del suelo, la de `nbr_indefinido`: el agua turbia pasa el residuo azul, como
    # la de la costa de Nules o un embalse junto a su fuego (f1/42). Sobre el agua sí se pinta el humo de un
    # trozo que llega de tierra: la pluma que cruza un embalse.
    water = valid & (b8a + b12 < UNDEFINED_SUM)
    sizes = np.bincount(labels[~water], minlength=count + 1)
    windows = cast(list[tuple[slice, slice] | None], ndi.find_objects(labels))  # pyright: ignore[reportUnknownMemberType]

    kept = np.zeros(valid.shape, np.bool_)
    found: list[_Estimate] = []
    margin = ASSOCIATION_PX + 4
    height, width = valid.shape
    for i, window in enumerate(windows, 1):
        if window is None or sizes[i] < MIN_COMPONENT_PX:
            continue
        rows = slice(max(0, window[0].start - margin), min(height, window[0].stop + margin))
        cols = slice(max(0, window[1].start - margin), min(width, window[1].stop + margin))
        component = labels[rows, cols] == i
        distance = cast(FloatArray, ndi.distance_transform_edt(~component))  # pyright: ignore[reportUnknownMemberType]
        near = distance <= ASSOCIATION_PX
        source = front[rows, cols] & near
        # El humo sale de un fuego que vemos: junto al frente, fuego activo de nivel alto.
        if np.count_nonzero(source) < MIN_FRONT_PX or not np.any(high_fire[rows, cols] & near):
            continue
        kept[rows, cols] |= component  # es humo aunque no dé dirección: sin viento, se queda sobre su frente
        estimate = _estimate(residual[rows, cols], component, source, offset=(cols.start, rows.start))
        if estimate is not None:
            found.append(estimate)
    return kept, found


def _toward_deg(dx: float, dy: float) -> float:
    """Rumbo en la imagen: 0 = arriba, sentido horario (las filas crecen hacia abajo)."""
    return float(np.degrees(np.arctan2(dx, -dy)) % 360)


def _gap(a: float, b: float) -> float:
    """Diferencia entre dos rumbos, en grados (0–180)."""
    return abs((a - b + 180) % 360 - 180)


def _estimate(
    density: FloatArray, mask: BoolArray, source: BoolArray, offset: tuple[int, int]
) -> _Estimate | None:
    """`estimar_pluma` de R06: el vector frente–centro de masas; la PCA y el tensor dan su incertidumbre.

    El trozo (≥ 1000 px, todos finitos) y su frente (≥ 3 px) ya vienen filtrados por `_plumes`. Si el centro
    del humo cae a menos de 2 píxeles del de su frente, no hay vector ni pluma: None.
    """
    density = np.where(np.isfinite(density), density, 0).astype(np.float32)  # el suavizado no admite NaN
    y, x = np.nonzero(mask)
    fy, fx = np.nonzero(source)
    weights = np.maximum(density[mask], 1e-6).astype(np.float64)
    origin = np.array([fx.mean(), fy.mean()])
    points = np.column_stack([x, y])
    center = np.average(points, axis=0, weights=weights)
    vector = center - origin
    if np.linalg.norm(vector) < 2:
        return None
    toward = _toward_deg(float(vector[0]), float(vector[1]))

    # PCA ponderada: el eje largo del humo, con el sentido que se aleja del frente.
    q = points - center
    _, axes = np.linalg.eigh((q.T * weights) @ q / weights.sum())
    axis = axes[:, -1] if axes[:, -1] @ vector >= 0 else -axes[:, -1]
    # Tensor de estructura: el autovector menor es tangente a las estrías.
    smooth = cast(FloatArray, ndi.gaussian_filter(density, 1))  # pyright: ignore[reportUnknownMemberType]
    gy, gx = np.gradient(smooth)
    interior = cast(BoolArray, ndi.binary_erosion(mask, iterations=2))  # pyright: ignore[reportUnknownMemberType]
    w = np.where(interior, np.maximum(density, 0), 0)
    gxy = np.sum(w * gx * gy)
    tensor = np.array([[np.sum(w * gx * gx), gxy], [gxy, np.sum(w * gy * gy)]])
    _, streaks = np.linalg.eigh(tensor)
    streak = streaks[:, 0] if streaks[:, 0] @ vector >= 0 else -streaks[:, 0]

    disagreement = max(
        _gap(toward, _toward_deg(float(axis[0]), float(axis[1]))),
        _gap(toward, _toward_deg(float(streak[0]), float(streak[1]))),
    )
    floor, ceiling = UNCERTAINTY_DEG
    dx, dy = offset
    return _Estimate(
        toward_deg=toward,
        uncertainty_deg=min(ceiling, max(floor, disagreement)),
        source=(float(origin[0]) + dx, float(origin[1]) + dy),
        center=(float(center[0]) + dx, float(center[1]) + dy),
        weight=float(weights.sum()),
    )


def _direction(
    estimates: list[_Estimate], rows: IntArray, cols: IntArray
) -> tuple[SmokeDirection | None, list[str]]:
    """El consenso de las plumas: la media circular ponderada por su peso, sin los fragmentos de < 5 %."""
    if not estimates:
        return None, [NO_PLUME]
    heaviest = max(e.weight for e in estimates)
    plumes = [e for e in estimates if e.weight >= heaviest * MIN_PLUME_SHARE]
    angles = np.deg2rad([p.toward_deg for p in plumes])
    z = complex(np.average(np.exp(1j * angles), weights=[p.weight for p in plumes]))
    if abs(z) < MIN_RESULTANT:  # también si se anula
        return None, [DIVERGENT_PLUMES]
    # Dispersión circular entre plumas; con una sola, |z| puede pasar de 1 por redondeo.
    dispersion = math.degrees(math.sqrt(max(0.0, -2 * math.log(abs(z)))))
    # El mayor desacuerdo de las plumas, nunca menor que su dispersión. Cada pluma ya trae el suelo de 30°.
    uncertainty = max(dispersion, *(p.uncertainty_deg for p in plumes))

    def px(point: tuple[float, float]) -> tuple[float, float]:
        # Las posiciones que se muestrearon, también en el último bloque parcial; el centro en + 0,5.
        x = np.interp(point[0], np.arange(cols.size), cols)
        y = np.interp(point[1], np.arange(rows.size), rows)
        return float(x) + 0.5, float(y) + 0.5

    return SmokeDirection(
        toward_deg=math.degrees(math.atan2(z.imag, z.real)) % 360,
        uncertainty_deg=min(UNCERTAINTY_DEG[1], uncertainty),  # el techo, también ante el redondeo
        reference="image",
        plumes=[
            Plume(
                toward_deg=p.toward_deg,
                uncertainty_deg=p.uncertainty_deg,
                source_px=px(p.source),
                smoke_px=px(p.center),
            )
            for p in sorted(plumes, key=lambda p: p.weight, reverse=True)
        ],
    ), []
