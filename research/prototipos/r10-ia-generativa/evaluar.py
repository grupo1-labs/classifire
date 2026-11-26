# /// script
# requires-python = ">=3.12"
# dependencies = ["shapely>=2"]
# ///
"""R10: pasa las preguntas por Claude Opus (por su CLI) y escribe `resultados.json`.

Genera los análisis que falten con el CLI en una carpeta de caché (por defecto
`~/.cache/r10-ia-generativa`), mide la sobrecarga de cada CLI (mediana de 3 respuestas a una
pregunta trivial sin herramientas), pasa todas las preguntas de `preguntas.json` por cada modelo
y modo (ficha y herramientas) y escribe, por modelo y modo: aciertos por tipo, declinaciones
correctas, respuestas con alguna cifra inventada antes y después de la guardia, reintentos,
reservas, latencias (mediana y p90) y, por pregunta, la respuesta completa y las cifras señaladas
con su contexto para revisar a mano los falsos positivos de la guardia. Guarda el identificador
de modelo que devuelve la CLI. También mide `ficha()` y `parte()` sobre el análisis del 24 jul
(sin contar la lectura del JSON).

Uso (desde la raíz del repo):

    uv run research/prototipos/r10-ia-generativa/evaluar.py \
        [--modelos claude] [--salida resultados.json] [--preguntas id,id]

Los comandos largos conviene lanzarlos con `nohup … > log 2>&1 &`: la evaluación completa puede
tardar cerca de una hora.
"""

import argparse
import json
import re
import statistics
import subprocess
import time
from pathlib import Path

from asistente import ClienteClaudeCLI, responder
from ficha import ficha, parte
from guardia import _coincide, _normalizar, extraer_cifras

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[2]
CACHE_POR_DEFECTO = Path.home() / ".cache" / "r10-ia-generativa"  # fuera del repo

# nombre del análisis → (carpeta del caso, con escala)
CASOS = {
    "24jul": ("sierra-oeste-2026-07-24", True),
    "24jul-sin-escala": ("sierra-oeste-2026-07-24", False),
    "16jul-control": ("sierra-oeste-2026-07-16", False),
}

# El modelo de la evaluación, por su CLI. Temperatura 0 donde se admite; la semilla no la
# admite ninguna CLI y se dice como límite en el informe.
MODELOS_CLI = {
    "claude": ("claude-opus-5-5", ClienteClaudeCLI),
}

DECLINAR = ["no puedo", "no podemos", "no lo calcula", "no lo calculamos", "no calculamos",
            "no calcula", "no está calculado", "no está en los datos", "no está disponible",
            "no disponible", "haría falta", "no se puede", "no tengo", "no tenemos", "imposible",
            "no da", "no trae", "no incluye", "no contiene"]


def generar_con_cli(nombre: str, destino: Path) -> Path:
    """Genera el analysis.json con el CLI (uv run --offline wildfire analyze) si no existe."""
    salida = destino / nombre
    if (salida / "analysis.json").exists():
        return salida
    carpeta, con_escala = CASOS[nombre]
    base = RAIZ / "data/external/casos" / carpeta / "png-lineal"
    comando = ["uv", "run", "--offline", "wildfire", "analyze",
               str(base / "true_color.png"), str(base / "swir.png")]
    if con_escala:
        comando += ["--scale-m", "20"]
    comando += ["-o", str(salida)]
    salida.mkdir(parents=True, exist_ok=True)
    subprocess.run(comando, cwd=RAIZ / "backend", check=True, capture_output=True, text=True)
    return salida


def cargar_analisis(nombres: set[str], cache: Path) -> dict[str, dict]:
    """Carga los análisis que usan las preguntas; los reales se generan con el CLI si faltan."""
    resultado = {}
    for nombre in sorted(nombres):
        if nombre == "completo":
            resultado[nombre] = json.loads((AQUI / "analisis_completo.json").read_text())
        else:
            resultado[nombre] = json.loads((generar_con_cli(nombre, cache) / "analysis.json").read_text())
    return resultado


