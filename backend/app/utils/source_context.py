from __future__ import annotations

from difflib import SequenceMatcher
import re


REFERENCE_MARKERS = [
    r"---\s*selected references",
    r"##\s*references\b",
    r"\bselected references\b",
    r"\breferences:\b",
]

MIN_USEFUL_LENGTH = 120
MIN_BOUNDARY_LENGTH = 60
DISPLAY_CONTEXT_LIMIT = 2200


def _normalize_whitespace(text: str) -> str:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    normalized = re.sub(r"[ \t]+", " ", normalized)
    normalized = re.sub(r"\n{3,}", "\n\n", normalized)
    return normalized.strip()


def normalize_source_text(text: str) -> str:
    """Normalize source text for display dedupe without changing stored evidence."""
    normalized = _normalize_whitespace(str(text or "")).lower()
    normalized = re.sub(r"!\[[^\]]*\]\([^)]+\)", " ", normalized)
    normalized = re.sub(r"[^a-z0-9]+", " ", normalized)
    return re.sub(r"\s+", " ", normalized).strip()


def source_text_similarity(first: str, second: str) -> float:
    first_norm = normalize_source_text(first)
    second_norm = normalize_source_text(second)
    if not first_norm or not second_norm:
        return 0.0
    if first_norm == second_norm:
        return 1.0

    sequence_ratio = SequenceMatcher(None, first_norm, second_norm).ratio()
    first_tokens = set(first_norm.split())
    second_tokens = set(second_norm.split())
    if not first_tokens or not second_tokens:
        return sequence_ratio
    containment = len(first_tokens & second_tokens) / max(1, min(len(first_tokens), len(second_tokens)))
    return max(sequence_ratio, containment)


def _remove_display_artifact_lines(text: str) -> str:
    lines = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            lines.append("")
            continue
        if re.fullmatch(r"-{3,}", line):
            continue
        if re.match(r"^(image|figure)\s*:", line, flags=re.IGNORECASE):
            continue
        if re.match(r"^!\[[^\]]*\]\([^)]+\)", line):
            continue
        if re.match(r"^(selected\s+references|references)\b", line, flags=re.IGNORECASE):
            continue
        if re.match(r"^\d+\s+[^|]{5,}\s+\|\s+[^|]{2,}", line):
            continue
        lines.append(line)
    return "\n".join(lines)


def _truncate_before_reference_tail(text: str) -> str:
    lowered = text.lower()
    positions = []
    for marker in REFERENCE_MARKERS:
        match = re.search(marker, lowered, flags=re.IGNORECASE)
        if match:
            positions.append(match.start())
    if not positions:
        return text

    first = min(positions)
    before = text[:first].strip()
    if len(before) >= 120:
        return before
    return text


def _looks_like_natural_start(text: str) -> bool:
    stripped = text.lstrip()
    if not stripped:
        return True
    if re.match(r"^(?:[-*]|\d+\.|\u2022)\s+", stripped):
        return True
    if re.match(r"^[,.;:)\]}]", stripped) or stripped.startswith("..."):
        return False
    if re.match(r"^[A-Za-z]{3,5},\s+", stripped):
        return False
    first = stripped[0]
    return first.isupper() or first.isdigit() or first in {'"', "'", "("}


def _repair_start_boundary(text: str) -> str:
    stripped = text.lstrip()
    if _looks_like_natural_start(stripped):
        return stripped

    search_window = stripped[:300]

    colon = search_window.find(":")
    if 8 <= colon <= 120:
        after_colon = stripped[colon + 1 :].lstrip()
        if len(after_colon) >= MIN_BOUNDARY_LENGTH:
            return after_colon

    boundary_match = re.search(r"(?:[.!?]\s+|\n+)(?=[A-Z0-9\"'(-])", search_window)
    if boundary_match:
        candidate = stripped[boundary_match.end() :].lstrip()
        if len(candidate) >= MIN_BOUNDARY_LENGTH:
            return candidate

    bullet_match = re.search(r"(?:^|\n)\s*(?:[-*]|\d+\.|\u2022)\s+", stripped[:320])
    if bullet_match and bullet_match.start() > 0:
        candidate = stripped[bullet_match.start() :].lstrip()
        if len(candidate) >= MIN_BOUNDARY_LENGTH:
            return candidate

    return stripped


