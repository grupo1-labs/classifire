# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "scipy", "rasterio>=1.4", "pillow>=10", "matplotlib"]
# ///
"""Figuras de R03 en figuras/: ventana de Dozier, mapa de un frente, contrastes, escenario 1 y FRP externa.

Uso (desde la raíz del repo, con los datos de analisis.py):
    uv run research/prototipos/r3-intensidad/figuras.py        # ~1 min
"""

import matplotlib
import numpy as np
from scipy import ndimage as ndi
from scipy.stats import spearmanr

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import ListedColormap, LogNorm  # noqa: E402

import analisis as an  # noqa: E402
import render  # noqa: E402  (de r1-render, que analisis añade al path)

SALIDA = an.AQUI / "figuras"
SUPERFICIE, TINTA, TINTA_2, MUTED, REJILLA = "#fcfcfb", "#0b0b0b", "#52514e", "#898781", "#e1e0d9"
AZUL, NARANJA, AGUA = "#2a78d6", "#eb6834", "#1baf7a"  # paleta categórica validada (3 primeros huecos)
plt.rcParams.update({
    "figure.facecolor": SUPERFICIE, "axes.facecolor": SUPERFICIE, "savefig.facecolor": SUPERFICIE,
    "text.color": TINTA, "axes.labelcolor": TINTA_2, "xtick.color": MUTED, "ytick.color": MUTED,
    "axes.edgecolor": "#c3c2b7", "axes.grid": True, "grid.color": REJILLA, "grid.linewidth": 0.6,
    "axes.spines.top": False, "axes.spines.right": False, "font.size": 9, "axes.titlesize": 10,
    "axes.titleweight": "bold", "legend.frameon": False,
})
MW = 1e-6


def ventana(c, nombre):
    """Dónde puede medir Dozier: entre la fracción que B11 empieza a ver y la que satura B12."""
    tab = c["tab"]
    t, p_min, p_max = tab["T"], c["p_min"], c["p_max"]
    sel = (t >= 600) & (t <= 1800)
    fig, ax = plt.subplots(figsize=(7, 4.2))
    ax.fill_between(t[sel], p_min[sel], p_max[sel], where=p_max[sel] > p_min[sel], color="#cde2fb", lw=0)
    ax.plot(t[sel], p_max[sel], color=TINTA, lw=2)
    ax.plot(t[sel], p_min[sel], color=TINTA_2, lw=2, ls="--")
    doz = (c["cat"] == 1) & np.isfinite(c["T"])
    ax.scatter(c["T"][doz], c["p"][doz], s=4, color=AZUL, alpha=0.35, lw=0)
    ax.set_yscale("log")
    ax.set_ylim(1e-4, 0.3)
    ax.set_xlim(600, 1800)
    ax.set_xlabel("Temperatura del fuego (K)")
    ax.set_ylabel("Fracción del píxel que arde")
    ax.text(1450, 0.06, "B12 satura:\nsolo cotas", color=TINTA, ha="center", fontsize=9)
    ax.text(640, 2.6e-4, "B11 no ve la emisión:\nsolo B12, T sin medir", color=TINTA_2, fontsize=9)
    ax.text(1440, 4.6e-4, "Dozier mide T y p", color=AZUL, fontsize=9, fontweight="bold",
            bbox={"facecolor": "#cde2fb", "edgecolor": "none", "alpha": 0.9, "pad": 1})
    ax.annotate("cada punto, un píxel medido", xy=(960, 7e-3), xytext=(1010, 3.2e-2), color=AZUL, fontsize=8.5,
                arrowprops={"arrowstyle": "-", "color": AZUL, "lw": 0.8})
    ax.text(605, 1.15e-4, "Curvas con el ruido de fondo mediano; cada píxel usa el suyo.", color=MUTED, fontsize=7.5)
    ax.set_title(f"Ventana de la inversión bibanda en Sentinel-2 ({nombre})", loc="left")
    fig.tight_layout()
    fig.savefig(SALIDA / "ventana_dozier.png", dpi=160)
    plt.close(fig)


