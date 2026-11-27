"""Document Intelligence API schemas."""
from typing import Any

from pydantic import BaseModel


class ParsedBlockOut(BaseModel):
    kind: str
    text: str
    page: int | None = None
    section: str | None = None


class DocumentAnalysisOut(BaseModel):
    filename: str
    extension: str
    mime_type: str
    page_count: int
    table_count: int
    heading_count: int
    char_count: int
    quality_score: float
    parser: str
    parser_version: str
    sha256: str
    warnings: list[str]
    ocr_required: bool
    metadata: dict[str, Any]
    blocks: list[ParsedBlockOut]
    truncated: bool
