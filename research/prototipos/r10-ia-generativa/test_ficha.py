"""Pruebas de ficha() y parte(): determinismo, cifras que salen del análisis y los ejemplos.

La regla de las cifras: toda cifra del texto sale del analysis.json o de una conversión declarada
(ha→km² con ÷100, m→km con ÷1000) o de una constante de las reglas del parte (el umbral del 5 %
de R11). Se comprueba con la propia guardia sobre un bloque de evidencia construido con todos los
números del análisis.
"""

import json
from decimal import Decimal
from pathlib import Path

import pytest
from ficha import FRAGMENTED_WARNING, UMBRAL_OCULTO_PCT, ficha, fmt_num, parte
from guardia import _normalizar, extraer_cifras, verificar

AQUI = Path(__file__).resolve().parent


@pytest.fixture
def completo() -> dict:
    return json.loads((AQUI / "analisis_completo.json").read_text())


@pytest.fixture
def analisis_24jul() -> dict:
    return json.loads((AQUI / "ejemplos" / "analisis-24jul.json").read_text())


def _valores(analisis: dict) -> list:
    """Todos los números del análisis (también los que van dentro de cadenas) y las conversiones
    declaradas ha→km² (÷100) y m→km (÷1000), más las constantes de las reglas del parte."""
    valores: list[Decimal] = []

    def recorrer(nodo) -> None:
        if isinstance(nodo, bool) or nodo is None:
            return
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
    valores += [Decimal(UMBRAL_OCULTO_PCT)]
    return valores


def _bloque_de_evidencia(analisis: dict) -> str:
    return " ".join(fmt_num(v, 6) for v in _valores(analisis))  # 6: las coordenadas llevan 5


def test_ficha_y_parte_son_deterministas(completo):
    assert ficha(completo) == ficha(completo)
    assert parte(completo) == parte(completo)


def test_ninguna_cifra_de_la_ficha_se_inventa(completo):
    assert verificar(ficha(completo), [_bloque_de_evidencia(completo)]) == []


def test_ninguna_cifra_del_parte_se_inventa(completo):
    assert verificar(parte(completo), [_bloque_de_evidencia(completo)]) == []


def test_ninguna_cifra_del_parte_del_24jul_se_inventa(analisis_24jul):
    assert verificar(parte(analisis_24jul), [_bloque_de_evidencia(analisis_24jul)]) == []


def _sin_calcular(analisis: dict) -> dict:
    a = json.loads(json.dumps(analisis))
    for capa in a["layers"]:
        capa.update({"status": "not_applicable", "reason": "Pendiente de F1.",
                     "measures": None, "contours": None, "method": ""})
    a["smoke_direction"] = None
    return a


def _sin_escala(analisis: dict) -> dict:
    a = json.loads(json.dumps(analisis))
    a["scale_m"] = None
    a["assumed_scale_m"] = 60.0
    for capa in a["layers"]:
        if capa["measures"]:
            capa["measures"]["area"] = {"value": 387376.0, "unit": "px2",
                                        "range": [239657.0, 599705.0], "bound": None}
            capa["measures"]["perimeter"] = {"value": 165226.0, "unit": "px",
                                             "range": None, "bound": None}
    a["input_quality"]["scale"] = {"status": "missing", "value": None,
                                   "note": "Se suponen 60 m/px solo para los filtros; las medidas van en píxeles."}
    a["warnings"] = ["Sin escala: se suponen 60 m/px solo para los filtros; las medidas van en píxeles."]
    return a


def _con_humo_sin_escala(analisis: dict) -> dict:
    """Sin escala y con el humo (en px², la unidad del contrato) tapando un 16,7 % de la imagen."""
    a = _sin_escala(analisis)
    humo = next(capa for capa in a["layers"] if capa["kind"] == "smoke")
    humo["measures"]["area"] = {"value": 5000.0, "unit": "px2", "range": None, "bound": None}
    return a


