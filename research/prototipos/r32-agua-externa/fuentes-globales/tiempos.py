"""R32: lo que cuesta `fuentes_globales.mascara` en esta máquina, por fuente, en dos rejillas UTM 30N:
la de Sierra Oeste a 20 m (3864 × 2564, la del criterio) y una de 9930 × 6141 a 10 m centrada en la zona oficial
de Ávila-Madrid (el tamaño del par oficial). Mide la máscara sola y con el margen de 60 m (una distancia más).

Uso, desde backend/ (con las fuentes de sierra-oeste-2026 y oficial-avila-madrid descargadas en esta máquina):
    uv run python ../research/prototipos/r32-agua-externa/fuentes-globales/tiempos.py [--repeticiones 3]
Escribe tiempos-<máquina>.json en esta carpeta e imprime la tabla.
"""
import argparse
import json
import socket
import sys
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import fuentes_globales as fg  # noqa: E402
from pyproj import Transformer  # noqa: E402
from rasterio.transform import Affine  # noqa: E402

REJILLAS = {  # nombre → (sitio, ancho, alto, metros por píxel)
    "sierra-20m-3864x2564": ("sierra-oeste-2026", 3864, 2564, 20.0),
    "avila-madrid-10m-9930x6141": ("oficial-avila-madrid", 9930, 6141, 10.0),
}
FUENTES = ("gsw_max_extent", "gsw_occurrence", "worldcover", "hrl_waw2018", "osm", "gdw")


def rejilla(sitio, ancho, alto, res):
    o, s, e, n = json.loads((fg.DESTINO / sitio / "globales.json").read_text())["caja"]
    x, y = Transformer.from_crs("EPSG:4326", "EPSG:32630", always_xy=True).transform((o + e) / 2, (s + n) / 2)
    return "EPSG:32630", Affine(res, 0, round(x - ancho * res / 2), 0, -res, round(y + alto * res / 2)), (alto, ancho)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--repeticiones", type=int, default=3)
    a = p.parse_args()
    filas = []
    for nombre, (sitio, w, h, res) in REJILLAS.items():
        if not (fg.DESTINO / sitio / "globales.json").exists():
            print(f"{nombre}: falta {sitio} en esta máquina")
            continue
        crs, T, forma = rejilla(sitio, w, h, res)
        for f in FUENTES:
            if not (fg.DESTINO / sitio / fg.archivo(f)).exists():
                continue
            for margen in (0, 60):
                ts = []
                for _ in range(a.repeticiones):
                    t = time.perf_counter()
                    m = fg.mascara(f, crs, T, forma, sitio=sitio, margen_m=margen)
                    ts.append(time.perf_counter() - t)
                filas.append(dict(rejilla=nombre, fuente=f, margen_m=margen, s_min=round(min(ts), 3),
                                  s_max=round(max(ts), 3), agua_px=int(m.sum())))
                print(filas[-1], flush=True)
    maquina = socket.gethostname()
    (AQUI / f"tiempos-{maquina}.json").write_text(json.dumps(filas, indent=1))
    print("\n| rejilla | fuente | margen m | s (mín.) |\n|---|---|---|---|")
    for r in filas:
        print(f"| {r['rejilla']} | {r['fuente']} | {r['margen_m']} | {r['s_min']} |")


if __name__ == "__main__":
    main()
