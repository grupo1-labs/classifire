# /// script
# requires-python = ">=3.11"
# dependencies = ["pystac-client>=0.8", "odc-stac>=0.3.10", "rasterio>=1.4", "pillow>=10"]
# ///
"""`scripts/descargar_escenas.py` tal cual, con dos opciones más que no cambian los píxeles:

- `--satelite sentinel-2b`: baja solo esa pasada; el original baja todas las del día (dos carpetas si pasan
  dos satélites, el doble de tiempo).
- `--hilos N`: lee las COG en paralelo con la configuración de GDAL para la nube. Medido el 15 oct en el PC
  de casa: no acelera (2:41 frente a 1:04 por escena), porque el cuello es el ancho de banda (~5,7 MB/s).

Uso (desde la raíz del repo), con los mismos argumentos que el original:
    uv run research/prototipos/r35-zonas-nuevas/descargar_rapido.py <salida> <fecha> --bbox O S E N \
        --resolucion 60 --satelite sentinel-2b
"""

import functools
import importlib.util
import sys
from pathlib import Path

import odc.stac

RAIZ = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("descargar_escenas", RAIZ / "scripts" / "descargar_escenas.py")
de = importlib.util.module_from_spec(spec)
spec.loader.exec_module(de)


def _opcion(argv: list[str], nombre: str) -> str | None:
    if nombre not in argv:
        return None
    i = argv.index(nombre)
    valor = argv[i + 1]
    del argv[i : i + 2]
    return valor


def main():
    argv = sys.argv[1:]
    hilos, satelite = _opcion(argv, "--hilos"), _opcion(argv, "--satelite")
    if hilos:
        odc.stac.configure_rio(cloud_defaults=True)
        de.load = functools.partial(odc.stac.load, pool=int(hilos))
    if satelite:
        buscar = de.Client.search

        def solo_un_satelite(self, *a, **k):
            items = [it for it in buscar(self, *a, **k).item_collection()
                     if it.properties.get("platform") == satelite]  # fmt: skip

            class Resultado:
                def item_collection(self_):
                    return items

            return Resultado()

        de.Client.search = solo_un_satelite
    sys.argv = [sys.argv[0], *argv]
    de.main()


if __name__ == "__main__":
    main()
