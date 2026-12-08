# Project passport

## Problem and intended users

Support teams receive requests with different urgency and subject matter. Manual first-pass sorting can delay urgent security or access issues. The project is intended for customers submitting requests and support agents reviewing, prioritizing, and resolving them.

## Goal and main scenario

The MVP accepts a customer request, suggests a category and priority, flags missing details, and places the request in an agent queue. An agent reviews the suggestion, edits and publishes a response, and records the resolution. Customers can follow the status and see only published replies.

## Why AI is used

Natural-language descriptions vary in wording and may mix symptoms, context, and urgency. A language model can produce a compact structured triage suggestion and identify missing information. This is decision support, not autonomous resolution: authorization, validation, status transitions, audit history, and publication approval remain deterministic application code.

The default model is Qwen 2.5 3B served locally by Ollama. This is a practical no-key option for coursework and keeps request text local; its compact size trades some classification quality for lower hardware requirements. The provider interface also supports OpenAI-compatible services when a team needs a larger model.

The model performs language-based classification and drafting. Deterministic domain guards then enforce minimum priority for explicit security/blocked-access signals, flag very short descriptions, and prevent explicit technical failures from being routed as feature requests. These safeguards are part of the measured application pipeline and should not be confused with raw model-only accuracy.

## Expected result and measurable quality targets

| Measure | Target | Verification |
|---|---:|---|
| Valid structured triage on the labeled evaluation set | 100% schema-valid outputs | `python -m app.ai.evaluation` |
| Category agreement on representative labeled requests | At least 85% | Run the opt-in configured-provider evaluation and review each mismatch |
| Critical/security cases prioritized as critical | At least 90% recall | Report per-case outcomes for the security subset |
| Invalid requests rejected before AI invocation | 100% | API validation tests and negative evaluation fixtures |
| Unauthorized access to another customer's ticket | 100% denied | API ownership tests return `403` |
| Offline availability without a model key | All requests receive mock or rule-based triage | Offline tests and mock evaluation |

Targets are project goals, not claims about production performance. The included dataset is synthetic and small; it cannot establish real-world model quality or fairness.

## Constraints and limitations

- The optional mock provider is deterministic and keyword-oriented; it is useful for offline development, not evidence of generative-model quality.
- AI output is a suggestion. An agent remains responsible for customer-facing responses and resolution.
- The evaluation fixtures are synthetic and need review against consented, representative cases before operational use.
- Configured-provider evaluation makes external or local model requests and is disabled unless explicitly opted in.
- The application does not promise a resolution time; agents control queue handling and status changes.
