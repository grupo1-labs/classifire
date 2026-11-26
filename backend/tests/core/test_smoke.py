"""Humo, zona potencialmente oculta y dirección del humo (R06), con escenas sintéticas diminutas."""

from dataclasses import replace

import numpy as np
import pytest

from tests.helpers import make_scene
from wildfire.core.analysis import analyze
from wildfire.core.detectors import ActiveFire, Detection, DetectionContext, Smoke
from wildfire.core.models import Analysis, ImageRef, Images, Layer
from wildfire.core.scene import Georeference, Render, Scene
from wildfire.core.timing import Stopwatch

SIZE = 301  # el lienzo de la pluma sintética de R06


def plume_axes(toward_deg: float) -> tuple[np.ndarray, np.ndarray]:
    """Distancia a lo largo y a lo ancho de la pluma, desde el centro (150, 150) del lienzo."""
    rows, cols = np.indices((SIZE, SIZE))
    a = np.deg2rad(toward_deg)
    along = (cols - 150) * np.sin(a) - (rows - 150) * np.cos(a)
    across = (cols - 150) * np.cos(a) + (rows - 150) * np.sin(a)
    return along, across


def plume(toward_deg: float, front_length: float = 0) -> tuple[np.ndarray, np.ndarray]:
    """La pluma sintética de R06 (`sinteticas.sintetica`): densidad del humo y frente activo.

    El frente está en el centro (150, 150) y el humo sale hacia `toward_deg` (0 = arriba, sentido horario).
    """
    along, across = plume_axes(toward_deg)
    width = 6 + front_length / 2
    density = np.exp(-0.5 * ((along - 48) / 23) ** 2 - 0.5 * (across / width) ** 2)
    density *= (along > 3) & (along < 110) & (abs(across) < max(25, front_length / 2 + 6))
    front = (abs(along) < 1.2) & (abs(across) < max(2, front_length / 2))
    return density, front


def smoke_scene(
    density: np.ndarray, front: np.ndarray, front_b12: float = 0.6, front_b8a: float = 0.1
) -> Scene:
    """El humo como exceso de azul sobre un suelo uniforme, y el frente activo con su firma SWIR.

    B02 = 0,05 + 1,25 × densidad: el residuo azul pasa de 0,05 donde la densidad pasa de 0,04, el umbral
    de las pruebas de R06. Fuera del frente, B12 = 0,15 y B8A = 0,25.
    """
    flat = np.full(density.shape, 0.05)
    return make_scene(
        {
            "B02": 0.05 + 1.25 * density,
            "B03": flat,
            "B04": flat,
            "B8A": np.where(front, front_b8a, 0.25),
            "B12": np.where(front, front_b12, 0.15),
        }
    )


def analyze_smoke(scene: Scene) -> Analysis:
    """El análisis con el fuego activo delante del humo, como en el registro: el humo lo lee del contexto."""
    image = ImageRef(path="x.png", width=scene.width, height=scene.height)
    return analyze(
        scene,
        analysis_id="0" * 16,
        images=Images(true_color=image, swir=image),
        stopwatch=Stopwatch(),
        detectors=(ActiveFire(), Smoke()),
    )


def smoke_layer(analysis: Analysis) -> Layer:
    (layer,) = [x for x in analysis.layers if x.kind == "smoke"]
    return layer


def detect_smoke(scene: Scene) -> Detection:
    """La detección del humo con el fuego activo de la escena en su contexto, como en el registro."""
    fire = ActiveFire().detect(scene, DetectionContext())
    assert isinstance(fire, Detection)
    smoke = Smoke().detect(scene, DetectionContext(detections={"active_fire": fire}))
    assert isinstance(smoke, Detection)
    return smoke


def gap(a: float, b: float) -> float:
    """Diferencia entre dos ángulos, en grados (0–180)."""
    return abs((a - b + 180) % 360 - 180)


