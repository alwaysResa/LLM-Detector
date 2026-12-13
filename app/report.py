"""Generator laporan PDF dari hasil analisis, memakai ReportLab."""

from __future__ import annotations

import io
from datetime import datetime
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

INK = colors.HexColor("#1B1A17")
INK_2 = colors.HexColor("#3D3A33")
MUTED = colors.HexColor("#6B675C")
LINE = colors.HexColor("#E3DFD4")
ACCENT = colors.HexColor("#8E2F45")
HUMAN = colors.HexColor("#2E6B4F")
MIXED = colors.HexColor("#8A6414")
AI = colors.HexColor("#A5303F")
TRACK = colors.HexColor("#EEE9DF")

HUMAN_BG = "#EAF3ED"
MIXED_BG = "#FBF3DE"
AI_BG = "#FBE9EC"

PAGE_W, PAGE_H = A4
MARGIN = 18 * mm
CONTENT_W = PAGE_W - 2 * MARGIN


# ---------------------------------------------------------------------------
# Utilitas
# ---------------------------------------------------------------------------


def _safe(text) -> str:
    """Ganti karakter di luar WinAnsi agar font bawaan PDF tidak error."""
    out = []
    for ch in str(text if text is not None else ""):
        try:
            ch.encode("cp1252")
        except UnicodeEncodeError:
            out.append("?")
        else:
            out.append(ch)
    return "".join(out)


def _esc(text) -> str:
    return escape(_safe(text))


def _as_float(value, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _severity(score: float, low: float, high: float) -> str:
    if score < low:
        return "human"
    if score <= high:
        return "mixed"
    return "ai"


def _color_for(severity: str) -> colors.Color:
    return {"human": HUMAN, "mixed": MIXED, "ai": AI}.get(severity, MUTED)


def _bg_for(severity: str) -> str:
    return {"human": HUMAN_BG, "mixed": MIXED_BG, "ai": AI_BG}.get(severity, "#FFFFFF")


def _styles() -> dict[str, ParagraphStyle]:
    return {
        "eyebrow": ParagraphStyle(
            "eyebrow", fontName="Helvetica-Bold", fontSize=7.5, leading=10,
            textColor=MUTED, spaceAfter=3,
        ),
        "h1": ParagraphStyle(
            "h1", fontName="Times-Bold", fontSize=22, leading=26, textColor=INK,
            spaceAfter=2,
        ),
        "h2": ParagraphStyle(
            "h2", fontName="Helvetica-Bold", fontSize=8, leading=10, textColor=MUTED,
            spaceBefore=10, spaceAfter=5,
        ),
        "body": ParagraphStyle(
            "body", fontName="Helvetica", fontSize=9.2, leading=14, textColor=INK_2,
        ),
        "small": ParagraphStyle(
            "small", fontName="Helvetica", fontSize=7.6, leading=10.4, textColor=MUTED,
        ),
        "cell": ParagraphStyle(
            "cell", fontName="Helvetica", fontSize=8.2, leading=11, textColor=INK_2,
        ),
        "mono": ParagraphStyle(
            "mono", fontName="Courier", fontSize=8.4, leading=11, textColor=INK,
        ),
        "score": ParagraphStyle(
            "score", fontName="Times-Bold", fontSize=40, leading=42, textColor=INK,
        ),
        "verdict": ParagraphStyle(
            "verdict", fontName="Times-Bold", fontSize=15, leading=18, textColor=INK,
        ),
    }


def _section(title: str, st: dict) -> list:
    return [
        Paragraph(title.upper(), st["h2"]),
        HRFlowable(width="100%", thickness=0.5, color=LINE, spaceAfter=6),
    ]


def _meter(pct: float, color: colors.Color, segments: int = 40) -> Table:
    pct = max(0.0, min(100.0, pct))
    filled = int(round(pct / 100 * segments))
    table = Table(
        [[""] * segments],
        colWidths=[CONTENT_W / segments] * segments,
        rowHeights=[3.0 * mm],
    )
    cmds = [
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
    ]
    for i in range(segments):
        cmds.append(
            ("BACKGROUND", (i, 0), (i, 0), color if i < filled else TRACK)
        )
    table.setStyle(TableStyle(cmds))
    return table


def _footer(canvas, doc) -> None:
    canvas.saveState()
    canvas.setStrokeColor(LINE)
    canvas.setLineWidth(0.5)
    canvas.line(MARGIN, 14 * mm, PAGE_W - MARGIN, 14 * mm)
    canvas.setFont("Helvetica", 7.2)
    canvas.setFillColor(MUTED)
    canvas.drawString(MARGIN, 10 * mm, "Jean Love Wowo · AI Text Detector")
    canvas.drawRightString(
        PAGE_W - MARGIN, 10 * mm, f"Powered by Resa AI · halaman {doc.page}"
    )
    canvas.restoreState()


# ---------------------------------------------------------------------------
# Bagian-bagian laporan
# ---------------------------------------------------------------------------


def _date_label() -> str:
    months = [
        "Januari", "Februari", "Maret", "April", "Mei", "Juni",
        "Juli", "Agustus", "September", "Oktober", "November", "Desember",
    ]
    now = datetime.now()
    return f"Dibuat {now.day} {months[now.month - 1]} {now.year}, {now:%H:%M}"


def _summary(result: dict, st: dict) -> list:
    doc = result.get("document") or {}
    verdict = doc.get("verdict") or {}
    low = _as_float(verdict.get("low"), 20)
    high = _as_float(verdict.get("high"), 55)
    score = _as_float(doc.get("overall_ai"))
    severity = _severity(score, low, high)

    left = [
        Paragraph(f"{score:.0f}%", st["score"]),
        Paragraph(_esc(verdict.get("label", "-")), st["verdict"]),
        Paragraph(
            f"Keyakinan: {_esc(doc.get('confidence', '-'))} · "
            f"Skor manusia: {100 - score:.0f}%",
            st["small"],
        ),
    ]
    llm = doc.get("llm_score")
    llm_text = f"{llm}%" if llm is not None else "tidak aktif"
    source = result.get("source") or {}
    right = [
        Paragraph(f"Berbasis: <b>{_esc(doc.get('sentences', 0))}</b> kalimat · "
                  f"<b>{_esc(doc.get('words', 0))}</b> kata", st["small"]),
        Paragraph(f"Sumber: <b>{_esc(source.get('name', 'teks'))}</b>", st["small"]),
        Paragraph(f"LLM (Resa AI): <b>{_esc(llm_text)}</b> · "
                  f"Heuristik: <b>{_esc(doc.get('heuristic_score', 0))}%</b>", st["small"]),
        Paragraph(f"Ambang verdict: {low:.0f}% / {high:.0f}%", st["small"]),
    ]
    table = Table([[left, right]], colWidths=[CONTENT_W * 0.52, CONTENT_W * 0.48])
    table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (0, 0), 8),
    ]))
    return [
        Paragraph("LAPORAN DETEKSI TEKS AI", st["eyebrow"]),
        Paragraph("Hasil analisis dokumen", st["h1"]),
        Paragraph(
            _date_label(), st["small"]
        ),
        Spacer(1, 6 * mm),
        table,
        Spacer(1, 3 * mm),
        _meter(score, _color_for(severity)),
        Spacer(1, 1.5 * mm),
    ]


