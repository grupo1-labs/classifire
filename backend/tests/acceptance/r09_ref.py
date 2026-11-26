"""Métricas frente a Copernicus EMS: el bloque de referencia de R09, portado tal cual.

Fuente: research/teledeteccion/metodologia-operativa.md §6. Solo cambian la
cabecera de dependencias PEP 723 (aquí las da el grupo `acceptance` de pyproject.toml), la ruta
de EMS, que va desde la raíz del repo, la autocomprobación, que pasa a las pruebas, `case_grid`,
que lee `crs` y `transform` de un caso sin escena, y `ems_ground_truth_on`, la misma verdad
en una malla cualquiera, p. ej. de la UTM local. Es una ayuda de pruebas: la aplicación
nunca la importa.
"""

# ruff: noqa
# pyright: basic
import json
import math
from pathlib import Path

import numpy as np
import rasterio
import shapely
from pyproj import CRS, Transformer
from rasterio.features import rasterize
from rasterio.transform import Affine
from scipy import ndimage as ndi
from scipy.optimize import linear_sum_assignment
from scipy.spatial import cKDTree

EMS = Path(__file__).resolve().parents[3] / "data/external/ems-emsr900"


def ems_layer(product, layer):
    """Geometrías (CRS84) y atributos de una capa EMS, p. ej. ('AOI03_DEL_M0', 'observedEventA')."""
    f = next((EMS / product).glob(f"*_{layer}_v1.json"), None)
    feats = json.loads(f.read_text())["features"] if f else []
    return [shapely.geometry.shape(x["geometry"]) for x in feats], [x["properties"] for x in feats]


def case_grid(case_dir, image="swir"):
    """Malla de la imagen del caso en el CRS de la escena: recorte (si lo hay) y escala al tamaño REAL de la imagen.
    Sin escena, la malla de la propia imagen: su `crs` y su `transform`."""
    case_dir = Path(case_dir)
    case = json.loads((case_dir / "caso.json").read_text())
    with rasterio.open(next(case_dir.glob(f"{image}.*"), case_dir / "bandas.tif")) as s:
        h, w = s.height, s.width
    if "escena" not in case:
        return Affine(*case["transform"]), case["crs"], (h, w)
    with rasterio.open(Path(__file__).resolve().parents[3] / case["escena"] / "bandas.tif") as s:
        T, crs, W, H = s.transform, s.crs, s.width, s.height
    ox, oy = case.get("recorte_px_origen", (0, 0))
    cw, ch = case.get("recorte_px_tamano", (W, H))
    return T * Affine.translation(ox, oy) * Affine.scale(cw / w, ch / h), crs, (h, w)


def ems_ground_truth(case_dir, products, valid, image="swir"):
    """Verdad EMS en la malla del caso. `valid`: píxeles con dato de nuestra imagen.
    Dominio = AOI ∩ huellas 'Image Footprint' − (notAnalysedA ∪ huellas 'Not Analysed - No data') ∩ valid."""
    return ems_ground_truth_on(case_grid(case_dir, image), products, valid)


