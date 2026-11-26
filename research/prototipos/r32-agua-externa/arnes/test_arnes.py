"""Pruebas del arnés: `cd backend && uv run pytest ../research/prototipos/r32-agua-externa/arnes/ -q`.

(a) «identidad» da 0 cambios en todos los casos de una batería entera (`ARNES_BATERIA`; por defecto «nubladas» si
    está en esta máquina, si no «sierra»), y con render supuesto la base «f1+estricta» es F1; (b) «orilla_estricta»
    reproduce las cifras de R31 (control del 16 jul y nubladas, las que haya en esta máquina); (c) componer, los
    desplazamientos y los ganchos desde una zona hacen lo que dicen, en una escena dibujada y en el control del
    16 jul; (d) las escalas de cada formato y el cargador de las baterías JSON («lagos» y «oficial»).
"""
import json
import os
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import arnes  # noqa: E402
import referencias  # noqa: E402
from rasterio.features import rasterize  # noqa: E402
from rasterio.transform import Affine  # noqa: E402
from shapely.geometry import box  # noqa: E402

R31 = arnes.P / "r31-nubes-estrictas/resultados"
NUBLADAS = arnes.EXT / "r30-guarda-nubes/casos"


def _r31(nombre):
    return {(f["caso"], f["formato"], f["escala"]): f["variantes"]["v2e"]
            for f in map(json.loads, (R31 / nombre).read_text().splitlines())}


# ------------------------------------------------------------------ (a) identidad

def test_identidad_no_cambia_nada_en_una_bateria_entera():
    bateria = os.environ.get("ARNES_BATERIA", "nubladas" if NUBLADAS.exists() else "sierra")
    specs = arnes.casos_de(bateria)
    assert specs
    for spec in specs:
        for f in arnes.medir_caso(spec, {"identidad": referencias.identidad}):
            assert f["quitada_ha"] == 0 and f["anadida_ha"] == 0, (f["caso"], f["escala"], f["modo"])
            if f["render_supuesto"]:  # Orilla_estricta no actúa con render supuesto
                caso, _, bases = arnes.preparar(spec)
                assert (bases["f1e"] == bases["f1"]).all()


# ------------------------------------------------------------------ (b) orilla_estricta = R31

def _control_r31():
    ref = _r31("control.jsonl")
    for spec in arnes.casos_de("sierra"):
        if spec["fecha"] == "16jul":
            entrada = {"png-lineal": "png-lineal", "cb-por-defecto-jpg": "jpg", "cb-por-defecto-60m": "60m"}[spec["formato"]]
            yield spec, ref[("16jul", entrada, spec["escala"] or "sin")]


def _nubladas_r31():
    if not NUBLADAS.exists():
        return
    ref = _r31("nuevas.jsonl")
    for spec in arnes.casos_de("nubladas"):
        yield spec, ref[(spec["id"].split("/")[0], spec["formato"], spec["escala"] or "sin")]


@pytest.mark.parametrize("spec,v2e", [*_control_r31(), *_nubladas_r31()],
                         ids=lambda x: f"{x['id']}@{x['escala']}" if isinstance(x, dict) and "id" in x else "")
def test_orilla_estricta_reproduce_r31(spec, v2e):
    (fila,) = [f for f in arnes.medir_caso(spec, {"orilla_estricta": referencias.orilla_estricta}) if f["modo"] == "sola"]
    assert fila["ha"] == pytest.approx(v2e["ha"], abs=0.01)
    assert fila["perdida_pct"] == pytest.approx(v2e["perdida_pct"], abs=0.001)
    if "real_perdido_ha" in v2e:
        assert fila["real_perdido_ha"] == pytest.approx(v2e["real_perdido_ha"], abs=0.01)
    if "sobra_quitada_ha" in v2e:
        assert fila["sobra_quitada_ha"] == pytest.approx(v2e["sobra_quitada_ha"], abs=0.01)


# ------------------------------------------------------------------ (c) componer, desplazar y zonas, dibujados

def _caso_dibujado(forma=(60, 80), px=20.0):
    return arnes.Caso(id="dibujo", bateria="prueba", sitio="dibujo", fecha="", formato="", escala=px, carpeta=Path("."),
                      scene=None, fuego=np.zeros(forma, bool), render_supuesto=False,
                      T=Affine(px, 0, 400000, 0, -px, 4500000), crs="EPSG:32630", forma=forma)