def _attribution(result: dict, st: dict) -> list:
    items = [a for a in (result.get("model_attribution") or []) if isinstance(a, dict)]
    doc = result.get("document") or {}
    source = doc.get("attribution_source", "heuristik")
    flow = _section(f"Atribusi model ({source}, spekulatif)", st)
    if not items:
        flow.append(Paragraph("Tidak ada atribusi yang bisa ditampilkan.", st["small"]))
        return flow

    rows = [[
        Paragraph("Model", st["small"]),
        Paragraph("Keyakinan", st["small"]),
        Paragraph("Bukti", st["small"]),
    ]]
    for item in items[:6]:
        conf = max(0.0, min(1.0, _as_float(item.get("confidence"))))
        rows.append([
            Paragraph(_esc(item.get("model", "-")), st["cell"]),
            Paragraph(f"{conf * 100:.0f}%", st["mono"]),
            Paragraph(_esc(item.get("evidence", "")), st["small"]),
        ])
    table = Table(rows, colWidths=[42 * mm, 18 * mm, CONTENT_W - 60 * mm], repeatRows=1)
    table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, 0), 0.5, LINE),
        ("LINEBELOW", (0, 1), (-1, -1), 0.35, colors.HexColor("#F0EDE6")),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
    ]))
    flow.append(table)
    flow.append(Paragraph(
        "Identifikasi model tidak bisa pasti; confidence dibatasi 60% dan hanya "
        "menunjukkan kemiripan gaya.",
        st["small"],
    ))
    return flow


