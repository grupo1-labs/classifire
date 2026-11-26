from dataclasses import dataclass, field, replace

import numpy as np
import pytest

from tests.helpers import make_scene
from wildfire.core.analysis import NO_SCALE_WARNING, analyze
from wildfire.core.detectors import (
    LEVEL_CODES,
    REGISTRY,
    Detection,
    DetectionContext,
    Detector,
    NotApplicable,
    Requirements,
)
from wildfire.core.models import Analysis, ImageRef, Images, LayerKind, Plume, SmokeDirection
from wildfire.core.scene import ImageFormat, OriginalImage, Render, Scene
from wildfire.core.timing import Stopwatch

IMAGES = Images(
    true_color=ImageRef(path="true_color.png", width=4, height=3),
    swir=ImageRef(path="swir.png", width=4, height=3),
)
# Vegetación sana en las cinco bandas de los dos PNG: NBR = 0,5.
VEGETATION = {"B02": 0.04, "B03": 0.07, "B04": 0.05, "B8A": 0.3, "B12": 0.1}


@dataclass(frozen=True)
class Probe:
    """Detector de prueba: marca la máscara que se le dé (por defecto, nada) y apunta lo que recibe."""

    kind: LayerKind = "burned_area"
    name: str = "probe"
    requirements: Requirements = field(default_factory=Requirements)
    mask: np.ndarray | None = None
    smoke_direction: SmokeDirection | None = None
    calls: list[tuple[Scene, DetectionContext]] = field(default_factory=list)

    def detect(self, scene: Scene, context: DetectionContext) -> Detection:
        self.calls.append((scene, context))
        mask = np.zeros(scene.valid.shape, bool) if self.mask is None else self.mask
        level = (mask * LEVEL_CODES["high"]).astype(np.uint8)
        return Detection(mask=mask, level=level, method="prueba", smoke_direction=self.smoke_direction)


@dataclass(frozen=True)
class Spy:
    """Envuelve un detector real y guarda lo que detecta."""

    inner: Detector
    detections: list[Detection] = field(default_factory=list)

    @property
    def name(self) -> str:
        return self.inner.name

    @property
    def kind(self) -> LayerKind:
        return self.inner.kind

    @property
    def requirements(self) -> Requirements:
        return self.inner.requirements

    def detect(self, scene: Scene, context: DetectionContext) -> Detection | NotApplicable:
        result = self.inner.detect(scene, context)
        if isinstance(result, Detection):
            self.detections.append(result)
        return result


def run(scene, detectors=None, **options) -> Analysis:
    return analyze(
        scene,
        analysis_id="0" * 16,
        images=IMAGES,
        stopwatch=Stopwatch(),
        detectors=(Probe(),) if detectors is None else detectors,
        **options,
    )


def test_un_detector_que_no_marca_nada_produce_un_analisis_valido():
    scene = make_scene({"B12": np.zeros((3, 4)), "B8A": np.zeros((3, 4))})
    analysis = run(scene)
    assert Analysis.model_validate_json(analysis.model_dump_json()) == analysis
    (layer,) = analysis.layers
    assert layer.status == "ok"
    assert layer.contours is not None and layer.contours.pixel.features == []
    assert layer.measures is not None and layer.measures.area.value == 0
    assert analysis.grid.width == 4 and analysis.grid.height == 3


def test_los_tiempos_por_etapa_estan_presentes():
    analysis = run(make_scene({"B12": np.zeros((3, 4))}))
    t = analysis.timings
    assert t.detectors >= 0 and t.measures >= 0 and t.total >= t.detectors + t.measures


def test_sin_escala_se_suponen_20_m_solo_para_los_filtros_y_se_mide_en_pixeles():
    # 20 m/px: la resolución de B12 y B8A, entre los 12 y los 24 m/px de los pares oficiales (f1/39).
    analysis = run(make_scene({"B12": np.zeros((3, 4))}))
    assert analysis.assumed_scale_m == 20
    assert analysis.scale_m is None
    assert NO_SCALE_WARNING in analysis.warnings
    assert (
        NO_SCALE_WARNING
        == "Sin escala: se suponen 20 m/px solo para los filtros; las medidas van en píxeles."
    )
    scale = analysis.input_quality.scale
    assert (scale.status, scale.value) == ("missing", None)
    assert scale.note == "Se suponen 20 m/px solo para los filtros; las medidas van en píxeles."
    assert analysis.layers[0].measures is not None
    assert analysis.layers[0].measures.area.unit == "px2"


