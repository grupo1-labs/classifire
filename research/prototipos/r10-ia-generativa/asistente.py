# /// script
# requires-python = ">=3.12"
# dependencies = ["shapely>=2"]
# ///
"""El asistente: responde preguntas sobre un análisis con un modelo, vigilado por la guardia.

- `responder(pregunta, analisis, modo, cliente) -> dict` devuelve la respuesta, las cifras que
  señala la guardia antes y después del reintento, las llamadas a herramientas, los reintentos,
  si cayó en la respuesta de reserva y los segundos.
- Dos modos:
  - `ficha`: el mensaje de sistema lleva la ficha completa del análisis (texto, sin contornos) y
    el modelo responde sin herramientas.
  - `herramientas`: el modelo solo tiene las herramientas de `herramientas.py`.
- La guardia corre después de cada respuesta; si señala cifras, hay **un** reintento diciéndole al
  modelo cuáles no están en los datos; si sigue, respuesta de reserva corta («No tengo esa cifra
  calculada en este análisis.») con la evidencia justa: en el modo ficha, la sección «Cifras
  clave» del parte; en el modo herramientas, los resultados de herramientas de ese turno. Nunca la
  ficha entera.
- Clientes:
  - `ClienteOpenAI`: cualquier endpoint compatible con `/v1/chat/completions`, por urllib, sin
    SDK; la clave sale opcionalmente de la variable de entorno `OPENAI_API_KEY`, que nunca se
    imprime ni se guarda. Es el cliente que usará F4 en la aplicación. No manda campos fuera del
    protocolo (nada de `think`): un endpoint estricto los rechaza.
  - `ClienteClaudeCLI`: Claude Opus, el modelo de la evaluación, por su CLI oficial (que tiene
    su propio bucle de herramientas). Sin manejar claves ni endpoints. En el modo
    herramientas, las herramientas se exponen con `servidor_mcp.py` y la evidencia de la guardia
    es el registro JSONL que escribe el servidor; el reintento es una segunda llamada sin estado,
    con la pregunta, la respuesta anterior y el aviso de las cifras en el mismo mensaje.
- Temperatura 0 cuando la CLI lo admite; la semilla no la admite ninguna y se dice como límite en
  el informe.

Uso (desde la raíz del repo):

    uv run research/prototipos/r10-ia-generativa/asistente.py ficha openai:MODELO <analysis.json> "<pregunta>"
"""

import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
import uuid
from pathlib import Path

from ficha import _cifras_clave, ficha
from guardia import verificar
from herramientas import HERRAMIENTAS, ejecutar
from servidor_mcp import leer_registro

AQUI = Path(__file__).resolve().parent

REGLAS = (
    "Eres el asistente de un centro de mando que informa sobre los resultados de un análisis "
    "automático de dos imágenes de satélite (una en color natural y una SWIR) para detectar y "
    "caracterizar un incendio forestal. Reglas:\n"
    "1. Solo das cifras que estén en los datos del análisis o en el resultado de una herramienta. "
    "Nunca inventas ni estimas cifras.\n"
    "2. Toda cifra va con su horquilla (p. ej. «15.495 ha, horquilla 9.586–23.988 ha») o con su "
    "cota («≥» o «≤»). La horquilla es sensibilidad al borde, no un intervalo de confianza.\n"
    "3. «No detectado» nunca significa «no hay»: dices exactamente qué capa no está calculada o no "
    "detecta nada, sin decidir tú si hay incendio.\n"
    "4. Los niveles (alto, medio, bajo; probable, posible) no son probabilidades.\n"
    "5. Sin escala, las cifras van en píxeles (px, px²) y nunca en hectáreas.\n"
    "6. No conviertes a unidades que no aparezcan en los datos (nada de campos de fútbol ni de "
    "porcentajes que nadie haya calculado).\n"
    "7. Si te piden una cifra que no está, lo dices y explicas qué haría falta para calcularla. "
    "No te disculpas.\n"
    "8. Respondes en castellano, en frases cortas y directas.\n"
    "9. No recomiendas medios de extinción ni acciones tácticas: solo informas de los datos y de "
    "su fiabilidad.\n"
    "10. No razones en voz alta ni repitas los datos: responde directamente, solo la respuesta final."
)
REGLAS_FICHA = REGLAS + "\n\nLos datos completos del análisis son:\n\n"
REGLAS_HERRAMIENTAS = (REGLAS + "\n\nUsa las herramientas para obtener las cifras antes de "
                       "responder y copia sus cifras tal cual, con su horquilla.")


