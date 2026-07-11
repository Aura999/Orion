from __future__ import annotations

import re
import unicodedata

MOJIBAKE_REPLACEMENTS = {
    "\ufffd936": "-6",
    "\ufffd99": "'",
    "\ufffd98": "'",
    "\ufffd92": '"',
    "\ufffd91": '"',
    "\ufffd93": '"',
    "\ufffd94": "-",
    "\ufffd96": "-",
    "\ufffd97": "-",
    "\ufffd150": "-",
    "\ufffd151": "-",
    "\ufffd": "",
    "\u2018": "'",
    "\u2019": "'",
    "\u201c": '"',
    "\u201d": '"',
    "\u2013": "-",
    "\u2014": "-",
    "\u2212": "-",
    "\u2026": "...",
    "\u00a0": " ",
}

GENERIC_SOURCE_PATTERNS = [
    re.compile(r"\s*\((?:source|sources)\)\s*", re.IGNORECASE),
    re.compile(r"\s*\[(?:source|sources)\]\s*", re.IGNORECASE),
    re.compile(r"\s+\b(?:source|sources)\.?(?=\s|$)", re.IGNORECASE),
    re.compile(r"(?m)^\s*(?:source|sources)\.?\s*$", re.IGNORECASE),
]

RAW_ERROR_PATTERNS = [
    re.compile(r"(?is)>?\s*\*\*\[?image generation failed\]?\*\*.*?(?=\n{2,}|$)"),
    re.compile(r"(?im)^\s*>?\s*(?:error|traceback|stack trace):.*$"),
    re.compile(r"(?im)^\s*>?.*(?:500 internal|internal server error|api key|google\.genai|openai).*?$"),
]

PLACEHOLDER_REFERENCE_PATTERNS = [
    re.compile(r"selected\s+key\s+references\s+from\s+original\s+list\s+for\s+brevity\s+and\s+executive\s+focus", re.IGNORECASE),
    re.compile(r"full\s+reference\s+list\s+available\s+upon\s+request", re.IGNORECASE),
    re.compile(r"references?\s+available\s+upon\s+request", re.IGNORECASE),
    re.compile(r"sources?\s+available\s+upon\s+request", re.IGNORECASE),
    re.compile(r"full\s+citations?\s+available\s+upon\s+request", re.IGNORECASE),
    re.compile(r"references?\s+omitted\s+for\s+brevity", re.IGNORECASE),
    re.compile(r"sources?\s+omitted\s+for\s+brevity", re.IGNORECASE),
]

BRACKETED_SOURCE_PATTERN = re.compile(r"\[Source\s+\d+(?:,\s*Source\s+\d+)*\]", re.IGNORECASE)
SOURCE_CITATION_RUN_PATTERN = re.compile(r"(^|[^\[\w])(Source\s+\d+(?:\s*Source\s+\d+)+)(?![\]\w])", re.IGNORECASE)
SINGLE_SOURCE_CITATION_PATTERN = re.compile(r"(^|[^\[\w])Source\s+(\d+)(?![\]\w])", re.IGNORECASE)
DUPLICATE_SOURCE_LINE_PATTERN = re.compile(r"^\s*(?:[-*]\s*)?\[?Source\s+\d+\]?\s*[-:]\s+\S.*$", re.IGNORECASE)
SOURCE_HEADING_PATTERN = re.compile(r"^\s*#{1,3}\s+Sources?\s*$", re.IGNORECASE)
REFERENCE_HEADING_PATTERN = re.compile(r"^(\s*)(#{1,6}\s+)?References\s*$", re.IGNORECASE)
SELECTED_REFERENCE_HEADING_PATTERN = re.compile(r"^\s*(?:#{1,6}\s+)?Selected\s+References\s*$", re.IGNORECASE)


def _split_code_fences(text: str) -> list[tuple[bool, str]]:
    parts: list[tuple[bool, str]] = []
    last = 0
    for match in re.finditer(r"```[\s\S]*?```", text):
        if match.start() > last:
            parts.append((False, text[last:match.start()]))
        parts.append((True, match.group(0)))
        last = match.end()
    if last < len(text):
        parts.append((False, text[last:]))
    return parts