def _last_sentence_boundary(text: str, window: int = 300) -> int:
    start = max(0, len(text) - window)
    last = -1
    for match in re.finditer(r"[.!?)](?=(?:\s|$))", text[start:]):
        last = start + match.end()
    return last


def _repair_end_boundary(text: str) -> str:
    stripped = text.rstrip()
    if not stripped or re.search(r"[.!?)]$", stripped):
        return stripped
    boundary = _last_sentence_boundary(stripped)
    if boundary >= MIN_BOUNDARY_LENGTH and len(stripped) - boundary <= 300:
        return stripped[:boundary].rstrip()
    return stripped


def _truncate_at_natural_boundary(text: str, limit: int) -> str:
    if len(text) <= limit:
        return _repair_end_boundary(text)

    truncated = text[:limit].rsplit(" ", 1)[0].rstrip()
    boundary = _last_sentence_boundary(truncated)
    if boundary >= MIN_BOUNDARY_LENGTH and len(truncated) - boundary <= 300:
        truncated = truncated[:boundary].rstrip()
    return f"{truncated}..."


def _dedupe_repeated_segments(text: str) -> str:
    paragraphs = [paragraph.strip() for paragraph in re.split(r"\n{2,}", text) if paragraph.strip()]
    if not paragraphs:
        return text.strip()

    kept_paragraphs: list[str] = []
    seen_paragraphs: list[str] = []
    for paragraph in paragraphs:
        if len(paragraph) < 80:
            kept_paragraphs.append(paragraph)
            continue
        if any(source_text_similarity(paragraph, seen) >= 0.86 for seen in seen_paragraphs):
            continue
        kept_paragraphs.append(paragraph)
        seen_paragraphs.append(paragraph)

    joined = "\n\n".join(kept_paragraphs)
    parts = re.split(r"(?<=[.!?])\s+", joined)
    if len(parts) < 3:
        return joined

    kept_parts: list[str] = []
    seen_parts: list[str] = []
    for part in parts:
        segment = part.strip()
        if not segment:
            continue
        if len(segment) >= 50 and any(source_text_similarity(segment, seen) >= 0.82 for seen in seen_parts):
            continue
        kept_parts.append(segment)
        if len(segment) >= 50:
            seen_parts.append(segment)
    return " ".join(kept_parts).strip()


def _tail_context(text: str, limit: int = 900) -> str:
    cleaned = _normalize_whitespace(text)
    if len(cleaned) <= limit:
        return cleaned
    return _repair_start_boundary(cleaned[-limit:])


def _head_context(text: str, limit: int = 900) -> str:
    cleaned = _normalize_whitespace(text)
    if len(cleaned) <= limit:
        return cleaned
    return _repair_end_boundary(cleaned[:limit].rsplit(" ", 1)[0].rstrip())


def clean_source_context_for_display(text: str, limit: int = 2000) -> str:
    """Return a display-only excerpt; never mutate stored source evidence."""
    raw = str(text or "")
    if not raw.strip():
        return ""

    cleaned = _normalize_whitespace(raw)
    cleaned = re.sub(r"\bSource\s+\d+(?:\s+Source\s+\d+)+", "", cleaned, flags=re.IGNORECASE)
    cleaned = _truncate_before_reference_tail(cleaned)
    cleaned = _remove_display_artifact_lines(cleaned)
    cleaned = _normalize_whitespace(cleaned)
    cleaned = _dedupe_repeated_segments(cleaned)
    cleaned_before_boundaries = cleaned
    cleaned = _repair_start_boundary(cleaned)
    cleaned = _repair_end_boundary(cleaned)

    if len(cleaned) < MIN_USEFUL_LENGTH <= len(cleaned_before_boundaries):
        cleaned = cleaned_before_boundaries

    cleaned = _truncate_at_natural_boundary(cleaned, limit)

    if len(cleaned) < 80 and len(raw.strip()) > len(cleaned):
        fallback = _normalize_whitespace(raw)
        return _truncate_at_natural_boundary(fallback, limit)
    return cleaned


def build_source_display_text(before: str = "", highlight: str = "", after: str = "", limit: int = DISPLAY_CONTEXT_LIMIT) -> str:
    """Build a display-only source drawer excerpt from neighboring chunk context."""
    parts = [
        _tail_context(before),
        _normalize_whitespace(highlight),
        _head_context(after),
    ]
    expanded = "\n\n".join(part for part in parts if part)
    return clean_source_context_for_display(expanded or highlight, limit=limit)
