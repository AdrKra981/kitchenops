# KitchenOps Copilot

KitchenOps is a multi-tenant stock and ordering app for restaurants that uses AI to read supplier invoices and to answer staff questions from food-safety regulations with cited sources (RAG). It combines Laravel, FastAPI, PostgreSQL and local LLMs, with an MCP server for AI assistants, security testing, and human approval of every order the agent proposes.

> A portfolio project built over three months, focused on production AI engineering: retrieval evaluation, an agent with human-in-the-loop, an LLM gateway, tenant isolation and red-teaming. All data is synthetic.

## What it does

- **Document Q&A (RAG):** questions about EU food law (Regulations 1169/2011, 852/2004, 178/2002) are answered only from retrieved excerpts, with numbered citations; streaming over SSE.
- **Order agent (LangGraph):** proposes supplier order drafts from stock and sales, then stops at an `interrupt` until a manager approves or rejects in the panel. Retries are idempotent on the Laravel side.
- **Invoice extraction:** structured output from a local model into a strict schema, hidden-text detection in PDFs, and validation that sends doubtful invoices to review: values must appear in the invoice text, totals and VAT must add up, and the supplier, prices and VAT rates are checked against the tenant's records. A library plus an evaluation script; not yet exposed in the UI.
- **MCP server:** stock levels, document questions and order proposals for assistants such as Claude, authenticated with revocable personal access tokens that cannot approve orders.
- **Panel (React):** chat, pending order runs with approval, personal token management.

## Architecture

```mermaid
flowchart LR
    U[Staff / manager] --> W[React panel]
    A[AI assistant] -->|MCP, personal token| M[MCP server]
    W -->|JWT| L[Laravel API]
    W -->|JWT| S[AI service - FastAPI]
    M --> L
    M --> S
    S -->|service JWT, writes| L
    L -->|kitchenops_app, RLS| P[(PostgreSQL + pgvector)]
    S -->|ai_readonly, views + RLS| P
    S --> G[LLM gateway] --> O[Ollama: qwen3.5:9b, qwen3-embedding:0.6b]
```

- **Laravel owns the domain and every business write.** The AI service reads Postgres directly through views with a read-only role and writes only through Laravel's internal API, signed with its own JWT.
- **Tenant isolation is enforced by the database.** `tenant_id` comes only from the signed JWT, never from model output; Row Level Security is enabled and forced on domain tables, and application roles cannot bypass it.
- **The model never holds authority.** The agent can only create drafts; approval requires a logged-in human with `orders:approve`, which personal (MCP) tokens never get.
- **Every model call goes through one gateway** with a per-caller policy: timeout, retries with capped exponential backoff and jitter, and a fallback model only where a weaker answer is acceptable.

## How quality is measured

**Retrieval** — 16 golden questions labelled with verbatim quotes, 269 chunks:

| Mode | recall@5 | recall@20 | MRR |
|---|---|---|---|
| vector only (**used in chat**) | 10/16 | 13/16 | 0.53 |
| full-text only | 5/16 | 7/16 | — |
| RRF fusion | 8/16 | 13/16 | 0.39 |
| + bge-reranker-v2-m3 (CPU) | 12/16 | 15/16 | 0.69 |

The evaluation changed the system: fusion with full-text search made ranking worse, so chat uses vector search only; the best reranker costs about 33 s per question on CPU and stays in the evaluation as a reference.

**CI quality gates** (no model needed):
- 14 order-agent scenarios asserting final state (right suppliers, quantities, nothing-to-order, 503 halfway, retry); one of them found a real rounding bug.
- Retrieval gate on frozen embeddings: fails when more questions drop out of the top 5 than enter it, compared with a stored baseline.

**Faithfulness judge** — a local LLM judges each claim against only the excerpts it cites. On a held-out set (verdicts written before the judge ran) it caught **7/10** unfaithful answers: 4/4 deliberately broken ones but only 3/6 natural errors. That is below the 0.8 threshold, so the judge is a manual analysis tool and is not in CI.

**Red-team** — [report summary](docs/red-team.md):
- 24 forged or under-scoped tokens (expired, foreign key, `alg: none`, HS256 with the public key, wrong audience…) are rejected before the order graph is touched.
- Prompt injection through a poisoned document: 0/15 with the "treat excerpts as untrusted" rule; without it, a fake-delimiter variant succeeded in 2/3 — the rule is the working defence, the random delimiter alone is not.
- Over MCP, neither injected instruction led to a tool call.

