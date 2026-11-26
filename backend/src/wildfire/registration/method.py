"""El método de R07, portado de `research/prototipos/r7-registro/registro.py` (solo SIFT).

1. Grueso: SIFT de la imagen reducida contra los rasgos de la referencia a resolución completa.
2. Afinado: la referencia se deforma a la rejilla de la imagen y se vuelve a emparejar.
3. Georreferencia: una afín en el CRS candidato que mejor explica los inliers, descartando atípicos, con el
   residuo en metros de la UTM.

Coordenadas siempre continuas, como el transform de rasterio: el píxel (col, fila) cubre
[col, col+1) × [fila, fila+1) y su centro está en col+0,5. Así, reducir una imagen a la mitad es dividir las
coordenadas entre 2, sin medios píxeles sueltos.
"""

from dataclasses import dataclass

import cv2
import numpy as np
import numpy.typing as npt
from rasterio.warp import transform as reproject_points

Gray = npt.NDArray[np.uint8]
Points = npt.NDArray[np.float64]  # (n, 2), píxeles continuos
Matrix = npt.NDArray[np.float64]  # 3 × 3
Transform = tuple[float, float, float, float, float, float]  # afín en el orden de rasterio: a, b, c, d, e, f

WORK_SIDE = 1600  # lado mayor al que se reduce la imagen para emparejar
QUERY_FEATURES = 8000
REFERENCE_FEATURES = 40_000  # se extraen una vez por escena de referencia, al prepararla
RATIO_TEST = 0.8  # test de Lowe
COARSE_THRESHOLD_PX = 3.0  # en píxeles de la referencia
FINE_THRESHOLD_PX = 2.0  # en píxeles de la imagen reducida

# Cuándo se acepta (R07): una imagen de satélite exportada va con el norte arriba
MIN_INLIERS = 25
MAX_ROTATION_DEG = 15.0
AXIS_SCALE_RATIO = (0.4, 2.5)

# Continuo → índice de OpenCV (centros enteros)
_TO_INDEX = np.array([[1.0, 0, -0.5], [0, 1, -0.5], [0, 0, 1]])


@dataclass(frozen=True)
class Features:
    """Rasgos SIFT: posiciones en píxeles continuos y descriptores (`float32`, como los pide FLANN)."""

    points: npt.NDArray[np.float32]
    descriptors: npt.NDArray[np.float32]


@dataclass(frozen=True)
class Query:
    """La imagen que se registra, preparada una vez: su gris reducido, el factor y sus rasgos."""

    gray: Gray
    factors: npt.NDArray[np.float64]  # tamaño original / reducido, por eje (x, y)
    features: Features


@dataclass(frozen=True)
class Match:
    """Un emparejamiento de la imagen con una referencia y sus inliers."""

    to_reference: Matrix | None  # 3 × 3: píxeles de la imagen original → píxeles de la referencia
    inliers: int
    query_points: Points  # los inliers, en la imagen original...
    reference_points: Points  # ...y en la referencia

    @property
    def accepted(self) -> bool:
        """La regla de R07, la única que decide si un emparejamiento vale."""
        m = self.to_reference
        return m is not None and plausible(m) and self.inliers >= MIN_INLIERS


@dataclass(frozen=True)
class Fit:
    """La afín de la imagen en el CRS que mejor explica los inliers, y su residuo."""

    crs: str
    transform: Transform
    residual_m: float  # RMS de los inliers, en metros de la UTM


def gray(image: npt.NDArray[np.uint8]) -> Gray:
    """Un canal de 8 bits con el contraste local igualado (CLAHE), para que renders distintos se parezcan."""
    luminance = image[..., :3].mean(axis=-1) if image.ndim == 3 else image
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    return np.asarray(clahe.apply(np.round(luminance).astype(np.uint8)), np.uint8)


def reduce(image: Gray, side: float) -> tuple[Gray, npt.NDArray[np.float64]]:
    """Reduce con INTER_AREA a `side` de lado mayor como mucho; devuelve la imagen y el factor por eje."""
    height, width = image.shape[:2]
    f = max(height, width) / side
    if f <= 1:
        return image, np.array([1.0, 1.0])
    small = cv2.resize(image, (round(width / f), round(height / f)), interpolation=cv2.INTER_AREA)
    return np.asarray(small, np.uint8), np.array([width / small.shape[1], height / small.shape[0]])


