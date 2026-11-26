# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "scipy", "rasterio>=1.4", "shapely>=2", "pyproj", "scikit-image", "matplotlib"]
# ///
"""Figuras de R08 en figuras/: un frente del 24 jul con cada método y el detalle que aporta cada uno (Wald).

Uso (desde la raíz del repo, tras pansharpening.py):
    uv run research/prototipos/r8-superresolucion/figuras.py    # ~30 s
"""

import json

import matplotlib
import numpy as np
import shapely
from pyproj import Transformer
from skimage.measure import find_contours

import pansharpening as ps

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import PowerNorm  # noqa: E402

SALIDA = ps.AQUI / "figuras"
SUPERFICIE, TINTA, TINTA_2, MUTED, REJILLA = "#fcfcfb", "#0b0b0b", "#52514e", "#898781", "#e1e0d9"
AZUL, NARANJA, AGUA = "#2a78d6", "#eb6834", "#1baf7a"  # la paleta de R03
plt.rcParams.update({
    "figure.facecolor": SUPERFICIE, "axes.facecolor": SUPERFICIE, "savefig.facecolor": SUPERFICIE,
    "text.color": TINTA, "axes.labelcolor": TINTA_2, "xtick.color": MUTED, "ytick.color": MUTED,
    "axes.edgecolor": "#c3c2b7", "font.size": 9, "axes.titlesize": 9.5, "axes.titleweight": "bold",
    "legend.frameon": False,
})
PANELES = [("bilineal", "B12 bilineal"), ("brovey_B08", "B12 Brovey con B08"),
           ("hpf_B04", "B12 paso alto con B04"), ("hpfreg_B08", "B12 paso alto con B08,\nganancia con signo")]
MEDIO_LADO_M = 900


def linea_ems_mas_larga(crs):
    geos, _ = ps.r09_ref.ems_layer(ps.EMS[0], "observedEventL")
    fwd = Transformer.from_crs("OGC:CRS84", crs, always_xy=True)
    utm = [shapely.transform(g, lambda xy: np.column_stack(fwd.transform(xy[:, 0], xy[:, 1]))) for g in geos]
    return max(utm, key=lambda g: g.length), utm


