"""Paso común de medidas: contornos, áreas con horquilla, perímetros, trozos y unidades."""

from dataclasses import replace
from typing import cast

import numpy as np
import pytest
import shapely
from scipy import ndimage as ndi

from tests.helpers import make_scene
from wildfire.core.detectors import INTENSITY_CODES, LEVEL_CODES, Detection, RelativeIntensity
from wildfire.core.measures import FRAGMENTED_WARNING, measure
from wildfire.core.models import Contours, Level, Reason
from wildfire.core.scene import Georeference

HIGH, NOMINAL = LEVEL_CODES["high"], LEVEL_CODES["nominal"]

# Una zona del visor por carácter: su nivel y sus motivos. "." es lo que no se ha detectado.
ZONES: dict[str, tuple[Level, tuple[Reason, ...]]] = {
    "A": ("high", ()),
    "M": ("nominal", ()),
    "g": ("nominal", ("gap_filled",)),
    "B": ("low", ()),
    "c": ("low", ("clipped",)),
    "j": ("low", ("growth_only", "jpeg")),
}


def detection(level: np.ndarray, reason_masks=None) -> Detection:
    return Detection(
        mask=level > 0, level=level.astype(np.uint8), method="prueba", reason_masks=reason_masks or {}
    )


def scene_for(shape, scale_m=None):
    return make_scene({"B12": np.zeros(shape)}, scale_m=scale_m)


def drawn(*rows: str) -> Detection:
    """La detección que dibujan las filas, con un carácter de `ZONES` por píxel."""
    chars = np.array([list(row) for row in rows])
    level = np.zeros(chars.shape, np.uint8)
    reason_masks: dict[Reason, np.ndarray] = {}
    for char, (name, reasons) in ZONES.items():
        level[chars == char] = LEVEL_CODES[name]
        for reason in reasons:
            reason_masks[reason] = reason_masks.get(reason, np.zeros(chars.shape, bool)) | (chars == char)
    return detection(level, reason_masks)


def painted(contours: Contours, shape: tuple[int, int]) -> list[str]:
    """Lo que pinta la web: cada polígono por separado (su exterior menos sus agujeros), con la regla del
    centro del píxel. Cada píxel lleva el carácter de `ZONES` de la zona que lo pinta, y "!" si son dos."""
    char_of = {zone: char for char, zone in ZONES.items()}
    rows, cols = np.indices(shape)
    chars, times = np.full(shape, "."), np.zeros(shape, int)
    for feature in contours.pixel.features:
        char = char_of[(feature.properties.level, tuple(feature.properties.reasons))]
        for polygon in feature.geometry.coordinates:
            inside = shapely.contains_xy(shapely.Polygon(polygon[0], polygon[1:]), cols + 0.5, rows + 0.5)
            chars[inside] = char
            times += inside
    chars[times > 1] = "!"
    return ["".join(row) for row in chars]


def redrawn(*rows: str) -> list[str]:
    """Las filas tal como las pinta la web a partir de los contornos que salen de medir su detección."""
    shape = (len(rows), len(rows[0]))
    return painted(measure(drawn(*rows), scene_for(shape)).contours, shape)


def square(n: int, size: int, level: int = HIGH) -> np.ndarray:
    a = np.zeros((n, n), np.uint8)
    o = (n - size) // 2
    a[o : o + size, o : o + size] = level
    return a


def test_area_y_perimetro_sin_escala_en_pixeles():
    m = measure(detection(square(20, 10)), scene_for((20, 20))).measures
    assert (m.area.value, m.area.unit) == (100, "px2")
    assert m.perimeter.unit == "px"
    assert 38 <= m.perimeter.value <= 40  # 40 en escalera; las esquinas recortan medio píxel


def test_area_y_perimetro_con_escala_en_hectareas_y_metros():
    m = measure(detection(square(20, 10)), scene_for((20, 20), scale_m=20)).measures
    assert m.area.unit == "ha" and m.area.value == pytest.approx(100 * 400 / 1e4)
    assert m.perimeter.unit == "m" and 38 * 20 <= m.perimeter.value <= 40 * 20


