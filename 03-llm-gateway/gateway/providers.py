"""Calls the providers in order until one answers."""

import time
from dataclasses import dataclass

import httpx

from .config import Provider, Providers

# Rate limits, and answers that mean this provider is set up wrongly. The request may be fine.
TRY_NEXT = {401, 403, 404, 429}


@dataclass(frozen=True)
class Answer:
    provider: Provider
    body: dict
    input_tokens: int | None
    output_tokens: int | None

    @property
    def cost_usd(self) -> float:
        p = self.provider
        return (
            (self.input_tokens or 0) * p.usd_per_million_input
            + (self.output_tokens or 0) * p.usd_per_million_output
        ) / 1_000_000


class AllProvidersFailed(Exception):
    pass


class RequestRejected(Exception):
    """The provider says the request itself is wrong, so another provider will not help."""

    def __init__(self, status: int):
        self.status = status


def _count(usage: dict, field: str) -> int | None:
    value = usage.get(field)
    return value if isinstance(value, int) and value >= 0 else None


class Router:
    def __init__(self, config: Providers, client: httpx.AsyncClient, on_failure=lambda *_: None):
        self.config = config
        self.client = client
        self.on_failure = on_failure
        self._down_until: dict[str, float] = {}

    def _order(self) -> list[Provider]:
        """Providers that failed a moment ago go last, so callers do not wait for them again."""
        now = time.monotonic()
        return sorted(self.config.providers, key=lambda p: self._down_until.get(p.name, 0) > now)

    async def ask(self, payload: dict) -> Answer:
        for provider in self._order():
            try:
                response = await self.client.post(
                    provider.url,
                    json={**payload, "model": provider.model},
                    headers=provider.headers(),
                    timeout=self.config.timeout_seconds,
                )
                status = response.status_code
                if status in TRY_NEXT or status >= 500:
                    raise httpx.HTTPError(f"status {status}")
                if status != 200:
                    raise RequestRejected(status)
                body = response.json()
                if not isinstance(body, dict):
                    raise ValueError("not a JSON object")
            except (httpx.HTTPError, ValueError) as error:
                self._down_until[provider.name] = time.monotonic() + self.config.cooldown_seconds
                self.on_failure(provider.name, error)
                continue
            self._down_until.pop(provider.name, None)
            usage = body.get("usage") if isinstance(body.get("usage"), dict) else {}
            return Answer(
                provider,
                body,
                _count(usage, "prompt_tokens"),
                _count(usage, "completion_tokens"),
            )
        raise AllProvidersFailed
