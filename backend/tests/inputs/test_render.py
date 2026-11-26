"""Del render a la reflectancia: una imagen grande va por franjas de filas en varios hilos, y la inversa, el
recorte y el pico del 255 salen igual que con la imagen de una vez o a trozos pequeños."""

import numpy as np
import pytest

from wildfire.inputs.render import clip_masks, invert, peak_255

RENDERS = ("linear", "hcv", "hoc", "cb_optimized")
# Más de 1 Mpx: la imagen se parte en varias franjas. La prueba lo compara con trozos de 37 filas.
SHAPE = (3, 1203, 1001)
ROWS = 37


def channels(dtype: type[np.generic]) -> np.ndarray:
    rng = np.random.default_rng(36)
    if dtype is np.uint8:
        return rng.integers(0, 256, SHAPE, dtype=np.uint8)
    return rng.random(SHAPE, dtype=np.float32) * np.float32(1.1)  # también por encima del tope del render


@pytest.mark.parametrize("dtype", [np.uint8, np.float32])
@pytest.mark.parametrize("render", RENDERS)
def test_una_imagen_grande_sale_igual_bit_a_bit_que_invertida_a_trozos(render, dtype):
    image = channels(dtype)
    whole = invert(render, image)
    assert [band.dtype for band in whole] == [np.float32] * 3
    pieces = [invert(render, image[:, start : start + ROWS]) for start in range(0, image.shape[1], ROWS)]
    for got, *expected in zip(whole, *pieces, strict=True):
        assert got.tobytes() == np.concatenate(expected).tobytes()


@pytest.mark.parametrize("render", RENDERS)
def test_tambien_con_los_canales_en_fila_como_la_muestra_del_reconocimiento_del_render(render):
    # `detect_render` invierte los píxeles que le valen, como (canales, n).
    flat = channels(np.uint8).reshape(3, -1)
    whole = invert(render, flat)
    pieces = [invert(render, flat[:, start : start + 50_000]) for start in range(0, flat.shape[1], 50_000)]
    for got, *expected in zip(whole, *pieces, strict=True):
        assert got.tobytes() == np.concatenate(expected).tobytes()


@pytest.mark.parametrize("dtype", [np.uint8, np.float32])
@pytest.mark.parametrize("render", RENDERS)
def test_el_recorte_de_una_imagen_grande_sale_igual_que_a_trozos(render, dtype):
    image = channels(dtype)
    image[:, ::5] = 255 if dtype is np.uint8 else 1  # que haya recorte en el tope y, en uint8, también en 0
    whole = clip_masks(render, image)
    pieces = [clip_masks(render, image[:, start : start + ROWS]) for start in range(0, image.shape[1], ROWS)]
    for got, *expected in zip(whole, *pieces, strict=True):
        assert np.array_equal(got, np.concatenate(expected))


def test_el_pico_del_255_cuenta_en_toda_la_imagen_aunque_vaya_por_franjas():
    # El canal 1 tiene más píxeles en 236–255 (3000 en 240 y 600 en 255, repartidos por toda la imagen); el
    # 0, menos. Los no válidos no cuentan: 500 más en 255 que se quedan fuera.
    image = np.zeros(SHAPE, np.uint8)
    flat = image.reshape(3, -1)
    rng = np.random.default_rng(1)
    where = rng.permutation(flat.shape[1])
    flat[1, where[:3000]] = 240
    flat[1, where[3000:3600]] = 255
    flat[0, where[:1000]] = 250
    flat[0, where[1000:3000]] = 255
    flat[1, where[3600:4100]] = 255
    valid = np.ones(SHAPE[1:], bool)
    valid.reshape(-1)[where[3600:4100]] = False
    assert peak_255(image, valid) == pytest.approx(600 / 3000)
    assert peak_255(image) == pytest.approx(1100 / 3000)