def test_con_escala_no_se_supone_ninguna_y_se_mide_en_hectareas():
    analysis = run(make_scene({"B12": np.zeros((3, 4))}, scale_m=20))
    assert analysis.assumed_scale_m is None
    assert NO_SCALE_WARNING not in analysis.warnings
    assert analysis.input_quality.scale.status == "known"
    assert analysis.layers[0].measures is not None
    assert analysis.layers[0].measures.area.unit == "ha"


def test_los_filtros_leen_una_sola_escala_la_real_o_la_supuesta():
    probe = Probe()
    run(make_scene({"B12": np.zeros((3, 4))}), detectors=(probe,))
    run(make_scene({"B12": np.zeros((3, 4))}, scale_m=12.35), detectors=(probe,))
    assert [scene.filter_scale_m for scene, _ in probe.calls] == [20, 12.35]


def test_cada_detector_recibe_las_opciones_y_lo_que_ya_han_detectado_los_anteriores():
    fire_mask = np.zeros((3, 4), bool)
    fire_mask[1, 1] = True
    fire, burned = Probe(kind="active_fire", mask=fire_mask), Probe(kind="burned_area")
    run(make_scene({"B12": np.zeros((3, 4))}), detectors=(fire, burned), main_fire_only=False)
    ((_, first),) = fire.calls
    ((_, second),) = burned.calls
    assert first.main_fire_only is False and dict(first.detections) == {}
    assert second.main_fire_only is False
    assert second.detections["active_fire"].mask.tolist() == fire_mask.tolist()


def test_la_cercania_al_incendio_principal_esta_activada_por_defecto():
    probe = Probe()
    run(make_scene({"B12": np.zeros((3, 4))}), detectors=(probe,))
    ((_, context),) = probe.calls
    assert context.main_fire_only is True


def test_la_direccion_del_humo_que_trae_una_deteccion_llega_al_analisis():
    plume = Plume(toward_deg=32.0, uncertainty_deg=30.0, source_px=(1.5, 2.5), smoke_px=(3.5, 0.5))
    direction = SmokeDirection(toward_deg=32.0, uncertainty_deg=30.0, reference="image", plumes=[plume])
    smoke = Probe(kind="smoke", smoke_direction=direction)
    analysis = run(make_scene({"B12": np.zeros((3, 4))}), detectors=(Probe(), smoke))
    assert analysis.smoke_direction == direction


def test_sin_pluma_la_direccion_del_humo_es_nula():
    analysis = run(make_scene({"B12": np.zeros((3, 4))}), detectors=(Probe(kind="smoke"),))
    assert analysis.smoke_direction is None


def with_images(
    scene: Scene, fmt: ImageFormat = "png", tc: Render | None = None, sw: Render | None = None
) -> Scene:
    """La escena con las dos imágenes en `fmt` y, si se dan, el render de cada una."""
    return replace(
        scene,
        true_color=OriginalImage(f"tc.{fmt}", fmt, b"", 4, 3, render=tc),
        swir=OriginalImage(f"sw.{fmt}", fmt, b"", 4, 3, render=sw),
    )


def test_la_ficha_dice_el_render_de_cada_imagen_detectado_o_supuesto():
    scene = with_images(
        make_scene({"B12": np.zeros((3, 4))}),
        tc=Render("cb_optimized", "detected"),
        sw=Render("hcv", "assumed"),
    )
    assert scene.true_color_render == Render("cb_optimized", "detected")
    assert scene.swir_render == Render("hcv", "assumed")
    render = run(scene).input_quality.render
    assert render.status == "approximate"
    assert render.value == "True Color: L2A optimizado (✔ detectado) · SWIR: HighlightCompress (≈ supuesto)"


def test_con_los_dos_renders_detectados_la_ficha_da_el_render_por_conocido():
    scene = with_images(
        make_scene({"B12": np.zeros((3, 4))}), tc=Render("hoc", "detected"), sw=Render("linear", "detected")
    )
    render = run(scene).input_quality.render
    assert render.status == "known"
    assert render.value == "True Color: Highlight Optimized (✔ detectado) · SWIR: lineal ×2,5 (✔ detectado)"


