# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "rasterio>=1.4", "shapely>=2", "pyproj", "scipy", "pillow>=10"]
# ///
"""R05, integración de las seis familias de falsos positivos (FP): catálogo final exclusivo y cadena de filtros
recomendada para cada escenario, compuesta con las funciones de los módulos de familia y de exportacion_real.py
(se importan, no se copian). Primero va el fuego, porque los filtros del área quemada lo usan de ancla, y después el
área quemada. Cada cadena se mide en dos filas: los filtros de FP solos y los filtros más el cierre, que no quita FP
sino que devuelve omisión (y añade comisión).

Uso (desde la raíz del repo; ~1 h con la máquina compartida, ~7 min de ellos en la verdad de EMS a 20 y 60 m):
    R05_CACHE=<caché de EFFIS> uv run research/prototipos/r5-falsos-positivos/cadena.py
    uv run research/prototipos/r5-falsos-positivos/cadena.py --explorar   # solo cadenas y alternativas, sin escribir
R05_CACHE es la caché de severidad de EFFIS de cicatriz.py (sin ella la baja, ~2 min). Escribe resultados_cadena.json
junto a este archivo: catálogo, cadenas, alternativas, ablación, fechas fuera de muestra, fuego en SIN_INCENDIO y en
otro incendio, exportación real, tabla de umbrales y lo que antes se midió aparte.
"""

import json
import sys
import time
from functools import cache
from types import SimpleNamespace

import numpy as np
from rasterio.transform import Affine
from scipy import ndimage as ndi

import comun
from comun import (AQUI, DESFASE, ENTRADAS, ENTRADAS_60, EVENTOS, PREVIA, SIN_INCENDIO, asignar, aux, borde, contexto,
                   escena, escenarios, evaluar, fuego_benchmark, fuera_de_ems, previa, quemado_ems, quemado_nbr, reducir,
                   render, verdad)
import cicatriz
import exportacion_real as exportacion
import fuego
import humo
import oscuras
import suelo
import contexto as reglas  # la familia «contexto» (reglas de contexto); comun.contexto es otra cosa

TODAS = ENTRADAS + ENTRADAS_60
# Fechas que no se usaron para ajustar umbrales (la forma del ancla de la cercanía sí se eligió mirándolas). La verdad
# aproximada es comun.quemado_ems (todo producto y fecha): el 29 jul vale AOI03_DEL_M4, porque EMS no hizo M5 por «no
# change», y el 2 y el 8 ago son posteriores a la estabilización del 30 jul. Sin verdad de la misma adquisición no hay
# IoU: solo FP fuera de EMS y quemado de EMS que se conserva.
FUERA_DE_MUESTRA = ("sierra-oeste-2026/2026-07-29_S2B", "sierra-oeste-2026/2026-08-02_S2A",
                    "sierra-oeste-2026/2026-08-08_S2B")
# Tres Cantos 13 y 15 ago 2025: hay un incendio con rescoldo (familia fuego), así que no son escenas tranquilas
OTRO_INCENDIO = ("tres-cantos-2025/2025-08-13_S2B", "tres-cantos-2025/2025-08-15_S2C")


# ---------------------------------------------------------------- envoltorios (las familias no se tocan)

def _imagenes(c):
    """Las dos imágenes de 8 bits de c en su malla nativa: la de la exportación real o la del propio contexto."""
    x = c.extra
    return (x.tc_nativa, x.swir_nativa) if hasattr(x, "nativa") else (x.tc, x.swir)


def _con_nativa(c):
    """c con lo que piden las funciones de exportacion_real (imágenes en su malla nativa e índices de la malla de c en
    ella). En un contexto de comun las dos mallas son la misma, así que los índices son la identidad."""
    if hasattr(c.extra, "nativa"):
        return c
    h, w = c.shape
    extra = SimpleNamespace(**vars(c.extra), tc_nativa=c.extra.tc, swir_nativa=c.extra.swir,
                            nativa=(np.arange(h)[:, None], np.arange(w)[None, :], np.True_))
    return SimpleNamespace(**vars(c) | {"extra": extra, "formato": "jpg" if c.entrada.startswith("jpg") else "png"})


def con_barra(c):
    """¿Es una descarga básica? Solo ella trae la barra de arriba (exportacion_real.barra: salto de 65–69 niveles en la
    básica, ≤ 2,3 en la analítica, 0 en las simuladas). Sin barra no hay nada dibujado encima, y la incoherencia del
    B04 solo marcaría bordes de llamas saturadas: 76 px de fuego el 24 jul con png y 198 con jpg90."""
    return exportacion.barra(*_imagenes(c)) > 0


def superposicion_fuego(c):
    """Lo que quita del fuego: lo dibujado encima de la descarga básica (exportacion_real.superposicion_utm)."""
    return exportacion.superposicion_utm(_con_nativa(c)) if con_barra(c) else np.zeros(c.shape, bool)


def superposicion_quemado(c):
    """El área quemada con lo dibujado encima tomado del vecino sin dibujo (exportacion_real.rellenar_superposicion)."""
    return exportacion.rellenar_superposicion(_con_nativa(c)) if con_barra(c) else c.quemado


CIERRE_M = 40  # radio del cierre: 2 px (5×5) a 20 m y 1 px (3×3) con los píxeles de 58–68 m de Copernicus Browser


def cierre_m(c, metros=CIERRE_M):
    """contexto.cierre con el radio en metros. contexto.cierre fija un 3×3, así que el envoltorio repite su línea con
    iterations = radio en px. Con 20 m (1 px a 20 m) no se aplicaría a 60 m, y con 60 m (7×7 a 20 m) el área pasa del
    +15 % el 26 jul: ver las alternativas cierre_20m y cierre_60m."""
    r = round(metros / abs(c.T.a))
    return (c.quemado | ndi.binary_closing(c.quemado, reglas.OCHO, iterations=r)) & c.valid if r >= 1 else c.quemado


@cache
def _indices_utm(descarga):
    return exportacion.indices(exportacion.malla_escena(), exportacion.malla_utm(descarga))


def _a_utm(c, a):
    """Un dato de la malla nativa de 20 m en la malla UTM de una exportación real, por vecino; 0 fuera de la escena."""
    i, j, en = _indices_utm(c.descarga)
    return np.where(en, a[i, j], 0).astype(a.dtype)


def _previa_utm(c):
    return {b: _a_utm(c, v) for b, v in previa(c.clave).r.items()}


def _previa_fecha(c):
    """PREVIA en la malla de una fecha fuera de muestra, reducida como c a 60 m. Sin el alineado de R07, que solo se
    midió en los eventos: el desfase de cada fecha se mide y se guarda (desfase_previa)."""
    p = escena(PREVIA)
    return SimpleNamespace(r={b: reducir(v, c.k) for b, v in p.r.items()}, valid=reducir(p.valid, c.k))


def _envolver(modulo, nombre, en_utm, en_fecha=None):
    """modulo.nombre igual que antes, salvo con una exportación real (c.descarga): su k no es entero y reducir(·, c.k)
    no vale, así que la previa y WorldCover se llevan a su malla UTM con en_utm. En una fecha de FUERA_DE_MUESTRA, la
    previa es PREVIA (en_fecha): el original solo la sabe tomar de los dos eventos."""
    original = getattr(modulo, nombre)

    def envuelta(c):
        if hasattr(c, "descarga"):
            return en_utm(c)
        return en_fecha(c) if en_fecha is not None and c.escena in FUERA_DE_MUESTRA else original(c)
    setattr(modulo, nombre, envuelta)


_envolver(suelo, "_p", _previa_utm, lambda c: _previa_fecha(c).r)
_envolver(oscuras, "_agua_wc", lambda c: _a_utm(c, aux(c.zona).worldcover == 80))
_envolver(fuego, "referencia", lambda c: SimpleNamespace(r=_previa_utm(c), valid=_a_utm(c, previa(c.clave).valid)),
          _previa_fecha)

ENVOLTORIOS = [
    "superposicion_fuego y superposicion_rellenar: exportacion_real.superposicion_utm y rellenar_superposicion solo si "
    "la imagen trae la barra de la descarga básica; en un contexto de comun se les dan índices identidad (_con_nativa).",
    "cierre_40m: contexto.cierre con el radio en metros (40 m: 5×5 a 20 m, 3×3 con píxeles de 58–68 m); repite su "
    "línea con iterations = radio en px, porque contexto.cierre fija el 3×3.",
    "suelo._p, oscuras._agua_wc y fuego.referencia: con una exportación real llevan la previa y WorldCover a su malla "
    "UTM por vecino (exportacion_real.indices); con los contextos de comun hacen lo mismo que antes.",
    "suelo._p y fuego.referencia en las fechas de FUERA_DE_MUESTRA: la previa es PREVIA (16 jul S2A) sin alinear "
    "(cicatriz._previa ya hacía eso). Afecta también al 8 ago S2B de SIN_INCENDIO: su persistencia del escenario 2 se "
    "mide frente al 16 jul y no frente al 2 ago (otra_fecha de la familia fuego), como pide la previa del escenario 2.",
    "semilla_255_b8a_solo_png: fuego.f_semilla_255 solo si la imagen es PNG (el formato lo dice la extensión del "
    "archivo, sin EMS); con JPEG no quita nada.",
]


# ---------------------------------------------------------------- pasos y cadenas

def _cerca(ancla):
    """La cercanía de contexto (5 km) con otra ancla."""
    return lambda c: reglas.lejos_de(c.quemado, ancla(c), reglas.px(c, reglas.LEJOS_M))


def _ancla_relativa(c, p=0.05):
    """Variante probada: el fuego y los componentes de ≥ p veces el mayor (sin escala ni carbón)."""
    lab, n, tam = comun.componentes(c.quemado)
    return c.fuego | (np.r_[False, tam >= p * tam.max()][lab] if n else False)


def _ancla_grandes(c, ha=100):
    """Variante probada: el fuego, el mayor y los componentes de ≥ ha, tengan o no carbón."""
    lab, _, tam = comun.componentes(c.quemado)
    return c.fuego | reglas.mayor(c.quemado) | np.r_[False, tam >= ha * 1e4 / abs(c.T.a) ** 2][lab]


def sin_carbon_o_mayor(c):
    """Variante probada de componente_sin_carbon: sin frente (sin fuego sobre lo quemado), compara con el carbón del
    mayor componente en lugar de no hacer nada."""
    frente = c.fuego if (c.fuego & c.quemado).any() else reglas.mayor(c.quemado)
    return cicatriz.sin_carbon(c.quemado, frente, c.b)


def _de(modulo, nombre):
    """Un filtro de FILTROS de un módulo de familia, tal cual: su f, aplica, necesita y, si lo tiene, sustituye."""
    return next(f for f in modulo.FILTROS if f["nombre"] == nombre) | {"familia": modulo.__name__}


def _paso(nombre, aplica, f, familia, sustituye=False):
    return dict(nombre=nombre, aplica=aplica, necesita={"cinco"}, f=f, familia=familia, sustituye=sustituye)


def es_jpeg(c):
    """¿Llegan las dos imágenes en JPEG? Lo dice la extensión del archivo (c.formato en las exportaciones reales)."""
    return getattr(c, "formato", "jpg" if c.entrada.startswith("jpg") else "png") == "jpg"


def semilla_solo_png(c):
    """fuego.f_semilla_255 con PNG; con JPEG no quita nada (una de las dos variantes de semilla_por_formato)."""
    return np.zeros(c.shape, bool) if es_jpeg(c) else fuego.f_semilla_255(c)


JPEG_GRUESO_M = 40  # entre los 20 m de jpg90 y los 58–68 m de la descarga por defecto (R12): cualquier valor da lo mismo


def semilla_salvo_jpeg_grueso(c):
    """fuego.f_semilla_255 salvo con JPEG de píxel > 40 m, la descarga por defecto: ahí la semilla estricta se come
    una llama del 24 jul y otra de la básica JPG real, y en el escenario 2 la persistencia ya quita el falso fuego."""
    return np.zeros(c.shape, bool) if es_jpeg(c) and abs(c.T.a) > JPEG_GRUESO_M else fuego.f_semilla_255(c)


PASOS = {p["nombre"]: p for p in [
    _paso("superposicion_fuego", "fuego", superposicion_fuego, "exportacion_real"),
    _de(fuego, "semilla_255_b8a"), _paso("semilla_255_b8a_solo_png", "fuego", semilla_solo_png, "fuego"),
    _paso("semilla_255_b8a_salvo_jpeg_grueso", "fuego", semilla_salvo_jpeg_grueso, "fuego"),
    _de(fuego, "destello"), _de(fuego, "b12_b11"), _de(fuego, "persistencia_swir"),
    _paso("superposicion_rellenar", "quemado", superposicion_quemado, "exportacion_real", sustituye=True),
    _de(oscuras, "nbr_indefinido"), _de(oscuras, "agua_worldcover_y_nbr_indefinido"),
    _de(suelo, "dnbr_bajo"),
    _de(suelo, "suelo_claro_sin_fuego"), _de(suelo, "dnbr_o_suelo_claro_sin_fuego"),
    _de(suelo, "suelo_claro_o_swir1_sin_fuego"), _de(suelo, "roteta_sin_focos_sin_fuego"),
    _de(cicatriz, "componente_sin_carbon"), _de(cicatriz, "dnbr<0,1"),
    _de(reglas, "histeresis_nbr"), _de(reglas, "cercania_evento"),
    _paso("cercania_ancla_mayor", "quemado", _cerca(reglas.ancla_mayor), "contexto"),
    # la otra salida que se probó: la cercanía de antes solo si queda fuego tras los filtros de fuego
    _paso("cercania_condicionada", "quemado",
          lambda c: _cerca(reglas.ancla_mayor)(c) if c.fuego.any() else np.zeros(c.shape, bool), "contexto"),
    # otras anclas probadas y el ±20 % del tamaño y del carbón de la elegida
    _paso("componente_sin_carbon_o_mayor", "quemado", sin_carbon_o_mayor, "cicatriz"),
    _paso("cercania_ancla_5pc_del_mayor", "quemado", _cerca(_ancla_relativa), "contexto"),
    _paso("cercania_ancla_100ha_sin_carbon", "quemado", _cerca(_ancla_grandes), "contexto"),
    *(_paso(f"cercania_ancla_{h}ha", "quemado", _cerca(lambda c, h=h: reglas.ancla(c, ha=h)), "contexto")
      for h in (5, 24, 36)),
    *(_paso(f"cercania_carbon_{r:g}".replace(".", ","), "quemado", _cerca(lambda c, r=r: reglas.ancla(c, rel=r)),
            "contexto") for r in (0.24, 0.36)),
    *(_paso(f"cierre_{m}m", "quemado", lambda c, m=m: cierre_m(c, m), "contexto", sustituye=True) for m in (20, 40, 60)),
]}

CRITERIO = ("Según el ADR 0004, E1 es la base de las imágenes (png, jpg90, png60 y jpg60) y E3 la de las bandas "
            "en bruto: los demás escenarios añaden piezas. E2 hereda E1 y E4 hereda E3; cercanía, carbón y, en E2, "
            "superposiciones se juzgan en su base y su coste heredado se publica sin excluirlos; las piezas "
            "(agua con WorldCover, Roteta, persistencia y sustitución de semilla) se juzgan en su propia cadena. "
            "Un paso de área quemada de la base o una pieza entra si cumple ambas condiciones: "
            "(a) en los eventos (24 y 26 jul) quita FP "
            "fuera de EMS o baja la CE del dominio, sin subir la OE más de 1 punto en ninguna entrada; (b) fuera de "
            "muestra (29 jul, 2 y 8 ago) no quita más del 1 % del quemado de comun.quemado_ems que ve el ingenuo, en "
            "ninguna fecha ni entrada de su escenario. Ese 1 % añade como máximo 1 punto de OE: equivale a ese punto solo con recall inicial del 100 %. "
            "Se mide por ablación en la fila sin cierre; en las piezas de fuego también cuenta el falso fuego "
            "quitado, y se publica el coste en llamas. Los casos donde un paso no actúa se conservan como neutros; "
            "se exige algún beneficio medido en los eventos (para superposiciones, las exportaciones reales del "
            "24 jul). Si no cumple, queda como alternativa medida; si (b) falla solo en algunas entradas, se "
            "restringe explícitamente a las que cumplen. El cierre no se juzga con este criterio: no es un "
            "filtro de FP: devuelve omisión y añade comisión, así que cada cadena se da en dos filas (filtros de FP, y "
            "filtros + cierre) y la bajada de la OE se atribuye al cierre. Lo que un paso quita de la zona gris que EMS "
            "da como quemada (quemado probable que ninguna métrica puntúa) se da al lado: ver cercania. Las diferencias "
            "de IoU < 0,03 son ruido (R09); las llamas de EMS no se cambian por FP salvo donde se dice "
            "(semilla_por_formato).")

