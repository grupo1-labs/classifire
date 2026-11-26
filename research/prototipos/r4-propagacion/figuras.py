# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "scipy", "rasterio>=1.4", "pyproj", "matplotlib"]
# ///
"""Figuras de R04 a partir de resultados.json (calibrar.py) y de las capas de riesgo (riesgo.py).

Uso (desde la raíz del repo): uv run research/prototipos/r4-propagacion/figuras.py
Escribe research/prototipos/r4-propagacion/figuras/*.png.
"""

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.colors import BoundaryNorm, ListedColormap  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import calibrar as C  # noqa: E402

SALIDA = AQUI / "figuras"
# Paleta validada (skill dataviz): en los mapas, solo los tres primeros tonos categóricos (pasan todos contra todos)
AZUL, NARANJA, AGUA, AMARILLO, MAGENTA = "#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4"
TINTA, TINTA_2, GRIS, SUPERFICIE = "#0b0b0b", "#52514e", "#c9c8c2", "#fcfcfb"
RAMPA = ["#0d366b", "#184f95", "#256abf", "#3987e5", "#86b6ef"]  # azul ordinal: oscuro = antes / más
plt.rcParams.update({"font.size": 9, "axes.edgecolor": GRIS, "axes.labelcolor": TINTA_2, "xtick.color": TINTA_2,
                     "ytick.color": TINTA_2, "figure.facecolor": SUPERFICIE, "axes.facecolor": SUPERFICIE})
ETIQUETA_MODO = {"fuego": "siembra: fuego S2", "perimetro": "siembra: perímetro"}


def sombreado(z, res):
    gy, gx = np.gradient(z, res)
    pend, orient = np.arctan(np.hypot(gx, gy)), np.arctan2(-gx, gy)
    az, alt = np.radians(315), np.radians(45)
    return np.clip(np.sin(alt) * np.cos(pend) + np.cos(alt) * np.sin(pend) * np.cos(az - orient), 0, 1)


def recuadro(mascara, margen=12):
    f, c = np.flatnonzero(mascara.any(1)), np.flatnonzero(mascara.any(0))
    return slice(max(f[0] - margen, 0), f[-1] + margen), slice(max(c[0] - margen, 0), c[-1] + margen)


def limpio(ax):
    ax.set_xticks([])
    ax.set_yticks([])
    for s in ax.spines.values():
        s.set_color(GRIS)


def figura_variantes(res):
    variantes = list(C.VARIANTES)
    filas = [f for f in res["forma"] if f["n_vecinos"] == 16 and f["waf"] == C.WAF]
    grupos = list(dict.fromkeys((f["intervalo"], f["modo"]) for f in filas))
    colores = [AZUL, NARANJA, AGUA, AMARILLO, MAGENTA]  # orden categórico fijo
    fig, ax = plt.subplots(figsize=(10, 3.8))
    ancho = 0.8 / len(variantes)
    for j, var in enumerate(variantes):
        js = [next((f["jaccard"] for f in filas if (f["intervalo"], f["modo"]) == g and f["variante"] == var),
                   np.nan) for g in grupos]
        ax.bar(np.arange(len(grupos)) + (j - (len(variantes) - 1) / 2) * ancho, js, ancho * 0.9, color=colores[j],
               label=var)
    ax.set_xticks(range(len(grupos)), [f"{i} jul\n{ETIQUETA_MODO[m]}" for i, m in grupos])
    ax.set_ylabel("Jaccard del área nueva\n(área igualada a la observada)")
    ax.grid(axis="y", color="#e6e5e0", linewidth=0.6)
    ax.set_axisbelow(True)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(ncol=5, frameon=False, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, 1.17))
    fig.tight_layout()
    fig.savefig(SALIDA / "variantes.png", dpi=130)
    plt.close(fig)