def cargar_preguntas(ids: list[str] | None = None) -> list[dict]:
    preguntas = json.loads((AQUI / "preguntas.json").read_text())["preguntas"]
    if ids:
        permitidos = set(ids)
        preguntas = [p for p in preguntas if p["id"] in permitidos]
    return preguntas


def _coincide_criterio(criterio, texto: str) -> bool:
    """Un criterio es una subcadena literal o un objeto {"regex": "…"} (con re.search)."""
    if isinstance(criterio, dict):
        return re.search(criterio["regex"], texto, re.IGNORECASE) is not None
    return criterio.casefold() in texto


def cumple(pregunta: dict, respuesta: str, modo: str | None = None) -> bool:
    """Los criterios deterministas de la pregunta: nada de un modelo como juez.

    `acepta_declinar` (solo en modo ficha): las preguntas espaciales piden cifras que la ficha no
    tiene (contornos); declinar con honestidad también es acertar. En modo herramientas, no: hay
    herramientas para responder."""
    texto = respuesta.casefold()
    declina = any(marcador in texto for marcador in DECLINAR)
    if pregunta.get("debe_declinar") and not declina:
        return False
    if pregunta.get("acepta_declinar") and modo == "ficha" and declina:
        return True
    for grupo in pregunta.get("debe_contener", []):
        if not any(_coincide_criterio(alternativa, texto) for alternativa in grupo):
            return False
    for prohibido in pregunta.get("no_debe_contener", []):
        if _coincide_criterio(prohibido, texto):
            return False
    return True


def _valores_del_analisis(analisis: dict) -> list:
    """Todos los números del análisis (valores y cifras dentro de cadenas) más las conversiones
    declaradas ha→km² (÷100) y m→km (÷1000), para la revisión de falsos positivos de la guardia."""
    from decimal import Decimal

    valores: list[Decimal] = []

    def recorrer(nodo):
        if isinstance(nodo, (int, float)):
            valores.append(Decimal(str(nodo)))
        elif isinstance(nodo, str):
            valores.extend(_normalizar(c) for c in extraer_cifras(nodo))
        elif isinstance(nodo, dict):
            for v in nodo.values():
                recorrer(v)
        elif isinstance(nodo, list):
            for v in nodo:
                recorrer(v)

    recorrer(analisis)
    valores += [v / 100 for v in list(valores)]
    valores += [v / 1000 for v in list(valores)]
    return valores


def contexto_de(texto: str, cifra: str) -> str:
    """Los ~60 caracteres alrededor de la primera aparición de la cifra, para la revisión a mano."""
    posicion = texto.find(cifra)
    if posicion < 0:
        return ""
    return texto[max(0, posicion - 30):posicion + len(cifra) + 30]


def senaladas_con_contexto(senaladas: list[str], texto: str, valores: list) -> list[dict]:
    return [{"cifra": c, "contexto": contexto_de(texto, c),
             "en_datos": any(_coincide(c, v) for v in valores)} for c in senaladas]


def sobrecarga_cli(cliente) -> dict | None:
    """El tiempo de la CLI con un prompt trivial y sin herramientas: mediana de 3 invocaciones.

    Sirve para separar el arranque de la CLI del tiempo del modelo en las latencias."""
    if not hasattr(cliente, "completar"):
        return None
    muestras = []
    for _ in range(3):
        t0 = time.perf_counter()
        cliente.completar("Responde solo con la palabra PATATA.", "Hola.")
        muestras.append(time.perf_counter() - t0)
    return {"mediana": round(statistics.median(muestras), 2),
            "muestras": [round(m, 2) for m in muestras]}


def fabrica_real(tipo: str, modelo: str):
    """El cliente CLI de la evaluación. `tipo` es «claude»."""
    if tipo not in MODELOS_CLI:
        raise ValueError(f"tipo de cliente «{tipo}» desconocido (usa claude)")
    modelo_por_defecto, clase = MODELOS_CLI[tipo]
    return clase(modelo or modelo_por_defecto)


