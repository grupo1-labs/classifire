"""R32, verificación: la zona de las reglas congeladas sale de lo guardado SIN RED.

Dos rejillas: Ávila-Madrid (9930 × 6141, EPSG:4326, la georreferencia del registro del examen, con las fuentes de la
huella entera de avance-r32, como iría en el kit) y la Sierra Oeste a 20 m (29 jul, UTM, carpetas comunes). Para
cada una, la zona de la regla congelada (candidatas.zona, sin tocarla) y la mía (verificar.py).

Uso, desde backend/ (portátil):
  uv run python ../research/prototipos/r32-agua-externa/verificacion/sin_red.py referencia     # con red: guarda
  unshare -rn env HTTP_PROXY=http://127.0.0.1:9 HTTPS_PROXY=http://127.0.0.1:9 \
      .venv/bin/python ../research/prototipos/r32-agua-externa/verificacion/sin_red.py comprobar  # sin red
`comprobar` corta además socket.connect (cualquier intento de red falla y queda apuntado) y compara con lo guardado.
Escribe resultados/sin-red.json; las máscaras de referencia, en data/external/r32-agua/verificacion/sin-red.npz.
"""
import json
import socket
import sys
import time
from pathlib import Path
from types import SimpleNamespace

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
INTENTOS = []
if len(sys.argv) > 1 and sys.argv[1] == "comprobar":
    _connect = socket.socket.connect

    def _sin_red(self, addr):  # cualquier intento de conexión queda apuntado y falla
        INTENTOS.append(str(addr))
        raise OSError(f"sin red (verificación): {addr}")

    socket.socket.connect = _sin_red

import numpy as np  # noqa: E402
from rasterio.transform import Affine  # noqa: E402

import verificar as V  # noqa: E402

sys.path.insert(0, str(V.R32 / "reglas"))
import candidatas as C  # noqa: E402

DATOS = V.EXT / "r32-agua/verificacion"


def rejillas():
    reg = json.loads((V.R32 / "examen/madrid-avila/registro.json").read_text())
    yield ("madrid-avila", Affine(*reg["transform"][:6]), reg["crs"], tuple(reg["forma"]),
           V.EXT / "r32-agua/examen/avance-r32/fuentes")
    carpeta = V.EXT / "r32-agua/cache/r17-casos/2026-07-29_S2B/cb-por-defecto-jpg"
    T, crs, forma = V.rejilla_de_caso(carpeta, V.EXT / "sentinel2/sierra-oeste-2026/2026-07-29_S2B/bandas.tif")
    yield "sierra-29jul-20m", T, crs, forma, V.FUENTES


def zonas():
    out, tiempos = {}, {}
    for nombre, T, crs, forma, raiz in rejillas():
        C.fg.DESTINO = raiz
        C._MEMO.clear()
        caso = SimpleNamespace(crs=str(crs), T=T, forma=forma, sitio=None)
        for z in ("gsw", "osm"):
            t = time.perf_counter()
            out[f"{nombre}__{z}__congelada"] = C.zona(z, caso)
            tiempos[f"{nombre}__{z}__congelada"] = round(time.perf_counter() - t, 2)
            carpeta = raiz / "madrid-avila" if nombre == "madrid-avila" else V.carpeta_que_mas_cubre(T, crs, forma)[0][1]
            out[f"{nombre}__{z}__mia"] = V.ZONAS[z](carpeta, T, crs, forma)
    return out, tiempos


def main():
    orden = sys.argv[1]
    DATOS.mkdir(parents=True, exist_ok=True)
    f = DATOS / "sin-red.npz"
    ms, tiempos = zonas()
    if orden == "referencia":
        np.savez_compressed(f, **{k: np.packbits(v) for k, v in ms.items()},
                            **{f"forma__{k}": np.array(v.shape) for k, v in ms.items()})
        print("guardado", f, {k: int(v.sum()) for k, v in ms.items()})
        return
    ref = np.load(f)
    filas = {}
    for k, v in ms.items():
        r = np.unpackbits(ref[k])[:v.size].reshape(v.shape).astype(bool)
        filas[k] = dict(px=int(v.sum()), px_distintos_con_red=int((r != v).sum()), segundos=tiempos.get(k))
    out = dict(intentos_de_red=INTENTOS, zonas=filas,
               proxies={k: v for k, v in __import__("os").environ.items() if k.endswith("_PROXY")})
    try:
        socket.create_connection(("storage.googleapis.com", 443), timeout=3)
        out["prueba_de_red"] = "HAY RED"
    except OSError as e:
        out["prueba_de_red"] = f"sin red: {e}"
    (AQUI / "resultados/sin-red.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print(json.dumps(out, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
