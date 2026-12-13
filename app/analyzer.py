"""Analisis heuristik: segmentasi, fitur gaya, skor, dan fusi hasil.

Semua skor berskala 0-100 di mana 100 = paling mirip teks mesin.
"""

from __future__ import annotations

import re
import statistics
from collections import Counter
from dataclasses import dataclass

from .lexicon import (
    CONTRACTION_RE,
    MODEL_MARKERS,
    SLOP_PHRASES,
    TRANSITION_OPENERS,
)

# ---------------------------------------------------------------------------
# Segmentasi
# ---------------------------------------------------------------------------

_ABBREVIATIONS = {
    "mr", "mrs", "ms", "dr", "prof", "sr", "jr", "vs", "etc", "fig", "no",
    "inc", "ltd", "co", "st", "approx", "dept", "est", "al", "eg", "ie",
    "u.s", "u.k", "ph.d", "a.m", "p.m",
}

_PUNCT_BOUNDARY = re.compile(r"""[.!?…]+["'”’)\]]*(?=\s|$)""")


@dataclass
class Sentence:
    index: int
    start: int
    end: int
    text: str
    paragraph: int


def split_sentences(text: str) -> list[Sentence]:
    """Pecah teks menjadi kalimat sambil mempertahankan offset karakter."""
    if not text.strip():
        return []

    paragraph_starts = [m.start() for m in re.finditer(r"\n\s*\n", text)]

    def paragraph_of(pos: int) -> int:
        # jumlah batas paragraf sebelum posisi
        lo, hi = 0, len(paragraph_starts)
        while lo < hi:
            mid = (lo + hi) // 2
            if paragraph_starts[mid] < pos:
                lo = mid + 1
            else:
                hi = mid
        return lo

    raw_spans: list[tuple[int, int]] = []
    start = 0
    n = len(text)
    for m in _PUNCT_BOUNDARY.finditer(text):
        end = m.end()
        if not text[start:end].strip():
            continue
        before = text[start:m.start()]
        word_matches = re.findall(r"[A-Za-z][A-Za-z.]*", before)
        last = word_matches[-1].lower().strip(".") if word_matches else ""
        punct = m.group(0)[0]

        # jangan pecah singkatan atau inisial
        if punct == "." and (last in _ABBREVIATIONS or len(last) == 1):
            continue
        # jangan pecah angka desimal ("3.14") atau versi ("v1.4")
        if punct == "." and m.start() > 0 and text[m.start() - 1].isdigit():
            nxt = text[m.end():m.end() + 1]
            if nxt.isdigit():
                continue

        k = end
        while k < n and text[k] in " \t":
            k += 1
        # hanya pecah bila kalimat berikutnya terlihat seperti awal kalimat
        if k < n and text[k] not in "\n" and not (
            text[k].isupper()
            or text[k].isdigit()
            or text[k] in "\"'“”‘’([*#-•"
        ):
            continue
        raw_spans.append((start, end))
        start = end

    if start < n:
        raw_spans.append((start, n))

    # pecah lagi pada batas paragraf (heading tanpa tanda baca, dsb.)
    spans: list[tuple[int, int]] = []
    for s, e in raw_spans:
        seg_start = s
        for boundary in paragraph_starts:
            if s < boundary < e:
                spans.append((seg_start, boundary))
                seg_start = boundary
        spans.append((seg_start, e))

    sentences: list[Sentence] = []
    for s, e in spans:
        while s < e and text[s].isspace():
            s += 1
        while e > s and text[e - 1].isspace():
            e -= 1
        if e <= s:
            continue
        sentences.append(
            Sentence(
                index=len(sentences),
                start=s,
                end=e,
                text=text[s:e],
                paragraph=paragraph_of(s),
            )
        )
    return sentences


# ---------------------------------------------------------------------------
# Leksikon AI-slop
# ---------------------------------------------------------------------------

_pattern_cache: dict[str, re.Pattern[str]] = {}


def _term_pattern(term: str) -> re.Pattern[str]:
    if term not in _pattern_cache:
        parts = []
        for token in term.split():
            esc = re.escape(token)
            esc = esc.replace("'", "['’]")
            esc = esc.replace(r"\-", r"[- ]")
            parts.append(esc)
        body = r"\s+".join(parts)
        _pattern_cache[term] = re.compile(rf"(?<!\w){body}(?!\w)", re.IGNORECASE)
    return _pattern_cache[term]


