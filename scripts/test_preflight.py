"""Pruebas de scripts/preflight.py con una carpeta de prueba: un clon de verdad con su remoto bare y lo
mínimo de cada pieza. El backend es un proyecto de uv sin dependencias; la web y la presentación, un package.json
con un paquete npm de mentira. Lo compilado, los datos y los resultados precalculados son archivos pequeños.

A una carpeta le falta cada pieza y el chequeo da su rojo con el comando que la arregla; la completa da verde.
El tiempo y los FPS no se prueban, se miden: el chequeo corre con --sin-medir. De la fila del tiempo se prueba qué
par mide y con qué opciones, con imágenes pequeñas y una pasada.

    uv run --no-project --with pytest pytest -q scripts/test_preflight.py
"""

import json
import os
import random
import re
import struct
import subprocess
import sys
import time
import zlib
from pathlib import Path

import pytest

SCRIPT = Path(__file__).with_name("preflight.py")
BACKEND = SCRIPT.parents[1] / "backend"
sys.path.insert(0, str(SCRIPT.parent))
import preflight  # noqa: E402

FILES = {
    ".gitignore": "data/external/\n.venv/\nnode_modules/\ndist/\n",
    "backend/pyproject.toml": (
        '[project]\nname = "wildfire"\nversion = "0.1.0"\nrequires-python = ">=3.11"\n\n'
        '[build-system]\nrequires = ["uv_build"]\nbuild-backend = "uv_build"\n'
    ),
    "backend/src/wildfire/__init__.py": "",
    "backend/src/wildfire/cli.py": 'sub.add_parser("library", help="prepara la biblioteca de referencia")\n',
    "backend/src/wildfire/registration/library.toml": '[[scene]]\nscene = "sierra-oeste-2026/2026-07-16_S2A"\n',
    "frontend/package.json": json.dumps({"name": "web", "dependencies": {"pmtiles": "^4.0.0"}}),
    "frontend/index.html": "<!doctype html>\n",
    "frontend/src/main.ts": "export {}\n",
    "frontend/src/map/terrain.ts": "export {}\n",
    "frontend/public/results/index.json": json.dumps({"results": [{"slug": "caso", "path": "caso/analysis.json"}]}),
    "frontend/public/results/caso/analysis.json": "{}",
    "pitch/package.json": json.dumps({"name": "pitch", "dependencies": {"three": "^0.186.0"}}),
    "pitch/index.html": "<!doctype html>\n",
    "pitch/src/main.tsx": "export {}\n",
}
BASEMAP = "data/external/fondo/pnoa.pmtiles"
RELIEF = "data/external/relieve/relieve.pmtiles"
LIBRARY_SCENE = "data/external/reference_library/sierra-oeste-2026_2026-07-16_S2A.npz"
# Una línea de la tabla («  ✗ Qué  detalle») y, debajo, la de su arreglo («      → comando»).
ROW = re.compile(r"^  ([✓✗!]) (.+?)  +(.*)$")
FIX = re.compile(r"^ +→ (.+)$")


def write(root, files):
    for path, text in files.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text, encoding="utf-8")


