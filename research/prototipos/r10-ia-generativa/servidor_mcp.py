# /// script
# requires-python = ">=3.12"
# dependencies = ["mcp>=1,<2", "shapely>=2"]
# ///
"""Servidor MCP del prototipo: expone las seis herramientas del análisis por stdio.

Envuelve `herramientas.ejecutar` sobre el análisis que se le pase por argumento (un analysis.json
con el esquema 1.1.0) y apunta cada llamada y su resultado en un JSONL cuya ruta recibe por la
variable de entorno `R10_MCP_LOG` (una línea por llamada: herramienta, argumentos y resultado).
Ese registro es la evidencia de la guardia de cifras en el modo herramientas.

Se usa mcp 1.x (FastMCP): mcp 2.x renombró la API y las CLI de los modelos ya la soportan.

El paquete `mcp` se importa dentro de `main()`: así los módulos del prototipo (y sus pruebas, que
corren sin `mcp`) pueden importar este archivo para probar el registro y la carga.

Uso (lo arrancan las CLI de los modelos, no una persona):

    uv run servidor_mcp.py <analysis.json>          # con R10_MCP_LOG apuntando al JSONL
"""

import json
import os
import sys
from pathlib import Path

from herramientas import ejecutar

# El nombre del servidor fija los nombres de las herramientas que ven las CLI: mcp__r10__*.
NOMBRE_SERVIDOR = "r10"
# Los esquemas de las herramientas de herramientas.py y los nombres aquí definidos deben coincidir.
NOMBRES = ["resumen", "medidas", "trozos_mayores", "que_hay_en", "distancia_a", "direccion_humo"]


def registrar(registro: Path | None, nombre: str, argumentos: dict, resultado: str) -> None:
    """Apunta una llamada a herramienta y su resultado al JSONL del registro, una línea por llamada."""
    if registro is None:
        return
    with registro.open("a") as archivo:
        archivo.write(json.dumps({"herramienta": nombre, "argumentos": argumentos,
                                  "resultado": resultado}, ensure_ascii=False) + "\n")
        archivo.flush()


def cargar_analisis(ruta: str) -> dict:
    """El analysis.json sobre el que responden las herramientas."""
    return json.loads(Path(ruta).read_text())


def leer_registro(registro: Path) -> list[dict]:
    """Las líneas del JSONL de un registro (llamadas a herramientas y sus resultados), si existe."""
    if registro is None or not registro.exists():
        return []
    lineas = []
    for linea in registro.read_text().splitlines():
        if linea.strip():
            lineas.append(json.loads(linea))
    return lineas


def construir(fastmcp, analisis: dict, registro: Path | None = None):
    """El servidor MCP ya configurado con las seis herramientas del análisis.

    `fastmcp` es la clase `FastMCP` del paquete `mcp` (se pasa para no importarlo arriba y poder
    probar este módulo sin el paquete instalado)."""
    mcp = fastmcp(NOMBRE_SERVIDOR)

    def _llamar(nombre: str, argumentos: dict) -> str:
        resultado = ejecutar(nombre, argumentos, analisis)
        registrar(registro, nombre, argumentos, resultado)
        return resultado

    @mcp.tool()
    def resumen() -> str:
        """Ficha de la entrada (tamaño, formato, render, escala, georreferencia), el estado de
        cada capa, los avisos generales y operativos y los extras. Sin argumentos."""
        return _llamar("resumen", {})

    @mcp.tool()
    def medidas(capa: str) -> str:
        """Medidas de una capa: área, perímetro, área por nivel, número de trozos, método y
        avisos. Las cifras vienen ya formateadas con su horquilla o cota. Capa: active_fire
        (fuego activo), burned_area (área quemada) o smoke (humo)."""
        return _llamar("medidas", {"capa": capa})

    @mcp.tool()
    def trozos_mayores(capa: str, n: int = 5) -> str:
        """Los trozos más grandes de una capa (hasta 10), con su área, centro y caja. Capa:
        active_fire, burned_area o smoke."""
        return _llamar("trozos_mayores", {"capa": capa, "n": n})

    @mcp.tool()
    def que_hay_en(x: int, y: int) -> str:
        """Qué capas y niveles cubren un píxel dado (punto en polígono sobre los contornos).
        x es la columna (0 = izquierda) e y la fila (0 = arriba)."""
        return _llamar("que_hay_en", {"x": x, "y": y})

    @mcp.tool()
    def distancia_a(x: int, y: int, capa: str) -> str:
        """Distancia de un píxel al borde más cercano de una capa (en px y, si hay escala, en m)
        y el rumbo hacia ese borde (0° = arriba, sentido horario). Si el píxel está dentro de la
        capa, lo dice con su nivel. Capa: active_fire, burned_area o smoke."""
        return _llamar("distancia_a", {"x": x, "y": y, "capa": capa})

    @mcp.tool()
    def direccion_humo() -> str:
        """Hacia dónde va el humo, con su incertidumbre, la referencia del 0° y cada pluma. Sin
        argumentos."""
        return _llamar("direccion_humo", {})

    return mcp


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__, file=sys.stderr)
        return 2
    from mcp.server.fastmcp import FastMCP  # dentro de main: el módulo se importa sin mcp

    analisis = cargar_analisis(sys.argv[1])
    registro = Path(os.environ["R10_MCP_LOG"]) if os.environ.get("R10_MCP_LOG") else None
    construir(FastMCP, analisis, registro).run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
