"""R06: máscara espectral y geometría sin coordenadas ni meteorología.

Todos los ángulos son horarios desde arriba de la imagen. Solo son rumbos
geográficos tras comprobar orientación y métrica del píxel.
"""

import sys
from pathlib import Path
import numpy as np
from scipy import ndimage as ndi

PROTOTIPOS = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(PROTOTIPOS / "r5-falsos-positivos"), str(PROTOTIPOS / "r1-render")]
from humo import recta_despejada as recta_r05  # R05, sin ejecutar sus experimentos.
import render


def recta_despejada(b, validos, paso=4):
    """Ajuste de R05: omite no finitos y tramos vacíos; no inventa una recta sin datos."""
    return recta_r05(b, validos, paso)


def hot(b, validos):
    """Residuo azul vertical inspirado en HOT; no es la distancia ortogonal."""
    a, m = recta_despejada(b, validos)
    return b["B02"] - (a + m * b["B04"])


def diferencia(a, b):
    return float(abs((float(a) - float(b) + 180) % 360 - 180))


def rumbo(este, sur):
    if este == 0 and sur == 0:
        return None
    return float(np.degrees(np.arctan2(este, -float(sur))) % 360)


def media_circular(angulos, pesos=None):
    if not len(angulos) or (pesos is not None and np.sum(pesos) == 0):
        return None, 0.0
    a = np.deg2rad(angulos)
    z = np.average(np.exp(1j * a), weights=pesos)
    if abs(z) < 1e-12:
        return None, float(abs(z))
    return float(np.degrees(np.angle(z)) % 360), float(abs(z))


def clasificar(b, validos, campo=None, relativo=False):
    """Umbrales exploratorios: nube de agua brillante en SWIR; hielo visible opaco.

    El modo relativo usa DN/255 y recta despejada propia: no interpreta reflectancia.
    Las zonas ambiguas se conservan como candidatas, nunca se llaman nube por SCL.
    """
    if campo is None:
        campo = hot(b, validos)
    rojo, verde, azul = (b[n] for n in ("B04", "B03", "B02"))
    ir, cercano = b["B12"], b["B8A"]
    visible = np.minimum(np.minimum(rojo, verde), azul)
    escala = 2.5 if relativo else 1
    agua = (visible > 0.23 * escala) & (ir > 0.26 * escala) & (cercano > 0.3 * escala)
    hielo = (visible > 0.32 * escala) & (cercano > 0.34 * escala) & (ir < 0.7 * cercano) & ~agua
    nube = validos & (agua | hielo)
    umbral = 0.05 if not relativo else 0.125
    candidato = validos & (campo > umbral) & ~nube
    return {
        "humo": candidato,
        "nube": nube,
        "agua": agua & validos,
        "hielo": hielo & validos,
        "campo": campo,
        "umbral": umbral,
    }


def fuego_activo(b, swir=None, composicion="B12-B8A-B04"):
    """Semillas SWIR conservadoras: saturación sola no demuestra fuego.

    B12/B8A >= 2, B12 >= .35; exige rojo SWIR mayor que visible.
    La variante sin B04 usa el azul SWIR (B8A) como denominador.
    """
    rojo, cercano = b["B12"], b["B8A"]
    f = (rojo >= 0.35) & (rojo > 2 * cercano) & (rojo > 1.7 * b["B04"])
    if swir is not None:
        indice = 2 if composicion == "B12-B11-B8A" else 1
        r, g = swir[..., 0].astype(float), swir[..., indice].astype(float)
        f |= (r >= 250) & (r > 1.7 * g) & (b["B04"] < 0.23)
    return f


