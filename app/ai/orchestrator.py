import json
import logging
import time

from app.ai.gateway import AIGateway, AIRequestLimit
from app.ai.providers import MockProvider, OpenAICompatibleProvider, ProviderError, RecordedProvider
from app.ai.templates import TEMPLATE_VERSION, render_instruction
from app.ai.validation import InvalidModelOutput, validate_output
from app.core.config import Settings, get_settings
from app.schemas.errors import AppError
from app.schemas.models import TriageOutput

logger = logging.getLogger(__name__)
_gateway: AIGateway | None = None


def _build_gateway(settings: Settings) -> AIGateway:
    openai_provider = OpenAICompatibleProvider(settings)
    if settings.ai_provider in {"openai", "ollama"}:
        provider = openai_provider
    elif settings.ai_provider == "recorded":
        passthrough = openai_provider if settings.ai_base_url else MockProvider()
        provider = RecordedProvider(settings.ai_recordings_file, settings.ai_recorded_mode, passthrough)
    else:
        provider = MockProvider()
    return AIGateway(provider, settings.ai_timeout_seconds, settings.ai_total_deadline_seconds, settings.ai_max_retries, settings.ai_failure_threshold, settings.ai_circuit_recovery_seconds, settings.ai_max_concurrency, settings.ai_daily_budget, settings.ai_user_daily_limit, settings.ai_cache_ttl_seconds)


def get_gateway() -> AIGateway:
    global _gateway
    if _gateway is None:
        _gateway = _build_gateway(get_settings())
    return _gateway


def reset_gateway() -> None:
    global _gateway
    _gateway = None


def _fallback(title: str, description: str) -> TriageOutput:
    text = f"{title} {description}".lower()
    category = "security" if any(word in text for word in ("breach", "hacked", "stolen", "security", "злам", "взлом", "витік", "утечка", "вкрали", "украли")) else "billing" if any(word in text for word in ("invoice", "payment", "billing", "charge", "рахунок", "оплат", "платіж", "платеж")) else "bug" if any(word in text for word in ("error", "crash", "failed", "bug", "не зберіга", "не сохраня", "не працю", "не работ", "помил", "ошиб", "збій", "сбой")) else "other"
    priority = "critical" if category == "security" else "high" if any(word in text for word in ("urgent", "down", "cannot access", "терміново", "срочно", "не можу увійти", "не могу войти", "немає доступу", "нет доступа")) else "normal"
    return TriageOutput(category=category, priority=priority, summary=f"Support request: {title[:150]}", suggested_reply="Thanks for contacting support. An agent will review your request and follow up.", confidence=0.35, missing_info=len(description.split()) < 8, provider_kind="fallback")


async def triage(title: str, description: str, user_id: int) -> TriageOutput:
    settings = get_settings()
    started_at = time.perf_counter()

    def log_result(
        status: str,
        provider_kind: str,
        error_type: str | None = None,
        cache_hit: bool = False,
    ) -> None:
        logger.info(
            "AI triage completed",
            extra={
                "event": "ai.triage",
                "status": status,
                "provider": settings.ai_provider,
                "model": settings.ai_model,
                "prompt_version": TEMPLATE_VERSION,
                "duration_ms": (time.perf_counter() - started_at) * 1000,
                "cache_hit": cache_hit,
                "error_type": error_type,
                "provider_kind": provider_kind,
            },
        )

    if not settings.ai_enabled:
        output = _fallback(title, description)
        log_result("fallback", output.provider_kind, "ai_disabled")
        return output
    # Keep prompts bounded and prioritize the title and recent request text.
    bounded_description = description[:3500]
    context = {"schema": TriageOutput.model_json_schema(), "policy": "No secrets or personal data in generated content.", "budget": 4096}
    prompt = render_instruction(title[:160], bounded_description, context)
    gateway = get_gateway()
    try:
        raw, gateway_kind = await gateway.complete(prompt, user_id)
        try:
            output = validate_output(raw, title, description)
        except InvalidModelOutput as first:
            retry_prompt = (
                prompt
                + f"\nThe previous response failed validation: {str(first)}. "
                "Correct the issue and return exactly one JSON object with all and only the seven required keys. "
                'Set provider_kind to "main". Do not add markdown or explanation.'
            )
            raw, gateway_kind = await gateway.complete(retry_prompt, user_id)
            try:
                output = validate_output(raw, title, description)
            except InvalidModelOutput as exc:
                raise AppError(502, "invalid_output", "AI provider returned an invalid structured result") from exc
        if gateway_kind == "cache":
            output.provider_kind = "cache"
        elif settings.ai_provider == "recorded":
            output.provider_kind = "recorded"
        elif settings.ai_provider == "mock":
            output.provider_kind = "mock"
        else:
            output.provider_kind = "main"
        log_result("success", output.provider_kind, cache_hit=gateway_kind == "cache")
        return output
    except AppError as exc:
        log_result("error", "fallback", exc.kind)
        raise
    except AIRequestLimit as exc:
        log_result("error", "fallback", "request_limit")
        raise AppError(429, "rate_limited", "AI request limit reached", retryable=True, retry_after=60) from exc
    except ProviderError as exc:
        output = _fallback(title, description)
        log_result("fallback", output.provider_kind, "provider_unavailable")
        return output
