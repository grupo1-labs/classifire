# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "pillow>=10", "scipy"]
# ///
"""El encaje y el color de la transición en las capturas de encaje.mjs: de cada tamaño,
la app (`<tamaño>-app.png`) frente a la escena que queda debajo (`<tamaño>-escena.png`), con la caja del visor
de `informe.json`.

    uv run pitch/scripts/encaje.py pitch/.snaps/encaje [1920x1080 …]    # lo lanza node scripts/encaje.mjs

- **El desfase**, en cada mitad de la imagen del visor (True Color a la izquierda de la cortina y SWIR a
  la derecha, sin los rótulos de arriba ni la rosa de abajo): el desplazamiento de la escena que más se parece
  a la app en sus bordes, en píxeles enteros y con decimales por una parábola. 0 es que cuadra al píxel.
- **El color**: la diferencia ΔE76 (CIELAB) entre la app y la escena, las dos suavizadas, en el área
  quemada probable y posible sin otras capas cerca, en el área quemada entera y en el suelo sin capas. Por
  debajo de ~2 no se nota.

En 2D, los contornos son los del análisis que pinta la escena (pitch/public/analisis-26jul.json), en el sitio
donde los pinta el visor (`fitView`: la imagen centrada y al 95 % de la caja). Con el par oficial, la app abre en su
pestaña Mapa y no hay visor que medir.

En 3D (la transición que acaba en la vista 3D de la app, la de por defecto en encaje.mjs), el informe
trae la caja del mapa (`map`) en vez de la del visor, y el desfase se mide por zonas del mapa: tres franjas, de lo
lejano (arriba) a lo cercano (abajo), y cuatro columnas, sin el borde ni la rosa del humo. El color, solo en el suelo
sin capas: las capas de la app van con su propio estilo.
"""

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

REPO = Path(__file__).resolve().parents[2]
ANALYSIS = REPO / "pitch/public/analisis-26jul.json"
FIT = 0.95  # el margen de `fitView` (frontend/src/viewer/view.ts)
SEARCH_PX = 6  # el desfase más grande que se busca, en cada eje


def viewer_image(viewer: dict, grid: tuple[int, int]) -> tuple[float, float, float, float]:
    """Dónde pinta el visor la imagen: izquierda, arriba, ancho y alto, en píxeles de la ventana."""
    scale = min(viewer["width"] / grid[0], viewer["height"] / grid[1]) * FIT
    w, h = grid[0] * scale, grid[1] * scale
    return viewer["left"] + (viewer["width"] - w) / 2, viewer["top"] + (viewer["height"] - h) / 2, w, h


def srgb_to_lab(rgb: np.ndarray) -> np.ndarray:
    c = rgb / 255.0
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    m = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
    xyz = lin @ m.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 216 / 24389, np.cbrt(xyz), (24389 / 27 * xyz + 16) / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def raster(analysis: dict, kind: str, levels: list[str] | None, box, grid, size) -> np.ndarray:
    """Los contornos de una capa (en píxeles de la imagen), pintados donde los pone el visor."""
    left, top, w, h = box
    sx, sy = w / grid[0], h / grid[1]
    img = Image.new("L", size, 0)
    draw = ImageDraw.Draw(img)
    layer = next(lay for lay in analysis["layers"] if lay["kind"] == kind)
    for feature in layer["contours"]["pixel"]["features"]:
        if levels is not None and feature["properties"]["level"] not in levels:
            continue
        for polygon in feature["geometry"]["coordinates"]:
            for i, ring in enumerate(polygon):
                draw.polygon([(left + x * sx, top + y * sy) for x, y in ring], fill=1 if i == 0 else 0)
    return np.asarray(img).astype(bool)


def edges(img: np.ndarray) -> np.ndarray:
    g = ndimage.gaussian_filter(img.astype(float).mean(-1), 1.0)
    return np.hypot(ndimage.sobel(g, 0), ndimage.sobel(g, 1))


