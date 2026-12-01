"""Structured document intelligence: safe validation, parsing, and quality metrics."""
from __future__ import annotations

import hashlib
import io
import re
import unicodedata
import zipfile
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from app.core.config import settings

PARSER_VERSION = "1.0.0"
MAX_FILENAME_LENGTH = 180
MAX_ZIP_UNCOMPRESSED_BYTES = 200 * 1024 * 1024
MAX_ZIP_RATIO = 200


class DocumentIntelligenceError(ValueError):
    """A safe, user-facing document validation or parsing failure."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message

    def __str__(self) -> str:
        return f"{self.code}: {self.message}"


@dataclass(slots=True)
class ParsedBlock:
    kind: str
    text: str
    page: int | None = None
    section: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class ParsedDocument:
    filename: str
    extension: str
    mime_type: str
    text: str
    blocks: list[ParsedBlock]
    page_count: int
    table_count: int
    heading_count: int
    char_count: int
    quality_score: float
    parser: str
    parser_version: str
    sha256: str
    warnings: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def ocr_required(self) -> bool:
        return "ocr_required" in self.warnings

    def summary(self, max_blocks: int = 20) -> dict[str, Any]:
        return {
            "filename": self.filename,
            "extension": self.extension,
            "mime_type": self.mime_type,
            "page_count": self.page_count,
            "table_count": self.table_count,
            "heading_count": self.heading_count,
            "char_count": self.char_count,
            "quality_score": self.quality_score,
            "parser": self.parser,
            "parser_version": self.parser_version,
            "sha256": self.sha256,
            "warnings": self.warnings,
            "ocr_required": self.ocr_required,
            "metadata": self.metadata,
            "blocks": [
                {
                    "kind": block.kind,
                    "text": block.text[:1000],
                    "page": block.page,
                    "section": block.section,
                }
                for block in self.blocks[:max_blocks]
            ],
            "truncated": len(self.blocks) > max_blocks,
        }


@dataclass(slots=True)
class SafeUpload:
    filename: str
    extension: str
    mime_type: str
    content: bytes
    sha256: str


def sanitize_filename(filename: str) -> str:
    """Return a basename-only, control-free filename bounded in length."""
    name = Path(filename or "").name
    name = unicodedata.normalize("NFKC", name)
    name = "".join(ch for ch in name if ch >= " " and ch not in '<>:"/\\|?*')
    name = name.strip(" .")
    if not name:
        raise DocumentIntelligenceError("invalid_filename", "文件名不能为空")
    if len(name) > MAX_FILENAME_LENGTH:
        suffix = Path(name).suffix[:20]
        name = f"{Path(name).stem[: MAX_FILENAME_LENGTH - len(suffix)]}{suffix}"
    return name


def _extension(filename: str) -> str:
    return Path(filename).suffix.lower().lstrip(".")


def _detect_mime(extension: str, content: bytes) -> str:
    head = content[:8192]
    if content.startswith(b"%PDF-"):
        return "application/pdf"
    if content.startswith(b"\x89PNG"):
        return "image/png"
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if content.startswith(b"BM"):
        return "image/bmp"
    if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "image/webp"
    if zipfile.is_zipfile(io.BytesIO(content)):
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as archive:
                if "word/document.xml" in archive.namelist():
                    return "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                if "[Content_Types].xml" in archive.namelist():
                    return "application/zip"
        except zipfile.BadZipFile:
            pass
    lowered = head.lower()
    if extension in {"html", "htm"} and (b"<html" in lowered or b"<!doctype html" in lowered):
        return "text/html"
    if extension in {"txt", "md"}:
        return "text/markdown" if extension == "md" else "text/plain"
    return "application/octet-stream"


def _validate_archive(content: bytes) -> None:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            infos = archive.infolist()
            if len(infos) > 2000:
                raise DocumentIntelligenceError("archive_too_many_entries", "文档压缩包条目过多")
            compressed = max(1, sum(info.compress_size for info in infos))
            uncompressed = sum(info.file_size for info in infos)
            if uncompressed > MAX_ZIP_UNCOMPRESSED_BYTES:
                raise DocumentIntelligenceError("archive_too_large", "文档解压后体积过大")
            if uncompressed / compressed > MAX_ZIP_RATIO:
                raise DocumentIntelligenceError("archive_ratio_suspicious", "文档压缩比异常，已拒绝")
    except zipfile.BadZipFile as exc:
        raise DocumentIntelligenceError("invalid_docx", "DOCX 文件不是有效压缩包") from exc


def validate_upload(filename: str, content: bytes) -> SafeUpload:
    """Validate type, size, magic, and archive safety without trusting the extension."""
    safe_name = sanitize_filename(filename)
    extension = _extension(safe_name)
    allowed = settings.allowed_extension_set
    if extension not in allowed:
        raise DocumentIntelligenceError(
            "unsupported_extension",
            f"仅支持上传：{', '.join(sorted(allowed))}",
        )
    if not content:
        raise DocumentIntelligenceError("empty_file", "文件内容为空")
    if len(content) > settings.max_upload_bytes:
        raise DocumentIntelligenceError(
            "file_too_large",
            f"文件超过上限 {settings.max_upload_bytes} 字节",
        )

    mime_type = _detect_mime(extension, content)
    expected = {
        "pdf": "application/pdf",
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    }.get(extension)
    if expected and mime_type != expected:
        raise DocumentIntelligenceError(
            "mime_mismatch",
            f"文件内容与扩展名 .{extension} 不匹配",
        )
    if extension == "docx":
        _validate_archive(content)
    if extension in {"txt", "md", "html", "htm"} and b"\x00" in content[:8192]:
        raise DocumentIntelligenceError("binary_text", "文本文件包含二进制内容")

    return SafeUpload(
        filename=safe_name,
        extension=extension,
        mime_type=mime_type,
        content=content,
        sha256=hashlib.sha256(content).hexdigest(),
    )


def _decode_text(raw: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-16", "gb18030"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _clean_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{4,}", "\n\n\n", text)
    return text.strip()


def _quality_score(text: str) -> float:
    if not text:
        return 0.0
    meaningful = sum(1 for ch in text if not ch.isspace())
    replacement_ratio = text.count("\ufffd") / max(1, len(text))
    control_ratio = sum(1 for ch in text if ord(ch) < 32 and ch not in "\n\t") / max(1, len(text))
    length_factor = min(1.0, meaningful / 80)
    score = length_factor - replacement_ratio * 4 - control_ratio * 8
    return round(max(0.0, min(1.0, score)), 4)


def _finalize(
    upload: SafeUpload,
    blocks: list[ParsedBlock],
    *,
    parser: str,
    page_count: int = 1,
    warnings: list[str] | None = None,
    metadata: dict[str, Any] | None = None,
) -> ParsedDocument:
    filtered = [block for block in blocks if block.text.strip()]
    text = _clean_text("\n\n".join(block.text for block in filtered))
    warnings = list(warnings or [])
    meaningful = len(re.sub(r"\s", "", text))
    if meaningful == 0:
        warnings.append("ocr_required")
    elif meaningful < settings.min_chunk_chars:
        warnings.append("low_content")
    quality = _quality_score(text)
    return ParsedDocument(
        filename=upload.filename,
        extension=upload.extension,
        mime_type=upload.mime_type,
        text=text,
        blocks=filtered,
        page_count=page_count,
        table_count=sum(1 for block in filtered if block.kind == "table"),
        heading_count=sum(1 for block in filtered if block.kind == "heading"),
        char_count=len(text),
        quality_score=quality,
        parser=parser,
        parser_version=PARSER_VERSION,
        sha256=upload.sha256,
        warnings=sorted(set(warnings)),
        metadata=metadata or {},
    )


def _parse_plain(upload: SafeUpload) -> ParsedDocument:
    text = _clean_text(_decode_text(upload.content))
    paragraphs = [part.strip() for part in re.split(r"\n\s*\n", text) if part.strip()]
    blocks = [ParsedBlock(kind="paragraph", text=part, page=1) for part in paragraphs]
    return _finalize(upload, blocks, parser="plain_text")


def _parse_markdown(upload: SafeUpload) -> ParsedDocument:
    text = _clean_text(_decode_text(upload.content))
    blocks: list[ParsedBlock] = []
    section: str | None = None
    table_lines: list[str] = []

    def flush_table() -> None:
        nonlocal table_lines
        if table_lines:
            blocks.append(
                ParsedBlock(
                    kind="table",
                    text="\n".join(table_lines),
                    page=1,
                    section=section,
                    metadata={"rows": len(table_lines)},
                )
            )
            table_lines = []

    for raw_line in text.splitlines():
        line = raw_line.rstrip()
        heading = re.match(r"^(#{1,6})\s+(.+)$", line)
        if heading:
            flush_table()
            section = heading.group(2).strip()
            blocks.append(
                ParsedBlock(
                    kind="heading",
                    text=section,
                    page=1,
                    section=section,
                    metadata={"level": len(heading.group(1))},
                )
            )
        elif line.lstrip().startswith("|") and line.rstrip().endswith("|"):
            table_lines.append(line)
        elif line.strip():
            flush_table()
            blocks.append(ParsedBlock(kind="paragraph", text=line.strip(), page=1, section=section))
        else:
            flush_table()
    flush_table()
    return _finalize(upload, blocks, parser="markdown")


def _parse_pdf(upload: SafeUpload) -> ParsedDocument:
    from pypdf import PdfReader

    try:
        reader = PdfReader(io.BytesIO(upload.content))
    except Exception as exc:  # noqa: BLE001 third-party parser errors are translated
        raise DocumentIntelligenceError("invalid_pdf", "PDF 文件无法解析") from exc
    if reader.is_encrypted:
        try:
            reader.decrypt("")
        except Exception as exc:  # noqa: BLE001
            raise DocumentIntelligenceError("encrypted_pdf", "PDF 已加密，无法读取") from exc

    blocks: list[ParsedBlock] = []
    warnings: list[str] = []
    for index, page in enumerate(reader.pages, start=1):
        try:
            page_text = page.extract_text() or ""
        except Exception:  # noqa: BLE001
            page_text = ""
            warnings.append(f"page_{index}_extract_failed")
        page_text = _clean_text(page_text)
        if page_text:
            blocks.append(ParsedBlock(kind="page", text=page_text, page=index))
        else:
            warnings.append(f"page_{index}_empty")

    metadata = {}
    try:
        raw_metadata = reader.metadata or {}
        for key in ("/Title", "/Author", "/Subject", "/Creator"):
            value = raw_metadata.get(key)
            if value:
                metadata[key.lstrip("/").lower()] = str(value)[:500]
    except Exception:  # noqa: BLE001
        warnings.append("metadata_unreadable")
    return _finalize(
        upload,
        blocks,
        parser="pypdf",
        page_count=len(reader.pages),
        warnings=warnings,
        metadata=metadata,
    )


def _parse_image(upload: SafeUpload) -> ParsedDocument:
    """图片走 OCR：用真实多模态模型识别文字，无凭据时如实 BLOCKED。"""
    from app.services import ocr_service

    result = ocr_service.ocr_image_bytes(upload.content, upload.mime_type)
    warnings: list[str] = []
    if result.status != "PASS":
        warnings.append("ocr_failed")
    text = result.text if result.status == "PASS" else ""
    if result.status == "BLOCKED":
        warnings.append("ocr_blocked")
    blocks: list[ParsedBlock] = []
    if text.strip():
        for index, part in enumerate(re.split(r"\n\s*\n", text), start=1):
            part = part.strip()
            if part:
                blocks.append(ParsedBlock(kind="ocr", text=part, page=index))
    metadata = {
        "ocr": {
            "status": result.status,
            "error_code": result.error_code,
            "model": result.model,
            "latency_ms": round(result.latency_ms, 3),
            "total_tokens": result.total_tokens,
        }
    }
    return _finalize(
        upload,
        blocks,
        parser="ocr_dashscope",
        page_count=len(blocks) or 1,
        warnings=warnings,
        metadata=metadata,
    )


def _parse_docx(upload: SafeUpload) -> ParsedDocument:
    from docx import Document as DocxDocument
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    try:
        document = DocxDocument(io.BytesIO(upload.content))
    except Exception as exc:  # noqa: BLE001
        raise DocumentIntelligenceError("invalid_docx", "DOCX 文件无法解析") from exc

    blocks: list[ParsedBlock] = []
    section: str | None = None
    for item in document.iter_inner_content():
        if isinstance(item, Paragraph):
            text = _clean_text(item.text)
            if not text:
                continue
            style_name = (item.style.name if item.style else "") or ""
            if style_name.lower().startswith("heading"):
                section = text
                level_match = re.search(r"(\d+)", style_name)
                level = int(level_match.group(1)) if level_match else 1
                blocks.append(
                    ParsedBlock(
                        kind="heading",
                        text=text,
                        page=1,
                        section=section,
                        metadata={"level": level},
                    )
                )
            else:
                blocks.append(ParsedBlock(kind="paragraph", text=text, page=1, section=section))
        elif isinstance(item, Table):
            rows = []
            for row in item.rows:
                cells = [_clean_text(cell.text) for cell in row.cells]
                if any(cells):
                    rows.append("\t".join(cells))
            if rows:
                blocks.append(
                    ParsedBlock(
                        kind="table",
                        text="\n".join(rows),
                        page=1,
                        section=section,
                        metadata={"rows": len(rows)},
                    )
                )
    return _finalize(
        upload,
        blocks,
        parser="python-docx",
        metadata={"core_properties": {"title": document.core_properties.title or ""}},
    )


class _HTMLBlockParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.blocks: list[ParsedBlock] = []
        self._skip_depth = 0
        self._current_tag: str | None = None
        self._buffer: list[str] = []
        self._section: str | None = None
        self._table_rows: list[list[str]] = []
        self._table_row: list[str] | None = None
        self._table_cell: list[str] | None = None
        self.title = ""
        self._in_title = False

    def handle_starttag(self, tag: str, attrs) -> None:
        tag = tag.lower()
        if tag in {"script", "style", "noscript"}:
            self._skip_depth += 1
        elif tag == "title":
            self._in_title = True
        elif tag in {"h1", "h2", "h3", "h4", "h5", "h6", "p", "li"}:
            self._flush_text()
            self._current_tag = tag
        elif tag == "table":
            self._flush_text()
            self._table_rows = []
        elif tag == "tr" and self._skip_depth == 0:
            self._table_row = []
        elif tag in {"td", "th"} and self._table_row is not None:
            self._table_cell = []
        elif tag == "br" and self._current_tag:
            self._buffer.append("\n")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in {"script", "style", "noscript"}:
            self._skip_depth = max(0, self._skip_depth - 1)
        elif tag == "title":
            self._in_title = False
        elif tag in {"h1", "h2", "h3", "h4", "h5", "h6", "p", "li"}:
            self._flush_text(tag)
        elif tag in {"td", "th"} and self._table_cell is not None:
            if self._table_row is not None:
                self._table_row.append(_clean_text(" ".join(self._table_cell)))
            self._table_cell = None
        elif tag == "tr" and self._table_row is not None:
            if any(self._table_row):
                self._table_rows.append(self._table_row)
            self._table_row = None
        elif tag == "table":
            if self._table_rows:
                self.blocks.append(
                    ParsedBlock(
                        kind="table",
                        text="\n".join("\t".join(row) for row in self._table_rows),
                        page=1,
                        section=self._section,
                        metadata={"rows": len(self._table_rows)},
                    )
                )
            self._table_rows = []

    def handle_data(self, data: str) -> None:
        if self._skip_depth:
            return
        if self._in_title:
            self.title += data
        elif self._table_cell is not None:
            self._table_cell.append(data)
        elif self._current_tag:
            self._buffer.append(data)

    def _flush_text(self, tag: str | None = None) -> None:
        if not self._current_tag:
            return
        text = _clean_text(" ".join(self._buffer))
        self._buffer = []
        current = tag or self._current_tag
        self._current_tag = None
        if not text:
            return
        if current.startswith("h"):
            self._section = text
            self.blocks.append(
                ParsedBlock(
                    kind="heading",
                    text=text,
                    page=1,
                    section=text,
                    metadata={"level": int(current[1])},
                )
            )
        else:
            self.blocks.append(
                ParsedBlock(
                    kind="list" if current == "li" else "paragraph",
                    text=text,
                    page=1,
                    section=self._section,
                )
            )


def _parse_html(upload: SafeUpload) -> ParsedDocument:
    parser = _HTMLBlockParser()
    try:
        parser.feed(_decode_text(upload.content))
        parser.close()
    except Exception as exc:  # noqa: BLE001
        raise DocumentIntelligenceError("invalid_html", "HTML 文件无法解析") from exc
    return _finalize(
        upload,
        parser.blocks,
        parser="stdlib_html",
        metadata={"title": _clean_text(parser.title)},
    )


_PARSERS = {
    "txt": _parse_plain,
    "md": _parse_markdown,
    "pdf": _parse_pdf,
    "docx": _parse_docx,
    "html": _parse_html,
    "htm": _parse_html,
    "png": _parse_image,
    "jpg": _parse_image,
    "jpeg": _parse_image,
    "bmp": _parse_image,
    "webp": _parse_image,
}


def parse_bytes(filename: str, content: bytes) -> ParsedDocument:
    upload = validate_upload(filename, content)
    parser = _PARSERS.get(upload.extension)
    if parser is None:
        raise DocumentIntelligenceError("unsupported_extension", f"不支持的文件类型：{upload.extension}")
    return parser(upload)


def parser_capabilities() -> dict[str, Any]:
    from app.services import ocr_service

    ocr_info = ocr_service.ocr_status()
    return {
        "parsers": sorted(_PARSERS),
        "max_upload_bytes": settings.max_upload_bytes,
        "ocr": {
            "available": ocr_info["configured"],
            "state": ocr_info["state"],
            "status": ocr_info["state"],
            "model": ocr_info["model"],
            "pdf_renderer_available": ocr_info["pdf_renderer_available"],
            "pdf_ocr_state": ocr_info["pdf_ocr_state"],
            "detail": ocr_info["detail"],
        },
        "parser_version": PARSER_VERSION,
        "supported_features": {
            "page_metadata": ["pdf"],
            "headings": ["md", "docx", "html", "htm"],
            "tables": ["md", "docx", "html", "htm"],
            "archive_safety": ["docx"],
        },
    }
