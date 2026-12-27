"""HTTP API around the DORA calculation, with health checks and Prometheus metrics."""

import time

from fastapi import FastAPI, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel, Field

from app.dora import Deployment, Report, calculate

REQUESTS = Counter("http_requests_total", "HTTP requests", ["method", "route", "status"])
LATENCY = Histogram("http_request_duration_seconds", "HTTP request latency", ["method", "route"])

app = FastAPI(title="DORA metrics service", version="1.0.0")


class ReportRequest(BaseModel):
    window_days: int = Field(ge=1, le=366)
    deployments: list[Deployment] = Field(min_length=1, max_length=5000)


@app.middleware("http")
async def record_metrics(request: Request, call_next):
    start = time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        # Use the route template, not the raw path, so unknown URLs cannot
        # create an unlimited number of metric series.
        route = getattr(request.scope.get("route"), "path", "unmatched")
        REQUESTS.labels(request.method, route, status).inc()
        LATENCY.labels(request.method, route).observe(time.perf_counter() - start)


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/metrics", include_in_schema=False)
def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/v1/report")
def report(body: ReportRequest) -> Report:
    return calculate(body.deployments, body.window_days)
