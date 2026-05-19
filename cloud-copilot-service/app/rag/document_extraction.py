"""Extract plain text from office documents for RAG ingest."""

from __future__ import annotations

import csv
import io
import json
import re
from pathlib import Path
from typing import Any

from app.config.logging import get_logger

logger = get_logger(__name__)

SUPPORTED_EXTENSIONS = frozenset(
    {
        ".pdf",
        ".docx",
        ".doc",
        ".xlsx",
        ".xls",
        ".csv",
        ".tsv",
        ".pptx",
        ".ppt",
        ".txt",
        ".md",
        ".markdown",
        ".json",
        ".xml",
        ".html",
        ".htm",
        ".rtf",
    }
)

_MIME_TO_EXT = {
    "application/pdf": ".pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": ".pptx",
    "text/csv": ".csv",
    "text/plain": ".txt",
    "text/markdown": ".md",
    "application/json": ".json",
}


def resolve_extension(filename: str, content_type: str | None = None) -> str:
    ext = Path(filename or "").suffix.lower()
    if ext:
        return ext
    if content_type:
        return _MIME_TO_EXT.get(content_type.split(";")[0].strip().lower(), "")
    return ""


def is_supported_document(filename: str, content_type: str | None = None) -> bool:
    ext = resolve_extension(filename, content_type)
    return ext in SUPPORTED_EXTENSIONS


def recommended_chunk_strategy(filename: str, content_type: str | None = None) -> str:
    ext = resolve_extension(filename, content_type)
    if ext in {".xlsx", ".xls", ".csv", ".tsv"}:
        return "context"
    if ext in {".json", ".xml"}:
        return "context"
    return "semantic"


def extract_document_bytes(
    data: bytes,
    filename: str,
    *,
    content_type: str | None = None,
) -> tuple[str, dict[str, Any]]:
    """Return (text, metadata) for RAG ingest."""
    ext = resolve_extension(filename, content_type)
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError(
            f"Formato nao suportado: {ext or filename}. "
            f"Suportados: {', '.join(sorted(SUPPORTED_EXTENSIONS))}"
        )
    if not data:
        raise ValueError("Arquivo vazio")

    meta: dict[str, Any] = {
        "source_filename": filename,
        "source_extension": ext,
        "source_bytes": len(data),
        "document_type": "file",
    }

    if ext == ".pdf":
        text = _extract_pdf(data)
    elif ext == ".docx":
        text = _extract_docx(data)
    elif ext == ".doc":
        text = _extract_doc_legacy(data, filename)
    elif ext in {".xlsx", ".xls"}:
        text = _extract_excel(data, ext)
    elif ext in {".csv", ".tsv"}:
        text = _extract_csv(data, ext)
    elif ext == ".pptx":
        text = _extract_pptx(data)
    elif ext == ".ppt":
        raise ValueError("Formato .ppt legado nao suportado; converta para .pptx")
    elif ext == ".rtf":
        text = _extract_rtf(data)
    elif ext in {".html", ".htm"}:
        text = _extract_html(data)
    elif ext == ".json":
        text = _extract_json(data)
    elif ext == ".xml":
        text = _decode_text(data)
    else:
        text = _decode_text(data)

    text = _normalize_extracted_text(text)
    if not text.strip():
        raise ValueError("Nenhum texto extraido do documento")
    meta["extracted_chars"] = len(text)
    return text, meta


def _normalize_extracted_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"\n{4,}", "\n\n\n", text)
    return text.strip()


