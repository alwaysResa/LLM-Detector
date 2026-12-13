"""Test generator laporan PDF dan endpoint-nya."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.analyzer import analyze_heuristics, build_result, split_sentences
from app.main import app
from app.report import build_pdf

client = TestClient(app)

TEXT = (
    "In today's fast-paced world, organizations must navigate the ever-evolving "
    "landscape. Furthermore, leveraging robust solutions plays a crucial role in "
    "unlocking value. In conclusion, it is worth noting that meticulous attention "
    "underscores this journey."
)


def _result() -> dict:
    sentences = split_sentences(TEXT)
    heur = analyze_heuristics(TEXT, sentences)
    return build_result(
        TEXT, sentences, heur, None, 50, ["contoh peringatan"], "subq-savant-1.4"
    )


def test_build_pdf_returns_valid_header():
    pdf = build_pdf(_result())
    assert pdf.startswith(b"%PDF")
    assert len(pdf) > 2000


def test_build_pdf_handles_empty_result():
    pdf = build_pdf({})
    assert pdf.startswith(b"%PDF")


def test_pdf_endpoint():
    res = client.post("/api/report/pdf", json=_result())
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("application/pdf")
    assert res.content.startswith(b"%PDF")


def test_pdf_endpoint_rejects_invalid_payload():
    assert client.post("/api/report/pdf", json={"foo": "bar"}).status_code == 400