# Orden del área quemada: superposiciones → agua → cercanía → temporal (E2/E4) → componente_sin_carbon → cierre. El agua va antes
# de la cercanía porque un embalse (Valmayor el 26 jul) tiene BAI de carbón y sería un trozo del evento que ancla su
# entorno; con ella antes, la cercanía quita algo más el 26 jul sin perder nada. Los demás filtros por píxel van después:
# trocean la cicatriz y, con el ancla de antes (fuego ∪ mayor), puesta tras ellos la cercanía quitaba la segunda cicatriz
# del 26 jul en jpg60 (alternativas *_cercania_tras_los_filtros).
CADENAS = {
    1: dict(entradas=("png", "jpg90", "png60", "jpg60"),
            fuego=("semilla_255_b8a", "destello"),
            quemado=("superposicion_rellenar", "nbr_indefinido", "cercania_evento",
                     "componente_sin_carbon", "cierre_40m"),
            por_que="Fuego: la semilla de 255 con ρ8A ≤ 0,30 y el destello (ρ ≥ 1 en el visible, holgura cuadrada ceil(40/m_por_px)), el "
                    "combinado_e1 de la familia, con todo formato: sin la semilla, con JPEG el falso fuego se "
                    "multiplica y en el escenario 1 no hay persistencia que lo quite (semilla_por_formato; cuesta una "
                    "llama con JPEG a ~60 m). Quitar del fuego lo dibujado encima no añade nada tras ellos en las "
                    "exportaciones reales (alternativa 1+superposicion_fuego). Área quemada: rellenar lo dibujado "
                    "encima de la descarga básica (exportacion_real, solo si trae su barra), el agua (nbr_indefinido), "
                    "la cercanía al evento (5 km) con el ancla de contexto.ancla (fuego, mayor componente y trozos de "
                    "≥ 30 ha con carbón; condicionada a caracterizar un incendio, porque también quita los incendios a "
                    "más de 5 km: ver cercania), "
                    "componente_sin_carbon sobre lo que queda (cicatrices con menos carbón que el frente; sin frente "
                    "no actúa) y el cierre de 40 m, que devuelve los huecos que dejan los filtros (segunda fila). "
                    "Fuera: suelo_claro_sin_fuego (alternativa: supera el 1 % de quemado de EMS fuera de muestra), "
                    "los nueve filtros de humo (descartados), la histéresis (sube la OE; alternativa) y "
                    "lejos_del_frente_1km (−135 ha de TP el 26 jul según la verificación de cicatriz)."),
    2: dict(entradas=("png", "jpg90", "png60", "jpg60"),
            fuego=("semilla_255_b8a_salvo_jpeg_grueso", "destello", "persistencia_swir"),
            quemado=("superposicion_rellenar", "agua_worldcover_y_nbr_indefinido", "cercania_evento",
                     "componente_sin_carbon", "cierre_40m"),
            por_que="La del escenario 1 con la previa y WorldCover. Fuego: además, lo que ya brillaba a 2,2 µm en "
                    "la previa (persistencia_swir); la semilla, salvo con JPEG de píxel > 40 m (la descarga por "
                    "defecto), donde se come una llama y la persistencia ya quita el falso fuego (semilla_por_formato). "
                    "Área quemada: agua de WorldCover 80 o B8A + B12 < 0,1, cercanía y componente sin carbón. "
                    "El carbón se hereda de E1 en todas las entradas, sin volver a excluirlo por su coste en E2: "
                    "con PNG a 20 m quita 403,20 de 35.779,36 ha de EMS el 29 jul (1,1269 %). La restricción a "
                    "JPEG o píxel > 40 m se conserva como alternativa 2_carbon_solo_jpeg_o_grueso. "
                    "El dNBR solo también queda como alternativa: incumple (b) en las cuatro entradas, en al menos "
                    "una fecha por entrada (29 jul a 60 m; 8 ago a 20 m). La alternativa usa suelo.dnbr_bajo: "
                    "NBR(previa) − NBR(actual) < 0,1, sin suelo claro ni protección de fuego. cicatriz usa el mismo "
                    "umbral y añade validez de la previa. "
                    "La previa va en bandas completas, alineada con R07 en los eventos y sin "
                    "alinear en las fechas fuera de muestra (desfase medido); no se ha medido pasada por PNG."),
    3: dict(entradas=("bandas",), fuego=("b12_b11", "destello"),
            quemado=("nbr_indefinido", "cercania_evento", "componente_sin_carbon",
                     "cierre_40m"),
            por_que="Con las bandas no hay superposiciones ni falso fuego de 8 bits. Fuego: b12_b11 (algún píxel con "
                    "ρ12 ≥ 1,4·ρ11 por componente, HOTMAP) y el destello, el combinado_e3 de la familia; el destello "
                    "no cambia nada fuera de EMS, pero quita el reflejo del 8 ago S2B dentro de EMS que b12_b11 toma "
                    "por llama (verificación de fuego). Área quemada: la cadena del escenario 1 sin superposiciones. "
                    "suelo_claro_o_swir1_sin_fuego queda como alternativa por el criterio fuera de muestra. "
                    "Supone bandas en bruto (A7): un GeoTIFF de "
                    "8 bits (A6) no trae B11. Las máscaras de la SCL se descartan: llama nube al humo y cirro al fuego "
                    "(verificación de humo)."),
    4: dict(entradas=("bandas",), fuego=("b12_b11", "destello"),
            quemado=("agua_worldcover_y_nbr_indefinido", "cercania_evento", "roteta_sin_focos_sin_fuego",
                     "componente_sin_carbon", "cierre_40m"),
            por_que="Bandas, previa y WorldCover. Fuego: el del escenario 3; la persistencia de la previa no entra: con "
                    "bandas no quita falso fuego, solo fuego real (7 px en la zona gris del 24 jul y 3 el 26 jul), y "
                    "su umbral es frágil (alternativa 4+persistencia_swir). Área quemada: hereda la base de E3, "
                    "sustituye nbr_indefinido por agua con WorldCover y añade roteta_sin_focos_sin_fuego (las seis "
                    "condiciones de píxel quemado confirmado de Roteta et al. 2019, sin sus focos MODIS). El coste "
                    "heredado del carbón se publica aunque el 29 jul quite más quemado de EMS que FP."),
}

# Solo estos pasos se heredan sin volver a juzgarlos; cualquier otro añadido se evalúa como pieza.
HEREDADOS = {"2": ("superposicion_rellenar", "cercania_evento", "componente_sin_carbon"),
             "4": ("cercania_evento", "componente_sin_carbon")}
BASES = {"1": "1", "2": "1", "3": "3", "4": "3"}
PIEZAS_FUEGO = ("persistencia_swir", "semilla_255_b8a_salvo_jpeg_grueso")


def _con(esc, antes, nuevo, **cambios):
    """La cadena de un escenario con el paso `nuevo` metido antes de `antes` en el área quemada."""
    q = list(CADENAS[esc]["quemado"])
    q.insert(q.index(antes), nuevo)
    return CADENAS[esc] | {"quemado": tuple(q)} | cambios


def _cambia(esc, viejo, nuevo, **cambios):
    return CADENAS[esc] | {"quemado": tuple(nuevo if n == viejo else n for n in CADENAS[esc]["quemado"])} | cambios


def _cercania_al_final(esc):
    q = [n for n in CADENAS[esc]["quemado"] if n != "cercania_evento"]
    q.insert(q.index("componente_sin_carbon"), "cercania_evento")
    return CADENAS[esc] | {"quemado": tuple(q)}


def _cercania_antes_del_agua(esc):
    q = [n for n in CADENAS[esc]["quemado"] if n != "cercania_evento"]
    q.insert(q.index(next(n for n in q if n in ("nbr_indefinido", "agua_worldcover_y_nbr_indefinido"))),
             "cercania_evento")
    return CADENAS[esc] | {"quemado": tuple(q)}


def _fuego(esc, *pasos):
    return CADENAS[esc] | {"fuego": pasos}


# La cercanía solo sobre lo que no tiene semilla fuerte (NBR < −0,3): la idea pendiente de la verificación de contexto
PASOS["cercania_sin_semilla"] = _paso("cercania_sin_semilla", "quemado",
                                      lambda c: reglas.cercania(c) & reglas.histeresis(c), "contexto")
# Lo que la ablación no prueba: añadir un paso, cambiarlo por otro o moverlo
ALTERNATIVAS = {
    "2+dnbr_bajo": (2, _con(2, "componente_sin_carbon", "dnbr_bajo")),
    "1+suelo_claro_sin_fuego": (1, _con(1, "componente_sin_carbon", "suelo_claro_sin_fuego")),
    "2+dnbr_o_suelo_claro_sin_fuego": (2, _con(2, "componente_sin_carbon", "dnbr_o_suelo_claro_sin_fuego")
                                      | {"condiciones": {}}),
    "2_carbon_solo_jpeg_o_grueso": (2, CADENAS[2] | {
        "condiciones": {"componente_sin_carbon": "jpeg_o_pixel_mayor_40m"}}),
    "3+suelo_claro_o_swir1_sin_fuego": (3, _con(3, "componente_sin_carbon", "suelo_claro_o_swir1_sin_fuego")),
    "4_sin_roteta": (4, CADENAS[4] | {"quemado": tuple(n for n in CADENAS[4]["quemado"]
                                                      if n != "roteta_sin_focos_sin_fuego")}),
    "1+superposicion_fuego": (1, CADENAS[1] | {"fuego": ("superposicion_fuego",) + CADENAS[1]["fuego"]}),
    "4+persistencia_swir": (4, CADENAS[4] | {"fuego": CADENAS[4]["fuego"] + ("persistencia_swir",)}),
    # las dos variantes de la semilla que pide la decisión por formato (semilla_por_formato)
    "1_semilla_solo_png": (1, _fuego(1, "semilla_255_b8a_solo_png", "destello")),
    "2_semilla_en_todo_formato": (2, _fuego(2, "semilla_255_b8a", "destello", "persistencia_swir")),
    "2_semilla_solo_png": (2, _fuego(2, "semilla_255_b8a_solo_png", "destello", "persistencia_swir")),
    # la cercanía con el ancla de antes (fuego ∪ mayor), antes del agua o tras los filtros, y protegiendo la semilla
    **{f"{e}_cercania_ancla_mayor": (e, _cambia(e, "cercania_evento", "cercania_ancla_mayor")) for e in CADENAS},
    "1_cercania_condicionada": (1, _cambia(1, "cercania_evento", "cercania_condicionada")),
    "3_cercania_condicionada": (3, _cambia(3, "cercania_evento", "cercania_condicionada")),
    "1_sin_carbon_con_el_mayor_sin_frente": (1, _cambia(1, "componente_sin_carbon", "componente_sin_carbon_o_mayor")),
    "3_sin_carbon_con_el_mayor_sin_frente": (3, _cambia(3, "componente_sin_carbon", "componente_sin_carbon_o_mayor")),
    **{f"1_{n}": (1, _cambia(1, "cercania_evento", n)) for n in (
        "cercania_ancla_5pc_del_mayor", "cercania_ancla_100ha_sin_carbon", "cercania_ancla_5ha", "cercania_ancla_24ha",
        "cercania_ancla_36ha", "cercania_carbon_0,24", "cercania_carbon_0,36")},
    "1_cercania_antes_del_agua": (1, _cercania_antes_del_agua(1)),
    "3_cercania_antes_del_agua": (3, _cercania_antes_del_agua(3)),
    "1_cercania_tras_los_filtros": (1, _cercania_al_final(1)),
    "2_cercania_tras_los_filtros": (2, _cercania_al_final(2)),
    "1_cercania_protege_semilla": (1, _cambia(1, "cercania_evento", "cercania_sin_semilla")),
    "1+histeresis_nbr": (1, _con(1, "componente_sin_carbon", "histeresis_nbr")),
    "3+histeresis_nbr": (3, _con(3, "componente_sin_carbon", "histeresis_nbr")),
    "1_cierre_20m": (1, _cambia(1, "cierre_40m", "cierre_20m")),
    "1_cierre_60m": (1, _cambia(1, "cierre_40m", "cierre_60m")),
    "3_cierre_20m": (3, _cambia(3, "cierre_40m", "cierre_20m")),
    "3_cierre_60m": (3, _cambia(3, "cierre_40m", "cierre_60m")),
    "4_swir1_y_dnbr_en_vez_de_roteta": (4, CADENAS[4] | {"quemado": (
        "agua_worldcover_y_nbr_indefinido", "cercania_evento", "suelo_claro_o_swir1_sin_fuego", "dnbr<0,1",
        "componente_sin_carbon", "cierre_40m")}),
}
# Cada umbral de las cadenas: de dónde sale y dónde se validó antes de esta ronda (verificaciones de la ronda 2). Lo que
# hace cada paso en las fechas fuera de muestra lo añade resumenes() desde fuera_de_muestra.*.el_paso_quita.
TABLA_UMBRALES = [
    dict(paso="detector ingenuo (comun.quemado_nbr)", umbral="NBR(B8A, B12) < −0,1",
         origen="R09 (metodologia-operativa.md §5): el detector de referencia de una fecha, sin ajuste en R05",
         validado_antes="24 y 26 jul: IoU 0,709 y 0,761 con bandas"),
    dict(paso="regla de fuego (comun.fuego_benchmark)",
         umbral="semilla ρ12 ≥ 0,35 y ρ12 ≥ 4·ρ8A, 2 pasos de crecimiento y criba de 2 px; B12 = 255 siembra (R01)",
         origen="literatura: la regla del benchmark (arXiv 2609.16199) tal como la implementa R01; sus parámetros van "
                "en px (a 60 m son 120 m y 0,72 ha)",
         validado_antes="24 y 26 jul (9/9 y 18/22 llamas con bandas); con jpg60 solo ve 5/10 y 1/22"),
    dict(paso="semilla_255_b8a", umbral="un B12 = 255 (ρ12 ≥ 0,79) solo siembra si ρ8A ≤ 0,30",
         origen="0,79: el techo del SWIR por defecto (física del render, R01). 0,30: ajustado en el PNG del 24 jul con "
                "la ρ8A de los 255 de llama y de reflejo, etiquetados con las bandas de la misma escena (sin EMS)",
         validado_antes="26 jul y escenas tranquilas (familia fuego). No aguanta ±20 %: con 0,24 el JPEG del 26 jul "
                        "baja a 5/22 llamas; con 0,36 los FP se triplican (verificación de fuego)"),
    dict(paso="semilla_255_b8a_salvo_jpeg_grueso", umbral="la semilla de arriba, salvo con JPEG de píxel > 40 m",
         origen="decisión de esta ronda entre las dos variantes medidas (semilla_por_formato). 40 m: cualquier valor "
                "entre los 20 m de jpg90 y los 58–68 m de la descarga por defecto da lo mismo",
         validado_antes="no hay: se decidió con los dos eventos, las escenas tranquilas y las exportaciones reales"),
    dict(paso="destello", umbral="ρ ≥ 1 en B02, B03 o B04 a ≤ 40 m del componente (2 px a 20 m, 1 px a 60 m)",
         origen="ρ ≥ 1: física (una superficie lambertiana no pasa de 1), sin ajuste. 40 m: elegido por la familia en "
                "escenas tranquilas (Valdemorillo solo cae con 2 px)",
         validado_antes="±20 % no cambia los eventos; las tranquilas con bandas pasan de 40/9 a 28/4 (verificación)"),
    dict(paso="b12_b11", umbral="algún píxel del componente con ρ12 ≥ 1,4·ρ11",
         origen="literatura: R76 de HOTMAP (Murphy et al. 2016), leído a través de arXiv 2101.03409; sin ajuste",
         validado_antes="escenas tranquilas 40/9 → 4/1 px/componentes (queda el rescoldo de Tres Cantos); 1,12 y 1,68 "
                        "no cambian los eventos (verificación de fuego)"),
    dict(paso="persistencia_swir", umbral="quita el fuego con ρ12 ≥ 0,35 en la previa, con 1 px de holgura",
         origen="0,35: la semilla de la regla del benchmark (literatura), sin ajuste. 1 px: el desfase de R07 "
                "(≤ 0,7 px)",
         validado_antes="frágil: con 0,28 se come 487 px de fuego real el 24 jul; con 0,42 deja pasar 8 veces más FP "
                        "(verificación de fuego)"),
    dict(paso="superposicion_rellenar",
         umbral="barra: salto > 20 niveles en la mediana por fila del 10 % de arriba; resto: |B04 TC − B04 SWIR| > 0,02 "
                "(PNG) o > 0,06 bajo la rodilla y > 0,5 sobre ella con componentes ≥ 5 px (JPEG), con 1 px de margen",
         origen="ajustado en las exportaciones reales del 24 jul (exportacion_real.py): la analítica PNG no pasa de "
                "0,015; el de JPEG es el menor con ≤ 0,1 % de falsas alarmas en la analítica pasada por JPEG 92",
         validado_antes="solo en la básica real del 24 jul. Sin la barra no actúa (medido_aparte.superposicion_sin_barra)"),
    dict(paso="nbr_indefinido", umbral="quita B8A + B12 < 0,1",
         origen="ajustado el 24 jul: el mayor valor redondo sin TP (el TP más oscuro suma 0,109)",
         validado_antes="26 jul: 49 px de TP (0,013 %) y −441 ha fuera de EMS; 0,08 y 0,12 estables (verificación de "
                        "oscuras)"),
    dict(paso="agua_worldcover_y_nbr_indefinido", umbral="nbr_indefinido o clase 80 de WorldCover 2021",
         origen="WorldCover 2021 (sin umbral) y el de nbr_indefinido",
         validado_antes="aguanta ~1 px de error de situación: desplazado 28 m cuesta 71 y 14 px de TP"),
    dict(paso="cercania_evento",
         umbral="quita los componentes a > 5 km del ancla: fuego ∪ mayor ∪ trozos de ≥ 30 ha con la mitad de sus "
                "píxeles con BAI ≥ 0,3 × la mediana del mayor",
         origen="5 km: ajustado con EMS el 26 jul (el menor radio que no sube la OE; el 24 jul no discrimina). 30 ha: lo "
                "menor que cartografía EFFIS con MODIS (literatura, metodologia-operativa.md §1.3). 0,3: el rel de "
                "componente_sin_carbon. La forma del ancla se eligió en esta ronda mirando el fallo del 8 ago y las "
                "tres fechas fuera de muestra: para el ancla ya no son independientes",
         validado_antes="4/5/6 km con el ancla de antes (verificación de contexto); ±20 % del tamaño y del carbón en "
                        "resultados_contexto.json (sensibilidad)"),
    dict(paso="suelo_claro_sin_fuego",
         umbral="brillo visible > media de la escena (con suelo de 0,10) y nd(B04, B02) > 0,042, salvo la regla de fuego",
         origen="media: la de tesela de Roteta et al. 2019 (literatura, sin ajuste). 0,10: el rojo del punto de carbón "
                "del BAI (heurística). 0,042: ajustado el 24 jul con el TP de EMS (≤ 1 %)",
         validado_antes="26 jul (OE +1,0). Rojizo ±20 % robusto; la referencia ×0,8 sube la OE 5,7 y 3,6 puntos: es el "
                        "umbral frágil (verificación de suelo)"),
    dict(paso="suelo_claro_o_swir1_sin_fuego", umbral="suelo_claro_sin_fuego o B11 > 0,383",
         origen="0,383: ajustado el 24 jul (≤ 1 % del TP)",
         validado_antes="26 jul a medias: su criterio daría 0,363 y la OE sube 1,1 puntos; ×0,8 frágil"),
    dict(paso="dnbr_o_suelo_claro_sin_fuego", umbral="dNBR < 0,1 o suelo_claro, salvo la regla de fuego",
         origen="0,1: «sin quemar» de Key y Benson (2006) que adopta EFFIS (literatura, leída en la página de EFFIS)",
         validado_antes="±20 % del dNBR robusto (verificaciones de suelo y cicatriz)"),
    dict(paso="dnbr_bajo", umbral="NBR(previa) − NBR(actual) < 0,1 (suelo.dnbr_bajo; alternativa)",
         origen="0,1: «sin quemar» de Key y Benson (2006), adoptado por EFFIS; sin ajuste",
         validado_antes="La misma desigualdad que cicatriz.dnbr<0,1; cicatriz exige además previa válida. "
                        "Sin suelo claro ni protección de fuego; ±20 % conservado de la medición de familia"),
    dict(paso="roteta_sin_focos_sin_fuego",
         umbral="las seis condiciones HCBP: ΔMIRBI > 0,25, ΔNBR2 < −0,05, ΔNIR < −0,01 y MIRBI, NBR2 y NIR frente a la "
                "media de la escena",
         origen="literatura: Roteta et al. 2019, sin ajuste y sin sus focos MODIS",
         validado_antes="cada umbral ±20 %: robusto (verificación de suelo)"),
    dict(paso="componente_sin_carbon",
         umbral="quita los componentes que no tocan el frente con la mitad de sus píxeles con BAI < 0,3 × la mediana "
                "del frente; sin frente no actúa",
         origen="BAI: Martín 1998 y Chuvieco et al. 2002 (literatura, leída a través del CSIC y de van Dijk). 0,3: "
                "ajustado el 24 jul con etiquetas de identificar (EFFIS y previa, sin EMS)",
         validado_antes="26 jul con 0,01–0,02 de margen: la ventana válida es [0,30; 0,45) (verificación de cicatriz)"),
    dict(paso="cierre_40m", umbral="cierre morfológico de radio 40 m (5×5 a 20 m, 3×3 a 60 m)",
         origen="elegido entre 20, 40 y 60 m mirando los dos eventos con EMS (alternativas *_cierre_*)",
         validado_antes="no es un filtro de FP: va en la segunda fila de cada cadena"),
]
# Recomendación final de cada verificación (ronda 2) para los filtros de «cinco» que no se descartaron. La cercanía
# lleva la de esta cadena (ver cercania en el JSON); las combinaciones de contexto llevan dentro la cercanía nueva.
VERIFICADOS = {
    "suelo_claro_sin_fuego": ("suelo", "usar"), "nir_sobre_media_sin_fuego": ("suelo", "opcional"),
    "componente_sin_carbon": ("cicatriz", "usar"), "lejos_del_frente_1km": ("cicatriz", "opcional"),
    "nbr_indefinido": ("oscuras", "usar"), "cercania_evento": ("contexto", "la de cercania.estado (ancla nueva)"),
    "histeresis_nbr": ("contexto", "opcional"), "histeresis_y_cercania": ("contexto", "opcional"),
    "histeresis_cercania_y_cierre": ("contexto", "usar"), "cierre_3x3": ("contexto", "opcional"),
    "cercania_y_cierre": ("contexto", "opcional"), "fuego_sin_minimo_2px": ("contexto", "opcional"),
    "semilla_255_b8a": ("fuego", "opcional"), "destello": ("fuego", "usar"), "combinado_e1": ("fuego", "opcional"),
}