def offset(app: np.ndarray, scene: np.ndarray, region: tuple[slice, slice]):
    """El desplazamiento (dx, dy) de la escena cuyos bordes más se parecen a los de la app en `region`."""
    ys, xs = region
    a = edges(app)[ys, xs]
    a = (a - a.mean()) / a.std()
    e = edges(scene)
    scores = {}
    for dy in range(-SEARCH_PX, SEARCH_PX + 1):
        for dx in range(-SEARCH_PX, SEARCH_PX + 1):
            b = e[ys.start + dy : ys.stop + dy, xs.start + dx : xs.stop + dx]
            scores[(dx, dy)] = float((a * (b - b.mean()) / b.std()).mean())
    (dx, dy), best = max(scores.items(), key=lambda kv: kv[1])

    def vertex(before: float, at: float, after: float) -> float:
        den = before - 2 * at + after
        return 0.0 if den == 0 else 0.5 * (before - after) / den

    fx = dx + vertex(scores.get((dx - 1, dy), best), best, scores.get((dx + 1, dy), best))
    fy = dy + vertex(scores.get((dx, dy - 1), best), best, scores.get((dx, dy + 1), best))
    return (dx, dy), (round(fx, 2), round(fy, 2)), round(best, 3)


def color_difference(app: np.ndarray, scene: np.ndarray, mask: np.ndarray, blur: int):
    a = ndimage.uniform_filter(app.astype(float), (blur, blur, 1))[mask]
    s = ndimage.uniform_filter(scene.astype(float), (blur, blur, 1))[mask]
    de = np.linalg.norm(srgb_to_lab(a) - srgb_to_lab(s), axis=-1)
    stats = float(np.median(de)), float(de.mean()), float(np.percentile(de, 90))
    return a.mean(0).round(1), s.mean(0).round(1), *stats


def analyze_map(folder: Path, size: str, info: dict) -> None:
    """El desfase de la escena frente a la vista 3D de la app, zona a zona del mapa."""
    app = np.asarray(Image.open(folder / f"{size}-app.png").convert("RGB"))
    scene = np.asarray(Image.open(folder / f"{size}-escena.png").convert("RGB"))
    box = info["map"]
    left, top, w, h = box["left"], box["top"], box["width"], box["height"]
    print(f"== {size}: el mapa en {box}")
    margin = 24
    rose = (250, 100)  # la rosa del humo, abajo a la izquierda (ancho y alto)
    x0, x1 = int(left + margin), int(left + w - margin)
    y0, y1 = int(top + margin), int(top + h - margin)
    rows = ["lejos", "en medio", "cerca"]
    deltas = []
    for r, name in enumerate(rows):
        ya, yb = y0 + (y1 - y0) * r // 3, y0 + (y1 - y0) * (r + 1) // 3
        for c in range(4):
            xa, xb = x0 + (x1 - x0) * c // 4, x0 + (x1 - x0) * (c + 1) // 4
            if r == 2 and c == 0:
                xa = max(xa, int(left + rose[0]))  # sin la rosa
            if xb - xa < 4 * SEARCH_PX:
                print(f"  {name}, columna {c + 1}: sin sitio (la tapa la rosa del humo)")
                continue
            (dx, dy), (fx, fy), corr = offset(app, scene, (slice(ya + SEARCH_PX, yb - SEARCH_PX), slice(xa + SEARCH_PX, xb - SEARCH_PX)))
            edge = max(abs(dx), abs(dy)) == SEARCH_PX
            note = " (en el límite de la búsqueda)" if edge else ""
            print(f"  {name}, columna {c + 1}: {dx} px en x y {dy} px en y ({fx} y {fy}; correlación {corr}){note}")
            deltas.append((abs(fx), abs(fy), corr))
    good = [d for d in deltas if d[2] >= 0.2]
    if good:
        xs, ys = sorted(d[0] for d in good), sorted(d[1] for d in good)
        print(
            f"  resumen, {len(good)} de {len(deltas)} zonas con correlación ≥ 0,2: mediana {xs[len(xs) // 2]:.2f} px en x "
            f"y {ys[len(ys) // 2]:.2f} en y; máximo {xs[-1]:.2f} y {ys[-1]:.2f}"
        )
    # El color del suelo, sin nuestras capas en ninguna de las dos (magenta, naranja y el gris claro del humo).
    region = np.zeros(app.shape[:2], bool)
    region[y0:y1, max(x0, int(left + rose[0])) : x1] = True
    a = ndimage.uniform_filter(app.astype(float), (9, 9, 1))
    s = ndimage.uniform_filter(scene.astype(float), (9, 9, 1))
    ground = region & ~layer_colors(a) & ~layer_colors(s)
    de = np.linalg.norm(srgb_to_lab(a[ground]) - srgb_to_lab(s[ground]), axis=-1)
    print(
        f"  color del suelo sin capas ({int(ground.sum())} px): app {a[ground].mean(0).round(1)}, escena "
        f"{s[ground].mean(0).round(1)}; ΔE76 mediana {np.median(de):.1f}, p90 {np.percentile(de, 90):.1f}"
    )
    # La curva por canal que llevaría la escena a la app (app = k · escena^g, de 0 a 1), para ajustar MAP_LOOK
    # (scene/mapFrame.ts): con MAP_LOOK en (1, 1), es la nueva; si no, se compone, gain = k · gain^g y gamma = gamma · g.
    curve = []
    for c in range(3):
        ok = (a[ground][:, c] > 5) & (s[ground][:, c] > 5)
        g, logk = np.polyfit(np.log(s[ground][ok, c] / 255), np.log(a[ground][ok, c] / 255), 1)
        curve.append(f"k {np.exp(logk):.3f}, g {g:.3f}")
    print(f"  curva que queda (R; G; B): {'; '.join(curve)}")


