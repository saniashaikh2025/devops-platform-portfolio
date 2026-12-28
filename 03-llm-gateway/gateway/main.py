"""An OpenAI-style chat endpoint with team keys, token budgets and provider fallback."""

import json
import os
import time
from contextlib import asynccontextmanager
from typing import Literal

import httpx
from fastapi import FastAPI, Header, HTTPException, Response
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, generate_latest
from pydantic import Field
from redis.asyncio import Redis
from redis.exceptions import RedisError

from .budget import Budget, seconds_until_reset
from .config import Strict, load_providers, load_teams
from .providers import AllProvidersFailed, RequestRejected, Router

REQUESTS = Counter("gateway_requests_total", "Requests by outcome", ["team", "outcome"])
TOKENS = Counter("gateway_tokens_total", "Tokens used", ["team", "provider", "kind"])
COST = Counter("gateway_cost_usd_total", "Cost at the configured prices", ["team", "provider"])
FAILURES = Counter("gateway_provider_failures_total", "Failed provider calls", ["provider"])


class Message(Strict):
    role: Literal["system", "user", "assistant"]
    content: str = Field(max_length=100_000)


class ChatRequest(Strict):
    """Unknown fields are refused. Options such as n would multiply the cost unnoticed."""

    messages: list[Message] = Field(min_length=1, max_length=200)
    model: Literal["default"] = "default"
    max_tokens: int = Field(default=256, ge=1, le=4096)
    temperature: float | None = Field(default=None, ge=0, le=2)


def estimate_tokens(request: ChatRequest) -> int:
    """A deliberately high guess: three bytes per token, plus some for each message."""
    prompt = sum(len(m.content.encode()) // 3 + 8 for m in request.messages)
    return prompt + request.max_tokens


def log(**fields) -> None:
    # Prompts and answers are never logged. They can hold personal data.
    print(json.dumps({"event": "chat", **fields}), flush=True)


def provider_failed(name: str, error: Exception) -> None:
    FAILURES.labels(name).inc()
    record = {"event": "provider_failed", "provider": name, "error": type(error).__name__}
    print(json.dumps(record), flush=True)


def create_app(teams, providers, redis: Redis, client: httpx.AsyncClient) -> FastAPI:
    budget = Budget(redis)
    router = Router(providers, client, provider_failed)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        yield
        await client.aclose()
        await redis.aclose()

    app = FastAPI(title="LLM gateway", lifespan=lifespan)

    def team_for(authorization: str) -> str:
        scheme, _, key = authorization.partition(" ")
        team = teams.find(key) if scheme.lower() == "bearer" else None
        if team is None:
            REQUESTS.labels("unknown", "unauthorized").inc()
            raise HTTPException(401, "Unknown API key")
        return team

    @app.exception_handler(RedisError)
    async def budget_store_down(*_):
        REQUESTS.labels("unknown", "budget_store_down").inc()
        return JSONResponse({"detail": "The budget store is unavailable"}, 503)

    @app.get("/healthz")
    async def healthz():
        return {"status": "ok"}

    @app.get("/metrics")
    async def metrics():
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    @app.get("/v1/budget")
    async def show_budget(authorization: str = Header(default="")):
        team = team_for(authorization)
        limit = teams.teams[team].daily_tokens
        return {"team": team, "daily_tokens": limit, "used": await budget.used(team)}

    @app.post("/v1/chat/completions")
    async def chat(request: ChatRequest, authorization: str = Header(default="")):
        team = team_for(authorization)
        started = time.monotonic()

        def finish(outcome: str, **fields) -> None:
            REQUESTS.labels(team, outcome).inc()
            ms = round((time.monotonic() - started) * 1000)
            log(team=team, outcome=outcome, ms=ms, **fields)

        reservation = await budget.reserve(
            team, estimate_tokens(request), teams.teams[team].daily_tokens
        )
        if reservation is None:
            finish("over_budget")
            raise HTTPException(
                429,
                "The team's daily token budget does not cover this request",
                headers={"Retry-After": str(seconds_until_reset())},
            )

        # If the provider reports no usage, the reservation stays as the charge.
        actual = reservation.tokens
        try:
            answer = await router.ask(request.model_dump(exclude_none=True))
            if answer.input_tokens is not None and answer.output_tokens is not None:
                actual = answer.input_tokens + answer.output_tokens
        except RequestRejected as error:
            actual = 0
            finish("rejected", status=error.status)
            raise HTTPException(400, "The provider rejected the request") from error
        except AllProvidersFailed as error:
            actual = 0
            finish("providers_down")
            raise HTTPException(502, "No provider could answer") from error
        finally:
            try:
                await budget.settle(reservation, actual)
            except RedisError:
                # The answer is already paid for. The higher estimate stays on the budget.
                print(json.dumps({"event": "settle_failed", "team": team}), flush=True)

        provider = answer.provider.name
        TOKENS.labels(team, provider, "input").inc(answer.input_tokens or 0)
        TOKENS.labels(team, provider, "output").inc(answer.output_tokens or 0)
        COST.labels(team, provider).inc(answer.cost_usd)
        finish("answered", provider=provider, tokens=actual)
        return JSONResponse(answer.body, headers={"X-Gateway-Provider": provider})

    return app


def app() -> FastAPI:
    return create_app(
        load_teams(os.environ["TEAMS_FILE"]),
        load_providers(os.environ["PROVIDERS_FILE"]),
        Redis.from_url(
            os.environ["REDIS_URL"], socket_timeout=2, socket_connect_timeout=2, retry=None
        ),
        httpx.AsyncClient(),
    )
