# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "scipy", "rasterio>=1.4", "pillow>=10"]
# ///
"""R08 paso 1: cuánta radiancia de la llama ve B08 (10 m) frente al sol que refleja el suelo.

Física de R03 (planck, radiancia_banda): una fracción p del píxel ardiendo a T suma
    ΔL = τ↑ · p · B_banda(T)
al sol reflejado L_sol = ρ · E0·U·cos θs / π. Se compara en reflectancia aparente,
Δρ = ΔL / (E0·U·cos θs / π), con el ρ y la textura (σ local de los vecinos limpios) medidos
en los píxeles de fuego del 24 jul (regla de R01 sobre L2A a 20 m, con los saturados de B12 del L1C).

La textura de B08 y B04 se mide a 10 m nativos (b10m.tif de descargar_10m.py, en la ventana del fuego):
en bandas.tif esas bandas son medias de 2×2, que suavizan la textura. La de B8A, a 20 m.

Uso (desde la raíz del repo, tras srf.py y descargar_10m.py):
    uv run research/prototipos/r8-superresolucion/planck_b08.py   # ~30 s
Escribe planck_b08.json junto a este archivo.
"""

import json
import sys
from pathlib import Path

import numpy as np
import rasterio
from rasterio.windows import from_bounds
from scipy import ndimage as ndi

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent / "r3-intensidad"))
sys.path.insert(0, str(AQUI.parent / "r1-render"))
import intensidad as it  # noqa: E402
from diagnostico import regla_fuego_con_saturados  # noqa: E402

ESCENA = "2026-07-24_S2C"
L2A = Path("data/external/sentinel2/sierra-oeste-2026") / ESCENA
L1C = Path("data/external/sentinel2-l1c/sierra-oeste-2026") / ESCENA
D10 = Path("data/external/sentinel2-10m/sierra-oeste-2026") / ESCENA
T = np.array([1000.0, 1100.0, 1200.0, 1300.0])
P = np.array([0.001, 0.003, 0.01, 0.03, 0.1, 0.3, 1.0])
BANDAS = ("B08", "B04", "B8A")  # B08 es la pregunta; B04 es la única de 10 m del escenario 1; B8A, contraste con R03
DE_10M = ("B08", "B04")
TAU = 0.9  # τ↑ supuesta en el VNIR (R03 midió 0,90–0,95 en el SWIR); pesa poco frente a T
K_SIGMA = 3.0
# Requisito de ESA para S2C (Lref, SNR en Lref; tabla 4 de sentiwiki "S2 Mission"). No es el ruido medido aquí.
SNR_REQ = {"B08": (103.0, 174.0), "B04": (108.0, 175.0), "B8A": (52.39, 117.0)}
# Llama efectiva por píxel de 20 m medida por R03 el 24 jul (mediana 0,95 m²; P95 del 1–2 %)
P20_R03 = {"mediana": 0.95 / 400, "P95 bajo": 0.01, "P95 alto": 0.02}
T_R03 = {"P50": 1073.0, "P75": 1272.0}  # T de Dozier del 24 jul (R03)
NO_LIMPIO_SCL = (0, 1, 6, 8, 9, 10, 11)  # sin dato, saturado, agua, nubes, cirro, nieve


def cuantiles(x):
    return {k: float(np.nanpercentile(x, n)) for k, n in (("P10", 10), ("P50", 50), ("P90", 90))}


def estadisticas(capas, fuego, limpio, **opciones_fondo):
    media, sd, _ = it.fondo(capas, limpio, **opciones_fondo)
    return {b: {"n_fuego": int(fuego.sum()), "n_con_fondo": int(np.isfinite(sd[b][fuego]).sum()),
                "rho_fuego": cuantiles(capas[b][fuego]), "rho_fondo": cuantiles(media[b][fuego]),
                "sigma_fondo": cuantiles(sd[b][fuego])} for b in capas}


