"""Los incendios de R16: activación de Copernicus EMS, producto de delineación con imagen Sentinel-2,
fecha de esa imagen, caja de la escena (oeste, sur, este, norte; la del producto con ~2 km de margen),
paisaje y la fecha del control (sin fuego, 1–3 semanas antes; la elige buscar_fechas.py)."""

from pathlib import Path

INCENDIOS = [
    dict(id="huelva-2026", ems="EMSR881", productos=["AOI01_DEL_M0"], fecha="2026-06-09",
         bbox=(-7.19, 37.335, -6.90, 37.575), paisaje="llanura costera: eucalipto, pinar y cultivos", control="2026-05-27"),
    dict(id="aragon-2026", ems="EMSR896", productos=["AOI01_DEL_M1"], fecha="2026-07-18",
         bbox=(-1.225, 42.20, -0.89, 42.46), paisaje="secano cerealista y matorral (Cinco Villas)", control="2026-07-06"),
    dict(id="castellon-2026", ems="EMSR905", productos=["AOI01_DEL_M4"], fecha="2026-07-30",
         bbox=(-0.41, 39.77, -0.115, 40.01), paisaje="sierra mediterránea costera: alcornoque, pinar y matorral", control="2026-07-23"),
    dict(id="trancoso-2025", ems="EMSR831", productos=["AOI01_DEL_M0"], fecha="2025-08-11",
         bbox=(-7.52, 40.635, -7.165, 40.96), paisaje="meseta granítica: pinar, matorral y pasto (Portugal)", control="2025-08-03"),
    dict(id="ferreruela-2025", ems="EMSR837", productos=["AOI06_DEL_M0"], fecha="2025-08-16",
         bbox=(-6.255, 41.66, -5.99, 41.905), paisaje="secano y matorral de la meseta (Zamora)", control="2025-07-31"),
    dict(id="varnavas-2024", ems="EMSR746", productos=["AOI01_DEL_M0"], fecha="2024-08-12",
         bbox=(23.835, 37.975, 24.01, 38.275), paisaje="pinar periurbano del Ática (Grecia)", control="2024-08-02"),
    dict(id="evros-2023", ems="EMSR686", productos=["AOI01_DEL_M0"], fecha="2023-08-20",
         bbox=(25.79, 40.76, 26.195, 41.03), paisaje="pinar y encinar de montaña baja, costa (Grecia)", control="2023-08-05"),
    dict(id="tenerife-2023", ems="EMSR685", productos=["AOI01_DEL_M0"], fecha="2023-08-18",
         bbox=(-16.53, 28.31, -16.325, 28.475), paisaje="pinar canario sobre suelo volcánico, montaña", control="2023-08-08"),
]

# Sierra Oeste, medida igual, como referencia EN MUESTRA (los umbrales de F1 se ajustaron con ella). Sus escenas
# y EMS son los de siempre (docs/preparacion.md §4); sus casos los genera generar_todos.sh en la carpeta de R16.
REPO = Path(__file__).resolve().parents[3]
INCENDIOS += [
    dict(id="sierra-oeste-24jul", ems="EMSR900", productos=["AOI03_DEL_M0"], fecha="2026-07-24",
         bbox=(-4.95, 40.15, -4.05, 40.60), paisaje="Sierra Oeste, EN MUESTRA: pinar, encinar, pasto y embalses",
         control="2026-07-16", escenas_dir=str(REPO / "data/external/sentinel2/sierra-oeste-2026"),
         ems_dir=str(REPO / "data/external/ems-emsr900"), casos_id="sierra-oeste", en_muestra=True),
    dict(id="sierra-oeste-26jul", ems="EMSR900", productos=["AOI02_DEL_M2", "AOI03_DEL_M2"], fecha="2026-07-26",
         bbox=(-4.95, 40.15, -4.05, 40.60), paisaje="Sierra Oeste, EN MUESTRA (26 jul, S2B)",
         control="2026-07-16", escenas_dir=str(REPO / "data/external/sentinel2/sierra-oeste-2026"),
         ems_dir=str(REPO / "data/external/ems-emsr900"), casos_id="sierra-oeste", en_muestra=True),
]

# La escena de cada día, cuando un día trae dos satélites: el de la hora de EMS o el menos nuboso.
SATELITE = {("huelva-2026", "evento"): "S2B", ("sierra-oeste-24jul", "control"): "S2A",
            ("sierra-oeste-26jul", "evento"): "S2B", ("sierra-oeste-26jul", "control"): "S2A"}
DATOS = Path(__file__).resolve().parents[3] / "data/external/r16-generalizacion"


def escena(f, dia):
    """Carpeta de la escena del `dia` ("evento" o "control") del incendio `f`."""
    fecha = f["fecha"] if dia == "evento" else f["control"]
    sat = SATELITE.get((f["id"], dia), "")
    base = Path(f["escenas_dir"]) if "escenas_dir" in f else DATOS / "escenas" / f["id"]
    (carpeta,) = sorted(base.glob(f"{fecha}_*{sat}"))
    return carpeta


def casos(f, dia):
    """Carpeta con los casos de formato de esa escena."""
    e = escena(f, dia)
    return DATOS / "casos" / f.get("casos_id", f["id"]) / e.name
