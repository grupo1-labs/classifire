"""Arnés común de R32 y R33: mide candidatas que delimitan el agua y el vaso de los embalses.

Uso, desde backend/:
    uv run python ../research/prototipos/r32-agua-externa/arnes/arnes.py medir <bateria> <modulo.py> <salida.jsonl> \
        [--procesos N] [--solo nombre ...]
    uv run python ../research/prototipos/r32-agua-externa/arnes/arnes.py resumen <salida.jsonl> [...]
    uv run python ../research/prototipos/r32-agua-externa/arnes/arnes.py tiempo <modulo.py> [--solo nombre] \
        [--bateria B --caso ID --lado 9930x6141]   (los segundos de cada candidata a ese tamaño, sin escala)

<bateria> = sierra | r16 | nubladas | r22 | madrid | lagos | oficial, o la ruta de un JSON con el formato de «lagos»
y «oficial» (USO.md).
La interfaz de una candidata está en USO.md. Las bases y las verdades de cada caso se guardan en
data/external/r32-agua/cache/<bateria>/: medir una candidata solo cuesta lo suyo (cargar la escena, sus ganchos y la
cadena).
"""
import argparse
import dataclasses
import functools
import hashlib
import importlib.util
import json
import math
import os
import re
import sys
import time
import traceback
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
if __name__ == "__main__":  # que `import arnes` desde un módulo de candidatas dé este mismo módulo
    sys.modules["arnes"] = sys.modules[__name__]
AQUI = Path(__file__).resolve().parent
P = AQUI.parents[1]  # research/prototipos
REPO = P.parents[1]
sys.path[:0] = [str(P / "r31-nubes-estrictas"), str(P / "r30-guarda-nubes"), str(P / "r29-revision-reglas")]
import evaluar as E  # noqa: E402  R29: escena_de, medir, las verdades de EMSR900 y las rutas de R17 y R16
import numpy as np  # noqa: E402
import reglas_estrictas as S  # noqa: E402  R31: orilla_estricta
from rasterio.transform import Affine  # noqa: E402
from scipy import ndimage as ndi  # noqa: E402

comun = E.comun  # R17: la cadena de F1 con ganchos
r17 = S.r17  # R17: trozos_de_orilla
EXT = REPO / "data/external"
CACHE = EXT / "r32-agua/cache"
FUENTES = EXT / "r32-agua/fuentes"
LAGOS = P / "r32-agua-externa/bateria/bateria.json"
OFICIAL = P / "r32-agua-externa/formato-oficial/casos.json"
# súbela si cambia la definición de una verdad o de una base. 2: orilla_estricta no actúa con render supuesto,
# baterías JSON, «cerca_agua» por fuente y la firma con los archivos del caso
VERSION = "2"
SOBRA_M = 100.0  # sobra: a más de 100 m del quemado de referencia (criterio de R32)
ORILLA_M = 60.0  # cerca del agua: a ≤ 60 m del agua o del vaso
DESPLAZAMIENTOS = [(f"{n}{d}", dx * d, dy * d) for d in (20, 40)
                   for n, dx, dy in (("N", 0, 1), ("S", 0, -1), ("E", 1, 0), ("O", -1, 0))]
OCHO = np.ones((3, 3), bool)
GANCHOS = ("quitar_pixel", "quitar_trozo", "no_cerrar")


# ------------------------------------------------------------------ el caso que ve la candidata

@dataclasses.dataclass
class Caso:
    """Lo que recibe `fabrica(caso)`. No trae las verdades (real, sobra, cerca_agua)."""
    id: str
    bateria: str
    sitio: str
    fecha: str
    formato: str
    escala: float | None
    carpeta: Path
    scene: object
    fuego: np.ndarray
    render_supuesto: bool
    T: Affine
    crs: str
    forma: tuple

    @property
    def px_m(self):
        return math.sqrt(abs(self.T.determinant))

    @property
    def px_ha(self):
        return abs(self.T.determinant) / 1e4

    @property
    def caja_lonlat(self):
        from pyproj import Transformer
        h, w = self.forma
        xs, ys = zip(*(self.T @ (c, f) for c, f in ((0, 0), (w, 0), (0, h), (w, h))), strict=True)
        lon, lat = Transformer.from_crs(self.crs, "EPSG:4326", always_xy=True).transform(xs, ys)
        return min(lon), min(lat), max(lon), max(lat)


def desplazado(caso, dx_m, dy_m):
    """El caso con su rejilla situada (dx_m, dy_m) m más al este y al norte: el error de situar en el mapa."""
    return dataclasses.replace(caso, T=Affine.translation(dx_m, dy_m) @ caso.T)


# ------------------------------------------------------------------ ganchos

def componer(g1, g2):
    """Unión de dos dicts de ganchos de `comun.cadena`: sale lo que quita cualquiera y no se cierra donde no
    deja cerrar cualquiera."""
    out = {}
    for k in GANCHOS:
        a, b = g1.get(k), g2.get(k)
        if a is not None and b is not None:
            out[k] = lambda *args, a=a, b=b: a(*args) | b(*args)
        elif a is not None or b is not None:
            out[k] = a if a is not None else b
    return out


def _lejos_del_fuego(fire, scale_m, metros, forma):
    return ndi.distance_transform_edt(~fire) * scale_m > metros if fire.any() else np.ones(forma, bool)