def frente(d):
    linea, lineas = linea_ems_mas_larga(d["crs"])
    cx, cy = linea.centroid.x, linea.centroid.y
    inv10 = ~d["t10"]
    c0, r0 = (int(v) for v in inv10 * (cx - MEDIO_LADO_M, cy + MEDIO_LADO_M))
    n = 2 * MEDIO_LADO_M // 10
    r0, c0 = r0 // 2 * 2, c0 // 2 * 2  # empieza en un píxel de 20 m
    v10 = np.s_[r0:r0 + n, c0:c0 + n]
    v20 = np.s_[r0 // 2:(r0 + n) // 2, c0 // 2:(c0 + n) // 2]
    b10, b20, sat, scl, valido10, valido20 = (d[k] for k in ("b10", "b20", "sat", "scl", "valido10", "valido20"))
    fuego20 = ps.regla_fuego(b20["B12"], b20["B8A"], sat) & valido20
    limpio20 = ps.limpios(fuego20, scl, valido20)
    x = {b: b20[b] for b in ps.SWIR}
    tc = np.clip(np.dstack([b10[b][v10] for b in ("B04", "B03", "B02")]) * 2.5, 0, 1)
    ext = (0, n * 10, n * 10, 0)  # metros dentro del recorte

    def a_pixeles(g):
        xy = np.array(g.coords)
        cols, filas = inv10 * (xy[:, 0], xy[:, 1])
        return (cols - c0) * 10, (filas - r0) * 10

    def contorno(ax, m, px, color, ls="-"):
        for c in find_contours(m.astype(float), 0.5):
            ax.plot((c[:, 1] + 0.5) * px, (c[:, 0] + 0.5) * px, color=color, lw=1.1, ls=ls)

    fig, ejes = plt.subplots(2, 3, figsize=(10.5, 7.6))
    ejes = ejes.ravel()
    ejes[0].imshow(tc, extent=ext)
    for g in lineas:
        ejes[0].plot(*a_pixeles(g), color="#d12fd1", lw=2.2)
    contorno(ejes[0], fuego20[v20], 20, "white")
    ejes[0].set_title("True Color 10 m, frente de EMS (magenta)\ny fuego a 20 m (blanco)", loc="left")
    brillo = PowerNorm(0.5, vmin=0, vmax=1.3)  # raíz: se ve el fondo y también el interior del fuego
    ejes[1].imshow(ps.vecino(b20["B12"])[v10], cmap="gray", norm=brillo, extent=ext)
    contorno(ejes[1], fuego20[v20], 20, NARANJA)
    ejes[1].set_title("B12 a 20 m (vecino) y su fuego", loc="left")
    for ax, (nombre, titulo) in zip(ejes[2:], PANELES):
        f, pan = ps.METODOS[nombre]
        xs = f(x, b10[pan], limpio20)
        fuego = ps.regla_fuego(xs["B12"], xs["B8A"], ps.vecino(sat), escala=2) & valido10
        ax.imshow(xs["B12"][v10], cmap="gray", norm=brillo, extent=ext)
        contorno(ax, fuego20[v20], 20, NARANJA, ls=":")
        contorno(ax, fuego[v10], 10, AZUL)
        ax.set_title(titulo, loc="left")
    for ax in ejes:
        ax.set_xlim(0, n * 10)
        ax.set_ylim(n * 10, 0)
        ax.set_xticks([0, 500, 1000, 1500])
        ax.set_yticks([0, 500, 1000, 1500])
        ax.tick_params(labelsize=7)
    fig.suptitle("24 jul 2026, 11:20 UTC (S2C). Naranja: fuego a 20 m; azul: fuego a 10 m con cada método. "
                 "B12 en raíz cuadrada, de 0 a 1,3. Ejes en m.", x=0.01, ha="left", fontsize=9, color=TINTA_2)
    fig.tight_layout()
    fig.savefig(SALIDA / "frente_pansharpening.jpg", dpi=130, pil_kwargs={"quality": 88})
    plt.close(fig)


def detalle_wald():
    """sCC de B12 lejos del fuego y en el fuego: cuánto del detalle inyectado es real."""
    w = json.loads((ps.AQUI / "resultados_pansharpening.json").read_text())["wald"]["metodos"]
    nombres = [n for n in w if n != "vecino"]
    y = np.arange(len(nombres))
    fig, ax = plt.subplots(figsize=(7, 3.6))
    ax.barh(y + 0.2, [w[n]["scc_limpio"]["B12"] for n in nombres], 0.38, color=AZUL, label="lejos del fuego")
    ax.barh(y - 0.2, [w[n]["scc_fuego"]["B12"] for n in nombres], 0.38, color=NARANJA, label="a ≤ 40 m del fuego")
    ax.set_yticks(y, nombres)
    ax.invert_yaxis()
    ax.axvline(w["bilineal"]["scc_limpio"]["B12"], color=MUTED, lw=0.8, ls="--")
    ax.set_xlim(0, 1)
    ax.set_xlabel("Correlación del detalle de B12 con el real (sCC), afinando de 40 a 20 m")
    ax.grid(axis="x", color=REJILLA, lw=0.6)
    ax.legend(loc="lower right")
    ax.set_title("Lo que el pansharpening añade a B12: real lejos del fuego, no en el fuego", loc="left")
    fig.tight_layout()
    fig.savefig(SALIDA / "detalle_wald.png", dpi=150)
    plt.close(fig)


def main():
    SALIDA.mkdir(exist_ok=True)
    frente(ps.leer())
    detalle_wald()


if __name__ == "__main__":
    main()