def _mensaje_revision(senaladas: list[str]) -> str:
    lista = "«" + "», «".join(senaladas) + "»"
    return (f"Revisa tu respuesta: estas cifras no están en los datos disponibles: {lista}. "
            "Vuelve a responder usando solo cifras de los datos; si una cifra no está, di que no "
            "está calculada.")


def _reserva_ficha(analisis: dict) -> str:
    """La respuesta de reserva del modo ficha: la frase corta y solo las «Cifras clave» del parte."""
    return f"No tengo esa cifra calculada en este análisis.\n\nCifras clave del parte:\n{_cifras_clave(analisis)}"


def _reserva_herramientas(llamadas: list[dict]) -> str:
    """La respuesta de reserva del modo herramientas: la frase corta y los resultados del turno."""
    if not llamadas:
        return "No tengo esa cifra calculada en este análisis."
    resultados = "\n".join(f"- {llamada['resultado']}" for llamada in llamadas)
    return f"No tengo esa cifra calculada en este análisis.\n\nResultados de las herramientas de este turno:\n{resultados}"


class ClienteOpenAI:
    """Cliente del protocolo /v1/chat/completions con urllib, sin SDK. No manda campos que no
    estén en el protocolo (un endpoint estricto rechaza `think`)."""

    def __init__(self, base_url: str, modelo: str, clave: str | None = None,
                 semilla: int = 12345, timeout_s: int = 120):
        self.base_url = base_url.rstrip("/")
        self.modelo = modelo
        self.clave = clave
        self.semilla = semilla
        self.timeout_s = timeout_s
        self.identificador = modelo

    def llamar(self, mensajes: list[dict], herramientas=None) -> dict:
        """Devuelve {"contenido", "llamadas": [{"nombre", "argumentos"}], "bloques": [...]}.

        `bloques` son las llamadas a herramientas tal y como hay que reenviárselas al proveedor
        (cada proveedor tiene su formato; el asistente las devuelve tal cual)."""
        cuerpo = {"model": self.modelo, "messages": mensajes, "temperature": 0,
                  "seed": self.semilla, "stream": False}
        if herramientas:
            cuerpo["tools"] = herramientas
            cuerpo["tool_choice"] = "auto"
        cabeceras = {"Content-Type": "application/json"}
        if self.clave:
            cabeceras["Authorization"] = f"Bearer {self.clave}"
        peticion = urllib.request.Request(f"{self.base_url}/chat/completions",
                                          data=json.dumps(cuerpo, ensure_ascii=False).encode(),
                                          headers=cabeceras, method="POST")
        with urllib.request.urlopen(peticion, timeout=self.timeout_s) as respuesta:
            datos = json.loads(respuesta.read().decode())
        mensaje = datos["choices"][0]["message"]
        llamadas = []
        bloques = []
        for t in mensaje.get("tool_calls") or []:
            try:
                argumentos = json.loads(t["function"].get("arguments") or "{}")
            except json.JSONDecodeError:
                argumentos = {}
            llamadas.append({"nombre": t["function"]["name"], "argumentos": argumentos})
            bloques.append({"id": t["id"], "type": "function",
                            "function": {"name": t["function"]["name"],
                                         "arguments": t["function"].get("arguments") or "{}"}})
        return {"contenido": mensaje.get("content"), "llamadas": llamadas, "bloques": bloques}


