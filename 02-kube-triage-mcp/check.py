"""Calls the running server the way an AI agent would, and checks every answer."""

import asyncio
import sys

from mcp import Client

EXPECTED = {
    "checkout": {"CrashLoopBackOff", "Error"},
    "search": {"ImagePullBackOff", "ErrImagePull"},
    "reports": {"OOMKilled"},
}


async def call(client, tool, **arguments):
    result = await client.call_tool(tool, arguments)
    return result.is_error, result.structured_content or str(result.content)


async def main(url: str) -> None:
    async with Client(url) as client:
        for _ in range(45):
            _, answer = await call(client, "list_unhealthy_pods", namespace="shop")
            pods = {p["pod"].split("-")[0]: p for p in answer["unhealthy"]}
            found = {name: p["findings"][0]["reason"] for name, p in pods.items()}
            if all(found.get(name) in reasons for name, reasons in EXPECTED.items()):
                break
            await asyncio.sleep(2)
        print("Found:", found)
        assert found.keys() == EXPECTED.keys(), "wrong set of unhealthy pods"
        assert all(found[name] in reasons for name, reasons in EXPECTED.items())

        pod = pods["checkout"]["pod"]
        for _ in range(30):  # a container that just restarted may have no log yet
            failed, logs = await call(client, "pod_logs", namespace="shop", pod=pod)
            if not failed and "connection refused" in logs["log"]:
                break
            await asyncio.sleep(1)
        assert not failed, logs
        print(logs["log"])
        assert "connection refused" in logs["log"]
        assert "not-a-real-password" not in logs["log"], "a credential leaked"

        _, details = await call(client, "explain_pod", namespace="shop", pod=pods["search"]["pod"])
        assert any("shop/search" in e["message"] for e in details["events"])

        failed, answer = await call(client, "list_unhealthy_pods", namespace="kube-system")
        assert failed, "another namespace was readable"
        print("kube-system:", answer)
    print("Agent check passed")


asyncio.run(main(sys.argv[1]))
