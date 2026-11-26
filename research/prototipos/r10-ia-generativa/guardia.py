"""Guardia de cifras: señala las cifras de una respuesta que no salen de ninguna evidencia.

Contrato (lo fija la prueba de aceptación, que no se edita):

    verificar(respuesta: str, evidencias: list[str]) -> list[str]

Devuelve, en orden, las cifras de la respuesta tal y como están escritas que no salen de ninguna
evidencia (resultados de herramientas, ficha o pregunta). Una cifra sale de la evidencia si está a
media unidad de su precisión o menos del valor de la evidencia, en los dos sentidos (154,95 vale
por 154,9 y por 155,0; nada de redondeo bancario), y con al menos dos cifras significativas cuando
el redondeo se come ceros (15.500 vale por 15.495,04; 20.000, no). Formato español: el punto seguido
de tres cifras separa miles (también un espacio normal, uno duro o uno estrecho, nunca un salto de
línea ni un tabulador) y la coma es el decimal. No cuentan las cifras pegadas a una letra por
delante (B12, F1, Sentinel-2): "2km/h", "6h" o "500m" sí son cifras y se comprueban. Un guion entre
dos cifras separa un rango ("9.586-23.988") y no vuelve negativa la segunda.

Uso (desde la raíz del repo):

    uv run --with pytest --with shapely pytest research/prototipos/r10-ia-generativa -q
"""

import re
from decimal import Decimal

# Una cifra en formato español: miles con punto o con un espacio (normal, duro o estrecho), decimal
# con coma, signo opcional. Un salto de línea o un tabulador parte la cifra en dos.
_CIFRA = re.compile(r"[-−]?\d+(?:(?:\u00A0|\u202F| |\.)\d{3})*(?:,\d+)?")


def _normalizar(texto: str) -> Decimal:
    """Convierte una cifra escrita en español (puntos de miles, coma decimal, menos unicode) a Decimal."""
    limpio = (texto.replace(".", "").replace(" ", "").replace("\u00A0", "").replace("\u202F", "")
              .replace("−", "-").replace(",", "."))
    return Decimal(limpio)


def extraer_cifras(texto: str) -> list[str]:
    """Las cifras del texto, en orden y tal como están escritas, sin las pegadas a una letra."""
    cifras = []
    for m in _CIFRA.finditer(texto):
        inicio = m.start()
        # Pegada a una letra por delante: "B12", "Sentinel-2" (el guion va pegado a la letra).
        # Pegada por detrás no descarta: "2km/h", "6h" y "500m" sí son cifras.
        if inicio > 0 and (
            texto[inicio - 1].isalpha()
            or (texto[inicio - 1] == "-" and inicio > 1 and texto[inicio - 2].isalpha())
        ):
            continue
        cifra = m.group()
        # Un guion pegado a la cifra anterior separa un rango ("9.586-23.988"), no es un signo:
        # la segunda cifra del rango no queda negativa.
        if cifra[0] in "-−" and inicio > 0 and texto[inicio - 1].isdigit():
            cifra = cifra[1:]
        cifras.append(cifra)
    return cifras


def _significativas(entero_sin_signo: str) -> int:
    """Cifras significativas de un entero escrito: de la primera distinta de cero a la última."""
    primero = next((i for i, c in enumerate(entero_sin_signo) if c != "0"), None)
    if primero is None:
        return 0
    ultimo = len(entero_sin_signo) - 1 - next(
        i for i, c in enumerate(reversed(entero_sin_signo)) if c != "0"
    )
    return ultimo - primero + 1


def _coincide(cifra_escrita: str, valor_evidencia: Decimal) -> bool:
    """¿Vale la cifra escrita para el valor de la evidencia? Sí si está a media unidad de su
    precisión o menos, en los dos sentidos (154,95 vale por 154,9 y por 155,0). Sin signo: un
    rango con guion o una longitud oeste escrita «4,17° O» no cambian el valor."""
    valor, valor_evidencia = abs(_normalizar(cifra_escrita)), abs(valor_evidencia)
    if "," in cifra_escrita:
        # Los decimales fijan la precisión del redondeo.
        tolerancia = Decimal("0.5").scaleb(-len(cifra_escrita.rsplit(",", 1)[1]))
        return abs(valor - valor_evidencia) <= tolerancia
    if abs(valor - valor_evidencia) <= Decimal("0.5"):
        return True
    entero = cifra_escrita.replace(".", "").replace(" ", "")
    # Si el redondeo se comió ceros (15.500 por 15.495,04), vale con al menos dos cifras
    # significativas y la precisión que marcan esas cifras (20.000 por nada: solo una).
    if entero.endswith("0"):
        significativas = _significativas(entero.lstrip("-"))
        if significativas >= 2:
            precision = Decimal(1).scaleb(len(entero.lstrip("-")) - significativas)
            if abs(valor - valor_evidencia) <= precision / 2:
                return True
    return False


def verificar(respuesta: str, evidencias: list[str]) -> list[str]:
    """Las cifras de `respuesta` (como están escritas) que no salen de ninguna evidencia."""
    valores = [_normalizar(c) for evidencia in evidencias for c in extraer_cifras(evidencia)]
    return [c for c in extraer_cifras(respuesta) if not any(_coincide(c, v) for v in valores)]
