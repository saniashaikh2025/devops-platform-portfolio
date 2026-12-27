"""Turns the state of a pod into plain findings. No network calls, so it is easy to test."""

ADVICE = {
    "OOMKilled": "The container went over its memory limit. Compare its usage with the limit.",
    "CrashLoopBackOff": "The container keeps exiting. Read the previous container's logs.",
    "ImagePullBackOff": "The image cannot be pulled. Check its name, tag and pull secret.",
    "ErrImagePull": "The image cannot be pulled. Check its name, tag and pull secret.",
    "CreateContainerConfigError": "A ConfigMap or Secret that the pod refers to is missing.",
    "Unschedulable": "No node fits the pod. Check its requests, node selectors and taints.",
    "NotReady": "The container runs but fails its readiness probe.",
}


def diagnose(pod: dict) -> list[dict]:
    """Return one finding per problem. An empty list means the pod is healthy."""
    status = pod.get("status") or {}
    if status.get("phase") == "Succeeded":
        return []
    findings = []
    for condition in status.get("conditions") or []:
        if condition.get("reason") == "Unschedulable":
            findings.append(_finding("Unschedulable", None))

    containers = (status.get("initContainerStatuses") or []) + (
        status.get("containerStatuses") or []
    )
    for container in containers:
        state = container.get("state") or {}
        waiting = (state.get("waiting") or {}).get("reason")
        ended = (
            state.get("terminated") or (container.get("lastState") or {}).get("terminated") or {}
        )
        extra = {"restarts": container.get("restartCount", 0)}
        if ended:
            extra["exit_code"] = ended.get("exitCode")
        if ended.get("reason") == "OOMKilled":
            reason = "OOMKilled"  # the cause; CrashLoopBackOff is only the symptom
        elif waiting and waiting not in ("ContainerCreating", "PodInitializing"):
            reason = waiting
        elif (state.get("terminated") or {}).get("exitCode"):
            reason = ended.get("reason") or "Error"
        elif "running" in state and container.get("ready") is False:
            reason = "NotReady"
        else:
            continue
        findings.append(_finding(reason, container.get("name"), **extra))
    return findings


def _finding(reason: str, container: str | None, **extra) -> dict:
    advice = ADVICE.get(reason, "Read the pod's events and logs.")
    return {"reason": reason, "container": container, "advice": advice, **extra}
