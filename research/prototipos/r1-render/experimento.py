# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "rasterio>=1.4", "pillow>=10", "scipy"]
# ///
"""Experimento de R01: invierte los PNG de los casos de prueba y compara con bandas.tif.

Uso (desde la raíz del repo):
    uv run research/prototipos/r1-render/experimento.py data/external/casos/sierra-oeste-2026-07-24 ...

Por cada carpeta de casos mide, frente a la reflectancia de bandas.tif:
    - error por banda de la inversa de cada render (sesgo, MAE, RMSE, p99, % saturados);
    - NBR, regla de fuego activo del benchmark y una máscara de quemado: IoU y error de área;
    - la detección automática del render (render.detectar_render) en todos los casos.
Escribe un resumen en Markdown por la salida estándar y el detalle en resultados.json.
"""

import json
import sys
from pathlib import Path

import numpy as np
import rasterio
from PIL import Image
from scipy import ndimage

import render

TRUE_COLOR = ("B04", "B03", "B02")
SWIR = ("B12", "B8A", "B04")
# Render (True Color, SWIR) de los casos que se comparan píxel a píxel con las bandas
RENDERS_CASO = {"png-lineal": ("lineal", "lineal"), "jpg": ("lineal", "lineal"),
                "true-color-hoc": ("hoc", "lineal"), "true-color-cb-optimizado": ("cb_optimizado", "lineal"),
                "cb-por-defecto": ("cb_optimizado", "hcv"), "cb-por-defecto-jpg": ("cb_optimizado", "hcv")}
HA_POR_PX = 20 * 20 / 10000
NBR_QUEMADO = -0.25  # umbral de cicatriz del script de Pierre Markuse (deteccion-incendios.md)


def leer_bandas(ruta):
    with rasterio.open(ruta) as src:
        datos = {d: src.read(i) for i, d in enumerate(src.descriptions, 1)}
    validos = np.all([datos[b] > 0 for b in TRUE_COLOR + SWIR], axis=0)
    return {b: datos[b].astype("float64") / 10000 for b in datos if b != "SCL"}, validos


def leer_imagen(carpeta, nombre, forma=None):
    ruta = next(r for ext in ("png", "jpg", "tif") if (r := carpeta / f"{nombre}.{ext}").exists())
    if ruta.suffix == ".tif":
        with rasterio.open(ruta) as src:
            im = Image.fromarray(src.read().transpose(1, 2, 0))
    else:
        im = Image.open(ruta).convert("RGB")
    if forma and im.size != (forma[1], forma[0]):
        im = im.resize((forma[1], forma[0]), Image.BOX)
    return np.asarray(im)


def errores(estimada, verdad, saturados, validos):
    filas = {}
    for i in range(estimada.shape[-1]):
        e = (estimada[..., i] - verdad[..., i])[validos]
        e_ns = (estimada[..., i] - verdad[..., i])[validos & ~saturados]
        filas[i] = {"sesgo": e.mean() if e.size else None,
                    "mae": np.abs(e).mean() if e.size else None,
                    "rmse": np.sqrt((e ** 2).mean()) if e.size else None,
                    "p99": np.percentile(np.abs(e), 99) if e.size else None,
                    "mae_sin_saturados": np.abs(e_ns).mean() if e_ns.size else None,
                    "p99_sin_saturados": np.percentile(np.abs(e_ns), 99) if e_ns.size else None}
    filas["saturados_pct"] = 100 * saturados[validos].mean() if validos.any() else None
    return filas


def nbr(r8a, r12):
    r8a, r12 = np.asarray(r8a, dtype="float64"), np.asarray(r12, dtype="float64")
    denominador = r8a + r12
    validos = np.isfinite(r8a) & np.isfinite(r12) & (r8a >= 0) & (r12 >= 0) & (denominador > 0)
    return np.divide(r8a - r12, denominador, out=np.full_like(denominador, np.nan), where=validos)


def _cociente_fuego(r12, r8a):
    """Excluye negativos y no finitos; NIR cero conserva el límite positivo +∞."""
    r12, r8a = np.asarray(r12, dtype="float64"), np.asarray(r8a, dtype="float64")
    validos = np.isfinite(r12) & np.isfinite(r8a) & (r12 >= 0) & (r8a >= 0)
    cociente = np.full(validos.shape, np.inf)
    np.divide(r12, r8a, out=cociente, where=validos & (r8a > 0))
    cociente[~validos] = np.nan
    return cociente, validos


def regla_fuego(r12, r8a):
    """Regla del benchmark arXiv 2609.16199: semillas que crecen 2 pasos dentro de candidatos."""
    q, _ = _cociente_fuego(r12, r8a)
    semillas = (r12 >= 0.35) & (q >= 4)
    candidatos = (r12 >= 0.25) & (q >= 2)
    fuego = ndimage.binary_dilation(semillas, iterations=2, mask=candidatos) | semillas
    etiquetas, n = ndimage.label(fuego, structure=np.ones((3, 3)))
    tamanos = ndimage.sum(fuego, etiquetas, range(1, n + 1))
    return np.isin(etiquetas, 1 + np.flatnonzero(tamanos >= 2))


