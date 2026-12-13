"""Server FastAPI untuk SubQ AI Detector."""

from __future__ import annotations

import asyncio
import os
import time
import uuid
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, Response, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .analyzer import analyze_heuristics, build_result, split_sentences
from .extract import MAX_FILE_BYTES, ExtractError, extract_text
from .llm import DEFAULT_BASE_URL, DEFAULT_MODEL, LLMError
from .llm import analyze as llm_analyze
from .report import build_pdf

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
MAX_TEXT_CHARS = 2_000_000

# Job async disimpan di memori: cukup untuk satu instance server.
JOB_TTL_SECONDS = 3600
MAX_JOBS = 10

app = FastAPI(title="SubQ AI Detector", version="1.0.0")

# Konfigurasi runtime. API key hanya hidup di server, tidak pernah dikirim balik.
# RESA_* adalah nama baru; SUBQ_* tetap dibaca agar konfigurasi lama tidak hilang.
state: dict[str, str] = {
    "api_key": (
        os.getenv("RESA_API_KEY") or os.getenv("SUBQ_API_KEY") or ""
    ).strip(),
    "base_url": (
        os.getenv("RESA_BASE_URL")
        or os.getenv("SUBQ_BASE_URL")
        or DEFAULT_BASE_URL
    ).strip()
    or DEFAULT_BASE_URL,
    "model": (
        os.getenv("RESA_MODEL") or os.getenv("SUBQ_MODEL") or DEFAULT_MODEL
    ).strip()
    or DEFAULT_MODEL,
}

jobs: dict[str, dict] = {}


class KeyPayload(BaseModel):
    api_key: str = ""


@app.get("/health")
@app.get("/api/health")
def health() -> dict:
    return {"ok": True}


@app.get("/api/config")
def config() -> dict:
    return {
        "llm_available": bool(state["api_key"]),
        "model": state["model"],
        "base_url": state["base_url"],
        "max_upload_mb": MAX_FILE_BYTES // (1024 * 1024),
        "max_text_chars": MAX_TEXT_CHARS,
    }


@app.post("/api/key")
def set_key(payload: KeyPayload) -> dict:
    key = payload.api_key.strip()
    if not key:
        raise HTTPException(status_code=400, detail="API key kosong.")
    if len(key) > 500 or any(c.isspace() for c in key):
        raise HTTPException(status_code=400, detail="Format API key tidak valid.")
    state["api_key"] = key
    return {"configured": True}


# ---------------------------------------------------------------------------
# Pipeline deteksi (dipakai endpoint sinkron maupun job async)
# ---------------------------------------------------------------------------


async def _prepare_input(
    file: UploadFile | None, text: str | None
) -> tuple[str, str, str, list[str]]:
    """Validasi input dan kembalikan (content, source_name, source_kind, warnings)."""
    if file is not None and file.filename:
        data = await file.read()
        if len(data) > MAX_FILE_BYTES:
            raise HTTPException(
                status_code=413,
                detail=f"File terlalu besar (maks {MAX_FILE_BYTES // (1024 * 1024)} MB).",
            )
        try:
            content = extract_text(file.filename, data)
        except ExtractError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        source_name, source_kind = file.filename, "file"
    elif text and text.strip():
        content, source_name, source_kind = text, "Teks tempelan", "text"
    else:
        raise HTTPException(status_code=400, detail="Upload file atau tempel teks dulu.")

    if len(content.strip()) < 20:
        raise HTTPException(status_code=400, detail="Teks terlalu pendek (minimal 20 karakter).")

    warnings: list[str] = []
    if len(content) > MAX_TEXT_CHARS:
        content = content[:MAX_TEXT_CHARS]
        warnings.append(
            f"Teks dipotong ke {MAX_TEXT_CHARS:,} karakter untuk dibatasi biaya analisis."
        )
    return content, source_name, source_kind, warnings


