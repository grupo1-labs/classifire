"""Pruebas del hook pre-push con un remoto bare y un clon de verdad.

El clon usa este scripts/hooks/pre-push (core.hooksPath) y un Makefile falso cuyos objetivos dejan una marca en la
salida: así se ve cuáles ha ejecutado el hook. Con FAIL en el entorno, fallan.

    uv run --no-project --with pytest pytest -q scripts/test_pre_push.py
"""

import os
import re
import subprocess
from pathlib import Path

import pytest

HOOKS = Path(__file__).resolve().parent / "hooks"
MAKEFILE = ("test: test-backend test-frontend test-scripts\n"
            "test-backend test-frontend test-scripts test-scripts-backend:\n"
            '\t@echo "make $@ falso: GIT_DIR=[$$GIT_DIR]"; [ -z "$$FAIL" ]\n')

# Los objetivos que pasa el hook, de menos a más.
NOTHING = ()
BASE = ("test-backend", "test-frontend")
BACKEND = (*BASE, "test-scripts-backend")
ALL = ("test-backend", "test-frontend", "test-scripts")     # make test entero
SAYS = {NOTHING: "solo documentación", BASE: "me salto las pruebas de scripts/",
        BACKEND: "paso solo las que usan el backend", ALL: "make test (para saltarlo"}


def ran(out):
    """Los objetivos del Makefile falso que ha ejecutado el hook, en orden."""
    return tuple(re.findall(r"make (\S+) falso", out))


class Repo:
    """Un remoto bare con lo mínimo de la aplicación (Makefile, backend/ y frontend/) y el clon de Ana."""

    def __init__(self, tmp):
        gitconfig = tmp / "gitconfig"
        gitconfig.write_text("[init]\n\tdefaultBranch = main\n"
                             "[user]\n\tname = Ana\n\temail = ana@example.com\n")
        # Sin las GIT_* del entorno: si las pruebas corren dentro de un hook, apuntan al repo de verdad.
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_") and k != "FAIL"}
        self.env |= {"GIT_CONFIG_GLOBAL": str(gitconfig), "GIT_CONFIG_NOSYSTEM": "1"}
        self.remote, self.clone = tmp / "remote.git", tmp / "ana"
        self.git(tmp, "init", "-q", "--bare", str(self.remote))
        self.git(tmp, "clone", "-q", str(self.remote), str(self.clone))
        self.commit({"Makefile": MAKEFILE, "backend/app.py": "def analyze():\n    pass\n",
                     "frontend/app.ts": "export {};\n", "docs/guia.md": "# Guía\n"})
        self.git(self.clone, "push", "-q", "--no-verify", "origin", "HEAD:main")
        self.git(self.clone, "config", "core.hooksPath", str(HOOKS))

    def git(self, cwd, *args, check=True, env=None):
        res = subprocess.run(["git", *args], cwd=cwd, env=env or self.env, capture_output=True, text=True)
        if check and res.returncode != 0:
            raise AssertionError(f"git {' '.join(args)} falló:\n{res.stdout}\n{res.stderr}")
        return res

    def commit(self, files, cwd=None):
        cwd = cwd or self.clone
        for path, text in files.items():
            (cwd / path).parent.mkdir(parents=True, exist_ok=True)
            (cwd / path).write_text(text, encoding="utf-8")
        self.git(cwd, "add", ".")
        self.git(cwd, "commit", "-q", "-m", "cambio")

    def change(self, *paths):
        """Un commit que cambia esas rutas. El Makefile sigue siendo el falso, con una línea más."""
        self.commit({path: MAKEFILE + "# cambio\n" if path == "Makefile" else "cambio\n" for path in paths})

    def push(self, *refspecs, cwd=None, fail=False):
        """git push de `refspecs` (o HEAD a main): si llegó al remoto y lo que dijeron git y el hook. Con `fail`,
        los objetivos del Makefile falso fallan."""
        env = self.env | {"FAIL": "1"} if fail else None
        res = self.git(cwd or self.clone, "push", "origin", *(refspecs or ["HEAD:main"]), check=False, env=env)
        return res.returncode == 0, res.stdout + res.stderr


@pytest.fixture
def repo(tmp_path):
    return Repo(tmp_path)


@pytest.mark.parametrize(("paths", "targets"), [
    # Solo documentación o pitch/: nada. Ni make test ni la CI miran pitch/.
    (["docs/adr/0001-una-sola-herramienta.md"], NOTHING),
    (["docs/diagramas/1-reto.png"], NOTHING),
    (["docs/diseño de la demo.md"], NOTHING),
    (["research/prototipos/frente.py"], NOTHING),
    (["README.md"], NOTHING),
    (["pitch/README.md"], NOTHING),
    (["pitch/src/App.tsx"], NOTHING),
    # frontend/: ninguna prueba de scripts/ lo lee.
    (["frontend/app.ts"], BASE),
    (["frontend/README.md", "docs/guia.md"], BASE),
    # backend/: las pruebas de scripts/test_preflight.py lo ejecutan de verdad.
    (["backend/app.py"], BACKEND),
    (["backend/README.md", "frontend/app.ts", "docs/guia.md", "pitch/README.md"], BACKEND),
    # Lo que leen las pruebas de scripts/, y lo demás que no es documentación: make test entero.
    (["scripts/preflight.py"], ALL),
    (["scripts/notas.md"], ALL),
    ([".gitignore"], ALL),
    (["backend/app.py", "scripts/notas.md"], ALL),
    (["frontend/app.ts", "Makefile"], ALL),
    (["pyproject.toml"], ALL),
    ([".github/workflows/checks.yml"], ALL),
])
def test_cada_push_pasa_las_pruebas_que_puede_cambiar_y_lo_dice(repo, paths, targets):
    repo.change(*paths)
    landed, out = repo.push()
    assert landed, out
    assert ran(out) == targets
    assert SAYS[targets] in out


