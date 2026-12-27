.PHONY: up down logs migrate revision lint format typecheck arch structure test-db test check

up:            ; docker compose up -d --build
down:          ; docker compose down
logs:          ; docker compose logs -f api
migrate:       ; docker compose exec api alembic upgrade head
revision:      ; docker compose exec api alembic revision --autogenerate -m "$(m)"
lint:          ; uv run ruff check .
format:        ; uv run ruff format . && uv run ruff check --fix .
typecheck:     ; uv run mypy src
arch:          ; uv run lint-imports
structure:     ; uv run python scripts/validate_structure.py
test-db:       ; docker compose --profile test up -d --wait test-db
test: test-db  ; TEST_DATABASE_URL=postgresql+psycopg://test:test@localhost:55432/test uv run pytest --cov=app --cov-fail-under=80

check: structure lint typecheck arch test   ## ejecutar SIEMPRE antes de un commit/PR