def comparar_mascaras(png, bandas, validos):
    png, bandas, validos = (np.asarray(mascara, dtype=bool) for mascara in (png, bandas, validos))
    png, bandas = png & validos, bandas & validos
    union = (png | bandas).sum()
    return {"px_bandas": int(bandas.sum()), "px_png": int(png.sum()),
            "ha_bandas": bandas.sum() * HA_POR_PX, "ha_png": png.sum() * HA_POR_PX,
            "iou": (png & bandas).sum() / union if union else None,
            "error_area_pct": 100 * (png.sum() - bandas.sum()) / bandas.sum() if bandas.sum() else None}


def experimento(carpeta_casos):
    escena = Path(json.loads((carpeta_casos / "png-lineal" / "caso.json").read_text())["escena"])
    refl, validos = leer_bandas(escena / "bandas.tif")
    verdad_tc = np.stack([refl[b] for b in TRUE_COLOR], axis=-1)
    verdad_sw = np.stack([refl[b] for b in SWIR], axis=-1)
    forma = validos.shape

    nbr_b = nbr(refl["B8A"], refl["B12"])
    fuego_b = regla_fuego(refl["B12"], refl["B8A"])
    res = {"escena": str(escena), "px_validos": int(validos.sum()), "casos": {}}
    # Control: las mismas reglas sobre bandas recortadas a 0,4, el techo del SWIR lineal x2,5.
    # Si dan lo mismo que el PNG, la pérdida se debe a la saturación y no a la cuantización.
    r12_techo, r8a_techo = np.minimum(refl["B12"], 0.4), np.minimum(refl["B8A"], 0.4)
    res["bandas_con_techo_0_4"] = {
        "fuego": comparar_mascaras(regla_fuego(r12_techo, r8a_techo), fuego_b, validos),
        "quemado": comparar_mascaras(nbr(r8a_techo, r12_techo) < NBR_QUEMADO, nbr_b < NBR_QUEMADO, validos),
    }

    for caso, (render_tc, render_swir) in RENDERS_CASO.items():
        tc = leer_imagen(carpeta_casos / caso, "true_color")
        sw = leer_imagen(carpeta_casos / caso, "swir")
        tc_est, tc_sat = render.RENDERS[render_tc][1](tc)
        sw_est, sw_sat = render.RENDERS[render_swir][1](sw)
        r12, r8a = sw_est[..., 0], sw_est[..., 1]
        nbr_p = nbr(r8a, r12)
        dif_nbr = (nbr_p - nbr_b)[validos & np.isfinite(nbr_p) & np.isfinite(nbr_b)]
        b04_validos = validos & ~tc_sat & ~sw_sat
        res["casos"][caso] = {
            "render": [render_tc, render_swir],
            "tc": errores(tc_est, verdad_tc, tc_sat, validos),
            "swir": errores(sw_est, verdad_sw, sw_sat, validos),
            # B04 está en los dos PNG: diferencia entre las dos estimaciones
            "b04_tc_vs_swir_mae": np.abs(tc_est[..., 0] - sw_est[..., 2])[b04_validos].mean() if b04_validos.any() else None,
            "nbr": {"sesgo": dif_nbr.mean() if dif_nbr.size else None,
                    "mae": np.abs(dif_nbr).mean() if dif_nbr.size else None,
                    "p99": np.percentile(np.abs(dif_nbr), 99) if dif_nbr.size else None},
            "fuego": comparar_mascaras(regla_fuego(r12, r8a), fuego_b, validos),
            "quemado": comparar_mascaras(nbr_p < NBR_QUEMADO, nbr_b < NBR_QUEMADO, validos),
            "b12_saturado_px": int(((sw[..., 0] == 255) & validos).sum()),
            "pct_255": {img: [100 * ((v[..., i] == 255) & validos).sum() / validos.sum()
                              if validos.any() else None for i in range(3)]
                        for img, v in (("tc", tc), ("swir", sw))},
        }

    res["deteccion"] = {}
    for carpeta in sorted(p for p in carpeta_casos.iterdir() if (p / "caso.json").exists()):
        if carpeta.name == "bandas":
            continue
        sw = leer_imagen(carpeta, "swir")
        tc = leer_imagen(carpeta, "true_color", forma=sw.shape[:2])
        detectado_tc, detectado_swir, detalle = render.detectar_render(tc, sw)
        caso_json = json.loads((carpeta / "caso.json").read_text())
        res["deteccion"][carpeta.name] = {"detectado": [detectado_tc, detectado_swir],
                                          "real": [caso_json.get("true_color", "lineal"), caso_json.get("swir", "lineal")],
                                          "mediana_tc": float(np.median(tc[tc.any(axis=-1)])) if tc.any() else None, **detalle}
    return res


