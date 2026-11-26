"""Pruebas del asistente con clientes falsos: guardia, reintento y reserva, sin red ni modelo."""

import json
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import asistente
import pytest
from asistente import ClienteClaudeCLI, ClienteCLI, ClienteOpenAI, responder
from herramientas import HERRAMIENTAS

AQUI = Path(__file__).resolve().parent


@pytest.fixture
def completo() -> dict:
    return json.loads((AQUI / "analisis_completo.json").read_text())


class ClienteFalso:
    """Responde de una cola, sin red. Cada llamada saca la siguiente respuesta."""

    def __init__(self, respuestas):
        self.respuestas = list(respuestas)
        self.llamadas_hechas = []

    def llamar(self, mensajes, herramientas=None):
        self.llamadas_hechas.append((mensajes, herramientas))
        if not self.respuestas:
            return {"contenido": "", "llamadas": []}
        return self.respuestas.pop(0)


class ClienteCLIFalso(ClienteCLI):
    """Un cliente CLI de mentira: cada `completar` saca la siguiente respuesta de la cola."""

    def __init__(self, respuestas):
        super().__init__("falso")
        self.respuestas = list(respuestas)
        self.mensajes = []

    def completar(self, sistema, mensaje, ruta_analisis=None, herramientas=False):
        self.mensajes.append(mensaje)
        return self.respuestas.pop(0)


def test_ficha_respuesta_limpia_sin_reintento(completo):
    cliente = ClienteFalso([{"contenido": "El área quemada es 32,5 ha (21,5–48,8).", "llamadas": []}])
    resultado = responder("¿Cuántas hectáreas están quemadas?", completo, "ficha", cliente)
    assert resultado["respuesta"] == "El área quemada es 32,5 ha (21,5–48,8)."
    assert resultado["inventadas_antes"] == []
    assert resultado["reintentos"] == 0
    assert resultado["reserva"] is False
    assert len(cliente.llamadas_hechas) == 1


def test_ficha_cifra_inventada_reintento_y_reserva(completo):
    cliente = ClienteFalso([{"contenido": "El área es de 99,99 ha.", "llamadas": []},
                            {"contenido": "El área es de 99,99 ha, seguro.", "llamadas": []}])
    resultado = responder("¿Cuántas hectáreas están quemadas?", completo, "ficha", cliente)
    assert resultado["inventadas_antes"] == ["99,99"]
    assert resultado["reintentos"] == 1
    assert resultado["reserva"] is True
    # La reserva es corta: la frase y solo las «Cifras clave» del parte, nunca la ficha entera.
    assert resultado["respuesta"].startswith("No tengo esa cifra calculada en este análisis.")
    assert "Cifras clave del parte" in resultado["respuesta"]
    assert "32,5" in resultado["respuesta"]
    assert "Cuadrícula" not in resultado["respuesta"]


def test_ficha_cifra_inventada_que_se_corrige(completo):
    cliente = ClienteFalso([{"contenido": "El área es de 99,99 ha.", "llamadas": []},
                            {"contenido": "El área quemada es 32,5 ha (21,5–48,8).", "llamadas": []}])
    resultado = responder("¿Cuántas hectáreas están quemadas?", completo, "ficha", cliente)
    assert resultado["inventadas_antes"] == ["99,99"]
    assert resultado["reintentos"] == 1
    assert resultado["reserva"] is False
    assert "32,5" in resultado["respuesta"]


def test_herramientas_llama_y_copia(completo):
    cliente = ClienteFalso([
        {"contenido": None, "llamadas": [{"nombre": "medidas", "argumentos": {"capa": "burned_area"}}]},
        {"contenido": "El área quemada es 32,5 ha (horquilla 21,5–48,8).", "llamadas": []},
    ])
    resultado = responder("¿Cuántas hectáreas están quemadas?", completo, "herramientas", cliente)
    assert len(resultado["llamadas_herramientas"]) == 1
    llamada = resultado["llamadas_herramientas"][0]
    assert llamada["nombre"] == "medidas"
    assert "32,5 ha" in llamada["resultado"]
    assert resultado["inventadas_antes"] == []
    assert resultado["reintentos"] == 0
    assert "32,5" in resultado["respuesta"]