def ems_ground_truth_on(grid, products, valid):
    """Lo mismo en la malla `grid` = (transform, crs, (alto, ancho)); `valid`, en esa malla."""
    T, crs, shape = grid
    metric_crs = CRS.from_user_input(crs)
    if (
        not metric_crs.is_projected
        or metric_crs.to_epsg() == 3857
        or any(a.unit_conversion_factor != 1 for a in metric_crs.axis_info[:2])
    ):
        raise ValueError(
            "Reproyecta a un CRS métrico local en metros (p. ej., UTM); no grados, pies ni EPSG:3857"
        )
    px_size_m = (math.hypot(T.b, T.e), math.hypot(T.a, T.d))  # (alto, ancho), admite rotación
    axis_cos = (T.a * T.b + T.d * T.e) / math.prod(px_size_m)
    # |cos θ| ≤ 1e-3 limita el error relativo de distancia a <0,051 %: 1/sqrt(1-|cos θ|) - 1.
    if abs(axis_cos) > 1e-3:
        raise ValueError(
            "La malla debe ser casi ortogonal (|cos θ| ≤ 1e-3): reproyecta a píxeles rectangulares"
        )
    px_m = math.sqrt(abs(T.a * T.e - T.b * T.d))  # lado del cuadrado de área equivalente
    valid = np.asarray(valid, bool)
    fwd = Transformer.from_crs("OGC:CRS84", crs, always_xy=True)
    proj = lambda gs: list(
        shapely.transform(
            np.array(gs, dtype=object), lambda xy: np.column_stack(fwd.transform(xy[:, 0], xy[:, 1]))
        )
    )
    burned, lines, points, dom = [], [], [], []
    for p in products:
        burned += proj(ems_layer(p, "observedEventA")[0])
        lines += proj(ems_layer(p, "observedEventL")[0])
        points += proj(ems_layer(p, "observedEventP")[0])
        fp, props = ems_layer(p, "imageFootprintA")
        fp = proj(fp)
        img = shapely.intersection_all([g for g, q in zip(fp, props) if q["obj_type"] == "Image Footprint"])
        na = proj(ems_layer(p, "notAnalysedA")[0]) + [
            g for g, q in zip(fp, props) if q["obj_type"] != "Image Footprint"
        ]
        aoi = shapely.union_all(proj(ems_layer(p, "areaOfInterestA")[0]))
        dom.append(aoi.intersection(img).difference(shapely.union_all(na)))
    domain = rasterize(dom, shape, transform=T, dtype="uint8").astype(bool) & valid
    if not domain.any():  # sin solape con el AOI o sin píxeles válidos: las métricas salen NaN o vacías
        z = np.zeros(shape, bool)
        return dict(
            domain=z,
            burned=z,
            a_ref_ha=0.0,
            front=z,
            flames_px=np.zeros((0, 2)),
            px_m=px_m,
            px_size_m=px_size_m,
        )
    # Fracción quemada por píxel: se rasteriza a <=5 m y se agrega. La regla del centro a 20 m es una moneda al aire:
    # los polígonos EMS siguen la malla de 10 m de Sentinel-2 y cada centro de 20 m cae en una esquina suya.
    k = math.ceil(max(px_size_m) / 5)
    rows, cols = np.nonzero(domain)
    r0, r1, c0, c1 = rows.min(), rows.max() + 1, cols.min(), cols.max() + 1
    fine = rasterize(
        burned,
        ((r1 - r0) * k, (c1 - c0) * k),
        dtype="uint8",
        transform=T * Affine.translation(c0, r0) * Affine.scale(1 / k),
    )
    frac = np.zeros(shape, np.float32)
    frac[r0:r1, c0:c1] = fine.reshape(r1 - r0, k, c1 - c0, k).mean(axis=(1, 3))
    inv = ~T
    flames = (
        np.array([inv * (g.x, g.y) for g in points]).reshape(-1, 2)[:, ::-1] - 0.5
    )  # (fila, col); centro = entero
    rc = np.floor(flames + 0.5).astype(int)  # celda que contiene el punto; intervalo [inicio, fin)
    inside = [0 <= r < shape[0] and 0 <= c < shape[1] and domain[r, c] for r, c in rc]
    return dict(
        domain=domain,
        burned=(frac >= 0.5) & domain,
        a_ref_ha=float(frac[domain].sum()) * px_m**2 / 1e4,
        front=(
            rasterize(lines, shape, transform=T, all_touched=True, dtype="uint8").astype(bool) & domain
            if lines
            else np.zeros(shape, bool)
        ),
        flames_px=flames[np.array(inside, bool)],
        px_m=px_m,
        px_size_m=px_size_m,
    )


def burned_area_metrics(pred, t, buffer_px=0):
    """IoU (= OAu de la validación EMS), Dice (= F1), CE, OE y error de área frente al área vectorial de EMS.
    buffer_px > 0 ignora los píxeles a <= buffer_px del borde de la referencia, a los dos lados (solo sensibilidad)."""
    pred, domain, ref = np.asarray(pred, bool), np.asarray(t["domain"], bool), np.asarray(t["burned"], bool)
    m = domain.copy()
    if buffer_px and ref.any() and not ref.all():  # una referencia uniforme no tiene borde interior
        m &= np.where(ref, ndi.distance_transform_edt(ref), ndi.distance_transform_edt(~ref)) > buffer_px
    p, r = pred[m], ref[m]
    tp, fp, fn = np.count_nonzero(p & r), np.count_nonzero(p & ~r), np.count_nonzero(~p & r)
    nan = float("nan")  # convenio Fire_cci: sin área quemada en ningún lado, IoU y Dice no están definidos
    a_pred = np.count_nonzero(pred & domain) * t["px_m"] ** 2 / 1e4
    return dict(
        iou=tp / (tp + fp + fn) if tp + fp + fn else nan,
        dice=2 * tp / (2 * tp + fp + fn) if tp + fp + fn else nan,
        ce=fp / (tp + fp) if tp + fp else nan,
        oe=fn / (tp + fn) if tp + fn else nan,
        area_err_pct=(a_pred - t["a_ref_ha"]) / t["a_ref_ha"] * 100 if t["a_ref_ha"] else nan,
        a_pred_ha=a_pred,
        a_ref_ha=t["a_ref_ha"],
    )