def estimar_pluma(densidad, mascara, fuego):
    """Compara PCA, centro de masas y estrías; recomienda desplazamiento del centro.

    El centro del frente asociado es la media de sus píxeles, no su extremo.
    La incertidumbre es sensibilidad geométrica, no un intervalo probabilístico.
    """
    finitos = np.isfinite(densidad)
    mascara = np.asarray(mascara, bool) & finitos
    densidad = np.where(finitos, densidad, 0)
    y, x = np.nonzero(mascara)
    fy, fx = np.nonzero(fuego)
    if len(x) < 10 or not len(fx):
        return None
    pesos = np.maximum(densidad[mascara], 1e-6).astype(float)
    origen = np.array([fx.mean(), fy.mean()])
    puntos = np.column_stack([x, y])
    centro = np.average(puntos, axis=0, weights=pesos)
    vector = centro - origen
    if np.linalg.norm(vector) < 2:
        return None
    angulo = rumbo(*vector)
    q = puntos - centro
    cov = (q.T * pesos) @ q / pesos.sum()
    valores, vectores = np.linalg.eigh(cov)
    eje = vectores[:, -1]
    if eje @ vector < 0:
        eje = -eje
    pca = rumbo(*eje)
    # Tensor de estructura: el autovector menor es tangente a las estrías.
    suavizado = ndi.gaussian_filter(densidad.astype(np.float32), 1)
    gy, gx = np.gradient(suavizado)
    interior = ndi.binary_erosion(mascara, iterations=2)
    w = np.where(interior, np.maximum(densidad, 0), 0)
    tensor = np.array([[np.sum(w * gx * gx), np.sum(w * gx * gy)], [np.sum(w * gx * gy), np.sum(w * gy * gy)]])
    tv, te = np.linalg.eigh(tensor)
    estria = te[:, 0]
    if estria @ vector < 0:
        estria = -estria
    angulo_tensor = rumbo(*estria)
    coherencia = float((tv[1] - tv[0]) / max(tv.sum(), 1e-12))
    # Sectores desde el centro del frente: dispersión de apertura, no error del promedio.
    desplazamientos = puntos - origen
    angulos = np.degrees(np.arctan2(desplazamientos[:, 0], -desplazamientos[:, 1])) % 360
    desvios = (angulos - angulo + 180) % 360 - 180
    apertura = float(np.percentile(desvios, 90) - np.percentile(desvios, 10))
    distancias = np.linalg.norm(desplazamientos, axis=1)
    limites = np.percentile(distancias, [10, 45, 80])
    tramos = []
    for inferior, superior in zip(limites[:-1], limites[1:]):
        seleccion = (distancias >= inferior) & (distancias < superior)
        if not seleccion.any():
            tramos.append(None)
            continue
        desplazamiento = np.average(desplazamientos[seleccion], axis=0, weights=pesos[seleccion])
        tramos.append(rumbo(*desplazamiento))
    discrepancia = max(diferencia(angulo, pca), diferencia(angulo, angulo_tensor))
    return {
        "rumbo_grados": angulo,
        "viento_desde_grados": (angulo + 180) % 360,
        "pca_grados": pca,
        "tensor_grados": angulo_tensor,
        "coherencia_tensor": coherencia,
        "desacuerdo_estimadores_grados": discrepancia,
        "incertidumbre_grados": max(30.0, min(90.0, discrepancia)),
        "rumbo_cerca_lejos_grados": tramos,
        "curvatura_grados": diferencia(*tramos) if all(t is not None for t in tramos) else None,
        "apertura_80_grados": apertura,
        "elongacion": float(np.sqrt(valores[1] / max(valores[0], 1e-9))),
        "foco_xy": origen.tolist(),
        "centro_xy": centro.tolist(),
        "pixeles_humo": int(len(x)),
        "pixeles_fuego": int(len(fx)),
        "peso": float(pesos.sum()),
    }


def analizar_campos(campo, fuego, nubes, umbral=0.05, radio=24, minimo=1000):
    """Une humo denso próximo; exige un frente a radio píxeles del objeto.

    Se opera en la malla de trabajo reducida. No hay posiciones ni direcciones prefijadas.
    """
    permitidos = np.isfinite(campo) & ~np.asarray(nubes, bool)
    semilla = (campo > umbral) & permitidos
    limpia = ndi.binary_opening(semilla, iterations=1)
    cerrada = ndi.binary_closing(limpia, iterations=3) & permitidos
    etiquetas, n = ndi.label(cerrada)
    objetos = ndi.find_objects(etiquetas)
    plumas, conservada = [], np.zeros_like(semilla)
    for i, ventana in enumerate(objetos, 1):
        if ventana is None:
            continue
        if np.count_nonzero(etiquetas[ventana] == i) < minimo:
            continue
        margen = radio + 4
        filas = slice(max(0, ventana[0].start - margen), min(campo.shape[0], ventana[0].stop + margen))
        columnas = slice(max(0, ventana[1].start - margen), min(campo.shape[1], ventana[1].stop + margen))
        region = (filas, columnas)
        m = etiquetas[region] == i
        cerca = ndi.distance_transform_edt(~m) <= radio
        f = fuego[region] & cerca
        if f.sum() < 3:
            continue
        p = estimar_pluma(campo[region], m, f)
        if p is None:
            continue
        for clave in ("foco_xy", "centro_xy"):
            p[clave][0] += columnas.start
            p[clave][1] += filas.start
        p["etiqueta"] = i
        plumas.append(p)
        conservada[region] |= m
    plumas.sort(key=lambda p: p["peso"], reverse=True)
    fragmentos = []
    if plumas:
        limite = plumas[0]["peso"] * 0.05
        fragmentos = [p for p in plumas if p["peso"] < limite]
        plumas = [p for p in plumas if p["peso"] >= limite]
    if plumas:
        angulo, r = media_circular([p["rumbo_grados"] for p in plumas], [p["peso"] for p in plumas])
    else:
        angulo, r = None, None
    return {
        "estado": "pluma" if plumas else "sin pluma",
        "plumas": plumas,
        "consenso_grados": angulo,
        "resultante": r,
        "mascara": conservada,
        "fragmentos": fragmentos,
    }