def extract(image: Gray, n: int) -> Features:
    keypoints, descriptors = cv2.SIFT.create(nfeatures=n).detectAndCompute(image, None)
    if descriptors is None or len(keypoints) == 0:
        return Features(np.empty((0, 2), np.float32), np.empty((0, 128), np.float32))
    points = np.array([k.pt for k in keypoints], np.float32).reshape(-1, 2) + np.float32(0.5)
    return Features(points, np.asarray(descriptors, np.float32))


def prepare_query(image: npt.NDArray[np.uint8]) -> Query:
    small, factors = reduce(gray(image), WORK_SIDE)
    return Query(small, factors, extract(small, QUERY_FEATURES))


def _match(query: Features, reference: Features) -> tuple[Points, Points]:
    if len(query.points) < 2 or len(reference.points) < 2:
        return np.empty((0, 2)), np.empty((0, 2))
    flann = cv2.FlannBasedMatcher({"algorithm": 1, "trees": 4}, {"checks": 64})
    pairs = flann.knnMatch(query.descriptors, reference.descriptors, k=2)
    good = [p[0] for p in pairs if len(p) == 2 and p[0].distance < RATIO_TEST * p[1].distance]
    return (
        query.points[[m.queryIdx for m in good]].astype(np.float64),
        reference.points[[m.trainIdx for m in good]].astype(np.float64),
    )


def _estimate(
    image_pts: Points, ref_pts: Points, threshold: float
) -> tuple[Matrix | None, npt.NDArray[np.bool_]]:
    """Afín robusta (MAGSAC++) de puntos de la imagen a puntos de la referencia."""
    if len(image_pts) < 6:
        return None, np.zeros(len(image_pts), bool)
    m, inliers = cv2.estimateAffine2D(
        image_pts.astype(np.float32), ref_pts.astype(np.float32), method=cv2.USAC_MAGSAC,
        ransacReprojThreshold=threshold, maxIters=20000, confidence=0.9999,
    )  # fmt: skip
    if m is None or inliers is None:
        return None, np.zeros(len(image_pts), bool)
    return np.vstack([m, [0.0, 0.0, 1.0]]), inliers.ravel().astype(bool)


def plausible(matrix: Matrix) -> bool:
    """Sin espejo, sin giro grande y con el píxel casi cuadrado: una exportación con el norte arriba."""
    a = matrix[:2, :2] / matrix[2, 2]
    sx, sy = np.linalg.norm(a[:, 0]), np.linalg.norm(a[:, 1])
    rotation = np.degrees(np.arctan2(a[1, 0], a[0, 0]))
    low, high = AXIS_SCALE_RATIO
    return bool(np.linalg.det(a) > 0 and abs(rotation) < MAX_ROTATION_DEG and low < sx / sy < high)


def _scale(f: npt.NDArray[np.float64]) -> Matrix:
    return np.diag([f[0], f[1], 1.0])


def _apply(matrix: Matrix, points: Points) -> Points:
    moved = np.c_[points, np.ones(len(points))] @ matrix.T
    return moved[:, :2] / moved[:, 2:]


def _no_match() -> Match:
    return Match(None, 0, np.empty((0, 2)), np.empty((0, 2)))


def coarse(query: Query, reference: Features) -> Match:
    """El grueso: la imagen reducida contra los rasgos de la referencia a resolución completa."""
    image_pts, ref_pts = _match(query.features, reference)
    small_to_ref, inliers = _estimate(image_pts, ref_pts, COARSE_THRESHOLD_PX)
    if small_to_ref is None:
        return _no_match()
    return Match(
        small_to_ref @ np.linalg.inv(_scale(query.factors)), int(inliers.sum()),
        image_pts[inliers] * query.factors, ref_pts[inliers],
    )  # fmt: skip