def test_componer_es_la_union_de_los_tres_ganchos():
    rng = np.random.default_rng(0)
    q1, q2, c1, c2 = (rng.random((20, 30)) < 0.3 for _ in range(4))
    t1, t2 = rng.random(12) < 0.4, rng.random(12) < 0.4
    g1 = dict(quitar_pixel=lambda b, q: q1, quitar_trozo=lambda comps, b: t1, no_cerrar=lambda b: c1)
    g2 = dict(quitar_pixel=lambda b, q: q2, quitar_trozo=lambda comps, b: t2, no_cerrar=lambda b: c2)
    g = arnes.componer(g1, g2)
    assert (g["quitar_pixel"]({}, None) == (q1 | q2)).all()
    assert (g["quitar_trozo"](None, {}) == (t1 | t2)).all()
    assert (g["no_cerrar"]({}) == (c1 | c2)).all()
    solo = arnes.componer({"no_cerrar": g1["no_cerrar"]}, {})
    assert set(solo) == {"no_cerrar"} and (solo["no_cerrar"]({}) == c1).all()
    assert arnes.componer({}, {}) == {}


def _cuadrado(caso):
    """Una candidata georreferenciada: un cuadrado de 200 m en coordenadas UTM fijas."""
    return rasterize([box(400600, 4499000, 400800, 4499200)], caso.forma, transform=caso.T, dtype="uint8").astype(bool)


def test_los_desplazamientos_mueven_la_zona_lo_que_dicen():
    caso = _caso_dibujado()
    filas, cols = np.nonzero(_cuadrado(caso))
    assert filas.size == 100  # 10 × 10 px de 20 m
    mov = {e: (dx, dy) for e, dx, dy in arnes.DESPLAZAMIENTOS}
    assert set(mov) == {f"{n}{d}" for n in "NSEO" for d in (20, 40)}
    for e, (dx, dy) in mov.items():
        f2, c2 = np.nonzero(_cuadrado(arnes.desplazado(caso, dx, dy)))
        # la rejilla se sitúa más al norte (este): el cuadrado cae más abajo (a la izquierda) en la imagen
        assert (f2.min() - filas.min(), c2.min() - cols.min()) == (round(dy / 20), -round(dx / 20)), e
        assert f2.size == 100


def test_ganchos_quitar_en_zona_quita_zona_mas_margen_lejos_del_fuego():
    caso = _caso_dibujado()
    zona = np.zeros(caso.forma, bool)
    zona[20:30, 20:30] = True
    fuego = np.zeros(caso.forma, bool)
    fuego[25, 75] = True  # a 900 m del borde de la zona: no la toca
    b = dict(scale_m=20.0, fire=fuego)
    g = arnes.ganchos_quitar_en_zona(zona, caso, margen_m=40)
    q = g["quitar_pixel"](b, None)
    assert q[18:32, 20:30].all() and q[20:30, 18:32].all()  # 40 m = 2 px a cada lado
    assert not q[17, 25] and not q[25, 32] and not q[18, 18]  # la esquina está a 57 m
    assert (g["no_cerrar"](b) == q).all()
    fuego[25, 31] = True  # a 40 m del centro del borde de la zona: lo que está a ≤ 500 m del fuego se queda
    q2 = arnes.ganchos_quitar_en_zona(zona, caso, margen_m=40)["quitar_pixel"](b, None)
    assert not q2.any()


# ------------------------------------------------------------------ (c) en una escena real: la zona y el desplazamiento

CONTROL = next((s for s in arnes.casos_de("sierra") if s["id"] == "16jul/png-lineal" and s["escala"] == 20.0), None)


def test_ganchos_desde_zona_con_el_agua_de_orilla_estricta_es_orilla_estricta():
    caso, _, bases = arnes.preparar(CONTROL)
    sc = caso.scene
    domain, (b04, b8a, b12) = arnes.comun.ba._fill_overlay(sc)  # las bandas que ve orilla_estricta en la cadena
    agua = arnes.S.agua_lejos_de_nubes_estrictas(sc.bands["B02"], sc.bands["B03"], b04, b8a, b12, domain,
                                                 sc.filter_scale_m)
    m = arnes.comun.cadena(sc, caso.fuego, **arnes.ganchos_desde_zona(agua, caso))
    assert agua.any() and (m == bases["f1e"]).all()