def _slop(result: dict, st: dict) -> list:
    items = [s for s in (result.get("slop") or []) if isinstance(s, dict)]
    flow = _section("Frasa AI-slop", st)
    if not items:
        flow.append(Paragraph("Tidak ada frasa AI-slop yang cocok dengan leksikon.", st["small"]))
        return flow
    rows = [[
        Paragraph("Frasa", st["small"]),
        Paragraph("Jumlah", st["small"]),
        Paragraph("Kategori", st["small"]),
        Paragraph("Catatan", st["small"]),
    ]]
    for item in items[:18]:
        rows.append([
            Paragraph(_esc(item.get("term", "-")), st["cell"]),
            Paragraph(f"×{_esc(item.get('count', 0))}", st["mono"]),
            Paragraph(_esc(item.get("category", "-")), st["small"]),
            Paragraph(_esc(item.get("reason", "")), st["small"]),
        ])
    table = Table(
        rows, colWidths=[52 * mm, 14 * mm, 24 * mm, CONTENT_W - 90 * mm], repeatRows=1
    )
    table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, 0), 0.5, LINE),
        ("LINEBELOW", (0, 1), (-1, -1), 0.35, colors.HexColor("#F0EDE6")),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
    ]))
    flow.append(table)
    return flow


def _stats(result: dict, st: dict) -> list:
    stats = result.get("stats") or {}
    labels = {
        "characters": "Karakter", "words": "Kata", "sentences": "Kalimat",
        "paragraphs": "Paragraf", "avg_sentence_words": "Rata-rata kata/kalimat",
        "sentence_stdev": "Std. deviasi", "burstiness": "Burstiness",
        "unique_words": "Kata unik", "ttr": "Type-token ratio",
        "transition_density": "Transisi /100 kata",
        "contractions_per_100w": "Kontraksi /100 kata", "em_dashes": "Em dash",
        "slop_hits": "Frasa slop", "slop_weight": "Bobot slop",
    }
    items = list(stats.items())
    flow = _section("Statistik stilometri", st)
    if not items:
        flow.append(Paragraph("Tidak ada statistik.", st["small"]))
        return flow

    rows = []
    for i in range(0, len(items), 3):
        chunk = items[i : i + 3]
        row = []
        for key, value in chunk:
            row += [Paragraph(_esc(labels.get(key, key)), st["small"]),
                    Paragraph(_esc(value), st["mono"])]
        while len(row) < 6:
            row.append("")
        rows.append(row)
    table = Table(rows, colWidths=[CONTENT_W / 6] * 6)
    table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("LINEBELOW", (0, 0), (-1, -1), 0.3, colors.HexColor("#F0EDE6")),
    ]))
    flow.append(table)
    return flow


def _components(result: dict, st: dict) -> list:
    components = result.get("components") or {}
    flow = _section("Komponen skor heuristik", st)
    if not components:
        flow.append(Paragraph("Tidak ada komponen.", st["small"]))
        return flow
    rows = []
    for key, comp in sorted(
        components.items(), key=lambda kv: -_as_float((kv[1] or {}).get("weight"))
    ):
        if not isinstance(comp, dict):
            continue
        rows.append([
            Paragraph(f"<b>{_esc(comp.get('label', key))}</b>", st["cell"]),
            Paragraph(f"bobot {_as_float(comp.get('weight')) * 100:.0f}%", st["small"]),
            Paragraph(f"{_as_float(comp.get('score')):.1f}", st["mono"]),
            Paragraph(_esc(comp.get("detail", "")), st["small"]),
        ])
    table = Table(
        rows, colWidths=[70 * mm, 20 * mm, 14 * mm, CONTENT_W - 104 * mm]
    )
    table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, -1), 0.35, colors.HexColor("#F0EDE6")),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
    ]))
    flow.append(table)
    return flow


def _highlight(result: dict, st: dict, low: float, high: float) -> list:
    text = result.get("text") or ""
    sentences = [s for s in (result.get("sentences") or []) if isinstance(s, dict)]
    spans = [m for m in (result.get("slop_spans") or []) if isinstance(m, dict)]
    flow = _section("Teks ter-highlight", st)
    if not text or not sentences:
        flow.append(Paragraph("Tidak ada teks untuk ditampilkan.", st["small"]))
        return flow

    sentences.sort(key=lambda s: _as_float(s.get("start")))
    groups: list[tuple] = []
    for s in sentences:
        key = s.get("paragraph", 0)
        if not groups or groups[-1][0] != key:
            groups.append((key, [s]))
        else:
            groups[-1][1].append(s)

    cursor = 0
    for _, group in groups:
        inner: list[str] = []
        for s in group:
            start = int(_as_float(s.get("start")))
            end = int(_as_float(s.get("end")))
            if end <= start or start < cursor or start >= len(text):
                continue
            end = min(end, len(text))
            if start > cursor:
                inner.append(_esc(text[cursor:start]))
            severity = _severity(_as_float(s.get("ai")), low, high)
            inner.append(f'<font backColor="{_bg_for(severity)}">')
            inner_cursor = start
            for m in spans:
                ms = int(_as_float(m.get("start")))
                me = int(_as_float(m.get("end")))
                if ms < inner_cursor or me > end:
                    continue
                inner.append(_esc(text[inner_cursor:ms]))
                inner.append(f'<u color="#8E2F45">{_esc(text[ms:me])}</u>')
                inner_cursor = me
            inner.append(_esc(text[inner_cursor:end]))
            inner.append("</font> ")
            cursor = end
        flow.append(Paragraph("".join(inner), st["body"]))
        flow.append(Spacer(1, 2.4 * mm))
    if cursor < len(text):
        flow.append(Paragraph(_esc(text[cursor:]), st["body"]))
    return flow