def recorte_del_grupo_mayor(c, lado=300):
    grupos, n = ndi.label(ndi.binary_dilation(c["fuego"], iterations=3), np.ones((3, 3)))
    sumas = ndi.sum(np.nan_to_num(c["frp_est"]), grupos, np.arange(1, n + 1))
    f, col = (int(v) for v in ndi.center_of_mass(grupos == 1 + int(np.argmax(sumas))))
    alto, ancho = c["fuego"].shape
    f0, c0 = np.clip(f - lado // 2, 0, alto - lado), np.clip(col - lado // 2, 0, ancho - lado)
    return slice(f0, f0 + lado), slice(c0, c0 + lado)


def mapa(c, nombre):
    """Un frente del 26 jul: SWIR por defecto, qué se puede medir y FRP por píxel."""
    sl = recorte_del_grupo_mayor(c)
    boa = c["d"]["boa"]
    swir = render.hcv(np.dstack([boa["B12"][sl], boa["B8A"][sl], boa["B04"][sl]]))
    gris = np.dstack([swir.mean(-1) * 0.8 + 0.1] * 3)
    cat = c["cat"][sl]
    grupo = np.full(cat.shape, np.nan)
    grupo[cat == 1] = 0
    grupo[np.isin(cat, (2, 3, 5))] = 1
    grupo[cat == 4] = 2
    fig, axes = plt.subplots(1, 3, figsize=(12, 4.3))
    axes[0].imshow(swir)
    axes[0].set_title("SWIR por defecto (B12-B8A-B4)", loc="left")
    axes[0].plot([15, 65], [285, 285], color="white", lw=3)
    axes[0].text(40, 278, "1 km", color="white", ha="center", fontsize=8)
    axes[1].imshow(gris)
    axes[1].imshow(grupo, cmap=ListedColormap([AZUL, NARANJA, AGUA]), vmin=-0.5, vmax=2.5, interpolation="nearest")
    for color, texto in ((AZUL, "Dozier: T y p medidas"), (NARANJA, "B11 o B12 saturados: cotas"),
                         (AGUA, "solo B12: T sin medir")):
        axes[1].plot([], [], "s", color=color, label=texto)
    axes[1].legend(loc="lower left", fontsize=7.5, framealpha=0.85, frameon=True, facecolor=SUPERFICIE, edgecolor="none")
    axes[1].set_title("Qué se puede medir en cada píxel", loc="left")
    axes[2].imshow(gris)
    frp = c["frp_est"][sl] * MW
    im = axes[2].imshow(np.where(frp > 0, frp, np.nan), cmap="Oranges", norm=LogNorm(0.005, 1), interpolation="nearest")
    cb = fig.colorbar(im, ax=axes[2], fraction=0.046, pad=0.02)
    cb.set_label("FRP por píxel de 20 m (MW)")
    axes[2].set_title(f"Potencia radiativa (total {np.nansum(frp):.0f} MW)", loc="left")
    for ax in axes:
        ax.set_xticks([])
        ax.set_yticks([])
        ax.grid(False)
    fig.suptitle(f"Un frente del {nombre} (recorte de 6 × 6 km)", x=0.01, ha="left", fontweight="bold")
    fig.tight_layout()
    fig.savefig(SALIDA / "mapa_frente.jpg", dpi=130, pil_kwargs={"quality": 88})
    plt.close(fig)


def contrastes(c_a, sumas):
    """L2A frente a L1C (píxeles de Dozier) y S2B frente a S2A (grupos de fuego a 10 min)."""
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.2))
    doz = (c_a["cat"] == 1) & np.isfinite(c_a["frp_est"]) & np.isfinite(c_a["frp_l2a"])
    x, y = c_a["frp_est"][doz] * MW, c_a["frp_l2a"][doz] * MW
    ax = axes[0]
    ax.scatter(x, y, s=4, color=AZUL, alpha=0.35, lw=0)
    lim = (3e-3, 2)
    ax.plot(lim, lim, color=TINTA_2, lw=1, ls="--")
    ax.set(xscale="log", yscale="log", xlim=lim, ylim=lim, xlabel="FRP con L1C (MW)", ylabel="FRP con L2A (MW)")
    ax.set_title(f"L2A frente a L1C, 26 jul S2A (mediana ×{np.median(y / x):.2f})", loc="left")
    ax = axes[1]
    ok = (sumas["S2B"] > 0.5) & (sumas["S2A"] > 0.5)
    ax.scatter(sumas["S2B"][ok], sumas["S2A"][ok], s=14, color=AZUL, alpha=0.7, lw=0)
    lim = (0.3, 400)
    ax.plot(lim, lim, color=TINTA_2, lw=1, ls="--")
    rho = spearmanr(sumas["S2B"][ok], sumas["S2A"][ok])[0]
    ax.set(xscale="log", yscale="log", xlim=lim, ylim=lim, xlabel="S2B, 11:10 UTC (MW)", ylabel="S2A, 11:20 UTC (MW)")
    ax.set_title(f"FRP por grupo de fuego, 26 jul (Spearman {rho:.2f})", loc="left")
    fig.tight_layout()
    fig.savefig(SALIDA / "contrastes.png", dpi=160)
    plt.close(fig)