class Folder:
    """La carpeta de prueba: un remoto bare con el repo mínimo y el clon de Ana, completo (`complete`)."""

    def __init__(self, tmp):
        self.tmp = tmp
        gitconfig = tmp / "gitconfig"
        gitconfig.write_text("[init]\n\tdefaultBranch = main\n[user]\n\tname = Ana\n\temail = ana@example.com\n")
        # Sin las GIT_* del entorno (dentro de un hook apuntan al repo de verdad) ni el VIRTUAL_ENV de uv run.
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_") and k != "VIRTUAL_ENV"}
        self.env |= {"GIT_CONFIG_GLOBAL": str(gitconfig), "GIT_CONFIG_NOSYSTEM": "1", "TMPDIR": str(tmp)}
        self.remote, self.root = tmp / "remote.git", tmp / "ana"
        self.git(tmp, "init", "-q", "--bare", str(self.remote))
        self.git(tmp, "clone", "-q", str(self.remote), str(self.root))
        write(self.root, FILES | {"scripts/preflight.py": SCRIPT.read_text(encoding="utf-8")})
        # Precalculado con el código del backend de la carpeta, como lo deja `make precompute`.
        write(self.root, {"frontend/public/results/caso/code_version.txt": preflight.code_version(self.root)})
        self.run(self.root / "backend", "uv", "lock", "--offline", "--quiet")
        self.commit("el repo mínimo")
        self.git(self.root, "push", "-q", "origin", "HEAD:main")

    def run(self, cwd, *cmd):
        res = subprocess.run(cmd, cwd=cwd, env=self.env, capture_output=True, text=True)
        if res.returncode != 0:
            raise AssertionError(f"{' '.join(cmd)} falló:\n{res.stdout}\n{res.stderr}")
        return res.stdout

    def git(self, cwd, *args):
        return self.run(cwd, "git", *args)

    def commit(self, message, cwd=None):
        self.git(cwd or self.root, "add", "-A")
        self.git(cwd or self.root, "commit", "-q", "-m", message)

    def complete(self):
        """Instala, compila y baja lo que no va en git, como `make setup` y los comandos de §4."""
        self.run(self.root / "backend", "uv", "sync", "--offline", "--quiet")
        write(self.root, {
            "frontend/node_modules/pmtiles/package.json": json.dumps({"name": "pmtiles", "version": "4.3.0"}),
            "pitch/node_modules/three/package.json": json.dumps({"name": "three", "version": "0.186.1"}),
        })
        write(self.root, {"frontend/dist/index.html": "<!doctype html>", "pitch/dist/index.html": "<!doctype html>"})
        write(self.root, {BASEMAP: "PMTiles", RELIEF: "PMTiles", LIBRARY_SCENE: "npz"})
        return self

    def touch(self, path, seconds_later):
        """Cambia la hora de un archivo a dentro de unos segundos: como si se hubiera cambiado después de compilar."""
        when = time.time() + seconds_later
        os.utime(self.root / path, (when, when))

    def push(self, files, message, cwd=None):
        write(cwd or self.root, files)
        self.commit(message, cwd)
        self.git(cwd or self.root, "push", "-q", "origin", "HEAD:main")

    def other_clone(self):
        """El clon de Beto, que sube a la vez que Ana."""
        other = self.tmp / "beto"
        self.git(self.tmp, "clone", "-q", str(self.remote), str(other))
        return other

    def preflight(self):
        """El chequeo sin medir: su código de salida, sus filas {qué: (estado, detalle, arreglo)} y la salida."""
        res = subprocess.run(
            [sys.executable, str(self.root / "scripts" / "preflight.py"), "--sin-medir"],
            cwd=self.root, env=self.env, capture_output=True, text=True, timeout=120,
        )
        rows, name = {}, None
        for line in res.stdout.splitlines():
            if m := ROW.match(line):
                name = m[2]
                rows[name] = (m[1], m[3], "")
            elif (m := FIX.match(line)) and name:
                rows[name] = (*rows[name][:2], m[1])
        return Result(self.root, res.returncode, rows, res.stdout + res.stderr)


class Result:
    def __init__(self, root, code, rows, out):
        self.root, self.code, self.rows, self.out = root, code, rows, out

    def reds(self):
        return [name for name, (status, _, _) in self.rows.items() if status == "✗"]


@pytest.fixture(scope="module")
def complete(tmp_path_factory):
    """Completa y congelada: la app es la de final-1. Después solo han entrado el guion y un precálculo nuevo, que
    no cambian la app, y la web y la presentación se han vuelto a compilar."""
    folder = Folder(tmp_path_factory.mktemp("completa")).complete()
    folder.git(folder.root, "tag", "final-1")
    folder.git(folder.root, "push", "-q", "origin", "final-1")
    folder.push({"docs/guion.md": "# Guion\n", "frontend/public/results/caso/analysis.json": '{"de": "nuevo"}'},
                "el guion y el precálculo")
    for dist in ("frontend/dist/index.html", "pitch/dist/index.html"):
        folder.touch(dist, 60)
    return folder.preflight()


@pytest.fixture(scope="module")
def bare(tmp_path_factory):
    """Recién clonada y sin red: no tiene nada de lo que no va en git."""
    folder = Folder(tmp_path_factory.mktemp("vacia"))
    folder.git(folder.root, "remote", "set-url", "origin", str(folder.tmp / "no-existe.git"))
    return folder.preflight()


@pytest.fixture(scope="module")
def old(tmp_path_factory):
    """Vieja: lo compilado es de antes del último cambio de la web y de los resultados, y los resultados, de
    antes del último cambio del backend. La app aún no usa el fondo de mapa, el relieve ni la biblioteca de
    referencia, que tampoco están, y data/reto/ ya tiene las imágenes oficiales, pero no su par-oficial.json. Además, no tiene la
    congelación: Beto ha subido final-1 sobre un commit que Ana no ha bajado."""
    folder = Folder(tmp_path_factory.mktemp("vieja")).complete()
    (folder.root / "frontend/src/map/terrain.ts").unlink()  # sin la vista 3D
    folder.push({"frontend/package.json": json.dumps({"name": "web"}), "backend/src/wildfire/cli.py": "",
                 "data/reto/madrid-avila/true_color.png": "png", "data/reto/swir.png": "png"},
                "sin biblioteca y con el par oficial")
    beto = folder.other_clone()
    folder.push({"docs/guion.md": "# Guion\n"}, "el guion", cwd=beto)
    folder.git(beto, "tag", "final-1")
    folder.git(beto, "push", "-q", "origin", "final-1")
    for path in (BASEMAP, RELIEF, LIBRARY_SCENE):
        (folder.root / path).unlink()
    folder.touch("frontend/public/results/index.json", 60)
    folder.touch("frontend/src/main.ts", 120)
    return folder.preflight()


