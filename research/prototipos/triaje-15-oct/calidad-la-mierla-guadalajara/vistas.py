# Vistas reducidas de las tres imágenes de La Mierla para mirarlas.
from pathlib import Path
from PIL import Image
D = Path("data/reto/la-mierla-guadalajara")
O = Path("/tmp/triaje-15-oct/calidad-la-mierla-guadalajara")
for tag in ["SWIR", "True_color", "Wildfires"]:
    im = Image.open(D / f"2026-07-21-00_00_2026-07-21-23_59_Sentinel-2_L2A_{tag}.jpg").convert("RGB")
    im.resize((1600, round(1546 * 1600 / 2500)), Image.LANCZOS).save(O / f"00_{tag.lower()}_1600.png")
print("ok")
