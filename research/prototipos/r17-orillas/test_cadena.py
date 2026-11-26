"""Pruebas con datos (se saltan sin data/external): la cadena con ganchos es la de la aplicación, y la regla
recomendada como una sola función da lo mismo que sus tres piezas medidas por separado (E60+C40+B)."""
import comun
import medir
import pytest

pytestmark = pytest.mark.skipif(not (comun.CASOS / "sierra-oeste-2026-07-16/png-lineal").exists(),
                                reason="faltan los casos de data/external")


@pytest.fixture(scope="module", params=["16jul:png-lineal", "24jul:png-lineal", "8ago:60m"])
def caso(request):
    fecha, entrada = request.param.split(":")
    if not comun.carpeta(fecha, entrada).exists():
        pytest.skip(f"falta el caso {request.param} (orillas-de-agua.md, §6)")
    return comun.cargar(fecha, entrada)


def test_cadena_igual(caso):
    assert (comun.cadena(caso.scene, caso.fire) == caso.app_burned).all()


def test_orilla_de_agua_igual_que_sus_piezas(caso):
    """Con la media del visible > 0,13, la función única da lo mismo que E60+C40+B, medida pieza a pieza."""
    una = comun.cadena(caso.scene, caso.fire, **medir.ganchos_orilla_de_agua(media_visible=True, claro=0.13))
    piezas = comun.cadena(caso.scene, caso.fire, **medir.REGLAS["E60+C40+B"])
    assert (una == piezas).all()
    assert una.sum() < caso.app_burned.sum()
