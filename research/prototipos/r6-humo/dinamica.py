"""R06: correlaciones de las dos pasadas; conserva picos rivales, incluido el suelo."""

import numpy as np
from scipy import ndimage as ndi
from scipy.fft import rfft2, irfft2, next_fast_len
from metodo import altura_estacionaria, velocidad_corregida


def correlacion_fase(antes, despues, maximo=360, cantidad=8, potencia=1, suavizar=0):
    """Picos de desplazamiento de antes a después, en (columna, fila).

    Ventana Hann, relleno al doble para evitar el retorno circular. La altura
    del pico no es una probabilidad ni una correlación de Pearson.
    """
    forma = tuple(next_fast_len(2 * n) for n in antes.shape)
    ventana = np.outer(np.hanning(antes.shape[0]), np.hanning(antes.shape[1]))
    a = rfft2((antes - antes.mean()) * ventana, s=forma)
    b = rfft2((despues - despues.mean()) * ventana, s=forma)
    producto = b * np.conj(a)
    if not np.isfinite(producto).all() or np.ptp(antes) == 0 or np.ptp(despues) == 0:
        return []
    espectro = producto / np.maximum(np.abs(producto), 1e-10) ** potencia
    superficie = np.fft.fftshift(irfft2(espectro, s=forma))
    if suavizar:
        superficie = ndi.gaussian_filter(superficie, suavizar)
    cy, cx = np.array(forma) // 2
    m = min(maximo, cy - 1, cx - 1)
    region = superficie[cy - m : cy + m + 1, cx - m : cx + m + 1].copy()
    picos = []
    for _ in range(cantidad):
        y, x = np.unravel_index(np.argmax(region), region.shape)
        valor = region[y, x]
        if not np.isfinite(valor) or valor <= 0:
            break
        picos.append({"dx_px": int(x - m), "dy_px": int(y - m), "pico": float(valor)})
        region[max(0, y - 6) : y + 7, max(0, x - 6) : x + 7] = -np.inf
    return picos


