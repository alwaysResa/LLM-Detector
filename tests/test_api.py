"""Test endpoint HTTP: health, deteksi sinkron, dan job async."""

from __future__ import annotations

import time

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)

TEXT = (
    "In today's fast-paced world, organizations must navigate the ever-evolving "
    "landscape. Furthermore, leveraging robust solutions plays a crucial role in "
    "unlocking value. In conclusion, it is worth noting that meticulous attention "
    "underscores this journey."
)


def test_health_aliases():
    assert client.get("/health").status_code == 200
    assert client.get("/api/health").json() == {"ok": True}


def test_detect_sync_heuristic_only():
    res = client.post("/api/detect", data={"text": TEXT, "use_llm": "false"})
    assert res.status_code == 200
    body = res.json()
    assert body["document"]["llm_used"] is False
    assert body["document"]["sentences"] >= 1
    assert body["text"] == TEXT


def test_detect_rejects_short_text():
    res = client.post("/api/detect", data={"text": "pendek", "use_llm": "false"})
    assert res.status_code == 400


def test_job_flow():
    created = client.post("/api/jobs", data={"text": TEXT, "use_llm": "false"})
    assert created.status_code == 200
    job_id = created.json()["job_id"]

    body = {}
    for _ in range(100):
        body = client.get(f"/api/jobs/{job_id}").json()
        if body["status"] != "running":
            break
        time.sleep(0.05)

    assert body["status"] == "done", body
    assert body["result"]["document"]["words"] > 10


def test_unknown_job_returns_404():
    assert client.get("/api/jobs/tidak-ada").status_code == 404
