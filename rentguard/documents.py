"""Deterministic parsing of text PDFs and UTF-8 documents.

The shared ``Evidence`` Pydantic contract is owned by the integration branch and has
not been committed yet. ``DocumentEvidence.as_dict()`` uses the seven fields in the
team's published contract so the integration adapter can validate each item with
``Evidence.model_validate(item.as_dict())`` once that contract lands.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from typing import BinaryIO, Iterable
import unicodedata


MAX_FILES = 4
MAX_FILE_BYTES = 20 * 1024 * 1024
MAX_PDF_PAGES = 50
MAX_TEXT_CHARS = 200_000


class DocumentParseError(ValueError):
    """An uploaded document cannot be safely used for text evidence."""


@dataclass(frozen=True)
class DocumentFile:
    name: str
    content: bytes
    source_type: str = "private_document"


@dataclass(frozen=True)
class DocumentEvidence:
    id: str
    source_type: str
    source_name: str
    locator: str
    text: str
    url: None = None
    as_of: None = None

    def as_dict(self) -> dict[str, str | None]:
        return asdict(self)


def _safe_name(name: str) -> str:
    # Browsers normally provide a basename, but a client can send path separators.
    result = str(name).replace("\\", "/").split("/")[-1].strip()
    if not result or "\x00" in result:
        raise DocumentParseError("Each document needs a valid filename.")
    return result


def _read_file(value: DocumentFile | Path | BinaryIO) -> DocumentFile:
    if isinstance(value, DocumentFile):
        item = value
    elif isinstance(value, Path):
        try:
            if value.stat().st_size > MAX_FILE_BYTES:
                raise DocumentParseError(f"{value.name}: file exceeds the 20 MB limit.")
            item = DocumentFile(value.name, value.read_bytes())
        except OSError as exc:
            raise DocumentParseError(f"{value.name}: file could not be read.") from exc
    else:
        name = getattr(value, "name", None)
        if name is None:
            raise DocumentParseError("Each upload needs a filename.")
        try:
            if callable(getattr(value, "getvalue", None)):
                content = value.getvalue()
            else:
                position = value.tell() if callable(getattr(value, "tell", None)) else None
                try:
                    if position is not None and callable(getattr(value, "seek", None)):
                        value.seek(0)
                    content = value.read(MAX_FILE_BYTES + 1)
                finally:
                    if position is not None and callable(getattr(value, "seek", None)):
                        value.seek(position)
        except (OSError, ValueError, TypeError) as exc:
            raise DocumentParseError(f"{_safe_name(name)}: upload could not be read.") from exc
        item = DocumentFile(name, content, getattr(value, "source_type", "private_document"))

    name = _safe_name(item.name)
    if not isinstance(item.content, bytes):
        raise DocumentParseError(f"{name}: expected binary file content.")
    if not item.content:
        raise DocumentParseError(f"{name}: file is empty.")
    if len(item.content) > MAX_FILE_BYTES:
        raise DocumentParseError(f"{name}: file exceeds the 20 MB limit.")
    suffix = Path(name).suffix.lower()
    if suffix not in {".pdf", ".txt"}:
        raise DocumentParseError(f"{name}: only text PDF and TXT files are supported.")
    source_type = str(item.source_type).strip()
    if not source_type:
        raise DocumentParseError(f"{name}: source type cannot be blank.")
    return DocumentFile(name, item.content, source_type)


def _clean_text(value: str) -> str:
    value = unicodedata.normalize("NFC", value).replace("\r\n", "\n").replace("\r", "\n")
    value = value.replace("\u00a0", " ")
    if "\x00" in value:
        raise DocumentParseError("Document contains invalid NUL characters.")
    return value


def _pdf_pages(item: DocumentFile) -> list[tuple[int, str]]:
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise RuntimeError("PDF parsing requires the pypdf runtime dependency.") from exc

    try:
        reader = PdfReader(BytesIO(item.content), strict=False)
        if reader.is_encrypted:
            raise DocumentParseError(f"{item.name}: password-protected PDFs are unsupported.")
        if len(reader.pages) > MAX_PDF_PAGES:
            raise DocumentParseError(f"{item.name}: PDF exceeds the 50-page limit.")
        pages = [(number, _clean_text(page.extract_text() or "").strip())
                 for number, page in enumerate(reader.pages, 1)]
    except DocumentParseError:
        raise
    except Exception as exc:
        raise DocumentParseError(f"{item.name}: PDF could not be read as text.") from exc

    if not pages:
        raise DocumentParseError(f"{item.name}: no extractable text found; scanned PDFs need OCR.")
    missing_text = [number for number, text in pages if not text]
    if missing_text:
        page_list = ", ".join(str(number) for number in missing_text[:5])
        raise DocumentParseError(
            f"{item.name}: page {page_list} has no extractable text; complete review cannot be guaranteed."
        )
    return pages


def _txt_lines(item: DocumentFile) -> list[tuple[int, str]]:
    try:
        text = _clean_text(item.content.decode("utf-8-sig"))
    except UnicodeDecodeError as exc:
        raise DocumentParseError(f"{item.name}: TXT file must use UTF-8 encoding.") from exc
    if not text.strip():
        raise DocumentParseError(f"{item.name}: no text found.")
    return [(number, line.strip()) for number, line in enumerate(text.splitlines(), 1) if line.strip()]


def parse_documents(files: Iterable[DocumentFile | Path | BinaryIO]) -> list[DocumentEvidence]:
    """Return source-located text; no model, network, or disk write is performed.

    PDF pages each become one evidence item. Each nonblank TXT line becomes one item
    with an exact line locator. The caller can subdivide PDF pages for retrieval while
    retaining the original evidence ID and locator.
    """
    items = list(files)
    if not items:
        raise DocumentParseError("Select at least one PDF or TXT document.")
    if len(items) > MAX_FILES:
        raise DocumentParseError("At most four documents can be read together.")

    evidence: list[DocumentEvidence] = []
    for index, value in enumerate(items, 1):
        item = _read_file(value)
        is_pdf = item.name.lower().endswith(".pdf")
        segments = _pdf_pages(item) if is_pdf else _txt_lines(item)
        if sum(len(text) for _, text in segments) > MAX_TEXT_CHARS:
            raise DocumentParseError(f"{item.name}: extracted text exceeds the 200,000-character limit.")
        digest = sha256(item.content).hexdigest()[:10]
        for segment_number, text in segments:
            locator = f"page {segment_number}" if is_pdf else f"line {segment_number}"
            segment_id = f"p{segment_number}" if is_pdf else f"l{segment_number}"
            evidence.append(DocumentEvidence(
                id=f"doc{index}-{digest}-{segment_id}",
                source_type=item.source_type,
                source_name=item.name,
                locator=locator,
                text=text,
            ))
    return evidence