def test_una_candidata_georreferenciada_se_mide_desplazada():
    def vacia(caso):
        return {"zona": np.zeros(caso.forma, bool)}
    vacia.georreferenciada = True
    filas = arnes.medir_caso(CONTROL, {"vacia": vacia})
    assert len(filas) == 2
    for f in filas:
        assert f["quitada_ha"] == 0 and f["zona_ha"] == 0
        assert set(f["desplazado"]["perdida_pct"]) == {e for e, _, _ in arnes.DESPLAZAMIENTOS}


# ------------------------------------------------------------------ (d) escalas y baterías JSON

def test_escalas_de_cada_formato():
    assert arnes._escalas("oficial-10m") == (10.0, None)
    assert arnes._escalas("cb-por-defecto-60m") == arnes._escalas("cb-por-defecto-60m-jpg") == (60.0, None)
    assert arnes._escalas("png-lineal") == arnes._escalas("cb-por-defecto-jpg") == (20.0, None)


def test_bateria_json_congelada_con_sus_hashes(tmp_path):
    caso = tmp_path / "casos" / "x" / "oficial-10m"
    caso.mkdir(parents=True)
    (caso / "caso.json").write_text("{}")
    b = {"congelada": "2026-10-15 13:00", "sitios": [],
         "casos": [{"id": "x/2026-07-24/oficial-10m", "sitio": "x", "tipo": "sequia", "fecha": "2026-07-24",
                    "formato": "oficial-10m", "carpeta": str(caso), "bandas": str(caso / "bandas.tif"),
                    "referencia": None, "tipo_referencia": "ninguna"}],
         "sha256": {str(caso / "caso.json"): arnes._sha256(caso / "caso.json")}}
    ruta = tmp_path / "prueba.json"
    ruta.write_text(json.dumps(b))
    specs = arnes.casos_de(str(ruta))
    assert [(s["bateria"], s["escala"], s["tipo"], s["referencia"]) for s in specs] == [
        ("prueba", 10.0, "sequia", None), ("prueba", None, "sequia", None)]
    (caso / "caso.json").write_text('{"cambiado": 1}')
    with pytest.raises(SystemExit, match="cambiaron"):
        arnes.casos_de(str(ruta))
    ruta.write_text(json.dumps({**b, "congelada": ""}))
    with pytest.raises(SystemExit, match="congelación"):
        arnes.casos_de(str(ruta))


def test_una_candidata_que_falla_no_tapa_a_las_demas():
    def rota(caso):
        raise RuntimeError("sin datos para este sitio")
    filas = arnes.medir_caso(CONTROL, {"rota": rota, "identidad": referencias.identidad})
    assert [f["candidata"] for f in filas if "error" in f] == ["rota"]
    assert sorted(f["modo"] for f in filas if f["candidata"] == "identidad") == ["sola", "sumada"]


def test_la_ruta_de_oficial_se_llama_oficial(tmp_path, monkeypatch):
    ruta = tmp_path / "casos.json"
    caso = {"id": "s/2026-07-26/oficial-10m", "sitio": "s", "tipo": "sequia", "fecha": "2026-07-26",
            "formato": "oficial-10m", "carpeta": str(tmp_path), "referencia": None}
    ruta.write_text(json.dumps({"congelada": "2026-10-15 13:00", "casos": [caso], "sha256": {}}))
    monkeypatch.setattr(arnes, "OFICIAL", ruta)
    assert {s["bateria"] for s in arnes.casos_de(str(ruta))} == {"oficial"}


def test_en_disco_calcula_una_vez_por_clave(tmp_path, monkeypatch):
    monkeypatch.setattr(arnes, "CACHE", tmp_path)
    llamadas = []

    def calcular():
        llamadas.append(1)
        return {"real": np.eye(3, dtype=bool)}
    for _ in range(2):
        z = arnes._en_disco("prueba", ["clave", 1], calcular)
        assert (z["real"] == np.eye(3, dtype=bool)).all()
    arnes._en_disco("prueba", ["otra", 1], calcular)
    assert len(llamadas) == 2