def lista(cadena):
    """Los pasos de una cadena en orden: primero el fuego, después el área quemada."""
    condiciones = cadena.get("condiciones", {})
    return [PASOS[n] | {"condicion": condiciones.get(n)} for n in cadena["fuego"] + cadena["quemado"]]


def paso_activo(c, paso):
    """Condición por entrada, sin consultar EMS: E2 admite carbón en jpg90, png60 y jpg60, no en png de 20 m.
    En las exportaciones reales se aplica la misma regla al formato y a su escala, no al nombre de la descarga."""
    condicion = paso.get("condicion")
    assert condicion in (None, "jpeg_o_pixel_mayor_40m"), condicion
    return condicion is None or es_jpeg(c) or abs(c.T.a) > JPEG_GRUESO_M


def mascara_paso(c, paso, f=None, **umbrales):
    """La condición se conserva también al variar el umbral en robustez; un paso inactivo no quita nada."""
    return (np.asarray((f or paso["f"])(c, **umbrales), bool) if paso_activo(c, paso)
            else np.zeros(c.shape, bool))


def sin_cierre(cadena):
    """La fila «filtros de FP»: la cadena sin el cierre, que no quita FP sino que devuelve omisión."""
    return cadena | {"quemado": tuple(n for n in cadena["quemado"] if not n.startswith("cierre_"))}


def sin_paso(cadena, paso):
    return cadena | {k: tuple(n for n in cadena[k] if n != paso) for k in ("fuego", "quemado")}


def ejecutar(c, pasos):
    """Los pasos en orden sobre una copia de c: cada uno ve el detector que dejan los anteriores (c.quemado, c.fuego).
    Un paso quita lo que devuelve su f, o con sustituye=True lo cambia por ello. Devuelve (quemado, fuego, s por paso)."""
    x, seg = SimpleNamespace(**vars(c)), {}
    for p in pasos:
        t0 = time.perf_counter()
        m = mascara_paso(x, p)
        setattr(x, p["aplica"], m & c.valid if p.get("sustituye") else getattr(x, p["aplica"]) & ~m)
        seg[p["nombre"]] = round(time.perf_counter() - t0, 3)
    return x.quemado, x.fuego, seg


def _precargar(c, pasos):
    """Como comun.medir: la previa y los datos públicos se leen antes de cronometrar (su lectura va en carga_s)."""
    necesita = set().union(*(p["necesita"] for p in pasos))
    if "previa" in necesita and c.clave in EVENTOS:
        previa(c.clave)
    if necesita & {"worldcover", "mdt", "sol"}:
        aux(c.zona)


Q_CLAVES = ("iou", "dice", "ce", "oe", "iou_sin_borde", "area_err_pct", "fp_fuera_ha", "fp_fuera_componentes",
            "gris_ha", "gris_en_quemado_ems_ha")
F_CLAVES = ("px", "llamas_40m", "frente_40m", "media_ems_a_nosotros_m", "fp_fuera_px", "fp_fuera_componentes",
            "px_gris")


def _compacto(r):
    return {"quemado": {k: r["quemado"][k] for k in Q_CLAVES}, "fuego": {k: r["fuego"][k] for k in F_CLAVES}}


def medir(c, pasos):
    _precargar(c, pasos)
    q, f, seg = ejecutar(c, pasos)
    return _compacto(evaluar(c.clave, q, f, c.k)) | {"segundos_filtros": round(sum(seg.values()), 2),
                                                     "quemado_ems_ha": round(_ems_ha(c, q), 1)}


def _llamas(s):
    return int(s.split("/")[0])


def diferencia(a, b):
    """a − b en lo que decide: IoU, OE, CE, error de área, FP fuera y zona gris; llamas, frente y falso fuego."""
    qa, qb, fa, fb = a["quemado"], b["quemado"], a["fuego"], b["fuego"]
    d = {k: round(qa[k] - qb[k], 4) for k in ("iou", "oe", "ce", "iou_sin_borde")}
    d |= {k: round(qa[k] - qb[k], 1) for k in ("area_err_pct", "fp_fuera_ha", "gris_ha", "gris_en_quemado_ems_ha")}
    if "quemado_ems_ha" in a and "quemado_ems_ha" in b:
        d["quemado_ems_ha"] = round(a["quemado_ems_ha"] - b["quemado_ems_ha"], 1)
    return d | {"fp_fuera_componentes": qa["fp_fuera_componentes"] - qb["fp_fuera_componentes"],
                "llamas": _llamas(fa["llamas_40m"]) - _llamas(fb["llamas_40m"]),
                "frente_40m": round(fa["frente_40m"] - fb["frente_40m"], 3),
                "fuego_fp_fuera_px": fa["fp_fuera_px"] - fb["fp_fuera_px"],
                "fuego_fp_fuera_componentes": fa["fp_fuera_componentes"] - fb["fp_fuera_componentes"]}


def cronometrar(c, pasos, veces=3):
    """Mediana de `veces` del detector ingenuo (NBR y regla de fuego) y de la cadena sobre la escena entera, con la
    previa y WorldCover ya leídos (su lectura va en carga_s)."""
    _precargar(c, pasos)
    det, fil = [], []
    for _ in range(veces):
        t0 = time.perf_counter()
        q = quemado_nbr(c.b) & c.valid
        f = fuego_benchmark(c.b, None if c.extra is None else c.extra.b12_255) & c.valid
        t1 = time.perf_counter()
        ejecutar(SimpleNamespace(**vars(c) | {"quemado": q, "fuego": f}), pasos)
        det.append(t1 - t0)
        fil.append(time.perf_counter() - t1)
    out = {"detector_s": round(float(np.median(det)), 2), "filtros_s": round(float(np.median(fil)), 2)}
    if c.extra is not None:  # invertir los dos PNG/JPG con R01: es lo que da las cinco bandas en los escenarios 1 y 2
        t0 = time.perf_counter()
        render.inv_cb_optimizado(c.extra.tc), render.inv_hcv(c.extra.swir)
        out["inversion_r01_s"] = round(time.perf_counter() - t0, 2)
    return out


def carga_s(ev="24jul"):
    """Lectura en frío: las bandas de la escena (escenarios 3 y 4), los dos PNG del caso por defecto (1 y 2), la previa
    con su alineado de R07 y WorldCover, MDT y sol (2 y 4)."""
    from PIL import Image
    t = [time.perf_counter()]
    escena.__wrapped__(EVENTOS[ev][0])
    t.append(time.perf_counter())
    caso = comun.DATOS / "casos/sierra-oeste-2026-07-24/cb-por-defecto"
    [np.asarray(Image.open(caso / f"{n}.png").convert("RGB")) for n in ("true_color", "swir")]
    t.append(time.perf_counter())
    p = escena.__wrapped__(PREVIA)
    t.append(time.perf_counter())
    comun._llevar(p, *DESFASE[ev])
    t.append(time.perf_counter())
    aux.__wrapped__("sierra-oeste-2026")
    t.append(time.perf_counter())
    return dict(zip(("leer_bandas_s", "leer_png_s", "leer_previa_s", "alinear_previa_s", "leer_aux_s"),
                    np.diff(t).round(2).tolist()))


# ---------------------------------------------------------------- catálogo exclusivo

# Orden de comun.asignar: cada píxel va al primer tipo que lo cubre. (familia, subtipo, motivo); el motivo va en el
# primero de cada grupo. La regla es que gana la causa del NBR bajo de hoy frente a lo que solo está encima.
PRIORIDAD_QUEMADO = [
    ("contexto", "borde_ems", "≤ 1,5 px por fuera del quemado de EMS del evento (comun.borde): es resolución, no física "
     "(EMS dibuja a 10 m; el 85–91 % cambió desde el 16 jul). Va primero porque cualquier otra etiqueta sería la del "
     "vecino."),
    ("fuego", "fuego_activo", "la regla de fuego con las bandas completas (fuego.fuego_bandas; 0–1 px fuera de EMS en "
     "los eventos): la emisión a 2,2 µm hunde el NBR. Es fuego real que EMS aún no da como quemado (el frente de la "
     "zona gris del 24 jul y parte del fresco del dominio)."),
    ("oscuras", "agua", "B12 casi nulo, NBR sin sentido; etiqueta fiable (WorldCover 80 con SCL 6 o B12 < 0,05). Antes "
     "que el humo, porque la sombra_humo del 26 jul marca agua de embalse."),
    ("oscuras", "sombra_topografica", ""),
    ("oscuras", "suelo_oscuro", ""),
    ("humo", "sombra_humo", "la sombra de la pluma baja más B8A que B12 (geometría frente al sol verificada el 24 jul): "
     "es la causa del NBR bajo de hoy, así que va antes que lo que había debajo."),
    ("humo", "sombra_nube", ""),
    ("cicatriz", "ajeno_previa", "quemado de verdad de otro incendio: ya tenía NBR < −0,1 el 16 jul en una huella "
     "(EFFIS o pérdida de arbolado), ardía en la previa o se quemó después con más carbón. Antes que suelo, porque la "
     "causa es la cicatriz aunque hoy parezca suelo, y antes que el velo de humo: las manchas mayores bajo humo del 24 "
     "jul son Las Navas 2025 (verificación de humo)."),
    ("cicatriz", "cicatriz_effis", ""),
    ("cicatriz", "cicatriz_sin_effis", ""),
    ("cicatriz", "cicatriz_como_suelo", ""),
    ("cicatriz", "fresco_posterior", ""),
    ("suelo", "urbano", "sin vegetación verde antes del incendio (NBR del 16 jul < 0,1) o urbano y suelo desnudo de "
     "WorldCover, con SCL de tierra: el NBR de verano ya es bajo."),
    ("suelo", "suelo_desnudo", ""),
    ("suelo", "orilla_embalse", ""),
    ("suelo", "cultivo_seco_en_previa", ""),
    ("suelo", "cultivo_cosechado_tras_previa", ""),
    ("suelo", "pastizal_agostado", ""),
    ("suelo", "matorral_seco", ""),
    ("suelo", "arbolado_sin_verde", ""),
    ("oscuras", "vaso_de_embalse", "el resto de WorldCover 80: el vaso claro ya lo cuenta suelo.orilla_embalse "
     "(solape suelo-oscuras), así que se cuenta una vez."),
    ("humo", "humo_denso", "velo: el humo sube el azul y esconde lo quemado, pero no crea el NBR bajo (el 70 % del FP "
     "fuera bajo humo del 24 jul ya estaba bajo el umbral el 16 jul). Solo explica lo que no explica otra cosa; en la "
     "zona gris es sobre todo quemado bajo humo."),
    ("humo", "nube", ""),
    ("humo", "cirro", ""),
    ("humo", "humo", ""),
]
# El fuego: el orden de fuego.identificar. Primero lo que solo existe en 8 bits (la regla con bandas no lo ve), después
# los reflejos y las superficies frías, lo fijo y, al final, el fuego real que EMS no recoge.
PRIORIDAD_FUEGO = ["semilla_255", "artefacto_8bit", "destello_especular", "paneles_solares", "superficie_clara",
                   "foco_persistente", "dentro_quemado", "otro_fuego_real"]