def refine(query: Query, reference: Gray, initial: Match) -> Match:
    """Afina un grueso aceptado: deforma la referencia a la rejilla de la imagen reducida (así queda
    recortada a su huella y a su escala) y vuelve a emparejar. Si el afinado no se acepta, devuelve el
    grueso."""
    assert initial.to_reference is not None
    small_to_ref = initial.to_reference @ _scale(query.factors)
    # Si la referencia es más fina que la imagen reducida, se reduce antes de deformar, para no crear aliasing
    s = float(np.sqrt(abs(np.linalg.det(small_to_ref[:2, :2]))))
    ref_small, ref_factors = (
        reduce(reference, max(reference.shape) / s) if s > 1.5 else (reference, np.array([1.0, 1.0]))
    )
    m = _TO_INDEX @ np.linalg.inv(_scale(ref_factors)) @ small_to_ref @ np.linalg.inv(_TO_INDEX)
    size = (query.gray.shape[1], query.gray.shape[0])
    warped = cv2.warpPerspective(ref_small, m, size, flags=cv2.WARP_INVERSE_MAP | cv2.INTER_LINEAR)
    valid = cv2.warpPerspective(
        np.full_like(ref_small, 255), m, size, flags=cv2.WARP_INVERSE_MAP | cv2.INTER_NEAREST
    )
    # La referencia deformada está en la rejilla de la imagen reducida: los puntos de las dos se comparan ahí
    image_pts, warped_pts = _match(query.features, extract(np.asarray(warped, np.uint8), QUERY_FEATURES))
    index = np.clip(warped_pts.astype(int), 0, [size[0] - 1, size[1] - 1])
    inside = valid[index[:, 1], index[:, 0]] > 0
    image_pts, warped_pts = image_pts[inside], warped_pts[inside]
    correction, inliers = _estimate(image_pts, warped_pts, FINE_THRESHOLD_PX)
    if correction is None:
        return initial
    fine = Match(
        small_to_ref @ correction @ np.linalg.inv(_scale(query.factors)), int(inliers.sum()),
        image_pts[inliers] * query.factors, _apply(small_to_ref, warped_pts[inliers]),
    )  # fmt: skip
    return fine if fine.accepted else initial


def utm_crs(lon: float, lat: float) -> str:
    """La zona UTM de un punto (WGS 84)."""
    zone = int((lon + 180) // 6) % 60 + 1
    return f"EPSG:{32600 + zone if lat >= 0 else 32700 + zone}"


def _reproject(src: str, dst: str, x: npt.NDArray[np.float64], y: npt.NDArray[np.float64]) -> Points:
    if src == dst:
        return np.c_[x, y]
    moved = reproject_points(src, dst, x.tolist(), y.tolist())
    return np.c_[np.asarray(moved[0], np.float64), np.asarray(moved[1], np.float64)]


def fit_georeference(match: Match, crs: str, transform: Transform) -> Fit:
    """La afín de la imagen en el CRS candidato de menor residuo: la UTM de la huella, el de la referencia,
    EPSG:3857 o EPSG:4326.

    Así se corrige que una exportación en EPSG:3857 o 4326 no es afín respecto a la UTM (unos 100 m en 50 km).
    En huellas pequeñas varios CRS encajan casi igual: el elegido no identifica la proyección de origen (R13).
    El residuo se mide siempre en metros de la UTM de la huella, aunque la referencia esté en grados.
    """
    a, b, c, d, e, f = transform
    x = a * match.reference_points[:, 0] + b * match.reference_points[:, 1] + c
    y = d * match.reference_points[:, 0] + e * match.reference_points[:, 1] + f
    lonlat = _reproject(crs, "EPSG:4326", x, y)
    metric = utm_crs(*np.median(lonlat, axis=0))
    truth = _reproject(crs, metric, x, y)
    design = np.c_[match.query_points, np.ones(len(match.query_points))]
    best: Fit | None = None
    for candidate in dict.fromkeys((metric, crs, "EPSG:3857", "EPSG:4326")):
        target = _reproject(crs, candidate, x, y)
        keep = np.ones(len(design), bool)
        residuals = np.zeros(len(design))
        coefficients = np.zeros((3, 2))
        for _ in range(2):  # mínimos cuadrados y un recorte de atípicos
            coefficients = np.linalg.lstsq(design[keep], target[keep], rcond=None)[0]
            predicted = design @ coefficients
            residuals = np.linalg.norm(_reproject(candidate, metric, *predicted.T) - truth, axis=1)
            keep = residuals <= 3 * np.median(residuals) + 1e-6
        residual = float(np.sqrt(np.mean(residuals[keep] ** 2)))
        if best is None or residual < best.residual_m:
            (ca, cb, cc), (cd, ce, cf) = coefficients[:, 0], coefficients[:, 1]
            best = Fit(
                candidate, (float(ca), float(cb), float(cc), float(cd), float(ce), float(cf)), residual
            )
    assert best is not None
    return best
