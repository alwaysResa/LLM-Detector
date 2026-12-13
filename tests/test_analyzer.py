"""Unit test untuk segmentasi, heuristik, fusi, dan ekstraksi file."""

from __future__ import annotations

import io

import docx
import pytest

from app.analyzer import (
    analyze_heuristics,
    build_result,
    fallback_attribution,
    find_slop_spans,
    split_sentences,
    verdict_for,
)
from app.extract import ExtractError, extract_text
from app.llm import _parse_json


AI_TEXT = (
    "In today's fast-paced world, it is important to note that organizations must "
    "navigate the ever-evolving landscape of technology. Furthermore, leveraging "
    "robust and seamless solutions plays a crucial role in unlocking unprecedented "
    "value. Moreover, by harnessing cutting-edge paradigms, teams can foster a "
    "holistic culture of innovation. Additionally, it is worth noting that meticulous "
    "attention to detail underscores the pivotal nature of this transformative journey. "
    "In conclusion, delving into these myriad opportunities will undoubtedly yield "
    "profound and multifaceted outcomes for stakeholders across the vibrant ecosystem."
)

HUMAN_TEXT = (
    "Saya kemarin benerin sepeda. Rantainya lepas pas nanjak tanjakan deket warung. "
    "Tangan jadi hitam, tapi lumayan lah. Anak yang jual kopi di situ ketawa terus "
    "liat saya. Katanya: 'Pak, sepedanya udah tua kali.' Ya iyalah, umur dia sama "
    "kayak saya. Pulangnya saya mampir beli gorengan, terus nyoba lagi. Alhamdulillah "
    "sampai rumah. Besoknya rantai itu lepas lagi. Males banget."
)


def test_split_sentences_offsets():
    text = "Halo dunia. Ini kalimat kedua! Dan ketiga?"
    sentences = split_sentences(text)
    assert len(sentences) == 3
    for s in sentences:
        assert text[s.start:s.end] == s.text
    assert [s.index for s in sentences] == [0, 1, 2]


def test_split_sentences_abbreviation_and_decimal():
    text = "Dr. Smith tinggal di Amerika. Versi 1.4 sudah rilis. Dia senang."
    sentences = split_sentences(text)
    joined = [s.text for s in sentences]
    assert "Dr. Smith tinggal di Amerika." == joined[0]
    assert "Versi 1.4 sudah rilis." == joined[1]
    assert len(sentences) == 3


def test_split_sentences_paragraphs():
    text = "Paragraf satu tanpa titik\n\nParagraf dua juga tanpa titik"
    sentences = split_sentences(text)
    assert len(sentences) == 2
    assert sentences[0].paragraph != sentences[1].paragraph


def test_slop_spans():
    text = "We delve into the tapestry of ideas and leverage robust solutions."
    spans = find_slop_spans(text)
    terms = {s["term"] for s in spans}
    assert {"delve", "tapestry", "leverage", "robust"} <= terms
    for s in spans:
        assert text[s["start"]:s["end"]].lower() == s["term"].lower()


def test_ai_text_scores_higher_than_human_text():
    ai_sentences = split_sentences(AI_TEXT)
    human_sentences = split_sentences(HUMAN_TEXT)
    ai_score = analyze_heuristics(AI_TEXT, ai_sentences)["document_score"]
    human_score = analyze_heuristics(HUMAN_TEXT, human_sentences)["document_score"]
    assert ai_score > human_score + 10


def test_heuristic_result_shape():
    sentences = split_sentences(AI_TEXT)
    heur = analyze_heuristics(AI_TEXT, sentences)
    assert 0 <= heur["document_score"] <= 100
    assert len(heur["sentence_scores"]) == len(sentences)
    assert heur["stats"]["sentences"] == len(sentences)
    assert heur["stats"]["slop_hits"] > 0
    assert heur["slop_summary"]


def test_build_result_includes_text_and_verdict():
    sentences = split_sentences(AI_TEXT)
    heur = analyze_heuristics(AI_TEXT, sentences)
    result = build_result(
        AI_TEXT, sentences, heur, None, sensitivity=50, warnings=["uji"], model_name="subq-savant-1.4"
    )
    assert result["text"] == AI_TEXT
    assert result["document"]["verdict"]["key"] in {"manusia", "campuran", "ai"}
    assert result["document"]["llm_used"] is False
    assert result["document"]["llm_score"] is None
    assert len(result["sentences"]) == len(sentences)
    assert result["warnings"] == ["uji"]
    assert result["model_attribution"]


def test_build_result_with_llm_merges_scores():
    sentences = split_sentences(AI_TEXT)
    heur = analyze_heuristics(AI_TEXT, sentences)
    llm = {
        "overall": 90.0,
        "sentence_scores": {0: {"ai": 95, "reason": "gaya mesin"}},
        "attribution": [{"model": "GPT (OpenAI)", "confidence": 0.4, "evidence": "uji"}],
        "slop": [{"phrase": "unprecedented", "why": "kata khas AI"}],
        "style_notes": ["catatan"],
    }
    result = build_result(
        AI_TEXT, sentences, heur, llm, sensitivity=50, warnings=[], model_name="subq-savant-1.4"
    )
    assert result["document"]["llm_used"] is True
    assert result["document"]["overall_ai"] > heur["document_score"]
    assert result["sentences"][0]["source"] == "llm+heuristik"
    assert result["model_attribution"][0]["model"] == "GPT (OpenAI)"
    assert any(s["term"] == "unprecedented" for s in result["slop_spans"])


def test_verdict_sensitivity_shifts_thresholds():
    strict = verdict_for(50, sensitivity=0)
    lenient = verdict_for(50, sensitivity=100)
    assert lenient["low"] < strict["low"]
    assert lenient["high"] < strict["high"]


def test_fallback_attribution_never_empty():
    result = fallback_attribution("Teks biasa tanpa penanda khusus sama sekali.")
    assert result
    assert "model" in result[0]


def test_extract_txt():
    assert extract_text("catatan.txt", b"  Halo   dunia  ") == "Halo dunia"


def test_extract_docx():
    document = docx.Document()
    document.add_paragraph("Ini isi dokumen.")
    document.add_paragraph("Baris kedua.")
    buffer = io.BytesIO()
    document.save(buffer)
    text = extract_text("dokumen.docx", buffer.getvalue())
    assert "Ini isi dokumen." in text
    assert "Baris kedua." in text


def test_extract_empty_raises():
    with pytest.raises(ExtractError):
        extract_text("kosong.txt", b"")


def test_parse_json_with_fence_and_trailing_comma():
    assert _parse_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert _parse_json('{"a": [1, 2,],}') == {"a": [1, 2]}
    with pytest.raises(ValueError):
        _parse_json("tidak ada json")