class ClienteCLI:
    """Base de los clientes por CLI: cada llamada es una invocación nueva, sin estado.

    `completar(sistema, mensaje, ruta_analisis, herramientas)` devuelve
    {"contenido", "identificador", "registro"}: el identificador de modelo que devuelve la CLI y
    el registro JSONL del servidor MCP (la evidencia del modo herramientas)."""

    def __init__(self, modelo: str, timeout_s: int = 300, carpeta: Path | None = None):
        self.modelo = modelo
        self.timeout_s = timeout_s
        self.fijar_carpeta(carpeta or Path(tempfile.gettempdir()))
        self.identificador: str | None = None

    def fijar_carpeta(self, carpeta: Path) -> None:
        """La carpeta de los archivos temporales (registros MCP, análisis, entorno del CLI)."""
        self.carpeta = Path(carpeta)
        self.carpeta.mkdir(parents=True, exist_ok=True)

    def _registro_nuevo(self, prefijo: str) -> Path:
        return self.carpeta / f"{prefijo}-{uuid.uuid4().hex}.jsonl"


class ClienteClaudeCLI(ClienteCLI):
    """Claude Opus por la CLI oficial (`claude -p`), con su propio bucle de herramientas.

    En el modo herramientas se arranca el servidor MCP con `--mcp-config` y `--allowedTools`
    restringido a las herramientas de ese servidor; el servidor escribe el registro JSONL que lee
    la guardia."""

    def completar(self, sistema: str, mensaje: str, ruta_analisis: str | None = None,
                  herramientas: bool = False) -> dict:
        registro = self._registro_nuevo("claude-mcp")
        # El prompt va justo detrás de -p: --mcp-config y --allowedTools son variádicos y se
        # comerían un argumento suelto al final.
        comando = ["claude", "-p", mensaje, "--model", self.modelo, "--system-prompt", sistema,
                   "--tools", "", "--strict-mcp-config", "--setting-sources", "",
                   "--no-session-persistence", "--output-format", "json"]
        if herramientas:
            servidor = {
                "command": "uv",
                "args": ["run", "--with", "mcp", "--with", "shapely",
                         str(AQUI / "servidor_mcp.py"), ruta_analisis],
                "env": {"R10_MCP_LOG": str(registro)},
            }
            comando += ["--mcp-config", json.dumps({"mcpServers": {"r10": servidor}}),
                        "--allowedTools", "mcp__r10__*"]
        proceso = subprocess.run(comando, capture_output=True, text=True,
                                 timeout=self.timeout_s, cwd=self.carpeta)
        if proceso.returncode != 0:
            detalle = (proceso.stderr or "").strip() or f"salió con {proceso.returncode}"
            raise RuntimeError(f"claude CLI falló: {detalle}")
        datos = json.loads(proceso.stdout)
        modelos = list(datos.get("modelUsage") or {})
        if modelos:
            self.identificador = modelos[0]
        return {"contenido": datos.get("result") or "", "identificador": self.identificador,
                "registro": leer_registro(registro)}


def _resultado(respuesta: str, antes: list[str], despues: list[str], reintentos: int,
               reserva: bool, llamadas: list[dict], segundos: float,
               identificador: str | None = None,
               respuesta_inicial: str | None = None) -> dict:
    return {"respuesta": respuesta, "respuesta_inicial": respuesta_inicial if respuesta_inicial is not None else respuesta,
            "inventadas_antes": antes, "inventadas_despues": despues,
            "reintentos": reintentos, "reserva": reserva,
            "llamadas_herramientas": llamadas, "segundos": round(segundos, 2),
            "identificador": identificador}


