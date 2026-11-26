"""Miniaturas (lado mayor 2000 px) de los pares de Niebla y La Mierla, en /tmp/triaje-15-oct/generalizacion/."""
from pathlib import Path
from PIL import Image

RETO = Path("data/reto")
OUT = Path("/tmp/triaje-15-oct/generalizacion")
for zona in ["niebla-huelva", "la-mierla-guadalajara"]:
    for f in sorted((RETO / zona).glob("*.jpg")):
        im = Image.open(f)
        print(zona, f.name, im.size, im.mode)
        tipo = f.stem.split("_L2A_")[1]
        im.thumbnail((1250, 1250))
        im.save(OUT / f"{zona}-{tipo}-1250.png")
