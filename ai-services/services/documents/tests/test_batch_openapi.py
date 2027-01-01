"""A batch of the AI service «Documentos» by the API of the jobs (jobs/api/jobs.py) against its OpenAPI
(openapi.yaml of this service, and config/api/queve-v1.yaml, tag `jobs`): its estimate, the batch, its documents one by one and its ZIP."""

import io
import json

import pytest

from jobs.models import Worker
from jobs.queue import claiming, part_life
from tests.openapi import Conformance

from .test_batch import NOTES, PDFS, conversion, run
from .test_experts_api import key_of

pytestmark = pytest.mark.django_db
CONFORMANCE = Conformance()


def files():
    found = [io.BytesIO((PDFS / "columns.pdf").read_bytes()), io.BytesIO(NOTES.encode())]
    found[0].name, found[1].name = "normativa.pdf", "apuntes.md"
    return found


def test_a_batch_of_documents_follows_the_openapi(client, world, gateway):
    auth = {"HTTP_AUTHORIZATION": f"Bearer {key_of(world.student, world.project)}"}

    def get(path: str):
        response = client.get(path, **auth)
        CONFORMANCE.check("GET", path, response)
        return response

    def post(path: str, data: dict):
        response = client.post(path, data, **auth)
        CONFORMANCE.check("POST", path, response)
        return response

    estimate = post("/api/queve/v1/batches/estimate", {"file": files()})
    assert estimate.status_code == 200 and estimate.json()["object"] == "documents.estimate"
    # queve's: what it would reserve of what the batch would consume.
    reserved = post("/api/queve/v1/jobs", {"type": "documents", "estimate_only": "true", "file": files()})
    assert reserved.status_code == 200 and reserved.json()["object"] == "job.estimate"
    created = post("/api/queve/v1/jobs", {"type": "documents", "summary": "true", "file": files()})
    assert created.status_code == 201, created.content
    job = created.json()["id"]
    worker = Worker.objects.create(name="test-docling", kind="service", slots=[
        {"name": "docling", "resource": "docling", "server": "local", "day": 8, "night": 8}])
    part = claiming.claim(worker)
    part_life.complete(worker, part.pk, json.dumps(conversion(1)).encode(), {"pages": 1})
    assert get(f"/api/queve/v1/batches/{job}/documents").json()["data"][0]["status"] == "converted"
    assert get(f"/api/queve/v1/batches/{job}/documents/1/result?format=md").status_code == 200
    assert get(f"/api/queve/v1/batches/{job}/documents/1/result?format=nothing").status_code == 400
    assert get(f"/api/queve/v1/batches/{job}/documents/9/result").status_code == 404
    assert get(f"/api/queve/v1/jobs/{job}/result?format=zip&partial=true").status_code == 200
    run()
    assert get(f"/api/queve/v1/jobs/{job}").json()["details"]["documents"]["done"] == 2
    assert get(f"/api/queve/v1/jobs/{job}/result?format=zip").status_code == 200
    assert get(f"/api/queve/v1/batches/{job}/documents/2/result?format=summary").status_code == 200