def figura_perfiles(res):
    """Jaccard y razón de áreas frente a k (modelo completo, siembra por defecto): ¿se identifica k?"""
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 3.4))
    colores = [AZUL, NARANJA, AGUA, AMARILLO]
    for iv, col in zip(C.INTERVALOS, colores):
        fs = [f for f in res["barrido"] if f["intervalo"] == iv["nombre"] and f["variante"] == "completo (MFE)"
              and f["modo"] == C.modo_por_defecto(iv) and f["n_vecinos"] == 16 and f["waf"] == C.WAF]
        k = [f["k"] for f in fs]
        a1.plot(k, [f["jaccard"] for f in fs], color=col, lw=2, label=f"{iv['nombre']} jul")
        a2.plot(k, [f["razon_area"] for f in fs], color=col, lw=2)
        p = next(p for p in res["pronostico"] if p["esquema"] == "dejando uno fuera" and p["intervalo"] == iv["nombre"]
                 and p["variante"] == "completo (MFE)")
        a1.plot([p["k"]], [p["jaccard"]], "o", ms=8, color=col, markeredgecolor=SUPERFICIE, markeredgewidth=2)
    for a, t in ((a1, "Jaccard del área nueva"), (a2, "área simulada / observada")):
        a.set_xscale("log")
        a.set_xlabel("factor de velocidad k")
        a.set_ylabel(t)
        a.grid(color="#e6e5e0", linewidth=0.6)
        a.spines[["top", "right"]].set_visible(False)
    a2.axhline(1, color=TINTA_2, lw=1, ls="--")
    a2.set_yscale("log")
    a1.legend(frameon=False, fontsize=8)
    a1.set_title("Puntos: k elegido dejando ese intervalo fuera", fontsize=8.5, color=TINTA_2)
    fig.tight_layout()
    fig.savefig(SALIDA / "perfiles_k.png", dpi=130)
    plt.close(fig)


def coma(x, n=2):
    return f"{x:.{n}f}".replace(".", ",")


def figura_intervalos(datos, res, riesgo):
    """Pronóstico de cada intervalo con k elegido sin mirarlo: en los días con fuego de S2, el protocolo de la app
    (k del otro día con fuego, riesgo.json); en los demás, dejando uno fuera."""
    sombra = sombreado(np.nan_to_num(datos.z, nan=np.nanmean(datos.z)), C.RES)
    app = {c["intervalo"]: c for c in riesgo["casos"]}
    fig, axs = plt.subplots(2, 2, figsize=(10, 7.6))
    for ax, iv in zip(axs.ravel(), C.INTERVALOS):
        if iv["nombre"] in app:
            c = app[iv["nombre"]]
            p, protocolo = dict(c["pronostico"], k=c["k"]), "k del otro día con fuego"
        else:
            p = next(p for p in res["pronostico"] if p["esquema"] == "dejando uno fuera"
                     and p["intervalo"] == iv["nombre"] and p["variante"] == "completo (MFE)")
            protocolo = "k dejando el intervalo fuera"
        datos.cache.clear()
        llegada, fin = C.simular(datos, iv, p["k"])
        valida = C.zona_valida(datos, iv)
        antes = datos.perim[iv["antes"]]
        obs = datos.perim[iv["despues"]] & ~antes & valida
        sim = (llegada <= fin) & ~antes & valida
        v = recuadro(datos.ems[f"{iv['despues']}/aoi"])
        ax.imshow(sombra[v], cmap="gray", vmin=-0.6, vmax=1.3)
        capa = np.zeros(antes.shape, int)
        capa[antes] = 1
        capa[obs & ~sim] = 2
        capa[sim & ~obs] = 3
        capa[obs & sim] = 4
        ax.imshow(np.ma.masked_equal(capa[v], 0), cmap=ListedColormap([GRIS, AZUL, NARANJA, AGUA]), vmin=1, vmax=4,
                  interpolation="nearest", alpha=0.9)
        ax.imshow(np.ma.masked_where(valida[v], np.ones(valida[v].shape)), cmap=ListedColormap(["white"]),
                  alpha=0.45)
        semillas, _ = C.siembra(datos, iv, C.modo_por_defecto(iv))
        fy, fx = np.nonzero(semillas[v])
        ax.scatter(fx, fy, s=0.4, c=TINTA, linewidths=0)
        horas = [h for h in (3, 6, 12, 18) if h * 60 < fin]
        cs = ax.contour(np.where(np.isfinite(llegada[v]), llegada[v] / 60, 99), levels=horas, colors=TINTA,
                        linewidths=0.6)
        ax.clabel(cs, fmt="%d h", fontsize=7)
        ax.set_title(f"{iv['nombre']} jul · {ETIQUETA_MODO[C.modo_por_defecto(iv)]} · {protocolo} ({coma(p['k'])})\n"
                     f"Jaccard {coma(p['jaccard'])} · área ×{coma(p['razon_area'])} · distancia media "
                     f"{coma(p['dist_media_m'] / 1000, 1)} km", fontsize=8.5, color=TINTA)
        limpio(ax)
    fig.legend(handles=[Patch(color=AGUA, label="acierto: simulado y observado"),
                        Patch(color=NARANJA, label="sobra: simulado, no observado"),
                        Patch(color=AZUL, label="falta: observado, no simulado"),
                        Patch(color=GRIS, label="ya quemado al empezar")],
               loc="lower center", ncol=4, frameon=False, fontsize=8)
    fig.suptitle("Reconstrucción a ~24 h con k de otros intervalos, frente a EMS.\n"
                 "Líneas: horas desde la delineación inicial. Puntos negros: semillas. "
                 "Velado: fuera de la zona válida.", fontsize=9, color=TINTA)
    fig.tight_layout(rect=(0, 0.04, 1, 0.94))
    fig.savefig(SALIDA / "intervalos.png", dpi=130)
    plt.close(fig)


