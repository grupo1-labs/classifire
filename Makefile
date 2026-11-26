# Comandos comunes de la aplicación (ADR 0006). Cada objetivo llama a uv o npm, sin lógica propia.
# Necesita Linux, macOS o WSL.

.PHONY: setup dev demo serve pitch pitch-final test test-backend test-frontend test-scripts test-scripts-backend check-full types precompute preflight

setup:  ## dependencias del backend, la web y la presentación, y el hook pre-push
	cd backend && uv sync
	cd frontend && npm ci
	cd pitch && npm ci
	git config core.hooksPath scripts/hooks

dev:  ## API con recarga (puerto 8000) y Vite con proxy a /api (puerto 5173)
	trap 'kill 0' EXIT; \
	(cd backend && uv run uvicorn wildfire.api.app:create_app --factory --reload --port 8000) & \
	(cd frontend && npm run dev) & \
	wait

demo:  ## web compilada + API en un solo proceso, sin conexión (http://127.0.0.1:8000)
	cd frontend && npm run build
	cd backend && uv run wildfire serve

serve:  ## como demo, sin volver a compilar: relanza en segundos si el proceso cae (make preflight dice si está al día)
	cd backend && uv run wildfire serve

pitch:  ## la presentación 3D (http://localhost:5174); ver pitch/README.md
	cd pitch && npm run dev

pitch-final:  ## la final en un comando: la app (si no está arrancada) y la presentación compilada, en un Chrome aparte con la gráfica dedicada y a pantalla completa
	cd pitch && scripts/presentar.sh

test: test-backend test-frontend test-scripts  ## comprobaciones rápidas (las del hook pre-push y la CI)

test-backend:
	cd backend && uv run ruff check . && uv run ruff format --check . && uv run pyright && uv run pytest -q -m "not slow"

test-frontend:
	cd frontend && npm run typecheck && npm run lint && npm test

test-scripts:  ## las pruebas de los scripts del equipo (scripts/test_*.py), con remotos y clones de prueba
	uv run --no-project --with pytest pytest -q scripts/

test-scripts-backend:  ## las pruebas de scripts/ que ejecutan el backend de verdad (test_preflight.py); cuándo las pasa el pre-push: scripts/hooks/pre-push
	uv run --no-project --with pytest pytest -q scripts/test_preflight.py

check-full: test  ## lo rápido más las pruebas lentas (EMS y tiempo, con data/external/)
	cd backend && uv run pytest -q -m slow

types:  ## regenera el OpenAPI y los tipos de la web desde los modelos de la API
	cd backend && uv run wildfire openapi > ../frontend/src/api/openapi.json
	cd frontend && npm run types

precompute:  ## regenera los resultados precalculados de la web (frontend/public/results/)
	cd backend && uv run wildfire precompute

preflight:  ## chequeo previo del portátil de la final: el kit sin conexión, el tiempo y los FPS (unos 3 min), con el Chrome de pitch-final
	CHROME="$${CHROME:-$(CURDIR)/pitch/scripts/chrome-final.sh}" uv run scripts/preflight.py