def medir():
    """ρ y textura en los píxeles de fuego: a 20 m en toda la escena; B08 y B04 también a 10 m nativos."""
    with rasterio.open(L2A / "bandas.tif") as s:
        d = {n: s.read(i) for i, n in enumerate(s.descriptions, 1)}
        t20 = s.transform
    with rasterio.open(L1C / "saturados.tif") as s:
        sat12 = s.read(s.descriptions.index("B12") + 1).astype(bool)
    scl = d.pop("SCL")
    r = {n: v.astype(np.float32) / 1e4 for n, v in d.items()}
    fuego = regla_fuego_con_saturados(r["B12"], r["B8A"], sat12) & (scl > 0)
    limpio = ~ndi.binary_dilation(fuego, iterations=2) & ~np.isin(scl, NO_LIMPIO_SCL)
    f, c = np.nonzero(fuego)
    v = np.s_[max(f.min() - 40, 0):f.max() + 40, max(c.min() - 40, 0):c.max() + 40]
    a20 = estadisticas({b: r[b][v] for b in BANDAS}, fuego[v], limpio[v])

    with rasterio.open(D10 / "b10m.tif") as s:
        b10 = {n: s.read(i).astype(np.float32) / 1e4 for i, n in enumerate(s.descriptions, 1) if n in DE_10M}
        w = from_bounds(*s.bounds, transform=t20).round_offsets().round_lengths()
    v20 = np.s_[w.row_off:w.row_off + w.height, w.col_off:w.col_off + w.width]
    sube = lambda m: np.repeat(np.repeat(m[v20], 2, axis=0), 2, axis=1)  # noqa: E731
    fuego10, limpio10 = sube(fuego), sube(limpio) & np.all([x > 0 for x in b10.values()], axis=0)
    # Ventanas de 130–610 m y mínimos de limpios como los de R03 a 20 m (×4 píxeles por la misma superficie)
    a10 = estadisticas(b10, fuego10, limpio10, tamanos=(13, 21, 31, 41, 61), n_min=32)
    return int(fuego.sum()), int(fuego10.sum()), a20, a10


def fisica(md, banda, rho, sigma):
    k = it.factor_radiancia(md, banda)
    drho = TAU * it.radiancia_banda(T, md["bandas"][banda]) / k  # Δρ con todo el píxel ardiendo
    sigma_instr = SNR_REQ[banda][0] / SNR_REQ[banda][1] / k
    return {
        "k_W_m2_sr_um": float(k),
        "rho_fondo": rho, "sigma_textura": sigma,
        "drho_p1": dict(zip(map(int, T), drho.tolist())),
        "llama_entre_sol": {int(t): dict(zip(P.tolist(), (dr * P / rho).tolist())) for t, dr in zip(T, drho)},
        "p_llama_igual_sol": dict(zip(map(int, T), (rho / drho).tolist())),
        "p_min_3sigma_textura": dict(zip(map(int, T), (K_SIGMA * sigma / drho).tolist())),
        "sigma_instr_rho": float(sigma_instr),
        "p_min_3sigma_instr": dict(zip(map(int, T), (K_SIGMA * sigma_instr / drho).tolist())),
    }


def main():
    md = json.loads((AQUI / f"srf_{ESCENA}.json").read_text())
    n20, n10, a20, a10 = medir()
    res = {"escena": ESCENA, "tau_supuesta": TAU, "n_pixeles_fuego_20m": n20, "n_pixeles_fuego_10m_ventana": n10,
           "medido_20m": a20, "medido_10m": a10, "bandas": {}}
    for b in BANDAS:
        m = a10[b] if b in a10 else a20[b]
        res["bandas"][b] = fisica(md, b, m["rho_fondo"]["P50"], m["sigma_fondo"]["P50"])

    # La llama que R03 midió a 20 m, llevada a 10 m: toda en un subpíxel (p10 = 4·p20) o repartida (p10 = p20)
    lb08 = lambda t: TAU * it.radiancia_banda(t, md["bandas"]["B08"]) / it.factor_radiancia(md, "B08")  # noqa: E731
    s08 = a10["B08"]["sigma_fondo"]["P50"]
    res["r03_a_10m"] = {f"{kp} · T {kt}": {"p20": p20, "drho08_concentrada": float(4 * p20 * lb08(t)),
                                          "drho08_repartida": float(p20 * lb08(t)),
                                          "sigmas_concentrada": float(4 * p20 * lb08(t) / s08)}
                        for kp, p20 in P20_R03.items() for kt, t in T_R03.items()}

    # Comprobaciones: R03 da Δρ ≈ 0,001 en B8A con un 1 % a 1000 K (S2A, τ = 1); y Δρ crece con T
    dr8a = res["bandas"]["B8A"]["drho_p1"][1000] / TAU * 0.01
    assert 0.0003 < dr8a < 0.0015, dr8a
    for b in BANDAS:
        assert np.all(np.diff(list(res["bandas"][b]["drho_p1"].values())) > 0)

    (AQUI / "planck_b08.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print(json.dumps({k: v for k, v in res.items() if k != "bandas"}, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
