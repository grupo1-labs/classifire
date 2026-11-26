"""Miniaturas del catálogo de R16: True Color y SWIR (png-lineal) de los trozos sobrantes más grandes, con su caja
en amarillo. Por incendio, el mayor trozo de cada explicación (del día de EMS y del control), hasta `--por`, y como
mucho 40 en total (regla de la noche).

Uso, desde la raíz del repo:
    backend/.venv/bin/python research/prototipos/r16-generalizacion/miniaturas.py [resultados.json]
Escribe research/prototipos/r16-generalizacion/miniaturas/*.jpg y miniaturas.json (qué es cada una).
"""
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
from incendios import INCENDIOS, casos  # noqa: E402

LADO = 150  # px de cada mitad
MAX = 40


def recorte(ruta, caja, margen):
    im = Image.open(ruta).convert("RGB")
    r0, c0, r1, c1 = caja
    cy, cx = (r0 + r1) / 2, (c0 + c1) / 2
    half = max(r1 - r0, c1 - c0, 30) / 2 + margen
    box = (int(cx - half), int(cy - half), int(cx + half), int(cy + half))
    sub = im.crop(box)
    k = LADO / sub.width
    sub = sub.resize((LADO, LADO), Image.Resampling.LANCZOS)
    d = ImageDraw.Draw(sub)
    d.rectangle(((c0 - box[0]) * k - 1, (r0 - box[1]) * k - 1, (c1 + 1 - box[0]) * k, (r1 + 1 - box[1]) * k),
                outline=(255, 230, 0))
    return sub


def main():
    filas = json.loads(Path(sys.argv[1] if len(sys.argv) > 1 else AQUI / "resultados.json").read_text())
    por = int(sys.argv[2]) if len(sys.argv) > 2 else 4
    out = AQUI / "miniaturas"
    out.mkdir(exist_ok=True)
    for vieja in (x for x in out.glob("*.jpg") if not x.name.startswith("vista_")):
        vieja.unlink()
    indice, n = [], 0
    for f in (x for x in INCENDIOS if not x.get("en_muestra")):  # Sierra Oeste ya tiene las suyas en R05
        elegidos = []
        for dia in ("evento", "control"):
            fila = next((x for x in filas if x["incendio"] == f["id"] and x["dia"] == dia
                         and x["caso"] == "png-lineal" and x["escala"] is None), None)
            if not fila:
                continue
            vistos = set()
            for t in sorted(fila["trozos"], key=lambda t: -t["ha"]):
                clave = t["explicacion"]
                cerca = any(abs(t["lat"] - u["lat"]) < 0.005 and abs(t["lon"] - u["lon"]) < 0.006 for _, u in elegidos)
                if clave in vistos or cerca:  # un tipo por día, y no el mismo sitio el día de EMS y en el control
                    continue
                vistos.add(clave)
                elegidos.append((dia, t))
        elegidos.sort(key=lambda x: -x[1]["ha"])
        for dia, t in elegidos[:por]:
            if n >= MAX:
                break
            carpeta = casos(f, dia) / "png-lineal"
            tc, sw = (recorte(carpeta / f"{k}.png", t["caja"], 25) for k in ("true_color", "swir"))
            im = Image.new("RGB", (2 * LADO + 4, LADO), "white")
            im.paste(tc, (0, 0))
            im.paste(sw, (LADO + 4, 0))
            nombre = f"{f['id']}_{dia}_{n:02d}.jpg"
            im.save(out / nombre, quality=82)
            indice.append(dict(archivo=nombre, incendio=f["id"], dia=dia, **{k: t[k] for k in
                          ("zona", "explicacion", "wc", "ha", "posible", "lon", "lat", "dnbr")}))
            n += 1
    (AQUI / "miniaturas.json").write_text(json.dumps(indice, indent=1, ensure_ascii=False))
    print(n, "miniaturas")


if __name__ == "__main__":
    main()
