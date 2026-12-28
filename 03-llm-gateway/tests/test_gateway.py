import asyncio
import hashlib
import json

import fakeredis
import httpx
import pytest
from fastapi.testclient import TestClient
from redis.exceptions import ConnectionError as RedisDown

from gateway.budget import Budget
from gateway.config import Providers, Teams
from gateway.main import ChatRequest, create_app, estimate_tokens

AUTH = {"Authorization": "Bearer search-key"}
ASK = {"messages": [{"role": "user", "content": "hello there"}], "max_tokens": 50}
USAGE = {"prompt_tokens": 10, "completion_tokens": 20}


def teams(limit=1000):
    def team(key):
        return {"key_sha256": hashlib.sha256(key.encode()).hexdigest(), "daily_tokens": limit}

    return Teams.model_validate(
        {"teams": {"search": team("search-key"), "support": team("support-key")}}
    )


def providers(cooldown=0):
    def provider(name, price):
        return {
            "name": name,
            "url": f"http://{name}/v1/chat/completions",
            "model": f"{name}-model",
            "usd_per_million_input": price,
            "usd_per_million_output": price,
        }

    return Providers.model_validate(
        {
            "cooldown_seconds": cooldown,
            "providers": [provider("primary", 1), provider("backup", 2)],
        }
    )


class World:
    """The gateway with scripted providers. Each entry is a status, a body or an exception."""

    def __init__(self, limit=1000, cooldown=0, redis=None):
        self.answers = {"primary": 200, "backup": 200}
        self.calls = []
        transport = httpx.MockTransport(self.reply)
        self.client = TestClient(
            create_app(
                teams(limit),
                providers(cooldown),
                redis or fakeredis.FakeAsyncRedis(),
                httpx.AsyncClient(transport=transport),
            )
        )

    def reply(self, request):
        name = request.url.host
        self.calls.append((name, json.loads(request.content)))
        answer = self.answers[name]
        if isinstance(answer, Exception):
            raise answer
        if isinstance(answer, dict):
            return httpx.Response(200, json=answer)
        return httpx.Response(answer, json={"usage": USAGE})

    def ask(self, body=ASK, headers=AUTH):
        return self.client.post("/v1/chat/completions", json=body, headers=headers)

    def used(self, headers=AUTH):
        return self.client.get("/v1/budget", headers=headers).json()["used"]


@pytest.fixture
def world():
    w = World()
    with w.client:
        yield w


@pytest.mark.parametrize("header", [{}, {"Authorization": "Bearer nope"}, {"Authorization": "x"}])
def test_unknown_keys_never_reach_a_provider(world, header):
    assert world.ask(headers=header).status_code == 401
    assert world.calls == []


def test_the_real_usage_replaces_the_estimate(world):
    response = world.ask()
    assert response.status_code == 200
    assert response.headers["X-Gateway-Provider"] == "primary"
    assert world.used() == 30
    assert world.calls[0][1]["model"] == "primary-model"


def test_missing_usage_keeps_the_estimate_as_the_charge(world):
    world.answers["primary"] = {"choices": []}
    world.ask()
    assert world.used() == estimate_tokens(ChatRequest.model_validate(ASK))


@pytest.mark.parametrize("failure", [429, 500, 503, 401, httpx.ReadTimeout("slow")])
def test_a_failing_provider_is_replaced_by_the_next(world, failure):
    world.answers["primary"] = failure
    assert world.ask().headers["X-Gateway-Provider"] == "backup"
    assert world.used() == 30


def test_a_bad_request_is_not_sent_to_the_next_provider(world):
    world.answers["primary"] = 422
    assert world.ask().status_code == 400
    assert [name for name, _ in world.calls] == ["primary"]
    assert world.used() == 0


def test_no_tokens_are_charged_when_every_provider_fails(world):
    world.answers = {"primary": 500, "backup": 500}
    assert world.ask().status_code == 502
    assert world.used() == 0


def test_a_provider_that_just_failed_is_not_tried_first():
    w = World(cooldown=60)
    with w.client:
        w.answers["primary"] = 500
        w.ask()
        w.calls.clear()
        w.ask()
        assert [name for name, _ in w.calls] == ["backup"]


def test_an_empty_budget_stops_one_team_only():
    w = World(limit=100)
    with w.client:
        statuses = [w.ask().status_code for _ in range(4)]
        assert statuses == [200, 200, 429, 429]
        assert w.used() == 60
        assert w.ask(headers={"Authorization": "Bearer support-key"}).status_code == 200


def test_a_refusal_says_when_to_try_again():
    w = World(limit=10)
    with w.client:
        response = w.ask()
        assert response.status_code == 429
        assert 0 < int(response.headers["Retry-After"]) <= 86400
        assert w.calls == []


def test_parallel_requests_cannot_reserve_more_than_the_budget():
    async def run():
        budget = Budget(fakeredis.FakeAsyncRedis())
        results = await asyncio.gather(*(budget.reserve("search", 30, 100) for _ in range(50)))
        return sum(r is not None for r in results), await budget.used("search")

    granted, used = asyncio.run(run())
    assert granted <= 3
    assert used == granted * 30


@pytest.mark.parametrize("extra", [{"n": 5}, {"stream": True}, {"max_tokens": 100_000}])
def test_options_the_budget_does_not_cover_are_refused(world, extra):
    assert world.ask({**ASK, **extra}).status_code == 422
    assert world.calls == []


def test_no_budget_store_means_no_spending():
    redis = fakeredis.FakeAsyncRedis(connected=False)
    w = World(redis=redis)
    with w.client:
        with pytest.raises(RedisDown):
            asyncio.run(redis.ping())
        assert w.ask().status_code == 503
        assert w.calls == []


def test_prompts_are_not_logged(world, capsys):
    world.ask({"messages": [{"role": "user", "content": "my secret diagnosis"}]})
    output = capsys.readouterr().out
    assert '"outcome": "answered"' in output
    assert "diagnosis" not in output


def test_metrics_show_cost_by_team(world):
    world.ask()
    text = world.client.get("/metrics").text
    assert 'gateway_cost_usd_total{provider="primary",team="search"}' in text