def analizar_rgb(tc, swir, composicion="B12-B8A-B04", forzar_relativo=False, maximo=1300):
    """Entrada F1: arrays RGB alineados; reducción antes de invertir y segmentar."""
    forma_nativa = tc.shape[:2]
    paso = max(1, int(np.ceil(max(tc.shape[:2]) / maximo)))
    # Incluye el último bloque parcial aunque no alcance el centro nominal del bloque.
    filas, columnas = [np.minimum(np.arange(0, n, paso) + paso // 2, n - 1) for n in forma_nativa]
    tc, sw = tc[filas[:, None], columnas], swir[filas[:, None], columnas]
    validos = (tc > 0).any(-1) & (sw > 0).any(-1)
    rt, rs, detalle = render.detectar_render(tc, sw)
    # Con otra composición no existe la redundancia B04: debe declararse en el triaje.
    relativo = forzar_relativo or rt == "desconocido" or composicion == "B12-B11-B8A"
    if relativo:
        rgb = tc.astype(np.float32) / 255
    else:
        rgb = render.RENDERS[rt][1](tc)[0].astype(np.float32)
    # Lineal y HCV son idénticos bajo DN235. En el desconocido no se recupera lo saturado.
    infrarrojo = (
        sw.astype(np.float32) / 637.5
        if relativo
        else render.RENDERS[rs if rs != "desconocido" else "lineal"][1](sw)[0].astype(np.float32)
    )
    b = {n: rgb[..., i] for i, n in enumerate(("B04", "B03", "B02"))}
    indice = 2 if composicion == "B12-B11-B8A" else 1
    b.update(B12=infrarrojo[..., 0], B8A=infrarrojo[..., indice])
    if relativo:
        b_clase = {**b, "B12": b["B12"] * 2.5, "B8A": b["B8A"] * 2.5}
    else:
        b_clase = b
    c = clasificar(b_clase, validos, relativo=relativo)
    b_fuego = {**b, "B04": b["B04"] / 2.5 if relativo else b["B04"]}
    fuego = fuego_activo(b_fuego, sw, composicion) & validos
    r = analizar_campos(c["campo"], fuego, c["nube"], c["umbral"])
    r.update(
        paso=paso,
        render_tc=rt,
        render_swir=rs,
        relativo=relativo,
        detalle_render=detalle,
        campo=c["campo"],
        nube=c["nube"],
        fuego=fuego,
        candidato=c["humo"],
        tc=tc,
        bandas=b,
        validos=validos,
    )
    r["mascara_nativa"] = np.repeat(np.repeat(r["mascara"], paso, axis=0), paso, axis=1)[
        : forma_nativa[0], : forma_nativa[1]
    ]
    return r


def velocidad_corregida(desplazamiento_xy, altura_m, pixel_m=20, segundos=614.123):
    este, sur = np.array(desplazamiento_xy) * pixel_m - np.array([0.287, 0.068]) * altura_m
    return {
        "este_ms": float(este / segundos),
        "sur_ms": float(sur / segundos),
        "kmh": float(np.hypot(este, sur) / segundos * 3.6),
        "rumbo_grados": rumbo(este, sur),
    }


def altura_estacionaria(desplazamiento_xy, pixel_m=20):
    observado = np.array(desplazamiento_xy) * pixel_m
    paralaje = np.array([0.287, 0.068])
    altura = float(observado @ paralaje / (paralaje @ paralaje))
    return {"altura_m": altura, "residuo_m": float(np.linalg.norm(observado - altura * paralaje))}