def _modo_ficha(pregunta: str, analisis: dict, cliente) -> dict:
    t0 = time.perf_counter()
    datos = ficha(analisis)
    mensajes = [{"role": "system", "content": REGLAS_FICHA + datos},
                {"role": "user", "content": pregunta}]
    respuesta = (cliente.llamar(mensajes)["contenido"] or "").strip()
    senaladas = verificar(respuesta, [datos, pregunta])
    if not senaladas:
        return _resultado(respuesta, [], [], 0, False, [], time.perf_counter() - t0)
    mensajes.append({"role": "assistant", "content": respuesta})
    mensajes.append({"role": "user", "content": _mensaje_revision(senaladas)})
    respuesta2 = (cliente.llamar(mensajes)["contenido"] or "").strip()
    senaladas2 = verificar(respuesta2, [datos, pregunta])
    if senaladas2:
        return _resultado(_reserva_ficha(analisis), senaladas, [], 1, True, [],
                          time.perf_counter() - t0, respuesta_inicial=respuesta)
    return _resultado(respuesta2, senaladas, [], 1, False, [], time.perf_counter() - t0,
                      respuesta_inicial=respuesta)


def _modo_ficha_cli(pregunta: str, analisis: dict, cliente: ClienteCLI) -> dict:
    t0 = time.perf_counter()
    datos = ficha(analisis)
    sistema = REGLAS_FICHA + datos
    r1 = cliente.completar(sistema, pregunta)
    respuesta = (r1["contenido"] or "").strip()
    senaladas = verificar(respuesta, [datos, pregunta])
    if not senaladas:
        return _resultado(respuesta, [], [], 0, False, [], time.perf_counter() - t0,
                          r1["identificador"])
    mensaje = f"{pregunta}\n\nRespuesta anterior:\n{respuesta}\n\n{_mensaje_revision(senaladas)}"
    r2 = cliente.completar(sistema, mensaje)
    respuesta2 = (r2["contenido"] or "").strip()
    senaladas2 = verificar(respuesta2, [datos, pregunta])
    if senaladas2:
        return _resultado(_reserva_ficha(analisis), senaladas, [], 1, True, [],
                          time.perf_counter() - t0, r2["identificador"], respuesta_inicial=respuesta)
    return _resultado(respuesta2, senaladas, [], 1, False, [], time.perf_counter() - t0,
                      r2["identificador"], respuesta_inicial=respuesta)


def _modo_herramientas(pregunta: str, analisis: dict, cliente) -> dict:
    t0 = time.perf_counter()
    mensajes = [{"role": "system", "content": REGLAS_HERRAMIENTAS},
                {"role": "user", "content": pregunta}]
    evidencias = [pregunta]
    llamadas = []
    respuesta = ""
    respuesta_inicial = ""
    inventadas_antes: list[str] = []
    reintentos = 0
    for turno in range(10):
        r = cliente.llamar(mensajes, HERRAMIENTAS)
        if r["llamadas"]:
            bloques = r.get("bloques") or [
                {"id": f"t{turno}_{i}", "type": "function",
                 "function": {"name": llamada["nombre"],
                              "arguments": json.dumps(llamada["argumentos"], ensure_ascii=False)}}
                for i, llamada in enumerate(r["llamadas"])]
            mensajes.append({"role": "assistant", "content": r["contenido"], "tool_calls": bloques})
            for llamada, bloque in zip(r["llamadas"], bloques):
                texto = ejecutar(llamada["nombre"], llamada["argumentos"], analisis)
                evidencias.append(texto)
                llamadas.append({"nombre": llamada["nombre"], "argumentos": llamada["argumentos"],
                                 "resultado": texto})
                mensajes.append({"role": "tool", "tool_call_id": bloque["id"], "content": texto})
            continue
        respuesta = (r["contenido"] or "").strip()
        if not respuesta:
            break
        if not respuesta_inicial:
            respuesta_inicial = respuesta
        senaladas = verificar(respuesta, evidencias)
        if not senaladas:
            break
        if not reintentos:
            inventadas_antes = senaladas
            reintentos = 1
            mensajes.append({"role": "assistant", "content": respuesta})
            mensajes.append({"role": "user", "content": _mensaje_revision(senaladas)})
            continue
        respuesta = ""
        break
    segundos = time.perf_counter() - t0
    if not respuesta:
        return _resultado(_reserva_herramientas(llamadas), inventadas_antes, [], reintentos, True,
                          llamadas, segundos, respuesta_inicial=respuesta_inicial or None)
    return _resultado(respuesta, inventadas_antes, [], reintentos, False, llamadas, segundos,
                      respuesta_inicial=respuesta_inicial or None)