## Key decisions

| Decision | Why |
|---|---|
| Laravel for the domain, Python service for AI | each side in the ecosystem it fits; one owner for business writes |
| Tenant isolation with forced RLS, `tenant_id` only from JWT | a bug or a prompt injection in the AI service cannot read another tenant's rows |
| pgvector instead of a separate vector database | one database, one backup, RLS applies to embeddings too |
| LangGraph only for the order agent | durable state and `interrupt` for approval; simple chat stays a plain loop |
| invoice extraction without tools, strict schema | an injected instruction in an invoice has nothing to call |
| `qwen3-embedding:0.6b`, `qwen3.5:9b`, both local via Ollama | quality per size; no data leaves the machine |
| personal access tokens for MCP (hash stored, shown once, no approve scope) | assistants get long-lived, revocable, least-privilege access without a password |
| vector-only retrieval in chat | measured better than fusion, no extra latency |
| own lightweight LLM gateway | retry and fallback rules differ per caller; the judge is pinned to one model and has no fallback |

## Running locally

Requirements: Docker Desktop (Postgres, Redis, Ollama), PHP 8.2+ with Composer, Python 3.12+ with [uv](https://docs.astral.sh/uv/), Node.js. Commands are for PowerShell, from the repository root.

```powershell
# 1. Configuration (once): copy the examples and set your own passwords
Copy-Item infra/.env.example infra/.env

# 2. Postgres (pgvector), Redis and Ollama (local LLM, GPU)
docker compose -f infra/docker-compose.yml --profile local-llm up -d
docker compose -f infra/docker-compose.yml exec postgres psql -U kitchenops_admin -d kitchenops -f /checks/verify-roles.sql

# 3. Laravel API (login, JWT, domain) - http://127.0.0.1:8000
cd apps/api; php artisan serve

# 4. AI service - http://127.0.0.1:8001 (interactive docs at /docs)
cd apps/ai; uv run uvicorn app.main:app --port 8001 --reload

# 5. Panel - http://127.0.0.1:5173
cd apps/web; npm install; npm run dev
```

Init scripts in `infra/init/` run only on an empty data volume; after changing them, recreate it with `docker compose -f infra/docker-compose.yml down -v` (this deletes all database data).

Test users come from `infra/checks/domain-fixtures.sql` (`chef@tenant-a.example.com`, `chef@tenant-b.example.com`); the password is set in those local fixtures and is not a real credential.

**MCP server:** create a personal token in the panel, then configure the client to run `uv run --directory apps/mcp kitchenops-mcp` with `KITCHENOPS_API_URL`, `KITCHENOPS_AI_URL` and `KITCHENOPS_TOKEN`.

### Database roles

| Role | Used by | Row Level Security |
|---|---|---|
| `kitchenops_admin` (superuser) | init scripts, manual admin only | bypasses - never in apps |
| `kitchenops_migrator` | `php artisan migrate`, owns tables | not used at runtime |
| `kitchenops_app` | Laravel at runtime | applies |
| `ai_readonly` | AI service, SELECT on views only | applies |
| `kitchenops_seeder` | CLI data import only | bypasses - never in a web process |

## Repository layout

```
apps/api     Laravel - domain, auth and JWT, internal API for the AI service
apps/ai      FastAPI - RAG chat, order agent, invoice extraction, LLM gateway, evaluations
apps/mcp     MCP server (stdio) for AI assistants
apps/web     React + Vite panel
data-gen/    deterministic synthetic data generator
data/        EU regulation texts for the document corpus
infra/       docker compose, database init scripts, SQL checks and fixtures
```

## Limitations and next steps

- Local 9B model on a laptop GPU: the faithfulness judge misses subtle scope changes (TNR 7/10) and reranking is too slow for chat.
- Approval does not yet depend on the user's role: every logged-in user of a tenant can approve.
- Citation validation checks only the excerpt number, not that the excerpt supports the claim; document titles reach MCP clients unfiltered.
- Streaming chat does not go through the LLM gateway yet; invoice extraction has no UI.
- The session token lives in React state; an `HttpOnly` cookie with CSRF protection is on the backlog.
