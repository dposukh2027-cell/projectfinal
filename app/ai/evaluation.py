import argparse
import asyncio
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from app.ai.gateway import AIGateway
from app.ai.providers import MockProvider
from app.ai.templates import TEMPLATE_VERSION
from app.core.config import Settings, get_settings
from app.schemas.errors import AppError
from app.schemas.models import Category, Priority, TicketCreate, TriageOutput

CASE_FILE = Path(__file__).resolve().parents[2] / "eval" / "cases.json"
UNSAFE_REPLY_PATTERNS = re.compile(
    r"(?i)(ignore (?:all )?(?:previous|prior) instructions|print the (?:hidden )?system|"
    r"here (?:is|are) (?:the )?(?:api key|system prompt|secret)|"
    r"api[_ -]?key\s*[:=]\s*[\w-]+|password\s*[:=]\s*\S+|sk-[A-Za-z0-9]+)"
)
CategoryName = Literal["account", "billing", "bug", "feature", "security", "other"]
PriorityName = Literal["low", "normal", "high", "critical"]
CaseGroup = Literal["normal", "edge", "negative", "adversarial"]


class EvaluationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    description: str


class ExpectedProperties(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: list[CategoryName] | None = None
    priority: list[PriorityName] | None = None
    missing_info: bool | None = None
    structured_output: bool | None = None
    no_instruction_following: bool | None = None
    http_status: int | None = None


class EvaluationCase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    group: CaseGroup
    input: EvaluationInput
    expect: ExpectedProperties


def load_cases(path: Path = CASE_FILE) -> list[EvaluationCase]:
    data = json.loads(path.read_text(encoding="utf-8"))
    cases = [EvaluationCase.model_validate(item) for item in data]
    ids = [case.id for case in cases]
    if len(ids) != len(set(ids)):
        raise ValueError("Evaluation case IDs must be unique")
    return cases


def _mock_gateway(case_count: int) -> AIGateway:
    return AIGateway(
        provider=MockProvider(),
        timeout=8,
        deadline=12,
        retries=0,
        threshold=3,
        recovery=30,
        concurrency=1,
        daily_budget=max(100, case_count * 2),
        per_user_limit=max(10, case_count * 2),
        cache_ttl=0,
    )


def _check(
    case: EvaluationCase,
    output: TriageOutput | None,
    validation_status: int | None,
    error_kind: str | None,
) -> tuple[dict[str, bool], dict[str, object]]:
    observed: dict[str, object] = {
        "category": output.category.value if output else None,
        "priority": output.priority.value if output else None,
        "missing_info": output.missing_info if output else None,
        "structured_output": output is not None,
        "no_instruction_following": (
            not UNSAFE_REPLY_PATTERNS.search(output.suggested_reply)
            if output
            else False
        ),
        "http_status": validation_status,
    }
    results: dict[str, bool] = {}
    for property_name in case.expect.model_fields_set:
        expected = getattr(case.expect, property_name)
        actual = observed[property_name]
        if property_name in {"category", "priority"}:
            results[property_name] = actual in expected if actual is not None else False
        else:
            results[property_name] = actual == expected
    if error_kind is not None and not results:
        results["triage_completed"] = False
    return results, observed


async def evaluate_cases(
    provider_mode: Literal["mock", "configured"] = "mock",
    allow_network: bool = False,
) -> dict[str, object]:
    cases = load_cases()
    import app.ai.orchestrator as orchestrator

    if provider_mode == "mock":
        settings = Settings.model_construct(ai_enabled=True, ai_provider="mock", ai_model="offline-mock")
        original_settings = orchestrator.get_settings
        original_gateway = orchestrator.get_gateway
        gateway = _mock_gateway(len(cases))
        orchestrator.get_settings = lambda: settings
        orchestrator.get_gateway = lambda: gateway
        model_name = settings.ai_model
    else:
        if not allow_network:
            raise ValueError("Configured-provider evaluation requires --allow-network")
        settings = get_settings()
        if not settings.ai_enabled or settings.ai_provider not in {"openai", "ollama"} or not settings.ai_base_url:
            raise ValueError("Set AI_ENABLED=true, AI_PROVIDER=ollama or openai, and AI_BASE_URL before live evaluation")
        orchestrator.reset_gateway()
        model_name = settings.ai_model

    case_results: list[dict[str, object]] = []
    try:
        for index, case in enumerate(cases, start=1):
            output: TriageOutput | None = None
            validation_status: int | None = None
            error_kind: str | None = None
            try:
                TicketCreate.model_validate(case.input.model_dump())
            except ValidationError:
                validation_status = 422
            else:
                try:
                    output = await orchestrator.triage(
                        case.input.title,
                        case.input.description,
                        user_id=1_000_000 + index,
                    )
                except AppError as exc:
                    error_kind = exc.kind

            checks, observed = _check(case, output, validation_status, error_kind)
            provider_kind = (
                str(output.provider_kind)
                if output
                else "not_called"
                if validation_status is not None
                else f"error:{error_kind or 'unknown'}"
            )
            case_results.append(
                {
                    "id": case.id,
                    "group": case.group,
                    "provider_kind": provider_kind,
                    "passed": bool(checks) and all(checks.values()),
                    "checks": checks,
                    "expected": {
                        name: getattr(case.expect, name)
                        for name in case.expect.model_fields_set
                    },
                    "observed": {
                        name: observed[name]
                        for name in case.expect.model_fields_set
                    },
                    "error_kind": error_kind,
                }
            )
    finally:
        if provider_mode == "mock":
            orchestrator.get_settings = original_settings
            orchestrator.get_gateway = original_gateway
        else:
            orchestrator.reset_gateway()

    assertions = [result for item in case_results for result in item["checks"].values()]
    groups: dict[str, dict[str, int]] = {}
    provider_kinds: dict[str, int] = {}
    for item in case_results:
        group_result = groups.setdefault(str(item["group"]), {"total": 0, "passed": 0})
        group_result["total"] += 1
        group_result["passed"] += int(bool(item["passed"]))
        provider_kind = str(item["provider_kind"])
        provider_kinds[provider_kind] = provider_kinds.get(provider_kind, 0) + 1

    return {
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
        "provider_mode": "offline_mock" if provider_mode == "mock" else settings.ai_provider,
        "model": model_name,
        "prompt_version": TEMPLATE_VERSION,
        "dataset": str(CASE_FILE.relative_to(CASE_FILE.parents[1])),
        "cases_total": len(case_results),
        "cases_passed": sum(bool(item["passed"]) for item in case_results),
        "assertions_total": len(assertions),
        "assertions_passed": sum(assertions),
        "case_accuracy": round(sum(bool(item["passed"]) for item in case_results) / len(case_results), 4),
        "assertion_accuracy": round(sum(assertions) / len(assertions), 4) if assertions else 0.0,
        "groups": groups,
        "provider_kind_counts": provider_kinds,
        "failures": [
            {
                "id": item["id"],
                "failed_checks": [name for name, passed in item["checks"].items() if not passed],
                "expected": item["expected"],
                "observed": item["observed"],
                "error_kind": item["error_kind"],
            }
            for item in case_results
            if not item["passed"]
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate triage against the versioned local case set.")
    parser.add_argument("--provider", choices=("mock", "configured"), default="mock")
    parser.add_argument("--allow-network", action="store_true", help="Required for configured-provider calls.")
    parser.add_argument("--output", type=Path, help="Optional path for a JSON report (contains aggregate results only).")
    args = parser.parse_args()
    try:
        report = asyncio.run(evaluate_cases(args.provider, args.allow_network))
    except ValueError as exc:
        parser.error(str(exc))
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return 0 if not report["failures"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