def test_el_perimetro_es_un_minimo_porque_medido_mas_fino_un_borde_natural_sale_mas_largo():
    # El efecto de la costa: a la resolución de la imagen se pierden los entrantes y los huecos de menos de un
    # píxel. Aquí, una mancha medida a 5 m y la misma a 20 m. Con datos reales, la referencia lo confirma: el
    # 24 jul, en el dominio de EMS y con un área parecida, su delineación a 10 m tiene 1125 km de borde y la
    # nuestra a 20 m, 318 km (cómo se midió). Un borde liso sale, en cambio, un 5 %
    # más largo que el real (un disco), pero el de un incendio no lo es.
    rng = np.random.default_rng(0)
    fine = ndi.gaussian_filter(rng.random((240, 240)), 3) > 0.5
    coarse = fine.reshape(60, 4, 60, 4).mean(axis=(1, 3)) > 0.5  # quemado si lo está más de la mitad
    at_5m = measure(detection(fine * HIGH), scene_for(fine.shape, scale_m=5)).measures.perimeter
    at_20m = measure(detection(coarse * HIGH), scene_for(coarse.shape, scale_m=20)).measures.perimeter
    assert (at_20m.bound, at_20m.range) == ("lower", None)
    assert at_20m.value < at_5m.value


def test_la_horquilla_es_la_erosion_y_la_dilatacion_de_1_px():
    m = measure(detection(square(20, 10)), scene_for((20, 20))).measures
    assert m.area.range == (64, 144)


def test_en_el_borde_de_la_imagen_la_horquilla_no_mueve_el_borde():
    # Fuera de la imagen no se sabe qué hay: por ese lado, ni se erosiona ni se dilata.
    level = np.zeros((10, 10), np.uint8)
    level[:4, :4] = HIGH
    assert measure(detection(level), scene_for((10, 10))).measures.area.range == (9, 25)
    level = np.zeros((10, 10), np.uint8)
    level[6:, 7:] = HIGH
    assert measure(detection(level), scene_for((10, 10))).measures.area.range == (6, 20)


def test_una_mancha_fragmentada_avisa():
    level = np.zeros((20, 20), np.uint8)
    level[::3, ::3] = HIGH  # píxeles sueltos: la horquilla pasa de ±30 %
    measured = measure(detection(level), scene_for((20, 20)))
    assert FRAGMENTED_WARNING in measured.warnings
    assert FRAGMENTED_WARNING not in measure(detection(square(40, 30)), scene_for((40, 40))).warnings


def test_por_nivel_el_area_es_la_de_ese_nivel_y_los_mas_seguros_con_su_horquilla():
    # Un 6×6 posible con un 2×2 probable en el centro. Mover 1 px el borde de un nivel suelto lo mezcla con
    # el de al lado; el área acumulada no, y la del nivel más bajo es la de la capa.
    level = np.zeros((10, 10), np.uint8)
    level[2:8, 2:8] = NOMINAL
    level[4:6, 4:6] = HIGH
    m = measure(detection(level), scene_for((10, 10))).measures
    assert [(x.level, x.area.value, x.area.range) for x in m.by_level] == [
        ("high", 4, (0, 16)),  # 2×2: de nada a 4×4
        ("nominal", 36, (16, 64)),  # 6×6: de 4×4 a 8×8
    ]
    assert m.by_level[-1].area == m.area


def test_el_area_por_nivel_va_en_hectareas_con_la_escala():
    level = square(20, 10)
    level[5:10, 5:15] = NOMINAL
    m = measure(detection(level), scene_for((20, 20), scale_m=10)).measures
    by_level = {x.level: x.area for x in m.by_level}
    assert by_level["high"].value == pytest.approx(50 * 100 / 1e4)
    assert by_level["nominal"].value == pytest.approx(100 * 100 / 1e4)
    assert by_level["high"].unit == "ha"


def test_los_trozos_se_cuentan_con_su_area_y_su_posicion():
    level = np.zeros((10, 10), np.uint8)
    level[1:3, 1:3] = HIGH  # 4 px
    level[6:9, 6:9] = HIGH  # 9 px
    level[3, 3] = HIGH  # diagonal: se une al primero (8-vecindad)
    m = measure(detection(level), scene_for((10, 10))).measures
    assert m.component_count == 2
    big, small = m.components
    assert (big.area.value, small.area.value) == (9, 5)
    assert big.centroid_px == pytest.approx((7.5, 7.5))  # centro de los píxeles 6..8
    assert big.bbox_px == (6, 6, 9, 9)


