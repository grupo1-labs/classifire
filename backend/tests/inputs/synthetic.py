"""Pares sintéticos con los renders directos de Copernicus Browser: el oráculo de las pruebas de lectura.

Los renders directos son los de R01 (`research/prototipos/r1-render/render.py`), que reproducen el script
de cada capa (el L2A optimizado, con un error < 1e-12 frente a su transcripción literal). Las constantes van
escritas aquí a propósito, sin importarlas de la aplicación: así una constante mal copiada en la carga falla.
"""

import io
import struct
import zlib

import numpy as np
from PIL import Image

from wildfire.core.scene import RenderName

TRUE_COLOR = ("B04", "B03", "B02")
SWIR = ("B12", "B8A", "B04")
BANDS = ("B04", "B03", "B02", "B8A", "B12")


def linear(refl: np.ndarray) -> np.ndarray:
    return refl * 2.5


def hcv(refl: np.ndarray) -> np.ndarray:
    """HighlightCompressVisualizer(0, 0.4): rodilla en 0,92 y compresión hasta ρ = 0,8."""
    v = refl / 0.4
    return np.clip(np.where(v > 0.92, 0.92 + (v - 0.92) * 0.08 / 1.08, v), 0, 1)


def hoc(refl: np.ndarray) -> np.ndarray:
    return np.where(refl > 0.15, np.cbrt(0.6 * np.maximum(refl, 0)), 2.9876031644 * refl)


def cb_optimized(rgb: np.ndarray) -> np.ndarray:
    """L2A optimizado: adj (maxR 3, midR 0,13), gamma 1,8 con gOff 0,01, realce de color ×1,2 y sRGB.

    `rgb`: (..., 3) con B04, B03, B02. El realce de color (`saturation` en el script) mezcla los canales.
    """
    k = 0.13 / 3.0
    ar = np.clip(rgb / 3.0, 0, 1)
    adj = ar * (ar * k - 1) / (ar * (2 * k - 1) - k)
    g_off_pow = 0.01**1.8
    lin = ((adj + 0.01) ** 1.8 - g_off_pow) / (1.01**1.8 - g_off_pow)
    mean = lin.mean(axis=-1, keepdims=True)
    c = np.clip(mean * (1 - 1.2) + lin * 1.2, 0, 1)
    return np.where(c <= 0.0031308, 12.92 * c, 1.055 * np.power(c, 0.41666666666) - 0.055)


def render(name: RenderName, refl: np.ndarray) -> np.ndarray:
    """Valores de 0 a 1 de una composición (..., 3), antes de pasar a 8 bits."""
    if name == "cb_optimized":
        return cb_optimized(refl)
    return {"linear": linear, "hcv": hcv, "hoc": hoc}[name](refl)


def to_dn(values: np.ndarray) -> np.ndarray:
    """Paso a 8 bits de la exportación: round(255·v) con recorte (R01 §2)."""
    return (np.clip(values, 0, 1) * 255).round().astype(np.uint8)