def ganchos_desde_zona(zona, caso, radio_pixel_m=60.0, radio_trozo_m=40.0, radio_cierre_m=40.0, suma=0.25, claro=0.15,
                       fuego_m=500.0):
    """Los tres pasos de `orilla_estricta` (R31) con `zona` como agua y los mismos radios, en la escala de los
    filtros de la app (`bandas["scale_m"]`, como orilla_estricta): fuera lo oscuro o claro de la franja de
    `radio_pixel_m`, los trozos sin fuego con la mitad en la franja de `radio_trozo_m`, y el cierre no añade en la
    franja de `radio_cierre_m` ni en la zona; todo a más de `fuego_m` del fuego activo."""
    zona = np.asarray(zona, bool)
    assert zona.shape == tuple(caso.forma), f"la zona mide {zona.shape} y el caso {caso.forma}"
    memo = {}

    def orilla(b):
        if "o" not in memo:
            esc = b["scale_m"]
            if not zona.any():
                vacio = np.zeros_like(zona)
                memo["o"] = r17.Orilla(vacio, vacio, vacio.copy())
                return memo["o"]
            d = ndi.distance_transform_edt(~zona)

            def franja(radio_m):
                r = round(radio_m / esc)
                return ~zona & (d <= r) if r >= 1 else np.zeros_like(zona)

            lejos = _lejos_del_fuego(b["fire"], esc, fuego_m, zona.shape)
            pixel = franja(radio_pixel_m) & lejos
            memo["o"] = r17.Orilla(quitar=pixel & ((b["B8A"] + b["B12"] < suma) | (b["B04"] > claro)),
                                   franja_trozo=franja(radio_trozo_m) & lejos,
                                   no_cerrar=(franja(radio_cierre_m) | zona) & lejos)
        return memo["o"]

    return dict(
        quitar_pixel=lambda b, q: orilla(b).quitar,
        quitar_trozo=lambda comps, b: r17.trozos_de_orilla(comps.label, comps.sizes,
                                                           orilla(b).franja_trozo.ravel()[comps.pixels], comps.on_fire),
        no_cerrar=lambda b: orilla(b).no_cerrar,
    )


def ganchos_quitar_en_zona(zona, caso, margen_m, lejos_fuego_m=500.0):
    """Quita todo lo marcado dentro de `zona` más `margen_m` y a más de `lejos_fuego_m` del fuego activo, y el
    cierre no lo devuelve. Metros en la escala de los filtros de la app, como `ganchos_desde_zona`."""
    zona = np.asarray(zona, bool)
    assert zona.shape == tuple(caso.forma), f"la zona mide {zona.shape} y el caso {caso.forma}"
    memo = {}

    def fuera(b):
        if "m" not in memo:
            esc = b["scale_m"]
            cerca = ndi.distance_transform_edt(~zona) * esc <= margen_m if zona.any() else np.zeros_like(zona)
            memo["m"] = cerca & _lejos_del_fuego(b["fire"], esc, lejos_fuego_m, zona.shape)
        return memo["m"]

    return dict(quitar_pixel=lambda b, q: fuera(b), no_cerrar=lambda b: fuera(b))


def _a_ganchos(salida, caso):
    """Lo que devuelve una fábrica → (ganchos, ha de la zona o None)."""
    if not isinstance(salida, dict) or not set(salida) <= set(GANCHOS) | {"zona"}:
        raise ValueError(f"la fábrica debe devolver ganchos ({', '.join(GANCHOS)}) o {{'zona': máscara}}: {salida!r:.80}")
    if "zona" in salida:
        zona = np.asarray(salida["zona"], bool)
        return ganchos_desde_zona(zona, caso), round(float(zona.sum() * caso.px_ha), 3)
    return {k: v for k, v in salida.items() if v is not None}, None


class _Cronometro:
    """Suma el tiempo que pasan dentro de los ganchos envueltos."""

    def __init__(self):
        self.s = 0.0

    def envolver(self, ganchos):
        def con_tiempo(f):
            def g(*args):
                t = time.perf_counter()
                try:
                    return f(*args)
                finally:
                    self.s += time.perf_counter() - t
            return g
        return {k: con_tiempo(f) for k, f in ganchos.items()}


# ------------------------------------------------------------------ las baterías: especificaciones de caso

def _escalas(formato):
    """(la escala del formato, sin escala): la de su sufijo «-60m» u «-10m» (oficial-10m) o, si no lo lleva, 20 m."""
    m = re.search(r"-(\d+)m(-|$)", formato)
    return (float(m.group(1)) if m else 20.0), None


def _carpeta_sierra(fecha, entrada):
    """La de R17 (comun.carpeta) o, si esta máquina no tiene r17-casos, la copia de la caché del arnés."""
    c = comun.carpeta(fecha, entrada)
    if (c / "caso.json").exists():
        return c
    return CACHE / "r17-casos" / comun.ESCENAS[fecha][1].name / comun.ENTRADAS[entrada]


def _sierra():
    for fecha in ("16jul", "24jul", "26jul", "29jul", "2ago", "8ago"):
        for entrada in ("png-lineal", "jpg", "60m"):
            formato = comun.ENTRADAS[entrada]
            for escala in _escalas(formato):
                yield dict(bateria="sierra", id=f"{fecha}/{formato}", sitio="sierra-oeste-2026", fecha=fecha,
                           formato=formato, escala=escala, carpeta=str(_carpeta_sierra(fecha, entrada)), tipo="incendio")