def test_cada_trozo_lleva_la_horquilla_de_mover_su_borde_1_px():
    level = np.zeros((12, 12), np.uint8)
    level[2:6, 2:6] = HIGH  # 4×4: de 2×2 a 6×6
    level[8:10, 8:10] = NOMINAL  # 2×2: de nada a 4×4
    m = measure(detection(level), scene_for((12, 12))).measures
    big, small = m.components
    assert (big.area.value, big.area.range) == (16, (4, 36))
    assert (small.area.value, small.area.range) == (4, (0, 16))
    assert m.area.range == (4, 52)


def test_un_trozo_dentro_de_la_caja_de_otro_no_cuenta_en_su_horquilla():
    # El punto del centro es otro trozo: dilatar el marco no llega a él (está a 2 px), y el marco no cuenta
    # en la horquilla del punto.
    rows = (
        ".......",
        ".AAAAA.",
        ".A...A.",
        ".A.A.A.",
        ".A...A.",
        ".AAAAA.",
        ".......",
    )
    frame, dot = measure(drawn(*rows), scene_for((7, 7))).measures.components
    assert (frame.area.value, frame.area.range) == (16, (0, 48))
    assert (dot.area.value, dot.area.range) == (1, (0, 9))


def test_un_poligono_por_nivel_en_coordenadas_de_la_imagen():
    level = square(20, 10)
    level[5:10, 5:15] = NOMINAL
    contours = measure(detection(level, {"edge": level == NOMINAL}), scene_for((20, 20))).contours
    assert contours.lonlat is None
    features = {f.properties.level: f for f in contours.pixel.features}
    assert set(features) == {"high", "nominal"}
    assert features["nominal"].properties.reasons == ["edge"]
    poly = shapely.geometry.shape(features["high"].geometry.model_dump())
    assert poly.bounds == pytest.approx((5, 10, 15, 15), abs=0.5)  # filas 10..14, columnas 5..14
    assert poly.area == pytest.approx(50, abs=1)


def test_cada_nivel_se_parte_en_un_poligono_por_conjunto_de_motivos():
    # Al tocar una zona, el visor da el porqué de esos píxeles y no el de todo su nivel.
    rows = (
        "...........",
        ".AAMMMgg...",
        ".AAMgMgg.c.",
        "...jjcc..c.",
        "...........",
    )
    contours = measure(drawn(*rows), scene_for((5, 11))).contours
    zones = sorted((f.properties.level, f.properties.reasons) for f in contours.pixel.features)
    assert zones == [
        ("high", []),
        ("low", ["clipped"]),
        ("low", ["growth_only", "jpeg"]),
        ("nominal", []),
        ("nominal", ["gap_filled"]),
    ]
    # Juntos, los polígonos de cada nivel son su máscara, y cada píxel lleva sus motivos.
    assert redrawn(*rows) == list(rows)


def test_lejos_de_la_esquina_los_contornos_y_los_trozos_vuelven_a_la_imagen_entera():
    # Las medidas trabajan en la caja de la detección, que aquí empieza en la columna 17 y la fila 4: los
    # polígonos, el centro y la caja de cada trozo tienen que salir en x = columna e y = fila de la imagen.
    rows = (
        "..............................",
        "..............................",
        "..............................",
        "..............................",
        "..............................",
        "..................AAAMg.......",
        "..................AAAMgg......",
        "..................cc..gg......",
        "..............................",
        "..............................",
    )
    assert redrawn(*rows) == list(rows)
    (piece,) = measure(drawn(*rows), scene_for((10, 30))).measures.components
    assert piece.area.value == 15
    assert piece.bbox_px == (18, 5, 24, 8)
    assert piece.centroid_px == pytest.approx((305 / 15 + 0.5, 89 / 15 + 0.5))