def _clean_segment(segment: str) -> str:
    cleaned = unicodedata.normalize("NFC", segment)
    for bad, replacement in MOJIBAKE_REPLACEMENTS.items():
        cleaned = cleaned.replace(bad, replacement)
    cleaned = re.sub(r"K-?936\b", "K-6", cleaned)
    cleaned = re.sub(r"\bAI'?99s\b", "AI's", cleaned)
    cleaned = re.sub(r"[ \t]+\n", "\n", cleaned)
    return cleaned


def clean_generated_text(text: str | None) -> str:
    if not text:
        return ""
    return "".join(part if is_code else _clean_segment(part) for is_code, part in _split_code_fences(str(text)))


def remove_generic_source_placeholders(markdown: str) -> str:
    def clean_segment(segment: str) -> str:
        lines = segment.splitlines()
        cleaned_lines: list[str] = []
        in_reference_section = False
        for line in lines:
            is_reference_heading = bool(
                REFERENCE_HEADING_PATTERN.match(line) or SELECTED_REFERENCE_HEADING_PATTERN.match(line)
            )
            is_other_heading = bool(re.match(r"^\s*#{1,6}\s+\S", line)) and not is_reference_heading
            if is_other_heading:
                in_reference_section = False
            if is_reference_heading:
                in_reference_section = True
                cleaned_lines.append(line)
                continue
            if in_reference_section:
                cleaned_lines.append(line)
                continue

            cleaned = line
            for pattern in GENERIC_SOURCE_PATTERNS:
                cleaned = pattern.sub(" ", cleaned)
            cleaned = re.sub(r"\s+([.,;:])", r"\1", cleaned)
            cleaned_lines.append(cleaned)
        return "\n".join(cleaned_lines)

    return "".join(part if is_code else clean_segment(part) for is_code, part in _split_code_fences(markdown))


def remove_raw_error_blocks(markdown: str) -> str:
    cleaned = markdown
    for pattern in RAW_ERROR_PATTERNS:
        cleaned = pattern.sub("", cleaned)
    cleaned = re.sub(r"!\[[^\]]*\]\(\s*\)", "", cleaned)
    cleaned = re.sub(r"\[\[IMAGE_\d+\]\]", "", cleaned)
    return cleaned


def contains_placeholder_reference_language(markdown: str | None) -> bool:
    if not markdown:
        return False
    return any(pattern.search(str(markdown)) for pattern in PLACEHOLDER_REFERENCE_PATTERNS)


def _is_placeholder_reference_line(line: str) -> bool:
    stripped = line.strip()
    stripped = re.sub(r"^\s*[-*>]+\s*", "", stripped)
    stripped = stripped.strip("[]() ")
    return bool(stripped) and any(pattern.fullmatch(stripped) or pattern.search(stripped) for pattern in PLACEHOLDER_REFERENCE_PATTERNS)


def _line_has_reference_content(line: str) -> bool:
    stripped = line.strip()
    if not stripped:
        return False
    if REFERENCE_HEADING_PATTERN.match(stripped) or SELECTED_REFERENCE_HEADING_PATTERN.match(stripped):
        return False
    return bool(re.search(r"https?://|\[[^\]]+\]\([^)]+\)|^\s*(?:[-*]|\d+\.)\s+\S", stripped))


def remove_placeholder_reference_language(markdown: str) -> str:
    def clean_segment(segment: str) -> str:
        lines = segment.splitlines()
        cleaned_lines: list[str] = []
        current_reference_heading_index: int | None = None
        current_reference_had_placeholder = False
        current_reference_has_content = False

        def finalize_reference_section() -> None:
            nonlocal current_reference_heading_index, current_reference_had_placeholder, current_reference_has_content
            if current_reference_heading_index is None:
                return
            if current_reference_has_content:
                if current_reference_had_placeholder:
                    heading = cleaned_lines[current_reference_heading_index]
                    prefix_match = re.match(r"^(\s*)(#{1,6}\s+)?", heading)
                    prefix = prefix_match.group(0) if prefix_match else ""
                    cleaned_lines[current_reference_heading_index] = f"{prefix}Selected References"
            else:
                del cleaned_lines[current_reference_heading_index:]
            current_reference_heading_index = None
            current_reference_had_placeholder = False
            current_reference_has_content = False

        for line in lines:
            is_reference_heading = bool(REFERENCE_HEADING_PATTERN.match(line) or SELECTED_REFERENCE_HEADING_PATTERN.match(line))
            is_other_heading = bool(re.match(r"^\s*#{1,6}\s+\S", line)) and not is_reference_heading

            if is_other_heading:
                finalize_reference_section()

            if _is_placeholder_reference_line(line):
                if current_reference_heading_index is not None:
                    current_reference_had_placeholder = True
                continue

            if is_reference_heading:
                finalize_reference_section()
                cleaned_lines.append(line)
                current_reference_heading_index = len(cleaned_lines) - 1
                current_reference_had_placeholder = False
                current_reference_has_content = False
                continue

            if current_reference_heading_index is not None and _line_has_reference_content(line):
                current_reference_has_content = True

            cleaned_lines.append(line)

        finalize_reference_section()
        return "\n".join(cleaned_lines)

    return "".join(part if is_code else clean_segment(part) for is_code, part in _split_code_fences(markdown))