def test_el_makefile_falso_tiene_los_objetivos_del_de_verdad():
    """Si el Makefile de verdad cambia lo que pasa `make test` o pierde un objetivo que pide el hook, las pruebas de
    arriba ya no dicen lo que hace el hook de verdad."""
    makefile = (HOOKS.parents[1] / "Makefile").read_text(encoding="utf-8")
    assert tuple(re.search(r"^test:([^#\n]*)", makefile, re.M)[1].split()) == ALL
    for target in {*ALL, *BACKEND}:
        assert re.search(rf"^{target}:", makefile, re.M), target


@pytest.mark.parametrize("path", ["scripts/preflight.py", "backend/app.py", "frontend/app.ts"])
def test_si_una_prueba_falla_el_push_se_corta(repo, path):
    repo.change(path)
    landed, out = repo.push(fail=True)
    assert not landed, out
    assert "ha fallado" in out


def test_mira_todos_los_commits_que_se_suben_no_solo_el_ultimo(repo):
    repo.change("backend/app.py")
    repo.change("docs/guia.md")
    landed, out = repo.push()
    assert landed, out
    assert ran(out) == BACKEND


def test_mover_codigo_a_docs_cuenta_como_codigo(repo):
    repo.git(repo.clone, "mv", "backend/app.py", "docs/app.py")
    repo.git(repo.clone, "commit", "-q", "-m", "mueve el código a docs/")
    landed, out = repo.push()
    assert landed, out
    assert ran(out) == BACKEND


@pytest.mark.parametrize(("path", "targets"), [("docs/guia.md", NOTHING), ("backend/app.py", BACKEND)])
def test_una_rama_nueva_se_compara_con_origin_main(repo, path, targets):
    repo.change(path)
    landed, out = repo.push("HEAD:refs/heads/nueva")
    assert landed, out
    assert ran(out) == targets


def test_una_rama_nueva_no_cuenta_el_codigo_que_main_recibio_despues(repo):
    repo.git(repo.clone, "branch", "nueva")
    repo.change("backend/app.py")
    repo.git(repo.clone, "push", "-q", "--no-verify", "origin", "HEAD:main")   # main avanza con código
    repo.git(repo.clone, "switch", "-q", "nueva")
    repo.change("docs/guia.md")
    landed, out = repo.push("HEAD:refs/heads/nueva")
    assert landed, out
    assert ran(out) == NOTHING


def test_un_push_forzado_mira_lo_que_cambia_en_el_remoto(repo):
    repo.change("backend/app.py")
    repo.git(repo.clone, "push", "-q", "--no-verify", "origin", "HEAD:main")
    repo.git(repo.clone, "reset", "-q", "--hard", "HEAD~1")     # el push forzado quita ese código del remoto
    repo.change("docs/guia.md")
    landed, out = repo.push("+HEAD:main")
    assert landed, out
    assert ran(out) == BACKEND


@pytest.mark.parametrize(("code_in", "targets"), [(None, NOTHING), ("main", BACKEND), ("nueva", BACKEND)])
def test_un_push_de_varias_ramas_mira_todas(repo, code_in, targets):
    repo.git(repo.clone, "branch", "nueva")
    for branch in ("main", "nueva"):
        repo.git(repo.clone, "switch", "-q", branch)
        repo.change("backend/app.py" if branch == code_in else f"docs/{branch}.md")
    landed, out = repo.push("main", "nueva")        # git da una línea por rama, main primero
    assert landed, out
    assert ran(out) == targets


def test_si_no_se_puede_calcular_lo_que_se_sube_ejecuta_make_test(repo):
    repo.git(repo.clone, "update-ref", "-d", "refs/remotes/origin/main")   # una rama nueva sin origin/main
    repo.change("docs/guia.md")
    landed, out = repo.push("HEAD:refs/heads/nueva")
    assert landed, out
    assert ran(out) == ALL
    assert "no puedo calcular" in out and "fatal" not in out     # lo dice el hook, sin el error de git


def test_si_no_hay_nada_que_subir_no_ejecuta_make_test(repo):
    landed, out = repo.push()          # todo al día: git no le pasa ninguna línea al hook
    assert landed, out
    assert ran(out) == NOTHING
    assert "pre-push:" not in out      # y no dice «solo documentación»: no se sube nada


def test_make_test_no_hereda_el_git_dir_de_un_worktree(repo, tmp_path):
    worktree = tmp_path / "worktree"
    repo.git(repo.clone, "worktree", "add", "-q", "-b", "otra", str(worktree))
    repo.commit({"backend/app.py": "def analyze():\n    return 1\n"}, cwd=worktree)
    landed, out = repo.push(cwd=worktree)
    assert landed, out
    assert "make test-backend falso: GIT_DIR=[]" in out
