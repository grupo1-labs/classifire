"""R19: la regla dentro de la cadena de F1, como paso 3 bis (antes de la cercanía), sin tocar backend/src.

Sustituye en memoria `burned_area._without_char` por «sin carbón **o** cicatriz vieja»: los trozos viejos salen
antes de elegir el ancla del incendio principal. Compara con la regla aplicada después de la cadena.

Uso (desde backend/): uv run python ../research/prototipos/r19-cicatriz-vieja/variante_cadena.py [filtro]
y después `... variante_cadena.py juntar`, que escribe resultados_variante.json.
"""

import json
import sys
from pathlib import Path

import numpy as np

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
from wildfire.core.detectors import burned_area
from wildfire.inputs import InputFile, load

from datos import CASOS, FECHAS, FORMATOS, OUT, detectar
from previa import CLASES2
from regla import NIR_MIN, SWIR_MIN, trozos_viejos
from separar import cargar

ORIGINAL = burned_area._without_char
BANDAS = {}


def sin_carbon_o_vieja(components):
    """Por trozo: sin carbón (la regla de R05) o cicatriz vieja (la de R19, por la mediana de B8A y B12)."""
    quitar = ORIGINAL(components)
    b8a, b12 = (BANDAS[k].ravel()[components.pixels] for k in ("B8A", "B12"))
    n = components.sizes.size
    orden = np.lexsort((b8a, components.label))
    g = components.label[orden]
    ini, fin = np.searchsorted(g, np.arange(n)), np.searchsorted(g, np.arange(n), side="right")
    med = []
    for v in (b8a, b12):
        v = v[np.lexsort((v, components.label))]
        med.append((v[ini + (fin - ini - 1) // 2] + v[ini + (fin - ini) // 2]) / 2)
    return quitar | ((med[0] > NIR_MIN) & (med[1] > SWIR_MIN))


def main(filtro=""):
    res = {}
    for fecha in FECHAS:
        for nombre, ext, escala in FORMATOS:
            clave = f"{fecha}__{nombre}"
            if filtro not in clave or not (OUT / "pix" / f"{clave}.npz").exists():
                continue
            folder = CASOS / fecha / nombre
            scene = load([InputFile(p.name, p.read_bytes()) for p in (folder / f"true_color.{ext}",
                                                                         folder / f"swir.{ext}")], float(escala))
            BANDAS.update(B8A=scene.bands["B8A"], B12=scene.bands["B12"])
            burned_area._without_char = sin_carbon_o_vieja
            try:
                dentro = detectar(scene)["burned_area"].mask
            finally:
                burned_area._without_char = ORIGINAL
            d = cargar(OUT / "pix" / f"{clave}.npz")
            r, c, m = d["r"].astype(int), d["c"].astype(int), d["final"]
            despues = trozos_viejos(_mascara(d, m), _banda(d, "B8A"), _banda(d, "B12"))[r, c] & m
            ha = float(d["px"]) ** 2 / 1e4
            en = dentro[r, c]
            fila = {"final_ha": round(float(m.sum() * ha), 1),
                    "despues_ha": round(float((m & ~despues).sum() * ha), 1),
                    "dentro_ha": round(float(dentro.sum() * ha), 1),
                    "dentro_sin_etiqueta_ha": round(float((dentro.sum() - en.sum()) * ha), 1),
                    "por_clase_despues": {k: round(float((m & ~despues & (d["clase"] == i)).sum() * ha), 1)
                                          for i, k in enumerate(CLASES2)},
                    "por_clase_dentro": {k: round(float((en & (d["clase"] == i)).sum() * ha), 1)
                                         for i, k in enumerate(CLASES2)},
                    "ref_ha": round(float((d["ems"] & m).sum() * ha), 1),
                    "ref_dentro_ha": round(float((d["ems"] & en).sum() * ha), 1),
                    "ref_despues_ha": round(float((d["ems"] & m & ~despues).sum() * ha), 1)}
            res[clave] = fila
            print(clave, json.dumps(fila, ensure_ascii=False), flush=True)
    # un archivo por filtro, para correr varios a la vez; `juntar()` los une en resultados_variante.json
    (OUT / f"variante_{filtro or 'todo'}.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))


def juntar():
    res = {}
    for p in sorted(OUT.glob("variante_*.json")):
        res.update(json.loads(p.read_text()))
    (AQUI / "resultados_variante.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print("| Caso | Final ha | Referencia perdida: después de la cadena / paso 3 bis (%) | "
          "Vieja que queda: después / 3 bis ha |")
    print("| --- | --- | --- | --- |")
    for c, f in res.items():
        p1 = 100 * (f["ref_ha"] - f["ref_despues_ha"]) / f["ref_ha"]
        p2 = 100 * (f["ref_ha"] - f["ref_dentro_ha"]) / f["ref_ha"]
        print(f"| {c} | {f['final_ha']:.0f} | {p1:.2f} / {p2:.2f} | {f['por_clase_despues']['viejo']:.0f} / "
              f"{f['por_clase_dentro']['viejo']:.0f} |")
    return res


def _mascara(d, m):
    q = np.zeros(tuple(int(x) for x in d["shape"]), bool)
    q[d["r"][m], d["c"][m]] = True
    return q


def _banda(d, k):
    a = np.zeros(tuple(int(x) for x in d["shape"]), np.float32)
    a[d["r"], d["c"]] = d[k]
    return a


if __name__ == "__main__":
    if sys.argv[1:] == ["juntar"]:
        juntar()
    else:
        main(sys.argv[1] if len(sys.argv) > 1 else "")