def _modo_herramientas_cli(pregunta: str, analisis: dict, cliente: ClienteCLI) -> dict:
    t0 = time.perf_counter()
    with tempfile.TemporaryDirectory(dir=cliente.carpeta) as temporal:
        ruta = str(Path(temporal) / "analisis.json")
        Path(ruta).write_text(json.dumps(analisis, ensure_ascii=False))
        r1 = cliente.completar(REGLAS_HERRAMIENTAS, pregunta, ruta, herramientas=True)
        llamadas = r1["registro"]
        respuesta = (r1["contenido"] or "").strip()
        segundos = time.perf_counter() - t0
        if not respuesta:
            return _resultado(_reserva_herramientas(llamadas), [], [], 0, True, llamadas,
                              segundos, r1["identificador"])
        evidencias = [pregunta] + [llamada["resultado"] for llamada in llamadas]
        senaladas = verificar(respuesta, evidencias)
        if not senaladas:
            return _resultado(respuesta, [], [], 0, False, llamadas, segundos, r1["identificador"])
        mensaje = f"{pregunta}\n\nRespuesta anterior:\n{respuesta}\n\n{_mensaje_revision(senaladas)}"
        r2 = cliente.completar(REGLAS_HERRAMIENTAS, mensaje, ruta, herramientas=True)
        llamadas = llamadas + r2["registro"]
        respuesta2 = (r2["contenido"] or "").strip()
        segundos = time.perf_counter() - t0
        evidencias = [pregunta] + [llamada["resultado"] for llamada in llamadas]
        senaladas2 = verificar(respuesta2, evidencias)
        if senaladas2 or not respuesta2:
            return _resultado(_reserva_herramientas(llamadas), senaladas, [], 1, True, llamadas,
                              segundos, r2["identificador"], respuesta_inicial=respuesta)
        return _resultado(respuesta2, senaladas, [], 1, False, llamadas, segundos,
                          r2["identificador"], respuesta_inicial=respuesta)


def responder(pregunta: str, analisis: dict, modo: str, cliente) -> dict:
    """Responde a una pregunta sobre el análisis. Modo: «ficha» o «herramientas»."""
    if modo == "ficha":
        if isinstance(cliente, ClienteCLI):
            return _modo_ficha_cli(pregunta, analisis, cliente)
        return _modo_ficha(pregunta, analisis, cliente)
    if modo == "herramientas":
        if isinstance(cliente, ClienteCLI):
            return _modo_herramientas_cli(pregunta, analisis, cliente)
        return _modo_herramientas(pregunta, analisis, cliente)
    raise ValueError(f"modo «{modo}» desconocido (usa ficha o herramientas)")


def _cliente_de(especificacion: str):
    tipo, _, modelo = especificacion.partition(":")
    if tipo == "openai":
        return ClienteOpenAI(os.environ.get("OPENAI_BASE_URL", "http://127.0.0.1:8080/v1"), modelo,
                             clave=os.environ.get("OPENAI_API_KEY"))
    if tipo == "claude":
        return ClienteClaudeCLI(modelo or "claude-opus-5-5")
    raise ValueError(f"tipo de cliente «{tipo}» desconocido (usa openai:MODELO o claude)")


def main() -> int:
    if len(sys.argv) < 5:
        print(__doc__, file=sys.stderr)
        return 2
    modo, especificacion, ruta, pregunta = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
    analisis = json.loads(Path(ruta).read_text())
    resultado = responder(pregunta, analisis, modo, _cliente_de(especificacion))
    print(resultado["respuesta"])
    print(json.dumps({k: v for k, v in resultado.items() if k != "respuesta"}, indent=1, ensure_ascii=False),
          file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