@pytest.fixture(scope="module")
def changed(tmp_path_factory):
    """Con cambios: tras final-1, Beto ha subido un commit; Ana tiene uno sin subir que cambia la app y borra el
    índice de los resultados precalculados, y un archivo sin commit."""
    folder = Folder(tmp_path_factory.mktemp("con-cambios")).complete()
    folder.git(folder.root, "tag", "final-1")
    folder.git(folder.root, "push", "-q", "origin", "final-1")
    folder.push({"docs/guion.md": "# Guion\n"}, "el guion", cwd=folder.other_clone())
    write(folder.root, {"backend/src/wildfire/cli.py": "# la CLI\n"})
    (folder.root / "frontend/public/results/index.json").unlink()
    folder.commit("cambia la app y borra el índice")
    write(folder.root, {"frontend/src/main.ts": "export const x = 1\n"})
    return folder.preflight()


@pytest.fixture(scope="module")
def off_main(tmp_path_factory):
    """Fuera de main: tras final-1, Ana está en la rama post-freeze con un cambio de la app sin subir."""
    folder = Folder(tmp_path_factory.mktemp("post-freeze")).complete()
    folder.git(folder.root, "tag", "final-1")
    folder.git(folder.root, "push", "-q", "origin", "final-1")
    folder.git(folder.root, "switch", "-q", "-c", "post-freeze")
    write(folder.root, {"frontend/src/main.ts": "export const x = 1\n"})
    folder.commit("cambia la app")
    return folder.preflight()


def test_una_carpeta_completa_da_verde(complete):
    assert complete.code == 0 and complete.rows and not complete.reds(), complete.out
    status, detail, _ = complete.rows["Commit"]
    assert status == "✓" and "«el guion y el precálculo»" in detail, complete.out
    assert complete.rows["origin/main"][:2] == ("✓", "al día"), complete.out
    # un precálculo después de la congelación no cambia la app
    assert complete.rows["Congelación"][:2] == ("✓", "la app es la de final-1"), complete.out
    assert complete.rows["Resultados precalculados"][0] == "✓", complete.out
    assert complete.rows["Caché de la API"][0] == "✓", complete.out


def test_el_informe_se_guarda_fuera_de_git(complete):
    report = Path(re.search(r"Informe en (\S+)", complete.out)[1])
    assert report.exists() and not report.is_relative_to(complete.root), complete.out
    assert "| ✓ | Commit |" in report.read_text(encoding="utf-8")


@pytest.mark.parametrize(("name", "fix"), [
    ("Dependencias del backend", "cd backend && uv sync --locked"),
    ("Dependencias de la web", "cd frontend && npm ci"),
    ("Dependencias de la presentación", "cd pitch && npm ci"),
    ("Web compilada", "cd frontend && npm run build"),
    ("Presentación compilada", "cd pitch && npm run build"),
    ("Fondo de mapa", "uv run scripts/descargar_fondo.py"),
    ("Relieve", "uv run scripts/descargar_relieve.py"),
    ("Biblioteca de referencia", "cd backend && uv run wildfire library prepare"),
])
def test_a_una_carpeta_le_falta_cada_pieza_y_sale_su_rojo_con_el_comando_que_la_arregla(bare, name, fix):
    assert bare.rows[name][0] == "✗" and bare.rows[name][2] == fix, bare.out


def test_sin_red_compara_con_el_ultimo_origin_main_que_se_bajo(bare):
    status, detail, _ = bare.rows["origin/main"]
    assert status == "!" and detail.startswith("al día (sin red"), bare.out


def test_antes_de_la_congelacion_la_etiqueta_es_un_aviso(bare):
    assert bare.rows["Congelación"][0] == "!", bare.out


@pytest.mark.parametrize(("name", "folder", "newest"), [
    ("Web compilada", "frontend", "frontend/src/main.ts"),
    # la presentación lee los resultados precalculados de la web (alias @results)
    ("Presentación compilada", "pitch", "frontend/public/results/index.json"),
])
def test_lo_compilado_antes_del_ultimo_cambio_sale_en_rojo(old, name, folder, newest):
    assert old.rows[name] == ("✗", f"es anterior a {newest}", f"cd {folder} && npm run build"), old.out


@pytest.mark.parametrize("name", ["Fondo de mapa", "Relieve", "Biblioteca de referencia"])
def test_si_la_app_aun_no_usa_un_dato_que_falta_es_un_aviso(old, name):
    assert old.rows[name][0] == "!", old.out


