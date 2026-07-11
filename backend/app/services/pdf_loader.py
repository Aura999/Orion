from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import BinaryIO

MAX_PDF_BYTES = 25 * 1024 * 1024
CHUNK_SIZE = 1200
CHUNK_OVERLAP = 120
CHUNK_SEPARATORS = ("\n\n", "\n", ". ", "? ", "! ", "• ", "- ", " ")


class PDFLoadError(ValueError):
    pass


@dataclass
class PageText:
    page_number: int
    text: str


@dataclass
class DocumentChunk:
    text: str
    page_number: int
    chunk_index: int


@dataclass
class ExtractedPDF:
    pages: int
    characters: int
    chunks: list[DocumentChunk]


def _normalize_page_text(text: str) -> str:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    normalized = re.sub(r"[ \t]+", " ", normalized)
    normalized = re.sub(r"\n{3,}", "\n\n", normalized)
    return normalized.strip()


def _natural_chunk_end(text: str, start: int, max_end: int) -> int:
    if max_end >= len(text):
        return len(text)

    window = text[start:max_end]
    min_offset = min(len(window), int(CHUNK_SIZE * 0.65))
    for separator in CHUNK_SEPARATORS:
        position = window.rfind(separator, min_offset)
        if position != -1:
            return start + position + len(separator)
    return max_end


def _next_chunk_start(text: str, current_start: int, current_end: int) -> int:
    if current_end >= len(text):
        return current_end

    target = max(0, current_end - CHUNK_OVERLAP)
    search_window = text[target : min(len(text), target + 180)]
    boundary = re.search(r"(?:[.!?]\s+|\n+)(?=[A-Z0-9\"'(-])", search_window)
    if boundary:
        next_start = target + boundary.end()
    else:
        whitespace = re.search(r"\s+", search_window)
        next_start = target + whitespace.end() if whitespace else target
    if next_start <= current_start:
        return current_end
    return next_start


def _chunk_text(text: str, page_number: int, start_index: int) -> list[DocumentChunk]:
    chunks: list[DocumentChunk] = []
    clean_text = _normalize_page_text(text)
    if not clean_text:
        return chunks

    start = 0
    chunk_index = start_index
    while start < len(clean_text):
        max_end = min(start + CHUNK_SIZE, len(clean_text))
        end = _natural_chunk_end(clean_text, start, max_end)
        chunks.append(
            DocumentChunk(
                text=clean_text[start:end].strip(),
                page_number=page_number,
                chunk_index=chunk_index,
            )
        )
        chunk_index += 1
        if end >= len(clean_text):
            break
        start = _next_chunk_start(clean_text, start, end)
    return chunks


def _extract_pages(path: Path) -> tuple[int, list[PageText]]:
    try:
        import fitz  # type: ignore
    except ImportError as exc:
        raise PDFLoadError("PyMuPDF is not installed. Install pymupdf to process PDFs.") from exc

    try:
        with fitz.open(path) as doc:
            pages: list[PageText] = []
            for page_index in range(doc.page_count):
                page = doc.load_page(page_index)
                text = page.get_text("text").strip()
                if text:
                    pages.append(PageText(page_number=page_index + 1, text=text))
            return doc.page_count, pages
    except Exception as exc:
        raise PDFLoadError(f"Could not extract text from PDF: {exc}") from exc


def extract_pdf(file: BinaryIO, filename: str, size: int | None = None) -> ExtractedPDF:
    if not filename.lower().endswith(".pdf"):
        raise PDFLoadError("Only PDF files are supported.")
    if size is not None and size > MAX_PDF_BYTES:
        raise PDFLoadError("PDF is too large. Upload a file smaller than 25 MB.")

    with NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
        tmp_path = Path(tmp.name)
        total = 0
        while True:
            data = file.read(1024 * 1024)
            if not data:
                break
            total += len(data)
            if total > MAX_PDF_BYTES:
                tmp.close()
                tmp_path.unlink(missing_ok=True)
                raise PDFLoadError("PDF is too large. Upload a file smaller than 25 MB.")
            tmp.write(data)

    try:
        page_count, pages = _extract_pages(tmp_path)
    finally:
        tmp_path.unlink(missing_ok=True)

    chunks: list[DocumentChunk] = []
    for page in pages:
        chunks.extend(_chunk_text(page.text, page.page_number, len(chunks)))

    characters = sum(len(page.text) for page in pages)
    if not chunks or characters == 0:
        raise PDFLoadError("No extractable text found in this PDF.")

    return ExtractedPDF(pages=page_count, characters=characters, chunks=chunks)


def extract_pdf_from_path(path: Path, filename: str, size: int | None = None) -> ExtractedPDF:
    if not filename.lower().endswith(".pdf"):
        raise PDFLoadError("Only PDF files are supported.")
    file_size = size if size is not None else path.stat().st_size
    if file_size > MAX_PDF_BYTES:
        raise PDFLoadError("PDF is too large. Upload a file smaller than 25 MB.")

    page_count, pages = _extract_pages(path)

    chunks: list[DocumentChunk] = []
    for page in pages:
        chunks.extend(_chunk_text(page.text, page.page_number, len(chunks)))

    characters = sum(len(page.text) for page in pages)
    if not chunks or characters == 0:
        raise PDFLoadError("No extractable text found in this PDF.")

    return ExtractedPDF(pages=page_count, characters=characters, chunks=chunks)
