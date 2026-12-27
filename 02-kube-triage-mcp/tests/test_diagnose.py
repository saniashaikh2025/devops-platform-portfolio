from triage.diagnose import diagnose


def pod(phase="Running", conditions=None, **container):
    container = {"name": "app", "restartCount": 0, **container}
    status = {"phase": phase, "conditions": conditions or [], "containerStatuses": [container]}
    return {"status": status}


def reasons(p):
    return [f["reason"] for f in diagnose(p)]


def test_healthy_finished_and_starting_pods_have_no_findings():
    assert reasons(pod(ready=True, state={"running": {}})) == []
    assert reasons(pod(phase="Succeeded", state={"terminated": {"exitCode": 0}})) == []
    assert reasons(pod(phase="Pending", state={"waiting": {"reason": "ContainerCreating"}})) == []


def test_out_of_memory_wins_over_crash_loop():
    p = pod(
        restartCount=4,
        state={"waiting": {"reason": "CrashLoopBackOff"}},
        lastState={"terminated": {"reason": "OOMKilled", "exitCode": 137}},
    )
    assert reasons(p) == ["OOMKilled"]
    assert diagnose(p)[0]["exit_code"] == 137


def test_waiting_not_ready_and_failed_containers():
    assert reasons(pod(state={"waiting": {"reason": "ImagePullBackOff"}})) == ["ImagePullBackOff"]
    assert reasons(pod(ready=False, state={"running": {}})) == ["NotReady"]
    failed = {"terminated": {"reason": "Error", "exitCode": 1}}
    assert reasons(pod(phase="Failed", state=failed)) == ["Error"]


def test_unschedulable_pod_without_container_status():
    p = {"status": {"phase": "Pending", "conditions": [{"reason": "Unschedulable"}]}}
    assert reasons(p) == ["Unschedulable"]
