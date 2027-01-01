"""The calls of the tests to the contract of the engine (api.yaml), each answer checked against it."""

from __future__ import annotations

import time

import httpx

# A real engine loads its model in minutes, and makes a piece in minutes.
TIMEOUT = 60
WAIT = 3600


def call(engine, contract, method: str, path: str, body: dict | None = None, key: str | None = None):
    url, given = engine
    key = given if key is None else key
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    answer = httpx.request(method, f"{url}{path}", json=body, headers=headers, timeout=TIMEOUT)
    json_answer = answer.headers.get("content-type", "").startswith("application/json")
    contract.check(method, path, answer.status_code, answer.json() if json_answer else None)
    return answer


def ready(engine, contract, seconds: int = 1800) -> dict:
    """Its health once its model is loaded: 503 while it loads, 500 if it could not."""
    deadline = time.time() + seconds
    while True:
        answer = call(engine, contract, "GET", "/health", key="")
        health = answer.json()
        assert answer.status_code != 500 and not health["load_error"], health["load_error"]
        if answer.status_code == 200 or time.time() > deadline:
            return health
        time.sleep(2)


def wait(engine, contract, job_id: str, seconds: int = WAIT) -> dict:
    deadline = time.time() + seconds
    while time.time() < deadline:
        job = call(engine, contract, "GET", f"/v1/jobs/{job_id}").json()
        if job["status"] in ("done", "failed", "cancelled"):
            return job
        time.sleep(0.2)
    raise AssertionError(job)