def test_los_resultados_precalculados_con_otro_codigo_salen_en_rojo(old):
    status, detail, fix = old.rows["Resultados precalculados"]
    assert status == "✗" and detail == "caso: no está hecho con este código" and fix == "make precompute", old.out


def test_sin_resultados_precalculados_sale_en_rojo(changed):
    assert changed.rows["Resultados precalculados"] == ("✗", "no hay ninguno", "make precompute"), changed.out


def test_si_este_commit_no_tiene_la_ultima_etiqueta_sale_en_rojo(old):
    assert old.rows["Congelación"] == (
        "✗", "este commit no tiene final-1", "git pull --rebase --autostash origin main",
    ), old.out


def backend_python(code, *args):
    """La salida de un fragmento de Python en el entorno del backend de verdad, como lo lanza el chequeo."""
    status, out, err = preflight.run(["uv", "run", "--no-sync", "--offline", "python", "-c", code, *args], BACKEND)
    assert status == 0, err
    return out


def test_la_version_del_codigo_es_la_del_backend():
    """El chequeo calcula sin importar el backend la versión con que compara los resultados precalculados:
    tiene que ser la de `wildfire.pipeline.CODE_VERSION`."""
    out = backend_python("from wildfire.pipeline import CODE_VERSION; print(CODE_VERSION)")
    assert out.strip() == preflight.code_version(SCRIPT.parents[1])


def test_el_tiempo_se_mide_con_el_caso_que_se_precalcula():
    """El chequeo no importa el backend: copia la carpeta y la escala del caso del 24 jul, el primero de
    `PREPARED_CASES` en wildfire.cli. Si la CLI cambia de caso o de escala, esta prueba lo dice."""
    out = backend_python("from wildfire.cli import PREPARED_CASES, REPO_ROOT; case = PREPARED_CASES[0]; "
                         "print(case.folder.relative_to(REPO_ROOT).as_posix(), case.scale_m)")
    assert out.split() == [preflight.CASE, str(float(preflight.SCALE_M))]


def test_un_precalculo_despues_de_compilar_deja_la_web_por_compilar(tmp_path):
    """La web compilada sirve el plan B desde dist/results, la copia de public/results que hizo el build (api-3
    de la revisión del repo): si se vuelve a precalcular después, sale en rojo hasta volver a compilarla."""
    write(tmp_path, {"frontend/src/main.ts": "", "frontend/dist/index.html": "",
                     "frontend/public/results/index.json": "{}"})
    later = time.time() + 60
    os.utime(tmp_path / "frontend/public/results/index.json", (later, later))
    rows = {row.name: (row.status, row.detail, row.fix) for row in preflight.build_rows(tmp_path)}
    assert rows["Web compilada"] == (
        "✗", "es anterior a frontend/public/results/index.json", "`cd frontend && npm run build`",
    ), rows


def test_una_linea_base_de_f1_despues_de_compilar_deja_la_presentacion_por_compilar(tmp_path):
    """La diapositiva de resultados saca su porcentaje de la línea base del escenario 1 (alias @baselines), y la
    presentación compilada la lleva dentro: si se vuelve a medir después, sale en rojo hasta volver a compilarla."""
    write(tmp_path, {"pitch/src/main.tsx": "", "pitch/dist/index.html": "", "backend/tests/baselines/f1.json": "{}"})
    later = time.time() + 60
    os.utime(tmp_path / "backend/tests/baselines/f1.json", (later, later))
    rows = {row.name: (row.status, row.detail, row.fix) for row in preflight.build_rows(tmp_path)}
    assert rows["Presentación compilada"] == (
        "✗", "es anterior a backend/tests/baselines/f1.json", "`cd pitch && npm run build`",
    ), rows


def test_la_cache_de_la_api_avisa_de_los_analisis_que_serviria(tmp_path):
    """Si a la API le llega un par que ya analizó, devuelve lo guardado en backend/results en ~0,3 s y con los
    tiempos de entonces (punto 4 de la revisión del repo). Lo que hizo otro código no cuenta: la API no lo sirve."""
    write(tmp_path, {"backend/src/wildfire/cli.py": ""})
    (row,) = preflight.cache_rows(tmp_path)
    assert row.status == "✓" and row.name == "Caché de la API", row
    write(tmp_path, {
        "backend/results/a/analysis.json": "{}", "backend/results/a/code_version.txt": preflight.code_version(tmp_path),
        "backend/results/b/analysis.json": "{}", "backend/results/b/code_version.txt": "otro código",
    })
    (row,) = preflight.cache_rows(tmp_path)
    assert row.status == "!" and row.detail.startswith("1 análisis de este código en backend/results"), row


