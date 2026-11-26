"""¿Se ve la escala en la nitidez? En la SWIR (R=B12 y G=B8A, de 20 m; B=B04, de 10 m) y en la True Color
(todo de 10 m): energía de alta frecuencia (varianza del laplaciano) de cada canal, en una ventana central."""
from pathlib import Path
import numpy as np, cv2
from PIL import Image

RETO = Path("data/reto")
ESCALA = {"madrid-avila": 12.35, "niebla-huelva": 12.8, "la-mierla-guadalajara": 24.3}
for zona, m in ESCALA.items():
    for tipo in ("SWIR", "True_color"):
        im = np.asarray(Image.open(next((RETO / zona).glob(f"*{tipo}.jpg"))).convert("RGB")).astype(np.float32)
        h, w = im.shape[:2]
        win = im[h // 2 - 600:h // 2 + 600, w // 2 - 900:w // 2 + 900] if h > 1300 else im
        v = [float(cv2.Laplacian(win[..., c], cv2.CV_32F).var()) for c in range(3)]
        # normalizada por la varianza de cada canal, para quitar el contraste
        vn = [vi / max(float(win[..., c].var()), 1e-6) for c, vi in enumerate(v)]
        print(f"{zona:22s} {m:5.1f} m/px {tipo:10s} lap/var R={vn[0]:.3f} G={vn[1]:.3f} B={vn[2]:.3f}  R/B={vn[0]/vn[2]:.2f} G/B={vn[1]/vn[2]:.2f}")