def escenario_1(capas_por_escena):
    """Clases de intensidad del PNG frente a la FRP del L1C: por píxel y por grupo."""
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.2))
    colores = {"2026-07-24_S2C": AZUL, "2026-07-26_S2A": NARANJA}
    for i, (escena, c) in enumerate(capas_por_escena.items()):
        r12, r8a, sat255, valido, _ = an.png_por_defecto(c)
        fuego = an.regla_fuego_con_saturados(r12, r8a, sat255) & valido
        ref = c["frp_est"] * MW
        clase = np.select([fuego & (r12 < an.HCV_LINEAL), fuego & ~sat255, fuego & sat255], [1, 2, 3], 0)
        datos = [ref[(clase == k) & np.isfinite(ref)] for k in (1, 2, 3)]
        pos = np.arange(3) + (i - 0.5) * 0.3
        bp = axes[0].boxplot(datos, positions=pos, widths=0.25, whis=(5, 95), showfliers=False, patch_artist=True,
                             medianprops={"color": TINTA, "lw": 1.5})
        for caja in bp["boxes"]:
            caja.set(facecolor=colores[escena], alpha=0.6, edgecolor=colores[escena])
        axes[0].plot([], [], "s", color=colores[escena], alpha=0.6, label=escena.replace("_", " "))
        grupos, n = ndi.label(fuego, np.ones((3, 3)))
        idx = np.arange(1, n + 1)
        n_255 = ndi.sum(fuego & sat255, grupos, idx)
        frp_g = ndi.sum(np.nan_to_num(ref) * fuego, grupos, idx)
        g = (ndi.sum(fuego, grupos, idx) >= 3) & (n_255 > 0) & (frp_g > 0)
        rho = spearmanr(n_255[g], frp_g[g])[0]
        axes[1].scatter(n_255[g], frp_g[g], s=12, color=colores[escena], alpha=0.7, lw=0,
                        label=f"{escena.replace('_', ' ')} (Spearman {rho:.2f})")
    axes[0].set(yscale="log", xticks=range(3), xticklabels=["baja\nρ12 < 0,37", "media\n0,37–0,79", "alta\n255 (≥ 0,79)"],
                ylabel="FRP por píxel de 20 m (MW)")
    axes[0].set_title("Clase del PNG frente a la FRP medida", loc="left")
    axes[0].legend(loc="upper left")
    axes[1].set(xscale="log", yscale="log", xlabel="Píxeles en 255 del grupo (PNG)", ylabel="FRP del grupo (MW)")
    axes[1].set_title("Por grupo de fuego", loc="left")
    axes[1].legend(loc="upper left")
    fig.tight_layout()
    fig.savefig(SALIDA / "escenario_1.png", dpi=160)
    plt.close(fig)


def externo(capas_por_escena):
    """Sentinel-2 frente a SLSTR (MWIR, 1 km) en celdas de 3 km: valor absoluto y orden."""
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.2))
    colores = {"2026-07-24_S2C": AZUL, "2026-07-26_S2A": NARANJA}
    for escena, c in capas_por_escena.items():
        _, celdas = an.contraste_externo(c, escena)
        fuente = next(k for k in celdas if k.startswith("SLSTR"))
        x = celdas[fuente]
        ok = (x["externa"] > 0) & (x["estimada"] > 0)
        nombre = f"{escena[:10]} ({fuente}, {x['externa'].sum() / 1000:.1f} GW)"
        axes[0].scatter(x["externa"][ok], x["estimada"][ok], s=16, color=colores[escena], alpha=0.75, lw=0, label=nombre)
        ok255 = (x["externa"] > 0) & (x["n_255"] > 0)
        rho = spearmanr(x["externa"], x["n_255"])[0]
        axes[1].scatter(x["externa"][ok255], x["n_255"][ok255], s=16, color=colores[escena], alpha=0.75, lw=0,
                        label=f"{escena[:10]} (Spearman {rho:.2f})")
    lim = (5, 5000)
    axes[0].plot(lim, lim, color=TINTA_2, lw=1, ls="--")
    axes[0].text(1500, 2600, "1:1", color=TINTA_2, fontsize=8)
    axes[0].set(xscale="log", yscale="log", xlim=lim, ylim=lim, xlabel="FRP de SLSTR en la celda (MW)",
                ylabel="FRP estimada con Sentinel-2 (MW)")
    axes[0].set_title("Valor absoluto: Sentinel-2 ve menos", loc="left")
    axes[0].legend(loc="upper left", fontsize=8)
    axes[1].set(xscale="log", yscale="log", xlim=lim, xlabel="FRP de SLSTR en la celda (MW)",
                ylabel="Píxeles en 255 del PNG en la celda")
    axes[1].set_title("Orden: el PNG lo conserva", loc="left")
    axes[1].legend(loc="upper left", fontsize=8)
    fig.suptitle("Celdas de 3 km frente a Sentinel-3 SLSTR (24 jul 10:56 y 26 jul 10:43 UTC)", x=0.01, ha="left",
                 fontweight="bold")
    fig.tight_layout()
    fig.savefig(SALIDA / "externo.png", dpi=160)
    plt.close(fig)


def main():
    SALIDA.mkdir(exist_ok=True)
    rng = np.random.default_rng(42)
    capas = {e: an.analizar(e, rng)[1] for e in ("2026-07-24_S2C", "2026-07-26_S2B", "2026-07-26_S2A")}
    ventana(capas["2026-07-26_S2A"], "26 jul, S2A")
    mapa(capas["2026-07-26_S2A"], "26 jul (S2A, 11:20 UTC)")
    _, sumas = an.comparar_pasadas(capas["2026-07-26_S2B"], capas["2026-07-26_S2A"])
    contrastes(capas["2026-07-26_S2A"], sumas)
    escenario_1({e: capas[e] for e in ("2026-07-24_S2C", "2026-07-26_S2A")})
    externo({e: capas[e] for e in ("2026-07-24_S2C", "2026-07-26_S2A")})


if __name__ == "__main__":
    main()