def test_el_frente_largo_de_r06_da_la_direccion_verdadera_de_32_grados():
    analysis = analyze_smoke(smoke_scene(*plume(32, front_length=180)))
    direction = analysis.smoke_direction
    assert direction is not None
    assert direction.reference == "image"  # en el escenario 1 no hay norte
    assert gap(direction.toward_deg, 32) < 1
    (one,) = direction.plumes
    assert gap(one.toward_deg, 32) < 1
    assert one.source_px == (150.5, 150.5)  # el centro del frente (el píxel 150 va de 150 a 151)
    # La PCA cae en la trampa del frente largo (R06: 122°): el desacuerdo llega al techo de 90°.
    assert 89 < direction.uncertainty_deg <= 90
    # Una capa de nivel medio: la web la raya en gris sin tapar las detecciones de debajo.
    layer = smoke_layer(analysis)
    assert layer.kind == "smoke" and layer.measures is not None
    assert [a.level for a in layer.measures.by_level] == ["nominal"]


def grid_step(mask: np.ndarray) -> int:
    """El paso de la malla de trabajo, visto en la máscara: cada píxel de trabajo cubre su bloque de
    paso × paso píxeles de la escena, desde la esquina. Es el lado mayor, hasta 6, con el que cada bloque
    tiene un solo valor.
    """

    def uniform(side: int) -> bool:
        rows, cols = (n - n % side for n in mask.shape)
        blocks = mask[:rows, :cols].reshape(rows // side, side, cols // side, side)
        return bool((blocks == blocks[:, :1, :, :1]).all())

    return max(side for side in range(1, 7) if uniform(side))


@pytest.mark.parametrize(
    ("width", "scale_m", "step"),
    [
        (SIZE, 20, 3),  # Sentinel-2 a 20 m
        (SIZE, 30, 2),
        (SIZE, 35, 2),  # 60 / 35 = 1,7: se redondea, no se trunca
        (1501, 58.2, 1),  # la escala de la descarga básica: manda la escala, no el tamaño
        (SIZE, 250, 1),  # una escala más gruesa que la malla: la imagen tal cual
        (1470, None, 1),  # sin escala, la descarga básica entera
        (1501, None, 2),
        (3864, None, 3),  # el 24 jul a 20 m, sin escala
    ],
)
def test_la_malla_es_de_unos_60_m_y_sin_escala_su_lado_largo_no_pasa_de_1500_px(width, scale_m, step):
    density, front = (np.pad(a, ((0, 0), (0, width - SIZE))) for a in plume(32, front_length=180))
    scene = replace(smoke_scene(density, front), scale_m=scale_m)
    detection = detect_smoke(scene)
    assert detection.mask.any()
    assert grid_step(detection.mask) == step


SMALL = np.s_[120:165, 330:375]  # un trozo de 45 × 45 px: 2025 píxeles de la escena


def plume_and_small() -> tuple[np.ndarray, np.ndarray]:
    """La pluma ancha de 32° en un lienzo de 400 px de ancho y, a su derecha, `SMALL` con su frente."""
    density, front = (np.pad(a, ((0, 0), (0, 400 - SIZE))) for a in plume(32, front_length=180))
    density[SMALL] = 0.5
    front[130:160, 377:379] = True
    return density, front


def test_con_escala_se_trabaja_en_una_malla_de_unos_60_m_y_se_vuelve_a_la_escena():
    # A 30 m/px, la malla toma 1 de cada 2 píxeles: el trozo pequeño (1,8 km²) se queda en unos 500 píxeles de
    # trabajo, menos de los 1000 del mínimo.
    density, front = plume_and_small()
    detection = detect_smoke(replace(smoke_scene(density, front), scale_m=30))
    assert detection.mask.shape == (SIZE, 400) and grid_step(detection.mask) == 2
    assert not detection.mask[SMALL].any()
    smoke = density > 0.04
    smoke[SMALL] = False
    assert np.count_nonzero(detection.mask & smoke) / np.count_nonzero(detection.mask | smoke) > 0.95
    assert detection.smoke_direction is not None
    (one,) = detection.smoke_direction.plumes
    assert gap(one.toward_deg, 32) < 1
    assert one.source_px == pytest.approx((150.5, 150.5), abs=0.5)
    # R06 da el centro del humo en (175,95, 108,48), con el centro del píxel en 0: aquí, en 0,5.
    assert one.smoke_px == pytest.approx((176.45, 108.98), abs=0.5)


@pytest.mark.parametrize(
    ("georeference", "components"),
    [(None, 2), (Georeference("EPSG:32630", (30.0, 0.0, 333900.0, 0.0, -30.0, 4496200.0), "file"), 1)],
    ids=["sin-escala", "georreferencia-de-30-m"],
)
def test_la_escala_de_la_georreferencia_tambien_fija_la_malla(georeference, components):
    # Sin escala, a 400 px de lado, la malla es la imagen y el trozo pequeño pasa de los 1000 píxeles. Con la
    # georreferencia de 30 m, la malla toma 1 de cada 2 y el trozo se queda en unos 500.
    scene = replace(smoke_scene(*plume_and_small()), georeference=georeference)
    layer = smoke_layer(analyze_smoke(scene))
    assert layer.measures is not None and layer.measures.component_count == components


def test_lo_que_no_es_imagen_no_se_pinta_aunque_la_malla_no_lo_muestree():
    # A 30 m/px, la malla muestrea las columnas impares, y una par sin imagen cruza la pluma.
    density, front = plume(32, front_length=180)
    valid = np.ones(density.shape, bool)
    valid[:, 170] = False
    scene = replace(smoke_scene(density, front), valid=valid, scale_m=30)
    detection = detect_smoke(scene)
    assert detection.mask[:, 171].any() and not detection.mask[:, 170].any()


def test_en_el_ultimo_bloque_parcial_de_la_malla_la_pluma_sigue_dentro_de_la_imagen():
    # 301 px de ancho a 30 m/px: paso 2, y la última columna (la 300) es un bloque de 1 px. El frente está en
    # ella y el humo va hacia la izquierda.
    density, front = (np.pad(a[:, :150], ((0, 0), (151, 0))) for a in plume(270, front_length=20))
    detection = detect_smoke(replace(smoke_scene(density, front), scale_m=30))
    assert detection.smoke_direction is not None
    (one,) = detection.smoke_direction.plumes
    assert one.source_px[0] == pytest.approx(300.5)  # el centro de la columna 300, no más allá del borde


@pytest.mark.parametrize("toward", [0, 91, 180, 247])
def test_la_direccion_es_hacia_donde_va_el_humo_desde_arriba_en_sentido_horario(toward):
    direction = analyze_smoke(smoke_scene(*plume(toward))).smoke_direction
    assert direction is not None
    assert gap(direction.toward_deg, toward) < 1
    # En una pluma estrecha, la PCA y el tensor coinciden con el vector: queda el suelo de 30°.
    assert direction.uncertainty_deg == 30


@pytest.mark.parametrize(
    ("front_length", "across_the_axis"),
    [(0, True), (180, False)],
    ids=["el-tensor-discrepa", "la-pca-discrepa"],
)
def test_la_incertidumbre_es_el_mayor_desacuerdo_de_la_pca_y_el_tensor(front_length, across_the_axis):
    # Estrías de 8 px. Si cruzan el eje de la pluma estrecha, solo engañan al tensor: la PCA sigue el eje.
    # Si siguen el eje de la ancha, el tensor acierta y la PCA cae en la trampa del frente largo.
    density, front = plume(32, front_length)
    along, across = plume_axes(32)
    density = density * (1 + 0.5 * np.cos(2 * np.pi * (along if across_the_axis else across) / 8))
    direction = analyze_smoke(smoke_scene(density, front)).smoke_direction
    assert direction is not None and gap(direction.toward_deg, 32) < 1
    assert direction.uncertainty_deg > 85  # con el menor de los dos, o con uno solo, sería el suelo de 30°


def two_plumes(toward_deg: float, other_deg: float, front_length: float = 0) -> Scene:
    """Dos plumas, una encima de la otra: la primera con el frente que se diga y la segunda estrecha."""
    (top, top_front), (bottom, bottom_front) = plume(toward_deg, front_length), plume(other_deg)
    return smoke_scene(np.vstack([top, bottom]), np.vstack([top_front, bottom_front]))


def test_el_consenso_pesa_cada_pluma_y_las_da_de_mas_a_menos_peso():
    # Arriba, una pluma hacia 0° con un frente de 10 px; abajo, otra más ligera hacia 90°.
    direction = analyze_smoke(two_plumes(0, 90, front_length=10)).smoke_direction
    assert direction is not None
    first, second = direction.plumes
    assert gap(first.toward_deg, 0) < 1 and gap(second.toward_deg, 90) < 1
    # Media circular ponderada: unos 29°, más cerca de la que pesa más. Sin pesos saldría la bisectriz, 45°.
    assert gap(direction.toward_deg, 0) < 40


@pytest.mark.parametrize(("other", "dispersion"), [(120, 67.5), (140, 83.9)])
def test_la_incertidumbre_del_consenso_no_baja_de_la_dispersion_entre_plumas(other, dispersion):
    # Dos plumas iguales separadas θ: resultante R = cos(θ/2) y dispersión circular √(−2 ln R). Cada una
    # tiene solo el suelo de 30°, pero el consenso queda entre las dos.
    direction = analyze_smoke(two_plumes(0, other)).smoke_direction
    assert direction is not None
    assert gap(direction.toward_deg, other / 2) < 1
    assert direction.uncertainty_deg == pytest.approx(dispersion, abs=0.5)


def test_sin_frente_no_hay_pluma_ni_direccion():
    density, front = plume(32, front_length=180)
    analysis = analyze_smoke(smoke_scene(density, np.zeros_like(front)))
    assert analysis.smoke_direction is None
    layer = smoke_layer(analysis)
    assert layer.status == "ok" and "Sin pluma clara" in layer.warnings
    # Solo cuenta el humo que sale de un fuego visible: sin frente, no se pinta nada.
    assert layer.measures is not None and layer.measures.area.value == 0


@pytest.mark.parametrize("other", [212, 182], ids=["opuestas", "a-150-grados"])
def test_plumas_en_direcciones_distintas_no_dan_direccion_pero_el_humo_se_ve(other):
    # Dos plumas iguales a 180° se anulan (R06). A 150°, la resultante es cos 75° = 0,26 y la dispersión pasa
    # del techo de 90° (resultante < 0,29). En los dos casos no hay dirección común: va nula, con su aviso.
    analysis = analyze_smoke(two_plumes(32, other))
    assert analysis.smoke_direction is None
    layer = smoke_layer(analysis)
    assert "Plumas en direcciones distintas: sin dirección común" in layer.warnings
    assert "Sin pluma clara" not in layer.warnings
    assert layer.measures is not None and layer.measures.component_count == 2


COAST = np.s_[:, 360:]  # la costa, a la derecha de la pluma de 32°: tierra junto al mar y el mar
BEACH = np.s_[:, 372:380]  # la playa y el paseo marítimo: tierra más azul que el suelo, 2408 px
SEA = np.s_[:, 380:]
TURBID = np.s_[:, 380:420]  # el agua turbia de la orilla: más azul que el suelo
ROOFS = np.s_[140:161, 365:370]  # tejados del puerto, brillantes en la SWIR, detrás de la playa


def with_water(scene: Scene, where: slice | tuple[slice, ...], blue: float = 0.0) -> Scene:
    """Agua (B8A + B12 < 0,1) donde se diga, con `blue` de azul por encima del suelo: el agua turbia."""
    bands = {name: band.copy() for name, band in scene.bands.items()}
    bands["B8A"][where], bands["B12"][where] = 0.02, 0.01
    bands["B02"][where] += blue
    return replace(scene, bands=bands)


def coast_scene() -> Scene:
    """Nules sin escala (f1/42), dibujado: la pluma de 32° con su frente y, a la derecha, la costa. La playa y
    el agua turbia pasan el residuo azul, y unos tejados, el frente de R06 (B12 > 2 × B8A), sin ser fuego
    activo. La playa basta para el tamaño del trozo: el agua no cuenta, pero no salva la costa."""
    density, front = (np.pad(a, ((0, 0), (0, 500 - SIZE))) for a in plume(32))
    scene = with_water(with_water(smoke_scene(density, front), SEA), TURBID, blue=0.1)
    bands = {name: band.copy() for name, band in scene.bands.items()}
    bands["B02"][BEACH] += 0.1
    bands["B8A"][ROOFS], bands["B12"][ROOFS] = 0.33, 0.7  # ni semilla física (B12/B8A ≥ 4) ni recorte
    return replace(scene, bands=bands)


def test_una_orilla_de_mar_sin_incendio_no_sale_como_humo_ni_da_otra_pluma():
    # La costa pasa el residuo azul y tiene el frente de R06 a su lado. Sin fuego activo junto a ella, no es
    # humo, y la dirección es solo la de la pluma.
    detection = detect_smoke(coast_scene())
    assert detection.mask.any() and not detection.mask[COAST].any()
    assert detection.smoke_direction is not None
    (one,) = detection.smoke_direction.plumes
    assert gap(one.toward_deg, 32) < 1


def test_el_agua_azul_junto_al_fuego_no_es_humo():
    # Un embalse turbio junto a su fuego (effis-616227 de la batería de R35, sin escala): pasa el residuo
    # azul, y su frente sí es fuego. El agua no siembra humo: se pinta la pluma, que va hacia arriba, y el
    # agua de debajo no, ni da otra pluma.
    detection = detect_smoke(with_water(smoke_scene(*plume(0)), np.s_[165:], blue=0.1))
    assert detection.mask.any() and not detection.mask[165:].any()
    assert detection.smoke_direction is not None
    (one,) = detection.smoke_direction.plumes
    assert gap(one.toward_deg, 0) < 1


def test_una_pluma_que_cruza_el_agua_sigue_siendo_humo_sobre_ella():
    # Un río claro cruza la pluma: sobre el agua, el humo sigue al que viene de tierra.
    detection = detect_smoke(with_water(smoke_scene(*plume(0)), np.s_[85:100]))
    assert detection.mask[92, 150] and detection.mask[60, 150]  # sobre el río y al otro lado
    assert not detection.mask[85:100, :120].any()  # el río sin humo, no
    assert detection.smoke_direction is not None and gap(detection.smoke_direction.toward_deg, 0) < 1


def false_front_scene(b8a: float, b12: float, clipped: bool) -> Scene:
    """Arriba, la pluma de 32° con su fuego; abajo, otra hacia 212° que sale de un frente de R06 con el B8A y
    el B12 que se den, recortado o no. La SWIR va en hcv, el render por defecto."""
    (top, top_front), (bottom, bottom_front) = plume(32), plume(212)
    no_front = np.zeros_like(top_front)
    scene = smoke_scene(np.vstack([top, bottom]), np.vstack([top_front, no_front]))
    false_front = np.vstack([no_front, bottom_front])
    bands = {
        **scene.bands,
        "B8A": np.where(false_front, b8a, scene.bands["B8A"]).astype(np.float32),
        "B12": np.where(false_front, b12, scene.bands["B12"]).astype(np.float32),
    }
    return replace(
        scene,
        bands=bands,
        clipped={**scene.clipped, "B12": false_front & clipped},
        swir=replace(scene.swir, render=Render("hcv", "detected")),
    )


@pytest.mark.parametrize(
    ("b8a", "b12", "clipped"),
    [(0.33, 0.7, False), (0.25, 0.79, True)],
    ids=["tejados-brillantes", "fuego-solo-recortado"],
)
def test_la_direccion_solo_mira_plumas_junto_a_fuego_activo_de_nivel_alto(b8a, b12, clipped):
    # Los dos frentes de abajo pasan por el de R06 (B12 > 2 × B8A), pero no son fuego seguro: unos tejados
    # brillantes en la SWIR no son fuego activo, y un B12 en 255 sin firma física solo es fuego de nivel bajo
    # (una nube sobre el mar en la batería de R35). Contarían otra pluma, a 180° de la de verdad.
    analysis = analyze_smoke(false_front_scene(b8a, b12, clipped))
    (fire,) = [x for x in analysis.layers if x.kind == "active_fire"]
    assert fire.measures is not None
    assert ("low" in [a.level for a in fire.measures.by_level]) is clipped  # la premisa
    direction = analysis.smoke_direction
    assert direction is not None and gap(direction.toward_deg, 32) < 1
    assert len(direction.plumes) == 1
    layer = smoke_layer(analysis)
    assert layer.measures is not None and layer.measures.component_count == 1


SEED = np.s_[150, 150:152]  # dos píxeles del frente de la pluma de 32°


@pytest.mark.parametrize(("swir_render", "found"), [("linear", True), ("hcv", False)])
def test_un_b12_recortado_por_el_lineal_ancla_la_pluma_aunque_no_llegue_al_cociente(swir_render, found):
    # B12 = 0,4 es el 255 del lineal ×2,5: el cociente con el B8A (0,4 / 0,22 = 1,8) no llega a 2 porque el
    # render lo recortó (R06 lo admite desde 1,7). Con hcv, 0,4 no está recortado y el cociente vale. Dos
    # píxeles del frente arden de verdad (B12/B8A = 5): sin fuego activo no hay humo, y solos no llegan a los
    # 3 píxeles de frente.
    scene = smoke_scene(*plume(32), front_b12=0.4, front_b8a=0.22)
    b8a = scene.bands["B8A"].copy()
    b8a[SEED] = 0.08
    swir = replace(scene.swir, render=Render(swir_render, "detected"))
    scene = replace(scene, bands={**scene.bands, "B8A": b8a}, swir=swir)
    assert (analyze_smoke(scene).smoke_direction is not None) is found


def cloud_scene(density: np.ndarray, front: np.ndarray, b8a: float, b12: float) -> Scene:
    """La misma pluma con firma de nube: blanca en el visible (> 0,32) y con el B8A y el B12 que se den."""
    cloud = density > 0
    visible = np.where(cloud, 0.35, 0.05)
    return make_scene(
        {
            "B02": visible + 1.25 * density,
            "B03": visible,
            "B04": visible,
            "B8A": np.where(front, 0.1, np.where(cloud, b8a, 0.25)),
            "B12": np.where(front, 0.6, np.where(cloud, b12, 0.15)),
        }
    )


@pytest.mark.parametrize(
    "scene_of",
    [
        lambda d, f: cloud_scene(d, f, b8a=0.35, b12=0.3),  # agua: el SWIR también la ve, no la atraviesa
        lambda d, f: cloud_scene(d, f, b8a=0.6, b12=0.22),  # hielo: SWIR oscuro frente al B8A
        lambda d, f: replace(smoke_scene(d, f), valid=~(d > 0)),  # relleno, barra o etiquetas
        lambda d, f: replace(smoke_scene(d, f), valid=~f),  # el frente es una etiqueta: tampoco ancla
    ],
    ids=["nube-de-agua", "nube-de-hielo", "no-es-imagen", "frente-que-no-es-imagen"],
)
def test_ni_las_nubes_ni_lo_que_no_es_imagen_son_humo(scene_of):
    analysis = analyze_smoke(scene_of(*plume(32)))
    assert analysis.smoke_direction is None
    layer = smoke_layer(analysis)
    assert "Sin pluma clara" in layer.warnings


def with_true_color_render(scene: Scene, render: Render) -> Scene:
    return replace(scene, true_color=replace(scene.true_color, render=render))


@pytest.mark.parametrize(
    ("change", "provisional"),
    [
        (lambda s: s, True),  # el render común supuesto de las escenas de prueba
        (lambda s: with_true_color_render(s, Render("cb_optimized", "assumed")), True),
        (lambda s: with_true_color_render(s, Render("cb_optimized", "detected")), False),
        (lambda s: replace(s, render=None), True),  # reflectancia aproximada de un render que nadie conoce
        (lambda s: replace(s, radiometry="measured", render=None), False),  # bandas originales: sin render
    ],
    ids=["comun-supuesto", "supuesto", "detectado", "sin-render", "bandas"],
)
def test_el_humo_es_provisional_si_el_render_de_la_true_color_no_se_ha_detectado(change, provisional):
    analysis = analyze_smoke(change(smoke_scene(*plume(32))))
    layer = smoke_layer(analysis)
    assert ("Humo provisional: revisar el render" in layer.warnings) is provisional
    assert analysis.smoke_direction is not None  # provisional no es sin pluma


@pytest.mark.slow
def test_el_24_jul_real_da_las_dos_plumas_de_r06(tmp_path):
    from tests.acceptance.cases import FIRE, run_cli  # cargan rasterio: solo en las lentas

    FIRE.require()
    direction = run_cli(FIRE, tmp_path / "out").smoke_direction
    assert direction is not None and direction.reference == "image"
    # R06 con png-lineal, respecto a la imagen: consenso de 58,7°, pluma oeste a 56,3° y este a 62,7°.
    assert gap(direction.toward_deg, 58.7) < 0.5
    west, east = direction.plumes  # de más a menos peso
    assert gap(west.toward_deg, 56.3) < 0.5 and gap(east.toward_deg, 62.7) < 0.5


@pytest.mark.slow
def test_el_control_real_del_16_jul_no_tiene_pluma(tmp_path):
    from tests.acceptance.cases import CONTROL, run_cli

    CONTROL.require()
    analysis = run_cli(CONTROL, tmp_path / "out")
    assert analysis.smoke_direction is None
    layer = smoke_layer(analysis)
    assert "Sin pluma clara" in layer.warnings


HIDDEN = "El humo tapa parte de la imagen: el área quemada puede estar incompleta"


@pytest.mark.parametrize(
    ("front_length", "image_rows", "warned"),
    [
        (180, SIZE, True),  # la pluma ancha tapa un 22 % de la imagen
        (0, SIZE, False),  # la estrecha, un 3 %
        (0, 152, True),  # sin imagen bajo la fila 152, la estrecha tapa el 5,7 % de lo analizado
        (0, 226, False),  # sin imagen bajo la fila 226, el 3,8 %
    ],
)
def test_avisa_si_la_zona_potencialmente_oculta_pasa_del_5_por_ciento_de_lo_analizado(
    front_length, image_rows, warned
):
    valid = np.zeros((SIZE, SIZE), bool)
    valid[:image_rows] = True
    layer = smoke_layer(analyze_smoke(replace(smoke_scene(*plume(32, front_length)), valid=valid)))
    assert layer.measures is not None and layer.measures.area.value > 0
    assert (HIDDEN in layer.warnings) is warned


def no_wind() -> tuple[np.ndarray, np.ndarray]:
    """Humo sin viento: un círculo centrado en su frente, en el centro (150, 150) del lienzo.

    La densidad no pasa de 0,75: con 1, el B02 llegaría a 1,3 sobre el frente, y el fuego activo lo quitaría
    como un destello (visible ≥ 1).
    """
    rows, cols = np.indices((SIZE, SIZE))
    r2 = (rows - 150) ** 2 + (cols - 150) ** 2
    return 0.75 * np.exp(-0.5 * r2 / 30**2), r2 <= 4


def test_un_humo_centrado_en_su_frente_se_pinta_y_avisa_aunque_no_tenga_direccion():
    # El centro del humo cae sobre el de su frente: no hay vector, así que no hay pluma. El humo, de unos
    # 73 px de radio, tapa un 18 % de la imagen.
    analysis = analyze_smoke(smoke_scene(*no_wind()))
    assert analysis.smoke_direction is None
    layer = smoke_layer(analysis)
    assert layer.measures is not None and layer.measures.area.value > 0.15 * SIZE**2
    assert HIDDEN in layer.warnings and "Sin pluma clara" in layer.warnings
