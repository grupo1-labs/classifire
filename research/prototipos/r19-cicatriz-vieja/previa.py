"""R19: añade a cada .npz de datos.py el dNBR frente a la previa, medido con las bandas en bruto de las dos
fechas (es etiqueta, no rasgo: el escenario 1 no lo tiene).

Previa: 16 jul S2A en Sierra Oeste y 10 ago S2A en Tres Cantos. Con él, `clase2` reparte:
    viejo    EFFIS lejos de EMS y sin cambio desde la previa (dNBR < 0,1): cicatriz que ya estaba.
    ajeno    fuera de EMS, con dNBR ≥ 0,1: quemado nuevo de otro incendio (El Barraco que crece), es fresco.
El 16 jul (la previa misma) no cambia nada. Uso (desde backend/):
    uv run python ../research/prototipos/r19-cicatriz-vieja/previa.py
"""

import json
import sys
from pathlib import Path

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.warp import reproject

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
from datos import CLASES, OUT, REPO, carpeta, r09_ref

PREVIA = {"sierra-oeste-2026": "data/external/sentinel2/sierra-oeste-2026/2026-07-16_S2A/bandas.tif",
          "tres-cantos-2025": "data/external/sentinel2/tres-cantos-2025/2025-08-10_S2A/bandas.tif"}
CLASES2 = (*CLASES, "ajeno")


def nbr_en(path, T, crs, shape):
    with rasterio.open(REPO / path) as s:
        d = list(s.descriptions)
        out = []
        for b in ("B8A", "B12"):
            a = np.zeros(shape, np.float32)
            reproject(s.read(d.index(b) + 1).astype(np.float32), a, src_transform=s.transform, src_crs=s.crs,
                      dst_transform=T, dst_crs=crs, resampling=Resampling.average, src_nodata=0, dst_nodata=np.nan)
            out.append(a)
    n, s12 = out
    return (n - s12) / (n + s12)


def main():
    for p in sorted((OUT / "pix").glob("*.npz")):
        if p.stem.endswith(".previa") or (OUT / "pix" / f"{p.stem}.previa.npz").exists():
            continue
        fecha, nombre = p.stem.split("__")
        zona = "tres-cantos-2025" if fecha.startswith("tres") else "sierra-oeste-2026"
        folder = carpeta(fecha, nombre)
        caso = json.loads((folder / "caso.json").read_text())
        escena = caso.get("escena") or caso["escena_equivalente"]
        T, crs, shape = r09_ref.case_grid(folder)
        d = np.load(p)
        r, c = d["r"].astype(int), d["c"].astype(int)
        dnbr = (nbr_en(PREVIA[zona], T, crs, shape) - nbr_en(escena + "/bandas.tif", T, crs, shape))[r, c]
        clase = d["clase"].copy()
        if not fecha.endswith("07-16"):
            nuevo = np.nan_to_num(dnbr, nan=0) >= 0.1
            fuera = np.isin(clase, [CLASES.index("viejo"), CLASES.index("otro")])
            clase[fuera & nuevo] = CLASES2.index("ajeno")
        np.savez_compressed(OUT / "pix" / f"{p.stem}.previa.npz", dnbr=dnbr.astype(np.float16), clase2=clase)
        print(p.stem, {k: int((clase == i).sum()) for i, k in enumerate(CLASES2)}, flush=True)


if __name__ == "__main__":
    main()