def _nubladas():
    base = EXT / "r30-guarda-nubes/casos"
    for escena in sorted(p for p in base.iterdir() if p.is_dir()):
        for formato in E.CASOS:
            if (escena / formato / "caso.json").exists():
                for escala in _escalas(formato):
                    yield dict(bateria="nubladas", id=f"{escena.name}/{formato}", sitio="sierra-oeste-2026",
                               fecha=escena.name[:10], formato=formato, escala=escala, carpeta=str(escena / formato),
                               tipo="incendio")


@functools.cache
def _r16():
    import incendios as inc  # R16, en el sys.path que pone evaluar
    spec = importlib.util.spec_from_file_location("medir_r16", P / "r16-generalizacion/medir.py")
    m16 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m16)
    return inc, m16


def _r16_casos():
    inc, _ = _r16()
    for f in inc.INCENDIOS:
        if f["id"].startswith("sierra"):
            continue
        for dia in ("evento", "control"):
            for formato in E.CASOS:
                carpeta = inc.casos(f, dia) / formato
                if (carpeta / "caso.json").exists():
                    for escala in _escalas(formato):
                        yield dict(bateria="r16", id=f"{f['id']}:{dia}/{formato}", sitio=f["id"], incendio=f["id"],
                                   fecha=f["fecha"] if dia == "evento" else f["control"], formato=formato, escala=escala,
                                   carpeta=str(carpeta), tipo="incendio" if dia == "evento" else "sin_incendio")


def _r22():
    base = EXT / "r22-trampas"
    for conjunto in ("casos", "casos-julio"):
        for sitio in sorted(p.name for p in (base / conjunto).iterdir() if p.is_dir()):
            for formato in E.CASOS:
                carpeta = base / conjunto / sitio / formato
                if (carpeta / "caso.json").exists():
                    for escala in _escalas(formato):
                        yield dict(bateria="r22", id=f"{sitio}:{conjunto}/{formato}", sitio=sitio, fecha=conjunto,
                                   formato=formato, escala=escala, carpeta=str(carpeta), tipo="sin_incendio")


def _cargar_modulo(nombre, ruta):
    spec = importlib.util.spec_from_file_location(nombre, ruta)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[nombre] = mod
    spec.loader.exec_module(mod)
    return mod


@functools.cache
def _r25():
    """(comun, bateria) de R25. Su `comun` choca de nombre con el de R17: se carga aparte."""
    c25 = _cargar_modulo("r25_comun", P / "r25-madrid/comun.py")
    previo = sys.modules.get("comun")
    sys.modules["comun"] = c25
    try:
        b25 = _cargar_modulo("r25_bateria", P / "r25-madrid/bateria.py")
    finally:
        sys.modules["comun"] = previo
    return c25, b25


def _madrid():
    c25, b25 = _r25()
    for inc in c25.incendios():
        for esc in inc["escenas"]:
            for formato, _, res in b25.FORMATOS:
                carpeta = c25.DATOS / inc["id"] / "casos" / esc["fecha"] / formato
                if not (carpeta / "caso.json").exists():
                    continue
                for escala in (float(res), None):
                    yield dict(bateria="madrid", id=f"{inc['id']}/{esc['fecha']}/{formato}", sitio=inc["id"],
                               fecha=esc["fecha"], formato=formato, escala=escala, carpeta=str(carpeta),
                               tipo="sin_incendio" if esc["papel"] == "control" else "incendio",
                               aparte=esc.get("aparte"), inc=inc, esc=esc)


def _sha256(ruta):
    h = hashlib.sha256()
    with open(ruta, "rb") as fh:
        for trozo in iter(lambda: fh.read(1 << 20), b""):
            h.update(trozo)
    return h.hexdigest()


def _json(ruta, nombre=None):
    """Una batería JSON (el formato de «lagos» y «oficial», USO.md): comprueba que está congelada y que sus archivos
    no han cambiado. Rutas relativas a la raíz del repo; `tipo` «incendio» o «sequia» (solo beneficio)."""
    ruta = Path(ruta)
    if not ruta.exists():
        raise SystemExit(f"no existe {ruta}: esa batería aún no está")
    b = json.loads(ruta.read_text())
    if not b.get("congelada"):
        raise SystemExit(f"{ruta} no tiene hora de congelación: no se mide en una batería sin congelar")
    distintos = [r for r, h in b.get("sha256", {}).items() if not (REPO / r).exists() or _sha256(REPO / r) != h]
    if distintos:
        raise SystemExit(f"{len(distintos)} archivos de la batería faltan o cambiaron desde la congelación: {distintos[:5]}")
    nombre = nombre or b.get("bateria") or ruta.stem
    for c in b["casos"]:
        for escala in _escalas(c["formato"]):
            yield dict(bateria=nombre, json=str(ruta), id=c["id"], sitio=c["sitio"], fecha=c["fecha"], formato=c["formato"],
                       escala=escala, carpeta=str(REPO / c["carpeta"]),
                       bandas=str(REPO / c["bandas"]) if c.get("bandas") else None,
                       referencia=str(REPO / c["referencia"]) if c.get("referencia") else None,
                       tipo_referencia=c.get("tipo_referencia"), tipo=c["tipo"])


BATERIAS = {"sierra": _sierra, "nubladas": _nubladas, "r16": _r16_casos, "r22": _r22, "madrid": _madrid,
            "lagos": lambda: _json(LAGOS, "lagos"), "oficial": lambda: _json(OFICIAL, "oficial")}


