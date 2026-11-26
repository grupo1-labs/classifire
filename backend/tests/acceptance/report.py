"""El informe de la aceptación: una fila por caso, con las cifras de sus pruebas.

Cada módulo de la aceptación declara sus tablas (`declare`) y las rellena al medir cada fila, y
`conftest.py` lo imprime al final de la sesión, pasen o no las pruebas. Sale en tablas de Markdown.
"""

from collections.abc import Mapping

# Las de `test_f1.py`, que nacieron aquí; las demás las declara su módulo.
TABLES: dict[str, tuple[str, ...]] = {
    "Frente a Copernicus EMS": (
        "Caso", "Escala", "IoU", "Error de área", "IoU sin cierre", "Error sin cierre",
        "Recall de las llamas activas de EMS a 40 m", "Fuego (px)", "Dirección del humo",
        "Sondeo en la imagen", "Contornos frente a máscara (px)",
    ),
    "Frente activo frente a EMS": (
        "Caso", "Escala", "Longitud del frente (km)", "Exhaustividad a 40 m", "Líneas de EMS (px)",
    ),
    "Control del 16 jul": (
        "Caso", "Escala", "Fuego (px)", "Fuego a más de 100 m de EMS (px)", "Dirección del humo",
        "Área quemada (ha)", "Área quemada sin cierre (ha)", "Contornos frente a máscara (px)",
    ),
    "Tiempo del resultado básico": ("Caso", "Escala", "Mínimo", "Las pasadas", "Etapas del mínimo"),
}  # fmt: skip


def declare(table: str, columns: tuple[str, ...]) -> str:
    """Una tabla del informe con sus columnas, en el orden en que salen; devuelve su nombre. Declararla otra
    vez igual no cambia nada."""
    if TABLES.setdefault(table, columns) != columns:
        raise ValueError(f"{table} ya está declarada con otras columnas")
    return table


_rows: dict[str, dict[str, dict[str, str]]] = {}  # tabla → fila → columna → texto


def add(table: str, row: str, columns: Mapping[str, str]) -> None:
    """Añade o completa una fila de una tabla, con las columnas por su nombre de `TABLES`."""
    unknown = set(columns) - set(TABLES[table])
    if unknown:
        raise ValueError(f"{table} no tiene las columnas {sorted(unknown)}")
    _rows.setdefault(table, {}).setdefault(row, {}).update(columns)


def lines() -> list[str]:
    out: list[str] = []
    for table, columns in TABLES.items():
        rows = _rows.get(table)
        if not rows:
            continue
        out += ["", f"{table}:", "", "| " + " | ".join(columns) + " |", "|" + "---|" * len(columns)]
        out += ["| " + " | ".join(values.get(c, "") for c in columns) + " |" for values in rows.values()]
    return out


def number(x: float, decimals: int, sign: bool = False) -> str:
    """En castellano: coma decimal."""
    return f"{x:{'+' if sign else ''}.{decimals}f}".replace(".", ",")


def percent(x: float) -> str:
    return f"{number(x, 2, sign=True)} %"


def degrees(x: float) -> str:
    return f"{number(x, 1)}°"