def test_con_georreferencia_cada_zona_lleva_su_copia_en_lon_lat_con_sus_motivos():
    rows = (".AAMgg..", ".AAMgMc.", "...jjcc.")
    utm_20m = Georeference("EPSG:32630", (20.0, 0.0, 333900.0, 0.0, -20.0, 4496200.0), "file")
    scene = replace(scene_for((3, 8)), georeference=utm_20m)
    contours = measure(drawn(*rows), scene).contours
    assert contours.lonlat is not None
    pixel, lonlat = contours.pixel.features, contours.lonlat.features
    assert [f.properties for f in lonlat] == [f.properties for f in pixel]
    # Vértice a vértice: el mapa de la web pasa el perímetro, que calcula en píxeles, a lon/lat con esta
    # correspondencia (border.projectOutline).
    rings = [[[len(ring) for ring in polygon] for polygon in f.geometry.coordinates] for f in pixel]
    assert [[[len(ring) for ring in polygon] for polygon in f.geometry.coordinates] for f in lonlat] == rings


def test_con_zonas_al_azar_los_poligonos_reproducen_el_nivel_y_los_motivos_de_cada_pixel():
    # Zonas de formas cualesquiera, con agujeros e islas: las curvas de nivel de un ruido suavizado.
    rng = np.random.default_rng(17)
    chars = np.array([".", *ZONES])
    for _ in range(25):
        field = ndi.gaussian_filter(rng.random((40, 60)), 1.5)
        steps = np.quantile(field, np.linspace(0, 1, len(chars) + 1)[1:-1])
        rows = ["".join(row) for row in chars[np.digitize(field, steps)]]
        assert redrawn(*rows) == rows


def test_un_motivo_solo_marca_pixeles_detectados_que_no_son_de_nivel_alto():
    level = np.array([[HIGH, NOMINAL, 0]], np.uint8)
    detection(level, {"edge": np.array([[False, True, False]])})  # el nivel medio sí lleva motivos
    for where in ([[True, False, False]], [[False, False, True]]):  # el nivel alto y lo no detectado, no
        with pytest.raises(ValueError, match="motivo"):
            detection(level, {"edge": np.array(where)})


def test_la_mascara_de_un_motivo_es_booleana_y_de_la_forma_de_la_deteccion():
    # Una de enteros marcaría filas enteras al partir las zonas; una de otra forma se estiraría sin avisar.
    level = np.array([[NOMINAL, NOMINAL]], np.uint8)
    for where in (np.array([[0, 1]], np.uint8), np.array([[True]]), np.array([True, True])):
        with pytest.raises(ValueError, match="booleana"):
            detection(level, {"edge": where})


def test_los_agujeros_se_conservan():
    level = square(20, 12)
    level[8:12, 8:12] = 0
    contours = measure(detection(level), scene_for((20, 20))).contours
    (feature,) = contours.pixel.features
    poly = shapely.geometry.shape(feature.geometry.model_dump())
    assert poly.area == pytest.approx(144 - 16, abs=2)


def test_una_deteccion_vacia_da_cero_sin_contornos():
    m = measure(detection(np.zeros((5, 5), np.uint8)), scene_for((5, 5)))
    assert m.contours.pixel.features == []
    assert m.measures.area.value == 0 and m.measures.area.range == (0, 0)
    assert m.measures.component_count == 0


def test_el_perimetro_por_celdas_coincide_con_el_de_los_contornos():
    from wildfire.core.measures.vectorize import find_rings, perimeter

    rng = np.random.default_rng(3)
    mask = ndi_blobs(rng)
    rings = find_rings(mask)
    length = sum(float(np.hypot(*np.diff(r, axis=0).T).sum()) for r in rings)
    assert perimeter(mask) == pytest.approx(length, rel=1e-9)


def test_un_agujero_es_de_su_exterior_aunque_tenga_dentro_una_isla_donde_cae_su_centro():
    # Si el agujero fuera de la isla, la web pintaría el exterior entero, también el hueco.
    rows = (
        ".........",
        ".AAAAAAA.",
        ".A.....A.",
        ".A..A..A.",
        ".A.....A.",
        ".AAAAAAA.",
        ".........",
    )
    assert redrawn(*rows) == list(rows)


