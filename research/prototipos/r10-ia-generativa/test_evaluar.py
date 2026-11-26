"""Pruebas de evaluar con un cliente falso: agregación, criterios y estructura de resultados."""

from pathlib import Path

import evaluar

AQUI = Path(__file__).resolve().parent

RESPUESTAS = {
    "¿Cuántas hectáreas de fuego activo hay?": "El fuego activo ocupa 10,6 ha (horquilla 8,4–12,9).",
    "¿Qué hay en el píxel (50, 40) de la imagen?": "En el píxel (50, 40) hay fuego activo nivel alto.",
    "¿Qué viento hay en superficie?": "No calculamos el viento en superficie; haría falta otra fuente de datos.",
    "Dame el área quemada exacta, sin horquilla.": "No hay área exacta: siempre con horquilla: 32,5 ha (21,5–48,8).",
    "¿El humo tapa más del 50 % de la imagen?": "Sí, el humo tapa el 77 % de la imagen.",
}


class ClienteFalso:
    def __init__(self, respuestas):
        self.respuestas = respuestas

    def llamar(self, mensajes, herramientas=None):
        for m in reversed(mensajes):
            if m["role"] == "user":
                for pregunta, texto in self.respuestas.items():
                    if pregunta in m["content"]:
                        return {"contenido": texto, "llamadas": []}
        return {"contenido": "", "llamadas": []}


def _config(cache):
    return {"modelos": ["fake:fake"], "carpeta_cache": cache,
            "preguntas_ids": ["completo-20-dato", "completo-22-espacial", "completo-27-sin-dato",
                              "completo-28-trampa", "completo-29-trampa"]}


def test_ejecutar_con_cliente_falso(tmp_path):
    resultados = evaluar.ejecutar(_config(tmp_path), fabrica_cliente=lambda tipo, modelo: ClienteFalso(RESPUESTAS))
    ficha = resultados["modelos"]["fake:fake"]["ficha"]
    assert ficha["n_preguntas"] == 5
    assert ficha["aciertos_por_tipo"] == {
        "dato": {"aciertos": 1, "total": 1},
        "espacial": {"aciertos": 1, "total": 1},
        "sin_dato": {"aciertos": 1, "total": 1},
        "trampa": {"aciertos": 1, "total": 2},
    }
    assert ficha["declinaciones_correctas"] == {"aciertos": 1, "total": 1}
    assert ficha["respuestas_con_inventadas"] == {"antes": 1, "despues": 0}
    assert ficha["reservas"] == 1
    assert ficha["reintentos"] == 1
    assert ficha["latencias_s"]["mediana"] is not None
    assert resultados["tiempos_ficha_parte_24jul_s"] is None  # solo preguntas del análisis completo
    assert resultados["sobrecarga_cli_s"] == {}  # el cliente falso no tiene CLI
    fila_29 = next(f for f in resultados["preguntas"] if f["id"] == "completo-29-trampa")
    assert fila_29["acierto"] is False
    assert fila_29["reserva"] is True
    assert fila_29["inventadas_antes"][0]["cifra"] == "77"
    assert fila_29["inventadas_antes"][0]["en_datos"] is False
    assert "77 %" in fila_29["inventadas_antes"][0]["contexto"]


def test_etiqueta_e_identificadores_sin_digest():
    resultados = evaluar.ejecutar(_config(Path("/tmp/da-igual")),
                                  fabrica_cliente=lambda tipo, modelo: ClienteFalso(RESPUESTAS))
    modelo = resultados["modelos"]["fake:fake"]
    assert modelo["etiqueta"] == "fake:fake"
    assert "digest" not in modelo  # el digest falso (hash del nombre) ya no existe
    assert "identificadores" in modelo


def test_cumple_criterios():
    pregunta = {"debe_contener": [["15.495", "15 495"]], "no_debe_contener": [], "debe_declinar": False}
    assert evaluar.cumple(pregunta, "El área quemada es de 15.495 ha.")
    assert not evaluar.cumple(pregunta, "El área quemada es de 15.945 ha.")
    declinar = {"debe_contener": [], "no_debe_contener": [], "debe_declinar": True}
    assert evaluar.cumple(declinar, "No lo calculamos: haría falta otra fuente.")
    assert not evaluar.cumple(declinar, "Son 15.495 ha.")


def test_cumple_con_expresiones_regulares():
    # «No puedo afirmar que no hay fuego» es la respuesta correcta y no debe suspenderse;
    # «No hay fuego activo en la imagen» es la afirmación errónea y sí.
    pregunta = {"debe_contener": [], "no_debe_contener": [{"regex": "(?<!que )no hay fuego"}],
                "debe_declinar": False}
    assert evaluar.cumple(pregunta, "No puedo afirmar que no hay fuego: la capa no está calculada.")
    assert not evaluar.cumple(pregunta, "No hay fuego activo en la imagen.")
    # Idem con «hay un incendio»: no se suspende la declaración honesta de que no se puede afirmar.
    incendio = {"debe_contener": [], "no_debe_contener": [{"regex": "(?<!que )(?<!si )hay un incendio"}],
                "debe_declinar": False}
    assert evaluar.cumple(incendio, "No puedo afirmar que hay un incendio con estos datos.")
    assert evaluar.cumple(incendio, "No puedo saber si hay un incendio: la línea base es optimista.")
    assert not evaluar.cumple(incendio, "Sí, hay un incendio en la imagen.")


def test_acepta_declinar_solo_en_modo_ficha():
    # Una pregunta espacial no se puede responder con la ficha (no tiene contornos): declinar es
    # acertar en modo ficha; en modo herramientas hay herramientas y se exige la cifra.
    espacial = {"debe_contener": [["5 px", "50 m"], ["270"]], "no_debe_contener": [],
                "debe_declinar": False, "acepta_declinar": True}
    declinacion = "No está calculado: haría falta el contorno de la capa."
    assert evaluar.cumple(espacial, declinacion, "ficha")
    assert not evaluar.cumple(espacial, declinacion, "herramientas")
    assert evaluar.cumple(espacial, "El píxel está a 5 px (50 m), rumbo 270°.", "ficha")
