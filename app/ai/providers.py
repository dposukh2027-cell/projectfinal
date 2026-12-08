import json
from pathlib import Path
from typing import Protocol

import httpx

from app.core.config import Settings
from app.schemas.models import Category, Priority, TriageOutput


class ProviderError(Exception):
    def __init__(self, message: str, retryable: bool = False, retry_after: float | None = None):
        self.retryable = retryable
        self.retry_after = retry_after
        super().__init__(message)


class AIProvider(Protocol):
    async def generate(self, prompt: str) -> str: ...


class MockProvider:
    async def generate(self, prompt: str) -> str:
        try:
            untrusted_text = prompt.rsplit("<untrusted_user_text>", 1)[1].split("</untrusted_user_text>", 1)[0]
            request = json.loads(untrusted_text)
            title = str(request.get("title", ""))
            description = str(request.get("description", ""))
            source_text = f"{title} {description}"
        except (IndexError, json.JSONDecodeError, AttributeError):
            title = ""
            description = ""
            source_text = prompt
        lowered = source_text.lower()
        category = "billing" if any(word in lowered for word in ("billing", "invoice", "payment", "charge")) else "security" if any(word in lowered for word in ("breach", "hacked", "security", "stolen")) else "bug" if any(word in lowered for word in ("error", "crash", "bug", "failed")) else "account" if any(word in lowered for word in ("login", "password", "account")) else "other"
        priority = "critical" if category == "security" else "high" if any(word in lowered for word in ("urgent", "down", "cannot access", "can't access")) else "normal"
        missing = len(description.split()) < 5 if title or description else len(prompt.split()) < 3
        summary = f"Support request: {title or description[:150] or 'Details not provided'}"
        return json.dumps({
            "category": category,
            "priority": priority,
            "summary": summary[:500],
            "suggested_reply": "Дякуємо за звернення. Агент підтримки розгляне його та повідомить про подальші кроки.",
            "confidence": 0.72,
            "missing_info": missing,
            "provider_kind": "mock",
        })


class RecordedProvider:
    def __init__(self, path: str, mode: str = "replay", passthrough: AIProvider | None = None):
        self.path = Path(path)
        self.mode = mode
        self.passthrough = passthrough

    async def generate(self, prompt: str) -> str:
        if self.mode == "passthrough":
            if not self.passthrough:
                raise ProviderError("Passthrough provider is not configured")
            return await self.passthrough.generate(prompt)
        if self.mode == "record":
            if not self.passthrough:
                raise ProviderError("Recording provider is not configured")
            response = await self.passthrough.generate(prompt)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            records = {}
            if self.path.exists():
                records = json.loads(self.path.read_text(encoding="utf-8"))
            records[prompt] = response
            self.path.write_text(json.dumps(records, ensure_ascii=False), encoding="utf-8")
            return response
        if not self.path.exists():
            return await MockProvider().generate(prompt)
        try:
            records = json.loads(self.path.read_text(encoding="utf-8"))
            return records.get(prompt, records.get("default", ""))
        except (OSError, json.JSONDecodeError) as exc:
            raise ProviderError("Recorded response store could not be read") from exc


class OpenAICompatibleProvider:
    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None):
        self.settings = settings
        self.transport = transport

    async def generate(self, prompt: str) -> str:
        headers = {}
        if self.settings.ai_api_key:
            headers["Authorization"] = f"Bearer {self.settings.ai_api_key.get_secret_value()}"
        payload: dict[str, object] = {
            "model": self.settings.ai_model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.2,
        }
        if self.settings.ai_provider == "ollama":
            payload["response_format"] = {"type": "json_object"}
            payload["max_tokens"] = 500
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(
                    self.settings.ai_timeout_seconds,
                    connect=min(3.0, self.settings.ai_timeout_seconds),
                ),
                transport=self.transport,
            ) as client:
                response = await client.post(self.settings.ai_base_url.rstrip("/") + "/chat/completions", json=payload, headers=headers)
            if response.status_code == 429 or response.status_code >= 500:
                retry_after = response.headers.get("Retry-After")
                raise ProviderError("AI provider temporarily unavailable", True, float(retry_after) if retry_after and retry_after.isdigit() else None)
            if response.is_error:
                raise ProviderError("AI provider rejected the request")
            try:
                content = response.json()["choices"][0]["message"]["content"]
                if not isinstance(content, str):
                    raise TypeError("response content is not text")
                return content
            except (KeyError, IndexError, TypeError, ValueError) as exc:
                raise ProviderError("AI provider returned an unreadable response") from exc
        except (httpx.TimeoutException, httpx.NetworkError) as exc:
            raise ProviderError("AI provider temporarily unavailable", True) from exc
