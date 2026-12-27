import asyncio
import json

import pytest
from kubernetes import client
from kubernetes.client.exceptions import ApiException
from mcp import Client

from triage import server


class FakeCore:
    def read_namespaced_pod_log(self, pod, namespace, **options):
        self.options = options
        if pod == "missing":
            raise ApiException(status=404, reason="Not Found")
        return "token=abc123\nboom"

    def list_namespaced_pod(self, namespace, **_):
        waiting = client.V1ContainerStateWaiting(reason="ImagePullBackOff")
        status = client.V1ContainerStatus(
            name="app",
            image="app",
            image_id="",
            ready=False,
            restart_count=0,
            state=client.V1ContainerState(waiting=waiting),
        )
        pod = client.V1Pod(
            metadata=client.V1ObjectMeta(name="search-1"),
            status=client.V1PodStatus(phase="Pending", container_statuses=[status]),
        )
        return client.V1PodList(items=[pod])


@pytest.fixture
def core(monkeypatch):
    fake = FakeCore()
    monkeypatch.setattr(server, "core", lambda: fake)
    monkeypatch.setattr(server, "NAMESPACES", frozenset({"shop"}))
    return fake


def call(tool, **arguments):
    async def run():
        async with Client(server.server) as mcp_client:
            return await mcp_client.call_tool(tool, arguments)

    return asyncio.run(run())


def test_every_tool_is_marked_read_only():
    async def run():
        async with Client(server.server) as mcp_client:
            return (await mcp_client.list_tools()).tools

    tools = asyncio.run(run())
    assert {t.name for t in tools} == {"list_unhealthy_pods", "explain_pod", "pod_logs"}
    assert all(t.annotations.read_only_hint for t in tools)


def test_unhealthy_pods_come_back_as_structured_data(core):
    answer = call("list_unhealthy_pods", namespace="shop").structured_content
    assert answer["checked"] == 1
    assert answer["unhealthy"][0]["findings"][0]["reason"] == "ImagePullBackOff"


def test_logs_are_masked_and_line_count_is_capped(core):
    result = call("pod_logs", namespace="shop", pod="web", lines=99999)
    assert "abc123" not in str(result) and "boom" in str(result)
    assert core.options["tail_lines"] == server.MAX_LINES


def test_other_namespaces_are_denied_and_audited(core, caplog):
    with caplog.at_level("INFO", logger="audit"):
        result = call("pod_logs", namespace="kube-system", pod="etcd")
    assert result.is_error and "not allowed" in str(result)
    entry = json.loads(caplog.records[-1].message)
    assert (entry["outcome"], entry["pod"]) == ("denied", "etcd")


def test_api_errors_reach_the_agent_in_short_form(core):
    result = call("pod_logs", namespace="shop", pod="missing")
    assert result.is_error and "404 Not Found" in str(result)