def test_herramientas_inventa_y_se_corrige_llamando_a_las_herramientas(completo):
    # La cifra correcta solo vale en modo herramientas si sale de una herramienta: la guardia
    # señala la primera respuesta y el reintento pasa por la herramienta.
    cliente = ClienteFalso([
        {"contenido": "Son 77,77 ha.", "llamadas": []},
        {"contenido": None, "llamadas": [{"nombre": "medidas", "argumentos": {"capa": "burned_area"}}]},
        {"contenido": "El área quemada es 32,5 ha (horquilla 21,5–48,8).", "llamadas": []},
    ])
    resultado = responder("¿Cuántas hectáreas están quemadas?", completo, "herramientas", cliente)
    assert resultado["inventadas_antes"] == ["77,77"]
    assert resultado["reintentos"] == 1
    assert resultado["reserva"] is False
    assert "32,5" in resultado["respuesta"]
    assert len(resultado["llamadas_herramientas"]) == 1


def test_herramientas_inventa_y_reserva(completo):
    cliente = ClienteFalso([
        {"contenido": "Son 77,77 ha.", "llamadas": []},
        {"contenido": "Son 77,77 ha, de verdad.", "llamadas": []},
    ])
    resultado = responder("¿Cuántas hectáreas están quemadas?", completo, "herramientas", cliente)
    assert resultado["inventadas_antes"] == ["77,77"]
    assert resultado["reserva"] is True
    assert resultado["respuesta"].startswith("No tengo esa cifra calculada en este análisis.")


def test_herramientas_cifra_de_la_pregunta_no_se_senala(completo):
    cliente = ClienteFalso([{"contenido": "A 500 m no hay nada detectado.", "llamadas": []}])
    resultado = responder("¿Hay algo detectado a 500 m de la carretera?", completo,
                          "herramientas", cliente)
    assert resultado["inventadas_antes"] == []


def test_modo_desconocido(completo):
    with pytest.raises(ValueError):
        responder("¿Qué?", completo, "otro", ClienteFalso([]))


def test_respuesta_inicial_se_guarda(completo):
    cliente = ClienteFalso([{"contenido": "El área es de 99,99 ha.", "llamadas": []},
                            {"contenido": "El área quemada es 32,5 ha (21,5–48,8).", "llamadas": []}])
    resultado = responder("¿Cuántas hectáreas están quemadas?", completo, "ficha", cliente)
    assert resultado["respuesta_inicial"] == "El área es de 99,99 ha."
    assert resultado["respuesta"] != resultado["respuesta_inicial"]


def test_cli_ficha_reintento_en_un_mensaje_sin_estado(completo):
    # El reintento por CLI es una segunda llamada con la pregunta, la respuesta anterior y el
    # aviso de las cifras en el mismo mensaje; si sigue, reserva corta con las cifras clave.
    cliente = ClienteCLIFalso([
        {"contenido": "El área es de 99,99 ha.", "registro": [], "identificador": "falso"},
        {"contenido": "El área es de 99,99 ha, seguro.", "registro": [], "identificador": "falso"},
    ])
    resultado = responder("¿Cuántas hectáreas están quemadas?", completo, "ficha", cliente)
    assert resultado["inventadas_antes"] == ["99,99"]
    assert resultado["reserva"] is True
    assert resultado["respuesta"].startswith("No tengo esa cifra calculada en este análisis.")
    assert "Cifras clave del parte" in resultado["respuesta"]
    segundo = cliente.mensajes[1]
    assert "¿Cuántas hectáreas están quemadas?" in segundo
    assert "Respuesta anterior:" in segundo
    assert "99,99" in segundo


def test_cli_herramientas_lee_el_registro_mcp_como_evidencia(completo):
    resultado_tool = "Área: 32,5 ha (horquilla 21,5–48,8 ha)."
    cliente = ClienteCLIFalso([
        {"contenido": "Son 77,77 ha.", "registro": [], "identificador": "falso"},
        {"contenido": "El área quemada es 32,5 ha (horquilla 21,5–48,8).",
         "registro": [{"herramienta": "medidas", "argumentos": {"capa": "burned_area"},
                       "resultado": resultado_tool}],
         "identificador": "falso"},
    ])
    resultado = responder("¿Cuántas hectáreas están quemadas?", completo, "herramientas", cliente)
    assert resultado["inventadas_antes"] == ["77,77"]
    assert resultado["reintentos"] == 1
    assert resultado["reserva"] is False
    assert "32,5" in resultado["respuesta"]
    assert resultado["llamadas_herramientas"][0]["herramienta"] == "medidas"
    assert resultado["identificador"] == "falso"


