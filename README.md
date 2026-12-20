# Fieldnotes — Autonomous AI Newsroom

Fieldnotes turns a research question into a source-linked brief, with claims, uncertainty, editorial notes, and the original evidence kept together. It is designed to make research easier to inspect—not to present an LLM's confidence as proof.

> **Status:** runnable local application with automated tests. A free-tier Render/Neon Blueprint is included, but a live deployment still needs provider setup and production verification. Read [Limitations](#limitations) before exposing it to the internet.

## What it does

- Searches the web at multiple depths and fans research questions out concurrently.
- Deduplicates exact URLs, flags possible duplicate reporting, ranks relevance, and labels domain-based source heuristics.
- Attempts bounded HTTPS-only retrieval of public source pages; records a search excerpt if retrieval is unavailable.
- Separates claim review into **Supported**, **Partially supported**, **Contradicted**, and **Insufficient evidence**. Invalid or unlinked model citations are not accepted as support.
- Produces a cited newsletter only from evidence-reviewed claims. Without a configured model, it falls back to a clearly labeled evidence-only brief rather than inventing a synthesis.
- Saves reports, sources, workflow events, errors, and follow-up conversations in PostgreSQL (Compose) or SQLite (local development).
- Supports grounded follow-up questions from the saved evidence, Markdown export, and PDF export.
- Offers a responsive editorial research desk, live backend progress polling, research history, source inspection, and claim evidence links.
- Supports an optional single-workspace password gate with signed, HttpOnly sessions; production mode requires this gate to be configured.

## Architecture

```mermaid
flowchart LR
  Browser[React + TypeScript research desk] -->|REST /api/v1| API[FastAPI]
  API --> Jobs[Persistent single-process job runner]
  Jobs --> Graph[LangGraph StateGraph]
  Graph --> Plan[Research orchestrator]
  Plan --> SearchA[Parallel search agent A]
  Plan --> SearchB[Parallel search agent B]
  Plan --> SearchN[Parallel search agents]
  SearchA --> Score[Source evaluator]
  SearchB --> Score
  SearchN --> Score
  Score --> Verify[Claim verification]
  Verify --> Write[Editorial writer]
  Write --> Audit[Bias and quality audit]
  Audit --> Publish[Report publisher]
  API --> DB[(PostgreSQL / SQLite)]
  SearchA --> Web[DDGS web search]
  Score --> Pages[Bounded public HTTPS source retrieval]
  Verify --> LLM[Optional Groq or OpenAI-compatible model]
  Write --> LLM
  Audit --> LLM
```

### Research workflow

1. The orchestrator creates two, four, or six focused queries based on the requested depth and brief format.
2. LangGraph fans those searches out concurrently. Search failures are retained as explicit job errors; no usable sources fail the job.
3. The evaluator deduplicates URLs, attempts safe public-page retrieval, calculates deterministic relevance, flags likely duplicate reporting, and assigns explainable domain heuristics.
4. The verifier requests structured claim assessments and checks every referenced source ID. If the model is missing or returns invalid data, claims remain unverified.
5. The editorial writer synthesizes only supported or partially supported claims, provides source labels, and rejects labels not present in the saved research.
6. A separate quality-review node checks framing and citation coverage. Its review is shown as editorial guidance, not proof of truth.
7. The publisher saves the report, source records, claims, workflow history, and any errors.

## Technology

- **Backend:** Python 3.11+, FastAPI, Pydantic, SQLAlchemy, Alembic
- **Workflow:** LangGraph; parallel query-level research workers
- **Search:** DDGS web search (no application API key required; provider limits may apply)
- **Models:** Groq by default; configurable OpenAI-compatible endpoint
- **Storage:** PostgreSQL 16 in Compose; SQLite for local development
- **Frontend:** React 19, TypeScript, Vite, React Markdown
- **Exports:** Markdown and PDF

## Project layout

```text
backend/
  app/
    agents/       LangGraph orchestration and editorial nodes
    api/          Versioned FastAPI routes
    core/         Settings and database configuration
    models/       SQLAlchemy persistence model
    schemas/      Request and response validation
    services/     Search, model providers, job lifecycle, Q&A
  tests/          Graph, API, source safety, and error-path tests
frontend/
  src/            React application, API client, types, and styles
migrations/       Alembic migration history
Dockerfile        Backend image
docker-compose.yml
```

## Quick start: Docker Compose

Docker Desktop (or another Docker Compose engine) must be running.

1. Copy `.env.example` to `.env`.
2. Optionally add a `GROQ_API_KEY`. Without it, search and evidence-only reports still work, but model-based claim assessment, synthesis, audit, and grounded conversational answers are unavailable.
3. Start the stack:

   ```powershell
   docker compose up --build
   ```

4. Open <http://localhost:8080>. The API is also available at <http://localhost:8000>, with interactive documentation at <http://localhost:8000/docs>.

Compose runs Alembic migrations before starting the API, waits for PostgreSQL health, and keeps database data in the `newsroom-postgres` volume. Use `docker compose down` to stop the stack without deleting the data.

The Compose password default is for local evaluation only. Set a strong alphanumeric `POSTGRES_PASSWORD` in `.env` before any non-local deployment; this Compose template uses the same value in the database URL.

## Local development

### Backend

Install [uv](https://docs.astral.sh/uv/) and Python 3.11 or newer:

```powershell
uv sync --group dev
Copy-Item .env.example .env
uv run alembic upgrade head
uv run uvicorn backend.app.main:app --reload
```

The API listens at <http://localhost:8000>. Local SQLite data is stored in `data/newsroom.db`.

### Frontend

In another terminal, with Node.js 20 or newer:

```powershell
Set-Location frontend
npm ci
npm run dev
```

Open <http://localhost:5173>. Vite proxies `/api` requests to the local backend. The Vite production build is served with Nginx in Compose.

### Environment variables

| Variable | Required | Description |
| --- | --- | --- |
| `GROQ_API_KEY` | No | Groq credential; stored and used only by the backend. |
| `LLM_PROVIDER` | No | `groq` (default) or `openai-compatible`. |
| `LLM_MODEL` | No | Model identifier; defaults to `llama-3.3-70b-versatile`. |
| `LLM_API_KEY` | For compatible provider | API credential for the configured compatible model endpoint. |
| `LLM_BASE_URL` | For custom endpoint | OpenAI-compatible API base URL. |
| `DATABASE_URL` | No | SQLAlchemy URL; defaults to local SQLite. Compose supplies PostgreSQL. |
| `CORS_ORIGINS` | No | Comma-separated browser origins. Defaults to `http://localhost:5173`. |
| `APP_PASSWORD` | Production | Workspace password (at least 16 characters in production); unset locally to disable the login gate. |
| `SESSION_SECRET` | Production | At least 32 characters in production; signs the HttpOnly session cookie. |
| `RATE_LIMIT_PER_MINUTE` | No | Per-process limit for research and question POST requests; defaults to 10. |
| `FETCH_SOURCE_PAGES` | No | Attempts bounded, public HTTPS page retrieval when `true`; defaults to `true`. |
| `POSTGRES_PASSWORD` | Compose | Local database password; replace the Compose default before deployment. |
| `ENVIRONMENT` | No | Deployment label for operators; defaults to `development`. |

Never commit `.env` files or put model credentials in the frontend. When a provider is configured, research topics and retrieved excerpts are sent to that provider for claim review and writing; check its data-handling terms. `.env.example` contains placeholders only.

## API

OpenAPI/Swagger: `/docs`; ReDoc: `/redoc`.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/api/v1/healthz` | Liveness check |
| `GET` | `/api/v1/readyz` | Database readiness check |
| `GET` | `/api/v1/auth/me` | Check whether login is required and the current session is authenticated |
| `POST` | `/api/v1/auth/login` | Sign in with the workspace password |
| `POST` | `/api/v1/auth/logout` | Clear the current session |
| `POST` | `/api/v1/research` | Queue a validated research request |
| `GET` | `/api/v1/research` | List saved research |
| `GET` | `/api/v1/research/{id}` | Read report, source data, events, and conversation |
| `GET` | `/api/v1/research/{id}/events?after=0` | Read saved progress events |
| `POST` | `/api/v1/research/{id}/questions` | Ask a question grounded in that report's saved evidence |
| `GET` | `/api/v1/research/{id}/export.md` | Download Markdown |
| `GET` | `/api/v1/research/{id}/export.pdf` | Download PDF |

Research requests accept `topic`, `depth` (`quick`, `standard`, `deep`), and `newsletter_type` (`daily`, `weekly`, `topic`, `report`). A `202 Accepted` response includes the persisted job ID and initial status; the frontend polls the report endpoint for real job state and event history.

## Tests and checks

```powershell
uv run pytest
uv run ruff check backend main.py migrations
uv run python -m compileall -q backend main.py migrations
Set-Location frontend
npm test
npm run typecheck
npm run build
```

Automated tests mock search and model providers. They cover workflow fan-out and depth, no-result failures, unsupported/contradicted claims, invalid structured model output, valid cited generation, URL safety and duplicate-source evaluation, API validation, persistence-shaped responses, readiness failure, rate limiting, and exports.

## Deployment

`render.yaml` defines a free Render Docker API service and static frontend, with Neon PostgreSQL as the external database. To deploy:

1. Create a Neon project on its free plan and copy its PostgreSQL connection string. The API normalizes Neon `postgresql://`/`postgres://` URLs to the installed psycopg driver.
2. In Render, create a Blueprint from this repository and select the `feat/production-newsroom` branch.
3. During setup, enter the Neon connection string for `DATABASE_URL` and a unique password of at least 16 characters for `APP_PASSWORD`. Render generates the `SESSION_SECRET`.
4. Keep both services on their free plans. Do not authorize a paid plan or add a payment method. The app works in evidence-only mode until an optional `GROQ_API_KEY` is added in the API service's environment settings.
5. After deployment, open the static-site URL, sign in, and verify that the API service reports ready.

The API allows credentialed requests only from the static site's configured origin; its session cookie is Secure in production and SameSite=Lax. If you change either Render service name, update the API origin and frontend API URL in the Blueprint together. Free Render web services can sleep when idle, so the first request after inactivity may take longer. Neon free-tier quotas and provider availability apply. A live cloud deployment is not considered verified until the public URL and protected API have been smoke-tested.

## Screenshots

No screenshots are committed yet. Start the frontend locally or with Compose to inspect the live interface.

## Limitations and security notes

- This is a **single-workspace/local-first foundation**, not a complete multi-user SaaS. Production requires a shared workspace password, but there are no individual accounts, tenant isolation, password reset, or role management. Research requests and provider keys remain accessible to anyone who can sign in.
- Job execution and rate limiting are process-local. Database state survives restarts and unfinished jobs are re-queued at startup, but this design is not a distributed queue and must not be scaled horizontally without a shared queue/worker design.
- Search results and page retrieval depend on third-party availability and site access rules. Page retrieval is HTTPS-only, validates and pins public IPs, does not follow redirects, enforces a response-size cap, and falls back to the search excerpt. Some pages will not be fetchable.
- Domain quality scores and duplicate detection are deterministic heuristics. Neither verifies source truth, author expertise, nor independence.
- Model output can still be wrong. Invalid output and unsupported claims are marked or surfaced; human source review remains necessary.
- Daily/weekly are report formats, not scheduled email delivery. There is no vector database, cross-report semantic retrieval, collaborative sharing, or automated cloud provisioning beyond the included Render Blueprint.
- PDF uses built-in fonts and flattens Markdown formatting. It is a practical export, not a typeset newspaper layout.
- The public search provider can rate-limit requests. No external API calls are made by the test suite.

## Roadmap

- Add authenticated user accounts and tenant-scoped data access.
- Move durable jobs to a shared queue and support worker scaling.
- Add opt-in scheduled digest delivery and semantic search after evaluating privacy and retrieval quality.
- Expand browser-level end-to-end coverage and deployment-specific observability.