def _normalize_citation_segment(segment: str) -> str:
    protected: list[str] = []

    def protect(match: re.Match) -> str:
        protected.append(match.group(0))
        return f"@@SOURCE_CITATION_{len(protected) - 1}@@"

    def restore(match: re.Match) -> str:
        return protected[int(match.group(1))]

    def format_run(match: re.Match) -> str:
        prefix = match.group(1)
        numbers = re.findall(r"Source\s+(\d+)", match.group(2), flags=re.IGNORECASE)
        return prefix + "[" + ", ".join(f"Source {number}" for number in numbers) + "]"

    cleaned = BRACKETED_SOURCE_PATTERN.sub(protect, segment)
    cleaned = SOURCE_CITATION_RUN_PATTERN.sub(format_run, cleaned)
    cleaned = SINGLE_SOURCE_CITATION_PATTERN.sub(lambda match: f"{match.group(1)}[Source {match.group(2)}]", cleaned)
    return re.sub(r"@@SOURCE_CITATION_(\d+)@@", restore, cleaned)


def normalize_inline_citations(markdown: str) -> str:
    return "".join(part if is_code else _normalize_citation_segment(part) for is_code, part in _split_code_fences(markdown))


def remove_duplicate_source_mapping_lines(markdown: str) -> str:
    def clean_segment(segment: str) -> str:
        lines = segment.splitlines()
        if not any(re.match(r"^\s*##\s+References\s*$", line, flags=re.IGNORECASE) for line in lines):
            return segment

        cleaned_lines: list[str] = []
        pending_source_heading: str | None = None
        source_run_count = 0

        def flush_pending() -> None:
            nonlocal pending_source_heading, source_run_count
            if pending_source_heading is not None and source_run_count == 0:
                cleaned_lines.append(pending_source_heading)
            pending_source_heading = None
            source_run_count = 0

        for line in lines:
            is_duplicate_source_line = bool(DUPLICATE_SOURCE_LINE_PATTERN.match(line)) and "http://" not in line and "https://" not in line
            if SOURCE_HEADING_PATTERN.match(line):
                flush_pending()
                pending_source_heading = line
                continue
            if is_duplicate_source_line:
                source_run_count += 1
                continue
            flush_pending()
            cleaned_lines.append(line)

        flush_pending()
        return "\n".join(cleaned_lines)

    return "".join(part if is_code else clean_segment(part) for is_code, part in _split_code_fences(markdown))


def normalize_markdown_spacing(markdown: str) -> str:
    cleaned = re.sub(r"\n{3,}", "\n\n", markdown)
    cleaned = re.sub(r"(?m)^[ \t]+$", "", cleaned)
    cleaned = re.sub(r"(?m)(!\[[^\]]+\]\([^)]+\))([^\n*_])", r"\1\n\2", cleaned)
    return cleaned.strip() + "\n"


def polish_markdown(markdown: str | None, remove_generic_sources: bool = True) -> str:
    cleaned = clean_generated_text(markdown)
    cleaned = remove_raw_error_blocks(cleaned)
    cleaned = remove_placeholder_reference_language(cleaned)
    if remove_generic_sources:
        cleaned = remove_generic_source_placeholders(cleaned)
    cleaned = normalize_inline_citations(cleaned)
    cleaned = remove_duplicate_source_mapping_lines(cleaned)
    return normalize_markdown_spacing(cleaned)
