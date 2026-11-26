"""Cuánto cuesta una biblioteca más grande: la de main (3 escenas) más las nuestras (60 m), en este orden.

Registra cada par oficial contra la lista entera y da el tiempo, los intentos y en qué escena se para.
Usa los .npz ya preparados: los de main (data/external/reference_library) y los de /tmp/triaje-15-oct.
"""

import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image
from wildfire.registration import library as L
from wildfire.registration.search import register

RETO = Path("data/reto")
NUESTRA = Path("/tmp/triaje-15-oct/generalizacion/reference_library")
propias = [L.LibraryEntry(n, "x", "x", s) for n, s in [
    ("La Mierla 6 jul S2B 60m", "la-mierla-2026-60m/2026-07-06_S2B"),
    ("Niebla 5 ago S2A 60m", "niebla-2026-60m/2026-08-05_S2A"),
    ("La Mierla 21 jul 60m", "la-mierla-2026-60m/2026-07-21_S2C"),
    ("Niebla 8 ago S2B 60m", "niebla-2026-60m/2026-08-08_S2B"),
] if (NUESTRA / L.LibraryEntry(n, "x", "x", s).file_name).exists()]
main = L.load_library()
assert not isinstance(main, L.LibraryNotPrepared), main
nuestra = L.load_library(propias, NUESTRA)
assert not isinstance(nuestra, L.LibraryNotPrepared), nuestra
solo = sys.argv[1:] or None
for orden, lib in [("main + nuestras", (*main, *nuestra)), ("solo las de antes del fuego", tuple(s for s in nuestra if "6 jul" in s.name or "5 ago" in s.name))]:
    for zona in ["niebla-huelva", "la-mierla-guadalajara", "madrid-avila"]:
        if solo and zona not in solo:
            continue
        tc = np.asarray(Image.open(next((RETO / zona).glob("*True_color.jpg"))).convert("RGB"))
        sw = np.asarray(Image.open(next((RETO / zona).glob("*SWIR.jpg"))).convert("RGB"))
        t = time.perf_counter()
        r = register(tc, sw, lib)
        dt = time.perf_counter() - t
        fin = (f"acepta {r.reference_scene} ({r.image}, {r.inliers} inliers, residuo {r.residual_m:.1f} m)"
               if hasattr(r, "residual_m") else f"rechaza: {r.reason}")
        intentos = ", ".join(f"{a.reference_scene}/{a.image}={a.inliers}" for a in r.attempts)
        print(f"[{orden}, {len(lib)} escenas] {zona}: {dt:.1f} s, {len(r.attempts)} intentos -> {fin}\n    {intentos}")