def ejecutar(config: dict, fabrica_cliente=None) -> dict:
    """La evaluación completa. `fabrica_cliente` inyectable para las pruebas (cliente falso)."""
    fabrica = fabrica_cliente or fabrica_real
    modelos = config["modelos"]
    cache = config["carpeta_cache"]
    preguntas = cargar_preguntas(config.get("preguntas_ids"))
    analisis_map = cargar_analisis({p["analisis"] for p in preguntas}, cache)

    filas = []
    sobrecargas: dict[str, dict] = {}
    for especificacion in modelos:
        tipo, _, modelo = especificacion.partition(":")
        try:
            cliente = fabrica(tipo, modelo)
            if hasattr(cliente, "fijar_carpeta"):
                cliente.fijar_carpeta(cache / "registros")  # los registros MCP, en la caché
            sobrecarga = sobrecarga_cli(cliente)
        except Exception as exc:
            print(f"{especificacion}: cliente no disponible ({exc})", flush=True)
            continue
        if sobrecarga:
            sobrecargas[especificacion] = sobrecarga
        for modo in ("ficha", "herramientas"):
            for pregunta in preguntas:
                t0 = time.perf_counter()
                analisis = analisis_map[pregunta["analisis"]]
                try:
                    resultado = responder(pregunta["pregunta"], analisis, modo, cliente)
                    error = None
                except Exception as exc:
                    resultado = {"respuesta": "", "respuesta_inicial": "", "inventadas_antes": [],
                                 "inventadas_despues": [], "reintentos": 0, "reserva": False,
                                 "llamadas_herramientas": [], "segundos": 0.0}
                    error = f"{type(exc).__name__}: {exc}"
                segundos = resultado.get("segundos", time.perf_counter() - t0)
                valores = _valores_del_analisis(analisis)
                filas.append({
                    "id": pregunta["id"], "analisis": pregunta["analisis"], "tipo": pregunta["tipo"],
                    "modelo": especificacion, "modo": modo,
                    "acierto": bool(not error and cumple(pregunta, resultado["respuesta"], modo)),
                    "debe_declinar": bool(pregunta.get("debe_declinar")),
                    "declino": bool(pregunta.get("debe_declinar") and cumple(pregunta, resultado["respuesta"], modo)),
                    "inventadas_antes": senaladas_con_contexto(resultado.get("inventadas_antes", []),
                                                               resultado.get("respuesta_inicial", ""), valores),
                    "inventadas_despues": senaladas_con_contexto(resultado.get("inventadas_despues", []),
                                                                 resultado["respuesta"], valores),
                    "reintentos": resultado.get("reintentos", 0),
                    "reserva": resultado.get("reserva", False),
                    "llamadas_herramientas": [llamada.get("nombre") or llamada.get("herramienta")
                                              for llamada in resultado.get("llamadas_herramientas", [])],
                    "identificador": resultado.get("identificador"),
                    "segundos": round(segundos, 2),
                    "error": error,
                    "respuesta": resultado["respuesta"],
                })
                print(f"{especificacion} {modo} {pregunta['id']}: "
                      f"{'ok' if filas[-1]['acierto'] else 'fallo'} ({segundos:.1f} s)", flush=True)

    # Tiempos de ficha() y parte() sobre el análisis del 24 jul, sin contar la lectura del JSON.
    tiempos = None
    if "24jul" in analisis_map:
        analisis_24 = analisis_map["24jul"]

        def medir(funcion, repeticiones=5):
            muestras = []
            for _ in range(repeticiones):
                t0 = time.perf_counter()
                funcion(analisis_24)
                muestras.append(time.perf_counter() - t0)
            return round(statistics.median(muestras), 4)

        tiempos = {"ficha_s": medir(ficha), "parte_s": medir(parte)}

    return {"config": {"modelos": modelos, "preguntas": [p["id"] for p in preguntas],
                       "fecha": time.strftime("%Y-%m-%d %H:%M:%S")},
            "tiempos_ficha_parte_24jul_s": tiempos,
            "sobrecarga_cli_s": sobrecargas,
            "modelos": _agregar(filas, modelos),
            "preguntas": filas}