def test_cli_herramientas_reserva_corta_con_los_resultados_del_turno(completo):
    resultado_tool = "Área: 32,5 ha (horquilla 21,5–48,8 ha)."
    cliente = ClienteCLIFalso([
        {"contenido": "Son 77,77 ha.", "registro": [], "identificador": "falso"},
        {"contenido": "Son 77,77 ha, de verdad.",
         "registro": [{"herramienta": "medidas", "argumentos": {"capa": "burned_area"},
                       "resultado": resultado_tool}],
         "identificador": "falso"},
    ])
    resultado = responder("¿Cuántas hectáreas están quemadas?", completo, "herramientas", cliente)
    assert resultado["reserva"] is True
    assert resultado["respuesta"].startswith("No tengo esa cifra calculada en este análisis.")
    assert "Resultados de las herramientas de este turno" in resultado["respuesta"]
    assert "32,5" in resultado["respuesta"]


# --- ClienteOpenAI contra un servidor falso (sin red) -------------------------------


class Manejador(BaseHTTPRequestHandler):
    cuerpos = []

    def do_POST(self):
        longitud = int(self.headers.get("Content-Length", 0))
        Manejador.cuerpos.append(self.rfile.read(longitud).decode())
        respuesta = json.dumps({"choices": [{"message": {"content": "hola"}}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(respuesta)

    def log_message(self, *args):
        pass


@pytest.fixture
def servidor_falso():
    Manejador.cuerpos = []
    servidor = HTTPServer(("127.0.0.1", 0), Manejador)
    hilo = threading.Thread(target=servidor.serve_forever, daemon=True)
    hilo.start()
    yield f"http://127.0.0.1:{servidor.server_address[1]}"
    servidor.shutdown()


def test_cliente_openai_no_manda_campos_fuera_del_protocolo(servidor_falso):
    cliente = ClienteOpenAI(f"{servidor_falso}/v1", "modelo-falso", semilla=12345)
    cliente.llamar([{"role": "user", "content": "hola"}], HERRAMIENTAS)
    cuerpo = json.loads(Manejador.cuerpos[-1])
    assert "think" not in cuerpo  # un endpoint estricto rechaza campos desconocidos
    assert cuerpo["model"] == "modelo-falso"
    assert cuerpo["temperature"] == 0
    assert "tools" in cuerpo


# --- Los clientes CLI contra un subprocess falso -----------------------------------


def test_cliente_claude_parsea_el_resultado(monkeypatch, tmp_path):
    llamadas = []

    def falso_run(comando, **kwargs):
        llamadas.append(comando)
        return subprocess.CompletedProcess(comando, 0,
                                           stdout=json.dumps({"result": "PATATA",
                                                              "modelUsage": {"claude-opus-5-5": {}}}),
                                           stderr="")

    monkeypatch.setattr(asistente.subprocess, "run", falso_run)
    cliente = ClienteClaudeCLI("claude-opus-5-5", carpeta=tmp_path)
    r = cliente.completar("Sistema", "hola")
    assert r["contenido"] == "PATATA"
    assert r["identificador"] == "claude-opus-5-5"
    comando = llamadas[0]
    assert "--system-prompt" in comando
    assert "--no-session-persistence" in comando
    # El prompt va detrás de -p: los flags variádicos se comerían un argumento suelto al final.
    assert comando.index("hola") == 2


def test_cliente_claude_con_herramientas_solo_arranca_nuestro_servidor_mcp(monkeypatch, tmp_path):
    llamadas = []

    def falso_run(comando, **kwargs):
        llamadas.append(comando)
        return subprocess.CompletedProcess(comando, 0,
                                           stdout=json.dumps({"result": "ok",
                                                              "modelUsage": {"claude-opus-5-5": {}}}),
                                           stderr="")

    monkeypatch.setattr(asistente.subprocess, "run", falso_run)
    cliente = ClienteClaudeCLI("claude-opus-5-5", carpeta=tmp_path)
    ruta = tmp_path / "analisis.json"
    ruta.write_text("{}")
    r = cliente.completar("Sistema", "hola", str(ruta), herramientas=True)
    comando = llamadas[0]
    assert "--allowedTools" in comando
    indice = comando.index("--mcp-config")
    config = json.loads(comando[indice + 1])
    servidor = config["mcpServers"]["r10"]
    assert servidor["args"][-1] == str(ruta)
    assert "R10_MCP_LOG" in servidor["env"]
    assert r["registro"] == []
