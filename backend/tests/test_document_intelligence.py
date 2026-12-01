"""Structured document parsing and upload safety tests."""
import io

import pytest
from docx import Document as DocxDocument

from app.core.config import settings
from app.services.document_intelligence import (
    DocumentIntelligenceError,
    parse_bytes,
    parser_capabilities,
    sanitize_filename,
)


def _minimal_pdf(text: str = "PDF invoice policy text") -> bytes:
    content = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        f"<< /Length {len(content)} >>\nstream\n".encode() + content + b"\nendstream",
    ]
    payload = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for index, obj in enumerate(objects, start=1):
        offsets.append(len(payload))
        payload.extend(f"{index} 0 obj\n".encode() + obj + b"\nendobj\n")
    xref = len(payload)
    payload.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    for offset in offsets[1:]:
        payload.extend(f"{offset:010d} 00000 n \n".encode())
    payload.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    )
    return bytes(payload)


def _docx_bytes() -> bytes:
    document = DocxDocument()
    document.add_heading("售后政策", level=1)
    document.add_paragraph("商品支持七天无理由退货。")
    table = document.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "条件"
    table.cell(0, 1).text = "说明"
    table.cell(1, 0).text = "时效"
    table.cell(1, 1).text = "签收后七天"
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def test_plain_text_quality_and_hash():
    text = "退货政策适用于全部商品。\n\n物流时效为签收后三天内发货，偏远地区顺延。"
    parsed = parse_bytes("a.txt", (text * 4).encode())
    assert parsed.parser == "plain_text"
    assert parsed.char_count > 10
    assert parsed.quality_score > 0.5
    assert len(parsed.sha256) == 64


def test_markdown_headings_and_tables():
    content = "# 售后\n\n支持七天退货。\n\n| 项目 | 值 |\n|---|---|\n| 时效 | 7天 |".encode()
    parsed = parse_bytes("policy.md", content)
    assert parsed.heading_count == 1
    assert parsed.table_count == 1
    assert any(block.section == "售后" for block in parsed.blocks)


def test_html_extracts_title_headings_tables_and_ignores_scripts():
    content = b"""
    <html><head><title>FAQ</title><script>alert('x')</script></head>
    <body><h1>Shipping</h1><p>Free over 99.</p>
    <table><tr><th>Region</th><th>Days</th></tr><tr><td>CN</td><td>3</td></tr></table>
    </body></html>
    """
    parsed = parse_bytes("faq.html", content)
    assert parsed.metadata["title"] == "FAQ"
    assert parsed.heading_count == 1
    assert parsed.table_count == 1
    assert "alert" not in parsed.text


def test_docx_preserves_headings_and_tables():
    parsed = parse_bytes("policy.docx", _docx_bytes())
    assert parsed.parser == "python-docx"
    assert parsed.heading_count == 1
    assert parsed.table_count == 1
    assert "七天无理由退货" in parsed.text


def test_pdf_page_metadata():
    parsed = parse_bytes("policy.pdf", _minimal_pdf())
    assert parsed.parser == "pypdf"
    assert parsed.page_count == 1
    assert "invoice policy" in parsed.text


def test_extension_magic_mismatch_is_rejected():
    with pytest.raises(DocumentIntelligenceError) as exc:
        parse_bytes("fake.pdf", b"not a pdf")
    assert exc.value.code == "mime_mismatch"


def test_binary_text_is_rejected():
    with pytest.raises(DocumentIntelligenceError) as exc:
        parse_bytes("fake.txt", b"abc\x00def")
    assert exc.value.code == "binary_text"


def test_upload_size_limit(monkeypatch):
    monkeypatch.setattr(settings, "max_upload_bytes", 5, raising=False)
    with pytest.raises(DocumentIntelligenceError) as exc:
        parse_bytes("big.txt", b"123456")
    assert exc.value.code == "file_too_large"


def test_filename_sanitization():
    assert sanitize_filename("../../安全.txt") == "安全.txt"
    assert "<" not in sanitize_filename("bad<name>.txt")


def test_capabilities_report_ocr_state():
    caps = parser_capabilities()
    assert "pdf" in caps["parsers"]
    ocr = caps["ocr"]
    # OCR 状态随凭据动态变化：有凭据为 CONFIGURED，无凭据为 BLOCKED
    assert ocr["status"] in ("CONFIGURED", "BLOCKED")
    assert "model" in ocr


def test_ocr_image_blocked_without_credentials(monkeypatch):
    """无有效凭据时图片 OCR 返回 BLOCKED，不伪造识别结果。"""
    from app.core.config import settings
    from app.services import ocr_service

    monkeypatch.setattr(settings, "llm_provider", "dashscope")
    monkeypatch.setattr(settings, "dashscope_api_key", "")
    result = ocr_service.ocr_image_bytes(b"\x89PNG fake", "image/png")
    assert result.status == "BLOCKED"
    assert result.text == ""


def test_parse_image_with_blocked_ocr(monkeypatch):
    """无凭据时图片解析不崩溃，标记 ocr_blocked 并保留可读状态。"""
    from app.core.config import settings

    monkeypatch.setattr(settings, "llm_provider", "dashscope")
    monkeypatch.setattr(settings, "dashscope_api_key", "")
    doc = parse_bytes("scan.png", b"\x89PNG\r\n\x1a\nfake image bytes")
    assert doc.parser == "ocr_dashscope"
    assert "ocr_blocked" in doc.warnings
