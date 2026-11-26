# /// script
# requires-python = ">=3.11"
# dependencies = ["pystac-client>=0.8", "shapely>=2", "pyproj>=3.6", "rasterio>=1.4", "numpy", "scipy"]
# ///
"""R33, clasificador: la lista de escenas de ENTRENAMIENTO (sitios-entreno.json, en el formato de
formato-oficial/generar.py), con fechas buscadas por STAC (Earth Search, sin cuenta).

Solo embalses que no están en ninguna batería de prueba ni en las zonas oficiales: la comprobación usa
`buscar.cajas_usadas()` de la batería de embalses (R16, R22, R25, Sierra Oeste, Tres Cantos y las zonas oficiales)
más las cajas de la batería nueva (../../r32-agua-externa/bateria/SITIOS.json), sobre la ventana aproximada que baja
generar.py (25 × 15,5 km) con 5 km de margen. Sierra Oeste (diseño) no va aquí: se toma de la batería «sierra».

Uso, en el minipc, desde la raíz del repo:
  uv run research/prototipos/r33-vision-agua/clasificador/sitios.py      → sitios-entreno.json (junto a este script)
"""
import importlib.util
import json
import math
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
REPO = AQUI.parents[3]
BAT = REPO / "research/prototipos/r32-agua-externa/bateria"
EMS = "data/external/r32-bateria/ems"  # la caché de buscar.py (solo lectura)

# Embalses sin incendio (punto en el agua). Dos veranos: 2023 (sequía) y 2025 (más llenos).
SEQUIA = {
    "la-serena": (-5.38, 38.86), "alcantara": (-6.62, 39.73), "iznajar": (-4.27, 37.29),
    "barrios-de-luna": (-5.86, 42.86), "yesa": (-1.17, 42.62), "castelo-de-bode": (-8.24, 39.62),
    "alqueva": (-7.45, 38.33), "mequinenza": (0.12, 41.30), "valdecanas": (-5.45, 39.79),
}
# Incendios de EMS junto a embalses que la batería nueva no eligió (candidatos de buscar.py; ninguno corta nada).
INCENDIOS = {
    "norte-centro-2024": ("EMSR760_AOI02_DEL_MONIT02_observedEventA_v1.json", "2024-09-29"),
    "regiao-norte-2024": ("EMSR760_AOI04_DEL_MONIT01_observedEventA_v1.json", "2024-09-23"),
    "sever-do-vouga-2024": ("EMSR760_AOI01_DEL_MONIT03_observedEventA_v1.json", "2024-09-23"),
    "arouca-2025": ("EMSR824_AOI01_DEL_MONIT02_observedEventA_v1.json", "2025-08-01"),
}


def _modulo(nombre, ruta):
    spec = importlib.util.spec_from_file_location(nombre, ruta)
    m = importlib.util.module_from_spec(spec)
    sys.modules[nombre] = m
    spec.loader.exec_module(m)
    return m


def ventana(lon, lat, margen_km=5.0):
    """La ventana aproximada de generar.py (2500 × 1546 px a 10 m) centrada en (lon, lat), con margen."""
    dx = (12.5 + margen_km) / (111.32 * math.cos(math.radians(lat)))
    dy = (7.73 + margen_km) / 110.57
    return (lon - dx, lat - dy, lon + dx, lat + dy)


def usadas():
    from shapely.geometry import box  # noqa: F401
    sys.path[:0] = [str(REPO / "research/prototipos/r16-generalizacion"), str(REPO / "research/prototipos/r22-trampas"),
                    str(REPO / "research/prototipos/r21-datos-externos")]
    cajas = _modulo("buscar_r32", BAT / "buscar.py").cajas_usadas()
    d = json.loads((BAT / "SITIOS.json").read_text())
    cajas += [(f"lagos {s['id']}", tuple(s["caja"])) for s in d["sitios"] + d.get("reservas", []) if s.get("caja")]
    return cajas


def cortes(caja, cajas):
    from shapely.geometry import box
    return [n for n, c in cajas if box(*c).intersects(box(*caja))]


def buscar(punto, desde, hasta, nubes=5):
    from pystac_client import Client
    lon, lat = punto
    items = Client.open("https://earth-search.aws.element84.com/v1").search(
        collections=["sentinel-2-c1-l2a"], bbox=(lon - 0.02, lat - 0.02, lon + 0.02, lat + 0.02),
        datetime=f"{desde}/{hasta}", query={"eo:cloud_cover": {"lt": nubes}}).item_collection()
    return sorted({(it.datetime.date().isoformat(), it.properties["platform"].replace("sentinel-", "S").upper(),
                    it.properties.get("eo:cloud_cover")) for it in items})


def main():
    from datetime import date, timedelta
    from shapely.geometry import shape
    cajas = usadas()
    escenas = []
    for sitio, (lon, lat) in SEQUIA.items():
        c = cortes(ventana(lon, lat), cajas)
        assert not c, f"{sitio} corta {c}"
        for anio in (2023, 2025):
            fechas = buscar((lon, lat), f"{anio}-08-15", f"{anio}-09-30")
            if not fechas:
                print(f"{sitio} {anio}: sin escena clara", flush=True)
                continue
            f, plat, nub = fechas[-1]  # la última: el embalse más bajo del verano
            caja = [round(v, 4) for v in (lon - 0.01, lat - 0.01, lon + 0.01, lat + 0.01)]
            escenas.append(dict(sitio=sitio, tipo="sequia", fecha=f, plataforma=plat, embalse=sitio, referencia=None,
                                tipo_referencia="ninguna", caja_lonlat=caja, notas=f"entrenamiento R33; nubes de la tesela {nub}"))
            print(sitio, f, plat, nub, flush=True)
    for sitio, (archivo, imagen) in INCENDIOS.items():
        ruta = REPO / EMS / archivo
        gj = json.loads(ruta.read_text())
        b = [shape(x["geometry"]).bounds for x in gj["features"] if x.get("geometry")]
        caja = (min(x[0] for x in b), min(x[1] for x in b), max(x[2] for x in b), max(x[3] for x in b))
        cx, cy = (caja[0] + caja[2]) / 2, (caja[1] + caja[3]) / 2
        grande = (caja[0] - 0.1, caja[1] - 0.1, caja[2] + 0.1, caja[3] + 0.1)
        c = cortes(grande, cajas)
        if c:  # con 0,1° de margen alrededor del perímetro: fuera
            print(f"{sitio}: fuera, corta {c}", flush=True)
            continue
        d0 = date.fromisoformat(imagen)
        fechas = buscar((cx, cy), d0.isoformat(), (d0 + timedelta(days=20)).isoformat())
        if not fechas:
            print(f"{sitio}: sin escena clara a ≤ 20 días", flush=True)
            continue
        f, plat, nub = fechas[0]
        escenas.append(dict(sitio=sitio, tipo="incendio", fecha=f, plataforma=plat, embalse="", referencia=f"{EMS}/{archivo}",
                            tipo_referencia="ems", caja_lonlat=[round(v, 4) for v in caja],
                            notas=f"entrenamiento R33; imagen de EMS {imagen}; nubes de la tesela {nub}"))
        print(sitio, f, plat, nub, flush=True)
    (AQUI / "sitios-entreno.json").write_text(json.dumps({"escenas": escenas}, indent=1, ensure_ascii=False))
    print(len(escenas), "escenas")


if __name__ == "__main__":
    main()
