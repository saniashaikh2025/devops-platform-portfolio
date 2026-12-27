import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
SAMPLE = json.loads((Path(__file__).parents[1] / "sample.json").read_text())


def deployment(**changes):
    base = {"committed_at": "2026-12-01T08:00:00Z", "deployed_at": "2026-12-01T10:00:00Z"}
    return base | changes


def post(*deployments, window_days=7):
    return client.post(
        "/v1/report", json={"window_days": window_days, "deployments": list(deployments)}
    )


def test_sample_report():
    response = client.post("/v1/report", json=SAMPLE)
    assert response.status_code == 200
    assert response.json() == {
        "deployments": 4,
        "deployments_per_day": 0.571,
        "median_lead_time_hours": 4.0,
        "change_failure_rate": 0.5,
        "median_restore_hours": 1.5,
        "unresolved_failures": 1,
    }


def test_no_restore_time_without_failures():
    body = post(deployment()).json()
    assert body["median_restore_hours"] is None
    assert body["change_failure_rate"] == 0


def test_time_zones_are_compared_correctly():
    # 15:30 in India is 10:00 UTC, two hours after the commit.
    body = post(deployment(deployed_at="2026-12-01T15:30:00+05:30")).json()
    assert body["median_lead_time_hours"] == 2


@pytest.mark.parametrize(
    "changes",
    [
        {"deployed_at": "2026-12-01T07:00:00Z"},
        {"deployed_at": "2026-12-01T10:00:00"},
        {"restored_at": "2026-12-01T11:00:00Z"},
        {"failed": True, "restored_at": "2026-12-01T09:00:00Z"},
    ],
    ids=["deployed-before-commit", "no-time-zone", "restored-not-failed", "restored-too-early"],
)
def test_bad_deployments_are_rejected(changes):
    assert post(deployment(**changes)).status_code == 422


def test_empty_list_is_rejected():
    assert post().status_code == 422


def test_metrics_group_unknown_urls():
    client.get("/not-a-page-1")
    client.get("/not-a-page-2")
    text = client.get("/metrics").text
    assert 'route="unmatched"' in text
    assert "not-a-page" not in text