def _repetir(a, k, forma):
    """a (malla reducida k veces) en la malla nativa de `forma`, repitiendo cada píxel k×k (y el borde, si la forma no
    es múltiplo de k: esas filas no son el centro de ningún píxel reducido): reducir(·, k) lo devuelve."""
    r = np.repeat(np.repeat(a, k, 0), k, 1)
    falta = [(0, max(0, n - s)) for n, s in zip(forma, r.shape)] + [(0, 0)] * (r.ndim - 2)
    return np.pad(r, falta, mode="edge")[:forma[0], :forma[1]]


def _subir(c):
    """Un contexto de 60 m en la malla nativa de 20 m (_repetir). Las familias etiquetan en la nativa; una etiqueta
    por píxel calculada sobre esto y reducida es la del píxel de 60 m, que es el central de cada 3×3 (exacta en png60;
    las que miran vecindades o componentes se aproximan)."""
    if c.k == 1:
        return c
    forma = escena(c.escena).shape
    up = lambda a: _repetir(a, c.k, forma)  # noqa: E731
    return SimpleNamespace(**vars(c) | {
        "k": 1, "T": escena(c.escena).T, "shape": forma, "b": {n: up(v) for n, v in c.b.items()}, "valid": up(c.valid),
        "quemado": up(c.quemado), "fuego": up(c.fuego), "scl": None if c.scl is None else up(c.scl),
        "extra": None if c.extra is None else SimpleNamespace(**{n: up(v) for n, v in vars(c.extra).items()})})


def etiquetas_quemado(c):
    """Los tipos de PRIORIDAD_QUEMADO en la malla de c, con identificar() de cada familia."""
    u = _subir(c)
    nativas = {"fuego": {"fuego_activo": fuego.fuego_bandas(c.escena)}, "oscuras": oscuras.identificar(u),
               "humo": humo.identificar(u), "cicatriz": cicatriz.identificar(u), "suelo": suelo.identificar(u)}
    for fam, tipos in nativas.items():  # se usan todos los subtipos de cada familia, una vez
        assert set(tipos) == {s for f, s, _ in PRIORIDAD_QUEMADO if f == fam}, (fam, sorted(tipos))
    return {"contexto.borde_ems": borde(c.clave, c.k)} | {
        f"{fam}.{s}": reducir(nativas[fam][s], c.k) for fam, s, _ in PRIORIDAD_QUEMADO[1:]}


def etiquetas_fuego(c):
    u = _subir(c)
    tipos = fuego.identificar(u)
    assert list(tipos) == PRIORIDAD_FUEGO, list(tipos)
    return {k: reducir(v, c.k) for k, v in tipos.items()}


def _reparto(m, tipos, ha):
    """comun.asignar de m entre los tipos, en ha, % y por familia. Exclusivo: suma el 100 % (assert)."""
    px, total = asignar(m, tipos), int(np.count_nonzero(m))
    assert sum(px.values()) == total, "el reparto exclusivo no suma el 100 %"
    fam = {}
    for k, v in px.items():
        fam[k.split(".")[0]] = fam.get(k.split(".")[0], 0) + v
    return {"total_ha": round(total * ha, 1), "total_px": total, "ha": {k: round(v * ha, 1) for k, v in px.items() if v},
            "pct": {k: round(100 * v / total, 1) for k, v in px.items() if v},
            "por_familia_ha": {k: round(v * ha, 1) for k, v in fam.items() if v}}


def catalogo(c, tq, tf, quemado=None, fuego_=None):
    """FP del área quemada en tres zonas disjuntas: el dominio de EMS, fuera de EMS sin el dominio (fuera_de_ems y el
    dominio se solapan: ese solape va al dominio y se da aparte) y la zona gris, más la parte de la zona gris que algún
    producto de EMS da como quemada. Falso fuego fuera de EMS sin el dominio, en la zona gris y en la parte de ella
    quemada para EMS. Todo repartido por tipo (tq y tf, de etiquetas_quemado y etiquetas_fuego). Sin máscaras, los
    detectores ingenuos de c; con ellas, lo que deja una cadena. El fuego del dominio no se cataloga aquí: ver
    fuego_dominio."""
    q, f = (c.quemado if quemado is None else quemado), (c.fuego if fuego_ is None else fuego_)
    t, fuera = verdad(c.clave, c.k), fuera_de_ems(c.escena, k=c.k)
    gris, ha, qe = c.valid & ~t["domain"] & ~fuera, t["px_m"] ** 2 / 1e4, quemado_ems(c.escena, c.k)
    solo_fuera = fuera & ~t["domain"]
    zonas = {"dominio": q & t["domain"] & ~t["burned"], "fuera": q & solo_fuera, "gris": q & gris}
    zonas["gris_en_quemado_ems"] = zonas["gris"] & qe
    return {"quemado": {z: _reparto(m, tq, ha) for z, m in zonas.items()},
            "fuego": {"fuera": _reparto(f & solo_fuera, tf, ha), "gris": _reparto(f & gris, tf, ha),
                      "gris_en_quemado_ems": _reparto(f & gris & qe, tf, ha)},
            "solape_dominio_fuera": {"ha": round(float((t["domain"] & fuera).sum() * ha), 1),
                                     "fp_ha": round(float((q & t["domain"] & ~t["burned"] & fuera).sum() * ha), 1),
                                     "falso_fuego_px": int((f & t["domain"] & fuera).sum())}}


# ---------------------------------------------------------------- medidas

def _fp(f, fuera):
    _, n, _ = comun.componentes(f & fuera)
    return {"px": int((f & fuera).sum()), "componentes": int(n)}


def _vaciar():
    for f in (escena, contexto, previa, humo._etiquetas, oscuras._sombra):
        f.cache_clear()