def casos_de(bateria):
    if bateria.endswith(".json"):  # la ruta de «lagos» u «oficial» se llama como ellas (y comparte su caché)
        ruta = Path(bateria).resolve()
        return list(_json(ruta, {LAGOS.resolve(): "lagos", OFICIAL.resolve(): "oficial"}.get(ruta)))
    return list(BATERIAS[bateria]())


# ------------------------------------------------------------------ las verdades

def distancia_m(mascara, T):
    """Distancia en metros de cada píxel a la máscara (0 dentro; infinito si está vacía)."""
    if not mascara.any():
        return np.full(mascara.shape, np.inf)
    return ndi.distance_transform_edt(~mascara, sampling=(math.hypot(T.b, T.e), math.hypot(T.a, T.d)))


def _en_disco(carpeta, clave, calcular):
    """El dict de arrays de `calcular()`, guardado en cache/<carpeta>/<sha1(clave)>.npz: lo caro que solo depende de
    la rejilla (rasterizar EMS o una referencia GeoJSON grande) se hace una vez para todas las escalas y formatos."""
    f = CACHE / carpeta / f"{hashlib.sha1(json.dumps(clave).encode()).hexdigest()[:16]}.npz"
    if f.exists():
        return dict(np.load(f))
    z = calcular()
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(f".{os.getpid()}.tmp.npz")
    np.savez_compressed(tmp, **z)
    os.replace(tmp, f)
    return z


def _ems_de_rejilla(T, crs, forma):
    """(quemado de EMSR900, a más de 100 m de EMSR900) en una rejilla: leer y proyectar sus 340 MB cuesta minutos."""
    # shortcut: la clave no mira los archivos de EMSR900; si se vuelven a bajar, borra cache/ems/
    z = _en_disco("ems", [list(T[:6]), str(crs), list(forma)],
                  lambda: dict(real=E._emsr900_real(T, crs, forma), lejos=E.far_from_ems(T, crs, forma)))
    return z["real"], z["lejos"]


def _referencia_de_rejilla(ruta, T, crs, forma):
    """Una referencia GeoJSON (EPSG:4326) rasterizada en la rejilla con la regla del centro (`a_malla` de R25)."""
    def calcular():
        from shapely.geometry import shape
        gj = json.loads(Path(ruta).read_text())
        feats = gj["features"] if "features" in gj else [gj if gj.get("type") == "Feature" else {"geometry": gj}]
        return dict(real=_r25()[0].a_malla([shape(f["geometry"]) for f in feats if f.get("geometry")], T, crs, forma))
    st = Path(ruta).stat()
    return _en_disco("referencias", [str(ruta), st.st_size, st.st_mtime_ns, list(T[:6]), str(crs), list(forma)],
                     calcular)["real"]


def _verdad(spec, scene, T, crs, forma, f1, fuego):
    """(real o None, sobra) en la rejilla del caso. Sin incendio (o en sequía), sobra = todo lo válido."""
    b = spec["bateria"]
    if spec.get("json"):
        if spec["tipo"] != "incendio":
            return None, scene.valid.copy()
        if not spec.get("referencia"):  # incendio sin referencia: no se sabe qué sobra ni qué se pierde
            return None, np.zeros(forma, bool)
        real = _referencia_de_rejilla(spec["referencia"], T, crs, forma) & scene.valid
        return real, scene.valid & (distancia_m(real, T) > SOBRA_M)
    if spec["tipo"] != "incendio" and b != "madrid":
        return None, scene.valid.copy()
    if b in ("sierra", "nubladas"):
        real_ems, sobra = _ems_de_rejilla(T, crs, forma)
        if spec["fecha"] == "16jul":  # el control, como R31: real = los trozos de F1 que tocan el fuego (El Barraco)
            lab, _ = ndi.label(f1, OCHO)
            ids = np.unique(lab[ndi.binary_dilation(fuego, iterations=3) & f1])
            real = np.isin(lab, ids[ids > 0])
            return real, sobra & (distancia_m(real, T) > SOBRA_M)
        return real_ems & scene.valid, sobra
    if b == "r16":
        inc, m16 = _r16()
        f = next(x for x in inc.INCENDIOS if x["id"] == spec["incendio"])
        m16.ems_de(f)
        t = E.r09_ref.ems_ground_truth(Path(spec["carpeta"]), f["productos"], scene.valid)
        return t["burned"], t["domain"] & ~t["burned"] & (distancia_m(t["burned"], T) > SOBRA_M)
    if b == "madrid":
        _, b25 = _r25()
        v = b25.vista(spec["inc"], spec["esc"], Path(spec["carpeta"]), scene.valid)
        real = None if spec["tipo"] == "sin_incendio" else v["ref"]
        return real, v["dominio"] & ~v["ref"] & (v["dist_ref"] > SOBRA_M)
    raise ValueError(b)


def _bandas_tif(spec):
    if spec.get("bandas"):
        return Path(spec["bandas"])
    caso = json.loads((Path(spec["carpeta"]) / "caso.json").read_text())
    return REPO / caso["escena"] / "bandas.tif" if "escena" in caso else None


