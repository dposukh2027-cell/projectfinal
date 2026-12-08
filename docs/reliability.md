# Reliability and failure behavior

The AI gateway bounds each provider call, applies an overall deadline, retries only errors marked transient, honors numeric `Retry-After`, limits concurrent and daily/per-user calls, and caches successful prompts for a short TTL. The circuit breaker reports `closed`, `open`, or `half_open`; repeated provider failures open it, and elapsed recovery time permits a probe.

With AI disabled or unavailable, the application returns a rule-based `fallback` triage instead of failing ticket creation. Invalid structured output is retried once with explicit schema guidance; the second invalid response yields `502 invalid_output`, and raw model content is not returned or stored. Ukrainian and Russian technical-failure keywords are normalized by domain validation so profile-save failures are not mislabeled as general requests. Request errors use one envelope with a request ID. Unexpected errors return a generic `internal` response without a traceback.

Agent replies remain drafts until explicitly published. Clients receive only approved versions, and the service rejects a transition to `resolved` until the current reply has been published. This prevents a ticket from appearing complete without a visible response.

Health checks verify storage connectivity without calling the model. Rotating JSON logs include request ID and allowlisted AI metadata: configured provider, provider kind, model, prompt version, duration, status, error type, and cache-hit flag. Request bodies, tokens, user identifiers, and model prompts are not logged. Production deployments should use a managed database, TLS-terminating reverse proxy, secrets manager, and monitoring of fallback/error rates.