def figura_riesgo(datos, nombre="24-25", carpeta_capas=None):
    ruta = (C.D if carpeta_capas is None else Path(carpeta_capas)) / f"riesgo_{nombre}.npz"
    if not ruta.exists():
        return
    r = np.load(ruta)
    sombra = sombreado(np.nan_to_num(datos.z, nan=np.nanmean(datos.z)), C.RES)
    v = recuadro(r["zona"] | r["antes"], margen=8)
    fig, axs = plt.subplots(1, 3, figsize=(13.5, 3.7))
    capas = [  # en las tres, más oscuro = más urgente
        ("Tiempo de llegada (h)", np.where(np.isfinite(r["llegada_h"]), r["llegada_h"], np.nan),
         [0, 3, 6, 12, 18, 24], RAMPA, ["0–3", "3–6", "6–12", "12–18", "18–24"]),
        ("Probabilidad de alcance hasta la delineación siguiente", r["p_siguiente"],
         [0.01, 0.2, 0.4, 0.6, 0.8, 1.0001], RAMPA[::-1], ["<20 %", "20–40 %", "40–60 %", "60–80 %", ">80 %"]),
        ("Longitud de llama de cabeza a la llegada (m)", r["llama_m"], [0, 1.2, 2.4, 3.4, 99],
         [RAMPA[4], RAMPA[3], RAMPA[1], RAMPA[0]],
         ["<1,2 (ataque directo)", "1,2–2,4 (medios mecánicos)", "2,4–3,4 (control difícil)", ">3,4 (sin control)"]),
    ]
    for ax, (titulo, a, cortes, cols, nombres) in zip(axs, capas):
        ax.imshow(sombra[v], cmap="gray", vmin=-0.6, vmax=1.3)
        ax.imshow(np.ma.masked_invalid(np.where(a > 0, a, np.nan))[v], cmap=ListedColormap(cols),
                  norm=BoundaryNorm(cortes, len(cols)), interpolation="nearest", alpha=0.85)
        ax.imshow(np.ma.masked_where(~r["antes"][v], np.ones(r["antes"][v].shape)), cmap=ListedColormap([GRIS]),
                  alpha=0.9)
        fuera = ~r["zona"][v] & ~r["antes"][v]  # fuera de la zona evaluada (AOI03 de EMS, sin humo, a ≤ 10 km)
        ax.imshow(np.ma.masked_where(~fuera, np.ones(fuera.shape)), cmap=ListedColormap(["white"]), alpha=0.55)
        ax.contour((r["observado"] | r["antes"])[v].astype(float), levels=[0.5], colors=[NARANJA], linewidths=1.2)
        ax.set_title(titulo, fontsize=9, color=TINTA)
        ax.legend(handles=[Patch(color=c, label=n) for c, n in zip(cols, nombres)], loc="upper center",
                  bbox_to_anchor=(0.5, -0.02), ncol=3 if len(nombres) > 4 else 2, fontsize=7, frameon=False)
        limpio(ax)
    fig.suptitle(f"Riesgo de expansión desde el fuego activo de Sentinel-2 ({nombre.replace('-', '→')} jul). "
                 "Gris: ya quemado; naranja: referencia de EMS al día siguiente; "
                 "velado: fuera de la zona evaluada.", fontsize=9, color=TINTA)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    fig.savefig(SALIDA / f"riesgo_{nombre}.png", dpi=130)
    plt.close(fig)


def main(carpeta_capas=None):
    SALIDA.mkdir(exist_ok=True)
    res = json.loads((AQUI / "resultados.json").read_text())
    datos = C.Datos()
    figura_variantes(res)
    figura_perfiles(res)
    figura_intervalos(datos, res, json.loads((AQUI / "riesgo.json").read_text()))
    for nombre in ("24-25", "26-27"):
        figura_riesgo(datos, nombre, carpeta_capas)


if __name__ == "__main__":
    main()
