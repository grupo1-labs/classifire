"""La firma de lo que sobra: medianas de la reflectancia L2A (bandas.tif de la escena, no el PNG) de cada tipo de lo
que sobra a > 40 m en png-lineal a 20 m, frente al quemado acertado y al fondo sin quemar. Dice qué separa cada
falso positivo del quemado de verdad, para las reglas de R17–R20 y F1. No ajusta nada.

Además, la separabilidad por trozo con lo que ve el escenario 1 (la reflectancia del PNG): por umbral de la mediana
del brillo visible de cada trozo detectado, cuánto quemado de la referencia y cuánto de lo que sobra caen en trozos
más claros. Es una curva, no una regla: ningún umbral se elige aquí.

Uso (desde backend/): uv run python ../research/prototipos/r25-madrid/firmas.py
"""

import json
import warnings

import numpy as np
import rasterio
from scipy import ndimage as ndi

import bateria as b
from comun import AQUI, DATOS, incendios
from wildfire.inputs import InputFile, load

warnings.filterwarnings("ignore")
MUESTRA = 20000  # píxeles por clase y escena, como mucho: la mediana no necesita más
BANDAS = ("B02", "B03", "B04", "B8A", "B11", "B12")


def indices(r):
    nd = lambda a, c: (a - c) / np.maximum(a + c, 1e-6)  # noqa: E731
    return {"NBR": nd(r["B8A"], r["B12"]), "V": (r["B02"] + r["B03"] + r["B04"]) / 3, "nd(B04,B02)": nd(r["B04"], r["B02"]),
            "NBR2": nd(r["B11"], r["B12"])}


def main():
    rng = np.random.default_rng(0)
    valores, trozos = {}, []
    for inc in incendios():
        elegidas = json.loads((DATOS / inc["id"] / "elegidas.json").read_text())
        for esc in inc["escenas"]:
            if esc.get("aparte"):
                continue
            car = DATOS / inc["id"] / "casos" / esc["fecha"] / "png-lineal"
            scene = load([InputFile(f.name, f.read_bytes()) for f in (car / "true_color.png", car / "swir.png")], 20.0)
            det = b.detectar(scene)["burned_area"]
            v = b.vista(inc, esc, car, scene.valid)
            with rasterio.open(DATOS / inc["id"] / "sentinel2" / elegidas[esc["fecha"]]["pasada"] / "bandas.tif") as s:
                r = {d: s.read(i + 1).astype(np.float32) / 1e4 for i, d in enumerate(s.descriptions) if d in BANDAS}
            assert r["B12"].shape == det.mask.shape, "la malla del caso no es la de las bandas"
            r |= indices(r)
            lejos = det.mask & v["dominio"] & ~v["ref"] & ~v["borde"]
            clases = {"fondo sin quemar": scene.valid & v["dominio"] & ~det.mask & ~v["ref"] & ~v["borde"]}
            if esc["papel"] == "incendio":
                clases["quemado acertado"] = det.mask & v["ref"] & v["dominio"]
            if lejos.any():
                lab, _, _, _, _, tipo = b.tipos(lejos, v["wc"], v["agua_cerca"], v["futuro"])
                por_px = np.concatenate([[""], tipo])[lab]
                for t in set(tipo):
                    clases[f"sobra: {t}"] = por_px == t
            for nombre, m in clases.items():
                idx = np.flatnonzero(m)
                if idx.size > MUESTRA:
                    idx = rng.choice(idx, MUESTRA, replace=False)
                for k, a in r.items():
                    valores.setdefault(nombre, {}).setdefault(k, []).append(a.ravel()[idx])
            print(inc["id"], esc["fecha"], {k: int(m.sum()) for k, m in clases.items()}, flush=True)
            lab, n = ndi.label(det.mask & v["dominio"], b.EIGHT)
            if n:
                idx = np.arange(1, n + 1)
                sb = scene.bands
                brillo = (sb["B02"] + sb["B03"] + sb["B04"]) / 3
                nbr = (sb["B8A"] - sb["B12"]) / np.maximum(sb["B8A"] + sb["B12"], 1e-6)
                trozos.append(np.column_stack([ndi.sum_labels(np.ones(lab.shape), lab, idx),
                                               ndi.sum_labels(v["ref"], lab, idx),
                                               ndi.median(brillo, lab, idx), ndi.median(nbr, lab, idx)]))
    out = {c: {"px_muestra": int(sum(x.size for x in d["B12"])),
               **{k: round(float(np.median(np.concatenate(x))), 3) for k, x in d.items()}} for c, d in valores.items()}
    tam, enref, brillo, nbr = np.concatenate(trozos).T  # px por trozo; 0,04 ha por px a 20 m
    acierto, sobra = enref.sum() * 0.04, (tam - enref).sum() * 0.04
    curva = []
    for umbral in (0.08, 0.09, 0.10, 0.11, 0.12):
        for con_nbr in (False, True):
            sel = (brillo > umbral) & ((nbr > -0.2) if con_nbr else True)
            curva.append({"brillo_mediano_mayor_que": umbral, "y_nbr_mediano_mayor_que_-0,2": con_nbr,
                          "quemado_en_trozos_ha": round(float(enref[sel].sum() * 0.04), 1),
                          "quemado_en_trozos_pct": round(float(100 * enref[sel].sum() * 0.04 / acierto), 2),
                          "sobra_en_trozos_ha": round(float((tam - enref)[sel].sum() * 0.04), 1),
                          "sobra_en_trozos_pct": round(float(100 * (tam - enref)[sel].sum() * 0.04 / sobra), 1)})
    out["por_trozo"] = {"trozos": int(tam.size), "acierto_ha": round(float(acierto), 1), "sobra_ha": round(float(sobra), 1),
                        "curva": curva}
    (AQUI / "resultados_firmas.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print("| Brillo mediano > | y NBR mediano > −0,2 | Quemado acertado en esos trozos | Lo que sobra en esos trozos |")
    print("| --- | --- | --- | --- |")
    for c in curva:
        print(f"| {c['brillo_mediano_mayor_que']} | {'sí' if c['y_nbr_mediano_mayor_que_-0,2'] else 'no'} | "
              f"{c['quemado_en_trozos_ha']} ha ({c['quemado_en_trozos_pct']} %) | {c['sobra_en_trozos_ha']} ha ({c['sobra_en_trozos_pct']} %) |")
    cols = [*BANDAS, "NBR", "NBR2", "V", "nd(B04,B02)"]
    print("| Clase | px (muestra) | " + " | ".join(cols) + " |\n|" + " --- |" * (len(cols) + 2))
    for c in sorted((c for c in out if c != "por_trozo"), key=lambda c: (not c.startswith("quemado"), c)):
        print(f"| {c} | {out[c]['px_muestra']} | " + " | ".join(f"{out[c][k]:.3f}".replace(".", ",") for k in cols) + " |")


if __name__ == "__main__":
    main()
