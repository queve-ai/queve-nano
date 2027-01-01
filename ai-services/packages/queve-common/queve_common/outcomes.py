"""The result of every request to a process of the image of the portal, the Governance and those that run the services, for
Prometheus (docs/design/error-monitoring.md, 4.2):

    queve_requests_total{area, outcome, reason}

`outcome` is ok, rejected (a refusal that queve gives on purpose, with a reason: quota, limit, saturation,
permission, invalid input) or failed (5xx or an exception). A refusal is capacity or policy, and is counted
apart: only the failures are what the alerts watch.

gunicorn runs several processes: the counters are those of prometheus_client in multiprocess mode, in
PROMETHEUS_MULTIPROC_DIR (entrypoint.sh empties it when gunicorn starts), and /internal/health/metrics adds
up the files of every process. Without that variable (tests, commands) they live in this process.

prometheus_client comes with each piece that uses it. The middleware that counts each request: queve_common.requests.
"""

from __future__ import annotations

import json
import os

from prometheus_client import CollectorRegistry, Counter, generate_latest
from prometheus_client import multiprocess

REQUESTS = Counter("queve_requests_total", "Requests by area and result (ok, rejected, failed)",
                   ["area", "outcome", "reason"])

# The codes of the errors of the API that are refusals of queve, not failures (the "code" of
# {"error": {...}}; projects/apikeys.py, projects/tokens.py, config/features.py; the services, by their SDK).
REJECTION_CODES = {
    # A quota that ran out: the code of queve, and the type of LiteLLM 1.114.1 (docs/design/custom-services.md, 4.7).
    "quota_exceeded", "budget_exceeded", "job_cost_cap", "too_many_jobs", "rate_limited", "saturated", "limit_reached", "limit", "closed",
    "feature_disabled", "forbidden", "not_found", "invalid_params", "invalid_fields", "invalid_request",
    "invalid_api_key", "unauthorized", "project_closed", "not_allowed", "too_large", "unsupported",
    "store_unavailable",
    # A file for the public validator that it does not check (content_credentials.py).
    "too_long", "unreadable", "not_checked",
    # A model of queve without a replica now (projects/decisions.py, unavailable; the admin order that marks it).
    "model_unavailable",
    # A model that answers only in deferred, now (its capacity) or always (`immediate: false` of the catalog).
    "model_deferred_only", "immediate_not_allowed",
    # A service whose tunnel is not connected (docs/design/service-link.md): its listener is not running.
    "service_not_connected",
    # A request that was cut in a donated GPU because its owner needed it: to be asked again (docs/design/custom-services.md, 2.10).
    "owner_preempted",
    # The mirror of the bundles gives as many files as it can: the runner comes back (jobs/runners/bundles.py).
    "mirror_busy",
}
# Paths that are not use: the health checks of Docker and the scrapes of Prometheus.
IGNORED = ("/health", "/internal/jobs/metrics", "/internal/jobs/runner-targets", "/internal/documents/metrics", "/internal/health/metrics")


def reject(request, reason: str) -> None:
    """A view that refuses on purpose (quota, limit, closed…) says why: the request counts as rejected."""
    request.queve_reason = reason


def area_of(request) -> str:
    """The app of the view that answered (documents, jobs, projects…), with "-api" in the API and
    "-internal" in the internal routes: few values, whatever the address."""
    match = getattr(request, "resolver_match", None)
    app = match.func.__module__.split(".")[0] if match is not None and getattr(match, "func", None) else "unresolved"
    path = request.path
    if path.startswith(("/api/", "/v1/")):
        return f"{app}-api"
    if path.startswith("/internal/"):
        return f"{app}-internal"
    return app


def _code_of(response) -> str:
    if getattr(response, "streaming", False) or "json" not in response.get("Content-Type", ""):
        return ""
    try:
        body = json.loads(response.content)
    except ValueError:
        return ""
    error = body.get("error") if isinstance(body, dict) else None
    if not isinstance(error, dict):
        return ""
    code = str(error.get("code") or "")
    # The errors with the form of LiteLLM say their status in `code`, and a refusal in `type` (budget_exceeded).
    kind = str(error.get("type") or "")
    return kind if code.isdigit() and kind in REJECTION_CODES else code


def classify(request, response) -> tuple[str, str]:
    """(outcome, reason) of an answer."""
    reason = getattr(request, "queve_reason", "")
    if reason:
        return "rejected", reason
    status = response.status_code
    if status < 400:
        return "ok", ""
    code = _code_of(response)
    if code in REJECTION_CODES:
        return "rejected", code
    if status < 500:
        return "rejected", "client"
    return "failed", code or str(status)


def count(request, response) -> None:
    if request.path.startswith(IGNORED):
        return
    outcome, reason = classify(request, response)
    REQUESTS.labels(area=area_of(request), outcome=outcome, reason=reason).inc()


def render_requests() -> bytes:
    """The counters of every process of gunicorn, or of this one."""
    if os.environ.get("PROMETHEUS_MULTIPROC_DIR"):
        registry = CollectorRegistry()
        multiprocess.MultiProcessCollector(registry)
        return generate_latest(registry)
    from prometheus_client import REGISTRY

    return generate_latest(REGISTRY)
