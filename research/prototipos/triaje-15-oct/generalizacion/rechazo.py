"""Tiempo de un rechazo: La Mierla contra main (3 escenas) + las dos de Niebla (sin ninguna de La Mierla)."""
import time
from pathlib import Path
import numpy as np
from PIL import Image
from wildfire.registration import library as L
from wildfire.registration.search import register

RETO = Path("data/reto/la-mierla-guadalajara")
N = Path("/tmp/triaje-15-oct/generalizacion/reference_library")
lib = (*L.load_library(), *L.load_library([L.LibraryEntry("Niebla 5 ago S2A 60m", "x", "x", "niebla-2026-60m/2026-08-05_S2A"),
                                            L.LibraryEntry("Niebla 8 ago S2B 60m", "x", "x", "niebla-2026-60m/2026-08-08_S2B")], N))
tc = np.asarray(Image.open(next(RETO.glob("*True_color.jpg"))).convert("RGB"))
sw = np.asarray(Image.open(next(RETO.glob("*SWIR.jpg"))).convert("RGB"))
for _ in range(2):
    t = time.perf_counter(); r = register(tc, sw, lib); dt = time.perf_counter() - t
    print(f"{len(lib)} escenas: {dt:.2f} s, {len(r.attempts)} intentos, {getattr(r, 'reason', 'aceptada')}; max inliers {max(a.inliers for a in r.attempts)}")