def test_si_la_carga_no_da_el_render_de_cada_imagen_se_supone_el_comun_de_la_escena():
    scene = make_scene({"B12": np.zeros((3, 4))})  # como la carga lineal del PNG: render="linear"
    assert scene.true_color_render == scene.swir_render == Render("linear", "assumed")
    render = run(scene).input_quality.render
    assert render.status == "approximate"
    assert render.value == "True Color: lineal ×2,5 (≈ supuesto) · SWIR: lineal ×2,5 (≈ supuesto)"


def test_con_jpeg_la_ficha_avisa_de_que_la_extension_del_fuego_activo_es_poco_fiable():
    scene = with_images(make_scene({"B12": np.zeros((3, 4))}), "jpeg")
    assert scene.jpeg
    fmt = run(scene).input_quality.format
    assert (fmt.status, fmt.value) == ("known", "JPEG")
    assert fmt.note == "JPEG: la extensión del fuego activo es poco fiable."


def test_con_png_no_hay_aviso_de_jpeg():
    scene = with_images(make_scene({"B12": np.zeros((3, 4))}), "png")
    assert not scene.jpeg
    fmt = run(scene).input_quality.format
    assert (fmt.value, fmt.note) == ("PNG", None)


def test_el_registro_tiene_los_tres_detectores_de_f1_y_el_fuego_va_antes_que_el_area_quemada():
    assert [d.kind for d in REGISTRY] == ["active_fire", "burned_area", "smoke"]


def test_una_escena_sin_incendio_pasa_por_el_registro_y_da_una_capa_por_detector():
    # Vegetación sana en las cinco bandas de los dos PNG, con algo de ruido: nada que detectar.
    rng = np.random.default_rng(0)
    shape = (12, 16)
    scene = make_scene({b: v + rng.normal(0, 0.005, shape) for b, v in VEGETATION.items()})
    analysis = run(scene, detectors=REGISTRY)
    assert [layer.kind for layer in analysis.layers] == ["active_fire", "burned_area", "smoke"]
    assert Analysis.model_validate_json(analysis.model_dump_json()) == analysis
    for layer in analysis.layers:
        assert layer.status == "ok" or layer.reason, f"{layer.id} no dice por qué no aplica"


def test_los_avisos_de_la_carga_salen_los_primeros_en_el_analisis():
    warning = "Descarga básica: se excluyen la barra (36 filas) y los rótulos (2,1 % de la imagen)."
    scene = replace(make_scene({"B12": np.zeros((3, 4))}), warnings=(warning,))
    assert run(scene).warnings == [warning, NO_SCALE_WARNING]
    # Sin avisos de la carga, como antes.
    assert run(make_scene({"B12": np.zeros((3, 4))})).warnings == [NO_SCALE_WARNING]
    assert run(make_scene({"B12": np.zeros((3, 4))}, scale_m=20)).warnings == []


def test_lo_dibujado_encima_es_una_mascara_booleana_de_la_forma_de_la_escena():
    scene = make_scene({"B12": np.zeros((3, 4))})
    assert scene.overlay is None
    for wrong in (np.zeros((2, 4), bool), np.zeros((3, 4), np.uint8)):
        with pytest.raises(ValueError, match="booleana de"):
            replace(scene, overlay=wrong)


def test_lo_dibujado_encima_solo_tapa_pixeles_no_validos_y_debajo_hay_imagen():
    valid = np.ones((3, 4), bool)
    valid[0, :] = False  # la barra superior: no válida y sin imagen debajo
    valid[2, 1:3] = False  # un rótulo
    label = np.zeros((3, 4), bool)
    label[2, 1:3] = True
    scene = replace(make_scene({"B12": np.zeros((3, 4))}, valid=valid), overlay=label)
    assert scene.has_image.tolist() == [[False] * 4, [True] * 4, [True] * 4]
    over_valid = label.copy()
    over_valid[1, 0] = True
    with pytest.raises(ValueError, match="no puede ser válido"):
        replace(scene, overlay=over_valid)


