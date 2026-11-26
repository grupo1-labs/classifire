# `backend/` y `frontend/` separados, con un contrato tipado generado desde la API

**Status:** accepted (2026-10-12)

La aplicación tiene dos lenguajes con dependencias y herramientas distintas, así que cada uno vive en su carpeta y se instala, se prueba y se fija por separado:

- **`backend/`**: el proyecto Python (uv, con `uv.lock`). Dentro, `core/` (escena, detectores y métricas) no depende de la web ni de los archivos; `inputs/` convierte cada entrada en una escena; `api/` (FastAPI) y la CLI la exponen.
- **`frontend/`**: la web React + Vite (`package-lock.json`).

El reto es para una empresa de defensa y queremos rigor demostrable: las mismas versiones en todos los portátiles y un núcleo que se prueba solo.

El contrato entre los dos lados no se escribe dos veces. Los modelos Pydantic de la API publican su esquema OpenAPI, la web genera sus tipos TypeScript a partir de él, y una prueba falla si no coinciden. Así, cambiar un campo en Python no puede romper la web en silencio. Un `Makefile` en la raíz da los comandos comunes (`make dev`, `make demo`, `make test`). Para la demo, un solo proceso sirve la API y la web compilada.

**Considered Options**

- **Python en la raíz y la web en `web/`**: comandos más cortos, pero mezcla las responsabilidades del repo con las de la aplicación.
- **Monorepo con `apps/` y `packages/`** (estilo Turborepo): más ceremonia de la que necesitan dos piezas.
- **`justfile`** en lugar de `Makefile`: más limpio, pero obliga a todos a instalar `just`.

**Consequences**

- `make` exige Linux, macOS o WSL en todos los portátiles del equipo.
- Cambiar un modelo de la API obliga a regenerar los tipos de la web en el mismo commit.
