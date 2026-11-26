"""R26: qué quema real quitan R20 y R22 el 23 jul (verdad de EMS de la misma adquisición, que ninguna regla usó).

Por trozo quitado que toca el quemado de EMS del día: tamaño, parte dentro de EMS, percentil 10 del NBR (R20),
cuantil 0,9 del BAI (R22), si hay fuego activo en la escena, y una miniatura True Color + SWIR: el trozo quitado
en amarillo, el resto del área quemada en cian y el quemado de EMS del día en magenta.

Uso: cd backend && uv run python ../research/prototipos/r26-revision/diagnostico_23jul.py [formato…]
"""

import json
import sys

import comun
import numpy as np
import r20_regla
import r22_reglas
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

MINIS = comun.AQUI / "miniaturas"


def miniatura(c, trozo, nombre, margen=40, otras=()):
    """True Color y SWIR con el borde del trozo quitado (amarillo) y de `otras`: [(máscara, color)]."""
    filas, cols = np.nonzero(trozo)
    r0, r1 = max(filas.min() - margen, 0), min(filas.max() + margen, trozo.shape[0])
    c0, c1 = max(cols.min() - margen, 0), min(cols.max() + margen, trozo.shape[1])
    imgs = []
    for capa in ("true_color", "swir"):
        p = next(c.folder.glob(f"{capa}.*"))
        im = np.asarray(Image.open(p).convert("RGB"))[r0:r1, c0:c1].copy()
        for m, color in (*otras, (trozo, (255, 255, 0))):
            sub = m[r0:r1, c0:c1]
            im[sub & ~ndi.binary_erosion(sub)] = color
        imgs.append(Image.fromarray(im))
    w, h = imgs[0].size
    lienzo = Image.new("RGB", (2 * w + 4, h), "white")
    lienzo.paste(imgs[0], (0, 0))
    lienzo.paste(imgs[1], (w + 4, 0))
    escala = max(1, 240 // max(h, 1))
    lienzo = lienzo.resize((lienzo.width * escala, h * escala), Image.NEAREST)
    ImageDraw.Draw(lienzo).text((4, 4), nombre, fill=(255, 255, 255))
    MINIS.mkdir(exist_ok=True)
    lienzo.save(MINIS / f"{nombre}.png")


def main(formatos):
    out = {}
    for formato in formatos:
        c = comun.cargar("23jul", formato)
        d = c.dets["burned_area"]
        fire = c.dets["active_fire"].mask
        _, _, t = comun.verdad(c)
        ref = t["burned"] & t["domain"]
        b = c.scene.bands
        s = b["B8A"] + b["B12"]
        nbr = np.divide(b["B8A"] - b["B12"], s, out=np.zeros_like(s), where=s > 0)
        bai = r22_reglas.bai(b)
        quitas = {
            "r20": r20_regla.trozo_debil(d.mask, fire, b)[1],
            "r22": d.mask
            & ~r22_reglas.trozo_sin_carbon_semilla_cerca(b, c.scene.valid, c.scene.filter_scale_m, fire, d.mask)[1],
        }
        lab, _ = ndi.label(d.mask, np.ones((3, 3), bool))
        filas = []
        for regla, q in quitas.items():
            for k in np.unique(lab[q & ref]):
                tr = lab == k
                fila = {
                    "regla": regla,
                    "trozo_ha": round(float(tr.sum()) * c.px_ha, 2),
                    "ems_dia_ha": round(float((tr & ref).sum()) * c.px_ha, 2),
                    "nbr_p10": round(float(np.quantile(nbr[tr], 0.1)), 3),
                    "nbr_mediana": round(float(np.median(nbr[tr])), 3),
                    "bai_q90": round(float(np.quantile(bai[tr], 0.9)), 1),
                    "probable_px": int((d.level[tr] == 3).sum()),
                    "fuego_en_escena_px": int(fire.sum()),
                }
                filas.append(fila)
        filas.sort(key=lambda f: -f["ems_dia_ha"])
        for i, f in enumerate(filas[:2]):
            k = None
            for kk in np.unique(lab[quitas[f["regla"]] & ref]):
                if round(float(((lab == kk) & ref).sum()) * c.px_ha, 2) == f["ems_dia_ha"]:
                    k = kk
                    break
            if k is not None and f["ems_dia_ha"] >= 2:
                miniatura(
                    c,
                    lab == k,
                    f"23jul-{formato}-{f['regla']}-{i}",
                    otras=((ref, (255, 0, 255)), (d.mask & (lab != k), (0, 255, 255))),
                )
        out[formato] = filas
        print(formato, json.dumps(filas[:6], ensure_ascii=False), flush=True)
    (comun.SALIDA / "diagnostico_23jul.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:] or ["60m", "jpg", "png-lineal"])