def reflectance(h: int = 200, w: int = 400) -> np.ndarray:
    """(h, w, 5) en el orden de `BANDS`: tres cuartos oscuros (0,01–0,3) y un cuarto claro (0,3–0,6).

    La parte clara cruza la rodilla de `hcv` y el tope del lineal: con ella se distinguen los renders (R01).
    """
    rng = np.random.default_rng(0)
    n = h * w
    dark = rng.uniform(0.01, 0.3, (n - n // 4, len(BANDS)))
    bright = rng.uniform(0.3, 0.6, (n // 4, len(BANDS)))
    return np.concatenate([dark, bright]).reshape(h, w, len(BANDS))


def composite(refl: np.ndarray, bands: tuple[str, ...]) -> np.ndarray:
    return refl[..., [BANDS.index(b) for b in bands]]


def pair_dn(
    refl: np.ndarray, tc: RenderName = "cb_optimized", swir: RenderName = "hcv"
) -> tuple[np.ndarray, np.ndarray]:
    """Los DN de la True Color (B04-B03-B02) y de la SWIR (B12-B8A-B04) con esos renders."""
    return to_dn(render(tc, composite(refl, TRUE_COLOR))), to_dn(render(swir, composite(refl, SWIR)))


def swir_b12_b11_b8a(refl: np.ndarray) -> np.ndarray:
    """Los DN de una SWIR B12-B11-B8A con hcv: su tercer canal es el B8A, no el B04 de la True Color."""
    b11 = np.random.default_rng(1).uniform(0.05, 0.4, refl.shape[:2])
    b12, b8a = (refl[..., BANDS.index(b)] for b in ("B12", "B8A"))
    return to_dn(hcv(np.stack([b12, b11, b8a], axis=-1)))


def basic_download(h: int = 100, w: int = 200, bar_rows: int = 4) -> tuple[np.ndarray, np.ndarray]:
    """La descarga básica de Copernicus Browser, lisa: True Color y SWIR con el mismo B04 (≈ 0,079) y una
    barra oscura arriba en la que el B04 también cuadra (los valores de la autocomprobación de R05,
    `exportacion_real._autocomprobacion`). Lo dibujado encima lo pinta cada prueba igual en las dos
    imágenes."""
    tc = np.full((h, w, 3), 120, np.uint8)
    sw = np.broadcast_to(np.array((90, 140, 50), np.uint8), (h, w, 3)).copy()
    tc[:bar_rows], sw[:bar_rows] = (60, 60, 60), (45, 70, 25)
    return tc, sw


ROAD_SHIELD = (243, 227, 207)  # el color más frecuente de los rótulos de la básica real del 24 jul
BAR_ROWS = 4


def with_bar(tc: np.ndarray, sw: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Las dos imágenes con la barra de la descarga básica como la real: las `BAR_ROWS` filas de arriba a
    media luz. En la barra, el B04 de las dos ya no cuadra."""
    tc, sw = tc.copy(), sw.copy()
    tc[:BAR_ROWS] //= 2
    sw[:BAR_ROWS] //= 2
    return tc, sw


WHITE_LABELS = np.s_[50:90, 100:160]


def white_labels_download() -> tuple[np.ndarray, np.ndarray]:
    """La descarga básica sobre `reflectance()` (200 × 400 px), con la barra a media luz, como la real, y
    2400 px de rótulos blancos (`WHITE_LABELS`). Si los rótulos contaran para reconocer el render, la SWIR
    parecería lineal: el cuarto claro tiene unos 15 000 px de B12 entre 236 y 254, y el pico pasaría de
    0,1."""
    refl = reflectance()
    refl[..., BANDS.index("B04")] /= 2  # el B04, bajo la rodilla: lineal y hcv lo invierten igual
    tc, sw = with_bar(*pair_dn(refl))
    tc[WHITE_LABELS] = sw[WHITE_LABELS] = 255
    return tc, sw


def encode(rgb: np.ndarray, fmt: str = "PNG") -> bytes:
    buf = io.BytesIO()
    Image.fromarray(rgb).save(buf, format=fmt)
    return buf.getvalue()


# --- Archivos raros, escritos a mano: lo que Pillow no debería decodificar o no sabe leer ------------

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def chunk(kind: bytes, data: bytes) -> bytes:
    """Un trozo de PNG: largo, tipo, datos y CRC."""
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def png_claiming(width: int, height: int, idat: bytes | None = None, before_idat: bytes = b"") -> bytes:
    """Un PNG RGB de 8 bits cuya cabecera dice `width` × `height` px. Sin `idat`, trae una sola fila negra:
    unos bytes que Pillow decodificaría a una imagen entera."""
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    idat = chunk(b"IDAT", zlib.compress(bytes(1 + 3 * width))) if idat is None else idat
    return PNG_SIGNATURE + chunk(b"IHDR", ihdr) + before_idat + idat + chunk(b"IEND", b"")


def png_with_huge_text() -> bytes:
    """Un comentario zTXt de 2 MB: Pillow no pasa de 1 MB por trozo de texto (ValueError al abrirlo)."""
    text = chunk(b"zTXt", b"Comment\x00\x00" + zlib.compress(b"a" * 2**21))
    return png_claiming(4, 4, chunk(b"IDAT", zlib.compress(bytes(4 * 13))), before_idat=text)


def png_with_broken_chunk() -> bytes:
    """Un trozo sin nombre válido entre dos IDAT: Pillow lo abre y falla al decodificar (SyntaxError)."""
    rows = zlib.compress(bytes(16 * (1 + 3 * 16)), 0)  # 16 × 16 negro, sin comprimir: dos mitades
    half = len(rows) // 2
    broken = struct.pack(">I", 4) + b"\x01\x02\x03\x04" + b"abcd" + bytes(4)
    return png_claiming(16, 16, chunk(b"IDAT", rows[:half]) + broken + chunk(b"IDAT", rows[half:]))


def png_with_empty_gama() -> bytes:
    """Un gAMA vacío detrás del IDAT: Pillow lo lee al acabar de decodificar, sin capturar su struct.error."""
    return png_claiming(4, 4, chunk(b"IDAT", zlib.compress(bytes(4 * 13))) + chunk(b"gAMA", b""))


def palette_png_with_long_trns() -> bytes:
    """Un PNG de paleta de 2 colores con un tRNS de 257: Pillow lo decodifica y falla al pasarlo a RGBA
    (ValueError)."""
    ihdr = chunk(b"IHDR", struct.pack(">IIBBBBB", 4, 4, 8, 3, 0, 0, 0))
    palette = chunk(b"PLTE", bytes(6)) + chunk(b"tRNS", bytes([255]) * 257)
    idat = chunk(b"IDAT", zlib.compress(bytes(4 * 5)))  # 4 filas de 4 índices
    return PNG_SIGNATURE + ihdr + palette + idat + chunk(b"IEND", b"")


def psd_claiming_too_much() -> bytes:
    """Un PSD cuya cabecera dice (2³¹ − 1)² px: Pillow falla al abrirlo (OverflowError)."""
    return b"8BPS" + struct.pack(">H6xHIIHH", 1, 3, 2**31 - 1, 2**31 - 1, 8, 3) + bytes(40)
