"""文档解析与切分：委托结构化文档智能层，保留旧调用契约。"""
from pathlib import Path

from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.services.document_intelligence import parse_bytes

SUPPORTED = {"txt", "md", "pdf", "docx", "html", "htm", "png", "jpg", "jpeg", "bmp", "webp"}


def read_text(path: Path) -> str:
    """读取纯文本，优先 UTF-8，失败回退 GBK。"""
    raw = path.read_bytes()
    for enc in ("utf-8", "gbk"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="ignore")


def parse_content(path: Path, filename: str) -> str:
    """Parse a saved file through the validated structured parser layer."""
    parsed = parse_bytes(filename, path.read_bytes())
    if not parsed.text:
        raise ValueError("文档未提取到可索引文本，可能需要 OCR")
    return parsed.text


def split_text(text: str, chunk_size: int = 500, overlap: int = 50) -> list[str]:
    """按中文友好分隔符递归切分，返回清洗后的非空文本块。"""
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=overlap,
        separators=["\n\n", "\n", "。", "！", "？", "；", "，", " ", ""],
    )
    chunks = splitter.split_text(text)
    return [c.strip() for c in chunks if c.strip()]
