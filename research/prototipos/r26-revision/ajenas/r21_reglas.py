"""R21: reglas con datos externos guardados, como funciones puras sobre rásteres ya llevados a la malla de la imagen.

No leen archivos ni la red: quien las llame (medir.py, o F2 el jueves) les da las capas en la malla del análisis.
Cada regla devuelve (lo que queda, lo que quita), para poder etiquetar en vez de borrar.

- `cicatrices_anteriores`: lo quemado dentro de un perímetro de EFFIS de un año anterior al de la imagen, salvo
  lo que también cae en un perímetro de EFFIS de este año ya empezado (el incendio principal puede volver a quemar
  una cicatriz vieja).
- `agua_gsw`: lo quemado donde JRC Global Surface Water vio agua al menos un `umbral` % de los meses (1984-2021):
  el agua y las orillas de embalse que se secan en verano.
- `foco_cercano`: los píxeles a menos de `radio_px` de un foco térmico, para nombrar otro incendio activo.
- `etiquetas`: el nombre de cada píxel, en el orden de prioridad del producto.
"""

import numpy as np
from scipy import ndimage as ndi

# Códigos de `etiquetas`, en orden de prioridad (el primero que aplica)
SIN_NOMBRE, OTRO_INCENDIO, CICATRIZ, FOCO_RECIENTE, FOCO_ANTERIOR, AGUA, ORILLA = range(7)
NOMBRES = {SIN_NOMBRE: "sin nombre externo", OTRO_INCENDIO: "otro incendio de este año (EFFIS)",
           CICATRIZ: "cicatriz de un año anterior (EFFIS)", FOCO_RECIENTE: "foco térmico de los 30 días previos",
           FOCO_ANTERIOR: "foco térmico de un año anterior", AGUA: "agua (GSW ≥ 50 % de los meses)",
           ORILLA: "orilla o vaso de embalse (GSW 1-49 % de los meses)"}
AGUA_PCT = 50  # GSW: a partir de aquí, agua casi siempre; por debajo y desde 1 %, orilla o vaso que se seca


def _dilatar(m, px):
    """Los píxeles a no más de `px` píxeles (distancia euclídea entre centros) de m; 0: sin cambios."""
    m = np.asarray(m, bool)
    if px <= 0 or not m.any():
        return m
    return ndi.distance_transform_edt(~m) <= px


def cicatrices_anteriores(quemado, anio_effis, este_anio, anio, holgura_px=0.0):
    """Quita lo quemado en perímetros de EFFIS de años anteriores a `anio`.

    - `anio_effis`: año del perímetro más reciente de EFFIS anterior a la imagen en cada píxel (0: ninguno).
    - `este_anio`: perímetros de EFFIS de `anio` que empezaron antes de la imagen (también el principal, si ya
      está cartografiado). Lo que cae dentro no se quita.
    - `holgura_px`: se ensancha la cicatriz (los perímetros de EFFIS siguen una malla más gruesa que la imagen).
    """
    quemado = np.asarray(quemado, bool)
    vieja = (anio_effis > 0) & (anio_effis < anio)
    quitar = quemado & _dilatar(vieja, holgura_px) & ~np.asarray(este_anio, bool)
    return quemado & ~quitar, quitar


def agua_gsw(quemado, ocurrencia, umbral=1):
    """Quita lo quemado donde GSW vio agua al menos `umbral` % de los meses. GSW guarda 255 sin dato."""
    quemado = np.asarray(quemado, bool)
    occ = np.asarray(ocurrencia)
    quitar = quemado & (occ >= umbral) & (occ <= 100)
    return quemado & ~quitar, quitar


def por_componente(mascara, zona, fraccion=0.5):
    """Lleva una zona a componentes enteros (8-vecindad): los que tienen al menos `fraccion` de píxeles en ella."""
    lab, n = ndi.label(mascara, structure=np.ones((3, 3), bool))
    if not n:
        return np.zeros_like(mascara, bool)
    dentro = ndi.mean(np.asarray(zona, float), lab, np.arange(1, n + 1)) >= fraccion
    return np.concatenate([[False], dentro])[lab]


def foco_cercano(forma, focos_px, radio_px):
    """Píxeles a menos de `radio_px` de algún foco; `focos_px`: (fila, col) en la malla, pueden caer fuera."""
    m = np.zeros(forma, bool)
    f = np.round(np.asarray(focos_px, float).reshape(-1, 2)).astype(int)
    f = f[(f[:, 0] >= 0) & (f[:, 0] < forma[0]) & (f[:, 1] >= 0) & (f[:, 1] < forma[1])]
    m[f[:, 0], f[:, 1]] = True
    return _dilatar(m, radio_px)


def etiquetas(forma, este_anio_ajeno=None, anio_effis=None, anio=None, foco_reciente=None, foco_anterior=None,
              ocurrencia=None):
    """Código de `NOMBRES` por píxel; manda el primero que aplica. Cualquier capa puede faltar (None).

    `este_anio_ajeno`: perímetros de EFFIS de este año, ya empezados y que no son el incendio principal.
    """
    out = np.full(forma, SIN_NOMBRE, np.uint8)
    capas = [(ORILLA, None if ocurrencia is None else (ocurrencia >= 1) & (ocurrencia < AGUA_PCT)),
             (AGUA, None if ocurrencia is None else (ocurrencia >= AGUA_PCT) & (ocurrencia <= 100)),
             (FOCO_ANTERIOR, foco_anterior), (FOCO_RECIENTE, foco_reciente),
             (CICATRIZ, None if anio_effis is None else (anio_effis > 0) & (anio_effis < anio)),
             (OTRO_INCENDIO, este_anio_ajeno)]
    for codigo, m in capas:  # de menos a más prioridad: el último que se escribe manda
        if m is not None:
            out[np.asarray(m, bool)] = codigo
    return out