# El vector que comparten el backend y la web (backend/tests/cli/test_precompute.py y
# frontend/src/data/analysisId.test.ts): estos dos archivos, con estas opciones, tienen esta huella.
TC, SWIR = "2026-07-24_Sentinel-2_L2A_True_color.png", "2026-07-24_Sentinel-2_L2A_SWIR.png"
OFFICIAL_FILES = {TC: b"abc", SWIR: b"defg"}
OFFICIAL_OPTIONS = {"true_color": TC, "swir": SWIR, "scale_m": 20, "main_fire_only": False,
                    "external_sources": ["all"], "date": "2026-07-24"}
OFFICIAL_ID = "bb8f831177ee0078"


def official_row(root, indexed=(OFFICIAL_ID,), options=OFFICIAL_OPTIONS):
    """La fila «Pares oficiales» de una carpeta con el backend de verdad, los pares oficiales de prueba en
    data/reto/ y el índice de la galería: el 24 jul, con una huella de otra versión de Pillow (api-5), y cada par
    oficial marcado, con su huella de `indexed` (None: el índice no lo tiene). `options` es el objeto de un par
    o la lista de los pares, cada uno en su subcarpeta."""
    (root / "backend").symlink_to(BACKEND)
    pairs = options if isinstance(options, list) else [options]
    for pair in pairs:  # los dos archivos de prueba, en la carpeta de su True Color
        folder = root / "data/reto" / Path(pair["true_color"]).parent
        folder.mkdir(parents=True, exist_ok=True)
        for name, data in OFFICIAL_FILES.items():
            (folder / name).write_bytes(data)
    entries = [{"slug": slug, "id": id_, "official": True, "path": f"{slug}/analysis.json"}
               for slug, id_ in zip([p.get("slug", "par-oficial") for p in pairs], indexed) if id_]
    entries.append({"slug": "sierra-oeste-2026-07-24", "id": "0123456789abcdef", "official": False,
                    "path": "sierra-oeste-2026-07-24/analysis.json"})
    write(root, {"data/reto/par-oficial.json": json.dumps(options),
                 "frontend/public/results/index.json": json.dumps({"results": entries})})
    (row,) = (row for row in preflight.precomputed_rows(root) if row.name == "Pares oficiales")
    return row


# Los tres del 15 oct, cada uno en su carpeta: los mismos dos archivos y las mismas opciones, así que tienen la
# misma huella.
THREE = [OFFICIAL_OPTIONS | {"slug": slug, "true_color": f"{slug}/{TC}", "swir": f"{slug}/{SWIR}"}
         for slug in ("avila-madrid", "niebla", "la-mierla")]


def test_si_la_huella_del_par_oficial_es_la_del_indice_el_plan_b_lo_encuentra(tmp_path):
    """La huella sale del backend con las opciones de par-oficial.json, y solo se compara la del par oficial: la
    del 24 jul cambia con la versión de Pillow (api-5)."""
    row = official_row(tmp_path)
    assert (row.status, row.detail) == ("✓", "1 par oficial en el índice con su huella: el plan B lo encuentra"), row


def test_si_cada_par_oficial_esta_en_el_indice_con_su_huella_el_plan_b_los_encuentra(tmp_path):
    row = official_row(tmp_path, indexed=(OFFICIAL_ID,) * 3, options=THREE)
    assert (row.status, row.detail) == (
        "✓", "3 pares oficiales en el índice con su huella: el plan B los encuentra"), row


def test_si_la_huella_de_un_par_oficial_no_es_la_del_indice_el_plan_b_no_lo_encontraria(tmp_path):
    """Lo que pasa si se cambia par-oficial.json, o las imágenes, y no se vuelve a precalcular."""
    row = official_row(tmp_path, indexed=(OFFICIAL_ID, "805e7418a6596111", OFFICIAL_ID), options=THREE)
    assert row.status == "✗" and row.fix == "`make precompute`", row
    assert row.detail == (f"niebla: su huella es {OFFICIAL_ID} y la del índice, 805e7418a6596111: "
                          "el plan B no lo encontraría"), row


def test_si_el_indice_no_tiene_un_par_oficial_el_plan_b_no_lo_encontraria(tmp_path):
    """Lo que pasa si se añade un par a par-oficial.json y no se precalcula."""
    row = official_row(tmp_path, indexed=(OFFICIAL_ID, OFFICIAL_ID, None), options=THREE)
    assert (row.status, row.detail, row.fix) == (
        "✗", "el índice no tiene la-mierla: el plan B no lo encontraría", "`make precompute`"), row