def test_la_horquilla_crece_sobre_lo_dibujado_encima_pero_no_sobre_el_relleno_sin_dato():
    # Un área de 3 × 4 px que el relleno del área quemada extiende bajo un rótulo de 2 px.
    label = np.zeros((5, 6), bool)
    label[2, 2:4] = True
    valid = ~label
    valid[0, 5] = False  # relleno sin dato en una esquina
    mask = np.zeros((5, 6), bool)
    mask[1:4, 1:5] = True
    scene = replace(make_scene({"B12": np.zeros((5, 6))}, valid=valid), overlay=label)
    (layer,) = run(scene, detectors=(Probe(mask=mask),)).layers
    assert layer.measures is not None
    area = layer.measures.area
    # 12 px; erosionada 1 px, las 2 del centro; dilatada 1 px, las 30 de la malla menos la esquina sin dato.
    assert (area.value, area.range) == (12, (2, 29))


def test_el_registro_no_detecta_en_pixeles_no_validos_salvo_el_area_quemada_bajo_lo_dibujado():
    # Vegetación sana y, en dos bloques no válidos, una firma de fuego y de quemado que se detectaría
    # si fuesen válidos: arriba, relleno sin dato; abajo, un rótulo. Solo el área quemada puede
    # rellenar el rótulo.
    rng = np.random.default_rng(0)
    shape = (12, 16)
    base = {"B02": 0.04, "B03": 0.07, "B04": 0.05, "B8A": 0.3, "B12": 0.1}
    bands = {b: v + rng.normal(0, 0.005, shape) for b, v in base.items()}
    nodata = np.zeros(shape, bool)
    nodata[:4, :4] = True
    label = np.zeros(shape, bool)
    label[-4:, -4:] = True
    for band, value in {"B8A": 0.1, "B12": 0.9}.items():
        bands[band][nodata | label] = value
    scene = replace(make_scene(bands, valid=~(nodata | label)), overlay=label)
    spies = [Spy(detector) for detector in REGISTRY]
    run(scene, detectors=spies)
    for spy in spies:
        allowed = label if spy.kind == "burned_area" else np.zeros(shape, bool)
        for detection in spy.detections:
            assert not (detection.mask & ~scene.valid & ~allowed).any(), f"{spy.kind} detecta sin imagen"


def test_la_capa_del_fuego_activo_llega_sin_el_fuego_lejano_del_incendio_principal_y_con_su_aviso():
    # A 300 m/px (9 ha por píxel), 5 km son 16,7 px. La cicatriz tiene dos semillas físicas (nivel alto, de
    # intensidad media). El tejado, 2 px con el B12 en 255 sin firma física (nivel bajo, de intensidad alta),
    # está a 23 px de ella: sale de la capa del fuego activo, y su quemado de la del área quemada.
    shape = (8, 36)
    bands = {b: np.full(shape, v, np.float32) for b, v in VEGETATION.items()}
    bands["B8A"][2:6, 2:8], bands["B12"][2:6, 2:8] = 0.1, 0.2  # la cicatriz, con carbón
    bands["B12"][3, 3:5] = 0.6  # las semillas físicas: B12 ≥ 0,35 y B12/B8A ≥ 4
    roof = np.zeros(shape, bool)
    roof[3, 30:32] = True
    bands["B8A"][roof], bands["B12"][roof] = 0.25, 0.79  # el 255 de hcv, con B8A ≤ 0,30
    scene = replace(
        make_scene(bands, scale_m=300, clipped={"B12": roof}),
        render=None,
        true_color=OriginalImage("tc.png", "png", b"", 36, 8, Render("cb_optimized", "detected")),
        swir=OriginalImage("sw.png", "png", b"", 36, 8, Render("hcv", "detected")),
    )
    layers = {layer.kind: layer for layer in run(scene, detectors=REGISTRY).layers}
    fire = layers["active_fire"]
    assert fire.measures is not None and fire.intensity is not None
    assert (fire.measures.area.value, fire.measures.component_count) == (pytest.approx(18), 1)
    assert "1 trozo de fuego activo sin nivel alto (2 px) fuera del incendio principal" in fire.warnings
    assert [(c.intensity, c.area.value) for c in fire.intensity.by_class] == [("medium", pytest.approx(18))]
    assert [c.area.value for c in fire.intensity.most_intense] == [pytest.approx(18)]
    # El aviso del área quemada no cuenta el quemado del tejado: sin carbón (BAI 26, R22), tampoco volvería
    # al desactivar la cercanía.
    assert not any("trozo lejano" in warning for warning in layers["burned_area"].warnings)
