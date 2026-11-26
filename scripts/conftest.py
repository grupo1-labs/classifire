"""Las pruebas de scripts/ montan sus propios repos de git. Si heredasen GIT_DIR y compañía (de un `git rebase -x`,
un `bisect run` o un hook lanzados desde un worktree), escribirían en el repo de verdad: core.bare, user.name y
commits en la rama, y `git status` fallaría en la copia principal (revisión del repo, punto 14). Se borran todas al
importarse, antes de que se cargue ninguna prueba."""

import os

for name in [name for name in os.environ if name.startswith("GIT_")]:
    del os.environ[name]