def _guardar(res):
    (AQUI / "resultados_cadena.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))


def _linea(nombre, ev, entrada, r):
    q, f = r["quemado"], r["fuego"]
    print(f"{nombre:34s} {ev} {entrada:6s} IoU {q['iou']:.4f} OE {q['oe']:.4f} CE {q['ce']:.4f} área "
          f"{q['area_err_pct']:+6.1f} % FP fuera {q['fp_fuera_ha']:7.1f} ha {q['fp_fuera_componentes']:5d} gris "
          f"{q['gris_ha']:6.0f}/{q['gris_en_quemado_ems_ha']:6.0f} | llamas {f['llamas_40m']:>5s} frente "
          f"{f['frente_40m']:.3f} falso fuego {f['fp_fuera_px']:4d}/{f['fp_fuera_componentes']:3d}", flush=True)


def _ems_ha(c, q):
    """Lo que algún producto de EMS (cualquier fecha) da como quemado dentro de q, en ha."""
    return float((q & quemado_ems(c.escena, c.k) & c.valid).sum() * abs(c.T.a) ** 2 / 1e4)


def anclado_por_falso_fuego(c, q, f, etiqueta):
    """De lo que deja una cadena fuera de EMS con una etiqueta del catálogo (la cicatriz de EFFIS), la parte que cae en
    componentes con falso fuego dentro: ese fuego los hace frente y ni la cercanía ni componente_sin_carbon los quitan.
    Es lo que la integración midió aparte con scratchpad/cadena/lasnavas.py (Las Navas 2025 con JPEG el 26 jul)."""
    fuera, ha = fuera_de_ems(c.escena, k=c.k), abs(c.T.a) ** 2 / 1e4
    lab, _, _ = comun.componentes(q)
    ids = np.setdiff1d(np.unique(lab[q & fuera & etiqueta]), [0])
    con = np.setdiff1d(np.unique(lab[f & np.isin(lab, ids)]), [0])
    return {"ha": round(float((q & fuera & etiqueta).sum() * ha), 1), "componentes": int(ids.size),
            "componentes_con_falso_fuego": int(con.size),
            "ha_en_componentes_con_falso_fuego": round(float((q & fuera & etiqueta & np.isin(lab, con)).sum() * ha), 1),
            "falso_fuego_fuera_px": int((f & fuera).sum()),
            "falso_fuego_fuera_en_esos_componentes_px": int((f & fuera & np.isin(lab, ids)).sum())}


def _dos_filas(c, cad, ev, base):
    """Las dos filas de una cadena en un evento: filtros de FP (sin el cierre) y filtros + cierre, con sus diferencias.
    Devuelve también las máscaras de la segunda fila, para el catálogo de lo que queda."""
    _precargar(c, lista(cad))
    qf, ff, segf = ejecutar(c, lista(sin_cierre(cad)))
    q, f, seg = ejecutar(c, lista(cad))
    rf = _compacto(evaluar(ev, qf, ff, c.k)) | {"segundos_filtros": round(sum(segf.values()), 2),
                                                "quemado_ems_ha": round(_ems_ha(c, qf), 1)}
    r = _compacto(evaluar(ev, q, f, c.k)) | {"segundos_filtros": round(sum(seg.values()), 2),
                                             "quemado_ems_ha": round(_ems_ha(c, q), 1)}
    return {"ingenuo": base, "filtros_de_fp": rf, "filtros_y_cierre": r,
            "filtros_de_fp_menos_ingenuo": diferencia(rf, base), "cierre_menos_filtros_de_fp": diferencia(r, rf),
            "filtros_y_cierre_menos_ingenuo": diferencia(r, base)}, (q, f)


def _balance_cercania(c, cad, ev, filas):
    """Lo que quita la cercanía en la fila de los filtros de FP (sin el cierre, que tapa parte de lo que quita): FP
    fuera de EMS frente a zona gris que EMS da como quemada y quemado de EMS en total."""
    qs, fs, _ = ejecutar(c, [p for p in lista(sin_cierre(cad)) if p["nombre"] != "cercania_evento"])
    rs = _compacto(evaluar(ev, qs, fs, c.k)) | {"quemado_ems_ha": round(_ems_ha(c, qs), 1)}
    rf = filas["filtros_de_fp"]
    return {"sin_cercania": rs, "quita_fp_fuera_ha": round(rs["quemado"]["fp_fuera_ha"] - rf["quemado"]["fp_fuera_ha"], 1),
            "quita_gris_en_quemado_ems_ha": round(rs["quemado"]["gris_en_quemado_ems_ha"]
                                                  - rf["quemado"]["gris_en_quemado_ems_ha"], 1),
            "quita_quemado_ems_ha": round(rs["quemado_ems_ha"] - rf["quemado_ems_ha"], 1),
            "sube_oe_puntos": round(100 * (rf["quemado"]["oe"] - rs["quemado"]["oe"]), 2)}


def comparar_dnbr(c):
    """Mismo dNBR y umbral en suelo y cicatriz; esta última exige además previa válida.
    Compara las funciones originales sin la restricción de escala de la cadena 2."""
    a = next(p for p in suelo.FILTROS if p["nombre"] == "dnbr_bajo")["f"](c)
    b = PASOS["dnbr<0,1"]["f"](c)
    valida = cicatriz._previa(c).valid & c.valid
    assert np.array_equal(a[valida], b[valida]), "las dos reglas de dNBR deben coincidir con previa válida"
    return {"umbral": 0.1, "diferencias_con_previa_valida_px": int(((a != b) & valida).sum()),
            "diferencias_en_escena_valida_px": int(((a != b) & c.valid).sum()),
            "nota": "cicatriz exige previa válida; suelo.dnbr_bajo no añade esa máscara. Se usa suelo."}


def eventos(res, explorar=False):
    """Catálogo, cadenas en dos filas, balance de la cercanía, alternativas, ablación y tiempos, evento a evento y
    entrada a entrada (un contexto cada vez)."""
    for ev in EVENTOS:
        for entrada in TODAS:
            c = contexto(ev, entrada)
            res.setdefault("comparacion_dnbr", {}).setdefault(ev, {})[entrada] = comparar_dnbr(c)
            base = _compacto(evaluar(ev, c.quemado, c.fuego, c.k)) | {"quemado_ems_ha": round(_ems_ha(c, c.quemado), 1)}
            _linea("ingenuo", ev, entrada, base)
            if not explorar:
                tq, tf = etiquetas_quemado(c), etiquetas_fuego(c)
                res["catalogo"].setdefault(ev, {})[entrada] = catalogo(c, tq, tf)
                if c.extra is not None:  # lo que marcaría el filtro de superposiciones si no se exigiera la barra
                    s = exportacion.superposicion(c.extra.tc, c.extra.swir, "jpg" if es_jpeg(c) else "png")
                    res["medido_aparte"]["superposicion_sin_barra"].setdefault(ev, {})[entrada] = {
                        "px": int(s.sum()), "px_fuego": int((s & c.fuego).sum()),
                        "px_quemado": int((s & c.quemado).sum()), "tiene_barra": bool(con_barra(c))}
            for esc, cad in CADENAS.items():
                if entrada not in cad["entradas"]:
                    continue
                filas, (q, f) = _dos_filas(c, cad, ev, base)
                _linea(f"escenario {esc}, filtros de FP", ev, entrada, filas["filtros_de_fp"])
                _linea(f"escenario {esc}, filtros y cierre", ev, entrada, filas["filtros_y_cierre"])
                d = res["cadenas"][str(esc)]
                d["resultados"].setdefault(ev, {})[entrada] = filas
                if "cercania_evento" in cad["quemado"]:
                    d["cercania"].setdefault(ev, {})[entrada] = _balance_cercania(c, cad, ev, filas)
                if explorar:
                    continue
                d["lo_que_queda"].setdefault(ev, {})[entrada] = catalogo(c, tq, tf, q, f)  # el mismo catálogo, tras la cadena
                if esc == 1 and es_jpeg(c):
                    res["medido_aparte"]["las_navas_jpeg"].setdefault(ev, {})[entrada] = anclado_por_falso_fuego(
                        c, q, f, tq["cicatriz.cicatriz_effis"])
                del q, f
                if ev == "24jul":
                    d["tiempos"][entrada] = cronometrar(c, lista(cad))
                r = filas["filtros_y_cierre"]
                for n in cad["fuego"] + cad["quemado"]:
                    s = medir(c, lista(sin_paso(cad, n)))
                    ab = d["ablacion"].setdefault(n, {}).setdefault(ev, {})[entrada] = {
                        "sin_el_paso": s, "sin_el_paso_menos_cadena": diferencia(s, r)}
                    if n in sin_cierre(cad)["quemado"] or n in PIEZAS_FUEGO:
                        sf = medir(c, lista(sin_cierre(sin_paso(cad, n))))
                        ab |= {"sin_el_paso_en_filtros": sf,
                               "sin_el_paso_menos_filtros": diferencia(sf, filas["filtros_de_fp"])}
                    _linea(f"  sin {n}", ev, entrada, s)
            for nombre, (esc, cad) in ALTERNATIVAS.items():
                if entrada not in cad["entradas"]:
                    continue
                filas = res["cadenas"][str(esc)]["resultados"][ev][entrada]
                r = medir(c, lista(cad))
                x = res["alternativas"][nombre]["resultados"].setdefault(ev, {})[entrada] = {
                    "metricas": r, "alternativa_menos_cadena": diferencia(r, filas["filtros_y_cierre"])}
                if sin_cierre(cad) != sin_cierre(CADENAS[esc]):  # la fila de los filtros, si la alternativa la cambia
                    rf = medir(c, lista(sin_cierre(cad)))
                    x |= {"filtros_de_fp": rf, "filtros_de_fp_menos_cadena": diferencia(rf, filas["filtros_de_fp"])}
                _linea(nombre, ev, entrada, r)
            if not explorar:
                _guardar(res)
        _vaciar()


def fuego_sin_incendio(res):
    """La cadena del fuego de cada escenario, sin cada uno de sus pasos y la de cada alternativa que cambia el fuego, en
    toda la imagen (fuera de EMS) de las escenas de SIN_INCENDIO (las 6 de comun, las que suma el total) y, aparte, de
    OTRO_INCENDIO (Tres Cantos 13 y 15 ago, con un incendio real), con el catálogo exclusivo del fuego de cada entrada."""
    for clave, escenas in (("fuego_sin_incendio", SIN_INCENDIO), ("fuego_otro_incendio", OTRO_INCENDIO)):
        for nombre in escenas:
            for entrada in TODAS:
                c = contexto(nombre, entrada)
                fuera = fuera_de_ems(nombre, k=c.k)
                r = {"ingenuo": _fp(c.fuego, fuera),
                     "catalogo": _reparto(c.fuego & fuera, etiquetas_fuego(c), abs(c.T.a) ** 2 / 1e4)}
                for esc, cad in CADENAS.items():
                    if entrada in cad["entradas"]:
                        pf = [PASOS[n] for n in cad["fuego"]]
                        r[f"escenario_{esc}"] = _fp(ejecutar(c, pf)[1], fuera)
                        r[f"escenario_{esc}_sin_el_paso"] = {
                            n: _fp(ejecutar(c, [p for p in pf if p["nombre"] != n])[1], fuera) for n in cad["fuego"]}
                for n, (esc, cad) in ALTERNATIVAS.items():
                    if entrada in cad["entradas"] and cad["fuego"] != CADENAS[esc]["fuego"]:
                        r[f"alternativa_{n}"] = _fp(ejecutar(c, [PASOS[x] for x in cad["fuego"]])[1], fuera)
                res[clave].setdefault(nombre, {})[entrada] = r
                print(nombre, entrada, json.dumps({k: v for k, v in r.items() if k != "catalogo"}), flush=True)
                contexto.cache_clear()
            _vaciar()
            _guardar(res)
    total = {}
    for por in res["fuego_sin_incendio"].values():
        for entrada, r in por.items():
            for k, v in r.items():
                if k == "catalogo" or k.endswith("_sin_el_paso"):
                    continue
                t = total.setdefault(entrada, {}).setdefault(k, {"px": 0, "componentes": 0})
                t["px"], t["componentes"] = t["px"] + v["px"], t["componentes"] + v["componentes"]
    res["fuego_sin_incendio_total"] = total | {
        "escenas": list(SIN_INCENDIO), "nota": "Solo las 6 escenas de comun.SIN_INCENDIO. La familia fuego contaba 8 "
        "(con Tres Cantos 13 y 15 ago): por eso sus totales no cuadran con estos. Tres Cantos 13 y 15 ago van aparte, "
        "en fuego_otro_incendio, porque tienen un incendio real con rescoldo."}


def _fm(c, q, f, ref):
    """Lo que se mide fuera de muestra frente a una verdad aproximada ref = (quemado, fuera, quemado del ingenuo en ha):
    FP fuera, quemado de la referencia que se conserva (ha y % de lo que detecta el ingenuo; con el cierre puede pasar
    del 100 %), falso fuego fuera y fuego total."""
    verdad, fuera, base = ref
    ha = abs(c.T.a) ** 2 / 1e4
    _, n, _ = comun.componentes(q & fuera)
    kept = float((q & verdad).sum() * ha)
    return {"fp_fuera_ha": round(float((q & fuera).sum() * ha), 1), "fp_fuera_componentes": int(n),
            "quemado_ref_ha": round(kept, 1), "quemado_ref_ha_sin_redondear": kept,
            "quemado_ref_pct_del_ingenuo": round(100 * kept / base, 2),
            "falso_fuego": _fp(f, fuera), "fuego_px": int(f.sum())}


@cache
def verdad_effis(zona, k=1):
    """Tres Cantos: lo quemado en 2025 según EFFIS (cicatriz.effis == 2025) y lo que está a más de 100 m de ello, en la
    malla de la zona (reducido k veces). Solo evalúa: ningún filtro lo usa, y no se usó para ajustar nada."""
    if k > 1:
        return tuple(reducir(m, k) for m in verdad_effis(zona))
    q = cicatriz.effis(zona) == 2025
    return q, ndi.distance_transform_edt(~q) > 5


def desfase_previa(nombre):
    """(dx, dy) en px que hay que mover una fecha para que caiga sobre PREVIA, en B8A y lejos de lo quemado para EMS
    (exportacion_real.desfase, la correlación de R07). Solo se mide: _previa_fecha no lo corrige."""
    e, p = escena(nombre), escena(PREVIA)
    ok = e.valid & p.valid & ~ndi.binary_dilation(quemado_ems(nombre), iterations=3)
    dfil, dcol = exportacion.desfase(p.r["B8A"], e.r["B8A"], ok)
    return {"dx": round(dcol, 2), "dy": round(dfil, 2)}


def _quita(sin, con):
    """Lo que quita un paso: la fila sin él menos la fila con él (positivo: lo quita)."""
    return {"fp_fuera_ha": round(sin["fp_fuera_ha"] - con["fp_fuera_ha"], 1),
            "quemado_ref_ha": round(sin["quemado_ref_ha"] - con["quemado_ref_ha"], 1),
            "quemado_ref_ha_sin_redondear": sin["quemado_ref_ha_sin_redondear"] - con["quemado_ref_ha_sin_redondear"],
            "falso_fuego_px": sin["falso_fuego"]["px"] - con["falso_fuego"]["px"],
            "fuego_px": sin["fuego_px"] - con["fuego_px"]}


def _trozos(c, m, verdad, n=5):
    """Los mayores trozos de m (lo que un paso quita de la referencia): área y distancia al mayor trozo de la referencia,
    para saber si es otro incendio lejano o parte del evento."""
    lab, k, tam = comun.componentes(m)
    if not k:
        return []
    lr, _, tr = comun.componentes(verdad)
    d = ndi.distance_transform_edt(lr != 1 + int(np.argmax(tr))) * abs(c.T.a) / 1000
    orden = np.argsort(tam)[::-1][:n]  # n=None: todos
    return [{"ha": round(float(tam[i] * abs(c.T.a) ** 2 / 1e4), 1), "km_al_mayor_de_la_referencia": round(float(x), 1)}
            for i, x in zip(orden, ndi.minimum(d, lab, 1 + orden))]


def _validar(c, verdad, fuera, escenarios_):
    """Una fecha y entrada fuera de muestra: el ingenuo, las cadenas de escenarios_ en sus dos filas, lo que quita cada
    paso (en la fila de los filtros: el cierre tapa parte de lo que quitan; de la cercanía, también qué trozos de la
    referencia quita) y la fila de los filtros de cada alternativa de esos escenarios."""
    ref = (verdad, fuera, float((c.quemado & verdad).sum() * abs(c.T.a) ** 2 / 1e4))
    r = {"ingenuo": _fm(c, c.quemado, c.fuego, ref)}
    if c.escena in FUERA_DE_MUESTRA:
        r["comparacion_dnbr"] = comparar_dnbr(c)
    for esc in escenarios_:
        cad = CADENAS[esc]
        if c.entrada not in cad["entradas"]:
            continue
        _precargar(c, lista(cad))
        qf, ff, _ = ejecutar(c, lista(sin_cierre(cad)))
        filtros = _fm(c, qf, ff, ref)
        x = r[f"escenario_{esc}"] = {"filtros_de_fp": filtros, "filtros_y_cierre": _fm(c, *ejecutar(c, lista(cad))[:2], ref),
                                     "el_paso_quita": {}}
        for n in sin_cierre(cad)["fuego"] + sin_cierre(cad)["quemado"]:
            qs, fs, _ = ejecutar(c, lista(sin_cierre(sin_paso(cad, n))))
            x["el_paso_quita"][n] = _quita(_fm(c, qs, fs, ref), filtros)
            if n == "cercania_evento":  # ¿lo que quita de la referencia es parte del evento u otro incendio lejano?
                todos = _trozos(c, qs & ~qf & verdad, verdad, n=None)
                lejos = sum(t["ha"] for t in todos if t["km_al_mayor_de_la_referencia"] > reglas.LEJOS_M / 1000)
                x["cercania_quita_de_la_referencia"] = {
                    "trozos": todos[:5], "a_mas_de_5km_del_mayor_ha": round(lejos, 1),
                    "a_menos_de_5km_del_mayor_ha": round(sum(t["ha"] for t in todos) - lejos, 1)}
        print(c.escena[-13:], c.entrada, f"escenario {esc}",
              json.dumps({k: x[k] for k in ("filtros_de_fp", "filtros_y_cierre")}), flush=True)
    for n, (esc, cad) in ALTERNATIVAS.items():
        if esc in escenarios_ and c.entrada in cad["entradas"] and sin_cierre(cad) != sin_cierre(CADENAS[esc]):
            a = _fm(c, *ejecutar(c, lista(sin_cierre(cad)))[:2], ref)
            r.setdefault("alternativas", {})[n] = {"filtros_de_fp": a, "alternativa_menos_cadena": _quita(
                a, r[f"escenario_{esc}"]["filtros_de_fp"])}
    return r


def fuera_de_muestra(res):
    """Las fechas de FUERA_DE_MUESTRA frente a EMS (todas las cadenas) y Tres Cantos 13 y 15 ago 2025 frente a EFFIS
    2025 (cadenas 1 y 3: las otras necesitarían la previa de Tres Cantos, que los envoltorios no toman)."""
    out = res["fuera_de_muestra"]
    out["desfase_24jul_con_este_metodo"] = desfase_previa(EVENTOS["24jul"][0]) | {"r07": dict(zip("xy", DESFASE["24jul"]))}
    _vaciar()
    for nombre in FUERA_DE_MUESTRA:
        o = out.setdefault(nombre, {"desfase_previa_px": desfase_previa(nombre)})
        for entrada in TODAS:
            c = contexto(nombre, entrada)
            o[entrada] = _validar(c, quemado_ems(nombre, c.k) & c.valid, fuera_de_ems(nombre, k=c.k), tuple(CADENAS))
            contexto.cache_clear()
            _guardar(res)
        _vaciar()
    for nombre in OTRO_INCENDIO:
        o = out.setdefault(nombre, {})
        for entrada in TODAS:
            c = contexto(nombre, entrada)
            q25, lejos = verdad_effis(c.zona, c.k)
            if not q25.any():  # sin conexión ni caché, EFFIS 2025 no está: no hay verdad
                o["sin_verdad"] = "EFFIS 2025 no disponible"
                break
            o[entrada] = _validar(c, q25 & c.valid, lejos & c.valid, (1, 3))
            contexto.cache_clear()
            _guardar(res)
        _vaciar()


def exportacion_real(res):
    """Las cadenas de los escenarios 1 y 2, y sin cada paso, sobre las exportaciones reales de Copernicus Browser del 24
    jul (exportacion_real.medir_cadena_exportacion). La cadena del área quemada lleva dentro la del fuego."""
    previa("24jul"), aux("sierra-oeste-2026"), _indices_utm("analitica"), _indices_utm("basica")  # fuera del cronómetro

    def una(cad):
        pf, pq = [PASOS[n] for n in cad["fuego"]], lista(cad)
        r = exportacion.medir_cadena_exportacion(lambda c: ejecutar(c, pq)[0], lambda c: ejecutar(c, pf)[1])
        return {par: _compacto(v) | {"segundos": v["segundos"]} for par, v in r.items()}

    out = res["exportacion_real"]
    out["ingenuo"] = {par: _compacto(v) for par, v in exportacion.medir_cadena_exportacion().items()}
    for esc in (1, 2):
        cad = CADENAS[esc]
        r = out[f"escenario_{esc}"] = una(cad)
        rf = out[f"escenario_{esc}_filtros_de_fp"] = una(sin_cierre(cad))
        for par, v in r.items():
            _linea(f"exportación {esc}", "24jul", par[:6], v)
        ab = out[f"escenario_{esc}_ablacion"] = {}
        for n in cad["fuego"] + cad["quemado"]:
            s = una({"fuego": tuple(x for x in cad["fuego"] if x != n), "quemado": tuple(x for x in cad["quemado"] if x != n)})
            ab[n] = {par: {"sin_el_paso": s[par], "sin_el_paso_menos_cadena": diferencia(s[par], r[par])} for par in s}
            if n == "superposicion_rellenar":
                sf = una(sin_cierre(sin_paso(cad, n)))
                for par in sf:
                    ab[n][par] |= {"sin_el_paso_en_filtros": sf[par],
                                   "sin_el_paso_menos_filtros": diferencia(sf[par], rf[par])}
            for par, v in s.items():
                _linea(f"  exp {esc} sin {n}", "24jul", par[:6], v)
        _guardar(res)
    alt = out["alternativas"] = {}  # las de los escenarios 1 y 2, también sobre las exportaciones reales
    for nombre, (esc, cad) in ALTERNATIVAS.items():
        if esc in (1, 2):
            s, r = una(cad), out[f"escenario_{esc}"]
            alt[nombre] = {par: {"metricas": s[par], "alternativa_menos_cadena": diferencia(s[par], r[par])} for par in s}
    _guardar(res)
    # Cada filtro de «cinco» solo, con la etiqueta de su verificación: corrige filtros_familias de
    # resultados_exportacion_real.json, que lleva las etiquetas de antes y midió suelo_claro y no suelo_claro_sin_fuego
    todos = {f["nombre"]: f for m in (suelo, cicatriz, oscuras, reglas, fuego) for f in m.FILTROS}
    fam = [todos[n] | {"familia": f_, "recomendacion": rec} for n, (f_, rec) in VERIFICADOS.items()]
    m = exportacion.medir_exportacion(fam)
    out["filtros_familias"] = {
        "recomendacion": {n: list(v) for n, v in VERIFICADOS.items()},
        "como": "exportacion_real.medir_exportacion: cada filtro solo frente al ingenuo de cada par, sobre la imagen tal "
                "como llega (con las superposiciones de la básica). Sustituye a filtros_familias.real de "
                "resultados_exportacion_real.json.",
        "real": m}
    _guardar(res)


# ---------------------------------------------------------------- resúmenes (todas sus cifras salen de res)

def _rango(xs, nd=1):
    xs = [x for x in xs if x is not None]
    return [round(min(xs), nd), round(max(xs), nd)] if xs else None


def _n(x, nd=1, signo=False):
    """Un número como en el resto del repo: coma decimal, punto de miles y «−» (p. ej. −13,2 o 4.504)."""
    s = f"{x:{'+' if signo else ''},.{nd}f}".replace(",", " ").replace(".", ",").replace(" ", ".")
    return s.replace("-", "−")


def _r(r, nd=1, signo=False):
    """Un rango [a, b] para un texto: «de a a b», o «a» si son iguales."""
    return "—" if r is None else _n(r[0], nd, signo) if r[0] == r[1] else \
        f"de {_n(r[0], nd, signo)} a {_n(r[1], nd, signo)}"


def _fila(r):
    q, f = r["quemado"], r["fuego"]
    return {k: q[k] for k in ("iou", "ce", "oe", "area_err_pct", "fp_fuera_ha", "gris_ha", "gris_en_quemado_ems_ha")} | {
        "llamas_40m": f["llamas_40m"], "frente_40m": f["frente_40m"],
        "falso_fuego_fuera": f"{f['fp_fuera_px']}/{f['fp_fuera_componentes']}"}


def resumen_dos_filas(res):
    """Las dos filas de cada escenario y entrada, y los rangos de lo que hace cada una."""
    tabla, d_f, d_c, area_f, area_c, jpg60 = [], [], [], [], [], {}
    for e, cad in res["cadenas"].items():
        for ev, por in cad["resultados"].items():
            for ent, r in por.items():
                tabla.append({"escenario": int(e), "evento": ev, "entrada": ent}
                             | {fila: _fila(r[fila]) for fila in ("ingenuo", "filtros_de_fp", "filtros_y_cierre")})
                d_f.append(r["filtros_de_fp_menos_ingenuo"])
                d_c.append(r["cierre_menos_filtros_de_fp"])
                area_f.append(r["filtros_de_fp"]["quemado"]["area_err_pct"])
                area_c.append(r["filtros_y_cierre"]["quemado"]["area_err_pct"])
                if ent == "jpg60":
                    jpg60[f"escenario {e}, {ev}"] = round(100 * r["filtros_de_fp_menos_ingenuo"]["oe"], 2)
    rg = lambda ds, k, f=1: _rango([f * x[k] for x in ds], 4 if f == 1 else 2)  # noqa: E731
    mas_de_1 = sorted(f"escenario {x['escenario']}, {x['evento']}, {x['entrada']} "
                      f"({_n(100 * (x['filtros_de_fp']['oe'] - x['ingenuo']['oe']), 2, True)})" for x in tabla
                      if round(100 * (x["filtros_de_fp"]["oe"] - x["ingenuo"]["oe"]), 2) > 1)
    out = {"filtros_de_fp_menos_ingenuo": {"iou": rg(d_f, "iou"), "oe_puntos": rg(d_f, "oe", 100),
                                           "ce_puntos": rg(d_f, "ce", 100), "fp_fuera_ha": _rango([x["fp_fuera_ha"] for x in d_f])},
           "cierre_menos_filtros_de_fp": {"iou": rg(d_c, "iou"), "oe_puntos": rg(d_c, "oe", 100),
                                          "ce_puntos": rg(d_c, "ce", 100), "gris_ha": _rango([x["gris_ha"] for x in d_c])},
           "area_err_pct": {"filtros_de_fp": _rango(area_f), "filtros_y_cierre": _rango(area_c)},
           "jpg60_oe_de_los_filtros_de_fp_puntos": jpg60,
           "jpg60_supera_1_punto": sorted(k for k, v in jpg60.items() if v > 1),
           "filtros_de_fp_suben_la_oe_mas_de_1_punto": mas_de_1}
    a, b, o, i = out["area_err_pct"]["filtros_de_fp"], out["area_err_pct"]["filtros_y_cierre"], \
        out["filtros_de_fp_menos_ingenuo"]["oe_puntos"], out["filtros_de_fp_menos_ingenuo"]["iou"]
    co, cc = out["cierre_menos_filtros_de_fp"]["oe_puntos"], out["cierre_menos_filtros_de_fp"]["ce_puntos"]
    supera = out["jpg60_supera_1_punto"]
    texto_jpg60 = ("En jpg60 los filtros solos cambian la OE " + ", ".join(f"{_n(v, 2, True)} ({k})" for k, v in jpg60.items())
                   + (f": superan el criterio de +1 punto en {', '.join(supera)}. " if supera else
                      ": no superan el criterio de +1 punto. ")) if jpg60 else ""
    out["texto"] = (
        f"Sin el cierre (fila «filtros de FP»), el error de área va {_r(a, 1, True)} %, la OE cambia {_r(o, 2, True)} "
        f"puntos frente al ingenuo y la IoU {_r(i, 4, True)}. La bajada de la OE es del cierre ({_r(co, 2, True)} "
        f"puntos), que cambia la CE {_r(cc, 2, True)} puntos; con él, el área va {_r(b, 1, True)} %. " + texto_jpg60
        + ("Los filtros solos suben la OE más de 1 punto en: " + "; ".join(mas_de_1) + ". " if mas_de_1 else "")
        + "La integración leyó mal esta cifra: decía que sin el cierre el error de área se iba a −7/−25 %, y esos eran "
          "los cambios en puntos.")
    return {"tabla": tabla} | out


def _fuera_filas(res, paso, nombres=FUERA_DE_MUESTRA):
    """Lo que quita `paso` en cada fecha fuera de muestra, entrada y cadena (en la fila de los filtros)."""
    filas = []
    for nombre in nombres:
        for ent, r in res["fuera_de_muestra"].get(nombre, {}).items():
            if not isinstance(r, dict) or "ingenuo" not in r:
                continue
            for k, x in r.items():
                if k.startswith("escenario_") and paso in x["el_paso_quita"]:
                    filas.append({"escenario": int(k[-1]), "fecha": nombre.split("/")[1], "entrada": ent,
                                  "quemado_ref_ingenuo_ha": r["ingenuo"]["quemado_ref_ha"]} | x["el_paso_quita"][paso])
    return filas


def resumen_cercania(res):
    """Balance de la cercanía: lo que quita de FP fuera frente a lo que quita de quemado (todo el quemado de EMS en los
    eventos, con la zona gris quemada aparte; EMS fuera de muestra; EFFIS 2025 en Tres Cantos, separando lo que está a
    más de 5 km del mayor trozo de la referencia, que es otro incendio), con el ancla nueva y con las alternativas (el
    ancla de antes, condicionada al fuego, otras anclas y el ±20 %)."""
    eventos_ = [{"escenario": int(e), "fecha": ev, "entrada": ent} | {k: b[k] for k in (
                "quita_fp_fuera_ha", "quita_gris_en_quemado_ems_ha", "quita_quemado_ems_ha", "sube_oe_puntos")}
                for e, cad in res["cadenas"].items() for ev, por in cad.get("cercania", {}).items()
                for ent, b in por.items()]
    filas = {}  # fuera de muestra: lo que quita, con la parte de la referencia a más de 5 km del mayor trozo
    for nombre in FUERA_DE_MUESTRA + OTRO_INCENDIO:
        for ent, r in res["fuera_de_muestra"].get(nombre, {}).items():
            for k, x in (r.items() if isinstance(r, dict) and "ingenuo" in r else ()):
                if k.startswith("escenario_") and "cercania_evento" in x["el_paso_quita"]:
                    t, q = x.get("cercania_quita_de_la_referencia") or {}, x["el_paso_quita"]["cercania_evento"]
                    filas.setdefault(nombre in OTRO_INCENDIO, []).append(
                        {"escenario": int(k[-1]), "fecha": nombre.split("/")[1], "entrada": ent,
                         "quemado_ref_ingenuo_ha": r["ingenuo"]["quemado_ref_ha"]} | q
                        | {"a_mas_de_5km_del_mayor_ha": min(t.get("a_mas_de_5km_del_mayor_ha", 0.0), q["quemado_ref_ha"]),
                           "trozos": t.get("trozos", [])})
    fuera, tc = filas.get(False, []), filas.get(True, [])
    otras = {}  # alternativas menos cadena en la fila de los filtros (quemado_ha negativo: la alternativa pierde quemado)
    for n, alt in res["alternativas"].items():
        if "_cercania_" in n:
            f_ = [{"fecha": ev, "entrada": ent, "fp_fuera_ha": x["filtros_de_fp_menos_cadena"]["fp_fuera_ha"],
                   "quemado_ha": x["filtros_de_fp_menos_cadena"].get("quemado_ems_ha"),
                   "gris_en_quemado_ems_ha": x["filtros_de_fp_menos_cadena"]["gris_en_quemado_ems_ha"]}
                  for ev, por in alt["resultados"].items() for ent, x in por.items() if "filtros_de_fp_menos_cadena" in x]
            f_ += [{"fecha": nombre.split("/")[1], "entrada": ent,
                    "fp_fuera_ha": r["alternativas"][n]["alternativa_menos_cadena"]["fp_fuera_ha"],
                    "quemado_ha": r["alternativas"][n]["alternativa_menos_cadena"]["quemado_ref_ha"]}
                   for nombre in FUERA_DE_MUESTRA + OTRO_INCENDIO
                   for ent, r in res["fuera_de_muestra"].get(nombre, {}).items()
                   if isinstance(r, dict) and n in r.get("alternativas", {})]
            otras[n] = f_
    # «usar»: en ningún caso quita más quemado que FP y nunca más del 1 % del quemado; «condicionada»: lo mismo si no se
    # cuenta el quemado a más de 5 km del mayor trozo de la referencia (otro incendio, que la cercanía quita por diseño)
    ev_ok = all(x["quita_fp_fuera_ha"] >= x["quita_quemado_ems_ha"] for x in eventos_)
    cerca = [max(x["quemado_ref_ha"] - x["a_mas_de_5km_del_mayor_ha"], 0) for x in fuera + tc]
    pct = [100 * x["quemado_ref_ha"] / x["quemado_ref_ingenuo_ha"] for x in fuera + tc if x["quemado_ref_ingenuo_ha"]]
    pct_cerca = [100 * q / x["quemado_ref_ingenuo_ha"] for q, x in zip(cerca, fuera + tc) if x["quemado_ref_ingenuo_ha"]]
    if ev_ok and all(x["fp_fuera_ha"] >= x["quemado_ref_ha"] for x in fuera + tc) and max(pct, default=0) <= 1:
        estado = "usar"
    elif ev_ok and all(x["fp_fuera_ha"] >= q for q, x in zip(cerca, fuera + tc)) and max(pct_cerca, default=0) <= 1:
        estado = "condicionada"
    else:
        total_fp = sum(x["quita_fp_fuera_ha"] for x in eventos_) + sum(x["fp_fuera_ha"] for x in fuera + tc)
        total_q = sum(x["quita_quemado_ems_ha"] for x in eventos_) + sum(x["quemado_ref_ha"] for x in fuera + tc)
        estado = "opcional" if total_fp > total_q else "descartar"
    ev = {f: [x for x in eventos_ if x["fecha"] == f] for f in EVENTOS}
    rg = lambda xs, k: _r(_rango([x[k] for x in xs]))  # noqa: E731
    peor = {n: min((x["quemado_ha"] or 0 for x in f), default=0) for n, f in otras.items()}
    trozos = sorted({(t["ha"], t["km_al_mayor_de_la_referencia"]) for x in tc for t in x["trozos"][:1]})
    texto = (
        f"Con el ancla nueva, el 24 jul la cercanía quita {rg(ev['24jul'], 'quita_fp_fuera_ha')} ha de FP fuera y "
        f"{rg(ev['24jul'], 'quita_gris_en_quemado_ems_ha')} ha de zona gris que EMS da como quemada (quemado probable; "
        f"{rg(ev['24jul'], 'quita_quemado_ems_ha')} ha de quemado de EMS en total); el 26 jul, "
        f"{rg(ev['26jul'], 'quita_fp_fuera_ha')} ha de FP y {rg(ev['26jul'], 'quita_quemado_ems_ha')} ha de quemado de "
        f"EMS. Fuera de muestra (29 jul, 2 y 8 ago, frente a EMS) quita {rg(fuera, 'fp_fuera_ha')} ha de FP y "
        f"{rg(fuera, 'quemado_ref_ha')} ha de quemado. En Tres Cantos 2025 (otra zona, frente a EFFIS 2025, la única "
        f"validación independiente del ancla) quita {rg(tc, 'fp_fuera_ha')} ha de FP y {rg(tc, 'quemado_ref_ha')} ha "
        f"de quemado (como mucho el {_n(max(pct, default=0), 2)} % del que detecta el ingenuo), y de eso "
        f"{rg(tc, 'a_mas_de_5km_del_mayor_ha')} ha están a más de 5 km del incendio de Tres Cantos"
        + (" (el mayor trozo en cada entrada: " + "; ".join(f"{_n(h)} ha a {_n(km)} km" for h, km in trozos) + ")"
           if trozos else "")
        + ": es otro incendio de 2025, que la cercanía quita por diseño. Regla: «usar» si en ninguna fecha, cadena ni "
          "entrada quita más quemado que FP y nunca más del 1 % del quemado; «condicionada» si eso solo falla por "
          "quemado a más de 5 km del mayor trozo de la referencia (otro incendio): se usa para caracterizar el "
          "incendio, no para cartografiar todo lo quemado de la imagen; «opcional» si en total quita más FP que "
          f"quemado. Queda: {estado}. Lo que más quemado pierde cada alternativa frente a la cadena, en la fila de los "
          "filtros y en cualquier fecha (negativo: pierde): "
        + "; ".join(f"{n} {_n(v, 0)} ha" for n, v in peor.items())
        + ". La versión condicionada al fuego no lo arregla: basta que sobrevivan unos píxeles de fuego para que vuelva "
          "a ser la de antes.")
    return {"estado": estado, "eventos": eventos_, "fuera_de_muestra": fuera, "tres_cantos_effis": tc,
            "alternativas": otras, "texto": texto}


def _fuego_fila(r):
    f = r["fuego"]
    return {"llamas_40m": f["llamas_40m"], "frente_40m": f["frente_40m"], "falso_fuego_fuera": [f["fp_fuera_px"],
            f["fp_fuera_componentes"]], "px_gris": f["px_gris"]}


def resumen_semilla(res):
    """Las variantes de la semilla por formato en los eventos, las escenas tranquilas y las exportaciones reales."""
    variantes = {1: {"en_todo_formato": None, "solo_png": "1_semilla_solo_png"},
                 2: {"salvo_jpeg_grueso": None, "en_todo_formato": "2_semilla_en_todo_formato",
                     "solo_png": "2_semilla_solo_png"}}
    eventos_, tranquilas, exportaciones = [], {}, {}
    for e, vs in variantes.items():
        for ev, por in res["cadenas"][str(e)]["resultados"].items():
            for ent, r in por.items():
                fila = {"escenario": e, "fecha": ev, "entrada": ent, "ingenuo": _fuego_fila(r["ingenuo"])}
                for v, alt in vs.items():
                    fila[v] = _fuego_fila(r["filtros_y_cierre"] if alt is None
                                          else res["alternativas"][alt]["resultados"][ev][ent]["metricas"])
                eventos_.append(fila)
        tot = res["fuego_sin_incendio_total"]
        tranquilas[str(e)] = {ent: {v: tot[ent].get(f"escenario_{e}" if alt is None else f"alternativa_{alt}")
                                    for v, alt in vs.items()} for ent in ("png", "jpg90", "png60", "jpg60") if ent in tot}
        x = res.get("exportacion_real", {})
        if x:
            exportaciones[str(e)] = {par: {v: _fuego_fila(x[f"escenario_{e}"][par] if alt is None
                                                         else x["alternativas"][alt][par]["metricas"])
                                           for v, alt in vs.items()} for par in x[f"escenario_{e}"]}
    omision = {f"{x['fecha']} {x['entrada']}": x["ingenuo"]["llamas_40m"] for x in eventos_
               if x["escenario"] == 1 and x["entrada"] == "jpg60"}

    def ev(e, f, ent, v):
        x = next((x for x in eventos_ if (x["escenario"], x["fecha"], x["entrada"]) == (e, f, ent)), None)
        return x and x[v]

    def ff(v):  # falso fuego en px/componentes, con las llamas
        return "—" if not v else f"{v['llamas_40m']} llamas y {v['falso_fuego_fuera'][0]}/{v['falso_fuego_fuera'][1]}"

    def tq(e, ent, v):
        x = tranquilas.get(str(e), {}).get(ent, {}).get(v)
        return "—" if not x else f"{x['px']}/{x['componentes']}"

    def ex(e, v):
        return ff(exportaciones.get(str(e), {}).get("basica_jpg", {}).get(v))

    decision = {
        "png": "Semilla en los dos escenarios. Con PNG las dos variantes son la misma; el 24 jul en png el escenario 1 "
               f"pasa de {ff(ev(1, '24jul', 'png', 'ingenuo'))} a {ff(ev(1, '24jul', 'png', 'en_todo_formato'))} "
               "(llamas de EMS y falso fuego fuera, px/componentes).",
        "jpg_20m": "Semilla en los dos escenarios. Con jpg90 no cuesta llamas: el 24 jul "
                   f"{ff(ev(1, '24jul', 'jpg90', 'en_todo_formato'))} con ella y {ff(ev(1, '24jul', 'jpg90', 'solo_png'))} "
                   f"sin ella; el 26 jul {ff(ev(1, '26jul', 'jpg90', 'en_todo_formato'))} y "
                   f"{ff(ev(1, '26jul', 'jpg90', 'solo_png'))}. En las 6 escenas tranquilas el falso fuego es "
                   f"{tq(1, 'jpg90', 'en_todo_formato')} con ella y {tq(1, 'jpg90', 'solo_png')} sin ella (escenario 1), "
                   f"{tq(2, 'jpg90', 'en_todo_formato')} y {tq(2, 'jpg90', 'solo_png')} (escenario 2).",
        "jpg_60m": "Escenario 1: semilla. Con ella, el 24 jul "
                   f"{ff(ev(1, '24jul', 'jpg60', 'en_todo_formato'))}, el 26 jul {ff(ev(1, '26jul', 'jpg60', 'en_todo_formato'))}, "
                   f"{tq(1, 'jpg60', 'en_todo_formato')} en las tranquilas y {ex(1, 'en_todo_formato')} en la básica JPG "
                   f"real; sin ella, {ff(ev(1, '24jul', 'jpg60', 'solo_png'))}, {ff(ev(1, '26jul', 'jpg60', 'solo_png'))}, "
                   f"{tq(1, 'jpg60', 'solo_png')} y {ex(1, 'solo_png')}: sin persistencia que lo quite, el falso fuego se "
                   "multiplica, y se acepta perder una llama. Escenario 2: sin semilla. Sin ella, el 24 jul "
                   f"{ff(ev(2, '24jul', 'jpg60', 'salvo_jpeg_grueso'))}, el 26 jul "
                   f"{ff(ev(2, '26jul', 'jpg60', 'salvo_jpeg_grueso'))}, {tq(2, 'jpg60', 'salvo_jpeg_grueso')} en las "
                   f"tranquilas y {ex(2, 'salvo_jpeg_grueso')} en la básica JPG; con ella, "
                   f"{ff(ev(2, '24jul', 'jpg60', 'en_todo_formato'))}, {ff(ev(2, '26jul', 'jpg60', 'en_todo_formato'))}, "
                   f"{tq(2, 'jpg60', 'en_todo_formato')} y {ex(2, 'en_todo_formato')}: la persistencia quita la mayor "
                   "parte del falso fuego y se recupera una llama del 24 jul y otra de la JPG real, a cambio de unos "
                   "píxeles de falso fuego.",
        "omision": ("Con jpg60 el detector ingenuo solo ve " + ", ".join(f"{v} ({k})" for k, v in omision.items())
                    + " llamas de EMS: ahí el problema del fuego es la omisión, no el falso fuego.") if omision else ""}
    return {"eventos": eventos_, "escenas_tranquilas_6": tranquilas, "exportaciones_reales": exportaciones,
            "decision": decision}


def resumen_umbrales(res):
    """TABLA_UMBRALES con lo que hace cada paso fuera de muestra, en rangos por fecha: frente a EMS en la Sierra Oeste
    y frente a EFFIS 2025 en Tres Cantos (solo cadenas 1 y 3). quemado_ref_ha es el quemado de la referencia."""
    nombres = FUERA_DE_MUESTRA + OTRO_INCENDIO
    out = []
    for t in TABLA_UMBRALES:
        x = dict(t)
        if t["paso"] in PASOS:
            por = {}
            for f in _fuera_filas(res, t["paso"], nombres):
                d = por.setdefault(f["fecha"], {k: [] for k in ("fp_fuera_ha", "quemado_ref_ha", "falso_fuego_px",
                                                                "fuego_px")})
                for k in d:
                    d[k].append(f[k])
            x["fuera_de_muestra_quita"] = {fecha: {k: _rango(v) for k, v in d.items()} for fecha, d in por.items()}
        out.append(x)
    cierre = {}
    for nombre in nombres:
        for ent, r in res["fuera_de_muestra"].get(nombre, {}).items():
            for k, x in (r.items() if isinstance(r, dict) else ()):
                if k.startswith("escenario_"):
                    d = cierre.setdefault(nombre.split("/")[1], {"fp_fuera_ha": [], "quemado_ref_ha": []})
                    for m in d:
                        d[m].append(x["filtros_y_cierre"][m] - x["filtros_de_fp"][m])
    for x in out:
        if x["paso"] == "cierre_40m":
            x["fuera_de_muestra_anade"] = {f: {k: _rango(v) for k, v in d.items()} for f, d in cierre.items()}
    return out


def resumen_catalogo(res):
    """El solape entre el dominio de EMS y fuera_de_ems, que el catálogo da al dominio y fp_fuera_ha cuenta en las dos."""
    return {"como": "Zonas disjuntas: dominio, fuera_de_ems sin el dominio y zona gris. fp_fuera_ha de las métricas "
                    "(comun.evaluar) se deja como estaba, igual para todos los filtros: incluye el solape.",
            "solape": {ev: {ent: c["solape_dominio_fuera"] for ent, c in por.items()} for ev, por in res["catalogo"].items()}}


def fuego_dominio():
    """El fuego dentro del dominio de EMS, del catálogo de la familia fuego (resultados_fuego.json), y por qué EMS no
    permite puntuarlo."""
    d = json.loads((AQUI / "resultados_fuego.json").read_text())["catalogo"]
    out = {ev: {ent: {"px_dominio": r["px_dominio"], "px_dominio_no_descrito": r["px_dominio_no_descrito"],
                      "dominio_no_descrito_ha": {k: v for k, v in r["dominio_no_descrito"].items() if v}}
                for ent, r in por.items()} for ev, por in d.items()}
    return {"por_evento": out, "porque_no_se_puntua": (
        "EMS dibuja el fuego como líneas de frente y puntos de llama, no como un área. Dentro del dominio, un píxel de "
        "fuego lejos de ellos (dominio_no_descrito: a más de 40 m de frentes y llamas y a más de 100 m del borde del "
        "quemado) es casi siempre fuego real que EMS no dibuja: en la familia fuego, dentro_quemado y otro_fuego_real "
        "son casi todo ese fuego con bandas y PNG. Así que EMS no permite separar falso fuego de fuego sin dibujar "
        "dentro del dominio, y el falso fuego solo se puntúa fuera de EMS."),
        "error_de_etiqueta": (
        "semilla_255 llama tejado o superficie clara a lo que solo existe en 8 bits con B12 = 255. Fuera de EMS es "
        "correcto (31 muestras: WorldCover 50, sin emisión). Dentro de EMS no: los 2 componentes del dominio del 26 jul en "
        "PNG son fuego real (B12/B11 2,04 y 2,36) y en la zona gris del 24 jul 44 de sus 51 px caen en quemado de EMS "
        "(la muestra emite, 3,41): son halos de fuego que solo ve el PNG (verificación de fuego). En el catálogo, "
        "semilla_255 dentro de EMS o en la zona gris quemada (fuego.gris_en_quemado_ems) no es un tejado.")}


def resumenes(res):
    res["dos_filas"] = resumen_dos_filas(res)
    res["cercania"] = resumen_cercania(res)
    res["semilla_por_formato"] = resumen_semilla(res)
    res["tabla_umbrales"] = resumen_umbrales(res)
    res["catalogo_disjunto"] = resumen_catalogo(res)
    res["fuego_dominio"] = fuego_dominio()


def criterio_por_paso(res):
    """Mide bases, costes heredados y piezas, sin el cierre. Lee también resultados anteriores para la regresión;
    esos JSON solo traían la ablación de eventos con cierre y se identifican como tal, sin hacerlos pasar por nuevos.
    Las cifras de fuera de muestra usan el denominador del ingenuo, nunca el área que deja la cadena."""
    out = {}
    for esc, cad in res["cadenas"].items():
        pasos = out[esc] = {}
        for n in cad["quemado"] + [p for p in cad.get("fuego", []) if esc in HEREDADOS and p in PIEZAS_FUEGO]:
            if n.startswith("cierre_"):
                continue
            detector = "quemado" if n in cad["quemado"] else "fuego"
            tipo = "base" if esc not in HEREDADOS else "heredado" if n in HEREDADOS[esc] else "pieza"
            eventos_ = []
            for ev in EVENTOS:
                for entrada in cad["entradas"]:
                    ab = cad["ablacion"][n][ev][entrada]
                    clave = ("sin_el_paso_menos_filtros" if "sin_el_paso_menos_filtros" in ab
                             else "sin_el_paso_menos_cadena")
                    d = ab[clave]
                    eventos_.append({"fecha": ev, "entrada": entrada, "fila":
                                     "filtros_de_fp" if clave.endswith("filtros") else "anterior_con_cierre",
                                     "quita_fp_fuera_ha": d["fp_fuera_ha"], "baja_ce_puntos": round(100 * d["ce"], 4),
                                     "sube_oe_puntos": round(-100 * d["oe"], 4), "delta_iou": -d["iou"],
                                     "quita_falso_fuego_px": d.get("fuego_fp_fuera_px", 0),
                                     "quita_llamas_ems": d.get("llamas", 0)})
            # Las imágenes simuladas no llevan dibujos: la prueba de ese paso está en las exportaciones reales.
            if n == "superposicion_rellenar":
                for entrada, ab in res["exportacion_real"][f"escenario_{esc}_ablacion"][n].items():
                    clave = ("sin_el_paso_menos_filtros" if "sin_el_paso_menos_filtros" in ab
                             else "sin_el_paso_menos_cadena")
                    d = ab[clave]
                    eventos_.append({"fecha": "24jul", "entrada": entrada, "fila":
                                     "filtros_de_fp" if clave.endswith("filtros") else "anterior_con_cierre",
                                     "quita_fp_fuera_ha": d["fp_fuera_ha"], "baja_ce_puntos": round(100 * d["ce"], 4),
                                     "sube_oe_puntos": round(-100 * d["oe"], 4), "delta_iou": -d["iou"]})
            for x in eventos_:
                x["beneficio"] = (x["quita_fp_fuera_ha"] > 0 or x["baja_ce_puntos"] > 0
                                  or (detector == "fuego" and x["quita_falso_fuego_px"] > 0))
                x["oe_cumple"] = x["sube_oe_puntos"] <= 1
            fuera = []
            for fecha in FUERA_DE_MUESTRA:
                for entrada in cad["entradas"]:
                    r = res["fuera_de_muestra"][fecha][entrada]
                    d = r[f"escenario_{esc}"]["el_paso_quita"][n]
                    base = r["ingenuo"].get("quemado_ref_ha_sin_redondear", r["ingenuo"]["quemado_ref_ha"])
                    quita = d.get("quemado_ref_ha_sin_redondear", d["quemado_ref_ha"])
                    assert base > 0, (fecha, entrada, "sin denominador para el criterio")
                    fuera.append({"fecha": fecha, "entrada": entrada, "quita_fp_fuera_ha": d["fp_fuera_ha"],
                                  "quita_quemado_ems_ha": quita, "quemado_ems_ingenuo_ha": base,
                                  "quita_quemado_ems_pct": 100 * quita / base, "cumple": quita <= 0.01 * base})
            a = any(x["beneficio"] for x in eventos_) and all(x["oe_cumple"] for x in eventos_)
            b = all(x["cumple"] for x in fuera)
            pasos[n] = {"tipo": tipo, "escenario_base": BASES[esc], "detector": detector,
                        "a_cumple": a, "b_cumple": b, "cumple": a and b,
                        "condicion": cad.get("condiciones", {}).get(n),
                        "eventos": eventos_, "fuera_de_muestra": fuera}
    return out


def comprobar_criterio(res):
    """Exige (a)/(b) en las bases y piezas; conserva las cifras de los heredados sin excluirlos por ellas."""
    res["criterio_por_paso"] = criterio_por_paso(res)
    fallos = []
    for esc, pasos in res["criterio_por_paso"].items():
        for n, r in pasos.items():
            if r["tipo"] == "heredado":
                continue
            if not r["a_cumple"]:
                fallos.append(f"E{esc} {n}: incumple (a)")
            for x in r["fuera_de_muestra"]:
                if not x["cumple"]:
                    fallos.append(f"E{esc} {n}: incumple (b), {x['fecha'].split('/')[-1]} {x['entrada']}: "
                                  f"{x['quita_quemado_ems_ha']:.2f}/{x['quemado_ems_ingenuo_ha']:.2f} ha "
                                  f"= {x['quita_quemado_ems_pct']:.4f} % > 1 %")
    assert not fallos, "Criterio incumplido:\n" + "\n".join(fallos)
    print("criterio de bases y piezas OK (a y b; todas las fechas y entradas; costes heredados publicados)", flush=True)


def criterio_alternativas(res):
    """Beneficio de cada alternativa de suelo/dNBR y del carbón restringido, siempre sin cierre.
    Guarda cada fecha/entrada y el coste exacto de EMS, también cuando el incumplimiento queda cerca del 1 %."""
    out = {}
    for nombre in ("1+suelo_claro_sin_fuego", "2+dnbr_o_suelo_claro_sin_fuego",
                   "3+suelo_claro_o_swir1_sin_fuego", "2+dnbr_bajo", "2_carbon_solo_jpeg_o_grueso"):
        alt = res["alternativas"][nombre]
        eventos_, fuera = [], []
        for ev, por in alt["resultados"].items():
            for entrada, r in por.items():
                d = r["filtros_de_fp_menos_cadena"]
                eventos_.append({"fecha": ev, "entrada": entrada, "quita_fp_fuera_ha": -d["fp_fuera_ha"],
                                 "delta_iou": d["iou"], "baja_ce_puntos": round(-100 * d["ce"], 4),
                                 "sube_oe_puntos": round(100 * d["oe"], 4)})
        for fecha in FUERA_DE_MUESTRA:
            for entrada in alt["entradas"]:
                r = res["fuera_de_muestra"][fecha][entrada]
                d = r["alternativas"][nombre]["alternativa_menos_cadena"]
                base, quita = r["ingenuo"]["quemado_ref_ha_sin_redondear"], -d["quemado_ref_ha_sin_redondear"]
                fuera.append({"fecha": fecha, "entrada": entrada, "quita_fp_fuera_ha": -d["fp_fuera_ha"],
                              "quita_quemado_ems_ha": quita, "quemado_ems_ingenuo_ha": base,
                              "quita_quemado_ems_pct": 100 * quita / base, "cumple": quita <= 0.01 * base})
        out[nombre] = {"eventos": eventos_, "fuera_de_muestra": fuera,
                       "entradas_que_cumplen_b": [e for e in alt["entradas"]
                                                  if all(x["cumple"] for x in fuera if x["entrada"] == e)]}
    return out


# ---------------------------------------------------------------- autocomprobación

def _autocomprobacion():
    z = np.zeros((9, 9), bool)
    q, f, valid = z.copy(), z.copy(), ~z
    q[1:5, 1:5], f[2, 2], valid[8, 8] = True, True, False
    c = SimpleNamespace(quemado=q, fuego=f, valid=valid, shape=z.shape)
    visto = []

    def crece(x):
        m = x.quemado.copy()
        m[7, 7] = m[8, 8] = True
        return m

    pasos = [dict(nombre="todo_el_fuego", aplica="fuego", f=lambda x: x.fuego),
             dict(nombre="mira", aplica="quemado", f=lambda x: visto.append(x.fuego.copy()) or z),
             dict(nombre="fila_1", aplica="quemado", f=lambda x: np.broadcast_to(np.arange(9)[:, None] == 1, z.shape)),
             dict(nombre="crece", aplica="quemado", sustituye=True, f=crece)]
    qq, ff, seg = ejecutar(c, pasos)
    # el fuego se limpia antes y el área quemada ve el fuego limpio; quitar y sustituir; c no cambia
    assert not ff.any() and not visto[0].any() and c.fuego[2, 2] and c.quemado is q and q.sum() == 16
    assert qq.sum() == 16 - 4 + 1 and qq[7, 7] and not qq[8, 8] and not qq[1].any() and list(seg) == [p["nombre"] for p in pasos]
    # la malla de 60 m llevada a la nativa y reducida vuelve a ser la misma
    a = np.arange(7 * 8).reshape(7, 8)
    for forma in ((20, 23), (21, 24), (22, 25)):  # 22 = 7·3 + 1: la última fila no la usa ningún píxel reducido
        assert (reducir(_repetir(a, 3, forma), 3) == a).all() and _repetir(a, 3, forma).shape == forma, forma
    assert _repetir(np.zeros((7, 8, 3)), 3, (22, 25)).shape == (22, 25, 3)
    # el cierre en metros (40 m): 5×5 a 20 m cierra un hueco de 3 px, 3×3 a 60 m no, y con 100 m/px no se aplica
    g = np.zeros((12, 20), bool)
    g[2:10, 2:8], g[2:10, 11:17] = True, True
    con_px = lambda px: SimpleNamespace(quemado=g, valid=np.ones_like(g), T=Affine(px, 0, 0, 0, -px, 0))  # noqa: E731
    assert cierre_m(con_px(20))[5, 8:11].all() and not cierre_m(con_px(60))[5, 8:11].any()
    assert cierre_m(con_px(60))[2:10, 2:8].all() and cierre_m(con_px(100)) is g
    # superposiciones: sin barra no se toca nada; con barra se quita del fuego y del área quemada
    tc = np.full((60, 80, 3), 120, np.uint8)
    sw = np.stack([np.full((60, 80), v, np.uint8) for v in (90, 140, 50)], -1)
    todo = np.ones((60, 80), bool)
    s = SimpleNamespace(extra=SimpleNamespace(tc=tc, swir=sw), shape=(60, 80), entrada="png", quemado=todo, valid=todo)
    assert not con_barra(s) and not superposicion_fuego(s).any() and superposicion_quemado(s) is todo
    tc2, sw2 = tc.copy(), sw.copy()
    tc2[:4] //= 2
    sw2[:4] //= 2
    s.extra = SimpleNamespace(tc=tc2, swir=sw2)
    assert con_barra(s) and superposicion_fuego(s)[:4].all() and not superposicion_fuego(s)[10:].any()
    assert not superposicion_quemado(s)[:4].any() and superposicion_quemado(s)[4:].all()
    # el envoltorio de la exportación solo cambia lo que tiene c.descarga, y el de fecha solo las de FUERA_DE_MUESTRA
    m = SimpleNamespace(g=lambda c: "original")
    _envolver(m, "g", lambda c: "utm")
    assert m.g(SimpleNamespace()) == "original" and m.g(SimpleNamespace(descarga="basica")) == "utm"
    m = SimpleNamespace(g=lambda c: "original")
    _envolver(m, "g", lambda c: "utm", lambda c: "fecha")
    assert m.g(SimpleNamespace(escena=FUERA_DE_MUESTRA[0])) == "fecha" and m.g(SimpleNamespace(escena=PREVIA)) == "original"
    assert m.g(SimpleNamespace(escena=FUERA_DE_MUESTRA[0], descarga="basica")) == "utm"
    # la semilla por formato: el formato sale de la extensión (c.formato en las exportaciones) y el píxel de c.T
    assert es_jpeg(SimpleNamespace(entrada="jpg60")) and not es_jpeg(SimpleNamespace(entrada="png60"))
    assert es_jpeg(SimpleNamespace(entrada="basica_jpg", formato="jpg"))
    assert not es_jpeg(SimpleNamespace(entrada="basica_png", formato="png"))
    s255 = np.zeros((6, 6), bool)
    s255[1:3, 1:3] = True  # un 255 con ρ8A de tejado (0,5): la semilla estricta lo quita
    r = {"B12": np.where(s255, 0.79, 0.1).astype(np.float32), "B8A": np.where(s255, 0.5, 0.2).astype(np.float32)}
    c2 = SimpleNamespace(b=r, fuego=fuego_benchmark(r, s255), shape=s255.shape, extra=SimpleNamespace(b12_255=s255),
                         valid=np.ones_like(s255), entrada="jpg90", T=Affine(20, 0, 0, 0, -20, 0))
    assert c2.fuego[s255].all() and (semilla_salvo_jpeg_grueso(c2) == s255).all() and not semilla_solo_png(c2).any()
    assert not semilla_salvo_jpeg_grueso(SimpleNamespace(**vars(c2) | {"T": Affine(60, 0, 0, 0, -60, 0)})).any()
    assert (semilla_solo_png(SimpleNamespace(**vars(c2) | {"entrada": "png"})) == s255).all()
    # E2 hereda el carbón en todas las entradas; la restricción solo pertenece a la alternativa.
    pc = next(p for p in lista(CADENAS[2]) if p["nombre"] == "componente_sin_carbon")
    for entrada, metros, activo in (("png", 20, True), ("jpg90", 20, True),
                                    ("png60", 60, True), ("jpg60", 60, True)):
        x = SimpleNamespace(**vars(c2) | {"entrada": entrada, "T": Affine(metros, 0, 0, 0, -metros, 0)})
        assert paso_activo(x, pc) == activo
        assert np.array_equal(mascara_paso(x, pc, lambda c, rel: s255, rel=0.36),
                              s255 if activo else np.zeros_like(s255))
    assert not any(p.get("condicion") for p in lista(CADENAS[1]))
    assert not any(p.get("condicion") for p in lista(ALTERNATIVAS["2+dnbr_o_suelo_claro_sin_fuego"][1]))
    pc_alt = next(p for p in lista(ALTERNATIVAS["2_carbon_solo_jpeg_o_grueso"][1])
                  if p["nombre"] == "componente_sin_carbon")
    for entrada, metros, activo in (("png", 20, False), ("jpg90", 20, True),
                                    ("png60", 60, True), ("jpg60", 60, True)):
        x = SimpleNamespace(**vars(c2) | {"entrada": entrada, "T": Affine(metros, 0, 0, 0, -metros, 0)})
        assert paso_activo(x, pc_alt) == activo
        assert np.array_equal(mascara_paso(x, pc_alt, lambda c, rel: s255, rel=0.36),
                              s255 if activo else np.zeros_like(s255))
    # las dos filas: sin el cierre y sin un paso, en el fuego y en el área quemada
    assert not any(n.startswith("cierre_") for n in sin_cierre(CADENAS[1])["quemado"])
    assert sin_cierre(CADENAS[1])["fuego"] == CADENAS[1]["fuego"] and "destello" not in sin_paso(CADENAS[1], "destello")["fuego"]
    # números como en el repo
    assert _n(-13.2) == "−13,2" and _n(4504, 0) == "4.504" and _n(3.1, 1, True) == "+3,1" and _r([1, 1]) == "1,0"
    # cada paso de cada cadena tiene su fila en la tabla de umbrales, y las etiquetas verificadas son de filtros de «cinco»
    usados = {n for cad in CADENAS.values() for n in cad["fuego"] + cad["quemado"]}
    assert usados <= {t["paso"] for t in TABLA_UMBRALES}, usados - {t["paso"] for t in TABLA_UMBRALES}
    todos = {f["nombre"]: f for mod in (suelo, cicatriz, oscuras, reglas, fuego) for f in mod.FILTROS}
    assert all(n in todos and todos[n]["necesita"] == {"cinco"} for n in VERIFICADOS), \
        [n for n in VERIFICADOS if n not in todos or todos[n]["necesita"] != {"cinco"}]
    # cada cadena: el fuego antes, sus pasos valen para su escenario y sus entradas son las del escenario
    for esc, cad in list(CADENAS.items()) + list(ALTERNATIVAS.values()):
        assert all(PASOS[n]["aplica"] == "fuego" for n in cad["fuego"]), esc
        assert all(PASOS[n]["aplica"] == "quemado" for n in cad["quemado"]), esc
        assert all(esc in escenarios(PASOS[n]["necesita"]) for n in cad["fuego"] + cad["quemado"]), esc
        assert set(cad["entradas"]) <= set(TODAS) and (esc in (3, 4)) == ("bandas" in cad["entradas"]), esc
    # el catálogo es exclusivo y suma el 100 %
    t1, t2, solo = z.copy(), z.copy(), z.copy()
    t1[1:3, 1:3], t2[2:5, 2:5], solo[7, 7] = True, True, True  # t1 y t2 se pisan en (2, 2): va a t1, que va antes
    r = _reparto(t1 | t2 | solo, {"a.x": t1, "b.y": t2}, 1.0)
    assert r["total_px"] == 13 and r["ha"] == {"a.x": 4, "b.y": 8, "sin_explicar": 1} and r["por_familia_ha"]["a"] == 4
    assert abs(sum(r["pct"].values()) - 100) < 0.2
    nombres = [f"{f_}.{s_}" for f_, s_, _ in PRIORIDAD_QUEMADO]
    assert len(set(nombres)) == len(nombres) and nombres[0] == "contexto.borde_ems"
    # El límite es inclusivo, se aplica a cada fecha/entrada y usa áreas sin redondear.
    d = {"fp_fuera_ha": 1, "ce": 0, "oe": -0.01, "iou": 0}
    ab = {ev: {"png": {"sin_el_paso_menos_filtros": d}} for ev in EVENTOS}
    fm = {fecha: {"png": {"ingenuo": {"quemado_ref_ha": 100},
                          "escenario_1": {"el_paso_quita": {"prueba": {"fp_fuera_ha": 1, "quemado_ref_ha": 1}}}}}
          for fecha in FUERA_DE_MUESTRA}
    prueba = {"cadenas": {"1": {"quemado": ["prueba", "cierre_40m"], "entradas": ["png"],
                                 "ablacion": {"prueba": ab}}}, "fuera_de_muestra": fm}
    assert criterio_por_paso(prueba)["1"]["prueba"]["cumple"]
    fm[FUERA_DE_MUESTRA[-1]]["png"]["escenario_1"]["el_paso_quita"]["prueba"]["quemado_ref_ha_sin_redondear"] = 1.0001
    assert not criterio_por_paso(prueba)["1"]["prueba"]["b_cumple"]
    d["oe"] = -0.0101
    assert not criterio_por_paso(prueba)["1"]["prueba"]["a_cumple"]
    # El mismo coste >1 % excluye una base o pieza, pero se publica sin excluir un paso heredado.
    from contextlib import redirect_stdout
    from io import StringIO

    def auditar(esc, paso, fuego=False):
        ensayo = {"cadenas": {esc: {"quemado": [] if fuego else [paso],
                                    "fuego": [paso] if fuego else [], "entradas": ["png"],
                                    "ablacion": {paso: ab}}},
                  "fuera_de_muestra": {fecha: {"png": {"ingenuo": {"quemado_ref_ha": 100},
                      f"escenario_{esc}": {"el_paso_quita": {paso: {"fp_fuera_ha": 1,
                          "quemado_ref_ha": 1.0001}}}}} for fecha in FUERA_DE_MUESTRA}}
        try:
            with redirect_stdout(StringIO()):
                comprobar_criterio(ensayo)
        except AssertionError as error:
            assert f"E{esc} {paso}" in str(error)
            falla = True
        else:
            falla = False
        return ensayo["criterio_por_paso"][esc][paso], falla

    for esc in ("1", "3"):
        r, falla = auditar(esc, "componente_sin_carbon")
        assert r["tipo"] == "base" and falla
    for esc in ("2", "4"):
        for paso in ("cercania_evento", "componente_sin_carbon"):
            r, falla = auditar(esc, paso)
            assert r["tipo"] == "heredado" and not falla and not r["cumple"]
            assert r["fuera_de_muestra"][0]["quita_quemado_ems_ha"] == 1.0001
        r, falla = auditar(esc, "agua_worldcover_y_nbr_indefinido")
        assert r["tipo"] == "pieza" and falla
    for esc, paso in (("2", "dnbr_o_suelo_claro_sin_fuego"), ("4", "roteta_sin_focos_sin_fuego")):
        r, falla = auditar(esc, paso)
        assert r["tipo"] == "pieza" and falla
    for paso in ("persistencia_swir", "semilla_255_b8a_salvo_jpeg_grueso"):
        r, falla = auditar("2", paso, fuego=True)
        assert r["tipo"] == "pieza" and r["detector"] == "fuego" and falla
    print("autocomprobación sintética OK", flush=True)


def _vacio():
    return {"descripcion": __doc__.split("\n\n")[0], "criterio": CRITERIO, "envoltorios": ENVOLTORIOS,
            "prioridad_quemado": [{"orden": i + 1, "tipo": f"{f}.{s}", "motivo": m}
                                  for i, (f, s, m) in enumerate(PRIORIDAD_QUEMADO)],
            "prioridad_fuego": PRIORIDAD_FUEGO, "catalogo": {},
            "cadenas": {str(e): {k: list(v) if isinstance(v, tuple) else v for k, v in cad.items()}
                        | {"resultados": {}, "cercania": {}, "lo_que_queda": {}, "tiempos": {}, "ablacion": {}}
                        for e, cad in CADENAS.items()},
            "alternativas": {n: {"escenario": e, "entradas": list(cad["entradas"]), "fuego": list(cad["fuego"]),
                                 "quemado": list(cad["quemado"]), "condiciones": cad.get("condiciones", {}),
                                 "resultados": {}}
                             for n, (e, cad) in ALTERNATIVAS.items()},
            "fuera_de_muestra": {"fechas": list(FUERA_DE_MUESTRA), "tres_cantos": list(OTRO_INCENDIO),
                                 "verdad": FUERA_DE_MUESTRA_VERDAD},
            "fuego_sin_incendio": {}, "fuego_otro_incendio": {}, "exportacion_real": {},
            "medido_aparte": {"como": MEDIDO_APARTE, "superposicion_sin_barra": {}, "las_navas_jpeg": {}}}


FUERA_DE_MUESTRA_VERDAD = (
    "Sierra Oeste (29 jul, 2 y 8 ago): comun.quemado_ems, lo que algún producto de EMSR900 da como quemado, de cualquier "
    "fecha (regla del centro), y fuera = comun.fuera_de_ems. El 29 jul vale AOI03_DEL_M4 (no hay M5, por «no change»); "
    "el 2 y el 8 ago son posteriores a la estabilización del 30 jul. Incluye El Barraco, otro incendio que EMS absorbió. "
    "Tres Cantos (13 y 15 ago 2025): lo quemado en 2025 según EFFIS (cicatriz.effis) y fuera = a más de 100 m de ello; "
    "solo cadenas 1 y 3. Sin verdad de la misma adquisición no hay IoU: se dan el FP fuera y el quemado de la referencia "
    "que se conserva (quemado_ref_ha), en ha y en % del que detecta el ingenuo; cada paso se mide en la fila de los "
    "filtros (el cierre tapa parte de lo que quitan). Ninguna de estas fechas se usó para ajustar umbrales; la forma del "
    "ancla de la cercanía sí se eligió mirando las tres de la Sierra Oeste, así que para ella la validación "
    "independiente es Tres Cantos.")
MEDIDO_APARTE = (
    "Cifras que la integración dio como «medido aparte», ahora recalculadas aquí con la cadena final. "
    "las_navas_jpeg: lo que la cadena 1 deja de la cicatriz de EFFIS fuera de EMS con JPEG y la parte en componentes "
    "con falso fuego dentro (la integración dio 315 y 312 ha, con 104 de 113 y 22 de 22 px, con scratchpad/cadena/"
    "lasnavas.py, sin archivo). superposicion_sin_barra: lo que marcaría exportacion_real.superposicion en las imágenes "
    "simuladas, que no tienen barra (la integración dio 159 y 7.531 px el 24 jul en png y jpg90, con 76 y 198 px de "
    "fuego): por eso el filtro solo actúa si la imagen trae la barra de la descarga básica.")


if __name__ == "__main__":
    if "--comprobar-criterio" in sys.argv:
        from pathlib import Path
        i = sys.argv.index("--comprobar-criterio")
        archivo = Path(sys.argv[i + 1]) if len(sys.argv) > i + 1 else AQUI / "resultados_cadena.json"
        comprobar_criterio(json.loads(archivo.read_text()))
        sys.exit(0)
    _autocomprobacion()
    if not (comun.S2 / PREVIA).exists():
        sys.exit("autocomprobación OK (sin data/external: solo la parte sintética)")
    explorar = "--explorar" in sys.argv
    t_ini = time.perf_counter()
    res = _vacio()
    if not explorar:
        res["carga_s"] = carga_s()
    eventos(res, explorar)
    if explorar:
        sys.exit(0)
    fuera_de_muestra(res)
    fuego_sin_incendio(res)
    if (exportacion.CB / "2026-07-24_swir_basica.png").exists():
        exportacion_real(res)
    resumenes(res)
    res["segundos_total"] = round(time.perf_counter() - t_ini, 1)
    res["criterio_por_paso"] = criterio_por_paso(res)
    res["criterio_alternativas"] = criterio_alternativas(res)
    _guardar(res)
    comprobar_criterio(res)
    print(res["dos_filas"]["texto"], res["cercania"]["texto"], sep="\n", flush=True)
    print("escrito", AQUI / "resultados_cadena.json", res["segundos_total"], "s")
    print("autocomprobación OK")