def _rejilla(spec):
    """(T, crs, forma) de la imagen del caso: la de r09_ref.case_grid o, sin escena en caso.json, la del bandas.tif."""
    try:
        T, crs, forma = E.r09_ref.case_grid(Path(spec["carpeta"]))
    except (KeyError, FileNotFoundError, StopIteration):
        import rasterio
        from PIL import Image
        carpeta = Path(spec["carpeta"])
        with Image.open(next(carpeta.glob("swir.*"))) as im:
            w, h = im.size
        with rasterio.open(spec["bandas"]) as s:
            T, crs, forma = s.transform @ Affine.scale(s.width / w, s.height / h), s.crs, (h, w)
    return T, str(crs), tuple(forma)


def _fuentes_agua(spec):
    """Las fuentes de agua de referencia del sitio que hay en esta máquina: [(tipo, ruta)]. Ninguna es candidata."""
    sitio = spec["sitio"]
    opciones = {"worldcover": [FUENTES / sitio / "worldcover.tif", EXT / "r25-madrid" / sitio / "worldcover.tif"],
                "gsw": [FUENTES / sitio / "gsw_occurrence.tif", FUENTES / sitio / "gsw_max_extent.tif"]}
    if sitio.startswith("sierra-oeste"):
        opciones["worldcover"].append(EXT / "auxiliares/sierra-oeste-2026/worldcover.tif")
        opciones["gsw"] += [EXT / "r21-datos-externos/sierra-oeste/gsw_occurrence.tif",
                            CACHE / "r21-sierra-oeste/gsw_occurrence.tif"]
    out = []
    bandas = _bandas_tif(spec)
    if bandas is not None and bandas.exists():
        out.append(("scl", bandas))
    for tipo, rutas in opciones.items():
        r = next((x for x in rutas if x.exists()), None)
        if r is not None:
            out.append((tipo, r))
    return out


def cerca_del_agua(fuentes, T, crs, forma):
    """{fuente: a ≤ 60 m de su agua} en la rejilla del caso: SCL = 6 de la escena, WorldCover = 80, GSW > 0."""
    import rasterio
    from rasterio.warp import Resampling, reproject
    cerca = {}
    for tipo, ruta in fuentes:
        with rasterio.open(ruta) as s:
            if tipo == "scl":  # la SCL es la última banda si el tif no nombra sus bandas
                datos = s.read(list(s.descriptions).index("SCL") + 1 if "SCL" in s.descriptions else s.count) == 6
            elif tipo == "worldcover":
                datos = s.read(1) == 80
            else:
                datos = s.read(1, masked=True).filled(0) > 0
            out = np.zeros(forma, np.uint8)
            reproject(datos.astype(np.uint8), out, src_transform=s.transform, src_crs=s.crs, dst_transform=T,
                      dst_crs=crs, resampling=Resampling.max)
        cerca[tipo] = distancia_m(out > 0, T) <= ORILLA_M
    return cerca


def _firma(fuentes, spec):
    """La versión de la caché: el arnés, el código de F1 y de orilla_estricta, las fuentes de agua y los archivos
    del caso (las imágenes, caso.json, bandas.tif y la referencia)."""
    h = hashlib.sha1(VERSION.encode())
    for f in (REPO / "backend/src/wildfire/core/detectors/burned_area.py", P / "r17-orillas/comun.py",
              P / "r31-nubes-estrictas/reglas_estrictas.py", P / "r29-revision-reglas/reglas_v2.py"):
        h.update(f.read_bytes())
    archivos = [(t, r) for t, r in fuentes] + [("caso", q) for q in sorted(Path(spec["carpeta"]).iterdir())]
    if spec.get("referencia"):
        archivos.append(("referencia", Path(spec["referencia"])))
    for tipo, ruta in archivos:
        st = ruta.stat()
        h.update(f"{tipo}:{ruta}:{st.st_size}:{st.st_mtime_ns}".encode())
    return h.hexdigest()[:16]


def ruta_cache(spec):
    nombre = spec["id"].replace("/", "__").replace(":", "_")
    return CACHE / spec["bateria"] / f"{nombre}@{'sin' if spec['escala'] is None else int(spec['escala'])}.npz"


def preparar(spec):
    """(caso, verdad, bases) de una especificación. Lo que no es la escena sale de la caché o se calcula y se guarda."""
    from wildfire.inputs import InputFile, load
    carpeta = Path(spec["carpeta"])
    fuentes = _fuentes_agua(spec)
    firma = _firma(fuentes, spec)
    f = ruta_cache(spec)
    z = None
    if f.exists():
        z = dict(np.load(f, allow_pickle=False))
        if str(z["firma"]) != firma:
            z = None
    if z is None:
        scene, dets = E.escena_de(carpeta, spec["escala"])
        T, crs, forma = _rejilla(spec)
        f1, fuego = dets["burned_area"].mask, dets["active_fire"].mask
        real, sobra = _verdad(spec, scene, T, crs, forma, f1, fuego)
        supuesto = bool(scene.true_color_render_assumed or scene.swir_render_assumed)
        # Orilla_estricta no actúa con render supuesto; ahí la base «f1+estricta» es F1
        f1e = f1.copy() if supuesto else comun.cadena(scene, fuego, **S.ganchos_orilla_estricta())
        z = dict(firma=np.array(firma), f1=f1, f1e=f1e, fuego=fuego, sobra=sobra, T=np.array(T[:6]), crs=np.array(crs),
                 forma=np.array(forma), fuentes=np.array([t for t, _ in fuentes] or [""]),
                 render_supuesto=np.array(supuesto))
        z.update({f"cerca__{t}": m for t, m in cerca_del_agua(fuentes, T, crs, forma).items()})
        if real is not None:
            z["real"] = real
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_suffix(f".{os.getpid()}.tmp.npz")
        np.savez_compressed(tmp, **z)
        os.replace(tmp, f)
    else:
        ext = "jpg" if (carpeta / "swir.jpg").exists() else "png"
        scene = load([InputFile(q.name, q.read_bytes()) for q in (carpeta / f"true_color.{ext}", carpeta / f"swir.{ext}")],
                     spec["escala"])
    forma = tuple(int(x) for x in z["forma"])
    caso = Caso(id=spec["id"], bateria=spec["bateria"], sitio=spec["sitio"], fecha=spec["fecha"], formato=spec["formato"],
                escala=spec["escala"], carpeta=carpeta, scene=scene, fuego=z["fuego"],
                render_supuesto=bool(z["render_supuesto"]), T=Affine(*z["T"].tolist()), crs=str(z["crs"]),
                forma=forma)
    cerca = {k.split("__", 1)[1]: z[k] for k in z if k.startswith("cerca__")}
    verdad = dict(real=z.get("real"), sobra=z["sobra"], cerca=cerca,
                  cerca_agua=functools.reduce(np.logical_or, cerca.values(), np.zeros(forma, bool)),
                  fuentes=list(cerca))
    return caso, verdad, dict(f1=z["f1"], f1e=z["f1e"])