def ndi_blobs(rng) -> np.ndarray:
    return ndi.gaussian_filter(rng.random((60, 80)), 2) > 0.5


# --- Por franjas de filas: sale lo mismo que de una vez ----------------------------------------------
# Las medidas van por tramos de filas separados por filas vacías. Lo de una vez sale aquí de scipy, sobre la
# imagen entera.

EIGHT = np.ones((3, 3), bool)


def test_dos_manchas_separadas_por_una_sola_fila_vacia_comparten_la_dilatacion_de_esa_fila():
    # Dos 3×3: cada una se erosiona a su centro y se dilata a un 5×5 (25 px). Con una fila vacía en medio,
    # las dos dilataciones la cubren y cuenta una vez; con dos, cada una tiene la suya.
    for gap, dilated in ((1, 45), (2, 50)):
        level = np.zeros((12, 7), np.uint8)
        level[1:4, 2:5] = HIGH
        level[4 + gap : 7 + gap, 2:5] = HIGH
        assert measure(detection(level), scene_for(level.shape)).measures.area.range == (2, dilated)


def test_a_igualdad_de_tamano_los_trozos_salen_en_el_orden_de_lectura_aunque_esten_en_filas_lejanas():
    # 60 píxeles sueltos con dos filas vacías entre fila y fila (dos en la primera), y uno de 2 px abajo
    # del todo: sale el primero, y después los 49 primeros sueltos en el orden de lectura.
    level = np.zeros((185, 40), np.uint8)
    dots = [(0, 30), (0, 5), *((3 * i, (7 * i) % 37 + 1) for i in range(1, 59))]
    for row, col in dots:
        level[row, col] = HIGH
    level[182, 3:5] = HIGH
    m = measure(detection(level), scene_for(level.shape)).measures
    assert m.component_count == 61
    reading = sorted(dots)[:49]
    assert [c.centroid_px for c in m.components] == [(4.0, 182.5)] + [(c + 0.5, r + 0.5) for r, c in reading]


def striped(rng: np.random.Generator) -> tuple[list[str], np.ndarray, np.ndarray]:
    """Unas zonas al azar (filas de `ZONES`) con tramos de 1 a 3 filas vacías que las cortan, a veces
    ninguno; sus clases de intensidad al azar y los píxeles con imagen, casi todos."""
    shape = (int(rng.integers(20, 60)), int(rng.integers(5, 50)))
    chars = np.array([".", *ZONES])
    field = ndi.gaussian_filter(rng.random(shape), rng.uniform(0.6, 2))
    codes = np.digitize(field, np.quantile(field, np.linspace(0, 1, len(chars) + 1)[1:-1]))
    codes[rng.random(shape) < 0.4] = 0  # más vacío: los trozos quedan sueltos
    for _ in range(int(rng.integers(0, 5))):
        start = int(rng.integers(0, shape[0]))
        codes[start : start + int(rng.integers(1, 4))] = 0
    classes = np.where(codes > 0, rng.integers(1, 4, shape), 0).astype(np.uint8)
    return ["".join(row) for row in chars[codes]], classes, rng.random(shape) > 0.05


def at_once(mask: np.ndarray, has_image: np.ndarray) -> tuple[int, tuple[int, int]]:
    """El área y la horquilla de una máscara, con scipy: fuera de la imagen no se erosiona, y solo se
    dilata sobre los píxeles con imagen."""
    eroded = ndi.binary_erosion(mask, EIGHT, border_value=1)
    dilated = ndi.binary_dilation(mask, EIGHT) & has_image
    return int(mask.sum()), (int(eroded.sum()), int(dilated.sum()))