def test_parte_con_capas_pendientes(completo):
    texto = parte(_sin_calcular(completo))
    assert "Pendiente de F1." in texto
    assert "no descartar fuego activo" in texto
    assert "Nada detectado" in texto


def test_ficha_con_capas_pendientes(completo):
    texto = ficha(_sin_calcular(completo))
    assert "no aplicable — «Pendiente de F1.»" in texto
    assert "Dirección del humo: sin pluma clara." in texto


def test_parte_sin_escala_va_en_pixeles(completo):
    texto = parte(_sin_escala(completo))
    assert "px²" in texto
    assert "Sin escala: todas las cifras van en píxeles." in texto
    assert verificar(texto, [_bloque_de_evidencia(_sin_escala(completo))]) == []


def test_parte_sin_escala_avisa_si_el_humo_tapa_mas_del_5_por_ciento(completo):
    # Sin escala el humo va en px² (la unidad del contrato, no «px²» en la comprobación):
    # el aviso salta igual que con escala.
    texto = parte(_con_humo_sin_escala(completo))
    assert "El humo tapa más del 5 % de la imagen" in texto


def test_parte_con_nota_de_entrada(completo):
    texto = parte(completo)
    assert "## Cifras clave" in texto
    assert "## Fuego activo" in texto
    assert "## Área quemada" in texto
    assert "## Humo y dirección" in texto
    assert "## Lo que no vemos y calidad de la entrada" in texto
    assert "## Fuera del alcance de este análisis" in texto
    assert "## Avisos operativos" in texto
    assert "## Procedencia" in texto
    assert "Esquema 1.1.0" in texto


def test_parte_del_area_fragmentada_avisa(completo):
    # El aviso operativo sale de la presencia del aviso del backend en la capa, no de recalcular
    # el umbral de fragmentación.
    texto = parte(completo)
    assert FRAGMENTED_WARNING in json.loads(json.dumps(completo))["layers"][1]["warnings"]
    assert "no usar el área como medida de catastro" in texto


def test_parte_declara_la_fecha_desconocida(completo):
    assert "Fecha y hora de la imagen: desconocidas" in parte(completo)


def test_parte_declara_lo_que_no_esta_al_alcance(completo):
    texto = parte(completo)
    assert "Fuera del alcance de este análisis" in texto
    for asunto in ("Medios de extinción", "Evacuaciones", "Meteorología en superficie",
                   "Causa del incendio", "índice de gravedad potencial"):
        assert asunto in texto
    assert "fuentes.md §2" in texto


def test_parte_no_recomienda_medios_ni_tacticas(completo):
    # Ley de IA, anexo III 5.d: el parte informa, no recomienda ni prioriza medios.
    texto = parte(completo).casefold()
    assert "recomend" not in texto
    assert "enviar medios" not in texto
    assert "desplegar" not in texto


def test_parte_con_varios_trozos_dice_que_el_perimetro_es_la_suma(completo):
    texto = parte(completo)
    assert "suma de los bordes de 3 trozos" in texto


def test_precision_honesta_del_area_grande(analisis_24jul):
    texto = parte(analisis_24jul)
    assert "15.495 ha (horquilla 9.586–23.988 ha)" in texto
    assert "6.940 ha" in texto


def test_los_nombres_de_imagen_salen_del_analisis(completo):
    a = json.loads(json.dumps(completo))
    a["images"]["true_color"]["path"] = "rgb.png"
    a["images"]["swir"]["path"] = "corto.png"
    texto = ficha(a)
    assert "Imágenes: rgb.png (200×150 px), corto.png" in texto


def test_ejemplos_se_regeneran_identicos():
    ejemplos = AQUI / "ejemplos"
    for entrada in sorted(ejemplos.glob("analisis-*.json")):
        analisis = json.loads(entrada.read_text())
        salida = ejemplos / f"parte-{entrada.stem.removeprefix('analisis-')}.md"
        assert parte(analisis) == salida.read_text(), f"vuelve a generar {salida.name} con ficha.py"
