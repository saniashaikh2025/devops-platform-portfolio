"""Plays the applications. Runs inside the cluster: python check.py <step>."""

import os
import socket
import sys
from concurrent.futures import ThreadPoolExecutor

import httpx

URL = "http://gateway.llm-gateway"
BODY = {"messages": [{"role": "user", "content": "Say hello to the team"}], "max_tokens": 100}


def headers(team: str) -> dict:
    return {"Authorization": "Bearer " + os.environ[f"{team.upper()}_KEY"]}


def ask(team: str) -> httpx.Response:
    # A new connection each time, so that both gateway replicas get requests.
    return httpx.post(f"{URL}/v1/chat/completions", json=BODY, headers=headers(team), timeout=30)


def providers(count: int) -> set[str]:
    answers = [ask("support") for _ in range(count)]
    assert all(a.status_code == 200 for a in answers), [a.status_code for a in answers]
    return {a.headers["X-Gateway-Provider"] for a in answers}


def budget() -> None:
    bad = httpx.post(f"{URL}/v1/chat/completions", json=BODY, headers={"Authorization": "Bearer x"})
    assert bad.status_code == 401
    with ThreadPoolExecutor(20) as pool:
        codes = [r.status_code for r in pool.map(ask, ["search"] * 300)]
    state = httpx.get(f"{URL}/v1/budget", headers=headers("search")).json()
    print(f"{codes.count(200)} answered, {codes.count(429)} refused, {state}")
    assert set(codes) == {200, 429}
    assert state["used"] <= state["daily_tokens"]
    assert providers(1) == {"primary"}, "another team must not be affected"


def fallback() -> None:
    assert providers(20) == {"backup"}
    print("20 requests answered by the backup provider")


def store_down() -> None:
    code = ask("support").status_code
    assert code == 503, code
    print("refused with 503 while the budget store is down")


def bypass() -> None:
    for host, port in (("provider-primary", 80), ("budget-store", 6379)):
        socket.getaddrinfo(f"{host}.llm-gateway", port)  # A wrong name must not look like a block.
        try:
            httpx.get(f"http://{host}.llm-gateway:{port}/healthz", timeout=5)
        except (httpx.ConnectTimeout, httpx.ConnectError) as error:
            print(f"{host}: blocked ({type(error).__name__})")
        else:
            raise AssertionError(f"{host} is reachable without the gateway")


{"budget": budget, "fallback": fallback, "store-down": store_down, "bypass": bypass}[sys.argv[1]]()