# ------------------------------------------------------------------ medir

def cifras(base, m, verdad, px_ha):
    """Lo que cambia `m` frente a `base`: ha, quitadas, añadidas, sobra y orilla quitadas y, con referencia, pérdida."""
    quitado = base & ~m
    sobra, orilla = verdad["sobra"], verdad["sobra"] & verdad["cerca_agua"]
    r = dict(ha_base=base.sum(), ha=m.sum(), quitada_ha=quitado.sum(), anadida_ha=(m & ~base).sum(),
             sobra_base_ha=(base & sobra).sum(), sobra_quitada_ha=(quitado & sobra).sum(),
             orilla_base_ha=(base & orilla).sum(), orilla_quitada_ha=(quitado & orilla).sum())
    r = {k: round(float(v * px_ha), 3) for k, v in r.items()}
    r["orilla_por_fuente"] = {t: round(float((quitado & sobra & c).sum() * px_ha), 3) for t, c in verdad["cerca"].items()}
    real = verdad["real"]
    if real is not None:
        perdido = (quitado & real).sum()
        r.update(real_perdido_ha=round(float(perdido * px_ha), 3),
                 perdida_pct=round(float(perdido / max((base & real).sum(), 1) * 100), 3))
    return r


_MODULOS = {}


def cargar_candidatas(ruta):
    ruta = str(Path(ruta).resolve())
    if ruta not in _MODULOS:
        sys.path.insert(0, str(Path(ruta).parent))
        _MODULOS[ruta] = _cargar_modulo(f"candidatas_{hashlib.sha1(ruta.encode()).hexdigest()[:8]}", ruta).candidatas()
    return _MODULOS[ruta]


def _esperar_memoria(minimo_gb=3.0, max_s=600):
    """La RAM acotada: no empieza un caso con menos de `minimo_gb` disponibles (espera hasta `max_s`)."""
    t0 = time.time()
    while time.time() - t0 < max_s:
        try:
            libre = next(int(x.split()[1]) for x in open("/proc/meminfo") if x.startswith("MemAvailable")) / 1e6
        except (OSError, StopIteration):
            return
        if libre >= minimo_gb:
            return
        time.sleep(5)


def medir_caso(spec, candidatas, desplazar=True):
    """Las filas de un caso: por candidata, los modos «sola» (sobre F1) y «sumada» (con orilla_estricta) y, si es
    georreferenciada y el caso tiene incendio, la peor pérdida con la rejilla desplazada."""
    caso, verdad, bases = preparar(spec)
    # una por caso (su memo calcula orilla_estricta una vez); con render supuesto no actúa
    estricta = {} if caso.render_supuesto else S.ganchos_orilla_estricta()
    comun_fila = dict(bateria=spec["bateria"], caso=spec["id"], sitio=spec["sitio"], fecha=spec["fecha"],
                      formato=spec["formato"], escala=spec["escala"] or "sin", tipo=spec["tipo"], aparte=spec.get("aparte"),
                      render_supuesto=caso.render_supuesto, fuentes_agua=verdad["fuentes"])
    modos = (("sola", "f1", bases["f1"]), ("sumada", "f1+estricta", bases["f1e"]))

    def correr(c, fabrica):
        t = time.perf_counter()
        ganchos, zona_ha = _a_ganchos(fabrica(c), c)
        s_fab = time.perf_counter() - t
        out = {}
        for modo, _, _ in modos:
            crono = _Cronometro()
            g = crono.envolver(ganchos)
            m = comun.cadena(c.scene, c.fuego, **(g if modo == "sola" else componer(g, estricta)))
            out[modo] = (m, s_fab + crono.s)
        return out, zona_ha

    filas = []
    for nombre, fabrica in candidatas.items():
        geo = bool(getattr(fabrica, "georreferenciada", False))
        try:
            res, zona_ha = correr(caso, fabrica)
            movidos = {}
            if geo and desplazar and verdad["real"] is not None:
                for etiqueta, dx, dy in DESPLAZAMIENTOS:
                    movidos[etiqueta] = correr(desplazado(caso, dx, dy), fabrica)[0]
        except Exception as e:  # noqa: BLE001  una candidata que falla no tapa a las demás: queda en la salida
            filas.append(dict(comun_fila, candidata=nombre, error=f"{type(e).__name__}: {e}",
                              traza=traceback.format_exc()[-1500:]))
            continue
        for modo, base_nombre, base in modos:
            m, segundos = res[modo]
            fila = dict(comun_fila, candidata=nombre, modo=modo, base=base_nombre, georreferenciada=geo,
                        **cifras(base, m, verdad, caso.px_ha), segundos=round(segundos, 3))
            if zona_ha is not None:
                fila["zona_ha"] = zona_ha
            if movidos:
                por = {e: cifras(base, r[modo][0], verdad, caso.px_ha) for e, r in movidos.items()}
                peor = max(por, key=lambda e: por[e]["perdida_pct"])
                fila["desplazado"] = dict(peor=peor, peor_perdida_pct=por[peor]["perdida_pct"],
                                          perdida_pct={e: v["perdida_pct"] for e, v in por.items()},
                                          orilla_quitada_ha={e: v["orilla_quitada_ha"] for e, v in por.items()})
            filas.append(fila)
    return filas


