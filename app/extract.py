"""Ekstraksi teks dari berbagai format file."""

from __future__ import annotations

import io
import re

MAX_FILE_BYTES = 10 * 1024 * 1024  # 10 MB

TEXT_EXTENSIONS = {".txt", ".md", ".markdown", ".csv", ".tsv", ".json", ".xml", ".log", ".rtf"}


class ExtractError(ValueError):
    """Raised when a file cannot be turned into text."""


def _clean(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\x00", "")
    # rapikan spasi berlebih tapi pertahankan baris baru
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_text(filename: str, data: bytes) -> str:
    """Tebak format dari ekstensi lalu ekstrak teksnya."""
    name = (filename or "").lower()
    ext = "." + name.rsplit(".", 1)[-1] if "." in name else ""

    if not data:
        raise ExtractError("File kosong.")

    if ext in TEXT_EXTENSIONS or (not ext and _looks_like_text(data)):
        return _clean(_decode(data))

    if ext == ".pdf":
        return _clean(_extract_pdf(data))

    if ext == ".docx":
        return _clean(_extract_docx(data))

    if ext in {".html", ".htm"}:
        return _clean(_extract_html(data))

    # fallback: coba sebagai teks biasa
    if _looks_like_text(data):
        return _clean(_decode(data))

    raise ExtractError(
        f"Format '{ext or 'tidak dikenal'}' belum didukung. "
        "Gunakan TXT, MD, PDF, DOCX, atau HTML."
    )


def _looks_like_text(data: bytes) -> bool:
    sample = data[:2048]
    if b"\x00" in sample:
        return False
    try:
        sample.decode("utf-8")
        return True
    except UnicodeDecodeError:
        # masih mungkin teks dengan encoding lain; heuristik byte kontrol
        non_text = sum(b < 9 or (13 < b < 32) for b in sample)
        return non_text / max(1, len(sample)) < 0.05


def _decode(data: bytes) -> str:
    for enc in ("utf-8", "utf-8-sig", "latin-1", "cp1252"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def _extract_pdf(data: bytes) -> str:
    try:
        from pypdf import PdfReader
    except ImportError as exc:  # pragma: no cover
        raise ExtractError("pypdf tidak terpasang di server.") from exc

    try:
        reader = PdfReader(io.BytesIO(data))
        pages = [page.extract_text() or "" for page in reader.pages]
    except Exception as exc:
        raise ExtractError(f"Gagal membaca PDF: {exc}") from exc

    text = "\n\n".join(pages).strip()
    if not text:
        raise ExtractError(
            "PDF tidak mengandung teks yang bisa diambil (mungkin hasil scan). "
            "OCR belum didukung."
        )
    return text


def _extract_docx(data: bytes) -> str:
    try:
        import docx
    except ImportError as exc:  # pragma: no cover
        raise ExtractError("python-docx tidak terpasang di server.") from exc

    try:
        document = docx.Document(io.BytesIO(data))
        parts = [p.text for p in document.paragraphs]
        for table in document.tables:
            for row in table.rows:
                cells = [cell.text.strip() for cell in row.cells]
                if any(cells):
                    parts.append(" | ".join(cells))
    except Exception as exc:
        raise ExtractError(f"Gagal membaca DOCX: {exc}") from exc

    text = "\n".join(parts).strip()
    if not text:
        raise ExtractError("DOCX tidak mengandung teks.")
    return text


def _extract_html(data: bytes) -> str:
    try:
        from bs4 import BeautifulSoup
    except ImportError as exc:  # pragma: no cover
        raise ExtractError("beautifulsoup4 tidak terpasang di server.") from exc

    soup = BeautifulSoup(_decode(data), "html.parser")
    for tag in soup(["script", "style", "noscript", "svg"]):
        tag.decompose()
    return soup.get_text("\n")