def layer_colors(img: np.ndarray) -> np.ndarray:
    """Dónde hay una de nuestras capas, por su color (0–255): el magenta, el naranja y el gris claro del humo."""
    r, g, b = img[..., 0], img[..., 1], img[..., 2]
    magenta = (r - g > 64) & (b - g > 25)
    orange = (r > 180) & (g > 90) & (b < 77) & (r - b > 115)
    grey = (np.abs(r - g) < 13) & (np.abs(g - b) < 15) & (r > 140)
    return magenta | orange | grey


def analyze(folder: Path, size: str, info: dict, analysis: dict) -> None:
    app = np.asarray(Image.open(folder / f"{size}-app.png").convert("RGB"))
    scene = np.asarray(Image.open(folder / f"{size}-escena.png").convert("RGB"))
    height, width = app.shape[:2]
    grid = (analysis["grid"]["width"], analysis["grid"]["height"])
    box = viewer_image(info["viewer"], grid)
    left, top, w, h = box
    middle = left + w / 2
    print(f"== {size}: el visor en {info['viewer']}")
    print(f"  la imagen, x {left:.1f}–{left + w:.1f} e y {top:.1f}–{top + h:.1f}")
    margin = 12
    # Sin los rótulos de arriba ni la rosa de abajo.
    y0, y1 = int(top + margin + 30), int(top + h - margin - 60)
    halves = {
        "True Color": (slice(y0, y1), slice(int(left + margin + 30), int(middle - 30))),
        "SWIR": (slice(y0, y1), slice(int(middle + 30), int(left + w - margin))),
    }
    probable = raster(analysis, "burned_area", ["high"], box, grid, (width, height))
    possible = raster(analysis, "burned_area", ["nominal"], box, grid, (width, height))
    smoke = raster(analysis, "smoke", None, box, grid, (width, height))
    fire = raster(analysis, "active_fire", None, box, grid, (width, height))
    others = ndimage.binary_dilation(smoke | fire, iterations=2)
    any_layer = ndimage.binary_dilation(probable | possible | smoke | fire, iterations=10)
    regions = [
        ("quemada probable, sin otras capas", ndimage.binary_erosion(probable, iterations=2) & ~others, 5),
        ("quemada posible, sin otras capas", ndimage.binary_erosion(possible, iterations=2) & ~others, 9),
        ("quemada, toda", ndimage.binary_erosion(probable | possible, iterations=1), 9),
        ("suelo sin capas", ~any_layer, 9),
    ]
    for name, region in halves.items():
        (dx, dy), (fx, fy), corr = offset(app, scene, region)
        print(f"  desfase {name}: {dx} px en x y {dy} px en y ({fx} y {fy}; correlación {corr})")
        half = np.zeros((height, width), bool)
        half[region] = True
        for label, mask, blur in regions:
            sel = mask & half
            n = int(sel.sum())
            if n < 30:
                print(f"  {name}, {label}: {n} px, pocos para medir")
                continue
            a, s, median, mean, p90 = color_difference(app, scene, sel, blur)
            print(
                f"  {name}, {label} ({n} px): app {a}, escena {s}; "
                f"ΔE76 mediana {median:.1f}, media {mean:.1f}, p90 {p90:.1f}"
            )


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit("Uso: uv run pitch/scripts/encaje.py <carpeta de encaje.mjs> [tamaños…]")
    folder = Path(sys.argv[1])
    report = json.loads((folder / "informe.json").read_text())
    for size in sys.argv[2:] or list(report):
        if report[size].get("mode") == "3d":
            analyze_map(folder, size, report[size])
        else:
            analyze(folder, size, report[size], json.loads(ANALYSIS.read_text()))


if __name__ == "__main__":
    main()
