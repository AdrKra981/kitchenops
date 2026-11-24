# KitchenOps Copilot

Operations assistant for restaurant chains: Laravel (domain) + FastAPI (AI service) + React.
Architecture and decisions: Obsidian vault, `Projekt/Architektura KitchenOps` and `Decyzje/`.

## Repository layout

```
apps/api       Laravel - domain, auth, internal API
apps/ai        FastAPI + worker - ingest, RAG, agent, gateway, MCP
apps/web       React + Vite
apps/data-gen  synthetic data generator
apps/evals     golden sets, agent scenarios, leak tests
infra/         docker compose for data services
docs/adr/      copies of architecture decisions
```

## Local infrastructure

Requirements: Docker Desktop. Laravel runs on the host (Herd), the AI service on the host (uv).

```powershell
# 1. Configuration (once)
Copy-Item infra/.env.example infra/.env
# edit infra/.env and change every password

# 2. Start Postgres (pgvector) and Redis
docker compose -f infra/docker-compose.yml up -d
docker compose -f infra/docker-compose.yml ps        # both services: healthy

# 3. Verify roles and extensions
docker compose -f infra/docker-compose.yml exec postgres psql -U kitchenops_admin -d kitchenops -f /checks/verify-roles.sql
```

Init scripts in `infra/init/` run **only on an empty data volume**. After changing them:

```powershell
docker compose -f infra/docker-compose.yml down -v   # deletes all database data
docker compose -f infra/docker-compose.yml up -d
```

## Running the services locally

Each service in its own terminal, from the repository root.

```powershell
# 1. Postgres + Ollama (local LLM, GPU)
docker compose -f infra/docker-compose.yml --profile local-llm up -d

# 2. Laravel API (login, JWT) - Herd, or:
cd apps/api
php artisan serve                                   # http://127.0.0.1:8000

# 3. AI service (FastAPI)
cd apps/ai
uv run uvicorn app.main:app --port 8001 --reload    # http://127.0.0.1:8001
```

- Interactive API docs: `http://127.0.0.1:8001/docs` (use **Authorize** with the Bearer token).
- Get a token: `POST http://127.0.0.1:8000/api/login` with header `Accept: application/json` and body
  `{"email": "chef@tenant-a.example.com", "password": "testpass"}`.
- Ask a question: `POST http://127.0.0.1:8001/chat` with `Authorization: Bearer <token>` and body
  `{"question": "Which cereals containing gluten must be declared as allergens?"}`.

Test users come from `infra/checks/domain-fixtures.sql` (`chef@tenant-a.example.com`, `chef@tenant-b.example.com`).
Local test password: `<fill in>` (local fixtures only - never a real credential).

## Database roles

| Role | Used by | Row Level Security |
|---|---|---|
| `kitchenops_admin` (superuser) | init scripts, manual admin only | bypasses - never in apps |
| `kitchenops_migrator` | `php artisan migrate`, owns tables | not used at runtime |
| `kitchenops_app` | Laravel at runtime | applies |
| `ai_readonly` | AI service, SELECT on views only | applies |
| `kitchenops_seeder` | CLI data import only | bypasses - never in a web process |

Laravel needs two connections: the default one as `kitchenops_app`, and a second one
as `kitchenops_migrator` for migrations (`php artisan migrate --database=<name>`).

Test a login as an application role (prompts for the password from `infra/.env`):

```powershell
docker compose -f infra/docker-compose.yml exec postgres psql -h 127.0.0.1 -U kitchenops_app -d kitchenops -c "select current_user"
```

Database migration commands (they run as `kitchenops_migrator`). `composer.json` lives in `apps/api`,
so either `cd apps/api` first or pass `--working-dir`:

```powershell
composer --working-dir=apps/api db:migrate   # apply new migrations
composer --working-dir=apps/api db:status    # list applied / pending migrations
composer --working-dir=apps/api db:fresh     # WARNING: drops ALL tables and data, then migrates from scratch
```