def test_si_el_indice_no_tiene_los_pares_oficiales_en_su_orden_la_raiz_abriria_otro(tmp_path):
    """Lo que pasa si se cambia el orden de par-oficial.json (p. ej., otro principal) y no se vuelve a precalcular:
    la raíz de la URL pública abre el primer par oficial del índice."""
    official_row(tmp_path, indexed=(OFFICIAL_ID,) * 3, options=THREE)
    write(tmp_path, {"data/reto/par-oficial.json": json.dumps([THREE[1], THREE[0], THREE[2]])})
    (row,) = (row for row in preflight.precomputed_rows(tmp_path) if row.name == "Pares oficiales")
    assert row.status == "✗" and row.fix == "`make precompute`", row
    assert row.detail == ("el índice los tiene en otro orden (avila-madrid, niebla, la-mierla) que par-oficial.json "
                          "(niebla, avila-madrid, la-mierla): la raíz de la URL pública abre el primero"), row


@pytest.mark.parametrize(("options", "said"), [
    (OFFICIAL_OPTIONS | {"escala": 20}, "no conozco escala"),  # el motivo de wildfire precompute, en una línea
    (OFFICIAL_OPTIONS | {"swir": "SWIR.png"}, "falta SWIR.png"),
    ([OFFICIAL_OPTIONS, OFFICIAL_OPTIONS | {"escala": 20}], "par 2: no conozco escala"),
])
def test_un_par_oficial_mal_escrito_sale_en_rojo_con_el_motivo(tmp_path, options, said):
    row = official_row(tmp_path, options=options)
    assert row.status == "✗" and row.detail.startswith("no se puede leer: ") and said in row.detail, row
    assert row.fix == "revisa `data/reto/par-oficial.json` y sus imágenes (`data/reto/LEEME.md`)", row


def png(width, height, seed):
    """Un PNG RGB de 8 bits con ruido (de 1 a 254), con la biblioteca estándar: las pruebas de scripts/ no tienen
    Pillow."""
    noise = random.Random(seed)
    raw = b"".join(b"\0" + bytes(1 + b % 254 for b in noise.randbytes(width * 3)) for _ in range(height))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def png_pair(root, options):
    """Un par oficial pequeño de PNG de verdad en data/reto/, con esas opciones y el backend de verdad."""
    (root / "backend").symlink_to(BACKEND)
    write(root, {"data/reto/par-oficial.json": json.dumps(options)})
    (root / "data/reto" / TC).write_bytes(png(40, 30, seed=1))
    (root / "data/reto" / SWIR).write_bytes(png(40, 30, seed=2))


@pytest.mark.parametrize(("options", "what"), [
    (OFFICIAL_OPTIONS, "par-oficial (20 m/px): "),
    # las de por defecto, o en null: sin --scale-m ni --date, con --main-fire-only y --external none
    ({"true_color": TC, "swir": SWIR, "scale_m": None, "main_fire_only": True, "external_sources": [], "date": None},
     "par-oficial (sin escala): "),
    # de los tres, el principal: el primero (ADR 0007)
    ([OFFICIAL_OPTIONS | {"slug": "avila-madrid"}, OFFICIAL_OPTIONS | {"slug": "niebla", "scale_m": 10}],
     "avila-madrid (20 m/px): "),
])
def test_el_tiempo_se_mide_con_el_par_oficial_y_sus_opciones(tmp_path, monkeypatch, options, what):
    """La fila sale en verde solo si lo que mide la CLI tiene la huella del par oficial con sus opciones. Una
    pasada: el tiempo no se prueba, se mide."""
    monkeypatch.setattr(preflight, "RUNS", 1)
    png_pair(tmp_path, options)
    (row,) = preflight.timing_rows(tmp_path)
    assert row.status == "✓" and row.detail.startswith(what), row


def test_si_la_cli_no_recibe_una_opcion_del_par_oficial_el_tiempo_sale_en_rojo(tmp_path, monkeypatch):
    """La guarda de lo medido: si el chequeo no pasa a `wildfire analyze` una opción de par-oficial.json (p. ej.,
    una que admita algún día), la CLI mide otro análisis, y la fila lo dice en vez de dar su tiempo."""
    monkeypatch.setattr(preflight, "RUNS", 1)
    flags = preflight.analyze_options
    monkeypatch.setattr(preflight, "analyze_options", lambda options: flags(options | {"date": None}))
    png_pair(tmp_path, OFFICIAL_OPTIONS)
    (row,) = preflight.timing_rows(tmp_path)
    assert row.status == "✗" and row.detail.startswith("no se ha medido el par oficial con sus opciones: "), row


