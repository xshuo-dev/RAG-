"""Deterministic query normalization, lightweight rewriting, and decomposition."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

SYNONYMS = {
    "退货": ("退款", "退换"),
    "退款": ("退货", "退换"),
    "包邮": ("运费", "配送费"),
    "运费": ("包邮", "配送费"),
    "发货": ("物流", "配送"),
    "物流": ("发货", "配送"),
    "续航": ("电池", "使用时间"),
    "保修": ("质保", "售后"),
    "正品": ("防伪", "授权"),
    "清洗": ("洗涤", "保养"),
}

SPLIT_PATTERN = re.compile(r"[;；]|并且|以及|还有|另外|同时|另外想问")
TOKEN_PATTERN = re.compile(r"[a-zA-Z0-9_]+|[\u4e00-\u9fff]{2,}")


@dataclass(slots=True)
class QueryAnalysis:
    original: str
    normalized: str
    subqueries: list[str]
    keywords: list[str]
    expansions: list[str]
    intent: str
    retrieval_queries: list[str] = field(default_factory=list)


def _normalize(query: str) -> str:
    text = re.sub(r"\s+", " ", query).strip()
    return text.strip("。！？!? ")


def _tokens(text: str) -> list[str]:
    tokens: list[str] = []
    for raw in TOKEN_PATTERN.findall(text.lower()):
        if re.fullmatch(r"[\u4e00-\u9fff]{4,}", raw):
            tokens.extend(raw[index : index + 2] for index in range(len(raw) - 1))
        else:
            tokens.append(raw)
    return list(dict.fromkeys(token for token in tokens if len(token) > 1))


def _intent(text: str) -> str:
    if any(word in text for word in ("退货", "退款", "换货", "售后", "保修", "质保")):
        return "after_sales"
    if any(word in text for word in ("发货", "物流", "快递", "到货", "包邮", "运费")):
        return "shipping"
    if any(word in text for word in ("价格", "优惠", "券", "活动", "多少钱")):
        return "pricing"
    if any(word in text for word in ("参数", "规格", "材质", "容量", "尺寸", "颜色", "续航")):
        return "product_spec"
    return "general"


def analyze_query(query: str) -> QueryAnalysis:
    normalized = _normalize(query)
    pieces = [piece.strip(" ，,") for piece in SPLIT_PATTERN.split(normalized) if piece.strip(" ，,")]
    subqueries = [piece for piece in pieces if len(piece) >= 2][:4] or [normalized]
    keywords = _tokens(normalized)
    expansions: list[str] = []
    for keyword in keywords:
        for source, related in SYNONYMS.items():
            if source in keyword or keyword in source:
                expansions.extend(related)
    expansions = list(dict.fromkeys(expansions))[:8]
    retrieval_queries = list(dict.fromkeys([normalized, *subqueries]))
    if expansions:
        retrieval_queries.append(f"{normalized} {' '.join(expansions)}")
    return QueryAnalysis(
        original=query,
        normalized=normalized,
        subqueries=subqueries,
        keywords=keywords,
        expansions=expansions,
        intent=_intent(normalized),
        retrieval_queries=retrieval_queries,
    )
