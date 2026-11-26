"""Pruebas de las piezas puras de `buscar_zona.py`.

Uso: cd backend && uv run pytest -q ../research/prototipos/r35-zonas-nuevas/test_buscar_zona.py
"""

import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from buscar_zona import BibliotecaPerezosa, Zona, ordenar_por_fecha  # noqa: E402


def zona(nombre: str, *fechas: str) -> Zona:
    return Zona(nombre, tuple(date.fromisoformat(f) for f in fechas), Path(f"{nombre}.npz"))


LUESIA = zona("luesia", "2026-07-15")
MIERLA = zona("mierla", "2026-07-16")
NIEBLA = zona("niebla", "2026-08-07")
CANTABRIA = zona("cantabria", "2026-02-24")
LEON = zona("leon", "2026-06-25", "2026-07-22", "2026-07-30")


def nombres(zonas: list[Zona]) -> list[str]:
    return [z.nombre for z in zonas]


def test_sin_fecha_deja_el_orden_de_la_lista():
    assert nombres(ordenar_por_fecha([NIEBLA, LUESIA, MIERLA], None)) == ["niebla", "luesia", "mierla"]


def test_primero_el_incendio_mas_reciente_antes_de_la_imagen():
    # Imagen del 21 jul: La Mierla empezó hace 5 días y Luesia hace 6; Niebla aún no había empezado.
    orden = ordenar_por_fecha([NIEBLA, LUESIA, MIERLA, CANTABRIA], date(2026, 7, 21))
    assert nombres(orden) == ["mierla", "luesia", "cantabria", "niebla"]


def test_un_incendio_posterior_a_la_imagen_va_detras_de_los_anteriores():
    # Sin margen: Niebla (7 ago) no ha empezado el 5 ago, así que va detrás de Cantabria (24 feb).
    orden = ordenar_por_fecha([NIEBLA, CANTABRIA], date(2026, 8, 5))
    assert nombres(orden) == ["cantabria", "niebla"]


def test_con_margen_un_incendio_detectado_despues_cuenta_como_anterior():
    orden = ordenar_por_fecha([CANTABRIA, NIEBLA], date(2026, 8, 5), margen=3)
    assert nombres(orden) == ["niebla", "cantabria"]


def test_la_mierla_queda_por_delante_de_los_incendios_de_los_dias_siguientes():
    # El par oficial de La Mierla es del 21 jul y su incendio, del 16 jul. Los que empezaron del 22 al 24 jul
    # no pueden salir en la imagen: con el margen de 3 días la adelantaban.
    siguientes = [zona(f"jul-{d}", f"2026-07-{d}") for d in (22, 23, 24)]
    orden = ordenar_por_fecha([*siguientes, MIERLA], date(2026, 7, 21))
    assert nombres(orden)[0] == "mierla"


def test_los_posteriores_van_al_final_del_mas_cercano_al_mas_lejano():
    orden = ordenar_por_fecha([NIEBLA, MIERLA], date(2026, 7, 1))
    assert nombres(orden) == ["mierla", "niebla"]


def test_una_zona_con_varios_incendios_cuenta_por_el_mas_cercano_anterior():
    # León ardió el 25 jun, el 22 jul y el 30 jul: para una imagen del 31 jul, el del 30 jul.
    orden = ordenar_por_fecha([LUESIA, LEON], date(2026, 7, 31))
    assert nombres(orden) == ["leon", "luesia"]


def test_el_empate_respeta_el_orden_de_la_lista():
    otra = zona("otra", "2026-07-15")
    assert nombres(ordenar_por_fecha([otra, LUESIA], date(2026, 7, 16))) == ["otra", "luesia"]
    assert nombres(ordenar_por_fecha([LUESIA, otra], date(2026, 7, 16))) == ["luesia", "otra"]


def test_la_biblioteca_perezosa_carga_solo_lo_que_se_pide(monkeypatch):
    cargadas = []

    def falso_load(nombre, archivo):
        cargadas.append(nombre)
        return nombre

    import wildfire.registration.library as library

    monkeypatch.setattr(library, "_load", falso_load)
    biblioteca = BibliotecaPerezosa([LUESIA, MIERLA, NIEBLA])
    assert len(biblioteca) == 3
    assert biblioteca[1] == "mierla"
    assert biblioteca[1] == "mierla"  # la segunda vez no vuelve a cargar
    assert cargadas == ["mierla"]
    assert list(biblioteca)[:2] == ["luesia", "mierla"]
    assert cargadas == ["mierla", "luesia", "niebla"]
    assert set(biblioteca.segundos_carga) == {"luesia", "mierla", "niebla"}