def _sentence_table(result: dict, st: dict, low: float, high: float) -> list:
    sentences = [s for s in (result.get("sentences") or []) if isinstance(s, dict)]
    flow = _section("Skor per kalimat", st)
    if not sentences:
        flow.append(Paragraph("Tidak ada kalimat.", st["small"]))
        return flow

    rows = [[
        Paragraph("#", st["small"]),
        Paragraph("Skor", st["small"]),
        Paragraph("Kalimat", st["small"]),
        Paragraph("Alasan", st["small"]),
    ]]
    limit = 200
    for s in sentences[:limit]:
        text = str(s.get("text", ""))
        if len(text) > 380:
            text = text[:380] + "…"
        rows.append([
            Paragraph(_esc(s.get("index", "")), st["small"]),
            Paragraph(f"{_as_float(s.get('ai')):.0f}", st["mono"]),
            Paragraph(_esc(text), st["cell"]),
            Paragraph(_esc(s.get("reason", "")), st["small"]),
        ])
    table = Table(
        rows, colWidths=[9 * mm, 12 * mm, 96 * mm, CONTENT_W - 117 * mm], repeatRows=1
    )
    cmds = [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, 0), 0.5, LINE),
        ("LINEBELOW", (0, 1), (-1, -1), 0.3, colors.HexColor("#F0EDE6")),
        ("TOPPADDING", (0, 0), (-1, -1), 2.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
    ]
    for i, s in enumerate(sentences[:limit], start=1):
        severity = _severity(_as_float(s.get("ai")), low, high)
        cmds.append(("BACKGROUND", (1, i), (1, i), colors.HexColor(_bg_for(severity))))
    table.setStyle(TableStyle(cmds))
    flow.append(table)
    if len(sentences) > limit:
        flow.append(Paragraph(
            f"Menampilkan {limit} dari {len(sentences)} kalimat.", st["small"]
        ))
    return flow


def _notes_and_warnings(result: dict, st: dict) -> list:
    flow: list = []
    notes = [str(n) for n in (result.get("style_notes") or [])]
    if notes:
        flow += _section("Catatan gaya dari model", st)
        for note in notes[:6]:
            flow.append(Paragraph(f"• {_esc(note)}", st["cell"]))
    warnings = [str(w) for w in (result.get("warnings") or [])]
    if warnings:
        flow += _section("Catatan & peringatan", st)
        for warning in warnings[:8]:
            flow.append(Paragraph(f"• {_esc(warning)}", st["cell"]))
    return flow


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def build_pdf(result: dict) -> bytes:
    """Bangun laporan PDF A4 dari objek hasil analisis."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=MARGIN,
        rightMargin=MARGIN,
        topMargin=16 * mm,
        bottomMargin=20 * mm,
        title="Jean Love Wowo - Laporan Deteksi AI",
        author="Jean Love Wowo",
        subject="Laporan deteksi teks AI",
    )

    st = _styles()
    doc_data = result.get("document") or {}
    verdict = doc_data.get("verdict") or {}
    low = _as_float(verdict.get("low"), 20)
    high = _as_float(verdict.get("high"), 55)

    story: list = []
    story += _summary(result, st)
    story += _attribution(result, st)
    story += _slop(result, st)
    story += _stats(result, st)
    story += _components(result, st)
    story += _highlight(result, st, low, high)
    story += _sentence_table(result, st, low, high)
    story += _notes_and_warnings(result, st)

    story += _section("Disclaimer", st)
    story.append(Paragraph(
        "Persentase ini adalah estimasi probabilistik, bukan bukti. Detektor AI bisa "
        "salah, terutama untuk penulis non-native, teks formal/akademis, dan tulisan "
        "yang banyak diedit. Atribusi model bersifat spekulatif. Gunakan hasil ini "
        "sebagai sinyal awal, bukan dasar sanksi.",
        st["small"],
    ))

    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buffer.getvalue()