# Un par oficial de bandas en bruto (escenario 3; la CLI y el precálculo lo admiten desde 80c780b): dos GeoTIFF uint16
# con CRS y la descripción de cada banda, como en backend/tests/inputs/test_bands.py, precalculado como lo deja
# `make precompute`. Lo escribe el backend, que tiene rasterio.
BAND_PAIR = """
import json, sys
from pathlib import Path
import numpy as np
from rasterio.io import MemoryFile
from rasterio.transform import Affine
from wildfire.cli import official_cases, precompute_case
root = Path(sys.argv[1])
reto, results = root / "data/reto", root / "frontend/public/results"
results.mkdir(parents=True)
rng = np.random.default_rng(0)
for name, bands in (("TC.tif", ("B02", "B03", "B04")), ("SWIR.tif", ("B8A", "B12"))):
    with MemoryFile() as memory:
        with memory.open(driver="GTiff", width=40, height=30, count=len(bands), dtype="uint16", nodata=0,
                         crs="EPSG:32630", transform=Affine(20, 0, 333900, 0, -20, 4496200)) as tif:
            tif.write(np.round(rng.uniform(0.01, 0.6, (len(bands), 30, 40)) * 10000).astype(np.uint16))
            tif.descriptions = bands
        (reto / name).write_bytes(memory.read())
entry = precompute_case(official_cases(reto)[0], results)
(results / "index.json").write_text(json.dumps({"results": [entry]}))
"""


def test_un_par_de_bandas_en_bruto_se_mide_bien_pero_el_formulario_no_lo_encuentra(tmp_path, monkeypatch):
    """Con bandas en bruto, `wildfire analyze` y `make precompute` guardan otra huella que la del formulario, que
    solo sabe calcular la de un par. Recién precalculado, el plan B no lo encuentra y `make precompute` no lo
    arregla. El tiempo sí es el del par oficial con sus opciones."""
    monkeypatch.setattr(preflight, "RUNS", 1)
    (tmp_path / "backend").symlink_to(BACKEND)
    write(tmp_path, {"data/reto/par-oficial.json": json.dumps(
        {"true_color": "TC.tif", "swir": "SWIR.tif", "scale_m": 20, "main_fire_only": False, "date": "2026-07-24"})})
    backend_python(BAND_PAIR, str(tmp_path))
    rows = {row.name: row for row in [*preflight.precomputed_rows(tmp_path), *preflight.timing_rows(tmp_path)]}
    official = rows["Pares oficiales"]
    assert official.status == "✗" and official.detail.endswith("el plan B no lo encontraría"), official
    assert "make precompute" not in official.fix and "?resultado=par-oficial" in official.fix, official
    assert rows["Tiempo del análisis"].status == "✓", rows["Tiempo del análisis"]


def test_si_no_se_puede_leer_el_par_oficial_su_tiempo_sale_en_rojo_con_el_motivo(tmp_path):
    official_row(tmp_path, options=OFFICIAL_OPTIONS | {"escala": 20})
    (row,) = preflight.timing_rows(tmp_path)
    assert row.status == "✗" and row.detail.startswith("no se puede leer el par oficial: "), row
    assert "no conozco escala" in row.detail and "data/reto/LEEME.md" in row.fix, row


def test_sin_par_oficial_en_data_reto_es_un_aviso(complete):
    assert complete.rows["Pares oficiales"] == (
        "!", "aún no hay pares oficiales en data/reto/ (data/reto/LEEME.md)", ""), complete.out


def test_las_imagenes_oficiales_sin_par_oficial_json_salen_en_rojo(old):
    """Sin su archivo de opciones, el precálculo no incluye los pares oficiales, también si van en subcarpetas."""
    assert old.rows["Pares oficiales"] == (
        "✗", "data/reto/ tiene 2 imágenes, pero no par-oficial.json: el plan B no las encontraría",
        "escribe data/reto/par-oficial.json (data/reto/LEEME.md) y make precompute",
    ), old.out


@pytest.mark.parametrize("folder", ["bare", "old", "changed", "off_main"])
def test_cada_rojo_trae_el_comando_que_lo_arregla_y_el_chequeo_falla(folder, request):
    result = request.getfixturevalue(folder)
    assert result.code == 1 and result.reds(), result.out
    assert [name for name in result.reds() if not result.rows[name][2]] == [], result.out


def test_sin_origin_main_sale_en_rojo_con_el_comando_que_lo_baja(tmp_path):
    folder = Folder(tmp_path)
    folder.git(folder.root, "remote", "set-url", "origin", str(tmp_path / "no-existe.git"))
    folder.git(folder.root, "update-ref", "-d", "refs/remotes/origin/main")
    result = folder.preflight()
    assert result.rows["origin/main"] == ("✗", "no hay origin/main", "git fetch origin"), result.out


def test_los_cambios_sin_commit_salen_en_rojo(changed):
    status, detail, fix = changed.rows["Commit"]
    assert status == "✗" and detail.endswith("con 1 archivo cambiado sin commit"), changed.out
    assert "git stash push -u" in fix, changed.out


def test_lo_que_va_por_detras_o_sin_subir_sale_en_rojo(changed):
    assert changed.rows["origin/main"] == (
        "✗", "1 commit por detrás y 1 sin subir",
        "git pull --rebase --autostash origin main && git push origin HEAD:main",
    ), changed.out


