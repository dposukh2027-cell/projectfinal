# Architecture

The runtime is split into API routes, service-level authorization and workflow logic, AI orchestration/provider abstractions, SQLAlchemy repositories, Pydantic schemas, and core configuration/security/logging. Dependencies flow toward the lower-level schema and repository boundaries.

`TicketService` owns ticket creation, role-aware resource checks, legal state transitions, and audit/reply-version writes. `TicketRepository` hides SQL queries. The AI orchestrator assembles bounded context, renders the versioned prompt, calls one provider through the resilience gateway, and validates structured output at schema, domain, and content levels. API response models are independent of ORM storage fields.

Agents can edit a reply draft and explicitly publish it. Client responses include only approved reply versions; an agent cannot mark a ticket resolved until the current reply has been published.

The browser UI is a small static client that interacts only with `/api`; user-provided strings are rendered with `textContent`. `/health` and `/version` are operational metadata endpoints and do not invoke a model.

The SQLite engine/session can be replaced in tests through FastAPI dependency overrides. `python -m app.init_data` is idempotent and provisions demo identities for local evaluation.

```mermaid
flowchart LR
    Browser[Static UI] --> API[FastAPI routes]
    API --> Services[Application services]
    Services --> AI[AI orchestration and validation]
    AI --> Gateway[Resilience gateway]
    Gateway --> Providers[Mock / Recorded / OpenAI-compatible]
    Services --> Repositories[SQLAlchemy repositories]
    Repositories --> Database[(SQLite)]
    Core[Settings / Security / Request IDs / JSON logs] -. supports .-> API
    Core -. configures .-> AI
```

The arrow direction represents runtime calls; the dotted links represent shared infrastructure rather than business-layer dependencies.