def medir_par(b, a, previa):
    """Recibe ventanas idénticas, a 20 m, de S2B (antes), S2A (después) y 16 jul.

    El HOT local se ajusta fuera, sobre toda la escena. Incluye tres escalas y
    un control de suelo. No fuerza ningún pico a coincidir con el viento.
    """
    ventanas = {
        "cerca": (slice(0, 768), slice(0, 768)),
        "medio": (slice(350, 1118), slice(150, 918)),
        "lejos": (slice(700, 1468), slice(300, 1068)),
    }
    resultados = {}
    for nombre, region in ventanas.items():
        hb, ha = b["HOT"][region], a["HOT"][region]
        pb, pa = b["B02"][region], a["B02"][region]
        p0 = previa["B02"][region]
        comun = (pb > 0) & (pa > 0)
        # Solo textura atmosférica densa; el suelo sigue como control explícito.
        mb = ndi.gaussian_filter(((hb > 0.05) & (pb - p0 > 0.06)).astype(float), 3)
        ma = ndi.gaussian_filter(((ha > 0.05) & (pa - p0 > 0.06)).astype(float), 3)
        campos = {
            "suelo_B12": (b["B12"][region], a["B12"][region]),
            "envolvente": (
                ndi.gaussian_filter(np.maximum(hb - 0.05, 0), 18),
                ndi.gaussian_filter(np.maximum(ha - 0.05, 0), 18),
            ),
            "textura_HOT": ((hb - ndi.gaussian_filter(hb, 12)) * mb, (ha - ndi.gaussian_filter(ha, 12)) * ma),
            "textura_B02": ((pb - ndi.gaussian_filter(pb, 12)) * mb, (pa - ndi.gaussian_filter(pa, 12)) * ma),
        }
        db, da = pb - p0, pa - p0
        dhb, dha = hb - previa["HOT"][region], ha - previa["HOT"][region]
        campos["textura_deltaB02"] = ((db - ndi.gaussian_filter(db, 12)) * mb, (da - ndi.gaussian_filter(da, 12)) * ma)
        campos["textura_deltaHOT"] = (
            (dhb - ndi.gaussian_filter(dhb, 12)) * mb,
            (dha - ndi.gaussian_filter(dha, 12)) * ma,
        )
        campos["envolvente_amplitud"] = campos["envolvente"]
        campos["textura_deltaB02_suave"] = campos["textura_deltaB02"]
        # Regresión local contra la textura de la previa, por separado en cada fecha.
        # A diferencia de restar la previa literalmente, no añade el mismo negativo
        # del suelo a ambos campos. Sigue siendo un contraste, no una garantía de opacidad.
        g0 = p0 - ndi.gaussian_filter(p0, 12)
        varianza = ndi.gaussian_filter(g0 * g0, 20)
        residuos = []
        for actual, mascara in ((pb, mb), (pa, ma)):
            textura = actual - ndi.gaussian_filter(actual, 12)
            pendiente = ndi.gaussian_filter(textura * g0, 20) / np.maximum(varianza, 1e-7)
            residuos.append((textura - pendiente * g0) * mascara)
        campos["textura_suelo_regresado"] = tuple(residuos)
        salida = {"fraccion_humo_comun": float(((mb > 0.7) & (ma > 0.7)).mean()), "campos": {}}
        for tipo, (cb, ca) in campos.items():
            picos = correlacion_fase(
                np.where(comun, cb, 0),
                np.where(comun, ca, 0),
                potencia=0 if tipo == "envolvente_amplitud" else 1,
                suavizar=3 if tipo.endswith("_suave") else 0,
            )
            for p in picos:
                desplazamiento = (p["dx_px"], p["dy_px"])
                p["hipotesis_estacionaria"] = altura_estacionaria(desplazamiento)
                p["velocidad_por_altura"] = {
                    str(h): velocidad_corregida(desplazamiento, h) for h in (0, 500, 1000, 1600, 2000, 3000)
                }
            salida["campos"][tipo] = picos
        resultados[nombre] = salida
    # Candidato no nulo más intenso tras descontar el suelo. Se valida aparte;
    # escoger un segundo pico por su parecido con la meteorología sería circular.
    candidatos = [
        p
        for v in resultados.values()
        for p in v["campos"]["textura_suelo_regresado"]
        if np.hypot(p["dx_px"], p["dy_px"]) > 8
    ]
    if not candidatos:
        return resultados, {
            "candidato": None,
            "subventanas": [],
            "pearson": {},
            "primero_coincidente": 0,
            "en_tres_primeros": 0,
            "aceptado": False,
            "motivo": "No hay un pico no nulo con textura suficiente para medir movimiento.",
        }
    candidato = max(candidatos, key=lambda p: p["pico"])
    p0 = previa["B02"]
    g0 = p0 - ndi.gaussian_filter(p0, 12)
    varianza = ndi.gaussian_filter(g0 * g0, 20)
    residuos = []
    for escena in (b, a):
        textura = escena["B02"] - ndi.gaussian_filter(escena["B02"], 12)
        pendiente = ndi.gaussian_filter(textura * g0, 20) / np.maximum(varianza, 1e-7)
        mascara = ndi.gaussian_filter(((escena["HOT"] > 0.05) & (escena["B02"] - p0 > 0.06)).astype(float), 3)
        residuos.append((textura - pendiente * g0) * mascara)
    subventanas = []
    for y in (650, 800, 950):
        for x in (200, 350, 500):
            picos = correlacion_fase(
                residuos[0][y : y + 512, x : x + 512], residuos[1][y : y + 512, x : x + 512], maximo=200, cantidad=3
            )
            subventanas.append({"origen_xy": [x, y], "picos": picos})
    pearson = {}
    for nombre, (dx, dy) in {"cero": (0, 0), "candidato": (candidato["dx_px"], candidato["dy_px"])}.items():
        region = (slice(700, 1468), slice(300, 1068))
        rb, ra = [r[region] for r in residuos]
        hb, ha = [e["HOT"][region] for e in (b, a)]
        h, w = rb.shape
        x0, x1 = max(0, -dx), w - max(0, dx)
        y0, y1 = max(0, -dy), h - max(0, dy)
        primero = (slice(y0, y1), slice(x0, x1))
        segundo = (slice(y0 + dy, y1 + dy), slice(x0 + dx, x1 + dx))
        valido = (hb[primero] > 0.08) & (ha[segundo] > 0.08)
        contenido_b, contenido_a = rb[primero][valido], ra[segundo][valido]
        correlacion = None
        if valido.sum() >= 2 and np.ptp(contenido_b) > 0 and np.ptp(contenido_a) > 0:
            correlacion = float(np.corrcoef(contenido_b, contenido_a)[0, 1])
        pearson[nombre] = {
            "pixeles": int(valido.sum()),
            "correlacion": correlacion,
        }
    coinciden = lambda p: np.hypot(p["dx_px"] - candidato["dx_px"], p["dy_px"] - candidato["dy_px"]) <= 3
    primero_coincidente = sum(bool(v["picos"]) and coinciden(v["picos"][0]) for v in subventanas)
    correlacion = pearson["candidato"]["correlacion"]
    aceptado = primero_coincidente >= 5 and correlacion is not None and correlacion >= 0.3
    validacion = {
        "candidato": candidato,
        "subventanas": subventanas,
        "pearson": pearson,
        "primero_coincidente": primero_coincidente,
        "en_tres_primeros": sum(any(coinciden(p) for p in v["picos"]) for v in subventanas),
        "aceptado": aceptado,
        "criterio": {"subventanas_minimas": 5, "pearson_minimo": 0.3, "tolerancia_px": 3},
        "motivo": "Se exige coherencia espacial y correlación positiva del contenido, además del pico de fase.",
    }
    return resultados, validacion