def test_si_la_app_cambia_tras_la_etiqueta_sale_en_rojo(changed):
    status, detail, fix = changed.rows["Congelación"]
    # el índice borrado no cuenta: los resultados precalculados no son la app
    assert status == "✗", changed.out
    assert detail == "la app ha cambiado desde final-1: 1 archivo de backend/ o frontend/", changed.out
    # el orden: lo demás en verde, la etiqueta nueva y el chequeo otra vez, ya en verde entero
    assert fix == ("con lo demás en verde: "
                   "git tag final-2 && git push origin final-2, y otra vez make preflight"), changed.out


def test_fuera_de_main_pide_volver_a_main_y_no_propone_subir_ni_etiquetar(off_main):
    assert off_main.rows["Rama"] == (
        "✗", "post-freeze: la final va en main", "git switch main && git pull --rebase --autostash origin main",
    ), off_main.out
    assert "origin/main" not in off_main.rows and "Congelación" not in off_main.rows, off_main.out
    assert "push origin HEAD:main" not in off_main.out and "git tag" not in off_main.out, off_main.out


def test_sin_el_caso_del_24_jul_el_tiempo_sale_en_rojo_con_el_comando_que_lo_genera(tmp_path):
    (row,) = preflight.timing_rows(tmp_path)
    assert row.status == "✗" and row.name == "Tiempo del análisis", row
    assert row.fix.startswith("`uv run scripts/generar_casos.py "), row


def pitch_rows(tmp_path, stdout="", stderr="", code=0):
    """Las filas de la presentación con un pitch/scripts/fps.mjs de mentira que escribe esas salidas: cómo se
    reparte su resumen sin abrir Chrome. Las filas, como {qué: (estado, detalle, arreglo)}."""
    script = tmp_path / "pitch/scripts/fps.mjs"
    script.parent.mkdir(parents=True)
    script.write_text(f"console.log({json.dumps(stdout)})\nconsole.error({json.dumps(stderr)})\nprocess.exit({code})\n")
    return {row.name: (row.status, row.detail, row.fix) for row in preflight.pitch_rows(tmp_path)}


def summary(software=False, slides=(("portada", 59.6),), problems=()):
    """Un resumen como el de `fps.mjs --json`."""
    return json.dumps({
        "renderer": "ANGLE (Google, Vulkan (SwiftShader Device))" if software else "ANGLE (AMD, Radeon Vega 10)",
        "software": software, "size": "1920x1080", "canvas": "1920x1080",
        "slides": [{"id": id, "fps": fps, "worstMs": 1000 / fps} for id, fps in slides], "problems": list(problems),
    })


def test_si_chrome_pinta_por_software_la_grafica_sale_en_rojo_y_los_fps_no_valen(tmp_path):
    rows = pitch_rows(tmp_path, summary(software=True, slides=[("portada", 12)]), code=1)
    assert rows["Gráfica"][0] == "✗" and "chrome://gpu" in rows["Gráfica"][2], rows
    assert rows["FPS · portada"][0] == "!" and "no vale" in rows["FPS · portada"][1], rows


def test_una_diapositiva_por_debajo_de_30_fps_o_un_error_de_la_consola_salen_en_rojo(tmp_path):
    problems = ["warning: un aviso", "error: petición fuera de local: https://example.com/x.png"]
    rows = pitch_rows(tmp_path, summary(slides=[("portada", 59.6), ("incendio", 9.4)], problems=problems), code=1)
    assert rows["Gráfica"][0] == "✓" and rows["FPS · portada"][0] == "✓", rows
    assert rows["FPS · incendio"][:2] == ("✗", "9 fps, el peor fotograma 106 ms") and rows["FPS · incendio"][2], rows
    assert rows["Consola y red"][:2] == ("✗", problems[1]) and rows["Consola y red"][2], rows


def test_si_no_puede_recorrer_la_presentacion_dice_por_que(tmp_path):
    rows = pitch_rows(tmp_path, stderr="No hay presentación compilada: npm run build", code=2)
    assert rows == {"Presentación": (
        "✗", "no se ha podido recorrer: No hay presentación compilada: npm run build",
        "`cd pitch && node scripts/fps.mjs`",
    )}


PITCH = SCRIPT.parents[1] / "pitch"


@pytest.mark.skipif(not (PITCH / "node_modules/playwright-core").exists() or not (PITCH / "dist/index.html").exists(),
                    reason="hace falta la presentación instalada y compilada")
def test_si_chrome_no_arranca_fps_dice_por_que(monkeypatch):
    """El fps.mjs de verdad, con un Chrome que no arranca: sale con 2 y su motivo, no con la traza de Node."""
    monkeypatch.setenv("CHROME", "/bin/false")
    (row,) = preflight.pitch_rows(SCRIPT.parents[1])
    assert row.status == "✗" and row.detail.startswith("no se ha podido recorrer: browserType.launch"), row