def a_json(x):
    if isinstance(x, dict):
        return {str(k): a_json(v) for k, v in x.items()}
    if isinstance(x, (np.floating, float)):
        return round(float(x), 6) if np.isfinite(x) else None
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (list, tuple)):
        return [a_json(v) for v in x]
    return x


def escalones():
    """Δρ que separa dos niveles de 8 bits consecutivos, para un píxel gris de reflectancia ρ."""
    filas = {}
    for nombre, (directa, inversa) in render.RENDERS.items():
        filas[nombre] = {}
        for rho in (0.01, 0.02, 0.05, 0.1, 0.2, 0.3, 0.4, 0.6):
            v = float(directa(np.full((1, 3), rho))[0, 0]) * 255
            if v > 254.5:
                filas[nombre][rho] = None
                continue
            a, b = (inversa(np.full((1, 3), x))[0][0, 0] for x in (v - 0.5, v + 0.5))
            filas[nombre][rho] = b - a
    return filas


def imprimir(todos, tabla_escalones):
    def numero(valor, formato):
        return "—" if valor is None else format(valor, formato)

    print("## Escalón de cuantización Δρ por nivel de 8 bits (píxel gris)\n")
    rhos = list(next(iter(tabla_escalones.values())))
    print("| render | " + " | ".join(f"ρ={r}" for r in rhos) + " |")
    print("|---" * (len(rhos) + 1) + "|")
    for nombre, fila in tabla_escalones.items():
        print(f"| {nombre} | " + " | ".join("satura" if d is None else f"{d:.4f}" for d in fila.values()) + " |")
    for r in todos:
        print(f"\n## {r['escena']} ({r['px_validos']} px válidos)\n")
        print("| caso | banda | sesgo | MAE | RMSE | p99 | MAE sin sat. | % sat. |")
        print("|---|---|---|---|---|---|---|---|")
        for caso, c in r["casos"].items():
            for img, bandas in (("tc", TRUE_COLOR), ("swir", SWIR)):
                for i, b in enumerate(bandas):
                    e = c[img][str(i)]
                    celdas = [numero(e[clave], formato) for clave, formato in
                             (("sesgo", "+.4f"), ("mae", ".4f"), ("rmse", ".4f"),
                              ("p99", ".4f"), ("mae_sin_saturados", ".4f"))]
                    print(f"| {caso} | {img} {b} | " + " | ".join(celdas)
                          + f" | {numero(c[img]['saturados_pct'], '.2f')} |")
        print("\n| caso | NBR MAE | NBR p99 | fuego px bandas/png | fuego IoU | quemado ha bandas/png | quemado IoU | B12 = 255 px |")
        print("|---|---|---|---|---|---|---|---|")
        for caso, c in r["casos"].items():
            f, q = c["fuego"], c["quemado"]
            iou = lambda x: "—" if x is None else f"{x:.3f}"
            print(f"| {caso} | {numero(c['nbr']['mae'], '.4f')} | {numero(c['nbr']['p99'], '.4f')} | {f['px_bandas']}/{f['px_png']} | "
                  f"{iou(f['iou'])} | {q['ha_bandas']:.0f}/{q['ha_png']:.0f} | {iou(q['iou'])} | {c['b12_saturado_px']} |")
        t = r["bandas_con_techo_0_4"]
        print(f"\nControl, bandas con techo 0,4: fuego {t['fuego']['px_bandas']}/{t['fuego']['px_png']} px, "
              f"IoU {t['fuego']['iou']}; quemado IoU {t['quemado']['iou']}")
        print("\n| caso | % píxeles = 255 (TC R,G,B / SWIR R,G,B) |")
        print("|---|---|")
        for caso, c in r["casos"].items():
            print(f"| {caso} | " + " / ".join(", ".join(numero(x, ".2f") for x in c["pct_255"][img]) for img in ("tc", "swir")) + " |")
        print("\n| caso | detectado TC / SWIR | residuos B04 (lineal, hoc, cb) | pico 255 TC / SWIR | mediana TC | real |")
        print("|---|---|---|---|---|---|")
        for caso, d in r["deteccion"].items():
            rod = lambda x: "—" if x is None else f"{x:.3f}"
            print(f"| {caso} | {' / '.join(d['detectado'])} | " + ", ".join(numero(v, ".4f") for v in d["residuos"].values())
                  + f" | {rod(d['picos_255']['tc'])} / {rod(d['picos_255']['swir'])} | {numero(d['mediana_tc'], '.0f')} | "
                  + " / ".join(d["real"]) + " |")


def main():
    todos = [a_json(experimento(Path(c))) for c in sys.argv[1:]]
    tabla = a_json(escalones())
    (Path(__file__).parent / "resultados.json").write_text(
        json.dumps({"escalones": tabla, "escenas": todos}, indent=1, ensure_ascii=False))
    imprimir(todos, tabla)


if __name__ == "__main__":
    main()