def _decode_text(data: bytes) -> str:
    for enc in ("utf-8", "utf-8-sig", "latin-1", "cp1252"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def _extract_pdf(data: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    parts: list[str] = []
    for i, page in enumerate(reader.pages, start=1):
        page_text = (page.extract_text() or "").strip()
        if page_text:
            parts.append(f"## Pagina {i}\n\n{page_text}")
    return "\n\n".join(parts)


def _extract_docx(data: bytes) -> str:
    from docx import Document

    doc = Document(io.BytesIO(data))
    parts: list[str] = []
    for para in doc.paragraphs:
        t = (para.text or "").strip()
        if t:
            parts.append(t)
    for table in doc.tables:
        rows: list[str] = []
        for row in table.rows:
            cells = [((c.text or "").strip()) for c in row.cells]
            if any(cells):
                rows.append(" | ".join(cells))
        if rows:
            parts.append("\n".join(rows))
    return "\n\n".join(parts)


def _extract_doc_legacy(data: bytes, filename: str) -> str:
    """Best-effort for old .doc via raw text scan."""
    if data[:4] == b"PK\x03\x04":
        return _extract_docx(data)
    raw = _decode_text(data)
    cleaned = re.sub(r"[^\x20-\x7E\n\t\u00A0-\u024F]", " ", raw)
    cleaned = re.sub(r" {3,}", " ", cleaned)
    if len(cleaned.strip()) < 80:
        raise ValueError(
            f"Nao foi possivel extrair .doc ({filename}); salve como .docx e reenvie."
        )
    return cleaned


def _extract_excel(data: bytes, ext: str) -> str:
    if ext == ".xls":
        try:
            import xlrd
        except ImportError as exc:
            raise ValueError("Suporte a .xls requer pacote xlrd; use .xlsx") from exc
        book = xlrd.open_workbook(file_contents=data)
        parts: list[str] = []
        for sheet in book.sheets():
            parts.append(f"## Planilha: {sheet.name}\n")
            for rx in range(sheet.nrows):
                row = [str(sheet.cell_value(rx, cx)).strip() for cx in range(sheet.ncols)]
                if any(row):
                    parts.append(" | ".join(row))
        return "\n".join(parts)

    from openpyxl import load_workbook

    wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    parts: list[str] = []
    for name in wb.sheetnames:
        ws = wb[name]
        parts.append(f"## Planilha: {name}\n")
        for row in ws.iter_rows(values_only=True):
            cells = [str(c).strip() if c is not None else "" for c in row]
            if any(cells):
                parts.append(" | ".join(cells))
    wb.close()
    return "\n".join(parts)


def _extract_csv(data: bytes, ext: str) -> str:
    text = _decode_text(data)
    delimiter = "\t" if ext == ".tsv" else ","
    try:
        sniffed = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|")
        delimiter = sniffed.delimiter
    except csv.Error:
        pass
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    rows = [" | ".join(cell.strip() for cell in row if cell is not None) for row in reader]
    rows = [r for r in rows if r.strip()]
    return "## Dados tabulares\n\n" + "\n".join(rows[:5000])


def _extract_pptx(data: bytes) -> str:
    from pptx import Presentation

    prs = Presentation(io.BytesIO(data))
    parts: list[str] = []
    for i, slide in enumerate(prs.slides, start=1):
        slide_parts: list[str] = []
        for shape in slide.shapes:
            if hasattr(shape, "text") and shape.text:
                t = shape.text.strip()
                if t:
                    slide_parts.append(t)
        if slide_parts:
            parts.append(f"## Slide {i}\n\n" + "\n".join(slide_parts))
    return "\n\n".join(parts)


def _extract_rtf(data: bytes) -> str:
    raw = _decode_text(data)
    raw = re.sub(r"\\[a-z]+\d* ?", "", raw)
    raw = raw.replace("{", "").replace("}", "")
    return raw


def _extract_html(data: bytes) -> str:
    try:
        from html.parser import HTMLParser

        class _TextParser(HTMLParser):
            def __init__(self) -> None:
                super().__init__()
                self.parts: list[str] = []

            def handle_data(self, d: str) -> None:
                t = d.strip()
                if t:
                    self.parts.append(t)

        parser = _TextParser()
        parser.feed(_decode_text(data))
        return "\n".join(parser.parts)
    except Exception:
        return re.sub(r"<[^>]+>", " ", _decode_text(data))


def _extract_json(data: bytes) -> str:
    obj = json.loads(_decode_text(data))
    return json.dumps(obj, ensure_ascii=False, indent=2)
