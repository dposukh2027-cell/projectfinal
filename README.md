# Smart Support & Incident Triage System

FastAPI backend for receiving support requests, classifying priority/category, and routing them to an agent. The default uses a real local Ollama model and needs no API key. The deterministic mock provider is reserved for tests and explicitly selected offline development.

## Project layout

```text
app/
  api/routes/       HTTP endpoints and static API client
  ai/               prompts, validation, providers and resilience gateway
  core/             settings, security, request IDs and JSON logging
  repositories/     SQLAlchemy storage and queries
  schemas/           Pydantic request/response contracts
  services/          authentication and ticket workflows
  init_data.py       repeatable local database/demo-user initialization
tests/               pytest contract and AI tests
eval/cases.json      triage evaluation examples
docs/                architecture, reliability, deployment and evaluation
docs/project-passport.md problem, users, AI rationale and measurable targets
```

## Run locally with AI (no API key)

Requires Python 3.11 or newer and Ollama. Install Ollama for Windows, then download the small Qwen model used by the default configuration:

```powershell
winget install --id Ollama.Ollama --exact
ollama pull qwen2.5:3b
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
Copy-Item .env.example .env
python -m app.init_data
uvicorn app.main:app --reload
```

If Ollama is already installed, only run `ollama pull qwen2.5:3b` when the model is missing. Keep Ollama running while using the app. The default `.env.example` selects `AI_PROVIDER=ollama`, `AI_MODEL=qwen2.5:3b`, and `AI_BASE_URL=http://127.0.0.1:11434/v1`; no key is needed. If Ollama is unavailable, the service deliberately degrades to rule-based fallback and reports `provider_kind=fallback` rather than pretending a model response was generated.

Visit `http://127.0.0.1:8000`; OpenAPI is available at `/docs`. Demo credentials: `client` / `client-demo-password`, `agent` / `agent-demo-password`. They are intentionally for local coursework only. Change them and set a random `JWT_SECRET` before deployment.

Registered accounts persist in the SQLite `users` table. Passwords are stored as bcrypt hashes, never as plain text. The login form can remember the username in this browser; password fields support browser password-manager autofill (`current-password` / `new-password`). The application does not save raw passwords in browser storage.

## Use another OpenAI-compatible provider

In `.env`, configure `AI_PROVIDER=openai`, `AI_BASE_URL` to the compatible API base URL, `AI_MODEL`, and `AI_API_KEY` if required. The key is a secret and must be supplied through the environment or a secrets manager, not committed. External use is opt-in; regular tests do not access the network. To select the deterministic provider for offline development, set `AI_PROVIDER=mock`.

`AI_PROVIDER=recorded` supports `AI_RECORDED_MODE=replay|record|passthrough`. Replay reads `AI_RECORDINGS_FILE`; record calls the configured upstream (or local mock if no base URL is provided) and stores prompt/response fixtures; passthrough does not save. Treat recordings as potentially sensitive and keep them out of source control.

## API outline

- `POST /api/auth/token`: username/password login.
- `POST /api/auth/register`: create a client account (username 3–32 permitted characters, password at least 8 characters).
- `POST /api/tickets`: client creates an issue; accepts `Idempotency-Key`.
- `GET /api/tickets[?status=&priority=&category=]`: clients see their own; agents see all.
- `GET /api/tickets/{id}` and `POST /api/tickets/{id}/comments`: owner client access.
- `PATCH /api/tickets/{id}`: agent status transition or response draft edit.
- `POST /api/tickets/{id}/approve`: agent publishes the current response; clients then see the approved version.
- Tickets can only move to `resolved` after the current response is published.
- `GET /api/stats`: agent-only status/category/critical counts.
- `GET /health`, `GET /version`: readiness and build metadata.

Errors use `{"error":{"kind","message","retryable","request_id"}}` and optionally `retry_after`. Ticket states move only `open -> in_progress -> resolved`. Response edits are versioned and marked `edited`.

## Tests

```powershell
pip install -r requirements-dev.txt
pytest -q
```

See [docs/architecture.md](docs/architecture.md), [docs/reliability.md](docs/reliability.md), [docs/deployment.md](docs/deployment.md), [docs/evaluation.md](docs/evaluation.md), and [AI_USAGE.md](AI_USAGE.md).

## Evaluation

Run the 24-case offline evaluation and save an aggregate report:

```powershell
python -m app.ai.evaluation --output eval/report-mock.json
```

It uses the mock provider and never calls a model service. A configured-provider evaluation requires both `--provider configured` and the explicit `--allow-network` flag; see [docs/evaluation.md](docs/evaluation.md). Project goals and limitations are listed in [docs/project-passport.md](docs/project-passport.md).