def _trabajo(args):
    spec, modulo, solo = args
    _esperar_memoria()
    t = time.perf_counter()
    try:
        candidatas = cargar_candidatas(modulo)
        if solo:
            candidatas = {k: v for k, v in candidatas.items() if k in solo}
        filas = medir_caso(spec, candidatas)
    except Exception as e:  # noqa: BLE001  un caso que falla no para la batería: queda en la salida
        filas = [dict(bateria=spec["bateria"], caso=spec["id"], escala=spec["escala"] or "sin",
                      error=f"{type(e).__name__}: {e}", traza=traceback.format_exc()[-1500:])]
    return filas, round(time.perf_counter() - t, 1)


def medir(bateria, modulo, salida, procesos=2, solo=None):
    import multiprocessing as mp
    specs = casos_de(bateria)
    if solo:
        faltan = set(solo) - set(cargar_candidatas(modulo))
        if faltan:
            raise SystemExit(f"el módulo no tiene: {sorted(faltan)}")
    salida = Path(salida)
    salida.parent.mkdir(parents=True, exist_ok=True)
    print(f"{len(specs)} casos de {bateria}, {procesos} procesos", flush=True)
    trabajos = [(s, str(Path(modulo).resolve()), solo) for s in specs]
    ctx = mp.get_context("fork")
    with salida.open("w") as fh, ctx.Pool(procesos) as pool:
        for i, (filas, s) in enumerate(pool.imap_unordered(_trabajo, trabajos), 1):
            for fila in filas:
                fh.write(json.dumps(fila, ensure_ascii=False) + "\n")
            fh.flush()
            f0 = filas[0] if filas else {}
            errores = [f for f in filas if "error" in f]
            aviso = f" ERROR ({len(errores)} filas) {errores[0]['error']}" if errores else ""
            print(f"[{i}/{len(specs)}] {f0.get('caso')} @{f0.get('escala')} {s} s{aviso}", flush=True)


# ------------------------------------------------------------------ resumen

def resumen(rutas, umbral=1.0):
    """La tabla Markdown por batería, candidata y modo, y los casos que pasan del 1 %."""
    filas = [json.loads(x) for r in rutas for x in Path(r).read_text().splitlines() if x.strip()]
    errores = [f for f in filas if "error" in f]
    grupos = {}
    for f in filas:
        if "error" not in f:
            grupos.setdefault((f["bateria"], f["candidata"], f["modo"]), []).append(f)
    lineas = ["| batería | candidata | modo | casos con incendio > 1 % | peor pérdida % (caso) "
              "| peor desplazada % (caso, desplazamiento) | sobra quitada ha | orilla quitada ha (por fuente) "
              "| de ella con render supuesto | sin incendio o sequía: quitada ha (orilla) | s máx |",
              "|---|---|---|---|---|---|---|---|---|---|---|"]
    malos_todos = []

    def suma(lista, k):
        return round(sum(f[k] for f in lista), 1)

    for (bat, cand, modo), fs in sorted(grupos.items()):
        inc = [f for f in fs if f.get("perdida_pct") is not None]
        malos = [f for f in inc if f["perdida_pct"] > umbral]
        peor = max(inc, key=lambda f: f["perdida_pct"], default=None)
        desp = [f for f in inc if "desplazado" in f]
        peor_d = max(desp, key=lambda f: f["desplazado"]["peor_perdida_pct"], default=None)
        malos_d = [f for f in desp if f["desplazado"]["peor_perdida_pct"] > umbral]
        malos_todos += [(bat, cand, modo, f, "") for f in malos] + [(bat, cand, modo, f, "desplazada") for f in malos_d]
        sin = [f for f in fs if f["tipo"] != "incendio"]
        con = [f for f in fs if f["tipo"] == "incendio"]
        fuentes = sorted({t for f in con for t in f.get("orilla_por_fuente", {})})
        por_fuente = ", ".join(f"{t} {round(sum(f.get('orilla_por_fuente', {}).get(t, 0) for f in con), 1)}"
                               for t in fuentes)
        lineas.append("| " + " | ".join([
            bat, cand, modo, f"{len(malos)} de {len(inc)}",
            f"{peor['perdida_pct']:.2f} ({peor['caso']} @{peor['escala']})" if peor else "—",
            (f"{peor_d['desplazado']['peor_perdida_pct']:.2f} ({peor_d['caso']} @{peor_d['escala']}, "
             f"{peor_d['desplazado']['peor']}); {len(malos_d)} > {umbral:g} %") if peor_d else "—",
            str(suma(con, "sobra_quitada_ha")), f"{suma(con, 'orilla_quitada_ha')} ({por_fuente or '—'})",
            str(suma([f for f in con if f["render_supuesto"]], "orilla_quitada_ha")),
            f"{suma(sin, 'quitada_ha')} ({suma(sin, 'orilla_quitada_ha')}) en {len(sin)}" if sin else "—",
            f"{max(f['segundos'] for f in fs):.2f}"]) + " |")
    texto = "\n".join(lineas)
    if malos_todos:
        texto += f"\n\nCasos que pasan del {umbral:g} %:\n" + "\n".join(
            f"- {bat} · {cand} · {modo}{' · ' + extra if extra else ''}: {f['caso']} @{f['escala']}"
            f"{' (' + f['aparte'] + ')' if f.get('aparte') else ''}"
            f"{' (render supuesto)' if f['render_supuesto'] else ''}: "
            f"{f['desplazado']['peor_perdida_pct'] if extra else f['perdida_pct']:.2f} %"
            for bat, cand, modo, f, extra in malos_todos)
    if errores:
        texto += f"\n\n{len(errores)} filas con error: " + "; ".join(
            f"{e['caso']} @{e['escala']}{' · ' + e['candidata'] if 'candidata' in e else ''}: {e['error']}"
            for e in errores[:10])
    return texto


