# /// script
# dependencies = ["numpy", "rasterio>=1.4", "shapely>=2", "pyproj", "scipy", "pillow>=10"]
# ///
"""R15: recálculo independiente de E1 y experimento 3×3, sin leer resultados guardados.

    uv run research/prototipos/r5-falsos-positivos/auditoria.py
    uv run research/prototipos/r5-falsos-positivos/auditoria.py --media3
"""
import json
import math
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from scipy import ndimage as ndi

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import comun

OCHO = np.ones((3, 3), bool)


def fuego_independiente(c, umbral=0.30, destello=True):
    """Regla de R01 escrita directamente; dos crecimientos y criba en ocho vecinos."""
    b12, b8a = (np.asarray(c.b[b], dtype="float64") for b in ("B12", "B8A"))
    validos = np.isfinite(b12) & np.isfinite(b8a) & (b12 >= 0) & (b8a >= 0)
    cociente = np.divide(b12, b8a, out=np.full_like(b12, np.inf), where=validos & (b8a > 0))
    semilla = (b12 >= .35) & (cociente >= 4)
    if c.extra is not None:
        semilla |= c.extra.b12_255 & (c.b["B8A"] <= umbral)
    candidato = ((b12 >= .25) & (cociente >= 2)) | semilla
    semilla &= validos
    candidato &= validos
    mascara = semilla.copy()
    for _ in range(2):
        mascara |= ndi.binary_dilation(mascara) & candidato
    etiquetas, numero = ndi.label(mascara, OCHO)
    tamanos = np.bincount(etiquetas.ravel(), minlength=numero + 1)
    mascara &= tamanos[etiquetas] >= 2
    mascara &= c.valid
    if destello:
        reflejo = np.maximum.reduce([c.b[b] for b in ("B02", "B03", "B04")]) >= 1
        radio = math.ceil(40 / abs(c.T.a) - 1e-9)
        reflejo = ndi.binary_dilation(reflejo, OCHO, iterations=radio) if radio else reflejo
        etiquetas, _ = ndi.label(mascara, OCHO)
        mascara &= ~np.isin(etiquetas, np.unique(etiquetas[mascara & reflejo]))
    return mascara


def escenario1_independiente(c):
    """Agua, ancla de 5 km, carbón y cierre; operaciones sin llamar a cadena ni a sus filtros."""
    fuego = fuego_independiente(c)
    quemado = c.quemado & ((c.b["B8A"] + c.b["B12"]) >= .1)
    carbon = 1 / np.maximum((.1 - c.b["B04"]) ** 2 + (.06 - c.b["B8A"]) ** 2, 1e-6)
    etiquetas, numero = ndi.label(quemado, OCHO)
    if numero:
        tamanos = np.bincount(etiquetas.ravel())[1:]
        mayor = etiquetas == (1 + tamanos.argmax())
        proporcion = ndi.mean(carbon >= .3 * np.median(carbon[mayor]), etiquetas, np.arange(1, numero + 1))
        ancla = fuego | mayor | np.r_[False, (proporcion >= .5) & (tamanos * c.T.a**2 >= 300000)][etiquetas]
        cerca = ndi.distance_transform_edt(~ancla) * abs(c.T.a) <= 5000
        quemado &= np.isin(etiquetas, np.unique(etiquetas[quemado & cerca]))
        etiquetas, numero = ndi.label(quemado, OCHO)
        frente = np.isin(etiquetas, np.unique(etiquetas[quemado & fuego]))
        if frente.any():
            proporcion = ndi.mean(carbon >= .3 * np.median(carbon[frente]), etiquetas, np.arange(1, numero + 1))
            quemado &= ~np.isin(etiquetas, 1 + np.flatnonzero(proporcion < .5)) | frente
    radio = round(40 / abs(c.T.a))
    cierre = (quemado | ndi.binary_closing(quemado, OCHO, iterations=radio)) & c.valid if radio else quemado
    return quemado, cierre, fuego


def contar(c, quemado, fuego):
    """Conteos de píxeles y distancias punto-rectángulo; no usa los evaluadores ni JSON de R05."""
    t = comun.verdad(c.clave, c.k)
    dominio, referencia = t["domain"], t["burned"]
    tp = np.count_nonzero(quemado & referencia & dominio)
    fp = np.count_nonzero(quemado & ~referencia & dominio)
    fn = np.count_nonzero(~quemado & referencia & dominio)
    pixeles = np.argwhere(fuego & dominio)
    distancias = [float(np.linalg.norm(np.maximum(np.abs(pixeles - punto) - .5, 0) *
                                    t.get("px_size_m", (t["px_m"], t["px_m"])), axis=1).min())
                 if len(pixeles) else math.inf for punto in t["flames_px"]]
    fuera = comun.fuera_de_ems(c.escena, k=c.k)
    return dict(tp=int(tp), fp=int(fp), fn=int(fn), iou=float(tp/(tp+fp+fn)), ce=float(fp/(tp+fp)), oe=float(fn/(tp+fn)),
                fp_fuera_ha=round(float(np.count_nonzero(quemado & fuera) * t["px_m"]**2 / 1e4), 1),
                llamas=f"{sum(d <= 40 for d in distancias)}/{len(distancias)}",
                falso_fuego_px=int((fuego & fuera).sum()))


def contexto_media(ev, entrada):
    """Media móvil de reflectancia 3×3 antes del muestreo central; conserva la simulación oficial."""
    e = comun.escena(comun.EVENTOS[ev][0])
    r = {b: comun.reducir(ndi.uniform_filter(v, size=3, mode="nearest"), 3) for b, v in e.r.items()}
    c = comun.contexto(ev, entrada)
    reducida = SimpleNamespace(r=r, valid=c.valid)
    bandas, extra = comun.escenario1(reducida, 92 if entrada == "jpg60" else None)
    return SimpleNamespace(**vars(c) | dict(b=bandas, extra=extra, quemado=comun.quemado_nbr(bandas) & c.valid,
                                           fuego=comun.fuego_benchmark(bandas, extra.b12_255) & c.valid))


def medir(media=False):
    resultados = {}
    for ev in comun.EVENTOS:
        for entrada in (("png60", "jpg60") if media else ("png",)):
            for metodo in (("vecino", "media3") if media else ("nativo",)):
                c = contexto_media(ev, entrada) if metodo == "media3" else comun.contexto(ev, entrada)
                q, cierre, f = escenario1_independiente(c)
                filas = {"ingenuo": contar(c, c.quemado, c.fuego), "filtros": contar(c, q, f),
                         "cierre": contar(c, cierre, f)}
                clave = f"{ev} {entrada} {metodo}"
                resultados[clave] = filas
                print(clave, json.dumps(filas, ensure_ascii=False), flush=True)
                del c, q, cierre, f
                comun.contexto.cache_clear()
        comun.escena.cache_clear()
    return resultados


if __name__ == "__main__":
    inicio = time.perf_counter()
    resultado = medir("--media3" in sys.argv)
    if "--media3" in sys.argv:
        (AQUI / "resultados_media3.json").write_text(json.dumps(resultado, ensure_ascii=False, indent=1) + "\n")
    print(f"Tiempo: {time.perf_counter() - inicio:.2f} s")
