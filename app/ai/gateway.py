import asyncio
import hashlib
import time
from collections import defaultdict
from datetime import date

from app.ai.providers import AIProvider, ProviderError


class AIRequestLimit(Exception):
    pass


class CircuitBreaker:
    def __init__(self, threshold: int, recovery_seconds: int):
        self.threshold = threshold
        self.recovery_seconds = recovery_seconds
        self.failures = 0
        self.opened_at: float | None = None

    @property
    def state(self) -> str:
        if self.opened_at is None:
            return "closed"
        return "half_open" if time.monotonic() - self.opened_at >= self.recovery_seconds else "open"

    def success(self) -> None:
        self.failures = 0
        self.opened_at = None

    def failure(self) -> None:
        self.failures += 1
        if self.failures >= self.threshold:
            self.opened_at = time.monotonic()


class AIGateway:
    def __init__(self, provider: AIProvider, timeout: float, deadline: float, retries: int, threshold: int, recovery: int, concurrency: int, daily_budget: int, per_user_limit: int, cache_ttl: int):
        self.provider = provider
        self.timeout = timeout
        self.deadline = deadline
        self.retries = retries
        self.breaker = CircuitBreaker(threshold, recovery)
        self.semaphore = asyncio.Semaphore(concurrency)
        self.daily_budget = daily_budget
        self.per_user_limit = per_user_limit
        self.cache_ttl = cache_ttl
        self.cache: dict[str, tuple[float, str]] = {}
        self.daily_count = 0
        self.daily_date = date.today()
        self.user_counts: defaultdict[tuple[date, int], int] = defaultdict(int)

    async def complete(self, prompt: str, user_id: int) -> tuple[str, str]:
        key = hashlib.sha256(prompt.encode()).hexdigest()
        cached = self.cache.get(key)
        if cached and cached[0] > time.monotonic():
            return cached[1], "cache"
        today = date.today()
        if today != self.daily_date:
            self.daily_count, self.user_counts, self.daily_date = 0, defaultdict(int), today
        if self.daily_count >= self.daily_budget or self.user_counts[(today, user_id)] >= self.per_user_limit:
            raise AIRequestLimit("AI request budget exceeded")
        if self.breaker.state == "open":
            raise ProviderError("AI circuit breaker is open", True, self.breaker.recovery_seconds)
        deadline = time.monotonic() + self.deadline
        try:
            await asyncio.wait_for(self.semaphore.acquire(), timeout=self.deadline)
        except asyncio.TimeoutError as exc:
            raise ProviderError("AI concurrency limit reached", True) from exc
        try:
            self.daily_count += 1
            self.user_counts[(today, user_id)] += 1
            end = deadline
            for attempt in range(self.retries + 1):
                remaining = end - time.monotonic()
                if remaining <= 0:
                    break
                try:
                    response = await asyncio.wait_for(self.provider.generate(prompt), timeout=min(self.timeout, remaining))
                    self.breaker.success()
                    self.cache[key] = (time.monotonic() + self.cache_ttl, response)
                    return response, "main"
                except ProviderError as exc:
                    if not exc.retryable or attempt >= self.retries:
                        self.breaker.failure()
                        raise
                    delay = exc.retry_after or min(0.25 * (attempt + 1), max(0, end - time.monotonic()))
                    if time.monotonic() + delay >= end:
                        self.breaker.failure()
                        raise
                    await asyncio.sleep(delay)
                except asyncio.TimeoutError as exc:
                    self.breaker.failure()
                    raise ProviderError("AI request timed out", True) from exc
            self.breaker.failure()
            raise ProviderError("AI request deadline exceeded", True)
        finally:
            self.semaphore.release()