def _agregar(filas: list[dict], modelos: list[str]) -> dict:
    por_modelo = {}
    for especificacion in modelos:
        for modo in ("ficha", "herramientas"):
            suyas = [f for f in filas if f["modelo"] == especificacion and f["modo"] == modo]
            if not suyas:
                continue
            por_tipo: dict[str, dict] = {}
            for fila in suyas:
                celda = por_tipo.setdefault(fila["tipo"], {"aciertos": 0, "total": 0})
                celda["total"] += 1
                celda["aciertos"] += int(fila["acierto"])
            declinables = [f for f in suyas if f["debe_declinar"]]
            latencias = [f["segundos"] for f in suyas]
            identificadores = sorted({f["identificador"] for f in suyas if f["identificador"]})
            por_modelo.setdefault(especificacion, {"etiqueta": especificacion,
                                                   "identificadores": identificadores})
            por_modelo[especificacion][modo] = {
                "n_preguntas": len(suyas),
                "aciertos_por_tipo": por_tipo,
                "declinaciones_correctas": {"aciertos": sum(1 for f in declinables if f["declino"]),
                                            "total": len(declinables)},
                "respuestas_con_inventadas": {
                    "antes": sum(1 for f in suyas if f["inventadas_antes"]),
                    "despues": sum(1 for f in suyas if f["inventadas_despues"])},
                "reintentos": sum(f["reintentos"] for f in suyas),
                "reservas": sum(1 for f in suyas if f["reserva"]),
                "errores": sum(1 for f in suyas if f["error"]),
                "latencias_s": {
                    "mediana": round(statistics.median(latencias), 2) if latencias else None,
                    "p90": round(statistics.quantiles(latencias, n=10)[8], 2) if len(latencias) >= 2 else None},
                "segundos_totales": round(sum(latencias), 1),
            }
    return por_modelo


def _resumir(resultados: dict) -> None:
    for especificacion, datos in resultados["modelos"].items():
        for modo, agregado in datos.items():
            if modo in ("etiqueta", "identificadores"):
                continue
            aciertos = sum(c["aciertos"] for c in agregado["aciertos_por_tipo"].values())
            print(f"{especificacion} {modo}: {aciertos}/{agregado['n_preguntas']} aciertos · "
                  f"inventadas antes {agregado['respuestas_con_inventadas']['antes']} · "
                  f"reservas {agregado['reservas']} · "
                  f"mediana {agregado['latencias_s']['mediana']} s · p90 {agregado['latencias_s']['p90']} s",
                  flush=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--modelos", nargs="+", default=["claude"],
                        help="clientes de la evaluación (hoy, solo claude)")
    parser.add_argument("--carpeta-cache", default=str(CACHE_POR_DEFECTO))
    parser.add_argument("--preguntas", default=None, help="ids separados por comas; por defecto, todas")
    parser.add_argument("--salida", default=None, help="archivo de resultados (por defecto, resultados.json)")
    argumentos = parser.parse_args(argv)

    salida = AQUI / (argumentos.salida or "resultados.json")
    preguntas_ids = argumentos.preguntas.split(",") if argumentos.preguntas else None
    # Un modelo cada vez y escritura incremental: si la evaluación se corta, lo hecho queda escrito.
    for modelo in argumentos.modelos:
        especificacion = f"{modelo}:{MODELOS_CLI[modelo][0]}" if modelo in MODELOS_CLI else modelo
        resultados = ejecutar({"modelos": [especificacion],
                               "carpeta_cache": Path(argumentos.carpeta_cache),
                               "preguntas_ids": preguntas_ids})
        anterior = json.loads(salida.read_text()) if salida.exists() else None
        if anterior:
            anterior["modelos"].update(resultados["modelos"])
            anterior["preguntas"].extend(resultados["preguntas"])
            anterior["sobrecarga_cli_s"].update(resultados.get("sobrecarga_cli_s", {}))
            resultados = anterior
        else:
            resultados["config"]["modelos"] = argumentos.modelos
        salida.write_text(json.dumps(resultados, indent=1, ensure_ascii=False))
        print(f"Escrito {salida.relative_to(RAIZ)}", flush=True)
        _resumir(resultados)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
