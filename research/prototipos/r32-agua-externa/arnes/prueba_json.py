"""Una batería JSON de prueba (el formato de «lagos» y «oficial») con casos que ya existen y uno «oficial-10m» hecho
aquí, para probar el cargador del arnés de punta a punta sin tocar las baterías de otros. Escribe
data/external/r32-agua/cache/prueba/bateria.json.

Uso (en el minipc, que tiene los casos y la escena de prueba a 10 m, bajada con
`uv run scripts/descargar_escenas.py data/external/r32-agua/cache/prueba/escenas 2026-07-24 --bbox -4.65 40.36 -4.45 40.46 --resolucion 10`):
    cd backend && uv run python ../research/prototipos/r32-agua-externa/arnes/prueba_json.py
    uv run python ../research/prototipos/r32-agua-externa/arnes/arnes.py medir \
        ../data/external/r32-agua/cache/prueba/bateria.json ../research/prototipos/r32-agua-externa/arnes/referencias.py \
        ../data/external/r32-agua/cache/prueba/referencia.jsonl
"""
import hashlib
import json
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
SALIDA = REPO / "data/external/r32-agua/cache/prueba"
EMS = "data/external/ems-emsr900/AOI02_DEL_M0"
CASOS = [  # (sitio, tipo, fecha, formato, carpeta, bandas)
    ("sierra-oeste-2026", "incendio", "2026-07-24", "cb-por-defecto-jpg",
     "data/external/casos/sierra-oeste-2026-07-24/cb-por-defecto-jpg",
     "data/external/sentinel2/sierra-oeste-2026/2026-07-24_S2C/bandas.tif"),
    ("la-mierla-2026", "sequia", "2026-07-03", "cb-por-defecto-jpg",
     "data/external/r25-madrid/la-mierla-2026/casos/2026-07-03/cb-por-defecto-jpg",
     "data/external/r25-madrid/la-mierla-2026/sentinel2/2026-07-03_S2A/bandas.tif"),
]


def caso_10m():
    """Un caso «oficial-10m» de la escena de prueba (el Burguillo, 24 jul, 10 m): JPEG 90 con croma 4:2:0, True Color
    L2A optimizada y SWIR HighlightCompress, con las funciones de scripts/generar_casos.py (como formato-oficial)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("generar_casos", REPO / "scripts/generar_casos.py")
    gc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gc)
    escena = SALIDA / "escenas/2026-07-24_S2C"
    carpeta = SALIDA / "casos/burguillo-2026-07-24/oficial-10m"
    if not (carpeta / "caso.json").exists():
        refl = gc.leer_reflectancia(escena / "bandas.tif")
        for nombre, rgb in (("true_color", gc.cb_optimizado(refl, gc.TRUE_COLOR)),
                            ("swir", gc.highlight_compress(refl, gc.SWIR))):
            gc.guardar(carpeta, nombre, gc.a_8bit(rgb), "JPEG", quality=90, subsampling="4:2:0")
        (carpeta / "caso.json").write_text(json.dumps({"escena": str(escena.relative_to(REPO)), "formato": "JPEG",
                                                       "resolucion_m": 10, "calidad_jpeg": 90}))
    return str(carpeta.relative_to(REPO)), str((escena / "bandas.tif").relative_to(REPO))


def sha(ruta):
    return hashlib.sha256((REPO / ruta).read_bytes()).hexdigest()


def main():
    SALIDA.mkdir(parents=True, exist_ok=True)
    # la referencia: el quemado de un producto de EMSR900 en un GeoJSON EPSG:4326 propio
    feats = [f for p in sorted((REPO / EMS).glob("*_observedEventA_v1.json"))
             for f in json.loads(p.read_text())["features"] if f.get("geometry")]
    ref = SALIDA / "referencia-sierra-2026-07-24.geojson"
    ref.write_text(json.dumps({"type": "FeatureCollection", "features": feats}))
    ref_rel = str(ref.relative_to(REPO))
    casos, hashes = [], {}
    for sitio, tipo, fecha, formato, carpeta, bandas in [*CASOS, ("burguillo", "sequia", "2026-07-24", "oficial-10m",
                                                                  *caso_10m())]:
        referencia = ref_rel if tipo == "incendio" else None
        casos.append(dict(id=f"{sitio}/{fecha}/{formato}", sitio=sitio, tipo=tipo, fecha=fecha, formato=formato,
                          carpeta=carpeta, bandas=bandas, referencia=referencia,
                          tipo_referencia="ems" if referencia else "ninguna"))
        for r in [*(str(q.relative_to(REPO)) for q in sorted((REPO / carpeta).iterdir())), bandas,
                  *([referencia] if referencia else [])]:
            hashes[r] = sha(r)
    b = dict(congelada=datetime.now().strftime("%Y-%m-%d %H:%M"), bateria="prueba",
             criterio_de_seleccion="prueba del cargador del arnés: dos casos que ya existen y uno oficial-10m",
             sitios=[], casos=casos, sha256=hashes)
    (SALIDA / "bateria.json").write_text(json.dumps(b, indent=1, ensure_ascii=False))
    print(f"{len(casos)} casos, {len(hashes)} hashes en {SALIDA / 'bateria.json'}")


if __name__ == "__main__":
    main()