async def _analyze(
    content: str,
    source_name: str,
    source_kind: str,
    sensitivity: int,
    use_llm: bool,
    warnings: list[str],
) -> dict:
    sentences = split_sentences(content)
    heur = analyze_heuristics(content, sentences)

    llm_result = None
    if use_llm and state["api_key"]:
        try:
            llm_result = await llm_analyze(
                content, sentences, state["api_key"], state["base_url"], state["model"]
            )
            if llm_result.get("truncated"):
                warnings.append(
                    f"Dokumen sangat panjang: LLM menganalisis {llm_result['chunks']} bagian "
                    "yang mewakili keseluruhan dokumen. Heuristik tetap mencakup seluruh teks."
                )
            if llm_result.get("errors"):
                warnings.append(
                    "Sebagian analisis LLM gagal: " + "; ".join(llm_result["errors"][:2])
                )
        except LLMError as exc:
            warnings.append(f"Analisis LLM tidak tersedia: {exc}")
        except Exception as exc:  # noqa: BLE001 - tetap beri hasil heuristik
            warnings.append(f"Analisis LLM gagal: {type(exc).__name__}: {exc}")
    elif use_llm:
        warnings.append(
            "API key Resa AI belum diatur. Hasil memakai mode heuristik saja "
            "(atribusi model & penilaian konteks tidak aktif)."
        )

    sensitivity = max(0, min(100, int(sensitivity)))
    result = build_result(
        content, sentences, heur, llm_result, sensitivity, warnings, state["model"]
    )
    result["source"] = {"name": source_name, "kind": source_kind}
    return result


# ---------------------------------------------------------------------------
# Endpoint sinkron (teks pendek / cepat)
# ---------------------------------------------------------------------------


@app.post("/api/detect")
async def detect(
    file: UploadFile | None = File(default=None),
    text: str | None = Form(default=None),
    sensitivity: int = Form(default=50),
    use_llm: bool = Form(default=True),
) -> dict:
    content, name, kind, warnings = await _prepare_input(file, text)
    return await _analyze(content, name, kind, sensitivity, use_llm, warnings)


# ---------------------------------------------------------------------------
# Endpoint job async (aman untuk analisis LLM yang panjang lewat proxy publik)
# ---------------------------------------------------------------------------


def _cleanup_jobs() -> None:
    now = time.time()
    for job_id in [j for j, job in jobs.items() if now - job["created"] > JOB_TTL_SECONDS]:
        jobs.pop(job_id, None)
    if len(jobs) > MAX_JOBS:
        for job_id, _ in sorted(jobs.items(), key=lambda kv: kv[1]["created"])[
            : len(jobs) - MAX_JOBS
        ]:
            jobs.pop(job_id, None)


@app.post("/api/jobs")
async def create_job(
    file: UploadFile | None = File(default=None),
    text: str | None = Form(default=None),
    sensitivity: int = Form(default=50),
    use_llm: bool = Form(default=True),
) -> dict:
    content, name, kind, warnings = await _prepare_input(file, text)
    _cleanup_jobs()

    job_id = uuid.uuid4().hex
    jobs[job_id] = {
        "id": job_id,
        "status": "running",
        "created": time.time(),
        "source": name,
        "result": None,
        "error": None,
    }

    async def runner() -> None:
        try:
            result = await _analyze(content, name, kind, sensitivity, use_llm, warnings)
            jobs[job_id].update(status="done", result=result)
        except Exception as exc:  # noqa: BLE001 - dilaporkan lewat status job
            jobs[job_id].update(status="error", error=f"{type(exc).__name__}: {exc}")

    asyncio.create_task(runner())
    return {"job_id": job_id, "status": "running"}


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str) -> dict:
    job = jobs.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job tidak ditemukan atau sudah kedaluwarsa.")
    return {
        "job_id": job_id,
        "status": job["status"],
        "source": job["source"],
        "result": job["result"],
        "error": job["error"],
    }


@app.post("/api/report/pdf")
def report_pdf(result: dict) -> Response:
    """Buat laporan PDF dari objek hasil analisis yang dikirim frontend."""
    if not isinstance(result, dict) or "document" not in result:
        raise HTTPException(status_code=400, detail="Payload laporan tidak valid.")
    if len(str(result.get("text") or "")) > MAX_TEXT_CHARS + 10:
        raise HTTPException(status_code=413, detail="Teks laporan terlalu besar.")
    try:
        pdf = build_pdf(result)
    except Exception as exc:  # noqa: BLE001 - jangan bocorkan traceback ke klien
        raise HTTPException(status_code=500, detail=f"Gagal membuat PDF: {exc}") from exc
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": 'attachment; filename="jean-love-wowo-report.pdf"'
        },
    )


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")