def _pixel_distances(source, target, sizes):
    """Distancias exactas de centros enteros a rectángulos de la otra máscara.
    Fuera de un píxel, el punto más cercano es una esquina o el centro de un lado.
    Basta indexar esos ocho puntos de los píxeles del borde; los solapes valen cero."""
    outside = ~target[source]
    distances = np.zeros(int(source.sum()), float)
    if outside.any():
        border = np.argwhere(target & ~ndi.binary_erosion(target))
        offsets = np.array([(r, c) for r in (-0.5, 0, 0.5) for c in (-0.5, 0, 0.5) if r or c])
        points = (border[:, None, :] + offsets).reshape(-1, 2) * sizes
        distances[outside] = cKDTree(points).query(np.argwhere(source)[outside] * sizes)[0]
    return distances


def active_front_metrics(pred, t, taus=(20, 40, 60, 100)):
    """Frente detectado (máscara de fuego activo) frente a las líneas EMS. Principal: lo que va de EMS a nosotros,
    porque EMS fotointerpreta frentes parciales. pred->ref, ASD y HD95 son solo indicativas.
    Distancias del centro de un píxel al rectángulo del otro, en metros."""
    domain = np.asarray(t["domain"], bool)
    p, ref = np.asarray(pred, bool) & domain, np.asarray(t["front"], bool) & domain
    if not ref.any():
        return dict(n_pred=int(p.sum()), n_ref=0)
    if not p.any():  # EMS dibuja frente y no detectamos nada: fallo completo
        return dict(
            n_pred=0,
            n_ref=int(ref.sum()),
            mean_ref2pred_m=math.inf,
            p95_ref2pred_m=math.inf,
            completeness={tau: 0.0 for tau in taus},
        )
    sizes = np.asarray(t.get("px_size_m", (t["px_m"], t["px_m"])))
    dr = _pixel_distances(ref, p, sizes)  # EMS -> detección (0 si la línea cae en un píxel detectado)
    dp = _pixel_distances(p, ref, sizes)
    return dict(
        n_pred=int(p.sum()),
        n_ref=int(ref.sum()),
        mean_ref2pred_m=float(dr.mean()),
        p95_ref2pred_m=float(np.percentile(dr, 95)),
        completeness={tau: float(np.mean(dr <= tau)) for tau in taus},
        indicative=dict(
            mean_pred2ref_m=float(dp.mean()),
            asd_m=float((dr.sum() + dp.sum()) / (dr.size + dp.size)),
            hd95_m=float(max(np.percentile(dr, 95), np.percentile(dp, 95))),
            correctness={tau: float(np.mean(dp <= tau)) for tau in taus},
        ),
    )


def hotspot_metrics(fire, t, radii=(20, 40, 60, 100)):
    """Puntos 'Active Flames' de EMS frente a la máscara de fuego activo. Principal: recall punto a punto (hay un píxel
    de fuego a <= r del punto; distancia al rectángulo del píxel). La precisión, con emparejamiento 1:1, es indicativa."""
    lab, n = ndi.label(np.asarray(fire, bool) & np.asarray(t["domain"], bool), np.ones((3, 3), bool))
    pts, pix = t["flames_px"], np.argwhere(lab)
    out = dict(n_ref=len(pts), n_pred=n)
    if not len(pts):
        return out
    if not n:  # EMS marca llamas y no detectamos nada: fallo completo
        out.update({r: dict(recall=0.0, precision_1to1=float("nan"), matched_1to1=0) for r in radii})
        return out
    D = np.empty((n, len(pts)))  # (focos, puntos): distancia del punto al píxel más cercano de cada foco
    for j, pt in enumerate(
        pts
    ):  # un punto cada vez: la memoria crece con los píxeles de fuego, no con píxeles x puntos
        gap = np.maximum(np.abs(pix - pt) - 0.5, 0) * t.get("px_size_m", (t["px_m"], t["px_m"]))
        D[:, j] = ndi.minimum(np.hypot(gap[:, 0], gap[:, 1]), lab[lab > 0], range(1, n + 1))
    for r in radii:
        i, j = linear_sum_assignment(np.where(D <= r, D, 1e9))
        tp = int(np.count_nonzero(D[i, j] <= r))
        out[r] = dict(recall=float(np.mean(D.min(axis=0) <= r)), precision_1to1=tp / n, matched_1to1=tp)
    out["dist_m"] = D.min(axis=0).round(1).tolist()
    return out