def find_slop_spans(text: str) -> list[dict]:
    """Cari semua kemunculan frasa AI-slop, tanpa tumpang tindih."""
    matches: list[dict] = []
    for term, (weight, category, reason) in SLOP_PHRASES.items():
        for m in _term_pattern(term).finditer(text):
            matches.append(
                {
                    "start": m.start(),
                    "end": m.end(),
                    "term": term,
                    "weight": weight,
                    "category": category,
                    "reason": reason,
                }
            )

    # utamakan frasa yang lebih panjang
    matches.sort(key=lambda x: (-(x["end"] - x["start"]), x["start"]))
    chosen: list[dict] = []
    occupied: list[tuple[int, int]] = []
    for m in matches:
        if all(m["end"] <= a or m["start"] >= b for a, b in occupied):
            chosen.append(m)
            occupied.append((m["start"], m["end"]))
    chosen.sort(key=lambda x: x["start"])
    return chosen


def find_phrase_spans(text: str, phrases: list[str]) -> list[dict]:
    """Cari frasa bebas (mis. dari LLM) di teks dan kembalikan span-nya."""
    found: list[dict] = []
    for phrase in phrases:
        phrase = (phrase or "").strip()
        if len(phrase) < 3:
            continue
        pattern = _term_pattern(phrase)
        for m in pattern.finditer(text):
            found.append(
                {
                    "start": m.start(),
                    "end": m.end(),
                    "term": phrase.lower(),
                    "weight": 3,
                    "category": "llm",
                    "reason": "ditandai model sebagai frasa khas AI",
                }
            )
    return found


# ---------------------------------------------------------------------------
# Fitur
# ---------------------------------------------------------------------------

