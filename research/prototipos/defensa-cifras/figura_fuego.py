"""El fuego activo de un análisis (cian) sobre la SWIR, con los frentes (magenta) y las llamas activas (amarillo) de EMS.

Uso (desde backend/, tras `cifras.py`):
  uv run python ../research/prototipos/defensa-cifras/figura_fuego.py SLUG ACTIVACION PRODUCTO SALIDA.jpg \
      [--out /tmp/defensa-cifras] [--recorte x0,y0,x1,y1] [--ancho 1400]
"""

import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw
from pyproj import Transformer
from rasterio.transform import Affine

REPO = Path(__file__).resolve().parents[3]

p = argparse.ArgumentParser()
p.add_argument("slug")
p.add_argument("activation")
p.add_argument("product")
p.add_argument("output")
p.add_argument("--out", default="/tmp/defensa-cifras")
p.add_argument("--recorte")
p.add_argument("--ancho", type=int, default=1400)
args = p.parse_args()

pair = next(
    q for q in json.loads((REPO / "data/reto/par-oficial.json").read_text()) if q["slug"] == args.slug
)
A = json.loads((Path(args.out) / args.slug / "analysis.json").read_text())
geo = A["georeference"]
inv = ~Affine(*geo["transform"])
to_img = Transformer.from_crs("OGC:CRS84", geo["crs"], always_xy=True)
img = Image.open(REPO / "data/reto" / pair["swir"]).convert("RGB")
draw = ImageDraw.Draw(img)
for layer in A["layers"]:
    if layer["kind"] != "active_fire":
        continue
    for feature in layer["contours"]["pixel"]["features"]:
        g = feature["geometry"]
        for poly in g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]:
            draw.line([tuple(xy) for xy in poly[0]], fill=(0, 255, 255), width=2)
folder = REPO / "data/external" / f"ems-{args.activation.lower()}" / args.product
for name, color in (("observedEventL", (255, 0, 255)), ("observedEventP", (255, 255, 0))):
    path = next(folder.glob(f"*_{name}_v1.json"), None)
    for feature in json.loads(path.read_text())["features"] if path else []:
        g = feature["geometry"]
        if g["type"] == "Point":
            c, r = inv * to_img.transform(*g["coordinates"])
            draw.ellipse([c - 6, r - 6, c + 6, r + 6], outline=color, width=2)
            continue
        for line in g["coordinates"] if g["type"] == "MultiLineString" else [g["coordinates"]]:
            draw.line([inv * to_img.transform(*xy) for xy in line], fill=color, width=2)
if args.recorte:
    img = img.crop(tuple(int(v) for v in args.recorte.split(",")))
img = img.resize((args.ancho, round(img.height * args.ancho / img.width)), Image.LANCZOS)
img.save(args.output, quality=85)
print(args.output, img.size)
