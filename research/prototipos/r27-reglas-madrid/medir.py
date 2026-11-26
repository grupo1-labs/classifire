"""R27: pasa las reglas de la noche (`banco.py`) por la batería de R25: los incendios de Madrid y su borde
(`--lista madrid`) o Sierra Oeste y Tres Cantos medidos como R05 (`--lista sierra`).

Por caso (incendio × escena × formato × escala, los de R25), carga y detecta una vez como `wildfire analyze`, saca
la referencia y el dominio con `vista` de R25 y mide cada variante de `banco.variantes` con `comparar` de R25 (lo
que sobra quitado y el quemado de la referencia perdido, en % de lo que el análisis de hoy acierta: el criterio
del 1 % de R05), más lo quitado sobre incendios ajenos, el IoU, el número de trozos y lo quitado por clase de
WorldCover. Una línea JSON por caso en `data/external/r27-madrid/<lista>.jsonl`; si el caso ya está, lo salta.

Uso (desde backend/):
    uv run python ../research/prototipos/r27-reglas-madrid/medir.py --lista madrid|sierra [--incendios id ...]
        [--formatos png-lineal ...] [--sensibilidad]
"""

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
from scipy import ndimage as ndi

sys.path.insert(0, str(Path(__file__).resolve().parent))
import banco

sys.path.insert(0, str(banco.R25_DIR))
import bateria as b25
from comun import CLASES_WC, DATOS, incendios

from wildfire.inputs import InputFile, load

SALIDA = banco.REPO / "data/external/r27-madrid"
LISTAS = {"madrid": banco.R25_DIR / "incendios.json", "sierra": banco.R25_DIR / "incendios_sierra.json"}
EIGHT = np.ones((3, 3), bool)
# Los dos JPEG de generar_casos.py que R25 no mide: el render lineal a calidad 85 y el de 60 m (calidad 92, 4:2:0).
# Van con `--formatos … --sufijo jpeg`, a un archivo aparte, para no mezclarlos con los cuatro formatos de R25.
FORMATOS = (*b25.FORMATOS, ("jpg", "jpg", 20), ("cb-por-defecto-60m-jpg", "jpg", 60))


def trozos(mask):
    return int(ndi.label(mask, EIGHT)[1])


def iou(mask, v):
    pred, ref = mask & v["dominio"], v["ref"]
    union = (pred | ref).sum()
    return round(float((pred & ref).sum() / union), 4) if ref.any() and union else None


def cambio(base, nueva, v):
    """`comparar` de R25 y, además, lo quitado sobre incendios ajenos, por WorldCover y en la orilla del agua."""
    out = b25.comparar(base, nueva, v)
    px_ha = v["px_ha"]
    quitado = base & ~nueva
    lejos = quitado & v["dominio"] & ~v["ref"] & ~v["borde"]
    clases, cuenta = np.unique(v["wc"][lejos], return_counts=True)
    out.update(
        {
            "ajena_quitada_ha": b25.ha((quitado & v["ajena"]).sum(), px_ha),
            "futuro_quitada_ha": b25.ha((quitado & v["dominio"] & v["futuro"]).sum(), px_ha),
            "sobra_lejos_quitada_orilla_ha": b25.ha((lejos & v["agua_cerca"]).sum(), px_ha),
            "sobra_lejos_quitada_por_wc": {
                CLASES_WC.get(int(c), str(c)): b25.ha(k, px_ha) for c, k in zip(clases, cuenta, strict=True)
            },
            "iou": iou(nueva, v),
            "trozos": trozos(nueva),
            "detectado_ha": b25.ha((nueva & v["dominio"]).sum(), px_ha),
        }
    )
    return out


def caso(inc, esc, nombre, ext, escala, sensibilidad=False):
    carpeta = DATOS / inc["id"] / "casos" / esc["fecha"] / nombre
    t0 = time.perf_counter()
    scene = load(
        [InputFile(f.name, f.read_bytes()) for f in (carpeta / f"true_color.{ext}", carpeta / f"swir.{ext}")],
        escala,
    )
    dets = banco.detectar(scene)
    segundos = time.perf_counter() - t0
    v = b25.vista(inc, esc, carpeta, scene.valid)
    c = banco.analizar(scene, dets)
    burned = c.base.mask
    cifras, _ = b25.medir(burned, dets["burned_area"], c.smoke, v, 3)
    cifras.pop("trozos")
    tiempos = {}
    estados = banco.variantes(c, tiempos, sensibilidad)
    return {
        "clave": f"{inc['id']}/{esc['fecha']}/{nombre}@{'sin-escala' if escala is None else f'{escala:g}m'}",
        "incendio": inc["id"],
        "fecha": esc["fecha"],
        "papel": esc["papel"],
        "aparte": esc.get("aparte"),
        "muestra": esc.get("muestra"),
        "formato": nombre,
        "escala_m": escala,
        "referencia": v["fuente"],
        "px_m": v["px_m"],
        "segundos_carga_y_detectores": round(segundos, 2),
        "base": {
            **cifras,
            "ajena_ha": b25.ha((burned & v["ajena"]).sum(), v["px_ha"]),
            "trozos_n": trozos(burned),
            "fuego_px": int(c.fire.sum()),
            "humo_ha": b25.ha(c.smoke.sum(), v["px_ha"]),
        },
        "cadena_igual_a_f1": banco.comprobar_cadena(c),
        "tiempos_s": tiempos,
        "variantes": {n: cambio(burned, e.mask, v) for n, e in estados.items()},
    }


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--lista", choices=LISTAS, required=True)
    p.add_argument("--incendios", nargs="*")
    p.add_argument("--formatos", nargs="*", default=[f[0] for f in b25.FORMATOS])
    p.add_argument("--sufijo", help="archivo aparte: <lista>-<sufijo>.jsonl (p. ej. jpeg)")
    p.add_argument(
        "--sensibilidad", action="store_true", help="R19 y R22 con los umbrales movidos (banco.SENSIBILIDAD)"
    )
    a = p.parse_args()
    SALIDA.mkdir(parents=True, exist_ok=True)
    ruta = (
        SALIDA
        / f"{a.lista}{'-sensibilidad' if a.sensibilidad else ''}{'-' + a.sufijo if a.sufijo else ''}.jsonl"
    )
    hechas = {json.loads(x)["clave"] for x in ruta.read_text().splitlines()} if ruta.exists() else set()
    for inc in incendios(lista=LISTAS[a.lista]):
        if a.incendios and inc["id"] not in a.incendios:
            continue
        for esc in inc["escenas"]:
            for nombre, ext, res in FORMATOS:
                if nombre not in a.formatos:
                    continue
                for escala in (None, float(res)):
                    clave = f"{inc['id']}/{esc['fecha']}/{nombre}@{'sin-escala' if escala is None else f'{escala:g}m'}"
                    if clave in hechas:
                        continue
                    t0 = time.perf_counter()
                    fila = caso(inc, esc, nombre, ext, escala, a.sensibilidad)
                    with ruta.open("a") as f:
                        f.write(json.dumps(fila, ensure_ascii=False) + "\n")
                    peor = max(
                        (x["referencia_perdida_pct"] or 0 for x in fila["variantes"].values()), default=0
                    )
                    print(
                        f"{clave}: {time.perf_counter() - t0:.1f} s, cadena igual {fila['cadena_igual_a_f1']}, "
                        f"sobra lejos {fila['base']['sobra_lejos_ha']} ha, peor pérdida {peor:.2f} %",
                        flush=True,
                    )


if __name__ == "__main__":
    main()