_WORD_RE = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ0-9]+(?:['’][A-Za-z]+)?")


def words(text: str) -> list[str]:
    return _WORD_RE.findall(text)


def _clamp(x: float, lo: float = 0, hi: float = 100) -> float:
    return max(lo, min(hi, x))


def _count_paragraphs(text: str) -> int:
    return len([b for b in re.split(r"\n\s*\n", text) if b.strip()])


def _has_list_pattern(text: str) -> bool:
    low = text.lower()
    if re.search(r"\b(first|firstly|second|secondly|third|thirdly|finally)\b", low):
        return True
    if "not only" in low and "but also" in low:
        return True
    # tricolon sederhana: "A, B, and C"
    return len(re.findall(",", text)) >= 2 and " and " in low


def _starts_with_transition(text: str) -> bool:
    low = text.strip().lower()
    return any(low.startswith(t) for t in TRANSITION_OPENERS)


def _has_contraction(text: str) -> bool:
    return bool(re.search(CONTRACTION_RE, text, re.IGNORECASE))


_ENGLISH_STOPWORDS = (
    " the ", " and ", " is ", " are ", " of ", " to ", " in ", " that ",
    " it ", " with ", " this ", " for ", " was ", " on ",
)


def _is_probably_english(text: str) -> bool:
    low = " " + re.sub(r"\s+", " ", text.lower()) + " "
    return sum(1 for word in _ENGLISH_STOPWORDS if word in low) >= 3


def _count_transitions(text: str) -> int:
    return sum(len(_term_pattern(term).findall(text)) for term in TRANSITION_OPENERS)


# ---------------------------------------------------------------------------
# Analisis heuristik
# ---------------------------------------------------------------------------


def analyze_heuristics(text: str, sentences: list[Sentence]) -> dict:
    word_list = words(text)
    n_words = max(1, len(word_list))
    slop_spans = find_slop_spans(text)

    lengths = [len(words(s.text)) for s in sentences] or [0]
    mean_len = statistics.fmean(lengths)
    stdev = statistics.pstdev(lengths) if len(lengths) > 1 else 0.0
    burstiness = (stdev / mean_len) if mean_len else 0.0

    openers = []
    for s in sentences:
        w = words(s.text)
        if w:
            openers.append(" ".join(w[:2]).lower())
    opener_counts = Counter(openers)
    repeated_openers = sum(c - 1 for c in opener_counts.values() if c > 1)
    opener_fraction = repeated_openers / max(1, len(sentences))

    transition_hits = _count_transitions(text)
    transition_density = transition_hits / n_words * 100

    english = _is_probably_english(text)
    contractions = len(re.findall(CONTRACTION_RE, text, re.IGNORECASE)) if english else 0
    contractions_per_100 = contractions / n_words * 100

    slop_weight = sum(m["weight"] for m in slop_spans)
    slop_per_100 = slop_weight / n_words * 100

    grams = [
        tuple(w.lower() for w in word_list[i : i + 4])
        for i in range(max(0, len(word_list) - 3))
    ]
    gram_counts = Counter(grams)
    repeated_grams = sum(c - 1 for c in gram_counts.values() if c > 1)
    repeated_fraction = repeated_grams / max(1, len(grams))

    if mean_len:
        uniform = sum(1 for length in lengths if 0.6 * mean_len <= length <= 1.4 * mean_len) / len(lengths)
    else:
        uniform = 0.0

    em_dashes = text.count("—") + text.count("–")

    components = {
        "burstiness": {
            "label": "Burstiness (variasi panjang kalimat)",
            "weight": 0.25,
            "score": _clamp((0.55 - burstiness) / 0.40 * 100),
            "detail": f"burstiness {burstiness:.2f} · makin rendah makin seragam",
        },
        "slop": {
            "label": "Kepadatan frasa AI-slop",
            "weight": 0.20,
            "score": _clamp(slop_per_100 * 25),
            "detail": f"{len(slop_spans)} frasa · bobot {slop_weight}",
        },
        "transitions": {
            "label": "Kepadatan kata transisi",
            "weight": 0.15,
            "score": _clamp((transition_density - 1.0) * 35),
            "detail": f"{transition_density:.2f} per 100 kata",
        },
        "uniformity": {
            "label": "Keseragaman panjang kalimat",
            "weight": 0.15,
            "score": _clamp((uniform - 0.6) * 200),
            "detail": f"{uniform * 100:.0f}% kalimat mendekati panjang rata-rata",
        },
        "openers": {
            "label": "Pengulangan pembuka kalimat",
            "weight": 0.10,
            "score": _clamp(opener_fraction * 300),
            "detail": f"{repeated_openers} pembuka berulang",
        },
        "repetition": {
            "label": "Pengulangan 4-gram",
            "weight": 0.10,
            "score": _clamp(repeated_fraction * 400),
            "detail": f"{repeated_grams} 4-gram berulang",
        },
        "contractions": {
            "label": "Rendahnya kontraksi (gaya formal)",
            "weight": 0.05 if english else 0.0,
            "score": _clamp((1.5 - contractions_per_100) * 45) if english else 0.0,
            "detail": (
                f"{contractions_per_100:.2f} kontraksi per 100 kata"
                if english
                else "tidak relevan: teks terdeteksi bukan Bahasa Inggris"
            ),
        },
    }

    total_weight = sum(c["weight"] for c in components.values())
    document_score = sum(c["score"] * c["weight"] for c in components.values()) / total_weight

    # skor per kalimat
    sentence_scores: list[dict] = []
    for s in sentences:
        hits = [m for m in slop_spans if s.start <= m["start"] and m["end"] <= s.end]
        sw = words(s.text)
        local = 8.0
        local += min(62.0, sum(h["weight"] for h in hits) * 9.0)
        if _starts_with_transition(s.text):
            local += 12
        if len(sw) >= 22 and not _has_contraction(s.text):
            local += 6
        if _has_list_pattern(s.text):
            local += 8
        if (s.text.count("—") + s.text.count("–")) >= 2:
            local += 6
        local = _clamp(local)

        final = 0.55 * local + 0.45 * document_score
        reasons: list[str] = []
        if hits:
            top = sorted(hits, key=lambda h: -h["weight"])[:2]
            reasons.append("frasa khas AI: " + ", ".join(h["term"] for h in top))
        if _starts_with_transition(s.text):
            reasons.append("dibuka kata transisi")
        if _has_list_pattern(s.text):
            reasons.append("pola daftar/paralel")
        if not reasons:
            reasons.append("tidak ada penanda kuat")
        sentence_scores.append(
            {"index": s.index, "ai": round(final, 1), "reason": "; ".join(reasons[:2])}
        )

    summary_counts: Counter[str] = Counter()
    summary_meta: dict[str, dict] = {}
    for m in slop_spans:
        summary_counts[m["term"]] += 1
        summary_meta[m["term"]] = m
    slop_summary = [
        {
            "term": term,
            "count": count,
            "category": summary_meta[term]["category"],
            "reason": summary_meta[term]["reason"],
            "weight": summary_meta[term]["weight"],
        }
        for term, count in sorted(
            summary_counts.items(),
            key=lambda kv: -(kv[1] * summary_meta[kv[0]]["weight"]),
        )
    ]

    stats = {
        "characters": len(text),
        "words": len(word_list),
        "sentences": len(sentences),
        "paragraphs": _count_paragraphs(text),
        "avg_sentence_words": round(mean_len, 1),
        "sentence_stdev": round(stdev, 1),
        "burstiness": round(burstiness, 2),
        "unique_words": len({w.lower() for w in word_list}),
        "ttr": round(len({w.lower() for w in word_list}) / n_words, 3),
        "transition_density": round(transition_density, 2),
        "contractions_per_100w": round(contractions_per_100, 2),
        "em_dashes": em_dashes,
        "slop_hits": len(slop_spans),
        "slop_weight": slop_weight,
    }

    return {
        "document_score": round(document_score, 1),
        "sentence_scores": sentence_scores,
        "components": {
            key: {
                "label": value["label"],
                "score": round(value["score"], 1),
                "weight": value["weight"],
                "detail": value["detail"],
            }
            for key, value in components.items()
        },
        "stats": stats,
        "slop_spans": slop_spans,
        "slop_summary": slop_summary,
        "fallback_attribution": fallback_attribution(text),
    }


# ---------------------------------------------------------------------------
# Atribusi model (tanpa LLM, spekulatif)
# ---------------------------------------------------------------------------


def fallback_attribution(text: str) -> list[dict]:
    low = text.lower()
    scores: dict[str, int] = {}
    evidence: dict[str, list[str]] = {}

    for model, markers in MODEL_MARKERS.items():
        hits = [m for m in markers if m in low]
        if hits:
            scores[model] = len(hits)
            evidence[model] = hits[:3]

    # bonus struktural sederhana
    if re.search(r"^\s{0,3}#{1,6} ", text, re.M) or "**" in text:
        scores["Gemini (Google)"] = scores.get("Gemini (Google)", 0) + 2
        evidence.setdefault("Gemini (Google)", []).append("heading/bold markdown")
    if re.search(r"^\s*[-*•] ", text, re.M):
        scores["GPT (OpenAI)"] = scores.get("GPT (OpenAI)", 0) + 1
        evidence.setdefault("GPT (OpenAI)", []).append("daftar poin")
    if text.count("—") >= 3:
        scores["Claude (Anthropic)"] = scores.get("Claude (Anthropic)", 0) + 1
        evidence.setdefault("Claude (Anthropic)", []).append("em dash padat")

    if not scores:
        return [
            {
                "model": "Tidak dapat disimpulkan",
                "confidence": 0.0,
                "evidence": "Penanda permukaan tidak cukup; atribusi butuh analisis LLM.",
            }
        ]

    ranked = sorted(scores.items(), key=lambda kv: -kv[1])[:4]
    total = sum(v for _, v in ranked) or 1
    out = []
    for model, score in ranked:
        out.append(
            {
                "model": model,
                "confidence": round(min(0.35, 0.10 + 0.4 * (score / total)), 2),
                "evidence": "Penanda: " + ", ".join(evidence.get(model, [])[:4]),
            }
        )
    return out


# ---------------------------------------------------------------------------
# Fusi & verdict
# ---------------------------------------------------------------------------


def verdict_for(score: float, sensitivity: int = 50) -> dict:
    """Sensitivitas menggeser ambang verdict, bukan mengubah skor."""
    shift = (sensitivity - 50) / 50 * 8  # -8 .. +8
    low = 20 - shift
    high = 55 - shift
    if score < low:
        key, label = "manusia", "Kemungkinan Manusia"
    elif score <= high:
        key, label = "campuran", "Campuran / Tidak Pasti"
    else:
        key, label = "ai", "Kemungkinan AI"
    return {"key": key, "label": label, "low": round(low, 1), "high": round(high, 1)}


def confidence_level(text: str, sentences: int, llm_score: float | None, heuristic: float) -> str:
    if sentences < 5 or len(text) < 400:
        return "rendah"
    if llm_score is None:
        return "rendah"
    gap = abs(llm_score - heuristic)
    if gap <= 15:
        return "tinggi"
    if gap <= 35:
        return "sedang"
    return "rendah"


def build_result(
    text: str,
    sentences: list[Sentence],
    heur: dict,
    llm: dict | None,
    sensitivity: int,
    warnings: list[str],
    model_name: str,
) -> dict:
    """Gabungkan hasil heuristik + LLM menjadi satu objek hasil untuk UI."""
    llm_scores: dict[int, dict] = (llm or {}).get("sentence_scores", {})

    merged_sentences = []
    for s, h in zip(sentences, heur["sentence_scores"]):
        item = {
            "index": s.index,
            "start": s.start,
            "end": s.end,
            "text": s.text,
            "paragraph": s.paragraph,
            "ai": h["ai"],
            "reason": h["reason"],
            "source": "heuristik",
        }
        llm_item = llm_scores.get(s.index)
        if llm_item is not None:
            item["ai"] = round(0.6 * llm_item["ai"] + 0.4 * h["ai"], 1)
            if llm_item.get("reason"):
                item["reason"] = llm_item["reason"]
            item["source"] = "llm+heuristik"
        merged_sentences.append(item)

    heuristic_score = heur["document_score"]
    llm_score = (llm or {}).get("overall")
    if llm_score is not None:
        final_score = 0.6 * llm_score + 0.4 * heuristic_score
    else:
        final_score = heuristic_score
    final_score = round(_clamp(final_score), 1)

    verdict = verdict_for(final_score, sensitivity)
    confidence = confidence_level(text, len(sentences), llm_score, heuristic_score)

    # atribusi: hasil LLM bila ada dan tidak semuanya "tidak pasti"
    attribution = (llm or {}).get("attribution") or []
    useful = [
        a for a in attribution
        if a.get("model") and a["model"].lower() not in {"uncertain", "tidak dapat disimpulkan"}
    ]
    attribution_source = "llm"
    if not useful:
        attribution = heur["fallback_attribution"]
        attribution_source = "heuristik"
    attribution = sorted(attribution, key=lambda a: -float(a.get("confidence", 0)))[:5]

    # slop: leksikon + frasa tambahan dari LLM
    slop_spans = list(heur["slop_spans"])
    llm_phrases = [s.get("phrase", "") for s in (llm or {}).get("slop", [])]
    if llm_phrases:
        extra = find_phrase_spans(text, llm_phrases)
        occupied = [(m["start"], m["end"]) for m in slop_spans]
        for span in extra:
            if all(span["end"] <= a or span["start"] >= b for a, b in occupied):
                slop_spans.append(span)
                occupied.append((span["start"], span["end"]))
        slop_spans.sort(key=lambda m: m["start"])

    return {
        "text": text,
        "document": {
            "overall_ai": final_score,
            "human": round(100 - final_score, 1),
            "verdict": verdict,
            "confidence": confidence,
            "heuristic_score": heuristic_score,
            "llm_score": round(llm_score, 1) if llm_score is not None else None,
            "llm_used": llm_score is not None,
            "llm_model": model_name if llm_score is not None else None,
            "attribution_source": attribution_source,
            "words": heur["stats"]["words"],
            "characters": heur["stats"]["characters"],
            "sentences": heur["stats"]["sentences"],
        },
        "model_attribution": attribution,
        "components": heur["components"],
        "stats": heur["stats"],
        "sentences": merged_sentences,
        "slop": heur["slop_summary"],
        "slop_spans": slop_spans,
        "style_notes": (llm or {}).get("style_notes", []),
        "warnings": warnings,
    }
