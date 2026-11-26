"""La ficha de estado de los diagramas 7 y 8 de docs/diagramas/: «EN CURSO» marca una pieza que el análisis
no trae y que el diagrama calcula aparte o deja sin cifra. Con un análisis completo no sale. No construye ningún
diagrama: la importan los scripts construir_diagrama_*.py, que se lanzan desde la raíz del repo
(`uv run scripts/…`), así que Python la encuentra junto a ellos. Solo usa la biblioteca estándar.

- Hecho: borde continuo.
- En curso: borde discontinuo.
- Investigando: borde de puntos.
"""

# Los colores del perfil `indra` (los mismos que usan los scripts de cada diagrama).
INK, SOFT, MUTED = "#002532", "#4e6367", "#646459"
MONO = "'Geist Mono', monospace"

# El trazo de cada estado: relleno, borde, grosor y discontinuidad. Los puntos son guiones casi nulos con la
# punta redonda.
TRAZO = {
    "hecho": {"fill": "#ffffff", "stroke": INK, "stroke-width": "1"},
    "en_curso": {"fill": "rgba(0,37,50,0.02)", "stroke": "rgba(0,37,50,0.35)", "stroke-width": "1",
                 "stroke-dasharray": "4,3"},
    "investigando": {"fill": "rgba(0,37,50,0.02)", "stroke": "rgba(0,37,50,0.55)", "stroke-width": "1.2",
                     "stroke-dasharray": "0.1,2.9", "stroke-linecap": "round"},
}
FICHA = {"hecho": "HECHO", "en_curso": "EN CURSO", "investigando": "INVESTIGANDO"}  # el texto de la ficha

# Geist Mono avanza 0,6 em por carácter; el espaciado se suma a cada uno, también al último.
AVANCE_MONO = 0.6
FICHA_PX, FICHA_ESPACIADO = 8, 0.12   # la ficha de un estado


def trazo(estado: str, relleno: str | None = None) -> str:
    """Los atributos de borde (y relleno) de una caja en ese estado."""
    atributos = dict(TRAZO[estado])
    if relleno is not None:
        atributos["fill"] = relleno
    return " ".join(f'{k}="{v}"' for k, v in atributos.items())


def ancho_mono(texto: str, px: float, espaciado: float) -> float:
    return len(texto) * px * (AVANCE_MONO + espaciado)


def ficha(x: float, y_centro: float, estado: str, ancla: str = "start") -> tuple[str, float]:
    """La ficha de un estado dentro del diagrama («HECHO», «EN CURSO», «INVESTIGANDO»), con su trazo.
    `ancla` dice si `x` es su borde izquierdo («start») o el derecho («end»). Devuelve el SVG y su ancho."""
    texto = FICHA[estado]
    ancho = round(ancho_mono(texto, FICHA_PX, FICHA_ESPACIADO) + 12)
    x0 = x - ancho if ancla == "end" else x
    # El espaciado también va tras la última letra: el centro del texto se corre medio espaciado.
    centro = x0 + ancho / 2 + FICHA_PX * FICHA_ESPACIADO / 2
    svg = (f'<rect x="{x0:.1f}" y="{y_centro - 8}" width="{ancho}" height="16" rx="2" '
           f'{trazo(estado, relleno="#ffffff")}/>'
           f'<text x="{centro:.1f}" y="{y_centro + 3}" fill="{SOFT}" font-size="{FICHA_PX}" font-weight="500" '
           f'font-family="{MONO}" text-anchor="middle" letter-spacing="{FICHA_ESPACIADO}em">{texto}</text>')
    return svg, ancho


if __name__ == "__main__":
    print(__doc__)