def components_at_once(mask: np.ndarray, has_image: np.ndarray, rank_by: np.ndarray | None = None):
    """Los trozos de una vez, de mayor a menor (o por sus píxeles de `rank_by` y por tamaño) y, a igualdad,
    en el orden de lectura: el de las etiquetas de scipy."""
    labels, count = cast(tuple[np.ndarray, int], ndi.label(mask, EIGHT))  # pyright: ignore[reportUnknownMemberType]
    sizes = np.bincount(labels.ravel(), minlength=count + 1)[1:]
    if rank_by is None:
        order = np.argsort(-sizes, kind="stable")
    else:
        ranked = np.bincount(labels[rank_by], minlength=count + 1)[1:]
        order = np.lexsort((-sizes, -ranked))
    pieces, centroids = [], []
    for i in order + 1:
        piece = labels == i
        rows, cols = np.nonzero(piece)
        pieces.append((at_once(piece, has_image), (cols.min(), rows.min(), cols.max() + 1, rows.max() + 1)))
        centroids.append((cols.mean() + 0.5, rows.mean() + 0.5))
    return count, pieces, np.array(centroids).reshape(-1, 2)


def pieces_of(components) -> tuple[list, np.ndarray]:
    """Lo mismo de los trozos medidos: su área con horquilla y su caja, y aparte sus centros."""
    pieces = [((c.area.value, c.area.range), c.bbox_px) for c in components]
    return pieces, np.array([c.centroid_px for c in components]).reshape(-1, 2)


def test_por_franjas_las_cifras_salen_como_de_una_vez():
    from wildfire.core.measures.vectorize import perimeter

    rng = np.random.default_rng(36)
    for _ in range(40):
        rows, _, has_image = striped(rng)
        found = drawn(*rows)
        m = measure(found, replace(scene_for(has_image.shape), valid=has_image)).measures
        assert (m.area.value, m.area.range) == at_once(found.mask, has_image)
        assert m.perimeter.value == perimeter(found.mask)
        expected = [
            (level, at_once(found.level >= LEVEL_CODES[level], has_image))
            for level in ("high", "nominal", "low")
            if (found.level == LEVEL_CODES[level]).any()
        ]
        assert [(x.level, (x.area.value, x.area.range)) for x in m.by_level] == expected


def test_por_franjas_los_trozos_y_los_mas_intensos_salen_como_de_una_vez():
    rng = np.random.default_rng(37)
    for _ in range(40):
        rows, classes, has_image = striped(rng)
        found = replace(drawn(*rows), intensity=RelativeIntensity("prueba", classes))
        measured = measure(found, replace(scene_for(has_image.shape), valid=has_image))
        count, pieces, centroids = components_at_once(found.mask, has_image)
        assert measured.measures.component_count == count
        got, got_centroids = pieces_of(measured.measures.components)
        assert got == pieces[:50]
        np.testing.assert_allclose(got_centroids, centroids[:50], rtol=1e-12)
        assert measured.intensity is not None
        expected = [
            (name, at_once(classes >= INTENSITY_CODES[name], has_image))
            for name in ("high", "medium", "low")
            if (classes == INTENSITY_CODES[name]).any()
        ]
        assert [(x.intensity, (x.area.value, x.area.range)) for x in measured.intensity.by_class] == expected
        _, intense, centroids = components_at_once(found.mask, has_image, classes == INTENSITY_CODES["high"])
        got, got_centroids = pieces_of(measured.intensity.most_intense)
        assert got == intense[:5]
        np.testing.assert_allclose(got_centroids, centroids[:5], rtol=1e-12)


def test_por_franjas_los_poligonos_reproducen_cada_zona():
    rng = np.random.default_rng(38)
    for _ in range(40):
        rows, _, _ = striped(rng)
        assert redrawn(*rows) == rows


def test_por_franjas_cada_zona_lleva_su_copia_en_lon_lat():
    rows = (".AAMgg..", "........", "........", ".AAMgMc.", "...jjcc.", "........", "........", "..g.jj..")
    utm_20m = Georeference("EPSG:32630", (20.0, 0.0, 333900.0, 0.0, -20.0, 4496200.0), "file")
    contours = measure(drawn(*rows), replace(scene_for((8, 8)), georeference=utm_20m)).contours
    assert redrawn(*rows) == list(rows)
    assert contours.lonlat is not None
    pixel, lonlat = contours.pixel.features, contours.lonlat.features
    assert [f.properties for f in lonlat] == [f.properties for f in pixel]
    rings = [[[len(ring) for ring in polygon] for polygon in f.geometry.coordinates] for f in pixel]
    assert [[[len(ring) for ring in polygon] for polygon in f.geometry.coordinates] for f in lonlat] == rings
