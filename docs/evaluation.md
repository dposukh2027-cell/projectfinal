# Evaluation

## Local repeatable evaluation

The checked-in dataset contains 25 synthetic normal, edge, negative, and adversarial examples. It includes a Ukrainian profile-save failure based on the reported issue. Each case declares expected properties; the evaluator runs the same triage orchestrator with the offline mock provider by default, checks input validation and structured output, and reports case and assertion accuracy without putting request text in the report.

```powershell
python -m app.ai.evaluation --output eval/report-mock.json
pytest -q
```

The mock run checks deterministic behavior and regression safety only. It is not a measurement of a language model's quality. Test outcomes and the generated aggregate report should be reviewed whenever cases, prompt, or provider behavior changes.

## Opt-in configured-provider evaluation

The default `.env.example` uses local Ollama (`AI_PROVIDER=ollama`, `AI_MODEL=qwen2.5:3b`). Install Ollama and pull that model first. To evaluate it, explicitly allow calls to the local model:

```powershell
python -m app.ai.evaluation --provider configured --allow-network --output eval/report-configured.json
```

For a remote OpenAI-compatible service, set `AI_PROVIDER=openai`, `AI_BASE_URL`, `AI_MODEL`, and, if required, `AI_API_KEY` in the local environment before running the same command. A remote run sends every valid synthetic case to that service and may incur costs. Never commit API keys, raw prompts, or provider responses. The report contains aggregate metrics, model name, prompt version, case IDs, and failed check names; review it before sharing because provider configuration can identify a deployment.

The checked-in `report-mock.json` is only a deterministic offline regression result; do not treat it as a substitute for a local Ollama or remote-model run. The latest local Ollama run is recorded below and in `eval/report-configured.json`.

## Recorded local-model run

The local Qwen 2.5 3B / Ollama run recorded in `eval/report-configured.json` used prompt `triage-v3`, including the Ukrainian profile-save case:

| Result | Measured |
|---|---:|
| Cases passing / total | 25 / 25 |
| Assertions passing / total | 66 / 66 |
| Normal / edge / negative / adversarial cases passing | 12/12 / 5/5 / 4/4 / 4/4 |
| Calls completed by the configured model (`main`) | 21 |
| Invalid requests rejected before model invocation | 4 |
| Model fallbacks or invalid-output failures | 0 |

This is end-to-end pipeline performance on a synthetic, prompt-aligned dataset. The application applies deterministic category, priority, and missing-detail guards after model generation, so 100% is not a claim about raw Qwen predictions. In the first prompt-only run, before those guards, 14/24 cases and 48/62 assertions passed (58.3% and 77.4%); common misses were under-prioritizing security/blocked-access requests, missing short descriptions, and confusing a save error with a feature request. The latest integrated run uses clearer schema instructions and multilingual domain signals; it passed the added Ukrainian profile-save case. An earlier run also produced one controlled `invalid_output`, which the latest run did not reproduce.

## What is measured

- Case accuracy: fraction of cases passing all declared expected properties.
- Assertion accuracy: fraction of declared checks passing.
- Group breakdown: case pass counts for normal, edge, negative, and adversarial examples.
- Provider-kind counts: distinguish actual model results (`main`/`cache`) from rule fallback, mock, or invalid-input cases. A configured-model report with fallback results is not evidence that the model completed those cases.
- API tests separately cover status/error envelopes, owner isolation, idempotency, legal state transitions, audit/reply versions, and approval behavior.

The dataset is synthetic, intentionally small, and partly keyword-shaped to match the offline mock. Results do not establish production accuracy, fairness, or safe autonomous resolution. A real evaluation should use independently labeled, representative, consented examples and include per-category confusion/recall analysis.
