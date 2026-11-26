"""R28: `png-lineal` a 60 m, que no está en las baterías. Lo genera como `cb-por-defecto-60m` de
`scripts/generar_casos.py` (medias de bloques de 3×3 de la reflectancia de 20 m, esquinas en múltiplos de 60 m),
pero con el render lineal ×2,5 de `png-lineal`, y lo mide con `medir_fuego.filas_de` (`base` y `lin20h`).

Casos en data/external/r28-fuego/casos-60m/; resultados en data/external/r28-fuego/medir_lineal60.json.
Uso, desde backend/:  uv run python ../research/prototipos/r28-fuego/lineal60.py
"""

import json
import sys
from pathlib import Path

import rasterio

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
sys.path.insert(0, str(AQUI.parents[2] / "scripts"))
import generar_casos as g  # noqa: E402
import medir_fuego as m  # noqa: E402
from incendios import INCENDIOS, casos, escena  # noqa: E402

SALIDA = m.REPO / "data/external/r28-fuego/casos-60m"
CASO = "png-lineal-60m"


def generar(carpeta_escena, destino):
    if (destino / "caso.json").exists():
        return destino
    with rasterio.open(carpeta_escena / "bandas.tif") as src:
        T, crs = src.transform, src.crs
    refl = g.leer_reflectancia(carpeta_escena / "bandas.tif")
    refl_60, malla_60, origen, tamano = g.media_bloques(refl, T)
    destino.mkdir(parents=True, exist_ok=True)
    for nombre, canales in (("true_color", g.TRUE_COLOR), ("swir", g.SWIR)):
        g.guardar(destino, nombre, g.a_8bit(g.lineal(refl_60, canales)))
    caso = {"escena": str(carpeta_escena.relative_to(m.REPO)), "ganancia": g.GANANCIA, "resolucion_m": 60,
            "formato": "PNG", "true_color": "B04-B03-B02 lineal", "swir": "B12-B8A-B04 lineal",
            "reduccion": "Medias de bloques de 3×3 px de 20 m (generar_casos.media_bloques)",
            "recorte_px_origen": origen, "recorte_px_tamano": tamano, "crs": crs.to_string(),
            "transform": list(malla_60)[:6]}
    (destino / "caso.json").write_text(json.dumps(caso, indent=2, ensure_ascii=False))
    return destino


def main():
    m.VARIANTES_ACTIVAS[:] = ["base", "lin20h"]
    filas = []
    for f in INCENDIOS:
        m.apuntar_ems(f)
        for dia in ("evento", "control"):
            e = escena(f, dia)
            c = generar(e, SALIDA / f["id"] / e.name / CASO)
            filas += m.filas_de("so" if "escenas_dir" in f else "r16", f["id"], dia, c, f, CASO)
    for conjunto, dia in (("casos", "agosto"), ("casos-julio", "julio")):
        for sitio in sorted(x.name for x in (m.R22 / conjunto).iterdir()):
            caso = json.loads((m.R22 / conjunto / sitio / "png-lineal" / "caso.json").read_text())
            c = generar(m.REPO / caso["escena"], SALIDA / "r22" / conjunto / sitio / CASO)
            filas += m.filas_de("r22", sitio, dia, c, None, CASO)
    (m.REPO / "data/external/r28-fuego/medir_lineal60.json").write_text(json.dumps(filas, indent=1))
    for esc in (None, 60.0):
        for v in ("base", "lin20h"):
            xs = [x for x in filas if x["escala"] == esc and x["variante"] == v]
            fuera = [x for x in xs if x["grupo"] == "r16" and x["dia"] == "evento"]
            so = [x for x in xs if x["grupo"] == "so" and x["dia"] == "evento"]
            print(f"escala {esc} {v}: fuera de SO {sum(x.get('halladas') or 0 for x in fuera)}/"
                  f"{sum(x.get('llamas') or 0 for x in fuera)} lejos {sum(x['lejos_px'] for x in fuera)} | SO "
                  f"{sum(x.get('halladas') or 0 for x in so)}/{sum(x.get('llamas') or 0 for x in so)} | controles "
                  f"{sum(x['lejos_px'] for x in xs if x['dia'] == 'control')} | trampas "
                  f"{sum(x['fuego_px'] for x in xs if x['grupo'] == 'r22')}")


if __name__ == "__main__":
    main()
