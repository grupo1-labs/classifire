"""R28: barrido del radio de la condición del humo para la semilla del 255 en lineal (`lin20`, `png-lineal`).

Por escena (R16 y Sierra Oeste, día del incendio y control; trampas de R22, julio y agosto), sin escala y con
20 m, mide el recall de las llamas de EMS a 40 m, el fuego lejos de EMS y, en las trampas, todo el fuego, si los
trozos nuevos necesitan humo de F1 a R km o menos. El «fuego inventado» son los px de los trozos sin ningún
píxel que emita en la reflectancia medida de la escena (ρ12 ≥ 1,4·ρ11, la prueba E3 de F1): el árbitro de lo que
no es fuego, dentro o fuera de EMS. El radio va en metros de verdad (20 m/px): es la pregunta
física, cuánto se aleja la pluma detectada de su llama; cómo pasarlo a píxeles sin escala es otra cosa.

Uso, desde backend/:  uv run python ../research/prototipos/r28-fuego/radio.py [tope]
"""

import json
import sys
from pathlib import Path

import numpy as np
from scipy import ndimage as ndi

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import medir_fuego as m  # noqa: E402
from incendios import INCENDIOS, casos  # noqa: E402
from wildfire.inputs import InputFile, load  # noqa: E402

RADIOS_KM = (0, 1.5, 3, 5, 8, 12, None)  # 0: el detector de hoy
TOPE = float(sys.argv[1]) if len(sys.argv) > 1 else 0.20


def por_radio(carpeta, f, dia, escala):
    scene = load([InputFile(p.name, p.read_bytes()) for p in m.archivos(carpeta)], escala)
    with m.variante(TOPE):
        nuevo, _ = m.detectar_fuego(scene)
    base, _ = m.detectar_fuego(scene)
    humo, _ = m.humo_y_radio(scene)
    T, crs, shape = m.r09_ref.case_grid(carpeta)
    if f is None:
        lejos = np.ones(shape, bool)
    elif "escenas_dir" in f:
        lejos = m.ems_so.far_from_ems(T, str(crs), shape)
    else:
        lejos = m.lejos_r16(f, T, crs, shape)
    t = m.r09_ref.ems_ground_truth(carpeta, f["productos"], scene.valid) if (f and dia == "evento") else None
    caso = json.loads((carpeta / "caso.json").read_text())
    import rasterio
    with rasterio.open(m.REPO / caso["escena"] / "bandas.tif") as src:
        b11, b12 = src.read(6).astype(np.float32), src.read(7).astype(np.float32)
    emite = (b12 >= 1.4 * b11) & (b12 > 0)
    lab, n = ndi.label(nuevo, m.OCHO)
    con_emision = np.bincount(lab[emite & nuevo], minlength=n + 1) > 0
    viejo = np.bincount(lab[base & nuevo], minlength=n + 1) > 0
    d = ndi.distance_transform_edt(~humo) * 20.0 if humo.any() else np.full(shape, np.inf)
    dist = ndi.minimum(d, lab, np.arange(1, n + 1)) if n else np.array([])
    out = {}
    for r in RADIOS_KM:
        keep = viejo.copy()
        if n and humo.any() and r != 0:  # sin humo en la escena no entra ningún trozo nuevo
            keep[1:] |= np.asarray(dist) <= (r * 1000 if r else np.inf)
        keep[0] = False
        fire = keep[lab]
        if r == 0:  # el de hoy, tal cual (sus trozos pueden ser más pequeños que los del fuego nuevo)
            fire = base
            lb, nb = ndi.label(base, m.OCHO)
            em = np.bincount(lb[emite & base], minlength=nb + 1) > 0
            inventado = ~em[lb] & base
        else:
            inventado = fire & ~con_emision[lab]
        fila = dict(fuego_px=int(fire.sum()), lejos_px=int((fire & lejos).sum()), inventado_px=int(inventado.sum()))
        if t is not None and len(t["flames_px"]):
            fl = m.r09_ref.hotspot_metrics(fire, t, radii=(40,))
            fila["halladas"], fila["llamas"] = round(fl[40]["recall"] * fl["n_ref"]), fl["n_ref"]
        out[str(r)] = fila
    return out


def main():
    res = []
    for f in INCENDIOS:
        m.apuntar_ems(f)
        for dia in ("evento", "control"):
            for escala in (None, 20.0):
                r = por_radio(casos(f, dia) / "png-lineal", f, dia, escala)
                res.append(dict(grupo="so" if "escenas_dir" in f else "r16", sitio=f["id"], dia=dia, escala=escala, r=r))
                print(f["id"], dia, escala, {k: (v.get("halladas"), v["lejos_px"]) for k, v in r.items()}, flush=True)
    for conjunto, dia in (("casos", "agosto"), ("casos-julio", "julio")):
        for sitio in sorted(x.name for x in (m.R22 / conjunto).iterdir()):
            for escala in (None, 20.0):
                r = por_radio(m.R22 / conjunto / sitio / "png-lineal", None, dia, escala)
                res.append(dict(grupo="r22", sitio=sitio, dia=dia, escala=escala, r=r))
    (m.REPO / f"data/external/r28-fuego/radio_{TOPE:.2f}.json").write_text(json.dumps(res, indent=1))
    for escala in (None, 20.0):
        print(f"\nescala {escala}")
        for r in map(str, RADIOS_KM):
            xs = [x for x in res if x["escala"] == escala]
            fuera = [x["r"][r] for x in xs if x["grupo"] == "r16" and x["dia"] == "evento"]
            so = [x["r"][r] for x in xs if x["grupo"] == "so" and x["dia"] == "evento"]
            ctl = sum(x["r"][r]["lejos_px"] for x in xs if x["dia"] == "control")
            ctl_so = max(x["r"][r]["lejos_px"] for x in xs if x["grupo"] == "so" and x["dia"] == "control")
            tr = sum(x["r"][r]["fuego_px"] for x in xs if x["grupo"] == "r22")
            inv = {g: sum(x["r"][r]["inventado_px"] for x in xs if x["grupo"] == g) for g in ("r16", "so", "r22")}
            print(f"R={r:5} km  fuera de SO {sum(v.get('halladas') or 0 for v in fuera)}/"
                  f"{sum(v.get('llamas') or 0 for v in fuera)} lejos {sum(v['lejos_px'] for v in fuera)}"
                  f" | SO {sum(v.get('halladas') or 0 for v in so)}/{sum(v.get('llamas') or 0 for v in so)}"
                  f" lejos {sum(v['lejos_px'] for v in so)} | controles {ctl} (SO {ctl_so}) | trampas {tr}"
                  f" | inventado R16 {inv['r16']}, SO {inv['so']}, trampas {inv['r22']}")


if __name__ == "__main__":
    main()