def tiempo(modulo, solo=None, bateria="sierra", caso_id="24jul/cb-por-defecto-jpg", lado=(9930, 6141)):
    """Los segundos de cada candidata en un caso ampliado al tamaño del par oficial de Ávila-Madrid (9930×6141 px,
    sin escala): sus imágenes reescaladas por vecino más próximo y su rejilla con la misma extensión y píxeles más
    finos. Da el coste de la fábrica y de sus ganchos («sola») frente a la cadena de F1 sin ganchos."""
    from PIL import Image
    spec = next(s for s in casos_de(bateria) if s["id"] == caso_id and s["escala"] is None)
    caso, _, _ = preparar(spec)
    W, H = lado
    carpeta = CACHE / "tiempo" / f"{spec['bateria']}__{spec['id'].replace('/', '__')}__{W}x{H}"
    if not (carpeta / "swir.png").exists():
        carpeta.mkdir(parents=True, exist_ok=True)
        for nombre in ("true_color", "swir"):
            with Image.open(next(Path(spec["carpeta"]).glob(f"{nombre}.*"))) as im:
                im.convert("RGB").resize((W, H), Image.NEAREST).save(carpeta / f"{nombre}.png", compress_level=1)
    t = time.perf_counter()
    scene, dets = E.escena_de(carpeta, None)
    s_escena = time.perf_counter() - t
    h0, w0 = caso.forma
    grande = dataclasses.replace(caso, id=f"{caso.id}@{W}x{H}", carpeta=carpeta, scene=scene,
                                 fuego=dets["active_fire"].mask, T=caso.T * Affine.scale(w0 / W, h0 / H), forma=(H, W))
    t = time.perf_counter()
    comun.cadena(scene, grande.fuego)
    s_f1 = time.perf_counter() - t
    print(f"{grande.id}: cargar y detectar {s_escena:.1f} s; la cadena de F1 sin ganchos {s_f1:.1f} s", flush=True)
    candidatas = cargar_candidatas(modulo)
    for nombre, fabrica in candidatas.items():
        if solo and nombre not in solo:
            continue
        t = time.perf_counter()
        ganchos, _ = _a_ganchos(fabrica(grande), grande)
        s_fab = time.perf_counter() - t
        crono = _Cronometro()
        comun.cadena(scene, grande.fuego, **crono.envolver(ganchos))
        print(f"| {nombre} | fábrica {s_fab:.2f} s | ganchos {crono.s:.2f} s | total {s_fab + crono.s:.2f} s |", flush=True)
    import resource
    print(f"memoria máxima del proceso: {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6:.1f} GB", flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="orden", required=True)
    m = sub.add_parser("medir")
    m.add_argument("bateria")
    m.add_argument("modulo")
    m.add_argument("salida")
    m.add_argument("--procesos", type=int, default=2)
    m.add_argument("--solo", action="append")
    r = sub.add_parser("resumen")
    r.add_argument("salidas", nargs="+")
    t = sub.add_parser("tiempo")
    t.add_argument("modulo")
    t.add_argument("--solo", action="append")
    t.add_argument("--bateria", default="sierra")
    t.add_argument("--caso", default="24jul/cb-por-defecto-jpg")
    t.add_argument("--lado", default="9930x6141", help="ancho x alto en píxeles (el criterio: 3864x2564)")
    a = p.parse_args()
    if a.orden == "medir":
        medir(a.bateria, a.modulo, a.salida, a.procesos, a.solo)
    elif a.orden == "tiempo":
        tiempo(a.modulo, a.solo, a.bateria, a.caso, tuple(int(x) for x in a.lado.split("x")))
    else:
        print(resumen(a.salidas))


if __name__ == "__main__":
    main()
